"""Exercise the native raster explorer without a live desktop or network."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQuick import QQuickItem, QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget


def variant(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def visual_item(item: QQuickItem, name: str):
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = visual_item(child, name)
        if found is not None:
            return found
    return None


class AtlasHost(QObject):
    knowledgeUpdated = Signal(str)
    knowledgeImportFinished = Signal(str)
    knowledgePageReady = Signal(str)

    def __init__(self, knowledge_root):
        super().__init__()
        self.knowledge_root = knowledge_root
        self.pages = []
        self.revision_pages = []
        self.imports = []
        self.scene = None
        self.revisions = {"A": "a" * 64, "B": "b" * 64}

    @Slot(str, result=str)
    def knowledgeScene(self, scene_id):
        return json.dumps({"status": "SCENE_READY", "scene": self.scene})

    @Slot(str, result=str)
    def knowledgeObject(self, key):
        from backend.knowledge_objects import detail

        return json.dumps(detail(key, root=self.knowledge_root))

    @Slot(str, str, result=str)
    def knowledgeSnapshot(self, query, kind):
        return json.dumps({
            "status": "READY", "nodes": [
                {"id": "A", "label": "First manual", "kind": "SOURCE", "revision": self.revisions["A"]},
                {"id": "B", "label": "Second manual", "kind": "SOURCE", "revision": self.revisions["B"]},
            ],
            "sources": [{"id": key, "title": key, "kind": "SOURCE", "revision": revision}
                        for key, revision in self.revisions.items()],
            "scenes": [], "hits": [], "edges": [],
            "counts": {"sources": 2, "pages": 6},
        })

    @Slot(str, result=str)
    def knowledgeDetail(self, node_id):
        return json.dumps({"status": "DETAIL", "source_id": node_id,
                           "node": {"id": node_id, "label": node_id, "kind": "SOURCE",
                                    "revision": self.revisions.get(node_id, "")},
                           "passages": []})

    @Slot(str, int, result=bool)
    def knowledgePage(self, source_id, page):
        self.pages.append((source_id, page))
        return True

    @Slot(str, int, str, result=bool)
    def knowledgePageRevision(self, source_id, page, revision):
        self.revision_pages.append((source_id, page, revision))
        return True

    @Slot(str, result=bool)
    def knowledgeImport(self, paths):
        self.imports.append(json.loads(paths))
        return True


class KnowledgeUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
            for name in ("consola.ttf", "consolab.ttf"):
                if (fonts / name).is_file():
                    QFontDatabase.addApplicationFont(str(fonts / name))
            cls.app.setFont(QFont("Consolas"))

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        budget = ArtifactBudget(Path(scratch.name))
        budget.__enter__()
        self.addCleanup(budget.__exit__, None, None, None)
        self.host = AtlasHost(budget.path)
        self.warnings = []
        self.view = QQuickView()
        self.view.engine().warnings.connect(
            lambda errors: self.warnings.extend(error.toString() for error in errors))
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.setSource(QUrl.fromLocalFile(str(PROJECT / "qml/components/KnowledgeSurface.qml")))
        self.assertEqual(self.view.status(), QQuickView.Ready,
                         [error.toString() for error in self.view.errors()])
        self.root = self.view.rootObject()
        self.root.setProperty("surfaceHost", self.host)
        self.view.resize(1280, 800)
        self.view.show()
        QTest.qWait(30)

    def tearDown(self):
        self.view.close()
        self.assertEqual(self.warnings, [])
        self.view.setSource(QUrl())
        self.app.processEvents()

    def click(self, name):
        item = visual_item(self.root, name)
        self.assertIsNotNone(item, name)
        center = item.mapToScene(item.boundingRect().center())
        QTest.mouseClick(self.view, Qt.LeftButton, Qt.NoModifier,
                         QPoint(round(center.x()), round(center.y())))
        self.app.processEvents()

    def test_raster_navigation_at_desktop_sizes(self):
        raster = visual_item(self.root, "knowledgeRasterView")
        for _ in range(100):
            if raster.property("imageReady"):
                break
            QTest.qWait(20)
        self.assertTrue(raster.property("imageReady"), "Bundled example raster did not load")
        for width, height in ((1280, 800), (900, 600)):
            with self.subTest(width=width, height=height):
                self.view.resize(width, height)
                self.app.processEvents()
                self.click("knowledgeHotspot0")
                self.assertEqual(variant(self.root.property("selectedHotspot"))["id"], "nucleus")
                self.click("knowledgeZoomIn")
                self.assertGreater(raster.property("zoom"), 1)
                self.click("knowledgeZoomReset")
                self.assertEqual(raster.property("zoom"), 1)
                self.root.back()

    def test_source_navigation_uses_latest_request_and_full_text(self):
        self.root.selectNode("A", True, 1)
        self.root.selectNode("B", True, 2)
        self.assertEqual(self.host.pages, [("A", 1)])
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1,
            "revision": self.host.revisions["A"],
            "pages": 3, "text": "Older response must not replace the current selection.",
        }))
        self.app.processEvents()
        self.assertEqual(self.host.pages, [("A", 1), ("B", 2)])
        self.assertIsNone(variant(self.root.property("pageView")))
        full_text = "<Untrusted markup is plain source text>\n" + "A complete source page. " * 150
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "B", "page": 2,
            "revision": self.host.revisions["B"],
            "pages": 3, "text": full_text,
        }))
        self.app.processEvents()
        self.assertTrue(self.root.property("showingText"))
        self.assertEqual(variant(self.root.property("pageView"))["source_id"], "B")
        text = visual_item(self.root, "knowledgeSourceText")
        self.assertEqual(text.property("text"), full_text)

    def test_portrait_overview_matches_visible_raster_and_pans(self):
        image = PROJECT / "knowledge/design/wallet-popup-v1/concept.png"
        self.root.loadScene({"id": "portrait", "title": "Portrait", "image_url": image.as_uri(),
                             "hotspots": [], "illustrative": True})
        raster = visual_item(self.root, "knowledgeRasterView")
        for _ in range(100):
            if raster.property("imageReady"):
                break
            QTest.qWait(20)
        self.assertTrue(raster.property("imageReady"))
        raster.focusPoint(0.5, 0.5, 2.5)
        overview = visual_item(self.root, "knowledgeRasterOverview")
        for _ in range(100):
            if overview.isVisible():
                break
            QTest.qWait(20)
        self.assertTrue(overview.isVisible())
        viewport = visual_item(self.root, "knowledgeRasterViewport")
        image = visual_item(self.root, "knowledgeRasterImage")
        region = visual_item(self.root, "knowledgeRasterVisibleRegion")
        self.assertAlmostEqual(region.width() / overview.width(),
                               min(1, viewport.width() / image.width()), places=3)
        before = viewport.property("contentY")
        target = overview.mapToScene(QPointF(overview.width() * 0.5, overview.height() * 0.9))
        QTest.mouseClick(self.view, Qt.LeftButton, Qt.NoModifier,
                         QPoint(round(target.x()), round(target.y())))
        QTest.qWait(20)
        self.assertGreater(viewport.property("contentY"), before)
        self.assertEqual(raster.property("zoom"), 2.5)

    def test_zoom_to_detail_uses_hotspot_position_after_seek(self):
        image = PROJECT / "qml/assets/knowledge-cell.png"
        timeline = {
            "duration_seconds": 2, "interpolation": "linear",
            "keyframes": [{"time": 0, "state": {"x": 0.2}}, {"time": 2, "state": {"x": 0.8}}],
            "hotspots": [{"id": "moving", "x": "x"}],
        }
        self.host.scene = {"id": "moving", "title": "Moving", "image_url": image.as_uri(),
                           "illustrative": True, "timeline": timeline,
                           "hotspots": [{"id": "moving", "x": 0.2, "y": 0.5, "label": "Part"}]}
        self.root.openScene("moving")
        raster = visual_item(self.root, "knowledgeRasterView")
        for _ in range(100):
            if raster.property("imageReady"):
                break
            QTest.qWait(20)
        self.assertTrue(raster.property("imageReady"))
        self.click("knowledgeHotspot0")
        self.root.setProperty("sceneTime", 2)
        self.assertAlmostEqual(variant(self.root.property("displayedHotspots"))[0]["x"], 0.8)
        self.click("knowledgeFocusDetail")
        QTest.qWait(20)
        viewport = visual_item(self.root, "knowledgeRasterViewport")
        self.assertGreater(viewport.property("contentX"), viewport.width() * 0.7)

    def test_unknown_or_changed_source_revision_is_not_displayed(self):
        expected = "Källan har ändrats eller kunde inte kontrolleras. Öppna källsidan igen för att läsa aktuell version."
        known = self.host.revisions["A"]
        for current, returned in ((known, None), (known, "c" * 64), ("", known)):
            with self.subTest(current_known=bool(current), returned_known=returned is not None):
                self.host.revisions["A"] = current
                self.root.openPage("A", 1)
                reply = {"status": "TEXT_READY", "source_id": "A", "page": 1,
                         "pages": 3, "text": "Unverified response must stay hidden."}
                if returned is not None:
                    reply["revision"] = returned
                self.host.knowledgePageReady.emit(json.dumps(reply))
                self.app.processEvents()
                self.assertIsNone(variant(self.root.property("pageView")))
                self.assertFalse(self.root.property("pageBusy"))
                self.assertEqual(self.root.property("notice"), expected)
                self.assertEqual(visual_item(self.root, "knowledgeSourceText").property("text"), "")

    def test_saved_revision_survives_refresh_and_current_open_is_separate(self):
        saved = "s" * 64
        current = self.host.revisions["A"]
        self.root.setProperty("selectedHotspot", {"label": "Saved citation", "citations": [
            {"source_id": "A", "page": 1, "revision": saved, "stale": True,
             "quote": "Shared unchanged sentence."}]})
        self.app.processEvents()
        self.click("knowledgeSavedSource0")
        self.assertEqual(self.host.revision_pages, [("A", 1, saved)])
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": saved, "historical": True, "current_revision": current,
            "text": "Earlier context. Shared unchanged sentence.",
        }))
        self.app.processEvents()
        self.assertEqual(variant(self.root.property("pageView"))["pinned_revision"], saved)
        old_text = visual_item(self.root, "knowledgeSourceText").property("text")
        self.host.revisions["A"] = "n" * 64
        self.host.knowledgeUpdated.emit(self.host.knowledgeSnapshot("", "ALL"))
        self.app.processEvents()
        self.assertEqual(visual_item(self.root, "knowledgeSourceText").property("text"), old_text)
        self.assertEqual(self.host.pages, [])
        self.click("knowledgeCurrentSource0")
        self.assertEqual(self.host.pages, [("A", 1)])
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": self.host.revisions["A"],
            "text": "New context. Shared unchanged sentence.",
        }))
        self.app.processEvents()
        self.assertEqual(variant(self.root.property("pageView"))["pinned_revision"], "")
        self.assertNotEqual(visual_item(self.root, "knowledgeSourceText").property("text"), old_text)

    def test_saved_revision_rejects_different_or_missing_revision_without_fallback(self):
        saved = "s" * 64
        self.root.openPageRevision("A", 1, saved)
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": self.host.revisions["A"], "text": "Wrong current context.",
        }))
        self.app.processEvents()
        self.assertIsNone(variant(self.root.property("pageView")))
        self.root.openPageRevision("A", 1, saved)
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "ERROR", "reason": "SOURCE_REVISION_NOT_FOUND",
        }))
        self.app.processEvents()
        self.assertIsNone(variant(self.root.property("pageView")))
        self.assertEqual(self.root.property("notice"), "Den sparade källrevisionen saknas.")
        self.assertEqual(self.host.pages, [])

    def test_queued_source_request_and_object_citations_keep_saved_revision(self):
        saved = "s" * 64
        self.root.setProperty("selectedObject", {"key": "fixture:object", "claims": [
            {"citations": [{"source_id": "B", "page": 2, "revision": saved,
                            "quote": "Shared unchanged sentence.", "stale": True}]}]})
        self.assertEqual(variant(self.root.property("passages"))[0]["revision"], saved)
        self.root.openPage("A", 1)
        self.root.openPageRevision("B", 2, saved)
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": self.host.revisions["A"], "text": "Superseded reply.",
        }))
        self.app.processEvents()
        self.assertEqual(self.host.revision_pages, [("B", 2, saved)])
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "B", "page": 2, "pages": 3,
            "revision": saved, "text": "Saved original context.",
        }))
        self.app.processEvents()
        self.assertEqual(variant(self.root.property("pageView"))["revision"], saved)
        self.assertEqual(visual_item(self.root, "knowledgeSourceText").property("text"),
                         "Saved original context.")

    def test_real_page_worker_returns_explicit_saved_context(self):
        from backend import knowledge_atlas as atlas
        from backend.knowledge_host import KnowledgeHost

        folder = self.host.knowledge_root
        source = folder / "manual.txt"
        source.write_text("Earlier context. Shared unchanged sentence.", encoding="utf-8")
        imported = atlas.import_paths([str(source)], root=folder)["results"][0]
        source_id = imported["source_id"]
        saved = atlas.source_page(source_id, root=folder)["revision"]
        source.write_text("New context. Shared unchanged sentence.", encoding="utf-8")
        atlas.import_paths([str(source)], root=folder)
        host = KnowledgeHost(root=folder)
        replies = []
        host.pageReady.connect(lambda raw: replies.append(json.loads(raw)))
        try:
            self.assertTrue(host.page(source_id, 1, revision=saved))
            for _ in range(250):
                self.app.processEvents()
                if replies:
                    break
                QTest.qWait(10)
            self.assertTrue(replies, "The real page worker did not return")
            self.assertEqual(replies[0]["revision"], saved)
            self.assertEqual(replies[0]["text"], "Earlier context. Shared unchanged sentence.")
            self.assertTrue(replies[0]["historical"])
        finally:
            host.shutdown()
            host.deleteLater()
            self.app.processEvents()

    def test_back_to_selected_source_restores_saved_revision_without_current_request(self):
        saved = "s" * 64
        self.root.selectNode("A", True, 1)
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": self.host.revisions["A"], "text": "Current context.",
        }))
        self.root.openPageRevision("A", 1, saved)
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": "A", "page": 1, "pages": 3,
            "revision": saved, "text": "Saved context.",
        }))
        self.app.processEvents()
        self.root.rememberObjectView()
        self.root.loadScene(variant(self.root.property("exampleScene")))
        self.root.back()
        self.assertEqual(self.host.pages, [("A", 1)])
        self.assertEqual(self.host.revision_pages, [("A", 1, saved), ("A", 1, saved)])
        self.assertEqual(variant(self.root.property("requestedPage"))["source_revision"], saved)

    def test_partial_import_and_stale_scene_are_visible(self):
        paths = ["file:///selected/manual.pdf", "file:///selected/broken.pdf"]
        self.root.importFiles(paths)
        self.assertEqual(self.host.imports, [paths])
        self.host.knowledgeImportFinished.emit(json.dumps({
            "status": "IMPORTED", "imported": 1, "cached": 0, "errors": 1,
            "results": [{"status": "IMPORTED", "title": "Manual"},
                        {"status": "ERROR", "title": "Broken", "reason": "INVALID_PDF"}],
        }))
        self.app.processEvents()
        self.assertFalse(self.root.property("importBusy"))
        self.assertEqual(len(variant(self.root.property("importMessages"))), 1)
        self.assertIn("Broken", variant(self.root.property("importMessages"))[0])
        report = self.root.findChild(QObject, "knowledgeImportReport")
        self.assertIsNotNone(report)
        self.assertTrue(report.property("visible"))
        report.close()
        image_url = (PROJECT / "qml/assets/knowledge-cell.png").as_uri()
        self.root.loadScene({"id": "older-view", "title": "Earlier illustration", "image_url": image_url,
                             "illustrative": False, "stale": True, "notice": "The source was changed.",
                             "hotspots": []})
        self.app.processEvents()
        self.assertFalse(self.root.property("canPrepareQuestion"))
        warning = visual_item(self.root, "knowledgeStaleNotice")
        self.assertTrue(warning.isVisible())
        self.assertEqual(warning.property("text"), "The source was changed.")

    def test_active_scene_is_revalidated_after_material_update(self):
        self.host.scene = {"id": "saved-scene", "title": "Published object",
                           "image_url": (PROJECT / "qml/assets/knowledge-cell.png").as_uri(),
                           "illustrative": False, "hotspots": [], "stale": False}
        self.root.openScene("saved-scene")
        self.app.processEvents()
        self.assertFalse(self.root.property("sceneStale"))
        self.host.scene["stale"] = True
        self.host.scene["notice"] = "The document context was revised."
        self.host.knowledgeUpdated.emit(self.host.knowledgeSnapshot("", "ALL"))
        self.app.processEvents()
        self.assertTrue(self.root.property("sceneStale"))
        self.assertFalse(self.root.property("canPrepareQuestion"))


if __name__ == "__main__":
    unittest.main()
