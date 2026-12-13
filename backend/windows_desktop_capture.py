"""Request-owned GG window capture; no screen fallback, input or image files.

Only the bounded Windows eyes child process should construct DesktopGrabber.
Qt 6.11's explicit ``uwp`` backend uses Windows.Graphics.Capture; unsupported
backend warnings fail closed rather than accepting Qt's GDI fallback.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import time

PROJECT = Path(__file__).resolve().parents[1]
WINDOW_TITLE = "GG AI Desktop · Alpha"
WINDOW_TITLES = {WINDOW_TITLE, WINDOW_TITLE + " - GG AI Desktop"}
MAX_IMAGE_BYTES = 32 * 1024 * 1024
WAIT_MS = 1500


class NoNewDesktopFrame(RuntimeError):
    """A current request received no new compositor frame within its bound."""


def _rgb_image(frame):
    """Decode one mapped frame without Qt's GPU-backed QImage conversion cache."""
    from PIL import Image
    from PySide6.QtMultimedia import QVideoFrame, QVideoFrameFormat
    formats = QVideoFrameFormat.PixelFormat
    raw_mode = {formats.Format_RGBX8888: "RGBX", formats.Format_RGBA8888: "RGBA",
                formats.Format_BGRX8888: "BGRX", formats.Format_BGRA8888: "BGRA"}.get(frame.pixelFormat())
    if raw_mode is None:
        raise RuntimeError("GG_DESKTOP_FRAME_FORMAT_UNSUPPORTED")
    if not frame.map(QVideoFrame.MapMode.ReadOnly):
        raise RuntimeError("GG_DESKTOP_FRAME_MAP_FAILED")
    try:
        width, height = frame.width(), frame.height()
        stride, count = frame.bytesPerLine(0), frame.mappedBytes(0)
        if (frame.planeCount() != 1 or stride < width * 4
                or count < stride * height or count > MAX_IMAGE_BYTES):
            raise RuntimeError("GG_DESKTOP_FRAME_LAYOUT_INVALID")
        return Image.frombytes("RGB", (width, height), frame.bits(0), "raw", raw_mode, stride, 1)
    finally:
        frame.unmap()


def _project_process(pid: int) -> float:
    import psutil
    try:
        process = psutil.Process(pid)
        argv = process.cmdline()
        if not argv or not Path(argv[0]).name.lower().startswith("python"):
            raise ValueError()
        args = iter(argv[1:])
        script = None
        for arg in args:
            if arg in {"-X", "-W"}:
                next(args)
            elif arg == "--":
                script = next(args)
                break
            elif arg in {"-B", "-E", "-I", "-O", "-OO", "-s", "-S", "-u", "-q", "-P"}:
                continue
            elif arg.startswith("-"):
                raise ValueError()
            else:
                script = arg
                break
        path = Path(script) if script else None
        if path is None:
            raise ValueError()
        if not path.is_absolute():
            path = Path(process.cwd()) / path
        if path.resolve() not in {(PROJECT / "startup.py").resolve(), (PROJECT / "main.py").resolve()}:
            raise ValueError()
        return process.create_time()
    except (psutil.Error, OSError, ValueError, StopIteration):
        raise RuntimeError("GG_DESKTOP_PROCESS_UNVERIFIED") from None


def _window_title(value):
    """Exact title only; process and ownership are verified separately."""
    import unicodedata
    if (not isinstance(value, str) or not 1 <= len(value) <= 255 or not value.strip()
            or any(unicodedata.category(char) in {'Cc', 'Cf'} for char in value)):
        raise ValueError('GG_DESKTOP_WINDOW_TITLE_INVALID')
    return value


class _Window:
    def __init__(self, window_title=None):
        self.requested_title = _window_title(window_title) if window_title is not None else None
        self._anchor = None
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        self.callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        signatures = {
            "EnumWindows": ([self.callback, wintypes.LPARAM], wintypes.BOOL),
            "IsWindow": ([wintypes.HWND], wintypes.BOOL),
            "GetWindow": ([wintypes.HWND, wintypes.UINT], wintypes.HWND),
            "IsWindowVisible": ([wintypes.HWND], wintypes.BOOL),
            "IsIconic": ([wintypes.HWND], wintypes.BOOL),
            "GetWindowTextW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetWindowThreadProcessId": ([wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            "GetWindowRect": ([wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            "GetClientRect": ([wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            "ClientToScreen": ([wintypes.HWND, ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
            "GetDpiForWindow": ([wintypes.HWND], wintypes.UINT),
            "SetThreadDpiAwarenessContext": ([ctypes.c_void_p], ctypes.c_void_p),
        }
        for name, (args, result) in signatures.items():
            getattr(self.api, name).argtypes, getattr(self.api, name).restype = args, result
        self.dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        self.dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        if not self.api.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)):
            raise RuntimeError("GG_DESKTOP_DPI_UNAVAILABLE")
        self.handle = None
        self.title = None
        self.baseline = self.snapshot()

    def _pid(self, handle):
        pid = wintypes.DWORD()
        if not self.api.GetWindowThreadProcessId(handle, ctypes.byref(pid)):
            raise RuntimeError("GG_DESKTOP_WINDOW_UNAVAILABLE")
        return pid.value

    def _available(self, handle):
        if not self.api.IsWindow(handle) or not self.api.IsWindowVisible(handle) or self.api.IsIconic(handle):
            raise RuntimeError("GG_DESKTOP_WINDOW_UNAVAILABLE")

    def _owned_by(self, handle, anchor, pid):
        seen = set()
        for _ in range(64):
            if handle == anchor:
                return True
            if not handle or handle in seen or self._pid(handle) != pid:
                return False
            seen.add(handle)
            handle = self.api.GetWindow(handle, 4)  # GW_OWNER, never input/focus.
        return False

    def snapshot(self):
        found, selected = [], []
        def visit(handle, _):
            title = ctypes.create_unicode_buffer(256)
            self.api.GetWindowTextW(handle, title, len(title))
            if title.value in WINDOW_TITLES:
                found.append((int(handle), title.value))
            if self.requested_title is not None and title.value == self.requested_title:
                selected.append((int(handle), title.value))
            return True
        if not self.api.EnumWindows(self.callback(visit), 0) or len(found) != 1:
            raise RuntimeError("GG_DESKTOP_WINDOW_NOT_UNIQUE")
        anchor, anchor_title = found[0]
        self._available(anchor)
        pid = self._pid(anchor)
        created = _project_process(pid)
        identity = (anchor, pid, created, anchor_title)
        if self._anchor is not None and self._anchor != identity:
            raise RuntimeError("GG_DESKTOP_WINDOW_REPLACED")
        if self.requested_title is not None:
            if len(selected) != 1:
                raise RuntimeError("GG_DESKTOP_WINDOW_NOT_UNIQUE")
            handle, title = selected[0]
            self._available(handle)
            if self._pid(handle) != pid or not self._owned_by(handle, anchor, pid):
                raise RuntimeError("GG_DESKTOP_WINDOW_UNOWNED")
        else:
            handle, title = anchor, anchor_title
        if self.title is not None and title != self.title:
            raise RuntimeError("GG_DESKTOP_WINDOW_REPLACED")
        if self.handle is not None and handle != self.handle:
            raise RuntimeError("GG_DESKTOP_WINDOW_REPLACED")
        self._anchor = identity
        client, window, frame = wintypes.RECT(), wintypes.RECT(), wintypes.RECT()
        if not self.api.GetClientRect(handle, ctypes.byref(client)) or not self.api.GetWindowRect(handle, ctypes.byref(window)):
            raise RuntimeError("GG_DESKTOP_GEOMETRY_UNAVAILABLE")
        a, b = wintypes.POINT(client.left, client.top), wintypes.POINT(client.right, client.bottom)
        if not self.api.ClientToScreen(handle, ctypes.byref(a)) or not self.api.ClientToScreen(handle, ctypes.byref(b)):
            raise RuntimeError("GG_DESKTOP_GEOMETRY_UNAVAILABLE")
        if self.dwm.DwmGetWindowAttribute(handle, 9, ctypes.byref(frame), ctypes.sizeof(frame)) != 0:
            raise RuntimeError("GG_DESKTOP_GEOMETRY_UNAVAILABLE")
        dpi = self.api.GetDpiForWindow(handle)
        if not dpi:
            raise RuntimeError("GG_DESKTOP_DPI_UNAVAILABLE")
        self.handle = handle
        self.title = title
        rect = lambda r: (r.left, r.top, r.right, r.bottom)
        return (handle, pid, created, dpi, (a.x, a.y, b.x, b.y), rect(frame), rect(window))


class DesktopGrabber:
    """Pillow-compatible grab(bbox=...), actual size and coordinate metadata."""
    def __init__(self, window_title=None):
        if os.name != "nt":
            raise RuntimeError("GG_DESKTOP_WINDOWS_REQUIRED")
        self._closed, self._failure, self._frame = False, None, None
        self._initial, self._size, self._geometry = None, None, None
        self._seq, self.captured_at = 0, None
        self._capture = self._session = self._sink = None
        self._previous_handler = None
        self._handler_installed = False
        self._window = _Window(window_title=window_title)
        os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"
        os.environ["QT_WINDOW_CAPTURE_BACKEND"] = "uwp"
        try:
            from PySide6.QtCore import qInstallMessageHandler
            from PySide6.QtGui import QGuiApplication
            self._previous_handler = qInstallMessageHandler(self._qt_message)
            self._handler_installed = True
            self._app = QGuiApplication.instance() or QGuiApplication(["gg-eyes-window-worker"])
            from PySide6.QtMultimedia import QMediaCaptureSession, QVideoSink, QWindowCapture
            self._capture_type = QWindowCapture
            self._target = self._select()
            self._capture, self._session, self._sink = QWindowCapture(), QMediaCaptureSession(), QVideoSink()
            self._capture.errorOccurred.connect(self._error)
            self._sink.videoFrameChanged.connect(self._received)
            self._session.setWindowCapture(self._capture)
            self._session.setVideoSink(self._sink)
            self._capture.setWindow(self._target)
            self._check()
            self._capture.start()
        except BaseException:
            self.close()
            raise

    def _qt_message(self, _kind, _context, message):
        if "Not supported QT_WINDOW_CAPTURE_BACKEND" in message:
            self._failure = "GG_DESKTOP_CAPTURE_BACKEND_UNAVAILABLE"

    def _error(self, error, _description):
        if getattr(error, "value", 0):
            self._failure = "GG_DESKTOP_CAPTURE_FAILED"

    def _select(self):
        windows = [w for w in self._capture_type.capturableWindows() if w.description() == self._window.title]
        if len(windows) != 1 or not windows[0].isValid():
            raise RuntimeError("GG_DESKTOP_CAPTURE_TARGET_NOT_UNIQUE")
        return windows[0]

    def _check(self):
        if self._closed:
            raise RuntimeError("GG_DESKTOP_CAPTURE_CLOSED")
        if self._failure:
            raise RuntimeError(self._failure)
        if self._window.snapshot() != self._window.baseline:
            raise RuntimeError("GG_DESKTOP_TARGET_CHANGED")
        if not self._target.isValid():
            raise RuntimeError("GG_DESKTOP_CAPTURE_TARGET_INVALID")
        self._select()  # Titles alone are insufficient if the list becomes ambiguous.

    def _received(self, frame):
        if not self._closed and frame.isValid():
            from PySide6.QtMultimedia import QVideoFrame
            self._frame = QVideoFrame(frame)
            self._seq += 1
            self.captured_at = time.monotonic()

    def _acquire(self):
        from PySide6.QtCore import QEventLoop, QTimer
        self._check()
        if self._size is not None:
            self._app.processEvents()  # Discard queued frames after an earlier delivery.
        baseline = self._seq if self._size is not None else 0
        if self.captured_at is not None and time.monotonic() - self.captured_at > WAIT_MS / 1000:
            baseline = self._seq
        loop, timer = QEventLoop(), QTimer()
        deadline = time.monotonic() + WAIT_MS / 1000
        timer.setInterval(20)
        timer.timeout.connect(lambda: loop.quit() if self._seq > baseline or self._failure or time.monotonic() >= deadline else None)
        if self._seq == baseline:
            timer.start()
            try:
                loop.exec()
            finally:
                timer.stop()
        self._check()
        if self._seq == baseline:
            raise NoNewDesktopFrame("GG_DESKTOP_NO_NEW_FRAME")
        frame = self._frame
        width, height = frame.width(), frame.height()
        if not 0 < width <= 4096 or not 0 < height <= 2160 or width * height * 4 > MAX_IMAGE_BYTES:
            raise RuntimeError("GG_DESKTOP_FRAME_TOO_LARGE")
        origins = {(r[0], r[1]) for r in self._window.baseline[4:] if (r[2] - r[0], r[3] - r[1]) == (width, height)}
        if len(origins) != 1:
            raise RuntimeError("GG_DESKTOP_FRAME_GEOMETRY_AMBIGUOUS")
        output = _rgb_image(frame)
        try:
            self._check()
            if self._size is not None and output.size != self._size:
                raise RuntimeError("GG_DESKTOP_FRAME_SIZE_CHANGED")
            self._size, self._geometry = output.size, origins.pop()
            return output
        except BaseException:
            output.close()
            raise

    @property
    def size(self):
        if self._size is None:
            self._initial = self._acquire()
        return self._size

    def grab(self, *, bbox=None):
        self._check()
        image, self._initial = self._initial, None
        if image is not None and time.monotonic() - self.captured_at > WAIT_MS / 1000:
            image.close()
            image = None
        if image is None:
            image = self._acquire()
        if bbox is None:
            return image
        x, y, right, bottom = bbox
        if min(x, y) < 0 or right <= x or bottom <= y or right > image.width or bottom > image.height:
            image.close()
            raise ValueError("GG_DESKTOP_REGION_OUTSIDE_FRAME")
        try:
            return image.crop(bbox)
        finally:
            image.close()

    def metadata(self, region=None):
        self._check()
        width, height = self.size
        x, y, width, height = region or [0, 0, width, height]
        left, top = self._geometry
        dpi, client = self._window.baseline[3:5]
        scale = 96 / dpi
        return {"provider": "windows-window-capture", "capture_backend": "qt-ffmpeg-window-uwp",
                "target": "desktop", "source": "desktop", "source_size": [width, height],
                "window_title": self._window.title,
                "window_role": "dialog" if self._window.handle != self._window._anchor[0] else "main",
                "source_position": [left + x, top + y], "source_pixel_size": list(self._size),
                "source_coordinate_space": "screen physical pixels for the selected GG window",
                "timestamp_kind": "capture_received_monotonic", "native_child_coverage": "unverified",
                "image_to_window": {"coordinate_space": "selected GG window client logical pixels",
                    "window_title": self._window.title,
                    "scale": [scale, scale], "offset": [(left + x - client[0]) * scale, (top + y - client[1]) * scale]}}

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self._capture is not None:
                self._capture.stop()
            if self._sink is not None:
                try:
                    self._sink.videoFrameChanged.disconnect(self._received)
                except (RuntimeError, TypeError):
                    pass
            if self._initial is not None:
                self._initial.close()
                self._initial = None
            self._frame = None
            self._session = self._sink = self._capture = None
        finally:
            if self._handler_installed:
                from PySide6.QtCore import qInstallMessageHandler
                qInstallMessageHandler(self._previous_handler)
                self._handler_installed = False
