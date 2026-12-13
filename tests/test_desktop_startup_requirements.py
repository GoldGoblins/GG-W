"""Missing desktop prerequisites and demand-driven heavy runtimes."""
from __future__ import annotations

import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


class DesktopStartupRequirementsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-startup-requirements-"))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "GG_DATA_HOME": str(cls.budget.path / "data"),
            "GG_USER_HOME": str(cls.budget.path / "user"),
            "GG_DESKTOP_STATE_ROOT": str(cls.budget.path / "state"),
            "GG_DESKTOP_DATA_ROOT": str(cls.budget.path / "desktop-data"),
        }))
        from backend import resident_chat_qt, resident_chat_runner
        cls.qt, cls.runner = resident_chat_qt, resident_chat_runner
        cls.tree = ast.parse((PROJECT / "main.py").read_text(encoding="utf-8"))
        cls.config = json.loads((PROJECT / "config/workbench-v1.2.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.directory = self.budget.path / self._testMethodName
        self.directory.mkdir()

    def tearDown(self):
        self.budget.check_budget()

    def load_config_function(self):
        node = next(node for node in self.tree.body if isinstance(node, ast.FunctionDef) and node.name == "load_config")
        namespace = {"CONFIG_PATH": self.directory / "config.json", "PROJECT": self.directory,
                     "REPO_ROOT": self.directory, "json": json, "desktop_relative_path": lambda value: value}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(PROJECT / "main.py"), "exec"), namespace)
        return namespace["load_config"], namespace["CONFIG_PATH"]

    def test_missing_configuration_and_schema_have_distinct_actionable_messages(self):
        load, path = self.load_config_function()
        with self.assertRaisesRegex(RuntimeError, "Startkonfiguration saknas"):
            load()
        value = dict(self.config)
        del value["schema"]
        path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Schema saknas"):
            load()
        value["schema"] = "synthetic.unsupported.schema"
        path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "schema stöds inte"):
            load()

    def test_invalid_json_shape_section_and_unreadable_config_are_explained(self):
        load, path = self.load_config_function()
        for text, message in (("{", "JSON är ogiltig"), ("[]", "JSON-objekt"),
                              (json.dumps(dict(self.config, safety=None)), "giltigt avsnitt: safety")):
            with self.subTest(message=message):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, message):
                    load()
        with patch.object(Path, "read_text", side_effect=PermissionError("private fixture contents")):
            with self.assertRaises(RuntimeError) as caught:
                load()
        self.assertIn("läsbehörighet", str(caught.exception))
        self.assertNotIn("private fixture contents", str(caught.exception))

    def test_valid_installed_config_keeps_existing_values_and_relocation(self):
        load, path = self.load_config_function()
        path.write_text(json.dumps(self.config), encoding="utf-8")
        value = load()
        self.assertEqual(value["schema"], self.config["schema"])
        self.assertEqual(value["integrations"], self.config["integrations"])
        self.assertEqual(value["control_plane"]["bootstrap_target"], "main.py")

    def test_local_model_and_runtime_get_separate_messages_without_loading_or_executing(self):
        model, runtime = self.directory / "model.gguf", self.directory / "podman"
        with patch.object(self.runner, "MODEL_PATH", model), patch.object(self.runner, "PODMAN", str(runtime)), \
             patch.object(self.runner, "_sha256_path", side_effect=AssertionError("model hash at startup")), \
             patch.object(self.runner, "_run_text", side_effect=AssertionError("runtime execution at startup")):
            self.assertIn("modellfilen saknas", self.runner.local_startup_problem())
            model.write_bytes(b"public synthetic presence fixture, not a model")
            self.assertIn("Podman saknas", self.runner.local_startup_problem())
            runtime.write_text("public synthetic executable-presence fixture", encoding="utf-8")
            with patch.object(self.runner.os, "access", return_value=True):
                self.assertEqual(self.runner.local_startup_problem(), "")

    def test_local_stat_failure_has_a_readable_message_without_private_values(self):
        with patch.object(Path, "is_file", side_effect=OSError("private fixture path")):
            message = self.runner.local_startup_problem()
        self.assertIn("läsbehörigheten", message)
        self.assertNotIn("private fixture path", message)

    def transport(self, engine):
        transport = SimpleNamespace(_engine_target=lambda: engine, _busy=False,
            _root=SimpleNamespace(beginStreamingResponse=Mock()), _ensure_server=Mock())
        transport.startup_problem = MethodType(self.qt.ResidentChatTransport.startup_problem, transport)
        transport._surface_host = SimpleNamespace(startGptTui=Mock(return_value=True),
            startGrokTui=Mock(return_value=True), writeChatTerminal=Mock(return_value=True))
        transport._grok_worker = Mock(return_value=SimpleNamespace(submit=Mock(return_value=True)))
        return transport

    def test_native_engines_do_not_check_or_require_the_optional_local_model(self):
        with patch.object(self.qt, "local_startup_problem", side_effect=AssertionError("optional model check")):
            for engine in ("GPT_TUI", "FLOW_TUI", "GROK_TUI", "GROK_WORKER"):
                with self.subTest(engine=engine):
                    transport = self.transport(engine)
                    self.assertEqual(transport.startup_problem(), "")
                    self.assertTrue(self.qt.ResidentChatTransport.submit(transport,
                        {"prompt": "public synthetic prompt"}, "@current", "fixture", {}))
                    transport._ensure_server.assert_not_called()

    def test_missing_selected_local_model_stops_before_streaming_or_process_start(self):
        transport = self.transport("LOCAL_QWEN")
        with patch.object(self.qt, "local_startup_problem", return_value="LOCAL QWEN: modellfilen saknas"):
            with self.assertRaisesRegex(self.qt.ResidentChatQtError, "modellfilen saknas"):
                self.qt.ResidentChatTransport.submit(transport, {"prompt": "public synthetic prompt"}, "@current", "fixture", {})
        transport._root.beginStreamingResponse.assert_not_called()
        transport._ensure_server.assert_not_called()

    def test_startup_local_warning_uses_existing_diagnostics_and_keeps_desktop_available(self):
        chat = next(item for item in self.tree.body if isinstance(item, ast.ClassDef) and item.name == "ChatBridge")
        node = next(item for item in chat.body if isinstance(item, ast.FunctionDef)
                    and item.name == "initialize_startup_resident_chat")
        for message in ("", "LOCAL QWEN: modellfilen saknas"):
            with self.subTest(message=message):
                resident = SimpleNamespace(_surface_host=None, startup_problem=lambda: message)
                namespace = {"ResidentChatTransport": Mock(return_value=resident)}
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(PROJECT / "main.py"), "exec"), namespace)
                bridge = SimpleNamespace(_root=SimpleNamespace(appendShellLog=Mock()),
                                         _set_bridge_activity=Mock(), _append=Mock())
                namespace["initialize_startup_resident_chat"](bridge)
                if message:
                    self.assertEqual(bridge._append.call_args.args[2], message)
                    bridge._root.appendShellLog.assert_called_once()
                else:
                    bridge._append.assert_not_called()
                bridge._set_bridge_activity.assert_not_called()

    def test_normal_code_workspace_creates_no_browser_or_editor_process(self):
        code = r'''
from pathlib import Path
import json, sys
import psutil
from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtWidgets import QApplication
app=QApplication([])
class Host(QObject):
    calls=0
    @Slot(result=bool)
    def ensureWebEngine(self):
        self.calls+=1
        return False
host=Host()
engine=QQmlEngine()
engine.rootContext().setContextProperty('fixtureHost',host)
component=QQmlComponent(engine)
project=Path.cwd()
source=('import QtQuick\nimport '+json.dumps((project/'qml/components').as_uri())+'\n'
        'Window {width:1000;height:700;visible:true;property var surfaceHost:fixtureHost;'
        'WorkspaceSurface {objectName:"fixtureWorkspace";anchors.fill:parent} }')
before={p.pid for p in psutil.Process().children(recursive=True)}
component.setData(source.encode(),QUrl.fromLocalFile(str(project/'qml/startup-lazy-fixture.qml')))
assert component.isReady(),[item.toString() for item in component.errors()]
window=component.create()
assert window is not None
try:
    app.processEvents()
    workspace=window.findChild(QQuickItem,'fixtureWorkspace')
    assert workspace.property('hostKind')=='CODE'
    editor=workspace.findChild(QQuickItem,'workspaceCodeEditor')
    assert editor is not None,'native QML editor missing'
    editor.setProperty('text','public owned scratch buffer')
    workspace.setHostKind('CODE')
    app.processEvents()
    assert editor.property('text')=='public owned scratch buffer'
    assert host.calls==0,'browser initialized during CODE startup'
    assert 'PySide6.QtWebEngineQuick' not in sys.modules,'browser module loaded eagerly'
    assert {p.pid for p in psutil.Process().children(recursive=True)}==before,'heavy process started'
    print('LAZY_CODE_STARTUP=PASS')
finally:
    window.close()
    window.deleteLater()
    app.processEvents()
'''
        environment = {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "QT_QUICK_CONTROLS_STYLE": "Basic",
            "QML_DISABLE_DISK_CACHE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONFAULTHANDLER": "1",
            "TEMP": str(self.directory), "TMP": str(self.directory),
        }
        rc, stdout, stderr, trigger = run_bounded([sys.executable, "-X", "utf8", "-B", "-X", "faulthandler", "-c", code],
            cwd=PROJECT, env=environment, timeout=30, max_output_bytes=16384)
        detail = stdout.decode("utf-8", "replace") + stderr.decode("utf-8", "replace")
        self.assertEqual(trigger, "NONE", detail)
        self.assertEqual(rc, 0, detail)
        self.assertIn("LAZY_CODE_STARTUP=PASS", detail)


if __name__ == "__main__":
    unittest.main()
