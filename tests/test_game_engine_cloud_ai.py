"""Finite learned geometry, held-out corruption tests and independent GPU audit.

Node/CPU checks make no GPU-performance claim. run_hardware_check is opt-in and
owns its bounded BrowserGpuRuntime/ArtifactBudget profile through finally.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import struct
import subprocess
import time
import unittest

from backend.game_engine_cloud_ai import AI_SCHEMA,AI_KERNEL,AIError,reference_ai,validate_request,verify_result

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
PATTERNS=[[int(v) for v in s] for s in ('0000000011111111','0000111100001111','0011001100110011')]

def initial():
    return [180]*256+[0]*16

def train(states=None,count=0,patterns=None,resume=False):
    return dict(schema=AI_SCHEMA,operation='train',resume=resume,neurons=16,scale=360,
        states=initial() if states is None else list(states),trainedPatterns=count,
        patterns=copy.deepcopy(PATTERNS if patterns is None else patterns),input=[],sweeps=1)

def recall(states,count,stimulus,sweeps=4,resume=False):
    return dict(schema=AI_SCHEMA,operation='recall',resume=resume,neurons=16,scale=360,
        states=list(states),trainedPatterns=count,patterns=[],input=list(stimulus),sweeps=sweeps)

def pack(values,code):
    return base64.b64encode(struct.pack('<'+str(len(values))+code,*values)).decode('ascii')

def passed(request,*,runs=1):
    """Protocol fixture, produced by independent native rules; not GPU evidence."""
    state=reference_ai(request)
    return dict(schema='gg.cloud-gpu.ai-result.v1',status='PASS',
        configuration=dict(operation=request['operation'],resume=request['resume'],neurons=16,scale=360,
                           sweeps=request['sweeps'],count=272,inputTrainedPatterns=request['trainedPatterns']),
        degrees=pack(state['degrees'],'I'),positions=pack(state['positions'],'f'),trainedPatterns=state['trainedPatterns'],
        neuronUpdates=state['neuronUpdates'],trainingWeightUpdates=state['trainingWeightUpdates'],
        persistentSession=True,residentAfterJob=True,aiStateRetained=True,deviceReleased=False,temporaryBuffersReleased=True,
        stateReused=request['resume'],aiResidentStateBytes=1088,aiAllocatedBytes=3968,gpuStateBytes=0,
        stateUploadCount=int(not request['resume']),sessionRuns=runs,cumulativeStateUploads=1,
        computeDispatchCount=1,projectionDispatchCount=1,hostTransfersBetweenSteps=0,
        aiTransientBufferBytes=32+max(4,len(request['patterns'])*64)+64+3264+1088+3264+32,
        adapter=dict(vendor='protocol-fixture',fallback=False),kernelWallMs=1,
        timings=dict(adapterMs=.1,allocationMs=.1,compileMs=.1,uploadMs=.1,computeWallMs=.1,
                     projectionMs=.1,readbackMs=.1,gpuMs=.01,cpuReferenceMs=0),gpuTimingResolved=False)

def energy(state):
    bipolar=[1 if a==180 else -1 for a in state[256:]]
    return -sum((state[i*16+j]-180)*bipolar[i]*bipolar[j] for i in range(16) for j in range(16))/2

@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudAITests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',
            "import assert from 'node:assert/strict';import * as A from './qml/components/engine/RelationCloudAI.js';\n"+source],
            cwd=PROJECT,capture_output=True,text=True,timeout=25)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_training_changes_geometric_weights_by_independent_outer_products(self):
        request=train();before=copy.deepcopy(request);actual=reference_ai(request)
        for i in range(16):
            for j in range(16):
                expected=0 if i==j else sum((2*p[i]-1)*(2*p[j]-1) for p in PATTERNS)
                self.assertEqual(actual['degrees'][i*16+j]-180,expected)
        self.assertEqual(request,before);self.assertEqual(actual['trainingWeightUpdates'],720)
        self.assertEqual(actual['trainedPatterns'],3);self.assertEqual(actual['neuronUpdates'],0)
        js=self.run_js("const r=A.createTrainRequest();const result=A.referenceAI(r);console.log(JSON.stringify({request:r,...result,degrees:[...result.degrees],positions:[...result.positions]}));")
        self.assertEqual(js['request'],request);self.assertEqual(js['degrees'],actual['degrees']);self.assertEqual(js['positions'],actual['positions'])

    def test_all_unseen_one_and_two_bit_corruptions_recover_from_weights_only(self):
        learned=reference_ai(train());checked=0
        for pattern in PATTERNS:
            for amount in (1,2):
                for indices in itertools.combinations(range(16),amount):
                    stimulus=list(pattern)
                    for i in indices: stimulus[i]^=1
                    self.assertNotIn(stimulus,PATTERNS)
                    request=recall(learned['degrees'],3,stimulus);self.assertEqual(request['patterns'],[])
                    result=reference_ai(request)
                    self.assertEqual([a//180 for a in result['degrees'][256:]],pattern)
                    self.assertEqual(result['degrees'][:256],learned['degrees'][:256]);checked+=1
        self.assertEqual(checked,408)
        self.run_js("""
const learned=A.referenceAI(A.createTrainRequest());let checked=0;
for(const p of A.DEFAULT_PATTERNS)for(let i=0;i<16;i++)for(let j=i;j<16;j++){
 const input=[...p];input[i]^=1;if(i!==j)input[j]^=1;
 const r=A.createRecallRequest({states:learned.degrees,trainedPatterns:3,input});
 const out=A.referenceAI(r);assert.deepEqual(A.readGeometry(out.positions).bits,p);assert.equal(r.patterns.length,0);checked++;
}assert.equal(checked,408);
""")

    def test_zero_memory_control_and_spurious_attractor_limit_the_claim(self):
        stimulus=list(PATTERNS[0]);stimulus[2]^=1
        empty=reference_ai(recall(initial(),0,stimulus))
        self.assertEqual([a//180 for a in empty['degrees'][256:]],stimulus)
        self.assertNotEqual(stimulus,PATTERNS[0])
        learned=reference_ai(train())
        mixture=[int(sum(p[i] for p in PATTERNS)>=2) for i in range(16)]
        self.assertNotIn(mixture,PATTERNS)
        spurious=reference_ai(recall(learned['degrees'],3,mixture))
        self.assertEqual([a//180 for a in spurious['degrees'][256:]],mixture)
        # A stable output is not proof of recognition or general intelligence.

    def test_sequential_recall_matches_independent_neuron_update_and_decreases_model_energy(self):
        trained=reference_ai(train());stimulus=list(PATTERNS[1]);stimulus[0]^=1;stimulus[5]^=1
        request=recall(trained['degrees'],3,stimulus,sweeps=1)
        state=list(trained['degrees']);state[256:]=[b*180 for b in stimulus];previous=energy(state)
        for i in range(16):
            field=sum((state[i*16+j]-180)*(2*(state[256+j]//180)-1) for j in range(16))
            if field: state[256+i]=180 if field>0 else 0
            current=energy(state);self.assertLessEqual(current,previous);previous=current
        self.assertEqual(reference_ai(request)['degrees'],state)

    def test_incremental_training_matches_single_batch_and_respects_capacity_bound(self):
        first=reference_ai(train(patterns=PATTERNS[:1]));second=reference_ai(train(first['degrees'],1,PATTERNS[1:],True))
        self.assertEqual(second['degrees'],reference_ai(train())['degrees']);self.assertEqual(second['trainedPatterns'],3)
        full=reference_ai(train(patterns=[PATTERNS[0]]*32))
        self.assertEqual(max(full['degrees'][:256]),212);self.assertEqual(min(full['degrees'][:256]),148)
        with self.assertRaises(AIError): validate_request(train(full['degrees'],32,[PATTERNS[1]],True))

    def test_geometry_reader_ignores_retained_state_and_changes_when_coordinates_change(self):
        self.run_js("""
const trained=A.referenceAI(A.createTrainRequest()),input=[...A.DEFAULT_PATTERNS[0]];input[3]^=1;
const recalled=A.referenceAI(A.createRecallRequest({states:trained.degrees,trainedPatterns:3,input}));
const xyz=new Float32Array(recalled.positions),before=new Float32Array(xyz),expected=A.DEFAULT_PATTERNS[0].join('');
Object.defineProperty(A.DEFAULT_PATTERNS,'0',{get(){throw Error('prototype must not be read');}});
const poison={get states(){throw Error('state must not be read');},get input(){throw Error('input must not be read');}};
assert.equal(A.readGeometry(xyz,poison).text,expected);
assert.deepEqual(xyz,before);const at=256*3;xyz[at]*=-1;xyz[at+1]*=-1;
assert.notEqual(A.readGeometry(xyz,poison).text,expected);
assert.deepEqual(A.readGeometry(recalled.positions).weights,Array.from(trained.degrees.slice(0,256),a=>a-180));
const bad=new Float32Array(recalled.positions);bad[0]=NaN;assert.throws(()=>A.readGeometry(bad),/AI_GEOMETRY_INVALID/);
""")

    def test_strict_request_contract_parsing_and_canonical_transport(self):
        valid=train();invalid=[dict(valid,answer='ignored'),dict(valid,operation='generate'),dict(valid,resume=1),
            dict(valid,neurons=True),dict(valid,scale=180),dict(valid,sweeps=2),dict(valid,trainedPatterns=True),
            dict(valid,patterns=[]),dict(valid,patterns=[[False]*16]),dict(valid,patterns=[[]]),
            dict(valid,input=[0]*16),dict(valid,states=[180]*256+[90]+[0]*15),dict(valid,trainedPatterns=33)]
        r=recall(initial(),0,PATTERNS[0]);invalid += [dict(r,patterns=PATTERNS),dict(r,sweeps=0),dict(r,input=[0]*15)]
        for value in invalid:
            with self.subTest(value={k:v for k,v in value.items() if k not in ('states','patterns','input')}):
                with self.assertRaises(AIError): validate_request(value)
        self.run_js("""
assert.deepEqual(A.parseInput('0000 0000 1111 1111'),A.DEFAULT_PATTERNS[0]);
assert.equal(A.parsePatterns('0000000011111111\\n0000111100001111').length,2);
for(const text of ['', '01', '000000001111111X'])assert.throws(()=>A.parseInput(text));
assert.throws(()=>A.createRecallRequest(),/AI_PATTERNS?_INVALID/);
const run=A.referenceAI(A.createTrainRequest());assert.deepEqual(A.decodeDegrees(A.encodeDegrees(run.degrees),272),run.degrees);
assert.deepEqual(A.decodeCoordinates(A.encodeCoordinates(run.positions),272),run.positions);
assert.throws(()=>A.validateRequest({...A.createTrainRequest(),expectedAnswer:1}),/AI_REQUEST_FIELDS_INVALID/);
assert.throws(()=>A.decodeDegrees('AAAA',272));
""")

    def test_audit_rejects_false_weights_geometry_flags_counters_and_timing(self):
        request=train();good=verify_result(request,passed(request));self.assertTrue(good['backendVerified'])
        mutations=[lambda r:r.update(schema='wrong'),lambda r:r.update(degrees=pack(initial(),'I')),
            lambda r:r.update(positions=pack([0]*816,'f')),lambda r:r.update(positions=pack([float('nan')]*816,'f')),
            lambda r:r.update(trainedPatterns=0),lambda r:r.update(aiStateRetained=False),lambda r:r.update(deviceReleased=True),
            lambda r:r.update(temporaryBuffersReleased=False),lambda r:r.update(stateUploadCount=0),
            lambda r:r.update(aiTransientBufferBytes=0),lambda r:r.update(aiAllocatedBytes=0),
            lambda r:r.update(computeDispatchCount=True),lambda r:r.update(hostTransfersBetweenSteps=False),
            lambda r:r['configuration'].update(resume=0),lambda r:r['configuration'].update(sweeps=True),
            lambda r:r['adapter'].update(fallback=True),lambda r:r['timings'].update(cpuReferenceMs=1),
            lambda r:r['timings'].update(gpuMs=float('nan')),lambda r:r.update(gpuTimingResolved=True)]
        for i,mutate in enumerate(mutations):
            value=passed(request);mutate(value)
            with self.subTest(index=i):
                with self.assertRaises(AIError): verify_result(request,value)
        failure=verify_result(request,dict(status='CANCELLED',degrees='drop',positions='drop'))
        self.assertNotIn('degrees',failure);self.assertNotIn('positions',failure)

    def test_browser_admission_matches_native_and_has_no_unavailable_cpu_fallback(self):
        script="""
const fs=require('fs'),vm=require('vm');(async()=>{
const c={window:{ggLogicLabConfig:JSON.parse(process.argv[2])},navigator:{},performance,Uint32Array,Int32Array,Uint8Array,DataView};
vm.createContext(c);await vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);
let bad=false;try{c.window.ggCloudAIHelpers.validateRequest({...c.window.ggLogicLabConfig,expectedAnswer:0});}catch{bad=true;}
process.stdout.write(JSON.stringify({status:c.window.ggLogicLabResult.status,bad}));})();
"""
        result=subprocess.run([NODE,'-e',script,str(AI_KERNEL),json.dumps(train())],capture_output=True,timeout=15,check=True)
        self.assertEqual(json.loads(result.stdout),dict(status='UNAVAILABLE',bad=True))

def run_hardware_check():
    """Opt-in actual-device learned-memory audit; raw examples/state stay in RAM."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from backend.game_engine_cloud_gpu import KERNEL,HASH_KERNEL,verify_result as verify_legacy
    from tests.test_game_engine_cloud_gpu import fixture as arithmetic_fixture
    from tests.test_game_engine_cloud_gpu_hash import hash_fixture
    runtime=BrowserGpuRuntime(timeout_s=60,script_path=AI_KERNEL);rows=[];checked=0
    source_paths=['qml/components/engine/RelationCloudAI.js','qml/components/engine/RelationCloudAIGPUKernel.js','backend/game_engine_cloud_ai.py','tests/test_game_engine_cloud_ai.py']
    versions={name:hashlib.sha256((PROJECT/name).read_bytes()).hexdigest() for name in source_paths}
    def run(request):
        start=time.perf_counter();value=verify_result(request,runtime.evaluate(request))
        assert value['status']=='PASS',value.get('error');assert value['adapter']['fallback'] is False
        rows.append(dict(operation=request['operation'],resume=request['resume'],trainedPatterns=value['trainedPatterns'],
            sessionRuns=value['sessionRuns'],stateUploadCount=value['stateUploadCount'],
            cumulativeStateUploads=value['cumulativeStateUploads'],timings=value['timings'],backendVerifyMs=value['backendVerifyMs'],
            wholeMs=(time.perf_counter()-start)*1000,adapter=value['adapter'],runtime=value['runtime'],
            aiAllocatedBytes=value['aiAllocatedBytes'],aiTransientBufferBytes=value['aiTransientBufferBytes'],
            aiStateRetained=value['aiStateRetained'],deviceReleased=value['deviceReleased']))
        state=list(struct.unpack('<272I',base64.b64decode(value['degrees'],validate=True)))
        return value,state
    try:
        runtime.open();stimulus=list(PATTERNS[0]);stimulus[3]^=1
        _,empty=run(recall(initial(),0,stimulus));assert [a//180 for a in empty[256:]]==stimulus
        _,state=run(train())
        for pattern in PATTERNS:
            for flips in [(1,),(2,7)]:
                stimulus=list(pattern)
                for i in flips: stimulus[i]^=1
                _,state=run(recall(state,3,stimulus,resume=True))
                assert [a//180 for a in state[256:]]==pattern;checked+=1
        _,state=run(train(state,3,[PATTERNS[0]],resume=True))
        # Each retained device belongs to its own model. Existing arithmetic
        # and a transient hash job must leave the learned model unchanged.
        arithmetic=arithmetic_fixture();runtime.script_path=KERNEL
        computed=verify_legacy(arithmetic,runtime.evaluate(arithmetic));assert computed['status']=='PASS'
        runtime.script_path=AI_KERNEL
        ai_value,state=run(recall(state,4,PATTERNS[1],resume=True));assert ai_value['gpuStateBytes']==96
        runtime.script_path=HASH_KERNEL
        hashed=verify_legacy(hash_fixture(),runtime.evaluate(hash_fixture()));assert hashed['status']=='PASS'
        runtime.script_path=KERNEL
        inverse=dict(arithmetic,words=computed['words'],inverse=True)
        restored=verify_legacy(inverse,runtime.evaluate(inverse))
        assert restored['status']=='PASS' and restored['words']==arithmetic['words']
        assert restored['stateReused'] and restored['uploadCount']==0
        runtime.script_path=AI_KERNEL
        _,state=run(recall(state,4,PATTERNS[2],resume=True))
        corrupt=list(state);corrupt[256]=180-corrupt[256]
        rejected=runtime.evaluate(recall(corrupt,4,PATTERNS[0],resume=True))
        assert rejected['status']=='ERROR' and rejected['error']=='AI_RESIDENT_STATE_MISMATCH'
        missing=runtime.evaluate(recall(state,4,PATTERNS[0],resume=True))
        assert missing['status']=='ERROR' and missing['error']=='AI_RESIDENT_STATE_MISSING'
    finally: cleanup=runtime.close()
    assert cleanup.get('browser_stopped') and cleanup.get('scratch_cleaned') and not cleanup.get('budget_check_failed'),cleanup
    return dict(status='PASS',rows=rows,unseenCorruptionsRecovered=checked,untrainedControlFailedAsExpected=True,
        staleCheckpointRejected=True,missingCheckpointRejected=True,legacyArithmeticHashInverseCoexistence=True,
        source_sha256=versions,cleanup=cleanup,
        scope='Actual learned geometric weights and sequential neuron updates, audited by independent native rules. Six held-out GPU stimuli; complete408-case corruption sweep is CPU/JS evidence. This associative memory is not an LLM or general intelligence.',
        retainedArtifacts='No raw buffers/profiles/images; compact summary only')

if __name__=='__main__': unittest.main()
