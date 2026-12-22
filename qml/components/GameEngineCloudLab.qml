import QtQuick
import "engine" as Adventure
import QtWebChannel
import QtWebEngine
import "." as RuntimeTheme
import "engine/WorldAtmosphere.js" as WorldAtmosphere

Rectangle {
    id: root
    objectName: "gameEngineCloudLab"

    property bool paneLive: true
    property real navigationHeight: 0
    property var surfaceHost: null
    property bool ready: false
    property bool failed: false
    property string errorText: ""
    readonly property url scenePage: Qt.resolvedUrl("engine/RelationCloud.html")
    readonly property var shellWindow: root.Window.window
    readonly property Item panelLayer: shellWindow ? (shellWindow.floatingPanelLayer || shellWindow.contentItem) : null
    readonly property bool modelFloating: modelPanel.opened
    readonly property bool gameOpen: imagePanel.opened
    readonly property bool panelsOpen: modelFloating || imagePanel.opened
    readonly property bool sceneActive: (modelFloating || (paneLive && visible)) && ready && !failed
    color: RuntimeTheme.GGTheme.canvas
    border.width: 0

    function floatModel() {
        if (!panelLayer || !ready || failed) return
        // Move the existing view between visible parents. Hiding it even
        // briefly would send a visibilitychange and stop the running work.
        modelPanel.present()
        browser.parent = modelPanel.body
        browser.forceActiveFocus()
    }

    LabFloatingPanel {
        id: modelPanel
        objectName: "cloudModelPanel"
        parent: root.panelLayer
        title: "LOGIKLABB · GEOMETRISK MODELL"
        closeLabel: "DOCKA"
        minimumWidth: 620
        minimumHeight: 450
        panelWidth: Math.max(minimumWidth, Math.min(1120, availableWidth * 0.78))
        panelHeight: Math.max(minimumHeight, Math.min(740, availableHeight * 0.8))
        onDismissed: browser.parent = root
    }
    LabFloatingPanel {
        id: imagePanel
        compass: bridge.islandScene ? overlay : null
        objectName: "cloudImagePanel"
        parent: root.panelLayer
        title: bridge.fireAvailable ? (bridge.fireScene ? "GG · ELD · WASD · DRA · R" : "GG · WASD · SPACE ↑ CTRL ↓" + (bridge.islandScene ? " · G SPELARE · K BIL · I NY · P RACER · SHIFT · E UTFORSKA · B/N " + (overlay.starFieldActive ? "ÅNGRA/GÖR OM" : "TID") + " · @1561" : "") + " · HÖGERDRA") : "AQUARIUS"
        actionLabel: bridge.fireAvailable && !root.failed ? (bridge.firePlaying ? "Ⅱ PAUSA" : "▶ SPELA") : ""
        actionEnabled: bridge.fireEnabled
        onActionRequested: bridge.fireRequested(!bridge.firePlaying)
        onDismissed: {
            bridge.cameraInput("stop", 0, 0, "")
            preview.source = ""
        }
    }
    Image {
        id: preview
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: overlay.pose.walking ? 63 : 18
            width: Math.min(780, parent.width * .91)
            height: inscription.implicitHeight + 22
            color: "#e0222222"
            border.color: "#a48a61"
            radius: 5
            z: 2
            visible: imagePanel.opened && bridge.islandScene && overlay.panel === '' && hideText.running
            Text {
                id: inscription
                anchors.centerIn: parent
                width: parent.width - 30
                color: overlay.cream
                font.family: "Georgia"
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: 16
            }
            Timer { id: hideText; interval: 14900 }
        }
        objectName: "cloudImagePreview"
        parent: imagePanel.body
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        cache: false
        smooth: true
        focus: true
        Adventure.RelationCloudHud {
            id: overlay
            objectName: "adventureTools"
            anchors.fill: projection
            z: 3
            visible: imagePanel.opened && bridge.islandScene && projection.active
            onVisibleChanged: if (!visible) panel = ""
            onPilot: function(kind,x,y,key) { bridge.cameraInput(kind,x,y,key) }
            onCommand: function(kind,amount,key) {
                preview.forceActiveFocus()
                bridge.cameraInput(kind,amount,0,key)
            }
        }
        function cameraKey(event, down) {
            if (!bridge.fireAvailable || (down && (event.modifiers & Qt.MetaModifier))) return
            var name = event.key === Qt.Key_Left ? "a" : event.key === Qt.Key_Right ? "d"
                     : event.key === Qt.Key_Up ? "w" : event.key === Qt.Key_Down ? "s"
                     : event.key === Qt.Key_Space ? "space" : event.key === Qt.Key_Control ? "control"
                     : event.key === Qt.Key_Shift ? "shift" : event.key === Qt.Key_Alt ? "alt"
                     : String.fromCharCode(event.key).toLowerCase()
            // Let the pilot press Alt before or after a movement key.
            // Leave Alt shortcuts outside flight to the enclosing window.
            if (down && (name === "alt" || (event.modifiers & Qt.AltModifier))) {
                if (!bridge.islandScene || overlay.pose.riding || !(overlay.pose.space || overlay.pose.flying)
                        || !/^([wasd]|space|control|shift|alt)$/.test(name)) return
            }
            if (overlay.visible && (event.key === Qt.Key_Escape || ["m","j","c","l","h"].indexOf(name) >= 0)) {
                if (down && !event.isAutoRepeat) overlay.press(event.key === Qt.Key_Escape ? "escape" : name)
                event.accepted = true
                return
            }
            if (overlay.visible && overlay.panel !== "") return
            if (overlay.visible && overlay.starFieldActive && (name === "b" || name === "n")
                    && !(event.modifiers & Qt.ControlModifier)) {
                if (down && !event.isAutoRepeat) overlay.pilot("chart",name === "b" ? -1 : 1,0,"world:history")
                event.accepted = true
                return
            }
            if (!/^([wasdrfebnvgpki]|space|control|shift|alt)$/.test(name)) return
            if (/^[ebnvgpki]$/.test(name) && (!bridge.islandScene || (event.modifiers & Qt.ControlModifier))) return
            if (name === "f" && (!bridge.islandScene || (event.modifiers & Qt.ControlModifier))) return
            if (bridge.fireScene && (name === "space" || name === "control" || name === "shift")) return
            event.accepted = true
            if (!event.isAutoRepeat) bridge.cameraInput("key", down ? 1 : 0, 0, name)
        }
        Keys.onPressed: event => cameraKey(event, true)
        Keys.onReleased: event => cameraKey(event, false)
        onActiveFocusChanged: if (!activeFocus && imagePanel.opened) bridge.cameraInput("stop", 0, 0, "")
        // Keep input and focus on the original panel. The projection receives
        // optical data only, with no WebChannel or second model instance.
        Loader {
            id: projection
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height * 16 / 9)
            height: width * 9 / 16
            active: bridge.hdActive && imagePanel.opened && !root.failed
            enabled: false
            sourceComponent: WebEngineView {
                objectName: "cloudImageProjection"
                profile: sceneProfile
                readonly property url page: Qt.resolvedUrl("engine/RelationCloudDisplay.html")
                url: page
                settings.focusOnNavigationEnabled: false
                settings.webGLEnabled: true
                settings.localContentCanAccessRemoteUrls: false
                settings.localContentCanAccessFileUrls: true
                settings.javascriptCanOpenWindows: false
                settings.pluginsEnabled: false
                onNavigationRequested: function(request) {
                    if (String(request.url) === String(page)) request.accept()
                    else request.reject()
                }
                onPermissionRequested: function(permission) { permission.deny() }
            }
        }
        MouseArea {
            anchors.fill: parent
            enabled: bridge.fireAvailable
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            cursorShape: overlay.pose.sight && (pressedButtons & Qt.RightButton) ? Qt.BlankCursor
                         : pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            property real dragRange: 0
            property real px: 0
            property real py: 0
            onPressed: function(mouse) {
                preview.forceActiveFocus()
                bridge.cameraInput("steer", mouse.button === Qt.RightButton ? 1 : -1, 0, "")
                dragRange = 0
                px = mouse.x
                py = mouse.y
            }
            onReleased: function(mouse) {
                bridge.cameraInput("steer", 0, 0, "")
                if (dragRange < 4 && mouse.button === Qt.LeftButton && bridge.islandScene) {
                    if (overlay.pose.space && projection.width > 0) {
                        const x = (mouse.x - projection.x) / projection.width
                        const y = (mouse.y - projection.y) / projection.height
                        if (x >= 0 && x <= 1 && y >= 0 && y <= 1)
                            bridge.cameraInput("pick", 2*x-1, 1-2*y, "")
                    } else overlay.press("e")
                }
            }
            onCanceled: bridge.cameraInput("stop", 0, 0, "")
            onPositionChanged: function(mouse) {
                if (!pressed) return
                dragRange += Math.abs(mouse.x - px) + Math.abs(mouse.y - py)
                if (dragRange < 4 && overlay.pose.space && (mouse.buttons & Qt.LeftButton)) return
                bridge.cameraInput("look", mouse.x - px, mouse.y - py, "")
                px = mouse.x
                py = mouse.y
            }
            onWheel: function(wheel) {
                bridge.cameraInput("wheel", 0, wheel.angleDelta.y / 120, "")
                wheel.accepted = true
            }
        }
    }
    // Sample the projected Qt texture for the inline view. No second 3D
    // scene, JS pixel transport or input owner. Clip to the scrolling panel.
    Item {
        parent: browser
        // QtWebEngine adds its own render delegate after component creation.
        // Keep the mirror above that delegate, including after a reparent.
        z: 1
        readonly property real scaleFactor: browser.zoomFactor
        readonly property rect area: bridge.insetArea
        visible: root.sceneActive && projection.active && !!projection.item
                 && width > 0 && height > 0
        enabled: false
        clip: true
        x: area.x * scaleFactor
        y: Math.max(area.y, bridge.insetTop) * scaleFactor
        width: area.width * scaleFactor
        height: Math.max(0, Math.min(area.y + area.height, bridge.insetBottom) * scaleFactor - y)
        ShaderEffectSource {
            objectName: "cloudImageInset"
            sourceItem: parent.visible ? projection.item : null
            width: parent.width
            height: parent.area.height * parent.scaleFactor
            y: parent.area.y * parent.scaleFactor - parent.y
            textureSize: Qt.size(384, 216)
            smooth: true
        }
    }
    GgButton {
        anchors.centerIn: parent
        visible: root.modelFloating && !root.failed
        text: "DOCKA MODELLEN HÄR"
        onClicked: modelPanel.dismiss()
    }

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
        readonly property int navigationInset: root.modelFloating ? 0 : Math.ceil(root.navigationHeight / browser.zoomFactor)
        signal nativeFinished(string requestId, string result)
        signal checkpointReady(string job)
        signal fireRequested(bool play)
        signal cameraInput(string kind, real dx, real dy, string key)
        readonly property var sceneEnvironment: WorldAtmosphere.labEnvironment()
        property bool islandScene: false
        property bool fireScene: false
        property bool fireAvailable: false
        property bool firePlaying: false
        property bool fireEnabled: false
        property bool hdActive: false
        readonly property bool imageOpen: imagePanel.opened
        property rect insetArea: Qt.rect(0,0,0,0)
        property real insetTop: 0
        property real insetBottom: 0
        function inset(x: real, y: real, w: real, h: real, top: real, bottom: real) {
            if (!imageOpen || !hdActive) return
            insetArea = Qt.rect(x,y,w,h)
            insetTop = top
            insetBottom = bottom
        }
        onImageOpenChanged: if (!imageOpen) insetArea = Qt.rect(0,0,0,0)
        onHdActiveChanged: if (!hdActive) insetArea = Qt.rect(0,0,0,0)

        function showAdventure(data: string) {
            if (data.length < 65536) overlay.receive(data)
        }
        function showInscription(line: string) {
            hideText.stop()
            inscription.text = line.slice(0, 420)
            if (inscription.text.length) hideText.start()
        }
        function setFireControls(available: bool, playing: bool, enabled: bool, fire: bool, hd: bool, island: bool) {
            islandScene = island
            hdActive = hd
            fireScene = fire
            fireAvailable = available
            firePlaying = playing
            fireEnabled = enabled
        }
        function clearAquariusImage() {
            if (imagePanel.opened) imagePanel.dismiss()
        }

        function aquariusImage(data: string, open: bool) {
            if (!root.panelLayer || (!open && !imageOpen)) return
            // PNG signature and IHDR for exactly the five local 16:9 sizes,
            // widths 320, 256, 192, 160 and 128. No file or network URLs.
            if (data.length > 330000 || !data.startsWith("data:image/png;base64,")
                    || !/^iVBORw0KGgoAAAANSUhEUgAAA(UAAAAC0|QAAAACQ|MAAAABs|KAAAABa|IAAAABI)[A-Za-z0-9+/]+={0,2}$/.test(data.slice(22))) return
            preview.source = data
            if (open) {
                imagePanel.present()
                preview.forceActiveFocus()
            }
        }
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
        parent: root.modelFloating ? modelPanel.body : root
        visible: !root.ready || root.failed
        text: root.failed ? "RELATIONSMOLN · " + root.errorText : "Öppnar 3D-relationsmolnet…"
        color: root.failed ? RuntimeTheme.GGTheme.warning : RuntimeTheme.GGTheme.text
        font.pixelSize: 13
    }
}
