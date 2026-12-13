"""Short, on-demand Windows window/screen observations over bounded RAM pipes.

An isolated Qt worker captures GG's window; explicit screen uses Pillow/GDI.
Each observation owns one hidden child process and ends when it is delivered.
There is no capture daemon, image file, shared-memory file or TCP listener.
"""
from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path
import sys
import time

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.live_vision import (FrameRing, MAX_DETAIL_BYTES, MAX_REPLY_BYTES,
                                RING_SECONDS, TARGET_FPS)
from backend import windows_vision_activity as activity
from backend import sensitive_ui_guard

PREVIEW_SIZE = (960, 540)
DETAIL_SIZE = (4096, 2160)


def status() -> dict:
    # This getter is also used on the app's UI thread. Never capture or spawn
    # from it, and never report "live" merely because a provider is installed.
    if sensitive_ui_guard.active():
        return {'state':'suspended','reason':'SENSITIVE_UI_ACTIVE','provider':'windows-on-demand','target_fps':TARGET_FPS,'buffer_bytes':0,'received_fps':0,'frame_age_ms':None,'storage':'RAM'}
    try:
        value = activity.snapshot()
    except (OSError, RuntimeError, ValueError):
        value = {"state": "error", "reason": "Ögonindikatorn kunde inte läsas.",
                 "capture_mode": "on_demand", "storage": "RAM", "buffer_bytes": 0,
                 "received_fps": 0, "frame_age_ms": None}
    return {**value, "provider": "windows-on-demand", "target_fps": TARGET_FPS,
            "default_target":"desktop", "available_targets":["desktop","screen"]}


def validate(command: dict) -> dict:
    if not isinstance(command, dict) or command.get("op") not in {"frame", "clip"}:
        raise ValueError("Invalid Windows screen operation")
    if set(command) - {"op", "seconds", "fps", "age", "region", "target", "window_title"}:
        raise ValueError("Unknown Windows screen parameter")
    seconds = float(command.get("seconds", 2) if command["op"] == "clip" else 0)
    fps = float(command.get("fps", TARGET_FPS))
    age = float(command.get("age", 0))
    if not all(math.isfinite(value) for value in (seconds, fps, age)):
        raise ValueError("Invalid time or frame rate")
    if (not 0 <= seconds <= RING_SECONDS or not 1 <= fps <= TARGET_FPS
            or (command["op"] == "clip" and seconds == 0)):
        raise ValueError("Observation must fit six seconds and 25 fps")
    if age != 0:
        raise ValueError("Windows on-demand capture retains no past frames; use clip instead of age.")
    region = command.get("region")
    target = command.get("target", "desktop")
    if target not in ("desktop", "screen"):
        raise ValueError("Unknown Windows capture target")
    title = command.get("window_title")
    if title is not None:
        from backend.windows_desktop_capture import _window_title
        title = _window_title(title)
        if target != "desktop":
            raise ValueError("A GG window title requires target=desktop")
    if region is not None:
        if (not isinstance(region, (list, tuple)) or len(region) != 4
                or any(type(value) is not int for value in region)
                or min(region[:2]) < 0 or min(region[2:]) <= 0):
            raise ValueError("Invalid screen region")
        region = list(region)
    result = {"op": command["op"], "seconds": seconds, "fps": fps, "region": region,"target":target}
    if title is not None:
        result["window_title"] = title
    return result


def request(op: str, *, timeout: float = 8, **parameters) -> dict:
    if op == "status":
        return status()
    if op == "stop":
        activity.stop()
        return status()
    guard_token=sensitive_ui_guard.capture_token()
    if op == "start":
        return {**status(), "state": "ready", "requires_selection": False,
                "message": "Windows är redo för frame eller clip på begäran."}
    command = validate({"op": op, **parameters})
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Invalid capture deadline")
    from backend.platform_process import run_bounded
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    # The existing process runner bounds both output and wall time, and kills
    # the helper's entire process tree if a driver stalls. No app process is
    # signalled or asked to render a screenshot.
    lease = activity.begin(op, min(timeout, 8))
    result = None
    failure = None
    try:
        code, output, _, trigger = run_bounded(
            [str(executable), "-X", "utf8", "-B", str(Path(__file__).resolve()),
             json.dumps(command, allow_nan=False), json.dumps(lease)], cwd=PROJECT,
            timeout=min(timeout, 8), max_output_bytes=MAX_REPLY_BYTES,
            cancelled=lambda: activity.cancelled(lease))
        if trigger != "NONE":
            raise RuntimeError("Windows screen capture stopped: " + trigger)
        if code != 0:
            raise RuntimeError("Windows screen capture helper failed")
        sensitive_ui_guard.require_capture_allowed(guard_token)
        answer = json.loads(output)
        if not isinstance(answer, dict) or not answer.get("ok"):
            error=answer.get('error','') if isinstance(answer,dict) else ''
            if (type(error) is str and error.startswith('GG_DESKTOP_') and len(error)<=128
                    and all(c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ_' for c in error)):
                raise RuntimeError(error)
            raise RuntimeError("Windows screen capture failed")
        if activity.cancelled(lease):
            raise RuntimeError("Windows screen capture stopped: CANCELLED")
        result = answer.get("result")
        if not isinstance(result, dict):
            raise RuntimeError("Windows screen capture returned invalid metadata")
        return result
    except BaseException as exc:
        failure = type(exc).__name__
        raise
    finally:
        try:
            activity.finish(lease, result, error=failure)
        except (OSError, RuntimeError):
            # The request deadline/owner check expires an abandoned metadata
            # slot even when another process temporarily holds its mutex.
            pass


def _screen_size() -> tuple[int, int]:
    import ctypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user.SetProcessDPIAware()
    return user.GetSystemMetrics(0), user.GetSystemMetrics(1)


def capture(command: dict, *, grab=None, screen_size=None, on_frame=None, cancelled=None,
            source_metadata=None, frame_timestamp=None, idle_error=()) -> dict:
    """Capture one bounded interval; injectable source permits headless tests."""
    guard_token=sensitive_ui_guard.capture_token()
    from PIL import Image, ImageGrab
    command = validate(command)
    if command['target']=='desktop' and grab is None:
        from backend.windows_desktop_capture import DesktopGrabber,NoNewDesktopFrame
        source=DesktopGrabber(**({"window_title":command["window_title"]} if "window_title" in command else {}))
        try:
            result=capture(command,grab=source.grab,screen_size=source.size,on_frame=on_frame,
                cancelled=cancelled,source_metadata=lambda:source.metadata(command['region']),
                frame_timestamp=lambda:source.captured_at,idle_error=NoNewDesktopFrame)
            sensitive_ui_guard.require_capture_allowed(guard_token)
            return result
        finally:source.close()
    if grab is None:
        grab = ImageGrab.grab
    width, height = screen_size if screen_size is not None else _screen_size()
    if width <= 0 or height <= 0 or width * height * 3 > MAX_DETAIL_BYTES:
        raise RuntimeError("Capture target exceeds the bounded capture size")
    region = command["region"] or [0, 0, width, height]
    x, y, w, h = region
    if x + w > width or y + h > height:
        raise ValueError("Region is outside the capture target")
    bbox = (x, y, x + w, y + h)
    ring = FrameRing()
    first = None
    next_at = time.monotonic()
    period = 1 / command["fps"]
    limit = min(150, int(command["seconds"] * command["fps"]) + 1)
    capture_costs = []
    source_idle=False
    for _ in range(limit):
        sensitive_ui_guard.require_capture_allowed(guard_token)
        if cancelled is not None and cancelled():
            raise RuntimeError("Windows screen capture stopped: CANCELLED")
        remaining = next_at - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        began = time.monotonic()
        sensitive_ui_guard.require_capture_allowed(guard_token)
        try:
            acquired=grab(bbox=bbox)
        except idle_error:
            if ring.seq==0:raise
            source_idle=True
            break
        with acquired as frame:
            sensitive_ui_guard.require_capture_allowed(guard_token)
            completed = time.monotonic()
            captured=frame_timestamp() if frame_timestamp is not None else completed
            if type(captured) not in (float,int) or not 0<=completed-captured<2:
                raise RuntimeError('GG_DESKTOP_CAPTURE_STALE_FRAME')
            capture_costs.append((completed - began) * 1000)
            if first is None:
                first = captured
            if frame.mode != "RGB":
                frame = frame.convert("RGB")
            frame.thumbnail(DETAIL_SIZE if command["op"] == "frame" else PREVIEW_SIZE,
                            Image.Resampling.BILINEAR)
            stream = io.BytesIO()
            frame.save(stream, "JPEG", quality=88 if command["op"] == "frame" else 70)
            ring.append(stream.getvalue(), frame.width, frame.height, None, captured=captured)
        sensitive_ui_guard.require_capture_allowed(guard_token)
        if on_frame is not None:
            progress = ring.status()
            on_frame(frames=ring.seq, last_frame_at=captured,
                     received_fps=progress["received_fps"])
        if captured - first >= command["seconds"]:
            break
        next_at = max(next_at + period, time.monotonic())
    result = ring.observation(seconds=command["seconds"], fps=command["fps"])
    sensitive_ui_guard.require_capture_allowed(guard_token)
    measured = ring.status()
    result.update(provider="windows-gdi", target=command['target'],capture_mode="on_demand",
                  image_kind="native_detail" if command["op"] == "frame" else "motion_preview",
                  timestamp_kind="capture_completed_monotonic", source_size=[w, h],
                  source_position=[x, y], source_pixel_size=[width, height],
                  source_coordinate_space="primary-screen physical pixels; convert DPI before app-local input",
                  storage="RAM", retained_after_request=False,
                  received_fps=measured["received_fps"], buffer_bytes=measured["buffer_bytes"],
                  buffer_limit_bytes=measured["buffer_limit_bytes"],
                  capture_max_ms=round(max(capture_costs), 2),source_idle=source_idle)
    if source_metadata is not None:
        result.update(source_metadata())
    if command['target']=='desktop' and (result.get('target')!='desktop' or not result.get('image_to_window')):
        raise RuntimeError('GG_DESKTOP_CAPTURE_METADATA_MISSING')
    ring.clear()
    return result


def main() -> None:
    try:
        if os.name != "nt":
            raise RuntimeError("Windows capture requires Windows")
        from backend.platform_process import apply_windows_worker_limits
        apply_windows_worker_limits(memory_bytes=256 * 1024**2, cpu_seconds=12)
        lease = json.loads(sys.argv[2]) if len(sys.argv) > 2 else None
        result = capture(json.loads(sys.argv[1]),
            on_frame=(lambda **values: activity.update(lease, **values)) if lease else None,
            cancelled=(lambda: activity.cancelled(lease)) if lease else None)
        packet = json.dumps({"ok": True, "result": result}, allow_nan=False).encode()
        if len(packet) > MAX_REPLY_BYTES:
            raise RuntimeError("Observation exceeds transport limit")
    except (OSError, ValueError, RuntimeError, IndexError) as exc:
        packet = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True).encode()
    if sensitive_ui_guard.active():packet=json.dumps({'ok':False,'error':'SENSITIVE_UI_ACTIVE'}).encode()
    sys.stdout.buffer.write(packet)


if __name__ == "__main__":
    main()
