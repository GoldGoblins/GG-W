"""Exact independent rotor audit plus owned, opt-in real WebGPU receipt.

Node doubles verify host protocol/lifetime, not GPU speed or shader arithmetic.
run_hardware_check uses installed Chromium and real WGSL; no Main restart.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import random
import shutil
import subprocess
import threading
import time
import unittest

from backend.game_engine_cloud_gpu import CloudGpuError, CloudGpuSession, parse_request, verify_result
from backend.game_engine_cloud_rotor import (ROTOR_SCHEMA, ROTOR_RESULT, ROTOR_KERNEL, RotorError,
    checkpoint, compile_plan, decode_words, encode_words, reference, segments, validate_request)
from tests.test_game_engine_cloud_gpu import MockRuntime, wait_idle, wait_state

NODE = shutil.which('node')
PROJECT = Path(__file__).resolve().parents[1]


def fixture(**changes):
    request = dict(schema=ROTOR_SCHEMA, clouds=3, pointsPerCloud=8, bits=8, ticks='2', mode='contracted',
        program=[dict(op='SHIFT', target=0, delta=17), dict(op='ADD', source=0, target=1, coefficient=-3),
            dict(op='OBSERVE'), dict(op='CSWAP', control=0, left=1, right=2), dict(op='OBSERVE')],
        words=encode_words([(i*37+111) % 256 for i in range(24)]), resume=False)
    request.update(changes)
    return request


def passed(r, *, runs=1):
    plan = compile_plan(r); words, observations = reference(r)
    computes = [s for s in segments(plan) if 'program' in s]; state = plan['count']*4
    temp = max(32, sum(len(s['program']) for s in computes)*32) + max(1,len(computes))*32 + 2*state*(len(observations)+1)
    return dict(schema=ROTOR_RESULT, status='PASS', words=encode_words(words), observations=list(map(encode_words,observations)),
        stats=copy.deepcopy(plan['stats']), **plan['stats'], gpuBufferBytes=state+temp, rotorResidentStateBytes=state,
        rotorAllocatedBytes=state, gpuTransientBytes=temp, timestampSupported=False,
        gpuStateBytes=state, computeDispatchCount=len(computes), hostTransfersBetweenSteps=0,
        readbackCount=1, readbackBytes=state*(len(observations)+1), stateUploadCount=int(not r['resume']),
        stateUploadBytes=0 if r['resume'] else state, stateReused=r['resume'], cumulativeStateUploads=1,
        persistentSession=True, residentAfterJob=True, rotorStateRetained=True, temporaryBuffersReleased=True,
        deviceReleased=False, sessionRuns=runs, adapter=dict(fallback=False, vendor='mock protocol only'),
        timings=dict(adapterMs=0, allocationMs=0, compileMs=0, uploadMs=0, computeWallMs=0,
            readbackMs=0, gpuMs=None, cpuReferenceMs=0), gpuTimingResolved=False, kernelWallMs=0)


class RotorRuntime(MockRuntime):
    def __init__(self, *, tamper=None, **options):
        super().__init__(**options); self.checkpoint=None; self.runs=0; self.tamper=tamper

    def evaluate(self, request):
        if self.entered: self.entered.set()
        if self.proceed: self.proceed.wait(3)
        if request['resume'] and self.checkpoint != checkpoint(request):
            return dict(status='ERROR', error='ROTOR_RESIDENT_STATE_MISMATCH')
        self.runs = self.runs+1 if request['resume'] else 1
        out=passed(request,runs=self.runs)
        self.checkpoint=checkpoint(request,out['words'])
        if self.tamper:self.tamper(out)
        return out


class RotorGpuNativeTests(unittest.TestCase):
    def test_strict_all_fields_bounds_and_observation_work_before_runtime(self):
        r=fixture();self.assertEqual(parse_request(json.dumps(r)),r)
        invalid=[dict(r,clouds=True),dict(r,pointsPerCloud=0),dict(r,bits=17),dict(r,ticks=2),
            dict(r,ticks='01'),dict(r,ticks='1000000000000001'),dict(r,ticks='4097'),dict(r,resume=1),
            dict(r,words=r['words']+'='),dict(r,program=[]),dict(r,extra=0),
            dict(r,program=[dict(op='ADD',source=0,target=0,coefficient=1)]),
            dict(r,program=[dict(op='CSWAP',control=0,left=1,right=1)]),
            dict(r,program=[dict(op='SHIFT',target=0,delta=2**31)]),
            dict(r,program=[dict(op='OBSERVE')],ticks='9'),
            dict(r,clouds=5,pointsPerCloud=2048),dict(r,program=[dict(op='ADD',source=0,target=1,coefficient=9)])]
        for request in invalid:
            with self.subTest(request=request):
                with self.assertRaises((RotorError,CloudGpuError)):parse_request(json.dumps(request))

    def test_huge_ticks_only_shift_exact_and_noop_is_zero_executed_work(self):
        r=fixture(ticks=str(10**15),program=[dict(op='SHIFT',target=0,delta=-2147483648),dict(op='SHIFT',target=1,delta=5)])
        plan=compile_plan(r);self.assertEqual(plan['stats']['executedSweeps'],0) # 10^15 divisible by 256
        self.assertEqual(plan['repetitions'],0);self.assertEqual(plan['stats']['logicalPointUpdates'],str(16*10**15))
        self.assertEqual(reference(r)[0],decode_words(r['words'],24));self.assertTrue(verify_result(r,passed(r))['backendVerified'])
        r['ticks']=str(10**15-1);self.assertEqual(compile_plan(r)['stats']['executedSweeps'],1)
        with self.assertRaises(RotorError):validate_request(dict(r,mode='literal'))
        with self.assertRaises(RotorError):validate_request(dict(r,program=[dict(op='ADD',source=0,target=1,coefficient=1)]))

    def test_literal_and_contracted_equal_every_observation_random_programs(self):
        rng=random.Random(137)
        for _ in range(30):
            program=[]
            for j in range(12):
                kind=rng.randrange(3)
                program.append(dict(op='SHIFT',target=rng.randrange(3),delta=rng.randrange(-40,41)) if kind==0 else
                    dict(op='ADD',source=0,target=1,coefficient=rng.randrange(-8,9)) if kind==1 else
                    dict(op='CSWAP',control=0,left=1,right=2))
            program.insert(5,dict(op='OBSERVE'))
            r=fixture(program=program,ticks='3')
            self.assertEqual(reference(r),reference(dict(r,mode='literal')))
            self.assertTrue(verify_result(r,passed(r))['backendVerified'])

    def test_contracted_admission_counts_effective_work_and_preserves_noop_barriers(self):
        r=fixture(clouds=4,pointsPerCloud=2048,ticks='4096',words=encode_words([0]*8192),program=
            [dict(op='SHIFT',target=0,delta=1),dict(op='SHIFT',target=0,delta=-1)]*30
            +[dict(op='ADD',source=0,target=1,coefficient=1)])
        self.assertEqual(compile_plan(r)['stats']['totalWork'],2048*4096)
        self.assertEqual(parse_request(json.dumps(r)),r)
        with self.assertRaises(RotorError):validate_request(dict(r,mode='literal'))

    def test_ordered_observations_and_counters_cannot_be_forged(self):
        r=fixture();good=passed(r)
        mutations=[lambda o:o.update(words=r['words']),lambda o:o['observations'].reverse(),
            lambda o:o['observations'].pop(),lambda o:o.update(computeDispatchCount=99),
            lambda o:o.update(stateUploadCount=0),lambda o:o.update(rotorResidentStateBytes=1),
            lambda o:o['stats'].update(representedTicks='99'),lambda o:o.update(executedSweeps=True),
            lambda o:o.update(adapter=dict(fallback=True)),lambda o:o.update(temporaryBuffersReleased=False)]
        for mutate in mutations:
            out=copy.deepcopy(good);mutate(out)
            with self.assertRaises(CloudGpuError):verify_result(r,out)
        out=verify_result(r,dict(good,status='ERROR'))
        self.assertNotIn('words',out);self.assertNotIn('observations',out)

    def test_full_state_max_eight_observations_fits_rotor_specific_output_limit(self):
        r=fixture(clouds=4,pointsPerCloud=2048,bits=16,ticks='1',
            words=encode_words([i%65536 for i in range(8192)]),program=[dict(op='OBSERVE')]*8)
        out=verify_result(r,passed(r));self.assertEqual(len(out['observations']),8)
        self.assertGreater(len(json.dumps(out)),256*1024);self.assertLess(len(json.dumps(out)),512*1024)

    def test_resident_reuse_program_changes_stale_checkpoint_and_release(self):
        runtime=RotorRuntime();session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            r=fixture();session.request('start',json.dumps(r));first=wait_state(session)
            self.assertEqual(first['status'],'PASS',first);self.assertEqual(runtime.script_path,ROTOR_KERNEL)
            self.assertEqual(session.resident()['rotorResidentStateBytes'],96)
            self.assertEqual(session.resident()['gpuStateBytes'],96)
            stale=dict(r,resume=True)
            self.assertEqual(session.request('start',json.dumps(stale))['error'],'ROTOR_RESIDENT_STATE_MISMATCH')
            r=dict(r,resume=True,words=first['result']['words'],ticks='5',program=[dict(op='SHIFT',target=2,delta=-1)])
            session.request('start',json.dumps(r));second=wait_state(session)
            self.assertEqual(second['status'],'PASS',second);self.assertEqual(second['result']['stateUploadCount'],0)
            self.assertEqual(second['result']['sessionRuns'],2)
            session.release();self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertEqual(session.resident()['rotorResidentStateBytes'],0)
        finally:session.close()

    def test_corrupt_native_audit_fails_closed_and_releases(self):
        runtime=RotorRuntime(tamper=lambda out:out.update(words=fixture()['words']))
        session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            session.request('start',json.dumps(fixture()));out=wait_state(session)
            self.assertEqual(out.get('error'),'ROTOR_STATE_MISMATCH');self.assertNotIn('result',out)
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:session.close()

    def test_cancel_drops_late_valid_rotor_output_and_idle_lease_releases(self):
        entered,proceed=threading.Event(),threading.Event()
        class Interruptible(RotorRuntime):
            def close(self):proceed.set();return super().close()
        runtime=Interruptible(entered=entered,proceed=proceed)
        session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            session.request('start',json.dumps(fixture()));self.assertTrue(entered.wait(2))
            self.assertEqual(session.cancel()['status'],'CANCELLED');session._thread.join(3)
            self.assertEqual(session.status()['status'],'CANCELLED');self.assertNotIn('result',session.status())
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:proceed.set();session.close()
        session=CloudGpuSession(idle_timeout=.03,runtime_factory=RotorRuntime)
        try:
            session.request('start',json.dumps(fixture()));self.assertEqual(wait_state(session)['status'],'PASS')
            time.sleep(.06);self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertEqual(session.resident()['rotorResidentStateBytes'],0)
        finally:session.close()


@unittest.skipUnless(NODE,'Installed Node required')
class RotorBrowserProtocolTests(unittest.TestCase):
    def run_js(self, body):
        source=r'''
import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';
const script=fs.readFileSync(process.argv[1],'utf8'),request=JSON.parse(process.argv[2]);
function runtime(gpu){const sandbox={window:{},navigator:gpu?{gpu}:{},performance,atob,btoa,Uint32Array,Uint8Array,DataView,ArrayBuffer,BigInt,
GPUBufferUsage:{STORAGE:1,COPY_DST:2,COPY_SRC:4,MAP_READ:8,UNIFORM:16,QUERY_RESOLVE:32},GPUMapMode:{READ:1}};
vm.createContext(sandbox);return{sandbox,async evaluate(r){sandbox.window.ggLogicLabConfig=r;await vm.runInContext(script,sandbox,{timeout:10000});return sandbox.window.ggLogicLabResult;}};}
function mockGPU({mapError=false,compileError=false,validationError=false}={}){
 const calls={writes:[],passes:0,destroyed:0,buffers:[],adapters:0};
 const device={lost:new Promise(()=>{}),addEventListener(){},pushErrorScope(){},async popErrorScope(){return validationError?{}:null;},
 createBuffer({size,usage}){const b={data:new ArrayBuffer(size),usage,destroyed:false,async mapAsync(){if(mapError)throw Error('map failure');},getMappedRange(){return this.data;},unmap(){},destroy(){this.destroyed=true;}};calls.buffers.push(b);return b;},
 createShaderModule({code}){return{code,async getCompilationInfo(){return{messages:compileError?[{type:'error'}]:[]};}};},
 async createComputePipelineAsync(){return{getBindGroupLayout(){return{};}};},createBindGroup({entries}){return entries.map(x=>x.resource.buffer);},
 createCommandEncoder(){const commands=[];return{beginComputePass(){let bind;return{setPipeline(){},setBindGroup(_k,b){bind=b;},dispatchWorkgroups(){},end(){commands.push({bind});}};},
 copyBufferToBuffer(from,fo,to,offset,size){commands.push({from,fo,to,offset,size});},finish(){return commands;}};},
 queue:{writeBuffer(target,offset,b){calls.writes.push({target,bytes:b.byteLength});new Uint8Array(target.data).set(new Uint8Array(b.buffer,b.byteOffset,b.byteLength),offset);},
 submit(batches){for(const commands of batches)for(const cmd of commands){if(cmd.bind){calls.passes++;const [s,o,u]=cmd.bind,state=new Uint32Array(s.data),ops=new Uint32Array(o.data),p=new Uint32Array(u.data);
 for(let i=0;i<p[0];i++)for(let t=0;t<p[6];t++)for(let j=0;j<p[5];j++){const k=(p[4]+j)*8,kind=ops[k],a=ops[k+1]*p[0]+i,b=ops[k+2]*p[0]+i,c=ops[k+3]*p[0]+i;
 if(kind===0)state[a]=(state[a]+ops[k+4])&p[2];else if(kind===1)state[b]=(state[b]+Math.imul(ops[k+4],state[a]))&p[2];else if(state[a]&p[3]){const saved=state[b];state[b]=state[c];state[c]=saved;}}
 }else new Uint8Array(cmd.to.data,cmd.offset,cmd.size).set(new Uint8Array(cmd.from.data,cmd.fo,cmd.size));}},async onSubmittedWorkDone(){}},destroy(){calls.destroyed++;}};
 return{calls,gpu:{async requestAdapter(){calls.adapters++;return{features:new Set(),info:{isFallbackAdapter:false},async requestDevice(){return device;}};}}};
}
'''+body
        out=subprocess.run([NODE,'--input-type=module','-e',source,str(ROTOR_KERNEL),json.dumps(fixture())],
            cwd=PROJECT,capture_output=True,text=True,timeout=25)
        self.assertEqual(out.returncode,0,out.stderr[-6000:])
        return json.loads(out.stdout) if out.stdout else None

    def test_actual_browser_validation_plan_matches_python(self):
        out=self.run_js(r'''
const rt=runtime();const out=await rt.evaluate(request);assert.equal(out.status,'UNAVAILABLE');
const H=rt.sandbox.window.ggCloudRotorHelpers;let rejected=0;
for(const patch of [{bits:17},{ticks:'01'},{resume:1},{program:[{op:'OBSERVE'}],ticks:'9'},{unknown:0}]){
 try{H.validateRequest({...request,...patch});}catch{rejected++;}}
assert.equal(rejected,5);process.stdout.write(JSON.stringify(H.compile(H.validateRequest(request)).stats));
''')
        self.assertEqual(out,compile_plan(fixture())['stats'])

    def test_actual_browser_submission_observations_reuse_and_transient_cleanup(self):
        out=self.run_js(r'''
const f=mockGPU(),rt=runtime(f.gpu),first=await rt.evaluate(request);assert.equal(first.status,'PASS');
assert.equal(first.observations.length,4);assert.ok(f.calls.buffers.slice(1).every(b=>b.destroyed));
const state=f.calls.buffers[0],written=f.calls.writes.filter(w=>w.target===state).length;
const next={...request,resume:true,words:first.words,ticks:'1',program:[{op:'SHIFT',target:1,delta:-1}]};
const second=await rt.evaluate(next);assert.equal(second.status,'PASS');assert.equal(second.stateUploadCount,0);assert.equal(second.sessionRuns,2);
assert.equal(f.calls.writes.filter(w=>w.target===state).length,written);assert.equal(f.calls.adapters,1);
const bad=await rt.evaluate({...next,words:request.words});assert.equal(bad.status,'ERROR');assert.equal(bad.words,undefined);assert.ok(state.destroyed);
process.stdout.write(JSON.stringify({first,second,next}));
''')
        self.assertTrue(verify_result(fixture(),out['first'])['backendVerified'])
        self.assertTrue(verify_result(out['next'],out['second'])['backendVerified'])

    def test_failure_destroys_owned_buffers_and_exposes_no_results(self):
        self.run_js(r'''
for(const options of [{mapError:true},{compileError:true},{validationError:true}]){
 const f=mockGPU(options),out=await runtime(f.gpu).evaluate(request);assert.equal(out.status,'ERROR');
 assert.equal(out.words,undefined);assert.equal(out.observations,undefined);assert.ok(f.calls.buffers.every(b=>b.destroyed));assert.equal(f.calls.destroyed,1);}
''')

    def test_core_stats_and_reference_match_independent_native_plan(self):
        rng=random.Random(137);requests=[]
        for i in range(40):
            ops=[]
            for j in range(8):
                kind=rng.randrange(3)
                ops.append(dict(op='SHIFT',target=rng.randrange(3),delta=rng.randrange(-2**31,2**31)) if kind==0 else
                    dict(op='ADD',source=0,target=1,coefficient=rng.randrange(-8,9)) if kind==1 else
                    dict(op='CSWAP',control=0,left=1,right=2))
            ops.insert(4,dict(op='OBSERVE'))
            requests.append(fixture(mode='literal' if i%2 else 'contracted',program=ops,ticks='3'))
        requests.extend([fixture(program=[dict(op='SHIFT',target=0,delta=1)],ticks=str(10**15)),
            fixture(program=[dict(op='SHIFT',target=0,delta=-2147483647)],ticks=str(10**15-1))])
        source="""
import fs from 'node:fs';
const code=fs.readFileSync(process.argv[1],'utf8'),R=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const requests=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(requests.map(r=>{const out=R.execute(r);return{stats:out.stats,words:R.encodeWords(out.words),observations:out.observations.map(R.encodeWords)};})));
"""
        process=subprocess.run([NODE,'--input-type=module','-e',source,str(PROJECT/'qml/components/engine/RelationCloudRotor.js')],
            input=json.dumps(requests),capture_output=True,text=True,cwd=PROJECT,timeout=25)
        self.assertEqual(process.returncode,0,process.stderr[-4000:])
        actual=json.loads(process.stdout)
        for r,out in zip(requests,actual):
            words,observations=reference(r)
            self.assertEqual(out['stats'],compile_plan(r)['stats'])
            self.assertEqual(out['words'],encode_words(words))
            self.assertEqual(out['observations'],list(map(encode_words,observations)))


def run_hardware_check():
    """One owned installed Chromium runtime, bounded real WGSL and native audits."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    import time
    runtime=BrowserGpuRuntime(timeout_s=60,script_path=ROTOR_KERNEL);rows=[];began=time.perf_counter();adapter=None
    requests=[('literal',fixture(mode='literal')),('contracted',fixture()),
        ('huge-shift',fixture(ticks=str(10**15-1),program=[dict(op='SHIFT',target=0,delta=7),dict(op='SHIFT',target=1,delta=-11)])),
        ('noop',fixture(ticks=str(10**15),program=[dict(op='SHIFT',target=0,delta=1)])),
        ('max-state-observe',fixture(clouds=4,pointsPerCloud=2048,bits=16,ticks='1',words=encode_words([i%65536 for i in range(8192)]),
            program=[dict(op='ADD',source=0,target=1,coefficient=-8),dict(op='OBSERVE'),dict(op='CSWAP',control=0,left=1,right=2),dict(op='OBSERVE')]))]
    outputs={}
    try:
        runtime.open()
        for name,r in requests:
            out=verify_result(r,runtime.evaluate(r));assert out['status']=='PASS',out.get('error')
            adapter=out['adapter']
            outputs[name]=out['words'];rows.append(dict(name=name,stats=out['stats'],timings=out['timings'],gpuBufferBytes=out['gpuBufferBytes'],
                stateUploadCount=out['stateUploadCount'],computeDispatchCount=out['computeDispatchCount'],backendVerifyMs=out['backendVerifyMs']))
            resumed=dict(r,resume=True,words=out['words'],ticks='1',program=[dict(op='SHIFT',target=r['clouds']-1,delta=1)])
            again=verify_result(resumed,runtime.evaluate(resumed));assert again['status']=='PASS',again.get('error')
            assert again['stateUploadCount']==0 and again['stateReused'] and again['sessionRuns']==2
            rows.append(dict(name=name+'-resume',stats=again['stats'],timings=again['timings'],gpuBufferBytes=again['gpuBufferBytes'],
                stateUploadCount=again['stateUploadCount'],computeDispatchCount=again['computeDispatchCount'],backendVerifyMs=again['backendVerifyMs']))
        assert outputs['literal']==outputs['contracted']
    finally:cleanup=runtime.close()
    assert cleanup.get('browser_stopped') and cleanup.get('scratch_cleaned') and not cleanup.get('budget_check_failed'),cleanup
    return dict(status='PASS',wallSeconds=time.perf_counter()-began,adapter=adapter,rows=rows,cleanup=cleanup,
        scope='Real WGSL final full words and all ordered observations vs independent Python; huge SHIFT endpoints are contracted, not literal 10^15 executed ops.',
        retainedArtifacts='None; requests/results in RAM, owned browser profile removed.')


if __name__=='__main__':unittest.main()
