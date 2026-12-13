"""Deterministic runtime tests. No live model, network or source execution."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.flow_runtime import FlowRuntime, MAX_CONTEXT_CHARS
from backend.flow_store import FlowStore
from backend.test_artifact_budget import ArtifactBudget


class TestProvider:
    __test__ = False

    def __init__(self, handler=None):
        self.handler = handler
        self.lock = threading.Lock()
        self.jobs = []
        self.active = self.peak = 0
        self.started = threading.Event()

    def execute(self, job, cancelled=None):
        with self.lock:
            self.jobs.append(dict(job))
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.started.set()
        try:
            if self.handler:
                return self.handler(job, cancelled)
            until = time.monotonic() + 0.04
            while time.monotonic() < until:
                if cancelled and cancelled():
                    return {"ok": False, "error": "CANCELLED", "retryable": True}
                time.sleep(0.002)
            return {"ok": True, "output": "result:" + job["key"], "usage": {"calls": 1}}
        finally:
            with self.lock:
                self.active -= 1


class FlowRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.store = FlowStore(self.budget.path / "flow.sqlite3")
        self.addCleanup(self.store.close)

    def runtime(self, provider, authorize=lambda run: True):
        # These motors allocate no Codex processes. Give their scheduler a
        # deterministic capacity; real pressure is exercised separately below.
        runtime = FlowRuntime(self.store, {"codex": provider}, authorize,
            capacity_probe=lambda path, active, configured: (configured, 'TEST_MOTOR_CAPACITY'))
        self.addCleanup(runtime.close)
        return runtime

    def run_jobs(self, count=20, **config):
        settings = dict(max_inflight=4, max_calls=count + 10, deadline_s=60,
                        timeout_s=2, retries=1)
        settings.update(config)
        run = self.store.create_run("Solve this approved test task", settings,
                                    {"task": "fixture", "target": "fixture-only"})
        for offset in range(0, count, 1000):
            self.store.add_jobs(run, [dict(key=f"work-{n}", role="worker", prompt="return data",
                                           provider="codex", model="fixture", depends_on=[])
                                      for n in range(offset, min(count, offset + 1000))])
        return run

    def wait_for(self, predicate, timeout=10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            result = predicate()
            if result:
                return result
            time.sleep(0.01)
        self.fail("runtime condition did not settle within bounded test deadline")

    def settled(self, runtime, run):
        self.wait_for(lambda: self.store.snapshot(run)["run"]["state"] in
                      {"COMPLETED", "FAILED", "CANCELLED"})
        self.wait_for(lambda: not runtime.status(run)["execution"]["running"])
        return runtime.status(run)

    def test_explicit_start_and_actual_bounded_parallel_workers(self):
        run = self.run_jobs(count=40, max_inflight=4)
        provider = TestProvider()
        runtime = self.runtime(provider)
        self.assertEqual(provider.jobs, [])
        self.assertEqual(runtime.status(run)["run"]["state"], "READY")
        runtime.start(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["run"]["state"], "COMPLETED")
        self.assertEqual(status["counts"]["completed"], 40)
        self.assertEqual(len({job["id"] for job in provider.jobs}), 40)
        self.assertGreater(provider.peak, 1)
        self.assertLessEqual(provider.peak, 4)
        self.assertLessEqual(status["execution"]["peak_inflight"], 4)
        self.budget.check_budget()

    def test_planner_workers_fresh_review_and_integrator(self):
        def handle(job, cancelled):
            if job["role"] == "planner":
                # A planner cannot change configured provider/model policy.
                return {"ok": True, "output": {"jobs": [
                    dict(key=f"part-{n}", prompt="return independent evidence",
                         provider="not-authorized", model="other-model") for n in range(12)]}}
            if job["role"] == "reviewer":
                context = json.loads(job["context"])
                self.assertLessEqual(context["dependency_total"], 6)
                self.assertEqual(len(context['dependency_results']), context['dependency_total'])
                self.assertTrue(all(row["role"] in ('worker', 'reviewer') for row in context["dependency_results"]))
                return {"ok": True, "output": {"verdict": "APPROVE", "summary": "verified fixture findings"}}
            if job["role"] == "integrator":
                self.assertIn("verified fixture findings", job["context"])
                return {"ok": True, "output": "one final report; no patch was applied"}
            return {"ok": True, "output": "bounded worker evidence"}

        run = self.store.create_run("Research one task", dict(max_inflight=4, max_calls=20,
                                   deadline_s=60, timeout_s=2, retries=0,
                                   roles={"worker": {"provider": "codex", "model": "configured"}}), {})
        self.store.add_jobs(run, [dict(key="__planner__", role="planner", prompt="make JSON plan",
                                       provider="codex", model="", depends_on=[])])
        provider = TestProvider(handle)
        runtime = self.runtime(provider)
        runtime.start(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["run"]["state"], "COMPLETED", status)
        self.assertEqual(status["counts"]["completed"], 17)
        self.assertEqual(status["result"]["output"], "one final report; no patch was applied")
        roles = [job["role"] for job in provider.jobs]
        self.assertEqual(roles[0], "planner")
        self.assertEqual(roles[-2:], ["reviewer", "integrator"])
        self.assertTrue(all(job["provider"] == "codex" and job["model"] == "configured"
                            for job in provider.jobs if job["role"] == "worker"))

    def test_continuation_exceeds_256_workers_with_fresh_complete_review_tree(self):
        pages, worker_ids, reviewed = [], set(), set()

        def handle(job, cancelled):
            if job['role'] == 'planner':
                page = len(pages)
                pages.append(job['id'])
                return dict(ok=True, output=dict(jobs=[dict(key=f'part-{i}', prompt='inspect')
                    for i in range(150)], continuation='page two' if page == 0 else '', summary='plan'))
            if job['role'] == 'worker':
                worker_ids.add(job['id'])
                return dict(ok=True, output={'summary': job['key']})
            if job['role'] == 'reviewer':
                deps = self.store.dependencies(job['id'])
                self.assertLessEqual(deps['total'], 6)
                for dep in deps['jobs']:
                    if dep['role'] == 'worker':
                        reviewed.add(dep['id'])
                return dict(ok=True, output=dict(verdict='APPROVE', summary='checked all supplied evidence'))
            return dict(ok=True, output=dict(summary='one final result'))

        run = self.store.create_run('Large approved task', dict(max_inflight=16,
            max_calls=500, deadline_s=60, timeout_s=2, retries=0), {})
        self.store.add_jobs(run, [dict(key='__planner__', role='planner', prompt='plan')])
        runtime = self.runtime(TestProvider(handle))
        runtime.start(run)
        status = self.settled(runtime, run)
        self.assertEqual(status['run']['state'], 'COMPLETED', status)
        self.assertEqual(len(pages), 2)
        self.assertEqual(len(worker_ids), 300)
        self.assertEqual(worker_ids, reviewed)
        self.assertEqual(status['result']['output']['summary'], 'one final result')

    def test_10001_jobs_through_real_runtime_with_test_motor(self):
        run = self.run_jobs(count=10001, max_inflight=32, max_calls=10001, deadline_s=180)
        provider = TestProvider(lambda job, cancelled: {'ok': True, 'output': {'summary': 'bounded result'}})
        runtime = self.runtime(provider)
        runtime.start(run)
        self.wait_for(lambda: self.store.run(run)['state'] in {'COMPLETED', 'FAILED'}, timeout=170)
        status = self.settled(runtime, run)
        self.assertEqual(status['run']['state'], 'COMPLETED', status)
        self.assertEqual(status['counts']['completed'], 10001)
        self.assertEqual(len({job['id'] for job in provider.jobs}), 10001)
        self.assertLessEqual(status['execution']['peak_inflight'], 32)
        self.assertLess(len(json.dumps(status)), 150000)
        self.budget.check_budget()

    def test_reviewer_rejection_prevents_integrator_call(self):
        provider = TestProvider(lambda job, cancel: {"ok": True, "output": {"verdict": "REJECT", "summary": "unsupported"}})
        run = self.store.create_run("review fixture", {"max_calls": 5}, {})
        ids = self.store.add_jobs(run, [
            dict(key="review", role="reviewer", prompt="review", depends_on=[]),
            dict(key="integrate", role="integrator", prompt="merge", depends_on=["review"])])
        runtime = self.runtime(provider)
        runtime.start(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["run"]["state"], "FAILED")
        self.assertEqual(self.store.job(ids[1])["state"], "BLOCKED")
        self.assertEqual(len(provider.jobs), 1)

    def test_resource_pressure_holds_admission_then_recovers(self):
        run = self.run_jobs(count=2)
        provider = TestProvider()
        capacity = threading.Event()
        runtime = FlowRuntime(self.store, {'codex': provider}, lambda run: True,
            capacity_probe=lambda path, active, maximum: (2, 'MEASURED_MEMORY_CAPACITY') if capacity.is_set() else (0, 'LOW_MEMORY'))
        self.addCleanup(runtime.close)
        runtime.start(run)
        self.wait_for(lambda: runtime.status(run)['execution']['capacity_reason'] == 'LOW_MEMORY')
        self.assertEqual(provider.jobs, [])
        capacity.set()
        status = self.settled(runtime, run)
        self.assertEqual(status['counts']['completed'], 2)
        self.assertLessEqual(status['execution']['peak_inflight'], 2)

    def test_external_cancel_and_expired_attempt_never_launch_provider(self):
        provider = TestProvider()
        runtime = self.runtime(provider)
        run = self.run_jobs(count=1)
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'other-controller')[0]
        captured = self.store.run(run)
        self.store.control(run, 'cancel')
        result = runtime._execute(job, captured)
        self.assertFalse(result['ok'])
        self.assertEqual(provider.jobs, [])

    def test_rate_limit_cooldown_retries_without_fallback(self):
        times = []

        def limited(job, cancel):
            times.append(time.monotonic())
            if len(times) == 1:
                return {"ok": False, "error": "RATE_LIMIT", "retryable": True, "retry_after_s": 0.12}
            return {"ok": True, "output": "recovered"}

        run = self.run_jobs(count=1, max_calls=2)
        provider = TestProvider(limited)
        runtime = self.runtime(provider)
        runtime.start(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["counts"]["completed"], 1)
        self.assertEqual(status["run"]["calls"], 2)
        self.assertGreaterEqual(times[1] - times[0], 0.12)
        self.assertEqual({job["provider"] for job in provider.jobs}, {"codex"})

    def test_missing_or_changed_authority_pauses_dispatch(self):
        allowed = threading.Event()
        run = self.run_jobs(count=4)
        provider = TestProvider()
        runtime = self.runtime(provider, lambda run: allowed.is_set())
        runtime.start(run)
        self.assertEqual(runtime.status(run)["run"]["state"], "PAUSED")
        self.assertEqual(provider.jobs, [])
        allowed.set()
        runtime.resume(run)
        self.assertTrue(provider.started.wait(2))
        allowed.clear()
        self.wait_for(lambda: not runtime.status(run)["execution"]["running"])
        self.assertEqual(self.store.snapshot(run)["run"]["state"], "PAUSED")
        self.assertEqual(len(provider.jobs), 1)
        allowed.set()
        runtime.resume(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["counts"]["completed"], 4)

    def test_pause_drains_current_work_then_explicit_resume(self):
        release = threading.Event()

        def blocked(job, cancel):
            self.assertTrue(release.wait(3))
            return {"ok": True, "output": "finished admitted work"}

        run = self.run_jobs(count=8)
        provider = TestProvider(blocked)
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertTrue(provider.started.wait(2))
        runtime.pause(run)
        release.set()
        self.wait_for(lambda: not runtime.status(run)["execution"]["running"])
        status = runtime.status(run)
        self.assertEqual(status["run"]["state"], "PAUSED")
        self.assertEqual(status["counts"]["completed"], 1)
        self.assertEqual(len(provider.jobs), 1)
        runtime.resume(run)
        self.assertEqual(self.settled(runtime, run)["counts"]["completed"], 8)

    def test_cancel_stops_owned_calls_and_rejects_late_result(self):
        def until_cancel(job, cancelled):
            deadline = time.monotonic() + 3
            while not cancelled() and time.monotonic() < deadline:
                time.sleep(0.003)
            return {"ok": True, "output": "late result must not commit"}

        run = self.run_jobs(count=20)
        provider = TestProvider(until_cancel)
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertTrue(provider.started.wait(2))
        runtime.cancel(run)
        status = self.settled(runtime, run)
        self.assertEqual(status["counts"]["cancelled"], 20)
        self.assertEqual(status["counts"]["completed"], 0)
        self.assertEqual(provider.active, 0)
        self.assertEqual(len(provider.jobs), 1)

    def test_external_cancel_also_stops_owned_provider(self):
        def wait_cancel(job, cancelled):
            until = time.monotonic() + 3
            while not cancelled() and time.monotonic() < until:
                time.sleep(0.003)
            return {"ok": False, "error": "CANCELLED"}

        run = self.run_jobs(count=4)
        provider = TestProvider(wait_cancel)
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertTrue(provider.started.wait(2))
        self.store.control(run, "cancel")
        self.assertEqual(self.settled(runtime, run)["run"]["state"], "CANCELLED")
        self.assertEqual(provider.active, 0)

    def test_task_deadline_cancels_inflight_and_pauses(self):
        def wait_cancel(job, cancelled):
            until = time.monotonic() + 3
            while not cancelled() and time.monotonic() < until:
                time.sleep(0.003)
            return {"ok": True, "output": "late completion"}

        run = self.run_jobs(count=2, deadline_s=1)
        provider = TestProvider(wait_cancel)
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertTrue(provider.started.wait(2))
        self.wait_for(lambda: not runtime.status(run)["execution"]["running"])
        self.assertEqual(runtime.status(run)["run"]["state"], "PAUSED")
        self.assertEqual(runtime.status(run)["counts"]["completed"], 0)
        self.assertEqual(len(provider.jobs), 1)
        self.assertEqual(provider.active, 0)

    def test_imported_integrator_cannot_bypass_review(self):
        run = self.store.create_run("manual plan", {"max_calls": 2}, {})
        self.store.add_jobs(run, [dict(key="merge", role="integrator", prompt="skip review")])
        provider = TestProvider()
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertEqual(self.settled(runtime, run)["run"]["state"], "FAILED")
        self.assertEqual(provider.jobs, [])

    def test_close_and_reopen_never_automatically_starts_work(self):
        run = self.run_jobs(count=6)
        provider = TestProvider()
        runtime = self.runtime(provider)
        runtime.start(run)
        self.assertTrue(provider.started.wait(2))
        runtime.close()
        count = len(provider.jobs)
        reopened = FlowRuntime(self.store, {"codex": provider}, lambda run: True,
            capacity_probe=lambda path,active,configured:(min(2,configured),'SYNTHETIC_MOTOR'))
        self.addCleanup(reopened.close)
        self.assertEqual(len(provider.jobs), count)
        self.assertFalse(reopened.status(run)["execution"]["running"])
        self.assertEqual(reopened.status(run)["run"]["state"], "PAUSED")
        reopened.start(run)
        self.assertEqual(self.settled(reopened, run)["counts"]["completed"], 6)

    def test_invalid_planner_and_oversized_result_fail_closed(self):
        for output in ({"jobs": [{"key": "a", "prompt": "x", "depends_on": ["missing"]}]},
                       '{"jobs":[],"jobs":[]}', "x" * 70_000):
            run = self.store.create_run("bad planner", {"max_calls": 2}, {})
            self.store.add_jobs(run, [dict(key="plan", role="planner", prompt="plan")])
            provider = TestProvider(lambda job, cancel, value=output: {"ok": True, "output": value})
            runtime = self.runtime(provider)
            runtime.start(run)
            self.assertEqual(self.settled(runtime, run)["run"]["state"], "FAILED")
            self.assertEqual(len(provider.jobs), 1)

    def test_dependency_context_is_valid_bounded_json_and_declares_coverage(self):
        run = self.store.create_run('"' * 16000, {"max_calls": 200}, {})
        specs = [dict(key=f"a-{n}", role="worker", prompt="data") for n in range(30)]
        specs.append(dict(key="review", role="reviewer", prompt="review",
                          depends_on=[item["key"] for item in specs]))
        ids = self.store.add_jobs(run, specs)
        self.store.control(run, "resume")
        # Resolve deterministic prerequisites without invoking providers.
        while True:
            jobs = self.store.claim(run, "fixture", 4, 60)
            for job in jobs:
                if job["role"] == "reviewer":
                    reviewer = job
                    break
                self.store.complete(job["id"], job["lease"], {"ok": True, "output": '\\"' * 2000})
            else:
                continue
            break
        runtime = self.runtime(TestProvider())
        context = runtime._context(reviewer, self.store.snapshot(run)["run"])
        self.assertLessEqual(len(context), MAX_CONTEXT_CHARS)
        decoded = json.loads(context)
        self.assertEqual(decoded["dependency_total"], 30)
        self.assertTrue(decoded["dependency_results_truncated"])
        self.assertLess(len(decoded["dependency_results"]), 30)
        self.assertIn("do not claim exhaustive review", decoded["coverage"])
        self.budget.check_budget()

    def test_missing_plan_prerequisite_survives_reopen_in_existing_job_detail(self):
        from backend.flow_tui import FlowService

        run = self.store.create_run('Owned plan source, no provider execution', {'max_calls': 10}, {})
        known_id, planner_id, follower_id = self.store.add_jobs(run, [
            dict(key='known', prompt='accepted evidence'),
            dict(key='plan', role='planner', prompt='materialize', depends_on=['known']),
            dict(key='follow-up', prompt='wait for accepted plan', depends_on=['plan'])])
        self.store.control(run, 'resume')
        known = self.store.claim(run, 'owned-source')[0]
        self.assertTrue(self.store.complete(known_id, known['lease'], {'ok': True, 'output': 'Retain'}))
        accepted = self.store.job(known_id)
        planner = self.store.claim(run, 'owned-source')[0]
        provider = TestProvider(lambda *_: self.fail('No provider may execute in this materialization test'))
        runtime = self.runtime(provider)
        runtime._settle(planner, self.store.run(run), {'ok': True, 'output': {'jobs': [
            {'key': 'join', 'prompt': 'PRIVATE RESULT MUST NOT APPEAR IN THE ERROR',
             'depends_on': ['missing-evidence']}]}})
        self.assertEqual(provider.jobs, [])
        self.assertEqual(self.store.snapshot(run)['run']['state'], 'FAILED')
        self.assertEqual(self.store.snapshot(run)['counts']['total'], 3)
        self.assertEqual(self.store.job(known_id), accepted)
        self.assertEqual(self.store.job(follower_id)['state'], 'BLOCKED')
        # The normal facade reopens the same durable queue with no provider
        # registry or execution start. Terminal and workspace use this detail.
        with_service = FlowService(self.store.path, providers={}, authorization=lambda _: None)
        try:
            detail = with_service.detail(planner_id)
            error = detail['error']
            self.assertTrue(error.startswith('PLAN_DEPENDENCY_MISSING: '))
            self.assertEqual(json.loads(error.split(': ', 1)[1]),
                dict(job='join', prerequisite='missing-evidence', prerequisite_truncated=False))
            self.assertNotIn('PRIVATE RESULT', error)
            self.assertEqual(detail['state'], 'FAILED')
            page = with_service.jobs(limit=50)
            self.assertEqual(next(job['error'] for job in page['jobs'] if job['id'] == planner_id), error)
            self.assertEqual(with_service.detail(follower_id)['error'], 'DEPENDENCY_FAILED')
            self.assertFalse(with_service.runtime.status(run)['execution']['running'])
            self.assertTrue({'lease', 'scope', 'spec', 'owner'}.isdisjoint(detail))
        finally:
            with_service.close()
        self.budget.check_budget()


if __name__ == "__main__":
    unittest.main(verbosity=2)
