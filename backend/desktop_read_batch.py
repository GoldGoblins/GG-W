"""Bounded semantic desktop reads, with independently reusable observations.

This composes existing FIND/SNAPSHOT commands. It cannot submit input, take
screenshots, execute recipes or confer authority from a previous response.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import time
from typing import Any

from backend import desktop_operator as operator


SCHEMA = "gg.desktop-read-batch.v1"
VERSION = "1"
MAX_ITEMS = 8
MAX_WIRE_BYTES = 65536
MAX_NAMES_BYTES = 4096


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _requests(value: Any) -> list[dict[str, str]]:
    if (not isinstance(value, dict) or value.get("schema") != SCHEMA
            or set(value) != {"schema", "requests"}):
        raise ValueError("BATCH_SCHEMA_INVALID")
    source = value.get("requests")
    if not isinstance(source, list) or not 1 <= len(source) <= MAX_ITEMS:
        raise ValueError("BATCH_SIZE_INVALID")
    rows, seen = [], set()
    for row in source:
        if not isinstance(row, dict) or set(row) - {"key", "action", "query"}:
            raise ValueError("BATCH_ITEM_INVALID")
        key, action, query = row.get("key"), row.get("action"), row.get("query", "")
        if (not isinstance(key, str) or not key or len(key) > 80
                or not all(c.isalnum() or c in "_-" for c in key) or key in seen):
            raise ValueError("BATCH_KEY_INVALID")
        if action not in {"FIND", "SNAPSHOT"}:
            raise ValueError("BATCH_READ_ONLY")
        if not isinstance(query, str) or len(query) > 256 or any(ord(c) < 32 for c in query):
            raise ValueError("BATCH_QUERY_INVALID")
        if (action == "FIND" and not query.strip()) or (action == "SNAPSHOT" and query):
            raise ValueError("BATCH_QUERY_INVALID")
        seen.add(key)
        rows.append({"key": key, "action": action, "query": query})
    return rows


def _previous(value: Any, requests: list[dict[str, str]]) -> dict[str, dict]:
    if value is None:
        return {}
    if (not isinstance(value, dict) or value.get("schema") != SCHEMA
            or value.get("component_version") != VERSION
            or value.get("requests") != requests or not isinstance(value.get("results"), list)):
        raise ValueError("BATCH_PREVIOUS_MISMATCH")
    rows = {}
    for row in value["results"]:
        if not isinstance(row, dict) or row.get("key") in rows:
            raise ValueError("BATCH_PREVIOUS_INVALID")
        key = row.get("key")
        if not isinstance(key, str) or key not in {r["key"] for r in requests}:
            raise ValueError("BATCH_PREVIOUS_INVALID")
        if type(row.get("ok")) is not bool or row.get("state") not in {"OK", "FAILED", "MISSING", "NOT_RUN"}:
            raise ValueError("BATCH_PREVIOUS_INVALID")
        if row["ok"] and (row["state"] != "OK" or not isinstance(row.get("observed_at"), str)
                          or not isinstance(row.get("observation"), dict)):
            raise ValueError("BATCH_PREVIOUS_INVALID")
        if row["ok"]:
            try:
                if len(row["observed_at"]) > 64:
                    raise ValueError("timestamp too long")
                stamp = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
                if stamp.tzinfo is None or stamp.utcoffset() is None:
                    raise ValueError("timezone required")
            except ValueError:
                raise ValueError("BATCH_PREVIOUS_INVALID") from None
            if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", str(row.get("reason_code", ""))):
                raise ValueError("BATCH_PREVIOUS_INVALID")
            row = {**row, "observation": _observation(row["observation"])}
        rows[key] = row
    return rows


def _observation(result: dict) -> dict:
    """Expose semantic data, never transport grants, IDs or stale image paths."""
    names = result.get("names", [])
    if (not isinstance(names, list) or len(names) > 80
            or any(not isinstance(row, str) or len(row) > 512 for row in names)):
        raise ValueError("BATCH_RESPONSE_INVALID")
    seq = result.get("observation_seq", 0)
    omitted = result.get("omitted_names", 0)
    if (type(seq) is not int or not 0 <= seq <= 2**63 - 1
            or type(omitted) is not int or not 0 <= omitted <= 80 - len(names)):
        raise ValueError("BATCH_RESPONSE_INVALID")
    selected, used = [], 2
    for name in names:
        cost = len(json.dumps(name, ensure_ascii=False).encode("utf-8")) + 1
        if used + cost <= MAX_NAMES_BYTES:
            selected.append(name)
            used += cost
        else:
            omitted += 1
    return {"names": selected, "omitted_names": omitted, "observation_seq": seq, "image": ""}



def _read_permission(value, *, successful_previous=False):
    """Bounded read facts only; caller history is never a native receipt."""
    unknown = {"restriction": "UNKNOWN", "effect_class": "UNKNOWN",
               "decision": "UNKNOWN", "task_authorization": "UNKNOWN",
               "action_authority": "NONE"}
    if (not isinstance(value, dict) or len(value) != len(unknown)
            or set(value) != set(unknown)
            or any(not isinstance(item, str) for item in value.values())
            or value.get("restriction") != "HISTORICAL_NOT_REVALIDATED"
            or value.get("effect_class") != "OBSERVATION"
            or value.get("decision") not in {
                "COMPLETED", "REJECTED_BEFORE_ADMISSION", "REJECTED_AFTER_ADMISSION"}
            or value.get("task_authorization") != "NOT_EVALUATED"
            or value.get("action_authority") != "NONE"
            or (successful_previous and value.get("decision") != "COMPLETED")):
        return unknown
    return dict(value)


def _native_permission(result, action):
    if "permission" not in result:
        return {}  # Preserve the exact old producer's absent optional field.
    # Sanitize the actual native envelope, before MISSING changes batch ok.
    facts = operator.permission_facts(result)
    if result.get("action") != action:
        facts = None
    return {"permission": _read_permission(facts)}


def _previous_permission(row):
    if "permission" not in row:
        return {}
    # No fabricated native v1 envelope, schema or current authority check.
    return {"permission": _read_permission(row["permission"], successful_previous=True),
            "permission_provenance": "CALLER_PREVIOUS_OBSERVATION"}


def run_batch(request: Any, *, timeout: float = 25.0, previous: Any = None) -> dict:
    requests = _requests(request)  # Reject the entire recipe before any read.
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("BATCH_TIMEOUT_INVALID")
    prior = _previous(previous, requests)
    began = _now()
    deadline = time.monotonic() + timeout
    results = []
    for row in requests:
        old = prior.get(row["key"])
        if old and old["ok"]:
            # Previous data is caller supplied; it stays an older observation,
            # rather than becoming a fresh or authoritative desktop receipt.
            results.append({"key": row["key"], "state": "OK", "ok": True,
                            "reason_code": str(old.get("reason_code", "OBSERVED")),
                            "observed_at": old["observed_at"], "reused": True,
                            "source": "CALLER_PREVIOUS_OBSERVATION",
                            "observation": _observation(old["observation"]),
                            **_previous_permission(old)})
            continue
        remaining = deadline - time.monotonic()
        # The existing single-command transport has a one-second minimum.
        # Do not start a read whose minimum wait exceeds the remaining budget.
        if remaining < 1:
            results.append({"key": row["key"], "state": "NOT_RUN", "ok": False,
                            "reason_code": "BATCH_DEADLINE", "observed_at": None,
                            "reused": False, "source": "NONE", "observation": None})
            continue
        try:
            command = operator.make_command(row["action"], text=row["query"], visual=False)
            result = operator.submit(command, timeout=remaining)
            if (not isinstance(result, dict) or type(result.get("ok")) is not bool
                    or not isinstance(result.get("reason_code"), str)
                    or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", result["reason_code"])):
                raise ValueError("BATCH_RESPONSE_INVALID")
            observation = _observation(result)
            missing = row["action"] == "FIND" and result["ok"] and not observation["names"]
            ok = result["ok"] and not missing
            results.append({"key": row["key"], "state": "MISSING" if missing else "OK" if ok else "FAILED",
                            "ok": ok, "reason_code": "NO_MATCH" if missing else result["reason_code"],
                            "observed_at": _now(), "reused": False,
                            "source": "LIVE_DESKTOP", "observation": observation,
                            **_native_permission(result, row["action"])})
        except (operator.DesktopOperatorError, ValueError) as error:
            reason = "OPERATOR_TIMEOUT" if str(error) == "OPERATOR_TIMEOUT" else "BATCH_ITEM_FAILED"
            results.append({"key": row["key"], "state": "FAILED", "ok": False,
                            "reason_code": reason, "observed_at": _now(),
                            "reused": False, "source": "LIVE_DESKTOP", "observation": None})
    return {"schema": SCHEMA, "component_version": VERSION, "requests": requests,
            "started_at": began, "completed_at": _now(), "ok": all(row["ok"] for row in results),
            "results": results}
