/* Actual framed bytes and bounded reversible work on relation-cloud symbols.
 * The frame lives inside phase/rate coordinates, never in a plaintext sidecar.
 * Geometry readback uses observed snapshots only; CRC32 detects accidental
 * corruption and is not authentication. Merkle bundles provide content hashes.
 * Operations execute ordinary host integer work, not extra virtual hardware.
 */
import {TAU, RATE_VALUES, editSymbol, positionsAt, transformSnapshot,
        decodeSnapshots} from './RelationCloudMath.js';

const HEADER_BYTES = 12;
const MAGIC = [0x47, 0x47, 0x43, 0x31]; // GGC1
const OPERATIONS = new Set(['ADD', 'SUB', 'XOR']);

function integer(value, low, high, name) {
    if (!Number.isInteger(value) || value < low || value > high)
        throw new RangeError(name + ' outside supported bounds');
    return value;
}
function shape(value) {
    if (!value || typeof value !== 'object') throw new TypeError('cloud metadata required');
    integer(value.clouds, 1, 16, 'cloud count');
    integer(value.pointsPerCloud, 8, 2048, 'points per cloud');
    integer(value.phaseBits, 2, 12, 'phase bits');
    const count = value.clouds * value.pointsPerCloud;
    if (count > 8192) throw new RangeError('total point budget exceeded');
    return count;
}
export function capacity(model) {
    shape(model);
    const bitsPerPoint = model.phaseBits + 2;
    const capacityBytes = Math.floor(model.pointsPerCloud * bitsPerPoint / 8);
    return {bitsPerPoint, capacityBytes, headerBytes:HEADER_BYTES,
        maxPayloadBytes:Math.max(0, capacityBytes - HEADER_BYTES),
        canFrame:capacityBytes >= HEADER_BYTES};
}
function cloudIndex(model, cloud) { return integer(cloud, 0, model.clouds - 1, 'cloud'); }
function stateShape(model) {
    const count = shape(model);
    if (model.count !== count) throw new RangeError('model point count mismatch');
    for (const [name, type] of [['phases',Float32Array], ['rates',Float32Array],
        ['phaseSymbols',Uint16Array], ['rateSymbols',Uint8Array]]) {
        if (!(model[name] instanceof type) || model[name].length !== count)
            throw new RangeError(name + ' state shape mismatch');
    }
}
function validateCloudState(model, cloud) {
    const levels = 2 ** model.phaseBits, start = cloud * model.pointsPerCloud;
    for (let i = start; i < start + model.pointsPerCloud; i++) {
        const phase = model.phaseSymbols[i], rate = model.rateSymbols[i];
        if (phase >= levels || rate >= 4
                || model.phases[i] !== Math.fround(phase * TAU / levels)
                || model.rates[i] !== RATE_VALUES[rate])
            throw new RangeError('coded symbols and phase/rate state disagree');
    }
}
export function crc32(bytes) {
    if (!(bytes instanceof Uint8Array)) throw new TypeError('Uint8Array bytes required');
    let crc = 0xffffffff;
    for (const byte of bytes) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit++)
            crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
    }
    return (crc ^ 0xffffffff) >>> 0;
}
function pointValue(model, index) {
    return model.phaseSymbols[index] + model.rateSymbols[index] * (2 ** model.phaseBits);
}
function setPointValue(model, index, value) {
    const levels = 2 ** model.phaseBits;
    editSymbol(model, index, value % levels, Math.floor(value / levels));
}

export function writePayload(model, cloud, bytes) {
    stateShape(model); cloudIndex(model, cloud);
    if (!(bytes instanceof Uint8Array)) throw new TypeError('Uint8Array payload required');
    const available = capacity(model);
    if (!available.canFrame) throw new RangeError('cloud cannot fit the 12-byte frame header');
    if (bytes.length > available.maxPayloadBytes) throw new RangeError('payload exceeds cloud capacity');
    validateCloudState(model, cloud);
    // Construct a complete frame before touching model state. This also takes
    // an independent copy if the caller supplied a view into another buffer.
    const frame = new Uint8Array(available.capacityBytes);
    frame.set(MAGIC); frame.set(bytes, HEADER_BYTES);
    const header = new DataView(frame.buffer);
    header.setUint32(4, bytes.length, true); header.setUint32(8, crc32(bytes), true);
    const start = cloud * model.pointsPerCloud, b = available.bitsPerPoint;
    for (let j = 0; j < model.pointsPerCloud; j++) {
        let value = 0;
        for (let k = 0; k < b; k++) {
            const bit = j*b + k;
            if (bit < frame.length*8) value |= ((frame[bit >>> 3] >>> (bit & 7)) & 1) << k;
        }
        setPointValue(model, start+j, value);
    }
    return {length:bytes.length, ...available,
        usedPoints:Math.ceil((HEADER_BYTES + bytes.length)*8/b)};
}

function errorResult(available, error) { return {status:'ERROR', ...available, error}; }
function decodedFrame(decoded, metadata, cloud) {
    const available = capacity(metadata), b = available.bitsPerPoint;
    if (!available.canFrame) return errorResult(available, 'INSUFFICIENT_CAPACITY');
    const frame = new Uint8Array(available.capacityBytes);
    const start = cloud * metadata.pointsPerCloud, levels = 2 ** metadata.phaseBits;
    const headerPoints = Math.ceil(HEADER_BYTES*8/b);
    function validThrough(points) {
        for (let j = 0; j < points; j++) if (!decoded.valid[start+j]) return false;
        return true;
    }
    if (!validThrough(headerPoints)) return errorResult(available, 'INVALID_HEADER_OBSERVATION');
    for (let j = 0; j < metadata.pointsPerCloud; j++) {
        const value = decoded.phaseSymbols[start+j] + decoded.rateSymbols[start+j]*levels;
        for (let k = 0; k < b; k++) {
            const bit = j*b + k;
            if (bit < frame.length*8) frame[bit >>> 3] |= ((value >>> k) & 1) << (bit & 7);
        }
    }
    if (!MAGIC.every((value, i) => frame[i] === value)) return errorResult(available, 'FRAME_MAGIC_MISMATCH');
    const header = new DataView(frame.buffer);
    const length = header.getUint32(4, true), checksum = header.getUint32(8, true);
    if (length > available.maxPayloadBytes) return errorResult(available, 'FRAME_LENGTH_INVALID');
    const usedPoints = Math.ceil((HEADER_BYTES+length)*8/b);
    if (!validThrough(usedPoints)) return errorResult(available, 'INVALID_PAYLOAD_OBSERVATION');
    const bytes = frame.slice(HEADER_BYTES, HEADER_BYTES+length);
    if (crc32(bytes) !== checksum) return errorResult(available, 'CRC_MISMATCH');
    return {status:'PASS', bytes, length, usedPoints, crc32:checksum, ...available};
}

// Independent caller-supplied observations are enough. No model or retained
// phase/rate verification labels can enter this decoder.
export function decodePayloadFromSnapshots(first, second, cloud) {
    shape(first); cloudIndex(first, cloud);
    const available = capacity(first);
    try { return decodedFrame(decodeSnapshots(first, second), first, cloud); }
    catch (error) { return errorResult(available, 'INVALID_OBSERVATIONS: ' + String(error.message || error)); }
}
export function readPayload(model, cloud, {time=0, dt=.25, noise=0, seed=819,observe=positionsAt}={}) {
    shape(model); cloudIndex(model, cloud);
    const available = capacity(model);
    try {
        // The labels are intentionally not inspected: positionsAt reads the
        // phase/rate geometry parameters, then only these observations survive.
        if(typeof observe!=='function')throw new TypeError('observation callback required');
        const first = transformSnapshot(observe(model,time), {noise,seed});
        const second = transformSnapshot(observe(model,time+dt), {noise,seed:(seed+1)>>>0});
        return {...decodePayloadFromSnapshots(first,second,cloud), time,dt,noise};
    } catch (error) {
        return {...errorResult(available,'INVALID_OBSERVATIONS: ' + String(error.message || error)),time,dt,noise};
    }
}

function validatedStep(model, step) {
    if (!step || typeof step !== 'object' || !OPERATIONS.has(step.operation))
        throw new RangeError('operation must be ADD, SUB or XOR');
    cloudIndex(model, step.source); cloudIndex(model, step.target);
    if (step.source === step.target) throw new RangeError('source and target clouds must differ');
    return {operation:step.operation,source:step.source,target:step.target};
}
function executeStep(model, step) {
    const n=model.pointsPerCloud, a=step.source*n, b=step.target*n;
    const modulus=2 ** (model.phaseBits+2);
    for (let j=0;j<n;j++) {
        const source=pointValue(model,a+j), target=pointValue(model,b+j);
        const result=step.operation==='XOR' ? target^source
            : step.operation==='ADD' ? (target+source)%modulus
            : (target-source+modulus)%modulus;
        setPointValue(model,b+j,result);
    }
}
export function pairCloud(model, step) {
    stateShape(model);
    const valid=validatedStep(model,step);
    validateCloudState(model,valid.source); validateCloudState(model,valid.target);
    executeStep(model,valid);
    return {...valid,points:model.pointsPerCloud,bitsPerPoint:model.phaseBits+2,
        interpretation:'Host integer operation on finite coded symbols; rendering and readback are separate.'};
}
export function runProgram(model, steps, {inverse=false}={}) {
    stateShape(model);
    if (!Array.isArray(steps) || steps.length>64) throw new RangeError('program must contain at most 64 steps');
    if (typeof inverse!=='boolean') throw new TypeError('inverse must be boolean');
    const validated=steps.map(step=>validatedStep(model,step)), touched=new Set();
    for (const step of validated) { touched.add(step.source); touched.add(step.target); }
    // Validate the entire program and all inputs before the first mutation.
    for (const cloud of touched) validateCloudState(model,cloud);
    const schedule=inverse ? validated.slice().reverse().map(step=>({...step,
        operation:step.operation==='ADD'?'SUB':step.operation==='SUB'?'ADD':'XOR'})) : validated;
    for (const step of schedule) executeStep(model,step);
    return {steps:schedule.length,inverse,points:model.pointsPerCloud,
        symbolUpdates:schedule.length*model.pointsPerCloud,operations:schedule};
}
