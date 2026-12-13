"""Search-result identity survives source replacement through the native reader."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tests"))

from PySide6.QtCore import QObject, QPoint, Qt, QUrl, Signal, Slot
from PySide6.QtTest import QTest
from backend import knowledge_atlas as atlas
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
import test_knowledge_ui as ui


class FrozenSearchHost(QObject):
    """Use the real existing worker, retaining the already displayed query."""
    knowledgeUpdated = Signal(str)
    knowledgeImportFinished = Signal(str)
    knowledgePageReady = Signal(str)

    def __init__(self, store, query, snapshot):
        super().__init__()
        self.store, self.query, self.captured = store, query, snapshot
        self.bridge = KnowledgeHost(root=store)
        self.bridge.pageReady.connect(self.knowledgePageReady.emit)
        self.requests = []

    @Slot(str, str, result=str)
    def knowledgeSnapshot(self, query, kind):
        return json.dumps(self.captured) if query == self.query else self.bridge.snapshot(query, kind)

    @Slot(str, result=str)
    def knowledgeDetail(self, source):
        return self.bridge.detail(source)

    @Slot(str, int, result=bool)
    def knowledgePage(self, source, page):
        self.requests.append((source, page, ""))
        return self.bridge.page(source, page)

    @Slot(str, int, str, result=bool)
    def knowledgePageRevision(self, source, page, revision):
        self.requests.append((source, page, revision))
        return self.bridge.page(source, page, revision=revision)


class ControlledDetailHost(ui.AtlasHost):
    def __init__(self, store):
        super().__init__(store)
        self.detail_hook = None
        self.detail_override = None

    @Slot(str, result=str)
    def knowledgeDetail(self, source):
        if self.detail_hook:
            hook, self.detail_hook = self.detail_hook, None
            hook()
        if self.detail_override is not None:
            return json.dumps(self.detail_override)
        return super().knowledgeDetail(source)


class KnowledgeSearchRevisionTests(unittest.TestCase):
    setUpClass = classmethod(ui.KnowledgeUiTests.setUpClass.__func__)

    def setUp(self):
        self.temporary = TemporaryDirectory(prefix="gg-search-revision-")
        try:
            self.budget = ArtifactBudget(Path(self.temporary.name))
            self.budget.__enter__()
            self.host = ControlledDetailHost(self.budget.path / "atlas")
            self.real_hosts = []
            self.warnings = []
            self.view = ui.QQuickView()
            self.view.engine().warnings.connect(
                lambda errors: self.warnings.extend(error.toString() for error in errors))
            self.view.setResizeMode(ui.QQuickView.SizeRootObjectToView)
            self.view.setSource(QUrl.fromLocalFile(str(ui.PROJECT / "qml/components/KnowledgeSurface.qml")))
            self.assertEqual(self.view.status(), ui.QQuickView.Ready,
                             [error.toString() for error in self.view.errors()])
            self.root = self.view.rootObject()
            self.root.setProperty("surfaceHost", self.host)
            self.view.resize(1280, 800)
            self.view.show()
            QTest.qWait(30)
        except BaseException:
            try:
                if hasattr(self, "budget"):
                    self.budget.__exit__(*sys.exc_info())
            finally:
                self.temporary.cleanup()
            raise

    def tearDown(self):
        try:
            for host in self.real_hosts:
                host.bridge.shutdown()
            self.view.close()
            self.view.setSource(QUrl())
            self.app.processEvents()
            self.assertEqual(self.warnings, [])
            self.budget.check_budget()
        finally:
            try:
                self.budget.__exit__(*sys.exc_info())
            finally:
                self.temporary.cleanup()

    def cli(self, *args):
        code, stdout, stderr, trigger = run_bounded(
            [sys.executable, "-X", "utf8", "-B", str(PROJECT / "gg-knowledge"),
             "--root", str(self.host.store), *args], cwd=PROJECT,
            timeout=10, max_output_bytes=65536)
        self.assertEqual((code, trigger), (0, "NONE"), stderr.decode("utf-8", "replace"))
        return json.loads(stdout)

    def fixture(self):
        source = self.budget.path / "manual.txt"
        old = "Cover, unchanged.\fOld cold context. Searchneedle. The clearance is 0.04 mm."
        new = "Cover, unchanged.\fNew heated context. Searchneedle. The clearance is 0.04 mm."
        source.write_text(old, encoding="utf-8")
        store = self.budget.path / "atlas-real"
        imported = atlas.import_paths([str(source)], root=store)
        self.assertEqual(imported["status"], "IMPORTED", imported)
        captured = atlas.snapshot("Searchneedle", root=store)
        self.assertEqual(len(captured["hits"]), 1)
        hit = captured["hits"][0]
        self.assertEqual(hit["page"], 2)
        self.assertEqual(hit["revision"], atlas.source_page(hit["source_id"], 2, root=store)["revision"])
        host = FrozenSearchHost(store, "Searchneedle", captured)
        self.real_hosts.append(host)
        self.host = host
        self.root.setProperty("surfaceHost", host)
        self.root.setProperty("searchQuery", "Searchneedle")
        self.root.refresh()
        QTest.qWait(30)
        return source, old, new, captured, hit

    def hit_item(self, item, source, page):
        if item.property("nodeId") == source:
            data = ui.variant(item.property("modelData"))
            if isinstance(data, dict) and data.get("page") == page:
                return item
        for child in item.childItems():
            found = self.hit_item(child, source, page)
            if found is not None:
                return found
        return None

    def click_hit(self, source, page):
        item = self.hit_item(self.root, source, page)
        self.assertIsNotNone(item, "The actual search-result delegate must exist")
        center = item.mapToScene(item.boundingRect().center())
        QTest.mouseClick(self.view, Qt.LeftButton, Qt.NoModifier,
                         QPoint(round(center.x()), round(center.y())))
        self.app.processEvents()

    def wait_page(self):
        for _ in range(300):
            self.app.processEvents()
            if not self.root.property("pageBusy"):
                break
            QTest.qWait(10)
        self.assertFalse(self.root.property("pageBusy"), "The existing native page worker must finish")
        return ui.variant(self.root.property("pageView"))

    def emit_page(self, source="A", page=2, revision=None, text="Saved context."):
        self.host.knowledgePageReady.emit(json.dumps({
            "status": "TEXT_READY", "source_id": source, "page": page, "pages": 3,
            "revision": revision or self.host.revisions.get(source, ""), "text": text}))
        self.app.processEvents()

    def show_fake_hit(self, revision):
        hit = {"node_id": "A", "source_id": "A", "source_title": "Captured source",
               "page": 2, "text": "Shared words."}
        if revision is not None:
            hit["revision"] = revision
        snapshot = json.loads(self.host.knowledgeSnapshot("", "ALL"))
        snapshot["hits"] = [hit]
        self.root.setProperty("searchQuery", "Shared")
        self.root.applySnapshot(snapshot)
        QTest.qWait(30)
        return hit

    def test_actual_hit_click_opens_captured_old_page_bytes_and_matches_cli(self):
        source, old, new, captured, hit = self.fixture()
        self.assertEqual(self.cli("search", "Searchneedle")["hits"], captured["hits"])
        self.assertEqual(json.loads(self.host.knowledgeSnapshot("Searchneedle", "ALL"))["hits"], captured["hits"])
        source.write_text(new, encoding="utf-8")
        replacement = atlas.import_paths([str(source)], root=self.host.store)
        self.assertEqual(replacement["status"], "IMPORTED", replacement)
        current = atlas.source_page(hit["source_id"], 2, root=self.host.store)
        self.assertNotEqual(current["revision"], hit["revision"])
        # Current detail is deliberately newer than the retained, clickable row.
        self.assertEqual(json.loads(self.host.knowledgeDetail(hit["source_id"]))["node"]["revision"], current["revision"])
        self.click_hit(hit["source_id"], 2)
        page = self.wait_page()
        self.assertEqual(self.host.requests, [(hit["source_id"], 2, hit["revision"])])
        self.assertEqual(page["text"], old.split("\f")[1])
        self.assertEqual(page["pinned_revision"], hit["revision"])
        self.assertTrue(page["historical"])
        self.assertTrue(any(path.read_bytes() == old.encode("utf-8") for path in (self.host.store / "blobs").iterdir()))
        saved = self.cli("page", hit["source_id"], "2", "--revision", hit["revision"])
        for key in ("source_id", "page", "revision", "text", "historical", "current_revision"):
            self.assertEqual(page[key], saved[key], key)
        self.host.knowledgeUpdated.emit(self.host.bridge.snapshot("Searchneedle", "ALL"))
        self.app.processEvents()
        self.assertEqual(ui.variant(self.root.property("pageView"))["revision"], hit["revision"])
        self.root.openPage(hit["source_id"], 2)
        latest = self.wait_page()
        self.assertEqual(latest["text"], new.split("\f")[1])
        self.assertEqual(latest["pinned_revision"], "")
        self.assertEqual(latest["revision"], current["revision"])
        self.budget.check_budget()

    def test_unknown_hit_revision_reports_missing_without_current_fallback(self):
        _, _, _, _, hit = self.fixture()
        invalid = dict(hit, revision="missing-owned-revision")
        self.root.selectSearchHit(invalid)
        self.assertIsNone(self.wait_page())
        self.assertEqual(self.host.requests, [(hit["source_id"], 2, invalid["revision"])])
        self.assertEqual(self.root.property("notice"), "Den sparade källrevisionen saknas.")

    def test_legacy_unpinned_hit_opens_current_with_explicit_uncertainty(self):
        self.show_fake_hit(None)
        self.click_hit("A", 2)
        self.assertEqual(self.host.pages, [("A", 2)])
        self.assertEqual(self.host.revision_pages, [])
        self.emit_page(text="Current context, original query revision unknown.")
        page = ui.variant(self.root.property("pageView"))
        self.assertEqual(page["pinned_revision"], "")
        self.assertTrue(page["unverified_hit"])
        self.assertIn("ursprungliga version kan inte verifieras", self.root.property("notice"))

    def test_captured_hit_ignores_retargeting_and_reentrant_late_detail(self):
        hit = self.show_fake_hit("s" * 64)
        self.host.detail_override = {"status": "DETAIL", "source_id": "B",
                                     "node": {"id": "B", "kind": "SOURCE"}}
        self.root.selectSearchHit(hit)
        self.assertEqual(self.host.pages + self.host.revision_pages, [])
        self.host.detail_override = None
        self.host.detail_hook = lambda: self.root.loadScene(ui.variant(self.root.property("exampleScene")))
        self.root.selectSearchHit(hit)
        self.assertEqual(self.host.pages + self.host.revision_pages, [])
        self.assertIsNone(ui.variant(self.root.property("selectedNode")))
        self.assertIsNone(ui.variant(self.root.property("pageView")))

    def test_queued_pin_and_identity_generation_fences_reject_stale_root_replies(self):
        saved = "s" * 64
        hit = self.show_fake_hit(saved)
        self.root.openPage("B", 1)
        self.root.selectSearchHit(hit)
        self.assertEqual(ui.variant(self.root.property("queuedPage"))["source_revision"], saved)
        self.emit_page("B", 1, self.host.revisions["B"], "Superseded page.")
        self.assertEqual(self.host.revision_pages, [("A", 2, saved)])
        active = ui.variant(self.root.property("requestedPage"))
        self.emit_page("B", 2, self.host.revisions["B"], "Wrong source.")
        self.assertEqual(ui.variant(self.root.property("requestedPage")), active)
        self.emit_page("A", 3, saved, "Wrong page.")
        self.assertEqual(ui.variant(self.root.property("requestedPage")), active)
        self.assertIsNone(ui.variant(self.root.property("pageView")))
        self.emit_page(revision=saved)
        self.assertEqual(ui.variant(self.root.property("pageView"))["pinned_revision"], saved)
        self.root.selectSearchHit(hit)
        self.root.loadScene(ui.variant(self.root.property("exampleScene")))
        self.emit_page(revision=saved, text="Late reply from a former root generation.")
        self.assertIsNone(ui.variant(self.root.property("pageView")))
        self.assertEqual(self.host.pages, [("B", 1)])


if __name__ == "__main__":
    unittest.main()
