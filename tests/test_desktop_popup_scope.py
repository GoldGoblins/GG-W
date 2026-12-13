"""Actual Qt Popup.Item folder input; offscreen, no OS window activation."""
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
from unittest.mock import patch

ROOT = (Path(os.environ["GG_FOCUS_PROJECT_ROOT"]) if os.environ.get("GG_FOCUS_PROJECT_ROOT")
        else next(parent for parent in Path(__file__).resolve().parents if (parent / "backend").is_dir()))
SOURCE = Path(os.environ.get("GG_FOCUS_SOURCE_ROOT", ROOT))
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_QUICK_CONTROLS_STYLE'] = 'Basic'
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_DISABLE_DISK_CACHE'] = '1'
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QPointF, QTimer, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlContext, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from shiboken6 import delete, isValid
from backend import desktop_operator as operator
from backend.test_artifact_budget import ArtifactBudget
from tests.test_desktop_dialog_operator import Host as ReceiptHost
from backend import desktop_operator as operator


def make_host(source):
    tree = ast.parse(source)
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ChatSurfaceHost')
    definition = ast.parse('class Host(QObject):\n    pass\n').body[0]
    definition.body = [node for node in original.body if isinstance(node, ast.FunctionDef)
                       and (node.name.startswith('_desk_') or node.name == '_poll_desktop_operator')]
    scope = dict(QObject=QObject, time=time, json=json, os=os, Path=Path, Any=object)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])), '<actual host methods>', 'exec'), scope)
    scope['Host']._record_settings_permission_result=ReceiptHost._record_settings_permission_result
    return scope['Host']


QML = '''import QtQuick
import QtQuick.Controls
import QtQuick.Controls as PickerControls
import QtQuick.Dialogs as D
ApplicationWindow {
 id: main; width:1000;height:780;visible:true;title:"Popup scope Main"
 property real deskX:41;property real deskY:42;property string deskShape:"pointer"
 property bool deskFromChrome:false;property int mainClicks:0
 TextField {id: outside;objectName:"mainInput";x:20;y:20;width:170}
 Button {objectName:"mainButton";x:20;y:80;text:"Main only";onClicked:main.mainClicks++}
 Item {objectName:"deskAgentCursor";width:10;height:10;z:10001;x:main.deskX;y:main.deskY
   Rectangle {anchors.fill:parent;color:"gold"}}
 Item {objectName:"packageTransferController";visible:false;width:0;height:0
   property var surfaceHost:fixtureHost
   readonly property QtObject backgroundDialog:background
   D.FolderDialog {id:background;objectName:"packageTransferBackgroundFolderPicker";title:"Popup folder"
      currentFolder:fixtureFolder;options:D.FolderDialog.DontUseNativeDialog;popupType:Popup.Item;modality:Qt.NonModal}
 }
 D.FolderDialog {objectName:"otherFolder";title:"Popup folder";currentFolder:fixtureFolder
    options:D.FolderDialog.DontUseNativeDialog;popupType:Popup.Item;modality:Qt.NonModal}
 Dialog {objectName:"ordinaryPopup";title:"Popup folder";width:300;height:200;popupType:Popup.Item}
}
'''


class PopupScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = contextlib.ExitStack()
        cls.addClassCleanup(cls.resources.close)
        scratch = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-popup-scope020-'))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(scratch), byte_cap=16 * 1024**2))
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setApplicationDisplayName('GG AI Desktop')
        source = (SOURCE / 'backend/chat_surface_host.py').read_text(encoding='utf-8')
        cls.Host = make_host(source)

    def setUp(self):
        self.host = h = self.Host()
        h._external_embed = None; h._desk_job = None; h._desk_dispatching = False
        h._desk_observation_seq = 0
        h._desk_timer = QTimer(h); h._desk_timer.timeout.connect(h._desk_tick)
        h._gpt_tui_busy = lambda: False
        h._tui_hole = lambda: None
        h.walletCaptureToken = lambda: 0
        h.walletCaptureAllowed = lambda token: token == 0
        h._desk_payment_target = lambda cmd, previous=None: None
        self.folder = self.budget.path / self.id().split('.')[-1]
        self.folder.mkdir()
        self.operator_root = self.folder / 'operator'; self.operator_root.mkdir()
        self.root_patch = patch.object(operator, 'ROOT', self.operator_root); self.root_patch.start()
        self.engine = QQmlApplicationEngine()
        self.engine.rootContext().setContextProperty('fixtureHost', self.host)
        self.engine.rootContext().setContextProperty('fixtureFolder', QUrl.fromLocalFile(str(self.folder)))
        self.engine.loadData(QML.encode(), QUrl('file:///popup-scope020.qml'))
        self.main = self.engine.rootObjects()[0]; h._qml_root = self.main
        self.controller = self.main.findChild(QObject, 'packageTransferController')
        self.owner = self.controller.property('backgroundDialog')
        self.other = self.main.findChild(QObject, 'otherFolder')
        self.ordinary = self.main.findChild(QObject, 'ordinaryPopup')
        self.refs = [self.controller, self.owner, self.other, self.ordinary,
                     self.main.findChild(QQuickItem, 'deskAgentCursor')]
        self.extra_owners = []
        QMetaObject.invokeMethod(self.owner, 'open'); QTest.qWait(70)

    def tearDown(self):
        self.host._desk_timer.stop()
        if getattr(self.host, '_desk_window_title', ''):
            self.host._desk_release_dialog()
        self.host._desk_local_scene_cache = {}
        self.host._desk_scoped_local_refs = ()
        for owner in (self.owner, self.other, self.ordinary, *self.extra_owners):
            if isValid(owner):
                QMetaObject.invokeMethod(owner, 'close')
        if isValid(self.main):
            self.main.close()
        if isValid(self.engine):
            self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.host.deleteLater(); QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.root_patch.stop()
        self.budget.check_budget()

    def command(self, action, **fields):
        schema = (operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if action == 'KEY'
                  and fields.get('text') in operator.DIALOG_NAVIGATION_KEYS else operator.SCHEMA_WINDOW_COMMAND)
        return operator.validate_command(dict(schema=schema, command_id='deskop-popup-scope-fixture',
            action=action, window_title='Popup folder', **fields))

    def run_command(self, action, during=None, **fields):
        cmd = self.command(action, **fields)
        for name in (operator.ACTIVE_NAME, operator.RESULT_NAME):
            (self.operator_root / name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(cmd))
        try:
            self.host._desk_start(cmd)
        except Exception as error:
            self.host._desk_finish(cmd, ok=False, **self.host._desk_failure_fields(error, 'COMMAND_START'))
        self.host._desk_timer.stop()
        if during:
            during()
        for _ in range(500):
            if self.host._desk_job is None:
                break
            self.host._desk_tick()
            self.host._desk_timer.stop()
            QCoreApplication.sendPostedEvents()
        self.assertIsNone(self.host._desk_job)
        return json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))

    def bind(self):
        self.host._desk_bind_dialog(self.command('KEY', text='Ctrl+L'))
        return self.host._desk_popup_bound_scope()

    def assert_rejected(self, result):
        self.assertFalse(result['ok'], result)
        self.assertEqual(self.main.property('mainClicks'), 0)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_exact_visible_popup_is_selectable_and_scoped(self):
        result = self.run_command('SNAPSHOT')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['reason_code'], 'OBSERVED')
        self.assertEqual(result['coordinate_space'], 'main-window')
        self.assertEqual(result['window_role'], 'dialog-popup')
        self.assertGreater(result['popup_bounds']['x'], 0)
        self.assertFalse(any('mainInput' in row or 'mainButton' in row for row in result['names']))
        self.assertTrue(any('folderDialogListView' in row for row in result['names']))
        self.assertIs(self.host._desk_window(), self.main)

    def test_main_coordinates_and_gold_cursor_restore(self):
        cursor = self.refs[-1]; parent = cursor.parentItem(); z = cursor.z()
        scope = self.bind()
        self.assertIs(self.host._desk_window(), self.main)
        self.assertIs(self.host._desk_content_item(), scope['popup'])
        self.assertIs(self.host._desk_coordinate_item(), self.main.contentItem())
        self.assertIs(cursor.parentItem(), self.main.contentItem())
        self.assertGreater(cursor.z(), scope['overlay'].z())
        self.assertTrue(self.host._desk_dialog_point_allowed(*self.host._desk_current_cursor()))
        self.host._desk_release_dialog()
        self.assertIs(cursor.parentItem(), parent); self.assertEqual(cursor.z(), z)
        self.assertEqual((self.main.property('deskX'), self.main.property('deskY')), (41,42))

    def test_real_location_select_all_type_and_enter(self):
        self.assertEqual(self.run_command('KEY', text='Ctrl+L')['reason_code'], 'KEYED')
        scope = self.bind()
        bar, field, content, folder = self.host._desk_folder_parts(self.main)
        self.assertIs(bar.window(), self.main)
        self.assertIs(self.host._desk_input_focus(self.main), field)
        point = field.mapToItem(self.main.contentItem(), QPointF(field.width()/2, field.height()/2))
        self.host._desk_release_dialog()
        self.assertEqual(self.run_command('KEY', text='Ctrl+A')['reason_code'], 'KEYED')
        self.assertEqual(field.property('selectedText'), field.property('text'))
        self.assertEqual(self.run_command('KEY', text='Backspace')['reason_code'], 'KEYED')
        target = self.folder / 'chosen'; target.mkdir()
        typed = self.run_command('TYPE', x=round(point.x()), y=round(point.y()), text=str(target))
        self.assertEqual(typed['reason_code'], 'TYPED', typed)
        self.assertEqual(field.property('text'), str(target))
        self.assertEqual(self.run_command('KEY', text='Enter')['reason_code'], 'KEYED')
        QTest.qWait(25)
        self.assertEqual(Path(self.owner.property('currentFolder').toLocalFile()), target)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_location_and_select_all_do_not_reenter_queued_work(self):
        self.bind(); queued = []; QTimer.singleShot(0, lambda: queued.append(True))
        self.host._desk_send_key('Ctrl+L')
        self.host._desk_send_key('Ctrl+A')
        self.assertEqual(queued, [])
        self.assertIs(self.host._desk_scoped_local_chain(self.main)[-1], self.host._desk_content_item())
        self.host._desk_release_dialog(); QCoreApplication.processEvents()
        self.assertEqual(queued, [True])

    def test_hidden_unowned_and_foreign_host_rejected(self):
        QMetaObject.invokeMethod(self.owner, 'close')
        self.assert_rejected(self.run_command('SNAPSHOT'))
        QMetaObject.invokeMethod(self.other, 'open'); QTest.qWait(30)
        self.assert_rejected(self.run_command('SNAPSHOT'))
        QMetaObject.invokeMethod(self.other, 'close')
        QMetaObject.invokeMethod(self.owner, 'open'); QTest.qWait(30)
        self.controller.setProperty('surfaceHost', QObject(self.host))
        self.assert_rejected(self.run_command('SNAPSHOT'))

    def test_nonfolder_popup_and_duplicate_visible_titles_rejected(self):
        QMetaObject.invokeMethod(self.ordinary, 'open'); QTest.qWait(30)
        result = self.run_command('SNAPSHOT')
        self.assertEqual(result['reason_code'], 'DESKTOP_WINDOW_AMBIGUOUS')
        QMetaObject.invokeMethod(self.owner, 'close'); QTest.qWait(10)
        self.assert_rejected(self.run_command('SNAPSHOT'))

    def test_two_folder_implementations_are_ambiguous(self):
        QMetaObject.invokeMethod(self.other, 'open'); QTest.qWait(30)
        result = self.run_command('KEY', text='Ctrl+L')
        self.assert_rejected(result)
        self.assertEqual(result['reason_code'], 'DESKTOP_WINDOW_AMBIGUOUS')

    def test_hidden_retained_sibling_folder_bars_are_outside_scan(self):
        QMetaObject.invokeMethod(self.other, 'open'); QTest.qWait(30)
        QMetaObject.invokeMethod(self.other, 'close'); QTest.qWait(20)
        self.owner.setProperty('visible', True)
        self.assertEqual(self.run_command('KEY', text='Ctrl+L')['reason_code'], 'KEYED')
        self.bind()
        self.assertEqual(len(self.host._desk_folder_parts(self.main)), 4)

    def test_old_local_coordinates_cannot_click_main(self):
        self.assert_rejected(self.run_command('CLICK', x=30, y=90))
        self.assert_rejected(self.run_command('TYPE', x=30, y=30, text='unsafe'))
        self.assert_rejected(self.run_command('MOVE', x=30, y=30))

    def test_native_collision_and_hidden_popup_legacy_selection(self):
        native = QQuickWindow(); native.setFlags(Qt.Dialog); native.setTitle('Popup folder')
        native.setTransientParent(self.main); native.resize(200,150); native.show()
        try:
            self.assertEqual(self.run_command('SNAPSHOT')['reason_code'], 'DESKTOP_WINDOW_AMBIGUOUS')
            QMetaObject.invokeMethod(self.owner, 'close'); QTest.qWait(20)
            self.assertIs(self.host._desk_dialog_window('Popup folder'), native)
        finally:
            native.close(); native.deleteLater()

    def test_private_focused_field_rejected_before_key_or_character(self):
        self.bind(); self.host._desk_send_key('Ctrl+L')
        field = self.host._desk_input_focus(self.main); original = field.property('text')
        field.setProperty('privateSensitive', True)
        for operation in (lambda: self.host._desk_send_char('X'), lambda: self.host._desk_send_key('Space')):
            with self.assertRaises(RuntimeError):
                operation()
        self.assertEqual(field.property('text'), original)

    def test_breadcrumb_right_click_forces_context_menu_item_before_input(self):
        self.bind(); self.host._desk_send_key('Ctrl+L')
        field = self.host._desk_input_focus(self.main)
        context = qmlContext(self.controller)
        def evaluate(expression, obj=field):
            value = QQmlExpression(context, obj, expression)
            result = value.evaluate()
            if isinstance(result, tuple):
                result = result[0]
            self.assertFalse(value.hasError())
            return result
        # Reading the actual installed attached menu proves its original unsafe
        # backend without opening any Popup.Window or making any native window.
        self.assertTrue(evaluate('PickerControls.ContextMenu.menu.popupType === PickerControls.Popup.Window'))
        windows = tuple(self.app.topLevelWindows())
        focus_window = self.app.focusWindow()
        point = field.mapToItem(self.main.contentItem(), QPointF(field.width()/2, field.height()/2))
        right_presses = []
        class Events(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.MouseButtonPress and event.button() == Qt.RightButton:
                    right_presses.append(True)
                return False
        events = Events(self.host); self.main.installEventFilter(events)
        # A missing public import namespace must reject before any right event.
        unimported = QQmlContext(self.engine)
        original_qml_context = qmlContext
        with patch('PySide6.QtQml.qmlContext', side_effect=lambda obj:
                unimported if obj is self.controller else original_qml_context(obj)):
            with self.assertRaisesRegex(RuntimeError, 'DESKTOP_DIALOG_CONTEXT_MENU_UNSAFE'):
                self.host._desk_send_click(round(point.x()), round(point.y()), 'right')
        self.assertEqual(right_presses, [])
        self.assertEqual(self.host._desk_failure_fields(RuntimeError('DESKTOP_DIALOG_CONTEXT_MENU_UNSAFE'),
                         'COMMAND_START')['reason_code'], 'DESKTOP_DIALOG_CONTEXT_MENU_UNSAFE')
        self.assertEqual(tuple(self.app.topLevelWindows()), windows)
        self.assertIs(self.app.focusWindow(), focus_window)
        self.host._desk_release_dialog()
        result = self.run_command('CLICK', x=round(point.x()), y=round(point.y()), button='right')
        QTest.qWait(20)
        self.assertEqual(len(right_presses), 1)
        self.assertTrue(evaluate('PickerControls.ContextMenu.menu.popupType === PickerControls.Popup.Item'))
        self.assertTrue(evaluate('PickerControls.ContextMenu.menu.visible'))
        self.assertEqual(tuple(self.app.topLevelWindows()), windows)
        self.assertIs(self.app.focusWindow(), focus_window)
        self.assertIn(result['reason_code'], ('CLICKED', 'DESKTOP_DIALOG_TARGET_INVALID'))
        # Menu actions/focus are deliberately outside the original strict scope.
        self.bind()
        with self.assertRaises(RuntimeError):
            self.host._desk_send_char('X')
        outside = self.main.findChild(QQuickItem, 'mainInput')
        self.assertTrue(evaluate('PickerControls.ContextMenu.menu.popupType === PickerControls.Popup.Window', outside))
        self.assertTrue(evaluate('(function(){ PickerControls.ContextMenu.menu.close(); return true; })()'))

    def test_unsafe_breadcrumb_context_menu_command_rejected_before_right_input(self):
        self.assertEqual(self.run_command('KEY', text='Ctrl+L')['reason_code'], 'KEYED')
        self.bind(); field = self.host._desk_input_focus(self.main)
        context = qmlContext(self.controller)
        point = field.mapToItem(self.main.contentItem(), QPointF(field.width()/2, field.height()/2))
        self.host._desk_release_dialog()
        windows = tuple(self.app.topLevelWindows()); right_presses = []
        focus_window = self.app.focusWindow()
        class Events(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.MouseButtonPress and event.button() == Qt.RightButton:
                    right_presses.append(True)
                return False
        events = Events(self.host); self.main.installEventFilter(events)
        unimported = QQmlContext(self.engine); original_qml_context = qmlContext
        with patch('PySide6.QtQml.qmlContext', side_effect=lambda obj:
                unimported if obj is self.controller else original_qml_context(obj)):
            result = self.run_command('CLICK', x=round(point.x()), y=round(point.y()), button='right')
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason_code'], 'DESKTOP_DIALOG_CONTEXT_MENU_UNSAFE')
        self.assertEqual(result['text'], '')
        self.assertEqual(right_presses, [])
        self.assertEqual(tuple(self.app.topLevelWindows()), windows)
        self.assertIs(self.app.focusWindow(), focus_window)
        expression = QQmlExpression(context, field,
            'PickerControls.ContextMenu.menu.popupType === PickerControls.Popup.Window && !PickerControls.ContextMenu.menu.visible')
        value = expression.evaluate()
        self.assertFalse(expression.hasError())
        self.assertIs(value[0] if isinstance(value, tuple) else value, True)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_transparent_and_minimized_popup_are_not_visible_targets(self):
        scope = self.bind(); scope['popup'].setOpacity(0)
        with self.assertRaises(RuntimeError):
            self.host._desk_check_binding()
        scope['popup'].setOpacity(1)
        self.main.setVisibility(QQuickWindow.Visibility.Minimized)
        with self.assertRaises(RuntimeError):
            self.host._desk_check_binding()

    def test_failed_popup_visual_grab_has_no_native_capture_fallback(self):
        from PySide6.QtGui import QScreen
        with patch.object(self.host, '_desk_grab_qml', return_value=False), \
                patch.object(QScreen, 'grabWindow', side_effect=AssertionError('NATIVE_CAPTURE_FORBIDDEN')):
            result = self.run_command('SNAPSHOT', visual=True)
        self.assertEqual(result['reason_code'], 'OBSERVED')
        self.assertEqual(result['image'], '')
        self.assertEqual(result['coordinate_space'], 'main-window')

    def test_unrelated_logical_focus_cannot_receive_key_or_type(self):
        self.bind()
        outside = self.main.findChild(QQuickItem, 'mainInput'); outside.forceActiveFocus()
        for key in ('Space', 'Ctrl+L', 'Ctrl+A', 'Enter'):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                self.host._desk_send_key(key)
        with self.assertRaises(RuntimeError):
            self.host._desk_send_char('X')
        self.assertEqual(outside.property('text'), '')

    def test_owner_and_popup_private_heavy_and_web_scope_rejected(self):
        for target in ('owner', 'popup', 'web', 'heavy'):
            with self.subTest(target=target):
                scope = self.bind()
                obj = self.owner if target == 'owner' else scope['popup']
                old_name = obj.objectName()
                if target in ('owner', 'popup'):
                    obj.setProperty('privateSensitive', True)
                elif target == 'web':
                    self.host._desk_is_web_surface = lambda item: item is obj
                else:
                    obj.setObjectName('workspaceCodeEditor')
                with self.assertRaises(RuntimeError):
                    self.host._desk_check_binding()
                if target in ('owner', 'popup'):
                    obj.setProperty('privateSensitive', False)
                elif target == 'web':
                    del self.host._desk_is_web_surface
                else:
                    obj.setObjectName(old_name)
                self.host._desk_release_dialog()

    def test_popup_reparent_and_identity_replacement_rejected(self):
        scope = self.bind(); popup = scope['popup']; parent = popup.parentItem()
        popup.setParentItem(self.main.contentItem())
        with self.assertRaises(RuntimeError):
            self.host._desk_check_binding()
        popup.setParentItem(parent); self.host._desk_release_dialog()
        def replace():
            QMetaObject.invokeMethod(self.owner, 'close')
            QMetaObject.invokeMethod(self.other, 'open')
        self.assert_rejected(self.run_command('CLICK', x=450, y=400, during=replace))

    def test_valid_same_title_replacement_cannot_retarget_existing_binding(self):
        self.bind()
        component = QQmlComponent(self.engine)
        component.setData(b'''import QtQuick
import QtQuick.Controls
import QtQuick.Controls as PickerControls
import QtQuick.Dialogs as D
Item {objectName:"packageTransferController";property var surfaceHost:fixtureHost
readonly property QtObject backgroundDialog:dialog
D.FolderDialog {id:dialog;objectName:"packageTransferBackgroundFolderPicker";title:"Popup folder"
currentFolder:fixtureFolder;popupType:Popup.Item;options:D.FolderDialog.DontUseNativeDialog;modality:Qt.NonModal}}
''', QUrl('file:///replacement-popup.qml'))
        self.assertFalse(component.isError())
        replacement = component.create(self.engine.rootContext())
        replacement.setParent(self.main); replacement.setParentItem(self.main.contentItem())
        owner = replacement.property('backgroundDialog')
        self.refs.extend((component, replacement, owner)); self.extra_owners.append(owner)
        QMetaObject.invokeMethod(self.owner, 'close'); self.controller.setObjectName('retiredController')
        QMetaObject.invokeMethod(owner, 'open'); QTest.qWait(30)
        with self.assertRaisesRegex(RuntimeError, 'DESKTOP_WINDOW_CHANGED'):
            self.host._desk_check_binding()
        self.host._desk_release_dialog()
        self.assertTrue(self.run_command('SNAPSHOT')['ok'])

    def test_original_root_scene_window_and_dead_popup_rejected(self):
        scope = self.bind(); original = self.host._qml_root
        foreign = QQuickWindow(); foreign.resize(800,600); foreign.show()
        try:
            self.host._qml_root = foreign
            with self.assertRaisesRegex(RuntimeError, 'DESKTOP_WINDOW_CHANGED'):
                self.host._desk_check_binding()
            self.host._qml_root = original
            self.engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            with self.assertRaisesRegex(RuntimeError, 'DESKTOP_WINDOW_CHANGED'):
                self.host._desk_check_binding()
        finally:
            self.host._qml_root = original; foreign.close(); foreign.deleteLater()

    def test_no_activation_calls_in_popup_methods(self):
        changed = (SOURCE/'backend/chat_surface_host.py').read_text(encoding='utf-8')
        tree = ast.parse(changed)
        forbidden = {'requestActivate', 'activateWindow', 'setActiveWindow', 'SetForegroundWindow', 'BringWindowToTop'}
        original = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ChatSurfaceHost')
        for method in original.body:
            if isinstance(method, ast.FunctionDef) and method.name.startswith('_desk_'):
                for node in ast.walk(method):
                    if isinstance(node, ast.Attribute):
                        self.assertNotIn(node.attr, forbidden)


if __name__ == "__main__":
    unittest.main()
