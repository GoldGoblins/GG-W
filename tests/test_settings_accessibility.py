"""Installed SETTINGS accessibility, logical focus and typed persistence."""
from __future__ import annotations

from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SOURCE_PATHS = ("qml/components/GgButton.qml", "qml/components/SettingsChatModule.qml",
                "qml/components/SettingsPopup.qml", "qml/Main.qml", "backend/desktop_settings.py")
# Every product case below consumes these exact installed source bytes.
# No transform, candidate builder or runtime packet is imported under test.
PAIRS = {path: (None, (ROOT/path).read_text(encoding="utf-8")) for path in SOURCE_PATHS}


def block(source, name):
    match = re.search(r'(?m)^    function ' + re.escape(name) + r'\(', source)
    if not match: raise AssertionError(name)
    start = source.index('{', match.end())
    cursor, depth = start + 1, 1
    while depth:
        char = source[cursor]
        if char in "\"'":
            quote = char
            cursor += 1
            while source[cursor] != quote:
                cursor += 2 if source[cursor] == '\\' else 1
        elif source.startswith('//', cursor):
            cursor = source.index('\n', cursor)
        elif char == '{': depth += 1
        elif char == '}': depth -= 1
        cursor += 1
    return source[match.start():cursor]


class SettingsAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        outer = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-settings-access022-'))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(outer)))
        cls.scratch = cls.budget.path
        runtime = cls.scratch/'runtime'
        runtime.mkdir()
        cls.contexts.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM': 'offscreen', 'QT_QUICK_BACKEND': 'software',
            'QT_QUICK_CONTROLS_STYLE': 'Basic', 'QML_DISABLE_DISK_CACHE': '1',
            'TEMP': str(cls.scratch), 'TMP': str(cls.scratch), 'GG_RUNTIME_DIR': str(runtime)}))
        shutil.copytree(ROOT/'qml', cls.scratch/'qml', ignore=shutil.ignore_patterns('__pycache__', '*.qmlc'))
        for path, (_, after) in PAIRS.items():
            destination = cls.scratch/path
            destination.parent.mkdir(exist_ok=True, parents=True)
            destination.write_text(after, encoding='utf-8', newline='\n')
        cls.budget.check_budget()
        from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == 'nt':
            fonts = Path(os.environ.get('SystemRoot', 'C:/Windows'))/'Fonts'
            for name in ('consola.ttf', 'consolab.ttf', 'segoeui.ttf', 'seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(fonts/name))
            QFont.insertSubstitution('monospace', 'Consolas')

    def setUp(self):
        from PySide6.QtQml import QQmlEngine
        from PySide6.QtQuick import QQuickItem, QQuickWindow
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))
        self.objects, self.components = [], []

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        for obj in reversed(self.objects):
            if hasattr(obj, 'close'): obj.close()
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings, self.warnings)

    def qml(self, source):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent
        component = QQmlComponent(self.engine)
        url = QUrl.fromLocalFile(str(self.scratch/'qml/AccessFixture.qml'))
        component.setData(source.encode(), url)
        self.components.append(component)
        self.assertTrue(component.isReady(), [error.toString() for error in component.errors()])
        obj = component.create()
        self.assertIsNotNone(obj, [error.toString() for error in component.errors()])
        self.objects.append(obj)
        self.app.processEvents()
        return obj

    def eval(self, obj, expression):
        from PySide6.QtQml import QQmlExpression, qmlContext
        value = QQmlExpression(qmlContext(obj), obj, expression)
        result = value.evaluate()
        self.assertFalse(value.hasError(), value.error().toString())
        return result[0] if isinstance(result, tuple) else result

    def keys(self, item, key, *, auto=False):
        # QKeyEvent is sent only to this owned offscreen scene. There is no
        # native keyboard injection, application activation or OS focus call.
        from PySide6.QtCore import QCoreApplication, QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        item.forceActiveFocus(Qt.TabFocusReason)
        event = QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, '', auto, 1)
        QCoreApplication.sendEvent(item, event)
        QCoreApplication.sendEvent(item, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier))
        self.app.processEvents()

    def at_action(self, item, action, *, advertised=True):
        from PySide6.QtGui import QAccessible, QAccessibleActionInterface
        interface = QAccessible.queryAccessibleInterface(item)
        self.assertIsNotNone(interface, item.objectName())
        actions = interface.actionInterface()
        self.assertIsNotNone(actions, item.objectName())
        name = (QAccessibleActionInterface.pressAction() if action == 'press'
                else QAccessibleActionInterface.toggleAction())
        if advertised: self.assertIn(name, actions.actionNames(), item.objectName())
        actions.doAction(name)
        self.app.processEvents()

    def child(self, parent, name):
        from PySide6.QtCore import QObject
        from PySide6.QtQuick import QQuickItem
        item = parent.findChild(QQuickItem, name)
        if item is None: item = parent.findChild(QObject, name)
        if item is None:
            item = next((child for child in self.visual_items(parent) if child.objectName() == name), None)
        self.assertIsNotNone(item, name)
        return item

    def visual_items(self, parent):
        from PySide6.QtQuick import QQuickItem
        pending = [parent] if isinstance(parent, QQuickItem) else list(parent.findChildren(QQuickItem))
        seen, result = set(), []
        while pending:
            item = pending.pop()
            if id(item) in seen: continue
            seen.add(id(item)); result.append(item)
            self.assertLess(len(seen), 4096)
            pending.extend(item.childItems())
        return result

    def test_installed_settings_paths_have_scoped_accessibility_and_no_native_activation(self):
        self.assertIn("Accessible.CheckBox", PAIRS["qml/components/GgButton.qml"][1])
        self.assertIn("Accessible.RadioButton", PAIRS["qml/components/SettingsChatModule.qml"][1])
        self.assertIn("sidebarCompact", PAIRS["qml/components/SettingsPopup.qml"][1])
        self.assertIn('"reducedMotion": False', PAIRS["backend/desktop_settings.py"][1])
        main = PAIRS["qml/Main.qml"][1]
        functions = "\n".join(block(main, name) for name in (
            "settingsContainsItem", "settingsReturnTarget", "openSettings", "closeSettings"))
        self.assertNotRegex(functions, r"requestActivate|SetForegroundWindow|SetFocus|\.raise\(")
        self.assertIn("root.active && ownedFocus && target", functions)
        self.assertIn("root.settingsContainsItem(root.contentItem, target)", functions)

    def test_existing_button_keys_disabled_repeat_and_static_checked_state(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        obj = self.qml('''import QtQuick
import "components" as GG
Item {width:300;height:100;property int clicks:0
 GG.GgButton {id:button;objectName:"button";text:"Existing choice";checkable:true;checked:true;onClicked:parent.clicks+=1}
}''')
        button = self.child(obj, 'button')
        for key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space): self.keys(button, key)
        self.assertEqual(obj.property('clicks'), 3)
        self.keys(button, Qt.Key_Space, auto=True)
        self.assertEqual(obj.property('clicks'), 3)
        button.setProperty('enabled', False)
        self.keys(button, Qt.Key_Return)
        self.assertEqual(obj.property('clicks'), 3)
        self.assertTrue(button.property('checked'))
        self.assertEqual(self.eval(button, 'Accessible.checked'), True)
        self.assertEqual(self.eval(button, 'Accessible.name'), 'Existing choice')
        self.assertEqual(self.eval(button, 'Accessible.role'), QAccessible.Role.CheckBox.value)

    def test_engine_choices_actual_keys_and_narrow_wrap(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        obj = self.qml('''import QtQuick
import "components" as GG
GG.SettingsChatModule {width:220;height:implicitHeight;property int changes:0
 onEngineTargetChangedByUser:function(value){engineTarget=value;changes+=1}
}''')
        for suffix, target in (('Gpt', 'GPT_TUI'), ('Flow', 'FLOW_TUI'), ('Grok', 'GROK_TUI')):
            button = self.child(obj, 'settingsEngine'+suffix)
            self.keys(button, Qt.Key_Space)
            self.assertEqual(obj.property('engineTarget'), target)
            self.assertTrue(self.eval(button, 'Accessible.checked'))
            self.assertEqual(self.eval(button, 'Accessible.role'), QAccessible.Role.RadioButton.value)
            self.assertGreaterEqual(button.x(), 0)
            self.assertLessEqual(button.x()+button.width(), 220)
        self.assertEqual(obj.property('changes'), 3)
        # Tab uses actual item focus traversal, without platform hooks.
        self.assertIsNotNone(self.child(obj, 'settingsEngineGpt').nextItemInFocusChain())

    def test_tab_moves_between_engine_choices_in_actual_offscreen_scene(self):
        from PySide6.QtCore import QCoreApplication, QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        win = self.qml('''import QtQuick
import QtQuick.Controls
import "components" as GG
ApplicationWindow {width:600;height:300;visible:true
 GG.SettingsChatModule {objectName:"chat";width:500;height:implicitHeight}
}''')
        first = self.child(win, 'settingsEngineGrok')
        second = self.child(win, 'settingsEngineGpt')
        first.forceActiveFocus(Qt.TabFocusReason)
        QCoreApplication.sendEvent(win, QKeyEvent(QEvent.KeyPress, Qt.Key_Tab, Qt.NoModifier))
        self.app.processEvents()
        self.assertTrue(second.hasActiveFocus())

    def test_accessible_interfaces_activate_same_actions_and_honor_visibility_enabled(self):
        win = self.qml('''import QtQuick
import QtQuick.Controls
import "components" as GG
ApplicationWindow {id:owner;width:700;height:400;visible:true
 property bool selected:false
 property int clicks:0
 property int engineChanges:0
 GG.GgButton {objectName:"boundToggle";checkable:true;checked:owner.selected;text:"Bound toggle"
  onClicked:{owner.clicks+=1;owner.selected=!owner.selected}}
 GG.SettingsChatModule {objectName:"engineModule";y:60;width:500;height:implicitHeight
  onEngineTargetChangedByUser:function(value){engineTarget=value;owner.engineChanges+=1}}
}''')
        button = self.child(win, 'boundToggle')
        self.at_action(button, 'toggle')
        self.assertEqual(win.property('clicks'), 1)
        self.assertTrue(button.property('checked'))
        win.setProperty('selected', False)
        self.assertFalse(button.property('checked'), 'AT must preserve the external checked binding')
        button.setEnabled(False); self.at_action(button, 'toggle', advertised=False)
        button.setEnabled(True); button.setVisible(False); self.at_action(button, 'toggle', advertised=False)
        self.assertEqual(win.property('clicks'), 1)
        engine = self.child(win, 'engineModule')
        choice = self.child(win, 'settingsEngineGpt')
        self.at_action(choice, 'toggle')
        self.assertEqual(engine.property('engineTarget'), 'GPT_TUI')
        self.at_action(choice, 'press', advertised=False)
        self.assertEqual(win.property('engineChanges'), 2)
        for flag in ('enabled', 'visible'):
            engine.setProperty('engineTarget', 'GROK_TUI')
            choice.setProperty(flag, False)
            self.at_action(choice, 'press', advertised=False)
            self.at_action(choice, 'toggle', advertised=False)
            self.assertEqual(engine.property('engineTarget'), 'GROK_TUI')
            self.assertEqual(win.property('engineChanges'), 2)
            choice.setProperty(flag, True)
        owner = self.popup()
        popup = self.child(owner, 'popup')
        popup.setProperty('reducedMotion', True)
        toggle = self.child(popup, 'settingsSidebarToggleControl')
        self.at_action(toggle, 'press')
        self.assertTrue(popup.property('sidebarCollapsed'))
        for flag in ('enabled', 'visible'):
            toggle.setProperty(flag, False)
            self.at_action(toggle, 'press', advertised=False)
            self.assertTrue(popup.property('sidebarCollapsed'))
            toggle.setProperty(flag, True)
        nav = self.child(popup, 'settingsNavCHAT')
        self.at_action(nav, 'toggle')
        self.assertEqual(popup.property('page'), 'CHAT')
        self.at_action(nav, 'press', advertised=False)
        self.assertEqual(popup.property('page'), 'CHAT')
        for flag in ('enabled', 'visible'):
            popup.setProperty('page', 'APPEARANCE'); nav.setProperty(flag, False)
            self.at_action(nav, 'press', advertised=False); self.at_action(nav, 'toggle', advertised=False)
            self.assertEqual(popup.property('page'), 'APPEARANCE')
            nav.setProperty(flag, True)
        reset = self.child(popup, 'settingsResetButton')
        resets = []
        popup.resetVisualRequested.connect(lambda: resets.append(True))
        self.at_action(reset, 'press')
        self.assertEqual(len(resets), 1)
        for flag in ('enabled', 'visible'):
            reset.setProperty(flag, False)
            self.at_action(reset, 'press', advertised=False)
            self.assertEqual(len(resets), 1)
            reset.setProperty(flag, True)

    def popup(self):
        return self.qml('''import QtQuick
import QtQuick.Controls
import "components" as GG
ApplicationWindow {id:owner;width:900;height:700;visible:true;property int motionChanges:0
 GG.SettingsPopup {objectName:"popup";visible:true
  onReducedMotionChangedByUser:function(value){reducedMotion=value;owner.motionChanges+=1}
 }
}''')

    def test_popup_nav_keyboard_narrow_geometry_motion_and_active_choice(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        from PySide6.QtTest import QTest
        owner = self.popup()
        popup = self.child(owner, 'popup')
        self.assertEqual(popup.width(), 760)
        nav = self.child(popup, 'settingsNavCHAT')
        self.keys(nav, Qt.Key_Return)
        self.assertEqual(popup.property('page'), 'CHAT')
        self.keys(nav, Qt.Key_Down)
        self.assertTrue(self.child(popup, 'settingsNavWORKSPACE').hasActiveFocus())
        toggle = self.child(popup, 'settingsSidebarToggleControl')
        self.keys(toggle, Qt.Key_Space)
        QTest.qWait(15)
        animation = self.child(popup, 'settingsSidebarWidthAnimation')
        self.assertTrue(animation.property('running'))
        motion = self.child(popup, 'settingsReducedMotion')
        self.keys(motion, Qt.Key_Space)
        self.assertTrue(popup.property('reducedMotion'))
        self.assertFalse(self.child(popup, 'settingsSidebarMotion').property('enabled'))
        self.assertTrue(motion.property('checked'))
        self.assertEqual(self.eval(motion, 'Accessible.role'), QAccessible.Role.CheckBox.value)
        # Qt Behavior.enabled suppresses subsequent transitions. Its already
        # running transition is allowed to finish at the original 140ms limit;
        # immediate cancellation remains an explicit proposal limitation.
        QTest.qWait(160)
        self.assertFalse(animation.property('running'))
        self.assertEqual(owner.property('motionChanges'), 1)
        self.assertTrue(self.eval(nav, 'Accessible.checked'))
        popup.setProperty('sidebarCollapsed', False)
        self.app.processEvents()
        self.assertFalse(animation.property('running'), 'Reduced motion must suppress new sidebar transitions')
        owner.setProperty('width', 340)
        self.app.processEvents()
        QTest.qWait(170)
        self.assertEqual(popup.width(), 316)
        self.assertTrue(popup.property('sidebarCompact'))
        self.assertEqual(self.child(popup, 'settingsReducedMotion').property('text'), '0')
        reset = self.child(popup, 'settingsResetButton')
        self.assertAlmostEqual(reset.x(), (reset.parentItem().width() - reset.property('implicitWidth')) / 2)
        icons = [item for item in self.visual_items(popup) if item.property('colorKey') == 'ui.SettingsPopup.3']
        self.assertEqual(len(icons), 10)
        for icon in icons:
            self.assertAlmostEqual(icon.x(), (icon.parentItem().width() - icon.property('implicitWidth')) / 2)
        # Selected page remains explicit with motion disabled and compact icons.
        self.assertEqual(popup.property('page'), 'CHAT')
        self.assertTrue(self.eval(nav, 'Accessible.checked'))
        self.assertLessEqual(motion.x()+motion.width(), motion.parentItem().width())
        owner.setProperty('width', 1000)
        self.app.processEvents()
        self.assertEqual(popup.width(), 760)
        self.assertFalse(popup.property('sidebarCompact'))

    def focus_fixture(self):
        source = PAIRS['qml/Main.qml'][1]
        methods = '\n'.join(block(source, name) for name in (
            'settingsContainsItem', 'settingsReturnTarget', 'openSettings', 'closeSettings'))
        return self.qml('''import QtQuick
import QtQuick.Controls
ApplicationWindow {id:win;width:800;height:600;visible:true
 Item {id:root;objectName:"focusRoot";anchors.fill:parent
  property bool active:true
  property Item contentItem:root
  readonly property Item activeFocusItem:win.activeFocusItem
  property bool settingsOpen:false
  property var settingsPreviousFocus:null
  property bool settingsMoved:false
  property real settingsX:0
  function positionSettingsPopup(){}
  function raiseFloatingPanel(panel){panel.focus=true;panel.forceActiveFocus()}
  QtObject{id:workspace;function closeSettings(){}}
  TextInput{id:opener;objectName:"opener";width:100;height:30;text:"source"}
  Item {id:settingsPopup;objectName:"settings";visible:root.settingsOpen;x:120;width:300;height:200
   TextInput{objectName:"settingsField";width:100;height:30;text:"settings"}
  }
  TextInput{objectName:"sibling";x:450;width:100;height:30;text:"commands"}
''' + methods + '\n }\n}')

    def test_main_exact_focus_functions_restore_only_same_active_scene(self):
        win = self.focus_fixture()
        root = self.child(win, 'focusRoot')
        opener, field = self.child(root, 'opener'), self.child(root, 'settingsField')
        sibling = self.child(root, 'sibling')
        opener.forceActiveFocus()
        self.eval(root, 'openSettings()')
        field.forceActiveFocus()
        self.eval(root, 'closeSettings()')
        self.assertTrue(opener.hasFocus())
        # A later focused sibling is never displaced by Settings closing.
        opener.forceActiveFocus(); self.eval(root, 'openSettings()')
        sibling.forceActiveFocus(); self.eval(root, 'closeSettings()')
        self.assertTrue(sibling.hasFocus())
        # Inactive GG and detached/hidden/disabled return targets fail closed.
        for mutation in ('root.active=false', 'opener.visible=false', 'opener.enabled=false', 'opener.parent=null'):
            if mutation == 'opener.parent=null':
                opener.setParentItem(root)
            opener.setVisible(True); opener.setEnabled(True); root.setProperty('active', True)
            opener.forceActiveFocus(); self.eval(root, 'openSettings()'); field.forceActiveFocus()
            if mutation.startswith('root.'): root.setProperty('active', False)
            elif mutation.endswith('visible=false'): opener.setVisible(False)
            elif mutation.endswith('enabled=false'): opener.setEnabled(False)
            else: opener.setParentItem(None)
            self.eval(root, 'closeSettings()')
            self.assertIsNone(root.property('settingsPreviousFocus'))
            self.assertFalse(opener.hasActiveFocus(), mutation)
        opener.setParentItem(root)

    def test_typed_motion_persistence_real_file_and_qt_hydration(self):
        spec = importlib.util.spec_from_file_location('owned_desktop_settings', self.scratch/'backend/desktop_settings.py')
        settings = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(settings)
        path = self.scratch/'settings-motion.json'
        for raw, expected in ((True, True), (False, False), ('false', False), ('true', False), (1, False), (None, False)):
            self.assertEqual(settings.normalize_settings({'reducedMotion': raw})['reducedMotion'], expected)
        settings.save_settings({'reducedMotion': True, 'engineTarget': 'GPT_TUI'}, path=path)
        data, provenance = settings.load_settings_report(path)
        self.assertTrue(data['reducedMotion'])
        self.assertEqual(provenance['fields']['reducedMotion'], 'SAVED')
        # Use the real property map and production hydrate setter, rather than
        # asserting the normalizer alone. Every property stays a typed Qt value.
        props = ['property bool desktopSettingsHydrating:false']
        for key, prop in settings._ROOT_KEYS.items():
            value = data[key]
            qtype = 'bool' if type(value) is bool else 'real' if isinstance(value, (int,float)) else 'var'
            props.append('property '+qtype+' '+prop+': '+json.dumps(value))
        obj = self.qml('import QtQuick\nQtObject {\n'+'\n'.join(props)+'\n}')
        receipt = settings.apply_to_root(obj, data)
        row = next(row for row in receipt['fields'] if row['key'] == 'reducedMotion')
        self.assertEqual(row['state'], 'MATCH')
        self.assertIs(obj.property('reducedMotion'), True)
        self.assertFalse(obj.property('desktopSettingsHydrating'))
        with patch.object(settings, 'SETTINGS_PATH', path):
            payload = dict(data, reducedMotion=False)
            obj.setProperty('reducedMotion', False)
            receipt = settings.save_settings_with_receipt(obj, payload)
            self.assertEqual(receipt['persistence'], 'SAVED')
            self.assertIs(settings.load_settings(path)['reducedMotion'], False)
        path.unlink()

    def test_real_main_motion_handler_serialization_and_atomic_receipt(self):
        from PySide6.QtCore import QObject, Slot
        spec = importlib.util.spec_from_file_location('owned_motion_receipts', self.scratch/'backend/desktop_settings.py')
        settings = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(settings)
        path = self.scratch/'main-motion.json'
        payloads = []

        class Host(QObject):
            @Slot(str, result=str)
            def saveDesktopSettingsWithStatus(host, raw):
                payload = json.loads(raw)
                payloads.append(payload)
                with patch.object(settings, 'SETTINGS_PATH', path):
                    return json.dumps(settings.save_settings_with_receipt(host.root, payload))

        host = Host()
        self.objects.append(host)
        self.engine.rootContext().setContextProperty('ownedMotionHost', host)
        props = ['property bool desktopSettingsHydrating:false', 'property var surfaceHost:ownedMotionHost',
                 'property string desktopSettingsStatus:""', 'property string desktopSettingsDetail:""',
                 'property string desktopSettingsReceiptJson:""']
        for key, prop in settings._ROOT_KEYS.items():
            value = settings.DEFAULTS[key]
            qtype = 'bool' if type(value) is bool else 'real' if isinstance(value, (int,float)) else 'var'
            props.append('property '+qtype+' '+prop+': '+json.dumps(value))
        source = PAIRS['qml/Main.qml'][1]
        functions = '\n'.join(block(source, name) for name in (
            'colorHex', 'acceptDesktopSettingsReceipt', 'persistDesktopSettings'))
        handler = re.search(r'(?ms)^        onReducedMotionChangedByUser: function\(value\) \{(.*?)\n        \}', source).group(1)
        obj = self.qml('import QtQuick\nimport "components" as RuntimeTheme\nQtObject {id:root\n'
                       +'\n'.join(props)+'\n'+functions+'\nfunction chooseMotion(value){'+handler+'\n}\n}')
        host.root = obj
        self.eval(obj, 'chooseMotion(true)')
        self.assertIs(payloads[-1]['reducedMotion'], True)
        self.assertIs(settings.load_settings(path)['reducedMotion'], True)
        receipt = json.loads(obj.property('desktopSettingsReceiptJson'))
        self.assertEqual(receipt['persistence'], 'SAVED')
        self.assertEqual(next(row['state'] for row in receipt['fields'] if row['key']=='reducedMotion'), 'MATCH')
        obj.setProperty('desktopSettingsHydrating', True)
        self.eval(obj, 'chooseMotion(false)')
        self.assertEqual(len(payloads), 1, 'Hydration guard must prevent an early save')
        self.assertIs(settings.load_settings(path)['reducedMotion'], True)
        path.unlink()

    def test_theme_profile_chooser_existing_button_selects_without_animation(self):
        from PySide6.QtCore import Qt
        from PySide6.QtQuick import QQuickItem
        obj = self.qml('''import QtQuick
import "components" as GG
GG.VisualProfilesModule {width:540;height:implicitHeight;property int changes:0
 themesJson:'[{"id":"obsidian-ledger","name":"Obsidian / Ledger"},{"id":"owned-test-theme","name":"Owned test theme"}]'
 profilesJson:'[{"id":"standard","name":"Standard"}]'
 onThemeRequested:function(value){themeId=value;changes+=1}
}''')
        choices = [item for item in self.visual_items(obj) if item.property('text') == 'Owned test theme']
        button = next(item for item in choices if item.metaObject().indexOfSignal('clicked()') >= 0)
        self.keys(button, Qt.Key_Return)
        self.assertEqual(obj.property('themeId'), 'owned-test-theme')
        self.assertTrue(button.property('checked'))
        self.assertTrue(self.eval(button, 'Accessible.checked'))
        self.assertEqual(obj.property('changes'), 1)
        # This is selection behavior with a synthetic second row, not evidence
        # that GG ships or renders a second complete color theme.

    def test_existing_popup_and_palette_regressions_use_installed_qml(self):
        modules = []
        for name in ('test_popup_backdrop', 'test_gg_palette'):
            spec = importlib.util.spec_from_file_location('existing_'+name, ROOT/'tests'/(name+'.py'))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            modules.append(module)
        popup, palette = modules
        with patch.object(popup, 'PROJECT', self.scratch), patch.object(palette, 'ROOT', self.scratch):
            suite = unittest.TestSuite((
                unittest.defaultTestLoader.loadTestsFromModule(popup),
                unittest.defaultTestLoader.loadTestsFromModule(palette)))
            outcome = unittest.TestResult()
            suite.run(outcome)
        self.assertEqual(outcome.testsRun, 10)
        self.assertFalse(outcome.failures, outcome.failures)
        self.assertFalse(outcome.errors, outcome.errors)


if __name__ == '__main__':
    started = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SettingsAccessTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({'tests': result.testsRun, 'failures': len(result.failures),
                      'errors': len(result.errors), 'seconds': round(time.monotonic()-started, 3),
                      'offscreen_only': True, 'canonical_writes': 0,
                      'final_budget': SettingsAccessTests.budget.last_check,
                      'scratch_cleaned': not SettingsAccessTests.budget.path.exists()}))
    sys.exit(0 if result.wasSuccessful() else 1)
