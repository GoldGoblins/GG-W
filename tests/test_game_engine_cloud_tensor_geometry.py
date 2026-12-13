"""One-sphere sparse matrices, exact halves, bounded transactions and ownership."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as T from './qml/components/engine/RelationCloudTensorGeometry.js';
const plain=m=>JSON.stringify(m,(_,v)=>v instanceof Float32Array?Array.from(v):v);
function pose(angle=0){
 const centers=new Float32Array(27),frames=new Float32Array(81),c=Math.cos(angle),s=Math.sin(angle),t=1-c,
  x=1/Math.sqrt(14),y=2/Math.sqrt(14),z=3/Math.sqrt(14);
 for(let i=0;i<9;i++){
  centers.set([Math.sin(i)*3,Math.cos(i)*2,(i-4)/2],i*3);
  frames.set([x*x*t+c,y*x*t+z*s,z*x*t-y*s,x*y*t-z*s,y*y*t+c,z*y*t+x*s,
   x*z*t+y*s,y*z*t-x*s,z*z*t+c],i*9);
 }
 return {centers,frames};
}
const one=(row,column)=>({row,column,rows:1,columns:1});
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudTensorGeometryTests(unittest.TestCase):
    def test_batch_operand_reads_share_only_this_observation_and_keep_high_halfwords_exact(self):
        self.run_js(r"""
const m=T.createMatrix({rows:12000,columns:12000,cloud:7}),shared=pose(.71),h=P.prepareMemory(m.memory,shared),last=m.memory.byteLength-4;
try{
 P.write32(h,0,0xfacebeef);P.write32(h,last,0x1234fedc);
 const addresses=Uint32Array.of(0,2,last,last+2,0,4096),a=P.read16Batch(h,addresses);
 assert.deepEqual(a,Uint16Array.of(0xbeef,0xface,0xfedc,0x1234,0xbeef,0));
 P.write16(h,0,0x4321);assert.equal(P.read16Batch(h,addresses)[0],0x4321);assert.equal(a[0],0xbeef);
 assert.equal(P.read16Batch(h,new Uint32Array(0)).length,0);
 assert.throws(()=>P.read16Batch(h,Uint32Array.of(1)),/PAGED_ALIGNMENT_INVALID/);
 assert.throws(()=>P.read16Batch(h,Uint32Array.of(m.memory.byteLength)),/PAGED_ADDRESS_INVALID/);
 assert.throws(()=>P.read16Batch(h,new Uint32Array(new SharedArrayBuffer(4))),/PAGED_BATCH_INVALID/);
 assert.throws(()=>P.read16Batch(h,new Uint32Array(65537)),/PAGED_BATCH_INVALID/);
 shared.frames[0]+=.001;assert.throws(()=>P.read16Batch(h,addresses),/PAGED_POSE_STALE/);
}finally{P.releaseMemory(h);}
assert.throws(()=>P.read16Batch(h,new Uint32Array(0)),/PAGED_HANDLE_INVALID/);
""")

    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=128','--input-type=module','-e',HARNESS+source],
                cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=40)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())
        return result.stdout

    def test_144_million_independent_addresses_reserve_no_pages_and_use_one_sphere(self):
        self.run_js(r"""
const shared=pose(.83),m=T.createMatrix({rows:12000,columns:12000,cloud:7}),s=T.stats(m);
assert.equal(s.reservedWeights,144000000);assert.equal(s.byteLength,288000000);
assert.equal(s.allocatedPages,0);assert.equal(s.coordinateBytes,0);
assert.deepEqual(T.readTile(m,shared,one(11999,11999)),new Int16Array([0]));
let n=T.writeTile(m,shared,one(11999,11999),new Int16Array([-32768]));
n=T.writeTile(n,shared,one(0,0),new Int16Array([32767]));
n=T.writeTile(n,shared,one(8192,8192),new Int16Array([-765]));
assert.equal(T.stats(n).allocatedPages,3);assert.equal(T.stats(n).coordinateBytes,12288);
assert(n.memory.pages.every(page=>page.cells instanceof Uint32Array&&page.cells.length===1024&&!Object.hasOwn(page,'positions')));
for(const [row,column,value] of [[0,0,32767],[8192,8192,-765],[11999,11999,-32768]])
 assert.deepEqual(T.readTile(n,shared,one(row,column)),new Int16Array([value]));
assert.equal(m.memory.pages.length,0);assert.equal(T.validateMatrix(n,{pose:shared}),n);
const sample=P.sample(n.memory,{limit:37,pose:shared});assert(sample.clouds.every(x=>x===7));
assert(sample.addresses.some(address=>address>0xffff));
""")

    def test_halfwords_cross_page_rows_and_preserve_signed_neighbours(self):
        self.run_js(r"""
const shared=pose(1.7),m=T.createMatrix({rows:4,columns:2051,cloud:3}),tile={row:1,column:2044,rows:2,columns:7},
 values=Int16Array.from([0,1,-1,32767,-32768,1234,-2345,44,-55,66,-77,88,-99,111]);
let n=T.writeTile(m,shared,tile,values);assert.deepEqual(T.readTile(n,shared,tile),values);
assert.deepEqual(T.readTile(n,shared,one(1,2043)),new Int16Array([0]));
assert.deepEqual(T.readTile(n,shared,one(3,0)),new Int16Array([0]));
n=T.writeTile(n,shared,one(0,0),new Int16Array([-1]));
n=T.writeTile(n,shared,one(0,1),new Int16Array([-32768]));
assert.deepEqual(T.readTile(n,shared,{row:0,column:0,rows:1,columns:3}),new Int16Array([-1,-32768,0]));
const h=P.prepareMemory(n.memory,shared);assert.equal(P.read32(h,0),0x8000ffff);
P.write16(h,0,123);assert.equal(P.read16(h,2),32768);P.releaseMemory(h);
assert.deepEqual(T.readTile(n,pose(.22),tile),values);
""")

    def test_packed_geometric_cells_match_independent_salted_indices_and_fresh_world_positions(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:288000000,fixedCloud:6}),shared=pose(.63),h=P.prepareMemory(memory,shared);
function salt(word,axis){
 const mask=0xffffffffn;let x=(BigInt(word)+BigInt(axis+1)*0x9e3779b1n)&mask;
 x^=x>>16n;x=x*0x7feb352dn&mask;x^=x>>15n;x=x*0x846ca68bn&mask;x^=x>>16n;
 return Number(x&BigInt(axis===2?1023:2047));
}
const vectors=[[0,0x12345678],[1024,0xffffffff],[71999999,0x80000000]];
for(const [word,value] of vectors){
 P.write32(h,word*4,value);const q=[((value&2047)+salt(word,0))&2047,
  (((value>>>11)&2047)+salt(word,1))&2047,((value>>>22)+salt(word,2))&1023],
  packed=(q[0]|q[1]<<11|q[2]<<22)>>>0,page=memory.pages.find(p=>p.index===Math.floor(word/1024));
 assert.equal(page.cells[word%1024],packed);assert.notEqual(packed,value);assert.equal(P.read32(h,word*4),value);
}
P.releaseMemory(h);
const copy=P.cloneMemory(memory),a=P.sample(copy,{limit:2048,pose:shared}),b=P.sample(copy,{limit:2048,pose:pose(1.71)});
assert.notDeepEqual(a.positions,b.positions);assert(a.clouds.every(x=>x===6)&&b.clouds.every(x=>x===6));
assert.equal(P.stats(copy).coordinateBytes,3*4096);
const handle=P.prepareMemory(copy,pose(1.71));for(const [word,value] of vectors)assert.equal(P.read32(handle,word*4),value);
P.releaseMemory(handle);
""")

    def test_odd_matrix_padding_and_corrupt_shape_pages_or_halfword_are_rejected(self):
        self.run_js(r"""
const m=T.createMatrix({rows:3,columns:3,cloud:0});assert.equal(m.memory.byteLength,20);
const n=T.writeTile(m,pose(),one(2,2),new Int16Array([-1]));assert.equal(T.validateMatrix(n),n);
const corrupt=T.cloneMatrix(n),h=P.prepareMemory(corrupt.memory,pose());
P.write16(h,18,17);P.releaseMemory(h);assert.throws(()=>T.validateMatrix(corrupt),/TENSOR_PADDING_INVALID/);
for(const alter of [x=>x.rows=12001,x=>x.columns=0,x=>x.bits=32,x=>x.extra=1,
 x=>x.memory.fixedCloud=9,x=>x.memory.byteLength+=4,x=>x.memory.pages[0].cells=new Float32Array(1024)]){
 const copy=T.cloneMatrix(n);alter(copy);assert.throws(()=>T.validateMatrix(copy),/TENSOR_|PAGED_/);
}
for(const cloud of [-1,9,NaN])assert.throws(()=>T.createMatrix({rows:1,columns:1,cloud}),/TENSOR_CLOUD_INVALID/);
const legacy=P.createMemory({byteLength:P.MAX_BYTES});assert.equal(legacy.schema,P.MEMORY_SCHEMA);
assert.throws(()=>P.createMemory({byteLength:P.MAX_BYTES+4}),/PAGED_MEMORY_SIZE_INVALID/);
assert.throws(()=>P.createMemory({byteLength:P.MAX_SINGLE_CLOUD_BYTES+4,fixedCloud:1}),/PAGED_MEMORY_SIZE_INVALID/);
""")

    def test_public_outputs_and_async_clone_own_all_pages_metadata_and_pose(self):
        self.run_js(r"""
const shared=pose(.73),tile={row:0,column:0,rows:1,columns:4};
const m=T.writeTile(T.createMatrix({rows:9,columns:600,cloud:4}),shared,tile,new Int16Array([1,2,3,4]));
const n=T.writeTile(m,shared,one(8,599),new Int16Array([99]));
for(const page of m.memory.pages)assert.notEqual(page.cells.buffer,n.memory.pages.find(x=>x.index===page.index).cells.buffer);
const values=T.readTile(n,shared,tile);values.fill(0);assert.deepEqual(T.readTile(n,shared,tile),new Int16Array([1,2,3,4]));
const pending=T.cloneMatrixAsync(n,{pose:shared});n.rows=1;n.memory.fixedCloud=8;n.memory.pages[0].cells.fill(0);shared.centers.fill(99);
const copy=await pending;assert.equal(copy.rows,9);assert.equal(copy.memory.fixedCloud,4);
assert.deepEqual(T.readTile(copy,pose(.73),tile),new Int16Array([1,2,3,4]));
""")

    def test_private_owner_stages_atomic_multi_page_writes_and_cancel_leaves_old_values(self):
        self.run_js(r"""
const shared=pose(.9),m=T.createMatrix({rows:4,columns:4096,cloud:8}),owner=T.prepareMatrix(m,shared),
 tile={row:0,column:1000,rows:3,columns:600},values=Int16Array.from({length:1800},(_,i)=>i-900);
assert.equal(T.writePreparedTile(owner,tile,values).pagesTouched,3);
const before=plain(T.snapshotMatrix(owner));let checks=0;
assert.throws(()=>T.writePreparedTile(owner,tile,new Int16Array(1800).fill(2000),{shouldCancel:()=>++checks===4}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(T.snapshotMatrix(owner)),before);assert.deepEqual(T.readPreparedTile(owner,tile),values);
assert.equal(m.memory.pages.length,0);assert(T.releaseMatrix(owner));assert(!T.releaseMatrix(owner));
assert.throws(()=>T.readPreparedTile(owner,tile),/TENSOR_HANDLE_INVALID/);
""")

    def test_async_clone_rejects_the_original_invalid_pose_views_like_synchronous_validation(self):
        self.run_js(r"""
const m=T.writeTile(T.createMatrix({rows:3,columns:3,cloud:1}),pose(.3),one(0,0),new Int16Array([7]));
const good=pose(.3),large=new ArrayBuffer(108*4),alias={centers:new Float32Array(large,0,27),frames:new Float32Array(large,0,81)},
 shifted={centers:new Float32Array(new ArrayBuffer(28*4),4,27),frames:good.frames.slice()},
 shared={centers:new Float32Array(new SharedArrayBuffer(27*4)),frames:good.frames.slice()};
alias.frames.set(good.frames);shifted.centers.set(good.centers);shared.centers.set(good.centers);
for(const bad of [alias,shifted,shared]){
 let code;try{T.cloneMatrix(m,{pose:bad});assert.fail('sync accepted invalid pose');}catch(error){code=error.message;}
 assert.match(code,/PAGED_POSE_/);
 await assert.rejects(T.cloneMatrixAsync(m,{pose:bad}),error=>error.message===code);
}
""")

    def test_batch_callbacks_cannot_reenter_any_mutator_or_publish_after_release_or_pose_change(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,3]){
 const memory=P.createMemory({byteLength:8192,...(fixedCloud===undefined?{}:{fixedCloud})}),shared=pose(.7),h=P.prepareMemory(memory,shared);
 P.write32(h,0,0x12345678);
 const addresses=new Uint32Array([0,4096]),values=new Uint16Array([17,29]),mutators=[
  ()=>P.write32(h,0,88),()=>P.write8(h,0,88),()=>P.write16(h,0,88),
  ()=>P.loadBytes(h,0,new Uint8Array([88])),()=>P.write16Batch(h,new Uint32Array([0]),new Uint16Array([88]))];
 let visited=false;P.write16Batch(h,addresses,values,{shouldCancel:()=>{
  if(!visited){visited=true;for(const mutate of mutators)assert.throws(mutate,/PAGED_TRANSACTION_BUSY/);}return false;
 }});
 assert.equal(P.read16(h,0),17);assert.equal(P.read16(h,4096),29);
 const before=plain(memory);let calls=0;
 assert.throws(()=>P.write16Batch(h,addresses,new Uint16Array([99,100]),{shouldCancel:()=>{
  if(++calls===3)shared.centers[0]+=.01;return false;
 }}),/PAGED_POSE_STALE/);assert.equal(plain(memory),before);P.releaseMemory(h);
 const next=P.prepareMemory(memory,pose(.7));calls=0;
 assert.throws(()=>P.write16Batch(next,addresses,new Uint16Array([99,100]),{shouldCancel:()=>{
  if(++calls===3)P.releaseMemory(next);return false;
 }}),/PAGED_HANDLE_INVALID/);assert.equal(plain(memory),before);
 const fresh=P.prepareMemory(memory,pose(.7));P.write16(fresh,0,42);assert.equal(P.read16(fresh,0),42);P.releaseMemory(fresh);
}
const m=T.createMatrix({rows:3,columns:3,cloud:2}),owner=T.prepareMatrix(m,pose(.2));let checked=false;
T.writePreparedTile(owner,one(0,0),new Int16Array([12]),{shouldCancel:()=>{
 if(!checked){checked=true;assert.throws(()=>T.writePreparedTile(owner,one(0,0),new Int16Array([99])),/PAGED_TRANSACTION_BUSY/);}return false;
}});assert.deepEqual(T.readPreparedTile(owner,one(0,0)),new Int16Array([12]));T.releaseMatrix(owner);
""")

    def test_batch_captures_input_values_before_callbacks_and_clears_guard_on_cancel(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8192,fixedCloud:1}),h=P.prepareMemory(memory,pose(.3)),
 addresses=new Uint32Array([0,4096]),values=new Uint16Array([3,5]);let calls=0;
P.write16Batch(h,addresses,values,{shouldCancel:()=>{
 if(++calls===3){addresses.fill(4);values.fill(99);}return false;
}});assert.equal(P.read16(h,0),3);assert.equal(P.read16(h,4096),5);assert.equal(P.read16(h,4),0);
const before=plain(memory);assert.throws(()=>P.write16Batch(h,new Uint32Array([0]),new Uint16Array([7]),{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(memory),before);P.write16(h,0,11);assert.equal(P.read16(h,0),11);P.releaseMemory(h);
""")

    def test_public_write_rechecks_tile_against_the_owned_shape_after_callback(self):
        self.run_js(r"""
const m=T.createMatrix({rows:3,columns:4,cloud:2}),tile=one(1,3);
assert.throws(()=>T.writeTile(m,pose(.3),tile,new Int16Array([77]),{shouldCancel:()=>{
 m.rows=6;m.columns=2;return false;
}}),/TENSOR_TILE_INVALID/);assert.equal(m.memory.pages.length,0);
""")

    def test_async_clone_rechecks_memory_extent_against_captured_tensor_metadata(self):
        self.run_js(r"""
const m=T.createMatrix({rows:3,columns:4,cloud:2});
await assert.rejects(T.cloneMatrixAsync(m,{pose:pose(.3),shouldCancel:()=>{
 m.memory.byteLength=28;return false;
}}),/TENSOR_MEMORY_INVALID/);
""")

    def test_failed_margin_or_changed_pose_never_publishes_and_tiles_are_bounded(self):
        self.run_js(r"""
const shared=pose(.4),m=T.createMatrix({rows:512,columns:512,cloud:2}),tile={row:0,column:0,rows:2,columns:512};
assert.throws(()=>T.readTile(m,shared,{row:0,column:0,rows:257,columns:256}),/TENSOR_TILE_TOO_LARGE/);
assert.throws(()=>T.readTile(m,shared,{row:511,column:0,rows:2,columns:1}),/TENSOR_TILE_INVALID/);
assert.throws(()=>T.writeTile(m,shared,tile,new Int16Array(3)),/TENSOR_VALUES_INVALID/);
const owner=T.prepareMatrix(m,shared);shared.centers[0]+=.01;
assert.throws(()=>T.writePreparedTile(owner,tile,new Int16Array(1024).fill(7)),/PAGED_POSE_STALE/);
T.releaseMatrix(owner);assert.equal(m.memory.pages.length,0);
const memory=P.createMemory({byteLength:8192,fixedCloud:1}),h=P.prepareMemory(memory,pose(.2),{noise:.01}),before=plain(memory);
assert.throws(()=>P.write16Batch(h,new Uint32Array([0,4096]),new Uint16Array([1,2])),/PAGED_READ_MARGIN_UNSAFE/);
assert.equal(plain(memory),before);P.releaseMemory(h);
""")

    def test_packed_scalar_observer_matches_literal_float32_decoder_at_margin_boundaries(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),instrumented=source+`
export function differentialProbe(cell,word,source,noise,cloud){
 const owned=preparePose(source),literal=decode(packedPosition(cell),word,owned,noise,0,cloud);
 const capture=(method,minMargin)=>{try{return {status:'PASS',value:method(minMargin)};}catch(error){return {status:error.message};}};
 const thresholds=[4,Math.max(4,literal.margin),Math.max(4,literal.margin*(1-16*Number.EPSILON)),Math.max(4,literal.margin*(1+16*Number.EPSILON))];
 return thresholds.map(minMargin=>({minMargin,
  old:capture(n=>decode(packedPosition(cell),word,owned,noise,n,cloud).value,minMargin),
  actual:capture(n=>observePackedValue(cell,word,owned,noise,n,cloud),minMargin)}));
}`,
 module=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64'));
let seed=20261206,cases=0;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(const angle of [0,.37,Math.PI/2,1.9,Math.PI])for(const noise of [0,1e-8,1e-6,1e-4,.01]){
 const shared=pose(angle);for(let i=0;i<27;i++)shared.centers[i]=Math.fround((random()/4294967296)*16-8);
 for(let i=0;i<128;i++){
  const cell=i===0?0:i===1?0xffffffff:random(),word=random()%(P.MAX_SINGLE_CLOUD_BYTES/4),cloud=random()%9;
  for(const result of module.differentialProbe(cell,word,shared,noise,cloud))assert.deepEqual(result.actual,result.old,
   'exact value/error mismatch for cell '+cell+' word '+word+' noise '+noise+' minimum '+result.minMargin);
  cases++;
 }
}
assert.equal(cases,3200);
""")

    def test_public_packed_reads_full_admission_and_invalid_pose_match_literal_reference(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),anchor='function observePackedValue(cell,word,pose,noise,minMargin,fixedCloud){';
assert.equal(source.split(anchor).length,2);
const literalSource=source.replace(anchor,
 anchor+'return decode(packedPosition(cell),word,pose,noise,minMargin,fixedCloud).value;}\nfunction unusedPackedObserver(cell,word,pose,noise,minMargin,fixedCloud){'),
 reference=await import('data:text/javascript;base64,'+Buffer.from(literalSource).toString('base64')),
 memory=P.createMemory({byteLength:8192,fixedCloud:6});let seed=17;
const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
memory.pages=[{index:1,cells:Uint32Array.from({length:1024},random)}];
const snapshot=pose(.83),capture=fn=>{try{return {status:'PASS',value:fn()};}catch(error){return {status:error.message};}};
for(const noise of [0,1e-8,1e-6,.01]){
 const a=P.prepareMemory(memory,snapshot,{noise,admitted:true}),copy=reference.cloneMemory(memory,{admitted:true}),b=reference.prepareMemory(copy,snapshot,{noise,admitted:true});
 try{
  for(const address of [0,2,4092,4094,4096,4098,6142,8188,8190]){
   assert.deepEqual(capture(()=>P.read16(a,address)),capture(()=>reference.read16(b,address)));
  }
  const addresses=Uint32Array.from({length:1024},(_,i)=>4096+i*2);
  assert.deepEqual(capture(()=>Array.from(P.read16Batch(a,addresses))),capture(()=>Array.from(reference.read16Batch(b,addresses))));
 }finally{P.releaseMemory(a);reference.releaseMemory(b);}
}
assert.deepEqual(P.validateMemory(memory,{pose:snapshot}),reference.validateMemory(memory,{pose:snapshot}));
assert.deepEqual(await P.cloneMemoryAsync(memory,{pose:snapshot}),await reference.cloneMemoryAsync(memory,{pose:snapshot}));
const shifted={centers:new Float32Array(new ArrayBuffer(28*4),4,27),frames:snapshot.frames.slice()},
 shared={centers:new Float32Array(new SharedArrayBuffer(27*4)),frames:snapshot.frames.slice()},nan=pose(.83),outside=pose(.83);
nan.centers[0]=NaN;outside.centers[2]=9;
for(const bad of [shifted,shared,nan,outside])
 assert.deepEqual(capture(()=>P.prepareMemory(memory,bad)),capture(()=>reference.prepareMemory(memory,bad)));
""")

    def test_bound_learning_probe_compares_literal_and_scalar_observers_with_exact_models(self):
        output=self.run_js(r"""
const {readFile}=await import('node:fs/promises'),root=new URL('./qml/components/engine/',import.meta.url),
 C=await import(new URL('RelationCloudGeometricComputer.js',root)),
 O=await import(new URL('RelationCloudOmni.js',root)),S=await import(new URL('RelationCloudLanguageScene.js',root)),
 G=await import(new URL('RelationCloudGeometry.js',root)),M=await import(new URL('RelationCloudMath.js',root)),
 uri=text=>'data:text/javascript;base64,'+Buffer.from(text).toString('base64'),
 paged=await readFile(new URL('RelationCloudPagedGeometry.js',root),'utf8'),
 anchor='function observePackedValue(cell,word,pose,noise,minMargin,fixedCloud){';
assert.equal(paged.split(anchor).length,2);
const former=uri(paged.replace(anchor,anchor+'return decode(packedPosition(cell),word,pose,noise,minMargin,fixedCloud).value;}\nfunction unusedPackedObserver(cell,word,pose,noise,minMargin,fixedCloud){')),
 rewritten=async name=>uri((await readFile(new URL(name,root),'utf8')).replace(/from '(\.\/[^']+)'/g,(_,path)=>
  'from '+JSON.stringify(path==='./RelationCloudPagedGeometry.js'?former:new URL(path,root).href))),
 factor=await rewritten('RelationCloudFactorizedGeometry.js'),tensor=await rewritten('RelationCloudTensorGeometry.js'),
 code=(await readFile(new URL('RelationCloudGeometricComputer.js',root),'utf8')).replace(/from '(\.\/[^']+)'/g,(_,path)=>
  'from '+JSON.stringify(path==='./RelationCloudPagedGeometry.js'?former:path==='./RelationCloudFactorizedGeometry.js'?factor:
   path==='./RelationCloudTensorGeometry.js'?tensor:new URL(path,root).href)),reference=await import(uri(code)),
 scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:576,layout:'central',distribution:'volume'}),{normalize:true}),.5),
 model=C.enableFactorLearning(C.createModel(scene,O.OMNI_VOCAB,{hidden:20,context:16,seed:42})),
 data=O.prepareDataset(O.initSession(),{vocab:model.vocab,context:16,maxExamples:64}),
 options={steps:1,learningRate:.1,sampleRound:3,validationExecution:'sequential',preserveWindow:true};
await reference.trainAsync(model,data,options);await C.trainAsync(model,data,options);
let at=performance.now();const old=await reference.trainAsync(model,data,options),literalDecoderMs=performance.now()-at;
at=performance.now();const actual=await C.trainAsync(model,data,options),scalarDecoderMs=performance.now()-at;
assert.deepEqual(actual.model,old.model);assert.deepEqual(actual.history,old.history);
assert.deepEqual(C.inspect(actual.model).words,reference.inspect(old.model).words);
console.log(JSON.stringify({scope:'Node; one warm matched20H/context16 pair; oneSGD plus64holdouts before/after; same bound learner; literal vector observer vs scalar observer; noGPU,rendering,native-save orspeedassertion',
 literalDecoderMs,scalarDecoderMs,pairedSpeedup:literalDecoderMs/scalarDecoderMs,exactModels:true,exactMetrics:true}));
""")
        print(output.strip())
