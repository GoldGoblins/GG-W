
import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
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
    property var payload: ({nodes: [], edges: [], sources: [], hits: [], counts: {}})
    property var selectedNode: null
    property var selectedHotspot: null
    property var selectedObject: null
    property var selectedDetail: ({passages: []})
    property var pageView: null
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
                               page: citation.page, quote: citation.quote, stale: citation.stale})
        return rows
    }
    readonly property var selectedRelations: root.selectedNode ? (root.selectedDetail.relations || []) : (root.payload.relations || [])
    readonly property real leftWidth: !browserVisible || narrow || bodySourceOpen ? 0 : (compact ? 180 : 214)
    readonly property real rightWidth: !detailsVisible || narrow || bodySourceOpen ? 0 : (compact ? 238 : 284)
    readonly property bool showingText: !!root.pageView && root.pageView.status === "TEXT_READY"
    readonly property bool sceneStale: !!root.scene.stale || !!root.scene.source_changed
    readonly property bool canPrepareQuestion: Number((root.payload.counts || {}).sources || 0) > 0
        && (!root.sceneStale || root.selectedNode !== null || root.pageView !== null)

    function parse(raw) {
        try { return JSON.parse(String(raw || "{}")) } catch (err) { return {status: "ERROR"} }
    }

    function relationLabel(value) {
        var labels = {SUPPORTS: "Stöd", CONTRADICTS: "Motsägelse", INTERPRETATION: "Tolkning",
            SOURCE_BOUND: "Källbundet citat", PROPOSED: "Föreslagen tolkning", STALE: "Källan har ändrats", UNAVAILABLE: "Källan saknas"}
        return labels[value] || String(value || "Okänt")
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
            SELECT_ONE_TO_32_FILES: "Välj högst 32 filer åt gången."
        }
        return labels[String(reason || "")] || String(reason || "Filen kunde inte läsas.")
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
        root.payload = result
        if (root.selectedObject)
            root.selectedObject = root.lookupObject(root.selectedObject.key)
        if (root.selectedNode && root.selectedNode.id && root.surfaceHost && root.surfaceHost.knowledgeDetail) {
            var currentDetail = parse(root.surfaceHost.knowledgeDetail(String(root.selectedNode.id)))
            root.selectedDetail = currentDetail.status === "ERROR" ? {passages: [], relations: []} : currentDetail
        }
        if (root.pageView) {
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
        root.importBusy = root.surfaceHost.knowledgeImport(JSON.stringify(paths))
        root.notice = root.importBusy ? "Läser ditt material…" : "Importen kunde inte starta."
    }

    function selectNode(id, remember, sourcePage) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgeDetail) return
        var detail = parse(root.surfaceHost.knowledgeDetail(String(id)))
        if (!detail.node) { root.notice = String(detail.message || detail.reason || "Detaljen kunde inte öppnas."); return }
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
            var sourceId = String(detail.source_id || detail.node.source_id || detail.node.id || "")
            if (sourceId) root.openPage(sourceId, Number(sourcePage || 1))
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
            page: root.pageView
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

    function openObjectSource(sourceId, page) {
        if (root.pageBusy) return
        root.requestSourcePage(String(sourceId), Number(page), !root.pageView)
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
        root.requestSourcePage(sourceId, page, false)
    }

    function requestSourcePage(sourceId, page, rememberObject) {
        if (!root.surfaceHost || !root.surfaceHost.knowledgePage) return
        var request = {source_id: String(sourceId), page: Number(page || 1), revision: root.viewRevision,
                       rememberObject: !!rememberObject}
        if (root.pageBusy) { root.queuedPage = request; return }
        root.requestedPage = request
        root.pageBusy = root.surfaceHost.knowledgePage(request.source_id, request.page)
        if (!root.pageBusy) root.requestedPage = null
        if (root.pageBusy) root.notice = "Öppnar källsidan…"
    }

    function back() {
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
            else if (entry.nodeId) root.selectNode(entry.nodeId, false, entry.page ? entry.page.page : 1)
            else {
                root.selectedObject = root.lookupObject(entry.objectKey)
                if (entry.mode === "KARTA" || (entry.mode === "LIVING" && root.livingAvailable)) root.mode = entry.mode
            }
            root.objectHistory = history
            if (entry.page && !entry.nodeId) root.openPage(entry.page.source_id, entry.page.page)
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

    Component.onCompleted: refresh()
    onSurfaceHostChanged: if (surfaceHost) refresh()
    onVisibleChanged: if (visible) refresh()

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onKnowledgeUpdated(raw) {
            var result = root.parse(raw)
            if (result.nodes) root.applySnapshot(result)
        }
        function onKnowledgeImportFinished(raw) {
            var result = root.parse(raw)
            root.importBusy = false
            var imported = Number(result.imported || result.imported_count || 0)
            var cached = Number(result.cached || 0)
            var errors = Number(result.errors || (result.status === "ERROR" ? 1 : 0))
            root.importSummary = imported + " nya · " + cached + " återanvända · " + errors + " kunde inte läsas"
            if (result.status === "CODE_MAP_IMPORTED") root.importSummary = "Kodkarta: " + Number((result.counts || {}).files || 0) + " filer · " + Number((result.counts || {}).resolved_edges || 0) + " importkopplingar" + (result.map_status === "MAP_INCOMPLETE" ? " · ofullständig, se fel i underlaget" : "")
            if (result.status === "CANCELLED") root.importSummary = "Inläsningen avbröts. Redan sparat underlag finns kvar."
            var messages = []
            var rows = result.results || []
            for (var i = 0; i < rows.length; ++i) {
                if (rows[i].status === "ERROR") messages.push(String(rows[i].title || "Fil") + ": " + root.reasonLabel(rows[i].reason))
            }
            if (!messages.length && result.status === "ERROR") messages.push(root.reasonLabel(result.reason))
            root.importMessages = messages
            root.notice = root.importSummary + (messages.length ? " · " + messages[0] : "")
            root.refresh()
            if (messages.length) importReport.open()
        }
        function onKnowledgePageReady(raw) {
            var result = root.parse(raw)
            var request = root.requestedPage
            root.requestedPage = null
            root.pageBusy = false
            if (root.queuedPage) {
                var next = root.queuedPage
                root.queuedPage = null
                if (next.revision === root.viewRevision) root.requestSourcePage(next.source_id, next.page, next.rememberObject)
                return
            }
            if (!request || request.revision !== root.viewRevision) return
            if (result.source_id && String(result.source_id) !== request.source_id) return
            if (result.page && Number(result.page) !== request.page) return
            if ((result.status === "PAGE_READY" && result.image_url) || result.status === "TEXT_READY") {
                var currentRevision = root.currentSourceRevision(request.source_id)
                if (!result.revision || !currentRevision || String(result.revision) !== currentRevision) {
                    root.invalidatePage()
                    return
                }
                if (request.rememberObject) root.rememberObjectView()
                root.pageView = result
                root.mode = "BILD"
                root.notice = ""
            } else root.notice = String(result.message || result.reason || "Sidan kunde inte visas som bild.")
        }
    }

    FolderDialog { id: codeMapDialog; title: "Välj kodmapp för strukturell karta"; onAccepted: root.buildCodeMap(String(selectedFolder)) }
    FileDialog {
        id: materialDialog
        title: "Välj kunskapsmaterial eller föremålsbilder"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Kunskapsmaterial (*.pdf *.md *.txt *.rst *.json *.png *.jpg *.jpeg *.webp)", "Alla filer (*)"]
        onAccepted: root.importFiles(selectedFiles)
    }

    Dialog {
        id: importReport
        objectName: "knowledgeImportReport"
        title: "Importresultat"
        modal: true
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
                                text: materialRow.modelData.page ? "Sida " + materialRow.modelData.page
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
                anchors.bottomMargin: timelineControls.visible ? timelineControls.height : 0
                visible: root.mode === "BILD" && !root.showingText
                imageSource: root.pageView ? String(root.pageView.image_url || "") : String(root.scene.image_url || "")
                hotspots: root.pageView ? [] : root.displayedHotspots
                selectedHotspotId: root.selectedHotspot ? String(root.selectedHotspot.id || "") : ""
                onHotspotActivated: function(hotspot) { root.selectHotspot(hotspot) }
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
                anchors.fill: parent; anchors.topMargin: 80; anchors.bottomMargin: 66
                visible: root.mode === "BILD" && root.showingText
                contentWidth: width
                contentHeight: sourceText.implicitHeight + 36
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.KnowledgeSurface.GgScrollBar.11";}
                TextEdit {
                    id: sourceText
                    objectName: "knowledgeSourceText"
                    x: 25; y: 14; width: parent.width - 50
                    text: root.showingText ? String(root.pageView.text || "") : ""
                    textFormat: TextEdit.PlainText
                    color: RuntimeTheme.GGTheme.text; selectionColor: RuntimeTheme.GGTheme.edge; selectedTextColor: RuntimeTheme.GGTheme.bright
                    font.pixelSize: 13; wrapMode: TextEdit.Wrap
                    readOnly: true; selectByMouse: true
                }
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
                        onClicked: root.selectNode(modelData.id)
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
                    onClicked: root.openPage(root.pageView.source_id, Number(root.pageView.page) - 1)
                }
                GGText { colorKey: "ui.KnowledgeSurface.16";
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.pageView ? root.pageView.page + " / " + root.pageView.pages : ""
                    color: root.ink; font.pixelSize: 11
                }
                AtlasButton { property string uiColorScope: "ui.control.KnowledgeSurface.19";
                    text: "›"; implicitWidth: 30
                    enabled: !root.pageBusy && root.pageView && Number(root.pageView.page) < Number(root.pageView.pages)
                    onClicked: root.openPage(root.pageView.source_id, Number(root.pageView.page) + 1)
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
                GGText { colorKey: "ui.KnowledgeSurface.21";
                    objectName: "knowledgeStaleNotice"
                    Layout.fillWidth: true
                    visible: root.sceneStale && !root.selectedNode && !root.pageView
                    text: String(root.scene.notice || "Källorna har ändrats sedan den här vyn skapades. Hänvisningarna behöver kontrolleras på nytt.")
                    color: RuntimeTheme.GGTheme.accent; font.pixelSize: 12; wrapMode: Text.WordWrap
                    textFormat: Text.PlainText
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
                        GGText { colorKey: "ui.KnowledgeSurface.relationState"; width: parent.width; text: root.relationLabel(modelData.relation_type) + " · " + root.relationLabel(modelData.status); color: root.gold; font.pixelSize: 11; wrapMode: Text.WordWrap }
                        Repeater {
                            model: modelData.citations || []
                            delegate: Column {
                                required property var modelData; width: parent.width; spacing: 5
                                GGText { colorKey: "ui.KnowledgeSurface.relationQuote"; width: parent.width; text: String(modelData.quote || "").slice(0, 320) + (String(modelData.quote || "").length > 320 ? "…" : ""); textFormat: Text.PlainText; color: root.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                                AtlasButton { text: modelData.stale ? "Öppna aktuell källsida" : "Öppna källsidan"; enabled: !root.pageBusy; onClicked: root.openPage(String(modelData.source_id), Number(modelData.page || 1)) }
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
                            text: modelData.stale ? "Öppna aktuell källsida" : "Öppna källsidan ↗"
                            visible: !!modelData.source_id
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
                    text: "Linjer visar omnämnanden i källorna. De bevisar inte orsakssamband."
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
