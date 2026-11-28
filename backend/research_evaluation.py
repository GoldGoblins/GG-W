"""Bounded, offline comparisons against a frozen acceptance suite.

This module never calls models, executes submitted code or grants effects.
Results are exact JSON answers, not a model's assertion that work is complete.
Cost and duration values remain caller-reported, with unknowns preserved.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from backend.platform_files import is_link
from backend.platform_support import local_file_path

SCHEMA = "gg.research-evaluation.v1"
MAX_CASES = 128
MAX_VARIANTS = 16
MAX_BYTES = 1_048_576
MAX_DURATION_MS = 86_400_000
MAX_COST = 1_000_000_000
SURFACES = {"RESEARCH", "CODE", "WEB", "KNOWLEDGE", "BLENDER", "MEDIA", "CRYPTO", "LOCAL_AI", "LAN"}
BASES = {"UNKNOWN", "ESTIMATED", "PROVIDER_REPORTED"}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _unique_object(pairs):
    """Reject ambiguous object members after JSON escape decoding."""
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("EVALUATION_DUPLICATE_KEY")
        value[key] = item
    return value


def _bounded(value):
    stack = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if depth > 64 or nodes > 50_000:
            raise ValueError("EVALUATION_STRUCTURE_LIMIT")
        if isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise ValueError("EVALUATION_OBJECT_KEYS_INVALID")
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
        elif item is not None and not isinstance(item, (str, int, float, bool)):
            raise ValueError("EVALUATION_JSON_VALUE_INVALID")
    if len(_json(value).encode("utf-8")) > MAX_BYTES:
        raise ValueError("EVALUATION_SIZE_LIMIT")


def _label(value, maximum=160):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or "\0" in value:
        raise ValueError("EVALUATION_LABEL_INVALID")
    return value.strip()


def freeze(payload):
    """Normalize a versioned suite; its private binding follows every result."""
    if not isinstance(payload, dict):
        raise ValueError("EVALUATION_SUITE_REQUIRED")
    _bounded(payload)
    cases = payload.get("cases")
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise ValueError("EVALUATION_CASE_LIMIT")
    normalized = []
    seen = set()
    for case in cases:
        if not isinstance(case, dict) or "expected" not in case:
            raise ValueError("EVALUATION_EXPECTED_REQUIRED")
        if case.get("criterion", "EXACT_JSON") != "EXACT_JSON":
            raise ValueError("EVALUATION_CRITERION_UNSUPPORTED")
        key = _label(case.get("case_id"), 80)
        surface = _label(case.get("surface", "RESEARCH"), 24)
        if key in seen or surface not in SURFACES:
            raise ValueError("EVALUATION_CASE_INVALID")
        seen.add(key)
        prompt = case.get("prompt", "")
        if not isinstance(prompt, str) or len(prompt) > 6000 or "\0" in prompt:
            raise ValueError("EVALUATION_PROMPT_INVALID")
        sources = case.get("source_urls", [])
        if not isinstance(sources, list) or len(sources) > 16:
            raise ValueError("EVALUATION_SOURCES_INVALID")
        for url in sources:
            if not isinstance(url, str) or len(url) > 1000 or "\0" in url:
                raise ValueError("EVALUATION_SOURCES_INVALID")
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("EVALUATION_SOURCES_INVALID")
        normalized.append({"case_id": key, "surface": surface, "prompt": prompt,
                           "expected": case["expected"], "criterion": "EXACT_JSON",
                           "context": case.get("context", {}), "source_urls": sources})
    suite = {"schema": SCHEMA, "title": _label(payload.get("title")),
             "version": _label(payload.get("version", "1"), 80),
             "reference_kind": _label(payload.get("reference_kind", "CURATED_FIXTURE"), 80),
             "cases": normalized}
    revision = hashlib.sha256(_json(suite).encode("utf-8")).hexdigest()
    return {"status": "SUITE_READY", "suite": suite, "suite_revision": revision,
            "case_count": len(normalized), "action_authority": "NONE"}


def prepare(payload):
    """Omit reference fields; this is not access isolation from the suite."""
    frozen = freeze(payload)
    return {"schema": SCHEMA, "status": "REQUESTS_READY", "title": frozen["suite"]["title"],
            "version": frozen["suite"]["version"], "suite_revision": frozen["suite_revision"],
            "cases": [{k: v for k, v in case.items() if k not in {"expected", "criterion"}}
                      for case in frozen["suite"]["cases"]], "reference_isolation": "NONE",
            "scope": "Reference answer fields omitted. The deterministic suite binding is not a secrecy mechanism; use a separate evaluator for an independently blind trial.",
            "action_authority": "NONE", "model_calls": 0}


def read_json(path):
    """Read an explicitly chosen bounded local JSON file, never a remote URL."""
    target = local_file_path(str(path)).expanduser()
    if str(target).startswith(("\\\\", "//")) or any(is_link(part) for part in [target, *target.parents]):
        raise ValueError("EVALUATION_LOCAL_FILE_REQUIRED")
    target = target.resolve(strict=True)
    if str(target).startswith(("\\\\", "//")) or not target.is_file() or not 0 < target.stat().st_size <= MAX_BYTES:
        raise ValueError("EVALUATION_LOCAL_FILE_REQUIRED")
    with target.open("rb") as handle:
        content = handle.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError("EVALUATION_SIZE_LIMIT")
    try:
        value = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    except RecursionError:
        raise ValueError("EVALUATION_STRUCTURE_LIMIT") from None
    _bounded(value)
    if not isinstance(value, dict):
        raise ValueError("EVALUATION_OBJECT_REQUIRED")
    return value


def evaluate_files(suite_path, results_path):
    try:
        return evaluate(read_json(suite_path), read_json(results_path))
    except (OSError, ValueError, TypeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).replace("_", "").isupper() else type(exc).__name__
        return {"status": "ERROR", "reason": reason, "action_authority": "NONE", "model_calls": 0}


def _number(value, *, integer=False, limit=MAX_DURATION_MS):
    if value is None:
        if integer:
            raise ValueError("EVALUATION_COUNT_INVALID")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > limit or not math.isfinite(value):
        raise ValueError("EVALUATION_NUMBER_INVALID")
    if integer and (not isinstance(value, int) or value > 1_000_000):
        raise ValueError("EVALUATION_COUNT_INVALID")
    return value


def evaluate(suite_payload, packet):
    """Score every declared case; missing cases never disappear from the denominator."""
    frozen = freeze(suite_payload)
    if not isinstance(packet, dict):
        raise ValueError("EVALUATION_RESULTS_REQUIRED")
    _bounded(packet)
    if packet.get("suite_revision") != frozen["suite_revision"]:
        return {"schema": SCHEMA, "status": "STALE", "reason": "EVALUATION_SUITE_CHANGED",
                "action_authority": "NONE", "model_calls": 0}
    attempts = packet.get("attempts")
    if not isinstance(attempts, list) or len(attempts) > MAX_CASES * MAX_VARIANTS:
        raise ValueError("EVALUATION_ATTEMPT_LIMIT")
    expected = {case["case_id"]: case for case in frozen["suite"]["cases"]}
    variants = defaultdict(dict)
    for attempt in attempts:
        if not isinstance(attempt, dict):
            raise ValueError("EVALUATION_ATTEMPT_INVALID")
        variant = _label(attempt.get("variant"), 80)
        key = _label(attempt.get("case_id"), 80)
        if key not in expected or key in variants[variant] or len(variants) > MAX_VARIANTS:
            raise ValueError("EVALUATION_ATTEMPT_INVALID")
        for flag in ("completed", "aborted"):
            if flag in attempt and type(attempt[flag]) is not bool:
                raise ValueError("EVALUATION_FLAG_INVALID")
        duration = _number(attempt.get("duration_ms"))
        cost = _number(attempt.get("cost"), limit=MAX_COST)
        retries = _number(attempt.get("retries", 0), integer=True, limit=1_000_000)
        basis = attempt.get("cost_basis", "UNKNOWN")
        currency = attempt.get("currency", "")
        if basis not in BASES or not isinstance(currency, str):
            raise ValueError("EVALUATION_COST_INVALID")
        if cost is not None and (basis == "UNKNOWN" or len(currency) != 3 or not currency.isascii() or not currency.isupper() or not currency.isalpha()):
            raise ValueError("EVALUATION_COST_INVALID")
        aborted = attempt.get("aborted", False)
        completed = attempt.get("completed", False)
        accepted = completed and not aborted and "result" in attempt and _json(attempt["result"]) == _json(expected[key]["expected"])
        variants[variant][key] = {"case_id": key, "surface": expected[key]["surface"],
            "accepted": accepted, "false_complete": completed and not accepted,
            "aborted": aborted, "duration_ms": duration, "retries": retries,
            "cost": cost, "currency": currency, "cost_basis": basis}
    rows = []
    for variant in sorted(variants):
        values = list(variants[variant].values())
        accepted = sum(x["accepted"] for x in values)
        totals = defaultdict(float)
        buckets = defaultdict(lambda: defaultdict(float))
        for x in values:
            if x["cost"] is not None:
                totals[x["currency"]] += x["cost"]
                buckets[x["cost_basis"]][x["currency"]] += x["cost"]
        full_cost = len(values) == len(expected) and all(x["cost"] is not None for x in values) and len(totals) == 1 and len(buckets) == 1
        full_duration = len(values) == len(expected) and all(x["duration_ms"] is not None for x in values)
        rows.append({"variant": variant, "case_count": len(expected), "attempted": len(values),
            "accepted": accepted, "acceptance_rate": accepted / len(expected),
            "missing": [key for key in expected if key not in variants[variant]],
            "false_complete": sum(x["false_complete"] for x in values),
            "aborted": sum(x["aborted"] for x in values), "retries": sum(x["retries"] for x in values),
            "reported_duration_ms": sum(x["duration_ms"] for x in values) if full_duration else None,
            "known_costs": dict(totals), "complete_cost": full_cost,
            "cost_buckets": {basis: dict(costs) for basis, costs in buckets.items()},
            "cost_bases": sorted({x["cost_basis"] for x in values}),
            "reported_cost_per_accepted": next(iter(totals.values())) / accepted if full_cost and accepted else None,
            "cases": values})
    status = "INCOMPLETE" if not rows or any(row["missing"] for row in rows) else "EVALUATED"
    return {"schema": SCHEMA, "status": status, "title": frozen["suite"]["title"],
        "version": frozen["suite"]["version"], "reference_kind": frozen["suite"]["reference_kind"],
        "case_count": len(expected), "variants": rows, "model_calls": 0, "action_authority": "NONE",
        "scope": "Exact JSON acceptance on this frozen suite. Latency and costs are caller-reported; no inference about other tasks or calibrated model quality."}


def evaluate_gate(suite_payload, packet, *, baseline, candidate):
    """Recommend a candidate only after complete, casewise nonregression.

    Split declarations belong to each frozen case's context, never the result
    packet. This compares submitted answers only; it cannot adopt a candidate,
    establish an independently blind holdout, or authorize any action.
    """
    baseline = _label(baseline, 80)
    candidate = _label(candidate, 80)
    if baseline == candidate:
        raise ValueError("EVALUATION_GATE_DISTINCT_VARIANTS_REQUIRED")
    frozen = freeze(suite_payload)
    scored = evaluate(frozen["suite"], packet)
    result = {"schema": "gg.research-evaluation-gate.v1", "status": "NOT_RECOMMENDED",
              "baseline": baseline, "candidate": candidate, "quality_recommendation": False,
              "action_authority": "NONE", "model_calls": 0, "automatic_adoption": False,
              "scope": "Recommendation on submitted exact JSON answers for this frozen suite only. TRAIN/HOLDOUT are caller-declared frozen labels, not proof of independent isolation. No model calls, policy changes or candidate adoption."}
    if scored["status"] == "STALE":
        return {**result, "status": "STALE", "reasons": [scored["reason"]]}
    splits = {}
    for case in frozen["suite"]["cases"]:
        context = case["context"]
        split = context.get("evaluation_split") if isinstance(context, dict) else None
        if not isinstance(split, str) or split not in {"TRAIN", "HOLDOUT"}:
            raise ValueError("EVALUATION_GATE_FROZEN_SPLIT_REQUIRED")
        splits[case["case_id"]] = split
    if set(splits.values()) != {"TRAIN", "HOLDOUT"}:
        raise ValueError("EVALUATION_GATE_TRAIN_AND_HOLDOUT_REQUIRED")
    rows = {row["variant"]: row for row in scored["variants"]}
    attempts = {(item["variant"].strip(), item["case_id"].strip()): item
                for item in packet["attempts"]}
    gaps = []
    for variant in (baseline, candidate):
        for key in splits:
            attempt = attempts.get((variant, key))
            if attempt is None:
                reason = "MISSING"
            elif not attempt.get("completed", False):
                reason = "NOT_COMPLETED"
            elif attempt.get("aborted", False):
                reason = "ABORTED"
            elif "result" not in attempt:
                reason = "RESULT_MISSING"
            else:
                continue
            gaps.append({"variant": variant, "case_id": key, "reason": reason})
    if gaps:
        return {**result, "status": "INCOMPLETE", "reasons": ["EVALUATION_GATE_COMPLETE_PAIR_REQUIRED"],
                "coverage_gaps": gaps, "case_count": len(splits)}
    accepted = {variant: {case["case_id"]: case["accepted"] for case in rows[variant]["cases"]}
                for variant in (baseline, candidate)}
    comparisons = [{"case_id": key, "evaluation_split": split,
                    "baseline_accepted": accepted[baseline][key],
                    "candidate_accepted": accepted[candidate][key]}
                   for key, split in splits.items()]
    regressions = [row["case_id"] for row in comparisons
                   if row["baseline_accepted"] and not row["candidate_accepted"]]
    improvements = [row["case_id"] for row in comparisons
                    if not row["baseline_accepted"] and row["candidate_accepted"]]
    reasons = []
    if regressions:
        reasons.append("EVALUATION_GATE_CASE_REGRESSION")
    if not improvements:
        reasons.append("EVALUATION_GATE_NO_PROVEN_GAIN")
    split_counts = {split: {"case_count": sum(row["evaluation_split"] == split for row in comparisons),
                           "baseline_accepted": sum(row["baseline_accepted"] for row in comparisons if row["evaluation_split"] == split),
                           "candidate_accepted": sum(row["candidate_accepted"] for row in comparisons if row["evaluation_split"] == split)}
                    for split in ("TRAIN", "HOLDOUT")}
    return {**result, "status": "NOT_RECOMMENDED" if reasons else "RECOMMENDED",
            "quality_recommendation": not reasons, "reasons": reasons,
            "case_count": len(splits), "splits": split_counts, "cases": comparisons,
            "regressions": regressions, "improvements": improvements}


def evaluate_gate_files(suite_path, results_path, *, baseline, candidate):
    """Use the same bounded, duplicate-rejecting local reader as evaluate_files."""
    try:
        return evaluate_gate(read_json(suite_path), read_json(results_path),
                             baseline=baseline, candidate=candidate)
    except (OSError, ValueError, TypeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).replace("_", "").isupper() else type(exc).__name__
        return {"schema": "gg.research-evaluation-gate.v1", "status": "ERROR", "reason": reason,
                "quality_recommendation": False, "automatic_adoption": False,
                "action_authority": "NONE", "model_calls": 0}
