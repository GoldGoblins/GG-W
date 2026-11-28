import QtQuick
import QtWebChannel
import QtWebEngine
import "." as RuntimeTheme

Item {
    id: root
    objectName: "knowledgeLivingView"

    property string scenePreset: "cell"
    readonly property string effectivePreset: scenePreset === "mitochondrion" ? "mitochondrion" : "cell"
    readonly property url scenePage: Qt.resolvedUrl("../knowledge-cell/index.html"
                                                    + (effectivePreset === "mitochondrion" ? "?preset=mitochondrion" : ""))
    property bool ready: false
    property bool failed: false
    property string requestedPart: ""
    signal partActivated(string partId)
    signal unavailable()

    onEffectivePresetChanged: {
        ready = false
        failed = false
        if (!acceptsPart(requestedPart))
            requestedPart = ""
        startupTimer.restart()
    }

    function acceptsPart(partId) {
        return partId === "" || partId === "mitochondrion"
            || (effectivePreset === "cell" && (partId === "nucleus" || partId === "golgi"))
    }

    function selectPart(partId) {
        if (!acceptsPart(partId))
            return
        requestedPart = partId
        if (ready) {
            browser.runJavaScript("if (window.ggCell && window.ggCell.status().preset === "
                                  + JSON.stringify(effectivePreset) + ") window.ggCell.select("
                                  + JSON.stringify(partId) + ")")
        }
    }

    function fail() {
        if (failed)
            return
        failed = true
        ready = false
        unavailable()
    }

    QtObject {
        id: bridge
        WebChannel.id: "cellBridge"

        function selectPart(partId: string, preset: string) {
            if (root.ready && preset === root.effectivePreset && root.acceptsPart(partId)) {
                root.requestedPart = partId
                root.partActivated(partId)
            }
        }

        function setReady(ok: bool, preset: string) {
            if (preset !== root.effectivePreset)
                return
            if (!ok) {
                root.fail()
            } else if (!root.failed && !root.ready) {
                root.ready = true
                root.selectPart(root.requestedPart)
            }
        }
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
        objectName: "knowledgeLivingCellBrowser"
        anchors.fill: parent
        visible: root.ready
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
                root.fail()
        }
        onRenderProcessTerminated: function(terminationStatus, exitCode) { root.fail() }
        onNavigationRequested: function(request) {
            if (String(request.url) === String(root.scenePage))
                request.accept()
            else
                request.reject()
        }
        onNewWindowRequested: function(request) {}
        onContextMenuRequested: function(request) { request.accepted = true }
        onPermissionRequested: function(permission) { permission.deny() }
    }

    Timer {
        id: startupTimer
        interval: 10000
        running: !root.ready && !root.failed
        onTriggered: root.fail()
    }

    GGText {
        anchors.centerIn: parent
        width: Math.max(0, parent.width - 24)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        visible: !root.ready && !root.failed
        text: "Öppnar den levande bilden…"
        color: RuntimeTheme.GGTheme.muted
    }
}
