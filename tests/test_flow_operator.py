"""Same-chat FLOW IPC with actual processes and owned files; no models."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from backend import flow_operator as op
from backend.platform_support import host_environment
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
EXPECTED = dict(task_id='fixture-task', target_object_id='fixture-target',
                target_source_revision='a' * 64, grant_sha256='b' * 64)


class FlowOperatorTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path
        self.server = op.FlowOperatorServer(self.root / 'endpoint')
        self.addCleanup(self.server.close)
        self.env = self.server.endpoint_environment()
        self.environment = patch.dict(os.environ, self.env)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.token = patch.object(op, 'runtime_authorize_effect', return_value=None)
        self.token.start()
        self.addCleanup(self.token.stop)

    def call(self, action, payload, *, handler=None, expected=EXPECTED, timeout=2):
        handled = []
        def handle(a, p, e):
            handled.append((a, p, e))
            return handler(a, p, e) if handler else dict(status='OK', run={'id': p.get('run_id', 'new-run'), 'state': 'RUNNING'})
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(op.command, action, payload, timeout, expected)
            end = time.monotonic() + timeout + 2
            while not result.done() and time.monotonic() < end:
                self.server.drain(handle)
                time.sleep(.005)
            self.assertTrue(result.done())
            return result.result(), handled

    def test_real_cross_process_cli_and_exact_run_page_result(self):
        env = host_environment(dict(os.environ))
        env.update(self.env)
        env['GG_DESKTOP_STATE_ROOT'] = str(self.root / 'empty-state')
        process = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', str(PROJECT / 'gg-flow'),
            '--timeout', '3', 'jobs', 'exact-run', '--after', '80', '--limit', '20'],
            cwd=PROJECT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(lambda: process.kill() if process.poll() is None else None)
        seen = []
        end = time.monotonic() + 5
        while process.poll() is None and time.monotonic() < end:
            self.server.drain(lambda action, payload, expected: seen.append((action, payload)) or
                dict(status='OK', jobs=[dict(id='job-81', run_id=payload['run_id'], seq=81)]))
            time.sleep(.01)
        out, err = process.communicate(timeout=2)
        self.assertEqual(process.returncode, 0, err.decode('utf-8', 'replace'))
        value = json.loads(out)
        self.assertEqual(value['jobs'][0]['run_id'], 'exact-run')
        self.assertEqual(seen, [('jobs', dict(run_id='exact-run', after=80, limit=20, state=''))])
        self.budget.check_budget()

    def test_old_runtime_approval_reply_requires_full_restart_without_replaying(self):
        reply = dict(status='APPROVAL_REQUIRED', approval_required=True,
            run=dict(id='fixture-run', state='PAUSED', calls=0))
        value, handled = self.call('status', {'run_id':'fixture-run'}, handler=lambda *_: reply)
        self.assertEqual(len(handled), 1)
        self.assertEqual(value['approval_route'], 'UNAVAILABLE')
        self.assertEqual(value['status'], 'APPROVAL_ROUTE_UNAVAILABLE')
        self.assertEqual(value['runtime_compatibility'], 'LEGACY_APPROVAL_ROUTE_UNVERIFIED')
        self.assertTrue(value['restart_required'])
        self.assertIn('QML', value['approval_notice'])
        self.assertEqual(value['notice'], value['approval_notice'])
        self.assertEqual(value['run']['calls'], 0)
        self.assertNotIn('approval_route', reply, 'diagnostics must not mutate the saved handler response')

    def test_new_runtime_capture_failure_is_preserved_on_exact_status(self):
        reply = dict(status='APPROVAL_ROUTE_CAPTURE_FAILED', approval_required=True,
            runtime_capabilities=dict(flow_chat_approval=1), approval_route='CAPTURE_FAILED',
            approval_notice='Chat capture failed safely', run=dict(id='fixture-run', state='PAUSED'))
        value, handled = self.call('status', {'run_id':'fixture-run'}, handler=lambda *_: reply)
        self.assertEqual(value, reply)
        self.assertEqual(len(handled), 1)

    def test_expected_binding_is_captured_and_none_never_rebound(self):
        value, handled = self.call('status', {'run_id': 'run-one'})
        self.assertEqual(value['status'], 'OK')
        self.assertEqual(handled[0][2], EXPECTED)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(op.command, 'status', {'run_id': 'run-two'}, 2)
            end = time.monotonic() + 1
            while not self.server._db.execute("SELECT 1 FROM commands WHERE state='PENDING'").fetchone() and time.monotonic() < end:
                time.sleep(.005)
            with patch.object(op, 'runtime_authorize_effect', return_value=EXPECTED):
                seen = []
                self.server.drain(lambda action, payload, expected: seen.append(expected) or {'status': 'OK'})
            self.assertEqual(future.result(timeout=2)['status'], 'OK')
            self.assertEqual(seen, [None])

    def test_replay_returns_receipt_and_conflicting_payload_is_rejected(self):
        payload = dict(request='same parent task', request_id='stable-request')
        value, handled = self.call('submit', payload)
        again = op.command('submit', payload, 1, EXPECTED)
        self.assertEqual(again, value)
        self.assertEqual(len(handled), 1)
        conflict = op.command('submit', dict(payload, request='changed'), 1, EXPECTED)
        self.assertEqual(conflict['reason'], 'FLOW_REQUEST_ID_CONFLICT')
        self.assertEqual(self.server.drain(lambda *args: self.fail('duplicate dispatch')), 0)

    def test_pending_timeout_prevents_late_execution(self):
        value = op.command('submit', {'request': 'must not start late'}, .08, EXPECTED)
        self.assertEqual(value['reason'], 'FLOW_TRANSPORT_TIMEOUT')
        self.assertFalse(value['completion_uncertain'])
        self.assertEqual(self.server.drain(lambda *args: self.fail('late dispatch')), 0)

    def test_claimed_timeout_preserves_eventual_receipt_without_replay(self):
        payload = {'request': 'prepare one task', 'request_id': 'claimed-receipt'}
        calls = []
        def slow_handler(action, data, expected):
            calls.append(action)
            time.sleep(.22)
            return {'status':'OK', 'run':{'id':'prepared-run'}}
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(op.command, 'submit', payload, .12, EXPECTED)
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                if self.server.drain(slow_handler):
                    break
                time.sleep(.005)
            first = future.result(timeout=1)
        self.assertEqual(first['reason'], 'FLOW_TRANSPORT_TIMEOUT')
        self.assertTrue(first['completion_uncertain'])
        recovered, _ = self.call('submit', payload, handler=lambda *args: self.fail('effect replay'))
        self.assertEqual(recovered['run']['id'], 'prepared-run')
        self.assertEqual(calls, ['submit'])
        self.assertEqual(self.server.drain(lambda *args: self.fail('late dispatch')), 0)

    def test_close_replies_to_pending_and_restart_rejects_stale_client(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(op.command, 'status', {'run_id': 'run'}, 2, EXPECTED)
            end = time.monotonic() + 1
            while not self.server._db.execute("SELECT 1 FROM commands WHERE state='PENDING'").fetchone() and time.monotonic() < end:
                time.sleep(.005)
            self.server.close()
            self.assertEqual(future.result(timeout=2)['reason'], 'FLOW_ENDPOINT_CLOSED')
        other = op.FlowOperatorServer(self.root / 'endpoint')
        try:
            self.assertEqual(op.command('status', {'run_id': 'run'}, 1, EXPECTED)['reason'], 'FLOW_CLIENT_MISMATCH')
            self.assertNotEqual(other.client_id, self.env['GG_FLOW_CLIENT'])
            self.assertEqual(other.drain(lambda *args: self.fail('old command replay')), 0)
        finally:
            other.close()

    def test_single_endpoint_leader_and_independent_instances(self):
        with self.assertRaisesRegex(op.FlowOperatorError, 'ALREADY_OWNED'):
            op.FlowOperatorServer(self.root / 'endpoint')
        other = op.FlowOperatorServer(self.root / 'other-endpoint')
        try:
            self.assertNotEqual(other.client_id, self.server.client_id)
            self.assertEqual(other.drain(lambda *args: self.fail('wrong endpoint')), 0)
        finally:
            other.close()

    def test_private_authority_material_is_not_returned(self):
        def handler(action, payload, expected):
            return dict(status='OK', scope=EXPECTED, task_id=EXPECTED['task_id'],
                run={'id': 'public-run', 'lease': 'private-lease'},
                text='private ' + self.server.client_id + ' ' + EXPECTED['grant_sha256'])
        value, _ = self.call('status', {'run_id': 'public-run'}, handler=handler)
        encoded = json.dumps(value)
        self.assertEqual(value['run'], {'id': 'public-run'})
        self.assertNotIn('scope', value)
        self.assertNotIn('task_id', value)
        self.assertNotIn(self.server.client_id, encoded)
        self.assertNotIn(EXPECTED['grant_sha256'], encoded)

    def test_unknown_fields_limits_and_unavailable_endpoint(self):
        for action, payload, reason in [
            ('start', {'run_id': 'r'}, 'FLOW_COMMAND_INVALID'),
            ('status', {}, 'FLOW_EXACT_RUN_REQUIRED'),
            ('status', {'run_id': 'r', 'approval': True}, 'FLOW_COMMAND_FIELD_INVALID'),
            ('jobs', {'run_id': 'r', 'limit': 201}, 'FLOW_PAGE_INVALID'),
            ('submit', {'request': 'x' * 64001}, 'FLOW_REQUEST_INVALID'),
            ('submit', {'request': 'x', 'context': 'x' * (op.MAX_REQUEST_BYTES+1)}, 'FLOW_REQUEST_TOO_LARGE')]:
            self.assertEqual(op.command(action, payload, 1, EXPECTED)['reason'], reason)
        with patch.dict(os.environ, {'GG_FLOW_ENDPOINT': '', 'GG_FLOW_CLIENT': ''}):
            self.assertEqual(op.command('status', {'run_id': 'run'}, 1, EXPECTED)['reason'], 'FLOW_ENDPOINT_UNAVAILABLE')
        self.assertEqual(op.command('status', {'run_id': 'run'}, 61, EXPECTED)['reason'], 'FLOW_TIMEOUT_INVALID')

    def test_handler_errors_are_sanitized_and_wake_is_published(self):
        def fail(*args):
            raise RuntimeError('private diagnostic ' + self.server.client_id)
        value, _ = self.call('status', {'run_id': 'r'}, handler=fail)
        self.assertEqual(value, dict(status='ERROR', reason='FLOW_OPERATION_FAILED'))
        self.assertTrue((self.server.root / 'wake.json').is_file())

    def test_failed_wake_never_leaves_a_new_pending_effect(self):
        with patch.object(op, '_atomic', side_effect=OSError('private fixture')):
            value = op.command('submit', {'request': 'must not dispatch'}, 1, EXPECTED)
        self.assertEqual(value['reason'], 'FLOW_TRANSPORT_FAILED')
        self.assertEqual(self.server.drain(lambda *args: self.fail('failed request dispatched')), 0)

    def test_failed_close_still_releases_the_leader_and_database(self):
        with patch.object(op, '_atomic', side_effect=OSError('fixture')):
            with self.assertRaises(OSError):
                self.server.close()
        replacement = op.FlowOperatorServer(self.root / 'endpoint')
        replacement.close()

    def test_descriptor_hardlink_and_endpoint_junction_are_rejected(self):
        alias = self.root / 'descriptor-alias'
        os.link(self.server.root / 'endpoint.json', alias)
        try:
            self.assertEqual(op.command('status', {'run_id': 'r'}, 1, EXPECTED)['reason'], 'FLOW_ENDPOINT_FILE_INVALID')
        finally:
            alias.unlink()
        link = self.root / 'linked-endpoint'
        if os.name == 'nt':
            created = subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(link), str(self.server.root)], capture_output=True)
            if created.returncode:
                self.skipTest('junction creation unavailable')
        else:
            link.symlink_to(self.server.root, target_is_directory=True)
        try:
            with patch.dict(os.environ, {'GG_FLOW_ENDPOINT': str(link)}):
                self.assertEqual(op.command('status', {'run_id': 'r'}, 1, EXPECTED)['reason'], 'FLOW_ENDPOINT_LINK_FORBIDDEN')
        finally:
            if os.name == 'nt':
                link.rmdir()
            else:
                link.unlink()
        self.budget.check_budget()

    def test_wait_is_bounded_observation_without_background_runner(self):
        calls = []
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(op.wait, 'specific-run', .3, EXPECTED)
            end = time.monotonic() + 2
            while not future.done() and time.monotonic() < end:
                self.server.drain(lambda action, payload, expected: calls.append((action, payload['run_id'])) or
                    {'run': {'id': payload['run_id'], 'state': 'RUNNING'}})
                time.sleep(.005)
            value = future.result(timeout=1)
        self.assertEqual(value['status'], 'WAIT_TIMEOUT')
        self.assertTrue(calls)
        self.assertEqual(set(calls), {('status', 'specific-run')})
        self.assertEqual(self.server.drain(lambda *args: self.fail('hidden waiter')), 0)


if __name__ == '__main__':
    unittest.main()
