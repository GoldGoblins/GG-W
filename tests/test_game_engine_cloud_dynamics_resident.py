"""Audited resident rotor chunks; protocol doubles are not GPU measurements.

The opt-in hardware helper retains only short receipts and closes its owned
Chromium/ArtifactBudget profile in finally. No additional environment or files.
"""
from __future__ import annotations

import copy
import json
import threading
import time
import unittest

from backend.game_engine_cloud_gpu import (
    CloudGpuError, CloudGpuSession, DYNAMICS_KERNEL, DYNAMICS_RESIDENT_SCHEMA,
    HASH_KERNEL, KERNEL, _decode_dynamics_array, dynamics_signature,
    parse_request, reference_dynamics, verify_result,
)
from tests.test_game_engine_cloud_dynamics_gpu import DynamicsRuntime, dynamics_passed, field_fixture
from tests.test_game_engine_cloud_dynamics_gpu import packed
from tests.test_game_engine_cloud_gpu import fixture, wait_idle, wait_state
from tests.test_game_engine_cloud_gpu_hash import hash_fixture


def resident_fixture(*, ticks=3, resume=False, degrees=None):
    value = field_fixture('field-grouped', 24, ticks)
    value.update(schema=DYNAMICS_RESIDENT_SCHEMA, resume=resume)
    if degrees is not None:
        value['inputDegrees'] = list(degrees)
    return value


def resident_passed(request, gpu_bytes=0, *, runs=1, total_ticks=None):
    value = dynamics_passed(request, gpu_bytes)
    value.update(schema='gg.cloud-gpu.dynamics-result.v2',
        dynamicsBuffersRetained=True, deviceReleased=False, buffersReleased=False,
        stateReused=request['resume'], sessionRuns=runs, cumulativeUploads=7,
        completedTicks=request['ticks'] if total_ticks is None else total_ticks,
        dynamicsResidentStateBytes=request['nodeCount'] * request['caseCount'] * 8,
        dynamicsAllocatedBytes=value['explicitGpuBufferBytes'],
        uploadCount=0 if request['resume'] else 7)
    if request['resume']:
        for key in ('adapterMs', 'allocationMs', 'compileMs', 'uploadMs'):
            value['timings'][key] = 0
    return value


class ResidentRuntime(DynamicsRuntime):
    def __init__(self, *, tamper=None, **options):
        super().__init__(**options)
        self.checkpoint = None
        self.resident_runs = self.resident_ticks = 0
        self.tamper = tamper

    def evaluate(self, request):
        if request['schema'] != DYNAMICS_RESIDENT_SCHEMA:
            return super().evaluate(request)
        self.scripts.append(self.script_path)
        self.dynamics_runs += 1
        if self.entered:
            self.entered.set()
        if self.proceed:
            self.proceed.wait(3)
        key = (dynamics_signature(request), tuple(request['inputDegrees']))
        if request['resume']:
            if self.checkpoint != key:
                return {'status': 'ERROR', 'error': 'GPU_DYNAMICS_STATE_LOST'}
        else:
            self.resident_runs = self.resident_ticks = 0
        self.resident_runs += 1
        self.resident_ticks += request['ticks']
        size = self.last_dimensions[0] * self.last_dimensions[1] * 4 if self.last_dimensions else 0
        value = resident_passed(request, size, runs=self.resident_runs, total_ticks=self.resident_ticks)
        self.checkpoint = (dynamics_signature(request), tuple(reference_dynamics(request)))
        if self.tamper:
            self.tamper(value)
        return value


def ai_fixture(*, states=None, trained=0, resume=False, operation='train'):
    from backend.game_engine_cloud_ai import AI_SCHEMA
    pattern = [i % 2 for i in range(16)]
    stimulus = pattern.copy(); stimulus[0] ^= 1; stimulus[7] ^= 1
    return {'schema': AI_SCHEMA, 'operation': operation, 'resume': resume,
        'neurons': 16, 'scale': 360, 'states': [180] * 256 + [0] * 16 if states is None else list(states),
        'trainedPatterns': trained, 'patterns': [pattern] if operation == 'train' else [],
        'input': stimulus if operation == 'recall' else [], 'sweeps': 1 if operation == 'train' else 4}


class MixedAiRuntime(ResidentRuntime):
    def __init__(self, **options):
        super().__init__(**options)
        self.ai_checkpoint = None; self.ai_runs = 0

    def evaluate(self, request):
        from backend.game_engine_cloud_ai import AI_SCHEMA, reference_ai
        if request['schema'] != AI_SCHEMA:
            return super().evaluate(request)
        self.scripts.append(self.script_path)
        if request['resume']:
            if self.ai_checkpoint != (tuple(request['states']), request['trainedPatterns']):
                return {'status': 'ERROR', 'error': 'GPU_AI_STATE_LOST'}
        else:
            self.ai_runs = 0
        self.ai_runs += 1
        expected = reference_ai(request)
        self.ai_checkpoint = (tuple(expected['degrees']), expected['trainedPatterns'])
        size = self.last_dimensions[0] * self.last_dimensions[1] * 4 if self.last_dimensions else 0
        return {'schema': 'gg.cloud-gpu.ai-result.v1', 'status': 'PASS',
            'degrees': packed(expected['degrees'], 'I'), 'positions': packed(expected['positions'], 'f'),
            'trainedPatterns': expected['trainedPatterns'], 'neuronUpdates': expected['neuronUpdates'],
            'trainingWeightUpdates': expected['trainingWeightUpdates'],
            'configuration': {**{k: request[k] for k in ('operation', 'resume', 'neurons', 'scale', 'sweeps')},
                'count': 272, 'inputTrainedPatterns': request['trainedPatterns']},
            'adapter': {'vendor': 'test-protocol-only', 'fallback': False},
            'persistentSession': True, 'residentAfterJob': True, 'aiStateRetained': True,
            'deviceReleased': False, 'temporaryBuffersReleased': True, 'stateReused': request['resume'],
            'stateUploadCount': int(not request['resume']), 'sessionRuns': self.ai_runs,
            'cumulativeStateUploads': 1, 'computeDispatchCount': 1, 'projectionDispatchCount': 1,
            'hostTransfersBetweenSteps': 0, 'aiResidentStateBytes': 1088, 'aiAllocatedBytes': 3968,
            'aiTransientBufferBytes': 32 + max(4, len(request['patterns']) * 64) + 64 + 3264 + 1088 + 3264 + 32,
            'gpuStateBytes': size, 'kernelWallMs': .5, 'gpuTimingResolved': False,
            'timings': {'adapterMs': .1, 'allocationMs': .1, 'compileMs': .1, 'uploadMs': .1,
                'computeWallMs': .1, 'projectionMs': .1, 'readbackMs': .1, 'cpuReferenceMs': 0, 'gpuMs': .1}}


class CloudDynamicsResidentTests(unittest.TestCase):
    def test_strict_versioned_request_and_no_implicit_continuation(self):
        request = resident_fixture()
        self.assertEqual(parse_request(json.dumps(request)), request)
        for invalid in (dict(request, resume=1), dict(request, resume=None),
                        {k: v for k, v in request.items() if k != 'resume'},
                        dict(request, stateReused=True)):
            with self.subTest(invalid=invalid.keys()):
                with self.assertRaises(CloudGpuError):
                    parse_request(json.dumps(invalid))
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            value = session.request('start', json.dumps(dict(request, resume=True)))
            self.assertEqual(value.get('error'), 'GPU_DYNAMICS_STATE_LOST')
            self.assertEqual(runtime.dynamics_runs, 0)
            self.assertEqual(session.resident()['status'], 'IDLE')
        finally:
            session.close()

    def test_odd_chunks_continue_exact_state_with_one_initial_upload(self):
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        initial = resident_fixture(); values = initial['inputDegrees']; ticks = 0
        try:
            for run, chunk in enumerate((3, 5, 7), 1):
                request = resident_fixture(ticks=chunk, resume=run > 1, degrees=values)
                self.assertEqual(session.request('start', json.dumps(request))['status'], 'RUNNING')
                state = wait_state(session); self.assertEqual(state['status'], 'PASS', state)
                result = state['result']; ticks += chunk
                values = list(_decode_dynamics_array(result['degrees'], 24, 'I'))
                self.assertEqual(result['uploadCount'], 7 if run == 1 else 0)
                self.assertEqual(result['sessionRuns'], run)
                self.assertEqual(result['cumulativeUploads'], 7)
                self.assertEqual(result['completedTicks'], ticks)
                self.assertEqual(result['stateReused'], run > 1)
                self.assertEqual(session.resident()['dynamicsCompletedTicks'], ticks)
                self.assertEqual(session.resident()['dynamicsResidentStateBytes'], 192)
                self.assertEqual(session.resident()['gpuStateBytes'], 0)
            self.assertEqual(values, reference_dynamics(dict(initial, ticks=15)))
            # Observation and waiting are not execution instructions.
            runs = runtime.dynamics_runs
            session.resident(); session.status(); time.sleep(.005)
            self.assertEqual(runtime.dynamics_runs, runs)
            self.assertEqual(session.resident()['dynamicsCompletedTicks'], 15)
        finally:
            session.close()
        self.assertEqual(runtime.closes, 1)

    def test_changed_checkpoint_or_rule_rejects_before_mutating_retained_state(self):
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            initial = resident_fixture()
            session.request('start', json.dumps(initial)); first = wait_state(session)
            values = list(_decode_dynamics_array(first['result']['degrees'], 24, 'I'))
            request = resident_fixture(resume=True, degrees=values)
            for patch in ({'inputDegrees': initial['inputDegrees']}, {'stepDegrees': 2},
                          {'weights': [-v for v in request['weights']]}, {'mode': 'field-direct'}):
                value = session.request('start', json.dumps(dict(request, **patch)))
                self.assertEqual(value.get('error'), 'GPU_DYNAMICS_STATE_LOST')
                self.assertEqual(runtime.dynamics_runs, 1)
            session.request('start', json.dumps(request)); self.assertEqual(wait_state(session)['status'], 'PASS')
        finally:
            session.close()

    def test_explicit_reset_restarts_counters_and_reuploads_initial_state(self):
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            request = resident_fixture()
            for _ in range(2):
                session.request('start', json.dumps(request)); result = wait_state(session)['result']
                self.assertEqual(result['sessionRuns'], 1)
                self.assertEqual(result['completedTicks'], 3)
                self.assertEqual(result['uploadCount'], 7)
                self.assertFalse(result['stateReused'])
        finally:
            session.close()

    def test_retention_and_zero_upload_claims_are_independently_validated(self):
        request = resident_fixture(resume=True)
        result = resident_passed(request, runs=2, total_ticks=6)
        self.assertTrue(verify_result(request, result)['backendVerified'])
        for tamper in (lambda r: r.update(deviceReleased=True), lambda r: r.update(dynamicsBuffersRetained=False),
                       lambda r: r.update(uploadCount=7), lambda r: r.update(stateReused=False),
                       lambda r: r.update(dynamicsResidentStateBytes=0),
                       lambda r: r.update(dynamicsAllocatedBytes=0),
                       lambda r: r['timings'].update(compileMs=.01)):
            bad = copy.deepcopy(result); tamper(bad)
            with self.assertRaises(CloudGpuError):
                verify_result(request, bad)
        runtime = ResidentRuntime(tamper=lambda r: r.update(sessionRuns=99))
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(resident_fixture())); value = wait_state(session)
            self.assertEqual(value.get('error'), 'GPU_DYNAMICS_SESSION_ACCOUNTING_INVALID')
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:
            session.close()

    def test_mixed_hash_v1_dynamics_arithmetic_inverse_preserve_both_resident_states(self):
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            arithmetic = fixture(); session.request('start', json.dumps(arithmetic)); first = wait_state(session)
            dyn = resident_fixture(); session.request('start', json.dumps(dyn)); initial = wait_state(session)
            values = _decode_dynamics_array(initial['result']['degrees'], 24, 'I')
            for auxiliary in (hash_fixture(), field_fixture()):
                session.request('start', json.dumps(auxiliary)); value = wait_state(session)
                self.assertEqual(value['status'], 'PASS', value)
                self.assertEqual(value['result']['gpuStateBytes'], 96)
            inverse = dict(arithmetic, inverse=True, words=first['result']['words'])
            session.request('start', json.dumps(inverse)); restored = wait_state(session)
            self.assertEqual(restored['result']['words'], arithmetic['words'])
            self.assertEqual(restored['result']['uploadCount'], 0)
            session.request('start', json.dumps(resident_fixture(resume=True, degrees=values)))
            value = wait_state(session); self.assertEqual(value['status'], 'PASS', value)
            self.assertEqual(value['result']['uploadCount'], 0)
            self.assertEqual(value['result']['gpuStateBytes'], 96)
            self.assertEqual(value['result']['completedTicks'], 6)
        finally:
            session.close()

    def test_hard_lifetime_rejects_resume_and_reclaims_state(self):
        runtime = ResidentRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime, lifetime=.25)
        try:
            request = resident_fixture(); session.request('start', json.dumps(request)); first = wait_state(session)
            self.assertEqual(first['status'], 'PASS', first)
            values = _decode_dynamics_array(first['result']['degrees'], 24, 'I')
            time.sleep(.30); cleanup = wait_idle(session)
            self.assertTrue(cleanup['controller_scratch_cleaned'])
            self.assertEqual(session.resident()['dynamicsResidentStateBytes'], 0)
            value = session.request('start', json.dumps(resident_fixture(resume=True, degrees=values)))
            self.assertEqual(value.get('error'), 'GPU_DYNAMICS_STATE_LOST')
            self.assertEqual(runtime.dynamics_runs, 1)
        finally:
            session.close()

    def test_cancelled_resident_chunk_never_publishes_late_state(self):
        entered, proceed = threading.Event(), threading.Event()
        class Interruptible(ResidentRuntime):
            def close(self):
                proceed.set(); return super().close()
        runtime = Interruptible(entered=entered, proceed=proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(resident_fixture()))
            self.assertTrue(entered.wait(2)); session.cancel(); session._thread.join(3)
            self.assertEqual(session.status()['status'], 'CANCELLED')
            self.assertNotIn('result', session.status())
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertIsNone(session._dynamics_checkpoint)
        finally:
            proceed.set(); session.close()

    def test_ai_routing_reuses_learned_geometry_without_overwriting_other_devices(self):
        from backend.game_engine_cloud_ai import AI_KERNEL
        runtime = MixedAiRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            arithmetic = fixture(); session.request('start', json.dumps(arithmetic)); ar = wait_state(session)
            dyn = resident_fixture(); session.request('start', json.dumps(dyn)); dr = wait_state(session)
            degrees = _decode_dynamics_array(dr['result']['degrees'], 24, 'I')
            train = ai_fixture(); self.assertEqual(parse_request(json.dumps(train)), train)
            session.request('start', json.dumps(train)); trained = wait_state(session)
            self.assertEqual(trained['status'], 'PASS', trained)
            states = _decode_dynamics_array(trained['result']['degrees'], 272, 'I')
            self.assertEqual(session.resident()['aiResidentStateBytes'], 1088)
            self.assertEqual(session.resident()['dynamicsResidentStateBytes'], 192)
            for other in (hash_fixture(), dict(arithmetic, inverse=True, words=ar['result']['words']),
                          resident_fixture(resume=True, degrees=degrees)):
                session.request('start', json.dumps(other)); value = wait_state(session)
                self.assertEqual(value['status'], 'PASS', value)
                self.assertEqual(value['result']['gpuStateBytes'], 96)
            recall = ai_fixture(states=states, trained=1, resume=True, operation='recall')
            session.request('start', json.dumps(recall)); recalled = wait_state(session)
            self.assertEqual(recalled['status'], 'PASS', recalled)
            self.assertEqual(recalled['result']['sessionRuns'], 2)
            self.assertEqual(recalled['result']['stateUploadCount'], 0)
            self.assertEqual(_decode_dynamics_array(recalled['result']['degrees'], 272, 'I')[256:],
                             tuple(i % 2 * 180 for i in range(16)))
            self.assertEqual(runtime.scripts.count(AI_KERNEL), 2)
            self.assertEqual(session._resident_uploads, 1)
        finally:
            session.close()

    def test_ai_missing_or_changed_checkpoint_is_rejected_without_new_work(self):
        runtime = MixedAiRuntime(); session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            missing = ai_fixture(resume=True)
            self.assertEqual(session.request('start', json.dumps(missing)).get('error'), 'GPU_AI_STATE_LOST')
            self.assertEqual(runtime.ai_runs, 0)
            train = ai_fixture(); session.request('start', json.dumps(train)); trained = wait_state(session)
            states = _decode_dynamics_array(trained['result']['degrees'], 272, 'I')
            wrong = ai_fixture(states=states, trained=1, resume=True, operation='recall')
            wrong['states'][256] = 180 if wrong['states'][256] == 0 else 0
            self.assertEqual(session.request('start', json.dumps(wrong)).get('error'), 'GPU_AI_STATE_LOST')
            self.assertEqual(runtime.ai_runs, 1)
        finally:
            session.close()


def run_hardware_check():
    """Finite real-device parity/upload audit, with no Main app restart."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    runtime = BrowserGpuRuntime(timeout_s=90, script_path=DYNAMICS_KERNEL)
    session = CloudGpuSession(runtime_factory=lambda: runtime)
    def wait_hardware():
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            result = session.status()
            if result['status'] != 'RUNNING':
                return result
            time.sleep(.01)
        raise AssertionError('owned hardware audit deadline exceeded')
    initial = resident_fixture(); values = initial['inputDegrees']; rows = []; mixed = []
    try:
        for run, ticks in enumerate((3, 5, 7), 1):
            request = resident_fixture(ticks=ticks, resume=run > 1, degrees=values)
            session.request('start', json.dumps(request)); state = wait_hardware()
            assert state['status'] == 'PASS', state
            result = state['result']; values = list(_decode_dynamics_array(result['degrees'], 24, 'I'))
            assert result['adapter']['fallback'] is False
            rows.append({key: result[key] for key in ('schema', 'adapter', 'runtime', 'timings', 'stateReused',
                'uploadCount', 'sessionRuns', 'cumulativeUploads', 'completedTicks', 'dynamicsResidentStateBytes',
                'dynamicsAllocatedBytes', 'backendMismatches', 'backendVerifyMs')})
        assert values == reference_dynamics(dict(initial, ticks=15))
        # All three state owners share only the browser, not storage/devices.
        arithmetic = fixture(); session.request('start', json.dumps(arithmetic)); ar = wait_hardware()
        assert ar['status'] == 'PASS', ar
        train = ai_fixture(); session.request('start', json.dumps(train)); trained = wait_hardware()
        assert trained['status'] == 'PASS', trained
        learned = _decode_dynamics_array(trained['result']['degrees'], 272, 'I')
        operations = [('hash', hash_fixture()), ('transient-dynamics-v1', field_fixture()),
            ('arithmetic-inverse', dict(arithmetic, inverse=True, words=ar['result']['words'])),
            ('resident-dynamics-resume', resident_fixture(resume=True, degrees=values)),
            ('learned-ai-recall', ai_fixture(states=learned, trained=1, resume=True, operation='recall'))]
        for name, request in operations:
            session.request('start', json.dumps(request)); state = wait_hardware()
            assert state['status'] == 'PASS', state
            result = state['result']; assert result['gpuStateBytes'] == 96
            if name == 'arithmetic-inverse':
                assert result['words'] == arithmetic['words'] and result['uploadCount'] == 0
            if name == 'resident-dynamics-resume':
                assert result['uploadCount'] == 0 and result['completedTicks'] == 18
                assert list(_decode_dynamics_array(result['degrees'], 24, 'I')) == reference_dynamics(dict(initial, ticks=18))
            if name == 'learned-ai-recall':
                assert result['stateUploadCount'] == 0 and result['sessionRuns'] == 2
                assert _decode_dynamics_array(result['degrees'], 272, 'I')[256:] == tuple(i % 2 * 180 for i in range(16))
            mixed.append({'operation': name, 'status': 'PASS', 'gpuStateBytes': 96,
                'uploadCount': result.get('uploadCount'), 'stateUploadCount': result.get('stateUploadCount'),
                'backendMismatches': result['backendMismatches']})
    finally:
        session.close()
    cleanup = session.resident()
    assert cleanup.get('controller_browser_stopped') and cleanup.get('controller_scratch_cleaned'), cleanup
    return {'status': 'PASS', 'rows': rows, 'sameAs15UninterruptedTicks': True,
        'mixedOwnership': mixed, 'cleanup': cleanup,
        'scope': 'Three audited odd chunks use uploads7,0,0 and survive mixed real-device jobs. Learned geometric associative recall also survives with no model reupload. Not LLM or general-purpose capacity.',
        'retainedArtifacts': 'No raw state or browser profile retained.'}


if __name__ == '__main__':
    unittest.main()
