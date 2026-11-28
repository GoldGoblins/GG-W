pragma ComponentBehavior: Bound

import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FocusScope {
    id: root
    objectName: "flowTuiHost"
    clip: true
    focus: visible
    property var surfaceHost: null
    property string statusJson: "{}"
    property string draft: ""
    property bool showConfig: false
    property bool showImport: false
    property bool showJobs: true
    property bool configLoaded: false
    property string lastRun: ""
    property string pageCursor: "0"
    property var cursorHistory: []
    property var jobRows: []
    property string nextCursor: ""
    property string selectedJob: ""
    property string jobDetail: "Välj en uppgift för att läsa resultatet."
    property string localError: ""
    readonly property var status: parse(root.statusJson)
    readonly property var run: root.status.run || root.status.task || {}
    readonly property var counts: root.status.counts || {}
    readonly property var execution: root.status.execution || {}
    readonly property var transcript: root.status.transcript || []
    readonly property string runState: String(root.run.state || "IDLE").toUpperCase()
    readonly property bool busy: root.runState === "RUNNING"
    readonly property bool draining: Number(root.counts.running || root.execution.actual_inflight || 0) > 0
    readonly property bool hasRun: String(root.run.id || "").length > 0
    readonly property var roleNames: ["planner", "worker", "reviewer", "integrator"]
    readonly property var roleLabels: ["Planerare", "Arbetare", "Granskare", "Sammanställare"]

    component FlowButton: Button {
        id: button
        implicitHeight: 27
        font.family: "monospace"
        font.pixelSize: 11
        leftPadding: 8
        rightPadding: 8
        contentItem: Text {
            text: button.text
            font: button.font
            color: button.enabled ? RuntimeTheme.GGTheme.text : RuntimeTheme.GGTheme.dim
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            color: button.down ? RuntimeTheme.GGTheme.selected : RuntimeTheme.GGTheme.canvas
            border.color: button.checked ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.edge
            radius: 3
        }
    }
    component FlowChoice: ComboBox {
        palette.base: RuntimeTheme.GGTheme.canvas
        palette.window: RuntimeTheme.GGTheme.canvas
        palette.button: RuntimeTheme.GGTheme.canvas
        palette.text: RuntimeTheme.GGTheme.text
        palette.windowText: RuntimeTheme.GGTheme.text
        palette.buttonText: RuntimeTheme.GGTheme.text
        palette.highlight: RuntimeTheme.GGTheme.selected
        palette.highlightedText: RuntimeTheme.GGTheme.bright
        font.pixelSize: 11
    }

    function parse(raw) {
        try { return JSON.parse(String(raw || "{}")) } catch (err) { return {} }
    }
    function stateLabel(value) {
        var names = {IDLE: "Redo", READY: "Redo", WAITING: "Väntar", RUNNING: "Kör", PAUSED: "Pausad",
            COMPLETED: "Klart", FAILED: "Fel", BLOCKED: "Behöver hjälp", CANCELLED: "Avbruten"}
        return names[String(value || "").toUpperCase()] || String(value || "")
    }
    function executionNote() {
        if (root.status.approval_notice) return String(root.status.approval_notice)
        if (root.status.notice) return String(root.status.notice)
        if (root.execution.reason) return String(root.execution.reason)
        var notes = {EXPLICIT_START_REQUIRED: "Starta när planen är klar.", AUTHORIZATION_REQUIRED: "Godkänn den här körningen i chatten för att starta.",
            AUTHORIZATION_CHANGED: "Uppgiftens godkännande har ändrats. Körningen är pausad.",
            ADAPTIVE_START: "Samtidigheten anpassas efter svarstider och tillgänglig kapacitet.",
            ADAPTIVE_SUCCESS: "Samtidigheten anpassas efter svarstider och tillgänglig kapacitet.",
            PROVIDER_COOLDOWN: "Codex behöver en kort paus innan fler arbetare startas.",
            PROVIDER_LOGIN_REQUIRED: "Logga in i Codex och fortsätt sedan körningen.",
            LOW_DISK_SPACE: "Det finns för lite ledigt diskutrymme. Frigör utrymme och fortsätt sedan körningen.",
            LOW_MEMORY: "Arbetsminnet räcker inte för fler arbetare just nu. Frigör minne och fortsätt sedan körningen.",
            CPU_PRESSURE: "Datorn är belastad. FLOW väntar med fler arbetare.",
            RESOURCE_MEASUREMENT_UNAVAILABLE: "Kapaciteten kan inte mätas. FLOW använder en arbetare åt gången.",
            PAUSED_DRAINING: "Pausad. Aktiva uppgifter får bli klara; nya startas inte.",
            DEADLINE: "Tidsbudgeten är slut. Färdiga resultat finns kvar.", CALL_BUDGET: "Körningens anropsbudget är slut. Färdiga resultat finns kvar.",
            PARENT_DEADLINE: "Samtalsuppgiftens gemensamma tidsbudget är slut.",
            PARENT_CALL_BUDGET: "Samtalsuppgiftens gemensamma anropsbudget är slut.",
            CANCELLED: "Körningen är avbruten.", RESUMED: "Körningen fortsätter."}
        return notes[String(root.execution.capacity_reason || "")] || ""
    }
    function applyRaw(raw) {
        if (raw === undefined || raw === null)
            return
        var value = String(raw)
        if (value === root.statusJson)
            return
        root.statusJson = value
        var runId = String(root.run.id || "")
        if (runId !== root.lastRun) {
            root.lastRun = runId
            root.pageCursor = "0"
            root.cursorHistory = []
            root.selectedJob = ""
            root.jobDetail = "Välj en uppgift för att läsa resultatet."
        }
        if (!root.configLoaded)
            root.loadConfig()
        if (root.visible && root.showJobs)
            Qt.callLater(root.refreshJobs)
        Qt.callLater(function() { logFlick.contentY = Math.max(0, logFlick.contentHeight - logFlick.height) })
    }
    function refresh() {
        if (root.surfaceHost && root.surfaceHost.flowTuiStatus)
            root.applyRaw(root.surfaceHost.flowTuiStatus())
        if (root.showJobs)
            root.refreshJobs()
    }
    function submit() {
        var value = String(root.draft || "").trim()
        if (root.busy || root.draining || !value.length || !root.surfaceHost || !root.surfaceHost.flowTuiSubmit)
            return
        root.localError = ""
        root.applyRaw(root.surfaceHost.flowTuiSubmit(value))
        if (!root.status.error) { root.draft = ""; input.text = "" }
    }
    function command(name) {
        if (!root.surfaceHost || !root.surfaceHost[name])
            return
        root.localError = ""
        root.applyRaw(root.surfaceHost[name]())
    }
    function loadConfig() {
        var config = root.status.next_config || root.status.config || root.run.config || root.status.limits || {}
        if (!Object.keys(config).length)
            return
        concurrency.text = String(config.max_inflight || 4)
        calls.text = String(config.max_calls || 1000)
        deadline.text = String(config.deadline_s || 3600)
        timeout.text = String(config.timeout_s || 300)
        retries.text = String(config.retries === undefined ? 2 : config.retries)
        var roles = config.roles || {}
        for (var i = 0; i < root.roleNames.length; ++i) {
            var row = modelFields.itemAt(i)
            if (row) row.modelText = String((roles[root.roleNames[i]] || {}).model || "")
        }
        root.configLoaded = true
    }
    function saveConfig(rebudget) {
        var method = rebudget ? "flowTuiRebudget" : "flowTuiConfigure"
        if (!root.surfaceHost || !root.surfaceHost[method])
            return
        var config = {roles: {}, max_inflight: Number(concurrency.text), max_calls: Number(calls.text),
            deadline_s: Number(deadline.text), timeout_s: Number(timeout.text), retries: Number(retries.text)}
        if (!(config.max_inflight >= 1 && config.max_calls >= 1 && config.deadline_s >= 1 && config.timeout_s >= 1 && config.retries >= 0)) {
            root.localError = "Ange positiva budgetar och minst en samtidig arbetare."
            return
        }
        if (rebudget) {
            delete config.roles
        } else {
            for (var i = 0; i < root.roleNames.length; ++i)
                config.roles[root.roleNames[i]] = {provider: "codex", model: modelFields.itemAt(i).modelText.trim()}
        }
        root.localError = ""
        root.applyRaw(root.surfaceHost[method](JSON.stringify(config)))
    }
    function importJobs(add) {
        var value
        try { value = JSON.parse(planEditor.text) } catch (err) {
            root.localError = "Planen måste vara giltig JSON."
            return
        }
        var method = add ? "flowTuiAddJobs" : "flowTuiImportPlan"
        if (!root.surfaceHost || !root.surfaceHost[method]) return
        if ((add && !Array.isArray(value)) || (!add && (Array.isArray(value) || !value || typeof value !== "object"))) {
            root.localError = add ? "Lägg till en JSON-lista med uppgifter." : "Importera ett JSON-objekt med request och jobs."
            return
        }
        root.localError = ""
        root.applyRaw(root.surfaceHost[method](JSON.stringify(value)))
    }
    function refreshJobs() {
        if (!root.visible || !root.showJobs || !root.surfaceHost || !root.surfaceHost.flowTuiJobs) return
        var state = String(stateFilter.currentValue || "")
        var page = root.parse(root.surfaceHost.flowTuiJobs(root.pageCursor, 50, state))
        var nested = page.jobs || page
        root.jobRows = nested.items || page.items || (Array.isArray(page.jobs) ? page.jobs : [])
        var next = nested.next_cursor === undefined ? page.next_cursor : nested.next_cursor
        root.nextCursor = next === undefined || next === null || String(next) === "0" ? "" : String(next)
        if (root.selectedJob) root.loadDetail(root.selectedJob)
    }
    function changePage(forward) {
        if (forward) {
            if (!root.nextCursor) return
            root.cursorHistory = root.cursorHistory.concat([root.pageCursor])
            root.pageCursor = root.nextCursor
        } else {
            if (!root.cursorHistory.length) return
            var history = root.cursorHistory.slice()
            root.pageCursor = history.pop()
            root.cursorHistory = history
        }
        root.refreshJobs()
    }
    function loadDetail(jobId) {
        root.selectedJob = String(jobId || "")
        if (!root.selectedJob || !root.surfaceHost || !root.surfaceHost.flowTuiJobDetail) return
        var response = root.parse(root.surfaceHost.flowTuiJobDetail(root.selectedJob))
        var detail = response.job || response
        var result = detail.result || detail.output || ""
        if (typeof result === "object") {
            if (result.output !== undefined) result = result.output
            if (result && typeof result === "object") result = JSON.stringify(result, null, 2)
        }
        root.jobDetail = String(detail.title || detail.key || detail.role || "Uppgift") + " · " + String(detail.state || detail.status || "")
            + "\n\n" + String(detail.prompt || detail.description || "") + (result ? "\n\n" + String(result) : "")
            + (detail.error ? "\n\n" + String(detail.error) : "")
    }
    function runChoices() {
        var rows = root.status.recent_runs || []
        var choices = [{label: "Tidigare körningar", key: ""}]
        for (var i = 0; i < rows.length; ++i)
            choices.push({label: String(rows[i].request || rows[i].title || "FLOW").slice(0, 60)
                + " · " + String(rows[i].state || ""), key: String(rows[i].id || "")})
        return choices
    }

    Connections {
        target: root.surfaceHost
        function onFlowTuiChanged(raw) { root.applyRaw(raw) }
    }
    Component.onCompleted: root.refresh()
    onVisibleChanged: { if (visible) root.refresh() }
    onShowJobsChanged: { if (showJobs) root.refreshJobs() }
    Rectangle { anchors.fill: parent; color: RuntimeTheme.GGTheme.panel }

    ColumnLayout {
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.bottom: inputBar.top; anchors.margins: 8; spacing: 6
        RowLayout {
            Layout.fillWidth: true
            GGText { colorKey: "ui.FlowTuiHole.1"; text: "FLOW · " + root.stateLabel(root.runState); color: root.busy ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 13; font.bold: true; Layout.fillWidth: true }
            FlowButton { text: "Modeller / budget"; checkable: true; checked: root.showConfig; onClicked: root.showConfig = !root.showConfig }
            FlowButton { text: "Plan"; checkable: true; checked: root.showImport; onClicked: root.showImport = !root.showImport }
        }
        GGText {
            colorKey: "ui.FlowTuiHole.2"; Layout.fillWidth: true
            text: "Totalt " + String(root.counts.total || 0) + " · aktiva " + String(root.counts.running || 0)
                + " · klara " + String(root.counts.completed || 0) + " · väntar " + String(Number(root.counts.ready || 0) + Number(root.counts.waiting || 0))
                + " · fel " + String(Number(root.counts.failed || 0) + Number(root.counts.blocked || 0)) + " · avbrutna " + String(root.counts.cancelled || 0)
            color: RuntimeTheme.GGTheme.dim; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        GGText {
            colorKey: "ui.FlowTuiHole.17"; Layout.fillWidth: true; visible: root.hasRun
            text: "Samtidighet " + String(root.execution.desired_inflight || root.execution.capacity || 0) + " / " + String((root.run.config || {}).max_inflight || 0)
                + " · kapacitet " + String(root.execution.capacity || 0)
                + " · modellanrop " + String(root.run.calls || 0) + " / " + String((root.run.config || {}).max_calls || 0)
            color: RuntimeTheme.GGTheme.dim; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        Flow {
            Layout.fillWidth: true; spacing: 5
            FlowButton { objectName: "flowStart"; text: "Starta"; enabled: root.hasRun && !root.busy && !root.draining && !root.status.budget_expired; onClicked: root.command("flowTuiStart") }
            FlowButton { objectName: "flowPause"; text: "Pausa / låt aktiva bli klara"; enabled: root.busy; onClicked: root.command("flowTuiPause") }
            FlowButton { objectName: "flowResume"; text: "Fortsätt"; enabled: root.runState === "PAUSED" && !root.status.budget_expired; onClicked: root.command("flowTuiResume") }
            FlowButton { objectName: "flowStop"; text: "Avbryt"; enabled: root.busy || root.draining || root.runState === "PAUSED"; onClicked: root.command("flowTuiStop") }
            FlowButton { text: "Uppgifter"; checkable: true; checked: root.showJobs; onClicked: root.showJobs = !root.showJobs }
            FlowButton { text: "Ny körning"; enabled: !root.busy && !root.draining; onClicked: root.command("flowTuiReset") }
        }
        GGText {
            colorKey: "ui.FlowTuiHole.3"; Layout.fillWidth: true; visible: text.length > 0
            text: root.localError || String(root.status.error || root.executionNote())
            color: root.localError || root.status.error ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.dim
            font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        ScrollView {
            id: settingsView
            visible: root.showConfig; Layout.fillWidth: true
            Layout.preferredHeight: Math.min(configColumn.implicitHeight + 12, root.height * 0.4); clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                id: configColumn
                width: settingsView.availableWidth; spacing: 5
                GGText { colorKey: "ui.FlowTuiHole.4"; text: "Nästa körning · Codex i varje roll. Tom modell ärver din Codex-inställning."; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Repeater {
                    id: modelFields; model: root.roleNames
                    delegate: RowLayout {
                        required property int index
                        required property string modelData
                        property alias modelText: roleModel.text
                        Layout.fillWidth: true
                        GGText { colorKey: "ui.FlowTuiHole.5"; text: root.roleLabels[index] + " · Codex"; color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; Layout.preferredWidth: 158 }
                        GgField { id: roleModel; objectName: "flowModel_" + modelData; placeholderText: "ärv inställning"; Layout.fillWidth: true }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    Column { GGText { colorKey: "ui.FlowTuiHole.6"; text: "Tak samtidiga"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: concurrency; objectName: "flowMaxInflight"; width: 105; text: "4"; validator: IntValidator { bottom: 1 } } }
                    Column { GGText { colorKey: "ui.FlowTuiHole.7"; text: "Modellanrop"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: calls; objectName: "flowMaxCalls"; width: 105; text: "1000"; validator: IntValidator { bottom: 1 } } }
                    Column { GGText { colorKey: "ui.FlowTuiHole.8"; text: "Deadline (s)"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: deadline; objectName: "flowDeadline"; width: 105; text: "3600"; validator: IntValidator { bottom: 1 } } }
                    Column { GGText { colorKey: "ui.FlowTuiHole.9"; text: "Anropstid (s)"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: timeout; objectName: "flowTimeout"; width: 105; text: "300"; validator: IntValidator { bottom: 1 } } }
                    Column { GGText { colorKey: "ui.FlowTuiHole.10"; text: "Omförsök"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: retries; objectName: "flowRetries"; width: 80; text: "2"; validator: IntValidator { bottom: 0 } } }
                }
                GGText { colorKey: "ui.FlowTuiHole.11"; text: "Kön har inget fast antalstak. Samtidighet, anrop och tid styr hur mycket som körs åt gången."; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    FlowButton { text: "Spara för nästa körning"; onClicked: root.saveConfig(false) }
                    FlowButton { objectName: "flowRebudget"; text: "Budget för pausad körning"; visible: root.runState === "PAUSED" && !root.draining && !root.status.assistant_managed; onClicked: root.saveConfig(true) }
                }
            }
        }
        ColumnLayout {
            visible: root.showImport; Layout.fillWidth: true
            GGText { colorKey: "ui.FlowTuiHole.12"; text: "Beskriv uppgiften nedan för en modellplan, eller importera en egen plan. Import startar inga arbetare."; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 90; clip: true
                TextArea {
                    id: planEditor; objectName: "flowPlanEditor"
                    placeholderText: '{"request":"Mitt mål","jobs":[{"key":"deluppgift-1","prompt":"Gör ...","role":"worker"}]}'
                    color: RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 11; selectByMouse: true; wrapMode: TextEdit.Wrap
                    background: Rectangle { color: RuntimeTheme.GGTheme.canvas; border.color: RuntimeTheme.GGTheme.edge }
                }
            }
            Flow {
                Layout.fillWidth: true; spacing: 6
                FlowButton { text: "Importera ny plan"; enabled: !root.busy && !root.draining; onClicked: root.importJobs(false) }
                FlowButton { text: "Lägg till lista i kön"; enabled: root.hasRun; onClicked: root.importJobs(true) }
            }
        }
        FlowChoice {
            objectName: "flowRecentRuns"; Layout.fillWidth: true; Layout.preferredHeight: 27
            model: root.runChoices(); textRole: "label"; enabled: !root.busy && !root.draining
            onActivated: function(index) {
                var key = model[index].key
                if (key && root.surfaceHost && root.surfaceHost.flowTuiSelectRun) root.applyRaw(root.surfaceHost.flowTuiSelectRun(key))
            }
        }
        SplitView {
            Layout.fillWidth: true; Layout.fillHeight: true
            orientation: width >= 850 ? Qt.Horizontal : Qt.Vertical; clip: true
            Flickable {
                id: logFlick; objectName: "flowTuiLog"
                SplitView.fillWidth: true; SplitView.fillHeight: true; SplitView.minimumHeight: 70
                clip: true; contentWidth: width; contentHeight: logCol.y + logCol.height + 8; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: GgScrollBar {}
                Column {
                    id: logCol; y: 8; width: logFlick.width; spacing: 10
                    GGText { colorKey: "ui.FlowTuiHole.13"; visible: root.transcript.length === 0; width: parent.width; text: "FLOW delar upp ett mål, kör Codex-arbetare i en beständig kö och samlar deras resultat. Modellerna kan väljas per roll."; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 12; wrapMode: Text.WordWrap }
                    Repeater {
                        model: root.transcript
                        delegate: ChatNode {
                            required property var modelData
                            authorLabel: String(modelData.role || "FLOW")
                            nodeKind: String(modelData.role || "").toUpperCase() === "YOU" ? "REQUEST" : "REPLY"
                            bodyText: String(modelData.text || "")
                            provenanceClass: String(modelData.provenance_class || "REAL_UI_STATE")
                            maxBubbleWidth: Math.max(160, logCol.width - 8)
                        }
                    }
                }
            }
            ColumnLayout {
                visible: root.showJobs; SplitView.preferredWidth: 360; SplitView.preferredHeight: 260; SplitView.minimumHeight: 100; spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    FlowChoice {
                        id: stateFilter; objectName: "flowJobFilter"; Layout.fillWidth: true; Layout.preferredHeight: 26
                        model: [{label: "Alla uppgifter", key: ""}, {label: "Redo", key: "READY"},
                            {label: "Väntar", key: "WAITING"}, {label: "Kör", key: "RUNNING"},
                            {label: "Klart", key: "COMPLETED"}, {label: "Fel", key: "FAILED"},
                            {label: "Behöver hjälp", key: "BLOCKED"}, {label: "Avbrutna", key: "CANCELLED"}]
                        textRole: "label"; valueRole: "key"
                        onActivated: { root.pageCursor = "0"; root.cursorHistory = []; root.refreshJobs() }
                    }
                    FlowButton { text: "‹"; enabled: root.cursorHistory.length > 0; onClicked: root.changePage(false) }
                    FlowButton { objectName: "flowNextPage"; text: "›"; enabled: root.nextCursor.length > 0; onClicked: root.changePage(true) }
                }
                GGText { colorKey: "ui.FlowTuiHole.14"; text: "Sida " + (root.cursorHistory.length + 1) + " · högst 50 uppgifter per sida"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10 }
                ListView {
                    id: jobList; objectName: "flowJobList"; Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 50
                    clip: true; reuseItems: true; model: root.jobRows
                    ScrollBar.vertical: GgScrollBar {}
                    delegate: Rectangle {
                        required property var modelData
                        objectName: "flowJobDelegate"; width: jobList.width; height: 48
                        color: String(modelData.id || modelData.job_id || "") === root.selectedJob ? RuntimeTheme.GGTheme.selected : RuntimeTheme.GGTheme.canvas
                        border.color: RuntimeTheme.GGTheme.edge
                        Column {
                            anchors.fill: parent; anchors.margins: 5
                            GGText { colorKey: "ui.FlowTuiHole.15"; width: parent.width; text: String(modelData.title || modelData.key || modelData.prompt || modelData.role || "Uppgift"); color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; elide: Text.ElideRight }
                            GGText { colorKey: "ui.FlowTuiHole.16"; text: root.stateLabel(modelData.state || modelData.status) + " · " + String(modelData.role || "worker"); color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10 }
                        }
                        MouseArea { anchors.fill: parent; onClicked: root.loadDetail(modelData.id || modelData.job_id) }
                    }
                }
                ScrollView {
                    Layout.fillWidth: true; Layout.preferredHeight: 100; clip: true
                    TextArea {
                        objectName: "flowJobDetail"; text: root.jobDetail; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap
                        color: RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 11
                        background: Rectangle { color: RuntimeTheme.GGTheme.canvas; border.color: RuntimeTheme.GGTheme.edge }
                    }
                }
            }
        }
    }
    RowLayout {
        id: inputBar; objectName: "flowTuiInputBar"
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 8
        height: 30; spacing: 8
        GgField {
            id: input; objectName: "flowTuiPrompt"; Layout.fillWidth: true; enabled: !root.busy && !root.draining
            placeholderText: "Beskriv målet för FLOW"; text: root.draft; onTextChanged: root.draft = text; Keys.onReturnPressed: root.submit()
        }
        FlowButton { text: "Skicka"; enabled: !root.busy && !root.draining && root.draft.trim().length > 0; onClicked: root.submit() }
    }
}
