"""First-frame ordering, failure state and the bootstrap's monotonic clock."""
from __future__ import annotations

import ast
from contextlib import ExitStack, redirect_stderr
import io
import os
from pathlib import Path
import sys
import tempfile
from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


class StartupBootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-bootstrap-"))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
        }))
        from PySide6.QtWidgets import QApplication
        import startup
        cls.startup = startup
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine

        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(b'''import QtQuick
Window {
    width: 240; height: 180
    property bool startupFailed: false
    property bool startupReady: false
    property bool shellLoading: true
    property bool startupStepBusy: false
    property real startupElapsedSeconds: 0
    property string shellLoadLabel: "STARTING"
    property string shellLoadCurrent: "modules"
    property string shellLoadLog: ""
    property int startupStepNumber: 0
    property int startupStepCount: 0
    function appendShellLog(line) { shellLoadLog += line + "\\n" }
}''', QUrl.fromLocalFile(str(self.budget.path / "bootstrap-fixture.qml")))
        self.assertTrue(self.component.isReady(), [row.toString() for row in self.component.errors()])
        self.root = self.component.create()
        self.assertIsNotNone(self.root)
        with patch.object(self.startup, "install_shutdown_guard"):
            self.bootstrap = self.startup.FirstFrameBootstrap(self.root, self.app, self.engine)
        # No real backend or native chat may start in these fixtures.
        self.bootstrap._load_backend = Mock()

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        from shiboken6 import isValid

        if isValid(self.root):
            self.root.close()
            self.root.deleteLater()
        self.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.bootstrap.deleteLater()
        self.app.processEvents()
        self.budget.check_budget()

    def test_elapsed_crosses_phases_and_stops_only_after_shell_ready(self):
        now = [100.0]
        with patch.object(self.startup.time, "monotonic", side_effect=lambda: now[0]):
            self.bootstrap.start()
            self.bootstrap._load_backend.assert_not_called()
            now[0] = 101.25
            self.root.setProperty("shellLoadCurrent", "services")
            self.bootstrap._update_elapsed()
            self.assertEqual(self.root.property("startupElapsedSeconds"), 1.25)
            self.root.setProperty("startupReady", True)
            self.assertTrue(self.bootstrap._clock.isActive())
            now[0] = 102.5
            self.root.setProperty("shellLoading", False)
            self.assertFalse(self.bootstrap._clock.isActive())
            now[0] = 110
            self.bootstrap._update_elapsed()
            self.assertEqual(self.root.property("startupElapsedSeconds"), 2.5)

    def test_failure_time_stays_frozen_and_no_late_first_frame_starts_backend(self):
        now = [20.0]
        with patch.object(self.startup.time, "monotonic", side_effect=lambda: now[0]):
            self.bootstrap.start()
            now[0] = 23.5
            with redirect_stderr(io.StringIO()):
                self.bootstrap._show_failure("Fixture startup failure")
            self.assertEqual(self.root.property("startupElapsedSeconds"), 3.5)
            self.assertTrue(self.root.property("startupFailed"))
            self.assertFalse(self.root.property("startupReady"))
            self.assertTrue(self.root.property("shellLoading"))
            now[0] = 80
            self.bootstrap._update_elapsed()
            self.bootstrap._on_first_frame()
            self.app.processEvents()
            self.assertEqual(self.root.property("startupElapsedSeconds"), 3.5)
            self.bootstrap._load_backend.assert_not_called()

    def test_missing_render_signal_still_shows_the_existing_failure_window(self):
        with patch.object(self.root, "frameSwapped", None), redirect_stderr(io.StringIO()):
            self.bootstrap.start()
        self.assertTrue(self.root.isVisible())
        self.assertTrue(self.root.property("startupFailed"))
        self.assertIn("render signal", self.root.property("shellLoadCurrent"))
        self.assertFalse(self.bootstrap._clock.isActive())
        self.bootstrap._load_backend.assert_not_called()

    def test_close_and_deleted_root_stop_clock_and_cancel_queued_backend(self):
        from PySide6.QtCore import QCoreApplication, QEvent

        self.bootstrap.start()
        self.root.close()
        self.bootstrap._stop_after_close()
        self.assertFalse(self.bootstrap._clock.isActive())
        self.startup.FirstFrameBootstrap._load_backend(self.bootstrap)
        self.bootstrap._load_backend.assert_not_called()
        self.app.processEvents()
        self.root.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertIsNone(self.bootstrap._root)
        self.bootstrap._update_elapsed()

    def test_backend_import_and_callback_failures_use_existing_visible_failure_state(self):
        import builtins

        for mode in ("import", "callback"):
            with self.subTest(mode=mode):
                self.root.setProperty("startupFailed", False)
                self.root.setProperty("startupReady", False)
                self.bootstrap._started = False
                self.bootstrap._closed = False
                self.bootstrap.start()
                self.bootstrap._load_backend.reset_mock()
                with patch.object(self.startup.QTimer, "singleShot") as queued:
                    self.bootstrap._on_first_frame()
                queued.assert_called_once_with(0, self.bootstrap._load_backend)
                self.bootstrap._load_backend.assert_not_called()
                initializer = Mock(side_effect=ValueError("Fixture callback rejected"))
                importer = builtins.__import__

                def importing(name, *args, **kwargs):
                    if name == "main" and mode == "import":
                        raise ImportError("Fixture backend missing")
                    return importer(name, *args, **kwargs)

                with patch.dict(sys.modules, {"main": SimpleNamespace(initialize_loaded_window=initializer)}), \
                     patch("builtins.__import__", side_effect=importing), redirect_stderr(io.StringIO()):
                    self.startup.FirstFrameBootstrap._load_backend(self.bootstrap)
                self.assertTrue(self.root.property("startupFailed"))
                self.assertTrue(self.root.property("shellLoading"))
                self.assertFalse(self.root.property("startupReady"))
                expected = "ImportError: Fixture backend missing" if mode == "import" else "ValueError: Fixture callback rejected"
                self.assertEqual(self.root.property("shellLoadCurrent"), expected)

    def test_missing_schema_and_tool_have_own_messages_before_backend_import(self):
        prerequisite_root = self.budget.path / "prerequisite-fixture"
        prerequisite_root.mkdir()
        contracts = ("local_ai_contract.py", "safe_tool_contract.py", "control_plane_contract.py",
                     "write_contract.py", "autonomy_contract.py")
        initialize = Mock(side_effect=AssertionError("backend imported before prerequisite check"))
        with patch.object(self.startup, "PROJECT", prerequisite_root), \
             patch.dict(sys.modules, {"main": SimpleNamespace(initialize_loaded_window=initialize)}):
            for kind in ("Schema/kontrakt", "Verktyg"):
                with self.subTest(kind=kind), redirect_stderr(io.StringIO()):
                    self.root.setProperty("startupFailed", False)
                    self.bootstrap._started = False
                    self.bootstrap.start()
                    self.startup.FirstFrameBootstrap._load_backend(self.bootstrap)
                    self.assertTrue(self.root.property("startupFailed"))
                    self.assertFalse(self.root.property("startupReady"))
                    self.assertIn(kind + " saknas", self.root.property("shellLoadCurrent"))
                    initialize.assert_not_called()
                    if kind == "Schema/kontrakt":
                        (prerequisite_root / "backend").mkdir()
                        for filename in contracts:
                            (prerequisite_root / "backend" / filename).write_text("# public prerequisite fixture\n", encoding="utf-8")

    def test_browser_registration_failure_is_shown_after_first_frame_without_backend(self):
        order = []
        native = SimpleNamespace(initialize_native_webview=Mock(side_effect=RuntimeError("Fixture browser registration failed")))
        fake_context = SimpleNamespace(setContextProperty=Mock(
            side_effect=lambda name, value: order.append("patch:" + name)))
        fake_engine = SimpleNamespace(
            load=Mock(side_effect=lambda url: order.append("qml-load")),
            rootContext=lambda: fake_context, rootObjects=lambda: [self.root])
        real_bootstrap = self.startup.FirstFrameBootstrap
        held = []

        def bootstrap(root, app, engine):
            with patch.object(self.startup, "install_shutdown_guard"):
                value = real_bootstrap(root, app, engine)
            value._load_backend = Mock()
            held.append(value)
            return value

        def application(arguments):
            native.initialize_native_webview.assert_called_once()
            order.append("application")
            return self.app

        def event_loop(app, engine):
            value = held[0]
            self.assertTrue(self.root.isVisible())
            self.assertFalse(self.root.property("startupFailed"))
            value._on_first_frame()
            self.assertTrue(self.root.property("startupFailed"))
            self.assertIn("Fixture browser registration failed", self.root.property("shellLoadCurrent"))
            value._load_backend.assert_not_called()
            value._cancel()
            value.deleteLater()
            return 0

        with patch("backend.qml_root_reference.install_main_root_reference"), \
             patch.dict(sys.modules, {"backend.native_webview": native}), \
             patch.object(self.startup, "QApplication", side_effect=application), \
             patch.object(self.startup, "QQmlApplicationEngine", return_value=fake_engine), \
             patch.object(self.startup, "FirstFrameBootstrap", side_effect=bootstrap), \
             patch.object(self.startup, "run_event_loop", side_effect=event_loop), redirect_stderr(io.StringIO()):
            self.assertEqual(self.startup.launch(["startup.py"]), 0)
        self.assertEqual(order, ["application", "patch:loadedAppPatchNumber",
                                 "patch:loadedAppPatchSummary", "qml-load"])

    def test_coordinator_surfaces_ledger_init_error_and_rejects_queued_readiness(self):
        from PySide6.QtCore import QObject, Slot

        tree = ast.parse((PROJECT / "main.py").read_text(encoding="utf-8"))
        node = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                    and node.name == "DesktopStartupCoordinator")
        from backend.qml_root_reference import MainRootReference

        namespace = {"QObject": QObject, "Slot": Slot, "QTimer": Mock(), "time": self.startup.time,
                     "MainRootReference": MainRootReference}
        module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(PROJECT / "main.py"), "exec"), namespace)
        coordinator = namespace["DesktopStartupCoordinator"](self.root, self.app)
        self.addCleanup(coordinator.deleteLater)
        chat = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == "ChatBridge")
        initializer = next(item for item in chat.body if isinstance(item, ast.FunctionDef)
                           and item.name == "initialize_startup_task_state")
        namespace.update({
            "STATE_ROOT": self.budget.path / "state",
            "private_runtime_root": lambda: self.budget.path / "runtime",
            "control_contract": SimpleNamespace(TaskLedger=Mock(side_effect=OSError("Fixture journal unavailable"))),
        })
        exec(compile(ast.fix_missing_locations(ast.Module(body=[initializer], type_ignores=[])),
                     str(PROJECT / "main.py"), "exec"), namespace)
        bridge = SimpleNamespace(_ledger_error="", _task_ledger=None)
        bridge.initialize_startup_task_state = MethodType(namespace["initialize_startup_task_state"], bridge)
        coordinator._chat_bridge = bridge
        coordinator._startup_steps = [("Journal", coordinator._initialize_task_state)]
        coordinator._perform_startup_step(0, "Journal", coordinator._initialize_task_state)
        self.assertTrue(self.root.property("startupFailed"))
        self.assertIn("Fixture journal unavailable", self.root.property("shellLoadCurrent"))
        self.assertFalse(self.root.property("startupReady"))
        self.assertFalse(self.root.property("startupStepBusy"))
        rejected = Mock()
        coordinator._perform_startup_step(0, "Late callback", rejected)
        coordinator._run_startup_step()
        coordinator._wait_for_workspace()
        coordinator._initialize_bridges()
        coordinator._mark_startup_ready()
        rejected.assert_not_called()
        namespace["QTimer"].singleShot.assert_not_called()
        self.assertFalse(self.root.property("startupReady"))


if __name__ == "__main__":
    unittest.main()
