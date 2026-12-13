"""Background GPTUI capture keeps the GUI responsive and rejects stale handoffs."""
from __future__ import annotations

import atexit
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.test_artifact_budget import ArtifactBudget

_CONTEXTS = ExitStack()
_TEMPORARY = _CONTEXTS.enter_context(tempfile.TemporaryDirectory(prefix="gg-gpt-capture-test-"))
_BUDGET = _CONTEXTS.enter_context(ArtifactBudget(Path(_TEMPORARY)))
atexit.register(_CONTEXTS.close)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["GG_DESKTOP_STATE_ROOT"] = str(_BUDGET.path / "state")
os.environ["GG_DESKTOP_DATA_ROOT"] = str(_BUDGET.path / "data")
os.environ["GG_USER_CODEX_HOME"] = str(_BUDGET.path / "codex")

from PySide6.QtCore import QCoreApplication, QObject, Qt, QTimer
from backend import chat_surface_host as source


class Timer:
    def __init__(self):
        self.starts = []
        self.active = False

    def start(self, milliseconds):
        self.starts.append(milliseconds)
        self.active = True

    def stop(self):
        self.active = False


class CaptureHost(QObject):
    """Use the real capture/input/lifecycle methods without starting app services."""

    _capture_gpt_session = source.ChatSurfaceHost._capture_gpt_session
    _finish_gpt_session_capture = source.ChatSurfaceHost._finish_gpt_session_capture
    _arm_gpt_session_capture = source.ChatSurfaceHost._arm_gpt_session_capture
    _adopt_gpt_session = source.ChatSurfaceHost._adopt_gpt_session
    _close = source.ChatSurfaceHost._close
    _watch_pty = source.ChatSurfaceHost._watch_pty
    _start_fresh_gpt_session = source.ChatSurfaceHost._start_fresh_gpt_session
    _reset_gpt_terminal = source.ChatSurfaceHost._reset_gpt_terminal
    _write_chat_terminal = source.ChatSurfaceHost._write_chat_terminal
    _scan_gpt_input = source.ChatSurfaceHost._scan_gpt_input
    _remember_gpt_input = source.ChatSurfaceHost._remember_gpt_input

    def __init__(self, root):
        super().__init__()
        self._sessions = {"ws.tui.gpt": {"proc": None}}
        self._tui_input_lines = {}
        self._gpt_grid = None
        self._gpt_input_line = ""
        self._gpt_pending_local_commands = []
        self._gpt_output_tail = ""
        self._gpt_session_id = ""
        self._gpt_codex_home = root
        self._gpt_sessions_root = root
        self._gpt_started_at = time.time() - 1
        self._gpt_capture_root = root
        self._gpt_capture_roots = (root,)
        self._gpt_capture_before = set()
        self._gpt_capture_attempts = 0
        self._gpt_capture_deadline = time.monotonic() + 30
        self._gpt_capture_timer = Timer()
        self._gpt_capture_reader = source._GptSessionCaptureReader(self)
        self._gpt_capture_reader.prepared.connect(
            self._finish_gpt_session_capture, Qt.ConnectionType.QueuedConnection)
        self.wallet_updates = []

    def _emit_wallet(self):
        self.wallet_updates.append((self._gpt_session_id, threading.get_ident()))

    def _flush_pty_write(self, key):
        self._sessions[key]["write_queue"].clear()
        return True


class GptSessionCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(dir=_BUDGET.path))
        self.root = Path(temporary)
        self.host = CaptureHost(self.root)
        self.reader = self.host._gpt_capture_reader
        self.contexts.callback(self.stop_reader)
        self.contexts.enter_context(patch.object(source, "save_codex_session_id", side_effect=lambda sid, *_: sid))
        self.contexts.enter_context(patch.object(source, "clear_session_id"))
        self.contexts.enter_context(patch.object(source, "sync_owned"))

    def stop_reader(self):
        self.reader.close()
        if self.reader._worker is not None:
            self.reader._worker.join(timeout=2)
            self.assertFalse(self.reader._worker.is_alive(), "Test capture worker did not exit")

    def until(self, predicate):
        deadline = time.monotonic() + 3
        while not predicate() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.001)
        self.assertTrue(predicate(), "Timed out waiting for queued capture")

    def rollout(self, root, number):
        root.mkdir(parents=True, exist_ok=True)
        path = root / (str(number) + ".jsonl")
        sid = "00000000-0000-0000-0000-" + str(number).zfill(12)
        path.write_text(json.dumps({"payload": {"id": sid}}) + "\n", encoding="utf-8")
        return sid, path

    def queue_result(self):
        sid, path = self.rollout(self.root, 1)
        queued = threading.Event()
        self.reader.prepared.connect(lambda *_: queued.set(), Qt.ConnectionType.DirectConnection)
        self.host._capture_gpt_session()
        self.assertTrue(queued.wait(2), "Worker did not queue its result")
        return sid, path

    def test_blocked_scanner_does_not_block_gui_timer_or_input(self):
        entered, release = threading.Event(), threading.Event()
        scanner_threads = []

        def blocked(*_):
            scanner_threads.append(threading.get_ident())
            entered.set()
            release.wait(2)
            return "", None, None

        try:
            with patch.object(self.reader, "_scan", side_effect=blocked):
                self.host._capture_gpt_session()
                self.assertTrue(entered.wait(1))
                gui_turns = []
                QTimer.singleShot(0, lambda: gui_turns.append("timer"))
                QTimer.singleShot(0, lambda: gui_turns.append(
                    self.host._write_chat_terminal("ws.tui.gpt", "hello\r", user_input=False)))
                self.until(lambda: len(gui_turns) == 2)
                self.assertEqual(gui_turns, ["timer", True])
                self.assertNotEqual(scanner_threads[0], threading.get_ident())
                self.assertEqual(self.host._gpt_capture_timer.starts, [250])
        finally:
            release.set()

    def test_new_rollout_in_fallback_root_is_adopted_on_gui_thread(self):
        desktop, shared = self.root / "desktop", self.root / "shared"
        _, existing = self.rollout(desktop, 1)
        sid, created = self.rollout(shared, 2)
        self.host._gpt_capture_roots = (desktop, shared)
        self.host._gpt_capture_before = {existing}
        self.host._capture_gpt_session()
        self.until(lambda: bool(self.host.wallet_updates))
        self.assertEqual(self.host.wallet_updates, [(sid, threading.get_ident())])
        self.assertEqual(self.host._gpt_sessions_root, shared)
        self.assertIn(created, self.host._gpt_capture_before)
        self.assertFalse(self.host._gpt_capture_timer.active)

    def test_registered_session_can_adopt_a_native_menu_or_fork_handoff(self):
        old, existing = self.rollout(self.root, 1)
        sid, _ = self.rollout(self.root, 2)
        self.host._gpt_session_id = old
        self.host._gpt_capture_before = {existing}
        # An empty Enter from a native menu is still enough to arm capture.
        self.host._write_chat_terminal("ws.tui.gpt", "\r", user_input=False)
        self.assertEqual(self.host._gpt_capture_timer.starts, [250])
        self.host._capture_gpt_session()
        self.until(lambda: self.host._gpt_session_id == sid)

    def test_repeated_requests_keep_only_latest_pending_work_and_one_worker(self):
        entered, release = threading.Event(), threading.Event()
        scanned, deliveries = [], []

        def scan(generation, started_at, *_):
            scanned.append((started_at, threading.get_ident()))
            if started_at == 1:
                entered.set()
                release.wait(2)
            return "", None, None

        self.reader.prepared.connect(lambda generation, _: deliveries.append(generation))
        try:
            with patch.object(self.reader, "_scan", side_effect=scan):
                self.reader.request(1, (), ())
                self.assertTrue(entered.wait(1))
                worker = self.reader._worker
                self.reader.request(2, (), ())
                self.reader.request(3, (), ())
                self.assertIs(self.reader._worker, worker)
                release.set()
                self.until(lambda: bool(deliveries))
                self.assertEqual([row[0] for row in scanned], [1, 3])
                self.assertEqual(len({row[1] for row in scanned}), 1)
                self.assertEqual(deliveries, [3])
        finally:
            release.set()

    def test_queued_result_is_rejected_after_close(self):
        self.queue_result()
        self.host._close("ws.tui.gpt")
        self.app.processEvents()
        self.assertEqual(self.host.wallet_updates, [])
        self.assertEqual(self.host._gpt_session_id, "")

    def test_new_enter_rejects_old_result_without_cancelling_its_capture_timer(self):
        self.queue_result()
        self.host._write_chat_terminal("ws.tui.gpt", "next turn\r", user_input=False)
        self.app.processEvents()
        self.assertEqual(self.host.wallet_updates, [])
        self.assertEqual(self.host._gpt_capture_timer.starts, [250])
        self.assertTrue(self.host._gpt_capture_timer.active)

    def test_queued_result_is_rejected_after_new(self):
        self.queue_result()

        def fresh_launch():
            self.host._sessions["ws.tui.gpt"] = {"proc": None}
            return True

        self.host._start_gpt_tui = fresh_launch
        self.assertTrue(self.host._start_fresh_gpt_session())
        self.app.processEvents()
        self.assertEqual(self.host.wallet_updates, [("", threading.get_ident())])
        self.assertEqual(self.host._gpt_session_id, "")

    def test_queued_result_is_rejected_when_another_pty_is_registered(self):
        self.queue_result()
        with patch.object(source, "QSocketNotifier"), patch.object(source, "QTimer"):
            self.host._watch_pty("ws.tui.gpt", None, Mock())
        self.app.processEvents()
        self.assertEqual(self.host.wallet_updates, [])

    def test_shutdown_reader_rejects_queued_results_and_future_requests(self):
        self.queue_result()
        self.reader.close()  # The same cancellation used by ChatSurfaceHost.shutdown.
        self.host._capture_gpt_session()
        self.app.processEvents()
        self.assertEqual(self.host.wallet_updates, [])
        self.assertIsNone(self.reader._pending)

    def test_delayed_rollout_retry_interval_and_deadline_are_preserved(self):
        self.host._sessions["ws.tui.gpt"]["proc"] = Mock(poll=lambda: None)
        self.host._capture_gpt_session()
        self.until(lambda: self.host._gpt_capture_timer.starts == [500])
        self.host._gpt_capture_attempts = 10
        self.host._capture_gpt_session()
        self.until(lambda: self.host._gpt_capture_timer.starts == [500, 2000])
        self.host._gpt_capture_deadline = time.monotonic() - 1
        self.host._capture_gpt_session()
        self.until(lambda: not self.host._gpt_capture_timer.active)
        self.assertEqual(self.host._gpt_capture_attempts, 0)
        self.assertEqual(self.host._gpt_capture_deadline, 0)

    def test_worker_start_failure_allows_a_safe_later_request(self):
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("injected start failure")):
            with self.assertRaisesRegex(RuntimeError, "injected"):
                self.host._capture_gpt_session()
        self.assertIsNone(self.reader._worker)
        self.assertIsNone(self.reader._pending)
        self.rollout(self.root, 1)
        self.host._capture_gpt_session()
        self.until(lambda: bool(self.host.wallet_updates))


def tearDownModule():
    # Run final budget checks as part of unittest, before tempfile finalizers.
    # Any cleanup failure must fail the suite rather than only print at exit.
    _CONTEXTS.close()


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        _CONTEXTS.close()
