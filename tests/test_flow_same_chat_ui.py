"""FLOW tools retain the native GPT conversation; no model calls or app state."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'

from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtWidgets import QApplication

from backend.chat_surface_host import ChatSurfaceHost
from backend.resident_chat_qt import ResidentChatTransport
from backend.terminal_grid import TerminalGrid

PROJECT = Path(__file__).resolve().parents[1]


class StatusHost(QObject):
    flowTuiChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.calls = []
        self.value = dict(run={}, counts={})

    @Slot(result=str)
    def flowTuiStatus(self):
        self.calls.append('status')
        return json.dumps(self.value)

    @Slot(result=str)
    def flowTuiStop(self):
        self.calls.append('stop')
        self.value = dict(run={'state': 'CANCELLED'}, counts={'total': 7, 'running': 0})
        return json.dumps(self.value)


class FlowSameChatUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def pump(self, seconds=.03):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.app.processEvents()
            time.sleep(.003)

    def test_flow_resident_submission_uses_existing_gpt_transport(self):
        calls = []
        host = SimpleNamespace(startGptTui=lambda: calls.append('start') or True,
            writeChatTerminal=lambda terminal, text: calls.append((terminal, text)) or True,
            flowTuiSubmit=lambda _: self.fail('ordinary chat must not start a FLOW pipeline'))
        fixture = SimpleNamespace(_engine_target=lambda: 'FLOW_TUI', _surface_host=host)
        self.assertTrue(ResidentChatTransport.submit(fixture, {'prompt': 'same conversation'}, '@current', 'scratch', {}))
        self.assertEqual(calls, ['start', ('ws.tui.gpt', 'same conversation\n')])
        # Starting an already-present terminal cannot resolve or spawn a CLI.
        existing = SimpleNamespace(_sessions={'ws.tui.gpt': object()})
        self.assertTrue(ChatSurfaceHost._start_gpt_tui(existing))

    def test_real_shell_keeps_one_gpt_host_when_flow_is_selected(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / 'qml/Main.qml')))
        window = component.create()
        self.assertIsNotNone(window, [e.toString() for e in component.errors()])
        grid = None
        try:
            window.setProperty('shellLoading', False)
            window.setProperty('engineTarget', 'GPT_TUI')
            window.showNormal()
            window.resize(1280, 800)
            self.pump()
            gpt = window.findChild(QQuickItem, 'gptTuiHost')
            self.assertIsNotNone(gpt)
            self.assertTrue(gpt.isVisible())
            grid = TerminalGrid(gpt, retain_session_size=True)
            parser_thread = grid._thread
            grid.feed_bytes(b'CURRENT CONVERSATION\r\nJohan: keep this chat\r\nAssistant: same thread\r\n')
            deadline = time.monotonic() + 8
            while grid.output_pending() and time.monotonic() < deadline:
                self.pump()
            self.assertFalse(grid.output_pending())
            dock = window.findChild(QQuickItem, 'flowTuiHost')
            self.assertFalse(dock.isVisible())
            before = gpt.height()
            window.setProperty('engineTarget', 'FLOW_TUI')
            self.pump()
            self.assertIs(window.findChild(QQuickItem, 'gptTuiHost'), gpt)
            self.assertEqual(len(window.findChildren(QQuickItem, 'gptTuiHost')), 1)
            self.assertTrue(gpt.isVisible())
            self.assertIs(grid.parentItem(), gpt)
            self.assertIs(grid._thread, parser_thread)
            text = '\n'.join(''.join(cell[0] for cell in row) for row in grid._display_rows())
            self.assertIn('CURRENT CONVERSATION', text)
            self.assertIn('same thread', text)
            self.assertTrue(dock.isVisible())
            self.assertLessEqual(dock.height(), 70)
            self.assertGreater(gpt.height(), before * .7)
            self.assertFalse(window.findChildren(QQuickItem, 'flowTuiInputBar'),
                             'FLOW main chat must not add another input/composer')
            window.setProperty('engineTarget', 'GPT_TUI')
            self.pump()
            self.assertTrue(gpt.isVisible())
            self.assertFalse(dock.isVisible())
        finally:
            if grid is not None:
                grid._stop_worker()
            window.close()
            window.deleteLater()
            self.pump()

    def test_real_dock_is_signal_driven_and_opens_monitor_without_work(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / 'qml/components/FlowAssistantDock.qml')))
        self.assertEqual(component.status(), QQmlComponent.Status.Ready, [e.toString() for e in component.errors()])
        host = StatusHost()
        item = component.createWithInitialProperties({'surfaceHost': host, 'width': 480, 'height': 58})
        self.assertIsNotNone(item, [e.toString() for e in component.errors()])
        window = QQuickWindow()
        try:
            window.resize(480, 58)
            item.setParentItem(window.contentItem())
            window.show()
            self.pump()
            initial_calls = len(host.calls)
            self.pump(.08)
            self.assertEqual(len(host.calls), initial_calls, 'no idle status timer')
            self.assertFalse(item.findChildren(QTimer))
            self.assertFalse(item.property('hasActivity'))
            host.value = dict(run={'state': 'RUNNING'}, counts={'total': 10001, 'running': 4, 'completed': 15})
            host.flowTuiChanged.emit(json.dumps(host.value))
            self.pump()
            self.assertTrue(item.property('hasActivity'))
            note = item.findChild(QQuickItem, 'flowAssistantNote')
            self.assertIn('10001', note.property('text'))
            self.assertIn('4 aktiva', note.property('text'))
            # Failed routing must not tell the human to repeat an approval.
            title = item.findChild(QQuickItem, 'flowAssistantTitle')
            for route, label in [('UNAVAILABLE', 'Kopplingen saknas'), ('CAPTURE_FAILED', 'Kopplingsfel')]:
                host.value = dict(run={'state': 'PAUSED'}, approval_required=True,
                    approval_route=route, approval_notice='Kopplingen behöver repareras.')
                host.flowTuiChanged.emit(json.dumps(host.value))
                self.pump()
                self.assertIn(label, title.property('text'))
                self.assertEqual(note.property('text'), 'Kopplingen behöver repareras.')
            host.value = dict(run={'state': 'PAUSED'}, budget_expired=True, approval_required=True)
            host.flowTuiChanged.emit(json.dumps(host.value))
            self.pump()
            self.assertIn('Tidsbudgeten slut', title.property('text'))
            self.assertIn('tidsbudget är slut', note.property('text'))
            opened = []
            item.detailsRequested.connect(lambda: opened.append(True))
            wrapper = engine.newQObject(item)
            result = wrapper.property('openDetails').callWithInstance(wrapper, [])
            self.assertFalse(result.isError(), result.toString())
            self.assertEqual(opened, [True])
            self.assertNotIn('stop', host.calls)
            result = wrapper.property('stop').callWithInstance(wrapper, [])
            self.assertFalse(result.isError(), result.toString())
            self.assertEqual(host.calls[-1], 'stop')
            self.assertFalse(item.property('hasActivity'))
        finally:
            window.close()
            item.deleteLater()
            window.deleteLater()
            self.pump()


if __name__ == '__main__':
    unittest.main()
