"""Exercise the real SQLite queue, including more than ten thousand jobs."""
import concurrent.futures
import sqlite3
import threading
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from backend.flow_store import FlowStore
from backend.test_artifact_budget import ArtifactBudget


class FlowStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-flow-store-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.store = FlowStore(self.budget.path / 'flow.sqlite')
        self.addCleanup(self.store.close)

    def run_id(self, **config):
        return self.store.create_run('Same approved task', config, {'task_id': 'test'})

    def test_10001_jobs_multiple_claimers_complete_without_total_cap(self):
        count = 10001
        run = self.run_id(max_inflight=8, max_calls=count, deadline_s=180)
        for start in range(0, count, 500):
            self.store.add_jobs(run, [dict(key=str(i), prompt='bounded work')
                                     for i in range(start, min(start + 500, count))])
        self.budget.check_budget()
        self.store.control(run, 'resume')
        completed = []
        def consume(owner):
            local = []
            while True:
                claimed = self.store.claim(run, str(owner), 1)
                if not claimed:
                    break
                job = claimed[0]
                self.assertTrue(self.store.complete(job['id'], job['lease'], {'ok': True, 'output': {'summary': 'done'}}))
                local.append(job['id'])
            return local
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for result in pool.map(consume, range(8)):
                completed.extend(result)
        snap = self.store.snapshot(run)
        self.assertEqual(len(set(completed)), count)
        self.assertEqual(snap['counts']['completed'], count)
        self.assertEqual(snap['run']['calls'], count)
        self.assertEqual(snap['run']['state'], 'COMPLETED')
        self.assertEqual(len(snap['jobs']), 50)
        self.assertIsNotNone(snap['next_cursor'])
        self.assertLess(len(str(snap)), 100000)
        self.budget.check_budget()

    def test_cross_connection_admission_budget_and_lease_fencing(self):
        run = self.run_id(max_inflight=2, max_calls=3, retries=1)
        self.store.add_jobs(run, [dict(key=str(i), prompt='work') for i in range(6)])
        self.store.control(run, 'resume')
        other = FlowStore(self.store.path)
        try:
            first = self.store.claim(run, 'a', 5, .02)
            self.assertEqual(len(first), 2)
            self.assertEqual(other.claim(run, 'b', 5), [])
            time.sleep(.04)
            self.assertFalse(other.complete(first[0]['id'], first[0]['lease'], {}))
            self.assertEqual(other.recover(run), 2)
            fresh = other.claim(run, 'b', 5)
            self.assertEqual(len(fresh), 1)
            self.assertNotEqual(fresh[0]['lease'], first[0]['lease'])
            self.assertFalse(self.store.complete(first[0]['id'], first[0]['lease'], {}))
            other.complete(fresh[0]['id'], fresh[0]['lease'], {})
            self.assertEqual(other.claim(run, 'b', 5), [])
            self.assertEqual(other.snapshot(run)['run']['reason'], 'CALL_BUDGET')
        finally:
            other.close()

    def test_dependency_cycle_missing_cross_task_and_idempotency(self):
        run = self.run_id()
        with self.assertRaisesRegex(ValueError, 'CYCLE'):
            self.store.add_jobs(run, [dict(key='a', prompt='a', depends_on=['b']), dict(key='b', prompt='b', depends_on=['a'])])
        self.assertEqual(self.store.snapshot(run)['counts']['total'], 0)
        one = dict(key='a', prompt='a')
        ids = self.store.add_jobs(run, [one])
        self.assertEqual(self.store.add_jobs(run, [one]), ids)
        with self.assertRaisesRegex(ValueError, 'CONFLICT'):
            self.store.add_jobs(run, [dict(key='a', prompt='changed')])
        other = self.run_id()
        with self.assertRaisesRegex(ValueError, 'MISSING'):
            self.store.add_jobs(other, [dict(key='b', prompt='b', depends_on=['a'])])

    def test_failure_blocks_long_chain_and_cancel_fences_reply(self):
        run = self.run_id()
        # Batch boundaries and old 4096-node graph limit do not constrain this DAG.
        for start in range(0, 4200, 500):
            self.store.add_jobs(run, [dict(key=str(i), prompt='work', depends_on=[str(i-1)] if i else [])
                                     for i in range(start, min(start+500, 4200))])
        self.store.control(run, 'resume')
        first = self.store.claim(run, 'x')[0]
        self.store.fail(first['id'], first['lease'], 'failure')
        snap = self.store.snapshot(run)
        self.assertEqual(snap['counts']['blocked'], 4199)
        self.assertEqual(snap['run']['state'], 'FAILED')
        second = self.run_id()
        self.store.add_jobs(second, [dict(key='x', prompt='x')])
        self.store.control(second, 'resume')
        job = self.store.claim(second, 'x')[0]
        self.store.control(second, 'cancel')
        self.assertFalse(self.store.complete(job['id'], job['lease'], {}))
        self.assertEqual(self.store.claim(second, 'x'), [])

    def test_pause_drains_and_restart_does_not_execute(self):
        run = self.run_id()
        self.store.add_jobs(run, [dict(key='a', prompt='a'), dict(key='b', prompt='b', depends_on=['a'])])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'x')[0]
        self.store.control(run, 'pause')
        self.assertTrue(self.store.complete(job['id'], job['lease'], {'ok': True, 'output': 'Accepted paused result'}))
        self.assertEqual(self.store.claim(run, 'x'), [])
        other = FlowStore(self.store.path)
        try:
            self.assertEqual(other.snapshot(run)['run']['state'], 'PAUSED')
            self.assertEqual(other.claim(run, 'x'), [])
            other.control(run, 'resume')
            self.assertEqual(len(other.claim(run, 'x')), 1)
        finally:
            other.close()

    def test_wide_failed_dependency_propagates_without_python_frontier(self):
        run = self.run_id(max_calls=3000)
        root = self.store.add_jobs(run, [dict(key='root', prompt='root')])[0]
        count = 2200
        for start in range(0, count, 500):
            self.store.add_jobs(run, [dict(key=f'child-{i}', prompt='work', depends_on=['root'])
                                     for i in range(start, min(count, start+500))])
        self.store.add_jobs(run, [dict(key='join', prompt='integrate',
                                      depends_on=[f'child-{i}' for i in range(count)])])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'fixture')[0]
        self.assertEqual(job['id'], root)
        self.store.fail(job['id'], job['lease'], 'DEPENDENCY_FIXTURE')
        snap = self.store.snapshot(run)
        self.assertEqual(snap['counts']['blocked'], count + 1)
        self.assertEqual(snap['run']['state'], 'FAILED')
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_block_queue').fetchone()[0], 0)
        self.budget.check_budget()

    def test_actual_concurrent_connections_share_capacity(self):
        count = 80
        run = self.run_id(max_inflight=4, max_calls=count)
        self.store.add_jobs(run, [dict(key=str(i), prompt='work') for i in range(count)])
        self.store.control(run, 'resume')
        lock, barrier = threading.Lock(), threading.Barrier(4)
        seen, active, peak = set(), [0], [0]

        def consume(owner):
            connection = FlowStore(self.store.path)
            try:
                barrier.wait(timeout=5)
                until = time.monotonic() + 15
                while time.monotonic() < until:
                    jobs = connection.claim(run, owner, 1)
                    if not jobs:
                        if connection.snapshot(run)['run']['state'] != 'RUNNING':
                            return
                        time.sleep(.002)
                        continue
                    job = jobs[0]
                    with lock:
                        self.assertNotIn(job['id'], seen)
                        seen.add(job['id'])
                        active[0] += 1
                        peak[0] = max(peak[0], active[0])
                    self.assertLessEqual(connection.snapshot(run)['counts']['running'], 4)
                    time.sleep(.004)
                    with lock:
                        active[0] -= 1
                    self.assertTrue(connection.complete(job['id'], job['lease'], {'ok': True}))
                self.fail('cross-connection fixture exceeded bounded deadline')
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(consume, [str(n) for n in range(4)]))
        self.assertEqual(len(seen), count)
        self.assertGreater(peak[0], 1)
        self.assertLessEqual(peak[0], 4)
        self.assertEqual(self.store.snapshot(run)['run']['state'], 'COMPLETED')

    def test_recovery_pages_and_claim_transport_bound_are_not_total_job_caps(self):
        count = 600
        run = self.run_id(max_inflight=count, max_calls=count * 2, retries=1)
        self.store.add_jobs(run, [dict(key=str(i), prompt='work') for i in range(count)])
        self.store.control(run, 'resume')
        claims = []
        for _ in range(3):
            batch = self.store.claim(run, 'fixture', count)
            self.assertLessEqual(len(batch), 256)
            claims.extend(batch)
        self.assertEqual(len(claims), count)
        # Controlled crash fixture: expire every owned claim without sleeping.
        self.store.db.execute('UPDATE jobs SET lease_until=0 WHERE run_id=?', (run,))
        self.assertEqual(self.store.recover(run), count)
        self.assertEqual(self.store.snapshot(run)['counts']['ready'], count)
        self.assertFalse(self.store.complete(claims[0]['id'], claims[0]['lease'], {}))
        self.budget.check_budget()

    def test_nonfinite_admission_and_retry_inputs_do_not_mutate_queue(self):
        run = self.run_id()
        self.store.add_jobs(run, [dict(key='work', prompt='work')])
        self.store.control(run, 'resume')
        for limit, lease in ((True, 1), (-1, 1), (1, float('nan')), (1, float('inf')), (1, 0)):
            with self.assertRaisesRegex(ValueError, 'CLAIM_LIMIT'):
                self.store.claim(run, 'fixture', limit, lease)
        self.assertEqual(self.store.snapshot(run)['run']['calls'], 0)
        job = self.store.claim(run, 'fixture')[0]
        with self.assertRaisesRegex(ValueError, 'RETRY_DELAY'):
            self.store.fail(job['id'], job['lease'], 'temporary', True, float('nan'))
        self.assertEqual(self.store.job(job['id'])['state'], 'RUNNING')
        with self.assertRaises(ValueError):
            self.store.complete(job['id'], job['lease'], {'output': float('nan')})
        self.assertTrue(self.store.complete(job['id'], job['lease'], {'ok': True}))

    def test_review_tree_covers_every_worker_with_bounded_prerequisites(self):
        run = self.run_id(max_calls=200)
        workers = self.store.add_jobs(run, [dict(key=f'worker-{n}', prompt='find evidence')
                                           for n in range(70)])
        policy = dict(provider='codex', model='fixture')
        tree = self.store.build_review_tree(run, policy, policy)
        self.assertEqual(tree['workers'], 70)
        self.assertEqual(tree['levels'], 3)
        self.assertEqual(tree['reviewers'], 15)
        count = self.store.snapshot(run)['counts']['total']
        self.assertEqual(self.store.build_review_tree(run, policy, policy), tree)
        self.assertEqual(self.store.snapshot(run)['counts']['total'], count)
        maximum = self.store.db.execute('''SELECT MAX(n) FROM (
            SELECT COUNT(*) n FROM dependencies d JOIN jobs j ON j.id=d.job_id
            WHERE j.run_id=? AND j.role='reviewer' GROUP BY d.job_id)''', (run,)).fetchone()[0]
        self.assertLessEqual(maximum, 6)
        covered = {row[0] for row in self.store.db.execute('''WITH RECURSIVE included(id) AS (
            SELECT dependency_id FROM dependencies WHERE job_id=?
            UNION SELECT d.dependency_id FROM dependencies d JOIN included i ON d.job_id=i.id)
            SELECT j.id FROM included i JOIN jobs j ON i.id=j.id WHERE j.role='worker' ''', (tree['integrator'],))}
        self.assertEqual(covered, set(workers))
        self.store.control(run, 'resume')
        failed = self.store.claim(run, 'fixture')[0]
        self.store.fail(failed['id'], failed['lease'], 'unsupported')
        self.assertEqual(self.store.job(tree['reviewer'])['state'], 'BLOCKED')
        self.assertEqual(self.store.job(tree['integrator'])['state'], 'BLOCKED')
        self.budget.check_budget()

    def test_prepare_only_append_invalidates_scope_atomically_and_rejects_started_run(self):
        run = self.run_id()
        self.store.bind_scope(run, {'binding': {'task': 'approved'}})
        self.store.add_jobs(run, [dict(key='one', prompt='work')], prepare_only=True)
        self.assertEqual(self.store.run(run)['scope'], {})
        self.store.bind_scope(run, {'binding': {'task': 'approved-again'}})
        self.store.control(run, 'resume')
        with self.assertRaisesRegex(ValueError, 'ALREADY_STARTED'):
            self.store.add_jobs(run, [dict(key='two', prompt='work')], prepare_only=True)
        self.assertEqual(self.store.run(run)['scope'], {'binding': {'task': 'approved-again'}})
        self.assertEqual(self.store.snapshot(run)['counts']['total'], 1)
        claimed = self.store.claim(run, 'fixture')[0]
        self.store.control(run, 'pause')
        with self.assertRaisesRegex(ValueError, 'ALREADY_STARTED'):
            self.store.add_jobs(run, [dict(key='two', prompt='work')], prepare_only=True)
        self.assertEqual(self.store.job(claimed['id'])['state'], 'RUNNING')

    def test_commit_plan_is_atomic_idempotent_and_lease_fenced(self):
        run = self.run_id(max_calls=50)
        planner_id = self.store.add_jobs(run, [dict(key='plan', role='planner', prompt='plan')])[0]
        self.store.control(run, 'resume')
        planner = self.store.claim(run, 'fixture')[0]
        proposals = [dict(key=f'part-{n}', prompt='data', depends_on=['plan']) for n in range(8)]
        policy = dict(provider='codex', model='fixture')
        self.assertTrue(self.store.commit_plan(planner_id, planner['lease'],
                          {'ok': True, 'output': {'summary': 'page'}}, proposals, policy, policy))
        self.assertEqual(self.store.job(planner_id)['state'], 'COMPLETED')
        total = self.store.snapshot(run)['counts']['total']
        self.assertFalse(self.store.commit_plan(planner_id, planner['lease'],
                           {'ok': True}, [dict(key='unexpected', prompt='extra')], policy, policy))
        self.assertEqual(self.store.snapshot(run)['counts']['total'], total)
        self.assertEqual(self.store.snapshot(run)['run']['state'], 'RUNNING')
        self.assertEqual(self.store.snapshot(run)['counts']['ready'], 8)

    def test_commit_plan_rolls_back_all_materialization_on_late_expiry_or_error(self):
        for expired in (False, True):
            run = self.run_id()
            planner_id = self.store.add_jobs(run, [dict(key='plan', role='planner', prompt='plan')])[0]
            self.store.control(run, 'resume')
            planner = self.store.claim(run, 'fixture')[0]
            original = self.store.build_review_tree

            def interrupt(*args, **kwargs):
                original(*args, **kwargs)
                if expired:
                    self.store.db.execute('UPDATE jobs SET lease_until=0 WHERE id=?', (planner_id,))
                else:
                    raise ValueError('controlled mid-transaction fault')

            with patch.object(self.store, 'build_review_tree', side_effect=interrupt):
                if expired:
                    self.assertFalse(self.store.commit_plan(planner_id, planner['lease'], {},
                        [dict(key='one', prompt='one')], {}, {}))
                else:
                    with self.assertRaisesRegex(ValueError, 'controlled'):
                        self.store.commit_plan(planner_id, planner['lease'], {},
                            [dict(key='one', prompt='one')], {}, {})
            self.assertEqual(self.store.snapshot(run)['counts']['total'], 1)
            self.assertEqual(self.store.job(planner_id)['state'], 'RUNNING')
            self.assertTrue(self.store.commit_plan(planner_id, planner['lease'], {},
                [dict(key='different-after-restart', prompt='new provider proposal')], {}, {}))

    def test_concurrent_same_plan_preserves_known_jobs_results_and_scope(self):
        run = self.run_id(max_calls=50)
        known = dict(key='known', prompt='already accepted evidence')
        known_id, planner_id = self.store.add_jobs(run, [known,
            dict(key='plan', role='planner', prompt='plan', depends_on=['known'])])
        self.store.control(run, 'resume')
        accepted = self.store.claim(run, 'owned-source')[0]
        self.assertEqual(accepted['id'], known_id)
        self.assertTrue(self.store.complete(known_id, accepted['lease'],
            {'ok': True, 'output': {'summary': 'Keep this accepted result'}}))
        before_known = self.store.job(known_id)
        before_scope = self.store.run(run)['scope']
        planner = self.store.claim(run, 'owned-source')[0]
        self.assertEqual(planner['id'], planner_id)
        proposals = [known, *[dict(key=f'part-{n}', prompt='bounded work',
                                  depends_on=['plan']) for n in range(8)]]
        result = {'ok': True, 'output': {'summary': 'One accepted plan'}}
        policy = dict(provider='codex', model='fixture')
        barrier = threading.Barrier(4)

        def materialize(_):
            connection = FlowStore(self.store.path)
            try:
                barrier.wait(timeout=5)
                return connection.commit_plan(planner_id, planner['lease'], result,
                                              proposals, policy, policy)
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(materialize, range(4)))
        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(outcomes.count(False), 3)
        self.assertEqual(self.store.job(known_id), before_known)
        self.assertEqual(self.store.run(run)['scope'], before_scope)
        self.assertEqual(self.store.job(planner_id)['result'], result)
        jobs = self.store.snapshot(run, limit=200)['jobs']
        self.assertEqual(len(jobs), len({job['key'] for job in jobs}))
        self.assertEqual(sum(job['role'] == 'worker' for job in jobs), 9)
        self.assertEqual(sum(job['role'] == 'integrator' for job in jobs), 1)
        self.assertEqual(self.store.snapshot(run)['run']['calls'], 2)
        self.assertEqual(self.store.db.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.budget.check_budget()

    def test_sqlite_insert_failure_rolls_back_partial_plan_and_preserves_known_jobs(self):
        run = self.run_id(max_calls=20)
        known_id, planner_id = self.store.add_jobs(run, [
            dict(key='known', prompt='accepted source'),
            dict(key='plan', role='planner', prompt='plan', depends_on=['known'])])
        self.store.control(run, 'resume')
        accepted = self.store.claim(run, 'owned-source')[0]
        self.assertTrue(self.store.complete(known_id, accepted['lease'], {'ok': True, 'output': 'Keep'}))
        planner = self.store.claim(run, 'owned-source')[0]
        before = self.store.snapshot(run)
        proposals = [dict(key='first', prompt='new', depends_on=['plan']),
                     dict(key='second', prompt='new', depends_on=['first'])]
        self.store.db.execute("""CREATE TRIGGER owned_materialization_fault BEFORE INSERT ON jobs
            WHEN NEW.key='second' BEGIN SELECT RAISE(ABORT,'owned insertion fault'); END""")
        try:
            with self.assertRaisesRegex(sqlite3.IntegrityError, 'owned insertion fault'):
                self.store.commit_plan(planner_id, planner['lease'], {'ok': True, 'output': {'jobs': proposals}}, proposals, {}, {})
        finally:
            self.store.db.execute('DROP TRIGGER owned_materialization_fault')
        self.assertEqual(self.store.snapshot(run), before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM dependencies').fetchone()[0], 1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_review_frontier').fetchone()[0], 0)
        self.assertEqual(self.store.db.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.assertTrue(self.store.commit_plan(planner_id, planner['lease'], {'ok': True, 'output': {'jobs': proposals}}, proposals, {}, {}))
        self.assertEqual(self.store.snapshot(run)['counts']['ready'], 1)
        self.budget.check_budget()


if __name__ == '__main__':
    unittest.main()
