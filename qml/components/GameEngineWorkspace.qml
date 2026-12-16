pragma ComponentBehavior: Bound

import QtQuick
import "." as RuntimeTheme

// Keep this chooser in the workbench. Neither child enters the QML object
// graph until explicitly selected; hidden game instances still initialize it.
Item {
    id: root
    objectName: "gameEngineWorkspace"
    property var surfaceHost: null
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4
    property bool paneLive: true
    property string selectedMode: "HOME"
    property string _pendingMode: ""
    property bool _closing: false
    property url gameSurfaceUrl: Qt.resolvedUrl("GameEngineSurface.qml")
    property url logicSurfaceUrl: Qt.resolvedUrl("GameEngineLogicLab.qml")
    readonly property string legend: _pendingMode.length ? "ÖPPNAR " + _pendingMode + "…" : selectedMode === "SPEL"
        ? ((gameLoader.item && gameLoader.item.legend) || "SPEL · LADDAR…")
        : selectedMode === "LOGIKLABB" ? "LOGIKLABB · RELATIONSDATA" : "VÄLJ SPEL ELLER LOGIKLABB"

    function leaveSelected() {
        if (gameLoader.item && typeof gameLoader.item.suspendRuntime === "function")
            gameLoader.item.suspendRuntime()
        if (labLoader.item && labLoader.item.running && root.surfaceHost
                && typeof root.surfaceHost.gameEngineLogicLabCancel === "function")
            root.surfaceHost.gameEngineLogicLabCancel()
    }
    function choose(mode) {
        if (["HOME", "SPEL", "LOGIKLABB"].indexOf(mode) < 0)
            return false
        if (root._pendingMode.length) {
            if (mode === root._pendingMode) return false
            root._pendingMode = mode
            return true
        }
        if (mode === root.selectedMode) return false
        // A floating lab still belongs to this workspace. Switching away
        // must not wait for the release of a surface that stays loaded.
        var oldItem = gameLoader.item || (labLoader.pinned ? null : labLoader.item)
        root.leaveSelected()
        if (oldItem && typeof oldItem.surfaceReleased === "function") {
            root._pendingMode = mode
            root.selectedMode = "HOME"
        } else {
            root.selectedMode = mode
        }
        return true
    }
    function finishRelease() {
        if (root._closing) return
        // The child's destruction signal comes before all its descendants have
        // been deleted. Activate the next surface only after that stack returns.
        Qt.callLater(function() {
            if (!root || root._closing || !root._pendingMode.length) return
            var mode = root._pendingMode
            root._pendingMode = ""
            root.selectedMode = mode
        })
    }
    function goHome() { return root.choose("HOME") }
    Component.onDestruction: { root._closing = true; root.leaveSelected() }

    Rectangle {
        anchors.fill: parent
        color: RuntimeTheme.GGTheme.panel
        border.color: root.frameBorder
        border.width: root.selectedMode === "LOGIKLABB" ? 0 : 1
        radius: root.selectedMode === "LOGIKLABB" ? 0 : root.frameRadius
    }

    Item {
        id: choices
        objectName: "gameEngineChoiceScreen"
        anchors.fill: parent
        visible: root.selectedMode === "HOME" && !root._pendingMode.length

        Column {
            anchors.centerIn: parent
            width: Math.max(0, Math.min(620, parent.width - 40))
            spacing: 18
            GGText {
                colorKey: "ui.GameEngineWorkspace.title"
                width: parent.width
                text: "GAME ENGINE"
                color: RuntimeTheme.GGTheme.accent
                font.family: "monospace"
                font.pixelSize: 20
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
            }
            GGText {
                colorKey: "ui.GameEngineWorkspace.choose"
                width: parent.width
                text: "Välj vad du vill öppna."
                color: RuntimeTheme.GGTheme.text
                font.pixelSize: 14
                horizontalAlignment: Text.AlignHCenter
            }
            Grid {
                id: choiceGrid
                width: parent.width
                columns: width >= 480 ? 2 : 1
                spacing: 16
                Repeater {
                    model: [
                        {mode: "SPEL", name: "gameEngineChooseGame", description: "Utforska spelvärlden och bygg vidare i spelet."},
                        {mode: "LOGIKLABB", name: "gameEngineChooseLogic", description: "Arbeta med virtuella kretsar och mät beräkningar."}
                    ]
                    delegate: Rectangle {
                        id: choiceCard
                        required property var modelData
                        width: (choiceGrid.width - (choiceGrid.columns - 1) * choiceGrid.spacing) / choiceGrid.columns
                        height: choiceContent.height + 32
                        color: RuntimeTheme.GGTheme.raised
                        border.color: RuntimeTheme.GGTheme.edge
                        radius: 3
                        Column {
                            id: choiceContent
                            x: 16; y: 16
                            width: parent.width - 32
                            spacing: 12
                            GgButton {
                                property string uiColorScope: "ui.control.GameEngineWorkspace.choice"
                                objectName: choiceCard.modelData.name
                                width: parent.width
                                implicitHeight: 40
                                text: choiceCard.modelData.mode
                                onClicked: root.choose(choiceCard.modelData.mode)
                            }
                            GGText {
                                colorKey: "ui.GameEngineWorkspace.description"
                                width: parent.width
                                text: choiceCard.modelData.description
                                color: RuntimeTheme.GGTheme.text
                                font.pixelSize: 13
                                wrapMode: Text.Wrap
                            }
                        }
                    }
                }
            }
        }
    }

    Item {
        id: header
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: visible ? 32 : 0
        visible: root.selectedMode === "SPEL" || root._pendingMode.length > 0
            || (root.selectedMode === "LOGIKLABB" && labLoader.status === Loader.Error)
        GgButton {
            property string uiColorScope: "ui.control.GameEngineWorkspace.back"
            objectName: "gameEngineBackToChoices"
            x: 8; anchors.verticalCenter: parent.verticalCenter
            text: "‹ TILL VALEN"
            width: 122
            onClicked: root.goHome()
        }
        GGText {
            colorKey: "ui.GameEngineWorkspace.section"
            anchors.left: parent.left
            anchors.leftMargin: 144
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            text: "GAME ENGINE / " + (root._pendingMode || root.selectedMode)
            color: RuntimeTheme.GGTheme.dim
            font.family: "monospace"
            font.pixelSize: 12
            elide: Text.ElideRight
        }
    }

    DeferredSurface {
        id: gameLoader
        objectName: "gameEngineGameLoader"
        anchors.fill: parent
        anchors.topMargin: header.height
        active: root.selectedMode === "SPEL"
        visible: active
        surfaceUrl: root.gameSurfaceUrl
        onLoaded: if (typeof item.surfaceReleased === "function") item.surfaceReleased.connect(root.finishRelease)
        surfaceProperties: ({
            surfaceHost: Qt.binding(function() { return root.surfaceHost }),
            frameBorder: Qt.binding(function() { return root.frameBorder }),
            frameRadius: Qt.binding(function() { return root.frameRadius }),
            paneLive: Qt.binding(function() { return root.paneLive && root.visible && root.selectedMode === "SPEL" })
        })
    }
    DeferredSurface {
        id: labLoader
        objectName: "gameEngineLabLoader"
        // A direct binding to item would feed back into Loader.active when
        // the last floating panel closes away from the lab.
        property bool pinned: false
        function syncPanels() { pinned = !!item && !!item.panelsOpen }
        anchors.fill: parent
        anchors.topMargin: 0
        active: root.selectedMode === "LOGIKLABB" || pinned
        visible: root.selectedMode === "LOGIKLABB"
        surfaceUrl: root.logicSurfaceUrl
        onLoaded: {
            syncPanels()
            if (typeof item.surfaceReleased === "function") item.surfaceReleased.connect(root.finishRelease)
            if (typeof item.workspaceNavigation !== "undefined") item.workspaceNavigation = true
            if (typeof item.backRequested === "function") item.backRequested.connect(root.goHome)
        }
        surfaceProperties: ({
            surfaceHost: Qt.binding(function() { return root.surfaceHost }),
            paneLive: Qt.binding(function() { return root.paneLive && root.visible && root.selectedMode === "LOGIKLABB" })
        })
    }
    Connections {
        target: labLoader.item
        ignoreUnknownSignals: true
        function onPanelsOpenChanged() { labLoader.syncPanels() }
    }
    GGText {
        colorKey: "ui.GameEngineWorkspace.loadError"
        anchors.centerIn: parent
        width: Math.max(0, parent.width - 40)
        visible: gameLoader.status === Loader.Error || labLoader.status === Loader.Error
        text: "Den valda delen kunde inte öppnas. Gå tillbaka till valen och försök igen."
        wrapMode: Text.Wrap
        color: RuntimeTheme.GGTheme.warning
    }
}
