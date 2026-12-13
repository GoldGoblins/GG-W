"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from backend.test_artifact_budget import ArtifactBudget
import os
import tempfile
from pathlib import Path
ROOT=Path(os.environ.get("GG_TEST_APP_ROOT",next(p for p in Path(__file__).resolve().parents if (p/"backend").is_dir())))
SOURCE=Path(os.environ.get("GG_TEST_SOURCE_ROOT",ROOT))
stage=SOURCE
FACTS={}
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
os.environ.setdefault("QT_QUICK_BACKEND","software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE","Basic")
os.environ["QML_DISABLE_DISK_CACHE"]="1"
from backend.test_artifact_budget import ArtifactBudget
from tests import test_flow_native_recovery as source
from backend import flow_store,flow_runtime,flow_tui
class CombinedNative(source.NativeRecoveryWiring):

    def test_running_historical_detail_uses_owner_value_without_runtime_actions(self):
        self.store.control(self.run, 'resume')
        job = self.store.claim(self.run, 'prior-native-instance', 1, lease_s=30)[0]

        class OwnerOnly:
            _owner = 'current-native-instance'

            def __getattr__(self, name):
                raise AssertionError('READ_CALLED_RUNTIME_OPERATION')
        self.service.runtime = OwnerOnly()
        self.native_turn()
        self.native_select()
        value = self.host._flow_operator_action('recover', {'run_id': self.run, 'view': 'detail', 'job_id': job['id']}, None)
        recovery = value['data']['recovery']
        self.assertTrue(recovery['waiting_on_previous_lease'])
        self.assertGreater(recovery['remaining_wait_s'], 0)
        self.assertIn('Väntar på tidigare försök', recovery['explanation'])
        text = json.dumps(value)
        self.assertFalse(job['lease'] in text, 'Private lease value leaked')
        self.assertFalse('prior-native-instance' in text, 'Private owner value leaked')
        self.assertEqual(self.store.job(job['id'])['state'], 'RUNNING')

    def test_recovered_event_export_preserves_owner_and_never_calls_execution(self):
        from backend import flow_operator as op
        from unittest.mock import patch
        self.store.add_jobs(self.run, [dict(key=f'export-span-{i}', prompt='owned immutable plan') for i in range(230)])
        self.native_turn()
        self.native_select()
        before = self.store.snapshot(self.run)
        target = self.budget.path / 'recovered-public-history.jsonl'

        def invoke():
            out = io.StringIO()
            with source.contextlib.redirect_stdout(out):
                code = op.main(['--timeout', '4', 'export-events', self.run, str(target), '--recovered'])
            return (code, json.loads(out.getvalue()))
        with patch.dict(os.environ, self.server.endpoint_environment()), patch.object(op, 'runtime_authorize_effect', side_effect=AssertionError('NO_EXECUTION_GRANT_FOR_READ')):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(invoke)
                deadline = time.monotonic() + 6
                while not future.done() and time.monotonic() < deadline:
                    self.server.drain(self.host._flow_operator_action)
                    self.app.processEvents()
                    time.sleep(0.005)
                code, result = future.result(timeout=1)
        self.assertEqual(code, 0, result)
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertFalse(result['execution_mutated'])
        rows = [json.loads(line) for line in target.read_text(encoding='utf-8').splitlines()]
        self.assertGreater(len(rows), 200)
        self.assertEqual(rows[-1]['record'], 'end')
        self.assertEqual(rows[-1]['through_cursor'], result['through_cursor'])
        self.assertEqual(self.store.snapshot(self.run), before)
        self.assertEqual(self.store.run(self.run)['scope']['operator_client'], 'previous-endpoint')

    def test_export_does_not_implicitly_adopt_or_fall_back_to_recovery(self):
        from backend import flow_operator as op
        from unittest.mock import patch
        self.native_turn()
        target = self.budget.path / 'not-selected.jsonl'

        def invoke(arguments):
            out = io.StringIO()
            with source.contextlib.redirect_stdout(out):
                code = op.main(arguments)
            return (code, json.loads(out.getvalue()))
        with patch.dict(os.environ, self.server.endpoint_environment()):
            for extra in ([], ['--recovered']):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(invoke, ['--timeout', '3', 'export-events', self.run, str(target), *extra])
                    deadline = time.monotonic() + 5
                    while not future.done() and time.monotonic() < deadline:
                        self.server.drain(self.host._flow_operator_action)
                        self.app.processEvents()
                        time.sleep(0.005)
                    code, result = future.result(timeout=1)
                self.assertEqual(code, 2, result)
                self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_READ_FAILED')
                self.assertFalse(target.exists())
        self.assertEqual(self.store.run(self.run)['scope']['operator_client'], 'previous-endpoint')
class CombinedStore(unittest.TestCase):

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        self.budget = ArtifactBudget(self._case_budget.path)
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.store = flow_store.FlowStore(self.budget.path / 'combined.sqlite')
        self.addCleanup(self.store.close)

    def source(self):
        run = self.store.create_run('Owned retained-data integration', {}, {})
        self.store.add_jobs(run, [dict(key='source-a', prompt='a'), dict(key='source-b', prompt='b')])
        self.store.control(run, 'resume')
        for row in self.store.claim(run, 'owned-test-data', 2):
            self.store.complete(row['id'], row['lease'], {'ok': True, 'output': {'evidence': row['key']}})
        return run

    def test_retained_data_has_own_history_kind_and_cannot_finish_unprepared_fork(self):
        original = self.source()
        checkpoint = self.store.fork_checkpoint(original)['checkpoint']
        fork = self.store.fork_run(original, checkpoint, {})
        self.store.recover(fork)
        self.assertEqual((self.store.run(fork)['state'], self.store.run(fork)['reason']), ('READY', 'FORK_DRAFT'))
        rows = self.store.events(fork, limit=200)['events']
        self.assertEqual(sum((r['kind'] == 'SOURCE_RETAINED' for r in rows)), 2)
        self.assertFalse([r for r in rows if r['kind'] in ('ATTEMPT_STARTED', 'RESULT_ACCEPTED')])
        self.assertEqual(self.store.run(fork)['calls'], 0)
        policy = dict(provider='fixture', model='local', prompt='fresh review')
        self.store.build_review_tree(fork, policy, dict(policy, prompt='fresh integration'))
        self.store.control(fork, 'resume')
        for role in ('reviewer', 'integrator'):
            job = self.store.claim(fork, 'owned-test-data')[0]
            self.assertEqual(job['role'], role)
            self.store.complete(job['id'], job['lease'], {'ok': True, 'output': {'verdict': 'APPROVE', 'summary': 'local fixture'}})
        self.assertEqual(self.store.run(fork)['state'], 'COMPLETED')
        self.assertEqual(self.store.run(fork)['calls'], 2)

    def test_fork_identity_matches_native_operation_revision_without_scope_authority(self):
        from backend.flow_read_recovery import ReadRecovery
        original = self.source()
        fork = self.store.fork_run(original, self.store.fork_checkpoint(original)['checkpoint'], {})
        service = object.__new__(flow_tui.FlowService)
        service.store = self.store
        service._selected = fork
        view = ReadRecovery(self.store, lambda: None)
        self.assertEqual(view._identity(fork)[1], service._target_revision(self.store.run(fork)))
        self.assertNotIn('operator_client', self.store.run(fork)['scope'])
        self.assertFalse(self.store.run(fork)['parent_id'])

    def rejected_review(self):
        run = self.store.create_run('Owned rejected review integration', {}, {})
        self.store.add_jobs(run, [dict(key='input', prompt='data')])
        policy = dict(provider='fixture', model='local', prompt='review')
        self.store.build_review_tree(run, policy, dict(policy, prompt='integrate'))
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'owned-test-data')[0]
        self.store.complete(job['id'], job['lease'], {'ok': True, 'output': 'accepted input'})
        review = self.store.claim(run, 'owned-test-data')[0]
        self.store.fail(review['id'], review['lease'], 'REVIEW_REJECTED', outcome={'verdict': 'REJECT', 'summary': '<b>Missing source revision</b>', 'findings': ['The declared revision is absent.']})
        return (run, review)

    def test_rejection_outcome_survives_strict_log_export_but_extra_authority_does_not(self):
        from backend.flow_history_export import export_history
        run, review = self.rejected_review()
        before = self.store.snapshot(run)
        target = self.budget.path / 'review-history.jsonl'

        def fetch(payload, left):
            return self.store.events(run, after=payload['after'], limit=2, through=payload.get('through'))
        result = export_history(run, target, fetch)
        self.assertEqual(result['status'], 'EXPORTED')
        records = [json.loads(line) for line in target.read_text(encoding='utf-8').splitlines()]
        outcomes = [r['attempt_outcome'] for r in records if 'attempt_outcome' in r]
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0]['summary'], '<b>Missing source revision</b>')
        self.assertEqual(outcomes[0]['action_authority'], 'NONE')
        target.unlink()

        def forged(payload, left):
            page = fetch(payload, left)
            for event in page['events']:
                if 'attempt_outcome' in event:
                    event['attempt_outcome']['grant'] = 'forbidden-owned-fixture'
            return page
        result = export_history(run, target, forged)
        self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_EVIDENCE_INVALID')
        self.assertFalse(target.exists())
        self.assertEqual(self.store.snapshot(run), before)

    def test_invalid_stored_outcome_type_is_a_typed_read_error_and_keeps_decision(self):
        run, review = self.rejected_review()
        before = self.store.snapshot(run)
        self.store.db.execute('UPDATE flow_attempt_outcomes SET body=? WHERE job_id=?', (b'owned invalid SQLite BLOB', review['id']))
        with self.assertRaisesRegex(ValueError, 'FLOW_OUTCOME_INVALID'):
            self.store.events(run, limit=200)
        self.assertEqual(self.store.snapshot(run), before)
def load_tests(loader, tests, pattern):
    suite=unittest.TestSuite(CombinedNative(name) for name in ['test_running_historical_detail_uses_owner_value_without_runtime_actions', 'test_recovered_event_export_preserves_owner_and_never_calls_execution', 'test_export_does_not_implicitly_adopt_or_fall_back_to_recovery'])
    suite.addTests(loader.loadTestsFromTestCase(CombinedStore))
    return suite
