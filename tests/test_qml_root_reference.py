"""Offscreen real-Qt lifetime injection, identity fences and command guards.

Wrapper invalidation is deliberate failure injection, not an explanation of a
production incident. These fixtures never start the application or use providers.
"""
from __future__ import annotations

import ast
from contextlib import ExitStack
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(os.environ.get("GG_ROOT_REFERENCE_SOURCE_ROOT", Path(__file__).resolve().parents[1]))


class MainRootReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-main-root-"))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QML_DISABLE_DISK_CACHE": "1", "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
        }))
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.engines = []
        self.old_engine = getattr(self.app, "_gg_qml_engine", None)
        self.old_anchor = getattr(self.app, "_gg_main_root_anchor", None)
        self.app._gg_main_root_anchor = None

    def tearDown(self):
        from shiboken6 import delete, isValid
        for engine in self.engines:
            if isValid(engine):
                delete(engine)
        anchor = getattr(self.app, "_gg_main_root_anchor", None)
        if anchor is not None and isValid(anchor):
            delete(anchor)
        self.app._gg_qml_engine = self.old_engine
        self.app._gg_main_root_anchor = self.old_anchor
        self.budget.check_budget()

    def fixture(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlApplicationEngine
        from backend.qml_root_reference import MainRootReference, install_main_root_reference
        engine = QQmlApplicationEngine()
        self.engines.append(engine)
        engine.loadData(b'import QtQuick\nWindow { width:240;height:180;visible:false;property int count:0;function effect(){count++} }', QUrl())
        root = engine.rootObjects()[0]
        self.app._gg_qml_engine = engine
        anchor = install_main_root_reference(self.app, engine, root)
        class Holder:
            _root = MainRootReference()
        holders = [Holder() for _ in range(3)]
        for holder in holders:
            holder._root = root
        return engine, root, anchor, holders

    def test_wrapper_refresh_preserves_original_cpp_object_and_shared_consumers(self):
        from shiboken6 import getCppPointer, invalidate, isValid
        engine, root, anchor, holders = self.fixture()
        identity = getCppPointer(root)[0]
        root.effect()
        invalidate(root)
        self.assertFalse(isValid(root))
        self.assertFalse(anchor._root_revoked)
        recovered = holders[0]._root
        self.assertTrue(isValid(recovered))
        self.assertIsNot(recovered, root)
        self.assertEqual(getCppPointer(recovered)[0], identity)
        self.assertEqual(anchor._status, "WRAPPER_REFRESHED")
        self.assertEqual(recovered.property("count"), 1)
        self.assertTrue(all(holder._root is recovered for holder in holders))
        self.assertEqual(recovered.property("count"), 1, "reference resolution replayed an effect")
        recovered.effect()
        self.assertEqual(recovered.property("count"), 2)
        self.assertIs(engine.rootObjects()[0], recovered)

    def test_original_destroyed_fence_rejects_new_root_and_simulated_same_address_aba(self):
        from PySide6.QtCore import QUrl
        from shiboken6 import delete, getCppPointer, isValid
        from backend.qml_root_reference import main_root_failure_status
        engine, root, anchor, holders = self.fixture()
        delete(root)
        self.assertTrue(anchor._root_revoked)
        engine.loadData(b'import QtQuick\nWindow { width:100;height:100;visible:false }', QUrl())
        replacement = engine.rootObjects()[0]
        self.assertTrue(isValid(replacement))
        # Deterministic ABA fault injection: even equality evidence forged to
        # match the replacement cannot override the original destroyed event.
        anchor._root_identity = getCppPointer(replacement)[0]
        self.assertIs(holders[0]._root, root)
        self.assertFalse(isValid(holders[0]._root))
        self.assertEqual(main_root_failure_status(root), "ORIGINAL_DESTROYED")
        self.assertIsNot(holders[0]._root, replacement)

    def test_invalidation_does_not_hide_later_real_cpp_destruction(self):
        from shiboken6 import delete, invalidate, isValid
        engine, root, anchor, holders = self.fixture()
        invalidate(root)
        refreshed = holders[0]._root
        delete(refreshed)
        self.assertTrue(anchor._root_revoked)
        self.assertFalse(isValid(holders[1]._root))
        self.assertIs(holders[1]._root, refreshed)
        self.assertFalse(engine.rootObjects())

    def test_foreign_engine_and_missing_original_are_never_adopted(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlApplicationEngine
        from shiboken6 import invalidate, isValid
        engine, root, anchor, holders = self.fixture()
        foreign_engine = QQmlApplicationEngine()
        self.engines.append(foreign_engine)
        foreign_engine.loadData(b'import QtQuick\nWindow { width:80;height:80;visible:false }', QUrl())
        foreign = foreign_engine.rootObjects()[0]
        invalidate(root)
        self.app._gg_qml_engine = foreign_engine
        self.assertIs(holders[0]._root, root)
        self.assertEqual(anchor._status, "ENGINE_CHANGED")
        self.app._gg_qml_engine = engine
        with patch.object(engine, "rootObjects", return_value=[foreign]):
            self.assertIs(holders[0]._root, root)
            self.assertEqual(anchor._status, "ORIGINAL_MISSING")
        self.assertFalse(isValid(root))
        self.assertTrue(isValid(holders[0]._root))

    def test_deleted_engine_unavailable_observation_and_wrong_thread_fail_closed(self):
        from shiboken6 import delete, invalidate
        engine, root, anchor, holders = self.fixture()
        invalidate(root)
        with patch.object(engine, "rootObjects", side_effect=RuntimeError("private fixture value")):
            self.assertIs(holders[0]._root, root)
            self.assertEqual(anchor._status, "OBSERVATION_UNAVAILABLE")
        result = []
        worker = threading.Thread(target=lambda: result.append(holders[0]._root))
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result, [root])
        self.assertEqual(anchor._status, "WRONG_THREAD")
        delete(engine)
        self.assertIs(holders[0]._root, root)
        self.assertIn(anchor._status, {"ENGINE_DESTROYED", "ORIGINAL_DESTROYED"})

    def test_plain_same_window_items_and_foreign_windows_keep_original_references(self):
        from PySide6.QtQuick import QQuickItem, QQuickWindow
        from shiboken6 import delete
        from backend.qml_root_reference import MainRootReference
        engine, root, anchor, holders = self.fixture()
        class Holder:
            _root = MainRootReference()
        item = QQuickItem(root.contentItem())
        foreign = QQuickWindow()
        try:
            holder = Holder()
            for value in (None, item, foreign, SimpleNamespace()):
                holder._root = value
                self.assertIs(holder._root, value)
                self.assertIsNone(holder._root_main_reference[1])
        finally:
            delete(foreign)

    def test_anchor_cannot_be_recaptured_for_a_new_target(self):
        from PySide6.QtQuick import QQuickWindow
        from shiboken6 import delete
        from backend.qml_root_reference import install_main_root_reference
        engine, root, anchor, holders = self.fixture()
        self.assertIs(install_main_root_reference(self.app, engine, root), anchor)
        foreign = QQuickWindow()
        try:
            with self.assertRaisesRegex(RuntimeError, "MAIN_ROOT_BINDING_ALREADY_CAPTURED"):
                install_main_root_reference(self.app, engine, foreign)
        finally:
            delete(foreign)

    def production_host(self):
        from backend.qml_root_reference import MainRootReference
        from PySide6.QtQuick import QQuickItem
        source = ast.parse((PROJECT / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
        cls = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == "ChatSurfaceHost")
        methods = {"_desk_binding_category", "_desk_check_binding", "_desk_engine_health", "_desk_failure_fields"}
        definition = ast.parse("class Host:\n    _qml_root = MainRootReference()\n").body[0]
        definition.body += [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in methods]
        scope = {"MainRootReference": MainRootReference}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])), "<candidate guard>", "exec"), scope)
        host = scope["Host"]()
        # This fixture exercises the ordinary main-root guard, without a bound popup.
        host._desk_popup_bound_scope = lambda: None
        host._desk_rejection_text = lambda stage, category: "DESKTOP_GUARD:" + stage + ":" + category
        return host

    def test_existing_guard_heals_only_proven_wrapper_and_reports_fixed_lifetime_reason(self):
        from shiboken6 import delete, invalidate
        engine, root, anchor, holders = self.fixture()
        host = self.production_host()
        host._qml_root = root
        self.assertEqual(host._desk_binding_category(), "")
        invalidate(root)
        self.assertEqual(host._desk_binding_category(), "")
        self.assertIs(host._qml_root, holders[0]._root)
        delete(host._qml_root)
        self.assertEqual(host._desk_binding_category(), "ROOT_DELETED:ORIGINAL_DESTROYED")
        fields = host._desk_failure_fields(RuntimeError("private fixture value"), "COMMAND_START")
        self.assertEqual(fields, dict(reason_code="DESKTOP_BINDING_INVALID", text="DESKTOP_GUARD:BINDING:ROOT_DELETED:ORIGINAL_DESTROYED:ENGINE_ROOTS_EMPTY"))
        with self.assertRaises(RuntimeError):
            host._desk_check_binding()

    def test_all_retained_main_holders_use_one_descriptor_and_both_launchers_capture_early(self):
        checks = {
            "startup.py": {"FirstFrameBootstrap": "_root", "DesktopShutdownGuard": "_window"},
            "main.py": {"ChatBridge": "_root", "DesktopStartupCoordinator": "_root"},
            "backend/resident_chat_qt.py": {"ResidentChatTransport": "_root"},
            "backend/grok_worker_qt.py": {"GrokWorkerTransport": "_root"},
            "backend/chat_surface_host.py": {"ChatSurfaceHost": "_qml_root"},
            "backend/windows_webview.py": {"WindowsFilteredWebView": "_focus_window"},
        }
        for filename, classes in checks.items():
            tree = ast.parse((PROJECT / filename).read_text(encoding="utf-8"))
            for name, field in classes.items():
                cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
                self.assertTrue(any(isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == field for t in node.targets)
                    and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "MainRootReference" for node in cls.body), (filename, name))
        for filename, function, next_step in (("startup.py", "launch", "FirstFrameBootstrap("), ("main.py", "main", "initialize_loaded_window(")):
            text = (PROJECT / filename).read_text(encoding="utf-8")
            body = text[text.index("def " + function + "("):]
            self.assertLess(body.index("install_main_root_reference(app, engine, root)"), body.index(next_step))

    def test_webview_focus_filter_uses_only_proven_main_window_after_wrapper_loss(self):
        from PySide6.QtCore import QObject
        from PySide6.QtQuick import QQuickWindow
        from shiboken6 import delete, invalidate, isValid
        from backend.qml_root_reference import MainRootReference
        engine, root, anchor, holders = self.fixture()
        tree = ast.parse((PROJECT / "backend/windows_webview.py").read_text(encoding="utf-8"))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "WindowsFilteredWebView")
        definition = ast.parse("class Focus(QObject):\n    _focus_window = MainRootReference()\n").body[0]
        definition.body += [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_watch_focus"]
        scope = {"QObject": QObject, "MainRootReference": MainRootReference}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])), "<candidate focus>", "exec"), scope)
        view = scope["Focus"]()
        view._focus_window = root
        invalidate(root)
        view._watch_focus(holders[0]._root)
        self.assertTrue(isValid(view._focus_window))
        foreign = QQuickWindow()
        view._watch_focus(foreign)
        delete(foreign)
        view._watch_focus(None)
        self.assertIsNone(view._focus_window)
        delete(view)

    def test_shutdown_guard_observes_original_close_after_wrapper_refresh(self):
        from PySide6.QtCore import QObject, QEvent
        from PySide6.QtQuick import QQuickWindow
        from shiboken6 import delete, invalidate
        from backend.qml_root_reference import MainRootReference
        engine, root, anchor, holders = self.fixture()
        tree = ast.parse((PROJECT / "startup.py").read_text(encoding="utf-8"))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DesktopShutdownGuard")
        definition = ast.parse("class CloseGuard(QObject):\n    _window = MainRootReference()\n").body[0]
        definition.body += [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "eventFilter"]
        calls = []
        timer = SimpleNamespace(singleShot=lambda delay, callback: calls.append(callback))
        scope = {"QObject": QObject, "QEvent": QEvent, "QTimer": timer, "MainRootReference": MainRootReference}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])), "<candidate close>", "exec"), scope)
        guard = scope["CloseGuard"]()
        guard._window = root
        guard._finish_window_close = lambda: None
        foreign = QQuickWindow()
        try:
            invalidate(root)
            refreshed = holders[0]._root
            self.assertFalse(guard.eventFilter(foreign, QEvent(QEvent.Type.Close)))
            self.assertEqual(calls, [])
            self.assertFalse(guard.eventFilter(refreshed, QEvent(QEvent.Type.Close)))
            self.assertEqual(calls, [guard._finish_window_close])
        finally:
            delete(foreign)
            delete(guard)


if __name__ == "__main__":
    unittest.main()
