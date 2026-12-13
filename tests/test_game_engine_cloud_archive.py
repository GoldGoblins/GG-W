"""Lossless recipe archives retain actual v1 identities and arbitrary payloads.

Installed Node executes real browser modules. All candidate archives and model
fixtures remain in RAM; no SDK, profile or screenshot copies are retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
MODULE=PROJECT/'qml/components/engine/RelationCloudArchive.js'
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual cloud archive checks')
class RelationCloudArchiveTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const root=process.argv[1];
const url=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
const mathURL=url(readFileSync(root+'/RelationCloudMath.js','utf8'));
const merkleURL=url(readFileSync(root+'/RelationCloudMerkle.js','utf8')
  .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL)));
const archiveURL=url(readFileSync(root+'/RelationCloudArchive.js','utf8')
  .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL))
  .replaceAll("'./RelationCloudMerkle.js'",JSON.stringify(merkleURL)));
const C=await import(mathURL),M=await import(merkleURL),A=await import(archiveURL);
const copy=x=>JSON.parse(JSON.stringify(x));
const bytes=x=>Buffer.byteLength(JSON.stringify(x));
const exact=m=>Object.fromEntries(Object.entries(m).filter(([k,v])=>ArrayBuffer.isView(v))
  .map(([k,v])=>[k,Buffer.from(v.buffer).toString('hex')]));
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',script,str(MODULE.parent)],
            cwd=PROJECT,capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_exact_v1_root_and_all_model_bits_survive_every_phase_width(self):
        self.run_js("""
for(let phaseBits=2;phaseBits<=12;phaseBits++) {
  const m=C.createModel({clouds:4,pointsPerCloud:129,phaseBits,seed:123});
  C.editSymbol(m,0,2**phaseBits-1,3);C.editSymbol(m,m.count-1,0,0);
  const original=await M.packModel(m),a=await A.compactBundle(original);
  assert.equal(a.root,original.root);assert.equal(a.schema,'gg.relation-cloud.archive.v1');
  const expanded=await A.expandArchive(copy(a)),restored=await M.restoreModel(expanded);
  assert.equal(expanded.root,original.root);assert.deepEqual(expanded.nodes,original.nodes);
  assert.deepEqual(exact(restored),exact(m));
  assert.equal(C.measureReadback(restored,{time:27.5}).bitErrors,0);
  assert.equal((await M.packModel(restored)).root,original.root);
}
""")

    def test_actual_payload_and_merkle_sharing_survive_compaction(self):
        result=self.run_js("""
const dataSource=readFileSync(root+'/RelationCloudData.js','utf8')
  .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const D=await import(url(dataSource));
const m=C.createModel({clouds:4,pointsPerCloud:256,phaseBits:6,seed:42});
const payload=Uint8Array.from({length:244},(_,i)=>(i*31+17)&255);
for(let c=0;c<4;c++)D.writePayload(m,c,payload);
const full=await M.packModel(m),archive=await A.compactBundle(full);
assert.equal(full.stats.uniqueClouds,1);
assert.equal(Object.keys(archive.nodes).length,2);
const expanded=await A.expandArchive(archive),restored=await M.restoreModel(expanded);
assert.deepEqual(D.readPayload(restored,3,{time:19}).bytes,payload);
assert.ok(bytes(archive)<bytes(full)/4);
console.log(JSON.stringify({fullBytes:bytes(full),archiveBytes:bytes(archive),rootRetained:expanded.root===full.root}));
""")
        self.assertTrue(result['rootRetained'])

    def test_motion_manifest_and_volume_geometry_survive_compact_reconstruction(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:256,phaseBits:6,seed:302,
 layout:'central',distribution:'volume'});
m.motion.spin[0]=-.17;m.motion.orbit[2]=.23;
const full=await M.packModel(m),a=await A.compactBundle(full);
assert.equal(a.schema,'gg.relation-cloud.archive.v1');
assert.equal(a.nodes[a.root].schema,'gg.relation-cloud.manifest.v2');
assert.deepEqual(a.nodes[a.root],full.nodes[full.root]);
for(const [address,record] of Object.entries(a.nodes))if(address!==a.root)
 assert.equal(record.geometry.schema,'gg.relation-cloud.geometry.f32.v1');
const expanded=await A.expandArchive(copy(a)),restored=await M.restoreModel(expanded);
assert.deepEqual(expanded.nodes,full.nodes);assert.deepEqual(exact(restored),exact(m));
for(const key of ['spin','orbit'])
 assert.deepEqual(Buffer.from(restored.motion[key].buffer),Buffer.from(m.motion[key].buffer));
for(const time of [0,19,3599.5]){
 assert.deepEqual(C.positionsAt(restored,time).positions,C.positionsAt(m,time).positions);
 assert.deepEqual(C.positionsAt(restored,time).references,C.positionsAt(m,time).references);
 assert.equal(C.measureReadback(restored,{time}).bitErrors,0);
}
const bad=copy(a),manifest=bad.nodes[bad.root];delete manifest.motion;
delete bad.nodes[bad.root];bad.root=await M.hashRecord(manifest);bad.nodes[bad.root]=manifest;
await assert.rejects(A.expandArchive(bad));
""")

    def test_default_geometry_recipe_is_exact_and_custom_geometry_falls_back(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:32,phaseBits:6});
const defaultFull=await M.packModel(m),base=await A.compactBundle(defaultFull);
for(const [hash,node] of Object.entries(base.nodes))if(hash!==base.root)
  assert.deepEqual(node.geometry,{schema:'gg.relation-cloud.shell.v1'});
// Even one Float32 ULP change must be retained, not rounded back to a template.
const words=new Uint32Array(m.radii.buffer);words[0]+=1;
m.heights[32]=Math.fround(-.123);
const customFull=await M.packModel(m),custom=await A.compactBundle(customFull);
for(const [hash,node] of Object.entries(custom.nodes))if(hash!==custom.root) {
  assert.equal(node.geometry.schema,'gg.relation-cloud.geometry.f32.v1');
  assert.equal(node.geometry.radii,customFull.nodes[hash].radii);
  assert.equal(node.geometry.heights,customFull.nodes[hash].heights);
}
const rebuilt=await M.restoreModel(await A.expandArchive(custom));
assert.deepEqual(exact(rebuilt),exact(m));
""")

    def test_legacy_negative_zero_phase_uses_full_content_fallback_exactly(self):
        self.run_js("""
const dataSource=readFileSync(root+'/RelationCloudData.js','utf8')
  .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const D=await import(url(dataSource));
const m=C.createModel({clouds:2,pointsPerCloud:32,phaseBits:6,seed:42});
const payload=new TextEncoder().encode('negative zero');D.writePayload(m,0,payload);
// Point5 is a zero high-length byte inside the actual GGC1 frame. v1 accepts
// phase -0 because numerical equality holds, but its Float32 bits must survive.
assert.equal(m.phaseSymbols[5],0);m.phases[5]=-0;
assert.ok(Object.is(m.phases[5],-0));
const full=await M.packModel(m),archive=await A.compactBundle(full);
const manifest=full.nodes[full.root],special=manifest.instances[0].content;
assert.equal(archive.nodes[special].schema,'gg.relation-cloud.content.v1');
assert.deepEqual(archive.nodes[special],full.nodes[special]);
assert.equal(archive.nodes[manifest.instances[1].content].schema,'gg.relation-cloud.recipe.v1');
const expanded=await A.expandArchive(archive),restored=await M.restoreModel(expanded);
assert.equal(expanded.root,full.root);assert.deepEqual(expanded.nodes,full.nodes);
assert.deepEqual(exact(restored),exact(m));assert.ok(Object.is(restored.phases[5],-0));
assert.deepEqual(D.readPayload(restored,0,{time:3}).bytes,payload);
""")

    def test_packed_symbol_bytes_match_independent_big_integer_and_reject_padding(self):
        self.run_js("""
const m=C.createModel({clouds:1,pointsPerCloud:23,phaseBits:3,seed:9});
const full=await M.packModel(m),a=await A.compactBundle(full);
const h=Object.keys(a.nodes).find(h=>h!==a.root),record=a.nodes[h];
let whole=0n;
for(let i=m.count-1;i>=0;i--)whole=whole*32n+BigInt(m.phaseSymbols[i]+m.rateSymbols[i]*8);
const expected=whole.toString(16).padStart(Math.ceil(23*5/8)*2,'0')
  .match(/../g).reverse().join('');
assert.equal(record.symbols,expected);
const bad=copy(a),hex=bad.nodes[h].symbols;
const last=parseInt(hex.slice(-2),16)|0x80;
bad.nodes[h].symbols=hex.slice(0,-2)+last.toString(16).padStart(2,'0');
await assert.rejects(A.expandArchive(bad),/unused symbol bits/);
""")

    def test_tampered_missing_extra_and_malformed_records_are_rejected(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:32,phaseBits:6}),full=await M.packModel(m);
const a=await A.compactBundle(full),h=Object.keys(a.nodes).find(h=>h!==a.root);
const changed=copy(a);changed.nodes[h].symbols='00'+changed.nodes[h].symbols.slice(2);
await assert.rejects(A.expandArchive(changed),/hash mismatch/);
const absent=copy(a);delete absent.nodes[h];await assert.rejects(A.expandArchive(absent),/content missing/);
const extra=copy(a);extra.nodes['a'.repeat(64)]=extra.nodes[h];
await assert.rejects(A.expandArchive(extra),/unreferenced/);
for(const mutate of [x=>x.foo=1,x=>x.nodes[h].geometry.foo=1,
 x=>x.nodes[h].points=2049,x=>x.nodes[h].phaseBits=1,
 x=>x.nodes[h].symbols+='00',x=>x.nodes[h].symbols=x.nodes[h].symbols.toUpperCase(),
 x=>x.nodes[h].geometry={schema:'unknown'}]) {
  const bad=copy(a);mutate(bad);await assert.rejects(A.expandArchive(bad));
}
const brokenFull=copy(full);brokenFull.nodes[h].phases='00'+brokenFull.nodes[h].phases.slice(2);
await assert.rejects(A.compactBundle(brokenFull));
await assert.rejects(A.expandArchive({schema:'gg.relation-cloud.archive.v1',root:a.root,nodes:a.nodes,
  excessive:'x'.repeat(2*1024*1024)}),/byte budget/);
""")


if __name__=='__main__':
    unittest.main()
