"""Finite geometric GPU rules and controller isolation, plus an opt-in real GPU audit.

Runtime fixtures establish protocol ownership, never hardware performance.
The hardware helper retains only bounded summary data and closes its owned
Chromium/ArtifactBudget profile in finally; synthetic state stays in RAM.
"""
from __future__ import annotations

import base64
import copy
import json
import math
import struct
import subprocess
import threading
import time
import unittest
from unittest.mock import patch

from backend.game_engine_cloud_gpu import (
    CloudGpuError, CloudGpuSession, DYNAMICS_KERNEL, DYNAMICS_SCHEMA, HASH_KERNEL,
    KERNEL, dynamics_lut, parse_request, reference_dynamics, verify_result,
)
from tests.test_game_engine_cloud_gpu import MockRuntime, fixture, wait_idle, wait_state
from tests.test_game_engine_cloud_gpu_hash import hash_fixture, hash_passed


def logic_fixture(ticks=192):
    # Three fixed rotors (bias, A, B) plus a single freely evolving output.
    # This is topology/state only; the engine receives no truth table or opcode.
    return {'schema': DYNAMICS_SCHEMA, 'mode': 'logic', 'nodeCount': 4,
        'caseCount': 4, 'groupCount': 1, 'scale': 360, 'stepDegrees': 1,
        'ticks': ticks, 'inputDegrees': [v for a in (0, 180) for b in (0, 180)
                                     for v in (0, a, b, 90)],
        'rates': [0] * 4, 'pinned': [1, 1, 1, 0],
        'links': [0, 0, 0] * 3 + [1, 2, 0], 'weights': []}


def field_fixture(mode='field-grouped', n=24, ticks=37):
    return {'schema': DYNAMICS_SCHEMA, 'mode': mode, 'nodeCount': n,
        'caseCount': 1, 'groupCount': 3, 'scale': 180, 'stepDegrees': 3,
        'ticks': ticks, 'inputDegrees': [(i * 73 + 19) % 360 for i in range(n)],
        'rates': [i % 7 - 3 for i in range(n)],
        'pinned': [int(i % 11 == 0) for i in range(n)], 'links': [],
        'weights': [1, -1, 0, 1, 0, -1, -1, 1, 1]}


def packed(values, code):
    return base64.b64encode(struct.pack('<' + code * len(values), *values)).decode('ascii')


def dynamics_passed(request, gpu_bytes=0):
    """Protocol fixture produced by the independent native rotor audit."""
    n = request['nodeCount']; count = n * request['caseCount']
    angles = reference_dynamics(request); lut = dynamics_lut(request['scale'])
    xyz = [value for i, angle in enumerate(angles)
           for value in (lut[angle][0] / request['scale'], lut[angle][1] / request['scale'], (i % n) / n)]
    state_bytes, position_bytes = count * 4, count * 12
    allocated = (3 * state_bytes + 2 * position_bytes + 2880 + n * 8
                 + max(4, len(request['links']) * 4) + max(4, len(request['weights']) * 4)
                 + request['groupCount'] * 8 + 32 + 32)
    return {'schema': 'gg.cloud-gpu.dynamics-result.v1', 'status': 'PASS',
        'configuration': {**{k: request[k] for k in ('mode', 'nodeCount', 'caseCount',
            'groupCount', 'scale', 'stepDegrees', 'ticks')}, 'count': count},
        'degrees': packed(angles, 'I'), 'positions': packed(xyz, 'f'),
        'adapter': {'vendor': 'test-protocol-only', 'fallback': False},
        'timings': {'adapterMs': .1, 'allocationMs': .1, 'compileMs': 1, 'uploadMs': .1,
            'computeWallMs': .2, 'projectionMs': .1, 'readbackMs': .1, 'gpuMs': .05, 'cpuReferenceMs': 0},
        'kernelWallMs': 2, 'gpuTimingResolved': False,
        'hostTransfersBetweenSteps': 0, 'tickCount': request['ticks'],
        'uploadCount': 7, 'readbackCount': 2,
        'computeDispatchCount': request['ticks'] * (2 if request['mode'] == 'field-grouped' else 1),
        'projectionDispatchCount': 1,
        'explicitGpuBufferBytes': allocated, 'dynamicsStateBytes': state_bytes * 2,
        'buffers': {'allocatedBytes': allocated, 'stateBytes': state_bytes * 2,
            'positionBytes': position_bytes, 'stagingBytes': position_bytes + state_bytes},
        'gpuStateBytes': gpu_bytes, 'persistentSession': True, 'residentAfterJob': True,
        'dynamicsBuffersRetained': False, 'deviceReleased': True, 'buffersReleased': True}


class DynamicsRuntime(MockRuntime):
    def __init__(self, *, dynamics_result=None, **options):
        super().__init__(**options)
        self.dynamics_result = dynamics_result
        self.dynamics_runs = self.hash_runs = 0
        self.scripts = []

    def evaluate(self, request):
        self.scripts.append(self.script_path)
        if request['schema'] == DYNAMICS_SCHEMA:
            self.dynamics_runs += 1
            if self.entered: self.entered.set()
            if self.proceed: self.proceed.wait(3)
            if self.dynamics_result is not None: return copy.deepcopy(self.dynamics_result)
            size = self.last_dimensions[0] * self.last_dimensions[1] * 4 if self.last_dimensions else 0
            return dynamics_passed(request, size)
        if request['schema'] == 'gg.cloud-gpu.hash-request.v1':
            self.hash_runs += 1
            size = self.last_dimensions[0] * self.last_dimensions[1] * 4 if self.last_dimensions else 0
            return hash_passed(request, size)
        return super().evaluate(request)


class CloudDynamicsGpuTests(unittest.TestCase):
    def test_strict_request_admission_rejects_task_oracles_types_ranges_and_work(self):
        valid = logic_fixture()
        self.assertEqual(parse_request(json.dumps(valid)), valid)
        invalid = [dict(valid, expectedAnswer=0), dict(valid, operands=[1, 2]),
            dict(valid, mode='ADD'), dict(valid, nodeCount=True), dict(valid, caseCount=257),
            dict(valid, groupCount=2), dict(valid, scale=1), dict(valid, scale=True),
            dict(valid, scale=30), dict(valid, scale=60),
            dict(valid, ticks=0), dict(valid, ticks=4097), dict(valid, stepDegrees=0),
            dict(valid, inputDegrees=[True] * 16), dict(valid, inputDegrees=[360] * 16),
            dict(valid, inputDegrees=[0] * 15), dict(valid, rates=[1] * 4),
            dict(valid, pinned=[0, 1, 0, 2]), dict(valid, links=[0] * 11),
            dict(valid, links=[4] * 12), dict(valid, weights=[0]),
            dict(field_fixture(), caseCount=2), dict(field_fixture(), weights=[2] * 9),
            dict(field_fixture(), rates=[16] * 24),
            dict(field_fixture(), groupCount=17), dict(field_fixture(), links=[0])]
        work = field_fixture('field-direct', 8190, 4096); invalid.append(work)
        grouped = field_fixture('field-grouped', 8190, 4096)
        grouped.update(groupCount=15, weights=[0] * 225); invalid.append(grouped)
        session = CloudGpuSession()
        try:
            with patch('backend.game_engine_logic_lab.BrowserGpuRuntime') as runtime:
                for value in invalid:
                    with self.subTest(case=invalid.index(value)):
                        self.assertEqual(session.request('start', json.dumps(value))['status'], 'ERROR')
                runtime.assert_not_called()
        finally: session.close()
        # A dynamics allowance cannot enlarge the existing arithmetic protocol.
        with self.assertRaisesRegex(CloudGpuError, 'GPU_REQUEST_SIZE_INVALID'):
            parse_request(json.dumps(fixture()) + ' ' * 65_536)

    def test_literal_truth_and_stall_follow_only_generic_geometric_transition(self):
        request = logic_fixture()
        actual = reference_dynamics(request)
        self.assertEqual(actual[3::4], [180, 180, 180, 0])
        self.assertEqual(reference_dynamics(logic_fixture(1))[3::4], [91, 91, 91, 89])
        disconnected = logic_fixture(); disconnected['links'][-3:] = [3, 3, 3]
        self.assertEqual(reference_dynamics(disconnected)[3::4], [90] * 4)
        for i in range(len(actual)):
            if i % 4 != 3: self.assertEqual(actual[i], request['inputDegrees'][i])

    def test_integer_grouped_factorization_matches_independent_pairwise_oracle(self):
        for scale in (90, 180, 360):
            for step in (1, 15):
                request = field_fixture(); request.update(scale=scale, stepDegrees=step)
                # Direct Python oracle sums every pair, with independent signed
                # nearest integer trig rounding and exact cardinal values.
                lut = []
                for degree in range(360):
                    coords = [scale * math.cos(math.radians(degree)), scale * math.sin(math.radians(degree))]
                    lut.append(tuple(int(math.copysign(math.floor(abs(v) + .5 + 1e-10), v)) for v in coords))
                before = request['inputDegrees'][:]; n = request['nodeCount']; size = n // 3
                for _ in range(request['ticks']):
                    after = []
                    for i, angle in enumerate(before):
                        x, y = lut[angle]
                        torque = sum(request['weights'][(i // size) * 3 + j // size]
                            * (x * lut[a][1] - y * lut[a][0]) for j, a in enumerate(before))
                        after.append(angle if request['pinned'][i] else
                            (angle + request['rates'][i] + ((torque > 0) - (torque < 0)) * step) % 360)
                    before = after
                self.assertEqual(reference_dynamics(request), before)
                self.assertEqual(reference_dynamics(dict(request, mode='field-direct')), before)

    def test_all_projected_coordinates_and_integer_states_are_audited(self):
        request = field_fixture()
        result = verify_result(request, dynamics_passed(request))
        self.assertTrue(result['backendVerified']); self.assertEqual(result['backendMismatches'], 0)
        mutations = [lambda r: r.update(schema='wrong'),
            lambda r: r.update(degrees=packed([0] * 24, 'I')),
            lambda r: r.update(positions=packed([float('nan')] * 72, 'f')),
            lambda r: r.update(positions=packed([0] * 72, 'f')),
            lambda r: r['configuration'].update(ticks=1),
            lambda r: r.update(dynamicsBuffersRetained=True), lambda r: r.update(deviceReleased=False),
            lambda r: r.update(buffersReleased=False), lambda r: r.update(hostTransfersBetweenSteps=False),
            lambda r: r.update(hostTransfersBetweenSteps=1), lambda r: r.update(tickCount=True),
            lambda r: r.update(uploadCount=6), lambda r: r.update(readbackCount=1),
            lambda r: r.update(explicitGpuBufferBytes=0), lambda r: r.update(dynamicsStateBytes=0),
            lambda r: r['buffers'].update(stagingBytes=0), lambda r: r.update(computeDispatchCount=1),
            lambda r: r['timings'].update(projectionMs=float('nan')),
            lambda r: r['timings'].update(cpuReferenceMs=3),
            lambda r: r['adapter'].update(fallback=True)]
        for index, mutate in enumerate(mutations):
            value = dynamics_passed(request); mutate(value)
            with self.subTest(case=index):
                with self.assertRaises(CloudGpuError): verify_result(request, value)
        failed = verify_result(request, {'status': 'CANCELLED', 'positions': 'drop', 'degrees': 'drop'})
        self.assertNotIn('positions', failed); self.assertNotIn('degrees', failed)

    def test_dynamics_and_hash_preserve_arithmetic_state_signature_and_inverse(self):
        runtime = DynamicsRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        original = fixture()
        try:
            session.request('start', json.dumps(original)); first = wait_state(session)
            self.assertEqual(first['status'], 'PASS'); signature = session._retained_signature
            for request in (logic_fixture(), hash_fixture(), field_fixture()):
                session.request('start', json.dumps(request)); value = wait_state(session)
                self.assertEqual(value['status'], 'PASS', value)
                self.assertEqual(value['result']['gpuStateBytes'], 96)
                self.assertEqual(session._retained_signature, signature)
                self.assertEqual((session._resident_runs, session._resident_uploads), (1, 1))
            inverse = dict(original, words=first['result']['words'], inverse=True)
            session.request('start', json.dumps(inverse)); last = wait_state(session)
            self.assertEqual(last['status'], 'PASS', last)
            self.assertTrue(last['result']['stateReused']); self.assertEqual(last['result']['words'], original['words'])
            self.assertEqual(last['result']['sessionRuns'], 2); self.assertEqual(last['result']['cumulativeUploads'], 1)
            self.assertEqual(runtime.scripts, [KERNEL, DYNAMICS_KERNEL, HASH_KERNEL, DYNAMICS_KERNEL, KERNEL])
            self.assertEqual(runtime.closes, 0)
        finally: session.close()
        self.assertEqual(runtime.closes, 1)

    def test_dynamics_only_residency_has_no_retained_device_buffers(self):
        runtime = DynamicsRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(logic_fixture())); result = wait_state(session)
            self.assertEqual(result['status'], 'PASS', result)
            self.assertEqual(session.resident()['gpuStateBytes'], 0)
            self.assertIsNone(session._retained_signature)
            self.assertEqual((session._resident_runs, session._resident_uploads), (0, 0))
            session.release(); self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally: session.close()

    def test_cancelled_dynamics_never_commits_late_valid_geometry(self):
        entered, proceed = threading.Event(), threading.Event()
        class InterruptibleRuntime(DynamicsRuntime):
            def close(self): proceed.set(); return super().close()
        runtime = InterruptibleRuntime(entered=entered, proceed=proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(logic_fixture())); self.assertTrue(entered.wait(2))
            self.assertEqual(session.cancel()['status'], 'CANCELLED')
            session._thread.join(3)
            self.assertEqual(session.status()['status'], 'CANCELLED')
            self.assertNotIn('result', session.status())
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally: proceed.set(); session.close()

    def test_false_existing_buffer_report_is_not_accepted(self):
        runtime = DynamicsRuntime(dynamics_result=dynamics_passed(logic_fixture(), 4))
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(logic_fixture())); result = wait_state(session)
            self.assertEqual(result.get('error'), 'GPU_STATE_BYTES_INVALID')
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally: session.close()

    def test_browser_validator_matches_native_contract_and_lut(self):
        source = """
const vm=require('vm'),fs=require('fs');
(async()=>{const c={window:{ggLogicLabConfig:JSON.parse(process.argv[2])},navigator:{},performance,Uint32Array,Int32Array,Uint8Array,DataView};
vm.createContext(c);await vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);
const h=c.window.ggCloudDynamicsHelpers;let rejected=false;
try{h.validateRequest({...c.window.ggLogicLabConfig,expectedAnswer:0});}catch{rejected=true;}
process.stdout.write(JSON.stringify({status:c.window.ggLogicLabResult.status,rejected,lut:Array.from(h.lut(360))}));})();
"""
        result = subprocess.run(['node', '-e', source, str(DYNAMICS_KERNEL), json.dumps(logic_fixture())],
            capture_output=True, timeout=15, check=True)
        actual = json.loads(result.stdout)
        self.assertEqual(actual['status'], 'UNAVAILABLE'); self.assertTrue(actual['rejected'])
        self.assertEqual(actual['lut'], [v for xy in dynamics_lut(360) for v in xy])

    def test_maximum_output_and_integer_range_fit_bounded_ipc(self):
        count = 8192; groups = 16
        request = {'schema': DYNAMICS_SCHEMA, 'mode': 'field-grouped', 'nodeCount': count,
            'caseCount': 1, 'groupCount': groups, 'scale': 360, 'stepDegrees': 15,
            'ticks': 1, 'inputDegrees': [i % 360 for i in range(count)],
            'rates': [0] * count, 'pinned': [0] * count, 'links': [], 'weights': [1] * (groups * groups)}
        self.assertEqual(parse_request(json.dumps(request)), request)
        result = verify_result(request, dynamics_passed(request))
        self.assertTrue(result['backendVerified'])
        self.assertLess(len(json.dumps(result, ensure_ascii=True).encode('ascii')), 256 * 1024)


def run_hardware_check(*, full_adder=False):
    """Opt-in bounded real-device audit; no application restart or retained raw state."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from backend.game_engine_cloud_gpu import decode_words
    runtime = BrowserGpuRuntime(timeout_s=90, script_path=DYNAMICS_KERNEL)
    rows = []; angle_outputs = {}
    requests = [('logic', logic_fixture()), ('field-direct', field_fixture('field-direct', 192, 64)),
                ('field-grouped', field_fixture('field-grouped', 192, 64))]
    plans = []
    if full_adder:
        build = """
const fs=require('fs');(async()=>{
const source=fs.readFileSync('qml/components/engine/RelationCloudDynamics.js','utf8');
const D=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const all=Array.from({length:256},(_,i)=>[i>>4,i&15]);
process.stdout.write(JSON.stringify([D.createLogicBatch(all.slice(0,128)),D.createLogicBatch(all.slice(128))]));})();
"""
        built = subprocess.run(['node', '-e', build], cwd=DYNAMICS_KERNEL.parents[3],
            capture_output=True, timeout=15, check=True)
        plans = json.loads(built.stdout)
        requests += [('adder-' + str(i + 1), plan['request']) for i, plan in enumerate(plans)]
    try:
        runtime.open()
        for name, request in requests:
            began = time.perf_counter(); result = verify_result(request, runtime.evaluate(request))
            assert result['status'] == 'PASS', {key: result.get(key) for key in ('status', 'error')}
            assert result['adapter']['fallback'] is False, 'HARDWARE_ADAPTER_REQUIRED'
            angle_outputs[name] = base64.b64decode(result['degrees'], validate=True)
            if name.startswith('adder-'):
                plan = plans[int(name[-1]) - 1]
                observed = struct.unpack('<' + 'f' * (request['nodeCount'] * request['caseCount'] * 3),
                    base64.b64decode(result['positions'], validate=True))
                # Relative geometry alone supplies bits; task inputs enter
                # only this post-run external truth audit, never the updater.
                for case, inputs in enumerate(plan['inputs']):
                    base = case * request['nodeCount']; ri = (base + plan['readout']['referenceIndex']) * 3
                    value = 0
                    for bit, index in enumerate(plan['readout']['outputIndices']):
                        offset = (base + index) * 3
                        score = observed[ri] * observed[offset] + observed[ri + 1] * observed[offset + 1]
                        assert abs(score) >= .9, 'ADDER_GEOMETRY_UNSETTLED'
                        if score < 0: value |= 1 << bit
                    assert value == inputs['a'] + inputs['b'], 'ADDER_EXTERNAL_TRUTH_MISMATCH'
            rows.append({'mode': name, 'nodes': request['nodeCount'], 'cases': request['caseCount'],
                'ticks': request['ticks'], 'controllerMs': (time.perf_counter() - began) * 1000,
                'kernelWallMs': result['kernelWallMs'], 'timings': result['timings'],
                'backendVerifyMs': result['backendVerifyMs'], 'adapter': result['adapter'],
                'runtime': result['runtime'], 'explicitGpuBufferBytes': result['explicitGpuBufferBytes'],
                'gpuTimingResolved': result['gpuTimingResolved'], 'mismatches': 0,
                'deviceReleased': result['deviceReleased'], 'dynamicsBuffersRetained': result['dynamicsBuffersRetained']})
        assert angle_outputs['field-direct'] == angle_outputs['field-grouped'], 'DIRECT_GROUPED_STATE_MISMATCH'
        # A real resident arithmetic device must survive both a dynamics device
        # and a hash device, followed by its exact zero-upload inverse.
        original = fixture(); runtime.script_path = KERNEL
        first = verify_result(original, runtime.evaluate(original))
        assert first['status'] == 'PASS', 'ARITHMETIC_SETUP_FAILED'
        runtime.script_path = DYNAMICS_KERNEL
        dynamics = verify_result(requests[0][1], runtime.evaluate(requests[0][1]))
        assert dynamics['gpuStateBytes'] == 96 and dynamics['deviceReleased'], 'RESIDENT_STATE_CHANGED'
        runtime.script_path = HASH_KERNEL; hashed = verify_result(hash_fixture(), runtime.evaluate(hash_fixture()))
        assert hashed['gpuStateBytes'] == 96, 'RESIDENT_HASH_STATE_CHANGED'
        inverse = dict(original, words=first['words'], inverse=True); runtime.script_path = KERNEL
        restored = verify_result(inverse, runtime.evaluate(inverse))
        assert restored['words'] == original['words'] and restored['stateReused'] and restored['uploadCount'] == 0
        assert decode_words(restored['words'], 24) == decode_words(original['words'], 24)
    finally:
        cleanup = runtime.close()
    assert cleanup.get('browser_stopped') and cleanup.get('scratch_cleaned') and not cleanup.get('budget_check_failed'), cleanup
    return {'status': 'PASS', 'rows': rows, 'directGroupedSame': True,
        'fullAdderCasesChecked': 256 if full_adder else 0,
        'residentArithmeticInverseRestored': True, 'cleanup': cleanup,
        'scope': 'Every GPU integer state and projected coordinate audited by exact native rotor reference; logical steps are real dispatches. Timing is not an all-purpose-computation claim.',
        'retainedArtifacts': 'None. Synthetic requests/results remain in RAM; owned browser profile removed.'}


if __name__ == '__main__':
    unittest.main()
