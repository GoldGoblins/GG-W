"""Already-open memory readers observe another motor's committed index snapshot."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from backend import long_memory as memory
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
QUERY = "ceramic lantern workshop finish research"
WORKER = """
import json
from pathlib import Path
import sys
from backend import long_memory as memory

for line in sys.stdin:
    command = json.loads(line)
    root = Path(command['root'])
    if command['op'] == 'capture':
        result = memory.capture(command['query'], note=command.get('note', ''),
                                motor=command.get('motor', 'SHARED'),
                                kind='semantic', tree_root=root, force=True)
    elif command['op'] == 'legacy_support':
        with memory._locked(root):
            index = json.loads((root / memory.INDEX_NAME).read_text(encoding='utf-8'))
            row = index['lessons'][command['lesson_id']]
            row['support'] = command['support']
            row.pop('fact_id', None)
            memory._write_index(root, index)
        result = {'status': 'LEGACY_WRITTEN'}
    else:
        result = {'hits': memory.recall(command['query'], limit=command.get('limit', 6), tree_root=root),
                  'cache_entries': len(memory._RECALL_CACHE)}
    print(json.dumps(result), flush=True)
"""


class MemoryWorker:
    def __init__(self, scratch):
        environment = dict(os.environ)
        environment.update(GG_DESKTOP_STATE_ROOT=str(scratch / "state"),
                           GG_LONG_MEMORY_ROOT=str(scratch / "default-memory"),
                           TEMP=str(scratch), TMP=str(scratch), PYTHONDONTWRITEBYTECODE="1")
        self.process = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-B", "-c", WORKER], cwd=PROJECT,
            env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.messages = queue.Queue()

        def read():
            try:
                for line in self.process.stdout:
                    self.messages.put(json.loads(line))
            finally:
                self.messages.put(None)

        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()

    def request(self, root, op="recall", query=QUERY, **values):
        self.process.stdin.write(json.dumps({"op": op, "root": str(root), "query": query, **values}) + "\n")
        self.process.stdin.flush()
        result = self.messages.get(timeout=15)
        if result is None:
            raise AssertionError("Owned memory worker ended before its reply")
        return result

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        finally:
            self.reader.join(timeout=2)
            self.process.stdout.close()
            self.process.stderr.close()


class LongMemoryRevisionTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-memory-revision-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.root = self.budget.path / "first"
        self.other = self.budget.path / "second"
        memory._cache_clear()
        self.addCleanup(memory._cache_clear)

    def worker(self):
        worker = MemoryWorker(self.budget.path)
        self.contexts.callback(worker.close)
        return worker

    def capture(self, note, *, root=None, query=QUERY, motor="SHARED"):
        result = memory.capture(query, kind="semantic", note=note, motor=motor,
                                tree_root=root or self.root, force=True)
        self.assertEqual(result["status"], "RECORDED")
        return result

    def test_already_open_reader_refreshes_previously_cached_zero_after_other_motor_add(self):
        reader, writer = self.worker(), self.worker()
        initial = reader.request(self.root)
        self.assertEqual(initial["hits"], [])
        self.assertEqual(initial["cache_entries"], 1)
        recorded = writer.request(self.root, "capture", note="Ceramic lantern uses a matte finish", motor="GROK_TUI")
        self.assertEqual(recorded["status"], "RECORDED")
        updated = reader.request(self.root)
        self.assertEqual(len(updated["hits"]), 1)
        self.assertEqual(updated["hits"][0]["lesson_id"], recorded["lesson_id"])
        self.assertEqual(updated["hits"][0]["index_revision"], recorded["index_revision"])
        self.assertEqual(updated["cache_entries"], 2)
        self.budget.check_budget()

    def test_cached_support_and_real_source_revision_follow_external_capture(self):
        reader, writer = self.worker(), self.worker()
        note = "Ceramic lantern uses a matte finish"
        first = writer.request(self.root, "capture", note=note, motor="GROK_TUI")
        old = reader.request(self.root)["hits"][0]
        second = writer.request(self.root, "capture", note=note, motor="GPT_TUI")
        current = reader.request(self.root)["hits"][0]
        self.assertEqual((old["support"], current["support"]), (1, 2))
        self.assertNotEqual(old["index_revision"], current["index_revision"])
        self.assertEqual(current["index_revision"], second["index_revision"])
        self.assertEqual(old["source_revision"], first["fact_id"])
        self.assertEqual(current["source_revision"], second["fact_id"])
        self.assertNotEqual(old["source_revision"], current["source_revision"])
        self.assertEqual(current["source_revision_kind"], "FACT_CONTENT")
        fact = memory.FactStore(self.root).get(current["fact_id"])
        self.assertEqual(current["source_scope"], fact.scope)
        self.assertEqual(fact.value["motor"], "GPT_TUI")

    def test_same_reader_keeps_two_roots_separate_before_and_after_external_writes(self):
        reader, writer = self.worker(), self.worker()
        a = writer.request(self.root, "capture", note="Ceramic lantern first root record")
        self.assertEqual(reader.request(self.root)["hits"][0]["lesson_id"], a["lesson_id"])
        self.assertEqual(reader.request(self.other)["hits"], [])
        b = writer.request(self.other, "capture", note="Ceramic lantern second root record")
        self.assertEqual(reader.request(self.other)["hits"][0]["lesson_id"], b["lesson_id"])
        self.assertEqual(reader.request(self.root)["hits"][0]["lesson_id"], a["lesson_id"])
        self.assertNotEqual(a["lesson_id"], b["lesson_id"])

    def test_external_reader_limit_can_grow_without_index_change(self):
        writer, reader = self.worker(), self.worker()
        for aspect in ("finish", "wick", "glass", "mount"):
            writer.request(self.root, "capture", note="Ceramic lantern research aspect " + aspect)
        first = reader.request(self.root, limit=1)
        larger = reader.request(self.root, limit=6)
        self.assertEqual(len(first["hits"]), 1)
        self.assertEqual(len(larger["hits"]), 4)
        self.assertEqual(first["hits"][0], larger["hits"][0])
        self.assertEqual({hit["index_revision"] for hit in larger["hits"]}, {first["hits"][0]["index_revision"]})
        self.assertEqual(larger["cache_entries"], first["cache_entries"])

    def test_unchanged_semantic_index_reuses_cache_with_larger_limit_and_reformatted_file(self):
        for aspect in ("finish", "wick", "glass"):
            self.capture("Ceramic lantern research " + aspect)
        first = memory.recall(QUERY, limit=1, tree_root=self.root)
        index_path = self.root / memory.INDEX_NAME
        index = json.loads(index_path.read_text(encoding="utf-8"))
        index_path.write_text(json.dumps(index, sort_keys=True, indent=4), encoding="utf-8")
        with patch.object(memory, "tokens", side_effect=AssertionError("Unchanged snapshot was rescored")):
            larger = memory.recall(QUERY, limit=6, tree_root=self.root)
        self.assertEqual(len(larger), 3)
        self.assertEqual(larger[0], first[0])
        self.assertEqual(len(memory._RECALL_CACHE), 1)

    def test_legacy_writer_without_revision_counter_invalidates_cache_and_marks_unknown_source(self):
        reader, writer = self.worker(), self.worker()
        recorded = writer.request(self.root, "capture", note="Ceramic lantern legacy record")
        before = reader.request(self.root)["hits"][0]
        writer.request(self.root, "legacy_support", lesson_id=recorded["lesson_id"], support=7)
        current = reader.request(self.root)["hits"][0]
        self.assertEqual(current["support"], 7)
        self.assertNotEqual(before["index_revision"], current["index_revision"])
        self.assertEqual(current["fact_id"], "")
        self.assertEqual(current["source_revision"], "")
        self.assertEqual(current["source_scope"], "UNKNOWN")
        self.assertEqual(current["source_reference"], "LEGACY_INDEX_ONLY")
        self.assertEqual(current["source_revision_kind"], "UNAVAILABLE")

    def test_real_fact_reference_is_bound_to_statement_and_source_content(self):
        recorded = self.capture("Ceramic lantern proven source")
        hit = memory.recall(QUERY, tree_root=self.root)[0]
        self.assertEqual(hit["fact_id"], recorded["fact_id"])
        self.assertEqual(hit["source_revision"], recorded["fact_id"])
        self.assertEqual(hit["source_scope"], "WORKSPACE_SHARED")
        with memory._locked(self.root):
            index = memory._read_index(self.root)
            index["lessons"][recorded["lesson_id"]]["statement"] = "Ceramic lantern changed without its source"
            memory._write_index(self.root, index)
        changed = memory.recall(QUERY, tree_root=self.root)[0]
        self.assertEqual(changed["source_reference"], "BROKEN_FACT_REFERENCE")
        self.assertEqual(changed["source_revision"], "")
        self.assertEqual(changed["source_scope"], "UNKNOWN")

    def test_missing_or_corrupt_fact_is_not_fabricated_as_verified_provenance(self):
        recorded = self.capture("Ceramic lantern source must exist")
        path = self.root / "objects" / (recorded["fact_id"] + ".json")
        original = path.read_bytes()
        self.assertEqual(memory.recall(QUERY, tree_root=self.root)[0]["fact_id"], recorded["fact_id"])
        for broken in (b"corrupt source", None):
            if broken is None:
                path.unlink()
            else:
                path.write_bytes(broken)
            with patch.object(memory, "tokens", side_effect=AssertionError("Warm source validation rescored")):
                hit = memory.recall(QUERY, tree_root=self.root)[0]
            self.assertEqual(hit["source_reference"], "BROKEN_FACT_REFERENCE")
            self.assertEqual(hit["fact_id"], "")
            self.assertEqual(hit["source_revision"], "")
        path.write_bytes(original)
        with patch.object(memory, "tokens", side_effect=AssertionError("Restored warm source was rescored")):
            self.assertEqual(memory.recall(QUERY, tree_root=self.root)[0]["fact_id"], recorded["fact_id"])

    def test_content_valid_fact_with_foreign_or_nonstring_scope_has_unknown_provenance(self):
        recorded = self.capture("Ceramic lantern source supported scope only")
        fact = memory.FactStore(self.root).get(recorded["fact_id"])
        for scope in ("FOREIGN_SCOPE", ["WORKSPACE_SHARED"], None):
            with self.subTest(scope_type=type(scope).__name__):
                foreign = replace(fact, scope=scope)
                with memory._locked(self.root):
                    fact_id = memory.FactStore(self.root).append(foreign)
                    index = memory._read_index(self.root)
                    index["lessons"][recorded["lesson_id"]]["fact_id"] = fact_id
                    memory._write_index(self.root, index)
                hit = memory.recall(QUERY, tree_root=self.root)[0]
                self.assertEqual(hit["source_reference"], "BROKEN_FACT_REFERENCE")
                self.assertEqual(hit["source_scope"], "UNKNOWN")
                self.assertEqual(hit["fact_id"], "")
                self.assertEqual(hit["source_revision"], "")

    def test_same_physical_root_alias_reuses_its_snapshot(self):
        self.capture("Ceramic lantern canonical root")
        first = memory.recall(QUERY, tree_root=self.root)
        child = self.root / "holder"
        child.mkdir()
        alias = child / ".."
        with patch.object(memory, "tokens", side_effect=AssertionError("Physical root alias was rescored")):
            self.assertEqual(memory.recall(QUERY, tree_root=alias), first)
        self.assertEqual(len(memory._RECALL_CACHE), 1)

    def test_deleted_or_invalid_index_does_not_replay_a_cached_positive_result(self):
        self.capture("Ceramic lantern current index only")
        self.assertTrue(memory.recall(QUERY, tree_root=self.root))
        path = self.root / memory.INDEX_NAME
        original = path.read_bytes()
        path.unlink()
        self.assertEqual(memory.recall(QUERY, tree_root=self.root), [])
        path.write_bytes(b'{"broken":')
        self.assertEqual(memory.recall(QUERY, tree_root=self.root), [])
        path.write_bytes(original)
        self.assertTrue(memory.recall(QUERY, tree_root=self.root))

    def test_returned_dict_mutations_cannot_poison_cached_support_or_source_revision(self):
        self.capture("Ceramic lantern immutable returned result")
        original = memory.recall(QUERY, tree_root=self.root)
        modified = memory.recall(QUERY, tree_root=self.root)
        modified[0]["support"] = 999
        modified[0]["source_revision"] = "caller replacement"
        self.assertEqual(memory.recall(QUERY, tree_root=self.root), original)

    def test_secret_guard_covers_note_and_outcome_before_any_fact_or_index_io(self):
        for field in ("note", "outcome"):
            for label in ("password", "token", "api_key", "lösenord"):
                with self.subTest(field=field, label=label), patch.object(
                    memory, "FactStore", side_effect=AssertionError("Secret-bearing field reached FactStore")
                ), patch.object(memory, "_locked", side_effect=AssertionError("Secret-bearing field reached index IO")):
                    result = memory.capture(QUERY, tree_root=self.root, force=True,
                                            **{field: label + "=AUTH_SENTINEL"})
                self.assertEqual(result["status"], "SKIPPED")
                self.assertEqual(result["reason"], "SECRET_BLOCKED")
                self.assertEqual(result["action_authority"], "NONE")
                self.assertNotIn("AUTH_SENTINEL", json.dumps(result))
                self.assertFalse(self.root.exists())

    def test_failed_index_publication_keeps_cached_snapshot_then_retry_refreshes(self):
        self.assertEqual(memory.recall(QUERY, tree_root=self.root), [])
        with patch.object(memory, "atomic_replace", side_effect=OSError("fixture publication failure")):
            with self.assertRaisesRegex(OSError, "fixture"):
                self.capture("Ceramic lantern retried source")
        self.assertEqual(memory.recall(QUERY, tree_root=self.root), [])
        self.assertEqual(list(self.root.glob(".memory-index.*")), [])
        recorded = self.capture("Ceramic lantern retried source")
        hit = memory.recall(QUERY, tree_root=self.root)[0]
        self.assertEqual(hit["lesson_id"], recorded["lesson_id"])
        self.assertEqual(hit["support"], 1)
        self.assertEqual(hit["index_revision"], recorded["index_revision"])

    def test_two_process_identical_captures_share_lock_and_preserve_cumulative_support(self):
        workers = [self.worker(), self.worker()]

        def capture_many(worker):
            return [worker.request(self.root, "capture", note="Ceramic lantern same evidence") for _ in range(4)]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(capture_many, workers))
        self.assertTrue(all(row["status"] == "RECORDED" for group in results for row in group))
        self.assertEqual(memory.recall(QUERY, tree_root=self.root)[0]["support"], 8)
        facts = (self.root / "index.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(facts), 1)
        self.budget.check_budget()

    def test_conflicting_lexical_records_are_not_claimed_as_resolved_current_state(self):
        self.capture("Ceramic lantern decision uses red finish")
        self.capture("Ceramic lantern decision uses blue finish")
        hits = memory.recall(QUERY, tree_root=self.root)
        self.assertEqual(len(hits), 2)
        self.assertEqual(len({hit["index_revision"] for hit in hits}), 1)
        self.assertTrue(all(hit["uncertainty"] == "PARAPHRASES_AND_CURRENT_STATE_UNASSESSED" for hit in hits))
        self.assertTrue(all(hit["model_scope"] == "BOUNDED_LEXICAL_MATCHING" for hit in hits))
        self.assertEqual(len(list((self.root / "objects").glob("*.json"))), 2)

    def test_render_preserves_uncertainty_and_marks_truncation_without_exposing_internal_revisions(self):
        recorded = self.capture("Ceramic lantern source " + "long statement " * 20)
        self.capture("Ceramic lantern must not use the unstable coating")
        complete_entries = {"- [semantic] " + hit["statement"]
                            for hit in memory.recall(QUERY, tree_root=self.root)}
        for cap in (80, 200, 320, 400, 900):
            block = memory.render(QUERY, budget=cap, tree_root=self.root)
            self.assertLessEqual(len(block), cap)
            self.assertNotIn(recorded["fact_id"], block)
            self.assertNotIn(recorded["index_revision"], block)
            if block:
                self.assertIn("uncertainty=PARAPHRASES_AND_CURRENT_STATE_UNASSESSED", block)
                self.assertTrue(block.endswith("[/GG LONG MEMORY]"))
                for line in block.splitlines():
                    if line.startswith("- ["):
                        self.assertIn(line, complete_entries)
        self.assertIn("context_truncated=true", memory.render(QUERY, budget=320, tree_root=self.root))
        self.assertIn("omitted_lessons=", memory.render(QUERY, budget=320, tree_root=self.root))

    def test_revision_cache_remains_bounded_across_external_snapshot_changes(self):
        for index in range(70):
            memory.recall("absent ceramic lantern query " + str(index), tree_root=self.root)
        self.assertEqual(len(memory._RECALL_CACHE), 64)
        self.budget.check_budget()

    def test_same_process_clear_cannot_interrupt_saturated_cache_eviction(self):
        entered, release, clear_started, clear_finished = (threading.Event() for _ in range(4))
        errors = []

        class EvictionProbe(dict):
            def __len__(self):
                size = super().__len__()
                if size > 64 and not entered.is_set():
                    entered.set()
                    if not release.wait(timeout=10):
                        raise AssertionError("Eviction fixture was not released")
                return size

        cache = EvictionProbe({(str(index), "revision", "query"): () for index in range(64)})

        def fill():
            try:
                memory.recall(QUERY, tree_root=self.root)
            except BaseException as error:
                errors.append(error)

        def clear():
            clear_started.set()
            try:
                memory._cache_clear()
            except BaseException as error:
                errors.append(error)
            finally:
                clear_finished.set()

        publisher = threading.Thread(target=fill)
        clearer = threading.Thread(target=clear)
        with patch.object(memory, "_RECALL_CACHE", cache):
            try:
                publisher.start()
                self.assertTrue(entered.wait(timeout=10))
                clearer.start()
                self.assertTrue(clear_started.wait(timeout=10))
                self.assertFalse(clear_finished.wait(timeout=0.1), "Cache clear interrupted eviction")
            finally:
                release.set()
                publisher.join(timeout=10)
                if clearer.ident is not None:
                    clearer.join(timeout=10)
            self.assertFalse(publisher.is_alive())
            self.assertFalse(clearer.is_alive())
            self.assertEqual(errors, [])
            self.assertTrue(clear_finished.is_set())
            self.assertLessEqual(len(cache), 64)


if __name__ == "__main__":
    unittest.main()
