"""Saved bibliographic references, real fulltext association and exact reading resume."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QUrl, Qt
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from backend import knowledge_atlas as atlas, knowledge_collections as collections
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]


class BibliographyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = TemporaryDirectory(prefix="gg-bibliography-")
        self.budget = ArtifactBudget(Path(self.temporary.name)); self.budget.__enter__()
        self.base = self.budget.path; self.store = self.base / "atlas"
        self.manifest = self.base / "collection.json"
        self.manual = self.base / "manual.txt"
        self.manual.write_text("First original page\fSecond original page", encoding="utf-8")
        self.rows = [self.entry("book", "manual.txt")]; self.write()

    def tearDown(self):
        try: self.budget.check_budget()
        finally:
            try: self.budget.__exit__(*sys.exc_info())
            finally: self.temporary.cleanup()

    def entry(self, key, file="", access="OPEN"):
        return dict(key=key, file=file, origin="https://example.invalid/"+key,
            owner="Declared author", license="UNKNOWN", access="Source declaration",
            collection_method="EXPLICIT_LOCAL_COPY", observation_type="DOCUMENT" if file else "REFERENCE",
            bibliography=dict(title="Rotor handbook", authors=["Ada Example"], year=2025,
                identifier="ISBN example", course_refs=["Mechanics course / week 2"], access_mode=access))

    def write(self):
        self.manifest.write_text(json.dumps(dict(schema=collections.SCHEMA, title="Course collection",
            entries=self.rows), ensure_ascii=False), encoding="utf-8")

    def save(self):
        review = collections.preview(self.manifest)
        self.assertEqual(review["status"], "COLLECTION_REVIEW", review)
        result = collections.save(self.manifest, review["manifest_sha256"], root=self.store)
        self.assertEqual(result["status"], "COLLECTION_CATALOG_SAVED", result)
        return result

    def imported(self, keys=None):
        keys = keys or ["book"]
        review = collections.preview(self.manifest, keys)
        result = collections.import_selected(self.manifest, keys, review["review_revision"], root=self.store)
        self.assertEqual(result["status"], "COLLECTION_IMPORTED", result)
        self.assertEqual(result["errors"], 0, result)
        return result

    def test_reference_only_save_does_not_read_fulltext_or_merge_equal_titles(self):
        self.rows = [self.entry("open", "", "OPEN"), self.entry("restricted", "", "AUTH_REQUIRED")]
        self.write(); review = collections.preview(self.manifest)
        with patch.object(atlas, "_import_file", side_effect=AssertionError("NO_INDEX")), \
                patch.object(collections, "_prepare", side_effect=AssertionError("NO_FULLTEXT_REVIEW")):
            saved = collections.save(self.manifest, review["manifest_sha256"], root=self.store)
        self.assertEqual((saved["status"], saved["indexed_parts"]), ("COLLECTION_CATALOG_SAVED", 0))
        found = collections.catalog("Mechanics", root=self.store)
        self.assertEqual(found["total"], 2)
        self.assertEqual({row["bibliography"]["access_mode"] for row in found["entries"]}, {"OPEN", "AUTH_REQUIRED"})
        self.assertTrue(all(row["retained_reading"] is None and row["action_authority"] == "NONE" for row in found["entries"]))
        self.assertEqual(atlas.snapshot(root=self.store)["sources"], [])
        original = collections.history(saved["batch_id"], root=self.store)
        self.assertEqual(json.loads(original["original_manifest_text"])["entries"], self.rows)
        # Equal title in another manifest also has its own identity.
        other = self.base / "other.json"; other.write_bytes(self.manifest.read_bytes())
        before = collections.preview(other)
        self.assertEqual(collections.save(other, before["manifest_sha256"], root=self.store)["status"], "COLLECTION_CATALOG_SAVED")
        self.assertEqual(collections.catalog(root=self.store)["total"], 4)

    def test_stale_manifest_and_write_boundary_change_are_atomic(self):
        review = collections.preview(self.manifest)
        self.rows[0]["bibliography"]["title"] = "Changed title"; self.write()
        self.assertEqual(collections.save(self.manifest, review["manifest_sha256"], root=self.store)["reason"], "COLLECTION_MANIFEST_CHANGED")
        self.assertFalse(self.store.exists())
        review = collections.preview(self.manifest); tables = collections._tables
        def race(db):
            tables(db); self.rows[0]["bibliography"]["title"] = "Changed at write"; self.write()
        with patch.object(collections, "_tables", side_effect=race):
            result = collections.save(self.manifest, review["manifest_sha256"], root=self.store)
        self.assertEqual(result["reason"], "COLLECTION_MANIFEST_CHANGED")
        self.assertEqual(collections.catalog(root=self.store)["total"], 0)
        self.assertEqual(collections.history(root=self.store)["batches"], [])

    def test_latest_metadata_missing_original_and_new_index_keep_old_reading_revision(self):
        imported = self.imported(); original = imported["results"][0]
        position = dict(page=2, zoom=2.4, x=.3, y=.6, text_y=.42)
        atlas.reader_state(original["source_id"], original["source_revision"], root=self.store,
            position=position, read=dict(page=1, read=True))
        self.manual.write_text("New and unrelated revision", encoding="utf-8")
        atlas.import_paths([str(self.manual)], root=self.store)
        self.manual.unlink()
        self.rows[0]["bibliography"]["title"] = "Updated catalog title"
        self.rows[0]["bibliography"]["access_mode"] = "AUTH_REQUIRED"; self.write(); self.save()
        found = collections.catalog(root=self.store)["entries"][0]; reading = found["retained_reading"]
        self.assertTrue(reading["available"]); self.assertFalse(reading["matches_latest_metadata"])
        self.assertEqual(reading["provenance"]["bibliography"]["title"], "Rotor handbook")
        self.assertEqual(found["bibliography"]["title"], "Updated catalog title")
        self.assertEqual(reading["source_revision"], original["source_revision"])
        page = atlas.source_page(reading["source_id"], 2, root=self.store, revision=reading["source_revision"])
        self.assertEqual(page["text"], "Second original page")
        state = atlas.reader_state(reading["source_id"], reading["source_revision"], root=self.store)
        self.assertEqual(state["position"], position); self.assertEqual(state["read_pages"], [1])
        saved = collections.history(imported["batch_id"], root=self.store)
        self.assertEqual(saved["results"][0]["provenance"]["bibliography"]["title"], "Rotor handbook")
        # Removing the declaration retains both reference and original read state.
        self.rows = [self.entry("replacement")]; self.write(); self.save()
        removed = next(row for row in collections.catalog(root=self.store)["entries"] if row["key"] == "book")
        self.assertFalse(removed["present_in_latest_saved_manifest"])
        self.assertEqual(removed["retained_reading"]["source_revision"], original["source_revision"])

    def test_heterogeneous_optional_bibliography_uses_each_original_row_provenance(self):
        (self.base / "comment.txt").write_text("A separate comment", encoding="utf-8")
        self.rows.append(self.entry("comment", "comment.txt")); del self.rows[1]["bibliography"]
        self.write(); result = self.imported(["book", "comment"])
        for actual, expected in zip(result["results"], self.rows):
            self.assertEqual(actual["provenance"], expected)
            page = atlas.source_page(actual["source_id"], root=self.store, revision=actual["source_revision"])
            self.assertEqual({key:value for key,value in page["collection_memberships"][0].items()
                if key not in {"batch_id", "declaration_status", "action_authority"}}, expected)

    def test_large_valid_bibliography_survives_exact_page_and_corresponding_source_card(self):
        row = self.rows[0]
        row.update(origin="https://example.invalid/"+('q"' * 2000),owner='"' * 512,
            license='"' * 512,access='"' * 512,collection_method='"' * 512)
        row["bibliography"] = dict(title='"' * 200,authors=['"' * 160] * 8,year=2025,
            identifier='"' * 256,course_refs=['"' * 256] * 8,access_mode="OPEN")
        self.write(); actual = self.imported()["results"][0]
        encoded = collections._encoded(row).decode("utf-8")
        self.assertGreater(len(encoded),16384)
        self.assertLessEqual(len(encoded),collections.MAX_MEMBERSHIP_CHARS)
        def verify(memberships):
            self.assertEqual(len(memberships),1)
            saved = dict(memberships[0])
            self.assertNotIn("status",saved)
            for key in ("batch_id","declaration_status","action_authority"): saved.pop(key)
            self.assertEqual(saved,row)
        page = atlas.source_page(actual["source_id"],root=self.store,revision=actual["source_revision"])
        self.assertEqual(page["revision"],actual["source_revision"])
        verify(page["collection_memberships"])
        verify(atlas.detail(actual["source_id"],root=self.store)["node"]["collection_memberships"])
        # A later import does not replace the metadata on this exact saved read.
        self.manual.write_text("New source version",encoding="utf-8")
        atlas.import_paths([str(self.manual)],root=self.store)
        archived = atlas.source_page(actual["source_id"],root=self.store,revision=actual["source_revision"])
        self.assertTrue(archived["historical"]); verify(archived["collection_memberships"])

    def test_oversized_or_invalid_stored_membership_is_damaged_without_schema_relaxation(self):
        actual = self.imported()["results"][0]; valid = copy.deepcopy(self.rows[0])
        invalid = []
        for field,value in (("title","x"*201),("authors","not a list"),("authors",["x"]*9),
                            ("year",True),("access_mode","VERIFIED")):
            row = copy.deepcopy(valid); row["bibliography"][field] = value; invalid.append(collections._encoded(row).decode("utf-8"))
        for field,value in (("key","another-part"),("origin","x"*4097),("file","../manual.txt"),
                            ("observation_type","UNRECOGNIZED"),("owner",["not text"]),("action_authority","invented")):
            row = copy.deepcopy(valid); row[field] = value; invalid.append(collections._encoded(row).decode("utf-8"))
        body = collections._encoded(valid).decode("utf-8")
        invalid.extend([" "*(collections.MAX_MEMBERSHIP_CHARS+1),body.encode("utf-8"),"not JSON",
            body[:-1]+',"key":"book"}',body.replace('"year":2025','"year":NaN')])
        for index,damaged in enumerate(invalid):
            with self.subTest(case=index):
                with atlas._LOCK,atlas._db(self.store) as db:
                    db.execute("UPDATE collection_members SET body=? WHERE source_id=? AND source_revision=?",
                        (damaged,actual["source_id"],actual["source_revision"]))
                page = atlas.source_page(actual["source_id"],root=self.store,revision=actual["source_revision"])
                card = atlas.detail(actual["source_id"],root=self.store)
                for memberships in (page["collection_memberships"],card["node"]["collection_memberships"]):
                    self.assertEqual(memberships[0]["status"],"METADATA_DAMAGED")
                    self.assertNotIn("bibliography",memberships[0]); self.assertNotIn("origin",memberships[0])

    def test_strict_metadata_and_paging_do_not_mint_fulltext(self):
        original = copy.deepcopy(self.rows)
        for bad in (dict(title="x"), dict(self.rows[0]["bibliography"], access_mode="VERIFIED"),
                    dict(self.rows[0]["bibliography"], year=True), dict(self.rows[0]["bibliography"], authors=["x"]*9),
                    dict(self.rows[0]["bibliography"], source_id="invented")):
            self.rows = copy.deepcopy(original); self.rows[0]["bibliography"] = bad; self.write()
            self.assertEqual(collections.preview(self.manifest)["status"], "ERROR")
        self.assertFalse(self.store.exists())
        self.rows = [self.entry("book%02d" % i) for i in range(35)]; self.write(); self.save()
        first = collections.catalog(root=self.store); second = collections.catalog(root=self.store, offset=first["next_offset"])
        self.assertEqual((len(first["entries"]), len(second["entries"])), (32, 3))
        self.assertEqual(len({row["key"] for row in first["entries"]+second["entries"]}), 35)
        self.assertIsNone(second["next_offset"])
        self.assertEqual(collections.catalog("book34", root=self.store)["total"], 1)
        with patch.object(collections, "MAX_CATALOG", 35):
            self.rows.append(self.entry("too-many")); self.write()
            self.assertEqual(collections.save(self.manifest, collections.preview(self.manifest)["manifest_sha256"], root=self.store)["reason"], "COLLECTION_CATALOG_LIMIT")
        self.assertEqual(collections.catalog(root=self.store)["total"], 35)

    def cli(self, *args):
        code, out, err, trigger = run_bounded([sys.executable, "-X", "utf8", "-B", str(PROJECT / "gg-knowledge"),
            "--root", str(self.store), *map(str,args)], cwd=PROJECT, timeout=15, max_output_bytes=65536)
        self.assertEqual((code, trigger), (0, "NONE"), err.decode("utf-8", "replace"))
        return json.loads(out)

    def test_normal_cli_save_reference_then_import_and_resume_exact_revision(self):
        self.rows[0]["file"] = ""; self.write()
        preview = self.cli("collection-preview", self.manifest)
        saved = self.cli("collection-save", self.manifest, preview["manifest_sha256"])
        self.assertEqual(saved["indexed_parts"], 0)
        self.assertIsNone(self.cli("collection-catalog", "Mechanics")["entries"][0]["retained_reading"])
        self.rows[0]["file"] = "manual.txt"; self.write()
        review = self.cli("collection-preview", self.manifest, "--selected", "book")
        imported = self.cli("collection-import", self.manifest, review["review_revision"], "book")
        exact = imported["results"][0]
        atlas.reader_state(exact["source_id"], exact["source_revision"], root=self.store, position=dict(page=2, text_y=.4))
        catalog = self.cli("collection-catalog")["entries"][0]["retained_reading"]
        self.assertEqual(self.cli("reader", catalog["source_id"], catalog["source_revision"])["position"], dict(page=2, text_y=.4))
        from backend.tool_adapter_scope import effect
        self.assertEqual(effect("knowledge", "collection-save"), ("LOCAL_STATE_WRITE", None))
        self.assertEqual(effect("knowledge", "collection-catalog"), ("QUERY_WITH_STORAGE_EFFECT", None))

    def test_actual_qt_save_import_and_reopen_older_local_copy_at_saved_position(self):
        from tests.test_knowledge_reader import Host, variant, item, make_drawing
        from shiboken6 import delete
        self.manual = self.base / "manual.pdf"; make_drawing(self.manual)
        host = Host(self.store); QQmlEngine.setObjectOwnership(host, QQmlEngine.CppOwnership)
        view = QQuickView()
        def wait(predicate):
            stop = time.monotonic()+8
            while time.monotonic() < stop:
                self.app.processEvents()
                if predicate(): return
                QTest.qWait(5)
            self.fail("OWNED_BIBLIOGRAPHY_QT_DEADLINE")
        def control(name):
            found = view.findChild(QObject,name) or view.rootObject().findChild(QObject,name) or item(view.contentItem(),name)
            self.assertIsNotNone(found,name); return found
        def click(name):
            target = control(name); self.assertTrue(target.isEnabled(),name)
            point = target.mapToScene(QPointF(target.width()/2,target.height()/2)).toPoint()
            self.assertTrue(0 <= point.x() < view.width() and 0 <= point.y() < view.height(), (name,point))
            QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point); self.app.processEvents()
        try:
            view.setResizeMode(QQuickView.SizeRootObjectToView)
            view.setSource(QUrl.fromLocalFile(str(PROJECT / "qml/components/KnowledgeSurface.qml")))
            self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()])
            view.resize(1000,800); root = view.rootObject(); root.setProperty("surfaceHost",host); view.show()
            self.assertEqual(self.app.platformName(),"offscreen")
            self.rows[0]["file"] = ""; self.write()
            self.assertTrue(root.reviewCollection(str(self.manifest))); wait(lambda:not root.property("importBusy")); QTest.qWait(30)
            click("knowledgeCollectionSave")
            wait(lambda:not root.property("importBusy") and variant(root.property("collectionCatalog")).get("total") == 1)
            self.assertIsNone(variant(root.property("collectionCatalog"))["entries"][0]["retained_reading"])
            self.assertEqual(atlas.snapshot(root=self.store)["sources"], [])
            control("knowledgeCollectionCatalog").close()
            self.rows[0]["file"] = "manual.pdf"; self.write()
            self.assertTrue(root.reviewCollection(str(self.manifest))); wait(lambda:not root.property("importBusy")); QTest.qWait(30)
            click("knowledgeCollectionPartChoice_book"); click("knowledgeCollectionCheck")
            wait(lambda:not root.property("importBusy")); click("knowledgeCollectionImport")
            wait(lambda:not root.property("importBusy")); result = variant(root.property("collectionReview"))
            self.assertEqual(result["indexed_parts"], 1)
            exact = result["results"][0]; control("knowledgeCollectionReview").close()
            position = dict(page=2,zoom=2.4,x=.3,y=.6,text_y=.42)
            atlas.reader_state(exact["source_id"],exact["source_revision"],root=self.store,position=position,read=dict(page=1,read=True))
            self.rows[0]["bibliography"]["title"] = "Later catalog title"; self.write(); self.manual.unlink()
            self.assertTrue(root.reviewCollection(str(self.manifest))); wait(lambda:not root.property("importBusy")); QTest.qWait(30)
            view.resize(520,740); QTest.qWait(30); click("knowledgeCollectionSave")
            wait(lambda:not root.property("importBusy") and variant(root.property("collectionCatalog")).get("entries",[{}])[0].get("bibliography",{}).get("title") == "Later catalog title")
            QTest.qWait(30); click("knowledgeCollectionCatalogOpen_book")
            wait(lambda:variant(root.property("pageView")) is not None and not root.property("pageBusy")); QTest.qWait(40)
            page = variant(root.property("pageView")); progress = variant(root.property("readerProgress"))
            self.assertEqual((page["page"],page["revision"]),(2,exact["source_revision"]))
            self.assertIn("Second source page.",page["text"])
            self.assertEqual(progress["position"],position); self.assertEqual(progress["read_pages"],[1])
            raster = control("knowledgeRasterView"); wait(lambda:raster.property("imageReady")); QTest.qWait(30)
            actual = variant(raster.capturePosition())
            for key in ("zoom", "x", "y"): self.assertAlmostEqual(actual[key],position[key],places=2,msg=key)
            self.assertIn("Äldre lokal läskopia",control("knowledgeCollectionReadingNotice").property("text"))
            self.assertIn("Rotor handbook",control("knowledgeCollectionReadingNotice").property("text"))
            self.assertNotIn("Later catalog title",control("knowledgeCollectionReadingNotice").property("text"))
        finally:
            view.close(); view.setSource(QUrl()); delete(view); host.bridge.shutdown(); delete(host)
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete); self.app.processEvents()


if __name__ == "__main__": unittest.main()
