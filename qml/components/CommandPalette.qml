pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

FocusScope {
    id: root

    property var commands: []
    property string query: ""
    property string statusMessage: ""
    property string title: "COMMAND PALETTE"
    property string placeholderText: "Type a command..."
    property string footerHint: "Ctrl+Shift+P / F1"
    signal commandRequested(string commandId)
    signal dismissed()
    signal activated()
    onActiveFocusChanged: if (activeFocus) root.activated()
    readonly property Item activationSurface: palettePanel

    function activatePanel(scenePosition) {
        if (scenePosition && root.parent) {
            var siblings = root.parent.children
            for (var i = 0; i < siblings.length; ++i) {
                var other = siblings[i]
                if (other === root || !other.visible || other.z <= root.z || other.activationSurface === undefined)
                    continue
                var surface = other.activationSurface
                var local = surface.mapFromItem(null, scenePosition.x, scenePosition.y)
                if (local.x >= 0 && local.y >= 0 && local.x < surface.width && local.y < surface.height)
                    return
            }
        }
        root.focus = true
        root.activated()
    }

    focus: visible
    visible: false

    function searchText(value) {
        var text = String(value || "").toLowerCase()
        if (text.normalize)
            text = text.normalize("NFD")
        return text.replace(/[\u0300-\u036f]/g, "").replace(/[åä]/g, "a").replace(/ö/g, "o")
    }

    function filteredCommands() {
        var words = root.searchText(root.query).match(/[a-z0-9_]+/g) || []
        var ignored = ["jag", "vill", "att", "en", "ett", "for", "till", "med", "och", "i", "pa", "kan", "du"]
        words = words.filter(function(word) { return ignored.indexOf(word) < 0 })
        var source = root.commands || []
        if (words.length === 0)
            return source
        return source.filter(function(row) {
            row = row || {}
            var aliases = row.aliases instanceof Array ? row.aliases.join(" ") : row.aliases
            var text = root.searchText([row.id, row.label, row.category, row.description,
                row.keybinding, aliases, row.parameterText, row.example].join(" "))
            return words.every(function(word) { return text.indexOf(word) >= 0 })
        })
    }

    function selectedDescription() {
        var rows = root.filteredCommands()
        if (!rows.length)
            return ""
        var index = Math.max(0, Math.min(resultList.currentIndex, rows.length - 1))
        return String(rows[index].description || "")
    }

    function selectedCommandId() {
        var rows = root.filteredCommands()
        if (!rows.length)
            return ""
        var index = Math.max(0, Math.min(resultList.currentIndex, rows.length - 1))
        return String(rows[index].id || "")
    }

    function selectCommandId(commandId) {
        if (!commandId)
            return false
        var rows = root.filteredCommands()
        for (var i = 0; i < rows.length; ++i) {
            if (String(rows[i].id || "") === commandId) {
                resultList.currentIndex = i
                return true
            }
        }
        return false
    }

    function executeCurrent() {
        var rows = root.filteredCommands()
        if (rows.length === 0)
            return
        var index = resultList.currentIndex
        if (index < 0 || index >= rows.length)
            index = 0
        var row = rows[index] || {}
        var commandId = String(row.id || "")
        if (!commandId.length)
            return
        if (row.available === false) {
            root.statusMessage = String(row.unavailableReason || "Kommandot är inte tillgängligt här.")
            return
        }
        root.statusMessage = ""
        root.commandRequested(commandId)
    }

    onVisibleChanged: {
        if (!visible)
            return
        root.activatePanel()
        root.query = ""
        resultList.currentIndex = 0
        Qt.callLater(function() {
            if (root.visible && root.focus)
                commandField.forceActiveFocus()
        })
    }

    Item {
        id: palettePanel
        TapHandler {
        acceptedButtons: Qt.AllButtons
        gesturePolicy: TapHandler.DragThreshold
        onPressedChanged: if (pressed) root.activatePanel(point.scenePosition)
    }
        z: 1
        width: Math.min(720, Math.max(340, root.width - 40))
        height: Math.min(560, Math.max(240, root.height - 40))
        x: (parent.width - width) / 2
        y: 54

        Item {
            id: commandGrip
            z: 3
            anchors.right: parent.right
            anchors.rightMargin: 48
            anchors.top: parent.top
            anchors.topMargin: -8
            width: gripDots.implicitWidth + 8
            height: 18

            GGText {
                id: gripDots
                objectName: "commandPaletteDragBar"
                anchors.centerIn: parent
                text: "\u22ee\u22ee"
                colorCustomizable: false
                color: RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 11

                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -4
                    onPressed: function(mouse) {
                        root.activatePanel(mapToItem(null, mouse.x, mouse.y))
                    }
                    drag.target: palettePanel
                    drag.smoothed: false
                    drag.minimumX: 0
                    drag.minimumY: 0
                    drag.maximumX: Math.max(0, root.width - palettePanel.width)
                    drag.maximumY: Math.max(0, root.height - palettePanel.height)
                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                }
            }
        }

        GgFrame { id: commandFrame; property string uiColorScope: "ui.widget.CommandPalette.GgFrame.1";
            anchors.fill: parent
            leftLegend: root.title
            rightLegend: "ESC"
            topGaps: [{start: commandGrip.x - 4, end: commandGrip.x + commandGrip.width + 4}]
            backgroundColor: RuntimeTheme.GGTheme.panel
            borderColor: RuntimeTheme.GGTheme.edge

            Column {
                parent: commandFrame.contentItem
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                anchors.topMargin: 22
                anchors.bottomMargin: 10
                spacing: 8

                GgField { property string uiColorScope: "ui.widget.CommandPalette.GgField.2";
                    id: commandField
                    objectName: "commandPaletteField"
                    width: parent.width
                    height: 30
                    placeholderText: root.placeholderText
                    text: root.query
                    onTextChanged: {
                        root.statusMessage = ""
                        root.query = text
                        resultList.currentIndex = 0
                    }
                    onAccepted: root.executeCurrent()

                    Keys.onPressed: function(event) {
                        if (event.key === Qt.Key_Down) {
                            resultList.currentIndex = Math.min(
                                resultList.count - 1,
                                resultList.currentIndex + 1
                            )
                            event.accepted = true
                        } else if (event.key === Qt.Key_Up) {
                            resultList.currentIndex = Math.max(
                                0,
                                resultList.currentIndex - 1
                            )
                            event.accepted = true
                        } else if (event.key === Qt.Key_Escape) {
                            root.dismissed()
                            event.accepted = true
                        }
                    }
                }

                GGText { id: resultCount; colorKey: "ui.CommandPalette.1";
                    width: parent.width
                    text: root.filteredCommands().length + " träffar · ↑ ↓ välj · Enter öppna"
                    color: RuntimeTheme.GGTheme.dim
                    font.family: "monospace"
                    font.pixelSize: 10
                }

                ListView {
                    id: resultList
                    width: parent.width
                    height: Math.max(120, parent.height - commandField.height - resultCount.height - footerRow.height - parent.spacing * 3)
                    clip: true
                    spacing: 3
                    currentIndex: 0
                    model: root.filteredCommands()
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.CommandPalette.GgScrollBar.3";}

                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: resultList.width - 8
                        height: 42
                        color: index === resultList.currentIndex
                            ? RuntimeTheme.GGTheme.line
                            : commandHit.containsMouse
                                ? RuntimeTheme.GGTheme.raised
                                : RuntimeTheme.GGTheme.panel
                        border.width: 1
                        border.color: index === resultList.currentIndex
                            ? RuntimeTheme.GGTheme.dim
                            : RuntimeTheme.GGTheme.line
                        radius: 2

                        GGText { colorKey: "ui.CommandPalette.2";
                            id: commandLabel
                            objectName: "commandPaletteResultLabel"
                            width: palettePanel.width < 520 ? Math.max(0, commandShortcut.x - x - 8) : implicitWidth
                            elide: Text.ElideRight
                            anchors.left: parent.left
                            anchors.leftMargin: 9
                            anchors.verticalCenter: parent.verticalCenter
                            text: String(modelData.label || modelData.id || "COMMAND")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.bright
                            font.family: "monospace"
                            font.pixelSize: 11
                            font.bold: index === resultList.currentIndex
                        }

                        GGText { colorKey: "ui.CommandPalette.3";
                            id: commandShortcut
                            objectName: "commandPaletteResultShortcut"
                            width: palettePanel.width < 520 ? Math.min(implicitWidth, parent.width * 0.35) : implicitWidth
                            elide: Text.ElideRight
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            text: String(modelData.keybinding || modelData.category || "")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.accent
                            font.family: "monospace"
                            font.pixelSize: 10
                        }

                        GGText { colorKey: "ui.CommandPalette.4";
                            anchors.left: parent.left
                            anchors.leftMargin: 9
                            anchors.right: parent.right
                            anchors.rightMargin: 145
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 4
                            text: String(modelData.description || "")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.dim
                            font.family: "monospace"
                            font.pixelSize: 8
                            elide: Text.ElideRight
                        }

                        MouseArea {
                    onPressed: function(mouse) { root.activatePanel(mapToItem(null, mouse.x, mouse.y)) }
                            id: commandHit
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: resultList.currentIndex = index
                            onClicked: root.executeCurrent()
                        }
                    }
                }

                Row {
                    id: footerRow
                    width: parent.width
                    spacing: 8

                    GgButton { property string uiColorScope: "ui.control.CommandPalette.1";
                        id: footerClose
                        text: "CLOSE"
                        onClicked: root.dismissed()
                    }

                    GGText { colorKey: "ui.CommandPalette.5";
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(0, parent.width - footerClose.width - parent.spacing)
                        text: root.statusMessage || root.selectedDescription() || root.footerHint
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        color: "#6f7882"
                        font.family: "monospace"
                        font.pixelSize: 10
                    }
                }
            }
        }
    }
}
