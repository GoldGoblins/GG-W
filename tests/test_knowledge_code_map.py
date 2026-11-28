"""Real AST maps, cache import, source boundaries and no target execution."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import knowledge_atlas as atlas, knowledge_code_map as code


class KnowledgeCodeMapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gg-code-map-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.root = self.base / "state"

    def write(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_reproducible_structure_does_not_execute_target(self):
        marker = self.base / "must-not-exist.txt"
        self.write("a.py", "import b\nfrom pathlib import Path\nPath(" + repr(str(marker)) + ").write_text('executed')\nclass Rotor:\n    def spin(self):\n        return 3\n")
        self.write("b.py", "def helper():\n    return 7\n")
        first = code.build(self.project)
        self.assertEqual(first["status"], "MAP_READY", first)
        self.assertEqual(first, code.build(self.project))
        self.assertFalse(marker.exists())
        self.assertFalse(first["target_executed"])
        self.assertEqual(first["model_calls"], 0)
        self.assertEqual(first["counts"]["files"], 2)
        self.assertEqual(first["counts"]["definitions"], 3)
        self.assertEqual(first["edges"][0]["source"], "a.py")
        self.assertEqual(first["edges"][0]["target"], "b.py")

    def test_relative_conditional_and_local_import_locations(self):
        self.write("pkg/__init__.py", "")
        self.write("pkg/other.py", "VALUE=1\n")
        self.write("pkg/feature.py", "if False:\n    from . import other\ndef run():\n    from project.pkg import other\nfrom ... import other\n")
        result = code.build(self.project)
        rows = {m["file"]: m for m in result["modules"]}
        imports = rows["pkg/feature.py"]["imports"]
        self.assertEqual(imports[0]["resolved_file"], "pkg/other.py")
        self.assertTrue(imports[0]["conditional"])
        self.assertEqual(imports[0]["line"], 2)
        self.assertEqual(imports[1]["scope"], "run")
        self.assertEqual(imports[1]["resolved_file"], "pkg/other.py")
        self.assertEqual(imports[2]["resolved_file"], "")
        self.assertEqual(imports[2]["resolution"], "RELATIVE_IMPORT_OUTSIDE_SCOPE")

    def test_syntax_errors_are_explicit_without_leaking_source_text(self):
        self.write("good.py", "x=1\n")
        self.write("bad.py", "def broken( secret_literal\n")
        result = code.build(self.project)
        self.assertEqual(result["status"], "MAP_INCOMPLETE")
        self.assertEqual(result["parse_errors"][0]["file"], "bad.py")
        self.assertNotIn("secret_literal", str(result))

    def test_hard_limits_and_cancellation_do_not_return_partial_maps(self):
        self.write("a.py", "x=1\n")
        self.write("b.py", "x=2\n")
        with patch.object(code, "MAX_FILES", 1):
            self.assertEqual(code.build(self.project)["reason"], "CODE_MAP_FILE_LIMIT")
        with patch.object(code, "MAX_FILE_BYTES", 2):
            self.assertEqual(code.build(self.project)["reason"], "CODE_MAP_FILE_SIZE_LIMIT")
        with patch.object(code, "MAX_OUTPUT_BYTES", 20):
            self.assertEqual(code.build(self.project)["reason"], "CODE_MAP_OUTPUT_LIMIT")
        self.assertEqual(code.build(self.project, cancelled=lambda: True)["status"], "CANCELLED")

    def test_directory_entry_limit_counts_empty_directories(self):
        self.write("visible.py", "VALUE=1\n")
        for name in ("empty_a", "empty_b", "empty_c"):
            (self.project / name).mkdir()
        with patch.object(code, "MAX_ENTRIES", 2):
            result = code.build(self.project)
        self.assertEqual(result["status"], "ERROR", result)
        self.assertEqual(result["reason"], "CODE_MAP_DIRECTORY_ENTRY_LIMIT")
        self.assertNotIn("modules", result)

    def test_directory_entry_limit_accepts_exact_cap_across_levels(self):
        self.write("nested/visible.py", "def rotor():\n    return 1\n")
        with patch.object(code, "MAX_ENTRIES", 2):
            result = code.build(self.project)
        self.assertEqual(result["status"], "MAP_READY", result)
        self.assertEqual(result["counts"]["files"], 1)
        self.assertEqual(result["modules"][0]["file"], "nested/visible.py")
        self.assertFalse(result["target_executed"])

    def test_directory_entry_limit_counts_mixed_and_filtered_entries(self):
        self.write("visible.py", "VALUE=1\n")
        self.write(".ignored.py", "IGNORED=1\n")
        self.write("notes.txt", "not Python")
        self.write(".hidden/ignored.py", "IGNORED=1\n")
        self.write("node_modules/ignored.py", "IGNORED=1\n")
        (self.project / "empty").mkdir()
        # Three names and three directories are encountered at the root;
        # entries inside pruned directories are never visited or counted.
        with patch.object(code, "MAX_ENTRIES", 5):
            rejected = code.build(self.project)
        self.assertEqual(rejected["status"], "ERROR", rejected)
        self.assertEqual(rejected["reason"], "CODE_MAP_DIRECTORY_ENTRY_LIMIT")
        with patch.object(code, "MAX_ENTRIES", 6):
            accepted = code.build(self.project)
        self.assertEqual(accepted["status"], "MAP_READY", accepted)
        self.assertEqual([row["file"] for row in accepted["modules"]], ["visible.py"])

    def test_scan_cancellation_prevents_visiting_next_subdirectory(self):
        self.write("visible.py", "VALUE=1\n")
        (self.project / "empty").mkdir()
        original_walk = code.os.walk
        visited = []

        def observed_walk(*args, **kwargs):
            for row in original_walk(*args, **kwargs):
                visited.append(Path(row[0]).relative_to(self.project).as_posix())
                yield row

        with patch.object(code.os, "walk", observed_walk), patch.object(code.ast, "parse", wraps=code.ast.parse) as parse:
            result = code.build(self.project, cancelled=lambda: bool(visited))
        self.assertEqual(result["status"], "CANCELLED", result)
        self.assertEqual(visited, ["."])
        parse.assert_not_called()
        self.assertNotIn("modules", result)

    def test_unreadable_subdirectory_cannot_produce_a_complete_map(self):
        self.write("visible.py", "VALUE=1\n")
        self.write("restricted/hidden.py", "VALUE=2\n")
        blocked = self.project / "restricted"
        original_scandir = code.os.scandir
        visited = []

        def denied(path):
            if Path(path) == blocked:
                visited.append(True)
                raise PermissionError(13, "private-fixture-detail", str(blocked))
            return original_scandir(path)

        with patch.object(code.os, "scandir", side_effect=denied):
            result = code.build(self.project)
        self.assertEqual(visited, [True])
        self.assertEqual(result["status"], "ERROR", result)
        self.assertEqual(result["reason"], "CODE_MAP_DIRECTORY_READ_FAILED")
        self.assertNotIn("modules", result)
        self.assertNotIn("counts", result)
        self.assertNotIn("private-fixture-detail", str(result))
        self.assertNotIn(str(blocked), str(result))
        self.assertEqual(code.build(self.project)["counts"]["files"], 2)

    def test_failed_rebuild_preserves_the_previously_imported_map(self):
        visible = self.write("visible.py", "def rotor():\n    return 1\n")
        imported = code.import_map(self.project, root=self.root)
        self.assertEqual(imported["status"], "CODE_MAP_IMPORTED", imported)
        source = imported["imported"]["results"][0]["source_id"]
        before = atlas.source_page(source, root=self.root)
        visible.write_text("def turbine():\n    return 2\n", encoding="utf-8")
        self.write("restricted/hidden.py", "VALUE=2\n")
        blocked = self.project / "restricted"
        original_scandir = code.os.scandir

        def denied(path):
            if Path(path) == blocked:
                raise PermissionError(13, "fixture-only", str(blocked))
            return original_scandir(path)

        with patch.object(code.os, "scandir", side_effect=denied):
            result = code.import_map(self.project, root=self.root)
        self.assertEqual(result["status"], "ERROR", result)
        self.assertEqual(result["reason"], "CODE_MAP_DIRECTORY_READ_FAILED")
        self.assertEqual(atlas.source_page(source, root=self.root), before)
        self.assertEqual(atlas.snapshot(root=self.root)["counts"]["sources"], 1)

    def test_unreadable_root_does_not_create_an_import_store(self):
        with patch.object(code.os, "scandir", side_effect=PermissionError(13, "fixture-only")):
            result = code.import_map(self.project, root=self.root)
        self.assertEqual(result["status"], "ERROR", result)
        self.assertEqual(result["reason"], "CODE_MAP_DIRECTORY_READ_FAILED")
        self.assertFalse(self.root.exists())

    def test_private_paths_and_non_python_inputs_are_refused(self):
        private = self.project / ".ssh"
        private.mkdir()
        (private / "secret.py").write_text("SECRET=1", encoding="utf-8")
        self.write("visible.py", "VALUE=1")
        self.assertEqual(code.build(self.project)["counts"]["files"], 1)
        self.assertEqual(code.build(private / "secret.py")["reason"], "PRIVATE_INPUT_NOT_ALLOWED")
        text = self.write("notes.txt", "no code")
        self.assertEqual(code.build(text)["reason"], "PYTHON_FILE_OR_DIRECTORY_REQUIRED")

    def test_import_reuses_source_and_revises_changed_structure(self):
        path = self.write("feature.py", "def rotor():\n    return 1\n")
        first = code.import_map(self.project, root=self.root)
        self.assertEqual(first["status"], "CODE_MAP_IMPORTED", first)
        item = first["imported"]["results"][0]
        self.assertIn("rotor", atlas.source_page(item["source_id"], root=self.root)["text"])
        again = code.import_map(self.project, root=self.root)
        self.assertEqual(again["imported"]["results"][0]["status"], "CACHED")
        self.assertEqual(atlas.snapshot(root=self.root)["counts"]["sources"], 1)
        path.write_text("def turbine():\n    return 1\n", encoding="utf-8")
        changed = code.import_map(self.project, root=self.root)
        self.assertEqual(changed["imported"]["results"][0]["source_id"], item["source_id"])
        self.assertIn("turbine", atlas.source_page(item["source_id"], root=self.root)["text"])

    def test_part_shrink_retires_old_structure_instead_of_leaving_stale_search_hits(self):
        for filename, prefix in (("a.py", "Alpha"), ("b.py", "Beta"), ("z.py", "RetiredZ")):
            self.write(filename, "\n".join("def " + prefix + str(i) + "():\n    return 1\n" for i in range(10)))
        with patch.object(code, "MAX_PART_BYTES", 6000):
            first = code.import_map(self.project, root=self.root)
            self.assertEqual(first["status"], "CODE_MAP_IMPORTED", first)
            self.assertGreater(first["parts"], 1)
            self.assertTrue(atlas.snapshot("RetiredZ0", root=self.root)["hits"])
            (self.project / "z.py").unlink()
            second = code.import_map(self.project, root=self.root)
            self.assertEqual(second["status"], "CODE_MAP_IMPORTED", second)
            self.assertLess(second["parts"], first["parts"])
            self.assertEqual(atlas.snapshot("RetiredZ0", root=self.root)["hits"], [])


if __name__ == "__main__":
    unittest.main()
