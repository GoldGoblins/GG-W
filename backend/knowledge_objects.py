"""Read-only object catalog derived from the authored Knowledge scene library."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json
import re
import sqlite3
from threading import RLock
import unicodedata

from backend import compiled_focus, domain_merkle, knowledge_atlas, knowledge_scenes
from backend.platform_files import is_link


SCHEMA = "gg.knowledge-objects.v1"
DOMAIN = "knowledge.objects"
KINDS = frozenset({"TYPE", "INSTANCE", "PHENOMENON"})
MAX_ALIASES = 12
MAX_SEARCH_RESULTS = 40
MAX_MENTIONS = 12
_KEY = re.compile(r"[a-z][a-z0-9_-]{0,31}:[a-z0-9][a-z0-9._-]{0,79}")
_SCENE_FILE = re.compile(r"scene-[0-9a-f]{32}\.json")
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_FOCUS = compiled_focus.CompiledFocusCache(max_entries=32)
_FOCUS_LOCK = RLock()
_POLICY_REVISION = domain_merkle.digest_json({"schema": SCHEMA, "authority": "read-only"})
_COMPILER_REVISION = domain_merkle.digest_json({"schema": SCHEMA, "focus_version": 1})


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _words(value: str) -> str:
    return " ".join(_WORD.findall(_normalized(value)))


def _merkle_revision(scope: str, values: dict) -> str:
    leaves = tuple(domain_merkle.leaf(name, domain_merkle.digest_json(value))
                   for name, value in values.items())
    return domain_merkle.build_domain_root(DOMAIN, scope, leaves).root_sha256()


@lru_cache(maxsize=1)
def _builtins() -> dict:
    path = Path(__file__).resolve().parents[1] / "config" / "knowledge-objects.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA:
        raise ValueError("OBJECT_CATALOG_SCHEMA_INVALID")
    return {row["key"]: row for row in value["objects"]}


def _names(row: dict) -> set[str]:
    return {_normalized(name) for name in [row["label"], *row.get("aliases", [])]}


@lru_cache(maxsize=1)
def _builtin_aliases() -> dict:
    matches = defaultdict(set)
    for key, row in _builtins().items():
        for name in _names(row):
            matches[name].add(key)
    # The bare English/Swedish word also names many unrelated objects.
    return {name: next(iter(keys)) for name, keys in matches.items()
            if len(keys) == 1 and name != "cell"}


def hotspot_object(hotspot: dict) -> dict | None:
    """Validate explicit identity or recognize an exact curated built-in name."""
    if "object" not in hotspot:
        label = hotspot.get("label")
        key = _builtin_aliases().get(_normalized(label)) if isinstance(label, str) else None
        if key is None:
            return None
        row = _builtins()[key]
        return {field: row[field] for field in ("key", "kind", "label")}

    row = hotspot["object"]
    if not isinstance(row, dict):
        raise ValueError("OBJECT_IDENTITY_INVALID")
    key = row.get("key")
    kind = row.get("kind")
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise ValueError("OBJECT_KEY_INVALID")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("OBJECT_KIND_INVALID")
    if key in _builtins() and _builtins()[key]["kind"] != kind:
        raise ValueError("OBJECT_KIND_CONFLICT")
    label = knowledge_scenes._text(row.get("label"), 120)
    aliases = row.get("aliases", [])
    if not isinstance(aliases, list) or len(aliases) > MAX_ALIASES:
        raise ValueError("OBJECT_ALIASES_INVALID")
    names = {_normalized(label)}
    validated_aliases = []
    for alias in sorted((knowledge_scenes._text(value, 120) for value in aliases), key=str.casefold):
        name = _normalized(alias)
        if name not in names:
            validated_aliases.append(alias)
            names.add(name)
    result = {"key": key, "kind": kind, "label": label}
    if validated_aliases:
        result["aliases"] = validated_aliases
    return result


def _scene_stamp(folder: Path) -> tuple:
    stamp = []
    for path in sorted(folder.glob("scene-*.json"))[:knowledge_scenes.MAX_SCENES]:
        try:
            if _SCENE_FILE.fullmatch(path.name) and not is_link(path):
                stat = path.stat()
                if stat.st_size <= 1_000_000 and path.is_file():
                    stamp.append((path.name, stat.st_size, stat.st_mtime_ns, stat.st_ino))
        except OSError:
            continue
    return tuple(stamp)


def _scene_rows(folder: Path, stamp: tuple):
    for name, *_ in stamp:
        try:
            path = folder / name
            if is_link(path) or path.stat().st_size > 1_000_000:
                continue
            scene = json.loads(path.read_text(encoding="utf-8"))
            if scene.get("id") != path.stem or scene.get("schema") != knowledge_scenes.SCHEMA:
                continue
            title = knowledge_scenes._text(scene.get("title"), 160)
            hotspots = scene.get("hotspots")
            if not isinstance(hotspots, list):
                continue
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        whole = None
        if "object" in scene:
            try:
                whole = hotspot_object(scene)
            except ValueError:
                pass
        scene_citations = []
        for hotspot in hotspots[:knowledge_scenes.MAX_HOTSPOTS]:
            try:
                if not isinstance(hotspot, dict):
                    continue
                citations = _saved_citations(hotspot)
                scene_citations.extend(citations)
                row = hotspot_object(hotspot)
                if row is None:
                    continue
                part_id = hotspot.get("id")
                if not isinstance(part_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", part_id):
                    continue
                label = knowledge_scenes._text(hotspot.get("label"), 120)
                summary = knowledge_scenes._text(hotspot.get("summary"), 2000)
                location = {"scene_id": path.stem, "part_id": part_id, "title": title, "label": label}
                yield row, location, summary, citations, whole
            except (ValueError, TypeError):
                continue
        if whole is not None:
            timeline = scene.get("timeline")
            if isinstance(timeline, dict):
                scene_citations.extend(_saved_citations(timeline))
                indicators = timeline.get("indicators")
                if isinstance(indicators, list):
                    for indicator in indicators[:knowledge_scenes.MAX_HOTSPOTS]:
                        scene_citations.extend(_saved_citations(indicator))
            location = {"scene_id": path.stem, "part_id": "", "title": title, "label": whole["label"]}
            yield whole, location, None, scene_citations, None


def _saved_citations(record: dict) -> list[dict]:
    citations = record.get("citations") if isinstance(record, dict) else None
    return [value for value in citations[:8] if _citation_key(value)] if isinstance(citations, list) else []


def _citation_key(value: dict) -> tuple | None:
    if isinstance(value, dict) and type(value.get("page")) is int and 1 <= value["page"] <= 1000:
        fields = (value.get("source_id"), value.get("revision"), value.get("quote"))
        if all(isinstance(field, str) and field.strip() for field in fields):
            return fields[0], value["page"], fields[1], fields[2]
    return None


@lru_cache(maxsize=2)
def _catalog(folder: Path, stamp: tuple) -> tuple[dict, dict]:
    rows = {}
    for key, seed in _builtins().items():
        row = deepcopy(seed)
        row["occurrences"] = [(location, []) for location in row["occurrences"]]
        row["claims"] = {_normalized(row["summary"]): (row["summary"], {("reference",): row["reference"]})}
        rows[key] = row
    branches = []
    for identity, location, summary, citations, whole in _scene_rows(folder, stamp):
        key = identity["key"]
        row = rows.setdefault(key, {**identity, "claims": {}, "occurrences": [], "relations": []})
        if identity["kind"] != row["kind"]:
            continue
        row["aliases"] = sorted(_names(row) | _names(identity) | {_normalized(location["label"])})
        row["occurrences"].append((location, citations))
        if summary is not None and citations:
            _, references = row["claims"].setdefault(_normalized(summary), (summary, {}))
            for citation in citations:
                references.setdefault(_citation_key(citation), citation)
        if whole is not None and whole["key"] != key:
            branches.append((whole, key, location, citations))

    links = defaultdict(dict)
    for whole, key, location, citations in branches:
        if rows[whole["key"]]["kind"] != whole["kind"]:
            continue
        origin = location["scene_id"], location["part_id"]
        links[whole["key"], "HAS_PART", key][origin] = (location, citations)
        links[key, "PART_OF", whole["key"]][origin] = (location, citations)
    relation_index = defaultdict(dict)
    for (source, kind, target), occurrences in links.items():
        relation_index[source][kind, target] = list(occurrences.values())
    alias_keys = defaultdict(set)
    phrase_keys = defaultdict(set)
    for key, row in rows.items():
        for name in _names(row):
            alias_keys[name].add(key)
            phrase = _words(name)
            if phrase and phrase != "cell":
                phrase_keys[phrase].add(key)
    for key, row in rows.items():
        builtin_links = {(relation["kind"], relation["key"]) for relation in row["relations"]}
        local_links = relation_index[key]
        row["relations"] = [({"kind": kind, "key": target, "label": rows[target]["label"]},
                             local_links.get((kind, target), []), (kind, target) in builtin_links)
                            for kind, target in sorted(builtin_links | local_links.keys())]
        row["mention_names"] = sorted({phrase for name in _names(row) if (phrase := _words(name))
                                       and phrase_keys[phrase] == {key}})[:32]
        row["scene_revision"] = _merkle_revision(key, {
            "identity": {field: row.get(field) for field in ("key", "label", "kind", "reference")},
            "claims": [(text, sorted(references.items())) for text, references in row["claims"].values()],
            "occurrences": row["occurrences"], "relations": row["relations"],
            "mention_names": row["mention_names"],
        })
    return rows, alias_keys


def _lookup(root=None) -> tuple[dict, dict]:
    folder = knowledge_scenes._root(root).resolve() / "scenes"
    return _catalog(folder, _scene_stamp(folder))


def check_kind(identity: dict, *, root=None) -> None:
    existing = _lookup(root)[0].get(identity["key"])
    if existing is not None and existing["kind"] != identity["kind"]:
        raise ValueError("OBJECT_KIND_CONFLICT")


def search(query="", *, root=None) -> list[dict]:
    query = _normalized(query[:160]) if isinstance(query, str) else ""
    rows, _ = _lookup(root)
    if query in rows:
        row = rows[query]
        return [{field: row[field] for field in ("key", "label", "kind")}]
    matches = []
    for key, row in rows.items():
        names = {key, *_names(row)}
        if not query or any(query in name for name in names):
            rank = 0 if query in names else 1 if any(name.startswith(query) for name in names) else 2
            matches.append((rank, _normalized(row["label"]), key))
    return [{field: rows[key][field] for field in ("key", "label", "kind")}
            for _, _, key in sorted(matches)[:MAX_SEARCH_RESULTS]]


def _is_stale(citation: dict, db, pages: dict) -> bool:
    if "source_id" not in citation:
        return False
    if db is None:
        return True
    factory = db.row_factory
    try:
        db.row_factory = sqlite3.Row
        return knowledge_atlas._citation_impact(db, citation, pages)["stale"]
    finally:
        db.row_factory = factory



def _mentions(names: list[str], db) -> list[dict]:
    if db is None or not names:
        return []
    expression = " OR ".join('"' + term + '"' for term in names)
    matches = []
    for page in db.execute("""SELECT s.id,s.title,p.page,s.revision,p.text FROM page_fts
        JOIN pages p ON p.id=page_fts.rowid JOIN sources s ON s.id=p.source_id
        WHERE page_fts MATCH ? ORDER BY bm25(page_fts), s.id, p.page LIMIT 128""", (expression,)):
        words = " " + _words(page[4]) + " "
        matched = next((phrase for phrase in names if " " + phrase + " " in words), None)
        if matched:
            matches.append({"source_id": page[0], "title": page[1], "page": page[2],
                            "revision": page[3], "snippet": knowledge_atlas._excerpt(page[4], matched, 350)})
            if len(matches) == MAX_MENTIONS:
                break
    return matches


def _assemble(row: dict, db) -> dict:
    pages = {}

    def occurrence(location, citations):
        return {**location, "stale": any(_is_stale(citation, db, pages) for citation in citations)}

    claims = []
    for text, references in row["claims"].values():
        citations = [{**citation, "stale": _is_stale(citation, db, pages)}
                     for _, citation in sorted(references.items())]
        claims.append({"text": text, "citations": citations, "stale": all(c["stale"] for c in citations)})
    result = {field: row[field] for field in ("key", "label", "kind")}
    result["summary"] = next((claim["text"] for claim in claims if not claim["stale"]), "")
    if "reference" in row:
        result["reference"] = dict(row["reference"])
    result["claims"] = claims
    result["context_pending"] = any(v.get("status") == "CONTEXT_PENDING" for v in pages.values() if isinstance(v, dict))
    result["context_unverified"] = any(v.get("status") in {"CONTEXT_UNVERIFIED", "UNAVAILABLE"} for v in pages.values() if isinstance(v, dict))
    result["occurrences"] = [occurrence(location, citations) for location, citations in row["occurrences"]]
    relations = []
    for relation, locations, builtin in row["relations"]:
        occurrences = [occurrence(location, citations) for location, citations in locations]
        stale = not builtin and bool(occurrences) and all(location["stale"] for location in occurrences)
        relations.append({**relation, "occurrences": occurrences, "stale": stale})
    result["relations"] = relations
    result["mentions"] = _mentions(row["mention_names"], db)
    return result


def _focus(row: dict, db) -> dict:
    sources = list(db.execute("SELECT id,revision,title FROM sources ORDER BY id")) if db else []
    material = _merkle_revision("atlas.sources", {"revisions": sources})
    dependencies = (compiled_focus.FocusDependency("scene", row["scene_revision"]),
                    compiled_focus.FocusDependency("atlas", material))
    binding = compiled_focus.FocusBinding(DOMAIN, row["key"], dependencies,
                                          _POLICY_REVISION, _COMPILER_REVISION)
    with _FOCUS_LOCK:
        handle = _FOCUS.lookup(binding.binding_sha256())
        if handle is not None:
            return json.loads(handle.payload_bytes)
    result = _assemble(row, db)
    result["revision"] = _merkle_revision(row["key"], result)
    if result.get("context_pending") or result.get("context_unverified"):
        return result
    payload = domain_merkle.canonical_json(result)
    if len(payload) <= compiled_focus.MAX_PAYLOAD_BYTES:
        with _FOCUS_LOCK:
            _FOCUS.compile_and_store(binding, payload)
    return result


def detail(key, *, root=None) -> dict:
    """Return one canonical object and the current state of its cited attachments."""
    key = _normalized(key[:160]) if isinstance(key, str) else ""
    try:
        rows, aliases = _lookup(root)
        if key not in rows:
            matches = aliases.get(key, set())
            if len(matches) != 1:
                reason = "OBJECT_ALIAS_AMBIGUOUS" if matches else "OBJECT_NOT_FOUND"
                return {"status": "ERROR", "reason": reason}
            key = next(iter(matches))
        row = rows[key]
        citations = [citation for _, references in row["claims"].values() for citation in references.values()]
        citations.extend(citation for _, references in row["occurrences"] for citation in references)
        knowledge_atlas.prepare_contexts(citations, root=root)
        database = knowledge_scenes._root(root) / "atlas.sqlite3"
        if is_link(database):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        if database.is_file():
            db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
            try:
                db.execute("BEGIN")
                result = _focus(row, db)
            finally:
                db.close()
        else:
            result = _focus(row, None)
        return {"status": "OBJECT_READY", "object": result}
    except (OSError, ValueError, sqlite3.Error) as exc:
        return {"status": "ERROR", "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__}
