"""One bounded Windows relaunch after an exact desktop owner exits normally.

This helper never closes the desktop, copies its environment, changes a saved
session, authorizes a task, or starts FLOW. The normal launcher restores chat.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

PROJECT = Path(__file__).resolve().parents[1]
MAX_WAIT_SECONDS = 120


class HandoffError(ValueError):
    pass


@dataclass(frozen=True)
class RestartPlan:
    pid: int
    started_filetime: int
    executable: str
    workspace: str
    wait_seconds: float = MAX_WAIT_SECONDS


@lru_cache(maxsize=1)
def _kernel():
    if os.name != "nt":
        raise HandoffError("WINDOWS_REQUIRED")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, args, result in (
        ("OpenProcess", [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
        ("GetProcessTimes", [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4, wintypes.BOOL),
        ("QueryFullProcessImageNameW", [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
        ("WaitForSingleObject", [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        ("CreateMutexW", [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        ("ReleaseMutex", [wintypes.HANDLE], wintypes.BOOL),
        ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
        ("PeekNamedPipe", [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                           ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p], wintypes.BOOL),
    ):
        function = getattr(kernel, name)
        function.argtypes, function.restype = args, result
    return kernel


class WindowsOwner:
    """Keep the original kernel process handle open, preventing PID confusion."""
    def __init__(self, pid):
        self.kernel = _kernel()
        self.handle = self.kernel.OpenProcess(0x100000 | 0x1000, False, pid)
        if not self.handle:
            raise HandoffError("DESKTOP_OWNER_UNAVAILABLE")
        self.pid = pid

    def identity(self):
        times = [wintypes.FILETIME() for _ in range(4)]
        size = wintypes.DWORD(32768)
        image = ctypes.create_unicode_buffer(size.value)
        if (not self.kernel.GetProcessTimes(self.handle, *(ctypes.byref(item) for item in times)) or
                not self.kernel.QueryFullProcessImageNameW(self.handle, 0, image, ctypes.byref(size))):
            raise HandoffError("DESKTOP_IDENTITY_UNAVAILABLE")
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime, image.value

    def prove_workspace(self, workspace):
        import psutil
        try:
            process = psutil.Process(self.pid)
            if process.username().casefold() != psutil.Process(os.getpid()).username().casefold():
                raise HandoffError("DESKTOP_OWNER_MISMATCH")
            if Path(process.cwd()).resolve(strict=True) != workspace:
                raise HandoffError("DESKTOP_WORKSPACE_MISMATCH")
            scripts = [Path(arg).resolve(strict=True) for arg in process.cmdline()[1:]
                       if arg.casefold().endswith("startup.py")]
            if scripts != [workspace / "startup.py"]:
                raise HandoffError("DESKTOP_STARTUP_MISMATCH")
        except (psutil.Error, OSError):
            raise HandoffError("DESKTOP_IDENTITY_UNAVAILABLE") from None

    def wait(self, seconds):
        state = self.kernel.WaitForSingleObject(self.handle, math.ceil(seconds * 1000))
        if state == 0:
            return True
        if state == 258:
            return False
        raise HandoffError("DESKTOP_WAIT_FAILED")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class _OneShot:
    def __init__(self, plan):
        self.kernel = _kernel()
        ctypes.set_last_error(0)
        self.handle = self.kernel.CreateMutexW(None, True,
            "Local\\GGDesktopRestart-v1-" + str(plan.pid) + "-" + str(plan.started_filetime))
        if not self.handle:
            raise HandoffError("HANDOFF_LOCK_UNAVAILABLE")
        if ctypes.get_last_error() == 183:
            self.kernel.CloseHandle(self.handle)
            self.handle = None
            raise HandoffError("HANDOFF_ALREADY_ACTIVE")

    def close(self):
        if self.handle:
            self.kernel.ReleaseMutex(self.handle)
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def _workspace(value):
    root = Path(value)
    if not root.is_absolute() or root.resolve(strict=True) != PROJECT.resolve(strict=True):
        raise HandoffError("HANDOFF_WORKSPACE_MISMATCH")
    root = root.resolve(strict=True)
    if not all((root / name).is_file() for name in ("startup.py", "run-gg-ai-desktop.cmd")):
        raise HandoffError("HANDOFF_LAUNCHER_UNAVAILABLE")
    return root


def _validate(plan, owner):
    if (type(plan.pid) is not int or plan.pid <= 0 or type(plan.started_filetime) is not int or
            plan.started_filetime <= 0 or type(plan.wait_seconds) not in (int, float) or
            not math.isfinite(plan.wait_seconds) or not 0 < plan.wait_seconds <= MAX_WAIT_SECONDS):
        raise HandoffError("HANDOFF_PLAN_INVALID")
    workspace = _workspace(plan.workspace)
    started, executable = owner.identity()
    if started != plan.started_filetime:
        raise HandoffError("DESKTOP_START_TIME_MISMATCH")
    expected = Path(plan.executable)
    if (not expected.is_absolute() or expected.name.casefold() not in {"python.exe", "pythonw.exe"} or
            expected.resolve(strict=True) != Path(executable).resolve(strict=True)):
        raise HandoffError("DESKTOP_EXECUTABLE_MISMATCH")
    owner.prove_workspace(workspace)
    if owner.wait(0):
        raise HandoffError("DESKTOP_ALREADY_EXITED")
    return workspace


def _environment(workspace):
    # Explicit ordinary OS paths only. Never forward the current task's
    # FLOW endpoint, client binding, provider keys, or authority environment.
    from backend.platform_support import host_environment
    return host_environment({"GG_APP_ROOT": str(workspace), "QT_QPA_PLATFORM": "windows",
        "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})


def _background():
    # Break away from a parent job or fail safely; never claim that a helper
    # which is killed with the old PTY can perform the handoff.
    return dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP |
                subprocess.CREATE_BREAKAWAY_FROM_JOB)


def _launch(workspace):
    launcher = str(workspace / "run-gg-ai-desktop.cmd")
    if any(char in launcher for char in '\r\n"%!&|<>^'):
        raise HandoffError("HANDOFF_LAUNCHER_PATH_UNSUPPORTED")
    command = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/cmd.exe"
    if not command.is_file():
        raise HandoffError("HANDOFF_LAUNCHER_UNAVAILABLE")
    subprocess.Popen('"' + str(command) + '" /d /s /c ""' + launcher + '""',
        cwd=workspace, env=_environment(workspace), stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False, **_background())


def handoff(plan, *, owner_factory=WindowsOwner, mutex_factory=_OneShot, launch=_launch, on_ready=None):
    """Validate, wait once, and launch once. No signals or retries."""
    _workspace(plan.workspace)
    owner = owner_factory(plan.pid)
    lock = None
    try:
        lock = mutex_factory(plan)
        workspace = _validate(plan, owner)
        deadline = time.monotonic() + plan.wait_seconds
        if on_ready is not None:
            on_ready()
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not owner.wait(remaining):
            return {"status": "WAIT_TIMEOUT", "launched": False}
        launch(workspace)
        return {"status": "LAUNCHED", "launched": True}
    finally:
        if lock is not None:
            lock.close()
        owner.close()


def _line_with_timeout(stream, timeout):
    # Poll the actual Windows pipe before reading: a timed-out background
    # readline could otherwise retain its IO lock during interpreter exit.
    import msvcrt
    kernel = _kernel()
    handle = msvcrt.get_osfhandle(stream.fileno())
    deadline, data = time.monotonic() + timeout, bytearray()
    while time.monotonic() < deadline:
        available = wintypes.DWORD()
        if not kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
            if ctypes.get_last_error() == 109:  # EOF on the closed anonymous pipe.
                return data.decode("utf-8").replace("\r\n", "\n")
            raise HandoffError("HANDOFF_READY_PIPE_FAILED")
        if available.value:
            data.extend(os.read(stream.fileno(), min(available.value, 4096 - len(data))))
            if b"\n" in data:
                return data.decode("utf-8").replace("\r\n", "\n")
            if len(data) == 4096:
                raise HandoffError("HANDOFF_READY_INVALID")
        time.sleep(.01)
    raise HandoffError("HANDOFF_READY_TIMEOUT")


def _argv(plan):
    return ["--desktop-pid", str(plan.pid), "--started-filetime", str(plan.started_filetime),
        "--executable", plan.executable, "--workspace", plan.workspace,
        "--wait-seconds", str(plan.wait_seconds)]


def arm(plan):
    """Start a hidden bounded waiter; return only after its ready handshake."""
    owner = WindowsOwner(plan.pid)
    try:
        workspace = _validate(plan, owner)
    finally:
        owner.close()
    worker = subprocess.Popen([sys.executable, "-X", "utf8", "-B", "-m",
        "backend.desktop_restart_handoff", "_wait", *_argv(plan)], cwd=workspace,
        env=_environment(workspace), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", shell=False, **_background())
    try:
        ready = json.loads(_line_with_timeout(worker.stdout, 5))
        if ready.get("status") != "READY_TO_WAIT":
            raise HandoffError("HANDOFF_NOT_ARMED")
        worker.stdin.write("START\n")
        worker.stdin.flush()
        return {"status": "ARMED", "wait_seconds": plan.wait_seconds}
    finally:
        # EOF also disarms a worker when readiness was not confirmed.
        worker.stdin.close()
        worker.stdout.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("describe", "check", "arm", "_wait"))
    parser.add_argument("--desktop-pid", type=int, required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--started-filetime", type=int)
    parser.add_argument("--executable")
    parser.add_argument("--wait-seconds", type=float, default=MAX_WAIT_SECONDS)
    args = parser.parse_args(argv)
    try:
        workspace = _workspace(args.workspace)
        if args.action == "describe":
            owner = WindowsOwner(args.desktop_pid)
            try:
                started, executable = owner.identity()
                plan = RestartPlan(args.desktop_pid, started, executable, str(workspace), args.wait_seconds)
                _validate(plan, owner)
            finally:
                owner.close()
            result = dict(status="IDENTIFIED", started_filetime=started, executable=executable)
        else:
            plan = RestartPlan(args.desktop_pid, args.started_filetime, args.executable or "",
                str(workspace), args.wait_seconds)
            if args.action == "arm":
                result = arm(plan)
            elif args.action == "check":
                owner = WindowsOwner(plan.pid)
                try:
                    _validate(plan, owner)
                finally:
                    owner.close()
                result = {"status": "READY", "launched": False}
            else:
                def ready():
                    print(json.dumps({"status": "READY_TO_WAIT"}), flush=True)
                    if _line_with_timeout(sys.stdin, 5) != "START\n":
                        raise HandoffError("HANDOFF_NOT_CONFIRMED")
                result = handoff(plan, on_ready=ready)
                return 0 if result["launched"] else 1
    except (OSError, ValueError, TypeError) as exc:
        reason = str(exc) if isinstance(exc, HandoffError) else "HANDOFF_FAILED"
        result = {"status": "ERROR", "reason": reason, "launched": False}
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 2 if result["status"] == "ERROR" else 0


if __name__ == "__main__":
    raise SystemExit(main())
