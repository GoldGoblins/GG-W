import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    property var controller: null
    readonly property var claims: controller ? (controller.deskData.claims || []) : []
    property string statement: ""
    spacing: 8
    GGText { colorKey: "ui.ResearchClaimsPane.scope"; Layout.fillWidth: true; text: "Koppla varje påstående till rätt del av underlaget. Ett exakt citat visar källkopplingen, inte att påståendet är sant."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
    RowLayout {
        Layout.fillWidth: true
        GgField { objectName: "claimStatement"; Layout.fillWidth: true; placeholderText: "Påstående att undersöka"; text: root.statement; onTextChanged: root.statement = text }
        ResearchAction { objectName: "claimCreate"; text: "Spara påstående"; enabled: !!controller && !controller.busy && !!root.statement.trim(); onClicked: if (controller.request("create_claim", {task: controller.claimScope(), statement: root.statement})) root.statement = "" }
    }
    ComboBox { id: selectedClaim; objectName: "claimSelection"; Layout.fillWidth: true; model: root.claims; textRole: "statement" }
    GGText { colorKey: "ui.ResearchClaimsPane.source"; Layout.fillWidth: true; textFormat: Text.PlainText; text: controller && controller.opened.observation_id ? "Valt underlag: " + String(controller.opened.title || controller.opened.source || "Sparat original") : "Öppna ett underlag i Original innan du kopplar ett citat."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
    TextArea {
        objectName: "claimQuote"; Layout.fillWidth: true; Layout.preferredHeight: 68
        placeholderText: "Exakt citat – eller markera text i Original och välj Koppla citat"
        text: controller ? controller.quoteDraft : ""
        onTextChanged: if (controller && text !== controller.quoteDraft) { controller.quoteDraft = text; controller.quoteOffset = -1 }
        wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; selectByMouse: true
        color: RuntimeTheme.GGTheme.text; background: Rectangle { color: RuntimeTheme.GGTheme.canvas; border.color: RuntimeTheme.GGTheme.edge; radius: 3 }
    }
    RowLayout {
        Layout.fillWidth: true
        ComboBox { id: part; Layout.fillWidth: true; textRole: "label"; model: [
            {label: "Dokument", key: "DOCUMENT"}, {label: "Inlägg", key: "POST"}, {label: "Citerat inlägg", key: "QUOTE"},
            {label: "Artikel", key: "ARTICLE"}, {label: "Primärkälla", key: "PRIMARY"}, {label: "Bildtext", key: "IMAGE"},
            {label: "Videounderlag", key: "VIDEO"}, {label: "Kod", key: "CODE"}] }
        ComboBox { id: relation; Layout.fillWidth: true; textRole: "label"; model: [
            {label: "Stödjer", key: "SUPPORTS"}, {label: "Motsäger", key: "CONTRADICTS"}, {label: "Bakgrund", key: "CONTEXT"}] }
        ResearchAction {
            objectName: "claimCite"; text: "Koppla citat"
            enabled: !!controller && !controller.busy && root.claims.length > 0 && !!controller.opened.observation_id && controller.quoteDraft.length > 0 && controller.quoteDraft.length <= 2400
            onClicked: {
                var args = {claim_id: root.claims[selectedClaim.currentIndex].id, session: controller.opened.session,
                    observation_id: controller.opened.observation_id, quote: controller.quoteDraft,
                    source_part: part.model[part.currentIndex].key, relation: relation.model[relation.currentIndex].key,
                    limitation: limitation.text}
                if (controller.quoteOffset >= 0) args.offset = controller.quoteOffset
                controller.request("cite_claim", args)
            }
        }
    }
    GgField { id: limitation; Layout.fillWidth: true; placeholderText: "Begränsning eller vad källan inte styrker" }
    ListView {
        objectName: "claimsList"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8; model: root.claims
        ScrollBar.vertical: GgScrollBar {}
        delegate: Rectangle {
            required property var modelData
            width: ListView.view.width; height: claimContent.implicitHeight + 18; color: RuntimeTheme.GGTheme.raised; radius: 4
            Column {
                id: claimContent; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9; spacing: 5
                GGText { colorKey: "ui.ResearchClaimsPane.statement"; width: parent.width; text: modelData.statement; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 12; wrapMode: Text.WordWrap }
                GGText { colorKey: "ui.ResearchClaimsPane.state"; width: parent.width; text: controller.label(modelData.state); color: controller.stateColor(modelData.state); font.pixelSize: 11; wrapMode: Text.WordWrap }
                Repeater {
                    model: modelData.citations || []
                    delegate: Column {
                        required property var modelData; width: parent.width; spacing: 4
                        GGText { colorKey: "ui.ResearchClaimsPane.quote"; width: parent.width; text: modelData.quote; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; wrapMode: Text.WordWrap }
                        GGText { colorKey: "ui.ResearchClaimsPane.limitation"; width: parent.width; text: String(modelData.source_part) + " · " + String(modelData.relation) + " · " + controller.label(modelData.state) + (modelData.limitation ? " · " + modelData.limitation : ""); textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 10; wrapMode: Text.WordWrap }
                        ResearchAction { text: "Öppna källstället"; enabled: !controller.busy; onClicked: { controller.section = "Original"; controller.request("observation", {session: modelData.session, observation_id: modelData.observation_id, expected_version: modelData.version, offset: modelData.offset, length: 4000}) } }
                    }
                }
            }
        }
    }
}
