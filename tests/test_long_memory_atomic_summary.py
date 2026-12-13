"""Interrupted WORKING.md publication preserves the complete overview and sources."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import long_memory as memory
from backend.platform_files import owned_by_current_user
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]
CHILD = """
import os
from pathlib import Path
import sys
from backend import long_memory as memory

root = Path(sys.argv[1])
mode = sys.argv[2]
if mode == 'probe':
    with (root / memory.LOCK_NAME).open('a+', encoding='utf-8') as stream:
        try:
            memory.fcntl.flock(stream, memory.fcntl.LOCK_EX | memory.fcntl.LOCK_NB)
        except BlockingIOError:
            print('BLOCKED')
        else:
            memory.fcntl.flock(stream, memory.fcntl.LOCK_UN)
            print('UNLOCKED')
else:
    if mode == 'interrupt':
        original_write = memory.os.write
        def interrupted_write(descriptor, body):
            original_write(descriptor, body[:13])
            memory.os.fsync(descriptor)
            os._exit(73)
        memory.os.write = interrupted_write
    result = memory.consolidate(tree_root=root)
    print(result['status'])
"""


class AtomicMemorySummaryTests(unittest.TestCase):
    def setUp(self):
        # ArtifactBudget owns a TemporaryDirectory and always checks/removes it
        # in its finally path, including when a child exits during a write.
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / "tree"
        first = memory.capture(
            "lantern repair workshop uses the saved original pattern",
            kind="procedural", tree_root=self.root, force=True,
        )
        self.assertEqual(first["status"], "RECORDED")
        memory.consolidate(tree_root=self.root)
        self.target = self.root / memory.WORKING_NAME
        self.previous = self.target.read_bytes()
        self.recorded = memory.capture(
            "copper lantern review preserves the original source notes",
            kind="semantic", note="Kopparlykta med läsbara källreferenser",
            tree_root=self.root, force=True,
        )
        self.assertEqual(self.recorded["status"], "RECORDED")
        self.expected = (
            "# GG long memory\n"
            "schema=gg.long-memory.v1\n"
            "motor=SHARED\n"
            "retrieval=LASER_IDENTITY\n\n"
            "- [semantic] Kopparlykta med läsbara källreferenser\n"
            "- [procedural] lantern repair workshop uses the saved original pattern\n"
        ).encode("utf-8")
        self.sources = self.source_snapshot()
        self.descriptors = []
        self.original_write = os.write
        self.original_sync = os.fsync
        self.original_replace = memory.atomic_replace

    def source_snapshot(self):
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in self.root.rglob("*")
            if path.is_file() and path.name not in (memory.WORKING_NAME, memory.LOCK_NAME)
            and not path.name.startswith(".working-")
        }

    def assert_sources_preserved(self):
        self.assertEqual(self.source_snapshot(), self.sources)
        hits = memory.recall("copper lantern review original source", tree_root=self.root)
        self.assertIn(self.recorded["lesson_id"], [hit["lesson_id"] for hit in hits])
        fact = memory.FactStore(self.root).get(self.recorded["fact_id"])
        self.assertEqual(fact.value["statement"], "Kopparlykta med läsbara källreferenser")

    def assert_clean(self):
        self.assertEqual(list(self.root.glob(".working-*")), [])
        for descriptor in self.descriptors:
            with self.assertRaises(OSError):
                os.fstat(descriptor)
        self.budget.check_budget()

    def assert_retry(self):
        result = memory.consolidate(tree_root=self.root)
        self.assertEqual(result["status"], "CONSOLIDATED")
        self.assertEqual(result["lessons"], 2)
        self.assertEqual(result["working_sha256"], hashlib.sha256(self.expected).hexdigest())
        self.assertEqual(self.target.read_bytes(), self.expected)
        self.assert_sources_preserved()
        self.assert_clean()

    def child(self, mode):
        environment = dict(os.environ)
        environment.update(
            GG_LONG_MEMORY_ROOT=str(self.root),
            GG_DESKTOP_STATE_ROOT=str(self.budget.path / "state"),
            PYTHONDONTWRITEBYTECODE="1",
        )
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-c", CHILD, str(self.root), mode],
            cwd=PROJECT, env=environment, capture_output=True, text=True,
            encoding="utf-8", timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def test_short_writes_keep_old_overview_until_synced_closed_publication(self):
        writes = []
        phases = []

        def short_write(descriptor, body):
            self.descriptors.append(descriptor)
            self.assertEqual(self.target.read_bytes(), self.previous)
            written = self.original_write(descriptor, body[:7])
            writes.append(written)
            return written

        def sync(descriptor):
            self.assertEqual(self.target.read_bytes(), self.previous)
            self.original_sync(descriptor)
            phases.append("synced")

        def publish(source, destination):
            self.assertEqual(phases, ["synced"])
            self.assertEqual(source.parent, self.root)
            self.assertTrue(source.name.startswith(".working-"))
            self.assertTrue(owned_by_current_user(source))
            self.assertEqual(source.stat().st_nlink, 1)
            self.assertEqual(source.read_bytes(), self.expected)
            self.assertEqual(self.target.read_bytes(), self.previous)
            for descriptor in self.descriptors:
                with self.assertRaises(OSError):
                    os.fstat(descriptor)
            probe = self.child("probe")
            self.assertEqual((probe.returncode, probe.stdout.strip()), (0, "BLOCKED"), probe.stderr)
            self.original_replace(source, destination)
            self.assertEqual(self.target.read_bytes(), self.expected)
            phases.append("published")

        with patch.object(memory.os, "write", side_effect=short_write), patch.object(
            memory.os, "fsync", side_effect=sync
        ), patch.object(memory, "atomic_replace", side_effect=publish):
            result = memory.consolidate(tree_root=self.root)
        self.assertEqual(result["status"], "CONSOLIDATED")
        self.assertGreater(len(writes), 1)
        self.assertEqual(phases, ["synced", "published"])
        probe = self.child("probe")
        self.assertEqual((probe.returncode, probe.stdout.strip()), (0, "UNLOCKED"), probe.stderr)
        self.assert_sources_preserved()
        self.assert_clean()

    def test_partial_write_error_preserves_complete_previous_and_allows_retry(self):
        def fail(descriptor, body):
            self.descriptors.append(descriptor)
            self.original_write(descriptor, body[:13])
            raise OSError("fixture partial write")

        with patch.object(memory.os, "write", side_effect=fail):
            with self.assertRaisesRegex(OSError, "fixture partial write"):
                memory.consolidate(tree_root=self.root)
        self.assertEqual(self.target.read_bytes(), self.previous)
        self.assert_sources_preserved()
        self.assert_clean()
        self.assert_retry()

    def test_nonprogress_write_is_never_published(self):
        for count in (0, -1):
            with self.subTest(count=count), patch.object(memory.os, "write", return_value=count):
                with self.assertRaisesRegex(OSError, "Incomplete memory overview write"):
                    memory.consolidate(tree_root=self.root)
            self.assertEqual(self.target.read_bytes(), self.previous)
            self.assert_sources_preserved()
            self.assert_clean()
        self.assert_retry()

    def test_create_sync_and_replace_errors_keep_previous_and_sources(self):
        failures = (
            (memory.tempfile, "mkstemp"),
            (memory.os, "fsync"),
            (memory, "atomic_replace"),
        )
        for owner, name in failures:
            with self.subTest(phase=name), patch.object(owner, name, side_effect=OSError("fixture " + name)):
                with self.assertRaisesRegex(OSError, "fixture " + name):
                    memory.consolidate(tree_root=self.root)
            self.assertEqual(self.target.read_bytes(), self.previous)
            self.assert_sources_preserved()
            self.assert_clean()
        self.assert_retry()

    def test_interrupted_python_write_closes_owned_sibling_and_allows_retry(self):
        def interrupt(descriptor, body):
            self.descriptors.append(descriptor)
            self.original_write(descriptor, body[:13])
            raise KeyboardInterrupt("fixture interrupted write")

        with patch.object(memory.os, "write", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                memory.consolidate(tree_root=self.root)
        self.assertEqual(self.target.read_bytes(), self.previous)
        self.assert_sources_preserved()
        self.assert_clean()
        self.assert_retry()

    def test_error_after_replace_leaves_complete_new_overview_and_retry(self):
        def published_then_error(source, destination):
            self.original_replace(source, destination)
            raise OSError("fixture after publication")

        with patch.object(memory, "atomic_replace", side_effect=published_then_error):
            with self.assertRaisesRegex(OSError, "fixture after publication"):
                memory.consolidate(tree_root=self.root)
        self.assertEqual(self.target.read_bytes(), self.expected)
        self.assert_sources_preserved()
        self.assert_clean()
        self.assert_retry()

    def test_fresh_process_rebuilds_from_unchanged_sources_after_abrupt_exit(self):
        interrupted = self.child("interrupt")
        self.assertEqual(interrupted.returncode, 73, interrupted.stderr)
        self.assertEqual(self.target.read_bytes(), self.previous)
        abandoned = list(self.root.glob(".working-*"))
        self.assertEqual(len(abandoned), 1)
        self.assertEqual(abandoned[0].read_bytes(), self.expected[:13])
        self.assert_sources_preserved()
        resumed = self.child("resume")
        self.assertEqual((resumed.returncode, resumed.stdout.strip()), (0, "CONSOLIDATED"), resumed.stderr)
        self.assertEqual(self.target.read_bytes(), self.expected)
        self.assert_sources_preserved()
        # A retry owns its new sibling only; it must not delete other files.
        self.assertEqual(abandoned[0].read_bytes(), self.expected[:13])
        abandoned[0].unlink()
        self.assert_clean()

    def test_first_overview_is_absent_until_complete_publication(self):
        self.target.unlink()

        def publish(source, destination):
            self.assertFalse(self.target.exists())
            self.assertEqual(source.read_bytes(), self.expected)
            self.original_replace(source, destination)

        with patch.object(memory, "atomic_replace", side_effect=publish):
            result = memory.consolidate(tree_root=self.root)
        self.assertEqual(result["status"], "CONSOLIDATED")
        self.assertEqual(self.target.read_bytes(), self.expected)
        self.assert_sources_preserved()
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
