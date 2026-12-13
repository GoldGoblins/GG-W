"""Code-owned workbench contributions and their local enabled state.

The GG desktop already has several real surfaces, but they used to be known
only by individual QML files.  This registry gives those surfaces the same
stable identity that a VS Code contribution/extension has: a manifest row,
activation metadata and a small, explicit contribution list.

This is deliberately a built-in registry.  It does not import arbitrary
Python/QML from disk and it does not grant execution, network or file-write
authority.  Future third-party extensions will need an isolated host and a
separate approval contract; toggling a built-in contribution only changes
presentation availability.
"""

from __future__ import annotations

from backend.application_paths import STATE_ROOT

import copy
from contextlib import contextmanager
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from backend.platform_support import file_locks as fcntl


STATE = Path(str(STATE_ROOT))
REGISTRY_PATH = STATE / "workbench-registry-v1.json"
SCHEMA = "gg.ai-desktop.workbench-registry.v1"


def _contribution(
    extension_id: str,
    name: str,
    *,
    kind: str,
    group: str,
    description: str,
    activation: str,
    host_kind: str = "",
    surface_id: str = "",
    required: bool = False,
    commands: tuple[str, ...] = (),
    views: tuple[str, ...] = (),
    settings: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "id": extension_id,
        "name": name,
        "version": "1.0.0",
        "kind": kind,
        "group": group,
        "description": description,
        "activation": activation,
        "hostKind": host_kind,
        "surfaceId": surface_id,
        "builtIn": True,
        "publisher": "GoldGoblins",
        "maintainer": "GoldGoblins",
        "maintenance": "Medföljande appkod",
        "required": required,
        "status": "BUILT-IN",
        "commands": list(commands),
        "views": list(views),
        "settings": list(settings),
    }


# Every row is a contribution that already exists in the current GG shell.
# They all default to enabled so the Standard profile looks and behaves as it
# does today.  The core shell cannot be disabled; optional surfaces can.
BUILTIN_EXTENSIONS: tuple[dict[str, Any], ...] = (
    _contribution(
        "gg.core.chat",
        "Universal Chat",
        kind="CORE",
        group="CORE",
        description="The shared operational stream for GROK TUI, GPTUI and FLOW TUI.",
        activation="onStartup",
        surface_id="chat",
        required=True,
        commands=("workbench.focusChat", "workbench.switchEngine"),
        views=("CHAT",),
        settings=("chat.engine", "chat.showOpenTabInInput"),
    ),
    _contribution(
        "gg.core.workspace",
        "Workspace",
        kind="CORE",
        group="CORE",
        description="The central multi-object workbench and its host surfaces.",
        activation="onStartup",
        surface_id="workspace",
        required=True,
        commands=("workbench.focusWorkspace", "workspace.newTab"),
        views=("WORKSPACE",),
        settings=("workspace.hostKind", "workspace.innerEditorChrome"),
    ),
    _contribution(
        "gg.core.telemetry",
        "Telemetry Rail",
        kind="CORE",
        group="CORE",
        description="Compact status, wallet, snippets and chat-session rail.",
        activation="onStartup",
        surface_id="telemetry",
        required=True,
        views=("TELEMETRY", "CHATS", "MEMORY"),
    ),
    _contribution(
        "gg.core.settings",
        "Settings Workbench",
        kind="CORE",
        group="CORE",
        description="Profiles, surfaces, editor, layout and extension settings.",
        activation="onStartup",
        surface_id="settings",
        required=True,
        commands=("workbench.openSettings",),
        views=("SETTINGS",),
    ),
    _contribution(
        "gg.surface.code",
        "Code Editor",
        kind="SURFACE",
        group="WORKSPACE",
        description="Local QML/text authoring, source buffers and Live Aid gates.",
        activation="onStartup",
        host_kind="CODE",
        surface_id="workspace",
        required=True,
        commands=("workspace.CODE", "editor.showSource"),
        views=("CODE",),
        settings=("editor.showInnerChrome", "editor.sourceMode"),
    ),
    _contribution(
        "gg.surface.terminal",
        "Terminal",
        kind="SURFACE",
        group="WORKSPACE",
        description="The existing bounded user terminal surface.",
        activation="onCommand",
        host_kind="TERMINAL",
        surface_id="workspace",
        commands=("workspace.TERMINAL",),
        views=("TERMINAL",),
    ),
    _contribution(
        "gg.surface.web",
        "Web",
        kind="SURFACE",
        group="WORKSPACE",
        description="The visible browser surface with the existing URL policy.",
        activation="onCommand",
        host_kind="WEB",
        surface_id="workspace",
        commands=("workspace.WEB",),
        views=("WEB",),
    ),
    _contribution(
        "gg.surface.external",
        "Blender",
        kind="SURFACE",
        group="WORKSPACE",
        description="Hosted Blender window in EXT for authored clay assets, with a localhost MCP sidecar.",
        activation="onCommand",
        host_kind="EXTERNAL",
        surface_id="workspace",
        commands=("workspace.EXTERNAL",),
        views=("EXTERNAL",),
    ),
    _contribution(
        "gg.surface.site",
        "Site",
        kind="SURFACE",
        group="WORKSPACE",
        description="Local site files, preview and the existing import flow.",
        activation="onCommand",
        host_kind="SITE",
        surface_id="workspace",
        commands=("workspace.SITE",),
        views=("SITE",),
        settings=("site.preview",),
    ),
    _contribution(
        "gg.surface.knowledge",
        "Knowledge Atlas",
        kind="SURFACE",
        group="WORKSPACE",
        description="Local PDFs and knowledge with source citations and clickable raster illustrations.",
        activation="onCommand",
        host_kind="KNOWLEDGE",
        surface_id="workspace",
        commands=("workspace.KNOWLEDGE",),
        views=("KNOWLEDGE",),
    ),
    _contribution(
        "gg.surface.crypto",
        "Crypto Desk",
        kind="SURFACE",
        group="WORKSPACE",
        description="Wallet and local crypto desk surface.",
        activation="onCommand",
        host_kind="CRYPTO",
        surface_id="workspace",
        commands=("workspace.CRYPTO", "workbench.openWallet"),
        views=("CRYPTO", "WALLET"),
    ),
    _contribution(
        "gg.surface.marketplace",
        "Marketplace",
        kind="SURFACE",
        group="WORKSPACE",
        description="The existing marketplace research surface.",
        activation="onCommand",
        host_kind="MARKETPLACE",
        surface_id="workspace",
        commands=("workspace.MARKETPLACE",),
        views=("MARKETPLACE",),
    ),
    _contribution(
        "gg.surface.tmog",
        "TMOG",
        kind="SURFACE",
        group="WORKSPACE",
        description="The existing deterministic TMOG surface.",
        activation="onCommand",
        host_kind="TMOG",
        surface_id="workspace",
        commands=("workspace.TMOG",),
        views=("TMOG",),
    ),
    _contribution(
        "gg.surface.osint",
        "OSINT",
        kind="SURFACE",
        group="WORKSPACE",
        description="Read-only public-feed and OSIRIS surface.",
        activation="onCommand",
        host_kind="OSINT",
        surface_id="workspace",
        commands=("workspace.OSINT",),
        views=("OSINT",),
    ),
    _contribution(
        "gg.surface.research",
        "Research",
        kind="SURFACE",
        group="WORKSPACE",
        description="Shared evidence and method memory, WASM lab, reverse engineering, web-skill checks, SQL previews and eval traces.",
        activation="onCommand",
        host_kind="RESEARCH",
        surface_id="workspace",
        commands=("workspace.RESEARCH",),
        views=("RESEARCH", "BACKLOG", "EVIDENCE", "MEMORY", "WEB SKILLS", "SQL", "EVALS", "WASM LAB", "REVERSE"),
    ),
    _contribution(
        "gg.surface.media",
        "Media / Utilities",
        kind="SURFACE",
        group="WORKSPACE",
        description="The existing media player, radio, TV and game utilities.",
        activation="onStartup",
        host_kind="MEDIA",
        surface_id="utility",
        commands=("workspace.MEDIA",),
        views=("MEDIA", "MUSIC"),
    ),
    _contribution(
        "gg.surface.draw",
        "Draw",
        kind="SURFACE",
        group="WORKSPACE",
        description="The existing bounded draw and creative-tool surface.",
        activation="onCommand",
        host_kind="DRAW",
        surface_id="workspace",
        commands=("workspace.DRAW",),
        views=("DRAW",),
    ),
    _contribution(
        "gg.surface.game-engine",
        "Game Engine",
        kind="SURFACE",
        group="WORKSPACE",
        description="Deterministic local Quick3D playground and replay surface.",
        activation="onCommand",
        host_kind="GAME_ENGINE",
        surface_id="workspace",
        commands=("workspace.GAME_ENGINE",),
        views=("GAME ENGINE",),
    ),
    _contribution(
        "gg.surface.nodes",
        "Nodes",
        kind="SURFACE",
        group="WORKSPACE",
        description="Geometry-Nodes-style local information and agent graph.",
        activation="onCommand",
        host_kind="NODES",
        surface_id="workspace",
        commands=("workspace.NODES",),
        views=("NODES",),
    ),
    _contribution(
        "gg.surface.flow",
        "Agent Flow",
        kind="SURFACE",
        group="WORKSPACE",
        description="The local agent-flow visual surface.",
        activation="onCommand",
        host_kind="FLOW",
        surface_id="workspace",
        commands=("workspace.FLOW",),
        views=("FLOW",),
    ),

)

_BUILTIN_BY_ID = {row["id"]: row for row in BUILTIN_EXTENSIONS}
_HOST_TO_ID = {
    str(row["hostKind"]): str(row["id"])
    for row in BUILTIN_EXTENSIONS
    if row.get("hostKind")
}
# Older saved QIP choices resolve to the single Research contribution.
_HOST_TO_ID["QIP"] = _HOST_TO_ID["RESEARCH"]
_ID = re.compile(r"^[a-z][a-z0-9._-]{0,47}$")
_PROFILE_KEY = re.compile(r"^[a-z][a-z0-9._-]{0,47}/[a-z][a-z0-9._-]{0,47}$")


def _default_enabled() -> dict[str, bool]:
    return {str(row["id"]): True for row in BUILTIN_EXTENSIONS}


def default_state() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "enabled": _default_enabled(),
        "profiles": {},
        "packages": {"baselines": {}},
    }


@contextmanager
def _registry_lock(target: Path):
    """Serialize toggles from the shared GROK/Codex desktop workspace."""
    handle = None
    try:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = (target.with_name(target.name + ".lock")).open(
            "a+", encoding="utf-8"
        )
    except OSError:
        # A mutation cannot safely continue without its serialization lock.
        raise
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        try:
            if fcntl is not None:
                fcntl.flock(handle, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            handle.close()
        except OSError:
            pass


def normalize_state(raw: object) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    enabled = _default_enabled()
    raw_enabled = data.get("enabled")
    if isinstance(raw_enabled, dict):
        for extension_id in enabled:
            value = raw_enabled.get(extension_id)
            if isinstance(value, bool) and not _BUILTIN_BY_ID[extension_id]["required"]:
                enabled[extension_id] = value
    profile_overrides: dict[str, dict[str, dict[str, bool]]] = {}
    raw_profiles = data.get("profiles")
    if isinstance(raw_profiles, dict):
        for raw_key, raw_profile in list(raw_profiles.items())[:64]:
            profile_key = str(raw_key or "").strip().lower()
            if not _PROFILE_KEY.fullmatch(profile_key):
                continue
            if not isinstance(raw_profile, dict):
                continue
            raw_profile_enabled = raw_profile.get("enabled")
            if not isinstance(raw_profile_enabled, dict):
                continue
            overrides: dict[str, bool] = {}
            for extension_id, value in raw_profile_enabled.items():
                key = str(extension_id or "")
                if (
                    key in _BUILTIN_BY_ID
                    and isinstance(value, bool)
                    and not _BUILTIN_BY_ID[key]["required"]
                ):
                    overrides[key] = value
            if overrides:
                profile_overrides[profile_key] = {"enabled": overrides}
    # Required contributions are always available. Unknown ids are dropped,
    # so a state file can never turn into an extension allowlist by itself.
    return {
        "schema": SCHEMA,
        "enabled": enabled,
        "profiles": profile_overrides,
        "packages": _baseline_state(data.get("packages"), strict=False),
    }


def load_state(path: Path | None = None, *, strict: bool = False) -> dict[str, Any]:
    """Tolerant display; mutations must require an intact existing state."""
    target = path or REGISTRY_PATH
    failure = "REGISTRY_STATE_UNREADABLE"
    try:
        with target.open("rb") as handle:
            blob = handle.read(_PACKAGE_BASELINE_REGISTRY_BYTES + 1)
        if len(blob) > _PACKAGE_BASELINE_REGISTRY_BYTES:
            failure = "REGISTRY_READ_BUDGET"
            raise ValueError(failure)
        raw = json.loads(blob.decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("PACKAGE_BASELINE_INVALID")
        if strict:
            _baseline_state(raw.get("packages"))
        return normalize_state(raw)
    except FileNotFoundError:
        # Only a genuinely missing target may be initialized. A failed read
        # of an existing or uninspectable target must not erase old baselines.
        try:
            target.lstat()
        except FileNotFoundError:
            return default_state()
        except OSError:
            pass
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
        pass
    if strict:
        raise ValueError("REGISTRY_STATE_UNREADABLE")
    data = default_state()
    data["packages"]["omissions"] = [{"code": failure}]
    return data


def save_state(payload: object, path: Path | None = None) -> str:
    target = path or REGISTRY_PATH
    # Validate both the existing source and prospective package metadata
    # before creating a publication temporary or normalizing anything away.
    load_state(target, strict=True)
    if not isinstance(payload, dict):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    _baseline_state(payload.get("packages"))
    data = normalize_state(payload)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    blob = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    # Write a bounded temporary beside the target, then replace it atomically.
    # No arbitrary paths are accepted by the QML-facing API; tests may provide
    # a temporary target explicitly.
    fd, temporary = tempfile.mkstemp(
        prefix=".workbench-registry-",
        suffix=".tmp",
        dir=str(target.parent),
    )
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, blob)
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        os.replace(temporary, target)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return str(target)


def reset_state(path: Path | None = None) -> dict[str, Any]:
    target = path or REGISTRY_PATH
    with _registry_lock(target):
        previous = load_state(target, strict=True)
        data = default_state()
        data["packages"] = previous["packages"]
        save_state(data, target)
    return data


def profile_key(theme_id: str = "", profile_id: str = "") -> str:
    theme = str(theme_id or "").strip().lower()
    profile = str(profile_id or "").strip().lower()
    value = theme + "/" + profile
    return value if _PROFILE_KEY.fullmatch(value) else ""


def rows(
    state: object | None = None,
    theme_id: str = "",
    profile_id: str = "",
) -> list[dict[str, Any]]:
    data = normalize_state(state if state is not None else load_state())
    enabled = dict(data["enabled"])
    scope = profile_key(theme_id, profile_id)
    profile_data = data["profiles"].get(scope, {})
    overrides = (
        profile_data.get("enabled", {})
        if isinstance(profile_data, dict)
        else {}
    )
    enabled.update(overrides)
    result: list[dict[str, Any]] = []
    for manifest in BUILTIN_EXTENSIONS:
        row = copy.deepcopy(manifest)
        row["enabled"] = bool(enabled.get(str(manifest["id"]), True))
        result.append(row)
    return result


def extension_id_for_host_kind(host_kind: str) -> str:
    return _HOST_TO_ID.get(str(host_kind or "").strip().upper(), "")


def is_enabled(
    host_kind: str,
    state: object | None = None,
    theme_id: str = "",
    profile_id: str = "",
) -> bool:
    extension_id = extension_id_for_host_kind(host_kind)
    if not extension_id:
        return True
    data = normalize_state(state if state is not None else load_state())
    return bool(
        next(
            row["enabled"]
            for row in rows(data, theme_id, profile_id)
            if row["id"] == extension_id
        )
    )


def set_enabled(
    extension_id: str,
    enabled: bool,
    path: Path | None = None,
    *,
    theme_id: str = "",
    profile_id: str = "",
) -> dict[str, Any]:
    key = str(extension_id or "").strip()
    manifest = _BUILTIN_BY_ID.get(key)
    if manifest is None:
        raise ValueError("Unknown workbench contribution: " + key)
    target = path or REGISTRY_PATH
    with _registry_lock(target):
        data = load_state(target, strict=True)
        # Required rows stay enabled regardless of an incoming UI value.
        value = True if manifest["required"] else bool(enabled)
        scope = profile_key(theme_id, profile_id)
        if scope:
            data.setdefault("profiles", {}).setdefault(
                scope, {"enabled": {}}
            ).setdefault("enabled", {})[key] = value
        else:
            data["enabled"][key] = value
        save_state(data, target)
    return normalize_state(data)


def reset_profile(
    theme_id: str,
    profile_id: str,
    path: Path | None = None,
) -> dict[str, Any]:
    target = path or REGISTRY_PATH
    scope = profile_key(theme_id, profile_id)
    data = load_state(target)
    if scope:
        with _registry_lock(target):
            data = load_state(target, strict=True)
            data.get("profiles", {}).pop(scope, None)
            save_state(data, target)
    return normalize_state(data)


def copy_profile(
    theme_id: str,
    source_profile_id: str,
    target_profile_id: str,
    path: Path | None = None,
) -> dict[str, Any]:
    """Copy contribution overrides when a visual profile is duplicated."""
    target = path or REGISTRY_PATH
    source = profile_key(theme_id, source_profile_id)
    destination = profile_key(theme_id, target_profile_id)
    data = load_state(target)
    if not destination:
        return data
    with _registry_lock(target):
        data = load_state(target, strict=True)
        profiles = data.setdefault("profiles", {})
        if source and source in profiles:
            profiles[destination] = copy.deepcopy(profiles[source])
        else:
            profiles.pop(destination, None)
        save_state(data, target)
    return normalize_state(data)


def copy_theme(
    source_theme_id: str,
    target_theme_id: str,
    path: Path | None = None,
) -> dict[str, Any]:
    """Copy all contribution overrides belonging to a duplicated theme."""
    target = path or REGISTRY_PATH
    source = str(source_theme_id or "").strip().lower()
    destination = str(target_theme_id or "").strip().lower()
    data = load_state(target)
    if (
        not _ID.fullmatch(source)
        or not _ID.fullmatch(destination)
        or source == destination
    ):
        return data
    with _registry_lock(target):
        data = load_state(target, strict=True)
        profiles = data.setdefault("profiles", {})
        destination_prefix = destination + "/"
        for key in list(profiles):
            if str(key).startswith(destination_prefix):
                profiles.pop(key, None)
        source_prefix = source + "/"
        for key, value in list(profiles.items()):
            raw_key = str(key)
            if not raw_key.startswith(source_prefix):
                continue
            profile_id = raw_key[len(source_prefix):]
            new_key = profile_key(destination, profile_id)
            if new_key:
                profiles[new_key] = copy.deepcopy(value)
        save_state(data, target)
    return normalize_state(data)



# Tool discovery extends this existing presentation registry. It never dispatches
# an operation, imports an adapter, or grants task/execution authority.
_TOOL_ADAPTERS = (
    ("desktop", "Desktop", "backend/desktop_operator.py", "ACTIONS", "gg-desk"),
    ("web", "WEB", "backend/web_operator.py", "ACTIONS", "gg-web"),
    ("flow", "FLOW", "backend/flow_operator.py", "_ACTIONS", "gg-flow"),
    ("blender", "Blender", "tools/blender/gg_blender_mcp.py", "TOOLS", "gg-blender"),
    ("safe-tools", "Safe Tools", "backend/safe_tool_contract.py", "PROFILES", None),
    ("terminal", "Terminal", "backend/terminal_service.py", "COMMANDS", "gg-cli.py"),
)
from backend.tool_adapter_scope import EXTRA_ADAPTERS, source_path_allowed as tool_source_path_allowed
_TOOL_ADAPTERS = _TOOL_ADAPTERS + EXTRA_ADAPTERS
_TOOL_SOURCE_BYTES = 512 * 1024
_TOOL_TOTAL_BYTES = 8 * 1024 * 1024
_TOOL_MAX_SOURCES = 96
_TOOL_MAX_OPERATIONS = 4096
_TOOL_RESULT_BYTES = 1024 * 1024
_TOOL_RAW_REVIEW_SOURCES = frozenset({"support/gg-consensus/main.go", "support/gg-consensus/verify.go", "support/gg-consensus/native_protocol_provisioning.go"})


class _ToolDefinitions:
    """Bounded AST data reader, not Python execution or plugin discovery."""

    def __init__(self, repo_root):
        import ast
        self.ast = ast
        self.root = Path(repo_root).resolve(strict=True)
        self.sources = {}
        self.values = {}
        self.total = 0

    def source(self, relative):
        import hashlib
        import stat
        if (not isinstance(relative, str)
                or not (tool_source_path_allowed(relative) or relative in _TOOL_RAW_REVIEW_SOURCES)):
            raise ValueError("TOOL_SOURCE_INVALID")
        if relative in self.sources:
            return self.sources[relative]
        if len(self.sources) >= _TOOL_MAX_SOURCES:
            raise ValueError("TOOL_SOURCE_BUDGET")
        path = self.root / relative
        for item in (path, *path.parents):
            if item == self.root.parent:
                break
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("TOOL_SOURCE_LINKED")
        if not path.is_file() or not path.resolve(strict=True).is_relative_to(self.root):
            raise ValueError("TOOL_SOURCE_INVALID")
        from backend.platform_files import secure_open, NOFOLLOW, CLOEXEC, NONBLOCK
        expected = path.lstat()
        descriptor = secure_open(path, os.O_RDONLY | NOFOLLOW | CLOEXEC | NONBLOCK)
        with os.fdopen(descriptor, "rb") as handle:
            opened = os.fstat(handle.fileno())
            if (not stat.S_ISREG(opened.st_mode)
                    or (opened.st_dev, opened.st_ino) != (expected.st_dev, expected.st_ino)):
                raise ValueError("TOOL_SOURCE_CHANGED")
            raw = handle.read(_TOOL_SOURCE_BYTES + 1)
            after = os.fstat(handle.fileno())
            if (after.st_size, after.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns):
                raise ValueError("TOOL_SOURCE_CHANGED")
        self.total += len(raw)
        if len(raw) > _TOOL_SOURCE_BYTES or self.total > _TOOL_TOTAL_BYTES:
            raise ValueError("TOOL_SOURCE_BUDGET")
        if relative in _TOOL_RAW_REVIEW_SOURCES:
            # Exact public native verification sources are digested only;
            # they never become Python declarations or command targets.
            value = {"tree": self.ast.Module(body=[], type_ignores=[]),
                     "definitions": {}, "imports": {}, "raw_review_only": True,
                     "source_sha256": hashlib.sha256(raw).hexdigest(), "path": relative}
            self.sources[relative] = value
            return value
        tree = self.ast.parse(raw.decode("utf-8-sig"), filename=relative)
        definitions = {}
        imports = {}
        for node in tree.body:
            if isinstance(node, self.ast.Assign):
                for target in node.targets:
                    if isinstance(target, self.ast.Name):
                        definitions[target.id] = node.value
            elif isinstance(node, self.ast.AnnAssign) and isinstance(node.target, self.ast.Name):
                definitions[node.target.id] = node.value
            elif isinstance(node, self.ast.ImportFrom):
                if node.module == "backend":
                    for alias in node.names:
                        imports[alias.asname or alias.name] = "backend." + alias.name
                elif node.module and node.module.startswith("backend."):
                    for alias in node.names:
                        imports[alias.asname or alias.name] = (node.module, alias.name)
            elif isinstance(node, self.ast.Import):
                for alias in node.names:
                    if alias.name.startswith("backend.") and alias.asname:
                        imports[alias.asname] = alias.name
        value = {"tree": tree, "definitions": definitions, "imports": imports,
                 "source_sha256": hashlib.sha256(raw).hexdigest(), "path": relative}
        self.sources[relative] = value
        return value

    def literal(self, node, source, chain=()):
        ast = self.ast
        if len(chain) > 32:
            raise ValueError("TOOL_DECLARATION_DEPTH")
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool, type(None)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in chain or node.id not in source["definitions"]:
                raise ValueError("TOOL_DECLARATION_NON_LITERAL")
            return self.literal(source["definitions"][node.id], source, chain + (node.id,))
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            values = [self.literal(part, source, chain) for part in node.elts]
            return tuple(values) if isinstance(node, ast.Tuple) else set(values) if isinstance(node, ast.Set) else values
        if isinstance(node, ast.Dict):
            if any(key is None for key in node.keys):
                raise ValueError("TOOL_DECLARATION_NON_LITERAL")
            return {self.literal(k, source, chain): self.literal(v, source, chain)
                    for k, v in zip(node.keys, node.values)}
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in {"set", "frozenset", "dict"} and not node.keywords and len(node.args) <= 1):
            args = [self.literal(part, source, chain) for part in node.args]
            return {"set": set, "frozenset": frozenset, "dict": dict}[node.func.id](*args)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            left, right = self.literal(node.left, source, chain), self.literal(node.right, source, chain)
            if ((isinstance(left, (set, frozenset)) and isinstance(right, (set, frozenset)))
                    or (isinstance(left, dict) and isinstance(right, dict))):
                return left | right
            raise ValueError("TOOL_DECLARATION_NON_LITERAL")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = self.literal(node.operand, source, chain)
            if type(value) not in (int, float):
                raise ValueError("TOOL_DECLARATION_NON_LITERAL")
            return -value if isinstance(node.op, ast.USub) else value
        raise ValueError("TOOL_DECLARATION_NON_LITERAL")

    def operation_lines(self, node, source, tools=False, chain=()):
        """Locate supported operation entries without executing adapter code.

        An absent name means only the enclosing declaration line is known.
        Container members and TOOL name values are inspected, not descriptions.
        """
        ast = self.ast
        if len(chain) > 32:
            return {}
        if isinstance(node, ast.Name):
            if node.id in chain or node.id not in source["definitions"]:
                return {}
            return self.operation_lines(source["definitions"][node.id], source, tools, chain + (node.id,))
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not tools:
            return {node.value: node.lineno}
        if isinstance(node, ast.Dict):
            lines = {}
            for key, value in zip(node.keys, node.values):
                if key is None:
                    continue
                name = self.literal(key, source)
                if tools:
                    if name == "name":
                        name = self.literal(value, source)
                        if isinstance(name, str):
                            lines = {name: value.lineno}
                elif isinstance(name, str):
                    lines[name] = key.lineno
            return lines
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            lines = {}
            for part in node.elts:
                if tools or isinstance(self.literal(part, source), str):
                    lines.update(self.operation_lines(part, source, tools, chain))
            return lines
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in {"set", "frozenset", "dict"} and not node.keywords and len(node.args) <= 1):
            return self.operation_lines(node.args[0], source, tools, chain) if node.args else {}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return (self.operation_lines(node.left, source, tools, chain)
                    | self.operation_lines(node.right, source, tools, chain))
        return {}

    def definition(self, relative, symbol, chain=()):
        key = (relative, symbol)
        if key in chain or len(chain) >= 16:
            raise ValueError("TOOL_DECLARATION_CYCLE")
        if key in self.values:
            return copy.deepcopy(self.values[key])
        source = self.source(relative)
        node = source["definitions"].get(symbol)
        if node is None:
            raise ValueError("TOOL_DECLARATION_MISSING")
        value = self.literal(node, source)
        names = value.keys() if isinstance(value, dict) else (
            [row["name"] for row in value] if symbol == "TOOLS" else value)
        names = list(names)
        if len(names) > _TOOL_MAX_OPERATIONS or any(not isinstance(name, str) for name in names):
            raise ValueError("TOOL_OPERATION_INVALID")
        lines = self.operation_lines(node, source, tools=symbol == "TOOLS" and not isinstance(value, dict))
        origins = {}
        for name in names:
            origins[name] = {"path": relative, "symbol": symbol, "line": lines.get(name, node.lineno),
                             "line_kind": "OPERATION" if name in lines else "DECLARATION",
                             "source_sha256": source["source_sha256"]}
        gaps = []
        for update in source["tree"].body:
            if not (isinstance(update, self.ast.Expr) and isinstance(update.value, self.ast.Call)):
                continue
            call = update.value
            if not (isinstance(call.func, self.ast.Attribute) and call.func.attr == "update"
                    and isinstance(call.func.value, self.ast.Name) and call.func.value.id == symbol):
                continue
            if not isinstance(value, dict) or len(call.args) != 1 or call.keywords:
                gaps.append("UNSUPPORTED_DECLARATION_UPDATE")
                continue
            argument = call.args[0]
            if (isinstance(argument, self.ast.Attribute) and isinstance(argument.value, self.ast.Name)
                    and isinstance(source["imports"].get(argument.value.id), str)):
                module = source["imports"][argument.value.id]
                added, added_origins, added_gaps = self.definition(
                    module.replace(".", "/") + ".py", argument.attr, chain + (key,))
                if not isinstance(added, dict):
                    raise ValueError("TOOL_DECLARATION_UPDATE_TYPE")
                value.update(added); origins.update(added_origins); gaps.extend(added_gaps)
            else:
                try:
                    added = self.literal(argument, source)
                except (ValueError, TypeError):
                    gaps.append("UNSUPPORTED_DECLARATION_UPDATE")
                    continue
                if not isinstance(added, dict):
                    raise ValueError("TOOL_DECLARATION_UPDATE_TYPE")
                value.update(added)
                lines = self.operation_lines(argument, source)
                for name in added:
                    origins[name] = {"path": relative, "symbol": symbol, "line": lines.get(name, update.lineno),
                                     "line_kind": "OPERATION" if name in lines else "DECLARATION",
                                     "source_sha256": source["source_sha256"]}
        if len(origins) > _TOOL_MAX_OPERATIONS:
            raise ValueError("TOOL_OPERATION_BUDGET")
        self.values[key] = (value, origins, gaps)
        return copy.deepcopy(self.values[key])


def _tool_effect(adapter, operation, definition):
    """Reviewed semantic variants. Unknown names never inherit a risk class."""
    effect, variant = "UNKNOWN", None
    if adapter == "blender":
        raw = definition.get("_meta", {}).get("gg.effect_class", "")
        known = {"READ_ONLY", "READ_ONLY_OBJECT_MODE", "INPUT_EFFECT", "ARTIFACT_WRITE",
                 "ARBITRARY_CODE", "SCENE_WRITE", "SCENE_AND_ARTIFACT_WRITE", "CONDITIONAL_SCENE_WRITE"}
        effect = raw if raw in known else "UNKNOWN"
        if effect == "READ_ONLY":
            variant = {"read_only": True}
        elif effect == "READ_ONLY_OBJECT_MODE":
            variant = {"read_only": True, "requires_mode": "OBJECT"}
        elif operation == "clean" and effect == "CONDITIONAL_SCENE_WRITE":
            variant = {"read_only": True, "apply": False, "requires_mode": "OBJECT"}
    elif adapter == "desktop":
        if operation == "FIND":
            effect, variant = "READ_ONLY", {}
        elif operation == "SNAPSHOT":
            effect, variant = "CONDITIONAL_OBSERVATION", {"visual": False}
        elif operation in {"MOVE", "HOVER", "CLICK", "TYPE", "KEY"}:
            effect = "INPUT_EFFECT"
        elif operation == "REQUEST_TESTNET_APPROVAL":
            effect = "APPROVAL_REQUEST"
    elif adapter == "web":
        if operation == "SNAPSHOT":
            effect = "OBSERVATION_AND_ARTIFACT"
        elif operation in {"OPEN", "RELOAD", "BACK", "FORWARD", "TAB_NEW", "TAB_CLOSE", "TAB_NEXT", "TAB_PREV"}:
            effect = "VIEW_CHANGE"
        elif operation in {"CLICK", "TYPE", "MOVE", "HOVER", "SCROLL", "KEY", "SELECT"}:
            effect = "INPUT_EFFECT"
    elif adapter == "flow":
        if operation in {"jobs", "detail"}:
            effect, variant = "READ_ONLY", {}
        elif operation in {"status", "result", "wait"}:
            effect = "STATUS_WITH_LIFECYCLE_EFFECT"
        elif operation in {"submit", "pause", "resume", "cancel"}:
            effect = "RUN_CONTROL"
    elif adapter == "safe-tools":
        if operation in {"READ", "SEARCH", "GIT"}:
            effect, variant = "READ_ONLY_SOURCE_WITH_EVIDENCE", {}
        elif operation in {"TEST", "RUN"}:
            effect = "READ_ONLY_SANDBOX_EXECUTION"
    elif adapter == "terminal":
        if operation == "help":
            effect, variant = "READ_ONLY", {"json": True, "command": "help", "requires_initialized_service": False}
        elif operation == "activity":
            effect = "STATUS_WITH_STORAGE_EFFECT"
        elif operation in {"wallet.watch", "marketplace.register", "marketplace.select",
                           "marketplace.filter", "marketplace.delist", "marketplace.paper_buy"}:
            effect = "LOCAL_STATE_WRITE"
        elif operation in {"wallet.refresh", "wallet.import_token"}:
            effect = "NETWORK_AND_STATE"
        elif operation in {"wallet.export_recovery", "wallet.backup", "network.export"}:
            effect = "ARTIFACT_WRITE"
        elif operation in {"wallet.create", "wallet.restore_phrase", "wallet.restore", "wallet.recovery"}:
            effect = "SECRET_AND_STATE"
        elif operation in {"wallet.prepare", "wallet.send", "network.prepare", "network.send"}:
            effect = "FINANCIAL_CONTROL"
        elif operation in {"network.start", "network.stop", "network.selftest", "network.benchmark",
                           "network.test", "network.measure", "network.stop_node", "network.restart_node",
                           "network.cancel", "dag.start", "dag.wave", "dag.stop", "dag.live_start",
                           "dag.live_stop", "dag.test"}:
            effect = "RUN_CONTROL"
    if effect == "UNKNOWN":
        from backend.tool_adapter_scope import effect as scope_effect
        effect, variant = scope_effect(adapter, operation)
    return effect, variant


def _tool_catalog(repo_root=None, selected=None):
    from backend.application_paths import PROJECT_ROOT
    reader = _ToolDefinitions(PROJECT_ROOT if repo_root is None else repo_root)
    adapters, operations = [], []
    for adapter, label, path, symbol, entrypoint in _TOOL_ADAPTERS:
        if selected is not None and adapter != selected:
            continue
        try:
            from backend.tool_adapter_scope import definitions
            definition, origins, gaps = definitions(reader, adapter, path, symbol)
            by_name = {row["name"]: row for row in definition} if symbol == "TOOLS" else {}
            names = sorted(origins)
            native_count = getattr(reader, "_scope_native_counts", {}).get(adapter, len(names))
            if adapter == "flow":
                source = reader.source(path)
                waiting = next((node for node in source["tree"].body
                                if isinstance(node, reader.ast.FunctionDef) and node.name == "wait"), None)
                if waiting is not None and any(
                    isinstance(node, reader.ast.Call) and isinstance(node.func, reader.ast.Name)
                    and node.func.id == "command" and node.args
                    and isinstance(node.args[0], reader.ast.Constant) and node.args[0].value == "status"
                    for node in reader.ast.walk(waiting)):
                    origins["wait"] = {"path": path, "symbol": "wait", "line": waiting.lineno,
                                       "source_sha256": source["source_sha256"]}
                    if "wait" not in names: names.append("wait")
                else:
                    gaps.append("CLI_WAIT_ALIAS_UNVERIFIED")
            # Safe Tools is a direct typed request boundary, not a missing root CLI.

            rows = []
            for name in names:
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]{0,127}", name):
                    raise ValueError("TOOL_OPERATION_INVALID")
                effect, variant = _tool_effect(adapter, name, by_name.get(name, {}))
                row = {"adapter": adapter, "operation": name, "label": label + " / " + name,
                       "effect": effect, "read_only": variant is not None,
                       "read_variant": copy.deepcopy(variant), "reference": origins[name],
                       "action_authority": "NONE", "execution": "NOT_AVAILABLE",
                       "alias_of": "status" if adapter == "flow" and name == "wait" else None}
                if adapter == "terminal" and name == "help":
                    row["example"] = (".\\gg-cli.cmd" if os.name == "nt" else "python3 gg-cli.py") + " --json --command help"
                from backend.tool_adapter_scope import native_tool_definition
                declaration = native_tool_definition(by_name.get(name))
                if declaration is not None:
                    row["tool_definition"] = declaration
                if adapter == "blender":
                    source = reader.source(path)
                    constants = source["definitions"]
                    version_node = constants.get("SERVER_VERSION")
                    server_node = constants.get("SERVER_NAME")
                    if version_node is not None and server_node is not None:
                        version = reader.literal(version_node, source)
                        server_name = reader.literal(server_node, source)
                        if isinstance(version, str) and isinstance(server_name, str):
                            row["implementation_version"] = {"status": "SOURCE_DECLARED",
                                "name": server_name, "version": version,
                                "reference": {"path": path, "symbol": "SERVER_VERSION", "line": version_node.lineno,
                                              "source_sha256": source["source_sha256"]},
                                "loaded": "UNKNOWN"}
                from backend.tool_adapter_scope import enrich_row
                rows.append(enrich_row(reader, adapter, row))
            unknown = [row["operation"] for row in rows if row["effect"] == "UNKNOWN"]
            status = "PARTIAL" if gaps or unknown else "DESCRIBED"
        except (OSError, ValueError, TypeError, KeyError, SyntaxError, UnicodeError):
            rows, unknown, gaps, status, native_count = [], [], ["SOURCE_UNAVAILABLE_OR_UNSUPPORTED"], "UNAVAILABLE", 0
        adapters.append({"id": adapter, "label": label, "entrypoint": entrypoint,
                         "status": status, "operations": rows, "native_operation_count": native_count,
                         "definition_scope": "NATIVE_DEFINITIONS_WITH_REVIEWED_ALIASES",
                         "reads": [row["operation"] for row in rows if row["read_only"]],
                         "unknown": unknown, "gaps": sorted(set(gaps))})
        operations.extend(rows)
    from backend.tool_adapter_scope import entrypoints as inventory_entries
    entrypoints = inventory_entries(reader, adapters) if selected is None else []
    from backend.tool_adapter_scope import source_inventory
    return {"schema": "gg.workbench.tool-adapters.v1", "source_inventory": source_inventory(reader, entrypoints), "adapters": adapters,
            "operations": operations, "entrypoints": entrypoints,
            "status": "PARTIAL", "action_authority": "NONE", "execution": "NOT_AVAILABLE",
            "scope": "All current root entrypoints and native declarations are inventoried passively; read variants are explicit, unlisted payload effects remain UNKNOWN."}


def tool_adapter_catalog(repo_root=None):
    """Describe current tool definitions without imports, execution, or grants."""
    return _tool_catalog(repo_root)


def tool_command_reference(adapter, operation, *, repo_root=None):
    """Resolve only an exact registered adapter/operation to current source."""
    if not isinstance(adapter, str) or not isinstance(operation, str):
        raise ValueError("TOOL_COMMAND_UNREGISTERED")
    if adapter not in {row[0] for row in _TOOL_ADAPTERS}:
        raise ValueError("TOOL_COMMAND_UNREGISTERED")
    catalog = _tool_catalog(repo_root, adapter)
    row = next((row for row in catalog["operations"] if row["operation"] == operation), None)
    if row is None:
        raise ValueError("TOOL_COMMAND_UNREGISTERED")
    return {"schema": "gg.workbench.command-reference.v1", "adapter": adapter,
            "operation": operation, **copy.deepcopy(row["reference"]),
            "read_only": True, "action_authority": "NONE"}


def tool_result_view(adapter, operation, native_result, *, repo_root=None):
    """Keep the native public schema intact; catalog data never authorizes it."""
    reference = tool_command_reference(adapter, operation, repo_root=repo_root)
    try:
        raw = json.dumps(native_result, ensure_ascii=False, allow_nan=False)
        if len(raw.encode("utf-8")) > _TOOL_RESULT_BYTES:
            raise ValueError("size")
        native = json.loads(raw)
        if native != native_result:
            raise ValueError("non-JSON input")
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise ValueError("TOOL_NATIVE_RESULT_INVALID") from None
    binding = {"status": "NOT_VERIFIED", "provenance": "CALLER_SUPPLIED_NATIVE_RESULT",
               "source_fields": []}
    declared = []
    if isinstance(native, dict):
        if adapter in {"desktop", "web"} and "action" in native:
            declared.append(("action", native["action"]))
        if adapter == "safe-tools" and "profile" in native:
            declared.append(("profile", native["profile"]))
        if adapter == "blender":
            metadata = native.get("_meta")
            for key, value in (("command_reference", native.get("command_reference")),
                               ("_meta.gg.command_reference", metadata.get("gg.command_reference")
                                if isinstance(metadata, dict) else None)):
                if isinstance(value, dict) and "command" in value:
                    declared.append((key, value["command"]))
    if declared:
        binding.update(status="DECLARED_MATCH" if all(value == operation for key, value in declared) else "MISMATCH",
                       source_fields=[key for key, value in declared])
    report = None
    if isinstance(native, dict):
        candidate = native.get("permission")
        if not isinstance(candidate, dict):
            meta = native.get("_meta")
            candidate = meta.get("gg.permission") if isinstance(meta, dict) else None
        if isinstance(candidate, dict):
            allowed = {"restriction", "effect_class", "decision", "task_authorization", "action_authority"}
            if (set(candidate) <= allowed and candidate
                    and all(isinstance(v, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", v) for v in candidate.values())):
                report = {"kind": "NATIVE_PERMISSION", "fields": copy.deepcopy(candidate)}
        elif isinstance(native.get("evidence"), dict):
            evidence = native["evidence"]
            keys = {"authority", "effect_class", "network_authority", "persistent_write_authority", "backend"}
            fields = {key: evidence[key] for key in keys if key in evidence}
            if fields and all(isinstance(v, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", v) for v in fields.values()):
                report = {"kind": "NATIVE_EVIDENCE", "fields": fields}
        elif "action_authority" in native:
            keys = {"action_authority", "general_action_authority", "scope_authority", "risk_class", "reason_code"}
            fields = {key: native[key] for key in keys if key in native}
            if fields and all(isinstance(v, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", v) for v in fields.values()):
                report = {"kind": "NATIVE_AUTHORITY_FIELDS", "fields": fields}
    if (adapter == "safe-tools" and isinstance(native, dict)
            and native.get("schema") == "gg.action-execution-result.v1"
            and "permission_evidence" in native):
        # A caller-supplied historical receipt is not a native response or a
        # current grant. Project only its strict, bounded parent-bound facts.
        from backend import safe_tool_contract
        facts = safe_tool_contract.receipt_permission_evidence(native)
        if binding["status"] == "MISMATCH":
            facts = safe_tool_contract.receipt_permission_evidence(None)
        elif facts["status"] != "RECORDED":
            binding["status"] = "NOT_VERIFIED"
        report = {"kind": "HISTORICAL_PERMISSION_EVIDENCE", "fields": facts}
    return {"schema": "gg.workbench.tool-result-view.v1", "adapter": adapter, "operation": operation,
            "native_result": native, "command_reference": reference,
            "reference_role": "REQUESTED_OPERATION", "operation_binding": binding,
            "permission": {"evaluation": "NOT_EVALUATED", "action_authority": "NONE",
                           "report_status": "REPORTED" if report else "NOT_REPORTED",
                           "operation_binding": binding["status"],
                           "native_report": report,
                           "provenance": "CALLER_SUPPLIED_NATIVE_RESULT"}}





def settings_native_action_observation(pending, phase, assessment=None):
    """Project existing native producer results. Never evaluate permission."""
    from backend import action_execution_eligibility as eligibility
    from backend import task_scoped_action_grant as grant
    value = dict(phase=phase, decision="UNKNOWN", profile="UNKNOWN", operation="UNKNOWN", read_access="UNKNOWN",
        change_access="UNKNOWN", scope="UNKNOWN", reason="UNKNOWN",
        current_authority="NOT_REVALIDATED", action_authority="NONE")
    intent = pending.get("action_intent") or {}
    def read_selection(checked):
        # Native D67 is READ-only. A missing concrete request has no operation.
        for key in ("request_capture_sha256", "approval_scope_revision"):
            if checked[key] != pending.get(key):
                raise ValueError("OBSERVATION_BINDING_MISMATCH")
        for key in ("target_object_id", "target_source_revision"):
            if checked[key] != intent.get(key):
                raise ValueError("OBSERVATION_TARGET_MISMATCH")
        if checked["action_intent_binding_sha256"] != intent.get("binding_sha256"):
            raise ValueError("OBSERVATION_ACTION_MISMATCH")
        request = checked.get("safe_tool_request")
        return dict(profile=checked["safe_tool_profile"], operation=("READ_LOCAL_SOURCE"
            if checked["result"] == "EXECUTION_ELIGIBLE" and isinstance(request, dict)
            and request.get("profile") == checked["safe_tool_profile"] == "READ" else "UNKNOWN"))
    if phase == "ASSESSED":
        checked = eligibility.validate_execution_eligibility(assessment)
        value.update(read_selection(checked))
        allowed = checked["result"] == "EXECUTION_ELIGIBLE"
        reason = checked["reason_code"]
        category = ("READ_REFINEMENT" if allowed else
            "REPLAY_BLOCKED" if reason == "REPLAY_STATE_INVALID" else
            "TARGET_CHANGED" if reason.startswith("TARGET_") else
            "SCOPE_CHANGED" if reason.startswith(("MANDATE_", "APPROVAL_")) else
            "NATIVE_ASSESSMENT_DENIED")
        value.update(decision="ELIGIBLE" if allowed else "DENIED",
            read_access="ASSESSED_READ_ONLY" if allowed else "DENIED", change_access="NONE", reason=category)
    elif phase == "APPROVED_SCOPE":
        checked = grant.validate_authorization(assessment)
        if (pending.get("status") != "APPROVED_VALID" or checked["pending_id"] != pending.get("pending_id")
                or checked["task_id"] != (pending.get("mandate_result") or {}).get("task_id")
                or checked["target_object_id"] != intent.get("target_object_id")
                or checked["target_source_revision"] != intent.get("target_source_revision")
                or checked["effect"] != intent.get("effect_class")):
            raise ValueError("OBSERVATION_APPROVAL_MISMATCH")
        value.update(decision="APPROVED", scope="TASK_SCOPED", reason="APPROVAL_PERSISTED",
            change_access="TASK_SCOPED_AT_APPROVAL" if checked["effect"] == "write" else "NOT_EVALUATED")
    elif phase == "DISPATCHED":
        if pending.get("execution_state") == "DISPATCHED":
            value.update(decision="STARTED", reason="NATIVE_DISPATCH_RECORDED")
        elif pending.get("execution_state") == "CONSUMED_START_FAILED":
            value.update(decision="FAILED", reason="START_FAILED")
        else:
            raise ValueError("OBSERVATION_DISPATCH_MISMATCH")
        checked = pending.get("execution_eligibility") or {}
        if checked.get("schema") == eligibility.SCHEMA:
            checked = eligibility.validate_execution_eligibility(checked)
            selection = read_selection(checked)
            if checked["result"] != "EXECUTION_ELIGIBLE":
                raise ValueError("OBSERVATION_DISPATCH_NOT_ELIGIBLE")
            value.update(selection, read_access="READ_ONLY_AT_ADMISSION", change_access="NONE")
    elif phase == "COMPLETED":
        receipt = pending.get("execution_receipt") or {}
        if receipt.get("schema") == "gg.action-execution-result.v1":
            if receipt.get("result") == "ACTION_EXECUTED" and receipt.get("action_executed") is True:
                value.update(decision="COMPLETED", reason="NATIVE_COMPLETION_RECORDED")
            elif receipt.get("result") in {"ACTION_EXECUTION_FAILED", "ACTION_NOT_EXECUTED"} and receipt.get("action_executed") is False:
                value.update(decision="FAILED", reason="NATIVE_COMPLETION_FAILED")
            from backend.safe_tool_contract import receipt_permission_evidence
            facts = receipt_permission_evidence(receipt)
            if facts.get("status") == "RECORDED":
                try:
                    checked = eligibility.validate_execution_eligibility(pending.get("execution_eligibility"))
                    selection = read_selection(checked)
                    request = checked.get("safe_tool_request") or {}
                    if (selection["profile"] == facts["profile"] and request.get("request_id") == receipt.get("request_id")
                            and checked["eligibility_binding_sha256"] == receipt.get("eligibility_binding_sha256")
                            and checked["safe_tool_request_sha256"] == receipt.get("safe_tool_request_sha256")):
                        value.update(selection)
                except (ValueError, TypeError, KeyError):
                    pass
    elif phase == "DENIED":
        value.update(decision="DENIED", reason="REJECTED" if pending.get("status") == "REJECTED" else "NATIVE_OPERATION_BLOCKED",
                     read_access="DENIED", change_access="DENIED")
    else:
        raise ValueError("OBSERVATION_PHASE_UNKNOWN")
    return value

def settings_permission_result(adapter, operation, native_result):
    """Small history projection of the existing result view; no raw result."""
    result = {"adapter": "UNKNOWN", "operation": "UNKNOWN", "profile": "UNKNOWN",
        "status": "UNKNOWN", "effect_class": "UNKNOWN", "persistent_write_authority": "UNKNOWN",
        "network_authority": "UNKNOWN", "current_authority": "NOT_REVALIDATED",
        "action_authority": "NONE", "provenance": "UNKNOWN"}
    try:
        # Reuse the same strict native validators as tool_result_view; this
        # small producer projection needs no source-catalog filesystem read.
        if adapter == "safe-tools":
            from backend.safe_tool_contract import receipt_permission_evidence
            facts = receipt_permission_evidence(native_result)
            if facts.get("status") != "RECORDED" or facts.get("profile") != operation:
                return result
            result.update(adapter=adapter, operation=operation, profile=facts["profile"], status=facts["response_status"],
                effect_class=facts["effect_class"], persistent_write_authority=facts["persistent_write_authority"],
                network_authority=facts["network_authority"], provenance="VALIDATED_SAFE_TOOL_RECEIPT")
        elif adapter == "desktop" and isinstance(native_result, dict) and native_result.get("action") == operation:
            # The existing desktop validator owns its exact public enum/schema.
            from backend.desktop_operator import permission_facts
            checked = permission_facts(native_result)
            if checked.get("restriction") == "HISTORICAL_NOT_REVALIDATED":
                result.update(adapter=adapter, operation=operation, status=checked["decision"], effect_class=checked["effect_class"],
                              provenance="NATIVE_DESKTOP_RECEIPT")
    except (ValueError, TypeError, KeyError, OSError):
        pass
    return result


# Package discovery is passive metadata, separate from contribution enablement.
_PACKAGE_FORMATS = {'skill': 'SKILL', 'codex-plugin': 'CODEX_PLUGIN',
                    'gg-profile': 'GG_PROFILE', 'declared': 'DECLARED'}
_PACKAGE_MAX_SOURCES = 64
_PACKAGE_MAX_ENTRIES = 128
_PACKAGE_MAX_RESOURCES = 64
_PACKAGE_MAX_FILE = 128 * 1024
_PACKAGE_MAX_BYTES = 512 * 1024
_PACKAGE_MAX_FILES = 64
_PACKAGE_COMPONENT_FIELDS = ('publisher', 'maintainer', 'maintenance', 'version_requirements')


def _package_text(value, maximum=1000):
    return ' '.join(value.split())[:maximum] if isinstance(value, str) else ''


def _package_strings(value):
    if isinstance(value, str):
        return [_package_text(value)] if _package_text(value) else []
    if isinstance(value, list) and len(value) <= _PACKAGE_MAX_RESOURCES:
        return list(dict.fromkeys(_package_text(v) for v in value if isinstance(v, str) and _package_text(v)))
    return []


def _package_component_metadata(value):
    """Optional source declarations, never inferred from motor/provider context."""
    result = {}
    for field in _PACKAGE_COMPONENT_FIELDS[:3]:
        raw = value.get(field)
        text = _package_text(raw) if isinstance(raw, str) and len(raw) <= 512 else ''
        if text and not any(ord(char) < 32 or ord(char) == 127 for char in text):
            result[field] = text
    versions = value.get('version_requirements', [])
    if isinstance(versions, str):
        versions = [versions]
    if (isinstance(versions, list) and len(versions) <= 32
            and all(isinstance(item, str) and 0 < len(item) <= 512 for item in versions)):
        versions = sorted(set(_package_text(item) for item in versions if _package_text(item)))
        if versions and not any(ord(char) < 32 or ord(char) == 127 for item in versions for char in item):
            result['version_requirements'] = versions
    return result


def _package_path_syntax(path):
    """Validate a location lexically before any filesystem metadata lookup."""
    path = Path(path)
    raw = str(path)
    if (not path.is_absolute() or '..' in path.parts or '\x00' in raw
            or raw.startswith(('\\\\', '//'))):
        raise ValueError('PACKAGE_PATH_INVALID')
    return path


def _package_regular_path(path, directory=False):
    """No relative, UNC, link, junction or nonregular metadata read."""
    import stat
    path = _package_path_syntax(path)
    for part in reversed((path, *path.parents)):
        item = os.stat(part, follow_symlinks=False)
        if stat.S_ISLNK(item.st_mode) or getattr(item, 'st_file_attributes', 0) & 0x400:
            raise ValueError('PACKAGE_REPARSE_REJECTED')
    item = os.stat(path, follow_symlinks=False)
    if directory and not stat.S_ISDIR(item.st_mode):
        raise ValueError('PACKAGE_DIRECTORY_REQUIRED')
    if not directory and not (stat.S_ISREG(item.st_mode) or stat.S_ISDIR(item.st_mode)):
        raise ValueError('PACKAGE_NONREGULAR_REJECTED')
    return path.resolve(strict=True), item


class _PackageReader:
    """Bounded public package reads, with a catalog-wide shared byte budget."""
    def __init__(self, root, budget=None, *, max_file=None,
                 max_bytes=None, max_files=None, max_entries=None):
        max_file = _PACKAGE_MAX_FILE if max_file is None else max_file
        max_bytes = _PACKAGE_MAX_BYTES if max_bytes is None else max_bytes
        max_files = _PACKAGE_MAX_FILES if max_files is None else max_files
        max_entries = _PACKAGE_MAX_ENTRIES if max_entries is None else max_entries
        limits = ((max_file, 4 * 1024 * 1024), (max_bytes, 16 * 1024 * 1024),
                  (max_files, 128), (max_entries, 256))
        if any(type(value) is not int or not 1 <= value <= maximum for value, maximum in limits):
            raise ValueError('PACKAGE_READ_LIMIT_INVALID')
        self.max_file, self.max_bytes = max_file, max_bytes
        self.max_files, self.max_entries = max_files, max_entries
        self.root = _package_regular_path(root, directory=True)[0]
        self.budget = budget if budget is not None else {'bytes': 0, 'files': 0}

    def _path(self, relative):
        if not isinstance(relative, str) or len(relative) > 500 or '\\' in relative or '\x00' in relative:
            raise ValueError('PACKAGE_RESOURCE_INVALID')
        ref = Path(relative)
        if ref.is_absolute() or '..' in ref.parts or not ref.parts or ':' in relative:
            raise ValueError('PACKAGE_RESOURCE_INVALID')
        for part in ref.parts:
            lower = part.lower()
            public_dot = relative in {'.codex-plugin', '.codex-plugin/plugin.json', '.app.json'}
            if ((part.startswith('.') and not public_dot)
                    or lower in {'sessions', 'shared-memory', 'mandate-store', 'node_modules'}
                    or re.search(r'(^|[._-])(auth|secret|credential|password|token|cookie)([._-]|$)', lower)
                    or lower in {'config.toml', 'config.json', 'environment.json'}):
                raise ValueError('PACKAGE_PRIVATE_RESOURCE_REJECTED')
        return self.root / ref

    def resource(self, relative):
        import stat
        result = {'path': relative, 'status': 'UNKNOWN', 'kind': 'UNKNOWN'}
        try:
            path = self._path(relative)
            _, metadata = _package_regular_path(path)
            result.update(status='PRESENT', kind='DIRECTORY' if stat.S_ISDIR(metadata.st_mode) else 'FILE')
        except FileNotFoundError:
            result.update(status='MISSING', code='PACKAGE_RESOURCE_MISSING')
        except (ValueError, OSError):
            result.update(status='BLOCKED', code='PACKAGE_RESOURCE_UNAVAILABLE')
        return result

    def read_bytes(self, relative):
        import hashlib
        import stat
        from backend.platform_files import secure_open, NOFOLLOW, CLOEXEC, NONBLOCK
        path = self._path(relative)
        _, expected = _package_regular_path(path)
        if not stat.S_ISREG(expected.st_mode) or expected.st_nlink != 1:
            raise ValueError('PACKAGE_REGULAR_SINGLE_LINK_REQUIRED')
        if (expected.st_size > self.max_file or self.budget['files'] >= self.max_files
                or self.budget['bytes'] + expected.st_size > self.max_bytes):
            raise ValueError('PACKAGE_READ_BUDGET')
        descriptor = secure_open(path, os.O_RDONLY | NOFOLLOW | CLOEXEC | NONBLOCK | getattr(os, 'O_BINARY', 0))
        try:
            before = os.fstat(descriptor)
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                    expected.st_dev, expected.st_ino, expected.st_size, expected.st_mtime_ns):
                raise ValueError('PACKAGE_SOURCE_CHANGED')
            data = os.read(descriptor, min(self.max_file, self.max_bytes - self.budget['bytes']) + 1)
            self.budget['bytes'] += len(data); self.budget['files'] += 1
            after = os.fstat(descriptor)
            if (before.st_size != len(data) or len(data) > self.max_file
                    or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)):
                raise ValueError('PACKAGE_SOURCE_CHANGED_OR_BUDGET')
            _, current = _package_regular_path(path)
            if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) != (
                    before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns):
                raise ValueError('PACKAGE_SOURCE_CHANGED')
            return data, {'path': relative, 'source_sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
        finally:
            os.close(descriptor)

    def read(self, relative):
        raw, reference = self.read_bytes(relative)
        return raw.decode('utf-8-sig'), reference

    def children(self, relative=''):
        path = self.root if not relative else self._path(relative)
        _package_regular_path(path, directory=True)
        names = []
        with os.scandir(path) as entries:
            for entry in entries:
                if len(names) >= self.max_entries:
                    raise ValueError('PACKAGE_DIRECTORY_BUDGET')
                names.append(entry.name)
        return sorted(names)


def _package_frontmatter(text):
    """Only literal scalar/JSON-list frontmatter; unsupported YAML stays unknown."""
    if not text.startswith('---\n'):
        return {}, ['FRONTMATTER_MISSING']
    end = text.find('\n---', 4)
    if end < 0 or end > 16384:
        return {}, ['FRONTMATTER_INVALID']
    result = {}; gaps = []
    allowed = {'name', 'description', 'version', 'task', 'type', 'content_kind',
               'supported_engines', 'requirements', 'resources', 'attachments',
               *_PACKAGE_COMPONENT_FIELDS, 'catalog_terms'}
    for line in text[4:end].splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)', line)
        if not match:
            gaps.append('FRONTMATTER_UNSUPPORTED'); continue
        key, value = match.groups()
        if key not in allowed:
            continue
        if key in result:
            raise ValueError('PACKAGE_DUPLICATE_FIELD')
        if value.startswith(('"', '[')) or (key == 'catalog_terms' and value.startswith('{')):
            try: value = json.loads(value)
            except ValueError:
                gaps.append('FRONTMATTER_UNSUPPORTED'); continue
        elif value.startswith("'") and value.endswith("'"):
            value = value[1:-1].replace("''", "'")
        elif value.startswith(('>', '|', '{', '&', '*', '!')):
            gaps.append('FRONTMATTER_UNSUPPORTED'); continue
        result[key] = value
    return result, sorted(set(gaps))


def _package_json(text):
    def object_pairs(pairs):
        output = {}
        for key, value in pairs:
            if key in output: raise ValueError('PACKAGE_DUPLICATE_FIELD')
            output[key] = value
        return output
    value = json.loads(text, object_pairs_hook=object_pairs)
    if not isinstance(value, dict):
        raise ValueError('PACKAGE_MANIFEST_NOT_OBJECT')
    return value


def _package_urls(values):
    from urllib.parse import urlsplit, urlunsplit
    result = []
    for value in _package_strings(values):
        try:
            url = urlsplit(value)
            if (url.scheme in {'https', 'http'} and url.hostname and not url.username and not url.password
                    and not url.query and not url.fragment and len(value) <= 500):
                result.append(urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path, '', '')))
        except ValueError:
            pass
    return sorted(set(result))


def _package_flow_policy(project, engine, provider, budget=None):
    """Report only the current source-declared FLOW/Codex restrictions."""
    if engine != 'FLOW' or provider.lower() not in {'codex', 'openai'}:
        return None
    import ast
    try:
        reader = _PackageReader(project, budget)
        text, reference = reader.read('backend/flow_providers.py')
        tree = ast.parse(text)
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CodexProvider')
        policy = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == '_policy')
        blocked = []
        for loop in policy.body:
            if not (isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                    and loop.target.id == 'feature' and len(loop.body) == 1):
                continue
            statement = loop.body[0]
            if not (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                    and isinstance(statement.value, ast.Constant) and statement.value.value is False):
                continue
            target = statement.targets[0]
            if not (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                    and target.value.id == 'config' and isinstance(target.slice, ast.BinOp)
                    and isinstance(target.slice.op, ast.Add) and isinstance(target.slice.left, ast.Constant)
                    and target.slice.left.value == 'features.' and isinstance(target.slice.right, ast.Name)
                    and target.slice.right.id == 'feature'):
                continue
            declared = ast.literal_eval(loop.iter)
            if not isinstance(declared, (tuple, list)): continue
            blocked.extend(name for name in ('apps', 'plugins', 'remote_plugin') if name in declared)
        for node in ast.walk(policy):
            if isinstance(node, ast.Dict):
                if any(isinstance(key, ast.Constant) and key.value == 'mcp_servers'
                       and isinstance(value, ast.Dict) and not value.keys
                       for key, value in zip(node.keys, node.values)):
                    blocked.append('mcp')
        return {'status': 'SOURCE_DECLARED', 'blocked': blocked, 'reference': reference,
                'runtime_verified': False} if blocked else None
    except (OSError, ValueError, StopIteration, SyntaxError, TypeError, RecursionError):
        return {'status': 'UNKNOWN', 'blocked': [], 'runtime_verified': False}


def package_catalog(context=None):
    """Inspect bounded local declarations only; never install, import, load or run packages.

    sources entries require an explicit package-directory path and known format.
    Context motor/task metadata is declaration, never runtime readiness evidence.
    """
    import hashlib
    import stat
    from backend.application_paths import PROJECT_ROOT
    if context is None: context = {}
    if not isinstance(context, dict): raise ValueError('PACKAGE_CONTEXT_INVALID')
    project = Path(context.get('project_root', PROJECT_ROOT))
    project = _package_regular_path(project, directory=True)[0]
    engine = _package_text(context.get('engine'), 100).upper()
    provider = _package_text(context.get('provider'), 100)
    task = _package_text(context.get('task'), 200)
    explicit = context.get('sources', [])
    if not isinstance(explicit, list) or len(explicit) > _PACKAGE_MAX_SOURCES:
        raise ValueError('PACKAGE_SOURCE_BUDGET')
    sources = []; omissions = []; aliases = []
    if context.get('include_bundled', True):
        for folder, format_name in (('skills', 'skill'), ('knowledge/web-gpts', 'gg-profile')):
            try:
                container = _PackageReader(project / folder)
                names = container.children()
            except FileNotFoundError:
                continue
            except (ValueError, OSError):
                omissions.append({'code': 'BUNDLED_ROOT_UNAVAILABLE', 'source': folder}); continue
            for name in names:
                if name.startswith('.'):
                    continue
                path = project / folder / name
                try:
                    # Gate each discovered child and manifest before following metadata.
                    _, child_info = _package_regular_path(path)
                    if not stat.S_ISDIR(child_info.st_mode):
                        continue
                    manifest = path / ('SKILL.md' if format_name == 'skill' else 'MANIFEST.json')
                    _, manifest_info = _package_regular_path(manifest)
                    if not stat.S_ISREG(manifest_info.st_mode):
                        continue
                except FileNotFoundError:
                    continue
                except (ValueError, OSError) as error:
                    code = str(error) if isinstance(error, ValueError) else ''
                    omissions.append({'code': code if re.fullmatch(r'PACKAGE_[A-Z_]+', code)
                                      else 'BUNDLED_PACKAGE_UNAVAILABLE', 'source': folder + '/' + name})
                    continue
                sources.append({'path': str(path), 'format': format_name,
                                'management': 'LOCAL_EDITABLE', 'bundled': True})
    expected = project / 'skills'
    for name in ('.agents/skills', '.grok/skills'):
        alias = project / name
        try:
            if alias.is_symlink() or (os.name == 'nt' and alias.is_junction()):
                if alias.resolve(strict=True) == expected.resolve(strict=True):
                    aliases.append(name)
                else:
                    omissions.append({'code': 'TRUSTED_ALIAS_TARGET_CHANGED', 'source': name})
        except (OSError, RuntimeError):
            omissions.append({'code': 'TRUSTED_ALIAS_UNAVAILABLE', 'source': name})
    sources.extend({key: value for key, value in item.items() if key != 'bundled'}
                   if isinstance(item, dict) else item for item in explicit)
    if len(sources) > _PACKAGE_MAX_SOURCES:
        sources = sources[:_PACKAGE_MAX_SOURCES]
        omissions.append({'code': 'PACKAGE_SOURCE_BUDGET'})
    budget = {'bytes': 0, 'files': 0}; rows_by_id = {}
    for source_index, source in enumerate(sources):
        if not isinstance(source, dict):
            omissions.append({'code': 'PACKAGE_SOURCE_INVALID'}); continue
        raw_format = source.get('format')
        format_name = _PACKAGE_FORMATS.get(raw_format) if isinstance(raw_format, str) else None
        if not format_name:
            omissions.append({'code': 'PACKAGE_FORMAT_UNKNOWN'}); continue
        try:
            root = _package_path_syntax(source.get('path', ''))
            if source.get('format') == 'skill':
                for alias in aliases:
                    prefix = project / alias
                    if root.parent == prefix:
                        root = project / 'skills' / root.name
            reader = _PackageReader(root, budget)
            root = reader.root
            relative = {'SKILL': 'SKILL.md', 'CODEX_PLUGIN': '.codex-plugin/plugin.json',
                        'GG_PROFILE': 'MANIFEST.json', 'DECLARED': ''}[format_name]
            findings = []; manifest = None
            if relative:
                text, manifest = reader.read(relative)
                manifest['format'] = format_name
                if format_name == 'SKILL':
                    metadata, findings = _package_frontmatter(text.replace('\r\n', '\n'))
                else:
                    metadata = _package_json(text)
            else:
                metadata = source
            name = _package_text(metadata.get('name') or metadata.get('package_name') or root.name, 200)
            purpose = _package_text(metadata.get('description') or metadata.get('purpose') or metadata.get('task'))
            package_task = _package_text(source.get('task') or metadata.get('task') or task, 200)
            package_provider = _package_text(source.get('provider') or provider, 100)
            upstream_id = _package_text(source.get('upstream_id') or metadata.get('upstream_id'), 200) or None
            supported = sorted(set(_package_strings(source.get('supported_engines') or metadata.get('supported_engines'))))
            version = _package_text(metadata.get('version'), 100) or None
            if version is None: findings.append('VERSION_NOT_DECLARED')
            content_kind = {'SKILL': 'SKILL', 'CODEX_PLUGIN': 'PLUGIN'}.get(format_name, 'UNKNOWN')
            declared_kind = str(metadata.get('content_kind') or metadata.get('type') or source.get('content_kind') or '').upper()
            if declared_kind in {'COURSE', 'EXAMPLE', 'SKILL', 'PLUGIN'}: content_kind = declared_kind
            artifact_kind = {'SKILL': 'INSTRUCTION_PACKAGE', 'CODEX_PLUGIN': 'EXTENSION_MANIFEST',
                             'GG_PROFILE': 'PROFILE_MANIFEST'}.get(format_name, 'UNKNOWN')
            if format_name == 'DECLARED' and source.get('artifact_kind') in {'CLI', 'SDK', 'EXTENSION_MANIFEST'}:
                artifact_kind = source['artifact_kind']
            management = source.get('management', 'UNKNOWN')
            if management not in {'LOCAL_EDITABLE', 'UPSTREAM_MANAGED', 'LOCAL_VARIANT'}: management = 'UNKNOWN'
            resources = []; instructions = []
            declared = []
            for field in ('files', 'resources', 'attachments'):
                items = metadata.get(field, [])
                if not isinstance(items, list) or len(items) > _PACKAGE_MAX_RESOURCES:
                    if items: findings.append('RESOURCE_DECLARATION_UNSUPPORTED')
                    continue
                for value in items:
                    path = value.get('path') if isinstance(value, dict) else value
                    if isinstance(path, str): declared.append((path, field))
            if format_name == 'SKILL': instructions.append({'path': 'SKILL.md', 'status': 'PRESENT'})
            for field in ('skills', 'apps') if format_name == 'CODEX_PLUGIN' else ():
                for value in _package_strings(metadata.get(field)):
                    declared.append((value.removeprefix('./').rstrip('/'), field))
            if len(declared) > _PACKAGE_MAX_RESOURCES:
                declared = declared[:_PACKAGE_MAX_RESOURCES]; findings.append('RESOURCE_BUDGET')
            for path, declaration in declared:
                resource = reader.resource(path); resource['declaration'] = declaration
                resources.append(resource)
                if resource['status'] != 'PRESENT': findings.append('DECLARED_RESOURCE_' + resource['status'])
                if declaration == 'files' and path.endswith(('SKILL.md', 'INSTRUKTIONER.txt')):
                    instructions.append({'path': path, 'status': resource['status']})
            requirements = _package_strings(metadata.get('requirements') or metadata.get('required_capabilities'))
            component_input = {key: metadata.get(key, source.get(key)) for key in _PACKAGE_COMPONENT_FIELDS}
            component = _package_component_metadata(component_input)
            if any(value not in (None, '', []) and key not in component
                   for key, value in component_input.items()):
                findings.append('COMPONENT_METADATA_UNSUPPORTED')
            terms = metadata.get('catalog_terms', source.get('catalog_terms'))
            if terms is not None:
                from backend.package_catalog_terms import normalize_terms
                try:
                    terms = normalize_terms(terms)
                except (ValueError, TypeError, RecursionError):
                    terms = None
                    findings.append('CATALOG_TERMS_UNSUPPORTED')
            origins = [{'kind': 'CANONICAL_PATH', 'value': str(root), 'provenance': 'LOCAL_STATIC'}]
            for url in _package_urls(_package_strings(source.get('origin_urls')) +
                                     _package_strings(metadata.get('homepage')) +
                                     _package_strings(metadata.get('repository'))):
                origins.append({'kind': 'DECLARED_URL', 'value': url, 'provenance': 'DECLARATION'})
            if root.parent == project / 'skills':
                origins.extend({'kind': 'TRUSTED_ALIAS', 'value': str(project / alias / root.name),
                                'provenance': 'EXACT_CANONICAL_TARGET'} for alias in aliases)
            incoming_origins = source.get('origin_records', [])
            if isinstance(incoming_origins, list) and len(incoming_origins) <= 64:
                for incoming in incoming_origins:
                    value = incoming.get('value') if isinstance(incoming, dict) else None
                    if isinstance(value, str) and 0 < len(value) <= 2048:
                        origin = {'kind': 'IMPORTED_SOURCE', 'value': value,
                                  'provenance': 'TRANSPORT_DECLARATION'}
                        if origin not in origins:
                            origins.append(origin)
            identity_parts = [str(root), format_name, package_provider, package_task, supported]
            if format_name == 'DECLARED':
                identity_parts.extend([artifact_kind, content_kind, name, upstream_id])
            identity = json.dumps(identity_parts, ensure_ascii=False)
            package_id = 'package-' + hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]
            row = {'id': package_id, 'root': str(root), 'format': format_name, 'entrypoint': relative,
                   'name': name, 'artifact_kind': artifact_kind, 'content_kind': content_kind,
                   'management': management, 'management_provenance': 'BUNDLED_SOURCE' if source.get('bundled') else 'CALLER_DECLARED',
                   'version': {'declared': version, 'status': 'DECLARED' if version else 'MISSING', 'loaded': None},
                   'purpose': purpose, 'supported_engines': supported, 'task': package_task,
                   'provider': package_provider, 'upstream_id': upstream_id,
                   'upstream_provenance': 'DECLARATION_ONLY', 'origins': origins, 'manifest': manifest,
                   'declared_resources': resources, 'requirements': requirements, 'instructions': instructions,
                   'stages': {'artifact': {'status': 'PRESENT' if relative else 'DECLARATION_ONLY'},
                              'installation': {'status': 'UNKNOWN'},
                              'discovery': {'status': 'CATALOG_DETECTED', 'scope': 'LOCAL_STATIC', 'engine_verified': False},
                              'loading': {'status': 'UNKNOWN'}, 'integration': {'status': 'UNKNOWN'}},
                   'findings': sorted(set(findings)), 'action_authority': 'NONE', 'executed': False}
            row.update(component)
            if terms is not None:
                from backend.package_catalog_terms import terms_view
                row['catalog_terms'] = terms
                row['catalog_terms_view'] = terms_view(terms)
            if package_id in rows_by_id:
                previous = rows_by_id[package_id]
                previous['origins'].extend(origin for origin in origins if origin not in previous['origins'])
            else:
                rows_by_id[package_id] = row
        except (ValueError, OSError, UnicodeError, TypeError, RecursionError) as error:
            code = str(error) if isinstance(error, ValueError) else ''
            omissions.append({'code': code if re.fullmatch(r'PACKAGE_[A-Z_]+', code)
                              else 'PACKAGE_METADATA_UNAVAILABLE', 'format': format_name, 'source_index': source_index})
    policy = _package_flow_policy(project, engine, provider, budget)
    rows = sorted(rows_by_id.values(), key=lambda row: (row['name'].casefold(), row['id']))
    for row in rows:
        row['origins'].sort(key=lambda origin: (origin['kind'], origin['value']))
        revision_fields = {key: row[key] for key in ('manifest', 'name', 'artifact_kind', 'content_kind',
            'management', 'version', 'purpose', 'supported_engines', 'task', 'provider', 'upstream_id',
            'declared_resources', 'requirements', 'origins')}
        revision_fields.update({key: row[key] for key in _PACKAGE_COMPONENT_FIELDS if key in row})
        if 'catalog_terms' in row:
            revision_fields['catalog_terms'] = row['catalog_terms']
        row['source_revision'] = hashlib.sha256(json.dumps(revision_fields, sort_keys=True,
            ensure_ascii=False).encode('utf-8')).hexdigest()
    if policy and 'plugins' in policy.get('blocked', []):
        for row in rows:
            if row['format'] == 'CODEX_PLUGIN':
                row['stages']['integration'] = {'status': 'POLICY_BLOCKED', 'scope': 'SOURCE_DECLARED_FLOW_CODEX'}
    from backend.package_catalog_terms import quota_pool_view
    pools = quota_pool_view([dict(offer, id=row['id'] + ':' + offer['id'])
        for row in rows for offer in row.get('catalog_terms_view', {}).get('offers', [])])
    return {'schema': 'gg.workbench.package-catalog.v1', 'packages': rows, 'omissions': omissions,
            'catalog_terms_quota_pools': pools,
            'context': {'engine': engine, 'provider': provider, 'task': task, 'runtime_verified': False,
                        'evidence': {'provenance': 'CALLER_SUPPLIED', 'status': 'NOT_VERIFIED',
                                     'notes': _package_strings(context.get('evidence'))[:16]}},
            'policy': policy, 'measurement': dict(budget), 'executed': False, 'action_authority': 'NONE',
            'status': 'INCOMPLETE' if omissions or any(row['findings'] for row in rows) else 'STATIC_INVENTORY',
            'coverage': {'01': 'DECLARED_ARTIFACT_TYPES', '02': 'MISSING_VERSION_AND_DECLARED_RESOURCE',
                         '03': 'EXACT_ALIASES_ONLY_EXTERNAL_EQUIVALENCE_UNKNOWN', '04': 'DECLARED_CONTENT_TYPES',
                         '05': 'KNOWN_STATIC_MANIFEST_FORMATS', '06': 'SEPARATE_STAGES_RUNTIME_UNKNOWN',
                         '07': 'ORIGIN_TASK_ENGINE_IDENTITY', '08': 'DECLARED_RESOURCE_EXISTENCE_ONLY',
                         '09': 'DECLARED_MANAGEMENT_ONLY', '10': 'EXPLICIT_SOURCE_BOUND_BASELINE_API',
                         '11': 'LOCAL_TRANSFER_STATIC_AVAILABILITY'}}




def package_reference(package_ref, context=None):
    """Resolve only a current host-catalog identity; caller paths grant no access."""
    if isinstance(package_ref, str):
        identity, expected_revision = package_ref, None
    elif isinstance(package_ref, dict) and set(package_ref) <= {'id', 'source_revision'}:
        identity = package_ref.get('id')
        expected_revision = package_ref.get('source_revision')
    else:
        raise ValueError('PACKAGE_REFERENCE_INVALID')
    if (not isinstance(identity, str) or not re.fullmatch(r'package-[a-f0-9]{24}', identity)
            or (expected_revision is not None and (not isinstance(expected_revision, str)
                or not re.fullmatch(r'[a-f0-9]{64}', expected_revision)))):
        raise ValueError('PACKAGE_REFERENCE_INVALID')
    catalog = package_catalog(context)
    row = next((row for row in catalog['packages'] if row['id'] == identity), None)
    result = {'schema': 'gg.workbench.package-reference.v1', 'status': 'NOT_FOUND',
              'reference': {'id': identity}, 'package': None, 'action_authority': 'NONE',
              'catalog_omissions': catalog['omissions'], 'executed': False}
    if row is None: return result
    result['reference']['source_revision'] = row['source_revision']
    if expected_revision is not None and expected_revision != row['source_revision']:
        result['status'] = 'STALE'
        return result
    result.update(status='FOUND', package=row)
    return result





_PACKAGE_BASELINE_REGISTRY_BYTES = 1024 * 1024
_PACKAGE_BASELINE_SCHEMA = "gg.workbench.package-baseline.v1"
_PACKAGE_BASELINE_COUNT = 32
_PACKAGE_BASELINE_FILES = 128
_PACKAGE_BASELINE_OMISSIONS = 32
_PACKAGE_BASELINE_BYTES = 32 * 1024
_PACKAGE_BASELINES_BYTES = 256 * 1024


def _baseline_text(value, maximum=256, *, empty=False):
    if (not isinstance(value, str) or len(value) > maximum or (not value and not empty)
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    return value


def _baseline_hash(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    return value


def _baseline_relative(value, *, empty=False):
    value = _baseline_text(value, 512, empty=empty)
    if not value and empty:
        return value
    if (value.startswith("/") or "\\" in value or ":" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    return value


def _baseline_mapping(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    return value


def _baseline_strings(value, maximum=32):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError("PACKAGE_BASELINE_BUDGET")
    result = [_baseline_text(item, 512) for item in value]
    if len(result) != len(set(result)):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    return sorted(result)


def _baseline_ref(value):
    value = _baseline_mapping(value, ("id", "source_revision"))
    return {"id": _baseline_text(value["id"], 180),
            "source_revision": _baseline_hash(value["source_revision"])}


def _baseline_record(value):
    """Normalize only inert, bounded declarations and actual read receipts."""
    import datetime
    value = _baseline_mapping(value, ("schema", "reference", "name", "declaration", "manifest",
                                     "content_refs", "omissions", "review_status", "coverage", "created_at"))
    if value["schema"] != _PACKAGE_BASELINE_SCHEMA:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    declaration = value["declaration"]
    if not isinstance(declaration, dict):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    component = {key: declaration[key] for key in _PACKAGE_COMPONENT_FIELDS if key in declaration}
    _baseline_mapping({key: item for key, item in declaration.items()
                       if key not in (*_PACKAGE_COMPONENT_FIELDS, 'catalog_terms')},
                      ("format", "task", "provider", "supported_engines", "management", "version", "origins", "requirements"))
    if _package_component_metadata(component) != component:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    for field in _PACKAGE_COMPONENT_FIELDS[:3]:
        if field in component:
            _baseline_text(component[field], 512)
    if 'version_requirements' in component:
        _baseline_strings(component['version_requirements'])
    if declaration["format"] not in {"SKILL", "CODEX_PLUGIN", "GG_PROFILE", "DECLARED"}:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    version = _baseline_mapping(declaration["version"], ("declared", "status"))
    if not ((version["status"] == "MISSING" and version["declared"] is None)
            or (version["status"] == "DECLARED" and isinstance(version["declared"], str)
                and _baseline_text(version["declared"], 128))):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    origins = declaration["origins"]
    if not isinstance(origins, list) or len(origins) > 16:
        raise ValueError("PACKAGE_BASELINE_BUDGET")
    origins = [dict(_baseline_mapping(item, ("kind", "value", "provenance"))) for item in origins]
    for item in origins:
        for field in item:
            item[field] = _baseline_text(item[field], 2048 if field == "value" else 80)
    manifest = dict(_baseline_mapping(value["manifest"], ("path", "source_sha256", "bytes", "format")))
    manifest["path"] = _baseline_relative(manifest["path"])
    manifest["source_sha256"] = _baseline_hash(manifest["source_sha256"])
    manifest["format"] = _baseline_text(manifest["format"], 80)
    if type(manifest["bytes"]) is not int or not 0 <= manifest["bytes"] <= 8 * 1024 * 1024:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    refs = value["content_refs"]
    if not isinstance(refs, list) or not 1 <= len(refs) <= _PACKAGE_BASELINE_FILES:
        raise ValueError("PACKAGE_BASELINE_BUDGET")
    refs = [dict(_baseline_mapping(item, ("path", "status", "source_sha256", "bytes"))) for item in refs]
    for item in refs:
        if item["status"] in {"PRESENT", "CHANGED"}:
            item["path"] = _baseline_relative(item["path"])
            item["source_sha256"] = _baseline_hash(item["source_sha256"])
            if type(item["bytes"]) is not int or not 0 <= item["bytes"] <= 8 * 1024 * 1024:
                raise ValueError("PACKAGE_BASELINE_INVALID")
        elif item["status"] in {"MISSING", "BLOCKED", "UNKNOWN"}:
            # Rejected declaration paths are inert evidence, never file targets.
            item["path"] = _baseline_text(item["path"], 512)
            if item["source_sha256"] is not None or item["bytes"] is not None:
                raise ValueError("PACKAGE_BASELINE_INVALID")
        else:
            raise ValueError("PACKAGE_BASELINE_INVALID")
    if len({item["path"] for item in refs}) != len(refs):
        raise ValueError("PACKAGE_BASELINE_INVALID")
    observed_manifest = next((item for item in refs if item["path"] == manifest["path"]), None)
    if (observed_manifest is None or observed_manifest["status"] != "PRESENT"
            or any(observed_manifest[field] != manifest[field] for field in ("source_sha256", "bytes"))):
        raise ValueError("PACKAGE_BASELINE_MANIFEST_UNVERIFIED")
    omissions = value["omissions"]
    if not isinstance(omissions, list) or len(omissions) > _PACKAGE_BASELINE_OMISSIONS:
        raise ValueError("PACKAGE_BASELINE_BUDGET")
    omissions = [dict(_baseline_mapping(item, ("path", "code"))) for item in omissions]
    for item in omissions:
        item["path"] = _baseline_text(item["path"], 512, empty=True)
        item["code"] = _baseline_text(item["code"], 128)
    review = value["review_status"]
    if review not in {"STATIC_REVIEW", "INCOMPLETE"}:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    coverage = "COMPLETE_STATIC" if (review == "STATIC_REVIEW" and not omissions
                                      and all(item["status"] == "PRESENT" for item in refs)) else "PARTIAL"
    if value["coverage"] != coverage:
        raise ValueError("PACKAGE_BASELINE_INVALID")
    created = _baseline_text(value["created_at"], 40)
    try:
        if datetime.datetime.fromisoformat(created).utcoffset() is None:
            raise ValueError("PACKAGE_BASELINE_INVALID")
    except (ValueError, OverflowError):
        raise ValueError("PACKAGE_BASELINE_INVALID") from None
    result = {
        "schema": _PACKAGE_BASELINE_SCHEMA, "reference": _baseline_ref(value["reference"]),
        "name": _baseline_text(value["name"], 256),
        "declaration": {"format": declaration["format"],
            "task": _baseline_text(declaration["task"], 512, empty=True),
            "provider": _baseline_text(declaration["provider"], 128, empty=True),
            "supported_engines": _baseline_strings(declaration["supported_engines"]),
            "management": _baseline_text(declaration["management"], 80),
            "version": dict(version), "origins": origins,
            "requirements": _baseline_strings(declaration["requirements"])},
        "manifest": manifest, "content_refs": sorted(refs, key=lambda item: item["path"]),
        "omissions": sorted(omissions, key=lambda item: (item["path"], item["code"])),
        "review_status": review, "coverage": coverage, "created_at": created,
    }
    result['declaration'].update(component)
    if 'catalog_terms' in declaration:
        from backend.package_catalog_terms import normalize_terms
        result['declaration']['catalog_terms'] = normalize_terms(declaration['catalog_terms'])
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > _PACKAGE_BASELINE_BYTES:
        raise ValueError("PACKAGE_BASELINE_BUDGET")
    return result


def _baseline_id(record):
    import hashlib
    bound = {key: value for key, value in record.items() if key != "created_at"}
    return hashlib.sha256(json.dumps(bound, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def _baseline_state(value, *, strict=True):
    """Preserve valid inert records in display; refuse lossy mutations."""
    omissions = []
    def invalid(code):
        if strict:
            raise ValueError(code)
        if code not in {item["code"] for item in omissions}:
            omissions.append({"code": code})
    if value is None:
        return {"baselines": {}}
    if not isinstance(value, dict):
        invalid("PACKAGE_BASELINE_INVALID")
        value = {}
    if set(value) - {"baselines", "omissions"}:
        invalid("PACKAGE_BASELINE_INVALID")
    if value.get("omissions"):
        invalid("PACKAGE_BASELINE_METADATA_OMITTED")
    records = value.get("baselines", {})
    if not isinstance(records, dict):
        invalid("PACKAGE_BASELINE_INVALID")
        records = {}
    if len(records) > _PACKAGE_BASELINE_COUNT:
        invalid("PACKAGE_BASELINE_BUDGET")
    result = {}
    for index, (identity, record) in enumerate(records.items()):
        if index >= _PACKAGE_BASELINE_COUNT:
            break
        try:
            identity = _baseline_hash(identity)
            record = _baseline_record(record)
            if identity != _baseline_id(record):
                raise ValueError("PACKAGE_BASELINE_INVALID")
        except (ValueError, TypeError, OverflowError, RecursionError) as error:
            code = str(error) if isinstance(error, ValueError) else ""
            invalid(code if re.fullmatch("PACKAGE_[A-Z_]+", code) else "PACKAGE_BASELINE_INVALID")
            continue
        result[identity] = record
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > _PACKAGE_BASELINES_BYTES:
        invalid("PACKAGE_BASELINE_BUDGET")
        result = {}
    return dict(baselines=result, **({"omissions": omissions} if omissions else {}))


def _baseline_review_record(reference, context):
    from datetime import datetime, timezone
    from backend.research_workbench import package_preflight
    requested = _baseline_ref(reference)
    receipt = package_preflight(requested, context=context)
    if (not isinstance(receipt, dict) or receipt.get("schema") != "gg.workbench.package-preflight.v1"
            or receipt.get("reference") != requested or receipt.get("package_id") != requested["id"]
            or receipt.get("source_revision") != requested["source_revision"]
            or receipt.get("executed") is not False or receipt.get("behavior_verified") is not False
            or receipt.get("authority") != "NONE"
            or receipt.get("integration") not in {"UNKNOWN", "POLICY_BLOCKED"}):
        raise ValueError("PACKAGE_BASELINE_REVIEW_INVALID")
    declaration = {key: receipt.get(key) for key in ("format", "task", "provider", "supported_engines",
                                                    "management", "origins", "requirements")}
    declaration.update({key: receipt[key] for key in _PACKAGE_COMPONENT_FIELDS if key in receipt})
    if 'catalog_terms' in receipt:
        declaration['catalog_terms'] = copy.deepcopy(receipt['catalog_terms'])
    raw_version = receipt.get("version")
    if not isinstance(raw_version, dict):
        raise ValueError("PACKAGE_BASELINE_REVIEW_INVALID")
    declaration["version"] = {key: raw_version.get(key) for key in ("declared", "status")}
    refs, omissions = receipt.get("content_refs"), receipt.get("omissions")
    resources = receipt.get("resources")
    if not isinstance(resources, list) or len(resources) > _PACKAGE_BASELINE_FILES or not isinstance(refs, list):
        raise ValueError("PACKAGE_BASELINE_REVIEW_INVALID")
    covered = {item.get("path") for item in refs if isinstance(item, dict) and isinstance(item.get("path"), str)}
    if any(not isinstance(item, dict) or not isinstance(item.get("path"), str)
           or item["path"] not in covered for item in resources):
        raise ValueError("PACKAGE_BASELINE_REVIEW_INCOMPLETE")
    complete = (receipt.get("status") == "STATIC_REVIEW" and omissions == [] and isinstance(refs, list)
                and all(isinstance(item, dict) and item.get("status") == "PRESENT" for item in refs))
    return _baseline_record({"schema": _PACKAGE_BASELINE_SCHEMA, "reference": requested,
        "name": receipt.get("name"), "declaration": declaration, "manifest": receipt.get("manifest"),
        "content_refs": refs, "omissions": omissions, "review_status": receipt.get("status"),
        "coverage": "COMPLETE_STATIC" if complete else "PARTIAL",
        "created_at": datetime.now(timezone.utc).isoformat()})


def package_baselines(path: Path | None = None):
    """List saved inert snapshots; this never discovers or writes packages."""
    state = load_state(path)
    records = state["packages"]["baselines"]
    return {"schema": "gg.workbench.package-baselines.v1",
            "omissions": copy.deepcopy(state["packages"].get("omissions", [])), "baselines": [
        dict(id=identity, **copy.deepcopy(record)) for identity, record in sorted(records.items())],
        "runtime_verified": False, "action_authority": "NONE"}


def package_baseline_snapshot(reference, context=None, path: Path | None = None):
    """An explicit local snapshot, never an install, update or activation."""
    record = _baseline_review_record(reference, context)
    identity = _baseline_id(record)
    target = path or REGISTRY_PATH
    with _registry_lock(target):
        data = load_state(target, strict=True)
        records = data["packages"]["baselines"]
        if identity not in records:
            if len(records) >= _PACKAGE_BASELINE_COUNT:
                raise ValueError("PACKAGE_BASELINE_BUDGET")
            records[identity] = record
            # Validate the entire prospective state before any publication.
            data["packages"] = _baseline_state({"baselines": records})
            save_state(data, target)
        else:
            record = records[identity]
    return {"schema": "gg.workbench.package-baseline-snapshot.v1", "status": "BASELINE_RECORDED",
            "baseline_id": identity, "baseline": copy.deepcopy(record),
            "runtime_verified": False, "action_authority": "NONE"}


def package_baseline_compare(baseline_id, reference, context=None, path: Path | None = None):
    """Compare an explicitly selected baseline with freshly read incoming files."""
    identity = _baseline_hash(baseline_id)
    baseline = load_state(path, strict=True)["packages"]["baselines"].get(identity)
    if baseline is None:
        raise ValueError("PACKAGE_BASELINE_NOT_FOUND")
    incoming = _baseline_review_record(reference, context)
    metadata = [key for key in sorted(baseline["declaration"].keys() | incoming["declaration"].keys())
                if baseline["declaration"].get(key) != incoming["declaration"].get(key)]
    if baseline["name"] != incoming["name"]:
        metadata.append("name")
    old = {item["path"]: item for item in baseline["content_refs"]}
    new = {item["path"]: item for item in incoming["content_refs"]}
    differences = []
    for name in sorted(old.keys() | new.keys()):
        before, after = old.get(name), new.get(name)
        if before == after:
            continue
        kind = ("DECLARATION_ADDED" if before is None else "DECLARATION_REMOVED" if after is None else
                ("BYTE_CHANGED" if any(before[field] != after[field] for field in ("source_sha256", "bytes"))
                 else "REVIEW_STATUS_CHANGED") if before["source_sha256"] is not None and after["source_sha256"] is not None else
                "UNVERIFIED")
        differences.append({"path": name, "comparison": kind, "baseline": before, "incoming": after})
    complete = baseline["coverage"] == incoming["coverage"] == "COMPLETE_STATIC"
    changed = bool(metadata or differences)
    return {"schema": "gg.workbench.package-baseline-compare.v1", "baseline_id": identity,
            "reference": incoming["reference"], "reference_changed": baseline["reference"] != incoming["reference"],
            "status": "INCOMPLETE" if not complete else "CHANGED" if changed else "UNCHANGED",
            "observed_changes": changed, "metadata_changes": metadata, "file_differences": differences,
            "baseline_coverage": baseline["coverage"], "incoming_coverage": incoming["coverage"],
            "omissions": {"baseline": baseline["omissions"], "incoming": incoming["omissions"]},
            "runtime_verified": False, "action_authority": "NONE"}



# Task discovery is a projection of this registry, never another plugin loader.
_TOOL_TASK_RECIPES = (
    ('flow-jobs', ('flow', 'jobs'), ('failed jobs', 'blocked jobs', 'misslyckade jobb', 'jobbstatus'), 'knowledge/tool-recipes.md'),
    ('flow-result', ('flow', 'result'), ('flow result', 'flow resultat', 'run result'), 'knowledge/flow-assistant.md'),
    ('blender-scene', ('blender', 'scene'), ('blender scene', 'blender scen', 'inspect scene', 'inspektera scen'), 'skills/gg-blender-reference-workflow/SKILL.md'),
    ('blender-clean', ('blender', 'clean'), ('clean mesh', 'mesh cleanup', 'rensa mesh', 'rensa geometri'), 'skills/gg-blender-reference-workflow/SKILL.md'),
    ('blender-export', ('blender', 'export_glb'), ('export glb', 'exportera glb', 'export blender'), 'skills/gg-blender-reference-workflow/SKILL.md'),
    ('web-snapshot', ('web', 'SNAPSHOT'), ('web snapshot', 'webbsida struktur', 'inspect webpage'), 'skills/visible-web/SKILL.md'),
    ('desktop-find', ('desktop', 'FIND'), ('find window', 'hitta fönster', 'desktop window'), 'AGENTS.md'),
    ('source-search', ('safe-tools', 'SEARCH'), ('search source', 'sök källkod', 'find in source'), None),
)


def _tool_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('utf-8')


def _tool_cursor(revision, offset):
    return 'v1.' + revision + '.' + str(offset)


def _tool_offset(cursor, revision, count):
    if cursor is None:
        return 0
    if not isinstance(cursor, str) or len(cursor) > 96:
        raise ValueError('TOOL_CURSOR_INVALID')
    match = re.fullmatch(r'v1[.]([a-f0-9]{64})[.]([1-9][0-9]{0,8})', cursor)
    if match is None:
        raise ValueError('TOOL_CURSOR_INVALID')
    if match[1] != revision:
        raise ValueError('TOOL_CURSOR_STALE')
    offset = int(match[2])
    if offset >= count:
        raise ValueError('TOOL_CURSOR_INVALID')
    return offset


def tool_discovery(task, *, limit=8, cursor=None, repo_root=None, detail=False):
    """One bounded source-catalog read, task ranking, exact reopenable references.

    Only the declared eight recipes have semantic aliases. All other queries
    use literal name/description tokens; coverage is explicitly partial.
    """
    import hashlib
    from datetime import datetime, timezone
    from backend.application_paths import PROJECT_ROOT
    if (not isinstance(task, str) or not task.strip() or len(task) > 512
            or any(ord(char) < 32 for char in task) or type(limit) is not int or not 1 <= limit <= 32
            or type(detail) is not bool):
        raise ValueError('TOOL_DISCOVERY_INVALID')
    project = PROJECT_ROOT if repo_root is None else Path(repo_root)
    catalog = _tool_catalog(project)
    query = ' '.join(task.casefold().split())
    tokens = set(re.findall(r'[^\W_]+', query))
    recipes = {}
    for identity, pair, aliases, doc in _TOOL_TASK_RECIPES:
        hits = [alias for alias in aliases if alias in query]
        if hits:
            recipes[pair] = {'id': identity, 'matched_aliases': hits, 'documentation_path': doc}
    ranked = []
    for original in catalog['operations']:
        declaration = original.get('tool_definition') or {}
        text = ' '.join((original['adapter'], original['operation'], declaration.get('description', ''))).casefold()
        literal = tokens & set(re.findall(r'[^\W_]+', text))
        recipe = recipes.get((original['adapter'], original['operation']))
        score = len(literal) + (100 if recipe else 0)
        if not score:
            continue
        row = {'adapter': original['adapter'], 'operation': original['operation'],
               'reference': copy.deepcopy(original['reference']), 'effect': original['effect'],
               'read_variant': copy.deepcopy(original['read_variant']),
               'recipe': copy.deepcopy(recipe), 'match': {'literal_tokens': sorted(literal), 'score': score},
               'platform': {'status': 'NOT_RUNTIME_VERIFIED', 'application_hosts': ['Windows', 'Linux'],
                            'adapter_compatibility': 'UNKNOWN'},
               'installation': {'status': 'BUNDLED_SOURCE_PRESENT', 'runtime_ready': 'UNKNOWN'},
               'input': {'status': 'NATIVE_SCHEMA' if declaration.get('inputSchema') else 'NOT_DECLARED',
                         'schema': declaration.get('inputSchema') if detail else None},
               'resources': {'source': copy.deepcopy(original['reference']), 'runtime': 'NOT_OBSERVED'},
               'documentation': {'status': 'NOT_LINKED', 'source': None, 'retrieved_at': None,
                                 'library_version': {'declared': None, 'loaded': 'UNKNOWN'}},
               'verified_function': {'status': 'SOURCE_DECLARATION_ONLY', 'runtime': 'NOT_VERIFIED'},
               'runnable_example': {'status':'MISSING_RUNNABLE_EXAMPLE','kind':None,'entrypoint':None,
                                    'native_integration':'NOT_VERIFIED'},
               'details': {'adapter': original['adapter'], 'operation': original['operation']},
               'action_authority': 'NONE', 'execution': 'NOT_AVAILABLE'}
        if detail:
            row['tool_definition'] = copy.deepcopy(declaration)
        version = original.get('implementation_version')
        if version:
            row['documentation']['library_version'].update(declared=version['version'],
                library=version['name'], source=copy.deepcopy(version['reference']), provenance='SOURCE_DECLARED')
        if (row['adapter'],row['operation'])==('flow','jobs'):
            row['runnable_example'].update(status='FIXED_EXAMPLE_AVAILABLE',kind='JOB_REVIEW',
                entrypoint='python -m backend.tool_recipe catalog-evaluate <task> --input <explicit local job table> or --run <exact existing run>',
                modes=['EXPLICIT_TABLE_FILTER_ONLY','EXISTING_NATIVE_FLOW_OBSERVATION'])
        elif (row['adapter'],row['operation'])==('blender','export_glb'):
            row['runnable_example'].update(status='FIXED_NEGATIVE_EXAMPLE_AVAILABLE',kind='NATIVE_READ_ONLY_REFUSAL',
                entrypoint='python -m backend.tool_recipe catalog-evaluate <task>',
                native_integration='READ_ONLY_ERROR_PATH_ONLY_NOT_EXPORT')
        ranked.append(row)
    ranked.sort(key=lambda row: (-row['match']['score'], row['adapter'], row['operation']))
    # Documentation is part of the detail snapshot, including its exact source
    # revision. A later page may not silently cite changed recipe instructions.
    if detail:
        reader = _PackageReader(project)
        documents = {}
        for row in ranked:
            relative = (row.get('recipe') or {}).get('documentation_path')
            if not relative:
                continue
            if relative not in documents:
                try:
                    excerpt, reference = reader.read(relative)
                    documents[relative] = {'status': 'LOCAL_EXCERPT', 'source': reference, 'excerpt': excerpt[:1600]}
                except (ValueError, OSError, UnicodeError):
                    documents[relative] = {'status': 'REFERENCED_DOCUMENT_UNAVAILABLE'}
            row['documentation'].update(copy.deepcopy(documents[relative]))
    # Revision excludes observation timestamps but includes the exact current
    # source identities and query: a cursor cannot silently follow new code.
    revision = hashlib.sha256(_tool_json({'query': query, 'rows': ranked, 'detail': detail})).hexdigest()
    offset = _tool_offset(cursor, revision, len(ranked))
    selected = ranked[offset:offset + limit]
    observed = datetime.now(timezone.utc).isoformat()
    if detail:
        for row in selected:
            if row['documentation']['status'] == 'LOCAL_EXCERPT':
                row['documentation']['retrieved_at'] = observed
    end = offset + len(selected)
    return {'schema': 'gg.workbench.tool-discovery.v1', 'query': task, 'rows': selected,
            'total_matches': len(ranked), 'next_cursor': _tool_cursor(revision, end) if end < len(ranked) else None,
            'revision': revision, 'coverage': 'PARTIAL_DECLARED_RECIPES_AND_LITERAL_MATCHES',
            'catalog_status': catalog['status'], 'read_calls': 1,
            'catalog_operations': len(catalog['operations']), 'catalog_json_bytes': len(_tool_json(catalog)),
            'action_authority': 'NONE', 'execution': 'NOT_AVAILABLE', 'observed_at': observed}


def tool_result_page(adapter, operation, native_result, *, cursor=None, limit=4096, expected_revision=None, repo_root=None):
    """Reopen the same caller-owned public JSON, with lossless UTF-8 byte pages.

    No storage is created: the CLI reads the explicitly selected result file
    again; callers retain the original value and exact revision themselves.
    """
    import base64
    import hashlib
    if type(limit) is not int or not 256 <= limit <= 32768:
        raise ValueError('TOOL_RESULT_PAGE_LIMIT')
    view = tool_result_view(adapter, operation, native_result, repo_root=repo_root)
    raw = _tool_json(view['native_result'])
    revision = hashlib.sha256(raw).hexdigest()
    if expected_revision is not None and expected_revision != revision:
        raise ValueError('TOOL_RESULT_CHANGED')
    offset = _tool_offset(cursor, revision, len(raw))
    page = raw[offset:offset + limit]
    native = view['native_result']
    status = {}
    for key in ('status', 'state', 'ok', 'isError', 'error', 'reason', 'resultType'):
        if isinstance(native, dict) and key in native:
            value = native[key]
            value_bytes = _tool_json(value)
            status[key] = (copy.deepcopy(value) if len(value_bytes) <= 1024 else
                           {'reopen_field': key, 'bytes': len(value_bytes), 'sha256': hashlib.sha256(value_bytes).hexdigest()})
    end = offset + len(page)
    return {'schema': 'gg.workbench.tool-result-page.v1', 'adapter': adapter, 'operation': operation,
            'revision': revision, 'total_bytes': len(raw), 'offset': offset, 'page_bytes': len(page),
            'encoding': 'base64-of-canonical-utf8-json', 'content': base64.b64encode(page).decode('ascii'),
            'next_cursor': _tool_cursor(revision, end) if end < len(raw) else None,
            'native_status': status, 'command_reference': view['command_reference'],
            'operation_binding': view['operation_binding'], 'permission': view['permission'],
            'action_authority': 'NONE', 'executed': False}


class McpToolCatalogCache:
    """Finite in-memory consumer; only explicit transport callbacks perform IO.

    The owned Blender CLI supplies its existing read-only stdio server. Other
    callbacks are a protocol seam, not a declaration of external integrations.
    """
    def __init__(self, request, *, clock=None, max_pages=32, max_tools=4096,
                 poll_notifications=None, subscribe_tools=None):
        import time
        if (not callable(request) or type(max_pages) is not int or not 1 <= max_pages <= 128
                or type(max_tools) is not int or not 1 <= max_tools <= 4096
                or (poll_notifications is not None and not callable(poll_notifications))
                or (subscribe_tools is not None and not callable(subscribe_tools))):
            raise ValueError('TOOL_CATALOG_BUDGET_INVALID')
        self.request = request
        self.clock = clock or time.monotonic
        self.max_pages, self.max_tools = max_pages, max_tools
        self._entry = None
        self._generation = 0
        self.list_changed = False
        self.poll_notifications = poll_notifications
        self.subscribe_tools = subscribe_tools

    def invalidate(self, notification=None):
        if notification is not None:
            if (not isinstance(notification, dict) or notification.get('jsonrpc') != '2.0'
                    or notification.get('method') != 'notifications/tools/list_changed'
                    or 'id' in notification or not self.list_changed):
                return False
        self._entry = None
        self._generation += 1
        return True

    def read(self, identity, *, _restarted=False):
        import hashlib
        if not isinstance(identity, str) or not identity or len(identity) > 256:
            raise ValueError('TOOL_CATALOG_IDENTITY_INVALID')
        if self.poll_notifications is not None:
            try:
                self.poll_notifications()
            except BaseException:
                self.invalidate()
                raise
        now = self.clock()
        old = self._entry
        if (old is not None and old['identity'] == identity and old['transport'] is self.request
                and now < old['expires']):
            return {**copy.deepcopy(old['result']), 'cache': 'HIT', 'transport_calls': 0}
        # A failed refresh never falls back to expired metadata.
        self._entry = None
        generation = self._generation
        discovery = self.request('server/discover', {})
        versions = discovery.get('supportedVersions') if isinstance(discovery, dict) else None
        if (not isinstance(discovery, dict) or discovery.get('resultType') != 'complete'
                or not isinstance(versions, list) or not 1 <= len(versions) <= 16
                or any(not isinstance(version, str) or len(version) > 32 for version in versions)
                or '2026-07-28' not in versions
                or not isinstance(discovery.get('capabilities'), dict)
                or not isinstance(discovery['capabilities'].get('tools'), dict)
                or type(discovery['capabilities']['tools'].get('listChanged', False)) is not bool):
            raise ValueError('TOOL_CATALOG_DISCOVERY_INVALID')
        self.list_changed = discovery['capabilities']['tools'].get('listChanged', False)
        subscription = None
        subscription_calls = 0
        if self.list_changed and self.subscribe_tools is not None:
            acknowledgment = self.subscribe_tools()
            if (not isinstance(acknowledgment, dict) or set(acknowledgment) != {'accepted','transport_calls'}
                    or type(acknowledgment['accepted']) is not bool
                    or type(acknowledgment['transport_calls']) is not int
                    or acknowledgment['transport_calls'] not in (0,1)):
                raise ValueError('TOOL_CATALOG_SUBSCRIPTION_INVALID')
            subscription = acknowledgment['accepted']
            subscription_calls = acknowledgment['transport_calls']
        metadata = discovery.get('_meta')
        server = metadata.get('io.modelcontextprotocol/serverInfo') if isinstance(metadata, dict) else None
        if (not isinstance(server, dict) or not isinstance(server.get('name'), str) or not server['name']
                or not isinstance(server.get('version'), str) or not server['version']
                or len(_tool_json(server)) > 4096):
            raise ValueError('TOOL_CATALOG_SERVER_INFO_INVALID')
        tools, cursors, seen_names = [], set(), set()
        cursor = None
        ttl, scope, expires = None, 'public', None
        for page_number in range(self.max_pages):
            page_started = self.clock()
            try:
                page = self.request('tools/list', {} if cursor is None else {'cursor': cursor})
            except ValueError as error:
                if cursor is None or str(error) != 'TOOL_CATALOG_CURSOR_STALE' or _restarted:
                    raise
                self.invalidate()
                result = self.read(identity, _restarted=True)
                result['transport_calls'] += page_number + 2 + subscription_calls
                result['cursor_restarts'] = 1
                return result
            if self._generation != generation:
                raise ValueError('TOOL_CATALOG_CHANGED_DURING_READ')
            if (not isinstance(page, dict) or page.get('resultType') != 'complete' or not isinstance(page.get('tools'), list)
                    or type(page.get('ttlMs', 0)) is not int
                    or page.get('cacheScope', 'private') not in ('public', 'private')):
                raise ValueError('TOOL_CATALOG_PAGE_INVALID')
            # Each page owns a TTL measured from its own request start. A
            # missing/negative hint is safely uncacheable, never immortal.
            page_ttl = min(3600000, max(0, page.get('ttlMs', 0)))
            ttl = page_ttl if ttl is None else min(ttl, page_ttl)
            page_expires = page_started + page_ttl / 1000
            expires = page_expires if expires is None else min(expires, page_expires)
            if page.get('cacheScope', 'private') == 'private':
                scope = 'private'
            for row in page['tools']:
                if (not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name']
                        or row['name'] in seen_names or not isinstance(row.get('inputSchema'), dict)):
                    raise ValueError('TOOL_CATALOG_TOOL_INVALID')
                if len(_tool_json(row)) > 65536:
                    raise ValueError('TOOL_CATALOG_TOOL_LIMIT')
                seen_names.add(row['name'])
                tools.append(copy.deepcopy(row))
                if len(tools) > self.max_tools:
                    raise ValueError('TOOL_CATALOG_TOOL_LIMIT')
            if len(_tool_json(tools)) > _TOOL_RESULT_BYTES:
                raise ValueError('TOOL_CATALOG_BYTE_LIMIT')
            if page.get('nextCursor') is None:
                result = {'schema': 'gg.workbench.mcp-catalog.v1', 'tools': tools,
                    'revision': hashlib.sha256(_tool_json(tools)).hexdigest(),
                    'pages': page_number + 1, 'ttlMs': ttl, 'cacheScope': scope,
                    'cache': 'MISS', 'transport_calls': page_number + 2 + subscription_calls, 'listChanged': self.list_changed,
                    'server_info': copy.deepcopy(server),
                    'notification_transport': ('ACKNOWLEDGED_STDIO_SUBSCRIPTION' if subscription is True else
                        'SUBSCRIPTION_FILTER_NOT_ACCEPTED' if subscription is False else 'NO_LIVE_SUBSCRIPTION'),
                    'message_transport': 'BOUND_PASSIVE_STDIO' if self.poll_notifications else 'CALLBACK_ONLY',
                    'action_authority': 'NONE', 'execution': 'NOT_AVAILABLE'}
                self._entry = {'identity': identity, 'transport': self.request,
                               'expires': expires, 'result': copy.deepcopy(result)}
                return result
            cursor = page['nextCursor']
            if not isinstance(cursor, str) or len(cursor) > 4096 or cursor in cursors or not page['tools']:
                raise ValueError('TOOL_CATALOG_CURSOR_INVALID')
            # Empty opaque cursor is valid for a consumer, never treated as EOF.
            cursors.add(cursor)
        raise ValueError('TOOL_CATALOG_PAGE_LIMIT')


__all__ = [
    "package_catalog",
    "package_reference",
    "package_baselines",
    "package_baseline_snapshot",
    "package_baseline_compare",
    "tool_adapter_catalog",
    "tool_command_reference",
    "tool_result_view",
    "BUILTIN_EXTENSIONS",
    "REGISTRY_PATH",
    "SCHEMA",
    "copy_theme",
    "default_state",
    "copy_profile",
    "extension_id_for_host_kind",
    "is_enabled",
    "load_state",
    "normalize_state",
    "profile_key",
    "reset_profile",
    "reset_state",
    "rows",
    "save_state",
    "set_enabled",
]
