"""The desktop opens while the selected chat's PTY replays its history."""
from __future__ import annotations

import os
import json
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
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
from backend import chat_surface_host as chat_source
from backend import chat_sessions
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget


def setUpModule():
    # Startup chat tests exercise the PTY and QML without spawning unrelated
    # telemetry subprocesses while the Qt terminal workers start and stop.
    telemetry = patch("backend.tmog_sampler.TmogSampler._collect", return_value={"pending": True})
    telemetry.start()
    unittest.addModuleCleanup(telemetry.stop)


def tearDownModule():
    _HOME.cleanup()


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


def destroy_qml_fixture(app, engine, window, host):
    """Close the window; its isolated Qt process owns the remaining lifetime."""
    window.close()
    window.deleteLater()
    app.processEvents()


def startup_main_component(engine, source=None):
    component = QQmlComponent(engine)
    if source is None:
        source = Path(os.environ.get("GG_STARTUP_MAIN_SOURCE", PROJECT / "qml/Main.qml")).read_bytes()
    component.setData(source, QUrl.fromLocalFile(str(PROJECT / "qml/Main.qml")))
    return component


def run_native_fixture_in_fresh_process(test):
    """Keep the unchanged native assertions inside one fresh Qt process per case."""
    import psutil
    from backend import platform_process

    name = "tests.test_startup_chat_restore." + type(test).__name__ + "." + test._testMethodName
    if os.environ.get("GG_STARTUP_QT_TEST_CHILD") == name:
        return False  # Recursion marker only; the complete test body follows.
    with tempfile.TemporaryDirectory(prefix="gg-startup-qt-child-") as temporary:
        with ArtifactBudget(Path(temporary)) as budget:
            runtime = budget.path / "runtime"
            runtime.mkdir(mode=0o700)
            environment = {
                "TEMP": str(budget.path), "TMP": str(budget.path),
                "GG_RUNTIME_DIR": str(runtime), "GG_STARTUP_QT_TEST_CHILD": name,
                "GG_DATA_HOME": str(budget.path / "data"),
                "GG_USER_HOME": str(budget.path / "user"),
                "GG_DESKTOP_STATE_ROOT": str(budget.path / "state"),
                "GG_DESKTOP_DATA_ROOT": str(budget.path / "desktop-data"),
                "GG_USER_CODEX_HOME": str(budget.path / "codex"),
                "CODEX_HOME": str(budget.path / "codex"),
                "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                "QT_QUICK_CONTROLS_STYLE": "Basic", "QT_FORCE_STDERR_LOGGING": "1",
                "PYTHONFAULTHANDLER": "1", "PYTHONDONTWRITEBYTECODE": "1",
            }
            source = getattr(test, "qml_source", None)
            if source is not None:
                candidate = budget.path / "candidate-Main.qml"
                candidate.write_bytes(source)
                environment["GG_STARTUP_MAIN_SOURCE"] = str(candidate)
            owner = None
            owner_created = None
            descendants = {}
            last_observation = 0.0
            real_popen = platform_process.subprocess.Popen

            def start_owned(*args, **kwargs):
                nonlocal owner, owner_created
                owner = real_popen(*args, **kwargs)
                try:
                    owner_created = psutil.Process(owner.pid).create_time()
                except psutil.NoSuchProcess:
                    owner_created = None
                return owner

            def observe_owned_descendants():
                nonlocal last_observation
                now = time.monotonic()
                if owner is None or owner_created is None or now - last_observation < .05:
                    return False
                last_observation = now
                try:
                    process_owner = psutil.Process(owner.pid)
                    if process_owner.create_time() != owner_created:
                        return False
                    children = process_owner.children(recursive=True)
                    for process in children:
                        try:
                            descendants[process.pid] = process.create_time()
                        except psutil.NoSuchProcess:
                            pass
                except psutil.NoSuchProcess:
                    pass
                return False  # Observation never cancels or relaxes a test.

            try:
                with patch.object(platform_process.subprocess, "Popen", side_effect=start_owned):
                    code, stdout, stderr, trigger = run_bounded(
                        [sys.executable, "-X", "utf8", "-B", "-X", "faulthandler",
                         "-m", "unittest", "-v", name],
                        cwd=PROJECT, env=environment, timeout=30, max_output_bytes=32768,
                        cancelled=observe_owned_descendants)
            finally:
                # A native crash skips the child's Python finally blocks.
                # Retire only descendants observed under this exact test owner.
                for pid, created in reversed(tuple(descendants.items())):
                    try:
                        process = psutil.Process(pid)
                        if process.create_time() != created:
                            continue
                        process.terminate()
                        try:
                            process.wait(timeout=2)
                        except psutil.TimeoutExpired:
                            if process.create_time() == created:
                                process.kill()
                                process.wait(timeout=2)
                    except psutil.NoSuchProcess:
                        pass
            detail = stdout.decode("utf-8", "replace") + stderr.decode("utf-8", "replace")
            test.assertEqual(trigger, "NONE", detail)
            test.assertEqual(code, 0, detail)
            test.assertIn("Ran 1 test", detail)
    return True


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


class SavedChatResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-selected-resume-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.home = self.budget.path / "codex"
        self.sessions = self.home / "sessions"
        self.sessions.mkdir(parents=True)
        self.shared = self.budget.path / "shared-sessions"
        self.shared.mkdir()
        self.pointer = self.budget.path / "active-session.json"
        self.sid = "00000000-0000-0000-0000-000000000021"
        self.contexts.enter_context(patch.object(chat_sessions, "CATALOG_PATH", self.budget.path / "chat-sessions.json"))
        chat_sessions.remember_session(self.sid, "GPT_TUI")
        for name, value in (("DESKTOP_CODEX_SESSION_STATE", self.pointer),
                            ("DESKTOP_CODEX_HOME", self.home),
                            ("DESKTOP_CODEX_SESSIONS", self.sessions),
                            ("CODEX_SESSIONS", self.shared)):
            self.contexts.enter_context(patch.object(chat_source, name, value))
        chat_source.save_codex_session_id(self.sid, self.pointer)
        self.original_pointer = self.pointer.read_bytes()
        self.host = ChatSurfaceHost()
        self.contexts.callback(self.close_host)
        self.messages = []
        self.host._gpt_grid = SimpleNamespace(feed_bytes=self.messages.append)
        self.host._gpt_size = (80, 24)
        self.root = QObject()
        self.root.setProperty("engineTarget", "GPT_TUI")
        self.host._qml_root = self.root
        self.host._gpt_codex_home = self.home
        self.host._gpt_sessions_root = self.sessions
        self.host._gpt_storage_guard = Mock(poll=lambda: None)
        self.host._gpt_storage_guard_root = self.sessions
        self.launch = self.contexts.enter_context(patch.object(
            chat_source, "_terminal_process", return_value=(Mock(), Mock())))
        self.contexts.enter_context(patch.object(chat_source, "_open_pty", return_value=(None, None)))
        self.contexts.enter_context(patch.object(chat_source, "_close_pty_handle"))
        self.contexts.enter_context(patch.object(chat_source.shutil, "which", return_value=sys.executable))
        self.contexts.enter_context(patch("backend.platform_support.windows_codex_binary", return_value=sys.executable))
        self.contexts.enter_context(patch.object(self.host, "_watch_pty", side_effect=lambda identity, proc, master:
            self.host._sessions.update({identity: {"proc": proc}})))
        self.contexts.enter_context(patch.object(self.host, "_gptui_developer_instructions", return_value="offline fixture"))
        self.contexts.enter_context(patch.object(self.host, "_ensure_flow_operator",
            return_value=SimpleNamespace(endpoint_environment=lambda: {})))
        self.fresh_home = self.contexts.enter_context(patch.object(
            self.host, "_ensure_gpt_codex_home", return_value=True))
        if os.name != "nt":
            self.contexts.enter_context(patch.object(chat_source.fcntl, "ioctl"))
            self.contexts.enter_context(patch.object(chat_source.os, "set_blocking"))

    def close_host(self):
        self.host._sessions.clear()  # This fixture registers only fake PTYs.
        self.host._gpt_grid = None
        self.host.shutdown()

    def assert_selected_identity_preserved(self):
        self.assertEqual(self.host._gpt_session_id, self.sid)
        self.assertEqual(self.host._gpt_codex_home, self.home)
        self.assertEqual(self.host._gpt_sessions_root, self.sessions)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        self.launch.assert_not_called()
        self.fresh_home.assert_not_called()
        text = b"".join(self.messages).decode("utf-8")
        self.assertIn("Försök igen.", text)
        self.assertNotIn(self.sid, text)

    def test_missing_selected_chat_can_resume_when_its_file_returns(self):
        checked = self.host._check_gpt_resume(self.sid)
        self.assertEqual(checked, (None, None, False))
        self.assertFalse(self.host._start_gpt_tui(checked))
        self.assert_selected_identity_preserved()
        rollout = self.sessions / "selected.jsonl"
        rollout.write_text(json.dumps({"payload": {"id": self.sid}}) + "\n", encoding="utf-8")
        with patch.object(chat_source, "prepare_codex_resume", return_value={"status": "unchanged"}):
            checked = self.host._check_gpt_resume(self.sid)
        self.assertTrue(self.host._start_gpt_tui(checked))
        argv = self.launch.call_args.args[0]
        self.assertEqual(argv[argv.index("resume") + 1], self.sid)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        self.fresh_home.assert_not_called()

    def test_inconsistent_success_without_location_or_path_cannot_start_fresh(self):
        for checked in ((None, None, True), ((self.home, self.sessions), None, True)):
            with self.subTest(checked=checked):
                self.assertFalse(self.host._start_gpt_tui(checked))
                self.assert_selected_identity_preserved()

    def test_unreadable_selected_file_can_retry_the_same_session(self):
        rollout = self.sessions / "selected.jsonl"
        rollout.write_text(json.dumps({"payload": {"id": self.sid}}) + "\n", encoding="utf-8")
        with patch.object(self.host, "_gpt_session_location", return_value=(self.home, self.sessions)), \
             patch.object(chat_source, "codex_session_path", return_value=rollout), \
             patch.object(chat_source, "prepare_codex_resume", side_effect=[
                 OSError("offline fixture unavailable"), {"status": "unchanged"}]):
            failed = self.host._check_gpt_resume(self.sid)
            self.assertFalse(self.host._start_gpt_tui(failed))
            self.assert_selected_identity_preserved()
            checked = self.host._check_gpt_resume(self.sid)
            self.assertTrue(self.host._start_gpt_tui(checked))
        argv = self.launch.call_args.args[0]
        self.assertEqual(argv[argv.index("resume") + 1], self.sid)
        self.assertEqual(self.host._gpt_session_id, self.sid)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        self.fresh_home.assert_not_called()

    def test_no_selected_session_still_starts_a_new_chat(self):
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        self.host._gpt_session_id = ""
        chat_source.clear_session_id(self.pointer)
        with patch.object(self.host, "_check_gpt_resume") as check:
            self.assertTrue(self.host._start_gpt_tui())
        check.assert_not_called()
        self.fresh_home.assert_called_once_with()
        self.assertNotIn("resume", self.launch.call_args.args[0])
        self.assertEqual(self.host._gpt_session_id, "")
        self.assertEqual(published, [])

    def test_successful_resume_publishes_current_chat_without_wallet_or_replay_ready(self):
        rollout = self.sessions / "selected.jsonl"
        rollout.write_text(json.dumps({"payload": {"id": self.sid}}) + "\n", encoding="utf-8")
        self.host._startup_chat_restoring = True
        self.host._startup_chat_terminal = "ws.tui.gpt"
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        with patch.object(chat_source, "grok_wallet_snapshot", side_effect=AssertionError("Unexpected wallet read")), \
             patch.object(self.host, "_request_gpt_wallet", side_effect=AssertionError("Unexpected usage polling")):
            self.assertTrue(self.host._start_gpt_tui(((self.home, self.sessions), rollout, True)))
        rows = json.loads(published[-1])
        self.assertTrue(next(row for row in rows if row["session_id"] == self.sid)["current"])
        self.assertTrue(self.host.startupChatRestoring)
        self.assertIsNone(self.host._startup_chat_checkpoint)
        self.host._emit_chat_sessions()
        self.assertEqual(len(published), 1)

    def test_failed_validation_or_pty_start_never_publishes_current_chat(self):
        rollout = self.sessions / "selected.jsonl"
        rollout.write_text(json.dumps({"payload": {"id": self.sid}}) + "\n", encoding="utf-8")
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        self.assertFalse(self.host._start_gpt_tui((None, None, False)))
        self.launch.side_effect = OSError("offline fixture cannot start")
        self.assertFalse(self.host._start_gpt_tui(((self.home, self.sessions), rollout, True)))
        self.assertEqual(published, [])
        self.assertNotIn("ws.tui.gpt", self.host._sessions)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)

    def test_catalog_io_after_launch_keeps_the_pty_and_wallet_can_retry_publication(self):
        rollout = self.sessions / "selected.jsonl"
        rollout.write_text(json.dumps({"payload": {"id": self.sid}}) + "\n", encoding="utf-8")
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        with patch.object(self.host, "_emit_chat_sessions", side_effect=OSError("offline catalog unavailable")):
            self.assertTrue(self.host._start_gpt_tui(((self.home, self.sessions), rollout, True)))
            self.assertTrue(self.host._start_gpt_tui())
        self.assertIn("ws.tui.gpt", self.host._sessions)
        self.assertEqual(self.launch.call_count, 1)
        self.assertEqual(published, [])
        with patch.object(chat_source, "grok_wallet_snapshot", return_value={}), \
             patch.object(self.host, "_request_gpt_wallet"):
            self.host._emit_wallet()
        rows = json.loads(published[-1])
        self.assertTrue(next(row for row in rows if row["session_id"] == self.sid)["current"])

    def test_chat_publication_preserves_cached_grok_fallback_legacy_filter_and_dedup(self):
        grok = "00000000-0000-0000-0000-000000000023"
        legacy = "00000000-0000-0000-0000-000000000024"
        chat_sessions.remember_session(grok, "GROK_TUI")
        chat_sessions.remember_session(legacy, "GPT_TUI")
        self.host._legacy_gpt_session_id = legacy
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        with patch.object(chat_source, "grok_wallet_snapshot", return_value={"session": str(self.home / grok)}), \
             patch.object(self.host, "_request_gpt_wallet"):
            self.host._emit_wallet()
        rows = json.loads(published[-1])
        self.assertTrue(next(row for row in rows if row["session_id"] == grok)["current"])
        self.assertNotIn(legacy, [row["session_id"] for row in rows])
        with patch.object(chat_source, "grok_wallet_snapshot", side_effect=AssertionError("Unexpected wallet read")), \
             patch.object(self.host, "_request_gpt_wallet", side_effect=AssertionError("Unexpected usage polling")):
            self.host._emit_chat_sessions()
        self.assertEqual(len(published), 1)

    def test_later_rollout_adoption_still_publishes_its_current_catalog_row(self):
        adopted = "00000000-0000-0000-0000-000000000025"
        self.host._gpt_session_id = ""
        self.host._sessions["ws.tui.gpt"] = {}
        published = []
        self.host.chatSessionsChanged.connect(published.append)
        with patch.object(chat_source, "grok_wallet_snapshot", return_value={}), \
             patch.object(self.host, "_request_gpt_wallet"):
            self.host._adopt_gpt_session(adopted, sessions_root=self.sessions)
        rows = json.loads(published[-1])
        self.assertTrue(next(row for row in rows if row["session_id"] == adopted)["current"])
        self.assertEqual(chat_source.load_codex_session_id(self.pointer), adopted)

    def test_failed_explicit_switch_restores_its_previous_saved_selection(self):
        previous = "00000000-0000-0000-0000-000000000022"
        previous_home = self.budget.path / "previous-codex"
        previous_root = previous_home / "sessions"
        previous_root.mkdir(parents=True)
        self.host._gpt_resume_pending = self.sid
        self.host._gpt_resume_previous = (self.sid, previous, previous_home, previous_root)
        self.host._finish_gpt_resume(self.sid, (None, None, False))
        self.assertEqual(self.host._gpt_session_id, previous)
        self.assertEqual(self.host._gpt_codex_home, previous_home)
        self.assertEqual(self.host._gpt_sessions_root, previous_root)
        self.assertEqual(chat_source.load_codex_session_id(self.pointer), previous)
        self.assertIsNone(self.host._gpt_resume_pending)
        self.assertIsNone(self.host._gpt_resume_previous)
        self.launch.assert_not_called()
        self.fresh_home.assert_not_called()


class StartupPtyTests(unittest.TestCase):
    def test_resumed_process_pause_does_not_reveal_older_history(self):
        if run_native_fixture_in_fresh_process(self):
            return
        app = application()
        engine = QQmlEngine()
        component = startup_main_component(engine)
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
                destroy_qml_fixture(app, engine, root, host)


class StartupQmlTests(unittest.TestCase):
    qml_source = None

    @unittest.skipUnless(os.name == 'nt', 'Windows ConPTY regression')
    def test_reload_from_crypto_preserves_the_live_terminal_and_reopens_the_workspace(self):
        if run_native_fixture_in_fresh_process(self):
            return
        from PySide6.QtQml import QQmlExpression, qmlContext
        from backend.windows_pty import WindowsPty

        app = application()
        engine = QQmlEngine()
        component = startup_main_component(engine)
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
            destroy_qml_fixture(app, engine, window, host)

    def _startup_failure_window(self, transform=None):
        app = application()
        engine = QQmlEngine()
        source = None
        if transform is not None:
            source = transform(Path(os.environ.get("GG_STARTUP_MAIN_SOURCE", PROJECT / "qml/Main.qml")).read_bytes())
        component = startup_main_component(engine, source)
        window = component.create()
        self.assertIsNotNone(window, [error.toString() for error in component.errors()])
        window.showNormal()
        return app, engine, component, window

    def _startup_wait(self, app, condition, timeout=15):
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.005)
        self.assertTrue(condition(), "QML startup did not reach the expected state")

    def test_binding_failure_stays_visible_without_false_ready_or_queued_retry(self):
        if run_native_fixture_in_fresh_process(self):
            return
        from startup import FirstFrameBootstrap

        def inject(source):
            anchor = b"function bindWorkspace(item) {"
            self.assertEqual(source.count(anchor), 1)
            source = source.replace(anchor, anchor + b' root.fixtureBindCalls += 1; if (root.fixtureBindCalls === 1) throw new Error("Fixture workspace binding failed");')
            return source.replace(b"property bool startupFailed: false", b"property int fixtureBindCalls: 0\n    property bool startupFailed: false")

        app, engine, component, window = self._startup_failure_window(inject)
        with patch("startup.install_shutdown_guard"):
            bootstrap = FirstFrameBootstrap(window, app, engine)
        bootstrap._load_backend = Mock()
        try:
            bootstrap.start()
            window.setProperty("startupModulesReady", True)
            self._startup_wait(app, lambda: window.property("_workspaceLoaderReady") and window.property("_utilityLoaderReady"))
            self._startup_wait(app, lambda: window.property("startupElapsedSeconds") > 0)
            window.setProperty("startupReady", True)
            self.assertTrue(window.property("startupFailed"))
            self.assertFalse(window.property("startupReady"))
            self.assertTrue(window.property("shellLoading"))
            self.assertFalse(window.property("_shellHydrated"))
            self.assertFalse(window.property("_initialStartupComplete"))
            diagnostic = window.findChild(QQuickItem, "shellLoadFileLog")
            self.assertTrue(diagnostic.isVisible())
            self.assertIn("Fixture workspace binding failed", diagnostic.property("text"))
            frozen = window.property("startupElapsedSeconds")
            window.finishShellLoad()
            window.finishShellLoad()
            window.loadDesktopShell()
            QTest.qWait(150)
            self.assertTrue(window.property("startupFailed"))
            self.assertFalse(window.property("_shellHydrated"))
            self.assertEqual(window.property("fixtureBindCalls"), 1)
            self.assertEqual(window.property("startupElapsedSeconds"), frozen)
            self.assertIn("Fixture workspace binding failed", window.property("shellLoadCurrent"))
            self.assertFalse(bootstrap._clock.isActive())
            label = window.findChild(QQuickItem, "shellLoadPhaseLabel")
            self.assertIn(" s", label.property("text"))
            window.beginShellLoad("RELOAD")
            self.assertFalse(window.property("startupFailed"))
        finally:
            bootstrap._cancel()
            bootstrap.deleteLater()
            destroy_qml_fixture(app, engine, window, None)

    def _assert_actual_loader_failure(self, method, expected):
        def inject(source):
            anchor = ("function " + method + "() {").encode()
            self.assertEqual(source.count(anchor), 1)
            return source.replace(anchor, anchor + b' return Qt.resolvedUrl("components/fixture-missing-startup.qml");')

        app, engine, component, window = self._startup_failure_window(inject)
        try:
            window.setProperty("startupModulesReady", True)
            self._startup_wait(app, lambda: bool(window.property("startupFailed")))
            self.assertTrue(window.property("shellLoading"))
            self.assertFalse(window.property("startupReady"))
            self.assertFalse(window.property("_shellHydrated"))
            self.assertIn(expected, window.property("shellLoadCurrent"))
            window.finishShellLoad()
            self.assertTrue(window.property("startupFailed"))
            diagnostic = window.findChild(QQuickItem, "shellLoadFileLog")
            self.assertTrue(diagnostic.isVisible())
            self.assertIn(expected, diagnostic.property("text"))
        finally:
            destroy_qml_fixture(app, engine, window, None)

    def test_workspace_loader_error_keeps_failure_overlay_visible(self):
        if run_native_fixture_in_fresh_process(self):
            return
        self._assert_actual_loader_failure("workspaceUrl", "WorkspaceSurface.qml")

    def test_utility_loader_error_is_not_counted_as_ready(self):
        if run_native_fixture_in_fresh_process(self):
            return
        self._assert_actual_loader_failure("utilityUrl", "UtilitySurface.qml")

    def test_floating_panels_coexist_raise_on_click_and_drag_and_close_individually(self):
        if run_native_fixture_in_fresh_process(self):
            return
        app, engine, component, window = self._startup_failure_window()
        try:
            window.resize(1280, 800)
            window.setProperty("startupModulesReady", True)
            self._startup_wait(app, lambda: window.property("_workspaceLoaderReady") and window.property("_utilityLoaderReady"))
            window.setProperty("startupReady", True)
            self._startup_wait(app, lambda: not window.property("shellLoading"))

            def click(item, point=None):
                self.assertIsNotNone(item)
                point = point or QPointF(item.width() / 2, item.height() / 2)
                position = item.mapToScene(point).toPoint()
                QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, position)
                app.processEvents()

            click(window.findChild(QQuickItem, "topBarSettingsButton"))
            click(window.findChild(QQuickItem, "topBarWalletChip"))
            click(window.findChild(QQuickItem, "topBarCommandPaletteButton"))
            settings = window.findChild(QQuickItem, "settingsPopup")
            wallet = window.findChild(QQuickItem, "walletPopup")
            commands = window.findChild(QQuickItem, "commandPalette")
            self.assertTrue(all(item.isVisible() for item in (settings, wallet, commands)))
            window.openSettingsPage("CHAT")
            self.assertTrue(all(item.isVisible() for item in (settings, wallet, commands)))
            self.assertGreater(settings.z(), max(wallet.z(), commands.z()))
            # Expose a piece of each real panel, including both drag grips.
            settings.setProperty("visualWidth", 250)
            settings.setProperty("visualHeight", 500)
            settings.setX(20)
            settings.setY(90)
            wallet.setX(890)
            wallet.setY(90)
            window.openCommandPalette()
            query = commands.findChild(QQuickItem, "commandPaletteField")
            self._startup_wait(app, query.hasActiveFocus)
            query.setProperty("text", "synthetic query")

            click(settings, QPointF(3, 80))
            self.assertGreater(settings.z(), max(wallet.z(), commands.z()))
            self.assertTrue(window.property("commandPaletteOpen"))
            click(wallet, QPointF(wallet.width() - 3, 100))
            self.assertGreater(wallet.z(), max(settings.z(), commands.z()))
            self.assertTrue(window.property("settingsOpen"))
            click(query, QPointF(query.width() / 2, query.height() / 2))
            self.assertGreater(commands.z(), max(settings.z(), wallet.z()))
            self.assertTrue(query.hasActiveFocus())
            self.assertEqual(query.property("text"), "synthetic query")

            grip = settings.findChild(QQuickItem, "settingsDragBar")
            start = grip.mapToScene(QPointF(grip.width() / 2, grip.height() / 2)).toPoint()
            before = (settings.x(), settings.y())
            QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
            QTest.mouseMove(window, start + QPointF(12, 12).toPoint(), 20)
            QTest.mouseMove(window, start + QPointF(35, 25).toPoint(), 20)
            QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, start + QPointF(35, 25).toPoint())
            app.processEvents()
            self.assertNotEqual((settings.x(), settings.y()), before)
            self.assertGreater(settings.z(), max(wallet.z(), commands.z()))
            self.assertTrue(all(item.isVisible() for item in (settings, wallet, commands)))
            self.assertLess(max(item.z() for item in (settings, wallet, commands)),
                            window.findChild(QQuickItem, "shellLoadOverlay").z())
            QTest.keyClick(window, Qt.Key_Escape)
            app.processEvents()
            self.assertFalse(window.property("settingsOpen"))
            self.assertTrue(window.property("walletOpen"))
            self.assertTrue(window.property("commandPaletteOpen"))
            close = wallet.findChild(QQuickItem, "walletCloseButton")
            click(close, QPointF(close.width() / 2, close.height() / 2))
            self.assertFalse(window.property("walletOpen"))
            self.assertTrue(window.property("commandPaletteOpen"))
            click(query, QPointF(query.width() / 2, query.height() / 2))
            QTest.keyClick(window, Qt.Key_Escape)
            self.assertFalse(window.property("commandPaletteOpen"))
        finally:
            destroy_qml_fixture(app, engine, window, None)

    def test_real_shell_opens_before_selected_chat_is_ready(self):
        if run_native_fixture_in_fresh_process(self):
            return
        app = application()
        engine = QQmlEngine()
        component = startup_main_component(engine)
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
                window.setProperty("startupElapsedSeconds", 3.5)
                elapsed = window.findChild(QQuickItem, "shellLoadPercentLabel")
                self.assertEqual(elapsed.property("text"), str(window.property("shellLoadPercent")) + "% · 3.5 s")
                window.setProperty("shellLoadCurrent", "Fixture startup failure")
                window.setProperty("startupFailed", True)
                self.assertTrue(diagnostic.property("visible"))
                self.assertEqual(diagnostic.property("text"), "Fixture startup failure")
                self.assertEqual(window.findChild(QQuickItem, "shellLoadPhaseLabel").property("text"),
                                 window.property("shellLoadLabel") + " · 3.5 s")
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
                selected_chat = "00000000-0000-0000-0000-000000000033"
                chat_sessions.remember_session(selected_chat, "GPT_TUI")
                host._gpt_session_id = selected_chat
                host._wallet_timer.stop()
                with patch.object(chat_source, "grok_wallet_snapshot", side_effect=AssertionError("Unexpected wallet read")), \
                     patch.object(host, "_request_gpt_wallet", side_effect=AssertionError("Unexpected usage polling")):
                    host._emit_chat_sessions()
                self.assertEqual(window.property("activeChatSession"), selected_chat)
                rail = next(item for item in window.findChildren(QQuickItem)
                            if item.property("chatSessionsJson") is not None
                            and item.property("vaultContainer") is not None)
                self.assertEqual(rail.property("activeChatSession"), selected_chat)
                selected_row = next(row for row in json.loads(window.property("chatSessionsJson"))
                                    if row["session_id"] == selected_chat)
                self.assertTrue(selected_row["current"])

                def selected_chat_label():
                    items = [rail]
                    while items:
                        item = items.pop()
                        if item.property("text") == selected_row["label"]:
                            return item
                        items.extend(item.childItems())
                    return None

                wait_until(lambda: selected_chat_label() is not None)
                self.assertTrue(selected_chat_label().property("font").bold())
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
            # Keep the real workspace CMD/ConPTY owner until shutdown closes
            # it; dropping every session here leaves its working directory
            # locked when the isolated child removes its temporary home.
            host.shutdown()
            destroy_qml_fixture(app, engine, window, host)


if __name__ == "__main__":
    unittest.main()
