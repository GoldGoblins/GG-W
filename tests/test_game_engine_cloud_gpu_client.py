"""Finite GPU client protocol checks using independent words and fake clocks.

Installed Node executes the real browser module. No GPU, profile or provider
is started, and no test fixture files are retained.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
MODULE = PROJECT / 'qml/components/engine/RelationCloudGPUClient.js'
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual GPU client module checks')
class RelationCloudGpuClientTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const source=readFileSync(process.argv[1],'utf8');
const G=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
""" + body
        result = subprocess.run(
            [NODE, '--input-type=module', '-e', script, str(MODULE)], cwd=PROJECT,
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_explicit_little_endian_word_codec_and_strict_response_bounds(self):
        result = self.run_js("""
const literal=new Uint32Array([0x01020304,0x89abcdef,0,0xffffffff]);
const wire=G.encodeWords(literal);
const cloud=new Uint32Array([0,1,255,16383]);
assert.deepEqual(Array.from(G.decodeWords(G.encodeWords(cloud),4,16383)),Array.from(cloud));
assert.throws(()=>G.decodeWords(G.encodeWords(new Uint32Array([256])),1,255),/CODEBOOK/);
for(const bad of ['', 'AAAA', 'AAAAAA==\\n', 'AAAAAA=', '!!!!AAAA', 'AAAAAB=='])
  assert.throws(()=>G.decodeWords(bad,1,255));
for(const count of [0,-1,1.5,8193,NaN])assert.throws(()=>G.decodeWords('AAAAAA==',count,255));
assert.throws(()=>G.encodeWords(new Uint16Array([1])));
assert.throws(()=>G.encodeWords(new Uint32Array(8193)));
for(const mask of [NaN,undefined,-1,1.5,Infinity,0,14,16,0xffffffff])
  assert.throws(()=>G.decodeWords('AAAAAA==',1,mask));
console.log(JSON.stringify({wire}));
""")
        self.assertEqual(base64.b64decode(result['wire']),
                         bytes.fromhex('04030201efcdab8900000000ffffffff'))

    def test_hash_batch_protocol_preserves_exact_bytes_and_zero_state_runtime_residency(self):
        self.run_js("""
const bytes=Uint8Array.from([0,255,1,128]),request=G.hashRequest([new Uint8Array(),bytes]);
assert.deepEqual(request,{schema:'gg.cloud-gpu.hash-request.v1',messages:['','AP8BgA==']});
assert.deepEqual(Array.from(bytes),[0,255,1,128]);
for(const bad of [[],new Array(18).fill(bytes),[new Uint32Array(2)],[new Uint8Array(131073)],new Array(5).fill(new Uint8Array(131072))])
 assert.throws(()=>G.hashRequest(bad));
let releases=0;
const client=G.createGpuClient({call:async action=>{
 if(action==='start')return{status:'PASS',result:{persistentSession:true,residentAfterJob:true,gpuStateBytes:0}};
 if(action==='release'){releases++;return{status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};}
 throw Error('unexpected');
}});
await client.run(request);assert.equal(client.residency().resident,true);
assert.equal(client.residency().gpuStateBytes,0);await client.release();assert.equal(releases,1);
""")

    def test_program_normalization_and_inverse_restore_independent_registers(self):
        self.run_js("""
const raw=[{operation:'ADD',source:0,target:1,ignored:'metadata'},
 {operation:'XOR',source:1,target:2},{operation:'SUB',source:2,target:0}];
const original=JSON.stringify(raw), program=G.normalizeProgram(raw,3);
assert.deepEqual(program[0],{operation:'ADD',source:0,target:1});
const inverse=G.inverseProgram(program);
assert.deepEqual(inverse,[{operation:'ADD',source:2,target:0},
 {operation:'XOR',source:1,target:2},{operation:'SUB',source:0,target:1}]);
const words=new Uint32Array([0,255,7,128,255,1,13,64,3,200,0,255]), before=words.slice();
function native(steps) {for(const step of steps)for(let j=0;j<4;j++) {
 const a=step.source*4+j,b=step.target*4+j;
 words[b]=step.operation==='ADD'?(words[b]+words[a])&255:
   step.operation==='SUB'?(words[b]-words[a])&255:words[b]^words[a];
}}
native(program);assert.notDeepEqual(words,before);native(inverse);assert.deepEqual(words,before);
assert.equal(JSON.stringify(raw),original);
for(const steps of [[],new Array(65).fill(program[0]),[{operation:'AND',source:0,target:1}],
 [{operation:'ADD',source:0,target:0}],[{operation:'ADD',source:-1,target:1}],
 [{operation:'ADD',source:0,target:3}],[{operation:'ADD',source:0.5,target:1}]])
 assert.throws(()=>G.normalizeProgram(steps,3));
for(const clouds of [0,17,1.5,NaN,undefined])assert.throws(()=>G.normalizeProgram(program,clouds));
""")

    def test_virtual_hours_rotate_only_completed_jobs_and_preserve_caller_state(self):
        self.run_js("""
// Deterministic native-protocol fixture: no GPU or wall-clock hours are used.
for(const retained of [true,false]) {
 let clock=0,born=null,nativeState=0,sessionRuns=0,starts=0,releases=0,uploads=0,inJob=false;
 let completed=0,maxAge=0;const actions=[],jobMs=30000,gapMs=5000;
 const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0,lifetimeRemainingMs:0};
 const client=G.createGpuClient({now:()=>clock,call:async(action,payload)=>{
  actions.push(action);
  if(action==='release') {
   assert.equal(inJob,false,'rotation is a completed-job boundary');
   assert.notEqual(born,null);maxAge=Math.max(maxAge,clock-born);
   assert.ok(clock-born<600000,'native lifetime is never extended');
   born=null;nativeState=0;sessionRuns=0;releases++;return idle;
  }
  if(action==='resident')return born===null?idle:{status:'RESIDENT',resident:true,
   gpuStateBytes:retained?4:0,leaseRemainingMs:60000,lifetimeRemainingMs:600000-(clock-born)};
  assert.equal(action,'start','no retries, hidden jobs or cancellation');
  const request=JSON.parse(payload);starts++;assert.equal(request.input,completed);
  if(born===null){born=clock;assert.equal(request.resume,false);}
  assert.ok(clock-born+jobMs<600000,'each finite job fits the native hard lease');
  if(request.resume){assert.equal(retained,true);assert.equal(request.input,nativeState);}
  else{nativeState=request.input;uploads++;}
  inJob=true;clock+=jobMs;nativeState++;sessionRuns++;inJob=false;
  return {status:'PASS',leaseRemainingMs:Math.min(60000,600000-(clock-born)),
   lifetimeRemainingMs:600000-(clock-born),result:{persistentSession:true,residentAfterJob:true,
    gpuStateBytes:retained?4:0,output:nativeState,sessionRuns,stateReused:request.resume,
    uploadCount:request.resume?0:1,backendVerified:true}};
 }});
 while(clock<4*60*60*1000) {
  const request={input:completed,resume:retained&&client.residency().resident};
  const result=await client.run(request);
  assert.equal(result.status,'PASS');assert.equal(result.result.output,completed+1);
  assert.equal(result.result.stateReused,request.resume,'request receipt remains unchanged');
  assert.equal(result.result.uploadCount,request.resume?0:1);
  completed=result.result.output;clock+=gapMs;
 }
 assert.equal(starts,completed,'one native admission per caller job');
 assert.ok(releases>20,'the same client runs across many ten-minute native lifetimes');
 assert.ok(maxAge<600000);assert.equal(uploads,retained?releases+(client.residency().resident?1:0):starts);
 const before=actions.slice();await client.inspectResidency();
 assert.deepEqual(actions.slice(before.length).filter(a=>a!=='resident'),[],'inspection never rotates or computes');
 assert.ok(clock>=14400000);
}
""")

    def test_rotation_retains_failed_cleanup_barrier_and_never_resubmits_job(self):
        self.run_js("""
let starts=0,releases=0,cancels=0;
const client=G.createGpuClient({call:async action=>{
 if(action==='start'){starts++;return{status:'PASS',leaseRemainingMs:0,lifetimeRemainingMs:0,
  result:{persistentSession:true,residentAfterJob:true,gpuStateBytes:0,output:7}};}
 if(action==='release'){releases++;return{status:'IDLE',resident:false,gpuStateBytes:0,
  leaseRemainingMs:0,lifetimeRemainingMs:0,controller_scratch_cleaned:false};}
 if(action==='cancel'){cancels++;throw Error('completed job cannot be cancelled');}
 throw Error(action);
}});
await assert.rejects(client.run({input:6}),/GPU_RELEASE_UNVERIFIED/);
assert.equal(starts,1);assert.equal(releases,1);assert.equal(cancels,0);
assert.equal(client.residency().resident,false);assert.equal(client.needsRelease(),true);
for(const lifetimeRemainingMs of [-1,600001,NaN,Infinity,'100']){
 let admissions=0;
 const invalid=G.createGpuClient({call:async action=>{
  assert.equal(action,'start');admissions++;return{status:'PASS',lifetimeRemainingMs,
   result:{persistentSession:true,residentAfterJob:true,gpuStateBytes:0}};
 }});
 await assert.rejects(invalid.run({}),/GPU_RESIDENCY_STATUS_INVALID/);assert.equal(admissions,1);
}
""")

    def test_finite_polling_has_single_admission_and_preserves_terminal_statuses(self):
        self.run_js("""
let now=0,statusCalls=0;const calls=[];
const client=G.createGpuClient({now:()=>now,pollMs:25,timeoutMs:1000,
 sleep:async ms=>{now+=ms;},call:async(action,payload)=>{
 calls.push(action);if(action==='start'){assert.equal(JSON.parse(payload).request,'literal');return{status:'RUNNING'};}
 if(action==='status')return ++statusCalls===2?{status:'PASS',result:{sample:7}}:{status:'RUNNING'};
 throw Error('Unexpected cancel');
}});
const result=await client.run({request:'literal'});
assert.equal(result.status,'PASS');assert.equal(result.clientJobMs,50);
assert.deepEqual(calls,['start','status','status']);assert.deepEqual(client.status(),{running:false,cancelled:false});
for(const terminal of ['ERROR','UNAVAILABLE','SOFTWARE_ONLY','CANCELLED','BUSY']) {
 let starts=0;
 const one=G.createGpuClient({call:async action=>{assert.equal(action,'start');starts++;return{status:terminal};}});
 assert.equal((await one.run({})).status,terminal);assert.equal(starts,1);assert.equal(one.status().running,false);
}
let release;const admitted=G.createGpuClient({sleep:()=>new Promise(resolve=>{release=resolve;}),
 call:async action=>action==='start'?{status:'RUNNING'}:{status:'CANCELLED'}});
const first=admitted.run({});await Promise.resolve();
await assert.rejects(admitted.run({}),/GPU_CLIENT_BUSY/);
await admitted.cancel();release();assert.equal((await first).status,'CANCELLED');
assert.equal(admitted.status().running,false);
""")

    def test_cancel_or_hidden_view_discards_late_success(self):
        self.run_js("""
let finishStart,cancelCalls=0;
const cancelled=G.createGpuClient({call:async action=>{
 if(action==='start')return await new Promise(resolve=>{finishStart=resolve;});
 if(action==='cancel'){cancelCalls++;return{status:'CANCELLED'};}throw Error('No status call allowed');
}});
const pending=cancelled.run({});await Promise.resolve();await cancelled.cancel();
finishStart({status:'PASS',result:{untrusted:'late result'}});
assert.deepEqual(await pending,{status:'CANCELLED'});
assert.equal(cancelCalls,0,'a late completed start did not admit a cancellable running job');
assert.equal(cancelled.status().running,false);
let active=true,clock=0,hiddenCancels=0;
const hidden=G.createGpuClient({isActive:()=>active,now:()=>clock,
 sleep:async ms=>{clock+=ms;},call:async action=>{
 if(action==='start')return{status:'RUNNING'};
 if(action==='status'){active=false;return{status:'PASS',result:{untrusted:'hidden'}};}
 if(action==='cancel'){hiddenCancels++;return{status:'CANCELLED'};}
}});
assert.deepEqual(await hidden.run({}),{status:'CANCELLED'});
assert.ok(hiddenCancels>=1);assert.equal(hidden.status().running,false);
await assert.rejects(hidden.run({}),/GPU_VIEW_NOT_ACTIVE/);
""")

    def test_timeout_and_invalid_admitted_status_cancel_the_backend(self):
        self.run_js("""
let clock=0,cancels=0;
const timeout=G.createGpuClient({pollMs:20,timeoutMs:100,now:()=>clock,
 sleep:async ms=>{clock+=ms;},call:async action=>{
 if(action==='cancel'){cancels++;return{status:'CANCELLED'};}return{status:'RUNNING'};
}});
await assert.rejects(timeout.run({}),/GPU_CLIENT_TIMEOUT/);assert.ok(cancels>=1);
assert.equal(timeout.status().running,false);assert.ok(clock<=140);
for(const failure of ['malformed','disconnected']) {
 let cancelled=0;
 const client=G.createGpuClient({pollMs:10,sleep:async()=>{},call:async action=>{
  if(action==='start')return{status:'RUNNING'};
  if(action==='cancel'){cancelled++;return{status:'CANCELLED'};}
  if(failure==='malformed')return{status:'UNKNOWN'};
  throw Error('bridge disconnected');
 }});
 await assert.rejects(client.run({}),failure==='malformed'?/GPU_STATUS_INVALID/:/bridge disconnected/);
 assert.ok(cancelled>=1,'admitted backend job must not be left running');
 assert.equal(client.status().running,false);
}
for(const config of [{},{call:null},{call:()=>{},pollMs:9},{call:()=>{},pollMs:1001},
 {call:()=>{},timeoutMs:99},{call:()=>{},timeoutMs:125001}])
 assert.throws(()=>G.createGpuClient(config),/GPU_CLIENT_CONFIG_INVALID/);
""")

    def test_retained_state_release_and_expiry_do_not_start_computation(self):
        self.run_js("""
let clock=0,runs=0,releases=0,probes=0,expired=false;const actions=[];
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
const active=()=>({status:'RESIDENT',resident:true,gpuStateBytes:1024,leaseRemainingMs:60000-clock});
const client=G.createGpuClient({now:()=>clock,sleep:async ms=>{clock+=ms;},call:async action=>{
 actions.push(action);
 if(action==='start'){runs++;return{status:'RUNNING'};}
 if(action==='status')return{status:'PASS',result:{persistentSession:true,residentAfterProgram:true,gpuStateBytes:1024}};
 if(action==='resident'){probes++;return expired?idle:active();}
 if(action==='release'){releases++;expired=true;return idle;}
 throw Error('unexpected action');
}});
assert.deepEqual(client.residency(),idle);
assert.equal((await client.run({})).status,'PASS');assert.equal(runs,1);
assert.equal(client.residency().resident,true);
await client.inspectResidency();assert.equal(probes,1);assert.equal(runs,1);
await client.release();assert.equal(releases,1);assert.deepEqual(client.residency(),idle);
await client.release();await client.inspectResidency();assert.equal(releases,1);assert.equal(probes,1);
expired=false;await client.run({});assert.equal(runs,2);
expired=true;await client.inspectResidency();assert.deepEqual(client.residency(),idle);
assert.equal(runs,2,'lease inspection/release must never execute a program');
""")

    def test_release_serializes_next_run_and_stale_inspection_cannot_clear_new_state(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
let resolveProbe,resolveSleep,runs=0,probeMode='deferred';
const client=G.createGpuClient({pollMs:10,sleep:()=>new Promise(r=>{resolveSleep=r;}),call:async action=>{
 if(action==='start'){runs++;return{status:'PASS',result:{persistentSession:true,residentAfterProgram:true,gpuStateBytes:1024}};}
 if(action==='release')return{...idle,status:'RELEASING'};
 if(action==='resident')return probeMode==='deferred'?new Promise(r=>{resolveProbe=r;}):idle;
 throw Error('unexpected');
}});
await client.run({});const stale=client.inspectResidency();await Promise.resolve();
await client.run({});resolveProbe(idle);await stale;
assert.equal(client.residency().resident,true,'old inspection cannot clear a later successful run');
const release=client.release();await Promise.resolve();await Promise.resolve();
const next=client.run({});await Promise.resolve();
assert.equal(runs,2,'next admission waits for owned release to finish');
probeMode='idle';resolveSleep();await release;await next;assert.equal(runs,3);
assert.equal(client.residency().resident,true);
""")

    def test_unverified_native_cleanup_is_never_reported_as_success(self):
        self.run_js("""
for(const bad of [{error:'GPU_RELEASE_UNVERIFIED'}, {controller_scratch_cleaned:false}]) {
 const client=G.createGpuClient({call:async action=>{
   if(action==='start')return{status:'PASS',result:{persistentSession:true,residentAfterProgram:true,gpuStateBytes:96}};
   if(action==='release')return{status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0,...bad};
   throw Error('unexpected');
 }});
 await client.run({});await assert.rejects(client.release(),/GPU_RELEASE_UNVERIFIED/);
 assert.equal(client.residency().resident,false);
 assert.equal(client.needsRelease(),true,'failed cleanup must remain available for retry');
}
""")

    def test_transient_cleanup_failure_can_be_retried_before_the_next_program(self):
        self.run_js("""
for(const retry of ['explicit','cancel','next-run']) {
 let releases=0,runs=0;
 const client=G.createGpuClient({call:async action=>{
  if(action==='start'){runs++;return{status:'PASS',result:{persistentSession:true,residentAfterProgram:true,gpuStateBytes:96}};}
  if(action==='release')return{status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0,
   ...(++releases===1?{error:'GPU_RELEASE_UNVERIFIED',controller_scratch_cleaned:false}:{controller_scratch_cleaned:true})};
  throw Error('unexpected');
 }});
 await client.run({});await assert.rejects(client.release(),/GPU_RELEASE_UNVERIFIED/);
 if(retry==='explicit'||retry==='cancel'){
  if(retry==='cancel')assert.equal(await client.cancel(),true);else await client.release();
  assert.equal(client.needsRelease(),false);assert.equal(runs,1);
 }else{
  await client.run({});assert.equal(runs,2);assert.equal(client.residency().resident,true);
 }
 assert.equal(releases,2,'retry must actually call native cleanup again');
}
""")

    def test_admitted_cancel_and_failed_job_keep_owned_cleanup_retryable(self):
        self.run_js("""
for(const ending of ['cancel','error']) {
 let resume,cancels=0,releases=0,starts=0;
 const client=G.createGpuClient({pollMs:10,sleep:()=>new Promise(r=>{resume=r;}),call:async action=>{
  if(action==='start'){starts++;return starts===1?{status:'RUNNING'}:{status:'PASS',result:{persistentSession:true,residentAfterProgram:true,gpuStateBytes:96}};}
  if(action==='cancel'){cancels++;return{status:'CANCELLED',controller_scratch_cleaned:false,error:'GPU_RELEASE_UNVERIFIED'};}
  if(action==='status')return{status:'ERROR',error:'GPU_EXECUTION_FAILED'};
  if(action==='release'){releases++;return{status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0,controller_scratch_cleaned:true};}
  throw Error('unexpected');
 }});
 const pending=client.run({});await Promise.resolve();
 if(ending==='cancel')await client.cancel();
 resume();assert.equal((await pending).status,ending==='cancel'?'CANCELLED':'ERROR');
 assert.equal(client.needsRelease(),true);
 await client.run({});assert.equal(releases,1,'next run must verify cleanup of the owned failed job');
 assert.equal(starts,2);assert.equal(cancels,ending==='cancel'?1:0);
}
""")

    def test_shared_transport_waits_for_all_outgoing_cleanup_before_other_client_starts(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
const passed={status:'PASS',result:{persistentSession:true,residentAfterJob:true,gpuStateBytes:0}};
let finishRelease,finishCancel,starts=0;const actions=[];
const transport=G.createGpuTransport({call:async action=>{
 actions.push(action);
 if(action==='start'){starts++;return passed;}
 if(action==='release')return new Promise(resolve=>{finishRelease=resolve;});
 if(action==='cancel')return new Promise(resolve=>{finishCancel=resolve;});
 if(action==='resident')return idle;
 if(action==='status')return{status:'CANCELLED'};
 throw Error(action);
}});
const outgoing=G.createGpuClient({call:transport}),incoming=G.createGpuClient({call:transport});
await outgoing.run({model:'previous'});
// No microtask or await separates cleanup initiation from the incoming start.
const release=outgoing.cancel(),cancel=transport('cancel',''),next=incoming.run({model:'next'});
assert.equal(starts,1);assert.deepEqual(actions,['start','release','cancel']);
await transport('resident','');await transport('status','');assert.equal(starts,1);
finishRelease(idle);await release;assert.equal(starts,1,'every outgoing control must finish');
finishCancel({status:'CANCELLED'});await cancel;assert.equal((await next).status,'PASS');
assert.equal(starts,2);assert.equal(actions.filter(v=>v==='release').length,1);
assert.equal(actions.filter(v=>v==='cancel').length,1);
""")

    def test_shared_transport_verifies_cancel_cleanup_and_old_run_cannot_cancel_new_job(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
let resumeOld,resumeCleanup,clean=false,starts=0,cancels=0;
const transport=G.createGpuTransport({sleep:()=>new Promise(resolve=>{resumeCleanup=resolve;}),call:async action=>{
 if(action==='start')return ++starts===1?{status:'RUNNING'}:
  {status:'PASS',result:{persistentSession:true,residentAfterJob:true,gpuStateBytes:0}};
 if(action==='cancel'){cancels++;return{status:'CANCELLED'};}
 if(action==='resident')return clean?idle:{...idle,status:'RELEASING'};
 if(action==='status')return{status:'RUNNING'};
 throw Error(action);
}});
const old=G.createGpuClient({call:transport,sleep:()=>new Promise(resolve=>{resumeOld=resolve;})});
const next=G.createGpuClient({call:transport});
const running=old.run({});while(!resumeOld)await Promise.resolve();
const cancelled=old.cancel(),incoming=next.run({});
while(!resumeCleanup)await Promise.resolve();assert.equal(starts,1);assert.equal(cancels,1);
assert.equal((await transport('status','')).status,'RUNNING');assert.equal(starts,1);
clean=true;resumeCleanup();await cancelled;assert.equal((await incoming).status,'PASS');
resumeOld();assert.equal((await running).status,'CANCELLED');
assert.equal(starts,2);assert.equal(cancels,1,'the stale run must reuse its completed cancellation');
""")

    def test_shared_transport_failed_cleanup_stays_blocked_until_explicit_successful_retry(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
for(const failure of ['ack-error','ack-false','probe-error','probe-resident','probe-malformed','disconnect','timeout','hung-call','hung-probe']){
 let clock=0,mode=failure,starts=0,releases=0,probes=0;
 const transport=G.createGpuTransport({now:()=>clock,timeoutMs:100,pollMs:10,sleep:async ms=>{clock+=ms;},call:async action=>{
  if(action==='start'){starts++;return{status:'PASS'};}
  if(action==='release'){
   releases++;
   if(mode==='ack-error')return{...idle,error:'GPU_RELEASE_FAILED'};
   if(mode==='ack-false')return{...idle,controller_scratch_cleaned:false};
   if(mode==='disconnect')throw Error('bridge disconnected');
   if(mode==='hung-call')return new Promise(()=>{});
   return idle;
  }
  if(action==='resident'){
   probes++;
   if(mode==='probe-error')return{...idle,error:'GPU_RELEASE_UNVERIFIED'};
   if(mode==='probe-resident')return{status:'RESIDENT',resident:true,gpuStateBytes:96,leaseRemainingMs:1};
   if(mode==='probe-malformed')return{status:'IDLE'};
   if(mode==='timeout')return{...idle,status:'RELEASING'};
   if(mode==='hung-probe')return new Promise(()=>{});
   return idle;
  }
  throw Error(action);
 }});
 const expected=/timeout|hung/.test(failure)?/GPU_RELEASE_TIMEOUT/:
  failure==='disconnect'?/bridge disconnected/:/GPU_RELEASE_UNVERIFIED/;
 await assert.rejects(transport('release',''),expected);
 // Read-only telemetry cannot clear a failed effect or create a new effect.
 mode='ok';await transport('resident','');assert.equal(starts,0);assert.equal(releases,1);
 await assert.rejects(transport('start','{}'),expected);assert.equal(starts,0);
 await transport('release','');assert.equal(releases,2);
 assert.equal((await transport('start','{}')).status,'PASS');assert.equal(starts,1);
 assert.ok(probes>=2);
}
for(const config of [{},{call:null},{call:()=>{},pollMs:9},{call:()=>{},pollMs:1001},
 {call:()=>{},timeoutMs:99},{call:()=>{},timeoutMs:15001},{call:()=>{},now:null},{call:()=>{},sleep:null}])
 assert.throws(()=>G.createGpuTransport(config),/GPU_TRANSPORT_CONFIG_INVALID/);
""")

    def test_shared_transport_older_success_cannot_clear_newer_cleanup_failure(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
let finishOld,releases=0,starts=0;
const transport=G.createGpuTransport({call:async action=>{
 if(action==='release')return ++releases===1?new Promise(resolve=>{finishOld=resolve;}):idle;
 if(action==='cancel')return{status:'ERROR',error:'GPU_RELEASE_FAILED'};
 if(action==='resident')return idle;
 if(action==='start'){starts++;return{status:'PASS'};}
 throw Error(action);
}});
const old=transport('release','');await assert.rejects(transport('cancel',''),/GPU_RELEASE_UNVERIFIED/);
finishOld(idle);await old;
await assert.rejects(transport('start','{}'),/GPU_RELEASE_UNVERIFIED/);assert.equal(starts,0);
await transport('release','');assert.equal((await transport('start','{}')).status,'PASS');assert.equal(starts,1);
""")

    def test_shared_transport_cleanup_retry_waits_past_stale_native_diagnostics(self):
        self.run_js("""
const idle={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
const stale={...idle,error:'GPU_RELEASE_FAILED',controller_scratch_cleaned:false};
for(const retry of ['release','cancel']) {
 let clock=0,mode='failed',probes=0,starts=0;
 const transport=G.createGpuTransport({now:()=>clock,sleep:async ms=>{clock+=ms;},call:async action=>{
  if(action==='start'){starts++;return{status:'PASS'};}
  if(action==='release')return mode==='failed'?stale:{...stale,status:'RELEASING'};
  if(action==='cancel')return{...stale,status:'CANCELLED'};
  if(action==='resident')return ++probes<3?{...stale,status:'RELEASING'}:idle;
  throw Error(action);
 }});
 await assert.rejects(transport('release',''),/GPU_RELEASE_UNVERIFIED/);
 mode='retry';const cleanup=transport(retry,''),start=transport('start','{}');
 await cleanup;assert.equal((await start).status,'PASS');assert.equal(starts,1);assert.equal(probes,3);
}
""")


if __name__ == '__main__':
    unittest.main()
