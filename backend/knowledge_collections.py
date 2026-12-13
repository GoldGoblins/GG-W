"""Explicit local collection review before selected originals are indexed.

Manifest fields are source declarations. They grant no access, licensing,
network or action authority. Preview never opens the atlas database or indexes.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import time
import uuid

from backend import knowledge_atlas as atlas
from backend.import_format import inspect_bytes
from backend.platform_files import secure_open, NOFOLLOW, NONBLOCK

SCHEMA = "gg.knowledge-collection.v1"
MAX_MANIFEST = 512 * 1024
MAX_PARTS = 256
MAX_SELECTED_BYTES = 128 * 1024 * 1024
TYPES = {"DOCUMENT", "OBSERVATION", "COMMENT", "REPOST", "SUMMARY", "REFERENCE", "UNKNOWN"}
MAX_CATALOG = 4096
ENTRY_TEXT_LIMITS = dict(key=64, file=4096, origin=4096, owner=512, license=512,
                         access=512, collection_method=512, observation_type=max(map(len, TYPES)))
BIBLIOGRAPHY_TEXT_LIMITS = dict(title=200, identifier=256)
BIBLIOGRAPHY_LIST_LIMITS = dict(authors=(8,160), course_refs=(8,256))
ACCESS_MODES = {"OPEN", "AUTH_REQUIRED", "UNKNOWN"}
MAX_PUBLICATION_YEAR = 9999


def _bibliography(value):
    fields = {"title", "authors", "year", "identifier", "course_refs", "access_mode"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")
    if not _text(value["title"], BIBLIOGRAPHY_TEXT_LIMITS["title"]).strip(): raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")
    _text(value["identifier"], BIBLIOGRAPHY_TEXT_LIMITS["identifier"])
    if value["year"] is not None and (type(value["year"]) is not int or not 1 <= value["year"] <= MAX_PUBLICATION_YEAR):
        raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")
    for key, (count, maximum) in BIBLIOGRAPHY_LIST_LIMITS.items():
        if not isinstance(value[key], list) or len(value[key]) > count:
            raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")
        for item in value[key]:
            if not _text(item, maximum).strip(): raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")
    if _text(value["access_mode"], max(map(len, ACCESS_MODES))) not in ACCESS_MODES:
        raise ValueError("COLLECTION_BIBLIOGRAPHY_INVALID")


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _text(value, maximum=512):
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError("COLLECTION_TEXT_INVALID")
    try: value.encode("utf-8")
    except UnicodeError: raise ValueError("COLLECTION_TEXT_INVALID") from None
    return value


def _bytes(path, maximum):
    fd = secure_open(path, os.O_RDONLY | NOFOLLOW | NONBLOCK | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not 0 < before.st_size <= maximum: raise ValueError("COLLECTION_BYTE_LIMIT")
        raw = stream.read(maximum + 1); after = os.fstat(stream.fileno())
    identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    if identity(before) != identity(after) or len(raw) != before.st_size:
        raise ValueError("COLLECTION_SOURCE_CHANGED")
    return raw


def _entry(row):
    """The same strict declaration schema applies before storage and on reading."""
    fields = set(ENTRY_TEXT_LIMITS)
    if not isinstance(row, dict) or set(row) not in (fields, fields | {"bibliography"}):
        raise ValueError("COLLECTION_ENTRY_INVALID")
    if "bibliography" in row: _bibliography(row["bibliography"])
    for key, maximum in ENTRY_TEXT_LIMITS.items(): _text(row[key], maximum)
    if not row["key"] or row["observation_type"] not in TYPES:
        raise ValueError("COLLECTION_ENTRY_INVALID")
    name = row["file"]
    if name:
        parts = PurePosixPath(name).parts
        if (not parts or name.startswith("/") or "\\" in name or ":" in name
                or any(p in {".", ".."} or p.startswith(".") for p in parts)):
            raise ValueError("COLLECTION_LOCAL_RELATIVE_FILE_REQUIRED")


def _membership_bound():
    # Stored provenance uses _encoded: compact JSON and ensure_ascii=False.
    # Each allowed text character needs at most two JSON characters (a quote
    # or backslash); controls and unencodable surrogates are rejected. Fixed
    # vocabularies and a four-digit-or-null year supply the remaining maxima.
    largest = {key: '"' * maximum for key, maximum in ENTRY_TEXT_LIMITS.items()}
    largest["observation_type"] = max(TYPES, key=len)
    book = {key: '"' * maximum for key, maximum in BIBLIOGRAPHY_TEXT_LIMITS.items()}
    book.update({key: ['"' * maximum] * count for key,(count,maximum) in BIBLIOGRAPHY_LIST_LIMITS.items()})
    book.update(year=MAX_PUBLICATION_YEAR, access_mode=max(ACCESS_MODES,key=len))
    largest["bibliography"] = book
    _entry(largest)
    return len(_encoded(largest).decode("utf-8"))


MAX_MEMBERSHIP_CHARS = _membership_bound()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError("COLLECTION_METADATA_DUPLICATE_FIELD")
        result[key] = value
    return result


def _manifest(path):
    path = atlas._valid_input(path)
    raw = _bytes(path, MAX_MANIFEST)
    try: value = json.loads(raw.decode("utf-8-sig"), parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError): raise ValueError("COLLECTION_MANIFEST_INVALID") from None
    if (not isinstance(value, dict) or set(value) != {"schema", "title", "entries"}
            or value["schema"] != SCHEMA or not isinstance(value["entries"], list)
            or not 1 <= len(value["entries"]) <= MAX_PARTS):
        raise ValueError("COLLECTION_MANIFEST_INVALID")
    _text(value["title"], 200)
    seen = set()
    for row in value["entries"]:
        _entry(row)
        if row["key"] in seen: raise ValueError("COLLECTION_ENTRY_INVALID")
        seen.add(row["key"])
    return path, raw, value


def _prepare(path, selected):
    path, raw, manifest = _manifest(path)
    if (not isinstance(selected, list) or len(selected) > atlas.MAX_FILES
            or any(not isinstance(key, str) for key in selected) or len(set(selected)) != len(selected)):
        raise ValueError("COLLECTION_SELECT_ONE_TO_32")
    selected = sorted(selected)
    known = {row["key"] for row in manifest["entries"]}
    if set(selected) - known: raise ValueError("COLLECTION_SELECTION_UNKNOWN")
    rows = []; used = 0
    for declared in manifest["entries"]:
        row = dict(declared, declaration_status="DECLARED_NOT_VERIFIED", action_authority="NONE",
                   selected=declared["key"] in selected, status="REFERENCE_ONLY", bytes=None,
                   content_sha256=None, reason="", format_info=None)
        if declared["file"]:
            local = path.parent / declared["file"]
            try:
                local = atlas._valid_input(local)
                info = local.stat()
                if not local.is_file(): raise ValueError("REGULAR_FILE_REQUIRED")
                row.update(status="AVAILABLE_NOT_READ", bytes=info.st_size)
                if local.suffix.lower() not in atlas.SUPPORTED_TYPES:
                    row.update(status="UNSUPPORTED", reason="UNSUPPORTED_FILE_TYPE")
                elif not 0 < info.st_size <= atlas.MAX_FILE_BYTES:
                    row.update(status="LIMIT", reason="FILE_SIZE_LIMIT")
                elif row["selected"]:
                    if used + info.st_size > MAX_SELECTED_BYTES: raise ValueError("COLLECTION_SELECTED_BYTE_LIMIT")
                    data = _bytes(local, min(atlas.MAX_FILE_BYTES, MAX_SELECTED_BYTES - used))
                    used += len(data)
                    found = inspect_bytes(data, local.name)
                    row.update(content_sha256=hashlib.sha256(data).hexdigest(), format_info=found,
                               status="REVIEWED_BYTES" if not found["reason"] else "FORMAT_REJECTED", reason=found["reason"])
            except FileNotFoundError:
                row.update(status="MISSING", reason="SOURCE_ASSET_NOT_FOUND")
            except (OSError, ValueError) as exc:
                row.update(status="UNAVAILABLE", reason=str(exc) if isinstance(exc, ValueError) else "INPUT_UNAVAILABLE")
        rows.append(row)
    fingerprint = hashlib.sha256(_encoded({"manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "manifest_path": str(path), "selected": selected, "entries": rows})).hexdigest()
    counts = {}
    for kind in sorted(TYPES):
        group = [row for row in rows if row["observation_type"] == kind]
        if group: counts[kind] = dict(declared=len(group), selected=sum(row["selected"] for row in group),
                                     reviewed_bytes=sum(row["status"] == "REVIEWED_BYTES" for row in group))
    result = dict(schema=SCHEMA, status="COLLECTION_REVIEW", title=manifest["title"], path=str(path),
        manifest_sha256=hashlib.sha256(raw).hexdigest(), review_revision=fingerprint, entries=rows,
        selected=selected, coverage_by_type=counts, indexed_parts=0, source_declarations="NOT_VERIFIED",
        coverage_meaning="PART_COUNTS_NOT_EQUIVALENT_EVIDENCE_OR_CONTENT_UNDERSTANDING",
        limits=dict(parts=MAX_PARTS, selected=atlas.MAX_FILES, selected_bytes=MAX_SELECTED_BYTES),
        network_requests=0, model_calls=0, action_authority="NONE")
    return path, raw, manifest, result


def preview(path, selected=None):
    try: return _prepare(path, [] if selected is None else selected)[3]
    except (OSError, ValueError) as exc:
        return dict(status="ERROR", reason=str(exc) if isinstance(exc, ValueError) else "INPUT_UNAVAILABLE")


def _tables(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS collection_manifests(digest TEXT PRIMARY KEY,body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS collection_batches(id TEXT PRIMARY KEY,review_revision TEXT NOT NULL,
            manifest_digest TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL,title TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS collection_members(batch_id TEXT NOT NULL,part_key TEXT NOT NULL,
            source_id TEXT NOT NULL,source_revision TEXT NOT NULL,body TEXT NOT NULL,
            PRIMARY KEY(batch_id,part_key));
        CREATE TABLE IF NOT EXISTS collection_catalog(manifest_path TEXT NOT NULL,part_key TEXT NOT NULL,
            body TEXT NOT NULL,manifest_digest TEXT NOT NULL,entry_digest TEXT NOT NULL,
            search_text TEXT NOT NULL,present INTEGER NOT NULL,updated REAL NOT NULL,
            source_id TEXT,source_revision TEXT,reading_manifest_digest TEXT,reading_body TEXT,
            PRIMARY KEY(manifest_path,part_key));
    """)
    if "title" not in {row[1] for row in db.execute("PRAGMA table_info(collection_batches)")}:
        db.execute("ALTER TABLE collection_batches ADD COLUMN title TEXT NOT NULL DEFAULT ''")
        db.commit()


def _catalog_write(db, path, manifest, digest, results=()):
    """Only actual import results may attach a reading revision to a reference."""
    path = str(path); now = time.time()
    db.execute("UPDATE collection_catalog SET present=0 WHERE manifest_path=?", (path,))
    for entry in manifest["entries"]:
        body = _encoded(entry).decode("utf-8")
        entry_digest = hashlib.sha256(_encoded(entry)).hexdigest()
        search = " ".join([manifest["title"], entry["key"], entry["origin"], body])
        db.execute("""INSERT INTO collection_catalog
            (manifest_path,part_key,body,manifest_digest,entry_digest,search_text,present,updated)
            VALUES(?,?,?,?,?,?,1,?) ON CONFLICT(manifest_path,part_key) DO UPDATE SET
            body=excluded.body,manifest_digest=excluded.manifest_digest,entry_digest=excluded.entry_digest,
            search_text=excluded.search_text,present=1,updated=excluded.updated""",
            (path,entry["key"],body,digest,entry_digest,search,now))
    if db.execute("SELECT count(*) FROM collection_catalog").fetchone()[0] > MAX_CATALOG:
        raise ValueError("COLLECTION_CATALOG_LIMIT")
    for item in results:
        if item["status"] in {"IMPORTED", "CACHED"}:
            db.execute("""UPDATE collection_catalog SET source_id=?,source_revision=?,
                reading_manifest_digest=?,reading_body=? WHERE manifest_path=? AND part_key=?""",
                (item["source_id"],item["source_revision"],digest,
                 _encoded(item["provenance"]).decode("utf-8"),path,item["part_key"]))


def save(path, manifest_revision, *, root=None):
    """Save declarations explicitly, without inspecting or indexing any fulltext."""
    try:
        path, raw, manifest = _manifest(path)
        digest = hashlib.sha256(raw).hexdigest()
        if not isinstance(manifest_revision, str) or manifest_revision != digest:
            raise ValueError("COLLECTION_MANIFEST_CHANGED")
        target = atlas._root(root); batch_id = "collection-" + uuid.uuid4().hex
        report = dict(status="COLLECTION_CATALOG_SAVED",schema=SCHEMA,path=str(path),title=manifest["title"],
            manifest_sha256=digest,review_revision=digest,batch_id=batch_id,entries=manifest["entries"],
            selected=[],results=[],indexed_parts=0,captured_at=time.time(),history_saved="SAVED",
            source_declarations="NOT_VERIFIED",network_requests=0,model_calls=0,action_authority="NONE")
        with atlas._LOCK, atlas._db(target) as db:
            _tables(db); db.execute("BEGIN IMMEDIATE"); atlas._store_limit(db,target)
            # Bind the reviewed manifest again at the actual write boundary.
            if hashlib.sha256(_bytes(path,MAX_MANIFEST)).hexdigest() != digest:
                raise ValueError("COLLECTION_MANIFEST_CHANGED")
            db.execute("INSERT OR IGNORE INTO collection_manifests VALUES(?,?)",(digest,raw))
            db.execute("INSERT INTO collection_batches VALUES(?,?,?,?,?,?)",(batch_id,digest,digest,
                _encoded(report).decode("utf-8"),report["captured_at"],manifest["title"]))
            _catalog_write(db,path,manifest,digest); atlas._store_limit(db,target)
        return report
    except (OSError,ValueError,sqlite3.Error) as exc:
        return dict(status="ERROR",reason=str(exc) if isinstance(exc,ValueError) else "INPUT_UNAVAILABLE")


def catalog(query="", *, root=None, offset=0, limit=32):
    """Read saved references and retained revisions; never inspect original files."""
    try:
        _text(query,200)
        if type(offset) is not int or not 0 <= offset <= MAX_CATALOG or type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("COLLECTION_CATALOG_PAGE_INVALID")
        with atlas._LOCK, atlas._db(root) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='collection_catalog'").fetchone():
                return dict(status="COLLECTION_CATALOG",entries=[],offset=offset,next_offset=None,total=0)
            where = " WHERE instr(lower(search_text),lower(?))>0"; params = (query,)
            total = db.execute("SELECT count(*) FROM collection_catalog"+where,params).fetchone()[0]
            rows = db.execute("SELECT * FROM collection_catalog"+where+
                " ORDER BY manifest_path,part_key LIMIT ? OFFSET ?",params+(limit,offset)).fetchall()
            entries = []
            for row in rows:
                entry = dict(json.loads(row["body"]),manifest_path=row["manifest_path"],
                    manifest_sha256=row["manifest_digest"],present_in_latest_saved_manifest=bool(row["present"]),
                    declaration_status="DECLARED_NOT_VERIFIED",action_authority="NONE",retained_reading=None)
                if row["source_id"] and row["source_revision"]:
                    original = json.loads(row["reading_body"])
                    available = True
                    try: atlas._selected_source(db,row["source_id"],row["source_revision"])
                    except ValueError: available = False
                    entry["retained_reading"] = dict(source_id=row["source_id"],source_revision=row["source_revision"],
                        manifest_sha256=row["reading_manifest_digest"],provenance=original,available=available,
                        matches_latest_metadata=bool(row["present"]) and
                            hashlib.sha256(_encoded(original)).hexdigest() == row["entry_digest"])
                entries.append(entry)
            return dict(status="COLLECTION_CATALOG",entries=entries,offset=offset,total=total,
                next_offset=offset+limit if offset+limit<total else None,
                metadata_scope="LATEST_EXPLICITLY_SAVED_MANIFEST",source_declarations="NOT_VERIFIED",action_authority="NONE")
    except (OSError,ValueError,sqlite3.Error) as exc:
        return dict(status="ERROR",reason=str(exc) if isinstance(exc,ValueError) else "INPUT_UNAVAILABLE")


def import_selected(path, selected, review_revision, *, root=None, cancelled=None):
    results = []
    try:
        path, raw, manifest, review = _prepare(path, selected)
        if not selected or not isinstance(review_revision, str) or review["review_revision"] != review_revision:
            raise ValueError("COLLECTION_REVIEW_CHANGED")
        chosen = [row for row in review["entries"] if row["selected"]]
        if any(row["status"] != "REVIEWED_BYTES" for row in chosen):
            raise ValueError("COLLECTION_SELECTED_PART_UNAVAILABLE")
        target = atlas._root(root)
        batch_id = "collection-" + uuid.uuid4().hex
        for row in chosen:
            if cancelled and cancelled(): break
            try:
                item = atlas._import_file(path.parent / row["file"], target, cancelled=cancelled,
                    expected_digest=row["content_sha256"], digest_reason="COLLECTION_SOURCE_CHANGED")
                declared = next(entry for entry in manifest["entries"] if entry["key"] == row["key"])
                item.update(part_key=row["key"], provenance=dict(declared))
            except (OSError, ValueError, sqlite3.Error) as exc:
                item = dict(status="ERROR", part_key=row["key"], reason=str(exc) if isinstance(exc, ValueError) else "INPUT_UNAVAILABLE")
            results.append(item)
        report = dict(review, status="COLLECTION_IMPORTED", batch_id=batch_id, results=results,
            imported=sum(item["status"] == "IMPORTED" for item in results),
            cached=sum(item["status"] == "CACHED" for item in results),
            errors=sum(item["status"] == "ERROR" for item in results),
            completed_parts=len(results), pending_parts=len(chosen)-len(results),
            actual_reading_claim="LOCAL_RETAINED_INDEX_NOT_CONTENT_UNDERSTANDING_OR_EXTERNAL_ACCESS_VERIFICATION", captured_at=time.time())
        report["indexed_parts"] = report["imported"] + report["cached"]
        for kind, coverage in report["coverage_by_type"].items():
            keys = {row["key"] for row in chosen if row["observation_type"] == kind}
            coverage["indexed_parts"] = sum(item["part_key"] in keys and item["status"] in {"IMPORTED", "CACHED"} for item in results)
            coverage["failed_parts"] = sum(item["part_key"] in keys and item["status"] == "ERROR" for item in results)
            coverage["needs_ocr_parts"] = sum(item["part_key"] in keys and bool(item.get("needs_ocr")) for item in results)
        if cancelled and cancelled(): report["status"] = "CANCELLED"
        report["history_saved"] = "SAVED"
        with atlas._LOCK, atlas._db(target) as db:
            _tables(db); db.execute("BEGIN IMMEDIATE")
            atlas._store_limit(db, target)
            db.execute("INSERT OR IGNORE INTO collection_manifests VALUES(?,?)", (review["manifest_sha256"], raw))
            db.execute("INSERT INTO collection_batches VALUES(?,?,?,?,?,?)", (batch_id, review_revision,
                review["manifest_sha256"], _encoded(report).decode("utf-8"), report["captured_at"], report["title"]))
            for item in results:
                if item["status"] in {"IMPORTED", "CACHED"}:
                    db.execute("INSERT INTO collection_members VALUES(?,?,?,?,?)", (batch_id, item["part_key"],
                        item["source_id"], item["source_revision"], _encoded(item["provenance"]).decode("utf-8")))
            _catalog_write(db,path,manifest,review["manifest_sha256"],results)
            atlas._store_limit(db, target)
        return report
    except (OSError, ValueError, sqlite3.Error) as exc:
        if "report" in locals():
            return dict(report, status="COLLECTION_RESULT_STORAGE_UNCERTAIN", history_saved="UNKNOWN",
                        reason="COLLECTION_RESULT_STORAGE_UNCERTAIN")
        return dict(status="ERROR", reason=str(exc) if isinstance(exc, ValueError) else "INPUT_UNAVAILABLE", results=results)


def history(batch_id=None, *, root=None, cursor=None):
    with atlas._LOCK, atlas._db(root) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='collection_batches'").fetchone()
        if not exists: return dict(status="COLLECTION_HISTORY", batches=[])
        if batch_id:
            row = db.execute("SELECT body FROM collection_batches WHERE id=?", (str(batch_id),)).fetchone()
            if not row: return dict(status="ERROR", reason="COLLECTION_BATCH_NOT_FOUND")
            result = json.loads(row[0])
            original = db.execute("SELECT body FROM collection_manifests WHERE digest=?", (result["manifest_sha256"],)).fetchone()
            if not original or not isinstance(original[0],bytes) or hashlib.sha256(original[0]).hexdigest()!=result["manifest_sha256"]:
                return dict(status="ERROR",reason="COLLECTION_ORIGINAL_MANIFEST_DAMAGED")
            return dict(result,original_manifest_text=original[0].decode("utf-8"))
        params = (); where = ""
        if cursor:
            anchor = db.execute("SELECT id,created FROM collection_batches WHERE id=?", (str(cursor),)).fetchone()
            if not anchor: return dict(status="ERROR",reason="COLLECTION_HISTORY_CURSOR_INVALID")
            where = " WHERE created<? OR (created=? AND id<?)"
            params = (anchor["created"],anchor["created"],anchor["id"])
        title = "title" if "title" in {row[1] for row in db.execute("PRAGMA table_info(collection_batches)")} else "'' AS title"
        rows = [dict(row) for row in db.execute("SELECT id,created,"+title+",manifest_digest,review_revision FROM collection_batches"+where+" ORDER BY created DESC,id DESC LIMIT 33",params)]
        return dict(status="COLLECTION_HISTORY", batches=rows[:32], next_cursor=rows[31]["id"] if len(rows)>32 else None)


def memberships(db, source_id, revision):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='collection_members'").fetchone(): return []
    rows = db.execute("SELECT batch_id,part_key,body FROM collection_members WHERE source_id=? AND source_revision=? ORDER BY rowid DESC LIMIT 32",
                      (source_id, revision))
    found = []
    for row in rows:
        try:
            if not isinstance(row["body"], str) or len(row["body"]) > MAX_MEMBERSHIP_CHARS: raise ValueError()
            value = json.loads(row["body"], object_pairs_hook=_unique_object,
                parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            _entry(value)
            if value["key"] != row["part_key"]: raise ValueError()
            found.append(dict(value, batch_id=row["batch_id"], declaration_status="DECLARED_NOT_VERIFIED", action_authority="NONE"))
        except (ValueError, TypeError, RecursionError):
            found.append(dict(part_key=row["part_key"], batch_id=row["batch_id"], status="METADATA_DAMAGED"))
    return found
