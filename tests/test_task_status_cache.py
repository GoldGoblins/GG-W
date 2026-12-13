"""Bridge status caches follow the task file's actual publication boundary."""
from __future__ import annotations

import ast
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import autonomy_contract, control_plane_contract as contract
from backend import resident_information_state as resident_state
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]
METHODS = {
    "_task_update", "_task_record", "_control_status", "_control_tasks", "_next_task_step",
    "_submit_autonomy", "_resume_autonomy_verify",
    "_control_apply_finished", "_autonomy_verify_finished",
    "_append", "_operator_visible_text", "_task_log",
}
tree = ast.parse((PROJECT / "main.py").read_text(encoding="utf-8-sig"))
source = next(node for node in tree.body if isinstance(node, ast.ClassDef)
              and node.name == "ChatBridge")
definition = ast.parse("class StatusBridge:\n    pass\n").body[0]
definition.body = [node for node in source.body if isinstance(node, ast.FunctionDef)
                   and node.name in METHODS]
for method in definition.body:
    method.decorator_list = [decorator for decorator in method.decorator_list
                             if isinstance(decorator, ast.Name) and decorator.id == "staticmethod"]
scope = {"control_contract": contract, "autonomy_contract": autonomy_contract,
         "resident_state": resident_state, "QProcess": Mock(), "Path": Path, "json": json}
exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])),
             str(PROJECT / "main.py"), "exec"), scope)
StatusBridge = scope["StatusBridge"]


class TaskStatusCacheTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(
            tempfile.TemporaryDirectory(prefix="gg-task-status-cache-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.ledger = contract.TaskLedger(self.budget.path / "ledger")
        self.task_id = "task-" + "b" * 32
        self.path = self.ledger.root / (self.task_id + ".json")
        self.before = self.ledger.create(
            self.task_id, "SELFDEV", "RUNNING", "Fixture status publication",
            "@current", "ws.fixture")
        self.original_bytes = self.path.read_bytes()
        self.bridge = StatusBridge()
        self.bridge._task_ledger = self.ledger
        self.bridge._ledger_error = ""
        self.selfdev_payload = {"candidate_ref": "fixture-selfdev"}
        self.autonomy_payload = {"grant_sha256": "c" * 64, "grant": {"fixture": "no authority"}}
        self.bridge._selfdev_tasks = {self.task_id: {**self.selfdev_payload, "status": "RUNNING"}}
        self.bridge._autonomy_tasks = {self.task_id: {**self.autonomy_payload, "status": "RUNNING"}}

    def assert_consistent(self, expected):
        self.assertEqual(self.ledger.get(self.task_id), expected)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), expected)
        self.assertEqual(self.bridge._selfdev_tasks[self.task_id]["status"], expected["status"])
        self.assertEqual(self.bridge._autonomy_tasks[self.task_id]["status"], expected["status"])
        status = self.bridge._control_status(self.task_id)
        self.assertIn("\nSTATUS=" + expected["status"] + "\n", "\n" + status + "\n")
        self.assertIn(" | " + expected["status"] + " | ", self.bridge._control_tasks())
        self.assertEqual(list(self.ledger.root.glob(".*.tmp.*")), [])

    def test_failed_replace_restores_optimistic_caches_and_retry_commits_once(self):
        # Existing completion callers set their cache before requesting storage.
        self.bridge._selfdev_tasks[self.task_id]["status"] = "DONE"
        self.bridge._autonomy_tasks[self.task_id]["status"] = "DONE"
        with patch.object(contract.os, "replace", side_effect=OSError("injected replace failure")):
            self.assertFalse(self.bridge._task_update(
                self.task_id, status="DONE", last_reason="FIXTURE_VERIFIED"))
        self.assert_consistent(self.before)
        self.assertEqual(self.path.read_bytes(), self.original_bytes)
        self.assertIn("injected replace failure", self.bridge._ledger_error)

        self.assertTrue(self.bridge._task_update(
            self.task_id, status="DONE", last_reason="FIXTURE_VERIFIED"))
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["status"], "DONE")
        self.assertEqual(committed["updated_seq"], self.before["updated_seq"] + 1)
        self.assert_consistent(committed)

    def test_directory_sync_failure_mirrors_committed_status_and_keeps_error(self):
        with patch.object(contract, "sync_directory", side_effect=OSError("injected sync failure")):
            self.assertFalse(self.bridge._task_update(
                self.task_id, status="DONE", last_reason="FIXTURE_VERIFIED"))
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["status"], "DONE")
        self.assertEqual(committed["updated_seq"], self.before["updated_seq"] + 1)
        self.assert_consistent(committed)
        self.assertIn("injected sync failure", self.bridge._ledger_error)

    def test_metadata_failure_mirrors_committed_status_and_keeps_error(self):
        real_set_private_mode = contract.set_private_mode

        def fail_committed_metadata(path, mode):
            if Path(path) == self.path:
                raise OSError("injected metadata failure")
            return real_set_private_mode(path, mode)

        with patch.object(contract, "set_private_mode", side_effect=fail_committed_metadata):
            self.assertFalse(self.bridge._task_update(self.task_id, status="DONE"))
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["status"], "DONE")
        self.assert_consistent(committed)
        self.assertIn("injected metadata failure", self.bridge._ledger_error)

    def assert_unconfirmed_status_cannot_enable_later_steps(self):
        self.assertEqual(self.bridge._selfdev_tasks[self.task_id], self.selfdev_payload)
        self.assertEqual(self.bridge._autonomy_tasks[self.task_id], self.autonomy_payload)
        self.bridge._append = Mock()
        self.bridge._process = None
        with patch.object(autonomy_contract, "validate_grant") as validate_grant:
            self.bridge._submit_autonomy(
                {"action": "APPROVE", "task_id": self.task_id, "grant_sha256": "c" * 64},
                autonomy_contract.TARGET_CONTEXT_REFERENCE,
                autonomy_contract.TARGET_WORKSPACE_OBJECT_ID)
            validate_grant.assert_not_called()
        self.assertEqual(self.bridge._append.call_args.args[4], "BLOCKED")
        with patch.dict(scope, QProcess=Mock()) as patched_scope:
            self.bridge._resume_autonomy_verify(self.task_id)
            patched_scope["QProcess"].assert_not_called()
        self.assertEqual(self.bridge._autonomy_tasks[self.task_id], self.autonomy_payload)

    def test_unavailable_ledger_removes_optimistic_done_and_preserves_payload(self):
        self.bridge._selfdev_tasks[self.task_id]["status"] = "DONE"
        self.bridge._autonomy_tasks[self.task_id]["status"] = "DONE"
        self.bridge._task_ledger = None
        self.assertFalse(self.bridge._task_update(self.task_id, status="DONE"))
        self.assert_unconfirmed_status_cannot_enable_later_steps()
        self.assertEqual(self.bridge._ledger_error, "TASK_LEDGER_UNAVAILABLE")
        self.assertEqual(self.path.read_bytes(), self.original_bytes)

    def test_missing_record_removes_optimistic_done_and_preserves_payload(self):
        self.bridge._selfdev_tasks[self.task_id]["status"] = "DONE"
        self.bridge._autonomy_tasks[self.task_id]["status"] = "DONE"
        self.ledger.remove(self.task_id)
        self.assertFalse(self.bridge._task_update(self.task_id, status="DONE"))
        self.assert_unconfirmed_status_cannot_enable_later_steps()
        self.assertIsNone(self.ledger.get(self.task_id))
        self.assertFalse(self.path.exists())
        self.assertIn("Task not found in ledger", self.bridge._ledger_error)
        self.assertEqual(self.bridge._control_status(self.task_id), "TASK_NOT_FOUND=" + self.task_id)


class TaskCompletionReceiptTests(unittest.TestCase):
    setUp = TaskStatusCacheTests.setUp
    assert_consistent = TaskStatusCacheTests.assert_consistent

    def configure_completion(self, kind):
        self._completion_number = getattr(self, "_completion_number", 0) + 1
        stem = kind + "-" + str(self._completion_number)
        self.ledger = contract.TaskLedger(self.budget.path / (stem + "-ledger"))
        initial_status = "APPLYING" if kind == "control" else "VERIFYING_HOST"
        self.before = self.ledger.create(
            self.task_id, "SELFDEV" if kind == "control" else "AUTONOMY", initial_status,
            "Fixture verified effect", "@current", "ws.fixture")
        self.path = self.ledger.root / (self.task_id + ".json")
        self.original_bytes = self.path.read_bytes()
        self.bridge._task_ledger = self.ledger
        self.bridge._selfdev_tasks = {self.task_id: {**self.selfdev_payload, "status": initial_status}}
        self.bridge._autonomy_tasks = {self.task_id: {**self.autonomy_payload, "status": initial_status}}
        self.bridge._root = SimpleNamespace(appendRealNode=Mock())
        self.bridge._append = Mock(wraps=StatusBridge._append.__get__(self.bridge))
        self.bridge._set_bridge_activity = Mock()
        self.bridge._autonomy_stdout_ready = Mock()
        self.bridge._resident_information_state = SimpleNamespace(ingest_verified_control_apply=Mock())
        self.process = SimpleNamespace(readAllStandardError=lambda: b"", deleteLater=Mock())
        self.bridge._process = self.process
        evidence = self.budget.path / (stem + "-evidence")
        evidence.mkdir()
        self.bridge._state = {"task_id": self.task_id, "context": "@current", "workspace": "ws.fixture"}
        if kind == "control":
            request = {
                "schema": contract.APPLY_REQUEST_SCHEMA, "action": "APPLY_SELFDEV",
                "task_id": self.task_id, "base_head": "e" * 40,
                "target_relative_path": contract.TARGET_RELATIVE_PATH,
                "before_sha256": "4" * 64, "candidate_sha256": "5" * 64, "diff_sha256": "6" * 64,
            }
            response = {
                "schema": contract.APPLY_RESPONSE_SCHEMA, "task_id": self.task_id,
                "status": "APPLIED_VERIFIED", "base_head": "e" * 40,
                "before_sha256": "4" * 64, "candidate_sha256": "5" * 64,
                "host_after_sha256": "5" * 64, "host_repo_changed": True,
                "output": "Fixture verified host effect",
            }
            self.request_path = evidence / "request.json"
            self.request_path.write_text(json.dumps(request), encoding="utf-8")
            self.result_path = evidence / "response.json"
            self.result_path.write_text(json.dumps(response), encoding="utf-8")
            self.bridge._state.update(kind="control-apply", evidence=str(evidence),
                                      request_path=str(self.request_path))
            self.complete = self.bridge._control_apply_finished
        else:
            host_verify = {
                "schema": autonomy_contract.HOST_VERIFY_SCHEMA, "status": "DONE", "task_id": self.task_id,
                "candidate_sha256": "5" * 64, "actual_sha256": "5" * 64,
                "qml_gate_report_sha256": "6" * 64, "done_when_technical": True,
                "network_authority": "NONE", "general_action_authority": "NONE",
            }
            self.result_path = evidence / "host-verify.json"
            self.result_path.write_text(json.dumps(host_verify), encoding="utf-8")
            self.bridge._state.update(kind="autonomy-verify", task_root=str(evidence))
            self.complete = self.bridge._autonomy_verify_finished
        self.update = Mock(wraps=StatusBridge._task_update.__get__(self.bridge))
        self.bridge._task_update = self.update

    def assert_cleanup_and_single_update(self, kind, expected_status="DONE", verified=True):
        self.assertEqual(self.update.call_count, 1)
        self.assertEqual(self.update.call_args.kwargs["status"], expected_status)
        self.process.deleteLater.assert_called_once_with()
        self.assertIsNone(self.bridge._process)
        self.assertIsNone(self.bridge._state)
        self.bridge._set_bridge_activity.assert_called_once_with(False, "")
        if kind == "control":
            self.assertFalse(self.request_path.exists())
            ingest = self.bridge._resident_information_state.ingest_verified_control_apply
            if verified:
                ingest.assert_called_once()
            else:
                ingest.assert_not_called()
        else:
            self.bridge._autonomy_stdout_ready.assert_called_once_with()
            self.assertEqual(self.bridge._autonomy_stdout_buffer, "")

    def assert_storage_warning(self, actual_status):
        self.bridge._append.assert_called_once()
        self.bridge._root.appendRealNode.assert_called_once()
        receipt = self.bridge._root.appendRealNode.call_args.args
        self.assertNotEqual(receipt[1], "DONE")
        self.assertEqual(receipt[4], "IDLE")
        self.assertIn("Host-effekten är verifierad", receipt[2])
        self.assertIn("Registrerad status: " + actual_status, receipt[2])
        self.assertIn("Effekten körs inte igen", receipt[2])
        self.assertNotIn("PRIVATE", receipt[2])

    def test_both_verified_completions_publish_normal_success(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                self.complete(0, None)
                committed = self.ledger.get(self.task_id)
                self.assertEqual(committed["status"], "DONE")
                self.assert_consistent(committed)
                self.assertEqual(self.bridge._append.call_args.args[4], "PASS")
                self.assert_cleanup_and_single_update(kind)

    def test_both_pre_replace_failures_preserve_status_and_allow_status_only_retry(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                with patch.object(contract.os, "replace", side_effect=OSError("PRIVATE replace failure")):
                    self.complete(0, None)
                self.assert_consistent(self.before)
                self.assertEqual(self.path.read_bytes(), self.original_bytes)
                self.assert_storage_warning(self.before["status"])
                self.assert_cleanup_and_single_update(kind)
                # Retry only the status publication; the verified host effect is not rerun.
                self.assertTrue(self.bridge._task_update(self.task_id, **self.update.call_args.kwargs))
                committed = self.ledger.get(self.task_id)
                self.assertEqual(committed["status"], "DONE")
                self.assertEqual(committed["updated_seq"], self.before["updated_seq"] + 1)
                self.assert_consistent(committed)
                self.process.deleteLater.assert_called_once_with()
                self.bridge._append.assert_called_once()

    def test_both_post_replace_sync_failures_keep_done_without_a_success_receipt(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                with patch.object(contract, "sync_directory", side_effect=OSError("PRIVATE sync failure")):
                    self.complete(0, None)
                committed = self.ledger.get(self.task_id)
                self.assertEqual(committed["status"], "DONE")
                # DONE replacement and the existing receipt-log replacement both commit.
                self.assertEqual(committed["updated_seq"], self.before["updated_seq"] + 2)
                self.assert_consistent(committed)
                self.assert_storage_warning("DONE")
                self.assert_cleanup_and_single_update(kind)

    def test_both_missing_ledger_completions_report_missing_status(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                self.bridge._task_ledger = None
                self.complete(0, None)
                self.assertEqual(self.path.read_bytes(), self.original_bytes)
                self.assertNotIn("status", self.bridge._selfdev_tasks[self.task_id])
                self.assertNotIn("status", self.bridge._autonomy_tasks[self.task_id])
                self.assert_storage_warning("saknas")
                self.assert_cleanup_and_single_update(kind)

    def test_both_missing_record_completions_report_missing_status(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                self.ledger.remove(self.task_id)
                self.complete(0, None)
                self.assertFalse(self.path.exists())
                self.assertNotIn("status", self.bridge._selfdev_tasks[self.task_id])
                self.assertNotIn("status", self.bridge._autonomy_tasks[self.task_id])
                self.assert_storage_warning("saknas")
                self.assert_cleanup_and_single_update(kind)

    def test_both_success_receipts_ignore_a_stale_global_ledger_error(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                self.bridge._ledger_error = "PRIVATE earlier failure"
                self.complete(0, None)
                committed = self.ledger.get(self.task_id)
                self.assertEqual(committed["status"], "DONE")
                self.assert_consistent(committed)
                self.assertEqual(self.bridge._append.call_args.args[4], "PASS")
                self.assert_cleanup_and_single_update(kind)

    def test_receipt_delivery_failure_cannot_rewrite_either_verified_completion(self):
        for kind in ("control", "autonomy"):
            for failure in ("none", "before", "after"):
                with self.subTest(kind=kind, failure=failure):
                    self.configure_completion(kind)
                    self.bridge._root.appendRealNode.side_effect = RuntimeError("QML fixture unavailable")
                    with ExitStack() as failures:
                        if failure == "before":
                            failures.enter_context(patch.object(contract.os, "replace",
                                side_effect=OSError("PRIVATE replace failure")))
                        elif failure == "after":
                            failures.enter_context(patch.object(contract, "sync_directory",
                                side_effect=OSError("PRIVATE sync failure")))
                        with self.assertRaisesRegex(RuntimeError, "QML fixture unavailable"):
                            self.complete(0, None)
                    committed = self.ledger.get(self.task_id)
                    expected = self.before["status"] if failure == "before" else "DONE"
                    self.assertEqual(committed["status"], expected)
                    self.assert_consistent(committed)
                    self.assertEqual(committed["logs"], [])
                    self.assert_cleanup_and_single_update(kind)

    def test_invalid_effect_receipts_keep_the_existing_failure_path(self):
        for kind in ("control", "autonomy"):
            with self.subTest(kind=kind):
                self.configure_completion(kind)
                result = json.loads(self.result_path.read_text(encoding="utf-8"))
                result["host_after_sha256" if kind == "control" else "actual_sha256"] = "7" * 64
                self.result_path.write_text(json.dumps(result), encoding="utf-8")
                self.complete(0, None)
                committed = self.ledger.get(self.task_id)
                self.assertEqual(committed["status"], "BLOCKED")
                self.assert_consistent(committed)
                self.assertIn(self.bridge._root.appendRealNode.call_args.args[4], ("BLOCKED", "FAIL"))
                self.assert_cleanup_and_single_update(kind, expected_status="BLOCKED", verified=False)


if __name__ == "__main__":
    unittest.main()
