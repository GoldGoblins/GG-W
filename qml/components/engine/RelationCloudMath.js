/* Local, bounded phase/rate codebook experiment. No renderer dependency.
 * Independent payload is N*(phaseBits+2), never the number of derived pairs.
 * Float32 state and retained verification labels are counted separately from
 * temporary observation arrays and renderer buffers. Neither is free storage.
 */
export const TAU = 2 * Math.PI;
// Monotonic seconds; scene time must not wrap, since XYZ rotations do not
// commute. This bound permits long services without changing job budgets.
export const MAX_SCENE_TIME = 2 ** 32 - 1;
export const RATE_VALUES = Object.freeze([-1.5, -0.5, 0.5, 1.5]);

function integer(value, low, high, name) {
    if (!Number.isInteger(value) || value < low || value > high)
        throw new RangeError(name + " outside supported bounds");
    return value;
}
function finite(value, low, high, name) {
    if (!Number.isFinite(value) || value < low || value > high)
        throw new RangeError(name + " outside supported bounds");
    return value;
}
export function wrapAngle(value) { return ((value % TAU) + TAU) % TAU; }
function signedAngle(value) { return wrapAngle(value + Math.PI) - Math.PI; }
function randomSource(seed) {
    let state = seed >>> 0;
    return () => {
        state = (state + 0x6d2b79f5) >>> 0;
        let t = state;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

export function createModel({clouds = 4, pointsPerCloud = 128,
                              phaseBits = 6, seed = 20261203,
                              layout = 'grid', distribution = 'shell'} = {}) {
    integer(clouds, 1, 16, "clouds");
    integer(pointsPerCloud, 8, 2048, "pointsPerCloud");
    integer(phaseBits, 2, 12, "phaseBits");
    integer(seed, 0, 0xffffffff, "seed");
    if (!['grid', 'central'].includes(layout) || !['shell', 'volume'].includes(distribution))
        throw new RangeError("unsupported cloud geometry");
    const count = clouds * pointsPerCloud;
    if (count > 8192) throw new RangeError("total point budget exceeded");
    const model = {clouds, pointsPerCloud, phaseBits, count, seed,
        phases: new Float32Array(count), rates: new Float32Array(count),
        radii: new Float32Array(count), heights: new Float32Array(count),
        phaseSymbols: new Uint16Array(count), rateSymbols: new Uint8Array(count),
        // frames stores column vectors u, v, n (a right-handed orthonormal basis).
        // All spherical shells have radius <=1; marker distances are both 1.3.
        centers: new Float32Array(clouds * 3), frames: new Float32Array(clouds * 9),
        carrierPhases: new Float32Array(clouds), carrierRates: new Float32Array(clouds)};
    const rng = randomSource(seed), width = Math.ceil(Math.cbrt(clouds));
    if (layout === 'central') model.motion = {
        schema: 'gg.relation-cloud.motion.v1', centerCloud: clouds - 1,
        spin: new Float32Array(clouds * 3), orbit: new Float32Array(clouds * 3)};
    for (let c = 0; c < clouds; c++) {
        const x = c % width, y = Math.floor(c / width) % width;
        const z = Math.floor(c / (width * width));
        model.centers.set([(x - (width - 1) / 2) * 3.2,
                           (y - (width - 1) / 2) * 3.2,
                           (z - (Math.ceil(clouds / (width * width)) - 1) / 2) * 3.2], c * 3);
        if (layout === 'central') {
            if (c === clouds - 1) model.centers.fill(0, c * 3, c * 3 + 3);
            else if (clouds === 9) model.centers.set([
                (c & 1 ? 1 : -1) * 2.2, (c & 2 ? 1 : -1) * 2.2,
                (c & 4 ? 1 : -1) * 2.2], c * 3);
            else {
                const h = 1 - 2 * (c + .5) / Math.max(1, clouds - 1);
                const a = c * Math.PI * (3 - Math.sqrt(5)), r = 3.8 * Math.sqrt(1 - h * h);
                model.centers.set([r * Math.cos(a), r * Math.sin(a), 3.8 * h], c * 3);
            }
            model.motion.spin.set([.07 + c * .009, .095 - c * .004, -.055 - c * .003], c * 3);
            if (c !== clouds - 1)
                model.motion.orbit.set([.018 + c * .001, -.023 + c * .0007, .014 - c * .0006], c * 3);
        }
        const a = c * 0.31, b = 0.27 * Math.sin(c);
        model.frames.set([Math.cos(a), 0, -Math.sin(a),
            Math.sin(a) * Math.sin(b), Math.cos(b), Math.cos(a) * Math.sin(b),
            Math.sin(a) * Math.cos(b), -Math.sin(b), Math.cos(a) * Math.cos(b)], c * 9);
        model.carrierPhases[c] = rng() * TAU;
        model.carrierRates[c] = 0.12 + c * 0.035;
        for (let j = 0; j < pointsPerCloud; j++) {
            const i = c * pointsPerCloud + j;
            const latitude = distribution === 'volume'
                ? (2 * (((j + .5) * .6180339887498949 + c * .137) % 1) - 1) * .96
                : (2 * (j + 0.5) / pointsPerCloud - 1) * 0.84;
            const shell = distribution === 'volume'
                ? .99 * Math.cbrt((j + .5) / pointsPerCloud) : 0.78 + (j % 3) * 0.11;
            model.heights[i] = shell * latitude;
            model.radii[i] = shell * Math.sqrt(1 - latitude * latitude);
            editSymbol(model, i, Math.floor(rng() * (2 ** phaseBits)), Math.floor(rng() * 4));
        }
    }
    return model;
}

function motionState(model) {
    const motion = model.motion;
    if (!motion || motion.schema !== 'gg.relation-cloud.motion.v1'
            || !(motion.spin instanceof Float32Array) || motion.spin.length !== model.clouds * 3
            || !(motion.orbit instanceof Float32Array) || motion.orbit.length !== model.clouds * 3)
        throw new RangeError('cloud motion shape invalid');
    integer(motion.centerCloud, 0, model.clouds - 1, 'central cloud');
    for (const array of [motion.spin, motion.orbit])
        for (const value of array) finite(value, -2, 2, 'motion rate');
    const k = motion.centerCloud * 3;
    if (motion.orbit[k] !== 0 || motion.orbit[k + 1] !== 0 || motion.orbit[k + 2] !== 0)
        throw new RangeError('central cloud cannot orbit itself');
    return motion;
}

// Analytic Euler angles: rotate about X, then Y, then Z in fixed coordinates.
// These parameter rates are not a physical angular-velocity integration.
function eulerRotation(x, y, z) {
    const cx=Math.cos(x), sx=Math.sin(x), cy=Math.cos(y), sy=Math.sin(y), cz=Math.cos(z), sz=Math.sin(z);
    return [cz*cy, sz*cy, -sy,
        cz*sy*sx-sz*cx, sz*sy*sx+cz*cx, cy*sx,
        cz*sy*cx+sz*sx, sz*sy*cx-cz*sx, cy*cx];
}

export function setMotion(model, cloud, {spin, orbit} = {}) {
    integer(cloud, 0, model.clouds - 1, 'cloud');
    const motion=motionState(model), proposed=[];
    for (const [name, value] of [['spin', spin], ['orbit', orbit]]) {
        if (value === undefined) continue;
        if (!(Array.isArray(value) || value instanceof Float32Array) || value.length !== 3)
            throw new RangeError(name + ' requires three rates');
        const values=Array.from(value, v => finite(v, -2, 2, name + ' rate'));
        if (name === 'orbit' && cloud === motion.centerCloud && values.some(v => v !== 0))
            throw new RangeError('central cloud cannot orbit itself');
        proposed.push([name, values]);
    }
    for (const [name, values] of proposed) motion[name].set(values, cloud * 3);
    return model;
}

// Pose cache is bounded by the number of clouds. No pair table is materialized.
export function posesAt(model, time = 0, out = null) {
    finite(time, 0, MAX_SCENE_TIME, 'time');
    const result=out || {centers:new Float32Array(model.clouds*3),frames:new Float32Array(model.clouds*9)};
    if (!(result.centers instanceof Float32Array) || result.centers.length !== model.clouds*3
            || !(result.frames instanceof Float32Array) || result.frames.length !== model.clouds*9
            || [result.centers.buffer,result.frames.buffer].some(buffer =>
                buffer === model.centers.buffer || buffer === model.frames.buffer)
            || result.centers.buffer === result.frames.buffer)
        throw new RangeError('pose shape or alias invalid');
    if (!model.motion) {
        result.centers.set(model.centers); result.frames.set(model.frames); return result;
    }
    const motion=motionState(model), origin=motion.centerCloud*3;
    for (let c=0;c<model.clouds;c++) {
        const k=c*3, f=c*9;
        const rotation=eulerRotation(motion.spin[k]*time,motion.spin[k+1]*time,motion.spin[k+2]*time);
        const orbit=eulerRotation(motion.orbit[k]*time,motion.orbit[k+1]*time,motion.orbit[k+2]*time);
        for(let a=0;a<3;a++) {
            result.centers[k+a]=model.centers[origin+a]
                +orbit[a]*(model.centers[k]-model.centers[origin])
                +orbit[3+a]*(model.centers[k+1]-model.centers[origin+1])
                +orbit[6+a]*(model.centers[k+2]-model.centers[origin+2]);
            for(let col=0;col<3;col++)result.frames[f+col*3+a]
                =rotation[a]*model.frames[f+col*3]
                +rotation[3+a]*model.frames[f+col*3+1]
                +rotation[6+a]*model.frames[f+col*3+2];
        }
    }
    return result;
}

export function editSymbol(model, index, phaseSymbol, rateSymbol) {
    integer(index, 0, model.count - 1, "index");
    integer(phaseSymbol, 0, 2 ** model.phaseBits - 1, "phaseSymbol");
    integer(rateSymbol, 0, 3, "rateSymbol");
    model.phaseSymbols[index] = phaseSymbol;
    model.rateSymbols[index] = rateSymbol;
    model.phases[index] = phaseSymbol * TAU / (2 ** model.phaseBits);
    model.rates[index] = RATE_VALUES[rateSymbol];
}

// Exact reversible logical step on a cloud's finite phase alphabet. This is a
// permutation of symbols, not floating-point time integration or an energy
// claim. Applying +k then -k restores the phase symbols. Coordinates use the
// canonical codebook representation; an imported floating-point -0 may become
// +0, so arbitrary imported Float32 bytes are not a reversible state tape.
export function shiftCloud(model, cloud, steps) {
    integer(cloud, 0, model.clouds - 1, "cloud");
    integer(steps, -4096, 4096, "steps");
    const levels = 2 ** model.phaseBits;
    const offset = ((steps % levels) + levels) % levels;
    const start = cloud * model.pointsPerCloud;
    for (let i = start; i < start + model.pointsPerCloud; i++)
        editSymbol(model, i, (model.phaseSymbols[i] + offset) % levels, model.rateSymbols[i]);
    return model;
}

function world(pose, cloud, x, y, z, output, offset) {
    const f = cloud * 9, c = cloud * 3;
    for (let axis = 0; axis < 3; axis++) {
        output[offset + axis] = pose.centers[c + axis]
            + pose.frames[f + axis] * x + pose.frames[f + 3 + axis] * y
            + pose.frames[f + 6 + axis] * z;
    }
}

// Float32 world-coordinate observations, including the reference frame markers.
// out can be a previous snapshot to avoid frame-by-frame allocations.
export function positionsAt(model, time = 0, out = null) {
    finite(time, 0, MAX_SCENE_TIME, "time");
    const result = out || {positions: new Float32Array(model.count * 3),
                          references: new Float32Array(model.clouds * 9)};
    if (!(result.positions instanceof Float32Array) || result.positions.length !== model.count * 3
            || !(result.references instanceof Float32Array) || result.references.length !== model.clouds * 9)
        throw new RangeError("snapshot shape mismatch");
    result.time = time; result.clouds = model.clouds;
    result.pointsPerCloud = model.pointsPerCloud; result.phaseBits = model.phaseBits;
    const pose=model.motion ? (result.pose=posesAt(model,time,result.pose || null)) : model;
    if (!model.motion && result.pose) delete result.pose;
    for (let c = 0; c < model.clouds; c++) {
        const carrier = model.carrierPhases[c] + model.carrierRates[c] * time;
        world(pose, c, 0, 0, 0, result.references, c * 9);
        world(pose, c, 1.3 * Math.cos(carrier), 1.3 * Math.sin(carrier), 0,
              result.references, c * 9 + 3);
        world(pose, c, 0, 0, 1.3, result.references, c * 9 + 6);
        for (let j = 0; j < model.pointsPerCloud; j++) {
            const i = c * model.pointsPerCloud + j;
            const angle = carrier + model.phases[i] + model.rates[i] * time;
            world(pose, c, model.radii[i] * Math.cos(angle), model.radii[i] * Math.sin(angle),
                  model.heights[i], result.positions, i * 3);
        }
    }
    return result;
}

export function observeRelation(snapshot, source, target) {
    const count=snapshot.clouds*snapshot.pointsPerCloud;
    integer(count, 1, 8192, 'snapshot point count');
    integer(source, 0, count-1, 'source point'); integer(target, 0, count-1, 'target point');
    if (!(snapshot.positions instanceof Float32Array) || snapshot.positions.length !== count*3)
        throw new RangeError('snapshot shape mismatch');
    const displacement=[];
    for(let a=0;a<3;a++) {
        const value=snapshot.positions[target*3+a]-snapshot.positions[source*3+a];
        if (!Number.isFinite(value)) throw new RangeError('nonfinite observed position');
        displacement.push(value);
    }
    return {source,target,displacement,distance:Math.hypot(...displacement)};
}

function normalize(v) {
    const length = Math.hypot(...v);
    return length > 1e-8 && Number.isFinite(length) ? v.map(x => x / length) : null;
}
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}
function observationFrames(snapshot) {
    const frames = [];
    for (let c = 0; c < snapshot.clouds; c++) {
        const k = c * 9, r = snapshot.references;
        const origin = Array.from(r.subarray(k, k + 3));
        const normal = normalize([r[k + 6] - r[k], r[k + 7] - r[k + 1], r[k + 8] - r[k + 2]]);
        const rawX = [r[k + 3] - r[k], r[k + 4] - r[k + 1], r[k + 5] - r[k + 2]];
        const projection = normal && dot(rawX, normal);
        const x = normal && normalize(rawX.map((value, i) => value - normal[i] * projection));
        frames.push(x && normal ? {origin, x, y: cross(normal, x)} : null);
    }
    return frames;
}
function observedPhase(snapshot, i, frame) {
    if (!frame) return NaN;
    const k = i * 3, p = snapshot.positions;
    const v = [p[k] - frame.origin[0], p[k + 1] - frame.origin[1], p[k + 2] - frame.origin[2]];
    const x = dot(v, frame.x), y = dot(v, frame.y);
    return Math.hypot(x, y) > 1e-8 ? Math.atan2(y, x) : NaN;
}

// Decoder receives only observed coordinates plus public codebook/topology and
// timestamps. It has no access to the stored symbols, radii, rates or phases.
export function decodeSnapshots(first, second) {
    const dt = second.time - first.time;
    finite(first.time, 0, MAX_SCENE_TIME, "first time");
    finite(second.time, 0, MAX_SCENE_TIME, "second time");
    finite(dt, 0.001, 0.5, "sample interval");
    integer(first.clouds, 1, 16, "clouds");
    integer(first.pointsPerCloud, 8, 2048, "pointsPerCloud");
    integer(first.phaseBits, 2, 12, "phaseBits");
    const count = first.clouds * first.pointsPerCloud;
    if (count > 8192 || first.clouds !== second.clouds
            || first.pointsPerCloud !== second.pointsPerCloud || first.phaseBits !== second.phaseBits)
        throw new RangeError("snapshot metadata mismatch");
    for (const snapshot of [first, second]) {
        if (!(snapshot.positions instanceof Float32Array) || snapshot.positions.length !== count * 3
                || !(snapshot.references instanceof Float32Array) || snapshot.references.length !== first.clouds * 9)
            throw new RangeError("snapshot shape mismatch");
    }
    const frames0 = observationFrames(first), frames1 = observationFrames(second);
    const phaseSymbols = new Uint16Array(count), rateSymbols = new Uint8Array(count), valid = new Uint8Array(count);
    const levels = 2 ** first.phaseBits;
    for (let i = 0; i < count; i++) {
        const cloud = Math.floor(i / first.pointsPerCloud);
        const a = observedPhase(first, i, frames0[cloud]), b = observedPhase(second, i, frames1[cloud]);
        if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
        const speed = signedAngle(b - a) / dt;
        let rate = 0;
        for (let candidate = 1; candidate < 4; candidate++)
            if (Math.abs(speed - RATE_VALUES[candidate]) < Math.abs(speed - RATE_VALUES[rate])) rate = candidate;
        rateSymbols[i] = rate;
        // Quantize the estimated rate BEFORE recovering the phase at epoch zero:
        // this avoids amplifying continuous rate-estimation error by elapsed time.
        phaseSymbols[i] = Math.round(wrapAngle(a - RATE_VALUES[rate] * first.time) * levels / TAU) % levels;
        valid[i] = 1;
    }
    return {phaseSymbols, rateSymbols, valid, count, dt};
}

// Applies a common rigid pose and IID coordinate noise to points AND references.
// Rotation is column-major 3x3; callers must supply an orthonormal proper frame.
export function transformSnapshot(snapshot, {rotation = [1,0,0,0,1,0,0,0,1],
                                            translation = [0,0,0], noise = 0, seed = 7} = {}) {
    finite(noise, 0, 0.25, "noise");
    integer(seed, 0, 0xffffffff, "seed");
    if (rotation.length !== 9 || translation.length !== 3
            || ![...rotation, ...translation].every(Number.isFinite)) throw new RangeError("invalid rigid pose");
    const columns = [rotation.slice(0, 3), rotation.slice(3, 6), rotation.slice(6, 9)];
    if (columns.some(v => Math.abs(dot(v, v) - 1) > 1e-6)
            || Math.abs(dot(columns[0], columns[1])) > 1e-6
            || Math.abs(dot(columns[0], columns[2])) > 1e-6
            || Math.abs(dot(columns[1], columns[2])) > 1e-6
            || dot(cross(columns[0], columns[1]), columns[2]) < 0.999999)
        throw new RangeError("rotation must be orthonormal and right handed");
    const rng = randomSource(seed);
    const normal = () => Math.sqrt(-2 * Math.log(Math.max(Number.EPSILON, rng()))) * Math.cos(TAU * rng());
    function transform(input) {
        const output = new Float32Array(input.length);
        for (let k = 0; k < input.length; k += 3)
            for (let a = 0; a < 3; a++)
                output[k + a] = translation[a] + rotation[a] * input[k]
                    + rotation[3 + a] * input[k + 1] + rotation[6 + a] * input[k + 2]
                    + (noise ? noise * normal() : 0);
        return output;
    }
    return {...snapshot, positions: transform(snapshot.positions), references: transform(snapshot.references)};
}

export function storageBytes(model) {
    const stateBytes = model.phases.byteLength + model.rates.byteLength + model.radii.byteLength + model.heights.byteLength;
    const truthBytes = model.phaseSymbols.byteLength + model.rateSymbols.byteLength;
    const referenceBytes = model.centers.byteLength + model.frames.byteLength
        + model.carrierPhases.byteLength + model.carrierRates.byteLength;
    const motionBytes=model.motion ? motionState(model).spin.byteLength+model.motion.orbit.byteLength : 0;
    const poseBytes=model.motion ? model.clouds*12*4 : 0;
    const payloadBits = model.count * (model.phaseBits + 2);
    return {payloadBits, packedPayloadBytes: Math.ceil(payloadBits / 8), stateBytes, truthBytes,
        referenceBytes, motionBytes, typedArrayBytes: stateBytes + truthBytes + referenceBytes + motionBytes,
        totalBytes: stateBytes + truthBytes + referenceBytes + motionBytes,
        snapshotBytes: model.count * 3 * 4 + model.clouds * 9 * 4 + poseBytes,
        snapshotPoseBytes: poseBytes,
        scope: "Model typed-array payload only; JS objects/heap, temporary decode arrays, snapshots and renderer/GPU buffers are additional."};
}

function popcount(value) {
    let count = 0;
    while (value) { count += value & 1; value >>>= 1; }
    return count;
}

export function measureReadback(model, {time = 0, dt = 0.25, noise = 0, seed = 819,
                                       transform = {},observe = positionsAt} = {}) {
    finite(time, 0, MAX_SCENE_TIME - dt, "time");
    finite(dt, 0.001, 0.5, "sample interval");
    finite(noise, 0, 0.25, "noise");
    integer(seed, 0, 0xffffffff, "seed");
    if(typeof observe!=='function')throw new TypeError('observation callback required');
    const first = transformSnapshot(observe(model, time), {...transform, noise, seed});
    const second = transformSnapshot(observe(model, time + dt), {...transform, noise, seed: (seed + 1) >>> 0});
    const decoded = decodeSnapshots(first, second);
    let symbolErrors = 0, phaseErrors = 0, rateErrors = 0, bitErrors = 0, invalid = 0;
    for (let i = 0; i < model.count; i++) {
        if (!decoded.valid[i]) { invalid++; symbolErrors++; phaseErrors++; rateErrors++; bitErrors += model.phaseBits + 2; continue; }
        const phase = decoded.phaseSymbols[i] ^ model.phaseSymbols[i];
        const rate = decoded.rateSymbols[i] ^ model.rateSymbols[i];
        if (phase) phaseErrors++;
        if (rate) rateErrors++;
        if (phase || rate) symbolErrors++;
        bitErrors += popcount(phase) + popcount(rate);
    }
    const bytes = storageBytes(model), bits = bytes.payloadBits;
    return {time, dt, noise, count: model.count, phaseBits: model.phaseBits,
        bitsPerPoint: model.phaseBits + 2, payloadBits: bits, correctBits: bits - bitErrors,
        bitErrors, bitErrorRate: bitErrors / bits, symbolErrors, phaseErrors, rateErrors, invalid,
        correctSymbols: model.count - symbolErrors, symbolAccuracy: 1 - symbolErrors / model.count,
        bytes, decoded,
        interpretation: "One deterministic two-snapshot Float32 trial, with known timestamps, topology, codebook and reference markers; not channel capacity or a hardware speed claim."};
}
