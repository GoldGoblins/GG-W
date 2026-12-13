// GG's small Windows WebView2 host. All COM calls stay on Qt's GUI thread.
// Browser/extension code comes from Microsoft and the original extension author.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wrl.h>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include "WebView2.h"
#include "WebView2EnvironmentOptions.h"

using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;
using Microsoft::WRL::Make;
using Handle = std::uint64_t;
constexpr size_t MaxEventBytes = 2 * 1024 * 1024;
constexpr size_t MaxQueueBytes = 4 * 1024 * 1024;

static std::string utf8(const std::wstring &text) {
    if (text.empty()) return {};
    int size = WideCharToMultiByte(CP_UTF8, 0, text.data(), int(text.size()), nullptr, 0, nullptr, nullptr);
    std::string result(size, '\0');
    WideCharToMultiByte(CP_UTF8, 0, text.data(), int(text.size()), result.data(), size, nullptr, nullptr);
    return result;
}
static std::string quote(const std::wstring &value) {
    std::string result = "\"";
    for (unsigned char c : utf8(value)) {
        switch (c) {
        case '"': result += "\\\""; break;
        case '\\': result += "\\\\"; break;
        case '\n': result += "\\n"; break;
        case '\r': result += "\\r"; break;
        case '\t': result += "\\t"; break;
        default:
            if (c < 32) {
                const char hex[] = "0123456789abcdef";
                result += "\\u00"; result += hex[c >> 4]; result += hex[c & 15];
            } else result += char(c);
        }
    }
    return result + '"';
}
struct PopupRequest {
    ComPtr<ICoreWebView2NewWindowRequestedEventArgs> args;
    ComPtr<ICoreWebView2Deferral> deferral;
    const std::chrono::steady_clock::time_point expires =
        std::chrono::steady_clock::now() + std::chrono::seconds(15);
    ~PopupRequest() { finish(); }
    void finish() {
        if (deferral) deferral->Complete();
        deferral.Reset();
        args.Reset();
    }
};

struct Download {
    ComPtr<ICoreWebView2DownloadOperation> operation;
    EventRegistrationToken changed{};
    std::wstring sourceUrl, requestedUrl;
    std::uint64_t generation = 0;
};

struct View {
    HWND child = nullptr;
    DWORD thread = GetCurrentThreadId();
    bool closed = false, visible = false;
    RECT bounds{0, 0, 1, 1};
    std::wstring extensionId, downloadDirectory;
    std::uint64_t navigationGeneration = 0, nextDownload = 1;
    std::uint64_t repositoryNavigationId = 0;
    std::vector<std::wstring> repositoryNavigationChain;
    bool repositoryNavigationValid = false;
    std::map<std::uint64_t, Download> downloads;
    ComPtr<ICoreWebView2Environment> environment;
    ComPtr<ICoreWebView2Controller> controller;
    ComPtr<ICoreWebView2> browser;
    std::shared_ptr<PopupRequest> pendingPopup;
    std::shared_ptr<PopupRequest> openingPopup;
    std::deque<std::string> events;
    size_t queueBytes = 0;
    void emit(std::string event) {
        if (closed || event.size() > MaxEventBytes) return;
        // Never silently drop a JavaScript callback and leave its caller stuck.
        if (queueBytes + event.size() > MaxQueueBytes) {
            events.clear(); queueBytes = 0;
            event = "{\"type\":\"fatal\",\"message\":\"Browser event queue exceeded its limit\"}";
        }
        queueBytes += event.size(); events.push_back(std::move(event));
    }
    void error(const char *stage, HRESULT hr) {
        emit("{\"type\":\"error\",\"stage\":\"" + std::string(stage) + "\",\"code\":"
             + std::to_string(static_cast<std::uint32_t>(hr)) + "}");
    }
    bool allowed(const std::wstring &url) const {
        const auto extensionPrefix = L"chrome-extension://" + extensionId + L"/";
        return url == L"about:blank" || url.compare(0, 7, L"http://") == 0
            || url.compare(0, 8, L"https://") == 0
            || (!extensionId.empty() && url.compare(0, extensionPrefix.size(), extensionPrefix) == 0);
    }
};
// These fields come from WebView2's own main-document navigation callbacks,
// never JavaScript, page messages or a caller-declared research packet.
static void navigationStart(const std::shared_ptr<View> &v, std::uint64_t id,
                            const std::wstring &url, bool redirected) {
    if (!redirected) {
        v->repositoryNavigationId = id;
        v->repositoryNavigationChain.clear();
        v->repositoryNavigationValid = id != 0;
    } else if (id != v->repositoryNavigationId || !v->repositoryNavigationValid) {
        v->repositoryNavigationValid = false;
    }
    if (v->repositoryNavigationChain.size() >= 16) v->repositoryNavigationValid = false;
    if (v->repositoryNavigationValid) v->repositoryNavigationChain.push_back(url);
    v->emit("{\"type\":\"load\",\"status\":0,\"url\":" + quote(url)
        + ",\"navigation_id\":\"" + std::to_string(id) + "\",\"is_redirected\":"
        + (redirected ? "true" : "false") + "}");
}
static void navigationComplete(const std::shared_ptr<View> &v, std::uint64_t id,
                               const std::wstring &url, bool success, int error, int httpStatus) {
    std::string chain = "[";
    if (v->repositoryNavigationValid && id == v->repositoryNavigationId) {
        for (const auto &step : v->repositoryNavigationChain) {
            if (chain.size() > 1) chain += ',';
            chain += quote(step);
        }
    }
    chain += ']';
    v->emit("{\"type\":\"load\",\"status\":" + std::to_string(success ? 2 : 3)
        + ",\"error\":" + std::to_string(error) + ",\"url\":" + quote(url)
        + ",\"navigation_id\":\"" + std::to_string(id) + "\",\"http_status\":"
        + std::to_string(httpStatus) + ",\"redirect_chain\":" + chain + "}");
    if (id == v->repositoryNavigationId) v->repositoryNavigationValid = false;
}
static std::map<Handle, std::shared_ptr<View>> views;
static Handle nextHandle = 1;
static std::shared_ptr<View> get(Handle handle) {
    auto it = views.find(handle);
    return it == views.end() || it->second->closed || it->second->thread != GetCurrentThreadId()
        ? nullptr : it->second;
}
static void source(const std::shared_ptr<View> &v) {
    LPWSTR url = nullptr;
    if (SUCCEEDED(v->browser->get_Source(&url))) {
        v->emit("{\"type\":\"url\",\"url\":" + quote(url ? url : L"") + "}");
    }
    CoTaskMemFree(url);
    BOOL back = FALSE, forward = FALSE;
    v->browser->get_CanGoBack(&back); v->browser->get_CanGoForward(&forward);
    v->emit(std::string("{\"type\":\"history\",\"back\":") + (back ? "true" : "false")
            + ",\"forward\":" + (forward ? "true" : "false") + "}");
}


static std::wstring downloadText(ICoreWebView2DownloadOperation *operation,
        HRESULT (STDMETHODCALLTYPE ICoreWebView2DownloadOperation::*getter)(LPWSTR *)) {
    LPWSTR raw = nullptr;
    (operation->*getter)(&raw);
    std::wstring result(raw ? raw : L"");
    CoTaskMemFree(raw);
    return result;
}
static std::wstring browserSource(const std::shared_ptr<View> &v) {
    LPWSTR raw = nullptr;
    v->browser->get_Source(&raw);
    std::wstring result(raw ? raw : L"");
    CoTaskMemFree(raw);
    return result;
}
static bool downloadHttp(const std::wstring &url) {
    return url.compare(0, 7, L"http://") == 0 || url.compare(0, 8, L"https://") == 0;
}
static void rejectDownload(const std::shared_ptr<View> &v, ICoreWebView2DownloadStartingEventArgs *args,
        const char *reason, const std::wstring &sourceUrl, const std::wstring &requestedUrl) {
    args->put_Cancel(TRUE);
    v->emit("{\"type\":\"download\",\"state\":\"cancelled\",\"path\":\"\",\"url\":" + quote(requestedUrl)
        + ",\"source_url\":" + quote(sourceUrl) + ",\"requested_url\":" + quote(requestedUrl)
        + ",\"mime_type\":\"\",\"received_bytes\":-1,\"total_bytes\":-1,\"download_id\":\""
        + std::to_string(v->nextDownload++) + "\",\"generation\":" + std::to_string(v->navigationGeneration)
        + ",\"stale\":false,\"error\":\"" + reason + "\"}");
}
static void finishDownload(const std::shared_ptr<View> &v, std::uint64_t id) {
    auto found = v->downloads.find(id);
    if (found == v->downloads.end()) return;
    auto &download = found->second;
    auto operation = download.operation;
    COREWEBVIEW2_DOWNLOAD_STATE state{};
    if (FAILED(operation->get_State(&state)) || state == COREWEBVIEW2_DOWNLOAD_STATE_IN_PROGRESS) return;
    COREWEBVIEW2_DOWNLOAD_INTERRUPT_REASON reason{};
    operation->get_InterruptReason(&reason);
    INT64 received = -1, total = -1;
    operation->get_BytesReceived(&received);
    operation->get_TotalBytesToReceive(&total);
    const bool completed = state == COREWEBVIEW2_DOWNLOAD_STATE_COMPLETED;
    const bool cancelled = reason == COREWEBVIEW2_DOWNLOAD_INTERRUPT_REASON_USER_CANCELED;
    v->emit("{\"type\":\"download\",\"state\":\"" + std::string(completed ? "completed" : cancelled ? "cancelled" : "interrupted")
        + "\",\"path\":" + quote(downloadText(operation.Get(), &ICoreWebView2DownloadOperation::get_ResultFilePath))
        + ",\"url\":" + quote(downloadText(operation.Get(), &ICoreWebView2DownloadOperation::get_Uri))
        + ",\"source_url\":" + quote(download.sourceUrl) + ",\"requested_url\":" + quote(download.requestedUrl)
        + ",\"mime_type\":" + quote(downloadText(operation.Get(), &ICoreWebView2DownloadOperation::get_MimeType))
        + ",\"received_bytes\":" + std::to_string(received) + ",\"total_bytes\":" + std::to_string(total)
        + ",\"download_id\":\"" + std::to_string(id) + "\",\"generation\":" + std::to_string(download.generation)
        + ",\"stale\":" + (download.generation != v->navigationGeneration ? "true" : "false")
        + ",\"interrupt_reason\":" + std::to_string(reason) + "}");
    operation->remove_StateChanged(download.changed);
    v->downloads.erase(found);
}
static void startDownload(const std::shared_ptr<View> &v, ICoreWebView2DownloadStartingEventArgs *args) {
    // The browser follows a real link/request. No fetch, profile scan, or synthetic receipt.
    // Suppress native SaveAs UI; a missing configured directory cancels rather than falling back.
    args->put_Handled(TRUE);
    ComPtr<ICoreWebView2DownloadOperation> operation;
    if (FAILED(args->get_DownloadOperation(&operation)) || !operation) {
        rejectDownload(v, args, "DOWNLOAD_OPERATION_UNAVAILABLE", browserSource(v), L""); return;
    }
    const auto sourceUrl = browserSource(v);
    const auto requestedUrl = downloadText(operation.Get(), &ICoreWebView2DownloadOperation::get_Uri);
    if (v->downloads.size() >= 16 || v->downloadDirectory.empty()
            || !downloadHttp(sourceUrl) || !downloadHttp(requestedUrl)) {
        rejectDownload(v, args, "DOWNLOAD_ADMISSION_REJECTED", sourceUrl, requestedUrl); return;
    }
    LPWSTR raw = nullptr;
    args->get_ResultFilePath(&raw);
    std::wstring basename(raw ? raw : L"download"); CoTaskMemFree(raw);
    const auto slash = basename.find_last_of(L"/\\");
    if (slash != std::wstring::npos) basename.erase(0, slash + 1);
    if (basename.empty() || basename.size() > 160) basename = L"download";
    for (auto &character : basename)
        if (character < 32 || wcschr(L"<>:\"/\\|?*", character)) character = L'_';
    GUID random{};
    wchar_t unique[40]{};
    if (FAILED(CoCreateGuid(&random)) || !StringFromGUID2(random, unique, 40)) {
        rejectDownload(v, args, "DOWNLOAD_PATH_UNAVAILABLE", sourceUrl, requestedUrl); return;
    }
    const auto destination = v->downloadDirectory + L"\\gg-" + unique + L"-" + basename;
    if (destination.size() >= 32760 || GetFileAttributesW(destination.c_str()) != INVALID_FILE_ATTRIBUTES
            || FAILED(args->put_ResultFilePath(destination.c_str()))) {
        rejectDownload(v, args, "DOWNLOAD_PATH_UNAVAILABLE", sourceUrl, requestedUrl); return;
    }
    const auto id = v->nextDownload++;
    Download download;
    download.operation = operation;
    download.sourceUrl = sourceUrl; download.requestedUrl = requestedUrl;
    download.generation = v->navigationGeneration;
    const std::weak_ptr<View> weak = v;
    HRESULT hr = operation->add_StateChanged(Callback<ICoreWebView2StateChangedEventHandler>(
        [weak, id](ICoreWebView2DownloadOperation *, IUnknown *) -> HRESULT {
            auto v = weak.lock(); if (v && !v->closed) finishDownload(v, id); return S_OK;
        }).Get(), &download.changed);
    if (FAILED(hr)) { rejectDownload(v, args, "DOWNLOAD_STATE_UNAVAILABLE", sourceUrl, requestedUrl); return; }
    v->downloads.emplace(id, std::move(download));
    v->emit("{\"type\":\"download_started\",\"download_id\":\"" + std::to_string(id)
            + "\",\"generation\":" + std::to_string(v->navigationGeneration) + "}");
    finishDownload(v, id);
}

static void hook(const std::shared_ptr<View> &v) {
    const std::weak_ptr<View> weak = v;
    EventRegistrationToken token{};

    ComPtr<ICoreWebView2_4> browser4;
    if (SUCCEEDED(v->browser.As(&browser4))) {
        HRESULT hr = browser4->add_DownloadStarting(Callback<ICoreWebView2DownloadStartingEventHandler>(
            [weak](ICoreWebView2 *, ICoreWebView2DownloadStartingEventArgs *args) -> HRESULT {
                auto v = weak.lock();
                if (!v || v->closed) args->put_Cancel(TRUE);
                else startDownload(v, args);
                return S_OK;
            }).Get(), &token);
        if (FAILED(hr)) v->error("download_hook", hr);
    }

    v->browser->add_NavigationStarting(Callback<ICoreWebView2NavigationStartingEventHandler>(
        [weak](ICoreWebView2 *, ICoreWebView2NavigationStartingEventArgs *args) -> HRESULT {
            auto v = weak.lock(); if (!v || v->closed) return S_OK;
            ++v->navigationGeneration;
            LPWSTR raw = nullptr; args->get_Uri(&raw);
            std::wstring url(raw ? raw : L""); CoTaskMemFree(raw);
            UINT64 navigationId = 0; BOOL redirected = FALSE;
            const bool identified = SUCCEEDED(args->get_NavigationId(&navigationId))
                && SUCCEEDED(args->get_IsRedirected(&redirected));
            if (!v->allowed(url)) {
                args->put_Cancel(TRUE);
                v->repositoryNavigationValid = false;
                v->emit("{\"type\":\"blocked\"}");
            } else navigationStart(v, identified ? navigationId : 0, url, redirected != FALSE);
            return S_OK;
        }).Get(), &token);
    v->browser->add_NavigationCompleted(Callback<ICoreWebView2NavigationCompletedEventHandler>(
        [weak](ICoreWebView2 *, ICoreWebView2NavigationCompletedEventArgs *args) -> HRESULT {
            auto v = weak.lock(); if (!v || v->closed) return S_OK;
            BOOL success = FALSE; args->get_IsSuccess(&success);
            COREWEBVIEW2_WEB_ERROR_STATUS error{}; args->get_WebErrorStatus(&error);
            UINT64 navigationId = 0; args->get_NavigationId(&navigationId);
            int httpStatus = 0;
            ComPtr<ICoreWebView2NavigationCompletedEventArgs2> details;
            if (SUCCEEDED(args->QueryInterface(IID_PPV_ARGS(&details)))) details->get_HttpStatusCode(&httpStatus);
            LPWSTR raw = nullptr; v->browser->get_Source(&raw);
            const std::wstring finalUrl(raw ? raw : L""); CoTaskMemFree(raw);
            source(v);
            navigationComplete(v, navigationId, finalUrl, success != FALSE, int(error), httpStatus);
            return S_OK;
        }).Get(), &token);
    v->browser->add_SourceChanged(Callback<ICoreWebView2SourceChangedEventHandler>(
        [weak](ICoreWebView2 *, ICoreWebView2SourceChangedEventArgs *) -> HRESULT {
            auto v = weak.lock(); if (v && !v->closed) source(v); return S_OK;
        }).Get(), &token);
    v->browser->add_HistoryChanged(Callback<ICoreWebView2HistoryChangedEventHandler>(
        [weak](ICoreWebView2 *, IUnknown *) -> HRESULT {
            auto v = weak.lock(); if (v && !v->closed) source(v); return S_OK;
        }).Get(), &token);
    v->browser->add_DocumentTitleChanged(Callback<ICoreWebView2DocumentTitleChangedEventHandler>(
        [weak](ICoreWebView2 *, IUnknown *) -> HRESULT {
            auto v = weak.lock(); if (!v || v->closed) return S_OK;
            LPWSTR title = nullptr; v->browser->get_DocumentTitle(&title);
            v->emit("{\"type\":\"title\",\"title\":" + quote(title ? title : L"") + "}");
            CoTaskMemFree(title); return S_OK;
        }).Get(), &token);
    v->browser->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>(
        [weak](ICoreWebView2 *, ICoreWebView2NewWindowRequestedEventArgs *args) -> HRESULT {
            args->put_Handled(TRUE);
            auto v = weak.lock(); if (!v || v->closed) return S_OK;
            LPWSTR raw = nullptr; args->get_Uri(&raw);
            std::wstring url(raw ? raw : L""); CoTaskMemFree(raw);
            if (url.empty()) url = L"about:blank";
            if (!v->allowed(url) || v->pendingPopup || v->extensionId.empty()) return S_OK;
            auto request = std::make_shared<PopupRequest>();
            if (FAILED(args->GetDeferral(&request->deferral))) return S_OK;
            request->args = args;
            v->pendingPopup = request;
            v->emit("{\"type\":\"popup\"}");
            return S_OK;
        }).Get(), &token);
    v->browser->add_WindowCloseRequested(Callback<ICoreWebView2WindowCloseRequestedEventHandler>(
        [weak](ICoreWebView2 *, IUnknown *) -> HRESULT {
            auto v = weak.lock();
            if (v && !v->closed) v->emit("{\"type\":\"close\"}");
            return S_OK;
        }).Get(), &token);
    v->browser->add_ProcessFailed(Callback<ICoreWebView2ProcessFailedEventHandler>(
        [weak](ICoreWebView2 *, ICoreWebView2ProcessFailedEventArgs *) -> HRESULT {
            auto v = weak.lock(); if (v && !v->closed) v->emit("{\"type\":\"fatal\",\"message\":\"Browser process stopped\"}");
            return S_OK;
        }).Get(), &token);
}

struct ExtensionState {
    bool ready = false, installing = false;
    HRESULT error = S_OK;
    std::wstring id;
    std::deque<std::weak_ptr<View>> waiting;
};
static std::map<std::wstring, ExtensionState> extensions;
static void extensionReady(const std::wstring &key, HRESULT hr, ICoreWebView2BrowserExtension *extension) {
    auto &state = extensions[key];
    state.installing = false; state.error = hr;
    if (SUCCEEDED(hr) && extension) {
        LPWSTR id = nullptr; extension->get_Id(&id);
        state.id = id ? id : L""; CoTaskMemFree(id); state.ready = !state.id.empty();
    }
    while (!state.waiting.empty()) {
        auto v = state.waiting.front().lock(); state.waiting.pop_front();
        if (!v || v->closed) continue;
        if (state.ready) {
            v->extensionId = state.id;
            v->emit("{\"type\":\"ready\",\"extensionId\":" + quote(state.id) + "}");
        } else v->error("extension", FAILED(hr) ? hr : E_FAIL);
    }
}
static void installExtension(const std::shared_ptr<View> &v, const std::wstring &profile,
                             const std::wstring &directory) {
    const std::wstring key = profile + L"\n" + directory;
    auto &state = extensions[key];
    if (state.ready) {
        v->extensionId = state.id;
        v->emit("{\"type\":\"ready\",\"extensionId\":" + quote(state.id) + "}"); return;
    }
    state.waiting.push_back(v);
    if (state.installing) return;
    state.installing = true;
    ComPtr<ICoreWebView2_13> browser13;
    ComPtr<ICoreWebView2Profile> browserProfile;
    ComPtr<ICoreWebView2Profile7> profile7;
    HRESULT hr = v->browser.As(&browser13);
    if (SUCCEEDED(hr)) hr = browser13->get_Profile(&browserProfile);
    if (SUCCEEDED(hr)) hr = browserProfile.As(&profile7);
    if (FAILED(hr)) { extensionReady(key, hr, nullptr); return; }
    hr = profile7->AddBrowserExtension(directory.c_str(),
        Callback<ICoreWebView2ProfileAddBrowserExtensionCompletedHandler>(
            [key](HRESULT hr, ICoreWebView2BrowserExtension *extension) -> HRESULT {
                extensionReady(key, hr, extension); return S_OK;
            }).Get());
    if (FAILED(hr)) extensionReady(key, hr, nullptr);
}

#define API extern "C" __declspec(dllexport)
static Handle createView(std::uint64_t parent) {
    auto v = std::make_shared<View>();
    v->child = CreateWindowExW(0, L"STATIC", L"GG WEB", WS_CHILD | WS_CLIPCHILDREN | WS_CLIPSIBLINGS,
                               0, 0, 1, 1, reinterpret_cast<HWND>(parent), nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!v->child) return 0;
    const Handle handle = nextHandle++;
    views[handle] = v;
    return handle;
}

static HRESULT attachController(const std::shared_ptr<View> &v, ICoreWebView2Controller *controller) {
    v->controller = controller;
    HRESULT hr = controller->get_CoreWebView2(&v->browser);
    if (FAILED(hr)) return hr;
    controller->put_Bounds(v->bounds);
    controller->put_IsVisible(v->visible);
    ComPtr<ICoreWebView2Settings> settings;
    if (SUCCEEDED(v->browser->get_Settings(&settings))) settings->put_AreHostObjectsAllowed(FALSE);
    hook(v);
    return S_OK;
}

API Handle __cdecl ggwv_create(std::uint64_t parent, const wchar_t *profile,
                               const wchar_t *extensionDirectory) {
    if (!parent || !profile || !extensionDirectory) return 0;
    const Handle handle = createView(parent);
    auto v = get(handle);
    if (!v) return 0;
    const std::weak_ptr<View> weak = v;
    const std::wstring profilePath(profile), extensionPath(extensionDirectory);
    auto options = Make<CoreWebView2EnvironmentOptions>();
    ComPtr<ICoreWebView2EnvironmentOptions6> options6;
    HRESULT hr = options.As(&options6);
    if (SUCCEEDED(hr)) hr = options6->put_AreBrowserExtensionsEnabled(TRUE);
    // Development fixtures can override arguments through WebView2's documented
    // environment variable. Production does not add flags or open debug ports.
    if (FAILED(hr)) { v->error("options", hr); return handle; }
    hr = CreateCoreWebView2EnvironmentWithOptions(nullptr, profilePath.c_str(), options.Get(),
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
            [weak, profilePath, extensionPath](HRESULT hr, ICoreWebView2Environment *environment) -> HRESULT {
                auto v = weak.lock(); if (!v || v->closed) return S_OK;
                if (FAILED(hr) || !environment) { v->error("environment", hr); return S_OK; }
                v->environment = environment;
                hr = environment->CreateCoreWebView2Controller(v->child,
                    Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                        [weak, profilePath, extensionPath](HRESULT hr, ICoreWebView2Controller *controller) -> HRESULT {
                            auto v = weak.lock();
                            if (!v || v->closed) { if (controller) controller->Close(); return S_OK; }
                            if (FAILED(hr) || !controller) { v->error("controller", hr); return S_OK; }
                            hr = attachController(v, controller);
                            if (FAILED(hr)) { v->error("browser", hr); return S_OK; }
                            installExtension(v, profilePath, extensionPath);
                            return S_OK;
                        }).Get());
                if (FAILED(hr)) v->error("create_controller", hr);
                return S_OK;
            }).Get());
    if (FAILED(hr)) v->error("create_environment", hr);
    return handle;
}
API Handle __cdecl ggwv_create_popup(std::uint64_t parent, Handle openerHandle) {
    auto opener = get(openerHandle);
    if (!parent || !opener || !opener->pendingPopup) return 0;
    auto request = std::move(opener->pendingPopup);
    if (std::chrono::steady_clock::now() >= request->expires) return 0;
    const Handle handle = createView(parent);
    auto popup = get(handle);
    if (!popup) return 0;
    popup->openingPopup = request;
    popup->environment = opener->environment;
    popup->extensionId = opener->extensionId;
    const std::weak_ptr<View> weak = popup, weakOpener = opener;
    HRESULT hr = popup->environment->CreateCoreWebView2Controller(popup->child,
        Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
            [weak, weakOpener](HRESULT hr, ICoreWebView2Controller *controller) -> HRESULT {
                auto popup = weak.lock();
                if (!popup || popup->closed) { if (controller) controller->Close(); return S_OK; }
                auto request = std::move(popup->openingPopup);
                auto opener = weakOpener.lock();
                if (!request || !opener || opener->closed || std::chrono::steady_clock::now() >= request->expires) {
                    if (controller) controller->Close();
                    popup->error("popup_expired", E_ABORT);
                    return S_OK;
                }
                if (SUCCEEDED(hr) && controller) hr = attachController(popup, controller);
                else if (SUCCEEDED(hr)) hr = E_FAIL;
                if (SUCCEEDED(hr)) hr = request->args->put_NewWindow(popup->browser.Get());
                if (FAILED(hr)) popup->error("popup", hr);
                else popup->emit("{\"type\":\"ready\",\"extensionId\":" + quote(popup->extensionId) + "}");
                request->finish();
                return S_OK;
            }).Get());
    if (FAILED(hr)) {
        popup->openingPopup.reset();
        popup->error("create_popup", hr);
    }
    return handle;
}
API void __cdecl ggwv_destroy(Handle handle) {
    auto v = get(handle); if (!v) return;
    v->closed = true;
    for (auto &entry : v->downloads) {
        entry.second.operation->remove_StateChanged(entry.second.changed);
        entry.second.operation->Cancel();
    }
    v->downloads.clear();
    v->pendingPopup.reset();
    v->openingPopup.reset();
    if (v->controller) v->controller->Close();
    if (v->child) DestroyWindow(v->child);
    views.erase(handle);
    if (views.empty()) extensions.clear();
}
API void __cdecl ggwv_bounds(Handle handle, int x, int y, int width, int height) {
    auto v = get(handle); if (!v) return;
    width = std::clamp(width, 1, 32768); height = std::clamp(height, 1, 32768);
    v->bounds = {0, 0, width, height};
    SetWindowPos(v->child, HWND_TOP, x, y, width, height, SWP_NOACTIVATE);
    if (v->controller) {
        v->controller->put_Bounds(v->bounds);
        v->controller->NotifyParentWindowPositionChanged();
    }
}
API void __cdecl ggwv_show(Handle handle, int visible) {
    auto v = get(handle); if (!v) return;
    v->visible = visible != 0;
    ShowWindow(v->child, v->visible ? SW_SHOWNOACTIVATE : SW_HIDE);
    if (v->controller) v->controller->put_IsVisible(v->visible);
}

API int __cdecl ggwv_download_directory(Handle handle, const wchar_t *directory) {
    auto v = get(handle);
    if (!v) return 0;
    v->downloadDirectory.clear();
    if (!directory || !*directory || wcslen(directory) >= 30000) return 0;
    const std::wstring value(directory);
    if (value.size() < 3 || !iswalpha(value[0]) || value[1] != L':' || value[2] != 0x5c) return 0;
    DWORD attributes = GetFileAttributesW(directory);
    if (attributes == INVALID_FILE_ATTRIBUTES || !(attributes & FILE_ATTRIBUTE_DIRECTORY)
            || (attributes & FILE_ATTRIBUTE_REPARSE_POINT)) return 0;
    v->downloadDirectory = value;
    return 1;
}

API int __cdecl ggwv_navigate(Handle handle, const wchar_t *url) {
    auto v = get(handle); if (!v || !v->browser || !url || !v->allowed(url)) return 0;
    return SUCCEEDED(v->browser->Navigate(url));
}
API int __cdecl ggwv_command(Handle handle, int command) {
    auto v = get(handle); if (!v || !v->browser) return 0;
    HRESULT hr = E_INVALIDARG;
    if (command == 0) hr = v->browser->GoBack();
    if (command == 1) hr = v->browser->GoForward();
    if (command == 2) hr = v->browser->Reload();
    if (command == 3) hr = v->browser->Stop();
    return SUCCEEDED(hr);
}
API int __cdecl ggwv_eval(Handle handle, std::uint64_t request, const wchar_t *script) {
    auto v = get(handle); if (!v || !v->browser || !script || wcslen(script) > 1024 * 1024) return 0;
    const std::weak_ptr<View> weak = v;
    HRESULT hr = v->browser->ExecuteScript(script,
        Callback<ICoreWebView2ExecuteScriptCompletedHandler>(
            [weak, request](HRESULT hr, LPCWSTR result) -> HRESULT {
                auto v = weak.lock(); if (!v || v->closed) return S_OK;
                std::string json = result ? utf8(result) : "null";
                if (json.empty()) json = "null";
                if (json.size() > MaxEventBytes - 256) { json = "null"; hr = E_BOUNDS; }
                v->emit("{\"type\":\"script\",\"request\":" + std::to_string(request)
                        + ",\"ok\":" + (SUCCEEDED(hr) ? "true" : "false") + ",\"result\":" + json + "}");
                return S_OK;
            }).Get());
    return SUCCEEDED(hr);
}
// Trusted application diagnostics only; no network listener or page host object.
API int __cdecl ggwv_devtools(Handle handle, std::uint64_t request, const wchar_t *method,
                              const wchar_t *parameters, const wchar_t *session) {
    auto v = get(handle); if (!v || !v->browser || !method || !parameters) return 0;
    const std::weak_ptr<View> weak = v;
    auto callback = Callback<ICoreWebView2CallDevToolsProtocolMethodCompletedHandler>(
        [weak, request](HRESULT hr, LPCWSTR result) -> HRESULT {
            auto v = weak.lock(); if (!v || v->closed) return S_OK;
            std::string json = result ? utf8(result) : "null";
            if (json.empty()) json = "null";
            if (json.size() > MaxEventBytes - 256) { json = "null"; hr = E_BOUNDS; }
            v->emit("{\"type\":\"devtools\",\"request\":" + std::to_string(request)
                    + ",\"ok\":" + (SUCCEEDED(hr) ? "true" : "false") + ",\"result\":" + json + "}");
            return S_OK;
        });
    if (session && *session) {
        ComPtr<ICoreWebView2_11> browser11;
        if (FAILED(v->browser.As(&browser11))) return 0;
        return SUCCEEDED(browser11->CallDevToolsProtocolMethodForSession(session, method, parameters, callback.Get()));
    }
    return SUCCEEDED(v->browser->CallDevToolsProtocolMethod(method, parameters, callback.Get()));
}
API unsigned __cdecl ggwv_poll(Handle handle, char *buffer, unsigned capacity) {
    auto v = get(handle); if (!v) return 0;
    if (v->pendingPopup && std::chrono::steady_clock::now() >= v->pendingPopup->expires)
        v->pendingPopup.reset();
    if (v->openingPopup && std::chrono::steady_clock::now() >= v->openingPopup->expires)
        v->openingPopup.reset();
    if (v->events.empty()) return 0;
    const auto &event = v->events.front();
    const unsigned required = unsigned(event.size() + 1);
    if (!buffer || capacity < required) return required;
    memcpy(buffer, event.c_str(), required);
    v->queueBytes -= event.size(); v->events.pop_front();
    return required;
}
