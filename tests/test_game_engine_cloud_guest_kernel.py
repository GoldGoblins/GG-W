"""Real compiled XYZ execution against the independent interpreted machine.

No Doom outcome is inferred from these short architectural fixtures. Only
owned RAM models and ArtifactBudget scratch are used; Main is never accessed.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_guest import HARNESS, RASTER_FIXTURES

PROJECT=Path(__file__).resolve().parents[1]
GUEST=PROJECT/'qml/components/engine/guest'
NODE=shutil.which('node')
NATIVE=r"""
import {readFile} from 'node:fs/promises';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const kernel=Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_KERNEL_TEST_FILE||'./qml/components/engine/guest/geometry_cpu.wasm'));
async function sameLogical(source,options={}){
 const before=plain(source),reference=await C.runProcessorAsync(source,{instructions:10000,yieldEvery:64,...options}),
  compiled=await C.runProcessorAsync(source,{instructions:10000,yieldEvery:64,...options,kernel});
 assert.deepEqual(C.inspect(compiled.model).words,C.inspect(reference.model).words,'all primary words, including learned neighbors');
 assert.deepEqual(compiled.processor.registers,reference.processor.registers);assert.deepEqual(compiled.processor.devices,reference.processor.devices);
 assert.deepEqual(compiled.model.memory.pages.map(p=>p.index),reference.model.memory.pages.map(p=>p.index));
 for(const page of reference.model.memory.pages){const at=page.index*4096;assert.deepEqual(C.readGuestMemory(compiled.model,at,4096),C.readGuestMemory(reference.model,at,4096),'page '+page.index);}
 for(const key of ['status','stopReason','pc','trapCode','trapValue','retiredInstructions'])assert.equal(compiled[key],reference[key],key);
 assert.equal(plain(source),before,'compiled or interpreted path mutated the caller');
 assert.equal(compiled.receipt.backend,'compiled-xyz');assert.ok(compiled.pagedMemory.nativeMemoryBytes>=4*1024*1024&&compiled.pagedMemory.nativeMemoryBytes<=128*1024*1024);
 return {reference,compiled};
}
function nativeInstance(source,bytes=kernel){
 const instance=new WebAssembly.Instance(bytes instanceof WebAssembly.Module?bytes:new WebAssembly.Module(bytes),{}),e=instance.exports,
  floats=(ptr,length)=>new Float32Array(e.memory.buffer,ptr,length),pose=G.observeGeometry(source.scene.geometry,source.scene.time).pose,
  neural=C.requiredWords(source.hidden,source.vocab.length,null,source.context);
 floats(e.primary_ptr(),source.scene.geometry.localPositions.length).set(source.scene.geometry.localPositions);
 floats(e.centers_ptr(),27).set(pose.centers);floats(e.frames_ptr(),81).set(pose.frames);
 assert.equal(e.configure(source.machine.ramBytes,source.scene.geometry.pointsPerCloud,neural,source.machine.clockHz,source.machine.assetBytes),0);
 for(const page of source.memory.pages)floats(e.page_ptr(page.index),3072).set(page.positions);
 return {e,get memory(){return e.memory.buffer;},floats,neural};
}
"""

DOOM_DECISION_FIXTURE=r"""
function decisionFixture({omitFirst=false,stale=false,spatial=false,world=false}={}){
 const records=[1,2,3].map(sequence=>({schema:'gg.guest-doom.observation.v1',sequence,
  gameTic:sequence*7,phase:'level',episode:1,map:1,health:100-sequence,ammo:40-sequence,kills:sequence-1,
  dead:false,levelComplete:false,x:-123456+sequence,y:654321-sequence,
  ...(spatial||world?{schema:'gg.guest-doom.observation.v2',angle:0xffffffff-sequence,clearance:[0,24,128,512,1024],
   enemy:[-90+sequence,64+sequence],target:[sequence,20-sequence,100-sequence,1000+sequence]}:{}),
  ...(world?{schema:'gg.guest-doom.observation.v3',world:[4,12,sequence-1,4-sequence,8-sequence,2,sequence-1,sequence===3?7:5,sequence*7],
   reference:[sequence,20-sequence,100-sequence,1000+sequence,2+sequence,2000+sequence,sequence-1,sequence]}:{})})),program=[I(17,0,11),ECALL],data=[];
 let consoleBoundary=0;
 for(let index=0;index<records.length;index++){
  const record=records[index],text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify({...record,...(stale&&index===0?{gameTic:0}:{})})+'\n');
  if(!(omitFirst&&index===0)){
   data.push([1024+index*1024,text]);program.push(...li(10,1024+index*1024),...li(11,text.length),I(17,0,5),ECALL);
   if(index===0)consoleBoundary=program.length;
  }
  program.push(...li(10,4096),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(16,0,record.gameTic),I(17,0,2),ECALL);
  if(index===0)program.push(I(17,0,4),ECALL,I(5,0,512),ST(5,10));
 }
 program.push(HALT);data.push([4096,Uint8Array.from([255,0,0,255,0,255,0,255])]);
 return {source:C.attachGuest(model(),image(program,data),{ramBytes:8192,entry:0}),records,consoleBoundary};
}
"""


class GuestKernelArtifactTests(unittest.TestCase):
    def test_compiled_artifact_is_bound_to_source_and_strict_fp_build_manifest(self):
        manifest=json.loads((GUEST/'geometry_cpu.json').read_text(encoding='utf-8'))
        source=(GUEST/'geometry_cpu.c').read_bytes();compiled=(GUEST/'geometry_cpu.wasm').read_bytes()
        self.assertEqual(manifest['schema'],'gg.geometric-cpu.kernel.v1')
        self.assertEqual(hashlib.sha256(source).hexdigest(),manifest['sourceSha256'])
        self.assertEqual(hashlib.sha256(compiled).hexdigest(),manifest['sha256'])
        self.assertEqual(len(compiled),manifest['bytes']);self.assertEqual(compiled[:8],b'\0asm\1\0\0\0')
        self.assertFalse(manifest['fastMath']);self.assertEqual(manifest['floatingContract'],'off');self.assertFalse(manifest['mathErrno'])
        self.assertEqual(manifest['initialMemoryBytes'],4*1024*1024);self.assertEqual(manifest['maxMemoryBytes'],128*1024*1024)


@unittest.skipUnless(NODE,'Installed Node required')
class GuestKernelTests(unittest.TestCase):
    def test_v4_wait_reference_roundtrips_without_extending_legacy_world_contract(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {parseDoomObservation}=await import('./qml/components/engine/RelationCloudGuestKernel.js'),
 base=decisionFixture({world:true}).records[0],line=value=>'GG_DOOM_OBS:'+JSON.stringify(value)+'\n',
 waiting={...base,schema:'gg.guest-doom.observation.v4',execution:[1,7,1],reference:[7,-15,40,341,2,326,0,9]},
 parsed=parseDoomObservation(line(waiting));
assert.ok(line(waiting).length<=768);assert.deepEqual(parsed,waiting);
assert.notEqual(parsed.reference,waiting.reference);parsed.reference[0]=0;
assert.equal(waiting.reference[0],7,'The kernel owns the admitted native WAIT reference');
for(const role of [1,6,7]){
 const next={...waiting,reference:[...waiting.reference]};next.reference[0]=role;
 assert.deepEqual(parseDoomObservation(line(next)),next,'USE, WAIT and WALK share the unchanged bounded reference shape');
}
assert.throws(()=>parseDoomObservation(line({...base,reference:[...waiting.reference]})),/OBSERVATION_INVALID/,
 'Legacy V3 does not acquire the new native mechanism role');
const invalid={...waiting,reference:[...waiting.reference]};invalid.reference[0]=8;
assert.throws(()=>parseDoomObservation(line(invalid)),/OBSERVATION_INVALID/);
""")

    def test_world_doom_parser_preserves_partial_coverage_and_owns_bounded_references(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {parseDoomObservation}=await import('./qml/components/engine/RelationCloudGuestKernel.js'),
 {admitDoomObservation}=await import('./qml/components/engine/RelationCloudDoomPolicy.js'),
 record=decisionFixture({world:true}).records[0],line=value=>'GG_DOOM_OBS:'+JSON.stringify(value)+'\n';
assert.equal(Object.keys(record).length,19);assert.ok(line(record).length<=768);
for(const legacy of [decisionFixture().records[0],decisionFixture({spatial:true}).records[0]])
 assert.deepEqual(parseDoomObservation(line(legacy)),legacy,'Legacy observations retain their original exact schema');
const original=structuredClone(record),admitted=admitDoomObservation(record),parsed=parseDoomObservation(line(record));
assert.deepEqual(parsed,record);
for(const key of ['clearance','enemy','target','world','reference']){
 assert.notEqual(admitted[key],record[key],key+' admission must own nested storage');
 assert.notEqual(parsed[key],record[key],key+' parsing must own nested storage');
 admitted[key].fill(0);parsed[key].length=0;
}assert.deepEqual(record,original);assert.deepEqual(parseDoomObservation(line(record)),original);
for(const coverage of [0,1,3,5,6,7]){const value={...record,world:[...record.world]};value.world[7]=coverage;
 assert.deepEqual(parseDoomObservation(line(value)),value,'Partial coverage must remain partial, never inferred complete');}
for(const boundary of [
 {phase:'menu',world:[0,0,-1,0,0,0,0,0,0],reference:null},
 {world:[65535,65535,65534,8192,8192,131070,63,7,record.gameTic],reference:[6,180,65535,0xffffffff,5,0xffffffff,7,4096]},
 {world:[4,12,-1,3,7,2,0,1,record.gameTic],reference:[6,0,120,1,2,1,0,4096]},
 {reference:[1,-180,0,1,2,1,0,0]}
])assert.deepEqual(parseDoomObservation(line({...record,...boundary})),{...record,...boundary});
const rejected=value=>assert.throws(()=>parseDoomObservation(line(value)),/OBSERVATION_INVALID/);
for(const invalid of [null,{},[],Array(8).fill(0),Array(10).fill(0),new Uint32Array(9)])rejected({...record,world:invalid});
for(const [index,values]of [[0,[-1,65536]],[1,[-1,65536]],[2,[-2,4,65535]],[3,[-1,8193]],
 [4,[-1,8193]],[5,[-1,131071]],[6,[-1,64]],[7,[-1,8]],[8,[-1,record.gameTic+1]]])
 for(const value of [...values,true,.5]){const world=[...record.world];world[index]=value;rejected({...record,world});}
for(const invalid of [false,{},[],Array(7).fill(0),Array(9).fill(0),new Uint32Array(8)])rejected({...record,reference:invalid});
for(const [index,values]of [[0,[0,7]],[1,[-181,181]],[2,[-1,65536]],[3,[0,0x100000000]],
 [4,[1,6]],[5,[0,0x100000000]],[6,[-1,8]],[7,[-1,4097]]])
 for(const value of [...values,true,.5]){const reference=[...record.reference];reference[index]=value;rejected({...record,reference});}
for(const missing of ['world','reference']){const value={...record};delete value[missing];rejected(value);}
for(const extra of [{extra:1},{schema:'gg.guest-doom.observation.v2'},{schema:'gg.guest-doom.observation.v1'}])rejected({...record,...extra});
const text=line(record),padded=text.slice(0,-1)+' '.repeat(768-text.length)+'\n';assert.equal(padded.length,768);
assert.deepEqual(parseDoomObservation(padded),record);assert.throws(()=>parseDoomObservation(padded.slice(0,-1)+' \n'),/OBSERVATION_INVALID/);
assert.throws(()=>parseDoomObservation(text.replace('"world":','"wo\\u0072ld":[],"world":')),/OBSERVATION_INVALID/);
assert.throws(()=>parseDoomObservation(text.replace('"reference":','"refe\\u0072ence":null,"reference":')),/OBSERVATION_INVALID/);
""")

    def test_world_compiled_decisions_keep_reference_sequence_and_final_arrays_owned(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {source,records}=decisionFixture({world:true}),before=plain(source),learned=parameters(source);let calls=0,previous;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 onDecision:async(event,{signal})=>{
  const index=calls++;assert.deepEqual(event.observation,records[index]);assert.equal(signal.aborted,false);
  assert.equal(event.observation.sequence,event.frame.sequence);assert.equal(event.observation.gameTic,event.frame.gameTic);
  assert.equal(event.observation.world[8],event.frame.gameTic);
  if(previous){assert.notEqual(event.observation.world,previous.world);assert.notEqual(event.observation.reference,previous.reference);}
  previous=event.observation;event.observation.world.fill(0);event.observation.reference.length=0;
  await new Promise(resolve=>setImmediate(resolve));return index===2?{stop:true}:undefined;
 }});
assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(result.receipt.decisionCount,3);
assert.equal(calls,3);assert.equal(result.frame.sequence,3);assert.deepEqual(result.observation,records[2]);
assert.equal(result.observation.world[7],7);assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),before);
const expected='GG_DOOM_OBS:'+JSON.stringify(records[2])+'\n',stored=C.readGuestMemory(result.model,3072,new TextEncoder().encode(expected).length);
assert.equal(new TextDecoder().decode(stored),expected,'Callback reference mutation cannot rewrite the actual guest world record');
previous.world.fill(999);previous.reference.push(7);assert.deepEqual(result.observation,records[2]);
""")

    def test_spatial_doom_parser_preserves_legacy_and_admits_only_bounded_owned_v2_arrays(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {parseDoomObservation}=await import('./qml/components/engine/RelationCloudGuestKernel.js'),
 {admitDoomObservation}=await import('./qml/components/engine/RelationCloudDoomPolicy.js'),
 legacy=decisionFixture().records[0],record=decisionFixture({spatial:true}).records[0],
 line=value=>'GG_DOOM_OBS:'+JSON.stringify(value)+'\n';
assert.equal(Object.keys(legacy).length,13);assert.equal(Object.keys(record).length,17);
assert.deepEqual(parseDoomObservation(line(legacy)),legacy);assert.deepEqual(parseDoomObservation(line(record)),record);
const original=structuredClone(record),owned=admitDoomObservation(record),again=parseDoomObservation(line(record));
assert.notEqual(owned.clearance,record.clearance);assert.notEqual(owned.enemy,record.enemy);assert.notEqual(owned.target,record.target);
owned.clearance[0]=1000;owned.enemy[0]=0;owned.target[3]=2;assert.deepEqual(record,original);
again.clearance.fill(7);again.enemy.push(9);again.target.length=0;assert.deepEqual(parseDoomObservation(line(record)),original);
for(const boundary of [
 {angle:0,clearance:[0,0,0,0,0],enemy:null,target:null},
 {angle:0xffffffff,clearance:[1024,1024,1024,1024,1024],enemy:[-180,0],target:[1,-180,0,1]},
 {enemy:[180,2048],target:[5,180,2048,0xffffffff]}])
 assert.deepEqual(parseDoomObservation(line({...record,...boundary})),{...record,...boundary});
const base=line(record),padded=base.slice(0,-1)+' '.repeat(768-base.length)+'\n';assert.equal(padded.length,768);
assert.deepEqual(parseDoomObservation(padded),record);assert.throws(()=>parseDoomObservation(padded.slice(0,-1)+' \n'),/OBSERVATION_INVALID/);
assert.deepEqual(parseDoomObservation(base.replace('"angle":','"a\\u006egle":')),record,'A unique escaped JSON key retains its decoded field meaning');
const changes=[{schema:'gg.guest-doom.observation.v3'},{schema:'gg.guest-doom.observation.v1'},
 {extra:1},{angle:-1},{angle:0x100000000},{angle:1.5},{angle:true},{angle:null},
 {clearance:[]},{clearance:[0,1,2,3]},{clearance:[0,1,2,3,4,5]},{clearance:[0,1,2,3,-1]},
 {clearance:[0,1,2,3,1025]},{clearance:[0,1,2,3,1.5]},{clearance:[0,1,2,3,NaN]},
 {clearance:[0,1,2,3,true]},{clearance:{}},{clearance:new Uint16Array(5)},
 {enemy:[]},{enemy:[0]},{enemy:[0,1,2]},{enemy:[-181,0]},{enemy:[181,0]},
 {enemy:[0,-1]},{enemy:[0,2049]},{enemy:[0,1.5]},{enemy:[true,1]},{enemy:[0,true]},{enemy:'none'},
 {target:[]},{target:[1,0,1]},{target:[1,0,1,1,1]},{target:[0,0,0,1]},{target:[6,0,0,1]},
 {target:[1,-181,0,1]},{target:[1,181,0,1]},{target:[1,0,-1,1]},{target:[1,0,2049,1]},
 {target:[1,0,0,0]},{target:[1,0,0,-1]},{target:[1,0,0,0x100000000]},{target:[1,0,0,1.5]},
 {target:[1,0,0,true]},{target:{kind:1,bearing:0,distance:0,id:1}}];
for(const change of changes)assert.throws(()=>parseDoomObservation(line({...record,...change})),/OBSERVATION_INVALID/,JSON.stringify(change));
for(const missing of ['angle','clearance','enemy','target']){const value={...record};delete value[missing];
 assert.throws(()=>parseDoomObservation(line(value)),/OBSERVATION_INVALID/);}
for(const text of [base.replace('"angle":4294967294','"angle":1,"angle":4294967294'),
 base.replace('"angle":4294967294','"a\\u006egle":1,"angle":4294967294'),
 line(legacy).replace('"sequence":1','"seque\\u006ece":2,"sequence":1')])
 assert.throws(()=>parseDoomObservation(text),/OBSERVATION_INVALID/,'Decoded duplicate keys must be rejected');
""")

    def test_spatial_decision_arrays_are_owned_through_await_stop_and_canonical_resume(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {source,records}=decisionFixture({spatial:true}),original=plain(source),learned=parameters(source);let first=null,calls=0;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 onFrame:frame=>frame.pixels.fill(7),onDecision:async(event,{signal})=>{
  const index=calls++;assert.deepEqual(event.observation,records[index]);assert.equal(signal.aborted,false);
  assert.equal(event.observation.sequence,event.frame.sequence);assert.equal(event.observation.gameTic,event.frame.gameTic);
  assert.deepEqual(Array.from(event.frame.pixels),[255,0,0,255,0,255,0,255]);
  if(index===0){first=event;event.observation.clearance.fill(0);event.observation.enemy[0]=180;event.observation.target[3]=0;
   event.frame.pixels.fill(0);await new Promise(resolve=>setTimeout(resolve,5));return {events:[{key:173,pressed:true}]};}
  assert.notEqual(event.observation.clearance,first.observation.clearance);assert.notEqual(event.observation.enemy,first.observation.enemy);
  assert.notEqual(event.observation.target,first.observation.target);event.observation.clearance[0]=1;event.observation.enemy.push(99);
  event.observation.target.length=0;return {events:[{key:173,pressed:false}],stop:true};
 }});
assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(calls,2);assert.equal(result.receipt.decisionCount,2);
assert.deepEqual(result.observation,records[1]);assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),original);
const text=new TextDecoder().decode(C.readGuestMemory(result.model,2048,new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify(records[1])+'\n').length));
assert.equal(text,'GG_DOOM_OBS:'+JSON.stringify(records[1])+'\n','Mutating decision arrays never rewrites guest observation memory');
const saved=await packModel(result.model),loaded=(await unpackModel(saved.bytes)).model;
result.observation.clearance.fill(999);result.observation.enemy[0]=0;result.observation.target[3]=1;
const resumed=await C.runProcessorAsync(loaded,{kernel,continuous:true,instructions:10000,guestNow:()=>0});
assert.equal(resumed.stopReason,'HALTED');assert.equal(resumed.frame.sequence,3);assert.deepEqual(resumed.observation,records[2]);
assert.deepEqual(parameters(resumed.model),learned);assert.equal(plain(source),original);
""")

    def test_spatial_pending_decision_pause_owns_arrays_and_discards_late_actions(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {source,records}=decisionFixture({spatial:true}),original=plain(source),learned=parameters(source);
let calls=0,pause=false,signal,late;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 shouldPause:()=>pause,onDecision:(event,context)=>{
  assert.deepEqual(event.observation,records[calls]);assert.equal(event.observation.sequence,event.frame.sequence);calls++;
  if(calls===1)return {events:[{key:173,pressed:true}]};if(calls===2)return;
  signal=context.signal;event.observation.clearance.fill(3);event.observation.enemy.fill(0);event.observation.target.fill(0);
  setTimeout(()=>pause=true,5);return new Promise(resolve=>late=resolve);
 }});
assert.equal(result.stopReason,'PAUSED');assert.equal(result.status,'PASS');assert.equal(calls,3);assert.equal(result.receipt.decisionCount,2);
assert.equal(result.frame.sequence,3);assert.deepEqual(result.observation,records[2]);assert.ok(signal.aborted);
assert.equal(result.receipt.releasedDecisionKeys,1);const device=result.processor.devices,
 queued=Array.from({length:device[3]},(_,i)=>{const at=4+((device[2]+i)%32)*2;return device[at]+65536*device[at+1];});
assert.ok(queued.includes(0x800000ad),'The held AI key is released in the finalized coordinate queue');
assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),original);const frozen=plain(result.model),observation=structuredClone(result.observation);
late({events:[{key:173,pressed:true}]});await new Promise(resolve=>setImmediate(resolve));
assert.equal(plain(result.model),frozen);assert.deepEqual(result.observation,observation);assert.equal(plain(source),original);
""")

    def test_doom_observation_parser_has_exact_bounded_actual_state_schema(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {parseDoomObservation}=await import('./qml/components/engine/RelationCloudGuestKernel.js'),record=decisionFixture().records[0],
 line=value=>'GG_DOOM_OBS:'+JSON.stringify(value)+'\n';
assert.deepEqual(parseDoomObservation(line(record)),record);
for(const change of [{sequence:0},{gameTic:-1},{phase:'win-guessed'},{health:NaN},{ammo:-2},{kills:-1},{dead:1},{x:2147483648},{extra:1}])
 assert.throws(()=>parseDoomObservation(line({...record,...change})),/OBSERVATION_INVALID/);
for(const text of ['GG_DOOM_OBS:{}\n',line(record).slice(0,-1),line(record).replace('"sequence":1','"sequence":1,"sequence":1'),
 'GG_DOOM_OBS:'+JSON.stringify({...record,schema:'x'.repeat(600)})+'\n'])assert.throws(()=>parseDoomObservation(text),/OBSERVATION_INVALID/);
""")

    def test_fresh_doom_decisions_are_awaited_owned_and_stop_at_exact_canonical_boundary(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {source,records}=decisionFixture(),before=plain(source),learned=parameters(source);let release,entered=false,calls=0,finished=false;
const gate=new Promise(resolve=>release=resolve),run=C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 onFrame:frame=>frame.pixels.fill(7),onDecision:async(event,{signal})=>{
  const at=calls++;assert.equal(event.schema,'gg.guest-doom.decision.v1');assert.deepEqual(event.observation,records[at]);
  assert.equal(event.observation.sequence,event.frame.sequence);assert.equal(event.observation.gameTic,event.frame.gameTic);
  assert.deepEqual(Array.from(event.frame.pixels),[255,0,0,255,0,255,0,255]);assert.equal(signal.aborted,false);
  if(at===0){entered=true;event.observation.health=999;event.frame.pixels.fill(0);await gate;return {events:[{key:173,pressed:true}]};}
  return {events:[{key:173,pressed:false}],stop:true};
 }});run.then(()=>finished=true);
for(let turn=0;turn<1000&&!entered;turn++)await new Promise(resolve=>setImmediate(resolve));assert.ok(entered);
await new Promise(resolve=>setTimeout(resolve,10));assert.equal(calls,1);assert.equal(finished,false);assert.equal(plain(source),before);
release();const result=await run;assert.equal(result.stopReason,'DECISION');assert.equal(result.status,'PASS');
assert.equal(result.receipt.decisionCount,2);assert.equal(result.receipt.missingObservationFrames,0);assert.ok(result.receipt.decisionWaitMs>=10);
assert.deepEqual(result.observation,records[1]);assert.equal(result.console,'');assert.equal(u32(C.readGuestMemory(result.model,512,4)),0x800100ad);
assert.equal(result.processor.devices[3],1,'The key release is committed to the current XYZ input queue before stop');
assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),before);
const continuation=await C.runProcessorAsync(result.model,{kernel,continuous:true,instructions:10000,guestNow:()=>0});
assert.equal(continuation.stopReason,'HALTED');assert.equal(continuation.frame.sequence,3);assert.deepEqual(continuation.observation,records[2]);
""")

    def test_decision_pause_cancel_and_budget_abort_pending_callback_and_ignore_late_keys(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
for(const mode of ['pause','cancel','budget']){
 const {source}=decisionFixture(),before=plain(source);let requested=false,signal,late,clock=0;
 const run=C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,now:()=>clock,budgetMs:10,
  shouldPause:()=>mode==='pause'&&requested,shouldCancel:()=>mode==='cancel'&&requested,
  onDecision:(_event,context)=>{signal=context.signal;setTimeout(()=>{requested=true;if(mode==='budget')clock=20;},5);
   return new Promise(resolve=>late=resolve);}});
 if(mode==='cancel')await assert.rejects(run,/GEOMETRIC_CANCELLED/);
 else{const result=await run,kept=plain(result.model);assert.equal(result.stopReason,mode==='pause'?'PAUSED':'BUDGET');
  assert.equal(result.status,mode==='pause'?'PASS':'BUDGET');assert.equal(result.processor.devices[3],0);
  late({events:[{key:173,pressed:true}]});await new Promise(resolve=>setImmediate(resolve));assert.equal(plain(result.model),kept);}
 assert.ok(signal.aborted);late({events:[{key:173,pressed:true}]});assert.equal(plain(source),before);
}
""")

    def test_decision_wait_is_not_game_time_and_pause_releases_only_agent_owned_keys(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
for(const humanKey of [65,173]){
 const {source}=decisionFixture();let tick=0,pause=false,calls=0,sent=false,signal;
 const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>tick,
  shouldPause:()=>pause,inputEvents:()=>sent?[]:(sent=true,[{key:humanKey,pressed:true}]),
  onDecision:async(_event,context)=>{signal=context.signal;
   tick+=10000;
   if(calls++===0){await new Promise(resolve=>setTimeout(resolve,5));return {events:[{key:173,pressed:true}]};}
   setTimeout(()=>pause=true,5);return new Promise(()=>{});
  }});
 assert.equal(result.stopReason,'PAUSED');assert.ok(signal.aborted);assert.equal(calls,2);assert.ok(result.receipt.decisionWaitMs>=10);
 const d=result.processor.devices,active=d[88]+65536*d[89]+4294967296*d[90];
 assert.equal(active,0,'The20seconds spent inside paused policy decisions must not advance Doom time');
 const queued=Array.from({length:d[3]},(_,i)=>{const at=4+((d[2]+i)%32)*2;return d[at]+65536*d[at+1];});
 if(humanKey===173){assert.equal(result.receipt.releasedDecisionKeys,0);assert.ok(!queued.includes(0x800000ad),'AI must never release the human-held key');}
 else{assert.equal(result.receipt.releasedDecisionKeys,1);assert.ok(queued.includes(0x800000ad),'An aborted second decision still releases the earlier AI key');
  assert.ok(!queued.includes(0x80000041),'Human keyA is outside the AI release set');}
}
""")

    def test_valid_decision_queue_backpressure_returns_current_canonical_game_without_partial_keys(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const {source,records}=decisionFixture(),before=plain(source),learned=parameters(source);let sent=false,calls=0;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 inputEvents:()=>sent?[]:(sent=true,Array.from({length:32},(_,i)=>({key:65+i,pressed:true}))),
 onDecision:()=>{calls++;return {events:[{key:173,pressed:true}]};}});
assert.equal(calls,1);assert.equal(result.status,'PASS');assert.equal(result.stopReason,'INPUT_BACKPRESSURE');
assert.ok(result.retiredInstructions>0);assert.equal(result.frame.sequence,1);assert.deepEqual(result.observation,records[0]);
assert.equal(result.processor.devices[3],32);assert.equal(result.receipt.releasedDecisionKeys,0);
assert.deepEqual(C.readGuestFrame(result.model).pixels,result.frame.pixels);assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),before);
""")

    def test_resumed_mid_present_recovers_one_unpaired_frame_and_rejects_stale_or_missing_telemetry(self):
        self.run_js(DOOM_DECISION_FIXTURE+r"""
const fixture=decisionFixture(),part=await C.runProcessorAsync(fixture.source,{kernel,continuous:true,instructions:fixture.consoleBoundary,guestNow:()=>0});
assert.equal(part.frame,null);assert.deepEqual(part.observation,fixture.records[0]);
const packed=await packModel(part.model),loaded=(await unpackModel(packed.base64)).model;let calls=0;
const resumed=await C.runProcessorAsync(loaded,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
 onDecision:event=>{calls++;assert.deepEqual(event.observation,fixture.records[1]);return {stop:true};}});
assert.equal(calls,1);assert.equal(resumed.stopReason,'DECISION');assert.equal(resumed.receipt.missingObservationFrames,1);
for(const stale of [false,true]){
 const {source}=decisionFixture({stale}),old=plain(source);let calls=0;
 if(!stale){const bytes=new Uint8Array(8),program=[];for(let i=0;i<2;i++)program.push(...li(10,512),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL);
  const legacy=C.attachGuest(model(),image([...program,HALT],[[512,bytes]]),{ramBytes:8192,entry:0}),
   result=await C.runProcessorAsync(legacy,{kernel,continuous:true,instructions:10000,onDecision:()=>calls++});
  assert.equal(result.stopReason,'OBSERVATION_UNAVAILABLE');assert.equal(result.receipt.missingObservationFrames,1);assert.equal(result.observation,null);
 }else{const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,onDecision:()=>calls++});
  assert.equal(result.stopReason,'OBSERVATION_UNAVAILABLE');assert.equal(result.receipt.missingObservationFrames,0);}
 assert.equal(calls,0);assert.equal(plain(source),old);
}
for(const response of [null,{events:new Array(33).fill({key:173,pressed:true})},{events:[{key:65536,pressed:true}]},{stop:1},{extra:true}]){
 const {source}=decisionFixture(),old=plain(source);await assert.rejects(C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,onDecision:()=>response}),/GUEST_(DECISION|INPUT|KEY)_INVALID/);
 assert.equal(plain(source),old);
}
assert.equal((await C.runProcessorAsync(decisionFixture().source,{kernel,continuous:true,instructions:10000,guestNow:()=>0})).stopReason,'HALTED');
""")

    def test_file_commit_is_one_retired_boundary_and_continues_exactly_after_ack(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(17,0,12),ECALL,I(1,0,9),HALT]),{ramBytes:8192,entry:0}),
 reference=await C.runProcessorAsync(source,{instructions:20,continuous:true}),
 native=await C.runProcessorAsync(source,{kernel,instructions:20,continuous:true});
for(const r of [reference,native]){assert.equal(r.status,'PASS');assert.equal(r.stopReason,'FILE_COMMIT');assert.equal(r.fileCommit,true);
 assert.equal(r.receipt.fileCommit,true);assert.equal(r.retiredInstructions,2);assert.equal(r.pc,8);assert.equal(r.processor.registers[10],0);}
assert.deepEqual(C.inspect(native.model).words,C.inspect(reference.model).words);
const a=await C.runProcessorAsync(native.model,{kernel,instructions:20,continuous:true}),
 b=await C.runProcessorAsync(reference.model,{instructions:20,continuous:true});
assert.equal(a.stopReason,'HALTED');assert.equal(a.processor.registers[1],9);assert.deepEqual(C.inspect(a.model).words,C.inspect(b.model).words);
""")

    def test_long_context_large_learner_uses_exact_native_cpu_offsets_and_continuation(self):
        self.run_js(r"""
for(const context of [8,16]){
 const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:768,layout:'central',distribution:'volume'}),{normalize:true}),.2),
  base=C.createModel(scene,model().vocab,{hidden:128,context,seed:42}),
  program=image([I(17,0,4),ECALL,...li(2,4094),I(1,0,77),ST(2,1),I(3,2,0,2,3),HALT]),
  source=C.enqueueGuestInputs(C.attachGuest(base,program,{ramBytes:8192,entry:0}),[{key:38,pressed:true}]),
  learned=parameters(source),{reference,compiled}=await sameLogical(source);
 assert.deepEqual(parameters(compiled.model),learned);assert.equal(compiled.processor.registers[3],77);
 assert.equal(compiled.processor.registers[10],(0x80010000|38)>>>0);assert.equal(compiled.model.context,context);
 const native=nativeInstance(source);assert.equal(native.neural,C.requiredWords(128,64,null,context));
 const loaded=(await unpackModel((await packModel(compiled.model)).bytes)).model,
  resumed=await C.runProcessorAsync(loaded,{instructions:1,kernel}),expected=await C.runProcessorAsync(reference.model,{instructions:1});
 assert.deepEqual(C.inspect(resumed.model).words,C.inspect(expected.model).words);assert.deepEqual(parameters(resumed.model),learned);
}
""",timeout=90)

    def run_js(self,source,timeout=60):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module'],input=HARNESS+NATIVE+source,cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=timeout)
            scratch.check_budget();self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_module_has_no_host_imports_and_configuration_is_bounded(self):
        self.run_js(r"""
const module=new WebAssembly.Module(kernel);assert.deepEqual(WebAssembly.Module.imports(module),[]);
const e=new WebAssembly.Instance(module,{}).exports;assert.equal(e.memory.buffer.byteLength,4*1024*1024);
for(const name of ['primary_ptr','centers_ptr','frames_ptr','page_ptr','present_ptr','dirty_ptr','io_ptr','event_ptr','error_ptr',
 'configure','run','read_bytes','write_bytes','finish_asset','enqueue_key','retired_count','attempted_count','pc_value','key_slots','frames_count','raster_pixels','raster_calls','advance_clock','clock_enabled'])assert.equal(typeof e[name],'function',name);
assert.ok(e.run(1)<0,'unconfigured execution must reject');
for(const args of [[4095,256,1393,1000000,0],[16*1024*1024+4096,256,1393,1000000,0],
 [4096,2048,1393,1000000,0],[4096,256,0xffffffff,1000000,0],[4096,256,1393,999,0]])assert.ok(e.configure(...args)<0);
""")

    def test_control_transition_matches_literal_calls_and_old_kernel_on_noisy_xyz_and_carries(self):
        self.run_js(r"""
const candidateModule=new WebAssembly.Module(kernel),baselineModule=process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE
 ?new WebAssembly.Module(Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE))):candidateModule;
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice();
function identical(a,b,source,label){
 assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),
  raw(b,b.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+label);
 assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(b,b.e.present_ptr(),4096),'page inventory, '+label);
 for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
  assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'all raw page XYZ, '+label);
 assert.equal(a.e.pc_value(),b.e.pc_value(),label);assert.equal(a.e.retired_count(),b.e.retired_count(),label);
 assert.equal(a.e.attempted_count(),b.e.attempted_count(),label);
 assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'errors, '+label);
}
const installation=model().scene;
for(let offset=0;offset<9;offset++){
 const base=C.createModel(installation,Array.from({length:32+offset},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42});
 for(const counter of [0,65520,2**32-16,2**40-16,2**44-16,2**48-200]){
  const source=C.attachGuest(base,image([I(31,31,1),I(1,1,1),J(0,-8)]),{ramBytes:8192,entry:0}),
   neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
   capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200});
  for(let limb=0;limb<3;limb++)capture.words[neural+69+limb]=Math.floor(counter/2**(limb*16))%65536;
  source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
  for(let at=0;at<source.scene.geometry.localPositions.length;at++)
   source.scene.geometry.localPositions[at]+=((at%3)-1)*1e-7;
  C.validateModel(source);const untouched=source.scene.geometry.localPositions.slice();
  for(const limit of [0,1,3,97]){
   const batched=nativeInstance(source,candidateModule),literal=nativeInstance(source,baselineModule),label=offset+':'+counter+':'+limit;
   assert.equal(batched.e.run(limit),0,label);
   for(let i=0;i<limit;i++)assert.equal(literal.e.run(1),0,label);
   identical(batched,literal,source,label);
   assert.equal(batched.e.retired_count(),counter+limit,label);
  }
  assert.deepEqual(source.scene.geometry.localPositions,untouched,'caller coordinates remain owned');
 }
}
""",timeout=120)

    def test_control_transition_preserves_fault_order_zero_work_and_host_control_edits(self):
        self.run_js(r"""
const baseline=process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE
 ?Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE)):kernel;
const bytes=n=>new Uint8Array(n.memory,n.e.primary_ptr(),model().scene.geometry.localPositions.byteLength).slice();
function changed(source,edit){
 const neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200});
 edit(capture.words,neural);source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 return neural;
}
for(const stopped of [false,true])for(const instruction of [HALT,0xffffffff,I(1,0,1)]){
 const source=C.attachGuest(model(),image([instruction]),{ramBytes:4096,entry:0}),neural=changed(source,(words,n)=>{if(stopped)words[n+66]=1;}),
  lastCounterPoint=Math.floor(((neural+69)*16+47)/36),physical=(lastCounterPoint%9)*source.scene.geometry.pointsPerCloud+Math.floor(lastCounterPoint/9),
  a=nativeInstance(source),b=nativeInstance(source,baseline);
 for(const n of [a,b])new Float32Array(n.memory,n.e.primary_ptr()+physical*12,3).fill(0);
 assert.equal(a.e.run(0),0);assert.equal(b.e.run(0),0,'zero work must not inspect damaged controls');
 const ar=a.e.run(1),br=b.e.run(1);assert.equal(ar,br);
 if(stopped||instruction!==I(1,0,1)){assert.equal(ar,1);assert.equal(new Uint32Array(a.memory,a.e.error_ptr(),4)[0],0,
  'an existing/architectural trap must precede unrelated counter admission');}
 else assert.ok(ar<0,'a retiring instruction must inspect its counter');
 assert.equal(a.e.attempted_count(),b.e.attempted_count());assert.deepEqual(bytes(a),bytes(b));
}
const source=C.attachGuest(model(),image([I(31,31,1),J(0,-4)]),{ramBytes:8192,entry:0}),a=nativeInstance(source),b=nativeInstance(source,baseline);
assert.equal(a.e.run(7),0);for(let i=0;i<7;i++)assert.equal(b.e.run(1),0);
for(const n of [a,b]){
 const live=C.cloneModel(source);live.scene.geometry.localPositions.set(new Float32Array(n.memory,n.e.primary_ptr(),live.scene.geometry.localPositions.length));
 changed(live,(words,neural)=>{words[neural+62]=65530;words[neural+63]=0;words[neural+64]=0;words[neural+65]=0;
  words[neural+69]=65530;words[neural+70]=3;words[neural+71]=0;});
 new Float32Array(n.memory,n.e.primary_ptr(),live.scene.geometry.localPositions.length).set(live.scene.geometry.localPositions);
 new DataView(n.memory,n.e.io_ptr(),4).setUint32(0,I(31,31,2),true);assert.equal(n.e.write_bytes(0,4),0);
}
assert.equal(a.e.run(100),0);for(let i=0;i<100;i++)assert.equal(b.e.run(1),0);
assert.equal(a.e.retired_count(),3*65536+65530+100);assert.deepEqual(bytes(a),bytes(b),'host edits must be freshly observed after a bounded call');
""",timeout=90)

    def test_composed_register_transitions_match_raw_literal_endpoints_at_every_alignment(self):
        self.run_js(r"""
const candidate=new WebAssembly.Module(kernel),oracles=[];
for(const name of ['GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_PC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_REGISTER_BASELINE_KERNEL_TEST_FILE'])
 if(process.env[name])oracles.push([name,new WebAssembly.Module(Uint8Array.from(await readFile(process.env[name])))]);
if(!oracles.length)oracles.push(['literal',candidate]);
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice(),installation=model().scene;
for(let offset=0;offset<9;offset++){
 const base=C.createModel(installation,Array.from({length:32+offset},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42}),
  values=Array.from({length:32},(_,i)=>Math.imul(i+1,0x732891ab)>>>0),program=[];
 for(let reg=1;reg<32;reg++)program.push(...li(reg,(values[reg]^0x98765432)>>>0),I(reg,reg,1),...li(reg,values[reg]));
 program.push(HALT);
 const source=C.attachGuest(base,image(program),{ramBytes:8192,entry:0}),
  neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200});
 for(let reg=1;reg<32;reg++){capture.words[neural+reg*2]=values[reg]&65535;capture.words[neural+reg*2+1]=values[reg]>>>16;}
 source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 for(let at=0;at<source.scene.geometry.localPositions.length;at++)source.scene.geometry.localPositions[at]+=((at%3)-1)*1e-7;
 C.validateModel(source);
 for(const [name,module]of oracles)for(const limit of [0,1,2,17,1000]){
  const batched=nativeInstance(source,candidate),literal=nativeInstance(source,module),reason=batched.e.run(limit);let expected=0;
  for(let i=0;i<limit&&!expected;i++)expected=literal.e.run(1);
  const label=name+':'+offset+':'+limit;
  assert.equal(reason,expected,label);
  assert.deepEqual(raw(batched,batched.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),
   raw(literal,literal.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+label);
  assert.deepEqual(raw(batched,batched.e.present_ptr(),4096),raw(literal,literal.e.present_ptr(),4096),'page inventory, '+label);
  for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(batched.memory,batched.e.present_ptr(),4096)[page])
   assert.deepEqual(raw(batched,batched.e.page_ptr(page),12288),raw(literal,literal.e.page_ptr(page),12288),'all raw RAM XYZ, '+label);
  assert.equal(batched.e.pc_value(),literal.e.pc_value(),label);assert.equal(batched.e.retired_count(),literal.e.retired_count(),label);
  assert.equal(batched.e.attempted_count(),literal.e.attempted_count(),label);
  assert.deepEqual(raw(batched,batched.e.error_ptr(),16),raw(literal,literal.e.error_ptr(),16),'errors, '+label);
 }
}
""",timeout=120)

    def test_instruction_observations_invalidate_for_every_store_width_collision_and_raster_alias(self):
        self.run_js(r"""
const candidate=new WebAssembly.Module(kernel),oracles=[];
for(const name of ['GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_REGISTER_BASELINE_KERNEL_TEST_FILE'])
 if(process.env[name])oracles.push([name,new WebAssembly.Module(Uint8Array.from(await readFile(process.env[name])))]);
if(!oracles.length)oracles.push(['literal',candidate]);
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice();
function exact(a,b,source,label,events=true){
 assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),
  raw(b,b.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+label);
 assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(b,b.e.present_ptr(),4096),'page inventory, '+label);
 for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
  assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'all raw RAM XYZ, '+label);
 for(const name of events?['event_ptr','error_ptr']:['error_ptr'])assert.deepEqual(raw(a,a.e[name](),name==='event_ptr'?32:16),raw(b,b.e[name](),name==='event_ptr'?32:16),name+', '+label);
 assert.equal(a.e.pc_value(),b.e.pc_value(),label);assert.equal(a.e.retired_count(),b.e.retired_count(),label);
 assert.equal(a.e.attempted_count(),b.e.attempted_count(),label);
}
function compare(source,label,{limit=1000,pixelBudget=0,expectedRegister5}={}){
 for(const [name,module]of oracles){
  const a=nativeInstance(source,candidate),b=nativeInstance(source,module),literal=nativeInstance(source,module),reason=a.e.run(limit,pixelBudget),expected=b.e.run(limit,pixelBudget);let stepped=0;
  for(let i=0;i<limit&&!stepped;i++)stepped=literal.e.run(1,pixelBudget);
  assert.equal(reason,expected,label+':'+name);assert.equal(reason,stepped,label+':literal:'+name);
  exact(a,b,source,label+':'+name);
  // Event scratch is cleared at run entry. Compare it to the same-sized old
  // run; the literal one-instruction oracle still checks every XYZ endpoint.
  exact(a,literal,source,label+':literal:'+name,false);
  if(expectedRegister5!==undefined){
   const scene=S.cloneScene(source.scene);scene.geometry.localPositions.set(new Float32Array(a.memory,a.e.primary_ptr(),scene.geometry.localPositions.length));
   const words=V.read(G.observeGeometry(scene.geometry,scene.time),{wordCount:a.neural+200}).words;
   assert.equal(words[a.neural+10]+words[a.neural+11]*65536,expectedRegister5,'revisited modified instruction executes, '+label);
  }
 }
}
// Word zero is both a legal address and a possible zero instruction. Empty
// entries must have a separate full tag, and same-index words must not alias.
compare(C.attachGuest(model(),image([0,HALT]),{ramBytes:4096,entry:0}),'zero instruction at address zero');
const collisions=Array(258).fill(HALT);collisions[0]=J(0,1024);collisions[256]=I(5,5,1);collisions[257]=J(0,-1028);
compare(C.attachGuest(model(),image(collisions),{ramBytes:4096,entry:0}),'exact tags for colliding instruction words',{limit:101});
function revisited(patch,data=[],ramBytes=8192){
 const words=Array(80).fill(HALT);words[0]=I(5,5,1);words[1]=I(0,30,0,0,0x67);
 words[16]=I(30,0,100);words[17]=J(0,-68);
 const tail=[...patch,I(30,0,200)];tail.push(J(0,-(100+tail.length*4)));
 words.splice(25,tail.length,...tail);
 // attachGuest loads its image at entry. Load absolute-address fixtures at
 // zero, then set the initial PC independently so target zero is real code.
 const source=C.attachGuest(model(),image(words,data),{ramBytes,entry:0}),
  neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200});
 capture.words[neural+64]=64;capture.words[neural+65]=0;
 source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 return source;
}
// Each target is fetched, changed by an actual guest store, then fetched again
// before this one bounded run ends. Unaligned stores invalidate both words.
for(const [address,value,width]of [[0,I(5,5,9),2],[2,0x92,0],[1,0x9282,1],[3,0x6710,1],
 [1,0x67009282,2],[2,0x00670092,2],[3,0x0f006710,2]])
 compare(revisited([...li(1,address),...li(2,value),ST(1,2,0,width)]),'self-modifying store '+address+':'+width,
  {expectedRegister5:address===3?258:10});
for(const service of [9,10]){
 const descriptor=new Uint8Array((service===9?6:8)*4),view=new DataView(descriptor.buffer),
  desired=image([I(5,5,9)]),map=new Uint8Array(256),texture=Uint8Array.from({length:4096},(_,i)=>i&255),
  fields=service===9?[2,1,8192,4096,0,0]:[0,4,8192,4096,0,0,65536,0];
 if(service===9)map[0]=0x92;else map.set(desired);
 fields.forEach((v,i)=>view.setUint32(i*4,v,true));
 const source=revisited([I(10,0,512),I(17,0,service),ECALL],[[512,descriptor],[4096,map],[8192,texture]],16384);
 compare(source,'raster writes revisit code, service '+service,{expectedRegister5:10});
 compare(source,'raster slice commits cached state, service '+service,{pixelBudget:1,expectedRegister5:1});
}
// Directly replacing host-owned raw code coordinates between invocations must
// defeat all prior instruction observations, and a damaged replacement fails.
for(const [name,module]of oracles){
 const source=C.attachGuest(model(),image([I(5,5,1),J(0,-4)]),{ramBytes:4096,entry:0}),
  replacement=C.attachGuest(model(),image([I(5,5,9),J(0,-4)]),{ramBytes:4096,entry:0}),a=nativeInstance(source,candidate),b=nativeInstance(source,module);
 assert.equal(a.e.run(6),0);assert.equal(b.e.run(6),0);
 for(const n of [a,b])new Float32Array(n.memory,n.e.page_ptr(0),3).set(replacement.memory.pages[0].positions.subarray(0,3));
 assert.equal(a.e.run(6),0);assert.equal(b.e.run(6),0);exact(a,b,source,'raw host edit '+name);
 for(const n of [a,b])new Float32Array(n.memory,n.e.page_ptr(0),3).fill(0);
 assert.ok(a.e.run(1)<0);assert.ok(b.e.run(1)<0);exact(a,b,source,'corrupt raw host code '+name);
}
""",timeout=120)

    def test_raster_word_composition_preserves_raw_noise_aliases_and_all_byte_alignments(self):
        self.run_js(RASTER_FIXTURES+r"""
const candidate=new WebAssembly.Module(kernel),oracles=[];
for(const name of ['GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_FETCH_BASELINE_KERNEL_TEST_FILE'])
 if(process.env[name])oracles.push([name,new WebAssembly.Module(Uint8Array.from(await readFile(process.env[name])))]);
if(!oracles.length)oracles.push(['same-sized literal contract',candidate]);
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice(),fixtures=[];
for(const service of [9,10]){
 const fields=(destination,count,source,map)=>service===9
  ?[destination,count,source,map,0xffff8000,0x80018001]
  :[destination,count,source,map,0xffff8000,0xffff0000,0x8000,0x10000];
 for(let alignment=0;alignment<4;alignment++){
  const source=32765+((alignment+1)&3),map=65533+((alignment+2)&3),count=service===9?7:19;
  fixtures.push([service,fields(8190+alignment,count,source,map),{},'disjoint alignment '+alignment]);
  fixtures.push([service,fields(8190+alignment,count,source,source+alignment),{},'read-only source/map overlap '+alignment]);
  fixtures.push([service,fields(source+17+alignment,count,source,map),{},'destination/source alias '+alignment]);
  fixtures.push([service,fields(map+17+alignment,count,source,map),{},'destination/map alias '+alignment]);
 }
 fixtures.push([service,fields(32768,1,32769,65536),{},'disjoint bytes share source word']);
 fixtures.push([service,fields(65536,1,32768,65537),{},'disjoint bytes share map word']);
 fixtures.push([service,fields(4093,service===9?3:19,32768,65536),{},'descriptor overwritten after capture']);
 fixtures.push([service,fields(8191,service===9?3:19,32768,65536),{extras:[[65536,new Uint8Array(256)]]},'unchanged destination still normalizes noise']);
 fixtures.push([service,fields(0xffffffff,0,0xffffffff,0xffffffff),{},'zero output never observes unused addresses']);
}
for(const [service,fields,options,label]of fixtures){
 const {original,expected}=rasterFixture(service,fields,options);
 for(let i=0;i<original.scene.geometry.localPositions.length;i++)original.scene.geometry.localPositions[i]+=((i%3)-1)*1e-7;
 for(const page of original.memory.pages)for(let i=0;i<page.positions.length;i++)page.positions[i]+=((i%3)-1)*1e-8;
 C.validateModel(original);
 for(const [name,module]of oracles){
  const a=nativeInstance(original,candidate),b=nativeInstance(original,module),reason=a.e.run(100),reference=b.e.run(100),scope=service+':'+label+':'+name;
  assert.equal(reason,1,scope);assert.equal(reason,reference,scope);
  assert.deepEqual(raw(a,a.e.primary_ptr(),original.scene.geometry.localPositions.byteLength),
   raw(b,b.e.primary_ptr(),original.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+scope);
  assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(b,b.e.present_ptr(),4096),'page inventory, '+scope);
  for(let page=0;page<original.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
   assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'all raw RAM XYZ, '+scope);
  assert.deepEqual(raw(a,a.e.event_ptr(),32),raw(b,b.e.event_ptr(),32),'event scratch, '+scope);
  assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'errors, '+scope);
  assert.equal(a.e.retired_count(),b.e.retired_count(),scope);assert.equal(a.e.attempted_count(),b.e.attempted_count(),scope);
  if(fields[1]){
   const length=service===9?(fields[1]-1)*320+1:fields[1];assert.equal(a.e.read_bytes(fields[0],length),0);
   assert.deepEqual(raw(a,a.e.io_ptr(),length),expected.subarray(fields[0],fields[0]+length),'independent sequential byte oracle, '+scope);
  }
 }
}
""",timeout=120)

    def test_scoped_data_observations_invalidate_after_stores_raster_and_host_raw_edits(self):
        self.run_js(RASTER_FIXTURES+r"""
const candidate=new WebAssembly.Module(kernel),oracles=[];
for(const name of ['GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_RASTER_BASELINE_KERNEL_TEST_FILE'])
 if(process.env[name])oracles.push([name,new WebAssembly.Module(Uint8Array.from(await readFile(process.env[name])))]);
if(!oracles.length)oracles.push(['literal',candidate]);
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice();
function exact(a,b,source,label){
 assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),raw(b,b.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+label);
 assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(b,b.e.present_ptr(),4096),'page inventory, '+label);
 for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
  assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'all raw RAM XYZ, '+label);
 assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'errors, '+label);
 assert.equal(a.e.pc_value(),b.e.pc_value(),label);assert.equal(a.e.retired_count(),b.e.retired_count(),label);assert.equal(a.e.attempted_count(),b.e.attempted_count(),label);
}
function value(n,source,reg){
 const scene=S.cloneScene(source.scene);scene.geometry.localPositions.set(new Float32Array(n.memory,n.e.primary_ptr(),scene.geometry.localPositions.length));
 const words=V.read(G.observeGeometry(scene.geometry,scene.time),{wordCount:n.neural+200}).words;
 return (words[n.neural+reg*2]+words[n.neural+reg*2+1]*65536)>>>0;
}
function compare(source,label,expectations={}){
 for(const [name,module]of oracles){
  const a=nativeInstance(source,candidate),b=nativeInstance(source,module),reason=a.e.run(1000);let expected=0;
  for(let i=0;i<1000&&!expected;i++)expected=b.e.run(1);
  assert.equal(reason,1,label+':'+name);assert.equal(reason,expected,label+':'+name);exact(a,b,source,label+':'+name);
  for(const [reg,expectedValue]of Object.entries(expectations))assert.equal(value(a,source,+reg),expectedValue,'loaded value '+label+':x'+reg);
 }
}
const collisionProgram=[...li(5,2048),...li(6,3072),I(10,5,0,2,3),I(11,6,0,2,3),I(12,5,0,2,3),I(13,0,0,2,3),HALT];
compare(C.attachGuest(model(),image(collisionProgram,[[3072,Uint8Array.of(255,255,255,255)]]),{ramBytes:4096,entry:0}),
 'zero value, word zero and exact-tag collisions',{10:0,11:0xffffffff,12:0,13:collisionProgram[0]});
for(let offset=0;offset<4;offset++)for(let f=0;f<3;f++){
 const bytes=Uint8Array.of(0x78,0x56,0x34,0x12,0xf0,0xde,0xbc,0x9a),expected=bytes.slice(),width=1<<f,stored=0xfedcba98;
 for(let i=0;i<width;i++)expected[offset+i]=(stored>>>(i*8))&255;
 const program=[...li(5,8192),I(6,5,0,2,3),I(7,5,4,2,3),I(8,5,3,2,3),...li(1,stored),ST(5,1,offset,f),
  I(11,5,3,2,3),I(12,5,offset,0,3),I(13,5,offset,4,3),I(14,5,offset,1,3),I(15,5,offset,5,3),HALT];
 compare(C.attachGuest(model(),image(program,[[8192,bytes]]),{ramBytes:16384,entry:0}),
  'load after store width/alignment '+width+':'+offset,{11:u32(expected,3),12:0xffffff98,13:0x98,14:(new DataView(expected.buffer).getInt16(offset,true))>>>0,
   15:new DataView(expected.buffer).getUint16(offset,true)});
}
for(const service of [9,10]){
 const fields=service===9?[8191,3,32768,65536,0,65536]:[8191,9,32768,65536,0,0,65536,0],
  {original,expected}=rasterFixture(service,fields),bytes=C.readGuestMemory(original,0,original.machine.ramBytes),
  program=[...li(5,8191),I(6,5,0,2,3),I(7,5,3,2,3),...li(10,4093),I(17,0,service),ECALL,I(11,5,0,2,3),I(12,5,3,2,3),HALT];
 bytes.set(image(program));
 compare(C.attachGuest(model(),bytes,{ramBytes:original.machine.ramBytes,entry:0}),'load after raster '+service,{11:u32(expected,8191),12:u32(expected,8194)});
}
// Reusing the same address in a later invocation must decode replacement raw
// XYZ, including first-word admission before a corrupt second unaligned word.
for(const [name,module]of oracles){
 const source=C.attachGuest(model(),image([...li(5,8192),I(10,5,0,2,3),J(0,-4)],[[8192,Uint8Array.of(1,2,3,4,5,6,7,8)]]),{ramBytes:16384,entry:0}),
  replacement=C.attachGuest(model(),image([HALT],[[8192,Uint8Array.of(9,8,7,6,5,4,3,2)]]),{ramBytes:16384,entry:0}),a=nativeInstance(source,candidate),b=nativeInstance(source,module);
 assert.equal(a.e.run(6),0);assert.equal(b.e.run(6),0);
 for(const n of [a,b])new Float32Array(n.memory,n.e.page_ptr(2),6).set(replacement.memory.pages.find(p=>p.index===2).positions.subarray(0,6));
 assert.equal(a.e.run(6),0);assert.equal(b.e.run(6),0);exact(a,b,source,'raw host data edit '+name);assert.equal(value(a,source,10),0x06070809);
 const broken=C.attachGuest(model(),image([...li(5,8195),I(10,5,0,2,3),HALT],[[8192,Uint8Array.of(1,2,3,4,5,6,7,8)]]),{ramBytes:16384,entry:0}),x=nativeInstance(broken,candidate),y=nativeInstance(broken,module);
 for(const n of [x,y])new Float32Array(n.memory,n.e.page_ptr(2)+12,3).fill(0);
 assert.equal(x.e.run(10),y.e.run(10));assert.ok(new Uint32Array(x.memory,x.e.error_ptr(),4)[0]);
 assert.deepEqual(raw(x,x.e.error_ptr(),16),raw(y,y.e.error_ptr(),16),'unaligned second-word fault order '+name);
}
""",timeout=120)

    def test_write_through_partial_stores_preserve_copy_fill_prefixes_and_fault_order(self):
        self.run_js(r"""
const candidate=new WebAssembly.Module(kernel),oracles=[];
for(const name of ['GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE','GG_GEOMETRIC_DATA_BASELINE_KERNEL_TEST_FILE'])
 if(process.env[name])oracles.push([name,new WebAssembly.Module(Uint8Array.from(await readFile(process.env[name])))]);
if(!oracles.length)oracles.push(['literal',candidate]);
const raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice(),bytes=Uint8Array.from({length:16},(_,i)=>i^0xa5),
 program=[...li(5,8192),...li(6,12288),...li(7,16384),I(9,0,0)];let checksum=0;
for(let i=0;i<16;i++){
 const fill=(i*17)&255;checksum+=fill+bytes[i];
 program.push(I(1,0,fill),ST(5,1,i%4,0),I(10,5,i%4,4,3),R(9,9,10),
  I(11,6,i,4,3),ST(7,11,i,0),I(12,7,i,4,3),R(9,9,12));
}
program.push(HALT);
const source=C.attachGuest(model(),image(program,[[12288,bytes]]),{ramBytes:32768,entry:0});
for(let i=0;i<source.scene.geometry.localPositions.length;i++)source.scene.geometry.localPositions[i]+=((i%3)-1)*1e-7;
for(const page of source.memory.pages)for(let i=0;i<page.positions.length;i++)page.positions[i]+=((i%3)-1)*1e-8;
C.validateModel(source);
function exact(a,b,label){
 assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),raw(b,b.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary XYZ, '+label);
 assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(b,b.e.present_ptr(),4096),'page inventory, '+label);
 for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
  assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'all raw RAM XYZ, '+label);
 assert.equal(a.e.retired_count(),b.e.retired_count(),label);assert.equal(a.e.attempted_count(),b.e.attempted_count(),label);
 assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'errors, '+label);
}
for(const [name,module]of oracles)for(const limit of [1,2,7,17,64,1000]){
 const a=nativeInstance(source,candidate),b=nativeInstance(source,module),reason=a.e.run(limit);let expected=0;
 for(let i=0;i<limit&&!expected;i++)expected=b.e.run(1);
 assert.equal(reason,expected,name+':'+limit);exact(a,b,name+':'+limit);
 if(reason===1){
  assert.equal(a.e.read_bytes(16384,16),0);assert.deepEqual(raw(a,a.e.io_ptr(),16),bytes,'byte copy result');
  const scene=S.cloneScene(source.scene);scene.geometry.localPositions.set(new Float32Array(a.memory,a.e.primary_ptr(),scene.geometry.localPositions.length));
  const words=V.read(G.observeGeometry(scene.geometry,scene.time),{wordCount:a.neural+200}).words;
  assert.equal(words[a.neural+18]+words[a.neural+19]*65536,checksum,'every immediate SB/LBU observes the new byte');
 }
}
for(const [name,module]of oracles)for(const [offset,f,damagedWord]of [[0,2,0],[3,0,0],[3,1,0],[3,1,1],[3,2,0],[3,2,1]]){
 const input=C.attachGuest(model(),image([...li(5,8192),...li(1,0x76543210),ST(5,1,offset,f),HALT],
  [[8192,Uint8Array.of(1,2,3,4,5,6,7,8)]]),{ramBytes:16384,entry:0}),a=nativeInstance(input,candidate),b=nativeInstance(input,module);
 const ap=a.e.page_ptr(2),bp=b.e.page_ptr(2);
 for(const [n,pointer]of [[a,ap],[b,bp]])new Float32Array(n.memory,pointer+damagedWord*12,3).fill(0);
 const ar=a.e.run(10),br=b.e.run(10);assert.equal(ar,br,'partial store first-read fault order '+name);
 assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'same first failing geometric word '+name);
 assert.deepEqual(raw(a,ap,12288),raw(b,bp,12288),'immediate raw RAM prefix '+name);
 if(f===2&&offset===0)assert.equal(ar,1,'aligned SW keeps its no-old-read behavior');else assert.ok(ar<0);
}
""",timeout=120)

    def test_rv32im_edges_and_random_programs_match_all_observed_words_and_sparse_ram(self):
        self.run_js(r"""
const edges=[[0,0],[0xffffffff,0],[0x80000000,0xffffffff],[0x80000000,2],[0xffffffff,0xffffffff],[0x7fffffff,0x80000000]],pairs=[...edges];
let seed=0x291822;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(let i=0;i<18;i++)pairs.push([random(),random()]);
const program=[...li(5,49152)];let output=0;
for(const [a,b]of pairs){program.push(...li(1,a),...li(2,b));for(let f=0;f<8;f++)program.push(R(10,1,2,f,1),ST(5,10,output++*4));}
program.push(HALT);const source=C.attachGuest(model(),image(program)),result=await sameLogical(source);
assert.equal(result.compiled.processor.retired,program.length-1);assert.deepEqual(result.compiled.model.memory.pages.map(p=>p.index),[1,12]);
""")

    def test_unaligned_byte_halfword_word_stores_and_bounds_match_guest_eei(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([...li(1,4094),...li(2,0xfedcba98),ST(1,2),I(10,1,0,2,3),I(11,1,1,1,3),
 I(12,1,1,5,3),I(13,1,0,0,3),I(14,1,0,4,3),ST(1,2,5,1),I(15,1,5,1,3),HALT]),{ramBytes:8192,entry:0});
const {compiled}=await sameLogical(source);assert.equal(compiled.processor.registers[10],0xfedcba98);assert.equal(compiled.processor.registers[11],0xffffdcba);
assert.equal(compiled.processor.registers[12],0xdcba);assert.equal(compiled.processor.registers[13],0xffffff98);assert.equal(compiled.processor.registers[14],0x98);
const bad=C.attachGuest(model(),image([...li(1,8190),I(2,0,7),ST(1,2),HALT]),{ramBytes:8192,entry:0});
const stopped=await sameLogical(bad);assert.equal(stopped.compiled.trapCode,8);
""")

    def test_self_modifying_fetch_traps_and_already_stopped_programs_match(self):
        self.run_js(r"""
for(const program of [[...li(1,HALT),ST(0,1,24),I(10,0,5),J(0,8),I(10,0,99),HALT],
 [J(0,2)],[...li(1,4096),I(0,1,0,0,0x67)],[0xffffffff],[I(17,0,99),ECALL],[HALT]]){
 const source=C.attachGuest(model(),image(program),{ramBytes:4096,entry:0}),first=await sameLogical(source),second=await sameLogical(first.compiled.model);
 assert.deepEqual(C.inspect(second.compiled.model).words,C.inspect(first.compiled.model).words);
 assert.equal(second.compiled.retiredInstructions,0);
 assert.equal(first.compiled.attemptedInstructions,first.reference.attemptedInstructions,'actual attempted instruction count');
 assert.equal(second.compiled.attemptedInstructions,0,'already trapped state makes no attempt');
}
""")

    def test_devices_console_asset_clock_key_frame_and_exit_use_the_same_geometry(self):
        self.run_js(r"""
const asset=Uint8Array.from([9,8,7,6,5,4]),hash=Buffer.from(await crypto.subtle.digest('SHA-256',asset)).toString('hex'),
 program=[I(17,0,4),ECALL,I(5,0,512),ST(5,10),I(17,0,3),ECALL,ST(5,10,4),I(10,0,1),...li(11,4094),I(12,0,9),I(17,0,6),ECALL,
 I(10,0,768),I(11,0,3),I(17,0,5),ECALL,I(10,0,800),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL,
 I(10,0,7),I(17,0,8),ECALL,I(17,0,3),ECALL,ST(5,10,8),I(10,0,42),I(17,0,1),ECALL],
 pixels=Uint8Array.from([255,0,0,255,0,128,255,255]),source=C.enqueueGuestInputs(C.attachGuest(model(),image(program,[[768,new TextEncoder().encode('Hej')],[800,pixels]]),
 {ramBytes:8192,entry:0,clockHz:1000,assetBytes:asset.length,assetHash:hash}),[{key:65,pressed:true}]);
const result=await sameLogical(source,{asset,continuous:true});assert.equal(result.compiled.console,'Hej');
assert.deepEqual(result.compiled.frame,result.reference.frame);assert.deepEqual(result.compiled.frame.pixels,pixels);
assert.equal(result.compiled.processor.devices[77],42);assert.equal(result.compiled.processor.devices[3],0);
for(const firstPart of [[I(10,0,768),I(11,0,3),I(17,0,5),ECALL,HALT],[I(17,0,7),ECALL,HALT]]){
 const input=C.attachGuest(model(),image(firstPart,[[768,new TextEncoder().encode('Hej')]]),{ramBytes:8192,entry:0});
 const done=await sameLogical(input);assert.equal(done.compiled.stopReason,'HALTED','host console boundary must not become a guest yield');
}
""")

    def test_checkpoint_exact_logical_continuation_and_first_await_ownership(self):
        self.run_js(r"""
const original=C.attachGuest(model(),image([I(1,1,1),J(0,-4)])),before=plain(original),expected=C.cloneModel(original),
 borrowedKernel=kernel.slice(),pending=C.runProcessorAsync(original,{instructions:7,kernel:borrowedKernel});
original.memory.pages[0].positions.fill(.1);borrowedKernel.fill(0);
const part=await pending,reference=await C.runProcessorAsync(expected,{instructions:7});
assert.deepEqual(C.inspect(part.model).words,C.inspect(reference.model).words);assert.equal(part.processor.retired,7);
const loaded=(await unpackModel((await packModel(part.model)).bytes)).model,
 resumed=await C.runProcessorAsync(loaded,{instructions:9,kernel}),direct=await C.runProcessorAsync(expected,{instructions:16});
assert.deepEqual(C.inspect(resumed.model).words,C.inspect(direct.model).words);assert.equal(resumed.processor.registers[1],8);
assert.equal(part.processor.retired,7);assert.equal(plain(expected),before);
let cancel=false;await assert.rejects(C.runProcessorAsync(expected,{instructions:10000,kernel,shouldCancel:()=>cancel,
 onProgress:()=>{cancel=true;}}),/GEOMETRIC_CANCELLED/);assert.equal(plain(expected),before);
""")

    def test_native_reads_are_current_and_reject_corrupt_primary_and_paged_cells(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(10,0,7),HALT]),{ramBytes:4096,entry:0}),before=plain(source),native=nativeInstance(source),e=native.e;
assert.equal(e.run(1),0);assert.equal(e.retired_count(),1);assert.equal(e.pc_value(),4);
// Replacing the next instruction through the byte I/O transaction must affect
// its next actual coordinate fetch; no instruction cache can supply old RAM.
const instruction=I(10,0,99);new DataView(native.memory,e.io_ptr(),4).setUint32(0,instruction,true);
assert.equal(e.write_bytes(4,4),0);assert.equal(e.run(1),0);assert.equal(e.retired_count(),2);
const primary=new Float32Array(native.memory,e.primary_ptr(),source.scene.geometry.localPositions.length);
const snapshot=S.cloneScene(source.scene);snapshot.geometry.localPositions.set(primary);const words=V.read(G.observeGeometry(snapshot.geometry,snapshot.time),{wordCount:native.neural+200}).words;
assert.equal((words[native.neural+20]+words[native.neural+21]*65536)>>>0,99);
const broken=nativeInstance(source);new Float32Array(broken.memory,broken.e.page_ptr(0),3).fill(0);
assert.ok(broken.e.run(1)<0,'grid-boundary code coordinates must fail admission');
assert.equal(plain(source),before);
""")

    def test_interval_shortcut_matches_strict_world_observation_for_rotations_noise_and_boundaries(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(10,0,7),HALT]),{ramBytes:4096,entry:0}),fast=nativeInstance(source),strict=nativeInstance(source);
assert.equal(fast.e.set_decode_mode(0),0);assert.equal(strict.e.set_decode_mode(1),0);
assert.equal(strict.e.set_decode_mode(2),-1);
let seed=0x65b91e22;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296;};
const frames=new Float32Array(81),centers=new Float32Array(27),offsets=[0,1e-10,-1e-10,1e-8,-1e-8,1e-7,-1e-7,1e-6,-1e-6,1e-5,-1e-5,1e-4,-1e-4];
function pose(){for(let cloud=0;cloud<9;cloud++){
 const x=random()*7,y=random()*7,z=random()*7,cx=Math.cos(x),sx=Math.sin(x),cy=Math.cos(y),sy=Math.sin(y),cz=Math.cos(z),sz=Math.sin(z);
 frames.set([cz*cy,sz*cy,-sy,cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx,cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx],cloud*9);
 for(let axis=0;axis<3;axis++)centers[cloud*3+axis]=random()*16-8;
}}
function reset(n){
 n.floats(n.e.primary_ptr(),source.scene.geometry.localPositions.length).set(source.scene.geometry.localPositions);
 n.floats(n.e.centers_ptr(),27).set(centers);n.floats(n.e.frames_ptr(),81).set(frames);
 assert.equal(n.e.configure(4096,256,n.neural,1000000,0),0);
 n.floats(n.e.page_ptr(0),3072).set(source.memory.pages[0].positions);
}
let acceptedPage=0,rejectedPage=0,acceptedPrimary=0,rejectedPrimary=0;
for(let trial=0;trial<260;trial++){
 pose();reset(fast);reset(strict);const word=Math.floor(random()*1024),position=new Float32Array(3),axis=trial%3;
 for(let d=0;d<3;d++){const width=d===2?1024:2048,q=Math.floor(random()*width);position[d]=(q+.5)/width-.5;}
 if(trial%4!==0){const width=axis===2?1024:2048,q=Math.floor(random()*(width-1))+1;position[axis]=q/width-.5+offsets[trial%offsets.length];}
 if(trial===258)position[axis]=NaN;if(trial===259)position[axis]=Infinity;
 for(const n of [fast,strict])n.floats(n.e.page_ptr(0)+word*12,3).set(position);
 const a=fast.e.read_bytes(word*4,4),b=strict.e.read_bytes(word*4,4);assert.equal(a,b,'paged admission trial '+trial);
 if(a===0){acceptedPage++;assert.deepEqual(new Uint8Array(fast.memory,fast.e.io_ptr(),4),new Uint8Array(strict.memory,strict.e.io_ptr(),4));}else rejectedPage++;

 reset(fast);reset(strict);const point=Math.floor((fast.neural+64)*16/36),physical=(point%9)*256+Math.floor(point/9),cube=[];
 for(let d=0;d<3;d++)cube.push((2*Math.floor(random()*4096)+1)/4096-1);
 if(trial%4!==0){const q=Math.floor(random()*4095)+1;cube[axis]=q/2048-1+offsets[trial%offsets.length];}
 const radial=Float32Array.from(V.cubeToBall(cube));if(trial===258)radial.fill(0);if(trial===259)radial[0]=NaN;
 for(const n of [fast,strict])n.floats(n.e.primary_ptr()+physical*12,3).set(radial);
 const av=fast.e.pc_value(),bv=strict.e.pc_value(),ae=new Uint32Array(fast.memory,fast.e.error_ptr(),4),be=new Uint32Array(strict.memory,strict.e.error_ptr(),4);
 assert.deepEqual(ae,be,'radial admission trial '+trial);if(!ae[0]){acceptedPrimary++;assert.equal(av,bv);}else rejectedPrimary++;
}
assert.ok(acceptedPage>60&&rejectedPage>60&&acceptedPrimary>60&&rejectedPrimary>60,
 JSON.stringify({acceptedPage,rejectedPage,acceptedPrimary,rejectedPrimary}));
""")

    def test_contiguous_primary_transactions_preserve_neighbors_at_all_offsets_and_counter_carries(self):
        self.run_js(r"""
const scene=model().scene;
for(let offset=0;offset<9;offset++)for(const counter of [65534,4294967294]){
 const base=C.createModel(scene,Array.from({length:32+offset},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42}),
  source=C.attachGuest(base,image([I(1,1,1),J(0,-4)])),neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200}),words=capture.words;
 words[neural+69]=counter%65536;words[neural+70]=Math.floor(counter/65536)%65536;words[neural+71]=0;
 source.scene.geometry.localPositions=V.projectLocal(words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 const result=await sameLogical(source,{instructions:6});assert.equal(result.compiled.processor.retired,counter+6);
 const a=nativeInstance(source),b=nativeInstance(source);a.e.set_decode_mode(0);b.e.set_decode_mode(1);
 assert.equal(a.e.run(100),0);assert.equal(b.e.run(100),0);
 assert.equal(a.e.retired_count(),counter+100);assert.equal(b.e.retired_count(),counter+100);
 assert.deepEqual(a.floats(a.e.primary_ptr(),source.scene.geometry.localPositions.length),b.floats(b.e.primary_ptr(),source.scene.geometry.localPositions.length));
}
""",timeout=90)

    def test_until_pause_keeps_one_live_execution_past_the_finite_limit_and_finite_calls_still_stop(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(1,1,1),J(0,-4)]),{ramBytes:4096,entry:0}),before=plain(source);
for(const backend of ['reference','compiled']){
 const execution=backend==='compiled'?{kernel}:{execution:'reference'},finite=await C.runProcessorAsync(source,
  {...execution,continuous:true,instructions:3,yieldEvery:1});
 assert.equal(finite.stopReason,'LIMIT',backend+' finite diagnostic');assert.equal(finite.retiredInstructions,3);
 assert.equal(finite.processor.registers[1],2);assert.equal(finite.receipt.requestedInstructions,3);
 let pause=false,instances=0;const instantiate=WebAssembly.instantiate;
 WebAssembly.instantiate=async(...args)=>{instances++;return instantiate(...args);};
 try{
  const live=await C.runProcessorAsync(source,{...execution,continuous:true,untilPause:true,instructions:3,yieldEvery:1,
   shouldPause:()=>pause,onProgress:event=>{if(event.retiredInstructions>=6)pause=true;}});
  assert.equal(live.stopReason,'PAUSED',backend+' explicit pause');assert.ok(live.retiredInstructions>=6);
  assert.ok(live.retiredInstructions>finite.retiredInstructions,'the live owner must cross the diagnostic limit');
  assert.equal(live.processor.registers[1],Math.ceil(live.retiredInstructions/2));
  assert.equal(live.receipt.requestedInstructions,null);assert.equal(live.receipt.untilPause,true);
  assert.equal(instances,backend==='compiled'?1:0,'crossing a finite count must retain the private kernel');
  assert.equal(plain(source),before,'neither backend may mutate the caller');
 }finally{WebAssembly.instantiate=instantiate;}
}
""")

    def test_until_pause_still_terminates_on_architectural_halt_and_trap(self):
        self.run_js(r"""
for(const backend of ['reference','compiled'])for(const [instruction,stopReason,trapCode]of [[HALT,'HALTED',1],[0xffffffff,'TRAP',2]]){
 const execution=backend==='compiled'?{kernel}:{execution:'reference'},
  source=C.attachGuest(model(),image([I(1,1,1),instruction]),{ramBytes:4096,entry:0}),before=plain(source),
  options={...execution,continuous:true,untilPause:true,instructions:1,yieldEvery:1,shouldPause:()=>false},
  result=await C.runProcessorAsync(source,options);
 assert.equal(result.stopReason,stopReason);assert.equal(result.trapCode,trapCode);assert.equal(result.retiredInstructions,1);
 assert.equal(result.processor.registers[1],1);assert.equal(plain(source),before);
 const stopped=await C.runProcessorAsync(result.model,options);
 assert.equal(stopped.stopReason,stopReason);assert.equal(stopped.retiredInstructions,0,'an already stopped live guest must not spin');
 assert.deepEqual(C.inspect(stopped.model).words,C.inspect(result.model).words);
}
""")

    def test_until_pause_requires_a_boolean_and_explicit_continuous_guest_pause_control(self):
        self.run_js(r"""
import {runGuestKernel} from './qml/components/engine/RelationCloudGuestKernel.js';
const base=model(),guest=C.attachGuest(base,image([I(1,1,1),J(0,-4)]),{ramBytes:4096,entry:0}),
 machine=C.attachProgram(base,Uint32Array.of(HALT),{ramBytes:256}),before=plain(guest),
 valid={continuous:true,untilPause:true,instructions:3,shouldPause:()=>true},
 invalid=[{untilPause:null},{untilPause:1},{untilPause:'true'},{continuous:undefined},{continuous:false},
  {shouldPause:undefined},{shouldPause:false}];
for(const execution of [{execution:'reference'},{kernel}]){
 for(const change of invalid)await assert.rejects(C.runProcessorAsync(guest,{...valid,...execution,...change}),/GEOMETRIC_PROCESSOR_LIMIT_INVALID/);
 await assert.rejects(C.runProcessorAsync(machine,{...valid,...execution}),/GEOMETRIC_GUEST_REQUIRED/);
 const paused=await C.runProcessorAsync(guest,{...valid,...execution});
 assert.equal(paused.stopReason,'PAUSED');assert.equal(paused.retiredInstructions,0);
 const finite=await C.runProcessorAsync(guest,{...execution,untilPause:false,instructions:3});
 assert.equal(finite.stopReason,'LIMIT');assert.equal(finite.retiredInstructions,3,'false keeps the ordinary finite API');
}
for(const change of invalid)await assert.rejects(runGuestKernel(guest,{...valid,kernel,...change}),/GEOMETRIC_PROCESSOR_LIMIT_INVALID/);
assert.throws(()=>C.stepProcessor(guest,valid),/GEOMETRIC_PROCESSOR_LIMIT_INVALID/,'one synchronous step cannot become a live run');
assert.equal(plain(guest),before,'rejected or already paused calls leave the caller intact');
""")

    def test_scoped_live_publication_owns_callbacks_and_task_yield_services_pause(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([I(1,1,1),J(0,-4)])),before=plain(source),originalPerformance=globalThis.performance,
 originalTimeout=globalThis.setTimeout,originalScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler');
// Deterministic publication cadence, independent of CPU speed. A callback
// deliberately damages every returned array; neither the prepared private
// owner nor the source model may borrow those arrays on the next phase.
for(const preferNative of [false,true]){
let tick=0,published=0,progress=0,pause=false,scheduled=false,fairTurns=0,nativeYields=0;
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:preferNative?{yield:()=>{nativeYields++;return Promise.resolve();}}:undefined});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
globalThis.setTimeout=(callback,delay)=>{fairTurns++;return originalTimeout(callback,delay);};
try{
 const result=await C.runProcessorAsync(source,{continuous:true,untilPause:true,instructions:3,kernel,shouldPause:()=>pause,
  onProgress:()=>{progress++;tick+=40;if(progress===2&&!scheduled){scheduled=true;originalTimeout(()=>{pause=true;},0);}},
  onGeometryPhase:event=>{published++;assert.equal(event.verified,true);
   const words=V.read(G.observeGeometry(event.scene.geometry,event.scene.time),{wordCount:1593}).words;
   assert.equal(words[1393],0,'x0 survives repeated independent publications');
   for(const field of S.GEOMETRY_ARRAY_FIELDS)event.scene.geometry[field].fill(NaN);
  }});
 assert.ok(published>=2);assert.ok(progress>=2);assert.equal(result.stopReason,'PAUSED');
 assert.ok(fairTurns>=1,'native/channel scheduling must explicitly service the timer/input queues');
 assert.ok(result.retiredInstructions>3,'live execution must cross the finite diagnostic count before servicing the pause timer');
 assert.equal(result.processor.registers[1],Math.ceil(result.retiredInstructions/2));
 assert.equal(plain(source),before);
 if(preferNative){await C.runProcessorAsync(source,{continuous:true,instructions:1000,kernel});assert.ok(nativeYields>=1,'short batches use native yield before the fairness interval');}
}finally{
 Object.defineProperty(globalThis,'performance',{configurable:true,value:originalPerformance});globalThis.setTimeout=originalTimeout;
 if(originalScheduler)Object.defineProperty(globalThis,'scheduler',originalScheduler);else delete globalThis.scheduler;
}
}
""")

    def test_instruction_point_transaction_matches_full_queue_and_overlapping_device_writes(self):
        self.run_js(r"""
const program=[I(5,0,1024)];
for(let index=0;index<32;index++)program.push(I(17,0,4),ECALL,ST(5,10,index*4));
program.push(...li(10,2048),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL,
 I(10,0,7),I(17,0,8),ECALL,I(17,0,3),ECALL,ST(5,10,128),I(10,0,42),I(17,0,1),ECALL);
const pixels=Uint8Array.from([255,0,0,255,0,128,255,255]),source=C.enqueueGuestInputs(
 C.attachGuest(model(),image(program,[[2048,pixels]]),{ramBytes:4096,entry:0,clockHz:1000}),
 Array.from({length:32},(_,key)=>({key:key+32,pressed:!!(key%2)})));
const {compiled}=await sameLogical(source,{continuous:true,instructions:512});
assert.equal(compiled.processor.devices[3],0);assert.equal(compiled.processor.devices[77],42);
assert.deepEqual(compiled.frame.pixels,pixels);
const fast=nativeInstance(source),strict=nativeInstance(source);strict.e.set_decode_mode(1);
function exact(){
 assert.deepEqual(fast.floats(fast.e.primary_ptr(),source.scene.geometry.localPositions.length),strict.floats(strict.e.primary_ptr(),source.scene.geometry.localPositions.length));
 assert.deepEqual(fast.floats(fast.e.page_ptr(0),3072),strict.floats(strict.e.page_ptr(0),3072));
 assert.deepEqual(new Uint32Array(fast.memory,fast.e.event_ptr(),8),new Uint32Array(strict.memory,strict.e.event_ptr(),8));
 assert.deepEqual(new Uint32Array(fast.memory,fast.e.error_ptr(),4),new Uint32Array(strict.memory,strict.e.error_ptr(),4));
 assert.equal(fast.e.retired_count(),strict.e.retired_count());assert.equal(fast.e.pc_value(),strict.e.pc_value());
}
const reasons=[];
for(let boundary=0;boundary<4;boundary++){
 const a=fast.e.run(512),b=strict.e.run(512);assert.equal(a,b);reasons.push(a);exact();if(a===1)break;
}
assert.deepEqual(reasons,[3,6,1]);assert.equal(fast.e.key_slots(),32);
// Host calls are outside the instruction transaction. Their actual writes
// must remain visible after the stack owner has ended, including a trap.
assert.equal(fast.e.enqueue_key(99,1),0);assert.equal(strict.e.enqueue_key(99,1),0);
exact();assert.equal(fast.e.key_slots(),31);assert.equal(fast.e.run(1),1);assert.equal(strict.e.run(1),1);exact();
""",timeout=90)

    def test_instruction_point_transaction_reobserves_each_step_at_counter_carries_and_host_edits(self):
        self.run_js(r"""
const scene=model().scene;
for(let offset=0;offset<9;offset++)for(const counter of [65535,4294967295,281474976710654]){
 const base=C.createModel(scene,Array.from({length:32+offset},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42}),
  source=C.attachGuest(base,image([I(1,1,1),J(0,-4)]),{ramBytes:4096,entry:0}),
  neural=source.hidden*(source.vocab.length+10)+3*source.vocab.length+17,
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200}),words=capture.words;
 for(let limb=0;limb<3;limb++)words[neural+69+limb]=Math.floor(counter/65536**limb)%65536;
 source.scene.geometry.localPositions=V.projectLocal(words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 const batched=nativeInstance(source),stepped=nativeInstance(source);stepped.e.set_decode_mode(1);
 const batchedReason=batched.e.run(4);let steppedReason=0;
 for(let instruction=0;instruction<4&&!steppedReason;instruction++)steppedReason=stepped.e.run(1);
 assert.equal(batchedReason,steppedReason);assert.equal(batched.e.retired_count(),stepped.e.retired_count());
 assert.deepEqual(batched.floats(batched.e.primary_ptr(),source.scene.geometry.localPositions.length),stepped.floats(stepped.e.primary_ptr(),source.scene.geometry.localPositions.length));
 assert.deepEqual(new Uint32Array(batched.memory,batched.e.error_ptr(),4),new Uint32Array(stepped.memory,stepped.e.error_ptr(),4));
 if(counter===281474976710654){assert.equal(batchedReason,-6);continue;}
 // A fresh host coordinate write changes the next fetch even at an address
 // visited by earlier transactions; no instruction or field cache survives.
 for(const native of [batched,stepped]){
  new DataView(native.memory,native.e.io_ptr(),4).setUint32(0,I(1,1,9),true);
  assert.equal(native.e.write_bytes(0,4),0);assert.equal(native.e.run(1),0);
 }
 assert.deepEqual(batched.floats(batched.e.primary_ptr(),source.scene.geometry.localPositions.length),stepped.floats(stepped.e.primary_ptr(),source.scene.geometry.localPositions.length));
 const snapshot=S.cloneScene(source.scene);snapshot.geometry.localPositions.set(batched.floats(batched.e.primary_ptr(),source.scene.geometry.localPositions.length));
 const final=V.read(G.observeGeometry(snapshot.geometry,snapshot.time),{wordCount:neural+200}).words;
 assert.equal(final[neural+2],11);assert.equal(final[neural+3],0);
}
""",timeout=90)

    def test_indexed_display_reads_actual_coordinate_indices_palette_and_stride(self):
        self.run_js(r"""
const palette=new Uint8Array(768);palette.set([255,0,0],3);palette.set([0,128,0],6);palette.set([0,0,255],9);palette.set([240,80,40],12);
const program=[...li(10,1024),I(11,0,2),I(12,0,2),I(13,0,3),I(14,0,1),...li(15,2048),I(17,0,2),ECALL,HALT],
 indexed=Uint8Array.from([1,2,99,3,4,99]),source=C.attachGuest(model(),image(program,[[1024,indexed],[2048,palette]]),{ramBytes:4096,entry:0}),
 before=plain(source),expected=Uint8Array.from([255,0,0,255,0,128,0,255,0,0,255,255,240,80,40,255]),
 result=await C.runProcessorAsync(source,{instructions:100,kernel});
assert.equal(result.stopReason,'YIELD');assert.equal(result.frame.width,2);assert.equal(result.frame.height,2);
assert.equal(result.frame.stride,8);assert.equal(result.frame.format,'rgba8');assert.deepEqual(result.frame.pixels,expected);
const reference=await C.runProcessorAsync(source,{instructions:100});
assert.deepEqual(reference.frame,result.frame);assert.deepEqual(C.inspect(reference.model).words,C.inspect(result.model).words);
const restored=(await unpackModel((await packModel(result.model)).bytes)).model;
assert.deepEqual(C.readGuestFrame(restored),result.frame,'indexed descriptor and palette must survive exact reload');
assert.deepEqual(C.readGuestMemory(result.model,1024,6),indexed);assert.deepEqual(C.readGuestMemory(result.model,2048,768),palette);
assert.equal(plain(source),before);
""")

    def test_bulk_raster_matches_independent_byte_oracle_and_interpreted_coordinate_machine(self):
        self.run_js(RASTER_FIXTURES+r"""
for(const [service,fields,options]of [
 [9,[65000,200,8190,8500,0xfffe0000,0x0001a000],{}],
 [10,[65000,320,8190,12400,0xfffe0000,0xffff0000,0x0001a000,0x0002b000],{}],
 [9,[8192,8,8190,8500,0,65536],{}],
 [10,[12400,30,8190,12400,0,0,65536,0],{}],
 [10,[4093,24,8190,12400,0,0,65536,0],{}],
 [9,[0xffffffff,0,0xffffffff,0xffffffff,0,0],{}]
]){
 const {original,expected}=rasterFixture(service,fields,options),{compiled}=await sameLogical(original,{instructions:5});
 assert.deepEqual(C.readGuestMemory(compiled.model,0,expected.length),expected,'literal RAM oracle');
 assert.equal(compiled.processor.registers[10],fields[1]);assert.equal(compiled.processor.retired,4);
 assert.equal(rasterCount(compiled.processor.devices,82),fields[1]);assert.equal(rasterCount(compiled.processor.devices,85),1);
 const native=nativeInstance(original);assert.equal(native.e.run(5),1);
 assert.equal(native.e.raster_pixels(),fields[1]);assert.equal(native.e.raster_calls(),1);
}
""",timeout=90)

    def test_raster_shared_read_scope_preserves_colliding_tags_and_guest_mutations(self):
        self.run_js(RASTER_FIXTURES+r"""
const candidate=new WebAssembly.Module(kernel),baseline=process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE
 ?new WebAssembly.Module(Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE))):candidate,
 raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice();
for(const service of [9,10])for(const changed of ['map','source','descriptor']){
 const pointer=4096,source=8192,map=12288,destination=16384,count=service===9?5:32,
  fields=service===9?[destination,count,source,map,0,65536]:[destination,count,source,map,0,0,65536,0],
  fixture=rasterFixture(service,fields,{pointer,extras:[[source,new Uint8Array(service===9?128:4096)]]}),
  data=C.readGuestMemory(fixture.original,0,fixture.original.machine.ramBytes),program=[];
 // Descriptor, texture, palette and output all start in cache bucket zero.
 // Warm them through actual guest loads, including architectural zero output.
 for(const address of [pointer,source,map,destination])program.push(...li(5,address),I(6,5,0,2,3));
 program.push(...li(10,pointer),I(17,0,service),ECALL);
 const address=changed==='map'?map:changed==='source'?source:pointer+4,
  value=changed==='map'?167:changed==='source'?1:3,width=changed==='descriptor'?2:0;
 program.push(...li(5,address),...li(6,value),ST(5,6,0,width),...li(10,pointer),I(17,0,service),ECALL,...li(5,destination),I(18,5,0,2,3),HALT);
 data.set(image(program));
 const original=C.attachGuest(model(),data,{ramBytes:fixture.original.machine.ramBytes,entry:0});
 for(let i=0;i<original.scene.geometry.localPositions.length;i++)original.scene.geometry.localPositions[i]+=((i%3)-1)*1e-7;
 for(const page of original.memory.pages)for(let i=0;i<page.positions.length;i++)page.positions[i]+=((i%3)-1)*1e-8;
 C.validateModel(original);
 const a=nativeInstance(original,candidate),b=nativeInstance(original,baseline),literal=nativeInstance(original,baseline),reason=a.e.run(1000);
 assert.equal(reason,1);assert.equal(b.e.run(1000),reason);let stopped=0;
 for(let i=0;i<1000&&!stopped;i++)stopped=literal.e.run(1);assert.equal(stopped,reason);
 for(const old of [b,literal]){
  assert.deepEqual(raw(a,a.e.primary_ptr(),original.scene.geometry.localPositions.byteLength),raw(old,old.e.primary_ptr(),original.scene.geometry.localPositions.byteLength),'raw primary '+service+':'+changed);
  assert.deepEqual(raw(a,a.e.present_ptr(),4096),raw(old,old.e.present_ptr(),4096),'page inventory');
  for(let page=0;page<original.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
   assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(old,old.e.page_ptr(page),12288),'raw RAM '+service+':'+changed+':'+page);
  assert.equal(a.e.retired_count(),old.e.retired_count());assert.equal(a.e.raster_pixels(),old.e.raster_pixels());assert.equal(a.e.raster_calls(),2);
 }
 const interpreted=await C.runProcessorAsync(original,{instructions:1000});
 for(let page=0;page<original.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page]){
  assert.equal(a.e.read_bytes(page*4096,4096),0);
  assert.deepEqual(raw(a,a.e.io_ptr(),4096),C.readGuestMemory(interpreted.model,page*4096,4096),'interpreted RAM oracle');
 }
}
""",timeout=120)

    def test_composed_raster_counters_preserve_exact_touched_points_across_all_alignments(self):
        self.run_js(RASTER_FIXTURES+r"""
const candidate=new WebAssembly.Module(kernel),baseline=process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE
 ?new WebAssembly.Module(Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE))):candidate,
 raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice(),maximum=2**48-1;
function seed(words,index,value){for(let limb=0;limb<3;limb++){words[index+limb]=value%65536;value=Math.floor(value/65536);}}
for(let vocabulary=32;vocabulary<=40;vocabulary++)for(const initial of [0,65520,2**32-16,2**40-16,maximum-32])for(const increments of [[0,0],[16],[16,16],[1,15],[1,31]]){
 const pointer=4096,encoded=new Uint8Array(24*increments.length),view=new DataView(encoded.buffer),program=[];
 for(let i=0;i<increments.length;i++){
  [16384,increments[i],8192,12288,0,65536].forEach((value,j)=>view.setUint32(i*24+j*4,value,true));
  program.push(...li(10,pointer+i*24),I(17,0,9),ECALL);
 }program.push(HALT);
 const base=C.createModel(model().scene,Array.from({length:vocabulary},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42}),
  source=C.attachGuest(base,image(program,[[pointer,encoded],[8192,Uint8Array.from({length:128},(_,i)=>i)],[12288,Uint8Array.from({length:256},(_,i)=>(i*31+17)&255)]]),{ramBytes:65536,entry:0}),
  neural=C.requiredWords(source.hidden,source.vocab.length,null,source.context),capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200}),
  calls=initial===maximum-32?maximum-4:initial?initial-1:0;
 seed(capture.words,neural+154,initial);seed(capture.words,neural+157,calls);seed(capture.words,neural+160,0x123456789ab);
 capture.words[neural+163]=1;source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 for(let i=0;i<source.scene.geometry.localPositions.length;i++)source.scene.geometry.localPositions[i]+=((i%3)-1)*1e-7;
 C.validateModel(source);
 const a=nativeInstance(source,candidate),b=nativeInstance(source,baseline),literal=nativeInstance(source,baseline),first=C.wordSpan(source,neural+154).startPoint,
  before=raw(a,a.e.primary_ptr()+first*12,12),reason=a.e.run(1000);assert.equal(reason,1);assert.equal(b.e.run(1000),reason);
 let stopped=0;for(let i=0;i<1000&&!stopped;i++)stopped=literal.e.run(1);assert.equal(stopped,reason);
 for(const old of [b,literal]){
  assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),raw(old,old.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'all raw primary '+vocabulary+':'+initial+':'+increments);
  assert.equal(a.e.raster_pixels(),initial+increments.reduce((sum,n)=>sum+n,0));assert.equal(a.e.raster_calls(),calls+increments.length);
  for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
   assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(old,old.e.page_ptr(page),12288),'raw raster RAM');
 }
 if(vocabulary===40&&initial===0){
  const after=raw(a,a.e.primary_ptr()+first*12,12);
  if(increments.every(n=>n%16===0))assert.deepEqual(after,before,'unchanged low4-bit fragment must retain source noise');
  else assert.notDeepEqual(after,before,'out-and-back low fragment must retain literal normalization');
 }
}
""",timeout=180)

    def test_composed_raster_counters_preserve_predictable_failure_prefixes_and_reject_bad_coordinates(self):
        self.run_js(RASTER_FIXTURES+r"""
const candidate=new WebAssembly.Module(kernel),baseline=process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE
 ?new WebAssembly.Module(Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE))):candidate,
 raw=(n,pointer,length)=>new Uint8Array(n.memory,pointer,length).slice(),maximum=2**48-1;
for(const bad of ['descriptor','count','destination','source','map','pixel-overflow','call-overflow','console','frame','asset','sleep','key','clock','clock-frame']){
 const pointer=4096,second=8192,firstFields=[16384,16,12288,20480,0,65536],fields=firstFields.slice();
 if(bad==='count')fields[1]=201;if(bad==='destination')fields[0]=65536;if(bad==='source')fields[2]=65536-127;if(bad==='map')fields[3]=65536-255;
 const descriptor=new Uint8Array(24),view=new DataView(descriptor.buffer);fields.forEach((value,i)=>view.setUint32(i*4,value,true));
 const fixture=rasterFixture(9,firstFields,{pointer,ramBytes:65536,extras:[[second,descriptor]]}),data=C.readGuestMemory(fixture.original,0,65536),
  rejected=bad==='console'?[...li(10,16384),...li(11,4097),I(17,0,5)]:bad==='frame'?[I(11,0,0),I(17,0,2)]
   :bad==='asset'?[...li(12,1048577),I(17,0,6)]:bad==='sleep'?[...li(10,60001),I(17,0,8)]
   :bad==='key'?[I(17,0,4)]:bad==='clock'?[I(17,0,11)]
   :bad==='clock-frame'?[...li(10,16384),I(11,0,1),I(12,0,1),I(13,0,4),I(14,0,0),I(17,0,2)]
   :[...li(10,bad==='descriptor'?65532:second),I(17,0,9)],
  program=[...li(10,pointer),I(17,0,9),ECALL,...rejected,ECALL,HALT];
 data.set(image(program));const source=C.attachGuest(model(),data,{ramBytes:65536,entry:0}),neural=C.requiredWords(source.hidden,source.vocab.length,null,source.context),
  capture=V.read(G.observeGeometry(source.scene.geometry,source.scene.time),{wordCount:neural+200});
 if(bad.endsWith('overflow')){
  let value=bad==='pixel-overflow'?maximum-16:maximum-1,index=neural+(bad==='pixel-overflow'?154:157);
  for(let limb=0;limb<3;limb++){capture.words[index+limb]=value%65536;value=Math.floor(value/65536);}
 }
 if(bad==='key')capture.words[neural+74]=32; // Native logical-device guard; full caller admission already rejects this head.
 if(bad.startsWith('clock'))capture.words[neural+163]=2; // Likewise exercise the native logical clock guard.
 source.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,source.scene.geometry.localPositions,{preserveUnchanged:true});
 for(let i=0;i<source.scene.geometry.localPositions.length;i++)source.scene.geometry.localPositions[i]+=((i%3)-1)*1e-7;if(bad!=='key'&&!bad.startsWith('clock'))C.validateModel(source);
 const a=nativeInstance(source,candidate),b=nativeInstance(source,baseline),result=a.e.run(1000),expected=b.e.run(1000);
 assert.equal(result,bad.endsWith('overflow')?-6:-7);assert.equal(result,expected);
 const geometry={...source.scene.geometry,localPositions:new Float32Array(a.memory,a.e.primary_ptr(),source.scene.geometry.localPositions.length).slice()},
  actual=V.read(G.observeGeometry(geometry,source.scene.time),{wordCount:neural+200}).words,
  count48=(words,index)=>words[index]+65536*words[index+1]+4294967296*words[index+2];
 assert.equal(count48(actual,neural+154),count48(capture.words,neural+154)+16,'independent completed pixel prefix '+bad);
 assert.equal(count48(actual,neural+157),count48(capture.words,neural+157)+1,'independent completed command prefix '+bad);
 for(let word=neural;word<neural+72;word++)assert.equal(actual[word],capture.words[word],'unrelated registers/PC/retirement stay uncommitted '+bad+':'+word);
 assert.deepEqual(raw(a,a.e.error_ptr(),16),raw(b,b.e.error_ptr(),16),'first failure metadata '+bad);
 assert.deepEqual(raw(a,a.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),raw(b,b.e.primary_ptr(),source.scene.geometry.localPositions.byteLength),'completed raster-counter prefix, without unrelated control commit '+bad);
 for(let page=0;page<source.machine.ramBytes/4096;page++)if(new Uint8Array(a.memory,a.e.present_ptr(),4096)[page])
  assert.deepEqual(raw(a,a.e.page_ptr(page),12288),raw(b,b.e.page_ptr(page),12288),'literal RAM prefix '+bad);
}
const {original}=rasterFixture(9,[16384,16,8192,12288,0,65536],{pointer:4096,ramBytes:65536});
original.memory.pages.find(page=>page.index===2).positions[0]=NaN;const before=original.memory.pages.map(page=>page.positions.slice());let callbacks=0;
await assert.rejects(C.runProcessorAsync(original,{kernel,instructions:1000,onFrame:()=>callbacks++,onGeometryPhase:()=>callbacks++}));
assert.equal(callbacks,0,'malformed coordinates must never reach an observer or adopted result');
original.memory.pages.forEach((page,i)=>assert.deepEqual(page.positions,before[i],'rejected caller is unchanged'));
""",timeout=120)

    def test_bulk_raster_limits_alias_order_counter_overflow_and_cooperative_slice(self):
        self.run_js(RASTER_FIXTURES+r"""
for(const fields of [[65000,201,8192,8500,0,0],[131072,1,8192,8500,0,0],
 [65000,1,131072-127,8500,0,0],[65000,1,8192,131072-255,0,0]]){
 const {original}=rasterFixture(9,[65000,1,8192,8500,0,0]);
 const n=nativeInstance(original),request=new DataView(n.memory,n.e.io_ptr(),24);
 fields.forEach((v,i)=>request.setUint32(i*4,v>>>0,true));assert.equal(n.e.write_bytes(4093,24),0);
 assert.equal(n.e.run(3),0);assert.equal(n.e.run(1),-7);
}
for(const at of [82,85]){
 const {original}=rasterFixture(9,[65000,1,8192,8500,0,0]),neural=original.hidden*(original.vocab.length+10)+3*original.vocab.length+17,
  capture=V.read(G.observeGeometry(original.scene.geometry,original.scene.time),{wordCount:neural+200});
 for(let limb=0;limb<3;limb++)capture.words[neural+72+at+limb]=65535;
 original.scene.geometry.localPositions=V.projectLocal(capture.words,capture.layout,original.scene.geometry.localPositions,{preserveUnchanged:true});
 const n=nativeInstance(original);assert.equal(n.e.run(3),0);assert.equal(n.e.run(1),-6);
}
const {original}=rasterFixture(10,[65000,320,8192,12400,0,0,65536,65536]),n=nativeInstance(original);
assert.equal(n.e.run(100,256),7,'complete bulk operation is the cooperative boundary');
assert.equal(n.e.retired_count(),4);assert.equal(n.e.pc_value(),16);assert.equal(n.e.raster_pixels(),320);assert.equal(n.e.raster_calls(),1);
assert.equal(n.e.run(100,256),1);assert.equal(n.e.retired_count(),4,'slice continuation cannot execute a pixel command twice');
""",timeout=90)

    def test_sparse_native_backing_grows_on_demand_and_reuses_allocation_across_reconfigure(self):
        self.run_js(r"""
const source=C.attachGuest(model(),image([HALT])),n=nativeInstance(source),e=n.e,initial=n.memory.byteLength;
assert.equal(initial,4*1024*1024);const originalBuffer=n.memory;
// Every newly touched page is canonically initialized through real XYZ writes.
for(let page=1000;page<1260;page++){
 new DataView(n.memory,e.io_ptr(),4).setUint32(0,0x12340000+page,true);
 assert.equal(e.write_bytes(page*4096,4),0);
}
assert.ok(n.memory.byteLength>initial);assert.ok(n.memory.byteLength<8*1024*1024);
assert.equal(originalBuffer.byteLength,0,'growth detaches stale host views');
assert.equal(e.read_bytes(1259*4096,4),0);assert.equal(new DataView(n.memory,e.io_ptr(),4).getUint32(0,true),0x12340000+1259);
const grown=n.memory.byteLength;
assert.equal(e.configure(source.machine.ramBytes,256,n.neural,source.machine.clockHz,0),0);
assert.equal(e.read_bytes(1259*4096,4),0);assert.equal(new DataView(n.memory,e.io_ptr(),4).getUint32(0,true),0,'absent page reads architectural zero after reset');
for(let page=1000;page<1260;page++){
 new DataView(n.memory,e.io_ptr(),4).setUint32(0,0x56780000+page,true);
 assert.equal(e.write_bytes(page*4096,4),0);
}
assert.equal(n.memory.byteLength,grown,'reconfigure reuses physical page slots');
""",timeout=90)


@unittest.skipUnless(NODE and os.environ.get('GG_RASTER_C_COMPILER') and os.environ.get('GG_RASTER_C_HEADER'),
                     'Owned pinned build SDK/header required only for original-C renderer audit')
class OriginalCRasterTests(unittest.TestCase):
    def test_exact_pinned_scalar_functions_match_bulk_device_in_same_state_guest(self):
        from tools.build_geometric_doom import PUREDOOM_SHA256, flat_image, patch_geometric_raster
        header=Path(os.environ['GG_RASTER_C_HEADER']).read_text(encoding='utf-8')
        # A live builder may already have applied the pinned hooks. Remove
        # the entry guard first; it has no #else branch like the other hooks.
        header=header.replace('void NetUpdate(void)\n{\n#ifdef GG_PRESENT60\n    if (singletics) return;\n#endif',
                              'void NetUpdate(void)\n{',1)
        header=re.sub(r'#ifdef GG_(?:GEOMETRIC_RASTER|PRESENT60)\n.*?\n#else\n(.*?)\n#endif',r'\1',header,flags=re.S)
        self.assertEqual(hashlib.sha256(header.encode()).hexdigest(),PUREDOOM_SHA256)
        patched=patch_geometric_raster(header)
        functions=[]
        for name in ['R_DrawColumn','R_DrawSpan']:
            at=patched.index('\nvoid '+name+'(void)\n{')+1
            functions.append(patched[at:patched.index('\n}\n',at)+3])
        source=r'''
typedef unsigned int u32;typedef unsigned char byte;typedef int fixed_t;
#define SCREENWIDTH 320
#define SCREENHEIGHT 200
#define FRACBITS 16
static byte screen[64000],texture[4096],mapping[256],palette[768];
static byte *ylookup[200],*dc_source,*dc_colormap,*ds_source,*ds_colormap;
static int columnofs[320],dc_yh,dc_yl,dc_x,centery,ds_y,ds_x1,ds_x2;
static fixed_t dc_iscale,dc_texturemid,ds_xfrac,ds_yfrac,ds_xstep,ds_ystep;
static u32 device(u32 service,u32 pointer,u32 width,u32 height,u32 stride,u32 format,u32 map){
 register u32 a0 __asm__("a0")=pointer,a1 __asm__("a1")=width,a2 __asm__("a2")=height,
 a3 __asm__("a3")=stride,a4 __asm__("a4")=format,a5 __asm__("a5")=map,a7 __asm__("a7")=service;
 __asm__ volatile("ecall":"+r"(a0):"r"(a1),"r"(a2),"r"(a3),"r"(a4),"r"(a5),"r"(a7):"memory");return a0;
}
static void gg_raster_column(u32 dst,u32 count,u32 src,u32 map,u32 fraction,u32 step){
 u32 d[6]={dst,count,src,map,fraction,step};device(9,(u32)d,0,0,0,0,0);
}
static void gg_raster_span(u32 dst,u32 count,u32 src,u32 map,u32 x,u32 y,u32 dx,u32 dy){
 u32 d[8]={dst,count,src,map,x,y,dx,dy};device(10,(u32)d,0,0,0,0,0);
}
'''+'\n'.join(functions)+r'''
__attribute__((used,noinline)) static void audit(void){
 for(u32 i=0;i<4096;i++)texture[i]=(i*31+17)&255;
 for(u32 i=0;i<256;i++)mapping[i]=(i*53+7)&255;
 for(u32 i=0;i<768;i++)palette[i]=(i*67+11)&255;
 for(u32 i=0;i<200;i++)ylookup[i]=screen+i*320;
 for(u32 i=0;i<320;i++)columnofs[i]=i;
 centery=100;
 for(u32 i=0;i<12;i++){
  dc_x=i*17+10;dc_yl=(i%3)*3;dc_yh=199-i%5;
  dc_source=texture+(i*11)%100;dc_colormap=mapping;
  dc_iscale=(fixed_t)(0xfffe0000u+i*17777u);dc_texturemid=(fixed_t)(0x78900000u+i*0x1020304u);
  R_DrawColumn();
  ds_y=i+20;ds_x1=i;ds_x2=319-i;ds_source=texture;ds_colormap=mapping;
  ds_xfrac=(fixed_t)(0xfffe0000u+i*0x112233u);ds_yfrac=(fixed_t)(0x7fff0000u-i*0x232323u);
  ds_xstep=(fixed_t)(0x0001a000u+i*1111u);ds_ystep=(fixed_t)(0xfffd1000u+i*2222u);R_DrawSpan();
 }
 device(2,(u32)screen,320,200,320,1,(u32)palette);device(1,0,0,0,0,0,0);
}
__attribute__((naked,section(".text.start"),used)) void _start(void){
 __asm__ volatile("li sp,0x00fffff0\ncall audit\n1: j 1b");
}
'''
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            cfile=scratch.path/'renderer.c';cfile.write_text(source,encoding='utf-8',newline='')
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path),
                     ZIG_GLOBAL_CACHE_DIR=str(scratch.path/'cache'),ZIG_LOCAL_CACHE_DIR=str(scratch.path/'local-cache'))
            for name in ['scalar','bulk']:
                elf=scratch.path/(name+'.elf')
                command=[env['GG_RASTER_C_COMPILER'],'cc','-target','riscv32-freestanding','-mcpu=generic_rv32+m',
                    '-mabi=ilp32','-O2','-ffreestanding','-msmall-data-limit=0','-fno-pic','-fno-stack-protector','-fno-builtin','-fno-strict-aliasing','-fsigned-char',
                    '-ffunction-sections','-fdata-sections','-nostdlib','-Wl,--gc-sections',
                    '-Wl,-T,'+str(GUEST/'doom.ld'),str(cfile),'-o',str(elf)]
                if name=='bulk':command.append('-DGG_GEOMETRIC_RASTER')
                compiled=subprocess.run(command,cwd=scratch.path,env=env,capture_output=True,text=True,timeout=60)
                self.assertEqual(compiled.returncode,0,compiled.stderr[-4000:])
                binary,_=flat_image(elf.read_bytes());(scratch.path/(name+'.bin')).write_bytes(binary);scratch.check_budget()
            js=HARNESS+NATIVE+r'''
let previous=null;
for(const name of ['scalar','bulk']){
 const image=Uint8Array.from(await readFile(process.env.GG_RASTER_AUDIT_DIR+'/'+name+'.bin')),
  source=C.attachGuest(model(),image,{ramBytes:16*1024*1024,entry:4096}),
  result=await C.runProcessorAsync(source,{instructions:2000000,kernel,continuous:true});
 assert.equal(result.stopReason,'HALTED');assert.equal(result.processor.devices[77],0);
 assert.equal(result.frame.width,320);assert.equal(result.frame.height,200);
 if(previous){
  assert.deepEqual(result.frame.pixels,previous.frame.pixels,'actual pinned scalar C renderer and bulk guest must produce identical complete frame');
  assert.ok(result.processor.retired<previous.processor.retired,'offload must retire fewer actual guest instructions');
  assert.equal(result.processor.devices[85],24);assert.equal(result.processor.devices[86],0);
 }else{assert.equal(result.processor.devices[85],0);previous=result;}
}
'''
            result=subprocess.run([NODE,'--input-type=module'],input=js,cwd=PROJECT,
                env=dict(env,GG_RASTER_AUDIT_DIR=str(scratch.path).replace('\\','/')),
                capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget();self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())


if __name__=='__main__':
    unittest.main()
