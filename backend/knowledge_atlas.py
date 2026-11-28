"""Persistent, source-grounded local documents for the clickable raster atlas.

Import preserves bounded complete page text. Search and navigation use SQLite
and cached rasters; they never invoke a model or make network requests. The
automatic graph records literal word mentions, not inferred factual claims.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading
import time
from typing import Any
import uuid

from backend.application_paths import PROJECT_ROOT, STATE_ROOT
from backend.platform_files import atomic_replace, is_link
from backend.platform_process import run_bounded
from backend.platform_support import local_file_path

SCHEMA = "gg.knowledge-atlas.v1"
ROOT = STATE_ROOT / "knowledge-atlas"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_FILES = 32
MAX_SOURCES = 512
MAX_TEXT_CHARS = 2_000_000
MAX_TOTAL_CHARS = 32_000_000
MAX_STORE_BYTES = 512 * 1024 * 1024
MAX_PAGES = 512
MAX_NODES = 320
MAX_EDGES = 1024
MAX_TERMS = 48
MAX_RELATIONS = 512
RELATION_TYPES = {"SUPPORTS", "CONTRADICTS", "INTERPRETATION"}
TEXT_TYPES = {".md", ".txt", ".rst", ".json"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_TYPES = TEXT_TYPES | IMAGE_TYPES | {".pdf"}
SKIP_DIRS = {".git", ".ssh", ".aws", ".azure", ".codex", ".grok", ".env",
             ".venv", ".venv-windows", "node_modules", "__pycache__", ".runtime"}
_WORDS = re.compile(r"[^\W\d_][\w-]{2,}", re.UNICODE)
_SEARCH_WORDS = re.compile(r"\w+(?:-\w+)*", re.UNICODE)
_QUESTION_WORDS = {"vad", "hur", "var", "när", "vilken", "vilka", "what", "how", "where", "when", "which"}
_QUERY_FILLERS = {"is", "are", "does", "do", "could", "would", "the", "a", "an", "of", "for",
                  "to", "in", "on", "can", "please", "är", "en", "ett", "det", "den", "de",
                  "jag", "du", "man", "finns", "kan", "om", "för", "på", "med"}
_STOP = set((
    "the and for with that this from have has was were will can not but are you your "
    "into its their they them all any our out there when what which where who how "
    "also than then these those each only more most been being use used using "
    "och att för med som den det de till från har är ett en på inte eller kan ska "
    "vi du man sig sin sitt sina om av vad hur när denna detta dessa bara även "
    "under över mellan utan finns genom vara blir skulle måste vid inom "
    "true false null none self root property string import function return "
    "http https www com html json text file files source sources page pages"
).split())
_LOCK = threading.RLock()


def _result(status: str, **values: Any) -> dict[str, Any]:
    return {"schema": SCHEMA, "status": status, "model_calls": 0, **values}


def _root(root: Path | str | None) -> Path:
    target = Path(root if root is not None else ROOT).expanduser().absolute()
    if is_link(target):
        raise ValueError("LINKED_STORE_NOT_ALLOWED")
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    return target.resolve()


@contextmanager
def _db(root: Path | str | None):
    target = _root(root)
    database = target / "atlas.sqlite3"
    if is_link(database):
        raise ValueError("LINKED_STORE_NOT_ALLOWED")
    db = sqlite3.connect(database, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sources(
            id TEXT PRIMARY KEY, origin TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
            kind TEXT NOT NULL, suffix TEXT NOT NULL, blob TEXT NOT NULL,
            digest TEXT NOT NULL, revision TEXT NOT NULL, pages INTEGER NOT NULL,
            ocr_pages TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pages(
            id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            page INTEGER NOT NULL, text TEXT NOT NULL, width REAL NOT NULL,
            height REAL NOT NULL, UNIQUE(source_id,page)
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS page_fts USING fts5(
            text, content='pages', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
        );
        CREATE TRIGGER IF NOT EXISTS page_insert AFTER INSERT ON pages BEGIN
            INSERT INTO page_fts(rowid,text) VALUES(new.id,new.text);
        END;
        CREATE TRIGGER IF NOT EXISTS page_delete AFTER DELETE ON pages BEGIN
            INSERT INTO page_fts(page_fts,rowid,text) VALUES('delete',old.id,old.text);
        END;
        CREATE TABLE IF NOT EXISTS concepts(
            id TEXT PRIMARY KEY, term TEXT UNIQUE NOT NULL, label TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mentions(
            concept_id TEXT NOT NULL REFERENCES concepts(id),
            source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            page INTEGER NOT NULL, count INTEGER NOT NULL,
            PRIMARY KEY(concept_id,source_id,page)
        );
        CREATE INDEX IF NOT EXISTS mention_source ON mentions(source_id,page);
        CREATE TABLE IF NOT EXISTS relations(
            id TEXT PRIMARY KEY, claim TEXT NOT NULL, relation_type TEXT NOT NULL,
            citations TEXT NOT NULL, created REAL NOT NULL
        );
    """)
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _source(row: sqlite3.Row) -> dict[str, Any]:
    ocr = json.loads(row["ocr_pages"])
    return {"id": row["id"], "title": row["title"], "kind": row["kind"],
            "format": row["suffix"].lstrip(".").upper(), "pages": row["pages"],
            "origin": row["origin"], "revision": row["revision"], "needs_ocr": ocr,
            "status": "NEEDS_OCR" if ocr else "READY"}


def _source_node(source: dict[str, Any]) -> dict[str, Any]:
    return {"id": source["id"], "label": source["title"], "kind": source["kind"],
            "source_count": 1, "summary": ("Importerad bild, utan automatisk tolkning."
                if source["kind"] == "OBJECT" else "Importerad källa med sidreferenser."),
            "source_id": source["id"], "pages": source["pages"],
            "format": source["format"], "revision": source["revision"], "needs_ocr": source["needs_ocr"]}


def _valid_input(raw: str | Path) -> Path:
    text = str(raw)
    if not text or len(text) > 4096 or "\0" in text or text.startswith(("\\\\", "//")):
        raise ValueError("LOCAL_PATH_REQUIRED")
    if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I) and not text.lower().startswith("file:"):
        raise ValueError("LOCAL_PATH_REQUIRED")
    path = local_file_path(text).expanduser().absolute()
    if is_link(path) or any(is_link(parent) for parent in path.parents):
        raise ValueError("LINKED_INPUT_NOT_ALLOWED")
    if any(part.casefold() in SKIP_DIRS or part.casefold().startswith(".env")
           for part in path.parts):
        raise ValueError("PRIVATE_INPUT_NOT_ALLOWED")
    return path.resolve(strict=True)


def _paths(paths: list[str | Path]) -> list[Path]:
    if not isinstance(paths, (list, tuple)) or not 1 <= len(paths) <= MAX_FILES:
        raise ValueError("SELECT_ONE_TO_32_FILES")
    found: list[Path] = []
    scanned = 0
    for raw in paths:
        path = _valid_input(raw)
        if path.is_dir():
            for directory, dirs, files in os.walk(path, followlinks=False):
                dirs[:] = sorted(d for d in dirs if d.casefold() not in SKIP_DIRS
                                  and not d.startswith(".")
                                  and not is_link(Path(directory) / d))
                for name in sorted(files):
                    scanned += 1
                    if scanned > 5000:
                        raise ValueError("DIRECTORY_ENTRY_LIMIT")
                    candidate = Path(directory) / name
                    if name.startswith(".") or candidate.suffix.lower() not in SUPPORTED_TYPES:
                        continue
                    found.append(_valid_input(candidate))
                    if len(set(found)) > MAX_FILES:
                        raise ValueError("SELECT_A_SMALLER_FOLDER_MAX_32_FILES")
        elif path.is_file():
            found.append(path)
        else:
            raise ValueError("REGULAR_FILE_REQUIRED")
    return list(dict.fromkeys(found))


def _terms(text: str) -> Counter:
    return Counter(w.casefold() for w in _WORDS.findall(text)
                   if 3 <= len(w) <= 48 and w.casefold() not in _STOP)


def _worker(source: Path, *, output: Path | None = None, page: int | None = None,
            cancelled=None) -> dict[str, Any]:
    command = [sys.executable, "-B", "-m", "backend.knowledge_extract",
               "render" if output else "extract", str(source)]
    if output:
        command += ["--page", str(page), "--output", str(output)]
    env = {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "QT_QPA_PLATFORM": "offscreen"}
    code, stdout, _, trigger = run_bounded(command, cwd=PROJECT_ROOT, env=env,
        timeout=40, max_output_bytes=12 * 1024 * 1024, cancelled=cancelled)
    if trigger != "NONE":
        raise ValueError("PDF_" + trigger)
    try:
        result = json.loads(stdout)
    except (ValueError, UnicodeError):
        raise ValueError("PDF_WORKER_FAILED") from None
    if code or result.get("status") == "ERROR":
        raise ValueError(str(result.get("reason") or "PDF_WORKER_FAILED"))
    return result


def _extract(path: Path, blob: Path, data: bytes, cancelled=None) -> tuple[list[dict], list[int]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        result = _worker(blob, cancelled=cancelled)
        return result["pages"], result["needs_ocr"]
    if suffix in IMAGE_TYPES:
        from PIL import Image
        try:
            with Image.open(blob) as picture:
                if picture.width * picture.height > 40_000_000:
                    raise ValueError("IMAGE_PIXEL_LIMIT")
                picture.verify()
                width, height = picture.size
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError("INVALID_IMAGE") from exc
        return [{"page": 1, "text": path.stem, "width": width, "height": height}], []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("TEXT_MUST_BE_UTF8") from None
    if "\0" in text:
        raise ValueError("BINARY_TEXT_NOT_ALLOWED")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError("TEXT_CHARACTER_LIMIT")
    # Form feed retains explicit source pages; ordinary text remains one page.
    pages = text.split("\f")
    if len(pages) > MAX_PAGES:
        raise ValueError("TEXT_PAGE_LIMIT")
    return [{"page": i + 1, "text": value, "width": 0, "height": 0}
            for i, value in enumerate(pages)], []


def _import_file(path: Path, root: Path, cancelled=None) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_TYPES:
        raise ValueError("UNSUPPORTED_FILE_TYPE")
    if not 0 < path.stat().st_size <= MAX_FILE_BYTES:
        raise ValueError("FILE_SIZE_LIMIT")
    with path.open("rb") as handle:
        data = handle.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("FILE_SIZE_LIMIT")
    digest = hashlib.sha256(data).hexdigest()
    origin = str(path)
    with _LOCK, _db(root) as db:
        previous = db.execute("SELECT * FROM sources WHERE origin=?", (origin,)).fetchone()
        if (previous and previous["digest"] == digest
                and (root / "blobs" / previous["blob"]).is_file()
                and not is_link(root / "blobs" / previous["blob"])):
            return {"status": "CACHED", "source_id": previous["id"], "title": path.stem,
                    "pages": previous["pages"], "needs_ocr": json.loads(previous["ocr_pages"])}
        if not previous and db.execute("SELECT count(*) FROM sources").fetchone()[0] >= MAX_SOURCES:
            raise ValueError("SOURCE_COUNT_LIMIT")
    blobs = root / "blobs"
    blobs.mkdir(exist_ok=True, mode=0o700)
    if is_link(blobs):
        raise ValueError("LINKED_STORE_NOT_ALLOWED")
    if sum(p.stat().st_size for p in blobs.iterdir() if p.is_file()) + len(data) > MAX_STORE_BYTES:
        raise ValueError("LOCAL_STORAGE_LIMIT")
    blob = blobs / (uuid.uuid4().hex + suffix)
    blob.write_bytes(data)
    committed = False
    try:
        pages, ocr = _extract(path, blob, data, cancelled=cancelled)
        if cancelled and cancelled():
            raise ValueError("CANCELLED")
        if not pages:
            raise ValueError("SOURCE_EMPTY")
        source_id = previous["id"] if previous else "source-" + uuid.uuid4().hex
        now = time.time()
        kind = "OBJECT" if suffix in IMAGE_TYPES else "SOURCE"
        page_terms = [(p["page"], _terms(p["text"])) for p in pages]
        ranked = Counter()
        for _, counter in page_terms:
            ranked.update(counter)
        selected = {term for term, _ in ranked.most_common(MAX_TERMS)}
        with _LOCK, _db(root) as db:
            retained = db.execute("SELECT coalesce(sum(length(text)),0) FROM pages WHERE source_id<>?",
                                  (source_id,)).fetchone()[0]
            if retained + sum(len(p["text"]) for p in pages) > MAX_TOTAL_CHARS:
                raise ValueError("TOTAL_TEXT_LIMIT")
            if previous:
                db.execute("DELETE FROM sources WHERE id=?", (source_id,))
            db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
                source_id, origin, path.stem, kind, suffix, blob.name, digest,
                uuid.uuid4().hex, len(pages), json.dumps(ocr),
                previous["created"] if previous else now, now))
            for item in pages:
                db.execute("INSERT INTO pages(source_id,page,text,width,height) VALUES(?,?,?,?,?)",
                    (source_id, item["page"], item["text"], item["width"], item["height"]))
            for term in sorted(selected):
                existing = db.execute("SELECT id FROM concepts WHERE term=?", (term,)).fetchone()
                concept = existing[0] if existing else "concept-" + uuid.uuid4().hex
                db.execute("INSERT OR IGNORE INTO concepts VALUES(?,?,?)", (concept, term, term))
                for number, counter in page_terms:
                    if counter[term]:
                        db.execute("INSERT INTO mentions VALUES(?,?,?,?)",
                                   (concept, source_id, number, counter[term]))
            db.execute("DELETE FROM concepts WHERE NOT EXISTS(SELECT 1 FROM mentions WHERE concept_id=concepts.id)")
        committed = True
        if previous:
            # A sharing lock on an old raster must not invalidate the new
            # committed source. Old assets are never returned after revision.
            try:
                (blobs / previous["blob"]).unlink(missing_ok=True)
                rasters = root / "rasters"
                if rasters.is_dir() and not is_link(rasters):
                    for stale in rasters.glob(source_id + "-*.png"):
                        stale.unlink(missing_ok=True)
            except OSError:
                pass
        return {"status": "IMPORTED", "source_id": source_id, "title": path.stem,
                "pages": len(pages), "needs_ocr": ocr}
    except BaseException:
        if not committed:
            blob.unlink(missing_ok=True)
        raise


def import_paths(paths, *, root=None, cancelled=None) -> dict[str, Any]:
    """Import only explicitly selected local files or a bounded selected folder."""
    try:
        target = _root(root)
        files = _paths(paths)
    except (ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "INPUT_UNAVAILABLE"
        return _result("ERROR", reason=reason, results=[])
    if not files:
        return _result("ERROR", reason="NO_SUPPORTED_FILES", results=[])
    results = []
    for path in files:
        if cancelled and cancelled():
            return _result("CANCELLED", results=results)
        try:
            results.append(_import_file(path, target, cancelled=cancelled))
        except (ValueError, OSError, sqlite3.Error) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            if cancelled and cancelled():
                return _result("CANCELLED", results=results)
            results.append({"status": "ERROR", "title": path.stem, "reason": reason})
    imported = sum(r["status"] == "IMPORTED" for r in results)
    cached = sum(r["status"] == "CACHED" for r in results)
    errors = len(results) - imported - cached
    return _result("IMPORTED" if imported or cached else "ERROR", results=results,
                   imported=imported, cached=cached, errors=errors)


def _excerpt(text: str, query: str = "", limit: int = 900) -> str:
    start = 0
    if query:
        matches = [text.casefold().find(word.casefold()) for word in _SEARCH_WORDS.findall(query)]
        found = [position for position in matches if position >= 0]
        if found:
            start = max(0, min(found) - 180)
    end = min(len(text), start + limit)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def _relation_text(value, limit: int, reason: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\0" in value:
        raise ValueError(reason)
    return value.strip()


def _relation_record(row, db, current: dict) -> dict:
    try:
        citations = json.loads(row["citations"])
        if not isinstance(citations, list) or not citations:
            raise ValueError("RELATION_CITATIONS_INVALID")
    except (ValueError, TypeError):
        citations = []
    checked = []
    for citation in citations:
        if not isinstance(citation, dict):
            continue
        item = dict(citation)
        key = (item.get("source_id"), item.get("page"))
        if key not in current:
            current[key] = db.execute("""SELECT s.revision,s.title FROM sources s
                JOIN pages p ON p.source_id=s.id WHERE s.id=? AND p.page=?""", key).fetchone()
        source = current[key]
        item["current_revision"] = source["revision"] if source else ""
        item["stale"] = not source or item.get("revision") != source["revision"]
        item["status"] = "UNAVAILABLE" if not source else "STALE" if item["stale"] else "CURRENT"
        checked.append(item)
    unavailable = not checked or any(c["status"] == "UNAVAILABLE" for c in checked)
    stale = any(c["stale"] for c in checked)
    status = ("UNAVAILABLE" if unavailable else "STALE" if stale else
              "PROPOSED" if row["relation_type"] == "INTERPRETATION" else "SOURCE_BOUND")
    return {"id": row["id"], "claim": row["claim"], "relation_type": row["relation_type"],
            "status": status, "quote_validation": "QUOTE_IDENTITY_ONLY", "citations": checked,
            "created": row["created"]}


def _relations(db, source_id: str = "", query: str = "", limit: int = 32) -> dict:
    current = {}
    values = [_relation_record(row, db, current) for row in db.execute(
        "SELECT * FROM relations ORDER BY created DESC,id LIMIT ?", (MAX_RELATIONS,))]
    if source_id:
        values = [r for r in values if any(c["source_id"] == source_id for c in r["citations"])]
    if query:
        folded = query.casefold()
        values = [r for r in values if folded in (r["claim"] + " " + " ".join(
            c.get("source_title", "") + " " + c.get("quote", "") for c in r["citations"])).casefold()]
    counts = {"total": len(values), "stale": sum(r["status"] == "STALE" for r in values),
              "unavailable": sum(r["status"] == "UNAVAILABLE" for r in values),
              "proposed": sum(r["status"] == "PROPOSED" for r in values)}
    return {"relations": values[:limit], "relation_counts": counts,
            "relations_limited": len(values) > limit}


def relations(source_id="", query="", *, root=None, limit=32) -> dict[str, Any]:
    """Read declared relationships; citation identity is not a truth judgment."""
    if (not isinstance(source_id, str) or len(source_id) > 160 or
            not isinstance(query, str) or len(query) > 300 or "\0" in source_id + query or
            type(limit) is not int or not 1 <= limit <= 64):
        return _result("ERROR", reason="INVALID_RELATION_FILTER")
    with _LOCK, _db(root) as db:
        return _result("RELATIONS", **_relations(db, source_id, query, limit))


def add_relation(payload, *, root=None) -> dict[str, Any]:
    """Save an explicit claim and typed evidence, without promoting it to fact.

    Relationships survive a source replacement so their original citations and
    stale revisions remain inspectable. They are separate from literal mentions.
    """
    try:
        if not isinstance(payload, dict):
            raise ValueError("RELATION_PAYLOAD_INVALID")
        claim = _relation_text(payload.get("claim"), 2000, "RELATION_CLAIM_INVALID")
        relation_type = payload.get("relation_type")
        if relation_type not in RELATION_TYPES:
            raise ValueError("RELATION_TYPE_INVALID")
        citations = payload.get("citations")
        if not isinstance(citations, list) or not 1 <= len(citations) <= 4:
            raise ValueError("RELATION_CITATIONS_REQUIRED")
        with _LOCK, _db(root) as db:
            db.execute("BEGIN IMMEDIATE")
            checked = []
            for raw in citations:
                if not isinstance(raw, dict):
                    raise ValueError("CITATION_INVALID")
                source_id = _relation_text(raw.get("source_id"), 160, "CITATION_SOURCE_INVALID")
                page = raw.get("page")
                if type(page) is not int or not 1 <= page <= MAX_PAGES:
                    raise ValueError("CITATION_PAGE_INVALID")
                quote = _relation_text(raw.get("quote"), 2000, "CITATION_QUOTE_INVALID")
                source = db.execute("""SELECT s.title,s.revision,p.text FROM sources s
                    JOIN pages p ON p.source_id=s.id WHERE s.id=? AND p.page=?""",
                                    (source_id, page)).fetchone()
                if source is None:
                    raise ValueError("CITATION_SOURCE_NOT_FOUND")
                if raw.get("revision") and raw["revision"] != source["revision"]:
                    raise ValueError("CITATION_SOURCE_CHANGED")
                normalize = lambda text: " ".join(text.split())
                if normalize(quote) not in normalize(source["text"]):
                    raise ValueError("CITATION_QUOTE_NOT_ON_PAGE")
                checked.append({"source_id": source_id, "source_title": source["title"],
                                "page": page, "quote": quote, "revision": source["revision"],
                                "quote_match": "WHITESPACE_NORMALIZED_CASE_SENSITIVE"})
            content = json.dumps([claim, relation_type, checked], ensure_ascii=False, sort_keys=True)
            relation_id = "relation-" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:24]
            previous = db.execute("SELECT * FROM relations WHERE id=?", (relation_id,)).fetchone()
            if previous is None:
                if db.execute("SELECT count(*) FROM relations").fetchone()[0] >= MAX_RELATIONS:
                    raise ValueError("RELATION_COUNT_LIMIT")
                db.execute("INSERT INTO relations VALUES(?,?,?,?,?)", (
                    relation_id, claim, relation_type, json.dumps(checked, ensure_ascii=False), time.time()))
            row = db.execute("SELECT * FROM relations WHERE id=?", (relation_id,)).fetchone()
            return _result("RELATION_ADDED", cached=previous is not None,
                           relation=_relation_record(row, db, {}))
    except (ValueError, TypeError, sqlite3.Error, OSError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def snapshot(query="", kind="ALL", *, root=None, question_terms=True) -> dict[str, Any]:
    """Return a bounded material map and full-text hits with exact page origins."""
    query = str(query or "").strip()
    kind = str(kind or "ALL").upper()
    if len(query) > 300 or "\0" in query or kind not in {"ALL", "SOURCE", "CONCEPT", "OBJECT"}:
        return _result("ERROR", reason="INVALID_FILTER")
    with _LOCK, _db(root) as db:
        all_sources = [_source(row) for row in db.execute("SELECT * FROM sources ORDER BY updated DESC")]
        hits = []
        words = _SEARCH_WORDS.findall(query)
        matching_words = words[:12]
        query_mode = "ALL_TERMS"
        if words:
            source_kind = kind if kind in {"SOURCE", "OBJECT"} else ""

            def search_rows(terms):
                expression = " AND ".join('"' + word.replace('"', '""') + '"' for word in terms)
                return list(db.execute("""SELECT p.source_id,p.page,p.text,s.title FROM page_fts f
                    JOIN pages p ON p.id=f.rowid JOIN sources s ON s.id=p.source_id
                    WHERE page_fts MATCH ? AND (?='' OR s.kind=?)
                    ORDER BY bm25(page_fts),s.id,p.page LIMIT 32""", (expression, source_kind, source_kind)))

            found = search_rows(matching_words)
            if not found and question_terms and words[0].casefold() in _QUESTION_WORDS:
                # Concept-map stop words include meaningful domain terms and
                # negations. Only explicit question grammar is omitted here.
                content_words = [w for w in words if w.casefold() not in _QUERY_FILLERS | _QUESTION_WORDS][:12]
                if content_words and content_words != matching_words:
                    matching_words = content_words
                    found = search_rows(matching_words)
                    query_mode = "QUESTION_TERMS"
            for row in found:
                hits.append({"node_id": row["source_id"], "source_id": row["source_id"],
                             "source_title": row["title"], "page": row["page"],
                             "text": _excerpt(row["text"], " ".join(matching_words)),
                             "query_mode": query_mode})
        source_ids = {h["source_id"] for h in hits}
        sources = [s for s in all_sources
                   if (kind not in {"SOURCE", "OBJECT"} or s["kind"] == kind)
                   and (not query or s["id"] in source_ids
                        or query.casefold() in s["title"].casefold())][:128]
        visible_sources = {s["id"] for s in sources}
        nodes = [_source_node(source) for source in sources] if kind in {"ALL", "SOURCE", "OBJECT"} else []
        if kind == "SOURCE":
            nodes = [node for node in nodes if node["kind"] == "SOURCE"]
        elif kind == "OBJECT":
            nodes = [node for node in nodes if node["kind"] == "OBJECT"]
        concepts = list(db.execute("""SELECT c.id,c.label,count(DISTINCT m.source_id) n,
                sum(m.count) occurrences FROM concepts c JOIN mentions m ON m.concept_id=c.id
                GROUP BY c.id ORDER BY n DESC,occurrences DESC,c.label LIMIT 192"""))
        if kind in {"ALL", "CONCEPT"}:
            for row in concepts:
                if query and not query.casefold() in row["label"].casefold():
                    in_sources = db.execute("SELECT source_id FROM mentions WHERE concept_id=?", (row["id"],))
                    if not any(r[0] in visible_sources for r in in_sources):
                        continue
                nodes.append({"id": row["id"], "label": row["label"], "kind": "CONCEPT",
                              "source_count": row["n"], "summary": "Ordet nämns i källmaterialet; ingen automatisk faktatolkning."})
        nodes = nodes[:MAX_NODES]
        node_ids = {n["id"] for n in nodes}
        edges = []
        for row in db.execute("SELECT concept_id,source_id,count(*) n FROM mentions GROUP BY concept_id,source_id"):
            if row["concept_id"] in node_ids and row["source_id"] in node_ids:
                edges.append({"source": row["concept_id"], "target": row["source_id"],
                              "label": "nämns i", "provenance": "EXTRACTED", "pages": row["n"]})
                if len(edges) >= MAX_EDGES:
                    break
        totals = {"sources": len(all_sources), "pages": sum(s["pages"] for s in all_sources),
                  "nodes": len(all_sources) + db.execute("SELECT count(*) FROM concepts").fetchone()[0],
                  "objects": sum(s["kind"] == "OBJECT" for s in all_sources)}
        related = _relations(db, query=query)
    notices = []
    if query_mode == "QUESTION_TERMS":
        notices.append("Inga träffar på hela frågan. Sökningen utelämnar frågeord; alla återstående termer krävs.")
    if len(words) > 12:
        notices.append("Sökningen är begränsad till tolv söktermer.")
    ocr_count = sum(len(s["needs_ocr"]) for s in all_sources)
    if ocr_count:
        notices.append(f"{ocr_count} sidor saknar extraherbar text. Sidbilder finns; OCR har inte körts.")
    if totals["nodes"] > len(nodes) and not query and kind == "ALL":
        notices.append("Kartan visar ett urval. Sök för att hitta fler delar av materialet.")
    return _result("READY", nodes=nodes, edges=edges, sources=sources,
                   **related,
                   counts=totals, hits=hits, notices=notices,
                   query_mode=query_mode, matching_terms=matching_words,
                   query_terms_limited=len(words) > 12,
                   limits={"files_per_import": MAX_FILES, "file_bytes": MAX_FILE_BYTES,
                           "pages_per_source": MAX_PAGES, "characters_per_source": MAX_TEXT_CHARS})


def detail(node_id, *, root=None) -> dict[str, Any]:
    node_id = str(node_id or "")
    if len(node_id) > 100:
        return _result("ERROR", reason="NODE_NOT_FOUND")
    with _LOCK, _db(root) as db:
        source_row = db.execute("SELECT * FROM sources WHERE id=?", (node_id,)).fetchone()
        if source_row:
            source = _source(source_row)
            records = list(db.execute("SELECT page,text FROM pages WHERE source_id=? ORDER BY page LIMIT 32", (node_id,)))
            passages = [{"source_id": node_id, "source_title": source["title"],
                         "page": r["page"], "text": _excerpt(r["text"], limit=2000)} for r in records]
            edges = [{"source": r["concept_id"], "target": node_id, "label": "nämns i",
                      "provenance": "EXTRACTED", "concept_label": r["label"]} for r in db.execute(
                        "SELECT DISTINCT m.concept_id,c.label FROM mentions m JOIN concepts c ON c.id=m.concept_id WHERE m.source_id=? ORDER BY c.label LIMIT 48", (node_id,))]
            return _result("DETAIL", node=_source_node(source), source_id=node_id,
                           **_relations(db, source_id=node_id),
                           pages=source["pages"], passages=passages, edges=edges,
                           total_passages=source["pages"], passages_limited=source["pages"] > 32,
                           needs_ocr=source["needs_ocr"])
        concept = db.execute("SELECT * FROM concepts WHERE id=?", (node_id,)).fetchone()
        if not concept:
            return _result("ERROR", reason="NODE_NOT_FOUND")
        records = list(db.execute("""SELECT m.source_id,m.page,p.text,s.title FROM mentions m
            JOIN pages p ON p.source_id=m.source_id AND p.page=m.page
            JOIN sources s ON s.id=m.source_id WHERE m.concept_id=? ORDER BY s.updated DESC,m.page""", (node_id,)))
        passages = [{"source_id": r["source_id"], "source_title": r["title"], "page": r["page"],
                     "text": _excerpt(r["text"], concept["label"], 1200)} for r in records[:32]]
        sources = list(dict.fromkeys(r["source_id"] for r in records))
        return _result("DETAIL", node={"id": node_id, "label": concept["label"], "kind": "CONCEPT",
            "source_count": len(sources), "summary": "Ordet nämns i dessa källor."}, passages=passages,
            **_relations(db, query=concept["label"]),
            edges=[{"source": node_id, "target": sid, "label": "nämns i", "provenance": "EXTRACTED"} for sid in sources],
            total_passages=len(records), passages_limited=len(records) > 32)


def page_image(source_id, page=1, *, root=None) -> dict[str, Any]:
    """Read an imported image or lazily rasterize one exact imported PDF page."""
    try:
        page = int(page)
        target = _root(root)
        with _LOCK, _db(target) as db:
            row = db.execute("SELECT * FROM sources WHERE id=?", (str(source_id),)).fetchone()
            if not row:
                return _result("ERROR", reason="SOURCE_NOT_FOUND")
            source = _source(row)
            if not 1 <= page <= row["pages"]:
                return _result("ERROR", reason="INVALID_PAGE")
            item = db.execute("SELECT text,width,height FROM pages WHERE source_id=? AND page=?", (source_id, page)).fetchone()
            blob = target / "blobs" / row["blob"]
            revision = row["revision"]
        if source["kind"] == "OBJECT":
            return _result("PAGE_READY", image_url=blob.as_uri(), source_id=source_id,
                           page=1, pages=1, width=item["width"], height=item["height"],
                           source_title=source["title"], revision=revision, cached=True)
        if row["suffix"] != ".pdf":
            return _result("TEXT_READY", source_id=source_id, page=page, pages=row["pages"],
                           source_title=source["title"], text=item["text"], revision=revision)
        rasters = target / "rasters"
        rasters.mkdir(exist_ok=True, mode=0o700)
        if is_link(rasters) or is_link(blob):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        output = rasters / (source_id + "-" + revision[:12] + f"-p{page}.png")
        cached = output.is_file() and not is_link(output)
        if not cached:
            temporary = rasters / (uuid.uuid4().hex + ".png")
            try:
                _worker(blob, output=temporary, page=page)
                atomic_replace(temporary, output)
            finally:
                temporary.unlink(missing_ok=True)
        return _result("PAGE_READY", image_url=output.as_uri(), source_id=source_id,
                       source_title=source["title"], page=page, pages=row["pages"],
                       needs_ocr=page in source["needs_ocr"], revision=revision, cached=cached)
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def source_page(source_id, page=1, *, root=None) -> dict[str, Any]:
    """Exact stored page text for citation validation, without excerpt clipping."""
    try:
        page = int(page)
        with _LOCK, _db(root) as db:
            row = db.execute("""SELECT p.text,p.page,s.id,s.title,s.pages,s.ocr_pages,s.revision
                FROM pages p JOIN sources s ON s.id=p.source_id
                WHERE p.source_id=? AND p.page=?""", (str(source_id), page)).fetchone()
            if not row:
                return _result("ERROR", reason="SOURCE_PAGE_NOT_FOUND")
            return _result("PAGE_TEXT", source_id=row["id"], source_title=row["title"],
                page=row["page"], pages=row["pages"], text=row["text"], revision=row["revision"],
                needs_ocr=page in json.loads(row["ocr_pages"]))
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def search_benchmark(payload, *, root=None) -> dict[str, Any]:
    """Compare literal and question-word search on explicit frozen page labels.

    References are validated before measurement. This is a lexical retrieval
    evaluation, not a model benchmark or an assertion of semantic relevance.
    """
    try:
        cases = payload.get("cases") if isinstance(payload, dict) else None
        if not isinstance(cases, list) or not 1 <= len(cases) <= 32:
            raise ValueError("BENCHMARK_CASES_REQUIRED")
        validated = []
        for case in cases:
            if not isinstance(case, dict):
                raise ValueError("BENCHMARK_CASE_INVALID")
            query = _relation_text(case.get("query"), 300, "BENCHMARK_QUERY_INVALID")
            expected = case.get("expected", [])
            negative = case.get("expect_no_hits") is True
            if not isinstance(expected, list) or len(expected) > 4 or bool(expected) == negative:
                raise ValueError("BENCHMARK_EXPECTATION_REQUIRED")
            references = []
            for citation in expected:
                if not isinstance(citation, dict) or type(citation.get("page")) is not int:
                    raise ValueError("BENCHMARK_CITATION_INVALID")
                source = source_page(citation.get("source_id"), citation["page"], root=root)
                if source.get("status") != "PAGE_TEXT":
                    raise ValueError("BENCHMARK_REFERENCE_UNAVAILABLE")
                if not citation.get("revision") or citation["revision"] != source["revision"]:
                    raise ValueError("BENCHMARK_REFERENCE_STALE")
                quote = _relation_text(citation.get("quote"), 2000, "BENCHMARK_QUOTE_REQUIRED")
                if quote not in source["text"]:
                    raise ValueError("BENCHMARK_QUOTE_NOT_ON_PAGE")
                references.append((citation["source_id"], citation["page"]))
            validated.append((query, references, negative))
        results = []
        for query, expected, negative in validated:
            row = {"query": query, "expect_no_hits": negative}
            for name, mode in (("literal", False), ("question_terms", True)):
                started = time.perf_counter()
                result = snapshot(query, root=root, question_terms=mode)
                found = {(h["source_id"], h["page"]) for h in result["hits"]}
                row[name] = {"accepted": not found if negative else all(p in found for p in expected),
                             "hits": len(found), "seconds": time.perf_counter() - started,
                             "query_mode": result["query_mode"]}
            results.append(row)
        return _result("BENCHMARK_READY", cases=results, counts={"cases": len(results),
                       "literal_accepted": sum(r["literal"]["accepted"] for r in results),
                       "question_terms_accepted": sum(r["question_terms"]["accepted"] for r in results)},
                       scope="Frozen source/page labels; local lexical search only. Latencies are this run, not a performance guarantee.")
    except (ValueError, TypeError, sqlite3.Error, OSError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
