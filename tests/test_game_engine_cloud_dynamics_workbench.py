"""Real dynamics controller/core in RAM; fake DOM and explicit transport doubles.

These are lifecycle and validation tests. The GPU transport double executes the
CPU reference to construct receipts; it is never evidence of GPU performance.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')

HARNESS=r"""
import assert from 'node:assert/strict';
import * as D from './qml/components/engine/RelationCloudDynamics.js';
import {createDynamicsWorkbench} from './qml/components/engine/RelationCloudDynamicsWorkbench.js';
async function until(predicate){
 const deadline=Date.now()+5000;
 while(!predicate()){if(Date.now()>deadline)throw Error('TEST_WAIT_TIMEOUT');await new Promise(r=>setTimeout(r,1));}
}
function harness(options={}){
 const defaults={'dynamics-mode':'logic','dynamics-a':'7','dynamics-b':'5',
  'dynamics-ticks':'2048','dynamics-angle':'1','dynamics-scale':'360','dynamics-noise':'0','dynamics-budget':'300'};
 const ids=[...Object.keys(defaults),'dynamics-run-cpu','dynamics-run-gpu','dynamics-step',
  'dynamics-compare','dynamics-reset','dynamics-cancel','dynamics-clear','dynamics-a-row',
  'dynamics-result','dynamics-state','dynamics-metrics','dynamics-start-cpu','dynamics-start-gpu',
  'dynamics-pause','dynamics-clock'];
 const elements=new Map(ids.map(id=>[id,{value:defaults[id]??'',textContent:'',disabled:false,hidden:false,
  listeners:{},addEventListener(type,fn){this.listeners[type]=fn;}}]));
 globalThis.document={getElementById:id=>elements.get(id)};
 let busy=false,active=true,pending=null,resident=null,lastGpuActivity=null;
 const frames=[],calls=[],notices=[],operations=[],activations=[],continuous=[],legacy={clouds:2,pointsPerCloud:8,bytes:[1,2,3]};
 const residency=()=>({status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0});
 const gpu=async(action,payload)=>{
  calls.push({action,payload});
  if(action==='release'||action==='cancel'){resident=null;return residency();}
  if(action==='resident'){
   if(options.beforeResident)await options.beforeResident();
   if(options.idleTimeoutMs&&lastGpuActivity!==null&&performance.now()-lastGpuActivity>=options.idleTimeoutMs)resident=null;
   const value=resident?{status:'RESIDENT',resident:true,gpuStateBytes:0,leaseRemainingMs:60000,
    ...(options.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:options.lifetimeRemainingMs})}:residency();
   if(options.evictAfterResident){options.evictAfterResident=false;resident=null;}
   return value;
  }
  if(options.unavailable)return {status:'UNAVAILABLE',error:'TEST_NO_GPU'};
  if(action==='start'){
   const request=JSON.parse(payload),stream=request.schema==='gg.cloud-gpu.dynamics-request.v2';
   const {resume,...raw}=request,core={...raw,schema:D.DYNAMICS_SCHEMA};
   if(stream&&resume&&(!resident||!resident.degrees.every((v,i)=>v===request.inputDegrees[i])))
    return {status:'ERROR',error:'GPU_DYNAMICS_STATE_LOST'};
   const run=D.evolve(core);
   const degrees=new Uint32Array(run.degrees),positions=new Float32Array(run.positions);
   if(options.corrupt==='degrees')degrees[1]=(degrees[1]+1)%360;
   if(options.corrupt==='positions')positions[3]+=.02;
   const configuration=Object.fromEntries(['mode','nodeCount','caseCount','groupCount','scale','stepDegrees','ticks'].map(k=>[k,request[k]]));
   configuration.count=degrees.length;
   const result={schema:'gg.cloud-gpu.dynamics-result.v1',status:'PASS',configuration,
    degrees:D.encodeDegrees(degrees),positions:D.encodeCoordinates(positions),
    backendVerified:true,backendMismatches:0,backendVerifyMs:2,
    dynamicsBuffersRetained:false,deviceReleased:true,buffersReleased:true,
    persistentSession:true,residentAfterJob:true,gpuStateBytes:0,
    explicitGpuBufferBytes:4096,gpuTimingResolved:false,
    timings:{gpuMs:.04,computeWallMs:.1,cpuReferenceMs:0}};
   if(stream){
    const previous=resume?resident:null;
    result.schema='gg.cloud-gpu.dynamics-result.v2';
    Object.assign(result,{dynamicsBuffersRetained:true,deviceReleased:false,buffersReleased:false,
     stateReused:resume,uploadCount:resume?0:7,cumulativeUploads:7,
     sessionRuns:previous?previous.sessionRuns+1:1,completedTicks:(previous?previous.completedTicks:0)+request.ticks,
     dynamicsResidentStateBytes:degrees.length*8,dynamicsAllocatedBytes:4096});
    Object.assign(result.timings,{adapterMs:0,allocationMs:0,compileMs:0,uploadMs:0});
    resident={degrees,sessionRuns:result.sessionRuns,completedTicks:result.completedTicks};lastGpuActivity=performance.now();
   }
   options.receipt?.(result,request);
   options.started?.(request,result);
   pending={status:'PASS',result,...(options.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:options.lifetimeRemainingMs})};return {status:'RUNNING'};
  }
  if(action==='status'){
   if(options.beforeStatus)await options.beforeStatus();
   return options.neverFinish?{status:'RUNNING'}:pending;
  }
  throw new Error('UNEXPECTED_TEST_ACTION_'+action);
 };
 const hooks={model:()=>legacy,time:()=>0,isActive:()=>active,isBusy:()=>busy,busy:value=>busy=value,
  continuous:value=>continuous.push(value),present:(frame,presentation)=>{
   frames.push(frame);
   options.present?.(frame,presentation);
   return {positions:options.observe?options.observe(frame):frame.positions};
  },clearView:()=>{calls.push({action:'clearView'});},gpu,
  notice:value=>notices.push(value),recordOperation:value=>operations.push(value),
  activateTool:value=>activations.push(value),...(options.readSharedDynamics?{readSharedDynamics:options.readSharedDynamics}:{})};
 const work=createDynamicsWorkbench(hooks);
 const set=(id,value,change=false)=>{
  elements.get(id).value=String(value);if(change)elements.get(id).listeners.change();
 };
 return {work,elements,frames,calls,notices,operations,activations,continuous,legacy,options,set,
  busy:()=>busy,setActive:value=>active=value,evict:()=>resident=null};
}
"""


@unittest.skipUnless(NODE,'Installed Node required for controller tests')
class RelationCloudDynamicsWorkbenchTests(unittest.TestCase):
    def run_js(self,body):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+body],cwd=PROJECT,
            capture_output=True,text=True,timeout=40,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_shared_tab_binding_is_read_only_and_cpu_step_uses_edited_angles(self):
        self.run_js(r"""
let reads=0,source=null;const flags=[];
const h=harness({readSharedDynamics:request=>{reads++;source=Uint32Array.from(request.inputDegrees,(_,i)=>(i*7+53)%360);return source;},present:(frame,options)=>flags.push(options.sharedCommit)});
h.work.setVisible(true);assert.deepEqual(flags,[false]);assert.equal(reads,0);
await h.work.api.stepDynamics();assert.equal(reads,1);assert.equal(flags.at(-1),true);
const frame=h.frames.at(-1),reference=D.evolve({...frame.request,ticks:1,inputDegrees:Array.from(source)});assert.deepEqual(frame.degrees,reference.degrees);
h.work.setVisible(true);assert.equal(flags.at(-1),false);
h.work.api.resetDynamics();assert.equal(flags.at(-1),true);
await h.work.cancel();
""")

    def test_explicit_cpu_ticks_and_geometry_readout_without_legacy_mutation(self):
        self.run_js(r"""
const h=harness(),before=JSON.stringify(h.legacy);
assert.equal(h.frames.length,0);assert.equal(h.work.status().hasState,false);
assert.equal(h.calls.length,0);h.work.setVisible(true);
assert.equal(h.frames.length,1);assert.equal(h.work.status().completedTicks,0);
assert.equal(h.work.status().lastReceipt.readout.value,null);
await h.work.stepCpu();
assert.equal(h.work.status().completedTicks,1);
const p=D.createLogicRequest(),one=D.evolve({...p.request,ticks:1});
assert.deepEqual(h.frames.at(-1).degrees,one.degrees);
await h.work.stepCpu();assert.equal(h.work.status().completedTicks,2);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...p.request,ticks:2}).degrees);
h.work.reset();assert.equal(h.work.status().completedTicks,0);
const done=await h.work.runCpu();assert.equal(done.lastReceipt.status,'PASS');
assert.equal(done.lastReceipt.readout.value,12);assert.equal(done.completedTicks,2048);
assert.deepEqual(h.frames.at(-1).positions,D.evolve(p.request).positions);
assert.equal(h.operations.at(-1).units,p.request.nodeCount*2048);
assert.equal(JSON.stringify(h.legacy),before);assert.equal(h.busy(),false);
assert.equal(h.elements.get('dynamics-run-cpu').disabled,false);
const leaked=h.work.status();leaked.lastReceipt.readout.values[0]=255;
assert.equal(h.work.status().lastReceipt.readout.values[0],12);
assert.ok(!('degrees' in done)&&!('positions' in done));
""")

    def test_observed_scene_geometry_is_the_readout_source(self):
        self.run_js(r"""
const h=harness({observe:frame=>{
 const positions=new Float32Array(frame.positions);
 if(frame.completedTicks>=2048){
  const index=frame.readout.outputIndices[0];positions[index*3]*=-1;positions[index*3+1]*=-1;
 }
 return positions;
}});h.work.setVisible(true);
const done=await h.work.runCpu();
assert.equal(done.lastReceipt.status,'READOUT_ERROR');
assert.equal(done.lastReceipt.readout.matches,false);
assert.equal(done.lastReceipt.readout.value,13);assert.equal(done.lastReceipt.readout.expected,12);
assert.deepEqual(h.frames.at(-1).positions,D.evolve(D.createLogicRequest().request).positions);
// Observer changes re-read the held world coordinates without executing motion.
const frames=h.frames.length;h.set('dynamics-noise','.01',true);
assert.equal(h.work.status().completedTicks,2048);assert.equal(h.frames.length,frames);
assert.equal(h.work.status().lastReceipt.status,'READOUT_ERROR');
""")

    def test_job_wall_time_includes_world_projection_and_observation(self):
        self.run_js(r"""
const original=globalThis.performance;let clock=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>clock}});
try{
 const h=harness({observe:frame=>{clock+=50;return frame.positions;}});
 h.work.setVisible(true);
 const done=await h.work.runCpu();
 assert.equal(done.lastReceipt.wallMs,50);
 assert.equal(done.lastReceipt.cpuMs,0);
 assert.equal(h.work.status().lastReceipt.wallMs,50);
 assert.match(h.elements.get('dynamics-metrics').textContent,/50\.000 ms/);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:original});}
""")

    def test_gpu_generic_receipt_and_independent_local_audit(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);
const done=await h.work.runGpu();assert.equal(done.lastReceipt.status,'PASS');
assert.equal(done.lastReceipt.readout.value,12);assert.ok(done.lastReceipt.frontendAuditMs>=0);
assert.equal(done.lastReceipt.backendAuditMs,2);assert.equal(done.lastReceipt.gpuMs,.04);
assert.equal(done.lastReceipt.cpuMs,null);assert.equal(done.resident.resident,true);
const request=JSON.parse(h.calls.find(x=>x.action==='start').payload);
assert.deepEqual(Object.keys(request).sort(),['schema','mode','nodeCount','caseCount','groupCount','scale',
 'stepDegrees','ticks','inputDegrees','rates','pinned','links','weights'].sort());
assert.equal('a' in request,false);assert.equal('answer' in request,false);
const frame=h.frames.at(-1),count=h.frames.length;
for(const bad of ['degrees','positions']){
 h.options.corrupt=bad;await assert.rejects(h.work.runGpu(),new RegExp('DYNAMICS_GPU_'+(bad==='degrees'?'DEGREE':'POSITION')+'_MISMATCH'));
 assert.equal(h.frames.length,count);assert.equal(h.frames.at(-1),frame);
 assert.equal(h.work.status().resident.resident,false);assert.equal(h.busy(),false);
}
assert.ok(h.calls.some(x=>x.action==='release'));
""")

    def test_gpu_receipt_config_and_release_flags_are_required(self):
        self.run_js(r"""
for(const tamper of [r=>r.configuration.ticks++,r=>r.backendVerified=false,r=>r.deviceReleased=false,
 r=>r.configuration.count++,r=>r.positions='AA==']){
 const h=harness({receipt:tamper});h.work.setVisible(true);const count=h.frames.length;
 await assert.rejects(h.work.runGpu(),/DYNAMICS_/);
 assert.equal(h.frames.length,count);assert.equal(h.busy(),false);
 assert.equal(h.work.status().completedTicks,0);assert.equal(h.work.status().resident.resident,false);
}
""")

    def test_field_compare_executes_both_rules_and_reports_only_scoped_times(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);
assert.equal(h.elements.get('dynamics-ticks').value,'128');
assert.equal(h.elements.get('dynamics-a-row').hidden,true);
const done=await h.work.api.compareDynamics();assert.equal(done.comparison.status,'PASS');
assert.equal(done.comparison.ratio,null);assert.equal(done.lastReceipt.readout,null);
assert.equal(done.completedTicks,128);
const requests=h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload));
assert.deepEqual(requests.map(r=>r.mode),['field-direct','field-grouped']);
assert.deepEqual(requests[0].inputDegrees,requests[1].inputDegrees);
assert.equal(done.comparison.equivalent,true);assert.ok(done.comparison.directJobMs>=0);
assert.ok(done.comparison.scope.includes('Ingen jämförelse'));
const frame=h.frames.at(-1);assert.deepEqual(frame.degrees,D.evolve(requests[0]).degrees);
assert.deepEqual(frame.positions,D.evolve(requests[1]).positions);
// Setting changes reset initial conditions and execute no steps.
h.set('dynamics-angle','2',true);assert.equal(h.work.status().completedTicks,0);
assert.equal(h.work.status().comparison,null);assert.equal(h.calls.filter(x=>x.action==='start').length,2);
""")

    def test_compare_preserves_selected_mode_and_single_step_continues_actual_state(self):
        self.run_js(r"""
for(const mode of ['field-direct','field-grouped']){
 const h=harness({receipt:(result,request)=>{
  const direct=request.mode==='field-direct';result.gpuTimingResolved=true;
  result.timings.gpuMs=direct?11:7;result.timings.computeWallMs=direct?13:9;
  result.backendVerifyMs=direct?17:19;result.explicitGpuBufferBytes=direct?21:23;
 }});
 h.work.setVisible(true);h.set('dynamics-mode',mode,true);h.set('dynamics-ticks','2',true);
 const compared=await h.work.api.compareDynamics();
 assert.equal(compared.mode,mode);assert.equal(compared.lastReceipt.mode,mode);
 assert.equal(compared.completedTicks,2);assert.equal(h.frames.at(-1).request.mode,mode);
 assert.equal(compared.lastReceipt.gpuMs,mode==='field-direct'?11:7);
 assert.equal(compared.lastReceipt.gpuSequenceWallMs,mode==='field-direct'?13:9);
 assert.equal(compared.lastReceipt.backendAuditMs,mode==='field-direct'?17:19);
 assert.equal(compared.lastReceipt.gpuBufferBytes,mode==='field-direct'?21:23);
 assert.equal(compared.lastReceipt.clientJobMs,mode==='field-direct'?
  compared.comparison.directJobMs:compared.comparison.groupedJobMs);
 assert.equal(compared.comparison.directGpuMs,11);assert.equal(compared.comparison.groupedGpuMs,7);
 assert.equal(compared.comparison.ratio,11/7);
 assert.match(h.elements.get('dynamics-result').textContent,/DIREKT \/ FÄLT/);
 const leaked=h.work.status();leaked.lastReceipt.comparison.ratio=0;
 assert.equal(h.work.status().lastReceipt.comparison.ratio,11/7);
 const initial=JSON.parse(h.calls.find(x=>x.action==='start').payload);
 const expected=D.evolve({...initial,mode,ticks:3});
 const stepped=await h.work.stepCpu();
 assert.equal(stepped.mode,mode);assert.equal(stepped.completedTicks,3);
 assert.deepEqual(h.frames.at(-1).degrees,expected.degrees);
 assert.deepEqual(h.frames.at(-1).positions,expected.positions);
 assert.equal(h.calls.filter(x=>x.action==='start').length,2);
 assert.equal(h.elements.get('dynamics-mode').value,mode);
 assert.doesNotMatch(h.elements.get('dynamics-result').textContent,/DIREKT \/ FÄLT/);
}
""")

    def test_cancel_hide_and_invalidate_keep_unexecuted_state_separate(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);const initial=h.frames.at(-1),count=h.frames.length;
const pending=h.work.runCpu();await h.work.cancel();
assert.deepEqual(await pending,{status:'CANCELLED'});assert.equal(h.frames.length,count);
assert.equal(h.frames.at(-1),initial);assert.equal(h.work.status().completedTicks,0);
assert.equal(h.busy(),false);assert.equal(h.elements.get('dynamics-cancel').disabled,true);
const gpu=h.work.runGpu();await h.work.setVisible(false);
assert.deepEqual(await gpu,{status:'CANCELLED'});assert.equal(h.frames.length,count);
assert.equal(h.work.status().visible,false);assert.equal(h.busy(),false);
h.work.setVisible(true);assert.equal(h.work.status().completedTicks,0);
await h.work.invalidate();assert.equal(h.work.status().hasState,false);
assert.equal(h.work.status().lastReceipt,null);assert.equal(h.busy(),false);
h.work.setVisible(true);assert.equal(h.work.status().hasState,true);assert.equal(h.work.status().completedTicks,0);
""")

    def test_unavailable_and_invalid_input_never_apply_fallback_or_start_native_job(self):
        self.run_js(r"""
const h=harness({unavailable:true});h.work.setVisible(true);const count=h.frames.length;
const done=await h.work.runGpu();assert.equal(done.status,'UNAVAILABLE');
assert.equal(h.frames.length,count);assert.equal(h.work.status().completedTicks,0);assert.equal(h.busy(),false);
h.set('dynamics-ticks','0');const starts=h.calls.filter(x=>x.action==='start').length;
await assert.rejects(h.work.runGpu(),/DYNAMICS_TICK_COUNT_INVALID/);
assert.equal(h.calls.filter(x=>x.action==='start').length,starts);assert.equal(h.busy(),false);
h.set('dynamics-mode','field-direct');h.legacy.clouds=9;h.legacy.pointsPerCloud=256;h.set('dynamics-ticks','4096');
await assert.rejects(h.work.api.compareDynamics(),/DYNAMICS_WORK_BUDGET_EXCEEDED/);
assert.equal(h.calls.filter(x=>x.action==='start').length,starts);assert.equal(h.busy(),false);
""")

    def test_continuous_cpu_keeps_state_and_pause_executes_no_extra_ticks(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);
h.set('dynamics-ticks','3');
const initial=h.frames.at(-1),count=h.frames.length;
assert.equal(h.work.status().continuous.running,false);
await new Promise(r=>setTimeout(r,20));assert.equal(h.frames.length,count);
const started=h.work.api.startContinuousCpu();
assert.equal(started.continuous.running,true);assert.equal(h.busy(),true);
for(const id of ['dynamics-mode','dynamics-run-cpu','dynamics-start-gpu','dynamics-budget'])
 assert.equal(h.elements.get(id).disabled,true);
const first=await h.work.api.pauseDynamics();
assert.equal(first.completedTicks,3);assert.equal(first.continuous.paused,true);
assert.equal(first.continuous.executedTicks,3);assert.equal(first.continuous.batches,1);
assert.equal(first.continuous.stopReason,'PAUSED');assert.equal(h.busy(),false);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:3}).degrees);
await new Promise(r=>setTimeout(r,20));assert.equal(h.work.status().completedTicks,3);
h.set('dynamics-ticks','5');h.work.api.startContinuousCpu();
const second=await h.work.api.pauseDynamics();
assert.equal(second.completedTicks,8);assert.equal(second.continuous.executedTicks,8);
assert.equal(second.continuous.batches,2);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:8}).degrees);
assert.deepEqual(h.continuous,[true,false,true,false]);assert.equal(h.calls.filter(x=>x.action==='start').length,0);
assert.equal(second.continuous.publishedStates,2);assert.ok(!('degrees' in second.continuous));
""")

    def test_continuous_gpu_uses_verified_residency_and_stops_on_admission_eviction(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);
h.set('dynamics-ticks','3');const initial=h.frames.at(-1);
h.work.api.startContinuousGpu();const first=await h.work.api.pauseDynamics();
assert.equal(first.completedTicks,3);assert.equal(first.lastReceipt.uploadCount,7);
assert.equal(first.lastReceipt.stateReused,false);assert.equal(first.lastReceipt.sessionRuns,1);
h.set('dynamics-ticks','5');h.work.api.startContinuousGpu();const second=await h.work.api.pauseDynamics();
assert.equal(second.completedTicks,8);assert.equal(second.lastReceipt.uploadCount,0);
assert.equal(second.lastReceipt.stateReused,true);assert.equal(second.lastReceipt.sessionRuns,2);
assert.equal(second.lastReceipt.gpuSessionTicks,8);assert.equal(second.lastReceipt.cumulativeUploads,7);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:8}).degrees);
const requests=h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload));
assert.deepEqual(requests.map(r=>[r.resume,r.ticks]),[[false,3],[true,5]]);
assert.deepEqual(requests[1].inputDegrees,Array.from(D.evolve({...initial.request,ticks:3}).degrees));
// A race after the read-only inspection is still an admission failure and
// must not retry or publish unverified state.
const count=h.frames.length;h.options.evictAfterResident=true;h.work.api.startContinuousGpu();
await until(()=>!h.work.status().continuous.running);
const failed=h.work.status();assert.equal(failed.completedTicks,8);assert.equal(h.frames.length,count);
assert.equal(failed.continuous.stopReason,'GPU_DYNAMICS_STATE_LOST');
assert.equal(h.calls.filter(x=>x.action==='start').length,3);assert.equal(h.busy(),false);
await h.work.cancel();
""")

    def test_continuous_gpu_inspects_expired_idle_lease_and_uploads_without_failed_start(self):
        self.run_js(r"""
const original=globalThis.performance;let clock=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>clock}});
try{
 const h=harness({idleTimeoutMs:60000});h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);
 h.set('dynamics-ticks','3');const initial=h.frames.at(-1);
 h.work.api.startContinuousGpu();await h.work.api.pauseDynamics();
 clock=61000;h.set('dynamics-ticks','5');h.work.api.startContinuousGpu();
 const done=await h.work.api.pauseDynamics();
 assert.equal(done.completedTicks,8);assert.equal(done.lastReceipt.stateReused,false);
 assert.equal(done.lastReceipt.uploadCount,7);assert.equal(done.lastReceipt.sessionRuns,1);
 assert.equal(done.continuous.stopReason,'PAUSED');
 assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:8}).degrees);
 const requests=h.calls.filter(call=>call.action==='start').map(call=>JSON.parse(call.payload));
 assert.deepEqual(requests.map(request=>request.resume),[false,false]);
 assert.equal(h.calls.filter(call=>call.action==='resident').length,1);
 assert.deepEqual(h.notices,[]);await h.work.cancel();
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:original});}
""")

    def test_continuous_cancel_during_residency_inspection_admits_no_new_program(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);h.set('dynamics-ticks','3');
h.work.api.startContinuousGpu();await h.work.api.pauseDynamics();
let entered=false,unblock;const gate=new Promise(resolve=>unblock=resolve);
h.options.beforeResident=async()=>{entered=true;await gate;};
const count=h.calls.filter(call=>call.action==='start').length;
h.work.api.startContinuousGpu();await until(()=>entered);
const cancelled=h.work.cancel();unblock();await cancelled;
await until(()=>!h.busy());
assert.equal(h.work.status().completedTicks,3);
assert.equal(h.calls.filter(call=>call.action==='start').length,count);
assert.equal(h.work.status().resident.resident,false);
""")

    def test_continuous_gpu_after_session_rotation_uploads_the_verified_head_once(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);h.set('dynamics-ticks','3');
const initial=h.frames.at(-1);h.work.api.startContinuousGpu();await h.work.api.pauseDynamics();
// Rotation follows a successful resumed block, so its receipt must still be
// audited against the preceding checkpoint before that native copy is dropped.
h.options.lifetimeRemainingMs=100000;h.set('dynamics-ticks','5');h.work.api.startContinuousGpu();
const rotated=await h.work.api.pauseDynamics();assert.equal(rotated.completedTicks,8);
assert.equal(rotated.lastReceipt.stateReused,true);assert.equal(rotated.lastReceipt.sessionRuns,2);assert.equal(rotated.resident.resident,false);
assert.equal(h.calls.filter(x=>x.action==='release').length,1);
h.options.lifetimeRemainingMs=600000;h.set('dynamics-ticks','7');h.work.api.startContinuousGpu();
const uploaded=await h.work.api.pauseDynamics();assert.equal(uploaded.completedTicks,15);assert.equal(uploaded.lastReceipt.stateReused,false);
assert.equal(uploaded.lastReceipt.uploadCount,7);assert.equal(uploaded.lastReceipt.sessionRuns,1);assert.equal(uploaded.lastReceipt.gpuSessionTicks,7);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:15}).degrees);
h.set('dynamics-ticks','9');h.work.api.startContinuousGpu();const resumed=await h.work.api.pauseDynamics();
assert.equal(resumed.completedTicks,24);assert.equal(resumed.lastReceipt.stateReused,true);assert.equal(resumed.lastReceipt.sessionRuns,2);
assert.equal(resumed.lastReceipt.gpuSessionTicks,16);assert.equal(resumed.lastReceipt.uploadCount,0);
assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:24}).degrees);
assert.deepEqual(h.calls.filter(x=>x.action==='start').map(x=>JSON.parse(x.payload).resume),[false,true,false,true]);
assert.deepEqual(h.notices,[]);assert.equal(h.busy(),false);await h.work.cancel();
""")

    def test_continuous_pause_waits_for_admitted_gpu_block_and_cancel_drops_late_state(self):
        self.run_js(r"""
for(const cancel of [false,true]){
 let unblock,entered=false;const gate=new Promise(r=>unblock=r);
 const h=harness({beforeStatus:async()=>{entered=true;await gate;}});
 h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);h.set('dynamics-ticks','3');
 const count=h.frames.length;h.work.api.startContinuousGpu();await until(()=>entered);
 const paused=h.work.api.pauseDynamics();
 assert.equal(h.work.status().continuous.pauseRequested,true);assert.equal(h.work.status().completedTicks,0);
 if(cancel)await h.work.cancel();
 unblock();const result=await paused;
 assert.equal(result.completedTicks,cancel?0:3);
 assert.equal(h.frames.length,count+(cancel?0:1));assert.equal(h.busy(),false);
 assert.equal(result.continuous.running,false);
 assert.equal(result.continuous.stopReason,cancel?'DYNAMICS_CANCELLED':'PAUSED');
 await h.work.cancel();
}
""")

    def test_continuous_time_budget_stops_between_finite_chunks(self):
        self.run_js(r"""
const original=globalThis.performance;let time=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>time}});
try{
 const h=harness({started:()=>time+=600});h.work.setVisible(true);
 h.set('dynamics-mode','field-grouped',true);h.set('dynamics-ticks','3');h.set('dynamics-budget','1');
 const initial=h.frames.at(-1);h.work.api.startContinuousGpu();await until(()=>!h.work.status().continuous.running);
 const done=h.work.status();assert.equal(done.continuous.stopReason,'BUDGET_COMPLETE');
 assert.equal(done.continuous.paused,false);assert.equal(done.continuous.executedTicks,6);
 assert.equal(done.completedTicks,6);assert.equal(done.continuous.batches,2);
 assert.equal(done.continuous.elapsedMs,1200);assert.equal(h.busy(),false);
 assert.deepEqual(h.frames.at(-1).degrees,D.evolve({...initial.request,ticks:6}).degrees);
 const requests=h.calls.filter(x=>x.action==='start').length;
 await new Promise(r=>setTimeout(r,30));assert.equal(h.calls.filter(x=>x.action==='start').length,requests);
 assert.equal(h.elements.get('dynamics-pause').disabled,true);
 await h.work.cancel();
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:original});}
""")

    def test_continuous_rejects_bad_receipts_and_explicit_reset_reinitializes_residency(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('dynamics-mode','field-grouped',true);h.set('dynamics-ticks','3');
h.work.api.startContinuousGpu();await h.work.api.pauseDynamics();
const initialCount=h.frames.length;h.options.receipt=(r,q)=>{if(q.resume)r.uploadCount=7;};
h.work.api.startContinuousGpu();await until(()=>!h.work.status().continuous.running);
assert.equal(h.work.status().continuous.stopReason,'DYNAMICS_GPU_RESIDENCY_UNVERIFIED');
assert.equal(h.frames.length,initialCount);assert.equal(h.work.status().completedTicks,3);
h.options.receipt=null;h.work.reset();assert.equal(h.work.status().completedTicks,0);
assert.equal(h.work.status().continuous.batches,0);
h.work.api.startContinuousGpu();const done=await h.work.api.pauseDynamics();
assert.equal(done.completedTicks,3);assert.equal(done.lastReceipt.stateReused,false);
assert.equal(done.lastReceipt.uploadCount,7);assert.equal(done.lastReceipt.sessionRuns,1);
await h.work.cancel();
""")


if __name__=='__main__':
    unittest.main()
