"""13.12: the normal history form/CLI preserve chronology and causal limits."""
from __future__ import annotations

import json
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
import subprocess
import sys
import unittest
from unittest.mock import patch

from PySide6.QtCore import QMetaObject,Q_ARG
from backend import research_desk as desk,research_workbench as wb
from tests.test_research_claim_history import ClaimHistoryTests,variant,find


class SourceChronologyTests(unittest.TestCase):
    setUpClass=classmethod(ClaimHistoryTests.setUpClass.__func__)
    setUp=ClaimHistoryTests.setUp
    tearDown=ClaimHistoryTests.tearDown
    wait=ClaimHistoryTests.wait
    claim=ClaimHistoryTests.claim
    cite=ClaimHistoryTests.cite
    event=ClaimHistoryTests.event
    ref=ClaimHistoryTests.ref
    scene=ClaimHistoryTests.scene

    def test_demo_and_incident_keep_three_times_in_history_catalog_and_delivery(self):
        claim=self.claim()
        demo,c1=self.cite(claim,'A controlled demonstration was shown.','local/demo.txt')
        report,c2=self.cite(claim,'A later incident was reported.','local/incident.txt')
        demo_times=dict(event_at='2026-01-01T10:00:00Z',published_at='2026-01-02T11:00:00Z',fetched_at='2026-01-04T12:00:00Z')
        report_times=dict(event_at='2026-01-03T08:00:00Z',published_at='2026-01-05T13:00:00Z',fetched_at='2026-01-06T14:00:00Z')
        self.event(claim,'demo',assessment=dict(observation_kind='DEMONSTRATION'),times=demo_times,evidence=[self.ref(c1)])
        self.event(claim,'report','FOLLOWUP',assessment=dict(observation_kind='INCIDENT_REPORT'),times=report_times,evidence=[self.ref(c2)])
        history=wb.claim_history(claim)
        self.assertEqual(len(history['events']),2)
        self.assertEqual(history['events'][0]['times'],demo_times)
        self.assertEqual(history['events'][1]['times'],report_times)
        self.assertEqual(history['chronology'][0]['observation_kind'],'DEMONSTRATION')
        self.assertEqual(history['chronology'][1]['observation_kind'],'INCIDENT_REPORT')
        self.assertEqual(history['events'][0]['references'][0]['binding']['observation_id'],demo['observation_id'])
        self.assertEqual(history['events'][1]['references'][0]['binding']['observation_id'],report['observation_id'])
        catalog=wb.claims('history-task')['claims'][0]['review']
        delivered=wb.delivery_summary('history-task')['claims'][0]['review']
        self.assertEqual(catalog['chronology'],delivered['chronology'])
        self.assertEqual(catalog['chronology'][0]['fetched_at'],demo_times['fetched_at'])
        self.assertNotEqual(catalog['chronology'][0]['recorded_at'],demo_times['fetched_at'])
        self.assertEqual(catalog['causality']['state'],'NOT_ASSESSED')
        self.assertFalse(catalog['causality']['inferred_from_order'])
        self.assertFalse(delivered['verified'])

    def test_order_and_relabelled_chronology_are_not_causal_evidence(self):
        claim=self.claim();_,citation=self.cite(claim,'Demonstration then incident.','local/sequence.txt',part='PRIMARY')
        self.event(claim,'first',assessment=dict(observation_kind='DEMONSTRATION'),
            times=dict(event_at='2026-01-01T00:00:00Z'),evidence=[self.ref(citation)])
        for kind,assessment,refs,reason in [
            ('CLASSIFICATION',dict(causal_claim='Demo caused incident.'),[self.ref(citation)],'CAUSAL_STEP_REQUIRED'),
            ('CAUSAL_ASSESSMENT',dict(causal_claim='Demo caused incident.'),[],'CAUSAL_EXACT_EVIDENCE_REQUIRED'),
            ('CAUSAL_ASSESSMENT',dict(causal_claim='Demo caused incident.'),[self.ref(citation,'CAUSAL_SUPPORT')],'CAUSAL_SEPARATE_PRIMARY_REQUIRED')]:
            with self.assertRaisesRegex(ValueError,reason):self.event(claim,'rejected-'+kind+reason,kind,assessment=assessment,evidence=refs)
        _,ordinary=self.cite(claim,'An interpretation in a post.','local/post.txt',part='POST')
        with self.assertRaisesRegex(ValueError,'CAUSAL_SEPARATE_PRIMARY_REQUIRED'):
            self.event(claim,'post-cause','CAUSAL_ASSESSMENT',assessment=dict(causal_claim='A proposed cause.'),evidence=[self.ref(ordinary,'CAUSAL_SUPPORT')])
        new_read,relabelled=self.cite(claim,'Demonstration then incident.','local/sequence.txt',part='PRIMARY')
        with self.assertRaisesRegex(ValueError,'CAUSAL_SEPARATE_PRIMARY_REQUIRED'):
            self.event(claim,'same-bytes-new-read','CAUSAL_ASSESSMENT',assessment=dict(causal_claim='Same chronological passage is not new evidence.'),evidence=[self.ref(relabelled,'CAUSAL_SUPPORT')])
        _,contrary=self.cite(claim,'The primary source contradicts the proposed cause.','local/contrary.txt',part='PRIMARY',relation='CONTRADICTS')
        with self.assertRaisesRegex(ValueError,'CAUSAL_SEPARATE_PRIMARY_REQUIRED'):
            self.event(claim,'contradiction-is-not-support','CAUSAL_ASSESSMENT',assessment=dict(causal_claim='Contradiction cannot be relabelled support.'),evidence=[self.ref(contrary,'CAUSAL_SUPPORT')])
        self.assertEqual(wb.claim_history(claim)['event_count'],1)

    def test_separate_primary_cause_is_an_assessment_and_stale_evidence_revokes_binding(self):
        claim=self.claim();_,first=self.cite(claim,'An incident occurred.','local/event.txt')
        self.event(claim,'first',evidence=[self.ref(first)],assessment=dict(observation_kind='INCIDENT_REPORT'))
        source,primary=self.cite(claim,'The controlled valve closure caused the pressure drop.','local/primary-measurement.txt',part='PRIMARY')
        saved=self.event(claim,'cause','CAUSAL_ASSESSMENT',assessment=dict(causal_claim='Valve closure caused the pressure drop.'),evidence=[self.ref(primary,'CAUSAL_SUPPORT')])
        history=wb.claim_history(claim)
        self.assertEqual(history['causality']['state'],'SOURCE_BOUND_ASSESSMENT')
        self.assertEqual(history['causality']['event_id'],saved['event_id'])
        self.assertFalse(history['verified'])
        self.assertEqual(history['events'][1]['references'][0]['binding']['quote'],'The controlled valve closure caused the pressure drop.')
        with wb._db() as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Changed outside journal',source['observation_id']))
        stale=wb.claim_history(claim)
        self.assertEqual(stale['causality']['state'],'STALE_OR_MISSING')
        self.assertIsNone(stale['events'][1]['references'][0]['retrieval'])
        self.assertEqual(wb.delivery_summary('history-task')['claims'][0]['review']['causality']['state'],'STALE_OR_MISSING')
        self.assertEqual(stale['events'][0],history['events'][0])

    def test_unknown_dates_are_unknown_and_invalid_dates_do_not_append(self):
        claim=self.claim();_,first=self.cite(claim,'Only retrieval time is known.')
        self.event(claim,'first',times=dict(fetched_at='2026-01-04T12:00:00Z'),evidence=[self.ref(first)])
        first_event=wb.claim_history(claim)['chronology'][0]
        self.assertIsNone(first_event['event_at']);self.assertIsNone(first_event['published_at'])
        self.assertEqual(first_event['time_provenance']['event_at'],'UNKNOWN')
        self.assertEqual(first_event['time_provenance']['fetched_at'],'REVIEWER_DECLARED')
        with self.assertRaises(ValueError):
            self.event(claim,'bad','CLASSIFICATION',times=dict(published_at='2026-01-04T12:00:00'))
        self.assertEqual(wb.claim_history(claim)['chronology'],[first_event])

    def test_summary_is_bounded_and_full_history_preserves_every_original_event(self):
        claim=self.claim();_,ref=self.cite(claim,'One retained observation.')
        for i in range(11):
            self.event(claim,'event'+str(i),'FIRST_OBSERVATION' if i==0 else 'CLASSIFICATION',
                times=dict(event_at='2026-01-%02dT10:00:00Z'%(i+1)),evidence=[self.ref(ref)])
        summary=wb.delivery_summary('history-task')['claims'][0]['review']
        self.assertEqual(summary['chronology_total'],11)
        self.assertEqual(len(summary['chronology']),8)
        self.assertTrue(summary['chronology_truncated'])
        all_events=wb.claim_history(claim,limit=8)['events']+wb.claim_history(claim,offset=8,limit=8)['events']
        self.assertEqual(len(all_events),11)
        self.assertEqual(all_events[0]['times']['event_at'],'2026-01-01T10:00:00Z')

    def test_public_cli_reopens_timeline_without_turning_record_time_into_fetch_time(self):
        claim=self.claim();_,ref=self.cite(claim,'CLI chronology source.')
        self.event(claim,'cli',times=dict(event_at='2026-01-01T00:00:00Z',published_at='2026-01-02T00:00:00Z'),evidence=[self.ref(ref)])
        env=dict(os.environ,GG_RESEARCH_DESK_ROOT=str(desk.ROOT),GG_DESKTOP_STATE_ROOT=str(self.path/'state'),GG_DESKTOP_DATA_ROOT=str(self.path/'data'),TEMP=str(self.path),TMP=str(self.path),PYTHONDONTWRITEBYTECODE='1')
        run=subprocess.run([sys.executable,'-X','utf8','-B','gg-research','workbench','claim_history'],input=json.dumps(dict(claim_id=claim)),capture_output=True,text=True,encoding='utf-8',env=env,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertEqual(run.returncode,0,run.stderr[-500:])
        result=json.loads(run.stdout)
        self.assertEqual(result['chronology'][0]['published_at'],'2026-01-02T00:00:00Z')
        self.assertIsNone(result['chronology'][0]['fetched_at'])
        self.assertEqual(result['causality']['state'],'NOT_ASSESSED')

    def test_actual_qt_form_stores_three_times_types_and_separate_causal_step(self):
        claim=self.claim()
        _,demo=self.cite(claim,'Demonstration source.','local/demo.txt')
        _,incident=self.cite(claim,'Incident source.','local/incident.txt')
        _,cause=self.cite(claim,'Independent primary causal passage.','local/cause.txt',part='PRIMARY')
        pane,window,dialog,bridge,warnings,row=self.scene(claim)
        def field(name,text):find(window.contentItem(),name).setProperty('text',text)
        def choose_ref(citation,role=0):
            cb=find(window.contentItem(),'claimHistoryRef_'+citation);cb.setProperty('checked',True);QMetaObject.invokeMethod(cb,'toggled')
            combo=find(window.contentItem(),'claimHistoryRole_'+citation);combo.setProperty('currentIndex',role)
            self.assertTrue(QMetaObject.invokeMethod(combo,'activated',Q_ARG(int,role)))
        def save(count):
            QMetaObject.invokeMethod(find(window.contentItem(),'claimHistorySave'),'clicked')
            self.wait(lambda:not pane.property('busy'))
            self.wait(lambda:variant(pane.property('claimHistory')).get('event_count')==count)
        find(window.contentItem(),'claimHistoryObservationKind').setProperty('currentIndex',1)
        field('claimHistoryNote','Separate demonstration observation.')
        for name,value in [('EventAt','2026-01-01T10:00:00Z'),('PublishedAt','2026-01-02T11:00:00Z'),('FetchedAt','2026-01-03T12:00:00Z')]:field('claimHistory'+name,value)
        choose_ref(demo);save(1)
        self.assertIn('Publicerad: 2026-01-02T11:00:00Z',find(window.contentItem(),'claimHistoryEvent0').property('text'))
        find(window.contentItem(),'claimHistoryKind').setProperty('currentIndex',7)
        find(window.contentItem(),'claimHistoryObservationKind').setProperty('currentIndex',2)
        field('claimHistoryNote','Separate later incident report.');field('claimHistoryEventAt','2026-01-04T00:00:00Z')
        choose_ref(incident);save(2)
        find(window.contentItem(),'claimHistoryKind').setProperty('currentIndex',8)
        field('claimHistoryNote','Review the cause with separate primary evidence.')
        field('claimHistoryCausalClaim','An attributed causal assessment.')
        choose_ref(cause,5);save(3)
        history=wb.claim_history(claim)
        self.assertEqual(history['chronology'][0]['observation_kind'],'DEMONSTRATION')
        self.assertEqual(history['chronology'][1]['observation_kind'],'INCIDENT_REPORT')
        self.assertEqual(history['causality']['state'],'SOURCE_BOUND_ASSESSMENT')
        self.assertIn('SOURCE_BOUND_ASSESSMENT',find(window.contentItem(),'claimHistoryCausality').property('text'))
        pane.setProperty('deliveryData',wb.delivery_summary('history-task'))
        report=pane.deliveryText()
        self.assertIn('DEMONSTRATION',report);self.assertIn('INCIDENT_REPORT',report)
        self.assertIn('publicerad: 2026-01-02T11:00:00Z',report)
        self.assertIn('hämtad: 2026-01-03T12:00:00Z',report)
        self.assertIn('SOURCE_BOUND_ASSESSMENT',report)
        self.assertFalse(warnings,warnings)

    def test_normal_handler_repeated_demo_without_times_and_repeated_cause_keep_occurrence_fields(self):
        claim=self.claim()
        _,demo1=self.cite(claim,'First demonstration.','local/demo-one.txt',part='PRIMARY')
        _,demo2=self.cite(claim,'Second demonstration.','local/demo-two.txt',part='PRIMARY')
        _,cause1=self.cite(claim,'Separate first primary causal passage.','local/cause-one.txt',part='PRIMARY')
        _,cause2=self.cite(claim,'Separate later primary causal passage.','local/cause-two.txt',part='PRIMARY')
        pane,window,dialog,bridge,warnings,row=self.scene(claim)
        def field(name,text):find(window.contentItem(),name).setProperty('text',text)
        def pick(citation,role=0,checked=True):
            cb=find(window.contentItem(),'claimHistoryRef_'+citation);cb.setProperty('checked',checked);QMetaObject.invokeMethod(cb,'toggled')
            if checked:
                combo=find(window.contentItem(),'claimHistoryRole_'+citation);combo.setProperty('currentIndex',role)
                self.assertTrue(QMetaObject.invokeMethod(combo,'activated',Q_ARG(int,role)))
        def submit():
            QMetaObject.invokeMethod(find(window.contentItem(),'claimHistorySave'),'clicked')
            self.wait(lambda:not pane.property('busy'))
        for expected,citation in [(1,demo1),(2,demo2)]:
            find(window.contentItem(),'claimHistoryObservationKind').setProperty('currentIndex',1)
            field('claimHistoryNote','A separate demonstration without known source dates.')
            pick(citation);submit()
            self.wait(lambda:variant(pane.property('claimHistory')).get('event_count')==expected)
        two=wb.claim_history(claim)
        self.assertEqual([e['observation_kind'] for e in two['chronology']],['DEMONSTRATION','DEMONSTRATION'])
        self.assertTrue(all(e['event_at'] is None and e['published_at'] is None and e['fetched_at'] is None for e in two['chronology']))
        self.assertEqual(two['events'][1]['assessment'],{'observation_kind':'DEMONSTRATION'})
        find(window.contentItem(),'claimHistoryKind').setProperty('currentIndex',8)
        field('claimHistoryNote','Chronology is not causal evidence.')
        field('claimHistoryCausalClaim','The same explicitly proposed causal claim.')
        pick(demo2,5);submit()
        self.assertEqual(wb.claim_history(claim)['event_count'],2)
        self.assertIn('REVIEW_CAUSAL_SEPARATE_PRIMARY_REQUIRED',pane.property('notice'))
        pick(demo2,checked=False)
        for expected,citation in [(3,cause1),(4,cause2)]:
            find(window.contentItem(),'claimHistoryKind').setProperty('currentIndex',8)
            field('claimHistoryNote','Separate primary evidence for the repeated causal claim.')
            field('claimHistoryCausalClaim','The same explicitly proposed causal claim.')
            pick(citation,5);submit()
            self.wait(lambda:variant(pane.property('claimHistory')).get('event_count')==expected)
        four=wb.claim_history(claim)
        self.assertEqual([e['assessment']['causal_claim'] for e in four['events'][2:]],
                         ['The same explicitly proposed causal claim.']*2)
        self.assertNotEqual(four['events'][2]['id'],four['events'][3]['id'])
        self.assertEqual(four['causality']['state'],'SOURCE_BOUND_ASSESSMENT')
        self.assertFalse(warnings,warnings)


del ClaimHistoryTests
if __name__=='__main__':unittest.main()
