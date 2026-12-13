#!/usr/bin/env python3
"""Show the real desktop window before loading its backend modules."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

from backend.app_patch import install_qml_patch_context

# EXT hosts Blender as a native child of this window, so the desktop uses
# X11/XWayland rather than a Tool overlay.
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
if sys.platform == "win32":
    # The desktop supplies its own controls; the native Windows style does
    # not support their custom content/background delegates.
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
from backend.qml_text_menu_policy import configure as configure_text_menu_policy
configure_text_menu_policy(os.environ, project_root=Path(__file__).resolve().parent, platform=sys.platform)
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--disable-extensions --disable-background-networking --disable-sync "
    "--ignore-gpu-blocklist --enable-webgl --enable-webgl2 "
    "--enable-unsafe-swiftshader --renderer-process-limit=4",
)

try:
    from PySide6.QtCore import QEvent, QObject, QTimer, QUrl, Qt
    from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    # Register concrete window/item wrappers before QML creates them. Loading
    # QtQuick later for the game canvas can invalidate retained QWindow wrappers.
    from PySide6.QtQuick import QQuickWindow
    from backend.qml_root_reference import MainRootReference
    from PySide6.QtWidgets import QApplication
except Exception:
    print(
        "FAIL: PySide6/Qt missing. Install the desktop dependencies with "
        "python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(2)

PROJECT = Path(__file__).resolve().parent
QML_PATH = PROJECT / "qml" / "Main.qml"
SHUTDOWN_TIMEOUT_S = 15.0
SHUTDOWN_TIMEOUT_EXIT_CODE = 70


def check_backend_files() -> None:
    """Check bundled prerequisites after painting, without starting a service."""
    groups = (
        ("Schema/kontrakt", (
            "backend/local_ai_contract.py", "backend/safe_tool_contract.py",
            "backend/control_plane_contract.py", "backend/write_contract.py",
            "backend/autonomy_contract.py",
        )),
        ("Verktyg", (
            "backend/safe_tool_runner.py", "backend/write_runner.py",
            "backend/control_plane_runner.py", "backend/live_aid/qml_preflight_runner.py",
            "backend/live_aid/repair_model_runner.py",
        )),
    )
    for kind, paths in groups:
        for relative in paths:
            try:
                present = (PROJECT / relative).is_file()
            except OSError:
                present = False
            if not present:
                raise RuntimeError(kind + " saknas eller kan inte läsas: " + relative
                                   + ". Återställ programmets installationsfiler och starta igen.")


class DesktopShutdownGuard(QObject):
    """Bound process exit after the user has closed the desktop.

    Qt quit callbacks and Python executor joins can both block indefinitely.
    A Qt timer cannot cover either case, so a daemon watchdog stays armed
    through QML destruction and interpreter finalization. Normal shutdown
    still runs first; the fallback exits only this desktop process.
    """
    _window = MainRootReference()


    def __init__(self, app: QApplication, timeout_s: float) -> None:
        super().__init__(app)
        self._app = app
        self._window: QObject | None = None
        self._timeout_s = timeout_s
        self._armed = False
        # lastWindowClosed runs before aboutToQuit, including when backend
        # quit handlers were connected before run_event_loop was entered.
        app.lastWindowClosed.connect(self.arm)
        app.aboutToQuit.connect(self.arm)

    def watch_window(self, window: QObject) -> None:
        if self._window is window:
            return
        if self._window is not None:
            self._window.removeEventFilter(self)
        self._window = window
        window.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._window and event.type() == QEvent.Type.Close:
            # Check after QML onClosing has accepted or rejected the event.
            # A primary close must also quit when a tool window remains open.
            QTimer.singleShot(0, self._finish_window_close)
        return False

    def _finish_window_close(self) -> None:
        from shiboken6 import isValid

        window = self._window
        if window is not None and isValid(window) and window.isVisible():
            return
        self.arm()
        self._app.quit()

    def arm(self) -> None:
        if self._armed:
            return
        self._armed = True
        # Do not cancel when app.exec returns: non-daemon executor workers
        # can otherwise retain the process during Python's shutdown joins.
        threading.Thread(
            target=self._enforce_deadline,
            name="gg-shutdown-watchdog",
            daemon=True,
        ).start()

    def _enforce_deadline(self) -> None:
        threading.Event().wait(self._timeout_s)
        try:
            os.write(2, b"GG desktop shutdown timed out; exiting this process.\n")
        except OSError:
            pass
        os._exit(SHUTDOWN_TIMEOUT_EXIT_CODE)


def install_shutdown_guard(
    app: QApplication,
    window: QObject | None = None,
    *,
    timeout_s: float = SHUTDOWN_TIMEOUT_S,
) -> DesktopShutdownGuard:
    guard = getattr(app, "_gg_shutdown_guard", None)
    if guard is None:
        guard = DesktopShutdownGuard(app, timeout_s)
        app._gg_shutdown_guard = guard  # type: ignore[attr-defined]
    if window is not None:
        guard.watch_window(window)
    return guard


class FirstFrameBootstrap(QObject):
    """Import backend code only after the integrated loading screen paints."""
    _root = MainRootReference()


    def __init__(
        self,
        root: QObject,
        app: QApplication,
        engine: QQmlApplicationEngine,
    ) -> None:
        super().__init__(app)
        self._root = root
        self._app = app
        self._engine = engine
        self._frame_swapped = None
        self._started = False
        self._closed = False
        self._failure_reason: str | None = None
        self._clock_started: float | None = None
        self._clock = QTimer(self)
        self._clock.setInterval(100)
        self._clock.timeout.connect(self._update_elapsed)
        root.installEventFilter(self)
        root.destroyed.connect(self._root_destroyed)
        app.aboutToQuit.connect(self._cancel)
        for name in ("startupFailedChanged", "startupReadyChanged", "shellLoadingChanged"):
            signal = getattr(root, name, None)
            if signal is not None:
                signal.connect(self._update_elapsed)
        # Connect before importing services with aboutToQuit cleanup slots.
        install_shutdown_guard(app, root)

    def start(self, *, failure_reason: str | None = None) -> None:
        self._failure_reason = failure_reason
        self._clock_started = time.monotonic()
        self._clock.start()
        self._update_elapsed()
        frame_swapped = getattr(self._root, "frameSwapped", None)
        if frame_swapped is None:
            self._show_failure(failure_reason or "Qt did not expose the desktop render signal")
        else:
            try:
                frame_swapped.connect(
                    self._on_first_frame,
                    Qt.ConnectionType.QueuedConnection,
                )
                self._frame_swapped = frame_swapped
            except (AttributeError, TypeError, RuntimeError) as exc:
                self._show_failure(
                    failure_reason or "Could not connect the desktop render signal: " + str(exc)
                )

        self._root.showMaximized()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._root and event.type() == QEvent.Type.Close:
            QTimer.singleShot(0, self._stop_after_close)
        return False

    def _stop_after_close(self) -> None:
        from shiboken6 import isValid

        if self._root is None or not isValid(self._root) or not self._root.isVisible():
            self._cancel()

    def _cancel(self) -> None:
        self._closed = True
        self._clock.stop()

    def _root_destroyed(self) -> None:
        self._root = None
        self._frame_swapped = None
        self._cancel()

    def _update_elapsed(self) -> None:
        from shiboken6 import isValid

        if self._closed or self._root is None or not isValid(self._root):
            self._clock.stop()
            return
        if self._clock_started is None or not self._clock.isActive():
            return
        self._root.setProperty("startupElapsedSeconds", max(0.0, time.monotonic() - self._clock_started))
        if self._root.property("startupFailed") or (
            self._root.property("startupReady") and not self._root.property("shellLoading")
        ):
            self._clock.stop()

    def _on_first_frame(self) -> None:
        if self._started or self._closed:
            return
        self._started = True
        if self._frame_swapped is not None:
            try:
                self._frame_swapped.disconnect(self._on_first_frame)
            except (AttributeError, TypeError, RuntimeError):
                pass
            self._frame_swapped = None
        if self._failure_reason:
            self._show_failure(self._failure_reason)
            return
        QTimer.singleShot(0, self._load_backend)

    def _load_backend(self) -> None:
        from shiboken6 import isValid

        if (self._closed or self._root is None or not isValid(self._root)
                or self._root.property("startupFailed")):
            return
        try:
            check_backend_files()
            project_path = str(PROJECT)
            if project_path not in sys.path:
                sys.path.insert(0, project_path)
            import main as desktop_main

            desktop_main.initialize_loaded_window(self._root, self._app)
        except Exception as exc:
            self._show_failure(type(exc).__name__ + ": " + str(exc))

    def _show_failure(self, reason: str) -> None:
        from shiboken6 import isValid

        self._started = True
        if self._closed or self._root is None or not isValid(self._root):
            return
        self._root.setProperty("startupFailed", True)
        self._root.setProperty("startupReady", False)
        self._root.setProperty("startupStepBusy", False)
        self._root.setProperty("shellLoadLabel", "STARTUP FAILED")
        self._root.setProperty("shellLoadCurrent", reason)
        self._root.setProperty("shellLoading", True)
        append_log = getattr(self._root, "appendShellLog", None)
        if callable(append_log):
            append_log("startup · " + reason)
        print("GG AI Desktop startup failed: " + reason, file=sys.stderr)


def run_event_loop(app: QApplication, engine: QQmlApplicationEngine) -> int:
    """Release QML while its Python bridges and native libraries still exist."""
    from shiboken6 import delete, isValid

    roots = engine.rootObjects()
    install_shutdown_guard(app, roots[0] if roots else None)
    try:
        return app.exec()
    finally:
        if isValid(engine):
            delete(engine)


def launch(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    QGuiApplication.setDesktopFileName("org.goldgoblins.gg-ai-desktop")
    QGuiApplication.setApplicationName("GG AI Desktop")
    QGuiApplication.setApplicationDisplayName("GG AI Desktop")

    browser_error = None
    try:
        from backend.native_webview import initialize_native_webview
        initialize_native_webview()
    except Exception as exc:
        # Registration must precede QApplication. Preserve its error until the
        # existing loading window can show it, without importing the backend.
        browser_error = "Browser initialization failed: " + type(exc).__name__ + ": " + str(exc)
    app = QApplication(arguments)
    if os.name == "nt":
        fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
        for name in ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"):
            if (fonts / name).is_file():
                QFontDatabase.addApplicationFont(str(fonts / name))
        QFont.insertSubstitution("monospace", "Consolas")
    desk_font = QFont("Consolas" if os.name == "nt" else "monospace")
    desk_font.setStyleHint(QFont.StyleHint.Monospace)
    app.setFont(desk_font)

    engine = QQmlApplicationEngine()
    install_qml_patch_context(engine)
    engine.load(QUrl.fromLocalFile(str(QML_PATH)))
    roots = engine.rootObjects()
    if not roots:
        print(
            "GG AI Desktop startup failed: Main.qml did not create a window",
            file=sys.stderr,
        )
        return 2

    root = roots[0]
    app._gg_qml_engine = engine  # type: ignore[attr-defined]
    from backend.qml_root_reference import install_main_root_reference

    install_main_root_reference(app, engine, root)
    bootstrap = FirstFrameBootstrap(root, app, engine)
    app._gg_startup_bootstrap = bootstrap  # type: ignore[attr-defined]
    bootstrap.start(failure_reason=browser_error)
    return run_event_loop(app, engine)


if __name__ == "__main__":
    raise SystemExit(launch())
