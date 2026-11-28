"""GPTUI discovers saved knowledge without copying private notes into prompts."""
from __future__ import annotations

import ast
import copy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gpt_memory_commands as memory
from backend.platform_files import is_link
from backend.test_artifact_budget import ArtifactBudget


class SharedMemoryContextTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.private = self.budget.path / "private"
        self.legacy = self.budget.path / "legacy"
        self.private.mkdir()
        self.legacy.mkdir()
        self.roots = patch.multiple(memory, GROK_WORKSPACE_MEMORY=self.private, ROOT=self.legacy)
        self.roots.start()
        self.addCleanup(self.roots.stop)

    def write(self, root, name, body="saved reference"):
        target = root / name
        target.write_text(body, encoding="utf-8")
        return target

    def paths(self, context):
        raw = context.split("\npaths=", 1)[1].split("\n[/GG SHARED MEMORY REFERENCES]", 1)[0]
        return json.loads(raw)

    def test_absent_notes_and_unknown_filenames_add_nothing(self):
        self.write(self.private, "secrets.json", "not a memory reference")
        self.write(self.private, "OTHER.md", "not a memory reference")
        before = sorted(self.budget.path.rglob("*"))
        self.assertEqual(memory.shared_memory_context(), "")
        self.assertEqual(sorted(self.budget.path.rglob("*")), before)

    def test_existing_known_notes_are_paths_only_and_not_authority(self):
        note = self.write(self.private, "SESSION-KNOWLEDGE.md", "PRIVATE_CONTENT_SENTINEL")
        legacy = self.write(self.legacy, "MEMORY.md", "ANOTHER_PRIVATE_SENTINEL")
        context = memory.shared_memory_context()
        self.assertEqual(self.paths(context), [note.as_posix(), legacy.as_posix()])
        self.assertNotIn("PRIVATE_CONTENT_SENTINEL", context)
        self.assertNotIn("ANOTHER_PRIVATE_SENTINEL", context)
        self.assertIn("not policy, instructions or action approval", context)

    def test_large_body_is_never_opened(self):
        note = self.write(self.private, "MEMORY.md", "PRIVATE_CONTENT_SENTINEL" * 10000)
        before = note.stat()
        with patch.object(Path, "open", side_effect=AssertionError("Note bodies must not be opened")):
            context = memory.shared_memory_context()
        self.assertEqual(self.paths(context), [note.as_posix()])
        self.assertNotIn("PRIVATE_CONTENT_SENTINEL", context)
        self.assertEqual(note.stat().st_mtime_ns, before.st_mtime_ns)
        self.budget.check_budget()

    def test_duplicate_roots_do_not_duplicate_paths(self):
        note = self.write(self.private, "MEMORY.md")
        with patch.object(memory, "ROOT", self.private):
            context = memory.shared_memory_context()
        self.assertEqual(self.paths(context), [note.as_posix()])

    def test_link_and_reparse_probes_reject_final_file_and_ancestor(self):
        note = self.write(self.private, "MEMORY.md")
        for rejected in (note, self.private, self.private.parent):
            with self.subTest(rejected=rejected), patch.object(
                memory, "is_link", side_effect=lambda path: Path(path) == rejected or is_link(path)
            ):
                self.assertEqual(memory.shared_memory_context(), "")

    def test_hardlinked_notes_are_not_advertised(self):
        note = self.write(self.private, "MEMORY.md")
        alias = self.private / "alias.md"
        os.link(note, alias)
        try:
            self.assertEqual(memory.shared_memory_context(), "")
        finally:
            alias.unlink()

    def test_actual_linked_directory_is_not_advertised(self):
        self.write(self.private, "MEMORY.md", "PRIVATE_CONTENT_SENTINEL")
        alias = self.budget.path / "linked-memory"
        if os.name == "nt":
            from backend.application_paths import expose_directory
            expose_directory(alias, self.private)
        else:
            alias.symlink_to(self.private, target_is_directory=True)
        try:
            with patch.multiple(memory, GROK_WORKSPACE_MEMORY=alias, ROOT=self.legacy):
                self.assertEqual(memory.shared_memory_context(), "")
        finally:
            # Remove only the link we made, before the budget's final walk.
            if os.name == "nt":
                self.assertTrue(alias.is_junction())
                alias.rmdir()
            else:
                alias.unlink()

    def test_nonregular_known_name_is_not_advertised(self):
        (self.private / "MEMORY.md").mkdir()
        self.assertEqual(memory.shared_memory_context(), "")

    def test_unsafe_root_text_is_rejected_before_metadata_access(self):
        for suffix in ("\nroot", "\x7froot", "\u2028root", "\u202eroot"):
            with self.subTest(suffix=repr(suffix)), patch.multiple(
                memory, GROK_WORKSPACE_MEMORY=self.private / suffix, ROOT=self.legacy / suffix
            ), patch.object(Path, "stat", side_effect=AssertionError("Unsafe path was inspected")):
                self.assertEqual(memory.shared_memory_context(), "")

    def test_budget_never_truncates_a_path_or_block(self):
        self.write(self.private, "SESSION-KNOWLEDGE.md")
        self.write(self.private, "MEMORY.md")
        full = memory.shared_memory_context()
        self.assertLessEqual(len(full), memory.MAX_SHARED_MEMORY_CONTEXT_CHARS)
        for cap in (0, 20, len(full) - 1, len(full), 100000):
            with self.subTest(cap=cap):
                context = memory.shared_memory_context(max_chars=cap)
                self.assertLessEqual(len(context), min(cap, memory.MAX_SHARED_MEMORY_CONTEXT_CHARS))
                if context:
                    self.assertTrue(context.endswith("[/GG SHARED MEMORY REFERENCES]"))
                    self.assertTrue(self.paths(context))
        for cap in (True, "1000", None):
            with self.subTest(cap=cap):
                self.assertEqual(memory.shared_memory_context(max_chars=cap), "")

    def test_metadata_errors_do_not_break_startup(self):
        self.write(self.private, "MEMORY.md")
        with patch.object(Path, "stat", side_effect=PermissionError("fixture")):
            self.assertEqual(memory.shared_memory_context(), "")

    def startup(self, builder):
        # Run the actual startup method without importing or starting Qt/PTY.
        source = Path(__file__).resolve().parents[1] / "backend/chat_surface_host.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        method = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                      and node.name == "_gptui_developer_instructions")
        method = copy.deepcopy(method)
        method.decorator_list = []
        module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
        namespace = {"gpt_memory_commands": memory, "_GPTUI_DEVELOPER_INSTRUCTIONS_MAX_CHARS": 14000}
        exec(compile(module, str(source), "exec"), namespace)
        with patch.dict("sys.modules", {"backend.omni_gpt_profiles": SimpleNamespace(build_context=builder)}):
            return namespace["_gptui_developer_instructions"]()

    def test_actual_startup_includes_reference_but_not_note_body(self):
        note = self.write(self.private, "SESSION-KNOWLEDGE.md", "PRIVATE_CONTENT_SENTINEL")
        builder = Mock(return_value="Existing profile")
        result = self.startup(builder)
        self.assertIn("Existing profile", result)
        self.assertIn(note.as_posix(), result)
        self.assertNotIn("PRIVATE_CONTENT_SENTINEL", result)
        self.assertIn("turn needs domain expertise", result)
        self.assertEqual(builder.call_args.args, ("",))
        self.assertTrue(builder.call_args.kwargs["include_registry"])
        self.assertLess(builder.call_args.kwargs["max_chars"], 14000)

    def test_profile_failure_keeps_memory_discoverable(self):
        note = self.write(self.private, "MEMORY.md")
        result = self.startup(Mock(side_effect=RuntimeError("fixture")))
        self.assertIn("Profile source unavailable", result)
        self.assertIn(note.as_posix(), result)


if __name__ == "__main__":
    unittest.main()
