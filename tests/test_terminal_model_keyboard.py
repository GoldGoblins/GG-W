"""GG-owned keyboard transport, with real Qt events and an owned native PTY.

The local raw-byte child is not a provider model chooser. These tests establish
GG's shared adapter boundary; provider UI semantics require separate live proof.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from backend.terminal_grid import TerminalGrid

RAW_CHILD = r"""
import ctypes,os
from ctypes import wintypes
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.GetStdHandle.restype=wintypes.HANDLE
h=k.GetStdHandle(-10);m=wintypes.DWORD()
assert k.GetConsoleMode(h,ctypes.byref(m))
assert k.SetConsoleMode(h,(m.value & ~0x7)|0x200)
os.write(1,b'GG_RAW_FIXTURE_READY\r\n')
buf=ctypes.create_string_buffer(256);n=wintypes.DWORD();data=b''
while not data.endswith(b'q'):
    assert k.ReadFile(h,buf,256,ctypes.byref(n),None)
    data+=buf.raw[:n.value]
    assert len(data)<4096
os.write(1,b'GG_RAW_HEX='+data.hex().encode()+b'\r\n')
"""


class NativePipeFixture:
    """Use installed native ConPTY pipes directly; PtyProcess adds TCP sockets."""
    def __init__(self, argv, *, cwd, env):
        from winpty import PTY
        from winpty.enums import Backend
        self.native = PTY(80, 24, backend=Backend.ConPTY)
        self.native.spawn(argv[0], cwd=str(cwd),
                          env='\0'.join(k+'='+v for k,v in env.items())+'\0',
                          cmdline=' '+subprocess.list2cmdline(argv[1:]))

    def read(self, size):
        return self.native.read(blocking=False).encode('utf-8')

    def write(self, data):
        self.native.write(data.decode('utf-8'))
        return len(data)

    def wait(self, timeout):
        deadline = time.monotonic() + timeout
        while self.native.isalive() and time.monotonic() < deadline:
            time.sleep(.005)
        if self.native.isalive():
            raise TimeoutError('OWNED_RAW_CHILD_DID_NOT_EXIT')

    def close(self):
        import signal
        native, self.native = self.native, None
        if native is None:
            return
        if native.isalive():
            os.kill(native.pid, signal.SIGTERM)
        deadline = time.monotonic() + 2
        while native.isalive() and time.monotonic() < deadline:
            time.sleep(.005)
        if native.isalive():
            raise RuntimeError('OWNED_RAW_CHILD_CLEANUP_FAILED')
        del native


class TerminalModelKeyboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != 'offscreen':
            raise RuntimeError('OFFSCREEN_PLATFORM_REQUIRED')

    def setUp(self):
        self.window = QQuickWindow()
        self.window.setWidth(640)
        self.window.setHeight(360)
        self.grid = TerminalGrid(self.window.contentItem())
        self.grid.setWidth(600)
        self.grid.setHeight(330)
        self.other = QQuickItem(self.window.contentItem())
        self.other.setActiveFocusOnTab(True)
        self.grid.forceActiveFocus()
        self.output = []
        self.grid.dataProduced.connect(self.output.append)
        self.addCleanup(self.cleanup_grid)

    def cleanup_grid(self):
        from shiboken6 import delete
        self.grid._stop_worker()
        self.app.processEvents()
        self.grid.setParentItem(None)
        delete(self.grid)
        self.window.close()
        delete(self.window)
        self.app.processEvents()

    def key(self, key, mods=Qt.KeyboardModifier.NoModifier):
        self.assertTrue(self.grid.hasActiveFocus())
        QTest.keyClick(self.window, key, mods)
        self.app.processEvents()
        self.assertTrue(self.grid.hasActiveFocus())
        self.assertFalse(self.other.hasActiveFocus())
        self.assertFalse(self.window.isVisible())

    def test_native_menu_keys_route_through_qt_window_without_focus_escape(self):
        for key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right,
                    Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Return,
                    Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            self.key(key)
        self.assertEqual(''.join(self.output), '\x1b[A\x1b[B\x1b[D\x1b[C\t\x1b[Z\r\r\x1b')

    def test_both_qt_shift_tab_encodings_reach_terminal(self):
        self.key(Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier)
        self.key(Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.output, ['\x1b[Z', '\x1b[Z'])

    def test_backtab_platform_text_does_not_leak_as_tab_or_vertical_tab(self):
        for text in ('', '\t', '\x0b'):
            event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backtab,
                              Qt.KeyboardModifier.ShiftModifier, text)
            QCoreApplication.sendEvent(self.window, event)
            self.assertTrue(event.isAccepted())
        self.assertEqual(self.output, ['\x1b[Z'] * 3)

    def test_application_cursor_mode_and_narrow_pane_preserve_native_keys(self):
        self.grid.feed_text('\x1b[?1h')
        for width in (320, 520):
            self.grid.setWidth(width)
            for key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right,
                        Qt.Key.Key_Backtab, Qt.Key.Key_Return, Qt.Key.Key_Escape):
                self.key(key)
        self.assertEqual(''.join(self.output), ('\x1bOA\x1bOB\x1bOD\x1bOC\x1b[Z\r\x1b') * 2)

    def test_unicode_text_and_held_navigation_keep_exact_event_order(self):
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_unknown,
                          Qt.KeyboardModifier.NoModifier, 'åäö')
        QCoreApplication.sendEvent(self.window, event)
        for repeat in (False, True, True):
            event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down,
                              Qt.KeyboardModifier.NoModifier, '', repeat, 1)
            QCoreApplication.sendEvent(self.window, event)
        self.assertEqual(self.output, ['åäö', '\x1b[B', '\x1b[B', '\x1b[B'])

    def read_until(self, process, marker):
        deadline = time.monotonic() + 6
        output = b''
        while marker not in output and time.monotonic() < deadline:
            try:
                output += process.read(4096)
            except BlockingIOError:
                self.app.processEvents()
                time.sleep(.005)
            if len(output) > 32768:
                self.fail('NATIVE_FIXTURE_OUTPUT_LIMIT')
        self.assertIn(marker, output)
        return output

    @unittest.skipUnless(os.name == 'nt', 'This proof exercises Windows ConPTY')
    def test_gpt_and_grok_ingress_reach_real_owned_conpty_with_exact_bytes(self):
        from backend.chat_surface_host import ChatSurfaceHost
        # No constructor timers, profile loading, telemetry, runtime or provider
        # startup. The real QObject's input/scanner/queue/write methods execute.
        host = ChatSurfaceHost.__new__(ChatSurfaceHost)
        QObject.__init__(host)
        host._sessions = {}
        host._tui_input_lines = {}
        host._tui_chat_line_handler = None
        host._gpt_input_line = ''
        host._gpt_pending_local_commands = []
        host._gpt_capture_root = None
        host._gpt_capture_roots = ()
        expected = b'\x1b[A\x1b[B\t\x1b[Z\r\x1bq'
        self.grid.feed_text('\x1b[?1l')
        for terminal_id, slot in (('ws.tui.gpt', host.gptTuiWrite),
                                  ('ws.tui.grok', host.grokTuiWrite)):
            with self.subTest(terminal=terminal_id), tempfile.TemporaryDirectory(prefix='gg-raw-key-') as name:
                # The raw child receives only OS launch values and owned homes.
                # This also keeps standalone test runs from copying credentials.
                allowed = ('SYSTEMROOT', 'WINDIR', 'PATH', 'PATHEXT', 'COMSPEC',
                           'SYSTEMDRIVE', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE')
                child_env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
                for key in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'CODEX_HOME',
                            'GG_USER_CODEX_HOME', 'GG_DESKTOP_STATE_ROOT', 'GG_DESKTOP_DATA_ROOT'):
                    child_env[key] = name
                child_env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
                process = NativePipeFixture([getattr(sys, '_base_executable', sys.executable), '-X', 'utf8', '-B', '-c', RAW_CHILD],
                                            cwd=name, env=child_env)
                try:
                    self.read_until(process, b'GG_RAW_FIXTURE_READY')
                    host._sessions[terminal_id] = {'master': process, 'write_queue': bytearray(),
                                                   'write_notifier': None}
                    self.grid.dataProduced.connect(slot)
                    try:
                        for key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Tab,
                                    Qt.Key.Key_Backtab, Qt.Key.Key_Return, Qt.Key.Key_Escape,
                                    Qt.Key.Key_Q):
                            self.key(key)
                    finally:
                        self.grid.dataProduced.disconnect(slot)
                    result = self.read_until(process, b'GG_RAW_HEX=')
                    match = re.search(rb'GG_RAW_HEX=([0-9a-f]+)', result)
                    self.assertIsNotNone(match)
                    self.assertEqual(bytes.fromhex(match.group(1).decode()), expected)
                    self.assertEqual(host._sessions[terminal_id]['write_queue'], bytearray())
                    self.assertTrue(self.grid.hasActiveFocus())
                    process.wait(timeout=2)
                finally:
                    host._sessions.pop(terminal_id, None)
                    process.close()


if __name__ == '__main__':
    unittest.main()
