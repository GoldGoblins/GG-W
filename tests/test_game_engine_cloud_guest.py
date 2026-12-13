"""Small real RV32IM guests in the existing coordinate-authoritative machine.

These are explicit interface/continuation fixtures, not a Doom demonstration.
Only owned scratch and RAM fixtures are used; no user checkpoint is accessed.
"""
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
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
const plain=x=>JSON.stringify(canonical(x));
const I=(rd,rs,imm,f=0,op=0x13)=>(((imm&4095)<<20)|(rs<<15)|(f<<12)|(rd<<7)|op)>>>0;
const R=(rd,a,b,f=0,hi=0)=>((hi<<25)|(b<<20)|(a<<15)|(f<<12)|(rd<<7)|0x33)>>>0;
const ST=(a,b,off=0,f=2)=>(((off&0xfe0)<<20)|(b<<20)|(a<<15)|(f<<12)|((off&31)<<7)|0x23)>>>0;
const U=(rd,value)=>((value&0xfffff000)|(rd<<7)|0x37)>>>0;
const J=(rd,off)=>((((off>>>20)&1)<<31)|(((off>>>1)&1023)<<21)|(((off>>>11)&1)<<20)|(((off>>>12)&255)<<12)|(rd<<7)|0x6f)>>>0;
const li=(rd,value)=>[U(rd,(value+2048)>>>0),I(rd,rd,value)];
const ECALL=0x00000073,HALT=0x00100073;
function model(){
 const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);
 return C.createModel(scene,Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42});
}
function image(words,data=[],size=0){
 const end=Math.max(words.length*4,size,...data.map(([at,bytes])=>at+bytes.length)),out=new Uint8Array(end),view=new DataView(out.buffer);
 words.forEach((value,i)=>view.setUint32(i*4,value,true));for(const [at,bytes] of data)out.set(bytes,at);return out;
}
function parameters(m){const s=C.inspect(m);return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(name=>[name,Array.from(s[name])]));}
const u32=(bytes,at=0)=>new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength).getUint32(at,true);
"""

# The byte-array oracle is deliberately independent of coordinate access and
# uses row/column texture arithmetic rather than the implementation bit masks.
# It is test-only; the application retains no decoded texture or RAM mirror.
RASTER_FIXTURES=r"""
function rasterFixture(service,fields,{pointer=4093,extras=[],ramBytes=131072}={}){
 const encoded=new Uint8Array(fields.length*4),view=new DataView(encoded.buffer);
 fields.forEach((v,i)=>view.setUint32(i*4,v>>>0,true));
 const source=fields[2],map=fields[3],count=fields[1],data=[
  ...(count?[[source,Uint8Array.from({length:service===9?128:4096},(_,i)=>(i*31+17)&255)],
    [map,Uint8Array.from({length:256},(_,i)=>(i*53+7)&255)]]:[]),...extras,[pointer,encoded]],
  bytes=image([...li(10,pointer),I(17,0,service),ECALL,HALT],data),
  original=C.attachGuest(model(),bytes,{ramBytes,entry:0}),expected=new Uint8Array(ramBytes);
 expected.set(bytes);const f=fields.map(v=>v>>>0);
 let x=f[4],y=f[5];for(let i=0;i<count;i++){
  const index=service===9?(x>>>16)%128:((y>>>16)%64)*64+(x>>>16)%64;
  expected[f[0]+(service===9?i*320:i)]=expected[f[3]+expected[f[2]+index]];
  x=(x+f[service===9?5:6])>>>0;if(service===10)y=(y+f[7])>>>0;
 }
 return {original,expected};
}
const rasterCount=(devices,at)=>devices[at]+65536*devices[at+1]+4294967296*devices[at+2];
async function assertRaster(service,fields,options){
 const {original,expected}=rasterFixture(service,fields,options),before=plain(original),learned=parameters(original),
  progress=[],result=await C.runProcessorAsync(original,{instructions:5,onProgress:event=>progress.push([event.rasterPixels,event.rasterCalls])});
 assert.deepEqual(C.readGuestMemory(result.model,0,expected.length),expected,'literal sequential byte RAM must agree');
 assert.equal(result.processor.registers[10],fields[1]);assert.equal(result.processor.retired,4,'bulk ECALL retires one real instruction');
 assert.equal(rasterCount(result.processor.devices,82),fields[1]);assert.equal(rasterCount(result.processor.devices,85),1);
 assert.deepEqual(progress,[[0,0],[0,0],[0,0],[fields[1],1],[fields[1],1]],'progress counts only committed raster work');
 for(const metrics of [result,result.receipt]){assert.equal(metrics.rasterPixels,fields[1]);assert.equal(metrics.rasterCalls,1);}
 const resumed=await C.runProcessorAsync(result.model,{instructions:1});
 for(const metrics of [resumed,resumed.receipt]){assert.equal(metrics.rasterPixels,0);assert.equal(metrics.rasterCalls,0);}
 assert.equal(rasterCount(resumed.processor.devices,85),1,'per-run zero delta does not erase the coordinate counter');
 assert.deepEqual(parameters(result.model),learned);assert.equal(result.model.scene.geometry.clouds,9);assert.equal(plain(original),before);
 return result;
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudGuestTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=50)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_guest_attach_owns_image_and_preserves_every_learned_parameter_in_the_same_nine_spheres(self):
        self.run_js(r"""
const original=model(),before=plain(original),learned=parameters(original),bytes=image([I(10,0,12),HALT]),expected=bytes.slice(),guest=C.attachGuest(original,bytes);
bytes.fill(0);assert.equal(plain(original),before);assert.equal(guest.schema,C.GUEST_MODEL_SCHEMA);assert.equal(guest.scene.geometry.clouds,9);
assert.deepEqual(parameters(guest),learned);assert.equal(C.inspect(guest).steps,C.inspect(original).steps);
assert.deepEqual(Object.keys(guest).sort(),['axisBits','bits','context','hidden','machine','memory','scale','scene','schema','vocab']);
const cpu=C.inspectProcessor(guest);assert.equal(cpu.pc,4096);assert.equal(cpu.registers[2],16*1024*1024-16);assert.equal(cpu.retired,0);assert.equal(cpu.ram.length,0);
assert.equal(cpu.pagedMemory.allocatedPages,1);assert.deepEqual(C.readGuestMemory(guest,4096,expected.length),expected);
const result=await C.runProcessorAsync(guest,{instructions:8});assert.equal(result.stopReason,'HALTED');assert.equal(result.processor.registers[10],12);
assert.equal(result.retiredInstructions,1);assert.deepEqual(parameters(result.model),learned);assert.equal(C.inspectProcessor(guest).retired,0);
assert.equal(plain(original),before);assert.equal(C.validateModel(result.model),result.model);
const zeroEntry=C.attachGuest(original,image([HALT]),{ramBytes:4096,entry:0});assert.equal(C.inspectProcessor(zeroEntry).registers[2],4080);
for(const opts of [{ramBytes:2048,entry:0},{ramBytes:16*1024*1024+4},{ramBytes:4096},{ramBytes:4096,entry:2},{clockHz:0}])assert.throws(()=>C.attachGuest(original,expected,opts),/GEOMETRIC_/);
assert.throws(()=>C.attachGuest(original,new Uint8Array(0)),/GEOMETRIC_GUEST_IMAGE_INVALID/);
""")

    def test_key_clock_sleep_console_frame_and_exit_use_real_guest_instructions_and_coordinate_devices(self):
        self.run_js(r"""
const program=[I(17,0,4),ECALL,I(5,0,512),ST(5,10),I(17,0,3),ECALL,ST(5,10,4),
 I(10,0,7),I(17,0,8),ECALL,I(17,0,3),ECALL,ST(5,10,8),I(10,0,768),I(11,0,3),I(17,0,5),ECALL,
 I(10,0,800),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL,I(10,0,123),I(17,0,1),ECALL];
const pixels=Uint8Array.from([255,0,0,255,0,128,255,255]),source=C.attachGuest(model(),image(program,[[768,new TextEncoder().encode('Hej')],[800,pixels]]),{ramBytes:4096,entry:0,clockHz:1000}),
 original=plain(source),queued=C.enqueueGuestInputs(source,[{key:65,pressed:true}]);
assert.equal(C.inspectProcessor(source).devices[3],0);assert.equal(C.inspectProcessor(queued).devices[3],1);
const first=await C.runProcessorAsync(queued,{instructions:100});assert.equal(first.stopReason,'YIELD');assert.equal(first.processor.retired,10);assert.equal(first.processor.pc,40);
const firstData=C.readGuestMemory(first.model,512,8);assert.equal(u32(firstData),0x80010041);assert.equal(u32(firstData,4),5);assert.equal(first.processor.devices[3],0);
const second=await C.runProcessorAsync(first.model,{instructions:100});assert.equal(second.stopReason,'YIELD');assert.equal(second.processor.retired,24);assert.equal(second.processor.pc,96);
assert.equal(second.console,'Hej');assert.deepEqual(second.frame,{sequence:1,width:2,height:1,stride:8,format:'rgba8',pixels});
assert.equal(u32(C.readGuestMemory(second.model,520,4)),18);assert.equal(C.inspectProcessor(second.model).devices[68],1);
second.frame.pixels.fill(0);assert.deepEqual(C.readGuestMemory(second.model,800,8),pixels,'frame output must own its pixel bytes');
const final=await C.runProcessorAsync(second.model,{instructions:100});assert.equal(final.stopReason,'HALTED');assert.equal(final.processor.retired,27);assert.equal(final.processor.devices[77],123);
assert.equal(plain(source),original);assert.deepEqual(parameters(final.model),parameters(source));assert.equal(C.inspect(final.model).steps,0);
""")

    def test_rv32im_and_far_page_stores_preserve_unsigned_words_and_fetches_see_self_modification(self):
        self.run_js(r"""
const original=C.attachGuest(model(),image([U(5,0x1000000),I(1,0,-7),I(3,0,3),R(10,1,3,4,1),R(11,1,3,6,1),R(12,1,3,0,1),ST(5,10,-4),I(15,5,-4,2,3),HALT])),before=plain(original);
const result=await C.runProcessorAsync(original,{instructions:32}),s=result.processor;
assert.equal(s.registers[10],0xfffffffe);assert.equal(s.registers[11],0xffffffff);assert.equal(s.registers[12],0xffffffeb);assert.equal(s.registers[15],0xfffffffe);
assert.equal(u32(C.readGuestMemory(result.model,16*1024*1024-4,4)),0xfffffffe);assert.deepEqual(result.model.memory.pages.map(p=>p.index),[1,4095]);
assert.equal(result.pagedMemory.allocatedPages,2);assert.equal(result.pagedMemory.coordinateBytes,2*3072*4);assert.equal(plain(original),before);
const changing=C.attachGuest(model(),image([U(1,0x100000),I(1,1,0x73),ST(0,1,24),I(10,0,5),J(0,8),I(10,0,9),I(10,0,77),HALT]),{ramBytes:4096,entry:0});
const changed=await C.runProcessorAsync(changing,{instructions:32});assert.equal(changed.processor.pc,24);assert.equal(changed.processor.registers[10],5);
assert.equal(changed.processor.retired,5);assert.equal(changed.stopReason,'HALTED');assert.equal(u32(C.readGuestMemory(changed.model,24,4)),HALT);
""")

    def test_asset_binding_requires_the_exact_sha256_snapshot_and_reads_across_coordinate_pages(self):
        self.run_js(r"""
const asset=Uint8Array.from([9,8,7,6,5,4]),expected=asset.slice(),hash=Buffer.from(await crypto.subtle.digest('SHA-256',asset)).toString('hex'),
 program=[I(17,0,7),ECALL,I(5,0,512),ST(5,10),I(10,0,1),...li(11,4094),I(12,0,9),I(17,0,6),ECALL,ST(5,10,4),HALT],
 guest=C.attachGuest(model(),image(program),{ramBytes:16384,entry:0,assetBytes:asset.length,assetHash:hash}),before=plain(guest);
await assert.rejects(C.runProcessorAsync(guest,{instructions:100}),/GEOMETRIC_GUEST_ASSET_REQUIRED/);
await assert.rejects(C.runProcessorAsync(guest,{instructions:100,asset:new Uint8Array(asset.length)}),/GEOMETRIC_GUEST_ASSET_MISMATCH/);
assert.throws(()=>C.stepProcessor(guest),/GEOMETRIC_GUEST_ASYNC_REQUIRED/);assert.equal(plain(guest),before);
const pending=C.runProcessorAsync(guest,{instructions:100,asset});asset.fill(0);const result=await pending;
assert.equal(result.stopReason,'HALTED');assert.equal(u32(C.readGuestMemory(result.model,512,8)),6);assert.equal(u32(C.readGuestMemory(result.model,516,4)),5);
assert.deepEqual(C.readGuestMemory(result.model,4094,5),expected.subarray(1));assert.equal(plain(guest),before);
assert.throws(()=>C.readGuestMemory(result.model,0,1024*1024+1),/GEOMETRIC_GUEST_READ_INVALID/);
""")

    def test_input_ring_wrap_overflow_and_invalid_events_preserve_the_original_coordinate_queue(self):
        self.run_js(r"""
const poll=(count,start)=>Array.from({length:count},(_,i)=>[I(17,0,4),ECALL,ST(5,10,(i+start)*4)]).flat(),
 program=[I(5,0,1024),...poll(16,0),I(17,0,0),ECALL,...poll(20,16),HALT],
 source=C.attachGuest(model(),image(program),{ramBytes:4096,entry:0}),initial=Array.from({length:20},(_,i)=>({key:i+65,pressed:i%2===0})),
 queued=C.enqueueGuestInputs(source,initial),first=await C.runProcessorAsync(queued,{instructions:128});
assert.equal(first.stopReason,'YIELD');assert.equal(first.processor.devices[2],16);assert.equal(first.processor.devices[3],4);
const more=Array.from({length:16},(_,i)=>({key:i+100,pressed:true})),continued=C.enqueueGuestInputs(first.model,more),done=await C.runProcessorAsync(continued,{instructions:128}),
 values=C.readGuestMemory(done.model,1024,36*4),expected=[...initial,...more];
assert.equal(done.processor.devices[2],4);assert.equal(done.processor.devices[3],0);
for(let i=0;i<36;i++)assert.equal(u32(values,i*4),(0x80000000|(expected[i].pressed?65536:0)|expected[i].key)>>>0);
const full=C.enqueueGuestInputs(source,Array.from({length:32},(_,i)=>({key:i,pressed:false}))),before=plain(full);
assert.throws(()=>C.enqueueGuestInputs(full,[{key:4,pressed:true}]),/GEOMETRIC_GUEST_KEY_QUEUE_FULL/);assert.equal(plain(full),before);
for(const events of [Array(33).fill({key:1,pressed:false}),[{key:65536,pressed:true}],[{key:1,pressed:1}],[{key:1,pressed:true},{key:-1,pressed:false}]])assert.throws(()=>C.enqueueGuestInputs(source,events),/GEOMETRIC_GUEST_(INPUT|KEY)_INVALID/);
assert.equal(C.inspectProcessor(source).devices[3],0);assert.equal(C.inspectProcessor(first.model).devices[3],4);
""")

    def test_deadlines_cancellation_and_clone_continuation_keep_completed_architectural_state_exact(self):
        self.run_js(r"""
const original=C.attachGuest(model(),image([I(1,1,1),J(0,-4)])),before=plain(original);let time=0;
const part=await C.runProcessorAsync(original,{instructions:100,budgetMs:7,now:()=>time,yieldEvery:1,onProgress:()=>{time+=2;}});
assert.equal(part.status,'BUDGET');assert.equal(part.processor.retired,4);assert.equal(part.processor.registers[1],2);assert.equal(plain(original),before);
const clone=C.cloneModel(part.model),continued=await C.runProcessorAsync(clone,{instructions:8,yieldEvery:2}),direct=await C.runProcessorAsync(original,{instructions:12,yieldEvery:2});
assert.equal(plain(continued.model),plain(direct.model));assert.equal(C.inspectProcessor(clone).retired,4);
let cancelled=false;await assert.rejects(C.runProcessorAsync(original,{instructions:100,yieldEvery:1,
 shouldCancel:()=>cancelled,onProgress:e=>{if(e.retiredInstructions===5)cancelled=true;}}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(original),before);assert.equal(C.validateModel(continued.model),continued.model);
""")

    def test_bad_device_requests_and_unknown_services_cannot_change_the_source_model(self):
        self.run_js(r"""
const badFrame=C.attachGuest(model(),image([...li(10,4092),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL]),{ramBytes:4096,entry:0}),before=plain(badFrame);
await assert.rejects(C.runProcessorAsync(badFrame,{instructions:100}),/GEOMETRIC_GUEST_FRAME_INVALID/);assert.equal(plain(badFrame),before);
const unknown=C.attachGuest(model(),image([I(17,0,99),ECALL]),{ramBytes:4096,entry:0}),result=await C.runProcessorAsync(unknown,{instructions:10});
assert.equal(result.stopReason,'TRAP');assert.equal(result.processor.trapCode,9);assert.equal(result.processor.pc,4);assert.equal(result.processor.retired,1);
""")

    def test_bulk_raster_matches_literal_byte_ram_at_caps_wrapping_and_unaligned_page_boundaries(self):
        self.run_js(RASTER_FIXTURES+r"""
await assertRaster(9,[24575,200,8191,16383,0xffff8000,0x00018000]);
await assertRaster(10,[24575,320,8191,16383,0xfffd8000,0xffff0000,0x00018000,0x00034000]);
await assertRaster(9,[0xffffffff,0,0xffffffff,0xffffffff,0,0]);
await assertRaster(10,[0xffffffff,0,0xffffffff,0xffffffff,0,0,0,0]);
""")

    def test_bulk_raster_observes_source_palette_and_descriptor_aliases_in_pixel_order(self):
        self.run_js(RASTER_FIXTURES+r"""
// First output replaces the source byte that all following pixels sample.
await assertRaster(10,[8191,5,8191,16383,0,0,0,0]);
// First output replaces palette[0], used by the next source texel.
await assertRaster(10,[16383,5,8191,16383,0,0,65536,0],{extras:[[8191,Uint8Array.of(10,0,1,2,3)]]});
// Output overlaps its own descriptor: arguments must already be snapshotted.
await assertRaster(10,[4093,8,8191,16383,0,0,65536,0]);
await assertRaster(9,[8191,4,8191,16383,0,0]);
""")

    def test_bulk_raster_rejects_bad_ranges_caps_and_counter_overflow_without_mutating_the_source(self):
        self.run_js(RASTER_FIXTURES+r"""
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
function bad(service,fields,pointer=512){
 const encoded=new Uint8Array(fields.length*4),v=new DataView(encoded.buffer);fields.forEach((n,i)=>v.setUint32(i*4,n>>>0,true));
 return C.attachGuest(model(),image([...li(10,pointer),I(17,0,service),ECALL,HALT],pointer+encoded.length<=131072?[[pointer,encoded]]:[]),{ramBytes:131072,entry:0});
}
const cases=[
 [9,[24575,201,8191,16383,0,0]],[10,[24575,321,8191,16383,0,0,0,0]],
 [9,[24575,2,131071,16383,0,0]],[10,[24575,2,8191,131071,0,0,0,0]],
 [9,[131071,2,8191,16383,0,0]],[10,[131071,2,8191,16383,0,0,0,0]],
 [9,[0,0,0,0,0,0],131056],[10,[0,0,0,0,0,0,0,0],131056]];
for(const args of cases){const source=bad(...args),before=plain(source);
 await assert.rejects(C.runProcessorAsync(source,{instructions:5}),/GEOMETRIC_GUEST_RASTER_INVALID/);assert.equal(plain(source),before);}
for(const at of [82,85]){
 const {original}=rasterFixture(9,[24575,1,8191,16383,0,0]),inspection=C.inspect(original),
  observed=V.read(G.observeGeometry(original.scene.geometry,original.scene.time),{wordCount:inspection.words.length}),words=inspection.words.slice();
 words.set([65535,65535,65535],inspection.layout.segments.cpuDevices.offset+at);
 original.scene.geometry.localPositions=V.projectLocal(words,observed.layout,original.scene.geometry.localPositions,{preserveUnchanged:true});
 C.validateModel(original);const before=plain(original);
 await assert.rejects(C.runProcessorAsync(original,{instructions:5}),/GEOMETRIC_GUEST_RASTER_OVERFLOW/);assert.equal(plain(original),before);
}
""")

    def test_budget_boundaries_never_publish_a_paged_store_without_retiring_its_instruction(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(5,0,512),I(6,0,77),ST(5,6),HALT]),{ramBytes:4096,entry:0}),before=plain(source);
// Every clock observation advances deterministically. Sweep all boundaries
// around this short run instead of relying on one implementation call count.
for(let budget=1;budget<=70;budget++){
 let tick=0;const result=await C.runProcessorAsync(source,{instructions:3,budgetMs:budget,now:()=>tick++,yieldEvery:1}),
  value=u32(C.readGuestMemory(result.model,512,4));
 assert.equal(value,result.processor.retired===3?77:0,'budget '+budget+' published an unretired store');
 assert.equal(result.processor.pc,result.processor.retired*4);assert.equal(plain(source),before);
}
""")


    def test_addressed_guest_phases_match_full_observation_and_self_modified_fetch(self):
        self.run_js(r"""
const programs=[
 [I(1,0,9),I(2,0,-3),R(3,1,2,0,1),R(4,3,2,4,1),ST(0,4,512),I(10,0,512,2,3),HALT],
 [...li(1,HALT),ST(0,1,16),J(0,8),I(10,0,7),I(10,0,99),HALT],
 [I(17,0,3),ECALL,I(17,0,4),ECALL,ST(0,10,512),I(17,0,99),ECALL]];
for(const program of programs){
 let fast=C.attachGuest(model(),image(program),{ramBytes:4096,entry:0}),full=C.cloneModel(fast);
 for(let i=0;i<20;i++){
  fast=C.stepProcessor(fast,{execution:'prepared'}).model;full=C.stepProcessor(full,{execution:'reference'}).model;
  assert.equal(plain(fast),plain(full),'architectural state/coordinates differ after instruction '+i);
  if(C.inspectProcessor(fast).trapCode)break;
 }
}
""")

    def test_closing_guest_preserves_the_exact_learned_state_and_releases_paged_ram(self):
        self.run_js(r"""
const base=model(),before=C.inspect(base).words,guest=C.attachGuest(base,image([I(1,0,9),HALT])),run=await C.runProcessorAsync(guest,{instructions:10}),
 closed=C.detachGuest(run.model);
assert.equal(closed.schema,C.MODEL_SCHEMA);assert.equal(closed.machine,undefined);assert.equal(closed.memory,undefined);
assert.deepEqual(C.inspect(closed).words,before);assert.equal(closed.scene.geometry.clouds,9);assert.deepEqual(parameters(closed),parameters(base));
assert.equal(C.inspectProcessor(run.model).registers[1],9);assert.equal(run.model.memory.pages.length,1);
""")

    def test_file_commit_retires_once_and_stops_before_following_instruction_in_every_run_mode(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(10,0,99),I(17,0,12),ECALL,I(10,0,17),HALT]),{ramBytes:4096,entry:0});
for(const opts of [{},{continuous:true},{continuous:true,untilPause:true,shouldPause:()=>false},{execution:'reference',continuous:true}]){
 const progress=[],result=await C.runProcessorAsync(source,{instructions:20,...opts,onProgress:e=>progress.push(e.retiredInstructions)});
 assert.equal(result.stopReason,'FILE_COMMIT');assert.equal(result.fileCommit,true);assert.equal(result.receipt.fileCommit,true);
 assert.equal(result.processor.registers[10],0);assert.equal(result.processor.pc,12);assert.equal(result.processor.retired,3);
 assert.equal(result.retiredInstructions,3);assert.equal(result.attemptedInstructions,3);assert.deepEqual(progress,[1,2,3]);
 const resumed=await C.runProcessorAsync(result.model,{instructions:20,continuous:true});
 assert.equal(resumed.stopReason,'HALTED');assert.equal(resumed.processor.registers[10],17);assert.equal(resumed.fileCommit,undefined);
}
const atCall=(await C.runProcessorAsync(source,{instructions:2})).model,one=C.stepProcessor(atCall);
assert.equal(one.stopReason,'FILE_COMMIT');assert.equal(one.retiredInstructions,1);assert.equal(one.processor.pc,12);assert.equal(one.processor.registers[10],0);
let committed=0;
for(let budget=1;budget<=65;budget++){
 let tick=0;const result=await C.runProcessorAsync(source,{instructions:20,budgetMs:budget,now:()=>tick++});
 if(result.processor.retired===3){committed++;assert.equal(result.status,'PASS');assert.equal(result.stopReason,'FILE_COMMIT');assert.equal(result.receipt.fileCommit,true);}
 else{assert.equal(result.status,'BUDGET');assert.ok(result.processor.retired<3);assert.equal(result.receipt.fileCommit,undefined);}
}
assert.ok(committed>0,'deadline sweep must reach the retired file boundary');
""")

    def test_guest_file_archive_survives_closed_learning_cloning_resize_and_reopen_without_aliases(self):
        self.run_js(r"""
const start=C.FILE_MEMORY_START,program=[...li(1,start),...li(2,0x31534647),ST(1,2),I(2,0,1),ST(1,2,4),
 ...li(2,0x12345678),ST(1,2,8),...li(1,start+C.FILE_MEMORY_BYTES-4),ST(1,2),I(17,0,12),ECALL,HALT],
 base=model(),guest=C.attachGuest(base,image(program),{entry:0}),run=await C.runProcessorAsync(guest,{instructions:100}),closed=C.detachGuest(run.model),
 archive=structuredClone(closed.files),words=C.inspect(base).words,pose=G.observeGeometry(closed.scene.geometry,closed.scene.time).pose;
assert.equal(run.stopReason,'FILE_COMMIT');assert.deepEqual(closed.files.pages.map(p=>p.index),[start/4096,4095]);
assert.equal(closed.files.schema,C.FILE_MEMORY_SCHEMA);assert.equal(closed.files.byteLength,16777216);assert.equal(C.validateFiles(closed.files,{pose}),closed.files);
assert.deepEqual(C.inspect(closed).words,words);assert.equal(C.describe(closed).geometryBytes,S.sceneBytes(closed.scene)+2*3072*4);
assert.equal(C.describe(closed).files.reservedBytes,C.FILE_MEMORY_BYTES);
const usage=C.describe(closed).memoryUsage;assert.equal(usage.fileUsedBytes,8192);assert.equal(usage.fileCapacityBytes,C.FILE_MEMORY_BYTES);
assert.equal(usage.fileCoordinateBytes,2*3072*4);assert.equal(usage.totalUsedBytes,usage.usedBytes+8192);
assert.equal(usage.totalCapacityBits,usage.capacityBits+C.FILE_MEMORY_BYTES*8);assert.equal(usage.totalFreeBits,usage.totalCapacityBits-usage.totalUsedBits);
assert.notEqual(closed.files.pages[0].positions.buffer,run.model.memory.pages.find(p=>p.index===start/4096).positions.buffer);
const larger=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:512,layout:'central',distribution:'volume'}),{normalize:true}),.2),
 split={count:2,context:4,contexts:Uint16Array.of(0,1,2,3,1,2,3,4),targets:Uint16Array.of(4,5)},
 data={vocab:closed.vocab,context:4,train:split,validation:split},
 trained=await C.trainAsync(closed,data,{steps:2,validationExecution:'sequential'}),
 grown=await C.growCandidateAsync(closed,data,{steps:1,add:1,validationExecution:'sequential'}),
 variants=[C.cloneModel(closed),await C.cloneModelAsync(closed),C.migrateModel(closed),C.resizeScene(closed,larger),
 C.resizeContext(closed,8),C.attachProgram(closed,Uint32Array.of(HALT),{ramBytes:256}),
 C.forward(closed,[0,1,2,3]).model,(await C.predictAsync(closed,[0,1,2,3])).model,trained.model,grown.model];
for(const copy of variants){
 assert.deepEqual(copy.files,archive);assert.notEqual(copy.files.pages[0].positions.buffer,closed.files.pages[0].positions.buffer);
 const reopened=C.attachGuest(copy,image([HALT]),{entry:0});assert.equal(reopened.files,undefined);assert.equal(C.inspectProcessor(reopened).registers[2],start-16);
 assert.equal(u32(C.readGuestMemory(reopened,start+8,4)),0x12345678);assert.equal(u32(C.readGuestMemory(reopened,16777212,4)),0x12345678);
 assert.deepEqual(C.detachGuest(reopened).files,archive);
}
const pending=C.cloneModelAsync(closed);closed.files.pages[0].positions.fill(.1);closed.files.pages=[];
assert.deepEqual((await pending).files,archive,'async entry owns every file coordinate before yielding');
assert.deepEqual((await C.detachGuestAsync(run.model)).files,archive);
const stable=variants[0];assert.throws(()=>C.attachGuest(stable,image([HALT]),{ramBytes:4096,entry:0}),/FILES_RAM_INVALID/);
assert.throws(()=>C.attachGuest(stable,image([HALT]),{entry:start}),/FILES_IMAGE_OVERLAP/);
""")

    def test_guest_archive_admission_rejects_malformed_pages_and_ignores_old_heap_tail(self):
        self.run_js(r"""
const start=C.FILE_MEMORY_START,make=async words=>(await C.runProcessorAsync(C.attachGuest(model(),image(words),{entry:0}),{instructions:100})).model,
 oldHeap=await make([...li(1,start),I(2,0,77),ST(1,2),HALT]);
assert.equal(Object.hasOwn(C.detachGuest(oldHeap),'files'),false,'legacy heap coordinates are not a file system');
const guest=await make([...li(1,start),...li(2,0x31534647),ST(1,2),I(2,0,1),ST(1,2,4),HALT]),valid=C.detachGuest(guest);
for(const alter of [m=>m.files.pages[0].index--,m=>m.files.byteLength-=4096,m=>m.files.schema='bad',
 m=>m.files.pages.push({index:4095,positions:m.files.pages[0].positions}),
 m=>m.files.pages[0].positions[0]=NaN,m=>m.files.pages[0].positions[0]=.5,
 m=>{m.files.pages.push({index:4095,positions:m.files.pages[0].positions.slice()});m.files.pages.reverse();},m=>{m.schema=C.GUEST_MODEL_SCHEMA;m.machine=guest.machine;m.memory=guest.memory;},
 m=>{m.schema=C.LEGACY_MODEL_SCHEMA;delete m.axisBits;}]){
 const bad=structuredClone(valid);alter(bad);
 assert.throws(()=>C.validateModel(bad),/GEOMETRIC_|PAGED_/);
}
const badHeader=structuredClone(valid);badHeader.files.pages[0].positions.fill(.1);
assert.throws(()=>C.validateModel(badHeader),/FILES_HEADER_INVALID/);await assert.rejects(C.cloneModelAsync(badHeader),/FILES_HEADER_INVALID/);
const zero=C.detachGuest(C.attachGuest(model(),image([HALT])));assert.equal(Object.hasOwn(zero,'files'),false);
""")

    def test_guest_environment_emulates_unaligned_data_access_across_pages_atomically(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([...li(1,4094),...li(2,0xfedcba98),ST(1,2),I(3,1,0,2,3),I(4,1,1,1,3),HALT]),{ramBytes:8192,entry:0});
const before=plain(source),result=await C.runProcessorAsync(source,{instructions:30});
assert.equal(result.processor.registers[3],0xfedcba98);assert.equal(result.processor.registers[4],0xffffdcba);
assert.deepEqual(C.readGuestMemory(result.model,4094,4),Uint8Array.of(0x98,0xba,0xdc,0xfe));assert.equal(result.processor.trapCode,1);assert.equal(plain(source),before);
for(let budget=1;budget<=65;budget++){
 let tick=0;const part=await C.runProcessorAsync(source,{instructions:5,budgetMs:budget,now:()=>tick++}),bytes=C.readGuestMemory(part.model,4094,4);
 assert.deepEqual(bytes,part.processor.retired===5?Uint8Array.of(0x98,0xba,0xdc,0xfe):new Uint8Array(4));
}
const bad=C.attachGuest(model(),image([...li(1,8190),I(2,0,9),ST(1,2)]),{ramBytes:8192,entry:0}),fault=await C.runProcessorAsync(bad,{instructions:20});
assert.equal(fault.processor.trapCode,8);assert.deepEqual(C.readGuestMemory(fault.model,8188,4),new Uint8Array(4));
""")

    def test_live_input_is_committed_to_coordinate_queue_and_async_entry_owns_model(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(17,0,4),ECALL,ST(0,10,512),HALT]),{ramBytes:4096,entry:0}),before=plain(source);
let sent=false;const result=await C.runProcessorAsync(source,{instructions:20,inputEvents:slots=>{
 assert.ok(slots>=0&&slots<=32);if(sent)return [];sent=true;return [{key:13,pressed:true}];}});
assert.equal(u32(C.readGuestMemory(result.model,512,4)),0x8001000d);assert.equal(result.processor.devices[3],0);assert.equal(plain(source),before);
const asset=Uint8Array.of(1),hash=Buffer.from(await crypto.subtle.digest('SHA-256',asset)).toString('hex'),
 guest=C.attachGuest(model(),image([I(10,0,42),HALT]),{ramBytes:4096,entry:0,assetBytes:1,assetHash:hash});
const task=C.runProcessorAsync(guest,{instructions:10,asset});guest.memory.pages[0].positions.fill(.1);
const owned=await task;assert.equal(owned.processor.registers[10],42);assert.equal(owned.processor.trapCode,1);
await assert.rejects(C.runProcessorAsync(source,{instructions:1,inputEvents:()=>Array.from({length:33},()=>({key:1,pressed:true}))}),/GEOMETRIC_GUEST_INPUT_INVALID/);
assert.equal(plain(source),before);
""")

if __name__=='__main__':
    unittest.main()
