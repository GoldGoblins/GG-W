"""Bounded resident GPU-controller invariants without hardware performance claims.

Actual WGSL execution is verified separately with the installed Chromium. Mock
runtimes check lifecycle, race/cancellation ownership and CPU output validation.
"""
from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import threading
import tempfile
import time
import types
import unittest
from unittest.mock import patch

from backend.game_engine_cloud_gpu import (
    CloudGpuError, CloudGpuSession, decode_words, effective_steps, encode_words,
    parse_request, reference_words, verify_result,
)

PROJECT = Path(__file__).resolve().parents[1]


def fixture():
    # Literal eight-point clouds, including 8-bit carry/underflow and rate bits.
    return {'schema': 'gg.cloud-gpu.request.v1', 'clouds': 3, 'pointsPerCloud': 8,
        'phaseBits': 6, 'words': encode_words([
            1, 63, 64, 255, 0, 7, 128, 42,
            255, 1, 255, 1, 99, 5, 128, 240,
            12, 0, 5, 3, 250, 50, 60, 70]),
        'steps': [{'operation': 'ADD', 'source': 0, 'target': 1},
                  {'operation': 'XOR', 'source': 1, 'target': 2}], 'inverse': False}


def passed(request):
    return {'schema': 'gg.cloud-gpu.result.v1', 'status': 'PASS',
        'words': encode_words(reference_words(request)),
        'adapter': {'vendor': 'test-only', 'fallback': False},
        'timings': {'compileMs': 1, 'uploadMs': .1, 'computeWallMs': .2,
                    'readbackMs': .1, 'gpuMs': .05, 'cpuReferenceMs': .01},
        'gpuTimingResolved': False, 'residentDuringProgram': True,
        'hostTransfersBetweenSteps': 0, 'correctness': {'mismatches': 0, 'inverseMismatches': 0},
        'persistentSession': True, 'residentAfterProgram': True, 'stateReused': False,
        'uploadCount': 1, 'sessionRuns': 1, 'cumulativeUploads': 1,
        'gpuStateBytes': request['clouds'] * request['pointsPerCloud'] * 4}


class MockRuntime:
    """Protocol fixture, not evidence of actual GPU residency or execution."""
    def __init__(self, *, entered=None, proceed=None, close_proceed=None, result=None):
        self.entered, self.proceed, self.close_proceed = entered, proceed, close_proceed
        self.result = result
        self.opens = self.runs = self.closes = self.uploads = 0
        self.closed = False
        self.last_words = None
        self.last_dimensions = None

    def open(self):
        if self.closed:
            raise RuntimeError('closed runtime')
        self.opens += 1
        return self

    def evaluate(self, request):
        self.runs += 1
        if self.entered:
            self.entered.set()
        if self.proceed:
            self.proceed.wait(3)
        if isinstance(self.result, Exception):
            raise self.result
        if self.result is not None:
            return copy.deepcopy(self.result)
        value = passed(request)
        dimensions = tuple(request[key] for key in ('clouds', 'pointsPerCloud', 'phaseBits'))
        reused = self.last_words == request['words'] and self.last_dimensions == dimensions
        self.uploads += int(not reused)
        value.update(stateReused=reused, uploadCount=int(not reused), sessionRuns=self.runs,
                     cumulativeUploads=self.uploads)
        if reused:
            value['timings']['uploadMs'] = 0
        self.last_words, self.last_dimensions = value['words'], dimensions
        return value

    def close(self):
        self.closes += 1
        if self.close_proceed:
            self.close_proceed.wait(3)
        self.closed = True
        return {'browser_stopped': True, 'scratch_cleaned': True, 'scratch_bytes_before_cleanup': 0}


def wait_state(session, terminal=('PASS', 'ERROR', 'UNAVAILABLE', 'SOFTWARE_ONLY', 'CANCELLED')):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        value = session.status()
        if value['status'] in terminal:
            return value
        time.sleep(.005)
    raise AssertionError('owned controller did not finish')


def wait_idle(session):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        value = session.resident()
        if value['status'] == 'IDLE':
            return value
        time.sleep(.005)
    raise AssertionError('owned runtime was not released')


class CloudGpuTests(unittest.TestCase):
    def test_literal_reference_wraps_and_inverse_reverses_dependent_steps(self):
        request = parse_request(json.dumps(fixture()))
        actual = reference_words(request)
        self.assertEqual(actual[:8], [1, 63, 64, 255, 0, 7, 128, 42])
        self.assertEqual(actual[8:16], [0, 64, 63, 0, 99, 12, 0, 26])
        self.assertEqual(actual[16:], [12, 64, 58, 3, 153, 62, 60, 92])
        inverse = dict(request, words=encode_words(actual), inverse=True)
        self.assertEqual(effective_steps(inverse), [
            {'operation': 'XOR', 'source': 1, 'target': 2},
            {'operation': 'SUB', 'source': 0, 'target': 1}])
        self.assertEqual(reference_words(inverse), decode_words(request['words'], 24))

    def test_request_rejects_bounds_aliases_and_noncanonical_ipc_before_work(self):
        cases = []
        for key, value in [('clouds', True), ('clouds', 17), ('pointsPerCloud', 7),
                           ('phaseBits', 13), ('inverse', 0), ('schema', 'wrong')]:
            value_case = fixture(); value_case[key] = value; cases.append(value_case)
        for steps in [[], [{}], [{'operation': 'ADD', 'source': 1, 'target': 1}],
                      [{'operation': 'ADD', 'source': True, 'target': 1}],
                      [{'operation': 'bad', 'source': 0, 'target': 1}],
                      [{'operation': 'ADD', 'source': 0, 'target': 1}] * 65]:
            cases.append(dict(fixture(), steps=steps))
        cases += [dict(fixture(), extra='no'), dict(fixture(), words=''),
                  dict(fixture(), words=fixture()['words'] + '\n')]
        bad_word = fixture(); values = decode_words(bad_word['words'], 24)
        values[0] = 256; bad_word['words'] = encode_words(values); cases.append(bad_word)
        total_budget = fixture(); total_budget.update(clouds=16, pointsPerCloud=2048)
        cases.append(total_budget)
        for value in cases:
            with self.subTest(value={k: v for k, v in value.items() if k != 'words'}):
                with self.assertRaises(CloudGpuError):
                    parse_request(json.dumps(value))
        for raw in ['x' * 65537, '{}', '{"schema":1,"schema":2}', 'NaN']:
            with self.assertRaises(CloudGpuError):
                parse_request(raw)
        session = CloudGpuSession()
        with patch('backend.game_engine_logic_lab.BrowserGpuRuntime') as worker:
            self.assertEqual(session.request('start', '{}')['status'], 'ERROR')
            worker.assert_not_called()
            self.assertEqual(session.status()['status'], 'IDLE')

    def test_result_rechecks_every_word_and_scopes_without_trusting_report(self):
        request = fixture()
        result = verify_result(request, passed(request))
        self.assertTrue(result['backendVerified'])
        self.assertEqual(result['backendMismatches'], 0)
        bad = passed(request); words = decode_words(bad['words'], 24)
        words[23] ^= 1; bad['words'] = encode_words(words)
        with self.assertRaisesRegex(CloudGpuError, 'GPU_OUTPUT_MISMATCH'):
            verify_result(request, bad)
        for mutation in [lambda r: r.update(residentDuringProgram=False),
                         lambda r: r.update(hostTransfersBetweenSteps=1),
                         lambda r: r['correctness'].update(inverseMismatches=1),
                         lambda r: r['adapter'].update(fallback=True),
                         lambda r: r['timings'].update(uploadMs=float('nan')),
                         lambda r: r.update(gpuTimingResolved=True)]:
            broken = passed(request); mutation(broken)
            with self.assertRaises(CloudGpuError): verify_result(request, broken)
        unavailable = verify_result(request, {'status': 'UNAVAILABLE', 'words': 'never-commit'})
        self.assertNotIn('words', unavailable)

    def test_serial_admission_atomic_pass_reuses_runtime_without_reupload(self):
        entered, proceed = threading.Event(), threading.Event()
        runtime = MockRuntime(entered=entered, proceed=proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        request = fixture()
        try:
            self.assertEqual(session.request('start', json.dumps(request))['status'], 'RUNNING')
            self.assertTrue(entered.wait(2))
            self.assertEqual(session.request('start', json.dumps(request))['status'], 'BUSY')
            proceed.set()
            first = wait_state(session)
            self.assertEqual(first['status'], 'PASS')
            self.assertFalse(first['result']['stateReused'])
            first['result']['words'] = 'edited'
            self.assertNotEqual(session.status()['result']['words'], 'edited')
            telemetry = session.request('resident')
            self.assertEqual(telemetry['status'], 'RESIDENT')
            self.assertEqual(telemetry['gpuStateBytes'], 96)
            self.assertGreater(telemetry['leaseRemainingMs'], 0)
            self.assertLessEqual(telemetry['leaseRemainingMs'], 60_000)
            self.assertNotIn('words', telemetry)
            inverse = dict(request, words=session.status()['result']['words'], inverse=True)
            # Polling PASS must observe admission already clear; no join first.
            self.assertEqual(session.request('start', json.dumps(inverse))['status'], 'RUNNING')
            second = wait_state(session)
            self.assertEqual(second['status'], 'PASS')
            self.assertEqual(second['result']['words'], request['words'])
            self.assertTrue(second['result']['stateReused'])
            self.assertEqual(second['result']['uploadCount'], 0)
            self.assertEqual(second['result']['sessionRuns'], 2)
            self.assertEqual(runtime.closes, 0)
            # CPU model edit is a new upload on this same owned runtime.
            changed = dict(request, words=encode_words([0] * 24))
            session.request('start', json.dumps(changed))
            third = wait_state(session)
            self.assertFalse(third['result']['stateReused'])
            self.assertEqual(third['result']['cumulativeUploads'], 2)
            self.assertEqual(runtime.runs, 3)
        finally:
            session.close()
        self.assertEqual(runtime.closes, 1)
        self.assertEqual(session.request('start', json.dumps(request))['status'], 'ERROR')

    def test_fake_clock_telemetry_separates_idle_renewal_from_fixed_lifetime(self):
        clock = [1000.0]
        timers = []

        class NoTimer:
            def cancel(self):
                pass

        def timer(delay, callback, *args):
            timers.append((delay, callback, args))
            return NoTimer()

        class ClockRuntime(MockRuntime):
            def evaluate(self, request):
                clock[0] += 25
                return super().evaluate(request)

        runtime = ClockRuntime()
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        with patch('backend.game_engine_cloud_gpu.time.monotonic', side_effect=lambda: clock[0]), \
                patch.object(session, '_timer', side_effect=timer):
            try:
                session.request('start', json.dumps(fixture()))
                session._thread.join(2)
                first = session.status()
                self.assertEqual(first['status'], 'PASS')
                self.assertEqual(first['leaseRemainingMs'], 60000)
                self.assertEqual(first['lifetimeRemainingMs'], 575000)
                clock[0] += 55
                before = session.resident()
                self.assertEqual(before['leaseRemainingMs'], 5000)
                self.assertEqual(before['lifetimeRemainingMs'], 520000)
                session.request('start', json.dumps(fixture()))
                session._thread.join(2)
                second = session.status()
                self.assertEqual(second['status'], 'PASS')
                self.assertEqual(second['leaseRemainingMs'], 60000)
                self.assertEqual(second['lifetimeRemainingMs'], 495000)
                self.assertEqual([delay for delay, _, _ in timers].count(600), 1,
                                 'new jobs cannot renew the native hard lifetime')
                clock[0] = 1600
                session._expire_runtime(runtime, 'LIFETIME')
                session._cleanup_thread.join(2)
                expired = session.resident()
                self.assertEqual(expired['status'], 'IDLE')
                self.assertEqual(expired['lifetimeRemainingMs'], 0)
                self.assertEqual(runtime.closes, 1)
            finally:
                session.close()

    def test_cancel_rejects_late_pass_and_release_blocks_new_admission(self):
        entered, proceed, close_proceed = threading.Event(), threading.Event(), threading.Event()
        runtime = MockRuntime(entered=entered, proceed=proceed, close_proceed=close_proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            self.assertEqual(session.cancel()['status'], 'IDLE')
            session.request('start', json.dumps(fixture()))
            self.assertTrue(entered.wait(2))
            self.assertEqual(session.cancel()['status'], 'CANCELLED')
            self.assertEqual(session.resident()['status'], 'RELEASING')
            self.assertEqual(session.request('start', json.dumps(fixture()))['status'], 'BUSY')
            proceed.set(); session._thread.join(3)
            self.assertEqual(session.status()['status'], 'CANCELLED')
            self.assertNotIn('result', session.status())
            close_proceed.set()
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertFalse(session._closed)
        finally:
            proceed.set(); close_proceed.set(); session.close()

    def test_idle_waits_for_cancelled_worker_after_independent_runtime_cleanup(self):
        entered, proceed, closed = threading.Event(), threading.Event(), threading.Event()
        class IndependentlyClosingRuntime(MockRuntime):
            def close(self):
                result = super().close()
                closed.set()
                return result
        old = IndependentlyClosingRuntime(entered=entered, proceed=proceed)
        replacement = MockRuntime()
        runtimes = iter((old, replacement))
        session = CloudGpuSession(runtime_factory=lambda: next(runtimes))
        try:
            self.assertEqual(session.request('start', json.dumps(fixture()))['status'], 'RUNNING')
            self.assertTrue(entered.wait(2))
            session.cancel()
            self.assertTrue(closed.wait(2))
            # Cleanup and evaluation have independent completion signals. The
            # closed runtime has published clean metadata while its cancelled
            # evaluator is deliberately still held inside evaluate().
            session._cleanup_thread.join(2)
            self.assertFalse(session._cleanup_thread.is_alive())
            pending = session.resident()
            self.assertTrue(pending['controller_scratch_cleaned'])
            self.assertEqual(pending['status'], 'RELEASING')
            self.assertFalse(pending['resident'])
            self.assertEqual(session.request('start', json.dumps(fixture()))['status'], 'BUSY')
            proceed.set()
            self.assertEqual(wait_idle(session)['status'], 'IDLE')
            # No failed start is retried: the first admission after verified
            # IDLE succeeds and uses a fresh owned runtime.
            self.assertEqual(session.request('start', json.dumps(fixture()))['status'], 'RUNNING')
            self.assertEqual(wait_state(session)['status'], 'PASS')
            self.assertEqual(replacement.runs, 1)
        finally:
            proceed.set()
            session.close()

    def test_explicit_idle_release_closes_and_next_request_gets_fresh_runtime(self):
        runtimes = []
        def make_runtime():
            runtime = MockRuntime(); runtimes.append(runtime); return runtime
        session = CloudGpuSession(runtime_factory=make_runtime)
        try:
            session.request('start', json.dumps(fixture())); wait_state(session)
            session.request('release')
            released = wait_idle(session)
            self.assertTrue(released['controller_scratch_cleaned'])
            self.assertEqual(runtimes[0].closes, 1)
            session.request('start', json.dumps(fixture()))
            value = wait_state(session)
            self.assertEqual(value['status'], 'PASS')
            self.assertFalse(value['result']['stateReused'])
            self.assertEqual(len(runtimes), 2)
            # A stale lifetime timer for the old runtime cannot close the new.
            session._expire_runtime(runtimes[0], 'LIFETIME')
            self.assertEqual(session.resident()['status'], 'RESIDENT')
        finally:
            session.close()

    def test_idle_lease_and_hard_lifetime_are_bounded_without_compute(self):
        for options in ({'idle_timeout': .06}, {'idle_timeout': .5, 'lifetime': .08}):
            with self.subTest(options=options):
                runtime = MockRuntime()
                session = CloudGpuSession(runtime_factory=lambda: runtime, **options)
                try:
                    session.request('start', json.dumps(fixture()))
                    self.assertEqual(wait_state(session)['status'], 'PASS')
                    time.sleep(.12)
                    self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
                    self.assertEqual(runtime.runs, 1)
                    self.assertEqual(runtime.closes, 1)
                finally:
                    session.close()
        for options in ({'idle_timeout': 61}, {'lifetime': 601}, {'operation_timeout': 111},
                        {'idle_timeout': 0}, {'lifetime': True}, {'operation_timeout': float('nan')}):
            with self.assertRaises(CloudGpuError):
                CloudGpuSession(**options)

    def test_stale_idle_callback_cannot_expire_new_lease_on_same_runtime(self):
        runtime = MockRuntime()
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(fixture())); wait_state(session)
            session._expire_runtime(runtime, 'IDLE')
            self.assertEqual(session.resident()['status'], 'RESIDENT')
            self.assertEqual(runtime.closes, 0)
        finally:
            session.close()

    def test_operation_watchdog_interrupts_runtime_and_late_success_never_commits(self):
        entered, proceed = threading.Event(), threading.Event()
        class InterruptibleRuntime(MockRuntime):
            def close(self):
                proceed.set()
                return super().close()
        runtime = InterruptibleRuntime(entered=entered, proceed=proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime, operation_timeout=.08)
        try:
            session.request('start', json.dumps(fixture())); self.assertTrue(entered.wait(2))
            session._thread.join(3)
            value = session.status()
            self.assertEqual(value['status'], 'ERROR')
            self.assertEqual(value['error'], 'GPU_OPERATION_TIMEOUT')
            self.assertNotIn('result', value)
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:
            session.close()

    def test_invalid_or_nonpersistent_results_discard_runtime_and_output(self):
        wrong = passed(fixture()); wrong['words'] = fixture()['words']
        bad_persistence = passed(fixture()); bad_persistence['residentAfterProgram'] = False
        bad_upload = passed(fixture()); bad_upload['uploadCount'] = 0
        bad_bytes = passed(fixture()); bad_bytes['gpuStateBytes'] = 0
        bad_account = passed(fixture()); bad_account['sessionRuns'] = True
        for result in ('not-structured', wrong, bad_persistence, bad_upload, bad_bytes,
                       bad_account, RuntimeError('secret local payload must not appear')):
            session = CloudGpuSession(runtime_factory=lambda: MockRuntime(result=result))
            try:
                session.request('start', json.dumps(fixture()))
                value = wait_state(session)
                self.assertEqual(value['status'], 'ERROR')
                self.assertNotIn('result', value)
                self.assertNotIn('secret', str(value))
                self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            finally:
                session.close()

    def test_unverified_release_blocks_new_runtime_and_reports_cleanup_failure(self):
        class UnverifiedRuntime(MockRuntime):
            def close(self):
                return {'browser_stopped': False, 'scratch_cleaned': True, 'cleanup_error': 'GPU_BROWSER_STOP_FAILED'}
        session = CloudGpuSession(runtime_factory=UnverifiedRuntime)
        try:
            session.request('start', json.dumps(fixture())); wait_state(session)
            session.release()
            value = wait_idle(session)
            self.assertFalse(value['controller_scratch_cleaned'])
            self.assertEqual(value['error'], 'GPU_RELEASE_UNVERIFIED')
            self.assertEqual(session.request('start', json.dumps(fixture()))['error'], 'GPU_RELEASE_UNVERIFIED')
        finally:
            session.close()

    def test_fake_reuse_or_counter_claim_is_not_trusted(self):
        class CounterRuntime(MockRuntime):
            def evaluate(self, request):
                value = super().evaluate(request)
                if self.runs == 2:
                    value['cumulativeUploads'] += 1
                return value
        session = CloudGpuSession(runtime_factory=CounterRuntime)
        try:
            session.request('start', json.dumps(fixture())); first = wait_state(session)
            request = dict(fixture(), words=first['result']['words'])
            session.request('start', json.dumps(request))
            value = wait_state(session)
            self.assertEqual(value['status'], 'ERROR')
            self.assertEqual(value['error'], 'GPU_SESSION_ACCOUNTING_INVALID')
            self.assertNotIn('result', value)
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:
            session.close()

    def test_non_success_status_strips_words_and_closes_runtime(self):
        runtime = MockRuntime(result={'status': 'UNAVAILABLE', 'error': 'NO_ADAPTER', 'words': 'never-commit'})
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(fixture()))
            value = wait_state(session)
            self.assertEqual(value['status'], 'UNAVAILABLE')
            self.assertNotIn('words', value['result'])
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertEqual(runtime.closes, 1)
        finally:
            session.close()

    def test_cancel_cleanup_of_actual_owned_scratch_without_payload_logs(self):
        from backend.test_artifact_budget import ArtifactBudget
        entered, proceed = threading.Event(), threading.Event()
        folders = []
        class OwnedRuntime(MockRuntime):
            def open(self):
                super().open()
                self.scratch = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
                self.scratch.__enter__()
                folders.append(self.scratch.path)
                (self.scratch.path / 'owned-probe').write_bytes(b'probe')
                return self
            def close(self):
                self.closes += 1
                amount = self.scratch.check_budget()['artifact_bytes']
                self.scratch.__exit__(None, None, None)
                self.closed = True
                proceed.set()
                return {'browser_stopped': True, 'scratch_cleaned': not self.scratch.path.exists(), 'scratch_bytes_before_cleanup': amount}
        session = CloudGpuSession(runtime_factory=lambda: OwnedRuntime(entered=entered, proceed=proceed))
        try:
            session.request('start', json.dumps(fixture())); self.assertTrue(entered.wait(2))
            self.assertTrue((folders[0] / 'owned-probe').is_file())
            session.cancel(); session._thread.join(3)
            value = wait_idle(session)
            self.assertFalse(folders[0].exists())
            self.assertEqual(session.status()['status'], 'CANCELLED')
            self.assertTrue(value['controller_scratch_cleaned'])
            self.assertEqual(value['controller_scratch_bytes_reclaimed'], 5)
        finally:
            session.close()

    def test_host_idle_status_cancel_are_lazy_and_qml_forwards_hides(self):
        tree = ast.parse((PROJECT / 'backend/chat_surface_host.py').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                      and n.name == 'gameEngineCloudGpu')
        method.decorator_list = []
        namespace = {'json': json}
        exec(compile(ast.Module(body=[method], type_ignores=[]), '<owned-host-method>', 'exec'), namespace)
        host = types.SimpleNamespace()
        for action in ('status', 'cancel'):
            self.assertEqual(json.loads(namespace['gameEngineCloudGpu'](host, action, '')),
                             {'status': 'IDLE'})
            self.assertFalse(hasattr(host, '_game_cloud_gpu'))
        qml = (PROJECT / 'qml/components/GameEngineCloudLab.qml').read_text(encoding='utf-8')
        self.assertIn('function gpu(action: string, payload: string): string', qml)
        self.assertIn('if (!sceneActive) cancelGpu()', qml)
        self.assertIn('root.cancelGpu()', qml)


if __name__ == '__main__':
    unittest.main()
