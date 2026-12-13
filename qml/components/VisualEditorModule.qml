pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    readonly property bool narrow: width < 440

    property bool layoutLocked: true
    property string editorMode: "NORMAL"
    property string selectedSurface: ""
    property string surfaceRegistryJson: "[]"
    property string sourceText: ""
    property string sourcePath: ""
    property string sourceStatus: ""

    signal lockRequested(bool locked)
    signal modeRequested(string mode)
    signal surfaceRequested(string surfaceId)
    signal sourceSaveRequested(string source)
    signal sourceCloseRequested()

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

        GGText { colorKey: "ui.VisualEditorModule.1";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "EDITOR · LOCK / SOURCE"
            color: RuntimeTheme.GGTheme.bright
            font.family: "monospace"
            font.pixelSize: 13
            font.bold: true
        }

        Grid {
            width: parent.width
            columns: root.narrow ? 1 : 3
            columnSpacing: 7
            rowSpacing: root.narrow ? 8 : 0

            GgButton { property string uiColorScope: "ui.control.VisualEditorModule.1";
                text: root.layoutLocked ? "UNLOCK LAYOUT" : "LOCK LAYOUT"
                checkable: true
                checked: !root.layoutLocked
                onClicked: root.lockRequested(!root.layoutLocked)
            }

            GgButton { property string uiColorScope: "ui.control.VisualEditorModule.2";
                text: "NORMAL"
                checkable: true
                checked: root.editorMode === "NORMAL"
                onClicked: root.modeRequested("NORMAL")
            }

            GgButton { property string uiColorScope: "ui.control.VisualEditorModule.3";
                text: "SHOW SOURCE"
                checkable: true
                checked: root.editorMode === "SOURCE"
                onClicked: root.modeRequested("SOURCE")
            }
        }

        GGText { colorKey: "ui.VisualEditorModule.2";
            width: parent.width
            text: root.layoutLocked
                ? "Locked is the safe default. Unlocking exposes six-dot move bars and diagonal corner resize handles."
                : "Unlocked presentation mode. Geometry is saved to the active profile, while the current UI components remain the renderer."
            color: root.layoutLocked ? RuntimeTheme.GGTheme.muted : RuntimeTheme.GGTheme.positive
            wrapMode: Text.WordWrap
            font.family: "monospace"
            font.pixelSize: 10
        }

        Rectangle {
            width: parent.width
            height: 1
            color: RuntimeTheme.GGTheme.line
        }

        GGText { colorKey: "ui.VisualEditorModule.3";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "SELECT SURFACE · " + (root.selectedSurface.length
                ? root.selectedSurface
                : "none")
            color: RuntimeTheme.GGTheme.accent
            font.family: "monospace"
            font.pixelSize: 11
            font.bold: true
        }

        Flow {
            width: parent.width
            spacing: 5

            Repeater {
                model: root.rows()
                delegate: GgButton { property string uiColorScope: "ui.control.VisualEditorModule.4";
                    required property var modelData
                    text: String(modelData.title || modelData.id || "SURFACE")
                    width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                    wrapText: root.narrow
                    checkable: true
                    checked: root.selectedSurface === String(modelData.id || "")
                    onClicked: root.surfaceRequested(String(modelData.id || ""))
                }
            }
        }

        Grid {
            objectName: "settingsSourcePathRow"
            verticalItemAlignment: root.narrow ? Grid.AlignTop : Grid.AlignVCenter
            columns: root.narrow ? 1 : 2
            rowSpacing: root.narrow ? 8 : 0
            columnSpacing: 8
            width: parent.width

            GGText { colorKey: "ui.VisualEditorModule.4";
                text: root.sourcePath.length
                    ? root.sourcePath
                    : "Select a surface to load its source buffer."
                color: RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 10
                elide: Text.ElideMiddle
                width: root.narrow ? parent.width : Math.max(80, parent.width - 160)
            }

            GgButton { property string uiColorScope: "ui.control.VisualEditorModule.5";
                text: "CLOSE SOURCE"
                width: 112
                height: 24
                enabled: root.editorMode === "SOURCE"
                onClicked: root.sourceCloseRequested()
            }
        }

        ScrollView {
            width: parent.width
            height: Math.max(150, Math.min(430, root.height - 135))
            clip: true
            ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.VisualEditorModule.GgScrollBar.6";}

            TextArea {
                id: sourceEditor
                width: Math.max(80, parent.width - 8)
                height: Math.max(parent.height, contentHeight + 14)
                text: root.sourceText
                enabled: root.editorMode === "SOURCE"
                color: "#d9e0e7"
                selectedTextColor: RuntimeTheme.GGTheme.bright
                selectionColor: RuntimeTheme.GGTheme.line
                font.family: "monospace"
                font.pixelSize: 10
                wrapMode: TextEdit.NoWrap
                selectByMouse: true
                background: Rectangle {
                    color: "#0d0f10"
                    border.color: sourceEditor.activeFocus
                        ? RuntimeTheme.GGTheme.dim
                        : RuntimeTheme.GGTheme.line
                    border.width: 1
                }
            }
        }

        Grid {
            width: parent.width
            columns: root.narrow ? 1 : 2
            columnSpacing: 8
            rowSpacing: root.narrow ? 8 : 0
            verticalItemAlignment: root.narrow ? Grid.AlignTop : Grid.AlignVCenter

            GgButton { property string uiColorScope: "ui.control.VisualEditorModule.6";
                text: "SAVE BUFFER"
                enabled: root.selectedSurface.length > 0
                    && root.editorMode === "SOURCE"
                onClicked: root.sourceSaveRequested(sourceEditor.text)
            }

            GGText { colorKey: "ui.VisualEditorModule.5";
                width: root.narrow ? parent.width : implicitWidth
                wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
                text: root.sourceStatus.length
                    ? root.sourceStatus
                    : "profile-local buffer · canonical write authority: NONE"
                color: root.sourceStatus.indexOf("FAIL") >= 0
                    ? "#d18b8b"
                    : RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 10
            }
        }
    }
    }
}
