"""Task publication follows the actual task-file replacement boundary."""
from __future__ import annotations

from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend import control_plane_contract as contract
from backend.test_artifact_budget import ArtifactBudget


class TaskLedgerPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(
            tempfile.TemporaryDirectory(prefix="gg-task-ledger-persistence-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.ledger = contract.TaskLedger(self.budget.path / "ledger")
        self.task_id = "task-" + "a" * 32
        self.path = self.ledger.root / (self.task_id + ".json")

    def create(self, status="RUNNING"):
        return self.ledger.create(
            self.task_id, "SELFDEV", status, "Recover fixture task",
            "@current", "ws.fixture")

    def assert_matches_disk(self, expected):
        self.assertEqual(self.ledger.get(self.task_id), expected)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), expected)
        self.assertEqual(list(self.ledger.root.glob(".*.tmp.*")), [])

    def test_failed_create_can_retry_once_without_a_phantom_task(self):
        with patch.object(contract.os, "replace", side_effect=OSError("injected replace failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.create("DONE")
        self.assertIsNone(self.ledger.get(self.task_id))
        self.assertFalse(self.path.exists())
        self.assertEqual(self.ledger.all(), [])
        created = self.create("DONE")
        self.assertEqual(created["created_seq"], 1)
        self.assertEqual(len(self.ledger.all()), 1)
        self.assert_matches_disk(created)
        self.assertEqual(contract.TaskLedger(self.ledger.root).get(self.task_id), created)

    def test_failed_completion_never_publishes_done_and_retry_commits_once(self):
        before = self.create()
        original_bytes = self.path.read_bytes()
        with patch.object(contract.os, "replace", side_effect=OSError("injected replace failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.ledger.update(self.task_id, status="DONE", last_reason="FIXTURE_VERIFIED")
        self.assert_matches_disk(before)
        self.assertEqual(self.path.read_bytes(), original_bytes)
        committed = self.ledger.update(self.task_id, status="DONE", last_reason="FIXTURE_VERIFIED")
        self.assertEqual(committed["updated_seq"], 1)
        self.assert_matches_disk(committed)
        self.assertEqual(contract.TaskLedger(self.ledger.root).get(self.task_id), committed)

    def test_failed_log_append_retry_produces_one_log_entry(self):
        before = self.create()
        with patch.object(contract.os, "replace", side_effect=OSError("injected replace failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.ledger.append_log(self.task_id, "Fixture checkpoint reached")
        self.assert_matches_disk(before)
        self.ledger.append_log(self.task_id, "Fixture checkpoint reached")
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["logs"], ["Fixture checkpoint reached"])
        self.assertEqual(committed["updated_seq"], 1)
        self.assert_matches_disk(committed)

    def test_failed_file_flush_preserves_previous_status_and_cleans_temporary(self):
        before = self.create()
        with patch.object(contract.os, "fsync", side_effect=OSError("injected flush failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.ledger.update(self.task_id, status="DONE")
        self.assert_matches_disk(before)

    def test_directory_sync_failure_propagates_after_publishing_replaced_status(self):
        before = self.create()
        with patch.object(contract, "sync_directory", side_effect=OSError("injected directory failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.ledger.update(self.task_id, status="DONE")
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["status"], "DONE")
        self.assertEqual(committed["updated_seq"], before["updated_seq"] + 1)
        self.assert_matches_disk(committed)
        self.assertEqual(contract.TaskLedger(self.ledger.root).get(self.task_id), committed)

    def test_metadata_failure_after_replace_keeps_disk_and_memory_in_agreement(self):
        self.create()
        real_set_private_mode = contract.set_private_mode

        def fail_committed_metadata(path, mode):
            if Path(path) == self.path:
                raise OSError("injected metadata failure")
            return real_set_private_mode(path, mode)

        with patch.object(contract, "set_private_mode", side_effect=fail_committed_metadata):
            with self.assertRaisesRegex(OSError, "injected"):
                self.ledger.update(self.task_id, status="DONE")
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["status"], "DONE")
        self.assert_matches_disk(committed)

    def test_create_committed_before_sync_failure_is_visible_and_cannot_duplicate(self):
        with patch.object(contract, "sync_directory", side_effect=OSError("injected directory failure")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.create("DONE")
        committed = self.ledger.get(self.task_id)
        self.assertEqual(committed["created_seq"], 1)
        self.assert_matches_disk(committed)
        with self.assertRaisesRegex(contract.ControlContractError, "already exists"):
            self.create("DONE")
        self.assertEqual(len(self.ledger.all()), 1)


if __name__ == "__main__":
    unittest.main()
