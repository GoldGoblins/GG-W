pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    readonly property bool narrow: width < 440

    property string surfaceRegistryJson: "[]"
    property string selectedSurface: ""
    property bool layoutLocked: true

    signal surfaceSelected(string surfaceId)
    signal sourceRequested(string surfaceId)

    implicitHeight: body.implicitHeight + 20

    function rows() {
        try {
            var value = JSON.parse(root.surfaceRegistryJson || "[]")
            return value instanceof Array ? value : []
        } catch (err) {
            return []
        }
    }

    Flickable {
        id: narrowFlick
        objectName: "settingsNarrowScroll"
        anchors.fill: parent
        clip: root.narrow
        interactive: root.narrow
        onInteractiveChanged: {
            if (!interactive) contentY = 0
            else Qt.callLater(function() {
                if (root.Window.window) narrowFlick.revealFocus(root.Window.window.activeFocusItem)
            })
        }
        contentWidth: width
        contentHeight: body.implicitHeight + 20
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: GgScrollBar { visible: root.narrow && narrowFlick.contentHeight > narrowFlick.height }
        function revealFocus(item) {
            if (!root.narrow || !item) return
            var ancestor = item
            while (ancestor && ancestor !== body) ancestor = ancestor.parent
            if (!ancestor) return
            var position = item.mapToItem(body, 0, 0)
            var next = contentY
            if (position.y < next) next = position.y
            else if (position.y + item.height > next + height)
                next = position.y + item.height - height
            contentY = Math.max(0, Math.min(Math.max(0, contentHeight - height), next))
        }
        Connections {
            target: root.Window.window
            function onActiveFocusItemChanged() {
                narrowFlick.revealFocus(root.Window.window.activeFocusItem)
            }
        }
    Column {
        id: body
        width: parent.width
        spacing: 8

        GGText { colorKey: "ui.VisualSurfacesModule.1";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "SURFACES · MODULE REGISTRY"
            color: RuntimeTheme.GGTheme.bright
            font.family: "monospace"
            font.pixelSize: 13
            font.bold: true
        }

        GGText { colorKey: "ui.VisualSurfacesModule.2";
            width: parent.width
            text: "Every visual box is addressed by a stable surface id. The registry connects layout handles, Settings and both native chat motors to the same presentation object."
            color: RuntimeTheme.GGTheme.muted
            wrapMode: Text.WordWrap
            font.family: "monospace"
            font.pixelSize: 11
        }

        Rectangle {
            width: parent.width
            height: 1
            color: RuntimeTheme.GGTheme.line
        }

        Repeater {
            model: root.rows()
            delegate: Rectangle {
                required property var modelData
                width: body.width
                height: root.narrow ? Math.max(48, surfaceCopy.implicitHeight + surfaceActions.height + 18) : 48
                color: root.selectedSurface === String(modelData.id || "")
                    ? RuntimeTheme.GGTheme.raised
                    : RuntimeTheme.GGTheme.panel
                border.color: root.selectedSurface === String(modelData.id || "")
                    ? RuntimeTheme.GGTheme.dim
                    : RuntimeTheme.GGTheme.line
                border.width: 1
                radius: 2

                Column {
                    id: surfaceCopy
                    width: root.narrow ? Math.max(0, parent.width - 18) : implicitWidth
                    y: root.narrow ? 7 : Math.floor((parent.height - height) / 2)
                    anchors.left: parent.left
                    anchors.leftMargin: 9
                    spacing: 2

                    GGText { colorKey: "ui.VisualSurfacesModule.3";
                        width: root.narrow ? parent.width : implicitWidth
                        wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
                        text: String(modelData.title || modelData.id || "SURFACE")
                        color: RuntimeTheme.GGTheme.bright
                        font.family: "monospace"
                        font.pixelSize: 11
                        font.bold: true
                    }

                    GGText { colorKey: "ui.VisualSurfacesModule.4";
                        text: String(modelData.id || "") + "  ·  "
                            + String(modelData.sourcePath || "")
                        color: RuntimeTheme.GGTheme.dim
                        font.family: "monospace"
                        font.pixelSize: 9
                        elide: Text.ElideRight
                        width: root.narrow ? parent.width : Math.max(80, body.width - 180)
                    }
                }

                Row {
                    id: surfaceActions
                    y: root.narrow ? surfaceCopy.y + surfaceCopy.height + 4 : Math.floor((parent.height - height) / 2)
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    spacing: 5

                    GgButton { property string uiColorScope: "ui.control.VisualSurfacesModule.1";
                        text: "SELECT"
                        width: 58
                        height: 24
                        onClicked: root.surfaceSelected(String(modelData.id || ""))
                    }

                    GgButton { property string uiColorScope: "ui.control.VisualSurfacesModule.2";
                        text: "</>"
                        width: 38
                        height: 24
                        onClicked: root.sourceRequested(String(modelData.id || ""))
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    z: -1
                    onClicked: root.surfaceSelected(String(modelData.id || ""))
                }
            }
        }

        GGText { colorKey: "ui.VisualSurfacesModule.5";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: root.layoutLocked
                ? "LAYOUT LOCKED · unlock in EDITOR to move or resize surfaces"
                : "LAYOUT UNLOCKED · drag the six-dot bars or corner handles"
            color: root.layoutLocked ? RuntimeTheme.GGTheme.dim : RuntimeTheme.GGTheme.positive
            font.family: "monospace"
            font.pixelSize: 10
        }
    }
    }
}
