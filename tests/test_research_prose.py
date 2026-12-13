"""Exact editorial spans, declared review and normal queued Qt interaction."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
os.environ.setdefault("QML_DISABLE_DISK_CACHE", "1")

from backend import research_prose as prose
from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]


class ProseTests(unittest.TestCase):
    def test_exact_unicode_paragraphs_ten_questions_marks_and_draft(self):
        text = "  🙂 Det är viktigt att notera att det kanske är väldigt tydligt.\r\n\r\nSamma sak sak används.\n\nSamma sak sak används.  "
        value = prose.analyze(text)
        self.assertEqual(value["original"], text)
        self.assertEqual(len(value["paragraphs"]), 3)
        for row in value["paragraphs"]:
            self.assertEqual(row["original"], text[row["start"]:row["end"]])
            self.assertEqual(len(row["questions"]), 10)
            for q in row["questions"]:
                self.assertEqual(q["answer"], "YES" if q["count"] else "NO")
                for mark in q["marks"]:
                    self.assertEqual(mark["text"], text[mark["start"]:mark["end"]])
        first = value["paragraphs"][0]
        self.assertIn("kanske", first["proposal"])
        self.assertNotIn("väldigt", first["proposal"])
        for row in value["paragraphs"][1:]:
            self.assertEqual(next(q for q in row["questions"] if q["id"] == "duplicate_sentence")["answer"], "YES")
        self.assertEqual(value["model_calls"], 0)
        self.assertEqual(value["action_authority"], "NONE")

    def test_profiles_change_only_explicit_editorial_thresholds(self):
        text = " ".join("ord"+str(i) for i in range(30))+"."
        short, technical = [prose.analyze(text, p) for p in prose.PROFILES]
        for value in (short, technical):
            self.assertEqual(value["paragraphs"][0]["original"], text)
        self.assertEqual(short["paragraphs"][0]["questions"][7]["answer"], "YES")
        self.assertEqual(technical["paragraphs"][0]["questions"][7]["answer"], "NO")
        self.assertNotEqual(short["revision"], technical["revision"])

    def test_declared_accept_reject_keeps_original_and_stale_changes(self):
        text = "Väldigt bra.\n\nKanske senare."
        first = prose.analyze(text); row = first["paragraphs"][0]
        edits = [dict(id=row["id"], proposal="Mitt eget <b>förslag</b>.", comment="Valt ord.", decision="ACCEPTED")]
        saved = prose.review(text, first["profile"], first["revision"], edits)
        self.assertEqual(saved["analysis"]["original"], text)
        self.assertEqual(saved["analysis"]["paragraphs"][0]["proposal"], edits[0]["proposal"])
        self.assertEqual(saved["review_origin"], "DECLARED_EDITORIAL_DATA")
        self.assertFalse(saved["originals_modified"])
        self.assertEqual(first["paragraphs"][0]["proposal"], row["proposal"])
        self.assertEqual(prose.review(text+"x", first["profile"], first["revision"], edits)["status"], "STALE")
        for bad in ([edits[0], edits[0]], [dict(edits[0], id="missing")], [dict(edits[0], decision="VERIFIED")], [dict(edits[0], authority=True)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prose.review(text, first["profile"], first["revision"], bad)

    def test_boundaries_empty_invalid_and_capped_marks_remain_honest(self):
        self.assertEqual(prose.analyze(" \n\t")["status"], "PROSE_EMPTY")
        for text, profile in [("x"*(prose.MAX_TEXT+1), "CONCISE_SV"), ("x"*(prose.MAX_PARAGRAPH+1), "CONCISE_SV"), ("x\n\n"*257, "CONCISE_SV"), ("\ud800", "CONCISE_SV"), ("x", "UNKNOWN")]:
            with self.subTest(profile=profile, size=len(text)), self.assertRaises(ValueError):
                prose.analyze(text, profile)
        q = prose.analyze("kanske "*100)["paragraphs"][0]["questions"][0]
        self.assertEqual(q["count"], 100)
        self.assertEqual(len(q["marks"]), prose.MAX_MARKS)
        self.assertTrue(q["marks_truncated"])

    def test_public_cli_returns_same_revision_and_declared_review(self):
        text="Kanske är det väldigt bra."
        expected=prose.analyze(text)
        with ArtifactBudget(Path(tempfile.gettempdir())) as budget:
            owned=budget.path
            env=dict(os.environ,GG_DESKTOP_STATE_ROOT=str(owned/"state"),GG_DESKTOP_DATA_ROOT=str(owned/"data"),PYTHONDONTWRITEBYTECODE="1")
            def cli(op,payload):
                result=subprocess.run([sys.executable,"-X","utf8","-B",str(ROOT/"gg-research"),"workbench",op],input=json.dumps(payload,ensure_ascii=False),text=True,encoding="utf-8",capture_output=True,timeout=10,cwd=ROOT,env=env)
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout)
            actual=cli("prose_analyze",dict(text=text))
            self.assertEqual(actual,expected)
            report=cli("prose_review",dict(text=text,profile=actual["profile"],expected_revision=actual["revision"],edits=[]))
            self.assertEqual(report["analysis"]["original"],text)
            self.assertEqual(report["status"],"PROSE_REVIEW_READY")
            self.assertEqual(report["review_origin"],"DECLARED_EDITORIAL_DATA")
            budget.check_budget()
        self.assertFalse(owned.exists())


class ProseQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWebEngineQuick import QtWebEngineQuick
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QFont, QFontDatabase
        QtWebEngineQuick.initialize()
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise RuntimeError("OFFSCREEN_PLATFORM_REQUIRED")
        if os.name == "nt":
            fonts=Path(os.environ.get("SystemRoot","C:/Windows"))/"Fonts"
            for name in ("consola.ttf","consolab.ttf","consolai.ttf","consolaz.ttf","seguisym.ttf"):
                assert QFontDatabase.addApplicationFont(str(fonts/name))>=0,name
            QFont.insertSubstitution("monospace","Consolas")
            font=QFont("Consolas");font.setStyleHint(QFont.StyleHint.Monospace);cls.app.setFont(font)

    def test_normal_queued_host_qml_edit_mark_profile_and_portable_original(self):
        from PySide6.QtCore import QObject, QUrl, Slot, Qt, QCoreApplication, QEvent, QPoint, QPointF, QRectF
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression, QQmlContext
        from PySide6.QtTest import QTest
        from shiboken6 import delete
        from backend.chat_surface_host import ChatSurfaceHost
        from backend import research_workbench_service as service, research_desk
        from unittest.mock import patch

        class Host(QObject):
            calls = []
            @Slot(str, result=str)
            def researchCommand(self, raw):
                self.calls.append(json.loads(raw))
                return ChatSurfaceHost.researchCommand(self, raw)

        warnings = []
        with ArtifactBudget(Path(os.environ.get("GG_PROSE_TEST_ROOT", tempfile.gettempdir()))) as budget:
            owned = budget.path
            host = Host()
            engine = QQmlApplicationEngine()
            engine.warnings.connect(lambda items:warnings.extend(str(x) for x in items))
            engine.rootContext().setContextProperty("fixtureHost", host)
            root = window = None
            desk_root = patch.object(research_desk, "ROOT", owned / "desk")
            desk_root.start()
            try:
                # The restarted Main's observed body was approximately 950x650
                # logical pixels. Use the real surface and its tab/header costs.
                doc = 'import QtQuick\nimport "'+QUrl.fromLocalFile(str(ROOT/"qml/components")).toString()+'"\nWindow {width:950;height:650;visible:true;ResearchSurface {objectName:"probe";anchors.fill:parent;surfaceHost:fixtureHost;page:"TEXT"}}'
                engine.loadData(doc.encode(), QUrl.fromLocalFile(str(owned/"fixture.qml")))
                self.assertTrue(engine.rootObjects(), warnings)
                window=engine.rootObjects()[0];surface=window.findChild(QObject,"probe")
                root=surface.findChild(QObject,"researchProsePane")
                self.assertIsNotNone(root)
                context=QQmlContext(engine.rootContext());context.setContextProperty("pane",root)

                def js(code):
                    expr=QQmlExpression(context,root,code);v=expr.evaluate()
                    self.assertFalse(expr.hasError(),expr.error().toString())
                    return v[0] if isinstance(v,tuple) else v

                def until(predicate):
                    deadline=time.monotonic()+8
                    while not predicate() and time.monotonic()<deadline:
                        self.app.processEvents();time.sleep(.005)
                    self.assertTrue(predicate(),js("notice"))

                def find(name):
                    stack=[root]
                    while stack:
                        candidate=stack.pop()
                        if candidate.objectName()==name:return candidate
                        stack.extend(candidate.childItems())
                    return None

                def reveal(item):
                    scroll=root.findChild(QObject,"proseViewport")
                    self.assertIsNotNone(scroll)
                    flick=scroll.property("contentItem")
                    position=item.mapToItem(flick.property("contentItem"),QPointF(0,0))
                    maximum=max(0,float(flick.property("contentHeight"))-flick.height())
                    desired=min(maximum,max(0,position.y()+item.height()/2-flick.height()/2))
                    bar=root.findChild(QObject,"proseVerticalScrollBar")
                    fraction=.999 if desired>maximum/2 else .001
                    point=bar.mapToScene(QPointF(bar.width()/2,bar.height()*fraction)).toPoint()
                    QTest.mouseMove(window,point,10)
                    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,point)
                    self.app.processEvents();QTest.qWait(50)
                    top=root.mapToScene(QPointF(0,0))
                    point=item.mapToScene(QPointF(item.width()/2,item.height()/2))
                    self.assertTrue(QRectF(top.x(),top.y(),root.width(),root.height()).contains(point),item.objectName())

                def click(name):
                    until(lambda:find(name) is not None)
                    item=find(name)
                    self.assertIsNotNone(item,name)
                    reveal(item)
                    point=item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
                    self.assertTrue(QRectF(0,0,window.width(),window.height()).contains(point),name)
                    QTest.mouseMove(window,point,10)
                    QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
                    self.app.processEvents()

                self.layout_measurements=[]
                def check_layout():
                    self.app.processEvents();QTest.qWait(20)
                    scroll=root.findChild(QObject,"proseViewport");flick=scroll.property("contentItem")
                    self.assertGreater(flick.property("contentHeight"),flick.height())
                    self.assertAlmostEqual(scroll.property("contentWidth"),scroll.property("availableWidth"))
                    outer=surface.findChild(QObject,"researchViewport")
                    self.assertAlmostEqual(outer.property("contentWidth"),outer.width())
                    row={"surface":[surface.width(),surface.height()],"text_height":root.height(),
                         "vertical_content":flick.property("contentHeight"),"viewport":flick.height(),"editors":{}}
                    for name in ("proseOriginalViewport","proseProposalViewport"):
                        item=root.findChild(QObject,name)
                        self.assertGreaterEqual(item.height(),180,(name,"short real ResearchSurface",root.height(),item.height()))
                        self.assertGreater(item.width(),100)
                        self.assertAlmostEqual(item.property("contentWidth"),item.property("availableWidth"))
                        reveal(item)
                        top=item.mapToScene(QPointF(0,0));pane_top=root.mapToScene(QPointF(0,0))
                        self.assertTrue(QRectF(pane_top.x(),pane_top.y(),root.width(),root.height()).contains(QRectF(top.x(),top.y(),item.width(),item.height())),(name,root.width(),root.height(),top.x(),top.y(),item.width(),item.height()))
                        row["editors"][name]=[item.width(),item.height()]
                    self.layout_measurements.append(row)

                self.scrollbar_measurements=[]
                def ordinary_scroll_proof():
                    # This proof uses only actual pointer/scroll events. No
                    # reveal helper or contentY/position mutation is involved.
                    scroll=root.findChild(QObject,"proseViewport");flick=scroll.property("contentItem")
                    bar=root.findChild(QObject,"proseVerticalScrollBar")
                    self.assertIsNotNone(bar)
                    point=bar.mapToItem(scroll,QPointF(0,0))
                    self.assertAlmostEqual(point.x()+bar.width(),scroll.width())
                    self.assertAlmostEqual(point.y(),0)
                    self.assertAlmostEqual(bar.height(),scroll.height())
                    self.assertGreaterEqual(bar.width(),6)
                    self.assertGreater(bar.z(),scroll.property("contentItem").z())
                    self.assertTrue(bar.isVisible())
                    self.assertTrue(bar.property("contentItem").isVisible())
                    top=bar.mapToScene(QPointF(bar.width()/2,1)).toPoint()
                    QTest.mouseMove(window,top,10);QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,top)
                    self.app.processEvents();QTest.qWait(30)
                    self.assertLessEqual(abs(float(flick.property("contentY"))),1)
                    self.assertTrue(bar.property("hovered"))
                    hovered_at_top=bar.property("hovered")
                    bottom=bar.mapToScene(QPointF(bar.width()/2,bar.height()-1)).toPoint()
                    QTest.mouseMove(window,bottom,10);QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,bottom)
                    self.app.processEvents();QTest.qWait(30)
                    self.assertGreater(flick.property("contentY"),0)
                    def fully_visible(item):
                        if item is None or not item.isVisible() or item.width()<=0 or item.height()<=0:return False
                        start=item.mapToScene(QPointF(0,0));bounds=QRectF(start.x(),start.y(),item.width(),item.height())
                        visible=QRectF(bounds);ancestor=item.parentItem()
                        while ancestor:
                            if ancestor.clip():
                                start=ancestor.mapToScene(QPointF(0,0))
                                visible=visible.intersected(QRectF(start.x(),start.y(),ancestor.width(),ancestor.height()))
                            ancestor=ancestor.parentItem()
                        return visible.contains(bounds)
                    self.assertTrue(fully_visible(find("proseAccept")))
                    questions=find("proseQuestions");self.assertTrue(fully_visible(questions))
                    ids=json.loads(js("JSON.stringify(paragraph.questions.map(function(q){return q.id}))"))
                    seen=set();wheel_steps=0
                    center=questions.mapToScene(QPointF(questions.width()/2,questions.height()/2))
                    QTest.mouseMove(window,center.toPoint(),10);self.app.processEvents()
                    def wheel(direction):
                        QTest.wheelEvent(window,center,QPoint(0,120 if direction>0 else -120),QPoint(),Qt.NoModifier,Qt.NoScrollPhase)
                        self.app.processEvents();QTest.qWait(80)
                    for _ in range(32):
                        seen.update(identity for identity in ids if fully_visible(find("proseQuestion_"+identity)))
                        if len(seen)==10:break
                        wheel(-24);wheel_steps+=1
                    last=find("proseQuestion_"+ids[-1])
                    last_point=last.mapToScene(QPointF(0,0)) if last else QPointF()
                    question_point=questions.mapToScene(QPointF(0,0))
                    self.assertEqual(seen,set(ids),(window.width(),seen,ids,questions.property("contentY"),questions.property("originY"),questions.property("contentHeight"),
                        [question_point.x(),question_point.y(),questions.width(),questions.height()],
                        [last_point.x(),last_point.y(),last.width(),last.height()] if last else None))
                    row={"surface":[surface.width(),surface.height()],"bar_in_viewport":[point.x(),point.y(),bar.width(),bar.height()],
                         "bar_z":bar.z(),"hovered_after_real_pointer_move":hovered_at_top,"contentY_after_track_click":flick.property("contentY"),
                         "accept_fully_visible":True,"question_ids_fully_seen":sorted(seen),"ordinary_inner_wheel_steps":wheel_steps}
                    self.scrollbar_measurements.append(row)
                    # Return the existing questions and outer page by ordinary
                    # input so later editing tests start with question one.
                    for _ in range(wheel_steps+2):wheel(24)
                    until(lambda:not questions.property("moving"))
                    self.assertAlmostEqual(questions.property("contentY"),questions.property("originY"),delta=1)
                    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,top);self.app.processEvents();QTest.qWait(20)

                check_layout()
                text="🙂 Kanske är det väldigt bra.\n\nDet är viktigt att notera att nästa steg används."
                click("proseInput")
                QCoreApplication.sendEvent(window,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_unknown,Qt.KeyboardModifier.NoModifier,text))
                self.app.processEvents()
                self.assertEqual(root.property("inputText"),text)
                click("proseAnalyze");until(lambda:not root.property("busy"))
                self.assertTrue(any(x.get("payload",{}).get("operation")=="prose_analyze" and x["payload"]["arguments"]["text"]==text for x in host.calls))
                self.assertEqual(js("paragraphs.length"),2)
                self.assertEqual(js("paragraph.questions.length"),10)
                self.assertEqual(root.findChild(QObject,"proseOriginal").property("text"),text.split("\n\n")[0])
                for width in (950,520):
                    window.setWidth(width);self.app.processEvents();QTest.qWait(30)
                    ordinary_scroll_proof()
                    self.assertEqual(root.property("inputText"),text)
                    self.assertEqual(js("Object.keys(edits).length"),0)
                window.setWidth(950);self.app.processEvents();QTest.qWait(20)
                click("proseQuestion_hedges")
                self.assertEqual(root.findChild(QObject,"proseOriginal").property("selectedText"),"Kanske",
                    (find("proseQuestions").property("contentY"),js("stale"),js("busy")))
                proposal=root.findChild(QObject,"proseProposal");click("proseProposal")
                QTest.keyClick(window, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
                QCoreApplication.sendEvent(window,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_unknown,Qt.KeyboardModifier.NoModifier,"Authored revision"))
                self.app.processEvents()
                self.assertEqual(js("selectedEdit.proposal"),"Authored revision")
                click("proseAccept")
                for width in (520,1707,950):
                    window.setWidth(width);check_layout()
                    self.assertEqual(root.property("inputText"),text)
                    self.assertEqual(js("selectedEdit.proposal"),"Authored revision")
                    self.assertEqual(js("selectedEdit.decision"),"ACCEPTED")
                click("prosePortable");until(lambda:not root.property("busy"))
                report=json.loads(root.property("reportText"))
                self.assertEqual(report["analysis"]["original"],text)
                self.assertEqual(report["analysis"]["paragraphs"][0]["proposal"],"Authored revision")
                self.assertEqual(report["analysis"]["paragraphs"][0]["decision"],"ACCEPTED")
                root.findChild(QObject,"proseReportDialog").close();self.app.processEvents()
                root.setProperty("inputText",text+" Changed")
                self.assertTrue(root.property("stale"));self.assertFalse(js("portableReview()"))
                self.assertEqual(js("selectedEdit.proposal"),"Authored revision")
                root.setProperty("inputText",text);root.setProperty("profile","TECHNICAL_SV")
                self.assertTrue(js("analyze()"));until(lambda:not root.property("busy"))
                self.assertEqual(js("analysis.profile"),"TECHNICAL_SV")
                self.assertEqual(js("Object.keys(edits).length"),0)
                window.setWidth(520);self.app.processEvents()
                self.assertTrue(root.findChild(QObject,"proseOriginal").property("visible"))
                self.assertTrue(root.findChild(QObject,"proseProposal").property("visible"))
                self.assertFalse(warnings,warnings)
                budget.check_budget()
            finally:
                try:
                    if window:window.close()
                    delete(engine);delete(host);self.app.processEvents()
                    deadline=time.monotonic()+8
                    while service._PENDING and time.monotonic()<deadline:
                        self.app.processEvents();time.sleep(.005)
                    with service._LOCK:self.assertFalse(service._PENDING)
                finally:
                    desk_root.stop()
        self.assertFalse(owned.exists())


if __name__ == "__main__":
    unittest.main()
