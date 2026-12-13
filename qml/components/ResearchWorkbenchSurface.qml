
import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "researchWorkbench"
    property var surfaceHost: null
    property var deskData: ({})
    property string section: "Källkö"
    property string batchId: ""
    property string taskFilter: ""
    property string ticket: ""
    property string pendingOperation: ""
    property string titleDraft: ""
    property string linksDraft: ""
    property string notice: "Källor granskas av AI:n i det godkända arbetet. Kön startar inga hämtningar på egen hand."
    property var opened: ({})
    property int firstLine: 1
    property var historySource: ({})
    property var deliveryData: ({})
    property var sourceInspection: ({})
    property var sourceCardsData: ({})
    property var sourceCardData: ({})
    property string sourceQueryDraft: ""
    property string sourceQuery: ""
    property string pendingSourceQuery: ""
    property bool pendingCardRefresh: false
    readonly property int sourceCardPageSize: 32
    readonly property int citationPageSize: 16
    property string inspectedPart: ""
    property int partEvidenceOffset: 0
    readonly property int evidencePageSize: 4
    property string branchDraft: ""
    property bool branchRequired: true
    property string omissionDraft: ""
    readonly property var contentParts: ["TEXT", "ARTICLE", "COMMENTS", "LINKS", "IMAGE", "VIDEO", "AUDIO"]
    property string quoteDraft: ""
    property int quoteOffset: -1
    property string clipNote: ""
    property bool sourceSummaryDraftVisible:false
    property string sourceSummaryDraft:""
    property var sourceSummaryBinding:({})
    property string primaryLifecycleDraft:"UNKNOWN"
    property string primaryRelationshipDraft:"UNKNOWN"
    property int primaryLinkIndex:-1
    property var primaryLinkBinding:({})
    property string primaryReviewNote:""
    readonly property bool busy: ticket.length > 0
    readonly property var batches: deskData.batches || []
    readonly property var items: deskData.items || []
    readonly property var selectedBatch: batches.filter(function(b) { return b.id === root.batchId })[0] || ({})

    function bridge(op, payload) {
        if (!surfaceHost || !surfaceHost.researchCommand) return {status: "ERROR", reason: "Research ansluter"}
        try { return JSON.parse(surfaceHost.researchCommand(JSON.stringify({op: op, payload: payload}))) }
        catch (e) { return {status: "ERROR", reason: "Ogiltigt svar. Dina utkast finns kvar."} }
    }
    function request(operation, parameters) {
        if (busy) return false
        var response = bridge("workbench_submit", {operation: operation, arguments: parameters || {}})
        if (response.status !== "QUEUED" || !response.ticket) {
            notice = response.reason || response.status || "Kunde inte starta"
            return false
        }
        if(operation==="observation") {
            var value=parameters || {}
            if(quoteBinding.observation_id && (value.session!==quoteBinding.session || value.observation_id!==quoteBinding.observation_id
                || value.expected_version && value.expected_version!==quoteBinding.version))clearQuote()
            pendingObservation={session:value.session,observation_id:value.observation_id,version:value.expected_version || "",generation:++observationGeneration}
        }
        pendingOperation = operation
        ticket = response.ticket
        return true
    }


    property var claimHistory: ({})
    property string historyClaim: ""
    property string historyTask: ""
    property int historyGeneration: 0
    property int pendingHistoryGeneration: -1
    function closeClaimHistory() {historyGeneration++;historyClaim="";historyTask="";claimHistory=({})}
    function openClaimHistory(claim,source,offset) {
        if(!visible || section!=="Påståenden" || !claim || !claim.id)return false
        var old=historyClaim,oldTask=historyTask
        historyClaim=String(claim.id);historyTask=String(claim.task || "")
        if(!request("claim_history",{claim_id:historyClaim,task:historyTask,source:source || "",offset:offset || 0})) {
            historyClaim=old;historyTask=oldTask;return false
        }
        pendingHistoryGeneration=historyGeneration;return true
    }
    function recordHistory(args) {
        if(!visible || !historyClaim || args.claim_id!==historyClaim)return false
        if(!request("record_claim_event",args))return false
        pendingHistoryGeneration=historyGeneration;return true
    }
    function replayHistory(eventId,key) {
        if(!visible || !historyClaim)return false
        if(!request("replay_claim_event",{claim_id:historyClaim,event_id:eventId,replay_key:key,note:"Återöppnad för eftergranskning"}))return false
        pendingHistoryGeneration=historyGeneration;return true
    }

    property var evidenceReview: ({})
    property string evidenceReviewClaim: ""
    function reviewEvidence(claim) {
        if(!visible || !claim || !claim.id)return false
        var selected=evidenceReview.claim && evidenceReview.claim.id===claim.id?evidenceReview.selected_case:null
        if(!request("evidence_review",{claim_id:claim.id,task:claim.task || "",case_id:selected?selected.id:""}))return false
        evidenceReviewClaim=String(claim.id);return true
    }
    function closeEvidenceReview() { evidenceReviewClaim="";evidenceReview=({}) }
    function selectEvidenceCase(index) {
        var cases=evidenceReview.cases || []
        if(index<0 || index>=cases.length)return false
        evidenceReview=Object.assign({},evidenceReview,{selected_case:cases[index]});return true
    }


    property var quoteBinding: ({})
    property var pendingObservation: ({})
    property int observationGeneration: 0
    function quotePoints(value) {return String(value).match(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\s\S]/g) || []}
    function sourceIdentity(value) {return value && value.session && value.observation_id && value.version?
        JSON.stringify([value.session,value.observation_id,value.version]):""}
    function clearQuote() {quoteBinding=({});quoteDraft="";quoteOffset=-1}
    function setQuoteDraft(value) {
        quoteDraft=String(value);quoteOffset=-1
        quoteBinding=sourceIdentity(opened) && quoteDraft?{session:opened.session,observation_id:opened.observation_id,
            version:opened.version,quote:quoteDraft,offset:-1,context_before:"",context_after:""}:({})
    }
    function canCiteQuote() {return !!sourceIdentity(quoteBinding) && sourceIdentity(quoteBinding)===sourceIdentity(opened)
        && quoteBinding.quote===quoteDraft && quoteDraft.length>0 && quoteDraft.length<=2400}
    function citationArguments(claim,part,relation,note) {
        if(!canCiteQuote())return null
        var args={claim_id:claim,source_part:part,relation:relation,limitation:note,session:quoteBinding.session,
            observation_id:quoteBinding.observation_id,expected_version:quoteBinding.version,quote:quoteBinding.quote,
            context_before:quoteBinding.context_before || "",context_after:quoteBinding.context_after || ""}
        if(quoteBinding.offset>=0)args.offset=quoteBinding.offset
        return args
    }
    function restoreQuoteSelection() {
        if(!canCiteQuote() || opened.status!=="OBSERVATION_FRAGMENT")return
        var points=quotePoints(originalEditor.text),start=quoteBinding.offset-Number(opened.offset || 0),length=quotePoints(quoteBinding.quote).length
        if(start<0 || start+length>points.length || points.slice(start,start+length).join("")!==quoteBinding.quote)return
        originalEditor.select(points.slice(0,start).join("").length,points.slice(0,start+length).join("").length)
    }
    onOpenedChanged: {
        if(sourceIdentity(opened)!==sourceIdentity(sourceSummaryBinding)){sourceSummaryBinding=({});sourceSummaryDraftVisible=false}
        if(sourceIdentity(opened)!==sourceIdentity(primaryLinkBinding)){primaryLinkIndex=-1;primaryLinkBinding=({})}
        if(sourceIdentity(opened)!==sourceIdentity(quoteBinding))clearQuote()
        var identity=sourceIdentity(opened)
        Qt.callLater(function(){if(identity===sourceIdentity(opened))restoreQuoteSelection()})
    }
    onTaskFilterChanged: {closeClaimHistory();observationGeneration++;pendingObservation=({});opened=({});clearQuote()}

    function claimScope() { return taskFilter || batchId || "workspace" }
    function requestSourceCards(offset, query) {
        var search = query === undefined ? sourceQuery : query
        if (!request("source_cards", {query: search, offset: Math.max(0, offset || 0), limit: sourceCardPageSize})) return false
        pendingSourceQuery = search
        return true
    }
    function inspectCard(kind, id, offset) {
        if (!request("source_card", {kind: kind, record_id: id, offset: Math.max(0, offset || 0), limit: citationPageSize})) return false
        pendingCardRefresh = false
        section = "Original"
        sourceInspection = ({})
        inspectedPart = ""
        opened = ({})
        return true
    }
    function openCardReference(reference) {
        if (!reference || !reference.observation_id || !reference.version) return false
        if (!request("observation", {session: reference.session, observation_id: reference.observation_id,
                expected_version: reference.version, offset: Math.max(0, Number(reference.start_offset === undefined ? reference.offset || 0 : reference.start_offset)), length: 16000})) return false
        opened = ({})
        return true
    }
    function openCardMaterial() {
        var reference = sourceCardData.retrieval || {}
        return openCardReference({session: reference.session, observation_id: reference.observation_id,
            version: reference.expected_version, offset: 0})
    }
    function saveSelectedClip() {
        if (busy || opened.status !== "OBSERVATION_FRAGMENT" || !sourceIdentity(opened)
                || !String(opened.source || "") || !originalEditor.selectedText
                || quotePoints(originalEditor.selectedText).length > 2400) return false
        var offset=Number(opened.offset || 0)+quotePoints(originalEditor.text.slice(0,originalEditor.selectionStart)).length
        return request("capture_source",{url:opened.source,title:opened.title || "",note:clipNote,
            quote:originalEditor.selectedText,reference:{session:opened.session,observation_id:opened.observation_id,version:opened.version,offset:offset},
            occurrence:JSON.stringify([opened.observation_id,opened.version,offset,quotePoints(originalEditor.selectedText).length])})
    }
    function canReviewPrimary() {
        var reading=sourceCardData.primary_reading || {},reference=reading.evidence || {}
        return reading.state==="SOURCE_BOUND_PRIMARY_READING" && opened.status==="OBSERVATION_FRAGMENT"
            && sourceIdentity(opened)===sourceIdentity(reference) && !!originalEditor.selectedText
            && quotePoints(originalEditor.selectedText).length<=2400
    }
    function beginSourceSummary() {
        if(busy || opened.status!=="OBSERVATION_FRAGMENT" || !sourceIdentity(opened) || !originalEditor.selectedText
                || quotePoints(originalEditor.selectedText).length>2400 || sourceCardData.source_summary)return false
        sourceSummaryBinding={session:opened.session,observation_id:opened.observation_id,version:opened.version,
            quote:originalEditor.selectedText,offset:Number(opened.offset || 0)+quotePoints(originalEditor.text.slice(0,originalEditor.selectionStart)).length}
        sourceSummaryDraftVisible=true;return true
    }
    function saveSourceSummary() {
        if(busy || !sourceSummaryDraftVisible || sourceIdentity(sourceSummaryBinding)!==sourceIdentity(opened) || !sourceSummaryDraft.trim())return false
        return request("summarize_source",{session:sourceSummaryBinding.session,observation_id:sourceSummaryBinding.observation_id,
            expected_version:sourceSummaryBinding.version,quote:sourceSummaryBinding.quote,offset:sourceSummaryBinding.offset,
            summary:sourceSummaryDraft,task:taskFilter})
    }
    function savePrimaryReview() {
        if(busy || !canReviewPrimary())return false
        var offset=Number(opened.offset || 0)+quotePoints(originalEditor.text.slice(0,originalEditor.selectionStart)).length
        var args={session:opened.session,observation_id:opened.observation_id,expected_version:opened.version,
            quote:originalEditor.selectedText,offset:offset,lifecycle:primaryLifecycleDraft,relationship:primaryRelationshipDraft,
            note:primaryReviewNote}
        if(primaryRelationshipDraft!=="UNKNOWN") {
            if(sourceIdentity(primaryLinkBinding)!==sourceIdentity(opened) || !primaryLinkChoices().some(function(link){return link.link_index===primaryLinkIndex})) {
                notice="Just denna länks underlag saknas i det valda citatet. Välj en entydigt sparad källänk eller gör en ny primärläsning.";return false
            }
            args.selected_link=primaryLinkIndex
        }
        return request("review_repository_reading",args)
    }
    function primaryLinkChoices() {
        if(!canReviewPrimary())return []
        var start=Number(opened.offset || 0)+quotePoints(originalEditor.text.slice(0,originalEditor.selectionStart)).length
        var end=start+quotePoints(originalEditor.selectedText).length
        return ((sourceCardData.primary_reading || {}).selected_links || []).map(function(link,index){
            return {link_index:index,label:link.text+" → "+link.href,start:link.start_offset,end:link.end_offset}
        }).filter(function(link){return link.start>=start && link.end<=end})
    }
    function refresh() {
        if (taskScope.popup.visible || batchScope.popup.visible) return false
        if (section === "Original" && sourceCardData.record_id) {
            var accepted = request("source_card", {kind: sourceCardData.kind, record_id: sourceCardData.record_id,
                offset: sourceCardData.kind === "SOURCE" ? sourceCardData.source_links_offset || 0 : sourceCardData.citations_offset || 0, limit: citationPageSize})
            if (accepted) pendingCardRefresh = true
            return accepted
        }
        if (section === "Leverans") {
            if (!taskFilter) {
                deliveryData = ({})
                notice = "Välj en uppgift för gemensam leveranstäckning över dess länkade källköer."
                return false
            }
            return request("delivery_summary", {task: taskFilter})
        }
        return request("snapshot", {batch_id: batchId, task: taskFilter})
    }
    function poll() {
        var response = bridge("workbench_result", {ticket: ticket})
        if (response.status === "RUNNING") return
        var result = response.status === "COMPLETE" && response.result ? response.result
            : {status: "ERROR", reason: response.reason || "Ofullständigt svar från researcharbetaren"}
        var operation = pendingOperation
        ticket = ""
        pendingOperation = ""
        if (result.status === "ERROR") { notice = result.reason || "Kunde inte läsa arbetsytan"; return }
        if (operation === "snapshot") {
            if (!Array.isArray(result.items) || !Array.isArray(result.batches)) {
                notice = "Ofullständigt svar. Den senaste vyn finns kvar."
                return
            }
            deskData = result
            batchId = String(result.batch_id || "")
            if (section === "Källstatus") requestSourceCards(sourceCardsData.offset || 0)
        } else if (operation === "source_cards") {
            if (!Array.isArray(result.cards) || typeof result.total !== "number" || typeof result.offset !== "number") {
                notice = "Ofullständigt källkortssvar. Den senaste sökningen finns kvar."
                return
            }
            sourceCardsData = result
            sourceQuery = pendingSourceQuery
        } else if (operation === "source_card") {
            if (section !== "Original") { pendingCardRefresh = false; return }
            if (!result.record_id || !result.kind || !result.identity || !result.provenance || !Array.isArray(result.citations)) {
                notice = "Ofullständigt källkort. Det senaste kortet finns kvar."
                return
            }
            sourceCardData = result
            if (!pendingCardRefresh) opened = ({})
            pendingCardRefresh = false
        } else if (operation === "capture_source") {
            notice=result.status==="SOURCE_CAPTURED" ? "Klippet är sparat. Egen anteckning och externt original hålls isär." : (result.reason || "Klippet kunde inte sparas; anteckningen finns kvar.")
        } else if(operation==="summarize_source") {
            notice="Sammanfattningen är skild från externt original och lokalt uppdragsunderlag. Den ändrar inga körregler."
            if(section==="Original" && result.observation_id)inspectCard("OBSERVATION",result.observation_id,0)
        } else if(operation==="source_report") {
            if(section!=="Original" || !result.report)return
            opened={status:"SOURCE_REPORT_EXPORT",text:JSON.stringify(result.report,null,2)}
            notice="Källrapport: kopiera hela JSON-texten till vanlig källimport. Råtext, sammanfattning och historisk kontext behåller skilda roller."
        } else if(operation==="review_repository_reading") {
            notice="Primärtextens påstående är källbundet. Aktuell extern sanning och faktiskt körberoende kräver egna belägg."
            if(section==="Original" && result.review)inspectCard("OBSERVATION",result.review.observation_id,0)
        } else if (operation === "claim_history") {
            if(!visible || section!=="Påståenden" || pendingHistoryGeneration!==historyGeneration || !historyClaim)return
            if(result.status!=="CLAIM_HISTORY" || !result.claim || result.claim.id!==historyClaim || result.claim.task!==historyTask
                || !Array.isArray(result.events) || !result.current_assessment){notice="Ofullständig historik; tidigare vy finns kvar.";return}
            claimHistory=result
        } else if (operation === "record_claim_event" || operation === "replay_claim_event") {
            if(!visible || section!=="Påståenden" || pendingHistoryGeneration!==historyGeneration || result.claim_id!==historyClaim)return
            openClaimHistory({id:historyClaim,task:historyTask},"",0)
        } else if (operation === "evidence_review") {
            if(!visible || !evidenceReviewClaim || section!=="Påståenden"){closeEvidenceReview();return}
            if(result.status!=="EVIDENCE_REVIEW" || !result.claim || result.claim.id!==evidenceReviewClaim
                || !result.groups || !Array.isArray(result.groups.SUPPORTS) || !Array.isArray(result.groups.CONTRADICTS)
                || !Array.isArray(result.groups.CONTEXT) || !Array.isArray(result.cases) || !result.selected_case) {
                notice="Ofullständigt granskningsunderlag. Den senaste jämförelsen finns kvar.";return
            }
            evidenceReview=result
        } else if (operation === "observation") {
            var expected=pendingObservation;pendingObservation=({})
            if(!expected.observation_id || expected.generation!==observationGeneration || result.session!==expected.session
                || result.observation_id!==expected.observation_id || expected.version && result.version!==expected.version
                || typeof result.version!=="string" || !result.version){notice="Underlaget byttes innan svaret kom. Markera på nytt i rätt original.";return}
            opened = result
        } else if (operation === "source_parts") {
            if (!result.id || !result.coverage) {
                notice = "Ofullständigt täckningssvar. Den senaste källvyn finns kvar."
                return
            }
            sourceInspection = result
            sourceCardData = ({})
            inspectedPart = ""
            partEvidenceOffset = 0
            opened = ({})
        } else if (operation === "delivery_summary") {
            deliveryData = result
            var sourceCounts = result.all_source_counts || result.source_counts
            notice = result.status === "READY_FOR_REVIEW" && result.source_coverage_complete === true && sourceCounts && typeof sourceCounts.total === "number"
                ? "Underlaget är redo för granskning inom de deklarerade kontrollernas omfattning." : "Underlaget har kvar öppna eller okända kontroller och källfrågor."
        } else {
            if (operation === "create_batch" && (result.status === "BATCH_CREATED" || result.status === "BATCH_EXISTS")) {
                batchId = result.batch_id
                titleDraft = ""
                linksDraft = ""
                notice = result.unique + " unika källor · " + result.duplicates + " dubbletter sammanslagna"
            } else if (operation === "control_batch") {
                notice = result.status === "RUNNING" ? "Kön är tillgänglig för AI:n. Ingen källa hämtas automatiskt."
                    : (result.status === "PAUSED" ? "Pausad. Sena svar kan inte avsluta en avbruten källa." : "Kön är stoppad. Underlaget finns kvar.")
            } else if (operation === "retry_source") {
                notice = "Källan väntar på ett nytt uttryckligt granskningsförsök. Tidigare belägg finns kvar."
            } else if (operation === "link_batch") {
                notice = "Källkön är länkad till uppgiften. Täckningen avgörs av sparade belägg."
            } else notice = operation === "cite_claim" ? "Källkopplingen har sparats." : (operation === "create_claim" ? "Påståendet har sparats som förslag." : result.status)
            refresh()
        }
    }
    function label(state) {
        var labels = {PENDING: "Väntar", IN_PROGRESS: "Pågår", READ: "Underlag sparat", BLOCKED: "Blockerad", SKIPPED: "Överhoppad",
            RUNNING: "Aktiv", PAUSED: "Pausad", CANCELLED: "Stoppad", PASS: "Godkänt", FAIL: "Underkänt", STALE: "Inaktuellt",
            UNVERIFIED: "Ej verifierat", CURRENT: "Aktuell", UNREVIEWED: "Ej omprövad", CONTESTED: "Bestridd", SUPERSEDED: "Ersatt",
            NOT_YET_VALID: "Gäller senare", NO_TESTS: "Inga tester kördes", INCOMPLETE: "Ofullständigt", ERROR: "Fel", TIMEOUT: "Tidsgräns", INTERRUPTED: "Avbruten", INVALID_OUTPUT: "Oläsbar testutdata", OUTPUT_LIMIT: "För stor testutdata",
            FULL: "Full täckning", PARTIAL: "Delvis granskat", UNKNOWN: "Täckning okänd", NOT_APPLICABLE: "Ej tillämpligt"}
        labels.EXCERPT_ONLY = "Endast indexutdrag"
        labels.CORRUPT = "Skadat sparat material"
        labels.RECORDED = "Deklarerad proveniens sparad"
        labels.DECLARED = "Deklarerat"
        labels.ARCHIVED = "Arkiverad"
        labels.RETIRED = "Avvecklad"
        labels.REMOVED = "Borttagen"
        labels.REDIRECT = "Omdirigering"
        labels.RENAMED = "Namnbyte"
        labels.RECOMMENDS = "Rekommendation"
        labels.COMPATIBILITY = "Kompatibilitet"
        labels.SOURCE_BOUND = "Källbundet – inte sanningsverifierat"
        labels.PROPOSED = "Förslag utan aktuell stödkoppling"
        return labels[state] || state || "Okänd"
    }
    function stateColor(state) {
        return state === "PASS" || state === "READ" || state === "CURRENT" ? RuntimeTheme.GGTheme.positive
            : (state === "FAIL" || state === "BLOCKED" || state === "CONTESTED" ? "#ca9486" : "#9a9486")
    }
    function openObservation(session, id, start, version) {
        firstLine = start || 1
        request("observation", {session: session, observation_id: id, start: firstLine, count: 80, expected_version: version || ""})
    }
    function coverageLabel(item) {
        return "Kö: " + label(item.state) + " · Innehåll: " + label(item.coverage_state || "UNKNOWN")
    }
    function canRetry(item) {
        return item.state === "BLOCKED" || item.state === "SKIPPED"
            || (item.state === "READ" && item.coverage_state !== "FULL")
    }
    function partLabel(part) {
        return ({TEXT: "Text", ARTICLE: "Artikel", COMMENTS: "Kommentarer", LINKS: "Länkar", IMAGE: "Bild", VIDEO: "Video", AUDIO: "Ljud"})[part] || part
    }
    function inspectSource(item) {
        section = "Original"
        sourceInspection = item
        sourceCardData = ({})
        inspectedPart = ""
        partEvidenceOffset = 0
        opened = ({})
        return request("source_parts", {item_id: item.id})
    }
    function inspectPart(part) {
        inspectedPart = part
        partEvidenceOffset = 0
        opened = ({})
        return true
    }
    function partEvidence() {
        return ((sourceInspection.coverage || {})[inspectedPart] || {}).evidence || []
    }
    function visiblePartEvidence() {
        return partEvidence().slice(partEvidenceOffset, partEvidenceOffset + evidencePageSize)
    }
    function shiftEvidencePage(direction) {
        var last = Math.max(0, Math.floor((partEvidence().length-1)/evidencePageSize)*evidencePageSize)
        partEvidenceOffset = Math.max(0, Math.min(last, partEvidenceOffset + direction*evidencePageSize))
    }
    function inspectionText() {
        var item = sourceInspection, coverage = item.coverage || {}
        var lines = ["Kanonisk resurs: " + (item.url || "okänd"),
            "Ursprunglig adress: " + (item.original_url || "okänd"),
            "Upptäcktsankare: " + (item.discovery_anchor || "ej angivet"), coverageLabel(item)]
        ;(item.origins || []).slice(1).forEach(function(origin) {
            lines.push("Ytterligare ursprung: " + origin.original_url + " · ankare: " + (origin.discovery_anchor || "ej angivet"))
        })
        ;(inspectedPart ? [inspectedPart] : contentParts).forEach(function(part) {
            var c = coverage[part] || {}, evidence = c.evidence || []
            lines.push("\n" + partLabel(part) + " · " + label(c.state || "UNKNOWN"), c.note || "Ingen granskning dokumenterad.")
            lines.push("Beläggshistorik: " + (evidence.length ? evidence.map(function(e) { return root.label(e.state || "UNKNOWN") }).join(", ") : "saknas"))
            if (c.current_evidence) lines.push("Senaste granskningsbelägg: " + c.current_evidence.length)
            if (c.evidence_truncated) lines.push("Beläggsurval: " + evidence.length + " av " + c.evidence_count)
            ;(c.history || []).forEach(function(h) {
                lines.push("Tidigare notering: " + root.label(h.state) + " · " + (h.note || "utan notering"))
            })
            if (c.history_truncated) lines.push("Noteringsurval: " + (c.history || []).length + " av " + c.history_count)
        })
        return lines.join("\n")
    }
    function materialLabel(state) {
        if (state === "LINK_ONLY") return "Länkpost · originalet är inte läst (LINK_ONLY)"
        return state === "CURRENT" ? "Intakt sparat material (CURRENT)"
            : (state === "CORRUPT" ? "Skadat sparat material (CORRUPT)"
            : (state === "EXCERPT_ONLY" ? "Endast indexutdrag (EXCERPT_ONLY)" : "Okänt material (UNKNOWN)"))
    }
    function unknownText(value) { return value === null || value === undefined || value === "" ? "okänt" : String(value) }
    function declaredList(values) {
        return !Array.isArray(values) ? "okänt" : (values.length ? values.join("; ") : "inga deklarerade")
    }
    function referenceText(reference) {
        if (!reference) return "Belägg saknas."
        return "Exakt belägg: ”" + reference.quote + "”\nBeläggets läsversion: " + unknownText(reference.version)
            + " · teckenläge " + unknownText(reference.start_offset === undefined ? reference.offset : reference.start_offset)
    }
    function cardText() {
        var c = sourceCardData, identity = c.identity || {}, p = c.provenance || {}, collection = p.collection || {}
        var destination = p.destination || {}, lifecycle = p.lifecycle || {}, citations = c.citations || [], queues = c.queue_items || []
        var browser=c.browser_identity || {},primary=c.primary_reading || {}
        var summary=c.source_summary || {},summarySource=summary.source || {}
        var lines = [c.title || "Källkort", "Material: " + materialLabel(c.material_state) + " · typ: " + unknownText(c.source_type),
            "Observationstyp: "+unknownText(c.observation_type),
            "Källroll: "+unknownText(c.source_role),
            "Exakt sparat ursprung: " + unknownText(c.original_origin),
            "Härledd resurs: " + unknownText(identity.resource_key) + " · identitet: " + unknownText(identity.identity_state),
            "Repo i ursprungsadressen (härlett): " + unknownText(identity.repository_url),
            "Dokumentadress: " + unknownText(identity.document_key), "Fil i adressen: " + unknownText(identity.file_path),
            "Commit/ref i adressen: " + unknownText(identity.url_revision) + " · " + unknownText(identity.url_revision_kind),
            "Dokumentrevision: " + unknownText(p.document_revision) + " · " + (p.document_revision_kind === "DECLARED" ? "DECLARED (deklarerad)" : "UNKNOWN (okänd)"),
            "Läsversion (sparad maskad text): " + unknownText(c.read_version),
            "Innehållsfingeravtryck: " + unknownText(c.content_digest) + " · " + unknownText(c.content_digest_kind),
            "Lagringstid: " + unknownText(c.recorded_at) + " (anger när materialet sparades)",
            "Läsdatum: " + unknownText(c.read_at) + " · " + (c.read_at_kind === "NATIVE_BROWSER_CAPTURE" ? "NATIVE_BROWSER_CAPTURE (observerad WEB-läsning)" : c.read_at_kind === "DECLARED" ? "DECLARED (deklarerat)" : "UNKNOWN (okänt)"),
            "Proveniens: " + unknownText(p.state),
            "\nGranskade filer (deklarerat): " + unknownText(collection.reviewed_files),
            "Insamlingsgränser (inte läsmängd): " + (collection.limits ? JSON.stringify(collection.limits) : "okänt"),
            "Granskad omfattning: " + unknownText(collection.extent),
            "Utelämnanden: " + declaredList(collection.omissions), "Åtkomstluckor: " + declaredList(collection.access_gaps)]
        if (c.kind === "SOURCE") lines.push("Indexutdraget anger ingen fullständig originaltext, känd lästid eller granskad omfattning.")
        if(c.source_summary) {
            lines.push("\nKällsammanfattning: "+summary.state+" · "+summary.source_role+" · "+summary.summary_role,
                "Härledd tolkning (ingen användarinstruktion): "+(summary.summary || "underlaget är inaktuellt"),
                "Råcitat ur originalet: "+(summarySource.quote || "ej tillgängligt"),"Originalets ursprung: "+(summarySource.origin || "okänt"),
                "Originalets observationstid: "+(summarySource.observed_at || "okänd")+" · "+(summarySource.observation_time_kind || "UNKNOWN"))
            var user=summary.current_user_context
            if(user)lines.push("Separat aktuellt lokalt uppdragsunderlag: "+user.text+" · "+user.role)
            ;(summary.imported_user_context_snapshots || []).forEach(function(imported){lines.push("Importerad historisk kontext (inte aktivt beslut): "+imported.text+" · "+imported.role)})
            ;(summary.contracts || []).forEach(function(contract){lines.push("GG-kontraktsreferens: "+contract.path+" · "+contract.state+" · prov: "+contract.test_path+" · "+contract.test_result)})
            lines.push("Extern råtext och härledd tolkning skapar ingen effektbehörighet, aktivt beslut eller ny körregel.")
        }
        lines.push("\nInkommande hänvisningar " + (c.source_links || []).length + " av " + Number(c.source_links_total || 0)
            + " · offset " + Number(c.source_links_offset || 0))
        ;(c.source_links || []).forEach(function(link) {
            lines.push("Ursprunglig hänvisning: " + link.original_url,
                "Hittad via: " + (link.discovery_url || "ej angivet") + " · " + (link.context || "utan angivet sammanhang"),
                "Egen anteckning: " + (link.note || "ingen"),
                "Citerat original: " + (link.quote || "inget citerat original"),
                "Källbindning: " + (link.binding || {}).state + " · extern källtext, ingen körbehörighet")
        })
        if (c.source_links_truncated) lines.push("Hänvisningarna är sidindelade; använd föregående/nästa hänvisningar.")
        lines.push("\nObserverad WEB-identitet: "+(browser.state || "NOT_OBSERVED"))
        if(browser.canonical_repository) {
            lines.push("Ursprunglig repoadress: "+browser.original_repository,
                "Repoadress efter samma navigation: "+browser.canonical_repository,
                "Observerad adresskedja: "+(browser.chain || []).join(" → "),
                "Browserobservation: "+browser.captured_at+" · HTTP "+browser.http_status,
                "Transportobservationen styrker ingen officiell/permanent namnändring och ändrar ingen effektbehörighet.")
        }
        lines.push("Aktuellt beroende-/livscykelläge: "+(browser.current_dependency_state || "UNKNOWN")+" · tidigare README-belägg nedan är skilda historiska läsningar.")
        lines.push("\nExplicit primärläsning: "+(primary.state || "NOT_OBSERVED"))
        if(primary.evidence)lines.push("Primärtextens original: "+primary.original_url,"Omfattning: "+primary.scope,
            "Observerad lästid: "+primary.read_at,"Dokumentets URL-revision: "+unknownText(primary.document_revision)+" · "+primary.document_revision_kind,
            "Primärtextens separata läsversion: "+primary.read_version,"Externt och osäkert källinnehåll; endast markerad text är sparad.",
            "Aktuell extern kontroll: "+primary.current_external_status+" · faktiskt körberoende: "+primary.runtime_dependency_state)
        ;(primary.selected_links || []).forEach(function(link){lines.push("Länk i just denna markering: "+link.text+" → "+link.href+
            " · Unicode-intervall "+link.start_offset+"–"+link.end_offset)})
        if(primary.selected_links_incomplete)lines.push("En markerad länk saknar entydigt underlag eller en läsgräns nåddes. Den länken kan inte väljas som belägg; markera om och gör en ny primärläsning.")
        if(primary.selected_links_scope==="LEGACY_TEXT_ONLY_NOT_CAPTURED")lines.push("Denna äldre läsning bevarade endast text, inte DOM-länkar. Länkmål behöver en ny uttrycklig primärläsning.")
        lines.push("\nDestinationsrelation: " + unknownText(destination.relationship) + " · belägg: " + unknownText(destination.state),
            "Relaterad adress: " + unknownText(destination.related_url),
            "Källbunden kanonisk repoadress: " + unknownText(destination.canonical_url))
        if (destination.historical_assertion) {
            lines.push("Historiskt destinationspåstående: " + destination.historical_assertion.relationship + " → " + destination.historical_assertion.url,
                referenceText(destination.historical_assertion.evidence))
        }
        lines.push("Livscykel: " + unknownText(lifecycle.state) + " · belägg: " + unknownText(lifecycle.evidence_state))
        if (lifecycle.historical_assertion) lines.push("Historiskt livscykelpåstående: " + lifecycle.historical_assertion.state,
            referenceText(lifecycle.historical_assertion.evidence))
        lines.push("Källbundet stöd gäller det sparade materialet. Sanning och aktuell nätstatus är inte verifierade.",
            "\nKöstatus just nu: " + queues.length + " av " + Number(c.queue_items_total || 0) + " köposter. Denna läsning har egen läsversion ovan.")
        queues.forEach(function(item) {
            lines.push(coverageLabel(item), "Köadress: " + item.url, "Könotering: " + (item.note || "saknas"), "Köns senaste läsning: " + (item.observation_id === c.record_id ? "detta sparade original" : (item.observation_id ? "ett annat sparat original" : "saknas")))
            ;(item.origins || []).forEach(function(origin) { lines.push("Köursprung: " + origin.original_url + " · upptäcktsankare: " + (origin.discovery_anchor || "ej angivet")) })
            root.contentParts.forEach(function(part) {
                var state = (item.coverage || {})[part] || {}
                lines.push(partLabel(part) + " just nu: " + label(state.state || "UNKNOWN") + " · " + (state.note || "ingen notering")
                    + " · belägg " + (state.evidence || []).length + "/" + Number(state.evidence_count || 0)
                    + " · historik " + (state.history || []).length + "/" + Number(state.history_count || 0))
                if (state.evidence_truncated || state.history_truncated) lines.push("Metadataurval begränsat; öppna ködelar för hela den bevarade historiken.")
            })
        })
        if (c.queue_items_truncated) lines.push("Köposturval begränsat. Detta är nuvarande köstatus, inte en summering av denna historiska läsning.")
        lines.push("\nCitat " + citations.length + " av " + Number(c.citations_total || 0) + " · offset " + Number(c.citations_offset || 0)
            + (c.citations_truncated ? " · begränsad sida" : " · hela citaturvalet"))
        citations.forEach(function(citation) {
            lines.push("\nPåstående: " + citation.statement, "Relation: " + citation.relation + " · källdel: " + citation.source_part + " · belägg: " + label(citation.state),
                "Exakt citat: ”" + citation.quote + "”", "Citatets läsversion: " + citation.version
                + " · tecken " + citation.start_offset + "–" + citation.end_offset,
                "Begränsning: " + (citation.limitation || "ingen deklarerad"))
        })
        return lines.join("\n")
    }
    function originalText() {
        if (!opened.status && sourceCardData.record_id) return cardText()
        if (!opened.status && sourceInspection.id) return inspectionText()
        if (typeof opened.text === "string") return opened.text
        return (opened.lines || []).map(function(line) { return String(line.line) + "  " + line.text + (line.clipped ? " [raden fortsätter]\n" : "") }).join("")
    }
    function quoteSelection() {
        if(busy || opened.status!=="OBSERVATION_FRAGMENT" || !sourceIdentity(opened) || !originalEditor.selectedText)return false
        var points=quotePoints(originalEditor.text),prefix=quotePoints(originalEditor.text.slice(0,originalEditor.selectionStart))
        var length=quotePoints(originalEditor.selectedText).length,position=prefix.length
        quoteDraft=originalEditor.selectedText;quoteOffset=Number(opened.offset || 0)+position
        quoteBinding={session:opened.session,observation_id:opened.observation_id,version:opened.version,quote:quoteDraft,offset:quoteOffset,
            context_before:points.slice(Math.max(0,position-64),position).join(""),context_after:points.slice(position+length,position+length+64).join("")}
        section="Påståenden";refresh();return true
    }
    function deliveryText() {
        var d = deliveryData, counts = d.claim_counts || {}, sources = d.all_source_counts || d.source_counts
        if (!d.status) return "Välj en uppgift och uppdatera för att bedöma hela dess länkade källmängd."
        var lines = ["Kontroller: " + (d.tests_passed ? "deklarerade tester godkända" : "öppna eller saknade kontroller"),
            "Påståenden: " + Number(counts.source_bound || 0) + " källbundna · " + Number(counts.proposed || 0) + " förslag · " + Number(counts.contested || 0) + " bestridda",
            "Inaktuella hänvisningar: " + Number(counts.stale_citations || 0)]
        lines.push("\nHela uppgiften: " + taskFilter + " · " + Number(d.batch_count || 0) + " länkade källköer")
        lines.push(sourceCountsText(sources))
        lines.push("Obligatoriskt underlag: " + sourceCountsText(d.required_source_counts))
        lines.push("Avbrutna källköer: " + Number(d.cancelled_batches || 0))
        lines.push("Vald källkö (separat urval): " + (selectedBatch.title || "ingen") + "\n" + sourceCountsText(selectedBatch.title ? selectedBatch : null))
        ;(d.source_batches || []).forEach(function(b) {
            lines.push("\n" + b.title + " · " + root.label(b.state) + " · " + (b.required ? "obligatorisk" : "valfri")
                + " · gren: " + (b.branch || "ej namngiven") + " · " + (b.complete ? "källkön färdig" : "källkön öppen")
                + (b.reason ? "\nSkäl till avgränsning: " + b.reason : ""))
        })
        ;(d.source_omissions || []).forEach(function(o) {
            lines.push("\nLucka: " + o.source + " · " + root.label(o.state) + " · " + root.label(o.coverage_state || "UNKNOWN")
                + "\n" + (o.note || "Granskningsnotering saknas") + (o.reason ? "\nSkäl: " + o.reason : ""))
        })
        if (d.source_omissions_truncated) lines.push("Visar ett urval av " + d.source_omissions_total + " luckor. Summorna omfattar hela uppgiften.")
        ;(d.checks || []).forEach(function(c) { lines.push("\n" + c.title + " · " + root.label(c.state) + "\n" + c.test_module) })
        ;(d.claims || []).forEach(function(c) {var a=(c.review || {}).current_assessment || {};lines.push("\nUrsprung: "+c.statement+"\n"+root.label(c.state)+" · deklarerad typ: "+(a.claim_type || "UNKNOWN")+" · säkerhet: "+(a.certainty || "UNKNOWN")+" · "+(a.presentation || "UNKNOWN")+" · fynd: "+(a.finding_state || "OPEN")+(a.statement?"\nRättad lydelse: "+a.statement:"")+(a.authority?"\nUppgiven auktoritet: "+a.authority:"")+(a.popularity?"\nUppgiven popularitet: "+a.popularity:"")+(a.official_status?"\nSeparat officiell källa: "+a.official_status:"")+"\nBedömningar höjer ingen automatisk sanningsstatus.");(c.sources || []).forEach(function(s){lines.push("Källtitel: "+(s.title || "okänd")+" · "+s.source)}) })
        ;(d.claims || []).forEach(function(c) {
            var review=c.review || {},causal=review.causality || {}
            if (!review.chronology_total && !causal.state) return
            lines.push("\nTidsunderlag: "+c.statement)
            ;(review.chronology || []).forEach(function(t) {
                lines.push("Observation: "+(t.observation_kind || "UNKNOWN")+" · "+t.kind,
                    "Händelsetid: "+(t.event_at || "okänd")+" · publicerad: "+(t.published_at || "okänd")+" · hämtad: "+(t.fetched_at || "okänd"),
                    "Källtider är uppgivna. Journalförd separat: "+t.recorded_at)
            })
            if(review.chronology_truncated)lines.push("Tidsurvalet är begränsat; öppna påståendets historik för alla "+review.chronology_total+" händelser.")
            lines.push("Orsaksprövning: "+(causal.state || "NOT_ASSESSED")+(causal.claim?" · "+causal.claim:"")+" · tidsföljd ensam ger inget orsaksbelägg.")
        })
        ;((d.source_summaries || {}).items || []).forEach(function(item){var source=item.source || {};lines.push(
            "\nExtern källtolkning: "+item.summary+" · "+item.source_role+" · "+item.summary_role+" · "+item.state,
            "Råcitat: "+source.quote,"Ursprung: "+source.origin+" · observerat: "+source.observed_at+" · "+source.observation_time_kind)
            if(item.current_user_context)lines.push("Separat aktuellt uppdragsunderlag: "+item.current_user_context.text)
            ;(item.imported_user_context_snapshots || []).forEach(function(imported){lines.push("Historisk rapportkontext, inte aktivt beslut: "+imported.text)})
        })
        if((d.source_summaries || {}).truncated)lines.push("Källtolkningsurvalet är begränsat; öppna källkorten för samtliga bevarade original.")
        lines.push("\nKöstatus och chunkträffar visar inte full lästäckning. Källkoppling innebär inte sanningsverifiering. Ett test gäller bara sina deklarerade filer och kontroller. Okänd kostnad förblir okänd.")
        return lines.join("\n")
    }
    function sourceCountsText(counts) {
        if (!counts || typeof counts.total !== "number") return "Källtäckning okänd – fullständig summering saknas."
        return Number(counts.full || 0) + "/" + counts.total + " fullt granskade · " + Number(counts.partial || 0) + " delvis · "
            + Number(counts.unknown || 0) + " okända · " + Number(counts.pending || 0) + " väntande · "
            + Number(counts.active || 0) + " pågående · " + Number(counts.blocked || 0) + " blockerade · "
            + Number(counts.skipped || 0) + " överhoppade · kö READ: " + Number(counts.read || 0)
    }
    function openFragment(offset) {
        return request("observation", {session: opened.session, observation_id: opened.observation_id,
            expected_version: opened.version, offset: Math.max(0, offset), length: 16000})
    }
    function usageText(bucket) {
        var basis = bucket.basis === "PROVIDER_REPORTED" ? "Rapporterat" : (bucket.basis === "ESTIMATED" ? "Uppskattat" : "Okänt")
        var costs = Object.keys(bucket.known_costs || {}).map(function(currency) { return Number(bucket.known_costs[currency]).toFixed(4) + " " + currency })
        return basis + " · " + bucket.attempts + " försök · " + bucket.failed + " avbrutna/misslyckade"
            + " · token in/ut " + (bucket.input_tokens === null ? "?" : bucket.input_tokens) + "/" + (bucket.output_tokens === null ? "?" : bucket.output_tokens)
            + " · " + (costs.length ? costs.join(" + ") : "kostnad okänd")
            + (bucket.missing_costs ? " · " + bucket.missing_costs + " utan kostnadsuppgift" : "")
    }
    onSectionChanged: if (section !== "Original") { sourceInspection = ({}); sourceCardData = ({}); inspectedPart = ""; partEvidenceOffset = 0 }
    Component.onCompleted: if (visible) refresh()
    onVisibleChanged: { if (visible) refresh(); else {closeEvidenceReview();closeClaimHistory()} }
    onSurfaceHostChanged: if (visible && surfaceHost) refresh()
    Timer { interval: 150; repeat: true; running: root.busy; onTriggered: root.poll() }
    Timer { interval: 5000; repeat: true; running: root.visible && !root.busy && !taskScope.popup.visible && !batchScope.popup.visible && !sourceSearch.activeFocus; onTriggered: root.refresh() }

    ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Flow {
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: ["Källkö", "Original", "Tester", "Källstatus", "Påståenden", "Leverans"]
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.1";
                    required property string modelData
                    required property int index
                    text: modelData; checked: root.section === modelData
                    objectName: "workbenchSection_" + index
                    onClicked: { root.section = modelData; root.refresh() }
                }
            }
            ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.2"; iconKind: "refresh"; hint: "Uppdatera"; enabled: !root.busy; onClicked: root.refresh() }
        }
        ComboBox { property string uiColorScope: "ui.control.ResearchWorkbenchSurface.2";
            id: taskScope
            objectName: "workbenchTaskScope"
            Layout.fillWidth: true
            font.family: "monospace"; font.pixelSize: 12
            palette.button: RuntimeTheme.GGTheme.panel; palette.buttonText: RuntimeTheme.GGTheme.text
            model: ["Alla uppgifter"].concat(root.deskData.tasks || [])
            currentIndex: Math.max(0, (root.deskData.tasks || []).indexOf(root.taskFilter) + 1)
            enabled: !root.busy
            onActivated: {
                root.taskFilter = currentIndex > 0 ? root.deskData.tasks[currentIndex-1] : ""
                root.deliveryData = ({})
                root.refresh()
            }
            contentItem: GGControlCaption { horizontalAlignment: Text.AlignLeft }
        }
        GGText { colorKey: "ui.ResearchWorkbenchSurface.1";
            Layout.fillWidth: true
            text: root.notice
            textFormat: Text.PlainText
            color: "#89919b"; font.pixelSize: 11; wrapMode: Text.WordWrap
        }
        ColumnLayout {
            visible: root.section === "Källkö"
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 7
            GgField { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgField.3"; Layout.fillWidth: true; placeholderText: "Namn på researchjobbet"; text: root.titleDraft; onTextChanged: root.titleDraft = text }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 64
                TextArea {
                    objectName: "workbenchLinks"
                    text: root.linksDraft; onTextChanged: root.linksDraft = text
                    placeholderText: "Klistra in källänkar – dubbletter slås ihop"
                    color: "#cbd0d7"; placeholderTextColor: "#65707b"; font.pixelSize: 12
                    wrapMode: TextEdit.Wrap; selectByMouse: true
                    background: Rectangle { color: RuntimeTheme.GGTheme.canvas; border.color: RuntimeTheme.GGTheme.selected; radius: 3 }
                }
            }
            Flow {
                Layout.fillWidth: true; spacing: 6
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.4"; objectName: "workbenchCreate"; text: "Skapa källkö"; quiet: false; enabled: !root.busy && root.linksDraft.trim().length > 0; onClicked: root.request("create_batch", {title: root.titleDraft, links: root.linksDraft, task: root.taskFilter}) }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.5"; objectName: "workbenchPause"; iconKind: root.selectedBatch.state === "RUNNING" ? "pause" : "play"; hint: root.selectedBatch.state === "RUNNING" ? "Pausa källkön" : "Gör kön tillgänglig för AI:n"; enabled: !root.busy && !!root.batchId && root.selectedBatch.state !== "CANCELLED"; onClicked: root.request("control_batch", {batch_id: root.batchId, action: root.selectedBatch.state === "RUNNING" ? "pause" : "resume"}) }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.6"; objectName: "workbenchStop"; iconKind: "stop"; hint: "Stoppa kön och behåll sparat underlag"; enabled: !root.busy && !!root.batchId && root.selectedBatch.state !== "CANCELLED"; onClicked: root.request("control_batch", {batch_id: root.batchId, action: "cancel"}) }
            }
            ComboBox { property string uiColorScope: "ui.control.ResearchWorkbenchSurface.1";
                id: batchScope
                objectName: "workbenchBatchScope"
                Layout.fillWidth: true; model: root.batches; textRole: "title"
                font.family: "monospace"; font.pixelSize: 12
                palette.button: RuntimeTheme.GGTheme.panel; palette.buttonText: RuntimeTheme.GGTheme.text
                enabled: !root.busy
                currentIndex: Math.max(0, root.batches.findIndex(function(b) { return b.id === root.batchId }))
                onActivated: { root.batchId = root.batches[currentIndex].id; root.refresh() }
                visible: root.batches.length > 1
            
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
            Flow {
                Layout.fillWidth: true; spacing: 6
                visible: !!root.batchId && !!root.taskFilter
                GgField { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.branch"; width: 180; placeholderText: "Gren (valfritt)"; text: root.branchDraft; onTextChanged: root.branchDraft = text }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.required"; objectName: "workbenchBranchRequired"; text: root.branchRequired ? "Obligatorisk gren" : "Valfri gren"; checked: root.branchRequired; enabled: !root.busy; onClicked: root.branchRequired = !root.branchRequired }
                GgField { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.omission"; objectName: "workbenchOmissionReason"; width: 230; visible: !root.branchRequired; placeholderText: "Skäl till valfri avgränsning"; text: root.omissionDraft; onTextChanged: root.omissionDraft = text }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.link"; objectName: "workbenchLinkBatch"; text: "Länka till uppgiften"; enabled: !root.busy && (root.branchRequired || root.omissionDraft.trim().length > 0); onClicked: root.request("link_batch", {task: root.taskFilter, batch_id: root.batchId, branch: root.branchDraft, required: root.branchRequired, reason: root.omissionDraft}) }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.2";
                Layout.fillWidth: true; textFormat: Text.PlainText
                text: root.selectedBatch.title ? root.selectedBatch.title + " · " + root.label(root.selectedBatch.state)
                    + " · " + root.sourceCountsText(root.selectedBatch) : "Ingen källkö ännu"
                color: "#b3b8be"; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.taskCoverage";
                objectName: "workbenchTaskCoverage"
                Layout.fillWidth: true; visible: !!root.taskFilter; textFormat: Text.PlainText
                text: "Hela uppgiften: " + root.sourceCountsText((root.deskData.task_coverage || {}).all_source_counts || (root.deskData.task_coverage || {}).source_counts)
                    + " · avbrutna källköer: " + Number((root.deskData.task_coverage || {}).cancelled_batches || 0)
                color: "#89919b"; font.pixelSize: 11; wrapMode: Text.WordWrap
            }
            ListView {
                objectName: "workbenchSources"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 4; model: root.items
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgScrollBar.7";}
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width; height: 76; color: RuntimeTheme.GGTheme.raised; radius: 3
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8; spacing: 5
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 3
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.3"; Layout.fillWidth: true; text: modelData.url; textFormat: Text.PlainText; color: "#bac1ca"; font.pixelSize: 12; elide: Text.ElideMiddle }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.4"; objectName: "workbenchCoverage_" + modelData.position; Layout.fillWidth: true; text: root.coverageLabel(modelData); color: root.stateColor(modelData.coverage_state === "FULL" ? "READ" : modelData.coverage_state); font.pixelSize: 11; elide: Text.ElideRight }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.5"; Layout.fillWidth: true; text: modelData.note || "Inväntar granskning"; textFormat: Text.PlainText; color: "#717b87"; font.pixelSize: 10; elide: Text.ElideRight }
                        }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.8"; objectName: "workbenchInspect_" + modelData.position; iconKind: "open"; hint: "Visa innehållsdelar, ursprung och belägg"; enabled: !root.busy; onClicked: root.inspectSource(modelData) }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.9"; objectName: "workbenchRetry_" + modelData.position; iconKind: "refresh"; hint: "Begär nytt granskningsförsök; bevarar tidigare belägg"; visible: root.canRetry(modelData); enabled: !root.busy; onClicked: root.request("retry_source", {item_id: modelData.id}) }
                    }
                }
            }
        }
        ColumnLayout {
            visible: root.section === "Original"
            Layout.fillWidth: true; Layout.fillHeight: true
            GGText { colorKey: "ui.ResearchWorkbenchSurface.6"; Layout.fillWidth: true; visible: !root.sourceCardData.record_id; text: "Senaste 32 underlagen. Sparat original efter maskning; utdrag anger vad som utelämnats."; color: "#858e99"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            ListView {
                visible: !root.sourceCardData.record_id; Layout.fillWidth: true; Layout.preferredHeight: 100; clip: true; model: root.deskData.observations || []
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgScrollBar.10";}
                delegate: ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.11";
                    required property var modelData
                    width: ListView.view.width; text: modelData.title || modelData.source
                    hint: "Öppna underlag · " + modelData.created_at
                    enabled: !root.busy
                    onClicked: { root.sourceInspection = ({}); root.sourceCardData = ({}); root.inspectedPart = ""; root.openObservation(modelData.session, modelData.id, 1) }
                }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.cardHeading"; objectName: "workbenchCardHeading"; visible: !!root.sourceCardData.record_id; Layout.fillWidth: true; text: (root.sourceCardData.title || "Källkort") + " · " + root.materialLabel(root.sourceCardData.material_state); textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap }
            Flow {
                visible: !!root.sourceCardData.record_id; Layout.fillWidth: true; spacing: 4
                ResearchAction { objectName: "workbenchCardMetadata"; text: "Källkort"; checked: !root.opened.status; enabled: !root.busy; onClicked: root.opened = ({}) }
                ResearchAction { objectName: "workbenchCardMaterial"; text: "Öppna sparat material"; enabled: !root.busy && root.sourceCardData.material_state === "CURRENT"; onClicked: root.openCardMaterial() }
                ResearchAction { objectName: "workbenchCardDestination"; text: "Destinationsbelägg"; visible: !!((root.sourceCardData.provenance || {}).destination || {}).evidence; enabled: !root.busy; onClicked: root.openCardReference(root.sourceCardData.provenance.destination.evidence) }
                ResearchAction { objectName: "workbenchCardLifecycle"; text: "Livscykelbelägg"; visible: !!((root.sourceCardData.provenance || {}).lifecycle || {}).evidence; enabled: !root.busy; onClicked: root.openCardReference(root.sourceCardData.provenance.lifecycle.evidence) }
                ResearchAction {objectName:"workbenchCardPrimaryReading";text:"Primärtext";visible:!!(root.sourceCardData.primary_reading || {}).evidence;enabled:!root.busy;onClicked:root.openCardReference(root.sourceCardData.primary_reading.evidence)}
                ResearchAction {objectName:"workbenchSummaryOriginal";text:"Sammanfattningens råoriginal";visible:!!root.sourceCardData.source_summary;enabled:!root.busy && (root.sourceCardData.source_summary || {}).state==="SOURCE_BOUND";onClicked:root.openCardReference(root.sourceCardData.source_summary.source.reference)}
                ResearchAction {objectName:"workbenchSourceReport";text:"Visa källrapport";visible:!!root.sourceCardData.source_summary;enabled:!root.busy && (root.sourceCardData.source_summary || {}).state==="SOURCE_BOUND";onClicked:root.request("source_report",{observation_id:root.sourceCardData.record_id,task:root.taskFilter})}
                ResearchAction {objectName:"workbenchCardBrowserIdentity";text:"Öppna WEB-observation";visible:!!(root.sourceCardData.browser_identity || {}).evidence;enabled:!root.busy;onClicked:root.openCardReference(root.sourceCardData.browser_identity.evidence)}
                ResearchAction { objectName: "workbenchCardLinksPrevious"; text: "Föregående hänvisningar"; visible: Number(root.sourceCardData.source_links_total || 0)>0; enabled: !root.busy && Number(root.sourceCardData.source_links_offset || 0)>0; onClicked: root.inspectCard(root.sourceCardData.kind,root.sourceCardData.record_id,Math.max(0,Number(root.sourceCardData.source_links_offset || 0)-root.citationPageSize)) }
                ResearchAction { objectName: "workbenchCardLinksNext"; text: "Nästa hänvisningar"; visible: Number(root.sourceCardData.source_links_total || 0)>0; enabled: !root.busy && Number(root.sourceCardData.source_links_offset || 0)+(root.sourceCardData.source_links || []).length<Number(root.sourceCardData.source_links_total || 0); onClicked: root.inspectCard(root.sourceCardData.kind,root.sourceCardData.record_id,Number(root.sourceCardData.source_links_offset || 0)+root.citationPageSize) }
            }
            Flow {
                visible: !!root.sourceCardData.record_id; Layout.fillWidth: true; spacing: 4
                Repeater {
                    model: root.sourceCardData.source_links || []
                    ResearchAction {
                        required property var modelData
                        required property int index
                        objectName: "workbenchClipOriginal_"+index
                        visible: modelData.kind === "CLIP"
                        text: "Öppna klippets original · "+((modelData.binding || {}).state || "UNKNOWN")
                        enabled: !root.busy && (modelData.binding || {}).state === "SOURCE_BOUND"
                        onClicked: root.openCardReference(modelData.reference)
                    }
                }
            }
            ListView {
                objectName: "workbenchCardQueues"; visible: !!root.sourceCardData.record_id && count > 0
                Layout.fillWidth: true; Layout.preferredHeight: 32; clip: true; model: root.sourceCardData.queue_items || []
                ScrollBar.vertical: GgScrollBar {}
                delegate: ResearchAction {
                    required property var modelData
                    required property int index
                    objectName: "workbenchCardQueue_" + index; width: ListView.view.width
                    text: "Öppna ködelar · " + root.coverageLabel(modelData); enabled: !root.busy
                    onClicked: root.inspectSource(modelData)
                }
            }
            RowLayout {
                visible: !!root.sourceCardData.record_id; Layout.fillWidth: true
                ResearchAction { objectName: "workbenchCardCitationsPrevious"; iconKind: "previous"; hint: "Föregående citatsida"; enabled: !root.busy && Number(root.sourceCardData.citations_offset || 0) > 0; onClicked: root.inspectCard(root.sourceCardData.kind, root.sourceCardData.record_id, Number(root.sourceCardData.citations_offset || 0)-root.citationPageSize) }
                GGText { colorKey: "ui.ResearchWorkbenchSurface.cardCitationCount"; objectName: "workbenchCardCitationCount"; Layout.fillWidth: true; text: "Citat " + (Number(root.sourceCardData.citations_total || 0) ? Number(root.sourceCardData.citations_offset || 0)+1 : 0) + "–" + (Number(root.sourceCardData.citations_offset || 0)+(root.sourceCardData.citations || []).length) + " av " + Number(root.sourceCardData.citations_total || 0) + (root.sourceCardData.citations_truncated ? " · begränsad sida" : ""); color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                ResearchAction { objectName: "workbenchCardCitationsNext"; iconKind: "next"; hint: "Nästa citatsida"; enabled: !root.busy && Number(root.sourceCardData.citations_offset || 0)+(root.sourceCardData.citations || []).length < Number(root.sourceCardData.citations_total || 0); onClicked: root.inspectCard(root.sourceCardData.kind, root.sourceCardData.record_id, Number(root.sourceCardData.citations_offset || 0)+root.citationPageSize) }
            }
            ListView {
                visible: !!root.sourceCardData.record_id && count > 0
                Layout.fillWidth: true; Layout.preferredHeight: 60; clip: true; model: root.sourceCardData.citations || []
                ScrollBar.vertical: GgScrollBar {}
                delegate: ResearchAction {
                    required property var modelData
                    required property int index
                    objectName: "workbenchCardCitation_" + (Number(root.sourceCardData.citations_offset || 0)+index)
                    width: ListView.view.width; text: "Öppna citat " + (Number(root.sourceCardData.citations_offset || 0)+index+1) + " · " + root.label(modelData.state)
                    hint: modelData.statement; enabled: !root.busy; onClicked: root.openCardReference(modelData)
                }
            }
            Flow {
                Layout.fillWidth: true; spacing: 4; visible: !!root.sourceInspection.id
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.parts"; text: "Innehållsdelar"; enabled: !root.busy; onClicked: root.inspectPart("") }
                Repeater {
                    model: root.contentParts
                    ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.part";
                        required property string modelData
                        objectName: "workbenchPart_" + modelData
                        text: root.partLabel(modelData); checked: root.inspectedPart === modelData; enabled: !root.busy
                        onClicked: root.inspectPart(modelData)
                    }
                }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.partState"; Layout.fillWidth: true; visible: !!root.inspectedPart;
                text: root.inspectedPart ? root.partLabel(root.inspectedPart) + " · " + root.label(((root.sourceInspection.coverage || {})[root.inspectedPart] || {}).state || "UNKNOWN") + " · " + (((root.sourceInspection.coverage || {})[root.inspectedPart] || {}).note || "Ingen granskningsnotering") : ""
                textFormat: Text.PlainText; color: "#a8b0b9"; font.pixelSize: 11; wrapMode: Text.WordWrap
            }
            Flow {
                Layout.fillWidth: true; spacing: 4
                Repeater {
                    model: root.visiblePartEvidence()
                    ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.partEvidence";
                        required property var modelData
                        required property int index
                        objectName: "workbenchPartEvidence_" + (root.partEvidenceOffset+index)
                        text: "Öppna belägg " + (root.partEvidenceOffset+index+1) + " · " + root.label(modelData.state || "UNKNOWN")
                        enabled: !root.busy && !!modelData.observation_id
                        onClicked: root.openObservation(root.sourceInspection.batch_id || root.batchId, modelData.observation_id, 1, modelData.version)
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true; visible: root.partEvidence().length > root.evidencePageSize
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.evidencePrevious"; objectName: "workbenchEvidencePrevious"; iconKind: "previous"; hint: "Föregående belägg"; enabled: !root.busy && root.partEvidenceOffset > 0; onClicked: root.shiftEvidencePage(-1) }
                GGText { colorKey: "ui.ResearchWorkbenchSurface.evidenceCount"; text: "Belägg " + (root.partEvidenceOffset+1) + "–" + Math.min(root.partEvidenceOffset+root.evidencePageSize, root.partEvidence().length) + " av " + root.partEvidence().length; color: "#89919b"; font.pixelSize: 11 }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.evidenceNext"; objectName: "workbenchEvidenceNext"; iconKind: "next"; hint: "Nästa belägg"; enabled: !root.busy && root.partEvidenceOffset+root.evidencePageSize < root.partEvidence().length; onClicked: root.shiftEvidencePage(1) }
                Item { Layout.fillWidth: true }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.7"; Layout.fillWidth: true; textFormat: Text.PlainText; text: (root.opened.title || (root.sourceCardData.record_id ? "Källkortets ursprung, läsning och belägg" : "Välj ett underlag")) + (root.opened.status === "OBSERVATION_FRAGMENT" ? " · tecken " + (root.opened.offset+1) + "–" + root.opened.next_offset + " av " + root.opened.total_characters : (root.opened.status ? " · " + root.opened.total_lines + " rader · " + root.opened.omitted_lines + " utelämnade" : "")) + (root.opened.status ? " · exit " + (root.opened.exit_code === null ? "okänd" : root.opened.exit_code) : ""); color: "#a8b0b9"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            ScrollView {
                objectName: "workbenchOriginalViewport"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                TextArea {
                    id: originalEditor
                    objectName: "workbenchOriginal"
                    text: root.originalText(); textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true
                    color: "#b9c0c9"; font.family: "monospace"; font.pixelSize: 12; wrapMode: TextEdit.Wrap
                    background: Rectangle { color: RuntimeTheme.GGTheme.canvas; radius: 3 }
                }
            }
            Row {
                spacing: 6
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.12"; objectName: "workbenchOriginalPrevious"; iconKind: "previous"; hint: "Föregående del"; enabled: !root.busy && !!root.opened.observation_id && (root.opened.status === "OBSERVATION_FRAGMENT" ? root.opened.offset > 0 : root.firstLine > 1); onClicked: root.opened.status === "OBSERVATION_FRAGMENT" ? root.openFragment(root.opened.offset-16000) : root.openObservation(root.opened.session, root.opened.observation_id, Math.max(1, root.firstLine-80), root.opened.version) }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.13"; iconKind: "next"; hint: "Nästa del"; enabled: !root.busy && !!root.opened.observation_id && (root.opened.status === "OBSERVATION_FRAGMENT" ? !root.opened.eof : root.firstLine+80 <= root.opened.total_lines); onClicked: root.opened.status === "OBSERVATION_FRAGMENT" ? root.openFragment(root.opened.next_offset) : root.openObservation(root.opened.session, root.opened.observation_id, root.firstLine+80, root.opened.version) }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.14"; text: root.opened.status === "OBSERVATION_FRAGMENT" ? "Visa rader" : "Läs hela texten"; visible: root.opened.status === "OBSERVATION_FRAGMENT" || (root.opened.lines || []).some(function(line) { return line.clipped }); enabled: !root.busy; onClicked: root.opened.status === "OBSERVATION_FRAGMENT" ? root.openObservation(root.opened.session, root.opened.observation_id, 1, root.opened.version) : root.openFragment(0) }
                ResearchAction { objectName: "workbenchQuoteSelection"; text: "Koppla citat"; visible: root.opened.status === "OBSERVATION_FRAGMENT"; enabled: !root.busy && originalEditor.selectedText.length > 0; onClicked: root.quoteSelection() }
                ResearchAction { objectName:"workbenchSaveClip";text:"Spara klipp";visible:root.opened.status === "OBSERVATION_FRAGMENT";enabled:!root.busy && !!root.opened.source && originalEditor.selectedText.length>0;onClicked:root.saveSelectedClip() }
                ResearchAction {objectName:"workbenchBeginSourceSummary";text:"Källsammanfattning";visible:root.opened.status==="OBSERVATION_FRAGMENT" && !root.sourceCardData.source_summary;enabled:!root.busy && !!originalEditor.selectedText;onClicked:root.beginSourceSummary()}
            }
            GgField { objectName:"workbenchClipNote";Layout.fillWidth:true;visible:root.opened.status === "OBSERVATION_FRAGMENT";placeholderText:"Egen anteckning till klippet (valfritt, skild från originalcitatet)";text:root.clipNote;onTextChanged:root.clipNote=text }
            ColumnLayout {Layout.fillWidth:true;visible:root.sourceSummaryDraftVisible
                GGText {Layout.fillWidth:true;text:"Egen sammanfattning av det bundna externa citatet. Aktuellt uppdragsunderlag och körregler ändras inte.";wrapMode:Text.WordWrap;font.pixelSize:11;color:RuntimeTheme.GGTheme.muted}
                TextArea {objectName:"workbenchSourceSummaryDraft";Layout.fillWidth:true;Layout.preferredHeight:54;text:root.sourceSummaryDraft;textFormat:TextEdit.PlainText;onTextChanged:root.sourceSummaryDraft=text;selectByMouse:true;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text;background:Rectangle{color:RuntimeTheme.GGTheme.canvas}}
                ResearchAction {objectName:"workbenchSaveSourceSummary";text:"Spara källsammanfattning";enabled:!root.busy && !!root.sourceSummaryDraft.trim();onClicked:root.saveSourceSummary()}
            }
            ColumnLayout {
                Layout.fillWidth:true;visible:!!(root.sourceCardData.primary_reading || {}).evidence && root.opened.status==="OBSERVATION_FRAGMENT"
                GGText {Layout.fillWidth:true;text:"Markera det exakta primärcitatet. Valen nedan är din tolkning av texten vid lästiden; en rekommenderad ersättare visar inget faktiskt körberoende.";wrapMode:Text.WordWrap;font.pixelSize:11;color:RuntimeTheme.GGTheme.muted}
                RowLayout {
                    ComboBox {objectName:"workbenchPrimaryLifecycle";model:["UNKNOWN","CURRENT","ARCHIVED","RETIRED","REMOVED"];onActivated:root.primaryLifecycleDraft=currentText}
                    ComboBox {objectName:"workbenchPrimaryRelationship";model:["UNKNOWN","RENAMED","RECOMMENDS","COMPATIBILITY"];onActivated:root.primaryRelationshipDraft=currentText}
                    ResearchAction {objectName:"workbenchSavePrimaryReview";text:"Spara källpåstående";enabled:!root.busy && root.canReviewPrimary();onClicked:root.savePrimaryReview()}
                }
                ComboBox {objectName:"workbenchPrimaryTarget";Layout.fillWidth:true;property var choices:root.primaryLinkChoices();model:choices;textRole:"label"
                    currentIndex:root.sourceIdentity(root.primaryLinkBinding)===root.sourceIdentity(root.opened)?choices.map(function(link){return link.link_index}).indexOf(root.primaryLinkIndex):-1
                    displayText:currentIndex>=0?currentText:"Välj en källänk som ingår i just det markerade citatet"
                    onActivated:function(index){root.primaryLinkIndex=choices[index].link_index;root.primaryLinkBinding={session:root.opened.session,observation_id:root.opened.observation_id,version:root.opened.version}}}
                GGText {Layout.fillWidth:true;visible:root.canReviewPrimary() && root.primaryLinkChoices().length===0
                    text:"Just denna länks underlag saknas i citatet. Länkar utanför markeringen, tvetydiga etiketter och äldre textläsningar får inte lånas som mål.";wrapMode:Text.WordWrap;font.pixelSize:11;color:RuntimeTheme.GGTheme.muted}
                GgField {objectName:"workbenchPrimaryReviewNote";Layout.fillWidth:true;placeholderText:"Egen granskningsanteckning, skild från originalet";text:root.primaryReviewNote;onTextChanged:root.primaryReviewNote=text}
            }
        }
        ColumnLayout {
            visible: root.section === "Tester"
            Layout.fillWidth: true; Layout.fillHeight: true
            GGText { colorKey: "ui.ResearchWorkbenchSurface.8"; Layout.fillWidth: true; text: "Krav → källversion → körd kontroll. Ändrad källa gör kvittot inaktuellt. Senaste 64 kraven visas; välj uppgift för att avgränsa."; color: "#858e99"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.9"; Layout.fillWidth: true; visible: !!root.deskData.usage; text: root.deskData.usage ? String(root.deskData.usage.attempts) + " modellförsök · " + (root.deskData.usage.complete_cost ? "rapporterad kostnad finns för alla" : "kostnad ofullständig eller okänd") : ""; color: "#9a9486"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            Repeater {
                model: root.deskData.usage ? root.deskData.usage.buckets.filter(function(b) { return b.attempts > 0 }) : []
                GGText { colorKey: "ui.ResearchWorkbenchSurface.10";
                    required property var modelData
                    Layout.fillWidth: true
                    text: root.usageText(modelData); textFormat: Text.PlainText; color: "#85919d"; font.pixelSize: 11; wrapMode: Text.WordWrap
                }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.11"; visible: !(root.deskData.requirements || []).length; Layout.fillWidth: true; text: "Inga kontroller registrerade ännu. AI:n kopplar konkreta krav till tester under arbetet."; color: "#7f8995"; font.pixelSize: 12; wrapMode: Text.WordWrap }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 6; model: root.deskData.requirements || []
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgScrollBar.15";}
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width; height: 82; color: RuntimeTheme.GGTheme.raised; radius: 3
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 4
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.12"; Layout.fillWidth: true; text: modelData.title; textFormat: Text.PlainText; color: "#c3cad2"; font.pixelSize: 12; elide: Text.ElideRight }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.13"; text: root.label(modelData.state); color: root.stateColor(modelData.state); font.pixelSize: 11 }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.14"; Layout.fillWidth: true; text: modelData.test_module; textFormat: Text.PlainText; color: "#727c88"; font.pixelSize: 10; elide: Text.ElideRight }
                        }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.16"; iconKind: "open"; hint: "Öppna verklig testutdata"; visible: !!modelData.receipt && !!modelData.receipt.observation_id; enabled: !root.busy; onClicked: { root.section = "Original"; root.openObservation(modelData.task, modelData.receipt.observation_id, 1) } }
                    }
                }
            }
        }
        ResearchClaimsPane { controller: root; visible: root.section === "Påståenden"; Layout.fillWidth: true; Layout.fillHeight: true }
        ColumnLayout {
            visible: root.section === "Leverans"; Layout.fillWidth: true; Layout.fillHeight: true
            GGText { colorKey: "ui.ResearchWorkbenchSurface.delivery"; Layout.fillWidth: true; text: "Granskningsblad"; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 16 }
            ScrollView {
                Layout.fillWidth: true; Layout.fillHeight: true
                TextArea { objectName: "workbenchDelivery"; text: root.deliveryText(); readOnly: true; selectByMouse: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: RuntimeTheme.GGTheme.text; background: Rectangle { color: RuntimeTheme.GGTheme.canvas } }
            }
        }
        ColumnLayout {
            visible: root.section === "Källstatus"
            Layout.fillWidth: true; Layout.fillHeight: true
            GGText { colorKey: "ui.ResearchWorkbenchSurface.15"; Layout.fillWidth: true; text: "Sök bland sparade original och källindex. Ett indexutdrag anger varken full läsning eller känt läsdatum."; color: "#858e99"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            RowLayout {
                Layout.fillWidth: true
                GgField { id: sourceSearch; objectName: "workbenchSourceSearch"; Layout.fillWidth: true; placeholderText: "Sök källor, filer och sparad text"; maximumLength: 200; text: root.sourceQueryDraft; onTextChanged: root.sourceQueryDraft = text; enabled: !root.busy; onAccepted: root.requestSourceCards(0, root.sourceQueryDraft.trim()) }
                ResearchAction { objectName: "workbenchSourceSearchSubmit"; text: "Sök"; enabled: !root.busy; onClicked: root.requestSourceCards(0, root.sourceQueryDraft.trim()) }
            }
            RowLayout {
                Layout.fillWidth: true
                ResearchAction { objectName: "workbenchSourcePrevious"; iconKind: "previous"; hint: "Föregående källkort"; enabled: !root.busy && Number(root.sourceCardsData.offset || 0) > 0; onClicked: root.requestSourceCards(Number(root.sourceCardsData.offset || 0)-root.sourceCardPageSize) }
                GGText { colorKey: "ui.ResearchWorkbenchSurface.cardCount"; objectName: "workbenchSourceCount"; Layout.fillWidth: true; text: "Källkort " + (Number(root.sourceCardsData.total || 0) ? Number(root.sourceCardsData.offset || 0)+1 : 0) + "–" + (Number(root.sourceCardsData.offset || 0)+(root.sourceCardsData.cards || []).length) + " av " + Number(root.sourceCardsData.total || 0) + (root.sourceCardsData.truncated ? " · begränsad sida" : ""); color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                ResearchAction { objectName: "workbenchSourceNext"; iconKind: "next"; hint: "Nästa källkort"; enabled: !root.busy && Number(root.sourceCardsData.offset || 0)+(root.sourceCardsData.cards || []).length < Number(root.sourceCardsData.total || 0); onClicked: root.requestSourceCards(Number(root.sourceCardsData.offset || 0)+root.sourceCardPageSize) }
            }
            ListView {
                objectName: "workbenchSourceCards"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 5
                model: root.sourceCardsData.cards || []
                ScrollBar.vertical: GgScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width; height: 78; color: RuntimeTheme.GGTheme.raised; radius: 3
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 3
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.cardTitle"; Layout.fillWidth: true; text: modelData.title || modelData.original_origin; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; elide: Text.ElideRight }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.cardOrigin"; Layout.fillWidth: true; text: modelData.original_origin; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; elide: Text.ElideMiddle }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.cardReadAt"; Layout.fillWidth: true; text: modelData.kind + " · Läsdatum: " + root.unknownText(modelData.read_at) + " · " + modelData.read_at_kind; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.dim; font.pixelSize: 10; elide: Text.ElideRight }
                        }
                        ResearchAction { objectName: "workbenchSourceCard_" + (Number(root.sourceCardsData.offset || 0)+index); iconKind: "open"; hint: "Öppna samlat källkort"; enabled: !root.busy; onClicked: root.inspectCard(modelData.kind, modelData.record_id, 0) }
                    }
                }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.sourceJournal"; Layout.fillWidth: true; visible: (root.deskData.sources || []).length > 0; text: "Källjournal: senaste högst 96 indexposter. Historiken bevaras; omprövning återverifierar inte gamla slutsatser."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
            ListView {
                visible: (root.deskData.sources || []).length > 0
                Layout.fillWidth: true; Layout.preferredHeight: 120; clip: true; spacing: 5; model: root.deskData.sources || []
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgScrollBar.17";}
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width; height: 84; color: RuntimeTheme.GGTheme.raised; radius: 3
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 4
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.16"; Layout.fillWidth: true; text: modelData.title; textFormat: Text.PlainText; color: "#c3cad2"; font.pixelSize: 12; elide: Text.ElideRight }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.17"; text: root.label(modelData.state) + " · " + modelData.history_count + " statusnoteringar"; color: root.stateColor(modelData.state); font.pixelSize: 11 }
                            GGText { colorKey: "ui.ResearchWorkbenchSurface.18"; Layout.fillWidth: true; text: modelData.history.length ? modelData.history[0].note : "Källans giltighet har inte omprövats"; textFormat: Text.PlainText; color: "#727c88"; font.pixelSize: 10; elide: Text.ElideRight }
                        }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.18"; text: "?"; hint: "Markera som bestridd och begär omprövning"; enabled: !root.busy && modelData.state !== "CONTESTED"; onClicked: root.request("source_event", {source_id: modelData.id, state: "CONTESTED", note: "Användaren begär omprövning i RESEARCH"}) }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.19"; iconKind: "open"; hint: "Visa källans statushistorik"; enabled: modelData.history.length > 0; onClicked: { root.historySource = modelData; historyPopup.open() } }
                        ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.20"; iconKind: "refresh"; hint: "Markera inaktuell – behöver kontrolleras på nytt"; enabled: !root.busy && modelData.state !== "STALE"; onClicked: root.request("source_event", {source_id: modelData.id, state: "STALE", note: "Användaren begär ny källkontroll i RESEARCH"}) }
                    }
                }
            }
        }
    }
    Popup {
        id: historyPopup
        anchors.centerIn: parent
        width: Math.min(560, root.width-16); height: Math.min(360, root.height-16)
        modal: true; dim: false; focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle { color: "#191919"; border.color: "#555047"; radius: 4 }
        contentItem: ColumnLayout {
            RowLayout {
                Layout.fillWidth: true
                GGText { colorKey: "ui.ResearchWorkbenchSurface.19"; Layout.fillWidth: true; text: root.historySource.title || "Källhistorik"; textFormat: Text.PlainText; color: "#c8cfd7"; font.pixelSize: 13; elide: Text.ElideRight }
                ResearchAction { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.ResearchAction.21"; iconKind: "stop"; hint: "Stäng historiken"; onClicked: historyPopup.close() }
            }
            GGText { colorKey: "ui.ResearchWorkbenchSurface.20"; Layout.fillWidth: true; visible: root.historySource.history_truncated === true; text: "De senaste 32 av " + root.historySource.history_count + " noteringar visas. Äldre historik finns kvar i källjournalen."; color: "#86919d"; font.pixelSize: 11; wrapMode: Text.WordWrap }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 12; model: root.historySource.history || []
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.ResearchWorkbenchSurface.GgScrollBar.22";}
                delegate: Column {
                    required property var modelData
                    width: ListView.view.width; spacing: 4
                    GGText { colorKey: "ui.ResearchWorkbenchSurface.21"; text: root.label(modelData.state) + " · " + modelData.observed_at; color: root.stateColor(modelData.state); font.pixelSize: 11 }
                    GGText { colorKey: "ui.ResearchWorkbenchSurface.22"; width: parent.width; text: modelData.note; textFormat: Text.PlainText; color: "#aab1ba"; font.pixelSize: 12; wrapMode: Text.WordWrap }
                    GGText { colorKey: "ui.ResearchWorkbenchSurface.23"; width: parent.width; text: "Gäller från " + (modelData.valid_at || "ej angivet") + " · till " + (modelData.valid_until || "ej angivet"); color: "#78828e"; font.pixelSize: 10; wrapMode: Text.WordWrap }
                }
            }
        }
    }
}
