import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

Item {
    id: root
    objectName: "researchComparison"
    property var surfaceHost: null
    property string suitePath: ""
    property string resultsPath: ""
    property string ticket: ""
    property string requestContext: ""
    property string notice: "Välj samma frysta prov och resultat från de varianter du vill jämföra."
    property var report: ({})
    property bool experimentsOpen: false
    readonly property bool busy: ticket.length > 0
    onSuitePathChanged: root.report = ({})
    onResultsPathChanged: root.report = ({})

    function bridge(op, payload) {
        if (!surfaceHost || !surfaceHost.researchCommand) return {status: "ERROR"}
        try { return JSON.parse(surfaceHost.researchCommand(JSON.stringify({op: op, payload: payload}))) }
        catch (e) { return {status: "ERROR"} }
    }
    function compare() {
        if (busy || !suitePath || !resultsPath) return false
        var result = bridge("workbench_submit", {operation: "evaluate_files", arguments: {suite_path: suitePath, results_path: resultsPath}})
        if (result.status !== "QUEUED") { notice = "Jämförelsen kunde inte starta: " + String(result.reason || result.status); return false }
        report = ({})
        requestContext = suitePath + "\n" + resultsPath
        ticket = result.ticket
        notice = "Läser och jämför de lokala filerna…"
        return true
    }
    function poll() {
        var result = bridge("workbench_result", {ticket: ticket})
        if (result.status === "RUNNING") return
        ticket = ""
        if (requestContext !== suitePath + "\n" + resultsPath) { notice = "Filvalet ändrades. Starta en ny jämförelse för de valda filerna."; return }
        var value = result.result || result
        if (value.status === "EVALUATED" || value.status === "INCOMPLETE") {
            report = value
            notice = value.status === "INCOMPLETE" ? "Ofullständig körning. Saknade fall räknas med." : "Jämförelsen är klar för det valda provet."
        } else notice = value.status === "STALE" ? "Resultatet hör till en annan version av provet. Kör om det för den valda versionen."
            : "Filerna kunde inte jämföras: " + String(value.reason || value.status || "Okänt fel")
    }
    function costText(row) {
        if (row.reported_cost_per_accepted === null || row.reported_cost_per_accepted === undefined)
            return "Kostnad per accepterad uppgift: okänd eller ofullständig"
        var currency = Object.keys(row.known_costs || {})[0] || ""
        var basis = (row.cost_bases || []).indexOf("ESTIMATED") >= 0 ? "Uppskattad" : "Rapporterad"
        return basis + " kostnad per accepterad uppgift: " + Number(row.reported_cost_per_accepted).toFixed(4) + " " + currency
    }
    Timer { interval: 150; repeat: true; running: root.busy; onTriggered: root.poll() }
    FileDialog { id: suiteDialog; title: "Välj fryst prov"; nameFilters: ["JSON (*.json)"]; onAccepted: root.suitePath = String(selectedFile) }
    FileDialog { id: resultsDialog; title: "Välj resultatpaket"; nameFilters: ["JSON (*.json)"]; onAccepted: root.resultsPath = String(selectedFile) }

    ColumnLayout {
        anchors.fill: parent; spacing: 10
        GGText { colorKey: "ui.ResearchComparisonSurface.title"; Layout.fillWidth: true; text: "Jämför accepterade uppgifter"; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 17 }
        ResearchAction { text: "Experiment och granskningsrapporter…"; onClicked: root.experimentsOpen=true }
        GGText { colorKey: "ui.ResearchComparisonSurface.scope"; Layout.fillWidth: true; text: "Ett klarbesked räcker inte. Resultaten jämförs med provets frysta referenssvar. Kostnader och tider anges med sin rapporteringsgrund."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
        RowLayout {
            Layout.fillWidth: true
            GgField { objectName: "comparisonSuite"; enabled: !root.busy; Layout.fillWidth: true; placeholderText: "Provfil"; text: root.suitePath; onTextChanged: root.suitePath = text }
            ResearchAction { text: "Provfil…"; enabled: !root.busy; onClicked: suiteDialog.open() }
            ResearchAction { text: "Källprov"; hint: "Använd de 18 kuraterade fallen från researchen"; enabled: !root.busy; onClicked: root.suitePath = String(Qt.resolvedUrl("../../knowledge/research/source-alignment-v1.json")) }
        }
        RowLayout {
            Layout.fillWidth: true
            GgField { objectName: "comparisonResults"; enabled: !root.busy; Layout.fillWidth: true; placeholderText: "Resultatfil"; text: root.resultsPath; onTextChanged: root.resultsPath = text }
            ResearchAction { text: "Resultat…"; enabled: !root.busy; onClicked: resultsDialog.open() }
            ResearchAction { objectName: "comparisonRun"; text: root.busy ? "Jämför…" : "Jämför"; enabled: !root.busy && !!root.suitePath && !!root.resultsPath; onClicked: root.compare() }
        }
        GGText { colorKey: "ui.ResearchComparisonSurface.notice"; Layout.fillWidth: true; text: root.notice; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.accent; font.pixelSize: 12; wrapMode: Text.WordWrap }
        GGText { colorKey: "ui.ResearchComparisonSurface.reference"; Layout.fillWidth: true; visible: !!root.report.title; text: String(root.report.title || "") + " · version " + String(root.report.version || "") + " · " + Number(root.report.case_count || 0) + " fall"; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
        ListView {
            objectName: "comparisonVariants"
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 8; clip: true
            model: root.report.variants || []
            ScrollBar.vertical: GgScrollBar {}
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width; height: variantText.implicitHeight + 24
                color: RuntimeTheme.GGTheme.raised; radius: 4
                Column {
                    id: variantText
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12; spacing: 5
                    GGText { colorKey: "ui.ResearchComparisonSurface.variant"; width: parent.width; text: modelData.variant; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 14; wrapMode: Text.WordWrap }
                    GGText { colorKey: "ui.ResearchComparisonSurface.quality"; width: parent.width; text: modelData.accepted + "/" + modelData.case_count + " accepterade · " + modelData.false_complete + " felaktiga klarbesked · " + modelData.missing.length + " saknade"; color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap }
                    GGText { colorKey: "ui.ResearchComparisonSurface.cost"; width: parent.width; text: root.costText(modelData); color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                    GGText { colorKey: "ui.ResearchComparisonSurface.duration"; width: parent.width; text: modelData.retries + " omtag · " + modelData.aborted + " avbrutna · tid " + (modelData.reported_duration_ms === null ? "okänd" : modelData.reported_duration_ms + " ms (rapporterad)"); color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                }
            }
        }
    }
    Rectangle {
        anchors.fill:parent;visible:root.experimentsOpen;z:10;color:RuntimeTheme.GGTheme.panel
        ResearchExperimentSurface {anchors.fill:parent;anchors.topMargin:35;surfaceHost:root.surfaceHost}
        ResearchAction {anchors.right:parent.right;text:"Tillbaka till svarjämförelse";onClicked:root.experimentsOpen=false}
    }
}
