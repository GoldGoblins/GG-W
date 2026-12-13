.pragma library

// Numeric label validation only. These helpers never read or update graph state.
function finiteValue(raw) {
    return typeof raw === "number" && isFinite(raw) ? raw : null
}

function probeKey(key) {
    if (key === "cpu_busy" || key === "cores")
        return "cpu"
    if (key === "gpu_busy")
        return "gpu"
    if (key.indexOf("mem_") === 0)
        return "memory"
    if (key === "mhz" || key === "mhz_max")
        return "frequency"
    if (key === "disk_read_bps" || key === "disk_write_bps"
            || key === "net_rx_bps" || key === "net_tx_bps")
        return "io"
    return ""
}

function metadataAvailable(payload, key) {
    if (!payload || typeof payload !== "object" || payload.pending || payload.error)
        return false
    var unavailable = payload.unavailable
    if (Array.isArray(unavailable) && unavailable.indexOf(key) >= 0)
        return false
    var probe = probeKey(key)
    if (probe) {
        if (payload.sample_errors && payload.sample_errors[probe])
            return false
        if (payload.sampled_at && payload.sampled_at[probe] === null)
            return false
    }
    if(probe === "io" && payload.io_pending)return false
    var published=finiteValue(payload.published_wall_ms)
    if(published!==null){
        var ttl=({cpu:1000,io:1000,memory:2000,frequency:5000,gpu:15000})[probe] || 5000
        var age=Date.now()-published
        if(age < -1000 || age > ttl)return false
    }
    var metric=key==="cores"?"cpu_busy":(key.indexOf("mem_")===0?"mem_pct":key)
    var observation=payload.observations && payload.observations[metric]
    if(observation && observation.state!=="READY")return false
    if (probe === "cpu") {
        if (payload.cpu_pending)
            return false
        var age = finiteValue(payload.cpu_sample_age_ms)
        if (age !== null && age > 1000)
            return false
    }
    if (probe === "gpu" && payload.gpu_sample) {
        var sample = payload.gpu_sample
        var age = finiteValue(sample.age_ms)
        var sampled = finiteValue(sample.sampled_at)
        var ttl = finiteValue(sample.stale_after_ms)
        if ((sample.status !== "READY" && sample.status !== "PARTIAL")
                || age === null || age < 0 || age > Math.min(ttl === null ? 15000 : ttl, 15000)
                || sampled === null || sampled < 0 || sample.error)
            return false
    }
    return true
}

function rawValue(payload, key) {
    if (key === "energy_w" && payload.energy_w === undefined)
        return payload.energy && payload.energy.watts
    return payload[key]
}

function validNumber(raw, key) {
    var number = finiteValue(raw)
    if (number === null)
        return null
    if ((key === "cpu_busy" || key === "gpu_busy" || key === "cores")
            && (number < 0 || number > 100))
        return null
    if ((probeKey(key) === "memory" || probeKey(key) === "frequency"
            || probeKey(key) === "io" || key === "energy_w") && number < 0)
        return null
    return number
}

function available(payload, key) {
    if (!metadataAvailable(payload, key))
        return false
    if (key === "cores")
        return Array.isArray(payload.cores) && payload.cores.length > 0
    return validNumber(rawValue(payload, key), key) !== null
}

function value(payload, key) {
    if (!available(payload, key) || key === "cores")
        return null
    return validNumber(rawValue(payload, key), key)
}

function text(payload, key, digits, suffix) {
    var number = value(payload, key)
    if (number === null)
        return "--"
    return number.toFixed(digits === undefined ? 0 : digits)
        + (suffix === undefined ? "" : suffix)
}

function coreText(payload, index, digits) {
    if (!available(payload, "cores")
            || !metadataAvailable(payload, "cpu_busy")
            || finiteValue(index) === null || index < 0 || Math.floor(index) !== index
            || index >= payload.cores.length)
        return "--"
    var row = payload.cores[index]
    var number = validNumber(row && typeof row === "object" ? row.pct : row, "cores")
    if (number === null)
        return "--"
    return number.toFixed(digits === undefined ? 1 : digits) + "%"
}


// Built-in, explicitly synthetic presentation data. No hardware read, timer,
// sampler change or node/process action occurs when the existing menu opens it.
function demoPayload() {
    var source="tmog-demo:built-in-v1",end=0.5
    var specs={cpu_busy:["%","cpu",[0,15,50,75,40,55]],mem_pct:["%","memory",[25,30,38]],
        gpu_busy:["%","gpu",[25]],mhz:["MHz","frequency",[3000]],temp_c:["°C","temperature",[60]],energy_w:["W","energy",[35]],
        disk_read_bps:["B/s","io",[2048]],disk_write_bps:["B/s","io",[1024]],net_rx_bps:["B/s","io",[4096]],net_tx_bps:["B/s","io",[1024]],
        disk_io_kib_s:["KiB/s","io",[3]],net_io_kib_s:["KiB/s","io",[5]],core_0:["%","cpu",[0,20,75,100,60,75]],core_1:["%","cpu",[0,10,25,50,20,35]]}
    var p={demo:true,observation_source:source,sample_clock:"demo_seconds",sampled_at:{cpu:end,memory:end,gpu:end,frequency:end,temperature:end,energy:end,io:end},observations:{},reading_history:{},cores:[75,35],cpu_model:"DEMO · förberedda data",hostname:"DEMO",core_count:2,processes:[],process_count:0,users:[],connections:[],mounts:[],gpus:[],gpu_processes:[],mem_total_kb:8388608,mem_used_kb:3187671,mhz_max:4200,energy_source:"DEMO",disks:[],disk_observation:{},unavailable:[]}
    Object.keys(specs).forEach(function(metric){
        var spec=specs[metric],values=spec[2]
        var rows=values.map(function(value,index){
            var stamp=values.length===1?end:index*end/(values.length-1)
            return {schema:"gg.tmog-observation.v1",id:source+":DEMO:"+metric+":"+stamp+":READY",metric:metric,unit:spec[0],value:value,state:"READY",sampled_at:stamp,age_ms:(end-stamp)*1000,clock:"demo_seconds",origin:"DEMO",source:source,probe:spec[1],read_at:end}
        })
        p.reading_history[metric]=rows;p.observations[metric]=rows[rows.length-1]
        p[metric]=values[values.length-1]
    })
    return p
}
