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
from backend.flow_response_contracts import ResponseContractError
from backend.flow_handoff import HandoffError


MAX_RESULT_BYTES = 64 * 1024
MAX_CONTEXT_CHARS = 24_000
MAX_PLAN_BATCH = 256
TERMINAL = frozenset({"COMPLETED", "FAILED", "CANCELLED"})


class _PlanDependencyMissing(ValueError):
    """Safe plan-key diagnostics for the existing durable job-detail path."""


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
            current = self.store.run(run['id'])
            if (current['state'] in TERMINAL or any(current[key] != run.get(key)
                    for key in ('generation','request','config','scope'))):
                return False
            return self.authorize(run) is True
        except Exception:
            return False

    def status(self, run_id: str | None = None) -> dict:
        with self._lock:
            current = run_id or self._run_id
            own = current is not None and current == self._run_id
            alive = bool(self._thread and self._thread.is_alive())
            other_active = alive and not own
            execution = dict(desired_inflight=self._target if own else 0,
                             actual_inflight=self._active if own else 0,
                             peak_inflight=self._peak if own else 0,
                             capacity_reason=self._reason if own else "NOT_ACTIVE_RUN",
                             cooldown_s=max(0.0, self._cooldown_until-time.monotonic()) if own else 0.0,
                             running=alive and own,
                             capacity=self._resource_capacity if own else 0,
                             resource_reason=self._resource_reason if own else "NOT_ACTIVE_RUN",
                             error=self._error if own else "")
        snapshot = self.store.snapshot(current) if current else {"run": {}, "counts": {}, "jobs": []}
        run = snapshot.get("run") or {}
        state, reason = run.get("state"), str(run.get("reason") or "")
        if state in ("COMPLETED", "FAILED"):
            execution["capacity_reason"] = state
        elif state == "CANCELLED":
            execution["capacity_reason"] = reason or state
        elif state == "PAUSED" and (reason in ("CALL_BUDGET", "DEADLINE", "PARENT_CALL_BUDGET", "PARENT_DEADLINE",
                "AUTHORIZATION_REQUIRED", "AUTHORIZATION_CHANGED", "PROVIDER_LOGIN_REQUIRED", "RUNTIME_ERROR", "RUNTIME_CLOSED")
                or reason.startswith('HANDOFF_REQUIRED_')):
            execution["capacity_reason"] = reason
        snapshot["execution"] = execution
        snapshot["continuation"] = self._continuation(run, other_active=other_active)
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
            run = self.store.snapshot(run_id)["run"]
            if run["state"] in TERMINAL:
                return self.status(run_id)
            if self._thread and self._thread.is_alive():
                if self._run_id != run_id:
                    raise RuntimeError("FLOW_OTHER_RUN_ACTIVE")
                return self.status(run_id)
            if self._budget_reason(run):
                return self.status(run_id)
            self._run_id = run_id
            if not self._allowed(run):
                self.store.control(run_id, "pause", reason="AUTHORIZATION_REQUIRED")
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
            run = self.store.snapshot(current)["run"]
            if run["state"] in TERMINAL or self._budget_reason(run):
                return self.status(current)
            alive = bool(self._thread and self._thread.is_alive() and not self._exiting)
            if alive and self._run_id != current:
                raise RuntimeError("FLOW_OTHER_RUN_ACTIVE")
            if alive:
                if self._allowed(run):
                    self.store.control(current, "resume")
                    self._reason = "RESUMED"
                else:
                    self._reason = "AUTHORIZATION_REQUIRED"
        if alive:
            self._notify()
            return self.status(current)
        return self.start(current)

    def pause(self, run_id: str | None = None, *, decision_file=None) -> dict:
        current = run_id or self._run_id
        if not current:
            raise ValueError("FLOW_RUN_REQUIRED")
        controlled = self.store.control(current, "pause", decision_file=decision_file)
        delivery=controlled.get('decision_delivery')
        if delivery is not None and not delivery['new_control']:
            return dict(self.status(current),decision_delivery=delivery)
        with self._lock:
            if current == self._run_id and controlled["state"] == "PAUSED" and controlled["reason"] == "USER_PAUSE":
                self._reason = "PAUSED_DRAINING"
        self._notify()
        result=self.status(current)
        if delivery is not None:result['decision_delivery']=delivery
        return result

    def cancel(self, run_id: str | None = None, *, decision_file=None) -> dict:
        current = run_id or self._run_id
        if not current:
            raise ValueError("FLOW_RUN_REQUIRED")
        controlled = self.store.control(current, "cancel", decision_file=decision_file)
        delivery=controlled.get('decision_delivery')
        if delivery is not None and not delivery['new_control']:
            return dict(self.status(current),decision_delivery=delivery)
        with self._lock:
            if current == self._run_id and controlled["state"] == "CANCELLED":
                self._stop.set()
                self._reason = str(controlled.get("reason") or "CANCELLED")
        self._notify()
        result=self.status(current)
        if delivery is not None:result['decision_delivery']=delivery
        return result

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
            if run["state"] not in TERMINAL and run['state'] != 'PAUSED':
                self.store.control(current, "pause", reason="RUNTIME_CLOSED")
        if thread and thread is not threading.current_thread():
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("FLOW_WORKERS_NOT_STOPPED")

    def _execute(self, job: dict, run: dict) -> dict:
        from backend.flow_metrics import AttemptTrace
        with AttemptTrace(self.store,job,run,'WORKER'):
            return self._execute_job(job,run)

    def _execute_job(self, job: dict, run: dict) -> dict:
        native_role=None
        native_handoff=None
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
        from backend.flow_conditions import NativeConditions
        work['_native_conditions'] = NativeConditions(self.store, job, run)
        work["timeout_s"] = float(run["config"]["timeout_s"])
        work["reasoning"] = run["config"].get("reasoning", "")
        work["workspace"] = run["config"].get("workspace", "")
        from backend.flow_metrics import observed
        with observed('context','backend.flow_runtime.FlowRuntime._context') as observation:
            work['context']=self._context(job,run);observation['bytes']=len(work['context'].encode('utf-8'))

        def cancelled():
            return (self._stop.is_set() or time.time() >= run["expires"]
                    or not self._attempt_current(job, run)
                    or not self._allowed(run)
                    or native_handoff is not None and not native_handoff.sources_present())

        try:
            if job.get('handoff_contract'):
                from backend.flow_handoff import PreparedHandoff
                with observed('handoff','backend.flow_handoff.PreparedHandoff'):
                    handoff=PreparedHandoff(self.store,job,run)
                native_handoff=handoff
                work['_native_handoff']=handoff
                with observed('context','backend.flow_runtime.FlowRuntime._context') as observation:
                    work['context']=self._context(job,run,handoff.context);observation['bytes']=len(work['context'].encode('utf-8'))
                handoff.runtime_context_bytes=len(work['context'].encode('utf-8'));handoff.record()
            if job.get('role_contract'):
                from backend.flow_role_inputs import RoleInputs
                with observed('role_packet','backend.flow_role_inputs.RoleInputs'):
                    native_role=RoleInputs(self.store,job,run,work['context'],allowed=lambda:not cancelled())
                work['_native_role_inputs']=native_role
            cache = getattr(self, 'analysis_cache', None)
            if job.get('analysis_inputs'):
                if cache is None:
                    return {'ok': False, 'error': 'FLOW_ANALYSIS_NATIVE_INPUT_REQUIRED', 'retryable': False}
                try:
                    with observed('cache','backend.flow_selected_analysis.SelectedAnalysisCache.lookup'):
                        matched=cache.lookup(job['id'])
                    if matched.get('status') == 'CACHE_MATCH' and time.time() <= matched['fresh_until']:
                        if cancelled(): return {'ok': False, 'error': 'CANCELLED', 'retryable': False}
                        return dict(ok=True, output=matched['output'], usage={}, error='', retryable=False,
                            retry_after_s=0.0, auth_error=False, flow_origin=dict(kind='SOURCE_CACHE_REUSED',
                            origin='CACHE', new_execution=False, new_effect=False, current_approval=False,
                            fresh_provider_calls=0, cache_dispatch=True, resumed_attempt=False,
                            fork_retained_data=False, historical_accepted_analysis=True,
                            provenance=matched['provenance'], producer_limit=matched['producer_limit'],
                            budget_accounting='CONSERVATIVE_DISPATCH_ATTEMPTS'))
                    with observed('cache','backend.flow_selected_analysis.SelectedAnalysisCache.prepare'):
                        work['_selected_native']=cache.prepare(job,run,work['context'])
                except (ValueError, KeyError, TypeError, OSError, UnicodeError) as error:
                    reason = str(error)
                    if not reason.startswith('FLOW_ANALYSIS_') or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ_' for c in reason):
                        reason = 'FLOW_ANALYSIS_SOURCE_UNAVAILABLE'
                    return {'ok': False, 'error': reason, 'retryable': False}
            if cache is not None and job['role'] == 'reviewer':
                from backend.flow_selected_analysis import Review
                work['_native_review'] = Review(cache, job, run, work['context'])
            with observed('adapter','backend.flow_runtime.provider_execute'):
                result=provider.execute(work,cancelled=cancelled)
            if not isinstance(result, dict) or type(result.get("ok")) is not bool:
                raise ValueError("INVALID_PROVIDER_RESULT")
            if native_handoff is not None and native_handoff.required_error:
                result=dict(result,ok=False,error=native_handoff.required_error,retryable=True)
            if result["ok"] and result.get("output") is None:
                # An absent result cannot satisfy a dependent job or final report.
                return dict(result, ok=False, error="REVIEW_RESPONSE_MISSING" if job['role']=='reviewer' else "PROVIDER_RESULT_MISSING_OUTPUT", retryable=False)
            if result['ok'] and native_role is not None and native_role.receipt is None:
                return dict(result,ok=False,error='FLOW_ROLE_BOUNDARY_NOT_OBSERVED',retryable=False)
            encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
            if len(encoded.encode("utf-8")) > MAX_RESULT_BYTES:
                raise ValueError("PROVIDER_RESULT_TOO_LARGE")
            return result
        except HandoffError as error:
            return dict(ok=False,error=str(error),retryable=True)
        except Exception as error:
            # Exception messages may contain credentials or full CLI output.
            from backend.flow_providers import usage_receipt
            accounting = usage_receipt(locals().get("result"), job["provider"], job["role"])
            return {"ok": False, "error": "PROVIDER_EXCEPTION_" + type(error).__name__,
                    "retryable": False, "usage_validation": accounting["usage"],
                    "format_validation": accounting["format_validation"]}
        finally:
            if native_role is not None and native_role.receipt is not None:
                try:self.store.record_role_io(native_role)
                except (ValueError,TypeError,OSError):
                    return dict(ok=False,error='FLOW_ROLE_RECORD_FAILED',retryable=False)

    def _attempt_current(self, job, run):
        current = self.store.run(run['id'])
        attempt = self.store.job(job['id'])
        return (current['state'] in ('RUNNING', 'PAUSED') and
                current['generation'] == run['generation'] and
                attempt is not None and attempt['state'] == 'RUNNING' and
                attempt['lease'] == job['lease'] and attempt['lease_until'] > time.time())

    def _context(self, job: dict, run: dict, handoff=None) -> str:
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
                             output=excerpt, output_truncated=len(full) > len(excerpt),
                             result_origin=self.store.result_origin(row["id"])))
            used += len(excerpt)
        context = dict(task=str(run["request"])[:8000], role=job["role"],
                       task_truncated=len(str(run['request']))>8000,
                       parent_goal=str(run.get('scope', {}).get('parent_goal', '')),
                       assistant_context=str(run.get('scope', {}).get('assistant_context', '')),
                       fork=self.store.fork_origin(run["id"]),
                       dependency_results=rows, dependency_total=dependencies["total"],
                       dependency_results_truncated=len(rows) < dependencies["total"],
                       coverage="Only the selected prerequisite outputs are supplied; do not claim exhaustive review.",
                       remaining_call_budget=max(0, run['config']['max_calls'] - run['calls']),
                       constraints="SOURCE_RETAINED is saved worker data, not a new execution or a version-fresh cache. Fresh review must assess current evidence and inputs. Return data only. No source writes, scope changes or authority grants. Read-only source inspection is allowed. Reject evidence that is insufficient; disclose every truncated result.")
        if handoff is not None:context['handoff']=handoff
        while True:
            encoded = json.dumps(context, ensure_ascii=False)
            if len(encoded) <= MAX_CONTEXT_CHARS:
                return encoded
            if context["dependency_results"]:
                context["dependency_results"].pop()
                context["dependency_results_truncated"] = True
            else:
                if not context['task']:raise HandoffError('HANDOFF_CONTEXT_LIMIT')
                context["task"] = context["task"][:len(context["task"]) // 2]
                context['task_truncated']=True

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
            if not isinstance(item, dict) or set(item) - {"key", "role", "prompt", "depends_on", "provider", "model", "stage", "prerequisites"}:
                raise ValueError("INVALID_PLAN_JOB")
            key, prompt = item.get("key"), item.get("prompt")
            if (not isinstance(key, str) or not key or len(key) > 100 or key.startswith("__")
                    or key in pending or not isinstance(prompt, str) or not prompt.strip()
                    or len(prompt) > 16_000):
                raise ValueError("INVALID_PLAN_JOB")
            depends = item.get("depends_on", [])
            if not isinstance(depends, list) or any(not isinstance(value, str) for value in depends):
                raise ValueError("INVALID_PLAN_DEPENDENCIES")
            pending[key] = dict(key=key, prompt=prompt, depends_on=list(dict.fromkeys(depends)),
                                **self.store._metadata(item, depends))
        known = set(pending)
        for item in pending.values():
            for dep in item["depends_on"]:
                if dep not in known:
                    # Report the first concrete blocker without exposing the
                    # provider response, prompt or private execution binding.
                    raise _PlanDependencyMissing("PLAN_DEPENDENCY_MISSING: " + json.dumps(
                        dict(job=item["key"], prerequisite=dep[:200],
                             prerequisite_truncated=len(dep) > 200), ensure_ascii=False))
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
                                    **_role_config(run["config"], "worker"),
                                    **({"stage": item["stage"]} if "stage" in item else {}),
                                    **({"prerequisites": {f"p{job['seq']}:" + key: value for key, value in item['prerequisites'].items()}}
                                       if "prerequisites" in item else {})))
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
            integrator_spec=None if continuation else integrator, expected_run=run)

    def _settle(self, job: dict, run: dict, result: dict):
        from backend.flow_metrics import AttemptTrace,observed
        with AttemptTrace(self.store,job,run,'SETTLEMENT'):
            with observed('settlement','backend.flow_runtime.FlowRuntime._settle_result'):
                return self._settle_result(job,run,result)

    def _settle_result(self, job: dict, run: dict, result: dict):
        self.store.record_usage(job["id"], job["lease"], result)
        if time.time() >= run["expires"]:
            self.store.control(run["id"], "pause", reason="DEADLINE")
            self._reason = "DEADLINE"
            self.store.fail(job["id"], job["lease"], "DEADLINE", retryable=True, expected_run=run)
            return
        if not self._allowed(run):
            self.store.control(run["id"], "pause", reason="AUTHORIZATION_CHANGED")
            self._reason = "AUTHORIZATION_CHANGED"
            self.store.fail(job["id"], job["lease"], "AUTHORIZATION_CHANGED", retryable=True, expected_run=run)
            return
        if result.get("auth_error"):
            self.store.control(run["id"], "pause", reason="PROVIDER_LOGIN_REQUIRED")
            self._reason = "PROVIDER_LOGIN_REQUIRED"
        if result.get("ok"):
            try:
                if job["role"] == "planner":
                    if not self._materialize(job, run, result):
                        return
                elif job["role"] == "reviewer":
                    output = result.get('output')
                    if output is None or (isinstance(output,str) and not output.strip()):
                        self.store.fail(job['id'],job['lease'],'REVIEW_RESPONSE_MISSING',retryable=False, expected_run=run)
                        return
                    review = _object(output)
                    if review.get("verdict") != "APPROVE":
                        code = "REVIEW_REJECTED" if review.get('verdict')=='REJECT' else "INVALID_REVIEW_RESULT" if review else "REVIEW_RESPONSE_MISSING"
                        self.store.fail(job["id"], job["lease"], code, retryable=False,
                                        outcome=review if review.get("verdict")=="REJECT" else None, expected_run=run)
                        return
                if job['role'] != 'planner':
                    if not self.store.complete(job["id"], job["lease"], result, expected_run=run):
                        return
                if job['role'] == 'reviewer' and getattr(self, 'analysis_cache', None) is not None:
                    self.analysis_cache.accept(job)
                self._successes += 1
                if self._successes >= self._target:
                    self._successes = 0
                    self._target = min(int(run["config"]["max_inflight"]), self._target + 1)
                    self._reason = "ADAPTIVE_SUCCESS"
                return
            except _PlanDependencyMissing as exc:
                self.store.fail(job["id"], job["lease"], str(exc), retryable=False, expected_run=run)
                return
            except ResponseContractError:
                self.store.fail(job['id'],job['lease'],'FLOW_RESPONSE_INVALID',retryable=False,expected_run=run)
                return
            except HandoffError as error:
                reason=str(error)
                if reason.startswith('HANDOFF_REQUIRED_'):
                    self.store.control(run['id'],'pause',reason=reason);self._reason=reason
                self.store.fail(job['id'],job['lease'],reason,retryable=True,expected_run=run)
                return
            except (ValueError, TypeError, KeyError):
                self.store.fail(job["id"], job["lease"], "INVALID_STRUCTURED_RESULT", retryable=False, expected_run=run)
                return
        delay = result.get("retry_after_s", 0)
        if str(result.get('error','')).startswith('HANDOFF_REQUIRED_'):
            self.store.control(run['id'],'pause',reason=result['error']);self._reason=result['error']
        if type(delay) not in (int, float) or not 0 <= delay <= 86400:
            delay = 0
        if result.get("retryable"):
            self._target = max(1, self._target // 2)
            self._cooldown_until = max(self._cooldown_until, time.monotonic() + max(0.05, delay))
            self._reason = "PROVIDER_COOLDOWN"
        self.store.fail(job["id"], job["lease"], str(result.get("error") or "PROVIDER_FAILED")[:500],
                        retryable=bool(result.get("retryable") or result.get("auth_error")),
                        retry_after_s=delay, expected_run=run)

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
                    self.store.control(run_id, "pause", reason="DEADLINE")
                    self._reason = "DEADLINE"
                    run = self.store.snapshot(run_id)["run"]
                for future in list(futures):
                    if future.done():
                        job, dispatched_run = futures.pop(future)
                        self._settle(job, dispatched_run, future.result())
                with self._lock:
                    self._active = len(futures)
                if not self._allowed(run) and run["state"] not in TERMINAL:
                    self.store.control(run_id, "pause", reason="AUTHORIZATION_CHANGED")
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
                    self.store.control(run_id, "pause", reason="RUNTIME_ERROR")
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

    def _budget_reason(self, run: dict) -> str:
        if int(run.get("calls", 0)) >= int(run["config"]["max_calls"]):
            return "CALL_BUDGET"
        if time.time() >= float(run["expires"]):
            return "DEADLINE"
        scope = run.get("scope") or {}
        if scope.get("mode") == "PARENT_TASK":
            parent = self.store.parent(scope.get("parent_id", ""))
            if parent is not None:
                if int(parent["calls"]) >= int(parent["config"]["max_calls"]):
                    return "PARENT_CALL_BUDGET"
                if time.time() >= float(parent["expires"]):
                    return "PARENT_DEADLINE"
        return ""

    def _continuation(self, run: dict, *, other_active: bool) -> dict:
        state, reason = str(run.get("state") or ""), str(run.get("reason") or "")
        projected_reason = state if state in ("COMPLETED", "FAILED") else reason or state or "NO_RUN"
        value = dict(state=state, reason=projected_reason, next_action="NONE",
                     resume_eligible=False, requires_current_approval=state in ("READY", "PAUSED"),
                     requires_budget_review=False)
        if state in ("READY", "PAUSED"):
            budget = self._budget_reason(run)
            if budget:
                value.update(reason=budget, next_action="REVIEW_BUDGET", requires_budget_review=True)
            elif other_active:
                value.update(reason="OTHER_RUN_ACTIVE", next_action="WAIT_FOR_ACTIVE_RUN")
            elif not self._allowed(run):
                value.update(reason="AUTHORIZATION_REQUIRED", next_action="REQUEST_APPROVAL")
            else:
                value.update(next_action="RESUME" if state == "PAUSED" else "START", resume_eligible=True)
        elif state == "RUNNING":
            value["next_action"] = "WAIT"
        return value
