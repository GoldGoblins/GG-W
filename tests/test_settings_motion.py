"""Persisted Main motion choice reaches real Wallet consumers; owned Qt only."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QUrl, Qt, Slot
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from backend import desktop_settings
from backend.test_artifact_budget import ArtifactBudget
from tests.test_floating_panel_focus import main_function
from tests.test_panels_accessibility import OwnedHost
from tests.test_settings_theme import THEMES, contrast

ROOT = Path(os.environ.get('GG_MOTION_TEST_ROOT', Path(__file__).resolve().parents[1]))


class MotionHost(OwnedHost):
    def __init__(self):
        super().__init__()
        self.root = None
        self.saves = []

    @Slot(str, result=str)
    def saveDesktopSettingsWithStatus(self, raw):
        value = json.loads(raw)
        self.saves.append(value)
        return json.dumps(desktop_settings.save_settings_with_receipt(self.root, value))


class SettingsMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        outer = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-motion-qt-'))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(outer)))
        cls.app = QApplication.instance() or QApplication([])
        assert cls.app.platformName() == 'offscreen'
        if os.name == 'nt':
            for name in ('consola.ttf', 'consolab.ttf', 'seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts' / name))
        family = 'Consolas' if os.name == 'nt' else 'DejaVu Sans Mono'
        QFont.insertSubstitution('monospace', family)
        cls.app.setFont(QFont(family))

    def setUp(self):
        self.path = self.budget.path / (self._testMethodName + '.json')
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.settings_patch = patch.object(desktop_settings, 'SETTINGS_PATH', self.path)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(r.toString() for r in rows))
        self.host = MotionHost()
        self.engine.rootContext().setContextProperty('ownedHost', self.host)
        main = (ROOT / 'qml/Main.qml').read_text(encoding='utf-8')
        # Use the actual Main declaration, persistence/theme functions, and exact
        # Settings signal handler. Neither consumer receives a test-only flag.
        prop = re.findall(r'(?m)^    property bool reducedMotion: false$', main)
        self.assertEqual(len(prop), 1)
        functions = '\n'.join(main_function(main, name) for name in (
            'colorHex', 'acceptDesktopSettingsReceipt', 'persistDesktopSettings',
            'visualThemeObject', 'applyVisualThemeTokens'))
        handler = re.findall(r'        onReducedMotionChangedByUser: function\(value\) \{\n'
                             r'            root.reducedMotion = value\n'
                             r'            root.persistDesktopSettings\(\)\n        \}', main)
        self.assertEqual(len(handler), 1)
        qml = '''import QtQuick
import "components" as RuntimeTheme
Window {
 id:root; width:1060;height:900;visible:true
 property string mode:"WIDE"
 property var surfaceHost:ownedHost
 MOTION_PROPERTY
 property bool desktopSettingsHydrating:false
 property string desktopSettingsStatus:""
 property string desktopSettingsDetail:""
 property string desktopSettingsReceiptJson:"{}"
 property string engineTarget:"GROK_TUI"
 property real alphaChatWidthRatio:.31
 property int alphaTelemetryWidth:168
 property int alphaUtilityHeight:112
 property color cyan:RuntimeTheme.GGTheme.accent
 property var paletteRoles:({})
 property color frameBorder:"#6a6a6a"
 property int frameRadius:4
 property bool showOpenTabInInput:false
 property bool showInnerEditorChrome:true
 property bool showProductSourceTabs:false
 property bool alphaShowDemoFixtures:false
 property bool desktopShell:false
 property var workspaceFolders:[]
 property bool workspaceTrusted:true
 property var dataVaultFolders:[]
 property string backgroundImage:""
 property string visualThemeId:"obsidian-ledger"
 property var visualLayoutData:THEMES
 property color canvas:RuntimeTheme.GGTheme.canvas
 property color surface:RuntimeTheme.GGTheme.panel
 onCyanChanged:RuntimeTheme.GGTheme.legacyAccent=cyan
 color:canvas
 FUNCS
 function theme(key){visualThemeId=key;applyVisualThemeTokens(visualLayoutData)}
 RuntimeTheme.OmniWalletPanel {objectName:"wideWallet";width:parent.width;height:parent.height;visible:root.mode==="WIDE";dashboard:true;surfaceHost:ownedHost}
 RuntimeTheme.WalletPopup {objectName:"popupWallet";x:6;y:10;visualWidth:328;visualHeight:600;visible:root.mode==="POPUP";surfaceHost:ownedHost}
 RuntimeTheme.CryptoSurface {objectName:"cryptoWallet";width:parent.width;height:parent.height;visible:root.mode==="CRYPTO";page:"WALLET";sidebarCollapsed:true;surfaceHost:ownedHost}
 RuntimeTheme.SettingsPopup {objectName:"settings";width:Math.min(760,parent.width);height:700;visible:root.mode==="SETTINGS";reducedMotion:root.reducedMotion
 HANDLER
 }
 TextInput {objectName:"outside";x:0;y:parent.height-1;width:1;height:1;text:""}
 Component.onCompleted:root.theme("obsidian-ledger")
}'''.replace('MOTION_PROPERTY', prop[0]).replace('THEMES', json.dumps(dict(themes=THEMES)))
        qml = qml.replace('FUNCS', functions).replace('HANDLER', handler[0])
        self.component = QQmlComponent(self.engine)
        self.component.setData(qml.encode(), QUrl.fromLocalFile(str(ROOT / 'qml/MotionFixture.qml')))
        self.assertTrue(self.component.isReady(), [r.toString() for r in self.component.errors()])
        self.window = self.component.create()
        self.assertIsNotNone(self.window, [r.toString() for r in self.component.errors()])
        self.host.root = self.window
        self.pump()
        self.item('outside').forceActiveFocus()
        self.assertFalse(self.warnings, self.warnings)

    def tearDown(self):
        self.host.bridge.close()
        self.window.setVisible(False)
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.host.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings, self.warnings)

    def pump(self, seconds=.045):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()

    def js(self, obj, code):
        expr = QQmlExpression(qmlContext(obj), obj, code)
        result = expr.evaluate()
        self.assertFalse(expr.hasError(), expr.error().toString())
        self.app.processEvents()
        if isinstance(result, tuple):
            result = result[0]
        return result.toVariant() if hasattr(result, 'toVariant') else result

    def items(self, owner=None):
        stack = [owner or self.window.contentItem()]
        rows, seen = [], set()
        while stack:
            item = stack.pop()
            if id(item) in seen:
                continue
            seen.add(id(item))
            self.assertLess(len(seen), 16000)
            rows.append(item)
            stack.extend(item.childItems())
        return rows

    def item(self, name, owner=None):
        value = next((r for r in self.items(owner) if r.objectName() == name), None)
        self.assertIsNotNone(value, name)
        return value

    def mode(self, name, width=1060):
        self.window.setProperty('mode', name)
        self.window.setWidth(width)
        self.pump()

    def busy(self, value):
        self.host.wallet['ui_operation'] = dict(state='running' if value else 'done', name='refresh_overview')
        self.host.omniStatusUpdated.emit(json.dumps(self.host.wallet))
        self.pump()

    def saved(self, motion):
        desktop_settings.save_settings(dict(reducedMotion=motion))
        receipt = desktop_settings.apply_to_root(self.window)
        self.assertEqual(receipt['source'], 'SAVED')
        self.assertEqual(receipt['property_readback'], 'MATCH')
        self.assertEqual(self.window.property('reducedMotion'), motion)
        self.pump()
        self.assertEqual(desktop_settings.load_settings()['reducedMotion'], motion)

    def overview(self, mode):
        if mode == 'WIDE':
            return self.item('wideWallet')
        return self.item('omniWalletOverview', self.item('popupWallet' if mode == 'POPUP' else 'cryptoWallet'))

    def rendered_slot(self, owner):
        slot = self.item('walletBusyStatus', owner)
        point = slot.mapToScene(QPointF(0, 0))
        image = self.window.grabWindow().copy(round(point.x()), round(point.y()), 18, 18)
        self.assertFalse(image.isNull())
        return image

    def test_saved_motion_reaches_actual_wide_and_popup_consumers(self):
        self.saved(True)
        for mode in ('WIDE', 'POPUP', 'CRYPTO'):
            self.mode(mode)
            overview = self.overview(mode)
            self.assertTrue(overview.property('reducedMotion'), mode)
            self.busy(True)
            self.assertTrue(overview.property('busy'), mode)
            self.assertFalse(self.item('walletBusyIndicator', overview).property('running'), mode)
            self.assertEqual(self.js(self.item('walletBusyStatic', overview), 'Accessible.name'), 'Läser')
            self.saved(False)
            self.assertFalse(overview.property('reducedMotion'), mode)
            self.assertTrue(self.item('walletBusyIndicator', overview).property('running'), mode)
            self.saved(True)

    def test_default_busy_uses_original_native_running_behavior_and_idle_reset(self):
        receipt = desktop_settings.apply_to_root(self.window)
        self.assertEqual(receipt['source'], 'DEFAULT_MISSING')
        overview = self.overview('WIDE')
        self.assertFalse(overview.property('reducedMotion'))
        for busy in (True, False, True, False):
            self.busy(busy)
            spinner = self.item('walletBusyIndicator', overview)
            self.assertEqual(spinner.property('running'), busy)
            self.assertEqual(spinner.isVisible(), busy)
            self.assertFalse(self.item('walletBusyStatic', overview).isVisible())

    def test_selected_busy_is_visible_static_for_three_frames_and_resets(self):
        self.saved(True)
        self.busy(True)
        overview = self.overview('WIDE')
        mark = self.item('walletBusyStatic', overview)
        self.assertTrue(mark.isVisible())
        self.assertFalse(self.item('walletBusyIndicator', overview).property('running'))
        frames = []
        for _ in range(3):
            self.pump(.16)
            frames.append(self.rendered_slot(overview))
        self.assertEqual(frames[0], frames[1])
        self.assertEqual(frames[1], frames[2])
        background = self.js(self.window, 'canvas').name()
        self.assertGreater(sum(frames[0].pixelColor(x, y).name() != background
                               for x in range(18) for y in range(18)), 0)
        self.busy(False)
        self.assertFalse(mark.isVisible())
        self.assertFalse(self.item('walletBusyStatus', overview).isVisible())
        self.busy(True)
        self.assertTrue(mark.isVisible())
        self.assertEqual(frames[0], self.rendered_slot(overview))

    def test_real_settings_keyboard_choice_persists_and_preserves_consumer_bindings(self):
        self.saved(False)
        self.busy(True)
        self.mode('SETTINGS')
        choice = self.item('settingsReducedMotion')
        for expected in (True, False, True):
            choice.forceActiveFocus(Qt.TabFocusReason)
            QTest.keyClick(self.window, Qt.Key_Space)
            self.pump()
            self.assertEqual(self.window.property('reducedMotion'), expected)
            self.assertEqual(choice.property('checked'), expected)
            self.assertEqual(desktop_settings.load_settings()['reducedMotion'], expected)
            self.assertEqual(self.host.saves[-1]['reducedMotion'], expected)
            for mode in ('WIDE', 'POPUP', 'CRYPTO'):
                overview = self.overview(mode)
                self.assertEqual(overview.property('reducedMotion'), expected)
                self.assertEqual(self.item('walletBusyIndicator', overview).property('running'),
                                 bool(overview.property('busy')) and not expected, mode)
        self.assertEqual(len(self.host.saves), 3)
        self.saved(False)
        self.assertFalse(choice.property('checked'))
        self.assertEqual(self.host.calls, [])

    def test_both_saved_themes_narrow_static_slot_preserves_geometry_and_selected_choices(self):
        for theme in THEMES:
            self.js(self.window, 'theme(' + json.dumps(theme) + ')')
            self.saved(True)
            self.busy(True)
            for width in (340, 520, 1060):
                self.mode('WIDE', width)
                overview = self.overview('WIDE')
                slot = self.item('walletBusyStatus', overview)
                self.assertTrue(slot.isVisible())
                self.assertEqual((slot.width(), slot.height()), (18, 18))
                point = slot.mapToItem(overview, QPointF(0, 0))
                self.assertGreaterEqual(point.x(), 0)
                self.assertLessEqual(point.x() + slot.width(), overview.width())
                self.assertLess(point.y() + slot.height(), overview.height())
                reduced_rect = (point.x(), point.y(), slot.width(), slot.height())
                self.saved(False)
                self.assertEqual(slot.mapToItem(overview, QPointF(0, 0)), point)
                self.assertEqual(reduced_rect[2:], (slot.width(), slot.height()))
                self.saved(True)
                mark = self.item('walletBusyStatic', overview)
                self.assertEqual(self.js(mark, 'color'), self.js(self.window, 'RuntimeTheme.GGTheme.muted'))
                self.assertGreaterEqual(contrast(self.js(mark, 'color').name(), self.js(self.window, 'canvas').name()), 3)
                self.assertFalse(self.window.grabWindow().isNull())
            self.mode('POPUP', 340)
            self.busy(False)
            overview = self.overview('POPUP')
            activity = self.item('walletActivityTab', overview)
            self.js(activity, 'clicked()')
            self.assertTrue(activity.property('checked'))
            self.assertTrue(self.js(activity, 'background.children[0].visible'))
            self.saved(False)
            self.assertTrue(activity.property('checked'))
            self.assertTrue(self.js(activity, 'background.children[0].visible'))


def snapshots():
    """RAM-only comparison of unchanged default-mode rendering, fresh engines."""
    SettingsMotionTests.setUpClass()
    case = SettingsMotionTests('test_default_busy_uses_original_native_running_behavior_and_idle_reset')
    rows = {}
    try:
        case.setUp()
        try:
            case.saved(False)
            for theme in THEMES:
                case.js(case.window, 'theme(' + json.dumps(theme) + ')')
                for mode in ('WIDE', 'POPUP'):
                    for width in (340, 1060):
                        case.mode(mode, width)
                        for busy in (False, True):
                            case.busy(busy)
                            case.pump(.3)
                            image = case.window.grabWindow()
                            assert not image.isNull()
                            rows[f'{theme}:{mode}:{width}:{busy}'] = hashlib.sha256(bytes(image.constBits())).hexdigest()
        finally:
            case.tearDown()
            case.doCleanups()
    finally:
        SettingsMotionTests.doClassCleanups()
    return rows


if __name__ == '__main__':
    unittest.main()
