pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    readonly property bool narrow: width < 440

    property string themeId: "obsidian-ledger"
    property string profileId: "standard"
    property string themesJson: "[]"
    property string profilesJson: "[]"

    signal themeRequested(string themeId)
    signal saveThemeRequested(string themeId)
    signal profileRequested(string profileId)
    signal saveProfileRequested(string profileId)
    signal resetProfileRequested()

    implicitHeight: body.implicitHeight + 20

    function rows(raw) {
        try {
            var value = JSON.parse(raw || "[]")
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
        spacing: 10

        GGText { colorKey: "ui.VisualProfilesModule.1";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "THEMES · PROFILES"
            color: RuntimeTheme.GGTheme.bright
            font.family: "monospace"
            font.pixelSize: 13
            font.bold: true
        }

        GGText { colorKey: "ui.VisualProfilesModule.2";
            width: parent.width
            text: "A theme owns visual tokens. Each theme can contain several named profiles with independent surface geometry and source buffers."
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

        GGText { colorKey: "ui.VisualProfilesModule.3";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "THEME · " + root.themeId
            color: RuntimeTheme.GGTheme.accent
            font.family: "monospace"
            font.pixelSize: 11
            font.bold: true
        }

        Flow {
            width: parent.width
            spacing: 6

            Repeater {
                model: root.rows(root.themesJson)
                delegate: GgButton { property string uiColorScope: "ui.control.VisualProfilesModule.1";
                    required property var modelData
                    text: String(modelData.name || modelData.id || "THEME")
                    width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                    wrapText: root.narrow
                    checkable: true
                    checked: root.themeId === String(modelData.id || "")
                    onClicked: root.themeRequested(String(modelData.id || ""))
                }
            }
        }

        GGText { colorKey: "ui.VisualProfilesModule.4";
            width: root.narrow ? parent.width : implicitWidth
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            text: "PROFILE · " + root.profileId
            color: RuntimeTheme.GGTheme.accent
            font.family: "monospace"
            font.pixelSize: 11
            font.bold: true
        }

        Flow {
            width: parent.width
            spacing: 6

            Repeater {
                model: root.rows(root.profilesJson)
                delegate: GgButton { property string uiColorScope: "ui.control.VisualProfilesModule.2";
                    required property var modelData
                    text: String(modelData.name || modelData.id || "PROFILE")
                    width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                    wrapText: root.narrow
                    checkable: true
                    checked: root.profileId === String(modelData.id || "")
                    onClicked: root.profileRequested(String(modelData.id || ""))
                }
            }
        }

        Grid {
            columns: root.narrow ? 1 : 2
            objectName: "settingsThemeSaveRow"
            width: parent.width
            rowSpacing: root.narrow ? 8 : 0
            columnSpacing: 8
            GgField { property string uiColorScope: "ui.widget.VisualProfilesModule.GgField.3";
                id: themeName
                objectName: "settingsThemeName"
                width: root.narrow ? parent.width : Math.min(240, parent.width - saveTheme.implicitWidth - 8)
                placeholderText: "new theme id"
            }

            GgButton { property string uiColorScope: "ui.control.VisualProfilesModule.3";
                id: saveTheme
                text: "SAVE AS THEME"
                objectName: "settingsSaveTheme"
                width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                wrapText: root.narrow
                onClicked: {
                    if (themeName.text.trim().length > 0)
                        root.saveThemeRequested(themeName.text.trim())
                }
            }
        }

        Grid {
            objectName: "settingsProfileSaveRow"
            columns: root.narrow ? 1 : 3
            rowSpacing: root.narrow ? 8 : 0
            columnSpacing: 8
            width: parent.width

            GgField { property string uiColorScope: "ui.widget.VisualProfilesModule.GgField.5";
                id: profileName
                objectName: "settingsProfileName"
                width: root.narrow ? parent.width : Math.min(260, parent.width - saveProfile.implicitWidth - 8)
                placeholderText: "new profile id"
            }

            GgButton { property string uiColorScope: "ui.control.VisualProfilesModule.4";
                id: saveProfile
                text: "SAVE AS PROFILE"
                objectName: "settingsSaveProfile"
                width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                wrapText: root.narrow
                onClicked: {
                    if (profileName.text.trim().length > 0)
                        root.saveProfileRequested(profileName.text.trim())
                }
            }

            GgButton { property string uiColorScope: "ui.control.VisualProfilesModule.5";
                text: "RESET PROFILE"
                objectName: "settingsResetProfile"
                width: root.narrow ? Math.min(implicitWidth, body.width) : implicitWidth
                wrapText: root.narrow
                onClicked: root.resetProfileRequested()
            }
        }

        GGText { colorKey: "ui.VisualProfilesModule.5";
            width: parent.width
            text: "The Standard profile is the reset baseline. Saving a profile copies the current presentation state; it does not change engine or workspace functions."
            color: RuntimeTheme.GGTheme.dim
            wrapMode: Text.WordWrap
            font.family: "monospace"
            font.pixelSize: 10
        }
    }
    }
}
