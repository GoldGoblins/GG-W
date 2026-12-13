"""Native library publication chooses a frozen, verified local filename."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.test_artifact_budget import ArtifactBudget


class WebViewLibrarySelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="gg-webview-selection-")
        self.addCleanup(temporary.cleanup)
        self.budget = ArtifactBudget(Path(temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path
        self.directory = self.root / "backend/native/windows-x86_64"
        self.directory.mkdir(parents=True)
        source = Path(os.environ.get("GG_WEBVIEW_SELECTION_SOURCE", ROOT / "backend/windows_webview.py"))
        tree = ast.parse(source.read_text(encoding="utf-8"))
        wanted = {"_select_library_path", "available"}
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
        self.assertEqual({node.name for node in functions}, wanted)
        self.assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                               and any(isinstance(target, ast.Name) and target.id == "LIBRARY_PATH" for target in node.targets))
        self.scope = {"Path": Path, "hashlib": hashlib, "json": json, "re": re,
                      "os": SimpleNamespace(environ={}, name="nt"), "PROJECT_ROOT": self.root,
                      "extension_directory": lambda: self.root}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), self.scope)
        self.select = self.scope["_select_library_path"]

    def metadata(self, value):
        (self.directory / "webview-build.json").write_text(json.dumps(value), encoding="utf-8")

    def publish(self, content):
        digest = hashlib.sha256(content).hexdigest()
        path = self.directory / ("gg_webview-" + digest[:12] + ".dll")
        path.write_bytes(content)
        self.metadata({"library_file": path.name, "dll_sha256": digest})
        return path

    def snapshot(self):
        exec(compile(ast.Module(body=[self.assignment], type_ignores=[]), "library_snapshot", "exec"), self.scope)
        return self.scope["LIBRARY_PATH"]

    def test_legacy_missing_and_fieldless_metadata_use_existing_name(self):
        legacy = self.directory / "gg_webview.dll"
        self.assertEqual(self.select(self.directory, {}), legacy)
        self.metadata({"source": "native/webview/gg_webview.cpp", "dll_sha256": "0" * 64})
        self.assertEqual(self.select(self.directory, {}), legacy)

    def test_declared_file_matches_full_published_digest(self):
        selected = self.publish(b"owned fixture library content")
        self.assertEqual(self.select(self.directory, {}), selected)
        selected.write_bytes(b"changed same named file")
        self.assertIsNone(self.select(self.directory, {}))

    def test_missing_declared_file_does_not_select_legacy(self):
        selected = self.publish(b"owned missing file fixture")
        selected.unlink()
        (self.directory / "gg_webview.dll").write_bytes(b"legacy")
        self.assertIsNone(self.select(self.directory, {}))

    def test_invalid_declarations_and_path_escape_have_no_fallback(self):
        (self.directory / "gg_webview.dll").write_bytes(b"legacy")
        for value in (None, 42, "", "gg_webview.dll", "../outside.dll", "sub/file.dll",
                      "sub\\file.dll", "C:\\outside.dll", "/outside.dll", "gg_webview-000000000000.dll"):
            with self.subTest(value=value):
                self.metadata({"library_file": value, "dll_sha256": "f" * 64})
                self.assertIsNone(self.select(self.directory, {}))
        for digest in (None, 0, "", "f" * 63, "F" * 64):
            with self.subTest(digest=digest):
                self.metadata({"library_file": "gg_webview-ffffffffffff.dll", "dll_sha256": digest})
                self.assertIsNone(self.select(self.directory, {}))

    def test_malformed_metadata_is_unavailable_without_exception(self):
        (self.directory / "webview-build.json").write_text("{not JSON", encoding="utf-8")
        self.assertIsNone(self.select(self.directory, {}))
        self.assertIsNone(self.snapshot())
        self.assertFalse(self.scope["available"]())
        self.metadata([])
        self.assertIsNone(self.select(self.directory, {}))

    def test_explicit_environment_override_remains_authoritative(self):
        self.metadata({"library_file": "../invalid.dll"})
        override = self.root / "explicit-test-library.dll"
        self.assertEqual(self.select(self.directory, {"GG_WEBVIEW_LIBRARY": str(override)}), override)

    def test_process_selection_stays_frozen_during_next_publication(self):
        previous = self.publish(b"previous immutable file")
        previous_bytes = previous.read_bytes()
        self.assertEqual(self.snapshot(), previous)
        following = self.publish(b"following immutable file")
        self.assertEqual(self.scope["LIBRARY_PATH"], previous)
        self.assertEqual(previous.read_bytes(), previous_bytes)
        self.assertEqual(self.select(self.directory, {}), following)

    def test_legacy_process_selection_stays_frozen_after_first_versioned_publication(self):
        legacy = self.directory / "gg_webview.dll"
        legacy.write_bytes(b"legacy process file")
        self.assertEqual(self.snapshot(), legacy)
        following = self.publish(b"first immutable publication")
        self.assertEqual(self.scope["LIBRARY_PATH"], legacy)
        self.assertEqual(legacy.read_bytes(), b"legacy process file")
        self.assertEqual(self.select(self.directory, {}), following)


if __name__ == "__main__":
    unittest.main()
