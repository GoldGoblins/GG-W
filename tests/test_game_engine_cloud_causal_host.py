"""Finite native-host queue/lifecycle tests without a process or user state.

Fake workers are gated by Events, not timing sleeps. Every session/thread is
closed in cleanup. Cache tests mock the compiler in owned ArtifactBudget
scratch; no real compiler, installed runtime or user model is touched.
"""
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import game_engine_cloud_causal as host
from backend.test_artifact_budget import ArtifactBudget


class Mailbox:
    def __init__(self):
        self.condition = threading.Condition()
        self.items = []

    def __call__(self, identifier, raw):
        with self.condition:
            self.items.append((identifier, json.loads(raw)))
            self.condition.notify_all()

    def wait(self, count):
        with self.condition:
            if not self.condition.wait_for(lambda: len(self.items) >= count, timeout=2):
                raise AssertionError('Expected bounded native completion')
            return list(self.items)


class FakeWorker:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.close_started = threading.Event()
        self.release_close = threading.Event()
        self.requests = []
        self.closed = False
        self.block_close = False
        self.close_thread = None

    def request(self, operation, *, timeout, **data):
        self.requests.append((operation, dict(data), threading.get_ident()))
        if data.get('block'):
            self.started.set()
            if not self.release.wait(2):
                raise RuntimeError('FAKE_WORKER_DEADLINE')
        if data.get('fail'):
            self.closed = True
            raise RuntimeError('CAUSAL_NATIVE_CHILD_STOPPED')
        if data.get('invalid_result'):
            return {'value': float('nan')}
        if data.get('large_result'):
            return {'value': 'x' * 1024}
        return {'operation': operation, 'marker': data.get('marker')}

    def close(self):
        self.close_thread = threading.get_ident()
        self.closed = True
        self.close_started.set()
        if self.block_close:
            self.release_close.wait(2)
        self.release.set()


class CloudCausalHostTests(unittest.TestCase):
    def session(self, worker=None, factory=None, callback=None):
        worker = worker or FakeWorker()
        mailbox = Mailbox()
        session = host.CloudCausalSession(callback or mailbox, worker_factory=factory or (lambda: worker))

        def cleanup():
            worker.release.set()
            worker.release_close.set()
            self.assertTrue(session.close(wait=True, timeout=2), 'Owned serve/close threads must finish')
            self.assertFalse(session._thread.is_alive(), 'Owned session thread must finish')

        self.addCleanup(cleanup)
        return session, worker, mailbox

    @staticmethod
    def submit(session, identifier, *, lane='lane', operation='run', **data):
        return session.request('submit', json.dumps({'id': identifier, 'op': operation,
                                                   'data': {'lane': lane, **data}}, ensure_ascii=False))

    def test_only_the_last_release_retires_an_idle_worker_and_the_next_seed_starts_fresh(self):
        first, second = FakeWorker(), FakeWorker()
        workers = iter((first, second))
        with patch.object(host, '_EMPTY_WORKER_GRACE', .04):
            session, _, mailbox = self.session(worker=first, factory=lambda: next(workers))
            for name, lane in [('one', 'a'), ('two', 'b')]:
                self.submit(session, name, operation='seed', lane=lane)
            self.submit(session, 'three', operation='release', lane='a')
            mailbox.wait(3)
            self.assertFalse(first.close_started.wait(.15))
            self.submit(session, 'four', operation='release', lane='b')
            mailbox.wait(4)
            self.assertTrue(first.close_started.wait(2))
            self.submit(session, 'late', operation='release', lane='a')
            self.assertTrue(mailbox.wait(5)[-1][1]['result']['released'])
            self.assertIsNone(session._worker)
            self.submit(session, 'fresh', operation='seed', lane='a')
            self.assertEqual(mailbox.wait(6)[-1][1]['status'], 'PASS')
            self.assertEqual([x[0] for x in second.requests], ['seed'])

    def test_submit_returns_before_worker_completion_and_callbacks_can_reenter(self):
        session, worker, mailbox = self.session()
        began = time.monotonic()
        self.assertEqual(self.submit(session, 'one', block=True), {'status': 'PENDING'})
        self.assertLess(time.monotonic() - began, .2)
        self.assertTrue(worker.started.wait(1))
        self.assertEqual(mailbox.items, [])
        self.assertNotEqual(worker.requests[0][2], threading.get_ident())
        worker.release.set()
        self.assertEqual(mailbox.wait(1)[0][0], 'one')

        reentered = threading.Event()
        holder = {}

        def complete(identifier, raw):
            if identifier == 'first':
                self.assertEqual(self.submit(holder['session'], 'next', operation='capability'), {'status': 'PENDING'})
            else:
                holder['session'].close()
                reentered.set()

        other, _, _ = self.session(callback=complete)
        holder['session'] = other
        self.assertEqual(self.submit(other, 'first'), {'status': 'PENDING'})
        self.assertTrue(reentered.wait(2), 'Completion must not run under the admission lock')

    def test_pending_count_duplicate_and_byte_budgets_are_finite(self):
        with patch.object(host, '_MAX_PENDING', 3):
            session, worker, mailbox = self.session()
            self.assertEqual(self.submit(session, 'a', block=True)['status'], 'PENDING')
            self.assertTrue(worker.started.wait(1))
            self.assertEqual(self.submit(session, 'b')['status'], 'PENDING')
            self.assertEqual(self.submit(session, 'c')['status'], 'PENDING')
            self.assertEqual(self.submit(session, 'a')['error'], 'CAUSAL_NATIVE_DUPLICATE_REQUEST')
            self.assertEqual(self.submit(session, 'd')['error'], 'CAUSAL_NATIVE_QUEUE_FULL')
            worker.release.set()
            mailbox.wait(3)
            self.assertEqual(session._bytes, 0)
            self.assertEqual(session._pending, {})

        with patch.object(host, '_MAX_PENDING_BYTES', 180):
            session, worker, mailbox = self.session()
            self.assertEqual(self.submit(session, 'first', block=True, marker='a' * 50)['status'], 'PENDING')
            self.assertTrue(worker.started.wait(1))
            self.assertEqual(self.submit(session, 'second', marker='b' * 50)['error'], 'CAUSAL_NATIVE_QUEUE_FULL')
            worker.release.set()
            mailbox.wait(1)
            self.assertEqual(session._bytes, 0)

    def test_cancel_suppresses_late_result_and_preserves_a_reseed_with_the_same_request_id(self):
        session, worker, mailbox = self.session()
        self.assertEqual(self.submit(session, 'same', block=True, marker='old')['status'], 'PENDING')
        self.assertTrue(worker.started.wait(1))
        self.assertEqual(session.request('cancel', '{"lane":"lane"}'), {'status': 'PASS'})
        self.assertEqual(mailbox.wait(1), [('same', {'status': 'ERROR', 'error': 'GEOMETRIC_CANCELLED'})])
        self.assertEqual(self.submit(session, 'same', operation='seed', marker='new-longer-value')['status'], 'PENDING')
        worker.release.set()
        received = mailbox.wait(2)
        self.assertEqual(received[1], ('same', {'status': 'PASS', 'result': {'operation': 'seed', 'marker': 'new-longer-value'}}))
        self.assertEqual(len(received), 2)
        self.assertEqual(session._pending, {})
        self.assertEqual(session._bytes, 0, 'A stale completion must never debit a newer request')

    def test_cancelled_queued_work_never_executes_and_capacity_can_be_reused(self):
        with patch.object(host, '_MAX_PENDING', 2):
            session, worker, mailbox = self.session()
            self.assertEqual(self.submit(session, 'active', lane='active', block=True)['status'], 'PENDING')
            self.assertTrue(worker.started.wait(1))
            self.assertEqual(self.submit(session, 'queued', lane='queued')['status'], 'PENDING')
            session.cancel('queued')
            self.assertEqual(self.submit(session, 'replacement', lane='queued', operation='seed')['status'], 'PENDING')
            session.cancel('queued')
            self.assertEqual(self.submit(session, 'latest', lane='queued', operation='seed')['status'], 'PENDING',
                             'Cancelled queue entries must not exhaust newly freed capacity')
            worker.release.set()
            mailbox.wait(4)
            self.assertEqual([row[1]['lane'] for row in worker.requests], ['active', 'queued'])
            self.assertEqual([row[0] for row in worker.requests], ['run', 'seed'])
            self.assertEqual(session._pending, {})
            self.assertEqual(session._bytes, 0)

    def test_close_cancels_pending_without_publishing_and_closes_worker_off_the_caller(self):
        session, worker, mailbox = self.session()
        self.assertEqual(self.submit(session, 'active', block=True)['status'], 'PENDING')
        self.assertTrue(worker.started.wait(1))
        self.assertEqual(self.submit(session, 'queued')['status'], 'PENDING')
        worker.block_close = True
        began = time.monotonic()
        session.close()
        self.assertLess(time.monotonic() - began, .2)
        self.assertTrue(worker.close_started.wait(1))
        self.assertNotEqual(worker.close_thread, threading.get_ident())
        worker.release.set()
        session._thread.join(1)
        self.assertEqual(mailbox.items, [])
        self.assertEqual(session._bytes, 0)
        self.assertEqual(session._pending, {})
        self.assertEqual(len(worker.requests), 1)
        self.assertEqual(self.submit(session, 'late')['error'], 'CAUSAL_NATIVE_CLOSED')

    def test_a_worker_created_after_close_cannot_block_later_gui_calls_under_the_lock(self):
        worker = FakeWorker()
        worker.block_close = True
        factory_entered, release_factory = threading.Event(), threading.Event()

        def factory():
            factory_entered.set()
            release_factory.wait(2)
            return worker

        self.addCleanup(release_factory.set)
        session, _, mailbox = self.session(worker=worker, factory=factory)
        self.assertEqual(self.submit(session, 'first')['status'], 'PENDING')
        self.assertTrue(factory_entered.wait(1))
        session.close()
        release_factory.set()
        self.assertTrue(worker.close_started.wait(1))
        repeated = threading.Event()
        caller = threading.Thread(target=lambda: (session.close(), repeated.set()), daemon=True)
        caller.start()
        try:
            self.assertTrue(repeated.wait(.2), 'Slow late-worker close must not hold the admission lock')
        finally:
            worker.release_close.set()
            caller.join(2)
        self.assertEqual(mailbox.items, [])

    def test_malformed_duplicate_json_unicode_and_size_reject_before_worker_creation(self):
        factories = []
        session, _, _ = self.session(factory=lambda: factories.append(True))
        bad = ['', 'null', '[]', '{', '{"id":"a","id":"b","op":"run","data":{"lane":"l"}}',
               '{"id":"a","op":"run","data":{"lane":"l","lane":"x"}}',
               '{"id":"a","op":"run","data":{"lane":"l","value":NaN}}',
               '{"id":"a","op":"run","data":{"lane":"l","value":Infinity}}',
               '{"id":"a","op":"bad","data":{"lane":"l"}}',
               '{"id":"a","op":"run","data":{"lane":"bad space"}}',
               '{"id":"a","op":"run","data":{}}']
        for raw in bad:
            self.assertEqual(session.request('submit', raw)['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
        self.assertEqual(session.request('submit', b'{}')['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
        self.assertEqual(session.request('other', '{}')['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
        self.assertEqual(session.request('cancel', '{"lane":"l","extra":1}')['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
        with patch.object(host, 'MAX_MESSAGE', 256):
            raw = json.dumps({'id': 'a', 'op': 'seed', 'data': {'lane': 'l', 'value': '€' * 80}}, ensure_ascii=False)
            self.assertLess(len(raw), 256)
            self.assertGreater(len(raw.encode('utf-8')), 256)
            self.assertEqual(session.request('submit', raw)['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
            self.assertEqual(session.request('submit', ' ' * 257)['error'], 'CAUSAL_NATIVE_REQUEST_INVALID')
        self.assertEqual(factories, [])

    def test_invalid_or_oversized_worker_responses_complete_with_bounded_errors(self):
        session, _, mailbox = self.session()
        self.assertEqual(self.submit(session, 'nan', invalid_result=True)['status'], 'PENDING')
        answer = mailbox.wait(1)[0][1]
        self.assertEqual(answer['status'], 'ERROR')
        self.assertTrue(answer['error'].startswith('CAUSAL_NATIVE_'))
        with patch.object(host, 'MAX_MESSAGE', 256):
            self.assertEqual(self.submit(session, 'large', large_result=True)['status'], 'PENDING')
            self.assertEqual(mailbox.wait(2)[1][1], {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_RESPONSE_CAPACITY'})
        self.assertEqual(session._pending, {})
        self.assertEqual(session._bytes, 0)

    def test_stopped_child_is_not_replayed_and_only_a_new_request_creates_a_fresh_worker(self):
        first, second = FakeWorker(), FakeWorker()
        factories = []

        def factory():
            value = first if not factories else second
            factories.append(value)
            return value

        session, _, mailbox = self.session(worker=first, factory=factory)
        self.addCleanup(second.release.set)
        self.assertEqual(self.submit(session, 'reused', fail=True)['status'], 'PENDING')
        self.assertEqual(mailbox.wait(1)[0][1], {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_CHILD_STOPPED'})
        self.assertEqual(factories, [first], 'The failed operation must never silently replay')
        self.assertEqual(self.submit(session, 'reused', operation='seed', marker='fresh-source')['status'], 'PENDING')
        self.assertEqual(mailbox.wait(2)[1][1], {'status': 'PASS', 'result': {'operation': 'seed', 'marker': 'fresh-source'}})
        self.assertEqual(factories, [first, second])
        self.assertEqual([row[0] for row in first.requests], ['run'])
        self.assertEqual([row[0] for row in second.requests], ['seed'])
        self.assertEqual(session._bytes, 0)

    def test_a_destroyed_receiver_does_not_hold_a_job_or_stop_later_delivery(self):
        mailbox = Mailbox()

        def receiver(identifier, raw):
            if identifier == 'destroyed':
                raise RuntimeError('Qt receiver destroyed')
            mailbox(identifier, raw)

        session, _, _ = self.session(callback=receiver)
        self.assertEqual(self.submit(session, 'destroyed')['status'], 'PENDING')
        self.assertEqual(self.submit(session, 'next')['status'], 'PENDING')
        self.assertEqual(mailbox.wait(1)[0][0], 'next')
        self.assertEqual(session._pending, {})
        self.assertEqual(session._bytes, 0)


class CloudCausalSurfaceLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Execute the actual small host slot, without initializing QObject, GUI,
        # sessions or any of ChatSurfaceHost's unrelated services.
        source = Path(__file__).resolve().parents[1] / 'backend/chat_surface_host.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        method = next(node for node in ast.walk(tree)
                      if isinstance(node, ast.FunctionDef) and node.name == 'gameEngineCloudCausal')
        method.decorator_list = []
        scope = {'json': json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), str(source), 'exec'), scope)
        cls.slot = staticmethod(scope['gameEngineCloudCausal'])

    def test_closed_pane_late_cancel_and_release_never_recreate_the_native_session(self):
        sessions = []
        signal = SimpleNamespace(emit=lambda *args: None)
        surface = SimpleNamespace(gameEngineCloudCausalFinished=signal)

        class FakeSession:
            parse_submission = host.CloudCausalSession.parse_submission

            def __init__(self, complete):
                self.complete, self.requests, self.closed = complete, [], 0
                sessions.append(self)

            def request(self, action, payload):
                self.requests.append((action, payload))
                return {'status': 'PENDING'}

            def close(self):
                self.closed += 1

        def call(action, payload=''):
            return json.loads(self.slot(surface, action, payload))

        def packet(operation='run'):
            return json.dumps({'id': 'owned', 'op': operation, 'data': {'lane': 'lane'}})

        with patch.object(host, 'CloudCausalSession', FakeSession):
            self.assertEqual(call('submit', packet())['status'], 'UNAVAILABLE')
            self.assertEqual(call('open'), {'status': 'PASS'})
            self.assertEqual(call('submit', packet()), {'status': 'PENDING'})
            self.assertEqual(len(sessions), 1)
            self.assertEqual(sessions[0].complete, signal.emit)
            self.assertEqual(call('close'), {'status': 'PASS'})
            self.assertEqual(sessions[0].closed, 1)
            self.assertIsNone(surface._game_cloud_causal)
            self.assertEqual(call('cancel', '{"lane":"lane"}'), {'status': 'PASS'})
            self.assertEqual(call('submit', packet('release'))['status'], 'UNAVAILABLE')
            self.assertEqual(len(sessions), 1, 'A late adapter release must not resurrect a hidden pane')
            self.assertEqual(call('open'), {'status': 'PASS'})
            self.assertEqual(call('submit', packet('release')), {'status': 'PASS', 'result': {'released': True}})
            self.assertEqual(len(sessions), 1, 'Releasing an absent source does not need a worker')
            self.assertEqual(call('submit', packet('seed')), {'status': 'PENDING'})
            self.assertEqual(len(sessions), 2)
            self.assertEqual(sessions[0].requests, [('submit', packet())])
            self.assertEqual(call('close'), {'status': 'PASS'})
            self.assertEqual(sessions[1].closed, 1)

    def test_active_surface_rejects_malformed_seed_and_release_before_factory_or_shutdown_effects(self):
        surface = SimpleNamespace(gameEngineCloudCausalFinished=SimpleNamespace(emit=lambda *args: None))
        with patch.object(host, 'CloudCausalSession', wraps=host.CloudCausalSession) as factory:
            factory.parse_submission = host.CloudCausalSession.parse_submission
            self.assertEqual(json.loads(self.slot(surface, 'open', '')), {'status': 'PASS'})
            for raw in ('{', '{}', '{"id":"a","op":"release","data":{"lane":"bad space"}}',
                        '{"id":"a","id":"b","op":"release","data":{"lane":"lane"}}',
                        '{"id":"a","op":"seed","data":{"lane":"lane","value":NaN}}'):
                self.assertEqual(json.loads(self.slot(surface, 'submit', raw)),
                                 {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_REQUEST_INVALID'})
            factory.assert_not_called()
            self.assertFalse(hasattr(surface, '_game_cloud_causal'))
            surface._shutdown_in_progress = True
            for action, payload in [('open', ''), ('close', ''), ('submit', '{}'), ('cancel', '{}')]:
                self.assertEqual(json.loads(self.slot(surface, action, payload)),
                                 {'status': 'ERROR', 'error': 'APPLICATION_CLOSING'})
            factory.assert_not_called()


class CloudCausalNativeCacheTests(unittest.TestCase):
    def cache(self):
        budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        budget.__enter__()
        self.addCleanup(budget.__exit__, None, None, None)
        source = budget.path / 'project/native/cloud-causal/causal.c'
        source.parent.mkdir(parents=True)
        source.write_bytes(b'/* owned current kernel */')
        cache = budget.path / 'cache'
        builds, abi = [], [b'127\n']

        def compiler(command, **kwargs):
            scratch = Path(kwargs['cwd'])
            self.assertTrue(scratch.is_relative_to(cache))
            self.assertEqual(kwargs['env']['TEMP'], str(scratch))
            self.assertEqual(kwargs['env']['TMP'], str(scratch))
            self.assertEqual((scratch / 'causal.c').read_bytes(), source.read_bytes())
            self.assertIn('/fp:strict', command)
            binary = Path(next(value[3:] for value in command if value.startswith('/Fe')))
            self.assertEqual(binary.parent, scratch)
            binary.write_bytes(b'OWNED-MOCK-NATIVE-' + str(len(builds)).encode())
            builds.append(scratch)
            return SimpleNamespace(returncode=0)

        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(host, 'PROJECT_ROOT', source.parents[2]))
        stack.enter_context(patch.object(host, 'os', SimpleNamespace(name='nt', replace=os.replace)))
        stack.enter_context(patch.object(host, 'find_executable', return_value='owned-node'))
        stack.enter_context(patch.object(host.subprocess, 'check_output', side_effect=lambda *a, **k: abi[0]))
        stack.enter_context(patch.object(host, 'build_environment', return_value={}))
        stack.enter_context(patch.object(host, 'build_tool', return_value='owned-cl'))
        run = stack.enter_context(patch.object(host.subprocess, 'run', side_effect=compiler))
        return budget, source, cache, builds, abi, run

    def test_cache_verifies_binary_manifest_source_and_abi_before_reuse(self):
        budget, source, cache, builds, abi, _ = self.cache()
        node, target = host.native_binary(cache_root=cache)
        self.assertEqual(node, 'owned-node')
        self.assertEqual(host.native_binary(cache_root=cache)[1], target)
        self.assertEqual(len(builds), 1, 'Verified current source/ABI/binary is reused')
        manifest = target.with_suffix('.json')
        corruptions = [lambda: target.write_bytes(b'CORRUPT'), lambda: manifest.write_text('{'),
                       lambda: manifest.write_text('[]'), lambda: manifest.write_text('x' * 1025),
                       lambda: manifest.unlink(),
                       lambda: manifest.write_text(json.dumps({'source': 'wrong', 'binary': 'wrong'}))]
        for count, corrupt in enumerate(corruptions, 2):
            corrupt()
            self.assertEqual(host.native_binary(cache_root=cache)[1], target)
            self.assertEqual(len(builds), count, 'Unverified cached output must be rebuilt')
            self.assertTrue(all(not path.exists() for path in builds), 'Compiler scratch must always retire')
        source.write_bytes(b'/* owned revised kernel */')
        changed = host.native_binary(cache_root=cache)[1]
        self.assertNotEqual(changed, target)
        abi[0] = b'128\n'
        self.assertNotEqual(host.native_binary(cache_root=cache)[1], changed)
        budget.check_budget()

    def test_failed_or_timed_out_build_publishes_no_binary_and_retires_owned_scratch(self):
        budget, _, cache, _, _, run = self.cache()
        for failure in (SimpleNamespace(returncode=1), subprocess.TimeoutExpired('owned-cl', 35)):
            run.side_effect = failure if isinstance(failure, BaseException) else None
            run.return_value = failure
            with self.assertRaises((RuntimeError, subprocess.TimeoutExpired)):
                host.native_binary(cache_root=cache)
            self.assertEqual(list(cache.rglob('causal.node')), [])
            self.assertEqual(list(cache.glob('build-*')), [])
        budget.check_budget()


if __name__ == '__main__':
    unittest.main()
