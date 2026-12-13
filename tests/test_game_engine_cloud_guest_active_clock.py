"""Opt-in active elapsed time in the existing coordinate device words.

Small owned architectural fixtures, with deterministic monotonic clocks. No
wall-clock frame-rate assertion and no production/checkpoint access.
"""
from __future__ import annotations

import unittest

from tests import test_game_engine_cloud_guest_kernel as fixtures


CLOCK_FIXTURE=r"""
const elapsed=devices=>devices[88]+devices[89]*65536+devices[90]*4294967296;
function clockState(source,milliseconds,enabled=1){
 const owned=C.cloneModel(source),neural=owned.hidden*(owned.vocab.length+10)+3*owned.vocab.length+17,
  observed=V.read(G.observeGeometry(owned.scene.geometry,owned.scene.time),{wordCount:neural+200}),words=observed.words;
 for(let i=0,factor=1;i<3;i++,factor*=65536)words[neural+72+88+i]=Math.floor(milliseconds/factor)%65536;
 words[neural+72+91]=enabled;
 owned.scene.geometry.localPositions=V.projectLocal(words,observed.layout,owned.scene.geometry.localPositions,{preserveUnchanged:true});
 return C.validateModel(owned);
}
function nativeWords(native,source){
 const scene=S.cloneScene(source.scene);scene.geometry.localPositions.set(native.floats(native.e.primary_ptr(),scene.geometry.localPositions.length));
 return V.read(G.observeGeometry(scene.geometry,scene.time),{wordCount:native.neural+200}).words;
}
const nativeDevices=(native,source)=>nativeWords(native,source).subarray(native.neural+72,native.neural+200);
"""

TRAINING_FIXTURE=CLOCK_FIXTURE+r"""
// Small declared protocol guest, not Doom. Its logged device reads expose
// exactly which host controls/time were admitted after each completed frame.
function trainingFixture({modes=[0,1,1,1],kinds=[0,1,0,1],tics=[0,0,7,14],version=4,badMarker=false}={}){
 const records=modes.map((mode,index)=>{
  const gameTic=tics[index],record={schema:'gg.guest-doom.observation.v'+version,sequence:index+1,gameTic,
   episode:1,phase:'level',map:1,health:100,ammo:40,kills:0,dead:false,levelComplete:false,x:0,y:0};
  if(version>=2)Object.assign(record,{angle:0,clearance:[32,64,128,64,32],enemy:null,target:null});
  if(version>=3)Object.assign(record,{world:[1,4,0,0,0,1,0,7,gameTic],reference:[2,0,128,1,2,1,0,0]});
  if(version>=4)record.execution=[mode,7,kinds[index]];return record;
 }),program=[I(17,0,11),ECALL],data=[];
 records.forEach((record,index)=>{
  const text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify(record)+'\n'),marker=version>=4&&kinds[index]===1;
  assert.ok(text.length<=768);data.push([2048+index*1024,text]);
  program.push(...li(10,2048+index*1024),...li(11,text.length),I(17,0,5),ECALL,
   ...li(10,11264),I(11,0,marker&&!badMarker?1:2),I(12,0,1),I(13,0,marker&&!badMarker?4:8),I(14,0,0),
   ...li(16,record.gameTic),I(17,0,2),ECALL,
   I(17,0,4),ECALL,...li(5,13000+index*4),ST(5,10),
   I(17,0,11),ECALL,...li(5,13100+index*4),ST(5,10));
 });
 program.push(HALT);data.push([11264,Uint8Array.from([1,2,3,255,4,5,6,255])]);
 return {source:C.attachGuest(model(),image(program,data),{ramBytes:16384,entry:0}),records};
}
const queuedKeys=result=>{const d=result.processor.devices;return Array.from({length:d[3]},(_,i)=>{
 const at=4+((d[2]+i)%32)*2;return d[at]+65536*d[at+1];});};
"""


@unittest.skipUnless(fixtures.NODE,'Installed Node required')
class GuestActiveClockTests(unittest.TestCase):
    run_js=fixtures.GuestKernelTests.run_js

    def test_training_mode_options_are_strict_and_legacy_guests_get_no_controls(self):
        self.run_js(TRAINING_FIXTURE+r"""
const {source}=trainingFixture();
for(const clockMode of [null,false,1,'fast',''])
 await assert.rejects(C.runProcessorAsync(source,{kernel,clockMode}),/GUEST_CLOCK_MODE_INVALID/);
for(const trainingPreviewMs of [-1,249,60001,NaN,Infinity,'0',true])
 await assert.rejects(C.runProcessorAsync(source,{kernel,clockMode:'training',trainingPreviewMs}),/GUEST_PREVIEW_INVALID/);
await assert.rejects(C.runProcessorAsync(source,{kernel,trainingPreviewMs:0}),/GUEST_PREVIEW_INVALID/);
for(const normalInputHandoff of [null,1,'yes'])
 await assert.rejects(C.runProcessorAsync(source,{kernel,normalInputHandoff}),/GUEST_INPUT_HANDOFF_INVALID/);
await assert.rejects(C.runProcessorAsync(source,{kernel,clockMode:'training',normalInputHandoff:false}),/GUEST_INPUT_HANDOFF_INVALID/);
for(const options of [{},{kernel,execution:'reference'},{kernel,onPhase:()=>{}}])
 await assert.rejects(C.runProcessorAsync(source,{...options,clockMode:'training'}),/TRAINING_COMPILED_REQUIRED/);
assert.throws(()=>C.stepProcessor(source,{kernel,clockMode:'training'}),/TRAINING_COMPILED_REQUIRED/);
for(const version of [1,2,3]){
 const {source}=trainingFixture({modes:[0],kinds:[0],tics:[7],version}),before=plain(source);let decisions=0,sent=false;
 const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,clockMode:'training',trainingPreviewMs:0,
  guestNow:()=>{throw Error('Training must not sample wall time, even before capability');},
  inputEvents:()=>sent?[]:(sent=true,[{key:173,pressed:true}]),onDecision:()=>decisions++});
 assert.equal(result.status,'PASS');assert.equal(result.stopReason,'FAST_TRAINING_UNSUPPORTED');assert.equal(decisions,0);
 assert.equal(result.receipt.modeRequests,0);assert.equal(result.receipt.virtualClockMs,0);assert.equal(elapsed(result.processor.devices),0);
 assert.deepEqual(queuedKeys(result),[0x800100ad]);assert.equal(plain(source),before);
}
""")

    def test_training_clock_is_credited_after_acknowledged_steps_and_markers_never_display(self):
        self.run_js(TRAINING_FIXTURE+r"""
const {source,records}=trainingFixture(),before=plain(source),learned=parameters(source),displayed=[],decisions=[];let samples=0;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,clockMode:'training',trainingPreviewMs:0,presentationHz:60,
 guestNow:()=>{samples++;throw Error('No wall sampler in training');},onFrame:frame=>displayed.push(frame.sequence),
 onDecision:async({observation,frame})=>{
  assert.deepEqual(observation,records[decisions.length]);decisions.push(frame.sequence);
  assert.equal(!!frame.simulationMarker,observation.execution[2]===1);assert.equal(frame.gameTic,observation.gameTic);
  observation.execution.fill(9);await new Promise(resolve=>setImmediate(resolve));return frame.sequence===4?{stop:true}:undefined;
 }});
assert.equal(samples,0);assert.equal(result.stopReason,'DECISION');assert.deepEqual(displayed,[1,3]);assert.deepEqual(decisions,[1,2,3,4]);
assert.equal(result.frame.simulationMarker,true);assert.equal(result.frame.width,1);assert.deepEqual(result.observation,records[3]);
const receipt=result.receipt;for(const [key,value]of Object.entries({logicalObservations:4,renderedFrames:2,geometryObservations:2,
 actualGameTics:14,firstGameTic:0,lastGameTic:14,gameTicSamples:4,virtualClockMs:400,modeRequests:1,previewRequests:0,pacingWaitMs:0}))
 assert.equal(receipt[key],value,key);
assert.equal(elapsed(result.processor.devices),400);assert.equal(u32(C.readGuestMemory(result.model,13000,4)),0x80011000);
for(const [index,value]of [0,200,400].entries())assert.equal(u32(C.readGuestMemory(result.model,13100+index*4,4)),value);
for(const key of ['admissionMs','startupMs','kernelMs','frameCopyMs','paletteMs','hooksMs','publishMs','yieldMs','decisionWaitMs','finalizeMs','totalMs'])
 assert.ok(Number.isFinite(receipt[key])&&receipt[key]>=0,key);
assert.deepEqual(parameters(result.model),learned);assert.equal(plain(source),before);
const loaded=(await unpackModel((await packModel(result.model)).bytes)).model;
assert.equal(elapsed(C.inspectProcessor(loaded).devices),400,'Only applied credits survive checkpointing, never the stopped successor');
""")

    def test_training_pending_credit_is_discarded_on_pause_budget_and_cancellation(self):
        self.run_js(TRAINING_FIXTURE+r"""
for(const interruption of ['pause','budget','cancel']){
 const {source}=trainingFixture({modes:[1,1],kinds:[1,1],tics:[0,7]}),before=plain(source);let interrupted=false,time=0;
 const run=()=>C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,clockMode:'training',trainingPreviewMs:0,
  budgetMs:10,now:()=>time,guestNow:()=>{throw Error('No wall sample');},
  shouldPause:()=>interruption==='pause'&&interrupted,shouldCancel:()=>interruption==='cancel'&&interrupted,
  onDecision:()=>({events:[{key:173,pressed:true}]}),onProgress:event=>{
   if(event.logicalObservations===1&&!event.finalizing){interrupted=true;if(interruption==='budget')time=10;}
  }});
 if(interruption==='cancel')await assert.rejects(run(),/GEOMETRIC_CANCELLED/);
 else {const result=await run();assert.equal(result.stopReason,interruption==='pause'?'PAUSED':'BUDGET');
  assert.equal(result.receipt.virtualClockMs,0);assert.equal(elapsed(result.processor.devices),0);
  assert.equal(result.receipt.logicalObservations,1);assert.equal(result.receipt.releasedDecisionKeys,1);
  assert.ok(queuedKeys(result).includes(0x800000ad),'The held agent key is released without advancing future game time');}
 assert.equal(plain(source),before);
}
""")

    def test_realtime_handoff_requests_normal_before_new_manual_input_and_excludes_ai_wait(self):
        self.run_js(TRAINING_FIXTURE+r"""
const initial=trainingFixture({modes:[1,0],kinds:[1,0],tics:[0,1]}),source=clockState(initial.source,900),before=plain(source);
let tick=1000000,seen=false,sent=false,frames=0;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>tick,
 onFrame:frame=>{assert.equal(frame.sequence,2);frames++;},inputEvents:()=>seen&&!sent?(sent=true,[{key:173,pressed:true}]):[],
 onDecision:({frame})=>{seen=true;tick+=50000;return frame.sequence===2?{stop:true}:undefined;}});
assert.equal(frames,1);assert.equal(result.receipt.modeRequests,1);assert.equal(result.receipt.virtualClockMs,0);
assert.equal(elapsed(result.processor.devices),900,'AI/offline time does not become normal-play catch-up');
assert.equal(u32(C.readGuestMemory(result.model,13000,4)),0x80011001,'Normal mode control precedes the new manual key');
assert.deepEqual(queuedKeys(result),[0x800100ad]);assert.equal(result.frame.simulationMarker,undefined);
assert.equal(plain(source),before);
""")

    def test_explicit_realtime_input_handoff_waits_for_normal_acknowledgement(self):
        self.run_js(TRAINING_FIXTURE+r"""
const {source}=trainingFixture({modes:[1,0,0],kinds:[1,0,0],tics:[0,1,2]}),before=plain(source);let acknowledged=false,inputCalls=0,sent=false;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,normalInputHandoff:true,guestNow:()=>0,
 onFrame:frame=>{assert.ok(frame.sequence>=2);acknowledged=true;},inputEvents:()=>{
  assert.ok(acknowledged,'Manual input must not even be polled before the actual mode0 frame');inputCalls++;
  return sent?[]:(sent=true,[{key:173,pressed:true}]);
 },onDecision:({frame})=>frame.sequence===3?{stop:true}:undefined});
assert.equal(result.stopReason,'DECISION');assert.ok(inputCalls>0);assert.equal(result.receipt.normalInputHandoffPending,false);
assert.equal(result.receipt.modeRequests,1);assert.equal(u32(C.readGuestMemory(result.model,13000,4)),0x80011001);
assert.equal(u32(C.readGuestMemory(result.model,13004,4)),0x800100ad,'Human input follows a fresh normal acknowledgement');
assert.equal(plain(source),before);
// Old validated observations cannot denote fast execution; release the gate
// without injecting any new control into an old program.
const legacy=trainingFixture({modes:[0,0],kinds:[0,0],tics:[0,1],version:3});let legacyAck=false,legacyInput=0;
const old=await C.runProcessorAsync(legacy.source,{kernel,continuous:true,instructions:10000,normalInputHandoff:true,guestNow:()=>0,
 onFrame:()=>legacyAck=true,inputEvents:()=>{assert.ok(legacyAck);legacyInput++;return [];}});
assert.equal(old.stopReason,'HALTED');assert.ok(legacyInput>0);assert.equal(old.receipt.modeRequests,0);
""")

    def test_explicit_input_handoff_keeps_pre_observation_manual_guests_working(self):
        self.run_js(CLOCK_FIXTURE+r"""
const program=[I(17,0,11),ECALL];
for(let index=0;index<3;index++)program.push(...li(10,2048),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),I(16,0,index),I(17,0,2),ECALL,
 I(17,0,4),ECALL,...li(5,3000+index*4),ST(5,10));
program.push(HALT);
const source=C.attachGuest(model(),image(program,[[2048,Uint8Array.from([1,2,3,255,4,5,6,255])]]),{ramBytes:4096,entry:0}),before=plain(source);
let frames=0,inputCalls=0,sent=false;
const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,normalInputHandoff:true,guestNow:()=>0,
 onFrame:frame=>{assert.equal(frame.sequence,++frames);},inputEvents:()=>{
  assert.ok(frames>=2,'The two unpaired completed frames are observed before legacy input resumes');inputCalls++;
  return sent?[]:(sent=true,[{key:173,pressed:true}]);
 }});
assert.equal(result.stopReason,'HALTED');assert.equal(frames,3);assert.ok(inputCalls>0);
assert.equal(result.receipt.normalInputHandoffPending,false);assert.equal(result.receipt.modeRequests,0);
assert.equal(result.receipt.logicalObservations,3);assert.equal(result.receipt.renderedFrames,3);assert.equal(result.observation,null);
assert.equal(u32(C.readGuestMemory(result.model,3000,4)),0);assert.equal(u32(C.readGuestMemory(result.model,3004,4)),0x800100ad);
assert.equal(u32(C.readGuestMemory(result.model,3008,4)),0);assert.equal(result.processor.devices[3],0,'No reserved controls remain queued');
assert.equal(plain(source),before);
""")

    def test_training_preview_requests_are_wall_throttled_and_bad_markers_are_rejected(self):
        self.run_js(TRAINING_FIXTURE+r"""
const descriptor=Object.getOwnPropertyDescriptor(globalThis,'performance');let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
try{
 const ticks=[0,100,249,250,499,500],{source}=trainingFixture({modes:Array(6).fill(1),kinds:Array(6).fill(1),tics:[0,7,14,21,28,35]});let frames=0;
 const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,clockMode:'training',
  onFrame:()=>frames++,onDecision:({frame})=>{tick=ticks[frame.sequence-1];return frame.sequence===6?{stop:true}:undefined;}});
 assert.equal(frames,0);assert.equal(result.receipt.previewRequests,2);assert.equal(result.receipt.geometryObservations,6);
 for(let index=0;index<5;index++)assert.equal(u32(C.readGuestMemory(result.model,13000+index*4,4)),[0,3].includes(index)?0x80011002:0);
}finally{Object.defineProperty(globalThis,'performance',descriptor);}
const {source}=trainingFixture({modes:[1],kinds:[1],tics:[0],badMarker:true}),before=plain(source);let displayed=0;
await assert.rejects(C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,clockMode:'training',trainingPreviewMs:0,
 onFrame:()=>displayed++}),/GUEST_FRAME_INVALID/);
assert.equal(displayed,0);assert.equal(plain(source),before);
""")

    def test_native_clock_is_inert_before_opt_in_and_checked_afterwards(self):
        self.run_js(CLOCK_FIXTURE+r"""
const source=C.attachGuest(model(),image([I(17,0,11),ECALL,I(5,10,0),I(17,0,11),ECALL,HALT]),{ramBytes:4096,entry:0});
for(const strict of [0,1]){
 const n=nativeInstance(source),e=n.e;e.set_decode_mode(strict);
 const raw=()=>new Uint8Array(n.memory,e.primary_ptr(),source.scene.geometry.localPositions.byteLength).slice(),before=raw();
 assert.equal(e.clock_enabled(),0);assert.equal(e.advance_clock(0xffffffff),0);assert.equal(e.advance_clock(0),0);
 assert.deepEqual(raw(),before,'disabled device must not normalize or write XYZ');assert.equal(e.retired_count(),0);
 assert.equal(e.run(2),0);assert.equal(e.clock_enabled(),1);assert.equal(nativeWords(n,source)[n.neural+20],0,'first opt-in returns zero');
 assert.equal(e.advance_clock(65535),0);assert.equal(e.advance_clock(2),0);assert.equal(elapsed(nativeDevices(n,source)),65537);
 const unchanged=raw();assert.equal(e.advance_clock(0),0);assert.deepEqual(raw(),unchanged,'zero delta is an exact no-op');
 assert.equal(e.retired_count(),2,'time advancement is not an instruction');assert.equal(e.run(3),0);
 assert.equal(nativeWords(n,source)[n.neural+10],0,'saved first clock result');
 assert.equal(nativeWords(n,source)[n.neural+20],1);assert.equal(nativeWords(n,source)[n.neural+21],1);
 const near=clockState(source,2**48-2),overflow=nativeInstance(near);overflow.e.set_decode_mode(strict);
 const bytes=new Uint8Array(overflow.memory,overflow.e.primary_ptr(),near.scene.geometry.localPositions.byteLength).slice();
 assert.equal(overflow.e.advance_clock(2),-6);assert.deepEqual(new Uint8Array(overflow.memory,overflow.e.primary_ptr(),bytes.length),bytes);
 assert.equal(overflow.e.advance_clock(1),-6,'fatal overflow remains latched');assert.equal(overflow.e.attempted_count(),0);
}
// Old kernels intentionally do not implement11. Compatibility comparisons
// cover old guests; a new request has an explicit different expected result.
if(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE){
 const old=nativeInstance(source,Uint8Array.from(await readFile(process.env.GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE)));
 assert.equal(old.e.run(10),1);assert.equal(old.e.retired_count(),1);
 assert.equal(nativeWords(old,source)[old.neural+66],9);assert.equal(nativeDevices(old,source)[91],0);
}
""")

    def test_timer_low_word_and_signed_rv32_instructions_match_both_backends_and_step(self):
        self.run_js(CLOCK_FIXTURE+r"""
const program=[I(17,0,11),ECALL,I(5,10,0),I(6,10,0x410,5),R(7,10,0,2),R(8,10,0,3),I(17,0,3),ECALL,HALT],
 source=clockState(C.attachGuest(model(),image(program),{ramBytes:4096,entry:0,clockHz:1000}),0x180000010),
 {reference,compiled}=await sameLogical(source,{guestNow:()=>0,execution:'prepared'});
assert.equal(compiled.processor.registers[5],0x80000010);assert.equal(compiled.processor.registers[6],0xffff8000);
assert.equal(compiled.processor.registers[7],1);assert.equal(compiled.processor.registers[8],0);
assert.equal(compiled.processor.registers[10],7,'legacy instruction-count clock remains separate');
assert.equal(elapsed(compiled.processor.devices),0x180000010);
let stepped=source;for(let i=0;i<program.length;i++)stepped=C.stepProcessor(stepped).model;
assert.deepEqual(C.inspect(stepped).words,C.inspect(reference.model).words,'default synchronous stepping has a constant active clock');
assert.deepEqual(C.readGuestMemory(stepped,0,4096),C.readGuestMemory(reference.model,0,4096));
""")

    def test_checkpoint_pause_resume_preserves_time_and_excludes_offline_gap(self):
        self.run_js(CLOCK_FIXTURE+r"""
const source=C.attachGuest(model(),image([I(17,0,11),ECALL,I(17,0,0),ECALL,I(17,0,11),ECALL,I(5,10,0),J(0,-12)]),{ramBytes:4096,entry:0}),
 before=plain(source),results=[];
for(const backend of ['reference','compiled']){
 let tick=1000,pause=false;const backendOptions=backend==='compiled'?{kernel}:{execution:'reference'},
  first=await C.runProcessorAsync(source,{...backendOptions,instructions:100,continuous:true,yieldEvery:1,guestNow:()=>tick,
   shouldPause:()=>pause,onProgress:event=>{if(event.updates===4){tick+=37;pause=true;}}});
 assert.equal(first.stopReason,'PAUSED');assert.equal(first.retiredInstructions,4);assert.equal(elapsed(first.processor.devices),37);
 assert.equal(first.processor.devices[91],1);assert.equal(first.processor.registers[10],0);
 tick+=1000000;const loaded=(await unpackModel((await packModel(first.model)).bytes)).model;
 assert.deepEqual(C.inspect(loaded).words,C.inspect(first.model).words,'checkpoint retains exact clock limbs');
 let pausedSamples=0;
 const paused=await C.runProcessorAsync(loaded,{...backendOptions,instructions:10,guestNow:()=>{pausedSamples++;return tick++;},shouldPause:()=>true});
 assert.deepEqual(C.inspect(paused.model).words,C.inspect(loaded).words,'already paused performs no clock or CPU update');
 assert.equal(pausedSamples,0,'clock starts only after the first work admission');
 const resumed=await C.runProcessorAsync(loaded,{...backendOptions,instructions:2,guestNow:()=>tick,
  onProgress:event=>{if(event.updates===2&&!event.finalizing)tick+=13;}});
 assert.equal(resumed.processor.registers[10],37,'resumed clock sees saved active time, without offline gap');
 assert.equal(elapsed(resumed.processor.devices),50,'last onProgress interval is flushed before export');
 assert.equal(elapsed(C.inspectProcessor(first.model).devices),37,'resumption owns its state');results.push(resumed);
}
assert.deepEqual(C.inspect(results[0].model).words,C.inspect(results[1].model).words);
assert.equal(plain(source),before);
""")

    def test_frame_game_tic_is_opt_in_and_final_callback_time_is_flushed(self):
        self.run_js(CLOCK_FIXTURE+r"""
const program=[I(17,0,11),ECALL,I(10,0,1024),I(11,0,1),I(12,0,1),I(13,0,4),I(14,0,0),...li(16,1234567),I(17,0,2),ECALL,HALT],
 source=C.attachGuest(model(),image(program,[[1024,Uint8Array.from([1,2,3,255])]]),{ramBytes:4096,entry:0});
for(const backend of ['reference','compiled']){
 let tick=500,frames=0;const result=await C.runProcessorAsync(source,{instructions:100,guestNow:()=>tick,
  ...(backend==='compiled'?{kernel}:{execution:'reference'}),onFrame:frame=>{frames++;assert.equal(frame.gameTic,1234567);tick+=29;},
  onProgress:event=>{if(event.finalizing)tick+=10000;}});
 assert.equal(frames,1);assert.equal(result.frame.gameTic,1234567);assert.equal(elapsed(result.processor.devices),29,
  'frame callback belongs to active time; final snapshot/progress does not');
 const legacy=C.attachGuest(model(),image(program.slice(2),[[1024,Uint8Array.from([1,2,3,255])]]),{ramBytes:4096,entry:0}),
  old=await C.runProcessorAsync(legacy,{instructions:100,guestNow:()=>tick,...(backend==='compiled'?{kernel}:{execution:'reference'})});
 assert.equal('gameTic' in old.frame,false);assert.equal(elapsed(old.processor.devices),0);assert.equal(old.processor.devices[91],0);
}
""")

    def test_monotonic_samples_are_validated_and_cancellation_does_not_export(self):
        self.run_js(CLOCK_FIXTURE+r"""
for(const value of [-1,NaN,Infinity,-Infinity])assert.throws(()=>C.createGuestActiveClock(()=>value),/GEOMETRIC_GUEST_CLOCK_SAMPLE_INVALID/);
let tick=9.9,total=0;const sample=C.createGuestActiveClock(()=>tick),advance=delta=>{total+=delta;};
tick=10.1;sample(advance);tick=10.9;sample(advance);tick=11.2;sample(advance);assert.equal(total,2,'fractional samples do not lose whole milliseconds');
tick=11.1;assert.throws(()=>sample(advance),/GEOMETRIC_GUEST_CLOCK_NONMONOTONIC/);
const source=clockState(C.attachGuest(model(),image([I(1,1,1),J(0,-4)]),{ramBytes:4096,entry:0}),0),before=plain(source);
for(const backend of ['reference','compiled']){
 const options=backend==='compiled'?{kernel}:{execution:'reference'};let cancel=false,time=0;
 await assert.rejects(C.runProcessorAsync(source,{...options,instructions:1000,guestNow:()=>time,shouldCancel:()=>cancel,
  onProgress:()=>{time+=17;cancel=true;}}),/GEOMETRIC_CANCELLED/);
 assert.equal(plain(source),before,'cancelled execution never adopts its private clock');
 let calls=0;await assert.rejects(C.runProcessorAsync(source,{...options,instructions:10,guestNow:()=>++calls===1?10:9}),/GEOMETRIC_GUEST_CLOCK_NONMONOTONIC/);
 assert.equal(plain(source),before);
 const near=clockState(source,2**48-2);time=0;
 await assert.rejects(C.runProcessorAsync(near,{...options,instructions:2,guestNow:()=>time,onProgress:()=>{time=2;}}),
  backend==='compiled'?/GEOMETRIC_GUEST_KERNEL_CLOCK/:/GEOMETRIC_GUEST_CLOCK_OVERFLOW/);
 assert.equal(elapsed(C.inspectProcessor(near).devices),2**48-2,'overflow does not mutate caller');
}
""")

    def test_active_io_cooperative_yields_and_presentation_waits_are_included(self):
        self.run_js(CLOCK_FIXTURE+r"""
const program=[];
for(let frame=0;frame<3;frame++)program.push(I(10,0,1024),I(11,0,1),I(12,0,1),I(13,0,4),I(14,0,0),I(16,0,frame),I(17,0,2),ECALL);
program.push(I(10,0,1152),I(11,0,4),I(17,0,5),ECALL,I(17,0,0),ECALL,HALT);
const source=clockState(C.attachGuest(model(),image(program,[[1024,Uint8Array.from([1,2,3,255])],[1152,new TextEncoder().encode('time')]]),
 {ramBytes:4096,entry:0}),100),before=plain(source),originalPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),
 originalScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),originalTimeout=globalThis.setTimeout;
for(const backend of ['reference','compiled']){
 let tick=1000,frames=0,consoleCalls=0,turns=0,pacingWaits=0,inputs=0;const samples=[];
 Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
 Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>{turns++;tick+=7;return Promise.resolve();}}});
 globalThis.setTimeout=(callback,delay)=>originalTimeout(()=>{if(delay>0)pacingWaits++;else turns++;tick+=Math.max(1,delay);callback();},0);
 try{
  const result=await C.runProcessorAsync(source,{instructions:1000,continuous:true,presentationHz:50,yieldEvery:8,
   ...(backend==='compiled'?{kernel}:{execution:'reference'}),guestNow:()=>{samples.push(tick);return tick;},
   inputEvents:()=>{inputs++;tick+=2;return [];},onFrame:frame=>{assert.equal(frame.gameTic,frames++);tick+=3;},
   onConsole:text=>{if(!text)return;consoleCalls++;assert.equal(text,'time');tick+=23;},
   onProgress:event=>{if(event.finalizing)tick+=10000;}});
  assert.equal(result.stopReason,'HALTED');assert.equal(frames,3);assert.equal(consoleCalls,1);
  assert.ok(pacingWaits>0,'completed frames really wait for the presentation deadline');assert.ok(turns>0,'work really crosses cooperative task boundaries');
  assert.ok(inputs>0);assert.equal(elapsed(result.processor.devices),100+samples.at(-1)-samples[0],
   'the complete active interval includes I/O, task turns and presentation waits, excluding final save');
  assert.ok(elapsed(result.processor.devices)>100+3*3+23+inputs*2);
  assert.equal(plain(source),before);
 }finally{
  Object.defineProperty(globalThis,'performance',originalPerformance);globalThis.setTimeout=originalTimeout;
  if(originalScheduler)Object.defineProperty(globalThis,'scheduler',originalScheduler);else delete globalThis.scheduler;
 }
}
""")

    def test_old_guests_ignore_injected_elapsed_time_without_changing_any_words(self):
        self.run_js(CLOCK_FIXTURE+r"""
const source=C.attachGuest(model(),image([I(1,1,1),J(0,-4)]),{ramBytes:4096,entry:0});
for(const options of [{execution:'reference'},{kernel}]){
 let tick=0;const ordinary=await C.runProcessorAsync(source,{...options,instructions:9,guestNow:()=>0}),
  timed=await C.runProcessorAsync(source,{...options,instructions:9,guestNow:()=>tick+=100});
 assert.deepEqual(C.inspect(timed.model).words,C.inspect(ordinary.model).words);
 assert.deepEqual(C.readGuestMemory(timed.model,0,4096),C.readGuestMemory(ordinary.model,0,4096));
 assert.equal(elapsed(timed.processor.devices),0);assert.equal(timed.processor.devices[91],0);
 assert.equal(timed.retiredInstructions,ordinary.retiredInstructions);assert.equal(timed.attemptedInstructions,ordinary.attemptedInstructions);
}
""")


if __name__=='__main__':
    unittest.main()
