import QtQuick
import "." as RuntimeTheme

// Visual sibling of Wallet and Settings. The lab still owns the content.
FocusScope {
    id: root
    required property string title
    property var compass: null
    property string closeLabel: "STÄNG"
    property string actionLabel: ""
    property bool actionEnabled: true
    signal actionRequested()
    property int minimumWidth: 320
    property int minimumHeight: 220
    property int panelWidth: 864
    property int panelHeight: 520
    property real savedX: -1
    property real savedY: -1
    property bool maximized: false
    property bool opened: false
    property Item previousFocus
    readonly property bool labPanel: true
    readonly property Item activationSurface: root
    readonly property alias body: content
    readonly property var shell: root.Window.window
    // Keep GG's title drag area and frame resize handles outside the panel.
    readonly property real topInset: shell ? (shell.floatingPanelTop || 0) : 0
    readonly property real edge: shell ? (shell.floatingPanelEdge || 0) : 0
    readonly property real availableWidth: parent ? Math.max(0, parent.width - 2 * edge) : 0
    readonly property real availableHeight: parent ? Math.max(0, parent.height - topInset - edge) : 0
    signal dismissed()

    visible: opened && !!parent
    clip: true
    width: maximized ? availableWidth : Math.min(panelWidth, availableWidth)
    height: maximized ? availableHeight : Math.min(panelHeight, availableHeight)
    x: edge + (savedX < 0 ? Math.round((availableWidth - width) / 2) : Math.min(savedX, availableWidth - width))
    y: topInset + (savedY < 0 ? Math.round((availableHeight - height) / 2) : Math.min(savedY, availableHeight - height))
    Accessible.role: Accessible.Pane
    Accessible.name: title

    function present() {
        if (!opened && shell && typeof shell.floatingFocusCandidate === "function")
            previousFocus = shell.floatingFocusCandidate(root)
        opened = true
        activate()
    }
    function dismiss() {
        if (!opened) return
        var owned = activeFocus
        dismissed()
        opened = false
        if (shell && typeof shell.restoreFloatingFocus === "function")
            shell.restoreFloatingFocus(root, previousFocus, owned)
        previousFocus = null
    }
    function activate(position) {
        if (!visible || !parent) return
        var siblings = parent.children
        for (var i = 0; i < siblings.length; ++i) {
            var other = siblings[i]
            if (other === root || !other.visible || !other.activationSurface) continue
            if (position && other.z > z) {
                var area = other.activationSurface
                if (area.contains(area.mapFromItem(null, position.x, position.y))) return
            }
        }
        if (shell && typeof shell.raiseFloatingPanel === "function")
            shell.raiseFloatingPanel(root)
        else {
            // Standalone Logiklabb has no application panel manager.
            for (var j = 0; j < siblings.length; ++j)
                if (siblings[j].activationSurface) siblings[j].z = 1
            z = 2
            focus = true
        }
    }
    Keys.onEscapePressed: dismiss()
    onActiveFocusChanged: if (activeFocus) activate()
    TapHandler {
        acceptedButtons: Qt.AllButtons
        onPressedChanged: if (pressed) root.activate(point.scenePosition)
    }
    Rectangle {
        anchors.fill: parent
        color: RuntimeTheme.GGTheme.canvas
        border.color: root.compass ? root.compass.gilt : root.activeFocus ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.dim
        radius: 4
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: function(wheel) { wheel.accepted = true }
        }
    }
    Rectangle {
        id: bar
        anchors { top: parent.top; left: parent.left; right: parent.right; margins: 1 }
        height: 32
        color: root.compass ? "#242424" : RuntimeTheme.GGTheme.panel
        GGText {
            anchors { left: parent.left; leftMargin: 10; right: actions.left; verticalCenter: parent.verticalCenter }
            text: root.title
            color: root.compass ? root.compass.cream : RuntimeTheme.GGTheme.bright
            font.family: root.compass ? "Georgia" : Qt.application.font.family
            font.pixelSize: 12
            elide: Text.ElideRight
        }
        MouseArea {
            objectName: root.objectName + "Title"
            preventStealing: true
            anchors { left: parent.left; right: actions.left; top: parent.top; bottom: parent.bottom }
            cursorShape: root.maximized ? Qt.ArrowCursor : Qt.SizeAllCursor
            property point start
            onPressed: function(mouse) { start = Qt.point(mouse.x, mouse.y) }
            onPositionChanged: function(mouse) {
                if (!pressed || root.maximized) return
                root.savedX = Math.max(0, Math.min(root.availableWidth - root.width, root.x - root.edge + mouse.x - start.x))
                root.savedY = Math.max(0, Math.min(root.availableHeight - root.height, root.y - root.topInset + mouse.y - start.y))
            }
            onDoubleClicked: root.maximized = !root.maximized
        }
        Row {
            id: actions
            anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
            spacing: 4
            GgButton {
                compass: root.compass
                objectName: root.objectName + "Action"
                visible: root.actionLabel.length > 0
                enabled: root.actionEnabled
                text: root.actionLabel
                height: 24
                onClicked: root.actionRequested()
            }
            GgButton {
                compass: root.compass
                objectName: root.objectName + "Maximize"
                text: root.maximized ? "ÅTERSTÄLL" : "MAXIMERA"
                height: 24
                onClicked: root.maximized = !root.maximized
            }
            GgButton {
                compass: root.compass
                objectName: root.objectName + "Close"
                text: root.closeLabel
                height: 24
                onClicked: root.dismiss()
            }
        }
    }
    Item {
        id: content
        anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom }
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        anchors.bottomMargin: root.maximized ? 1 : 14
        clip: true
    }
    MouseArea {
        objectName: root.objectName + "Grip"
        preventStealing: true
        visible: !root.maximized
        anchors { right: parent.right; bottom: parent.bottom }
        width: 22
        height: 18
        cursorShape: Qt.SizeFDiagCursor
        property point offset
        onPressed: function(mouse) {
            root.savedX = root.x - root.edge
            root.savedY = root.y - root.topInset
            offset = Qt.point(width - mouse.x, height - mouse.y)
        }
        onPositionChanged: function(mouse) {
            if (!pressed) return
            var pos = mapToItem(root, mouse.x, mouse.y)
            root.panelWidth = Math.max(root.minimumWidth, Math.min(root.availableWidth - root.savedX, pos.x + offset.x))
            root.panelHeight = Math.max(root.minimumHeight, Math.min(root.availableHeight - root.savedY, pos.y + offset.y))
        }
        GGText {
            anchors.centerIn: parent
            text: "◢"
            color: RuntimeTheme.GGTheme.muted
            font.pixelSize: 12
        }
    }
}
