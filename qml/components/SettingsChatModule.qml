pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    readonly property bool narrow: width < 440

    property bool showOpenTabInInput: false
    property string engineTarget: "GROK_TUI"
    signal showOpenTabInInputChangedByUser(bool value)
    signal engineTargetChangedByUser(string value)

    implicitHeight: Math.max(168, body.implicitHeight + 34)

    GgFrame { property string uiColorScope: "ui.widget.SettingsChatModule.GgFrame.1";
        anchors.fill: parent
        leftLegend: "CHAT"
        rightLegend: "MOTOR"
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: RuntimeTheme.GGTheme.edge
    }

    Column {
        id: body
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 22
        anchors.bottomMargin: 12
        spacing: 8

        GGText { colorKey: "ui.SettingsChatModule.1";
            text: "Engine"
            color: RuntimeTheme.GGTheme.text
            font.family: "monospace"
            font.pixelSize: 12
        }

        Flow {
            width: parent.width
            spacing: 0
            height: childrenRect.height

            GGText { colorKey: "ui.SettingsChatModule.2";
                objectName: "settingsEngineGrok"
                id: engineGrokChoice
                activeFocusOnTab: visible && enabled
                Accessible.role: Accessible.RadioButton
                Accessible.name: "GROK TUI"
                Accessible.checkable: true
                Accessible.checked: root.engineTarget === "GROK_TUI"
                function activateChoice() {
                    if (enabled && visible) root.engineTargetChangedByUser("GROK_TUI")
                }
                Accessible.onPressAction: engineGrokChoice.activateChoice()
                Accessible.onToggleAction: engineGrokChoice.activateChoice()
                Keys.onPressed: function(event) {
                    if (!event.isAutoRepeat && (event.key === Qt.Key_Return
                            || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)) {
                        engineGrokChoice.activateChoice()
                        event.accepted = true
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: -2
                    color: "transparent"
                    border.width: parent.activeFocus ? 1 : 0
                    border.color: RuntimeTheme.GGTheme.bright
                }
                text: "GROK TUI"
                color: root.engineTarget === "GROK_TUI"
                    ? RuntimeTheme.GGTheme.text
                    : RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 12
                font.bold: root.engineTarget === "GROK_TUI"

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        parent.forceActiveFocus(Qt.MouseFocusReason)
                        parent.activateChoice()
                    }
                }
            }
            GGText { colorKey: "ui.SettingsChatModule.3";
                text: " | "
                color: RuntimeTheme.GGTheme.muted
                font.family: "monospace"
                font.pixelSize: 12
            }
            GGText { colorKey: "ui.SettingsChatModule.4";
                objectName: "settingsEngineGpt"
                id: engineGptChoice
                activeFocusOnTab: visible && enabled
                Accessible.role: Accessible.RadioButton
                Accessible.name: "GPTUI"
                Accessible.checkable: true
                Accessible.checked: root.engineTarget === "GPT_TUI"
                function activateChoice() {
                    if (enabled && visible) root.engineTargetChangedByUser("GPT_TUI")
                }
                Accessible.onPressAction: engineGptChoice.activateChoice()
                Accessible.onToggleAction: engineGptChoice.activateChoice()
                Keys.onPressed: function(event) {
                    if (!event.isAutoRepeat && (event.key === Qt.Key_Return
                            || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)) {
                        engineGptChoice.activateChoice()
                        event.accepted = true
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: -2
                    color: "transparent"
                    border.width: parent.activeFocus ? 1 : 0
                    border.color: RuntimeTheme.GGTheme.bright
                }
                text: "GPTUI"
                color: root.engineTarget === "GPT_TUI"
                    ? RuntimeTheme.GGTheme.text
                    : RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 12
                font.bold: root.engineTarget === "GPT_TUI"

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        parent.forceActiveFocus(Qt.MouseFocusReason)
                        parent.activateChoice()
                    }
                }
            }
            GGText { colorKey: "ui.SettingsChatModule.5";
                text: " | "
                color: RuntimeTheme.GGTheme.muted
                font.family: "monospace"
                font.pixelSize: 12
            }
            GGText { colorKey: "ui.SettingsChatModule.6";
                objectName: "settingsEngineFlow"
                id: engineFlowChoice
                activeFocusOnTab: visible && enabled
                Accessible.role: Accessible.RadioButton
                Accessible.name: "FLOW TUI"
                Accessible.checkable: true
                Accessible.checked: root.engineTarget === "FLOW_TUI"
                function activateChoice() {
                    if (enabled && visible) root.engineTargetChangedByUser("FLOW_TUI")
                }
                Accessible.onPressAction: engineFlowChoice.activateChoice()
                Accessible.onToggleAction: engineFlowChoice.activateChoice()
                Keys.onPressed: function(event) {
                    if (!event.isAutoRepeat && (event.key === Qt.Key_Return
                            || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)) {
                        engineFlowChoice.activateChoice()
                        event.accepted = true
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: -2
                    color: "transparent"
                    border.width: parent.activeFocus ? 1 : 0
                    border.color: RuntimeTheme.GGTheme.bright
                }
                text: "FLOW TUI"
                color: root.engineTarget === "FLOW_TUI"
                    ? RuntimeTheme.GGTheme.text
                    : RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 12
                font.bold: root.engineTarget === "FLOW_TUI"

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        parent.forceActiveFocus(Qt.MouseFocusReason)
                        parent.activateChoice()
                    }
                }
            }
        }

        GgCheck { property string uiColorScope: "ui.widget.SettingsChatModule.GgCheck.2";
            id: openTabBox
            wrapText: root.narrow
            width: parent.width
            text: "Show the open tab name in the input frame"
            checked: root.showOpenTabInInput
            onToggled: function(checked) { root.showOpenTabInInputChangedByUser(checked) }
        }

        GGText { colorKey: "ui.SettingsChatModule.7";
            width: parent.width
            text: "Same GROK TUI | GPTUI | FLOW TUI switch as under INPUT. Motor only. "
                + "The open tab name is optional chrome, not something "
                + "you type."
            color: RuntimeTheme.GGTheme.dim
            wrapMode: Text.WordWrap
            font.pixelSize: 12
        }
    }
}
