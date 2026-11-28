"""The desktop opens while the selected chat's PTY replays its history."""
from __future__ import annotations

import os
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
_HOME = tempfile.TemporaryDirectory(prefix="gg-startup-chat-test-")
test_root = Path(_HOME.name)
workspace = test_root / "workspace"
workspace.mkdir()
os.environ["GG_DESKTOP_STATE_ROOT"] = str(test_root / "state")
os.environ["GG_DESKTOP_DATA_ROOT"] = str(test_root / "data")
os.environ["GG_USER_CODEX_HOME"] = str(test_root / "codex")
os.environ["GG_WORKSPACE"] = str(workspace)
os.environ["GG_GROK_CWD"] = str(workspace)
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from PySide6.QtCore import QObject, QPointF, QTimer, Qt, QUrl
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from backend.chat_surface_host import ChatSurfaceHost, _STARTUP_CHAT_BLOCK_S
from backend.terminal_grid import TerminalGrid
from backend.chat_restore import normalized_display_text


def setUpModule():
    # Startup chat tests exercise the PTY and QML without spawning unrelated
    # telemetry subprocesses while the Qt terminal workers start and stop.
    telemetry = patch("backend.tmog_sampler.TmogSampler._collect", return_value={"pending": True})
    telemetry.start()
    unittest.addModuleCleanup(telemetry.stop)


def application():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        if os.name == "nt":
            fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
            for name in ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"):
                QFontDatabase.addApplicationFont(str(fonts / name))
            QFont.insertSubstitution("monospace", "Consolas")
            app.setFont(QFont("Consolas"))
    return app


class StartupChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def setUp(self):
        self.host = ChatSurfaceHost()
        self.root = QObject()
        self.root.setProperty("engineTarget", "GPT_TUI")
        self.root.setProperty("shellLoading", True)
        self.host._qml_root = self.root
        self.hole = QQuickItem()
        self.hole.setWidth(720)
        self.hole.setHeight(384)
        self.grid = TerminalGrid(self.hole)
        self.host._gpt_grid = self.grid
        self.drain = QTimer()
        self.drain.setSingleShot(True)
        self.host._sessions["ws.tui.gpt"] = {"drain": self.drain}

    def tearDown(self):
        self.grid._ready_emitted = True
        self.host._startup_chat_timer.stop()
        self.host._sessions.clear()
        self.grid._stop_worker()
        self.host._gpt_grid = None
        self.host.shutdown()
        self.app.processEvents()

    def prepare(self):
        with patch.object(self.host, "_attach_gpt_tui") as gpt, patch.object(
            self.host, "_attach_native_tui"
        ) as grok:
            self.host.prepareStartupChat()
            self.host.prepareStartupChat()
            gpt.assert_called_once_with()
            grok.assert_not_called()
        self.host._startup_chat_checkpoint = ""  # Fresh-chat unit fixture.
        # Poll explicitly with deterministic timestamps in these tests.
        self.host._startup_chat_timer.stop()

    def wait_for_parser(self):
        deadline = time.monotonic() + 8
        while self.grid.output_pending() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(self.grid.output_pending(), "VT worker did not finish")

    def visible_text(self):
        return "\n".join("".join(cell[0] for cell in row) for row in self.grid._display_rows())

    def test_settings_settle_before_either_default_motor_starts(self):
        with patch.object(self.host, "_tui_hole") as hole:
            self.host._ensure_tui_grid()
            hole.assert_not_called()
        with patch.object(self.host, "_start_gpt_tui") as start:
            self.host._show_gpt_tui()
            start.assert_not_called()
        self.assertTrue(self.host._defer_initial_tui())
        self.prepare()
        self.assertFalse(self.host._defer_initial_tui())

    def test_finished_validation_cannot_open_a_different_selected_chat(self):
        self.host._gpt_hole = SimpleNamespace(isVisible=lambda: True)
        self.host._gpt_resume_pending = "first"
        self.host._gpt_session_id = "second"
        with patch.object(self.host, "_request_gpt_tui_start") as request, \
             patch.object(self.host, "_start_gpt_tui") as start:
            self.host._finish_gpt_resume("first", (None, None, True))
        start.assert_not_called()
        request.assert_called_once_with()
        self.assertIsNone(self.host._gpt_resume_pending)

    def test_stale_tail_marker_releases_after_native_resume_finishes(self):
        self.prepare()
        self.host._startup_chat_checkpoint = "textthatdoesnotrender"
        self.grid.feed_bytes("OpenAI Codex (fixture)\r\nResuming session…\r\n› ".encode())
        self.wait_for_parser()
        self.host._startup_chat_output_at = time.monotonic() - 2
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)
        self.grid.feed_bytes("\x1b[2J\x1b[HOpenAI Codex (fixture)\r\n› ".encode())
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)
        self.grid.feed_bytes("\x1b[2J\x1b[HLatest conversation\r\n› ".encode())
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertIn("Latest conversation", self.visible_text())

    def test_show_chat_reveals_selected_terminal_during_native_resume(self):
        self.prepare()
        self.host._gpt_session_id = "selected"
        self.host._startup_chat_checkpoint = "textthatdoesnotrender"
        session = self.host._sessions["ws.tui.gpt"]
        self.grid.hide_replay(True)
        self.grid.feed_bytes("\x1b[?25lOpenAI Codex (fixture)\r\nResuming session…\r\n".encode())
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)
        with patch.object(self.host, "_attach_gpt_tui") as attach:
            self.host.requestStartupChatReveal()
        attach.assert_not_called()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertTrue(self.grid.isEnabled())
        self.assertEqual(self.host._gpt_session_id, "selected")
        self.assertIs(self.host._sessions["ws.tui.gpt"], session)

    def test_saved_tail_releases_startup_with_hidden_cursor(self):
        self.prepare()
        self.host._startup_chat_checkpoint = normalized_display_text("Latest saved answer")
        self.grid.feed_bytes(b"\x1b[?25lOpenAI Codex (fixture)\r\nLatest saved answer\r\nWorking (2s)\r\n")
        self.wait_for_parser()
        self.assertFalse(self.grid._snap["cursor_visible"])
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertIn("Latest saved answer", self.visible_text())

    def test_long_history_waits_for_worker_then_opens_at_tail(self):
        self.prepare()
        self.assertTrue(self.host.startupChatBlocking)
        self.grid._view_offset = 8
        # Queue a real multi-chunk replay without processing GUI snapshots.
        for number in range(60):
            self.grid.feed_bytes(("history %03d " % number + "åäö " * 40 + "\r\n").encode())
        self.grid.feed_bytes("LATEST MESSAGE ✓\r\n› ".encode())
        self.assertTrue(self.grid.output_pending())
        self.host._startup_chat_output_at = time.monotonic() - 2
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatBlocking)
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertFalse(self.host.startupChatBlocking)
        self.assertEqual(self.grid._view_offset, 0)
        self.assertIn("LATEST MESSAGE ✓", self.visible_text())

    def test_output_bursts_and_pty_backlog_keep_loading_visible(self):
        self.prepare()
        self.wait_for_parser()
        self.host._startup_chat_output_at = time.monotonic()
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatBlocking)
        self.host._startup_chat_output_at -= 2
        self.drain.start(10000)
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatBlocking)
        self.drain.stop()
        self.grid.feed_bytes("› ".encode())
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatBlocking)

    def test_slow_start_releases_desktop_but_keeps_replay_covered(self):
        self.prepare()
        self.grid.setEnabled(False)
        self.host._startup_chat_since -= _STARTUP_CHAT_BLOCK_S + 1
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatBlocking)
        self.assertTrue(self.host.startupChatRestoring)
        self.assertFalse(self.grid.isEnabled())
        # A login prompt or silent child remains accessible by explicit choice.
        self.host.showStartupChat()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertTrue(self.grid.isEnabled())
        self.assertFalse(self.host._startup_chat_timer.isActive())

    def test_missing_cli_waits_for_its_error_to_be_rendered(self):
        self.prepare()
        self.host._sessions.clear()
        self.grid._ready_emitted = True
        self.grid.feed_bytes(b"Codex could not start\r\n")
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)

    def test_read_observes_only_selected_terminal_and_pending_parser(self):
        self.prepare()

        class Proc:
            def poll(self):
                return None

        self.host._sessions["ws.tui.gpt"].update(master=123, proc=Proc())
        with patch("backend.chat_surface_host._read_pty", side_effect=[b"hello", BlockingIOError()]):
            self.host._read("ws.tui.gpt")
        self.assertGreater(self.host._startup_chat_output_at, 0)
        self.assertTrue(self.grid.output_pending())
        self.host._startup_chat_output_at = 0
        self.host._sessions["other"] = {"master": 456, "proc": Proc()}
        with patch("backend.chat_surface_host._read_pty", side_effect=[b"other", BlockingIOError()]):
            self.host._read("other")
        self.assertEqual(self.host._startup_chat_output_at, 0)

    def test_worker_acknowledgements_survive_terminal_reset_and_utf8_split(self):
        encoded = "åäö".encode()
        self.grid.feed_bytes(encoded[:1])
        self.wait_for_parser()
        self.grid.feed_bytes(encoded[1:])
        self.wait_for_parser()
        self.assertIn("åäö", self.visible_text())
        self.grid.reset_terminal()
        self.grid.feed_bytes(b"new chat")
        self.assertTrue(self.grid.output_pending())
        self.wait_for_parser()
        self.assertIn("new chat", self.visible_text())
        self.assertNotIn("åäö", self.visible_text())

    def test_flow_warms_the_same_gpt_conversation(self):
        self.root.setProperty("engineTarget", "FLOW_TUI")
        with patch.object(self.host, "_attach_gpt_tui") as gpt, patch.object(
            self.host, "_attach_native_tui"
        ) as grok:
            self.host.prepareStartupChat()
            gpt.assert_called_once_with()
            grok.assert_not_called()
        self.assertEqual(self.host.startupChatTerminal, "ws.tui.gpt")
        self.assertTrue(self.host.startupChatBlocking)

    def test_grok_startup_warms_only_grok(self):
        self.root.setProperty("engineTarget", "GROK_TUI")
        with patch.object(self.host, "_attach_gpt_tui") as gpt, patch.object(
            self.host, "_attach_native_tui"
        ) as grok:
            self.host.prepareStartupChat()
            gpt.assert_not_called()
            grok.assert_called_once_with()
        self.assertEqual(self.host.startupChatTerminal, "ws.tui.grok")
        self.assertTrue(self.host.startupChatBlocking)

    def test_slow_replay_finishes_automatically_after_desktop_is_available(self):
        self.prepare()
        self.host._startup_chat_since -= _STARTUP_CHAT_BLOCK_S + 1
        self.host._poll_startup_chat()
        self.host._startup_chat_timer.stop()
        self.assertTrue(self.host.startupChatRestoring)
        self.assertFalse(self.host.startupChatBlocking)
        self.grid.feed_bytes("LATEST AFTER SLOW START\r\n› ".encode())
        self.wait_for_parser()
        self.host._startup_chat_output_at = time.monotonic() - 2
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)
        self.assertIn("LATEST AFTER SLOW START", self.visible_text())

    def test_qml_compiles_with_real_startup_properties(self):
        engine = QQmlEngine()
        for relative in ("Main.qml", "components/GrokTuiHole.qml"):
            component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / "qml" / relative)))
            self.assertFalse(component.isError(), [error.toString() for error in component.errors()])

    def test_prompt_before_saved_tail_does_not_finish_restore(self):
        self.prepare()
        self.host._startup_chat_checkpoint = normalized_display_text("LATEST SAVED ANSWER")
        self.grid.feed_bytes("banner only\r\n› ".encode())
        self.wait_for_parser()
        self.host._startup_chat_output_at = time.monotonic() - 3
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)
        self.grid.feed_bytes("\rLATEST SAVED ANSWER\r\n› ".encode())
        self.wait_for_parser()
        self.host._poll_startup_chat()
        self.assertFalse(self.host.startupChatRestoring)

    def test_unknown_saved_tail_does_not_fall_back_to_idle_guess(self):
        self.prepare()
        self.host._startup_chat_checkpoint = None
        self.grid.feed_bytes("› ".encode())
        self.wait_for_parser()
        self.host._startup_chat_output_at = time.monotonic() - 3
        self.host._poll_startup_chat()
        self.assertTrue(self.host.startupChatRestoring)

    def test_historic_user_line_is_not_the_live_composer(self):
        self.grid.feed_bytes("› saved user question".encode())
        self.wait_for_parser()
        self.assertFalse(self.grid.startup_replay_ready(""))
        self.grid.feed_bytes("\r\n› ".encode())
        self.wait_for_parser()
        self.assertTrue(self.grid.startup_replay_ready(""))

    def test_native_painter_does_not_draw_replay_through_an_overlay(self):
        class Painter:
            backgrounds = 0

            def fillRect(self, *_args):
                self.backgrounds += 1

            def setFont(self, *_args):
                raise AssertionError("Native replay painter reached the text drawing path")

        self.grid.hide_replay(True)
        self.grid.feed_bytes(b"OLD HISTORY MUST STAY HIDDEN")
        self.wait_for_parser()
        painter = Painter()
        self.grid.paint(painter)
        self.assertEqual(painter.backgrounds, 1)


class StartupPtyTests(unittest.TestCase):
    def test_resumed_process_pause_does_not_reveal_older_history(self):
        app = application()
        engine = QQmlEngine()
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / "qml/Main.qml")))
        root = component.create()
        self.assertIsNotNone(root, [error.toString() for error in component.errors()])
        host = ChatSurfaceHost()
        root.setProperty("engineTarget", "GPT_TUI")
        host._qml_root = root
        root.setProperty("surfaceHost", host)
        root.showNormal()
        root.resize(1280, 800)
        terminal_id = "ws.tui.gpt"
        host._gpt_session_id = "00000000-0000-0000-0000-000000000012"
        with tempfile.TemporaryDirectory(prefix="gg-replay-process-") as temporary:
            directory = Path(temporary)
            sessions = directory / "sessions"
            sessions.mkdir()
            rollout = sessions / "fixture.jsonl"
            final = "LATEST SAVED ANSWER reached the actual end of this conversation."
            metadata = json.dumps({"type": "session_meta", "payload": {"id": host._gpt_session_id}})
            rollout.write_text(metadata + "\n" + json.dumps({"type": "response_item", "payload": {
                "type": "message", "role": "assistant", "phase": "final_answer",
                "content": [{"type": "output_text", "text": final}]
            }}) + "\n", encoding="utf-8")
            child = directory / "offline_cli.py"
            child.write_text(
                "import sys,time\n"
                "sys.stdout.reconfigure(encoding='utf-8')\n"
                "print('OpenAI Codex (fixture)',flush=True)\n"
                "print('Resuming session\\u2026',flush=True)\n"
                "print('\\u203a ',end='',flush=True)\n"
                "time.sleep(1.4)\n"
                "print('\\x1b[2J\\x1b[H',end='',flush=True)\n"
                "for n in range(40):\n"
                " print('OLD HISTORY '+str(n),flush=True)\n"
                " time.sleep(0.01)\n"
                "time.sleep(1.2)\n"
                f"print({final!r},flush=True)\n"
                "print('\\u203a ',end='',flush=True)\n"
                "for line in sys.stdin:\n"
                " print('INPUT:'+line.strip(),flush=True)\n", encoding="utf-8")
            from backend.chat_surface_host import _terminal_process
            from backend.codex_image_storage import prepare_resume

            validation_started = threading.Event()
            release_validation = threading.Event()
            validation_threads = []

            def validate(path):
                validation_threads.append(threading.get_ident())
                validation_started.set()
                if not release_validation.wait(3):
                    raise RuntimeError("History check blocked the event loop")
                return prepare_resume(path)

            def launch(argv, master, slave, env, cols=72, rows=36):
                if "resume" in argv:
                    argv = [sys.executable, "-u", str(child)]
                return _terminal_process(argv, master, slave, env, cols, rows)

            def wait_until(condition, timeout=10):
                deadline = time.monotonic() + timeout
                while not condition() and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.005)
                self.assertTrue(condition(), "Resumed terminal process did not reach expected state")

            def capture(name):
                output = os.environ.get("GG_TEST_ARTIFACTS")
                if output:
                    destination = Path(output)
                    destination.mkdir(parents=True, exist_ok=True)
                    frame = root.grabWindow()
                    self.assertGreaterEqual(frame.width(), 820)
                    self.assertTrue(frame.save(str(destination / name)))

            try:
                with patch.object(host, "_gpt_session_location", return_value=(directory, sessions)), \
                     patch("backend.chat_surface_host.codex_session_path", return_value=rollout), \
                     patch("backend.chat_surface_host.prepare_codex_resume", side_effect=validate), \
                     patch("backend.chat_surface_host.start_codex_image_guard", side_effect=RuntimeError("offline fixture")), \
                     patch.object(host, "_gptui_developer_instructions", return_value="offline fixture"), \
                     patch("backend.chat_surface_host.shutil.which", return_value=sys.executable), \
                     patch("backend.platform_support.windows_codex_binary", return_value=sys.executable), \
                     patch("backend.chat_surface_host._terminal_process", side_effect=launch), \
                     patch.object(TerminalGrid, "_emit_ready", lambda grid: None), \
                     patch.object(host, "hydrateDesktop", return_value=""):
                    root.setProperty("startupReady", True)
                    root.setProperty("startupModulesReady", True)
                    wait_until(validation_started.is_set)
                    self.assertNotEqual(validation_threads, [threading.get_ident()])
                    self.assertFalse(root.property("shellLoading"))
                    host._request_gpt_wallet()
                    self.assertIsNone(host._model_usage)
                    grid = host._gpt_grid
                    pane = grid.parentItem()
                    overlay = pane.findChild(QQuickItem, "startupChatOverlay")
                    button = overlay.findChild(QQuickItem, "showStartupChatButton")
                    self.assertTrue(overlay.isVisible())
                    self.assertTrue(button.isVisible())
                    self.assertTrue(host.startupChatRestoring)
                    self.assertTrue(overlay.isVisible())
                    self.assertFalse(grid.isEnabled())
                    QTimer.singleShot(0, lambda: root.setProperty("settingsOpen", True))
                    wait_until(lambda: root.property("settingsOpen"), timeout=1)
                    root.setProperty("settingsOpen", False)
                    host._request_gpt_tui_start()
                    self.assertEqual(len(validation_threads), 1)
                    self.assertNotIn(terminal_id, host._sessions)
                    release_validation.set()
                    wait_until(lambda: host._startup_chat_output_at > 0, timeout=20)
                    wait_until(lambda: grid.startup_screen()[0])
                    # Real PTY, notifier, worker and timer; no fabricated idle
                    # timestamps and no replacement for the attach/start path.
                    until = time.monotonic() + 0.95
                    while time.monotonic() < until:
                        app.processEvents()
                        time.sleep(0.005)
                    self.assertTrue(host.startupChatRestoring,
                                    "A gap after the CLI header exposed replay before its saved tail")
                    self.assertFalse(root.property("shellLoading"))
                    self.assertTrue(overlay.isVisible())
                    self.assertTrue(button.isVisible())
                    pointer = pane.findChild(QQuickItem, "grokTuiWheelProxy")
                    self.assertEqual(pointer.property("acceptedButtons"), Qt.MouseButton.NoButton)
                    self.assertTrue(grid._replay_hidden)
                    self.assertFalse(grid.isEnabled())
                    capture("paused-replay-covered.png")
                    wait_until(lambda: normalized_display_text(final) in normalized_display_text("\n".join(
                        "".join(cell[0] for cell in row) for row in grid._display_rows())))
                    wait_until(lambda: not host.startupChatRestoring)
                    self.assertEqual(grid._view_offset, 0)
                    self.assertTrue(grid.isEnabled())
                    self.assertFalse(grid._replay_hidden)
                    self.assertFalse(overlay.isVisible())
                    app.processEvents()
                    capture("paused-replay-ready.png")
                    self.assertTrue(host.writeChatTerminal(terminal_id, "hello\n"))
                    wait_until(lambda: "INPUT:hello" in "\n".join(
                        "".join(cell[0] for cell in row) for row in grid._display_rows()))
            finally:
                release_validation.set()
                host.shutdown()
                root.close()
                root.deleteLater()
                app.processEvents()


class StartupQmlTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows ConPTY regression')
    def test_reload_from_crypto_preserves_the_live_terminal_and_reopens_the_workspace(self):
        from PySide6.QtQml import QQmlExpression, qmlContext
        from backend.windows_pty import WindowsPty

        app = application()
        engine = QQmlEngine()
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / 'qml/Main.qml')))
        window = component.create()
        self.assertIsNotNone(window, [error.toString() for error in component.errors()])
        host = ChatSurfaceHost()
        host._qml_root = window
        window.setProperty('surfaceHost', host)
        window.setProperty('engineTarget', 'GPT_TUI')
        window.showNormal()
        window.resize(1280, 800)

        def wait_until(condition):
            deadline = time.monotonic() + 15
            while not condition() and time.monotonic() < deadline:
                QTest.qWait(10)
            self.assertTrue(condition(), 'The workspace did not reach the expected state')

        program = 'import sys\nfor line in sys.stdin:\n print("received=" + line.strip(), flush=True)'
        terminal = WindowsPty([sys.executable, '-u', '-c', program], cwd=test_root, env=os.environ.copy())
        try:
            with patch.object(host, '_request_gpt_tui_start'), patch.object(host, '_emit_wallet'):
                host._sessions['ws.tui.gpt'] = {'master': terminal}
                window.setProperty('startupModulesReady', True)
                window.setProperty('startupReady', True)
                wait_until(lambda: not window.property('shellLoading') and getattr(host, '_gpt_grid', None) is not None)
                grid = host._gpt_grid
                workspace = window.property('workspace')

                def click(item):
                    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
                    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point.toPoint())

                def crypto_ready():
                    workspace = window.property('workspace')
                    if workspace is None or workspace.property('hostKind') != 'CRYPTO':
                        return False
                    pane = workspace.findChild(QQuickItem, 'workspaceCryptoPane')
                    dashboard = pane.findChild(QQuickItem, 'dagDagMode') if pane else None
                    return bool(pane and pane.property('hostAttached') and dashboard and dashboard.isVisible())

                open_crypto = QQmlExpression(qmlContext(workspace), workspace, 'openCrypto("NETWORK")')
                open_crypto.evaluate()
                self.assertFalse(open_crypto.hasError(), open_crypto.error().toString())
                wait_until(crypto_ready)
                for trigger in ('button', 'command'):
                    nonce = window.property('shellNonce')
                    if trigger == 'button':
                        click(window.findChild(QQuickItem, 'topBarReloadButton'))
                    else:
                        command = QQmlExpression(qmlContext(window), window, 'executeCommand("workbench.reload")')
                        command.evaluate()
                        self.assertFalse(command.hasError(), command.error().toString())
                    wait_until(lambda: window.property('shellNonce') > nonce)
                    self.assertIs(host._sessions.get('ws.tui.gpt', {}).get('master'), terminal)
                    self.assertIs(host._gpt_grid, grid)
                    self.assertIsNone(terminal.poll())
                    wait_until(lambda: not window.property('shellLoading') and crypto_ready())
                    self.assertEqual(window.property('shellNonce'), nonce + 1)

                terminal.write(b'reload-probe\r')
                received = bytearray()

                def terminal_replies():
                    try:
                        received.extend(terminal.read(4096))
                    except BlockingIOError:
                        pass
                    return b'received=reload-probe' in received

                wait_until(terminal_replies)
        finally:
            host.shutdown()
            terminal.close()
            window.close()
            window.deleteLater()
            app.processEvents()

    def test_real_shell_opens_before_selected_chat_is_ready(self):
        app = application()
        engine = QQmlEngine()
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(PROJECT / "qml/Main.qml")))
        window = component.create()
        self.assertIsNotNone(window, [error.toString() for error in component.errors()])
        host = ChatSurfaceHost()
        host._qml_root = window
        window.setProperty("engineTarget", "GPT_TUI")
        window.setProperty("surfaceHost", host)
        window.showNormal()
        window.resize(1280, 800)
        grids = []

        def attach_selected():
            if grids:
                return
            hole = window.findChild(QQuickItem, "gptTuiHost")
            grid = TerminalGrid(hole)
            grid.hide_replay(True)
            grids.append(grid)
            host._gpt_grid = grid
            host._sessions["ws.tui.gpt"] = {}
            host._startup_chat_checkpoint = ""

        def wait_until(condition, timeout=15):
            deadline = time.monotonic() + timeout
            while not condition() and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.005)
            self.assertTrue(condition(), "QML startup did not reach the expected state")

        def capture(name):
            output = os.environ.get("GG_TEST_ARTIFACTS")
            if output:
                destination = Path(output)
                destination.mkdir(parents=True, exist_ok=True)
                frame = window.grabWindow()
                self.assertGreaterEqual(frame.width(), 820)
                self.assertTrue(frame.save(str(destination / name)))

        try:
            # Real shell loaders and property bindings; only the external
            # engines and unrelated wallet hydration are replaced.
            with patch.object(host, "_attach_gpt_tui", side_effect=attach_selected), patch.object(
                host, "_attach_native_tui"
            ) as grok, patch.object(host, "hydrateDesktop", return_value=""):
                self.assertTrue(window.property("shellLoading"))
                diagnostic = window.findChild(QObject, "shellLoadFileLog")
                progress = window.findChild(QObject, "shellLoadProgressFill")
                active = window.findChild(QObject, "shellLoadProgressActive")
                self.assertEqual(progress.property("color").name(), "#858585")
                self.assertEqual(active.property("color").name(), "#af87ff")
                self.assertTrue(active.property("visible"))
                window.setProperty("paletteRoles", {"accent": "#949494", "warning": "#ffff00"})
                self.assertEqual(active.property("color").name(), "#af87ff")
                window.setProperty("startupServiceLabels", ["Läser in sparade uppgifter"])

                def startup_rows():
                    rows = {}
                    items = [window.contentItem()]
                    while items:
                        item = items.pop()
                        if item.objectName() == "shellLoadStep":
                            rows[item.property("text")] = item.property("color").name()
                        items.extend(item.childItems())
                    return rows

                self.assertEqual(startup_rows()["●  Programmoduler"], "#af87ff")
                self.assertIn("·  Läser in sparade uppgifter", startup_rows())
                self.assertFalse(diagnostic.property("visible"))
                window.setProperty("shellLoadCurrent", "Fixture startup failure")
                window.setProperty("startupFailed", True)
                self.assertTrue(diagnostic.property("visible"))
                self.assertEqual(diagnostic.property("text"), "Fixture startup failure")
                window.setProperty("startupFailed", False)
                window.setProperty("startupModulesReady", True)
                wait_until(lambda: bool(window.property("_workspaceLoaderReady"))
                           and bool(window.property("_utilityLoaderReady")))
                window.setProperty("startupStepNumber", 1)
                self.assertTrue(window.property("shellLoading"))
                self.assertEqual(startup_rows()["+  Arbetsytan"], "#a8a8a8")
                self.assertEqual(startup_rows()["●  Läser in sparade uppgifter"], "#af87ff")
                steps = window.findChild(QQuickItem, "shellLoadSteps")
                readout = window.findChild(QQuickItem, "shellLoadReadout")
                corner = steps.mapToScene(QPointF(0, 0))
                center = readout.mapToScene(QPointF(readout.width() / 2, readout.height() / 2))
                self.assertEqual(corner, QPointF(18, 18))
                self.assertAlmostEqual(center.x(), window.width() / 2, delta=1)
                self.assertAlmostEqual(center.y(), window.height() / 2, delta=1)
                events = steps.findChild(QQuickItem, "shellLoadEvents")
                detail = steps.findChild(QQuickItem, "shellLoadActiveDetail")
                self.assertIn("WorkspaceSurface.qml", events.property("text"))
                self.assertIn("UtilitySurface.qml", events.property("text"))
                self.assertEqual(detail.property("color").name(), "#af87ff")
                self.assertLess(events.parentItem().mapToScene(QPointF(0, events.parentItem().height())).y(),
                                readout.y())
                capture("startup-loading.png")
                window.setProperty("startupReady", True)
                wait_until(lambda: host.startupChatRestoring)
                host._startup_chat_timer.stop()
                self.assertFalse(window.property("shellLoading"))
                self.assertEqual(window.property("shellLoadPercent"), 100)
                grok.assert_not_called()
                capture("startup-restoring.png")
                grid = grids[0]
                self.assertFalse(window.property("shellLoading"))
                self.assertTrue(host.startupChatRestoring)
                self.assertFalse(grid.isEnabled())
                host._gpt_resume_pending = "selected-session"
                pane = grid.parentItem()
                overlay = pane.findChild(QQuickItem, "startupChatOverlay")
                label = next(item for item in overlay.findChildren(QQuickItem)
                             if item.property("text") == "Restoring your latest chat")
                self.assertEqual(label.property("color"), detail.property("color"))
                button = overlay.findChild(QQuickItem, "showStartupChatButton")
                self.assertTrue(button.isVisible())
                self.assertEqual(button.property("text"), "SHOW CHAT")
                app.processEvents()
                point = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
                QTest.mouseClick(window, Qt.MouseButton.LeftButton,
                                 Qt.KeyboardModifier.NoModifier, point.toPoint())
                self.assertFalse(host.startupChatRestoring)
                self.assertFalse(overlay.isVisible())
                self.assertTrue(grid.isEnabled())
                self.assertEqual(host._gpt_resume_pending, "selected-session")
                wait_until(grid.hasActiveFocus)
                self.assertEqual(grid._bytes_applied, 0)
                grid.feed_bytes(b"Sign in to continue\r\n")
                wait_until(lambda: not grid.output_pending())
                capture("startup-ready.png")
        finally:
            host._sessions.clear()
            host.shutdown()
            window.close()
            window.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
