"""Real offscreen controller lifecycle and exact production getter, no desktop."""
from __future__ import annotations

import ast
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = (Path(os.environ["GG_FOCUS_PROJECT_ROOT"]) if os.environ.get("GG_FOCUS_PROJECT_ROOT")
        else next(parent for parent in Path(__file__).resolve().parents if (parent / "backend").is_dir()))
SOURCE = Path(os.environ.get("GG_FOCUS_SOURCE_ROOT", ROOT))

sys.path.insert(0, str(ROOT))
os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                  QT_QUICK_CONTROLS_STYLE="Basic", QML_DISABLE_DISK_CACHE="1")
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent, QWindow
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from shiboken6 import delete, getCppPointer
from backend.test_artifact_budget import ArtifactBudget

from backend import desktop_agent_input as helper


def expression(obj, source):
    value = QQmlExpression(qmlContext(obj), obj, source)
    result = value.evaluate()
    if value.hasError():
        raise AssertionError(value.error().toString())
    return result[0] if isinstance(result, tuple) else result


def inherited(obj, expected):
    meta = obj.metaObject()
    while meta is not None:
        if meta.className() == expected:
            return True
        meta = meta.superClass()
    return False


tree = ast.parse((SOURCE / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChatSurfaceHost")
definition = ast.parse("class Getter(QObject):\n pass\n").body[0]
definition.body = [n for n in owner.body if isinstance(n, ast.FunctionDef)
                  and n.name in {"desktopAgentInputActive", "_desk_send_key", "_desk_send_char", "_desk_send_click", "_desk_popup_bound_scope"}]
scope = {"QObject": QObject, "Slot": Slot, "os": os, "time": time}
exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])),
             "<production getter>", "exec"), scope)


class Standin(scope["Getter"]):
    workbenchPackageResultChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self._desk_job = None
        self._external_embed = None
        self.window = None
        self.calls = []

    def _desk_window(self):
        return self.window

    @Slot(str, str, result=str)
    def exportWorkbenchPackage(self, reference, destination):
        self.calls.append((reference, destination))
        return json.dumps({"schema": "gg.workbench.package-request.v1", "state": "PENDING",
                           "operation": "export", "generation": 1,
                           "destination": QUrl(destination).toLocalFile()})


class ActivationCounter(QObject):
    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.WindowActivate:
            self.count += 1
        return False


class BackgroundDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        assert cls.app.platformName() == "offscreen"

    def setUp(self):
        self.resources = contextlib.ExitStack()
        self.addCleanup(self.resources.close)
        scratch = self.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-bg-dialog020-"))
        self.budget = self.resources.enter_context(ArtifactBudget(Path(scratch), byte_cap=16 * 1024**2))
        self.engine = QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(x.toString() for x in rows))
        self.engine.loadData(b'''import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id: main; width:900;height:700;visible:true;title:"Owned background proof"
    property QtObject fixtureController: null
    TextField { objectName:"postedEnter";x:20;y:20;width:200;height:40
        Keys.onReleased: function(event) {
            if (event.key === Qt.Key_Return) {
                main.fixtureController.runAction("transfer.export"); event.accepted = true
            }
        }
    }
    Button {x:20;y:100;width:200;height:40;text:"Open owned folder"
        onClicked: main.fixtureController.runAction("transfer.export")}
}
''', QUrl("file:///owned-background-window.qml"))
        self.main = self.engine.rootObjects()[0]
        component = QQmlComponent(self.engine)
        component.setData((SOURCE / "qml/components/PackageTransferController.qml").read_bytes(),
                          QUrl.fromLocalFile(str(ROOT / "qml/components/PackageTransferController.qml")))
        self.assertFalse(component.isError(), [x.toString() for x in component.errors()])
        self.controller = component.create()
        self.controller.setParent(self.main)
        self.controller.setParentItem(self.main.contentItem())
        self.host = Standin()
        self.host.window = self.main
        self.controller.setProperty("surfaceHost", self.host)
        self.main.setProperty("fixtureController", self.controller)
        expression(self.controller, 'exportReference = {id:"package-' + "a" * 24
                   + '",source_revision:"' + "b" * 64 + '"}')
        self.manual = self.controller.findChild(QObject, "packageTransferFolderPicker")
        self.background = self.controller.findChild(QObject, "packageTransferBackgroundFolderPicker")
        for folder in (self.manual, self.background):
            folder.setProperty("currentFolder", QUrl.fromLocalFile(str(self.budget.path)))
        self.main.requestActivate()
        QTest.qWait(20)
        self.assertTrue(self.main.isActive())
        self.counter = ActivationCounter()
        self.app.installEventFilter(self.counter)

    def tearDown(self):
        self.app.removeEventFilter(self.counter)
        expression(self.controller, "resetScope()")
        delete(self.engine)
        QTest.qWait(5)
        self.budget.check_budget()
        self.assertEqual(self.warnings, [])

    def open(self, agent):
        self.host._desk_job = {"cmd": {"action": "CLICK"}} if agent else None
        self.assertIs(expression(self.controller, 'runAction("transfer.export")'), True)
        QTest.qWait(35)

    def topology(self):
        return {getCppPointer(w)[0] for w in self.app.topLevelWindows()}

    def test_exact_getter_validates_job_and_action_types(self):
        cases = [(None, False), ([], False), ({}, False), ({"cmd": []}, False),
                 ({"cmd": {"action": []}}, False), ({"cmd": {"action": "FIND"}}, False)]
        cases += [({"cmd": {"action": a}}, True) for a in ("CLICK", "TYPE", "KEY")]
        for job, expected in cases:
            self.host._desk_job = job
            self.assertIs(self.host.desktopAgentInputActive(), expected)
        self.assertGreaterEqual(self.host.metaObject().indexOfMethod("desktopAgentInputActive()"), 0)

    def test_agent_open_close_is_scene_only_and_captured(self):
        before = self.topology()
        self.assertEqual(len(before), 1)
        for _ in range(3):
            self.open(True)
            self.assertEqual(self.topology(), before)
            self.assertTrue(self.background.property("visible"))
            self.assertFalse(self.manual.property("visible"))
            self.assertIs(expression(self.controller, "picker.background"), True)
            self.host._desk_job = None
            self.assertIs(expression(self.controller, "picker.background"), True)
            implementations = [o for o in self.main.findChildren(QObject)
                               if inherited(o, "QQuickFolderDialogImpl")]
            self.assertEqual(len(implementations), 1)
            self.assertFalse(implementations[0].property("dim"))
            QMetaObject.invokeMethod(self.background, "reject")
            QTest.qWait(15)
            self.assertFalse(self.background.property("visible"))
            self.assertFalse(self.controller.property("busy"))
            self.assertEqual(self.topology(), before)
        self.assertEqual(self.counter.count, 0)
        self.assertTrue(self.main.isActive())
        self.assertEqual(self.host.calls, [])

    def test_posted_key_char_and_click_keep_origin_until_actual_delivery(self):
        before = self.topology()
        field = self.main.findChild(QQuickItem, "postedEnter")
        for action in ("key", "char", "click"):
            field.forceActiveFocus()
            self.host._desk_job = {"cmd": {"action": "KEY"}}
            if action == "key":
                self.host._desk_send_key("Enter")
            elif action == "char":
                self.host._desk_send_char("\n")
            else:
                self.host._desk_send_click(50, 120, "left")
            self.host._desk_job = None
            self.assertTrue(helper.input_pending(self.host))
            self.assertTrue(self.host.desktopAgentInputActive())
            QTest.qWait(30)
            self.assertTrue(self.background.property("visible"), action)
            self.assertFalse(self.manual.property("visible"), action)
            self.assertIs(expression(self.controller, "picker.background"), True)
            self.assertFalse(helper.input_pending(self.host))
            self.assertFalse(self.host.desktopAgentInputActive())
            self.assertEqual(self.topology(), before)
            expression(self.controller, "resetScope()")
            QTest.qWait(10)
        self.assertEqual(self.counter.count, 0)
        # An ordinary direct fixture event after completion uses the manual
        # route. This event is deliberately outside the operator helper.
        field.forceActiveFocus()
        for event_type in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QCoreApplication.sendEvent(self.main, QKeyEvent(event_type, Qt.Key.Key_Return,
                                                          Qt.KeyboardModifier.NoModifier))
        QTest.qWait(20)
        self.assertTrue(self.manual.property("visible"))
        self.assertFalse(self.background.property("visible"))

    def test_inactive_scene_uses_background_without_agent_job(self):
        sibling = QWindow()
        try:
            sibling.show()
            sibling.requestActivate()
            QTest.qWait(15)
            self.assertFalse(self.main.isActive())
            before = self.topology()
            self.counter.count = 0
            self.open(False)
            self.assertTrue(self.background.property("visible"))
            self.assertFalse(self.manual.property("visible"))
            self.assertEqual(self.topology(), before)
            self.assertTrue(sibling.isActive())
            expression(self.controller, "resetScope()")
            QTest.qWait(10)
            self.assertEqual(self.controller.property("notice"), "")
            self.assertEqual(self.topology(), before)
            self.assertEqual(self.counter.count, 0)
            self.assertTrue(sibling.isActive())
        finally:
            sibling.close()
            delete(sibling)

    def test_manual_picker_remains_separate_after_agent_reset(self):
        self.open(True)
        expression(self.controller, "resetScope()")
        QTest.qWait(15)
        self.assertFalse(self.manual.property("visible"))
        self.assertFalse(self.background.property("visible"))
        self.open(False)
        self.assertTrue(self.manual.property("visible"))
        self.assertFalse(self.background.property("visible"))
        self.assertIs(expression(self.controller, "picker.background"), False)
        self.assertIs(expression(self.controller, "backgroundFolderSelection()"), False)
        self.assertEqual(expression(self.manual, "options"), 0)
        QMetaObject.invokeMethod(self.manual, "reject")
        QTest.qWait(15)
        self.main.requestActivate()
        QTest.qWait(15)
        before = self.topology()
        self.counter.count = 0
        self.open(True)
        self.assertTrue(self.background.property("visible"))
        self.assertEqual(self.topology(), before)
        self.assertEqual(self.counter.count, 0)


if __name__ == "__main__":
    unittest.main()
