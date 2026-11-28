"""Explicitly started, bounded execution of persistent FLOW jobs.

The store owns durable state and admission limits. This module owns only the
currently running provider calls. Model output is data: no command, source
write, patch application or authorization is executed here.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
import json
import shutil
import threading
import time
import uuid
from typing import Any, Callable


MAX_RESULT_BYTES = 64 * 1024
MAX_CONTEXT_CHARS = 24_000
MAX_PLAN_BATCH = 256
TERMINAL = frozenset({"COMPLETED", "FAILED", "CANCELLED"})


def resource_capacity(path, active, configured):
    """Conservative admission estimate, not an aggregate OS memory quota."""
    if shutil.disk_usage(path).free < 10 * 1024 ** 3:
        return 0, 'LOW_DISK_SPACE'
    try:
        import psutil
        available = psutil.virtual_memory().available
        # Leave 2 GiB for the desktop and reserve 1 GiB for each new process.
        # Existing workers already reduce measured available memory.
        extra = max(0, (available - 2 * 1024 ** 3) // (1024 ** 3))
        capacity = min(configured, active + int(extra))
        cpu = psutil.cpu_percent(interval=None)
        if cpu >= 95:
            capacity = min(capacity, max(1, active // 2))
            return capacity, 'CPU_PRESSURE'
        return capacity, 'MEASURED_MEMORY_CAPACITY' if capacity else 'LOW_MEMORY'
    except (ImportError, OSError, ValueError):
        return min(configured, 1), 'RESOURCE_MEASUREMENT_UNAVAILABLE'


def _object(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_RESULT_BYTES:
        raise ValueError("STRUCTURED_OUTPUT_REQUIRED")
    text = value.strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    elif text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()

    def unique(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("DUPLICATE_RESULT_KEY")
            result[key] = item
        return result

    parsed = json.loads(text, object_pairs_hook=unique)
    if not isinstance(parsed, dict):
        raise ValueError("STRUCTURED_OUTPUT_REQUIRED")
    return parsed


def _role_config(config: dict, role: str) -> dict:
    roles = config.get("roles") or {}
    value = roles.get(role, {}) if isinstance(roles, dict) else {}
    if not isinstance(value, dict):
        value = {}
    return {"provider": str(value.get("provider") or config.get(role + "_provider") or "codex"),
            "model": str(value.get("model") or config.get(role + "_model") or "")}


class FlowRuntime:
    """One explicit active run per runtime, with bounded provider workers.

    ``authorize(run)`` must compare the run's immutable task/scope against the
    CURRENT approved task, rather than merely test that some approval exists.
    Reopening a store or constructing this class never starts any work.
    Providers are a registry exposing ``execute(job, cancelled=...)`` or a
    mapping of provider names to objects with that same method.
    """

    def __init__(self, store, providers, authorize: Callable[[dict], bool],
                 on_change: Callable[[], None] | None = None, capacity_probe=None):
        self.store, self.providers, self.authorize = store, providers, authorize
        self.on_change = on_change
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._run_id: str | None = None
        self._closed = False
        self._exiting = False
        self._target = 1
        self._active = 0
        self._peak = 0
        self._successes = 0
        self._cooldown_until = 0.0
        self._reason = "EXPLICIT_START_REQUIRED"
        self._error = ""
        self._owner = "flow-" + uuid.uuid4().hex
        self.capacity_probe = capacity_probe or resource_capacity
        self._resource_capacity, self._resource_reason = 1, 'NOT_SAMPLED'
        self._resource_sample_at = 0.0

    def _notify(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                # A UI observer cannot take down the executor or change jobs.
                pass

    def _allowed(self, run: dict) -> bool:
        try:
            return self.authorize(run) is True
        except Exception:
            return False

    def status(self, run_id: str | None = None) -> dict:
        with self._lock:
            current = run_id or self._run_id
            execution = dict(desired_inflight=self._target, actual_inflight=self._active,
                             peak_inflight=self._peak, capacity_reason=self._reason,
                             cooldown_s=max(0.0, self._cooldown_until - time.monotonic()),
                             running=bool(self._thread and self._thread.is_alive()),
                             capacity=self._resource_capacity, resource_reason=self._resource_reason,
                             error=self._error)
        snapshot = self.store.snapshot(current) if current else {"run": {}, "counts": {}, "jobs": []}
        durable_reason = snapshot.get('run', {}).get('reason')
        if snapshot.get('run', {}).get('state') == 'PAUSED' and durable_reason in ('CALL_BUDGET', 'DEADLINE', 'PARENT_CALL_BUDGET', 'PARENT_DEADLINE'):
            execution['capacity_reason'] = durable_reason
        snapshot["execution"] = execution
        return snapshot

    def start(self, run_id: str) -> dict:
        with self._lock:
            draining = self._thread if self._exiting else None
        if draining and draining is not threading.current_thread():
            draining.join(timeout=10)
            if draining.is_alive():
                raise RuntimeError("FLOW_WORKERS_NOT_STOPPED")
        with self._lock:
            if self._closed:
                raise RuntimeError("FLOW_RUNTIME_CLOSED")
            if self._thread and self._thread.is_alive():
                if self._run_id != run_id:
                    raise RuntimeError("FLOW_OTHER_RUN_ACTIVE")
                return self.status(run_id)
            snapshot = self.store.snapshot(run_id)
            run = snapshot["run"]
            self._run_id = run_id
            if run["state"] in TERMINAL:
                return self.status(run_id)
            if not self._allowed(run):
                self.store.control(run_id, "pause")
                self._reason = "AUTHORIZATION_REQUIRED"
                return self.status(run_id)
            self.store.control(run_id, "resume")
            self._stop.clear()
            self._exiting = False
            self._target, self._active, self._peak, self._successes = 1, 0, 0, 0
            self._cooldown_until = 0.0
            self._reason, self._error = "ADAPTIVE_START", ""
            self._thread = threading.Thread(target=self._run, args=(run_id,),
                                            name="gg-flow-coordinator", daemon=True)
            self._thread.start()
        self._notify()
        return self.status(run_id)

    def resume(self, run_id: str | None = None) -> dict:
        current = run_id or self._run_id
        if not current:
            raise ValueError("FLOW_RUN_REQUIRED")
        with self._lock:
            alive = bool(self._thread and self._thread.is_alive() and not self._exiting)
            if alive and self._run_id != current:
                raise RuntimeError('FLOW_OTHER_RUN_ACTIVE')
            if alive:
                run = self.store.snapshot(current)["run"]
                if self._allowed(run):
                    self.store.control(current, "resume")
                    self._reason = "RESUMED"
                else:
                    self._reason = "AUTHORIZATION_REQUIRED"
        if alive:
            self._notify()
            return self.status(current)
        return self.start(current)

    def pause(self, run_id: str | None = None) -> dict:
        current = run_id or self._run_id
        if not current:
            raise ValueError("FLOW_RUN_REQUIRED")
        self.store.control(current, "pause")
        self._reason = "PAUSED_DRAINING"
        self._notify()
        return self.status(current)

    def cancel(self, run_id: str | None = None) -> dict:
        current = run_id or self._run_id
        if not current:
            raise ValueError("FLOW_RUN_REQUIRED")
        self.store.control(current, "cancel")
        if current == self._run_id:
            self._stop.set()
        self._reason = "CANCELLED"
        self._notify()
        return self.status(current)

    def close(self):
        """Stop owned work before the caller closes SQLite. Never auto-resume."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._stop.set()
            thread, current = self._thread, self._run_id
        if current:
            run = self.store.snapshot(current)["run"]
            if run["state"] not in TERMINAL:
                self.store.control(current, "pause")
        if thread and thread is not threading.current_thread():
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("FLOW_WORKERS_NOT_STOPPED")

    def _execute(self, job: dict, run: dict) -> dict:
        if self._stop.is_set() or not self._attempt_current(job, run) or not self._allowed(run):
            return {"ok": False, "error": "AUTHORIZATION_REQUIRED", "auth_error": True}
        if job["role"] == "integrator":
            reviews = self.store.dependencies(job["id"], limit=24)
            approved = False
            for review in reviews["jobs"]:
                if review["role"] == "reviewer" and review["state"] == "COMPLETED":
                    try:
                        approved = _object(review["result"].get("output")).get("verdict") == "APPROVE"
                    except (ValueError, TypeError, KeyError):
                        pass
                    if approved:
                        break
            if not approved:
                return {"ok": False, "error": "APPROVED_REVIEW_REQUIRED", "retryable": False}
        provider = self.providers
        if isinstance(provider, dict):
            provider = provider.get(job["provider"])
        if provider is None:
            return {"ok": False, "error": "PROVIDER_UNAVAILABLE", "retryable": False}
        work = dict(job)
        work["timeout_s"] = float(run["config"]["timeout_s"])
        work["reasoning"] = run["config"].get("reasoning", "")
        work["workspace"] = run["config"].get("workspace", "")
        work["context"] = self._context(job, run)

        def cancelled():
            return (self._stop.is_set() or time.time() >= run["expires"]
                    or not self._attempt_current(job, run)
                    or not self._allowed(run))

        try:
            result = provider.execute(work, cancelled=cancelled)
            if not isinstance(result, dict) or type(result.get("ok")) is not bool:
                raise ValueError("INVALID_PROVIDER_RESULT")
            encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
            if len(encoded.encode("utf-8")) > MAX_RESULT_BYTES:
                raise ValueError("PROVIDER_RESULT_TOO_LARGE")
            return result
        except Exception as error:
            # Exception messages may contain credentials or full CLI output.
            return {"ok": False, "error": "PROVIDER_EXCEPTION_" + type(error).__name__,
                    "retryable": False}

    def _attempt_current(self, job, run):
        current = self.store.run(run['id'])
        attempt = self.store.job(job['id'])
        return (current['state'] in ('RUNNING', 'PAUSED') and
                current['generation'] == run['generation'] and
                attempt is not None and attempt['state'] == 'RUNNING' and
                attempt['lease'] == job['lease'] and attempt['lease_until'] > time.time())

    def _context(self, job: dict, run: dict) -> str:
        dependencies = self.store.dependencies(job["id"], limit=24)
        rows, used = [], 0
        for row in dependencies["jobs"]:
            value = row.get("result") or {}
            output = value.get("output", value) if isinstance(value, dict) else value
            full = json.dumps(output, ensure_ascii=False, default=str)
            excerpt = full[:1600]
            if used + len(excerpt) > 12_000:
                break
            rows.append(dict(key=row["key"], role=row["role"], state=row["state"],
                             output=excerpt, output_truncated=len(full) > len(excerpt)))
            used += len(excerpt)
        context = dict(task=str(run["request"])[:8000], role=job["role"],
                       parent_goal=str(run.get('scope', {}).get('parent_goal', ''))[:4000],
                       assistant_context=str(run.get('scope', {}).get('assistant_context', ''))[:4000],
                       dependency_results=rows, dependency_total=dependencies["total"],
                       dependency_results_truncated=len(rows) < dependencies["total"],
                       coverage="Only the selected prerequisite outputs are supplied; do not claim exhaustive review.",
                       remaining_call_budget=max(0, run['config']['max_calls'] - run['calls']),
                       constraints="Return data only. No source writes, scope changes or authority grants. Read-only source inspection is allowed. Reject evidence that is insufficient; disclose every truncated result.")
        while True:
            encoded = json.dumps(context, ensure_ascii=False)
            if len(encoded) <= MAX_CONTEXT_CHARS:
                return encoded
            if context["dependency_results"]:
                context["dependency_results"].pop()
                context["dependency_results_truncated"] = True
            else:
                context["task"] = context["task"][:len(context["task"]) // 2]

    def _materialize(self, job: dict, run: dict, result: dict):
        plan = _object(result.get("output"))
        proposals = plan.get("jobs")
        continuation = plan.get('continuation', '')
        if (not isinstance(proposals, list) or len(proposals) > MAX_PLAN_BATCH or
            not isinstance(continuation, str) or len(continuation) > 16000 or
            (not proposals and continuation)):
            raise ValueError("PLAN_PAGE_INVALID")
        pending = {}
        for item in proposals:
            if not isinstance(item, dict) or set(item) - {"key", "role", "prompt", "depends_on", "provider", "model"}:
                raise ValueError("INVALID_PLAN_JOB")
            key, prompt = item.get("key"), item.get("prompt")
            if (not isinstance(key, str) or not key or len(key) > 100 or key.startswith("__")
                    or key in pending or not isinstance(prompt, str) or not prompt.strip()
                    or len(prompt) > 16_000):
                raise ValueError("INVALID_PLAN_JOB")
            depends = item.get("depends_on", [])
            if not isinstance(depends, list) or any(not isinstance(value, str) for value in depends):
                raise ValueError("INVALID_PLAN_DEPENDENCIES")
            pending[key] = dict(key=key, prompt=prompt, depends_on=list(dict.fromkeys(depends)))
        known = set(pending)
        if any(dep not in known for item in pending.values() for dep in item["depends_on"]):
            raise ValueError("PLAN_DEPENDENCY_MISSING")
        ordered, emitted = [], set()
        while pending:
            ready = [item for item in pending.values() if set(item["depends_on"]) <= emitted]
            if not ready:
                raise ValueError("PLAN_DEPENDENCY_CYCLE")
            for item in ready:
                pending.pop(item["key"])
                emitted.add(item["key"])
                ordered.append(dict(key=f"p{job['seq']}:" + item["key"], role="worker", prompt=item["prompt"],
                                    depends_on=[job["key"], *[f"p{job['seq']}:" + dep for dep in item["depends_on"]]],
                                    **_role_config(run["config"], "worker")))
        reviewer = dict(role="reviewer", prompt=
            'Independently review ALL supplied prerequisite results. Return the required JSON with verdict APPROVE or REJECT. Preserve findings, source references, verification and limitations in a concise summary for the next reviewer. Inspect relevant source independently when evidence needs checking. A truncated excerpt is not complete evidence: reject or explicitly qualify it. Reject insufficient or contradictory evidence. Do not write or execute source programs.',
            **_role_config(run['config'], 'reviewer'))
        integrator = dict(role="integrator", prompt=
            'Synthesize the approved review tree into one final report or proposed patch. Preserve verification, missing evidence and limitations. Do not claim that model review proves tests passed. Return data only; do not apply source edits or run source programs.',
            **_role_config(run['config'], 'integrator'))
        if continuation:
            ordered.append(dict(key=f"__planner__.{job['seq']}", role='planner',
                prompt=('Continue the SAME approved task, without repeating prior pages. '
                        'Return the next bounded page and continuation (empty when finished). '
                        'Do not change scope or budgets. Remaining planning information:\n' + continuation),
                depends_on=[job['key']], **_role_config(run['config'], 'planner')))
        # Queue mutation and acknowledgement commit together. Reopening cannot
        # replay a partially materialized, nondeterministic planner response.
        return self.store.commit_plan(job['id'], job['lease'], result, ordered,
            reviewer_spec=None if continuation else reviewer,
            integrator_spec=None if continuation else integrator)

    def _settle(self, job: dict, run: dict, result: dict):
        if time.time() >= run["expires"]:
            self.store.control(run["id"], "pause")
            self._reason = "DEADLINE"
            self.store.fail(job["id"], job["lease"], "DEADLINE", retryable=True)
            return
        if not self._allowed(run):
            self.store.control(run["id"], "pause")
            self._reason = "AUTHORIZATION_CHANGED"
            self.store.fail(job["id"], job["lease"], "AUTHORIZATION_CHANGED", retryable=True)
            return
        if result.get("auth_error"):
            self.store.control(run["id"], "pause")
            self._reason = "PROVIDER_LOGIN_REQUIRED"
        if result.get("ok"):
            try:
                if job["role"] == "planner":
                    if not self._materialize(job, run, result):
                        return
                elif job["role"] == "reviewer":
                    if _object(result.get("output")).get("verdict") != "APPROVE":
                        self.store.fail(job["id"], job["lease"], "REVIEW_REJECTED", retryable=False)
                        return
                if job['role'] != 'planner':
                    if not self.store.complete(job["id"], job["lease"], result):
                        return
                self._successes += 1
                if self._successes >= self._target:
                    self._successes = 0
                    self._target = min(int(run["config"]["max_inflight"]), self._target + 1)
                    self._reason = "ADAPTIVE_SUCCESS"
                return
            except (ValueError, TypeError, KeyError):
                self.store.fail(job["id"], job["lease"], "INVALID_STRUCTURED_RESULT", retryable=False)
                return
        delay = result.get("retry_after_s", 0)
        if type(delay) not in (int, float) or not 0 <= delay <= 86400:
            delay = 0
        if result.get("retryable"):
            self._target = max(1, self._target // 2)
            self._cooldown_until = max(self._cooldown_until, time.monotonic() + max(0.05, delay))
            self._reason = "PROVIDER_COOLDOWN"
        self.store.fail(job["id"], job["lease"], str(result.get("error") or "PROVIDER_FAILED")[:500],
                        retryable=bool(result.get("retryable") or result.get("auth_error")),
                        retry_after_s=delay)

    def _run(self, run_id: str):
        futures: dict[Future, tuple[dict, dict]] = {}
        executor = None
        try:
            run = self.store.snapshot(run_id)["run"]
            executor = ThreadPoolExecutor(max_workers=int(run["config"]["max_inflight"]),
                                          thread_name_prefix="gg-flow-worker")
            while True:
                run = self.store.snapshot(run_id)["run"]
                if run["state"] == "CANCELLED":
                    self._stop.set()
                elif time.time() >= run["expires"] and run["state"] not in TERMINAL:
                    self.store.control(run_id, "pause")
                    self._reason = "DEADLINE"
                    run = self.store.snapshot(run_id)["run"]
                for future in list(futures):
                    if future.done():
                        job, dispatched_run = futures.pop(future)
                        self._settle(job, dispatched_run, future.result())
                with self._lock:
                    self._active = len(futures)
                if not self._allowed(run) and run["state"] not in TERMINAL:
                    self.store.control(run_id, "pause")
                    self._reason = "AUTHORIZATION_CHANGED"
                    run = self.store.snapshot(run_id)["run"]
                if self._stop.is_set() or run["state"] in TERMINAL:
                    if not futures:
                        with self._lock:
                            self._exiting = True
                        break
                elif run["state"] == "PAUSED":
                    if not futures:
                        with self._lock:
                            # A concurrent resume must either keep this
                            # coordinator alive or start its replacement.
                            if self.store.snapshot(run_id)["run"]["state"] == "PAUSED":
                                self._exiting = True
                                break
                elif time.monotonic() >= self._cooldown_until:
                    self.store.recover(run_id)
                    configured = int(run['config']['max_inflight'])
                    if time.monotonic() >= self._resource_sample_at:
                        self._resource_capacity, self._resource_reason = self.capacity_probe(
                            self.store.path.parent, len(futures), configured)
                        self._resource_sample_at = time.monotonic() + 1
                    capacity = max(0, min(self._target, configured, self._resource_capacity) - len(futures))
                    if not capacity and not futures:
                        self._reason = self._resource_reason
                    if capacity:
                        jobs = self.store.claim(run_id, self._owner, capacity,
                                                float(run["config"]["timeout_s"]) + 30)
                        for job in jobs:
                            futures[executor.submit(self._execute, job, run)] = (job, run)
                        with self._lock:
                            self._active = len(futures)
                            self._peak = max(self._peak, self._active)
                self._notify()
                # Event.wait also wakes promptly on stop. Once stopped, use
                # a small sleep while cooperative providers release workers.
                if self._stop.is_set():
                    time.sleep(0.025)
                else:
                    self._stop.wait(0.025)
        except Exception as error:
            self._error = "FLOW_RUNTIME_" + type(error).__name__
            self._stop.set()
            try:
                run = self.store.snapshot(run_id)["run"]
                if run["state"] not in TERMINAL:
                    self.store.control(run_id, "pause")
            except Exception:
                pass
        finally:
            with self._lock:
                self._exiting = True
            self._stop.set()
            if executor:
                # Cancellation is signalled before waiting for provider cleanup,
                # including when an unexpected store/observer error occurred.
                executor.shutdown(wait=True, cancel_futures=True)
            with self._lock:
                self._active = 0
            self._notify()
