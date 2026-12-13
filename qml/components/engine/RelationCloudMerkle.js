/* Local content-addressed relation clouds. SHA-256 identifies retained records;
 * reconstruction requires the manifest AND every referenced content record.
 * Canonical sorted JSON follows domain_merkle.py; the hash input is explicitly
 * domain-separated as in gg_parallel_dag.py. Floats use exact LE bit strings.
 */
import {createModel, RATE_VALUES, TAU} from './RelationCloudMath.js';

const BUNDLE = 'gg.relation-cloud.bundle.v1';
const CONTENT = 'gg.relation-cloud.content.v1';
const MANIFEST = 'gg.relation-cloud.manifest.v1';
const MOTION_MANIFEST = 'gg.relation-cloud.manifest.v2';
const MOTION = 'gg.relation-cloud.motion.v1';
const DOMAIN = 'GG-RELATION-CLOUD-v1\0';
const LIMIT = 2 * 1024 * 1024;
const encoder = new TextEncoder();
const HASH = /^[0-9a-f]{64}$/;
const FIELDS = ['phases', 'rates', 'radii', 'heights', 'phaseSymbols', 'rateSymbols'];
const packCaches = new WeakMap();
const METRICS = ['contentRecords','uniqueContentRecords','deduplicatedContentRecords',
    'hashedRecords','reusedRecords','hashedBytes','reusedBytes','hashBatches',
    'cacheEntries','cacheSerializedBytes'];

function requireValue(ok, message) {
    if (!ok) throw new Error('Relation cloud: ' + message);
}
function integer(value, low, high, name) {
    requireValue(Number.isInteger(value) && value >= low && value <= high, name + ' invalid');
    return value;
}
function fields(record, expected) {
    requireValue(record && typeof record === 'object' && !Array.isArray(record)
        && Object.keys(record).sort().join('|') === [...expected].sort().join('|'), 'record fields invalid');
}
export function canonicalRecord(record) {
    if (record === null || typeof record === 'string' || typeof record === 'boolean') return JSON.stringify(record);
    if (typeof record === 'number') {
        requireValue(Number.isSafeInteger(record), 'canonical numbers must be safe integers');
        return JSON.stringify(record);
    }
    if (Array.isArray(record)) return '[' + record.map(canonicalRecord).join(',') + ']';
    requireValue(record && typeof record === 'object', 'canonical type invalid');
    return '{' + Object.keys(record).sort().map(key => JSON.stringify(key) + ':' + canonicalRecord(record[key])).join(',') + '}';
}
async function hashCanonical(canonical) {
    requireValue(globalThis.crypto && globalThis.crypto.subtle, 'WebCrypto SHA-256 unavailable');
    const bytes = encoder.encode(DOMAIN + canonical);
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), n => n.toString(16).padStart(2, '0')).join('');
}
export async function hashRecord(record) { return hashCanonical(canonicalRecord(record)); }
export function recordHashBytes(record) { return encoder.encode(DOMAIN + canonicalRecord(record)); }
export function createPackCache({maxEntries=64,maxBytes=2*1024*1024}={}) {
    integer(maxEntries,1,128,'cache entries');integer(maxBytes,1024,4*1024*1024,'cache bytes');
    const state={entries:new Map(),serializedBytes:0,maxEntries,maxBytes,generation:0};
    const cache=Object.freeze({
        status:()=>({entries:state.entries.size,serializedBytes:state.serializedBytes,maxEntries,maxBytes}),
        clear(){state.entries=new Map();state.serializedBytes=0;state.generation++;}
    });
    packCaches.set(cache,state);return cache;
}
function validMetrics(metrics) {
    if(metrics===null)return true;
    if(typeof metrics!=='object'||Array.isArray(metrics)||!Object.isExtensible(metrics)
        ||![Object.prototype,null].includes(Object.getPrototypeOf(metrics)))return false;
    return METRICS.every(key=>{
        const descriptor=Object.getOwnPropertyDescriptor(metrics,key);
        return !descriptor||(Object.hasOwn(descriptor,'value')&&descriptor.writable&&descriptor.configurable);
    });
}
function bytesOf(record) { return encoder.encode(canonicalRecord(record)).byteLength; }
function encodeArray(array, type) {
    const width = type === 'f32' ? 4 : type === 'u16' ? 2 : 1;
    const bytes = new Uint8Array(array.length * width), view = new DataView(bytes.buffer);
    for (let i = 0; i < array.length; i++) {
        if (type === 'f32') view.setFloat32(i * width, array[i], true);
        else if (type === 'u16') view.setUint16(i * width, array[i], true);
        else view.setUint8(i, array[i]);
    }
    return Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('');
}
function decodeArray(hex, type, length) {
    const width = type === 'f32' ? 4 : type === 'u16' ? 2 : 1;
    requireValue(typeof hex === 'string' && hex.length === length * width * 2
        && /^[0-9a-f]*$/.test(hex), 'typed-array bit string invalid');
    const bytes = new Uint8Array(length * width), view = new DataView(bytes.buffer);
    for (let i = 0; i < bytes.length; i++) bytes[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
    const array = type === 'f32' ? new Float32Array(length) : type === 'u16' ? new Uint16Array(length) : new Uint8Array(length);
    for (let i = 0; i < length; i++) array[i] = type === 'f32' ? view.getFloat32(i * width, true)
        : type === 'u16' ? view.getUint16(i * width, true) : view.getUint8(i);
    return array;
}
function validNumbers(array, low, high) {
    return Array.from(array).every(x => Number.isFinite(x) && x >= low && x <= high);
}
function validateContent(data, phaseBits) {
    const levels = 2 ** phaseBits;
    requireValue(validNumbers(data.radii, 0.01, 10) && validNumbers(data.heights, -10, 10), 'point geometry invalid');
    for (let i = 0; i < data.phases.length; i++) {
        requireValue(data.phaseSymbols[i] < levels && data.rateSymbols[i] < 4,
            'symbol outside public codebook');
        requireValue(data.phases[i] === Math.fround(data.phaseSymbols[i] * TAU / levels)
            && data.rates[i] === RATE_VALUES[data.rateSymbols[i]], 'symbols and phase/rate state disagree');
    }
}
function validatePose(center, frame, phase, rate) {
    requireValue(validNumbers(center, -10000, 10000) && validNumbers(frame, -1.00001, 1.00001)
        && validNumbers(phase, 0, Math.fround(TAU)) && validNumbers(rate, -4, 4), 'cloud reference invalid');
    const columns = [frame.subarray(0, 3), frame.subarray(3, 6), frame.subarray(6, 9)];
    const dot = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
    const cross = (a, b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
    requireValue(columns.every(c => Math.abs(dot(c, c)-1)<2e-6)
        && Math.abs(dot(columns[0], columns[1]))<2e-6
        && Math.abs(dot(columns[0], columns[2]))<2e-6
        && Math.abs(dot(columns[1], columns[2]))<2e-6
        && dot(cross(columns[0], columns[1]), columns[2])>0.999998,
        'cloud frame must be orthonormal and right handed');
}
function dimensions(record) {
    integer(record.clouds, 1, 16, 'cloud count');
    integer(record.pointsPerCloud, 8, 2048, 'points per cloud');
    integer(record.phaseBits, 2, 12, 'phase bits');
    integer(record.seed, 0, 0xffffffff, 'seed');
    requireValue(record.clouds * record.pointsPerCloud <= 8192, 'total point budget exceeded');
}

function motionRecord(motion, clouds) {
    fields(motion,['schema','centerCloud','spin','orbit']);
    requireValue(motion.schema===MOTION,'motion schema invalid');
    integer(motion.centerCloud,0,clouds-1,'motion center cloud');
    for (const name of ['spin','orbit'])
        requireValue(motion[name] instanceof Float32Array && motion[name].length===clouds*3
            && validNumbers(motion[name],-2,2),'motion '+name+' invalid');
    requireValue(motion.orbit.subarray(motion.centerCloud*3,motion.centerCloud*3+3)
        .every(value=>value===0),'central cloud orbit must be zero');
    return {schema:MOTION,centerCloud:motion.centerCloud,
        spin:encodeArray(motion.spin,'f32'),orbit:encodeArray(motion.orbit,'f32')};
}
function restoreMotion(record,clouds) {
    fields(record,['schema','centerCloud','spin','orbit']);
    const motion={schema:record.schema,centerCloud:record.centerCloud,
        spin:decodeArray(record.spin,'f32',clouds*3),orbit:decodeArray(record.orbit,'f32',clouds*3)};
    motionRecord(motion,clouds);
    return motion;
}

export async function packModel(model, {hashRecords=null,cache=null,metrics=null}={}) {
    requireValue(hashRecords===null||typeof hashRecords==='function', 'batch hash callback invalid');
    requireValue(cache===null||packCaches.has(cache),'pack cache capability invalid');
    requireValue(validMetrics(metrics),'pack metrics invalid');
    dimensions(model);
    requireValue(model.count === model.clouds * model.pointsPerCloud, 'model count mismatch');
    const {clouds,pointsPerCloud:n,phaseBits,seed}=model;
    const nodes = {}, instances = [], records=[];
    const state=cache===null?null:packCaches.get(cache),generation=state?.generation;
    const touched=new Map();
    const counters={contentRecords:clouds,uniqueContentRecords:0,deduplicatedContentRecords:0,
        hashedRecords:0,reusedRecords:0,hashedBytes:0,reusedBytes:0,hashBatches:0,
        cacheEntries:0,cacheSerializedBytes:0};
    async function hashes(values) {
        const unique=new Map(),keys=[];
        for(const value of values){
            const key=canonicalRecord(value);keys.push(key);
            if(!unique.has(key))unique.set(key,{key,value,inputBytes:encoder.encode(DOMAIN+key).byteLength,
                serializedBytes:encoder.encode(key).byteLength+64});
        }
        const misses=[];
        for(const item of unique.values()){
            const retained=state?.entries.get(item.key);
            if(retained){
                item.digest=retained.digest;counters.reusedRecords++;counters.reusedBytes+=item.inputBytes;
            }else misses.push(item);
        }
        if(misses.length){
            const expected=await Promise.all(misses.map(item=>hashCanonical(item.key)));
            let result=expected;
            if(hashRecords!==null){
                const inputs=misses.map(item=>Object.freeze(JSON.parse(JSON.stringify(item.value))));
                result=await hashRecords(Object.freeze(inputs));
                requireValue(Array.isArray(result)&&result.length===expected.length
                    &&result.every((hash,i)=>typeof hash==='string'&&HASH.test(hash)&&hash===expected[i]),
                    'batch SHA-256 mismatch');
            }
            for(let i=0;i<misses.length;i++)misses[i].digest=result[i];
            counters.hashedRecords+=misses.length;
            counters.hashedBytes+=misses.reduce((sum,item)=>sum+item.inputBytes,0);counters.hashBatches++;
        }
        for(const item of unique.values())touched.set(item.key,{digest:item.digest,serializedBytes:item.serializedBytes});
        return {digests:keys.map(key=>unique.get(key).digest),uniqueCount:unique.size};
    }
    for (const [name, type, length] of [
        ['phases',Float32Array,model.count],['rates',Float32Array,model.count],
        ['radii',Float32Array,model.count],['heights',Float32Array,model.count],
        ['phaseSymbols',Uint16Array,model.count],['rateSymbols',Uint8Array,model.count],
        ['centers',Float32Array,model.clouds*3],['frames',Float32Array,model.clouds*9],
        ['carrierPhases',Float32Array,model.clouds],['carrierRates',Float32Array,model.clouds]])
        requireValue(model[name] instanceof type && model[name].length === length, name + ' array invalid');
    // Motion is authenticated state, snapshotted before the first awaited hash.
    // Absence preserves every legacy v1 manifest byte and content address.
    const motion=model.motion===undefined?null:motionRecord(model.motion,clouds);
    // Snapshot all exact fields before awaiting a hashing backend. The backend
    // receives frozen records and cannot alter the material being addressed.
    for (let c = 0; c < clouds; c++) {
        const data = Object.fromEntries(FIELDS.map(name => [name, model[name].subarray(c*n, (c+1)*n)]));
        validateContent(data, model.phaseBits);
        const center = model.centers.subarray(c*3,c*3+3), frame = model.frames.subarray(c*9,c*9+9);
        const carrierPhase = model.carrierPhases.subarray(c,c+1), carrierRate = model.carrierRates.subarray(c,c+1);
        validatePose(center, frame, carrierPhase, carrierRate);
        const record = {schema:CONTENT, points:n, phaseBits:model.phaseBits,
            phases:encodeArray(data.phases,'f32'), rates:encodeArray(data.rates,'f32'),
            radii:encodeArray(data.radii,'f32'), heights:encodeArray(data.heights,'f32'),
            phaseSymbols:encodeArray(data.phaseSymbols,'u16'), rateSymbols:encodeArray(data.rateSymbols,'u8')};
        records.push(record);
        instances.push({content:'',center:encodeArray(center,'f32'),frame:encodeArray(frame,'f32'),
            carrierPhase:encodeArray(carrierPhase,'f32'),carrierRate:encodeArray(carrierRate,'f32')});
    }
    const contentHashes=await hashes(records),contents=contentHashes.digests;
    counters.uniqueContentRecords=contentHashes.uniqueCount;
    counters.deduplicatedContentRecords=clouds-contentHashes.uniqueCount;
    for(let c=0;c<clouds;c++) {
        const record=records[c],content=contents[c];
        if (Object.hasOwn(nodes,content)) requireValue(canonicalRecord(nodes[content])===canonicalRecord(record), 'hash collision');
        else nodes[content]=record;
        instances[c].content=content;
    }
    const manifest = {schema:motion?MOTION_MANIFEST:MANIFEST,clouds,pointsPerCloud:n,phaseBits,seed,instances};
    if(motion)manifest.motion=motion;
    const [root] = (await hashes([manifest])).digests;
    requireValue(!Object.hasOwn(nodes,root), 'manifest/content hash collision');
    const uniqueClouds = Object.keys(nodes).length;
    const contentBytes = Object.values(nodes).reduce((sum,record)=>sum+bytesOf(record),0);
    nodes[root] = manifest;
    const bundle = {schema:BUNDLE,root,nodes};
    const stats = {nodeCount:Object.keys(nodes).length,uniqueClouds,instances:clouds,
        contentBytes,manifestBytes:bytesOf(manifest),bundleBytes:0,root};
    bundle.stats=stats;
    for (let i=0;i<4;i++) stats.bundleBytes=encoder.encode(JSON.stringify(bundle)).byteLength;
    requireValue(stats.bundleBytes<=LIMIT, 'bundle byte budget exceeded');
    // Neither hits nor misses mutate retention before the complete bundle is
    // valid. Exact canonical keys make reuse independent of model revisions.
    // clear() during an awaited backend fences off this transaction's writes.
    let next=null,nextBytes=0;
    if(state&&state.generation===generation){
        next=new Map(state.entries);nextBytes=state.serializedBytes;
        for(const [key,item] of touched){
            if(item.serializedBytes>state.maxBytes)continue;
            if(next.has(key)){nextBytes-=next.get(key).serializedBytes;next.delete(key);}
            next.set(key,item);nextBytes+=item.serializedBytes;
            while(next.size>state.maxEntries||nextBytes>state.maxBytes){
                const oldest=next.keys().next().value;nextBytes-=next.get(oldest).serializedBytes;next.delete(oldest);
            }
        }
        counters.cacheEntries=next.size;counters.cacheSerializedBytes=nextBytes;
    }else if(state){
        counters.cacheEntries=state.entries.size;counters.cacheSerializedBytes=state.serializedBytes;
    }
    requireValue(validMetrics(metrics),'pack metrics invalid');
    if(metrics!==null)Object.assign(metrics,counters);
    if(next&&state.generation===generation){state.entries=next;state.serializedBytes=nextBytes;}
    return bundle;
}

export async function restoreModel(bundle) {
    requireValue(bundle && typeof bundle==='object', 'bundle missing');
    const wire=JSON.stringify(bundle);
    requireValue(typeof wire==='string' && encoder.encode(wire).byteLength<=LIMIT, 'bundle byte budget exceeded');
    fields(bundle, Object.hasOwn(bundle,'stats') ? ['schema','root','nodes','stats'] : ['schema','root','nodes']);
    requireValue(bundle.schema===BUNDLE && HASH.test(bundle.root), 'bundle identity invalid');
    requireValue(bundle.nodes && typeof bundle.nodes==='object' && !Array.isArray(bundle.nodes), 'node table invalid');
    const hashes=Object.keys(bundle.nodes);
    requireValue(hashes.length>=2 && hashes.length<=17 && hashes.every(h=>HASH.test(h)), 'node table bounds invalid');
    requireValue(Object.hasOwn(bundle.nodes,bundle.root), 'manifest missing');
    // Validate all identities before following any reference. Stats are diagnostic,
    // never trusted as validation, limits, or authenticated payload.
    for (const hash of hashes) requireValue(await hashRecord(bundle.nodes[hash])===hash, 'node hash mismatch');
    const manifest=bundle.nodes[bundle.root];
    requireValue(manifest && [MANIFEST,MOTION_MANIFEST].includes(manifest.schema),'manifest schema invalid');
    fields(manifest,['schema','clouds','pointsPerCloud','phaseBits','seed','instances',
        ...(manifest.schema===MOTION_MANIFEST?['motion']:[])]);
    dimensions(manifest);
    const motion=manifest.schema===MOTION_MANIFEST?restoreMotion(manifest.motion,manifest.clouds):null;
    requireValue(Array.isArray(manifest.instances) && manifest.instances.length===manifest.clouds,'instance list invalid');
    const model=createModel(manifest), n=manifest.pointsPerCloud, used=new Set([bundle.root]);
    for (let c=0;c<manifest.clouds;c++) {
        const instance=manifest.instances[c];
        fields(instance,['content','center','frame','carrierPhase','carrierRate']);
        requireValue(HASH.test(instance.content) && Object.hasOwn(bundle.nodes,instance.content),'cloud content missing');
        used.add(instance.content);
        const record=bundle.nodes[instance.content];
        fields(record,['schema','points','phaseBits',...FIELDS]);
        requireValue(record.schema===CONTENT && record.points===n && record.phaseBits===manifest.phaseBits,'content schema or dimensions invalid');
        const data=Object.fromEntries(FIELDS.map(name=>[name,decodeArray(record[name],name==='phaseSymbols'?'u16':name==='rateSymbols'?'u8':'f32',n)]));
        validateContent(data,manifest.phaseBits);
        const center=decodeArray(instance.center,'f32',3), frame=decodeArray(instance.frame,'f32',9);
        const phase=decodeArray(instance.carrierPhase,'f32',1), rate=decodeArray(instance.carrierRate,'f32',1);
        validatePose(center,frame,phase,rate);
        for (const name of FIELDS) model[name].set(data[name],c*n);
        model.centers.set(center,c*3);model.frames.set(frame,c*9);
        model.carrierPhases.set(phase,c);model.carrierRates.set(rate,c);
    }
    requireValue(used.size===hashes.length,'unreferenced node rejected');
    if(motion)model.motion=motion;
    return model;
}
