"""Explicit, source-bound subject state through the existing memory entry points."""
from __future__ import annotations

from contextlib import ExitStack
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import application_paths, long_memory as memory
from backend import thought_desk
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
CHILD = """
import json
from pathlib import Path
import sys
from backend import gpt_memory_commands as commands
commands.GROK_WORKSPACE_MEMORY = Path(sys.argv[1])
commands.ROOT = Path(sys.argv[1]) / 'legacy'
print(json.dumps(commands.run(sys.argv[2])))
"""


class LongMemoryStateTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-memory-state-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.root = self.budget.path / "memory"
        self.mirror = self.budget.path / "shared-notes"
        self.contexts.enter_context(patch.dict(os.environ, {"GG_LONG_MEMORY_ROOT": str(self.root)}))
        # private_runtime_path during the first commands import must only see
        # this fixture's state, never a running user's migration pointers.
        with patch.object(application_paths, "STATE_ROOT", self.budget.path / "state"):
            self.commands = importlib.import_module("backend.gpt_memory_commands")
        self.contexts.enter_context(patch.multiple(self.commands, GROK_WORKSPACE_MEMORY=self.mirror,
                                                  ROOT=self.budget.path / "legacy"))
        memory._cache_clear()
        self.addCleanup(memory._cache_clear)

    def change(self, action="ADD", value="red", *, subject="Lantern finish", source_id="fixture:notes",
               source_text=None, assertion="VALUE", **values):
        text = source_text if source_text is not None else "Notebook header\n" + (value or action) + "\n"
        return memory.maintain(action, subject, statement=value, source_text=text, source_id=source_id,
                               line_start=2, line_end=2, assertion=assertion, tree_root=self.root, **values)

    def state(self, *, subject="Lantern finish", history=False):
        return memory.subject_state(subject, tree_root=self.root, history=history)

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def external_command(self, command):
        environment = dict(os.environ)
        environment.update(GG_DESKTOP_STATE_ROOT=str(self.budget.path / "child-state"),
                           GG_LONG_MEMORY_ROOT=str(self.root), TEMP=str(self.budget.path), TMP=str(self.budget.path),
                           PYTHONDONTWRITEBYTECODE="1")
        run = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", CHILD, str(self.mirror), command],
                             cwd=PROJECT, env=environment, capture_output=True, text=True, encoding="utf-8",
                             timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_add_and_update_keep_stable_subject_and_committed_source_history(self):
        first = self.change(value="red")
        second = self.change("UPDATE", "blue")
        self.assertEqual((first["status"], second["operation"]), ("COMMITTED", "UPDATE"))
        result = self.state(history=True)
        self.assertEqual(result["state"]["state_status"], "CURRENT")
        self.assertEqual(result["state"]["statement"], "blue")
        self.assertEqual([entry["statement"] for entry in result["history"]], ["red", "blue"])
        self.assertTrue(result["history_complete"])
        latest = memory.FactStore(self.root).get(second["affected_facts"][0])
        self.assertEqual(latest.supersedes, tuple(first["affected_facts"]))
        self.assertEqual(latest.key, memory.FactStore(self.root).get(first["affected_facts"][0]).key)
        self.assertEqual(latest.scope, "WORKSPACE_SHARED")

    def test_exact_stored_crlf_lines_and_declared_origin_are_not_external_verification(self):
        text = "Notebook header\r\nThe current colour is red.\r\nEnd."
        result = self.change(value="red", source_text=text)
        source = result["state"]
        self.assertEqual(source["source_quote"], "The current colour is red.\r\n")
        self.assertEqual((source["source_line_start"], source["source_line_end"]), (2, 2))
        self.assertEqual(source["source_revision"], memory._sha(text))
        self.assertEqual(source["origin_verification"], "DECLARED_ONLY")
        stored = memory.FactStore(self.root).get(result["affected_facts"][0]).value["source"]
        self.assertEqual(stored["source_text"], text)
        self.assertEqual(stored["verification"], "STORED_CONTENT_MATCH")

    def test_identical_evidence_is_noop_across_motors_without_support_or_disk_change(self):
        first = self.change(motor="GROK_TUI")
        before = self.files()
        again = self.change(motor="GPT_TUI")
        explicit = memory.maintain("NOOP", "Lantern finish", tree_root=self.root)
        self.assertEqual((again["status"], explicit["status"]), ("NOOP", "NOOP"))
        self.assertEqual(again["index_revision"], first["index_revision"])
        self.assertEqual(self.files(), before)
        self.assertEqual(memory.recall("Lantern finish", tree_root=self.root)[0]["support"], 1)

    def test_same_value_new_evidence_merges_without_inventing_independent_external_sources(self):
        first = self.change()
        second = self.change(source_id="fixture:second-declared-note")
        self.assertEqual(second["operation"], "MERGE")
        self.assertEqual(second["state"]["state_status"], "CURRENT")
        hit = memory.recall("Lantern finish", tree_root=self.root)[0]
        self.assertEqual(hit["support"], 2)
        self.assertEqual(hit["support_basis"], "DISTINCT_STORED_EVIDENCE")
        self.assertEqual(len(self.state(history=True)["history"]), 2)
        self.assertEqual(memory.FactStore(self.root).get(second["affected_facts"][0]).supersedes,
                         tuple(first["affected_facts"]))

    def test_update_of_identical_already_current_value_and_evidence_is_noop(self):
        first = self.change()
        before = self.files()
        result = self.change("UPDATE", "red", motor="GPT_TUI")
        self.assertEqual(result["status"], "NOOP")
        self.assertEqual(result["index_revision"], first["index_revision"])
        self.assertEqual(self.files(), before)
        self.assertEqual(len(self.state(history=True)["history"]), 1)

    def test_parallel_conflicting_heads_are_state_unknown_until_explicit_update(self):
        self.change(value="red")
        self.change(value="blue", source_id="fixture:new-observation")
        result = self.state()
        self.assertEqual(result["state"]["state_status"], "STATE?")
        self.assertEqual(result["state"]["last_clear_statement"], "red")
        self.assertIn("CONFLICTING_HEADS", result["state"]["state_reason"])
        self.assertTrue(any(row["statement"] == "blue" for row in result["state"]["uncertain_evidence"]))
        resolved = self.change("UPDATE", "green", source_id="fixture:clear-decision")
        self.assertEqual(resolved["state"]["state_status"], "CURRENT")
        self.assertEqual(resolved["state"]["statement"], "green")
        self.assertEqual(resolved["state"]["uncertain_evidence"], [])

    def test_later_uncertain_source_travels_with_last_clear_value_in_both_prompt_paths(self):
        self.change(value="red")
        self.change(value="aqua", source_text="Notebook header\nMaybe the finish changed to aqua?\n",
                    assertion="POSSIBLE_CHANGE")
        hits = memory.recall("aqua", tree_root=self.root)
        self.assertEqual(hits[0]["state_status"], "STATE?")
        self.assertEqual(hits[0]["last_clear_statement"], "red")
        self.assertIn("Maybe the finish changed to aqua?", hits[0]["uncertain_evidence"][0]["source_quote"])
        block = memory.render("aqua", budget=1500, tree_root=self.root)
        panel = thought_desk._memory("aqua")
        for text in (block, panel["hits"][0]):
            self.assertIn("STATE?", text)
            self.assertIn("red", text)
            self.assertIn("Maybe the finish changed to aqua?", text)
            self.assertIn("lines 2-2", text)
        small = memory.render("aqua", budget=350, tree_root=self.root)
        self.assertIn("omitted_lessons=1", small)
        self.assertNotIn("- [semantic] CURRENT", small)
        self.assertNotIn("last clear value: red", small)

    def test_first_uncertain_observation_without_clear_value_survives_both_prompt_paths(self):
        self.change(value="aqua", assertion="POSSIBLE_CHANGE")
        hit = memory.recall("aqua", tree_root=self.root)[0]
        self.assertEqual(hit["state_status"], "STATE?")
        self.assertEqual(hit["last_clear_statement"], "")
        panel = thought_desk._memory("aqua")
        self.assertEqual(panel["count"], 1)
        for text in (memory.render("aqua", budget=1500, tree_root=self.root), panel["hits"][0]):
            self.assertIn("STATE?", text)
            self.assertIn("last clear value: UNKNOWN", text)
            self.assertIn("aqua", text)
            self.assertNotIn("CURRENT Lantern", text)

    def test_interleaved_identical_uncertain_evidence_is_noop_without_duplicate_pending_history(self):
        for assertion in ("POSSIBLE_CHANGE", "CONTRADICTION"):
            subject = "Finish " + assertion
            self.change(subject=subject, value="red")
            self.change(subject=subject, value="blue", assertion=assertion)
            self.change(subject=subject, value="green", assertion=assertion)
            before = self.files()
            snapshot = self.state(subject=subject, history=True)
            again = self.change(subject=subject, value="blue", assertion=assertion, motor="GPT_TUI")
            self.assertEqual(again["status"], "NOOP")
            self.assertEqual(again["index_revision"], snapshot["index_revision"])
            self.assertEqual(self.files(), before)
            self.assertEqual(self.state(subject=subject, history=True), snapshot)
            self.assertEqual(len(snapshot["pending"]), 2)

    def test_long_subject_cannot_consume_later_active_state_value_features(self):
        subject = "amber bronze copper denim ebony floral golden hazel indigo jade khaki lavender magenta navy ochre plum"
        self.change(subject=subject, value="red")
        self.change(subject=subject, value="aquamarine", assertion="POSSIBLE_CHANGE")
        hit = memory.recall("aquamarine", tree_root=self.root)[0]
        self.assertEqual(hit["state_status"], "STATE?")
        self.assertEqual(hit["last_clear_statement"], "red")
        self.assertEqual(hit["uncertain_evidence"][0]["statement"], "aquamarine")
        self.assertEqual(self.state(subject=subject)["subject_key"], subject)

    def test_delete_is_a_tombstone_excluded_from_recall_and_working_but_history_remains(self):
        self.change()
        deleted = self.change("DELETE", "", source_id="fixture:withdrawal")
        self.assertEqual(deleted["state"]["state_status"], "INACTIVE")
        self.assertEqual(memory.recall("Lantern finish", tree_root=self.root), [])
        summary = memory.consolidate(tree_root=self.root)
        self.assertNotIn("red", Path(summary["path"]).read_text(encoding="utf-8"))
        history = self.state(history=True)["history"]
        self.assertEqual([entry["operation"] for entry in history], ["ADD", "DELETE"])
        self.assertEqual(len(list((self.root / "objects").glob("*.json"))), 2)
        restored = self.change("ADD", "blue", source_id="fixture:new-explicit-add")
        self.assertEqual(restored["state"]["state_status"], "CURRENT")
        self.assertEqual(len(self.state(history=True)["history"]), 3)

    def test_capacity_does_not_drop_history_or_tombstones_and_noop_still_works(self):
        with patch.object(memory, "MAX_STATE_HISTORY", 2):
            self.change()
            self.change("UPDATE", "blue")
            before = self.files()
            rejected = self.change("UPDATE", "green")
            self.assertEqual(rejected["reason"], "HISTORY_CAPACITY_NO_HISTORY_DROPPED")
            self.assertEqual(self.change("UPDATE", "blue")["status"], "NOOP")
            self.assertEqual(self.files(), before)
        self.change("DELETE", "")
        with patch.object(memory, "MAX_LESSONS", 2):
            for number in range(4):
                memory.capture("Legacy filler notebook " + str(number), tree_root=self.root, force=True)
        self.assertEqual(self.state()["state"]["state_status"], "INACTIVE")
        self.assertEqual(len(self.state(history=True)["history"]), 3)

    def test_stale_revision_and_wrong_head_targets_cannot_mutate_committed_state(self):
        first = self.change()
        self.change(source_id="fixture:additional-evidence")
        before = self.files()
        stale = self.change("UPDATE", "blue", expected_index_revision=first["index_revision"])
        wrong = self.change("UPDATE", "blue", targets=["fact-" + "a" * 64])
        self.assertEqual((stale["reason"], wrong["reason"]), ("INDEX_CHANGED", "HEAD_CHANGED"))
        self.assertEqual(self.files(), before)

    def test_failed_publication_orphan_is_not_committed_history_and_retry_is_idempotent(self):
        self.change()
        with patch.object(memory, "atomic_replace", side_effect=OSError("fixture pre-publish")):
            failed = self.change("UPDATE", "blue")
        self.assertEqual(failed["status"], "ERROR")
        self.assertEqual(self.state()["state"]["statement"], "red")
        self.assertEqual([entry["statement"] for entry in self.state(history=True)["history"]], ["red"])
        self.assertEqual(len(list((self.root / "objects").glob("*.json"))), 2)
        self.assertEqual(self.change("UPDATE", "blue")["status"], "COMMITTED")
        self.assertEqual(len(self.state(history=True)["history"]), 2)
        self.assertEqual(len(list((self.root / "objects").glob("*.json"))), 2)

    def test_exception_after_index_replace_reports_actual_commit(self):
        self.change()
        replace = memory.atomic_replace
        def after(source, target):
            replace(source, target)
            raise OSError("fixture post-publish")
        with patch.object(memory, "atomic_replace", side_effect=after):
            result = self.change("UPDATE", "blue")
        self.assertEqual(result["status"], "COMMITTED")
        self.assertEqual(result["warning"], "PUBLISHED_AFTER_IO_WARNING")
        self.assertEqual(self.state()["state"]["statement"], "blue")

    def test_source_secret_quote_mismatch_and_bad_line_span_are_rejected_before_io(self):
        cases = [dict(source_text="password=AUTH_SENTINEL"), dict(source_id="token=AUTH_SENTINEL"),
                 dict(statement="secret=AUTH_SENTINEL"), dict(quote="not the saved line"), dict(line_start=99)]
        for values in cases:
            arguments = dict(statement="red", source_text="Header\nred\n", source_id="fixture:notes", line_start=2, line_end=2)
            arguments.update(values)
            with patch.object(memory, "_locked", side_effect=AssertionError("Invalid evidence reached IO")):
                result = memory.maintain("ADD", "Lantern finish", tree_root=self.root, **arguments)
            self.assertEqual(result["status"], "REJECTED")
            self.assertNotIn("AUTH_SENTINEL", json.dumps(result))
            self.assertFalse(self.root.exists())

    def test_warm_state_cache_revalidates_source_and_returned_nested_metadata_is_owned(self):
        self.change()
        uncertain = self.change(value="aqua", assertion="POSSIBLE_CHANGE")
        hit = memory.recall("Lantern finish", tree_root=self.root)[0]
        hit["uncertain_evidence"][0]["source_quote"] = "caller edit"
        hit["last_clear_evidence"]["source_quote"] = "caller edit"
        hit["matched_terms"].append("caller edit")
        again = memory.recall("Lantern finish", tree_root=self.root)[0]
        self.assertNotIn("caller edit", json.dumps(again))
        history = self.state(history=True)
        history["history"][0]["source_quote"] = "caller edit"
        self.assertNotIn("caller edit", json.dumps(self.state(history=True)))
        path = self.root / "objects" / (uncertain["affected_facts"][0] + ".json")
        path.unlink()
        current = memory.recall("Lantern finish", tree_root=self.root)[0]
        self.assertEqual(current["state_status"], "STATE?")
        self.assertIn("SOURCE_UNAVAILABLE", current["state_reason"])

    def test_subject_identity_is_not_accent_folding_or_partial_search_identity(self):
        self.change(subject="résumé", value="first")
        self.change(subject="resume", value="second")
        self.assertEqual(self.state(subject="RE\u0301SUME\u0301")["state"]["statement"], "first")
        self.assertEqual(self.state(subject="resume")["state"]["statement"], "second")
        self.change("UPDATE", "third", subject="resume")
        self.assertEqual(self.state(subject="résumé")["state"]["statement"], "first")

    def test_missing_all_state_sources_never_claims_a_quote_was_checked(self):
        added = self.change()
        memory.recall("Lantern finish", tree_root=self.root)
        (self.root / "objects" / (added["affected_facts"][0] + ".json")).unlink()
        hit = memory.recall("Lantern finish", tree_root=self.root)[0]
        for text in (memory.describe_hit(hit), memory.render("Lantern finish", tree_root=self.root),
                     thought_desk._memory("Lantern finish")["hits"][0],
                     self.commands.run("/memory Lantern finish")):
            self.assertIn("stored source unavailable", text)
            self.assertNotIn("quote checked", text)
            self.assertNotIn("quotes checked", text)
            self.assertNotIn("CURRENT Lantern", text)

    def test_existing_plain_remember_preserves_old_notes_and_publishes_safe_mirror_after_commit(self):
        self.mirror.mkdir()
        target = self.mirror / "MEMORY.md"
        target.write_text("# Existing user notes\nKeep this original note.\n", encoding="utf-8")
        result = self.commands.run("/remember The lantern workshop uses a matte finish")
        self.assertIn("remembered", result)
        self.assertIn("CURRENT", result)
        text = target.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Existing user notes\nKeep this original note.\n"))
        self.assertIn("- The lantern workshop uses a matte finish", text)
        again = self.commands.run("/remember The lantern workshop uses a matte finish")
        self.assertIn("NOOP", again)
        self.assertEqual(target.read_text(encoding="utf-8"), text)
        inspected = self.commands.run("/memory The lantern workshop uses a matte finish")
        self.assertIn("CURRENT", inspected)
        self.assertNotIn("note:", inspected)
        self.assertIn("stored source", inspected)

    def test_command_operations_reach_state_api_without_changing_legacy_notes(self):
        self.mirror.mkdir()
        target = self.mirror / "MEMORY.md"
        target.write_text("Existing notes\n", encoding="utf-8")
        for command in ("--add finish = red", "--maybe finish = aqua", "--update finish = blue", "--delete finish", "--noop finish"):
            result = self.commands.run("/remember " + command)
            self.assertIn("remembered", result)
        self.assertEqual(target.read_text(encoding="utf-8"), "Existing notes\n")
        inspected = self.commands.run("/memory history finish")
        self.assertIn("INACTIVE", inspected)
        self.assertIn("DELETE", inspected)
        self.assertIn("red", inspected)
        self.assertIn("aqua", inspected)
        self.assertNotIn("fact-", inspected)

    def test_command_rejection_never_writes_mirror_or_false_success(self):
        with patch.object(self.commands, "_write_root", side_effect=AssertionError("Rejected note reached mirror")):
            result = self.commands.run("/remember password=AUTH_SENTINEL")
        self.assertIn("rejected", result)
        self.assertNotIn("remembered", result)
        self.assertNotIn("AUTH_SENTINEL", result)
        self.assertFalse(self.root.exists())
        with patch.object(memory, "_write_index", side_effect=OSError("fixture failed canonical publish")), patch.object(
            self.commands, "_mirror_remember", side_effect=AssertionError("Uncommitted state reached mirror")
        ):
            result = self.commands.run("/remember ordinary lantern note")
        self.assertNotIn("remembered", result)
        self.assertIn("PUBLICATION_FAILED", result)

    def test_command_reports_canonical_commit_when_legacy_mirror_fails(self):
        note = "A durable lantern workshop note"
        with patch.object(self.commands, "_mirror_remember", side_effect=OSError("fixture mirror failure")):
            result = self.commands.run("/remember " + note)
        self.assertIn("canonically saved", result)
        self.assertIn("mirror could not be updated", result)
        self.assertEqual(memory.subject_state("note:" + memory._sha(note), tree_root=self.root)["state"]["state_status"], "CURRENT")
        self.assertFalse((self.mirror / "MEMORY.md").exists())

    def test_two_process_command_updates_refresh_warm_recall_and_share_plain_note_mirror(self):
        self.assertIn("remembered", self.external_command("/remember --add finish = red"))
        self.assertEqual(memory.recall("finish", tree_root=self.root)[0]["statement"], "red")
        self.assertIn("remembered", self.external_command("/remember --update finish = blue"))
        current = memory.recall("finish", tree_root=self.root)[0]
        self.assertEqual((current["state_status"], current["statement"]), ("CURRENT", "blue"))
        self.commands.run("/remember First shared lantern note")
        self.external_command("/remember Second shared lantern note")
        text = (self.mirror / "MEMORY.md").read_text(encoding="utf-8")
        self.assertIn("First shared lantern note", text)
        self.assertIn("Second shared lantern note", text)
        self.assertIn("blue", self.external_command("/memory finish"))
        self.budget.check_budget()

    def test_legacy_v1_reader_roundtrip_keeps_nested_committed_state(self):
        self.change()
        self.change("UPDATE", "blue")
        path = self.root / memory.INDEX_NAME
        payload = json.loads(path.read_text(encoding="utf-8"))
        legacy = {"schema": memory.INDEX_SCHEMA, "lessons": payload["lessons"],
                  "posting": payload["posting"], "order": payload["order"]}
        memory._write_index(self.root, legacy)
        self.assertEqual(self.state()["state"]["statement"], "blue")
        self.assertEqual(len(self.state(history=True)["history"]), 2)

    def test_zero_lexical_hit_does_not_claim_complete_absence_of_memory(self):
        self.change()
        block = memory.render("unrelated paraphrase without any lexical overlap", tree_root=self.root)
        self.assertIn("NO_LEXICAL_HIT_NOT_PROOF_OF_NO_MEMORY", block)
        self.assertNotIn("CURRENT", block)


if __name__ == "__main__":
    unittest.main()
