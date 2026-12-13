"""Saved citation context survives replacement; current search stays current."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from backend import knowledge_atlas as atlas
from backend.platform_process import run_bounded
from backend.platform_support import local_file_path
from backend.test_artifact_budget import ArtifactBudget


class KnowledgeRevisionTests(unittest.TestCase):
    quote = "The clearance is 0.04 mm."
    old_text = "Original experiment, dry and cold. The clearance is 0.04 mm. Old context."
    new_text = "Different experiment, hot and loaded. The clearance is 0.04 mm. New context."

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="gg-knowledge-revisions-")
        self.addCleanup(temporary.cleanup)
        self.budget = ArtifactBudget(Path(temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.directory = self.budget.path
        self.root = self.directory / "atlas"
        self.path = self.directory / "manual.md"
        self.path.write_text(self.old_text, encoding="utf-8")
        self.source = self.import_one(self.path)
        self.original = atlas.source_page(self.source, root=self.root)

    def import_one(self, path):
        value = atlas.import_paths([str(path)], root=self.root)
        self.assertEqual(value["status"], "IMPORTED", value)
        return value["results"][0]["source_id"]

    def replace(self):
        self.path.write_text(self.new_text, encoding="utf-8")
        self.assertEqual(self.import_one(self.path), self.source)
        return atlas.source_page(self.source, root=self.root)

    def relation(self, revision):
        citation = {"source_id": self.source, "page": 1, "quote": self.quote}
        if revision is not None:
            citation["revision"] = revision
        return {"claim": "The quoted clearance was reported.", "relation_type": "SUPPORTS", "citations": [citation]}

    def test_unchanged_quote_opens_the_original_context_separately_from_current(self):
        added = atlas.add_relation(self.relation(self.original["revision"]), root=self.root)
        self.assertEqual(added["status"], "RELATION_ADDED")
        current = self.replace()
        self.assertNotEqual(current["revision"], self.original["revision"])
        saved = atlas.source_page(self.source, revision=self.original["revision"], root=self.root)
        self.assertEqual(saved["text"], self.old_text)
        self.assertEqual(current["text"], self.new_text)
        self.assertEqual(saved["current_revision"], current["revision"])
        self.assertTrue(saved["historical"] and saved["has_history"])
        self.assertFalse(current["historical"])
        relation = atlas.relations(root=self.root)["relations"][0]
        self.assertEqual(relation["status"], "STALE")
        self.assertEqual(relation["citations"][0]["revision"], self.original["revision"])
        self.assertEqual(len(list((self.root / "blobs").iterdir())), 2)
        self.assertEqual(atlas.snapshot("Original experiment", root=self.root)["hits"], [])

    def test_reimported_handoff_preserves_old_revision_and_requires_an_explicit_new_read(self):
        payload = self.relation(self.original["revision"])
        original_relation = atlas.add_relation(payload, root=self.root)["relation"]
        current = self.replace()
        repeated = atlas.add_relation(payload, root=self.root)
        self.assertTrue(repeated["cached"])
        self.assertEqual(repeated["relation"]["id"], original_relation["id"])
        self.assertEqual(repeated["relation"]["citations"][0]["revision"], self.original["revision"])
        self.assertEqual(atlas.add_relation(self.relation(None), root=self.root)["reason"], "CITATION_REVISION_REQUIRED")
        fresh = atlas.add_relation(self.relation(current["revision"]), root=self.root)
        self.assertFalse(fresh["cached"])
        self.assertNotEqual(fresh["relation"]["id"], original_relation["id"])
        self.assertEqual(fresh["relation"]["status"], "SOURCE_BOUND")
        self.assertEqual(fresh["relation"]["citations"][0]["revision"], current["revision"])

    def test_unknown_revision_never_falls_back_and_cli_opens_the_saved_page(self):
        self.replace()
        for getter in (atlas.source_page, atlas.page_image):
            value = getter(self.source, revision="unknown-owned-revision", root=self.root)
            self.assertEqual(value["reason"], "SOURCE_REVISION_NOT_FOUND")
            self.assertNotIn("text", value)
        for revision, wanted, expected_code in ((self.original["revision"], self.old_text, 0),
                                                ("unknown-owned-revision", None, 1)):
            code, stdout, stderr, trigger = run_bounded(
                [sys.executable, "-X", "utf8", "-B", str(PROJECT / "gg-knowledge"), "--root", str(self.root),
                 "page", self.source, "1", "--revision", revision], cwd=PROJECT, timeout=8, max_output_bytes=32768)
            self.assertEqual((code, trigger), (expected_code, "NONE"), stderr.decode("utf-8", "replace"))
            value = json.loads(stdout)
            self.assertEqual(value.get("text"), wanted)

    def test_existing_current_source_migrates_without_page_backfill_on_read(self):
        with closing(sqlite3.connect(self.root / "atlas.sqlite3")) as db:
            db.executescript("DROP TRIGGER source_archive;DROP TABLE revision_pages;DROP TABLE source_revisions;")
        self.assertEqual(atlas.source_page(self.source, revision=self.original["revision"], root=self.root)["text"], self.old_text)
        with atlas._db(self.root) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_revisions").fetchone()[0], 0)
        self.replace()
        self.assertEqual(atlas.source_page(self.source, revision=self.original["revision"], root=self.root)["text"], self.old_text)

    def test_failed_publication_rolls_back_current_archive_and_staged_asset(self):
        self.path.write_text(self.new_text, encoding="utf-8")
        with patch.object(atlas, "sync_directory", side_effect=OSError("Owned publish interruption")):
            result = atlas.import_paths([str(self.path)], root=self.root)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(atlas.source_page(self.source, root=self.root), self.original)
        with atlas._db(self.root) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_revisions").fetchone()[0], 0)
        self.assertEqual(len(list((self.root / "blobs").iterdir())), 1)
        self.assertEqual(list(self.root.glob(".import-*")), [])

    def test_history_uses_text_and_storage_budgets_without_pruning(self):
        current = self.replace()
        third = "Third experiment. " + self.quote
        self.path.write_text(third, encoding="utf-8")
        with patch.object(atlas, "MAX_TOTAL_CHARS", len(self.old_text) + len(self.new_text) + len(third) - 1):
            self.assertEqual(atlas.import_paths([str(self.path)], root=self.root)["results"][0]["reason"], "TOTAL_TEXT_LIMIT")
        with atlas._db(self.root) as db:
            total = atlas._asset_bytes(self.root) + db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
        with patch.object(atlas, "MAX_STORE_BYTES", total + len(third.encode()) - 1):
            self.assertEqual(atlas.import_paths([str(self.path)], root=self.root)["results"][0]["reason"], "LOCAL_STORAGE_LIMIT")
        self.assertEqual(atlas.source_page(self.source, root=self.root), current)
        self.assertEqual(atlas.source_page(self.source, revision=self.original["revision"], root=self.root)["text"], self.old_text)
        self.assertEqual(len(list((self.root / "blobs").iterdir())), 2)
        self.assertEqual(list(self.root.glob(".import-*")), [])

    def test_real_pdf_raster_identity_and_saved_cache_survive_replacement(self):
        from tests.test_knowledge_atlas import make_pdf
        from PySide6.QtGui import QGuiApplication
        from PIL import Image
        self.app = QGuiApplication.instance() or QGuiApplication([])
        path = self.directory / "context.pdf"
        make_pdf(path, [self.old_text])
        source = self.import_one(path)
        old = atlas.page_image(source, root=self.root)
        self.assertEqual(old["status"], "PAGE_READY", old)
        make_pdf(path, [self.new_text])
        self.import_one(path)
        current = atlas.page_image(source, root=self.root)
        saved = atlas.page_image(source, revision=old["revision"], root=self.root)
        self.assertEqual(current["status"], "PAGE_READY", current)
        self.assertTrue(saved["historical"] and saved["cached"])
        self.assertEqual(saved["image_url"], old["image_url"])
        self.assertNotEqual(saved["image_url"], current["image_url"])
        with Image.open(local_file_path(saved["image_url"])) as first, Image.open(local_file_path(current["image_url"])) as second:
            self.assertNotEqual(hashlib.sha256(first.tobytes()).digest(), hashlib.sha256(second.tobytes()).digest())

    def test_cross_process_replacement_cannot_mix_metadata_and_page_text(self):
        original_select = atlas._selected_source
        completed = False
        self.path.write_text(self.new_text, encoding="utf-8")
        child = "from backend import knowledge_atlas as a;import json;print(json.dumps(a.import_paths([" + repr(str(self.path)) + "],root=" + repr(str(self.root)) + ")))"

        def replace_after_metadata(db, source, revision):
            nonlocal completed
            selected = original_select(db, source, revision)
            if not completed:
                completed = True
                code, stdout, stderr, trigger = run_bounded([sys.executable, "-X", "utf8", "-B", "-c", child],
                    cwd=PROJECT, timeout=8, max_output_bytes=32768)
                self.assertEqual((code, trigger), (0, "NONE"), stderr.decode("utf-8", "replace"))
                self.assertEqual(json.loads(stdout)["status"], "IMPORTED")
            return selected

        with patch.object(atlas, "_selected_source", side_effect=replace_after_metadata):
            snapshot = atlas.source_page(self.source, root=self.root)
        self.assertEqual(snapshot["revision"], self.original["revision"])
        self.assertEqual(snapshot["text"], self.old_text)
        self.assertEqual(atlas.source_page(self.source, root=self.root)["text"], self.new_text)


if __name__ == "__main__":
    unittest.main()
