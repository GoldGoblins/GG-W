
import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "workspaceOsintPane"
    signal researchRequested(string section)

    property var surfaceHost: null
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4
    readonly property color ink: RuntimeTheme.GGTheme.bright
    readonly property color text: RuntimeTheme.GGTheme.text
    readonly property color muted: RuntimeTheme.GGTheme.dim
    readonly property color panel: RuntimeTheme.GGTheme.panel
    readonly property color panelRaised: RuntimeTheme.GGTheme.raised
    readonly property color selectedPanel: RuntimeTheme.GGTheme.line
    readonly property color ledgerGold: RuntimeTheme.GGTheme.accent
    readonly property color ledgerGreen: RuntimeTheme.GGTheme.positive
    readonly property color signalBlue: RuntimeTheme.GGTheme.blue
    readonly property color signalRed: RuntimeTheme.GGTheme.negative
    readonly property color signalViolet: RuntimeTheme.GGTheme.purple
    property string statusJson: "{}"
    property string page: "OVERVIEW"
    property bool sidebarCollapsed: false
    property bool fetchBusy: false
    property string streamMode: "NEWS"
    property bool nearbyEnabled: false
    property var nearbyPayload: ({status: "PAUSED", rows: [], sources: []})
    readonly property bool nearbyActive: root.nearbyEnabled && root.visible && overviewGlobe.visible && overviewGlobe.mapReady
        && ((root.navMode && overviewGlobe.savedRoute.length > 0)
            || (overviewGlobe.savedView && Number(overviewGlobe.savedView.zoom) >= 15))
    property var payload: ({})
    property var selectedEvent: null
    property var heldSources: ({})
    property bool navMode: false
    property string navDraft: ""
    property var navPlaces: []
    property string navMeta: ""
    property real lastViewportQueryAt: 0
    property string lastViewportKey: ""
    property string evidenceNotice: ""
    property string buildingNotice: ""
    Popup {
        id: footprintDialog
        objectName: "osintFootprintDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(900, root.width - 30)
        height: Math.min(720, root.height - 30)
        modal: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: root.panel; border.color: root.frameBorder }
        ColumnLayout {
            anchors.fill: parent
            Label { text: "Local footprint tiles · source data"; textFormat: Text.PlainText; color: root.text }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                color: root.muted
                text: "Paste a gg.osint.building-tiles.v1 package. Each READ_DATA tile has features: [{id: string, geometry: GeoJSON polygon OR wkt: string, confidence: number or null}]. Strict 2D WGS84 Polygon/MultiPolygon; disjoint holes, no touching rings, antimeridian, Z/M or EWKT. At most 512 vertices per geometry, 12 coordinate decimals. Explicit dataset version + selected time required. No URL/file access or height/population/ownership inference."
            }
            RowLayout {
                GgButton { text: "FORMAT EXAMPLE"; onClicked: footprintInput.text = JSON.stringify({schema:"gg.osint.building-tiles.v1",dataset:{id:"own-example",version:"v1",country:"UNKNOWN",coverage:"Own example only",source:"local:own-example",valid_from:null,valid_to:null,quality_gaps:["Own example; no real-world coverage verified"]},select_for_map:{version:"v1",at:new Date().toISOString()},confidence_threshold:0.7,tiles:[{id:"tile-1",region:"own-example-region",bounds:[0,0,1,1],source:"local:own-example",revision:"r1",status:"READ_EMPTY",read_at:new Date().toISOString(),features:[]}]},null,2) }
                GgButton { text: "IMPORT JSON"; objectName: "osintImportBuildings"; onClicked: root.importBuildings(footprintInput.text) }
                GgButton { text: "EXPORT GEOJSON"; onClicked: root.buildingCommand("EXPORT") }
                GgButton { text: "CLEAR LOCAL"; onClicked: root.buildingCommand("CLEAR") }
                GgButton { text: "LOCAL MAP"; onClicked: overviewGlobe.setBackground("local") }
                GgButton { text: "STREETS"; onClicked: overviewGlobe.setBackground("streets") }
                GgButton { text: "CLOSE"; onClicked: footprintDialog.close() }
            }
            Label { Layout.fillWidth: true; text: root.buildingNotice; textFormat: Text.PlainText; color: root.ledgerGold; wrapMode: Text.WordWrap }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 140
                TextArea { id: footprintInput; objectName: "osintFootprintInput"; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; placeholderText: "Local building tile package JSON"; color: root.text }
            }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: 130; clip: true
                model: (root.payload.local_buildings || {}).tiles || []
                delegate: Label {
                    required property var modelData
                    width: ListView.view.width; textFormat: Text.PlainText; wrapMode: Text.WordWrap; color: root.text
                    text: String(modelData.dataset.id)+" / "+String(modelData.dataset.version)+" · "+String(modelData.tile_id)+" · "+String(modelData.region)+" · "+String(modelData.status)+" · "+String(modelData.raw_count)+" raw · "+String(modelData.source)+" / "+String(modelData.revision)+" · "+String(modelData.read_at)+" · "+String(modelData.freshness)+" · age "+String(modelData.age_seconds)+"s"
                }
            }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: 90; clip: true
                model: root.rows("buildings")
                delegate: GgButton {
                    required property var modelData
                    textFormat: Text.PlainText
                    text: "SELECT " + String(modelData.object_id) + " · " + String(modelData.dataset_version) + " · " + String(modelData.status)
                    onClicked: { root.selectEvent(modelData, true); footprintDialog.close() }
                }
            }
            RowLayout {
                TextField { id: footprintDataset; Layout.fillWidth: true; placeholderText: "dataset ID" }
                TextField { id: footprintVersion; Layout.fillWidth: true; placeholderText: "imported version" }
                TextField { id: footprintTime; Layout.fillWidth: true; placeholderText: "selected ISO time + zone" }
                GgButton { text: "SELECT VERSION"; onClicked: root.buildingCommand("SELECT", {dataset_id: footprintDataset.text, version: footprintVersion.text, at: footprintTime.text}) }
            }
            ScrollView {
                Layout.fillWidth: true; Layout.fillHeight: true
                TextArea { id: footprintOutput; objectName: "osintFootprintExport"; readOnly: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: root.text }
            }
        }
    }

    function buildingCommand(op, data) {
        if (!root.surfaceHost || !root.surfaceHost.osintCommand) return false
        try {
            var request = data || ({})
            request.op = op
            var response = JSON.parse(root.surfaceHost.osintCommand(JSON.stringify(request)))
            if (!response.ok) { root.buildingNotice = String(response.error || "Import failed"); return false }
            if (op === "EXPORT") footprintOutput.text = JSON.stringify(response.result, null, 2)
            root.buildingNotice = op + " · local source data"
            root.lastViewportKey = ""
            root.applyRaw(root.surfaceHost.osintSnapshot(root.page))
            return true
        } catch (error) { root.buildingNotice = "Invalid local JSON or command"; return false }
    }
    function importBuildings(text) {
        // Preserve numeric tokens until the bounded native parser has checked
        // precision/underflow; JSON.parse/Stringify here would erase 1e-999.
        try {
            if (!root.surfaceHost || !root.surfaceHost.osintCommand) return false
            var response = JSON.parse(root.surfaceHost.osintCommand('{"op":"IMPORT","package":' + text + '}'))
            if (!response.ok) { root.buildingNotice = String(response.error); return false }
            root.buildingNotice = "IMPORT · local source data"
            root.lastViewportKey = ""
            root.applyRaw(root.surfaceHost.osintSnapshot(root.page))
            return true
        }
        catch (error) { root.buildingNotice = "Invalid local JSON"; return false }
    }

    readonly property var nav: [
        "OVERVIEW",
        "MAP",
        "FLIGHTS",
        "SEISMIC",
        "FIRES",
        "SPACE",
        "NEWS",
        "CONFLICT",
        "CAMERAS",
        "SOURCES",
        "RECON"
    ]

    function applyRaw(raw) {
        if (!raw)
            return
        try {
            var parsed = JSON.parse(String(raw))
            if(!parsed || typeof parsed!=="object" || Array.isArray(parsed))throw new Error("Ogiltigt statussvar")
            root.statusJson = String(raw)
            root.payload = parsed
            if (parsed.fetching !== undefined)
                root.fetchBusy = !!parsed.fetching
            if (root.selectedEvent && root.selectedEvent.id) {
                var rebound = root.findById(String(root.selectedEvent.id),String(root.selectedEvent.kind || ""),root.observationSourceKey(root.selectedEvent))
                root.selectedEvent = root.selectedObservation(root.selectedEvent,rebound,parsed)
                overviewGlobe.showPopup(root.selectedEvent)
            }
        } catch (err) {
            root.fetchBusy = false
            if(root.selectedEvent)root.selectedEvent=root.selectedObservation(root.selectedEvent,null,{error:"Ogiltigt statussvar"})
        }
    }

    function refresh() {
        if (!root.surfaceHost)
            return
        root.lastViewportKey = ""
        if (root.surfaceHost.osintSnapshot)
            root.applyRaw(root.surfaceHost.osintSnapshot(root.page))
        if (root.surfaceHost.osintRefresh) {
            var queued = root.surfaceHost.osintRefresh(root.page)
            if (queued)
                root.fetchBusy = true
        }
    }

    function viewportKey(view) {
        if (!view)
            return ""
        var bounds = view.bounds || []
        function q(value) { return Number(value || 0).toFixed(3) }
        return [q(view.lng), q(view.lat), q(view.zoom), q(view.bearing), q(view.pitch), JSON.stringify(bounds)].join("|")
    }

    function refreshViewport(view) {
        if (!root.surfaceHost || !root.surfaceHost.osintViewportSnapshot)
            return
        var now = Date.now()
        if (now - root.lastViewportQueryAt < 220)
            return
        var key = root.viewportKey(view)
        if (!key || key === root.lastViewportKey)
            return
        root.lastViewportQueryAt = now
        root.lastViewportKey = key
        root.applyRaw(root.surfaceHost.osintViewportSnapshot(JSON.stringify(view || {})))
    }

    function rows(name) {
        var held = root.heldSources[name]
        var value = held ? held.rows : root.payload[name]
        return value && value.length !== undefined ? value : []
    }

    function setSourceHeld(kind, held) {
        if (["aircraft","earthquakes","fires","satellites","news","gdelt","cameras"].indexOf(kind)<0)return false
        var values=Object.assign({},root.heldSources)
        if(held && !values[kind]) {
            var source=(root.payload.sources || []).filter(function(row){return row.id===kind})[0] || ({})
            values[kind]=JSON.parse(JSON.stringify({rows:root.rows(kind),stream:(root.payload.stream || []).filter(function(row){return row.kind===kind}),news:root.payload.news_stream || [],count:Number((root.payload.counts || {})[kind] || 0),catalog_count:Number((root.payload.catalog_counts || root.payload.counts || {})[kind] || 0),render_count:Number((root.payload.render_counts || {})[kind] || 0),history:root.history(kind),at:String(root.selectedEvent && root.selectedEvent.kind===kind && root.selectedEvent.collected_at || source.last_success_at || "UNKNOWN")}))
        } else if(!held)delete values[kind]
        root.heldSources=values
        if(root.selectedEvent && root.selectedEvent.kind===kind) {
            root.selectedEvent=root.selectedObservation(root.selectedEvent,root.findById(String(root.selectedEvent.id),kind,root.observationSourceKey(root.selectedEvent)),root.payload)
            overviewGlobe.showPopup(root.selectedEvent)
        }
        return true
    }

    function count(name) {
        if(root.heldSources[name])return root.heldSources[name].count
        var counts = root.payload.counts || {}
        return Number(counts[name] || 0)
    }
    function viewCatalogCounts() {
        var counts=Object.assign({},root.payload.catalog_counts || root.payload.counts || {})
        Object.keys(root.heldSources).forEach(function(kind){counts[kind]=root.heldSources[kind].catalog_count})
        return counts
    }

    function renderedPointCount() {
        var counts = root.payload.render_counts || {}
        var total = 0
        for (var key in counts)
            total += root.heldSources[key] ? root.heldSources[key].render_count : Number(counts[key] || 0)
        return total
    }

    function history(name) {
        var values = root.heldSources[name] ? root.heldSources[name].history : (root.payload.histories || {})[name]
        return values && values.length !== undefined && values.length
            ? values
            : [0]
    }

    function navLabel(value) {
        var labels = {
            "OVERVIEW": "Overview",
            "MAP": "Event Map",
            "FLIGHTS": "Flights",
            "SEISMIC": "Seismic",
            "FIRES": "Fires",
            "SPACE": "Space Weather",
            "NEWS": "News",
            "CONFLICT": "Conflict watch",
            "CAMERAS": "Cameras",
            "SOURCES": "Sources",
            "RECON": "Recon boundary"
        }
        return labels[String(value || "")] || String(value || "")
    }

    function navIcon(value) {
        var icons = {
            "OVERVIEW": "⌂",
            "MAP": "◎",
            "FLIGHTS": "✈",
            "SEISMIC": "∿",
            "FIRES": "◆",
            "SPACE": "✦",
            "NEWS": "▤",
            "CONFLICT": "◇",
            "CAMERAS": "▣",
            "SOURCES": "▦",
            "RECON": "⌁"
        }
        return icons[String(value || "")] || "·"
    }

    function number(value, decimals) {
        if(value===undefined || value===null || typeof value==="boolean" || (typeof value==="string" && !value.trim().length))return "—"
        var n = Number(value)
        if (!isFinite(n))
            return "—"
        return n.toFixed(decimals === undefined ? 0 : decimals)
    }

    function shortTime(value) {
        var s = String(value || "")
        if (!s)
            return "—"
        if (s.indexOf("T") >= 0)
            return s.replace("T", " ").replace("Z", "").slice(0, 16) + (s.endsWith("Z") ? " UTC" : "")
        return s.slice(0, 24)
    }

    function statusText() {
        if (root.fetchBusy)
            return "FETCHING"
        return String(root.payload.status || "READY")
    }

    function statusColor() {
        var value = statusText()
        if (value === "LIVE")
            return root.ledgerGreen
        if (value === "DEGRADED")
            return root.ledgerGold
        if (value === "OFFLINE")
            return root.signalRed
        if (value === "FETCHING")
            return root.signalBlue
        return root.muted
    }

    function markerColor(kind) {
        if (kind === "aircraft")
            return root.signalBlue
        if (kind === "earthquakes")
            return root.ledgerGold
        if (kind === "fires")
            return root.signalRed
        if (kind === "conflicts")
            return root.signalViolet
        if (kind === "cameras")
            return RuntimeTheme.GGTheme.cyan
        if (kind === "gdelt" || kind === "news")
            return RuntimeTheme.GGTheme.blue
        return root.text
    }

    function mapPoints() {
        var result = []
        function add(items, kind, limit) {
            var values = items || []
            var cap = Math.min(values.length, limit)
            for (var i = 0; i < cap; i++) {
                var item = values[i] || {}
                if (!root.validMapPosition(item.lat,item.lon))
                    continue
                result.push({
                    id: String(item.id || item.callsign || item.title || item.label || kind),
                    lat: root.observationNumber(item.lat),
                    lon: root.observationNumber(item.lon),
                    kind: kind,
                    label: String(item.callsign || item.place || item.title || item.name || item.label || kind),
                    callsign: String(item.callsign || ""),
                    country: String(item.country || ""),
                    color: root.markerColor(kind),
                    heading: root.observationNumber(item.heading),
                    speed_mps: root.observationNumber(item.speed_mps),
                    alt_m: root.observationNumber(item.alt_m),
                    on_ground: item.on_ground===true ? true:item.on_ground===false ? false:null,
                    squawk: String(item.squawk || ""),
                    magnitude: root.observationNumber(item.magnitude),
                    severity: root.observationNumber(item.severity),
                    camera_count: root.observationNumber(item.camera_count),
                    aircraft_count: root.observationNumber(item.aircraft_count),
                    event_count: root.observationNumber(item.event_count),
                    cluster_count: root.observationNumber(item.cluster_count),
                    cluster: Boolean(item.cluster),
                    summary: String(item.summary || item.category || item.zone || item.city || ""),
                    place: String(item.place || item.city || ""),
                    source: String(item.source || item.provider || kind),
                    source_key: root.observationSourceKey(item),
                    source_url: String(item.source_url || ""),
                    time: String(item.time || item.published || ""),
                    collected_at: String(item.collected_at || ""),
                    source_status: String(item.source_status || "UNKNOWN"),
                    source_freshness: String(item.source_freshness || "UNKNOWN"),
                    location_precision: String(item.location_precision || ""),
                    url: String(item.url || ""),
                    photo: String(item.photo || item.media_url || item.feed_url || ""),
                    city: String(item.city || ""),
                    country: String(item.country || ""),
                    live_video: Boolean(item.live_video),
                    media_kind: String(item.media_kind || ""),
                    availability: String(item.availability || "")
                })
            }
        }
        add(root.rows("aircraft"), "aircraft", 10000)
        add(root.rows("satellites"), "satellites", 72)
        add(root.rows("earthquakes"), "earthquakes", 80)
        add(root.rows("fires"), "fires", 80)
        add(root.rows("conflicts"), "conflicts", 40)
        add(root.rows("gdelt"), "gdelt", 1200)
        add(root.rows("news"), "news", 1000)
        add(root.rows("cameras"), "cameras", 2500)
        return result
    }

    function streamRows() {
        if (root.streamMode === "SIGNALS") {
            var signals=(root.payload.stream || []).filter(function(row){return !root.heldSources[row.kind]})
            Object.keys(root.heldSources).forEach(function(kind){signals=signals.concat(root.heldSources[kind].stream || [])})
            return signals
        }
        var values = root.heldSources.news ? root.heldSources.news.news : root.payload.news_stream || root.rows("news")
        if (root.streamMode === "SVENSKA")
            return values.filter(function(row) { return row.language === "sv" })
        return values
    }

    function observationNumber(value) {
        if(value===undefined || value===null || typeof value==="boolean" || (typeof value==="string" && !value.trim().length))return null
        var number=Number(value);return isFinite(number) ? number:null
    }
    function validMapPosition(lat,lon) {
        var latitude=root.observationNumber(lat),longitude=root.observationNumber(lon)
        return latitude!==null && longitude!==null && Math.abs(latitude)<=90 && Math.abs(longitude)<=180
    }
    function selectedObservation(previous,next,snapshot) {
        if(!previous && !next)return null
        var current=next || previous,out=root.mergeKeep(previous,next),kind=String(current.kind || "")
        if(next){
            // Observation fields belong to this particular snapshot. Cached
            // route/photo/airframe enrichment is a separate, optional source.
            var fields=["lat","lon","time"]
            if(kind==="aircraft")fields=fields.concat(["alt_m","speed_mps","heading","on_ground","vert_rate_mps","squawk"])
            else if(kind==="earthquakes")fields=fields.concat(["magnitude","depth_km"])
            else if(kind==="cameras")fields=fields.concat(["camera_count","availability"])
            for(var i=0;i<fields.length;i++){
                var name=fields[i];out[name]=next[name]===undefined || next[name]==="" ? null:next[name]
            }
        }
        snapshot=snapshot || ({})
        var sourceRows=Array.isArray(snapshot.sources) ? snapshot.sources:[]
        var state="UNVERIFIED",health=sourceRows.filter(function(row){return row && String(row.id)===kind})[0]
        if(kind==="buildings") {
            out.observation_state=next ? String(next.status || "UNVERIFIED") : "MISSING"
            return out
        }
        if(root.heldSources[kind])state="HELD"
        else if(snapshot.error || snapshot.status==="ERROR")state="ERROR"
        else if(health && health.fetching===true)state="UPDATING"
        else if(!next && Array.isArray(snapshot[kind]))state="MISSING"
        else if(next && next.source_freshness) {
            state=next.source_freshness==="FRESH" ? "CURRENT" : next.source_freshness==="REFERENCE" ? "REFERENCE" : next.source_freshness==="STALE" ? "STALE" : "UNVERIFIED"
        }
        else if(next && health){
            if(health.status==="REFERENCE")state="REFERENCE"
            else if(health.status==="OK" && health.stale===false)state="CURRENT"
            else if(health.stale===true || ["STALE","ERROR","PARTIAL"].indexOf(String(health.status))>=0)state="STALE"
        }
        out.observation_state=state
        return out
    }

    function mergeKeep(base, next) {
        var out = {}
        var key
        if (base) {
            for (key in base)
                out[key] = base[key]
        }
        if (next) {
            for (key in next) {
                if (next[key] !== undefined && next[key] !== null && next[key] !== "")
                    out[key] = next[key]
            }
        }
        return out
    }

    function asEvent(item, kind) {
        if (!item)
            return null
        var k = String(item.kind || kind || "event")
        var title = String(item.title || item.callsign || item.place || item.name || item.label || k)
        return root.mergeKeep({
            "id": String(item.id || item.callsign || title),
            "kind": k,
            "title": title,
            "callsign": String(item.callsign || ""),
            "country": String(item.country || ""),
            "summary": String(item.summary || item.description || item.category || item.zone || ""),
            "source": String(item.source || k).toUpperCase(),
            "time": String(item.time || item.published || item.last_contact || ""),
            "url": String(item.url || ""),
            "photo": String(item.photo || ""),
            "lat": item.lat,
            "lon": item.lon,
            "alt_m": item.alt_m,
            "speed_mps": item.speed_mps,
            "heading": item.heading,
            "squawk": item.squawk,
            "on_ground": item.on_ground,
            "vert_rate_mps": item.vert_rate_mps,
            "magnitude": item.magnitude,
            "depth_km": item.depth_km,
            "camera_count": item.camera_count,
            "media_kind": item.media_kind,
            "availability": item.availability,
            "place": item.place,
            "route": item.route,
            "airline": item.airline,
            "type": item.type,
            "registration": item.registration,
            "owner": item.owner,
            "origin": item.origin,
            "destination": item.destination
        }, item)
    }

    function observationSourceKey(item) {
        return String(item && (item.source_key || item.provider_id || item.source_url || item.source || item.provider) || "")
    }
    function sameObservation(first,second,kind) {
        var a=root.asEvent(first,kind),b=root.asEvent(second,kind)
        return !!a && !!b && String(a.id)===String(b.id) && String(a.kind)===String(b.kind)
            && root.observationSourceKey(a)===root.observationSourceKey(b)
    }
    function findById(id,kind,sourceKey) {
        var wanted=String(id || ""),source=String(sourceKey || ""),matches=[]
        if(!wanted)return null
        function consider(row,rowKind) {
            var event=root.asEvent(row,rowKind)
            if(String(row.id || "")===wanted && (!kind || String(event.kind)===String(kind))
                && (!source || root.observationSourceKey(event)===source))matches.push(event)
        }
        var names=["aircraft","earthquakes","fires","satellites","conflicts","news","gdelt","cameras","buildings"]
        for(var n=0;n<names.length;n++) {
            var values=root.rows(names[n]);for(var i=0;i<values.length;i++)consider(values[i],names[n])
        }
        if(matches.length)return matches.length===1 ? matches[0]:null
        var stream=root.streamRows();for(var s=0;s<stream.length;s++)consider(stream[s],stream[s].kind)
        return matches.length===1 ? matches[0]:null
    }

    function selectEvent(item, fly) {
        var event = root.asEvent(item, item && item.kind)
        if (!event)
            return
        root.navMode = false
        overviewGlobe.setNavOpen(false)
        // A map feature/pick is a display projection, not an observation.
        var observed=root.findById(String(event.id || ""),String(event.kind || ""),root.observationSourceKey(event))
        var previous=root.selectedEvent && String(root.selectedEvent.id)===String(event.id)
            && String(root.selectedEvent.kind)===String(event.kind) && root.observationSourceKey(root.selectedEvent)===root.observationSourceKey(event) ? root.selectedEvent:event
        if(!observed && previous===event && event.kind==="aircraft"){
            previous=Object.assign({},event,{alt_m:null,speed_mps:null,heading:null,on_ground:null,vert_rate_mps:null,squawk:null})
        }
        root.selectedEvent=root.selectedObservation(previous,observed,root.payload)
        if(fly && root.validMapPosition(root.selectedEvent.lat,root.selectedEvent.lon))
            overviewGlobe.focusPoint(root.selectedEvent.lat,root.selectedEvent.lon,event.kind==="aircraft" ? 6.2:5.4)
        overviewGlobe.showPopup(root.selectedEvent)
        if(observed && observed.kind==="aircraft" && !observed.cluster)root.enrichFlight(root.selectedEvent)
        root.saveUi()
    }

    function focusGlobe(item) {
        root.selectEvent(item, true)
    }

    function enrichFlight(item) {
        if (!item || !root.surfaceHost || !root.surfaceHost.osintLookupFlight)
            return
        var raw = root.surfaceHost.osintLookupFlight(
            String(item.callsign || ""),
            String(item.external_id || item.id || "")
        )
        if(root.selectedEvent && String(root.selectedEvent.kind)==="aircraft" && String(root.selectedEvent.id)===String(item.id))root.mergeFlight(raw)
    }

    function mergeFlight(raw) {
        if (!raw || !root.selectedEvent)
            return
        var extra = {}
        try {
            extra = JSON.parse(String(raw))
        } catch (err) {
            return
        }
        if (!extra || !extra.ok)
            return
        var cur = root.selectedEvent
        var sameCall = extra.callsign && String(extra.callsign) === String(cur.callsign || "")
        var sameIcao = extra.icao24 && String(extra.icao24) === String(cur.external_id || cur.id || "")
        if (String(cur.kind || "")!=="aircraft" || (extra.icao24 ? !sameIcao : (!sameCall || String(cur.external_id || cur.id || "")!==String(cur.callsign || ""))))
            return
        root.selectedEvent = root.mergeKeep(cur, extra)
        overviewGlobe.showPopup(root.selectedEvent)
    }

    function knots(mps) {
        if(mps===undefined || mps===null || typeof mps==="boolean" || (typeof mps==="string" && !mps.trim().length))return "—"
        var n = Number(mps)
        if (!isFinite(n))
            return "—"
        return Math.round(n * 1.94384) + " kt"
    }

    function flightLevel(meters) {
        var n = Number(meters)
        if (!isFinite(n) || n <= 0)
            return "—"
        return "FL " + Math.round(n / 30.48)
    }

    function airportLabel(row) {
        if (!row)
            return ""
        if (typeof row === "string")
            return row
        return String(row.label || row.iata || row.icao || row.name || "")
    }

    function eventFacts(item) {
        if (!item)
            return []
        var lines = []
        var observationLabels={
            HELD:"Pausad källvy · bevarad observationstid. Andra källor kan uppdateras.",
            UPDATING:"Uppdaterar valt objekt. Senast kända uppgifter.",
            MISSING:"Valt objekt saknas i aktuellt urval. Senast kända uppgifter.",
            STALE:"Källan för valt objekt är föråldrad eller har fel. Senast kända uppgifter.",
            ERROR:"Uppdateringen av valt objekt misslyckades. Senast kända uppgifter.",
            UNVERIFIED:"Färskhet för valt objekt är okänd. Senast kända uppgifter."
        }
        if(observationLabels[item.observation_state])lines.push(observationLabels[item.observation_state])
        lines.push("Händelsetid: "+String(item.time || item.published || "okänd"))
        lines.push("Insamlad: "+String(item.collected_at || "okänd")+" · "+String(item.source_status || "UNKNOWN"))
        if(item.source_url)lines.push("Källa: "+String(item.source_url))
        if(item.kind==="buildings") {
            lines.push("Dataset: "+String(item.dataset_id)+" · version "+String(item.dataset_version)+" · selected time "+String(item.selected_at))
            lines.push("Footprint only · population, occupancy, business, height, ownership and presence unknown")
            lines.push("Geometry: "+String(item.status)+" · "+String((item.versions || []).length)+" source versions")
            ;(item.contributions || []).forEach(function(c){lines.push(String(c.tile_id)+" · "+String(c.source)+" · "+String(c.revision)+" · "+String(c.read_at)+" · "+String(c.freshness)+" · age "+String(c.age_seconds)+"s");lines.push(String(c.dataset.country)+" · "+String(c.dataset.coverage)+" · valid "+String(c.dataset.valid_from)+" → "+String(c.dataset.valid_to)+" · confidence "+String(c.confidence)+" / threshold "+String(c.confidence_threshold)+" · gaps "+(c.dataset.quality_gaps || []).join(", "))})
        }
        if(item.kind==="aircraft" || item.kind==="satellites")lines.push("Källrapporterad telemetri/katalog · inte en kamera från objektet.")
        if(item.kind==="satellites" && !root.validMapPosition(item.lat,item.lon))lines.push("Position och spår saknas i denna orbitala katalogpost.")
        if (item.location_precision === "PLACE_NAME_ESTIMATE")
            lines.push("ESTIMATED PLACE FROM HEADLINE · NOT EXACT EVENT COORDINATES")
        if (item.kind === "conflicts")
            lines.push("REFERENCE LOCATION · NOT A VERIFIED LIVE INCIDENT")
        if (item.kind === "aircraft") {
            lines.push((item.on_ground===true ? "GROUND" : item.on_ground===false ? "AIRBORNE" : "GROUND/AIRBORNE UNKNOWN")
                + (item.country ? " · " + item.country : ""))
            lines.push(root.flightLevel(item.alt_m)
                + " · " + root.number(item.alt_m) + " m"
                + " · " + root.knots(item.speed_mps)
                + " · HDG " + root.number(item.heading))
            if (item.squawk)
                lines.push("SQUAWK " + String(item.squawk))
            if (item.route)
                lines.push(String(item.route))
            else if (root.airportLabel(item.origin) || root.airportLabel(item.destination))
                lines.push(root.airportLabel(item.origin) + " → " + root.airportLabel(item.destination))
            if (item.airline)
                lines.push(String(item.airline))
            var airframe = String(item.type || "")
            if (airframe === "aircraft" || airframe === "alpr" || airframe === "earthquake")
                airframe = ""
            if (airframe || item.registration)
                lines.push([airframe, item.registration].filter(function(v) { return v }).join(" · "))
            if (item.owner)
                lines.push(String(item.owner))
        } else if (item.kind === "earthquakes") {
            lines.push("M" + root.number(item.magnitude, 1)
                + (item.depth_km !== undefined ? " · " + root.number(item.depth_km, 0) + " km depth" : ""))
            if (item.place)
                lines.push(String(item.place))
        } else if (item.kind === "fires") {
            if (item.summary)
                lines.push(String(item.summary))
        } else if (item.kind === "cameras") {
            if (item.media_kind)
                lines.push(String(item.media_kind).replace(/_/g, " ") + " · " + String(item.source || "CCTV").toUpperCase())
            else if (item.live_video || item.photo || item.media_url)
                lines.push("PUBLIC SNAPSHOT · " + String(item.source || "CCTV").toUpperCase())
            else
                lines.push("LOCATION PIN · NO LIVE VIDEO")
            if (item.city || item.country)
                lines.push([item.city, item.country].filter(function(v) { return v }).join(" · "))
        }
        if (item.lat !== undefined)
            lines.push(root.number(item.lat, 2) + ", " + root.number(item.lon, 2))
        return lines
    }

    function uiPayload() {
        var route = null
        try {
            if (overviewGlobe.savedRoute)
                route = JSON.parse(overviewGlobe.savedRoute)
        } catch (err) {
            route = null
        }
        return JSON.stringify({
            "page": root.page,
            "navMode": root.navMode,
            "navPlaces": root.navPlaces,
            "navDraft": root.navDraft,
            "navMeta": root.navMeta,
            "route": route,
            "selected": root.selectedEvent,
            "view": overviewGlobe.savedView,
            "sidebarCollapsed": root.sidebarCollapsed,
            "streamMode": root.streamMode
        })
    }

    function saveUi() {
        if (root.surfaceHost && root.surfaceHost.osintSaveUi)
            root.surfaceHost.osintSaveUi(root.uiPayload())
    }

    function restoreUi() {
        if (!root.surfaceHost || !root.surfaceHost.osintLoadUi)
            return
        var parsed = {}
        try {
            parsed = JSON.parse(String(root.surfaceHost.osintLoadUi() || "{}"))
        } catch (err) {
            parsed = {}
        }
        if (!parsed || typeof parsed !== "object")
            return
        if (root.nav.indexOf(String(parsed.page || "")) >= 0)
            root.page = String(parsed.page)
        if (parsed.navPlaces && parsed.navPlaces.length !== undefined)
            root.navPlaces = parsed.navPlaces
        if (parsed.navDraft !== undefined)
            root.navDraft = String(parsed.navDraft || "")
        if (parsed.navMeta !== undefined)
            root.navMeta = String(parsed.navMeta || "")
        if (parsed.sidebarCollapsed !== undefined)
            root.sidebarCollapsed = Boolean(parsed.sidebarCollapsed)
        if (["NEWS", "SVENSKA", "SIGNALS"].indexOf(parsed.streamMode) >= 0)
            root.streamMode = parsed.streamMode
        if (parsed.view)
            overviewGlobe.savedView = parsed.view
        if (parsed.route) {
            var routeRaw = JSON.stringify(parsed.route)
            overviewGlobe.savedRoute = routeRaw
            overviewGlobe.applyRoute(routeRaw)
        }
        if (parsed.selected)
            root.selectedEvent = root.selectedObservation(parsed.selected,null,{})
        if (parsed.navMode) {
            root.navMode = true
            overviewGlobe.setNavOpen(true)
        } else if (parsed.selected) {
            overviewGlobe.showPopup(root.selectedEvent)
        }
    }

    function openNav() {
        root.navMode = true
        root.selectedEvent = null
        overviewGlobe.setNavOpen(true)
    }

    function commitNavPlace() {
        var place = String(root.navDraft || "").trim()
        if (!place)
            return false
        if (root.navPlaces.length >= 26)
            return false
        var next = root.navPlaces.slice()
        if (next.length >= 2)
            next.splice(next.length - 1, 0, place)
        else
            next.push(place)
        root.navPlaces = next
        root.navDraft = ""
        return true
    }

    function removeNavPlace(index) {
        var next = []
        for (var i = 0; i < root.navPlaces.length; i++) {
            if (i !== index)
                next.push(root.navPlaces[i])
        }
        root.navPlaces = next
    }

    function moveNavPlace(fromIndex, toIndex) {
        var from = Number(fromIndex)
        var to = Number(toIndex)
        if (from === to || from < 0 || to < 0)
            return
        if (from >= root.navPlaces.length || to >= root.navPlaces.length)
            return
        var next = root.navPlaces.slice()
        var item = next.splice(from, 1)[0]
        next.splice(to, 0, item)
        root.navPlaces = next
    }

    function runNavRoute() {
        root.commitNavPlace()
        if (root.navPlaces.length < 2) {
            root.navMeta = "Add at least two places, then ROUTE."
            return
        }
        var places = root.navPlaces
        var gps = null
        if (String(places[0]).toLowerCase() === "gps") {
            if (!overviewGlobe.positionState.fresh || !overviewGlobe.gpsFix) {
                root.navMeta = "Aktivera POSITION och invänta en aktuell position."
                overviewGlobe.locateGps()
                return
            }
            gps = overviewGlobe.gpsFix
        }
        root.navMeta = "ROUTING…"
        var raw = "{}"
        if (root.surfaceHost && root.surfaceHost.osintPlanRoute)
            raw = root.surfaceHost.osintPlanRoute(JSON.stringify({
                "places": places,
                "gps": gps
            }))
        var result = {}
        try {
            result = JSON.parse(String(raw || "{}"))
        } catch (err) {
            result = {}
        }
        if (!result.ok) {
            root.navMeta = String(result.error || "Routing unavailable.")
            return
        }
        var km = (Number(result.distance_m || 0) / 1000).toFixed(1)
        var min = Math.round(Number(result.duration_s || 0) / 60)
        root.navMeta = km + " km · " + min + " min · " + places.length + " places"
        overviewGlobe.applyRoute(raw)
        overviewGlobe.savedRoute = raw
        root.saveUi()
    }

    function clearNav() {
        root.navDraft = ""
        root.navPlaces = []
        root.navMeta = ""
        overviewGlobe.clearRoute()
        overviewGlobe.savedRoute = ""
        root.saveUi()
    }

    function paintMap(ctx, width, height) {
        ctx.clearRect(0, 0, width, height)
        ctx.fillStyle = "#111315"
        ctx.fillRect(0, 0, width, height)
        ctx.strokeStyle = "#25292d"
        ctx.lineWidth = 1
        for (var longitude = -180; longitude <= 180; longitude += 30) {
            var gx = (longitude + 180) / 360 * width
            ctx.beginPath()
            ctx.moveTo(gx, 0)
            ctx.lineTo(gx, height)
            ctx.stroke()
        }
        for (var latitude = -60; latitude <= 90; latitude += 30) {
            var gy = (90 - latitude) / 180 * height
            ctx.beginPath()
            ctx.moveTo(0, gy)
            ctx.lineTo(width, gy)
            ctx.stroke()
        }
        ctx.strokeStyle = "#394047"
        ctx.beginPath()
        ctx.moveTo(width / 2, 0)
        ctx.lineTo(width / 2, height)
        ctx.moveTo(0, height / 2)
        ctx.lineTo(width, height / 2)
        ctx.stroke()

        var points = root.mapPoints()
        for (var i = 0; i < points.length; i++) {
            var point = points[i]
            var x = (point.lon + 180) / 360 * width
            var y = (90 - point.lat) / 180 * height
            if (x < -8 || x > width + 8 || y < -8 || y > height + 8)
                continue
            var radius = point.kind === "conflicts" ? 4 : 2.5
            ctx.globalAlpha = point.kind === "conflicts" ? 0.75 : 0.88
            ctx.fillStyle = point.color
            ctx.beginPath()
            ctx.arc(x, y, radius, 0, Math.PI * 2)
            ctx.fill()
            if (point.kind === "conflicts") {
                ctx.globalAlpha = 0.22
                ctx.beginPath()
                ctx.arc(x, y, 10, 0, Math.PI * 2)
                ctx.strokeStyle = point.color
                ctx.stroke()
            }
        }
        ctx.globalAlpha = 1
        ctx.fillStyle = "#6c757d"
        ctx.font = "10px monospace"
        ctx.fillText("90N", 6, 12)
        ctx.fillText("0", 6, height / 2 - 4)
        ctx.fillText("60S", 6, height - 6)
        ctx.fillText("GLOBAL PUBLIC FEEDS · POINTS ONLY", 14, height - 8)
    }

    function copyText(value) {
        if (root.surfaceHost && root.surfaceHost.osintCopy)
            root.surfaceHost.osintCopy(String(value || ""))
    }

    function saveEvidence() {
        if(root.selectedEvent && root.heldSources[root.selectedEvent.kind]) {
            root.evidenceNotice="Resume the source view and inspect its current observation before saving."
            return
        }
        if (!root.selectedEvent || !root.surfaceHost || !root.surfaceHost.osintRecordEvidence)
            return
        try {
            var result = JSON.parse(root.surfaceHost.osintRecordEvidence(
                String(root.selectedEvent.kind || ""), String(root.selectedEvent.id || "")))
            if (result.status === "EVIDENCE_RECORDED") {
                root.evidenceNotice = "Saved in Research · source report, awaiting corroboration"
                root.researchRequested("EVIDENCE")
            } else {
                root.evidenceNotice = result.status === "OBSERVATION_NOT_FOUND"
                    ? "Observation no longer in cache. Refresh and select it again."
                    : "Could not save observation. Try again."
            }
        } catch (err) {
            root.evidenceNotice = "Could not save observation. Try again."
        }
    }

    function sourceHealthText(source) {
        var age = source.age_seconds
        var ageText = age === undefined || age === null ? "age unknown"
            : (Number(age) < 60 ? Math.round(Number(age)) + "s old"
                : Math.floor(Number(age) / 60) + "m old")
        var held=root.heldSources[String(source.id || "")]
        return (held ? "HELD VIEW · collector " : "")
            + String(source.status || "IDLE") + " · " + String(source.count || 0)
            + " rows · " + (source.status === "REFERENCE" ? "reference layer" : ageText)
    }

    onNearbyActiveChanged: {
        if (root.surfaceHost && root.surfaceHost.osintSetNearbyActive)
            root.surfaceHost.osintSetNearbyActive(root.nearbyActive)
        if (!root.nearbyActive)
            root.nearbyPayload = {status: "PAUSED", rows: [], sources: []}
    }
    Timer {
        interval: 5000
        repeat: true
        running: root.nearbyActive
        onTriggered: {
            if (root.surfaceHost && root.surfaceHost.osintNearbySnapshot) {
                try { root.nearbyPayload = JSON.parse(root.surfaceHost.osintNearbySnapshot()) } catch (err) { }
            }
        }
    }
    function positionLabel() {
        var state = overviewGlobe.positionState || {}
        var fix = state.fix
        return String(state.status || "POSITION OFF")
            + (fix ? " · ±" + Math.round(Number(fix.accuracy_m)) + " m" : "")
            + (fix && !state.fresh ? " · SENASTE POSITION" : "")
    }
    function navigationLabel() {
        var progress = overviewGlobe.positionState.progress
        if (!progress)
            return root.positionLabel()
        if (progress.approximate)
            return "Positionen är för ungefärlig för svänganvisningar"
        if (progress.off_route)
            return "Utanför rutten · välj ROUTE för att planera om"
        if (progress.arrived)
            return "Framme vid målet"
        var next = progress.next_step
        var modifiers = {left: "vänster", right: "höger", "slight left": "svagt vänster", "slight right": "svagt höger", "sharp left": "skarpt vänster", "sharp right": "skarpt höger", straight: "rakt fram", uturn: "vänd"}
        var instruction = next ? (next.type === "arrive" ? "Framme"
            : next.type === "roundabout" || next.type === "rotary" ? "Rondell · avfart " + String(next.exit || "—")
            : next.modifier === "uturn" ? "Vänd"
            : next.type === "turn" || next.type === "end of road" ? "Sväng " + String(modifiers[next.modifier] || next.modifier || "")
            : "Fortsätt " + String(modifiers[next.modifier] || next.modifier || "rakt fram")) : "Följ rutten"
        return instruction + (next ? " om " + Math.round(progress.next_step_m) + " m" + (next.name ? " · " + next.name : "") : "")
            + "\n" + (Number(progress.remaining_m) / 1000).toFixed(1) + " km kvar · ca " + Math.round(Number(progress.eta_s) / 60) + " min"
    }
    onStreamModeChanged: root.saveUi()

    onPageChanged: {
        if (root.visible)
            root.refresh()
        root.saveUi()
    }

    onVisibleChanged: {
        if (visible)
            root.refresh()
        else
            root.saveUi()
    }

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onOsintNearbyUpdated(raw) {
            if (!root.nearbyActive)
                return
            try { root.nearbyPayload = JSON.parse(String(raw)) } catch (err) { }
        }
        function onOsintUpdated(raw) {
            root.applyRaw(raw)
        }
        function onOsintFlightLookedUp(raw) {
            root.mergeFlight(raw)
        }
    }

    Connections {
        target: overviewGlobe
        ignoreUnknownSignals: true
        function onNavOpenChanged() {
            if (overviewGlobe.navOpen)
                root.openNav()
            else if (!root.selectedEvent)
                root.navMode = false
        }
        function onLastPickChanged() {
            if (overviewGlobe.lastPick && !root.navMode)
                root.selectEvent(overviewGlobe.lastPick, false)
        }
        function onRouteMetaChanged() {
            if (overviewGlobe.routeMeta)
                root.navMeta = overviewGlobe.routeMeta
        }

        function onMapReadyChanged() {
            if (!overviewGlobe.mapReady)
                return
            if (overviewGlobe.savedRoute)
                overviewGlobe.applyRoute(overviewGlobe.savedRoute)
            if (root.selectedEvent && !root.navMode)
                overviewGlobe.showPopup(root.selectedEvent)
        }
    }

    Timer {
        interval: 90000
        repeat: true
        running: root.visible
        onTriggered: root.refresh()
    }

    Component.onCompleted: {
        root.restoreUi()
        root.refresh()
    }
    Component.onDestruction: {
        if (root.surfaceHost && root.surfaceHost.osintSetNearbyActive)
            root.surfaceHost.osintSetNearbyActive(false)
        root.saveUi()
    }

    OsintGlobe { property string uiColorScope: "ui.widget.OsintSurface.OsintGlobe.1";
        id: overviewGlobe
        visible: true
        anchors.fill: parent
        z: 0
        points: root.mapPoints()
        catalogCounts: root.viewCatalogCounts()
        buildings: root.payload.local_buildings || ({})
        sources: root.payload.sources || []
        muted: root.muted
        signalBlue: root.signalBlue
        ledgerGold: root.ledgerGold
        panel: RuntimeTheme.GGTheme.canvas
        onViewportChanged: function(view) { root.refreshViewport(view) }
    }

    Rectangle {
        id: sidebar
        z: 3
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: root.sidebarCollapsed ? 44 : 168
        color: "#e605070c"
        border.width: 0

        Behavior on width {
            NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
        }

        Flickable {
            id: navScroll
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: sidebarFooter.top
            anchors.margins: 10
            clip: true
            contentWidth: width
            contentHeight: navColumn.height
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.OsintSurface.GgScrollBar.2"; }

            Column {
                id: navColumn
                width: navScroll.width
                spacing: 3

            Item {
                width: navColumn.width
                height: 30
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.1";
                    anchors.centerIn: parent
                    text: "☰"
                    color: root.ink
                    font.family: "monospace"
                    font.pixelSize: 19
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.sidebarCollapsed = !root.sidebarCollapsed
                }
            }

            Repeater {
                model: root.nav
                delegate: Item {
                    required property string modelData
                    width: navColumn.width
                    height: 29
                    Rectangle {
                        anchors.fill: parent
                        radius: 3
                        color: root.page === modelData
                            ? root.selectedPanel
                            : (navHit.containsMouse ? RuntimeTheme.GGTheme.hover : "transparent")
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.2";
                        visible: !root.sidebarCollapsed
                        anchors.left: parent.left
                        anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.navIcon(modelData)
                        color: root.page === modelData ? root.ledgerGold : root.muted
                        font.family: "monospace"
                        font.pixelSize: 14
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.3";
                        visible: !root.sidebarCollapsed
                        anchors.left: parent.left
                        anchors.leftMargin: 38
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.navLabel(modelData)
                        color: root.page === modelData ? root.ink : root.text
                        font.family: "monospace"
                        font.pixelSize: 12
                        font.bold: root.page === modelData
                        elide: Text.ElideRight
                        style: Text.Outline
                        styleColor: RuntimeTheme.GGTheme.canvas
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.4";
                        visible: root.sidebarCollapsed
                        anchors.centerIn: parent
                        text: root.navIcon(modelData)
                        color: root.page === modelData ? root.ledgerGold : root.muted
                        font.family: "monospace"
                        font.pixelSize: 14
                    }
                    MouseArea {
                        id: navHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.page = modelData
                    }
                }
            }
            }
        }

        Item {
            id: sidebarFooter
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: root.sidebarCollapsed ? 50 : 82
            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.5";
                visible: !root.sidebarCollapsed
                anchors.left: parent.left
                anchors.leftMargin: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 43
                text: "OSINT"
                color: root.ledgerGold
                font.family: "monospace"
                font.pixelSize: 17
                font.bold: true
                font.letterSpacing: 1.1
                style: Text.Outline
                styleColor: RuntimeTheme.GGTheme.canvas
            }
            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.6";
                visible: !root.sidebarCollapsed
                anchors.left: parent.left
                anchors.leftMargin: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 14
                text: "PUBLIC · READ ONLY"
                color: root.muted
                font.family: "monospace"
                font.pixelSize: 10
                style: Text.Outline
                styleColor: RuntimeTheme.GGTheme.canvas
            }
            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.7";
                visible: root.sidebarCollapsed
                anchors.centerIn: parent
                text: "⌁"
                color: root.ledgerGold
                font.pixelSize: 17
            }
        }
    }

    Item {
        id: mainArea
        z: 2
        anchors.left: sidebar.right
        anchors.leftMargin: 4
        anchors.right: parent.right
        anchors.rightMargin: 10
        anchors.top: parent.top
        anchors.topMargin: 8
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 8

        Row {
            id: metricRow
            visible: root.page === "OVERVIEW"
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.topMargin: 36
            height: 44
            spacing: 22
            Repeater {
                model: [
                    {key: "aircraft", label: "AIRCRAFT", color: root.signalBlue},
                    {key: "earthquakes", label: "EARTHQUAKES", color: root.ledgerGold},
                    {key: "fires", label: "FIRES", color: root.signalRed},
                    {key: "cameras", label: "CCTV", color: RuntimeTheme.GGTheme.cyan},
                    {key: "news", label: "NEWS", color: root.text}
                ]
                delegate: Item {
                    required property var modelData
                    width: Math.max(metricLegend.implicitWidth, metricCount.implicitWidth)
                    height: 44
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.8";
                        id: metricLegend
                        anchors.top: parent.top
                        text: String(modelData.label)
                        color: root.muted
                        font.family: "monospace"
                        font.pixelSize: 10
                        font.bold: true
                        style: Text.Outline
                        styleColor: RuntimeTheme.GGTheme.canvas
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.9";
                        id: metricCount
                        anchors.left: parent.left
                        anchors.bottom: parent.bottom
                        text: root.number(root.count(String(modelData.key)))
                        color: modelData.color
                        font.family: "monospace"
                        font.pixelSize: 20
                        style: Text.Outline
                        styleColor: RuntimeTheme.GGTheme.canvas
                    }
                }
            }
        }

        Rectangle {
            id: nearbyCard
            visible: root.nearbyEnabled && (root.page === "OVERVIEW" || root.page === "MAP")
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.topMargin: 76
            width: Math.min(270, parent.width - intelCard.width - 12)
            height: Math.min(230, parent.height * 0.38)
            radius: 5
            color: "#ed05070c"
            border.color: root.frameBorder
            Column {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 5
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.10"; text: "NEARBY · Wi-Fi / Bluetooth"; color: root.ledgerGold; font.family: "monospace"; font.pixelSize: 10 }
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.11";
                    width: parent.width
                    text: !root.nearbyActive ? "Pausad · aktiveras vid NAV-rutt eller zoom ≥15"
                        : root.nearbyPayload.status === "UNAVAILABLE" ? "Sensorkällor är inte tillgängliga"
                        : "Systemets observationer · cache med okänd ålder"
                    color: root.muted; font.pixelSize: 10; wrapMode: Text.WordWrap
                }
                ListView {
                    objectName: "osintNearbyList"
                    width: parent.width
                    height: Math.max(0, nearbyCard.height - 78)
                    clip: true
                    model: root.nearbyPayload.rows || []
                    delegate: GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.12";
                        required property var modelData
                        width: ListView.view.width
                        height: 34
                        text: String(modelData.name) + "\n" + String(modelData.kind).toUpperCase()
                            + " · " + modelData.signal + " " + modelData.signal_unit + (modelData.connected ? " · ANSLUTEN" : "")
                        color: root.text; font.family: "monospace"; font.pixelSize: 10
                        elide: Text.ElideRight
                    }
                }
            }
        }
        Item {
            id: intelCard
            visible: root.page === "OVERVIEW" || root.page === "MAP"
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: 8
            anchors.bottom: detailCard.visible ? detailCard.top : parent.bottom
            anchors.bottomMargin: detailCard.visible ? 8 : 0
            width: Math.min(300, parent.width * 0.28)

            Rectangle {
                anchors.fill: parent
                anchors.margins: -4
                color: "#ed05070c"
                radius: 5
            }
            Item {
                id: intelHeader
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                height: 22
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.13";
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    text: "INTELLIGENCE STREAM"
                    color: root.ink
                    font.family: "monospace"
                    font.pixelSize: 12
                    font.bold: true
                    style: Text.Outline
                    styleColor: RuntimeTheme.GGTheme.canvas
                }
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.14";
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.fetchBusy ? "FETCHING" : (root.statusText() + "  ↻")
                    color: refreshHit.containsMouse ? root.ledgerGold : root.statusColor()
                    font.family: "monospace"
                    font.pixelSize: 10
                    style: Text.Outline
                    styleColor: RuntimeTheme.GGTheme.canvas
                    MouseArea {
                        id: refreshHit
                        anchors.fill: parent
                        anchors.margins: -4
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.refresh()
                    }
                }
            }

            Row {
                id: streamFilters
                anchors.top: intelHeader.bottom
                anchors.topMargin: 4
                spacing: 6
                Repeater {
                    model: ["NEWS", "SVENSKA", "SIGNALS"]
                    delegate: Rectangle {
                        required property string modelData
                        width: filterLabel.implicitWidth + 16
                        height: 24
                        radius: 3
                        color: root.streamMode === modelData ? root.selectedPanel : "#181818cc"
                        border.color: root.streamMode === modelData ? root.ledgerGold : root.frameBorder
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.15";
                            id: filterLabel
                            anchors.centerIn: parent
                            text: modelData
                            color: root.streamMode === modelData ? root.ledgerGold : root.muted
                            font.family: "monospace"
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.streamMode = modelData
                        }
                    }
                }
            }
            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.16";
                anchors.top: streamFilters.bottom
                anchors.topMargin: 16
                visible: overviewNewsList.count === 0
                text: root.fetchBusy ? "Hämtar nyheter…" : "Inga artiklar i detta flöde"
                color: root.muted
                font.pixelSize: 11
            }
            ListView {
                id: overviewNewsList
                objectName: "overviewNewsList"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: streamFilters.bottom
                anchors.topMargin: 4
                anchors.bottom: parent.bottom
                clip: true
                spacing: 1
                model: root.streamRows()
                delegate: Item {
                    required property var modelData
                    width: overviewNewsList.width
                    height: 68
                    Rectangle {
                        anchors.fill: parent
                        radius: 3
                        color: root.sameObservation(root.selectedEvent,modelData,String(modelData.kind || "news"))
                            ? root.selectedPanel
                            : (newsHit.containsMouse ? RuntimeTheme.GGTheme.hover : "transparent")
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.17";
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 8
                        anchors.rightMargin: 8
                        anchors.topMargin: 5
                        height: 40
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        text: String(modelData.title || "UNTITLED")
                        color: root.sameObservation(root.selectedEvent,modelData,String(modelData.kind || "news"))
                            ? root.ink : root.text
                        font.family: "monospace"
                        font.pixelSize: 11
                        font.bold: root.sameObservation(root.selectedEvent,modelData,String(modelData.kind || "news"))
                        elide: Text.ElideRight
                        style: Text.Outline
                        styleColor: RuntimeTheme.GGTheme.canvas
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.18";
                        anchors.left: parent.left
                        anchors.bottom: parent.bottom
                        anchors.leftMargin: 8
                        anchors.bottomMargin: 4
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        elide: Text.ElideRight
                        text: String(modelData.source || modelData.kind || "news").toUpperCase()
                            + " · "
                            + root.shortTime(modelData.time || modelData.published)
                            + (modelData.feed_stale ? " · CACHE" : "")
                        color: Number(modelData.risk_score || 0) >= 7 ? root.signalRed : root.muted
                        font.family: "monospace"
                        font.pixelSize: 9
                        style: Text.Outline
                        styleColor: RuntimeTheme.GGTheme.canvas
                    }
                    MouseArea {
                        id: newsHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.focusGlobe(modelData)
                    }
                }
            }
        }

        Item {
            id: detailCard
            visible: (root.page === "OVERVIEW" || root.page === "MAP")
                     && (root.navMode || root.selectedEvent)
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            width: Math.min(300, parent.width * 0.28)
            height: root.navMode
                ? Math.min(470, parent.height * 0.68)
                : Math.min(Math.max(168, detailColumn.height + 28), parent.height * 0.48)
            Rectangle {
                anchors.fill: parent
                color: root.navMode ? RuntimeTheme.GGTheme.raised : RuntimeTheme.GGTheme.panel
                opacity: 0.96
            }
            Item {
                id: detailPane
                objectName: "osintSharedPane"
                anchors.fill: parent
                Column {
                    visible: root.navMode
                    anchors.fill: parent
                    spacing: 5
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.19";
                        width: parent.width
                        text: root.navMeta !== ""
                            ? root.navMeta
                            : "TYPE A PLACE + ENTER · FIRST START · LAST END · DRAG TO REORDER"
                        color: root.muted
                        wrapMode: Text.WordWrap
                        font.family: "monospace"
                        font.pixelSize: 9
                    }
                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.20";
                        width: parent.width
                        text: root.navigationLabel()
                        color: overviewGlobe.positionState.fresh ? root.signalBlue : root.muted
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                    GgButton { property string uiColorScope: "ui.control.OsintSurface.1";
                        objectName: "osintFollowPositionButton"
                        text: overviewGlobe.positionState.following ? "STOP FOLLOWING" : "FOLLOW POSITION"
                        onClicked: overviewGlobe.setFollowing(!overviewGlobe.positionState.following)
                    }
                    ListView {
                        id: navPlaceList
                        width: parent.width
                        height: Math.min(25 * Math.max(root.navPlaces.length, 0), 140)
                        clip: true
                        visible: root.navPlaces.length > 0
                        model: root.navPlaces
                        spacing: 3
                        delegate: Item {
                            id: placeRow
                            required property string modelData
                            required property int index
                            width: navPlaceList.width
                            height: 22
                            z: placeDrag.drag.active ? 2 : 0
                            Rectangle {
                                id: placeChip
                                width: parent.width
                                height: 22
                                color: placeDrag.drag.active ? RuntimeTheme.GGTheme.hover : RuntimeTheme.GGTheme.raised
                                border.color: root.frameBorder
                                border.width: 1
                                radius: 4
                                antialiasing: true
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.21";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "⋮⋮  " + placeRow.modelData
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.22";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "✕"
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                MouseArea {
                                    id: placeDrag
                                    anchors.fill: parent
                                    anchors.rightMargin: 22
                                    hoverEnabled: true
                                    cursorShape: Qt.OpenHandCursor
                                    drag.target: placeChip
                                    drag.axis: Drag.YAxis
                                    onReleased: {
                                        var localY = placeChip.mapToItem(navPlaceList.contentItem, 0, placeChip.height / 2).y
                                        var target = Math.round(localY / 25)
                                        if (target < 0)
                                            target = 0
                                        if (target > root.navPlaces.length - 1)
                                            target = root.navPlaces.length - 1
                                        root.moveNavPlace(placeRow.index, target)
                                        placeChip.x = 0
                                        placeChip.y = 0
                                    }
                                }
                                MouseArea {
                                    anchors.right: parent.right
                                    width: 22
                                    height: parent.height
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.removeNavPlace(placeRow.index)
                                }
                            }
                        }
                    }
                    GgField { property string uiColorScope: "ui.widget.OsintSurface.GgField.4";
                        id: navDraftField
                        width: parent.width
                        placeholderText: root.navPlaces.length < 1
                            ? "START  (enter)"
                            : (root.navPlaces.length === 1 ? "END  (enter)" : "NEXT PLACE  (enter · goes between)")
                        text: root.navDraft
                        onTextChanged: root.navDraft = text
                        Keys.onReturnPressed: root.commitNavPlace()
                        Keys.onEnterPressed: root.commitNavPlace()
                    }
                    Row {
                        spacing: 6
                        Repeater {
                            model: [
                                {label: "GPS", action: "gps"},
                                {label: "ADD", action: "stop"},
                                {label: "ROUTE", action: "route"},
                                {label: "CLEAR", action: "clear"}
                            ]
                            delegate: Rectangle {
                                required property var modelData
                                width: navBtnLabel.implicitWidth + 12
                                height: 22
                                color: navBtnHit.containsMouse ? RuntimeTheme.GGTheme.hover : RuntimeTheme.GGTheme.raised
                                border.color: navBtnHit.containsMouse ? RuntimeTheme.GGTheme.dim : root.frameBorder
                                border.width: 1
                                radius: 4
                                antialiasing: true
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.23";
                                    id: navBtnLabel
                                    anchors.centerIn: parent
                                    text: modelData.label
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                MouseArea {
                                    id: navBtnHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (modelData.action === "gps") {
                                            if (root.navPlaces.length === 0
                                                    || String(root.navPlaces[0]).toLowerCase() !== "gps")
                                                root.navPlaces = ["GPS"].concat(root.navPlaces)
                                            overviewGlobe.locateGps()
                                        } else if (modelData.action === "stop") {
                                            root.commitNavPlace()
                                        } else if (modelData.action === "route") {
                                            root.runNavRoute()
                                        } else {
                                            root.clearNav()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                Flickable {
                    visible: !root.navMode && root.selectedEvent
                    anchors.fill: parent
                    clip: true
                    contentWidth: width
                    contentHeight: detailColumn.height
                    Column {
                        id: detailColumn
                        width: parent.width
                        spacing: 5
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.24";
                            width: parent.width
                            text: root.selectedEvent ? String(root.selectedEvent.title || "") : ""
                            color: root.ink
                            wrapMode: Text.WordWrap
                            font.family: "monospace"
                            font.pixelSize: 12
                            font.bold: true
                            style: Text.Outline
                            styleColor: RuntimeTheme.GGTheme.canvas
                        }
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.25";
                            width: parent.width
                            text: root.selectedEvent
                                ? String(root.selectedEvent.source || "")
                                    + " · "
                                    + String(root.selectedEvent.kind || "").toUpperCase()
                                : ""
                            color: root.ledgerGold
                            font.family: "monospace"
                            font.pixelSize: 9
                            style: Text.Outline
                            styleColor: RuntimeTheme.GGTheme.canvas
                        }
                        Image {
                            visible: !!(root.selectedEvent && (root.selectedEvent.photo || root.selectedEvent.media_url))
                            width: parent.width
                            height: visible ? 132 : 0
                            source: root.selectedEvent
                                ? String(root.selectedEvent.photo || root.selectedEvent.media_url || "")
                                : ""
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                        }
                        Repeater {
                            model: root.eventFacts(root.selectedEvent)
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.26";
                                required property string modelData
                                width: detailColumn.width
                                text: modelData
                                color: root.text
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                        }
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.27";
                            width: parent.width
                            visible: root.selectedEvent
                                && root.selectedEvent.kind !== "aircraft"
                                && root.selectedEvent.kind !== "cameras"
                                && String(root.selectedEvent.summary || "") !== ""
                            text: root.selectedEvent ? String(root.selectedEvent.summary || "") : ""
                            color: root.text
                            wrapMode: Text.WordWrap
                            font.family: "monospace"
                            font.pixelSize: 10
                        }
                        GgButton { property string uiColorScope: "ui.control.OsintSurface.2";
                            objectName: "osintCopyArticleButton"
                            visible: root.selectedEvent && root.selectedEvent.kind === "news" && !!root.selectedEvent.url
                            text: "COPY ARTICLE URL"
                            onClicked: root.copyText(root.selectedEvent.url)
                        }
                        GgButton {
                            objectName:"osintHoldSourceButton"
                            text:root.selectedEvent && root.heldSources[root.selectedEvent.kind] ? "RESUME SOURCE VIEW" : "HOLD SOURCE VIEW"
                            enabled:root.selectedEvent && !root.selectedEvent.cluster && ["aircraft","earthquakes","fires","satellites","news","gdelt","cameras"].indexOf(String(root.selectedEvent.kind))>=0
                            onClicked:root.setSourceHeld(root.selectedEvent.kind,!root.heldSources[root.selectedEvent.kind])
                        }
                        GgButton { property string uiColorScope: "ui.control.OsintSurface.3";
                            objectName: "osintSaveEvidenceButton"
                            text: "SAVE TO RESEARCH"
                            enabled: root.selectedEvent && !root.selectedEvent.cluster && !root.heldSources[root.selectedEvent.kind]
                                && root.surfaceHost && !!root.surfaceHost.osintRecordEvidence
                            onClicked: root.saveEvidence()
                        }
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.28";
                            width: parent.width
                            visible: root.evidenceNotice.length > 0
                            text: root.evidenceNotice
                            color: root.ledgerGold
                            wrapMode: Text.WordWrap
                            font.family: "monospace"
                            font.pixelSize: 10
                        }
                    }
                }
            }
        }

        Item {
            id: globeHud
            visible: root.page === "OVERVIEW" || root.page === "MAP"
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            width: Math.min(470, parent.width - intelCard.width - 16)
            height: 92
            Column {
                spacing: 4
                Row {
                    spacing: 6
                    Repeater {
                        model: [
                            {label: "3D", mode: "globe"},
                            {label: "2D", mode: "mercator"},
                            {label: "TERRAIN", mode: "terrain"},
                            {label: "BUILDINGS", mode: "buildings"},
                            {label: "LOCAL DATA", mode: "footprints"},
                            {label: "RESET", mode: "reset"},
                            {label: "NAV", mode: "nav"},
                            {label: "POS", mode: "position"},
                            {label: "NEARBY", mode: "nearby"}
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            width: hudBtnText.implicitWidth + 16
                            height: 24
                            color: hudBtnHit.containsMouse ? RuntimeTheme.GGTheme.raised : "#181818cc"
                            border.color: (
                                (modelData.mode === "globe" && !(overviewGlobe.savedView && overviewGlobe.savedView.projection === "mercator"))
                                || (modelData.mode === "mercator" && overviewGlobe.savedView && overviewGlobe.savedView.projection === "mercator")
                                || (modelData.mode === "nav" && root.navMode)
                                || (modelData.mode === "position" && overviewGlobe.positionEnabled)
                                || (modelData.mode === "nearby" && root.nearbyEnabled)
                                || (modelData.mode === "terrain" && overviewGlobe.savedView && overviewGlobe.savedView.terrainEnabled)
                                || (modelData.mode === "buildings" && overviewGlobe.savedView && overviewGlobe.savedView.buildingsEnabled)
                            ) ? root.ledgerGold : root.frameBorder
                            border.width: 1
                            radius: 4
                            antialiasing: true
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.29";
                                id: hudBtnText
                                anchors.centerIn: parent
                                text: modelData.label
                                color: parent.border.color === root.ledgerGold ? root.ledgerGold : root.text
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                            MouseArea {
                                id: hudBtnHit
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (modelData.mode === "reset")
                                        overviewGlobe.resetView()
                                    else if (modelData.mode === "nav")
                                        root.openNav()
                                    else if (modelData.mode === "position")
                                        overviewGlobe.setPositionEnabled(!overviewGlobe.positionEnabled)
                                    else if (modelData.mode === "nearby")
                                        root.nearbyEnabled = !root.nearbyEnabled
                                    else if (modelData.mode === "terrain")
                                        overviewGlobe.setTerrain(!(overviewGlobe.savedView && overviewGlobe.savedView.terrainEnabled))
                                    else if (modelData.mode === "buildings")
                                        overviewGlobe.setBuildings(!(overviewGlobe.savedView && overviewGlobe.savedView.buildingsEnabled))
                                    else if (modelData.mode === "footprints") footprintDialog.open()
                                    else
                                        overviewGlobe.setProjection(modelData.mode)
                                }
                            }
                        }
                    }
                }
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.30";
                    width: parent.width
                    text: root.positionLabel()
                    color: overviewGlobe.positionState.fresh ? root.signalBlue : root.muted
                    font.family: "monospace"
                    font.pixelSize: 10
                    elide: Text.ElideRight
                }
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.31";
                    text: (overviewGlobe.savedView ? overviewGlobe.savedView.terrainStatus : "TERRAIN OFF")
                        + " · " + (overviewGlobe.savedView ? String(overviewGlobe.savedView.buildingsStatus || "BUILDINGS UNKNOWN") : "BUILDINGS UNKNOWN")
                    color: root.muted
                    font.family: "monospace"
                    font.pixelSize: 10
                }
                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.32";
                    text: (
                        overviewGlobe.savedView && overviewGlobe.savedView.projection === "mercator"
                            ? "2D MAP"
                            : "3D GLOBE"
                    )
                    + " · "
                    + root.number(overviewGlobe.pointCount)
                    + " EVENTS · ZOOM "
                    + (overviewGlobe.savedView && overviewGlobe.savedView.zoom !== undefined
                        ? Number(overviewGlobe.savedView.zoom).toFixed(1)
                        : "—")
                    color: root.muted
                    font.family: "monospace"
                    font.pixelSize: 10
                    style: Text.Outline
                    styleColor: RuntimeTheme.GGTheme.canvas
                }
            }
        }

        StackLayout {
            id: pages
            visible: root.page !== "OVERVIEW" && root.page !== "MAP"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            currentIndex: Math.max(0, root.nav.indexOf(root.page))

            Item {
                id: overviewPage
                objectName: "osintOverviewPage"
            }

            Item {
                id: mapPage
                objectName: "osintMapPage"
                TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.7";
                    visible: false
                    leftLegend: "EVENT MAP"
                    rightLegend: root.number(root.renderedPointCount()) + " POINTS"
                    borderColor: root.frameBorder
                    fill: root.panel
                }
                TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.8";
                    visible: false
                    leftLegend: "LAYER COUNTS"
                    borderColor: root.frameBorder
                    fill: root.panel
                        Column {
                            anchors.fill: parent
                            spacing: 8
                            Repeater {
                                model: [
                                    {key: "aircraft", label: "AIRCRAFT"},
                                    {key: "earthquakes", label: "SEISMIC"},
                                    {key: "fires", label: "FIRES"},
                                    {key: "satellites", label: "SATELLITES"},
                                    {key: "news", label: "NEWS"},
                                    {key: "conflicts", label: "WATCHLIST"},
                                    {key: "cameras", label: "ALPR PINS"}
                                ]
                                delegate: Item {
                                    required property var modelData
                                    width: parent.width
                                    height: 23
                                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.33";
                                        anchors.left: parent.left
                                        text: modelData.label
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.34";
                                        anchors.right: parent.right
                                        text: root.number(root.count(modelData.key))
                                        color: root.ink
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                }
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.35";
                                width: parent.width
                                text: "MapLibre 3D globe with OpenFreeMap dark tiles, local land fallback, and bounded public feed points."
                                color: root.muted
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 9
                            }
                        }
                    }
            }

            Item {
                id: flightsPage
                objectName: "osintFlightsPage"
                Column {
                    anchors.fill: parent
                    spacing: 10
                    Row {
                        width: parent.width
                        height: 100
                        spacing: 10
                        TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.9";
                            width: parent.width * 0.33 - 7
                            height: parent.height
                            leftLegend: "AIRCRAFT"
                            borderColor: root.frameBorder
                            fill: root.panel
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.36";
                                anchors.left: parent.left
                                anchors.leftMargin: 6
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 7
                                text: root.number(root.count("aircraft"))
                                color: root.signalBlue
                                font.family: "monospace"
                                font.pixelSize: 25
                            }
                        }
                        TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.10";
                            width: parent.width * 0.67 - 3
                            height: parent.height
                            leftLegend: "FLIGHT SNAPSHOT"
                            rightLegend: String(root.payload.focus && root.payload.focus.label || "REGION")
                            borderColor: root.frameBorder
                            fill: root.panel
                            TmogSpark { property string uiColorScope: "ui.widget.OsintSurface.TmogSpark.11";
                                anchors.fill: parent
                                values: root.history("aircraft")
                                stroke: root.signalBlue
                                fill: "#192631"
                                yMax: 0
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.37";
                                anchors.left: parent.left
                                anchors.leftMargin: 6
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 5
                                text: "OPEN SKY · POSITION SNAPSHOT"
                                color: root.muted
                                font.family: "monospace"
                                font.pixelSize: 9
                            }
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.12";
                        width: parent.width
                        height: parent.height - 110
                        leftLegend: "AIRCRAFT TABLE"
                        rightLegend: "COPY CALLSIGN / ID"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: aircraftList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("aircraft")
                            delegate: Item {
                                required property var modelData
                                required property int index
                                width: aircraftList.width
                                height: 27
                                Rectangle {
                                    anchors.fill: parent
                                    color: rowHit.containsMouse ? RuntimeTheme.GGTheme.raised : (index % 2 ? "#171717" : "transparent")
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.38";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 6
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.23
                                    text: String(modelData.callsign || modelData.id || "UNKNOWN")
                                    color: root.ink
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.39";
                                    anchors.left: parent.left
                                    anchors.leftMargin: parent.width * 0.25
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.21
                                    text: String(modelData.country || "—")
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.40";
                                    anchors.left: parent.left
                                    anchors.leftMargin: parent.width * 0.48
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.18
                                    text: root.number(modelData.lat, 2) + " / " + root.number(modelData.lon, 2)
                                    color: root.signalBlue
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.41";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: root.number(modelData.alt_m) + "m"
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                MouseArea {
                                    id: rowHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.page = "OVERVIEW"
                                        root.selectEvent(root.asEvent(modelData, "aircraft"), true)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: seismicPage
                objectName: "osintSeismicPage"
                Row {
                    anchors.fill: parent
                    spacing: 10
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.13";
                        width: parent.width * 0.36
                        height: parent.height
                        leftLegend: "SEISMIC ACTIVITY"
                        rightLegend: "M2.5+ · 24H"
                        borderColor: root.frameBorder
                        fill: root.panel
                        TmogSpark { property string uiColorScope: "ui.widget.OsintSurface.TmogSpark.14";
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.bottom: summaryText.top
                            values: root.history("earthquakes")
                            stroke: root.ledgerGold
                            fill: "#2b2418"
                        }
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.42";
                            id: summaryText
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 8
                            text: root.number(root.count("earthquakes")) + " events in USGS feed"
                            color: root.text
                            font.family: "monospace"
                            font.pixelSize: 10
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.15";
                        width: parent.width * 0.64 - 10
                        height: parent.height
                        leftLegend: "EARTHQUAKES"
                        rightLegend: "USGS"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: quakeList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("earthquakes")
                            delegate: Item {
                                required property var modelData
                                width: quakeList.width
                                height: 32
                                Rectangle {
                                    anchors.fill: parent
                                    color: quakeHit.containsMouse ? RuntimeTheme.GGTheme.raised : "transparent"
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.43";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 7
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "M" + root.number(modelData.magnitude, 1)
                                    color: root.ledgerGold
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.44";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 52
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: String(modelData.place || "UNKNOWN LOCATION")
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.45";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 7
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 3
                                    text: root.number(modelData.depth_km, 0) + "km · " + root.shortTime(modelData.time)
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 8
                                }
                                MouseArea {
                                    id: quakeHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.page = "OVERVIEW"
                                        root.selectEvent(root.asEvent(modelData, "earthquakes"), true)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: firesPage
                objectName: "osintFiresPage"
                Row {
                    anchors.fill: parent
                    spacing: 10
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.16";
                        width: parent.width * 0.34
                        height: parent.height
                        leftLegend: "FIRES / EVENTS"
                        rightLegend: "NASA EONET"
                        borderColor: root.frameBorder
                        fill: root.panel
                        Column {
                            anchors.fill: parent
                            spacing: 10
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.46";
                                text: root.number(root.count("fires"))
                                color: root.signalRed
                                font.family: "monospace"
                                font.pixelSize: 28
                            }
                            TmogMeter { property string uiColorScope: "ui.widget.OsintSurface.TmogMeter.17";
                                width: parent.width
                                ratio: Math.min(1, root.count("fires") / 100)
                                segments: 22
                                onColor: root.signalRed
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.47";
                                width: parent.width
                                text: "Open EONET wildfire and volcano events with coordinates."
                                color: root.text
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.18";
                        width: parent.width * 0.66 - 10
                        height: parent.height
                        leftLegend: "ACTIVE EVENTS"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: firesList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("fires")
                            delegate: Item {
                                required property var modelData
                                width: firesList.width
                                height: 38
                                Rectangle {
                                    anchors.fill: parent
                                    color: fireHit.containsMouse ? RuntimeTheme.GGTheme.raised : "transparent"
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.48";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 7
                                    anchors.top: parent.top
                                    anchors.topMargin: 5
                                    anchors.right: parent.right
                                    text: String(modelData.title || "EVENT")
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.49";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 7
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 5
                                    text: String(modelData.category || "EVENT") + " · " + root.number(modelData.lat, 2) + "," + root.number(modelData.lon, 2)
                                    color: root.signalRed
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                MouseArea {
                                    id: fireHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.page = "OVERVIEW"
                                        root.selectEvent(root.asEvent(modelData, "fires"), true)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: spacePage
                objectName: "osintSpacePage"
                Column {
                    anchors.fill: parent
                    spacing: 10
                    Row {
                        width: parent.width
                        height: 112
                        spacing: 10
                        TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.19";
                            width: parent.width * 0.34
                            height: parent.height
                            leftLegend: "SOLAR WEATHER"
                            rightLegend: "NOAA SWPC"
                            borderColor: root.frameBorder
                            fill: root.panel
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.50";
                                anchors.left: parent.left
                                anchors.leftMargin: 7
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 7
                                text: "KP " + root.number(root.payload.solar && root.payload.solar.kp_index, 1)
                                color: root.ledgerGold
                                font.family: "monospace"
                                font.pixelSize: 22
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.51";
                                anchors.right: parent.right
                                anchors.rightMargin: 7
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 10
                                text: String(root.payload.solar && root.payload.solar.storm_level || "UNKNOWN")
                                color: root.text
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                        }
                        TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.20";
                            width: parent.width * 0.66 - 10
                            height: parent.height
                            leftLegend: "STATION CATALOG"
                            rightLegend: "CELESTRAK"
                            borderColor: root.frameBorder
                            fill: root.panel
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.52";
                                anchors.left: parent.left
                                anchors.leftMargin: 7
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 8
                                text: root.number(root.count("satellites")) + " tracked station objects"
                                color: root.signalViolet
                                font.family: "monospace"
                                font.pixelSize: 15
                            }
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.21";
                        width: parent.width
                        height: parent.height - 122
                        leftLegend: "SATELLITES"
                        rightLegend: "NORAD / STATIONS"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: satelliteList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("satellites")
                            delegate: Item {
                                required property var modelData
                                required property int index
                                width: satelliteList.width
                                height: 26
                                Rectangle {
                                    anchors.fill: parent
                                    color: satelliteHit.containsMouse ? RuntimeTheme.GGTheme.raised : (index % 2 ? "#171717" : "transparent")
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.53";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 7
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.55
                                    text: String(modelData.name || "UNKNOWN")
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.54";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 7
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "NORAD " + String(modelData.norad || "—") + " · INC " + root.number(modelData.inclination, 1) + "°"
                                    color: root.signalViolet
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                MouseArea {
                                    id: satelliteHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {root.page="OVERVIEW";root.selectEvent(root.asEvent(modelData,"satellites"),true)}
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: newsPage
                objectName: "osintNewsPage"
                TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.22";
                    anchors.fill: parent
                    leftLegend: "WORLD NEWS"
                    rightLegend: "BBC WORLD · RISK HEURISTIC"
                    borderColor: root.frameBorder
                    fill: root.panel
                    ListView {
                        id: newsList
                        anchors.fill: parent
                        clip: true
                        spacing: 5
                        model: root.rows("news")
                        delegate: Item {
                            required property var modelData
                            width: newsList.width
                            height: 58
                            Rectangle {
                                anchors.fill: parent
                                color: newsPageHit.containsMouse ? RuntimeTheme.GGTheme.raised : "transparent"
                                radius: 3
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.55";
                                anchors.left: parent.left
                                anchors.right: riskLabel.left
                                anchors.top: parent.top
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                anchors.topMargin: 7
                                text: String(modelData.title || "UNTITLED")
                                color: root.ink
                                font.family: "monospace"
                                font.pixelSize: 11
                                elide: Text.ElideRight
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.56";
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                anchors.bottomMargin: 7
                                text: String(modelData.source || "SOURCE") + " · " + root.shortTime(modelData.published)
                                color: root.muted
                                font.family: "monospace"
                                font.pixelSize: 9
                                elide: Text.ElideRight
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.57";
                                id: riskLabel
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.rightMargin: 8
                                anchors.topMargin: 7
                                text: "R" + String(modelData.risk_score || 1)
                                color: Number(modelData.risk_score || 0) >= 7 ? root.signalRed : root.ledgerGold
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                            MouseArea {
                                id: newsPageHit
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.page = "OVERVIEW"
                                    root.selectEvent(root.asEvent(modelData, "news"), true)
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: conflictPage
                objectName: "osintConflictPage"
                Row {
                    anchors.fill: parent
                    spacing: 10
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.23";
                        width: parent.width * 0.48
                        height: parent.height
                        leftLegend: "REFERENCE WATCHLIST"
                        rightLegend: "NOT LIVE VERIFIED"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: conflictList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("conflicts")
                            delegate: Item {
                                required property var modelData
                                width: conflictList.width
                                height: 29
                                Rectangle {
                                    anchors.fill: parent
                                    color: conflictHit.containsMouse ? RuntimeTheme.GGTheme.raised : "transparent"
                                }
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 7
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 7
                                    height: 7
                                    radius: 4
                                    color: Number(modelData.severity || 0) >= 4 ? root.signalRed : root.signalViolet
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.58";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 22
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: String(modelData.label || "ZONE")
                                    color: root.text
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.59";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "S" + String(modelData.severity || "—")
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                MouseArea {
                                    id: conflictHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.page = "OVERVIEW"
                                        root.selectEvent(root.asEvent(modelData, "conflicts"), true)
                                    }
                                }
                            }
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.24";
                        width: parent.width * 0.52 - 10
                        height: parent.height
                        leftLegend: "INTERPRETATION"
                        borderColor: root.frameBorder
                        fill: root.panel
                        Column {
                            anchors.fill: parent
                            spacing: 14
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.60";
                                width: parent.width
                                text: "OSIRIS REFERENCE LAYER"
                                color: root.signalViolet
                                font.family: "monospace"
                                font.pixelSize: 15
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.61";
                                width: parent.width
                                text: "The locations are a stable orientation layer for the map. They are not presented as a live incident feed and do not replace source verification."
                                color: root.text
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 11
                            }
                            TmogRail { property string uiColorScope: "ui.widget.OsintSurface.TmogRail.25";
                                leftLegend: "SOURCE"
                                rightLegend: "OSIRIS / README"
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.62";
                                width: parent.width
                                text: "Use NEWS, USGS, NASA and the source panel for current evidence."
                                color: root.muted
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }

            Item {
                id: camerasPage
                objectName: "osintCamerasPage"
                Column {
                    anchors.fill: parent
                    spacing: 10
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.26";
                        width: parent.width
                        height: 78
                        leftLegend: "PUBLIC CCTV"
                        rightLegend: "SNAPSHOT FEEDS"
                        borderColor: root.frameBorder
                        fill: root.panel
                        GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.63";
                            anchors.left: parent.left
                            anchors.leftMargin: 6
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 8
                            text: root.number(root.count("cameras")) + " public cameras · snapshot on click"
                            color: RuntimeTheme.GGTheme.cyan
                            font.family: "monospace"
                            font.pixelSize: 13
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.27";
                        width: parent.width
                        height: parent.height - 88
                        leftLegend: "PUBLIC OSM PINS"
                        rightLegend: "COPY OSM URL"
                        borderColor: root.frameBorder
                        fill: root.panel
                        ListView {
                            id: cameraList
                            anchors.fill: parent
                            clip: true
                            model: root.rows("cameras")
                            delegate: Item {
                                required property var modelData
                                required property int index
                                width: cameraList.width
                                height: 27
                                Rectangle {
                                    anchors.fill: parent
                                    color: camHit.containsMouse ? RuntimeTheme.GGTheme.raised : (index % 2 ? "#171717" : "transparent")
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.64";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 6
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.38
                                    text: String(modelData.brand || modelData.label || "ALPR")
                                    color: root.ink
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.65";
                                    anchors.left: parent.left
                                    anchors.leftMargin: parent.width * 0.42
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: root.number(modelData.lat, 2) + " / " + root.number(modelData.lon, 2)
                                    color: RuntimeTheme.GGTheme.cyan
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.66";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: String(modelData.zone || "PIN")
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                MouseArea {
                                    id: camHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.page = "OVERVIEW"
                                        root.selectEvent(root.asEvent(modelData, "cameras"), true)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: sourcesPage
                objectName: "osintSourcesPage"
                TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.28";
                    anchors.fill: parent
                    leftLegend: "SOURCE HEALTH"
                    rightLegend: String(root.payload.generated_at || "NOT FETCHED")
                    borderColor: root.frameBorder
                    fill: root.panel
                    Flickable {
                        anchors.fill: parent
                        contentWidth: width
                        contentHeight: sourceColumn.height
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.OsintSurface.GgScrollBar.29"; }
                        Column {
                            id: sourceColumn
                            width: parent.width
                            spacing: 5
                            Repeater {
                                model: root.rows("sources")
                            delegate: Item {
                                required property var modelData
                                width: parent.width
                                height: Math.max(88, sourceDetail.implicitHeight + 48)
                                Rectangle {
                                    anchors.fill: parent
                                    color: sourceHit.containsMouse ? RuntimeTheme.GGTheme.raised : "transparent"
                                    radius: 3
                                }
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 7
                                    height: 7
                                    radius: 4
                                    color: String(modelData.status || "IDLE") === "OK"
                                        ? root.ledgerGreen
                                        : (String(modelData.status || "") === "REFERENCE"
                                            ? root.signalViolet
                                            : (String(modelData.status || "") === "ERROR" ? root.signalRed
                                                : (String(modelData.status || "") === "IDLE" ? root.muted : root.ledgerGold)))
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.67";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 24
                                    anchors.top: parent.top
                                    anchors.topMargin: 6
                                    text: String(modelData.label || "SOURCE") + " · " + String(modelData.provider || "")
                                    color: root.ink
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.68";
                                    anchors.left: parent.left
                                    anchors.leftMargin: 24
                                    anchors.top: parent.top
                                    anchors.topMargin: 25
                                    text: root.sourceHealthText(modelData)
                                    color: root.muted
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.69";
                                    id: sourceDetail
                                    anchors.left: parent.left
                                    anchors.leftMargin: 24
                                    anchors.right: parent.right
                                    anchors.rightMargin: 76
                                    anchors.top: parent.top
                                    anchors.topMargin: 42
                                    text: "Success: " + String(modelData.last_success_at || "never")
                                        + " · Attempt: " + String(modelData.last_attempt_at || "never")
                                        + (modelData.feeds && modelData.feeds.length ? "\n" + modelData.feeds.map(function(feed) { return feed.provider + ": " + feed.status + " · " + feed.count }).join(" | ") : "")
                                        + (modelData.error ? "\n" + String(modelData.error) : "")
                                    color: modelData.error ? root.signalRed : root.muted
                                    wrapMode: Text.WordWrap
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.70";
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "COPY URL"
                                    color: root.ledgerGold
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                }
                                MouseArea {
                                    id: sourceHit
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.copyText(modelData.url)
                                }
                            }
                        }
                        }
                    }
                }
            }

            Item {
                id: reconPage
                objectName: "osintReconPage"
                Row {
                    anchors.fill: parent
                    spacing: 10
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.30";
                        width: parent.width * 0.55
                        height: parent.height
                        leftLegend: "RECON BOUNDARY"
                        rightLegend: "SAFE MODE"
                        borderColor: root.frameBorder
                        fill: root.panel
                        Column {
                            anchors.fill: parent
                            spacing: 14
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.71";
                                width: parent.width
                                text: "PUBLIC READ-ONLY RECON"
                                color: root.ledgerGreen
                                font.family: "monospace"
                                font.pixelSize: 16
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.72";
                                width: parent.width
                                text: "The native surface implements the observation side of OSIRIS: fixed public feeds, source health, event mapping and copyable references."
                                color: root.text
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 11
                            }
                            TmogRail { property string uiColorScope: "ui.widget.OsintSurface.TmogRail.31";
                                leftLegend: "ENABLED"
                                rightLegend: "PUBLIC FEEDS"
                            }
                            Repeater {
                                model: root.payload.recon && root.payload.recon.available || []
                                delegate: GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.73";
                                    required property string modelData
                                    width: parent.width
                                    text: "✓  " + modelData
                                    color: root.ledgerGreen
                                    font.family: "monospace"
                                    font.pixelSize: 10
                                }
                            }
                        }
                    }
                    TmogCard { property string uiColorScope: "ui.widget.OsintSurface.TmogCard.32";
                        width: parent.width * 0.45 - 10
                        height: parent.height
                        leftLegend: "NOT ENABLED"
                        rightLegend: "AUTHORIZATION REQUIRED"
                        borderColor: root.frameBorder
                        fill: root.panel
                        Column {
                            anchors.fill: parent
                            spacing: 10
                            Repeater {
                                model: root.payload.recon && root.payload.recon.not_enabled || []
                                delegate: Item {
                                    required property string modelData
                                    width: parent.width
                                    height: 27
                                    GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.74";
                                        anchors.left: parent.left
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: "—  " + modelData
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                }
                            }
                            GGText { textFormat: Text.PlainText; colorKey: "ui.OsintSurface.75";
                                width: parent.width
                                text: "Public feeds accept no user-supplied target, URL or credential. Save observations to the shared RESEARCH workspace to investigate and corroborate them."
                                color: root.ledgerGold
                                wrapMode: Text.WordWrap
                                font.family: "monospace"
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }

        }
    }
}
