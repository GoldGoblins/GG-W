"""Isolated CMD screen, Unicode, redraw and real WorkObject consumer regressions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))


class ChatTerminalFrameTests(unittest.TestCase):
    def run_probe(self, scenario):
        from backend.platform_process import run_bounded
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory(prefix="gg-cmd-frame-") as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                env = {"GG_CMD_TEST_ROOT": str(budget.path),
                       "GG_DESKTOP_STATE_ROOT": str(budget.path / "state"),
                       "GG_DESKTOP_DATA_ROOT": str(budget.path / "data"),
                       "GG_USER_CODEX_HOME": str(budget.path / "codex"),
                       "TEMP": str(budget.path), "TMP": str(budget.path),
                       "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                       "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
                       "PYTHONUTF8": "1"}
                code, out, err, reason = run_bounded(
                    [sys.executable, "-X", "utf8", "-B", str(Path(__file__).resolve()), scenario],
                    cwd=PROJECT, env=env, timeout=35, max_output_bytes=24 * 1024)
                detail = (out + b"\n" + err).decode("utf-8", "replace")
                self.assertEqual(reason, "NONE", detail)
                self.assertEqual(code, 0, detail)
                self.assertIn("CMD_FRAME_PASS " + scenario, detail)
                budget.check_budget()

    def test_split_utf8_redraw_bounded_scrollback_and_close_generation(self):
        self.run_probe("screen")

    def test_real_qml_replaces_frames_preserves_selection_and_legacy_fallback(self):
        self.run_probe("qml")

    @unittest.skipUnless(os.name == "nt", "Installed Windows ConPTY")
    def test_real_powershell_redraw_keeps_one_unicode_json_result(self):
        self.run_probe("conpty")


def probe(scenario):
    import codecs
    import time
    from unittest.mock import Mock, patch
    from PySide6.QtCore import QObject, QTimer, Signal, Slot, QUrl
    from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression, qmlContext
    from PySide6.QtWidgets import QApplication
    from backend import chat_surface_host as source
    from backend.mini_vt import MiniVt

    scratch = Path(os.environ["GG_CMD_TEST_ROOT"])
    app = QApplication([])
    frames, deltas = [], []

    class TerminalHost(QObject):
        """Real terminal methods, without starting unrelated app services."""
        chatTerminalOutput = Signal(str, str)
        chatTerminalFrame = Signal(str, str)
        chatTerminalExit = Signal(str, int)
        startChatTerminal = source.ChatSurfaceHost.startChatTerminal
        chatTerminalSnapshot = source.ChatSurfaceHost.chatTerminalSnapshot
        writeChatTerminal = source.ChatSurfaceHost.writeChatTerminal
        _write_chat_terminal = source.ChatSurfaceHost._write_chat_terminal
        _watch_pty = source.ChatSurfaceHost._watch_pty
        _feed_chat_terminal = source.ChatSurfaceHost._feed_chat_terminal
        _emit_chat_terminal_frame = source.ChatSurfaceHost._emit_chat_terminal_frame
        _flush_pty_write = source.ChatSurfaceHost._flush_pty_write
        _pty_readable = source.ChatSurfaceHost._pty_readable
        _drain_pty = source.ChatSurfaceHost._drain_pty
        _read = source.ChatSurfaceHost._read
        _close = source.ChatSurfaceHost._close
        def __init__(self):
            super().__init__()
            self._sessions = {}
            self._tui_input_lines = {}
            self._startup_chat_restoring = False
            self.chatTerminalFrame.connect(lambda identity, text: frames.append((identity, text)))
            self.chatTerminalOutput.connect(lambda identity, text: deltas.append((identity, text)))
        def shutdown(self):
            for identity in list(self._sessions):
                self._close(identity)

    host = TerminalHost()
    periodic = QTimer()
    checks = []
    # Parent owns the real disk budget. Independently check that same owned
    # tree periodically in the child without creating another scratch root.
    def checkpoint():
        total = sum(p.stat().st_size for p in scratch.rglob("*") if p.is_file())
        assert total <= 512 * 1024**2
        import shutil
        assert shutil.disk_usage(scratch).free >= 10 * 1024**3
        checks.append(total)
    periodic.setInterval(200)
    periodic.timeout.connect(checkpoint)
    periodic.start()

    def pump(seconds=.03):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(.001)

    def wait_for(condition, seconds=15):
        until = time.monotonic() + seconds
        while not condition() and time.monotonic() < until:
            pump(.01)
        assert condition(), "CMD did not reach the expected state"

    def make_session(identity="fixture"):
        frame = QTimer(host)
        frame.setSingleShot(True)
        frame.setInterval(source._CHAT_TERMINAL_FRAME_MS)
        owner = {"screen": MiniVt(36, 72),
                 "decoder": codecs.getincrementaldecoder("utf-8")("replace"),
                 "frame_timer": frame, "frame_dirty": False, "last_frame": "",
                 "proc": Mock(), "master": Mock(), "write_queue": bytearray()}
        owner["proc"].poll.return_value = 0
        frame.timeout.connect(lambda: host._emit_chat_terminal_frame(identity, owner))
        host._sessions[identity] = owner
        return owner

    engine = None
    window = None
    try:
        if scenario == "screen":
            owner = make_session()
            original = 'PS> python JSON åäö 東京 😀'
            raw = ("\x1b]0;title-noise\x07" + original).encode("utf-8")
            # Every UTF-8 byte boundary and split OSC are exercised, with no
            # event loop drain: one pending full-frame delivery for the burst.
            for byte in raw:
                host._feed_chat_terminal("fixture", owner, bytes([byte]))
            assert not frames
            for _ in range(80):
                host._feed_chat_terminal("fixture", owner, ("\r\x1b[2K" + original).encode())
            pump(.08)
            assert len(frames) == 1, len(frames)
            assert frames[-1][1] == original, repr(frames[-1][1])
            assert "�" not in "".join(value for _, value in deltas)
            assert sum(value.count(original) for _, value in deltas) == 80
            # Existing delta consumers continue to receive incremental text;
            # snapshots carry one rendered command, never a concatenation.
            assert "title-noise" not in frames[-1][1] and "\x1b" not in frames[-1][1]
            host._feed_chat_terminal("fixture", owner, b"\x1b[6n" * 100)
            assert owner["screen"].out == []
            host._feed_chat_terminal("fixture", owner, b"\r\n" + b"history-line\r\n" * 2300)
            pump(.08)
            assert len(owner["screen"].history) == MiniVt.HISTORY_LIMIT
            assert len(frames[-1][1].splitlines()) <= MiniVt.HISTORY_LIMIT + 36
            assert len(frames[-1][1]) < (MiniVt.HISTORY_LIMIT + 36) * 73
            host._feed_chat_terminal("fixture", owner, b"FINAL-BEFORE-CLOSE")
            host._close("fixture")
            assert frames[-1][1].endswith("FINAL-BEFORE-CLOSE")
            old_count = len(frames)
            newer = make_session()
            host._feed_chat_terminal("fixture", newer, b"NEW-OWNER")
            host._emit_chat_terminal_frame("fixture", owner)
            assert len(frames) == old_count
            pump(.08)
            assert frames[-1][1] == "NEW-OWNER"
            host._feed_chat_terminal("fixture", newer, b"-SHUTDOWN")
            host.shutdown()
            assert frames[-1][1] == "NEW-OWNER-SHUTDOWN"
            count = len(frames)
            pump(.1)
            assert len(frames) == count and not host._sessions
            eof_owner = make_session("eof")
            eof_owner["proc"].returncode = 0
            final_bytes = "EOF åäö".encode()
            # The ordinary real read/EOF path flushes its last pending frame
            # before releasing the exact session, even before the 50ms pulse.
            with patch.object(source, "_read_pty", side_effect=[final_bytes, OSError("owned EOF")]):
                assert not host._read("eof")
            assert frames[-1] == ("eof", "EOF åäö") and "eof" not in host._sessions
            raced = make_session("race")
            replacement = []
            def replace_from_legacy_delta(identity, text):
                if identity == "race" and text == "OLD-EOF":
                    host._close("race")
                    replacement.append(make_session("race"))
                    host._feed_chat_terminal("race", replacement[0], b"REOPENED")
            def reentrant_close(identity, text):
                if identity == "race" and text == "OLD-EOF":
                    host._close("race")
            host.chatTerminalOutput.connect(replace_from_legacy_delta)
            host.chatTerminalFrame.connect(reentrant_close)
            with patch.object(source, "_read_pty", side_effect=[b"OLD-EOF", OSError("old owned EOF")]):
                assert not host._read("race")
            assert host._sessions["race"] is replacement[0]
            assert host.chatTerminalSnapshot("race") == "REOPENED"
            assert raced.get("closing") and not replacement[0].get("closing")
            exited = make_session("exit-race")
            exited["proc"].returncode = 0
            exit_replacement = []
            def reopen_from_exit(identity, code):
                if identity == "exit-race":
                    host._close(identity)
                    exit_replacement.append(make_session(identity))
                    host._feed_chat_terminal(identity, exit_replacement[0], b"REOPENED-AFTER-EXIT")
            host.chatTerminalExit.connect(reopen_from_exit)
            with patch.object(source, "_read_pty", side_effect=[b"EXIT-TAIL", OSError("old exit EOF")]):
                assert not host._read("exit-race")
            assert host._sessions["exit-race"] is exit_replacement[0]
            assert host.chatTerminalSnapshot("exit-race") == "REOPENED-AFTER-EXIT"
        elif scenario == "qml":
            class LegacyHost(QObject):
                chatTerminalOutput = Signal(str, str)
                @Slot(str, result=bool)
                def startChatTerminal(self, identity): return True
            class FrameHost(LegacyHost):
                chatTerminalFrame = Signal(str, str)
                @Slot(str, result=str)
                def chatTerminalSnapshot(self, identity): return "saved åäö\n"
            legacy, modern = LegacyHost(), FrameHost()
            engine = QQmlApplicationEngine()
            warnings = []
            engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
            engine.rootContext().setContextProperty("fixtureHost", modern)
            qml = '''import QtQuick
import QtQuick.Controls
import COMPONENTS
ApplicationWindow {
    width: 800; height: 600; visible: true
    property var surfaceHost: fixtureHost
    WorkObject {
        objectName: "testTerminal"; anchors.fill: parent
        objectType: "TERMINAL"; terminalId: "fixture"
        provenanceClass: "LOCAL_RUNTIME"; fillHost: true
    }
}'''.replace("COMPONENTS", json.dumps((PROJECT / "qml/components").as_uri()))
            engine.loadData(qml.encode(), QUrl.fromLocalFile(str(scratch / "fixture.qml")))
            assert engine.rootObjects(), warnings
            window = engine.rootObjects()[0]
            pane = window.findChild(QObject, "testTerminal")
            output = pane.findChild(QObject, "terminalOutput")
            pump()
            assert pane.property("terminalFrames") and output.property("text") == "saved åäö\n"
            modern.chatTerminalOutput.emit("fixture", "DELTA-MUST-NOT-APPEND")
            assert output.property("text") == "saved åäö\n"
            expression = QQmlExpression(qmlContext(output), output, "select(0, 5)")
            expression.evaluate()
            assert not expression.hasError(), expression.error().toString()
            modern.chatTerminalFrame.emit("fixture", "saved åäö\nnext line\n")
            assert output.property("text") == "saved åäö\nnext line\n"
            assert output.property("selectedText") == "saved"
            modern.chatTerminalFrame.emit("other", "WRONG-IDENTITY")
            assert "WRONG" not in output.property("text")
            modern.chatTerminalFrame.emit("fixture", "REPLACED åäö")
            assert output.property("text") == "REPLACED åäö"
            assert output.property("readOnly") and output.property("selectByMouse")
            font = output.property("font")
            assert font.pixelSize() == 12
            command = pane.findChild(QObject, "terminalCommandInput")
            command.setProperty("text", "unsubmitted åäö")
            modern.chatTerminalFrame.emit("fixture", "REPLACED åäö\nMORE")
            assert command.property("text") == "unsubmitted åäö"
            window.setProperty("surfaceHost", legacy)
            pump()
            assert not pane.property("terminalFrames")
            before = output.property("text")
            legacy.chatTerminalOutput.emit("fixture", "\nLEGACY åäö")
            assert output.property("text") == before + "\nLEGACY åäö"
            assert not warnings, warnings
        elif scenario == "conpty":
            original_launch = source._terminal_process
            observed = bytearray()
            original_read = source._read_pty
            def launch(argv, master, slave, env, cols=72, rows=36):
                # PSReadLine history and all incidental child files belong to
                # this test, never the operator's ordinary shell profile.
                env = dict(env)
                for key, folder in (("APPDATA", "appdata"), ("LOCALAPPDATA", "local"),
                                    ("USERPROFILE", "profile"), ("HOME", "profile")):
                    directory = scratch / folder
                    directory.mkdir(exist_ok=True)
                    env[key] = str(directory)
                return original_launch(argv, master, slave, env, cols, rows)
            def read(master, size):
                raw = original_read(master, size)
                observed.extend(raw[:max(0, 65536 - len(observed))])
                return raw
            child = scratch / "json_probe.py"
            child.write_text("import json\nprint(json.dumps({'probe':'åäö 東京 😀'}, ensure_ascii=False), flush=True)\n", encoding="utf-8")
            with patch.object(source, "_terminal_process", side_effect=launch), \
                 patch.object(source, "_read_pty", side_effect=read):
                assert host.startChatTerminal("actual-cmd")
                process = host._sessions["actual-cmd"]["proc"]
                wait_for(lambda: "PS " in host.chatTerminalSnapshot("actual-cmd"))
                command = "& '" + sys.executable.replace("'", "''") + "' -X utf8 -B '" + str(child).replace("'", "''") + "'"
                # Real interactive PSReadLine emits cursor operations while
                # its editable line grows, including automatic line wrapping.
                for offset in range(0, len(command), 7):
                    assert host.writeChatTerminal("actual-cmd", command[offset:offset + 7])
                    pump(.004)
                assert host.writeChatTerminal("actual-cmd", "\n")
                expected = '{"probe": "åäö 東京 😀"}'
                wait_for(lambda: expected in host.chatTerminalSnapshot("actual-cmd"))
                wait_for(lambda: frames and expected in frames[-1][1])
                shown = frames[-1][1]
                assert shown.count(expected) == 1, repr(shown)
                assert "�" not in shown and "\x1b" not in shown
                assert b"\x1b[" in observed, "ConPTY redraw control sequence was not observed"
                assert deltas and sum(len(value) for _, value in deltas) > 0
                assert len(frames) < len(deltas), (len(frames), len(deltas))
                owner = host._sessions["actual-cmd"]
                host._feed_chat_terminal("actual-cmd", owner, b"\r\nFINAL-CLOSE")
                host.shutdown()
                assert frames[-1][1].endswith("FINAL-CLOSE")
                count = len(frames)
                pump(.1)
                assert not host._sessions and process.poll() is not None
                assert len(frames) == count
        else:
            raise AssertionError("Unknown scenario")
        checkpoint()
        print("CMD_FRAME_PASS", scenario, "checks=" + str(len(checks)),
              "max_artifact_bytes=" + str(max(checks, default=0)))
    finally:
        periodic.stop()
        host.shutdown()
        if window is not None:
            window.close()
        if engine is not None:
            engine.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in {"screen", "qml", "conpty"}:
        probe(sys.argv[1])
    else:
        unittest.main()
