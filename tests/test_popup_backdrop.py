"""Popup backgrounds retain desktop colors without changing input ownership."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]


def read_qml(path):
    return path.read_text(encoding="utf-8")


class PopupBackdropSourceTests(unittest.TestCase):
    def test_every_explicit_modal_disables_desktop_dimming(self):
        count = 0
        for path in (PROJECT / "qml").rglob("*.qml"):
            source = read_qml(path)
            self.assertIsNone(re.search(r"(?m)^\s*dim\s*:\s*true\b", source), str(path))
            for match in re.finditer(r"\bmodal\s*:\s*true\b", source):
                count += 1
                self.assertRegex(source[match.end():], r"^\s*;?\s*dim\s*:\s*false\b", str(path))
        self.assertGreater(count, 20, "The rule must cover the application's modal popups")


class PopupBackdropQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        temporary = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-popup-backdrop-"))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(temporary)))
        runtime = cls.budget.path / "runtime"
        runtime.mkdir()
        cls.contexts.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
            "GG_RUNTIME_DIR": str(runtime),
        }))
        from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == "nt":
            fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
            QFontDatabase.addApplicationFont(str(fonts / "consola.ttf"))
            QFont.insertSubstitution("monospace", "Consolas")

    def setUp(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        self.engine = QQmlEngine()
        self.components = []
        self.objects = []
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))
        source = """import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id:window
    width:900; height:700; visible:true; color:'#376249'
    property int backgroundClicks:0
    MouseArea { anchors.fill:parent; onClicked:window.backgroundClicks+=1 }
}"""
        component = QQmlComponent(self.engine)
        component.setData(source.encode(), QUrl())
        self.components.append(component)
        self.window = component.create()
        self.assertIsNotNone(self.window, [row.toString() for row in component.errors()])
        self.wait()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.engine.deleteLater()
        self.app.processEvents()
        self.budget.check_budget()

    @staticmethod
    def wait():
        from PySide6.QtTest import QTest
        QTest.qWait(80)

    def component(self, name):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent
        path = PROJECT / "qml/components" / name
        component = QQmlComponent(self.engine)
        component.setData(read_qml(path).encode(), QUrl.fromLocalFile(str(path)))
        self.components.append(component)
        self.assertTrue(component.isReady(), [row.toString() for row in component.errors()])
        item = component.createWithInitialProperties({"parent": self.window.contentItem()})
        self.assertIsNotNone(item, [row.toString() for row in component.errors()])
        self.objects.append(item)
        return item

    def outside_color(self):
        self.wait()
        image = self.window.grabWindow()
        self.assertFalse(image.isNull(), "The actual software-rendered window must be captured")
        return image.pixelColor(8, 8).name()

    def test_command_palette_keeps_background_color_search_keyboard_and_outside_input(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        before = self.outside_color()
        palette = self.component("CommandPalette.qml")
        palette.setParentItem(self.window.contentItem())
        palette.setWidth(self.window.width())
        palette.setHeight(self.window.height())
        palette.setProperty("commands", [
            {"id": "fixture.code", "label": "Owned CODE"},
            {"id": "fixture.settings", "label": "Owned SETTINGS"},
        ])
        requested = []
        dismissed = []
        palette.commandRequested.connect(requested.append)
        palette.dismissed.connect(lambda: dismissed.append(True))
        palette.setVisible(True)
        self.assertEqual(self.outside_color(), before, "COMMANDS painted the rest of the desktop")
        lists = [item for item in palette.findChildren(QQuickItem)
                 if item.metaObject().className() == "QQuickListView"]
        self.assertEqual(len(lists), 1)
        self.assertGreater(lists[0].height(), 300, "COMMANDS left most of its results panel empty")
        close_buttons = [item for item in palette.findChildren(QQuickItem)
                         if item.property("text") == "CLOSE"
                         and item.metaObject().indexOfSignal("clicked()") >= 0]
        self.assertEqual(len(close_buttons), 1)
        panel = palette.childItems()[0]
        close_bottom = close_buttons[0].mapToScene(
            QPointF(0, close_buttons[0].height())).y()
        self.assertLess(panel.y() + panel.height() - close_bottom, 65,
                        "CLOSE moved away from the bottom of the existing frame")
        field = palette.findChild(QQuickItem, "commandPaletteField")
        self.assertTrue(field.hasActiveFocus())
        QTest.keyClick(self.window, Qt.Key_Down)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(requested, ["fixture.settings"])
        field.setProperty("text", "code")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(requested, ["fixture.settings", "fixture.code"])
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertEqual(len(dismissed), 1)
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(8, 8))
        self.assertEqual(len(dismissed), 1, "An unrelated desktop click dismissed COMMANDS")
        self.assertTrue(palette.isVisible())
        self.assertEqual(self.window.property("backgroundClicks"), 1, "COMMANDS blocked another surface")
        self.assertFalse(self.warnings, self.warnings)

    def test_floating_panels_preserve_each_other_and_report_click_and_drag_activation(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        self.window.setWidth(1500)
        self.window.setHeight(1000)
        panels = {}
        activated = []
        for name, filename, x, y in (
            ("settings", "SettingsPopup.qml", 20, 100),
            ("wallet", "WalletPopup.qml", 1150, 120),
            ("commands", "CommandPalette.qml", 0, 0),
        ):
            item = self.component(filename)
            item.setVisible(False)
            item.setParentItem(self.window.contentItem())
            item.setX(x)
            item.setY(y)
            if name == "settings":
                item.setProperty("visualWidth", 420)
                item.setProperty("visualHeight", 620)
            elif name == "commands":
                item.setWidth(self.window.width())
                item.setHeight(self.window.height())
            panels[name] = item

            def raise_panel(name=name, item=item):
                activated.append(name)
                item.setZ(100 + len(activated))

            item.activated.connect(raise_panel)
            item.setVisible(True)
        panels["settings"].closeRequested.connect(lambda: panels["settings"].setVisible(False))
        panels["wallet"].requestClose.connect(lambda: panels["wallet"].setVisible(False))
        panels["commands"].dismissed.connect(lambda: panels["commands"].setVisible(False))
        self.wait()
        self.assertTrue(all(item.isVisible() for item in panels.values()))
        self.assertEqual(self.outside_color(), "#376249")
        for name, point in (("settings", QPoint(24, 104)), ("wallet", QPoint(1154, 124)),
                            ("commands", QPoint(410, 60))):
            QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, point)
            self.wait()
            self.assertEqual(activated[-1], name, {
                "events": activated,
                "background_clicks": self.window.property("backgroundClicks"),
                "warnings": self.warnings,
                "handlers": {key: [(child.metaObject().className(), child.property("enabled"),
                                     child.property("acceptedButtons")) for child in value.children()
                                    if "TapHandler" in child.metaObject().className()]
                             for key, value in panels.items()},
                "panels": {key: (value.x(), value.y(), value.width(), value.height(), value.z())
                           for key, value in panels.items()},
            })
            self.assertTrue(all(item.isVisible() for item in panels.values()))
            self.assertGreater(panels[name].z(), max(item.z() for other, item in panels.items() if other != name))
        count = len(activated)
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(8, 8))
        self.assertEqual(len(activated), count, "COMMANDS activated from outside its panel")
        self.assertTrue(all(item.isVisible() for item in panels.values()))
        # Raise Settings from its exposed frame, then use its existing grip.
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(24, 104))
        self.assertEqual(activated[-1], "settings")
        settings = panels["settings"]
        grip = settings.findChild(QQuickItem, "settingsDragBar")
        position = grip.mapToScene(QPointF(grip.width()/2, grip.height()/2)).toPoint()
        original = (settings.x(), settings.y())
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, position)
        grip_areas = [child for child in grip.findChildren(QQuickItem)
                      if child.metaObject().className() == "QQuickMouseArea"]
        self.assertEqual(len(grip_areas), 1)
        self.assertTrue(grip_areas[0].property("pressed"), {
            "position": (position.x(), position.y()),
            "grip_geometry": (grip.x(), grip.y(), grip.width(), grip.height()),
            "events": activated,
        })
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtGui import QMouseEvent
        for offset in (QPoint(35, 25), QPoint(70, 50)):
            point = QPointF(position + offset)
            event = QMouseEvent(QEvent.MouseMove, point, point, Qt.NoButton,
                                Qt.LeftButton, Qt.NoModifier)
            event.setTimestamp(max(1, int(time.monotonic() * 1000)))
            QCoreApplication.sendEvent(self.window, event)
            self.app.processEvents()
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, position + QPoint(70, 50))
        self.wait()
        self.assertEqual(activated[-1], "settings", {"grip": (position.x(), position.y()),
                                                   "before": original, "after": (settings.x(), settings.y()),
                                                   "events": activated})
        self.assertNotEqual((settings.x(), settings.y()), original, "Existing drag grip stopped moving")
        self.assertTrue(all(item.isVisible() for item in panels.values()))
        commands = panels["commands"]
        command_panel = commands.property("activationSurface")
        command_grip = commands.findChild(QQuickItem, "commandPaletteDragBar")
        self.assertIsNotNone(command_grip)
        self.assertFalse(command_grip.property("colorCustomizable"))
        field = commands.findChild(QQuickItem, "commandPaletteField")
        field.setProperty("text", "owned query")
        initial_command_position = (command_panel.x(), command_panel.y())
        initial_command_size = (command_panel.width(), command_panel.height())
        position = command_grip.mapToScene(QPointF(command_grip.width()/2, command_grip.height()/2)).toPoint()
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, position)
        for offset in (QPoint(40, 30), QPoint(80, 60)):
            point = QPointF(position + offset)
            event = QMouseEvent(QEvent.MouseMove, point, point, Qt.NoButton,
                                Qt.LeftButton, Qt.NoModifier)
            event.setTimestamp(max(1, int(time.monotonic() * 1000)))
            QCoreApplication.sendEvent(self.window, event)
            self.app.processEvents()
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, position + QPoint(80, 60))
        self.wait()
        self.assertNotEqual((command_panel.x(), command_panel.y()), initial_command_position,
                            "The COMMANDS grip did not move its actual panel")
        self.assertEqual((command_panel.width(), command_panel.height()), initial_command_size)
        self.assertEqual(activated[-1], "commands")
        self.assertGreater(commands.z(), max(panels["settings"].z(), panels["wallet"].z()))
        self.assertFalse(command_grip.property("selectionEditorActive"))
        self.assertEqual(field.property("text"), "owned query")
        self.assertTrue(all(item.isVisible() for item in panels.values()))
        self.assertGreaterEqual(command_panel.x(), 0)
        self.assertGreaterEqual(command_panel.y(), 0)
        self.assertLessEqual(command_panel.x() + command_panel.width(), commands.width())
        self.assertLessEqual(command_panel.y() + command_panel.height(), commands.height())
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier,
                         QPoint(round(settings.x() + 4), round(settings.y() + 4)))
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertFalse(settings.isVisible(), "Escape did not close the active dragged panel")
        self.assertTrue(panels["wallet"].isVisible())
        self.assertTrue(panels["commands"].isVisible())
        settings.setVisible(True)
        self.wait()
        # The existing close action changes only its owning panel.
        close = settings.findChild(QQuickItem, "settingsPopupCloseButton")
        position = close.mapToScene(QPointF(close.width()/2, close.height()/2)).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, position)
        self.assertFalse(settings.isVisible())
        self.assertTrue(panels["wallet"].isVisible())
        self.assertTrue(panels["commands"].isVisible())
        self.assertFalse(self.warnings, self.warnings)

    def test_queued_command_focus_cannot_take_back_a_later_opened_panel(self):
        commands = self.component("CommandPalette.qml")
        commands.setWidth(self.window.width())
        commands.setHeight(self.window.height())
        activated = []

        def raise_panel(name, item):
            activated.append(name)
            item.setZ(100 + len(activated))

        commands.activated.connect(lambda: raise_panel("commands", commands))
        commands.setVisible(True)  # Schedules its search-field focus callback.
        settings = self.component("SettingsPopup.qml")
        settings.setVisible(False)
        settings.activated.connect(lambda: raise_panel("settings", settings))
        settings.setVisible(True)  # Takes ownership before any event-loop drain.
        self.wait()
        self.assertEqual(activated[-1], "settings")
        self.assertTrue(settings.hasActiveFocus())
        self.assertFalse(commands.hasFocus())
        self.assertGreater(settings.z(), commands.z())
        self.assertTrue(commands.isVisible())
        self.assertFalse(self.warnings, self.warnings)

    def test_actual_modal_popup_keeps_background_color_and_input_gate(self):
        from PySide6.QtCore import QMetaObject, QPoint, Qt
        from PySide6.QtTest import QTest
        before = self.outside_color()
        popup = self.component("CryptoConnectionPanel.qml")
        popup.setProperty("parent", self.window.contentItem())
        QMetaObject.invokeMethod(popup, "open")
        self.wait()
        self.assertTrue(popup.property("visible"))
        self.assertTrue(popup.property("modal"))
        self.assertFalse(popup.property("dim"))
        self.assertEqual(self.outside_color(), before, "Modal popup painted the rest of the desktop")
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(8, 8))
        self.wait()
        self.assertEqual(self.window.property("backgroundClicks"), 0, "Modal input gate was removed")
        self.assertFalse(popup.property("visible"), "Original outside-close policy changed")
        self.assertFalse(self.warnings, self.warnings)


if __name__ == "__main__":
    unittest.main()
