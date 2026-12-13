import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    objectName:"researchClaimsPane"
    property var controller: null
    readonly property var claims: controller ? (controller.deskData.claims || []) : []
    property string statement: ""
    function originText(id) {
        var x=controller?controller.evidenceReview.source_lineage || {}:{}
        var assignment=(x.assignments || []).filter(function(a){return a.citation_id===id})[0] || {}
        return (assignment.origin_groups || []).length+" kända grupper"+(assignment.unknown_origin?" · okänt ursprung finns":"")
            +" · "+(x.links || []).filter(function(l){return l.child===id}).map(function(l){return l.relation+" / "+l.state+" / "+l.note}).join("; ")
    }
    function evidenceText(row) {
        var integrity={EXACT_STORED_REVISION:"Exakt sparad källrevision",MISSING:"Originalet saknas",CORRUPT:"Sparat original är skadat",IDENTITY_CHANGED:"Källidentiteten har ändrats",REVISION_CHANGED:"Originalrevisionen har ändrats",QUOTE_INVALID:"Citatets position är ogiltig"}
        return (row.title || row.source || "Okänd källa")+"\n"+(row.source || "Ursprungsadressen saknas")
            +"\nCiterad läsrevision: "+(row.version || "okänd")
            +(row.current_version && row.current_version!==row.version?"\nTillgänglig läsrevision: "+row.current_version:"")
            +"\nDokumentrevision: "+(row.source_revision || "okänd")+" · sparad "+(row.source_recorded_at || "okänd tid")
            +"\n"+(integrity[row.integrity] || "Okänt källäge")
            +(row.related_later_reads && row.related_later_reads.length?" · senare läsningar finns; detta är det citerade originalet":"")
            +"\nUrsprung: "+root.originText(row.id)+"\n\nSparat citat:\n"+row.quote
            +"\n\nOriginalpassage:\n"+(row.original_passage?row.original_passage.text:"Rätt originalpassage kan inte återöppnas. Det äldre citatet är bevarat.")
            +(row.limitation?"\n\nBegränsning: "+row.limitation:"")
    }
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
        onTextChanged: if (controller && text !== controller.quoteDraft) controller.setQuoteDraft(text)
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
            enabled: !!controller && !controller.busy && root.claims.length > 0 && controller.canCiteQuote()
            onClicked: {
                var args=controller.citationArguments(root.claims[selectedClaim.currentIndex].id,
                    part.model[part.currentIndex].key,relation.model[relation.currentIndex].key,limitation.text)
                if(!args)return
                controller.request("cite_claim", args)
            }
        }
    }
    GgField { id: limitation; Layout.fillWidth: true; placeholderText: "Begränsning eller vad källan inte styrker" }

    ResearchClaimHistory {controller:root.controller}
    Dialog {
        id:reviewDialog;objectName:"evidenceReviewDialog";title:"Stöd, motsägelse och bakgrund";modal:false;dim:false
        parent:Overlay.overlay;anchors.centerIn:parent
        width:Math.max(300,Math.min(1260,parent?parent.width-24:1000));height:Math.max(300,Math.min(800,parent?parent.height-24:700))
        standardButtons:Dialog.Close
        onRejected:if(controller)controller.closeEvidenceReview()
        contentItem:ColumnLayout {
            GGText {objectName:"evidenceReviewStatement";Layout.fillWidth:true;text:controller?(controller.evidenceReview.claim || {}).statement || "":"";textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.bright;wrapMode:Text.WordWrap}
            GGText {Layout.fillWidth:true;text:"Öppet granskningsfall. Citerad text och deklarerade relationer är inte verifierade sakuppgifter. Nätaktualitet är inte kontrollerad.";color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap}
            GGText {objectName:"evidenceOriginCounts";Layout.fillWidth:true;wrapMode:Text.WordWrap;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted
                text:{var x=controller?controller.evidenceReview.source_lineage || {}:{};return Number(x.citations || 0)+" citat · "+Number(x.known_origin_groups || 0)+" uttryckliga ursprungsgrupper · "+Number(x.unknown_origin_nodes || 0)+" okända ursprung · "+(x.independent_controls || []).length+" separata kontroller. Ursprung och oberoende är deklarerade; de höjer inte sanningsstatus."}}
            ComboBox {id:reviewCases;objectName:"evidenceReviewCase";Layout.fillWidth:true;textRole:"label";model:controller?controller.evidenceReview.cases || []:[];onActivated:controller.selectEvidenceCase(currentIndex)}
            GGText {objectName:"evidenceReviewQuestion";Layout.fillWidth:true;text:controller?(controller.evidenceReview.selected_case || {}).question || "":"";color:RuntimeTheme.GGTheme.accent;wrapMode:Text.WordWrap}
            RowLayout {Layout.fillWidth:true;Layout.fillHeight:true;spacing:8
                Repeater {model:[{kind:"SUPPORTS",label:"Stöd"},{kind:"CONTRADICTS",label:"Motsägelse"},{kind:"CONTEXT",label:"Bakgrund"}]
                    delegate:ColumnLayout {
                        required property var modelData
                        readonly property string relationKind:modelData.kind
                        Layout.fillWidth:true;Layout.fillHeight:true;Layout.preferredWidth:320
                        GGText {Layout.fillWidth:true;text:modelData.label;color:RuntimeTheme.GGTheme.bright;font.bold:true}
                        ScrollView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true
                            Column {width:parent.width;spacing:10
                                Repeater {model:controller?(controller.evidenceReview.groups || {})[relationKind] || []:[]
                                    delegate:Rectangle {
                                        required property var modelData;required property int index
                                        objectName:"evidenceReview_"+relationKind+"_"+index
                                        width:parent.width;height:evidenceText.implicitHeight+18;color:RuntimeTheme.GGTheme.raised;radius:4
                                        GGText {id:evidenceText;anchors.left:parent.left;anchors.right:parent.right;anchors.top:parent.top;anchors.margins:9
                                            textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.text
                                            text:root.evidenceText(modelData)}
                                    }}
                                GGText {width:parent.width;visible:controller && !((controller.evidenceReview.groups || {})[relationKind] || []).length;text:"Inga sparade citat i denna grupp.";color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap}
                            }}
                    }}
            }
            ResearchAction {objectName:"evidenceReviewRefresh";text:"Uppdatera från sparade belägg";enabled:controller && !controller.busy;onClicked:controller.reviewEvidence(controller.evidenceReview.claim)}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }
    Connections {
        target:root.controller
        function onEvidenceReviewChanged() {
            if(controller.evidenceReview.claim && root.visible){reviewDialog.open();var cases=controller.evidenceReview.cases || [];reviewCases.currentIndex=cases.findIndex(function(c){return c.id===controller.evidenceReview.selected_case.id})}
            else reviewDialog.close()
        }
        function onTaskFilterChanged() {reviewDialog.close();controller.closeEvidenceReview()}
        function onSectionChanged() {if(controller.section!=="Påståenden"){reviewDialog.close();controller.closeEvidenceReview()}}
    }

    ListView {
        objectName: "claimsList"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8; model: root.claims
        ScrollBar.vertical: GgScrollBar {}
        delegate: Rectangle {
            required property var modelData
            required property int index
            width: ListView.view.width; height: claimContent.implicitHeight + 18; color: RuntimeTheme.GGTheme.raised; radius: 4
            Column {
                id: claimContent; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9; spacing: 5
                GGText { colorKey: "ui.ResearchClaimsPane.statement"; width: parent.width; text: modelData.statement; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 12; wrapMode: Text.WordWrap }
                GGText {width:parent.width;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;text:{var a=(modelData.review || {}).current_assessment || {};return "Deklarerad typ: "+(a.claim_type || "UNKNOWN")+" · säkerhet: "+(a.certainty || "UNKNOWN")+" · "+(a.presentation || "UNKNOWN")+(a.statement?"\nRättad lydelse: "+a.statement:"")+(a.authority?"\nUppgiven auktoritet: "+a.authority:"")+(a.popularity?"\nUppgiven popularitet: "+a.popularity:"")}}
                GGText { colorKey: "ui.ResearchClaimsPane.state"; width: parent.width; text: controller.label(modelData.state); color: controller.stateColor(modelData.state); font.pixelSize: 11; wrapMode: Text.WordWrap }
                ResearchAction {objectName:"claimHistoryOpen"+index;text:"Historik, rättelse och efterkontroll";enabled:controller && !controller.busy;onClicked:controller.openClaimHistory(modelData,"",0)}
                ResearchAction {objectName:"claimReviewOpen"+index;text:"Jämför belägg och öppna granskningsfall";enabled:controller && !controller.busy;onClicked:controller.reviewEvidence(modelData)}
                Repeater {
                    model: modelData.citations || []
                    delegate: Column {
                        required property var modelData; width: parent.width; spacing: 4
                        GGText {objectName:"claimCitationTitle";width:parent.width;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.muted;text:"Källtitel: "+(modelData.title || "okänd")+" · "+modelData.source}
                        GGText { colorKey: "ui.ResearchClaimsPane.quote"; width: parent.width; text: modelData.quote; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; wrapMode: Text.WordWrap }
                        GGText { colorKey: "ui.ResearchClaimsPane.limitation"; width: parent.width; text: String(modelData.source_part) + " · " + String(modelData.relation) + " · " + controller.label(modelData.state) + (modelData.limitation ? " · " + modelData.limitation : ""); textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 10; wrapMode: Text.WordWrap }
                        ResearchAction { text: "Öppna källstället"; enabled: !controller.busy; onClicked: { controller.section = "Original"; controller.request("observation", {session: modelData.session, observation_id: modelData.observation_id, expected_version: modelData.version, offset: modelData.offset, length: 4000}) } }
                    }
                }
            }
        }
    }
}
