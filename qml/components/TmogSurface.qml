
import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "TmogReadings.js" as Readings

Item {
    id: root
    objectName: "workspaceTmogPane"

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
    property bool sidebarCollapsed: false
    property string statusJson: "{}"
    property int selectedPid: -1
    property string page: "SUMMARY"
    property string perfKey: "CPU"
    property string processSortKey: "cpu_pct"
    property bool processSortDescending: true
    property real rangeStart: 0.72
    property real rangeEnd: 1.0
    property bool rangeActive: false
    readonly property var emptyHist: [0]
    readonly property int liveCap: 120
    property int liveTicks: 0
    // Keep the 60 Hz pulse, but let the displayed meters settle over ~0.3 s.
    // Raw telemetry and recorded backend samples remain unchanged.
    readonly property real visualTimeConstant: 0.14
    property real lastVisualTickMs: 0
    property real liveCpu: 0
    property real cpuVelocity: 0
    property var coreVelocities: []
    property var readingPulse: ({})
    property bool hasReadingPulse: false
    property var liveReadingHistory: ({})
    property var coreIdentityRows:[]
    property string readingGeneration: ""
    property string diskReadingRevision:""
    property var selectedObservation: ({})
    property bool demoPresentation:false
    property var savedLivePresentation:({})
    function presentDemo(enabled) {
        if(enabled===root.demoPresentation)return
        if(enabled){
            root.savedLivePresentation={history:root.liveReadingHistory,generation:root.readingGeneration,pulse:root.readingPulse,status:root.statusJson}
            root.demoPresentation=true
            var prepared=Readings.demoPayload()
            root.liveReadingHistory=prepared.reading_history
            root.readingGeneration=prepared.observation_source
            root.applyPulse(prepared,0.016)
            root.statusJson=JSON.stringify(Object.assign({},root.status,prepared))
        }else{
            var saved=root.savedLivePresentation
            root.demoPresentation=false
            root.liveReadingHistory=saved.history || {}
            root.readingGeneration=saved.generation || ""
            root.readingPulse=saved.pulse || {}
            root.statusJson=saved.status || "{}"
            root.savedLivePresentation={}
            root.refresh()
            root.tick()
        }
    }
    ListModel {id:diskObservationModel}
    function recordDisks(payload) {
        if(!Array.isArray(payload.disks))return
        var meta=payload.disk_observation || {},published=payload.published_wall_ms
        var stale=typeof published==="number" && (Date.now()-published>1000 || Date.now()-published < -1000)
        var revision=JSON.stringify([payload.observation_source || "",meta.sampled_at,meta.attempted_at,meta.error,payload.error || "",stale])
        if(revision===root.diskReadingRevision)return
        root.diskReadingRevision=revision
        var ids=payload.disks.map(function(row){return row.id})
        for(var i=diskObservationModel.count-1;i>=0;i--)if(ids.indexOf(diskObservationModel.get(i).diskId)<0)diskObservationModel.remove(i)
        payload.disks.forEach(function(original){
            var row=Object.assign({},original)
            if(payload.error || meta.error)row.state="ERROR"
            else if(stale)row.state="STALE"
            var index=-1
            for(var i=0;i<diskObservationModel.count;i++)if(diskObservationModel.get(i).diskId===row.id){index=i;break}
            var values={diskId:row.id,labelText:row.label,statusText:row.state,readText:row.state==="READY" && row.read_bps!==null?root.bps(row.read_bps):"--",writeText:row.state==="READY" && row.write_bps!==null?root.bps(row.write_bps):"--",rawJson:JSON.stringify(row)}
            if(index<0)diskObservationModel.append(values)
            else Object.keys(values).forEach(function(key){diskObservationModel.setProperty(index,key,values[key])})
        })
    }
    function graphMetric() {
        return ({CPU:"cpu_busy",GPU:"gpu_busy",MEMORY:"mem_pct",THERMALS:"temp_c",DISK:"disk_io_kib_s",NETWORK:"net_io_kib_s",ENERGY:"energy_w"})[root.perfKey] || "cpu_busy"
    }
    function observationRows(metric) {
        return root.liveReadingHistory[metric] || (root.status.reading_history || {})[metric] || []
    }
    function recordObservations(payload) {
        root.recordDisks(payload)
        var records=payload.observations
        if(!records || typeof records!=="object")return
        var generation=String(payload.observation_source || "")
        var sameGeneration=root.readingGeneration===generation
        var histories=sameGeneration?Object.assign({},root.liveReadingHistory):{}
        var changed=!sameGeneration
        root.readingGeneration=generation
        Object.keys(records).forEach(function(metric){
            var record=records[metric],previous=histories[metric] || []
            if(!previous.length || previous[previous.length-1].id!==record.id){
                var rows=previous.slice()
                rows.push(JSON.parse(JSON.stringify(record)))
                if(rows.length>root.liveCap)rows.splice(0,rows.length-root.liveCap)
                histories[metric]=rows
                changed=true
            }
        })
        if(changed)root.liveReadingHistory=histories
        var coreIds=Object.keys(histories).filter(function(key){return key.indexOf("core_")===0}).map(function(key){return Number(key.slice(5))}).sort(function(a,b){return a-b})
        if(JSON.stringify(coreIds)!==JSON.stringify(root.coreIdentityRows.map(function(row){return row.id})))root.coreIdentityRows=coreIds.map(function(id){return {id:id}})
    }
    function inspectObservation(value) {
        root.selectedObservation=JSON.parse(JSON.stringify(value || {}))
        observationPopup.open()
    }
    readonly property var pulseReadingFields: ["cpu_busy", "cores", "gpu_busy", "temp_c", "mhz", "mhz_max",
        "mem_used_kb", "mem_total_kb", "disk_read_bps", "disk_write_bps",
        "net_rx_bps", "net_tx_bps", "energy_w"]
    property real liveGpu: 0
    property real liveMemUsed: 0
    property real liveMemTotal: 0
    property real liveTemp: 0
    property real liveLoad1: 0
    property real liveLoad5: 0
    property real liveLoad15: 0
    property real liveMhz: 0
    property int liveMhzMax: 0
    property int liveDiskRead: 0
    property int liveDiskWrite: 0
    property int liveNetRx: 0
    property int liveNetTx: 0
    property var liveCpuHist: []
    property var liveGpuHist: []
    property var liveMemHist: []
    property var liveTempHist: []
    property var liveDiskHist: []
    property var liveNetHist: []
    property var liveEnergyHist: []
    property var liveCoreHists: []
    property real liveEnergy: 0
    property real liveEnergyYMax: 40
    property var menuRow: ({})
    property string menuKind: ""
    property real netRxPos: 0
    property real netRxVel: 0
    property real netTxPos: 0
    property real netTxVel: 0
    property real diskRPos: 0
    property real diskRVel: 0
    property real diskWPos: 0
    property real diskWVel: 0
    property real liveNetYMax: 64
    property real liveDiskYMax: 256
    property bool diskLampOn: false
    property bool cpuLampOn: false
    property bool networkLampOn: false
    property bool gpuLampOn: false

    readonly property var nav: [
        "SUMMARY",
        "PERFORMANCE",
        "PROCESSES",
        "SYSTEM",
        "STARTUP",
        "USERS",
        "SERVICES",
        "FREQ",
        "FLIGHT",
        "CONNECTIONS",
        "APPS",
        "DRIVERS",
        "DISK",
        "BENCHMARKS"
    ]

    readonly property var status: {
        try {
            return JSON.parse(root.statusJson || "{}")
        } catch (err) {
            return {}
        }
    }

    readonly property var processes: {
        var rows = root.status.processes
        if (rows && rows.length !== undefined)
            return rows
        return []
    }

    readonly property var selected: {
        var i
        for (i = 0; i < root.processes.length; i++) {
            if (Number(root.processes[i].pid) === root.selectedPid)
                return root.processes[i]
        }
        return null
    }

    readonly property var energy: root.status.energy || {}

    function navLabel(value) {
        var labels = {
            "SUMMARY": "Summary",
            "PERFORMANCE": "Performance",
            "PROCESSES": "Processes",
            "SYSTEM": "System Info",
            "STARTUP": "Startup apps",
            "USERS": "Users",
            "SERVICES": "Services",
            "FREQ": "Power & Freq",
            "FLIGHT": "Flight Recorder",
            "CONNECTIONS": "Connections",
            "APPS": "Installed Apps",
            "DRIVERS": "Drivers",
            "DISK": "Disk Space",
            "BENCHMARKS": "Benchmarks"
        }
        return labels[String(value || "")] || String(value || "")
    }

    function navIcon(value) {
        var icons = {
            "SUMMARY": "⌂",
            "PERFORMANCE": "▥",
            "PROCESSES": "▤",
            "SYSTEM": "ⓘ",
            "STARTUP": "▷",
            "USERS": "♙",
            "SERVICES": "⚙",
            "FREQ": "ϟ",
            "FLIGHT": "✈",
            "CONNECTIONS": "◎",
            "APPS": "▦",
            "DRIVERS": "⌁",
            "DISK": "▣",
            "BENCHMARKS": "◒"
        }
        return icons[String(value || "")] || "·"
    }

    function isProPage(value) {
        return ["FREQ", "FLIGHT", "CONNECTIONS", "APPS", "DRIVERS", "DISK", "BENCHMARKS"]
            .indexOf(String(value || "")) >= 0
    }

    function sortedProcesses(limit) {
        var rows = root.processes ? root.processes.slice() : []
        var key = root.processSortKey
        rows.sort(function(a, b) {
            var av = key === "name"
                ? String(a.comm || "").toLowerCase()
                : Number(a[key] || 0)
            var bv = key === "name"
                ? String(b.comm || "").toLowerCase()
                : Number(b[key] || 0)
            if (av < bv)
                return root.processSortDescending ? 1 : -1
            if (av > bv)
                return root.processSortDescending ? -1 : 1
            return Number(a.pid || 0) - Number(b.pid || 0)
        })
        if (limit !== undefined)
            return rows.slice(0, Math.max(0, Number(limit)))
        return rows
    }

    function toggleProcessSort(key) {
        if (root.processSortKey === key)
            root.processSortDescending = !root.processSortDescending
        else {
            root.processSortKey = key
            root.processSortDescending = key !== "name"
        }
    }

    function pressureLoad() {
        var pressure = root.status.pressure || {}
        if (pressure.cpu_some !== undefined && pressure.cpu_some !== null)
            return Math.min(100, Number(pressure.cpu_some || 0))
        var cores = Math.max(1, Number(root.status.core_count || 1))
        return Math.min(100, Number(root.n("load1") || 0) / cores * 100)
    }

    function memoryPressure() {
        var pressure = root.status.pressure || {}
        if (pressure.memory_some !== undefined && pressure.memory_some !== null)
            return Number(pressure.memory_some).toFixed(1) + "%"
        return "—"
    }

    function gpuLabel() {
        var rows = root.gpuRows()
        if (rows && rows.length !== undefined && rows.length > 0)
            return String(rows[0].name || rows[0].model || "GPU 0")
        return "GPU 0"
    }

    function gpuPayload() { return root.hasReadingPulse && root.readingPulse.gpu_sample ? root.readingPulse : root.status }
    function gpuRows() {
        var value = root.gpuPayload(), sample = value.gpu_sample
        var pulse = root.hasReadingPulse ? root.readingPulse : {}
        if (value.error || value.pending || (value.sample_errors || {}).gpu
                || pulse.error || pulse.pending || (pulse.sample_errors || {}).gpu) return []
        var ttl = sample && sample.stale_after_ms !== undefined ? sample.stale_after_ms : 15000
        if (sample && ((sample.status !== "READY" && sample.status !== "PARTIAL") || sample.error
                || typeof ttl !== "number" || !isFinite(ttl) || ttl < 0
                || typeof sample.age_ms !== "number" || !isFinite(sample.age_ms) || sample.age_ms < 0
                || sample.age_ms > Math.min(ttl, 15000)
                || typeof sample.sampled_at !== "number" || !isFinite(sample.sampled_at) || sample.sampled_at < 0)) return []
        return value.gpus || []
    }
    function gpuMiB(value) { return typeof value === "number" && isFinite(value) && value >= 0 ? (value / 1048576).toFixed(1) + " MiB" : "okänt" }
    function gpuMemoryText() {
        var rows = root.gpuRows()
        if (!rows.length) return "GPU-minne okänt"
        return "Dedikerat " + root.gpuMiB(rows[0].dedicated_used_bytes) + " · delat " + root.gpuMiB(rows[0].shared_used_bytes)
    }

    function rangeLabel() {
        if (!root.rangeActive)
            return "SELECT A HISTORY RANGE"
        var samples = root.status.flight_history
        var count = samples && samples.length !== undefined ? samples.length : 120
        var span = Math.max(1, Math.round((root.rangeEnd - root.rangeStart) * count))
        return "RANGE " + span + " SAMPLES"
    }

    function flightRows() {
        var samples = root.status.flight_history
        if (!root.rangeActive
                || !samples
                || samples.length === undefined
                || samples.length === 0)
            return root.sortedProcesses(17)
        var lo = Math.floor(Math.min(root.rangeStart, root.rangeEnd) * samples.length)
        var hi = Math.ceil(Math.max(root.rangeStart, root.rangeEnd) * samples.length)
        lo = Math.max(0, Math.min(samples.length - 1, lo))
        hi = Math.max(lo + 1, Math.min(samples.length, hi))
        var table = ({})
        var i
        for (i = lo; i < hi; i++) {
            var rows = samples[i].processes || []
            var j
            for (j = 0; j < rows.length; j++) {
                var row = rows[j] || {}
                var pid = String(row.pid || "")
                if (!pid)
                    continue
                if (!table[pid]) {
                    table[pid] = {
                        pid: Number(row.pid || 0),
                        comm: String(row.comm || ""),
                        cpu_pct: 0,
                        rss_kb: 0,
                        samples: 0
                    }
                }
                table[pid].cpu_pct += Number(row.cpu_pct || 0)
                table[pid].rss_kb = Math.max(table[pid].rss_kb, Number(row.rss_kb || 0))
                table[pid].samples += 1
            }
        }
        var out = []
        var keys = Object.keys(table)
        for (i = 0; i < keys.length; i++) {
            var item = table[keys[i]]
            item.cpu_pct = item.samples ? item.cpu_pct / item.samples : 0
            out.push(item)
        }
        out.sort(function(a, b) {
            return Number(b.cpu_pct || 0) - Number(a.cpu_pct || 0)
        })
        return out.slice(0, 17)
    }

    function clearRange() {
        root.rangeActive = false
        root.rangeStart = 0.72
        root.rangeEnd = 1.0
    }

    function refresh() {
        if(root.demoPresentation)return
        if (!root.surfaceHost || !root.surfaceHost.tmogSnapshot)
            return
        var raw = root.surfaceHost.tmogSnapshot(root.page)
        if (raw === root.statusJson)
            return
        root.statusJson = raw
        if (root.liveCpuHist.length < 2) {
            try {
                var parsed = JSON.parse(raw)
                if (parsed.cpu_hist && parsed.cpu_hist.length)
                    root.liveCpuHist = parsed.cpu_hist.slice()
                if (parsed.gpu_hist && parsed.gpu_hist.length)
                    root.liveGpuHist = parsed.gpu_hist.slice()
                if (parsed.mem_hist && parsed.mem_hist.length)
                    root.liveMemHist = parsed.mem_hist.slice()
                if (parsed.temp_hist && parsed.temp_hist.length)
                    root.liveTempHist = parsed.temp_hist.slice()
                if (parsed.disk_hist && parsed.disk_hist.length)
                    root.liveDiskHist = parsed.disk_hist.slice()
                if (parsed.net_hist && parsed.net_hist.length)
                    root.liveNetHist = parsed.net_hist.slice()
                root.liveCpu = Number(parsed.cpu_busy || 0)
                root.liveMemUsed = Number(parsed.mem_used_kb || 0)
                root.liveMemTotal = Number(parsed.mem_total_kb || 0)
                root.liveTemp = Number(parsed.temp_c || 0)
                root.liveMhz = Number(parsed.mhz || 0)
                root.liveMhzMax = Number(parsed.mhz_max || 0)
            } catch (err) {
            }
        }
    }

    function copyText(text) {
        if (root.surfaceHost && root.surfaceHost.tmogCopy)
            root.surfaceHost.tmogCopy(String(text || ""))
    }

    function armMenu(kind, row) {
        root.menuKind = kind
        root.menuRow = row || {}
    }

    function rowLabel(row) {
        if (!row)
            return ""
        if (row.name)
            return String(row.name)
        if (row.comm)
            return String(row.comm)
        if (row.path)
            return String(row.path)
        if (row.local)
            return String(row.local)
        return ""
    }

    function shortName(value) {
        var s = String(value || "")
        var at = s.indexOf("@")
        if (at > 0)
            return s.slice(0, at)
        return s
    }

    function openFullTmog() {
        if (!root.surfaceHost || !root.surfaceHost.openTmog)
            return
        root.surfaceHost.openTmog()
        root.refresh()
    }

    function hideEmbed() {
        if (root.surfaceHost && root.surfaceHost.hideTmog)
            root.surfaceHost.hideTmog()
    }

    function kib(value) {
        var amount = Number(value || 0)
        if (amount >= 1024 * 1024)
            return (amount / 1024 / 1024).toFixed(1) + "G"
        if (amount >= 1024)
            return (amount / 1024).toFixed(1) + "M"
        return String(Math.round(amount)) + "K"
    }

    function bps(value) {
        var amount = Number(value || 0)
        if (amount >= 1024 * 1024)
            return (amount / 1024 / 1024).toFixed(1) + " MB/s"
        if (amount >= 1024)
            return (amount / 1024).toFixed(1) + " KB/s"
        return String(Math.round(amount)) + " B/s"
    }

    function clock(seconds) {
        var s = Math.max(0, Number(seconds || 0))
        var h = Math.floor(s / 3600)
        var m = Math.floor((s % 3600) / 60)
        var r = Math.floor(s % 60)
        return String(h).padStart(2, "0") + ":"
            + String(m).padStart(2, "0") + ":"
            + String(r).padStart(2, "0")
    }

    function coreHistory(id, index) {
        // A core graph consumes only its own records. Asking every delegate
        // to build all core histories made each publication quadratic in the
        // number of cores. Keep raw values, gaps and record identity intact.
        var rows = root.observationRows("core_" + id)
        if (rows.length)
            return rows.map(function(row) { return row.state === "READY" ? row.value : null })
        return root.liveCoreHists[index] || root.emptyHist
    }

    function arr(name) {
        if(name==="cores" || name==="core_hist"){
            if(name==="cores" && root.coreIdentityRows.length)return root.coreIdentityRows
            var keys=Object.keys(root.liveReadingHistory).filter(function(key){return key.indexOf("core_")===0}).sort(function(a,b){return Number(a.slice(5))-Number(b.slice(5))})
            if(keys.length)return keys.map(function(key){var rows=root.observationRows(key);return name==="core_hist"?rows.map(function(row){return row.state==="READY"?row.value:null}):{id:Number(key.slice(5)),pct:rows[rows.length-1].value}})
        }
        var metric=({cpu_hist:"cpu_busy",gpu_hist:"gpu_busy",mem_hist:"mem_pct",temp_hist:"temp_c",disk_hist:"disk_io_kib_s",net_hist:"net_io_kib_s",energy_hist:"energy_w"})[name]
        var recorded=metric?root.observationRows(metric):[]
        if(recorded.length)return recorded.map(function(row){return row.state==="READY"?row.value:null})
        if (name === "cpu_hist")
            return root.liveCpuHist.length ? root.liveCpuHist : (root.status.cpu_hist || root.emptyHist)
        if (name === "gpu_hist")
            return root.liveGpuHist.length ? root.liveGpuHist : (root.status.gpu_hist || root.emptyHist)
        if (name === "mem_hist")
            return root.liveMemHist.length ? root.liveMemHist : (root.status.mem_hist || root.emptyHist)
        if (name === "temp_hist")
            return root.liveTempHist.length ? root.liveTempHist : (root.status.temp_hist || root.emptyHist)
        if (name === "disk_hist")
            return root.liveDiskHist.length ? root.liveDiskHist : (root.status.disk_hist || root.emptyHist)
        if (name === "net_hist")
            return root.liveNetHist.length ? root.liveNetHist : (root.status.net_hist || root.emptyHist)
        if (name === "energy_hist")
            return root.liveEnergyHist.length ? root.liveEnergyHist : (root.status.energy_hist || root.emptyHist)
        if (name === "core_hist")
            return root.liveCoreHists
        var rows = root.status[name]
        if (rows && rows.length !== undefined)
            return rows
        return []
    }

    function metricText(name, digits, suffix) {
        return Readings.text(root.readingSource(name), name, digits, suffix)
    }

    function historyColorKey(name) {
        var series={cpu_hist:"cpu",cpu_busy:"cpu",CPU:"cpu",gpu_hist:"gpu",gpu_busy:"gpu",GPU:"gpu",mem_hist:"memory",mem_used_kb:"memory",MEMORY:"memory",temp_hist:"temperature",temp_c:"temperature",THERMALS:"temperature",net_hist:"network",NETWORK:"network",disk_hist:"disk",DISK:"disk",energy_hist:"energy",ENERGY:"energy",mhz:"frequency"}
        return "ui.chart.tmog."+(series[name] || String(name).toLowerCase())
    }

    function activityReading(name) {
        return Readings.value(root.readingSource(name),name)
    }

    function readingSource(name) {
        return root.hasReadingPulse && root.pulseReadingFields.indexOf(name) >= 0 ? root.readingPulse : root.status
    }

    function metricKib(name) {
        var value = Readings.value(root.readingSource(name), name)
        return value === null ? "--" : root.kib(value)
    }

    function coreText(index) {
        return Readings.coreText(root.readingSource("cores"), index, 1)
    }

    function energySource() {
        return String(root.hasReadingPulse && root.readingPulse.energy_source !== undefined
            ? root.readingPulse.energy_source : (root.energy.source || "UNKNOWN"))
    }

    function n(name, fallback) {
        var fb = fallback === undefined ? 0 : fallback
        if (name === "cpu_busy")
            return root.liveTicks > 0 ? root.liveCpu : Number(root.status.cpu_busy || fb)
        if (name === "gpu_busy")
            return root.liveTicks > 0 ? root.liveGpu : Number(root.status.gpu_busy || fb)
        if (name === "mem_used_kb")
            return root.liveTicks > 0 ? root.liveMemUsed : Number(root.status.mem_used_kb || fb)
        if (name === "mem_total_kb")
            return root.liveTicks > 0
                ? (root.liveMemTotal || fb)
                : Number(root.status.mem_total_kb || fb)
        if (name === "temp_c")
            return root.liveTicks > 0 ? root.liveTemp : Number(root.status.temp_c || fb)
        if (name === "load1")
            return root.liveTicks > 0 ? root.liveLoad1 : Number(root.status.load1 || fb)
        if (name === "load5")
            return root.liveTicks > 0 ? root.liveLoad5 : Number(root.status.load5 || fb)
        if (name === "load15")
            return root.liveTicks > 0 ? root.liveLoad15 : Number(root.status.load15 || fb)
        if (name === "mhz")
            return root.liveTicks > 0 ? root.liveMhz : Number(root.status.mhz || fb)
        if (name === "mhz_max")
            return root.liveTicks > 0 ? root.liveMhzMax : Number(root.status.mhz_max || fb)
        if (name === "disk_read_bps")
            return root.liveTicks > 0 ? root.liveDiskRead : Number(root.status.disk_read_bps || fb)
        if (name === "disk_write_bps")
            return root.liveTicks > 0 ? root.liveDiskWrite : Number(root.status.disk_write_bps || fb)
        if (name === "net_rx_bps")
            return root.liveTicks > 0 ? root.liveNetRx : Number(root.status.net_rx_bps || fb)
        if (name === "net_tx_bps")
            return root.liveTicks > 0 ? root.liveNetTx : Number(root.status.net_tx_bps || fb)
        if (name === "energy_w")
            return root.liveTicks > 0
                ? root.liveEnergy
                : Number(root.status.energy && root.status.energy.watts || fb)
        if (name === "disk_led")
            return Math.min(1, (root.liveDiskRead + root.liveDiskWrite) / (8 * 1024 * 1024))
        var v = root.status[name]
        if (v === undefined || v === null)
            return fb
        return Number(v)
    }

    function pushHist(hist, value) {
        var next = hist && hist.length !== undefined ? hist.slice() : []
        next.push(Number(value || 0))
        if (next.length > root.liveCap)
            next.splice(0, next.length - root.liveCap)
        return next
    }

    function dampValue(current, target, dt) {
        var goal = Math.max(0, Number(target || 0))
        if (!isFinite(goal))
            return current
        if (root.liveTicks === 0)
            return goal
        var weight = 1 - Math.exp(-dt / root.visualTimeConstant)
        return current + (goal - current) * weight
    }

    function springFollow(pos, vel, target, dt) {
        var goal = Math.max(0, Number(target || 0))
        // Exact critically damped step: stable under uneven frame spacing,
        // with a gentle release and no oscillating underdamped envelope.
        var omega = goal > pos ? 12 : 9
        var offset = pos - goal
        var impulse = vel + omega * offset
        var decay = Math.exp(-omega * dt)
        pos = goal + (offset + impulse * dt) * decay
        vel = (vel - omega * impulse * dt) * decay
        if (pos < 0) {
            pos = 0
            vel = 0
        }
        return [pos, vel]
    }

    function applyPulse(payload, elapsedSeconds) {
        var p = payload || {}
        root.recordObservations(p)
        root.readingPulse = p
        root.hasReadingPulse = true
        var dt = Number(elapsedSeconds || p.dt || 1 / 60)
        if (!isFinite(dt) || dt <= 0)
            dt = 1 / 60
        dt = Math.min(0.05, dt)
        var sprung
        sprung = root.springFollow(root.netRxPos, root.netRxVel, p.net_rx_bps, dt)
        root.netRxPos = sprung[0]
        root.netRxVel = sprung[1]
        sprung = root.springFollow(root.netTxPos, root.netTxVel, p.net_tx_bps, dt)
        root.netTxPos = sprung[0]
        root.netTxVel = sprung[1]
        sprung = root.springFollow(root.diskRPos, root.diskRVel, p.disk_read_bps, dt)
        root.diskRPos = sprung[0]
        root.diskRVel = sprung[1]
        sprung = root.springFollow(root.diskWPos, root.diskWVel, p.disk_write_bps, dt)
        root.diskWPos = sprung[0]
        root.diskWVel = sprung[1]
        // User-approved: use the existing disk/network spring, unchanged.
        sprung = root.springFollow(root.liveCpu, root.cpuVelocity, p.cpu_busy, dt)
        root.liveCpu = sprung[0]
        root.cpuVelocity = sprung[1]
        root.liveGpu = root.dampValue(root.liveGpu, p.gpu_busy, dt)
        root.liveMemUsed = root.dampValue(root.liveMemUsed, p.mem_used_kb, dt)
        root.liveMemTotal = Number(p.mem_total_kb || 0)
        root.liveTemp = root.dampValue(root.liveTemp, p.temp_c, dt)
        root.liveLoad1 = root.dampValue(root.liveLoad1, p.load1, dt)
        root.liveLoad5 = root.dampValue(root.liveLoad5, p.load5, dt)
        root.liveLoad15 = root.dampValue(root.liveLoad15, p.load15, dt)
        root.liveMhz = root.dampValue(root.liveMhz, p.mhz, dt)
        root.liveMhzMax = Number(p.mhz_max || 0)
        root.liveDiskRead = root.diskRPos
        root.liveDiskWrite = root.diskWPos
        root.liveNetRx = root.netRxPos
        root.liveNetTx = root.netTxPos
        root.liveCpuHist = root.pushHist(root.liveCpuHist, root.liveCpu)
        root.liveGpuHist = root.pushHist(root.liveGpuHist, root.liveGpu)
        root.liveMemHist = root.pushHist(
            root.liveMemHist,
            root.liveMemTotal ? (root.liveMemUsed / root.liveMemTotal * 100) : 0
        )
        root.liveTempHist = root.pushHist(root.liveTempHist, root.liveTemp)
        root.liveDiskHist = root.pushHist(
            root.liveDiskHist,
            (root.liveDiskRead + root.liveDiskWrite) / 1024.0
        )
        root.liveNetHist = root.pushHist(
            root.liveNetHist,
            (root.liveNetRx + root.liveNetTx) / 1024.0
        )
        if (p.energy_w !== undefined && p.energy_w !== null)
            root.liveEnergy = root.dampValue(root.liveEnergy, p.energy_w, dt)
        root.liveEnergyHist = root.pushHist(root.liveEnergyHist, root.liveEnergy)
        if (root.liveEnergy * 1.3 > root.liveEnergyYMax)
            root.liveEnergyYMax = Math.max(40, root.liveEnergy * 1.3)
        var netNow = (root.liveNetRx + root.liveNetTx) / 1024.0
        var diskNow = (root.liveDiskRead + root.liveDiskWrite) / 1024.0
        if (netNow * 1.2 > root.liveNetYMax)
            root.liveNetYMax = netNow * 1.2
        else
            root.liveNetYMax += (Math.max(64, netNow * 1.2) - root.liveNetYMax) * 0.01
        if (diskNow * 1.2 > root.liveDiskYMax)
            root.liveDiskYMax = diskNow * 1.2
        else
            root.liveDiskYMax += (Math.max(256, diskNow * 1.2) - root.liveDiskYMax) * 0.01
        var diskIo = Number(root.activityReading("disk_read_bps") || 0) + Number(root.activityReading("disk_write_bps") || 0)
        if (diskIo < 1024)
            root.diskLampOn = false
        else
            root.diskLampOn = (root.liveTicks % 6) < 3
        // Reuse the existing sampled activity cadence. Unknown/stale readings
        // remain off; colour choices never manufacture activity or a timer.
        var cpuActivity=root.activityReading("cpu_busy")
        var gpuActivity=root.activityReading("gpu_busy")
        var netReceive=root.activityReading("net_rx_bps"),netSend=root.activityReading("net_tx_bps")
        root.cpuLampOn=cpuActivity!==null && cpuActivity>0 && (root.liveTicks%6)<3
        root.gpuLampOn=gpuActivity!==null && gpuActivity>0 && (root.liveTicks%6)<3
        root.networkLampOn=(netReceive!==null || netSend!==null) && Number(netReceive||0)+Number(netSend||0)>0 && (root.liveTicks%6)<3
        // Curves retain raw sampled records; spring smoothing is presentation
        // only and never manufactures per-core measurement times or values.

    }

    function tick() {
        if(root.demoPresentation)return
        if (!root.surfaceHost || !root.surfaceHost.tmogPulse)
            return
        var now = Date.now()
        var elapsed = root.lastVisualTickMs > 0 ? (now - root.lastVisualTickMs) / 1000 : 1 / 60
        root.lastVisualTickMs = now
        try {
            root.applyPulse(JSON.parse(root.surfaceHost.tmogPulse() || "{}"), elapsed)
        } catch (err) {
        }
        root.liveTicks += 1
        if (root.liveTicks % 60 === 0) {
            root.refresh()
        }
    }

    Timer {
        interval: 16
        running: root.visible
        repeat: true
        onTriggered: root.tick()
    }

    onPageChanged: {
        if (root.visible)
            root.refresh()
    }

    onVisibleChanged: {
        root.lastVisualTickMs = 0
        if (visible)
            root.refresh()
        else {
            observationPopup.close()
            root.hideEmbed()
        }
    }

    Component.onCompleted: root.refresh()

    Dialog {
        id:observationPopup;objectName:"tmogObservationPopup"
        parent:Overlay.overlay;anchors.centerIn:parent
        popupType:Popup.Item;modal:false;dim:false
        title:"TMOG · observation"
        width:Math.max(280,Math.min(620,parent?parent.width-24:620))
        height:Math.max(240,Math.min(560,parent?parent.height-24:560))
        standardButtons:Dialog.Close
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:4}
        contentItem:ColumnLayout {
          GgButton {objectName:"tmogObservationCopy";text:"Kopiera JSON";onClicked:root.copyText(JSON.stringify(root.selectedObservation,null,2))}
          ScrollView {id:observationScroll;Layout.fillWidth:true;Layout.fillHeight:true;clip:true;TextArea {
            objectName:"tmogObservationJSON";readOnly:true;selectByMouse:true
            width:observationScroll.availableWidth
            color:RuntimeTheme.GGTheme.text;font.family:"monospace";font.pixelSize:11
            textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap
            text:JSON.stringify(root.selectedObservation,null,2)
          }}
        }
    }

    Item {
        id: chrome
        anchors.fill: parent
        anchors.leftMargin: 8
        anchors.rightMargin: 12
        anchors.topMargin: 8
        anchors.bottomMargin: 10

        Rectangle {
            anchors.fill: parent
            color: RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.edge
            border.width: 1
            radius: 4
            antialiasing: true
        }

        Rectangle {
            id: sidebar
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: root.sidebarCollapsed ? 48 : Math.max(154, Math.min(210, parent.width * 0.17))
            color: RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.edge
            border.width: 1
            radius: 4
            antialiasing: true

            Behavior on width {
                NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
            }

            Column {
                id: navCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: navBottom.top
                anchors.margins: 10
                spacing: 3

                Item {
                    width: navCol.width
                    height: 30
                    GGText { colorKey: "ui.TmogSurface.1";
                        anchors.centerIn: parent
                        text: "☰"
                        color: root.ink
                        font.pixelSize: 20
                        font.family: "monospace"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.sidebarCollapsed = !root.sidebarCollapsed
                    }
                }

                Repeater {
                    model: root.nav.slice(0, 7)
                    delegate: Item {
                        required property string modelData
                        width: navCol.width
                        height: 30
                        Rectangle {
                            anchors.fill: parent
                            color: root.page === modelData ? root.selectedPanel
                                : (hit.containsMouse ? "#202a35" : "transparent")
                            radius: 4
                        }
                        GGText { colorKey: "ui.TmogSurface.2";
                            visible: !root.sidebarCollapsed
                            anchors.left: parent.left
                            anchors.leftMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.navIcon(modelData)
                            color: root.page === modelData ? root.ledgerGold : root.muted
                            font.family: "monospace"
                            font.pixelSize: 15
                        }
                        GGText { colorKey: "ui.TmogSurface.3";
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
                        }
                        GGText { colorKey: "ui.TmogSurface.4";
                            visible: root.sidebarCollapsed
                            anchors.centerIn: parent
                            text: root.navIcon(modelData)
                            color: root.page === modelData ? root.ledgerGold : root.muted
                            font.family: "monospace"
                            font.pixelSize: 15
                        }
                        MouseArea {
                            id: hit
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.page = modelData
                        }
                    }
                }

                Item { width: 1; height: 7 }

                Rectangle {
                    width: navCol.width
                    height: 1
                    color: RuntimeTheme.GGTheme.selected
                }

                GGText { colorKey: "ui.TmogSurface.5";
                    width: navCol.width
                    text: root.sidebarCollapsed ? "" : "PRO"
                    color: root.ledgerGold
                    font.family: "monospace"
                    font.pixelSize: 10
                    font.bold: true
                    leftPadding: 12
                    topPadding: 4
                    bottomPadding: 2
                }

                Repeater {
                    model: root.nav.slice(7)
                    delegate: Item {
                        required property string modelData
                        width: navCol.width
                        height: 30
                        Rectangle {
                            anchors.fill: parent
                            color: root.page === modelData ? root.selectedPanel
                                : (hit.containsMouse ? "#202a35" : "transparent")
                            radius: 4
                        }
                        GGText { colorKey: "ui.TmogSurface.6";
                            visible: !root.sidebarCollapsed
                            anchors.left: parent.left
                            anchors.leftMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.navIcon(modelData)
                            color: root.page === modelData ? root.ledgerGold : root.muted
                            font.family: "monospace"
                            font.pixelSize: 15
                        }
                        GGText { colorKey: "ui.TmogSurface.7";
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
                        }
                        GGText { colorKey: "ui.TmogSurface.8";
                            visible: root.sidebarCollapsed
                            anchors.centerIn: parent
                            text: root.navIcon(modelData)
                            color: root.page === modelData ? root.ledgerGold : root.muted
                            font.family: "monospace"
                            font.pixelSize: 15
                        }
                        MouseArea {
                            id: hit
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.page = modelData
                        }
                    }
                }
            }

            Item {
                id: navBottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: root.sidebarCollapsed ? 50 : 74

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    height: 1
                    color: RuntimeTheme.GGTheme.selected
                }
                GGText { colorKey: "ui.TmogSurface.9";
                    visible: !root.sidebarCollapsed
                    anchors.left: parent.left
                    anchors.leftMargin: 14
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 42
                    text: "TMOG"
                    color: "#6f9d9a"
                    font.family: "monospace"
                    font.pixelSize: 16
                    font.bold: true
                    font.letterSpacing: 1.2
                }
                GGText { colorKey: "ui.TmogSurface.10";
                    visible: !root.sidebarCollapsed
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 12
                    text: "⚙  SETTINGS       ◈  COLORS"
                    color: root.muted
                    font.family: "monospace"
                    font.pixelSize: 11
                }
                GGText { colorKey: "ui.TmogSurface.11";
                    visible: root.sidebarCollapsed
                    anchors.centerIn: parent
                    text: "⚙"
                    color: root.muted
                    font.family: "monospace"
                    font.pixelSize: 16
                }
            }
        }

        Rectangle {
            id: navSep
            anchors.left: sidebar.right
            anchors.leftMargin: 12
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: 1
            color: RuntimeTheme.GGTheme.selected
        }

        Item {
            id: mainHeader
            anchors.left: navSep.right
            anchors.leftMargin: 18
            anchors.right: parent.right
            anchors.top: parent.top
            height: 54

            GGText { colorKey: "ui.TmogSurface.12";
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: String(root.page)
                color: root.ink
                font.family: "monospace"
                font.pixelSize: 18
                font.bold: false
            }
            GGText { colorKey: "ui.TmogSurface.13";
                anchors.left: parent.left
                anchors.leftMargin: 2
                anchors.top: parent.top
                anchors.topMargin: 5
                objectName:"tmogPresentationOrigin"
                text: "GG / TMOG · BETA 3 · "+(root.demoPresentation?"DEMO · förberedda data":"LIVE")
                color: root.muted
                font.family: "monospace"
                font.pixelSize: 9
                visible: parent.height > 40
            }
            Rectangle {
                anchors.right: fullTmogButton.left
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                width: refreshLabel.implicitWidth + 24
                height: 28
                color: refreshHit.pressed ? RuntimeTheme.GGTheme.raised : "#181b1f"
                border.color: refreshHit.containsMouse ? root.ledgerGold : "#3c444d"
                border.width: 1
                radius: 3
                GGText { colorKey: "ui.TmogSurface.14";
                    id: refreshLabel
                    anchors.centerIn: parent
                    text: root.demoPresentation?"DEMO ▾":"↻  REFRESH ▾"
                    color: root.text
                    font.family: "monospace"
                    font.pixelSize: 11
                }
                MouseArea {
                    id: refreshHit
                    objectName:"tmogPresentationMenuButton"
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: presentationMenu.popup(refreshHit,0,refreshHit.height)
                }
            }
            Rectangle {
                id: fullTmogButton
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                width: fullTmogLabel.implicitWidth + 24
                height: 28
                color: fullTmogHit.pressed ? "#2d382f" : "#1a2820"
                border.color: fullTmogHit.containsMouse ? root.ledgerGreen : "#486553"
                border.width: 1
                radius: 3
                GGText { colorKey: "ui.TmogSurface.15";
                    id: fullTmogLabel
                    anchors.centerIn: parent
                    text: "OPEN FULL TMOG"
                    color: root.ledgerGreen
                    font.family: "monospace"
                    font.pixelSize: 11
                    font.bold: true
                }
                MouseArea {
                    id: fullTmogHit
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.openFullTmog()
                }
            }
        }

        Item {
            id: field
            anchors.left: navSep.right
            anchors.leftMargin: 18
            anchors.right: parent.right
            anchors.top: mainHeader.bottom
            anchors.topMargin: 4
            anchors.bottom: parent.bottom

                    Loader {
                        anchors.fill: parent
                        active: root.page === "SUMMARY"
                        visible: active
                        sourceComponent: summaryPage
                    }

                    Component {
                        id: summaryPage
                        Item {
                            anchors.fill: parent

                        TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.1";
                            id: barsCard
                            anchors.left: parent.left
                            anchors.top: parent.top
                            width: Math.max(128, parent.width * 0.18)
                            height: parent.height * 0.42
                            leftLegend: "SYS"
                            rightLegend: root.metricText("cpu_busy", 1, "%")

                            Row {
                                id: sysBars
                                anchors.fill: parent
                                spacing: 6

                                Repeater {
                                    model: 4
                                    delegate: Item {
                                        required property int index
                                        readonly property string barKey: index === 0
                                            ? "cpu_busy"
                                            : (index === 1 ? "mhz" : (index === 2 ? "temp_c" : "gpu_busy"))
                                        readonly property real barCap: index === 0
                                            ? 100
                                            : (index === 1 ? Math.max(1, root.n("mhz_max"))
                                                : (index === 2 ? 105 : 100))
                                        readonly property color barColor: index === 0
                                            ? RuntimeTheme.GGTheme.positive
                                            : (index === 1 ? "#d58b8b"
                                                : (index === 2 ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.blue))
                                        width: Math.max(
                                            2,
                                            (sysBars.width - sysBars.spacing * 3) / 4
                                        )
                                        height: parent.height
                                        Rectangle {
                                            anchors.fill: parent
                                            color: RuntimeTheme.GGTheme.raised
                                            border.color: RuntimeTheme.GGTheme.hover
                                        }
                                        Rectangle { GGColorTarget { colorKey: root.historyColorKey(barKey); percentageCapable:true;fraction:typeof root.status[barKey]==="number"&&isFinite(root.status[barKey])?(index===3?root.liveGpu:root.n(barKey))/barCap:NaN; }
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            height: parent.height * Math.max(
                                                0.02,
                                                Math.min(1, (index === 3 ? root.liveGpu : root.n(barKey)) / barCap)
                                            )
                                            color: barColor
                                        }
                                        GGText { colorKey: "ui.TmogSurface.16";
                                            anchors.top: parent.top
                                            anchors.topMargin: 4
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            text: index === 0 ? "CPU" : (index === 1 ? "CLK" : (index === 2 ? "TMP" : "GPU"))
                                            color: barColor
                                            font.family: "monospace"
                                            font.pixelSize: 7
                                        }
                                        GGText { colorKey: "ui.TmogSurface.17";
                                            anchors.bottom: parent.bottom
                                            anchors.bottomMargin: 4
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            text: index === 0
                                                ? root.metricText("cpu_busy", 0, "%")
                                                : (index === 1
                                                    ? root.metricText("mhz", 0, "")
                                                    : (index === 2
                                                        ? root.metricText("temp_c", 0, "C")
                                                        : root.metricText("gpu_busy", 0, "%")))
                                            color: RuntimeTheme.GGTheme.text
                                            font.family: "monospace"
                                            font.pixelSize: 7
                                        }
                                    }
                                }
                            }
                        }

                        TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.2";
                            id: cpuCard
                            anchors.left: barsCard.right
                            anchors.leftMargin: 8
                            anchors.right: topCard.left
                            anchors.rightMargin: 8
                            anchors.top: parent.top
                            height: barsCard.height
                            leftLegend: "CPU OVERVIEW"
                            lamp: true
                            lampOn: root.cpuLampOn
                            lampColorKey: root.historyColorKey("cpu_hist")
                            lampOnColor: RuntimeTheme.GGTheme.positive
                            lampOffColor: "#142419"
                            lampPercentageCapable: true
                            lampFraction: root.activityReading("cpu_busy")!==null ? root.n("cpu_busy")/100 : NaN
                            rightLegend: root.metricText("cpu_busy", 1, "%")

                            Row {
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 6
                                Repeater {
                                    model: [
                                        { "label": "CPU", "key": "cpu_hist", "max": 100, "color": RuntimeTheme.GGTheme.positive, "fill": "#1c2a22" },
                                        { "label": "TEMP", "key": "temp_hist", "max": 105, "color": RuntimeTheme.GGTheme.accent, "fill": "#2a2418" },
                                        { "label": "GPU", "key": "gpu_hist", "max": 100, "color": RuntimeTheme.GGTheme.blue, "fill": "#182536" }
                                    ]
                                    delegate: Item {
                                        required property var modelData
                                        width: (parent.width - 12) / 3
                                        height: parent.height
                                        GGText { colorKey: "ui.TmogSurface.18";
                                            anchors.left: parent.left
                                            anchors.top: parent.top
                                            text: modelData.label
                                            color: modelData.color
                                            font.family: "monospace"
                                            font.pixelSize: 10
                                        }
                                        TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.3";
                                            seriesColorKey: root.historyColorKey(modelData.key)
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.top: parent.top
                                            anchors.bottom: parent.bottom
                                            anchors.topMargin: 14
                                            values: root.arr(modelData.key)
                                            yMax: modelData.max
                                            stroke: modelData.color
                                            fill: modelData.fill
                                        }
                                    }
                                }
                            }
                        }

                        TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.4";
                            id: topCard
                            anchors.right: parent.right
                            anchors.top: parent.top
                            width: Math.max(238, parent.width * 0.30)
                            height: barsCard.height
                            leftLegend: "TOP CPU PROCESSES"
                            rightLegend: String(Math.min(17, root.processes.length))

                            Column {
                                anchors.fill: parent
                                spacing: 2
                                GGText { colorKey: "ui.TmogSurface.19";
                                    width: parent.width
                                    text: "PID       NAME              CPU    GPU   MEMORY"
                                    color: "#8793a0"
                                    font.family: "monospace"
                                    font.pixelSize: 9
                                    elide: Text.ElideRight
                                }
                                Repeater {
                                    model: root.sortedProcesses(17)
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.5";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.pid).padStart(7, " ")
                                            + "  " + String(modelData.comm || "")
                                                .padEnd(16, " ").slice(0, 16)
                                            + "  " + String(modelData.cpu_pct).padStart(5, " ") + "%"
                                            + "  " + "—".padStart(4, " ")
                                            + "  " + root.kib(modelData.rss_kb).padStart(7, " ")
                                        selected: Number(modelData.pid) === root.selectedPid
                                        onChosen: root.selectedPid = Number(modelData.pid)
                                        onMenuRequested: {
                                            root.selectedPid = Number(modelData.pid)
                                            root.armMenu("proc", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                        }

                        TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.6";
                            id: memCard
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: barsCard.bottom
                            anchors.topMargin: 10
                            height: parent.height * 0.25
                            leftLegend: "MEMORY UTILIZATION"
                            rightLegend: root.kib(root.n("mem_used_kb"))
                                + " / " + root.kib(root.n("mem_total_kb"))

                            Column {
                                anchors.fill: parent
                                spacing: 6
                                TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.7";
                                    seriesColorKey: root.historyColorKey("mem_hist")
                                    width: parent.width
                                    ratio: root.n("mem_total_kb")
                                        ? root.n("mem_used_kb") / root.n("mem_total_kb")
                                        : 0
                                    onColor: RuntimeTheme.GGTheme.purple
                                    segments: 32
                                }
                                TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.8";
                                    seriesColorKey: root.historyColorKey("mem_hist")
                                    width: parent.width
                                    height: parent.height - 22
                                    values: root.arr("mem_hist")
                                    yMax: 100
                                    stroke: RuntimeTheme.GGTheme.purple
                                    fill: "#241c28"
                                }
                            }
                        }

                        Row {
                            id: bottomRow
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: memCard.bottom
                            anchors.topMargin: 10
                            anchors.bottom: parent.bottom
                            spacing: 8

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.9";
                                id: pressureCard
                                width: (parent.width - 24) / 4
                                height: parent.height
                                leftLegend: "SYSTEM PRESSURE"
                                rightLegend: root.pressureLoad().toFixed(1) + "%"
                                Column {
                                    anchors.fill: parent
                                    spacing: 7
                                    GGText { colorKey: "ui.TmogSurface.20";
                                        width: parent.width
                                        text: "LOW · Load demand " + root.pressureLoad().toFixed(1)
                                            + "% · Memory stalls " + root.memoryPressure()
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                        wrapMode: Text.WordWrap
                                    }
                                    TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.10";
                                        width: parent.width
                                        height: 12
                                        ratio: root.pressureLoad() / 100
                                        onColor: root.ledgerGreen
                                        segments: 22
                                    }
                                    GGText { colorKey: "ui.TmogSurface.21";
                                        width: parent.width
                                        text: "LOAD " + String(root.n("load1")) + "  "
                                            + String(root.n("load5")) + "  "
                                            + String(root.n("load15"))
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    GGText { colorKey: "ui.TmogSurface.22";
                                        width: parent.width
                                        text: "TASKS " + String(root.n("tasks_running"))
                                            + " / " + String(root.n("process_count"))
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                }
                            }
                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.11";
                                width: (parent.width - 24) / 4
                                height: parent.height
                                leftLegend: "NETWORK"
                                lamp: true
                                lampOn: root.networkLampOn
                                lampColorKey: root.historyColorKey("net_hist")
                                lampOnColor: RuntimeTheme.GGTheme.cyan
                                lampOffColor: "#122427"
                                rightLegend: String(root.status.net_iface || "—")
                                Column {
                                    anchors.fill: parent
                                    spacing: 5
                                    TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.12";
                                        seriesColorKey: root.historyColorKey("net_hist")
                                        width: parent.width
                                        height: Math.max(34, parent.height - 34)
                                        values: root.arr("net_hist")
                                        yMax: root.liveNetYMax
                                        stroke: RuntimeTheme.GGTheme.dim
                                        fill: "#1c2024"
                                    }
                                    GGText { colorKey: "ui.TmogSurface.23";
                                        width: parent.width
                                        text: "R " + root.bps(root.n("net_rx_bps"))
                                            + " · S " + root.bps(root.n("net_tx_bps"))
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                }
                            }
                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.13";
                                width: (parent.width - 24) / 4
                                height: parent.height
                                leftLegend: "DISK"
                                lamp: true
                                lampOn: root.diskLampOn
                                lampColorKey: root.historyColorKey("disk_hist")
                                lampOnColor: RuntimeTheme.GGColorContext.colorFor("ui.fill.TmogCard.1",RuntimeTheme.GGTheme.negative)
                                rightLegend: root.bps(root.n("disk_read_bps")
                                    + root.n("disk_write_bps"))
                                Column {
                                    anchors.fill: parent
                                    spacing: 5
                                    TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.14";
                                        seriesColorKey: root.historyColorKey("disk_hist")
                                        width: parent.width
                                        height: Math.max(34, parent.height - 34)
                                        values: root.arr("disk_hist")
                                        yMax: root.liveDiskYMax
                                        stroke: RuntimeTheme.GGColorContext.colorFor("ui.fill.TmogCard.1",root.ledgerGreen)
                                        fill: "#1c2a22"
                                    }
                                    GGText { colorKey: "ui.TmogSurface.24";
                                        width: parent.width
                                        text: "R " + root.bps(root.n("disk_read_bps"))
                                            + " · W " + root.bps(root.n("disk_write_bps"))
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                }
                            }
                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.15";
                                width: (parent.width - 24) / 4
                                height: parent.height
                                leftLegend: "GPUs"
                                lamp: true
                                lampOn: root.gpuLampOn
                                lampColorKey: root.historyColorKey("gpu_hist")
                                lampOnColor: RuntimeTheme.GGTheme.blue
                                lampOffColor: "#15202b"
                                lampPercentageCapable: true
                                lampFraction: root.activityReading("gpu_busy")!==null ? root.n("gpu_busy")/100 : NaN
                                rightLegend: root.metricText("gpu_busy", 0, "%")
                                Column {
                                    anchors.fill: parent
                                    spacing: 7
                                    GGText { colorKey: "ui.TmogSurface.25";
                                        width: parent.width
                                        text: root.gpuLabel()
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                        elide: Text.ElideRight
                                    }
                                    TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.16";
                                        seriesColorKey: root.historyColorKey("gpu_hist")
                                        width: parent.width
                                        ratio: root.n("gpu_busy") / 100
                                        onColor: RuntimeTheme.GGTheme.blue
                                        segments: 22
                                    }
                                    GGText { colorKey: "ui.TmogSurface.26";
                                        width: parent.width
                                        text: root.gpuPayload().gpu_sample ? root.gpuMemoryText() : "SYS TEMP " + root.metricText("temp_c", 0, " C")
                                            + " · PKG " + root.metricText("energy_w", 1, " W")
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                        wrapMode: Text.WordWrap
                                    }
                                    GgButton { objectName: "tmogGpuMemory"; text: "GPU-minne per PID"; visible: !!root.gpuPayload().gpu_sample; onClicked: gpuMemoryPopup.open() }
                                    TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.17";
                                        seriesColorKey: root.historyColorKey("gpu_hist")
                                        width: parent.width
                                        height: Math.max(20, parent.height - (root.gpuPayload().gpu_sample ? 112 : 74))
                                        values: root.arr("gpu_hist")
                                        yMax: 100
                                        stroke: RuntimeTheme.GGTheme.blue
                                        fill: "#182536"
                                    }
                                }
                            }
                        }
                    }
                    }

                    Loader {
                        anchors.fill: parent
                        active: root.page === "PERFORMANCE"
                        visible: active
                        sourceComponent: performancePage
                    }

                    Component {
                        id: performancePage
                        Item {
                            anchors.fill: parent

                        Column {
                            id: perfNav
                            width: 148
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            spacing: 6

                            Repeater {
                                model: [
                                    { "k": "CPU", "c": RuntimeTheme.GGTheme.positive, "h": "cpu_hist" },
                                    { "k": "GPU", "c": RuntimeTheme.GGTheme.blue, "h": "gpu_hist" },
                                    { "k": "MEMORY", "c": RuntimeTheme.GGTheme.purple, "h": "mem_hist" },
                                    { "k": "ENERGY", "c": RuntimeTheme.GGTheme.accent, "h": "energy_hist" },
                                    { "k": "THERMALS", "c": RuntimeTheme.GGTheme.accent, "h": "temp_hist" },
                                    { "k": "DISK", "c": RuntimeTheme.GGTheme.positive, "h": "disk_hist" },
                                    { "k": "NETWORK", "c": RuntimeTheme.GGTheme.dim, "h": "net_hist" }
                                ]
                                delegate: TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.18";
                                    required property var modelData
                                    width: perfNav.width
                                    height: 52
                                    leftLegend: modelData.k
                                    borderColor: root.perfKey === modelData.k
                                        ? RuntimeTheme.GGTheme.dim
                                        : RuntimeTheme.GGTheme.selected
                                    TmogSpark { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.19";
                                        seriesColorKey: root.historyColorKey(modelData.h)
                                        anchors.fill: parent
                                        values: root.arr(modelData.h)
                                        stroke: modelData.c
                                        fill: RuntimeTheme.GGTheme.panel
                                        yMax: modelData.k === "CPU" || modelData.k === "MEMORY" || modelData.k === "GPU"
                                            ? 100
                                            : (modelData.k === "THERMALS"
                                                ? 105
                                                : (modelData.k === "ENERGY"
                                                    ? root.liveEnergyYMax
                                                    : (modelData.k === "DISK"
                                                        ? root.liveDiskYMax
                                                        : (modelData.k === "NETWORK"
                                                            ? root.liveNetYMax
                                                            : 0))))
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.perfKey = modelData.k
                                    }
                                }
                            }
                        }

                        TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.20";
                            anchors.left: perfNav.right
                            anchors.leftMargin: 10
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            leftLegend: root.perfKey
                            rightLegend: root.perfKey === "CPU"
                                ? root.metricText("cpu_busy", 1, "%")
                                : (root.perfKey === "GPU"
                                    ? root.metricText("gpu_busy", 1, "%")
                                    : (root.perfKey === "MEMORY"
                                    ? root.kib(root.n("mem_used_kb"))
                                    : (root.perfKey === "THERMALS"
                                        ? root.metricText("temp_c", 0, " C")
                                        : (root.perfKey === "DISK"
                                            ? root.bps(root.n("disk_read_bps"))
                                            : (root.perfKey === "NETWORK"
                                                ? root.bps(root.n("net_rx_bps") + root.n("net_tx_bps"))
                                                : (Readings.value(root.readingSource("energy_w"), "energy_w") !== null
                                                    ? root.metricText("energy_w", 1, " W")
                                                    : root.energySource()))))))

                            Column {
                                anchors.fill: parent
                                spacing: 8

                                TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.21";
                                    seriesColorKey: root.historyColorKey(root.perfKey)
                                    width: parent.width
                                    height: 16
                                    ratio: root.perfKey === "CPU"
                                        ? root.n("cpu_busy") / 100
                                        : (root.perfKey === "GPU"
                                            ? root.n("gpu_busy") / 100
                                            : (root.perfKey === "MEMORY"
                                            ? (root.n("mem_total_kb")
                                                ? root.n("mem_used_kb") / root.n("mem_total_kb")
                                                : 0)
                                            : (root.perfKey === "THERMALS"
                                                ? Math.min(1, root.n("temp_c") / 105)
                                                : (root.perfKey === "ENERGY"
                                                    ? (root.energy.battery_pct
                                                        ? Number(root.energy.battery_pct) / 100
                                                        : Math.min(1, root.n("energy_w") / Math.max(40, root.liveEnergyYMax)))
                                                    : 0.05))))
                                    onColor: root.perfKey === "GPU"
                                        ? RuntimeTheme.GGTheme.blue
                                        : (root.perfKey === "MEMORY"
                                            ? RuntimeTheme.GGTheme.purple
                                            : (root.perfKey === "THERMALS" || root.perfKey === "ENERGY"
                                                ? RuntimeTheme.GGTheme.accent
                                                : RuntimeTheme.GGTheme.positive))
                                    segments: 36
                                }

                                TmogHistoryGraph { property string uiColorScope: "ui.widget.TmogSurface.TmogHistoryGraph.22";
                                    seriesColorKey: root.historyColorKey(root.perfKey)
                                    id: perfHistoryGraph
                                    objectName:"tmogPerformanceHistory"
                                    observations:root.observationRows(root.graphMetric())
                                    onObservationSelected:function(value){root.inspectObservation(value)}
                                    width: parent.width
                                    height: root.perfKey === "CPU"
                                        ? Math.max(96, parent.height * 0.30)
                                        : Math.max(120, parent.height * 0.55)
                                    selectable: true
                                    rangeActive: root.rangeActive
                                    values: root.perfKey === "GPU"
                                        ? root.arr("gpu_hist")
                                        : (root.perfKey === "MEMORY"
                                            ? root.arr("mem_hist")
                                            : (root.perfKey === "THERMALS"
                                            ? root.arr("temp_hist")
                                            : (root.perfKey === "ENERGY"
                                                ? root.arr("energy_hist")
                                            : (root.perfKey === "DISK"
                                                ? root.arr("disk_hist")
                                                : (root.perfKey === "NETWORK"
                                                    ? root.arr("net_hist")
                                                    : root.arr("cpu_hist"))))))
                                    yMax: root.perfKey === "CPU" || root.perfKey === "MEMORY" || root.perfKey === "GPU"
                                        ? 100
                                        : (root.perfKey === "THERMALS"
                                            ? 105
                                            : (root.perfKey === "ENERGY"
                                                ? root.liveEnergyYMax
                                            : (root.perfKey === "DISK"
                                                ? root.liveDiskYMax
                                                : (root.perfKey === "NETWORK"
                                                    ? root.liveNetYMax
                                                    : 0))))
                                    stroke: root.perfKey === "GPU"
                                        ? RuntimeTheme.GGTheme.blue
                                        : (root.perfKey === "MEMORY"
                                            ? RuntimeTheme.GGTheme.purple
                                            : (root.perfKey === "THERMALS" || root.perfKey === "ENERGY"
                                                ? RuntimeTheme.GGTheme.accent
                                                : RuntimeTheme.GGTheme.positive))
                                    fill: root.perfKey === "GPU"
                                        ? "#182536"
                                        : (root.perfKey === "MEMORY"
                                            ? "#241c28"
                                            : (root.perfKey === "THERMALS" || root.perfKey === "ENERGY"
                                                ? "#2a2418"
                                                : "#1c2a22"))
                                    rangeStart: root.rangeStart
                                    rangeEnd: root.rangeEnd
                                    onRangeSelected: function(start, end) {
                                        root.rangeStart = start
                                        root.rangeEnd = end
                                        root.rangeActive = true
                                    }
                                }

                                Row {
                                    width: parent.width
                                    spacing: 10
                                    GGText { colorKey: "ui.TmogSurface.27";
                                        text: root.rangeLabel()
                                        color: root.rangeActive ? root.ledgerGold : root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    GGText { colorKey: "ui.TmogSurface.28";
                                        text: "DRAG OVER GRAPH TO INSPECT"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    GGText { colorKey: "ui.TmogSurface.29";
                                        visible: root.rangeActive
                                        text: "· process sample at selected interval"
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    GGText { colorKey: "ui.TmogSurface.30";
                                        visible: root.rangeActive
                                        text: "CLEAR"
                                        color: root.ledgerGold
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                        MouseArea {
                                            anchors.fill: parent
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: root.clearRange()
                                        }
                                    }
                                }

                                Flow {
                                    width: parent.width
                                    spacing: 6
                                    visible: root.perfKey === "CPU"
                                    Repeater {
                                        model: root.arr("cores")
                                        delegate: TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.23";
                                            required property var modelData
                                            required property int index
                                            width: 92
                                            height: 56
                                            compactLegend: true
                                            leftLegend: "CPU " + modelData.id
                                            rightLegend: root.coreText(Number(modelData.id))
                                            TmogHistoryGraph { property string uiColorScope: "ui.widget.TmogSurface.TmogSpark.24";
                                                objectName:"tmogCoreHistory_"+modelData.id
                                                observations:root.observationRows("core_"+modelData.id)
                                                selectable:true
                                                onObservationSelected:function(value){root.inspectObservation(value)}
                                                seriesColorKey: "ui.chart.tmog.core."+modelData.id
                                                anchors.fill: parent
                                                values: root.coreHistory(modelData.id, index)
                                                yMax: 100
                                                stroke: RuntimeTheme.GGTheme.positive
                                                fill: "#1c2a22"
                                            }
                                        }
                                    }
                                }

                                GGText { colorKey: "ui.TmogSurface.31";
                                    width: parent.width
                                    wrapMode: Text.WordWrap
                                    color: RuntimeTheme.GGTheme.text
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                    text: root.perfKey === "CPU"
                                        ? (root.status.cpu_model || "")
                                            + "\n" + String(root.status.core_count || root.arr("cores").length) + " logical   "
                                            + root.metricText("mhz", 0, "") + " MHz   up "
                                            + root.clock(root.n("uptime_s"))
                                            + "   processes " + String(root.n("process_count"))
                                        : (root.perfKey === "GPU"
                                            ? "gpu " + root.metricText("gpu_busy", 1, "%")
                                            : (root.perfKey === "MEMORY"
                                            ? "capacity " + root.kib(root.n("mem_total_kb"))
                                                + "   used " + root.kib(root.n("mem_used_kb"))
                                                + "   avail " + root.kib(root.n("mem_avail_kb"))
                                                + "   cached " + root.metricKib("mem_cached_kb")
                                                + "\nswap " + root.kib(root.n("swap_used_kb"))
                                                + "   buffers " + root.metricKib("mem_buffers_kb")
                                                + "   shared " + root.metricKib("mem_shared_kb")
                                                + "   slab " + root.metricKib("mem_slab_kb")
                                            : (root.perfKey === "THERMALS"
                                                ? "whole machine  " + root.metricText("temp_c", 1, " C")
                                                : (root.perfKey === "DISK"
                                                    ? "read " + root.bps(root.n("disk_read_bps"))
                                                        + "   write " + root.bps(root.n("disk_write_bps"))
                                                    : (root.perfKey === "NETWORK"
                                                        ? String(root.status.net_iface || "—")
                                                            + "   ↓ " + root.bps(root.n("net_rx_bps"))
                                                            + "   ↑ " + root.bps(root.n("net_tx_bps"))
                                                        : root.energySource()
                                                            + (Readings.value(root.readingSource("energy_w"), "energy_w") !== null
                                                                ? "   " + root.metricText("energy_w", 1, " W package")
                                                                : "   power --"))))))
                                }
                            }
                        }
                    }
                    }

                    Loader {
                        anchors.fill: parent
                        active: root.page !== "SUMMARY" && root.page !== "PERFORMANCE"
                        visible: active
                        sourceComponent: listPage
                    }

                    Component {
                        id: listPage
                        Item {
                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.25";
                                anchors.fill: parent
                                visible: root.page === "PROCESSES"
                                leftLegend: "PROCESSES"
                                rightLegend: String(root.n("process_count"))
                                    + (
                                        root.n("tombstones") > 0
                                            ? (" · " + String(root.n("tombstones")) + " GONE")
                                            : ""
                                    )
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: procCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: procCol
                                width: parent.width
                                spacing: 2
                                Row {
                                    width: parent.width
                                    height: 22
                                    GGText { colorKey: "ui.TmogSurface.32";
                                        width: Math.max(150, parent.width * 0.32)
                                        text: "NAME" + (root.processSortKey === "name" ? " ↕" : "")
                                        color: root.processSortKey === "name" ? root.ledgerGold : root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                        MouseArea {
                                            anchors.fill: parent
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: root.toggleProcessSort("name")
                                        }
                                    }
                                    GGText { colorKey: "ui.TmogSurface.33";
                                        width: 76
                                        text: "PID"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                    GGText { colorKey: "ui.TmogSurface.34";
                                        width: 96
                                        text: "STATUS"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                    GGText { colorKey: "ui.TmogSurface.35";
                                        width: 110
                                        text: "USER"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                    GGText { colorKey: "ui.TmogSurface.36";
                                        width: 72
                                        text: "CPU" + (root.processSortKey === "cpu_pct" ? " ↕" : "")
                                        color: root.processSortKey === "cpu_pct" ? root.ledgerGold : root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                        MouseArea {
                                            anchors.fill: parent
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: root.toggleProcessSort("cpu_pct")
                                        }
                                    }
                                    GGText { colorKey: "ui.TmogSurface.37";
                                        text: "RSS     THR"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                }
                                Repeater {
                                    model: root.sortedProcesses()
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.26";
                                        required property var modelData
                                        width: parent.width
                                        selected: Number(modelData.pid) === root.selectedPid
                                        textColor: modelData.tombstone ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.text
                                        text: String(modelData.comm || "").padEnd(14, " ").slice(0, 14)
                                            + " " + String(modelData.pid).padStart(6, " ")
                                            + "  " + String(modelData.status || "").padEnd(11, " ").slice(0, 11)
                                            + " " + String(modelData.user || "").padEnd(10, " ").slice(0, 10)
                                            + " " + String(modelData.cpu_pct).padStart(5, " ") + "%"
                                            + " " + root.kib(modelData.rss_kb).padStart(7, " ")
                                            + " " + String(modelData.threads).padStart(4, " ")
                                        onChosen: root.selectedPid = Number(modelData.pid)
                                        onMenuRequested: {
                                            root.selectedPid = Number(modelData.pid)
                                            root.armMenu("proc", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                                GGText { colorKey: "ui.TmogSurface.38";
                                    width: parent.width
                                    visible: root.selected !== null
                                    text: root.selected
                                        ? "#" + root.selected.pid + "  "
                                            + (root.selected.cmdline || "")
                                        : ""
                                    color: RuntimeTheme.GGTheme.accent
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                    wrapMode: Text.WrapAnywhere
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.27";
                                anchors.fill: parent
                                visible: root.page === "SYSTEM"
                                leftLegend: "SYSTEM"
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: sysCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: sysCol
                                width: parent.width
                            GGText { colorKey: "ui.TmogSurface.39";
                                objectName: "tmogRuntimeSystemText"
                                width: parent.width
                                textFormat: Text.PlainText
                                text: "HOST     " + (root.status.hostname || "—")
                                    + "\nOS       " + (root.status.os || "—")
                                    + "\nKERNEL   " + (root.status.kernel || "—")
                                    + "\nCPU      " + (root.status.cpu_model || "—")
                                    + "\nCORES    " + String(root.status.core_count || 0)
                                    + "   " + root.metricText("mhz", 0, "") + " MHz"
                                    + "\nMEM      " + root.kib(root.n("mem_used_kb"))
                                    + " / " + root.kib(root.n("mem_total_kb"))
                                    + "\nLOAD     " + String(root.n("load1"))
                                    + "  " + String(root.n("load5"))
                                    + "  " + String(root.n("load15"))
                                    + "\nTASKS    " + String(root.n("tasks_running"))
                                    + " running / " + String(root.n("process_count"))
                                    + "\nNET      " + String(root.status.net_iface || "—")
                                    + "\nUP       " + root.clock(root.n("uptime_s"))
                                    + "\n\n" + ((root.status.runtime_environment || {}).summary_lines || ["Körmiljö: ej läst."]).join("\n")
                                    + "\n" + ((root.status.runtime_environment || {}).sources || []).map(function(s){return "Källäge "+s.name+": "+s.state+" · ålder "+(typeof s.observed_at==="number" ? Math.max(0,Math.floor(Date.now()/1000-s.observed_at))+" s" : "okänd/ej läst")}).join("\n")
                                color: RuntimeTheme.GGTheme.text
                                font.family: "monospace"
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.28";
                                anchors.fill: parent
                                visible: root.page === "FLIGHT"
                                leftLegend: "FLIGHT RECORDER"
                                rightLegend: root.rangeLabel()
                                Column {
                                    anchors.fill: parent
                                    spacing: 8
                                    GGText { colorKey: "ui.TmogSurface.40";
                                        width: parent.width
                                        text: "Select a CPU or memory history range to inspect the live sample."
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                        wrapMode: Text.WordWrap
                                    }
                                    TmogHistoryGraph { property string uiColorScope: "ui.widget.TmogSurface.TmogHistoryGraph.29";
                                        seriesColorKey: root.historyColorKey("cpu_hist")
                                        overlayColorKey: root.historyColorKey("mem_hist")
                                        objectName:"tmogFlightHistory"
                                        observations:root.observationRows("cpu_busy")
                                        overlayObservations:root.observationRows("mem_pct")
                                        onObservationSelected:function(value){root.inspectObservation(value)}
                                        width: parent.width
                                        height: Math.max(120, parent.height * 0.34)
                                        selectable: true
                                        rangeActive: root.rangeActive
                                        values: root.arr("cpu_hist")
                                        overlayValues: root.arr("mem_hist")
                                        stroke: root.ledgerGreen
                                        overlayStroke: RuntimeTheme.GGTheme.purple
                                        fill: "#1c2a22"
                                        yMax: 100
                                        rangeStart: root.rangeStart
                                        rangeEnd: root.rangeEnd
                                        onRangeSelected: function(start, end) {
                                            root.rangeStart = start
                                            root.rangeEnd = end
                                            root.rangeActive = true
                                        }
                                    }
                                    Row {
                                        spacing: 16
                                        GGText { colorKey: "ui.TmogSurface.41";
                                            text: "CPU " + root.metricText("cpu_busy", 1, "%")
                                            color: root.ledgerGreen
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                        }
                                        GGText { colorKey: "ui.TmogSurface.42";
                                            text: "MEM " + root.kib(root.n("mem_used_kb"))
                                            color: RuntimeTheme.GGTheme.purple
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                        }
                                        GGText { colorKey: "ui.TmogSurface.43";
                                            text: "RANGE " + root.rangeLabel()
                                            color: root.ledgerGold
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                        }
                                        GGText { colorKey: "ui.TmogSurface.44";
                                            visible: root.rangeActive
                                            text: "CLEAR"
                                            color: root.ledgerGold
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                            MouseArea {
                                                anchors.fill: parent
                                                cursorShape: Qt.PointingHandCursor
                                                onClicked: root.clearRange()
                                            }
                                        }
                                    }
                                    GGText { colorKey: "ui.TmogSurface.45";
                                        width: parent.width
                                        text: "PROCESSES ACTIVE IN SELECTED RANGE"
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 10
                                    }
                                    Repeater {
                                        model: root.flightRows()
                                        delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.30";
                                            required property var modelData
                                            width: parent.width
                                            text: String(modelData.pid).padStart(7, " ")
                                                + "  " + String(modelData.comm || "")
                                                    .padEnd(24, " ").slice(0, 24)
                                                + "  CPU " + String(modelData.cpu_pct) + "%"
                                                + "  RSS " + root.kib(modelData.rss_kb)
                                            onChosen: root.selectedPid = Number(modelData.pid)
                                            onMenuRequested: {
                                                root.selectedPid = Number(modelData.pid)
                                                root.armMenu("proc", modelData)
                                                tmogMenu.popup()
                                            }
                                        }
                                    }
                                }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.31";
                                anchors.fill: parent
                                visible: root.page === "DRIVERS"
                                leftLegend: "DRIVERS"
                                rightLegend: String(root.arr("drivers").length)
                                Flickable {
                                    anchors.fill: parent
                                    clip: true
                                    boundsBehavior: Flickable.StopAtBounds
                                    contentWidth: width
                                    contentHeight: driverCol.height
                                    flickableDirection: Flickable.VerticalFlick
                                    Column {
                                        id: driverCol
                                        width: parent.width
                                        spacing: 2
                                        GGText { colorKey: "ui.TmogSurface.46";
                                            width: parent.width
                                            text: "DRIVER MODULE                         SIZE       USERS"
                                            color: root.muted
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                        }
                                        Repeater {
                                            model: root.arr("drivers")
                                            delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.32";
                                                required property var modelData
                                                width: parent.width
                                                text: String(modelData.name || "")
                                                    .padEnd(36, " ").slice(0, 36)
                                                    + "  " + String(modelData.size || "0")
                                                        .padStart(10, " ")
                                                    + "  " + String(modelData.users || "0")
                                                onMenuRequested: {
                                                    root.armMenu("driver", modelData)
                                                    tmogMenu.popup()
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.33";
                                anchors.fill: parent
                                visible: root.page === "USERS"
                                leftLegend: "USERS"
                                rightLegend: String(root.arr("users").length)
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: userCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: userCol
                                width: parent.width
                                spacing: 2
                                GGText { colorKey: "ui.TmogSurface.47";
                                    text: "USER            PROCS"
                                    color: RuntimeTheme.GGTheme.muted
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                }
                                Repeater {
                                    model: root.arr("users")
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.34";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.name || "").padEnd(16, " ")
                                            + "  " + String(modelData.procs)
                                        onMenuRequested: {
                                            root.armMenu("user", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.35";
                                anchors.fill: parent
                                visible: root.page === "CONNECTIONS"
                                leftLegend: "CONNECTIONS"
                                rightLegend: String(root.arr("connections").length)
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: connCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: connCol
                                width: parent.width
                                spacing: 2
                                Repeater {
                                    model: root.arr("connections")
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.36";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.state || "").padEnd(11, " ").slice(0, 11)
                                            + "  " + String(modelData.comm || "—").padEnd(12, " ").slice(0, 12)
                                            + "  " + String(modelData.local)
                                            + "  →  " + String(modelData.remote)
                                        onMenuRequested: {
                                            root.armMenu("conn", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.37";
                                anchors.fill: parent
                                visible: root.page === "DISK"
                                leftLegend: "DISK"
                                lamp: true
                                lampOn: root.diskLampOn
                                lampColorKey: root.historyColorKey("disk_hist")
                                lampOnColor: RuntimeTheme.GGColorContext.colorFor("ui.fill.TmogCard.1",RuntimeTheme.GGTheme.negative)
                                rightLegend: root.bps(root.n("disk_read_bps") + root.n("disk_write_bps"))
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: diskCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: diskCol
                                width: parent.width
                                spacing: 8
                                Rectangle {
                                    width: parent.width
                                    height: 8
                                    color: RuntimeTheme.GGTheme.raised
                                    radius: 2
                                    Rectangle { GGColorTarget { colorKey: root.historyColorKey("disk_hist"); colorActive:root.n("disk_led")>0.04;fallbackColor:RuntimeTheme.GGTheme.negative }
                                        width: Math.max(4, parent.width * Math.min(1, root.n("disk_led")))
                                        height: parent.height
                                        color: root.n("disk_led") > 0.04 ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.selected
                                        radius: 2
                                    }
                                }
                                Repeater {
                                    model:diskObservationModel
                                    delegate:GgButton {
                                        required property string diskId
                                        required property string labelText
                                        required property string statusText
                                        required property string readText
                                        required property string writeText
                                        required property string rawJson
                                        objectName:"tmogDisk_"+diskId
                                        width:parent.width
                                        text:labelText+" · "+statusText+" · R "+readText+" · W "+writeText
                                        onClicked:root.inspectObservation({disk:JSON.parse(rawJson),observation:root.readingPulse.disk_observation || root.status.disk_observation || {},process_attribution:"UNAVAILABLE",raid_mapping:"UNKNOWN"})
                                    }
                                }
                                Repeater {
                                    model: root.arr("mounts")
                                    delegate: Item {
                                        required property var modelData
                                        width: parent.width
                                        height: 40
                                        GGText { colorKey: "ui.TmogSurface.48";
                                            text: String(modelData.path || "")
                                                + "   " + root.kib(Number(modelData.used || 0) / 1024)
                                                + " / " + root.kib(Number(modelData.total || 0) / 1024)
                                                + "   " + String(modelData.fstype || "")
                                            color: RuntimeTheme.GGTheme.text
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                            elide: Text.ElideRight
                                            width: parent.width
                                        }
                                        TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.38";
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            height: 14
                                            ratio: Number(modelData.total)
                                                ? Number(modelData.used) / Number(modelData.total)
                                                : 0
                                            onColor: RuntimeTheme.GGTheme.positive
                                        }
                                        MouseArea {
                                            anchors.fill: parent
                                            acceptedButtons: Qt.RightButton
                                            onClicked: {
                                                root.armMenu("mount", modelData)
                                                tmogMenu.popup()
                                            }
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.39";
                                anchors.fill: parent
                                visible: root.page === "FREQ"
                                leftLegend: "FREQ"
                                rightLegend: String(root.arr("cores").length)
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: freqCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: freqCol
                                width: parent.width
                                spacing: 8
                                Repeater {
                                    model: root.arr("cores")
                                    delegate: Item {
                                        required property var modelData
                                        width: parent.width
                                        height: 28
                                        GGText { colorKey: "ui.TmogSurface.49";
                                            text: "CPU " + modelData.id
                                                + "   " + (Readings.metadataAvailable(root.readingSource("mhz"), "mhz")
                                                    ? Readings.text({mhz:modelData.mhz}, "mhz", 0, " MHz") : "--") + "   "
                                                + root.coreText(Number(modelData.id))
                                            color: RuntimeTheme.GGTheme.text
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                        }
                                        TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.40";
                                            seriesColorKey: "ui.chart.tmog.core."+modelData.id
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            height: 12
                                            ratio: Math.min(1, Number(modelData.pct || 0) / 100)
                                            onColor: RuntimeTheme.GGTheme.positive
                                            segments: 24
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.41";
                                anchors.fill: parent
                                visible: root.page === "STARTUP"
                                leftLegend: "STARTUP"
                                rightLegend: String(root.arr("startup").length)
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: startCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: startCol
                                width: parent.width
                                spacing: 2
                                GGText { colorKey: "ui.TmogSurface.50";
                                    visible: root.arr("startup").length === 0
                                    text: "no autostart entries"
                                    color: RuntimeTheme.GGTheme.muted
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                }
                                Repeater {
                                    model: root.arr("startup")
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.42";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.name || modelData.id || "")
                                            + (modelData.hidden ? "  hidden" : "")
                                        onMenuRequested: {
                                            root.armMenu("app", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.43";
                                anchors.fill: parent
                                visible: root.page === "APPS"
                                leftLegend: "APPS"
                                rightLegend: String(root.arr("apps").length)
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: appCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: appCol
                                width: parent.width
                                spacing: 2
                                GGText { colorKey: "ui.TmogSurface.51";
                                    visible: root.arr("apps").length === 0
                                    text: "no desktop applications found"
                                    color: RuntimeTheme.GGTheme.muted
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                }
                                Repeater {
                                    model: root.arr("apps")
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.44";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.name || modelData.id || "")
                                        onMenuRequested: {
                                            root.armMenu("app", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                            }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.45";
                                anchors.fill: parent
                                visible: root.page === "BENCHMARKS"
                                leftLegend: "BENCHMARKS"
                                rightLegend: "BETA 3"
                                Column {
                                    anchors.fill: parent
                                    spacing: 10
                                    GGText { colorKey: "ui.TmogSurface.52";
                                        width: parent.width
                                        text: "LIVE HARDWARE BASELINE"
                                        color: root.ledgerGold
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                        font.bold: true
                                    }
                                    GGText { colorKey: "ui.TmogSurface.53";
                                        width: parent.width
                                        text: (root.status.cpu_model || "CPU") + "\n"
                                            + String(root.status.core_count || 0) + " logical cores · "
                                            + root.metricText("mhz", 0, "") + " MHz\n"
                                            + "memory " + root.kib(root.n("mem_used_kb"))
                                            + " / " + root.kib(root.n("mem_total_kb"))
                                        color: root.text
                                        font.family: "monospace"
                                        font.pixelSize: 12
                                        wrapMode: Text.WordWrap
                                    }
                                    TmogMeter { property string uiColorScope: "ui.widget.TmogSurface.TmogMeter.46";
                                        seriesColorKey: root.historyColorKey("cpu_hist")
                                        width: parent.width
                                        height: 14
                                        ratio: root.n("cpu_busy") / 100
                                        onColor: root.ledgerGreen
                                        segments: 30
                                    }
                                    GGText { colorKey: "ui.TmogSurface.54";
                                        width: parent.width
                                        text: "CPU " + root.metricText("cpu_busy", 1, "%") + "  ·  "
                                            + "TEMP " + root.metricText("temp_c", 1, " C") + "  ·  "
                                            + "GPU " + root.metricText("gpu_busy", 1, "%")
                                        color: root.muted
                                        font.family: "monospace"
                                        font.pixelSize: 11
                                    }
                                    Rectangle {
                                        width: Math.min(parent.width, 200)
                                        height: 28
                                        color: "#1a2820"
                                        border.color: "#486553"
                                        border.width: 1
                                        radius: 3
                                        GGText { colorKey: "ui.TmogSurface.55";
                                            anchors.centerIn: parent
                                            text: "OPEN FULL TMOG BENCHMARKS"
                                            color: root.ledgerGreen
                                            font.family: "monospace"
                                            font.pixelSize: 10
                                        }
                                        MouseArea {
                                            anchors.fill: parent
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: root.openFullTmog()
                                        }
                                    }
                                }
                            }

                            TmogCard { property string uiColorScope: "ui.widget.TmogSurface.TmogCard.47";
                                anchors.fill: parent
                                visible: root.page === "SERVICES"
                                leftLegend: "SERVICES"
                                rightLegend: String(root.arr("services").length) + " running"
                            Flickable {
                                anchors.fill: parent
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentWidth: width
                                contentHeight: svcCol.height
                                flickableDirection: Flickable.VerticalFlick
                            Column {
                                id: svcCol
                                width: parent.width
                                spacing: 2
                                GGText { colorKey: "ui.TmogSurface.56";
                                    visible: root.arr("services").length === 0
                                    text: "no running units in cgroup"
                                    color: RuntimeTheme.GGTheme.muted
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                }
                                Repeater {
                                    model: root.arr("services")
                                    delegate: TmogRow { property string uiColorScope: "ui.widget.TmogSurface.TmogRow.48";
                                        required property var modelData
                                        width: parent.width
                                        text: String(modelData.scope || "").padEnd(7, " ")
                                            + "  " + String(modelData.state || "").padEnd(8, " ")
                                            + "  " + root.shortName(modelData.name || modelData.id || "")
                                        onMenuRequested: {
                                            root.armMenu("svc", modelData)
                                            tmogMenu.popup()
                                        }
                                    }
                                }
                            }
                            }
                        }
                    }
                }
            }
        }

    Menu {
        id:presentationMenu;objectName:"tmogPresentationMenu"
        popupType:Popup.Item;padding:4;implicitWidth:280;font.family:"monospace";font.pixelSize:12
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;border.width:1;radius:2}
        MenuItem {
            id:refreshAction;objectName:"tmogRefreshAction";text:"Uppdatera LIVE";enabled:!root.demoPresentation;onTriggered:root.refresh()
            implicitHeight:28;leftPadding:10;rightPadding:10
            contentItem:GGControlCaption {horizontalAlignment:Text.AlignLeft}
            background:Rectangle {color:refreshAction.highlighted?RuntimeTheme.GGTheme.raised:"transparent"}
        }
        MenuItem {
            id:demoAction;objectName:"tmogDemoAction";text:"Visa DEMO · förberedda data";checkable:true;checked:root.demoPresentation;onTriggered:root.presentDemo(true)
            implicitHeight:28;leftPadding:10;rightPadding:10
            contentItem:GGControlCaption {horizontalAlignment:Text.AlignLeft;withIndicator:true}
            background:Rectangle {color:demoAction.highlighted?RuntimeTheme.GGTheme.raised:"transparent"}
        }
        MenuItem {
            id:liveAction;objectName:"tmogLiveAction";text:"Visa LIVE";checkable:true;checked:!root.demoPresentation;onTriggered:root.presentDemo(false)
            implicitHeight:28;leftPadding:10;rightPadding:10
            contentItem:GGControlCaption {horizontalAlignment:Text.AlignLeft;withIndicator:true}
            background:Rectangle {color:liveAction.highlighted?RuntimeTheme.GGTheme.raised:"transparent"}
        }
    }
    Menu {
        id: tmogMenu
        padding: 4
        overlap: 0
        font.family: "monospace"
        font.pixelSize: 12
        background: Rectangle {
            color: RuntimeTheme.GGTheme.panel
            border.width: 1
            border.color: RuntimeTheme.GGTheme.edge
            radius: 2
            implicitWidth: 168
        }
        delegate: MenuItem {
            id: item
            visible: true
            implicitHeight: item.visible ? 24 : 0
            leftPadding: 10
            rightPadding: 10
            font.family: "monospace"
            font.pixelSize: 12
            contentItem: GGText { colorKey: "ui.TmogSurface.57";
                text: item.text
                font.family: "monospace"
                font.pixelSize: 12
                color: item.highlighted ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                color: item.highlighted ? RuntimeTheme.GGTheme.raised : "transparent"
                radius: 1
            }
        }
        MenuItem {
            text: "Copy PID"
            visible: root.menuKind === "proc"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.pid || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy name"
            visible: root.menuKind === "proc" || root.menuKind === "app"
                || root.menuKind === "svc" || root.menuKind === "user"
                || root.menuKind === "driver"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(root.rowLabel(root.menuRow))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy command"
            visible: root.menuKind === "proc"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.cmdline || root.menuRow.comm || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy local"
            visible: root.menuKind === "conn"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.local || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy remote"
            visible: root.menuKind === "conn"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.remote || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy path"
            visible: root.menuKind === "mount" || root.menuKind === "app"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.path || root.menuRow.src || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
        MenuItem {
            text: "Copy id"
            visible: root.menuKind === "svc" || root.menuKind === "app"
            height: visible ? implicitHeight : 0
            onTriggered: root.copyText(String(root.menuRow.id || ""))
        
        contentItem: GGControlCaption { horizontalAlignment:Text.AlignLeft }
}
    }

    Popup {
        id: gpuMemoryPopup; anchors.centerIn: parent; width: Math.min(650, root.width-24); height: Math.min(520, root.height-24)
        modal: true; dim: false; focus: true; closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle { color: RuntimeTheme.GGTheme.panel; border.color: RuntimeTheme.GGTheme.edge; radius: 5 }
        contentItem: ColumnLayout {
            RowLayout {
                Layout.fillWidth: true
                GGText { colorKey: "ui.TmogSurface.gpuMemoryTitle"; Layout.fillWidth: true; text: "Drivrutinsrapporterat GPU-minne"; color: RuntimeTheme.GGTheme.bright; font.pixelSize: 15 }
                GgButton { text: "Stäng"; onClicked: gpuMemoryPopup.close() }
            }
            GGText { colorKey: "ui.TmogSurface.gpuMemoryScope"; Layout.fillWidth: true; text: "Allokeringar från WDDM. Delat minne kan förekomma i flera PID-rader och får inte summeras till fysiskt GPU-minne. Modellvikter, KV-cache och total kapacitet är inte uppmätta."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
            GGText { colorKey: "ui.TmogSurface.gpuMemoryFreshness"; Layout.fillWidth: true; text: !root.gpuRows().length ? "GPU-minne okänt · inget aktuellt prov" : String((root.gpuPayload().gpu_sample || {}).status || "UNKNOWN") + " · provets ålder " + String((root.gpuPayload().gpu_sample || {}).age_ms === null ? "okänd" : (root.gpuPayload().gpu_sample || {}).age_ms) + " ms"; color: RuntimeTheme.GGTheme.accent; font.pixelSize: 11; wrapMode: Text.WordWrap }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: Math.min(110, root.gpuRows().length * 30); clip: true; model: root.gpuRows(); spacing: 6
                ScrollBar.vertical: GgScrollBar {}
                delegate: GGText { colorKey: "ui.TmogSurface.gpuMemoryAdapter"; required property var modelData; width: ListView.view.width; text: String(modelData.name || "GPU") + " · dedikerat " + root.gpuMiB(modelData.dedicated_used_bytes) + " · delat " + root.gpuMiB(modelData.shared_used_bytes); textFormat: Text.PlainText; color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; wrapMode: Text.WordWrap }
            }
            ListView {
                objectName: "tmogGpuProcesses"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 7
                model: root.gpuRows().length ? (root.gpuPayload().gpu_processes || []) : []
                ScrollBar.vertical: GgScrollBar {}
                delegate: GGText { colorKey: "ui.TmogSurface.gpuMemoryProcess"; required property var modelData; width: ListView.view.width; text: "PID " + String(modelData.pid) + " · dedikerat " + root.gpuMiB(modelData.dedicated_used_bytes) + " · delat " + root.gpuMiB(modelData.shared_used_bytes); color: RuntimeTheme.GGTheme.text; font.pixelSize: 11; wrapMode: Text.WordWrap }
            }
            GGText { colorKey: "ui.TmogSurface.gpuPidScope"; Layout.fillWidth: true; text: "PID gäller räknaren vid provtillfället; processens livstid är inte verifierad."; color: RuntimeTheme.GGTheme.muted; font.pixelSize: 10; wrapMode: Text.WordWrap }
        }
    }
    Item {
        id: hole
        objectName: "workspaceTmogHole"
        enabled: false
        anchors.fill: parent
        anchors.margins: 12
        anchors.topMargin: 86
        anchors.bottomMargin: 18
    }
}
