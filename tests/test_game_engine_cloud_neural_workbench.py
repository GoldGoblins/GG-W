"""Finite learned-neural UI lifecycle; transport doubles are not GPU evidence."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as N from './qml/components/engine/RelationCloudNeural.js';
import {encodeCoordinates} from './qml/components/engine/RelationCloudDynamics.js';
import {createNeuralWorkbench} from './qml/components/engine/RelationCloudNeuralWorkbench.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
function virtualTime(){
 const original={performance:globalThis.performance,setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout};
 let time=0,next=0;const timers=new Map();
 globalThis.performance={now:()=>time};
 globalThis.setTimeout=(fn,delay=0)=>{const id=++next;timers.set(id,{fn,due:time+delay});return id;};
 globalThis.clearTimeout=id=>timers.delete(id);
 const settle=async()=>{for(let i=0;i<40;i++)await Promise.resolve();};
 return {timers,settle,advance:async ms=>{time+=ms;for(const [id,timer] of [...timers])if(timer.due<=time&&timers.delete(id))timer.fn();await settle();},
  restore:()=>Object.assign(globalThis,original)};
}
function harness(options={}){
 const defaults={'neural-neurons':'2048','neural-preview-start':'0','neural-noise':'10','neural-sweeps':'4','neural-threshold':'0',
  'neural-budget':'10','neural-weight-row':'0','neural-weight-column':'1'};
 const ids=[...Object.keys(defaults),'neural-build','neural-patterns','neural-preset','neural-input','neural-disturb',
  'neural-train-cpu','neural-train-gpu','neural-recall-cpu','neural-recall-gpu','neural-start-cpu','neural-start-gpu',
  'neural-pause','neural-reset','neural-state','neural-result','neural-metrics','neural-input-grid','neural-output-grid',
  'neural-layer','neural-weight-query','neural-weight-result','neural-save','neural-list','neural-load','neural-model-name','neural-saved','neural-storage'];
 function element(){return {value:'',textContent:'',disabled:false,children:[],dataset:{},listeners:{},attributes:{},
  setAttribute(k,v){this.attributes[k]=v;},addEventListener(k,v){this.listeners[k]=v;},appendChild(v){this.children.push(v);},
  replaceChildren(...v){this.children=v;}};}
 const elements=new Map(ids.map(id=>[id,Object.assign(element(),{value:defaults[id]||''})]));
 for(const size of [64,256,1024,2048]){const e=element();e.value=String(size);elements.get('neural-neurons').children.push(e);}
 globalThis.document={getElementById:id=>elements.get(id),createElement:()=>element()};
 let busy=false,active=true,pending=null,visibleModel=null,clockRunning=false;
 const calls=[],frames=[],notices=[],operations=[],live=[],clock=[];
 const storageCalls=[],files=new Map();
 const storage=async(action,payload)=>{
  storageCalls.push({action,payload});if(options.storageGate)await options.storageGate;
  if(action==='model-save'||action==='model-checkpoint'){
   let value=await unpackModel(JSON.parse(payload).file);
   if(action==='model-checkpoint')value={...value,contentId:value.id,id:'continuous-checkpoint',checkpoint:true};
   files.set(value.id,value);
   return{status:'PASS',id:value.id,label:value.label,kind:value.kind,bytes:value.byteLength,modelBytes:value.modelBytes,
    ...(value.checkpoint?{checkpoint:true,contentId:value.contentId}:{})};
  }
  if(action==='model-list')return{status:'PASS',entries:[...files.values()].map(v=>({id:v.id,label:v.label,kind:v.kind,bytes:v.byteLength,modelBytes:v.modelBytes,
   ...(v.checkpoint?{checkpoint:true,contentId:v.contentId}:{})})),storageBytes:[...files.values()].reduce((s,v)=>s+v.byteLength,0)};
  if(action==='model-load'){
   const value=files.get(payload);if(!value)return{status:'ERROR',error:'TEST_MODEL_MISSING'};
   return{status:'PASS',id:payload,file:options.badFile?'AAAA':value.base64,kind:value.kind,label:value.label,bytes:value.byteLength,modelBytes:value.modelBytes,
    ...(value.checkpoint?{checkpoint:true,contentId:options.badContentId?'0'.repeat(64):value.contentId}:{})};
  }
  throw Error('TEST_STORAGE_ACTION_'+action);
 };
 const gpu=async(action,payload)=>{
  calls.push({action,payload});
  if(action==='release'||action==='cancel'){
   if(action==='release'&&options.releaseGate)await options.releaseGate;
   return {status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
  }
  if(options.unavailable)return {status:'UNAVAILABLE',error:'TEST_GPU_UNAVAILABLE'};
  if(action==='start'){
   const request=JSON.parse(payload),result=N.referenceNeural(request),states=result.states.slice(),factors=result.factors.slice();
   if(options.badState)states[states.length-1]=(states.at(-1)+90)%270;
   if(options.badFactor&&factors.length)factors[factors.length-1]=(factors.at(-1)+90)%270;
   let positions=N.projectAngles(result.states);if(options.badPosition)positions[positions.length-1]=1;
   pending={status:'PASS',result:{schema:'gg.cloud-gpu.ai-result.v2',status:'PASS',neurons:result.neurons,factorCount:result.factorCount,
    factors:N.encodeAngles(factors),states:N.encodeAngles(states),positions:encodeCoordinates(positions),
    neuronUpdates:result.neuronUpdates,factorWrites:result.factorWrites,changes:result.changes,energyBefore:result.energyBefore,energyAfter:result.energyAfter,
    backendVerified:!options.unverified,backendMismatches:0,backendVerifyMs:1,deviceReleased:true,buffersReleased:true,
    neuralStateRetained:false,neuralResidentStateBytes:0,stateReused:false,stateUploadCount:1,factorUploadCount:1,uploadCount:5,
    neuralAllocatedBytes:1000+request.neurons*16,persistentSession:true,residentAfterJob:true,gpuStateBytes:0,gpuTimingResolved:false,
    timings:{computeWallMs:1,gpuMs:null}}};
   return {status:'RUNNING'};
  }
  if(action==='status')return options.neverFinish?{status:'RUNNING'}:pending;
  if(action==='resident')return {status:'RESIDENT',resident:true,gpuStateBytes:0,leaseRemainingMs:60000};
  throw Error('TEST_ACTION_'+action);
 };
 const present=(model,{layer,sharedCommit=false})=>{
  options.presentation?.({model,layer,sharedCommit});
  visibleModel={neurons:model.neurons,factorCount:model.factorCount,factors:[...model.factors],states:[...model.states],layer};
  frames.push(structuredClone(visibleModel));const selected=layer<0?model.states:model.factors.subarray(layer*model.neurons,(layer+1)*model.neurons);
  const directions=new Float32Array(model.neurons*3);
  selected.forEach((v,i)=>{directions[3*i]=v===0?1:v===180?-1:0;directions[3*i+1]=v===90?1:0;});
  if(options.badWorldNext){options.badWorldNext=false;directions[0]=0;directions[1]=0;directions[2]=0;}
  return {directions,shared:!!options.shared};
 };
 const work=createNeuralWorkbench({isActive:()=>active,isBusy:()=>busy,busy:v=>busy=v,gpu,present,storage,
  clearView:()=>{visibleModel=null;},notice:v=>notices.push(v),recordOperation:v=>operations.push(v),continuous:v=>live.push(v),
  motionClock:(action,payload)=>{clock.push({action,payload});if(action==='start')clockRunning=true;if(action==='stop')clockRunning=false;return {running:clockRunning,time:0};},
  ...(options.readSharedNeural?{readSharedNeural:options.readSharedNeural}:{})});
 const set=(id,value,event=true)=>{elements.get(id).value=String(value);if(event)elements.get(id).listeners.change?.();};
 return {work,elements,calls,frames,notices,operations,live,clock,options,set,storage,storageCalls,files,busy:()=>busy,setActive:v=>active=v,
  starts:()=>calls.filter(v=>v.action==='start').length,visible:()=>visibleModel,clockRunning:()=>clockRunning};
}
const wait=async(test)=>{for(let i=0;i<400;i++){if(test())return;await new Promise(r=>setTimeout(r,5));}throw Error('TEST_WAIT_TIMEOUT');};
const small=async(options={})=>{const h=harness(options);h.work.setVisible(true);await h.work.api.configureNeural(64);return h;};
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudNeuralWorkbenchTests(unittest.TestCase):
    def run_js(self,source):
        value=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=25)
        self.assertEqual(value.returncode,0,value.stderr[-7000:])

    def test_shared_publications_are_explicit_and_recall_uses_actual_point_codes(self):
        self.run_js(r"""
const flags=[];let reads=0;const actual=N.defaultPatterns(64)[1];
const h=harness({shared:true,presentation:x=>flags.push(x.sharedCommit),readSharedNeural:()=>{reads++;return actual.slice();}});
h.work.setVisible(true);assert.deepEqual(flags,[false]);await h.work.api.configureNeural(64);assert.equal(flags.at(-1),true);
await h.work.api.trainNeural('cpu');assert.equal(flags.at(-1),true);
const raw=h.work.api.neuralModel(),before={...raw,factors:Uint8Array.from(raw.factors),states:Uint8Array.from(raw.states)};
h.work.api.setNeuralLayer(-1);assert.equal(flags.at(-1),false);h.work.setVisible(true);assert.equal(flags.at(-1),false);
const reference=N.referenceNeural(N.createRequest(before,{operation:'recall',input:actual,sweeps:4,threshold:0}));
await h.work.api.recallNeural('cpu');assert.equal(reads,1);assert.equal(flags.at(-1),true);
assert.deepEqual(h.work.api.neuralModel().states,Array.from(reference.states));await h.work.cancel();
""")

    def test_shared_changed_text_and_disturb_are_installed_before_readback(self):
        self.run_js(r"""
let shared=null;const reads=[],flags=[];
const h=harness({shared:true,presentation:({model,layer,sharedCommit})=>{
 flags.push(sharedCommit);if(sharedCommit)shared=(layer<0?model.states:model.factors.subarray(layer*model.neurons,(layer+1)*model.neurons)).slice();
},readSharedNeural:()=>{reads.push(shared.slice());return shared.slice();}});
h.work.setVisible(true);await h.work.api.configureNeural(64);await h.work.api.trainNeural('cpu');
// Text changed programmatically without dispatching a DOM event is an explicit
// new cue when recall is clicked, so it must enter the world before readback.
const cue=N.makeNoisyInput(N.defaultPatterns(64)[1],.25,44);h.set('neural-input',N.formatPattern(cue),false);
const before=flags.length;await h.work.api.recallNeural('cpu');assert.deepEqual(reads.at(-1),cue);assert.equal(flags.length,before+2);
// If the text remains unchanged, an external point edit remains authoritative.
shared=N.defaultPatterns(64)[2].slice();const external=shared.slice(),count=flags.length;
await h.work.api.recallNeural('cpu');assert.deepEqual(reads.at(-1),external);assert.equal(flags.length,count+1);
// A deliberate disturb action publishes even when its generated text happens
// to equal an earlier field value.
h.elements.get('neural-disturb').listeners.click();const disturbed=N.parsePattern(h.elements.get('neural-input').value,64);
assert.deepEqual(shared,disturbed);await h.work.api.recallNeural('cpu');assert.deepEqual(reads.at(-1),disturbed);await h.work.cancel();
""")

    def test_oversized_retained_shared_model_keeps_configuration_controls_available(self):
        self.run_js(r"""
const h=harness({shared:true,presentation:({model})=>{if(model.neurons>64)throw Error('DYNAMIC_SHARED_CAPACITY_EXCEEDED');}}),before=h.work.api.neuralModel();
assert.doesNotThrow(()=>h.work.setVisible(true));assert.equal(h.work.status().visible,true);assert.equal(h.work.status().neurons,2048);
assert.deepEqual(h.work.api.neuralModel(),before);assert.ok(h.notices.some(x=>x.includes('mindre neuronantal')));
assert.equal(h.elements.get('neural-build').disabled,false);await h.work.api.configureNeural(64);assert.equal(h.work.status().neurons,64);
assert.equal(h.work.status().visible,true);await h.work.cancel();
""")

    def test_default_model_preview_is_bounded_and_idle_has_no_gpu_work(self):
        self.run_js(r"""
const h=harness();assert.equal(h.work.status().neurons,2048);assert.equal(h.work.status().factorCount,0);
assert.equal(h.elements.get('neural-input-grid').children.length,64);assert.equal(h.elements.get('neural-output-grid').children.length,64);
assert.equal(h.calls.length,0);h.work.setVisible(true);assert.equal(h.frames.at(-1).states.length,2048);
await new Promise(r=>setTimeout(r,20));assert.equal(h.calls.length,0);assert.equal(h.clock.length,0);
h.work.setVisible(false);await new Promise(r=>setTimeout(r,5));assert.equal(h.clock.length,0);assert.equal(h.visible(),null);
""")

    def test_learning_changes_factors_and_world_layer_then_recalls_unseen_stimulus(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');let status=h.work.status();
assert.equal(status.factorCount,3);assert.equal(status.layer,0);assert.equal(h.visible().layer,0);
assert.equal(status.learnedFactorSlots,192);assert.equal(status.derivedConnections,4032);
for(const button of h.elements.get('neural-output-grid').children){
 assert.equal(button.dataset.value,button.dataset.state==='0'?'-':button.dataset.state==='90'?'0':'+');
}
const patterns=N.defaultPatterns(64),learned=h.work.api.neuralModel();
assert.deepEqual(learned.factors,patterns.flatMap(v=>[...v]));
// Textbox examples are neither passed nor read during recall from the model.
h.set('neural-patterns','not training examples');await h.work.api.recallNeural('cpu');status=h.work.status();
assert.equal(status.layer,-1);assert.equal(status.lastReceipt.output,N.formatPattern(patterns[0]));
assert.equal(status.responses,1);assert.equal(status.totalSweeps,4);assert.deepEqual(h.work.api.neuralModel().factors,learned.factors);
assert.equal(h.starts(),0);assert.equal(h.busy(),false);assert.equal(status.lastReceipt.neuronUpdates,256);
assert.ok(status.lastReceipt.energyAfter<=status.lastReceipt.energyBefore);
""")

    def test_gpu_requires_full_native_and_local_audits_without_claimed_residency(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('gpu');await h.work.api.recallNeural('gpu');
const status=h.work.status(),before=h.work.api.neuralModel(),view=structuredClone(h.visible());
assert.equal(status.lastReceipt.output,N.formatPattern(N.defaultPatterns(64)[0]));
assert.equal(status.lastReceipt.modelUploadBytes,(3+1)*64*4);assert.equal(status.lastReceipt.gpuMs,null);
const requests=h.calls.filter(v=>v.action==='start').map(v=>JSON.parse(v.payload));
assert.equal(requests[0].schema,N.NEURAL_SCHEMA);assert.deepEqual(requests[1].patterns,[]);assert.ok(!('resume' in requests[1]));
for(const flag of ['badState','badFactor','badPosition','unverified']){
 h.options[flag]=true;await assert.rejects(h.work.api.recallNeural('gpu'),/NEURAL_GPU_/);h.options[flag]=false;
 assert.deepEqual(h.work.api.neuralModel(),before);assert.deepEqual(h.visible(),view);assert.equal(h.busy(),false);
}
""")

    def test_world_readback_failure_rolls_back_model_and_visible_layer(self):
        self.run_js(r"""
const h=await small();const before=h.work.api.neuralModel(),view=structuredClone(h.visible());h.options.badWorldNext=true;
await assert.rejects(h.work.api.trainNeural('cpu'),/NEURAL_GEOMETRY_/);
assert.deepEqual(h.work.api.neuralModel(),before);assert.deepEqual(h.visible(),view);assert.equal(h.work.status().factorCount,0);
await h.work.api.trainNeural('cpu');const learned=h.work.api.neuralModel(),learnedView=structuredClone(h.visible());
h.options.badWorldNext=true;await assert.rejects(h.work.api.configureNeural(256),/NEURAL_GEOMETRY_/);
assert.deepEqual(h.work.api.neuralModel(),learned);assert.deepEqual(h.visible(),learnedView);
""")

    def test_configuration_reserves_work_before_release_and_cannot_commit_after_hide(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('gpu');let release;
h.options.releaseGate=new Promise(resolve=>release=resolve);
const build=h.work.api.configureNeural(256);
assert.equal(h.work.status().running,true);assert.equal(h.busy(),true);
assert.equal(h.elements.get('neural-build').disabled,true);assert.equal(h.elements.get('neural-layer').disabled,true);
await assert.rejects(h.work.api.trainNeural('gpu'),/NEURAL_WORK_ALREADY_RUNNING/);
await assert.rejects(h.work.api.configureNeural(1024),/NEURAL_WORK_ALREADY_RUNNING/);
assert.throws(()=>h.work.api.setNeuralLayer(-1),/NEURAL_WORK_ALREADY_RUNNING/);
assert.throws(()=>h.work.api.queryNeuralWeight(0,1),/NEURAL_WORK_ALREADY_RUNNING/);
assert.equal(h.starts(),1);assert.equal(h.work.status().neurons,64);
release();assert.equal((await build).running,false);assert.equal(h.work.status().neurons,256);assert.equal(h.work.status().factorCount,0);
assert.equal(h.busy(),false);assert.equal(h.work.status().running,false);
delete h.options.releaseGate;await h.work.api.trainNeural('gpu');const held=h.work.api.neuralModel();
h.options.releaseGate=new Promise(resolve=>release=resolve);
const cancelledBuild=h.work.api.configureNeural(1024);h.work.setVisible(false);release();
assert.equal((await cancelledBuild).status,'CANCELLED');assert.deepEqual(h.work.api.neuralModel(),held);
assert.equal(h.visible(),null);assert.equal(h.busy(),false);assert.equal(h.work.status().running,false);
""")

    def test_factor_layers_and_weight_queries_are_derived_from_learned_model(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');await h.work.api.setNeuralLayer(2);
assert.equal(h.visible().layer,2);const expected=N.defaultPatterns(64)[2];
assert.equal(h.elements.get('neural-output-grid').children[9].textContent,expected[9]===0?'−':expected[9]===90?'0':'+');
const raw=h.work.api.neuralModel(),model={...raw,factors:Uint8Array.from(raw.factors),states:Uint8Array.from(raw.states)};
const actual=h.work.api.queryNeuralWeight(7,31);assert.equal(actual.weight,N.weightAt(model,7,31));
assert.equal(h.work.api.queryNeuralWeight(7,7).weight,0);assert.throws(()=>h.work.api.setNeuralLayer(3),/NEURAL_LAYER_INVALID/);
assert.throws(()=>h.work.api.queryNeuralWeight(64,0),/NEURAL_NEURON_INDEX_INVALID/);
const copy=h.work.api.neuralModel();copy.factors[0]=180;assert.notEqual(h.work.api.neuralModel().factors[0],180);
const receipt=h.work.status().lastReceipt;receipt.output='changed';assert.notEqual(h.work.status().lastReceipt.output,'changed');
await h.work.api.trainNeural('cpu');assert.doesNotMatch(h.elements.get('neural-weight-result').textContent,/W\[/);
assert.equal(h.work.api.queryNeuralWeight(7,31).weight,actual.weight*2);
assert.equal(h.work.status().factorCount,6);assert.deepEqual(h.work.api.neuralModel().factors,[...raw.factors,...raw.factors]);
""")

    def test_preview_pages_cycle_actual_input_cells_without_allocating_neuron_buttons(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('neural-preview-start',1984);const original=N.parsePattern(h.elements.get('neural-input').value,2048);
const button=h.elements.get('neural-input-grid').children[63];button.listeners.click();
const changed=N.parsePattern(h.elements.get('neural-input').value,2048);
assert.equal(changed[2047],(original[2047]+90)%270);assert.deepEqual(changed.subarray(0,2047),original.subarray(0,2047));
assert.equal(h.elements.get('neural-input-grid').children.length,64);assert.equal(h.starts(),0);
await h.work.api.configureNeural(16);h.set('neural-preview-start',0);
assert.equal(h.elements.get('neural-input-grid').children[16].disabled,true);
""")

    def test_service_waits_without_extra_inference_and_pause_preserves_weights(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');const learned=h.work.api.neuralModel().factors;
h.work.api.startNeural('cpu');await wait(()=>h.work.status().responses===1&&!h.work.status().running);
assert.equal(h.clockRunning(),true);await new Promise(r=>setTimeout(r,30));assert.equal(h.work.status().responses,1);
const next=N.makeNoisyInput(N.defaultPatterns(64)[1],.1,19);h.work.api.submitNeural(N.formatPattern(next));
await wait(()=>h.work.status().responses===2&&!h.work.status().running);
assert.equal(h.work.status().lastReceipt.output,N.formatPattern(N.defaultPatterns(64)[1]));
await h.work.api.pauseNeural();assert.equal(h.clockRunning(),false);assert.equal(h.work.status().service.running,false);
const time=h.work.status().service.elapsedMs;await new Promise(r=>setTimeout(r,20));assert.equal(h.work.status().service.elapsedMs,time);
assert.deepEqual(h.work.api.neuralModel().factors,learned);assert.equal(h.starts(),0);
h.work.api.startNeural('cpu');await wait(()=>h.work.status().responses===3);await h.work.api.pauseNeural();
assert.deepEqual(h.work.api.neuralModel().factors,learned);
""")

    def test_pause_finishes_admitted_gpu_but_hidden_cancel_drops_late_state(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('gpu');h.options.neverFinish=true;
h.work.api.startNeural('gpu');await wait(()=>h.work.status().running);const before=h.work.api.neuralModel();
let done=false;const pause=h.work.api.pauseNeural().then(()=>done=true);assert.equal(h.clockRunning(),false);
await new Promise(r=>setTimeout(r,40));assert.equal(done,false);h.options.neverFinish=false;await pause;
assert.equal(h.work.status().responses,1);assert.equal(h.work.status().service.running,false);
h.options.neverFinish=true;h.work.api.startNeural('gpu');await wait(()=>h.work.status().running);
const held=h.work.api.neuralModel(),responses=h.work.status().responses;h.work.setVisible(false);h.options.neverFinish=false;
await wait(()=>!h.work.status().running);assert.deepEqual(h.work.api.neuralModel(),held);
assert.equal(h.work.status().responses,responses);assert.equal(h.visible(),null);assert.equal(h.clockRunning(),false);
""")

    def test_input_queue_is_bounded_and_reset_and_invalid_configuration_are_atomic(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('gpu');const model=h.work.api.neuralModel();
await assert.rejects(h.work.api.configureNeural(63),/NEURAL_PRESET_SHAPE_INVALID/);assert.deepEqual(h.work.api.neuralModel(),model);
h.options.neverFinish=true;h.work.api.startNeural('gpu');await wait(()=>h.work.status().running);
const input=N.formatPattern(N.defaultPatterns(64)[0]);for(let i=0;i<8;i++)h.work.api.submitNeural(input);
assert.equal(h.work.status().service.queued,8);assert.throws(()=>h.work.api.submitNeural(input),/NEURAL_QUEUE_FULL/);
assert.throws(()=>h.work.api.startNeural('gpu'),/NEURAL_WORK_ALREADY_RUNNING/);
const cancel=h.work.api.cancelNeural();h.options.neverFinish=false;await cancel;assert.equal(h.work.status().service.queued,0);
await h.work.api.resetNeural();assert.equal(h.work.status().factorCount,0);assert.equal(h.work.status().responses,0);
assert.ok(h.work.api.neuralModel().states.every(v=>v===90));
""")

    def test_budget_expiry_and_unavailable_gpu_do_not_fabricate_results(self):
        self.run_js(r"""
const h=await small();h.options.unavailable=true;
await assert.rejects(h.work.api.trainNeural('gpu'),/TEST_GPU_UNAVAILABLE/);assert.equal(h.work.status().factorCount,0);
assert.equal(h.work.status().lastReceipt,null);assert.equal(h.busy(),false);h.options.unavailable=false;
await h.work.api.trainNeural('cpu');h.set('neural-budget',1,false);h.work.api.startNeural('cpu');
await wait(()=>!h.work.status().service.running);assert.equal(h.clockRunning(),false);assert.equal(h.work.status().service.stopReason,'DRIFTBUDGET NÅDD');
assert.equal(h.work.status().responses,1);assert.deepEqual(h.work.api.neuralModel().factors,N.defaultPatterns(64).flatMap(v=>[...v]));
assert.throws(()=>h.work.api.submitNeural('-'.repeat(64)),/NEURAL_SERVICE_NOT_RUNNING/);
""")

    def test_zero_budget_listens_past_prior_caps_without_timers_or_extra_learning(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');const learned=h.work.api.neuralModel().factors,clock=virtualTime();try{
 for(const budget of ['', ' ', -1,61,.5]){h.set('neural-budget',budget,false);assert.throws(()=>h.work.api.startNeural('cpu'),/NEURAL_BUDGET_INVALID/);}
 h.set('neural-budget',0,false);h.work.api.startNeural('cpu');await clock.settle();
 assert.equal(h.work.status().responses,1);assert.equal(h.work.status().running,false);assert.equal(clock.timers.size,0);
 assert.equal(h.clock.find(v=>v.action==='start').payload.budgetSeconds,0);assert.match(h.elements.get('neural-state').textContent,/utan tidsgräns/);
 await clock.advance(3601000);assert.equal(h.work.status().service.running,true);assert.ok(h.work.status().service.elapsedMs>3600000);
 assert.equal(h.work.status().responses,1);assert.deepEqual(h.work.api.neuralModel().factors,learned);assert.equal(clock.timers.size,0);
 h.work.api.submitNeural(N.formatPattern(N.defaultPatterns(64)[1]));await clock.settle();assert.equal(h.work.status().responses,2);
 assert.equal(h.work.status().lastReceipt.output,N.formatPattern(N.defaultPatterns(64)[1]));assert.deepEqual(h.work.api.neuralModel().factors,learned);
 await h.work.api.pauseNeural();const paused=h.work.status();assert.equal(paused.service.running,false);assert.equal(h.clockRunning(),false);assert.equal(clock.timers.size,0);
 await clock.advance(3601000);assert.deepEqual(h.work.status(),paused);
 h.work.api.startNeural('cpu');await clock.settle();await h.work.api.cancelNeural();assert.equal(h.work.status().service.running,false);
 assert.equal(h.clockRunning(),false);assert.equal(clock.timers.size,0);assert.deepEqual(h.work.api.neuralModel().factors,learned);
 // Positive budgets still arm and consume their finite service deadline.
 h.set('neural-budget',1,false);h.work.api.startNeural('cpu');await clock.settle();assert.equal(clock.timers.size,1);
 await clock.advance(1000);assert.equal(h.work.status().service.running,false);assert.equal(h.work.status().service.stopReason,'DRIFTBUDGET NÅDD');assert.equal(clock.timers.size,0);
}finally{clock.restore();}
""")

    def test_compact_file_save_reset_reload_preserves_all_ternary_parameters(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);for(let i=0;i<4;i++)await h.work.api.trainNeural('cpu');
const original=h.work.api.neuralModel(),saved=await h.work.api.saveNeural('Mitt minne <test>');
assert.equal(saved.status,'PASS');assert.equal(saved.kind,'ternary');assert.ok(saved.bytes<8000);
assert.equal(saved.modelBytes,26624);assert.equal(h.work.status().modelFile.matchesModel,true);
await h.work.api.recallNeural('cpu');assert.equal(h.work.status().modelFile.matchesModel,false);
await h.work.api.configureNeural(64);assert.equal(h.work.status().neurons,64);
const listed=await h.work.api.listNeuralModels();assert.equal(listed.entries.length,1);
assert.ok(h.elements.get('neural-saved').children[0].textContent.includes('<test>'));
const loaded=await h.work.api.loadNeural(saved.id);assert.equal(loaded.status,'PASS');assert.equal(loaded.neurons,2048);
assert.deepEqual(h.work.api.neuralModel(),original);assert.equal(h.work.status().modelFile.matchesModel,true);
assert.equal(h.visible().layer,-1);assert.equal(h.work.status().responses,0);assert.equal(h.files.size,1);
assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,1);assert.equal(h.busy(),false);
""")

    def test_ternary_checkpoint_slot_lists_loads_and_checks_exact_content_identity(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');
const original=h.work.api.neuralModel(),manual=await h.work.api.saveNeural('Manual');
const packed=await packModel(N.validateModel({...original,factors:Uint8Array.from(original.factors),states:Uint8Array.from(original.states)}),{label:'Rullande minne'});
const saved=await h.storage('model-checkpoint',JSON.stringify({file:packed.base64}));
assert.equal(saved.id,'continuous-checkpoint');assert.equal(saved.contentId,packed.id);
await h.work.api.configureNeural(256);
const listed=await h.work.api.listNeuralModels();assert.equal(listed.entries.length,2);
assert.deepEqual(new Set(h.elements.get('neural-saved').children.map(option=>option.value)),new Set([manual.id,saved.id]));
const loaded=await h.work.api.loadNeural(saved.id);
assert.equal(loaded.status,'PASS');assert.equal(loaded.contentId,packed.id);assert.equal(loaded.checkpoint,true);
assert.deepEqual(h.work.api.neuralModel(),original);
const before=h.work.api.neuralModel();h.options.badContentId=true;
await assert.rejects(h.work.api.loadNeural(saved.id),/NEURAL_MODEL_LOAD_UNVERIFIED/);
assert.deepEqual(h.work.api.neuralModel(),before);assert.equal(h.busy(),false);h.options.badContentId=false;
const retained=h.files.get(saved.id);h.files.set(saved.id,{...retained,contentId:'invalid'});
await assert.rejects(h.work.api.listNeuralModels(),/NEURAL_MODEL_LIST_INVALID/);
assert.deepEqual(h.work.api.neuralModel(),before);h.files.set(saved.id,retained);
assert.equal((await h.work.api.loadNeural(manual.id)).status,'PASS');
assert.equal(h.storageCalls.filter(call=>call.action==='model-checkpoint').length,1);
""")

    def test_corrupt_or_other_kind_model_file_never_replaces_neural_state(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');const before=h.work.api.neuralModel(),saved=await h.work.api.saveNeural('A');
h.options.badFile=true;await assert.rejects(h.work.api.loadNeural(saved.id),/MODEL_/);h.options.badFile=false;
assert.deepEqual(h.work.api.neuralModel(),before);assert.equal(h.busy(),false);
const L=await import('./qml/components/engine/RelationCloudLanguage.js'),ds=L.prepareDataset(L.builtinCorpus());
const other=await packModel(L.createModel(ds.vocab));h.files.set(other.id,other);
await assert.rejects(h.work.api.loadNeural(other.id),/NEURAL_MODEL_LOAD_UNVERIFIED/);
assert.deepEqual(h.work.api.neuralModel(),before);assert.equal(h.visible().neurons,64);
""")

    def test_pending_model_load_reserves_busy_and_hidden_cancel_discards_commit(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainNeural('cpu');const saved=await h.work.api.saveNeural('A'),before=h.work.api.neuralModel();
let release;h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.loadNeural(saved.id);assert.equal(h.busy(),true);assert.equal(h.elements.get('neural-train-cpu').disabled,true);
await assert.rejects(h.work.api.configureNeural(256),/NEURAL_WORK_ALREADY_RUNNING/);
await assert.rejects(h.work.api.trainNeural('cpu'),/NEURAL_WORK_ALREADY_RUNNING/);
h.work.setVisible(false);release();assert.equal((await pending).status,'CANCELLED');
assert.deepEqual(h.work.api.neuralModel(),before);assert.equal(h.busy(),false);assert.equal(h.visible(),null);
""")


if __name__=='__main__':unittest.main()
