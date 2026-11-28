"""Real SQLite shared delegation budgets; no models or user-state changes."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from backend.flow_store import FlowStore
from backend.test_artifact_budget import ArtifactBudget


class FlowParentBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-flow-parent-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.store = FlowStore(self.budget.path / 'flow.sqlite')
        self.addCleanup(self.store.close)
        self.binding = dict(task_id='fixture-task', target_object_id='fixture-target',
                            target_source_revision='a' * 64, grant_sha256='b' * 64)
        self.receipt = dict(request_capture_sha256='c' * 64,
                            approval_scope_revision='d' * 64, goal='Synthetic task')

    @staticmethod
    def config(**changes):
        return dict(dict(max_calls=8, max_inflight=2, deadline_s=60,
                         timeout_s=10, retries=1), **changes)

    def register(self, parent_id='parent', expires=None, **changes):
        return self.store.register_parent(parent_id, self.binding, self.receipt,
            self.config(**changes), time.time() + 60 if expires is None else expires)

    def child(self, parent_id='parent', count=6, **changes):
        run = self.store.create_run('Synthetic child', self.config(**changes), {})
        self.store.add_jobs(run, [dict(key=str(i), prompt='return data') for i in range(count)])
        self.store.attach_parent(run, parent_id)
        self.store.control(run, 'resume')
        return run

    def finish(self, jobs):
        for job in jobs:
            self.assertTrue(self.store.complete(job['id'], job['lease'], {'ok': True, 'output': {}}))

    def test_sequential_children_share_total_spent_calls(self):
        self.register(max_calls=3)
        first = self.child(max_calls=3)
        second = self.child(max_calls=3)
        jobs = self.store.claim(first, 'fixture', 8)
        self.assertEqual(len(jobs), 2)
        self.finish(jobs)
        jobs = self.store.claim(second, 'fixture', 8)
        self.assertEqual(len(jobs), 1)
        self.finish(jobs)
        self.assertEqual(self.store.claim(second, 'fixture', 8), [])
        self.assertEqual(self.store.run(second)['reason'], 'PARENT_CALL_BUDGET')
        self.assertEqual(self.store.parent('parent')['calls'], 3)
        self.assertEqual(self.store.run(first)['calls'] + self.store.run(second)['calls'], 3)
        self.budget.check_budget()

    def test_independent_connections_reserve_one_global_inflight_limit(self):
        self.register(max_calls=5)
        first, second = self.child(max_calls=5), self.child(max_calls=5)
        other = FlowStore(self.store.path)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                a = executor.submit(self.store.claim, first, 'first', 5)
                b = executor.submit(other.claim, second, 'second', 5)
                claimed = a.result() + b.result()
            self.assertEqual(len(claimed), 2)
            self.assertEqual(self.store.parent('parent')['calls'], 2)
            self.assertEqual(other.claim(second, 'blocked', 5), [])
            self.finish(claimed)
            next_claim = other.claim(second, 'next', 5)
            self.assertEqual(len(next_claim), 2)
            self.assertEqual(self.store.parent('parent')['calls'], 4)
        finally:
            other.close()

    def test_registration_and_restart_do_not_reset_or_extend_approval(self):
        parent = self.register()
        run = self.child()
        self.store.claim(run, 'first', 1)
        again = self.store.register_parent('parent', self.binding, self.receipt,
            self.config(), parent['expires'] + 10000)
        self.assertEqual(again['expires'], parent['expires'])
        self.assertEqual(again['calls'], 1)
        with self.assertRaisesRegex(ValueError, 'IDENTITY_CONFLICT'):
            self.store.register_parent('parent', self.binding, self.receipt,
                self.config(max_calls=100), parent['expires'])
        with self.assertRaisesRegex(ValueError, 'IDENTITY_CONFLICT'):
            self.store.register_parent('parent', dict(self.binding, task_id='another'),
                self.receipt, self.config(), parent['expires'])
        other = FlowStore(self.store.path)
        try:
            self.assertEqual(other.parent('parent')['calls'], 1)
            self.assertEqual(other.run(run)['parent_id'], 'parent')
            self.assertEqual(other.parent('parent')['expires'], parent['expires'])
        finally:
            other.close()

    def test_deadline_is_shared_and_clamped(self):
        with patch('backend.flow_store.time.time', return_value=1000):
            self.register(expires=1001)
            run = self.child()
            self.assertEqual(self.store.run(run)['expires'], 1001)
        with patch('backend.flow_store.time.time', return_value=1002):
            self.assertEqual(self.store.claim(run, 'expired'), [])
        self.assertEqual(self.store.run(run)['reason'], 'PARENT_DEADLINE')
        self.assertEqual(self.store.parent('parent')['calls'], 0)

    def test_attachment_rejects_wider_child_and_retargeting(self):
        self.register()
        for key, value in [('max_calls', 9), ('max_inflight', 3), ('timeout_s', 11), ('retries', 2)]:
            with self.subTest(key=key):
                run = self.store.create_run('wide child', self.config(**{key: value}), {})
                with self.assertRaisesRegex(ValueError, 'BUDGET_EXCEEDED'):
                    self.store.attach_parent(run, 'parent')
                self.assertEqual(self.store.run(run)['parent_id'], '')
        self.register(parent_id='other-parent')
        run = self.store.create_run('unstarted', self.config(), {})
        self.store.attach_parent(run, 'parent')
        self.store.attach_parent(run, 'parent')
        with self.assertRaisesRegex(ValueError, 'ATTACH_INVALID'):
            self.store.attach_parent(run, 'other-parent')

    def test_no_child_rebudget_or_refund_after_failed_attempt(self):
        self.register(max_calls=2)
        run = self.child(max_calls=2)
        job = self.store.claim(run, 'failed', 1)[0]
        self.store.fail(job['id'], job['lease'], 'fixture', retryable=True)
        self.store.control(run, 'pause')
        with self.assertRaisesRegex(ValueError, 'PARENT_REBUDGET_REQUIRED'):
            self.store.rebudget(run, dict(max_calls=200))
        self.assertEqual(self.store.parent('parent')['calls'], 1)
        self.assertEqual(self.store.pending_cleanup(), [])
        self.store.control(run, 'resume')
        self.assertEqual(len(self.store.claim(run, 'retry', 3)), 1)
        self.assertEqual(self.store.parent('parent')['calls'], 2)

    def test_expired_sibling_leases_are_fenced_without_refunding_calls(self):
        self.register(max_calls=5)
        first, second = self.child(max_calls=5), self.child(max_calls=5)
        jobs = self.store.claim(first, 'lost-owner', 2, lease_s=.01)
        time.sleep(.025)
        next_jobs = self.store.claim(second, 'new-owner', 2)
        self.assertEqual(len(next_jobs), 2)
        self.assertEqual(self.store.parent('parent')['calls'], 4)
        self.assertEqual(self.store.snapshot(first)['counts']['running'], 0)
        for job in jobs:
            self.assertFalse(self.store.complete(job['id'], job['lease'], {'ok': True}))

    def test_budget_validation_is_finite_and_explicit(self):
        for values in ({}, self.config(max_calls=True), self.config(max_inflight=1.5),
                       self.config(deadline_s=float('nan')), self.config(timeout_s=float('inf')),
                       self.config(retries=-1)):
            with self.subTest(values=str(values)):
                with self.assertRaisesRegex(ValueError, 'BUDGET_INVALID'):
                    self.store.register_parent('bad', self.binding, self.receipt, values, time.time() + 60)
        self.assertIsNone(self.store.parent('bad'))

    def test_existing_queue_schema_migrates_and_preserves_legacy_run(self):
        path = self.budget.path / 'legacy.sqlite'
        db = sqlite3.connect(path)
        db.execute("""CREATE TABLE runs(id TEXT PRIMARY KEY,request TEXT NOT NULL,state TEXT NOT NULL,
            config TEXT NOT NULL,scope TEXT NOT NULL,created REAL NOT NULL,expires REAL NOT NULL,
            calls INTEGER NOT NULL DEFAULT 0,generation INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL DEFAULT '')""")
        db.execute('INSERT INTO runs(id,request,state,config,scope,created,expires) VALUES(?,?,?,?,?,?,?)',
                   ('legacy', 'saved task', 'READY', json.dumps(self.config()), '{}', time.time(), time.time()+60))
        db.commit()
        db.close()
        migrated = FlowStore(path)
        try:
            run = migrated.run('legacy')
            self.assertEqual(run['request'], 'saved task')
            self.assertEqual(run['parent_id'], '')
            self.assertEqual(run['calls'], 0)
            migrated.register_parent('parent', self.binding, self.receipt, self.config(), time.time()+60)
            migrated.attach_parent('legacy', 'parent')
            self.assertEqual(migrated.run('legacy')['parent_id'], 'parent')
        finally:
            migrated.close()

    def test_operator_reference_never_resolves_another_client(self):
        run = self.store.create_run('one client', self.config(),
                                    dict(operator_client='first', request_key='same'))
        self.store.create_run('other client', self.config(),
                              dict(operator_client='second', request_key='same'))
        self.assertEqual(self.store.find_operator_run('first', 'same')['id'], run)
        self.assertIsNone(self.store.find_operator_run('third', 'same'))


if __name__ == '__main__':
    unittest.main()
