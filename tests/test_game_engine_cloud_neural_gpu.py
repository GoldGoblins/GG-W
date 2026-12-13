"""Finite ternary-factor neural protocol, exact audits and opt-in hardware.

Mock results are protocol fixtures rather than GPU performance evidence.
The optional installed-browser probe owns bounded scratch through finally.
"""
from __future__ import annotations

import base64
import copy
import json
import math
import shutil
import struct
import subprocess
import threading
import time
import unittest
from unittest.mock import patch

from backend.game_engine_cloud_neural import (
    NEURAL_SCHEMA,NEURAL_KERNEL,NeuralError,allocated_bytes,decode_angles,
    encode_angles,energy_twice,reference_neural,validate_request,verify_result as audit_neural,
)
from backend.game_engine_cloud_gpu import CloudGpuError,CloudGpuSession,KERNEL,parse_request,verify_result
from tests.test_game_engine_cloud_gpu import MockRuntime,fixture,wait_idle,wait_state

def defaults(n):
    highest=max(0,(n-1).bit_length()-1)
    return [[90 if i%4==0 else 180 if (i>>max(0,highest-a))&1 else 0 for i in range(n)] for a in range(3)]

def train(n=64,*,factors=None,states=None,patterns=None):
    factors=[] if factors is None else list(factors)
    patterns=defaults(n) if patterns is None else patterns
    return dict(schema=NEURAL_SCHEMA,operation='train',neurons=n,factorCount=len(factors)//n,
        factors=encode_angles(factors),states=encode_angles([90]*n if states is None else states),
        patterns=[encode_angles(value) for value in patterns],input='',sweeps=1,threshold=0)

def recall(learned,stimulus,*,sweeps=4,threshold=0):
    return dict(schema=NEURAL_SCHEMA,operation='recall',neurons=learned['neurons'],factorCount=learned['factorCount'],
        factors=encode_angles(learned['factors']),states=encode_angles(learned['states']),patterns=[],
        input=encode_angles(stimulus),sweeps=sweeps,threshold=threshold)

def neural_passed(request,gpu_bytes=0):
    ref=reference_neural(request);n=ref['neurons']
    return dict(schema='gg.cloud-gpu.ai-result.v2',status='PASS',neurons=n,factorCount=ref['factorCount'],
        factors=encode_angles(ref['factors']),states=encode_angles(ref['states']),
        positions=base64.b64encode(struct.pack('<'+str(n*3)+'f',*ref['positions'])).decode('ascii'),
        **{key:ref[key] for key in ('neuronUpdates','factorWrites','changes','energyBefore','energyAfter')},
        neuralAllocatedBytes=allocated_bytes(request),stateUploadCount=1,factorUploadCount=1,uploadCount=5,
        computeDispatchCount=2,neuralResidentStateBytes=0,stateReused=False,neuralStateRetained=False,
        persistentSession=True,residentAfterJob=True,gpuStateBytes=gpu_bytes,deviceReleased=True,buffersReleased=True,
        adapter=dict(vendor='protocol-fixture',fallback=False),kernelWallMs=1,gpuTimingResolved=False,
        timings=dict(adapterMs=.1,allocationMs=.1,compileMs=.1,uploadMs=.1,computeWallMs=.1,projectionMs=.1,readbackMs=.1,gpuMs=None))

class NeuralRuntime(MockRuntime):
    def __init__(self,*,result=None,**options):
        super().__init__(**options);self.result=result;self.scripts=[]
    def evaluate(self,request):
        self.scripts.append(self.script_path)
        if request['schema']==NEURAL_SCHEMA:
            if self.entered:self.entered.set()
            if self.proceed:self.proceed.wait(3)
            gpu_bytes=self.last_dimensions[0]*self.last_dimensions[1]*4 if self.last_dimensions else 0
            return copy.deepcopy(self.result) if self.result is not None else neural_passed(request,gpu_bytes)
        return super().evaluate(request)

class NeuralGpuTests(unittest.TestCase):
    def test_strict_admission_before_worker_and_no_target_oracle(self):
        request=train();self.assertEqual(parse_request(json.dumps(request)),request)
        invalid=[dict(request,extra=1),dict(request,expectedAnswer=12),dict(request,neurons=True),dict(request,factorCount=True),
            dict(request,neurons=2049),dict(request,factorCount=33),dict(request,sweeps=17),dict(request,threshold=True),
            dict(request,threshold=65),dict(request,states=request['states']+'='),dict(request,factors='AA=='),
            dict(request,patterns=[]),dict(request,input=encode_angles([90]*64)),dict(request,states=encode_angles([91]*64)),
            dict(request,sweeps=2),dict(request,operation='external-code')]
        session=CloudGpuSession()
        try:
            with patch('backend.game_engine_logic_lab.BrowserGpuRuntime') as worker:
                for value in invalid:
                    with self.subTest(fields=list(value)):
                        self.assertEqual(session.request('start',json.dumps(value))['status'],'ERROR')
                worker.assert_not_called()
        finally:session.close()
        learned=reference_neural(request);bad=recall(learned,defaults(64)[0]);bad['patterns']=[encode_angles(defaults(64)[0])]
        with self.assertRaises(CloudGpuError):parse_request(json.dumps(bad))
        with self.assertRaises(CloudGpuError):parse_request('{"schema":"'+NEURAL_SCHEMA+'","schema":"'+NEURAL_SCHEMA+'"}')

    def test_dense_independent_weights_recall_and_energy(self):
        n=8;patterns=[[90 if (i+a)%5==0 else 180 if ((i+1)*(a+3))%7>2 else 0 for i in range(n)] for a in range(4)]
        learned=reference_neural(train(n,patterns=patterns))
        values=[[a//90-1 for a in row] for row in patterns]
        weights=[[0 if i==j else sum(row[i]*row[j] for row in values) for j in range(n)] for i in range(n)]
        stimulus=[0,90,180,90,0,180,90,180];state=[a//90-1 for a in stimulus]
        energies=[];threshold=1
        def energy():return -sum(weights[i][j]*state[i]*state[j] for i in range(n) for j in range(n))+2*threshold*sum(v*v for v in state)
        energies.append(energy());changes=0
        for _ in range(5):
            for i in range(n):
                field=sum(weights[i][j]*state[j] for j in range(n));next_value=1 if field>threshold else -1 if field < -threshold else 0
                changes+=next_value!=state[i];state[i]=next_value;energies.append(energy())
        request=recall(learned,stimulus,sweeps=5,threshold=threshold);actual=reference_neural(request)
        self.assertEqual(actual['states'],[(v+1)*90 for v in state]);self.assertEqual(actual['changes'],changes)
        self.assertEqual(actual['energyBefore'],energies[0]);self.assertEqual(actual['energyAfter'],energies[-1])
        self.assertTrue(all(b<=a for a,b in zip(energies,energies[1:])))
        self.assertEqual(verify_result(request,neural_passed(request))['backendMismatches'],0)

    def test_heldout_corruptions_use_learned_factors_and_zero_model_control_fails(self):
        for n in (64,256,1024,2048):
            learned=reference_neural(train(n));pattern=defaults(n)[0];stimulus=list(pattern)
            for i in range(n//10):stimulus[(i*17+3)%n]=180 if stimulus[(i*17+3)%n]!=180 else 0
            self.assertNotEqual(stimulus,pattern)
            actual=reference_neural(recall(learned,stimulus));self.assertEqual(actual['states'],pattern)
            self.assertEqual(actual['factors'],learned['factors']);self.assertLessEqual(actual['energyAfter'],actual['energyBefore'])
            zero=dict(learned,factorCount=0,factors=[])
            self.assertNotEqual(reference_neural(recall(zero,stimulus))['states'],pattern)

    def test_every_readback_component_and_exact_work_lifetime_counts_checked(self):
        learned=reference_neural(train(16));request=recall(learned,defaults(16)[0]);good=neural_passed(request)
        self.assertTrue(verify_result(request,good)['backendVerified'])
        for key in ('states','factors','positions'):
            bad=copy.deepcopy(good);raw=bytearray(base64.b64decode(bad[key]));raw[-1]^=1;bad[key]=base64.b64encode(raw).decode('ascii')
            with self.subTest(key=key):
                with self.assertRaises(CloudGpuError):verify_result(request,bad)
        for key in ('states','factors'):
            bad=copy.deepcopy(good);raw=bytearray(base64.b64decode(bad[key]));raw[-1]=90 if raw[-1]!=90 else 0
            bad[key]=base64.b64encode(raw).decode('ascii')
            with self.subTest(valid_codeword_corruption=key):
                with self.assertRaises(CloudGpuError):verify_result(request,bad)
        for key in ('neurons','factorCount','changes','energyBefore','energyAfter','neuronUpdates','factorWrites','neuralAllocatedBytes','stateUploadCount','factorUploadCount','uploadCount','computeDispatchCount'):
            bad=copy.deepcopy(good);bad[key]+=1
            with self.subTest(key=key):
                with self.assertRaises(CloudGpuError):verify_result(request,bad)
        for key,value in [('deviceReleased',False),('buffersReleased',False),('neuralStateRetained',True),('stateReused',True),('adapter',{'fallback':True}),('gpuTimingResolved',True)]:
            bad=copy.deepcopy(good);bad[key]=value
            with self.subTest(key=key):
                with self.assertRaises(CloudGpuError):verify_result(request,bad)
        bad=dict(good,status='ERROR',error='CANCELLED')
        self.assertNotIn('states',verify_result(request,bad));self.assertNotIn('factors',verify_result(request,bad))

    def test_maximum_factor_model_stays_within_existing_request_and_response_limits(self):
        n=2048;patterns=defaults(n);patterns=(patterns*11)[:32]
        request=train(n,patterns=patterns);value=neural_passed(request)
        self.assertEqual(value['factorCount'],32);self.assertEqual(len(decode_angles(value['factors'],n*32)),65536)
        self.assertLess(len(json.dumps(request)),1024*1024);self.assertLess(len(json.dumps(value)),256*1024)
        self.assertEqual(parse_request(json.dumps(request)),request)
        self.assertEqual(allocated_bytes(request),852100)
        self.assertEqual(value['factorWrites'],65536);self.assertEqual(value['neuronUpdates'],0)

    def test_stateless_neural_interleave_preserves_arithmetic_reuse_signature(self):
        runtime=NeuralRuntime();session=CloudGpuSession(runtime_factory=lambda:runtime)
        original=fixture()
        try:
            self.assertEqual(session.request('start',json.dumps(original))['status'],'RUNNING');a=wait_state(session);self.assertEqual(a['status'],'PASS')
            request=train(64);self.assertEqual(session.request('start',json.dumps(request))['status'],'RUNNING')
            result=wait_state(session);self.assertEqual(result['status'],'PASS');self.assertEqual(result['result']['gpuStateBytes'],96)
            inverse=dict(original,words=a['result']['words'],inverse=True)
            self.assertEqual(session.request('start',json.dumps(inverse))['status'],'RUNNING');result=wait_state(session)
            self.assertEqual(result['status'],'PASS');self.assertEqual(result['result']['words'],original['words']);self.assertEqual(result['result']['uploadCount'],0)
            self.assertEqual(runtime.scripts,[KERNEL,NEURAL_KERNEL,KERNEL])
        finally:session.close();wait_idle(session)

    def test_cancelled_job_cannot_publish_late_trained_model(self):
        entered,proceed=threading.Event(),threading.Event();runtime=NeuralRuntime(entered=entered,proceed=proceed)
        session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            self.assertEqual(session.request('start',json.dumps(train(64)))['status'],'RUNNING');self.assertTrue(entered.wait(2))
            session.request('cancel','');proceed.set();result=wait_state(session)
            self.assertNotEqual(result['status'],'PASS');self.assertNotIn('result',result)
        finally:proceed.set();session.close();wait_idle(session)

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_kernel_no_gpu_and_strict_validation_without_device_allocation(self):
        source="""import fs from 'node:fs';import vm from 'node:vm';
const code=fs.readFileSync('qml/components/engine/RelationCloudNeuralGPUKernel.js','utf8');
const request=JSON.parse(process.argv[1]);const context={window:{ggLogicLabConfig:request},navigator:{},performance,Uint32Array,Float32Array,Int32Array,Uint8Array,DataView,atob,btoa};
vm.runInNewContext(code,context);await Promise.resolve();console.log(JSON.stringify(context.window.ggLogicLabResult));"""
        for request,expected in [(train(8),'UNAVAILABLE'),(dict(train(8),neurons=True),'ERROR')]:
            result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source,json.dumps(request)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr);value=json.loads(result.stdout);self.assertEqual(value['status'],expected)
            self.assertTrue(value['deviceReleased']);self.assertTrue(value['buffersReleased']);self.assertNotIn('states',value)

def run_hardware_check():
    """Finite actual GPU learning/recall, exact audits and resident isolation."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from backend.game_engine_cloud_ai import AI_KERNEL
    from backend.game_engine_cloud_gpu import DYNAMICS_KERNEL
    from backend.game_engine_cloud_matrix import MATRIX_KERNEL
    from tests.test_game_engine_cloud_ai import train as train16,recall as recall16,PATTERNS
    from tests.test_game_engine_cloud_dynamics_resident import resident_fixture
    from tests.test_game_engine_cloud_matrix_gpu import matrix_fixture
    runtime=BrowserGpuRuntime(timeout_s=90,script_path=NEURAL_KERNEL);rows=[];cleanup={}
    try:
        runtime.open()
        for n in (16,64,256,2048):
            request=train(n);started=time.perf_counter();learned=verify_result(request,runtime.evaluate(request));assert learned['status']=='PASS',learned
            state=dict(neurons=n,factorCount=learned['factorCount'],factors=decode_angles(learned['factors'],n*learned['factorCount']),states=decode_angles(learned['states'],n))
            stimulus=defaults(n)[0][:]
            for i in range(max(1,n//10)):stimulus[(i*17+3)%n]=180 if stimulus[(i*17+3)%n]!=180 else 0
            request2=recall(state,stimulus);result=verify_result(request2,runtime.evaluate(request2));assert result['status']=='PASS',result
            assert decode_angles(result['states'],n)==defaults(n)[0]
            rows.append(dict(neurons=n,factorCount=result['factorCount'],derivedConnections=n*(n-1),
                trainFactorWrites=learned['factorWrites'],neuronUpdates=result['neuronUpdates'],changes=result['changes'],
                energyBefore=result['energyBefore'],energyAfter=result['energyAfter'],allocatedBytes=result['neuralAllocatedBytes'],
                trainTimings=learned['timings'],recallTimings=result['timings'],backendVerifyMs=result['backendVerifyMs'],
                combinedControllerMs=(time.perf_counter()-started)*1000,adapter=result['adapter'],runtime=result['runtime']))
        maximum_request=train(2048,patterns=(defaults(2048)*11)[:32])
        maximum_learned=verify_result(maximum_request,runtime.evaluate(maximum_request));assert maximum_learned['status']=='PASS'
        maximum_state=dict(neurons=2048,factorCount=32,factors=decode_angles(maximum_learned['factors'],65536),states=decode_angles(maximum_learned['states'],2048))
        maximum_input=defaults(2048)[0][:]
        for i in range(204):maximum_input[(i*17+3)%2048]=180 if maximum_input[(i*17+3)%2048]!=180 else 0
        maximum_request=recall(maximum_state,maximum_input,sweeps=16);maximum_start=time.perf_counter()
        maximum=verify_result(maximum_request,runtime.evaluate(maximum_request));assert maximum['status']=='PASS'
        assert decode_angles(maximum['states'],2048)==defaults(2048)[0]
        maximum_case={key:maximum[key] for key in ('neurons','factorCount','neuronUpdates','changes','energyBefore','energyAfter','neuralAllocatedBytes','timings','backendVerifyMs')}
        maximum_case.update(trainFactorWrites=65536,combinedControllerMs=(time.perf_counter()-maximum_start)*1000)
        original=fixture();runtime.script_path=KERNEL;arith=verify_result(original,runtime.evaluate(original));assert arith['status']=='PASS'
        runtime.script_path=AI_KERNEL;old_train=train16();trained=verify_result(old_train,runtime.evaluate(old_train));assert trained['status']=='PASS'
        legacy_states=list(struct.unpack('<272I',base64.b64decode(trained['degrees'],validate=True)))
        dynamics=resident_fixture(ticks=3);runtime.script_path=DYNAMICS_KERNEL;dynamic=verify_result(dynamics,runtime.evaluate(dynamics));assert dynamic['status']=='PASS'
        runtime.script_path=NEURAL_KERNEL;middle=verify_result(train(2048),runtime.evaluate(train(2048)));assert middle['gpuStateBytes']==96
        runtime.script_path=MATRIX_KERNEL;matrix=verify_result(matrix_fixture(257),runtime.evaluate(matrix_fixture(257)));assert matrix['status']=='PASS'
        runtime.script_path=AI_KERNEL;old_recall=recall16(legacy_states,3,PATTERNS[0],resume=True);old=verify_result(old_recall,runtime.evaluate(old_recall));assert old['stateReused'] and old['stateUploadCount']==0
        runtime.script_path=DYNAMICS_KERNEL;next_dynamics=dict(dynamics,resume=True,inputDegrees=list(struct.unpack('<'+str(len(dynamics['inputDegrees']))+'I',base64.b64decode(dynamic['degrees'],validate=True))))
        resumed=verify_result(next_dynamics,runtime.evaluate(next_dynamics));assert resumed['stateReused'] and resumed['uploadCount']==0
        runtime.script_path=KERNEL;inverse=dict(original,words=arith['words'],inverse=True);restored=verify_result(inverse,runtime.evaluate(inverse));assert restored['words']==original['words'] and restored['uploadCount']==0
    finally:cleanup=runtime.close()
    assert cleanup.get('scratch_cleaned') and cleanup.get('browser_stopped') and not cleanup.get('budget_check_failed'),cleanup
    return dict(status='PASS',rows=rows,maximumCase=maximum_case,legacyXYZArithmeticAIDynamicsPreserved=True,cleanup=cleanup,
        scope='Actual finite ternary factor learning/recall; modelenergy is not physical energy. Sequential firstkernel is not a GPUthroughput or LLMcapacity claim.',
        retainedArtifacts='No rawmodels/profiles/results retained; only compact scopedsummary should be saved.')

if __name__=='__main__':unittest.main()
