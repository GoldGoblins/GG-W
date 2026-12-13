"""Loaded patch freshness and real-Qt title geometry, without app services."""
from __future__ import annotations

from contextlib import ExitStack
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]


class AppPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-app-patch-"))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
        }))
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.qt_objects = []
        cls.addClassCleanup(cls.close_qt)

    def setUp(self):
        self.engines = []
        self.components = []
        self.windows = []

    @classmethod
    def close_qt(cls):
        for engine, component, window in cls.qt_objects:
            window.setVisible(False)
            window.deleteLater()
            engine.deleteLater()
        cls.app.processEvents()
        cls.qt_objects.clear()

    def tearDown(self):
        for window in self.windows:
            window.setVisible(False)
        self.app.processEvents()
        self.budget.check_budget()

    def metadata(self, text=None):
        path = self.budget.path / (self._testMethodName + ".py")
        path.write_text(text or (PROJECT / "backend/app_patch.py").read_text(encoding="utf-8"),
                        encoding="utf-8")
        name = "_gg_patch_" + self._testMethodName
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        self.addCleanup(sys.modules.pop, name, None)
        spec.loader.exec_module(module)
        return path, module

    def window(self, module=None, number=None):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine

        engine = QQmlEngine()
        self.engines.append(engine)
        if module is not None:
            module.install_qml_patch_context(engine)
        elif number is not None:
            engine.rootContext().setContextProperty("loadedAppPatchNumber", number)
        main = (PROJECT / "qml/Main.qml").read_text(encoding="utf-8")
        start = main.index("    readonly property int loadedPatchNumber:")
        end = main.index("    property string dataMode:", start)
        legend = re.search(
            r'        leftLegend: "GG AI DESKTOP · ALPHA".*?leftLegendSuffixToolTip: root.loadedPatchSummary',
            main, re.S,
        ).group()
        fixture = (
            'import QtQuick\nimport "' + (PROJECT / "qml/components").as_uri() + '" as GG\n'
            + 'Window { id:root;visible:true;width:1000;height:180\n' + main[start:end]
            + 'property color expectedMuted: GG.GGTheme.muted\n'
            + 'GG.GgFrame { objectName:"patchFrame";x:12;y:20;width:parent.width-24;height:60\n'
            + legend + '\ntopRightReserved:92 }\n'
            + 'GG.GgFrame { objectName:"legacyFrame";x:12;y:100;width:parent.width-24;height:60;'
            + 'leftLegend:"GG AI DESKTOP · ALPHA";topRightReserved:92 }\n}'
        )
        component = QQmlComponent(engine)
        self.components.append(component)
        component.setData(fixture.encode("utf-8"), QUrl.fromLocalFile(str(self.budget.path / "title.qml")))
        self.assertTrue(component.isReady(), [row.toString() for row in component.errors()])
        window = component.create()
        self.assertIsNotNone(window, [row.toString() for row in component.errors()])
        self.windows.append(window)
        self.qt_objects.append((engine, component, window))
        from PySide6.QtTest import QTest
        QTest.qWait(25)
        self.app.processEvents()
        return window

    def test_disk_update_cannot_advance_loaded_process_but_fresh_process_loads_it(self):
        path, module = self.metadata()
        number = module.LOADED_PATCH.number
        with self.assertRaises(AttributeError):
            module.LOADED_PATCH.number = number + 1
        window = self.window(module)
        self.assertEqual(window.property("loadedPatchNumber"), number)
        source = path.read_text(encoding="utf-8")
        self.assertIn("number=" + str(number) + ",", source)
        path.write_text(source.replace("number=" + str(number) + ",",
                                      "number=" + str(number + 1) + ",", 1), encoding="utf-8")
        self.app.processEvents()
        self.assertEqual(window.property("loadedPatchNumber"), number)
        self.assertEqual(self.window(module).property("loadedPatchNumber"), number)
        probe = (
            "import importlib.util,sys;"
            "s=importlib.util.spec_from_file_location('patch_probe',sys.argv[1]);"
            "m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;"
            "s.loader.exec_module(m);print(m.LOADED_PATCH.number)"
        )
        child = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-c", probe, str(path)],
            capture_output=True, text=True, check=True, timeout=15,
        )
        self.assertEqual(child.stdout.strip(), str(number + 1))

    def test_small_muted_suffix_preserves_title_and_legacy_frame_geometry(self):
        from PySide6.QtQuick import QQuickItem
        _, module = self.metadata()
        window = self.window(module)
        frame = window.findChild(QQuickItem, "patchFrame")
        legacy = window.findChild(QQuickItem, "legacyFrame")
        suffix = frame.findChild(QQuickItem, "frameLeftLegendSuffix")
        caption = frame.findChild(QQuickItem, "frameLeftCaption")
        legacy_caption = legacy.findChild(QQuickItem, "frameLeftCaption")
        self.assertEqual(frame.property("leftLegend"), "GG AI DESKTOP · ALPHA")
        self.assertEqual(suffix.property("text"), "· " + str(module.LOADED_PATCH.number).zfill(3))
        self.assertEqual(suffix.property("font").pixelSize(), 10)
        self.assertFalse(suffix.property("font").bold())
        self.assertEqual(suffix.property("color"), window.property("expectedMuted"))
        for change in module.LOADED_PATCH.changes:
            self.assertIn(change, frame.property("leftLegendSuffixToolTip"))
        self.assertFalse(legacy.findChild(QQuickItem, "frameLeftLegendSuffix").property("visible"))
        self.assertGreater(caption.width(), legacy_caption.width())
        for width in (1000, 680, 440, 280):
            with self.subTest(width=width):
                window.setProperty("width", width)
                self.app.processEvents()
                self.assertLessEqual(caption.x() + caption.width(),
                                     frame.width() - frame.property("topRightReserved") + 0.1)
                self.assertLessEqual(suffix.x() + suffix.width(), caption.width() - 12 + 0.1)
                self.assertGreater(suffix.width(), 0)

    def test_missing_or_invalid_metadata_shows_unknown_instead_of_a_patch_number(self):
        from PySide6.QtQuick import QQuickItem
        for number in (None, 0, -1, "999", 1.5):
            with self.subTest(number=number):
                window = self.window(number=number)
                self.assertEqual(window.property("loadedPatchNumber"), 0)
                self.assertEqual(window.property("loadedPatchLabel"), "?")
                self.assertEqual(window.findChild(QQuickItem, "patchFrame").property("leftLegendSuffix"), "· ?")


if __name__ == "__main__":
    unittest.main()
