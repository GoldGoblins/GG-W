pragma ComponentBehavior: Bound

import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Item {
    id: root

    property var host: null
    property var mountedFolders: []
    property string activeSiteFile: ""
    property bool expanded: false
    signal foldersEdited(var folders)
    signal siteChosen(string path)
    signal expandRequested()
    signal addReferenceRequested(string branch, string path, string source)
    signal textChosen(string branch, string path, var document)

    property string branch: ""
    property string folder: ""
    property string branchTitle: ""
    property string directoryUrl: ""
    property string mountedPath: ""
    property string message: ""
    property var rows: []
    readonly property var visibleRows: {
        var query = folderFilter.text.trim().toLowerCase()
        return query ? rows.filter(function(entry) { return entry.label.toLowerCase().includes(query) }) : rows
    }
    property var document: ({})
    property string filePath: ""
    property string editorMessage: ""

    function refresh() {
        if (!root.host)
            return
        var result = JSON.parse(root.host.dataVaultList(root.branch, root.folder))
        root.rows = result.rows || []
        root.directoryUrl = result.directory || ""
        root.message = result.error || (result.truncated ? "Visar 2 000 poster. Öppna mappen för hela listan." : "")
        entries.currentIndex = -1
        entries.positionViewAtBeginning()
    }

    function openEntry(entry) {
        if (entry.folder) {
            folderFilter.clear()
            if (!root.branch) {
                root.branchTitle = entry.label
                root.mountedPath = entry.mount || ""
            }
            root.branch = entry.key
            root.folder = entry.path
            root.refresh()
        } else if (entry.key === "site" && /\.(html?|css|js|php|json|md|txt)$/i.test(entry.path)) {
            root.siteChosen(entry.path)
        } else {
            root.openFile(entry.path)
        }
    }

    function goUp() {
        folderFilter.clear()
        if (root.folder) {
            root.folder = root.folder.slice(0, Math.max(0, root.folder.lastIndexOf("/")))
        } else {
            root.branch = ""
            root.branchTitle = ""
            root.mountedPath = ""
        }
        root.refresh()
    }

    function referenceAdded(ok) {
        if (ok)
            reader.close()
        else
            root.editorMessage = "Chatten är inte redo. Du kan kopiera sökvägen."
    }

    function openFile(path) {
        var data = JSON.parse(root.host.dataVaultRead(root.branch, path))
        if (data.error) {
            if (reader.visible)
                root.editorMessage = data.error
            else
                root.message = data.error
            return
        }

        if (data.text !== undefined) {
            root.textChosen(root.branch, path, data)
            return
        }
        root.filePath = path
        root.document = data
        root.editorMessage = data.message || ""
        reader.open()
    }

    onHostChanged: Qt.callLater(root.refresh)
    onMountedFoldersChanged: {
        if (!root.branch)
            Qt.callLater(root.refresh)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        RowLayout {
            Layout.fillWidth: true
            spacing: 4

            ToolButton {
                text: "←"
                enabled: root.branch !== ""
                onClicked: root.goUp()
                Accessible.name: "Upp en mapp"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }

            GGText {
                Layout.fillWidth: true
                text: root.folder ? root.folder.split("/").pop() : root.branchTitle
                textFormat: Text.PlainText
                color: RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 11
                elide: Text.ElideMiddle
            }

            ToolButton {
                text: "+"
                enabled: root.host !== null
                onClicked: folderPicker.open()
                Accessible.name: "Lägg till mapp eller Obsidian-valv"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }

            ToolButton {
                visible: !root.expanded
                text: "↗"
                onClicked: root.expandRequested()
                Accessible.name: "Öppna stort Datavalv"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }
        }

        TextField {
            id: folderFilter
            Layout.fillWidth: true
            visible: root.expanded
            placeholderText: "Filtrera namn i mappen"
            font.family: "monospace"
        }

        GGText {
            Layout.fillWidth: true
            visible: root.message !== "" || root.visibleRows.length === 0
            text: root.message || (root.rows.length ? "Inga träffar." : "Mappen är tom.")
            textFormat: Text.PlainText
            color: RuntimeTheme.GGTheme.dim
            font.family: "monospace"
            font.pixelSize: 11
            wrapMode: Text.Wrap
        }

        ListView {
            id: entries
            objectName: "dataVaultEntries"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.visibleRows
            keyNavigationEnabled: true
            Keys.onReturnPressed: if (currentItem) root.openEntry(currentItem.modelData)
            delegate: ItemDelegate {
                id: entry
                required property var modelData
                width: entries.width
                height: 24
                highlighted: ListView.isCurrentItem || (modelData.key === "site" && !modelData.folder
                    && modelData.path === root.activeSiteFile)
                onClicked: root.openEntry(modelData)
                ToolTip.visible: hovered && Boolean(modelData.mount)
                ToolTip.text: modelData.mount || ""
                contentItem: GGText {
                    text: (entry.modelData.folder ? "› " : "  ") + entry.modelData.label
                    textFormat: Text.PlainText
                    elide: Text.ElideMiddle
                    verticalAlignment: Text.AlignVCenter
                    font.family: "monospace"
                    font.pixelSize: 12
                    color: entry.highlighted ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.text
                }
                background: Rectangle {
                    color: entry.highlighted || entry.hovered ? RuntimeTheme.GGTheme.raised : "transparent"
                }
            }
            ScrollBar.vertical: GgScrollBar {}
        }

        RowLayout {
            Layout.fillWidth: true
            visible: root.expanded && root.branch !== ""
            GgButton {
                text: "Öppna mappen"
                enabled: root.directoryUrl !== ""
                onClicked: Qt.openUrlExternally(root.directoryUrl)
            }
            GgButton {
                text: "Uppdatera"
                onClicked: root.refresh()
            }
            GgButton {
                text: "Ta bort genväg"
                visible: root.folder === "" && root.mountedPath !== ""
                onClicked: {
                    var removed = root.mountedPath
                    root.foldersEdited(root.mountedFolders.filter(function(path) { return path !== removed }))
                    root.goUp()
                }
            }
        }
    }

    FolderDialog {
        id: folderPicker
        title: "Välj en befintlig mapp eller ett Obsidian-valv"
        onAccepted: {
            var result = JSON.parse(root.host.dataVaultSelectFolder(String(selectedFolder)))
            if (result.error) {
                root.message = result.error
                return
            }
            if (root.mountedFolders.indexOf(result.path) < 0)
                root.foldersEdited(root.mountedFolders.concat([result.path]))
            root.branch = ""
            root.folder = ""
            root.branchTitle = ""
            root.mountedPath = ""
            root.refresh()
        }
    }

    Dialog {
        id: reader
        objectName: "dataVaultReader"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(560, parent ? parent.width - 24 : 560)
        modal: true
        padding: 12
        title: root.document.label || "Datavalv"
        background: Rectangle {
            color: RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.edge
            radius: 4
        }
        onClosed: root.document = ({})

        ColumnLayout {
            spacing: 8

            TextField {
                id: sourcePath
                Layout.fillWidth: true
                text: root.document.source || ""
                readOnly: true
                selectByMouse: true
                font.family: "monospace"
                Accessible.name: "Sökväg till originalfil"
            }

            GGText {
                Layout.fillWidth: true
                visible: text !== ""
                text: root.editorMessage
                textFormat: Text.PlainText
                color: RuntimeTheme.GGTheme.dim
                wrapMode: Text.Wrap
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                GgButton {
                    text: "Kopiera sökväg"
                    onClicked: {
                        sourcePath.selectAll()
                        sourcePath.copy()
                        sourcePath.deselect()
                        root.editorMessage = "Sökvägen är kopierad."
                    }
                }
                GgButton {
                    text: "Lägg i chatten"
                    onClicked: root.addReferenceRequested(root.branch, root.filePath, root.document.source)
                }
                GgButton {
                    text: "Öppna mappen"
                    onClicked: Qt.openUrlExternally(root.document.directory)
                }
                GgButton {
                    text: "Stäng"
                    onClicked: reader.close()
                }
            }
        }
    }
}
