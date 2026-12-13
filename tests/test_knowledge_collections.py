"""Original collection review, typed coverage and explicit normal import paths."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from backend import knowledge_atlas as atlas, knowledge_collections as collections
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]


class CollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary=TemporaryDirectory(prefix="gg-collection-")
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.base=self.budget.path;self.store=self.base/"store";self.manifest=self.base/"collection.json"
        (self.base/"manual.txt").write_text("Original rotor instructions",encoding="utf-8")
        (self.base/"comment.txt").write_text("A comment about the rotor",encoding="utf-8")
        self.rows=[self.entry("original","manual.txt","DOCUMENT"),self.entry("comment","comment.txt","COMMENT"),
                   self.entry("repost","","REPOST"),self.entry("missing","missing.txt","OBSERVATION")]
        self.write()

    def tearDown(self):
        try:self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.temporary.cleanup()

    def entry(self,key,file,kind):
        return dict(key=key,file=file,origin="https://example.invalid/"+key,owner="Uppgiven ägare",
            license="UNKNOWN",access="UNKNOWN",collection_method="EXPLICIT_LOCAL_COPY",observation_type=kind)

    def write(self):
        self.manifest.write_text(json.dumps(dict(schema=collections.SCHEMA,title="Ägd extern samling",entries=self.rows),ensure_ascii=False),encoding="utf-8")

    def test_preview_reads_no_atlas_and_parts_are_separate_before_indexing(self):
        initial=collections.preview(self.manifest)
        self.assertEqual(initial["status"],"COLLECTION_REVIEW")
        self.assertFalse(self.store.exists())
        self.assertEqual(initial["indexed_parts"],0)
        self.assertEqual([r["status"] for r in initial["entries"]],["AVAILABLE_NOT_READ","AVAILABLE_NOT_READ","REFERENCE_ONLY","MISSING"])
        self.assertTrue(all(r["content_sha256"] is None for r in initial["entries"]))
        reviewed=collections.preview(self.manifest,["original","comment"])
        self.assertEqual(reviewed["coverage_by_type"]["DOCUMENT"],dict(declared=1,selected=1,reviewed_bytes=1))
        self.assertEqual(reviewed["coverage_by_type"]["REPOST"]["reviewed_bytes"],0)
        self.assertFalse(self.store.exists())
        result=collections.import_selected(self.manifest,["original","comment"],reviewed["review_revision"],root=self.store)
        self.assertEqual((result["imported"],result["indexed_parts"]),(2,2),result)
        self.assertEqual(result["coverage_by_type"]["DOCUMENT"]["indexed_parts"],1)
        self.assertEqual(result["coverage_by_type"]["COMMENT"]["indexed_parts"],1)
        self.assertEqual(result["coverage_by_type"]["REPOST"]["indexed_parts"],0)
        self.assertEqual(result["action_authority"],"NONE")
        self.assertEqual(len(atlas.snapshot(root=self.store)["sources"]),2)

    def test_same_size_changed_bytes_and_manifest_change_require_new_review(self):
        reviewed=collections.preview(self.manifest,["original"])
        path=self.base/"manual.txt";old=path.stat();path.write_text("Changed! rotor instructions",encoding="utf-8");os.utime(path,ns=(old.st_atime_ns,old.st_mtime_ns))
        result=collections.import_selected(self.manifest,["original"],reviewed["review_revision"],root=self.store)
        self.assertEqual(result["reason"],"COLLECTION_REVIEW_CHANGED")
        self.assertFalse(self.store.exists())
        reviewed=collections.preview(self.manifest,["original"]);self.rows[0]["owner"]="Changed declaration";self.write()
        self.assertEqual(collections.import_selected(self.manifest,["original"],reviewed["review_revision"],root=self.store)["reason"],"COLLECTION_REVIEW_CHANGED")

    def test_reference_missing_path_and_forged_authority_never_index(self):
        for selected in (["repost"],["missing"]):
            review=collections.preview(self.manifest,selected)
            self.assertEqual(collections.import_selected(self.manifest,selected,review["review_revision"],root=self.store)["reason"],"COLLECTION_SELECTED_PART_UNAVAILABLE")
        self.assertFalse(self.store.exists())
        self.rows[0]["file"]="../outside.txt";self.write()
        self.assertEqual(collections.preview(self.manifest)["reason"],"COLLECTION_LOCAL_RELATIVE_FILE_REQUIRED")
        self.rows[0]["file"]="manual.txt";self.rows[0]["action_authority"]="GRANTED";self.write()
        self.assertEqual(collections.preview(self.manifest)["reason"],"COLLECTION_ENTRY_INVALID")

    def test_original_declaration_history_and_exact_source_revision_survive_changes(self):
        review=collections.preview(self.manifest,["original"])
        result=collections.import_selected(self.manifest,["original"],review["review_revision"],root=self.store)
        item=result["results"][0]
        self.rows[0]["license"]="Changed later declaration";self.write()
        (self.base/"manual.txt").write_text("New original material",encoding="utf-8");atlas.import_paths([str(self.base/"manual.txt")],root=self.store)
        saved=collections.history(result["batch_id"],root=self.store)
        self.assertEqual(saved["entries"][0]["license"],"UNKNOWN")
        original=atlas.source_page(item["source_id"],root=self.store,revision=item["source_revision"])
        self.assertEqual(original["text"],"Original rotor instructions")
        self.assertTrue(original["historical"])
        self.assertEqual(collections.history(root=self.store)["batches"][0]["id"],result["batch_id"])

    def test_source_change_after_review_keeps_partial_outcomes_honest(self):
        review=collections.preview(self.manifest,["original","comment"])
        method=atlas._import_file
        def changing(path,*args,**kwargs):
            if Path(path).name=="comment.txt":Path(path).write_text("Changed after review",encoding="utf-8")
            return method(path,*args,**kwargs)
        with patch.object(atlas,"_import_file",side_effect=changing):
            result=collections.import_selected(self.manifest,["original","comment"],review["review_revision"],root=self.store)
        self.assertEqual((result["imported"],result["errors"]),(1,1),result)
        self.assertEqual(result["coverage_by_type"]["COMMENT"]["indexed_parts"],0)
        self.assertEqual(result["coverage_by_type"]["COMMENT"]["failed_parts"],1)

    def test_import_receipt_keeps_exact_revision_if_another_import_commits_before_association(self):
        review=collections.preview(self.manifest,["original"]);method=atlas._import_file
        def supersede(path,*args,**kwargs):
            saved=method(path,*args,**kwargs)
            Path(path).write_text("Later independently committed version",encoding="utf-8")
            method(path,*args,**{k:v for k,v in kwargs.items() if k not in {"expected_digest","digest_reason"}})
            return saved
        with patch.object(atlas,"_import_file",side_effect=supersede):
            report=collections.import_selected(self.manifest,["original"],review["review_revision"],root=self.store)
        saved=report["results"][0]
        old=atlas.source_page(saved["source_id"],root=self.store,revision=saved["source_revision"])
        self.assertTrue(old["historical"])
        self.assertEqual(old["text"],"Original rotor instructions")
        self.assertEqual(old["collection_memberships"][0]["origin"],self.rows[0]["origin"])
        current=atlas.detail(saved["source_id"],root=self.store)["node"]
        self.assertEqual(current["collection_memberships"],[])

    def test_metadata_storage_failure_keeps_known_index_outcomes_without_replay(self):
        review=collections.preview(self.manifest,["original"])
        with patch.object(collections,"_tables",side_effect=sqlite3.OperationalError("Owned injected metadata error")):
            result=collections.import_selected(self.manifest,["original"],review["review_revision"],root=self.store)
        self.assertEqual(result["status"],"COLLECTION_RESULT_STORAGE_UNCERTAIN")
        self.assertEqual((result["imported"],result["indexed_parts"],result["history_saved"]),(1,1,"UNKNOWN"))
        self.assertEqual(atlas.source_page(result["results"][0]["source_id"],root=self.store)["text"],"Original rotor instructions")
        self.assertEqual(collections.history(root=self.store)["batches"],[])

    def test_own_selection_byte_and_manifest_part_caps_do_not_index_partial_review(self):
        with patch.object(collections,"MAX_SELECTED_BYTES",30):
            review=collections.preview(self.manifest,["original","comment"])
            self.assertTrue(any(r["selected"] and r["status"]!="REVIEWED_BYTES" for r in review["entries"]))
            self.assertEqual(collections.import_selected(self.manifest,["original","comment"],review["review_revision"],root=self.store)["reason"],"COLLECTION_SELECTED_PART_UNAVAILABLE")
        self.assertFalse(self.store.exists())
        with patch.object(collections,"MAX_PARTS",3):
            self.assertEqual(collections.preview(self.manifest)["reason"],"COLLECTION_MANIFEST_INVALID")

    def test_collection_history_pages_all_records_with_same_timestamp(self):
        review=collections.preview(self.manifest,["original"]);ids=set()
        with patch.object(collections.time,"time",return_value=1700000000):
            for _ in range(35):
                result=collections.import_selected(self.manifest,["original"],review["review_revision"],root=self.store)
                ids.add(result["batch_id"])
        first=collections.history(root=self.store);second=collections.history(root=self.store,cursor=first["next_cursor"])
        self.assertEqual((len(first["batches"]),len(second["batches"])),(32,3))
        self.assertEqual({row["id"] for row in first["batches"]+second["batches"]},ids)
        self.assertTrue(all(row["title"]=="Ägd extern samling" for row in first["batches"]+second["batches"]))
        self.assertIsNone(second["next_cursor"])

    def test_passive_catalog_registers_review_index_and_history_effects_separately(self):
        from backend.tool_adapter_scope import effect
        self.assertEqual(effect("knowledge","collection-preview"),("READ_ONLY_SOURCE_WITH_EVIDENCE",{}))
        self.assertEqual(effect("knowledge","collection-import"),("LOCAL_STATE_WRITE",None))
        self.assertEqual(effect("knowledge","collection-history"),("QUERY_WITH_STORAGE_EFFECT",None))

    def cli(self,*args):
        code,out,err,trigger=run_bounded([sys.executable,"-X","utf8","-B",str(PROJECT/"gg-knowledge"),"--root",str(self.store),*map(str,args)],cwd=PROJECT,timeout=15,max_output_bytes=65536)
        self.assertEqual((code,trigger),(0,"NONE"),err)
        return json.loads(out)

    def test_public_cli_preview_import_and_reopen_use_same_source(self):
        review=self.cli("collection-preview",self.manifest,"--selected","original")
        self.assertFalse(self.store.exists())
        result=self.cli("collection-import",self.manifest,review["review_revision"],"original")
        saved=self.cli("collection-history",result["batch_id"])
        self.assertEqual(saved["review_revision"],review["review_revision"])
        self.assertEqual(saved["results"][0]["provenance"]["origin"],self.rows[0]["origin"])

    def test_actual_qml_explicit_check_import_and_history_with_foreign_receipt_ignored(self):
        from tests.test_knowledge_reader import Host,variant
        from shiboken6 import delete
        host=Host(self.store);QQmlEngine.setObjectOwnership(host,QQmlEngine.CppOwnership)
        view=QQuickView()
        def wait(predicate):
            stop=time.monotonic()+8
            while time.monotonic()<stop:
                self.app.processEvents()
                if predicate():return
                time.sleep(.005)
            self.fail("OWNED_COLLECTION_QT_DEADLINE")
        try:
            view.setSource(QUrl.fromLocalFile(str(PROJECT/"qml/components/KnowledgeSurface.qml")))
            self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()])
            root=view.rootObject();root.setWidth(1000);root.setHeight(800);root.setProperty("surfaceHost",host)
            self.assertTrue(root.reviewCollection(str(self.manifest)))
            wait(lambda:not root.property("importBusy"))
            review=variant(root.property("collectionReview"));self.assertEqual(review["indexed_parts"],0)
            self.assertFalse(root.collectionCanImport())
            root.setProperty("collectionSelected",["original"])
            self.assertTrue(root.collectionRequest(dict(op="collection-preview",path=str(self.manifest),selected=["original"])))
            wait(lambda:not root.property("importBusy"));self.assertTrue(root.collectionCanImport())
            before=variant(root.property("collectionReview"))
            host.knowledgeImportFinished.emit(json.dumps(dict(before,collection_response=True,request_id="ANOTHER_REVIEW",title="Wrong target")))
            self.app.processEvents();self.assertEqual(variant(root.property("collectionReview"))["title"],before["title"])
            self.assertTrue(root.collectionRequest(dict(op="collection-import",path=str(self.manifest),selected=["original"],review_revision=before["review_revision"])))
            wait(lambda:not root.property("importBusy"))
            imported=variant(root.property("collectionReview"));self.assertEqual(imported["indexed_parts"],1)
            self.assertFalse(root.collectionCanImport())
            self.assertTrue(root.collectionRequest(dict(op="collection-history",batch_id=imported["batch_id"])))
            wait(lambda:not root.property("importBusy"));self.assertEqual(variant(root.property("collectionReview"))["entries"],imported["entries"])
            self.assertFalse(view.isVisible())
        finally:
            view.setSource(QUrl());delete(view);host.bridge.shutdown();delete(host)
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()

    def test_real_qt_buttons_select_check_index_and_open_saved_original_at_narrow_width(self):
        from tests.test_knowledge_reader import Host,variant,item
        from shiboken6 import delete
        (self.base/"bad.pdf").write_text("Harmless plain text under a PDF name",encoding="utf-8")
        self.rows=[self.rows[0],self.entry("bad","bad.pdf","DOCUMENT")];self.write()
        host=Host(self.store);QQmlEngine.setObjectOwnership(host,QQmlEngine.CppOwnership)
        view=QQuickView()
        def wait(predicate):
            stop=time.monotonic()+8
            while time.monotonic()<stop:
                self.app.processEvents()
                if predicate():return
                QTest.qWait(5)
            self.fail("OWNED_COLLECTION_BUTTON_DEADLINE")
        def control(name):
            found=view.findChild(QObject,name) or view.rootObject().findChild(QObject,name) or item(view.contentItem(),name)
            self.assertIsNotNone(found,name)
            return found
        def click(name):
            target=control(name);self.assertTrue(target.isEnabled(),name)
            point=target.mapToScene(QPointF(target.width()/2,target.height()/2)).toPoint()
            self.assertTrue(0<=point.x()<view.width() and 0<=point.y()<view.height(),(name,point))
            QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point);self.app.processEvents()
        try:
            view.setResizeMode(QQuickView.SizeRootObjectToView)
            view.setSource(QUrl.fromLocalFile(str(PROJECT/"qml/components/KnowledgeSurface.qml")))
            self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()])
            view.resize(1000,800);root=view.rootObject();root.setProperty("surfaceHost",host);view.show()
            self.assertEqual(self.app.platformName(),"offscreen")
            self.assertTrue(root.reviewCollection(str(self.manifest)));wait(lambda:not root.property("importBusy"));QTest.qWait(20)
            click("knowledgeCollectionPartChoice_original")
            self.assertEqual(variant(root.property("collectionSelected")),["original"])
            click("knowledgeCollectionPartChoice_bad")
            click("knowledgeCollectionCheck");wait(lambda:not root.property("importBusy"));self.assertFalse(root.collectionCanImport())
            self.assertTrue(control("knowledgeCollectionPartChoice_bad").isEnabled())
            click("knowledgeCollectionPartChoice_bad")
            click("knowledgeCollectionCheck");wait(lambda:not root.property("importBusy"));self.assertTrue(root.collectionCanImport())
            view.resize(520,740);QTest.qWait(20)
            click("knowledgeCollectionImport");wait(lambda:not root.property("importBusy"));QTest.qWait(20)
            self.assertEqual(variant(root.property("collectionReview"))["indexed_parts"],1)
            click("knowledgeCollectionOriginal");wait(lambda:not root.property("pageBusy"))
            page=variant(root.property("pageView"));self.assertEqual(page["text"],"Original rotor instructions")
            self.assertEqual(page["collection_memberships"][0]["origin"],self.rows[0]["origin"])
        finally:
            view.close();view.setSource(QUrl());delete(view);host.bridge.shutdown();delete(host)
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()


if __name__=="__main__":unittest.main()
