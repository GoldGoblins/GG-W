from __future__ import annotations

from backend.application_paths import STATE_ROOT, PROJECT_ROOT
from backend.platform_files import atomic_replace, is_link, secure_open, NOFOLLOW, CLOEXEC, NONBLOCK, sync_directory

import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from backend.grok_worker_contract import ENGINE_TARGETS, normalize_engine_target

STATE = Path(str(STATE_ROOT))
SETTINGS_PATH = STATE / "settings-v1.json"
SCHEMA = "gg.ai-desktop.settings.v1"
_COLOR = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
PALETTE_ROLE_KEYS = ('accent','info','positive','warning','negative','blue','cyan','purple','orange','pink')
_PALETTE_DATA = json.loads((PROJECT_ROOT/'config/gg-palette.json').read_text(encoding='utf-8'))
_ROLE_SWATCHES = frozenset(_PALETTE_DATA['colors'] + _PALETTE_DATA.get('legacy_colors', []))

DEFAULTS = {
    "schema": SCHEMA,
    "engineTarget": "GROK_TUI",
    "reducedMotion": False,
    "chatWidthRatio": 0.31,
    "telemetryWidth": 168,
    "utilityHeight": 112,
    "accentColor": "#87afd7",
    "paletteRoles": {},
    "frameBorder": "#6a6a6a",
    "frameRadius": 4,
    "showOpenTabInInput": False,
    "showInnerEditorChrome": True,
    "showProductSourceTabs": False,
    "showDemoFixtures": False,
    "desktopShell": False,
    # VS Code-style multi-root metadata.  These paths are presentation/context
    # state only; registering a folder never grants execution or write access.
    "workspaceFolders": [],
    "workspaceTrusted": True,
    "dataVaultFolders": [],
    "backgroundImage": "",
}

_ROOT_KEYS = {
    "engineTarget": "engineTarget",
    "reducedMotion": "reducedMotion",
    "chatWidthRatio": "alphaChatWidthRatio",
    "telemetryWidth": "alphaTelemetryWidth",
    "utilityHeight": "alphaUtilityHeight",
    "accentColor": "cyan",
    "paletteRoles": "paletteRoles",
    "frameBorder": "frameBorder",
    "frameRadius": "frameRadius",
    "showOpenTabInInput": "showOpenTabInInput",
    "showInnerEditorChrome": "showInnerEditorChrome",
    "showProductSourceTabs": "showProductSourceTabs",
    "showDemoFixtures": "alphaShowDemoFixtures",
    "desktopShell": "desktopShell",
    "workspaceFolders": "workspaceFolders",
    "workspaceTrusted": "workspaceTrusted",
    "dataVaultFolders": "dataVaultFolders",
    "backgroundImage": "backgroundImage",
}


def background_image_source(raw: object) -> str:
    """Only a user-selected local raster path; never resolve a remote URL."""
    if not isinstance(raw, str) or len(raw) > 4096 or any(ord(c) < 32 for c in raw):
        return ""
    value = raw.strip()
    if not value:
        return ""
    if value.lower().startswith('file:'):
        try:
            parsed = urlsplit(value)
            if parsed.scheme != 'file' or parsed.netloc or parsed.query or parsed.fragment:
                return ""
            value = url2pathname(parsed.path)
        except ValueError:
            return ""
    if value.startswith(('\\\\', '//')) or any(ord(c) < 32 for c in value):
        return ""
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}:
        return ""
    # Keep a missing file selected so its ordinary image error remains visible.
    # No network fetch, image decode or large file read occurs during settings IO.
    return path.as_uri()


def _color(raw: object, fallback: str) -> str:
    text = str(raw or "").strip()
    if text.startswith("#") and len(text) == 9 and text[1:3].lower() == "ff":
        text = "#" + text[3:]
    if not _COLOR.match(text):
        return fallback
    if len(text) == 9:
        text = "#" + text[3:]
    return text.lower()


def normalize_settings(raw: object) -> dict[str, object]:
    data = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    # A textual "false" must not enable reduced motion through bool coercion.
    motion = data.get("reducedMotion", DEFAULTS["reducedMotion"])
    out["reducedMotion"] = motion if type(motion) is bool else DEFAULTS["reducedMotion"]
    try:
        out["engineTarget"] = normalize_engine_target(
            data.get("engineTarget", DEFAULTS["engineTarget"])
        )
    except Exception:
        out["engineTarget"] = DEFAULTS["engineTarget"]
    if out["engineTarget"] not in ENGINE_TARGETS:
        out["engineTarget"] = DEFAULTS["engineTarget"]
    try:
        ratio = float(data.get("chatWidthRatio", DEFAULTS["chatWidthRatio"]))
    except (TypeError, ValueError):
        ratio = DEFAULTS["chatWidthRatio"]
    out["chatWidthRatio"] = min(0.5, max(0.18, ratio))
    try:
        tele = int(data.get("telemetryWidth", DEFAULTS["telemetryWidth"]))
    except (TypeError, ValueError):
        tele = DEFAULTS["telemetryWidth"]
    out["telemetryWidth"] = min(280, max(120, tele))
    try:
        util = int(data.get("utilityHeight", DEFAULTS["utilityHeight"]))
    except (TypeError, ValueError):
        util = DEFAULTS["utilityHeight"]
    out["utilityHeight"] = min(220, max(64, util))
    try:
        radius = int(data.get("frameRadius", DEFAULTS["frameRadius"]))
    except (TypeError, ValueError):
        radius = DEFAULTS["frameRadius"]
    out["frameRadius"] = min(8, max(0, radius))
    out["accentColor"] = _color(data.get("accentColor"), str(DEFAULTS["accentColor"]))
    roles = data.get('paletteRoles')
    out['paletteRoles'] = {key: roles[key].lower() for key in PALETTE_ROLE_KEYS
        if isinstance(roles,dict) and isinstance(roles.get(key),str) and roles[key].lower() in _ROLE_SWATCHES}
    out["frameBorder"] = _color(data.get("frameBorder"), str(DEFAULTS["frameBorder"]))
    out['backgroundImage'] = background_image_source(data.get('backgroundImage'))
    for key in (
        "showOpenTabInInput",
        "showInnerEditorChrome",
        "showProductSourceTabs",
        "showDemoFixtures",
        "desktopShell",
    ):
        value = data.get(key, DEFAULTS[key])
        out[key] = bool(value)
    folders = data.get("workspaceFolders", DEFAULTS["workspaceFolders"])
    clean_folders: list[str] = []
    if isinstance(folders, (list, tuple)):
        for folder in folders[:8]:
            value = str(folder or "").strip()
            if not value.startswith("/") or len(value) > 256:
                continue
            if value != "/":
                value = value.rstrip("/")
            if value and value not in clean_folders:
                clean_folders.append(value)
    out["workspaceFolders"] = clean_folders
    vault_folders = data.get("dataVaultFolders")
    if isinstance(vault_folders, list):
        out["dataVaultFolders"] = list(dict.fromkeys(
            folder for folder in vault_folders
            if isinstance(folder, str) and 0 < len(folder) <= 1024 and "\0" not in folder
            and Path(folder).is_absolute() and not folder.startswith(('\\\\', '//'))
        ))
    trusted = data.get("workspaceTrusted", DEFAULTS["workspaceTrusted"])
    out["workspaceTrusted"] = bool(trusted)
    out["schema"] = SCHEMA
    return out


def load_settings(path: Path | None = None) -> dict[str, object]:
    return load_settings_report(path)[0]


def save_settings(
    payload: object,
    path: Path | None = None,
) -> str:
    target = path or SETTINGS_PATH
    data = normalize_settings(payload)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    blob = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if is_link(target):
        raise OSError("SETTINGS_PATH_NOT_REGULAR")
    temporary = target.with_name("." + target.name + "." + secrets.token_hex(8) + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW | CLOEXEC
    fd = secure_open(temporary, flags, 0o600)
    try:
        try:
            remaining = memoryview(blob)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("SETTINGS_WRITE_INCOMPLETE")
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        if is_link(target):
            raise OSError("SETTINGS_PATH_NOT_REGULAR")
        atomic_replace(temporary, target)
        sync_directory(target.parent)
    finally:
        temporary.unlink(missing_ok=True)
    return str(target)


def load_settings_report(path: Path | None = None) -> tuple[dict[str, object], dict]:
    """Load the existing settings document with value-free provenance."""
    target = path or SETTINGS_PATH
    raw: object = {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        source = "SAVED" if isinstance(raw, dict) else "DEFAULT_INVALID"
    except FileNotFoundError:
        source = "DEFAULT_MISSING"
    except (json.JSONDecodeError, UnicodeError):
        source = "DEFAULT_INVALID"
    except OSError:
        source = "DEFAULT_UNREADABLE"
    data = normalize_settings(raw)
    incoming = raw if isinstance(raw, dict) else {}
    fields = {key: ("DEFAULT" if key not in incoming else
                   "SAVED" if _same_document_value(incoming[key], data[key]) else "NORMALIZED")
              for key in _ROOT_KEYS}
    return data, {"source": source, "fields": fields}


def _variant(value: object) -> object:
    converter = getattr(value, "toVariant", None)
    return converter() if callable(converter) else value


def _same_document_value(actual: object, expected: object) -> bool:
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, dict):
        return (actual.keys() == expected.keys()
                and all(_same_document_value(actual[key], expected[key]) for key in actual))
    if isinstance(actual, (list, tuple)):
        return len(actual) == len(expected) and all(_same_document_value(a, b) for a, b in zip(actual, expected))
    return actual == expected


def _read_property(root: object, prop: str) -> object:
    getter = getattr(root, "property", None)
    if not callable(getter):
        raise ValueError("READ_UNAVAILABLE")
    return _variant(getter(prop))


def _profile_owned_fields(root: object) -> set[str]:
    # Ownership follows the actual applied theme tokens, even if values happen
    # to equal the desktop document. Do not infer provenance from inequality.
    try:
        if not _read_property(root, "visualStateReady"):
            return set()
        data = _read_property(root, "visualLayoutData")
        theme_id = _read_property(root, "visualThemeId")
        tokens = data.get("themes", {}).get(theme_id, {}).get("tokens", {})
        return {key for key, token in (("accentColor", "accent"),
                                       ("frameBorder", "frameBorder"),
                                       ("frameRadius", "frameRadius"))
                if token in tokens and (token == "frameRadius" or tokens[token])
                and _same_setting(key, _read_property(root, _ROOT_KEYS[key]),
                                  normalize_settings({key: tokens[token]})[key])}
    except Exception:
        return set()


def _same_setting(key: str, actual: object, expected: object) -> bool:
    if key in ("accentColor", "frameBorder"):
        from PySide6.QtGui import QColor
        if isinstance(actual, QColor):
            actual = actual.name()
        return isinstance(actual, str) and _color(actual, "") == expected
    if key in ("chatWidthRatio", "telemetryWidth", "utilityHeight", "frameRadius"):
        import math
        return (isinstance(actual, (int, float)) and not isinstance(actual, bool)
                and math.isfinite(actual) and abs(actual - expected) < 0.00000001)
    return actual == expected and (not isinstance(expected, bool) or type(actual) is bool)


def settings_receipt(root: object, data: dict, provenance: dict, *, operation="LOAD",
                     persistence="NOT_ATTEMPTED", errors: dict | None = None,
                     code="") -> dict:
    """Factual property readback, not a claim that an engine/provider works."""
    owned = _profile_owned_fields(root)
    rows = []
    for key, prop in _ROOT_KEYS.items():
        state = "MATCH"
        try:
            matches = _same_setting(key, _read_property(root, prop), data[key])
            if not matches:
                state = "PROFILE_OVERRIDE" if key in owned else "DIFFERENT"
        except Exception:
            state = "READ_FAILED"
        if errors and key in errors:
            state = errors[key]
        rows.append({"key": key, "source": provenance["fields"][key],
                     "owner": "VISUAL_PROFILE" if key in owned else "DESKTOP_SETTINGS",
                     "state": state})
    failed = [row["key"] for row in rows if row["state"] in
              ("SET_FAILED", "READ_FAILED", "DIFFERENT")]
    normalized = [row["key"] for row in rows if row["source"] == "NORMALIZED"]
    if code or persistence == "FAILED":
        label = "SPARFEL" if operation == "SAVE" else "INLÄSNINGSFEL"
    elif failed:
        label = "SPARAT · AVVIKELSE" if persistence == "SAVED" else "INLÄST · AVVIKELSE"
    elif persistence == "SAVED":
        label = "SPARAT · PROFIL" if owned else "SPARAT"
    elif provenance["source"] != "SAVED":
        label = "STANDARD · LOKALT"
    else:
        label = "INLÄST · PROFIL" if owned else "INLÄST"
    descriptions = {"SAVED": "sparad lokal fil", "DEFAULT_MISSING": "standard, fil saknas",
                    "DEFAULT_INVALID": "standard, ogiltig fil", "DEFAULT_UNREADABLE": "standard, läsfel"}
    details = ["Källa: " + descriptions[provenance["source"]] + "."]
    if normalized:
        details.append("Normaliserade: " + ", ".join(normalized) + ".")
    if owned:
        details.append("Profilstyrda: " + ", ".join(sorted(owned)) + ".")
    if failed:
        details.append("Avvikande eller ej verifierade egenskaper: " + ", ".join(failed) + ".")
    else:
        details.append("Lokala egenskaper avlästa.")
    if code:
        details.append("Fel: " + code + ".")
    return {"schema": "gg.desktop-settings.receipt.v1", "operation": operation,
            "source": provenance["source"], "persistence": persistence, "code": code,
            "property_readback": ("PARTIAL" if failed else "PROFILE_OVERRIDE"
                                  if any(row["state"] == "PROFILE_OVERRIDE" for row in rows) else "MATCH"),
            "label": label, "detail": " ".join(details), "fields": rows}


def publish_settings_receipt(root: object, receipt: dict) -> dict:
    setter = getattr(root, "setProperty", None)
    if callable(setter):
        for prop, value in (("desktopSettingsReceiptJson", json.dumps(receipt, ensure_ascii=False)),
                            ("desktopSettingsStatus", receipt["label"]),
                            ("desktopSettingsDetail", receipt["detail"])):
            try:
                setter(prop, value)
            except Exception:
                pass
    return receipt


def refresh_settings_receipt(root: object) -> dict:
    data, provenance = load_settings_report()
    return publish_settings_receipt(root, settings_receipt(root, data, provenance))


def save_settings_with_receipt(root: object, payload: object) -> dict:
    # Keep save_settings' return-path API and atomic publication unchanged.
    # A failed flush/replace never gets a successful-save label. Read the real
    # document again; do not assume an error means the old version survived.
    code = ""
    data = normalize_settings(payload)
    try:
        if not isinstance(payload, dict):
            raise ValueError("INVALID_PAYLOAD")
        save_settings(payload)
    except Exception:
        code = "INVALID_PAYLOAD" if not isinstance(payload, dict) else "SAVE_FAILED"
    stored, provenance = load_settings_report()
    if not code and (provenance["source"] != "SAVED" or stored != data):
        code = "READBACK_FAILED" if provenance["source"] != "SAVED" else "READBACK_DIFFERENT"
    if not code:
        provenance["fields"] = {key: ("DEFAULT" if key not in payload else
                                     "SAVED" if _same_document_value(payload[key], data[key]) else "NORMALIZED")
                                for key in _ROOT_KEYS}
    return publish_settings_receipt(root, settings_receipt(
        root, stored, provenance, operation="SAVE",
        persistence="FAILED" if code else "SAVED", code=code))


def apply_to_root(root: object, settings: dict[str, object] | None = None) -> dict:
    if settings is None:
        data, provenance = load_settings_report()
    else:
        data = normalize_settings(settings)
        incoming = settings if isinstance(settings, dict) else {}
        provenance = {"source": "SAVED", "fields": {
            key: "DEFAULT" if key not in incoming else
                 "SAVED" if _same_document_value(incoming[key], data[key]) else "NORMALIZED"
            for key in _ROOT_KEYS}}
    setter = getattr(root, "setProperty", None)
    errors = {}
    try:
        previous = bool(_read_property(root, "desktopSettingsHydrating"))
    except Exception:
        previous = False
    guard_failed = False
    try:
        try:
            if callable(setter):
                guard_failed = (setter("desktopSettingsHydrating", True) is False
                                and _read_property(root, "desktopSettingsHydrating") is not True)
        except Exception:
            guard_failed = True
        for key, prop in _ROOT_KEYS.items():
            try:
                if guard_failed or not callable(setter) or setter(prop, data[key]) is False:
                    errors[key] = "SET_FAILED"
            except Exception:
                errors[key] = "SET_FAILED"
    finally:
        try:
            if (callable(setter) and setter("desktopSettingsHydrating", previous) is False
                    and _read_property(root, "desktopSettingsHydrating") is not previous):
                guard_failed = True
        except Exception:
            guard_failed = True
    return settings_receipt(root, data, provenance, errors=errors,
                            code="HYDRATION_GUARD_FAILED" if guard_failed else "")


def hydrate_to_root(root: object, connect_host, defer) -> None:
    """Guard host attachment, all settings, and the final deferred visual layer."""
    receipt = None
    scheduled = False
    try:
        if root.setProperty("desktopSettingsHydrating", True) is False:
            raise ValueError("HYDRATION_GUARD_FAILED")
        connect_host()
        receipt = apply_to_root(root)
        def finish():
            nonlocal receipt
            try:
                visual_loader = getattr(root, "loadVisualLayoutState", None)
                if callable(visual_loader):
                    visual_loader()
                data, provenance = load_settings_report()
                errors = {row["key"]: row["state"] for row in receipt["fields"]
                          if row["state"] == "SET_FAILED"}
                receipt = settings_receipt(root, data, provenance, errors=errors)
            except Exception:
                data, provenance = load_settings_report()
                receipt = settings_receipt(root, data, provenance, code="APPLY_FAILED")
            finally:
                try:
                    if root.setProperty("desktopSettingsHydrating", False) is False:
                        raise ValueError("HYDRATION_GUARD_FAILED")
                except Exception:
                    data, provenance = load_settings_report()
                    receipt = settings_receipt(root, data, provenance, code="HYDRATION_GUARD_FAILED")
                if receipt is not None:
                    publish_settings_receipt(root, receipt)
        defer(finish)
        scheduled = True
    except Exception:
        data, provenance = load_settings_report()
        publish_settings_receipt(root, settings_receipt(root, data, provenance, code="APPLY_FAILED"))
    finally:
        if not scheduled:
            try:
                root.setProperty("desktopSettingsHydrating", False)
            except Exception:
                pass
