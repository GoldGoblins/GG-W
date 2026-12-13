"""13.24 exact same-view evidence and unresolved cases; actual SQLite/CLI/Qt."""
from __future__ import annotations
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
from PySide6.QtCore import QObject,QUrl,Slot,QCoreApplication,QEvent,QMetaObject,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from backend import research_desk as desk,research_evidence as evidence,research_workbench as wb,research_workbench_service as service
from backend.test_artifact_budget import ArtifactBudget
PROJECT=Path(__file__).resolve().parents[1]

def variant(value):return value.toVariant() if hasattr(value,'toVariant') else value
def find(parent,name):
    if parent.objectName()==name:return parent
    for child in parent.childItems():
        found=find(child,name)
        if found is not None:return found
    return None

class Bridge(QObject):
    def __init__(self):super().__init__();self.hold=False;self.calls=[];self.incomplete=False
    @Slot(str,result=str)
    def researchCommand(self,raw):
        value=json.loads(raw);self.calls.append(value);payload=value['payload']
        if value['op']=='workbench_submit':result=service.submit(payload['operation'],payload['arguments'])
        elif self.hold:result=dict(status='RUNNING')
        else:
            result=service.result(payload['ticket'])
            if self.incomplete and result.get('status')=='COMPLETE':result=dict(status='COMPLETE',result=dict(status='EVIDENCE_REVIEW'))
        return json.dumps(result,ensure_ascii=False)

class EvidenceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False);QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-review-case-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__();self.path=self.budget.path
        self.patch=patch.object(desk,'ROOT',self.path/'desk');self.patch.start();self.objects=[]
    def tearDown(self):
        try:
            for value in self.objects:
                if isinstance(value,QQuickWindow):value.close()
                value.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents();self.patch.stop();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def observe(self,body,revision='r-one',source='local/ordinary.txt'):
        return wb.observe('review-session',source,body,title='Original '+revision,provenance=dict(document_revision=revision))
    def fixture(self):
        claim=wb.create_claim('review-task','The rate is always 120.00.','Needs source and scope review.')['claim_id']
        sources=[]
        for relation,text,revision in [('SUPPORTS','In the pilot, the rate is 120.00.','pilot-one'),('CONTRADICTS','Outside the pilot, the rate is 130.00.','production-two'),('CONTEXT','The pilot and production have different conditions.','conditions-one')]:
            source=self.observe('🙂 Begin original\n'+text+'\nEnd original',revision,source='local/'+relation+'.txt');sources.append(source)
            wb.cite_claim(claim,source['session'],source['observation_id'],text,relation=relation,offset=17,limitation='Declared relation, inspect conditions.')
        return claim,sources
    def test_exact_three_groups_original_context_versions_and_open_case(self):
        claim,sources=self.fixture();before=wb.claims('review-task');review=wb.evidence_review(claim)
        self.assertEqual(review['status'],'EVIDENCE_REVIEW');self.assertEqual(review['state'],'OPEN_REVIEW');self.assertFalse(review['verified']);self.assertFalse(review['resolved'])
        self.assertEqual(set(review['groups']),{'SUPPORTS','CONTRADICTS','CONTEXT'})
        for relation,source in zip(review['groups'],sources):
            row=review['groups'][relation][0];self.assertEqual(row['version'],source['version']);self.assertEqual(row['integrity'],'EXACT_STORED_REVISION');self.assertIn(row['quote'],row['original_passage']['text'])
            passage=row['original_passage'];self.assertEqual(passage['text'][passage['quote_start']:passage['quote_end']],row['quote']);self.assertFalse(row['verified']);self.assertEqual(row['source_freshness'],'NOT_CHECKED')
        self.assertEqual(review['selected_case']['id'],'contradiction');self.assertTrue(all(not c['resolved'] for c in review['cases']))
        selected=wb.evidence_review(claim,case_id='meaning');self.assertEqual(selected['selected_case']['id'],'meaning');self.assertEqual(wb.claims('review-task'),before)
    def test_old_reads_are_retained_without_claiming_live_source_freshness(self):
        claim,sources=self.fixture();self.observe('Later text at same original address.','pilot-two','local/SUPPORTS.txt')
        review=wb.evidence_review(claim);row=review['groups']['SUPPORTS'][0]
        self.assertEqual(row['version'],sources[0]['version']);self.assertEqual(row['source_revision'],'pilot-one');self.assertEqual(row['integrity'],'EXACT_STORED_REVISION');self.assertEqual(len(row['related_later_reads']),1)
        self.assertEqual(row['source_freshness'],'NOT_CHECKED');self.assertEqual(len(review['groups']['SUPPORTS']),1)
    def test_corrupt_changed_identity_and_version_keep_saved_quotes_no_wrong_original(self):
        for fault in ('corrupt','version','session','offset'):
            with self.subTest(fault=fault):
                claim,sources=self.fixture();source=sources[0]
                with wb._db() as db:
                    if fault=='corrupt':db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Wrong body',source['observation_id']))
                    elif fault=='version':db.execute('UPDATE wb_observations SET body=?,version=? WHERE id=?',('New body',desk._sha('New body'),source['observation_id']))
                    elif fault=='session':db.execute('UPDATE wb_observations SET session=? WHERE id=?',('foreign-session',source['observation_id']))
                    else:db.execute('UPDATE wb_claim_citations SET start_offset=-1 WHERE observation_id=?',(source['observation_id'],))
                review=wb.evidence_review(claim);rows=[r for r in review['groups']['SUPPORTS'] if r['observation_id']==source['observation_id']];row=rows[0]
                self.assertIn('120.00',row['quote']);self.assertIsNone(row['original_passage']);self.assertIsNone(row['retrieval']);self.assertNotEqual(row['integrity'],'EXACT_STORED_REVISION')
                self.assertTrue(any(c['kind']=='RESTORE_EXACT_SOURCE' and row['id'] in c['citation_ids'] for c in review['cases']))
    def test_missing_original_is_not_discarded(self):
        claim,sources=self.fixture()
        # A missing original is an owned corruption injection; normal FK guards
        # correctly prevent deleting a cited source through ordinary writers.
        with wb._db() as db:
            db.execute('PRAGMA foreign_keys=OFF')
            db.execute('DELETE FROM wb_observation_provenance WHERE observation_id=?',(sources[1]['observation_id'],));db.execute('DELETE FROM wb_observations WHERE id=?',(sources[1]['observation_id'],))
        review=wb.evidence_review(claim);row=review['groups']['CONTRADICTS'][0]
        self.assertEqual(row['integrity'],'MISSING');self.assertIn('130.00',row['quote']);self.assertIsNone(row['original_passage']);self.assertFalse(review['resolved'])
    def test_empty_claim_wrong_scope_unknown_case_bounds_and_non_support(self):
        claim=wb.create_claim('empty-task','An untested statement')['claim_id'];result=wb.evidence_review(claim)
        self.assertFalse(any(result['groups'].values()));self.assertEqual(result['selected_case']['id'],'support')
        for kwargs,reason in [(dict(claim_id='missing'),'REVIEW_CLAIM_NOT_FOUND'),(dict(claim_id=claim,task='foreign'),'REVIEW_CLAIM_NOT_FOUND'),(dict(claim_id=claim,case_id='done'),'REVIEW_CASE_NOT_FOUND'),(dict(claim_id=claim,case_id=True),'REVIEW_CASE_INVALID')]:
            with self.assertRaisesRegex(ValueError,reason):wb.evidence_review(**kwargs)
        self.assertEqual(service.submit('evidence_review',dict(claim_id=claim))['status'],'QUEUED')
        self.assertEqual(service.submit('resolve_claim',dict(claim_id=claim))['reason'],'UI_OPERATION_NOT_AVAILABLE')
    def test_cli_separate_process_reopen_preserves_same_review_case(self):
        claim,_=self.fixture();env=os.environ.copy();env['GG_RESEARCH_DESK_ROOT']=str(desk.ROOT)
        command=[sys.executable,'-X','utf8','-B',str(PROJECT/'gg-research'),'workbench','evidence_review']
        result=subprocess.run(command,input=json.dumps(dict(claim_id=claim,case_id='meaning')),cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr);review=json.loads(result.stdout);self.assertEqual(review['selected_case']['id'],'meaning');self.assertEqual(review['groups']['SUPPORTS'][0]['source_revision'],'pilot-one')
    def wait(self,predicate):
        end=time.monotonic()+10
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(5)
        self.fail('Owned review UI timed out')
    def test_real_qt_same_view_case_selection_stale_kept_and_late_result(self):
        claim,sources=self.fixture();engine=QQmlEngine();window=QQuickWindow();window.resize(1200,820);window.show();bridge=Bridge();component=QQmlComponent(engine);warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows));component.loadUrl(QUrl.fromLocalFile(str(PROJECT/'qml/components/ResearchWorkbenchSurface.qml')))
        self.wait(lambda:component.status()!=QQmlComponent.Loading);self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
        pane=component.createWithInitialProperties(dict(surfaceHost=bridge,width=1200,height=820));self.assertIsNotNone(pane);pane.setParent(window);pane.setParentItem(window.contentItem());self.objects.extend([pane,component,window,engine,bridge])
        self.wait(lambda:not pane.property('busy'));pane.setProperty('taskFilter','review-task');pane.setProperty('section','Påståenden');pane.refresh();self.wait(lambda:not pane.property('busy'))
        row=variant(pane.property('deskData'))['claims'][0];self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'));self.wait(lambda:find(window.contentItem(),'evidenceReview_SUPPORTS_0') is not None)
        review=variant(pane.property('evidenceReview'))
        for relation in ('SUPPORTS','CONTRADICTS','CONTEXT'):
            item=find(window.contentItem(),'evidenceReview_'+relation+'_0')
            self.assertTrue(item.isVisible())
            citation=review['groups'][relation][0]
            text=next(child.property('text') for child in item.childItems() if isinstance(child.property('text'),str))
            self.assertIn('Citerad läsrevision: '+citation['version'],text)
            self.assertIn('Dokumentrevision: '+(citation['source_revision'] or 'okänd'),text)
        picker=find(window.contentItem(),'evidenceReviewCase');self.assertIsNotNone(picker);picker.forceActiveFocus();QTest.keyClick(window,Qt.Key_Down)
        self.assertEqual(variant(pane.property('evidenceReview'))['selected_case']['id'],'meaning')
        with wb._db() as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Changed without version',sources[1]['observation_id']))
        self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'));review=variant(pane.property('evidenceReview'));self.assertEqual(review['groups']['CONTRADICTS'][0]['integrity'],'CORRUPT');self.assertIn('130.00',review['groups']['CONTRADICTS'][0]['quote'])
        self.assertEqual(review['selected_case']['id'],'meaning');self.assertFalse(review['verified']);self.assertEqual(wb.claims('review-task')['claims'][0]['state'],'SOURCE_BOUND')
        bridge.incomplete=True;before=deepcopy(review);self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'));self.assertEqual(variant(pane.property('evidenceReview')),before);self.assertIn('Ofullständigt',pane.property('notice'));bridge.incomplete=False
        bridge.hold=True;self.assertTrue(pane.reviewEvidence(row));dialog=pane.findChild(QObject,'evidenceReviewDialog');self.assertIsNotNone(dialog);QMetaObject.invokeMethod(dialog,'reject');bridge.hold=False;self.wait(lambda:not pane.property('busy'));self.assertFalse(variant(pane.property('evidenceReview')));self.assertFalse(dialog.property('visible'))
        # The overlay belongs to the window. Hiding the entire Workbench must
        # close it and invalidate a pending answer, including hide/show races.
        self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'));self.assertTrue(dialog.property('visible'))
        bridge.hold=True;self.assertTrue(pane.reviewEvidence(row));pane.setVisible(False);self.app.processEvents()
        self.assertFalse(dialog.property('visible'));self.assertFalse(variant(pane.property('evidenceReview')));self.assertEqual(pane.property('evidenceReviewClaim'),'')
        self.assertFalse(pane.reviewEvidence(row));pane.setVisible(True);bridge.hold=False;self.wait(lambda:not pane.property('busy'))
        self.assertFalse(dialog.property('visible'));self.assertFalse(variant(pane.property('evidenceReview')))
        self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'));self.assertTrue(dialog.property('visible'));self.assertEqual(variant(pane.property('evidenceReview'))['claim']['id'],claim)
        self.assertFalse(any(c['payload'].get('operation') in {'resolve_claim','observe','claim_source','complete_source'} for c in bridge.calls));self.assertFalse(warnings,warnings);self.assertFalse(window.grabWindow().isNull())

if __name__=='__main__':unittest.main(verbosity=2)
