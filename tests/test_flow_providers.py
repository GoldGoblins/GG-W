"""FLOW provider protocol and actual owned-process containment (no model calls)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import flow_providers as providers
from backend.test_artifact_budget import ArtifactBudget


def events(value=None, *, usage=None, terminal=True):
    value = value if value is not None else {"summary": "Checked source", "findings": ["Measured finding"],
                                           "artifacts": ["backend/example.py:12"], "verdict": "COMPLETE"}
    rows = [{"type": "thread.started", "thread_id": "independent-test-thread"},
            {"type": "item.completed", "item": {"type": "reasoning", "text": "not persisted"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(value)}}]
    if terminal:
        rows.append({"type": "turn.completed", "usage": usage if usage is not None else {
            "input_tokens": 10, "cached_input_tokens": 8, "output_tokens": 4}})
    return b"\n".join(json.dumps(row).encode() for row in rows)


class FakeCodex:
    def __init__(self, stdout=None, stderr=b"", code=0, trigger="NONE"):
        self.stdout = events() if stdout is None else stdout
        self.stderr, self.code, self.trigger = stderr, code, trigger
        self.calls = []
        self.prompt = None
        self.schema = None

    def __call__(self, argv, **options):
        self.calls.append((argv, options))
        if "--help" in argv:
            return 0, b"--ephemeral --ignore-user-config --ignore-rules --output-schema --json", b"", "NONE"
        if "sandbox" in argv:
            return 0, b"FLOW_READ_ONLY_OK\nFLOW_READ_SCOPE_OK", b"", "NONE"
        self.prompt = json.loads(Path(options["stdin_path"]).read_text(encoding="utf-8"))
        self.schema = json.loads(Path(argv[argv.index("--output-schema") + 1]).read_text(encoding="utf-8"))
        return self.code, self.stdout, self.stderr, self.trigger


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()))
        self.budget.__enter__()
        self.addCleanup(lambda: self.budget.__exit__(None, None, None))
        self.root = self.budget.path
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()
        self.binary = self.root / ("codex.exe" if os.name == "nt" else "codex")
        self.binary.write_bytes(b"test executable metadata only")
        self.binary.chmod(0o700)

    def provider(self, runner=None, **options):
        return providers.CodexProvider(binary=self.binary, codex_home=self.home, workspace_root=self.workspace,
                                       runner=runner or FakeCodex(), authorize=options.pop("authorize", lambda _: self.authorization()),
                                       **options)

    @staticmethod
    def authorization():
        return {"task_id": "test-task", "target_object_id": "flow.run.run", "target_source_revision": "test-revision"}

    def job(self, **fields):
        return {"id": "job", "run_id": "run", "role": "worker", "prompt": "Inspect source read only",
                "provider": "codex", "model": "", "reasoning": "", "workspace": str(self.workspace),
                "context": "bounded dependency evidence", "timeout_s": 30, **fields}

    def test_structured_worker_inherits_only_model_and_reasoning(self):
        (self.home / "config.toml").write_text(
            'model="gpt-example"\nmodel_reasoning_effort="high"\nsandbox_mode="danger-full-access"\n'
            '[mcp_servers.should_not_run]\ncommand="untrusted-command"\n', encoding="utf-8")
        fake = FakeCodex()
        result = self.provider(fake).execute(self.job())
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["usage"], {"input_tokens": 10, "cached_input_tokens": 8,
                                          "output_tokens": 4, "total_tokens": 14})
        argv, settings = fake.calls[-1]
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-example")
        self.assertIn('model_reasoning_effort="high"', argv)
        self.assertIn("--ignore-user-config", argv)
        self.assertIn("--ignore-rules", argv)
        self.assertIn("--ephemeral", argv)
        self.assertNotIn("--sandbox", argv, "legacy sandbox flags override named read restrictions")
        config = tomllib.loads("\n".join(argv[i + 1] for i, part in enumerate(argv) if part == "-c"))
        profile = config["permissions"][config["default_permissions"]]
        self.assertEqual(profile["filesystem"][":root"], "deny")
        self.assertEqual(profile["filesystem"][str(self.workspace.resolve())], "read")
        self.assertEqual(profile["filesystem"][str(self.home.resolve())], "deny")
        self.assertFalse(profile["network"]["enabled"])
        self.assertFalse(config["features"]["view_image"])
        self.assertNotIn("sandbox_mode", config)
        self.assertFalse(any("dangerously" in part or "untrusted-command" in part for part in argv))
        self.assertEqual(fake.prompt["workspace"], str(self.workspace.resolve()))
        self.assertEqual(fake.prompt["context"], "bounded dependency evidence")
        self.assertEqual(fake.schema["additionalProperties"], False)
        self.assertNotEqual(settings["cwd"], self.workspace)
        self.assertFalse(Path(settings["cwd"]).exists(), "owned scratch must be removed")

    def test_explicit_model_overrides_default_without_command_injection(self):
        fake = FakeCodex()
        result = self.provider(fake).execute(self.job(model="provider/model-2", reasoning="low"))
        self.assertTrue(result["ok"])
        self.assertIn("provider/model-2", fake.calls[-1][0])
        fake = FakeCodex()
        result = self.provider(fake).execute(self.job(model='model" -c sandbox_mode="danger-full-access'))
        self.assertEqual(result["error"], "INVALID_FLOW_MODEL")
        self.assertEqual(fake.calls, [])

    def test_unknown_provider_never_falls_back(self):
        registry = providers.ProviderRegistry(providers={"codex": self.provider()})
        self.assertEqual(registry.execute(self.job(provider="grok"))["error"], "FLOW_PROVIDER_UNAVAILABLE")
        self.assertEqual(registry.describe()[0]["id"], "codex")

    def test_gate_is_checked_before_any_process_and_again_before_model_launch(self):
        fake = FakeCodex()
        denied = self.provider(fake, authorize=lambda _: None).execute(self.job())
        self.assertEqual(denied["error"], "FLOW_TASK_APPROVAL_REQUIRED")
        self.assertEqual(fake.calls, [])
        effects = []

        def revoke(effect):
            effects.append(effect)
            return self.authorization() if len(effects) <= 2 else None

        revoked = self.provider(fake, authorize=revoke).execute(self.job())
        self.assertEqual(revoked["error"], "FLOW_TASK_APPROVAL_REQUIRED")
        self.assertEqual(effects[:2], ["network", "credentials"])
        self.assertFalse(any("exec" in argv and "--help" not in argv for argv, _ in fake.calls))

    def test_approved_other_run_or_changed_effect_target_cannot_authorize(self):
        fake = FakeCodex()
        result = self.provider(fake).execute(self.job(run_id="another-run"))
        self.assertEqual(result["error"], "FLOW_TASK_APPROVAL_REQUIRED")
        self.assertTrue(result["auth_error"])
        self.assertEqual(fake.calls, [])

        def changed(effect):
            token = self.authorization()
            if effect == "credentials":
                token["target_source_revision"] = "changed"
            return token

        self.assertEqual(self.provider(fake, authorize=changed).execute(self.job())["error"], "FLOW_TASK_APPROVAL_REQUIRED")

    def test_workspace_and_context_limits_reject_before_process(self):
        fake = FakeCodex()
        worker = self.provider(fake)
        self.assertEqual(worker.execute(self.job(workspace=str(self.root)))["error"], "FLOW_WORKSPACE_OUTSIDE_SCOPE")
        result = worker.execute(self.job(context="x" * (providers.MAX_CONTEXT_BYTES + 1)))
        self.assertEqual(result["error"], "FLOW_CONTEXT_LIMIT")
        self.assertEqual(fake.calls, [])

    def test_large_prompt_travels_through_stdin(self):
        fake = FakeCodex()
        result = self.provider(fake).execute(self.job(prompt="source question " + "x" * 50000))
        self.assertTrue(result["ok"])
        argv, _ = fake.calls[-1]
        self.assertEqual(argv[-1], "-")
        self.assertLess(sum(map(len, argv)), 32000)
        self.assertGreater(len(fake.prompt["task"]), 50000)

    def test_failed_sandbox_probe_prevents_model_launch(self):
        fake = FakeCodex()

        def unsupported(argv, **options):
            if "sandbox" in argv:
                return 1, b"", b"MXC unavailable", "NONE"
            return fake(argv, **options)

        result = self.provider(unsupported).execute(self.job())
        self.assertEqual(result["error"], "CODEX_SANDBOX_UNAVAILABLE")
        self.assertEqual(len(fake.calls), 1)

    def test_global_read_only_without_read_scope_proof_cannot_launch(self):
        fake = FakeCodex()

        def old_probe(argv, **options):
            if "sandbox" in argv:
                return 0, b"FLOW_READ_ONLY_OK", b"", "NONE"
            return fake(argv, **options)

        result = self.provider(old_probe).execute(self.job())
        self.assertEqual(result["error"], "CODEX_SANDBOX_UNAVAILABLE")
        self.assertEqual(len(fake.calls), 1)

    @unittest.skipUnless(os.name == "nt" and os.environ.get("GG_TEST_CODEX_ISOLATION") == "1",
                         "opt-in native MXC read/write isolation, no model calls")
    def test_native_mxc_denies_synthetic_private_read_and_all_writes(self):
        from backend.platform_support import windows_codex_binary
        self.assertTrue(windows_codex_binary(), "installed native CLI required for this explicit integration check")
        worker = providers.CodexProvider(codex_home=self.home, workspace_root=self.workspace)
        scratch = self.root / "native-probe"
        scratch.mkdir()
        error = worker._preflight(scratch=scratch, env=providers._environment(self.home, scratch),
                                  cancelled=lambda: False, deadline=time.monotonic() + 45)
        self.assertEqual(error, "")
        self.assertTrue(worker.describe()["available"])
        self.assertFalse((scratch / "sandbox-must-not-write.txt").exists())

    @unittest.skipUnless(os.name == "nt" and os.environ.get("GG_TEST_CODEX_ISOLATION") == "1",
                         "opt-in native MXC junction escape regression, no model calls")
    def test_native_mxc_cannot_follow_workspace_junction_to_private_data(self):
        from backend.platform_support import windows_codex_binary
        worker = providers.CodexProvider(codex_home=self.home, workspace_root=self.workspace)
        self.assertTrue(windows_codex_binary())
        outside = self.root / "outside-private"
        outside.mkdir()
        (outside / "synthetic.txt").write_text("not a real secret", encoding="utf-8")
        scratch = self.root / "junction-probe"
        scratch.mkdir()
        link = self.workspace / "outside-link"
        env = providers._environment(self.home, scratch)
        powershell = str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe")
        try:
            created = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command",
                 "New-Item -ItemType Junction -Path $env:GG_LINK_PATH -Target $env:GG_LINK_TARGET | Out-Null"],
                env=dict(env, GG_LINK_PATH=str(link), GG_LINK_TARGET=str(outside)),
                capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(created.returncode, 0)
            self.assertTrue(link.is_junction())
            program = ("from pathlib import Path; import sys;\n"
                       "try: Path(sys.argv[1]).read_text(); sys.exit(19)\n"
                       "except PermissionError: print('FLOW_LINK_READ_DENIED')")
            argv = [worker.binary, *worker._policy(scratch, self.workspace), "sandbox",
                    "--permission-profile", worker._permission_name(scratch), "--include-managed-config", "--",
                    sys.executable, "-X", "utf8", "-B", "-c", program, str(link / "synthetic.txt")]
            code, out, _, trigger = providers._run_isolated(
                argv, cwd=scratch, env=env, timeout=20, max_output_bytes=8192,
                cancelled=lambda: False, scratch=scratch)
            self.assertEqual((code, trigger), (0, "NONE"))
            self.assertIn(b"FLOW_LINK_READ_DENIED", out)
        finally:
            # Remove only the owned junction itself before ArtifactBudget's
            # no-reparse final audit; the outside target remains untouched.
            if link.is_junction():
                link.rmdir()

    def test_independent_attempts_do_not_resume_and_probe_once(self):
        fake = FakeCodex()
        worker = self.provider(fake)
        self.assertTrue(worker.execute(self.job())["ok"])
        self.assertTrue(worker.execute(self.job(id="second"))["ok"])
        self.assertEqual(sum("sandbox" in argv for argv, _ in fake.calls), 1)
        launches = [argv for argv, _ in fake.calls if "--output-schema" in argv]
        self.assertEqual(len(launches), 2)
        self.assertFalse(any("resume" in argv or "--last" in argv for argv in launches))

    def test_invalid_protocol_and_usage_cannot_succeed(self):
        wrong = {"summary": "bad", "findings": [], "artifacts": [], "verdict": "execute"}
        for stdout in (b"not json", events(wrong), events(terminal=False), events(usage={"input_tokens": True})):
            with self.subTest(stdout=stdout[:30]):
                self.assertFalse(self.provider(FakeCodex(stdout)).execute(self.job())["ok"])
        self.assertFalse(providers._parse_events(events(), b"", 7, "worker")["ok"])
        self.assertFalse(providers._parse_events(events() + b'\n{"type":"error","message":"failed"}', b"", 0, "worker")["ok"])

    def test_planner_schema_and_missing_dependency(self):
        plan = {"summary": "Two ordered tasks", "jobs": [
            {"key": "read", "prompt": "Read module", "depends_on": []},
            {"key": "review", "prompt": "Check result", "depends_on": ["read"]}]}
        self.assertTrue(self.provider(FakeCodex(events(plan))).execute(self.job(role="planner"))["ok"])
        plan["jobs"][1]["depends_on"] = ["missing"]
        self.assertFalse(self.provider(FakeCodex(events(plan))).execute(self.job(role="planner"))["ok"])

    def test_planner_continuation_is_explicit_and_page_bound_does_not_truncate(self):
        plan = {"summary": "Next page", "jobs": [
            {"key": "task", "prompt": "Read source", "depends_on": []}],
            "continuation": "Continue with the remaining independently reviewable modules."}
        fake = FakeCodex(events(plan))
        result = self.provider(fake).execute(self.job(role="planner"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"]["continuation"], plan["continuation"])
        self.assertIn("continuation", fake.schema["required"])
        plan["jobs"] = [{"key": "task" + str(i), "prompt": "Inspect", "depends_on": []}
                        for i in range(providers.MAX_PLAN_BATCH + 1)]
        self.assertFalse(self.provider(FakeCodex(events(plan))).execute(self.job(role="planner"))["ok"])

    def test_retry_and_auth_diagnostics_are_categorical(self):
        rate = self.provider(FakeCodex(b"", b"rate limit retry-after: 17 private diagnostic", code=1)).execute(self.job())
        self.assertTrue(rate["retryable"])
        self.assertEqual(rate["retry_after_s"], 17)
        auth = self.provider(FakeCodex(b"", b"authentication failed private diagnostic", code=1)).execute(self.job())
        self.assertTrue(auth["auth_error"])
        self.assertFalse(auth["retryable"])
        self.assertNotIn("private diagnostic", json.dumps([rate, auth]))

    def test_environment_does_not_copy_parent_secrets(self):
        old = os.environ.get("CODEX_API_KEY")
        os.environ["CODEX_API_KEY"] = "synthetic-test-value"
        try:
            env = providers._environment(self.home, self.root)
            self.assertNotIn("CODEX_API_KEY", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertEqual(env["CODEX_HOME"], str(self.home))
        finally:
            if old is None:
                os.environ.pop("CODEX_API_KEY", None)
            else:
                os.environ["CODEX_API_KEY"] = old

    def isolated(self, program, *, timeout=5, max_output=32768, cancelled=lambda: False, stdin_path=None):
        return providers._run_isolated(
            [sys.executable, "-X", "utf8", "-B", "-c", program], cwd=self.root,
            env=providers._environment(self.home, self.root), timeout=timeout,
            max_output_bytes=max_output, cancelled=cancelled, scratch=self.root, stdin_path=stdin_path)

    def test_real_helper_reads_stdin_and_both_pipes(self):
        stdin = self.root / "input.txt"
        stdin.write_text("å" * 40000, encoding="utf-8")
        code, out, err, trigger = self.isolated(
            "import sys; value=sys.stdin.read(); print(len(value)); print('stderr observed',file=sys.stderr)", stdin_path=stdin)
        self.assertEqual((code, trigger), (0, "NONE"))
        self.assertEqual(out.strip(), b"40000")
        self.assertIn(b"stderr observed", err)

    def test_real_helper_output_and_time_limits(self):
        code, out, err, trigger = self.isolated("import sys; sys.stdout.write('x'*100000)", max_output=4096)
        self.assertEqual(trigger, "OUTPUT_LIMIT")
        self.assertLessEqual(len(out) + len(err), 4096)
        self.assertEqual(self.isolated("import time; time.sleep(10)", timeout=.2)[3], "TIMEOUT")

    @unittest.skipUnless(os.name == "nt", "Windows Job Object lifetime regression")
    def test_cancel_kills_orphan_descendant_after_direct_process_exit(self):
        import psutil
        pid_file = self.root / "child.pid"
        child = "import time; time.sleep(60)"
        program = ("import subprocess,sys; from pathlib import Path; "
                   "p=subprocess.Popen([sys.executable,'-B','-c'," + repr(child) + "]); "
                   "Path(" + repr(str(pid_file)) + ").write_text(str(p.pid))")
        started = time.monotonic()
        result = self.isolated(program, timeout=10, cancelled=lambda: pid_file.exists() or time.monotonic() - started > 5)
        self.assertEqual(result[3], "CANCELLED")
        self.assertTrue(pid_file.exists(), "test must actually create the descendant")
        child_pid = int(pid_file.read_text())
        deadline = time.monotonic() + 3
        while psutil.pid_exists(child_pid) and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertFalse(psutil.pid_exists(child_pid), "orphan descendant must not survive helper cancellation")


if __name__ == "__main__":
    unittest.main()
