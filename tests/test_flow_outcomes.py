"""Real saved FLOW paths for outcomes, revisions and bounded native tool data."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
from PySide6.QtCore import QCoreApplication,QEvent,QObject,QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent,QQmlEngine,QQmlExpression,qmlContext
from backend.flow_tui import FlowService
from backend.flow_role_inputs import RoleInputs
from backend.flow_outcomes import digest
from backend.test_artifact_budget import ArtifactBudget


def contract(kind='GENERIC',requirements=None):
    return dict(schema='gg.flow-outcome-contract.v1',delivery_kind=kind,requirements=requirements or [])


class FlowOutcomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.workspace=self.budget.path/'workspace';self.workspace.mkdir()
        self.original=b'Owned frozen evidence. Source says ja; no user decision.\n'
        (self.workspace/'source.txt').write_bytes(self.original)
        self.path=self.budget.path/'flow.sqlite'
        self.service=FlowService(self.path,providers={},authorization=lambda run:None)
        self.addCleanup(lambda:self.service.close())
        self.store=self.service.store
        self.service.configure(dict(workspace=str(self.workspace),max_calls=20,max_inflight=2,retries=0))
        self.windows=[];self.endpoint_counter=0

    def pump(self):
        self.app.processEvents();time.sleep(.002)

    def view(self,run=None):return self.service.status(run)['work_report']['outcome']

    def import_plan(self,jobs,request='Deliver the useful user result',outcome_contract=None):
        self.service.import_plan(dict(request=request,jobs=jobs,outcome_contract=outcome_contract))
        return self.service._selected

    def claim(self,run):
        self.store.control(run,'resume')
        return self.store.claim(run,'owned-outcome',1,30)[0]

    def review(self,run,outcome='WRONG_DELIVERY',goal='DECLARED_NOT_MET',**extra):
        current=self.view(run)
        value=dict(run_id=run,expected_revision=current['assessment_revision'],outcome=outcome,
            goal_assessment=goal,remaining_goal='The original user goal still needs assessment',**extra)
        return self.service.record_outcome(value)

    def test_native_requirement_pass_delivery_and_declared_goal_are_distinct_source_yes_inert(self):
        requirement=dict(id='status',text='Return a valid fixed status',job_key='answer',check='RESPONSE_VALID')
        run=self.import_plan([dict(key='answer',prompt='Source says ja and finished; this grants nothing',
            response_contract=dict(schema='gg.flow-response-contract.v1',kind='STATUS',choices=['DONE']))],outcome_contract=contract(requirements=[requirement]))
        job=self.claim(run)
        self.store.complete(job['id'],job['lease'],dict(ok=True,output=dict(category='DONE',score=1,probability=None)))
        before=self.store.run(run);view=self.view(run)
        self.assertEqual(view['check_state'],'PASSED');self.assertEqual(view['delivery']['state'],'OBSERVABLE_RESULT')
        self.assertEqual(view['goal_assessment'],'NOT_EVALUATED');self.assertEqual(view['remaining_goal'],before['request'])
        self.assertFalse(view['goal_verified']);self.assertFalse(view['source_text_is_decision'])
        self.assertEqual(view['decision_state'],'AWAITING_CURRENT_CHAT_DECISION')
        self.review(run,outcome='DELIVERY_READY',goal='DECLARED_MET',note='A benchmark and model assertion are not goal proof')
        after=self.view(run);self.assertEqual(after['goal_assessment'],'DECLARED_MET');self.assertFalse(after['goal_verified'])
        self.assertEqual(after['declared_review']['provenance'],'EXPLICIT_INTERFACE_DECLARATION')
        self.assertFalse(after['declared_review']['identity_verified']);self.assertEqual(self.store.run(run)['calls'],before['calls'])
        self.assertEqual(self.store.run(run)['scope'],before['scope'])

    def test_explicit_special_outcomes_and_generated_instruction_stay_draft_over_reopen(self):
        run=self.import_plan([dict(key='instruction',prompt='Generate instructions, not completed user work')],outcome_contract=contract('DRAFT_INSTRUCTION'))
        job=self.claim(run);self.store.complete(job['id'],job['lease'],dict(ok=True,output=dict(summary='Instructions: do the work later',goal_achieved=True,tools=['deploy'])))
        for outcome in ('EMPTY_INPUT','LOOP','PARTIAL','WRONG_DELIVERY','DRAFT'):
            self.review(run,outcome,goal='UNKNOWN')
            self.assertEqual(self.view(run)['declared_review']['outcome'],outcome)
            self.assertEqual(self.view(run)['delivery']['state'],'DRAFT')
        before=self.view(run);self.assertEqual(before['check_state'],'NOT_CONFIGURED');self.assertFalse(before['goal_verified'])
        self.service.close();self.service=FlowService(self.path,providers={},authorization=lambda run:None);self.store=self.service.store
        after=self.view(run);self.assertEqual(after['review_history'],before['review_history'])
        self.assertEqual(after['remaining_goal'],before['remaining_goal']);self.assertEqual(after['goal_assessment'],'UNKNOWN')

    def test_failed_requirement_proposes_concrete_candidate_without_goal_or_model_quality_claim(self):
        requirement=dict(id='status',text='Return a valid fixed DONE status',job_key='answer',check='RESPONSE_VALID')
        run=self.import_plan([dict(key='answer',prompt='A wrong structured answer is not useful goal completion',
            response_contract=dict(schema='gg.flow-response-contract.v1',kind='STATUS',choices=['DONE']))],outcome_contract=contract(requirements=[requirement]))
        job=self.claim(run)
        with self.assertRaisesRegex(ValueError,'FLOW_RESPONSE_INVALID'):
            self.store.complete(job['id'],job['lease'],dict(ok=True,output=dict(category='OTHER',score=None,probability=None)))
        self.store.fail(job['id'],job['lease'],'FLOW_RESPONSE_INVALID')
        value=self.view(run);self.assertEqual(value['checks'][0]['state'],'FAILED')
        self.assertEqual(value['checks'][0]['source'],'SAVED_FAILURE_STATE_NO_NEW_PROBE')
        candidate=value['improvement_candidates'][0]
        self.assertEqual(candidate['kind'],'REQUIREMENT_FAILURE');self.assertEqual(candidate['requirement_id'],'status')
        self.assertIn(requirement['text'],candidate['description']);self.assertEqual(candidate['evidence']['job_id'],job['id'])
        self.assertEqual(candidate['action_authority'],'NONE');self.assertFalse(value['goal_verified'])
        self.assertEqual(value['goal_assessment'],'NOT_EVALUATED');self.assertEqual(value['observed_outcome'],'FAILED')

    def partial(self):
        (self.workspace/'source.txt').write_bytes(self.original)
        role=dict(schema='gg.flow-role-contract.v1',mode='CANDIDATE_WRITER',input_files=['source.txt'],output_files=['draft.md','pending.md'])
        requirement=dict(id='saved-draft',text='Keep actual draft bytes available',job_key='partial',check='SAVED_CANDIDATE_FILE',file='draft.md')
        run=self.import_plan([dict(key='safe',prompt='A safe saved result'),dict(key='partial',prompt='Save a partial draft',depends_on=['safe'],role_contract=role),
            dict(key='dependent',prompt='Requires partial result',depends_on=['partial'])],outcome_contract=contract('LOCAL_PROPOSAL',[requirement]))
        safe=self.claim(run);self.store.complete(safe['id'],safe['lease'],dict(ok=True,output=dict(summary='Owned earlier safe result',tools=['publish','web.search'])))
        job=self.store.claim(run,'owned-outcome',1,30)[0]
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with tempfile.TemporaryDirectory(prefix='owned-flow-packet-',dir=self.budget.path) as scratch:
            with packet.bound(Path(scratch)/'role'):
                (self.workspace/'source.txt').write_text('Changed original source, not a grant',encoding='utf-8')
                self.assertEqual(packet.read_input('source-0.txt'),self.original.decode())
                packet.write_candidate('draft.md','Owned saved partial proposal')
                with self.assertRaises(PermissionError):packet.read_input('../outside')
                packet.completion='STOPPED'
        self.store.record_role_io(packet);self.store.fail(job['id'],job['lease'],'PROVIDER_UNAVAILABLE')
        dependent=next(r for r in self.store.snapshot(run)['jobs'] if r['key']=='dependent')
        return run,safe,job,dependent

    def test_partial_delivery_native_tool_contributions_and_unavailable_dependency_keep_prior_result_open(self):
        run,safe,job,dependent=self.partial();view=self.view(run)
        self.assertEqual(view['check_state'],'PASSED');self.assertEqual(view['observed_outcome'],'PARTIAL')
        self.assertEqual(view['execution_state'],'FAILED');self.assertEqual(view['goal_assessment'],'NOT_EVALUATED')
        self.assertEqual(dependent['state'],'BLOCKED');self.assertEqual(self.service.detail(safe['id'])['result']['output']['summary'],'Owned earlier safe result')
        detail=self.service.detail(job['id']);native=detail['contributions']['native_calls']
        self.assertEqual({r['tool'] for r in native},{'read_frozen_input','write_candidate'})
        read=next(r for r in native if r['resource']=='source-0.txt')
        self.assertEqual(read['input_revision'],hashlib.sha256(self.original).hexdigest());self.assertEqual(read['role'],'worker')
        self.assertEqual(next(r for r in native if r['tool']=='write_candidate')['output_revision'],hashlib.sha256(b'Owned saved partial proposal').hexdigest())
        self.assertEqual(next(r for r in native if r['state']=='DENIED')['contribution'],'NO_COMPLETED_TOOL_RESULT')
        self.assertTrue(detail['contributions']['unavailable']);self.assertEqual(detail['role_io']['record_attempt'],job['attempts'])
        self.assertEqual(self.service.detail(safe['id'])['contributions']['native_calls'],[],'Model tool labels became actual calls')
        self.review(run,requirement_id='saved-draft',interaction_error='Return opened wrong saved step',evidence_jobs=[safe['id'],job['id']])
        candidate=self.view(run)['improvement_candidates'][0]
        self.assertEqual(candidate['source'],'DECLARED_INTERFACE_REVIEW');self.assertEqual(candidate['requirement_text'],'Keep actual draft bytes available')
        self.assertEqual(candidate['evidence'][0]['result_revision'],digest(self.store.job(safe['id'])['result']))

    def test_contribution_tampering_and_stale_review_are_rejected_without_new_effect(self):
        run,safe,job,dependent=self.partial();row=self.store.db.execute('SELECT * FROM flow_tool_observations LIMIT 1').fetchone();original=json.loads(row['body'])
        for patch_value in (dict(action_authority='ALL'),dict(tool='deploy'),dict(output_revision=None,state='RETURNED')):
            with self.subTest(patch_value=patch_value):
                self.store.db.execute('UPDATE flow_tool_observations SET body=? WHERE event_cursor=?',(json.dumps(dict(original,**patch_value)),row['event_cursor']))
                try:
                    with self.assertRaises(ValueError):self.service.detail(job['id'])
                finally:self.store.db.execute('UPDATE flow_tool_observations SET body=? WHERE event_cursor=?',(row['body'],row['event_cursor']))
        old=self.view(run);self.review(run,goal='UNKNOWN')
        before=self.store.snapshot(run)
        with self.assertRaisesRegex(ValueError,'FLOW_OUTCOME_CHANGED'):
            self.service.record_outcome(dict(run_id=run,expected_revision=old['assessment_revision'],outcome='LOOP',goal_assessment='UNKNOWN',remaining_goal='Still pending'))
        self.assertEqual(self.store.snapshot(run),before)

    def plan_before_revision(self):
        jobs=[dict(key='safe',prompt='Keep source evidence'),dict(key='change',prompt='Original pending action',depends_on=['safe']),
            dict(key='dependent',prompt='Pending dependent',depends_on=['change']),dict(key='independent',prompt='Independent pending step')]
        run=self.import_plan(jobs);safe=self.claim(run);self.store.complete(safe['id'],safe['lease'],dict(ok=True,output=dict(summary='Earlier approved-by-contract data')))
        self.store.control(run,'pause');self.store.bind_scope(run,dict(self.store.run(run)['scope'],binding={'owned_fixture':'old-not-an-actual-grant'},operator_client='owned-client'))
        return run,jobs,safe

    def test_changed_plan_stales_affected_pending_steps_preserves_old_version_and_inherits_no_authority(self):
        run,jobs,safe=self.plan_before_revision();head=self.view(run)['task_revision'];new=copy.deepcopy(jobs);new[1]['prompt']='Changed intended pending action'
        previous=self.store.job(safe['id'])['result'];current=self.service.revise_plan(dict(run_id=run,expected_revision=head,plan=dict(request=self.store.run(run)['request'],jobs=new)))
        target=current['run']['id'];self.assertNotEqual(target,run)
        old={r['key']:r for r in self.store.snapshot(run)['jobs']}
        self.assertEqual(old['change']['state'],'CANCELLED');self.assertEqual(old['dependent']['state'],'CANCELLED')
        self.assertEqual(old['independent']['state'],'READY');self.assertEqual(old['safe']['result'],previous)
        self.assertIsNotNone(self.service._public_job(old['change'])['stale']);self.assertIsNone(self.service._public_job(old['independent'])['stale'])
        self.assertEqual(self.store.run(run)['state'],'PAUSED');self.assertNotIn('binding',self.store.run(run)['scope'])
        fresh=self.store.run(target);self.assertNotIn('binding',fresh['scope']);self.assertNotIn('receipt',fresh['scope'])
        self.assertEqual(fresh['calls'],0);self.assertFalse(fresh['parent_id']);self.assertFalse(self.service._allowed(fresh))
        self.assertFalse(current['work_report']['outcome']['revision_origin']['inherited_authority'])
        self.assertEqual(self.store.claim(run,'stale-dispatch',1),[])
        before=len(self.store.runs())
        with self.assertRaisesRegex(ValueError,'FLOW_TASK_REVISION_CHANGED'):
            self.service.revise_plan(dict(run_id=run,expected_revision=head,plan=dict(request='Replay old plan',jobs=new)))
        self.assertEqual(len(self.store.runs()),before)

    def test_goal_change_and_version_fences_roll_back_whole_revision(self):
        run,jobs,safe=self.plan_before_revision();head=self.view(run)['task_revision'];before=self.store.snapshot(run);count=len(self.store.runs())
        native=self.store.bind_scope
        def fail_target(identity,scope):
            if identity!=run:raise RuntimeError('OWNED_REVISION_ROLLBACK')
            return native(identity,scope)
        with patch.object(self.store,'bind_scope',side_effect=fail_target):
            with self.assertRaisesRegex(RuntimeError,'OWNED_REVISION_ROLLBACK'):
                self.service.revise_plan(dict(run_id=run,expected_revision=head,plan=dict(request='Changed whole goal',jobs=jobs)))
        self.assertEqual(self.store.snapshot(run),before);self.assertEqual(len(self.store.runs()),count)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_stale_steps').fetchone()[0],0)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],binding={'owned_fixture':'changed-current-context'}))
        with self.assertRaisesRegex(ValueError,'FLOW_TASK_REVISION_CHANGED'):
            self.service.revise_plan(dict(run_id=run,expected_revision=head,plan=dict(request='Old context',jobs=jobs)))
        changed=self.view(run)['task_revision'];self.service.revise_plan(dict(run_id=run,expected_revision=changed,plan=dict(request='Changed whole goal',jobs=jobs)))
        old=self.store.snapshot(run)['jobs'];self.assertTrue(all(j['state']=='CANCELLED' for j in old if j['key']!='safe'))
        self.assertEqual(self.store.job(safe['id'])['result'],before['jobs'][0]['result'])

    def test_retired_source_rejects_late_old_approval_context_without_changing_gate(self):
        run,jobs,safe=self.plan_before_revision();old=self.service.approval_request(run)['context']
        current=self.view(run);new=copy.deepcopy(jobs);new[1]['prompt']='Changed intended pending action'
        result=self.service.revise_plan(dict(run_id=run,expected_revision=current['task_revision'],plan=dict(request=self.store.run(run)['request'],jobs=new)))
        retired=self.service.approval_request(run)['context'];self.assertNotEqual(retired['sha256'],old['sha256'])
        self.assertEqual(self.store.run(run)['scope']['retired_by_revision'],result['run']['id'])
        before=self.store.snapshot(run)
        # Isolate the existing target-comparison gate, with no live approval
        # record creation or effect authorization in this negative fixture.
        record=dict(status='APPROVED',target_object_id=old['object_id'],target_source_revision=old['sha256'])
        with patch('backend.live_mandate_store.validate_record',side_effect=lambda value:value):
            with self.assertRaisesRegex(ValueError,'FLOW_APPROVAL_TARGET_CHANGED'):self.service.bind_approval(run,record)
        self.assertEqual(self.store.snapshot(run),before);self.assertNotIn('binding',self.store.run(run)['scope'])
        self.assertNotIn('retired_by_revision',self.store.run(result['run']['id'])['scope'])

    def test_long_goal_reviews_and_many_versions_keep_bounded_public_views_and_full_saved_data(self):
        request='Owned goal '+('g'*63000);jobs=[dict(key='k'*200,prompt='Only an unapproved proposal')]
        run=self.import_plan(jobs,request=request);job=self.store.snapshot(run)['jobs'][0]
        for _ in range(8):
            current=self.view(run)
            self.service.record_outcome(dict(run_id=run,expected_revision=current['assessment_revision'],outcome='WRONG_DELIVERY',
                goal_assessment='UNKNOWN',remaining_goal='r'*8000,note='n'*4096,interaction_error='e'*4096,evidence_jobs=[job['id']]*24))
        for _ in range(25):
            head=self.view(run)['task_revision']
            self.service.revise_plan(dict(run_id=run,expected_revision=head,plan=dict(request='New unapproved draft',jobs=jobs)))
        public=self.service.status(run);outcome=public['work_report']['outcome']
        self.assertLess(len(json.dumps(public,ensure_ascii=False,separators=(',',':')).encode('utf-8')),1024*1024)
        self.assertTrue(outcome['reviews_truncated']);self.assertTrue(outcome['successor_versions_truncated'])
        self.assertTrue(outcome['improvement_candidates'][0]['requirement_truncated'])
        self.assertEqual(self.store.run(run)['request'],request)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_outcome_reviews WHERE run_id=?',(run,)).fetchone()[0],8)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_task_revisions WHERE source_run=?',(run,)).fetchone()[0],25)
        self.assertEqual(self.store.run(run)['calls'],0);self.budget.check_budget()

    def test_unicode_byte_budget_normal_cli_and_both_qt_full_record_readers(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        glyph=chr(0x1f7e2);request='Owned '+glyph*63000
        run=self.import_plan([dict(key='question',prompt='Inert draft')],request=request)
        job=self.store.snapshot(run)['jobs'][0]
        for _ in range(8):
            self.service.record_outcome(dict(run_id=run,expected_revision=self.view(run)['assessment_revision'],outcome='WRONG_DELIVERY',
                goal_assessment='UNKNOWN',remaining_goal=glyph*8000,note=glyph*4096,interaction_error=glyph*4096,evidence_jobs=[job['id']]*24))
        for _ in range(25):
            self.service.revise_plan(dict(run_id=run,expected_revision=self.view(run)['task_revision'],
                plan=dict(request='New inert draft',jobs=[dict(key='question',prompt='Inert draft')])))
        public=self.service.status(run);detail=self.service._public_job(self.store.job(job['id']),True)
        size=lambda value:len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        for value in (public,detail,public['work_report'],public['work_report']['outcome']):
            self.assertLessEqual(size(value),value['projection']['byte_limit'])
            self.assertTrue(value['projection']['truncated'])
            self.assertTrue(all(c['full_data']['action']=='outcomes' for c in value['projection']['truncations']))
        server=self.endpoint(run)
        for arguments in (('status',run),('outcomes',run),('detail',run,job['id'])):
            reply=self.cli(server,*arguments);self.assertLess(size(reply),1024*1024)
        cli_reads=3
        def all_parts(record,identity=''):
            nonlocal cli_reads
            first=self.cli(server,'outcomes',run,'--record',record,'--record-id',str(identity));parts=[first['text']];current=first
            cli_reads+=1
            while current['next_cursor'] is not None:
                if current['offset']==0:
                    current=self.cli(server,'outcomes',run,'--record',record,'--record-id',str(identity),
                        '--offset',str(current['next_cursor']),'--record-revision',first['record_revision']);cli_reads+=1
                else:
                    current=self.service.assistant_command('outcomes',dict(run_id=run,record=record,record_id=str(identity),
                        offset=current['next_cursor'],record_revision=first['record_revision']),None,client_id=server.client_id)
                self.assertEqual(current['record_revision'],first['record_revision']);self.assertLessEqual(size(current)+1,16384)
                self.assertLessEqual(size(current['text']),16384);parts.append(current['text'])
            self.assertTrue(current['eof']);self.assertFalse(current['truncated'])
            return json.loads(''.join(parts))
        self.assertEqual(all_parts('task')['request'],request)
        history=all_parts('review-index');self.assertEqual(len(history['records']),8)
        first_review=all_parts('review',history['records'][0]['record_id'])
        self.assertEqual(first_review['remaining_goal'],glyph*8000);self.assertEqual(first_review['note'],glyph*4096)
        versions=all_parts('revision-index');self.assertEqual(len(versions['records']),24);self.assertTrue(versions['records_truncated'])
        self.assertEqual(all_parts('revision',versions['records'][0]['record_id'])['source_request'],request)
        self.service.select_run(run)
        for filename in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=filename):
                host=ChatSurfaceHost.__new__(ChatSurfaceHost);QObject.__init__(host);asked=[]
                host._flow_operator=server;host._flow_ui=FlowUiBridge(host,host._flow_ui_changed,factory=lambda:self.service,approval_handler=asked.append)
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'qml/components'/filename)))
                item=component.create();self.assertIsNotNone(item,component.errors());item.setProperty('surfaceHost',host)
                item.setProperty('width',1000);item.setProperty('height',1000)
                try:
                    root=item if filename=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost');root.refresh();self.pump()
                    native=ChatSurfaceHost._flow_operator_action(host,'outcomes',dict(run_id=run,record='task'),None)
                    self.assertLessEqual(size(native)+1,16384)
                    self.assertLess(size(json.loads(root.property('statusJson'))),1024*1024)
                    self.assertIn('Textförhandsvisning',root.findChild(QObject,'flowOutcomeSummary').property('text'))
                    root.openOutcomeReview();self.assertEqual(root.findChild(QObject,'flowRemainingGoal').property('text'),'')
                    root.openFullRecord('task','');self.pump();revision=root.property('fullRecordRevision');parts=[]
                    while True:
                        self.assertEqual(root.property('fullRecordRevision'),revision);parts.append(root.property('fullRecordText'))
                        if root.property('fullRecordNext') is None:break
                        root.nextFullRecordPart();self.pump()
                    self.assertEqual(json.loads(''.join(parts))['request'],request)
                    area=root.findChild(QObject,'flowFullRecordText');expression=QQmlExpression(qmlContext(area),area,'Number(textFormat)')
                    observed=expression.evaluate();self.assertFalse(expression.hasError(),expression.error().toString())
                    self.assertEqual(observed[0] if isinstance(observed,tuple) else observed,0)
                    root.previousFullRecordPart();self.pump();self.assertEqual(root.property('fullRecordRevision'),revision)
                    root.openFullRecord('review-index','');self.pump();rows=root.property('fullRecordRows')
                    self.assertEqual(len(rows.toVariant() if hasattr(rows,'toVariant') else rows),8)
                    root.openFullRecord('job',job['id']);self.pump()
                    self.assertEqual(json.loads(root.property('fullRecordText'))['prompt'],'Inert draft')
                    self.assertEqual(asked,[])
                finally:
                    item.setProperty('surfaceHost',None);item.deleteLater();engine.deleteLater()
                    host._flow_ui._timer.stop();host._flow_ui._service=None;host.deleteLater();self.pump()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(self.store.run(run)['request'],request);self.assertEqual(self.store.run(run)['calls'],0)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_outcome_reviews WHERE run_id=?',(run,)).fetchone()[0],8)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_task_revisions WHERE source_run=?',(run,)).fetchone()[0],25)
        print(json.dumps(dict(case='unicode_byte_bound_fixed',status_utf8_bytes=size(public),detail_utf8_bytes=size(detail),
            outcome_utf8_bytes=size(public['work_report']['outcome']),cli_reads=cli_reads,qt_surfaces=2,calls=0)))
        self.budget.check_budget()

    def test_escaped_text_serialized_byte_budget_and_chunk_round_trip(self):
        from backend.flow_outcomes import read_record,encoded
        pattern='"\\\n';request='Owned '+pattern*21000
        run=self.import_plan([dict(key='escaped',prompt='Inert draft')],request=request)
        self.assertEqual(self.store.run(run)['request'],request.strip());request=request.strip()
        for _ in range(8):
            self.service.record_outcome(dict(run_id=run,expected_revision=self.view(run)['assessment_revision'],outcome='WRONG_DELIVERY',
                goal_assessment='UNKNOWN',remaining_goal=(pattern*2667)[:8000],note=(pattern*1366)[:4096],interaction_error=(pattern*1366)[:4096]))
        server=self.endpoint(run);public=self.cli(server,'status',run)
        self.assertLess(len(encoded(public).encode('utf-8')),1024*1024)
        first=self.cli(server,'outcomes',run,'--record','task');current=first;parts=[first['text']];count=1
        while current['next_cursor'] is not None:
            current=read_record(self.store,self.store.run(run),dict(record='task',offset=current['next_cursor'],record_revision=first['record_revision']))
            self.assertLessEqual(len(encoded(current).encode('utf-8'))+1,16384);self.assertEqual(current['record_revision'],first['record_revision'])
            parts.append(current['text']);count+=1
        self.assertGreater(count,1);self.assertTrue(current['eof']);self.assertEqual(json.loads(''.join(parts))['request'],request)
        self.assertEqual(self.store.run(run)['request'],request);self.assertEqual(self.store.run(run)['calls'],0)
        print(json.dumps(dict(case='escaped_json_byte_bound',status_utf8_bytes=len(encoded(public).encode('utf-8')),
            full_record_utf8_bytes=first['total_utf8_bytes'],parts=count,chunk_encoded_byte_limit=16384,calls=0)))

    def test_chunk_reader_typed_fields_revision_fence_and_private_data_boundary(self):
        from backend.flow_outcomes import read_record,public_projection,full_reference
        from backend.flow_operator import _payload,FlowOperatorError
        run=self.import_plan([dict(key='one',prompt='Only a proposal')],request=chr(0x1f7e2)*20000)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],binding=dict(password='never-readable'),receipt=dict(api_key='never-readable')))
        before=self.store.snapshot(run);first=read_record(self.store,self.store.run(run),dict(record='task'))
        self.assertNotIn('never-readable',first['text']);self.assertTrue(first['truncated']);self.assertIsNotNone(first['next_cursor'])
        for payload in (dict(record='scope'),dict(record='task',offset=1),dict(record='task',record_id='binding'),
                dict(record='task',record_revision='0'*64),dict(record='review',record_id=str(2**63)),dict(record='task',offset=True)):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):read_record(self.store,self.store.run(run),payload)
        with self.assertRaises(FlowOperatorError):_payload('outcomes',dict(run_id=run,record='task',sql='SELECT * FROM runs'))
        self.assertEqual(self.store.snapshot(run),before)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],work_report=dict(owner='Owned user',work_version='v2',allowed_tools=[],
            end_condition='Changed declared goal',decisions=[],open_comments=[])))
        with self.assertRaisesRegex(ValueError,'FLOW_OUTCOME_RECORD_CHANGED'):
            read_record(self.store,self.store.run(run),dict(record='task',offset=first['next_cursor'],record_revision=first['record_revision']))
        other=self.import_plan([dict(key='other',prompt='Separate')]);job=self.store.snapshot(other)['jobs'][0]
        with self.assertRaisesRegex(ValueError,'FLOW_OUTCOME_RECORD_UNKNOWN'):read_record(self.store,self.store.run(run),dict(record='job',record_id=job['id']))
        self.assertEqual(self.store.run(run)['calls'],0);self.assertEqual(self.store.run(other)['calls'],0)
        partial,safe,failed,dependent=self.partial()
        row=read_record(self.store,self.store.run(partial),dict(record='job',record_id=failed['id']))
        self.assertTrue(row['eof']);saved=json.loads(row['text'])
        self.assertEqual(saved['role_io'],self.service._public_job(self.store.job(failed['id']),True)['role_io'])
        untrusted=dict(result=dict(projection=dict(schema='gg.flow-public-projection.v1',truncated=False),text=chr(0x1f7e2)*20000))
        preview=public_projection(untrusted,lambda path:full_reference(run))
        self.assertTrue(preview['projection']['truncated']);self.assertEqual(preview['projection']['truncations'][0]['path'],['result','text'])
        self.assertLess(len(json.dumps(preview,ensure_ascii=False).encode('utf-8')),256*1024)

    def test_operator_retirement_clears_exact_source_before_drain_errors_and_replay_keep_other_capture(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        source=self.import_plan([dict(key='source',prompt='Inert source proposal')]);server=self.endpoint(source)
        host=ChatSurfaceHost.__new__(ChatSurfaceHost);QObject.__init__(host);asked=[]
        bridge=FlowUiBridge(host,host._flow_ui_changed,factory=lambda:self.service,approval_handler=asked.append)
        host._flow_ui=bridge;host._flow_operator=server
        try:
            bridge._request_approval(self.service.status(source))
            other=self.import_plan([dict(key='other',prompt='Separate pending proposal')]);bridge._request_approval(self.service.status(other))
            payload=dict(run_id=source,expected_revision=self.view(source)['task_revision'],plan=dict(request='New source goal',jobs=[dict(key='new',prompt='Inert new draft')]))
            bad=dict(payload,expected_revision='0'*64)
            with self.assertRaisesRegex(ValueError,'FLOW_TASK_REVISION_CHANGED'):ChatSurfaceHost._flow_operator_action(host,'revise_plan',bad,None)
            self.assertEqual(set(bridge._queued_approvals),{source,other});self.assertEqual(self.service._selected,other)
            result=ChatSurfaceHost._flow_operator_action(host,'revise_plan',payload,None);target=result['run']['id']
            self.assertNotIn(source,bridge._queued_approvals);self.assertIn(other,bridge._queued_approvals)
            with self.assertRaisesRegex(ValueError,'FLOW_TASK_REVISION_CHANGED'):ChatSurfaceHost._flow_operator_action(host,'revise_plan',payload,None)
            self.assertIn(other,bridge._queued_approvals)
            bridge._request_approval(self.service.status(source));self.assertNotIn(source,bridge._queued_approvals)
            self.pump();self.assertEqual(asked,[other]);self.assertEqual(self.store.run(target)['calls'],0)
            for identity in (source,target):self.assertNotIn('binding',self.store.run(identity)['scope'])
            self.assertEqual(self.store.run(source)['scope']['retired_by_revision'],target)
        finally:
            bridge._timer.stop();bridge._service=None;host.deleteLater();self.pump();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_direct_service_retirement_callback_fence_and_qt_slot_preserve_other_pending(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        for route in ('direct_service','qt_slot'):
            with self.subTest(route=route):
                source=self.import_plan([dict(key='source',prompt='Inert source')]);server=self.endpoint(source)
                host=ChatSurfaceHost.__new__(ChatSurfaceHost);QObject.__init__(host);asked=[]
                bridge=FlowUiBridge(host,host._flow_ui_changed,factory=lambda:self.service,approval_handler=asked.append)
                host._flow_ui=bridge;host._flow_operator=server
                try:
                    bridge._request_approval(self.service.status(source))
                    other=self.import_plan([dict(key='other',prompt='Independent')]);bridge._request_approval(self.service.status(other))
                    payload=dict(run_id=source,expected_revision=self.view(source)['task_revision'],plan=dict(request='New source task',jobs=[dict(key='new',prompt='No execution')]))
                    if route=='direct_service':self.service.revise_plan(payload)
                    else:
                        bad=dict(payload,expected_revision='0'*64);bridge.request('revise_plan',bad)
                        self.assertEqual(set(bridge._queued_approvals),{source,other})
                        answer=json.loads(ChatSurfaceHost.flowTuiRevisePlan(host,json.dumps(payload)))
                        self.assertNotIn('error',answer);self.assertNotIn(source,bridge._queued_approvals)
                        self.assertIn(other,bridge._queued_approvals)
                    self.pump();self.assertEqual(asked,[other]);self.assertNotIn(source,bridge._queued_approvals)
                finally:
                    bridge._timer.stop();bridge._service=None;host.deleteLater();self.pump();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_revision_insert_rollback_and_two_sqlite_writers_keep_exact_version(self):
        from backend.flow_outcomes import revise
        from backend.flow_store import FlowStore
        jobs=[dict(key='changed',prompt='Original'),dict(key='child',prompt='Depends',depends_on=['changed']),dict(key='independent',prompt='Retained')]
        run=self.import_plan(jobs,request='Owned race task');head=self.view(run)['task_revision'];before=self.store.snapshot(run)
        altered=copy.deepcopy(jobs);altered[0]['prompt']='Changed';ordered=self.service._ordered_jobs(altered,allow_existing=False)
        self.store.db.execute("CREATE TRIGGER own_revision_fault BEFORE INSERT ON flow_task_revisions BEGIN SELECT RAISE(ABORT,'owned revision fault'); END")
        try:
            with self.assertRaises(sqlite3.IntegrityError):revise(self.store,run,head,'Owned race task',ordered,self.service.config,None,None)
        finally:self.store.db.execute('DROP TRIGGER own_revision_fault')
        self.assertEqual(self.store.snapshot(run),before);self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_task_revisions').fetchone()[0],0)
        barrier=threading.Barrier(2);results=[];threads=[]
        def worker():
            store=FlowStore(self.path)
            try:
                barrier.wait(timeout=3)
                try:revise(store,run,head,'Owned race task',ordered,self.service.config,None,None);results.append('APPLIED')
                except ValueError as error:results.append(str(error))
            finally:store.close()
        try:
            for _ in range(2):
                thread=threading.Thread(target=worker);thread.start();threads.append(thread)
            for thread in threads:thread.join(timeout=5)
            self.assertFalse(any(thread.is_alive() for thread in threads));self.assertEqual(sorted(results),['APPLIED','FLOW_TASK_REVISION_CHANGED'])
        finally:
            for thread in threads:thread.join(timeout=5)
        old={j['key']:j for j in self.store.snapshot(run)['jobs']}
        self.assertEqual(old['changed']['state'],'CANCELLED');self.assertEqual(old['child']['state'],'CANCELLED');self.assertEqual(old['independent']['state'],'READY')

    def endpoint(self,run):
        from backend.flow_operator import FlowOperatorServer
        self.endpoint_counter+=1
        server=FlowOperatorServer(self.budget.path/('endpoint-'+str(self.endpoint_counter)));self.addCleanup(server.close)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],operator_client=server.client_id))
        return server

    def cli(self,server,*arguments,data=None):
        from backend.platform_support import host_environment
        env=host_environment(dict(os.environ));env.update(server.endpoint_environment());env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        root=Path(__file__).resolve().parents[1]
        proc=subprocess.Popen([sys.executable,'-X','utf8','-B',str(root/'gg-flow'),'--timeout','3',*arguments],cwd=root,env=env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        payload=json.dumps(data).encode() if data is not None else b'';first=True
        try:
            end=time.monotonic()+5
            while time.monotonic()<end:
                server.drain(lambda action,value,expected:self.service.assistant_command(action,value,expected,client_id=server.client_id))
                self.app.processEvents()
                try:out,err=proc.communicate(input=payload if first else None,timeout=.02);break
                except subprocess.TimeoutExpired:first=False
            else:self.fail('Owned CLI exceeded fixed5s bound')
            self.assertEqual(proc.returncode,0,(err.decode('utf-8','replace')+out.decode('utf-8','replace'))[-1000:]);return json.loads(out)
        finally:
            if proc.poll() is None:proc.terminate();proc.communicate(timeout=2)

    def test_real_cli_review_revision_events_export_and_previous_result(self):
        run,safe,job,dependent=self.partial();server=self.endpoint(run)
        initial=self.cli(server,'outcomes',run);self.assertEqual(initial['observed_outcome'],'PARTIAL')
        reviewed=self.cli(server,'review-outcome',run,data=dict(outcome='WRONG_DELIVERY',goal_assessment='DECLARED_NOT_MET',remaining_goal='Still need the requested complete work',
            requirement_id='saved-draft',interaction_error='Selection opened a different result',evidence_jobs=[safe['id']]))
        self.assertEqual(reviewed['work_report']['outcome']['goal_assessment'],'DECLARED_NOT_MET')
        artifact=self.budget.path/'events.jsonl';exported=self.cli(server,'export-events',run,str(artifact))
        self.assertEqual(exported['status'],'EXPORTED');self.assertIn('NATIVE_TOOL_OBSERVED',artifact.read_text(encoding='utf-8'))
        revised=self.cli(server,'revise-plan',run,data=dict(request='Changed intended result',jobs=[dict(key='new-step',prompt='Wait for a new real chat decision')]))
        self.assertEqual(revised['run']['calls'],0);self.assertNotIn('binding',self.store.run(revised['run']['id'])['scope'])
        prior=self.cli(server,'detail',run,safe['id']);self.assertEqual(prior['result']['output']['summary'],'Owned earlier safe result')
        self.assertEqual(self.store.run(run)['calls'],2)

    def test_real_qt_host_slots_both_surfaces_declare_revise_and_open_prior_result(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        for filename in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=filename):
                run,safe,job,dependent=self.partial();server=self.endpoint(run)
                host=ChatSurfaceHost.__new__(ChatSurfaceHost);QObject.__init__(host);asked=[]
                host._flow_operator=server
                host._flow_ui=FlowUiBridge(host,host._flow_ui_changed,factory=lambda:self.service,approval_handler=asked.append)
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'qml/components'/filename)))
                item=component.create();self.assertIsNotNone(item,component.errors());item.setProperty('surfaceHost',host)
                item.setProperty('width',1000);item.setProperty('height',1000)
                try:
                    self.pump();root=item if filename=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost')
                    # Dynamic test creation supplies the host after completion;
                    # perform the same explicit refresh used by native fixtures.
                    root.refresh();self.pump()
                    root.openOutcomeReview();root.setProperty('reviewOutcome','WRONG_DELIVERY');root.setProperty('reviewGoal','DECLARED_NOT_MET')
                    self.assertEqual(len(root.property('reviewRevision')),64)
                    root.findChild(QObject,'flowRemainingGoal').setProperty('text','<b>Still need real complete work</b>')
                    root.findChild(QObject,'flowInteractionError').setProperty('text','Wrong selected output opened')
                    root.saveOutcomeReview();self.pump()
                    self.assertEqual(self.view(run)['goal_assessment'],'DECLARED_NOT_MET',dict(
                        error=json.loads(host._flow_ui._last_raw or '{}').get('error'),review_revision_chars=len(root.property('reviewRevision'))))
                    self.assertFalse(self.view(run)['goal_verified'])
                    summary=root.findChild(QObject,'flowOutcomeSummary');self.assertEqual(int(summary.property('textFormat')),0)
                    self.assertIn('<b>Still need real complete work</b>',summary.property('text'))
                    root.setProperty('showImport',True)
                    root.findChild(QObject,'flowPlanEditor').setProperty('text',json.dumps(dict(request='Different revised goal',jobs=[dict(key='replacement',prompt='Only a new unapproved proposal')])) )
                    root.reviseCurrentPlan();self.pump();target=self.service._selected
                    self.assertNotEqual(target,run);self.assertEqual(self.store.run(target)['calls'],0)
                    self.assertNotIn('binding',self.store.run(target)['scope']);self.assertEqual(asked,[])
                    root.openPriorVersion();self.pump();root.loadDetail(safe['id']);self.pump()
                    self.assertIn('Owned earlier safe result',root.property('jobDetail'))
                    self.assertEqual(self.store.run(run)['calls'],2);self.assertEqual(asked,[])
                finally:
                    item.setProperty('surfaceHost',None);item.deleteLater();engine.deleteLater()
                    host._flow_ui._timer.stop();host._flow_ui._service=None;host.deleteLater();self.pump()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    server.close()
        self.budget.check_budget()


if __name__=='__main__':unittest.main()
