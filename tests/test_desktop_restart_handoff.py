"""Bounded restart handoff; owned fixtures only, never the real desktop."""
from __future__ import annotations

from dataclasses import replace
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import desktop_restart_handoff as restart
from backend.test_artifact_budget import ArtifactBudget


class RestartHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gg-restart-handoff-")
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.workspace = self.budget.path
        (self.workspace / "startup.py").write_text("pass\n", encoding="utf-8")
        (self.workspace / "run-gg-ai-desktop.cmd").write_text("@echo off\n", encoding="utf-8")
        self.root_patch = patch.object(restart, "PROJECT", self.workspace)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.plan = restart.RestartPlan(1234, 9876, sys.executable, str(self.workspace), 1)
        self.launched = []
        self.owner = self.Owner(self.plan)
        self.locks = []

    class Owner:
        def __init__(self, plan):
            self.plan, self.alive, self.closed = plan, True, False
            self.workspace = Path(plan.workspace)
            self.wait_results = [False, True]
            self.wait_calls = []

        def identity(self):
            return self.plan.started_filetime, self.plan.executable

        def prove_workspace(self, workspace):
            if workspace != self.workspace:
                raise restart.HandoffError("DESKTOP_WORKSPACE_MISMATCH")

        def wait(self, seconds):
            self.wait_calls.append(seconds)
            exited = self.wait_results.pop(0)
            if exited:
                self.alive = False
            return exited

        def close(self):
            self.closed = True

    def lock(self, plan):
        class Lock:
            closed = False
            def close(_self):
                _self.closed = True
        value = Lock()
        self.locks.append(value)
        return value

    def launch(self, workspace):
        self.assertFalse(self.owner.alive, "launch must wait for original owner exit")
        self.launched.append(workspace)

    def run_plan(self, plan=None, **kwargs):
        return restart.handoff(plan or self.plan, owner_factory=lambda _pid: self.owner,
            mutex_factory=self.lock, launch=self.launch, **kwargs)

    def test_waits_for_exact_owner_then_launches_once_and_closes_handles(self):
        result = self.run_plan()
        self.assertEqual(result, dict(status="LAUNCHED", launched=True))
        self.assertEqual(self.launched, [self.workspace])
        self.assertEqual(self.owner.wait_calls[0], 0)
        self.assertGreater(self.owner.wait_calls[1], 0)
        self.assertTrue(self.owner.closed)
        self.assertTrue(self.locks[0].closed)

    def test_wrong_starttime_executable_and_workspace_never_launch(self):
        for change in (dict(started_filetime=9877), dict(executable=str(self.workspace / "python.exe")),
                       dict(workspace=str(self.workspace / "other"))):
            with self.subTest(change=change), self.assertRaises((restart.HandoffError, OSError)):
                self.run_plan(replace(self.plan, **change))
        self.assertEqual(self.launched, [])

    def test_wrong_pid_never_falls_back_to_another_process(self):
        def unavailable(pid):
            self.assertEqual(pid, self.plan.pid)
            raise restart.HandoffError("DESKTOP_OWNER_UNAVAILABLE")
        with self.assertRaisesRegex(restart.HandoffError, "OWNER_UNAVAILABLE"):
            restart.handoff(self.plan, owner_factory=unavailable, launch=self.launch)
        self.assertEqual(self.launched, [])

    def test_timeout_never_closes_owner_or_launches(self):
        self.owner.wait_results = [False, False]
        self.assertEqual(self.run_plan(), dict(status="WAIT_TIMEOUT", launched=False))
        self.assertTrue(self.owner.alive)
        self.assertTrue(self.owner.closed, "only the query handle is closed")
        self.assertEqual(self.launched, [])

    def test_exited_before_arming_and_duplicate_waiter_fail_closed(self):
        self.owner.wait_results = [True]
        with self.assertRaisesRegex(restart.HandoffError, "ALREADY_EXITED"):
            self.run_plan()
        self.assertEqual(self.launched, [])
        def duplicate(_plan):
            raise restart.HandoffError("HANDOFF_ALREADY_ACTIVE")
        with self.assertRaisesRegex(restart.HandoffError, "ALREADY_ACTIVE"):
            restart.handoff(self.plan, owner_factory=lambda _pid: self.owner, mutex_factory=duplicate,
                launch=self.launch)
        self.assertEqual(self.launched, [])

    def test_finite_wait_and_ready_failure_never_launch(self):
        for limit in (0, -1, 121, float("inf"), float("nan")):
            with self.subTest(limit=limit), self.assertRaises(restart.HandoffError):
                self.run_plan(replace(self.plan, wait_seconds=limit))
        def not_confirmed():
            raise restart.HandoffError("HANDOFF_NOT_CONFIRMED")
        with self.assertRaisesRegex(restart.HandoffError, "NOT_CONFIRMED"):
            self.run_plan(on_ready=not_confirmed)
        self.assertEqual(self.launched, [])

    def test_helper_environment_never_inherits_flow_or_authority_values(self):
        with patch.dict(os.environ, GG_FLOW_CLIENT="private-fixture", GG_FLOW_ENDPOINT="private-fixture",
                        OPENAI_API_KEY="private-fixture", GG_TASK_SCOPED_AUTHORIZATION="private-fixture"):
            environment = restart._environment(self.workspace)
        self.assertFalse(any("private-fixture" in value for value in environment.values()))
        self.assertEqual(environment["GG_APP_ROOT"], str(self.workspace))

    @unittest.skipUnless(os.name == "nt", "native Windows hidden helper flags")
    def test_arm_validates_then_starts_only_hidden_clean_waiter(self):
        worker = SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO())
        with patch.object(restart, "WindowsOwner", return_value=self.owner), \
             patch.object(restart.subprocess, "Popen", return_value=worker) as spawn, \
             patch.object(restart, "_line_with_timeout", return_value='{"status":"READY_TO_WAIT"}\n'):
            result = restart.arm(self.plan)
        self.assertEqual(result["status"], "ARMED")
        args, kwargs = spawn.call_args
        self.assertIn("backend.desktop_restart_handoff", args[0])
        self.assertIn("_wait", args[0])
        self.assertNotIn("startup.py", args[0], "arming must not start the app before exit")
        self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)
        self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_BREAKAWAY_FROM_JOB)
        self.assertFalse(any(name.startswith("GG_FLOW_") for name in kwargs["env"]))
        self.assertTrue(worker.stdin.closed)
        self.assertTrue(worker.stdout.closed)

    @unittest.skipUnless(os.name == "nt", "native Windows anonymous pipe and mutex")
    def test_native_ready_pipe_is_bounded_and_duplicate_mutex_is_rejected(self):
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb", buffering=0) as reader, os.fdopen(write_fd, "wb", buffering=0) as writer:
            writer.write(b'{"status":"READY_TO_WAIT"}\r\n')
            self.assertIn("READY_TO_WAIT", restart._line_with_timeout(reader, .5))
            with self.assertRaisesRegex(restart.HandoffError, "READY_TIMEOUT"):
                restart._line_with_timeout(reader, .03)
        first = restart._OneShot(self.plan)
        try:
            with self.assertRaisesRegex(restart.HandoffError, "ALREADY_ACTIVE"):
                restart._OneShot(self.plan)
        finally:
            first.close()

    @unittest.skipUnless(os.name == "nt", "native Windows process identity and wait")
    def test_real_owned_process_handle_waits_for_normal_exit_without_launching_desktop(self):
        script = self.workspace / "startup.py"
        script.write_text("import time\ntime.sleep(.5)\n", encoding="utf-8")
        child = subprocess.Popen([sys.executable, "-B", str(script)], cwd=self.workspace,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            owner = restart.WindowsOwner(child.pid)
            try:
                started, executable = owner.identity()
            finally:
                owner.close()
            calls = []
            def observed_launch(workspace):
                self.assertIsNotNone(child.poll())
                calls.append(workspace)
            plan = restart.RestartPlan(child.pid, started, executable, str(self.workspace), 3)
            result = restart.handoff(plan, launch=observed_launch)
            self.assertTrue(result["launched"])
            self.assertEqual(calls, [self.workspace])
        finally:
            # The owned fixture always exits on its own; no desktop/process
            # termination is used by this test or the handoff implementation.
            child.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
