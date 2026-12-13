/* Bounded CPU experiment: the real cloud API versus an independent packed
 * Uint16 JavaScript implementation of exactly the same ADD/SUB passes.
 * Logical reversible depth is never counted as extra physical operations.
 * Construction, checks, geometry readback, event-loop yields and rendering
 * are outside the compute timers. No benchmark runs on module import.
 */
import {createModel, measureReadback, storageBytes} from './RelationCloudMath.js';
import {pairCloud} from './RelationCloudData.js';

const MAX_POINT_UPDATES = 20000000;
const ITERATIONS_PER_BATCH = 8;
const SCOPES = Object.freeze({
    processor: 'CPU JavaScript in the current process; no GPU or energy measurement.',
    compute: 'Sum of bounded synchronous ADD/SUB batch times. Includes the real cloud API validation and phase/rate cache updates. Excludes construction, warm-up, checks, geometry readback, rendering and event-loop yields.',
    baseline: 'Packed Uint16 JavaScript, identical source values, point count, modular width and ADD/SUB passes. The packed array has no geometric cache or cloud API validation.',
    readback: 'Separate no-added-noise Float32 two-observation correctness check at t=17 and dt=0.25; not timed as compute.',
    bytes: 'Typed-array component payload only. Verification buffers, transient snapshots, JS heap, UI and any GPU copies add further memory.'
});

function integer(value, low, high, label) {
    if (!Number.isInteger(value) || value < low || value > high)
        throw new RangeError(label + ' outside benchmark bounds');
    return value;
}

export function config({clouds = 2, pointsPerCloud = 256, phaseBits = 6,
                        iterations = 32, trials = 5} = {}) {
    integer(clouds, 2, 16, 'clouds');
    integer(pointsPerCloud, 8, 2048, 'pointsPerCloud');
    integer(phaseBits, 2, 12, 'phaseBits');
    integer(iterations, 1, 128, 'iterations');
    integer(trials, 3, 7, 'trials');
    const totalPoints = clouds * pointsPerCloud;
    if (totalPoints > 8192) throw new RangeError('total point budget exceeded');
    const pointUpdatesPerTrial = 2 * pointsPerCloud * iterations;
    // Both implementations, one warm-up trial each, plus measured trials.
    const plannedPointUpdates = 2 * pointUpdatesPerTrial * (trials + 1);
    if (plannedPointUpdates > MAX_POINT_UPDATES)
        throw new RangeError('benchmark work budget exceeded');
    return {clouds, pointsPerCloud, phaseBits, iterations, trials,
        totalPoints, source: 0, target: 1, activeClouds: 2,
        pointUpdatesPerTrial, plannedPointUpdates, seed: 20261203};
}

function stats(values) {
    const sorted = [...values].sort((a, b) => a - b), n = sorted.length;
    return {median: n % 2 ? sorted[(n - 1) / 2] : (sorted[n/2-1] + sorted[n/2])/2,
        min: sorted[0], max: sorted[n-1], samples: [...values]};
}

function packedPass(array, length, mask, subtract) {
    for (let j = 0; j < length; j++) {
        const target = length + j;
        array[target] = (subtract ? array[target] - array[j] : array[target] + array[j]) & mask;
    }
}

function combined(model, index) {
    return model.phaseSymbols[index] + (model.rateSymbols[index] << model.phaseBits);
}

function mismatches(model, packed, expected) {
    let cloud = 0, flat = 0, source = 0;
    for (let i = 0; i < expected.length; i++) {
        if (combined(model, i) !== expected[i]) cloud++;
        if (packed[i] !== expected[i]) flat++;
        if (i < model.pointsPerCloud && combined(model, i) !== expected[i]) source++;
    }
    return {cloud, packed: flat, source};
}

function checksum(array) {
    // Diagnostic output-consumption only, never an identity or correctness test.
    let sum = 2166136261;
    for (const value of array) sum = Math.imul(sum ^ value, 16777619) >>> 0;
    return sum;
}

class Cancelled extends Error {}

export async function benchmark(options = {}) {
    const settings = config(options), signal = options.signal;
    if (signal !== undefined && (!signal || typeof signal.aborted !== 'boolean'))
        throw new TypeError('signal must expose an aborted boolean');
    const yieldControl = options.yieldControl === undefined
        ? () => new Promise(resolve => setTimeout(resolve, 0)) : options.yieldControl;
    if (typeof yieldControl !== 'function') throw new TypeError('yieldControl must be a function');
    const guard = () => { if (signal?.aborted) throw new Cancelled(); };
    const timings = {cloud: [], packed: []};
    let completedTrials = 0;
    try {
        guard();
        const begin = performance.now(), model = createModel(settings), made = performance.now();
        const packed = new Uint16Array(model.count);
        for (let i = 0; i < model.count; i++) packed[i] = combined(model, i);
        const packedMade = performance.now();
        const original = packed.slice(), forward = packed.slice();
        const width = settings.phaseBits + 2, mask = 2 ** width - 1;
        const n = settings.pointsPerCloud;
        // Independent expected ADD values. Prove a non-identity intermediate
        // state before the inverse pair is used in the repeated timer.
        for (let j = 0; j < n; j++) forward[n+j] = (original[n+j] + original[j]) % (mask+1);
        pairCloud(model, {operation:'ADD', source:0, target:1});
        packedPass(packed, n, mask, false);
        const intermediate = mismatches(model, packed, forward);
        if (intermediate.cloud || intermediate.packed || intermediate.source)
            throw new Error('ADD correctness check failed');
        pairCloud(model, {operation:'SUB', source:0, target:1});
        packedPass(packed, n, mask, true);
        let final = mismatches(model, packed, original);
        if (final.cloud || final.packed || final.source)
            throw new Error('inverse correctness check failed');

        async function timed(kind) {
            let elapsed = 0;
            for (let first = 0; first < settings.iterations; first += ITERATIONS_PER_BATCH) {
                guard();
                const stop = Math.min(settings.iterations, first + ITERATIONS_PER_BATCH);
                const start = performance.now();
                for (let iteration = first; iteration < stop; iteration++) {
                    if (kind === 'cloud') {
                        pairCloud(model, {operation:'ADD', source:0, target:1});
                        pairCloud(model, {operation:'SUB', source:0, target:1});
                    } else {
                        packedPass(packed, n, mask, false);
                        packedPass(packed, n, mask, true);
                    }
                }
                elapsed += performance.now() - start;
                // This boundary permits cancellation and painting; its waiting
                // time is deliberately outside both compute timers.
                await yieldControl();
                guard();
            }
            return elapsed;
        }

        await timed('cloud'); await timed('packed');
        for (let trial = 0; trial < settings.trials; trial++) {
            const order = trial % 2 ? ['packed','cloud'] : ['cloud','packed'];
            const row = {};
            for (const kind of order) row[kind] = await timed(kind);
            final = mismatches(model, packed, original);
            if (final.cloud || final.packed || final.source)
                throw new Error('measured output correctness check failed');
            timings.cloud.push(row.cloud); timings.packed.push(row.packed);
            completedTrials++;
        }
        guard();
        const readbackStart = performance.now();
        const readback = measureReadback(model, {time:17, dt:.25, noise:0});
        const readbackMs = performance.now() - readbackStart;
        if (readback.bitErrors || readback.invalid)
            throw new Error('geometry readback correctness check failed');
        const cloud = stats(timings.cloud), flat = stats(timings.packed);
        // Short timings can be dominated by timer granularity. Always retain
        // actual numbers, but suppress a ratio below the stated resolution floor.
        const ratioResolved = Math.min(cloud.median, flat.median) >= .25;
        return {schema:'gg.relation-cloud.cpu-benchmark.v1', status:'PASS', config:settings,
            completedTrials, warmupTrials:1,
            constructionMs:{cloud:made-begin, packed:packedMade-made},
            pointUpdatesPerTrial:settings.pointUpdatesPerTrial,
            cloud, packed:flat,
            ratioResolved,
            cloudToPackedTimeRatio:ratioResolved ? cloud.median/flat.median : null,
            correctness:{intermediateCloudMismatches:intermediate.cloud,
                intermediatePackedMismatches:intermediate.packed,
                finalCloudMismatches:final.cloud, finalPackedMismatches:final.packed,
                unchangedSource:final.source===0,
                geometryBitErrors:readback.bitErrors, geometryInvalid:readback.invalid,
                geometryCheckedBits:readback.payloadBits,
                packedChecksum:checksum(packed)},
            geometryReadbackMs:readbackMs,
            storageBytes:{modelTypedArrays:storageBytes(model).typedArrayBytes,
                packedUint16:packed.byteLength,
                packedBitPayload:Math.ceil(model.count*width/8),
                retainedVerificationArrays:original.byteLength+forward.byteLength},
            scopes:SCOPES};
    } catch (error) {
        if (!(error instanceof Cancelled)) throw error;
        return {schema:'gg.relation-cloud.cpu-benchmark.v1',status:'CANCELLED',
            config:settings,completedTrials,scopes:SCOPES};
    }
}
