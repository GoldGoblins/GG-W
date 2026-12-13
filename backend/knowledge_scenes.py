"""Declarative raster scenes with exact page citations and immutable images."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import uuid

from PIL import Image

from backend.application_paths import STATE_ROOT
from backend import knowledge_atlas
from backend import knowledge_timeline
from backend.platform_files import atomic_replace, is_link, secure_open
from backend.platform_support import file_locks

SCHEMA = "gg.knowledge-scene.v1"
MAX_SCENES = 100
MAX_HOTSPOTS = 64
MAX_PIXELS = 24_000_000


def _root(root=None) -> Path:
    path = Path(root) if root is not None else STATE_ROOT / "knowledge-atlas"
    if is_link(path) or is_link(path / "scenes"):
        raise ValueError("LINKED_STORE_NOT_ALLOWED")
    return path


def _text(value, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValueError("SCENE_TEXT_INVALID")
    return value.strip()


def citation_text(value: str) -> str:
    return " ".join(value.split()).casefold()


def _citation(raw: dict, root=None, *, allow_historical=False) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("CITATION_INVALID")
    knowledge_atlas._require_native_evidence(raw)
    source_id = _text(raw.get("source_id"), 160)
    page = raw.get("page")
    if type(page) is not int or not 1 <= page <= 1000:
        raise ValueError("CITATION_PAGE_INVALID")
    quote = _text(raw.get("quote"), 4000)
    source = knowledge_atlas.source_page(source_id, page, root=root,
        revision=raw.get("revision") if allow_historical else None)
    if source.get("status") != "PAGE_TEXT":
        if raw.get("revision") and source.get("reason") == "SOURCE_REVISION_NOT_FOUND":
            raise ValueError("CITATION_SOURCE_CHANGED")
        raise ValueError("CITATION_SOURCE_NOT_FOUND")
    if allow_historical and not raw.get("revision") and source.get("has_history"):
        raise ValueError("CITATION_REVISION_REQUIRED")
    if raw.get("revision") and raw["revision"] != source.get("revision"):
        raise ValueError("CITATION_SOURCE_CHANGED")
    if citation_text(quote) not in citation_text(source.get("text", "")):
        raise ValueError("CITATION_QUOTE_NOT_ON_PAGE")
    return {"source_id": source_id, "source_title": source["source_title"], "page": page,
            "quote": quote, "revision": source.get("revision", "")}


def _store_scene(folder: Path, scene: dict, image_bytes: bytes, asset: Path, identities: dict, root) -> dict:
    from backend import knowledge_objects

    scene_id = "scene-" + uuid.uuid4().hex
    if identities:
        fingerprint = {**scene, "image_url": asset.name}
        fingerprint_bytes = json.dumps(fingerprint, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
        scene_id = "scene-" + hashlib.sha256(fingerprint_bytes).hexdigest()[:32]
    scene["id"] = scene_id
    encoded = json.dumps(scene, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > 1_000_000:
        raise ValueError("SCENE_SIZE_LIMIT")
    destination = folder / (scene_id + ".json")
    lock_fd = secure_open(folder / ".publish.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        file_locks.flock(lock_fd, file_locks.LOCK_EX)
        try:
            for identity in identities.values():
                knowledge_objects.check_kind(identity, root=root)
            if is_link(asset) or is_link(destination):
                raise ValueError("LINKED_STORE_NOT_ALLOWED")
            if identities and destination.exists():
                if destination.stat().st_size > 1_000_000 or json.loads(destination.read_bytes()) != scene:
                    raise ValueError("SCENE_ID_CONFLICT")
            elif len(list(folder.glob("*.json"))) >= MAX_SCENES:
                raise ValueError("SCENE_LIBRARY_FULL")
            for path, content in ((asset, image_bytes), (destination, encoded)):
                if path.exists():
                    continue
                temporary = folder / (uuid.uuid4().hex + ".tmp")
                try:
                    temporary.write_bytes(content)
                    atomic_replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
        finally:
            file_locks.flock(lock_fd, file_locks.LOCK_UN)
    finally:
        os.close(lock_fd)
    return {"status": "SCENE_PUBLISHED", "scene_id": scene_id, "hotspots": len(scene["hotspots"])}


def publish(payload: dict, *, root=None) -> dict:
    """Copy an explicitly selected raster and validate every sourced hotspot.

    This validates citation identity, not whether an illustration accurately
    depicts a physical object. That distinction remains visible in the UI.
    """
    from backend import knowledge_objects

    try:
        if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
            raise ValueError("SCENE_SCHEMA_INVALID")
        title = _text(payload.get("title"), 160)
        image_path = Path(_text(payload.get("image_path"), 4096)).expanduser()
        if image_path.is_symlink() or not image_path.is_file():
            raise ValueError("SCENE_IMAGE_MISSING")
        if image_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError("SCENE_IMAGE_FORMAT_INVALID")
        if image_path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("SCENE_IMAGE_TOO_LARGE")
        with Image.open(image_path) as picture:
            if picture.width * picture.height > MAX_PIXELS or picture.width < 32 or picture.height < 32:
                raise ValueError("SCENE_IMAGE_SIZE_INVALID")
            picture.verify()
        illustrative = payload.get("illustrative") is True
        rows = payload.get("hotspots")
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_HOTSPOTS:
            raise ValueError("SCENE_HOTSPOTS_REQUIRED")
        hotspots, used, identities = [], set(), {}
        whole = knowledge_objects.hotspot_object(payload) if "object" in payload else None
        if whole is not None:
            identities[whole["key"]] = whole
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError("HOTSPOT_INVALID")
            label = _text(row.get("label"), 120)
            key = str(row.get("id") or "part-" + str(index + 1))
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key) or key in used:
                raise ValueError("HOTSPOT_ID_INVALID")
            used.add(key)
            x, y = row.get("x"), row.get("y")
            if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in (x, y)):
                raise ValueError("HOTSPOT_POSITION_INVALID")
            citations = row.get("citations", [])
            if not isinstance(citations, list) or len(citations) > 8:
                raise ValueError("CITATION_LIST_INVALID")
            if not illustrative and not citations:
                raise ValueError("SOURCED_HOTSPOT_NEEDS_CITATION")
            checked = [_citation(citation, root, allow_historical=True) for citation in citations]
            hotspot = {"id": key, "label": label, "x": x, "y": y,
                       "summary": _text(row.get("summary"), 2000), "citations": checked,
                       "node_id": checked[0]["source_id"] if checked else ""}
            identity = knowledge_objects.hotspot_object(row)
            if identity is not None:
                object_key = identity["key"]
                if object_key in identities and identities[object_key]["kind"] != identity["kind"]:
                    raise ValueError("OBJECT_KIND_CONFLICT")
                identities[object_key] = identity
                hotspot.update(object=identity, object_key=object_key)
            hotspots.append(hotspot)
        timeline = None
        if "timeline" in payload:
            timeline = knowledge_timeline.validate(payload["timeline"], hotspot_ids=used,
                illustrative=illustrative, citation_check=lambda row: _citation(row, root, allow_historical=True))
        folder = _root(root) / "scenes"
        folder.mkdir(parents=True, exist_ok=True)
        image_bytes = image_path.read_bytes()
        digest = hashlib.sha256(image_bytes).hexdigest()
        asset = folder / (digest + image_path.suffix.lower())
        scene = {"schema": SCHEMA, "title": title,
                 "image_url": asset.resolve().as_uri(), "illustrative": illustrative,
                 "hotspots": hotspots, "model_calls": 0}
        if whole is not None:
            scene.update(object=whole, object_key=whole["key"])
        if timeline is not None:
            scene["timeline"] = timeline
        return _store_scene(folder, scene, image_bytes, asset, identities, root)
    except (OSError, ValueError, TypeError, SyntaxError, Image.DecompressionBombError) as exc:
        return {"status": "ERROR", "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__}


def read(scene_id: str, *, root=None) -> dict:
    from backend import knowledge_objects

    if not re.fullmatch(r"scene-[0-9a-f]{32}", str(scene_id)):
        return {"status": "ERROR", "reason": "SCENE_NOT_FOUND"}
    try:
        path = _root(root) / "scenes" / (scene_id + ".json")
        if path.is_symlink() or path.stat().st_size > 1_000_000:
            raise ValueError("SCENE_INVALID")
        scene = json.loads(path.read_text(encoding="utf-8"))
        stale = False
        context_pending = False
        citations = []
        if "object" in scene:
            try:
                whole = knowledge_objects.hotspot_object(scene)
                scene.update(object=whole, object_key=whole["key"])
            except ValueError:
                scene.pop("object", None)
                scene.pop("object_key", None)
        for hotspot in scene["hotspots"]:
            citations.extend(hotspot.get("citations", []))
            try:
                identity = knowledge_objects.hotspot_object(hotspot)
            except ValueError:
                identity = None
            if identity is not None:
                hotspot.update(object=identity, object_key=identity["key"])
        hotspot_citations = {id(citation) for citation in citations}
        if "timeline" in scene:
            scene["timeline"] = knowledge_timeline.validate(scene["timeline"],
                hotspot_ids={row["id"] for row in scene["hotspots"]},
                illustrative=scene["illustrative"], require_revisions=True)
            citations.extend(scene["timeline"]["citations"])
            for indicator in scene["timeline"]["indicators"]:
                citations.extend(indicator["citations"])
        for citation in citations:
            try:
                impact = knowledge_atlas.citation_impact(citation, root=root)
                context_pending = context_pending or impact["status"] == "CONTEXT_PENDING"
                if impact["stale"]:
                    raise ValueError("CITATION_CONTEXT_CHANGED")
                if isinstance(citation, dict) and id(citation) in hotspot_citations:
                    citation["stale"] = False
            except ValueError:
                if isinstance(citation, dict) and id(citation) in hotspot_citations:
                    citation["stale"] = True
                stale = True
        scene["stale"] = stale
        scene["context_pending"] = context_pending
        if stale:
            scene["notice"] = "Källmaterialet har ändrats. Kontrollera bildens hänvisningar på nytt."
        if context_pending:
            scene["notice"] = "Sidkontext kontrolleras i bakgrunden. Använd inte tolkningen innan kontrollen är klar."
        return {"status": "SCENE_READY", "scene": scene}
    except (OSError, ValueError, TypeError, KeyError):
        return {"status": "ERROR", "reason": "SCENE_NOT_FOUND"}


def state_at(scene_id: str, time_seconds, *, root=None) -> dict:
    """Explicit seek through the same checked scene and its cited schedule."""
    result = read(scene_id, root=root)
    if result["status"] != "SCENE_READY":
        return result
    scene = result["scene"]
    if scene.get("stale"):
        return {"status": "SCENE_STALE", "scene_id": scene_id, "stale": True,
                "notice": scene["notice"], "model_calls": 0}
    if "timeline" not in scene:
        return {"status": "ERROR", "reason": "SCENE_TIMELINE_NOT_FOUND"}
    try:
        state = knowledge_timeline.state_at(scene["timeline"], time_seconds)
        return {"status": "SCENE_STATE", "scene_id": scene_id, "stale": False, **state}
    except (TypeError, ValueError) as exc:
        return {"status": "ERROR", "reason": str(exc) if isinstance(exc, ValueError) else "TIMELINE_INVALID"}


def list_scenes(*, root=None) -> list[dict]:
    try:
        folder = _root(root) / "scenes"
    except ValueError:
        return []
    rows = []
    for path in sorted(folder.glob("scene-*.json"))[:MAX_SCENES]:
        try:
            if path.is_symlink() or path.stat().st_size > 1_000_000:
                continue
            scene = json.loads(path.read_text(encoding="utf-8"))
            rows.append({"id": scene["id"], "title": scene["title"],
                         "illustrative": scene["illustrative"], "hotspot_count": len(scene["hotspots"])})
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return rows
