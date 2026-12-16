"""Native WebView2 item with the original uBlock Origin extension.

No debug socket, page host objects, synchronous waits, or browser profile scans.
The native library queues bounded events; Qt consumes them on its GUI thread.
"""
from __future__ import annotations

from backend.qml_root_reference import MainRootReference

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid
from datetime import datetime,timezone

from PySide6.QtCore import QObject, Property, QCoreApplication, QEvent, QPointF, QTimer, QUrl, Signal, Slot
from PySide6.QtQml import QJSValue, qmlEngine, qmlRegisterType
from PySide6.QtQuick import QQuickItem

from backend.application_paths import PROJECT_ROOT, STATE_ROOT

def _select_library_path(directory: Path, environment=None) -> Path | None:
    environment = os.environ if environment is None else environment
    override = environment.get("GG_WEBVIEW_LIBRARY")
    if override is not None:
        return Path(override)
    try:
        metadata = json.loads((directory / "webview-build.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return directory / "gg_webview.dll"
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(metadata, dict):
        return None
    if "library_file" not in metadata:
        return directory / "gg_webview.dll"
    filename, digest = metadata.get("library_file"), metadata.get("dll_sha256")
    if (not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest)
            or filename != "gg_webview-" + digest[:12] + ".dll"):
        return None
    candidate = directory / filename
    try:
        if (candidate.is_symlink() or not candidate.is_file()
                or candidate.resolve().parent != directory.resolve()):
            return None
        with candidate.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                return None
    except (OSError, ValueError):
        return None
    return candidate


# Snapshot once at process import. A running process keeps its selected DLL
# while a later publication names another immutable binary for the next start.
LIBRARY_PATH = _select_library_path(PROJECT_ROOT / "backend/native/windows-x86_64")
_DRIVER_SOURCE_DIGEST=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
_library = None
_registered = False
_extension_ids: set[str] = set()
_focus_api = None


def _return_window_keyboard(window) -> None:
    """Give Qt its HWND back after a user selects a control outside WebView2."""
    global _focus_api
    if _focus_api is None:
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.GetFocus.argtypes, api.GetFocus.restype = [], ctypes.c_void_p
        api.GetForegroundWindow.argtypes, api.GetForegroundWindow.restype = [], ctypes.c_void_p
        api.IsChild.argtypes, api.IsChild.restype = [ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int
        api.SetFocus.argtypes, api.SetFocus.restype = [ctypes.c_void_p], ctypes.c_void_p
        _focus_api = api
    parent = int(window.winId())
    # GetFocus is local to this GUI thread and may still name its WebView child
    # while another application owns the foreground. Synthetic Qt clicks must
    # not turn that stale child focus into native activation of a background GG.
    if _focus_api.GetForegroundWindow() != parent:
        return
    focused = _focus_api.GetFocus()
    if (focused and focused != parent and _focus_api.IsChild(parent, focused)
            and _focus_api.GetForegroundWindow() == parent):
        _focus_api.SetFocus(parent)


def extension_directory() -> Path | None:
    override = os.environ.get("GG_WEB_BLOCKER_PATH")
    if override:
        path = Path(override)
    else:
        try:
            info = json.loads((STATE_ROOT / "web-extensions/install.json").read_text(encoding="utf-8"))
            path = Path(info["directory"])
            if not path.resolve().is_relative_to((STATE_ROOT / "web-extensions").resolve()):
                return None
        except (OSError, ValueError, KeyError, TypeError):
            return None
    try:
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("name") == "uBlock Origin" and manifest.get("manifest_version") == 2:
            return path.resolve()
    except (OSError, ValueError, TypeError):
        pass
    return None


def available() -> bool:
    try:
        return os.name == "nt" and LIBRARY_PATH is not None and LIBRARY_PATH.is_file() and extension_directory() is not None
    except (OSError, ValueError):
        return False


def extension_url_allowed(url: str) -> bool:
    parsed = QUrl(url)
    if parsed.scheme() != "chrome-extension":
        return False
    if parsed.host() in _extension_ids:
        return True
    try:
        info = json.loads((STATE_ROOT / "web-extensions/install.json").read_text(encoding="utf-8"))
        saved = info.get("extension_id", "")
        return bool(re.fullmatch("[a-p]{32}", saved)) and parsed.host() == saved
    except (OSError, ValueError, TypeError):
        return False


def library():
    global _library
    if _library is not None:
        return _library
    # CDLL keeps the GIL released during native calls; all calls still originate
    # on the owning Qt GUI thread. The browser itself runs out of process.
    if LIBRARY_PATH is None:
        raise RuntimeError("The configured native browser library is unavailable")
    lib = ctypes.CDLL(str(LIBRARY_PATH))
    u64, wide, integer = ctypes.c_uint64, ctypes.c_wchar_p, ctypes.c_int
    signatures = {
        "create": ([u64, wide, wide], u64),
        "destroy": ([u64], None),
        "bounds": ([u64, integer, integer, integer, integer], None),
        "show": ([u64, integer], None),
        "navigate": ([u64, wide], integer),
        "command": ([u64, integer], integer),
        "eval": ([u64, u64, wide], integer),
        "devtools": ([u64, u64, wide, wide, wide], integer),
        "poll": ([u64, ctypes.c_void_p, ctypes.c_uint], ctypes.c_uint),
    }
    for name, (args, result) in signatures.items():
        method = getattr(lib, "ggwv_" + name)
        method.argtypes, method.restype = args, result
    if hasattr(lib, "ggwv_create_popup"):
        lib.ggwv_create_popup.argtypes = [u64, u64]
        lib.ggwv_create_popup.restype = u64
    if hasattr(lib, "ggwv_download_directory"):
        lib.ggwv_download_directory.argtypes = [u64, wide]
        lib.ggwv_download_directory.restype = integer
    _library = lib
    return lib


def _release(token: list[int]) -> None:
    if token[0] and _library is not None:
        _library.ggwv_destroy(token[0])
        token[0] = 0


class WindowsFilteredWebView(QQuickItem):
    _focus_window = MainRootReference()

    urlChanged = Signal()
    titleChanged = Signal()
    loadingStateChanged = Signal()
    historyChanged = Signal()
    loadingChanged = Signal("QVariant")
    newWindowRequested = Signal(str)
    popupRequested = Signal()
    popupClosed = Signal()
    downloadFinished = Signal("QVariant")
    downloadDirectoryChanged = Signal()
    blockerChanged = Signal()
    popupOpenerChanged = Signal()
    repositoryNavigationChanged = Signal()
    repositoryReadingChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._token = [0]
        self._url = QUrl()
        self._download_directory = ""
        self._popup_opener = None
        self._title = ""
        self._loading = False
        self._history = (False, False)
        self._ready = False
        self._enabled = True
        self._error = ""
        self._extension_id = ""
        self._session = ""
        self._sequence = 0
        self._callbacks: dict[int, tuple[float, object]] = {}
        self._geometry = None
        self._shown = None
        self._focus_window = None
        self._deadline = time.monotonic() + 30
        self._checking = False
        self._closed = False
        self._navigation_runtime=uuid.uuid4().hex
        self._repository_navigation=None
        self._repository_pending=None
        self._repository_latest_id=''
        self._reading_request=None
        self._reading_state={'status':'IDLE'}
        self._buffer = ctypes.create_string_buffer(65536)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(150)
        self._refresh_timer.timeout.connect(self._read_blocker_state)
        self.windowChanged.connect(self._window_changed)
        self.visibleChanged.connect(self._sync_geometry)
        token = self._token
        self.destroyed.connect(lambda: _release(token))
        app = QCoreApplication.instance()
        if app:
            app.aboutToQuit.connect(self.close)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._pump)
        self._timer.start()

    @Property(QObject, notify=popupOpenerChanged)
    def popupOpener(self):
        return self._popup_opener

    @popupOpener.setter
    def popupOpener(self, value):
        if self._token[0] or value is self._popup_opener:
            return
        self._popup_opener = value
        self.popupOpenerChanged.emit()

    @Property(bool,notify=repositoryNavigationChanged)
    def repositoryNavigationAvailable(self):
        return bool(self._repository_navigation and not self._loading and not self._closed)

    def _reset_repository_navigation(self,rotate=False):
        self._repository_pending=None;self._repository_navigation=None;self._repository_latest_id=''
        if rotate:self._navigation_runtime=uuid.uuid4().hex
        self.repositoryNavigationChanged.emit()
        self._invalidate_reading_capture()

    def _invalidate_reading_capture(self):
        if self._reading_request is not None:
            self._reading_request=None
            self._reading_state={'status':'ERROR','reason':'REPOSITORY_READING_DOCUMENT_CHANGED'}
            self.repositoryReadingChanged.emit()

    def _repository_navigation_event(self,event):
        from backend import research_source_identity as identity
        identifier=event.get('navigation_id')
        if (not isinstance(identifier,str) or not re.fullmatch('[1-9][0-9]{0,19}',identifier)):
            self._repository_pending=None;self._repository_navigation=None
            self.repositoryNavigationChanged.emit();return
        if event.get('status')==0:
            self._invalidate_reading_capture()
            self._repository_navigation=None
            if event.get('is_redirected') is False:
                self._repository_latest_id=identifier
                self._repository_pending={'id':identifier,'chain':[event.get('url')]}
            elif (event.get('is_redirected') is True and self._repository_pending
                    and identifier==self._repository_pending['id'] and len(self._repository_pending['chain'])<16):
                self._repository_pending['chain'].append(event.get('url'))
            else:self._repository_pending=None
            self.repositoryNavigationChanged.emit();return
        if identifier!=self._repository_latest_id:return
        pending=self._repository_pending;self._repository_pending=None;self._repository_navigation=None
        try:
            if (not pending or pending['id']!=identifier or event.get('status')!=2 or event.get('error')!=0
                    or event.get('redirect_chain')!=pending['chain']):
                raise ValueError('NATIVE_NAVIGATION_INCOMPLETE')
            if LIBRARY_PATH is None:raise ValueError('NATIVE_LIBRARY_UNAVAILABLE')
            with LIBRARY_PATH.open('rb') as stream:library_digest=hashlib.file_digest(stream,'sha256').hexdigest()
            capture=dict(schema='gg.browser-navigation.v1',runtime_id=self._navigation_runtime,
                navigation_id=identifier,chain=pending['chain'],final_url=event.get('url'),http_status=event.get('http_status'),
                captured_at=datetime.now(timezone.utc).isoformat(),
                producer=dict(native_library=library_digest,python_source=_DRIVER_SOURCE_DIGEST))
            identity.navigation_capture(capture)
            self._repository_navigation=capture
        except (OSError,ValueError,TypeError):pass
        self.repositoryNavigationChanged.emit()

    @Slot(result=str)
    def saveRepositorySource(self):
        from backend import research_source_identity as identity,research_workbench_service as service
        try:
            if not self.repositoryNavigationAvailable:raise ValueError('REPOSITORY_NAVIGATION_NOT_READY')
            frozen=json.loads(json.dumps(self._repository_navigation))
            checked=identity.navigation_capture(frozen)
            if identity.public_url(self._url.toString())!=checked['final_url']:
                raise ValueError('REPOSITORY_NAVIGATION_CHANGED')
            return json.dumps(service._submit_browser_repository_navigation(frozen))
        except (ValueError,TypeError):
            return json.dumps(dict(status='ERROR',reason='REPOSITORY_NAVIGATION_NOT_READY'))

    @Property(str,notify=repositoryReadingChanged)
    def repositoryReadingState(self):return json.dumps(self._reading_state)

    @Slot(result=str)
    def saveRepositoryReading(self):
        """Retain only the user's exact selected primary passage in this view."""
        if (not self.repositoryNavigationAvailable or not self._ready or not self._token[0]
                or self._reading_request is not None):
            return json.dumps(dict(status='ERROR',reason='REPOSITORY_READING_NOT_READY'))
        frozen=json.loads(json.dumps(self._repository_navigation));runtime=self._navigation_runtime
        request=uuid.uuid4().hex;self._reading_request=request;self._reading_state={'status':'CAPTURING'}
        self.repositoryReadingChanged.emit()
        # A fixed read-only expression. Page text remains untrusted source data.
        expression=r"""(function(){
var selection=window.getSelection(),text=String(selection),links=[],incomplete=false,seen=[];
function points(value){return String(value).match(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\s\S]/g)||[];}
function add(anchor,range){
 if(!anchor || seen.indexOf(anchor)>=0 || !range.intersectsNode(anchor))return;
 seen.push(anchor);
 if(!anchor.getClientRects().length)return;
 if(window.getComputedStyle){var style=window.getComputedStyle(anchor);if(style.visibility!=='visible' || style.userSelect==='none'){incomplete=true;return;}}
 var label=String(anchor.innerText),href=String(anchor.href),part=document.createRange();
 if(!/^https?:\/\//i.test(href) || points(href).length>2048){incomplete=true;return;}
 part.selectNodeContents(anchor);
 if(range.compareBoundaryPoints(0,part)>0)part.setStart(range.startContainer,range.startOffset);
 if(range.compareBoundaryPoints(2,part)<0)part.setEnd(range.endContainer,range.endOffset);
 var at=text.indexOf(label);
 if(!label.trim() || points(label).length>500 || String(part)!==label || at<0 || text.indexOf(label,at+1)>=0){incomplete=true;return;}
 var start=points(text.slice(0,at)).length;
 links.push({text:label,href:href,start_offset:start,end_offset:start+points(label).length});
}
if(selection && selection.rangeCount===1 && points(text).length<=48000){
 try{
  var range=selection.getRangeAt(0),common=range.commonAncestorContainer;
  var root=common.nodeType===1?common:common.parentElement,steps=0,outer=null,ancestor=root;
  for(var depth=0;ancestor && depth<32;depth++){
   steps++;
   if(ancestor.matches && ancestor.matches('a[href]')){outer=ancestor;break;}
   ancestor=ancestor.parentElement;
  }
  if(ancestor && !outer)incomplete=true;
  add(outer,range);
  var walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT,{acceptNode:function(node){
   if(++steps>1024)throw 'SELECTED_LINK_SCAN_BOUND';
   return range.intersectsNode(node)?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;
  }}),node=root;
  while(node){
   if(links.length>=16){incomplete=true;break;}
   if(node.matches && node.matches('a[href]'))add(node,range);
   node=walker.nextNode();
  }
 }catch(error){incomplete=true;}
}else if(selection && selection.rangeCount>1){incomplete=true;}
return JSON.stringify({url:location.href,title:points(document.title).slice(0,200).join(''),text:text,
 scope:'SELECTED_PASSAGE_ONLY',links:links,links_incomplete:incomplete});
})()"""
        def received(answer):
            if self._reading_request!=request:return
            self._reading_request=None
            try:
                from backend import research_source_identity as identity,research_workbench_service as service
                if (self._closed or self._loading or runtime!=self._navigation_runtime
                        or self._repository_navigation!=frozen
                        or identity.public_url(self._url.toString())!=identity.public_url(frozen['final_url'])):
                    raise ValueError('REPOSITORY_READING_DOCUMENT_CHANGED')
                value=json.loads(answer['result']['value'])
                if (not isinstance(value,dict) or set(value)!={'url','title','text','scope','links','links_incomplete'}
                        or value['scope']!='SELECTED_PASSAGE_ONLY'
                        or identity.public_url(value['url'])!=identity.public_url(frozen['final_url'])
                        or not isinstance(value['text'],str) or not value['text'].strip()
                        or '\0' in value['text'] or len(value['text'])>48000
                        or not isinstance(value['title'],str) or len(value['title'])>200
                        or not isinstance(value['links'],list) or len(value['links'])>16 or type(value['links_incomplete']) is not bool):
                    raise ValueError('REPOSITORY_READING_SELECTION_INVALID')
                # Unsupported hrefs are a boundary on link evidence, not on
                # the retained selected text. Keep the consumer's URL/shape
                # validator strict; only this own private capture omits them.
                from backend.web_session import url_allowed
                accepted=[]
                for link in value['links']:
                    href=link['href']
                    if not isinstance(href,str):raise ValueError('REPOSITORY_SELECTED_LINKS_INVALID')
                    try:
                        if not url_allowed(href):raise ValueError('SELECTED_LINK_POLICY_REJECTED')
                        identity.public_url(href)
                    except ValueError:
                        value['links_incomplete']=True
                        continue
                    accepted.append(link)
                self._reading_state=service._submit_browser_repository_reading(dict(navigation=frozen,
                    url=value['url'],title=value['title'],text=value['text'],read_at=datetime.now(timezone.utc).isoformat(),
                    links=accepted,links_incomplete=value['links_incomplete']))
            except (ValueError,TypeError,KeyError):
                self._reading_state={'status':'ERROR','reason':'REPOSITORY_READING_SELECTION_OR_DOCUMENT_INVALID'}
            self.repositoryReadingChanged.emit()
        self.devtools('Runtime.evaluate',{'expression':expression,'returnByValue':True},received)
        return json.dumps(self._reading_state)

    @Property(QUrl, notify=urlChanged)
    def url(self):
        return self._url

    @url.setter
    def url(self, value):
        value = QUrl(value)
        if value == self._url:
            return
        self._url = value
        self.urlChanged.emit()
        if self._ready:
            self._navigate()

    @Property(str, notify=downloadDirectoryChanged)
    def downloadDirectory(self):
        return self._download_directory

    @downloadDirectory.setter
    def downloadDirectory(self, value):
        value = str(value or "")
        if value == self._download_directory:
            return
        self._download_directory = value
        self._apply_download_directory()
        self.downloadDirectoryChanged.emit()

    def _apply_download_directory(self):
        if not self._token[0]:
            return
        configure = getattr(library(), "ggwv_download_directory", None)
        if configure:
            configure(self._token[0], self._download_directory)

    @Slot(str, str, result=bool)
    def download(self, url, filename):
        target = QUrl(str(url))
        if (not self._ready or self._closed or not self._token[0] or len(self._callbacks) >= 128
                or target.scheme() not in ("http", "https")
                or self._url.scheme() not in ("http", "https")):
            return False
        # A browser link uses the normal page's request and DownloadStarting path.
        # Cross-origin download semantics remain the browser's own policy.
        script = "(function(){const a=document.createElement('a');a.href=" + json.dumps(target.toString())
        script += ";a.download=" + json.dumps(str(filename or "download.pdf"))
        script += ";document.documentElement.appendChild(a);a.click();a.remove();return true;})()"
        self.devtools("Runtime.evaluate", {"expression": script}, lambda result: None)
        return True

    @Property(str, notify=titleChanged)
    def title(self):
        return self._title

    @Property(bool, notify=loadingStateChanged)
    def loading(self):
        return self._loading

    @Property(bool, notify=historyChanged)
    def canGoBack(self):
        return self._history[0]

    @Property(bool, notify=historyChanged)
    def canGoForward(self):
        return self._history[1]

    @Property(bool, notify=blockerChanged)
    def blockerReady(self):
        return self._ready

    @Property(bool, notify=blockerChanged)
    def blockerEnabled(self):
        return self._enabled

    @Property(str, notify=blockerChanged)
    def blockerError(self):
        return self._error

    @Property(str, notify=blockerChanged)
    def extensionId(self):
        return self._extension_id

    def geometryChange(self, new, old):
        super().geometryChange(new, old)
        self._sync_geometry()

    def _window_changed(self, window):
        self._reset_repository_navigation(rotate=True)
        self._watch_focus(window)
        if self._token[0]:
            _release(self._token)
        self._geometry, self._shown = None, None
        if window:
            window.visibleChanged.connect(self._sync_geometry)
            QTimer.singleShot(0, self._ensure_view)

    def _watch_focus(self, window):
        from shiboken6 import isValid

        previous = self._focus_window
        if previous is not None and isValid(previous):
            previous.removeEventFilter(self)
        self._focus_window = window
        if window is not None and isValid(window):
            window.installEventFilter(self)

    def _return_keyboard(self):
        if not self._closed and self._token[0] and self._focus_window is not None:
            _return_window_keyboard(self._focus_window)

    def eventFilter(self, watched, event):
        if watched is self._focus_window and event.type() in (
                QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.TouchBegin):
            # Native child clicks go straight to WebView2. Events delivered to
            # Qt belong to its controls, including an already-focused chat.
            # QML focus alone cannot move Windows focus out of the child HWND.
            self._return_keyboard()
        return False

    def _ensure_view(self):
        if self._closed or self._token[0] or self._error:
            return
        window = self.window()
        if not window or not window.isVisible():
            return
        directory = extension_directory()
        if directory is None:
            self._fail("uBlock Origin is not installed")
            return
        profile = STATE_ROOT / "webview2-profile"
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        if LIBRARY_PATH is None:
            self._fail("The configured native browser library is unavailable")
            return
        lib = library()
        self._reset_repository_navigation(rotate=True)
        if self._popup_opener is not None:
            create_popup = getattr(lib, "ggwv_create_popup", None)
            self._token[0] = create_popup(int(window.winId()), self._popup_opener._token[0]) if create_popup else 0
        else:
            self._token[0] = lib.ggwv_create(int(window.winId()), str(profile), str(directory))
        if not self._token[0]:
            self._fail("The native browser could not start")
            return
        self._deadline = time.monotonic() + 30
        self._apply_download_directory()
        self._sync_geometry()

    def _sync_geometry(self):
        if not self._token[0] or self._closed:
            return
        window = self.window()
        if not window:
            return
        position = self.mapToScene(QPointF())
        ratio = window.devicePixelRatio()
        geometry = tuple(round(number * ratio) for number in (position.x(), position.y(), self.width(), self.height()))
        if geometry != self._geometry:
            library().ggwv_bounds(self._token[0], *geometry)
            self._geometry = geometry
        visible = self.isVisible() and window.isVisible() and self.width() > 0 and self.height() > 0
        if visible != self._shown:
            library().ggwv_show(self._token[0], int(visible))
            self._shown = visible
            # Retain form state and popup relationships, but don't poll an
            # idle, hidden native tab on every frame. Resume immediately.
            self._timer.setInterval(16 if visible else 250)

    def _fail(self, message):
        self._error = message
        self._loading = False
        self._ready = False
        self.blockerChanged.emit()
        self.loadingStateChanged.emit()
        self.loadingChanged.emit({"status": 3, "url": self._url.toString(), "errorString": message})
        callbacks, self._callbacks = self._callbacks, {}
        for _, callback in callbacks.values():
            callback(None)

    def _pump(self):
        if self._closed:
            return
        self._ensure_view()
        if not self._token[0]:
            return
        self._sync_geometry()
        lib = library()
        interval = 16 if self._shown or self._callbacks or self._loading or not self._ready else 250
        if self._timer.interval() != interval:
            self._timer.setInterval(interval)
        for _ in range(32):
            size = lib.ggwv_poll(self._token[0], self._buffer, len(self._buffer))
            if not size:
                break
            if size > len(self._buffer):
                if size > 2 * 1024 * 1024:
                    self._fail("Browser result exceeded its limit")
                    break
                self._buffer = ctypes.create_string_buffer(size)
                lib.ggwv_poll(self._token[0], self._buffer, len(self._buffer))
            try:
                self._event(json.loads(self._buffer.value))
            except (ValueError, UnicodeError):
                self._fail("Invalid browser result")
                break
        now = time.monotonic()
        expired = [key for key, (deadline, _) in self._callbacks.items() if now >= deadline]
        for key in expired:
            entry = self._callbacks.pop(key, None)
            if entry:
                entry[1](None)
        if not self._ready and not self._error and now >= self._deadline:
            self._fail("uBlock Origin did not become ready in time")

    def _event(self, event):
        kind = event.get("type")
        if kind in ("script", "devtools"):
            entry = self._callbacks.pop(event.get("request"), None)
            if entry:
                entry[1](event.get("result") if event.get("ok") else None)
        elif kind == "ready":
            self._extension_id = str(event["extensionId"])
            _extension_ids.add(self._extension_id)
            install_file = STATE_ROOT / "web-extensions/install.json"
            try:
                info = json.loads(install_file.read_text(encoding="utf-8"))
                if info.get("extension_id") != self._extension_id:
                    info["extension_id"] = self._extension_id
                    temporary = install_file.with_suffix(".tmp")
                    temporary.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
                    temporary.replace(install_file)
            except (OSError, ValueError, TypeError):
                pass
            self._check_background()
        elif kind == "url":
            value = QUrl(event["url"])
            if value != self._url:
                self._url = value
                self.urlChanged.emit()
            if self._repository_navigation:
                from backend.research_source_identity import public_url
                try:changed=public_url(value.toString())!=public_url(self._repository_navigation['final_url'])
                except ValueError:changed=True
                if changed:self._repository_navigation=None;self.repositoryNavigationChanged.emit()
            if self._ready:
                self._refresh_blocker()
        elif kind == "title":
            self._title = event["title"]
            self.titleChanged.emit()
        elif kind == "history":
            self._history = (event["back"], event["forward"])
            self.historyChanged.emit()
        elif kind == "load":
            self._loading = event["status"] == 0
            self._repository_navigation_event(event)
            self.loadingStateChanged.emit()
            self.loadingChanged.emit({"status": event["status"], "url": event.get("url", self._url.toString())})
        elif kind == "download":
            self.downloadFinished.emit(dict(event))
        elif kind == "newtab":
            self.newWindowRequested.emit(event["url"])
        elif kind == "popup":
            self.popupRequested.emit()
        elif kind == "close" and self._popup_opener is not None:
            self.popupClosed.emit()
        elif kind == "blocked":
            self._repository_pending=None;self._repository_navigation=None;self.repositoryNavigationChanged.emit()
            self.loadingChanged.emit({"status": 3, "url": self._url.toString(), "errorString": "Blocked URL"})
        elif kind in ("error", "fatal"):
            self._repository_pending=None;self._repository_navigation=None;self.repositoryNavigationChanged.emit()
            message = event.get("message") or ("Browser " + event.get("stage", "error") + " failed (" + str(event.get("code")) + ")")
            self._fail(message)

    def devtools(self, method, parameters, callback, *, session=""):
        self._sequence += 1
        request = self._sequence
        if len(self._callbacks) >= 128 or not self._token[0]:
            callback(None)
            return
        self._callbacks[request] = (time.monotonic() + 8, callback)
        ok = library().ggwv_devtools(self._token[0], request, method, json.dumps(parameters), session)
        if not ok:
            self._callbacks.pop(request, None)
            callback(None)

    def _background(self, expression, callback):
        script = "(async()=>{const u=(await import(chrome.runtime.getURL('js/background.js'))).default;return (" + expression + ");})()"
        self.devtools("Runtime.evaluate", {"expression": script, "awaitPromise": True, "returnByValue": True},
                      lambda result: callback(result.get("result", {}).get("value") if isinstance(result, dict) else None),
                      session=self._session)

    def _check_background(self):
        if self._checking or self._closed or self._error:
            return
        self._checking = True

        def check(result):
            self._checking = False
            if isinstance(result, dict) and result.get("ready"):
                self._ready = True
                self.blockerChanged.emit()
                # WebView2 has already connected this view to window.open().
                if self._popup_opener is None:
                    self._navigate()
            elif time.monotonic() < self._deadline:
                QTimer.singleShot(100, self._check_background)

        if self._session:
            # Importing an internal uBO module before start.js has evaluated can
            # change its module evaluation order. Observe an existing startup
            # marker first; only then read its already initialized module.
            def initialized(result):
                if (result or {}).get("result", {}).get("value") is True:
                    self._background("({ready:u.readyToFilter,css:typeof chrome.tabs.insertCSS})", check)
                else:
                    check(None)

            self.devtools("Runtime.evaluate", {
                "expression": "typeof globalThis.vAPI?.app?.onShutdown === 'function'",
                "returnByValue": True,
            }, initialized, session=self._session)
            return

        def targets(result):
            wanted = "chrome-extension://" + self._extension_id + "/background.html"
            target = next((item for item in (result or {}).get("targetInfos", []) if item.get("url") == wanted), None)
            if not target:
                check(None)
                return

            def attached(result):
                self._session = (result or {}).get("sessionId", "")
                self._checking = False
                if self._session:
                    self._check_background()
                else:
                    QTimer.singleShot(100, self._check_background)

            self.devtools("Target.attachToTarget", {"targetId": target["targetId"], "flatten": True}, attached)

        self.devtools("Target.getTargets", {}, targets)

    def _navigate(self):
        if self._ready and self._url.isValid() and not self._url.isEmpty():
            if not library().ggwv_navigate(self._token[0], self._url.toString()):
                self._fail("Navigation was refused")

    def _refresh_blocker(self):
        self._refresh_timer.start()

    def _read_blocker_state(self):
        if self._closed or not self._ready:
            return
        url = self._url.toString()

        def updated(enabled):
            if isinstance(enabled, bool) and self._url.toString() == url:
                self._enabled = enabled
                self.blockerChanged.emit()

        self._background("u.getNetFilteringSwitch(" + json.dumps(url) + ")", updated)

    @Slot()
    def toggleBlocker(self):
        if not self._ready or self._url.scheme() not in ("http", "https"):
            return
        url = json.dumps(self._url.toString())
        expression = "(u.toggleNetFilteringSwitch(" + url + ",''," + ("false" if self._enabled else "true") + "),u.getNetFilteringSwitch(" + url + "))"

        def toggled(enabled):
            if isinstance(enabled, bool):
                self._enabled = enabled
                self.blockerChanged.emit()
                self.reload()

        self._background(expression, toggled)

    @Slot()
    def openBlockerSettings(self):
        if self._ready:
            self.newWindowRequested.emit("chrome-extension://" + self._extension_id + "/dashboard.html")

    @Slot(str, QJSValue)
    def runJavaScript(self, script, callback):
        if not self._ready or len(script) > 1024 * 1024 or len(self._callbacks) >= 128:
            if callback.isCallable():
                callback.call([QJSValue("")])
            return
        self._sequence += 1
        request = self._sequence

        def done(result):
            engine = qmlEngine(self)
            if callback.isCallable() and engine:
                callback.call([engine.toScriptValue(result if result is not None else "")])

        self._callbacks[request] = (time.monotonic() + 8, done)
        if not library().ggwv_eval(self._token[0], request, script):
            self._callbacks.pop(request, None)
            done(None)

    @Slot()
    def reload(self):
        if self._ready:
            library().ggwv_command(self._token[0], 2)

    @Slot()
    def stop(self):
        if self._token[0]:
            library().ggwv_command(self._token[0], 3)

    @Slot()
    def goBack(self):
        if self._ready:
            library().ggwv_command(self._token[0], 0)

    @Slot()
    def goForward(self):
        if self._ready:
            library().ggwv_command(self._token[0], 1)

    @Slot()
    def close(self):
        if self._closed:
            return
        self._closed = True
        self._reset_repository_navigation()
        self._watch_focus(None)
        self._timer.stop()
        self._refresh_timer.stop()
        if self._session and self._token[0]:
            # Closing this view automatically releases its DevTools sessions.
            self._session = ""
        self._callbacks.clear()
        _release(self._token)


def register() -> bool:
    global _registered
    if not available():
        return False
    if not _registered:
        qmlRegisterType(WindowsFilteredWebView, "GG.NativeWeb", 1, 0, "GGNativeWebView")
        _registered = True
    return True
