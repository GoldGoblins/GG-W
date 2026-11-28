"""Bounded, deterministic Python source maps. No imports or target execution."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from backend import knowledge_atlas
from backend.platform_files import atomic_replace, is_link

SCHEMA = "gg.knowledge-code-map.v1"
MAX_FILES = 1000
MAX_ENTRIES = 20000
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_DEFINITIONS = 30000
MAX_IMPORTS = 30000
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
MAX_PART_BYTES = 1_600_000


def _result(status, **values):
    return {"schema": SCHEMA, "status": status, "model_calls": 0,
            "target_executed": False, **values}


class _Structure(ast.NodeVisitor):
    def __init__(self):
        self.definitions = []
        self.imports = []
        self.scope = []
        self.conditional = 0

    def _definition(self, node, kind):
        self.definitions.append({"name": ".".join(self.scope + [node.name]), "kind": kind,
                                 "line": node.lineno, "end_line": node.end_lineno})
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node):
        self._definition(node, "CLASS")

    def visit_FunctionDef(self, node):
        self._definition(node, "FUNCTION")

    def visit_AsyncFunctionDef(self, node):
        self._definition(node, "ASYNC_FUNCTION")

    def _conditional(self, node):
        self.conditional += 1
        self.generic_visit(node)
        self.conditional -= 1

    visit_If = _conditional
    visit_Try = _conditional
    visit_TryStar = _conditional
    visit_For = _conditional
    visit_AsyncFor = _conditional
    visit_While = _conditional
    visit_Match = _conditional

    def visit_Import(self, node):
        for name in node.names:
            self.imports.append({"module": name.name, "member": "", "level": 0,
                                 "line": node.lineno, "conditional": bool(self.conditional),
                                 "scope": ".".join(self.scope), "form": "IMPORT"})

    def visit_ImportFrom(self, node):
        for name in node.names:
            self.imports.append({"module": node.module or "", "member": name.name,
                                 "level": node.level, "line": node.lineno,
                                 "conditional": bool(self.conditional),
                                 "scope": ".".join(self.scope), "form": "FROM"})


def _directory_read_failed(error):
    # os.walk otherwise omits unreadable directories without reporting them.
    raise ValueError("CODE_MAP_DIRECTORY_READ_FAILED") from error


def build(path, *, cancelled=None):
    """Map one explicitly selected directory or Python file within hard bounds.

    Edges identify syntactic import statements, not runtime dependencies or
    reachability. External and unresolved imports remain visible on each file.
    """
    try:
        selected = knowledge_atlas._valid_input(path)
        if not selected.is_dir() and (not selected.is_file() or selected.suffix != ".py"):
            raise ValueError("PYTHON_FILE_OR_DIRECTORY_REQUIRED")
        base = selected if selected.is_dir() else selected.parent
        paths = []
        entries = 0
        if selected.is_file():
            paths = [selected]
        else:
            walk = iter(os.walk(base, followlinks=False, onerror=_directory_read_failed))
            while True:
                # Check before advancing: os.walk scans the next directory
                # when its iterator resumes, even if that directory is empty.
                if cancelled and cancelled():
                    return _result("CANCELLED")
                try:
                    directory, dirs, names = next(walk)
                except StopIteration:
                    break
                entries += len(dirs) + len(names)
                if entries > MAX_ENTRIES:
                    raise ValueError("CODE_MAP_DIRECTORY_ENTRY_LIMIT")
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                                 d.casefold() not in knowledge_atlas.SKIP_DIRS and
                                 not is_link(Path(directory) / d))
                for name in sorted(names):
                    candidate = Path(directory) / name
                    if candidate.suffix != ".py" or name.startswith(".") or is_link(candidate):
                        continue
                    paths.append(candidate)
                    if len(paths) > MAX_FILES:
                        raise ValueError("CODE_MAP_FILE_LIMIT")
        if not paths:
            raise ValueError("NO_PYTHON_FILES")
        modules = []
        total = definitions = imports = 0
        parse_errors = []
        for source in sorted(paths):
            if cancelled and cancelled():
                return _result("CANCELLED")
            if is_link(source) or not source.is_relative_to(base):
                raise ValueError("LINKED_INPUT_NOT_ALLOWED")
            if source.stat().st_size > MAX_FILE_BYTES:
                raise ValueError("CODE_MAP_FILE_SIZE_LIMIT")
            data = source.read_bytes()
            if len(data) > MAX_FILE_BYTES:
                raise ValueError("CODE_MAP_FILE_SIZE_LIMIT")
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise ValueError("CODE_MAP_TOTAL_SIZE_LIMIT")
            relative = source.relative_to(base).as_posix()
            row = {"file": relative, "revision": hashlib.sha256(data).hexdigest(),
                   "definitions": [], "imports": []}
            try:
                tree = ast.parse(data, filename=relative)
                visitor = _Structure()
                visitor.visit(tree)
                row.update(definitions=visitor.definitions, imports=visitor.imports)
                definitions += len(visitor.definitions)
                imports += len(visitor.imports)
                if definitions > MAX_DEFINITIONS or imports > MAX_IMPORTS:
                    raise ValueError("CODE_MAP_STRUCTURE_LIMIT")
            except (SyntaxError, UnicodeError, RecursionError) as exc:
                parse_errors.append({"file": relative, "reason": type(exc).__name__,
                                     "line": getattr(exc, "lineno", None)})
            modules.append(row)
        lookup = {}
        for row in modules:
            parts = Path(row["file"]).with_suffix("").parts
            name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            row["module"] = name
            lookup[name] = row["file"]
            lookup[base.name + ("." + name if name else "")] = row["file"]
        edges = []
        for row in modules:
            package = row["module"].split(".")
            if Path(row["file"]).stem != "__init__":
                package = package[:-1]
            for entry in row["imports"]:
                module = entry["module"]
                if entry["level"]:
                    level = entry["level"] - 1
                    if level > len(package):
                        entry["resolved_file"] = ""
                        entry["resolution"] = "RELATIVE_IMPORT_OUTSIDE_SCOPE"
                        continue
                    prefix = package[:len(package) - level] if level <= len(package) else []
                    module = ".".join(prefix + ([module] if module else []))
                candidates = [module]
                if entry["form"] == "FROM" and entry["member"] != "*":
                    candidates.insert(0, module + ("." if module else "") + entry["member"])
                target = next((lookup[x] for x in candidates if x in lookup), "")
                entry["resolved_file"] = target
                if target:
                    edges.append({"source": row["file"], "target": target, "line": entry["line"],
                                  "relation_type": "PYTHON_IMPORT", "provenance": "AST_STRUCTURE",
                                  "conditional": entry["conditional"], "scope": entry["scope"]})
        value = _result("MAP_INCOMPLETE" if parse_errors else "MAP_READY", root=str(base),
                        modules=modules, edges=edges, parse_errors=parse_errors,
                        counts={"files": len(modules), "definitions": definitions,
                                "imports": imports, "resolved_edges": len(edges)},
                        limitations=["Syntactic structure only; no target imports or execution.",
                                     "Dynamic imports and runtime reachability are not established.",
                                     "Conditional and local imports may never execute."])
        if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_OUTPUT_BYTES:
            raise ValueError("CODE_MAP_OUTPUT_LIMIT")
        return value
    except (OSError, ValueError, TypeError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def _parts(value):
    by_source = {}
    for edge in value["edges"]:
        by_source.setdefault(edge["source"], []).append(edge)
    groups = []
    group = []
    used = 4096
    for row in value["modules"]:
        size = len(json.dumps([row, by_source.get(row["file"], [])], ensure_ascii=False).encode("utf-8"))
        if size + 4096 > MAX_PART_BYTES:
            raise ValueError("CODE_MAP_MODULE_OUTPUT_LIMIT")
        if group and used + size > MAX_PART_BYTES:
            groups.append(group)
            group, used = [], 4096
        group.append(row)
        used += size
    if group:
        groups.append(group)
    if len(groups) > 32:
        raise ValueError("CODE_MAP_PART_LIMIT")
    values = []
    for index, modules in enumerate(groups, 1):
        files = {m["file"] for m in modules}
        edges = [e for e in value["edges"] if e["source"] in files]
        part = {**value, "modules": modules, "edges": edges, "map_counts": value["counts"],
                "part": index, "parts": len(groups),
                "parse_errors": [e for e in value["parse_errors"] if e["file"] in files],
                "counts": {"files": len(modules),
                           "definitions": sum(len(m["definitions"]) for m in modules),
                           "imports": sum(len(m["imports"]) for m in modules), "resolved_edges": len(edges)}}
        if len(json.dumps(part, ensure_ascii=False).encode("utf-8")) > MAX_PART_BYTES:
            raise ValueError("CODE_MAP_PART_OUTPUT_LIMIT")
        values.append(part)
    return values


def import_map(path, *, root=None, cancelled=None):
    """Build/import stable, bounded parts; retiring a part removes stale terms."""
    value = build(path, cancelled=cancelled)
    if value["status"] not in {"MAP_READY", "MAP_INCOMPLETE"}:
        return value
    if cancelled and cancelled():
        return _result("CANCELLED")
    try:
        store = knowledge_atlas._root(root)
        folder = store / "code-maps"
        if is_link(folder):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        folder.mkdir(exist_ok=True)
        selected = knowledge_atlas._valid_input(path)
        key = hashlib.sha256(str(selected).encode("utf-8")).hexdigest()[:24]
        project = folder / key
        if is_link(project):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        if not project.exists() and sum(p.is_dir() for p in folder.iterdir()) >= 32:
            raise ValueError("CODE_MAP_CACHE_LIMIT")
        parts = _parts(value)
        project.mkdir(exist_ok=True)
        label = re.sub(r"[^\w-]+", "-", selected.stem, flags=re.UNICODE).strip("-")[:80] or "python"
        targets = {project / (label + f"-code-map-part-{index:02}.json"): part
                   for index, part in enumerate(parts, 1)}
        old = list(project.glob("*-code-map-part-*.json"))
        if len(old) > 32:
            raise ValueError("CODE_MAP_PART_LIMIT")
        for target in old:
            if target not in targets:
                targets[target] = _result("RETIRED_PART", root=value["root"], modules=[], edges=[],
                                          reason="This map now uses fewer parts; its former structure is no longer current.")
        if len(targets) > 32:
            raise ValueError("CODE_MAP_PART_LIMIT")
        for target, part in targets.items():
            if cancelled and cancelled():
                return _result("CANCELLED")
            if is_link(target):
                raise ValueError("LINKED_STORE_NOT_ALLOWED")
            staged = project / (uuid.uuid4().hex + ".tmp")
            try:
                staged.write_text(json.dumps(part, ensure_ascii=False, sort_keys=True), encoding="utf-8")
                atomic_replace(staged, target)
            finally:
                staged.unlink(missing_ok=True)
        imported = knowledge_atlas.import_paths([str(p) for p in targets], root=store, cancelled=cancelled)
        if imported["status"] in {"ERROR", "CANCELLED"}:
            return imported
        return _result("CODE_MAP_IMPORTED", counts=value["counts"], parts=len(parts), parse_errors=value["parse_errors"],
                       map_status=value["status"], imported=imported)
    except (OSError, ValueError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
