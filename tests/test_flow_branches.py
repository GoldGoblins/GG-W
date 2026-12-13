"""Actual FLOW scheduling contracts with local fixtures, never a model/provider process.

Regression tests use the actual coordinator and store with deterministic local data.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

PROJECT = next(path for path in Path(__file__).resolve().parents
               if (path / "backend/flow_runtime.py").is_file())
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.flow_runtime import FlowRuntime
from backend.flow_store import FlowStore
from backend.test_artifact_budget import ArtifactBudget

MEASUREMENTS = []
STORAGE = []
CONFIG = dict(max_inflight=2, max_calls=7, deadline_s=30, timeout_s=4, retries=0)
WORKERS = ("warmup", "source", "branch-a", "branch-b", "join")
DURATIONS = dict(warmup=.01, source=.30, **{"branch-a": .05, "branch-b": .05},
                 join=.01, review=.005, final=.005)


class ObservedStore(FlowStore):
    """Observe successful durable acknowledgements without replacing admission."""

    def __init__(self, path):
        super().__init__(path)
        self.accepted_at = {}

    def complete(self, job_id, lease, result):
        accepted = super().complete(job_id, lease, result)
        if accepted:
            self.accepted_at[job_id] = time.monotonic()
        return accepted


class FixtureProvider:
    def __init__(self, *, hold_source=False, missing=None):
        self.release = threading.Event()
        self.hold_source, self.missing = hold_source, missing
        self.lock = threading.Lock()
        self.started, self.ended, self.contexts = {}, {}, {}
        self.active = self.peak = 0

    def execute(self, job, cancelled=None):
        key = job["key"]
        with self.lock:
            self.started[key] = time.monotonic()
            self.contexts[key] = json.loads(job["context"])
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            until = time.monotonic() + DURATIONS[key]
            held_until = time.monotonic() + 4
            while (time.monotonic() < until or
                   (key == "source" and self.hold_source and not self.release.is_set())):
                if cancelled and cancelled():
                    return dict(ok=False, error="FIXTURE_CANCELLED", retryable=False)
                if time.monotonic() > held_until:
                    return dict(ok=False, error="FIXTURE_HOLD_TIMEOUT", retryable=False)
                time.sleep(.002)
            if key == "source" and self.missing == "absent":
                return dict(ok=True, usage=dict(calls=1))
            if key == "source" and self.missing == "null":
                return dict(ok=True, output=None, usage=dict(calls=1))
            if job["role"] == "reviewer":
                output = dict(verdict="APPROVE", summary="Deterministic fixture review")
            elif job["role"] == "integrator":
                output = dict(summary="Final fixture report", accepted_workers=list(WORKERS))
            else:
                output = dict(evidence=key)
            return dict(ok=True, output=output, usage=dict(calls=1))
        finally:
            with self.lock:
                self.ended[key] = time.monotonic()
                self.active -= 1


class FlowBranchContracts(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.store = None
        self.runtimes, self.providers = [], []
        self.addCleanup(self.cleanup_fixture)
        self.store = ObservedStore(self.budget.path / "flow.sqlite3")

    def cleanup_fixture(self):
        owned = self.budget.path
        try:
            for provider in self.providers:
                provider.release.set()
            for runtime in self.runtimes:
                runtime.close()
        finally:
            try:
                if self.store is not None:
                    self.store.close()
            finally:
                self.budget.__exit__(None, None, None)
                STORAGE.append(dict(scratch_removed=not owned.exists(),
                                    final_checkpoint=self.budget.last_check))

    def wait_for(self, predicate, timeout=8):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            value = predicate()
            if value:
                return value
            time.sleep(.005)
        self.fail("Bounded FLOW fixture did not reach its expected state")

    def start_case(self, shape, *, hold_source=False, missing=None):
        edges = {"warmup": [], "source": ["warmup"], "branch-a": ["warmup"],
                 "branch-b": ["warmup"], "join": ["source"],
                 "review": list(WORKERS), "final": ["review"]}
        if shape == "chain":
            edges.update({"branch-a": ["source"], "branch-b": ["branch-a"],
                          "join": ["branch-b"]})
        scope = dict(fixture="flow-branches015", shape=shape)
        run = self.store.create_run("One owned branch comparison fixture", CONFIG, scope)
        specs = [dict(key=key, role=("reviewer" if key == "review" else
                                    "integrator" if key == "final" else "worker"),
                      prompt="Return deterministic local fixture evidence", provider="fixture",
                      model="local-only", depends_on=deps) for key, deps in edges.items()]
        ids = dict(zip(edges, self.store.add_jobs(run, specs)))
        provider = FixtureProvider(hold_source=hold_source, missing=missing)
        self.providers.append(provider)
        # This predicate matches only this owned synthetic run and scope. It is
        # a test callback, never a task-scoped action grant or live facade.
        runtime = FlowRuntime(self.store, {"fixture": provider},
            lambda current: current["id"] == run and current["scope"] == scope,
            capacity_probe=lambda path, active, maximum: (maximum, "LOCAL_FIXTURE_CAPACITY"))
        self.runtimes.append(runtime)
        started = time.monotonic()
        runtime.start(run)
        return dict(shape=shape, edges=edges, ids=ids, provider=provider,
                    runtime=runtime, run=run, started=started, missing=missing)

    def settled(self, case):
        runtime, run = case["runtime"], case["run"]
        self.wait_for(lambda: self.store.run(run)["state"] in ("COMPLETED", "FAILED"))
        self.wait_for(lambda: not runtime.status(run)["execution"]["running"])
        self.budget.check_budget()
        return runtime.status(run)

    def measurement(self, case, status):
        provider, ids, edges = case["provider"], case["ids"], case["edges"]
        rows = []
        for key, identifier in ids.items():
            start = provider.started.get(key)
            ready = max([case["started"], *[self.store.accepted_at.get(ids[dep], case["started"])
                                         for dep in edges[key]]])
            rows.append(dict(key=key, state=self.store.job(identifier)["state"],
                start_ms=round((start-case["started"]) * 1000, 3) if start else None,
                dependency_wait_ms=round((ready-case["started"]) * 1000, 3),
                ready_queue_ms=round((start-ready) * 1000, 3) if start else None,
                execution_ms=round((provider.ended[key]-start) * 1000, 3) if start else None,
                accepted=identifier in self.store.accepted_at))
        value = dict(shape=case["shape"], config=CONFIG, state=status["run"]["state"],
            source_result=case["missing"] or "present",
            calls=status["run"]["calls"], counts=status["counts"],
            provider_peak=provider.peak, runtime_peak=status["execution"]["peak_inflight"],
            wall_ms=round((time.monotonic()-case["started"]) * 1000, 3), jobs=rows)
        MEASUREMENTS.append(value)
        return value

    def assert_success(self, case, status):
        self.assertEqual(status["run"]["state"], "COMPLETED")
        self.assertEqual(status["run"]["calls"], 7)
        self.assertEqual(status["counts"]["completed"], 7)
        self.assertLessEqual(case["provider"].peak, CONFIG["max_inflight"])
        self.assertLessEqual(status["execution"]["peak_inflight"], CONFIG["max_inflight"])
        for key in WORKERS:
            row = self.store.job(case["ids"][key])
            self.assertEqual(row["result"]["output"], dict(evidence=key))
        self.assertEqual(set(case["provider"].started), set(case["ids"]))
        context = case["provider"].contexts["review"]
        self.assertEqual(context["dependency_total"], len(WORKERS))
        self.assertFalse(context["dependency_results_truncated"])
        self.assertEqual({json.loads(row["output"])["evidence"]
                          for row in context["dependency_results"]}, set(WORKERS))
        self.assertEqual(status["result"]["output"]["accepted_workers"], list(WORKERS))

    def test_chain_and_branches_same_admission_budget_and_accepted_work(self):
        for shape in ("chain", "branches"):
            with self.subTest(shape=shape):
                case = self.start_case(shape)
                status = self.settled(case)
                self.measurement(case, status)
                self.assert_success(case, status)
                # Readiness always follows actual accepted dependencies; no
                # test asserts a machine-dependent performance ratio.
                for key, deps in case["edges"].items():
                    for dep in deps:
                        self.assertGreaterEqual(case["provider"].started[key],
                                                self.store.accepted_at[case["ids"][dep]])

    def test_independent_steps_finish_while_true_prerequisite_holds_join(self):
        case = self.start_case("branches", hold_source=True)
        try:
            self.wait_for(lambda: all(self.store.job(case["ids"][key])["state"] == "COMPLETED"
                                     for key in ("branch-a", "branch-b")))
            self.assertEqual(self.store.job(case["ids"]["source"])["state"], "RUNNING")
            for key in ("join", "review", "final"):
                self.assertEqual(self.store.job(case["ids"][key])["state"], "WAITING")
                self.assertNotIn(key, case["provider"].started)
            self.assertEqual(self.store.run(case["run"])["state"], "RUNNING")
        finally:
            case["provider"].release.set()
        self.assert_success(case, self.settled(case))

    def test_missing_required_provider_result_blocks_join_and_final(self):
        for missing in ("absent", "null"):
            with self.subTest(missing=missing):
                case = self.start_case("branches", missing=missing)
                status = self.settled(case)
                self.measurement(case, status)
                self.assertEqual(status["run"]["state"], "FAILED")
                source = self.store.job(case["ids"]["source"])
                self.assertEqual(source["state"], "FAILED")
                self.assertEqual(source["error"], "PROVIDER_RESULT_MISSING_OUTPUT")
                for key in ("join", "review", "final"):
                    self.assertEqual(self.store.job(case["ids"][key])["state"], "BLOCKED")
                    self.assertNotIn(key, case["provider"].started)
                for key in ("warmup", "branch-a", "branch-b"):
                    row = self.store.job(case["ids"][key])
                    self.assertEqual(row["state"], "COMPLETED")
                    self.assertEqual(row["result"]["output"], dict(evidence=key))
                self.assertEqual(status["run"]["calls"], 4)
                self.assertFalse(status.get("result"))

    def test_present_falsey_outputs_remain_accepted(self):
        outputs = [False, 0, "", [], {}]
        scope = dict(fixture="flow-branches015", case="present-falsey-output")
        run = self.store.create_run("Owned output compatibility fixture", CONFIG, scope)
        ids = self.store.add_jobs(run, [dict(key=str(i), prompt="Return fixture data",
            provider="fixture", model="local-only") for i in range(len(outputs))])

        class Provider:
            def execute(self, job, cancelled=None):
                return dict(ok=True, output=outputs[int(job["key"])])

        runtime = FlowRuntime(self.store, {"fixture": Provider()},
            lambda current: current["id"] == run and current["scope"] == scope,
            capacity_probe=lambda path, active, maximum: (maximum, "LOCAL_FIXTURE_CAPACITY"))
        self.runtimes.append(runtime)
        runtime.start(run)
        status = self.settled(dict(runtime=runtime, run=run))
        self.assertEqual(status["run"]["state"], "COMPLETED")
        self.assertEqual(status["run"]["calls"], len(outputs))
        self.assertEqual([self.store.job(identifier)["result"]["output"] for identifier in ids], outputs)



if __name__ == "__main__":
    unittest.main()
