"""Repository evidence, bounded reads and target non-execution on real files."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import research_repository as repo
from backend.test_artifact_budget import ArtifactBudget


class RepositoryAuditTests(unittest.TestCase):
    def setUp(self):
        self.budget = self.enterContext(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.root = self.budget.path / "repository"
        self.root.mkdir()

    def tearDown(self):
        self.budget.check_budget()

    def write(self, name, content):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return p

    def test_cross_language_read_set_does_not_execute_and_is_reproducible(self):
        marker = self.budget.path / "executed"
        self.write("main.py", f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
        self.write("render.ts", "export const render = () => 1;\n")
        self.write("kernel.c", "int main(void) { return 1; }\n")
        self.write("src/lib.rs", "pub fn run() {}\n")
        first = repo.audit(self.root, source_url="https://github.com/example/project", source_revision="a" * 40)
        self.assertEqual(first["status"], "AUDIT_READY", first)
        self.assertEqual(first, repo.audit(self.root, source_url="https://github.com/example/project", source_revision="a" * 40))
        self.assertFalse(marker.exists())
        self.assertFalse(first["target_executed"])
        self.assertFalse(first["coverage"]["semantic_review_performed"])
        self.assertFalse(first["coverage"]["whole_repository_reviewed"])
        self.assertEqual(first["revision_provenance"], "CALLER_DECLARED")
        self.assertEqual(set(first["counts"]["languages"]), {"Python", "TypeScript", "C", "Rust"})
        self.assertEqual(first["counts"]["files_read"], 4)
        old = first["read_set_fingerprint"]
        self.write("kernel.c", "int main(void) { return 2; }\n")
        self.assertNotEqual(repo.audit(self.root)["read_set_fingerprint"], old)

    def test_license_scope_is_per_file_and_manifests_are_not_executed(self):
        self.write("LICENSE", "Permission is hereby granted, free of charge, to any person.\n")
        self.write("LICENSE-DOCS", "Creative Commons Attribution-ShareAlike 4.0 International\n")
        self.write("third_party/LICENSE", "Apache License\r\nVersion 2.0, January 2004\r\n")
        self.write("package.json", '{"scripts":{"install":"must not run"},"dependencies":{"x":"*"}}')
        self.write("Cargo.toml", '[package]\nname="source"\n')
        result = repo.audit(self.root)
        self.assertEqual(result["status"], "AUDIT_READY", result)
        licenses = {r["file"]: r["text_hints"] for r in result["licenses"]}
        self.assertEqual(licenses["LICENSE"], ["MIT"])
        self.assertEqual(licenses["LICENSE-DOCS"], ["CC-BY-SA-4.0"])
        self.assertEqual(licenses["third_party/LICENSE"], ["Apache-2.0"])
        self.assertEqual({m["ecosystem"] for m in result["dependency_manifests"]}, {"npm", "Cargo"})
        self.assertNotIn("must not run", json.dumps(result))

    def test_private_and_build_inputs_are_never_opened_or_reported_as_contents(self):
        self.write(".env", "PRIVATE_VALUE_NOT_FOR_REPORT")
        self.write("credentials.py", "PRIVATE_VALUE_NOT_FOR_REPORT")
        self.write("node_modules/dependency.js", "UNSELECTED_DEPENDENCY")
        self.write("target/build.rs", "UNSELECTED_BUILD")
        self.write("secrets/main.py", "PRIVATE_VALUE_NOT_FOR_REPORT")
        self.write("credentials/helper.py", "PRIVATE_VALUE_NOT_FOR_REPORT")
        self.write("source.py", "safe = True\n")
        opened = []
        original = repo._read

        def read(p, *args):
            opened.append(p.relative_to(self.root).as_posix())
            return original(p, *args)

        with patch.object(repo, "_read", side_effect=read):
            result = repo.audit(self.root)
        self.assertEqual(opened, ["source.py"])
        self.assertEqual(result["omissions"]["PRIVATE_OR_HIDDEN_FILE"], 2)
        self.assertEqual(result["omissions"]["EXCLUDED_SUBTREE"], 2)
        self.assertEqual(result["omissions"]["PRIVATE_SUBTREE"], 2)
        self.assertIsNone(result["coverage"]["excluded_subtree_file_counts"])
        self.assertNotIn("PRIVATE_VALUE_NOT_FOR_REPORT", json.dumps(result))

    def test_entry_budget_counts_empty_and_excluded_directories(self):
        for name in ("a", "b", "node_modules", ".hidden"):
            (self.root / name).mkdir()
        self.write("z.py", "x=1\n")
        with patch.object(repo, "MAX_ENTRIES", 2):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE", result)
        self.assertFalse(result["coverage"]["selected_scope_read"])
        self.assertIn("ENTRY_OR_TIME_LIMIT", result["omissions"])

    def test_file_byte_and_report_limits_do_not_claim_full_coverage(self):
        self.write("a.py", "a" * 16)
        self.write("b.py", "x=1\n")
        with patch.object(repo, "MAX_FILE_BYTES", 8):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual([x["file"] for x in result["files"]], ["b.py"])
        self.assertEqual(result["counts"]["bytes_read"], 4)
        with patch.object(repo, "MAX_FILES", 1):
            self.assertEqual(repo.audit(self.root)["status"], "INCOMPLETE")
        with patch.object(repo, "MAX_TOTAL_BYTES", 3):
            self.assertEqual(repo.audit(self.root)["status"], "INCOMPLETE")
        with patch.object(repo, "MAX_REPORT_BYTES", 32):
            result = repo.audit(self.root)
        self.assertEqual(result["reason"], "REPOSITORY_REPORT_SIZE_LIMIT")
        self.assertNotIn("files", result)

    def test_binary_invalid_utf8_and_hard_links_are_explicit_omissions(self):
        self.write("binary.py", b"PRIVATE_LITERAL\0")
        self.write("encoding.py", b"PRIVATE_LITERAL\xff")
        linked = self.write("linked.py", "outside alias\n")
        alias = self.budget.path / "alias.py"
        os.link(linked, alias)
        try:
            result = repo.audit(self.root)
        finally:
            alias.unlink()
        self.assertEqual(result["status"], "INCOMPLETE", result)
        self.assertEqual(result["counts"]["files_read"], 0)
        self.assertIn("UnicodeDecodeError", result["omissions"])
        self.assertIn("REGULAR_SINGLE_LINK_FILE_REQUIRED", result["omissions"])
        self.assertNotIn("PRIVATE_LITERAL", json.dumps(result))

    def test_replaced_file_is_rejected_before_becoming_a_read_set_entry(self):
        source = self.write("changing.py", "before = 1\n")
        original = repo.secure_open

        def changed(p, flags):
            fd = original(p, flags)
            source.write_text("changed = 12345\n", encoding="utf-8")
            return fd

        with patch.object(repo, "secure_open", side_effect=changed):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE", result)
        self.assertEqual(result["counts"]["files_read"], 0)
        self.assertIn("REPOSITORY_FILE_CHANGED", result["omissions"])

    def test_linked_root_and_linked_entry_are_not_followed(self):
        source = self.write("main.py", "x=1\n")
        original = repo.is_link
        with patch.object(repo, "is_link", side_effect=lambda p: Path(p) == self.root or original(p)):
            self.assertEqual(repo.audit(self.root)["reason"], "LINKED_REPOSITORY_REJECTED")
        with patch.object(repo, "is_link", side_effect=lambda p: Path(p) == source or original(p)):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["counts"]["files_read"], 0)
        self.assertIn("LINKED_ENTRY", result["omissions"])

    def test_cancellation_and_time_limit_keep_unfinished_work_explicit(self):
        self.write("main.py", "x=1\n")
        self.assertEqual(repo.audit(self.root, cancelled=lambda: True)["status"], "CANCELLED")
        calls = 0

        def cancel_during_read():
            nonlocal calls
            calls += 1
            return calls >= 3

        self.assertEqual(repo.audit(self.root, cancelled=cancel_during_read)["status"], "CANCELLED")
        with patch.object(repo, "MAX_SECONDS", 0):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIn("TIME_LIMIT", result["omissions"])

    def test_bad_target_and_metadata_never_launch_or_read_a_project(self):
        for target in ("https://example.test/repo", "../outside", self.root / "missing"):
            self.assertEqual(repo.audit(target)["status"], "ERROR")
        self.assertEqual(repo.audit(self.root, source_url="https://user:private@example.test/repo")["reason"], "REPOSITORY_SOURCE_URL_INVALID")
        self.assertEqual(repo.audit(self.root, source_revision="branch-name")["reason"], "REPOSITORY_REVISION_INVALID")

    def test_final_read_cannot_publish_success_after_deadline_or_cancellation(self):
        self.write("last.py", "x=1\n")
        clock = [0.0]
        cancelled = [False]
        original = repo._read

        def overdue(*args):
            result = original(*args)
            clock[0] = repo.MAX_SECONDS + 1
            return result

        with patch.object(repo.time, "monotonic", side_effect=lambda: clock[0]), patch.object(repo, "_read", side_effect=overdue):
            result = repo.audit(self.root)
        self.assertEqual(result["status"], "INCOMPLETE", result)
        self.assertFalse(result["coverage"]["selected_scope_read"])
        self.assertIn("TIME_LIMIT", result["omissions"])

        def interrupted(*args):
            result = original(*args)
            cancelled[0] = True
            return result

        with patch.object(repo, "_read", side_effect=interrupted):
            result = repo.audit(self.root, cancelled=lambda: cancelled[0])
        self.assertEqual(result["status"], "CANCELLED")
        self.assertNotIn("files", result)


if __name__ == "__main__":
    unittest.main()
