import QtQuick
import QtQuick.Controls.Basic as Basic

// Keep Basic's geometry and editor behavior; only its attached menu differs.
Basic.TextArea {
    id: control
    Basic.ContextMenu.menu: TextEditingContextMenu { editor: control }
}
