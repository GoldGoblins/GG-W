"""Physical Qt terminal input reaches the exact FLOW chat approval gate.

All authority/state below belongs to an owned temporary fixture. The worker
is synthetic; this suite never touches a live grant or starts Codex.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class FlowChatApprovalInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="gg-flow-chat-input-")
        cls.environment = patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen",
            "GG_DATA_HOME": cls.temporary.name,
            "GG_USER_HOME": cls.temporary.name,
            "GG_DESKTOP_STATE_ROOT": str(Path(cls.temporary.name) / "state"),
            "GG_DESKTOP_DATA_ROOT": str(Path(cls.temporary.name) / "data"),
        })
        cls.environment.start()
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.temporary.cleanup()

    def setUp(self):
        from PySide6.QtCore import QObject
        import main
        from backend import flow_tui, live_mandate_store
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        from backend.terminal_grid import TerminalGrid
        from backend.test_artifact_budget import ArtifactBudget

        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.calls = []

        class OfflineMotor:
            def describe(_self):
                return [dict(id="codex", available=True)]

            def execute(_self, job, cancelled):
                self.calls.append(job["role"])
                return dict(ok=True, usage={}, output=dict(summary="fixture result",
                    findings=[], artifacts=[], verdict="APPROVE" if job["role"] == "reviewer" else "COMPLETE"))

        self.service = flow_tui.FlowService(self.budget.path / "flow.sqlite", providers=OfflineMotor())
        # This test covers input/authority routing with an in-process fake
        # motor, not admission of additional real model processes.
        self.service.runtime.capacity_probe = lambda _path, _active, configured: (configured, "SYNTHETIC_TEST_CAPACITY")
        self.addCleanup(self.service.close)
        service_patch = patch.object(flow_tui, "_SERVICE", self.service)
        service_patch.start()
        self.addCleanup(service_patch.stop)
        self.root = QObject()
        self.root.setProperty("engineTarget", "GPT_TUI")
        self.bridge = main.ChatBridge(self.root, defer_startup=True)
        self.messages = []
        self.bridge._append = lambda *args: self.messages.append(args)
        self.bridge._task_ledger = main.control_contract.TaskLedger(self.budget.path / "ledger")
        self.bridge._live_mandate_store = live_mandate_store.MandateStore(self.budget.path / "mandates")
        self.bridge._live_mandate_store.initialize()
        # Exercise the real terminal slots without starting unrelated app
        # timers, loading a user's session catalog, or global shutdown work.
        self.host = ChatSurfaceHost.__new__(ChatSurfaceHost)
        QObject.__init__(self.host)
        self.host._sessions = {}
        self.host._tui_input_lines = {}
        self.host._gpt_input_line = ""
        self.host._gpt_pending_local_commands = []
        self.host._gpt_capture_root = None
        self.host._gpt_capture_roots = ()
        self.host._flow_ui = FlowUiBridge(self.host, lambda _raw: None,
            factory=lambda: self.service, approval_handler=self.bridge._capture_flow_operation)
        self.host.set_tui_chat_line_handler(self.bridge._handle_tui_chat_line)
        self.bridge._resident_chat = SimpleNamespace(_surface_host=self.host)
        self.host._sessions["ws.tui.gpt"] = dict(master=123, write_queue=bytearray(), write_notifier=None)
        self.writes = []
        write_patch = patch("backend.chat_surface_host._write_pty",
            side_effect=lambda _fd, data: self.writes.append(bytes(data)) or len(data))
        write_patch.start()
        self.addCleanup(write_patch.stop)
        self.grid = TerminalGrid()
        self.grid.dataProduced.connect(self.host.gptTuiWrite)
        self.addCleanup(self.close_host)

    def close_host(self):
        self.grid._stop_worker()
        self.grid.deleteLater()
        self.host._sessions.clear()
        self.host._flow_ui.close()
        self.host._close_flow_operator()
        self.host.deleteLater()
        self.app.processEvents()

    def pump(self, predicate=lambda: True, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(.002)
        self.fail("bounded Qt fixture did not settle")

    def submit_flow(self):
        self.service.configure(dict(max_calls=4, max_inflight=2, deadline_s=60))
        self.service.import_plan(dict(request="Inspect this exact fixture", jobs=[
            dict(key="one", prompt="inspect one"), dict(key="two", prompt="inspect two")]))
        raw = self.host._flow_ui.request("start")
        self.pump(lambda: bool(self.bridge._pending_mandates))
        import json
        self.assertTrue(json.loads(raw)["approval_required"])
        self.assertEqual(self.calls, [])
        return self.service.status()["run"]["id"]

    def type_keys(self, text):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        for char in text:
            self.grid.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, ord(char.upper()),
                Qt.KeyboardModifier.NoModifier, char))
        self.grid.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
            Qt.KeyboardModifier.NoModifier, "\r"))

    def test_named_loopback_trial_and_safe_retries_stay_in_native_chat(self):
        import main

        text = (
            "Kör det lokala tvåminutersprovet på DAGoblin TESTNET via loopback-nätverket "
            "med en Desktop-nod, fyra GG-CLI-noder och cirka 20 % CPU och GPU."
        )
        self.assertIsNone(main.parse_chat_action_request("kör det bara"))
        self.assertIsNone(main.parse_chat_action_request("Hur startar DAGoblin TESTNET lokalt?"))
        self.assertEqual(main.parse_chat_action_request(
            "Kör DAGoblin TESTNET lokalt och publicera nätverket på en VPS")["risk_class"], "RED")
        for message in (text, "Kör det godkända provet på DAGoblin TESTNET lokalt",
                        "Kör femnodsprovet igen", "klar", "ja"):
            self.type_keys(message)
        self.pump()
        self.assertEqual(self.bridge._pending_mandates, {})
        self.assertEqual(self.messages, [])
        self.assertEqual(b"".join(self.writes).count(b"\r"), 5)
        self.assertEqual(self.calls, [])

    def test_physical_ja_binds_and_starts_exact_flow_with_finite_budget(self):
        run_id = self.submit_flow()
        self.type_keys("ja")
        self.pump(lambda: self.service.status(run_id)["run"]["state"] in {"COMPLETED", "FAILED"})
        status = self.service.status(run_id)
        self.assertEqual(status["run"]["state"], "COMPLETED", self.messages)
        self.assertEqual(sorted(self.calls), ["integrator", "reviewer", "worker", "worker"])
        self.assertLessEqual(status["run"]["calls"], 4)
        self.assertIn(b"\x15", b"".join(self.writes))
        self.assertNotIn(b"\r", b"".join(self.writes))

    def test_operator_submit_requests_same_chat_gate_before_physical_ja(self):
        self.host._flow_operator = SimpleNamespace(client_id="fixture-client", close=lambda: None)
        result = self.host._flow_operator_action("submit", dict(
            request="Review the same approved fixture", request_id="physical-gate",
            jobs=[dict(key="one", prompt="inspect one"), dict(key="two", prompt="inspect two")],
            budget=dict(max_calls=4, max_inflight=2, deadline_s=60)), None)
        self.assertEqual(result["status"], "APPROVAL_REQUIRED")
        self.assertFalse(result["assistant_managed"])
        self.assertEqual(self.calls, [])
        self.pump(lambda: bool(self.bridge._pending_mandates))
        self.type_keys("ja")
        run_id = result["run"]["id"]
        self.pump(lambda: self.service.status(run_id)["run"]["state"] in {"COMPLETED", "FAILED"})
        self.assertEqual(self.service.status(run_id)["run"]["state"], "COMPLETED", self.messages)
        self.assertEqual(sorted(self.calls), ["integrator", "reviewer", "worker", "worker"])

    def test_programmatic_ja_and_terminal_replies_cannot_approve(self):
        run_id = self.submit_flow()
        self.host.writeChatTerminal("ws.tui.gpt", "ja\n")
        self.host.gptTuiTerminalReply("ja\r")
        self.pump()
        self.assertEqual(self.calls, [])
        self.assertTrue(self.service.status(run_id)["approval_required"])
        self.assertEqual(next(iter(self.bridge._pending_mandates.values()))["status"], "WAITING_APPROVAL")

    def test_operator_status_retains_failed_capture_without_requesting_again(self):
        attempts = []

        def failed_capture(run_id):
            attempts.append(run_id)
            raise RuntimeError("synthetic private error detail")

        self.host._flow_ui.approval_handler = failed_capture
        self.host._flow_operator = SimpleNamespace(client_id="fixture-client", close=lambda: None)
        result = self.host._flow_operator_action("submit", dict(
            request="Capture failure fixture", request_id="failed-gate",
            jobs=[dict(key="one", prompt="inspect one")],
            budget=dict(max_calls=4, max_inflight=2, deadline_s=60)), None)
        run_id = result["run"]["id"]
        self.pump(lambda: bool(attempts))
        for _ in range(2):
            status = self.host._flow_operator_action("status", dict(run_id=run_id), None)
            self.assertEqual(status["approval_route"], "CAPTURE_FAILED")
            self.assertEqual(status["status"], "APPROVAL_ROUTE_CAPTURE_FAILED")
            self.assertNotIn("synthetic private error detail", str(status))
        self.assertEqual(attempts, [run_id])
        self.assertEqual(self.calls, [])
        self.assertEqual(self.bridge._pending_mandates, {})

    def test_physical_nej_rejects_without_model_calls(self):
        run_id = self.submit_flow()
        self.type_keys("nej")
        self.pump(lambda: self.service.status(run_id)["run"]["state"] == "CANCELLED")
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
