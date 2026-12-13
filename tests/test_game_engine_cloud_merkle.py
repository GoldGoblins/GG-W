"""Exercise actual local ES-module Merkle bundles, with no browser installation.

Fixture bytes remain in RAM; no runtime store, credentials or network is used.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
MODULE = PROJECT / 'qml/components/engine/RelationCloudMerkle.js'
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual cloud Merkle ES-module checks')
class RelationCloudMerkleTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {createHash, webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const source=readFileSync(process.argv[1], 'utf8');
const mathSource=readFileSync(process.argv[2], 'utf8');
const mathURL='data:text/javascript;base64,'+Buffer.from(mathSource).toString('base64');
const C=await import(mathURL);
const merkleSource=source.replace("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const M=await import('data:text/javascript;base64,'+Buffer.from(merkleSource).toString('base64'));
const clone=x=>JSON.parse(JSON.stringify(x));
""" + body
        result = subprocess.run(
            [NODE, '--input-type=module', '-e', script, str(MODULE), str(MODULE.with_name('RelationCloudMath.js'))],
            cwd=PROJECT, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-5000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_hash_matches_independent_sha256_and_canonical_key_order(self):
        self.run_js("""
const first={z:3,a:{schema:'literal',n:1},values:[0,1,2]};
const bytes='GG-RELATION-CLOUD-v1\\0'+ '{"a":{"n":1,"schema":"literal"},"values":[0,1,2],"z":3}';
const expected=createHash('sha256').update(bytes,'utf8').digest('hex');
assert.equal(await M.hashRecord(first),expected);
assert.equal(await M.hashRecord({values:[0,1,2],a:{n:1,schema:'literal'},z:3}),expected);
assert.throws(()=>M.canonicalRecord({x:NaN}));
assert.throws(()=>M.canonicalRecord({x:.25}));
""")

    def test_batch_backend_preserves_legacy_nodes_and_checks_each_digest(self):
        self.run_js("""
const model=C.createModel({clouds:4,pointsPerCloud:128,phaseBits:12,seed:193});
const normal=await M.packModel(model),batches=[];
const alternate=await M.packModel(model,{hashRecords:async records=>{
 assert.ok(Object.isFrozen(records));assert.ok(records.every(Object.isFrozen));
 batches.push(records.length);
 return records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
}});
assert.deepEqual(alternate,normal);assert.deepEqual(batches,[4,1]);
for(const wrong of [[],['0'.repeat(64)],null,new Array(4).fill('f'.repeat(64))])
 await assert.rejects(M.packModel(model,{hashRecords:async()=>wrong}),/batch SHA-256 mismatch/);
let calls=0;
await assert.rejects(M.packModel(model,{hashRecords:async records=>{
 calls++;const hashes=await Promise.all(records.map(M.hashRecord));
 if(calls===2)hashes[0]=(hashes[0][0]==='0'?'1':'0')+hashes[0].slice(1);
 return hashes;
}}),/batch SHA-256 mismatch/);
assert.equal(calls,2,'manifest hash is independently checked too');
""")

    def test_batch_callback_cannot_change_private_manifest_or_midflight_model_snapshot(self):
        self.run_js("""
const model=C.createModel({clouds:2,pointsPerCloud:16,phaseBits:6,seed:89});
const normal=await M.packModel(model);let calls=0;
const snapshot=await M.packModel(model,{hashRecords:async records=>{
 calls++;const output=await Promise.all(records.map(M.hashRecord));
 if(calls===1){model.seed=90;model.centers[0]+=5;C.editSymbol(model,0,(model.phaseSymbols[0]+1)%64,0);}
 if(calls===2)records[0].instances[0].content='0'.repeat(64);
 return output;
}});
assert.deepEqual(snapshot,normal,'hash backend only receives isolated copies of snapshotted fields');
assert.notEqual((await M.packModel(model)).root,normal.root);
assert.equal((await M.restoreModel(snapshot)).seed,89);
""")

    def test_exact_record_cache_skips_all_hashing_on_unchanged_warm_pack(self):
        self.run_js("""
const m=C.createModel({clouds:4,pointsPerCloud:32,phaseBits:6,seed:37}),cache=M.createPackCache();
const ordinary=await M.packModel(m),cold={},warm={},batches=[];let bytes=0;
const backend=async records=>{
 batches.push(records.length);
 return records.map(record=>{const input=M.recordHashBytes(record);bytes+=input.length;
  return createHash('sha256').update(input).digest('hex');});
};
const first=await M.packModel(m,{cache,metrics:cold,hashRecords:backend});
assert.deepEqual(first,ordinary);assert.deepEqual(batches,[4,1]);
assert.equal(cold.contentRecords,4);assert.equal(cold.uniqueContentRecords,4);
assert.equal(cold.deduplicatedContentRecords,0);assert.equal(cold.hashedRecords,5);
assert.equal(cold.reusedRecords,0);assert.equal(cold.hashBatches,2);assert.equal(cold.hashedBytes,bytes);
assert.equal(cold.cacheEntries,5);
const serialized=Object.values(first.nodes).reduce((sum,r)=>sum+Buffer.byteLength(M.canonicalRecord(r))+64,0);
assert.equal(cold.cacheSerializedBytes,serialized);assert.equal(cache.status().serializedBytes,serialized);
let digestCalls=0;const actualCrypto=Object.getOwnPropertyDescriptor(globalThis,'crypto');
Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest(){digestCalls++;throw Error('warm SHA must not run');}}}});
try{
 const next=await M.packModel(m,{cache,metrics:warm,hashRecords:async()=>{throw Error('warm GPU must not run');}});
 assert.deepEqual(next,first);assert.equal(digestCalls,0);
}finally{Object.defineProperty(globalThis,'crypto',actualCrypto);}
assert.equal(warm.hashedRecords,0);assert.equal(warm.reusedRecords,5);assert.equal(warm.hashBatches,0);
assert.equal(warm.hashedBytes,0);assert.equal(warm.reusedBytes,cold.hashedBytes);
assert.equal(warm.cacheSerializedBytes,cold.cacheSerializedBytes);
""")

    def test_duplicate_content_is_hashed_once_even_without_retention(self):
        self.run_js("""
const m=C.createModel({clouds:4,pointsPerCloud:16,phaseBits:6,seed:901});
for(const name of ['phases','rates','radii','heights','phaseSymbols','rateSymbols'])
 for(let c=1;c<4;c++)m[name].set(m[name].subarray(0,16),c*16);
const ordinary=await M.packModel(m),metrics={},batches=[];
const packed=await M.packModel(m,{metrics,hashRecords:async records=>{
 batches.push(records.length);return records.map(record=>createHash('sha256').update(M.recordHashBytes(record)).digest('hex'));
}});
assert.deepEqual(packed,ordinary);assert.deepEqual(batches,[1,1]);
assert.equal(metrics.contentRecords,4);assert.equal(metrics.uniqueContentRecords,1);
assert.equal(metrics.deduplicatedContentRecords,3);assert.equal(metrics.hashedRecords,2);
assert.equal(metrics.cacheEntries,0);assert.equal(metrics.cacheSerializedBytes,0);
const cache=M.createPackCache();await M.packModel(m,{cache});const warm={};
await M.packModel(m,{cache,metrics:warm,hashRecords:async()=>{throw Error('duplicate warm should reuse');}});
assert.equal(warm.reusedRecords,2);assert.equal(warm.hashedRecords,0);
""")

    def test_point_pose_and_reversal_reuse_only_identical_authenticated_records(self):
        self.run_js("""
const m=C.createModel({clouds:4,pointsPerCloud:32,phaseBits:6,seed:61}),cache=M.createPackCache();
const original=await M.packModel(m,{cache}),phase=m.phaseSymbols[7],rate=m.rateSymbols[7];
C.editSymbol(m,7,(phase+1)%64,rate);
let metrics={},batches=[];const backend=async records=>{
 batches.push(records.length);return records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
};
const changed=await M.packModel(m,{cache,metrics,hashRecords:backend});
assert.deepEqual(changed,await M.packModel(m));assert.notEqual(changed.root,original.root);
assert.equal(metrics.hashedRecords,2);assert.equal(metrics.reusedRecords,3);assert.deepEqual(batches,[1,1]);
m.centers[0]+=2;metrics={};batches=[];
const moved=await M.packModel(m,{cache,metrics,hashRecords:backend});
assert.notEqual(moved.root,changed.root);assert.equal(metrics.hashedRecords,1);
assert.equal(metrics.reusedRecords,4);assert.deepEqual(batches,[1]);
m.centers[0]-=2;metrics={};
assert.equal((await M.packModel(m,{cache,metrics,hashRecords:async()=>{throw Error('retained manifest should return');}})).root,changed.root);
assert.equal(metrics.hashedRecords,0);assert.equal(metrics.reusedRecords,5);
C.editSymbol(m,7,phase,rate);metrics={};
assert.equal((await M.packModel(m,{cache,metrics})).root,original.root);assert.equal(metrics.hashedRecords,0);
m.seed^=1;metrics={};await M.packModel(m,{cache,metrics});
assert.equal(metrics.hashedRecords,1);assert.equal(metrics.reusedRecords,4);
""")

    def test_cache_keys_distinguish_float32_negative_zero_and_custom_geometry_bits(self):
        self.run_js("""
const m=C.createModel({clouds:1,pointsPerCloud:16,phaseBits:6,seed:19}),cache=M.createPackCache();
C.editSymbol(m,0,0,m.rateSymbols[0]);
const original=await M.packModel(m,{cache});m.phases[0]=-0;let metrics={};
const negative=await M.packModel(m,{cache,metrics});
assert.notEqual(negative.root,original.root);assert.equal(metrics.hashedRecords,2);
assert.ok(Object.is((await M.restoreModel(negative)).phases[0],-0));
m.phases[0]=0;metrics={};assert.equal((await M.packModel(m,{cache,metrics})).root,original.root);
assert.equal(metrics.hashedRecords,0);
const radius=m.radii[0];m.radii[0]=Math.fround(radius+.000001);metrics={};
const custom=await M.packModel(m,{cache,metrics});assert.notEqual(custom.root,original.root);
assert.equal(metrics.hashedRecords,2);m.radii[0]=radius;metrics={};
assert.equal((await M.packModel(m,{cache,metrics})).root,original.root);assert.equal(metrics.hashedRecords,0);
""")

    def test_cache_lru_and_serialized_byte_limits_never_change_bundle_identity(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:16,phaseBits:6,seed:712}),cache=M.createPackCache({maxEntries:3});
const original=await M.packModel(m,{cache}),phase=m.phaseSymbols[0],rate=m.rateSymbols[0];
assert.equal(cache.status().entries,3);
C.editSymbol(m,0,(phase+1)%64,rate);await M.packModel(m,{cache});
let metrics={};await M.packModel(m,{cache,metrics});assert.equal(metrics.hashedRecords,0);
C.editSymbol(m,0,phase,rate);metrics={};
assert.deepEqual(await M.packModel(m,{cache,metrics}),original);
assert.equal(metrics.hashedRecords,2,'evicted former leaf and manifest are recomputed');
assert.equal(metrics.reusedRecords,1);assert.equal(cache.status().entries,3);
const single=C.createModel({clouds:1,pointsPerCloud:64}),tiny=M.createPackCache({maxEntries:128,maxBytes:1024});
const baseline=await M.packModel(single),cold={};await M.packModel(single,{cache:tiny,metrics:cold});
assert.equal(tiny.status().entries,1,'oversized content does not evict the cacheable manifest');
assert.ok(tiny.status().serializedBytes<=1024);
metrics={};assert.deepEqual(await M.packModel(single,{cache:tiny,metrics}),baseline);
assert.equal(metrics.hashedRecords,1);assert.equal(metrics.reusedRecords,1);
const one=M.createPackCache({maxEntries:1});await M.packModel(m,{cache:one});metrics={};
assert.deepEqual(await M.packModel(m,{cache:one,metrics}),original);
assert.equal(one.status().entries,1);assert.equal(metrics.hashedRecords,2);assert.equal(metrics.reusedRecords,1);
""")

    def test_failed_or_cleared_transactions_cannot_populate_verified_retention(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:16,phaseBits:6,seed:318}),cache=M.createPackCache();
const original=await M.packModel(m,{cache}),before=cache.status(),phase=m.phaseSymbols[0],rate=m.rateSymbols[0];
C.editSymbol(m,0,(phase+1)%64,rate);let calls=0;const metrics={sentinel:73};
await assert.rejects(M.packModel(m,{cache,metrics,hashRecords:async records=>{
 calls++;const hashes=records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
 if(calls===2)hashes[0]='0'.repeat(64);return hashes;
}}),/batch SHA-256 mismatch/);
assert.deepEqual(metrics,{sentinel:73});assert.deepEqual(cache.status(),before);
const retry={};await M.packModel(m,{cache,metrics:retry});assert.equal(retry.hashedRecords,2,'failed leaf must not have entered cache');
C.editSymbol(m,0,phase,rate);assert.equal((await M.packModel(m,{cache})).root,original.root);
cache.clear();calls=0;
await M.packModel(m,{cache,hashRecords:async records=>{
 calls++;if(calls===1)cache.clear();return records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
}});
assert.equal(calls,2);assert.equal(cache.status().entries,0,'clear fences in-flight cache writes');
const afterClear={};await M.packModel(m,{cache,metrics:afterClear});assert.equal(afterClear.hashedRecords,3);
""")

    def test_private_cache_capabilities_and_metrics_cannot_be_forged_or_poisoned(self):
        self.run_js("""
const m=C.createModel({clouds:1,pointsPerCloud:8}),cache=M.createPackCache();
assert.ok(Object.isFrozen(cache));assert.deepEqual(Object.keys(cache).sort(),['clear','status']);
const copy=cache.status();copy.entries=900;copy.serializedBytes=900;
assert.equal(cache.status().entries,0);assert.equal(cache.status().serializedBytes,0);
assert.throws(()=>{cache.status=()=>({entries:900});});
for(const fake of [{status:cache.status,clear:cache.clear},new Map(),Object.create(cache),new Proxy(cache,{})])
 await assert.rejects(M.packModel(m,{cache:fake}),/capability/);
for(const options of [{maxEntries:0},{maxEntries:129},{maxEntries:1.5},{maxBytes:1023},{maxBytes:4194305}])
 assert.throws(()=>M.createPackCache(options));
let calls=0;
await assert.rejects(M.packModel(m,{cache,metrics:Object.freeze({}),hashRecords:async()=>{calls++;}}),/metrics invalid/);
assert.equal(calls,0);const metrics={};
await assert.rejects(M.packModel(m,{cache,metrics,hashRecords:async records=>{
 Object.freeze(metrics);return records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
}}),/metrics invalid/);
assert.equal(cache.status().entries,0);
await M.packModel(m,{cache});cache.clear();assert.deepEqual(cache.status(),{entries:0,serializedBytes:0,maxEntries:64,maxBytes:2097152});
""")

    def test_full_roundtrip_preserves_every_typed_bit_and_readback(self):
        result = self.run_js("""
const model=C.createModel({clouds:8,pointsPerCloud:256,phaseBits:12,seed:919});
C.editSymbol(model,0,4095,3);C.editSymbol(model,model.count-1,0,0);
const bundle=await M.packModel(model), restored=await M.restoreModel(clone(bundle));
for(const [key,value] of Object.entries(model)) {
  if(ArrayBuffer.isView(value)) {
    assert.deepEqual(Buffer.from(restored[key].buffer),Buffer.from(value.buffer),key);
    assert.notEqual(restored[key].buffer,value.buffer,key);
  } else assert.equal(restored[key],value,key);
}
assert.equal(C.measureReadback(restored,{time:27}).bitErrors,0);
assert.equal((await M.packModel(restored)).root,bundle.root);
assert.equal(bundle.root.length,64);
assert.equal(bundle.stats.bundleBytes,Buffer.byteLength(JSON.stringify(bundle)));
assert.ok(bundle.stats.bundleBytes>bundle.root.length*100);
assert.equal(bundle.stats.instances,8);
console.log(JSON.stringify(bundle.stats));
""")
        self.assertEqual(result['nodeCount'], 9)
        self.assertGreater(result['contentBytes'], 2000)

    def test_literal_v1_identity_is_unchanged_by_motion_extension(self):
        self.run_js("""
// Golden address independently built by the literal Python wire fixture.
const m=C.createModel({clouds:1,pointsPerCloud:8,phaseBits:6,seed:17});
m.centers.fill(0);m.frames.set([1,0,0,0,1,0,0,0,1]);
m.carrierPhases.fill(0);m.carrierRates.fill(.12);m.radii.fill(.75);m.heights.fill(.1);
for(let i=0;i<8;i++)C.editSymbol(m,i,i,i%4);
const legacy=await M.packModel(m);
assert.equal(legacy.root,'b62628855f9684363e532c4cecd5dc9bb9a25c0793063c24b539a67f8ffb62d5');
assert.equal(legacy.nodes[legacy.root].schema,'gg.relation-cloud.manifest.v1');
assert.equal(Object.hasOwn(legacy.nodes[legacy.root],'motion'),false);
assert.equal(Object.hasOwn(await M.restoreModel(legacy),'motion'),false);
""")

    def test_motion_is_authenticated_and_roundtrips_exact_nonzero_time_geometry(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:256,phaseBits:12,seed:103,
 layout:'central',distribution:'volume'});
assert.ok(m.motion,'the central layout must own its motion state');
m.motion.spin[0]=-.37;m.motion.orbit[1]=.19;
const cache=M.createPackCache(),first=await M.packModel(m,{cache});
assert.equal(first.nodes[first.root].schema,'gg.relation-cloud.manifest.v2');
assert.equal(first.nodes[first.root].motion.schema,'gg.relation-cloud.motion.v1');
const restored=await M.restoreModel(clone(first));
assert.equal(restored.motion.centerCloud,m.motion.centerCloud);
for(const name of ['spin','orbit']){
 assert.deepEqual(Buffer.from(restored.motion[name].buffer),Buffer.from(m.motion[name].buffer));
 assert.notEqual(restored.motion[name].buffer,m.motion[name].buffer);
}
for(const time of [0,7.25,123,3599.5]){
 const a=C.positionsAt(m,time),b=C.positionsAt(restored,time);
 assert.deepEqual(Buffer.from(a.positions.buffer),Buffer.from(b.positions.buffer));
 assert.deepEqual(Buffer.from(a.references.buffer),Buffer.from(b.references.buffer));
 assert.equal(C.measureReadback(restored,{time}).bitErrors,0);
}
assert.equal((await M.packModel(restored)).root,first.root);
m.motion.spin[0]=-.31;const metrics={};
const edited=await M.packModel(m,{cache,metrics});
assert.notEqual(edited.root,first.root);assert.equal(metrics.hashedRecords,1);
assert.equal(metrics.reusedRecords,9);
assert.deepEqual(edited.nodes[edited.root].instances,first.nodes[first.root].instances);
""")

    def test_motion_validation_and_hash_snapshot_do_not_drop_or_normalize_state(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:16,phaseBits:6,layout:'central'});
const original=await M.packModel(m);let calls=0;
const snapshotted=await M.packModel(m,{hashRecords:async records=>{
 calls++;if(calls===1)m.motion.spin[0]=.91;
 return records.map(r=>createHash('sha256').update(M.recordHashBytes(r)).digest('hex'));
}});
assert.deepEqual(snapshotted,original,'motion is copied before awaited content hashing');
assert.notEqual((await M.packModel(m)).root,original.root);
const saved=m.motion;
for(const change of [x=>x.spin[0]=NaN,x=>x.orbit[0]=2.01,
 x=>x.orbit[x.centerCloud*3]=.1,x=>x.centerCloud=2,x=>x.spin=new Float32Array(2),
 x=>x.schema='unknown',x=>x.extra=1]){
 m.motion={schema:saved.schema,centerCloud:saved.centerCloud,
   spin:new Float32Array(saved.spin),orbit:new Float32Array(saved.orbit)};
 change(m.motion);await assert.rejects(M.packModel(m));
}
m.motion=saved;
for(const mutate of [x=>delete x.motion,x=>x.motion.extra=1,
 x=>x.motion.spin='0000',x=>{const k=x.motion.centerCloud*24;
  x.motion.orbit=x.motion.orbit.slice(0,k)+'0000803f'+x.motion.orbit.slice(k+8);},
 x=>x.schema='gg.relation-cloud.manifest.v1']){
 const bad=clone(original),manifest=bad.nodes[bad.root];mutate(manifest);
 delete bad.nodes[bad.root];bad.root=await M.hashRecord(manifest);bad.nodes[bad.root]=manifest;
 await assert.rejects(M.restoreModel(bad),'valid hashes cannot bypass motion schema validation');
}
""")

    def test_identical_contents_share_nodes_while_placement_and_edits_change_root(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:16,phaseBits:6,seed:123});
for(const key of ['phases','rates','radii','heights','phaseSymbols','rateSymbols'])
  m[key].set(m[key].subarray(0,16),16);
const first=await M.packModel(m);
assert.equal(first.stats.uniqueClouds,1);assert.equal(first.stats.nodeCount,2);
const refs=first.nodes[first.root].instances;
assert.equal(refs[0].content,refs[1].content);assert.notEqual(refs[0].center,refs[1].center);
m.centers[0]+=2;
const moved=await M.packModel(m);
assert.notEqual(first.root,moved.root);
assert.equal(moved.nodes[moved.root].instances[0].content,refs[0].content);
C.editSymbol(m,17,(m.phaseSymbols[17]+1)%64,m.rateSymbols[17]);
const changed=await M.packModel(m);
assert.equal(changed.stats.uniqueClouds,2);assert.notEqual(changed.root,moved.root);
assert.equal((await M.restoreModel(first)).centers[0],m.centers[0]-2);
""")

    def test_missing_tampered_extra_and_invalid_rehashed_nodes_are_rejected(self):
        self.run_js("""
const b=await M.packModel(C.createModel({clouds:2,pointsPerCloud:8}));
const child=b.nodes[b.root].instances[0].content;
const missing=clone(b);delete missing.nodes[child];
await assert.rejects(()=>M.restoreModel(missing),/missing/);
const tampered=clone(b);tampered.nodes[child].phases='ff'+tampered.nodes[child].phases.slice(2);
await assert.rejects(()=>M.restoreModel(tampered),/hash mismatch/);
const extra=clone(b);const record={schema:'unreferenced'};extra.nodes[await M.hashRecord(record)]=record;
await assert.rejects(()=>M.restoreModel(extra),/unreferenced/);
const bad=clone(b);let leaf=bad.nodes[child];leaf.rates='00000000'+leaf.rates.slice(8);
const wrongHash=await M.hashRecord(leaf);delete bad.nodes[child];bad.nodes[wrongHash]=leaf;
const manifest=bad.nodes[bad.root];manifest.instances[0].content=wrongHash;
delete bad.nodes[bad.root];bad.root=await M.hashRecord(manifest);bad.nodes[bad.root]=manifest;
await assert.rejects(()=>M.restoreModel(bad),/disagree/);
const onlyRoot={schema:b.schema,root:b.root,nodes:{}};
await assert.rejects(()=>M.restoreModel(onlyRoot));
""")

    def test_bounds_and_degenerate_frames_reject_before_returning_a_model(self):
        self.run_js("""
const m=C.createModel({clouds:1,pointsPerCloud:8});
m.frames.fill(0);
await assert.rejects(()=>M.packModel(m),/orthonormal/);
const large={schema:'gg.relation-cloud.bundle.v1',root:'a'.repeat(64),nodes:{},padding:'x'.repeat(2*1024*1024)};
await assert.rejects(()=>M.restoreModel(large),/byte budget/);
const n=C.createModel({clouds:1,pointsPerCloud:8});n.radii[0]=NaN;
await assert.rejects(()=>M.packModel(n),/geometry/);
const count=C.createModel();count.count++;
await assert.rejects(()=>M.packModel(count),/count mismatch/);
const malformed=await M.packModel(C.createModel({clouds:1,pointsPerCloud:8}));
malformed.stats={bundleBytes:1,nodeCount:0};
// Diagnostic stats cannot authorize a larger or invalid payload.
assert.equal((await M.restoreModel(malformed)).count,8);
""")


if __name__ == '__main__':
    unittest.main()
