#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend import desktop_operator as op
from backend.test_artifact_budget import ArtifactBudget


class DesktopOperatorTests(unittest.TestCase):
    def setUp(self) -> None:
        resources = ExitStack()
        self.addCleanup(resources.close)
        scratch = resources.enter_context(tempfile.TemporaryDirectory(
            prefix="gg-desk-op-",
            dir=None if os.name == "nt" else Path("/run/user") / str(os.getuid()),
        ))
        budget = resources.enter_context(ArtifactBudget(Path(scratch)))
        resources.enter_context(patch.object(op, "ROOT", budget.path))

    def test_click_named_is_yellow(self) -> None:
        cmd = op.make_command("CLICK", name="workspaceSpawnInstanceButton")
        self.assertEqual(cmd["risk_class"], "YELLOW")
        self.assertTrue(cmd["visible_cursor"])
        self.assertEqual(cmd["button"], "left")
        seen = op.make_command("CLICK", text="WEB")
        self.assertEqual(seen["text"], "WEB")
        self.assertEqual(seen["name"], "")

    def test_move_and_snapshot_are_green(self) -> None:
        self.assertEqual(op.make_command("MOVE", x=10, y=20)["risk_class"], "GREEN")
        self.assertEqual(op.make_command("SNAPSHOT")["risk_class"], "GREEN")
        self.assertEqual(op.make_command("FIND", text="workspace")["risk_class"], "GREEN")

    def test_key_and_type(self) -> None:
        self.assertEqual(op.make_command("KEY", text="Enter")["action"], "KEY")
        typed = op.make_command("TYPE", text="hello", name="workspaceWebAddress")
        self.assertEqual(typed["text"], "hello")
        with self.assertRaises(op.DesktopOperatorError):
            op.make_command("KEY", text="Click")

    def test_roundtrip(self) -> None:
        cmd = op.make_command("MOVE", name="deskAgentCursor")
        op.ensure_root()
        (op.ROOT / op.COMMAND_NAME).write_text(json.dumps(cmd), encoding="utf-8")
        taken = op.take_command()
        self.assertIsNotNone(taken)
        assert taken is not None
        result = op.make_result(taken, ok=True, reason_code="MOVED", x=4, y=8)
        self.assertTrue(result["visible_cursor"])
        op.write_result(result)
        stored = json.loads((op.ROOT / op.RESULT_NAME).read_text(encoding="utf-8"))
        self.assertEqual(stored["reason_code"], "MOVED")

    def test_snapshot_with_no_new_capture_does_not_attach_the_previous_one(self) -> None:
        view = op.ROOT / op.VIEW_NAME
        view.write_bytes(b"previous capture")
        command = op.make_command("SNAPSHOT", visual=True)
        with patch("backend.sensitive_ui_guard.active", return_value=False):
            observed = op.make_result(command, ok=True, reason_code="OBSERVED")
            view.write_bytes(b"fresh capture")
            captured = op.make_result(command, ok=True, reason_code="SNAPSHOT", image=str(view))
        self.assertEqual(observed["image"], "")
        self.assertEqual(captured["image"], str(view))

    def test_semantic_find_and_failed_input_do_not_attach_previous_capture(self) -> None:
        view = op.ROOT / op.VIEW_NAME
        view.write_bytes(b"previous capture")
        with patch("backend.sensitive_ui_guard.active", return_value=False):
            found = op.make_result(op.make_command("FIND", text="settings"),
                                   ok=True, reason_code="FOUND")
            failed = op.make_result(op.make_command("CLICK", name="settings"),
                                    ok=False, reason_code="DESKTOP_COMMAND_FAILED")
        self.assertEqual(found["image"], "")
        self.assertEqual(failed["image"], "")

    def test_successful_input_does_not_attach_a_previous_capture(self) -> None:
        view = op.ROOT / op.VIEW_NAME
        view.write_bytes(b"previous capture")
        os.utime(view, (1, 1))
        actions = (
            ("CLICK", {"name": "settings"}, "CLICKED"),
            ("KEY", {"text": "Enter"}, "KEY_SENT"),
            ("TYPE", {"text": "hello"}, "TYPED"),
            ("MOVE", {"x": 4, "y": 8}, "MOVED"),
            ("HOVER", {"name": "settings"}, "HOVERED"),
        )
        for action, arguments, reason in actions:
            with self.subTest(action=action):
                command = op.make_command(action, **arguments)
                result = op.make_result(command, ok=True, reason_code=reason)
                self.assertTrue(result["ok"])
                self.assertEqual(result["command_id"], command["command_id"])
                self.assertEqual(result["reason_code"], reason)
                self.assertEqual(result["image"], "")

    def test_watcher_never_sees_incomplete_command(self) -> None:
        command=op.make_command("SNAPSHOT")
        original=op.os.fdopen
        observed=[]
        class WatchedWriter:
            def __init__(self,stream):self.stream=stream
            def __enter__(self):self.stream.__enter__();return self
            def __exit__(self,*args):return self.stream.__exit__(*args)
            def __getattr__(self,name):return getattr(self.stream,name)
            def write(self,data):
                observed.append(op.take_command())
                return self.stream.write(data)
        with patch.object(op.os,'fdopen',side_effect=lambda *args,**kw:WatchedWriter(original(*args,**kw))):
            op._write_exclusive(op.ROOT/op.COMMAND_NAME,op._canonical(command))
        self.assertEqual(observed,[None])
        self.assertEqual(op.take_command(),command)
        self.assertFalse(list(op.ROOT.glob('.*.tmp')))

    def test_atomic_publisher_never_overwrites_competing_command(self) -> None:
        target=op.ROOT/op.COMMAND_NAME
        fsync=op.os.fsync
        def competing_writer(fd):
            fsync(fd)
            target.write_bytes(b'other complete command')
        with patch.object(op.os,'fsync',side_effect=competing_writer):
            with self.assertRaisesRegex(op.DesktopOperatorError,'FILE_EXISTS'):
                op._write_exclusive(target,b'new command')
        self.assertEqual(target.read_bytes(),b'other complete command')
        self.assertFalse(list(op.ROOT.glob('.*.tmp')))


if __name__ == "__main__":
    unittest.main()
