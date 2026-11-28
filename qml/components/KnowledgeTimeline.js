.pragma library

// Presentation of an already validated, revision-checked authored timeline.
// This is numeric interpolation only, never an expression or physics engine.
function stateAt(timeline, time) {
    var bad = {status: "ERROR", state: {}, hotspot_positions: [], indicators: []}
    if (!timeline || typeof time !== "number" || !isFinite(time)
            || typeof timeline.duration_seconds !== "number" || !isFinite(timeline.duration_seconds)
            || time < 0 || time > timeline.duration_seconds
            || !Array.isArray(timeline.keyframes) || timeline.keyframes.length < 2 || timeline.keyframes.length > 256)
        return bad
    var frames = timeline.keyframes, index = 0
    while (index + 1 < frames.length && frames[index+1].time <= time) index++
    var left = frames[index], right = frames[Math.min(index+1, frames.length-1)]
    var keys = Object.keys(left.state || {}), state = {}
    if (!keys.length || keys.length > 64) return bad
    var ratio = index+1 < frames.length && timeline.interpolation === "linear" ? (time-left.time)/(right.time-left.time) : 0
    for (var i = 0; i < keys.length; ++i) {
        var key = keys[i], a = left.state[key], b = right.state[key]
        if (typeof a !== "number" || typeof b !== "number" || !isFinite(a) || !isFinite(b)) return bad
        var value = a + (b-a)*ratio
        if (!isFinite(value)) return bad
        state[key] = value
    }
    var positions = [], bindings = timeline.hotspots || []
    if (!Array.isArray(bindings) || bindings.length > 64) return bad
    for (i = 0; i < bindings.length; ++i) {
        var row = bindings[i], position = {id: row.id}
        if (row.x !== undefined) position.x = state[row.x]
        if (row.y !== undefined) position.y = state[row.y]
        positions.push(position)
    }
    var indicators = [], indicatorBindings = timeline.indicators || []
    if (!Array.isArray(indicatorBindings) || indicatorBindings.length > 32) return bad
    for (i = 0; i < indicatorBindings.length; ++i) {
        row = indicatorBindings[i]
        indicators.push({id: row.id, label: row.label, field: row.field, unit: row.unit,
            citations: row.citations || [], value: state[row.field]})
    }
    return {status: "SCENE_STATE", time_seconds: time, state: state,
        hotspot_positions: positions, indicators: indicators}
}
