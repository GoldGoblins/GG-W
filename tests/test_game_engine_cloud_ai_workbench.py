"""Learned virtual-model and finite service lifecycle; transport doubles are not GPU measurements."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as A from './qml/components/engine/RelationCloudAI.js';
import {createAIWorkbench} from './qml/components/engine/RelationCloudAIWorkbench.js';
function harness(options={}){
 const defaults={'ai-input':'1000000011111111','ai-patterns':A.DEFAULT_PATTERNS.map(p=>p.join('')).join('\n'),'ai-budget':'10'};
 const ids=[...Object.keys(defaults),'ai-state','ai-result','ai-metrics','ai-input-grid','ai-output-grid',
  'ai-train-cpu','ai-train-gpu','ai-recall-cpu','ai-recall-gpu','ai-start','ai-pause','ai-reset'];
 function element(){return {value:'',textContent:'',disabled:false,children:[],dataset:{},listeners:{},attributes:{},
  setAttribute(k,v){this.attributes[k]=v;},addEventListener(k,v){this.listeners[k]=v;},appendChild(v){this.children.push(v);}};}
 const elements=new Map(ids.map(id=>[id,Object.assign(element(),{value:defaults[id]||''})]));
 globalThis.document={getElementById:id=>elements.get(id),createElement:()=>element()};
 let busy=false,active=true,pending=null,gpuState=null,started=0,lastGpuActivity=null;
 const calls=[],frames=[],notices=[],operations=[],live=[];
 const gpu=async(action,payload)=>{
  calls.push({action,payload});
  if(action==='release'||action==='cancel'){gpuState=null;return {status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};}
  if(action==='resident'){
   if(options.beforeResident)await options.beforeResident();
   if(options.idleTimeoutMs&&lastGpuActivity!==null&&performance.now()-lastGpuActivity>=options.idleTimeoutMs)gpuState=null;
   return {status:gpuState?'RESIDENT':'IDLE',resident:!!gpuState,gpuStateBytes:0,leaseRemainingMs:gpuState?60000:0,
    ...(options.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:gpuState?options.lifetimeRemainingMs:0})};
  }
  if(options.unavailable)return {status:'UNAVAILABLE',error:'TEST_NO_GPU'};
  if(action==='start'){
   const request=JSON.parse(payload);started++;
   if(options.expire&&request.resume){options.expire=false;gpuState=null;return {status:'ERROR',error:'GPU_AI_STATE_LOST'};}
   if(request.resume)assert.deepEqual(request.states,gpuState);
   const run=A.referenceAI(request),degrees=new Uint32Array(run.degrees);
   if(options.corrupt)degrees[1]++;
   gpuState=Array.from(run.degrees);lastGpuActivity=performance.now();
   pending={status:'PASS',...(options.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:options.lifetimeRemainingMs}),result:{schema:'gg.cloud-gpu.ai-result.v1',status:'PASS',backendVerified:true,backendMismatches:0,
    aiStateRetained:true,deviceReleased:false,stateReused:request.resume,persistentSession:true,residentAfterJob:true,gpuStateBytes:0,
    trainedPatterns:run.trainedPatterns,degrees:A.encodeDegrees(degrees),positions:A.encodeCoordinates(run.positions),
    stateUploadCount:request.resume?0:1,backendVerifyMs:2,timings:{gpuMs:.1,computeWallMs:.2}}};
   return {status:'RUNNING'};
  }
  if(action==='status')return options.neverFinish?{status:'RUNNING'}:pending;
  throw Error('TEST_ACTION_'+action);
 };
 const work=createAIWorkbench({model:()=>({clouds:9,pointsPerCloud:256}),isActive:()=>active,isBusy:()=>busy,busy:v=>busy=v,
  continuous:v=>live.push(v),present:frame=>{frames.push(frame);return {positions:frame.positions};},clearView:()=>{},
  gpu,notice:v=>notices.push(v),recordOperation:v=>operations.push(v)});
 const set=(id,value)=>{elements.get(id).value=String(value);elements.get(id).listeners.change?.();};
 return {work,elements,calls,frames,notices,operations,live,options,set,setActive:v=>active=v,busy:()=>busy,
  starts:()=>started};
}
const wait=async(test)=>{for(let i=0;i<200;i++){if(test())return;await new Promise(r=>setTimeout(r,5));}throw Error('TEST_WAIT_TIMEOUT');};
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudAIWorkbenchTests(unittest.TestCase):
    def run_js(self,source):
        value=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=20)
        self.assertEqual(value.returncode,0,value.stderr[-6000:])

    def test_examples_train_geometry_and_recall_uses_no_prototypes(self):
        self.run_js(r"""
const h=harness();assert.equal(h.work.status().trainedPatterns,0);assert.equal(h.starts(),0);
h.work.setVisible(true);assert.equal(h.frames.length,1);
await h.work.api.trainAI('cpu');assert.equal(h.work.status().trainedPatterns,3);
const learned=h.work.api.aiModel(),run=await h.work.api.recallAI('cpu');
assert.equal(run.lastReceipt.readout.text,'0000000011111111');assert.equal(run.responses,1);
assert.equal(run.totalSweeps,4);assert.equal(h.frames.at(-1).completedTicks,4);
assert.deepEqual(h.work.api.aiModel().states.slice(0,256),learned.states.slice(0,256));
// Replacing the training textbox never affects inference from held geometry.
h.set('ai-patterns','not training data');h.set('ai-input','0011001100110001');
await h.work.api.recallAI('cpu');assert.equal(h.work.status().lastReceipt.readout.text,'0011001100110011');
assert.equal(h.starts(),0);assert.equal(h.busy(),false);
const copy=h.work.status();copy.lastReceipt.readout.bits[0]=9;
assert.notEqual(h.work.status().lastReceipt.readout.bits[0],9);
""")

    def test_gpu_retained_model_and_audited_state(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('gpu');
await h.work.api.recallAI('gpu');const done=h.work.status();
assert.equal(done.lastReceipt.readout.text,'0000000011111111');assert.equal(done.lastReceipt.stateUploadCount,0);
const requests=h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload));
assert.equal(requests[0].resume,false);assert.equal(requests[1].resume,true);
assert.deepEqual(requests[1].patterns,[]);assert.ok(!('expectedAnswer' in requests[1]));
const before=h.work.api.aiModel();h.options.corrupt=true;
await assert.rejects(h.work.api.recallAI('gpu'),/AI_GPU_STATE_MISMATCH/);
assert.deepEqual(h.work.api.aiModel(),before);assert.equal(h.work.status().resident.resident,false);
assert.equal(h.busy(),false);
""")

    def test_gpu_rotation_preserves_learned_state_and_uploads_once_before_resuming(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('gpu');const learned=h.work.api.aiModel();
h.options.lifetimeRemainingMs=100000;const rotated=await h.work.api.recallAI('gpu');
assert.equal(rotated.lastReceipt.stateReused,true);assert.equal(rotated.resident.resident,false);
assert.equal(rotated.lastReceipt.readout.text,'0000000011111111');assert.equal(h.calls.filter(x=>x.action==='release').length,1);
h.options.lifetimeRemainingMs=600000;const uploaded=await h.work.api.recallAI('gpu');
assert.equal(uploaded.lastReceipt.stateReused,false);assert.equal(uploaded.lastReceipt.stateUploadCount,1);
assert.equal(uploaded.lastReceipt.reloadedAfterIdle,false);assert.equal(uploaded.resident.resident,true);
const resumed=await h.work.api.recallAI('gpu');assert.equal(resumed.lastReceipt.stateReused,true);assert.equal(resumed.lastReceipt.stateUploadCount,0);
assert.equal(resumed.responses,3);assert.equal(resumed.totalSweeps,12);
assert.deepEqual(h.work.api.aiModel().states.slice(0,256),learned.states.slice(0,256));
assert.deepEqual(h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload).resume),[false,true,false,true]);
assert.deepEqual(h.notices,[]);assert.equal(h.busy(),false);await h.work.api.cancelAI();
""")

    def test_service_waits_for_inputs_and_pause_preserves_learning(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('cpu');
h.work.api.startAI('cpu');await wait(()=>h.work.status().responses===1&&!h.work.status().running);
await new Promise(r=>setTimeout(r,35));assert.equal(h.work.status().responses,1);
h.work.api.submitAI('0011001100110001');await wait(()=>h.work.status().responses===2);
await h.work.api.pauseAI();const paused=h.work.api.aiModel();
assert.equal(h.work.status().service.running,false);assert.equal(h.work.status().trainedPatterns,3);
await new Promise(r=>setTimeout(r,20));assert.equal(h.work.status().responses,2);
h.work.api.startAI('cpu');await wait(()=>h.work.status().responses===3);await h.work.api.pauseAI();
assert.deepEqual(h.work.api.aiModel().states.slice(0,256),paused.states.slice(0,256));
assert.equal(h.live.at(-1),false);
""")

    def test_idle_lease_expiry_restores_verified_model_once_and_reports_upload(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('gpu');
const trained=h.work.api.aiModel();h.options.expire=true;
const recalled=await h.work.api.recallAI('gpu');
assert.equal(recalled.lastReceipt.readout.text,'0000000011111111');
assert.equal(recalled.lastReceipt.reloadedAfterIdle,true);
assert.equal(recalled.lastReceipt.stateUploadCount,1);
assert.equal(recalled.lastReceipt.stateReused,false);
assert.deepEqual(h.work.api.aiModel().states.slice(0,256),trained.states.slice(0,256));
const calls=h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload));
assert.deepEqual(calls.map(r=>r.resume),[false,true,false]);
assert.match(h.elements.get('ai-metrics').textContent,/återläst efter GPU-vila/);
""")

    def test_idle_expiry_is_inspected_before_admission_without_failed_start(self):
        self.run_js(r"""
const original=globalThis.performance;let clock=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>clock}});
try{
 const h=harness({idleTimeoutMs:60000});h.work.setVisible(true);await h.work.api.trainAI('gpu');
 const trained=h.work.api.aiModel();clock=61000;
 const recalled=await h.work.api.recallAI('gpu');
 assert.equal(recalled.lastReceipt.readout.text,'0000000011111111');
 assert.equal(recalled.lastReceipt.reloadedAfterIdle,true);
 assert.equal(recalled.lastReceipt.stateUploadCount,1);assert.equal(recalled.lastReceipt.stateReused,false);
 assert.deepEqual(h.work.api.aiModel().states.slice(0,256),trained.states.slice(0,256));
 assert.deepEqual(h.calls.filter(call=>call.action==='start').map(call=>JSON.parse(call.payload).resume),[false,false]);
 assert.equal(h.calls.filter(call=>call.action==='resident').length,1);
 assert.deepEqual(h.notices,[]);await h.work.api.cancelAI();
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:original});}
""")

    def test_cancel_during_residency_inspection_admits_no_new_recall(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('gpu');
const before=h.work.api.aiModel();let entered=false,unblock;
const gate=new Promise(resolve=>unblock=resolve);
h.options.beforeResident=async()=>{entered=true;await gate;};
const pending=h.work.api.recallAI('gpu');await wait(()=>entered);
await h.work.api.cancelAI();unblock();
assert.deepEqual(await pending,{status:'CANCELLED'});
assert.deepEqual(h.work.api.aiModel(),before);assert.equal(h.starts(),1);
assert.equal(h.work.status().resident.resident,false);assert.equal(h.busy(),false);
""")

    def test_hidden_cancel_discards_late_output_and_keeps_model(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.trainAI('cpu');const model=h.work.api.aiModel();
h.options.neverFinish=true;const pending=h.work.api.recallAI('gpu');h.work.setVisible(false);
assert.deepEqual(await pending,{status:'CANCELLED'});assert.deepEqual(h.work.api.aiModel(),model);
assert.equal(h.work.status().responses,0);assert.equal(h.busy(),false);
h.work.setVisible(true);assert.equal(h.work.status().trainedPatterns,3);
await h.work.api.resetAI();assert.equal(h.work.status().trainedPatterns,0);
assert.ok(h.work.api.aiModel().states.slice(0,256).every(v=>v===180));
""")

    def test_service_elapsed_is_frozen_on_cancel_and_repeated_pause(self):
        self.run_js(r"""
const original=globalThis.performance;let clock=100;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>clock}});
try{
 const h=harness();h.work.setVisible(true);await h.work.api.trainAI('cpu');
 h.work.api.startAI('cpu');await wait(()=>h.work.status().responses===1&&!h.work.status().running);
 clock=1100;assert.equal(h.work.status().service.elapsedMs,1000);
 await h.work.api.cancelAI();assert.equal(h.work.status().service.elapsedMs,1000);
 clock=2100;await h.work.api.pauseAI();assert.equal(h.work.status().service.elapsedMs,1000);
 clock=3100;h.work.api.startAI('cpu');await wait(()=>h.work.status().responses===2);
 clock=4100;await h.work.api.pauseAI();assert.equal(h.work.status().service.elapsedMs,1000);
 clock=5100;await h.work.api.pauseAI();assert.equal(h.work.status().service.elapsedMs,1000);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:original});}
""")

    def test_invalid_budget_untrained_or_bad_inputs_never_start_jobs(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);
assert.throws(()=>h.work.api.startAI('cpu'),/AI_NOT_TRAINED/);
await h.work.api.trainAI('cpu');h.set('ai-budget',0);
assert.throws(()=>h.work.api.startAI('cpu'),/AI_BUDGET_INVALID/);
h.set('ai-input','bad');await assert.rejects(h.work.api.recallAI('cpu'),/AI_PATTERN_INVALID/);
 h.set('ai-budget',10);assert.throws(()=>h.work.api.startAI('cpu'),/AI_PATTERN_INVALID/);
 assert.equal(h.work.status().service.running,false);assert.equal(h.live.includes(true),false);
assert.equal(h.busy(),false);assert.equal(h.starts(),0);
""")


if __name__=='__main__':unittest.main()
