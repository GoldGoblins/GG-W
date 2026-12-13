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
import tempfile
import threading
import time
from typing import Any
import uuid

from backend.application_paths import PROJECT_ROOT, STATE_ROOT
from backend.platform_files import atomic_replace, is_link, sync_directory
from backend.platform_process import run_bounded
from backend.platform_support import local_file_path
from backend.import_format import DECLARED, FormatError, inspect_bytes, require_format, unknown_format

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
        CREATE TABLE IF NOT EXISTS ocr_pages(
            source_id TEXT NOT NULL,revision TEXT NOT NULL,page INTEGER NOT NULL,ocr_revision TEXT NOT NULL,
            payload TEXT NOT NULL,text_chars INTEGER NOT NULL,created REAL NOT NULL,PRIMARY KEY(source_id,revision,page,ocr_revision)
        );
        CREATE TABLE IF NOT EXISTS ocr_heads(source_id TEXT NOT NULL,revision TEXT NOT NULL,page INTEGER NOT NULL,
            ocr_revision TEXT NOT NULL,PRIMARY KEY(source_id,revision,page));
        CREATE VIRTUAL TABLE IF NOT EXISTS ocr_fts USING fts5(source_id UNINDEXED,revision UNINDEXED,page UNINDEXED,ocr_revision UNINDEXED,text);
        CREATE TABLE IF NOT EXISTS reader_state(
            source_id TEXT NOT NULL,revision TEXT NOT NULL,position TEXT NOT NULL,
            read_pages TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(source_id,revision)
        );
        CREATE TABLE IF NOT EXISTS reader_origins(
            source_id TEXT NOT NULL,revision TEXT NOT NULL,original_url TEXT NOT NULL,
            final_url TEXT NOT NULL,archive_blob TEXT NOT NULL,member TEXT NOT NULL,
            PRIMARY KEY(source_id,revision)
        );
        CREATE TABLE IF NOT EXISTS import_formats(
            source_id TEXT NOT NULL, revision TEXT NOT NULL, body TEXT NOT NULL,
            PRIMARY KEY(source_id,revision)
        );
        CREATE TABLE IF NOT EXISTS knowledge_graph_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS derivation_revisions(
            id TEXT PRIMARY KEY,record_id TEXT NOT NULL,previous_id TEXT NOT NULL,
            kind TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS derivation_record ON derivation_revisions(record_id,created);
        CREATE TABLE IF NOT EXISTS citation_page_context(
            source_id TEXT NOT NULL,revision TEXT NOT NULL,page INTEGER NOT NULL,digest TEXT NOT NULL,
            PRIMARY KEY(source_id,revision,page)
        );
        CREATE TABLE IF NOT EXISTS source_revisions(
            id TEXT NOT NULL, revision TEXT NOT NULL, origin TEXT NOT NULL, title TEXT NOT NULL,
            kind TEXT NOT NULL, suffix TEXT NOT NULL, blob TEXT NOT NULL, digest TEXT NOT NULL,
            pages INTEGER NOT NULL, ocr_pages TEXT NOT NULL, created REAL NOT NULL,
            updated REAL NOT NULL, text_chars INTEGER NOT NULL, PRIMARY KEY(id,revision)
        );
        CREATE TABLE IF NOT EXISTS revision_pages(
            source_id TEXT NOT NULL, revision TEXT NOT NULL, page INTEGER NOT NULL,
            text TEXT NOT NULL, width REAL NOT NULL, height REAL NOT NULL,
            PRIMARY KEY(source_id,revision,page),
            FOREIGN KEY(source_id,revision) REFERENCES source_revisions(id,revision) ON DELETE CASCADE
        );
        CREATE TRIGGER IF NOT EXISTS source_archive BEFORE DELETE ON sources BEGIN
            INSERT OR IGNORE INTO source_revisions
                SELECT old.id,old.revision,old.origin,old.title,old.kind,old.suffix,old.blob,old.digest,
                    old.pages,old.ocr_pages,old.created,old.updated,
                    coalesce((SELECT sum(length(text)) FROM pages WHERE source_id=old.id),0);
            INSERT OR IGNORE INTO revision_pages(source_id,revision,page,text,width,height)
                SELECT source_id,old.revision,page,text,width,height FROM pages WHERE source_id=old.id;
        END;
    """)
    # One identity belongs to this persistent store, established during schema
    # setup/import rather than by a graph read. Commit before callers BEGIN.
    if db.execute("SELECT 1 FROM knowledge_graph_meta WHERE key='project'").fetchone() is None:
        db.execute("INSERT OR IGNORE INTO knowledge_graph_meta VALUES('project',?)", (uuid.uuid4().hex,))
        db.commit()
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _format_record(db, row):
    value = db.execute("SELECT body FROM import_formats WHERE source_id=? AND revision=?",
                       (row["id"], row["revision"])).fetchone() if db is not None else None
    if value:
        try:
            if not isinstance(value[0], str) or len(value[0]) > 4096:
                raise ValueError("FORMAT_RECEIPT_LIMIT")
            result = json.loads(value[0])
            keys = {"schema", "declared_extension", "declared_format", "identified_format",
                    "identification_basis", "compatibility", "payload_bytes", "payload_sha256",
                    "reader", "parse_status", "reason", "parser_reported_format"}
            expected = DECLARED.get(row["suffix"])
            reader = "QT_PDF" if expected == "PDF" else "PIL_RASTER" if expected in {"PNG", "JPEG", "WEBP"} else "UTF8_TEXT"
            reported = "UTF8_TEXT" if expected == "JSON" else expected
            basis = "STRICT_JSON_PARSED" if expected == "JSON" else "UTF8_DECODED_NO_NUL" if expected == "UTF8_TEXT" else "SIGNATURE_CANDIDATE"
            if (not isinstance(result, dict) or set(result) != keys
                    or result["schema"] != "gg.import-format.v1"
                    or result["payload_sha256"] != row["digest"]
                    or result["declared_extension"] != row["suffix"]
                    or not expected or result["declared_format"] != expected
                    or result["identified_format"] != expected
                    or result["identification_basis"] != basis
                    or result["compatibility"] != "MATCH"
                    or type(result["payload_bytes"]) is not int or not 0 < result["payload_bytes"] <= MAX_FILE_BYTES
                    or result["reader"] != reader or result["parser_reported_format"] != reported
                    or result["parse_status"] != "PARSED" or result["reason"] != ""):
                raise ValueError("FORMAT_RECEIPT_CHANGED")
            return result
        except (ValueError, TypeError, AttributeError, RecursionError):
            return dict(unknown_format(row["suffix"]), parse_status="RECEIPT_DAMAGED")
    return unknown_format(row["suffix"])


def _collection_memberships(db, row):
    from backend.knowledge_collections import memberships
    return memberships(db, row["id"], row["revision"])


def _source(row: sqlite3.Row, db=None) -> dict[str, Any]:
    ocr = json.loads(row["ocr_pages"])
    return {"id": row["id"], "title": row["title"], "kind": row["kind"],
            "format": row["suffix"].lstrip(".").upper(), "pages": row["pages"],
            "origin": row["origin"], "revision": row["revision"], "needs_ocr": ocr,
            "status": "NEEDS_OCR" if ocr else "READY", "format_info": _format_record(db, row)}


def _source_node(source: dict[str, Any]) -> dict[str, Any]:
    return {"id": source["id"], "label": source["title"], "kind": source["kind"],
            "source_count": 1, "summary": ("Importerad bild, utan automatisk tolkning."
                if source["kind"] == "OBJECT" else "Importerad källa med sidreferenser."),
            "source_id": source["id"], "pages": source["pages"],
            "format": source["format"], "revision": source["revision"], "needs_ocr": source["needs_ocr"],
            "format_info": source["format_info"],
            "anchor": source.get("anchor")}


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
            cancelled=None, selection=None) -> dict[str, Any]:
    command = [sys.executable, "-B", "-m", "backend.knowledge_extract",
               "selection" if selection is not None else "render" if output else "extract", str(source)]
    if output:
        command += ["--page", str(page), "--output", str(output)]
    if selection is not None:
        command += ["--page",str(page),"--start",str(selection["start"]),"--end",str(selection["end"])]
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
        result["pages"][0]["first_usable_text_ms"]=result.get("first_usable_text_ms")
        return result["pages"], result["needs_ocr"]
    if suffix in IMAGE_TYPES:
        from PIL import Image
        try:
            with Image.open(blob) as picture:
                if picture.width * picture.height > 40_000_000:
                    raise ValueError("IMAGE_PIXEL_LIMIT")
                picture.verify()
                width, height = picture.size
                interpreted = picture.format
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError("INVALID_IMAGE") from exc
        return [{"page": 1, "text": path.stem, "width": width, "height": height,
                 "interpreted_format": interpreted}], [1]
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


def _asset_bytes(root: Path) -> int:
    total = 0
    for directory in (root / "blobs", root / "rasters"):
        if is_link(directory):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            if is_link(path):
                raise ValueError("LINKED_STORE_NOT_ALLOWED")
            try:
                if path.is_file():
                    total += path.stat().st_size
            except FileNotFoundError:
                continue
    return total


def _store_limit(db, root: Path, extra_bytes: int = 0) -> None:
    """Serialize retained assets and SQLite's logical pages under the writer lock."""
    available = MAX_STORE_BYTES - _asset_bytes(root) - extra_bytes
    page_size = db.execute("PRAGMA page_size").fetchone()[0]
    page_count = db.execute("PRAGMA page_count").fetchone()[0]
    maximum = available // page_size
    if maximum < page_count:
        raise ValueError("LOCAL_STORAGE_LIMIT")
    # FTS can allocate during commit. The pager cap also covers those pages;
    # a failed commit rolls the new source and its archive back together.
    if db.execute("PRAGMA max_page_count=" + str(maximum)).fetchone()[0] > maximum:
        raise ValueError("LOCAL_STORAGE_LIMIT")


def _discard_unreferenced_blob(root: Path, blob: Path) -> None:
    # A commit error may have happened after SQLite committed. Never remove
    # an asset which a fresh committed current/history row still references.
    with _LOCK, _db(root) as db:
        db.execute("BEGIN IMMEDIATE")
        used = db.execute("SELECT 1 FROM sources WHERE blob=? UNION ALL "
                          "SELECT 1 FROM source_revisions WHERE blob=? LIMIT 1", (blob.name, blob.name)).fetchone()
        if not used:
            blob.unlink(missing_ok=True)


def _import_file(path: Path, root: Path, cancelled=None, *, origin=None, title=None, expected_digest=None,
                 digest_reason="WEB_PDF_SOURCE_CHANGED") -> dict[str, Any]:
    suffix = path.suffix.lower()
    if not 0 < path.stat().st_size <= MAX_FILE_BYTES:
        raise ValueError("FILE_SIZE_LIMIT")
    with path.open("rb") as handle:
        before = os.fstat(handle.fileno())
        data = handle.read(MAX_FILE_BYTES + 1)
        after = os.fstat(handle.fileno())
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("FILE_SIZE_LIMIT")
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError("SOURCE_CHANGED_DURING_IMPORT")
    digest, origin = hashlib.sha256(data).hexdigest(), origin or str(path)
    if expected_digest is not None and digest!=expected_digest:raise ValueError(digest_reason)
    # The existing text cap also bounds syntax recognition before json.loads
    # allocates a large object tree. Binary-signature mismatches still receive
    # their distinct format receipt rather than entering a text parser.
    if suffix in TEXT_TYPES and len(data) > 4 * MAX_TEXT_CHARS + 3:
        raise ValueError("TEXT_CHARACTER_LIMIT")
    reader = "QT_PDF" if suffix == ".pdf" else "PIL_RASTER" if suffix in IMAGE_TYPES else "UTF8_TEXT"
    inspection = require_format(inspect_bytes(data, path.name), reader=reader)
    title = title or path.stem
    blobs = root / "blobs"
    blobs.mkdir(exist_ok=True, mode=0o700)
    if is_link(blobs):
        raise ValueError("LINKED_STORE_NOT_ALLOWED")
    with _LOCK, _db(root) as db:
        previous = db.execute("SELECT * FROM sources WHERE origin=?", (origin,)).fetchone()
        if (previous and previous["digest"] == digest and (blobs / previous["blob"]).is_file()
                and not is_link(blobs / previous["blob"])):
            return {"status": "CACHED", "source_id": previous["id"], "title": title,
                    "source_revision": previous["revision"],
                    "pages": previous["pages"], "needs_ocr": json.loads(previous["ocr_pages"]),
                    "format_info": _format_record(db, previous)}
    staged = None
    blob = blobs / (uuid.uuid4().hex + suffix)
    committed = False
    try:
        fd, filename = tempfile.mkstemp(prefix=".import-", suffix=suffix, dir=root)
        staged = Path(filename)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            pages, ocr = _extract(path, staged, data, cancelled=cancelled)
        except ValueError as exc:
            raise FormatError(str(exc), dict(inspection, parse_status="FAILED", reason=str(exc))) from exc
        inspection = dict(inspection, parse_status="PARSED")
        interpreted = pages[0].get("interpreted_format") if pages else None
        if interpreted and interpreted != inspection["identified_format"]:
            raise FormatError("FILE_PARSER_FORMAT_MISMATCH", dict(inspection, parse_status="FAILED",
                parser_reported_format=interpreted, reason="FILE_PARSER_FORMAT_MISMATCH"))
        inspection["parser_reported_format"] = interpreted or ("PDF" if suffix == ".pdf" else "UTF8_TEXT")
        if cancelled and cancelled():
            raise ValueError("CANCELLED")
        if not pages:
            raise ValueError("SOURCE_EMPTY")
        page_terms = [(p["page"], _terms(p["text"])) for p in pages]
        ranked = Counter()
        for _, counter in page_terms:
            ranked.update(counter)
        selected = {term for term, _ in ranked.most_common(MAX_TERMS)}
        with _LOCK, _db(root) as db:
            db.execute("BEGIN IMMEDIATE")
            # Another importer may have committed while extraction ran.
            previous = db.execute("SELECT * FROM sources WHERE origin=?", (origin,)).fetchone()
            if (previous and previous["digest"] == digest and (blobs / previous["blob"]).is_file()
                    and not is_link(blobs / previous["blob"])):
                return {"status": "CACHED", "source_id": previous["id"], "title": title,
                        "source_revision": previous["revision"],
                        "pages": previous["pages"], "needs_ocr": json.loads(previous["ocr_pages"]),
                        "format_info": _format_record(db, previous)}
            if not previous and db.execute("SELECT count(*) FROM sources").fetchone()[0] >= MAX_SOURCES:
                raise ValueError("SOURCE_COUNT_LIMIT")
            current_chars = db.execute("SELECT coalesce(sum(length(text)),0) FROM pages").fetchone()[0]
            historical_chars = db.execute("SELECT coalesce(sum(text_chars),0) FROM source_revisions").fetchone()[0]
            if current_chars + historical_chars + sum(len(p["text"]) for p in pages) > MAX_TOTAL_CHARS:
                raise ValueError("TOTAL_TEXT_LIMIT")
            _store_limit(db, root, len(data))
            source_id = previous["id"] if previous else "source-" + uuid.uuid4().hex
            now = time.time()
            kind = "OBJECT" if suffix in IMAGE_TYPES else "SOURCE"
            if previous:
                # BEFORE DELETE archives metadata/pages in this same transaction.
                db.execute("DELETE FROM sources WHERE id=?", (source_id,))
            imported_revision = uuid.uuid4().hex
            db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
                source_id, origin, title, kind, suffix, blob.name, digest,
                imported_revision, len(pages), json.dumps(ocr),
                previous["created"] if previous else now, now))
            db.execute("INSERT INTO import_formats VALUES(?,?,?)", (source_id, db.execute(
                "SELECT revision FROM sources WHERE id=?", (source_id,)).fetchone()[0],
                json.dumps(inspection, separators=(",", ":"))))
            for item in pages:
                db.execute("INSERT INTO pages(source_id,page,text,width,height) VALUES(?,?,?,?,?)",
                           (source_id, item["page"], item["text"], item["width"], item["height"]))
            for term in sorted(selected):
                existing = db.execute("SELECT id FROM concepts WHERE term=?", (term,)).fetchone()
                concept = existing[0] if existing else "concept-" + uuid.uuid4().hex
                db.execute("INSERT OR IGNORE INTO concepts VALUES(?,?,?)", (concept, term, term))
                for number, counter in page_terms:
                    if counter[term]:
                        db.execute("INSERT INTO mentions VALUES(?,?,?,?)", (concept, source_id, number, counter[term]))
            db.execute("DELETE FROM concepts WHERE NOT EXISTS(SELECT 1 FROM mentions WHERE concept_id=concepts.id)")
            _store_limit(db, root, len(data))
            atomic_replace(staged, blob)
            sync_directory(blobs)
        committed = True
        return {"status": "IMPORTED", "source_id": source_id, "title": title,
                "source_revision": imported_revision,
                "format_info": inspection,
                "pages": len(pages), "needs_ocr": ocr, "first_usable_text_ms":pages[0].get("first_usable_text_ms"),
                "first_usable_image_ms":None, "page_cap":MAX_PAGES}
    except BaseException as error:
        if not committed and blob.exists():
            try:
                _discard_unreferenced_blob(root, blob)
            except (OSError, sqlite3.Error, ValueError):
                error.add_note("The staged blob was retained because committed ownership could not be checked.")
        if isinstance(error, sqlite3.Error) and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
            raise ValueError("LOCAL_STORAGE_LIMIT") from error
        raise
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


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
            item = {"status": "ERROR", "title": path.stem, "reason": reason}
            if isinstance(exc, FormatError): item["format_info"] = exc.inspection
            results.append(item)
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
        item = _citation_impact(db, citation, current)
        checked.append(item)
    unavailable = not checked or any(c["status"] in {"UNAVAILABLE", "CONTEXT_UNVERIFIED"} for c in checked)
    stale = any(c["stale"] for c in checked)
    pending = any(c["status"] == "CONTEXT_PENDING" for c in checked)
    status = ("UNAVAILABLE" if unavailable else "CONTEXT_PENDING" if pending else "STALE" if stale else
              "PROPOSED" if row["relation_type"] == "INTERPRETATION" else "SOURCE_BOUND")
    return {"id": row["id"], "claim": row["claim"], "relation_type": row["relation_type"],
            "status": status, "quote_validation": "QUOTE_IDENTITY_ONLY", "citations": checked,
            "created": row["created"]}


def _relations(db, source_id: str = "", query: str = "", limit: int = 32) -> dict:
    current = {}
    values = [_relation_record(row, db, current) for row in db.execute(
        "SELECT * FROM relations ORDER BY created DESC,id LIMIT ?", (MAX_RELATIONS,))]
    from backend import knowledge_graph
    values.extend(knowledge_graph.relation_records(db))
    values.sort(key=lambda row: (row["created"], row["id"]), reverse=True)
    if source_id:
        values = [r for r in values if any(c["source_id"] == source_id for c in r["citations"])
                  or any(r.get("relation", {}).get(name, {}).get("source_id") == source_id for name in ("subject", "target"))]
    if query:
        folded = query.casefold()
        values = [r for r in values if folded in (r["claim"] + " " + " ".join(
            c.get("source_title", "") + " " + c.get("quote", "") for c in r["citations"])).casefold()]
    counts = {"total": len(values), "stale": sum(r["status"] == "STALE" for r in values),
              "unavailable": sum(r["status"] == "UNAVAILABLE" for r in values),
              "proposed": sum(r["status"] == "PROPOSED" for r in values),
              "context_pending": sum(r["status"] == "CONTEXT_PENDING" for r in values)}
    return {"relations": values[:limit], "relation_counts": counts,
            "relations_limited": len(values) > limit}


def relations(source_id="", query="", *, root=None, limit=32) -> dict[str, Any]:
    """Read declared relationships; citation identity is not a truth judgment."""
    if (not isinstance(source_id, str) or len(source_id) > 160 or
            not isinstance(query, str) or len(query) > 300 or "\0" in source_id + query or
            type(limit) is not int or not 1 <= limit <= 64):
        return _result("ERROR", reason="INVALID_RELATION_FILTER")
    _prepare_stored_contexts(root)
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
        if isinstance(payload.get("citations"), list) and len(payload["citations"]) <= 4:
            for citation in payload["citations"]:_require_native_evidence(citation)
            prepare_contexts(payload["citations"], root=root)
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
                requested_revision = raw.get("revision")
                try:
                    source, _, archived, has_history = _selected_source(db, source_id, requested_revision)
                except ValueError as exc:
                    if requested_revision:
                        raise ValueError("CITATION_SOURCE_CHANGED") from exc
                    raise ValueError("CITATION_SOURCE_NOT_FOUND") from exc
                if not requested_revision and has_history:
                    raise ValueError("CITATION_REVISION_REQUIRED")
                source_page = _selected_page(db, source, page, archived)
                if source_page is None:
                    raise ValueError("CITATION_SOURCE_NOT_FOUND")
                normalize = lambda text: " ".join(text.split())
                if normalize(quote) not in normalize(source_page["text"]):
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
    _prepare_stored_contexts(root)
    with _LOCK, _db(root) as db:
        db.execute("BEGIN")  # Keep row identity and per-hit FTS highlights in one WAL snapshot.
        all_sources = [_source(row, db) for row in db.execute("SELECT * FROM sources ORDER BY updated DESC")]
        hits = []
        words = _SEARCH_WORDS.findall(query)
        matching_words = words[:12]
        query_mode = "ALL_TERMS"
        if words:
            source_kind = kind if kind in {"SOURCE", "OBJECT"} else ""

            def search_rows(terms):
                expression = " AND ".join('"' + word.replace('"', '""') + '"' for word in terms)
                return list(db.execute("""SELECT f.rowid fts_rowid,p.source_id,p.page,p.text,s.title,s.revision FROM page_fts f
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
                             "revision": row["revision"],
                             "text": _excerpt(row["text"], " ".join(matching_words)),
                             "selection": _reader_span(row["text"], matching_words,db=db,table="page_fts",rowid=row["fts_rowid"]),
                             "query_mode": query_mode})
        if matching_words:
            expression=" AND ".join('"'+word.replace('"','""')+'"' for word in matching_words)
            for record in db.execute("""SELECT f.rowid fts_rowid,f.source_id,f.revision,f.page,f.ocr_revision,f.text,s.title FROM ocr_fts f
                JOIN sources s ON s.id=f.source_id AND s.revision=f.revision
                WHERE ocr_fts MATCH ? AND (?='' OR s.kind=?) ORDER BY bm25(ocr_fts),s.id,f.page LIMIT ?""",
                (expression,source_kind,source_kind,max(0,32-len(hits)))):
                span=_reader_span(record['text'],matching_words,db=db,table='ocr_fts',rowid=record['fts_rowid']) or {'location_status':'UNLOCATED'}
                span.update(text_layer='OCR',ocr_revision=record['ocr_revision'])
                hits.append({'node_id':record['source_id'],'source_id':record['source_id'],'revision':record['revision'],
                    'page':int(record['page']),'source_title':record['title'],'text':_excerpt(record['text'],' '.join(matching_words)),
                    'selection':span,'text_layer':'OCR','ocr_revision':record['ocr_revision'],'evidence_label':'OCR – maskinläst text','query_mode':query_mode})
        source_ids = {h["source_id"] for h in hits}
        sources = [s for s in all_sources
                   if (kind not in {"SOURCE", "OBJECT"} or s["kind"] == kind)
                   and (not query or s["id"] in source_ids
                        or query.casefold() in s["title"].casefold())][:128]
        from backend import knowledge_graph
        for source in sources:
            source["anchor"] = knowledge_graph.anchor(db, source["id"], source["revision"])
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
        edges = [edge for edge in knowledge_graph.edges(db) if edge["source"] in node_ids and edge["target"] in node_ids][:MAX_EDGES]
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
        notices.append(f"{ocr_count} sidor saknar originalets textlager. Sidbilder finns; eventuell OCR visas som separat maskinläst text.")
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
    _prepare_stored_contexts(root)
    with _LOCK, _db(root) as db:
        source_row = db.execute("SELECT * FROM sources WHERE id=?", (node_id,)).fetchone()
        if source_row:
            source = _source(source_row, db)
            node = _source_node(source)
            node["collection_memberships"] = _collection_memberships(db, source_row)
            from backend import knowledge_graph
            source["anchor"] = knowledge_graph.anchor(db, source["id"], source["revision"])
            records = list(db.execute("SELECT page,text FROM pages WHERE source_id=? ORDER BY page LIMIT 32", (node_id,)))
            passages = [{"source_id": node_id, "source_title": source["title"],
                         "page": r["page"], "text": _excerpt(r["text"], limit=2000)} for r in records]
            edges = [{"source": r["concept_id"], "target": node_id, "label": "nämns i",
                      "provenance": "EXTRACTED", "concept_label": r["label"]} for r in db.execute(
                        "SELECT DISTINCT m.concept_id,c.label FROM mentions m JOIN concepts c ON c.id=m.concept_id WHERE m.source_id=? ORDER BY c.label LIMIT 48", (node_id,))]
            return _result("DETAIL", node=node, source_id=node_id,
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


def _selected_source(db, source_id, revision):
    if revision is not None and revision != "":
        if not isinstance(revision, str) or len(revision) > 160 or "\0" in revision:
            raise ValueError("INVALID_SOURCE_REVISION")
    else:
        revision = None
    current = db.execute("""SELECT s.*,EXISTS(SELECT 1 FROM source_revisions h WHERE h.id=s.id) has_history
        FROM sources s WHERE s.id=?""", (str(source_id),)).fetchone()
    current_revision = current["revision"] if current else ""
    if revision is None or revision == current_revision:
        if current is None:
            raise ValueError("SOURCE_NOT_FOUND")
        return current, current_revision, False, bool(current["has_history"])
    saved = db.execute("SELECT *,1 has_history FROM source_revisions WHERE id=? AND revision=?",
                       (str(source_id), revision)).fetchone()
    if saved is None:
        raise ValueError("SOURCE_REVISION_NOT_FOUND")
    return saved, current_revision, True, True


def _selected_page(db, row, page, archived):
    if archived:
        return db.execute("SELECT text,page,width,height FROM revision_pages WHERE source_id=? AND revision=? AND page=?",
                          (row["id"], row["revision"], page)).fetchone()
    return db.execute("SELECT text,page,width,height FROM pages WHERE source_id=? AND page=?",
                      (row["id"], page)).fetchone()


def page_image(source_id, page=1, *, root=None, revision=None, selection=None,cancelled=None) -> dict[str, Any]:
    """Open the chosen immutable revision; an unknown revision never falls back."""
    started=time.perf_counter()
    try:
        page = int(page)
        target = _root(root)
        with _LOCK, _db(target) as db:
            db.execute("BEGIN")
            row, current_revision, archived, has_history = _selected_source(db, source_id, revision)
            source = _source(row, db)
            if not 1 <= page <= row["pages"]:
                return _result("ERROR", reason="INVALID_PAGE")
            item = _selected_page(db, row, page, archived)
            if item is None:
                return _result("ERROR", reason="SOURCE_PAGE_NOT_FOUND")
            blob = target / "blobs" / row["blob"]
            selected_revision = row["revision"]
            collection_memberships = _collection_memberships(db, row)
        if is_link(blob):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        if not blob.is_file():
            raise ValueError("SOURCE_ASSET_NOT_FOUND")
        metadata = {"source_id": source_id, "source_title": source["title"], "page": page,
                    "format_info": source["format_info"],
                    "collection_memberships": collection_memberships,
                    "pages": row["pages"], "revision": selected_revision,
                    "current_revision": current_revision, "historical": selected_revision != current_revision,
                    "has_history": has_history, "identity": _reader_identity(row,item),
                    "text": item["text"], "width":item["width"], "height":item["height"],
                    "selection":_reader_selection(item,selection),
                    "needs_ocr":page in source["needs_ocr"], "page_cap":MAX_PAGES,
                    "page_surface":"PDF_DEFAULT_WHITE" if row["suffix"] == ".pdf" else "SOURCE_IMAGE_ALPHA" if source["kind"] == "OBJECT" else "TEXT_FLOW",
                    "layout_notice":"Originalets sidbild bevarar layout. Textextraktion och Markdown är inte layouttrogna.",
                    "memory_rss_bytes":_reader_memory(), "memory_scope":"CALLER_PROCESS_RSS_SAMPLE",
                    "text_ready_ms":round((time.perf_counter()-started)*1000,3)}
        if source["kind"] == "OBJECT":
            return _result("PAGE_READY", image_url=blob.as_uri(), visual_digest=hashlib.sha256(blob.read_bytes()).hexdigest(),
                           cached=True, render_ms=round((time.perf_counter()-started)*1000,3), **metadata)
        if row["suffix"] != ".pdf":
            return _result("TEXT_READY", **metadata)
        rasters = target / "rasters"
        rasters.mkdir(exist_ok=True, mode=0o700)
        if is_link(rasters):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        output = rasters / (str(source_id) + "-" + selected_revision + f"-p{page}.png")
        cached = output.is_file() and not is_link(output)
        if not cached:
            fd, filename = tempfile.mkstemp(prefix=".raster-", suffix=".png", dir=target)
            os.close(fd)
            temporary = Path(filename)
            try:
                rendered=_worker(blob, output=temporary, page=page,cancelled=cancelled)
                metadata["worker_rss_bytes"]=rendered.get("worker_rss_bytes")
                with _LOCK, _db(target) as db:
                    db.execute("BEGIN IMMEDIATE")
                    cached = output.is_file() and not is_link(output)
                    if not cached:
                        _store_limit(db, target, temporary.stat().st_size)
                        atomic_replace(temporary, output)
                    current = db.execute("SELECT revision FROM sources WHERE id=?", (str(source_id),)).fetchone()
                    metadata["current_revision"] = current["revision"] if current else ""
                    metadata["historical"] = selected_revision != metadata["current_revision"]
                    metadata["has_history"] = bool(db.execute(
                        "SELECT 1 FROM source_revisions WHERE id=? LIMIT 1", (str(source_id),)).fetchone())
            finally:
                temporary.unlink(missing_ok=True)
        if metadata["selection"] and "start" in metadata["selection"]:
            region=_worker(blob,page=page,selection=metadata["selection"],cancelled=cancelled)
            if region.get("text")!=metadata["selection"]["quote"]:
                raise ValueError("SOURCE_SPAN_RENDER_MISMATCH")
            metadata["selection"]["rects"]=region["rects"]
        return _result("PAGE_READY", image_url=output.as_uri(), visual_digest=hashlib.sha256(output.read_bytes()).hexdigest(),
                       cached=cached,render_ms=round((time.perf_counter()-started)*1000,3), **metadata)
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def source_page(source_id, page=1, *, root=None, revision=None, selection=None) -> dict[str, Any]:
    """Exact stored page text and context at the explicitly selected revision."""
    try:
        page = int(page)
        with _LOCK, _db(root) as db:
            db.execute("BEGIN")
            try:
                row, current_revision, archived, has_history = _selected_source(db, source_id, revision)
            except ValueError as exc:
                if str(exc) == "SOURCE_NOT_FOUND":
                    return _result("ERROR", reason="SOURCE_PAGE_NOT_FOUND")
                raise
            item = _selected_page(db, row, page, archived)
            if item is None:
                return _result("ERROR", reason="SOURCE_PAGE_NOT_FOUND")
            return _result("PAGE_TEXT", source_id=row["id"], source_title=row["title"],
                format_info=_format_record(db, row),
                collection_memberships=_collection_memberships(db, row),
                page=item["page"], pages=row["pages"], text=item["text"], revision=row["revision"],
                current_revision=current_revision, historical=row["revision"] != current_revision,
                has_history=has_history, needs_ocr=page in json.loads(row["ocr_pages"]),
                identity=_reader_identity(row,item),selection=_reader_selection(item,selection),page_cap=MAX_PAGES,
                original_url=(_reader_origin(db,row) or {}).get("original_url",row["origin"]),
                source_position={"page":item["page"],"start":0,"end":len(item["text"]),"unit":"unicode-codepoints"})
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


# Reader state belongs to this same bounded atlas, scoped by immutable revision.
def _reader_identity(row, item):
    return {"source_id": row["id"], "revision": row["revision"], "page": item["page"],
            "coordinate_space": "page-normalized-top-left", "page_width": item["width"],
            "page_height": item["height"], "original_digest": row["digest"],
            "text_digest": hashlib.sha256(item["text"].encode("utf-8")).hexdigest(),
            "layout": "ORIGINAL_PAGE" if row["suffix"] == ".pdf" or row["kind"] == "OBJECT"
                      else "TEXT_FLOW_NOT_ORIGINAL_LAYOUT"}


def _reader_span(text,terms,*,db=None,table='page_fts',rowid=None):
    """Use SQLite's actual Unicode61 match locations, preserving source bytes.

    Markers are checked against the exact original first. Only injected markers
    are removed; XML/entities/control characters in the source stay unchanged.
    """
    if db is not None:
        if table not in {'page_fts','ocr_fts'} or type(rowid) is not int:return None
        choices=[chr(value) for value in range(1,32)]+[chr(value) for value in range(0xfdd0,0xfdf0)]
        unused=[]
        for marker in choices:
            if marker not in text:unused.append(marker)
            if len(unused)==2:break
        if len(unused)<2:
            unused=[]
            for attempt in range(16):
                value=uuid.uuid4().int
                marker=chr(0xe000+value%0x1900)+chr(0xe000+(value>>16)%0x1900)
                if marker not in text and marker not in unused:unused.append(marker)
                if len(unused)==2:break
        if len(unused)!=2:return None
        first,last=unused
        expression=' AND '.join('"'+word.replace('"','""')+'"' for word in terms)
        column=0 if table=='page_fts' else 4
        row=db.execute('SELECT highlight('+table+','+str(column)+',?,?) marked FROM '+table+' WHERE '+table+' MATCH ? AND rowid=?',
                       (first,last,expression,rowid)).fetchone()
        if row is None:return None
        marked=row['marked']
        # A token occupies at least one source code point; cap marker expansion
        # before parsing and never allocate a regex match list for a long page.
        if not isinstance(marked,str) or len(marked)>len(text)*(1+2*len(first))+128:return None
        if marked.replace(first,'').replace(last,'')!=text:return None
        begin=marked.find(first)
        if begin<0:return None
        end=marked.find(last,begin+len(first))
        if end<0:return None
        quote=marked[begin+len(first):end]
        if not quote or len(quote)>2000 or text[begin:begin+len(quote)]!=quote:return None
        return {'start':begin,'end':begin+len(quote),'quote':quote}
    # Non-FTS callers retain literal behavior, without materializing matches.
    found=None
    for term in terms:
        match=re.search(re.escape(term),text,re.I)
        if match and (found is None or match.start()<found.start()):found=match
    return {'start':found.start(),'end':found.end(),'quote':text[found.start():found.end()]} if found else None


def _reader_selection(item, selection):
    if selection is None:
        return None
    if not isinstance(selection, dict) or set(selection) - {"start", "end", "quote", "rect"}:
        raise ValueError("SOURCE_REGION_INVALID")
    output = {}
    if "start" in selection or "end" in selection:
        start, end = selection.get("start"), selection.get("end")
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(item["text"]) or end-start > 2000:
            raise ValueError("SOURCE_SPAN_INVALID")
        quote = item["text"][start:end]
        if selection.get("quote", quote) != quote:
            raise ValueError("SOURCE_SPAN_MISMATCH")
        output.update(start=start, end=end, quote=quote)
    if "rect" in selection:
        rect = selection["rect"]
        if (not isinstance(rect, list) or len(rect) != 4
                or any(type(n) not in (int, float) or not __import__('math').isfinite(n) for n in rect)):
            raise ValueError("SOURCE_REGION_INVALID")
        x,y,w,h = rect
        if min(x,y) < 0 or min(w,h) <= 0 or x+w > 1 or y+h > 1:
            raise ValueError("SOURCE_REGION_INVALID")
        if item["width"] <= 0 or item["height"] <= 0:
            raise ValueError("SOURCE_REGION_REQUIRES_PAGE_GEOMETRY")
        output["rect"] = rect
    if not output:
        raise ValueError("SOURCE_REGION_INVALID")
    return output


def reader_state(source_id, revision, *, root=None, position=None, read=None):
    """Explicit read marks; rendering/extraction alone never means understood/read."""
    try:
        with _LOCK, _db(root) as db:
            row, current, archived, history = _selected_source(db, source_id, revision)
            if not revision:
                raise ValueError("SOURCE_REVISION_REQUIRED")
            saved = db.execute("SELECT position,read_pages FROM reader_state WHERE source_id=? AND revision=?",
                               (source_id, revision)).fetchone()
            old_position = json.loads(saved["position"]) if saved else None
            reads = set(json.loads(saved["read_pages"])) if saved else set()
            if position is not None:
                if not isinstance(position, dict) or set(position)-{"page","zoom","x","y","text_y","selection"}:
                    raise ValueError("READER_POSITION_INVALID")
                p = position.get("page")
                if type(p) is not int or not 1 <= p <= row["pages"]:
                    raise ValueError("READER_POSITION_INVALID")
                for key, low, high in (("zoom",1,8),("x",0,1),("y",0,1),("text_y",0,1)):
                    value = position.get(key, low)
                    if type(value) not in (int,float) or not __import__('math').isfinite(value) or not low <= value <= high:
                        raise ValueError("READER_POSITION_INVALID")
                if position.get("selection") is not None:
                    selection=position['selection']
                    if selection.get('text_layer')=='OCR':
                        _ocr_selection(_ocr_record(db,source_id,revision,p,selection.get('ocr_revision','')),selection)
                    else:_reader_selection(_selected_page(db,row,p,archived),selection)
                old_position = position
            if read is not None:
                if (not isinstance(read, dict) or type(read.get("page")) is not int
                        or not 1 <= read["page"] <= row["pages"] or type(read.get("read")) is not bool):
                    raise ValueError("READER_READ_MARK_INVALID")
                (reads.add if read["read"] else reads.discard)(read["page"])
            if position is not None or read is not None:
                db.execute("INSERT OR REPLACE INTO reader_state VALUES(?,?,?,?,?)",
                           (source_id,revision,json.dumps(old_position),json.dumps(sorted(reads)),time.time()))
                _store_limit(db,_root(root))
            return _result("READER_STATE",source_id=source_id,revision=revision,position=old_position,
                read_pages=sorted(reads),read=len(reads),remaining=row["pages"]-len(reads),pages=row["pages"],
                page_cap=MAX_PAGES,scope="COMPLETE_IMPORT_OR_REJECTED_AT_CAP",needs_ocr=json.loads(row["ocr_pages"]))
    except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
        return _result("ERROR",reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)


def _zip_preview(path):
    import zipfile
    import struct
    from pathlib import PurePosixPath
    if path.suffix.casefold() != '.zip' or not 0 < path.stat().st_size <= MAX_FILE_BYTES:
        raise ValueError("ZIP_SIZE_LIMIT")
    with path.open('rb') as handle:
        before=os.fstat(handle.fileno());raw=handle.read(MAX_FILE_BYTES+1);after=os.fstat(handle.fileno())
    if len(raw)>MAX_FILE_BYTES or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError('ZIP_CHANGED_DURING_READ')
    inspection = require_format(inspect_bytes(raw, path.name), reader="BOUNDED_ZIP_DIRECTORY")
    digest = hashlib.sha256(raw).hexdigest()
    # Bound central-directory parsing before ZipFile allocates ZipInfo objects.
    # ZIP64/multi-disk archives are outside this explicit small-batch importer.
    stop=raw.rfind(b'PK\x05\x06',max(0,len(raw)-65557))
    if stop<0 or stop+22>len(raw):raise FormatError('ZIP_UNREADABLE', dict(inspection, parse_status="FAILED", reason="ZIP_UNREADABLE"))
    marker,disk,start_disk,on_disk,count,central_size,central_start,comment=struct.unpack_from('<4s4H2LH',raw,stop)
    if (disk or start_disk or on_disk!=count or not 1<=count<=256 or central_size>512*1024
            or central_start+central_size!=stop or stop+22+comment!=len(raw)):
        raise FormatError('ZIP_DIRECTORY_RESOURCE_LIMIT', dict(inspection, parse_status="FAILED", reason="ZIP_DIRECTORY_RESOURCE_LIMIT"))
    cursor,actual_entries=central_start,0
    while cursor<stop:
        if cursor+46>stop or raw[cursor:cursor+4]!=b'PK\x01\x02':raise FormatError('ZIP_UNREADABLE', dict(inspection, parse_status="FAILED", reason="ZIP_UNREADABLE"))
        filename_length,extra_length,comment_length=struct.unpack_from('<3H',raw,cursor+28)
        cursor+=46+filename_length+extra_length+comment_length;actual_entries+=1
        if actual_entries>256:raise FormatError('ZIP_ENTRY_LIMIT', dict(inspection, parse_status="FAILED", reason="ZIP_ENTRY_LIMIT"))
    if cursor!=stop or actual_entries!=count:raise FormatError('ZIP_UNREADABLE', dict(inspection, parse_status="FAILED", reason="ZIP_UNREADABLE"))
    try:
        archive = zipfile.ZipFile(__import__('io').BytesIO(raw))
        entries = archive.infolist()
    except (zipfile.BadZipFile, UnicodeError, NotImplementedError) as exc:
        reason = "ZIP_MEMBER_NAME_INVALID" if isinstance(exc, UnicodeError) else "ZIP_FEATURE_UNSUPPORTED" if isinstance(exc, NotImplementedError) else "ZIP_UNREADABLE"
        raise FormatError(reason, dict(inspection, parse_status="FAILED", reason=reason)) from exc
    with archive:
        if len(entries) > 256:
            raise ValueError("ZIP_ENTRY_LIMIT")
        rows, seen = [], set()
        for info in entries:
            if info.is_dir():
                continue
            name, parts = info.filename, PurePosixPath(info.filename).parts
            reason = ''
            folded = name.casefold()
            if (not name or len(name)>1024 or any(ord(char)<32 for char in name) or '\\' in name or ':' in name or name.startswith('/')
                    or any(p in ('.','..') or p.startswith('.') for p in parts)
                    or (info.external_attr >> 16) & 0o170000 == 0o120000
                    or folded in seen):
                reason = 'ZIP_UNSAFE_OR_DUPLICATE_MEMBER'
            elif info.flag_bits & 1:
                reason = 'ZIP_ENCRYPTED_MEMBER'
            elif info.compress_type not in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED}:
                reason = 'ZIP_COMPRESSION_UNSUPPORTED'
            elif PurePosixPath(name).suffix.casefold() not in SUPPORTED_TYPES:
                reason = 'UNSUPPORTED_FILE_TYPE'
            elif not 0 < info.file_size <= MAX_FILE_BYTES or info.file_size > max(1,info.compress_size)*100:
                reason = 'ZIP_MEMBER_RESOURCE_LIMIT'
            seen.add(folded)
            rows.append({"name":name,"bytes":info.file_size,"compressed_bytes":info.compress_size,
                         "supported":not reason,"reason":reason})
    return digest,raw,rows


def zip_list(path):
    """List before importing; no extraction and no source-store mutation."""
    try:
        digest,raw,rows = _zip_preview(_valid_input(path))
        return _result("ZIP_SELECTION_REQUIRED",archive_digest=digest,members=rows,
                       format_info=dict(inspect_bytes(raw, str(path)), reader="BOUNDED_ZIP_DIRECTORY", parse_status="DIRECTORY_PARSED_MEMBERS_NOT_READ"),
                       limits={"selected_files":MAX_FILES,"archive_bytes":MAX_FILE_BYTES,
                               "expanded_bytes":128*1024*1024,"entries":256,"expansion_ratio":100})
    except (__import__('zipfile').BadZipFile,OSError,ValueError) as exc:
        return _result("ERROR",reason=str(exc) if isinstance(exc,ValueError) else "ZIP_UNREADABLE",
                       **({"format_info": exc.inspection} if isinstance(exc, FormatError) else {}))


def import_zip(path, selected, digest, *, root=None, cancelled=None):
    import zipfile
    import zlib
    try:
        path = _valid_input(path)
        actual,raw,rows = _zip_preview(path)
        if not isinstance(digest,str) or actual != digest:
            raise ValueError("ZIP_CHANGED_SINCE_SELECTION")
        if (not isinstance(selected,list) or not 1 <= len(selected) <= MAX_FILES
                or any(not isinstance(name,str) for name in selected) or len(set(selected)) != len(selected)):
            raise ValueError("ZIP_SELECT_ONE_TO_32_MEMBERS")
        by_name = {row['name']:row for row in rows}
        if any(name not in by_name or not by_name[name]['supported'] for name in selected):
            raise ValueError("ZIP_UNSUPPORTED_SELECTION")
        if sum(by_name[name]['bytes'] for name in selected)>128*1024*1024:
            raise ValueError("ZIP_EXPANDED_LIMIT")
        target = _root(root)
        # Preserve the selected original archive once; member bytes remain separate
        # source originals. No archive member name is used as a filesystem path.
        blobs = target/'blobs'
        blobs.mkdir(exist_ok=True,mode=0o700)
        # Keep names shorter than the existing UUID source blobs on Windows.
        # A digest prefix narrows lookup; full bytes verify a reused archive.
        archive_blob = blobs/(actual[:16]+'-'+uuid.uuid4().hex[:12]+'.zip')
        archive_owned=True
        with _LOCK,_db(target) as db:
            db.execute('BEGIN IMMEDIATE')
            earlier=db.execute('SELECT archive_blob FROM reader_origins WHERE archive_blob LIKE ? LIMIT 1',(actual[:16]+'-%',)).fetchone()
            if earlier:
                candidate=blobs/earlier['archive_blob']
                if candidate.is_file() and not is_link(candidate) and candidate.stat().st_size==len(raw) and candidate.read_bytes()==raw:archive_blob=candidate;archive_owned=False
            if is_link(blobs) or is_link(archive_blob):
                raise ValueError('LINKED_STORE_NOT_ALLOWED')
            if not archive_blob.exists():
                _store_limit(db,target,len(raw))
                fd,tmp = tempfile.mkstemp(prefix='.zip-',dir=target)
                try:
                    with os.fdopen(fd,'wb') as handle:
                        handle.write(raw);handle.flush();os.fsync(handle.fileno())
                    atomic_replace(Path(tmp),archive_blob)
                finally:
                    Path(tmp).unlink(missing_ok=True)
        results=[]
        with zipfile.ZipFile(__import__('io').BytesIO(raw)) as archive, tempfile.TemporaryDirectory(prefix='knowledge-zip-',dir=target) as scratch:
            for index,name in enumerate(selected):
                if cancelled and cancelled():
                    return _result('CANCELLED',results=results)
                local=Path(scratch)/(str(index)+Path(name).suffix.lower())
                try:
                    with archive.open(name) as member,local.open('wb') as out:
                        remaining=by_name[name]['bytes']
                        while True:
                            block=member.read(min(1024*1024,remaining+1))
                            if not block:break
                            remaining-=len(block)
                            if remaining<0:raise ValueError('ZIP_MEMBER_RESOURCE_LIMIT')
                            out.write(block)
                        if remaining:raise ValueError('ZIP_MEMBER_TRUNCATED')
                    item=_import_file(local,target,cancelled=cancelled,
                        origin=str(path)+'!/'+name,title=Path(name).stem)
                    item['member']=name
                    if item['status'] in {'IMPORTED','CACHED'}:
                        with _LOCK,_db(target) as db:
                            revision=db.execute('SELECT revision FROM sources WHERE id=?',(item['source_id'],)).fetchone()[0]
                            db.execute('INSERT OR IGNORE INTO reader_origins VALUES(?,?,?,?,?,?)',
                                (item['source_id'],revision,str(path),str(path),archive_blob.name,name))
                    results.append(item)
                except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,zlib.error) as exc:
                    result = {'status':'ERROR','title':name,'reason':str(exc) if isinstance(exc,ValueError) else 'ZIP_MEMBER_READ_FAILED'}
                    if isinstance(exc, FormatError): result['format_info'] = exc.inspection
                    else: result['format_info'] = dict(unknown_format(Path(name).suffix.lower()),
                        reader="ZIP_MEMBER_READ", parse_status="FAILED", reason=result['reason'])
                    results.append(result)
                finally:
                    local.unlink(missing_ok=True)
        good=sum(item['status'] in {'IMPORTED','CACHED'} for item in results)
        return _result('IMPORTED' if good else 'ERROR',results=results,
            imported=sum(item['status']=='IMPORTED' for item in results),cached=sum(item['status']=='CACHED' for item in results),errors=len(results)-good)
    except (OSError,ValueError,zipfile.BadZipFile,sqlite3.Error) as exc:
        return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else 'ZIP_IMPORT_FAILED',results=[],
            **({"format_info":exc.inspection} if isinstance(exc,FormatError) else {}))
    finally:
        if 'archive_blob' in locals() and archive_owned and archive_blob.exists():
            with _LOCK,_db(target) as db:
                db.execute('BEGIN IMMEDIATE')
                used=db.execute('SELECT 1 FROM reader_origins WHERE archive_blob=? LIMIT 1',(archive_blob.name,)).fetchone()
                if not used:archive_blob.unlink(missing_ok=True)


def import_web_pdf(path, original_url, final_url, *, root=None, cancelled=None, expected_digest=None):
    """Only called by the visible browser's completed-download receipt bridge.

    This function never fetches a URL or substitutes a downloaded HTML error page.
    The URL is provenance; exact quotations use the preserved PDF revision.
    """
    try:
        from urllib.parse import urlsplit
        for url in (original_url,final_url):
            if not isinstance(url,str) or len(url)>4096:raise ValueError('WEB_PDF_URL_INVALID')
            split=urlsplit(url)
            if (split.scheme not in {'http','https'}
                    or not split.hostname or split.username or split.password or split.fragment):
                raise ValueError('WEB_PDF_URL_INVALID')
        local=_valid_input(path)
        if not isinstance(expected_digest,str) or not re.fullmatch('[a-f0-9]{64}',expected_digest):raise ValueError('WEB_PDF_RECEIPT_REQUIRED')
        if local.suffix.lower()!='.pdf':raise ValueError('WEB_DOWNLOAD_NOT_PDF')
        target=_root(root)
        item=_import_file(local,target,cancelled=cancelled,origin=original_url,title=local.stem,expected_digest=expected_digest)
        with _LOCK,_db(target) as db:
            revision=db.execute('SELECT revision FROM sources WHERE id=?',(item['source_id'],)).fetchone()[0]
            db.execute('INSERT OR REPLACE INTO reader_origins VALUES(?,?,?,?,?,?)',
                (item['source_id'],revision,original_url,final_url,'',''))
        return _result('IMPORTED',results=[item],imported=int(item['status']=='IMPORTED'),cached=int(item['status']=='CACHED'),errors=0)
    except (OSError,ValueError,sqlite3.Error) as exc:
        return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else 'WEB_PDF_IMPORT_FAILED',results=[])


def _reader_origin(db,row):
    origin=db.execute('SELECT original_url,final_url,archive_blob,member FROM reader_origins WHERE source_id=? AND revision=?',
                      (row['id'],row['revision'])).fetchone()
    return dict(origin) if origin else None

def _reader_memory():
    try:
        import psutil
        return psutil.Process().memory_info().rss
    except (ImportError,OSError):
        return None



# These are immutable author declarations, in the existing atlas database.
# Neither citation identity nor a responsible-actor declaration establishes truth.
DERIVATION_SCHEMA = "gg.knowledge-derivations.v1"
DERIVATION_KINDS = {"RAW_NOTE", "INTERPRETATION", "GUIDANCE", "DECISION", "SUMMARY", "CONCLUSION", "RELATION_CLAIM"}
MAX_DERIVATION_REVISIONS = 1024
MAX_CONTEXT_PROOFS = 4096
_CONTEXT_READ = threading.local()


@contextmanager
def defer_context_render():
    """Native synchronous reads collect missing proof; their worker supplies it."""
    previous = getattr(_CONTEXT_READ, "pending", None)
    pending = previous if previous is not None else []
    _CONTEXT_READ.pending = pending
    try:
        yield pending
    finally:
        _CONTEXT_READ.pending = previous


def _context_visual(db, row, page):
    """Check only cited pages at the native reader's deterministic resolution.

    Do not open a second writable atlas connection inside this transaction.
    New rasters are temporary; only their small proof is cached in this database.
    """
    target = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent
    blob = target / "blobs" / row["blob"]
    if is_link(blob) or not blob.is_file():
        raise ValueError("SOURCE_ASSET_NOT_FOUND")
    has_cache = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='citation_page_context'").fetchone())
    saved = db.execute("SELECT digest FROM citation_page_context WHERE source_id=? AND revision=? AND page=?",
                       (row["id"], row["revision"], page)).fetchone() if has_cache else None
    if saved and not saved["digest"].startswith("error:"):
        return saved["digest"]
    raster = target / "rasters" / (row["id"] + "-" + row["revision"] + f"-p{page}.png")
    if saved and saved["digest"].startswith("error:") and not raster.is_file():
        raise ValueError("CONTEXT_CHECK_FAILED")
    if has_cache and not saved and db.execute("SELECT count(*) FROM citation_page_context").fetchone()[0] >= MAX_CONTEXT_PROOFS:
        raise ValueError("CONTEXT_PROOF_LIMIT")
    # Rendering and hashing belong to verify_contexts, outside every atlas
    # lock and transaction. A cache miss is never permission to render here.
    raise ValueError("CONTEXT_CHECK_PENDING")


def _page_context(db, row, page):
    signature = {"text": page["text"], "width": page["width"], "height": page["height"],
                 "kind": row["kind"], "suffix": row["suffix"]}
    if row["suffix"] == ".pdf" or row["kind"] == "OBJECT":
        try:
            signature["visual_digest"] = _context_visual(db, row, page["page"])
        except ValueError as exc:
            pending = getattr(_CONTEXT_READ, "pending", None)
            if str(exc) == "CONTEXT_CHECK_PENDING" and pending is not None:
                _, current_revision, _, _ = _selected_source(db, row["id"], None)
                pending.append(dict(source_id=row["id"], revision=row["revision"], page=page["page"],
                                    quote="", current_revision=current_revision))
            raise
    return hashlib.sha256(json.dumps(signature, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _citation_impact(db, citation, cache=None):
    """Exact saved evidence plus changed/unchanged cited-page context.

    Context includes the whole cited page and native page raster where present.
    Equal words alone are never evidence of equal context or equal meaning.
    """
    item = dict(citation) if isinstance(citation, dict) else {}
    try:_require_native_evidence(item)
    except ValueError as exc:return {**item,'status':'UNAVAILABLE','impact':'UNAVAILABLE','stale':True,'meaning':'NOT_INFERRED','reason':str(exc)}
    key = (item.get("source_id"), item.get("revision"), item.get("page"), item.get("quote"))
    if (not isinstance(key[0], str) or not isinstance(key[1], str)
            or type(key[2]) is not int or not isinstance(key[3], str)):
        return {**item, "stale": True, "status": "UNAVAILABLE", "impact": "UNAVAILABLE",
                "reason": "CITATION_IDENTITY_REQUIRED", "meaning": "NOT_INFERRED", "current_revision": ""}
    if cache is not None and key in cache:
        return dict(cache[key])
    item.update(stale=True, status="UNAVAILABLE", impact="UNAVAILABLE", current_revision="",
                revision_changed=False, meaning="NOT_INFERRED", impact_basis="WHOLE_CITED_PAGE_CONTEXT")
    try:
        if not item.get("revision") or type(item.get("page")) is not int or not isinstance(item.get("quote"), str):
            raise ValueError("CITATION_IDENTITY_REQUIRED")
        current, current_revision, _, _ = _selected_source(db, item.get("source_id"), None)
        item["current_revision"] = current_revision
        item["revision_changed"] = current_revision != item["revision"]
        current_page = _selected_page(db, current, item["page"], False)
        saved, _, archived, _ = _selected_source(db, item.get("source_id"), item["revision"])
        saved_page = _selected_page(db, saved, item["page"], archived)
        if saved_page is None or current_page is None:
            raise ValueError("SOURCE_PAGE_NOT_FOUND")
        normalize = lambda text: " ".join(text.split()).casefold()
        if normalize(item["quote"]) not in normalize(saved_page["text"]):
            raise ValueError("CITATION_QUOTE_NOT_ON_PAGE")
        item["quote_preserved"] = normalize(item["quote"]) in normalize(current_page["text"])
        # A same-revision check still establishes the retained quote; the archive
        # is consulted even when a caller supplied an old observation.
        if item["revision_changed"]:
            unchanged = _page_context(db, saved, saved_page) == _page_context(db, current, current_page)
            item.update(stale=not unchanged, status="CURRENT" if unchanged else "STALE",
                        impact="UNCHANGED_CITED_PAGE" if unchanged else "CHANGED_CITED_PAGE")
        else:
            item.update(stale=False, status="CURRENT", impact="SAME_REVISION")
    except (ValueError, OSError, sqlite3.Error) as exc:
        item["reason"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        if item["reason"] == "CONTEXT_CHECK_PENDING":
            item.update(status="CONTEXT_PENDING", impact="CONTEXT_PENDING")
            pending = getattr(_CONTEXT_READ, "pending", None)
            if pending is not None:
                pending.append({k: item[k] for k in ("source_id", "revision", "page", "quote", "current_revision")})
        elif item.get("current_revision") and item["reason"] not in {
                "SOURCE_REVISION_NOT_FOUND", "SOURCE_PAGE_NOT_FOUND", "CITATION_QUOTE_NOT_ON_PAGE"}:
            item.update(status="CONTEXT_UNVERIFIED", impact="CONTEXT_UNVERIFIED")
    if cache is not None:
        cache[key] = dict(item)
    return item


def citation_impact(citation, *, root=None):
    prepare_contexts([citation], root=root)
    with _LOCK, _db(root) as db:
        return _citation_impact(db, citation)


def prepare_contexts(citations, *, root=None, retry=False):
    if getattr(_CONTEXT_READ, "pending", None) is None and isinstance(citations, list):
        return verify_contexts(citations, root=root, retry=retry)


def _prepare_stored_contexts(root, *, notes=False):
    if getattr(_CONTEXT_READ, "pending", None) is not None:
        return
    with _LOCK, _db(root) as db:
        if notes:
            records = list(_derivation_rows(db).values())
            citations = [c for row in records for c in row["citations"]]
            citations.extend({**anchor, "quote": ""} for row in records if "relation" in row
                             for anchor in (row["relation"]["subject"], row["relation"]["target"]))
        else:
            citations = []
            for row in db.execute("SELECT citations FROM relations LIMIT ?", (MAX_RELATIONS,)):
                try:
                    values = json.loads(row["citations"])
                except (ValueError, TypeError):
                    continue
                if isinstance(values, list):
                    citations.extend(c for c in values[:4] if isinstance(c, dict))
    if not notes:
        with _LOCK, _db(root) as db:
            for row in _derivation_rows(db).values():
                if "relation" in row:
                    citations.extend(row["citations"])
                    citations.extend({**row["relation"][name], "quote": ""} for name in ("subject", "target"))
    for offset in range(0, len(citations), 512):
        verify_contexts(citations[offset:offset + 512], root=root)


def verify_contexts(citations, *, root=None, cancelled=None, retry=False):
    """Existing native worker verifies immutable page proofs without holding its UI lock.

    No render runs while the global atlas lock or a SQLite transaction is held.
    Replaced current heads produce superseded receipts, never a current claim.
    """
    target = _root(root)
    receipts = []
    for citation in citations[:512]:
        if cancelled and cancelled():
            break
        if (not isinstance(citation, dict) or not isinstance(citation.get("source_id"), str)
                or not isinstance(citation.get("revision"), str) or type(citation.get("page")) is not int):
            continue
        try:
            with _LOCK, _db(target) as db:
                saved, expected_head, _, _ = _selected_source(db, citation["source_id"], citation["revision"])
                requested_head = citation.get("current_revision") or expected_head
                current, _, _, _ = _selected_source(db, citation["source_id"], None)
                rows = {(row["id"], row["revision"]): dict(row) for row in (saved, current)}
                work = []
                for row in rows.values():
                    if row["suffix"] != ".pdf" and row["kind"] != "OBJECT":
                        continue
                    if _selected_page(db, row, citation["page"], row["revision"] != expected_head) is None:
                        continue
                    cached = db.execute("SELECT digest FROM citation_page_context WHERE source_id=? AND revision=? AND page=?",
                        (row["id"], row["revision"], citation["page"])).fetchone()
                    raster = target / "rasters" / (row["id"] + "-" + row["revision"] + f'-p{citation["page"]}.png')
                    if not cached or (cached["digest"].startswith("error:") and (retry or raster.is_file())):
                        work.append(row)
            for row in work:
                if cancelled and cancelled():
                    break
                blob = target / "blobs" / row["blob"]
                try:
                    if is_link(blob) or not blob.is_file():
                        raise ValueError("SOURCE_ASSET_NOT_FOUND")
                    if row["kind"] == "OBJECT":
                        digest = hashlib.sha256(blob.read_bytes()).hexdigest()
                    else:
                        raster = target / "rasters" / (row["id"] + "-" + row["revision"] + f'-p{citation["page"]}.png')
                        if raster.is_file() and not is_link(raster):
                            digest = hashlib.sha256(raster.read_bytes()).hexdigest()
                        else:
                            with tempfile.TemporaryDirectory(prefix=".citation-context-", dir=target) as scratch:
                                image = Path(scratch) / "page.png"
                                _worker(blob, output=image, page=citation["page"], cancelled=cancelled)
                                digest = hashlib.sha256(image.read_bytes()).hexdigest()
                except (ValueError, OSError) as exc:
                    if cancelled and cancelled():
                        break
                    digest = "error:" + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__)[:120]
                with _LOCK, _db(target) as db:
                    db.execute("BEGIN IMMEDIATE")
                    # The exact immutable revision must still exist. A changed
                    # head does not invalidate this historical proof's identity.
                    _selected_source(db, row["id"], row["revision"])
                    exists = db.execute("SELECT 1 FROM citation_page_context WHERE source_id=? AND revision=? AND page=?",
                        (row["id"], row["revision"], citation["page"])).fetchone()
                    if exists or db.execute("SELECT count(*) FROM citation_page_context").fetchone()[0] < MAX_CONTEXT_PROOFS:
                        _store_limit(db, target)
                        db.execute("INSERT INTO citation_page_context VALUES(?,?,?,?) ON CONFLICT(source_id,revision,page) "
                            "DO UPDATE SET digest=excluded.digest WHERE citation_page_context.digest LIKE 'error:%'",
                            (row["id"], row["revision"], citation["page"], digest))
            with _LOCK, _db(target) as db:
                _, newest, _, _ = _selected_source(db, citation["source_id"], None)
            receipts.append(dict(source_id=citation["source_id"], revision=citation["revision"],
                page=citation["page"], expected_current=requested_head, current_revision=newest,
                status="CONTEXT_CHECKED" if newest == requested_head else "SUPERSEDED"))
        except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
            receipts.append(dict(status="CONTEXT_UNVERIFIED", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__))
    return _result("CONTEXTS_CHECKED", receipts=receipts)


def compare_revisions(payload, *, root=None):
    """Return both original pages together, with an explicit current-revision guard."""
    try:
        if not isinstance(payload, dict):
            raise ValueError("COMPARISON_INVALID")
        _require_native_evidence(payload)
        source_id = _relation_text(payload.get("source_id"), 160, "CITATION_SOURCE_INVALID")
        revision = _relation_text(payload.get("revision"), 160, "CITATION_REVISION_REQUIRED")
        page = payload.get("page")
        if type(page) is not int or not 1 <= page <= MAX_PAGES:
            raise ValueError("CITATION_PAGE_INVALID")
        with _LOCK, _db(root) as db:
            saved_row, current_revision, _, _ = _selected_source(db, source_id, revision)
            if payload.get("expected_current") and payload["expected_current"] != current_revision:
                raise ValueError("COMPARISON_SUPERSEDED")
            saved_url = (_root(root) / "blobs" / saved_row["blob"]).as_uri()
            current_row, _, _, _ = _selected_source(db, source_id, None)
            current_url = (_root(root) / "blobs" / current_row["blob"]).as_uri()
        # Pinned readers can render outside the first transaction. Check the
        # current head again afterward; a late result never presents an old head
        # as current. A missing current page remains explicit alongside the old.
        saved = page_image(source_id, page, root=root, revision=revision)
        current = page_image(source_id, page, root=root, revision=current_revision)
        prepare_contexts([dict(source_id=source_id, revision=revision, page=page)], root=root, retry=True)
        if saved.get("status") == "ERROR":
            raise ValueError(saved.get("reason", "SOURCE_REVISION_NOT_FOUND"))
        saved["original_url"], current["original_url"] = saved_url, current_url
        with _LOCK, _db(root) as db:
            row, newest, _, _ = _selected_source(db, source_id, None)
            if newest != current_revision:
                raise ValueError("COMPARISON_SUPERSEDED")
            quote = payload.get("quote")
            if not isinstance(quote, str) or not quote.strip():
                source, _, archived, _ = _selected_source(db, source_id, revision)
                item = _selected_page(db, source, page, archived)
                quote = item["text"][:2000].strip() if item else ""
            impact = _citation_impact(db, dict(source_id=source_id, revision=revision,
                page=page, quote=quote)) if quote else dict(stale=True, impact="CONTEXT_UNVERIFIED", meaning="NOT_INFERRED")
        return _result("COMPARISON_READY", source_id=source_id, page=page, revision=revision,
            current_revision=current_revision, saved=saved, current=current, impact=impact)
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def _derivation_rows(db):
    return {row["id"]: json.loads(row["body"]) for row in db.execute(
        "SELECT id,body FROM derivation_revisions ORDER BY rowid")}


def _derivation_views(db):
    rows = _derivation_rows(db)
    referenced = {row["previous_id"] for row in rows.values() if row["previous_id"]}
    checked, cache = {}, {}

    for entity_id, row in rows.items():
        citations = [_citation_impact(db, citation, cache) for citation in row["citations"]]
        inputs = [checked[parent] for parent in row["inputs"]]
        pending = any(c["status"] == "CONTEXT_PENDING" for c in citations) or any(p["context_pending"] for p in inputs)
        affected = any(c["stale"] and c["status"] != "CONTEXT_PENDING" for c in citations) or any(p["affected"] for p in inputs)
        if "relation" in row:
            endpoints = [_citation_impact(db, {k: endpoint[k] for k in ("source_id", "revision", "page")} | {"quote": ""}, cache)
                         for endpoint in (row["relation"]["subject"], row["relation"]["target"])]
            pending = pending or any(c["status"] == "CONTEXT_PENDING" for c in endpoints)
            affected = affected or any(c["stale"] and c["status"] != "CONTEXT_PENDING" for c in endpoints)
        has_evidence = bool(citations) or any(p["has_evidence"] for p in inputs)
        value = {**row, "citations": citations, "is_current": entity_id not in referenced,
                 "affected": affected, "has_evidence": has_evidence, "context_pending": pending,
                 "status": "NEEDS_REVIEW" if affected else "CONTEXT_PENDING" if pending else "SOURCE_BOUND" if has_evidence else "UNSOURCED",
                 "truth": "AUTHOR_DECLARATION", "input_impacts": [
                     dict(id=p["id"], affected=p["affected"], status=p["status"]) for p in inputs]}
        checked[entity_id] = value
    return list(checked.values())


def derivations(source_id="", *, root=None):
    try:
        if not isinstance(source_id, str) or len(source_id) > 160:
            raise ValueError("CITATION_SOURCE_INVALID")
        _prepare_stored_contexts(root, notes=True)
        with _LOCK, _db(root) as db:
            values = _derivation_views(db)
            if source_id:
                selected = {v["id"] for v in values if any(c["source_id"] == source_id for c in v["citations"])}
                # Dependents remain visible; an independent source chain does not.
                for value in values:
                    if any(parent in selected for parent in value["inputs"]):
                        selected.add(value["id"])
                values = [value for value in values if value["id"] in selected]
            return _result("DERIVATIONS", revisions=list(reversed(values)), counts={
                "revisions": len(values), "current": sum(v["is_current"] for v in values),
                "affected": sum(v["is_current"] and v["affected"] for v in values)})
    except (ValueError, TypeError, OSError, sqlite3.Error, KeyError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def _checked_derivation(db, payload, rows):
    if not isinstance(payload, dict):
        raise ValueError("DERIVATION_INVALID")
    kind = payload.get("kind")
    if kind not in DERIVATION_KINDS:
        raise ValueError("DERIVATION_KIND_INVALID")
    text = _relation_text(payload.get("text"), 12000, "DERIVATION_TEXT_REQUIRED")
    actor = payload.get("actor")
    if not isinstance(actor, dict) or actor.get("kind") not in {"HUMAN", "SOFTWARE", "AGENT"}:
        raise ValueError("DERIVATION_ACTOR_REQUIRED")
    actor = {"id": _relation_text(actor.get("id"), 160, "DERIVATION_ACTOR_REQUIRED"),
             "label": _relation_text(actor.get("label"), 160, "DERIVATION_ACTOR_REQUIRED"), "kind": actor["kind"]}
    citations, inputs = payload.get("citations", []), payload.get("inputs", [])
    if not isinstance(citations, list) or len(citations) > 8 or not isinstance(inputs, list) or len(inputs) > 8:
        raise ValueError("DERIVATION_REFERENCES_INVALID")
    if any(not isinstance(parent, str) or parent not in rows for parent in inputs) or len(set(inputs)) != len(inputs):
        raise ValueError("DERIVATION_INPUT_NOT_FOUND")
    if not citations and not inputs and kind != "RAW_NOTE":
        raise ValueError("DERIVATION_EVIDENCE_REQUIRED")
    checked = []
    for citation in citations:
        if not isinstance(citation, dict):
            raise ValueError("CITATION_INVALID")
        _require_native_evidence(citation)
        source_id = _relation_text(citation.get("source_id"), 160, "CITATION_SOURCE_INVALID")
        revision = _relation_text(citation.get("revision"), 160, "CITATION_REVISION_REQUIRED")
        page = citation.get("page")
        quote = _relation_text(citation.get("quote"), 2000, "CITATION_QUOTE_INVALID")
        if type(page) is not int or not 1 <= page <= MAX_PAGES:
            raise ValueError("CITATION_PAGE_INVALID")
        source, _, archived, _ = _selected_source(db, source_id, revision)
        source_page = _selected_page(db, source, page, archived)
        if source_page is None or " ".join(quote.split()) not in " ".join(source_page["text"].split()):
            raise ValueError("CITATION_QUOTE_NOT_ON_PAGE")
        checked.append(dict(source_id=source_id, revision=revision, page=page, quote=quote,
                            source_title=source["title"], source_digest=source["digest"], source_origin=source["origin"]))
    result = dict(kind=kind, text=text, actor=actor, citations=checked, inputs=list(inputs))
    if kind == "RELATION_CLAIM":
        from backend import knowledge_graph
        result["relation"] = knowledge_graph.checked_relation(db, payload, checked)
    elif "relation" in payload:
        raise ValueError("GRAPH_RELATION_KIND_REQUIRED")
    return result


def add_derivation(payload, *, root=None):
    try:
        if isinstance(payload, dict) and isinstance(payload.get("citations"), list) and len(payload["citations"]) <= 8:
            for citation in payload["citations"]:_require_native_evidence(citation)
            prepare_contexts(payload["citations"], root=root)
        with _LOCK, _db(root) as db:
            db.execute("BEGIN IMMEDIATE")
            rows = _derivation_rows(db)
            checked = _checked_derivation(db, payload, rows)
            record_id = payload.get("record_id") or "note-" + uuid.uuid4().hex
            previous_id = payload.get("previous_id") or ""
            if not isinstance(record_id, str) or re.fullmatch(r"note-[0-9a-f]{32}", record_id) is None:
                raise ValueError("DERIVATION_RECORD_INVALID")
            previous = [row for row in rows.values() if row["record_id"] == record_id]
            heads = [row for row in previous if row["id"] not in {p["previous_id"] for p in previous}]
            if previous:
                if len(heads) != 1 or previous_id != heads[0]["id"]:
                    raise ValueError("DERIVATION_HEAD_CHANGED")
                if heads[0]["kind"] != checked["kind"]:
                    raise ValueError("DERIVATION_KIND_REQUIRES_SEPARATE_RECORD")
            elif previous_id:
                raise ValueError("DERIVATION_PREVIOUS_NOT_FOUND")
            if len(rows) >= MAX_DERIVATION_REVISIONS:
                raise ValueError("DERIVATION_REVISION_LIMIT")
            revision = {**checked, "id": "derivation-" + uuid.uuid4().hex, "record_id": record_id,
                "previous_id": previous_id, "created": time.time(),
                "activity": {"id": "activity-" + uuid.uuid4().hex, "kind": "REVISE" if previous else "AUTHOR"}}
            body = json.dumps(revision, ensure_ascii=False, sort_keys=True)
            _store_limit(db, _root(root))
            db.execute("INSERT INTO derivation_revisions VALUES(?,?,?,?,?,?)", (
                revision["id"], record_id, previous_id, checked["kind"], body, revision["created"]))
            return _result("DERIVATION_ADDED", revision=revision)
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def export_derivations(*, root=None):
    """Portable native entity/activity/agent graph. No extra app database or ontology required."""
    try:
        _prepare_stored_contexts(root, notes=True)
        with _LOCK, _db(root) as db:
            records = list(_derivation_rows(db).values())
            bundle = _portable_bundle(db, records)
            return _result("PROVENANCE_EXPORTED", bundle=bundle)
    except (ValueError, TypeError, OSError, sqlite3.Error, KeyError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def import_derivations(bundle, *, root=None):
    """Validate complete lineage, bind exact retained originals, then atomically import.

    Exported display graph is checked against canonical records before import.
    A portable bundle never imports source files or manufactures missing evidence.
    """
    try:
        if not isinstance(bundle, dict) or bundle.get("schema") != DERIVATION_SCHEMA:
            raise ValueError("PROVENANCE_SCHEMA_INVALID")
        if len(json.dumps(bundle, ensure_ascii=False).encode("utf-8")) > 8 * 1024 * 1024:
            raise ValueError("PROVENANCE_IMPORT_LIMIT")
        records = bundle.get("records")
        if not isinstance(records, list) or len(records) > MAX_DERIVATION_REVISIONS:
            raise ValueError("PROVENANCE_RECORDS_REQUIRED")
        _prepare_stored_contexts(root, notes=True)
        # Source identities can differ in another store; preflight retained
        # source pages by exact original digest before the atomic import.
        if getattr(_CONTEXT_READ, "pending", None) is None:
            with _LOCK, _db(root) as db:
                imported_contexts = []
                for raw in records:
                    if isinstance(raw, dict) and isinstance(raw.get("citations"), list):
                        references = list(raw["citations"][:8])
                        if raw.get("kind") == "RELATION_CLAIM" and isinstance(raw.get("relation"), dict):
                            references.extend(raw["relation"].get(name, {}) for name in ("subject", "target"))
                        for citation in references:
                            if isinstance(citation, dict):
                                matches = db.execute("SELECT id,revision FROM sources WHERE digest=? UNION ALL "
                                    "SELECT id,revision FROM source_revisions WHERE digest=?", (citation.get("source_digest"),) * 2)
                                imported_contexts.extend(dict(source_id=m["id"], revision=m["revision"], page=citation.get("page")) for m in matches)
            for offset in range(0, len(imported_contexts), 512):
                verify_contexts(imported_contexts[offset:offset + 512], root=root)
        with _LOCK, _db(root) as db:
            db.execute("BEGIN IMMEDIATE")
            known = _derivation_rows(db)
            before_count = len(known)
            pending, seen, original_rows = [], set(), {}
            for raw in records:
                if not isinstance(raw, dict) or set(raw) != ({"id", "record_id", "previous_id", "kind", "text", "actor", "activity", "citations", "inputs", "created"} | ({"relation"} if raw.get("kind") == "RELATION_CLAIM" else set())):
                    raise ValueError("DERIVATION_INVALID")
                entity_id = raw.get("id")
                if not isinstance(entity_id, str) or re.fullmatch(r"derivation-[0-9a-f]{32}", entity_id) is None or entity_id in seen:
                    raise ValueError("PROVENANCE_ENTITY_INVALID")
                seen.add(entity_id)
                original_rows[entity_id] = raw
                if raw.get("previous_id") and raw["previous_id"] not in original_rows:
                    raise ValueError("PROVENANCE_ORDER_INVALID")
                if any(parent not in original_rows or parent == entity_id for parent in raw.get("inputs", [])):
                    raise ValueError("PROVENANCE_ORDER_INVALID")
                citations = []
                for citation in raw.get("citations", []):
                    if not isinstance(citation, dict):
                        raise ValueError("CITATION_INVALID")
                    matches = list(db.execute("SELECT id,revision,origin FROM sources WHERE digest=? UNION ALL "
                        "SELECT id,revision,origin FROM source_revisions WHERE digest=?", (citation.get("source_digest"),) * 2))
                    exact = [match for match in matches if match["origin"] == citation.get("source_origin")]
                    exact_revision = [match for match in matches if (match["id"], match["revision"]) ==
                                      (citation.get("source_id"), citation.get("revision"))]
                    matches = exact_revision or exact or matches
                    if len(matches) != 1:
                        raise ValueError("PROVENANCE_ORIGINAL_MISSING_OR_AMBIGUOUS")
                    citations.append({**citation, "source_id": matches[0]["id"], "revision": matches[0]["revision"]})
                rebound = {**raw, "citations": citations}
                if raw.get("kind") == "RELATION_CLAIM":
                    from backend import knowledge_graph
                    rebound["relation"] = knowledge_graph.bind_relation(db, raw["relation"])
                checked = _checked_derivation(db, rebound, known)
                if raw["text"] != checked["text"] or raw["actor"] != checked["actor"]:
                    raise ValueError("PROVENANCE_RECORD_NOT_CANONICAL")
                record_id, previous_id = raw.get("record_id"), raw.get("previous_id")
                if not isinstance(record_id, str) or re.fullmatch(r"note-[0-9a-f]{32}", record_id) is None:
                    raise ValueError("DERIVATION_RECORD_INVALID")
                if previous_id:
                    parent = known.get(previous_id)
                    if not parent or parent["record_id"] != record_id or parent["kind"] != checked["kind"]:
                        raise ValueError("PROVENANCE_REVISION_INVALID")
                activity = raw.get("activity")
                if (not isinstance(activity, dict) or set(activity) != {"id", "kind"} or not isinstance(activity.get("id"), str)
                        or re.fullmatch(r"activity-[0-9a-f]{32}", activity["id"]) is None
                        or activity.get("kind") != ("REVISE" if previous_id else "AUTHOR")
                        or type(raw.get("created")) not in (int, float)
                        or not 0 < raw["created"] < 10**12):
                    raise ValueError("PROVENANCE_ACTIVITY_INVALID")
                value = {**checked, "id": entity_id, "record_id": record_id, "previous_id": previous_id,
                         "created": raw["created"], "activity": activity}
                existing = known.get(entity_id)
                if existing and existing != value:
                    raise ValueError("PROVENANCE_IMMUTABLE_CONFLICT")
                if not existing:
                    # Preserve a single revision head for every record, never
                    # silently merge two contradictory exported histories.
                    family = [v for v in known.values() if v["record_id"] == record_id]
                    heads = {v["id"] for v in family} - {v["previous_id"] for v in family}
                    if heads != ({previous_id} if previous_id else set()):
                        raise ValueError("PROVENANCE_HEAD_CONFLICT")
                    pending.append(value)
                    known[entity_id] = value
            if len(known) > MAX_DERIVATION_REVISIONS:
                raise ValueError("DERIVATION_REVISION_LIMIT")
            if _portable_bundle(db, records, known) != bundle:
                raise ValueError("PROVENANCE_GRAPH_MISMATCH")
            _store_limit(db, _root(root))
            for value in pending:
                db.execute("INSERT INTO derivation_revisions VALUES(?,?,?,?,?,?)", (
                    value["id"], value["record_id"], value["previous_id"], value["kind"],
                    json.dumps(value, ensure_ascii=False, sort_keys=True), value["created"]))
            return _result("PROVENANCE_IMPORTED", imported=len(known) - before_count, cached=len(records) - len(pending))
    except (ValueError, TypeError, OSError, sqlite3.Error, KeyError, AttributeError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def _portable_bundle(db, records, bound=None):
    """One portable graph projection for export and complete import validation."""
    entities, activities, agents, edges = {}, {}, {}, []
    bound = bound if bound is not None else {r["id"]: r for r in records}
    retained_bytes = len(json.dumps(records, ensure_ascii=False).encode("utf-8"))

    def account(value):
        nonlocal retained_bytes
        retained_bytes += len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        if retained_bytes > 8 * 1024 * 1024:
            raise ValueError("PROVENANCE_EXPORT_LIMIT")

    account(None)
    for record in records:
        entity_id, activity_id = record["id"], record["activity"]["id"]
        actor_key = "actor-" + hashlib.sha256(json.dumps(record["actor"], sort_keys=True).encode()).hexdigest()[:32]
        agents[actor_key] = {"id": actor_key, "declared_actor": record["actor"], "verified_identity": False}
        activities[activity_id] = {"id": activity_id, "kind": record["activity"]["kind"],
            "at": record["created"], "responsible_agent": actor_key}
        entities[entity_id] = {"id": entity_id, "kind": record["kind"], "text": record["text"],
            "record_id": record["record_id"], "truth": "AUTHOR_DECLARATION"}
        if "relation" in record:
            from backend import knowledge_graph
            knowledge_graph.portable(db, entities, edges, record, bound[entity_id], account)
        account(entities[entity_id])
        edges += [dict(kind="GENERATED_BY", source=entity_id, target=activity_id),
                  dict(kind="ASSOCIATED_WITH", source=activity_id, target=actor_key)]
        if record["previous_id"]:
            edges.append(dict(kind="REVISION_OF", source=entity_id, target=record["previous_id"]))
        for parent in record["inputs"]:
            edges += [dict(kind="DERIVED_FROM", source=entity_id, target=parent),
                      dict(kind="USED", source=activity_id, target=parent)]
        for citation, resolved in zip(record["citations"], bound[entity_id]["citations"]):
            source_key = "source-page-" + hashlib.sha256(json.dumps(
                {k: citation[k] for k in ("source_id", "revision", "page", "quote")}, sort_keys=True).encode()).hexdigest()[:32]
            source, _, archived, _ = _selected_source(db, resolved["source_id"], resolved["revision"])
            page = _selected_page(db, source, resolved["page"], archived)
            if page is None:
                raise ValueError("EXPORT_SOURCE_PAGE_UNAVAILABLE")
            source_entity = {"id": source_key, "kind": "SOURCE_PAGE", "citation": citation,
                "text": page["text"], "context_digest": _page_context(db, source, page),
                "context_basis": "WHOLE_CITED_PAGE_AND_NATIVE_RASTER"}
            if source_key not in entities:
                account(source_entity)
            entities[source_key] = source_entity
            edges += [dict(kind="CITED_SOURCE", source=entity_id, target=source_key, quote=citation["quote"]),
                      dict(kind="USED", source=activity_id, target=source_key)]
    bundle = {"schema": DERIVATION_SCHEMA, "records": records, "entities": list(entities.values()),
        "activities": list(activities.values()), "agents": list(agents.values()), "relations": edges,
        "meaning": "NOT_INFERRED", "source_resolution": "FULL_ORIGINAL_DIGEST_AND_EXACT_PAGE_CONTEXT"}
    if len(json.dumps(bundle, ensure_ascii=False).encode("utf-8")) > 8 * 1024 * 1024:
        raise ValueError("PROVENANCE_EXPORT_LIMIT")
    return bundle


MAX_OCR_TOTAL_CHARS=8_000_000

def _ocr_record(db,source_id,revision,page,ocr_revision=''):
    if not ocr_revision:
        head=db.execute('SELECT ocr_revision FROM ocr_heads WHERE source_id=? AND revision=? AND page=?',(source_id,revision,page)).fetchone()
        ocr_revision=head['ocr_revision'] if head else ''
    row=db.execute('SELECT payload FROM ocr_pages WHERE source_id=? AND revision=? AND page=? AND ocr_revision=?',
                   (source_id,revision,page,ocr_revision)).fetchone()
    if not row:raise ValueError('OCR_REVISION_NOT_FOUND' if ocr_revision else 'OCR_NOT_RUN')
    value=json.loads(row['payload'])
    if value['status']!='OCR_READY':raise ValueError('OCR_'+value['status'])
    return value


def _ocr_selection(record,selection):
    if selection is None:return None
    if not isinstance(selection,dict) or selection.get('text_layer','OCR')!='OCR':raise ValueError('OCR_SELECTION_INVALID')
    clean={key:value for key,value in selection.items() if key not in {'text_layer','ocr_revision','location_status','polygons'}}
    if not clean:return {'text_layer':'OCR','ocr_revision':record['ocr_revision'],'location_status':'UNLOCATED'}
    selected=_reader_selection({'text':record['text'],'width':record['width'],'height':record['height']},clean)
    selected.update(text_layer='OCR',ocr_revision=record['ocr_revision'])
    if 'start' in selected:
        matched=[word for word in record['words'] if word['end']>selected['start'] and word['start']<selected['end']]
        rects=[word['rect'] for word in matched]
        if not rects:raise ValueError('OCR_SELECTION_INVALID')
        selected['rects']=rects
        selected['polygons']=[word['polygon'] for word in matched]
    return selected


def ocr_source_page(source_id,page=1,*,root=None,revision=None,selection=None,ocr_revision=''):
    """Explicit derived text; never changes the original page or its identity."""
    base=source_page(source_id,page,root=root,revision=revision)
    if base.get('status')!='PAGE_TEXT':return base
    try:
        with _LOCK,_db(root) as db:
            record=_ocr_record(db,source_id,base['revision'],int(page),ocr_revision or (selection or {}).get('ocr_revision',''))
        if record['original_digest']!=base['identity']['original_digest']:raise ValueError('OCR_SOURCE_MISMATCH')
        return {**base,'original_text':base['text'],'text':record['text'],'text_layer':'OCR',
                'selection':_ocr_selection(record,selection),'ocr':record,
                'original_source_position':{**base['source_position'],'text_layer':'ORIGINAL'},
                'source_position':{'page':int(page),'start':0,'end':len(record['text']),'unit':'unicode-codepoints',
                                   'text_layer':'OCR','ocr_revision':record['ocr_revision']},
                'evidence_label':'OCR – maskinläst härledd text; kontrollera originalets ordregion.'}
    except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
        return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else 'OCR_READ_FAILED')


def ocr_page(source_id,page=1,*,root=None,revision=None,selection=None,ocr_revision='',cancelled=None):
    text=ocr_source_page(source_id,page,root=root,revision=revision,selection=selection,ocr_revision=ocr_revision)
    if text.get('status')!='PAGE_TEXT':return text
    image=page_image(source_id,page,root=root,revision=text['revision'],cancelled=cancelled)
    if image.get('status')!='PAGE_READY':return image
    if image.get('visual_digest')!=text['ocr']['raster_digest']:return _result('ERROR',reason='OCR_RASTER_CHANGED')
    return {**image,'original_text':text['original_text'],'text':text['text'],'selection':text['selection'],
            'source_position':text['source_position'],'original_source_position':text['original_source_position'],
            'text_layer':'OCR','ocr':text['ocr'],'evidence_label':text['evidence_label']}


def recognize_ocr(source_id,page=1,*,root=None,revision=None,language='',cancelled=None):
    """Recognize one selected current textless page, then fence its commit."""
    try:
        page=int(page)
        with _LOCK,_db(root) as db:
            row,current,archived,history=_selected_source(db,source_id,revision)
            if archived:raise ValueError('OCR_SOURCE_CHANGED')
            item=_selected_page(db,row,page,False)
            if item is None:raise ValueError('SOURCE_PAGE_NOT_FOUND')
            if row['kind']!='OBJECT' and item['text'].strip():raise ValueError('OCR_NATIVE_TEXT_PRESERVED')
            pinned=row['revision'];original_digest=row['digest']
        if cancelled and cancelled():raise ValueError('OCR_CANCELLED')
        image=page_image(source_id,page,root=root,revision=pinned,cancelled=cancelled)
        if image.get('status')!='PAGE_READY':raise ValueError(image.get('reason') or 'OCR_RASTER_UNAVAILABLE')
        result=_ocr_worker(local_file_path(image['image_url']),language,cancelled)
        if cancelled and cancelled():raise ValueError('OCR_CANCELLED')
        if result.get('status')=='ERROR':raise ValueError(result.get('reason') or 'OCR_ENGINE_ERROR')
        if result.get('status')=='LANGUAGE_MISSING':
            return _result('LANGUAGE_MISSING',operation='OCR',source_id=source_id,revision=pinned,page=page,**{key:value for key,value in result.items() if key!='status'})
        if result.get('status') not in {'OCR_READY','BLANK','NO_TEXT'}:raise ValueError('OCR_ENGINE_ERROR')
        record={**result,'source_id':source_id,'revision':pinned,'page':page,'original_digest':original_digest,
                'raster_digest':image['visual_digest'],'coordinate_space':'raster-normalized-top-left','text_layer':'OCR'}
        identity=hashlib.sha256(json.dumps(record,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()
        record['ocr_revision']=identity
        encoded=json.dumps(record,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if len(encoded)>4*1024*1024:raise ValueError('OCR_RECORD_LIMIT')
        with _LOCK,_db(root) as db:
            if cancelled and cancelled():raise ValueError('OCR_CANCELLED')
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT revision,digest FROM sources WHERE id=?',(source_id,)).fetchone()
            if not current or current['revision']!=pinned or current['digest']!=original_digest:raise ValueError('OCR_SOURCE_CHANGED')
            existing=db.execute('SELECT 1 FROM ocr_pages WHERE source_id=? AND revision=? AND page=? AND ocr_revision=?',(source_id,pinned,page,identity)).fetchone()
            total=db.execute('SELECT coalesce(sum(text_chars),0) FROM ocr_pages').fetchone()[0]
            if not existing and total+len(record['text'])>MAX_OCR_TOTAL_CHARS:raise ValueError('OCR_TOTAL_TEXT_LIMIT')
            # Serialized publication admission: cancellation already requested
            # here wins; after this boundary the committed result wins.
            if cancelled and cancelled():raise ValueError('OCR_CANCELLED')
            db.execute('INSERT OR IGNORE INTO ocr_pages VALUES(?,?,?,?,?,?,?)',(source_id,pinned,page,identity,encoded,len(record['text']),time.time()))
            db.execute('INSERT OR REPLACE INTO ocr_heads VALUES(?,?,?,?)',(source_id,pinned,page,identity))
            db.execute('DELETE FROM ocr_fts WHERE source_id=? AND revision=? AND page=?',(source_id,pinned,page))
            if record['status']=='OCR_READY':db.execute('INSERT INTO ocr_fts VALUES(?,?,?,?,?)',(source_id,pinned,page,identity,record['text']))
            _store_limit(db,_root(root))
        return _result(record['status'],operation='OCR',source_id=source_id,revision=pinned,page=page,ocr=record,
                       evidence_label='OCR är härledd text; originalet har inte ändrats.')
    except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
        return _result('ERROR',operation='OCR',reason=str(exc) if isinstance(exc,ValueError) else 'OCR_ENGINE_ERROR')


def _ocr_worker(image,language,cancelled):
    command=[sys.executable,'-X','utf8','-B','-m','backend.knowledge_extract','ocr',str(image),'--language',language]
    code,out,err,trigger=run_bounded(command,cwd=PROJECT_ROOT,env={'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'},
        timeout=35,max_output_bytes=4*1024*1024,cancelled=cancelled)
    if trigger!='NONE':return {'status':'ERROR','reason':'OCR_'+trigger}
    try:value=json.loads(out)
    except (ValueError,UnicodeError):return {'status':'ERROR','reason':'OCR_ENGINE_ERROR'}
    return value if isinstance(value,dict) else {'status':'ERROR','reason':'OCR_ENGINE_ERROR'}


def _require_native_evidence(citation):
    if isinstance(citation,dict) and (citation.get('text_layer')=='OCR' or citation.get('ocr_revision')
            or isinstance(citation.get('selection'),dict) and citation['selection'].get('text_layer')=='OCR'):
        raise ValueError('OCR_DERIVED_CITATION_UNSUPPORTED')
