
import "." as RuntimeTheme
import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Controls as PickerControls
import QtQuick.Layouts
import QtQuick.Dialogs
import "KnowledgeTimeline.js" as Timeline

Item {
    id: root
    objectName: "workspaceKnowledgePane"
    property var surfaceHost: null
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4
    signal requestToChat(string prompt)

    readonly property color ink: RuntimeTheme.GGTheme.bright
    readonly property color muted: RuntimeTheme.GGTheme.muted
    readonly property color gold: RuntimeTheme.GGTheme.accent
    readonly property bool compact: width < 1060
    readonly property bool narrow: width < 790
    property bool browserVisible: true
    property bool detailsVisible: true
    property bool showRelations: false
    property bool importBusy: false
    property bool pageBusy: false
    property int viewRevision: 0
    property var requestedPage: null
    property var queuedPage: null
    property string searchQuery: ""
    property string filterKind: "ALL"
    property string mode: "BILD"
    property bool bodySourceOpen: false
    property string bodySourceTitle: "WEST"
    property string notice: ""
    property string importSummary: ""
    property var importMessages: []
    property string collectionPath: ""
    property var collectionReview: ({entries:[]})
    property var collectionSelected: []
    property var collectionBatches: []
    property string collectionNextCursor: ""
    property var collectionCatalog: ({entries:[]})
    property string collectionCatalogQuery: ""
    property var collectionReadingContext: null
    readonly property string collectionOwner: String(Date.now()) + ":" + String(Math.random())
    property int collectionSerial: 0
    property string collectionRequestID: ""
    readonly property var selectedCollectionMemberships: root.pageView && root.selectedNode && root.pageView.source_id === root.selectedNode.id && root.pageView.collection_memberships
        ? root.pageView.collection_memberships : (root.selectedNode && root.selectedNode.collection_memberships || [])
    property var payload: ({nodes: [], edges: [], sources: [], hits: [], counts: {}})
    property var selectedNode: null
    property var selectedHotspot: null
    property var selectedObject: null
    property var selectedDetail: ({passages: []})
    property var pageView: null
    property var studySourcePreview:null
    property var navigation: []
    property var objectHistory: []
    readonly property var exampleScene: ({
        id: "builtin-cell",
        object_key: "biology:cell",
        title: "Cellens inre värld",
        image_url: Qt.resolvedUrl("../assets/knowledge-cell.png"),
        illustrative: true,
        hotspots: [
            {id: "nucleus", label: "Cellkärna", object_key: "biology:nucleus", x: 0.47, y: 0.40,
                summary: "En detalj i den illustrativa exempelbilden. Klicka på Zooma in för att undersöka den på nära håll.", citations: []},
            {id: "golgi", label: "Golgiapparat", object_key: "biology:golgi", x: 0.72, y: 0.60,
                summary: "Exempel på en markerad struktur. Egna illustrationer kan knytas till dokument, sidnummer och förklaringar.", citations: []},
            {id: "mitochondrion", label: "Mitokondrie", object_key: "biology:mitochondrion", x: 0.72, y: 0.28,
                summary: "Bildens klickpunkter kan användas för att gå från en helhet till en specifik del.", citations: []},
            {id: "membrane", label: "Cellmembran", x: 0.20, y: 0.45,
                summary: "Exempelbildens yttre gräns. Bilden är illustrativ och dess proportioner är inte ett mätresultat.", citations: []}
        ]
    })
    readonly property var closeupScene: ({
        id: "builtin-mitochondrion",
        title: "Mitokondrie i närbild",
        image_url: exampleScene.image_url,
        illustrative: true,
        hotspots: [{id: "mitochondrion", label: "Mitokondrie", object_key: "biology:mitochondrion",
                    x: 0.346, y: 0.664, summary: "Mitokondrie i den nedre delen av cellbilden.", citations: []}]
    })
    property var scene: exampleScene
    readonly property string livingPreset: root.scene === root.exampleScene ? "cell"
        : root.scene === root.closeupScene ? "mitochondrion" : ""
    readonly property bool livingAvailable: !!root.livingPreset && !root.pageView && !root.bodySourceOpen
    readonly property var objectReference: root.selectedObject ? (root.selectedObject.reference || null) : null
    readonly property var otherOccurrences: root.selectedObject ? (root.selectedObject.occurrences || []).filter(function(row) {
        return row.scene_id !== root.scene.id || row.part_id !== (root.selectedHotspot ? root.selectedHotspot.id : "")
    }) : []
    readonly property var primaryOccurrence: root.otherOccurrences.find(function(row) { return !row.stale })
        || root.otherOccurrences[0] || null
    readonly property var objectRelations: root.selectedObject ? (root.selectedObject.relations || []) : []
    readonly property var objectMentions: root.selectedObject ? (root.selectedObject.mentions || []) : []
    readonly property var additionalClaims: root.selectedObject ? (root.selectedObject.claims || []).filter(function(claim) {
        return claim.text !== root.selectionSummary
    }) : []

    onLivingAvailableChanged: {
        if (!root.livingAvailable && root.mode === "LIVING")
            root.mode = "BILD"
    }

    property real sceneTime: 0
    property bool timelinePlaying: false
    onSceneChanged: { root.sceneTime = 0; root.timelinePlaying = false }
    readonly property var timelineState: root.scene.timeline && !root.sceneStale
        ? Timeline.stateAt(root.scene.timeline, root.sceneTime) : ({state: {}, hotspot_positions: [], indicators: []})
    readonly property var displayedHotspots: {
        var positions = root.timelineState.hotspot_positions || [], output = []
        var hotspots = root.scene.hotspots || []
        for (var i=0; i<hotspots.length; ++i) {
            var copy = {}, item = hotspots[i]
            for (var key in item) copy[key] = item[key]
            for (var j=0; j<positions.length; ++j) if (positions[j].id === item.id) {
                if (positions[j].x !== undefined) copy.x = positions[j].x
                if (positions[j].y !== undefined) copy.y = positions[j].y
            }
            output.push(copy)
        }
        return output
    }
    Timer {
        interval: 50; repeat: true
        running: root.visible && root.timelinePlaying && !!root.scene.timeline && !root.sceneStale
        onTriggered: {
            root.sceneTime = Math.min(root.scene.timeline.duration_seconds, root.sceneTime + 0.05)
            if (root.sceneTime >= root.scene.timeline.duration_seconds) root.timelinePlaying = false
        }
    }
    readonly property var libraryNodes: payload.nodes || []
    readonly property var searchHits: payload.hits || []
    readonly property var libraryEntries: {
        var entries = []
        var scenes = payload.scenes || []
        for (var i = 0; i < scenes.length; ++i) {
            if (filterKind === "SOURCE") continue
            if (searchQuery.length && String(scenes[i].title || "").toLowerCase().indexOf(searchQuery.toLowerCase()) < 0) continue
            entries.push({id: scenes[i].id, label: scenes[i].title, kind: "SCENE", hotspot_count: scenes[i].hotspot_count})
        }
        var objects = (payload.objects || []).map(function(object) {
            return {id: object.key, label: object.label, kind: "KNOWLEDGE_OBJECT", objectKind: object.kind}
        })
        var material = searchQuery.length && searchHits.length ? searchHits : libraryNodes
        return searchQuery.length || filterKind === "OBJECT"
            ? objects.concat(entries, material) : entries.concat(material, objects)
    }
    readonly property var graphNodes: libraryNodes.slice(0, 64)
    readonly property string selectionTitle: bodySourceOpen ? bodySourceTitle : selectedObject ? String(selectedObject.label)
        : selectedHotspot ? String(selectedHotspot.label || "Detalj")
        : (selectedNode ? String(selectedNode.label || "Material") : String(scene.title || "Kunskapsvärld"))
    readonly property string selectionSummary: selectedObject ? String(selectedObject.summary || "")
        : selectedHotspot ? String(selectedHotspot.summary || "")
        : (selectedNode ? String(selectedNode.summary || "") : "Utforska helheten. Klicka på en detalj för att komma närmare.")
    readonly property var passages: {
        if (!root.selectedObject)
            return root.selectedHotspot && root.selectedHotspot.citations && root.selectedHotspot.citations.length
                ? root.selectedHotspot.citations : (root.selectedDetail.passages || [])
        var rows = []
        for (var claim of root.selectedObject.claims || [])
            for (var citation of claim.citations || [])
                if (citation.source_id)
                    rows.push({source_id: citation.source_id, source_title: citation.source_title,
                               page: citation.page, quote: citation.quote, stale: citation.stale,
                               revision: citation.revision})
        return rows
    }
    readonly property var selectedRelations: root.selectedNode ? (root.selectedDetail.relations || []) : (root.payload.relations || [])
    readonly property real leftWidth: !browserVisible || narrow || bodySourceOpen ? 0 : (compact ? 180 : 214)
    readonly property real rightWidth: !detailsVisible || narrow || bodySourceOpen ? 0 : (compact ? 238 : 284)
    readonly property bool showingText: !!root.pageView && (root.pageView.status === "TEXT_READY" || root.pageTextMode)
    readonly property bool sceneStale: !!root.scene.stale || !!root.scene.source_changed
    readonly property bool canPrepareQuestion: Number((root.payload.counts || {}).sources || 0) > 0
        && (!root.sceneStale || root.selectedNode !== null || root.pageView !== null)

    function parse(raw) {
        try { return JSON.parse(String(raw || "{}")) } catch (err) { return {status: "ERROR"} }
    }

    function relationLabel(value) {
        var labels = {PROPOSED_RELATION:"Föreslagen relation", EXPLICIT_DOCUMENT_LINK:"Uttrycklig dokumentlänk", INFERRED_CODE_RELATION:"Härledd kodrelation", DECLARED_RELATION:"Granskad deklaration", REJECTED:"Avvisat påstående", SUPPORTS: "Stöd", CONTRADICTS: "Motsägelse", INTERPRETATION: "Tolkning",
            CONTEXT_PENDING: "Sidkontext kontrolleras i bakgrunden", SOURCE_BOUND: "Källbundet citat", PROPOSED: "Föreslagen tolkning", STALE: "Källan har ändrats", UNAVAILABLE: "Källan saknas"}
        return labels[value] || String(value || "Okänt")
    }


    property bool ocrBusy:false
    property int ocrGeneration:0
    property string ocrLanguage:""
    function runOcr(){
        if(!root.pageView || root.importBusy || !root.surfaceHost || typeof root.surfaceHost.knowledgeOcr!=="function")return
        root.ocrGeneration=root.viewRevision
        root.ocrBusy=root.surfaceHost.knowledgeOcr(JSON.stringify({source_id:root.pageView.source_id,revision:root.pageView.revision,
            page:Number(root.pageView.page),language:root.ocrLanguage}))
        root.importBusy=root.ocrBusy;root.notice=root.ocrBusy?"Läser sidbildens ord i lokal OCR-worker…":"OCR kunde inte starta."
    }
    property var readerHistory: []
    readonly property bool readerAvailable:!!root.surfaceHost && typeof root.surfaceHost.knowledgeReader==="function" && typeof root.surfaceHost.knowledgeReaderPage==="function"
    property var readerProgress: ({read:0,remaining:0,read_pages:[]})
    property var readerMetrics: ({first_text_ms:null,first_image_ms:null,page_change_ms:null,render_ms:null,zoom_ms:null,memory_bytes:null})
    property bool pageTextMode: false
    property string zipPath: ""
    property var zipPreview: ({members:[]})
    property var zipSelected: []

    function readerCall(value) {
        return root.surfaceHost && root.surfaceHost.knowledgeReader
            ? root.parse(root.surfaceHost.knowledgeReader(JSON.stringify(value))) : {status:"UNAVAILABLE"}
    }
    function readerTextOffset(index) {
        var text=String(root.pageView ? root.pageView.text || "":""),units=0,points=0
        while(points<Number(index) && units<text.length){
            var first=text.charCodeAt(units)
            if(first>=0xd800 && first<=0xdbff && units+1<text.length){var second=text.charCodeAt(units+1);if(second>=0xdc00 && second<=0xdfff)units+=1}
            units+=1;points+=1
        }
        return text.slice(0,units).replace(/\r\n/g,"\n").length
    }
    function readerCodepointOffset(units) {
        var text=String(root.pageView ? root.pageView.text || "":""),points=0,displayed=0,cursor=0,limit=Number(units)
        while(displayed<limit && cursor<text.length){
            var first=text.charCodeAt(cursor)
            if(first===13 && cursor+1<text.length && text.charCodeAt(cursor+1)===10){cursor+=2;points+=2;displayed+=1;continue}
            if(first>=0xd800 && first<=0xdbff && cursor+1<text.length){var second=text.charCodeAt(cursor+1);if(second>=0xdc00 && second<=0xdfff){cursor+=2;displayed+=2;points+=1;continue}}
            cursor+=1;displayed+=1;points+=1
        }
        return points
    }
    function readerPosition() {
        var view=typeof raster.capturePosition==="function" ? raster.capturePosition():{zoom:raster.zoom,x:0,y:0}
        view.page=Number(root.pageView.page)
        view.text_y=Math.max(0,Math.min(1,sourceTextViewport.contentY/Math.max(1,sourceTextViewport.contentHeight-sourceTextViewport.height)))
        view.selection=root.pageView.selection ? Object.assign({},root.pageView.selection):null
        if(view.selection){delete view.selection.rects;delete view.selection.polygons}
        if(root.showingText && sourceText.selectionEnd>sourceText.selectionStart)
            view.selection={start:root.readerCodepointOffset(sourceText.selectionStart),end:root.readerCodepointOffset(sourceText.selectionEnd),quote:sourceText.selectedText}
        if(view.selection && root.pageView.text_layer==="OCR"){
            view.selection.text_layer="OCR";view.selection.ocr_revision=root.pageView.ocr.ocr_revision
        }
        return view
    }
    function rememberReaderView() {
        if (!root.pageView || !root.pageView.revision) return
        var entry={source_id:root.pageView.source_id,revision:root.pageView.revision,page:root.pageView.page,
            position:root.readerPosition(),textMode:root.pageTextMode,node:root.selectedNode,
            source_title:root.pageView.source_title || root.selectionTitle}
        var previous=root.readerHistory[root.readerHistory.length-1]
        if (!previous || JSON.stringify(previous)!==JSON.stringify(entry))
            root.readerHistory=root.readerHistory.slice(-31).concat([entry])
        root.readerCall({op:"state",source_id:entry.source_id,revision:entry.revision,position:entry.position})
    }
    function updateReaderProgress() {
        if (!root.pageView) return
        root.readerProgress=root.readerCall({op:"state",source_id:root.pageView.source_id,revision:root.pageView.revision})
    }
    function markReaderPage() {
        if (!root.pageView) return
        var read=(root.readerProgress.read_pages || []).indexOf(Number(root.pageView.page))<0
        root.readerProgress=root.readerCall({op:"state",source_id:root.pageView.source_id,revision:root.pageView.revision,
            read:{page:Number(root.pageView.page),read:read},position:root.readerPosition()})
    }
    function resumeReader() {
        var position=root.readerProgress.position
        if (!root.pageView || !position) return
        root.requestSourcePageIdentity(root.pageView.source_id,position.page,false,root.pageView.revision,false,position.selection,position)
    }
    function restoreReader(entry) {
        root.viewRevision+=1
        root.queuedPage=null
        root.selectedNode=entry.node || {id:entry.source_id,label:entry.source_title,kind:"SOURCE"}
        root.selectedObject=null;root.selectedHotspot=null
        if(root.surfaceHost && root.surfaceHost.knowledgeDetail)root.selectedDetail=root.parse(root.surfaceHost.knowledgeDetail(entry.source_id))
        root.pageTextMode=!!entry.textMode
        root.requestSourcePageIdentity(entry.source_id,entry.page,false,entry.revision,false,entry.position.selection,entry.position)
    }
    function readerImageReady() {
        if (!root.pageView || !raster.imageReady || !root.pageView.reader_started) return
        var metrics=Object.assign({},root.readerMetrics)
        var elapsed=Date.now()-root.pageView.reader_started
        if (metrics.first_image_ms===null) metrics.first_image_ms=elapsed
        metrics.page_change_ms=elapsed
        root.readerMetrics=metrics
    }
    function selectReaderRegion(selection) {
        if (!root.pageView) return
        root.requestSourcePageIdentity(root.pageView.source_id,root.pageView.page,false,root.pageView.revision,false,selection,null)
    }
    function openPendingWeb() {
        var pending=root.readerCall({op:"pending-web",consume:true})
        if (pending.status==="WEB_PDF_IMPORTED") root.selectNodeRevision(pending.source_id,true,pending.page,pending.revision)
    }
    function requestZip(path) {
        if (!root.surfaceHost || typeof root.surfaceHost.knowledgeReaderAction!=="function") { root.notice="ZIP-urval kräver att programmet startas om.";return false }
        if (root.importBusy) return false
        root.zipPath=String(path);root.zipSelected=[]
        root.importBusy=root.surfaceHost.knowledgeReaderAction(JSON.stringify({op:"zip-list",path:root.zipPath}))
        root.notice=root.importBusy?"Listar ZIP; välj sedan vilka källobjekt som ska importeras.":"ZIP kunde inte öppnas."
        return root.importBusy
    }
    function collectionRequest(request) {
        if (root.importBusy || !root.surfaceHost || !root.surfaceHost.knowledgeReaderAction) return false
        var id = root.collectionOwner + ":" + String(++root.collectionSerial)
        request.request_id = id
        var accepted = root.surfaceHost.knowledgeReaderAction(JSON.stringify(request))
        if (accepted) { root.collectionRequestID = id; root.importBusy = true }
        return accepted
    }
    function studySourceCandidate() {
        if(!root.pageView || root.pageView.text_layer==="OCR")return null
        var position=root.readerPosition(),selection=position.selection || root.pageView.selection
        var quote=selection && selection.quote?selection.quote:String(root.pageView.text || "")
        return {source_id:root.pageView.source_id,revision:root.pageView.revision,page:root.pageView.page,
            quote:quote,start:selection && selection.start!==undefined?selection.start:0,
            end:selection && selection.end!==undefined?selection.end:quote.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g,"_").length}
    }
    function reviewCollection(path) {
        if (root.importBusy) return false
        root.collectionPath = String(path)
        root.collectionSelected = []
        return root.collectionRequest({op:"collection-preview", path:root.collectionPath, selected:[]})
    }
    function collectionCanImport() {
        var selected = root.collectionSelected, reviewed = root.collectionReview.selected || []
        return !root.importBusy && selected.length > 0
            && root.collectionReview.status === "COLLECTION_REVIEW"
            && selected.length === reviewed.length && selected.every(function(key) { return reviewed.indexOf(key)>=0 })
            && (root.collectionReview.entries || []).filter(function(row) { return row.selected }).every(function(row) { return row.status === "REVIEWED_BYTES" })
    }
    function collectionPartText(row) {
        var actual = (root.collectionReview.results || []).find(function(item) { return item.part_key === row.key })
        return root.collectionBibliographyText(row) + String(row.key || "") + " · " + String(row.observation_type || "UNKNOWN")
            + "\n" + String(row.file || "Enbart referens") + " · " + String(row.status || "UNKNOWN")
            + "\nUrsprung: " + String(row.origin || "okänt")
            + "\nUppgiven ägare: " + String(row.owner || "okänd")
            + " · licens: " + String(row.license || "okänd")
            + "\nUppgiven åtkomst: " + String(row.access || "okänd")
            + " · metod: " + String(row.collection_method || "okänd")
            + (row.reason ? "\n" + root.reasonLabel(row.reason) : "")
            + (actual ? "\nUtfall: " + String(actual.status) + (actual.reason ? " · " + root.reasonLabel(actual.reason) : "") : "")
    }
    function collectionPartResult(row) {
        return (root.collectionReview.results || []).find(function(item) { return item.part_key === row.key }) || {}
    }
    function collectionBibliographyText(row) {
        var book = row.bibliography
        if (!book) return ""
        var access = {OPEN:"Öppet",AUTH_REQUIRED:"Behörighetsberoende",UNKNOWN:"Okänd åtkomst"}
        return String(book.title) + " · " + (book.authors || []).join(", ")
            + (book.year ? " · " + String(book.year) : "")
            + (book.identifier ? "\n" + String(book.identifier) : "")
            + ((book.course_refs || []).length ? "\nKursreferenser: " + book.course_refs.join("; ") : "")
            + "\n" + String(access[book.access_mode] || access.UNKNOWN) + " (uppgivet; inte verifierad rättighet)\n"
    }
    function openCollectionReading(entry) {
        var reading = entry.retained_reading
        if (!reading || !reading.available) return false
        var state = root.readerCall({op:"state",source_id:reading.source_id,revision:reading.source_revision})
        if (state.status !== "READER_STATE") { root.notice=root.reasonLabel(state.reason); return false }
        root.collectionReadingContext = {source_id:reading.source_id,revision:reading.source_revision,
            older:!reading.matches_latest_metadata,provenance:reading.provenance}
        collectionCatalogDialog.close()
        var position = state.position || {}
        root.selectNodeRevision(reading.source_id,true,Number(position.page || 1),reading.source_revision,position)
        return true
    }
    function collectionCoverage(report) {
        var rows = [], counts = report.coverage_by_type || {}
        for (var kind in counts) {
            var value = counts[kind]
            rows.push(kind + ": " + value.declared + " angivna, " + value.selected + " valda, "
                + Number(value.indexed_parts || 0) + " indexerade")
        }
        return rows.join("\n")
    }
    function importZip() {
        if (!root.zipSelected.length || !root.surfaceHost || !root.surfaceHost.knowledgeReaderAction) return
        root.importBusy=root.surfaceHost.knowledgeReaderAction(JSON.stringify({op:"zip-import",path:root.zipPath,
            selected:root.zipSelected,digest:root.zipPreview.archive_digest}))
        root.notice=root.importBusy?"Importerar valda ZIP-medlemmar som separata källobjekt…":"ZIP-importen kunde inte starta."
    }

    onPageViewChanged:{
        if(raster && typeof raster.selectionRects!=="undefined")raster.selectionRects=root.pageView && root.pageView.selection
            ? (root.pageView.selection.rects || (root.pageView.selection.rect ? [root.pageView.selection.rect]:[])):[]
    }

    property var comparisonResult: ({})
    property var comparisonPending: null
    property int comparisonSerial: 0
    property bool comparisonBusy: false
    property var derivationRows: []
    property var derivationSelected: null
    property var derivationSource: null
    property var derivationInputs: []
    property var derivationCitations: []
    property string derivationRecord: ""
    property string derivationPrevious: ""
    property string derivationNotice: ""
    property string derivationExport: ""
    property bool derivationExportWaiting: false
    readonly property var derivationKinds: ["RAW_NOTE", "INTERPRETATION", "GUIDANCE", "DECISION", "SUMMARY", "CONCLUSION"]

    function derivationLabel(kind) {
        var names = {RAW_NOTE: "Råanteckning", INTERPRETATION: "Bearbetad tolkning", GUIDANCE: "Aktuell vägledning",
            DECISION: "Beslut", SUMMARY: "Sammanfattning", CONCLUSION: "Slutsats"}
        return names[kind] || String(kind || "")
    }

    function compareCitation(citation) {
        if(citation && (citation.text_layer==="OCR" || citation.ocr_revision)){
            root.notice="OCR-citat kan inte användas som originalcitat i jämförelsen. Öppna originalets källsida först.";return false
        }
        if (!citation || !citation.revision || !root.surfaceHost || !root.surfaceHost.knowledgeCompare || root.comparisonBusy) return false
        var request = {source_id: String(citation.source_id), page: Number(citation.page || 1),
            revision: String(citation.revision), quote: String(citation.quote || citation.text || "").slice(0, 2000),
            expected_current: root.currentSourceRevision(citation.source_id), request_id: "comparison-" + (++root.comparisonSerial)}
        root.comparisonPending = request
        root.comparisonResult = {}
        root.comparisonBusy = root.surfaceHost.knowledgeCompare(JSON.stringify(request))
        if (!root.comparisonBusy) {
            root.comparisonPending = null
            root.notice = "Jämförelsen kunde inte starta."
            return false
        }
        comparisonDialog.open()
        return true
    }

    function checkComparison() {
        var value = root.comparisonResult
        if (!value.current_revision || !value.source_id) return
        if (root.currentSourceRevision(value.source_id) !== String(value.current_revision)) {
            root.comparisonResult = {status: "ERROR", reason: "Aktuell källa har ändrats. Öppna jämförelsen igen."}
            root.comparisonPending = null
            root.comparisonBusy = false
            ++root.comparisonSerial
        }
    }

    function refreshDerivations() {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDerivation) return false
        var value = root.parse(root.surfaceHost.knowledgeDerivation(JSON.stringify({op: "list"})))
        if (value.status !== "DERIVATIONS") { root.derivationNotice = String(value.reason || "Anteckningarna kunde inte läsas."); return false }
        value.revisions=(value.revisions || []).filter(function(row){return !String(row.text || "").startsWith('{"schema":"gg.document-field.v1","proposal":')})
        root.derivationRows = (value.revisions || []).filter(function(row){return row.kind!=="RELATION_CLAIM"})
        return true
    }

    function openDerivations() {
        root.derivationNotice = ""
        root.derivationExport = ""
        root.derivationExportWaiting = false
        root.derivationSource = root.pageView && root.pageView.text_layer!=="OCR" ? {source_id: root.pageView.source_id, page: root.pageView.page, revision: root.pageView.revision} : null
        root.newDerivation(false, false)
        if(root.pageView && root.pageView.text_layer==="OCR")root.derivationNotice="OCR är maskinläst text och stöds inte som originalcitat här. En råanteckning kan sparas utan citat; originalet är bevarat."
        if (!root.refreshDerivations()) return false
        derivationDialog.open()
        return true
    }

    function newDerivation(revise, derive) {
        var selected = root.derivationSelected
        root.derivationRecord = revise && selected ? String(selected.record_id) : ""
        root.derivationPrevious = revise && selected ? String(selected.id) : ""
        root.derivationInputs = derive && selected ? [String(selected.id)] : revise && selected ? selected.inputs : []
        root.derivationCitations = revise && selected ? selected.citations.slice() : []
        noteKind.currentIndex = revise && selected ? root.derivationKinds.indexOf(selected.kind) : 0
        noteBody.text = revise && selected ? String(selected.text) : ""
        noteQuote.text = ""
        if (revise && selected && selected.citations && selected.citations.length) {
            root.derivationSource = selected.citations[0]
            noteQuote.text = String(selected.citations[0].quote || "")
        }
        if (revise && selected && selected.actor) noteActor.text = String(selected.actor.label)
        root.derivationNotice = revise ? "Ny revision bevarar äldre beslut och anteckningar."
            : derive ? "Separat anteckning med den valda revisionen som underlag." : ""
    }

    function saveDerivation() {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDerivation) return false
        var citations = []
        if (noteQuote.text.trim().length && root.derivationSource) citations.push({
            source_id: root.derivationSource.source_id, page: Number(root.derivationSource.page),
            revision: root.derivationSource.revision, quote: noteQuote.text})
        citations = citations.concat(root.derivationCitations.slice(1))
        var payload = {kind: root.derivationKinds[noteKind.currentIndex], text: noteBody.text,
            actor: {id: "human:local", kind: "HUMAN", label: noteActor.text}, citations: citations,
            inputs: root.derivationInputs, record_id: root.derivationRecord, previous_id: root.derivationPrevious}
        var result = root.parse(root.surfaceHost.knowledgeDerivation(JSON.stringify({op: "save", payload: payload})))
        if (result.status !== "DERIVATION_ADDED") { root.derivationNotice = String(result.reason || "Revisionen kunde inte sparas."); return false }
        root.derivationSelected = result.revision
        root.derivationRecord = String(result.revision.record_id)
        root.derivationPrevious = String(result.revision.id)
        root.derivationCitations = result.revision.citations || []
        root.derivationNotice = "Revision sparad. Tidigare revisioner finns kvar."
        root.refreshDerivations()
        return true
    }

    function exportDerivations() {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDerivation) return false
        var result = root.parse(root.surfaceHost.knowledgeDerivation(JSON.stringify({op: "export"})))
        if (result.reason === "CONTEXT_CHECK_PENDING") {
            root.derivationExportWaiting = true
            root.derivationNotice = "Kontrollerar sidkontext i bakgrunden före export…"
            return true
        }
        root.derivationExportWaiting = false
        if (result.status !== "PROVENANCE_EXPORTED") { root.derivationNotice = String(result.reason || "Exporten kunde inte skapas."); return false }
        root.derivationExport = JSON.stringify(result.bundle, null, 2)
        return true
    }


    property var graphCandidates: []
    property var graphClaims: []
    property var graphDraft: null
    property var graphDraftCitations: []
    property bool graphKeepSubject: false
    property bool graphKeepTarget: false
    property bool graphKeepSupport: false
    property string graphLegacyId: ""
    property string graphNotice: ""
    property string graphExport: ""
    property bool graphExportWaiting: false
    property bool graphRebuildBusy: false
    readonly property var graphProvenances: ["PROPOSED_RELATION", "EXPLICIT_DOCUMENT_LINK", "INFERRED_CODE_RELATION"]

    function graphCall(value) {
        return root.surfaceHost && root.surfaceHost.knowledgeGraph
            ? root.parse(root.surfaceHost.knowledgeGraph(JSON.stringify(value))) : {status:"ERROR",reason:"Grafstödet saknas."}
    }
    function graphLabel(value) {
        return ({PROPOSED_RELATION:"Föreslagen relation",EXPLICIT_DOCUMENT_LINK:"Uttrycklig dokumentlänk",
            INFERRED_CODE_RELATION:"Härledd kodrelation",PROPOSED:"Föreslagen",REVIEWED:"Granskad deklaration",REJECTED:"Avvisad"})[value] || String(value)
    }
    function graphSourceLabels() {
        return root.graphCandidates.map(function(row) {return row.title+" · "+row.origin})
    }
    function refreshGraphClaims() {
        var result=root.graphCall({op:"claims"})
        if(result.status!=="GRAPH_CLAIMS"){root.graphNotice=String(result.reason || "Grafpåståendena kunde inte läsas.");return false}
        root.graphClaims=result.revisions || []
        return true
    }
    function openGraphAnchor(anchor) {
        var generation=root.viewRevision
        var result=root.graphCall({op:"open",anchor:anchor})
        if(generation!==root.viewRevision)return false
        if(result.status!=="GRAPH_ANCHOR_VERIFIED"){root.notice=String(result.reason || "Grafankaret kunde inte verifieras.");return false}
        var verified=result.anchor
        root.selectNodeIdentity(verified.source_id,true,verified.page,verified.revision,verified.source_id,false,verified.selection || null)
        return true
    }
    function selectGraphNode(node) {
        if(node.anchor)return root.openGraphAnchor(node.anchor)
        if(node.kind==="SOURCE" || node.kind==="OBJECT"){
            root.notice="Grafnoden saknar ett sparat ankare. Uppdatera grafen före öppning."
            return false
        }
        root.selectNode(node.id)
        return true
    }
    function openGraphSupport(citation) {
        var result=root.graphCall({op:"support",citation:citation})
        if(result.status!=="GRAPH_ANCHOR"){root.graphNotice=String(result.reason || "Källstödet kunde inte öppnas.");return false}
        graphReviewDialog.close();return root.openGraphAnchor(result.anchor)
    }
    function editGraphClaim(claim) {
        root.graphDraft=claim && claim.kind==="RELATION_CLAIM" ? claim : null
        root.graphDraftCitations=claim && claim.citations ? claim.citations.slice() : []
        root.graphLegacyId=claim && claim.relation ? String(claim.relation.legacy_relation_id || "") : claim ? String(claim.id || "") : ""
        var relation=root.graphDraft ? root.graphDraft.relation : null
        root.graphKeepSubject=!!relation;root.graphKeepTarget=!!relation;root.graphKeepSupport=root.graphDraftCitations.length>0
        graphType.currentIndex=relation?Math.max(0,root.graphProvenances.indexOf(relation.provenance)):0
        graphReview.currentIndex=relation?Math.max(0,["PROPOSED","REVIEWED","REJECTED"].indexOf(relation.review)):0
        graphText.text=claim?String(claim.text || claim.claim || ""):""
        graphPredicate.text=relation?String(relation.predicate):"REFERENCES"
        graphLink.text=relation?String(relation.link || ""):""
        graphSubjectFile.text=relation?String(relation.subject.file || ""):""
        graphTargetFile.text=relation?String(relation.target.file || ""):""
        graphLine.value=relation?Number(relation.line || 1):1
        graphReviewNote.text=relation?String(relation.review_note || ""):""
        graphActor.text=claim && claim.actor?String(claim.actor.label):"Användaren"
        graphQuote.text=root.graphDraftCitations.length?String(root.graphDraftCitations[0].quote):""
        var selected=claim && claim.citations && claim.citations.length?claim.citations[0].source_id
            :root.pageView?root.pageView.source_id:""
        var index=root.graphCandidates.findIndex(function(row){return row.anchor.source_id===selected})
        graphSubject.currentIndex=Math.max(0,index);graphSupport.currentIndex=Math.max(0,index)
        graphTarget.currentIndex=root.graphCandidates.length>1?(Math.max(0,index)===0?1:0):0
        graphSupportPage.value=root.graphDraftCitations.length?Number(root.graphDraftCitations[0].page):root.pageView?Number(root.pageView.page):1
    }
    function openGraphReview(claim) {
        var result=root.graphCall({op:"candidates"})
        if(result.status!=="GRAPH_CANDIDATES"){root.notice=String(result.reason || "Källorna kunde inte läsas.");return false}
        root.graphCandidates=result.candidates || []
        root.graphNotice="";root.graphExport="";root.graphExportWaiting=false
        root.editGraphClaim(claim || null)
        root.refreshGraphClaims();graphReviewDialog.open();return true
    }
    function graphEndpoint(which) {
        var combo=which==="subject"?graphSubject:graphTarget
        var keep=which==="subject"?root.graphKeepSubject:root.graphKeepTarget
        var base=keep && root.graphDraft?root.graphDraft.relation[which]:(root.graphCandidates[combo.currentIndex] || {}).anchor
        if(!base)return null
        var file=root.graphProvenances[graphType.currentIndex]==="INFERRED_CODE_RELATION"
            ?(which==="subject"?graphSubjectFile.text:graphTargetFile.text):""
        var result=root.graphCall({op:"anchor",source_id:base.source_id,revision:base.revision,page:base.page,file:file})
        return result.status==="GRAPH_ANCHOR"?result.anchor:null
    }
    function saveGraphClaim() {
        var subject=root.graphEndpoint("subject"),target=root.graphEndpoint("target")
        if(!subject || !target){root.graphNotice="Välj två exakta källobjekt. För kod krävs filernas sökvägar i samma källkarta.";return false}
        var support=root.graphKeepSupport && root.graphDraftCitations.length?root.graphDraftCitations[0]
            :(root.graphCandidates[graphSupport.currentIndex] || {}).anchor
        if(!support){root.graphNotice="Välj eget källstöd för påståendet.";return false}
        var citation={source_id:support.source_id,revision:support.revision,
            page:root.graphKeepSupport?Number(support.page):Number(graphSupportPage.value),quote:graphQuote.text}
        var relation={subject:subject,target:target,provenance:root.graphProvenances[graphType.currentIndex],
            predicate:graphPredicate.text,review:["PROPOSED","REVIEWED","REJECTED"][graphReview.currentIndex],review_note:graphReviewNote.text}
        if(relation.provenance==="EXPLICIT_DOCUMENT_LINK")relation.link=graphLink.text
        if(relation.provenance==="INFERRED_CODE_RELATION")relation.line=Number(graphLine.value)
        if(root.graphLegacyId)relation.legacy_relation_id=root.graphLegacyId
        var payload={kind:"RELATION_CLAIM",text:graphText.text,actor:{id:"human:local",label:graphActor.text,kind:"HUMAN"},
            citations:[citation].concat(root.graphDraftCitations.slice(1)),inputs:[],relation:relation}
        if(root.graphDraft){payload.record_id=root.graphDraft.record_id;payload.previous_id=root.graphDraft.id}
        var result=root.graphCall({op:"save",payload:payload})
        if(result.status!=="DERIVATION_ADDED"){root.graphNotice=String(result.reason || "Grafpåståendet kunde inte sparas.");return false}
        root.graphDraft=result.revision;root.graphDraftCitations=result.revision.citations
        root.graphKeepSubject=true;root.graphKeepTarget=true;root.graphKeepSupport=true
        root.graphNotice="Revision sparad. Tidigare påstående och dess egna källor finns kvar."
        root.refreshGraphClaims();return true
    }
    function rebuildGraph() {
        if(!root.surfaceHost || !root.surfaceHost.knowledgeGraphRebuild || root.graphRebuildBusy)return false
        root.graphRebuildBusy=root.surfaceHost.knowledgeGraphRebuild()
        root.graphNotice=root.graphRebuildBusy?"Bygger om det lokala indexet…":"Ombyggnaden kunde inte starta."
        return root.graphRebuildBusy
    }
    function exportGraph() {
        var value=root.graphCall({op:"export"})
        if(value.reason==="CONTEXT_CHECK_PENDING"){root.graphExportWaiting=true;root.graphNotice="Kontrollerar källkontext före export…";return true}
        root.graphExportWaiting=false
        if(value.status!=="PROVENANCE_EXPORTED"){root.graphNotice=String(value.reason || "Exporten kunde inte skapas.");return false}
        root.graphExport=JSON.stringify(value.bundle,null,2);return true
    }


    property var fieldRows: []
    property var fieldDraft: null
    property var fieldPage: null
    property var fieldLabelSpan: null
    property var fieldValueSpan: null
    property var fieldAssessment: null
    property bool fieldBusy: false
    property string fieldRequest: ""
    property string fieldNotice: ""
    function fieldStatus(value) {
        var labels={SOURCE_BOUND:"Exakt källbundet",CURRENT:"Aktuell källa",STALE:"Ändrad källa/OCR",UNAVAILABLE:"Källan saknas",MATCH:"Stämmer",MISMATCH:"Stämmer inte",UNKNOWN:"Okänt",NOT_SUPPLIED:"Inget föreslaget värde",PARSED:"Tolkat",INVALID:"Ogiltigt",AMBIGUOUS:"Tvetydigt"}
        return labels[value] || String(value || "Okänt")
    }
    function refreshFields() {
        if(!root.surfaceHost || typeof root.surfaceHost.knowledgeFields!=="function")return false
        var value=root.parse(root.surfaceHost.knowledgeFields(JSON.stringify({op:"list"})))
        if(value.status!=="DOCUMENT_FIELDS"){root.fieldNotice=String(value.reason || "Fälten kunde inte läsas.");return false}
        root.fieldRows=value.revisions || [];return true
    }
    function openFields() {
        root.fieldNotice="";root.fieldDraft=null;root.fieldAssessment=null
        var next=root.pageView?{source_id:root.pageView.source_id,revision:root.pageView.revision,page:Number(root.pageView.page),text_layer:root.pageView.text_layer || "ORIGINAL",ocr_revision:root.pageView.ocr?root.pageView.ocr.ocr_revision:""}:null
        if(JSON.stringify(next)!==JSON.stringify(root.fieldPage)){root.fieldLabelSpan=null;root.fieldValueSpan=null}
        root.fieldPage=next
        if(!root.refreshFields())return false
        fieldDialog.open();return true
    }
    function fieldCapture(part) {
        if(!root.pageView || !root.showingText || sourceText.selectionEnd<=sourceText.selectionStart){root.fieldNotice="Markera etiketten eller värdet i originalets textvy först.";return false}
        var span={start:root.readerCodepointOffset(sourceText.selectionStart),end:root.readerCodepointOffset(sourceText.selectionEnd),quote:sourceText.selectedText}
        var next={source_id:root.pageView.source_id,revision:root.pageView.revision,page:Number(root.pageView.page),text_layer:root.pageView.text_layer || "ORIGINAL",ocr_revision:root.pageView.ocr?root.pageView.ocr.ocr_revision:""}
        if(JSON.stringify(next)!==JSON.stringify(root.fieldPage)){root.fieldLabelSpan=null;root.fieldValueSpan=null}
        root.fieldPage=next
        if(part==="label"){root.fieldLabelSpan=span;fieldLabel.text=span.quote}else{root.fieldValueSpan=span;fieldValue.text=span.quote}
        root.fieldDraft=null;root.fieldAssessment=null;root.fieldNotice="Markering sparad med exakt textposition.";return true
    }
    function fieldProposal() {
        if(!root.fieldPage || !root.fieldLabelSpan || !root.fieldValueSpan){root.fieldNotice="Välj en etikett och ett värde på samma öppnade källsida.";return null}
        var proposal=Object.assign({},root.fieldPage)
        proposal.label_span=root.fieldLabelSpan;proposal.value_span=root.fieldValueSpan;proposal.row_label=fieldLabel.text
        proposal.kind=["TEXT","AMOUNT","CURRENCY","DATE"][fieldKind.currentIndex]
        proposal.locale=["","sv-SE","en-US"][fieldLocale.currentIndex]
        proposal.normalized=fieldNormalized.text.length?fieldNormalized.text:null
        return proposal
    }
    function fieldSend(op) {
        if(root.fieldBusy || !root.surfaceHost || typeof root.surfaceHost.knowledgeFieldAction!=="function")return false
        var proposal=root.fieldProposal();if(!proposal)return false
        root.fieldRequest=String(Date.now())+":"+String(root.viewRevision)
        var request={op:op,proposal:proposal,request_id:root.fieldRequest}
        if(op==="save"){
            request.payload={proposal:proposal,actor:{id:"human:local",label:"Användaren",kind:"HUMAN"}}
            if(root.fieldDraft){request.payload.record_id=root.fieldDraft.record_id;request.payload.previous_id=root.fieldDraft.id}
        }
        root.fieldBusy=root.surfaceHost.knowledgeFieldAction(JSON.stringify(request))
        root.fieldNotice=root.fieldBusy?"Kontrollerar exakt källa och radkoppling…":"Källarbetaren är upptagen.";return root.fieldBusy
    }
    function editField(row) {
        var p=row.proposal;root.fieldDraft=row;root.fieldPage={source_id:p.source_id,revision:p.revision,page:p.page,text_layer:p.text_layer,ocr_revision:p.ocr_revision}
        root.fieldLabelSpan=p.label_span;root.fieldValueSpan=p.value_span;root.fieldAssessment=row.assessment
        fieldLabel.text=p.row_label;fieldValue.text=p.value_span.quote;fieldNormalized.text=p.normalized || ""
        fieldKind.currentIndex=["TEXT","AMOUNT","CURRENCY","DATE"].indexOf(p.kind)
        fieldLocale.currentIndex=["","sv-SE","en-US"].indexOf(p.locale)
        root.fieldNotice="Vald sparad revision; kontrollera källan eller spara en ny revision."
    }
    function openFieldPart(part) {
        if(root.fieldBusy || !root.surfaceHost)return false
        var proposal=root.fieldProposal();if(!proposal)return false
        fieldDialog.close()
        var selection=proposal[part+"_span"]
        if(proposal.text_layer==="OCR")selection=Object.assign({},selection,{text_layer:"OCR",ocr_revision:proposal.ocr_revision})
        root.requestSourcePageIdentity(proposal.source_id,proposal.page,false,proposal.revision,false,selection,null)
        return true
    }

    function buildCodeMap(path) {
        if (root.importBusy || !root.surfaceHost || !root.surfaceHost.knowledgeCodeMap) return false
        if (!root.surfaceHost.knowledgeCodeMap(String(path))) return false
        root.importBusy = true
        root.notice = "Läser kodstruktur i bakgrunden…"
        return true
    }

    function reasonLabel(reason) {
        var labels = {
            FILE_FORMAT_MISMATCH:"Filens bytes stämmer inte med filändelsen. Ingen läsare valdes.",
            INVALID_JSON_FORMAT:"Filen är text men kunde inte tolkas som giltig JSON.",
            SOURCE_SPAN_INVALID:"Textregionen ligger utanför den sparade källsidan.",
            SOURCE_SPAN_MISMATCH:"Citatet matchar inte texten på den sparade källsidan.",
            SOURCE_SPAN_RENDER_MISMATCH:"Textregionen kunde inte kopplas säkert till originalets sidbild.",
            SOURCE_REGION_INVALID:"Bildregionen behöver ligga inom originalets sida.",
            SOURCE_REGION_REQUIRES_PAGE_GEOMETRY:"Den här textfilen saknar en ursprunglig sidlayout.",
            TEXT_PAGE_LIMIT:"Textfilen har fler sidor än importens sidtak; ingen del importerades.",
            ZIP_UNREADABLE:"ZIP-arkivet kunde inte läsas.",
            ZIP_FEATURE_UNSUPPORTED:"ZIP-arkivets version eller funktion stöds inte.",
            ZIP_MEMBER_NAME_INVALID:"Ett filnamn i ZIP-arkivet har ogiltig teckenkodning.",
            ZIP_SIZE_LIMIT:"ZIP-arkivet är större än 64 MiB eller saknar innehåll.",
            ZIP_DIRECTORY_RESOURCE_LIMIT:"ZIP-innehållets lista överskrider gränsen 256 poster / 512 KiB, eller formatet stöds inte.",
            ZIP_ENTRY_LIMIT:"ZIP-arkivet innehåller fler än 256 poster.",
            ZIP_MEMBER_RESOURCE_LIMIT:"Filen överskrider storleks- eller expansionsgränsen.",
            ZIP_EXPANDED_LIMIT:"Urvalet överskrider 128 MiB utpackat material.",
            ZIP_UNSAFE_OR_DUPLICATE_MEMBER:"Filnamnet är osäkert eller förekommer flera gånger.",
            ZIP_ENCRYPTED_MEMBER:"Krypterade ZIP-medlemmar kan inte importeras.",
            ZIP_COMPRESSION_UNSUPPORTED:"Den här ZIP-komprimeringen stöds inte. Använd lagrat eller Deflate.",
            ZIP_CHANGED_SINCE_SELECTION:"ZIP-arkivet ändrades. Lista innehållet och välj filer igen.",
            ZIP_UNSUPPORTED_SELECTION:"Urvalet innehåller en fil som inte kan importeras.",
            WEB_PDF_DOWNLOAD_FAILED:"PDF-länken kunde inte hämtas fullständigt. Försök igen i WEB.",
            WEB_DOWNLOAD_NOT_PDF:"Den hämtade filen är inte en PDF.",
            WEB_PDF_IMPORT_FAILED:"Den hämtade PDF-filen kunde inte importeras.",
            OCR_ENGINE_UNAVAILABLE:"Lokal Windows OCR finns inte tillgänglig på den här datorn.",
            OCR_ENGINE_ERROR:"OCR-motorn kunde inte läsa sidan. Originalet är bevarat.",
            OCR_SOURCE_CHANGED:"Källan importerades om medan OCR kördes. Det sena resultatet sparades inte.",
            OCR_NATIVE_TEXT_PRESERVED:"Sidan har redan originaltext; den bevaras och ersätts inte av OCR.",
            OCR_CANCELLED:"OCR avbröts. Original och tidigare OCR-resultat är bevarade.",
            OCR_TIMEOUT:"OCR tog för lång tid och stoppades utan nytt sökresultat.",
            OCR_RASTER_LIMIT:"Sidbilden är större än OCR-gränsen 8 miljoner pixlar eller motorns bildmått.",
            OCR_RASTER_CHANGED:"Sidbilden skiljer sig från den OCR-lästa bilden. Läs sidan med OCR igen.",
            INVALID_PDF: "PDF-filen kunde inte läsas.",
            PDF_PASSWORD_REQUIRED: "PDF-filen är lösenordsskyddad.",
            PDF_PAGE_LIMIT: "PDF-filen har fler sidor än importgränsen.",
            PDF_TIMEOUT: "PDF-läsningen tog för lång tid.",
            PDF_WORKER_FAILED: "PDF-läsningen avbröts.",
            FILE_SIZE_LIMIT: "Filen är större än importgränsen.",
            TEXT_CHARACTER_LIMIT: "Texten är större än importgränsen.",
            SOURCE_EMPTY: "Filen innehåller inget läsbart material.",
            INVALID_IMAGE: "Bilden kunde inte läsas.",
            IMAGE_PIXEL_LIMIT: "Bilden är större än importgränsen.",
            TEXT_MUST_BE_UTF8: "Textfilen behöver vara sparad som UTF-8.",
            BINARY_TEXT_NOT_ALLOWED: "Filen är inte en textfil.",
            UNSUPPORTED_FILE_TYPE: "Filtypen stöds inte.",
            CODE_MAP_DIRECTORY_READ_FAILED: "Mappen kunde inte läsas fullständigt. Ingen ny kodkarta importerades.",
            NO_SUPPORTED_FILES: "Inga filer av en typ som stöds hittades.",
            SOURCE_REVISION_NOT_FOUND: "Den sparade källrevisionen saknas.",
            SELECT_ONE_TO_32_FILES: "Välj högst 32 filer åt gången."
        }
        return labels[String(reason || "")] || String(reason || "Filen kunde inte läsas.")
    }

    function importFormatLabel(info) {
        if (!info) return ""
        var states = {NOT_RUN:"inte körd", REJECTED_BEFORE_IMPORT:"avvisad före import",
            PARSED:"tolkad", FAILED:"kunde inte tolkas", NOT_RECORDED:"inte tidigare registrerad",
            RECEIPT_DAMAGED:"sparat formatkvitto skadat",
            DIRECTORY_PARSED_MEMBERS_NOT_READ:"innehållsförteckning läst, medlemmar olästa"}
        return "Filändelse: " + String(info.declared_extension || "saknas")
            + " · byteformat: " + String(info.identified_format || "UNKNOWN")
            + " · läsare: " + String(info.reader || "NONE")
            + " · tolkning: " + (states[info.parse_status] || String(info.parse_status || "okänd"))
    }

    function currentSourceRevision(sourceId, knownDetail) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDetail) return ""
        var current = knownDetail && knownDetail.node && String(knownDetail.node.id) === String(sourceId)
            ? knownDetail : parse(root.surfaceHost.knowledgeDetail(String(sourceId)))
        return current.node && String(current.node.id) === String(sourceId)
            ? String(current.node.revision || "") : ""
    }

    function invalidatePage() {
        root.pageView = null
        root.notice = "Källan har ändrats eller kunde inte kontrolleras. Öppna källsidan igen för att läsa aktuell version."
    }

    function applySnapshot(result) {
        if(graphReviewDialog.visible){root.refreshGraphClaims();if(root.graphExportWaiting)root.exportGraph()}
        root.checkComparison()
        if (derivationDialog.visible) {
            root.refreshDerivations()
            if (root.derivationExportWaiting) root.exportDerivations()
        }
        root.payload = result
        if (root.selectedObject)
            root.selectedObject = root.lookupObject(root.selectedObject.key)
        if (root.selectedNode && root.selectedNode.id && root.surfaceHost && root.surfaceHost.knowledgeDetail) {
            var currentDetail = parse(root.surfaceHost.knowledgeDetail(String(root.selectedNode.id)))
            root.selectedDetail = currentDetail.status === "ERROR" ? {passages: [], relations: []} : currentDetail
        }
        if (root.pageView && !root.pageView.pinned_revision) {
            var currentRevision = root.currentSourceRevision(root.pageView.source_id, currentDetail)
            if (!currentRevision || currentRevision !== String(root.pageView.revision || "")) root.invalidatePage()
        }
        if (root.scene && root.scene.id && !root.livingPreset) {
            // Revalidate the displayed scene only. Library summaries do not
            // carry page revisions and a quote can survive a context edit.
            if (root.surfaceHost && root.surfaceHost.knowledgeScene) {
                var checked = parse(root.surfaceHost.knowledgeScene(String(root.scene.id)))
                if (checked.status === "SCENE_READY" && checked.scene) {
                    // A library refresh is not a new playback session. Keep
                    // the current state when the validated scene is identical.
                    if (JSON.stringify(root.scene) !== JSON.stringify(checked.scene)) root.scene = checked.scene
                } else {
                    var missing = {}
                    for (var field in root.scene) missing[field] = root.scene[field]
                    missing.stale = true
                    missing.notice = "Den sparade vyn behöver kontrolleras innan den används."
                    root.scene = missing
                }
            } else {
                var scenes = result.scenes || []
                for (var i = 0; i < scenes.length; ++i) {
                    if (String(scenes[i].id) !== String(root.scene.id) || !scenes[i].stale) continue
                var updated = {}
                for (var key in root.scene) updated[key] = root.scene[key]
                updated.stale = true
                updated.notice = scenes[i].notice || "Källorna har ändrats. Hänvisningarna behöver kontrolleras på nytt."
                root.scene = updated
                }
            }
        }
        graph.requestPaint()
    }

    function refresh() {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeSnapshot) return
        var result = parse(root.surfaceHost.knowledgeSnapshot(root.searchQuery, root.filterKind))
        if (result.status === "ERROR") {
            root.notice = String(result.message || result.reason || "Materialet kunde inte läsas.")
            return
        }
        root.applySnapshot(result)
    }

    function loadScene(value) {
        if (!value || !value.image_url) return false
        var url = String(value.image_url)
        if (/^https?:/i.test(url) || /^data:/i.test(url)) {
            root.notice = "Välj en lokal bild för den här vyn."
            return false
        }
        root.scene = value
        root.viewRevision += 1
        root.queuedPage = null
        root.pageView = null
        root.selectedHotspot = null
        root.selectedNode = null
        root.selectedObject = null
        root.selectedDetail = {passages: []}
        root.mode = "BILD"
        root.notice = value.stale || value.source_changed
            ? String(value.notice || "Källorna har ändrats. Uppdatera den visuella förklaringen innan den används.") : ""
        raster.resetView()
        return true
    }

    function openScene(id) {
        var target = root.sceneForId(id)
        if (target && root.loadScene(target)) {
            root.objectHistory = []
            if (!root.sceneStale && target.object_key) root.selectedObject = root.lookupObject(target.object_key)
        } else root.notice = "Vyn kunde inte öppnas."
    }

    function showExample() {
        root.objectHistory = []
        root.loadScene(root.exampleScene)
        root.notice = ""
    }

    function sceneForId(id) {
        if (id === root.exampleScene.id) return root.exampleScene
        if (id === root.closeupScene.id) return root.closeupScene
        if (!root.surfaceHost || !root.surfaceHost.knowledgeScene) return null
        var result = root.parse(root.surfaceHost.knowledgeScene(String(id)))
        return result.status === "SCENE_READY" ? result.scene : null
    }

    function importFiles(files) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeImport || root.importBusy) return
        var paths = []
        for (var i = 0; i < files.length; ++i) paths.push(String(files[i]))
        if (!paths.length) return
        var archives=paths.filter(function(path){return /\.zip$/i.test(path)})
        if (archives.length) {
            if (paths.length!==1) { root.notice="Välj ett ZIP separat för att se innehållet före import.";return }
            root.requestZip(paths[0]);return
        }
        root.importBusy = root.surfaceHost.knowledgeImport(JSON.stringify(paths))
        root.notice = root.importBusy ? "Läser ditt material…" : "Importen kunde inte starta."
    }

    function selectNode(id, remember, sourcePage) {
        root.selectNodeRevision(id, remember, sourcePage, "")
    }

    function selectSearchHit(hit) {
        // Copy the queried identity before consulting current detail metadata.
        var sourceId = String(hit.source_id || hit.node_id || "")
        var page = Number(hit.page || 1)
        var revision = String(hit.revision || "")
        if (!sourceId || !isFinite(page) || Math.floor(page) !== page || page < 1) {
            root.notice = "Sökträffens källsida kunde inte identifieras."
            return
        }
        var selection=hit.selection || null
        if(hit.text_layer==="OCR"){
            var ocrRevision=String(hit.ocr_revision || (selection || {}).ocr_revision || "")
            if(!ocrRevision){root.notice="OCR-träffen saknar sparad OCR-revision och kan inte öppnas säkert. Sök igen.";return}
            selection=Object.assign({},selection || {},{text_layer:"OCR",ocr_revision:ocrRevision})
        }
        root.selectNodeIdentity(sourceId, true, page, revision, sourceId, !revision,selection)
    }

    function selectNodeRevision(id, remember, sourcePage, sourceRevision, position) {
        root.selectNodeIdentity(id, remember, sourcePage, sourceRevision, "", false, position && position.selection, position)
    }

    function selectNodeIdentity(id, remember, sourcePage, sourceRevision, capturedSourceId, unverifiedHit, selection, position) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDetail) return
        var generation = root.viewRevision
        var capturedSource = String(capturedSourceId || "")
        var capturedRevision = String(sourceRevision || "")
        var detail = parse(root.surfaceHost.knowledgeDetail(String(id)))
        if (generation !== root.viewRevision) return
        if (detail.node && String(detail.node.id) !== String(id)) {
            root.notice = "Sökträffens källa kunde inte verifieras."
            return
        }
        if (!detail.node) { root.notice = String(detail.message || detail.reason || "Detaljen kunde inte öppnas."); return }
        if (remember !== false) root.rememberReaderView()
        if (remember !== false && root.selectedNode)
            root.navigation = root.navigation.concat([String(root.selectedNode.id)])
        root.selectedNode = detail.node
        root.selectedObject = null
        root.objectHistory = []
        root.viewRevision += 1
        root.queuedPage = null
        root.pageView = null
        root.selectedDetail = detail
        root.selectedHotspot = null
        root.detailsVisible = true
        if (detail.node.kind === "CONCEPT") root.mode = "KARTA"
        if (detail.image_url) loadScene({title: detail.node.label, image_url: detail.image_url, illustrative: false, hotspots: []})
        if (detail.node.kind === "OBJECT" || detail.node.kind === "SOURCE") {
            var sourceId = capturedSource || String(detail.source_id || detail.node.source_id || detail.node.id || "")
            if (sourceId) root.requestSourcePageIdentity(sourceId, Number(sourcePage || 1), false, capturedRevision, unverifiedHit, selection, position)
        }
        graph.requestPaint()
    }

    function selectHotspot(point) {
        root.viewRevision += 1
        root.queuedPage = null
        root.selectedHotspot = point
        root.selectedNode = null
        root.selectedObject = point && point.object_key ? root.lookupObject(point.object_key) : null
        root.selectedDetail = {passages: []}
        root.detailsVisible = true
        if (root.selectedObject) {
            root.showRelations = false
        } else if (point && point.node_id && root.surfaceHost && root.surfaceHost.knowledgeDetail) {
            var result = parse(root.surfaceHost.knowledgeDetail(String(point.node_id)))
            root.selectedDetail = result
        }
    }

    function selectLivingPart(partId) {
        if (root.mode !== "LIVING" || !root.livingAvailable)
            return
        if (partId === "") {
            root.selectHotspot(null)
            root.showRelations = false
            return
        }
        var point = root.scene.hotspots.find(function(item) { return item.id === partId })
        if (point && point.object_key) root.selectHotspot(point)
    }

    function lookupObject(key) {
        if (!key || !root.surfaceHost || !root.surfaceHost.knowledgeObject) return null
        var result = root.parse(root.surfaceHost.knowledgeObject(String(key)))
        return result.status === "OBJECT_READY" ? result.object : null
    }

    function rememberObjectView() {
        var entry = {
            scene: root.scene, mode: root.mode, time: root.sceneTime,
            part: root.selectedHotspot ? root.selectedHotspot.id : "",
            objectKey: root.selectedObject ? root.selectedObject.key : "",
            nodeId: root.selectedNode ? String(root.selectedNode.id) : "",
            page: root.pageView,reader_position:root.pageView ? root.readerPosition():null,reader_text_mode:root.pageTextMode
        }
        root.objectHistory = root.objectHistory.slice(-29).concat([entry])
    }

    function openKnowledgeObject(key) {
        var object = root.lookupObject(key)
        if (!object) {
            root.notice = "Objektet kunde inte läsas."
            return
        }
        root.rememberObjectView()
        root.pageView = null
        var occurrence = (object.occurrences || []).find(function(row) {
            return row.scene_id === root.scene.id && !row.stale
        })
        var point = occurrence && !root.sceneStale && (root.scene.hotspots || []).find(function(item) {
            return item.id === occurrence.part_id && item.object_key === object.key
        })
        if (point && (root.mode === "LIVING" || root.mode === "BILD")) {
            root.focusOccurrence(point, root.mode)
            root.notice = ""
            return
        }
        root.selectHotspot(null)
        root.selectedObject = object
        root.showRelations = false
        root.notice = ""
        if (livingViewer.item) livingViewer.item.selectPart("")
    }

    function focusOccurrence(point, mode) {
        if (mode === "LIVING" && root.livingAvailable) root.mode = "LIVING"
        root.selectHotspot(point)
        if (livingViewer.item && root.mode === "LIVING") livingViewer.item.selectPart(point.id)
        else if (root.mode === "BILD") raster.focusPoint(point.x, point.y, 1.8)
    }

    function followObjectOccurrence(occurrence) {
        if (!root.selectedObject || occurrence.stale) return
        var target = root.sceneForId(occurrence.scene_id)
        var object = root.selectedObject
        var valid = target && !target.stale && !target.source_changed
        var wholeScene = valid && !occurrence.part_id && target.object_key === object.key
        var point = valid && (target.hotspots || []).find(function(item) {
            return item.id === occurrence.part_id && item.object_key === object.key
        })
        if (!point && !wholeScene) {
            root.notice = "Förekomsten behöver kontrolleras innan den kan öppnas."
            return
        }
        root.rememberObjectView()
        if (!root.loadScene(target)) return
        if (point) root.focusOccurrence(point, "LIVING")
        else {
            if (root.livingAvailable) root.mode = "LIVING"
            root.selectedObject = object
            root.detailsVisible = true
        }
    }

    function openObjectSource(sourceId, page, sourceRevision) {
        if (root.pageBusy) return
        root.requestSourcePage(String(sourceId), Number(page), !root.pageView, sourceRevision)
    }

    function livingFallback() {
        if (root.mode !== "LIVING")
            return
        root.showRaster()
        root.notice = "Den levande bilden kunde inte visas. Bildläget är öppet."
    }

    function showRaster() {
        root.mode = "BILD"
        if (root.scene === root.closeupScene && !root.pageView) {
            var point = root.closeupScene.hotspots[0]
            raster.focusPoint(point.x, point.y, 3)
        }
    }

    function openPage(sourceId, page) {
        root.requestSourcePage(sourceId, page, false, "")
    }

    function openPageRevision(sourceId, page, sourceRevision) {
        root.requestSourcePage(sourceId, page, false, sourceRevision)
    }

    function requestSourcePage(sourceId, page, rememberObject, sourceRevision) {
        root.requestSourcePageIdentity(sourceId, page, rememberObject, sourceRevision, false)
    }

    function requestSourcePageIdentity(sourceId, page, rememberObject, sourceRevision, unverifiedHit, selection, position, started) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgePage) return
        var request = {source_id: String(sourceId), page: Number(page || 1), revision: root.viewRevision,
                       rememberObject: !!rememberObject, source_revision: String(sourceRevision || ""),
                       unverified_hit: !!unverifiedHit, selection:selection || null,position:position || null,started:started || Date.now()}
        if (request.source_revision && !root.surfaceHost.knowledgePageRevision) {
            root.notice = "Sparad källrevision kräver att programmet startas om."
            return
        }
        if (root.pageBusy) { root.queuedPage = request; return }
        root.rememberReaderView()
        root.requestedPage = request
        root.pageBusy = root.surfaceHost.knowledgeReaderPage
            ? root.surfaceHost.knowledgeReaderPage(JSON.stringify({source_id:request.source_id,page:request.page,revision:request.source_revision,selection:request.selection}))
            : request.source_revision
            ? root.surfaceHost.knowledgePageRevision(request.source_id, request.page, request.source_revision)
            : root.surfaceHost.knowledgePage(request.source_id, request.page)
        if (!root.pageBusy) root.requestedPage = null
        if (root.pageBusy) root.notice = "Öppnar källsidan…"
    }

    function back() {
        if (root.readerHistory.length && root.pageView && !root.bodySourceOpen) {
            var history=root.readerHistory.slice(),entry=history.pop()
            root.readerHistory=history
            if(root.navigation.length && root.navigation[root.navigation.length-1]===entry.source_id)root.navigation=root.navigation.slice(0,-1)
            root.restoreReader(entry)
            root.readerHistory=history
            return
        }
        if (root.bodySourceOpen) {
            root.showBody()
        } else if (root.objectHistory.length) {
            var history = root.objectHistory.slice()
            var entry = history.pop()
            var scene = entry.scene.id ? root.sceneForId(entry.scene.id) : entry.scene
            if (!scene || !root.loadScene(scene)) return
            root.sceneTime = entry.time
            var point = (scene.hotspots || []).find(function(item) { return item.id === entry.part })
            if (point) root.focusOccurrence(point, entry.mode)
            else if (entry.nodeId) root.selectNodeRevision(entry.nodeId, false, entry.page ? entry.page.page : 1,
                                                         entry.page ? entry.page.pinned_revision : "")
            else {
                root.selectedObject = root.lookupObject(entry.objectKey)
                if (entry.mode === "KARTA" || (entry.mode === "LIVING" && root.livingAvailable)) root.mode = entry.mode
            }
            root.objectHistory = history
            if (entry.page && !entry.nodeId) root.openPageRevision(entry.page.source_id, entry.page.page, entry.page.pinned_revision)
            var restoredRequest=root.queuedPage || root.requestedPage
            if(entry.reader_position && entry.page && restoredRequest && restoredRequest.source_id===entry.page.source_id){restoredRequest.position=entry.reader_position;root.pageTextMode=!!entry.reader_text_mode}
        } else if (root.navigation.length) {
            var previous = root.navigation.slice()
            var target = previous.pop()
            root.navigation = previous
            root.selectNode(target, false)
        } else {
            root.viewRevision += 1
            root.queuedPage = null
            root.pageView = null
            root.selectedNode = null
            root.selectedHotspot = null
            root.selectedObject = null
            root.selectedDetail = {passages: []}
            root.mode = "BILD"
            raster.resetView()
        }
    }

    function showBody() {
        root.viewRevision += 1
        root.queuedPage = null
        root.pageView = null
        root.bodySourceOpen = false
        root.mode = "KROPP"
        root.notice = "Fiktiva övningsfall · originalets källsidor finns vid varje ämne"
    }

    function graphPoint(index) {
        var count = Math.max(1, root.graphNodes.length)
        var angle = index * 2.399963229728653
        var radius = Math.sqrt((index + 0.8) / count)
        return {x: graph.width / 2 + Math.cos(angle) * radius * Math.max(40, graph.width / 2 - 70),
            y: graph.height / 2 + Math.sin(angle) * radius * Math.max(40, graph.height / 2 - 70)}
    }

    function explainSelection() {
        var prompt = "Förklara " + root.selectionTitle + " utifrån mitt importerade kunskapsmaterial. "
            + "Ange dokument och sidnummer. Skilj det som står i källorna från slutsatser och osäkerheter."
        if (!root.selectedNode && root.scene.illustrative) prompt += " Den visade cellbilden är bara ett illustrativt exempel."
        root.requestToChat(prompt)
        root.notice = "Frågan ligger i chatten. Tryck Enter för att skicka."
    }

    function visualizeSelection() {
        root.requestToChat("Skapa en vacker, källgrundad rasterillustration med klickbar navigation för "
            + root.selectionTitle + ". Använd mitt importerade kunskapsmaterial, återanvänd befintliga bilder "
            + "när det går och koppla förklaringar till dokument och sidnummer. Märk illustrativa detaljer tydligt.")
        root.notice = "Frågan ligger i chatten. Tryck Enter för att skicka."
    }

    Component.onCompleted: { refresh();Qt.callLater(root.openPendingWeb) }
    onSurfaceHostChanged: if (surfaceHost) { refresh();Qt.callLater(root.openPendingWeb) }
    onVisibleChanged: {if (visible) refresh();else if(studyPanel)studyPanel.closeAll()}

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onKnowledgeUpdated(raw) {
            var result = root.parse(raw)
            if (result.nodes) root.applySnapshot(result)
        }
        function onKnowledgeImportFinished(raw) {
            var collectionReply = root.parse(raw)
            if(collectionReply.study_response)return
            if (collectionReply.collection_response && String(collectionReply.request_id || "") !== root.collectionRequestID) return
            var result = root.parse(raw)
            root.importBusy = false
            if(result.operation==="OCR"){
                root.ocrBusy=false
                root.notice=result.status==="OCR_READY"?"OCR klar. Orden är maskinlästa; kontrollera originalets markerade region.":
                    result.status==="BLANK"?"Jämnvit sidbild; OCR hittade inga ord.":
                    result.status==="NO_TEXT"?"OCR hittade inga ord i sidbilden. Originalet är bevarat.":
                    result.status==="LANGUAGE_MISSING"?"Det valda OCR-språket saknas. Installerade språk: "+(result.available_languages || []).join(", "):root.reasonLabel(result.reason)
                root.refresh()
                if(result.status==="OCR_READY" && root.ocrGeneration===root.viewRevision && result.ocr && result.ocr.words.length){
                    var word=result.ocr.words[0]
                    root.requestSourcePageIdentity(result.source_id,result.page,false,result.revision,false,
                        {start:word.start,end:word.end,quote:word.text,text_layer:"OCR",ocr_revision:result.ocr.ocr_revision})
                }
                return
            }
            if (result.status==="ZIP_SELECTION_REQUIRED") {
                root.zipPreview=result;root.zipSelected=[];root.notice="Välj filer ur ZIP; inga källor har importerats.";zipDialog.open();return
            }
            if (result.status === "COLLECTION_REVIEW") {
                root.collectionReview = result; root.collectionPath = String(result.path)
                root.collectionSelected = result.selected || []; collectionDialog.open(); return
            }
            if (result.status === "COLLECTION_HISTORY") {
                root.collectionBatches = result.batches || [];root.collectionNextCursor=String(result.next_cursor || ""); collectionHistoryDialog.open(); return
            }
            if (result.status === "COLLECTION_CATALOG") {
                root.collectionCatalog=result;collectionCatalogDialog.open();return
            }
            if (result.status === "COLLECTION_CATALOG_SAVED" && !result.original_manifest_text) {
                root.collectionReview=result;collectionDialog.close()
                root.notice="Referenser sparade. Ingen fulltext har lästs eller indexerats."
                root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery});return
            }
            if (result.status === "COLLECTION_IMPORTED" || (result.collection_response && result.batch_id)) {
                root.collectionReview = result; root.collectionPath = String(result.path); root.collectionSelected = result.selected || []
                root.importSummary = Number(result.imported || 0) + " nya · " + Number(result.cached || 0) + " återanvända · " + Number(result.errors || 0) + " fel"
                root.importMessages = [root.collectionCoverage(result), "Angivna villkor är källdata och ger ingen ny åtkomst eller behörighet."]
                root.notice = root.importSummary + (result.history_saved === "UNKNOWN" ? " · Granskningskvittots lagring är osäker; kontrollera historiken före nytt försök." : "")
                root.refresh(); collectionDialog.open(); return
            }
            if (result.web_pdf) Qt.callLater(root.openPendingWeb)
            var imported = Number(result.imported || result.imported_count || 0)
            var cached = Number(result.cached || 0)
            var errors = Number(result.errors || (result.status === "ERROR" ? 1 : 0))
            root.importSummary = imported + " nya · " + cached + " återanvända · " + errors + " kunde inte läsas"
            if (result.status === "CODE_MAP_IMPORTED") root.importSummary = "Kodkarta: " + Number((result.counts || {}).files || 0) + " filer · " + Number((result.counts || {}).resolved_edges || 0) + " importkopplingar" + (result.map_status === "MAP_INCOMPLETE" ? " · ofullständig, se fel i underlaget" : "")
            if (result.status === "CANCELLED") root.importSummary = "Inläsningen avbröts. Redan sparat underlag finns kvar."
            var messages = []
            var rows = result.results || []
            for (var i = 0; i < rows.length; ++i) {
                var format = root.importFormatLabel(rows[i].format_info)
                if (rows[i].status === "ERROR" || format)
                    messages.push(String(rows[i].title || "Fil") + ": "
                        + (rows[i].status === "ERROR" ? root.reasonLabel(rows[i].reason) + "\n" : "") + format)
            }
            if (!messages.length && result.status === "ERROR") messages.push(root.reasonLabel(result.reason)
                + (result.format_info ? "\n" + root.importFormatLabel(result.format_info) : ""))
            root.importMessages = messages
            root.notice = root.importSummary + (messages.length ? " · " + messages[0] : "")
            root.refresh()
            if (errors > 0) importReport.open()
        }
        function onKnowledgeTextReady(raw) {
            var result=root.parse(raw),request=root.requestedPage
            if(!request || request.revision!==root.viewRevision || result.status!=="TEXT_PROGRESS")return
            if(String(result.source_id)!==request.source_id || Number(result.page)!==request.page)return
            var expected=request.source_revision || root.currentSourceRevision(request.source_id)
            if(!expected || String(result.revision)!==expected)return
            if(!root.pageView || root.pageView.source_id!==result.source_id || root.pageView.revision!==result.revision)
                root.readerMetrics={first_text_ms:null,first_image_ms:null,page_change_ms:null,render_ms:null,zoom_ms:null,memory_bytes:null}
            var metrics=Object.assign({},root.readerMetrics)
            if(metrics.first_text_ms===null && result.text && String(result.text).trim().length)metrics.first_text_ms=Date.now()-request.started
            root.readerMetrics=metrics
            // Text progress is visible while pageBusy still tracks the image.
            result.status="TEXT_READY";result.reader_started=request.started;result.pinned_revision=request.source_revision
            root.pageView=result;root.pageTextMode=true;root.mode="BILD";root.updateReaderProgress()
            if(result.selection && result.selection.start!==undefined)Qt.callLater(function(){
                if(!root || root.pageView!==result)return
                sourceText.select(root.readerTextOffset(result.selection.start),root.readerTextOffset(result.selection.end))
                sourceTextViewport.contentY=Math.max(0,sourceText.positionToRectangle(root.readerTextOffset(result.selection.start)).y-20)
            })
        }
        function onKnowledgeGraphReady(raw) {
            root.graphRebuildBusy=false
            var value=root.parse(raw)
            root.graphNotice=value.status==="GRAPH_REBUILT"?"Indexet är ombyggt. Källornas identiteter och sparade ankare är bevarade.":String(value.reason || "Ombyggnaden kunde inte slutföras.")
            root.refresh();if(graphReviewDialog.visible)root.refreshGraphClaims()
        }
        function onKnowledgeFieldReady(raw) {
            var value=root.parse(raw)
            if(value.request_id!==root.fieldRequest)return
            root.fieldBusy=false
            if(value.assessment)root.fieldAssessment=value.assessment
            if(value.revision)root.fieldDraft=value.revision
            root.fieldNotice=value.status==="FIELD_SAVED"?"Fältrevisionen är sparad med källa och separata bedömningar.":value.status==="FIELD_CHECKED"?"Kontrollen är klar. Ingen innebörd har lagts till etiketten.":String(value.reason || "Kontrollen kunde inte slutföras.")
            root.refreshFields()
        }
        function onKnowledgeComparisonReady(raw) {
            var value = root.parse(raw), request = root.comparisonPending
            if (!request || String(value.request_id) !== String(request.request_id)) return
            root.comparisonBusy = false
            root.comparisonPending = null
            if (value.status === "COMPARISON_READY" && (String(value.source_id) !== String(request.source_id)
                || Number(value.page) !== Number(request.page) || String(value.revision) !== String(request.revision)
                || root.currentSourceRevision(value.source_id) !== String(value.current_revision))) {
                root.comparisonResult = {status: "ERROR", reason: "Källan har ändrats. Öppna jämförelsen igen."}
                return
            }
            root.comparisonResult = value
        }
        function onKnowledgePageReady(raw) {
            var result = root.parse(raw)
            var request = root.requestedPage
            // An unrelated late reply must not consume the active request.
            if (request && result.source_id && String(result.source_id) !== request.source_id) return
            if (request && result.page && Number(result.page) !== request.page) return
            root.requestedPage = null
            root.pageBusy = false
            if (root.queuedPage) {
                var next = root.queuedPage
                root.queuedPage = null
                if (next.revision === root.viewRevision)
                    root.requestSourcePageIdentity(next.source_id, next.page, next.rememberObject, next.source_revision, next.unverified_hit,next.selection,next.position,next.started)
                return
            }
            if (!request || request.revision !== root.viewRevision) return
            if ((result.status === "PAGE_READY" && result.image_url) || result.status === "TEXT_READY") {
                var currentRevision = request.source_revision || root.currentSourceRevision(request.source_id)
                if (!result.revision || !currentRevision || String(result.revision) !== currentRevision) {
                    if (request.source_revision) {
                        root.pageView = null
                        root.notice = "Den sparade källrevisionen kunde inte verifieras."
                    } else root.invalidatePage()
                    return
                }
                if (request.rememberObject) root.rememberObjectView()
                result.pinned_revision = request.source_revision
                result.unverified_hit = request.unverified_hit
                var previousSource=root.pageView ? root.pageView.source_id+root.pageView.revision : ""
                if (previousSource!==result.source_id+result.revision)
                    root.readerMetrics={first_text_ms:null,first_image_ms:null,page_change_ms:null,render_ms:null,zoom_ms:null,memory_bytes:null}
                result.reader_started=request.started
                root.pageTextMode=!!request.position && !!root.pageTextMode
                root.pageView = result
                var metrics=Object.assign({},root.readerMetrics)
                if (metrics.first_text_ms===null && result.text && String(result.text).trim().length) metrics.first_text_ms=Date.now()-request.started
                metrics.render_ms=result.render_ms===undefined?null:result.render_ms
                metrics.memory_bytes=result.memory_rss_bytes===undefined?null:result.memory_rss_bytes
                root.readerMetrics=metrics
                root.updateReaderProgress()
                Qt.callLater(function(){
                    if (!root || root.pageView!==result) return
                    if (request.position) {
                        if(typeof raster.restorePosition==="function")raster.restorePosition(request.position)
                        if(request.position.selection && request.position.selection.start!==undefined)
                            sourceText.select(root.readerTextOffset(request.position.selection.start),root.readerTextOffset(request.position.selection.end))
                        sourceTextViewport.contentY=Number(request.position.text_y || 0)*Math.max(0,sourceTextViewport.contentHeight-sourceTextViewport.height)
                    } else if (result.selection) {
                        if (result.selection.start!==undefined) {
                            sourceText.select(root.readerTextOffset(result.selection.start),root.readerTextOffset(result.selection.end))
                            sourceTextViewport.contentY=Math.max(0,sourceText.positionToRectangle(root.readerTextOffset(result.selection.start)).y-20)
                        }
                        var rect=(result.selection.rects || [result.selection.rect])[0]
                        if (rect) raster.focusPoint(rect[0]+rect[2]/2,rect[1]+rect[3]/2,2.4)
                    }
                    root.readerImageReady()
                })
                root.mode = "BILD"
                root.notice = request.source_revision ? "Visar sparad källrevision."
                    : (request.unverified_hit ? "Träffen saknar sparad revision. Visar aktuell källsida; träffens ursprungliga version kan inte verifieras." : "")
                var study=root.studySourcePreview
                if(study && study.view_revision===request.revision && study.source_id===result.source_id && study.revision===result.revision && study.page===result.page){
                    result.study_citation_span=study.citation_span
                    root.notice+=" Början av det långa citatet är markerad; hela citatet finns på den sparade källsidan."
                    root.studySourcePreview=null
                }
                if(result.text_layer==="OCR" && result.selection && result.selection.location_status==="UNLOCATED")
                    root.notice+=" OCR-ordregionen kunde inte bestämmas säkert; hela originalet visas."
            } else root.notice = String(result.message || root.reasonLabel(result.reason) || "Sidan kunde inte visas som bild.")
        }
    }

    FolderDialog { id: codeMapDialog; title: "Välj kodmapp för strukturell karta"; onAccepted: root.buildCodeMap(String(selectedFolder)) }
    KnowledgeMaterialPicker {
        id: materialDialog
        parentWindow: root.Window.window
        title: "Välj kunskapsmaterial eller föremålsbilder"
        nameFilters: ["Kunskapsmaterial (*.pdf *.md *.txt *.rst *.json *.png *.jpg *.jpeg *.webp *.zip)", "Alla filer (*)"]
        onAccepted: root.importFiles(selectedFiles)
    }
    KnowledgeMaterialPicker {
        id: collectionPicker
        parentWindow: root.Window.window
        title: "Välj ett samlingsmanifest"
        nameFilters: ["Samlingsmanifest (*.json)"]
        onAccepted: {
            if (selectedFiles.length === 1) root.reviewCollection(String(selectedFiles[0]))
            else root.notice = "Välj ett samlingsmanifest åt gången."
        }
    }
    KnowledgeStudyPanel {
        id:studyPanel;parent:Overlay.overlay;anchors.centerIn:parent
        surfaceHost:root.surfaceHost;sourceCandidate:root.studySourceCandidate()
        onSourceRequested:function(source){
            root.studySourcePreview=source.selection_coverage==="PREFIX"?{view_revision:root.viewRevision+1,source_id:source.source_id,revision:source.revision,page:source.page,citation_span:source.citation_span}:null
            root.selectSearchHit(source)
        }
    }
    Dialog {
        id:collectionDialog; objectName:"knowledgeCollectionReview"; title:"Granska samling före indexering"
        modal:true; dim:false; anchors.centerIn:parent
        width:Math.min(760,root.width-32); height:Math.min(620,root.height-32)
        contentItem:ColumnLayout {
            GGText { Layout.fillWidth:true; text:String(root.collectionReview.title || "Samling") + "\nVillkor och observationstyp är uppgivna. Referenser utan fil indexeras inte."
                color:root.ink;wrapMode:Text.WordWrap;textFormat:Text.PlainText }
            GGText { Layout.fillWidth:true; text:root.collectionCoverage(root.collectionReview)
                color:root.muted;wrapMode:Text.WordWrap;textFormat:Text.PlainText }
            ListView {
                Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:root.collectionReview.entries || []
                delegate:Column {
                    required property var modelData;width:ListView.view.width
                    CheckBox {
                    objectName:"knowledgeCollectionPartChoice_"+String(modelData.key)
                    width:parent.width
                    enabled:!root.importBusy && root.collectionReview.status === "COLLECTION_REVIEW"
                        && (root.collectionSelected.indexOf(String(modelData.key))>=0 || ["AVAILABLE_NOT_READ","REVIEWED_BYTES"].indexOf(String(modelData.status))>=0)
                    text:root.collectionPartText(modelData)
                    contentItem:GGText { text:parent.text;leftPadding:30;wrapMode:Text.WrapAnywhere;color:root.ink;textFormat:Text.PlainText;font.pixelSize:11 }
                    checked:root.collectionSelected.indexOf(String(modelData.key))>=0
                    onToggled:{
                        var selected=root.collectionSelected.slice(),key=String(modelData.key),index=selected.indexOf(key)
                        if(checked && index<0 && selected.length<32)selected.push(key)
                        else if(!checked && index>=0)selected.splice(index,1)
                        root.collectionSelected=selected;checked=selected.indexOf(key)>=0
                    }
                    }
                    AtlasButton {
                        objectName:"knowledgeCollectionOriginal"
                        visible:!!root.collectionPartResult(modelData).source_id
                        text:"Öppna sparat original"
                        onClicked:{var saved=root.collectionPartResult(modelData);collectionDialog.close();root.selectNodeRevision(saved.source_id,true,1,saved.source_revision)}
                    }
                }
                ScrollBar.vertical:GgScrollBar {}
            }
            GGText { Layout.fillWidth:true;text:"Högst 32 valda delar och 128 MiB bytekontroll per urval. Typerna räknas var för sig; en kommentar är inte ett läst original."
                color:root.muted;wrapMode:Text.WordWrap;textFormat:Text.PlainText;font.pixelSize:11 }
            Flow {
                Layout.fillWidth:true;spacing:6
                AtlasButton { objectName:"knowledgeCollectionCheck";text:root.importBusy?"Kontrollerar…":"Kontrollera urval";enabled:!root.importBusy && root.collectionReview.status === "COLLECTION_REVIEW" && root.collectionSelected.length>0
                    onClicked:root.collectionRequest({op:"collection-preview",path:root.collectionPath,selected:root.collectionSelected}) }
                AtlasButton { objectName:"knowledgeCollectionImport";text:"Indexera kontrollerat urval";enabled:root.collectionCanImport()
                    onClicked:{if(root.collectionRequest({op:"collection-import",path:root.collectionPath,selected:root.collectionSelected,review_revision:root.collectionReview.review_revision}))collectionDialog.close()} }
                AtlasButton { objectName:"knowledgeCollectionSave";text:"Spara referenser utan indexering"
                    enabled:!root.importBusy && root.collectionReview.status === "COLLECTION_REVIEW"
                    onClicked:root.collectionRequest({op:"collection-save",path:root.collectionPath,manifest_revision:root.collectionReview.manifest_sha256}) }
                AtlasButton {text:"Stäng";onClicked:collectionDialog.close()}
                AtlasButton {text:"Visa originalmanifest";visible:!!root.collectionReview.original_manifest_text
                    onClicked:{root.importSummary="Sparat originalmanifest";root.importMessages=[root.collectionReview.original_manifest_text];importReport.open()} }
            }
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }
    Dialog {
        id:collectionCatalogDialog;objectName:"knowledgeCollectionCatalog";title:"Bok- och kurskatalog"
        modal:true;dim:false;anchors.centerIn:parent;width:Math.min(720,root.width-32);height:Math.min(640,root.height-32)
        standardButtons:Dialog.Close
        contentItem:ColumnLayout {
            GGText {Layout.fillWidth:true;text:"Senast uttryckligen sparade referenser. Åtkomst är källdeklarerad; konton och rättigheter är inte kontrollerade. Lokal läskopia visas separat."
                color:root.muted;wrapMode:Text.WordWrap;textFormat:Text.PlainText}
            RowLayout {
                Layout.fillWidth:true
                TextField {objectName:"knowledgeCollectionCatalogQuery";Layout.fillWidth:true;placeholderText:"Titel, författare eller kursreferens"
                    text:root.collectionCatalogQuery;onTextEdited:root.collectionCatalogQuery=text
                    onAccepted:root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery})}
                AtlasButton {objectName:"knowledgeCollectionCatalogSearch";text:"Sök";enabled:!root.importBusy
                    onClicked:root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery})}
            }
            GGText {text:Number(root.collectionCatalog.total || 0)+" sparade referenser";color:root.muted}
            ListView {
                Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:root.collectionCatalog.entries || []
                delegate:Column {
                    required property var modelData;width:ListView.view.width;spacing:6
                    GGText {width:parent.width;color:root.ink;wrapMode:Text.WrapAnywhere;textFormat:Text.PlainText
                        text:root.collectionBibliographyText(modelData)+String(modelData.key)+" · "+String(modelData.origin || "Okänt ursprung")
                            +(!modelData.present_in_latest_saved_manifest?"\nReferensen finns inte i senaste sparade manifestet; äldre uppgifter bevaras.":"")
                            +(modelData.retained_reading?"\nSeparat lokal läskopia: "+String((modelData.retained_reading.provenance.bibliography || {}).title || modelData.retained_reading.provenance.file)
                                +(!modelData.retained_reading.matches_latest_metadata?" · äldre metadata":"")
                                +(!modelData.retained_reading.available?" · läsrevision saknas lokalt":""):"\nEnbart referens; ingen sparad fulltext.")}
                    AtlasButton {objectName:"knowledgeCollectionCatalogOpen_"+String(modelData.key);text:"Återuppta lokal läsning"
                        visible:!!modelData.retained_reading;enabled:!!modelData.retained_reading && modelData.retained_reading.available
                        onClicked:root.openCollectionReading(modelData)}
                    Rectangle {width:parent.width;height:1;color:RuntimeTheme.GGTheme.edge}
                }
                ScrollBar.vertical:GgScrollBar {}
            }
            RowLayout {
                AtlasButton {objectName:"knowledgeCollectionCatalogPrevious";text:"Föregående";enabled:!root.importBusy && Number(root.collectionCatalog.offset || 0)>0
                    onClicked:root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery,offset:Math.max(0,Number(root.collectionCatalog.offset)-32)})}
                AtlasButton {objectName:"knowledgeCollectionCatalogNext";text:"Fler referenser";enabled:!root.importBusy && root.collectionCatalog.next_offset!==null && root.collectionCatalog.next_offset!==undefined
                    onClicked:root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery,offset:root.collectionCatalog.next_offset})}
            }
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }
    Dialog {
        id:collectionHistoryDialog;objectName:"knowledgeCollectionHistory";title:"Sparade samlingsgranskningar"
        modal:true;dim:false;anchors.centerIn:parent;width:Math.min(620,root.width-32);height:Math.min(450,root.height-32)
        standardButtons:Dialog.Close
        contentItem:ColumnLayout {
        ListView {
            Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:root.collectionBatches
            delegate:AtlasButton {required property var modelData;width:ListView.view.width;text:String(modelData.title || "Samling")+" · "+new Date(Number(modelData.created)*1000).toLocaleString()
                onClicked:{if(root.collectionRequest({op:"collection-history",batch_id:modelData.id}))collectionHistoryDialog.close()} }
            ScrollBar.vertical:GgScrollBar {}
        }
        AtlasButton {text:"Fler granskningar";visible:!!root.collectionNextCursor;enabled:!root.importBusy
            onClicked:root.collectionRequest({op:"collection-history",cursor:root.collectionNextCursor})}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }


    Dialog {
        id:zipDialog;objectName:"knowledgeZipSelection";title:"Välj källobjekt ur ZIP"
        modal:true;dim:false;anchors.centerIn:parent;width:Math.min(680,root.width-32);height:Math.min(480,root.height-32)
        standardButtons:Dialog.Ok|Dialog.Cancel
        onAccepted:root.importZip()
        contentItem:ColumnLayout {
            GGText { Layout.fillWidth:true;text:"Högst 32 valda filer, 64 MiB ZIP, 128 MiB utpackat och 100× expansion. Originalarkivet bevaras. Ingenting körs.";wrapMode:Text.WordWrap;color:root.muted;font.pixelSize:11 }
            GGText { text:root.zipSelected.length+" valda";color:root.gold;font.pixelSize:12 }
            ListView { Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:root.zipPreview.members || []
                delegate:CheckBox {
                    required property var modelData;width:ListView.view.width;enabled:!!modelData.supported
                    text:String(modelData.name)+" · "+Number(modelData.bytes)+" byte"+(modelData.reason?" · "+root.reasonLabel(modelData.reason):"")
                    checked:root.zipSelected.indexOf(String(modelData.name))>=0
                    onToggled:{
                        var selected=root.zipSelected.slice(),name=String(modelData.name),index=selected.indexOf(name)
                        if(checked && index<0 && selected.length<32)selected.push(name)
                        else if(!checked && index>=0)selected.splice(index,1)
                        root.zipSelected=selected
                        checked=selected.indexOf(name)>=0
                    }
                }
                ScrollBar.vertical:GgScrollBar {}
            }
        }
        background:Rectangle { color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7 }
    }
    Dialog {
        id:readerMetricsDialog;objectName:"knowledgeReaderMeasurements";title:"Läsarens uppmätta delar"
        modal:true;dim:false;anchors.centerIn:parent;width:Math.min(560,root.width-32);height:Math.min(420,root.height-32);standardButtons:Dialog.Ok
        contentItem:GGText {
            color:root.ink;wrapMode:Text.WordWrap;font.pixelSize:12
            function metric(value){return value===null || value===undefined?"ännu inte uppmätt":Number(value).toFixed(2)+" ms"}
            text:"Första användbara text: "+metric(root.readerMetrics.first_text_ms)
                +"\nFörsta synliga bild i läsaren: "+metric(root.readerMetrics.first_image_ms)
                +"\nSenaste sidbyte till bild: "+metric(root.readerMetrics.page_change_ms)
                +"\nSidrendering / cache: "+metric(root.readerMetrics.render_ms)+(root.pageView && root.pageView.cached?" (varm cache)":" (kall rendering)")
                +"\nZoomgeometri, Qt-händelsevarv: "+metric(root.readerMetrics.zoom_ms)
                +"\nLäsarprocessens RSS-stickprov: "+(root.readerMetrics.memory_bytes===null?"okänt":(root.readerMetrics.memory_bytes/1048576).toFixed(2)+" MiB")
                +"\nPDF-worker RSS efter rendering: "+(root.pageView && root.pageView.worker_rss_bytes?(root.pageView.worker_rss_bytes/1048576).toFixed(2)+" MiB":"ingen ny worker / okänt")
                +"\nTiderna mäter separata steg i denna session. RSS-stickprov är inte en uppmätt minnestopp. Zoom mäter geometri, inte skärmens presentationstid."
        }
        background:Rectangle { color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7 }
    }


    Dialog {
        id: comparisonDialog
        objectName: "knowledgeComparisonDialog"
        title: "Bevarat original och aktuell revision"
        modal: true; dim: false
        anchors.centerIn: parent
        width: Math.max(260, Math.min(1150, root.width - 30))
        height: Math.max(200, Math.min(740, root.height - 30))
        standardButtons: Dialog.Close
        onClosed: { root.comparisonPending = null; root.comparisonBusy = false; ++root.comparisonSerial }
        contentItem: ColumnLayout {
            GGText {
                objectName: "knowledgeComparisonState"; Layout.fillWidth: true
                text: root.comparisonBusy ? "Läser båda originalen…" : root.comparisonResult.status === "ERROR"
                    ? String(root.comparisonResult.reason || "Jämförelsen kunde inte läsas.")
                    : ((root.comparisonResult.impact || {}).stale ? "Den citerade sidans omgivning har ändrats. Kontrollera tolkningen."
                        : "Den citerade sidans kontrollerade omgivning är oförändrad.")
                        + " Samma citat innebär inget automatiskt besked om samma betydelse."
                color: root.gold; wrapMode: Text.WordWrap
            }
            ScrollView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                RowLayout {
                    width: Math.max(600, parent.width); height: comparisonDialog.height - 150; spacing: 12
                    Repeater {
                        model: ["saved", "current"]
                        delegate: ColumnLayout {
                            required property string modelData
                            readonly property var original: root.comparisonResult[modelData] || ({})
                            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 280
                            GGText { text: modelData === "saved" ? "Bevarat original" : "Aktuell revision"; color: root.ink; font.pixelSize: 14 }
                            GGText { Layout.fillWidth: true; text: String(original.source_title || "") + " · s. " + Number(root.comparisonResult.page || 1); color: root.muted; wrapMode: Text.WordWrap }
                            ScrollView {
                                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                                TextArea {
                                    objectName: modelData === "saved" ? "knowledgeComparisonSavedText" : "knowledgeComparisonCurrentText"
                                    visible: !original.image_url; readOnly: true; selectByMouse: true
                                    text: original.status === "ERROR" ? String(original.reason || "Källsidan saknas.") : String(original.text || "")
                                    textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap
                                    color: RuntimeTheme.GGTheme.text
                                    background: Rectangle { color: RuntimeTheme.GGTheme.panel }
                                }
                                Image {
                                    objectName: modelData === "saved" ? "knowledgeComparisonSavedImage" : "knowledgeComparisonCurrentImage"
                                    visible: !!original.image_url; source: String(original.image_url || "")
                                    width: parent.width; height: sourceSize.width > 0 ? width * sourceSize.height / sourceSize.width : 1
                                    fillMode: Image.PreserveAspectFit; asynchronous: true
                                    Rectangle {
                                        objectName: modelData === "saved" ? "knowledgeComparisonSavedPaper" : "knowledgeComparisonCurrentPaper"
                                        anchors.fill:parent;z:-1;color:"white"
                                        visible:original.page_surface === "PDF_DEFAULT_WHITE" && parent.status === Image.Ready
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        background: Rectangle { color: RuntimeTheme.GGTheme.panel; border.color: RuntimeTheme.GGTheme.edge; radius: 7 }
    }

    Dialog {
        id: derivationDialog
        objectName: "knowledgeDerivationDialog"
        title: "Anteckningar, tolkningar och beslut"
        modal: true; dim: false; anchors.centerIn: parent
        width: Math.max(280, Math.min(1050, root.width - 30)); height: Math.max(240, Math.min(740, root.height - 30))
        standardButtons: Dialog.Close
        contentItem: ColumnLayout {
            GGText { Layout.fillWidth: true; text: "Varje post och revision har eget innehåll, aktör och underlag. Äldre beslut bevaras. Källbundet betyder inte faktagranskat."; color: root.muted; wrapMode: Text.WordWrap }
            RowLayout {
                Layout.fillWidth: true; Layout.fillHeight: true
                ListView {
                    objectName: "knowledgeDerivationHistory"; Layout.preferredWidth: 240; Layout.fillHeight: true
                    clip: true; spacing: 6; model: root.derivationRows
                    ScrollBar.vertical: GgScrollBar {}
                    delegate: AtlasButton {
                        required property var modelData; required property int index
                        objectName: "knowledgeDerivationRevision" + index
                        width: ListView.view.width; implicitHeight: 55
                        text: root.derivationLabel(modelData.kind) + (modelData.is_current ? " · aktuell" : " · bevarad")
                            + (modelData.affected ? " · kontrollera" : modelData.context_pending ? " · sidkontroll väntar" : "") + "\n" + String(modelData.text).slice(0, 80)
                        onClicked: {
                            root.derivationSelected = modelData
                            root.newDerivation(true, false)
                        }
                    }
                }
                ScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    ColumnLayout {
                        width: parent.width; spacing: 8
                        RowLayout {
                            AtlasButton { objectName: "knowledgeDerivationNew"; text: "Ny post"; onClicked: root.newDerivation(false, false) }
                            AtlasButton { objectName: "knowledgeDerivationFrom"; text: "Härled från vald"; enabled: !!root.derivationSelected; onClicked: root.newDerivation(false, true) }
                        }
                        ComboBox { id: noteKind; objectName: "knowledgeDerivationKind"; Layout.fillWidth: true; model: root.derivationKinds.map(root.derivationLabel); enabled: !root.derivationPrevious }
                        TextField { id: noteActor; objectName: "knowledgeDerivationActor"; Layout.fillWidth: true; text: "Användaren"; placeholderText: "Ansvarig aktör"; color: root.ink }
                        TextArea { id: noteBody; objectName: "knowledgeDerivationBody"; Layout.fillWidth: true; Layout.preferredHeight: 145; selectByMouse: true; wrapMode: TextEdit.Wrap; placeholderText: "Anteckning, tolkning, vägledning eller beslut"; color: root.ink; textFormat: TextEdit.PlainText }
                        GGText { Layout.fillWidth: true; text: root.derivationSource ? "Citat från öppnad källsida, s. " + root.derivationSource.page + ". Revisionen är låst till detta original." : "Öppna en källsida för att knyta ett eget citat. En råanteckning kan sparas utan källa."; color: root.muted; wrapMode: Text.WordWrap }
                        TextArea { id: noteQuote; objectName: "knowledgeDerivationQuote"; Layout.fillWidth: true; Layout.preferredHeight: 80; enabled: !!root.derivationSource; selectByMouse: true; wrapMode: TextEdit.Wrap; placeholderText: "Exakt citat (högst 2 000 tecken)"; color: root.ink; textFormat: TextEdit.PlainText }
                        GGText { Layout.fillWidth: true; text: root.derivationInputs.length ? "Underlag: vald separat revision." : ""; visible: root.derivationInputs.length > 0; color: root.muted }
                        RowLayout {
                            AtlasButton { objectName: "knowledgeDerivationSave"; text: "Spara revision"; onClicked: root.saveDerivation() }
                            AtlasButton { objectName: "knowledgeDerivationExport"; text: "Visa portabel export"; onClicked: root.exportDerivations() }
                        }
                        Repeater {
                            model: root.derivationSelected ? root.derivationSelected.citations || [] : []
                            delegate: AtlasButton {
                                required property var modelData; required property int index
                                objectName: "knowledgeDerivationCompare" + index
                                Layout.fillWidth: true; text: "Jämför original · " + String(modelData.source_title || "Källa") + " · s. " + modelData.page
                                enabled: !root.comparisonBusy; onClicked: root.compareCitation(modelData)
                            }
                        }
                        GGText { objectName: "knowledgeDerivationNotice"; Layout.fillWidth: true; text: root.derivationNotice; color: root.gold; wrapMode: Text.WordWrap }
                        TextArea { objectName: "knowledgeDerivationExportText"; Layout.fillWidth: true; Layout.preferredHeight: 180; visible: root.derivationExport.length > 0; text: root.derivationExport; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: root.ink }
                    }
                }
            }
        }
        background: Rectangle { color: RuntimeTheme.GGTheme.panel; border.color: RuntimeTheme.GGTheme.edge; radius: 7 }
    }


    Dialog {
        id:graphReviewDialog;objectName:"knowledgeGraphReviewDialog"
        title:"Källrelationer att granska och rätta";modal:true;dim:false;anchors.centerIn:parent
        width:Math.max(280,Math.min(1100,root.width-30));height:Math.max(250,Math.min(750,root.height-30))
        standardButtons:Dialog.Close
        contentItem:ColumnLayout {
            GGText {Layout.fillWidth:true;text:"Varje påstående har eget stöd och egen historik. Namnlikhet eller en granskad deklaration innebär ingen säker identitet eller verifierad sanning.";color:root.muted;wrapMode:Text.WordWrap}
            RowLayout {Layout.fillWidth:true
                AtlasButton {objectName:"knowledgeGraphNew";text:"Nytt påstående";onClicked:root.editGraphClaim(null)}
                AtlasButton {objectName:"knowledgeGraphRebuild";text:"Bygg om index";enabled:!root.graphRebuildBusy;onClicked:root.rebuildGraph()}
                AtlasButton {objectName:"knowledgeGraphExport";text:"Portabel härledning";onClicked:root.exportGraph()}
            }
            RowLayout {Layout.fillWidth:true;Layout.fillHeight:true
                ListView {objectName:"knowledgeGraphClaims";Layout.preferredWidth:240;Layout.fillHeight:true;clip:true;spacing:6;model:root.graphClaims
                    ScrollBar.vertical:GgScrollBar {}
                    delegate:AtlasButton {required property var modelData;required property int index;objectName:"knowledgeGraphClaim"+index
                        width:ListView.view.width;implicitHeight:68
                        text:root.graphLabel(modelData.relation.provenance)+" · "+root.graphLabel(modelData.relation.review)
                            +(modelData.is_current?" · aktuell":" · bevarad")+(modelData.affected?" · kontrollera":modelData.context_pending?" · väntar":"")+"\n"+String(modelData.text).slice(0,65)
                        onClicked:root.editGraphClaim(modelData)}
                }
                ScrollView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true
                    ColumnLayout {width:parent.width;spacing:7
                        ComboBox {id:graphSubject;objectName:"knowledgeGraphSubject";Layout.fillWidth:true;model:root.graphSourceLabels();onActivated:root.graphKeepSubject=false}
                        ComboBox {id:graphTarget;objectName:"knowledgeGraphTarget";Layout.fillWidth:true;model:root.graphSourceLabels();onActivated:root.graphKeepTarget=false}
                        ComboBox {id:graphType;objectName:"knowledgeGraphType";Layout.fillWidth:true;model:root.graphProvenances.map(root.graphLabel)}
                        TextField {id:graphPredicate;objectName:"knowledgeGraphPredicate";Layout.fillWidth:true;placeholderText:"Relation, exempelvis REFERENCES eller PYTHON_IMPORT";color:root.ink}
                        TextField {id:graphLink;objectName:"knowledgeGraphLink";Layout.fillWidth:true;visible:graphType.currentIndex===1;placeholderText:"Dokumentets exakta länkadress";color:root.ink}
                        RowLayout {visible:graphType.currentIndex===2;Layout.fillWidth:true
                            TextField {id:graphSubjectFile;objectName:"knowledgeGraphSubjectFile";Layout.fillWidth:true;placeholderText:"Källfil i kodkartan";color:root.ink}
                            TextField {id:graphTargetFile;objectName:"knowledgeGraphTargetFile";Layout.fillWidth:true;placeholderText:"Målfil i kodkartan";color:root.ink}
                            SpinBox {id:graphLine;objectName:"knowledgeGraphCodeLine";from:1;to:1000000;value:1}}
                        TextArea {id:graphText;objectName:"knowledgeGraphClaimText";Layout.fillWidth:true;Layout.preferredHeight:80;placeholderText:"Vad påstår relationen?";selectByMouse:true;wrapMode:TextEdit.Wrap;color:root.ink;textFormat:TextEdit.PlainText}
                        ComboBox {id:graphSupport;objectName:"knowledgeGraphSupport";Layout.fillWidth:true;model:root.graphSourceLabels();onActivated:root.graphKeepSupport=false}
                        SpinBox {id:graphSupportPage;objectName:"knowledgeGraphSupportPage";from:1;to:512;value:1;onValueModified:root.graphKeepSupport=false}
                        TextArea {id:graphQuote;objectName:"knowledgeGraphQuote";Layout.fillWidth:true;Layout.preferredHeight:70;placeholderText:"Eget exakt stöd på vald sida";selectByMouse:true;wrapMode:TextEdit.Wrap;color:root.ink;textFormat:TextEdit.PlainText}
                        TextField {id:graphActor;objectName:"knowledgeGraphActor";Layout.fillWidth:true;text:"Användaren";placeholderText:"Ansvarig aktör";color:root.ink}
                        ComboBox {id:graphReview;objectName:"knowledgeGraphReview";Layout.fillWidth:true;model:["Föreslagen","Granskad deklaration","Avvisad"]}
                        TextArea {id:graphReviewNote;objectName:"knowledgeGraphReviewNote";Layout.fillWidth:true;Layout.preferredHeight:60;placeholderText:"Varför granskades, ändrades eller avvisades påståendet?";wrapMode:TextEdit.Wrap;color:root.ink;textFormat:TextEdit.PlainText}
                        AtlasButton {objectName:"knowledgeGraphSave";text:"Spara granskad revision";onClicked:root.saveGraphClaim()}
                        GGText {objectName:"knowledgeGraphNotice";Layout.fillWidth:true;text:root.graphNotice;color:root.gold;wrapMode:Text.WordWrap}
                        Repeater {model:root.graphDraft?[root.graphDraft.relation.subject,root.graphDraft.relation.target]:[]
                            delegate:AtlasButton {required property var modelData;required property int index;objectName:"knowledgeGraphOpenEndpoint"+index
                                Layout.fillWidth:true;text:"Öppna exakt objekt · "+String(modelData.file || modelData.source_title)+" · s. "+modelData.page
                                onClicked:{graphReviewDialog.close();root.openGraphAnchor(modelData)}}}
                        Repeater {model:root.graphDraftCitations
                            delegate:AtlasButton {required property var modelData;required property int index;objectName:"knowledgeGraphOpenSupport"+index
                                Layout.fillWidth:true;text:"Öppna eget källstöd · "+String(modelData.source_title || "källa")+" · s. "+modelData.page
                                onClicked:root.openGraphSupport(modelData)}}
                        TextArea {objectName:"knowledgeGraphExportText";Layout.fillWidth:true;Layout.preferredHeight:180;visible:root.graphExport.length>0;text:root.graphExport;readOnly:true;selectByMouse:true;wrapMode:TextEdit.Wrap;textFormat:TextEdit.PlainText;color:root.ink}
                    }
                }
            }
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }


    Dialog {
        id:fieldDialog;objectName:"knowledgeFieldDialog";title:"Dokumentfält med källa";modal:false;dim:false
        anchors.centerIn:parent;width:Math.max(280,Math.min(880,root.width-30));height:Math.max(280,Math.min(650,root.height-30));standardButtons:Dialog.Close
        contentItem:ColumnLayout {
            GGText {Layout.fillWidth:true;text:"Markera etikett och värde i källans textvy. Belopp, valuta och ISO-datum tolkas separat från kopplingen till källraden.";color:root.muted;wrapMode:Text.WordWrap}
            RowLayout {Layout.fillWidth:true
                AtlasButton {objectName:"knowledgeFieldCaptureLabel";text:"Använd markerad etikett";enabled:!root.fieldBusy;onClicked:root.fieldCapture("label")}
                AtlasButton {objectName:"knowledgeFieldCaptureValue";text:"Använd markerat värde";enabled:!root.fieldBusy;onClicked:root.fieldCapture("value")}}
            RowLayout {Layout.fillWidth:true;Layout.fillHeight:true
                ListView {Layout.preferredWidth:220;Layout.fillHeight:true;clip:true;model:root.fieldRows;spacing:5
                    ScrollBar.vertical:GgScrollBar {}
                    delegate:AtlasButton {required property var modelData;required property int index;objectName:"knowledgeFieldRow"+index;width:ListView.view.width;implicitHeight:64
                        text:modelData.proposal.row_label+" · "+modelData.proposal.value_span.quote+"\n"+(modelData.is_current?"Senaste revision":"Bevarad revision")+" · "+root.fieldStatus(modelData.assessment.source_binding.state)
                        onClicked:root.editField(modelData)}}
                ScrollView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true
                    ColumnLayout {width:parent.width;spacing:8
                        GGText {Layout.fillWidth:true;text:root.fieldPage?"Källsida "+root.fieldPage.page+" · "+(root.fieldPage.text_layer==="OCR"?"OCR, maskinläst":"Originalets textlager"):"Öppna en källsida först.";color:root.muted;wrapMode:Text.WordWrap}
                        TextField {id:fieldLabel;objectName:"knowledgeFieldLabel";Layout.fillWidth:true;readOnly:true;placeholderText:"Exakt radetikett";color:root.ink}
                        TextField {id:fieldValue;objectName:"knowledgeFieldValue";Layout.fillWidth:true;readOnly:true;placeholderText:"Exakt källvärde";color:root.ink}
                        ComboBox {id:fieldKind;objectName:"knowledgeFieldKind";Layout.fillWidth:true;model:["Text","Belopp","Valuta","Datum (ISO)"];onActivated:root.fieldAssessment=null}
                        ComboBox {id:fieldLocale;objectName:"knowledgeFieldLocale";Layout.fillWidth:true;model:["Språk ej valt","sv-SE: 1 234,50","en-US: 1,234.50"];onActivated:root.fieldAssessment=null}
                        TextField {id:fieldNormalized;objectName:"knowledgeFieldNormalized";Layout.fillWidth:true;placeholderText:"Föreslaget normaliserat värde (decimalpunkt/ISO)";color:root.ink;onTextEdited:root.fieldAssessment=null}
                        RowLayout {Layout.fillWidth:true
                            AtlasButton {objectName:"knowledgeFieldCheck";text:"Kontrollera";enabled:!root.fieldBusy;onClicked:root.fieldSend("check")}
                            AtlasButton {objectName:"knowledgeFieldSave";text:"Spara revision";enabled:!root.fieldBusy;onClicked:root.fieldSend("save")}
                            AtlasButton {objectName:"knowledgeFieldCancel";text:"Avbryt";visible:root.fieldBusy;onClicked:root.surfaceHost.knowledgeFieldCancel()}}
                        RowLayout {Layout.fillWidth:true
                            AtlasButton {objectName:"knowledgeFieldOpenLabel";text:"Öppna etikett";onClicked:root.openFieldPart("label")}
                            AtlasButton {objectName:"knowledgeFieldOpenValue";text:"Öppna värde";onClicked:root.openFieldPart("value")}}
                        GGText {objectName:"knowledgeFieldAssessment";Layout.fillWidth:true;color:root.ink;wrapMode:Text.WordWrap
                            text:root.fieldAssessment?"Källa: "+root.fieldStatus(root.fieldAssessment.source_binding.status)+" · "+root.fieldStatus(root.fieldAssessment.source_binding.state)
                                +"\nEtikett/värde på samma rad: "+root.fieldStatus(root.fieldAssessment.row_association.status)
                                +"\nNormaliserat värde: "+root.fieldStatus(root.fieldAssessment.normalization.status)
                                +" · "+root.fieldStatus(root.fieldAssessment.normalization.parse.status)
                                +(root.fieldAssessment.row_association.action==="RERUN_OCR_FOR_LINE_IDS"?"\nÄldre OCR saknar radidentiteter. Kör OCR igen för radkontroll.":""):""}
                        GGText {objectName:"knowledgeFieldNotice";Layout.fillWidth:true;text:root.fieldNotice;color:root.gold;wrapMode:Text.WordWrap}
                    }}}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    }

    Dialog {
        id: importReport
        objectName: "knowledgeImportReport"
        title: "Importresultat"
        modal: true; dim: false
        anchors.centerIn: parent
        width: Math.min(560, root.width - 40)
        height: Math.min(390, root.height - 40)
        standardButtons: Dialog.Ok
        contentItem: ScrollView {
            clip: true
            TextArea {
                text: root.importSummary + "\n\n" + root.importMessages.join("\n\n")
                readOnly: true; selectByMouse: true; wrapMode: TextArea.Wrap
                textFormat: TextEdit.PlainText
                color: RuntimeTheme.GGTheme.text; font.pixelSize: 13
                background: Rectangle { color: RuntimeTheme.GGTheme.panel }
            }
        }
        background: Rectangle { color: RuntimeTheme.GGTheme.panel; border.color: RuntimeTheme.GGTheme.edge; radius: 7 }
    }

    component AtlasButton: Button {
        id: control
        property bool accent: false
        property bool active: false
        implicitHeight: 32
        implicitWidth: label.implicitWidth + 26
        padding: 0
        hoverEnabled: true
        background: Rectangle { GGColorTarget { colorKey: "ui.fill.KnowledgeSurface.1"; }
            radius: 5
            color: control.accent ? (control.hovered ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.accent)
                : (control.active ? RuntimeTheme.GGTheme.hover : (control.hovered ? RuntimeTheme.GGTheme.hover : RuntimeTheme.GGTheme.panel))
            border.color: control.active ? RuntimeTheme.GGTheme.dim : RuntimeTheme.GGTheme.line
            border.width: control.accent ? 0 : 1
            opacity: control.enabled ? 1 : 0.4
        }
        contentItem: GGText { colorKey: "ui.KnowledgeSurface.1";
            id: label
            text: control.text
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: control.accent ? RuntimeTheme.GGTheme.panel : (control.active ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text)
            font.pixelSize: 12
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    Rectangle { anchors.fill: parent; color: RuntimeTheme.GGTheme.canvas; radius: root.frameRadius }

    RowLayout {
        id: header
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 16
        height: 46; spacing: root.width < 650 ? 5 : 14
        Column {
            visible: root.width >= 650
            spacing: 3
            GGText { colorKey: "ui.KnowledgeSurface.2"; text: "ATLAS"; color: root.gold; font.pixelSize: 12; font.letterSpacing: 4 }
            GGText { colorKey: "ui.KnowledgeSurface.3"; text: "Kunskap att utforska"; color: root.ink; font.pixelSize: root.compact ? 17 : 21 }
        }
        Item { Layout.fillWidth: true }
        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.1";
            objectName: "knowledgeBodyButton"
            text: root.bodySourceOpen ? "‹ Kroppen" : "Kropp / WEST"
            active: root.mode === "KROPP"
            onClicked: root.showBody()
        }
        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.2";
            objectName: "knowledgeAtlasButton"
            visible: root.mode === "KROPP"
            text: "Atlas"
            onClicked: { root.mode = "BILD"; root.notice = "" }
        }
        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.3"; visible: root.mode !== "KROPP" && !root.bodySourceOpen; text: root.width < 650 ? "☰" : "Material"; active: root.browserVisible; onClicked: root.browserVisible = !root.browserVisible }
        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.4"; visible: root.mode !== "KROPP" && !root.bodySourceOpen; text: root.width < 650 ? "i" : "Detaljer"; active: root.detailsVisible; onClicked: root.detailsVisible = !root.detailsVisible }
        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.5";
            objectName: "knowledgeImportButton"
            text: root.importBusy ? "Läser…" : (root.width < 650 ? "+" : "+ Lägg till")
            accent: true; enabled: !root.importBusy
            onClicked: materialDialog.open()
        }
        AtlasButton { objectName:"knowledgeGraphReviewButton";text:root.width<790?"Graf":"Granska graf";onClicked:root.openGraphReview(null) }
        AtlasButton {objectName:"knowledgeFieldsButton";text:"Fält";onClicked:root.openFields()}
        AtlasButton { objectName: "knowledgeDerivationsButton"; text: root.width < 790 ? "Noter" : "Anteckningar"; onClicked: root.openDerivations() }
        AtlasButton { objectName: "knowledgeCodeMapButton"; text: root.width < 790 ? "Kod" : "Kodkarta"; enabled: !root.importBusy; onClicked: codeMapDialog.open() }
    }

    Item {
        id: content
        visible: root.mode !== "KROPP"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: header.bottom; anchors.bottom: footer.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 18; anchors.bottomMargin: 10

        Rectangle {
            id: browser
            width: root.narrow ? Math.min(270, content.width - 32) : root.leftWidth
            height: parent.height
            visible: root.browserVisible && !root.bodySourceOpen
            z: root.narrow ? 10 : 1
            radius: 7; color: root.narrow ? "#f01a1a1a" : RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.hover
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 13; spacing: 10
                GGText { colorKey: "ui.KnowledgeSurface.4"; text: "DITT MATERIAL"; color: root.muted; font.pixelSize: 10; font.letterSpacing: 1.5 }
                TextField {
                    id: search
                    objectName: "knowledgeSearch"
                    Layout.fillWidth: true
                    implicitHeight: 34
                    placeholderText: "Sök i dokument…"
                    text: root.searchQuery
                    color: root.ink; placeholderTextColor: RuntimeTheme.GGTheme.dim; font.pixelSize: 12
                    selectByMouse: true
                    background: Rectangle { color: RuntimeTheme.GGTheme.canvas; radius: 5; border.color: search.activeFocus ? RuntimeTheme.GGTheme.dim : RuntimeTheme.GGTheme.line }
                    onTextEdited: { root.searchQuery = text; searchDelay.restart() }
                    onAccepted: { searchDelay.stop(); root.refresh() }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 5
                    Repeater {
                        model: [{label: "Alla", kind: "ALL"}, {label: "Källor", kind: "SOURCE"}, {label: "Föremål", kind: "OBJECT"}]
                        delegate: AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.6";
                            required property var modelData
                            Layout.fillWidth: true; implicitWidth: 0; implicitHeight: 27
                            text: modelData.label; active: root.filterKind === modelData.kind
                            onClicked: { root.filterKind = modelData.kind; root.refresh() }
                        }
                    }
                }
                ListView {
                    id: materialList
                    objectName: "knowledgeMaterialList"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true; spacing: 5
                    model: root.libraryEntries
                    ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.KnowledgeSurface.GgScrollBar.7";}
                    delegate: Button { property string uiColorScope: "ui.control.KnowledgeSurface.7";
                        id: materialRow
                        required property var modelData
                        width: ListView.view.width; height: root.searchQuery.length ? 76 : 58
                        hoverEnabled: true; padding: 9
                        readonly property string nodeId: String(modelData.node_id || modelData.id || modelData.source_id || "")
                        background: Rectangle {
                            radius: 4
                            color: (root.selectedNode && String(root.selectedNode.id) === materialRow.nodeId)
                                || (root.selectedObject && root.selectedObject.key === materialRow.nodeId)
                                ? RuntimeTheme.GGTheme.hover : (materialRow.hovered ? RuntimeTheme.GGTheme.hover : RuntimeTheme.GGTheme.raised)
                        }
                        contentItem: Column {
                            spacing: 4
                            GGText { colorKey: "ui.KnowledgeSurface.5";
                                width: parent.width; text: String(materialRow.modelData.label || materialRow.modelData.source_title || "Material")
                                color: root.ink; font.pixelSize: 12; elide: Text.ElideRight; textFormat: Text.PlainText
                            }
                            GGText { colorKey: "ui.KnowledgeSurface.6";
                                width: parent.width
                                text: materialRow.modelData.text_layer==="OCR" ? "OCR · sida "+materialRow.modelData.page+" · maskinläst" : materialRow.modelData.page ? "Sida " + materialRow.modelData.page
                                    : (materialRow.modelData.kind === "SCENE" ? "Klickbar vy · " + Number(materialRow.modelData.hotspot_count || 0) + " detaljer"
                                        : (materialRow.modelData.kind === "CONCEPT" ? "Begrepp · " + Number(materialRow.modelData.source_count || 0) + " källor"
                                            : (materialRow.modelData.kind === "KNOWLEDGE_OBJECT"
                                                ? (materialRow.modelData.objectKind === "PHENOMENON" ? "Fenomen" : "Kunskapsobjekt")
                                                : (materialRow.modelData.kind === "OBJECT" ? "Föremålsbild" : "Dokument"))))
                                color: RuntimeTheme.GGTheme.positive; font.pixelSize: 10; elide: Text.ElideRight
                            }
                            GGText { colorKey: "ui.KnowledgeSurface.7";
                                width: parent.width; visible: root.searchQuery.length > 0
                                text: String(materialRow.modelData.text || materialRow.modelData.summary || "")
                                color: root.muted; font.pixelSize: 10; elide: Text.ElideRight; textFormat: Text.PlainText
                            }
                        }
                        onClicked: {
                            if (modelData.kind === "SCENE") root.openScene(nodeId)
                            else if (modelData.kind === "KNOWLEDGE_OBJECT") root.openKnowledgeObject(nodeId)
                            else if (modelData.source_id && modelData.page) root.selectSearchHit(modelData)
                            else root.selectNode(nodeId, true, modelData.page || 1)
                            if (root.narrow) root.browserVisible = false
                        }
                    }
                    Column {
                        anchors.centerIn: parent
                        width: parent.width - 12; spacing: 9
                        visible: materialList.count === 0
                        GGText { colorKey: "ui.KnowledgeSurface.8";
                            width: parent.width
                            text: root.searchQuery.length ? "Ingen träff i materialet" : "Börja med ditt material"
                            color: root.ink; font.pixelSize: 13; wrapMode: Text.WordWrap
                        }
                        GGText { colorKey: "ui.KnowledgeSurface.9";
                            width: parent.width
                            text: root.searchQuery.length ? "Prova ett annat ord." : "Lägg till PDF:er, anteckningar eller föremålsbilder. Originalens sidor och källor följer med."
                            color: root.muted; font.pixelSize: 12; wrapMode: Text.WordWrap
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: RuntimeTheme.GGTheme.line }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.8"; Layout.fillWidth: true; text: "Visa illustrativt exempel"; onClicked: root.showExample() }
                GGText { colorKey: "ui.KnowledgeSurface.10";
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: Number((root.payload.counts || {}).sources || 0) + " källor  ·  "
                        + Number((root.payload.counts || {}).pages || 0) + " sidor"
                    color: root.muted; font.pixelSize: 11
                }
                GGText { colorKey: "ui.KnowledgeSurface.11";
                    Layout.fillWidth: true; visible: (root.payload.notices || []).length > 0
                    text: (root.payload.notices || []).join("\n")
                    color: RuntimeTheme.GGTheme.accent; font.pixelSize: 10; wrapMode: Text.WordWrap
                    maximumLineCount: 6; elide: Text.ElideRight; textFormat: Text.PlainText
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.9";
                    Layout.fillWidth: true; visible: root.importMessages.length > 0
                    text: "Visa importresultat"; onClicked: importReport.open()
                }
                RowLayout {
                    Layout.fillWidth:true
                    AtlasButton {objectName:"knowledgeStudyOpen";Layout.fillWidth:true;text:"Studieguide och kurs";enabled:!root.importBusy;onClicked:studyPanel.open()}
                    AtlasButton {objectName:"knowledgeCollectionButton";Layout.fillWidth:true;text:"Granska samling";enabled:!root.importBusy;onClicked:collectionPicker.open()}
                    AtlasButton {objectName:"knowledgeCollectionHistoryButton";text:"Historik";enabled:!root.importBusy;onClicked:root.collectionRequest({op:"collection-history"})}
                }
                AtlasButton {objectName:"knowledgeCollectionCatalogButton";Layout.fillWidth:true;text:"Bok- och kurskatalog";enabled:!root.importBusy
                    onClicked:root.collectionRequest({op:"collection-catalog",query:root.collectionCatalogQuery})}
            }
        }

        Rectangle {
            id: stage
            x: root.leftWidth > 0 ? root.leftWidth + 12 : 0
            width: Math.max(120, parent.width - x - (root.rightWidth > 0 ? root.rightWidth + 12 : 0))
            height: parent.height
            color: RuntimeTheme.GGTheme.canvas; radius: 8; clip: true; border.color: RuntimeTheme.GGTheme.line

            KnowledgeRasterView { property string uiColorScope: "ui.widget.KnowledgeSurface.KnowledgeRasterView.10";
                id: raster
                anchors.fill: parent
                anchors.topMargin: root.pageView ? (root.readerAvailable ? Math.max(158,readerTools.y+readerTools.height+8) : 80) : 0
                anchors.bottomMargin: root.pageView ? 66 : timelineControls.visible ? timelineControls.height : 0
                pdfPaper: !!root.pageView && root.pageView.page_surface === "PDF_DEFAULT_WHITE"
                visible: root.mode === "BILD" && !root.showingText
                imageSource: root.pageView ? String(root.pageView.image_url || "") : String(root.scene.image_url || "")
                hotspots: root.pageView ? [] : root.displayedHotspots
                selectedHotspotId: root.selectedHotspot ? String(root.selectedHotspot.id || "") : ""
                onHotspotActivated: function(hotspot) { root.selectHotspot(hotspot) }
                onImageReadyChanged:if(imageReady)root.readerImageReady()
                Connections {
                    target:raster;ignoreUnknownSignals:true
                    function onTransformMeasured(elapsed){var metrics=Object.assign({},root.readerMetrics);metrics.zoom_ms=elapsed;root.readerMetrics=metrics}
                    function onRegionSelected(rect){root.selectReaderRegion({rect:rect})}
                }
            }
            Loader {
                id: livingViewer
                objectName: "knowledgeLivingViewLoader"
                anchors.fill: parent
                anchors.topMargin: 73
                anchors.bottomMargin: 50
                active: root.visible && root.mode === "LIVING" && root.livingAvailable
                source: Qt.resolvedUrl("KnowledgeLivingView.qml")
                onLoaded: {
                    var partId = root.selectedHotspot ? String(root.selectedHotspot.id || "") : ""
                    if (partId) item.selectPart(partId)
                    if (root.narrow)
                        root.detailsVisible = false
                }
                onStatusChanged: {
                    if (status === Loader.Error)
                        Qt.callLater(root.livingFallback)
                }
            }
            Binding {
                target: livingViewer.item
                property: "scenePreset"
                value: root.livingPreset
                when: livingViewer.item !== null && !!root.livingPreset
                restoreMode: Binding.RestoreNone
            }
            Connections {
                target: livingViewer.item
                function onPartActivated(partId) { root.selectLivingPart(partId) }
                function onUnavailable() { Qt.callLater(root.livingFallback) }
            }
            Rectangle {
                id: timelineControls; objectName: "knowledgeTimelineControls"
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 112
                visible: !!root.scene.timeline && !root.pageView && root.mode === "BILD"
                color: RuntimeTheme.GGTheme.panel
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 8; spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        AtlasButton { objectName: "knowledgeTimelinePlay"; text: root.timelinePlaying ? "Paus" : "Spela"; enabled: !root.sceneStale; onClicked: { if (root.sceneTime >= root.scene.timeline.duration_seconds) root.sceneTime = 0; root.timelinePlaying = !root.timelinePlaying } }
                        Slider { objectName: "knowledgeTimelineSeek"; Layout.fillWidth: true; from: 0; to: Number((root.scene.timeline || {}).duration_seconds || 1); value: root.sceneTime; enabled: !root.sceneStale; onMoved: { root.timelinePlaying = false; root.sceneTime = value } }
                        GGText { colorKey: "ui.KnowledgeSurface.timelineTime"; text: root.sceneTime.toFixed(2) + " s"; color: root.muted; font.pixelSize: 11 }
                    }
                    GGText { colorKey: "ui.KnowledgeSurface.timelineScope"; Layout.fillWidth: true; text: root.sceneStale ? "Källan har ändrats. Tidslinjen är stoppad tills underlaget har kontrollerats." : ((root.scene.timeline || {}).illustrative || root.scene.illustrative ? "Illustrativt, författat förlopp – inte uppmätt fysik." : "Författad tidslinje med källhänvisningar – inte en fysikmodell."); color: root.muted; font.pixelSize: 10; wrapMode: Text.WordWrap }
                    ListView {
                        objectName: "knowledgeTimelineIndicators"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                        orientation: ListView.Horizontal; spacing: 12; model: root.timelineState.indicators || []
                        ScrollBar.horizontal: GgScrollBar {}
                        delegate: GGText { colorKey: "ui.KnowledgeSurface.timelineIndicator"; required property var modelData; width: Math.max(145, contentWidth); text: String(modelData.label) + ": " + Number(modelData.value).toFixed(2) + " " + String(modelData.unit || ""); textFormat: Text.PlainText; color: root.gold; font.pixelSize: 12 }
                    }
                }
            }

            Flickable {
                id: sourceTextViewport
                objectName: "knowledgeSourceTextViewport"
                anchors.fill: parent; anchors.topMargin: root.readerAvailable && root.pageView ? Math.max(158,readerTools.y+readerTools.height+8) : 80; anchors.bottomMargin: 66
                visible: root.mode === "BILD" && root.showingText
                contentWidth: width
                contentHeight: sourceText.implicitHeight + 36
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.KnowledgeSurface.GgScrollBar.11";}
                TextEdit {
                    id: sourceText
                    objectName: "knowledgeSourceText"
                    x: 25; y: 14; width: parent.width - 50
                    // Hidden raster mode still owns exact text selection for later field capture.
                    text: root.pageView ? String(root.pageView.text || "") : ""
                    textFormat: TextEdit.PlainText
                    color: RuntimeTheme.GGTheme.text; selectionColor: RuntimeTheme.GGTheme.edge; selectedTextColor: RuntimeTheme.GGTheme.bright
                    font.pixelSize: 13; wrapMode: TextEdit.Wrap
                    readOnly: true; selectByMouse: true
                }
            }

            Column {
                id:readerTools;objectName:"knowledgeReaderTools";anchors.top:parent.top;anchors.topMargin:78;anchors.left:parent.left;anchors.leftMargin:14
                width:parent.width-28;spacing:4;visible:root.readerAvailable && !!root.pageView && root.mode==="BILD"
                Flow { width:parent.width;spacing:5
                    AtlasButton { objectName:"knowledgePageTextToggle";text:root.showingText?"Sidbild":"Text";enabled:root.pageView && !!root.pageView.image_url;onClicked:root.pageTextMode=!root.pageTextMode }
                    AtlasButton { objectName:"knowledgeReadPage";text:root.pageView && (root.readerProgress.read_pages || []).indexOf(Number(root.pageView.page))>=0?"Läst ✓":"Markera läst";onClicked:root.markReaderPage() }
                    AtlasButton { objectName:"knowledgeResumeReading";text:"Fortsätt";enabled:!!root.readerProgress.position;onClicked:root.resumeReader() }
                    AtlasButton {objectName:"knowledgeFieldLabelSelection";text:"Etikett";visible:root.showingText;onClicked:root.fieldCapture("label")}
                    AtlasButton {objectName:"knowledgeFieldValueSelection";text:"Värde";visible:root.showingText;onClicked:root.fieldCapture("value")}
                    AtlasButton { objectName:"knowledgeOcrRun";text:root.ocrBusy?"OCR pågår…":"OCR";visible:!!root.pageView && !!root.pageView.needs_ocr && !!root.surfaceHost && typeof root.surfaceHost.knowledgeOcr==="function";enabled:!root.importBusy;onClicked:root.runOcr() }
                    AtlasButton { objectName:"knowledgeOcrCancel";text:"Avbryt OCR";visible:root.ocrBusy;onClicked:if(root.surfaceHost && typeof root.surfaceHost.knowledgeOcrCancel==="function")root.surfaceHost.knowledgeOcrCancel() }
                    AtlasButton { objectName:"knowledgeReaderMetrics";text:"Mätning";onClicked:readerMetricsDialog.open() }
                }
                GGText { objectName:"knowledgeReadProgress";width:parent.width;color:root.muted;font.pixelSize:10;wrapMode:Text.WordWrap
                    text:Number(root.readerProgress.read || 0)+" lästa · "+Number(root.readerProgress.remaining || 0)+" kvar · sidtak "+Number(root.pageView?root.pageView.page_cap || 512:512)+" (hela importen avvisas över taket)"+(root.pageView && root.pageView.needs_ocr?" · Originalet saknar textlager; OCR visas separat.":"")
                }
                GGText { width:parent.width;color:root.muted;font.pixelSize:9;wrapMode:Text.WordWrap;text:root.pageView && root.pageView.text_layer==="OCR"?"OCR · "+root.pageView.ocr.engine+" · faktiskt språk "+root.pageView.ocr.language+" · raster "+root.pageView.ocr.width+"×"+root.pageView.ocr.height+" · maskinläst text, kontrollera originalet.":"Originalets sidbild bevarar formler, tabeller och linjer. Text/Markdown bevarar inte layout. Skift+dra markerar en bildregion." }
            }

            Item {
                id: mapView
                anchors.fill: parent; anchors.topMargin: 70; anchors.bottomMargin: 58
                visible: root.mode === "KARTA"
                Canvas {
                    id: graph
                    anchors.fill: parent
                    onWidthChanged: requestPaint()
                    onHeightChanged: requestPaint()
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        var nodes = root.graphNodes
                        var positions = {}
                        for (var n = 0; n < nodes.length; ++n) positions[String(nodes[n].id)] = root.graphPoint(n)
                        var edges = root.payload.edges || []
                        ctx.lineWidth = 1
                        ctx.strokeStyle = RuntimeTheme.GGTheme.edge
                        for (var i = 0; i < Math.min(400, edges.length); ++i) {
                            var from = positions[String(edges[i].source)]
                            var to = positions[String(edges[i].target)]
                            if (from && to) { ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.lineTo(to.x, to.y); ctx.stroke() }
                        }
                    }
                }
                Repeater {
                    model: root.graphNodes
                    delegate: Button { property string uiColorScope: "ui.control.KnowledgeSurface.10";
                        id: graphNode
                        objectName:"knowledgeGraphNode"+String(modelData.id)
                        required property var modelData
                        required property int index
                        readonly property var point: root.graphPoint(index)
                        x: point.x - width / 2; y: point.y - height / 2
                        width: modelData.kind === "SOURCE" || modelData.kind === "OBJECT" ? 34 : 20
                        height: width
                        padding: 0; hoverEnabled: true
                        Accessible.name: String(modelData.label || "Begrepp")
                        background: Rectangle {
                            radius: graphNode.width / 2
                            color: graphNode.modelData.kind === "OBJECT" ? RuntimeTheme.GGTheme.dim
                                : (graphNode.modelData.kind === "SOURCE" ? RuntimeTheme.GGTheme.edge : RuntimeTheme.GGTheme.edge)
                            border.color: graphNode.hovered || (root.selectedNode && root.selectedNode.id === graphNode.modelData.id)
                                ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.muted
                        }
                        contentItem: Item {}
                        GGText { colorKey: "ui.KnowledgeSurface.12";
                            anchors.top: parent.bottom; anchors.topMargin: 5; anchors.horizontalCenter: parent.horizontalCenter
                            text: String(graphNode.modelData.label || "")
                            textFormat: Text.PlainText; color: graphNode.hovered ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.text
                            font.pixelSize: 10; width: 104; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                        }
                        onClicked: root.selectGraphNode(modelData)
                    }
                }
                GGText { colorKey: "ui.KnowledgeSurface.13";
                    anchors.centerIn: parent; width: parent.width - 50
                    visible: root.graphNodes.length === 0
                    text: "Lägg till material för att se begrepp och källor här."
                    color: root.muted; font.pixelSize: 14; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                }
            }

            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                height: 95
                gradient: Gradient { GradientStop { position: 0; color: "#f00c0c0c" } GradientStop { position: 1; color: "#000c0c0c" } }
            }
            Column {
                anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 19
                width: Math.max(0, parent.width - sceneModes.width - 43); spacing: 5
                GGText { colorKey: "ui.KnowledgeSurface.14";
                    text: root.pageView ? "KÄLLSIDA · " + String(root.pageView.page || 1)
                        : (root.scene.illustrative ? "ILLUSTRATIVT EXEMPEL" : "DITT MATERIAL")
                    width: parent.width; elide: Text.ElideRight
                    color: root.scene.illustrative && !root.pageView ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.positive
                    font.pixelSize: 9; font.letterSpacing: 1.5
                }
                GGText { colorKey: "ui.KnowledgeSurface.15";
                    width: parent.width
                    text: root.mode === "KARTA" ? "Samband i materialet" : (root.pageView ? root.selectionTitle : String(root.scene.title || "Kunskapsvärld"))
                    color: RuntimeTheme.GGTheme.bright; font.pixelSize: root.compact ? 18 : 23; elide: Text.ElideRight; textFormat: Text.PlainText
                }
            }
            Row {
                id: sceneModes
                anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 14; spacing: 5
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.11"; text: "Bild"; active: root.mode === "BILD"; onClicked: root.showRaster() }
                AtlasButton {
                    objectName: "knowledgeLivingViewButton"
                    text: "Levande bild"
                    visible: root.livingAvailable
                    active: root.mode === "LIVING"
                    onClicked: {
                        root.notice = ""
                        root.mode = "LIVING"
                    }
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.12"; text: "Karta"; active: root.mode === "KARTA"; onClicked: { root.mode = "KARTA"; graph.requestPaint() } }
            }

            Row {
                anchors.left: parent.left; anchors.bottom: timelineControls.visible ? timelineControls.top : parent.bottom; anchors.margins: 14
                spacing: 5
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.13"; objectName: "knowledgeBack"; text: "‹ Tillbaka"; onClicked: root.back() }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.14";
                    objectName: "knowledgeZoomOut"; text: "−"; visible: root.mode === "BILD" && !root.showingText
                    implicitWidth: 32; onClicked: raster.zoomAt(0.8, raster.width / 2, raster.height / 2)
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.15";
                    objectName: "knowledgeZoomReset"; text: Math.round(raster.zoom * 100) + "%"; visible: root.mode === "BILD" && !root.showingText
                    onClicked: raster.resetView()
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.16";
                    objectName: "knowledgeZoomIn"; text: "+"; visible: root.mode === "BILD" && !root.showingText
                    implicitWidth: 32; onClicked: raster.zoomAt(1.25, raster.width / 2, raster.height / 2)
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.17";
                    text: "Punkter"; active: raster.annotationsVisible
                    visible: root.mode === "BILD" && !root.pageView && stage.width > 490
                    onClicked: raster.annotationsVisible = !raster.annotationsVisible
                }
            }

            Row {
                anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 14
                spacing: 5; visible: root.pageView !== null && root.mode === "BILD"
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.18";
                    text: "‹"; implicitWidth: 30
                    enabled: !root.pageBusy && root.pageView && Number(root.pageView.page) > 1
                    onClicked: root.openPageRevision(root.pageView.source_id, Number(root.pageView.page) - 1, root.pageView.pinned_revision)
                }
                GGText { colorKey: "ui.KnowledgeSurface.16";
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.pageView ? root.pageView.page + " / " + root.pageView.pages : ""
                    color: root.ink; font.pixelSize: 11
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.19";
                    text: "›"; implicitWidth: 30
                    enabled: !root.pageBusy && root.pageView && Number(root.pageView.page) < Number(root.pageView.pages)
                    onClicked: root.openPageRevision(root.pageView.source_id, Number(root.pageView.page) + 1, root.pageView.pinned_revision)
                }
            }

            DropArea {
                id: drop
                anchors.fill: parent
                onDropped: function(event) {
                    if (event.hasUrls) { root.importFiles(event.urls); event.acceptProposedAction() }
                }
                Rectangle {
                    anchors.fill: parent; anchors.margins: 8
                    visible: drop.containsDrag
                    color: "#d9212121"; radius: 6; border.width: 2; border.color: root.gold
                    GGText { colorKey: "ui.KnowledgeSurface.17"; anchors.centerIn: parent; text: "Släpp materialet här"; color: root.ink; font.pixelSize: 20 }
                }
            }
        }

        Rectangle {
            id: details
            x: root.narrow ? Math.max(0, content.width - width) : content.width - width
            width: root.narrow ? Math.min(290, content.width - 32) : root.rightWidth
            height: parent.height
            visible: root.detailsVisible && !root.bodySourceOpen
            z: root.narrow ? 11 : 1
            color: root.narrow ? "#f01a1a1a" : RuntimeTheme.GGTheme.panel; radius: 7; border.color: RuntimeTheme.GGTheme.hover
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 17; spacing: 13
                RowLayout {
                    Layout.fillWidth: true
                    GGText { colorKey: "ui.KnowledgeSurface.18"; Layout.fillWidth: true; text: "NÄRMARE"; color: root.muted; font.pixelSize: 10; font.letterSpacing: 1.5 }
                    AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.20"; visible: root.narrow; text: "Stäng"; implicitHeight: 26; onClicked: root.detailsVisible = false }
                }
                GGText { colorKey: "ui.KnowledgeSurface.19";
                    Layout.fillWidth: true
                    text: root.selectionTitle; textFormat: Text.PlainText
                    color: root.ink; font.pixelSize: 23; wrapMode: Text.WordWrap
                    maximumLineCount: 3; elide: Text.ElideRight
                }
                Rectangle { Layout.fillWidth: true; height: 2; color: RuntimeTheme.GGTheme.dim }
                GGText { colorKey: "ui.KnowledgeSurface.20";
                    Layout.fillWidth: true
                    text: root.selectionSummary
                    textFormat: Text.PlainText
                    color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap
                    maximumLineCount: root.selectedObject ? 8 : 5; elide: Text.ElideRight
                }
                GGText { colorKey: "ui.KnowledgeSurface.sourceFormat";
                    objectName: "knowledgeSourceFormat"
                    Layout.fillWidth: true
                    visible: !!root.selectedNode && !!root.selectedNode.format_info
                    text: root.importFormatLabel(root.selectedNode ? root.selectedNode.format_info : null)
                    textFormat: Text.PlainText
                    color: root.muted; font.pixelSize: 10; wrapMode: Text.WordWrap
                }
                GGText { colorKey: "ui.KnowledgeSurface.21";
                    objectName: "knowledgeStaleNotice"
                    Layout.fillWidth: true
                    visible: root.sceneStale && !root.selectedNode && !root.pageView
                    text: String(root.scene.notice || "Källorna har ändrats sedan den här vyn skapades. Hänvisningarna behöver kontrolleras på nytt.")
                    color: RuntimeTheme.GGTheme.accent; font.pixelSize: 12; wrapMode: Text.WordWrap
                    textFormat: Text.PlainText
                }
                GGText {
                    objectName:"knowledgeCollectionReadingNotice";Layout.fillWidth:true
                    visible:!!root.collectionReadingContext && !!root.pageView
                        && root.pageView.source_id===root.collectionReadingContext.source_id
                        && root.pageView.revision===root.collectionReadingContext.revision
                    text:root.collectionReadingContext ? (root.collectionReadingContext.older
                        ? "Äldre lokal läskopia; senaste sparade referens har ändrad metadata. Läsningens ursprungliga uppgifter:\n"
                        : "Lokal läskopias uppgifter vid import:\n")
                        +root.collectionBibliographyText(root.collectionReadingContext.provenance) : ""
                    color:root.muted;wrapMode:Text.WordWrap;textFormat:Text.PlainText
                }
                Repeater {
                    model:root.selectedCollectionMemberships
                    delegate:AtlasButton {
                        required property var modelData
                        Layout.fillWidth:true
                        text:"Samlingsdel · "+String(modelData.key || modelData.part_key || "okänd")
                        onClicked:root.collectionRequest({op:"collection-history",batch_id:modelData.batch_id})
                    }
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.21";
                    objectName: "knowledgeFocusDetail"
                    Layout.fillWidth: true; visible: !!root.selectedHotspot && root.mode === "BILD"
                    text: "Zooma in på detaljen"
                    onClicked: {
                        var selected = root.selectedHotspot
                        var current = root.displayedHotspots.find(function(point) {
                            return point.id === selected.id
                        }) || selected
                        raster.focusPoint(current.x, current.y, 2.7)
                        if (root.narrow) root.detailsVisible = false
                    }
                }
                GGText { colorKey: "ui.KnowledgeSurface.22";
                    Layout.fillWidth: true
                    text: root.selectedObject ? "OBJEKT OCH KÄLLOR" : (root.passages.length ? "KÄLLOR OCH SIDOR"
                        : (root.scene.illustrative && !root.selectedNode ? "OM EXEMPLET" : "KÄLLUNDERLAG"))
                    color: root.muted; font.pixelSize: 10; font.letterSpacing: 1
                }
                RowLayout {
                    Layout.fillWidth: true
                    AtlasButton { text: root.selectedObject ? "Källor och länkar" : "Källsidor"; active: !root.showRelations; onClicked: root.showRelations = false }
                    AtlasButton { objectName: "knowledgeRelationsButton"; text: "Samband (" + root.selectedRelations.length + ")"; active: root.showRelations; onClicked: root.showRelations = true }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: !root.showRelations && !!root.primaryOccurrence
                    spacing: 6
                    GGText { text: "Visas också i"; color: root.muted; font.pixelSize: 11 }
                    AtlasButton {
                        objectName: "knowledgeObjectOccurrence0"
                        Layout.fillWidth: true
                        text: root.primaryOccurrence ? String(root.primaryOccurrence.title)
                            + (root.primaryOccurrence.stale ? " · källan har ändrats" : "") : ""
                        enabled: !!root.primaryOccurrence && !root.primaryOccurrence.stale
                        onClicked: root.followObjectOccurrence(root.primaryOccurrence)
                    }
                }
                GGText { colorKey: "ui.KnowledgeSurface.relationScope"; visible: root.showRelations; Layout.fillWidth: true; text: "Citatkoppling, tolkning och motsägelse hålls isär. Kontrollerad citatidentitet innebär inget automatiskt faktagodkännande."; color: root.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                ListView {
                    objectName: "knowledgeRelationsList"; visible: root.showRelations
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 14; model: root.selectedRelations
                    ScrollBar.vertical: GgScrollBar {}
                    delegate: Column {
                        required property var modelData; width: ListView.view.width; spacing: 6
                        GGText { colorKey: "ui.KnowledgeSurface.relationClaim"; width: parent.width; text: modelData.claim; textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        AtlasButton { objectName:"knowledgeRelationReview";text:"Granska eller rätta";onClicked:root.openGraphReview(modelData) }
                        GGText { colorKey: "ui.KnowledgeSurface.relationState"; width: parent.width; text: root.relationLabel(modelData.relation_type) + " · " + root.relationLabel(modelData.status); color: root.gold; font.pixelSize: 11; wrapMode: Text.WordWrap }
                        Repeater {
                            model: modelData.citations || []
                            delegate: Column {
                                required property var modelData; width: parent.width; spacing: 5
                                GGText { colorKey: "ui.KnowledgeSurface.relationQuote"; width: parent.width; text: String(modelData.quote || "").slice(0, 320) + (String(modelData.quote || "").length > 320 ? "…" : ""); textFormat: Text.PlainText; color: root.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                                AtlasButton { text: modelData.revision ? "Öppna sparad källsida" : "Öppna källsidan"; enabled: !root.pageBusy; onClicked: root.openPageRevision(String(modelData.source_id), Number(modelData.page || 1), modelData.revision) }
                                AtlasButton { objectName: "knowledgeRelationCompare"; text: "Jämför original"; visible: !!modelData.revision; enabled: !root.comparisonBusy; onClicked: root.compareCitation(modelData) }
                                AtlasButton { text: "Öppna aktuell källsida"; visible: !!modelData.stale; enabled: !root.pageBusy; onClicked: root.openPage(String(modelData.source_id), Number(modelData.page || 1)) }
                            }
                        }
                    }
                    GGText { colorKey: "ui.KnowledgeSurface.noRelations"; visible: !root.selectedRelations.length; width: parent.width; text: "Inga källbundna samband har registrerats för det valda materialet."; color: root.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                }
                ListView {
                    id: passageList
                    visible: !root.showRelations
                    objectName: "knowledgePassageList"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true; spacing: 13; model: root.passages
                    function resetScroll() {
                        forceLayout()
                        positionViewAtBeginning()
                    }
                    onModelChanged: Qt.callLater(resetScroll)
                    ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.KnowledgeSurface.GgScrollBar.23";}
                    header: Column {
                        width: passageList.width; spacing: 8
                        onHeightChanged: Qt.callLater(passageList.resetScroll)
                        Repeater {
                            model: root.otherOccurrences.filter(function(row) { return row !== root.primaryOccurrence })
                            delegate: AtlasButton {
                                required property var modelData
                                required property int index
                                objectName: "knowledgeObjectOccurrence" + (index + 1)
                                width: parent.width
                                text: String(modelData.title) + (modelData.stale ? " · källan har ändrats" : "")
                                enabled: !modelData.stale
                                onClicked: root.followObjectOccurrence(modelData)
                            }
                        }
                        Column {
                            width: parent.width; visible: !!root.objectReference; spacing: 7
                            GGText { colorKey: "ui.KnowledgeSurface.livingSource";
                                objectName: "knowledgeLivingSource"
                                width: parent.width
                                text: root.objectReference ? "OpenStax · Biology 2e · " + root.objectReference.chapter
                                    + "\n" + root.objectReference.section : ""
                                textFormat: Text.PlainText
                                color: root.muted; font.pixelSize: 12; wrapMode: Text.WordWrap
                            }
                            AtlasButton {
                                text: "Öppna läroboken"
                                onClicked: {
                                    var url = root.objectReference ? String(root.objectReference.url) : ""
                                    if (url.startsWith("https://openstax.org/books/biology-2e/pages/")) Qt.openUrlExternally(url)
                                }
                            }
                        }
                        GGText {
                            width: parent.width; visible: root.objectRelations.length > 0
                            text: "Relaterade objekt"; color: root.muted; font.pixelSize: 11
                        }
                        Repeater {
                            model: root.objectRelations
                            delegate: AtlasButton {
                                required property var modelData
                                width: parent.width
                                text: (modelData.kind === "HAS_PART" ? "Har del: " : modelData.kind === "PART_OF" ? "Del av: " : "")
                                    + String(modelData.label) + (modelData.stale ? " · källan har ändrats" : "")
                                enabled: !modelData.stale
                                onClicked: root.openKnowledgeObject(modelData.key)
                            }
                        }
                        GGText {
                            width: parent.width; visible: root.objectMentions.length > 0
                            text: "Omnämns i materialet"; color: root.muted; font.pixelSize: 11
                        }
                        Repeater {
                            model: root.objectMentions
                            delegate: AtlasButton {
                                required property var modelData
                                width: parent.width; text: String(modelData.title) + " · s. " + Number(modelData.page)
                                enabled: !root.pageBusy
                                onClicked: root.openObjectSource(modelData.source_id, modelData.page)
                            }
                        }
                        Repeater {
                            model: root.additionalClaims
                            delegate: GGText {
                                required property var modelData
                                width: parent.width; text: String(modelData.text) + (modelData.stale ? " · äldre källversion" : ""); textFormat: Text.PlainText
                                color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap
                            }
                        }
                        GGText { colorKey: "ui.KnowledgeSurface.25";
                            width: parent.width; visible: passageList.count === 0 && !root.selectedObject
                            text: root.scene.illustrative && !root.selectedNode
                                ? "Illustrationen visar hur navigationen fungerar. Den är inte ett mätresultat eller hämtad ur dina dokument. Lägg till eget material för källbelagda förklaringar."
                                : "Ingen textkälla är kopplad till den här detaljen ännu. En bild i sig verifierar inte ett påstående."
                            color: root.muted; font.pixelSize: 12; wrapMode: Text.WordWrap
                        }
                        Item { visible: !!root.selectedObject && passageList.count > 0; height: 4; width: 1 }
                    }
                    delegate: Column {
                        required property var modelData
                        required property int index
                        width: ListView.view.width; spacing: 7
                        GGText { colorKey: "ui.KnowledgeSurface.23";
                            width: parent.width
                            text: String(modelData.source_title || modelData.title || "Källa") + " · s. " + Number(modelData.page || 1)
                                + (modelData.stale ? " · källan har ändrats" : "")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; wrapMode: Text.WordWrap
                        }
                        GGText { colorKey: "ui.KnowledgeSurface.24";
                            width: parent.width
                            text: String(modelData.text || modelData.quote || "")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.text; font.pixelSize: 12; wrapMode: Text.WordWrap
                        }
                        AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.22";
                            objectName: "knowledgeSavedSource" + index
                            text: modelData.revision ? "Öppna sparad källsida" : "Öppna källsidan ↗"
                            visible: !!modelData.source_id
                            enabled: !root.pageBusy
                            onClicked: {
                                if (root.selectedObject) root.openObjectSource(modelData.source_id, modelData.page || 1, modelData.revision)
                                else root.openPageRevision(String(modelData.source_id), Number(modelData.page || 1), modelData.revision)
                                if (root.narrow) root.detailsVisible = false
                            }
                        }
                        AtlasButton {
                            objectName: "knowledgeCompareSource" + index
                            text: "Jämför original"; visible: !!modelData.revision
                            enabled: !root.comparisonBusy; onClicked: root.compareCitation(modelData)
                        }
                        AtlasButton {
                            objectName: "knowledgeCurrentSource" + index
                            text: "Öppna aktuell källsida"
                            visible: !!modelData.source_id && !!modelData.stale
                            enabled: !root.pageBusy
                            onClicked: {
                                if (root.selectedObject) root.openObjectSource(modelData.source_id, modelData.page || 1)
                                else root.openPage(String(modelData.source_id), Number(modelData.page || 1))
                                if (root.narrow) root.detailsVisible = false
                            }
                        }
                        Rectangle { width: parent.width; height: 1; color: RuntimeTheme.GGTheme.line }
                    }
                }
                GGText { colorKey: "ui.KnowledgeSurface.26";
                    Layout.fillWidth: true
                    visible: root.mode === "KARTA"
                    text: "Linjer visar ordomnämnanden och separata källbundna påståenden. Granska graf visar ursprung och revisioner."
                    color: root.muted; font.pixelSize: 11; wrapMode: Text.WordWrap
                }
                GGText { colorKey: "ui.KnowledgeSurface.27";
                    Layout.fillWidth: true
                    visible: !!root.selectedDetail.passages_limited
                    text: "Visar " + root.passages.length + " av " + Number(root.selectedDetail.total_passages || 0)
                        + " källsidor. Öppna en källsida för att bläddra vidare."
                    color: root.muted; font.pixelSize: 11; wrapMode: Text.WordWrap
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.23";
                    objectName: "knowledgeExplainButton"
                    Layout.fillWidth: true; text: "Förbered fråga med källor"
                    enabled: root.canPrepareQuestion
                    onClicked: root.explainSelection()
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.24";
                    objectName: "knowledgeVisualizeButton"
                    Layout.fillWidth: true; text: "Förbered visuell förklaring"; accent: true
                    enabled: root.canPrepareQuestion
                    onClicked: root.visualizeSelection()
                }
            }
        }
    }

    KnowledgeBodyView { property string uiColorScope: "ui.widget.KnowledgeSurface.KnowledgeBodyView.27";
        id: bodyView
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: header.bottom; anchors.bottom: footer.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 18; anchors.bottomMargin: 10
        visible: root.mode === "KROPP"
        surfaceHost: root.surfaceHost
        onRequestSourcePage: function(sourceId, page) {
            root.bodySourceOpen = true
            root.bodySourceTitle = String(bodyView.currentTopic.label || bodyView.bundle.title || "WEST")
            root.viewRevision += 1
            root.mode = "BILD"
            root.openPage(sourceId, page)
        }
    }

    RowLayout {
        id: footer
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.leftMargin: 17; anchors.rightMargin: 17; anchors.bottomMargin: 10
        height: 20; spacing: 12
        Rectangle { GGColorTarget { colorKey: "ui.fill.KnowledgeSurface.2"; } width: 5; height: 5; radius: 2.5; color: root.importBusy || root.pageBusy ? root.gold : RuntimeTheme.GGTheme.positive }
        GGText { colorKey: "ui.KnowledgeSurface.28";
            Layout.fillWidth: true; elide: Text.ElideRight
            text: root.notice || (root.mode === "KARTA" ? "Klicka på en källa eller ett begrepp"
                : root.mode === "LIVING" ? (root.selectedHotspot ? "Klicka på samma del igen för att lägga tillbaka den"
                    : "Hovra för att läsa · klicka för att öppna en del")
                : "Scrolla för att zooma · dra för att flytta · klicka för att utforska")
            color: root.muted; font.pixelSize: 11; textFormat: Text.PlainText
        }
        GGText { colorKey: "ui.KnowledgeSurface.29"; visible: !root.narrow; text: "Navigation utan AI-kostnad"; color: RuntimeTheme.GGTheme.positive; font.pixelSize: 11 }
    }

    Timer { id: searchDelay; interval: 220; onTriggered: root.refresh() }
}
