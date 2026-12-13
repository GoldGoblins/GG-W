"""13.26/27/40/43 immutable history; real existing DB/CLI/Qt and fault cases."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from PySide6.QtCore import QObject,QMetaObject,QPointF,Qt
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtQuick import QQuickWindow
from PySide6.QtCore import QUrl
from backend import research_desk as desk,research_evidence as evidence,research_workbench as wb
from tests.test_research_evidence_review import EvidenceReviewTests,Bridge,variant,find
PROJECT=Path(__file__).resolve().parents[1]


class ClaimHistoryTests(unittest.TestCase):
    setUpClass=classmethod(EvidenceReviewTests.setUpClass.__func__)
    setUp=EvidenceReviewTests.setUp
    tearDown=EvidenceReviewTests.tearDown
    wait=EvidenceReviewTests.wait

    def claim(self):return wb.create_claim('history-task','First reported outcome: all cases improved.')['claim_id']
    def cite(self,claim,text,source='local/first.txt',part='POST',relation='SUPPORTS',title='Original source'):
        obs=wb.observe('history-session',source,text,title=title)
        ref=wb.cite_claim(claim,obs['session'],obs['observation_id'],text,source_part=part,relation=relation,expected_version=obs['version'])['citation_id']
        return obs,ref
    def event(self,claim,key,kind='FIRST_OBSERVATION',**kw):
        kw.setdefault('expected_head',wb.claim_history(claim)['head'])
        note=kw.pop('note','Explicit reviewer observation.')
        return wb.record_claim_event(claim_id=claim,event_key=key,kind=kind,note=note,**kw)
    def ref(self,citation,role='SUPPORTS'):return dict(citation_id=citation,role=role)

    def test_correction_confirmation_verification_keep_first_quote_times_and_report_type(self):
        claim=self.claim();one,c1=self.cite(claim,'Initial report says every case improved.')
        first=self.event(claim,'first',evidence=[self.ref(c1)],times=dict(source_created='2026-01-01T10:00:00Z',detected='2026-01-02T11:00:00Z'),
            assessment=dict(claim_type='REPORTED_SPEECH',certainty='REPORTED',presentation='ARTISTIC_VISUALIZATION',authority='Reported expert title',popularity='Reported 500 likes'))
        two,c2=self.cite(claim,'Correction: one case became worse.','local/correction.txt')
        self.event(claim,'correction','CORRECTION',evidence=[self.ref(c2,'CONTRADICTS')],assessment=dict(statement='One case worsened.',certainty='UNCERTAIN'),times=dict(source_created='2026-01-03T10:00:00Z'))
        three,c3=self.cite(claim,'The correction was later confirmed.','local/check.txt',part='PRIMARY')
        self.event(claim,'confirmed','CONFIRMATION',evidence=[self.ref(c3)],times=dict(confirmed='2026-01-04T10:00:00Z'))
        self.event(claim,'verified','VERIFICATION',evidence=[self.ref(c3)],assessment=dict(claim_type='VERIFIED_INFORMATION',certainty='CONFIRMED'),times=dict(verified='2026-01-05T10:00:00Z'))
        view=wb.claim_history(claim);self.assertEqual(len(view['events']),4);self.assertEqual(view['events'][0]['id'],first['event_id'])
        self.assertEqual(view['events'][0]['references'][0]['binding']['quote'],'Initial report says every case improved.')
        self.assertEqual(view['events'][0]['times']['source_created'],'2026-01-01T10:00:00Z')
        self.assertEqual(view['events'][2]['times']['confirmed'],'2026-01-04T10:00:00Z');self.assertEqual(view['events'][3]['times']['verified'],'2026-01-05T10:00:00Z')
        self.assertEqual(view['current_assessment']['presentation'],'ARTISTIC_VISUALIZATION');self.assertEqual(view['claim']['statement'],'First reported outcome: all cases improved.')
        catalog=wb.claims('history-task')['claims'][0];report=wb.delivery_summary('history-task')['claims'][0]
        self.assertEqual(catalog['review']['current_assessment'],report['review']['current_assessment']);self.assertEqual(report['review']['current_assessment']['statement'],'One case worsened.')
        self.assertEqual(catalog['citations'][0]['title'],'Original source');self.assertEqual(report['sources'][0]['title'],'Original source')
        self.assertFalse(catalog['verified']);self.assertFalse(view['verified']);self.assertEqual(view['authority'],'NONE')

    def test_stable_event_retry_distinct_same_clock_and_replay_are_separate(self):
        claim=self.claim();_,ref=self.cite(claim,'Exact source event.')
        args=dict(claim_id=claim,event_key='source-event-one',kind='FIRST_OBSERVATION',note='First.',expected_head='',times={'source_created':'2026-01-01T10:00:00Z'},evidence=[self.ref(ref)])
        with patch.object(desk,'_now',return_value='2026-01-02T00:00:00Z'):
            one=wb.record_claim_event(**args);self.assertEqual(wb.record_claim_event(**args)['status'],'REVIEW_EVENT_EXISTS')
            two=self.event(claim,'source-event-two','INTERPRETATION',times=args['times'],evidence=[self.ref(ref)])
        self.assertNotEqual(one['event_id'],two['event_id']);before=deepcopy(wb.claim_history(claim)['events'][0])
        with self.assertRaisesRegex(ValueError,'IMMUTABLE'):wb.record_claim_event(**dict(args,note='Changed history'))
        replay=wb.replay_claim_event(claim_id=claim,event_id=one['event_id'],replay_key='review-again')
        self.assertEqual(wb.replay_claim_event(claim_id=claim,event_id=one['event_id'],replay_key='review-again')['replay_id'],replay['replay_id'])
        after=wb.claim_history(claim)['events'][0];self.assertEqual(after['id'],before['id']);self.assertEqual(after['times'],before['times']);self.assertEqual(after['received_at'],before['received_at'])
        self.assertEqual(len(after['replays']),1);self.assertTrue(after['replays'][0]['recorded_replay_at']);self.assertEqual(wb.claim_history(claim)['event_count'],2)
        wb.replay_claim_event(claim_id=claim,event_id=one['event_id'],replay_key='declared-old',replayed_at='2025-01-01T00:00:00Z')
        replay=wb.claim_history(claim)['events'][0]['replays'][1];self.assertEqual(replay['replayed_at'],'2025-01-01T00:00:00Z');self.assertNotEqual(replay['recorded_replay_at'],replay['replayed_at'])

    def test_per_source_pagination_late_source_time_and_distinct_stage_times(self):
        claim=self.claim();_,a=self.cite(claim,'First observation.');_,b=self.cite(claim,'Another source.','local/second.txt')
        self.event(claim,'first',evidence=[self.ref(a)],times=dict(source_created='2025-01-01T00:00:00Z',detected='2026-01-01T00:00:00Z',interpreted='2026-01-02T00:00:00Z',approved='2026-01-03T00:00:00Z',completed='2026-01-04T00:00:00Z'))
        self.event(claim,'second','INTERPRETATION',evidence=[self.ref(b)])
        for i in range(9):self.event(claim,'page-'+str(i),'CLASSIFICATION')
        result=wb.claim_history(claim,source='local/first.txt');self.assertEqual(result['total'],1);self.assertEqual(result['events'][0]['times']['source_created'],'2025-01-01T00:00:00Z')
        self.assertNotEqual(result['events'][0]['received_at'],result['events'][0]['times']['source_created']);self.assertEqual(len(set(result['events'][0]['times'].values())),5)
        page=wb.claim_history(claim,offset=8);self.assertEqual(len(page['events']),3);self.assertEqual(page['event_count'],11);self.assertFalse(page['truncated'])

    def test_finding_action_followup_false_alarm_and_rejected_conclusion_keep_observation(self):
        claim=self.claim();_,a=self.cite(claim,'Observed suspicious output.');_,b=self.cite(claim,'Independent followup: expected benign behavior.','local/followup.txt')
        first=self.event(claim,'finding',evidence=[self.ref(a)],assessment=dict(record_kind='FINDING',finding_state='OPEN'))
        self.event(claim,'action','ACTION_PROPOSED',assessment=dict(proposed_action='Check the actual revision; do not execute the sample.',finding_state='FOLLOWUP_REQUIRED'))
        self.event(claim,'followup','FOLLOWUP',evidence=[self.ref(b,'CONTRADICTS')],assessment=dict(finding_state='FALSE_ALARM',certainty='REFUTED'))
        self.event(claim,'rejected','CLASSIFICATION',assessment=dict(finding_state='REJECTED'))
        self.event(claim,'missing','CLASSIFICATION',assessment=dict(finding_state='MISSING_EVIDENCE'))
        result=wb.claim_history(claim);self.assertEqual(result['events'][0]['id'],first['event_id']);self.assertIn('suspicious',result['events'][0]['references'][0]['binding']['quote'])
        self.assertEqual(result['events'][2]['assessment']['finding_state'],'FALSE_ALARM');self.assertEqual(result['current_assessment']['finding_state'],'MISSING_EVIDENCE')
        self.assertIn('do not execute',result['current_assessment']['proposed_action']);self.assertTrue(result['events'][-1]['missing_evidence']);self.assertFalse(result['verified'])

    def test_official_status_has_own_primary_source_and_clip_role_does_not_promote_truth(self):
        claim=self.claim();_,video=self.cite(claim,'Clip shows an unrelated demonstration.',part='VIDEO',relation='CONTEXT');_,primary=self.cite(claim,'Official research status remains unresolved.','local/official.txt',part='PRIMARY')
        original_state=wb.claims('history-task')['claims'][0]['state']
        self.event(claim,'clip',evidence=[self.ref(video,'UNRELATED')],assessment=dict(claim_type='OPINION',certainty='UNVERIFIED',authority='Famous author',popularity='A million reposts'))
        with self.assertRaisesRegex(ValueError,'PRIMARY_REQUIRED'):
            self.event(claim,'wrong','CLASSIFICATION',evidence=[self.ref(video,'OFFICIAL_STATUS')],assessment=dict(official_status='Unresolved'))
        _,same=self.cite(claim,'Post copied from the same official address.','local/official.txt',part='POST')
        with self.assertRaisesRegex(ValueError,'SEPARATE_SOURCE_REQUIRED'):
            self.event(claim,'same-origin','CLASSIFICATION',evidence=[self.ref(same),self.ref(primary,'OFFICIAL_STATUS')],assessment=dict(official_status='Unresolved'))
        self.event(claim,'official','CLASSIFICATION',evidence=[self.ref(video,'CONTRADICTS'),self.ref(primary,'OFFICIAL_STATUS')],assessment=dict(official_status='Unresolved according to retained primary source.'))
        result=wb.claim_history(claim);self.assertEqual(result['current_assessment']['certainty'],'UNVERIFIED');self.assertEqual(result['events'][0]['references'][0]['role'],'UNRELATED')
        self.assertEqual(result['events'][1]['references'][0]['role'],'CONTRADICTS');self.assertEqual(result['events'][1]['references'][1]['binding']['source_part'],'PRIMARY')
        with self.assertRaisesRegex(ValueError,'VERIFICATION_STEP_REQUIRED'):
            self.event(claim,'fake-verified','CLASSIFICATION',assessment=dict(claim_type='VERIFIED_INFORMATION'))
        for key in ['OPINION','ANECDOTE','REPORTED_SPEECH','INTERPRETATION']:
            self.event(claim,'type-'+key,'CLASSIFICATION',assessment=dict(claim_type=key))
            self.assertEqual(wb.claims('history-task')['claims'][0]['review']['current_assessment']['claim_type'],key)
            self.assertEqual(wb.delivery_summary('history-task')['claims'][0]['review']['current_assessment']['claim_type'],key)
        self.assertEqual(wb.claims('history-task')['claims'][0]['state'],original_state);self.assertFalse(wb.claims('history-task')['claims'][0]['verified'])

    def test_stale_missing_corrupt_original_keeps_frozen_quote_and_rejects_new_binding(self):
        claim=self.claim();obs,ref=self.cite(claim,'Original exact observation.')
        self.event(claim,'original',evidence=[self.ref(ref)])
        with wb._db() as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Changed body',obs['observation_id']))
        result=wb.claim_history(claim);row=result['events'][0]['references'][0]
        self.assertEqual(row['state'],'STALE_OR_MISSING');self.assertIsNone(row['retrieval']);self.assertEqual(row['binding']['quote'],'Original exact observation.');self.assertEqual(result['available_citations'],[])
        with self.assertRaisesRegex(ValueError,'EXACT_CITATION_REQUIRED'):self.event(claim,'invalid','FOLLOWUP',evidence=[self.ref(ref)])
        with wb._db() as db:
            db.execute('PRAGMA foreign_keys=OFF');db.execute('DELETE FROM wb_observation_provenance WHERE observation_id=?',(obs['observation_id'],));db.execute('DELETE FROM wb_observations WHERE id=?',(obs['observation_id'],))
        self.assertEqual(wb.claim_history(claim)['events'][0]['references'][0]['binding']['quote'],'Original exact observation.')
        with wb._db() as db:db.execute('UPDATE wb_claim_review_events SET payload=?',('{}',))
        with self.assertRaisesRegex(ValueError,'HISTORY_CORRUPT'):wb.claim_history(claim)

    def test_stale_head_invalid_dates_profile_scope_and_limits_do_not_append(self):
        claim=self.claim();self.event(claim,'initial')
        for kwargs,reason in [({'expected_head':''},'HEAD_CHANGED'),({'times':{'source_created':'2026-01-01'}},'UTC_DATE_REQUIRED'),({'times':{'received':'2026-01-01T00:00:00Z'}},'TIMES_INVALID'),({'assessment':{'automatic_execution':True}},'ASSESSMENT_INVALID'),({'assessment':{'certainty':'POPULAR'}},'ASSESSMENT_INVALID'),({'evidence':[dict(citation_id='bad',role='TRUTH')]},'REFERENCE_INVALID')]:
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):self.event(claim,'bad-'+reason,'CLASSIFICATION',**kwargs)
        self.assertEqual(wb.claim_history(claim)['event_count'],1)
        with self.assertRaisesRegex(ValueError,'NOT_FOUND'):wb.claim_history(claim,task='foreign-task')
        with patch.object(evidence,'MAX_REVIEW_EVENTS',1):
            with self.assertRaisesRegex(ValueError,'EVENT_LIMIT'):self.event(claim,'over-limit','CLASSIFICATION')
        for kwargs in [dict(limit=9),dict(offset=-1),dict(limit=True)]:
            with self.assertRaisesRegex(ValueError,'PAGE_INVALID'):wb.claim_history(claim,**kwargs)

    def test_cli_reopen_and_all_new_text_copies_mask_dummy_credentials(self):
        claim=self.claim();dummy='unit-test-synthetic-credential-value';obs,ref=self.cite(claim,'Original api_key='+dummy,title='Source api_key='+dummy)
        self.event(claim,'redacted',note='api_key='+dummy,evidence=[self.ref(ref)],assessment=dict(authority='token='+dummy,popularity='secret='+dummy,proposed_action='password='+dummy))
        env=os.environ.copy();env['GG_RESEARCH_DESK_ROOT']=str(desk.ROOT)
        command=[sys.executable,'-X','utf8','-B',str(PROJECT/'gg-research'),'workbench','claim_history']
        result=subprocess.run(command,input=json.dumps(dict(claim_id=claim)),cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr);parsed=json.loads(result.stdout);self.assertEqual(parsed['event_count'],1);self.assertNotIn(dummy,result.stdout)
        self.assertIn('[REDACTED]',result.stdout);self.assertNotIn(dummy,json.dumps(wb.claims('history-task')));self.assertNotIn(dummy,json.dumps(wb.delivery_summary('history-task')))
        self.assertEqual(parsed['events'][0]['references'][0]['binding']['version'],obs['version'])

    def scene(self,claim):
        engine=QQmlEngine();window=QQuickWindow();window.resize(1200,850);window.show();bridge=Bridge();component=QQmlComponent(engine);warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows));component.loadUrl(QUrl.fromLocalFile(str(PROJECT/'qml/components/ResearchWorkbenchSurface.qml')))
        self.wait(lambda:component.status()!=QQmlComponent.Loading);self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
        pane=component.createWithInitialProperties(dict(surfaceHost=bridge,width=1200,height=850));self.assertIsNotNone(pane);pane.setParent(window);pane.setParentItem(window.contentItem());self.objects.extend([pane,component,window,engine,bridge])
        self.wait(lambda:not pane.property('busy'));pane.setProperty('taskFilter','history-task');pane.setProperty('section','Påståenden');pane.refresh();self.wait(lambda:not pane.property('busy'))
        row=variant(pane.property('deskData'))['claims'][0];self.assertTrue(pane.openClaimHistory(row,'',0));self.wait(lambda:not pane.property('busy'))
        dialog=pane.findChild(QObject,'claimHistoryDialog');self.assertIsNotNone(dialog);self.assertTrue(dialog.property('visible'))
        return pane,window,dialog,bridge,warnings,row

    def test_actual_qt_save_history_catalog_and_parent_hide_late_fence(self):
        claim=self.claim();_,ref=self.cite(claim,'Exact original.')
        pane,window,dialog,bridge,warnings,row=self.scene(claim)
        find(window.contentItem(),'claimHistoryNote').setProperty('text','First source-bound observation.')
        checkbox=find(window.contentItem(),'claimHistoryRef_'+ref);self.assertIsNotNone(checkbox);checkbox.setProperty('checked',True)
        # Toggled is the actual QML selection handler; clicked is the save button's actual handler.
        QMetaObject.invokeMethod(checkbox,'toggled');button=find(window.contentItem(),'claimHistorySave');QMetaObject.invokeMethod(button,'clicked')
        self.wait(lambda:not pane.property('busy'));self.wait(lambda:variant(pane.property('claimHistory')).get('event_count')==1)
        self.assertEqual(wb.claim_history(claim)['events'][0]['references'][0]['binding']['quote'],'Exact original.')
        self.assertIn('First source-bound observation',find(window.contentItem(),'claimHistoryEvent0').property('text'))
        bridge.hold=True;self.assertTrue(pane.openClaimHistory(row,'',0));pane.setVisible(False);self.app.processEvents();self.assertFalse(dialog.property('visible'));self.assertEqual(pane.property('historyClaim'),'')
        pane.setVisible(True);bridge.hold=False;self.wait(lambda:not pane.property('busy'));self.assertFalse(dialog.property('visible'));self.assertFalse(variant(pane.property('claimHistory')))
        self.assertTrue(pane.openClaimHistory(row,'',0));self.wait(lambda:not pane.property('busy'));self.assertTrue(dialog.property('visible'))
        self.assertEqual(variant(pane.property('claimHistory'))['event_count'],1);self.assertFalse(warnings,warnings);self.assertFalse(window.grabWindow().isNull())

    def test_actual_qt_stale_quote_visible_source_scope_and_close_reject_late_result(self):
        claim=self.claim();obs,ref=self.cite(claim,'A historical exact source.');self.event(claim,'first',evidence=[self.ref(ref)],assessment=dict(claim_type='OPINION',certainty='UNCERTAIN',presentation='ARTISTIC_VISUALIZATION',authority='Famous author',popularity='Reported million likes'))
        with wb._db() as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Corrupted',obs['observation_id']))
        pane,window,dialog,bridge,warnings,row=self.scene(claim);history=variant(pane.property('claimHistory'))
        self.assertIn('Original source',find(window.contentItem(),'claimCitationTitle').property('text'))
        self.assertIn('Åsikt',find(window.contentItem(),'claimHistoryCurrent').property('text'));self.assertIn('Konstnärlig visualisering',find(window.contentItem(),'claimHistoryCurrent').property('text'))
        pane.setProperty('deliveryData',wb.delivery_summary('history-task'));report=pane.deliveryText()
        for expected in ['OPINION','ARTISTIC_VISUALIZATION','Famous author','Reported million likes','Original source']:self.assertIn(expected,report)
        self.assertEqual(history['events'][0]['references'][0]['state'],'STALE_OR_MISSING');self.assertEqual(history['available_citations'],[])
        self.assertEqual(history['events'][0]['references'][0]['binding']['quote'],'A historical exact source.')
        bridge.hold=True;self.assertTrue(pane.openClaimHistory(row,'',0));QMetaObject.invokeMethod(dialog,'reject');bridge.hold=False;self.wait(lambda:not pane.property('busy'));self.assertFalse(dialog.property('visible'));self.assertFalse(variant(pane.property('claimHistory')))
        self.assertTrue(pane.openClaimHistory(row,'',0));pane.setProperty('taskFilter','other-task');self.wait(lambda:not pane.property('busy'));self.assertFalse(dialog.property('visible'));self.assertFalse(variant(pane.property('claimHistory')));self.assertFalse(warnings,warnings)


# The helper class supplies setup only; its own tests have their separate module.
del EvidenceReviewTests
if __name__=='__main__':unittest.main(verbosity=2)
