"""Motor-independent long-term memory on the laser-Merkle FactStore.

Deep Agents' missing layer is run → save what worked → load that lesson next
run, as files, without stuffing transcripts into every prompt. This module is
that loop for GG, on the existing tree:

- hot path: O(1) append of a compact episode (identity, not a dump)
- recall: token posting lists → nearby lesson identities (laser, not search)
- working set: bounded WORKING.md loaded on demand, like a skill description
- both GROK TUI and GPTUI read and write the same store

More lessons make recall tighter, not slower: exact query hits are cached,
posting lists stay capped, and the prompt only receives matching bullets.
This never grants action authority or promotes canonical policy.
"""

from __future__ import annotations

from backend.application_paths import STATE_ROOT

import hashlib
from copy import deepcopy
import json
import os
import re
import tempfile
import threading
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from backend.platform_files import atomic_replace
from backend.platform_support import file_locks as fcntl

if __package__:
    from .live_aid.contract import Fact
    from .live_aid.fact_store import FactStore, FactStoreError
else:
    from live_aid.contract import Fact
    from live_aid.fact_store import FactStore, FactStoreError


SCHEMA = "gg.long-memory.v1"
INDEX_SCHEMA = "gg.long-memory.index.v1"
ACTION_AUTHORITY = "NONE"
PROMOTION_AUTHORITY = "NONE"
CANONICAL_POLICY_CHANGE = False
MODEL_INFERENCE = False
NETWORK = "NONE"

TREE_ROOT = Path(
    str(STATE_ROOT / 'knowledge-tree')
)
INDEX_NAME = "memory-index.json"
WORKING_NAME = "WORKING.md"
LOCK_NAME = "memory-index.lock"
STATE_SCHEMA = "gg.long-memory.subject.v1"
MAX_STATE_SUBJECTS = 128
MAX_STATE_HISTORY = 64
MAX_STATE_BRANCHES = 8
MAX_SOURCE_CHARS = 8192
MAX_SOURCE_LINES = 128

KINDS = frozenset({"episodic", "semantic", "procedural"})
MOTORS = frozenset({"GROK_TUI", "GPT_TUI", "QWEN", "SHARED"})
SKIP_QUERIES = frozenset({"session-start", "user-prompt"})
MAX_QUERY = 240
MAX_STATEMENT = 180
MAX_NOTE = 180
MAX_LESSONS = 512
MAX_POSTING = 48
MAX_WORKING_LINES = 48
MAX_RECALL = 6
MAX_INDEX_TOKENS = 12
MIN_QUERY = 16
_WORD_RE = re.compile(r"[\wÀ-ÖØ-öø-ÿ-]{3,}", re.UNICODE)
_SECRET_RE = re.compile(
    r"(password|lösenord|secret|token|api[_-]?key|begin [a-z]+ private)",
    re.IGNORECASE,
)
_HEX_RE = re.compile(r"\b[0-9a-f]{16,64}\b", re.IGNORECASE)
_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "your",
        "you",
        "are",
        "was",
        "have",
        "has",
        "not",
        "but",
        "jag",
        "du",
        "det",
        "den",
        "att",
        "och",
        "för",
        "med",
        "som",
        "en",
        "ett",
        "på",
        "av",
        "till",
        "om",
        "vi",
        "ni",
        "är",
        "var",
        "kan",
        "ska",
        "vill",
        "när",
        "hur",
        "vad",
        "alla",
        "allt",
        "the",
        "then",
        "than",
        "into",
        "over",
        "just",
        "also",
    }
)

_RECALL_CACHE: dict[tuple[str, ...], tuple[dict[str, Any], ...]] = {}
_RECALL_CACHE_LOCK = threading.RLock()


class LongMemoryError(RuntimeError):
    pass


def _root(tree_root: Path | None = None) -> Path:
    env = os.environ.get("GG_LONG_MEMORY_ROOT", "").strip()
    if tree_root is not None:
        return Path(tree_root)
    if env:
        return Path(env)
    return TREE_ROOT


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compact(value: object, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _strip_secrets(text: str) -> str:
    cleaned = _HEX_RE.sub("", text)
    return " ".join(cleaned.split())


def tokens(text: str, *, limit: int = MAX_INDEX_TOKENS) -> tuple[str, ...]:
    found: list[str] = []
    seen: set[str] = set()
    for raw in _WORD_RE.findall(str(text or "").casefold()):
        if raw in _STOP or raw in seen or len(raw) < 3:
            continue
        seen.add(raw)
        found.append(raw)
        if len(found) >= limit:
            break
    return tuple(found)


def _empty_index() -> dict[str, Any]:
    return {
        "schema": INDEX_SCHEMA,
        "lessons": {},
        "posting": {},
        "order": [],
    }


@contextmanager
def _locked(root: Path):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = None
    try:
        handle = (root / LOCK_NAME).open("a+", encoding="utf-8")
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        if handle is not None:
            try:
                if fcntl is not None:
                    fcntl.flock(handle, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                handle.close()
            except OSError:
                pass


def _index_path(root: Path) -> Path:
    return root / INDEX_NAME


def _working_path(root: Path) -> Path:
    return root / WORKING_NAME


def _read_index(root: Path) -> dict[str, Any]:
    path = _index_path(root)
    if not path.is_file():
        return _empty_index()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return _empty_index()
    if not isinstance(payload, dict):
        return _empty_index()
    lessons = payload.get("lessons")
    posting = payload.get("posting")
    order = payload.get("order")
    if not isinstance(lessons, dict):
        lessons = {}
    if not isinstance(posting, dict):
        posting = {}
    if not isinstance(order, list):
        order = []
    return {
        "schema": INDEX_SCHEMA,
        "lessons": lessons,
        "posting": posting,
        "order": [item for item in order if isinstance(item, str)],
    }


def _write_index(root: Path, payload: dict[str, Any]) -> None:
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    body = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8"
    )
    fd, temporary_name = tempfile.mkstemp(
        prefix=".memory-index.",
        dir=str(root),
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_replace(temporary, _index_path(root))
        try:
            os.chmod(_index_path(root), 0o600)
        except OSError:
            pass
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _index_revision(index: dict[str, Any]) -> str:
    """Content identity also observes older writers that have no revision counter."""
    return _sha(json.dumps(index, ensure_ascii=True, sort_keys=True, separators=(",", ":")))


def _lesson_id(kind: str, statement: str) -> str:
    return _sha("kind=" + kind + "\n" + statement)[:32]


def _trim_index(index: dict[str, Any]) -> None:
    order = list(index.get("order") or [])
    lessons = index.get("lessons") or {}
    if len(order) <= MAX_LESSONS:
        return
    # Structured subjects include tombstones and committed history. Capacity
    # must never silently forget deletion and revive an older value.
    removable = [identity for identity in order
                 if (lessons.get(identity) or {}).get("state_schema") != STATE_SCHEMA]
    drop = removable[:len(order) - MAX_LESSONS]
    keep = set(order) - set(drop)
    index["order"] = [identity for identity in order if identity in keep]
    for lesson_id in drop:
        lessons.pop(lesson_id, None)
    posting = index.get("posting") or {}
    for token, ids in list(posting.items()):
        if not isinstance(ids, list):
            posting.pop(token, None)
            continue
        trimmed = [item for item in ids if item in keep][-MAX_POSTING:]
        if trimmed:
            posting[token] = trimmed
        else:
            posting.pop(token, None)


def _cache_clear() -> None:
    with _RECALL_CACHE_LOCK:
        _RECALL_CACHE.clear()


def _source_reference(root: Path, lesson_id: str, row: dict[str, Any]) -> dict[str, str]:
    if row.get("state_schema") == STATE_SCHEMA:
        return _state_view(root, lesson_id, row)
    reference = {
        "fact_id": "", "source_revision": "", "source_scope": "UNKNOWN",
        "source_revision_kind": "UNAVAILABLE", "source_reference": "LEGACY_INDEX_ONLY",
    }
    fact_id = str(row.get("fact_id") or "")
    if re.fullmatch(r"fact-[0-9a-f]{64}", fact_id) is None:
        return reference
    reference["source_reference"] = "BROKEN_FACT_REFERENCE"
    try:
        fact = FactStore(root).get(fact_id)
        kind = str(row.get("kind") or "episodic")
        if (fact.fact_id != fact_id or fact.source_kind != "LONG_MEMORY"
                or fact.scope != "WORKSPACE_SHARED"
                or fact.key != "gg.memory." + kind + "." + lesson_id
                or not isinstance(fact.value, dict)
                or fact.value.get("statement") != row.get("statement")
                or fact.source_sha256 != row.get("query_sha256")):
            return reference
        reference.update(
            fact_id=fact_id, source_revision=fact_id, source_scope=fact.scope,
            source_revision_kind="FACT_CONTENT", source_reference="LATEST_CAPTURE",
        )
    except (FactStoreError, OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return reference


def _subject(subject_key: str) -> tuple[str, str]:
    if not isinstance(subject_key, str) or not subject_key.strip() or len(subject_key) > 160:
        raise LongMemoryError("SUBJECT_INVALID")
    label = subject_key.strip()
    if any(ord(character) < 32 for character in label) or _SECRET_RE.search(label):
        raise LongMemoryError("SECRET_BLOCKED")
    canonical = unicodedata.normalize("NFC", " ".join(label.split())).casefold()
    return canonical, "subject-" + _sha(canonical)[:32]


def _evidence(source_text: str, source_id: str, line_start: int = 1,
              line_end: int | None = None, quote: str | None = None) -> dict[str, Any]:
    if (not isinstance(source_text, str) or not source_text or len(source_text) > MAX_SOURCE_CHARS
            or not isinstance(source_id, str) or not source_id or len(source_id) > 240):
        raise LongMemoryError("SOURCE_LIMIT_OR_MISSING")
    if _SECRET_RE.search(source_text) or _SECRET_RE.search(source_id):
        raise LongMemoryError("SECRET_BLOCKED")
    if "\x00" in source_text or any(ord(character) < 32 for character in source_id):
        raise LongMemoryError("SOURCE_INVALID")
    lines = source_text.splitlines(keepends=True)
    end = len(lines) if line_end is None else line_end
    if (len(lines) > MAX_SOURCE_LINES or type(line_start) is not int or type(end) is not int
            or not 1 <= line_start <= end <= len(lines)):
        raise LongMemoryError("SOURCE_LINES_INVALID")
    selected = "".join(lines[line_start - 1:end])
    if quote is not None and quote != selected:
        raise LongMemoryError("SOURCE_QUOTE_MISMATCH")
    return {
        "source_id": source_id, "source_revision": _sha(source_text), "scope": "WORKSPACE_SHARED",
        "line_start": line_start, "line_end": end, "quote": selected, "source_text": source_text,
        "verification": "STORED_CONTENT_MATCH", "origin_verification": "DECLARED_ONLY",
    }


def _state_fact(root: Path, identity: str, fact_id: str) -> Fact | None:
    if not isinstance(fact_id, str) or re.fullmatch(r"fact-[0-9a-f]{64}", fact_id) is None:
        return None
    try:
        fact = FactStore(root).get(fact_id)
        value = fact.value
        if (fact.fact_id != fact_id or fact.key != "gg.memory.subject." + identity
                or fact.scope != "WORKSPACE_SHARED" or fact.source_kind != "LONG_MEMORY_STATE"
                or not isinstance(value, dict) or value.get("schema") != STATE_SCHEMA
                or _subject(value.get("subject_key"))[1] != identity):
            return None
        if (not isinstance(value.get("statement"), str) or len(value["statement"]) > MAX_STATEMENT
                or value.get("assertion") not in {"VALUE", "POSSIBLE_CHANGE", "CONTRADICTION", "TOMBSTONE"}
                or value.get("operation") not in {"ADD", "UPDATE", "DELETE"}
                or (value["assertion"] == "TOMBSTONE") != (value["operation"] == "DELETE")):
            return None
        source = value.get("source") or {}
        verified = _evidence(source.get("source_text"), source.get("source_id"),
                             source.get("line_start"), source.get("line_end"), source.get("quote"))
        if source != verified or fact.source_sha256 != verified["source_revision"] or fact.source_id != verified["source_id"]:
            return None
        if _SECRET_RE.search(str(value.get("statement") or "")):
            return None
        return fact
    except (FactStoreError, OSError, ValueError, TypeError, KeyError, RecursionError, LongMemoryError):
        return None


def _source_fields(fact: Fact | None) -> dict[str, Any]:
    if fact is None:
        return {"fact_id": "", "source_revision": "", "source_scope": "UNKNOWN",
                "source_revision_kind": "UNAVAILABLE", "source_reference": "BROKEN_FACT_REFERENCE"}
    source = fact.value["source"]
    return {
        "fact_id": fact.fact_id, "source_revision": source["source_revision"],
        "source_scope": fact.scope, "source_revision_kind": "STORED_SOURCE_CONTENT",
        "source_reference": "STORED_CONTENT_MATCH", "source_id": source["source_id"],
        "source_line_start": source["line_start"], "source_line_end": source["line_end"],
        "source_quote": source["quote"], "origin_verification": "DECLARED_ONLY",
    }


def _state_view(root: Path, identity: str, row: dict[str, Any]) -> dict[str, Any]:
    heads = [_state_fact(root, identity, ref) for ref in list(row.get("heads") or [])[:MAX_STATE_BRANCHES]]
    pending = [_state_fact(root, identity, ref) for ref in list(row.get("pending") or [])[:MAX_STATE_BRANCHES]]
    latest = _state_fact(root, identity, str(row.get("fact_id") or ""))
    clear = _state_fact(root, identity, str(row.get("last_clear") or ""))
    broken = (latest is None or any(fact is None for fact in heads + pending)
              or any(fact is not None and fact.value["assertion"] != "VALUE" for fact in heads)
              or any(fact is not None and fact.value["assertion"] not in {"POSSIBLE_CHANGE", "CONTRADICTION"} for fact in pending))
    inactive = row.get("deleted") is True
    state_status = "INACTIVE" if inactive and not broken else "STATE?" if broken or pending or len(heads) != 1 else "CURRENT"
    chosen = heads[0] if state_status == "CURRENT" else clear
    statement = str(chosen.value.get("statement") or "") if chosen else ""
    uncertain = [fact for fact in pending + heads if fact is not None and (chosen is None or fact.fact_id != chosen.fact_id)]
    reasons = []
    if broken:
        reasons.append("SOURCE_UNAVAILABLE")
    if pending:
        reasons.append("LATER_UNCERTAIN_EVIDENCE")
    if len(heads) > 1:
        reasons.append("CONFLICTING_HEADS")
    source = _source_fields(latest)
    return {
        **source, "state_status": state_status, "subject_key": str(row.get("subject_key") or ""),
        "subject_label": str(row.get("subject_label") or row.get("subject_key") or ""),
        "statement": statement, "last_clear_statement": str(clear.value.get("statement") or "") if clear else "",
        "last_clear_evidence": _source_fields(clear),
        "state_reason": ",".join(reasons),
        "uncertain_evidence": [{"statement": fact.value.get("statement", ""), **_source_fields(fact)} for fact in uncertain],
        "support_basis": "DISTINCT_STORED_EVIDENCE", "model_scope": "EXPLICIT_SUBJECT_STATE_WITH_LEXICAL_RETRIEVAL",
        "uncertainty": "DECLARED_ORIGIN_NOT_EXTERNALLY_VERIFIED" if state_status == "CURRENT" else "STATE_UNRESOLVED" if state_status == "STATE?" else "INACTIVE",
    }


def _state_result(status: str, operation: str, canonical: str, revision: str,
                  root: Path, identity: str, row: dict[str, Any] | None, **extra) -> dict[str, Any]:
    view = _state_view(root, identity, row) if row else {"state_status": "ABSENT", "statement": ""}
    refs = list((row or {}).get("heads") or []) + list((row or {}).get("pending") or [])
    if row and row.get("fact_id") not in refs:
        refs.append(row["fact_id"])
    return {"schema": STATE_SCHEMA, "status": status, "operation": operation, "subject_key": canonical,
            "index_revision": revision, "state": view, "action_authority": ACTION_AUTHORITY,
            "promotion_authority": PROMOTION_AUTHORITY, "network": NETWORK, "affected_facts": refs,
            "heads": list((row or {}).get("heads") or []), "pending": list((row or {}).get("pending") or []), **extra}


def maintain(action: str, subject_key: str, *, statement: str = "", source_text: str = "",
             source_id: str = "local:remember", line_start: int = 1, line_end: int | None = None,
             quote: str | None = None, assertion: str = "VALUE", targets: list[str] | None = None,
             expected_index_revision: str | None = None, tree_root: Path | None = None,
             motor: str = "SHARED", display_label: str | None = None) -> dict[str, Any]:
    """Explicit memory maintenance; source origins are declared, never externally verified."""
    operation = str(action or "").upper()
    try:
        canonical, identity = _subject(subject_key)
        label = subject_key.strip() if display_label is None else display_label
        if not isinstance(label, str) or len(label) > 160 or _SECRET_RE.search(label):
            raise LongMemoryError("LABEL_INVALID")
        if operation not in {"ADD", "UPDATE", "DELETE", "NOOP"}:
            raise LongMemoryError("OPERATION_INVALID")
        if assertion not in {"VALUE", "POSSIBLE_CHANGE", "CONTRADICTION"}:
            raise LongMemoryError("ASSERTION_INVALID")
        if (not isinstance(statement, str) or len(statement) > MAX_STATEMENT
                or _SECRET_RE.search(statement)):
            raise LongMemoryError("SECRET_BLOCKED_OR_STATEMENT_LIMIT")
        if operation in {"ADD", "UPDATE"} and not statement.strip():
            raise LongMemoryError("STATEMENT_REQUIRED")
        if operation == "UPDATE" and assertion != "VALUE":
            raise LongMemoryError("UPDATE_REQUIRES_DEFINITE_VALUE")
        if targets is not None and (not isinstance(targets, list) or any(not isinstance(ref, str) for ref in targets)):
            raise LongMemoryError("TARGETS_INVALID")
        if _SECRET_RE.search(source_text) or _SECRET_RE.search(source_id):
            raise LongMemoryError("SECRET_BLOCKED")
        source = _evidence(source_text, source_id, line_start, line_end, quote) if operation != "NOOP" else None
    except (LongMemoryError, UnicodeError, TypeError) as error:
        return {"schema": STATE_SCHEMA, "status": "REJECTED", "reason": str(error), "action_authority": ACTION_AUTHORITY}
    root = _root(tree_root)
    with _locked(root):
        index = _read_index(root)
        revision = _index_revision(index)
        row = index["lessons"].get(identity)
        if expected_index_revision is not None and revision != expected_index_revision:
            return _state_result("CONFLICT", operation, canonical, revision, root, identity, row, reason="INDEX_CHANGED")
        if targets is not None and (not isinstance(targets, list) or set(targets) != set((row or {}).get("heads") or [])):
            return _state_result("CONFLICT", operation, canonical, revision, root, identity, row, reason="HEAD_CHANGED")
        if operation == "NOOP" or operation == "DELETE" and (row is None or row.get("deleted") is True):
            return _state_result("NOOP", "NOOP", canonical, revision, root, identity, row, reason="UNCHANGED")
        if operation == "UPDATE" and (row is None or row.get("deleted") is True):
            return _state_result("REJECTED", operation, canonical, revision, root, identity, row, reason="ACTIVE_SUBJECT_REQUIRED")
        if row is None and sum(value.get("state_schema") == STATE_SCHEMA for value in index["lessons"].values() if isinstance(value, dict)) >= MAX_STATE_SUBJECTS:
            return _state_result("REJECTED", operation, canonical, revision, root, identity, row, reason="SUBJECT_CAPACITY")
        history = list((row or {}).get("history") or [])
        heads = list((row or {}).get("heads") or [])
        pending = list((row or {}).get("pending") or [])
        evidence_key = _sha(json.dumps(source, ensure_ascii=True, sort_keys=True))
        signature = _sha(json.dumps([operation, assertion, statement, evidence_key], ensure_ascii=True))
        if row and row.get("last_operation") == signature:
            return _state_result("NOOP", "NOOP", canonical, revision, root, identity, row, reason="IDENTICAL_EVIDENCE")
        active_facts = [_state_fact(root, identity, ref) for ref in heads + pending]
        if any(fact is None for fact in active_facts):
            return _state_result("REJECTED", operation, canonical, revision, root, identity, row, reason="CURRENT_SOURCE_UNAVAILABLE")
        same = [fact.fact_id for fact in active_facts[:len(heads)] if fact.value.get("statement") == statement]
        if operation == "ADD" and assertion in {"POSSIBLE_CHANGE", "CONTRADICTION"} and any(
            fact.value.get("assertion") == assertion and fact.value.get("statement") == statement
            and fact.value.get("source") == source for fact in active_facts[len(heads):]
        ):
            return _state_result("NOOP", "NOOP", canonical, revision, root, identity, row, reason="IDENTICAL_EVIDENCE")
        if assertion == "VALUE" and (operation == "ADD" or operation == "UPDATE" and len(heads) == 1 and not pending) and any(
            fact.value.get("source") == source and fact.value.get("statement") == statement for fact in active_facts[:len(heads)]
        ):
            return _state_result("NOOP", "NOOP", canonical, revision, root, identity, row, reason="IDENTICAL_EVIDENCE")
        if len(history) >= MAX_STATE_HISTORY:
            return _state_result("REJECTED", operation, canonical, revision, root, identity, row, reason="HISTORY_CAPACITY_NO_HISTORY_DROPPED")
        supersedes = heads + pending if operation in {"UPDATE", "DELETE"} else same if assertion == "VALUE" else []
        previous = list(heads)
        fact = Fact(
            key="gg.memory.subject." + identity,
            value={"schema": STATE_SCHEMA, "subject_key": canonical, "statement": statement,
                   "assertion": "TOMBSTONE" if operation == "DELETE" else assertion,
                   "operation": operation, "source": source, "previous_heads": previous},
            epistemic_class="OBSERVED_CONTENT_BOUND", source_kind="LONG_MEMORY_STATE",
            source_id=source["source_id"], source_sha256=source["source_revision"], scope="WORKSPACE_SHARED",
            freshness="CONTENT_BOUND", supersedes=tuple(supersedes),
        )
        fact_id = fact.fact_id
        if operation == "DELETE":
            new_heads, new_pending = [], []
        elif operation == "UPDATE":
            new_heads, new_pending = [fact_id], []
        elif assertion == "VALUE":
            new_heads, new_pending = [ref for ref in heads if ref not in same] + [fact_id], pending
        else:
            new_heads, new_pending = heads, pending + [fact_id]
        if len(new_heads) > MAX_STATE_BRANCHES or len(new_pending) > MAX_STATE_BRANCHES:
            return _state_result("REJECTED", operation, canonical, revision, root, identity, row, reason="BRANCH_CAPACITY")
        evidence = list((row or {}).get("evidence") or [])
        if evidence_key not in evidence:
            evidence.append(evidence_key)
        resolved = operation != "DELETE" and len(new_heads) == 1 and not new_pending
        last_clear = new_heads[0] if resolved else str((row or {}).get("last_clear") or "")
        visible = statement if resolved else str((row or {}).get("statement") or statement)
        active_by_id = {fact.fact_id: fact for fact in active_facts if fact is not None}
        # Reserve features for every active state version before the subject.
        # The matcher's independent cap still reports feature truncation; a
        # long subject must not consume all slots before a later uncertainty.
        search_groups = [list(tokens(statement if ref == fact_id else str(active_by_id[ref].value.get("statement") or "")))
                         for ref in new_pending + new_heads]
        search_groups.append(list(tokens(canonical + " " + label)))
        state_tokens = []
        for position in range(MAX_INDEX_TOKENS):
            for group in search_groups:
                if position < len(group) and group[position] not in state_tokens:
                    state_tokens.append(group[position])
        new_row = {
            "state_schema": STATE_SCHEMA, "subject_key": canonical, "subject_label": label,
            "kind": "semantic", "statement": visible, "motor": motor if motor in MOTORS else "SHARED",
            "support": len(evidence), "query_sha256": source["source_revision"], "fact_id": fact_id,
            "heads": new_heads, "pending": new_pending, "history": history + [fact_id],
            "last_clear": last_clear, "deleted": operation == "DELETE", "evidence": evidence,
            "last_operation": signature, "tokens": state_tokens, "source_id": source["source_id"],
        }
        index["lessons"][identity] = new_row
        index["order"] = [item for item in index["order"] if item != identity] + [identity]
        for token, refs in list(index["posting"].items()):
            if isinstance(refs, list):
                index["posting"][token] = [ref for ref in refs if ref != identity]
        if not new_row["deleted"]:
            for token in new_row["tokens"]:
                refs = index["posting"].get(token) or []
                index["posting"][token] = (refs + [identity])[-MAX_POSTING:]
        _trim_index(index)
        published_revision = _index_revision(index)
        try:
            FactStore(root).append(fact)
            _write_index(root, index)
        except (OSError, FactStoreError):
            if _index_revision(_read_index(root)) != published_revision:
                return _state_result("ERROR", operation, canonical, revision, root, identity, row, reason="PUBLICATION_FAILED")
            warning = "PUBLISHED_AFTER_IO_WARNING"
        else:
            warning = ""
        result = _state_result("COMMITTED", "MERGE" if operation == "ADD" and same and assertion == "VALUE" else operation,
                               canonical, published_revision, root, identity, new_row,
                               previous_heads=previous, affected_facts=[fact_id], warning=warning)
    _cache_clear()
    return result


def subject_state(subject_key: str, *, history: bool = False, tree_root: Path | None = None) -> dict[str, Any]:
    canonical, identity = _subject(subject_key)
    root = _root(tree_root)
    with _locked(root):
        index = _read_index(root)
        row = index["lessons"].get(identity)
        result = _state_result("OBSERVED", "READ", canonical, _index_revision(index), root, identity, row)
        if history:
            result["history"] = []
            for ref in list((row or {}).get("history") or [])[:MAX_STATE_HISTORY]:
                fact = _state_fact(root, identity, ref)
                result["history"].append({"available": fact is not None, "operation": fact.value.get("operation") if fact else "UNKNOWN",
                                          "statement": fact.value.get("statement", "") if fact else "",
                                          "supersedes": list(fact.supersedes) if fact else [], **_source_fields(fact)})
            result["history_complete"] = all(entry["available"] for entry in result["history"])
            result["history_truncated"] = len((row or {}).get("history") or []) > MAX_STATE_HISTORY
        return result


def subjects(*, tree_root: Path | None = None) -> list[dict[str, str]]:
    root = _root(tree_root)
    with _locked(root):
        index = _read_index(root)
        return [{"subject_key": row["subject_key"], "subject_label": str(row.get("subject_label") or row["subject_key"]),
                 "state_status": _state_view(root, identity, row)["state_status"]}
                for identity, row in index["lessons"].items() if isinstance(row, dict) and row.get("state_schema") == STATE_SCHEMA]


def capture(
    query: str,
    *,
    motor: str = "SHARED",
    kind: str = "episodic",
    note: str = "",
    outcome: str = "",
    tree_root: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Append one compact lesson. Same statement is an identity hit, not a dump."""
    text = _strip_secrets(_compact(query, MAX_QUERY))
    kind_value = str(kind or "episodic").strip().lower()
    motor_value = str(motor or "SHARED").strip().upper() or "SHARED"
    if kind_value not in KINDS:
        return {
            "schema": SCHEMA,
            "status": "SKIPPED",
            "reason": "KIND_INVALID",
            "action_authority": ACTION_AUTHORITY,
        }
    if motor_value not in MOTORS:
        motor_value = "SHARED"
    if _SECRET_RE.search(text):
        return {
            "schema": SCHEMA,
            "status": "SKIPPED",
            "reason": "SECRET_BLOCKED",
            "action_authority": ACTION_AUTHORITY,
        }
    if not force and (len(text) < MIN_QUERY or text in SKIP_QUERIES):
        return {
            "schema": SCHEMA,
            "status": "SKIPPED",
            "reason": "QUERY_NOT_STORED",
            "action_authority": ACTION_AUTHORITY,
        }

    note_text = _strip_secrets(_compact(note, MAX_NOTE))
    outcome_text = _compact(outcome, 32)
    if _SECRET_RE.search(note_text) or _SECRET_RE.search(outcome_text):
        return {
            "schema": SCHEMA,
            "status": "SKIPPED",
            "reason": "SECRET_BLOCKED",
            "action_authority": ACTION_AUTHORITY,
        }
    statement = _compact(
        note_text or text,
        MAX_STATEMENT,
    )
    if not statement:
        return {
            "schema": SCHEMA,
            "status": "SKIPPED",
            "reason": "STATEMENT_EMPTY",
            "action_authority": ACTION_AUTHORITY,
        }

    root = _root(tree_root)
    lesson_id = _lesson_id(kind_value, statement)
    query_sha = _sha(text)
    indexed = tokens(text + " " + statement)
    fact_id = ""
    store = FactStore(root)
    fact = Fact(
        key="gg.memory." + kind_value + "." + lesson_id,
        value={
            "kind": kind_value,
            "motor": motor_value,
            "statement": statement,
            "query": text,
            "outcome": outcome_text,
            "schema": SCHEMA,
        },
        epistemic_class="OBSERVED_CONTENT_BOUND",
        source_kind="LONG_MEMORY",
        source_id="memory:" + kind_value,
        source_sha256=query_sha,
        scope="WORKSPACE_SHARED",
        freshness="CONTENT_BOUND",
    )
    with _locked(root):
        # Serialize source append and index publication for both memory motors,
        # including identical simultaneous captures of the same fact identity.
        try:
            fact_id = store.append(fact)
        except FactStoreError:
            fact_id = ""
        index = _read_index(root)
        lessons = index["lessons"]
        existing = lessons.get(lesson_id)
        if isinstance(existing, dict):
            support = int(existing.get("support") or 1) + 1
            motors = existing.get("motors")
            if not isinstance(motors, list):
                motors = [str(existing.get("motor") or motor_value)]
            if motor_value not in motors:
                motors.append(motor_value)
            existing["support"] = support
            existing["motors"] = motors[-4:]
            existing["query_sha256"] = query_sha
            existing["kind"] = kind_value
            existing["statement"] = statement
            hit = "IDENTITY"
        else:
            support = 1
            lessons[lesson_id] = {
                "kind": kind_value,
                "statement": statement,
                "motor": motor_value,
                "motors": [motor_value],
                "support": 1,
                "query_sha256": query_sha,
                "tokens": list(indexed),
            }
            hit = "NEW"
        # The FactStore remains append-only. This identifies the latest capture;
        # support is the existing cumulative count, not a unique-evidence count.
        lessons[lesson_id]["fact_id"] = fact_id
        order = [item for item in index["order"] if item != lesson_id]
        order.append(lesson_id)
        index["order"] = order
        posting = index["posting"]
        for token in indexed:
            ids = posting.get(token)
            if not isinstance(ids, list):
                ids = []
            ids = [item for item in ids if item != lesson_id]
            ids.append(lesson_id)
            posting[token] = ids[-MAX_POSTING:]
        _trim_index(index)
        _write_index(root, index)
        index_revision = _index_revision(index)
    _cache_clear()
    return {
        "schema": SCHEMA,
        "status": "RECORDED",
        "lesson_id": lesson_id,
        "kind": kind_value,
        "motor": motor_value,
        "hit": hit,
        "support": support,
        "fact_id": fact_id,
        "index_revision": index_revision,
        "source_scope": "WORKSPACE_SHARED",
        "tokens": list(indexed),
        "action_authority": ACTION_AUTHORITY,
        "promotion_authority": PROMOTION_AUTHORITY,
        "canonical_policy_change": CANONICAL_POLICY_CHANGE,
        "model_inference": MODEL_INFERENCE,
        "network": NETWORK,
    }


def recall(
    query: str,
    *,
    limit: int = MAX_RECALL,
    tree_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return bounded lexical hits from one current, shared index snapshot.

    An index revision binds support and provenance to the observed snapshot.
    Lexical matching is incomplete for paraphrases; an empty list is not proof
    that no relevant or contradictory memory exists.
    """
    text = _strip_secrets(_compact(query, MAX_QUERY))
    try:
        cap = max(1, min(int(limit), MAX_RECALL))
    except (TypeError, ValueError):
        cap = MAX_RECALL
    from backend import long_memory_matching as matching

    query_sha = _sha(text)
    root = _root(tree_root)
    root_key = os.path.normcase(str(root.resolve()))
    # Observe the shared revision under the existing cross-process lock before
    # accepting hits or zero hits cached by this already running process.
    with _locked(root):
        index = _read_index(root)
        revision = _index_revision(index)
        cache_key = (root_key, revision, query_sha, matching.MATCHER_REVISION)
        with _RECALL_CACHE_LOCK:
            cached = _RECALL_CACHE.get(cache_key)
        if cached is not None:
            # The index can remain unchanged while a referenced object is
            # damaged or removed. Recheck only the bounded returned sources,
            # outside the local cache lock and without lexical rescoring.
            lessons = index.get("lessons") or {}
            return [deepcopy(dict(item, **_source_reference(
                root, str(item["lesson_id"]), lessons.get(item["lesson_id"]) or {},
            ))) for item in cached[:cap]]

    wanted = tokens(text)
    lessons = index.get("lessons") or {}
    posting = index.get("posting") or {}
    scores: dict[str, int] = {}
    for token in wanted:
        ids = posting.get(token)
        if not isinstance(ids, list):
            continue
        for lesson_id in ids:
            row = lessons.get(lesson_id)
            if not isinstance(row, dict):
                continue
            support = int(row.get("support") or 1)
            scores[lesson_id] = scores.get(lesson_id, 0) + support
            if str(row.get("query_sha256") or "") == query_sha:
                scores[lesson_id] += 8

    candidates = []
    for lesson_id, row in lessons.items():
        if not isinstance(row, dict) or row.get("state_schema") == STATE_SCHEMA and row.get("deleted") is True:
            continue
        statement = _compact(row.get("statement") or "", MAX_STATEMENT)
        if not statement:
            continue
        candidates.append({
            "lesson_id": lesson_id, "kind": str(row.get("kind") or "episodic"),
            "statement": statement, "tokens": list(row.get("tokens") or []),
            "support": int(row.get("support") or 1), "score": scores.get(lesson_id, 0),
            "motor": str(row.get("motor") or "SHARED"), "source_id": str(row.get("source_id") or ""),
            "source_scope": "WORKSPACE_SHARED",
        })
    selected = matching.select(text, candidates, limit=MAX_RECALL)
    hits = []
    for candidate in selected["hits"]:
        lesson_id = candidate["lesson_id"]
        hits.append({**candidate, "index_revision": revision,
                     "model_scope": "BOUNDED_LEXICAL_MATCHING",
                     "uncertainty": "PARAPHRASES_AND_CURRENT_STATE_UNASSESSED",
                     "matching_metadata": selected["metadata"],
                     **_source_reference(root, lesson_id, lessons[lesson_id])})
    with _RECALL_CACHE_LOCK:
        _RECALL_CACHE[cache_key] = tuple(hits)
        if len(_RECALL_CACHE) > 64:
            oldest = next(iter(_RECALL_CACHE))
            _RECALL_CACHE.pop(oldest, None)
    return deepcopy(hits[:cap])


def describe_hit(hit: dict[str, Any]) -> str:
    """Whole state package for both prompt paths; never display internal fact IDs."""
    if "state_status" not in hit:
        return str(hit.get("statement") or "")
    status = hit["state_status"]
    text = status + " " + str(hit.get("subject_label") or hit.get("subject_key") or "") + ": " + str(hit.get("statement") or "")
    if status == "STATE?":
        text += "; last clear value: " + str(hit.get("last_clear_statement") or "UNKNOWN")
        text += "; reason: " + str(hit.get("state_reason") or "UNRESOLVED")
    evidence = [hit.get("last_clear_evidence") or {}] if status == "STATE?" else [hit]
    evidence += list(hit.get("uncertain_evidence") or []) if status == "STATE?" else []
    displayed_sources = 0
    for source in evidence:
        if source.get("source_reference") == "STORED_CONTENT_MATCH":
            displayed_sources += 1
            text += "; stored source " + str(source.get("source_id") or "")
            text += " lines " + str(source.get("source_line_start")) + "-" + str(source.get("source_line_end"))
            text += ": " + json.dumps(source.get("source_quote") or "", ensure_ascii=False)
    return text + ("; source origin declared, displayed stored quotes checked locally" if displayed_sources
                   else "; stored source unavailable, source origin unverified")


def density(*, tree_root: Path | None = None, read_only: bool = False) -> float:
    """0..1 working-set fill; optional passive read never creates a lock/root.

    The writer atomically replaces the index, so one passive file read
    observes a complete old/new index. Default callers retain locking.
    """
    if type(read_only) is not bool:
        raise ValueError("MEMORY_READ_ONLY_FLAG_INVALID")
    root = _root(tree_root)
    if read_only:
        index = _read_index(root)
    else:
        with _locked(root):
            index = _read_index(root)
    count = len(index.get("order") or [])
    if count <= 0:
        return 0.0
    return round(min(1.0, count / 64.0), 4)


def consolidate(*, tree_root: Path | None = None) -> dict[str, Any]:
    """Sleep-time merge: rebuild the bounded WORKING.md from highest-support lessons."""
    root = _root(tree_root)
    with _locked(root):
        index = _read_index(root)
        lessons = index.get("lessons") or {}
        order = list(index.get("order") or [])
        ranked = sorted(
            (
                (
                    int((lessons.get(lesson_id) or {}).get("support") or 0),
                    position,
                    lesson_id,
                )
                for position, lesson_id in enumerate(order)
                if isinstance(lessons.get(lesson_id), dict)
            ),
            key=lambda item: (-item[0], -item[1]),
        )
        lines = [
            "# GG long memory",
            "schema=" + SCHEMA,
            "motor=SHARED",
            "retrieval=LASER_IDENTITY",
            "",
        ]
        kept = 0
        for _support, _position, lesson_id in ranked:
            row = lessons.get(lesson_id) or {}
            if row.get("state_schema") == STATE_SCHEMA and row.get("deleted") is True:
                continue
            statement = _compact(row.get("statement") or "", MAX_STATEMENT)
            kind_value = str(row.get("kind") or "episodic")
            if not statement:
                continue
            if row.get("state_schema") == STATE_SCHEMA:
                statement = describe_hit(_state_view(root, lesson_id, row))
            lines.append("- [" + kind_value + "] " + statement)
            kept += 1
            if kept >= MAX_WORKING_LINES:
                break
        body = "\n".join(lines) + "\n"
        target = _working_path(root)
        # Readers keep the previous complete overview until the new one is
        # fully written and synced. The index/facts remain the retry source,
        # including after a process exit leaves an unfinished sibling behind.
        descriptor, temporary_name = tempfile.mkstemp(prefix=".working-", dir=root)
        temporary = Path(temporary_name)
        try:
            remaining = memoryview(body.encode("utf-8"))
            while remaining:
                written = os.write(descriptor, remaining)
                if written <= 0:
                    raise OSError("Incomplete memory overview write")
                remaining = remaining[written:]
            os.fsync(descriptor)
            os.close(descriptor)
            descriptor = None
            atomic_replace(temporary, target)
        finally:
            try:
                if descriptor is not None:
                    os.close(descriptor)
            finally:
                try:
                    temporary.unlink()
                except FileNotFoundError:
                    pass
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        working_sha = _sha(body)
    _cache_clear()
    return {
        "schema": SCHEMA,
        "status": "CONSOLIDATED",
        "lessons": kept,
        "working_sha256": working_sha,
        "path": str(target),
        "action_authority": ACTION_AUTHORITY,
        "promotion_authority": PROMOTION_AUTHORITY,
        "canonical_policy_change": CANONICAL_POLICY_CHANGE,
    }


def render(
    query: str,
    *,
    budget: int = 900,
    tree_root: Path | None = None,
) -> str:
    """Bounded prompt block. Empty when nothing matches — never a transcript dump."""
    try:
        cap = max(0, int(budget))
    except (TypeError, ValueError):
        cap = 900
    if cap < 80:
        return ""
    hits = recall(query, tree_root=tree_root)
    if not hits:
        empty = "[GG LONG MEMORY]\nmodel_scope=BOUNDED_LEXICAL_MATCHING\nhits=0\nuncertainty=NO_LEXICAL_HIT_NOT_PROOF_OF_NO_MEMORY\n[/GG LONG MEMORY]"
        return empty if len(empty) <= cap else ""
    lines = [
        "[GG LONG MEMORY]",
        "schema=" + SCHEMA,
        "retrieval=LASER_IDENTITY",
        "model_scope=BOUNDED_LEXICAL_MATCHING",
        "uncertainty=PARAPHRASES_AND_CURRENT_STATE_UNASSESSED",
        "lessons=" + str(len(hits)),
    ]
    for hit in hits:
        lines.append(
            "- ["
            + str(hit.get("kind") or "episodic")
            + "] "
            + describe_hit(hit)
        )
    lines.append("[/GG LONG MEMORY]")
    text = "\n".join(lines)
    if len(text) <= cap:
        return text
    closing = "\n[/GG LONG MEMORY]"
    entries = lines[6:-1]
    selected: list[str] = []

    def bounded_block(rows: list[str]) -> str:
        return "\n".join(lines[:5] + [
            "lessons=" + str(len(rows)),
            "context_truncated=true",
            "omitted_lessons=" + str(len(entries) - len(rows)),
        ] + rows) + closing

    # A clipped negation or value can reverse the meaning of an observation.
    # Omit a whole entry and report the gap rather than shortening its text.
    for entry in entries:
        if len(bounded_block(selected + [entry])) > cap:
            break
        selected.append(entry)
    block = bounded_block(selected)
    return block if len(block) <= cap else ""
