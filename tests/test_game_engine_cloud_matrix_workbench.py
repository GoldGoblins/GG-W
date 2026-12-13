"""Finite operator UI lifecycle. Transport doubles are not GPU measurements."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as M from './qml/components/engine/RelationCloudMatrix.js';
import {MAX_SCENE_TIME} from './qml/components/engine/RelationCloudMath.js';
import {createMatrixWorkbench} from './qml/components/engine/RelationCloudMatrixWorkbench.js';
const encode=values=>{const bytes=new Uint8Array(values.length*4),view=new DataView(bytes.buffer);
 values.forEach((v,i)=>view.setFloat32(i*4,v,true));return Buffer.from(bytes).toString('base64');};
function virtualTime(){
 const original={performance:globalThis.performance,setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout,
  setInterval:globalThis.setInterval,clearInterval:globalThis.clearInterval};
 let time=0,next=0;const timers=new Map();
 globalThis.performance={now:()=>time};
 const schedule=(fn,delay=0,repeat=false)=>{const id=++next;timers.set(id,{fn,due:time+delay,delay,repeat});return id;};
 globalThis.setTimeout=(fn,delay)=>schedule(fn,delay);globalThis.setInterval=(fn,delay)=>schedule(fn,delay,true);
 globalThis.clearTimeout=globalThis.clearInterval=id=>timers.delete(id);
 const settle=async()=>{for(let i=0;i<40;i++)await Promise.resolve();};
 return {timers,settle,advance:async ms=>{time+=ms;for(const [id,timer] of [...timers])if(timer.due<=time&&timers.has(id)){
   if(timer.repeat)timer.due=time+timer.delay;else timers.delete(id);timer.fn();}await settle();},restore:()=>Object.assign(globalThis,original)};
}
function harness(options={}){
 const defaults={'matrix-row':'0','matrix-column':'1','matrix-input':'ones','matrix-mode':options.geometry?'geometry32':'world3',
  'matrix-budget':'1','matrix-geometry-point':'0','matrix-clock-mode':options.clockMode||'steps','matrix-tempo':'1'};
 const ids=[...Object.keys(defaults),'matrix-state','matrix-summary','matrix-cell','matrix-query','matrix-cpu','matrix-gpu',
  'matrix-cancel','matrix-dense','matrix-result','matrix-metrics','matrix-recapture','matrix-rule','matrix-step','matrix-start-cpu','matrix-start-gpu',
  'matrix-pause','matrix-clock','matrix-geometry-controls','matrix-inspect','matrix-point-write','matrix-cloud-write','matrix-geometry-note'];
 for(const prefix of ['matrix-point','matrix-point-spin','matrix-cloud','matrix-cloud-angle','matrix-cloud-spin','matrix-cloud-orbit'])for(const axis of ['x','y','z'])ids.push(prefix+'-'+axis);
 function element(){return {value:'',textContent:'',disabled:false,max:'',listeners:{},addEventListener(k,v){this.listeners[k]=v;}};}
 const elements=new Map(ids.map(id=>[id,Object.assign(element(),{value:defaults[id]||''})]));
 globalThis.document={getElementById:id=>elements.get(id)};
 let busy=false,active=true,pending=null,captures=0,pendingReadyAt=0;
 const calls=[],notices=[],operations=[],highlight=[];
 let positions=new Float32Array([1,0,0,0,2,0,1,1,1]),stamp=2;
 let motionRunning=false,motionStart=0,motionBase=stamp,motionRate=1,motionBudget=1,motionTimer=null,motionFrames=0,motionReason=null;
 const motionStatus=()=>({running:motionRunning,time:stamp,rate:motionRate,budgetSeconds:motionBudget,samples:motionFrames,stopReason:motionReason});
 const motionElapsed=()=>motionBudget===0?Math.max(0,performance.now()-motionStart):Math.min(motionBudget*1000,Math.max(0,performance.now()-motionStart));
 function stopMotion(){if(motionRunning)stamp=motionBase+motionElapsed()*motionRate/1000;
  if(motionRunning&&!motionReason)motionReason='PAUSED';motionRunning=false;if(motionTimer!==null)clearInterval(motionTimer);motionTimer=null;return motionStatus();}
 const geometryCalls=[],continuous=[],spins=new Float32Array(8192*3),cloud={index:0,position:[2,0,0],orientation:[0,0,0],spin:[0,0,0],orbit:[0,0,0]};
 const inspect=index=>({index,point:{position:Array.from(positions.slice(index*3,index*3+3)),spin:Array.from(spins.slice(index*3,index*3+3))},cloud:{...cloud,position:[...cloud.position],orientation:[...cloud.orientation]},centerCloud:options.centerCloud??1,epoch:0});
 function featureValues(){
  const f=new Float32Array(positions.length/3*32);
  for(let i=0;i<positions.length/3;i++){
   for(let a=0;a<3;a++){f[i*32+a]=positions[i*3+a];f[i*32+3+a]=positions[i*3+a]/8;f[i*32+6+a]=spins[i*3+a]/32;f[i*32+9+a]=cloud.position[a]/8;}
   f[i*32+12]=1;f[i*32+16]=1;f[i*32+20]=1;
   f[i*32+24]=positions[i*3]**2;f[i*32+25]=positions[i*3+1]**2;f[i*32+26]=positions[i*3+2]**2;
  }return f;
 }
 const gpu=async(action,payload)=>{
  calls.push({action,payload});
  if(action==='release'||action==='cancel')return {status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
  if(options.unavailable)return {status:'UNAVAILABLE',error:'TEST_NO_GPU'};
  if(action==='start'){
   pendingReadyAt=performance.now()+(options.gpuDelayMs||0);
   const request=JSON.parse(payload),result=M.referenceMatrix(request),s=M.requestShape(request),output=Array.from(result.output);
   if(options.corrupt)output[0]+=100;
   pending={status:'PASS',result:{schema:request.schema.endsWith('.v2')?'gg.cloud-gpu.matrix-result.v2':'gg.cloud-gpu.matrix-result.v1',status:'PASS',count:s.count,channels:s.channels,
    output:encode(output),moments:Array.from(result.moments),deviceReleased:true,buffersReleased:true,
    backendVerified:!options.unverified,backendMismatches:0,matrixAllocatedBytes:200,backendVerifyMs:.2,
    timings:{computeWallMs:.1,gpuMs:null}}};
   if(options.invalidEncoding)pending.result.output='bad';
   return {status:'RUNNING'};
  }
  if(action==='status')return options.neverFinish||performance.now()<pendingReadyAt?{status:'RUNNING'}:pending;
  throw Error('TEST_ACTION_'+action);
 };
 const work=createMatrixWorkbench({capture:({mode})=>{captures++;return mode==='geometry32'?{positions,stamp,source:'Hierarkiskt testmoln',features:featureValues(),channels:32,interval:1/120,independentBits:null}:{positions,stamp,source:'Testmoln',independentBits:24};},
  isActive:()=>active,isBusy:()=>busy,busy:v=>busy=v,gpu,notice:v=>notices.push(v),recordOperation:v=>operations.push(v),
  highlight:v=>highlight.push(v),continuous:v=>continuous.push(v),geometry:(action,payload)=>{
   geometryCalls.push({action,payload});if(action==='mode')return payload.mode;
   if(action==='clock-status')return motionStatus();
   if(action==='clock-stop')return stopMotion();
   if(action==='clock-start'){
    if(options.clockStartError)throw Error('TEST_CLOCK_START_FAILED');
    stopMotion();motionReason=null;motionStart=performance.now();motionBase=stamp;motionRate=payload.rate;motionBudget=payload.budgetSeconds;
    if(stamp>=MAX_SCENE_TIME){motionReason='TIME_LIMIT';return motionStatus();}
    motionRunning=true;
    motionTimer=setInterval(()=>{
     const elapsed=motionElapsed();
     stamp=motionBase+elapsed*motionRate/1000;motionFrames++;
     if(options.timeLimitAfterFrame){stopMotion();stamp=MAX_SCENE_TIME;motionReason='TIME_LIMIT';}
     else if(motionBudget>0&&elapsed>=motionBudget*1000){motionReason='BUDGET_REACHED';stopMotion();}
    },1000/60);
    return motionStatus();
   }
   if(action==='inspect'){assert.ok(Number.isInteger(payload.index)&&payload.index>=0&&payload.index<positions.length/3);return inspect(payload.index);}
   if(action==='edit-point'){
    if(payload.position){assert.ok(payload.position.every(Number.isFinite)&&Math.hypot(...payload.position)<=1);positions.set(payload.position,payload.index*3);}
    if(payload.spin)spins.set(payload.spin,payload.index*3);return inspect(payload.index);
   }
   if(action==='edit-cloud'){for(const name of ['position','orientation','spin','orbit'])if(payload[name])cloud[name]=[...payload[name]];return inspect(0);}
   if(action==='advance'){if(options.advanceError)throw Error('TEST_ADVANCE_FAILED');stamp+=payload.dt;positions[2]+=payload.dt*.25;return {time:stamp};}
   throw Error('TEST_GEOMETRY_ACTION_'+action);
  }});
 return {work,elements,calls,notices,operations,highlight,options,busy:()=>busy,captures:()=>captures,
  set:(id,value)=>{elements.get(id).value=String(value);},setActive:v=>active=v,
  positions:value=>positions=value,stamp:value=>stamp=value,geometryCalls,continuous,motionFrames:()=>motionFrames};
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudMatrixWorkbenchTests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_explicit_capture_query_and_activation_do_no_background_work(self):
        self.run_js(r"""
const h=harness();assert.equal(h.captures(),0);h.work.setVisible(true);
assert.equal(h.captures(),0);assert.equal(h.calls.length,0);assert.equal(h.work.status().count,0);
h.work.api.captureMatrix();assert.equal(h.captures(),1);assert.equal(h.work.status().count,3);
const cell=h.work.api.queryMatrix(0,2);assert.equal(cell.value,1);assert.equal(cell.stamp,2);
assert.deepEqual(h.highlight,[[0,2]]);assert.equal(h.captures(),1);
assert.match(h.elements.get('matrix-summary').textContent,/9 härledda matrisvärden/);
assert.match(h.elements.get('matrix-summary').textContent,/Rang högst 3/);
assert.match(h.elements.get('matrix-summary').textContent,/Symbolkod: 24 bit/);
assert.equal(h.work.status().summary.symbolBits,24);
assert.ok(Math.abs(h.work.status().summary.symbolConfigurationLog10-24*Math.log10(2))<1e-12);
assert.equal(h.work.status().summary.rotorIndependentStateBits,undefined);
assert.equal(h.calls.length,0);await new Promise(r=>setTimeout(r,40));assert.equal(h.calls.length,0);
""")

    def test_cpu_uses_observed_positions_and_commits_complete_output(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.runMatrixCpu();
// Independent explicit dot-product matrix, multiplied by all-ones input.
assert.deepEqual(h.work.status().lastReceipt.sample,[2,6,6]);
assert.equal(h.work.status().lastReceipt.engine,'cpu');assert.equal(h.work.status().lastReceipt.maxAbsError,0);
assert.equal(h.work.status().lastReceipt.gpuMs,null);assert.equal(h.calls.length,0);assert.equal(h.busy(),false);
const copy=h.work.status();copy.lastReceipt.sample[0]=100;
assert.equal(h.work.status().lastReceipt.sample[0],2);assert.equal(h.operations.length,1);
h.positions(new Float32Array([0,1,0,0,2,0,1,1,1]));h.stamp(4);
await h.work.api.runMatrixCpu();assert.deepEqual(h.work.status().lastReceipt.sample,[4,8,6]);
assert.equal(h.work.status().capture.stamp,4);
h.set('matrix-input','alternating');await h.work.api.runMatrixCpu();
assert.deepEqual(h.work.status().lastReceipt.sample,[0,0,2]);
""")

    def test_gpu_requires_native_and_local_audits_and_preserves_previous_on_failure(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.runMatrixGpu();
const receipt=h.work.status().lastReceipt;assert.deepEqual(receipt.sample,[2,6,6]);
assert.equal(receipt.engine,'gpu');assert.equal(receipt.matrixAllocatedBytes,200);
const request=JSON.parse(h.calls.find(c=>c.action==='start').payload);
assert.deepEqual(Object.keys(request).sort(),['schema','positions','input'].sort());
h.options.corrupt=true;h.stamp(10);
await assert.rejects(h.work.api.runMatrixGpu(),/MATRIX_GPU_OUTPUT_MISMATCH/);
assert.deepEqual(h.work.status().lastReceipt,receipt);assert.equal(h.work.status().capture.stamp,2);
assert.equal(h.busy(),false);assert.equal(h.operations.length,1);
h.options.corrupt=false;h.options.unverified=true;
await assert.rejects(h.work.api.runMatrixGpu(),/MATRIX_GPU_RESULT_UNVERIFIED/);
assert.deepEqual(h.work.status().lastReceipt,receipt);
""")

    def test_hidden_cancel_discards_late_output(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.runMatrixCpu();
const receipt=h.work.status().lastReceipt;h.options.neverFinish=true;
const pending=h.work.api.runMatrixGpu();assert.equal(h.busy(),true);
h.work.setVisible(false);assert.deepEqual(await pending,{status:'CANCELLED'});
assert.deepEqual(h.work.status().lastReceipt,receipt);assert.equal(h.busy(),false);
assert.equal(h.calls.filter(c=>c.action==='cancel').length,1);
h.work.setVisible(true);assert.deepEqual(h.work.status().lastReceipt,receipt);
""")

    def test_dense_check_is_bounded_and_scope_is_explicit(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);
let r=h.work.api.compareMatrixDense();assert.equal(r.count,3);assert.equal(r.checkedEntries,9);
assert.equal(r.scope,'whole-captured-matrix');assert.equal(r.status,'PASS');
h.positions(Float32Array.from({length:2048*3},(_,i)=>(i%7)/8));h.work.api.captureMatrix();
r=h.work.api.compareMatrixDense();assert.equal(r.count,128);assert.equal(r.checkedEntries,16384);
assert.equal(r.scope,'first-128-submatrix');assert.equal(h.work.status().count,2048);
assert.match(h.elements.get('matrix-metrics').textContent,/128 × 128 delmatris/);
assert.equal(h.calls.length,0);assert.equal(h.work.status().lastReceipt,null);
""")

    def test_unavailable_encoding_and_shape_errors_do_not_create_cpu_results(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.options.unavailable=true;
await assert.rejects(h.work.api.runMatrixGpu(),/TEST_NO_GPU/);
assert.equal(h.work.status().lastReceipt,null);assert.equal(h.busy(),false);
h.options.unavailable=false;h.options.invalidEncoding=true;
await assert.rejects(h.work.api.runMatrixGpu(),/MATRIX_GPU_OUTPUT_ENCODING_INVALID/);
assert.equal(h.work.status().lastReceipt,null);
h.positions(new Float32Array(8193*3));assert.throws(()=>h.work.api.captureMatrix(),/MATRIX_CAPTURE_COUNT_INVALID/);
h.positions(new Float32Array([NaN,0,0]));assert.throws(()=>h.work.api.captureMatrix(),/MATRIX_/);
assert.equal(h.work.status().lastReceipt,null);
""")

    def test_recapture_labels_prior_verified_result_and_invalidate_releases_it(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.runMatrixCpu();
h.stamp(10);h.work.api.captureMatrix();
assert.match(h.elements.get('matrix-result').textContent,/tidigare kontrollerade ögonblicksbilden/);
assert.equal(h.work.status().lastReceipt.stamp,2);assert.equal(h.work.status().capture.stamp,10);
h.work.invalidate();assert.equal(h.work.status().count,0);assert.equal(h.work.status().lastReceipt,null);
assert.equal(h.calls.length,0);assert.equal(h.busy(),false);
""")

    def test_query_defaults_fit_smaller_captures_but_explicit_bad_indices_fail(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('matrix-column',256);
h.positions(new Float32Array([1,0,0]));
assert.deepEqual(h.work.api.queryMatrix(),{row:0,column:0,value:1,stamp:2});
assert.equal(h.elements.get('matrix-column').max,'0');
assert.throws(()=>h.work.api.queryMatrix(0,1),/MATRIX_COLUMN_INVALID/);
assert.equal(h.calls.length,0);
""")

    def test_recapture_clears_old_cell_and_labels_dense_snapshot_separately(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.runMatrixCpu();
h.work.api.queryMatrix(0,0);assert.match(h.elements.get('matrix-cell').textContent,/= 1\.00000000/);
h.positions(new Float32Array([2,0,0,0,2,0,1,1,1]));h.stamp(10);h.work.api.captureMatrix();
assert.doesNotMatch(h.elements.get('matrix-cell').textContent,/W\[/);
assert.equal(h.work.api.queryMatrix(0,0).value,4);
const check=h.work.api.compareMatrixDense();assert.equal(check.stamp,10);
assert.equal(h.work.status().lastReceipt.stamp,2);
assert.match(h.elements.get('matrix-metrics').textContent,/Kontrollens XYZ-bild: 10\.000 s/);
h.work.invalidate();assert.doesNotMatch(h.elements.get('matrix-cell').textContent,/W\[/);
assert.equal(h.calls.length,0);
""")

    def test_rich_channels_capture_gpu_and_dense_use_same_operator(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);assert.equal(h.work.status().mode,'geometry32');
h.work.api.captureMatrix();assert.equal(h.work.status().summary.rankUpperBound,3); // min(3 points,32 channels)
assert.equal(h.work.status().capture.interval,1/120);assert.equal(h.work.status().summary.symbolBits,null);
await h.work.api.runMatrixGpu();const receipt=h.work.status().lastReceipt;
assert.equal(receipt.channels,32);assert.equal(receipt.engine,'gpu');assert.equal(receipt.gpuMs,null);
const request=JSON.parse(h.calls.find(c=>c.action==='start').payload);
assert.equal(request.schema,'gg.cloud-gpu.matrix-request.v2');assert.equal(request.channels,32);
const f=M.featureArray(request),x=M.inputArray(request),dense=[];
for(let i=0;i<3;i++){let sum=0;for(let j=0;j<3;j++){let dot=0;for(let a=0;a<32;a++)dot+=f[i*32+a]*f[j*32+a];sum+=dot*x[j];}dense.push(Math.fround(sum));}
assert.deepEqual(receipt.sample,dense);const checked=h.work.api.compareMatrixDense();assert.equal(checked.channels,32);assert.equal(checked.status,'PASS');
assert.match(h.elements.get('matrix-summary').textContent,/32 relationskanaler/);
""")

    def test_same_positions_with_different_point_motion_change_rich_relations(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);h.work.api.captureMatrix();const initial=h.work.api.queryMatrix(0,0).value;
const inspected=h.work.api.inspectGeometry(0);assert.deepEqual(inspected.point.position,[1,0,0]);
h.work.api.editGeometryPoint(0,{spin:[1,2,3]});assert.equal(h.work.status().count,0);
h.work.api.captureMatrix();const changed=h.work.api.queryMatrix(0,0).value;assert.ok(changed>initial);
assert.deepEqual(h.work.api.inspectGeometry(0).point.position,[1,0,0]);
h.work.api.editGeometryPoint(0,{position:[.2,.3,.4]});assert.deepEqual(h.work.api.inspectGeometry(0).point.position.map(v=>+v.toFixed(5)),[.2,.3,.4]);
h.work.api.editGeometryCloud(0,{position:[3,2,1],orientation:[10,20,30],spin:[.1,.2,.3],orbit:[.2,.1,.3]});
assert.deepEqual(h.work.api.inspectGeometry(0).cloud.orientation,[10,20,30]);
assert.throws(()=>h.work.api.editGeometryPoint(0,{index:2}),/MATRIX_GEOMETRY_CHANGES_INVALID/);
assert.throws(()=>h.work.api.editGeometryPoint(0,{position:[2,0,0]}));
""")

    def test_mode_change_clears_capture_even_after_dom_changes_first(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.work.api.captureMatrix();assert.equal(h.work.status().count,3);
h.set('matrix-mode','geometry32');h.elements.get('matrix-mode').listeners.change();
assert.equal(h.work.status().mode,'geometry32');assert.equal(h.work.status().count,0);
assert.equal(h.geometryCalls.findLast(call=>call.action==='mode').payload.mode,'geometry32');
await h.work.api.runMatrixCpu();assert.equal(h.work.status().lastReceipt.channels,32);
h.work.api.setMatrixMode('world3');await h.work.api.runMatrixCpu();assert.equal(h.work.status().lastReceipt.channels,3);
assert.throws(()=>h.work.api.setMatrixMode('free'),/MATRIX_MODE_INVALID/);
""")

    def test_single_motion_step_advances_geometry_before_calculation(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);
h.work.api.advanceGeometry(.5);assert.equal(h.geometryCalls.findLast(call=>call.action==='advance').payload.dt,.5);assert.equal(h.work.status().computer.steps,1);
await h.work.api.stepMatrixComputer('cpu');const s=h.work.status();
assert.ok(Math.abs(s.lastReceipt.stamp-(2+.5+1/60))<1e-12);assert.equal(s.lastReceipt.channels,32);assert.equal(s.computer.steps,2);
assert.equal(h.calls.length,0);assert.throws(()=>h.work.api.advanceGeometry(0),/MATRIX_GEOMETRY_DT_INVALID/);
assert.throws(()=>h.work.api.advanceGeometry(2),/MATRIX_GEOMETRY_DT_INVALID/);
""")

    def test_finite_cpu_clock_pauses_and_restarts_without_idle_jobs(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);const started=h.work.api.startMatrixComputer('cpu');assert.equal(started.computer.running,true);
assert.throws(()=>h.work.api.editGeometryPoint(0,{spin:[0,0,1]}),/MATRIX_WORK_ALREADY_RUNNING/);
await new Promise(r=>setTimeout(r,55));const paused=await h.work.api.pauseMatrixComputer();
assert.equal(paused.computer.running,false);assert.ok(paused.computer.steps>=2);assert.equal(paused.computer.steps,paused.computer.batches);
const count=paused.computer.batches,elapsed=paused.computer.elapsedMs;await new Promise(r=>setTimeout(r,40));
assert.equal(h.work.status().computer.batches,count);assert.equal(h.work.status().computer.elapsedMs,elapsed);
h.work.api.startMatrixComputer('cpu');await new Promise(r=>setTimeout(r,22));await h.work.api.pauseMatrixComputer();
assert.ok(h.work.status().computer.batches>count);assert.equal(h.calls.length,0);assert.equal(h.continuous.at(-1),false);
""")

    def test_gpu_pause_finishes_admitted_job_but_hidden_cancel_drops_late_output(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);h.work.api.startMatrixComputer('gpu');
await new Promise(r=>setTimeout(r,3));assert.equal(h.busy(),true);
await h.work.api.pauseMatrixComputer();const paused=h.work.status();assert.equal(paused.computer.steps,1);assert.equal(paused.computer.batches,1);
assert.equal(h.calls.filter(c=>c.action==='start').length,1);const receipt=paused.lastReceipt;
h.options.neverFinish=true;h.work.api.startMatrixComputer('gpu');await new Promise(r=>setTimeout(r,3));
h.work.setVisible(false);await h.work.cancel();assert.equal(h.busy(),false);assert.equal(h.work.status().computer.running,false);
assert.deepEqual(h.work.status().lastReceipt,receipt);const starts=h.calls.filter(c=>c.action==='start').length;
await new Promise(r=>setTimeout(r,40));assert.equal(h.calls.filter(c=>c.action==='start').length,starts);
assert.equal(h.continuous.at(-1),false);
""")

    def test_clock_budget_and_synchronous_advance_error_stop_cleanly(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);
for(const budget of ['', ' ', -1, 61, .5]){h.set('matrix-budget',budget);assert.throws(()=>h.work.api.startMatrixComputer('cpu'),/MATRIX_CLOCK_BUDGET_INVALID/);}
h.set('matrix-budget',1);h.options.advanceError=true;h.work.api.startMatrixComputer('cpu');
await new Promise(r=>setTimeout(r,10));assert.equal(h.work.status().computer.running,false);assert.equal(h.busy(),false);
assert.equal(h.work.status().computer.stopReason,'TEST_ADVANCE_FAILED');h.options.advanceError=false;
h.work.api.startMatrixComputer('cpu');await new Promise(r=>setTimeout(r,1070));const stopped=h.work.status();
assert.equal(stopped.computer.running,false);assert.equal(stopped.computer.stopReason,'DRIFTBUDGET NÅDD');
assert.equal(stopped.computer.steps,stopped.computer.batches);assert.ok(stopped.computer.elapsedMs>=1000);
const count=stopped.computer.batches;await new Promise(r=>setTimeout(r,25));assert.equal(h.work.status().computer.batches,count);
""")

    def test_zero_budget_steps_and_realtime_pass_prior_time_caps_and_cancel_cleanly(self):
        self.run_js(r"""
const clock=virtualTime();try{
 const until=async test=>{for(let i=0;i<100&&!test();i++)await clock.advance(0);assert.ok(test(),'virtual jobs must make bounded progress');};
 const finish=async pending=>{let done=false;pending.finally(()=>done=true);await until(()=>done);return pending;};
 for(const clockMode of ['steps','realtime']){
  const h=harness({geometry:true,clockMode});h.work.setVisible(true);h.set('matrix-budget',0);
  const started=h.work.api.startMatrixComputer('cpu');assert.equal(started.computer.budgetSeconds,0);await until(()=>h.work.status().computer.batches>0);
  const first=h.work.status().computer.batches;
  await clock.advance(3601000);await until(()=>h.work.status().computer.batches>first);
  const live=h.work.status();assert.equal(live.computer.running,true);assert.ok(live.computer.batches>first);assert.ok(live.computer.elapsedMs>3600000);
  assert.match(h.elements.get('matrix-clock').textContent,/utan tidsgräns/);
  if(clockMode==='realtime')assert.equal(h.geometryCalls.find(v=>v.action==='clock-start').payload.budgetSeconds,0);
  // Only the event-loop yield (and realtime sampling interval) remains; no service deadline.
  assert.ok(clock.timers.size<3);const paused=await finish(h.work.api.pauseMatrixComputer());assert.equal(paused.computer.running,false);
  assert.equal(clock.timers.size,0);const count=paused.computer.batches;await clock.advance(3601000);assert.equal(h.work.status().computer.batches,count);
  h.work.api.startMatrixComputer('cpu');await clock.settle();await finish(h.work.api.cancelMatrix());
  assert.equal(h.work.status().computer.running,false);assert.equal(h.busy(),false);assert.equal(clock.timers.size,0);assert.equal(h.continuous.at(-1),false);
 }
}finally{clock.restore();}
""")

    def test_cloud_xyz_spin_and_orbit_controls_edit_same_model_and_fix_center(self):
        self.run_js(r"""
const h=harness({geometry:true});h.work.setVisible(true);h.work.api.inspectGeometry(0);
for(const [prefix,values] of [['matrix-cloud-spin',[.1,.2,.3]],['matrix-cloud-orbit',[-.2,.3,.1]]]){
 ['x','y','z'].forEach((axis,i)=>h.set(prefix+'-'+axis,values[i]));
}
h.elements.get('matrix-cloud-write').listeners.click();assert.equal(h.notices.length,0);
const edit=h.geometryCalls.findLast(call=>call.action==='edit-cloud');
assert.deepEqual(edit.payload,{index:0,position:[2,0,0],orientation:[0,0,0],spin:[.1,.2,.3],orbit:[-.2,.3,.1]});
const inspection=h.work.api.inspectGeometry(0);assert.deepEqual(inspection.cloud.spin,[.1,.2,.3]);assert.deepEqual(inspection.cloud.orbit,[-.2,.3,.1]);
assert.equal(h.elements.get('matrix-cloud-orbit-x').value,'-0.2');
const center=harness({geometry:true,centerCloud:0});center.work.setVisible(true);center.work.api.inspectGeometry(0);
for(const axis of ['x','y','z']){
 assert.equal(center.elements.get('matrix-cloud-'+axis).disabled,true);
 assert.equal(center.elements.get('matrix-cloud-orbit-'+axis).disabled,true);
 assert.equal(center.elements.get('matrix-cloud-spin-'+axis).disabled,false);
}
""")

    def test_realtime_motion_runs_while_one_gpu_job_waits_and_pause_freezes_it(self):
        self.run_js(r"""
const h=harness({geometry:true,clockMode:'realtime',gpuDelayMs:140});h.work.setVisible(true);h.set('matrix-tempo',2);
const started=h.work.api.startMatrixComputer('gpu');assert.equal(started.computer.clockMode,'realtime');
assert.equal(h.elements.get('matrix-tempo').disabled,true);
await new Promise(r=>setTimeout(r,65));const live=h.work.status();
assert.ok(live.computer.simulationTime>2.08,live.computer.simulationTime);assert.ok(h.motionFrames()>=2);
assert.equal(live.computer.steps,0);assert.equal(live.computer.batches,0);
assert.equal(h.calls.filter(c=>c.action==='start').length,1);assert.equal(h.geometryCalls.filter(c=>c.action==='advance').length,0);
const pending=h.work.api.pauseMatrixComputer(),frozen=h.work.status().computer.simulationTime;
const paused=await pending;assert.equal(paused.computer.batches,1);assert.equal(paused.computer.steps,0);
assert.equal(paused.computer.motionRunning,false);assert.equal(paused.computer.simulationTime,frozen);
assert.equal(paused.lastReceipt.stamp,2);assert.ok(paused.lastReceipt.cpuMs<paused.lastReceipt.wallMs/2);
assert.match(h.elements.get('matrix-result').textContent,/resultatet avser fångsten ovan/);
const frames=h.motionFrames();await new Promise(r=>setTimeout(r,40));
assert.equal(h.motionFrames(),frames);assert.equal(h.work.status().computer.simulationTime,frozen);
assert.equal(h.calls.filter(c=>c.action==='start').length,1);assert.equal(h.continuous.at(-1),false);
""")

    def test_realtime_cpu_has_independent_job_counter_and_resume_rate_baseline(self):
        self.run_js(r"""
const h=harness({geometry:true,clockMode:'realtime'});h.work.setVisible(true);h.work.api.startMatrixComputer('cpu');
await new Promise(r=>setTimeout(r,70));const paused=await h.work.api.pauseMatrixComputer();
assert.ok(paused.computer.batches>=2);assert.equal(paused.computer.steps,0);
assert.ok(paused.computer.simulationTime>2.03);assert.ok(paused.computer.jobsPerSecond>0);
assert.match(h.elements.get('matrix-clock').textContent,/verifierade matrisjobb/);
assert.match(h.elements.get('matrix-clock').textContent,/REALTID/);
const before=paused.computer.batches;const restart=h.work.api.startMatrixComputer('cpu');
assert.equal(restart.computer.jobsPerSecond,0);await new Promise(r=>setTimeout(r,20));await h.work.api.pauseMatrixComputer();
assert.ok(h.work.status().computer.batches>before);assert.equal(h.calls.length,0);
assert.equal(h.geometryCalls.filter(c=>c.action==='clock-start').length,2);
assert.equal(h.geometryCalls.filter(c=>c.action==='advance').length,0);
""")

    def test_realtime_hidden_cancel_stops_motion_and_drops_admitted_result(self):
        self.run_js(r"""
const h=harness({geometry:true,clockMode:'realtime',neverFinish:true});h.work.setVisible(true);
h.work.api.startMatrixComputer('gpu');await new Promise(r=>setTimeout(r,40));
assert.equal(h.work.status().computer.motionRunning,true);h.work.setVisible(false);await h.work.cancel();
const stopped=h.work.status();assert.equal(stopped.computer.running,false);assert.equal(stopped.computer.motionRunning,false);
assert.equal(stopped.computer.batches,0);assert.equal(stopped.lastReceipt,null);
const time=stopped.computer.simulationTime,frames=h.motionFrames(),starts=h.calls.filter(c=>c.action==='start').length;
await new Promise(r=>setTimeout(r,45));assert.equal(h.work.status().computer.simulationTime,time);assert.equal(h.motionFrames(),frames);
assert.equal(h.calls.filter(c=>c.action==='start').length,starts);assert.equal(h.busy(),false);
""")

    def test_realtime_budget_and_start_validation_leave_no_active_clock(self):
        self.run_js(r"""
const h=harness({geometry:true,clockMode:'realtime'});h.work.setVisible(true);h.set('matrix-tempo',0);
assert.throws(()=>h.work.api.startMatrixComputer('cpu'),/MATRIX_TEMPO_INVALID/);
assert.equal(h.geometryCalls.filter(c=>c.action==='clock-start').length,0);
h.set('matrix-tempo',3);h.options.clockStartError=true;
assert.throws(()=>h.work.api.startMatrixComputer('cpu'),/TEST_CLOCK_START_FAILED/);
assert.equal(h.work.status().computer.running,false);assert.equal(h.work.status().computer.motionRunning,false);
h.options.clockStartError=false;h.work.api.startMatrixComputer('cpu');await new Promise(r=>setTimeout(r,1080));
const stopped=h.work.status();assert.equal(stopped.computer.running,false);assert.equal(stopped.computer.motionRunning,false);
assert.equal(stopped.computer.stopReason,'DRIFTBUDGET NÅDD');assert.equal(stopped.computer.steps,0);
assert.ok(Math.abs(stopped.computer.simulationTime-5)<.05,stopped.computer.simulationTime);
const count=stopped.computer.batches;await new Promise(r=>setTimeout(r,30));assert.equal(h.work.status().computer.batches,count);
""")

    def test_realtime_geometry_time_limit_stops_admission_before_wall_budget(self):
        self.run_js(r"""
const endpoint=harness({geometry:true,clockMode:'realtime'});endpoint.work.setVisible(true);endpoint.stamp(MAX_SCENE_TIME);
const stopped=endpoint.work.api.startMatrixComputer('gpu');assert.equal(stopped.computer.running,false);
assert.equal(stopped.computer.stopReason,'TIME_LIMIT');assert.equal(endpoint.calls.length,0);assert.equal(endpoint.captures(),0);
const h=harness({geometry:true,clockMode:'realtime',timeLimitAfterFrame:true});h.work.setVisible(true);h.work.api.startMatrixComputer('cpu');
await new Promise(r=>setTimeout(r,65));const capped=h.work.status();assert.equal(capped.computer.running,false);
assert.equal(capped.computer.stopReason,'TIME_LIMIT');assert.equal(capped.computer.simulationTime,MAX_SCENE_TIME);
const count=capped.computer.batches;await new Promise(r=>setTimeout(r,35));assert.equal(h.work.status().computer.batches,count);
assert.ok(capped.computer.elapsedMs<500);assert.equal(h.continuous.at(-1),false);
""")

    def test_manual_step_after_realtime_reports_current_time_instead_of_old_snapshot(self):
        self.run_js(r"""
const h=harness({geometry:true,clockMode:'realtime'});h.work.setVisible(true);h.work.api.startMatrixComputer('cpu');
await new Promise(r=>setTimeout(r,25));await h.work.api.pauseMatrixComputer();const before=h.work.status().computer.simulationTime;
h.set('matrix-clock-mode','steps');h.elements.get('matrix-clock-mode').listeners.change();
h.work.api.advanceGeometry(.5);const after=h.work.status();
assert.equal(after.computer.clockMode,'steps');assert.ok(Math.abs(after.computer.simulationTime-(before+.5))<1e-12);
assert.equal(after.computer.motionRunning,false);assert.equal(after.computer.steps,1);
await h.work.api.runMatrixCpu();assert.equal(h.work.status().lastReceipt.stamp,after.computer.simulationTime);
assert.equal(h.geometryCalls.filter(c=>c.action==='clock-start').length,1);
""")


if __name__=='__main__':unittest.main()
