"""Bounded repository read sets, without importing or executing target code.

A file inventory is not a semantic code review. Revision and URL metadata are
caller declarations; content fingerprints bind only the files actually read.
"""
from __future__ import annotations

from collections import Counter, deque
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
from urllib.parse import urlsplit

from backend.platform_files import NONBLOCK, NOFOLLOW, is_link, secure_open

SCHEMA = "gg.research-repository.v1"
MAX_ENTRIES = 20_000
MAX_FILES = 1024
MAX_FILE_BYTES = 2 * 1024**2
MAX_TOTAL_BYTES = 32 * 1024**2
MAX_REPORT_BYTES = 512 * 1024
MAX_SECONDS = 15
MAX_DEPTH = 32

LANGUAGES = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".vue": "Vue", ".svelte": "Svelte", ".qml": "QML",
    ".c": "C", ".h": "C/C++ header", ".cc": "C++", ".cpp": "C++",
    ".cxx": "C++", ".hpp": "C++", ".rs": "Rust", ".go": "Go",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".cs": "C#",
    ".php": "PHP", ".rb": "Ruby", ".swift": "Swift", ".lua": "Lua",
    ".gd": "GDScript", ".sh": "Shell", ".ps1": "PowerShell",
    ".bat": "Batch", ".cmd": "Batch", ".glsl": "GLSL", ".vert": "GLSL",
    ".frag": "GLSL", ".wgsl": "WGSL", ".cu": "CUDA", ".cuh": "CUDA",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".sql": "SQL",
}
SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv",
             "venv", "vendor", "target", "build", "dist", ".cache"}
PRIVATE_NAME = re.compile(r"(?i)(?:^\.env(?:\.|$)|credential|password|private.?key|"
                          r"^(?:auth|secrets?)(?:\.|$)|\.(?:pem|key|p12|pfx)$)")
MANIFESTS = {
    "package.json": "npm", "package-lock.json": "npm lock",
    "yarn.lock": "Yarn lock", "pnpm-lock.yaml": "pnpm lock",
    "bun.lock": "Bun lock", "bun.lockb": "Bun lock",
    "pyproject.toml": "Python", "requirements.txt": "Python",
    "Pipfile": "Python", "Pipfile.lock": "Python lock", "poetry.lock": "Python lock",
    "uv.lock": "Python lock", "Cargo.toml": "Cargo", "Cargo.lock": "Cargo lock",
    "go.mod": "Go", "go.sum": "Go checksums", "pom.xml": "Maven",
    "build.gradle": "Gradle", "build.gradle.kts": "Gradle",
    "composer.json": "Composer", "composer.lock": "Composer lock",
    "Gemfile": "Ruby", "Gemfile.lock": "Ruby lock", "CMakeLists.txt": "CMake",
    "Makefile": "Make", ".gitmodules": "Git submodules",
}


def _result(status, **values):
    return {"schema": SCHEMA, "status": status, "target_executed": False,
            "network": "NONE", "action_authority": "NONE", **values}


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _reason(exc):
    value = str(exc)
    return value if re.fullmatch(r"[A-Z_]{1,100}", value) else type(exc).__name__


def _root(raw):
    value = os.fspath(raw)
    if not value or "://" in value or value.startswith(("\\\\", "//")):
        raise ValueError("LOCAL_REPOSITORY_DIRECTORY_REQUIRED")
    target = Path(value).expanduser()
    if ".." in target.parts:
        raise ValueError("REPOSITORY_PARENT_TRAVERSAL")
    target = target.absolute()
    if any(is_link(p) for p in [target, *target.parents]):
        raise ValueError("LINKED_REPOSITORY_REJECTED")
    if not target.is_dir():
        raise ValueError("LOCAL_REPOSITORY_DIRECTORY_REQUIRED")
    return target.resolve(strict=True)


def _parents_unchanged(path, base):
    if not path.is_relative_to(base):
        raise ValueError("REPOSITORY_PATH_ESCAPE")
    for item in [path, *path.parents]:
        if is_link(item):
            raise ValueError("REPOSITORY_LINK_CHANGED")
        if item == base:
            return
    raise ValueError("REPOSITORY_PATH_ESCAPE")


def _read(path, base, observed, allowance):
    _parents_unchanged(path, base)
    fd = secure_open(path, os.O_RDONLY | NOFOLLOW | NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("REGULAR_SINGLE_LINK_FILE_REQUIRED")
        if _identity(before) != _identity(observed):
            raise ValueError("REPOSITORY_FILE_CHANGED")
        if before.st_size > allowance:
            raise ValueError("REPOSITORY_FILE_OR_BYTE_LIMIT")
        data = stream.read(allowance + 1)
        after = os.fstat(stream.fileno())
    _parents_unchanged(path, base)
    if (len(data) > allowance or _identity(before) != _identity(after)
            or _identity(after) != _identity(path.stat(follow_symlinks=False))):
        raise ValueError("REPOSITORY_FILE_CHANGED")
    if b"\0" in data:
        raise ValueError("BINARY_CONTENT_NOT_READ_AS_SOURCE")
    return data, data.decode("utf-8-sig", errors="strict")


def _license_hints(text):
    """Recognized text hints, never a legal conclusion about the whole tree."""
    lower = " ".join(text.casefold().split())
    patterns = {
        "MIT": "permission is hereby granted, free of charge",
        "Apache-2.0": "apache license version 2.0",
        "AGPL-3.0": "gnu affero general public license",
        "GPL": "gnu general public license",
        "CC-BY-SA-4.0": "attribution-sharealike 4.0",
        "BSD": "redistribution and use in source and binary forms",
    }
    return sorted(name for name, phrase in patterns.items() if phrase in lower)


def audit(path, *, source_url="", source_revision="", cancelled=None):
    """Read eligible source/manifests/licenses with explicit coverage and bounds.

    No git command, package manager, hook, source import or target process runs.
    The selected snapshot must remain stable; this is not a hostile-filesystem
    sandbox. Hidden/private/dependency/build trees are excluded and reported.
    """
    try:
        base = _root(path)
        if not isinstance(source_url, str) or len(source_url) > 1000:
            raise ValueError("REPOSITORY_SOURCE_URL_INVALID")
        if source_url:
            url = urlsplit(source_url)
            if (url.scheme != "https" or not url.hostname or url.username or url.password
                    or url.query or url.fragment or any(ord(c) < 32 for c in source_url)):
                raise ValueError("REPOSITORY_SOURCE_URL_INVALID")
        if (not isinstance(source_revision, str) or
                (source_revision and re.fullmatch(r"[0-9a-fA-F]{40,64}", source_revision) is None)):
            raise ValueError("REPOSITORY_REVISION_INVALID")
        initial = base.stat()
        deadline = time.monotonic() + MAX_SECONDS
        queue = deque([(base, 0, (initial.st_dev, initial.st_ino))])
        files, licenses, manifests = [], [], []
        omitted, languages = Counter(), Counter()
        entries_seen = total = 0
        incomplete = False
        stop = False
        while queue and not stop:
            if cancelled and cancelled():
                return _result("CANCELLED")
            if time.monotonic() >= deadline:
                omitted["TIME_LIMIT"] += 1
                incomplete = True
                break
            folder, depth, expected_dir = queue.popleft()
            _parents_unchanged(folder, base)
            info = folder.stat()
            if (info.st_dev, info.st_ino) != expected_dir:
                raise ValueError("REPOSITORY_DIRECTORY_CHANGED")
            selected = []
            with os.scandir(folder) as scan:
                for entry in scan:
                    if cancelled and cancelled():
                        return _result("CANCELLED")
                    entries_seen += 1
                    if entries_seen > MAX_ENTRIES or time.monotonic() >= deadline:
                        omitted["ENTRY_OR_TIME_LIMIT"] += 1
                        incomplete = stop = True
                        break
                    selected.append(entry)
            for entry in sorted(selected, key=lambda e: e.name):
                if cancelled and cancelled():
                    return _result("CANCELLED")
                if time.monotonic() >= deadline:
                    omitted["TIME_LIMIT"] += 1
                    incomplete = stop = True
                    break
                candidate = folder / entry.name
                relative = candidate.relative_to(base).as_posix()
                # Windows DirEntry.stat caches incomplete inode/device fields.
                # Read identity through Path.stat before comparing file handles.
                metadata = candidate.stat(follow_symlinks=False)
                if is_link(candidate):
                    omitted["LINKED_ENTRY"] += 1
                    incomplete = True
                    continue
                if stat.S_ISDIR(metadata.st_mode):
                    if PRIVATE_NAME.search(entry.name):
                        omitted["PRIVATE_SUBTREE"] += 1
                    elif (entry.name.casefold() in SKIP_DIRS or entry.name.startswith(".")
                            or entry.name.casefold().startswith(".venv-")):
                        omitted["EXCLUDED_SUBTREE"] += 1
                    elif depth >= MAX_DEPTH:
                        omitted["DEPTH_LIMIT"] += 1
                        incomplete = True
                    else:
                        queue.append((candidate, depth + 1, (metadata.st_dev, metadata.st_ino)))
                    continue
                if not stat.S_ISREG(metadata.st_mode):
                    omitted["NON_REGULAR_ENTRY"] += 1
                    incomplete = True
                    continue
                if PRIVATE_NAME.search(entry.name) or (entry.name.startswith(".") and entry.name != ".gitmodules"):
                    omitted["PRIVATE_OR_HIDDEN_FILE"] += 1
                    continue
                license_file = entry.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))
                ecosystem = MANIFESTS.get(entry.name, "")
                language = LANGUAGES.get(candidate.suffix.lower(), "")
                if not (license_file or ecosystem or language):
                    omitted["NON_SOURCE_FILE"] += 1
                    continue
                if len(files) >= MAX_FILES or total >= MAX_TOTAL_BYTES:
                    omitted["FILE_OR_TOTAL_BYTE_LIMIT"] += 1
                    incomplete = stop = True
                    break
                try:
                    data, text = _read(candidate, base, metadata,
                                       min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - total))
                except (ValueError, UnicodeError, OSError) as exc:
                    omitted[_reason(exc)] += 1
                    incomplete = True
                    continue
                if cancelled and cancelled():
                    return _result("CANCELLED")
                total += len(data)
                row = {"file": relative, "bytes": len(data),
                       "revision": hashlib.sha256(data).hexdigest(),
                       "lines": text.count("\n") + int(bool(text) and not text.endswith("\n")),
                       "kind": "LICENSE" if license_file else "MANIFEST" if ecosystem else "SOURCE"}
                if language:
                    row["language"] = language
                    languages[language] += 1
                files.append(row)
                if license_file:
                    licenses.append({"file": relative, "text_hints": _license_hints(text)})
                if ecosystem:
                    manifests.append({"file": relative, "ecosystem": ecosystem})
                if time.monotonic() >= deadline:
                    omitted["TIME_LIMIT"] += 1
                    incomplete = stop = True
                    break
        if cancelled and cancelled():
            return _result("CANCELLED")
        if time.monotonic() >= deadline and not stop:
            omitted["TIME_LIMIT"] += 1
            incomplete = True
        if (base.stat().st_dev, base.stat().st_ino) != (initial.st_dev, initial.st_ino):
            raise ValueError("REPOSITORY_DIRECTORY_CHANGED")
        files.sort(key=lambda row: row["file"])
        binding = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        result = _result("INCOMPLETE" if incomplete else "AUDIT_READY", root=str(base),
                         source_url=source_url, source_revision=source_revision,
                         revision_provenance="CALLER_DECLARED" if source_revision else "UNKNOWN",
                         read_set_fingerprint=binding, files=files,
                         counts={"entries_seen": entries_seen, "files_read": len(files),
                                 "bytes_read": total, "languages": dict(sorted(languages.items()))},
                         licenses=licenses, dependency_manifests=manifests,
                         omissions=dict(sorted(omitted.items())), pending_directories=len(queue),
                         coverage={"selected_scope_read": not incomplete,
                                   "semantic_review_performed": False,
                                   "whole_repository_reviewed": False,
                                   "excluded_subtree_file_counts": None},
                         limits={"entries": MAX_ENTRIES, "files": MAX_FILES,
                                 "file_bytes": MAX_FILE_BYTES, "total_bytes": MAX_TOTAL_BYTES,
                                 "seconds": MAX_SECONDS, "depth": MAX_DEPTH},
                         limitations=["Static file read set, not semantic or behavioral verification.",
                                      "Caller-supplied revision is not verified against git or a remote.",
                                      "License text hints have file scope; mixed or absent licenses require review.",
                                      "Manifests are inventoried; packages are not installed or resolved.",
                                      "Excluded subtrees and non-source files are not fully enumerated.",
                                      "Use a stable snapshot; this is not a hostile-filesystem sandbox."])
        if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_REPORT_BYTES:
            return _result("ERROR", reason="REPOSITORY_REPORT_SIZE_LIMIT")
        return result
    except (OSError, ValueError, TypeError) as exc:
        return _result("ERROR", reason=_reason(exc))
