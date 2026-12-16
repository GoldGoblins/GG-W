"""The GAME ENGINE chooser isolates game initialization from the logic lab."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QML_DISABLE_DISK_CACHE", "1")

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from shiboken6 import delete, isValid

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.test_artifact_budget import ArtifactBudget


class WorkspaceHost(QObject):
    def __init__(self):
        super().__init__()
        self.game_created = 0
        self.game_destroyed = 0
        self.pauses = 0
        self.game_events = []
        self.lifecycle = []
        self.lab_starts = 0
        self.lab_reads = 0

    @Slot()
    def noteGameCreated(self):
        self.game_created += 1
        self.game_events.append("created")
        self.lifecycle.append("game-created")

    @Slot()
    def noteGameDestroyed(self):
        self.game_destroyed += 1
        self.game_events.append("destroyed")
        self.lifecycle.append("game-destroyed")

    @Slot()
    def notePause(self):
        self.pauses += 1
        self.game_events.append("paused")
        self.lifecycle.append("game-paused")

    @Slot(result=str)
    def gameEngineLogicLabStart(self):
        self.lab_starts += 1
        return json.dumps({"status": "RUNNING"})

    @Slot(result=str)
    def gameEngineRelationsLabStart(self):
        return self.gameEngineLogicLabStart()

    @Slot(result=str)
    def gameEngineLogicLabStatus(self):
        self.lab_reads += 1
        self.lifecycle.append("lab-status")
        return json.dumps({"status": "IDLE"})


GAME_FIXTURE = """import QtQuick
Item {
    id: fixture
    objectName: "ownedGameFixture"
    signal surfaceReleased()
    property var surfaceHost: null
    property color frameBorder: "transparent"
    property int frameRadius: 0
    property bool paneLive: true
    function suspendRuntime() { fixtureHost.notePause() }
    Component.onCompleted: fixtureHost.noteGameCreated()
    Component.onDestruction: {
        if (typeof fixtureHost !== "undefined" && fixtureHost)
            fixtureHost.noteGameDestroyed()
        fixture.surfaceReleased()
    }
    Item { objectName: "ownedGameHud" }
}
"""


class GameEngineWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.scratch = self.budget.path
        self.addCleanup(self.cleanup)
        self.engine = None
        self.window = None
        self.root = None
        self.host = WorkspaceHost()
        self.warnings = []
        self.fixture = self.scratch / "OwnedGameFixture.qml"
        self.fixture.write_text(GAME_FIXTURE, encoding="utf-8")
        # These tests cover chooser/benchmark lifecycle without initializing a
        # browser. The separate cloud UI test covers the actual default 3D tab.
        self.lab_fixture = self.scratch / "OwnedBenchmarkLab.qml"
        self.lab_fixture.write_text(
            'import QtQuick\nimport "' + (PROJECT / 'qml/components').as_uri()
            + '" as GGComponents\nGGComponents.GameEngineLogicLab { experiment: "relations" }\n',
            encoding='utf-8',
        )

    def cleanup(self):
        try:
            if self.window is not None and isValid(self.window):
                self.window.close()
            if self.root is not None and isValid(self.root):
                self.root.setParentItem(None)
            # QML roots are engine children with explicit C++ ownership. Deleting
            # the engine releases them once; deleting roots separately can race
            # Loader teardown and deferred destruction on native Windows.
            if self.engine is not None and isValid(self.engine):
                delete(self.engine)
            self.app.processEvents()
            self.budget.check_budget()
        finally:
            self.budget.__exit__(None, None, None)
        self.assertFalse(self.scratch.exists(), "Owned QML fixture was not cleaned")
        self.assertFalse(self.warnings, self.warnings)

    def wait(self, predicate, message="QML transition did not finish"):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            if predicate():
                return
            time.sleep(.005)
        self.fail(message)

    def create_workspace(self):
        self.engine = QQmlEngine()
        self.engine.rootContext().setContextProperty("fixtureHost", self.host)
        self.engine.warnings.connect(
            lambda rows: self.warnings.extend(row.toString() for row in rows)
        )
        self.component = QQmlComponent(self.engine)
        self.component.setParent(self.engine)
        self.component.loadUrl(QUrl.fromLocalFile(str(
            PROJECT / "qml/components/GameEngineWorkspace.qml"
        )))
        self.wait(lambda: self.component.status() != QQmlComponent.Loading)
        self.assertTrue(self.component.isReady(), [e.toString() for e in self.component.errors()])
        self.root = self.component.createWithInitialProperties({
            "surfaceHost": self.host,
            "width": 720,
            "height": 600,
            "gameSurfaceUrl": QUrl.fromLocalFile(str(self.fixture)),
            "logicSurfaceUrl": QUrl.fromLocalFile(str(self.lab_fixture)),
        })
        self.assertIsNotNone(self.root, [e.toString() for e in self.component.errors()])
        QQmlEngine.setObjectOwnership(self.root, QQmlEngine.CppOwnership)
        self.root.setParent(self.engine)
        self.window = QQuickWindow()
        QObject.setParent(self.window, self.engine)
        self.window.resize(720, 600)
        self.root.setParentItem(self.window.contentItem())
        self.window.show()
        self.app.processEvents()
        return self.root

    def js(self, source):
        call = QQmlExpression(qmlContext(self.root), self.root, source)
        value = call.evaluate()
        self.assertFalse(call.hasError(), call.error().toString())
        if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], bool):
            value = value[0]
        self.app.processEvents()
        return value

    def choose(self, mode):
        return self.js("choose(" + json.dumps(mode) + ")")

    def loader(self, name):
        item = self.root.findChild(QObject, name)
        self.assertIsNotNone(item, name)
        return item

    def loaded(self, name):
        return self.loader(name).property("item")

    def assert_no_game(self):
        self.assertIsNone(self.loaded("gameEngineGameLoader"))
        self.assertIsNone(self.root.findChild(QObject, "ownedGameHud"))

    def test_home_and_logic_lab_never_initialize_game_or_start_benchmark(self):
        self.create_workspace()
        self.assertEqual(self.root.property("selectedMode"), "HOME")
        self.assert_no_game()
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        self.assertEqual(self.host.game_events, [])
        self.assertEqual(self.host.lab_reads, 0)
        self.assertEqual(self.host.lab_starts, 0)

        self.assertTrue(self.choose("LOGIKLABB"))
        self.wait(lambda: self.loaded("gameEngineLabLoader") is not None)
        lab = self.loaded("gameEngineLabLoader")
        self.assertEqual(lab.objectName(), "gameEngineLogicLab")
        self.assert_no_game()
        self.assertEqual(self.host.game_events, [])
        self.assertGreater(self.host.lab_reads, 0)
        self.assertEqual(self.host.lab_starts, 0)

        self.js("goHome()")
        self.wait(lambda: self.loaded("gameEngineLabLoader") is None)
        self.assertEqual(self.root.property("selectedMode"), "HOME")
        self.assert_no_game()
        self.assertEqual(self.host.game_events, [])

    def test_floating_lab_survives_chooser_and_other_mode_until_last_panel_closes(self):
        self.lab_fixture.write_text('''import QtQuick
Item {
    property var surfaceHost
    property bool paneLive
    property bool running: false
    property bool panelsOpen: true
    signal surfaceReleased()
    Component.onDestruction: surfaceReleased()
}''', encoding='utf-8')
        self.create_workspace()
        self.assertTrue(self.choose("LOGIKLABB"))
        lab = self.loaded("gameEngineLabLoader")
        self.assertIsNotNone(lab)
        self.assertTrue(self.choose("HOME"))
        self.assertFalse(lab.property("paneLive"))
        self.assertTrue(self.choose("SPEL"))
        self.wait(lambda: self.host.game_created == 1)
        self.assertTrue(self.choose("LOGIKLABB"))
        self.wait(lambda: lab.property("paneLive"))
        self.assertIs(self.loaded("gameEngineLabLoader"), lab)
        self.assertTrue(self.choose("HOME"))
        lab.setProperty("panelsOpen", False)
        self.wait(lambda: self.loaded("gameEngineLabLoader") is None)
        self.assertEqual(self.warnings, [])

    def test_switching_from_game_pauses_and_unloads_before_lab(self):
        self.create_workspace()
        self.assertTrue(self.choose("SPEL"))
        self.wait(lambda: self.loaded("gameEngineGameLoader") is not None)
        self.assertEqual(self.host.game_created, 1)
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        self.assertIsNotNone(self.root.findChild(QObject, "ownedGameHud"))

        self.assertTrue(self.choose("LOGIKLABB"))
        self.wait(lambda: self.host.game_destroyed == 1)
        self.wait(lambda: self.loaded("gameEngineLabLoader") is not None)
        self.assert_no_game()
        self.assertEqual(self.host.game_created, 1)
        self.assertGreaterEqual(self.host.pauses, 1)
        self.assertLess(self.host.game_events.index("paused"), self.host.game_events.index("destroyed"))
        self.assertLess(self.host.lifecycle.index("game-destroyed"), self.host.lifecycle.index("lab-status"))
        self.assertEqual(self.host.lab_starts, 0)

        self.assertTrue(self.choose("SPEL"))
        self.wait(lambda: self.host.game_created == 2)
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        self.js("goHome()")
        self.wait(lambda: self.host.game_destroyed == 2)
        self.assert_no_game()
        self.assertIsNone(self.loaded("gameEngineLabLoader"))

    def test_back_cancels_pending_lab_before_any_lab_initialization(self):
        self.create_workspace()
        self.assertTrue(self.choose("SPEL"))
        self.wait(lambda: self.host.game_created == 1)
        # Both requests happen in the same event turn while the departing
        # surface is still releasing. Back must supersede the queued lab.
        self.assertTrue(self.js('''(function() {
            var switching = choose("LOGIKLABB")
            var invalid = choose("INVALID")
            var back = goHome()
            return switching && !invalid && back
        })()'''))
        self.wait(lambda: self.host.game_destroyed == 1)
        self.wait(lambda: self.root.property("selectedMode") == "HOME"
                  and self.root.property("_pendingMode") == "")
        self.assert_no_game()
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        self.assertEqual(self.host.lab_reads, 0)
        self.assertEqual(self.host.lab_starts, 0)

    def test_visibility_and_invalid_choices_preserve_active_branch(self):
        self.create_workspace()
        for mode, name in (("SPEL", "gameEngineGameLoader"), ("LOGIKLABB", "gameEngineLabLoader")):
            with self.subTest(mode=mode):
                self.assertTrue(self.choose(mode))
                self.wait(lambda: self.loaded(name) is not None)
                current = self.loaded(name)
                self.root.setProperty("paneLive", False)
                self.app.processEvents()
                self.assertFalse(current.property("paneLive"))
                before = (self.host.game_created, self.host.game_destroyed)
                self.assertFalse(self.choose("INVALID"))
                self.assertEqual(self.root.property("selectedMode"), mode)
                self.assertIs(self.loaded(name), current)
                self.assertEqual((self.host.game_created, self.host.game_destroyed), before)
                self.root.setProperty("paneLive", True)
                self.app.processEvents()
                self.assertTrue(current.property("paneLive"))

    def test_lab_uses_full_workspace_and_owns_its_compact_back_navigation(self):
        self.create_workspace()
        self.assertTrue(self.choose("LOGIKLABB"))
        self.wait(lambda: self.loaded("gameEngineLabLoader") is not None)
        loader = self.loader("gameEngineLabLoader")
        lab = self.loaded("gameEngineLabLoader")
        self.assertEqual(loader.x(), 0)
        self.assertEqual(loader.y(), 0)
        self.assertEqual(loader.width(), self.root.width())
        self.assertEqual(loader.height(), self.root.height())
        self.assertEqual(lab.width(), self.root.width())
        self.assertEqual(lab.height(), self.root.height())
        self.assertTrue(lab.property("workspaceNavigation"))
        navigation = QQmlExpression(qmlContext(lab), lab, "backRequested()")
        navigation.evaluate()
        self.assertFalse(navigation.hasError(), navigation.error().toString())
        self.wait(lambda: self.root.property("selectedMode") == "HOME")
        self.wait(lambda: self.loaded("gameEngineLabLoader") is None)
        self.assert_no_game()

    def test_broken_lab_url_keeps_visible_back_navigation_to_choices(self):
        self.create_workspace()
        missing = self.scratch / "OwnedMissingLogic.qml"
        missing_url = QUrl.fromLocalFile(str(missing)).toString()
        self.root.setProperty("logicSurfaceUrl", QUrl.fromLocalFile(str(missing)))
        self.assertTrue(self.choose("LOGIKLABB"))
        self.wait(lambda: self.js("labLoader.status === Loader.Error"),
                  "The deliberately missing lab did not reach Loader.Error")
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        back = self.root.findChild(QObject, "gameEngineBackToChoices")
        self.assertIsNotNone(back)
        self.assertTrue(back.isVisible())
        self.assertTrue(back.isEnabled())
        point = back.mapToScene(back.boundingRect().center()).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, point)
        self.wait(lambda: self.root.property("selectedMode") == "HOME",
                  "Back navigation did not recover from the failed lab")
        self.assertIsNone(self.loaded("gameEngineLabLoader"))
        self.assert_no_game()
        # Only the exact deliberately missing local fixture may warn. Other
        # QML warnings still fail this test and the shared cleanup assertion.
        unexpected = [row for row in self.warnings if not (
            row.startswith(missing_url) and row.endswith("No such file or directory"))]
        self.assertFalse(unexpected, unexpected)
        self.warnings[:] = unexpected

    def test_actual_workspace_shell_routes_game_engine_to_chooser(self):
        source = (PROJECT / "qml/components/WorkspaceSurface.qml").read_text(encoding="utf-8")
        start = source.index("id: gameEnginePane")
        end = source.index("\n            DeferredSurface", start)
        game_route = source[start:end]
        self.assertRegex(game_route, r'surfaceUrl:\s*Qt\.resolvedUrl\("GameEngineWorkspace\.qml"\)')
        self.assertNotRegex(game_route, r'surfaceUrl:\s*Qt\.resolvedUrl\("GameEngineSurface\.qml"\)')
        self.assertRegex(game_route, r'paneLive:\s*Qt\.binding\(')


if __name__ == "__main__":
    unittest.main()
