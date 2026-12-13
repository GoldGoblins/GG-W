/* Lossless archive for v1 cloud contents and versioned motion manifests.
 * Packed symbols and a versioned shell recipe reconstruct the SAME v1 content
 * records and Merkle root. Custom geometry keeps its exact Float32 bytes.
 * This reduces archive serialization, not arbitrary entropy or working RAM.
 */
import {TAU, RATE_VALUES} from './RelationCloudMath.js';
import {restoreModel, hashRecord} from './RelationCloudMerkle.js';

const ARCHIVE='gg.relation-cloud.archive.v1', RECIPE='gg.relation-cloud.recipe.v1';
const SHELL='gg.relation-cloud.shell.v1', RAW='gg.relation-cloud.geometry.f32.v1';
const CONTENT='gg.relation-cloud.content.v1', MANIFEST='gg.relation-cloud.manifest.v1';
const MOTION_MANIFEST='gg.relation-cloud.manifest.v2';
const LIMIT=2*1024*1024, HASH=/^[0-9a-f]{64}$/, HEX=/^[0-9a-f]*$/;
const encoder=new TextEncoder();

function requireValue(ok,message) { if(!ok)throw new Error('Relation cloud archive: '+message); }
function fields(record,names) {
    requireValue(record && typeof record==='object' && !Array.isArray(record)
        && Object.keys(record).sort().join('|')===[...names].sort().join('|'),'record fields invalid');
}
function integer(value,low,high,name) {
    requireValue(Number.isInteger(value)&&value>=low&&value<=high,name+' invalid');return value;
}
function cloneBounded(value) {
    const text=JSON.stringify(value);
    requireValue(typeof text==='string' && encoder.encode(text).byteLength<=LIMIT,'byte budget exceeded');
    return JSON.parse(text);
}
function bytesFromHex(hex,length) {
    requireValue(typeof hex==='string'&&hex.length===length*2&&HEX.test(hex),'hex bytes invalid');
    return Uint8Array.from({length},(_,i)=>parseInt(hex.slice(i*2,i*2+2),16));
}
function hexFromBytes(bytes) { return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join(''); }
function encodeArray(values,type) {
    const width=type==='f32'?4:type==='u16'?2:1,bytes=new Uint8Array(values.length*width);
    const view=new DataView(bytes.buffer);
    for(let i=0;i<values.length;i++) {
        if(type==='f32')view.setFloat32(i*4,values[i],true);
        else if(type==='u16')view.setUint16(i*2,values[i],true);
        else view.setUint8(i,values[i]);
    }
    return hexFromBytes(bytes);
}
function shellGeometry(points) {
    const radii=new Float32Array(points),heights=new Float32Array(points);
    for(let j=0;j<points;j++) {
        // Frozen v1 formula and Float32 rounding order from createModel.
        const latitude=(2*(j+.5)/points-1)*.84, shell=.78+(j%3)*.11;
        heights[j]=shell*latitude;
        radii[j]=shell*Math.sqrt(1-latitude*latitude);
    }
    return {radii:encodeArray(radii,'f32'),heights:encodeArray(heights,'f32')};
}
function packedSymbols(record) {
    const points=record.points,b=record.phaseBits+2;
    const phases=new DataView(bytesFromHex(record.phaseSymbols,points*2).buffer);
    const rates=bytesFromHex(record.rateSymbols,points),bytes=new Uint8Array(Math.ceil(points*b/8));
    for(let i=0;i<points;i++) {
        const value=phases.getUint16(i*2,true)+rates[i]*(2**record.phaseBits);
        for(let k=0;k<b;k++)bytes[(i*b+k)>>>3]|=((value>>>k)&1)<<((i*b+k)&7);
    }
    return hexFromBytes(bytes);
}
function contentRecipe(record) {
    const expected=shellGeometry(record.points);
    const geometry=record.radii===expected.radii&&record.heights===expected.heights
        ? {schema:SHELL} : {schema:RAW,radii:record.radii,heights:record.heights};
    return {schema:RECIPE,points:record.points,phaseBits:record.phaseBits,
        symbols:packedSymbols(record),geometry};
}

export async function compactBundle(bundle) {
    const retained=cloneBounded(bundle);
    // Validate every original content, pose and identity before applying a
    // recipe. Never regenerate custom geometry merely because it looks close.
    await restoreModel(retained);
    const nodes={};
    for(const [address,record] of Object.entries(retained.nodes)) {
        if(address===retained.root) { nodes[address]=record;continue; }
        const recipe=contentRecipe(record);
        // Legacy v1 accepts exact Float32 exceptions such as phase -0 for
        // symbol0. A normal codebook reconstruction yields +0 instead. Keep
        // the complete original record whenever reconstruction changes ANY
        // authenticated bit, even if the numeric values compare equal.
        nodes[address]=await hashRecord(expandedContent(recipe))===address?recipe:record;
    }
    const archive={schema:ARCHIVE,root:retained.root,nodes};
    return cloneBounded(archive);
}

function expandedContent(recipe) {
    fields(recipe,['schema','points','phaseBits','symbols','geometry']);
    requireValue(recipe.schema===RECIPE,'recipe schema invalid');
    const points=integer(recipe.points,8,2048,'points'),bits=integer(recipe.phaseBits,2,12,'phase bits');
    const b=bits+2,levels=2**bits,packed=bytesFromHex(recipe.symbols,Math.ceil(points*b/8));
    const used=points*b%8;
    requireValue(!used || (packed[packed.length-1]>>>used)===0,'nonzero unused symbol bits');
    const phases=new Float32Array(points),rates=new Float32Array(points);
    const phaseSymbols=new Uint16Array(points),rateSymbols=new Uint8Array(points);
    for(let i=0;i<points;i++) {
        let value=0;
        for(let k=0;k<b;k++)value|=((packed[(i*b+k)>>>3]>>>((i*b+k)&7))&1)<<k;
        const phase=value%levels,rate=Math.floor(value/levels);
        phaseSymbols[i]=phase;rateSymbols[i]=rate;
        phases[i]=phase*TAU/levels;rates[i]=RATE_VALUES[rate];
    }
    const geometry=recipe.geometry;
    let coordinates;
    if(geometry?.schema===SHELL) {
        fields(geometry,['schema']);coordinates=shellGeometry(points);
    } else {
        fields(geometry,['schema','radii','heights']);requireValue(geometry.schema===RAW,'geometry schema invalid');
        bytesFromHex(geometry.radii,points*4);bytesFromHex(geometry.heights,points*4);
        coordinates={radii:geometry.radii,heights:geometry.heights};
    }
    return {schema:CONTENT,points,phaseBits:bits,
        phases:encodeArray(phases,'f32'),rates:encodeArray(rates,'f32'),...coordinates,
        phaseSymbols:encodeArray(phaseSymbols,'u16'),rateSymbols:encodeArray(rateSymbols,'u8')};
}

export async function expandArchive(archive) {
    const retained=cloneBounded(archive);
    fields(retained,['schema','root','nodes']);
    requireValue(retained.schema===ARCHIVE&&HASH.test(retained.root),'archive identity invalid');
    const source=retained.nodes;
    requireValue(source&&typeof source==='object'&&!Array.isArray(source),'node table invalid');
    const hashes=Object.keys(source);
    requireValue(hashes.length>=2&&hashes.length<=17&&hashes.every(h=>HASH.test(h)),'node budget invalid');
    requireValue(Object.hasOwn(source,retained.root),'manifest missing');
    const manifest=source[retained.root];
    requireValue(manifest&&[MANIFEST,MOTION_MANIFEST].includes(manifest.schema),'manifest schema invalid');
    fields(manifest,['schema','clouds','pointsPerCloud','phaseBits','seed','instances',
        ...(manifest.schema===MOTION_MANIFEST?['motion']:[])]);
    integer(manifest.clouds,1,16,'clouds');integer(manifest.pointsPerCloud,8,2048,'points per cloud');
    integer(manifest.phaseBits,2,12,'phase bits');integer(manifest.seed,0,0xffffffff,'seed');
    requireValue(manifest.clouds*manifest.pointsPerCloud<=8192,'point budget exceeded');
    requireValue(Array.isArray(manifest.instances)&&manifest.instances.length===manifest.clouds,'instances invalid');
    const used=new Set([retained.root]);
    for(const instance of manifest.instances) {
        fields(instance,['content','center','frame','carrierPhase','carrierRate']);
        requireValue(HASH.test(instance.content)&&instance.content!==retained.root
            &&Object.hasOwn(source,instance.content),'content missing');
        const recipe=source[instance.content];
        requireValue(recipe?.points===manifest.pointsPerCloud&&recipe?.phaseBits===manifest.phaseBits,
            'recipe dimensions invalid');used.add(instance.content);
    }
    requireValue(used.size===hashes.length,'unreferenced node rejected');
    requireValue(await hashRecord(manifest)===retained.root,'manifest hash mismatch');
    const nodes={[retained.root]:manifest};
    for(const address of hashes)if(address!==retained.root) {
        const node=source[address];
        // Full v1 content is a lossless escape hatch for valid legacy Float32
        // representations that the ordinary recipe cannot reproduce exactly.
        // Final restoreModel applies the original strict content validation.
        const content=node?.schema===CONTENT?node:expandedContent(node);
        requireValue(await hashRecord(content)===address,'reconstructed content hash mismatch');
        nodes[address]=content;
    }
    const bundle=cloneBounded({schema:'gg.relation-cloud.bundle.v1',root:retained.root,nodes});
    await restoreModel(bundle);
    return bundle;
}
