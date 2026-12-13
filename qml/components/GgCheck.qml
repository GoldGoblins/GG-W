
import "." as RuntimeTheme
import QtQuick

Item {
    id: root

    property string text: ""
    property bool wrapText: false
    property bool checked: false
    signal toggled(bool checked)
    activeFocusOnTab: enabled && visible
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.checkable: true
    Accessible.checked: checked
    function activateToggle() {
        if (enabled && visible) root.toggled(!root.checked)
    }
    Accessible.onPressAction: root.activateToggle()
    Accessible.onToggleAction: root.activateToggle()
    Keys.onPressed: function(event) {
        if (!event.isAutoRepeat && (event.key === Qt.Key_Return
                || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)) {
            root.activateToggle()
            event.accepted = true
        }
    }

    implicitWidth: box.width + (label.text.length > 0 ? 8 + label.implicitWidth : 0)
    implicitHeight: root.wrapText ? Math.max(22, label.implicitHeight) : 22

    Rectangle {
        id: box
        width: 12
        height: 12
        anchors.verticalCenter: parent.verticalCenter
        color: root.checked ? RuntimeTheme.GGTheme.raised : RuntimeTheme.GGTheme.canvas
        border.width: 1
        border.color: root.activeFocus ? RuntimeTheme.GGTheme.bright : root.checked ? RuntimeTheme.GGTheme.text : RuntimeTheme.GGTheme.edge
        radius: 1
        antialiasing: false

        Rectangle {
            visible: root.checked
            anchors.centerIn: parent
            width: 6
            height: 6
            color: RuntimeTheme.GGTheme.bright
            antialiasing: false
        }
    }

    GGText { colorKey: "ui.GgCheck.1";
        id: label
        anchors.left: box.right
        anchors.leftMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        text: root.text
        width: root.wrapText ? Math.max(0, root.width - x) : implicitWidth
        color: RuntimeTheme.GGTheme.bright
        font.family: "monospace"
        font.pixelSize: 12
        wrapMode: root.wrapText ? Text.Wrap : Text.NoWrap
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        enabled: root.enabled && root.visible
        onClicked: {
            if (root.enabled && root.visible) root.forceActiveFocus(Qt.MouseFocusReason)
            root.activateToggle()
        }
    }
}
