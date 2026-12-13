"""Bounded coordinate-only RAM, independent byte oracle and atomic lifecycle."""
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
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudPagedGeometryTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=40)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_compiled_codec_pose_preflight_uses_current_validated_all_cell_proof(self):
        self.run_js(r"""
for(const angle of [0,.82,1.9,-3.13])for(let cloud=0;cloud<9;cloud++){
 const shared=pose(angle),original=plain(shared),memory=P.createMemory({byteLength:4*P.PAGE_BYTES,fixedCloud:cloud});
 assert.equal(P.certifyPackedPose(shared,cloud),true);assert.equal(plain(shared),original);
 const handle=P.prepareMemory(memory,shared);
 try{
  for(const [address,value] of [[0,0],[4,0xffffffff],[P.PAGE_BYTES,0x80000000],[memory.byteLength-4,0x12345678]]){
   P.write32(handle,address,value);assert.equal(P.read32(handle,address),value);
  }
 }finally{P.releaseMemory(handle);}
}
for(const cloud of [-1,9,.5,undefined])assert.throws(()=>P.certifyPackedPose(pose(),cloud),/PAGED_CLOUD_INVALID/);
const changed=pose(.2);assert.equal(P.certifyPackedPose(changed,0),true);changed.frames[0]=NaN;
assert.throws(()=>P.certifyPackedPose(changed,0),/PAGED_POSE_INVALID/,'an earlier boolean cannot certify a later pose');
const aliased={centers:new Float32Array(27),frames:new Float32Array(81)};
aliased.centers=new Float32Array(aliased.frames.buffer,0,27);
assert.throws(()=>P.certifyPackedPose(aliased,0),/PAGED_POSE_INVALID|PAGED_POSE_ALIAS/);
""")

    def test_fixed_coordinate_vectors_independently_specify_unsigned_word_fields_and_address_salt(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:P.MAX_BYTES}),h=P.prepareMemory(memory,pose(.82));
try{
 for(const [word,value,expected] of [
  [0,0x12345678,[.191650390625,.058349609375,.21728515625]],
  [1024,0xffffffff,[.392333984375,.457763671875,.32177734375]],
  [4194303,0x80000000,[-.117919921875,.368408203125,.30224609375]]]){
  P.write32(h,word*4,value);const page=memory.pages.find(p=>p.index===Math.floor(word/1024)),at=(word%1024)*3;
  assert.deepEqual(Array.from(page.positions.subarray(at,at+3)),expected);assert.equal(P.read32(h,word*4),value);
 }
}finally{P.releaseMemory(h);}
""")

    def test_sixteen_megabyte_addresses_are_sparse_and_all_zero_reads_observe_shared_rotated_poses(self):
        self.run_js(r"""
for(const angle of [0,.37,1.9]){
 const memory=P.createMemory({byteLength:P.MAX_BYTES}),shared=pose(angle),h=P.prepareMemory(memory,shared,{noise:1e-8});
 try{
  for(const at of [0,4,4092,4096,65536,0x100000,0x800000,P.MAX_BYTES-4])assert.equal(P.read32(h,at),0);
  assert.deepEqual(P.stats(memory),{byteLength:P.MAX_BYTES,pageBytes:4096,allocatedPages:0,maxPages:4096,
   coordinatePoints:0,coordinateBytes:0,allocatedPayloadBytes:0});
  P.write32(h,P.MAX_BYTES-4,0xffffffff);P.write32(h,0x100000,0x80000000);P.write32(h,4092,0x12345678);
  assert.deepEqual(memory.pages.map(p=>p.index),[0,256,4095]);
  for(const [at,value] of [[P.MAX_BYTES-4,0xffffffff],[0x100000,0x80000000],[4092,0x12345678]])assert.equal(P.read32(h,at),value);
  assert.equal(P.stats(memory).coordinateBytes,3*3072*4);assert.equal(P.read32(h,4096),0);
  assert.equal(P.validateMemory(memory,{pose:shared}),memory);
 }finally{P.releaseMemory(h);}
}
""")

    def test_byte_lanes_and_cross_page_bulk_load_match_an_independent_little_endian_oracle(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16384}),h=P.prepareMemory(memory,pose(.72)),oracle=new Uint8Array(16384),view=new DataView(oracle.buffer);
try{
 let seed=20261205;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
 for(let i=0;i<240;i++){
  const at=random()%16384,value=random()&255;P.write8(h,at,value);oracle[at]=value;
  assert.equal(P.read8(h,at),oracle[at]);assert.equal(P.read32(h,at-at%4),view.getUint32(at-at%4,true));
 }
 const source=Uint8Array.from({length:8207},(_,i)=>(i*31+173)&255),receipt=P.loadBytes(h,4093,source);oracle.set(source,4093);
 source.fill(0);assert.equal(receipt.bytes,8207);assert.deepEqual(P.readBytes(h,0,16384),oracle);
 for(let at=0;at<16384;at+=4)assert.equal(P.read32(h,at),view.getUint32(at,true));
 const prior=plain(memory);assert.deepEqual(P.loadBytes(h,3,new Uint8Array(0)),{bytes:0,words:0,pagesAllocated:0});
 assert.equal(P.readBytes(h,3,0).length,0);assert.equal(plain(memory),prior);
}finally{P.releaseMemory(h);}
""")

    def test_unsafe_margin_and_invalid_bulk_ranges_leave_every_existing_coordinate_unchanged(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8192}),shared=pose(.2);let h=P.prepareMemory(memory,shared);
P.write32(h,4092,0x55aa55aa);P.releaseMemory(h);const before=plain(memory);
h=P.prepareMemory(memory,shared,{noise:.01});
try{
 assert.throws(()=>P.write32(h,4,17),/PAGED_READ_MARGIN_UNSAFE/);
 assert.throws(()=>P.loadBytes(h,4093,new Uint8Array([1,2,3,4,5,6,7,8])),/PAGED_READ_MARGIN_UNSAFE/);
 assert.equal(plain(memory),before);assert.throws(()=>P.read32(h,4092),/PAGED_READ_MARGIN_UNSAFE/);
}finally{P.releaseMemory(h);}
h=P.prepareMemory(memory,shared);
try{
 for(const at of [-1,1,8192,0x100000000,NaN])assert.throws(()=>P.write32(h,at,1),/PAGED_(ADDRESS|ALIGNMENT)_INVALID/);
 assert.throws(()=>P.loadBytes(h,8190,new Uint8Array(4)),/PAGED_ADDRESS_INVALID/);
 assert.throws(()=>P.write8(h,0,256),/PAGED_BYTE_INVALID/);assert.throws(()=>P.write32(h,0,-1),/PAGED_WORD_INVALID/);
 assert.equal(plain(memory),before);
}finally{P.releaseMemory(h);}
""")

    def test_clone_owns_all_coordinates_and_direct_geometric_edits_change_the_fresh_readout(self):
        self.run_js(r"""
const original=P.createMemory({byteLength:8192}),shared=pose(.52),h=P.prepareMemory(original,shared);
P.write32(h,0,0x13579bdf);P.write32(h,4096,0x2468ace0);P.releaseMemory(h);
const clone=P.cloneMemory(original),a=P.prepareMemory(original,shared),b=P.prepareMemory(clone,shared);
try{
 assert.notEqual(clone.pages,original.pages);for(let i=0;i<clone.pages.length;i++)assert.notEqual(clone.pages[i].positions.buffer,original.pages[i].positions.buffer);
 P.write32(b,0,0xfedcba98);assert.equal(P.read32(a,0),0x13579bdf);assert.equal(P.read32(b,0),0xfedcba98);
 // Editing the true XYZ authority to another valid cell changes the word;
 // readout cannot obtain the old expected value from a decoded mirror.
 const point=clone.pages[0].positions;point[0]+=1/2048;
 assert.notEqual(P.read32(b,0),0xfedcba98);assert.equal(P.read32(a,0),0x13579bdf);
}finally{P.releaseMemory(a);P.releaseMemory(b);}
""")

    def test_bulk_load_cannot_publish_its_first_page_when_a_later_observed_word_is_unsafe(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8192}),h=P.prepareMemory(memory,pose(.91));
try{
 P.write32(h,4092,0x11223344);P.write32(h,4096,0x55667788);
 // A fault in the authoritative second page arrives after operation admission.
 // The first page may be staged, but must never become partially published.
 const at=memory.pages[1].positions;at[0]=Math.floor((at[0]+.5)*2048)/2048-.5;
 const before=plain(memory),first=memory.pages[0].positions.slice();
 assert.throws(()=>P.loadBytes(h,4092,Uint8Array.from([9,8,7,6,5,4,3,2])),/PAGED_READ_MARGIN_UNSAFE/);
 assert.equal(plain(memory),before);assert.deepEqual(memory.pages[0].positions,first);assert.equal(P.read32(h,4092),0x11223344);
}finally{P.releaseMemory(h);}
""")

    def test_page_and_pose_ownership_are_checked_and_released_without_aliases_or_late_reuse(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8192}),shared=pose(),h=P.prepareMemory(memory,shared);
assert.throws(()=>P.prepareMemory(memory,shared),/PAGED_OWNER_BUSY/);
P.write32(h,0,1);const before=plain(memory);shared.centers[0]+=.125;
assert.throws(()=>P.write32(h,4,2),/PAGED_POSE_STALE/);assert.equal(plain(memory),before);
P.releaseMemory(h);assert.throws(()=>P.read32(h,0),/PAGED_HANDLE_INVALID/);
const fresh=P.prepareMemory(memory,shared);memory.pages=memory.pages.slice();
assert.throws(()=>P.read32(fresh,0),/PAGED_MEMORY_STALE/);P.releaseMemory(fresh);
for(const alter of [m=>m.pages.push({...m.pages[0]}),m=>m.pages[0].index=2,m=>m.extra=true,
 m=>m.pages[0].positions=new Float32Array(new SharedArrayBuffer(3072*4)),m=>m.pages[0].positions[0]=NaN]){
 const copy=P.cloneMemory(memory);alter(copy);assert.throws(()=>P.validateMemory(copy),/PAGED_/);
}
const copy=P.cloneMemory(memory);copy.pages.push({index:1,positions:copy.pages[0].positions});
assert.throws(()=>P.validateMemory(copy),/PAGED_PAGE_ALIAS/);
for(const byteLength of [0,3,5,P.MAX_BYTES+4,NaN,Infinity])assert.throws(()=>P.createMemory({byteLength}),/PAGED_MEMORY_SIZE_INVALID/);
""")

    def test_bounded_sampling_and_tail_padding_keep_real_memory_and_unused_values_distinct(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:4100}),shared=pose(1.33),h=P.prepareMemory(memory,shared);
P.write32(h,4096,77);P.releaseMemory(h);assert.equal(P.validateMemory(memory),memory);
const overview=P.sample(memory,{limit:17,pose:shared});assert.equal(overview.positions.length,3);assert.equal(overview.addresses.length,1);
assert.equal(overview.totalPoints,1);assert.equal(overview.storedPoints,1024);assert.equal(overview.addresses[0],4096);assert.ok(Array.from(overview.clouds).every(c=>c<9));
assert.throws(()=>P.sample(memory,{limit:2049}),/PAGED_SAMPLE_LIMIT_INVALID/);
const bytes=plain(memory);overview.positions.fill(0);assert.equal(plain(memory),bytes);
// Copy a different address's salted code into the unavailable tail. Native
// admission must observe and reject a nonzero value outside declared RAM.
const corrupt=P.cloneMemory(memory);corrupt.pages[0].positions.set(corrupt.pages[0].positions.subarray(0,3),3);
assert.throws(()=>P.validateMemory(corrupt),/PAGED_PADDING_INVALID/);
""")

    def test_async_clone_owns_pages_and_pose_before_yield_and_services_heartbeat(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:P.MAX_BYTES}),shared=pose(.73),frozen={centers:shared.centers.slice(),frames:shared.frames.slice()},
 h=P.prepareMemory(memory,shared);
try{for(let page=0;page<128;page++)P.write32(h,page*4096,(0x12340000+page)>>>0);}finally{P.releaseMemory(h);}
const expected=P.cloneMemory(memory,{admitted:true});let beats=0;
const timer=setInterval(()=>beats++,0);
let clone;
try{
 const pending=P.cloneMemoryAsync(memory,{pose:shared});
 memory.pages.at(-1).positions[0]=NaN;memory.pages.reverse();shared.centers.fill(99);shared.frames.fill(0);
 clone=await pending;
}finally{clearInterval(timer);}
assert.ok(beats>0,'large strict admission must service actual timer tasks');
assert.deepEqual(clone,expected,'caller edits after entry must not alter the owned snapshot');
assert.notEqual(clone.pages,memory.pages);
for(const page of clone.pages)assert.notEqual(page.positions.buffer,expected.pages[page.index].positions.buffer);
assert.equal(P.validateMemory(clone,{pose:frozen}),clone);
""")

    def test_async_clone_rejects_late_corruption_with_the_same_strict_errors(self):
        self.run_js(r"""
const shared=pose(.91),memory=P.createMemory({byteLength:4*4096}),h=P.prepareMemory(memory,shared);
try{for(let page=0;page<4;page++)P.write32(h,page*4096,0x76543210+page);}finally{P.releaseMemory(h);}
for(const mutate of [m=>m.pages.at(-1).positions[3071]=NaN,m=>m.pages.at(-1).positions[3071]=.5,
 m=>{const p=m.pages.at(-1).positions;p[0]=Math.floor((p[0]+.5)*2048)/2048-.5;},
 m=>{const p=m.pages[0].positions;p[0]=Math.floor((p[0]+.5)*2048)/2048-.5;m.pages.at(-1).positions[3071]=NaN;},
 m=>m.pages.push({index:4,positions:m.pages[0].positions})]){
 const corrupt=P.cloneMemory(memory,{admitted:true});mutate(corrupt);let expected;
 try{P.validateMemory(corrupt,{pose:shared});assert.fail('strict observer unexpectedly admitted corruption');}catch(error){expected=error;}
 await assert.rejects(P.cloneMemoryAsync(corrupt,{pose:shared}),error=>error.constructor===expected.constructor&&error.message===expected.message);
}
// The full finite scan wins over even an invalid pose. Pose errors must not
// move ahead of a late bad coordinate merely because snapshotting is async.
for(const badPose of [{centers:new Float32Array(26),frames:shared.frames},
 {centers:Float32Array.from({length:27},()=>99),frames:shared.frames},
 {get centers(){throw new Error('TEST_POSE_GETTER');}}]){
 const corrupt=P.cloneMemory(memory,{admitted:true});corrupt.pages.at(-1).positions[3071]=NaN;
 assert.throws(()=>P.validateMemory(corrupt,{pose:badPose}),/PAGED_PAGE_POSITION_INVALID/);
 await assert.rejects(P.cloneMemoryAsync(corrupt,{pose:badPose}),/PAGED_PAGE_POSITION_INVALID/);
 let expected;try{P.validateMemory(memory,{pose:badPose});assert.fail('strict observer admitted bad pose');}catch(error){expected=error;}
 await assert.rejects(P.cloneMemoryAsync(memory,{pose:badPose}),error=>error.constructor===expected.constructor&&error.message===expected.message);
}
const tail=P.createMemory({byteLength:4100}),handle=P.prepareMemory(tail,shared);
try{P.write32(handle,4096,77);}finally{P.releaseMemory(handle);}
tail.pages[0].positions.set(tail.pages[0].positions.subarray(0,3),3);
assert.throws(()=>P.validateMemory(tail,{pose:shared}),/PAGED_PADDING_INVALID/);
await assert.rejects(P.cloneMemoryAsync(tail,{pose:shared}),/PAGED_PADDING_INVALID/);
""")

    def test_async_clone_cancellation_during_full_admission_leaves_source_unchanged(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:P.MAX_BYTES}),shared=pose(.48),h=P.prepareMemory(memory,shared);
try{for(let page=0;page<128;page++)P.write32(h,page*4096,(0x45670000+page)>>>0);}finally{P.releaseMemory(h);}
const expected=P.cloneMemory(memory,{admitted:true});let cancelled=false;
const timer=setTimeout(()=>{cancelled=true;},0);
try{await assert.rejects(P.cloneMemoryAsync(memory,{pose:shared,shouldCancel:()=>cancelled}),/GEOMETRIC_CANCELLED/);}
finally{clearTimeout(timer);}
assert.equal(cancelled,true);assert.deepEqual(memory,expected);
await assert.rejects(P.cloneMemoryAsync(memory,{shouldCancel:true}),/PAGED_OPTIONS_INVALID/);
await assert.rejects(P.cloneMemoryAsync(memory,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
""")


if __name__=='__main__':
    unittest.main()
