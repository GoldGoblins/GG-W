// Run from the GG root with Node 24. No model files, network or disk scratch.
// Fully populate the square described on page 1 of the December 13 report.
import assert from 'node:assert/strict';
import * as F from '../qml/components/engine/RelationCloudFactorizedGeometry.js';
import * as P from '../qml/components/engine/RelationCloudPagedGeometry.js';

const n = 2 ** 22, cloud = 7, count = 4 * n, bytes = count * 2;
const matrix = F.createMatrix({rows: n, columns: n, rank: 2, cloud});
assert.equal(F.stats(matrix).allocatedPages, 0);
assert.equal(F.stats(matrix).logicalWeights, 2 ** 44);
assert.equal(F.stats(matrix).independentFactorWeights, count);
assert.equal(matrix.memory.fixedCloud, cloud);

function pose(a, b) {
    const centers = new Float32Array(27), frames = new Float32Array(81);
    for (let i = 0; i < 9; i++) frames.set([1,0,0, 0,1,0, 0,0,1], i * 9);
    const c = Math.cos(a), s = Math.sin(a), u = Math.cos(b), v = Math.sin(b);
    frames.set([c*u,s*u,-v, -s,c,0, c*v,s*v,u], cloud * 9);
    centers.set([1.25, -2.5, 0.75], cloud * 3);
    return {centers, frames};
}
const original = pose(0, 0), rotated = pose(1.19, 0.57);

// Signed nonzero deterministic data. The first pairs give a nonzero minor
// and the final two pairs reproduce the report's lower-right fixture.
function pair(word) {
    if (word === 0) return [1, 1];
    if (word === 1) return [1, 2];
    if (word === n) return [2, 1];
    if (word === n + 1) return [1, 3];
    if (word === n - 2) return [3, -5];
    if (word === n - 1) return [7, 11];
    if (word === 2*n - 2) return [13, 17];
    if (word === 2*n - 1) return [19, -23];
    let x = Math.imul(word ^ 0x512ef743, 0x45d9f3b);
    x = Math.imul(x ^ (x >>> 16), 0x27d4eb2d);
    return [(x << 16 >> 16) || 1, (x >> 16) || -1];
}

// Use the engine's bounded bulk writer. No raw cells are injected.
const input = Int16Array.from({length: n}, (_, i) => (i % 251) + 1);
let dot0 = 0, dot1 = 0;
const writer = P.prepareMemory(matrix.memory, original);
try {
    const block = new Uint32Array(4096);
    for (let start = 0; start < 2*n; start += block.length) {
        for (let i = 0; i < block.length; i++) {
            const word = start+i, [a, b] = pair(word);
            assert(a !== 0 && b !== 0);
            block[i] = (a & 65535) | (b << 16);
            if (word >= n) {
                dot0 += a * input[word-n];
                dot1 += b * input[word-n];
            }
        }
        P.write32Range(writer, 4*start, block);
    }
} finally { P.releaseMemory(writer); }
assert(Number.isSafeInteger(dot0) && Number.isSafeInteger(dot1));
const pages = matrix.memory.pages, backing = new Set(pages.map(page => page.cells.buffer));
assert.equal(pages.length, 8192);
assert.equal(backing.size, pages.length);
const stored = Array.from(backing).reduce((sum, buffer) => sum + buffer.byteLength, 0);
assert.equal(stored, bytes);
assert.equal(F.stats(matrix).coordinateBytes, stored);

// The engine can certify a pose and unsalt packed cells directly. Separately
// do the literal local -> Float32 world -> local calculation for EVERY cell.
// Check the transposed rotation against a deliberately unrotated decoder.
const r = rotated.frames.subarray(9*cloud), t = rotated.centers.subarray(3*cloud);
const matches = (cell,x,y,z) => Math.floor((x+.5)*2048) === (cell & 2047) &&
    Math.floor((y+.5)*2048) === ((cell >>> 11) & 2047) && Math.floor((z+.5)*1024) === (cell >>> 22);
let staleMismatches = 0, verified = 0;
const reader = P.prepareMemory(matrix.memory, rotated);
try {
    for (const page of pages) {
        const words = P.read32Range(reader, page.index * P.PAGE_BYTES, page.cells.length);
        for (let i = 0; i < words.length; i++) {
            const cell = page.cells[i];
            const qx = cell & 2047, qy = (cell >>> 11) & 2047, qz = cell >>> 22;
            const x = (qx+.5)/2048-.5, y = (qy+.5)/2048-.5, z = (qz+.5)/1024-.5;
            const X = Math.fround(t[0]+r[0]*x+r[3]*y+r[6]*z)-t[0];
            const Y = Math.fround(t[1]+r[1]*x+r[4]*y+r[7]*z)-t[1];
            const Z = Math.fround(t[2]+r[2]*x+r[5]*y+r[8]*z)-t[2];
            if (!matches(cell,X,Y,Z)) staleMismatches++;
            assert(matches(cell, r[0]*X+r[1]*Y+r[2]*Z, r[3]*X+r[4]*Y+r[5]*Z, r[6]*X+r[7]*Y+r[8]*Z));
            const [a,b] = pair(page.index*P.WORDS_PER_PAGE+i);
            assert.equal(words[i] << 16 >> 16, a);
            assert.equal(words[i] >> 16, b);
            verified += 2;
        }
    }
} finally { P.releaseMemory(reader); }
assert.equal(verified, count);
assert(staleMismatches > 0);
for (const frame of [original, rotated]) {
    const [a,b,c,d] = F.readTile(matrix, frame, {row:0, column:0, rows:2, columns:2});
    assert.equal(a*d-b*c, 5); // rank >= 2. Two columns in each factor imply rank <= 2.
    const corner = F.readTile(matrix, frame, {row:n-2, column:n-2, rows:2, columns:2});
    assert.deepEqual([...corner], [-46,172,278,-120]);
}
// Full Wx, not a dense enumeration. Compare every exact output numerator
// with an oracle using only the source pairs and original input.
const result = await F.multiplyAsync(matrix, input, {pose:rotated, budgetMs:180000});
assert.equal(result.status, 'PASS');
assert.equal(result.visitedFactorWeights, count);
assert.equal(result.exactNumerators.length, n);
const u = BigInt(dot0), v = BigInt(dot1);
assert(u !== 0n && v !== 0n);
for (let row = 0; row < n; row++) {
    const [a,b] = pair(row);
    assert.equal(result.exactNumerators[row], BigInt(a)*u + BigInt(b)*v);
}
console.log(JSON.stringify({status:'PASS', node:process.version, side:n, rank:2,
    entries:n*n, factorBytes:stored, pages:pages.length, verifiedFactors:verified,
    rotatedCells:verified/2, staleMismatches, minor:5, cornerNumerator:-120,
    exactOutputCount:n, multiplyMs:Math.round(result.cpuMs), processPeakKiB:process.resourceUsage().maxRSS}));
