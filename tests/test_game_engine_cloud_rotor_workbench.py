"""Async rotor workbench integration with actual canonical geometry/codecs.

GPU replies below are a CPU-built transport double, never GPU evidence. No
renderer, screenshots, model files or persistent test fixtures are created.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as R from './qml/components/engine/RelationCloudRotor.js';
import * as C from './qml/components/engine/RelationCloudRotorGeometry.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel} from './qml/components/engine/RelationCloudMath.js';
import {createRotorWorkbench} from './qml/components/engine/RelationCloudRotorWorkbench.js';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function until(test,message='TEST_WAIT_TIMEOUT'){
 const stop=Date.now()+4000;while(!test()){if(Date.now()>stop)throw Error(message);await sleep(1);}
}
function deferred(){let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};}
function virtualTime(){
 const original={performance:globalThis.performance,setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout};
 let time=0,next=0;const timers=new Map();
 globalThis.performance={now:()=>time};
 globalThis.setTimeout=(fn,delay=0)=>{const id=++next;timers.set(id,{fn,due:time+delay});return id;};
 globalThis.clearTimeout=id=>timers.delete(id);
 const settle=async()=>{for(let i=0;i<30;i++)await Promise.resolve();};
 return {timers,settle,advance:async ms=>{time+=ms;for(const [id,timer] of [...timers])if(timer.due<=time&&timers.delete(id))timer.fn();await settle();},
  restore:()=>Object.assign(globalThis,original)};
}
function geometry(clouds=3,pointsPerCloud=8){
 const state=G.createGeometry(createModel({clouds,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true});
 state.pointSpin.fill(0);state.cloudSpin.fill(0);state.cloudOrbit.fill(0);return state;
}
function harness(options={}){
 const defaults={'rotor-bits':'8','rotor-noise':'0','rotor-program':'SHIFT 0 7\nADD 0 1 -2\nOBSERVE\nCSWAP 2 0 1','rotor-ticks':'2','rotor-budget':'1'};
 const ids=[...Object.keys(defaults),'rotor-capture','rotor-read','rotor-cpu','rotor-gpu','rotor-inverse','rotor-compare','rotor-start','rotor-pause','rotor-cancel','rotor-release','rotor-state','rotor-codebook','rotor-result','rotor-metrics','rotor-service'];
 const elements=new Map(ids.map(id=>[id,{value:defaults[id]??'',textContent:'',disabled:false,listeners:{},addEventListener(kind,fn){this.listeners[kind]=fn;},click(){if(!this.disabled)this.listeners.click?.();}}]));
 globalThis.document={getElementById:id=>elements.get(id)||null};
 let source=geometry(),revision=0,busy=false,active=true,pending=null,gpuResident=false,residentWords=null;
 const publications=[],calls=[],starts=[],notices=[],operations=[],live=[],motion=[],changes=[];
 const snapshot=()=>({...G.observeGeometry(source,0),revision});
 const words=bits=>C.read(snapshot(),{bits}).words;
 function publish(phaseWords,layout,settings){
  assert.equal(settings.revision,revision,'publication must carry its captured revision');
  const original=JSON.stringify(source),s=snapshot(),projected=C.roundTrip(phaseWords,layout,s.pose,settings.bits,{noise:settings.noise});
  assert.deepEqual(projected.words,phaseWords,'publish audits actual Float32 world decoding');
  if(!(projected.diagnostics.minMargin>=4))throw Error('ROTOR_PUBLISH_MARGIN_TOO_LOW');
  const local=C.projectLocal(phaseWords,layout,settings.bits);
  for(let i=0;i<source.count;i++)assert.ok(Math.hypot(...local.subarray(i*3,i*3+3))<=1+2e-7);
  assert.equal(JSON.stringify(source),original,'validation must not partially write the installation');
  source.localPositions.set(local);source.pointSpin.fill(0);revision++;
  publications.push({words:phaseWords.slice(),revision,settings:{...settings}});
  return {diagnostics:projected.diagnostics,revision};
 }
 const idle=()=>({status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0});
 const gpu=async(action,payload)=>{
  calls.push(action);
  if(action==='release'||action==='cancel'){gpuResident=false;residentWords=null;return idle();}
  if(action==='resident')return gpuResident?{status:'RESIDENT',resident:true,gpuStateBytes:residentWords.byteLength,leaseRemainingMs:60000}:idle();
  if(action==='start'){
   const q=JSON.parse(payload),input=R.decodeWords(q.words,q.clouds*q.pointsPerCloud,q.bits);starts.push(q);
   if(q.resume)assert.deepEqual(input,residentWords,'resume must use the exact native checkpoint');
   if(options.unavailable)return {status:'UNAVAILABLE',error:'TEST_NO_GPU'};
   const result=R.execute(q),out=result.words.slice();if(options.corrupt)out[0]^=1;
   pending={status:'PASS',result:{schema:'gg.cloud-gpu.rotor-result.v1',words:R.encodeWords(out),observations:result.observations.map(R.encodeWords),stats:result.stats,
    persistentSession:true,residentAfterProgram:true,gpuStateBytes:out.byteLength,stateReused:q.resume,stateUploadCount:q.resume?0:1,
    explicitGpuBufferBytes:out.byteLength+256,computeDispatchCount:1,timings:{gpuMs:.1,backendAuditMs:.2}}};
   residentWords=out;gpuResident=true;return {status:'RUNNING'};
  }
  if(action==='status'){if(options.gate)await options.gate.promise;return pending;}
  throw Error('UNEXPECTED_TEST_GPU_ACTION_'+action);
 };
 const work=createRotorWorkbench({capture:snapshot,publish,gpu,isActive:()=>active,isBusy:()=>busy,busy:value=>busy=value,
  notice:value=>notices.push(value),recordOperation:value=>operations.push(value),continuous:value=>live.push(value),
  motion:(...args)=>motion.push(args),changed:value=>changes.push(value)});
 const set=(id,value)=>{elements.get(id).value=String(value);};
 const setWords=(phaseWords,bits)=>{
  const value=C.capture(snapshot(),{bits}),local=C.projectLocal(phaseWords,value.layout,bits);source.localPositions.set(local);source.pointSpin.fill(0);revision++;
 };
 return {work,elements,set,words,snapshot,publish,publications,calls,starts,notices,operations,live,motion,changes,
  busy:()=>busy,revision:()=>revision,touch:()=>revision++,setActive:value=>active=value,
  source:()=>source,setWords,replaceTopology:(c,p)=>{source=geometry(c,p);revision++;},resident:()=>gpuResident};
}
function programRequest(h,words,mode='contracted'){
 const s=h.snapshot(),status=h.work.status();return {schema:R.ROTOR_SCHEMA,clouds:s.clouds,pointsPerCloud:s.pointsPerCloud,bits:status.bits,
  ticks:h.elements.get('rotor-ticks').value,mode,program:R.parseProgram(h.elements.get('rotor-program').value,s.clouds),words:R.encodeWords(words),resume:false};
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRotorWorkbenchTests(unittest.TestCase):
    def run_js(self,body):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+body],cwd=ROOT,
                capture_output=True,text=True,encoding='utf-8',timeout=25,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_button_handlers_accept_sync_results_and_report_action_errors(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);
h.elements.get('rotor-read').click();assert.deepEqual(h.notices,['ROTOR_CAPTURE_REQUIRED']);h.notices.length=0;
h.elements.get('rotor-capture').click();assert.equal(h.work.status().bound,true);assert.equal(h.publications.length,1);assert.deepEqual(h.notices,[]);
const captured=h.words(8);h.elements.get('rotor-read').click();assert.equal(h.work.status().lastReceipt.kind,'read');assert.deepEqual(h.words(8),captured);assert.equal(h.publications.length,1);assert.deepEqual(h.notices,[]);
h.set('rotor-program','SHIFT 0 1');h.set('rotor-ticks','1');const loop=h.work.api.startRotor('cpu');
await until(()=>h.work.status().service.blocks>=1&&!h.work.status().running);assert.equal(h.elements.get('rotor-pause').disabled,false);
h.elements.get('rotor-pause').click();const paused=await loop;assert.equal(paused.service.running,false);assert.equal(paused.service.stopReason,'PAUSAD');assert.deepEqual(h.notices,[]);
const count=h.publications.length;await sleep(80);assert.equal(h.publications.length,count);assert.equal(h.live.at(-1),false);assert.equal(h.motion.at(-1)[0],'stop');
h.set('rotor-program','INVALID');h.elements.get('rotor-cpu').click();await until(()=>h.notices.length>0);
assert.deepEqual(h.notices,['ROTOR_OPERATION_UNSUPPORTED']);assert.equal(h.busy(),false);await h.work.api.cancelRotor();
""")

    def test_capture_read_execute_inverse_and_comparison_use_actual_shared_points(self):
        self.run_js(r"""
const h=harness();assert.equal(h.work.status().bound,false);assert.equal(h.publications.length,0);h.work.setVisible(true);assert.equal(h.publications.length,0);
assert.throws(()=>h.work.api.readRotor(),/CAPTURE_REQUIRED/);h.work.api.captureRotor();assert.equal(h.publications.length,1);
const initial=h.words(8),read=h.work.api.readRotor();assert.deepEqual(read.words,Array.from(initial));assert.equal(h.publications.length,1);
const expected=R.execute(programRequest(h,initial));const run=await h.work.api.runRotor('cpu');
assert.equal(run.running,false);assert.equal(h.busy(),false);assert.equal(run.lastReceipt.status,'PASS');assert.deepEqual(h.words(8),expected.words);assert.equal(h.publications.length,2);
const inverse=await h.work.api.inverseRotor();assert.equal(inverse.running,false);assert.deepEqual(h.words(8),initial);
const saved=JSON.stringify(h.source()),revision=h.revision(),publications=h.publications.length,comparison=await h.work.api.compareRotor();
assert.equal(comparison.running,false);assert.equal(comparison.lastReceipt.comparison.exclusiveGeometrySpeedup,false);assert.equal(h.revision(),revision);assert.equal(h.publications.length,publications);assert.equal(JSON.stringify(h.source()),saved);
// Change real positions without replacing the bound register, then prove the
// next calculation consumes those positions rather than retained capture words.
const external=h.words(8);external[0]=(external[0]+37)&255;h.setWords(external,8);
const changed=R.execute(programRequest(h,external));await h.work.api.runRotor('cpu');assert.deepEqual(h.words(8),changed.words);
assert.equal(h.starts.length,0);await h.work.api.cancelRotor();
""")

    def test_noise_and_ambiguous_decoding_fail_before_any_publication(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.set('rotor-bits','16');h.set('rotor-noise','.05');
const original=JSON.stringify(h.source());assert.throws(()=>h.work.api.captureRotor(),/MARGIN|SAFE_BITS/);assert.equal(h.work.status().bound,false);assert.equal(h.publications.length,0);assert.equal(JSON.stringify(h.source()),original);
h.set('rotor-bits','auto');h.set('rotor-noise','0');h.work.api.captureRotor();assert.ok([4,6,8,10,12,14,16].includes(h.work.status().bits));
const bits=h.work.status().bits,M=2**bits,angle=(2+.5)*2*Math.PI/M;h.source().localPositions.set([.5*Math.cos(angle),.5*Math.sin(angle),0],0);h.touch();
const before=JSON.stringify(h.source()),publications=h.publications.length;
assert.throws(()=>h.work.api.readRotor(),/MARGIN|UNSAFE|UNSETTLED|AMBIGUOUS/);
await assert.rejects(h.work.api.runRotor('cpu'),/MARGIN|UNSAFE|UNSETTLED|AMBIGUOUS/);
assert.equal(h.publications.length,publications);assert.equal(JSON.stringify(h.source()),before);assert.equal(h.busy(),false);await h.work.api.cancelRotor();
""")

    def test_gpu_transport_double_resumes_and_releases_without_extra_publication(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.work.api.captureRotor();
const first=R.execute(programRequest(h,h.words(8)));const a=await h.work.api.runRotor('gpu');assert.equal(a.running,false);assert.deepEqual(h.words(8),first.words);assert.equal(h.starts[0].resume,false);
const second=R.execute(programRequest(h,h.words(8)));const b=await h.work.api.runRotor('gpu');assert.equal(b.lastReceipt.stateUploadCount,0);assert.equal(h.starts[1].resume,true);assert.deepEqual(h.words(8),second.words);
const publications=h.publications.length,revision=h.revision();await h.work.api.releaseRotor();assert.equal(h.resident(),false);assert.equal(h.work.status().gpuResidentExpected,false);assert.equal(h.publications.length,publications);assert.equal(h.revision(),revision);
const corrupt=harness({corrupt:true});corrupt.work.setVisible(true);corrupt.work.api.captureRotor();const captured=JSON.stringify(corrupt.source());
await assert.rejects(corrupt.work.api.runRotor('gpu'),/RESULT_MISMATCH/);assert.equal(corrupt.publications.length,1);assert.equal(JSON.stringify(corrupt.source()),captured);assert.equal(corrupt.busy(),false);await corrupt.work.api.cancelRotor();
""")

    def test_revision_change_rejects_completed_gpu_and_cpu_results(self):
        self.run_js(r"""
const gate=deferred(),h=harness({gate});h.work.setVisible(true);h.work.api.captureRotor();
const source=JSON.stringify(h.source()),p=h.work.api.runRotor('gpu');await until(()=>h.starts.length===1);h.touch();gate.resolve();
await assert.rejects(p,/SHARED_STATE_CHANGED/);assert.equal(h.publications.length,1);assert.equal(JSON.stringify(h.source()),source);assert.equal(h.busy(),false);await h.work.api.cancelRotor();
const cpu=harness();cpu.work.setVisible(true);cpu.work.api.captureRotor();cpu.set('rotor-program','ADD 0 1 1\nADD 1 2 -1');cpu.set('rotor-ticks','128');
const before=JSON.stringify(cpu.source()),job=cpu.work.api.runRotor('cpu');queueMicrotask(()=>cpu.touch());
await assert.rejects(job,/SHARED_STATE_CHANGED/);assert.equal(cpu.publications.length,1);assert.equal(JSON.stringify(cpu.source()),before);assert.equal(cpu.busy(),false);await cpu.work.api.cancelRotor();
""")

    def test_hide_and_cancel_have_no_late_commit_or_hidden_continuous_motion(self):
        self.run_js(r"""
const gate=deferred(),h=harness({gate});h.work.setVisible(true);h.work.api.captureRotor();const original=JSON.stringify(h.source()),pending=h.work.api.runRotor('gpu');
await until(()=>h.starts.length===1);h.work.setVisible(false);gate.resolve();await assert.rejects(pending,/CANCELLED/);await sleep(60);
assert.equal(h.publications.length,1);assert.equal(JSON.stringify(h.source()),original);assert.equal(h.work.status().visible,false);assert.equal(h.work.status().running,false);assert.equal(h.busy(),false);
const service=harness();service.work.setVisible(true);service.work.api.captureRotor();service.set('rotor-program','SHIFT 0 1');service.set('rotor-ticks','1');
const loop=service.work.api.startRotor('cpu');await until(()=>service.work.status().service.blocks>=1&&!service.work.status().running);
await service.work.api.cancelRotor();await loop.catch(error=>assert.match(error.message,/CANCELLED/));const count=service.publications.length;await sleep(80);
assert.equal(service.publications.length,count);assert.equal(service.work.status().service.running,false);assert.equal(service.busy(),false);
assert.equal(service.live.at(-1),false);assert.equal(service.motion.at(-1)[0],'stop');
""")

    def test_bounded_service_pause_and_budget_finalize_returned_state(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.work.api.captureRotor();h.set('rotor-program','SHIFT 0 1');h.set('rotor-ticks','1');
const loop=h.work.api.startRotor('cpu');await until(()=>h.work.status().service.blocks>=2);h.work.api.pauseRotor();const paused=await loop;
assert.equal(paused.running,false);assert.equal(paused.service.running,false);assert.equal(paused.service.stopReason,'PAUSAD');assert.ok(paused.service.blocks>=2&&paused.service.blocks<=3);
const count=h.publications.length;await sleep(80);assert.equal(h.publications.length,count);assert.equal(h.live.at(-1),false);assert.equal(h.motion.at(-1)[0],'stop');assert.equal(h.busy(),false);
for(const budget of ['', ' ', '-1', '61', '.5']){h.set('rotor-budget',budget);await assert.rejects(h.work.api.startRotor('cpu'),/SERVICE_BUDGET/);}
h.set('rotor-budget','1');const finished=await h.work.api.startRotor('cpu');assert.equal(finished.service.running,false);assert.equal(finished.service.stopReason,'BUDGET NÅDD');assert.ok(finished.service.blocks>0&&finished.service.blocks<=128);assert.equal(h.busy(),false);await h.work.api.cancelRotor();
""")

    def test_zero_budget_passes_time_and_block_caps_and_pause_cancel_clear_waits(self):
        self.run_js(r"""
const clock=virtualTime();try{
 const h=harness();h.work.setVisible(true);h.work.api.captureRotor();h.set('rotor-program','SHIFT 0 1\nOBSERVE');h.set('rotor-ticks','1');h.set('rotor-budget','0');
 const initial=h.words(8),layoutBytes=h.work.status().codecLayoutBytes,loop=h.work.api.startRotor('cpu');await clock.settle();
 for(let i=0;i<132;i++)await clock.advance(31000);
 const live=h.work.status();assert.equal(live.service.running,true);assert.ok(live.service.blocks>128);assert.ok(live.service.elapsedMs>3600000);
 assert.match(h.elements.get('rotor-service').textContent,/utan tidsgräns/);assert.equal(h.motion[0][1].budgetSeconds,0);
 assert.equal(live.codecLayoutBytes,layoutBytes);assert.equal(live.lastReceipt.stats.materializedSnapshots,1);
 const req=programRequest(h,initial),expected=R.execute({...req,program:req.program.filter(op=>op.op!=='OBSERVE'),ticks:String(live.service.blocks)});assert.deepEqual(h.words(8),expected.words);
 h.work.api.pauseRotor();const paused=await loop;assert.equal(paused.service.stopReason,'PAUSAD');assert.equal(clock.timers.size,0);
 const count=h.publications.length;await clock.advance(4000000);assert.equal(h.publications.length,count);
 const cancelled=h.work.api.startRotor('cpu');await clock.settle();await h.work.api.cancelRotor();await cancelled;
 assert.equal(h.work.status().service.stopReason,'AVBRUTEN');assert.equal(clock.timers.size,0);assert.equal(h.busy(),false);
 // A positive budget still has the original independent 128-block bound.
 h.set('rotor-budget','60');const finite=h.work.api.startRotor('cpu');await clock.settle();
 for(let i=0;i<128;i++)await clock.advance(50);
 const capped=await finite;assert.equal(capped.service.blocks,128);assert.equal(capped.service.stopReason,'BLOCKGRÄNS');assert.equal(clock.timers.size,0);
}finally{clock.restore();}
""")

    def test_topology_change_and_cancellation_during_chunked_cpu_work_fail_closed(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.work.api.captureRotor();h.replaceTopology(4,8);const changed=JSON.stringify(h.source());
assert.throws(()=>h.work.api.readRotor(),/TOPOLOGY_CHANGED/);await assert.rejects(h.work.api.runRotor('cpu'),/TOPOLOGY_CHANGED/);assert.equal(h.publications.length,1);assert.equal(JSON.stringify(h.source()),changed);
const cpu=harness();cpu.work.setVisible(true);cpu.work.api.captureRotor();cpu.set('rotor-program','ADD 0 1 1\nADD 1 2 -1');cpu.set('rotor-ticks','4096');
const initial=JSON.stringify(cpu.source()),running=cpu.work.api.runRotor('cpu');cpu.work.setVisible(false);await assert.rejects(running,/CANCELLED/);await sleep(20);
assert.equal(cpu.publications.length,1);assert.equal(JSON.stringify(cpu.source()),initial);assert.equal(cpu.busy(),false);assert.equal(cpu.work.status().running,false);await cpu.work.api.cancelRotor();
""")


if __name__=='__main__':
    unittest.main()
