
import "." as RuntimeTheme
import QtQuick

Item {
    id: root

    property string text: ""
    property int textFormat: Text.AutoText
    property bool wrapText: false
    property bool checkable: false
    property bool checked: false
    property bool textOnly: false
    property var compass: null
    signal clicked()
    activeFocusOnTab: enabled && visible
    Accessible.role: checkable ? Accessible.CheckBox : Accessible.Button
    Accessible.name: text
    Accessible.checkable: checkable
    Accessible.checked: checked
    function activateButton() { if (enabled && visible) clicked() }
    Accessible.onPressAction: root.activateButton()
    Accessible.onToggleAction: if (checkable) root.activateButton()
    Keys.onPressed: function(event) {
        if (enabled && !event.isAutoRepeat && (event.key === Qt.Key_Return
                || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)) {
            root.activateButton()
            event.accepted = true
        }
    }

    implicitWidth: Math.max(56, label.implicitWidth + 16)
    implicitHeight: root.wrapText ? Math.max(28, label.implicitHeight + 12) : 28
    opacity: root.enabled ? 1 : 0.42

    Rectangle {
        anchors.fill: parent
        visible: !root.textOnly
        color: root.compass ? (pressArea.pressed ? "#756044" : pressArea.containsMouse ? "#443e33" : root.compass.oak) : pressArea.pressed
            ? RuntimeTheme.GGTheme.raised
            : (root.checked ? RuntimeTheme.GGTheme.raised : RuntimeTheme.GGTheme.panel)
        border.width: 1
        border.color: root.compass ? (root.activeFocus || pressArea.containsMouse ? root.compass.cream : "#9a8056") : (
            root.activeFocus || pressArea.containsMouse || root.checked
        ) ? RuntimeTheme.GGTheme.dim : RuntimeTheme.GGTheme.edge
        radius: root.compass ? 4 : 2
        antialiasing: false
    }

    GGText { colorKey: "ui.GgButton.1";
        id: label
        anchors.centerIn: parent
        text: root.text
        textFormat: root.textFormat
        width: root.wrapText ? Math.max(0, root.width - 16) : implicitWidth
        wrapMode: root.wrapText ? Text.Wrap : Text.NoWrap
        horizontalAlignment: root.wrapText ? Text.AlignHCenter : Text.AlignLeft
        color: root.compass ? (pressArea.containsMouse ? root.compass.cream : root.compass.gilt) : (
            root.checked || pressArea.containsMouse
        ) ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text
        font.family: root.compass ? "Georgia" : "monospace"
        font.pixelSize: 12
        font.bold: root.checked
        font.underline: root.textOnly && (root.activeFocus || pressArea.containsMouse)
    }

    MouseArea {
        id: pressArea
        anchors.fill: parent
        enabled: root.enabled
        hoverEnabled: true
        cursorShape: root.enabled
            ? Qt.PointingHandCursor
            : Qt.ArrowCursor
        onClicked: { if (root.enabled && root.visible) root.forceActiveFocus(Qt.MouseFocusReason); root.activateButton() }
    }
}
