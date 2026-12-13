from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any

from backend import control_plane_contract as control_contract


SCHEMA = "gg.workbench.action-task-continuity.v1"
CONTINUITY_SCHEMA = "gg.workbench.action-continuity-snapshot.v1"
MANDATE_SCHEMA = "gg.workbench.action-mandate-evidence.v1"
EVIDENCE_SCHEMA = "gg.workbench.action-execution-evidence.v1"
EFFECTS_SCHEMA = "gg.workbench.action-effects-evidence.v1"
CRITERIA_SCHEMA = "gg.workbench.improvement-criteria.v1"
CRITERIA_REVALIDATION = "IMPROVEMENT_CRITERIA_REVALIDATION_REQUIRED"

SHA256_CHARS = frozenset("0123456789abcdef")


class ActionTaskContinuityError(ValueError):
    pass


def validate_improvement_criteria(value: Any) -> list[dict[str, str]]:
    """Bounded task data: recipes describe checks and never execute them."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 32:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_INVALID")
    result, seen = [], set()
    fields = {"id", "dimension", "requirement", "recipe", "expected"}
    for item in value:
        if not isinstance(item, dict) or set(item) != fields:
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERION_FIELDS_INVALID")
        ident = item.get("id")
        if not isinstance(ident, str) or re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", ident) is None or ident in seen:
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERION_ID_INVALID")
        if item.get("dimension") not in {"appearance", "simulation", "behavior"}:
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERION_DIMENSION_INVALID")
        row = {"id": ident, "dimension": item["dimension"]}
        for key in ("requirement", "recipe", "expected"):
            text = item.get(key)
            if not isinstance(text, str) or not text.strip() or len(text) > 2048 or "\x00" in text:
                raise ActionTaskContinuityError("IMPROVEMENT_CRITERION_" + key.upper() + "_INVALID")
            row[key] = text
        result.append(row)
        seen.add(ident)
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > 32768:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_TOO_LARGE")
    return result


def _criteria_revision(goal: str, criteria: list[dict[str, str]]) -> str:
    return hashlib.sha256(json.dumps({"goal": goal, "criteria": criteria}, ensure_ascii=False,
                                     sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def improvement_criteria_snapshot(ledger, record: dict[str, Any]) -> dict[str, Any]:
    """Read verified content objects, including the existing restart wrapper."""
    reference = str(record.get("continuity_sha256") or "")
    seen = set()
    for _ in range(64):
        if not reference:
            return {}
        if reference in seen:
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_CHAIN_CYCLE")
        seen.add(reference)
        value = ledger.get_object(reference)
        if not isinstance(value, dict):
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_SOURCE_INVALID")
        if "improvement_criteria" in value:
            schema = value.get("schema")
            source_task = (value.get("resident_task_id") if schema == CONTINUITY_SCHEMA
                           else value.get("task_id") if schema == "gg.workbench.action-continuity-restart.v1" else None)
            if source_task != record.get("task_id") or value.get("goal") != record.get("goal"):
                raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_SOURCE_BINDING_MISMATCH")
            validate_improvement_criteria(value["improvement_criteria"])
            return value
        reference = str(value.get("previous_continuity_sha256") or "")
    raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_CHAIN_LIMIT")


def task_improvement_criteria(ledger, record: dict[str, Any]) -> list[dict[str, str]]:
    return validate_improvement_criteria(improvement_criteria_snapshot(ledger, record).get("improvement_criteria"))


def prepare_improvement_criteria(ledger, ready_core: dict[str, Any], *, workspace_object_id: str) -> list[dict[str, str]]:
    """Resolve an explicit internal continuation; never copy task authority."""
    criteria = validate_improvement_criteria(ready_core.get("improvement_criteria"))
    continuation = ready_core.get("criteria_from_task")
    if continuation is None:
        return criteria
    if not isinstance(continuation, dict) or set(continuation) != {"task_id", "revision"} or ledger is None:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_CONTINUATION_INVALID")
    previous = ledger.get(str(continuation["task_id"]))
    if previous is None or previous.get("kind") != "ACTION":
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_PARENT_UNAVAILABLE")
    if previous.get("goal") != ready_core.get("goal") or previous.get("workspace_object_id") != workspace_object_id:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_TARGET_MISMATCH")
    inherited = task_improvement_criteria(ledger, previous)
    if continuation["revision"] != _criteria_revision(str(previous["goal"]), inherited):
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_VERSION_CHANGED")
    if criteria and criteria != inherited:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_CONTINUATION_DRIFT")
    return inherited


def improvement_criteria_reference(ledger, task_id: str) -> dict[str, str]:
    """Internal selection metadata; callers never ask people to copy it."""
    record = ledger.get(task_id)
    if record is None or record.get("kind") != "ACTION":
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_PARENT_UNAVAILABLE")
    return {"task_id": task_id, "revision": _criteria_revision(str(record["goal"]), task_improvement_criteria(ledger, record))}


def selected_improvement_criteria(ledger, *, goal: str, workspace_object_id: str) -> dict[str, Any]:
    """Only a persisted, explicit /criteria selection can bridge a new action."""
    if ledger is None:
        return {}
    selected = [row for row in ledger.all() if row.get("kind") == "ACTION"
                and row.get("goal") == goal and row.get("workspace_object_id") == workspace_object_id
                and row.get("context_reference") == "@current"
                and improvement_criteria_snapshot(ledger, row).get("criteria_selected") is True]
    parents = {str(row.get("parent_task_id") or "") for row in selected}
    selected = [row for row in selected if row["task_id"] not in parents]
    if len(selected) > 1:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_AMBIGUOUS")
    if not selected:
        return {}
    record = selected[0]
    return {"improvement_criteria": task_improvement_criteria(ledger, record),
            "criteria_from_task": improvement_criteria_reference(ledger, str(record["task_id"]))}


def record_improvement_criteria(ledger, record: dict[str, Any], definitions: Any) -> dict[str, Any]:
    criteria = validate_improvement_criteria(definitions)
    if record.get("kind") != "ACTION" or record.get("status") in {"DONE", "STOPPED", "RUNNING", "VERIFYING"}:
        raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_TASK_NOT_IDLE")
    previous = str(record.get("continuity_sha256") or "")
    if criteria == task_improvement_criteria(ledger, record):
        return record
    snapshot = {"schema": CONTINUITY_SCHEMA, "resident_task_id": record["task_id"], "goal": record["goal"],
                "improvement_criteria": criteria, "criteria_selected": True, "previous_continuity_sha256": previous,
                "last_reason": CRITERIA_REVALIDATION, "action_replay_state": "RESTART_BLOCKED"}
    reference = ledger.put_object(snapshot)
    return ledger.update(str(record["task_id"]), status="BLOCKED", continuity_sha256=reference,
                         done_when="", last_reason=CRITERIA_REVALIDATION, action_replay_state="RESTART_BLOCKED")


def assert_improvement_dispatch_current(ledger, pending: dict[str, Any]) -> None:
    if pending.get("criteria_revalidation_required"):
        raise ActionTaskContinuityError(CRITERIA_REVALIDATION)
    if ledger is not None:
        record = ledger.get(resident_task_id(pending["action_intent"]))
        if record is not None and record.get("action_replay_state") == "RESTART_BLOCKED":
            raise ActionTaskContinuityError(CRITERIA_REVALIDATION)


def _preserve_late_criteria_evidence(ledger, record, source) -> None:
    evidence = {key: copy.deepcopy(source.get(key)) for key in
                ("execution_receipt", "actual_effect_observation", "action_effect_recovery", "action_done_when")}
    if not any(value is not None for value in evidence.values()):
        return
    evidence["schema"] = "gg.workbench.previous-criteria-effects.v1"
    historical = ledger.put_object(evidence)
    current = ledger.get_object(str(record["continuity_sha256"]))
    if current.get("late_effects_sha256") == historical:
        return
    wrapper = {"schema": CONTINUITY_SCHEMA, "resident_task_id": record["task_id"], "goal": record["goal"],
               "improvement_criteria": task_improvement_criteria(ledger, record),
               "criteria_selected": improvement_criteria_snapshot(ledger, record).get("criteria_selected") is True,
               "previous_continuity_sha256": record["continuity_sha256"], "late_effects_sha256": historical,
               "last_reason": CRITERIA_REVALIDATION, "action_replay_state": "RESTART_BLOCKED"}
    ledger.update(str(record["task_id"]), continuity_sha256=ledger.put_object(wrapper))


def render_improvement_criteria(ledger, record: dict[str, Any]) -> str:
    criteria = task_improvement_criteria(ledger, record)
    if not criteria:
        return ""
    return "\n".join(("[GG IMPROVEMENT CRITERIA]", "Task data; recipes do not grant execution or approval.",
                      "Definitions are separate from verified outcomes; simulation does not prove actual behavior.",
                      json.dumps(criteria, ensure_ascii=False), "[/GG IMPROVEMENT CRITERIA]"))


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ActionTaskContinuityError(
            label + "_NOT_MAPPING"
        )
    return copy.deepcopy(value)


def _text(
    value: Any,
    label: str,
    *,
    maximum: int = 32768,
) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > maximum
        or "\x00" in value
    ):
        raise ActionTaskContinuityError(
            label + "_INVALID"
        )
    return value


def _sha(value: Any, label: str) -> str:
    text = _text(
        value,
        label,
        maximum=64,
    )
    if (
        len(text) != 64
        or any(char not in SHA256_CHARS for char in text)
    ):
        raise ActionTaskContinuityError(
            label + "_INVALID"
        )
    return text


def resident_task_id(
    action_intent: dict[str, Any],
) -> str:
    intent = _mapping(
        action_intent,
        "ACTION_INTENT",
    )
    binding = _sha(
        intent.get("binding_sha256"),
        "ACTION_BINDING_SHA256",
    )
    return "task-" + binding[:32]


def replay_reusable(value: str) -> bool:
    return value == "UNUSED"


def _goal(
    pending: dict[str, Any],
    original_intent: str,
) -> str:
    evaluation = pending.get(
        "evaluation_context"
    )

    if isinstance(evaluation, dict):
        envelope = evaluation.get(
            "source_envelope"
        )

        if isinstance(envelope, dict):
            ready = envelope.get(
                "ready_core"
            )

            if isinstance(ready, dict):
                candidate = ready.get("goal")

                if (
                    isinstance(candidate, str)
                    and candidate
                    and len(candidate) <= 4096
                    and "\x00" not in candidate
                ):
                    return candidate

    return original_intent[:4096]


def _status_and_reason(
    pending: dict[str, Any],
) -> tuple[str, str]:
    status = str(
        pending.get("status", "")
    )
    replay = str(
        pending.get(
            "execution_state",
            "UNUSED",
        )
    )

    if status == "REJECTED":
        return "STOPPED", "OPERATOR_REJECTED"

    completion = pending.get(
        "action_done_when"
    )

    if isinstance(completion, dict):
        result = str(
            completion.get("result", "")
        )

        if (
            completion.get("semantic_done") is True
            and result == "PASS"
        ):
            return "DONE", "DONE_WHEN_VERIFIED"

        if result == "EVIDENCE_REQUIRED":
            return (
                "BLOCKED",
                "SEMANTIC_EVIDENCE_REQUIRED",
            )

        if result == "MACHINE_NOT_READY":
            return "BLOCKED", "MACHINE_NOT_READY"

        if result:
            return (
                "BLOCKED",
                "DONE_WHEN_" + result,
            )

    if replay == "CONSUMED_START_FAILED":
        return (
            "BLOCKED",
            "ACTION_EXECUTION_START_FAILED",
        )

    if replay == "CONSUMED_FAILED":
        return (
            "BLOCKED",
            "ACTION_EXECUTION_FAILED",
        )

    if status.startswith("BLOCKED"):
        return "BLOCKED", status

    if (
        replay == "CONSUMED_PASS"
        or status == "ACTION_EXECUTED"
    ):
        return "VERIFYING", "DONE_WHEN_PENDING"

    if (
        replay == "DISPATCHED"
        or status == "EXECUTION_RUNNING"
    ):
        return "RUNNING", "ACTION_DISPATCHED"

    if status == "APPROVED_VALID":
        return "APPROVED", "MANDATE_APPROVED_VALID"

    if status == "WAITING_APPROVAL":
        return (
            "WAITING_FOR_USER",
            "EXPLICIT_MANDATE_REQUIRED",
        )

    return "CREATED", "ACTION_TASK_CREATED"


def _normalized_replay(
    pending: dict[str, Any],
) -> str:
    status = str(
        pending.get("status", "")
    )
    replay = str(
        pending.get(
            "execution_state",
            "UNUSED",
        )
    )

    if status == "REJECTED":
        return "REJECTED"

    if status == "STOPPED_BY_USER":
        return "STOPPED"

    return replay


def _put(
    ledger: control_contract.TaskLedger,
    value: dict[str, Any],
) -> str:
    return ledger.put_object(
        copy.deepcopy(value)
    )


def _sync(
    ledger: control_contract.TaskLedger | None,
    pending: dict[str, Any],
) -> dict[str, object]:
    if ledger is None:
        raise ActionTaskContinuityError(
            "TASK_LEDGER_UNAVAILABLE"
        )

    source = _mapping(
        pending,
        "PENDING_ACTION",
    )

    intent = _mapping(
        source.get("action_intent"),
        "ACTION_INTENT",
    )

    task_id = resident_task_id(intent)

    original_intent = _text(
        source.get("user_text"),
        "ORIGINAL_INTENT",
    )

    route_why = source.get("route_why")
    why = (
        route_why
        if (
            isinstance(route_why, str)
            and route_why
            and len(route_why) <= 32768
            and "\x00" not in route_why
        )
        else original_intent
    )

    source_task_id = _text(
        intent.get("task_id"),
        "SOURCE_TASK_ID",
        maximum=4096,
    )

    action_binding = _sha(
        intent.get("binding_sha256"),
        "ACTION_BINDING_SHA256",
    )

    state_base = _sha(
        intent.get("state_base_revision"),
        "STATE_BASE_REVISION",
    )

    goal = _goal(
        source,
        original_intent,
    )

    previous = ledger.get(task_id)
    if previous is not None and (previous.get("last_reason") == CRITERIA_REVALIDATION
                                 or (previous.get("action_replay_state") == "RESTART_BLOCKED"
                                     and improvement_criteria_snapshot(ledger, previous).get("criteria_selected") is True)):
        _preserve_late_criteria_evidence(ledger, previous, source)
        raise ActionTaskContinuityError(CRITERIA_REVALIDATION)
    evaluation = source.get("evaluation_context")
    envelope = evaluation.get("source_envelope") if isinstance(evaluation, dict) else None
    ready_core = envelope.get("ready_core") if isinstance(envelope, dict) else None
    ready_core = ready_core if isinstance(ready_core, dict) else {}
    criteria = prepare_improvement_criteria(ledger, ready_core, workspace_object_id=str(source.get("workspace_object_id") or ""))
    if previous is not None:
        previous_criteria = task_improvement_criteria(ledger, previous)
        if "improvement_criteria" not in ready_core and "criteria_from_task" not in ready_core:
            criteria = previous_criteria
        elif previous_criteria != criteria:
            raise ActionTaskContinuityError("IMPROVEMENT_CRITERIA_BINDING_DRIFT")

    mandate_object = {
        "schema": MANDATE_SCHEMA,
        "pending_id": source.get("pending_id"),
        "mandate_result": copy.deepcopy(
            source.get("mandate_result")
        ),
        "evaluation_context": copy.deepcopy(
            source.get("evaluation_context")
        ),
        "approval_receipt": copy.deepcopy(
            source.get("approval_receipt")
        ),
        "approver_id": source.get("approver_id"),
        "mandate_assertion_sha256": (
            source.get(
                "mandate_assertion_sha256"
            )
        ),
        "approval_scope_revision": (
            source.get(
                "approval_scope_revision"
            )
        ),
        "request_capture_sha256": (
            source.get(
                "request_capture_sha256"
            )
        ),
    }

    if isinstance(source.get('capture_failure'), dict):
        mandate_object['capture_failure'] = copy.deepcopy(source['capture_failure'])

    execution_object = {
        "schema": EVIDENCE_SCHEMA,
        "execution_eligibility": copy.deepcopy(
            source.get("execution_eligibility")
        ),
        "execution_eligibility_binding_sha256": (
            source.get(
                "execution_eligibility_binding_sha256"
            )
        ),
        "execution_safe_tool_request_sha256": (
            source.get(
                "execution_safe_tool_request_sha256"
            )
        ),
        "execution_evidence_path": source.get(
            "execution_evidence_path"
        ),
        "execution_receipt": copy.deepcopy(
            source.get("execution_receipt")
        ),
    }

    effects_object = {
        "schema": EFFECTS_SCHEMA,
        "actual_effect_observation": copy.deepcopy(
            source.get(
                "actual_effect_observation"
            )
        ),
        "action_effect_recovery": copy.deepcopy(
            source.get(
                "action_effect_recovery"
            )
        ),
        "action_done_when": copy.deepcopy(
            source.get("action_done_when")
        ),
    }

    mandate_sha = _put(
        ledger,
        mandate_object,
    )
    evidence_sha = _put(
        ledger,
        execution_object,
    )
    effects_sha = _put(
        ledger,
        effects_object,
    )

    status, reason = _status_and_reason(
        source
    )

    replay = _normalized_replay(
        source
    )

    completion = source.get(
        "action_done_when"
    )

    done_when = ""

    if isinstance(completion, dict):
        candidate = completion.get(
            "done_when"
        )
        if isinstance(candidate, str):
            done_when = candidate

    previous_continuity = ""

    if previous is not None:
        previous_continuity = str(
            previous.get(
                "continuity_sha256",
                "",
            )
        )

    continuity_object = {
        "schema": CONTINUITY_SCHEMA,
        "resident_task_id": task_id,
        "source_task_id": source_task_id,
        "original_intent": original_intent,
        "goal": goal,
        "why": why,
        "state_base_revision": state_base,
        "action_binding_sha256": action_binding,
        "action_intent": copy.deepcopy(intent),
        "mandate_sha256": mandate_sha,
        "evidence_sha256": evidence_sha,
        "effects_sha256": effects_sha,
        "done_when": done_when,
        "status": status,
        "last_reason": reason,
        "action_replay_state": replay,
        "previous_continuity_sha256": (
            previous_continuity
        ),
    }

    if criteria or "improvement_criteria" in ready_core or "criteria_from_task" in ready_core:
        continuity_object["improvement_criteria"] = copy.deepcopy(criteria)
        continuity_object["criteria_selected"] = True

    continuity_sha = _put(
        ledger,
        continuity_object,
    )

    fields = {
        "original_intent": original_intent,
        "why": why,
        "source_task_id": source_task_id,
        "action_binding_sha256": action_binding,
        "state_base_revision": state_base,
        "continuity_sha256": continuity_sha,
        "mandate_sha256": mandate_sha,
        "evidence_sha256": evidence_sha,
        "effects_sha256": effects_sha,
        "done_when": done_when,
        "action_replay_state": replay,
        "last_reason": reason,
    }
    if ready_core.get("criteria_from_task"):
        fields["parent_task_id"] = str(ready_core["criteria_from_task"]["task_id"])

    if previous is None:
        return ledger.create(
            task_id,
            "ACTION",
            status,
            goal,
            str(
                source.get(
                    "context_reference",
                    "@current",
                )
            ),
            str(
                source.get(
                    "workspace_object_id",
                    "",
                )
            ),
            **fields,
        )

    immutable = (
        ("original_intent", original_intent),
        ("source_task_id", source_task_id),
        (
            "action_binding_sha256",
            action_binding,
        ),
        (
            "state_base_revision",
            state_base,
        ),
    )

    for key, expected in immutable:
        if previous.get(key) != expected:
            raise ActionTaskContinuityError(
                "ACTION_CONTINUITY_IDENTITY_DRIFT:"
                + key
            )

    return ledger.update(
        task_id,
        status=status,
        goal=goal,
        **fields,
    )


def capture_action_task(
    ledger: control_contract.TaskLedger | None,
    pending: dict[str, Any],
) -> dict[str, object]:
    return _sync(
        ledger,
        pending,
    )


def record_action_approval(
    ledger: control_contract.TaskLedger | None,
    pending: dict[str, Any],
) -> dict[str, object]:
    return _sync(
        ledger,
        pending,
    )


def record_action_dispatch(
    ledger: control_contract.TaskLedger | None,
    pending: dict[str, Any],
) -> dict[str, object]:
    return _sync(
        ledger,
        pending,
    )


def record_action_completion(
    ledger: control_contract.TaskLedger | None,
    pending: dict[str, Any],
) -> dict[str, object]:
    if ledger is None:
        raise ActionTaskContinuityError(
            "TASK_LEDGER_UNAVAILABLE"
        )

    intent = _mapping(
        pending.get("action_intent"),
        "ACTION_INTENT",
    )

    task_id = resident_task_id(
        intent
    )

    current = ledger.get(task_id)

    if (
        current is not None
        and current.get("status") == "RUNNING"
        and pending.get("execution_receipt")
        is not None
    ):
        ledger.update(
            task_id,
            status="VERIFYING",
            last_reason=(
                "DONE_WHEN_VERIFICATION"
            ),
        )

    return _sync(
        ledger,
        pending,
    )
