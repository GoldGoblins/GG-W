"""Finite declarative illustration state shared by hotspots and indicators.

This is interpolation of authored numeric keyframes, not a physics engine.
No expression, script, file, network or shell operation is accepted here.
"""
from __future__ import annotations

from bisect import bisect_right
import copy
import json
import math
import re

SCHEMA = "gg.knowledge-timeline.v1"
MAX_BYTES = 128 * 1024
MAX_KEYFRAMES = 256
MAX_FIELDS = 64
MAX_HOTSPOTS = 64
MAX_INDICATORS = 32
MAX_DURATION_SECONDS = 3600
MAX_VALUE = 1e12
_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
_RESERVED = {"constructor", "prototype", "__proto__"}


def _object(value, allowed, required=()):
    if (not isinstance(value, dict) or not all(isinstance(k, str) for k in value)
            or set(value) - set(allowed) or not set(required) <= set(value)):
        raise ValueError("TIMELINE_OBJECT_INVALID")
    return value


def _number(value, *, minimum=-MAX_VALUE, maximum=MAX_VALUE):
    if (type(value) not in (int, float) or value < minimum or value > maximum
            or not math.isfinite(value)):
        raise ValueError("TIMELINE_NUMBER_INVALID")
    return float(value)


def _text(value, limit, *, empty=False):
    if (not isinstance(value, str) or len(value) > limit or "\x00" in value
            or (not empty and not value.strip())):
        raise ValueError("TIMELINE_TEXT_INVALID")
    return value.strip()


def _id(value):
    value = _text(value, 80)
    if not _ID.fullmatch(value) or value in _RESERVED:
        raise ValueError("TIMELINE_ID_INVALID")
    return value


def _size(value):
    try:
        size = len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("TIMELINE_JSON_INVALID") from None
    if size > MAX_BYTES:
        raise ValueError("TIMELINE_SIZE_LIMIT")


def _citations(raw, checker, require_revisions):
    if not isinstance(raw, list) or len(raw) > 8:
        raise ValueError("CITATION_LIST_INVALID")
    values = []
    for item in raw:
        _object(item, {"source_id", "page", "quote", "revision", "source_title"},
                {"source_id", "page", "quote"})
        _text(item["source_id"], 160)
        _text(item["quote"], 4000)
        if type(item["page"]) is not int or not 1 <= item["page"] <= 1000:
            raise ValueError("CITATION_PAGE_INVALID")
        if require_revisions or "revision" in item:
            _text(item.get("revision"), 160)
        if "source_title" in item:
            _text(item["source_title"], 500, empty=True)
        checked = checker(item) if checker else copy.deepcopy(item)
        if not isinstance(checked, dict):
            raise ValueError("CITATION_INVALID")
        values.append(checked)
    return values


def validate(raw, *, hotspot_ids=None, illustrative=False, citation_check=None,
             require_revisions=False):
    """Return a bounded normalized schedule; citation identity is delegated."""
    _size(raw)
    _object(raw, {"schema", "duration_seconds", "interpolation", "illustrative", "citations",
                  "keyframes", "hotspots", "indicators"},
            {"schema", "duration_seconds", "keyframes"})
    if raw["schema"] != SCHEMA:
        raise ValueError("TIMELINE_SCHEMA_INVALID")
    duration = _number(raw["duration_seconds"], minimum=0, maximum=MAX_DURATION_SECONDS)
    if duration <= 0:
        raise ValueError("TIMELINE_DURATION_INVALID")
    interpolation = raw.get("interpolation", "linear")
    if not isinstance(interpolation, str) or interpolation not in {"linear", "step"}:
        raise ValueError("TIMELINE_INTERPOLATION_INVALID")
    if "illustrative" in raw and type(raw["illustrative"]) is not bool:
        raise ValueError("TIMELINE_ILLUSTRATIVE_INVALID")
    illustrative = bool(illustrative or raw.get("illustrative", False))
    citations = _citations(raw.get("citations", []), citation_check, require_revisions)
    if not illustrative and not citations:
        raise ValueError("SOURCED_TIMELINE_NEEDS_CITATION")
    rows = raw["keyframes"]
    if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_KEYFRAMES:
        raise ValueError("TIMELINE_KEYFRAMES_INVALID")
    frames, fields = [], None
    for row in rows:
        _object(row, {"time", "state"}, {"time", "state"})
        stamp = _number(row["time"], minimum=0, maximum=duration)
        state = row["state"]
        if (not isinstance(state, dict) or not 1 <= len(state) <= MAX_FIELDS
                or any(not isinstance(key, str) or not _FIELD.fullmatch(key)
                       or key in _RESERVED for key in state)):
            raise ValueError("TIMELINE_STATE_INVALID")
        if fields is None:
            fields = set(state)
        elif fields != set(state):
            raise ValueError("TIMELINE_STATE_FIELDS_CHANGED")
        if frames and stamp <= frames[-1]["time"]:
            raise ValueError("TIMELINE_KEYFRAME_ORDER_INVALID")
        frames.append({"time": stamp, "state": {key: _number(state[key]) for key in sorted(state)}})
    if frames[0]["time"] != 0 or frames[-1]["time"] != duration:
        raise ValueError("TIMELINE_ENDPOINTS_REQUIRED")
    motions = raw.get("hotspots", [])
    indicators = raw.get("indicators", [])
    if not isinstance(motions, list) or len(motions) > MAX_HOTSPOTS:
        raise ValueError("TIMELINE_HOTSPOTS_INVALID")
    if not isinstance(indicators, list) or len(indicators) > MAX_INDICATORS:
        raise ValueError("TIMELINE_INDICATORS_INVALID")
    if not motions and not indicators:
        raise ValueError("TIMELINE_BINDINGS_REQUIRED")
    checked_motions, used = [], set()
    for row in motions:
        _object(row, {"id", "x", "y"}, {"id"})
        key = _id(row["id"])
        if key in used or (hotspot_ids is not None and key not in hotspot_ids):
            raise ValueError("TIMELINE_HOTSPOT_NOT_FOUND")
        used.add(key)
        motion = {"id": key}
        for axis in ("x", "y"):
            if axis not in row:
                continue
            field = row[axis]
            if not isinstance(field, str) or field not in fields:
                raise ValueError("TIMELINE_FIELD_NOT_FOUND")
            if any(not 0 <= frame["state"][field] <= 1 for frame in frames):
                raise ValueError("TIMELINE_POSITION_INVALID")
            motion[axis] = field
        if len(motion) == 1:
            raise ValueError("TIMELINE_POSITION_REQUIRED")
        checked_motions.append(motion)
    checked_indicators, used = [], set()
    for row in indicators:
        _object(row, {"id", "label", "field", "unit", "citations"}, {"id", "label", "field"})
        key = _id(row["id"])
        if key in used:
            raise ValueError("TIMELINE_INDICATOR_ID_INVALID")
        used.add(key)
        field = row["field"]
        if not isinstance(field, str) or field not in fields:
            raise ValueError("TIMELINE_FIELD_NOT_FOUND")
        source = (_citations(row["citations"], citation_check, require_revisions)
                  if "citations" in row else copy.deepcopy(citations))
        if not illustrative and not source:
            raise ValueError("SOURCED_INDICATOR_NEEDS_CITATION")
        checked_indicators.append({"id": key, "label": _text(row["label"], 120),
            "field": field, "unit": _text(row.get("unit", ""), 32, empty=True), "citations": source})
    result = {"schema": SCHEMA, "duration_seconds": duration, "interpolation": interpolation,
        "illustrative": illustrative, "citations": citations, "keyframes": frames,
        "hotspots": checked_motions, "indicators": checked_indicators}
    _size(result)
    return result


def state_at(timeline, time_seconds):
    """Seek authored state deterministically, including exact endpoints."""
    value = validate(timeline)
    t = _number(time_seconds, minimum=0, maximum=value["duration_seconds"])
    frames = value["keyframes"]
    index = max(0, bisect_right([row["time"] for row in frames], t) - 1)
    left = frames[index]
    state = dict(left["state"])
    if index + 1 < len(frames) and value["interpolation"] == "linear":
        right = frames[index + 1]
        ratio = (t - left["time"]) / (right["time"] - left["time"])
        state = {key: left["state"][key] + (right["state"][key] - left["state"][key]) * ratio
                 for key in state}
    positions = [{"id": row["id"], **{axis: state[row[axis]] for axis in ("x", "y") if axis in row}}
                 for row in value["hotspots"]]
    indicators = [{**row, "value": state[row["field"]]} for row in value["indicators"]]
    return {"time_seconds": t, "duration_seconds": value["duration_seconds"],
            "state": state, "hotspot_positions": positions, "indicators": indicators,
            "illustrative": value["illustrative"], "model_calls": 0}
