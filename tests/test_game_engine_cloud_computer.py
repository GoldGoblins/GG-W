"""Bounded common runtime, with deterministic workbench and clock doubles.

No renderer, Main process, GPU, model storage or persistent fixtures are used.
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
import {createComputer} from './qml/components/engine/RelationCloudComputer.js';
const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve();};
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};}
function clock(){
 let time=0,next=0;const timers=new Map();
 return {now:()=>time,setTimer:(fn,delay)=>{const id=++next;timers.set(id,{fn,at:time+delay});return id;},
  clearTimer:id=>timers.delete(id),size:()=>timers.size,jump:ms=>{time+=ms;},
  async advance(ms){const end=time+ms;
   for(let guard=0;guard<10000;guard++){
    const first=[...timers].filter(([,v])=>v.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];
    if(!first){time=end;await flush();return;}
    time=first[1].at;timers.delete(first[0]);first[1].fn();await flush();
   }throw Error('UNBOUNDED_TEST_POLL');
  }};
}
function adapter(options={}){
 let state={running:false,working:false,completed:0,stopReason:null,lastError:options.lastError??null};
 const calls=[],end=deferred(),actionEnd=deferred();
 const a={engines:options.engines||['cpu','gpu'],count:()=>options.count??2048,
  prepare(value){calls.push(['prepare',value]);options.onPrepare?.();return options.prepare?.promise;},
  start(engine,value){calls.push(['start',engine,value]);state={...state,running:true,working:!!options.working};
   return options.long?end.promise:a.status();},
  pause(){calls.push(['pause']);if(options.pauseGate)return options.pauseGate.promise;
   if(!options.held){state.running=false;state.working=false;state.stopReason='PAUSED';end.resolve(a.status());}
   return a.status();},
  cancel(){calls.push(['cancel']);if(!options.cancelWorking){state.running=false;state.working=false;}
   if(options.cancelThrow)throw Error('TEST_CLEANUP_FAILED');
   return options.cancelGate?.promise;},
  status:()=>({...state}),isRunning:s=>s.running,isWorking:s=>s.working,
  progress:s=>({completed:s.completed}),
  ...(options.error?{error:s=>s.lastError}:{}),
  actions:{train(engine,value){calls.push(['train',engine,value]);state.working=true;return actionEnd.promise;}},
  finish(){state={...state,running:false,working:false,completed:state.completed+1,stopReason:'FINISHED'};end.resolve(a.status());},
  finishTrain(){state={...state,working:false,completed:state.completed+1};actionEnd.resolve(a.status());},
  swallow(error){state={...state,running:false,working:false,lastError:error};end.resolve(a.status());},
  setError:value=>{state.lastError=value;},
  fail:error=>end.reject(error),calls,options};return a;
}
function harness(adapters={rotor:adapter()}){
 const time=clock(),pins=[],changes=[];let active=true,busy=false;
 const computer=createComputer({tasks:adapters,isActive:()=>active,isBusy:()=>busy,
  pin:task=>pins.push(task),onChange:value=>changes.push(value),...time});
 return {computer,time,pins,changes,setActive:value=>active=value,setBusy:value=>busy=value};
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudComputerTests(unittest.TestCase):
    def run_js(self,body):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+body],cwd=ROOT,
                capture_output=True,text=True,encoding='utf-8',timeout=15,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_zero_budget_retains_one_owner_across_virtual_days_until_manual_pause(self):
        self.run_js(r"""
const a=adapter({long:true}),h=harness({rotor:a});h.computer.configure({budgetSeconds:0});
await h.computer.start();
for(let hour=0;hour<72;hour++){
 h.time.jump(3600000);h.computer.refresh();await flush();
 assert.equal(h.computer.status().active,true);assert.equal(h.time.size(),1);
 assert.equal(a.calls.filter(c=>c[0]==='start').length,1);
 assert.equal(a.calls.filter(c=>c[0]==='pause'||c[0]==='cancel').length,0);
}
assert.equal(h.computer.status().elapsedMs,72*3600000);
assert.deepEqual(a.calls.find(c=>c[0]==='start'),['start','cpu',{budgetSeconds:0}]);
const stopped=await h.computer.pause();assert.equal(stopped.stopReason,'PAUSED');
assert.equal(stopped.active,false);assert.equal(h.time.size(),0);assert.deepEqual(h.pins,['rotor',null]);
""")

    def test_zero_budget_keeps_async_prepare_and_waiting_service_until_explicit_cancel(self):
        self.run_js(r"""
const prep=deferred(),a=adapter({prepare:prep,long:true}),h=harness({language:a});
h.computer.configure({budgetSeconds:0});const pending=h.computer.start();await flush();
h.time.jump(12*3600000);h.computer.refresh();await flush();assert.equal(h.computer.status().phase,'starting');
assert.equal(a.calls.filter(c=>c[0]==='cancel').length,0);
prep.resolve();await pending;assert.equal(h.computer.status().working,false);
h.time.jump(12*3600000);h.computer.refresh();assert.equal(h.computer.status().active,true);
const result=await h.computer.cancel();assert.equal(result.stopReason,'CANCELLED');assert.equal(h.time.size(),0);
for(const budget of [-1,61,.5,Infinity,NaN,'0'])assert.throws(()=>h.computer.configure({budgetSeconds:budget}),/BUDGET_INVALID/);
""")

    def test_long_service_start_admits_without_awaiting_terminal_promise(self):
        self.run_js(r"""
const a=adapter({long:true}),h=harness({rotor:a});
a.options.onPrepare=()=>assert.equal(h.pins.at(-1),'rotor');
const started=await h.computer.start();
assert.equal(started.phase,'running');assert.equal(started.active,true);assert.equal(started.resolvedEngine,'cpu');
assert.equal(h.computer.owns('rotor'),true);assert.equal(h.time.size(),1);
a.finish();await flush();
assert.equal(h.computer.status().phase,'completed');assert.equal(h.computer.status().progress.completed,1);
assert.equal(h.computer.status().stopReason,'FINISHED');assert.deepEqual(h.pins,['rotor',null]);assert.equal(h.time.size(),0);
const retained=h.computer.status();a.options.count=9000;h.computer.refresh();
assert.deepEqual(h.computer.status(),retained);assert.equal(a.calls.filter(c=>c[0]==='start').length,1);
""")

    def test_immediate_start_pause_drains_and_retains_completed_progress(self):
        self.run_js(r"""
const gate=deferred(),a=adapter({working:true,pauseGate:gate}),h=harness({matrix:a});
await h.computer.start();let done=false;const paused=h.computer.pause().then(value=>{done=true;return value;});
await flush();assert.equal(done,false);assert.equal(h.computer.status().phase,'pausing');
a.finish();h.computer.refresh();await flush();assert.equal(done,false,'pause promise still owns drain');
gate.resolve();const result=await paused;
assert.equal(result.active,false);assert.equal(result.stopReason,'PAUSED');assert.equal(result.progress.completed,1);
assert.equal(h.time.size(),0);assert.equal(h.computer.owns('matrix'),false);
""")

    def test_auto_heuristic_and_unsupported_gpu_reject_before_pin_or_prepare(self):
        self.run_js(r"""
for(const [count,engine] of [[4096,'cpu'],[4097,'gpu']]){
 const a=adapter({count}),h=harness({rotor:a});assert.equal((await h.computer.start()).resolvedEngine,engine);await h.computer.cancel();
}
const a=adapter({engines:['cpu'],count:9000}),h=harness({language:a});
assert.equal((await h.computer.start()).resolvedEngine,'cpu');await h.computer.cancel();
h.computer.configure({engine:'gpu'});const calls=a.calls.length,pins=h.pins.length;
await assert.rejects(h.computer.start(),/ENGINE_UNSUPPORTED/);
assert.equal(h.computer.status().error,'COMPUTER_ENGINE_UNSUPPORTED');assert.equal(a.calls.length,calls);assert.equal(h.pins.length,pins);
assert.equal(h.time.size(),0);
""")

    def test_owner_locks_configuration_actions_and_external_busy(self):
        self.run_js(r"""
const a=adapter(),b=adapter(),h=harness({rotor:a,matrix:b});await h.computer.start();
assert.throws(()=>h.computer.configure({task:'matrix'}),/COMPUTER_BUSY/);
await assert.rejects(h.computer.start(),/COMPUTER_BUSY/);await assert.rejects(h.computer.perform('train'),/COMPUTER_BUSY/);
assert.equal(b.calls.length,0);await h.computer.cancel();h.computer.configure({task:'matrix',engine:'cpu',budgetSeconds:1});
h.setBusy(true);await assert.rejects(h.computer.start(),/COMPUTER_BUSY/);assert.equal(b.calls.length,0);
h.setBusy(false);h.setActive(false);await assert.rejects(h.computer.start(),/COMPUTER_INACTIVE/);
assert.equal(h.time.size(),0);
""")

    def test_async_prepare_is_pinned_cancelled_and_cannot_start_late(self):
        self.run_js(r"""
const prep=deferred(),a=adapter({prepare:prep}),h=harness({rotor:a});const start=h.computer.start();
await flush();assert.equal(h.computer.status().phase,'starting');assert.equal(h.pins.at(-1),'rotor');
const result=await h.computer.cancel();assert.equal(result.phase,'cancelled');assert.equal((await start).phase,'cancelled');
prep.resolve();await flush();assert.equal(a.calls.filter(c=>c[0]==='start').length,0);assert.equal(h.time.size(),0);
""")

    def test_hide_and_cancel_ignore_late_service_callbacks_and_do_not_overlap_cleanup(self):
        self.run_js(r"""
const cleanup=deferred(),a=adapter({long:true,cancelGate:cleanup}),b=adapter(),h=harness({rotor:a,matrix:b});
await h.computer.start();h.setActive(false);h.computer.refresh();await flush();
assert.equal(a.calls.filter(c=>c[0]==='cancel').length,1);assert.equal(h.computer.owns('rotor'),true);
assert.throws(()=>h.computer.configure({task:'matrix'}),/COMPUTER_BUSY/);
cleanup.resolve();await flush();assert.equal(h.computer.status().stopReason,'INACTIVE');assert.equal(h.time.size(),0);
h.setActive(true);h.computer.configure({task:'matrix'});await h.computer.start();
a.fail(Error('LATE_OLD_GPU_FAILURE'));await flush();assert.equal(h.computer.status().task,'matrix');assert.equal(h.computer.status().error,null);
assert.equal(h.computer.status().active,true);assert.equal(a.calls.filter(c=>c[0]==='cancel').length,1);await h.computer.cancel();
""")

    def test_finite_deadline_requests_pause_then_cancels_stuck_drain(self):
        self.run_js(r"""
const a=adapter({long:true,held:true,working:true}),h=harness({rotor:a});h.computer.configure({budgetSeconds:1});
await h.computer.start();await h.time.advance(1000);
assert.equal(a.calls.filter(c=>c[0]==='pause').length,1);assert.equal(h.computer.status().phase,'pausing');
await h.time.advance(5000);await flush();
assert.equal(a.calls.filter(c=>c[0]==='cancel').length,1);assert.equal(h.computer.status().phase,'error');
assert.equal(h.computer.status().stopReason,'DRAIN_TIMEOUT');assert.equal(h.time.size(),0);
""")

    def test_large_checkpoint_gets_a_bounded_drain_and_never_uses_an_unbounded_extension(self):
        self.run_js(r"""
const a=adapter({long:true,held:true,working:true});a.drainTimeoutMs=()=>60000;
const h=harness({geometric:a});h.computer.configure({budgetSeconds:0});await h.computer.start();
const paused=h.computer.pause();await h.time.advance(59000);
assert.equal(h.computer.status().phase,'pausing');assert.equal(a.calls.filter(c=>c[0]==='cancel').length,0);
a.finish();h.computer.refresh();await flush();assert.equal((await paused).stopReason,'PAUSED');
const stuck=adapter({long:true,held:true,working:true});stuck.drainTimeoutMs=()=>60000;
const other=harness({geometric:stuck});other.computer.configure({budgetSeconds:0});await other.computer.start();
const failed=other.computer.pause();await other.time.advance(60000);
assert.equal((await failed).stopReason,'DRAIN_TIMEOUT');assert.equal(stuck.calls.filter(c=>c[0]==='cancel').length,1);
const bad=adapter({long:true,working:true});bad.drainTimeoutMs=()=>Infinity;
const bounded=harness({geometric:bad});await bounded.computer.start();
assert.equal((await bounded.computer.pause()).error,'COMPUTER_DRAIN_BUDGET_INVALID');
""")

    def test_synchronous_cancel_keeps_owner_until_old_work_finally_finishes(self):
        self.run_js(r"""
const a=adapter({long:true,working:true,cancelWorking:true}),h=harness({language:a});await h.computer.start();
let done=false;const stopped=h.computer.cancel().then(value=>{done=true;return value;});await flush();
assert.equal(done,false);assert.equal(h.computer.owns('language'),true);assert.equal(h.pins.at(-1),'language');
await assert.rejects(h.computer.start(),/COMPUTER_BUSY/);
a.finish();await h.time.advance(100);assert.equal((await stopped).phase,'cancelled');
assert.equal(h.computer.owns('language'),false);assert.equal(h.pins.at(-1),null);assert.equal(h.time.size(),0);
""")

    def test_pending_prepare_and_cleanup_have_finite_deadlines_and_cleanup_retry_barrier(self):
        self.run_js(r"""
const prep=deferred(),cleanup=deferred(),a=adapter({prepare:prep,cancelGate:cleanup}),h=harness({rotor:a});
h.computer.configure({budgetSeconds:1});const started=h.computer.start();await flush();
await h.time.advance(1000);assert.equal(a.calls.filter(c=>c[0]==='cancel').length,1);
await h.time.advance(5000);assert.equal((await started).stopReason,'CLEANUP_TIMEOUT');assert.equal(h.time.size(),0);
assert.equal(h.computer.status().cleanupBlocked,true);assert.equal(h.computer.owns('rotor'),true);await assert.rejects(h.computer.start(),/COMPUTER_BUSY/);
cleanup.resolve();prep.resolve();await flush();assert.equal(h.computer.status().stopReason,'CLEANUP_TIMEOUT');
a.options.cancelGate=null;const result=await h.computer.cancel();assert.equal(result.phase,'cancelled');assert.equal(h.computer.owns('rotor'),false);
assert.equal(result.cleanupBlocked,false);
assert.deepEqual(h.pins,['rotor',null]);assert.equal(h.time.size(),0);
""")

    def test_swallowed_service_error_is_terminal_error_with_verified_cleanup(self):
        self.run_js(r"""
const a=adapter({error:true}),h=harness({matrix:a});await h.computer.start();
a.swallow('MATRIX_GPU_RESULT_UNVERIFIED');await h.time.advance(100);
assert.equal(h.computer.status().phase,'error');assert.equal(h.computer.status().error,'MATRIX_GPU_RESULT_UNVERIFIED');
assert.equal(h.computer.status().stopReason,'ERROR');assert.equal(a.calls.filter(c=>c[0]==='cancel').length,1);
assert.equal(h.pins.at(-1),null);assert.equal(h.time.size(),0);
""")

    def test_error_hook_ignores_baseline_until_clear_and_does_not_run_during_prepare(self):
        self.run_js(r"""
const prep=deferred(),a=adapter({error:true,lastError:'OLD_FAILURE',prepare:prep}),h=harness({matrix:a});
const pending=h.computer.start();await flush();h.computer.refresh();
assert.equal(a.calls.filter(c=>c[0]==='cancel').length,0);prep.resolve();await pending;
assert.equal(h.computer.status().active,true);assert.equal(h.computer.status().error,null);
a.setError(null);h.computer.refresh();a.swallow('OLD_FAILURE');await h.time.advance(100);
assert.equal(h.computer.status().phase,'error');assert.equal(h.computer.status().error,'OLD_FAILURE');assert.equal(h.time.size(),0);
""")

    def test_long_start_promise_rejection_is_observed_before_final_completion(self):
        self.run_js(r"""
const a=adapter({long:true}),h=harness({rotor:a});await h.computer.start();
// A workbench can publish its final idle status in finally before the returned
// service promise rejects. Completion must wait for that promise's outcome.
const original=a.status;a.status=()=>({...original(),running:false,working:false});h.computer.refresh();
assert.equal(h.computer.status().active,true);a.fail(Error('ROTOR_RESULT_MISMATCH'));await flush();
assert.equal(h.computer.status().phase,'error');assert.equal(h.computer.status().error,'ROTOR_RESULT_MISMATCH');assert.equal(h.time.size(),0);
""")

    def test_manual_train_uses_owner_budget_and_cannot_overlap_or_commit_after_cancel(self):
        self.run_js(r"""
const a=adapter(),h=harness({neural:a});h.computer.configure({engine:'gpu',budgetSeconds:3});
let done=false;const training=h.computer.perform('train').then(value=>{done=true;return value;});await flush();
assert.equal(done,false);assert.equal(h.computer.owns('neural'),true);assert.equal(h.computer.status().working,true);
assert.deepEqual(a.calls.find(c=>c[0]==='train'),['train','gpu',{budgetSeconds:3}]);
await assert.rejects(h.computer.start(),/COMPUTER_BUSY/);assert.equal(a.calls.filter(c=>c[0]==='start').length,0);
a.finishTrain();const trained=await training;assert.equal(trained.progress.completed,1);assert.equal(trained.phase,'completed');
const b=adapter(),second=harness({neural:b});const pending=second.computer.perform('train');await flush();
await second.computer.cancel();const retained=second.computer.status();assert.equal((await pending).phase,'cancelled');
b.finishTrain();await flush();assert.deepEqual(second.computer.status(),retained);assert.equal(second.time.size(),0);
""")

    def test_action_deadline_and_dispose_cancel_without_idle_heartbeat(self):
        self.run_js(r"""
const a=adapter(),h=harness({neural:a});h.computer.configure({budgetSeconds:1});const action=h.computer.perform('train');await flush();
await h.time.advance(1000);assert.equal((await action).stopReason,'BUDGET');assert.equal(a.calls.filter(c=>c[0]==='pause').length,0);
assert.equal(h.time.size(),0);const other=adapter(),second=harness({rotor:other});await second.computer.start();
assert.equal((await second.computer.dispose()).stopReason,'DISPOSED');assert.equal(second.time.size(),0);
await assert.rejects(second.computer.start(),/COMPUTER_DISPOSED/);assert.throws(()=>second.computer.configure({engine:'cpu'}),/COMPUTER_DISPOSED/);
""")

    def test_continuous_command_admits_one_owner_and_soft_pause_drains_it(self):
        self.run_js(r"""
const gate=deferred(),a=adapter({long:true,working:true,pauseGate:gate});
a.actions.doom=(engine,options)=>a.start(engine,options);a.continuousActions=['doom'];
const h=harness({geometric:a});h.computer.configure({budgetSeconds:0});
assert.equal((await h.computer.start('doom')).active,true);assert.deepEqual(h.pins,['geometric']);
// Internal work boundaries cannot finish the machine before its outer promise.
const original=a.status;a.status=()=>({...original(),working:false,running:false});
h.computer.refresh();await flush();assert.equal(h.computer.status().active,true);assert.equal(h.computer.owns('geometric'),true);
a.status=original;const paused=h.computer.pause();await flush();
assert.equal(a.calls.filter(c=>c[0]==='pause').length,1);assert.equal(a.calls.filter(c=>c[0]==='cancel').length,0);
a.finish();gate.resolve();assert.equal((await paused).stopReason,'PAUSED');assert.deepEqual(h.pins,['geometric',null]);
assert.equal(h.time.size(),0);
""")

    def test_continuous_command_never_launches_after_cancelled_prepare_or_unknown_action(self):
        self.run_js(r"""
const prep=deferred(),a=adapter({prepare:prep,long:true});a.actions.doom=(engine,options)=>a.start(engine,options);a.continuousActions=['doom'];
const h=harness({geometric:a});await assert.rejects(h.computer.start('unknown'),/ACTION_UNSUPPORTED/);assert.equal(h.pins.length,0);
const started=h.computer.start('doom');await flush();await h.computer.pause();prep.resolve();await started;await flush();
assert.equal(a.calls.filter(c=>c[0]==='start').length,0);assert.equal(h.computer.status().active,false);assert.equal(h.time.size(),0);
const invalid=adapter();invalid.continuousActions=['missing'];assert.throws(()=>harness({geometric:invalid}),/ADAPTER_INVALID/);
""")

    def test_continuous_command_keeps_original_budget_and_hide_cancellation(self):
        self.run_js(r"""
for(const hide of [false,true]){
 const a=adapter({long:true});a.actions.doom=(engine,options)=>a.start(engine,options);a.continuousActions=['doom'];
 const h=harness({geometric:a});h.computer.configure({budgetSeconds:1});await h.computer.start('doom');
 await h.time.advance(700);assert.equal(h.computer.status().active,true);
 if(hide){h.setActive(false);h.computer.refresh();await flush();assert.equal(h.computer.status().stopReason,'INACTIVE');}
 else {await h.time.advance(300);assert.equal(h.computer.status().stopReason,'BUDGET');assert.equal(a.calls.filter(c=>c[0]==='pause').length,1);}
 assert.equal(h.computer.status().active,false);assert.equal(h.time.size(),0);assert.equal(a.calls.filter(c=>c[0]==='start').length,1);
}
""")


if __name__=='__main__':
    unittest.main()
