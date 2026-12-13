"""Finite structured-operator protocol and opt-in actual-device checks.

Mock runtimes prove routing/lifecycle invariants, not GPU speed. Hardware work
owns its existing BrowserGpuRuntime/ArtifactBudget profile and closes in finally.
Only concise summaries leave the optional hardware helper.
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

from backend.game_engine_cloud_matrix import (
    MATRIX_KERNEL, MATRIX_SCHEMA, MATRIX_FEATURE_SCHEMA, MatrixError, allocated_bytes, error_bounds,
    f32, reference_matrix, shader_moments, validate_request, request_data,
)
from backend.game_engine_cloud_gpu import CloudGpuError, CloudGpuSession, KERNEL, parse_request, verify_result
from tests.test_game_engine_cloud_gpu import MockRuntime, fixture, wait_idle, wait_state


def matrix_fixture(n=17):
    return dict(schema=MATRIX_SCHEMA,
        positions=[f32(math.sin(i*.731+a*.39)*3) for i in range(n) for a in range(3)],
        input=[f32(math.cos(i*.29)) for i in range(n)])


def pack(values):
    return base64.b64encode(struct.pack('<'+str(len(values))+'f', *values)).decode('ascii')


def feature_fixture(n=17,channels=32):
    return dict(schema=MATRIX_FEATURE_SCHEMA,count=n,channels=channels,
        features=pack([f32(math.sin((i+1)*(a+1)*.071+a*.39)+.25*math.cos(i*i*.037+a*a*.13)) for i in range(n) for a in range(channels)]),
        input=pack([f32(math.cos(i*.29)) for i in range(n)]))


def matrix_passed(request, gpu_bytes=0):
    """Independent numeric/protocol fixture, never evidence of GPU execution."""
    moment=shader_moments(request);p,x,n,d=request_data(request)
    output=[f32(math.fsum(p[d*i+a]*moment[a] for a in range(d))) for i in range(n)]
    result=dict(schema='gg.cloud-gpu.matrix-result.v'+('2' if request['schema']==MATRIX_FEATURE_SCHEMA else '1'),status='PASS',count=n,output=pack(output),moments=moment,
        matrixAllocatedBytes=allocated_bytes(n,d), computeDispatchCount=3, deviceReleased=True, buffersReleased=True,
        persistentSession=True, residentAfterJob=True, gpuStateBytes=gpu_bytes,
        adapter=dict(vendor='protocol-fixture',fallback=False), kernelWallMs=1, gpuTimingResolved=False,
        timings=dict(adapterMs=.1,allocationMs=.1,compileMs=.1,uploadMs=.1,computeWallMs=.1,readbackMs=.1,gpuMs=None,cpuReferenceMs=0))
    if request['schema']==MATRIX_FEATURE_SCHEMA:result['channels']=d
    return result


class MatrixRuntime(MockRuntime):
    def __init__(self, *, matrix_result=None, **options):
        super().__init__(**options); self.matrix_result=matrix_result; self.scripts=[]; self.matrix_runs=0

    def evaluate(self, request):
        self.scripts.append(self.script_path)
        if request['schema'] in (MATRIX_SCHEMA,MATRIX_FEATURE_SCHEMA):
            self.matrix_runs+=1
            if self.entered: self.entered.set()
            if self.proceed: self.proceed.wait(3)
            size=self.last_dimensions[0]*self.last_dimensions[1]*4 if self.last_dimensions else 0
            return copy.deepcopy(self.matrix_result) if self.matrix_result is not None else matrix_passed(request,size)
        return super().evaluate(request)


class RelationMatrixGpuTests(unittest.TestCase):
    def test_packed_32channel_admission_and_output_audit(self):
        for n,d in ((1,1),(16,32),(257,24)):
            request=feature_fixture(n,d);self.assertEqual(parse_request(json.dumps(request)),request)
            result=verify_result(request,matrix_passed(request));self.assertTrue(result['backendVerified'])
            self.assertEqual(result['channels'],d);self.assertEqual(len(result['moments']),d)
        request=feature_fixture(7);invalid=[dict(request,count=True),dict(request,channels=True),dict(request,channels=33),
            dict(request,count=8193),dict(request,extra=1),dict(request,features=request['features']+'='),
            dict(request,input=pack([float('nan')]*7)),dict(request,features=pack([17]*224))]
        for value in invalid:
            with self.subTest(value=list(value)):
                with self.assertRaises(CloudGpuError):parse_request(json.dumps(value))
        value=matrix_passed(request);value['channels']=31
        with self.assertRaises(CloudGpuError):verify_result(request,value)
        value=matrix_passed(request);value['moments'][16]+=1
        with self.assertRaises(CloudGpuError):verify_result(request,value)

    def test_packed_full_size_exceeds_old_limit_with_bounded_new_admission(self):
        request=feature_fixture(8192);raw=json.dumps(request,separators=(',',':'))
        self.assertGreater(len(raw),1024*1024);self.assertLess(len(raw),2*1024*1024)
        self.assertEqual(parse_request(raw)['count'],8192)
        old=dict(schema=MATRIX_SCHEMA,input=[0],positions=[0,0,0]);old_raw=json.dumps(old)+' '*(1024*1024)
        with self.assertRaises(CloudGpuError):parse_request(old_raw)
        self.assertEqual(allocated_bytes(8192,32),1151280)

    def test_channel_information_outside_xyz_changes_relation_and_native_route(self):
        n,d=32,32;features=[float(i==a) for i in range(n) for a in range(d)]
        request=dict(schema=MATRIX_FEATURE_SCHEMA,count=n,channels=d,features=pack(features),input=pack([1]*n))
        reference=reference_matrix(request);self.assertEqual(reference['output'],[1]*n)
        result=verify_result(request,matrix_passed(request));self.assertEqual(result['backendMismatches'],0)
        runtime=MatrixRuntime();session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            self.assertEqual(session.request('start',json.dumps(request))['status'],'RUNNING')
            value=wait_state(session);self.assertEqual(value['status'],'PASS');self.assertEqual(value['result']['channels'],32)
            self.assertEqual(runtime.scripts,[MATRIX_KERNEL])
        finally:session.close();wait_idle(session)

    def test_strict_canonical_float32_and_shape_admission_precedes_worker(self):
        valid=matrix_fixture(); self.assertEqual(parse_request(json.dumps(valid)),valid)
        invalid=[dict(valid,extra=1),dict(valid,expectedAnswer=12),dict(valid,positions=valid['positions'][:-1]),
            dict(valid,input=[]),dict(valid,input=[0]*8193,positions=[0]*24579),dict(valid,positions=[True]*51),
            dict(valid,input=[True]*17),dict(valid,input=[float('nan')]*17),dict(valid,input=[1.0001]*17),
            dict(valid,input=[.1]*17),dict(valid,positions=[16.01]*51),dict(valid,positions=[None]*51),
            dict(valid,input='bad'),dict(valid,positions='bad'),dict(valid,input=[[0]]*17),dict(valid,input=[10**400]*17)]
        session=CloudGpuSession()
        try:
            with patch('backend.game_engine_logic_lab.BrowserGpuRuntime') as runtime:
                for i,request in enumerate(invalid):
                    with self.subTest(case=i):self.assertEqual(session.request('start',json.dumps(request))['status'],'ERROR')
                runtime.assert_not_called()
        finally:session.close()
        with self.assertRaises(CloudGpuError):parse_request('{"schema":"'+MATRIX_SCHEMA+'","input":[0],"input":[1],"positions":[0,0,0]}')

    def test_full_size_payload_and_results_fit_existing_ipc_limits(self):
        request=matrix_fixture(8192);raw=json.dumps(request,separators=(',',':'))
        self.assertLess(len(raw.encode()),1024*1024);self.assertGreater(len(raw),65536)
        self.assertEqual(len(parse_request(raw)['input']),8192)
        value=verify_result(request,matrix_passed(request))
        self.assertLess(len(json.dumps(value).encode()),256*1024)
        self.assertTrue(value['backendVerified']);self.assertEqual(value['count'],8192)

    def test_float64_reference_matches_independently_materialized_small_matrix(self):
        request=matrix_fixture(29);p=request['positions'];x=request['input'];ref=reference_matrix(request)
        for i in range(29):
            row=[sum(p[3*i+a]*p[3*j+a] for a in range(3)) for j in range(29)]
            expected=math.fsum(row[j]*x[j] for j in range(29))
            self.assertAlmostEqual(ref['output'][i],expected,places=11)
        result=verify_result(request,matrix_passed(request));self.assertEqual(result['backendMismatches'],0)

    def test_zero_and_cancelled_moments_use_absolute_not_relative_tolerances(self):
        n=4096;request=dict(schema=MATRIX_SCHEMA,positions=[16,8,-4]*n,input=[1,-1]*(n//2))
        self.assertEqual(reference_matrix(request)['moments'],[0,0,0])
        result=verify_result(request,matrix_passed(request));self.assertEqual(result['maxAbsoluteError'],0)
        for key in ('moments','output'):
            broken=matrix_passed(request)
            if key=='moments':broken[key][0]=f32(.01)
            else:broken[key]=pack([.01]*n)
            with self.assertRaises(CloudGpuError):verify_result(request,broken)

    def test_precision_bound_includes_subnormal_flushing(self):
        tiny=2**-140;request=dict(schema=MATRIX_SCHEMA,positions=[tiny,-tiny,tiny]*3,input=[tiny]*3)
        self.assertEqual(shader_moments(request),[0,0,0]);result=verify_result(request,matrix_passed(request))
        self.assertTrue(result['backendVerified']);self.assertGreater(error_bounds(request)['output'][0],0)

    def test_corrupted_output_or_moments_and_unverified_metadata_are_rejected(self):
        request=matrix_fixture();mutations=[
            lambda v:v.update(schema='wrong'),lambda v:v.update(count=True),lambda v:v.update(count=16),
            lambda v:v.update(output=pack([float('nan')]*17)),lambda v:v.update(output=pack([0]*17)),
            lambda v:v.update(output=v['output']+'\n'),lambda v:v.update(moments=[0,0,0]),
            lambda v:v.update(moments=[True,0,0]),lambda v:v.update(matrixAllocatedBytes=0),
            lambda v:v.update(matrixAllocatedBytes=True),lambda v:v.update(computeDispatchCount=True),
            lambda v:v.update(computeDispatchCount=1),lambda v:v.update(deviceReleased=False),
            lambda v:v.update(buffersReleased=False),lambda v:v.update(persistentSession=False),
            lambda v:v.update(residentAfterJob=False),lambda v:v.update(gpuStateBytes=True),
            lambda v:v['adapter'].update(fallback=True),lambda v:v['timings'].update(cpuReferenceMs=1),
            lambda v:v['timings'].update(gpuMs=float('nan')),lambda v:v['timings'].update(gpuMs=0),lambda v:v['timings'].update(computeWallMs=-1),
            lambda v:v.update(gpuTimingResolved=True),lambda v:v.update(kernelWallMs=False)]
        for i,mutate in enumerate(mutations):
            value=matrix_passed(request);mutate(value)
            with self.subTest(case=i):
                with self.assertRaises(CloudGpuError):verify_result(request,value)
        value=verify_result(request,dict(status='CANCELLED',output='drop',moments=[0,0,0]))
        self.assertNotIn('output',value);self.assertNotIn('moments',value)

    def test_matrix_interleave_preserves_arithmetic_signature_and_zero_upload_inverse(self):
        runtime=MatrixRuntime();session=CloudGpuSession(runtime_factory=lambda:runtime);original=fixture()
        try:
            session.request('start',json.dumps(original));first=wait_state(session);self.assertEqual(first['status'],'PASS')
            signature=session._retained_signature
            for n in (1,257):
                self.assertEqual(session.request('start',json.dumps(matrix_fixture(n)))['status'],'RUNNING')
                value=wait_state(session);self.assertEqual(value['status'],'PASS');self.assertEqual(value['result']['gpuStateBytes'],96)
                self.assertEqual(session._retained_signature,signature)
            inverse=dict(original,words=first['result']['words'],inverse=True)
            session.request('start',json.dumps(inverse));last=wait_state(session)
            self.assertEqual(last['result']['words'],original['words']);self.assertTrue(last['result']['stateReused'])
            self.assertEqual(last['result']['uploadCount'],0);self.assertEqual(runtime.scripts,[KERNEL,MATRIX_KERNEL,MATRIX_KERNEL,KERNEL])
        finally:session.close();wait_idle(session)
        self.assertEqual(runtime.closes,1)

    def test_cancelled_matrix_never_publishes_late_output(self):
        entered,proceed=threading.Event(),threading.Event();runtime=MatrixRuntime(entered=entered,proceed=proceed)
        session=CloudGpuSession(runtime_factory=lambda:runtime)
        try:
            session.request('start',json.dumps(matrix_fixture()));self.assertTrue(entered.wait(2))
            self.assertEqual(session.cancel()['status'],'CANCELLED');proceed.set();wait_idle(session)
            self.assertEqual(session.status()['status'],'CANCELLED');self.assertNotIn('result',session.status())
        finally:proceed.set();session.close();wait_idle(session)

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_kernel_no_gpu_path_and_strict_validation_without_allocations(self):
        script="""
const fs=require('fs'),vm=require('vm');(async()=>{
let last;for(const value of [JSON.parse(process.argv[2]),{...JSON.parse(process.argv[2]),input:[true]}]){
 const c={window:{ggLogicLabConfig:value},navigator:{},performance:{now:()=>1},console};vm.createContext(c);
 await vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);last=c.window.ggLogicLabResult;
 if(value.input[0]===true){if(last.status!=='ERROR')throw Error('BAD_ADMISSION');}
 else if(last.status!=='UNAVAILABLE')throw Error('EXPECTED_NO_GPU');
}process.stdout.write(JSON.stringify({status:'PASS'}));})();
"""
        result=subprocess.run([shutil.which('node'),'-e',script,str(MATRIX_KERNEL),json.dumps(matrix_fixture(1))],capture_output=True,timeout=10,check=True)
        self.assertEqual(json.loads(result.stdout),dict(status='PASS'))


def run_hardware_check():
    """Real WGSL, full-vector audit, dense small oracle, and resident isolation."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from backend.game_engine_cloud_ai import AI_KERNEL
    from tests.test_game_engine_cloud_ai import train, recall, PATTERNS
    from backend.game_engine_cloud_gpu import DYNAMICS_KERNEL
    from tests.test_game_engine_cloud_dynamics_resident import resident_fixture
    runtime=BrowserGpuRuntime(timeout_s=90,script_path=MATRIX_KERNEL);rows=[];cleanup={}
    try:
        runtime.open()
        for n in (1,16,257,2048,8192):
            request=matrix_fixture(n);began=time.perf_counter();value=verify_result(request,runtime.evaluate(request))
            assert value['status']=='PASS',value.get('error');assert value['adapter']['fallback'] is False
            if n==16:
                p=request['positions'];actual=struct.unpack('<16f',base64.b64decode(value['output'],validate=True))
                dense=[math.fsum(math.fsum(p[3*i+a]*p[3*j+a] for a in range(3))*request['input'][j] for j in range(16)) for i in range(16)]
                bounds=error_bounds(request)['output'];assert all(abs(a-b)<=c for a,b,c in zip(actual,dense,bounds))
            rows.append(dict(count=n,derivedEntries=n*n,allocatedBytes=value['matrixAllocatedBytes'],timings=value['timings'],
                backendVerifyMs=value['backendVerifyMs'],controllerMs=(time.perf_counter()-began)*1000,
                maxAbsoluteError=value['maxAbsoluteError'],maxAllowedError=value['maxAllowedError'],
                adapter=value['adapter'],runtime=value['runtime'],deviceReleased=value['deviceReleased'],buffersReleased=value['buffersReleased']))
        cancellation=dict(schema=MATRIX_SCHEMA,positions=[16,8,-4]*4096,input=[1,-1]*2048)
        cancelled=verify_result(cancellation,runtime.evaluate(cancellation));assert cancelled['maxAbsoluteError']==0
        original=fixture();runtime.script_path=KERNEL;arith=verify_result(original,runtime.evaluate(original));assert arith['status']=='PASS'
        runtime.script_path=AI_KERNEL;trained=verify_result(train(),runtime.evaluate(train()));assert trained['status']=='PASS'
        ai_state=list(struct.unpack('<272I',base64.b64decode(trained['degrees'],validate=True)))
        dynamics=resident_fixture(ticks=3);runtime.script_path=DYNAMICS_KERNEL
        dynamic_first=verify_result(dynamics,runtime.evaluate(dynamics));assert dynamic_first['status']=='PASS'
        runtime.script_path=MATRIX_KERNEL;middle=verify_result(matrix_fixture(8192),runtime.evaluate(matrix_fixture(8192)));assert middle['gpuStateBytes']==96
        runtime.script_path=AI_KERNEL;ai_request=recall(ai_state,3,PATTERNS[0],resume=True)
        ai_result=verify_result(ai_request,runtime.evaluate(ai_request));assert ai_result['stateReused'] and ai_result['stateUploadCount']==0
        runtime.script_path=DYNAMICS_KERNEL
        dynamic_next=dict(dynamics,resume=True,inputDegrees=list(struct.unpack('<'+str(len(dynamics['inputDegrees']))+'I',base64.b64decode(dynamic_first['degrees'],validate=True))))
        resumed=verify_result(dynamic_next,runtime.evaluate(dynamic_next));assert resumed['stateReused'] and resumed['uploadCount']==0
        runtime.script_path=KERNEL;inverse=dict(original,words=arith['words'],inverse=True)
        restored=verify_result(inverse,runtime.evaluate(inverse));assert restored['words']==original['words'] and restored['uploadCount']==0
    finally:cleanup=runtime.close()
    assert cleanup.get('browser_stopped') and cleanup.get('scratch_cleaned') and not cleanup.get('budget_check_failed'),cleanup
    return dict(status='PASS',rows=rows,cancellationOutputExactZero=True,dense16ReferenceChecked=True,
        retainedArithmeticAIAndDynamicsUnchanged=True,cleanup=cleanup,
        scope='Rank<=3 Gram operator only; no N-squared allocation, independent arbitrary weights, AI capacity or energy claim.',
        retainedArtifacts='None; requests, results and model states stay in RAM. Owned browser profile cleaned in finally.')


def run_feature_hardware_check():
    """Finite actual 32-channel shaders, full audits and resident isolation."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from backend.game_engine_cloud_ai import AI_KERNEL
    from tests.test_game_engine_cloud_ai import train, recall, PATTERNS
    from backend.game_engine_cloud_gpu import DYNAMICS_KERNEL
    from tests.test_game_engine_cloud_dynamics_resident import resident_fixture
    runtime=BrowserGpuRuntime(timeout_s=90,script_path=MATRIX_KERNEL);rows=[];cleanup={}
    try:
        runtime.open()
        for n in (16,257,2048,8192):
            request=feature_fixture(n);began=time.perf_counter();value=verify_result(request,runtime.evaluate(request))
            assert value['status']=='PASS',value.get('error');assert value['adapter']['fallback'] is False
            if n==16:
                p,x,_,d=request_data(request);actual=struct.unpack('<16f',base64.b64decode(value['output'],validate=True))
                dense=[math.fsum(math.fsum(p[d*i+a]*p[d*j+a] for a in range(d))*x[j] for j in range(n)) for i in range(n)]
                assert all(abs(a-b)<=c for a,b,c in zip(actual,dense,error_bounds(request)['output']))
            rows.append(dict(count=n,channels=32,derivedEntries=n*n,allocatedBytes=value['matrixAllocatedBytes'],timings=value['timings'],
                backendVerifyMs=value['backendVerifyMs'],controllerMs=(time.perf_counter()-began)*1000,
                maxAbsoluteError=value['maxAbsoluteError'],maxAllowedError=value['maxAllowedError'],computeDispatchCount=value['computeDispatchCount'],
                adapter=value['adapter'],runtime=value['runtime'],deviceReleased=value['deviceReleased'],buffersReleased=value['buffersReleased']))
        original=fixture();runtime.script_path=KERNEL;arith=verify_result(original,runtime.evaluate(original));assert arith['status']=='PASS'
        runtime.script_path=AI_KERNEL;trained=verify_result(train(),runtime.evaluate(train()));assert trained['status']=='PASS'
        ai_state=list(struct.unpack('<272I',base64.b64decode(trained['degrees'],validate=True)))
        dynamics=resident_fixture(ticks=3);runtime.script_path=DYNAMICS_KERNEL
        dynamic_first=verify_result(dynamics,runtime.evaluate(dynamics));assert dynamic_first['status']=='PASS'
        runtime.script_path=MATRIX_KERNEL;middle=verify_result(feature_fixture(257),runtime.evaluate(feature_fixture(257)));assert middle['gpuStateBytes']==96
        # A legacy XYZ request remains valid after the generic shader path.
        legacy=verify_result(matrix_fixture(257),runtime.evaluate(matrix_fixture(257)));assert legacy['status']=='PASS'
        runtime.script_path=AI_KERNEL;ai_request=recall(ai_state,3,PATTERNS[0],resume=True)
        ai_result=verify_result(ai_request,runtime.evaluate(ai_request));assert ai_result['stateReused'] and ai_result['stateUploadCount']==0
        runtime.script_path=DYNAMICS_KERNEL
        dynamic_next=dict(dynamics,resume=True,inputDegrees=list(struct.unpack('<'+str(len(dynamics['inputDegrees']))+'I',base64.b64decode(dynamic_first['degrees'],validate=True))))
        resumed=verify_result(dynamic_next,runtime.evaluate(dynamic_next));assert resumed['stateReused'] and resumed['uploadCount']==0
        runtime.script_path=KERNEL;inverse=dict(original,words=arith['words'],inverse=True)
        restored=verify_result(inverse,runtime.evaluate(inverse));assert restored['words']==original['words'] and restored['uploadCount']==0
    finally:cleanup=runtime.close()
    assert cleanup.get('browser_stopped') and cleanup.get('scratch_cleaned') and not cleanup.get('budget_check_failed'),cleanup
    return dict(status='PASS',rows=rows,dense16ReferenceChecked=True,legacyXYZUnchanged=True,
        retainedArithmeticAIAndDynamicsUnchanged=True,cleanup=cleanup,
        scope='32-channel structured operator only; finite precision/rank, no arbitrary independent N-squared weights or energy claim.',
        retainedArtifacts='No raw payloads or browser profiles retained; owned scratch cleaned in finally.')


if __name__=='__main__':
    unittest.main()
