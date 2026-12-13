"""Bounded SHA-256 request/receipt verification and mixed GPU-session ownership.

Hashlib supplies the independent native digest oracle. Runtime fixtures below
test protocol/lifecycle only, never GPU execution or hardware speed.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend.game_engine_cloud_gpu import (
    CloudGpuError, CloudGpuSession, HASH_INPUT_LIMIT, HASH_KERNEL, HASH_MESSAGE_LIMIT,
    HASH_REQUEST_LIMIT, HASH_SCHEMA, KERNEL, decode_words, encode_words, hash_messages,
    main, parse_request, reference_words, verify_result,
)
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_gpu import MockRuntime, fixture, wait_idle, wait_state


def hash_fixture(messages=(b'', b'abc', bytes(range(256)))):
    return {'schema': HASH_SCHEMA,
            'messages': [base64.b64encode(raw).decode('ascii') for raw in messages]}


def hash_passed(request, gpu_bytes=0):
    raw = [base64.b64decode(encoded, validate=True) for encoded in request['messages']]
    return {'schema': 'gg.cloud-gpu.hash-result.v1', 'status': 'PASS',
        'digests': [hashlib.sha256(value).hexdigest() for value in raw],
        'adapter': {'vendor': 'test-protocol-only', 'fallback': False},
        'timings': {'compileMs': 1, 'uploadMs': .1, 'computeWallMs': .2,
                    'readbackMs': .1, 'gpuMs': .05, 'cpuReferenceMs': .01},
        'gpuTimingResolved': False,
        'correctness': {'mismatches': 0, 'checkedMessages': len(raw)},
        'messageCount': len(raw), 'inputBytes': sum(map(len, raw)),
        'paddedBytes': sum(((len(value) + 9 + 63) // 64) * 64 for value in raw),
        'uploadCount': 2, 'readbackCount': 1,
        'configuration': {'messageCount': len(raw), 'totalBytes': sum(map(len, raw))},
        'persistentSession': True, 'residentAfterJob': True,
        'hashBuffersRetained': False, 'gpuStateBytes': gpu_bytes}


class MixedRuntime(MockRuntime):
    def __init__(self, *, hash_result=None, **options):
        super().__init__(**options)
        self.hash_runs = 0
        self.scripts = []
        self.hash_result = hash_result

    def evaluate(self, request):
        self.scripts.append(self.script_path)
        if request['schema'] != HASH_SCHEMA:
            return super().evaluate(request)
        self.hash_runs += 1
        if self.entered:
            self.entered.set()
        if self.proceed:
            self.proceed.wait(3)
        if self.hash_result is not None:
            return copy.deepcopy(self.hash_result)
        gpu_bytes = self.last_dimensions[0] * self.last_dimensions[1] * 4 if self.last_dimensions else 0
        return hash_passed(request, gpu_bytes)


class CloudGpuHashTests(unittest.TestCase):
    def test_strict_canonical_byte_batch_bounds_before_starting_any_runtime(self):
        request = hash_fixture()
        self.assertEqual(hash_messages(parse_request(json.dumps(request))),
                         [b'', b'abc', bytes(range(256))])
        maximum = hash_fixture([b'x' * HASH_MESSAGE_LIMIT] * 4 + [b''] * 13)
        self.assertEqual(sum(map(len, hash_messages(parse_request(json.dumps(maximum))))), HASH_INPUT_LIMIT)
        invalid = [dict(request, ignored=True), dict(request, messages=[]),
            dict(request, messages=[''] * 18), dict(request, messages=True),
            dict(request, messages=['YR==']), dict(request, messages=['YWJj\n']),
            dict(request, messages=['é']), dict(request, messages=[3]),
            hash_fixture([b'x' * (HASH_MESSAGE_LIMIT + 1)]),
            hash_fixture([b'x' * HASH_MESSAGE_LIMIT] * 4 + [b'x'])]
        session = CloudGpuSession()
        with patch('backend.game_engine_logic_lab.BrowserGpuRuntime') as runtime:
            for value in invalid:
                with self.subTest(case={key: type(item).__name__ for key, item in value.items()}):
                    self.assertEqual(session.request('start', json.dumps(value))['status'], 'ERROR')
            runtime.assert_not_called()
        for value in [' ' * (HASH_REQUEST_LIMIT + 1), '{"schema":"' + HASH_SCHEMA + '","messages":[],"messages":[]}']:
            with self.assertRaises(CloudGpuError):
                parse_request(value)
        # A hash allowance cannot enlarge the existing program protocol.
        with self.assertRaisesRegex(CloudGpuError, 'GPU_REQUEST_SIZE_INVALID'):
            parse_request(json.dumps(fixture()) + ' ' * 65_536)

    def test_native_digest_oracle_handles_exact_padding_boundaries_and_empty_bytes(self):
        values = [bytes((i * 73 + 19) & 255 for i in range(length))
                  for length in (0, 1, 55, 56, 63, 64, 65, 119, 120, 127, 128, 129, 131_072)]
        request = hash_fixture(values)
        result = verify_result(request, hash_passed(request))
        self.assertEqual(result['digests'], [hashlib.sha256(value).hexdigest() for value in values])
        self.assertTrue(result['backendVerified'])
        self.assertEqual(result['backendMismatches'], 0)
        self.assertGreaterEqual(result['backendVerifyMs'], 0)
        literal = verify_result(hash_fixture([b'', b'abc']), hash_passed(hash_fixture([b'', b'abc'])))
        self.assertEqual(literal['digests'], [
            'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
            'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'])

    def test_receipt_rejects_wrong_digests_reordering_counts_and_false_gpu_scope(self):
        request = hash_fixture()
        mutations = [lambda value: value.update(schema='wrong'),
            lambda value: value.update(digests=['0' * 64] * 3),
            lambda value: value.update(digests=list(reversed(value['digests']))),
            lambda value: value.update(digests=[item.upper() for item in value['digests']]),
            lambda value: value.update(digests=value['digests'][:-1]),
            lambda value: value.update(messageCount=True),
            lambda value: value.update(inputBytes=0),
            lambda value: value.update(paddedBytes=0),
            lambda value: value.update(uploadCount=True),
            lambda value: value.update(readbackCount=2),
            lambda value: value['correctness'].update(mismatches=1),
            lambda value: value['correctness'].update(checkedMessages=2),
            lambda value: value.update(hashBuffersRetained=True),
            lambda value: value['adapter'].update(fallback=True),
            lambda value: value['timings'].update(uploadMs=float('nan')),
            lambda value: value.update(gpuTimingResolved=True)]
        for mutation in mutations:
            value = hash_passed(request); mutation(value)
            with self.subTest(mutation=mutations.index(mutation)):
                with self.assertRaises(CloudGpuError):
                    verify_result(request, value)
        failed = verify_result(request, {'status': 'ERROR', 'error': 'GPU_FAILURE',
                                         'digests': ['never-commit'], 'words': 'never-commit'})
        self.assertNotIn('digests', failed)
        self.assertNotIn('words', failed)

    def test_hash_only_session_is_resident_without_claiming_a_cloud_state_buffer(self):
        runtime = MixedRuntime()
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            for request in (hash_fixture(), hash_fixture([b'next manifest'])):
                self.assertEqual(session.request('start', json.dumps(request))['status'], 'RUNNING')
                self.assertEqual(wait_state(session)['status'], 'PASS')
                retained = session.resident()
                self.assertEqual(retained['status'], 'RESIDENT')
                self.assertTrue(retained['resident'])
                self.assertEqual(retained['gpuStateBytes'], 0)
                self.assertNotIn('digests', retained)
                self.assertNotIn('messages', retained)
            self.assertEqual(runtime.hash_runs, 2)
            self.assertEqual(runtime.runs, 0)
            self.assertEqual(runtime.closes, 0)
            self.assertEqual(runtime.scripts, [HASH_KERNEL, HASH_KERNEL])
            session.release()
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertEqual(runtime.closes, 1)
        finally:
            session.close()

    def test_hash_interleaving_preserves_exact_compute_reuse_and_inverse_history(self):
        runtime = MixedRuntime()
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        original = fixture()
        try:
            session.request('start', json.dumps(original))
            forward = wait_state(session)
            self.assertEqual(forward['status'], 'PASS')
            self.assertEqual(forward['result']['sessionRuns'], 1)
            before_signature = session._retained_signature
            for request in (hash_fixture(), hash_fixture([b'Merkle manifest bytes'])):
                session.request('start', json.dumps(request))
                value = wait_state(session)
                self.assertEqual(value['status'], 'PASS')
                self.assertEqual(value['result']['gpuStateBytes'], 96)
                self.assertEqual(session._retained_signature, before_signature)
                self.assertEqual(session._resident_runs, 1)
                self.assertEqual(session._resident_uploads, 1)
            inverse_request = dict(original, words=forward['result']['words'], inverse=True)
            session.request('start', json.dumps(inverse_request))
            inverse = wait_state(session)
            self.assertEqual(inverse['status'], 'PASS')
            self.assertEqual(inverse['result']['words'], original['words'])
            self.assertTrue(inverse['result']['stateReused'])
            self.assertEqual(inverse['result']['uploadCount'], 0)
            self.assertEqual(inverse['result']['sessionRuns'], 2)
            self.assertEqual(inverse['result']['cumulativeUploads'], 1)
            self.assertEqual(runtime.scripts, [KERNEL, HASH_KERNEL, HASH_KERNEL, KERNEL])
        finally:
            session.close()

    def test_hash_only_idle_lease_expires_without_any_automatic_work(self):
        runtime = MixedRuntime()
        session = CloudGpuSession(runtime_factory=lambda: runtime, idle_timeout=.05)
        try:
            session.request('start', json.dumps(hash_fixture()))
            self.assertEqual(wait_state(session)['status'], 'PASS')
            time.sleep(.09)
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            self.assertEqual(runtime.hash_runs, 1)
            self.assertEqual(runtime.closes, 1)
        finally:
            session.close()

    def test_cancelled_hash_discards_late_valid_digest_output_and_closes_runtime(self):
        entered, proceed = threading.Event(), threading.Event()
        class InterruptibleRuntime(MixedRuntime):
            def close(self):
                proceed.set()
                return super().close()
        runtime = InterruptibleRuntime(entered=entered, proceed=proceed)
        session = CloudGpuSession(runtime_factory=lambda: runtime)
        try:
            session.request('start', json.dumps(hash_fixture()))
            self.assertTrue(entered.wait(2))
            self.assertEqual(session.cancel()['status'], 'CANCELLED')
            session._thread.join(3)
            self.assertEqual(session.status()['status'], 'CANCELLED')
            self.assertNotIn('result', session.status())
            self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
        finally:
            proceed.set(); session.close()

    def test_bad_hash_persistence_or_compute_byte_claim_never_keeps_runtime(self):
        request = hash_fixture()
        for field, value in (('residentAfterJob', False), ('gpuStateBytes', 96), ('gpuStateBytes', False)):
            output = hash_passed(request); output[field] = value
            runtime = MixedRuntime(hash_result=output)
            session = CloudGpuSession(runtime_factory=lambda: runtime)
            try:
                session.request('start', json.dumps(request))
                result = wait_state(session)
                self.assertEqual(result['status'], 'ERROR')
                self.assertNotIn('result', result)
                self.assertTrue(wait_idle(session)['controller_scratch_cleaned'])
            finally:
                session.close()

    def test_finite_cli_uses_hash_kernel_and_reports_resources_released(self):
        request = hash_fixture([b'abc'])
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            request_file = scratch.path / 'request.json'
            request_file.write_text(json.dumps(request), encoding='utf-8')
            captured = io.StringIO()
            with patch('backend.game_engine_logic_lab.run_browser_gpu', return_value=hash_passed(request)) as runner, \
                 contextlib.redirect_stdout(captured):
                code = main(['--request-file', str(request_file)])
            self.assertEqual(code, 0)
            self.assertEqual(runner.call_args.kwargs['script_path'], HASH_KERNEL)
            output = json.loads(captured.getvalue())
            self.assertTrue(output['backendVerified'])
            self.assertFalse(output['residentAfterJob'])


def run_hardware_check():
    """Explicit real-GPU boundary/interleaving check; no raw fixtures retained."""
    def run(session, request):
        started = time.perf_counter()
        admitted = session.request('start', json.dumps(request, separators=(',', ':')))
        assert admitted.get('status') == 'RUNNING', {key: admitted.get(key) for key in ('status', 'error')}
        deadline = time.monotonic() + 90
        while True:
            state = session.status()
            if state['status'] != 'RUNNING':
                break
            assert time.monotonic() < deadline, 'HASH_CONTROLLER_HARDWARE_TIMEOUT'
            time.sleep(.01)
        assert state['status'] == 'PASS', {key: state.get(key) for key in ('status', 'error')}
        return state['result'], (time.perf_counter() - started) * 1000

    session = CloudGpuSession()
    try:
        original = [(i * 73 + 19) & 255 for i in range(8192)]
        program = {'schema': 'gg.cloud-gpu.request.v1', 'clouds': 4, 'pointsPerCloud': 2048,
            'phaseBits': 6, 'words': encode_words(original), 'inverse': False, 'steps': [
                {'operation': 'ADD', 'source': 0, 'target': 1},
                {'operation': 'XOR', 'source': 1, 'target': 2},
                {'operation': 'SUB', 'source': 2, 'target': 3},
                {'operation': 'ADD', 'source': 3, 'target': 0}]}
        forward, forward_ms = run(session, program)
        assert forward['adapter']['fallback'] is False
        assert decode_words(forward['words'], 8192) == reference_words(program)
        messages = [bytes((i * 73 + j * 19) & 255 for i in range(131072)) for j in range(4)] + [b''] * 13
        hashed, hash_ms = run(session, hash_fixture(messages))
        assert hashed['digests'] == [hashlib.sha256(raw).hexdigest() for raw in messages]
        assert hashed['gpuStateBytes'] == 32768 and hashed['borrowedComputeDevice']
        assert hashed['backendVerified'] and hashed['backendMismatches'] == 0
        manifest = b'GG-RELATION-CLOUD-v1\x00{"schema":"probe manifest"}'
        second, manifest_ms = run(session, hash_fixture([manifest]))
        assert second['digests'] == [hashlib.sha256(manifest).hexdigest()]
        assert second['gpuStateBytes'] == 32768 and second['borrowedComputeDevice']
        inverse, inverse_ms = run(session, dict(program, words=forward['words'], inverse=True))
        assert decode_words(inverse['words'], 8192) == original
        assert inverse['stateReused'] and inverse['uploadCount'] == 0
        assert inverse['sessionRuns'] == 2 and inverse['cumulativeUploads'] == 1
        assert not hashed['hashBuffersRetained'] and not second['hashBuffersRetained']
        session.release()
        deadline = time.monotonic() + 20
        while session.resident()['status'] == 'RELEASING':
            assert time.monotonic() < deadline, 'HASH_CONTROLLER_HARDWARE_RELEASE_TIMEOUT'
            time.sleep(.01)
        cleanup = session.resident()
        assert cleanup['status'] == 'IDLE' and cleanup.get('controller_scratch_cleaned')
        assert cleanup.get('controller_browser_stopped')
        summary = {'status': 'PASS', 'clouds': 4, 'pointsPerCloud': 2048, 'checkedWords': 8192,
            'programInstructions': 4, 'hashMessages': 17, 'hashInputBytes': 524288,
            'hashPaddedBytes': hashed['paddedBytes'], 'hashBufferBytes': hashed['hashBufferBytes'],
            'manifestMessages': 1, 'hashBatches': 2, 'adapter': hashed['adapter'], 'runtime': hashed['runtime'],
            'borrowedComputeDevice': True, 'hashMismatchCount': 0, 'computeOutputMismatches': 0,
            'inverseMismatches': 0, 'programUploadCounts': [forward['uploadCount'], inverse['uploadCount']],
            'programSessionRuns': inverse['sessionRuns'], 'programCumulativeUploads': inverse['cumulativeUploads'],
            'gpuStateBytes': 32768, 'sameOriginalWordsAfterInverse': True,
            'forwardControllerMs': forward_ms, 'hashControllerMs': hash_ms,
            'manifestControllerMs': manifest_ms, 'inverseControllerMs': inverse_ms,
            'hashTimings': hashed['timings'], 'manifestTimings': second['timings'],
            'gpuTimingResolved': hashed['gpuTimingResolved'], 'transientHashBuffersRetained': False,
            'cleanup': cleanup}
    finally:
        session.close()
    return summary


def run_runtime_profile():
    """Explicit real-GPU profile; no UI/app mutation or raw fixtures retained.

    Nine prebuilt canonical records for the existing default 8x256 model are
    hashed in one native batch. This isolates runtime overhead, not complete
    Merkle packing or the frontend's verified-record cache.
    """
    import shutil
    import statistics
    import subprocess
    from backend import game_engine_cloud_gpu as controller
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from PySide6.QtCore import QCoreApplication, QTimer

    project = Path(__file__).resolve().parents[1]
    node = shutil.which('node')
    assert node, 'INSTALLED_NODE_REQUIRED'
    script = r"""
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const root=process.argv[1];
const mathURL='data:text/javascript;base64,'+Buffer.from(readFileSync(root+'/qml/components/engine/RelationCloudMath.js','utf8')).toString('base64');
const C=await import(mathURL);
const text=readFileSync(root+'/qml/components/engine/RelationCloudMerkle.js','utf8').replace("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const M=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'));
const bundle=await M.packModel(C.createModel({clouds:8,pointsPerCloud:256,phaseBits:6,seed:20261203}));
const messages=Object.values(bundle.nodes).map(r=>Buffer.from(M.recordHashBytes(r)).toString('base64'));
console.log(JSON.stringify({schema:'gg.cloud-gpu.hash-request.v1',messages}));
"""
    # Synthetic payload IPC is captured only in RAM, never forwarded to logs.
    built = subprocess.run([node, '--input-type=module', '-e', script, str(project)],
        cwd=project, capture_output=True, timeout=30, check=False)
    assert built.returncode == 0, 'PROFILE_CANONICAL_BUILD_FAILED'
    request = parse_request(built.stdout.decode('utf-8'))
    wire = json.dumps(request, separators=(',', ':'))
    expected = [hashlib.sha256(raw).hexdigest() for raw in hash_messages(request)]
    phase = {'name': 'setup'}
    events = []

    def event(kind, began, **metadata):
        events.append({'phase': phase['name'], 'kind': kind,
                       'ms': (time.perf_counter() - began) * 1000, **metadata})

    class ProfiledRuntime(BrowserGpuRuntime):
        def open(self):
            began = time.perf_counter()
            try:
                return super().open()
            finally:
                event('runtimeOpen', began)

        def evaluate(self, settings):
            began = time.perf_counter()
            try:
                return super().evaluate(settings)
            finally:
                event('runtimeEvaluate', began)

        def _call(self, method, params=None):
            label = method
            if method == 'Runtime.evaluate':
                expression = (params or {}).get('expression', '')
                label += (':kernel' if expression.startswith('window.ggLogicLabResult=null;') else
                          ':result' if expression == 'window.ggLogicLabResult' else ':ready')
            began = time.perf_counter()
            try:
                return super()._call(method, params)
            finally:
                event('cdp:' + label, began)

        def close(self):
            began = time.perf_counter()
            try:
                return super().close()
            finally:
                event('runtimeClose', began)

    original_budget = ArtifactBudget.check_budget
    original_read = Path.read_text
    original_verify = controller.verify_result

    def timed_budget(instance):
        began = time.perf_counter()
        try:
            result = original_budget(instance)
            event('budgetCheck', began, files=result['file_count'], bytes=result['artifact_bytes'])
            return result
        except BaseException:
            event('budgetCheckFailed', began)
            raise

    def timed_read(path, *args, **kwargs):
        if path != HASH_KERNEL:
            return original_read(path, *args, **kwargs)
        began = time.perf_counter()
        try:
            return original_read(path, *args, **kwargs)
        finally:
            event('kernelSourceRead', began)

    def timed_verify(settings, value):
        began = time.perf_counter()
        try:
            return original_verify(settings, value)
        finally:
            event('nativeVerify', began)

    session = CloudGpuSession(runtime_factory=lambda: ProfiledRuntime(script_path=HASH_KERNEL))
    rows = []
    app = QCoreApplication.instance() or QCoreApplication([])

    def run(name, qt=False):
        phase['name'] = name
        first_event = len(events)
        began = time.perf_counter()
        admitted = session.request('start', wire)
        assert admitted.get('status') == 'RUNNING', 'PROFILE_ADMISSION_FAILED'
        deadline = time.monotonic() + 45
        checks = 0
        state = {'status': 'RUNNING'}

        def inspect():
            nonlocal state, checks
            checks += 1
            state = session.status()
            if state['status'] != 'RUNNING' or time.monotonic() >= deadline:
                if qt:
                    app.quit()
                return True
            return False

        if qt:
            timer = QTimer()
            timer.setInterval(1)
            timer.timeout.connect(inspect)
            timer.start()
            try:
                app.exec()
            finally:
                timer.stop()
        else:
            while not inspect():
                time.sleep(.001)
        assert state['status'] == 'PASS', {key: state.get(key) for key in ('status', 'error')}
        result = state['result']
        assert result['digests'] == expected and result['adapter']['fallback'] is False
        durations = {}
        for value in events[first_event:]:
            durations[value['kind']] = durations.get(value['kind'], 0) + value['ms']
        row = {'phase': name, 'controllerMs': (time.perf_counter() - began) * 1000,
               'statusPolls': checks, 'stageMs': durations,
               'kernelWallMs': result['kernelWallMs'], 'timings': result['timings'],
               'adapter': result['adapter'], 'runtime': result['runtime'],
               'gpuTimingResolved': result['gpuTimingResolved'], 'mismatches': 0}
        rows.append(row)

    with patch.object(ArtifactBudget, 'check_budget', timed_budget), \
         patch.object(Path, 'read_text', timed_read), \
         patch.object(controller, 'verify_result', timed_verify):
        try:
            run('cold')
            for index in range(3):
                run('warm-' + str(index + 1))
            run('warm-QCoreApplication.exec', qt=True)
            phase['name'] = 'release'
            session.release()
            deadline = time.monotonic() + 20
            while session.resident()['status'] == 'RELEASING':
                assert time.monotonic() < deadline, 'PROFILE_RELEASE_TIMEOUT'
                time.sleep(.001)
            cleanup = session.resident()
            assert cleanup.get('controller_browser_stopped') and cleanup.get('controller_scratch_cleaned'), cleanup
        finally:
            session.close()
    warm = rows[1:4]
    files = ['backend/game_engine_logic_lab.py', 'backend/game_engine_cloud_gpu.py',
             'backend/test_artifact_budget.py', 'qml/components/engine/RelationCloudGPUHashKernel.js',
             'qml/components/engine/RelationCloudWorkbench.js', 'qml/components/engine/RelationCloudGPUClient.js',
             'tests/test_game_engine_cloud_gpu_hash.py']
    return {'status': 'PASS', 'source_sha256': {name: hashlib.sha256((project / name).read_bytes()).hexdigest()
        for name in files}, 'clouds': 8, 'pointsPerCloud': 256, 'phaseBits': 6,
        'messages': len(request['messages']), 'inputBytes': sum(map(len, hash_messages(request))),
        'rows': rows, 'warmMedianControllerMs': statistics.median(row['controllerMs'] for row in warm),
        'warmMedianBudgetMs': statistics.median(row['stageMs'].get('budgetCheck', 0) for row in warm),
        'warmMedianNativeVerifyMs': statistics.median(row['stageMs'].get('nativeVerify', 0) for row in warm),
        'events': events, 'cleanup': cleanup,
        'scope': 'Nine prebuilt canonical records in one real hash batch; no frontend cache or complete Merkle packing. Nested stage times overlap and must not be added.',
        'retainedArtifacts': 'None. Synthetic requests and profiling events remain in RAM; owned Chromium profile is removed.'}


if __name__ == '__main__':
    unittest.main()
