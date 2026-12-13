"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
import difflib, hashlib, json, sys, tempfile, time, types, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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
SCRATCH=[]
FINAL_SCRATCH_BYTES=[]
BASELINE_DRAFT_SETTLE=False
from backend import flow_store as store_module,flow_runtime as runtime_module,flow_tui as service_module
FlowStore=store_module.FlowStore
FlowRuntime=runtime_module.FlowRuntime
FlowService=service_module.FlowService
class ForkTests(unittest.TestCase):

    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        SCRATCH.append(self.budget.path)

        def finish_budget():
            self.budget.__exit__(None, None, None)
            FINAL_SCRATCH_BYTES.append(self.budget.last_check['artifact_bytes'])
        self.addCleanup(finish_budget)
        self.path = self.budget.path / 'jobs.sqlite'
        self.store = FlowStore(self.path)
        self.addCleanup(self.store.close)
        self.config = dict(max_inflight=2, max_calls=31, deadline_s=600, timeout_s=30, retries=1, workspace=str(ROOT), roles={r: {'provider': 'codex', 'model': ''} for r in ('planner', 'worker', 'reviewer', 'integrator')})

    def source(self, finished=False):
        run = self.store.create_run('Owned saved task', dict(self.config, max_calls=9), {'note': 'saved data only'})
        ids = self.store.add_jobs(run, [dict(key='a', prompt='read saved source'), dict(key='b', prompt='analyze', depends_on=['a'])])
        self.store.control(run, 'resume')
        a = self.store.claim(run, 'owned-unit-case')[0]
        self.assertTrue(self.store.complete(a['id'], a['lease'], {'ok': True, 'output': {'evidence': 'source-data'}}))
        if finished:
            b = self.store.claim(run, 'owned-unit-case')[0]
            self.store.complete(b['id'], b['lease'], {'ok': True, 'output': {'evidence': 'analysis-data'}})
        else:
            self.store.control(run, 'pause')
        return (run, ids, a)

    def fork(self, run):
        return self.store.fork_run(run, self.store.fork_checkpoint(run)['checkpoint'], self.config)

    def test_new_unapproved_draft_retains_worker_data_only_and_never_copies_budget(self):
        source, ids, _ = self.source()
        target = self.fork(source)
        run = self.store.run(target)
        self.assertNotEqual(source, target)
        self.assertEqual((run['state'], run['reason'], run['calls'], run['parent_id']), ('READY', 'FORK_DRAFT', 0, ''))
        self.assertEqual(set(run['scope']), {'plan_digest', 'fork_checkpoint'})
        self.assertEqual(run['config']['max_calls'], 31)
        rows = self.store.snapshot(target)['jobs']
        self.assertEqual([r['attempts'] for r in rows], [0, 0])
        self.assertEqual([r['state'] for r in rows], ['COMPLETED', 'READY'])
        origin = self.store.result_origin(rows[0]['id'])
        self.assertEqual(origin['source_job'], ids[0])
        self.assertEqual(origin['evidence_attempt'], 1)
        self.assertEqual((origin['kind'], origin['cache_policy'], origin['input_versions'], origin['new_effect']), ('SOURCE_RETAINED', 'NONE', 'UNVERIFIED', False))
        self.assertEqual(self.store.claim(target, 'must-not-execute'), [])

    def test_fresh_review_and_integration_rebuilt_and_origin_reaches_real_context(self):
        source, ids, _ = self.source(finished=True)
        self.store.db.execute("UPDATE runs SET state='PAUSED' WHERE id=?", (source,))
        policy = dict(provider='codex', model='', prompt='fresh evidence review')
        old = self.store.build_review_tree(source, policy, dict(policy, prompt='old integration'))
        self.store.control(source, 'resume')
        for key in ('reviewer', 'integrator'):
            job = self.store.claim(source, 'old-unit-case')[0]
            self.store.complete(job['id'], job['lease'], {'ok': True, 'output': {'verdict': 'APPROVE', 'summary': 'old approval'}})
        target = self.fork(source)
        self.assertTrue(all((j['role'] == 'worker' for j in self.store.snapshot(target)['jobs'])))
        new = self.store.build_review_tree(target, policy, dict(policy, prompt='fresh integration'))
        reviewer = self.store.job(new['reviewer'])
        integrator = self.store.job(new['integrator'])
        self.assertEqual((reviewer['state'], reviewer['attempts'], reviewer['result']), ('READY', 0, {}))
        self.assertEqual((integrator['state'], integrator['attempts'], integrator['result']), ('WAITING', 0, {}))
        runtime = FlowRuntime(self.store, {}, lambda run: False)
        self.addCleanup(runtime.close)
        context = json.loads(runtime._context(reviewer, self.store.run(target)))
        self.assertEqual(context['fork']['source_run'], source)
        self.assertTrue(all((row['result_origin']['kind'] == 'SOURCE_RETAINED' for row in context['dependency_results'])))
        self.assertIn('not a new execution or a version-fresh cache', context['constraints'])
        self.assertEqual(self.store.snapshot(target)['result'], {})

    def test_service_fork_then_explicit_start_prepares_without_authority_or_provider(self):
        source, _, _ = self.source()
        checkpoint = self.store.fork_checkpoint(source)['checkpoint']
        service = FlowService(self.path, providers={})
        self.addCleanup(service.close)
        service.config = dict(self.config)
        service._selected = source
        result = service.fork_run(source, checkpoint)
        target = result['run']['id']
        self.assertTrue(result['draft'])
        self.assertFalse(result['execution']['running'])
        self.assertEqual(result['fork']['source_run'], source)
        with self.assertRaisesRegex(ValueError, 'FORK_PREPARE_REQUIRED'):
            service.approval_request(target)
        before = service._target_revision(service.store.run(target))
        started = service.start()
        self.assertTrue(started['approval_required'])
        self.assertFalse(started['execution']['running'])
        self.assertEqual(started['counts']['running'], 0)
        self.assertEqual(service.store.run(target)['calls'], 0)
        self.assertEqual(service.store.run(target)['scope']['fork_checkpoint'], checkpoint)
        self.assertNotEqual(before, service._target_revision(service.store.run(target)))
        self.assertEqual(service.approval_request(target)['context']['object_id'], 'flow.run.' + target)

    def test_reopen_provenance_and_second_fork_keep_actual_execution_origin(self):
        source, ids, _ = self.source()
        target = self.fork(source)
        reopened = FlowStore(self.path)
        self.addCleanup(reopened.close)
        again = reopened.fork_run(target, reopened.fork_checkpoint(target)['checkpoint'], self.config)
        copied = reopened.snapshot(again)['jobs'][0]
        origin = reopened.result_origin(copied['id'])
        self.assertEqual(origin['source_run'], target)
        self.assertEqual(origin['evidence_run'], source)
        self.assertEqual(origin['evidence_job'], ids[0])
        self.assertEqual(origin['evidence_attempt'], 1)

    def test_recover_all_retained_after_rejected_source_review_requires_fresh_review(self):
        source = self.store.create_run('Owned rejected source review checkpoint', self.config, {})
        self.store.add_jobs(source, [dict(key='a', prompt='collect'), dict(key='b', prompt='analyze', depends_on=['a'])])
        policy = dict(provider='codex', model='', prompt='independent source review')
        old = self.store.build_review_tree(source, policy, dict(policy, prompt='source integration'))
        self.store.control(source, 'resume')
        for _ in range(2):
            job = self.store.claim(source, 'owned-source-fixture')[0]
            self.store.complete(job['id'], job['lease'], dict(ok=True, output={'evidence': 'saved source data'}))
        reviewer = self.store.claim(source, 'owned-source-fixture')[0]
        self.assertEqual(reviewer['role'], 'reviewer')
        self.store.fail(reviewer['id'], reviewer['lease'], 'REVIEW_REJECTED')
        self.assertEqual((self.store.run(source)['state'], self.store.job(old['integrator'])['state']), ('FAILED', 'BLOCKED'))
        target = self.fork(source)
        self.assertEqual(self.store.snapshot(target)['counts']['completed'], 2)
        self.store.recover(target)
        self.assertEqual((self.store.run(target)['state'], self.store.run(target)['reason']), ('READY', 'FORK_DRAFT'))
        service = FlowService(self.path, providers={})
        self.addCleanup(service.close)
        service._selected = target
        service.config = dict(self.config)
        prepared = service.start()
        rows = self.store.snapshot(target)['jobs']
        self.assertTrue(prepared['approval_required'])
        self.assertFalse(prepared['execution']['running'])
        self.assertEqual(self.store.run(target)['calls'], 0)
        self.assertEqual([(j['role'], j['state'], j['attempts']) for j in rows if j['role'] != 'worker'], [('reviewer', 'READY', 0), ('integrator', 'WAITING', 0)])
        self.store.control(target, 'resume')
        for role in ('reviewer', 'integrator'):
            job = self.store.claim(target, 'owned-fresh-fixture')[0]
            self.assertEqual(job['role'], role)
            self.store.complete(job['id'], job['lease'], dict(ok=True, output={'verdict': 'APPROVE', 'summary': 'fresh data'}))
        self.assertEqual(self.store.run(target)['state'], 'COMPLETED')
        self.assertEqual(self.store.run(target)['calls'], 2)

    def test_origin_binding_survives_existing_scope_replacement_and_resume_identity_is_same(self):
        source, _, _ = self.source()
        target = self.fork(source)
        run = self.store.run(target)
        revision = FlowService._target_revision(run)
        origin = run['fork']
        self.store.bind_scope(target, {'plan_digest': run['scope']['plan_digest']})
        replaced = self.store.run(target)
        self.assertEqual(replaced['fork'], origin)
        self.assertEqual(FlowService._target_revision(replaced), revision)
        ordinary = dict(replaced, fork={})
        self.assertNotEqual(FlowService._target_revision(ordinary), revision)
        self.store.control(target, 'pause')
        self.store.control(target, 'resume')
        self.assertEqual(self.store.run(target)['id'], target)
        self.assertEqual(self.store.run(target)['fork'], origin)

    def test_saved_planner_is_provenance_and_unsupported_review_dependency_rolls_back(self):
        source = self.store.create_run('saved materialized plan', self.config, {})
        ids = self.store.add_jobs(source, [dict(key='plan', role='planner', prompt='plan'), dict(key='work', prompt='work', depends_on=['plan'])])
        self.store.control(source, 'resume')
        plan = self.store.claim(source, 'owned-plan')[0]
        self.store.complete(plan['id'], plan['lease'], {'ok': True, 'output': {'jobs': []}})
        self.store.control(source, 'pause')
        target = self.fork(source)
        jobs = self.store.snapshot(target)['jobs']
        self.assertEqual(len(jobs), 1)
        self.assertEqual((jobs[0]['role'], jobs[0]['remaining'], jobs[0]['state']), ('worker', 0, 'READY'))
        self.assertEqual(self.store.dependencies(jobs[0]['id'])['total'], 0)
        other = self.store.create_run('unsupported source edge', self.config, {})
        self.store.add_jobs(other, [dict(key='review', role='reviewer', prompt='review'), dict(key='work', prompt='work', depends_on=['review'])])
        checkpoint = self.store.fork_checkpoint(other)['checkpoint']
        before = self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0]
        with self.assertRaisesRegex(ValueError, 'UNSUPPORTED_DEPENDENCY'):
            self.store.fork_run(other, checkpoint, self.config)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0], before)

    def test_more_than_one_view_page_clones_without_total_job_cap_and_context_keeps_origins(self):
        source = self.store.create_run('wide saved plan', dict(self.config, max_calls=300, max_inflight=300), {})
        self.store.add_jobs(source, [dict(key=f'worker-{n}', prompt='source') for n in range(260)])
        self.store.control(source, 'resume')
        for _ in range(2):
            for job in self.store.claim(source, 'owned-wide-case', 300):
                self.store.complete(job['id'], job['lease'], {'ok': True, 'output': {'evidence': 'x' * 2000}})
        target = self.fork(source)
        self.assertEqual(self.store.snapshot(target)['counts']['completed'], 260)
        policy = dict(provider='codex', model='', prompt='fresh bounded review')
        tree = self.store.build_review_tree(target, policy, policy)
        first = self.store.db.execute("SELECT id FROM jobs WHERE run_id=? AND role='reviewer' ORDER BY seq LIMIT 1", (target,)).fetchone()[0]
        runtime = FlowRuntime(self.store, {}, lambda run: False)
        self.addCleanup(runtime.close)
        context = json.loads(runtime._context(self.store.job(first), self.store.run(target)))
        self.assertTrue(context['dependency_results'])
        self.assertTrue(all((row['result_origin']['kind'] == 'SOURCE_RETAINED' for row in context['dependency_results'])))
        self.assertTrue(all((row['output_truncated'] for row in context['dependency_results'])))
        self.assertLessEqual(len(json.dumps(context, ensure_ascii=False)), runtime_module.MAX_CONTEXT_CHARS)
        self.budget.check_budget()

    def test_busy_or_incomplete_planning_rejected_and_checkpoint_change_has_no_partial_fork(self):
        source, _, _ = self.source()
        checkpoint = self.store.fork_checkpoint(source)['checkpoint']
        before = len(self.store.runs())
        self.store.control(source, 'resume')
        with self.assertRaisesRegex(ValueError, 'SOURCE_BUSY'):
            self.store.fork_run(source, checkpoint, self.config)
        self.store.control(source, 'pause')
        self.store.db.execute("UPDATE jobs SET error='changed saved outcome' WHERE run_id=? AND key='b'", (source,))
        with self.assertRaisesRegex(ValueError, 'CHECKPOINT_CHANGED'):
            self.store.fork_run(source, checkpoint, self.config)
        self.assertEqual(len(self.store.runs()), before)
        pending = self.store.create_run('incomplete plan', self.config, {})
        self.store.add_jobs(pending, [dict(key='plan', role='planner', prompt='plan'), dict(key='work', prompt='work')])
        with self.assertRaisesRegex(ValueError, 'PLAN_INCOMPLETE'):
            self.store.fork_checkpoint(pending)

    def test_fault_rolls_back_every_fork_row_and_leaves_source_unchanged(self):
        source, _, _ = self.source()
        checkpoint = self.store.fork_checkpoint(source)['checkpoint']
        before = self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0]
        original = self.store.add_jobs
        calls = []

        def broken(run, jobs, **kw):
            result = original(run, jobs, **kw)
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError('OWNED_INJECTED_FAILURE')
            return result
        self.store.add_jobs = broken
        try:
            with self.assertRaisesRegex(RuntimeError, 'OWNED_INJECTED_FAILURE'):
                self.store.fork_run(source, checkpoint, self.config)
        finally:
            self.store.add_jobs = original
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0], before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_forks').fetchone()[0], 0)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_fork_jobs').fetchone()[0], 0)
        self.assertEqual(self.store.fork_checkpoint(source)['checkpoint'], checkpoint)

    def test_two_connections_fork_same_snapshot_without_shared_state_and_late_source_reply_fenced(self):
        source, _, accepted = self.source()
        checkpoint = self.store.fork_checkpoint(source)['checkpoint']

        def clone():
            connection = FlowStore(self.path)
            try:
                return connection.fork_run(source, checkpoint, self.config)
            finally:
                connection.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            targets = list(pool.map(lambda _: clone(), range(2)))
        self.assertEqual(len(set(targets)), 2)
        before = [self.store.snapshot(t) for t in targets]
        self.assertFalse(self.store.complete(accepted['id'], accepted['lease'], {'ok': True, 'output': 'late replacement'}))
        self.assertEqual([self.store.snapshot(t) for t in targets], before)
        self.budget.check_budget()
