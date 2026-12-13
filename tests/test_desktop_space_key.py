"""Real Qt regression for the production GG Desktop KEY Space dispatch.

Portable unittest: copy to tests/ or run this module directly. The candidate
runner supplies only an isolated replacement source; no main UI is imported.
"""
from __future__ import annotations

import ast
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT = next(p for p in Path(__file__).resolve().parents
               if (p / 'backend/chat_surface_host.py').is_file())
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))
SOURCE = Path(os.environ.get('GG_DESK_KEY_TEST_SOURCE',
                            PROJECT / 'backend/chat_surface_host.py'))


def production_host_type():
    tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
    original = next(n for n in tree.body
                    if isinstance(n, ast.ClassDef) and n.name == 'ChatSurfaceHost')
    names = {'_desk_send_key', '_desk_send_char', '_desk_send_type'}
    body = [n for n in original.body
            if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in body} == names
    fixture = ast.parse('class ProductionMethods: pass').body[0]
    fixture.body = body
    scope = {'os': os}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fixture], type_ignores=[])),
                 str(SOURCE), 'exec'), scope)
    return scope['ProductionMethods']


class DesktopSpaceKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        scratch = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-key009-tests-'))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(scratch)))
        from unittest.mock import patch
        cls.contexts.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM': 'offscreen', 'QSG_RHI_BACKEND': 'software',
            'QML_DISABLE_DISK_CACHE': '1', 'QT_QUICK_CONTROLS_STYLE': 'Basic',
            'TEMP': str(cls.budget.path), 'TMP': str(cls.budget.path)}))
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.Host = production_host_type()

    def setUp(self):
        from PySide6.QtCore import QObject, QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(b'''
import QtQuick
import QtQuick.Controls
Item {
    id: root; width: 640; height: 240
    property int buttonClicks: 0
    TextArea {
        objectName: "editor"; x: 10; y: 10; width: 450; height: 160
        text: "AB"; focus: true; selectByMouse: true
    }
    Button {
        objectName: "actionButton"; x: 480; y: 10; width: 140; height: 40
        text: "Action"; onClicked: root.buttonClicks += 1
    }
}
''', QUrl('file:///gg-key009-owned-fixture.qml'))
        self.assertTrue(self.component.isReady(), str(self.component.errors()))
        self.root = self.component.create()
        self.assertIsNotNone(self.root)
        self.window = QQuickWindow()
        self.window.resize(640, 240)
        self.root.setParentItem(self.window.contentItem())
        self.editor = self.root.findChild(QObject, 'editor')
        self.button = self.root.findChild(QObject, 'actionButton')
        self.host = self.Host()
        self.host._external_embed = None
        self.host._desk_window = lambda: self.window
        self.window.show()
        self.window.requestActivate()
        self.focus(self.editor)

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        self.window.close()
        self.root.setParentItem(None)
        self.root.deleteLater()
        self.component.deleteLater()
        self.window.deleteLater()
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()

    def focus(self, item):
        item.forceActiveFocus()
        self.app.processEvents()
        self.assertEqual(self.window.activeFocusItem(), item)

    def send(self, key):
        self.host._desk_send_key(key)
        self.app.processEvents()

    def test_editable_space_inserts_and_advances_cursor(self):
        self.editor.setProperty('cursorPosition', 1)
        self.send('Space')
        self.assertEqual(self.editor.property('text'), 'A B')
        self.assertEqual(self.editor.property('cursorPosition'), 2)

    def test_readonly_space_does_not_modify_text(self):
        self.editor.setProperty('readOnly', True)
        self.editor.setProperty('cursorPosition', 1)
        self.send('Space')
        self.assertEqual(self.editor.property('text'), 'AB')
        self.assertEqual(self.editor.property('cursorPosition'), 1)

    def test_existing_type_space_control(self):
        self.editor.setProperty('cursorPosition', 1)
        self.host._desk_send_type(' ')
        self.app.processEvents()
        self.assertEqual(self.editor.property('text'), 'A B')
        self.assertEqual(self.editor.property('cursorPosition'), 2)

    def test_space_keeps_existing_button_activation(self):
        self.focus(self.button)
        self.send('Space')
        self.assertEqual(self.root.property('buttonClicks'), 1)
        self.assertEqual(self.editor.property('text'), 'AB')

    def test_navigation_backspace_delete_and_enter_remain_functional(self):
        self.editor.setProperty('text', 'ABC')
        self.editor.setProperty('cursorPosition', 1)
        for key, expected in [('ArrowRight', 2), ('ArrowLeft', 1), ('Home', 0), ('End', 3)]:
            with self.subTest(key=key):
                self.send(key)
                self.assertEqual(self.editor.property('cursorPosition'), expected)
        self.send('Backspace')
        self.assertEqual(self.editor.property('text'), 'AB')
        self.send('Home')
        self.send('Delete')
        self.assertEqual(self.editor.property('text'), 'B')
        self.send('End')
        self.send('Enter')
        self.assertEqual(self.editor.property('text'), 'B\n')

    def test_key_event_contract_including_paste_shortcuts(self):
        from PySide6.QtCore import QObject, QEvent, Qt
        class Capture(QObject):
            def __init__(self):
                super().__init__(); self.events = []
            def eventFilter(self, watched, event):
                if event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                    self.events.append((event.type(), event.key(), event.modifiers(), event.text()))
                    return True
                return False
        capture = Capture()
        self.window.installEventFilter(capture)
        keys = {
            'Enter': Qt.Key.Key_Return, 'Tab': Qt.Key.Key_Tab,
            'Escape': Qt.Key.Key_Escape, 'Space': Qt.Key.Key_Space,
            'Backspace': Qt.Key.Key_Backspace, 'Delete': Qt.Key.Key_Delete,
            'Home': Qt.Key.Key_Home, 'End': Qt.Key.Key_End,
            'ArrowUp': Qt.Key.Key_Up, 'ArrowDown': Qt.Key.Key_Down,
            'ArrowLeft': Qt.Key.Key_Left, 'ArrowRight': Qt.Key.Key_Right,
            'Ctrl+V': Qt.Key.Key_V, 'Shift+Insert': Qt.Key.Key_Insert,
        }
        for name, code in keys.items():
            with self.subTest(key=name):
                capture.events.clear()
                self.send(name)
                modifier = (Qt.KeyboardModifier.ControlModifier if name == 'Ctrl+V' else
                            Qt.KeyboardModifier.ShiftModifier if name == 'Shift+Insert' else
                            Qt.KeyboardModifier.NoModifier)
                text = ' ' if name == 'Space' else ''
                self.assertEqual(capture.events, [
                    (QEvent.Type.KeyPress, code, modifier, text),
                    (QEvent.Type.KeyRelease, code, modifier, text)])
        capture.events.clear()
        self.send('Unsupported')
        self.assertEqual(capture.events, [])

    @unittest.skipUnless(os.name == 'nt', 'Windows native embed branch')
    def test_native_embed_still_receives_key_before_qt_fallback(self):
        class Embed:
            def __init__(self): self.calls = []
            def key(self, key): self.calls.append(key); return True
        embed = Embed()
        self.host._external_embed = embed
        self.editor.setProperty('cursorPosition', 1)
        self.send('Space')
        self.assertEqual(embed.calls, ['Space'])
        self.assertEqual(self.editor.property('text'), 'AB')
        self.assertEqual(self.editor.property('cursorPosition'), 1)

    def test_native_fallback_and_absent_window(self):
        class Embed:
            def key(self, key): return False
        self.host._external_embed = Embed()
        self.editor.setProperty('cursorPosition', 1)
        self.send('Space')
        self.assertEqual(self.editor.property('text'), 'A B')
        self.host._desk_window = lambda: None
        self.send('Space')
        self.assertEqual(self.editor.property('text'), 'A B')

    def test_real_terminal_mapping_keeps_space_special_keys_and_paste(self):
        from types import SimpleNamespace
        from PySide6.QtCore import Signal, Qt
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtQuick import QQuickItem
        tree = ast.parse((PROJECT / 'backend/terminal_grid.py').read_text(encoding='utf-8'))
        original = next(n for n in tree.body
                        if isinstance(n, ast.ClassDef) and n.name == 'TerminalGrid')
        fixture = ast.parse('class TerminalMethods(QQuickItem):\n dataProduced = Signal(str)').body[0]
        names = {'keyPressEvent', '_map_key', '_emit_paste'}
        fixture.body.extend(n for n in original.body
                            if isinstance(n, ast.FunctionDef) and n.name in names)
        scope = {'QQuickItem': QQuickItem, 'Signal': Signal, 'Qt': Qt, 'QKeyEvent': QKeyEvent}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[fixture], type_ignores=[])),
                     '<production TerminalGrid keyboard methods>', 'exec'), scope)
        terminal = scope['TerminalMethods'](self.root)
        terminal.setWidth(600); terminal.setHeight(220)
        terminal._vt = SimpleNamespace(app_cursor=False, bracket_paste=True)
        terminal._paste_image_paths = True
        terminal._clipboard_payload = lambda: 'owned\npaste'
        produced = []
        terminal.dataProduced.connect(produced.append)
        self.focus(terminal)
        for key, expected in [('Space', ' '), ('Enter', '\r'), ('Tab', '\t'),
                              ('Escape', '\x1b'), ('Backspace', '\x7f'),
                              ('Delete', '\x1b[3~'), ('Home', '\x1b[H'), ('End', '\x1b[F'),
                              ('ArrowUp', '\x1b[A'), ('ArrowDown', '\x1b[B'),
                              ('ArrowLeft', '\x1b[D'), ('ArrowRight', '\x1b[C'),
                              ('Ctrl+V', '\x1b[200~owned\rpaste\x1b[201~'),
                              ('Shift+Insert', '\x1b[200~owned\rpaste\x1b[201~')]:
            with self.subTest(key=key):
                produced.clear()
                self.send(key)
                self.assertEqual(produced, [expected])


if __name__ == '__main__':
    unittest.main()
