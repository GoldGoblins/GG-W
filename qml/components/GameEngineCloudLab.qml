import QtQuick
import QtWebChannel
import QtWebEngine
import "." as RuntimeTheme

Rectangle {
    id: root
    objectName: "gameEngineCloudLab"

    property bool paneLive: true
    property var surfaceHost: null
    property bool ready: false
    property bool failed: false
    property string errorText: ""
    readonly property url scenePage: Qt.resolvedUrl("engine/RelationCloud.html")
    readonly property bool sceneActive: paneLive && visible && ready && !failed
    color: RuntimeTheme.GGTheme.canvas
    border.width: 0

    function syncActive() {
        if (ready)
            browser.runJavaScript("if (window.ggRelationCloud) window.ggRelationCloud.setActive("
                                  + (sceneActive ? "true" : "false") + ")")
    }
    function cancelGpu() {
        if (surfaceHost && typeof surfaceHost.gameEngineCloudGpu === "function")
            surfaceHost.gameEngineCloudGpu("cancel", "")
        if (surfaceHost && typeof surfaceHost.gameEngineCloudCausal === "function")
            surfaceHost.gameEngineCloudCausal("close", "")
    }
    function syncTheme() {
        if (!ready) return
        var theme = RuntimeTheme.GGTheme
        var palette = ({clouds: theme.colors(16)})
        var keys = ["base", "canvas", "panel", "raised", "hover", "selected", "line", "edge", "bright",
                    "text", "muted", "dim", "accent", "info", "positive", "warning", "negative",
                    "blue", "cyan", "purple", "orange", "pink"]
        for (var i = 0; i < keys.length; ++i) palette[keys[i]] = String(theme[keys[i]])
        browser.runJavaScript("if (window.ggRelationCloud) window.ggRelationCloud.setTheme(" + JSON.stringify(palette) + ")")
    }
    function fail(message) {
        if (failed) return
        failed = true
        syncActive()
        ready = false
        errorText = String(message || "3D-vyn kunde inte starta.").slice(0, 240)
    }
    onSceneActiveChanged: {
        if (!sceneActive) cancelGpu()
        else if (surfaceHost && typeof surfaceHost.gameEngineCloudCausal === "function")
            surfaceHost.gameEngineCloudCausal("open", "")
        syncActive()
    }
    Component.onDestruction: {
        root.cancelGpu()
        if (ready)
            browser.runJavaScript("if (window.ggRelationCloud) window.ggRelationCloud.setActive(false)")
    }

    QtObject {
        id: bridge
        WebChannel.id: "cloudBridge"
        signal nativeFinished(string requestId, string result)
        signal checkpointReady(string job)
        readonly property bool checkpointEvents: !!root.surfaceHost
            && typeof root.surfaceHost.gameEngineCloudCheckpointReady === "function"

        function setReady(ok: bool, error: string) {
            if (!ok) {
                root.fail(error)
            } else if (!root.failed) {
                root.ready = true
                root.syncTheme()
                root.syncActive()
            }
        }

        function storage(action: string, payload: string): string {
            if (!root.surfaceHost || typeof root.surfaceHost.gameEngineCloudStorage !== "function")
                return JSON.stringify({status: "UNAVAILABLE", error: "STORAGE_HOST_UNAVAILABLE"})
            return root.surfaceHost.gameEngineCloudStorage(action, payload)
        }

        function gpu(action: string, payload: string): string {
            if (!root.surfaceHost || typeof root.surfaceHost.gameEngineCloudGpu !== "function")
                return JSON.stringify({status: "UNAVAILABLE", error: "GPU_HOST_UNAVAILABLE"})
            return root.surfaceHost.gameEngineCloudGpu(action, payload)
        }

        function native(action: string, payload: string): string {
            if (!root.surfaceHost || typeof root.surfaceHost.gameEngineCloudCausal !== "function")
                return JSON.stringify({status: "UNAVAILABLE", error: "CAUSAL_NATIVE_HOST_UNAVAILABLE"})
            return root.surfaceHost.gameEngineCloudCausal(action, payload)
        }
    }

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onGameEngineCloudCausalFinished(requestId, result) {
            bridge.nativeFinished(requestId, result)
        }
        function onGameEngineCloudCheckpointReady(job) { bridge.checkpointReady(job) }
    }

    Connections {
        target: RuntimeTheme.GGTheme
        function onRoleOverridesChanged() { root.syncTheme() }
        function onLegacyAccentChanged() { root.syncTheme() }
    }

    WebChannel {
        id: channel
        registeredObjects: [bridge]
    }
    WebEngineProfile {
        id: sceneProfile
        offTheRecord: true
    }
    WebEngineView {
        id: browser
        objectName: "gameEngineCloudBrowser"
        anchors.fill: parent
        anchors.margins: 0
        visible: root.ready && !root.failed
        url: root.scenePage
        profile: sceneProfile
        webChannel: channel
        backgroundColor: RuntimeTheme.GGTheme.canvas
        settings.javascriptEnabled: true
        settings.javascriptCanOpenWindows: false
        settings.localContentCanAccessRemoteUrls: false
        settings.localContentCanAccessFileUrls: true
        settings.webGLEnabled: true
        settings.errorPageEnabled: false
        settings.pluginsEnabled: false

        onLoadingChanged: function(request) {
            if (request.status === WebEngineView.LoadFailedStatus && String(request.url) === String(root.scenePage))
                root.fail("Den lokala 3D-vyn kunde inte laddas.")
        }
        onRenderProcessTerminated: function(terminationStatus, exitCode) {
            root.fail("3D-processen avslutades. Öppna LOGIKLABB igen för att försöka på nytt.")
        }
        onNavigationRequested: function(request) {
            if (String(request.url) === String(root.scenePage)) request.accept()
            else request.reject()
        }
        onNewWindowRequested: function(request) {}
        onContextMenuRequested: function(request) { request.accepted = true }
        onPermissionRequested: function(permission) { permission.deny() }
    }

    Timer {
        interval: 15000
        running: !root.ready && !root.failed
        onTriggered: root.fail("3D-vyn svarade inte. Öppna LOGIKLABB igen för att försöka på nytt.")
    }
    GGText {
        anchors.centerIn: parent
        width: Math.max(0, parent.width - 32)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        visible: !root.ready || root.failed
        text: root.failed ? "RELATIONSMOLN · " + root.errorText : "Öppnar 3D-relationsmolnet…"
        color: root.failed ? RuntimeTheme.GGTheme.warning : RuntimeTheme.GGTheme.text
        font.pixelSize: 13
    }
}
