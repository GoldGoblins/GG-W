"""One Workbench owner/checkpoint runs small real guest-interface fixtures.

Synthetic IWAD/header and tiny instruction images test admission and lifecycle;
they do not stand in for a Doom gameplay or performance demonstration.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_geometric_workbench import HARNESS as WB_HARNESS

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=WB_HARNESS.replace(
    "'geom-program','geom-program-run','geom-program-result'",
    "'geom-program','geom-program-run','geom-program-result','geom-doom-load','geom-doom-unload','geom-guest-console','geom-doom-ai','geom-doom-ai-status','geom-doom-clock'",
).replace(
    'calls.push({action,payload});',
    "calls.push({action,payload});if(action==='guest-doom-load'){options.onGuestRead?.();if(options.assetGate)await options.assetGate;return options.guestAssets??{status:'ERROR',error:'GUEST_DOOM_ASSET_MISSING'};}",
).replace(
    "files.set('geometric-checkpoint',f);",
    "if(options.guestReject&&f.model.schema===C.GUEST_MODEL_SCHEMA)return options.guestReject;files.set('geometric-checkpoint',f);",
).replace(
    "...(options.geometryPhase?{geometryPhase:options.geometryPhase}:{}),",
    "guestMode:value=>options.guestMode?.(value),guestFrame:value=>options.guestFrame?.(value),"
    "...(options.geometryPhase?{geometryPhase:options.geometryPhase}:{}),",
).replace(
    'recordOperation:v=>operations.push(v),',
    'recordOperation:v=>{operations.push(v);options.onOperation?.(v);},',
)+r"""
const I=(rd,rs,imm,f=0,op=0x13)=>(((imm&4095)<<20)|(rs<<15)|(f<<12)|(rd<<7)|op)>>>0;
const U=(rd,value)=>((value&0xfffff000)|(rd<<7)|0x37)>>>0;
const ST=(a,b,off=0)=>(((off&0xfe0)<<20)|(b<<20)|(a<<15)|(2<<12)|((off&31)<<7)|0x23)>>>0;
const J=(off)=>((((off>>>20)&1)<<31)|(((off>>>1)&1023)<<21)|(((off>>>11)&1)<<20)|(((off>>>12)&255)<<12)|0x6f)>>>0;
const li=(rd,value)=>[U(rd,(value+2048)>>>0),I(rd,rd,value)];
const ECALL=0x73,HALT=0x100073;
const hash=async value=>Buffer.from(await crypto.subtle.digest('SHA-256',value)).toString('hex');
function parameters(m){const s=C.inspect(m);return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(name=>[name,Array.from(s[name])]));}
async function fixture({loop=false}={}){
 const words=loop?[I(1,1,1),J(-4)]:[
  I(17,0,4),ECALL,...li(5,4096+1024),ST(5,10),...li(10,4096+512),I(11,0,3),I(17,0,5),ECALL,
  ...li(10,4096+768),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL,
  I(10,0,12),I(17,0,1),ECALL],
  image=new Uint8Array(loop?8:776),view=new DataView(image.buffer),asset=Uint8Array.of(73,87,65,68,0,0,0,0,12,0,0,0);
 words.forEach((value,i)=>view.setUint32(i*4,value,true));
 if(!loop){image.set(new TextEncoder().encode('Hej'),512);image.set([255,0,0,255,0,255,0,255],768);}
 return {status:'PASS',manifest:{schema:'gg.geometric-guest.image.v1',title:'Owned interface fixture',isa:'RV32IM',abi:'gg.geometric-guest.ecall.v1',
  entry:4096,loadAddress:4096,ramBytes:16*1024*1024,clockHz:1000000,imageFile:'doom.bin',imageBytes:image.length,sha256:await hash(image),
  assetName:'doom1.wad',assetBytes:asset.length,assetSha256:await hash(asset)},image:Buffer.from(image).toString('base64'),asset:Buffer.from(asset).toString('base64')};
}
async function threeFrameFixture(compiled){
 const image=new Uint8Array(776),view=new DataView(image.buffer),words=[I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),
  ...li(10,4864),ECALL,...li(10,4864),ECALL,...li(10,4864),ECALL,HALT],asset=Uint8Array.of(73,87,65,68,0,0,0,0,12,0,0,0);
 words.forEach((value,i)=>view.setUint32(i*4,value,true));image.set([255,0,0,255,0,255,0,255],768);
 const base=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,seed:20261204}),
  source=C.attachGuest(base,image,{ramBytes:8192,entry:4096,clockHz:1000000,assetBytes:asset.length,assetHash:await hash(asset)}),
  kernel=compiled?Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_KERNEL_TEST_FILE||'./qml/components/engine/guest/geometry_cpu.wasm')):null;
 return {source,asset,...(kernel?{kernel}:{})};
}
async function rateFixture(){
 const assets=await fixture(),image=Uint8Array.from(Buffer.from(assets.image,'base64')),view=new DataView(image.buffer),
  words=[I(17,0,11),ECALL,...li(5,4864),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(16,0,20),
   I(10,5,0),I(17,0,2),ECALL,I(16,16,2),J(-16)];
 image.fill(0,0,512);words.forEach((value,i)=>view.setUint32(i*4,value,true));
 return {...assets,image:Buffer.from(image).toString('base64'),manifest:{...assets.manifest,sha256:await hash(image)}};
}
async function fileCommitFixture(compiled=false){
 const assets=await fixture(),image=Uint8Array.from(Buffer.from(assets.image,'base64')),view=new DataView(image.buffer),
  words=[...li(5,C.FILE_MEMORY_START),...li(6,0x31534647),ST(5,6),I(6,0,1),ST(5,6,4),
   ...li(6,(8<<18)|4),ST(5,6,8),...li(5,C.FILE_MEMORY_START+4096),...li(6,0xdecafbad),ST(5,6),I(17,0,12),ECALL,
   ...li(10,4864),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(17,0,2),ECALL,I(8,8,1),J(-4)];
 image.fill(0,0,512);words.forEach((value,i)=>view.setUint32(i*4,value,true));
 let kernel;
 if(compiled)kernel=Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_KERNEL_TEST_FILE||'./qml/components/engine/guest/geometry_cpu.wasm'));
 return {...assets,image:Buffer.from(image).toString('base64'),...(kernel?{kernel:Buffer.from(kernel).toString('base64')}:{}),
  manifest:{...assets.manifest,sha256:await hash(image),...(kernel?{kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)}:{})}};
}
const fileMarker=model=>new DataView(C.readGuestMemory(model,C.FILE_MEMORY_START+4096,4).buffer).getUint32(0,true);
async function policyInterfaceFixture({stationary=false,frames=21}={}){
 const assets=await fixture(),textStart=Math.max(4096,Math.ceil((frames*32+4)*4/4096)*4096),pixelAt=Math.max(15000,textStart+frames*512),
  image=new Uint8Array(pixelAt+8),view=new DataView(image.buffer),words=[I(17,0,11),ECALL];let at=textStart;
 for(let sequence=1;sequence<=frames;sequence++){
  const text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify({schema:'gg.guest-doom.observation.v1',sequence,
   gameTic:sequence*7,phase:'level',episode:1,map:1,health:100,ammo:50,kills:0,dead:false,levelComplete:false,
   x:stationary?0:sequence*64*65536,y:0})+'\n');
  image.set(text,at);words.push(...li(10,4096+at),I(11,0,text.length),I(17,0,5),ECALL,
   ...li(10,4096+pixelAt),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(16,0,sequence*7),I(17,0,2),ECALL,
   ...Array.from({length:8},()=>[I(17,0,4),ECALL]).flat());at+=text.length;
 }
 words.push(HALT);words.forEach((value,i)=>view.setUint32(i*4,value,true));image.set([255,0,0,255,0,255,0,255],pixelAt);
 const kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm'));
 return {...assets,image:Buffer.from(image).toString('base64'),kernel:Buffer.from(kernel).toString('base64'),
  manifest:{...assets.manifest,imageBytes:image.length,sha256:await hash(image),kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)}};
}
async function clockPolicyFixture({frames=28,handoffHealthGain=false,realAssetShape=false,healthAt=null}={}){
 // Owned RV32 protocol fixture, not Doom or a throughput benchmark. Real
 // device input changes its saved clock mode and preview state before every
 // telemetry/frame pair. Register26 records the mode at manual keydown.
 const assets=await fixture(),R=(rd,a,b,f)=>((b<<20)|(a<<15)|(f<<12)|(rd<<7)|0x33)>>>0,
  B=(a,b,off)=>((((off>>>12)&1)<<31)|(((off>>>5)&63)<<25)|(b<<20)|(a<<15)|(((off>>>1)&15)<<8)|(((off>>>11)&1)<<7)|0x63)>>>0,
  SB=(a,b)=>((b<<20)|(a<<15)|0x23)>>>0,textStart=Math.ceil((40+frames*256)*4/4096)*4096,
  pixelAt=textStart+frames*768,image=new Uint8Array(pixelAt+32),view=new DataView(image.buffer),
  words=[I(17,0,11),ECALL,...li(18,4096),...li(19,4097),...li(22,4098),
   I(20,0,0),I(24,0,0),I(25,0,0),I(26,0,-1),I(28,0,65),...li(29,4096+pixelAt+16)];
 let at=textStart;
 for(let sequence=1;sequence<=frames;sequence++){
  words.push(I(21,0,0));
  for(let poll=0;poll<8;poll++)words.push(I(17,0,4),ECALL,I(6,10,16,1),I(6,6,16,5),
   R(7,6,18,4),I(7,7,1,3),R(20,20,7,6),
   R(7,6,19,4),I(7,7,1,3),I(7,7,-1),R(20,20,7,7),
   R(7,6,22,4),I(7,7,1,3),R(21,21,7,6),
   R(7,6,28,4),I(7,7,1,3),I(8,10,16,5),I(8,8,1,7),R(7,7,8,7),
   B(7,0,12),I(25,25,1),I(26,20,0));
  const text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify({schema:'gg.guest-doom.observation.v4',sequence,
   gameTic:sequence*7,phase:'level',episode:1,map:1,health:healthAt?healthAt(sequence):handoffHealthGain&&sequence===2?80:100,ammo:50,kills:0,dead:false,levelComplete:false,
   x:0,y:0,angle:0,clearance:[1024,1024,1024,1024,1024],enemy:null,target:null,
   world:[1,0,0,0,0,0,0,7,sequence*7],reference:null,execution:[0,7,0]})+'\n'),
   modeAt=new TextDecoder().decode(text).indexOf('[0,7,0]')+1;
  assert.ok(text.length<768&&modeAt>0);image.set(text,at);
  words.push(...li(5,4096+at+modeAt),I(6,20,48),SB(5,6),
   I(7,21,-1),R(7,20,7,7),I(7,7,48),...li(5,4096+at+modeAt+4),SB(5,7),
   I(24,24,1),ST(29,24),ST(29,20,4),ST(29,26,8),
   ...li(10,4096+at),I(11,0,text.length),I(17,0,5),ECALL,
   ...li(10,4096+pixelAt),I(11,0,1),I(12,0,1),I(13,0,4),I(14,0,0),I(16,0,sequence*7),I(17,0,2),ECALL);
  at+=text.length;
 }
 words.push(HALT);assert.ok(words.length*4<=textStart);words.forEach((value,i)=>view.setUint32(i*4,value,true));
 image.set([9,20,30,255],pixelAt);const kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm'));
 if(realAssetShape){
  // Inert owned IWAD header plus zeros exercises the pinned asset-size gate.
  // This program never reads it; no Doom map/media or downloaded WAD is used.
  const asset=new Uint8Array(4196020);asset.set(Buffer.from(assets.asset,'base64'));
  assets.asset=Buffer.from(asset).toString('base64');assets.manifest={...assets.manifest,assetBytes:asset.length,assetSha256:await hash(asset)};
 }
 return {...assets,image:Buffer.from(image).toString('base64'),kernel:Buffer.from(kernel).toString('base64'),
  manifest:{...assets.manifest,imageBytes:image.length,sha256:await hash(image),kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)}};
}
function heldDoomWorkers(audit){
 // Real numerical work completes in the existing worker facade. Hold only
 // delivery of its owned result so the live CPU can demonstrate overlap.
 const workers=computeWorkers({resident:true}),gate=deferred();
 return {...workers,gate,factory:()=>{
  const worker=workers.factory(),terminate=worker.terminate.bind(worker);let receive=null;
  Object.defineProperty(worker,'onmessage',{set(value){receive=value;},get(){return event=>{
   if(event.data.kind!=='result'){receive?.(event);return;}
   audit.resultReady=true;audit.result=structuredClone(event.data.result);
   audit.deliver=()=>receive?.(event);
   gate.promise.then(()=>{audit.delivered=true;audit.deliver();});
  };}});
  worker.terminate=()=>{audit.workerTerminated=true;terminate();};return worker;
 }};
}
async function auditedDoomFactory(){
 return controlledFactory('return await core.trainAsync(...args);',undefined,null,`
 export async function createGuestLearningViewAsync(...args){const audit=globalThis.__continuousDoom;
  const view=await core.createGuestLearningViewAsync(...args);audit.views++;return view;}
 export function releaseGuestLearningView(view){const audit=globalThis.__continuousDoom;
  audit.releases++;audit.releaseStates.push({delivered:!!audit.delivered,terminated:!!audit.workerTerminated});
  return core.releaseGuestLearningView(view);}
 export async function runProcessorAsync(source,options){const audit=globalThis.__continuousDoom,
  record={before:core.inspectProcessor(source).retired};audit.runs.push(record);
  const result=await core.runProcessorAsync(source,{...options,
   ...(options.onDecision?{onDecision:async(event,control)=>{
    audit.lastSequence=event.observation.sequence;audit.lastTic=event.observation.gameTic;
    const response=await options.onDecision(event,control);await audit.onDecision?.(event,response);return response;}}:{})});
  record.result=result;audit.exports.push(result);return result;}
 export async function applyGuestLearningUpdateAsync(...args){const audit=globalThis.__continuousDoom;
  audit.mergeInput=core.cloneModel(args[0]);const result=await core.applyGuestLearningUpdateAsync(...args);
  audit.mergeOutput=core.cloneModel(result.model);return result;}`);
}
const doomReplaySeed=()=>O.updateDoomReplay(O.initSession(),[
 {input:['d','a','l','9','5','a','4','1',...'00000000'],target:'a',score:1}]).session;
const doomAudit=()=>({runs:[],exports:[],views:0,releases:0,releaseStates:[],lastSequence:0});
async function doomLearningHead(qualified=false){
 const seed=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42}),state=C.inspect(seed),words=state.words;
 for(const name of ['inputW','hiddenBias','outputW','outputBias']){
  const part=state.layout.segments[name];words.fill(0,part.offset,part.offset+part.length);
 }
 // Both cases run genuine SGD. Saturation gives a real unchanged fit; the
 // rounding-edge head yields a small observable improvement instead.
 words[state.layout.segments.outputBias.offset+seed.vocab.indexOf('a')]=qualified?31:16*1024;
 const observed=V.read(Geo.observeGeometry(seed.scene.geometry,seed.scene.time),{wordCount:words.length});
 seed.scene.geometry.localPositions=V.projectLocal(words,observed.layout,seed.scene.geometry.localPositions);return C.validateModel(seed);
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudGuestWorkbenchTests(unittest.TestCase):
    def test_fresh_workbench_normalizes_saved_training_guest_before_queued_manual_input(self):
        self.run_js(r"""
const assets=await clockPolicyFixture({realAssetShape:true}),audit=globalThis.__clockReopen={fast:false,runs:[]},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
 export async function runProcessorAsync(source,options){const audit=globalThis.__clockReopen,
  record={mode:options.clockMode,handoff:options.normalInputHandoff===true,before:core.inspectProcessor(source).retired};audit.runs.push(record);
  const result=await core.runProcessorAsync(source,{...options,...(options.onDecision?{onDecision:async(event,control)=>{
   if(event.observation.execution[0]===1&&!audit.fast){audit.fast=true;audit.pauseFirst();}return options.onDecision(event,control);}}:{})});
  record.after=core.inspectProcessor(result.model).retired;record.receipt=result.receipt;return result;}`),
 source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42});let first,reopened,execution;
try{
 first=await ready({factory,guestAssets:assets,files:await sharedFiles(source),now:()=>0});audit.pauseFirst=()=>first.wb.api.pause();
 await first.wb.api.loadDoom();first.wb.api.setDoomClockMode('training');execution=first.wb.api.toggleDoomAI();await execution;
 const encoded=first.files.get('geometric-checkpoint'),saved=C.inspectProcessor(encoded.model),before=plain(encoded.model);
 assert.ok(audit.fast);assert.equal(saved.registers[20],1);assert.equal(saved.registers[25],0);
 first.wb.cancel('TEST_NEW_OWNER');let displayed=0;
 reopened=await ready({factory,guestAssets:assets,files:first.files,now:()=>0,guestFrame:frame=>{
  if(frame){assert.equal(frame.simulationMarker,undefined);if(++displayed===3)reopened.wb.api.pause();}}});
 assert.equal(reopened.wb.status().guest.clockMode,'realtime');assert.equal(reopened.wb.status().guest.execution,null);
 assert.equal(reopened.wb.status().guest.policy,null);assert.deepEqual(C.inspectProcessor(reopened.wb.api.model()),saved);
 assert.equal(reopened.wb.api.inputGuest({key:65,pressed:true}).status,'QUEUED');execution=reopened.wb.api.start();await execution;
 const state=reopened.wb.status(),final=reopened.files.get('geometric-checkpoint'),processor=C.inspectProcessor(final.model),run=audit.runs.at(-1);
 assert.equal(run.mode,'realtime');assert.equal(run.handoff,true);assert.equal(run.before,saved.retired);
 assert.ok(processor.retired>saved.retired);assert.ok(processor.registers[24]>saved.registers[24]);
 assert.equal(processor.registers[20],0);assert.equal(processor.registers[25],1);assert.equal(processor.registers[26],0,
  'Even a brand-new owner must wait for actual normal-mode acknowledgement before the queued physical key is consumed');
 assert.equal(run.receipt.normalInputHandoffPending,false);assert.ok(run.receipt.modeRequests>=1);
 assert.equal(plain(encoded.model),before);assert.deepEqual(parameters(final.model),parameters(encoded.model));
 assert.deepEqual(final.learningState,encoded.learningState);assert.deepEqual(final.model,reopened.wb.api.model());
 assert.equal(state.guest.policy,null);assert.equal(state.service.stopReason,'PAUSED');assert.equal(state.omni.saveUncertain,false);
}finally{first?.wb.cancel('TEST_DONE');reopened?.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__clockReopen;}
""")

    def test_manual_key_and_takeover_restore_actual_normal_clock_on_the_same_training_guest(self):
        self.run_js(r"""
for(const takeover of [false,true]){
 const audit=globalThis.__clockManual={runs:[],switched:false,manualFrames:0},
  factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
  export async function runProcessorAsync(source,options){const audit=globalThis.__clockManual,
   record={mode:options.clockMode,handoff:options.normalInputHandoff===true,before:core.inspectProcessor(source).retired};audit.runs.push(record);
   const result=await core.runProcessorAsync(source,{...options,
    ...(options.onDecision?{onDecision:async(event,control)=>{
     if(event.observation.execution[0]===1&&!audit.switched){audit.switched=true;audit.takeover();}return options.onDecision(event,control);}}:{}),
    onFrame:frame=>{assert.equal(frame.simulationMarker,undefined);options.onFrame?.(frame);
     if(!options.onDecision&&++audit.manualFrames===3)audit.pause();}});
   record.after=core.inspectProcessor(result.model).retired;record.receipt=result.receipt;return result;}`),
  source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),
  h=await ready({factory,guestAssets:await clockPolicyFixture(),files:await sharedFiles(source),now:()=>0});let execution;
 audit.takeover=()=>{if(takeover)audit.ack=h.wb.api.toggleDoomAI();else audit.ack=h.wb.api.inputGuest({key:65,pressed:true});
  audit.state=h.wb.status();};audit.pause=()=>h.wb.api.pause();
 try{
  await h.wb.api.loadDoom();assert.equal(h.wb.api.setDoomClockMode('training').status,'PASS');execution=h.wb.api.toggleDoomAI();await execution;
  const state=h.wb.status(),saved=h.files.get('geometric-checkpoint'),processor=C.inspectProcessor(saved.model);
  assert.ok(audit.switched);assert.equal(audit.state.guest.clockMode,'realtime');assert.equal(audit.state.guest.policy.enabled,false);
  assert.equal(audit.state.guest.policy.reason,'MANUAL');assert.deepEqual(audit.runs.map(run=>run.mode),['training','realtime']);
  assert.equal(audit.runs[1].handoff,true);assert.equal(audit.runs[1].before,audit.runs[0].after);
  assert.ok(audit.runs[1].after>audit.runs[0].after);assert.equal(processor.registers[20],0);
  if(takeover)assert.equal(processor.registers[25],0,'Taking over does not invent a physical keypress');
  else{assert.equal(processor.registers[25],1,'The actual manual key is consumed exactly once');assert.equal(processor.registers[26],0,
   'The guest must acknowledge normal mode before consuming the human key, not run it in fast simulation');}
  assert.equal(audit.runs[1].receipt.normalInputHandoffPending,false);assert.ok(audit.runs[1].receipt.modeRequests>=1);
  assert.equal(state.guest.clockMode,'realtime');assert.equal(state.service.clockMode,'realtime');assert.equal(state.service.stopReason,'PAUSED');
  assert.equal(h.elements.get('geom-doom-clock').value,'realtime');assert.deepEqual(saved.model,h.wb.api.model());
  assert.deepEqual(parameters(saved.model),parameters(source));assert.equal(state.learningTotals.game,0);assert.equal(state.omni.saveUncertain,false);
 }finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__clockManual;}
}
""")

    def test_training_preference_is_inert_without_ai_and_old_guests_fall_back_without_reserved_controls(self):
        self.run_js(r"""
for(const supported of [true,false]){
 const audit=globalThis.__clockCompatibility={runs:[],normalFrames:0},
  factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
  export async function runProcessorAsync(source,options){const audit=globalThis.__clockCompatibility,
   record={mode:options.clockMode,before:core.inspectProcessor(source).retired};audit.runs.push(record);
   const result=await core.runProcessorAsync(source,{...options,onFrame:frame=>{
    options.onFrame?.(frame);if(!options.onDecision&&++audit.normalFrames===1)audit.pause();}});
   record.reason=result.stopReason;record.receipt=result.receipt;return result;}`),
  source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),
  h=await ready({factory,guestAssets:supported?await clockPolicyFixture():await policyInterfaceFixture({stationary:true}),
   files:await sharedFiles(source),now:()=>0});let execution;
 audit.pause=()=>{audit.beforePause=h.wb.status();h.wb.api.pause();};
 try{
  await h.wb.api.loadDoom();assert.equal(h.wb.api.setDoomClockMode('training').status,'PASS');
  assert.equal(h.wb.api.setDoomClockMode('training').status,'UNCHANGED');
  assert.throws(()=>h.wb.api.setDoomClockMode('turbo'),/CLOCK_MODE_INVALID/);
  execution=supported?h.wb.api.start():h.wb.api.toggleDoomAI();await execution;
  const state=h.wb.status();assert.ok(audit.normalFrames>=1);
  assert.ok(audit.runs.every(run=>run.receipt.modeRequests===0),'No unsupported or AI-disabled execution sends a reserved training control');
  if(supported){assert.deepEqual(audit.runs.map(run=>run.mode),['realtime']);assert.equal(state.guest.policy,null);
   assert.equal(C.inspectProcessor(h.wb.api.model()).registers[20],0);}
  else{assert.deepEqual(audit.runs.map(run=>run.mode),['training','realtime']);assert.equal(audit.runs[0].reason,'FAST_TRAINING_UNSUPPORTED');
   assert.equal(audit.beforePause.guest.policy.reason,'FAST_TRAINING_UNSUPPORTED');assert.equal(audit.beforePause.guest.policy.enabled,false);
   assert.equal(state.guest.clockMode,'realtime');assert.ok(state.guest.learning.includes('normal hastighet'));}
  assert.equal(state.service.clockMode,'realtime');assert.equal(state.service.stopReason,'PAUSED');assert.equal(state.omni.saveUncertain,false);
  assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
 }finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__clockCompatibility;}
}
""")

    def test_live_clock_changes_coalesce_with_material_ack_and_keep_the_same_guest_policy(self):
        self.run_js(r"""
const gate=deferred(),audit=globalThis.__clockFlow={gate,entered:false,predictions:0,materialQueued:false,runs:[],observations:[],fast:false,markersPublished:false},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
 export async function withPrimaryPredictorAsync(model,callback,options){return core.withPrimaryPredictorAsync(model,predict=>callback(async input=>{
  if(++globalThis.__clockFlow.predictions===3){globalThis.__clockFlow.entered=true;await globalThis.__clockFlow.gate.promise;}return predict(input);}),options);}
 export async function runProcessorAsync(source,options){const audit=globalThis.__clockFlow,record={mode:options.clockMode,before:core.inspectProcessor(source).retired};audit.runs.push(record);
  const result=await core.runProcessorAsync(source,{...options,onFrame:frame=>{audit.markersPublished||=!!frame.simulationMarker;options.onFrame?.(frame);},
   ...(options.onDecision?{onDecision:async(event,control)=>{audit.observations.push({sequence:event.observation.sequence,execution:[...event.observation.execution]});
    if(event.observation.execution[0]===1&&!audit.fast){audit.fast=true;audit.pause();}
    const response=await options.onDecision(event,control);
    if(record.mode==='training'&&!audit.resumed){const policy=audit.readPolicy();audit.resumed={health:event.observation.health,score:policy.score,pendingRows:policy.pendingRows};}
    return response;}}:{})});
  record.after=core.inspectProcessor(result.model).retired;record.reason=result.stopReason;
  if(record.mode==='realtime'&&audit.entered&&!audit.materialQueued){audit.materialQueued=true;
   const policy=audit.readPolicy();audit.drained={health:policy.latest?.health,score:policy.score,pendingRows:policy.pendingRows};
   audit.materialAck=audit.queueMaterial();await audit.materialAck;}return result;}`,null,'__clockPolicy:()=>doomPolicy,'),
 source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42});let h,execution,acknowledged=null;
h=await ready({factory,guestAssets:await clockPolicyFixture({handoffHealthGain:true}),files:await sharedFiles(source),now:()=>0,
 onStored:file=>{if(file.learningState.materials.some(row=>row.value.includes('samma klockbyte')))
  acknowledged??={retired:C.inspectProcessor(file.model).retired,policyEnabled:h.wb.status().guest.policy.enabled,
   decisions:h.wb.status().guest.policy.decisions};}});
audit.pause=()=>h.wb.api.pause();audit.queueMaterial=()=>h.wb.api.addMaterial('Material vid samma klockbyte.');audit.readPolicy=()=>h.wb.api.__clockPolicy().status();
try{
 await h.wb.api.loadDoom();const initial=C.inspectProcessor(h.wb.api.model()).retired;
 assert.equal(h.wb.status().guest.clockMode,'realtime');assert.equal(h.elements.get('geom-doom-clock').value,'realtime');
 execution=h.wb.api.toggleDoomAI();await until(()=>audit.entered);const priorPolicy=h.wb.api.__clockPolicy(),priorDecisions=h.wb.status().guest.policy.decisions;
 assert.equal(priorDecisions,1,'One real policy turn has completed before requesting a clock-only boundary');
 assert.equal(h.wb.api.setDoomClockMode('training').status,'QUEUED');
 assert.equal(h.wb.api.setDoomClockMode('realtime').status,'QUEUED');
 assert.equal(h.wb.api.setDoomClockMode('training').status,'QUEUED');
 gate.resolve();await execution;assert.equal((await audit.materialAck).status,'QUEUED');
 const state=h.wb.status(),saved=h.files.get('geometric-checkpoint');
 assert.ok(audit.fast,'The continued real guest must consume training control and acknowledge mode1');
 assert.deepEqual(audit.runs.map(run=>run.mode),['realtime','training'],'Only the latest coalesced mode starts a new native execution');
 assert.equal(audit.runs[0].reason,'PAUSED','The native execution must drain for the clock revision before any material was queued');
 assert.equal(audit.runs[1].before,audit.runs[0].after);assert.ok(audit.runs[0].after>initial);
 assert.ok(acknowledged&&acknowledged.policyEnabled,'The material/clock boundary retains the same explicitly enabled policy');
 assert.equal(h.wb.api.__clockPolicy(),priorPolicy);assert.ok(acknowledged.decisions>=priorDecisions);
 assert.ok(state.guest.policy.decisions>acknowledged.decisions,
  'The same decision counter continues across the boundary instead of creating a replacement policy');
 assert.equal(audit.drained.health,80);assert.equal(audit.resumed.health,100);
 assert.equal(audit.resumed.score,audit.drained.score);assert.equal(audit.resumed.pendingRows,audit.drained.pendingRows);
 assert.equal(audit.resumed.pendingRows,0,
  'Health gained before any resumed action is a new baseline, never credit for the proposal discarded at the clock boundary');
 assert.ok(C.inspectProcessor(saved.model).retired>acknowledged.retired,'CPU work continues after the exact material checkpoint ACK');
 assert.equal(C.inspectProcessor(saved.model).registers[20],1);assert.ok(C.inspectProcessor(saved.model).registers[24]>=2);
 assert.equal(audit.markersPublished,false);assert.equal(state.service.stopReason,'PAUSED');assert.equal(state.machine.live,false);
 assert.equal(state.guest.clockMode,'training');assert.equal(state.service.clockMode,'training');
 assert.equal(state.service.lastGuestReceipt.clockMode,'training');assert.ok(state.service.lastGuestReceipt.geometryObservations>0);
 assert.equal(state.guest.policy.reason,'PAUSED');assert.equal(state.learningTotals.game,0);assert.equal(state.omni.pending,0);
 assert.deepEqual(saved.learningState,h.wb.api.session());assert.deepEqual(saved.model,h.wb.api.model());assert.deepEqual(parameters(saved.model),parameters(source));
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__clockFlow;}
""")

    def test_global_pause_during_pending_clock_change_saves_latest_cpu_and_material_without_late_adoption(self):
        self.run_js(r"""
const gate=deferred(),audit=globalThis.__clockPause={gate,entered:false,runs:[]},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
 export async function withPrimaryPredictorAsync(model,callback,options){return core.withPrimaryPredictorAsync(model,predict=>callback(async input=>{
  if(!globalThis.__clockPause.entered){globalThis.__clockPause.entered=true;await globalThis.__clockPause.gate.promise;}return predict(input);}),options);}
 export async function runProcessorAsync(source,options){const result=await core.runProcessorAsync(source,options);
  globalThis.__clockPause.runs.push({mode:options.clockMode,model:result.model});return result;}`),
 source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),
 h=await ready({factory,guestAssets:await clockPolicyFixture(),files:await sharedFiles(source),now:()=>0});let execution;
try{
 await h.wb.api.loadDoom();const initial=C.inspectProcessor(h.wb.api.model()).retired,before=writes(h).length;
 execution=h.wb.api.toggleDoomAI();await until(()=>audit.entered);
 assert.equal(h.wb.api.setDoomClockMode('training').status,'QUEUED');
 assert.equal((await h.wb.api.addMaterial('Kunskap vid paus av klockbyte.')).status,'QUEUED');
 h.wb.api.pause();gate.resolve();await execution;const state=h.wb.status(),saved=h.files.get('geometric-checkpoint');
 assert.equal(audit.runs.length,1);assert.equal(audit.runs[0].mode,'realtime');
 assert.ok(C.inspectProcessor(saved.model).retired>initial);assert.deepEqual(C.inspectProcessor(saved.model),C.inspectProcessor(audit.runs[0].model));
 assert.deepEqual(saved.model.memory,audit.runs[0].model.memory);assert.deepEqual(parameters(saved.model),parameters(source));
 assert.ok(saved.learningState.materials.some(row=>row.value.includes('paus av klockbyte')));assert.equal(writes(h).length-before,1);
 assert.equal(state.service.stopReason,'PAUSED');assert.equal(state.guest.policy.enabled,false);assert.equal(state.machine.live,false);
 assert.equal(state.learningTotals.game,0);assert.equal(state.guest.learningStats.retained,0);assert.equal(state.omni.pending,0);
 assert.equal(state.omni.saveUncertain,false);assert.deepEqual(saved.model,h.wb.api.model());
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__clockPause;}
""")

    def test_pending_game_trial_leaves_one_compiled_vm_running_past_two_training_windows(self):
        self.run_js(r"""
const audit=globalThis.__continuousDoom=doomAudit(),workers=heldDoomWorkers(audit),continueGuest=deferred(),
 factory=await auditedDoomFactory(),source=await doomLearningHead(),replay=doomReplaySeed(),
 packed=await packModel(source,{learningState:replay}),
 h=await ready({factory,computeWorkerFactory:workers.factory,guestAssets:await clockPolicyFixture({frames:96}),
  files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])});let execution;
audit.onDecision=async event=>{if(event.observation.sequence===48){audit.atHold=true;await continueGuest.promise;}};
try{
 await h.wb.api.loadDoom();const initial=writes(h).length,before=C.inspectProcessor(h.wb.api.model()).retired;
 execution=h.wb.api.toggleDoomAI();await until(()=>audit.atHold&&audit.resultReady,20);
 assert.equal(audit.lastSequence,48);assert.equal(audit.lastTic,336);
 assert.equal(audit.runs.length,1);assert.equal(audit.exports.length,0,'A pending numerical result never exports the live CPU/RAM');
 assert.equal(audit.views,1);assert.equal(audit.releases,0);assert.equal(workers.packets.length,1,'One source version owns at most one trial');
 assert.equal(workers.packets[0].model.machine,undefined);assert.equal(workers.packets[0].model.memory,undefined);
 assert.equal(writes(h).length,initial);assert.equal(h.wb.status().learningTotals.game,0);
 h.wb.api.pause();continueGuest.resolve();await execution;
 const saved=h.files.get('geometric-checkpoint'),actual=audit.exports.at(-1),state=h.wb.status();
 assert.ok(C.inspectProcessor(saved.model).retired>before);assert.deepEqual(saved.model.memory,actual.model.memory);
 assert.deepEqual(C.inspectProcessor(saved.model),C.inspectProcessor(actual.model));assert.deepEqual(parameters(saved.model),parameters(source));
 assert.equal(writes(h).length-initial,1);assert.equal(state.service.checkpoints,1);assert.equal(state.guest.policy.reason,'PAUSED');
 assert.equal(state.learningTotals.game,0);assert.equal(state.omni.saveUncertain,false);assert.deepEqual(saved.model,h.wb.api.model());
 assert.ok(audit.workerTerminated);assert.ok(audit.releaseStates.every(row=>row.terminated||row.delivered),
  'The inference/source lease outlives cancellation of its outstanding numerical job');
 const acknowledged=plain(saved);workers.gate.resolve();await turn();await turn();
 assert.equal(plain(h.files.get('geometric-checkpoint')),acknowledged,'A queued late worker callback cannot adopt after PAUSA');
}finally{continueGuest.resolve();workers.gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__continuousDoom;}
""")

    def test_rejected_game_trial_does_not_drain_recreate_or_checkpoint_the_live_vm(self):
        self.run_js(r"""
const audit=globalThis.__continuousDoom=doomAudit(),workers=heldDoomWorkers(audit),continueGuest=deferred(),
 factory=await auditedDoomFactory(),source=await doomLearningHead(),replay=doomReplaySeed(),
 packed=await packModel(source,{learningState:replay}),
 h=await ready({factory,computeWorkerFactory:workers.factory,guestAssets:await clockPolicyFixture({frames:96}),
  files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])});let execution;
audit.onDecision=async event=>{
 if(event.observation.sequence===48){audit.atHold=true;await continueGuest.promise;}
 if(event.observation.sequence===72)h.wb.api.pause();
};
try{
 await h.wb.api.loadDoom();const initial=writes(h).length;execution=h.wb.api.toggleDoomAI();
 await until(()=>audit.atHold&&audit.resultReady,20);workers.gate.resolve();
 await until(()=>h.wb.status().guest.learningStats.fitRejected>=1);
 assert.equal(audit.result.status,'PASS');assert.equal(audit.result.metricsComplete,true);
 assert.equal(audit.result.after.loss,audit.result.before.loss,'A real saturated SGD fit gives no quantized gain');
 assert.equal(audit.exports.length,0);assert.equal(audit.runs.length,1);assert.equal(audit.views,1);assert.equal(audit.releases,0);
 assert.equal(writes(h).length,initial);assert.equal(h.wb.status().learningTotals.game,0);
 continueGuest.resolve();await execution;
 const state=h.wb.status(),saved=h.files.get('geometric-checkpoint');
 assert.equal(audit.lastSequence,72);assert.equal(audit.runs.length,1);assert.equal(audit.exports.length,1);
 assert.equal(audit.views,1);assert.equal(writes(h).length-initial,1,'Only explicit PAUSA creates the guest checkpoint');
 assert.deepEqual(saved.model.memory,audit.exports[0].model.memory);assert.deepEqual(parameters(saved.model),parameters(source));
 assert.deepEqual(saved.learningState,replay);assert.deepEqual(h.wb.api.model(),saved.model);
 assert.equal(state.guest.learningStats.retained,0);assert.equal(state.guest.policy.reason,'PAUSED');assert.equal(state.omni.saveUncertain,false);
}finally{continueGuest.resolve();workers.gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__continuousDoom;}
""")

    def test_qualified_game_trial_merges_latest_cpu_and_new_replay_only_after_exact_ack(self):
        self.run_js(r"""
const audit=globalThis.__continuousDoom=doomAudit(),workers=heldDoomWorkers(audit),continueGuest=deferred(),saveAck=deferred(),
 factory=await auditedDoomFactory(),source=await doomLearningHead(true),replay=doomReplaySeed(),
 packed=await packModel(source,{learningState:replay}),
 h=await ready({factory,computeWorkerFactory:workers.factory,
  guestAssets:await clockPolicyFixture({frames:96,healthAt:sequence=>sequence<20?20:sequence<40?40:60}),
  files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),onStored:file=>{
   if(C.inspect(file.model).steps>0&&!audit.stored){audit.stored=file;audit.storedSequence=audit.lastSequence;}
  }});let execution;
audit.onDecision=async event=>{if(event.observation.sequence===48){audit.atHold=true;await continueGuest.promise;}};
try{
 await h.wb.api.loadDoom();const initial=writes(h).length,sourceCpu=C.inspectProcessor(h.wb.api.model()).retired;
 execution=h.wb.api.toggleDoomAI();await until(()=>audit.atHold&&audit.resultReady,20);
 assert.equal(audit.runs.length,1);assert.equal(audit.exports.length,0);assert.equal(writes(h).length,initial);
 assert.equal(audit.views,1);assert.ok(h.wb.status().guest.policy.pendingRows>0,'Measured health outcomes arrive after the frozen trial panel');
 assert.equal(workers.packets[0].dataset.validation.count,1);assert.deepEqual(h.wb.api.session(),replay);
 h.options.writeGate=saveAck.promise;workers.gate.resolve();
 await until(()=>h.wb.status().guest.learningStats.qualified>0);continueGuest.resolve();await until(()=>!!audit.stored);
 const stored=audit.stored,actual=audit.exports[0],storedCpu=C.inspectProcessor(stored.model);
 assert.ok(audit.result.after.loss<audit.result.before.loss);assert.ok(storedCpu.retired>sourceCpu);
 assert.deepEqual(stored.model.memory,actual.model.memory);assert.deepEqual(storedCpu,C.inspectProcessor(actual.model));
 assert.deepEqual(stored.model.memory,audit.mergeInput.memory);assert.deepEqual(storedCpu,C.inspectProcessor(audit.mergeInput));
 assert.equal(C.inspect(stored.model).steps,1);assert.equal(C.inspect(h.wb.api.model()).steps,0,
  'An on-disk replacement awaiting its exact ACK is still an unadopted candidate');
 assert.equal(h.wb.status().learningTotals.game,0);assert.deepEqual(h.wb.api.session(),replay);
 assert.equal(audit.runs.length,1,'The guest cannot resume before the matching checkpoint acknowledgement');
 const material=stored.learningState.materials.find(row=>row.owner===O.DOOM_REPLAY_OWNER);
 assert.ok(material&&material.returns.length>1&&material.returns.length<=16);
 assert.notEqual(O.serializeSession(stored.learningState),O.serializeSession(replay),
  'Replay measured while the worker was pending is folded into the same acknowledged checkpoint');
 assert.ok(O.sessionBytes(stored.learningState)<=O.MAX_SESSION_BYTES);
 audit.onDecision=event=>{if(event.observation.sequence>=audit.storedSequence+3)h.wb.api.pause();};
 saveAck.resolve();await execution;
 const state=h.wb.status(),final=h.files.get('geometric-checkpoint');
 assert.equal(state.learningTotals.game,1);assert.equal(state.guest.learningStats.retained,1);
 assert.equal(audit.runs.length,2);assert.equal(audit.views,2);assert.equal(writes(h).length-initial,2);
 assert.equal(audit.runs[1].before,storedCpu.retired);assert.ok(C.inspectProcessor(final.model).retired>storedCpu.retired);
 assert.deepEqual(parameters(final.model),parameters(stored.model));assert.deepEqual(final.model.memory,audit.exports[1].model.memory);
 assert.deepEqual(final.model,h.wb.api.model());assert.deepEqual(final.learningState,h.wb.api.session());assert.equal(state.omni.saveUncertain,false);
}finally{continueGuest.resolve();workers.gate.resolve();saveAck.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__continuousDoom;}
""")

    def test_material_during_policy_prediction_resumes_the_same_bounded_policy(self):
        self.run_js(r"""
const gate=deferred(),audit=globalThis.__policyMaterial={gate,entered:false,continued:false},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,
  `export async function withPrimaryPredictorAsync(model,callback,options){return core.withPrimaryPredictorAsync(model,predict=>callback(async input=>{
     if(!globalThis.__policyMaterial.entered){globalThis.__policyMaterial.entered=true;await globalThis.__policyMaterial.gate.promise;}
     return predict(input);}),options);}`),
 source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),packed=await packModel(source,{learningState:O.initSession()});
let h,execution;
h=await ready({factory,guestAssets:await policyInterfaceFixture(),files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),
 onStored:file=>{if(file.learningState.materials.some(row=>row.value.includes('nytt material')))
    audit.continued||=h.wb.status().guest.policy?.enabled===true;}});
try{
 await h.wb.api.loadDoom();execution=h.wb.api.toggleDoomAI();await until(()=>audit.entered);
 assert.equal((await h.wb.api.addMaterial('Nytt material under ett AI-beslut.')).status,'QUEUED');gate.resolve();await execution;
 const state=h.wb.status();assert.ok(audit.continued,'An internal material boundary must preserve the explicitly started policy');
 assert.ok(state.guest.policy.decisions>=16);assert.equal(state.guest.policy.reason,'GAME_STOPPED');
 assert.ok(h.wb.api.session().materials.some(row=>row.value.includes('nytt material')));assert.equal(state.omni.pending,0);
 assert.equal(state.omni.saveUncertain,false);assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__policyMaterial;}
""")

    def test_game_trial_is_revoked_by_takeover_close_mode_material_and_query(self):
        for mode in ('manual', 'close', 'mode', 'material', 'query'):
            with self.subTest(mode=mode):
                self.run_js(r"""
const mode=__MODE__,audit=globalThis.__continuousDoom=doomAudit(),workers=heldDoomWorkers(audit),continueGuest=deferred(),
 factory=await auditedDoomFactory(),source=await doomLearningHead(),packed=await packModel(source,{learningState:doomReplaySeed()});
let h,execution,command;
h=await ready({factory,computeWorkerFactory:workers.factory,guestAssets:await clockPolicyFixture({frames:96}),
 files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),
 guestFrame:frame=>{if(frame&&audit.commandIssued&&mode==='manual')h.wb.api.pause();},
 onStored:file=>{if(audit.commandIssued&&mode==='close'&&file.model.schema!==C.GUEST_MODEL_SCHEMA)h.wb.api.pause();}});
audit.onDecision=async event=>{
 if(event.observation.sequence===48){audit.atHold=true;await continueGuest.promise;}
 if(audit.commandIssued&&event.observation.sequence>48)h.wb.api.pause();
};
try{
 await h.wb.api.loadDoom();execution=h.wb.api.toggleDoomAI();await until(()=>audit.atHold&&audit.resultReady,20);
 assert.equal(audit.exports.length,0);assert.equal(audit.views,1);audit.commandIssued=true;
 if(mode==='manual')command=h.wb.api.inputGuest({key:65,pressed:true});
 else if(mode==='close')command=h.wb.api.unloadDoom();
 else if(mode==='mode')command=h.wb.api.setDoomClockMode('training');
 else if(mode==='material')command=h.wb.api.addMaterial('Kunskap medan spelprovet väntar.');
 else command=h.wb.api.predict('hej ');
 continueGuest.resolve();await command;await execution;
 const state=h.wb.status(),saved=h.files.get('geometric-checkpoint');
 assert.ok(audit.workerTerminated,'The finite numerical owner is cancelled at the explicit handoff');
 assert.ok(audit.releaseStates.length>0&&audit.releaseStates.every(row=>row.terminated||row.delivered));
 assert.equal(state.learningTotals.game,0);assert.equal(state.guest.learningStats.retained,0);
 assert.deepEqual(parameters(saved.model),parameters(source));assert.deepEqual(saved.model,h.wb.api.model());assert.equal(state.omni.saveUncertain,false);
 if(mode==='close')assert.equal(state.guest.installed,false);
 else{assert.ok(C.inspectProcessor(saved.model).retired>0);assert.deepEqual(saved.model.memory,audit.exports.at(-1).model.memory);}
 if(mode==='material')assert.ok(saved.learningState.materials.some(row=>row.value.includes('kunskap medan')));
 const retained=plain(saved);workers.gate.resolve();await turn();await turn();
 assert.equal(plain(h.files.get('geometric-checkpoint')),retained,'A late result cannot adopt after '+mode);
 assert.equal(h.wb.status().learningTotals.game,0);
}finally{continueGuest.resolve();workers.gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__continuousDoom;}
""".replace('__MODE__', repr(mode)))

    def test_same_network_game_policy_observes_decides_replays_and_keeps_guest_position(self):
        self.run_js(r"""
// An owned RV32 interface world advances its actual telemetry every frame.
// This proves integration/ownership, never Doom ability or reward causality.
const assets=await fixture(),image=new Uint8Array(16384),view=new DataView(image.buffer),words=[I(17,0,11),ECALL];
let at=4096;
for(let sequence=1;sequence<=21;sequence++){
 const text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify({schema:'gg.guest-doom.observation.v1',sequence,
  gameTic:sequence*7,phase:'level',episode:1,map:1,health:100,ammo:50,kills:0,dead:false,levelComplete:false,
  x:sequence*64*65536,y:0})+'\n');
 image.set(text,at);words.push(...li(10,4096+at),I(11,0,text.length),I(17,0,5),ECALL,
  ...li(10,4096+15000),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(16,0,sequence*7),I(17,0,2),ECALL,
  ...Array.from({length:8},()=>[I(17,0,4),ECALL]).flat());at+=text.length;
}
words.push(HALT);words.forEach((value,i)=>view.setUint32(i*4,value,true));image.set([255,0,0,255,0,255,0,255],15000);
const kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 guestAssets={...assets,image:Buffer.from(image).toString('base64'),kernel:Buffer.from(kernel).toString('base64'),
  manifest:{...assets.manifest,imageBytes:image.length,sha256:await hash(image),kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)}},
 source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),packed=await packModel(source,{learningState:O.initSession()}),
 h=await ready({guestAssets,files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])});
try{
 await h.wb.api.loadDoom();const state=await h.wb.api.toggleDoomAI(),saved=h.files.get('geometric-checkpoint'),p=state.guest.policy;
 assert.ok(p.decisions>=16&&p.modelChoices>0);assert.equal(p.enabled,false);assert.equal(p.reason,'GAME_STOPPED');
 assert.equal(p.continuous,true);assert.equal(p.maxDecisions,null);assert.equal(p.maxMs,null,'The UI starts foreground AI until explicit pause/takeover, with no old automatic cap');
 assert.ok(p.outcomes.newTiles>=16&&p.score>0);assert.equal(state.service.frames,21);
 assert.equal(C.inspectProcessor(h.wb.api.model()).retired,C.inspectProcessor(saved.model).retired);
 assert.ok(C.inspectProcessor(saved.model).retired>400);assert.equal(saved.model.machine.assetHash,source.machine?.assetHash??guestAssets.manifest.assetSha256);
 const owned=saved.learningState.materials.find(row=>row.owner===O.DOOM_REPLAY_OWNER);
 assert.ok(owned&&owned.returns.length>0&&owned.returns.length<=16&&owned.returns.every(value=>value>0));
 assert.ok(!state.guest.learning.includes('GEOMETRIC_DATASET_INVALID'),state.guest.learning);
 assert.equal(state.omni.saveUncertain,false);assert.equal(state.running,false);
 assert.deepEqual(h.wb.api.model(),saved.model);assert.equal(state.learningTotals.total,state.learningTotals.game);
assert.ok(h.elements.get('geom-doom-ai-status').textContent.includes('nätprioriteringar'));
assert.ok(h.elements.get('geom-doom-ai-status').textContent.includes('målstyrda delval'));
}finally{h.wb.cancel('TEST_DONE');}
""")

    def test_primary_headroom_keeps_initial_16_and_remaps_compact_16_exactly_without_startup_writes(self):
        self.run_js(r"""
for(const pointsPerCloud of [256,89]){
 const original=C.createModel(scene(pointsPerCloud),O.OMNI_VOCAB,{hidden:16,context:16,seed:20261204}),
  packed=await packModel(original,{label:'Primary reserve fixture',learningState:O.initSession()}),stored=await unpackModel(packed.base64),
  files=new Map([['geometric-checkpoint',stored]]),requests=[],h=await ready({files,ensureCapacity:required=>{requests.push(required);return scene(Math.ceil(required/9));}}),
  model=h.wb.api.model();
 assert.deepEqual(C.inspect(model).words,C.inspect(original).words,'memory allocation preserves every logical word');
 assert.equal(model.hidden,16);assert.equal(model.context,16);assert.equal(model.scene.geometry.clouds,9);assert.equal(writes(h).length,0);
 if(pointsPerCloud===256){assert.equal(requests.length,0);assert.equal(model.scene.geometry.count,2304);assert.equal(h.wb.status().modelFile.matchesModel,true);}
 else{assert.deepEqual(requests,[Math.ceil(C.requiredPoints(16,64,null,16)/.75)]);assert.ok(C.describe(model).requiredPoints/model.scene.geometry.count<=.75);
  assert.equal(h.wb.status().primaryHeadroom.status,'EXPANDED');assert.equal(h.wb.status().modelFile.matchesModel,false);
  assert.match(h.elements.get('geom-fact-reserve').textContent,/801 →/);}
}
""")

    def test_primary_headroom_61_preserves_files_processor_and_words_on_pause_and_reload(self):
        self.run_js(r"""
let seed;seed=await ready({guestAssets:await fileCommitFixture(),guestFrame:value=>{if(value)seed.wb.api.pause();}});
await seed.wb.api.loadDoom();await seed.wb.api.start();await seed.wb.api.unloadDoom();
const carrier=scene(320);for(const key of ['centers','frames','orientations','cloudSpin','cloudOrbit'])carrier.geometry[key].set(seed.wb.api.model().scene.geometry[key]);
let original=C.createModel(carrier,O.OMNI_VOCAB,{hidden:61,context:16,seed:20261204});original.files=C.cloneModel(seed.wb.api.model()).files;
original=C.attachProgram(original,Uint32Array.from([I(1,0,7),HALT]),{ramBytes:256});original=(await C.runProcessorAsync(original,{instructions:1,budgetMs:0})).model;
const packed=await packModel(original,{label:'61 neurons with retained files',learningState:O.cloneSession(seed.wb.api.session())}),stored=await unpackModel(packed.base64),
 files=new Map([['geometric-checkpoint',stored]]),requests=[];let h;
const preservedScene=model=>{assert.equal(model.scene.time,original.scene.time);
 for(const key of ['centers','frames','orientations','cloudSpin','cloudOrbit'])assert.deepEqual(model.scene.geometry[key],original.scene.geometry[key]);
 for(const key of ['centerCloud','normalizationScale','phaseBits','epoch'])assert.equal(model.scene.geometry[key],original.scene.geometry[key]);};
h=await ready({files,ensureCapacity:required=>{
 requests.push(required);const template=scene(Math.ceil(required/9/32)*32),g=template.geometry;
 // The renderer still owns another scene while the saved model is loading.
 template.time=0;g.centerCloud=1;g.centers.fill(0,3,6);g.cloudOrbit.fill(0,3,6);g.centers[6]=1.25;
 g.orientations[6]=17;g.cloudSpin[6]=.5;g.cloudOrbit[6]=.125;g.frames.set([1,0,0,0,1,0,0,0,1],18);
 g.normalizationScale=.25;g.phaseBits=2;S.validateScene(template);return template;
},geometryPhase:event=>{if(event?.verified&&!event.processor)h.wb.api.pause();}});
assert.ok(C.describe(original).requiredPoints/2880>=.90);assert.equal(requests.length,1);assert.ok(h.wb.status().requiredPoints/h.wb.status().worldPoints<=.75);
assert.deepEqual(C.inspect(h.wb.api.model()).words,C.inspect(original).words);assert.deepEqual(C.inspectProcessor(h.wb.api.model()),C.inspectProcessor(original));
preservedScene(h.wb.api.model());
assert.equal(plain(h.wb.api.model().files),plain(original.files));assert.equal(writes(h).length,0);assert.equal(h.wb.status().modelFile.matchesModel,false);
const result=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.acceptedPasses,0);
assert.equal(writes(h).length,1,'normal operation durably stores the larger retained best even though no learning trial wins');assert.equal(files.size,1);
const reopened=await ready({files});assert.equal(writes(reopened).length,0);assert.equal(reopened.wb.status().hidden,61);
assert.deepEqual(C.inspect(reopened.wb.api.model()).words,C.inspect(original).words);assert.equal(plain(reopened.wb.api.model().files),plain(original.files));
preservedScene(reopened.wb.api.model());
assert.equal(reopened.wb.status().worldPoints,h.wb.status().worldPoints);assert.equal(reopened.wb.status().modelFile.matchesModel,true);
""")

    def test_primary_headroom_caps_and_refusals_retain_the_previous_model_without_repeat_spins(self):
        self.run_js(r"""
for(const mode of ['none','same','oversized','refused','cap']){
 let original=C.createModel(scene(mode==='cap'?900:320),O.OMNI_VOCAB,{hidden:mode==='cap'?128:61,context:16,seed:20261204});
 if(mode==='cap')original=C.attachProgram(original,Uint32Array.of(HALT),{ramBytes:8192});
 const packed=await packModel(original,{label:'Capacity bound fixture',learningState:O.initSession()}),stored=await unpackModel(packed.base64),files=new Map([['geometric-checkpoint',stored]]);let requests=0;
 const h=await ready({files,ensureCapacity:required=>{requests++;assert.ok(required<=8192);
  if(mode==='refused')throw Error('GEOMETRIC_CAPACITY_EXCEEDED');
  if(mode==='oversized'){const excess=scene(320);excess.geometry.count=8352;return excess;}
  return mode==='none'?null:mode==='same'?scene(320):scene(910);
 }});
 assert.deepEqual(C.inspect(h.wb.api.model()).words,C.inspect(original).words);assert.equal(h.wb.status().hidden,original.hidden);assert.equal(writes(h).length,0);
 await h.wb.api.prepare();await h.wb.api.prepare();assert.equal(requests,1,'unchanged refusal/cap cannot spin or repeatedly copy the model');
 if(mode==='cap'){assert.equal(h.wb.status().worldPoints,8190);assert.equal(h.wb.status().primaryHeadroom.status,'FULL');assert.equal(h.wb.status().modelFile.matchesModel,false);}
 else{assert.equal(plain(h.wb.api.model()),plain(original));assert.equal(h.wb.status().modelFile.matchesModel,true);
  assert.ok(['NO_CAPACITY','FULL'].includes(h.wb.status().primaryHeadroom.status));}
 assert.match(h.elements.get('geom-fact-reserve').textContent,h.wb.status().primaryHeadroom.status==='FULL'?/punktgränsen nådd/:/större yta saknas/);
 assert.equal(files.get('geometric-checkpoint'),stored);
}
""")

    def test_completed_file_commit_is_durable_before_automatic_resume_and_explicit_pause(self):
        self.run_js(r"""
for(const compiled of [false,true]){
 const gate=deferred(),sequences=new Set();let h,frames=0,stored=null;
 h=await ready({guestAssets:await fileCommitFixture(compiled),guestFrame:value=>{
  if(!value||sequences.has(value.sequence))return;sequences.add(value.sequence);frames++;
  assert.equal(h.wb.status().service.checkpoints,1,'file commit must be acknowledged before guest executes the next frame');h.wb.api.pause();
 }});
 await h.wb.api.loadDoom();const learned=parameters(h.wb.api.model()),before=writes(h).length;
 h.options.writeGate=gate.promise;h.options.onStored=file=>{stored=file;};
 const run=h.wb.api.start();
 try{
  await until(()=>stored!==null);assert.equal(fileMarker(stored.model),0xdecafbad);assert.equal(frames,0);
  assert.equal(stored.model.memory.schema,C.FILE_MEMORY_SCHEMA);assert.equal(stored.model.files,undefined,'active guest retains its one paged address space');
  assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().service.activity,'SAVING');
  assert.equal(h.wb.status().service.checkpoints,0,'durability requires the matching acknowledgement');
  assert.equal(fileMarker(h.wb.api.model()),0,'unacknowledged state must not replace the canonical model');
  const savedRetired=C.inspectProcessor(stored.model).retired;
  h.options.writeGate=null;gate.resolve();const result=await run;
  assert.equal(frames,1);assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.checkpoints,2);
  assert.ok(result.service.retiredInstructions>savedRetired,'guest continues after the completed file boundary');
  assert.equal(result.service.retiredInstructions,C.inspectProcessor(h.wb.api.model()).retired,'boundary instruction counts are accumulated exactly once');
  assert.equal(fileMarker(h.wb.api.model()),0xdecafbad);assert.deepEqual(parameters(h.wb.api.model()),learned);
  assert.equal(writes(h).length,before+2,'one overwrite at file close, one at the requested pause');assert.equal(h.files.size,1);
 }finally{gate.resolve();h.wb.cancel('TEST_END');await run.catch(()=>{});}
}
""")

    def test_file_commit_does_not_restart_the_budget_while_awaiting_durability(self):
        self.run_js(r"""
for(const mode of ['budget','pause']){
 let time=0,h,frames=0;
 h=await ready({guestAssets:await fileCommitFixture(),now:()=>time,guestFrame:value=>{if(value)frames++;}});
 await h.wb.api.loadDoom();const before=writes(h).length;
 h.options.onStored=()=>{if(mode==='budget')time=1500;else h.wb.api.pause();};
 const result=await h.wb.api.start({budgetSeconds:1});
 assert.equal(frames,0,'time limit or pause received during the same commit prevents automatic resume');
 assert.equal(result.service.stopReason,mode==='budget'?'BUDGET':'PAUSED');assert.equal(result.service.checkpoints,1);
 assert.equal(result.lastReceipt.fileCommit,true);assert.equal(fileMarker(h.files.get('geometric-checkpoint').model),0xdecafbad);
 assert.equal(writes(h).length,before+1);assert.equal(h.files.size,1);
}
""")

    def test_uncertain_file_commit_ack_stops_without_execution_or_automatic_rewrite(self):
        self.run_js(r"""
for(const badAck of [false,true]){
 let frames=0;const h=await ready({guestAssets:await fileCommitFixture(),guestFrame:value=>{if(value)frames++;}});
 await h.wb.api.loadDoom();const before=writes(h).length,canonical=plain(h.wb.api.model());
 if(badAck)h.options.badAck=true;else h.options.writeError=true;
 await assert.rejects(h.wb.api.start(),badAck?/GEOMETRIC_SAVE_UNVERIFIED/:/TEST_POST_REPLACE_ERROR/);
 assert.equal(frames,0);assert.equal(h.wb.status().omni.saveUncertain,true);assert.equal(h.wb.status().service.checkpointUncertain,true);
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().running,false);
 assert.equal(writes(h).length,before+1,'an unknown write outcome must never be retried automatically');
 assert.equal(plain(h.wb.api.model()),canonical);assert.equal(fileMarker(h.files.get('geometric-checkpoint').model),0xdecafbad);
 const recovered=await ready({files:h.files});assert.equal(writes(recovered).length,0);
 assert.equal(fileMarker(recovered.wb.api.model()),0xdecafbad,'explicit verified reload recovers the checkpoint that actually committed');
}
""")

    def test_closed_files_remain_in_same_checkpoint_through_material_learning_and_reopen(self):
        self.run_js(r"""
let h;const assets=await fileCommitFixture();
h=await ready({guestAssets:assets,guestFrame:value=>{if(value)h.wb.api.pause();}});
await h.wb.api.loadDoom();await h.wb.api.start();const learned=parameters(h.wb.api.model());
const closed=await h.wb.api.unloadDoom(),archive=plain(h.wb.api.model().files);
assert.equal(closed.guest.installed,false);assert.equal(h.wb.api.model().memory,undefined);assert.equal(h.wb.api.model().files.schema,C.FILE_MEMORY_SCHEMA);
assert.equal(closed.geometryBytes,S.sceneBytes(h.wb.api.model().scene)+C.describe(h.wb.api.model()).files.coordinateBytes,'UI accounts for the retained file coordinates in its existing geometry total');
assert.match(h.elements.get('geom-material-status').textContent,/namngivna filer/);assert.deepEqual(parameters(h.wb.api.model()),learned);
const reopened=await ready({files:h.files,guestAssets:assets});assert.equal(plain(reopened.wb.api.model().files),archive);
await reopened.wb.api.addMaterial('Namngivna filer ska finnas kvar när samma modell lär vidare.');
const trained=await reopened.wb.api.start({steps:2,maxPasses:1,minDelta:0});assert.equal(trained.service.passes,1);assert.equal(trained.service.acceptedPasses,1);
assert.equal(plain(reopened.wb.api.model().files),archive);assert.equal(plain(h.files.get('geometric-checkpoint').model.files),archive);
await reopened.wb.api.loadDoom();assert.equal(reopened.wb.api.model().files,undefined);assert.equal(fileMarker(reopened.wb.api.model()),0xdecafbad);
assert.equal(h.files.size,1,'the named files share the sole canonical checkpoint through close, learning and open');
""")

    def test_live_guest_keeps_one_execution_and_memory_past_an_internal_instruction_bound(self):
        self.run_js(r"""
const coreUrl=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url).href,
 wbUrl=new URL('./qml/components/engine/RelationCloudGeometricWorkbench.js',import.meta.url);
// Shrink the numerical bound at the real core boundary. Keep production
// Workbench policy, CPU, RAM, codec and pause/save behavior unchanged.
const shim='import * as core from '+JSON.stringify(coreUrl)+';export * from '+JSON.stringify(coreUrl)+';'
 +'export async function runProcessorAsync(model,options){globalThis.__guestBoundCalls++;return core.runProcessorAsync(model,{...options,instructions:3});}',
 shimUrl='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let text=await readFile(wbUrl,'utf8');text=text.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,wbUrl).href));
text=text.replace('import * as G from '+JSON.stringify(coreUrl)+';','import * as G from '+JSON.stringify(shimUrl)+';');
const factory=(await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'))).createGeometricWorkbench;
for(const compiled of [false,true]){
 let assets=await rateFixture();
 if(compiled){const kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm'));
  assets={...assets,kernel:Buffer.from(kernel).toString('base64'),manifest:{...assets.manifest,kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)}};}
 let h;const frames=new Set();
 h=await ready({factory,guestAssets:assets,guestFrame:value=>{if(value){frames.add(value.sequence);if(frames.size===4)h.wb.api.pause();}}});
 await h.wb.api.loadDoom();const before=parameters(h.wb.api.model()),savedBefore=writes(h).length;
 globalThis.__guestBoundCalls=0;const result=await h.wb.api.start({budgetSeconds:0});
 assert.deepEqual([...frames],[1,2,3,4]);assert.equal(result.service.stopReason,'PAUSED');assert.ok(result.service.retiredInstructions>3);
 assert.equal(globalThis.__guestBoundCalls,1,'no restart or model export at the artificial numerical bound');
 assert.equal(writes(h).length,savedBefore+1,'save exactly once on the requested pause');
 assert.deepEqual(parameters(h.wb.api.model()),before);assert.equal(result.service.checkpoints,1);
 assert.equal(C.inspectProcessor(h.wb.api.model()).devices[68],4,'all frames came from the same advancing coordinate machine');
}
delete globalThis.__guestBoundCalls;
""")

    def test_guest_rates_use_recent_callbacks_and_actual_tics_and_clear_on_stall_pause_and_resume(self):
        self.run_js(r"""
const assets=await rateFixture();let time=0,h,count=0;
h=await ready({guestAssets:assets,now:()=>time,guestFrame:frame=>{
 if(!frame||h?.wb.status().service?.activity!=='PROGRAM')return;
 count++;const s=h.wb.status().service;
 assert.equal(s.frames,count,'cumulative completed pictures stay separate from the recent rate');
 assert.equal(s.gameTic,20+2*(count-1),'telemetry comes from the actual guest a6 register');
 if(count===1){assert.equal(s.frameHz,0);assert.equal(s.gameTicHz,0);time=250;}
 if(count===2){assert.equal(s.frameHz,4);assert.equal(s.gameTicHz,8);time=500;}
 if(count===3){
  assert.equal(s.frameHz,4);assert.equal(s.gameTicHz,8);
  time=1500;const slowing=h.wb.status().service;
  assert.equal(slowing.frameHz,4/3);assert.equal(slowing.gameTicHz,8/3);
  time=2501;const stalled=h.wb.status().service;
  assert.equal(stalled.frameHz,0);assert.equal(stalled.gameTicHz,0);assert.equal(stalled.frames,3);
  time=3000;
 }
 if(count===4){
  assert.equal(s.frameHz,0,'a new frame after a stall needs fresh interval evidence');assert.equal(s.gameTicHz,0);
  h.wb.api.pause();assert.equal(h.wb.status().service.frameHz,0);assert.equal(h.wb.status().service.gameTicHz,0);
 }
}});
await h.wb.api.loadDoom();const paused=await h.wb.api.start();
assert.equal(count,4);assert.equal(paused.service.frames,4);assert.equal(paused.service.frameHz,0);assert.equal(paused.service.gameTicHz,0);
time=10000;assert.equal(h.wb.status().service.frameHz,0);assert.equal(h.wb.status().service.gameTicHz,0);
let reopened,received=0;
reopened=await ready({files:h.files,guestAssets:assets,now:()=>time,guestFrame:frame=>{
 if(!frame||reopened?.wb.status().service?.activity!=='PROGRAM')return;
 received++;const s=reopened.wb.status().service;assert.equal(s.frames,1);assert.equal(s.frameHz,0);assert.equal(s.gameTicHz,0);reopened.wb.api.pause();
}});
const resumed=await reopened.wb.api.start();assert.equal(received,1);assert.equal(resumed.service.frameHz,0);assert.equal(resumed.service.gameTicHz,0);
""")

    def test_guest_canvas_reuses_fixed_size_image_storage_and_resets_it_on_close(self):
        self.run_js(r"""
const source=await readFile('./qml/components/engine/RelationCloud.js','utf8'),
 start=source.indexOf('        let guestFramesRendered=0,'),end=source.indexOf('        const guestKey=',start);
assert.ok(start>=0&&end>start,'run the production guest presentation functions');
const canvasWrites=[],canvases=[];let allocations=0,contextReads=0;
const context={fillRect(){},fillText(){},putImageData(image){canvasWrites.push({image,pixels:Array.from(image.data)});}};
const document={createElement(type){
 assert.equal(type,'canvas');let width=300,height=150;const canvas={dimensionWrites:0,tabIndex:0,setAttribute(){},remove(){},
  get width(){return width;},set width(value){this.dimensionWrites++;width=value;},
  get height(){return height;},set height(value){this.dimensionWrites++;height=value;},
  getContext(type){assert.equal(type,'2d');contextReads++;return context;}};
 canvases.push(canvas);return canvas;
}};
class ImageData{constructor(width,height){allocations++;this.width=width;this.height=height;this.data=new Uint8ClampedArray(width*height*4);}}
const stage={append(){},classList:{toggle(){}}},ui=new Function('document','ImageData','$','resize','bindGuestKeys',
 source.slice(start,end)+';return {showGuestMode,drawGuestFrame,observe:()=>({guestFramesRendered,guestFrameSequence})};')(
 document,ImageData,()=>stage,()=>{},()=>{});
ui.showGuestMode(true);
const frame={sequence:1,width:2,height:1,stride:12,format:'rgba8',pixels:Uint8Array.of(255,0,0,255,0,255,0,255,99,99,99,99)};
ui.drawGuestFrame(frame);const changes=canvases[0].dimensionWrites;
ui.drawGuestFrame({...frame,sequence:2,pixels:Uint8Array.of(0,0,255,255,255,255,255,255,33,33,33,33)});
assert.equal(allocations,1,'fixed-size frames reuse one ImageData');assert.equal(canvases[0].dimensionWrites,changes,'fixed canvas dimensions are not reset');
assert.equal(contextReads,1);assert.equal(canvasWrites[0].image,canvasWrites[1].image);
assert.deepEqual(canvasWrites[0].pixels,[255,0,0,255,0,255,0,255]);assert.deepEqual(canvasWrites[1].pixels,[0,0,255,255,255,255,255,255]);
assert.deepEqual(ui.observe(),{guestFramesRendered:2,guestFrameSequence:2});
ui.showGuestMode(false);ui.showGuestMode(true);ui.drawGuestFrame(frame);
assert.equal(allocations,2,'a reopened canvas owns fresh display storage');assert.equal(canvases.length,2);assert.equal(contextReads,2);
""")

    def test_real_guest_frame_pacing_preserves_exact_execution_and_default_unpaced_path(self):
        self.run_js(r"""
for(const compiled of [false,true]){
 const {source,...execution}=await threeFrameFixture(compiled),before=plain(source),times=[],sequences=[],
  options={...execution,continuous:true,instructions:100,yieldEvery:1,budgetMs:5000},
  unpaced=await C.runProcessorAsync(source,options),
  paced=await C.runProcessorAsync(source,{...options,presentationHz:20,onFrame:frame=>{
   times.push(performance.now());sequences.push(frame.sequence);assert.deepEqual(Array.from(frame.pixels),[255,0,0,255,0,255,0,255]);
  }});
 assert.deepEqual(sequences,[1,2,3]);assert.equal(paced.stopReason,'HALTED');assert.equal(paced.processor.devices[68],3);
 for(let i=1;i<times.length;i++)assert.ok(times[i]-times[i-1]>=47,'completed real frames must respect the20Hz ceiling, backend '+compiled);
 assert.deepEqual(paced.model,unpaced.model,'pacing must not change actual instructions, geometry, guest clock or frame counter');
 assert.equal(paced.retiredInstructions,unpaced.retiredInstructions);assert.equal(plain(source),before,'pacing mutated caller state');
}
""")

    def test_pause_and_cancel_remain_responsive_during_real_guest_frame_pacing_wait(self):
        self.run_js(r"""
for(const compiled of [false,true])for(const cancel of [false,true]){
 const {source,...execution}=await threeFrameFixture(compiled),before=plain(source),sequences=[];
 let requested=false,requestedAt=null,timer=null,lastFrameAt=null;
 const options={...execution,continuous:true,instructions:100,yieldEvery:1,budgetMs:5000,presentationHz:1,
  shouldPause:()=>!cancel&&requested,shouldCancel:()=>cancel&&requested,
  onFrame:frame=>{sequences.push(frame.sequence);lastFrameAt=performance.now();
   if(frame.sequence===1)timer=setTimeout(()=>{requestedAt=performance.now();requested=true;},20);
  }};
 try{
  if(cancel)await assert.rejects(C.runProcessorAsync(source,options),/GEOMETRIC_CANCELLED/);
  else{
   const result=await C.runProcessorAsync(source,options);assert.equal(result.stopReason,'PAUSED');
   assert.ok(result.processor.devices[68]>=1&&result.processor.devices[68]<=2,'at most the already-executed in-flight frame can commit');
  }
  assert.ok(requested&&requestedAt!==null,'the timer must run while the machine cooperatively waits');
  assert.ok(performance.now()-requestedAt<750,'pause/cancel must not wait for the full one-second frame interval');
  assert.ok(sequences.length>=1&&sequences.length<=2);assert.equal(sequences[0],1);
  if(cancel)assert.deepEqual(sequences,[1],'cancelled in-flight pixels must not publish');
  else if(sequences.length===2)assert.ok(lastFrameAt-requestedAt<100,'an executed in-flight frame may publish promptly on pause');
  assert.equal(plain(source),before,'pause/cancel mutated the caller model');
 }finally{if(timer!==null)clearTimeout(timer);}
}
""")

    def test_guest_governor_uses_completed_work_and_adapts_with_bounded_quanta(self):
        self.run_js(r"""
const {createGuestGovernor}=await import('./qml/components/engine/RelationCloudGuestKernel.js');
const g=createGuestGovernor(),initial=g.limits();
const fast=createGuestGovernor();fast.observe({instructions:256,pixels:0,kernelMs:.001});
assert.equal(fast.limits().instructions,512,'completed sub-resolution blocks must leave the startup quantum with bounded growth');
for(let i=0;i<100;i++)g.observe({instructions:4,pixels:0,kernelMs:.01});
assert.deepEqual(g.limits(),initial,'short I/O must not be mistaken for completion of a huge requested block');
for(let i=0;i<24;i++)g.observe({instructions:256,pixels:0,kernelMs:50});
assert.equal(g.limits().instructions,128,'expensive work should reduce CPU block size');
for(let i=0;i<64;i++){g.observe({instructions:32768,pixels:0,kernelMs:2});
 const q=g.limits();assert.ok(q.instructions>=128&&q.instructions<=131072&&q.pixels>=256&&q.pixels<=65536);}
assert.ok(g.limits().instructions>16384,'fast workloads should use more than the old fixed cap');
for(let i=0;i<40;i++){g.observe({instructions:128,pixels:4096,kernelMs:8});
 const q=g.limits();assert.ok(q.instructions>=128&&q.instructions<=131072&&q.pixels>=256&&q.pixels<=65536);}
const before=g.status();for(const bad of [{instructions:-1,kernelMs:1},{instructions:1.5,kernelMs:1},
 {instructions:1,pixels:NaN,kernelMs:1},{instructions:1,kernelMs:Infinity}])assert.throws(()=>g.observe(bad),/SAMPLE_INVALID/);
assert.deepEqual(g.status(),before);assert.ok(before.samples>0);assert.equal(before.targetMs,8);
""")

    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            try:result=subprocess.run([NODE,'--input-type=module'],input=HARNESS+source,cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=50)
            except subprocess.TimeoutExpired:self.fail('Owned guest workbench did not finish within50s')
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_same_start_pauses_and_resumes_guest_with_one_checkpoint_and_unchanged_learned_material(self):
        self.run_js(r"""
const assets=await fixture(),frames=[];let h;
h=await ready({guestAssets:assets,guestFrame:value=>{if(value){frames.push({...value,pixels:value.pixels.slice()});h.wb.api.pause();}}});
await h.wb.api.addMaterial('Vi prövar samma maskin med ett litet program.');
const before=parameters(h.wb.api.model()),replay=plain(h.wb.api.session()),installed=await h.wb.api.loadDoom();
assert.equal(installed.status,'PASS');assert.equal(installed.guest.installed,true);assert.equal(h.files.size,1);
assert.deepEqual(parameters(h.wb.api.model()),before);assert.equal(plain(h.wb.api.session()),replay);
const fileBefore=h.files.get('geometric-checkpoint');h.wb.api.inputGuest({key:173,pressed:true});
const paused=await h.wb.api.start({budgetSeconds:0});assert.equal(paused.service.kind,'guest');assert.equal(paused.service.stopReason,'PAUSED');
assert.equal(paused.running,false);assert.equal(paused.programRunning,false);assert.equal(paused.service.running,false);assert.equal(paused.service.frames,1);
assert.equal(paused.service.frameHz,0);assert.equal(paused.service.gameTicHz,null,'ordinary guest fixtures need no game-tic telemetry');
assert.ok(paused.service.retiredInstructions>10);assert.equal(paused.steps,0);assert.equal(paused.service.checkpoints,1);assert.equal(paused.guest.pendingInputs,0);
assert.ok(frames.length>=1);assert.deepEqual(Array.from(frames[0].pixels),[255,0,0,255,0,255,0,255]);
const read=C.readGuestMemory(h.wb.api.model(),5120,4);assert.equal(new DataView(read.buffer).getUint32(0,true),0x800100ad);
assert.deepEqual(parameters(h.wb.api.model()),before);assert.equal(plain(h.wb.api.session()),replay);assert.notEqual(h.files.get('geometric-checkpoint'),fileBefore);
const saved=h.wb.api.model(),savedBytes=plain(saved),reopened=await ready({files:h.files,guestAssets:assets});
assert.equal(writes(reopened).length,0);assert.equal(plain(reopened.wb.api.model()),savedBytes);assert.equal(plain(reopened.wb.api.session()),replay);
const finished=await reopened.wb.api.start({budgetSeconds:0});assert.equal(finished.service.stopReason,'HALTED');
assert.ok(C.inspectProcessor(reopened.wb.api.model()).retired>C.inspectProcessor(saved).retired);
assert.equal(C.inspectProcessor(reopened.wb.api.model()).devices[77],12);assert.deepEqual(parameters(reopened.wb.api.model()),before);
assert.equal(reopened.calls.filter(c=>c.action==='guest-doom-load').length,1);assert.equal(plain(saved),savedBytes);
assert.equal((await reopened.wb.api.loadDoom()).status,'UNCHANGED');
""")

    def test_bad_or_missing_assets_preserve_current_model_replay_and_checkpoint(self):
        self.run_js(r"""
const assets=await fixture(),bad={...assets,image:Buffer.from(new Uint8Array(assets.manifest.imageBytes)).toString('base64')},h=await ready({guestAssets:bad});
await h.wb.api.addMaterial('En felaktig tillgång får inte ersätta vår kunskap.');
const before=plain(h.wb.api.model()),replay=plain(h.wb.api.session()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
await assert.rejects(h.wb.api.loadDoom(),/GEOMETRIC_GUEST_ASSET_MISMATCH/);
assert.equal(plain(h.wb.api.model()),before);assert.equal(plain(h.wb.api.session()),replay);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
const missing=await ready();await assert.rejects(missing.wb.api.loadDoom(),/GUEST_DOOM_ASSET_MISSING/);assert.equal(missing.wb.status().guest.installed,false);
const good=await ready({guestAssets:assets});await good.wb.api.loadDoom();const previous=good.files.get('geometric-checkpoint'),resumed=await ready({files:good.files});
const modelBefore=plain(resumed.wb.api.model());await assert.rejects(resumed.wb.api.start(),/GUEST_DOOM_ASSET_MISSING/);
assert.equal(writes(resumed).length,0);assert.equal(resumed.files.get('geometric-checkpoint'),previous);assert.equal(plain(resumed.wb.api.model()),modelBefore);
assert.equal(resumed.wb.status().running,false);assert.equal(resumed.wb.status().service.running,false);
""")

    def test_zero_budget_continues_until_pause_and_save_contains_only_executed_guest_instructions(self):
        self.run_js(r"""
const assets=await fixture({loop:true});let h,phases=0;
h=await ready({guestAssets:assets,geometryPhase:event=>{if(event?.processor){phases++;assert.equal(event.verified,true);
 assert.ok(event.pagedSample.positions.length<=256*3);if(event.retiredInstructions>=64)h.wb.api.pause();}}});
await h.wb.api.loadDoom();const before=h.wb.api.model(),result=await h.wb.api.start({budgetSeconds:0});
assert.equal(result.service.continuous,true);assert.equal(result.service.stopReason,'PAUSED');assert.ok(phases>=1);
assert.ok(result.service.retiredInstructions>=64);assert.equal(C.inspectProcessor(h.wb.api.model()).retired,result.service.retiredInstructions);
assert.equal(C.inspectProcessor(before).retired,0);assert.deepEqual(parameters(h.wb.api.model()),parameters(before));assert.equal(writes(h).length,2);
""")

    def test_optional_kernel_must_be_owned_wasm_bytes_with_the_declared_digest_before_installation(self):
        self.run_js(r"""
const assets=await fixture(),kernel=Uint8Array.of(0,97,115,109,1,0,0,0),manifest={...assets.manifest,kernelBytes:kernel.length,kernelSha256:await hash(kernel)},
 valid={...assets,manifest,kernel:Buffer.from(kernel).toString('base64')},h=await ready({guestAssets:valid});
await h.wb.api.loadDoom();assert.equal(h.wb.status().guest.kernelBytes,8);
const corrupt=await ready({guestAssets:{...valid,kernel:Buffer.from(Uint8Array.of(0,97,115,109,2,0,0,0)).toString('base64')}}),before=plain(corrupt.wb.api.model());
await assert.rejects(corrupt.wb.api.loadDoom(),/GEOMETRIC_GUEST_ASSET_MISMATCH/);assert.equal(plain(corrupt.wb.api.model()),before);assert.equal(writes(corrupt).length,0);
const missing=await ready({guestAssets:{...assets,manifest}});await assert.rejects(missing.wb.api.loadDoom(),/GEOMETRIC_GUEST_ASSET_INVALID/);
""")

    def test_cancel_rejects_working_guest_state_and_repeated_live_load_cannot_reset_the_program(self):
        self.run_js(r"""
const assets=await fixture({loop:true});let h,attemptedBusy=false;
h=await ready({guestAssets:assets,geometryPhase:event=>{if(event?.processor){
 if(!attemptedBusy){attemptedBusy=true;globalThis.busyLoad=h.wb.api.loadDoom();}
 h.wb.cancel('TEST_CANCEL');}}});
await h.wb.api.loadDoom();const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start();assert.equal(result.status,'CANCELLED');assert.equal((await globalThis.busyLoad).status,'UNCHANGED');
assert.equal(plain(h.wb.api.model()),before);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
assert.equal(h.wb.status().running,false);assert.equal(h.wb.status().programRunning,false);
""")

    def test_cancel_after_a_real_frame_clears_the_preview_without_adopting_its_device_or_checkpoint(self):
        self.run_js(r"""
for(const compiled of [false,true]){
 const assets=await fixture();
 if(compiled){const kernel=new Uint8Array(await readFile(new URL('./qml/components/engine/guest/geometry_cpu.wasm',import.meta.url)));
  assets.kernel=Buffer.from(kernel).toString('base64');assets.manifest={...assets.manifest,kernelFile:'geometry_cpu.wasm',kernelBytes:kernel.length,kernelSha256:await hash(kernel)};}
 let h;const callbacks=[];
 h=await ready({guestAssets:assets,guestFrame:frame=>{callbacks.push(frame?frame.sequence:null);if(frame)h.wb.cancel('FRAME_CANCEL');}});
 await h.wb.api.loadDoom();callbacks.length=0;
 const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length,result=await h.wb.api.start();
 assert.equal(result.status,'CANCELLED');assert.ok(callbacks.some(sequence=>sequence===1),'No real frame preceded cancellation');
 assert.equal(callbacks.at(-1),null,'Cancelled working pixels must be cleared');assert.equal(h.wb.status().guest.frame,null);
 assert.equal(C.inspectProcessor(h.wb.api.model()).devices[68],0,'Working frame counter leaked into retained coordinates');
 assert.equal(plain(h.wb.api.model()),before);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
 assert.equal(h.wb.status().running,false);assert.equal(h.wb.status().programRunning,false);
}
""")


    def test_close_while_running_drains_and_keeps_the_same_learned_checkpoint(self):
        self.run_js(r"""
let h,closing=null;
h=await ready({guestAssets:await fixture({loop:true}),geometryPhase:event=>{
 if(event?.processor&&!closing){
  assert.equal(h.elements.get('geom-doom-unload').disabled,false,'Close must remain available while the guest runs');
  closing=h.wb.api.unloadDoom();
 }
}});
await h.wb.api.addMaterial('Vi behåller kunskapen när spelet stängs under körning.');
const learned=parameters(h.wb.api.model()),replay=plain(h.wb.api.session());await h.wb.api.loadDoom();
const beforeClose=writes(h).length;
const running=await h.wb.api.start({maxPasses:1,steps:1,minDelta:1});assert.equal(running.service.stopReason,'PASS_LIMIT');
assert.ok(closing);assert.equal((await closing).status,'QUEUED');const closed=h.wb.status();
assert.equal(closed.guest.installed,false);assert.equal(closed.running,false);assert.equal(closed.omni.saveUncertain,false);
assert.equal(writes(h).length,beforeClose+1,'Close saves the learner directly instead of first serializing discarded game RAM');
assert.deepEqual(parameters(h.wb.api.model()),learned);assert.equal(plain(h.wb.api.session()),replay);
const reopened=await ready({files:h.files});assert.equal(reopened.wb.status().guest.installed,false);
assert.deepEqual(parameters(reopened.wb.api.model()),learned);
""")

    def test_close_after_an_uncertain_guest_save_rereads_before_detaching_ram(self):
        self.run_js(r"""
let h;h=await ready({guestAssets:await fixture(),guestFrame:frame=>{if(frame)h.wb.api.pause();}});
await h.wb.api.loadDoom();const learned=parameters(h.wb.api.model());h.options.writeError=true;
await assert.rejects(h.wb.api.start(),/TEST_POST_REPLACE_ERROR/);
assert.equal(h.wb.status().omni.saveUncertain,true);
assert.equal(h.elements.get('geom-doom-unload').disabled,false,'An uncertain write must not trap the user in Doom');
h.options.writeError=false;const before=h.calls.length,closed=await h.wb.api.unloadDoom();
assert.equal(closed.guest.installed,false);assert.equal(closed.omni.saveUncertain,false);
const actions=h.calls.slice(before).map(c=>c.action);
assert.ok(actions.indexOf('model-load')>=0&&actions.indexOf('model-load')<actions.indexOf('model-geometric-checkpoint'));
assert.deepEqual(parameters(h.wb.api.model()),learned);
""")

    def test_close_requested_during_checkpoint_ack_waits_and_preserves_learning(self):
        self.run_js(r"""
let h,stored=false,release;const gate=new Promise(resolve=>{release=resolve;});
h=await ready({guestAssets:await fixture(),guestFrame:frame=>{if(frame)h.wb.api.pause();}});
await h.wb.api.addMaterial('Stängning får inte tävla med en pågående sparning.');
await h.wb.api.loadDoom();const learned=parameters(h.wb.api.model()),replay=plain(h.wb.api.session()),before=writes(h).length;
h.options.onStored=()=>{stored=true;};h.options.writeGate=gate;
const running=h.wb.api.start();
for(let i=0;i<1000&&!stored;i++)await new Promise(resolve=>setTimeout(resolve,1));
assert.ok(stored);assert.equal(h.wb.status().service.activity,'SAVING');
assert.equal(h.elements.get('geom-doom-unload').disabled,false);
let finished=false;const close=h.wb.api.unloadDoom().then(result=>{finished=true;return result;});
await new Promise(resolve=>setTimeout(resolve,5));assert.equal(finished,true);assert.equal((await close).status,'QUEUED');assert.equal(writes(h).length,before+1);
release();await running;const result=h.wb.status();
assert.equal(result.guest.installed,false);assert.equal(result.omni.saveUncertain,false);
assert.equal(writes(h).length,before+2);assert.deepEqual(parameters(h.wb.api.model()),learned);
assert.equal(plain(h.wb.api.session()),replay);
""")

    def test_explicit_close_releases_guest_ram_and_continues_the_same_learned_model(self):
        self.run_js(r"""
const h=await ready({guestAssets:await fixture({loop:true})});
await h.wb.api.addMaterial('Samma kunskap ska finnas kvar när spelet stängs.');
const before=parameters(h.wb.api.model()),replay=plain(h.wb.api.session());
await h.wb.api.loadDoom();assert.equal(h.wb.status().guest.installed,true);
const closed=await h.wb.api.unloadDoom();assert.equal(closed.guest.installed,false);assert.equal(closed.processor,null);assert.equal(closed.pagedMemory,null);
assert.deepEqual(parameters(h.wb.api.model()),before);assert.equal(plain(h.wb.api.session()),replay);assert.equal(h.files.size,1);
const resumed=await ready({files:h.files});assert.equal(resumed.wb.status().guest.installed,false);assert.deepEqual(parameters(resumed.wb.api.model()),before);
const trained=await resumed.wb.api.start({maxPasses:1,steps:1,minDelta:1});assert.equal(trained.status,'PASS');assert.equal(trained.service.passes,1);
assert.equal(plain(resumed.wb.api.session()),replay);
""")

    def test_live_load_is_immediate_coalesced_and_close_resumes_the_original_machine(self):
        self.run_js(r"""
const workers=computeWorkers({mode:'stall'}),h=await ready({guestAssets:await fixture({loop:true}),computeWorkerFactory:workers.factory});
const before=parameters(h.wb.api.model()),run=h.wb.api.start();let ended=false;run.finally(()=>ended=true);
try{
 await until(()=>workers.packets.length===1);assert.equal(h.elements.get('geom-doom-load').disabled,false);
 assert.equal((await h.wb.api.loadDoom()).status,'QUEUED');assert.equal((await h.wb.api.loadDoom()).status,'QUEUED');
 assert.equal(ended,false);await until(()=>h.wb.status().service?.kind==='guest'&&h.wb.status().service?.running);
 assert.equal(h.calls.filter(c=>c.action==='guest-doom-load').length,1);assert.equal(h.wb.status().machine.live,true);
 assert.equal((await h.wb.api.unloadDoom()).status,'QUEUED');
 await until(()=>!h.wb.status().guest.installed&&workers.packets.length===2);
 assert.equal(ended,false,'load/close must not end the original machine lifetime');
 assert.deepEqual(parameters(h.wb.api.model()),before);assert.equal(h.files.size,1);
 h.wb.api.pause();await run;assert.equal(h.wb.status().machine.live,false);
}finally{h.wb.cancel('TEST_END');await run.catch(()=>{});}
""")

    def test_guest_material_is_saved_with_latest_cpu_state_and_program_continues_without_pause(self):
        self.run_js(r"""
const assets=await fixture({loop:true}),image=new Uint8Array(1024),view=new DataView(image.buffer),
 code=[...li(10,4096+256),I(17,0,9),ECALL,J(-16)];
code.forEach((word,i)=>view.setUint32(i*4,word,true));
[8192,1,4096+512,4096+768,0,0].forEach((word,i)=>view.setUint32(256+i*4,word,true));
image[512]=9;image[768+9]=201;
const kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm'));
assets.image=Buffer.from(image).toString('base64');assets.kernel=Buffer.from(kernel).toString('base64');
assets.manifest={...assets.manifest,imageBytes:image.length,sha256:await hash(image),kernelBytes:kernel.length,kernelSha256:await hash(kernel)};
let h,queued=false,afterMaterial=false,savedRetired=null;const material='Vi lär samma maskin medan programmet kör.';
h=await ready({guestAssets:assets,geometryPhase:event=>{
 if(!event?.processor||event.retiredInstructions<64)return;
 if(!queued){queued=true;globalThis.materialAck=h.wb.api.addMaterial(material);}
 else if(h.wb.api.session().revision>0){afterMaterial=true;h.wb.api.pause();}
}});
await h.wb.api.loadDoom();const learned=parameters(h.wb.api.model()),before=writes(h).length;
h.options.onStored=file=>{if(file.learningState?.revision>0&&savedRetired===null){
 savedRetired=C.inspectProcessor(file.model).retired;assert.ok(h.wb.status().machine.live);assert.ok(h.wb.status().guest.installed);
}};
const result=await h.wb.api.start();assert.equal((await globalThis.materialAck).status,'QUEUED');assert.ok(afterMaterial);
assert.ok(savedRetired>=64);assert.ok(C.inspectProcessor(h.wb.api.model()).retired>savedRetired,'program must resume after material checkpoint');
assert.ok(h.wb.api.session().materials.some(entry=>entry.value===material.toLowerCase()));assert.equal(result.omni.pending,0);
assert.equal(writes(h).length,before+2,'one combined material/CPU checkpoint then the explicit final pause');
assert.deepEqual(parameters(h.wb.api.model()),learned);assert.equal(result.guest.installed,true);
const processor=C.inspectProcessor(h.wb.api.model()),calls=processor.devices[85]+processor.devices[86]*65536+processor.devices[87]*4294967296;
assert.ok(calls>0);assert.equal(result.service.rasterCalls,calls,'raster deltas must accumulate exactly once across the material boundary');
assert.equal(result.service.rasterPixels,calls);assert.equal(C.readGuestMemory(h.wb.api.model(),8192,1)[0],201);
const saved=h.files.get('geometric-checkpoint');assert.deepEqual(saved.model,h.wb.api.model());assert.deepEqual(saved.learningState,h.wb.api.session());
""")

    def test_superseded_asset_read_and_initial_load_pause_cannot_late_install_or_resume(self):
        self.run_js(r"""
for(const initial of [false,true]){
 const gate=deferred(),workers=computeWorkers({mode:'stall'});let reading=false;
 const h=await ready({guestAssets:await fixture({loop:true}),assetGate:gate.promise,onGuestRead:()=>reading=true,computeWorkerFactory:workers.factory});
 const run=h.wb.api.start(initial?{guestMode:true}:{});let ended=false;run.then(()=>ended=true,()=>ended=true);
 try{
  if(!initial){await until(()=>workers.packets.length===1);await h.wb.api.loadDoom();}
  await until(()=>reading);const writesBefore=writes(h).length;
  if(initial){h.wb.api.pause();await run;assert.equal(ended,true);}
  else{assert.equal((await h.wb.api.unloadDoom()).status,'QUEUED');await until(()=>workers.packets.length===2);assert.equal(ended,false);}
  assert.equal(h.wb.status().guest.installed,false);assert.equal(writes(h).length,writesBefore);
  gate.resolve();await turn();await turn();assert.equal(h.wb.status().guest.installed,false);assert.equal(writes(h).length,writesBefore);
  h.wb.api.pause();await run;assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
 }finally{gate.resolve();h.wb.cancel('TEST_END');await run.catch(()=>{});}
}
""")

    def test_pause_during_install_write_waits_for_one_ack_and_never_starts_guest(self):
        self.run_js(r"""
const gate=deferred(),workers=computeWorkers({mode:'stall'});let stored=false;
const h=await ready({guestAssets:await fixture({loop:true}),computeWorkerFactory:workers.factory}),run=h.wb.api.start();let ended=false;run.then(()=>ended=true,()=>ended=true);
try{
 await until(()=>workers.packets.length===1);h.options.writeGate=gate.promise;h.options.onStored=file=>{if(file.model.schema===C.GUEST_MODEL_SCHEMA)stored=true;};
 const before=writes(h).length;await h.wb.api.loadDoom();await until(()=>stored);
 h.wb.api.pause();await turn();assert.equal(ended,false);assert.equal(writes(h).length,before+1);
 gate.resolve();await run;assert.equal(h.wb.status().guest.installed,true);assert.equal(C.inspectProcessor(h.wb.api.model()).retired,0);
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(workers.packets.length,1);
}finally{gate.resolve();h.wb.cancel('TEST_END');await run.catch(()=>{});}
""")

    def test_guest_pack_yield_rechecks_pause_supersession_and_deadline_before_any_write(self):
        self.run_js(r"""
const digest=crypto.subtle.digest.bind(crypto.subtle),decoder=new TextDecoder();
for(const mode of ['pause','close','deadline']){
 const gate=deferred(),workers=computeWorkers({mode:'stall'});let packing=false,wall=0;
 const h=await ready({guestAssets:await fixture({loop:true}),computeWorkerFactory:workers.factory,...(mode==='deadline'?{now:()=>wall}:{})});
 crypto.subtle.digest=async(algorithm,data)=>{
  const bytes=new Uint8Array(data.buffer??data,data.byteOffset??0,data.byteLength);
  if(decoder.decode(bytes.subarray(0,8))==='GGMDL001'){
   const length=new DataView(bytes.buffer,bytes.byteOffset).getUint32(12,true),meta=JSON.parse(decoder.decode(bytes.subarray(32,32+length)));
   if(meta.model.schema===C.GUEST_MODEL_SCHEMA&&!packing){packing=true;await gate.promise;}
  }
  return digest(algorithm,data);
 };
 const run=h.wb.api.start({guestMode:true,...(mode==='deadline'?{budgetSeconds:1}:{})});
 try{
  await until(()=>packing);assert.equal(writes(h).length,0);
  if(mode==='pause')h.wb.api.pause();else if(mode==='close')assert.equal((await h.wb.api.unloadDoom()).status,'QUEUED');else wall=1500;
  gate.resolve();
  if(mode==='close'){await until(()=>workers.packets.length===1);h.wb.api.pause();}
  await run;assert.equal(h.wb.status().guest.installed,false);assert.equal(h.wb.status().omni.saveUncertain,false);
  assert.ok([...h.files.values()].every(file=>file.model.schema!==C.GUEST_MODEL_SCHEMA),'obsolete packed guest must never be written');
  if(mode!=='close')assert.equal(writes(h).length,0);
 }finally{gate.resolve();crypto.subtle.digest=digest;h.wb.cancel('TEST_END');await run.catch(()=>{});}
}
""")

    def test_failed_live_install_resumes_previous_work_but_uncertain_write_stops_without_retry(self):
        self.run_js(r"""
for(const mode of ['missing','uncertain','full','unknown-full','wrong-status']){
 const rejects={full:{status:'FULL',error:'MODEL_STORE_FULL'},'unknown-full':{status:'FULL',error:'TEST_UNKNOWN_REJECTION'},
  'wrong-status':{status:'ERROR',error:'MODEL_STORE_FULL'}},uncertain=['uncertain','unknown-full','wrong-status'].includes(mode),
  workers=computeWorkers({mode:'stall'}),h=await ready({...(mode!=='missing'?{guestAssets:await fixture({loop:true})}:{}),
   ...(rejects[mode]?{guestReject:rejects[mode]}:{}),computeWorkerFactory:workers.factory}),run=h.wb.api.start();
 const finished=run.then(value=>({value}),error=>({error}));
 try{
  await until(()=>workers.packets.length===1);const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint');
  if(mode==='uncertain')h.options.writeError=true;
  assert.equal((await h.wb.api.loadDoom()).status,'QUEUED');
  if(uncertain){const result=await finished;assert.match(result.error?.message??'',mode==='uncertain'?/TEST_POST_REPLACE_ERROR/:mode==='wrong-status'?/MODEL_STORE_FULL/:/TEST_UNKNOWN_REJECTION/);
   assert.equal(h.wb.status().omni.saveUncertain,true);}
  else{await until(()=>workers.packets.length===2);assert.match(h.wb.status().machine.commandError,mode==='full'?/MODEL_STORE_FULL/:/GUEST_DOOM_ASSET_MISSING/);
   assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(h.wb.status().machine.live,true);
   if(mode==='full'){assert.match(h.notices.at(-1),/Samma modell fortsätter arbeta/);assert.equal(h.elements.get('geom-doom-load').disabled,false);}}
  assert.equal(h.calls.filter(c=>c.action==='guest-doom-load').length,1);assert.equal(plain(h.wb.api.model()),before);
  h.wb.api.pause();await finished;
 }finally{h.wb.cancel('TEST_END');await finished;}
}
""")

    def test_machine_pass_history_and_finite_deadline_survive_internal_mode_changes(self):
        self.run_js(r"""
let h,opened=false,closed=false;
globalThis.liveTrainingRuns=0;
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.liveTrainingRuns++;
 if(globalThis.liveTrainingRuns===2)await globalThis.openLiveGuest();return result;`);
h=await ready({guestAssets:await fixture({loop:true}),factory,geometryPhase:event=>{if(event?.processor&&!closed){closed=true;h.wb.api.unloadDoom();}}});
globalThis.openLiveGuest=async()=>{opened=true;assert.equal((await h.wb.api.loadDoom()).status,'QUEUED');};
const result=await h.wb.api.start({maxPasses:4,steps:1,minDelta:1});
assert.ok(opened&&closed);assert.equal(result.service.passes,4);assert.equal(globalThis.liveTrainingRuns,4);
assert.equal(result.machine.live,false);assert.equal(result.guest.installed,false);
const gate=deferred();let wall=0,reading=false;
const bounded=await ready({guestAssets:await fixture({loop:true}),now:()=>wall,assetGate:gate.promise,onGuestRead:()=>reading=true});
const run=bounded.wb.api.start({guestMode:true,budgetSeconds:1});await until(()=>reading);
wall=1500;gate.resolve();await run;assert.equal(bounded.wb.status().guest.installed,false);assert.equal(writes(bounded).length,0);
""")

    def test_live_query_owns_input_and_resumes_the_same_learner(self):
        self.run_js(r"""
const workers=computeWorkers({mode:'stall'}),h=await ready({computeWorkerFactory:workers.factory}),source=h.wb.api.model(),
 input=['h','e','j',' '],expected=await C.predictAsync(source,O.encodeInput(input,source)),run=h.wb.api.start();
try{
 await until(()=>workers.packets.length===1);assert.equal(h.elements.get('geom-predict').disabled,false);
 Object.defineProperty(input,'unrelated',{enumerable:true,get(){throw Error('Unrelated caller data must not be copied');}});
 assert.equal((await h.wb.api.predict(input)).status,'QUEUED');input.fill('x');
 assert.equal((await h.wb.api.predict('nej ')).status,'FULL');await until(()=>workers.packets.length===2);
 assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().machine.queryPending,false);
 assert.equal(h.wb.status().lastReceipt.answer,expected.answer);assert.deepEqual(parameters(h.wb.api.model()),parameters(source));
 assert.ok(h.elements.get('geom-answer').textContent.includes(String(expected.answer)));
 h.wb.api.pause();await run;
}finally{h.wb.cancel('TEST_END');await run.catch(()=>{});}
""")

    def test_live_query_preserves_exact_guest_cpu_and_ram_then_resumes_program(self):
        self.run_js(r"""
let h,requested=false,resumed=false;const stored=[];
h=await ready({guestAssets:await fixture({loop:true}),geometryPhase:event=>{
 if(!event?.processor||event.retiredInstructions<64)return;
 if(!requested){requested=true;globalThis.queryAck=h.wb.api.predict('hej ');}
 else if(h.wb.status().lastReceipt?.operation==='GEOMETRISK AVLÄSNING'){resumed=true;h.wb.api.pause();}
}});
await h.wb.api.loadDoom();const learned=parameters(h.wb.api.model());h.options.onStored=file=>stored.push(file);
const result=await h.wb.api.start();assert.equal((await globalThis.queryAck).status,'QUEUED');assert.ok(resumed);
assert.equal(stored.length,3,'guest boundary, query, final pause');
assert.deepEqual(C.inspectProcessor(stored[1].model),C.inspectProcessor(stored[0].model));
assert.deepEqual(stored[1].model.memory,stored[0].model.memory,'query cannot rewrite guest RAM');
assert.ok(C.inspectProcessor(stored[2].model).retired>C.inspectProcessor(stored[1].model).retired);
assert.deepEqual(parameters(h.wb.api.model()),learned);assert.equal(result.guest.installed,true);
assert.ok(h.elements.get('geom-answer').textContent.includes('%'));
""")

    def test_global_pause_revokes_a_queued_query_before_execution_or_after_pack_yield(self):
        self.run_js(r"""
const digest=crypto.subtle.digest.bind(crypto.subtle),decoder=new TextDecoder();
for(const atPack of [false,true]){
 const gate=deferred(),workers=computeWorkers({mode:'stall'}),h=await ready({computeWorkerFactory:workers.factory});let reached=false;
 const run=h.wb.api.start();
 try{
  await until(()=>workers.packets.length===1);const before=writes(h).length;
  if(atPack)crypto.subtle.digest=async(algorithm,data)=>{
   const bytes=new Uint8Array(data.buffer??data,data.byteOffset??0,data.byteLength);
   if(h.wb.status().machine.transition==='query'&&decoder.decode(bytes.subarray(0,8))==='GGMDL001'){reached=true;await gate.promise;}
   return digest(algorithm,data);
  };
  assert.equal((await h.wb.api.predict('hej ')).status,'QUEUED');
  if(atPack)await until(()=>reached);
  h.wb.api.pause();gate.resolve();await run;
  assert.equal(writes(h).length,before);assert.equal(h.elements.get('geom-answer').textContent,'');
  assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
 }finally{gate.resolve();crypto.subtle.digest=digest;h.wb.cancel('TEST_END');await run.catch(()=>{});}
}
""")

    def test_material_queued_during_asset_or_query_await_is_durable_on_global_pause(self):
        self.run_js(r"""
const digest=crypto.subtle.digest.bind(crypto.subtle),decoder=new TextDecoder();
for(const query of [false,true]){
 const gate=deferred(),workers=computeWorkers({mode:'stall'});let held=false;
 const h=await ready({guestAssets:await fixture({loop:true}),computeWorkerFactory:workers.factory,
  ...(!query?{assetGate:gate.promise,onGuestRead:()=>held=true}:{})}),material='Kunskap vid paus ska vara kvar efter återläsning.';
 if(query)crypto.subtle.digest=async(algorithm,data)=>{
  const bytes=new Uint8Array(data.buffer??data,data.byteOffset??0,data.byteLength);
  if(h.wb.status().machine.transition==='query'&&decoder.decode(bytes.subarray(0,8))==='GGMDL001'){held=true;await gate.promise;}
  return digest(algorithm,data);
 };
 const run=h.wb.api.start(query?{}:{guestMode:true});
 try{
  if(query){await until(()=>workers.packets.length===1);await h.wb.api.predict('hej ');}
  await until(()=>held);assert.equal((await h.wb.api.addMaterial(material)).status,'QUEUED');
  h.wb.api.pause();gate.resolve();await run;
  assert.equal(h.wb.status().omni.pending,0);assert.equal(h.wb.api.session().revision,1);
  assert.equal(h.wb.status().guest.installed,false);assert.equal(h.elements.get('geom-answer').textContent,'');
  const reopened=await ready({files:h.files});assert.equal(reopened.wb.api.session().revision,1);
  assert.ok(reopened.wb.api.session().materials.some(entry=>entry.value===material.toLowerCase()));
 }finally{gate.resolve();crypto.subtle.digest=digest;h.wb.cancel('TEST_END');await run.catch(()=>{});}
}
// Hiding/cancelling is a revocation, not permission for a later flush.
const gate=deferred();let held=false;
const h=await ready({guestAssets:await fixture({loop:true}),assetGate:gate.promise,onGuestRead:()=>held=true}),run=h.wb.api.start({guestMode:true});
await until(()=>held);await h.wb.api.addMaterial('Dold körning får inte skriva efter avbrottet.');
const before=writes(h).length;h.wb.setVisible(false);gate.resolve();await run;
assert.equal(writes(h).length,before);assert.equal(h.wb.status().guest.installed,false);
""")

if __name__=='__main__':
    unittest.main()
