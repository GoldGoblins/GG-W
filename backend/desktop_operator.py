from __future__ import annotations

from backend.application_paths import STATE_ROOT
from backend.platform_files import secure_open, NOFOLLOW, CLOEXEC, NONBLOCK, sync_directory

import argparse
import hashlib
import json
import os
import sys
import time
import uuid
import unicodedata
from pathlib import Path
from typing import Any

from backend import task_scoped_action_grant


SCHEMA_COMMAND = "gg.desktop-operator-command.v1"
SCHEMA_WINDOW_COMMAND = "gg.desktop-operator-command.v2"
SCHEMA_DIALOG_NAVIGATION_COMMAND = "gg.desktop-operator-command.v3"
SCHEMA_MATERIAL_NAVIGATION_COMMAND = "gg.desktop-operator-command.v4"
MATERIAL_SELECTION_KEYS = frozenset({"Ctrl+ArrowUp", "Ctrl+ArrowDown", "Ctrl+Home", "Ctrl+End"})
MATERIAL_PICKER_TITLE = "Välj kunskapsmaterial eller föremålsbilder"
DIALOG_NAVIGATION_KEYS = frozenset({"Ctrl+L", "Ctrl+A"}) | MATERIAL_SELECTION_KEYS
SCHEMA_RESULT = "gg.desktop-operator-result.v1"
GENERAL_ACTION_AUTHORITY = "NONE"
ROOT = Path(str(STATE_ROOT / 'desktop-operator'))
COMMAND_NAME = "command.json"
ACTIVE_NAME = "command.active.json"
RESULT_NAME = "result.json"
VIEW_NAME = "view.png"

ACTIONS = ("MOVE", "CLICK", "HOVER", "TYPE", "KEY", "SNAPSHOT", "FIND", "REQUEST_TESTNET_APPROVAL")
GREEN_ACTIONS = frozenset({"MOVE", "HOVER", "SNAPSHOT", "FIND", "REQUEST_TESTNET_APPROVAL"})
YELLOW_ACTIONS = frozenset({"CLICK", "TYPE", "KEY"})
KEYS = frozenset(
    {
        "Enter",
        "Tab",
        "Escape",
        "Space",
        "Backspace",
        "Delete",
        "Home",
        "End",
        "ArrowUp",
        "ArrowDown",
        "ArrowLeft",
        "ArrowRight",
        "Ctrl+V",
        "Shift+Insert",
    }
)
BUTTONS = frozenset({"left", "middle", "right"})


class DesktopOperatorError(ValueError):
    pass


class DesktopOperatorInterrupted(KeyboardInterrupt):
    """Stop the calling operation; this is not a recoverable row failure."""
    def __init__(self, command_id):
        super().__init__("CLI_WAIT_INTERRUPTED")
        self.receipt = {"schema": "gg.desktop-client-wait.v1",
            "status": "INTERRUPTED", "reason_code": "CLI_WAIT_INTERRUPTED",
            "command_id": command_id, "completion_uncertain": True,
            "additional_cancel_requested": False, "automatic_replay": False,
            "action_authority": "NONE"}


def _validate_task_scoped_authorization(
    value: Any,
) -> dict[str, Any] | None:
    if value is None:
        return None
    try:
        return task_scoped_action_grant.validate_authorization(value)
    except task_scoped_action_grant.TaskScopedActionGrantError as exc:
        raise DesktopOperatorError(
            "TASK_SCOPED_AUTHORIZATION_INVALID:" + str(exc)
        ) from exc


def _authority_fields(command: dict[str, Any]) -> dict[str, Any]:
    authorization = _validate_task_scoped_authorization(
        command.get("task_scoped_authorization")
    )
    if authorization is None:
        return {
            "action_authority": "NONE",
            "general_action_authority": GENERAL_ACTION_AUTHORITY,
            "scope_authority": "NONE",
            "task_scoped_authorization": None,
        }
    return {
        "action_authority": authorization["action_authority"],
        "general_action_authority": authorization[
            "general_action_authority"
        ],
        "scope_authority": authorization["scope_authority"],
        "task_scoped_authorization": authorization,
    }


def ensure_root() -> Path:
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    return ROOT


def _canonical(value: Any) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _write_exclusive(path: Path, data: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise DesktopOperatorError("FILE_EXISTS:" + path.name)
    pending = path.with_name("." + path.name + "." + uuid.uuid4().hex + ".tmp")
    fd = secure_open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            if os.name == "nt":
                os.rename(pending, path)  # Windows rename refuses an existing destination.
            else:
                os.link(pending, path, follow_symlinks=False)  # Atomic no-clobber publication.
        except FileExistsError:
            raise DesktopOperatorError("FILE_EXISTS:" + path.name) from None
    finally:
        pending.unlink(missing_ok=True)
    sync_directory(path.parent)


def risk_class_for(action: str) -> str:
    if action in GREEN_ACTIONS:
        return "GREEN"
    return "YELLOW"


def validate_command(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DesktopOperatorError("COMMAND_NOT_OBJECT")
    if value.get("schema") not in {SCHEMA_COMMAND, SCHEMA_WINDOW_COMMAND, SCHEMA_DIALOG_NAVIGATION_COMMAND, SCHEMA_MATERIAL_NAVIGATION_COMMAND}:
        raise DesktopOperatorError("COMMAND_SCHEMA_INVALID")
    action = str(value.get("action") or "")
    if action not in ACTIONS:
        raise DesktopOperatorError("ACTION_INVALID")
    command_id = str(value.get("command_id") or "")
    if not command_id.startswith("deskop-"):
        raise DesktopOperatorError("COMMAND_ID_INVALID")
    name = str(value.get("name") or "")
    text = value.get("text")
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise DesktopOperatorError("TEXT_INVALID")
    window_title = value.get("window_title", "")
    if (not isinstance(window_title, str) or len(window_title) > 255
            or any(unicodedata.category(ch) in {"Cc", "Cf"} for ch in window_title)):
        raise DesktopOperatorError("WINDOW_TITLE_INVALID")
    if (value["schema"] in {SCHEMA_WINDOW_COMMAND, SCHEMA_DIALOG_NAVIGATION_COMMAND, SCHEMA_MATERIAL_NAVIGATION_COMMAND}) != bool(window_title):
        raise DesktopOperatorError("WINDOW_SELECTOR_SCHEMA_REQUIRED")
    if window_title and action == "REQUEST_TESTNET_APPROVAL":
        raise DesktopOperatorError("WINDOW_SELECTOR_ACTION_INVALID")
    visual = bool(value.get("visual", False))
    if len(text) > 4000:
        raise DesktopOperatorError("TEXT_TOO_LONG")
    if len(name) > 120:
        raise DesktopOperatorError("NAME_TOO_LONG")
    try:
        coord_x = int(value.get("x") or 0)
        coord_y = int(value.get("y") or 0)
    except (TypeError, ValueError) as exc:
        raise DesktopOperatorError("COORD_INVALID") from exc
    button = str(value.get("button") or "left")
    if button not in BUTTONS:
        raise DesktopOperatorError("BUTTON_INVALID")
    if (
        action in {"CLICK", "HOVER", "MOVE"}
        and not name
        and not text
        and coord_x == 0
        and coord_y == 0
    ):
        raise DesktopOperatorError("TARGET_REQUIRED")
    if action == "TYPE" and not text:
        raise DesktopOperatorError("TEXT_REQUIRED")
    dialog_navigation = action == "KEY" and text in DIALOG_NAVIGATION_KEYS
    material_navigation = action == "KEY" and text in MATERIAL_SELECTION_KEYS
    if value["schema"] == SCHEMA_MATERIAL_NAVIGATION_COMMAND:
        if not material_navigation or window_title != MATERIAL_PICKER_TITLE:
            raise DesktopOperatorError("MATERIAL_NAVIGATION_COMMAND_INVALID")
    elif value["schema"] == SCHEMA_DIALOG_NAVIGATION_COMMAND:
        if not dialog_navigation or material_navigation or not window_title:
            raise DesktopOperatorError("DIALOG_NAVIGATION_COMMAND_INVALID")
    elif dialog_navigation:
        raise DesktopOperatorError("DIALOG_NAVIGATION_SCHEMA_REQUIRED")
    if action == "KEY" and text not in KEYS and not dialog_navigation:
        raise DesktopOperatorError("KEY_INVALID")
    if action == "FIND" and not name and not text:
        raise DesktopOperatorError("FIND_REQUIRED")
    authorization = _validate_task_scoped_authorization(
        value.get("task_scoped_authorization")
    )
    plan_path = str(value.get('plan_path') or '')
    if action == 'REQUEST_TESTNET_APPROVAL':
        # A proposal is data only. It cannot carry, create or replay approval.
        if (not plan_path or len(plan_path) > 4096 or '\x00' in plan_path
                or not Path(plan_path).is_absolute() or '..' in Path(plan_path).parts
                or name or text or authorization is not None or visual or coord_x or coord_y):
            raise DesktopOperatorError('TESTNET_PROPOSAL_INVALID')
    elif plan_path:
        raise DesktopOperatorError('TESTNET_PROPOSAL_ACTION_REQUIRED')
    authority = (
        _authority_fields({"task_scoped_authorization": authorization})
        if authorization is not None
        else _authority_fields({})
    )
    return {
        "schema": value["schema"],
        "command_id": command_id,
        "action": action,
        "name": name,
        "text": text,
        "x": coord_x,
        "y": coord_y,
        "button": button,
        "risk_class": risk_class_for(action),
        **authority,
        "visible_cursor": True,
        "visual": visual,
        **({"window_title": window_title} if window_title else {}),
        **({'plan_path': plan_path} if plan_path else {}),
    }


def make_command(
    action: str,
    *,
    name: str = "",
    text: str = "",
    x: int = 0,
    y: int = 0,
    button: str = "left",
    visual: bool = False,
    plan_path: str = "",
    window_title: str = "",
    task_scoped_authorization: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if task_scoped_authorization is None and action != 'REQUEST_TESTNET_APPROVAL':
        task_scoped_authorization = (
            task_scoped_action_grant.runtime_authorize_effect(
                "desktop." + str(action or "").strip().lower()
            )
        )
    return validate_command(
        {
            "schema": (SCHEMA_MATERIAL_NAVIGATION_COMMAND if action == "KEY" and text in MATERIAL_SELECTION_KEYS
                       else SCHEMA_DIALOG_NAVIGATION_COMMAND if action == "KEY" and text in DIALOG_NAVIGATION_KEYS
                       else SCHEMA_WINDOW_COMMAND if window_title else SCHEMA_COMMAND),
            "command_id": "deskop-" + uuid.uuid4().hex[:24],
            "action": action,
            "name": name,
            "text": text,
            "x": x,
            "y": y,
            "button": button,
            "visual": visual,
            "plan_path": plan_path,
            "window_title": window_title,
            "task_scoped_authorization": task_scoped_authorization,
        }
    )


def _command_fingerprint(command: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(validate_command(command))).hexdigest()


def _result_fingerprint_matches(result: dict[str, Any], command: dict[str, Any]) -> bool:
    # Old receipts have no full-command identity. Keep their UUID compatibility;
    # a present new identity must match, even if the command ID was reused.
    if "command_fingerprint" not in result:
        return True
    value = result["command_fingerprint"]
    return (isinstance(value, str) and len(value) == 64
            and value == _command_fingerprint(command))



def permission_facts(result: Any) -> dict[str, str]:
    """Historical native guard facts, never current execution authority."""
    unknown = {"restriction": "UNKNOWN", "effect_class": "UNKNOWN",
               "decision": "UNKNOWN", "task_authorization": "UNKNOWN",
               "action_authority": "NONE"}
    if not isinstance(result, dict) or result.get("schema") != SCHEMA_RESULT:
        return unknown
    value = result.get("permission")
    effects = {"FIND": {"OBSERVATION"}, "SNAPSHOT": {"OBSERVATION", "RUNTIME_CAPTURE"},
               "MOVE": {"POINTER_EFFECT"}, "HOVER": {"POINTER_EFFECT"},
               "CLICK": {"INPUT_EFFECT"}, "KEY": {"INPUT_EFFECT"}, "TYPE": {"INPUT_EFFECT"},
               "REQUEST_TESTNET_APPROVAL": {"APPROVAL_REQUEST"}}
    if (not isinstance(value, dict) or set(value) != set(unknown)
            or any(not isinstance(item, str) for item in value.values())
            or not isinstance(result.get("action"), str)
            or value.get("restriction") != "HISTORICAL_NOT_REVALIDATED"
            or value.get("action_authority") != "NONE"
            or value.get("effect_class") not in effects.get(result.get("action"), set())
            or value.get("decision") not in {"COMPLETED", "REJECTED_BEFORE_ADMISSION", "REJECTED_AFTER_ADMISSION"}
            or value.get("task_authorization") not in {"NOT_EVALUATED", "VERIFIED_AT_ADMISSION"}
            or (value.get("task_authorization") == "VERIFIED_AT_ADMISSION"
                and (result.get("action") not in {"CLICK", "TYPE"}
                     or value.get("decision") == "REJECTED_BEFORE_ADMISSION"))
            or result.get("reason_code") == "DESKTOP_COMMAND_INDETERMINATE"
            or ("completion_uncertain" in result and result["completion_uncertain"] is not False)
            or type(result.get("ok")) is not bool
            or (value.get("decision") == "COMPLETED") != result["ok"]):
        return unknown
    return dict(value)


def make_result(
    command: dict[str, Any],
    *,
    ok: bool,
    reason_code: str,
    text: str = "",
    x: int = 0,
    y: int = 0,
    names: list[Any] | None = None,
    image: str = "",
    observation_seq: int = 0,
    stable_frames: int = 0,
    permission: dict[str, str] | None = None,
) -> dict[str, Any]:
    from backend import sensitive_ui_guard
    blocked=command.get('action') in {'SNAPSHOT','FIND'} and sensitive_ui_guard.active()
    if blocked:
        ok=False;reason_code='SENSITIVE_UI_ACTIVE';text='';names=[];image=''
    # Only the producer can supply an image from this command's capture.
    # An existing view.png has no command or freshness binding.
    authority = _authority_fields(command)
    result = {
        "schema": SCHEMA_RESULT,
        "command_id": command.get("command_id"),
        "command_fingerprint": _command_fingerprint(command),
        "ok": bool(ok),
        "reason_code": str(reason_code),
        "risk_class": command.get("risk_class") or "GREEN",
        "action": command.get("action"),
        "name": command.get("name") or "",
        "text": text[:8000],
        "x": int(x),
        "y": int(y),
        "names": list(names or [])[:80],
        "image": image,
        **authority,
        "visible_cursor": True,
        "observation_seq": max(0, int(observation_seq)),
        "stable_frames": max(0, int(stable_frames)),
        **({"window_title": command["window_title"], "window_role": "dialog"}
           if command.get("window_title") else {}),
    }
    if isinstance(permission, dict):
        snapshot = dict(permission)
        if blocked:
            snapshot["decision"] = ("REJECTED_BEFORE_ADMISSION"
                if snapshot.get("decision") == "REJECTED_BEFORE_ADMISSION"
                else "REJECTED_AFTER_ADMISSION")
        facts = permission_facts(dict(result, permission=snapshot))
        if facts["restriction"] != "UNKNOWN":
            result["permission"] = facts
    return result


def take_command(*, allow_window_target: bool = False, allow_dialog_navigation: bool = False) -> dict[str, Any] | None:
    ensure_root()
    path = ROOT / COMMAND_NAME
    active = ROOT / ACTIVE_NAME
    if active.is_symlink():
        return None
    if active.is_file():
        try:
            command = validate_command(json.loads(active.read_text(encoding="utf-8")))
        except OSError:
            return None
        except (ValueError, UnicodeError):
            try:
                active.unlink()
            except OSError:
                pass
            return None
        try:
            published = ROOT / RESULT_NAME
            previous = None
            if published.is_file() and not published.is_symlink():
                try:
                    previous = json.loads(published.read_text(encoding="utf-8"))
                except (ValueError, UnicodeError):
                    pass
            if (isinstance(previous, dict) and previous.get("schema") == SCHEMA_RESULT
                    and all(previous.get(key, "") == command.get(key, "")
                            for key in ("command_id", "action", "name", "window_title"))
                    and _result_fingerprint_matches(previous, command)):
                write_result(previous)  # A published receipt must not be demoted.
                return None
            if command.get("window_title") and allow_window_target is not True:
                write_result(make_result(command, ok=False, reason_code="DESKTOP_WINDOW_TARGET_UNSUPPORTED"))
                return None
            if command["schema"] in {SCHEMA_DIALOG_NAVIGATION_COMMAND, SCHEMA_MATERIAL_NAVIGATION_COMMAND} and allow_dialog_navigation is not True:
                write_result(make_result(command, ok=False, reason_code="DESKTOP_DIALOG_NAVIGATION_UNSUPPORTED"))
                return None
            result = make_result(command, ok=False, reason_code="DESKTOP_COMMAND_INDETERMINATE")
            result["completion_uncertain"] = True
            write_result(result)
        except (OSError, DesktopOperatorError):
            pass  # Keep the claim occupied; never retry the unknown input.
        return None
    if not path.is_file() or path.is_symlink():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        command = validate_command(json.loads(raw))
    except (OSError, json.JSONDecodeError, DesktopOperatorError):
        try:
            path.unlink()
        except OSError:
            pass
        return None
    try:
        os.replace(path, active)
    except OSError:
        return None
    if command.get("window_title") and allow_window_target is not True:
        write_result(make_result(command, ok=False, reason_code="DESKTOP_WINDOW_TARGET_UNSUPPORTED"))
        return None
    if command["schema"] in {SCHEMA_DIALOG_NAVIGATION_COMMAND, SCHEMA_MATERIAL_NAVIGATION_COMMAND} and allow_dialog_navigation is not True:
        write_result(make_result(command, ok=False, reason_code="DESKTOP_DIALOG_NAVIGATION_UNSUPPORTED"))
        return None
    return command


def write_result(result: dict[str, Any]) -> None:
    ensure_root()
    target = ROOT / RESULT_NAME
    previous = None
    if target.is_file() and not target.is_symlink():
        try:
            previous = json.loads(target.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError):
            pass
    if previous != result:
        if target.exists() or target.is_symlink():
            target.unlink()
        _write_exclusive(target, _canonical(result))
    else:
        # A previous attempt may have published before directory sync failed.
        sync_directory(ROOT)
    active = ROOT / ACTIVE_NAME
    if active.is_file() and not active.is_symlink():
        try:
            command = validate_command(json.loads(active.read_text(encoding="utf-8")))
            if (command.get("command_id") == result.get("command_id")
                    and _result_fingerprint_matches(result, command)):
                active.unlink()
        except (OSError, ValueError, UnicodeError):
            pass


def publish_completed_result(command: dict[str, Any], result: dict[str, Any]) -> bool:
    """Publish an already completed claim only; never execute or adopt input."""
    active = ROOT / ACTIVE_NAME
    if active.is_symlink():
        return False
    try:
        current = validate_command(json.loads(active.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return False
    except (ValueError, UnicodeError):
        return False
    if current != command or result.get("command_id") != command.get("command_id"):
        return False
    write_result(result)
    return True


def submit(command: dict[str, Any], *, timeout: float = 25.0) -> dict[str, Any]:
    validated = validate_command(command)
    from backend import sensitive_ui_guard
    try:guard_token=sensitive_ui_guard.capture_token() if validated['action'] in {'SNAPSHOT','FIND'} else None
    except RuntimeError:raise DesktopOperatorError('SENSITIVE_UI_ACTIVE') from None
    ensure_root()
    command_path = ROOT / COMMAND_NAME
    result_path = ROOT / RESULT_NAME
    if command_path.exists() or (ROOT / ACTIVE_NAME).exists():
        raise DesktopOperatorError("OPERATOR_BUSY")
    if result_path.exists():
        result_path.unlink()
    try:
        _write_exclusive(command_path, _canonical(validated))
        deadline = time.monotonic() + max(1.0, timeout)
        while time.monotonic() < deadline:
            if result_path.is_file():
                try:
                    value = json.loads(result_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    time.sleep(0.05)
                    continue
                if (value.get("command_id") == validated["command_id"]
                        and _result_fingerprint_matches(value, validated)):
                    if guard_token is not None:
                        try:sensitive_ui_guard.require_capture_allowed(guard_token)
                        except RuntimeError:raise DesktopOperatorError('SENSITIVE_UI_ACTIVE') from None
                    public = dict(value)
                    public.pop("command_fingerprint", None)
                    if "permission" in value:
                        public["permission"] = permission_facts(value)
                    return public
            time.sleep(0.05)
        raise DesktopOperatorError("OPERATOR_TIMEOUT")
    except (KeyboardInterrupt, EOFError):
        # A publication boundary can already have committed. Do not retry,
        # cancel, inspect UI output, or manufacture a host-completion result.
        raise DesktopOperatorInterrupted(validated["command_id"]) from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gg-desk",
        description=(
            "Drive GG AI Desktop with a visible pointer and real "
            "mouse/key events. Not web-only."
        ),
    )
    parser.add_argument("--timeout", type=float, default=0.0)
    parser.add_argument("--window-title", default="",
                        help="Exact visible title of an owned GG Qt Quick dialog; default is the bound main window")
    sub = parser.add_subparsers(dest="action", required=True)
    p_move = sub.add_parser("move")
    p_move.add_argument("--name", default="")
    p_move.add_argument("--x", type=int, default=0)
    p_move.add_argument("--y", type=int, default=0)
    p_click = sub.add_parser("click")
    p_click.add_argument("--name", default="")
    p_click.add_argument("--x", type=int, default=0)
    p_click.add_argument("--y", type=int, default=0)
    p_click.add_argument("--button", default="left", choices=sorted(BUTTONS))
    p_click.add_argument("--label", default="")
    p_hover = sub.add_parser("hover")
    p_hover.add_argument("--name", default="")
    p_hover.add_argument("--x", type=int, default=0)
    p_hover.add_argument("--y", type=int, default=0)
    p_hover.add_argument("--label", default="")
    p_move.add_argument("--label", default="")
    p_type = sub.add_parser("type")
    p_type.add_argument("text")
    p_type.add_argument("--name", default="")
    p_type.add_argument("--x", type=int, default=0)
    p_type.add_argument("--y", type=int, default=0)
    p_key = sub.add_parser("key")
    p_key.add_argument("key")
    sub.add_parser("snapshot")
    sub.choices["snapshot"].add_argument(
        "--visual",
        action="store_true",
        help="capture a screenshot; default is semantic observation only",
    )
    p_find = sub.add_parser("find")
    p_find.add_argument("query")
    p_batch = sub.add_parser("batch", help="Bounded read-only semantic queries; JSON request on stdin")
    p_batch.add_argument("--request", type=Path, help="UTF-8 JSON request or previous response; otherwise read stdin")
    p_batch.epilog = ('Request: {"schema":"gg.desktop-read-batch.v1","requests":'
                      '[{"key":"settings","action":"FIND","query":"topBarSettingsButton"}]}')
    p_batch.add_argument("--retry-failed", action="store_true",
                         help="Read a previous batch response on stdin and retry only its failed queries")
    p_testnet = sub.add_parser('request-testnet-approval', help='Propose the exact prepared local GUI/CLI test; never approve or execute it')
    p_testnet.add_argument('--plan', required=True)
    args = parser.parse_args(argv)
    timeout = args.timeout or 25.0
    action = str(args.action)
    try:
        if args.window_title and action in {"batch", "request-testnet-approval"}:
            raise DesktopOperatorError("WINDOW_SELECTOR_ACTION_INVALID")
        if action == "batch":
            from backend.desktop_read_batch import run_batch, MAX_WIRE_BYTES
            if args.request is None and sys.stdin.isatty():
                raise DesktopOperatorError("BATCH_REQUEST_REQUIRED")
            if args.request is not None:
                import stat
                try:
                    fd = secure_open(args.request, os.O_RDONLY | NOFOLLOW | CLOEXEC | NONBLOCK)
                    with os.fdopen(fd, "rb") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                            raise DesktopOperatorError("BATCH_INPUT_NOT_FILE")
                        raw = stream.read(MAX_WIRE_BYTES + 1)
                except OSError:
                    raise DesktopOperatorError("BATCH_INPUT_UNAVAILABLE") from None
            else:
                raw = (sys.stdin.buffer.read(MAX_WIRE_BYTES + 1) if hasattr(sys.stdin, "buffer")
                       else sys.stdin.read(MAX_WIRE_BYTES + 1))
            if len(raw.encode("utf-8") if isinstance(raw, str) else raw) > MAX_WIRE_BYTES:
                raise DesktopOperatorError("BATCH_INPUT_LIMIT")
            try:
                payload = json.loads(raw)
                request = ({"schema": payload.get("schema"), "requests": payload.get("requests")}
                           if args.retry_failed and isinstance(payload, dict) else payload)
                result = run_batch(request, timeout=timeout,
                                   previous=payload if args.retry_failed else None)
            except (ValueError, TypeError, UnicodeError) as exc:
                code = str(exc) if str(exc).startswith("BATCH_") else "BATCH_REQUEST_INVALID"
                raise DesktopOperatorError(code) from None
        elif action == "move":
            result = submit(
                make_command(
                    "MOVE",
                    name=args.name,
                    window_title=args.window_title,
                    text=args.label,
                    x=args.x,
                    y=args.y,
                ),
                timeout=timeout,
            )
        elif action == "click":
            result = submit(
                make_command(
                    "CLICK",
                    name=args.name,
                    window_title=args.window_title,
                    text=args.label,
                    x=args.x,
                    y=args.y,
                    button=args.button,
                ),
                timeout=timeout,
            )
        elif action == "hover":
            result = submit(
                make_command(
                    "HOVER",
                    name=args.name,
                    window_title=args.window_title,
                    text=args.label,
                    x=args.x,
                    y=args.y,
                ),
                timeout=timeout,
            )
        elif action == "type":
            result = submit(
                make_command("TYPE", text=args.text, name=args.name, window_title=args.window_title, x=args.x, y=args.y),
                timeout=timeout,
            )
        elif action == "key":
            result = submit(make_command("KEY", text=args.key, window_title=args.window_title), timeout=timeout)
        elif action == "snapshot":
            result = submit(
                make_command("SNAPSHOT", visual=bool(args.visual), window_title=args.window_title),
                timeout=timeout,
            )
        elif action == "find":
            result = submit(make_command("FIND", text=args.query, window_title=args.window_title), timeout=timeout)
        elif action == 'request-testnet-approval':
            result = submit(make_command('REQUEST_TESTNET_APPROVAL', plan_path=args.plan), timeout=timeout)
        else:
            raise DesktopOperatorError("ACTION_INVALID")
    except DesktopOperatorInterrupted as exc:
        sys.stdout.write(json.dumps(exc.receipt, ensure_ascii=False, indent=2) + "\n")
        return 130
    except DesktopOperatorError as exc:
        sys.stderr.write("DESK_OPERATOR " + str(exc) + "\n")
        return 1
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    project = Path(__file__).resolve().parents[1]
    if str(project) not in sys.path:
        sys.path.insert(0, str(project))
    raise SystemExit(main())
