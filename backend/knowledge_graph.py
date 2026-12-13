"""Exact project/source anchors and reviewable relation declarations.

This module uses the atlas's existing database, archives and derivation history.
Names are presentation and candidate search only; they never establish identity.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid
from urllib.parse import unquote, urlsplit

from backend import knowledge_atlas as atlas

SCHEMA = "gg.knowledge-graph.v1"
PROVENANCES = {"PROPOSED_RELATION", "EXPLICIT_DOCUMENT_LINK", "INFERRED_CODE_RELATION"}


def _result(status, **values):
    return {"schema": SCHEMA, "status": status, "model_calls": 0, **values}


def _project(db):
    row = db.execute("SELECT value FROM knowledge_graph_meta WHERE key='project'").fetchone()
    if row is None:
        raise ValueError("GRAPH_PROJECT_UNINITIALIZED")
    return row[0]


def anchor(db, source_id, revision=None, page=1, *, file="", selection=None):
    if type(page) is not int or not 1 <= page <= atlas.MAX_PAGES:
        raise ValueError("GRAPH_PAGE_INVALID")
    row, _, historical, _ = atlas._selected_source(db, source_id, revision)
    item = atlas._selected_page(db, row, page, historical)
    if item is None:
        raise ValueError("GRAPH_PAGE_MISSING")
    value = dict(project_id=_project(db), source_id=row["id"], revision=row["revision"], page=page,
        source_digest=row["digest"], source_origin=row["origin"],
        text_digest=hashlib.sha256(item["text"].encode("utf-8")).hexdigest(),
        source_title=row["title"], kind="SOURCE_PAGE")
    if selection is not None:
        value["selection"] = atlas._reader_selection(item, selection)
    if file:
        module = next((v for v in _map(db, value)["modules"] if v["file"] == file), None)
        if module is None:
            raise ValueError("GRAPH_CODE_MODULE_MISSING")
        value.update(kind="CODE_MODULE", file=file, file_revision=module["revision"])
    return value


def _checked_anchor(db, value):
    if not isinstance(value, dict) or value.get("project_id") != _project(db):
        raise ValueError("GRAPH_PROJECT_MISMATCH")
    checked = anchor(db, value.get("source_id"), value.get("revision"), value.get("page"),
                     file=value.get("file", ""), selection=value.get("selection"))
    if value != checked:
        raise ValueError("GRAPH_ANCHOR_CHANGED")
    return checked


def _map(db, reference):
    source, _, archived, _ = atlas._selected_source(db, reference["source_id"], reference["revision"])
    item = atlas._selected_page(db, source, reference["page"], archived)
    if source["suffix"] != ".json" or source["pages"] != 1 or item is None:
        raise ValueError("GRAPH_CODE_MAP_REQUIRED")
    try:
        value = json.loads(item["text"])
    except ValueError:
        raise ValueError("GRAPH_CODE_MAP_INVALID") from None
    if (not isinstance(value, dict) or value.get("schema") != "gg.knowledge-code-map.v1"
            or not isinstance(value.get("modules"), list) or not isinstance(value.get("edges"), list)):
        raise ValueError("GRAPH_CODE_MAP_INVALID")
    return value


def candidates(title="", *, root=None):
    try:
        if not isinstance(title, str) or len(title) > 160:
            raise ValueError("GRAPH_NAME_INVALID")
        with atlas._LOCK, atlas._db(root) as db:
            rows = list(db.execute("SELECT id,revision,title,origin,pages FROM sources ORDER BY title,origin,id"))
            values = [dict(title=row["title"], origin=row["origin"], pages=row["pages"],
                anchor=anchor(db, row["id"], row["revision"]), identity="EXACT_STORED_SOURCE",
                semantic_identity="NOT_INFERRED") for row in rows if not title or row["title"].casefold() == title.casefold()]
            return _result("GRAPH_CANDIDATES", candidates=values, ambiguous_name=bool(title) and len(values) > 1)
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def open_anchor(value, *, root=None):
    try:
        with atlas._LOCK, atlas._db(root) as db:
            checked = _checked_anchor(db, value)
        page = atlas.source_page(checked["source_id"], checked["page"], root=root,
                                 revision=checked["revision"], selection=checked.get("selection"))
        if page.get("status") != "PAGE_TEXT" or page["identity"]["original_digest"] != checked["source_digest"]:
            raise ValueError("GRAPH_ANCHOR_CHANGED")
        return _result("GRAPH_ANCHOR_VERIFIED", anchor=checked, page=page)
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def support_anchor(citation, *, root=None):
    """Resolve a claim's own unique quote within its saved page, never a title."""
    try:
        if not isinstance(citation, dict):
            raise ValueError("CITATION_INVALID")
        atlas._require_native_evidence(citation)
        quote = atlas._relation_text(citation.get("quote"), 2000, "CITATION_QUOTE_INVALID")
        with atlas._LOCK, atlas._db(root) as db:
            source, _, archived, _ = atlas._selected_source(db, citation.get("source_id"), citation.get("revision"))
            if not citation.get("revision"):
                raise ValueError("CITATION_REVISION_REQUIRED")
            page = citation.get("page")
            if type(page) is not int or not 1 <= page <= atlas.MAX_PAGES:
                raise ValueError("CITATION_PAGE_INVALID")
            item = atlas._selected_page(db, source, page, archived)
            if item is None:
                raise ValueError("GRAPH_PAGE_MISSING")
            matches = re.finditer(r"\s+".join(re.escape(word) for word in quote.split()), item["text"])
            first = next(matches, None)
            if first is None:
                raise ValueError("CITATION_QUOTE_NOT_ON_PAGE")
            if next(matches, None) is not None:
                raise ValueError("GRAPH_SUPPORT_SPAN_AMBIGUOUS")
            value = anchor(db, source["id"], source["revision"], page,
                selection={"start": first.start(), "end": first.end(), "quote": first.group()})
        return _result("GRAPH_ANCHOR", anchor=value)
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def checked_relation(db, payload, citations):
    raw = payload.get("relation")
    if not isinstance(raw, dict) or set(raw) - {"subject", "target", "provenance", "predicate", "link", "line", "review", "review_note", "legacy_relation_id", "legacy_state", "inference", "runtime_dependency"}:
        raise ValueError("GRAPH_RELATION_INVALID")
    subject, target = (_checked_anchor(db, raw.get(name)) for name in ("subject", "target"))
    provenance = raw.get("provenance")
    if provenance not in PROVENANCES:
        raise ValueError("GRAPH_PROVENANCE_INVALID")
    predicate = atlas._relation_text(raw.get("predicate"), 120, "GRAPH_PREDICATE_REQUIRED")
    review = raw.get("review", "PROPOSED")
    if review not in {"PROPOSED", "REVIEWED", "REJECTED"}:
        raise ValueError("GRAPH_REVIEW_INVALID")
    note = raw.get("review_note", "")
    if not isinstance(note, str) or len(note) > 2000 or (review != "PROPOSED" and not note.strip()):
        raise ValueError("GRAPH_REVIEW_NOTE_REQUIRED")
    if not citations:
        raise ValueError("GRAPH_OWN_EVIDENCE_REQUIRED")
    value = dict(subject=subject, target=target, provenance=provenance, predicate=predicate,
                 review=review, review_note=note.strip())
    if provenance == "EXPLICIT_DOCUMENT_LINK":
        href = atlas._relation_text(raw.get("link"), 2000, "GRAPH_DOCUMENT_LINK_REQUIRED")
        source, _, archived, _ = atlas._selected_source(db, subject["source_id"], subject["revision"])
        page = atlas._selected_page(db, source, subject["page"], archived)
        # A literal link is evidence of a declared reference, not of its target's truth.
        links = re.findall(r"\[[^\]\n]*\]\(\s*([^\s)]+)(?:\s+[^)]*)?\)", page["text"])
        if href not in links:
            raise ValueError("GRAPH_LITERAL_LINK_NOT_ON_PAGE")
        if not any((c["source_id"], c["revision"], c["page"]) ==
                   (subject["source_id"], subject["revision"], subject["page"]) and href in c["quote"] for c in citations):
            raise ValueError("GRAPH_LINK_OWN_SUPPORT_REQUIRED")
        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc:
            target_source, _, _, _ = atlas._selected_source(db, target["source_id"], target["revision"])
            origin = atlas._reader_origin(db, target_source) or {}
            if href.split("#", 1)[0] not in {origin.get("original_url"), origin.get("final_url")}:
                raise ValueError("GRAPH_LINK_TARGET_UNPROVEN")
        else:
            destination = (Path(subject["source_origin"]).parent / unquote(parsed.path)).resolve()
            if str(destination) != str(Path(target["source_origin"]).resolve()):
                raise ValueError("GRAPH_LINK_TARGET_UNPROVEN")
        value["link"] = href
    elif provenance == "INFERRED_CODE_RELATION":
        if subject["kind"] != "CODE_MODULE" or target["kind"] != "CODE_MODULE":
            raise ValueError("GRAPH_CODE_ENDPOINT_REQUIRED")
        if (subject["source_id"], subject["revision"]) != (target["source_id"], target["revision"]):
            raise ValueError("GRAPH_SAME_MAP_REVISION_REQUIRED")
        line = raw.get("line")
        if type(line) is not int or line < 1:
            raise ValueError("GRAPH_CODE_LINE_REQUIRED")
        matching = [e for e in _map(db, subject)["edges"] if e.get("source") == subject["file"]
                    and e.get("target") == target["file"] and e.get("line") == line and e.get("relation_type") == predicate]
        normalize = lambda text: " ".join(text.split())
        if not matching or not any((c["source_id"], c["revision"]) == (subject["source_id"], subject["revision"])
            and any(normalize(json.dumps(edge, ensure_ascii=False, sort_keys=True)) in normalize(c["quote"]) for edge in matching)
            for c in citations):
            raise ValueError("GRAPH_CODE_EDGE_UNPROVEN")
        value.update(line=line, inference="SOURCE_DECLARED_AST_STRUCTURE", runtime_dependency="NOT_ESTABLISHED")
    legacy = raw.get("legacy_relation_id")
    if legacy:
        if not isinstance(legacy, str) or re.fullmatch(r"relation-[0-9a-f]{24}", legacy) is None:
            raise ValueError("GRAPH_LEGACY_RELATION_INVALID")
        value["legacy_relation_id"] = legacy
        value["legacy_state"] = "LOCAL_REFERENCE" if db.execute("SELECT 1 FROM relations WHERE id=?", (legacy,)).fetchone() else "EXTERNAL_REFERENCE"
    return value


def relation_payload(payload):
    if not isinstance(payload, dict):
        raise ValueError("GRAPH_RELATION_INVALID")
    return {**payload, "kind": "RELATION_CLAIM"}


def save(payload, *, root=None):
    try:
        return atlas.add_derivation(relation_payload(payload), root=root)
    except (ValueError, TypeError) as exc:
        return _result("ERROR", reason=str(exc))


def claims(*, root=None):
    result = atlas.derivations(root=root)
    if result.get("status") != "DERIVATIONS":
        return result
    with atlas._LOCK, atlas._db(root) as db:
        values = []
        cache = {}
        for row in result["revisions"]:
            if row["kind"] != "RELATION_CLAIM":
                continue
            endpoint_impacts = {name: atlas._citation_impact(db, {k: row["relation"][name][k] for k in
                ("source_id", "revision", "page")} | {"quote": ""}, cache) for name in ("subject", "target")}
            pending = row["context_pending"] or any(v["status"] == "CONTEXT_PENDING" for v in endpoint_impacts.values())
            affected = row["affected"] or any(v["stale"] and v["status"] != "CONTEXT_PENDING" for v in endpoint_impacts.values())
            values.append({**row, "endpoint_impacts": endpoint_impacts, "context_pending": pending,
                "affected": affected, "relation_truth": "DECLARATION_REVIEW_ONLY", "secure_identity": False})
        return _result("GRAPH_CLAIMS", revisions=values, current=sum(v["is_current"] for v in values))


def relation_records(db):
    values = []
    for row in atlas._derivation_views(db):
        if row["kind"] != "RELATION_CLAIM" or not row["is_current"]:
            continue
        relation = row["relation"]
        status = ("STALE" if row["affected"] else "CONTEXT_PENDING" if row["context_pending"] else
                  "REJECTED" if relation["review"] == "REJECTED" else "PROPOSED" if relation["review"] == "PROPOSED" else "DECLARED_RELATION")
        values.append({**row, "claim": row["text"], "relation_type": relation["provenance"],
            "status": status, "quote_validation": "QUOTE_IDENTITY_ONLY", "secure_identity": False})
    return values


def edges(db):
    return [dict(source=row["relation"]["subject"]["source_id"], target=row["relation"]["target"]["source_id"],
        label=row["relation"]["predicate"], provenance=row["relation"]["provenance"], claim_id=row["id"],
        status=row["status"], citations=row["citations"], relation=row["relation"], truth="DECLARATION_REVIEW_ONLY")
        for row in relation_records(db)]


def bind_relation(db, raw):
    value = dict(raw)
    for name in ("subject", "target"):
        saved = raw[name]
        matches = list(db.execute("SELECT id,revision,origin FROM sources WHERE digest=? UNION ALL "
            "SELECT id,revision,origin FROM source_revisions WHERE digest=?", (saved["source_digest"],) * 2))
        exact = [m for m in matches if m["id"] == saved["source_id"] and m["revision"] == saved["revision"]]
        origins = [m for m in matches if m["origin"] == saved["source_origin"]]
        matches = exact or origins or matches
        if len(matches) != 1:
            raise ValueError("GRAPH_PORTABLE_ENDPOINT_UNRESOLVED")
        value[name] = anchor(db, matches[0]["id"], matches[0]["revision"], saved["page"],
                             file=saved.get("file", ""), selection=saved.get("selection"))
        if value[name]["text_digest"] != saved["text_digest"]:
            raise ValueError("GRAPH_PORTABLE_CONTEXT_CHANGED")
    # Derived explanatory fields are validated anew, never caller assertions.
    value.pop("inference", None)
    value.pop("runtime_dependency", None)
    return value


def portable(db, entities, edges, original, bound, account):
    if "relation" not in original:
        return
    entities[original["id"]]["relation"] = original["relation"]
    for name in ("subject", "target"):
        raw, reference = original["relation"][name], bound["relation"][name]
        source, _, archived, _ = atlas._selected_source(db, reference["source_id"], reference["revision"])
        page = atlas._selected_page(db, source, reference["page"], archived)
        key = "graph-endpoint-" + hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()[:32]
        entity = {"id": key, "kind": "GRAPH_ENDPOINT", "anchor": raw, "text": page["text"],
                  "context_digest": atlas._page_context(db, source, page)}
        if key not in entities:
            account(entity)
        entities[key] = entity
        edges.append(dict(kind="RELATION_" + name.upper(), source=original["id"], target=key))


def rebuild(*, root=None, cancelled=None):
    """Rebuild only lexical indices. Source, note, citation and concept identities survive."""
    try:
        with atlas._LOCK, atlas._db(root) as db:
            db.execute("BEGIN IMMEDIATE")
            before = list(db.execute("SELECT id,revision,digest FROM sources ORDER BY id"))
            terms = {row["term"]: row["id"] for row in db.execute("SELECT id,term FROM concepts")}
            db.execute("DELETE FROM mentions")
            for source_id, _, _ in before:
                if cancelled and cancelled():
                    raise ValueError("GRAPH_REBUILD_CANCELLED")
                pages = [(row["page"], atlas._terms(row["text"])) for row in db.execute(
                    "SELECT page,text FROM pages WHERE source_id=? ORDER BY page", (source_id,))]
                total = Counter()
                for _, page_terms in pages:
                    total.update(page_terms)
                for term, _ in total.most_common(atlas.MAX_TERMS):
                    concept = terms.setdefault(term, "concept-" + uuid.uuid4().hex)
                    db.execute("INSERT OR IGNORE INTO concepts VALUES(?,?,?)", (concept, term, term))
                    for number, counts in pages:
                        if counts[term]:
                            db.execute("INSERT INTO mentions VALUES(?,?,?,?)", (concept, source_id, number, counts[term]))
            db.execute("DELETE FROM concepts WHERE NOT EXISTS(SELECT 1 FROM mentions WHERE concept_id=concepts.id)")
            db.execute("INSERT INTO page_fts(page_fts) VALUES('rebuild')")
            atlas._store_limit(db, atlas._root(root))
            assert [tuple(row) for row in before] == [tuple(row) for row in db.execute("SELECT id,revision,digest FROM sources ORDER BY id")]
            return _result("GRAPH_REBUILT", sources=len(before), project_id=_project(db), source_identities_preserved=True)
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
