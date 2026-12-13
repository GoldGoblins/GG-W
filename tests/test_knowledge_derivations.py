"""Selective cited-page impact, immutable declarations and portable provenance.

Run against the installed application, not a candidate builder:
  .venv-windows/Scripts/python.exe -X utf8 -B -m unittest tests.test_knowledge_derivations
"""
from __future__ import annotations

import copy
import gc
import json
import os
from pathlib import Path
import sys
import threading
import time
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tests"))

from PySide6.QtCore import QObject, QMetaObject, QRectF, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QFont, QPainter, QPageSize, QPdfWriter
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from backend import knowledge_atlas as atlas, knowledge_scenes as scenes, knowledge_objects as objects
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.platform_support import local_file_path
from backend.test_artifact_budget import ArtifactBudget
import test_knowledge_ui as ui


class DerivationTests(unittest.TestCase):
    setUpClass = classmethod(ui.KnowledgeUiTests.setUpClass.__func__)
    quote = "The clearance is 0.04 mm."
    old = "Cold unloaded experiment. The clearance is 0.04 mm. Old context.\fIndependent page stays identical."
    new = "Hot loaded experiment. The clearance is 0.04 mm. New context.\fIndependent page stays identical."
    actor = {"id": "human:fixture", "label": "Fixture author", "kind": "HUMAN"}

    def setUp(self):
        self.temporary = self.enterContext(TemporaryDirectory(prefix="gg-provenance-"))
        self.budget = self.enterContext(ArtifactBudget(Path(self.temporary)))
        self.root = self.budget.path / "atlas"
        self.path = self.budget.path / "manual.txt"
        self.path.write_text(self.old, encoding="utf-8")
        result = atlas.import_paths([str(self.path)], root=self.root)
        self.assertEqual(result["status"], "IMPORTED", result)
        self.source = result["results"][0]["source_id"]
        self.original = atlas.source_page(self.source, 1, root=self.root)
        self.hosts = []
        self.addCleanup(self.close_hosts)

    def close_hosts(self):
        for host in self.hosts:
            host.shutdown()
            host._pool.shutdown(wait=True, cancel_futures=True)
        self.budget.check_budget()

    def citation(self, page=1, revision=None, quote=None):
        return dict(source_id=self.source, revision=revision or self.original["revision"], page=page,
                    quote=quote or (self.quote if page == 1 else "Independent page stays identical."))

    def add(self, kind="RAW_NOTE", text="Cold reading.", citations=None, inputs=None, **extra):
        result = atlas.add_derivation(dict(kind=kind, text=text, actor=self.actor,
            citations=[] if citations is None else citations, inputs=inputs or [], **extra), root=self.root)
        self.assertEqual(result["status"], "DERIVATION_ADDED", result)
        return result["revision"]

    def replace(self):
        self.path.write_text(self.new, encoding="utf-8")
        result = atlas.import_paths([str(self.path)], root=self.root)
        self.assertEqual(result["status"], "IMPORTED", result)
        self.assertEqual(result["results"][0]["source_id"], self.source)
        self.current = atlas.source_page(self.source, 1, root=self.root)
        return self.current

    def cli(self, *args, root=None, okay=True):
        code, stdout, stderr, trigger = run_bounded(
            [sys.executable, "-X", "utf8", "-B", str(PROJECT / "gg-knowledge"),
             "--root", str(root or self.root), *args], cwd=PROJECT, timeout=30, max_output_bytes=1024 * 1024)
        self.assertEqual(trigger, "NONE")
        self.assertEqual(code, 0 if okay else 1, stderr.decode("utf-8", "replace"))
        return json.loads(stdout)

    def test_selective_page_context_retains_unrelated_relation_and_derivation(self):
        changed = atlas.add_relation(dict(claim="Cold clearance", relation_type="SUPPORTS", citations=[self.citation()]), root=self.root)
        stable = atlas.add_relation(dict(claim="Independent summary", relation_type="SUPPORTS", citations=[self.citation(2)]), root=self.root)
        raw = self.add(citations=[self.citation()])
        interpretation = self.add("INTERPRETATION", "Interpreted cold evidence.", inputs=[raw["id"]])
        guidance = self.add("GUIDANCE", "Cold guidance.", inputs=[interpretation["id"]])
        independent = self.add("SUMMARY", "Independent summary.", citations=[self.citation(2)])
        self.replace()
        relations = {v["id"]: v for v in atlas.relations(root=self.root)["relations"]}
        self.assertEqual(relations[changed["relation"]["id"]]["status"], "STALE")
        stable_citation = relations[stable["relation"]["id"]]["citations"][0]
        self.assertEqual(relations[stable["relation"]["id"]]["status"], "SOURCE_BOUND")
        self.assertEqual(stable_citation["impact"], "UNCHANGED_CITED_PAGE")
        self.assertTrue(stable_citation["revision_changed"])
        self.assertEqual(stable_citation["revision"], self.original["revision"])
        values = {v["id"]: v for v in atlas.derivations(root=self.root)["revisions"]}
        self.assertTrue(all(values[r["id"]]["affected"] for r in (raw, interpretation, guidance)))
        self.assertFalse(values[independent["id"]]["affected"])
        impact = values[raw["id"]]["citations"][0]
        self.assertTrue(impact["quote_preserved"])
        self.assertEqual((impact["impact"], impact["meaning"]), ("CHANGED_CITED_PAGE", "NOT_INFERRED"))
        self.assertEqual(len(values), 4)

    def test_revisions_keep_raw_interpretation_guidance_and_older_decisions_separate(self):
        raw = self.add(citations=[self.citation()])
        interpretation = self.add("INTERPRETATION", "Interpretation one.", inputs=[raw["id"]])
        decision = self.add("DECISION", "Original decision.", inputs=[interpretation["id"]])
        guidance = self.add("GUIDANCE", "Guidance one.", inputs=[decision["id"]])
        self.replace()
        fresh = self.add("GUIDANCE", "Guidance revised after deliberate reread.",
            citations=[self.citation(revision=self.current["revision"])],
            record_id=guidance["record_id"], previous_id=guidance["id"])
        revisions = {v["id"]: v for v in atlas.derivations(root=self.root)["revisions"]}
        self.assertEqual(len(revisions), 5)
        self.assertEqual(revisions[decision["id"]]["text"], "Original decision.")
        self.assertTrue(revisions[decision["id"]]["affected"])
        self.assertFalse(revisions[guidance["id"]]["is_current"])
        self.assertTrue(revisions[fresh["id"]]["is_current"])
        self.assertFalse(revisions[fresh["id"]]["affected"])
        self.assertEqual(len({raw["record_id"], interpretation["record_id"], decision["record_id"], guidance["record_id"]}), 4)
        invalid = atlas.add_derivation(dict(kind="GUIDANCE", text="Overwrite old decision", actor=self.actor,
            inputs=[raw["id"]], record_id=decision["record_id"], previous_id=decision["id"]), root=self.root)
        self.assertEqual(invalid["reason"], "DERIVATION_KIND_REQUIRES_SEPARATE_RECORD")

    def test_conflicting_head_and_invalid_citation_never_overwrite_history(self):
        original = self.add()
        second = self.add(text="Second raw revision.", record_id=original["record_id"], previous_id=original["id"])
        request = dict(kind="RAW_NOTE", text="Late writer", actor=self.actor, record_id=original["record_id"], previous_id=original["id"])
        self.assertEqual(atlas.add_derivation(request, root=self.root)["reason"], "DERIVATION_HEAD_CHANGED")
        request.update(record_id=second["record_id"], previous_id=second["id"], citations=[self.citation(2, quote=self.quote)])
        self.assertEqual(atlas.add_derivation(request, root=self.root)["reason"], "CITATION_QUOTE_NOT_ON_PAGE")
        self.assertEqual(atlas.derivations(root=self.root)["counts"]["revisions"], 2)
        self.assertEqual(atlas.add_derivation(dict(kind="RAW_NOTE", text="No actor"), root=self.root)["reason"], "DERIVATION_ACTOR_REQUIRED")
        self.assertEqual(atlas.add_derivation(dict(kind="GUIDANCE", text="Unbound advice", actor=self.actor), root=self.root)["reason"], "DERIVATION_EVIDENCE_REQUIRED")

    def test_portable_graph_roundtrip_cross_store_preserves_actors_activities_own_edges(self):
        raw = self.add(citations=[self.citation(), self.citation(quote="Old context.")])
        interpreted = self.add("INTERPRETATION", "Two quoted findings.", inputs=[raw["id"]], citations=[self.citation(2)])
        self.replace()
        bundle = atlas.export_derivations(root=self.root)["bundle"]
        self.assertEqual(bundle, json.loads(json.dumps(bundle, ensure_ascii=False)))
        self.assertEqual(len(bundle["activities"]), 2)
        self.assertEqual(len(bundle["agents"]), 1)
        self.assertFalse(bundle["agents"][0]["verified_identity"])
        own_edges = [e for e in bundle["relations"] if e["kind"] == "CITED_SOURCE"]
        self.assertEqual(len(own_edges), 3)
        self.assertEqual({e["source"] for e in own_edges}, {raw["id"], interpreted["id"]})
        other = self.budget.path / "portable-store"
        missing = atlas.import_derivations(bundle, root=other)
        self.assertEqual(missing["reason"], "PROVENANCE_ORIGINAL_MISSING_OR_AMBIGUOUS")
        self.assertEqual(atlas.derivations(root=other)["counts"]["revisions"], 0)
        for content in (self.old, self.new):
            self.path.write_text(content, encoding="utf-8")
            self.assertEqual(atlas.import_paths([self.path], root=other)["status"], "IMPORTED")
        imported = atlas.import_derivations(bundle, root=other)
        self.assertEqual((imported["status"], imported["imported"]), ("PROVENANCE_IMPORTED", 2), imported)
        self.assertEqual(atlas.import_derivations(bundle, root=other)["cached"], 2)
        reread = atlas.export_derivations(root=other)["bundle"]
        self.assertEqual([r["id"] for r in reread["records"]], [r["id"] for r in bundle["records"]])
        self.assertEqual([c["source_digest"] for r in reread["records"] for c in r["citations"]],
                         [c["source_digest"] for r in bundle["records"] for c in r["citations"]])
        self.assertNotEqual(reread["records"][0]["citations"][0]["source_id"], self.source)
        self.assertEqual([e["context_digest"] for e in reread["entities"] if e["kind"] == "SOURCE_PAGE"],
                         [e["context_digest"] for e in bundle["entities"] if e["kind"] == "SOURCE_PAGE"])
        self.assertEqual(set(p.name for p in other.iterdir()) - {"blobs"}, {"atlas.sqlite3"})

    def test_tampered_graph_or_revision_chain_rejected_atomically(self):
        raw = self.add(citations=[self.citation()])
        self.add("DECISION", "Preserved decision", inputs=[raw["id"]])
        bundle = atlas.export_derivations(root=self.root)["bundle"]
        self.assertEqual(atlas.import_derivations(bundle, root=self.root)["cached"], 2)
        for mutate in (
            lambda b: b["activities"][0].update(responsible_agent="forged"),
            lambda b: b["entities"][-1].update(text="forged source context"),
            lambda b: b["relations"].pop(),
            lambda b: b["records"][0].update(inputs=[b["records"][-1]["id"]]),
        ):
            with self.subTest(mutate=mutate):
                damaged = copy.deepcopy(bundle)
                mutate(damaged)
                self.assertEqual(atlas.import_derivations(damaged, root=self.root)["status"], "ERROR")
                self.assertEqual(atlas.export_derivations(root=self.root)["bundle"], bundle)

    def test_cli_and_native_host_use_the_same_data_and_simultaneous_originals(self):
        raw = self.add(citations=[self.citation()])
        self.replace()
        bridge = KnowledgeHost(root=self.root)
        self.hosts.append(bridge)
        self.assertEqual(self.cli("derivations"), json.loads(bridge.derivation_command('{"op":"list"}')))
        native_export = json.loads(bridge.derivation_command('{"op":"export"}'))
        self.assertEqual(self.cli("provenance-export"), native_export)
        compared = self.cli("compare", self.source, "1", "--revision", self.original["revision"], "--quote", self.quote)
        self.assertEqual(compared["saved"]["text"], self.old.split("\f")[0])
        self.assertEqual(compared["current"]["text"], self.new.split("\f")[0])
        self.assertNotEqual(compared["saved"]["original_url"], compared["current"]["original_url"])
        self.assertEqual(local_file_path(compared["saved"]["original_url"]).read_bytes(), self.old.encode())
        self.assertEqual(local_file_path(compared["current"]["original_url"]).read_bytes(), self.new.encode())
        manifest = self.budget.path / "portable.json"
        manifest.write_text(json.dumps(native_export["bundle"]), encoding="utf-8")
        self.assertEqual(self.cli("provenance-import", str(manifest))["cached"], 1)
        self.assertEqual(native_export["bundle"]["records"][0]["id"], raw["id"])

    def test_empty_bundle_roundtrip_and_explicit_revision_limit(self):
        bundle = atlas.export_derivations(root=self.root)["bundle"]
        self.assertEqual(atlas.import_derivations(bundle, root=self.root)["imported"], 0)
        with patch.object(atlas, "MAX_DERIVATION_REVISIONS", 1):
            raw = self.add()
            denied = atlas.add_derivation(dict(kind="RAW_NOTE", text="Would exceed revision cap", actor=self.actor,
                record_id=raw["record_id"], previous_id=raw["id"]), root=self.root)
            self.assertEqual(denied["reason"], "DERIVATION_REVISION_LIMIT")
            self.assertEqual(atlas.derivations(root=self.root)["counts"]["revisions"], 1)

    def test_comparison_rejects_replaced_current_head_during_page_render(self):
        original_getter = atlas.page_image
        changed = False
        def guarded(*args, **kwargs):
            nonlocal changed
            result = original_getter(*args, **kwargs)
            if not changed:
                changed = True
                self.replace()
            return result
        with patch.object(atlas, "page_image", side_effect=guarded):
            result = atlas.compare_revisions(self.citation(), root=self.root)
        self.assertEqual(result["reason"], "COMPARISON_SUPERSEDED")
        self.assertNotIn("saved", result)
        self.assertEqual(atlas.compare_revisions({**self.citation(), "revision": "missing"}, root=self.root)["reason"], "SOURCE_REVISION_NOT_FOUND")

    def test_real_pdf_same_text_changed_figure_context_and_unchanged_second_page(self):
        pdf = self.budget.path / "figure.pdf"
        def draw(color):
            writer = QPdfWriter(str(pdf))
            writer.setResolution(72)
            writer.setPageSize(QPageSize(QPageSize.A4))
            painter = QPainter(writer)
            painter.setFont(QFont("Consolas", 13))
            painter.drawText(QRectF(40, 40, 450, 160), Qt.TextWordWrap, self.quote)
            painter.fillRect(QRectF(50, 210, 140, 70), QColor(color))
            writer.newPage()
            painter.drawText(QRectF(40, 40, 450, 160), Qt.TextWordWrap, "Independent page stays identical.")
            painter.end()
            del painter, writer
            gc.collect()
            self.app.processEvents()
        draw("blue")
        result = atlas.import_paths([pdf], root=self.root)
        self.assertEqual(result["status"], "IMPORTED", result)
        source_id = result["results"][0]["source_id"]
        before = atlas.source_page(source_id, root=self.root)
        citations = [dict(source_id=source_id, revision=before["revision"], page=page,
            quote=self.quote if page == 1 else "Independent page stays identical.") for page in (1, 2)]
        draw("red")
        self.assertEqual(atlas.import_paths([pdf], root=self.root)["status"], "IMPORTED")
        after = atlas.source_page(source_id, root=self.root)
        self.assertEqual(before["text"], after["text"])
        impacts = [atlas.citation_impact(c, root=self.root) for c in citations]
        self.assertEqual([v["impact"] for v in impacts], ["CHANGED_CITED_PAGE", "UNCHANGED_CITED_PAGE"])
        self.assertTrue(all(v["quote_preserved"] for v in impacts))
        self.assertEqual(list(self.root.glob(".citation-context-*")), [])
        self.budget.check_budget()

    def test_scene_and_shared_object_keep_independent_page_evidence_after_revision(self):
        from PIL import Image
        image = self.budget.path / "diagram.png"
        Image.new("RGB", (64, 64), "navy").save(image)
        manifest = dict(schema=scenes.SCHEMA, title="Independent scene", image_path=str(image), hotspots=[dict(
            id="part", label="Part", x=.5, y=.5, summary="Independent page summary", citations=[self.citation(2)],
            object=dict(key="test:provenance-part", label="Part", kind="TYPE", aliases=[]))])
        published = scenes.publish(manifest, root=self.root)
        self.assertEqual(published["status"], "SCENE_PUBLISHED", published)
        self.replace()
        scene = scenes.read(published["scene_id"], root=self.root)
        self.assertFalse(scene["scene"]["stale"])
        shared = objects.detail("test:provenance-part", root=self.root)
        self.assertEqual(shared["status"], "OBJECT_READY", shared)
        self.assertFalse(shared["object"]["claims"][0]["stale"])
        self.assertEqual(shared["object"]["summary"], "Independent page summary")

    def test_failed_pdf_proof_recovers_after_native_raster_without_poisoned_object_cache(self):
        from PIL import Image
        from test_knowledge_atlas import make_pdf
        pdf = self.budget.path / "recover.pdf"
        make_pdf(pdf, ["Old context", "Stable source evidence."])
        source = atlas.import_paths([pdf], root=self.root)["results"][0]["source_id"]
        original = atlas.source_page(source, 2, root=self.root)
        image = self.budget.path / "recovery-diagram.png"
        Image.new("RGB", (64, 64), "navy").save(image)
        payload = dict(schema=scenes.SCHEMA, title="Recovery figure", image_path=str(image), hotspots=[dict(
            id="part", label="Part", x=.5, y=.5, summary="Stable source summary", citations=[dict(
                source_id=source, revision=original["revision"], page=2, quote="Stable source evidence.")],
            object=dict(key="test:recovery-part", label="Recovery part", kind="TYPE", aliases=[]))])
        self.assertEqual(scenes.publish(payload, root=self.root)["status"], "SCENE_PUBLISHED")
        make_pdf(pdf, ["New context", "Stable source evidence."])
        atlas.import_paths([pdf], root=self.root)
        current = atlas.source_page(source, 2, root=self.root)
        with patch.object(atlas, "_worker", side_effect=ValueError("PDF_TIMEOUT")):
            failed = objects.detail("test:recovery-part", root=self.root)
        self.assertTrue(failed["object"]["context_unverified"])
        self.assertEqual(failed["object"]["summary"], "")
        for revision in (original["revision"], current["revision"]):
            self.assertEqual(atlas.page_image(source, 2, root=self.root, revision=revision)["status"], "PAGE_READY")
        recovered = objects.detail("test:recovery-part", root=self.root)
        self.assertEqual(recovered["object"]["summary"], "Stable source summary")
        self.assertFalse(recovered["object"]["context_unverified"])
        self.assertFalse(recovered["object"]["claims"][0]["stale"])


class NativeDerivationHost(QObject):
    knowledgeUpdated = Signal(str)
    knowledgeImportFinished = Signal(str)
    knowledgePageReady = Signal(str)
    knowledgeComparisonReady = Signal(str)

    def __init__(self, root):
        super().__init__()
        self.bridge = KnowledgeHost(root=root)
        self.bridge.updated.connect(self.knowledgeUpdated.emit)
        self.bridge.comparisonReady.connect(self.knowledgeComparisonReady.emit)
        self.bridge.pageReady.connect(self.knowledgePageReady.emit)
        self.hold = False
        self.requests = []

    @Slot(str, str, result=str)
    def knowledgeSnapshot(self, query, kind):
        return self.bridge.snapshot(query, kind)

    @Slot(str, result=str)
    def knowledgeDetail(self, source):
        return self.bridge.detail(source)

    @Slot(str, result=str)
    def knowledgeScene(self, source):
        return self.bridge.scene(source)

    @Slot(str, result=str)
    def knowledgeDerivation(self, raw):
        return self.bridge.derivation_command(raw)

    @Slot(str, result=bool)
    def knowledgeCompare(self, raw):
        self.requests.append(json.loads(raw))
        return True if self.hold else self.bridge.compare(raw)


class DerivationUiTests(DerivationTests):
    # Backend cases run once in DerivationTests. UI cases use the same owned
    # fixtures while exercising the installed real QML and existing worker.
    def setUp(self):
        super().setUp()
        self.native = NativeDerivationHost(self.root)
        self.hosts.append(self.native.bridge)
        self.warnings = []
        self.view = QQuickView()
        self.view.engine().warnings.connect(lambda errors: self.warnings.extend(e.toString() for e in errors))
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.setSource(QUrl.fromLocalFile(str(PROJECT / "qml/components/KnowledgeSurface.qml")))
        self.assertEqual(self.view.status(), QQuickView.Ready, [e.toString() for e in self.view.errors()])
        self.pane = self.view.rootObject()
        self.pane.setProperty("surfaceHost", self.native)
        self.view.resize(1280, 800)
        self.view.show()
        QTest.qWait(30)
        self.addCleanup(self.close_view)

    def close_view(self):
        self.view.close()
        self.view.setSource(QUrl())
        self.app.processEvents()
        self.assertEqual(self.warnings, [])

    def wait_comparison(self):
        for _ in range(300):
            self.app.processEvents()
            if not self.pane.property("comparisonBusy"):
                break
            QTest.qWait(10)
        self.assertFalse(self.pane.property("comparisonBusy"))
        return ui.variant(self.pane.property("comparisonResult"))

    def test_ui_actual_comparison_shows_both_originals_and_matches_cli(self):
        import math

        self.replace()
        self.assertTrue(self.pane.compareCitation(self.citation()))
        result = self.wait_comparison()
        self.assertEqual(result["status"], "COMPARISON_READY", result)
        dialog = self.pane.findChild(QObject, "knowledgeComparisonDialog")
        self.assertTrue(dialog.property("visible"))
        content = dialog.property("contentItem")
        texts = {name: ui.visual_item(content, name).property("text") for name in (
            "knowledgeComparisonSavedText", "knowledgeComparisonCurrentText")}
        self.assertEqual(texts["knowledgeComparisonSavedText"], self.old.split("\f")[0])
        self.assertEqual(texts["knowledgeComparisonCurrentText"], self.new.split("\f")[0])
        cli = self.cli("compare", self.source, "1", "--revision", self.original["revision"], "--quote", self.quote)
        for key in ("saved", "current", "impact"):
            native, separate_cli = dict(result[key]), dict(cli[key])
            # RSS belongs to each process; duration belongs to each read.
            # Every evidence/identity/context field still compares exactly.
            for metric, minimum in (("memory_rss_bytes", 1), ("text_ready_ms", 0)):
                if metric in native or metric in separate_cli:
                    for observation in (native, separate_cli):
                        self.assertIn(metric, observation)
                        measured = observation.pop(metric)
                        self.assertIsInstance(measured, (int, float))
                        self.assertNotIsInstance(measured, bool)
                        self.assertTrue(math.isfinite(measured))
                        self.assertGreaterEqual(measured, minimum)
            self.assertEqual(native, separate_cli)

    def test_ui_note_save_revision_history_and_export_match_cli(self):
        self.assertTrue(self.pane.openDerivations())
        body = self.pane.findChild(QObject, "knowledgeDerivationBody")
        actor = self.pane.findChild(QObject, "knowledgeDerivationActor")
        body.setProperty("text", "Native raw note.")
        actor.setProperty("text", "Native fixture author")
        self.assertTrue(self.pane.saveDerivation())
        body.setProperty("text", "Native raw note revised.")
        self.assertTrue(self.pane.saveDerivation())
        self.assertTrue(self.pane.exportDerivations())
        bundle = json.loads(self.pane.property("derivationExport"))
        self.assertEqual(bundle, self.cli("provenance-export")["bundle"])
        self.assertEqual(len(bundle["records"]), 2)
        rows = ui.variant(self.pane.property("derivationRows"))
        self.assertEqual([row["text"] for row in rows], ["Native raw note revised.", "Native raw note."])
        self.assertEqual(sum(row["is_current"] for row in rows), 1)

    def test_ui_late_closed_comparison_and_changed_current_are_rejected(self):
        self.native.hold = True
        self.assertTrue(self.pane.compareCitation(self.citation()))
        first = self.native.requests[-1]
        dialog = self.pane.findChild(QObject, "knowledgeComparisonDialog")
        QMetaObject.invokeMethod(dialog, "close", Qt.DirectConnection)
        self.app.processEvents()
        self.native.knowledgeComparisonReady.emit(json.dumps({**atlas.compare_revisions(self.citation(), root=self.root),
            "request_id": first["request_id"]}))
        self.app.processEvents()
        self.assertEqual(ui.variant(self.pane.property("comparisonResult")), {})
        # A closed request no longer owns the pane, even if its native worker
        # could complete later. A new request receives a distinct identity.
        self.assertTrue(self.pane.compareCitation(self.citation()))
        second = self.native.requests[-1]
        result = atlas.compare_revisions(self.citation(), root=self.root)
        self.replace()
        self.native.knowledgeComparisonReady.emit(json.dumps({**result, "request_id": second["request_id"]}))
        self.app.processEvents()
        checked = ui.variant(self.pane.property("comparisonResult"))
        self.assertEqual(checked["status"], "ERROR")
        self.assertNotIn("saved", checked)

    def test_ui_blocked_pdf_context_worker_keeps_timer_input_and_source_reads_live(self):
        from test_knowledge_atlas import make_pdf
        pdf = self.budget.path / "live-context.pdf"
        make_pdf(pdf, ["Cold context.", "Independent evidence."])
        source = atlas.import_paths([pdf], root=self.root)["results"][0]["source_id"]
        original = atlas.source_page(source, 2, root=self.root)
        citation = dict(source_id=source, revision=original["revision"], page=2, quote="Independent evidence.")
        relation = atlas.add_relation(dict(claim="Independent PDF conclusion", relation_type="SUPPORTS", citations=[citation]), root=self.root)["relation"]
        make_pdf(pdf, ["Hot context.", "Independent evidence."])
        atlas.import_paths([pdf], root=self.root)
        entered, release = threading.Event(), threading.Event()
        original_worker = atlas._worker
        receipts, ticks = [], []
        self.native.bridge.contextReady.connect(lambda raw: receipts.append(json.loads(raw)))
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: ticks.append(time.monotonic()))

        def blocked(*args, **kwargs):
            if kwargs.get("output") is not None and not release.is_set():
                entered.set()
                if not release.wait(8):
                    raise ValueError("TEST_RELEASE_TIMEOUT")
            return original_worker(*args, **kwargs)

        with patch.object(atlas, "_worker", side_effect=blocked):
            try:
                started = time.monotonic()
                self.pane.refresh()
                self.assertLess(time.monotonic() - started, 1, "A synchronous native refresh must not wait for PDF rendering")
                for _ in range(100):
                    if entered.is_set():
                        break
                    QTest.qWait(5)
                self.assertTrue(entered.is_set())
                pending = json.loads(self.native.bridge.detail(source))
                self.assertEqual(next(r for r in pending["relations"] if r["id"] == relation["id"])["status"], "CONTEXT_PENDING")
                search = ui.visual_item(self.pane, "knowledgeSearch")
                search.forceActiveFocus(Qt.OtherFocusReason)
                timer.start()
                for letter in "localcheck":
                    QTest.keyClick(self.view, getattr(Qt, "Key_" + letter.upper()))
                QTest.qWait(80)
                self.assertEqual(search.property("text"), "localcheck")
                self.assertGreaterEqual(len(ticks), 3, "The native event loop must remain active while the real worker is blocked")
                self.assertFalse(release.is_set())
                started = time.monotonic()
                atlas.source_page(source, 2, root=self.root)
                self.assertLess(time.monotonic() - started, .5, "The blocked worker must not hold the atlas global lock")
                make_pdf(pdf, ["Third current context.", "Independent evidence."])
                self.assertEqual(atlas.import_paths([pdf], root=self.root)["status"], "IMPORTED")
            finally:
                timer.stop()
                release.set()
            for _ in range(1000):
                self.app.processEvents()
                detail = json.loads(self.native.bridge.detail(source))
                current = next(r for r in detail["relations"] if r["id"] == relation["id"])
                if current["status"] == "SOURCE_BOUND" and not self.native.bridge._busy:
                    break
                QTest.qWait(10)
            self.assertEqual(current["status"], "SOURCE_BOUND", current)
            self.assertEqual(current["citations"][0]["revision"], original["revision"])
            self.assertTrue(any(r["status"] == "SUPERSEDED" for receipt in receipts for r in receipt["receipts"]))
            self.assertTrue(all(isinstance(receipt["generation"], int) for receipt in receipts))

    def test_ui_first_current_pdf_export_waits_for_exact_async_proof_then_finishes(self):
        from test_knowledge_atlas import make_pdf
        pdf = self.budget.path / "export-context.pdf"
        make_pdf(pdf, ["Current exact evidence."])
        source = atlas.import_paths([pdf], root=self.root)["results"][0]["source_id"]
        page = atlas.source_page(source, root=self.root)
        saved = json.loads(self.native.bridge.derivation_command(json.dumps(dict(op="save", payload=dict(
            kind="RAW_NOTE", text="Native PDF note.", actor=self.actor, citations=[dict(
                source_id=source, revision=page["revision"], page=1, quote="Current exact evidence.")])))))
        self.assertEqual(saved["status"], "DERIVATION_ADDED", saved)
        self.assertTrue(self.pane.openDerivations())
        self.assertTrue(self.pane.exportDerivations())
        self.assertTrue(self.pane.property("derivationExportWaiting"))
        for _ in range(500):
            self.app.processEvents()
            if not self.pane.property("derivationExportWaiting"):
                break
            QTest.qWait(10)
        self.assertFalse(self.pane.property("derivationExportWaiting"))
        exported = json.loads(self.pane.property("derivationExport"))
        self.assertEqual(exported, self.cli("provenance-export")["bundle"])

    def test_ui_repeated_revision_keeps_each_owned_source_in_order(self):
        raw = self.add(citations=[self.citation(), self.citation(2)])
        self.assertTrue(self.pane.openDerivations())
        self.pane.setProperty("derivationSelected", raw)
        self.pane.newDerivation(True, False)
        body = self.pane.findChild(QObject, "knowledgeDerivationBody")
        for text in ("First edit with both sources.", "Second edit with both sources."):
            body.setProperty("text", text)
            self.assertTrue(self.pane.saveDerivation())
        records = self.cli("provenance-export")["bundle"]["records"]
        self.assertEqual(len(records), 3)
        for record in records:
            self.assertEqual([c["page"] for c in record["citations"]], [1, 2])
            self.assertEqual([c["quote"] for c in record["citations"]], [self.quote, "Independent page stays identical."])


# Do not inherit backend test methods into the Qt cohort.
for _name in tuple(DerivationTests.__dict__):
    if _name.startswith("test_"):
        setattr(DerivationUiTests, _name, None)


if __name__ == "__main__":
    unittest.main()
