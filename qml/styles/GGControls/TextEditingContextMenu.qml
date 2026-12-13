import QtQuick
import QtQuick.Controls.Basic as Basic
import QtQuick.Controls.impl as Actions

// A text menu belongs to its editor's existing scene. Window-scoped action
// shortcuts would also remain registered while this menu is closed; the
// TextInput/TextEdit itself already handles its normal editing shortcuts.
Basic.Menu {
    id: menu
    popupType: Basic.Popup.Item
    required property Item editor

    Actions.UndoAction { editor: menu.editor; shortcut: "" }
    Actions.RedoAction { editor: menu.editor; shortcut: "" }
    Basic.MenuSeparator {}
    Actions.CutAction { editor: menu.editor; shortcut: "" }
    Actions.CopyAction { editor: menu.editor; shortcut: "" }
    Actions.PasteAction { editor: menu.editor; shortcut: "" }
    Actions.DeleteAction { editor: menu.editor; shortcut: "" }
    Basic.MenuSeparator {}
    Actions.SelectAllAction { editor: menu.editor; shortcut: "" }
}
