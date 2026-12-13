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
    property var handoffDetail: ({})
    property var dependencyRows: []
    property var dependencyStatus: ({})
    property string dependencyCursor: "0"
    property string dependencyNext: ""
    property var dependencyHistory: []
    property var detailHistory: []
    property bool blockingDependencies: true
    property string historyCursor: "0"
    property string historyNext: ""
    property var historyPrevious: []
    property string historyText: ""
    property string historyError: ""
    property bool recoveryWaiting: false
    property bool recoveryReclaimPending: false
    property int recoveryAttempt: 0
    property string recoveryExplanation: ""
    property var forkPreview: ({})
    property bool showOutcomeReview: false
    property string reviewRevision: ""
    property string reviewOutcome: "UNASSESSED"
    property string reviewGoal: "UNKNOWN"
    property string planBaseRevision: ""
    property string planBaseRun: ""
    property bool showFullRecord: false
    property string fullRecordKind: "task"
    property string fullRecordId: ""
    property string fullRecordRevision: ""
    property string fullRecordText: ""
    property int fullRecordOffset: 0
    property var fullRecordNext: null
    property var fullRecordPrevious: []
    property var fullRecordRows: []
    property string fullIndexNext: ""
    onShowImportChanged: {
        if (root.showImport) {
            root.planBaseRevision=String((((root.status.work_report || {}).outcome || {}).task_revision) || "")
            root.planBaseRun=String(root.run.id || "")
        }
    }
    property string localError: ""
    readonly property var status: parse(root.statusJson)
    readonly property var run: root.status.run || root.status.task || {}
    readonly property var counts: root.status.counts || {}
    readonly property var execution: root.status.execution || {}
    readonly property var transcript: root.status.transcript || []
    ListModel { id: transcriptModel }
    readonly property string runState: String(root.run.state || "IDLE").toUpperCase()
    readonly property bool busy: root.runState === "RUNNING"
    readonly property bool draining: Number(root.counts.running || root.execution.actual_inflight || 0) > 0
    readonly property bool hasRun: String(root.run.id || "").length > 0
    readonly property var roleNames: ["planner", "worker", "reviewer", "integrator"]
    readonly property var roleLabels: ["Planerare", "Arbetare", "Granskare", "Sammanställare"]

    component FlowButton: Button {
        id: button
        implicitHeight: 27
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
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
            border.color: button.visualFocus ? RuntimeTheme.GGTheme.muted : button.checked ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.edge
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
            HANDOFF_REQUIRED_SOURCE_MISSING: "Obligatoriskt underlag saknas. Återställ samma källrevision och fortsätt sedan från sparat läge.",
            HANDOFF_REQUIRED_SOURCE_REVISION: "Obligatoriskt underlag har en annan revision. Körningen väntar med det senast godkända resultatet bevarat.",
            HANDOFF_REQUIRED_SOURCE_POSITION: "Den obligatoriska källpositionen saknas. Kontrollera underlaget före fortsatt körning.",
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
    function controlNote(value) {
        if (!value || value.schema !== "gg.flow-control-receipt.v1") return ""
        var before = value.before || ({}), after = value.observed || ({})
        return "Statusåtgärd " + String(value.action) + ": " + stateLabel(before.state) + " → " + stateLabel(after.state)
            + " · arbetsjobb " + String((before.counts || {}).total || 0) + " → " + String((after.counts || {}).total || 0)
            + " · nya jobb 0 · extern effekt ej observerad · händelse " + String(value.event_cursor)
    }
    function measurementNumber(value) { return value===null || value===undefined ? "okänt" : Number(value).toFixed(3) }
    function measurementSummary(value) {
        if (!value) return ""
        var path=value.critical_path || ({}), capacity=value.capacity || ({}), reads=value.status_reads || ({})
        return "Mätdefinition: "+String(value.definitions)+" · observerat körspann "+root.measurementNumber(value.observed_dispatch_span_seconds)+" s"
            + "\nHärledd beroendeväg: "+String(path.state)+" · "+root.measurementNumber(path.seconds)+" s · "+JSON.stringify((path.path || []).map(function(row) {return row.key}))+(path.path_truncated ? " (fortsätter)" : "")
            + "\nKapacitet: högst "+String(capacity.configured)+" · högst medgivna försök "+String(capacity.peak_admitted_leases)+" · köförsök "+String(value.dispatches)+" · omtag "+String(value.retries)
            + "\nAccepterade körresultat "+String(value.completed_current_results)+" · bevarade rader "+String(value.retained_rows_not_new_computation)+" · cache-resultat "+String(value.cached_results_not_provider_execution)+" · kontraktskontroller "+String(value.actual_handoff_contract_checks)
            + " · överlämnade inrevisioner "+String(value.accepted_handoff_transfers)
            + "\nStatusläsningar "+String(reads.total)+" · oförändrad händelsemarkör "+String(reads.unchanged_event_watermark)+" · lästa rader "+String(reads.rows_read)+" (inte nya beräkningar)."
            + "\nPengakostnad, modellberäkning, källrelevans och svarens riktighet: okända. Provider-rapporterade token räknas separat: "+JSON.stringify((value.provider_reported_usage || {}).providers || {})
    }
    function measurementDetail(value) {
        if (!value) return ""
        var events=value.events || ({}), text="\n\nNodmätning "+String(value.definitions)
            + "\nAvslutad READY-väntan "+root.measurementNumber(events.ready_wait_seconds)+" s · förkravsväntan "+root.measurementNumber(events.dependency_wait_seconds)+" s"
            + "\nStängda försöksintervall "+root.measurementNumber(events.closed_attempt_seconds)+" s · öppna försök "+String(events.open_attempts || 0)+" · återtagna lease-intervall är övre gränser: "+String(events.lease_upper_bound_intervals || 0)
        ;(value.host_intervals || []).forEach(function(trace) {
            text+="\nHost "+String(trace.stage)+" försök "+String(trace.attempt)+": "+root.measurementNumber(trace.elapsed_seconds)+" s"
            Object.keys(trace.aggregates || {}).forEach(function(name) {
                var phase=trace.aggregates[name]
                text+="\n  "+name+": "+root.measurementNumber(phase.seconds)+" s · anrop "+String(phase.calls)+" · avvisade/fel "+String(phase.raised)+" · observerade byte "+String(phase.byte_observations ? phase.bytes : "okänt")
            })
            if (trace.spans_truncated) text+="\nFler delintervall finns bara i summeringen."
        })
        text+="\nKontrollkällor: "+JSON.stringify((value.checks || []).map(function(row) {return {key:row.key,attempt:row.attempt,state:(row.verification || {}).state,source:row.source}}))
            + "\nDatarevision: "+String((value.data_revision || {}).state)+" · extern aktualitet okänd. Källrelevans och svarens riktighet bedöms separat och är inte fastställda."
            + "\nSparade felsteg: "+JSON.stringify(events.failures || [])
            + "\nIntervall kan överlappa. Adaptertid är inte ren modellberäkning; externa verktyg och semantisk kvalitet är inte observerade."
        return text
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
            root.showFullRecord=false;root.fullRecordPrevious=[];root.fullRecordRows=[]
            root.forkPreview = ({})
            root.pageCursor = "0"
            root.cursorHistory = []
            root.selectedJob = ""
            root.historyText = ""; root.historyError = ""
            root.recoveryWaiting = false; root.recoveryReclaimPending = false; root.recoveryAttempt = 0; root.recoveryExplanation = ""
            root.dependencyRows = []
            root.dependencyStatus = ({})
            root.detailHistory = []
            root.dependencyCursor = "0"
            root.dependencyHistory = []
            root.historyCursor = "0"; root.historyPrevious = []; root.historyNext = ""
            root.jobDetail = "Välj en uppgift för att läsa resultatet."
            root.handoffDetail=({})
        }
        if (!root.configLoaded)
            root.loadConfig()
        if (root.visible && root.showJobs)
            Qt.callLater(root.refreshJobs)
        Qt.callLater(function() { logFlick.contentY = Math.max(0, logFlick.contentHeight - logFlick.height) })
    }
    function syncTranscript(rows) {
        if (!transcriptModel) return
        for (var index=0; index<rows.length; ++index) {
            var source=rows[index], author=String(source.role || "FLOW")
            var row={author:author, node_type:author.toUpperCase()==="YOU" ? "REQUEST" : "REPLY",
                body:String(source.text || ""), provenance:String(source.provenance_class || "REAL_UI_STATE")}
            if (index>=transcriptModel.count) transcriptModel.append(row)
            else {
                var existing=transcriptModel.get(index)
                Object.keys(row).forEach(function(key) {
                    if (existing[key]!==row[key]) transcriptModel.setProperty(index,key,row[key])
                })
            }
        }
        if (transcriptModel.count>rows.length) transcriptModel.remove(rows.length,transcriptModel.count-rows.length)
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
    function prepareReflectionCorrection(interpretationId, correction) {
        var accepted=root.handoffDetail.accepted || ({}), reflection=accepted.reflection
        if (!reflection || !String(correction).trim() || !String(interpretationId).trim()) return false
        var contract=JSON.parse(JSON.stringify(root.handoffDetail.contract)), found=false
        ;(reflection.interpretations || []).forEach(function(row) { if (row.id===interpretationId) found=true })
        if (!found) { root.localError="Välj en tolkning från det sparade resultatet."; return false }
        contract.kind="NOTE";contract.require_review=false
        contract.sources=(accepted.sources || []).map(function(row) {
            return {kind:row.kind,path:row.path,source_sha256:row.source_sha256,start_line:row.start_line,end_line:row.end_line}
        })
        contract.reflection.previous_revision={run_id:accepted.run_id,job_id:accepted.job_id,revision_sha256:accepted.revision_sha256}
        contract.reflection.corrections=[{interpretation_id:interpretationId,text:String(correction).trim()}]
        planEditor.text=JSON.stringify({request:String(accepted.task || "Källbunden reflektion")+" — användarrättelse",
            jobs:[{key:"reflection-correction",prompt:"Bevara användarens rättelse och jämför med den tidigare versionsbundna tolkningen.",handoff_contract:contract}]},null,2)
        root.showImport=true;root.localError="Rättad plan är förberedd. Importera den när rättelsen stämmer; inga arbetare har startats."
        return true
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
    function analysisCacheNote(value) {
        if (!value) return ""
        var state = String(value.status || "")
        if (state !== "CACHE_MATCH_AT_CHECK")
            return "\nCache: " + state + " · " + String(value.reason || "")
        var origin = value.provenance || ({})
        var output = JSON.stringify(value.output || ({}), null, 2)
        var excerpt = output.slice(0, 1600)
        return "\n\nCache: historisk godkänd analysdata · CACHE_MATCH_AT_CHECK"
            + "\nKontrolltid: " + String(value.observation_as_of || origin.checked || "okänd")
            + " · aktuell färskhet ej återkontrollerad."
            + "\nUrsprung: " + String(origin.source_job_key || "analys")
            + " · försök " + String(origin.source_attempt || 0)
            + " · granskare " + String(origin.reviewer_key || "okänd")
            + "\nIngen ny körning, effekt eller nytt godkännande."
            + "\n" + excerpt + (excerpt.length < output.length ? "\n[Cacheutdrag förkortat]" : "")
    }
    function conditionsNote(value) {
        if (!value) return ""
        var saved = value.historical_execution || ({})
        var policy = saved.policy || ({})
        var protocol = value.current_protocol || ({})
        var run = value.saved_run_conditions || ({})
        var limits = run.limits || ({})
        var historicalLimits = saved.limits || ({})
        return "\n\nVillkor: sparad körning nu · anrop " + String(limits.max_calls || 0)
            + " · samtidighet " + String(limits.max_inflight || 0)
            + " · timeout " + String(limits.timeout_s || 0)
            + " s · omförsök " + String(limits.retries || 0)
            + " · tidsbudget " + String(limits.deadline_s || 0) + " s"
            + " · deadline " + String(run.expires_at || "okänd")
            + "\nHistoriska verktygsgränser: " + String(value.historical_status || "UNKNOWN")
            + " · observerat försök " + String(value.observed_attempt || "okänt")
            + " · aktuellt försök " + String(value.current_attempt || 0)
            + (saved.policy ? "\nHistoriskt försöks villkor: anrop " + String(historicalLimits.max_calls || 0)
                + " · samtidighet " + String(historicalLimits.max_inflight || 0)
                + " · timeout " + String(historicalLimits.timeout_s || 0)
                + " s · omförsök " + String(historicalLimits.retries || 0)
                + " · tidsbudget " + String(historicalLimits.deadline_s || 0)
                + " s · deadline " + String(saved.expires_at || "okänd") : "")
            + (saved.policy ? "\nLäsning: " + String(policy.read_scope)
                + " · arbetsyta konfigurerad " + String(policy.workspace_read_configured)
                + "\nSkrivning: " + String(policy.source_writes)
                + " · verktygsnätverk: " + String(policy.tool_network)
                + "\nKällprogram: " + String(policy.source_program_execution)
                + " · kommandon: " + String(policy.command_execution)
                + " · unified_exec avstängt: " + String(policy.unified_exec_disabled) : "")
            + "\nProtokoll nu: " + String(protocol.kind || "UNKNOWN")
            + " · " + String(protocol.operator_schema || "UNKNOWN")
            + " · " + String(protocol.service_schema || "UNKNOWN")
            + "\nMCP Tasks: " + (protocol.mcp_tasks_supported ? "stöds" : "stöds inte")
            + " · SDK " + String(protocol.tasks_sdk || "UNKNOWN")
            + " · extension " + String(protocol.tasks_extension || "UNKNOWN")
            + "\nTasks-källreferens: " + String(protocol.tasks_source_reference_version || "UNKNOWN")
            + " · capability-förhandling " + String(protocol.capability_negotiation || "UNKNOWN")
            + "\nStopp gäller egen FLOW-körning och ägt processträd; fjärranropets avbrott är inte styrkt."
            + "\nHistorik ger ingen behörighet; aktuellt godkännande och aktuell verktygspolicy är inte återkontrollerade."
    }
    function loadDetail(jobId) {
        var nextJob = String(jobId || "")
        if (nextJob !== root.selectedJob) {
            root.dependencyCursor = "0"
            root.dependencyHistory = []
            root.historyCursor = "0"; root.historyPrevious = []; root.historyNext = ""
        }
        root.selectedJob = nextJob
        if (!root.selectedJob || !root.surfaceHost || !root.surfaceHost.flowTuiJobDetail) return
        var response = root.parse(root.surfaceHost.flowTuiJobDetail(root.selectedJob))
        var detail = response.job || response
        root.dependencyStatus = detail.dependency_status || ({})
        var blocker = root.dependencyStatus.blocker || ({})
        var result = detail.result !== undefined ? detail.result : detail.output
        var hasResult = result !== undefined && result !== null
        if (result && typeof result === "object") {
            if (result.output !== undefined) result = result.output
            if (result && typeof result === "object") result = JSON.stringify(result, null, 2)
        }
        root.handoffDetail=detail.handoff || ({})
        root.jobDetail = String(detail.title || detail.key || detail.role || "Uppgift") + " · " + String(detail.state || detail.status || "")
            + "\n" + root.originNote(detail.result_origin)
            + "\n\n" + String(detail.prompt || detail.description || "") + (hasResult ? "\n\n" + String(result) : "")
            + (detail.error ? "\n\n" + String(detail.error) : "")
            + (blocker.message ? "\n\n" + String(blocker.message) : "")
            + (detail.stage ? "\nSteg: " + String(detail.stage) + " · kvitto " + String((detail.receipt || {}).attempt || 0) : "")
        root.recoveryWaiting = !!(detail.recovery || {}).waiting_on_previous_lease
        root.recoveryReclaimPending = !!(detail.recovery || {}).reclaim_pending
        root.recoveryAttempt = Number((detail.recovery || {}).attempt || 0)
        root.recoveryExplanation = String((detail.recovery || {}).explanation || "")
        root.jobDetail += root.analysisCacheNote(detail.analysis_cache)
        if (detail.data_origin && detail.data_origin.kind === "SOURCE_CACHE_REUSED")
            root.jobDetail += "\nCache-dispatch: nytt provideranrop 0 · räknas mot försöksbudgeten."
        root.jobDetail += root.conditionsNote(detail.conditions)
        root.jobDetail += root.usageNote(detail.usage)
        root.jobDetail += root.modelLaunchNote(detail.model_launch)
        root.jobDetail += root.workReportNote(detail.work_report)
        root.jobDetail += root.measurementDetail(detail.measurements)
        root.jobDetail += root.contributionNote(detail.contributions)
        if (detail.stale) root.jobDetail += "\nINAKTUELLT: " + String(detail.stale.reason) + " · tidigare läge " + String(detail.stale.previous_state)
        if (detail.error_message) root.jobDetail += "\n"+String(detail.error_message)
        if (detail.review_status) root.jobDetail += "\n" + String(detail.review_status.explanation || "")
        if (detail.response_validation) {
            var response = detail.response_validation
            root.jobDetail += "\nSvarskontrakt: " + String(response.format_state)
                + " · tillåtna val " + JSON.stringify((response.contract || {}).choices || [])
                + "\nKategori: " + String(response.category) + " · poäng: " + String(response.score)
                + " · rapporterad sannolikhet: " + String(response.reported_probability)
                + "\nStrukturkontroll verifierar varken innehållets riktighet eller en handling. Sannolikhetens kalibrering är inte fastställd."
        }
        if (detail.role_io) {
            var roleIO=detail.role_io, savedRole=roleIO.record || ({})
            root.jobDetail += "\nRollgräns: " + String((roleIO.contract || {}).mode) + " · " + String(roleIO.record_status)
                + " · " + String(savedRole.completion || "NOT_OBSERVED")
                + "\nTillåtna rollverktyg: " + JSON.stringify(savedRole.allowed_tools || [])
                + "\nKällskrivning: ingen behörighet · kandidatverktyg " + String(savedRole.write_tool || "ej observerat")
                + "\nFörväntade kandidatfiler: " + JSON.stringify((roleIO.contract || {}).output_files || [])
                + "\nSparade kandidatfiler: " + JSON.stringify(savedRole.candidate_outputs || [])
                + "\nSaknade kandidatfiler: " + JSON.stringify(savedRole.missing_output_files || [])
                + "\nNekade ändringsförsök via rollverktyget: " + String(savedRole.denied_api_writes || 0)
                + "\nFrysta underlag: " + JSON.stringify(savedRole.sources || [])
                + "\nFrysta förkrav: " + JSON.stringify(savedRole.dependencies || [])
                + "\nFörkravslistan avkortad: " + String(savedRole.dependencies_truncated === true)
                + "\nSandboxprov: " + JSON.stringify(savedRole.preflight || null)
                + "\nHistoriskt rollkvitto ger inget godkännande att tillämpa förslagen."
        }
        if (detail.handoff) {
            var handoff=detail.handoff, acceptedHandoff=handoff.accepted || ({}), handoffContext=handoff.context || ({})
            root.jobDetail += "\n\nVersionsbunden överlämning: " + String((handoff.contract || {}).kind)
                + "\nAktuell uppgift: " + String(acceptedHandoff.task || handoffContext.task || "")
                + "\nUtgående revision: " + String(acceptedHandoff.revision_sha256 || "ej accepterad")
                + "\nSlutvillkor: " + String((handoff.contract || {}).done_when)
                + "\nExakt obligatorisk kontroll: " + String(handoff.required_check) + " · " + String(handoff.check_status)
                + "\nKällunderlag och stabila positioner: " + JSON.stringify(acceptedHandoff.sources || handoffContext.sources || [])
                + "\nBearbetad anteckning: " + String(acceptedHandoff.note || "ej accepterad")
                + "\nSenaste beslut: " + String(acceptedHandoff.decision || "ej accepterat")
                + "\nNästa föreslagna åtgärd: " + String(acceptedHandoff.next_action || (handoff.contract || {}).next_action)
                + "\nKvarvarande arbete: " + JSON.stringify(acceptedHandoff.remaining_work || (handoff.contract || {}).remaining_work || [])
                + "\nExakta inrevisioner: " + JSON.stringify(acceptedHandoff.inputs || handoffContext.inputs || [])
                + "\nUtkastsändringar vid granskning: " + JSON.stringify(acceptedHandoff.draft_changes || [])
                + "\nÖverlämningskontext UTF-8 byte: " + String(acceptedHandoff.context_utf8_bytes || 0)
                + " · försök till accepterat utfall: " + String(acceptedHandoff.attempts_until_acceptance || 0)
                + "\nFörberett körkontextpaket byte: " + String(acceptedHandoff.runtime_context_utf8_bytes === null || acceptedHandoff.runtime_context_utf8_bytes === undefined ? "okänt" : acceptedHandoff.runtime_context_utf8_bytes)
                + " · förberedd native begäran byte: " + String(acceptedHandoff.native_request_utf8_bytes === null || acceptedHandoff.native_request_utf8_bytes === undefined ? "okänt" : acceptedHandoff.native_request_utf8_bytes)
                + " · köförsök i körningen fram till accepterat steg: " + String(acceptedHandoff.run_dispatches_until_acceptance || 0)
                + "\nHistorisk käll- och kontraktskontroll verifierar inte innehållets sanning eller en ny handling."
            if (acceptedHandoff.reflection) {
                var reflection=acceptedHandoff.reflection, reflectionContract=reflection.contract || ({})
                root.jobDetail += "\n\nValbar källbunden reflektion — mönster och hypoteser, inte fastställd personlighet."
                    + "\nEgna observationer med stöd: " + JSON.stringify(reflectionContract.observations || [])
                    + "\nTolkningar: " + JSON.stringify(reflection.interpretations || [])
                    + "\nFem frågor: " + JSON.stringify(reflection.questions || [])
                    + "\n30-dagarsförslag: " + JSON.stringify(reflection.thirty_day_plan || [])
                    + "\nStart: " + new Date(Number(reflectionContract.started_at)*1000).toISOString()
                    + " · jämför senast: " + new Date(Number(reflectionContract.compare_at)*1000).toISOString()
                    + "\nAnvändarens rättelser: " + JSON.stringify(reflection.user_corrections || [])
                    + "\nTidigare revision för jämförelse: " + JSON.stringify(reflectionContract.previous_revision || null)
                    + "\nStoppa, överlämna, behålla och bara-jag är förslag; ingen handling eller bakgrundskörning är godkänd."
            }
        }
        if (detail.job_receipt) root.jobDetail += "\n\nArtefaktkvitto: "+JSON.stringify(detail.job_receipt.artifacts,null,2)
        root.refreshDependencies(detail.dependencies)
        root.refreshHistory(detail.history)
    }


    function modelLaunchNote(value) {
        if (!value) return ''
        var text='\n\nModellstart: '+String(value.current_state || 'UNKNOWN')
        ;(value.attempts || []).forEach(function(attempt) {
            var launch=attempt.launch
            text+='\nFörsök '+String(attempt.attempt)+': '+String(attempt.state)
            if (!launch) return
            var requested=launch.requested || ({}),configured=launch.configured || ({}),origin=launch.selection_origin || ({})
            text+='\nBegärt: '+String(requested.provider)+' · modell '+String(requested.model || 'okänd')+' · ansträngning '+String(requested.reasoning || 'okänd')
            text+='\nStartad lokal motor: '+String(configured.provider)+' · valt modellnamn '+String(configured.model || 'okänt')+' · '+String(origin.model)
            text+=' · ansträngning '+String(configured.reasoning || 'okänd')+' · '+String(origin.reasoning)
            text+='\nTjänstrapporterad modell: '+String(launch.service_model || 'okänd')+' · '+String(launch.service_model_state)
            text+='\nLokal processstart: '+String(launch.process_started_at)+' · tjänstens faktiska modellrevision är inte oberoende verifierad.'
        })
        if (value.truncated) text+='\nÄldre modellstarter finns i den sidvisa jobbhistoriken.'
        return text
    }
    function outcomeNote(value) {
        if (!value) return ""
        var delivery=value.delivery || ({})
        var remaining=String(value.remaining_goal || "(deklarerat tomt)")
        var text="Kravprov: "+String(value.check_state)+" · körning: "+String(value.execution_state)
            +" · observerbar leverans: "+String(delivery.state)
            +"\nAnvändarmål: "+String(value.goal_assessment)+" · oberoende verifierat: nej"
            +"\nKvarvarande mål: "+remaining.slice(0,800)+(remaining.length>800 ? " … fulltext finns i den sparade uppgiften eller senaste granskningen." : "")
            +"\nNästa verkliga beslut: aktuell chatbeslutsväg. Texten ja i underlaget är inget beslut."
        if (value.declared_review) text+="\nDeklarerad granskning: "+String(value.declared_review.outcome)+" · personidentitet ej styrkt"
        var candidates=value.improvement_candidates || []
        if (candidates.length) text+="\nFörbättringskandidater:"+candidates.slice(0,3).map(function(item) { return "\n• "+String(item.description || "").slice(0,240) }).join("")
        if (candidates.length>3 || value.candidates_truncated) text+="\nFler kandidater finns i den sparade arbetsrapporten."
        if ((value.projection || {}).truncated) text+="\nTextförhandsvisning. Öppna hela målet, senaste granskningen eller historiken nedan. Föregående/Nästa läser samma sparade revision."
        return text
    }
    function contributionNote(value) {
        if (!value) return ""
        return "\n\nFaktiska verktygsbidrag · "+String(value.role)+" / "+String(value.stage)
            +"\n"+JSON.stringify(value.native_call_counts || [])
            +"\n"+JSON.stringify(value.native_calls || [])
            +(value.calls_truncated ? "\nFler verkliga anrop finns i händelsehistoriken." : "")
            +"\nDeklarerade verktygsnamn är inte utförda effekter; extern effekt är inte styrkt."
    }
    function openOutcomeReview() {
        var value=(root.status.work_report || {}).outcome || ({})
        root.reviewRevision=String(value.assessment_revision || "")
        var cuts=(value.projection || {}).truncations || []
        var preview=cuts.some(function(row) {return JSON.stringify(row.path)==='["remaining_goal"]'})
        outcomeRemaining.text=preview ? "" : String(value.remaining_goal === undefined ? root.run.request || "" : value.remaining_goal)
        if (preview) root.localError="Kvarvarande mål visas som förhandsvisning. Läs hela den sparade uppgiften och ange en uttrycklig fullständig ersättning innan du sparar granskningen."
        root.showOutcomeReview=true
    }
    function readOutcomeRecord(kind, identity, offset, revision) {
        if (!root.surfaceHost || !root.surfaceHost.flowTuiOutcomeRecord) return
        var request={run_id:String(root.run.id),record:kind,record_id:String(identity || ""),offset:Number(offset || 0)}
        if (revision) request.record_revision=revision
        var answer=root.parse(root.surfaceHost.flowTuiOutcomeRecord(JSON.stringify(request)))
        if (answer.schema!=="gg.flow-outcome-record-chunk.v1") {
            root.localError=String(answer.error || "Det sparade underlaget kunde inte läsas i samma revision.")
            return
        }
        root.showFullRecord=true;root.fullRecordKind=kind;root.fullRecordId=String(identity || "")
        root.fullRecordRevision=String(answer.record_revision);root.fullRecordOffset=Number(answer.offset)
        root.fullRecordNext=answer.next_cursor;root.fullRecordText=String(answer.text)
        root.fullRecordRows=[];root.fullIndexNext=""
        if ((kind==="review-index" || kind==="revision-index") && answer.eof) {
            var index=root.parse(answer.text);root.fullRecordRows=index.records || []
            root.fullIndexNext=String(index.next_record_cursor || "")
        }
    }
    function openFullRecord(kind,identity) {
        root.fullRecordPrevious=[];root.readOutcomeRecord(kind,identity,0,"")
    }
    function nextFullRecordPart() {
        if (root.fullRecordNext===null || root.fullRecordNext===undefined) return
        var previous=root.fullRecordPrevious.slice();previous.push(root.fullRecordOffset);root.fullRecordPrevious=previous
        root.readOutcomeRecord(root.fullRecordKind,root.fullRecordId,root.fullRecordNext,root.fullRecordRevision)
    }
    function previousFullRecordPart() {
        if (!root.fullRecordPrevious.length) return
        var previous=root.fullRecordPrevious.slice(),offset=previous.pop();root.fullRecordPrevious=previous
        root.readOutcomeRecord(root.fullRecordKind,root.fullRecordId,offset,root.fullRecordRevision)
    }
    function saveOutcomeReview() {
        if (!root.surfaceHost || !root.surfaceHost.flowTuiRecordOutcome || !root.reviewRevision) return
        var request={run_id:String(root.run.id),expected_revision:root.reviewRevision,outcome:root.reviewOutcome,
            goal_assessment:root.reviewGoal,remaining_goal:outcomeRemaining.text,requirement_id:outcomeRequirement.text,
            interaction_error:outcomeInteraction.text,note:outcomeNoteEditor.text,evidence_jobs:root.selectedJob ? [root.selectedJob] : []}
        var value=root.parse(root.surfaceHost.flowTuiRecordOutcome(JSON.stringify(request)))
        root.applyRaw(JSON.stringify(value))
        if (!value.error) root.showOutcomeReview=false
    }
    function reviseCurrentPlan() {
        if (!root.surfaceHost || !root.surfaceHost.flowTuiRevisePlan || !root.planBaseRevision || root.planBaseRun!==String(root.run.id)) return
        var plan=root.parse(planEditor.text)
        root.applyRaw(root.surfaceHost.flowTuiRevisePlan(JSON.stringify({run_id:root.planBaseRun,expected_revision:root.planBaseRevision,plan:plan})))
    }
    function openPriorVersion() {
        var origin=((root.status.work_report || {}).outcome || {}).revision_origin
        if (origin && root.surfaceHost && root.surfaceHost.flowTuiSelectRun) root.applyRaw(root.surfaceHost.flowTuiSelectRun(origin.source_run))
    }
    function workReportNote(value) {
        if (!value) return ''
        var metadata=value.metadata || ({})
        var text='\n\nArbetsrapport: '+String(value.goal)+'\nÄgare: '+String(metadata.task_owner || 'okänd')
            +' · arbetsversion: '+String(metadata.work_version || 'okänd')
            +'\nDeklarerade verktyg: '+(metadata.allowed_tools || []).join(', ')+' · aktuellt tillstånd måste återkontrolleras.'
            +'\nSlutvillkor: '+String(metadata.end_condition || 'okänt')
            +'\nFärdiga jobb: '+String(value.completed)+' · verifierade förkrav: '+String(value.verified_prerequisites)
            +' · endast förkravens datakontrakt, inte bevis på uppnått användarmål.'
            +'\nGodkännande: '+String(value.approval)+' · väntande: '+String(value.pending)+' · utanför tidsbudget: '+String(value.outside_time_budget)
            +'\nKvarvarande användarmål: '+String(value.remaining_goal)+' · målbedömning: '+String(value.goal_assessment)
        text+='\nBeslut: '+(metadata.decisions || []).join(' · ')+'\nÖppna kommentarer: '+(metadata.open_comments || []).join(' · ')
        if (value.last_completed_step) text+='\nSenaste färdiga steg: '+String(value.last_completed_step.key)
        if (value.last_verified_step) text+='\nSenaste förkravskvitto: '+String(value.last_verified_step.key)
        text+='\nBelägg öppnas via samma befintliga jobblista, detalj och historik.'
        if ((value.projection || {}).truncated) text+='\nTexten är en förhandsvisning. Öppna hela målet, granskningen eller historiken med läsknapparna ovan; alla delar binds till samma sparade revision.'
        return text
    }

    function usageNote(value) {
        if (!value || value.schema !== 'gg.flow-job-usage.v1') return ''
        var text = '\n\nFörbrukningskvitton: ' + String(value.recorded_attempts)
            + ' · utan rapport: ' + String(value.unreported_attempts) + ' · kostnad: okänd'
        var labels = {input_tokens:'in', cached_input_tokens:'cache (ingår i in)',
            output_tokens:'ut', reasoning_output_tokens:'resonemang (ingår i ut)', total_tokens:'totalt'}
        ;(value.recent || []).forEach(function(receipt) {
            var report = receipt.usage || ({})
            var counters = report.counters || ({})
            text += '\nFörsök ' + String(receipt.attempt) + ' · format ' + String(receipt.format_validation)
                + ' · granskning ' + String(receipt.review_outcome) + ' · användning ' + String(report.state)
            Object.keys(labels).forEach(function(name) {
                text += '\n' + labels[name] + ': ' + (counters[name] === undefined ? 'okänt' : String(counters[name]))
            })
            text += '\nTotalens källa: ' + String(report.total_source || 'UNKNOWN')
            if ((report.issues || []).length) text += '\nMotsägelser/okänt: ' + report.issues.join(', ')
        })
        if (value.history_truncated) text += '\nÄldre kvitton finns i den sidvisa jobbhistoriken.'
        return text
    }

    function refreshHistory(initial) {
        var page = initial || ({})
        if (root.selectedJob && root.surfaceHost && root.surfaceHost.flowTuiEvents)
            page = root.parse(root.surfaceHost.flowTuiEvents(root.selectedJob, root.historyCursor, 12))
        root.historyError = page.error ? String(page.message || page.error) : ""
        root.historyNext = page.next_cursor === undefined || page.next_cursor === null ? "" : String(page.next_cursor)
        var lines = (page.events || []).map(function(event) {
            var line = String(event.cursor) + " · försök " + String(event.attempt) + " · "
                + String(event.kind) + " · " + String(event.state) + (event.reason ? " · " + String(event.reason) : "")
            if (event.attempt_usage) line += root.usageNote({schema:'gg.flow-job-usage.v1',recorded_attempts:1,unreported_attempts:0,recent:[Object.assign({attempt:event.attempt},event.attempt_usage)]})
            if (event.model_launch) line += root.modelLaunchNote({current_state:'PROCESS_START_OBSERVED',attempts:[{attempt:event.attempt,state:'PROCESS_START_OBSERVED',launch:event.model_launch}]})
            if (event.native_tool) line += "\nVerkligt hostverktyg: "+JSON.stringify(event.native_tool)
            var outcome = event.attempt_outcome
            if (outcome && outcome.schema === "gg.flow-attempt-outcome.v1") {
                line += "\nUnderkänd granskning: " + String(outcome.summary || "")
                line += (outcome.findings || []).map(function(value) { return "\n• " + String(value) }).join("")
                var suggestion = outcome.recommendation
                if (suggestion && suggestion.effect === "INFORMATION_ONLY") {
                    line += "\nRekommendation (ingen åtgärd): " + String(suggestion.reason || "")
                    line += (suggestion.conditions || []).map(function(value) { return "\nVillkor: " + String(value) }).join("")
                    line += "\nStoppunkt: " + String(suggestion.stop_when || "")
                }
                if (outcome.truncated) line += "\nGranskningsunderlaget är avkortat."
                if (outcome.redacted) line += "\nKänsliga mönster har maskerats."
            }
            if (event.control_receipt) line += "\n" + root.controlNote(event.control_receipt)
            return line
        })
        root.historyText = (page.history_complete_from_start === false ? "Äldre händelser saknas.\n" : "") + lines.join("\n")
    }
    function historyPage(forward) {
        if (forward) {
            if (!root.historyNext) return
            root.historyPrevious = root.historyPrevious.concat([root.historyCursor])
            root.historyCursor = root.historyNext
        } else {
            if (!root.historyPrevious.length) return
            var previous = root.historyPrevious.slice()
            root.historyCursor = previous.pop(); root.historyPrevious = previous
        }
        root.refreshHistory()
    }
    function refreshDependencies(initial) {
        var page = initial || ({})
        if (root.selectedJob && root.surfaceHost && root.surfaceHost.flowTuiDependencies)
            page = root.parse(root.surfaceHost.flowTuiDependencies(root.selectedJob, root.dependencyCursor, 12, root.blockingDependencies))
        var nested = page.dependencies || page
        root.dependencyRows = nested.jobs || []
        root.dependencyNext = nested.next_cursor === undefined || nested.next_cursor === null ? "" : String(nested.next_cursor)
    }
    function dependencyPage(forward) {
        if (forward) {
            if (!root.dependencyNext) return
            root.dependencyHistory = root.dependencyHistory.concat([root.dependencyCursor])
            root.dependencyCursor = root.dependencyNext
        } else {
            if (!root.dependencyHistory.length) return
            var history = root.dependencyHistory.slice()
            root.dependencyCursor = history.pop()
            root.dependencyHistory = history
        }
        root.refreshDependencies()
    }
    function openPrerequisite(jobId) {
        if (!jobId || String(jobId) === root.selectedJob) return
        root.detailHistory = root.detailHistory.concat([root.selectedJob])
        root.loadDetail(jobId)
    }
    function previousDetail() {
        if (!root.detailHistory.length) return
        var history = root.detailHistory.slice()
        var jobId = history.pop()
        root.detailHistory = history
        root.loadDetail(jobId)
    }
    function previewFork() {
        root.forkPreview = ({})
        if (!root.surfaceHost || !root.surfaceHost.flowTuiForkCheckpoint) return
        var value = root.parse(root.surfaceHost.flowTuiForkCheckpoint())
        if (value.checkpoint && value.source_run === String(root.run.id || "")) {
            root.localError = ""
            root.forkPreview = value
        } else root.localError = String(value.error || "Källkörningen kan inte förgrenas nu.")
    }
    function createFork() {
        var preview = root.forkPreview
        root.forkPreview = ({})
        if (!preview.checkpoint || preview.source_run !== String(root.run.id || "")
                || !root.surfaceHost || !root.surfaceHost.flowTuiForkRun) return
        root.localError = ""
        root.applyRaw(root.surfaceHost.flowTuiForkRun(preview.source_run, preview.checkpoint))
    }
    function originNote(origin) {
        if (origin && origin.kind === "SOURCE_RETAINED")
            return "Sparat källresultat · tidigare försök " + String(origin.evidence_attempt || 0)
                + " · ingen ny körning · indataversioner ej verifierade"
        return "Resultat från denna körning"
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
    Component.onCompleted: { root.syncTranscript(root.transcript); root.refresh() }
    onStatusJsonChanged: root.syncTranscript(root.parse(root.statusJson).transcript || [])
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
                + " · budgetförsök " + String(root.run.calls || 0) + " / " + String((root.run.config || {}).max_calls || 0)
            color: RuntimeTheme.GGTheme.dim; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        Flow {
            Layout.fillWidth: true; spacing: 5
            FlowButton { objectName: "flowStart"; text: "Starta"; enabled: root.hasRun && !root.busy && !root.draining && !root.status.budget_expired; onClicked: root.command("flowTuiStart") }
            FlowButton { objectName: "flowPause"; text: "Pausa / låt aktiva bli klara"; enabled: root.busy; onClicked: root.command("flowTuiPause") }
            FlowButton { objectName: "flowResume"; text: "Fortsätt"; enabled: root.runState === "PAUSED" && !root.status.budget_expired; onClicked: root.command("flowTuiResume") }
            FlowButton { objectName: "flowStop"; text: "Avbryt"; enabled: root.busy || root.draining || root.runState === "PAUSED"; onClicked: root.command("flowTuiStop") }
            FlowButton { text: "Uppgifter"; checkable: true; checked: root.showJobs; onClicked: root.showJobs = !root.showJobs }
            FlowButton { objectName: "flowForkPreview"; text: "Förgrena sparat läge"; enabled: root.hasRun && !root.busy && !root.draining; onClicked: root.previewFork() }
            FlowButton { text: "Ny körning"; enabled: !root.busy && !root.draining; onClicked: root.command("flowTuiReset") }
        }
        GGText {
            colorKey: "ui.FlowTuiHole.3"; Layout.fillWidth: true; visible: text.length > 0
            text: root.localError || String(root.status.error || root.executionNote())
            color: root.localError || root.status.error ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.dim
            font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        GGText {
            objectName: "flowControlReceipt"; Layout.fillWidth: true; visible: text.length > 0
            text: root.controlNote(root.status.control_receipt); textFormat: Text.PlainText
            color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        GGText {
            objectName: "flowMeasurementsSummary"; Layout.fillWidth: true; visible: text.length>0
            text: root.measurementSummary(root.status.measurements); textFormat: Text.PlainText
            color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10; wrapMode: Text.WordWrap
        }
        GGText {
            objectName: "flowOutcomeSummary"; Layout.fillWidth: true; visible: root.hasRun
            text: root.outcomeNote((root.status.work_report || {}).outcome); textFormat: Text.PlainText
            color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        Flow {
            visible: root.hasRun; Layout.fillWidth: true; spacing: 5
            FlowButton { objectName: "flowReviewOutcome"; text: "Deklarera granskning"; onClicked: root.openOutcomeReview() }
            FlowButton { objectName: "flowOpenPriorVersion"; text: "Öppna tidigare version"; visible: Boolean((((root.status.work_report || {}).outcome || {}).revision_origin)); onClicked: root.openPriorVersion() }
            FlowButton { objectName: "flowOpenFullGoal"; text: "Öppna hela målet"; onClicked: root.openFullRecord("task","") }
            FlowButton { objectName: "flowOpenFullReview"; text: "Senaste granskningen"; visible: Boolean((((root.status.work_report || {}).outcome || {}).declared_review)); onClicked: root.openFullRecord("review",String((((root.status.work_report || {}).outcome || {}).declared_review || {}).id || "")) }
            FlowButton { text: "Granskningshistorik"; onClicked: root.openFullRecord("review-index","") }
            FlowButton { text: "Planversioner"; onClicked: root.openFullRecord("revision-index","") }
            FlowButton { objectName: "flowOpenFullJob"; text: "Valt jobb i fulltext"; visible: root.selectedJob!==""; onClicked: root.openFullRecord("job",root.selectedJob) }
        }
        ColumnLayout {
            visible: root.showFullRecord; Layout.fillWidth: true
            GGText { text: "Fullständigt sparat underlag, läsdel för läsdel · "+(root.fullRecordNext===null ? "sista delen" : "fler delar finns"); textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.dim; Layout.fillWidth: true }
            TextArea { objectName: "flowFullRecordText"; text: root.fullRecordText; readOnly: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; Layout.fillWidth: true; Layout.preferredHeight: 140; color: RuntimeTheme.GGTheme.text }
            Flow {
                Layout.fillWidth: true; spacing: 5
                FlowButton { objectName: "flowFullRecordPrevious"; text: "Föregående textdel"; enabled: root.fullRecordPrevious.length>0; onClicked: root.previousFullRecordPart() }
                FlowButton { objectName: "flowFullRecordNext"; text: "Nästa textdel"; enabled: root.fullRecordNext!==null && root.fullRecordNext!==undefined; onClicked: root.nextFullRecordPart() }
                FlowButton { text: "Nästa historiksida"; visible: root.fullIndexNext!==""; onClicked: root.openFullRecord(root.fullRecordKind,root.fullIndexNext) }
                FlowButton { text: "Stäng läsning"; onClicked: root.showFullRecord=false }
                Repeater {
                    model: root.fullRecordRows
                    delegate: FlowButton {
                        required property var modelData
                        required property int index
                        text: (root.fullRecordKind==="review-index" ? "Granskning " : "Planversion ")+String(index+1)
                        onClicked: root.openFullRecord(root.fullRecordKind==="review-index" ? "review" : "revision",String(modelData.record_id))
                    }
                }
            }
        }
        ColumnLayout {
            visible: root.showOutcomeReview; Layout.fillWidth: true
            GGText { text: "Detta sparar en deklarerad granskning. Uppgifterna verifierar inte personidentitet, mål eller behörighet."; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.dim; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                FlowChoice { objectName: "flowOutcomeChoice"; Layout.fillWidth: true; model: ["UNASSESSED","EMPTY_INPUT","LOOP","PARTIAL","WRONG_DELIVERY","DRAFT","DELIVERY_READY","FAILED"]; onActivated: function(index) { root.reviewOutcome=model[index] } }
                FlowChoice { objectName: "flowGoalChoice"; Layout.fillWidth: true; model: ["UNKNOWN","DECLARED_MET","DECLARED_NOT_MET"]; onActivated: function(index) { root.reviewGoal=model[index] } }
            }
            TextArea { id: outcomeRemaining; objectName: "flowRemainingGoal"; Layout.fillWidth: true; Layout.preferredHeight: 55; textFormat: TextEdit.PlainText; placeholderText: "Kvarvarande användarmål"; color: RuntimeTheme.GGTheme.text; wrapMode: TextEdit.Wrap }
            RowLayout {
                Layout.fillWidth: true
                TextField { id: outcomeRequirement; objectName: "flowOutcomeRequirement"; Layout.fillWidth: true; placeholderText: "Krav-id (valfritt)"; color: RuntimeTheme.GGTheme.text }
                TextField { id: outcomeInteraction; objectName: "flowInteractionError"; Layout.fillWidth: true; placeholderText: "Konkret interaktionsfel (valfritt)"; color: RuntimeTheme.GGTheme.text }
            }
            TextArea { id: outcomeNoteEditor; objectName: "flowOutcomeNote"; Layout.fillWidth: true; Layout.preferredHeight: 45; textFormat: TextEdit.PlainText; placeholderText: "Granskningsanteckning"; color: RuntimeTheme.GGTheme.text; wrapMode: TextEdit.Wrap }
            FlowButton { objectName: "flowSaveOutcome"; text: "Spara deklarerade uppgifter"; onClicked: root.saveOutcomeReview() }
        }
        Flow {
            visible: Boolean(root.forkPreview.checkpoint); Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.preferredWidth: 0; spacing: 5
            FlowButton { objectName: "flowForkConfirm"; text: "Skapa förgrening"; onClicked: root.createFork() }
            FlowButton { text: "Avstå"; onClicked: root.forkPreview = ({}) }
            GGText { text: "Ny körning med sparad arbetarplan. Källresultat behålls som underlag; ny granskning och eget godkännande krävs."; textFormat: Text.PlainText; width: Math.max(100, root.width - 24); wrapMode: Text.WordWrap; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 }
        }
        GGText {
            objectName: "flowForkOrigin"; Layout.fillWidth: true; visible: Boolean(root.run.fork)
            text: "Förgrening från sparad arbetarplan · " + String((root.run.fork || {}).result_policy || "")
                + " · ny granskning krävs · indataversioner ej verifierade"
            textFormat: Text.PlainText; wrapMode: Text.WordWrap; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11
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
                        GgField { id: roleModel; objectName: "flowModel_" + modelData; Accessible.name: root.roleLabels[index] + " · Codex-modell"; placeholderText: "ärv inställning"; Layout.fillWidth: true }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    Column { GGText { colorKey: "ui.FlowTuiHole.6"; text: "Tak samtidiga"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: concurrency; objectName: "flowMaxInflight"; width: 105; text: "4"; validator: IntValidator { bottom: 1 } } }
                    Column { GGText { colorKey: "ui.FlowTuiHole.7"; text: "Budgetförsök"; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 11 } GgField { id: calls; objectName: "flowMaxCalls"; width: 105; text: "1000"; validator: IntValidator { bottom: 1 } } }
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
                FlowButton { objectName: "flowRevisePlan"; text: "Ompröva mål och plan"; enabled: root.hasRun && !root.busy && !root.draining; onClicked: root.reviseCurrentPlan() }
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
                        model: transcriptModel
                        delegate: ChatNode {
                            objectName: "flowTranscriptNode"
                            required property string author
                            required property string node_type
                            required property string body
                            required property string provenance
                            authorLabel: author
                            nodeKind: node_type
                            bodyText: body
                            provenanceClass: provenance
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
                    activeFocusOnTab: true
                    Keys.onReturnPressed: if (currentItem) root.loadDetail(currentItem.modelData.id || currentItem.modelData.job_id)
                    Keys.onEnterPressed: if (currentItem) root.loadDetail(currentItem.modelData.id || currentItem.modelData.job_id)
                    Keys.onSpacePressed: if (currentItem) root.loadDetail(currentItem.modelData.id || currentItem.modelData.job_id)
                    ScrollBar.vertical: GgScrollBar {}
                    delegate: Rectangle {
                        required property var modelData
                        Accessible.role: Accessible.ListItem
                        Accessible.name: String(modelData.title || modelData.key || modelData.role || "Uppgift") + " · " + root.stateLabel(modelData.state || modelData.status)
                        required property int index
                        objectName: "flowJobDelegate"; width: jobList.width; height: 48
                        color: String(modelData.id || modelData.job_id || "") === root.selectedJob ? RuntimeTheme.GGTheme.selected : RuntimeTheme.GGTheme.canvas
                        border.color: jobList.activeFocus && ListView.isCurrentItem ? RuntimeTheme.GGTheme.muted : RuntimeTheme.GGTheme.edge
                        Column {
                            anchors.fill: parent; anchors.margins: 5
                            GGText { colorKey: "ui.FlowTuiHole.15"; width: parent.width; text: String(modelData.title || modelData.key || modelData.prompt || modelData.role || "Uppgift"); color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; elide: Text.ElideRight }
                            GGText { colorKey: "ui.FlowTuiHole.16"; text: root.stateLabel(modelData.state || modelData.status) + " · " + String(modelData.role || "worker"); color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10 }
                        }
                        MouseArea { anchors.fill: parent; onClicked: { jobList.currentIndex = parent.ListView.isCurrentItem ? jobList.currentIndex : index; jobList.forceActiveFocus(Qt.MouseFocusReason); root.loadDetail(modelData.id || modelData.job_id) } }
                    }
                }
                RowLayout {
                    visible: root.selectedJob.length > 0; Layout.fillWidth: true
                    FlowButton { objectName: "flowDependencyBack"; text: "Bakåt"; enabled: root.detailHistory.length > 0; onClicked: root.previousDetail() }
                    FlowButton { objectName: "flowOpenBlocker"; text: "Förkrav"; enabled: !!(root.dependencyStatus.blocker || {}).job_id; onClicked: root.openPrerequisite((root.dependencyStatus.blocker || {}).job_id) }
                    FlowButton { objectName: "flowDependencyFilter"; text: root.blockingDependencies ? "Blockerar" : "Alla"; onClicked: { root.blockingDependencies = !root.blockingDependencies; root.dependencyCursor = "0"; root.dependencyHistory = []; root.refreshDependencies() } }
                }
                RowLayout {
                    visible: root.selectedJob.length > 0 && Number(root.dependencyStatus.total || 0) > 0; Layout.fillWidth: true
                    GGText { colorKey: "ui.FlowTuiHole.dependencies"; Layout.fillWidth: true; text: String(root.dependencyStatus.unsatisfied || 0) + " blockerar av " + String(root.dependencyStatus.total || 0) + (root.dependencyNext ? " · fler förkrav" : ""); color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10 }
                    FlowButton { text: "‹"; enabled: root.dependencyHistory.length > 0; onClicked: root.dependencyPage(false) }
                    FlowButton { objectName: "flowDependencyNext"; text: "›"; enabled: root.dependencyNext.length > 0; onClicked: root.dependencyPage(true) }
                }
                ListView {
                    id: dependencyList; objectName: "flowDependencyList"; visible: root.dependencyRows.length > 0
                    Layout.fillWidth: true; Layout.preferredHeight: Math.min(90, root.dependencyRows.length * 30)
                    clip: true; reuseItems: true; model: root.dependencyRows
                    activeFocusOnTab: true
                    Keys.onReturnPressed: if (currentItem) root.openPrerequisite(currentItem.modelData.id)
                    Keys.onEnterPressed: if (currentItem) root.openPrerequisite(currentItem.modelData.id)
                    Keys.onSpacePressed: if (currentItem) root.openPrerequisite(currentItem.modelData.id)
                    ScrollBar.vertical: GgScrollBar {}
                    delegate: Item {
                        required property var modelData
                        required property int index
                        Accessible.role: Accessible.ListItem
                        Accessible.name: String(modelData.key || "Förkrav") + " · " + String((modelData.requirement || {}).description || "")
                        width: ListView.view.width; height: 30
                        Rectangle { anchors.fill: parent; color: "transparent"; border.width: dependencyList.activeFocus && parent.ListView.isCurrentItem ? 1 : 0; border.color: RuntimeTheme.GGTheme.muted }
                        GGText { objectName: "flowDependencyLabel"; colorKey: "ui.FlowTuiHole.requirement"; anchors.fill: parent; textFormat: Text.PlainText; text: String(modelData.key || "") + " · " + String((modelData.requirement || {}).description || "") + " · " + String((modelData.verification || {}).reason || "Verifierat"); color: RuntimeTheme.GGTheme.text; font.pixelSize: 10; elide: Text.ElideRight }
                        MouseArea { anchors.fill: parent; onClicked: { dependencyList.currentIndex = index; dependencyList.forceActiveFocus(Qt.MouseFocusReason); root.openPrerequisite(modelData.id) } }
                    }
                }
                RowLayout {
                    visible: root.selectedJob.length > 0; Layout.fillWidth: true
                    GGText { objectName: "flowRecoverySummary"; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText; text: root.recoveryExplanation || ("Historik · försök " + root.recoveryAttempt) + (root.historyError ? " · " + root.historyError : ""); color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10 }
                    FlowButton { objectName: "flowHistoryPrevious"; text: "‹"; enabled: root.historyPrevious.length > 0; onClicked: root.historyPage(false) }
                    FlowButton { objectName: "flowHistoryNext"; text: "›"; enabled: root.historyNext.length > 0; onClicked: root.historyPage(true) }
                }
                ScrollView {
                    Layout.fillWidth: true; Layout.preferredHeight: 100; clip: true
                    TextArea {
                        objectName: "flowJobDetail"; textFormat: TextEdit.PlainText; text: root.jobDetail + (root.recoveryExplanation ? "\n\n" + root.recoveryExplanation : "") + (root.historyText ? "\n\n" + root.historyText : ""); readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap
                        color: RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 11
                        background: Rectangle { color: RuntimeTheme.GGTheme.canvas; border.color: RuntimeTheme.GGTheme.edge }
                    }
                }
                RowLayout {
                    visible: !!((root.handoffDetail.accepted || {}).reflection); Layout.fillWidth: true
                    FlowChoice {
                        id: reflectionId; objectName: "flowReflectionInterpretation"
                        model: (((root.handoffDetail.accepted || {}).reflection || {}).interpretations || []).map(function(row) {return row.id})
                        Accessible.name: "Tolkning att rätta"
                    }
                    GgField { id: reflectionCorrection; objectName: "flowReflectionCorrection"; Layout.fillWidth: true; placeholderText: "Din rättelse av tolkningen"; maximumLength: 1000 }
                    FlowButton { objectName: "flowReflectionPrepare"; text: "Förbered rättad plan"; enabled: !root.busy && !root.draining && reflectionCorrection.text.trim().length>2; onClicked: root.prepareReflectionCorrection(reflectionId.currentText,reflectionCorrection.text) }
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
