"""Actual local FLOW paths for review gaps, recommendations and scoped controls."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import tempfile
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from backend.flow_runtime import FlowRuntime
from backend.flow_store import FlowStore
from backend.flow_tui import FlowService
from backend.test_artifact_budget import ArtifactBudget


class FlowControlReceiptTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.path = self.budget.path/'flow.sqlite'
        self.service = FlowService(self.path, providers={})
        self.addCleanup(self.service.close)
        self.store = self.service.store

    def create(self, *, independent=False):
        config=dict(self.service.config, max_calls=10, max_inflight=2 if independent else 1, retries=1)
        run=self.store.create_run('Owned current task',config,{'fixture':'control037'})
        specs=[dict(key='source',prompt='Retain source',provider='fixture'),
            dict(key='review',role='reviewer',prompt='Review exact source',provider='fixture',depends_on=['source']),
            dict(key='final',role='integrator',prompt='Use approved review',provider='fixture',depends_on=['review'])]
        if independent:specs.append(dict(key='independent',prompt='Independent data',provider='fixture'))
        ids=self.store.add_jobs(run,specs)
        self.service._selected=run
        return run,ids

    def runtime(self, provider, allowed=lambda run:True):
        runtime=FlowRuntime(self.store,{'fixture':provider},allowed,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CAPACITY'))
        self.addCleanup(runtime.close)
        return runtime

    def settled(self, runtime, run):
        until=time.monotonic()+5
        while time.monotonic()<until:
            value=runtime.status(run)
            if not value['execution']['running']:return value
            time.sleep(.005)
        self.fail('Owned runtime did not settle')

    def source_then_claim_review(self, run, ids):
        self.store.control(run,'resume')
        source=self.store.claim(run,'owned-source')[0]
        self.assertEqual(source['id'],ids[0])
        self.store.complete(source['id'],source['lease'],dict(ok=True,output={'revision':'owned-source-v1'}))
        review=self.store.claim(run,'owned-review')[0]
        if review['role']!='reviewer':
            # Keep the separate admitted job in flight while reviewing its
            # sibling. A status-only pause may drain it, never create a job.
            review=self.store.claim(run,'owned-review')[0]
        self.assertEqual(review['role'],'reviewer')
        return review

    def test_missing_and_timed_out_review_preserve_source_and_block_final(self):
        for result, expected in ((dict(ok=True,output=None),'MISSING'),
                (dict(ok=True,output={}),'MISSING'),(dict(ok=True,output='   '),'MISSING'),
                (dict(ok=False,error='PROVIDER_TIMEOUT'),'TIMED_OUT')):
            with self.subTest(expected=expected,result=result):
                run,ids=self.create()
                class Provider:
                    def execute(provider, job, cancelled=None):
                        if job['role']=='reviewer':return result
                        if job['key']=='source':return dict(ok=True,output={'revision':'owned-source-v1'})
                        raise AssertionError('Integrator must never execute')
                runtime=self.runtime(Provider());runtime.start(run)
                status=self.settled(runtime,run)
                self.assertEqual(status['run']['state'],'FAILED')
                self.assertEqual(self.store.job(ids[0])['result']['output'],{'revision':'owned-source-v1'})
                self.assertEqual(self.store.job(ids[2])['state'],'BLOCKED')
                detail=self.service.detail(ids[1]);self.assertEqual(detail['review_status']['state'],expected)
                self.assertFalse(detail['review_status']['result_accepted'])
                self.assertEqual(detail['result'],{})
                runtime.close()

    def test_late_review_after_cancel_cannot_add_recommendation_or_replace_decision(self):
        run,ids=self.create();entered=threading.Event();release=threading.Event()
        class Provider:
            def execute(provider,job,cancelled=None):
                if job['role']=='reviewer':
                    entered.set()
                    if not release.wait(3):raise AssertionError('OWNED_RELEASE_TIMEOUT')
                    return dict(ok=True,output=dict(verdict='REJECT',summary='Late review',
                        recommendation=dict(reason='Late recommendation',conditions=['cancelled'],stop_when='already stopped')))
                return dict(ok=True,output={'revision':'owned-source-v1'})
        runtime=self.runtime(Provider());runtime.start(run)
        try:
            self.assertTrue(entered.wait(3))
            retained=self.store.job(ids[0])['result']
            runtime.cancel(run)
            original=self.store.latest_control(run)
        finally:release.set()
        self.settled(runtime,run)
        self.assertEqual(self.store.run(run)['state'],'CANCELLED')
        self.assertEqual(self.store.latest_control(run),original)
        self.assertEqual(self.store.job(ids[0])['result'],retained)
        self.assertEqual(self.service.detail(ids[1])['review_status']['state'],'CANCELLED')
        self.assertFalse(any('attempt_outcome' in x for x in self.store.events(run)['events']))
        self.assertEqual(original['before']['counts']['total'],original['observed']['counts']['total'])
        self.assertEqual(original['observed']['counts']['cancelled'],2)

    def test_changed_task_pauses_actual_runtime_and_persists_reason_after_reopen(self):
        run,ids=self.create();entered=threading.Event();release=threading.Event()
        class Provider:
            def execute(provider,job,cancelled=None):
                if job['role']=='reviewer':
                    entered.set()
                    if not release.wait(3):raise AssertionError('OWNED_RELEASE_TIMEOUT')
                    return dict(ok=True,output={'verdict':'APPROVE'})
                return dict(ok=True,output={'revision':'owned-source-v1'})
        runtime=self.runtime(Provider(),lambda value:value['scope']=={'fixture':'control037'})
        runtime.start(run)
        try:
            self.assertTrue(entered.wait(3))
            retained=self.store.job(ids[0])['result']
            self.store.bind_scope(run,{'fixture':'different-current-task'})
            until=time.monotonic()+2
            while time.monotonic()<until and self.store.run(run)['state']!='PAUSED':time.sleep(.005)
            self.assertEqual(self.store.run(run)['reason'],'AUTHORIZATION_CHANGED')
        finally:release.set()
        status=self.settled(runtime,run)
        self.assertEqual(status['run']['state'],'PAUSED')
        self.assertEqual(status['execution']['capacity_reason'],'AUTHORIZATION_CHANGED')
        self.assertEqual(self.store.job(ids[0])['result'],retained)
        self.assertEqual(self.store.job(ids[1])['state'],'READY')
        self.assertEqual(self.store.job(ids[2])['state'],'WAITING')
        runtime.close();self.service.close()
        reopened=FlowService(self.path,providers={});self.addCleanup(reopened.close)
        view=reopened.status(run)
        self.assertEqual(view['run']['reason'],'AUTHORIZATION_CHANGED')
        self.assertEqual(view['execution']['capacity_reason'],'AUTHORIZATION_CHANGED')
        self.assertEqual(view['control_receipt']['observed']['counts']['completed'],1)
        self.assertEqual(reopened.store.job(ids[0])['result'],retained)
        self.assertFalse(view['execution']['running'])

    def test_scope_change_after_runtime_check_cannot_commit_review_or_recommendation(self):
        for verdict in ('APPROVE','REJECT'):
            with self.subTest(verdict=verdict):
                run,ids=self.create();entered=threading.Event();release=threading.Event()
                operation='complete' if verdict=='APPROVE' else 'fail'
                native=getattr(self.store,operation)
                class Provider:
                    def execute(provider,job,cancelled=None):
                        if job['role']=='reviewer':return dict(ok=True,output=dict(verdict=verdict,summary='Candidate',
                            recommendation=dict(reason='Old task',conditions=['Old source'],stop_when='Task changed')))
                        if job['key']=='source':return dict(ok=True,output={'revision':'owned-source-v1'})
                        raise AssertionError('Changed task must never reach integrator')
                def boundary(job_id,*args,**kwargs):
                    if job_id==ids[1]:
                        self.assertIn('expected_run',kwargs)
                        entered.set()
                        if not release.wait(3):raise AssertionError('OWNED_ACK_BOUNDARY_TIMEOUT')
                    return native(job_id,*args,**kwargs)
                runtime=self.runtime(Provider())
                other=FlowStore(self.path)
                try:
                    with patch.object(self.store,operation,side_effect=boundary):
                        runtime.start(run)
                        try:
                            self.assertTrue(entered.wait(3),'Runtime never reached acknowledgement boundary')
                            retained=self.store.job(ids[0])['result']
                            other.bind_scope(run,{'fixture':'changed-after-runtime-check'})
                        finally:release.set()
                        state=self.settled(runtime,run)
                    self.assertEqual(state['run']['state'],'PAUSED')
                    self.assertEqual(state['run']['reason'],'AUTHORIZATION_CHANGED')
                    self.assertEqual(self.store.job(ids[0])['result'],retained)
                    self.assertEqual(self.store.job(ids[1])['result'],{})
                    self.assertEqual(self.store.job(ids[1])['state'],'READY')
                    self.assertEqual(self.store.job(ids[2])['state'],'WAITING')
                    self.assertFalse(any('attempt_outcome' in x for x in self.store.events(run,limit=200)['events']))
                    self.assertEqual(self.store.snapshot(run)['counts']['total'],3)
                finally:other.close();runtime.close()

    def test_scope_change_at_planner_commit_cannot_materialize_old_task_jobs(self):
        config=dict(self.service.config,max_calls=10,retries=1)
        run=self.store.create_run('Owned planner task',config,{'fixture':'planner037'})
        ids=self.store.add_jobs(run,[dict(key='plan',role='planner',prompt='Plan current task',provider='fixture')])
        entered=threading.Event();release=threading.Event();native=self.store.commit_plan
        class Provider:
            def execute(provider,job,cancelled=None):
                self.assertEqual(job['role'],'planner')
                return dict(ok=True,output={'jobs':[{'key':'new-work','prompt':'Only the original task'}]})
        def boundary(*args,**kwargs):
            self.assertIn('expected_run',kwargs)
            entered.set()
            if not release.wait(3):raise AssertionError('OWNED_PLAN_BOUNDARY_TIMEOUT')
            return native(*args,**kwargs)
        runtime=self.runtime(Provider());other=FlowStore(self.path)
        try:
            with patch.object(self.store,'commit_plan',side_effect=boundary):
                runtime.start(run)
                try:
                    self.assertTrue(entered.wait(3))
                    other.bind_scope(run,{'fixture':'changed-before-plan-transaction'})
                finally:release.set()
                state=self.settled(runtime,run)
            self.assertEqual(state['run']['state'],'PAUSED')
            self.assertEqual(state['run']['reason'],'AUTHORIZATION_CHANGED')
            self.assertEqual(state['counts']['total'],1)
            self.assertEqual(self.store.job(ids[0])['result'],{})
            self.assertEqual(self.store.job(ids[0])['state'],'READY')
        finally:other.close();runtime.close()

    def test_each_dispatch_identity_field_is_fenced_inside_ack_transaction(self):
        changes={'generation':1,'request':'Changed actual request','config':None,
            'scope':{'fixture':'changed'},'expires':None}
        for key,value in changes.items():
            for operation in ('complete','fail'):
                with self.subTest(field=key,operation=operation):
                    run,ids=self.create();job=self.source_then_claim_review(run,ids)
                    expected=self.store.run(run)
                    value=(dict(expected['config'],max_calls=11) if key=='config' else
                        expected['expires']+1 if key=='expires' else value)
                    encoded=json.dumps(value) if key in ('config','scope') else value
                    self.store._tx(lambda:self.store.db.execute('UPDATE runs SET '+key+'=? WHERE id=?',(encoded,run)))
                    if operation=='complete':
                        accepted=self.store.complete(job['id'],job['lease'],dict(ok=True,output={'verdict':'APPROVE'}),expected_run=expected)
                    else:
                        accepted=self.store.fail(job['id'],job['lease'],'REVIEW_REJECTED',outcome={'verdict':'REJECT','summary':'Old'},expected_run=expected)
                    self.assertFalse(accepted)
                    self.assertEqual(self.store.run(run)['state'],'PAUSED')
                    self.assertEqual(self.store.run(run)['reason'],'AUTHORIZATION_CHANGED')
                    self.assertEqual(self.store.job(ids[1])['result'],{})
                    self.assertEqual(self.store.job(ids[2])['state'],'WAITING')

    def test_recommendation_is_information_and_explicit_status_control_keeps_job_count(self):
        run,ids=self.create(independent=True);review=self.source_then_claim_review(run,ids)
        self.assertTrue(self.store.fail(review['id'],review['lease'],'REVIEW_REJECTED',outcome=dict(
            verdict='REJECT',summary='Proof differs',recommendation=dict(reason='Obtain current source',
                conditions=['Only this revision','No new task'],stop_when='User cancels',action='EXECUTE'))))
        count=self.store.snapshot(run)['counts']['total'];self.service.pause()
        status=self.service.status();receipt=status['control_receipt']
        self.assertEqual(receipt['before']['state'],'RUNNING');self.assertEqual(receipt['observed']['state'],'PAUSED')
        self.assertEqual(receipt['before']['counts']['total'],count)
        self.assertEqual(receipt['observed']['counts']['total'],count)
        self.assertEqual(receipt['jobs_added'],0);self.assertFalse(receipt['provider_dispatch'])
        self.assertEqual(receipt['external_effect'],'NOT_OBSERVED')
        events=self.service.events(limit=200)['events']
        event=next(x for x in events if 'attempt_outcome' in x)
        suggestion=event['attempt_outcome']['recommendation']
        self.assertEqual(suggestion['conditions'],['Only this revision','No new task'])
        self.assertEqual(suggestion['stop_when'],'User cancels')
        self.assertEqual(suggestion['effect'],'INFORMATION_ONLY')
        self.assertNotIn('action',suggestion)
        observed=next(x for x in events if x['cursor']==receipt['event_cursor'])
        self.assertEqual(observed['control_receipt'],receipt)
        self.assertEqual(self.store.snapshot(run)['counts']['total'],count)

    def test_control_and_observation_roll_back_together_on_receipt_failure(self):
        run,ids=self.create();self.source_then_claim_review(run,ids)
        before=self.store.snapshot(run);history=self.store.events(run,limit=200)
        self.store.db.execute("CREATE TRIGGER own_control_fault BEFORE INSERT ON flow_control_receipts BEGIN SELECT RAISE(ABORT,'owned control fault'); END")
        try:
            with self.assertRaises(sqlite3.IntegrityError):self.store.control(run,'cancel')
        finally:self.store.db.execute('DROP TRIGGER own_control_fault')
        self.assertEqual(self.store.snapshot(run),before)
        self.assertEqual(self.store.events(run,limit=200),history)

    def test_completed_row_without_approved_review_is_not_reported_as_accepted(self):
        run,ids=self.create();review=self.source_then_claim_review(run,ids)
        self.store.complete(review['id'],review['lease'],dict(ok=True,output={'summary':'No verdict'}))
        detail=self.service.detail(review['id'])
        self.assertEqual(detail['state'],'COMPLETED')
        self.assertFalse(detail['review_status']['result_accepted'])
        self.assertEqual(detail['review_status']['state'],'UNAVAILABLE')
        self.assertEqual(self.store.job(ids[2])['state'],'BLOCKED')

    def test_control_receipt_rejects_spoofed_authority_or_changed_event_binding(self):
        run,ids=self.create();self.store.control(run,'pause');receipt=self.store.latest_control(run)
        for update in ({'action_authority':'ALL'},{'run_id':'other-run'},{'jobs_added':True},{'event_cursor':receipt['event_cursor']+1}):
            body=dict(receipt,**update)
            self.store.db.execute('UPDATE flow_control_receipts SET body=?',(json.dumps(body),))
            with self.assertRaisesRegex(ValueError,'FLOW_CONTROL_RECEIPT_INVALID'):self.store.latest_control(run)
            with self.assertRaisesRegex(ValueError,'FLOW_CONTROL_RECEIPT_INVALID'):self.store.events(run)
        self.store.db.execute('UPDATE flow_control_receipts SET body=?',(json.dumps(receipt),))
        self.assertEqual(self.store.latest_control(run),receipt)

    def test_real_cli_status_and_events_share_the_persisted_control_receipt(self):
        from backend import flow_operator as operator
        from backend.platform_support import host_environment
        run,ids=self.create();self.store.control(run,'pause',reason='AUTHORIZATION_CHANGED')
        server=operator.FlowOperatorServer(self.budget.path/'endpoint');self.addCleanup(server.close)
        self.store.bind_scope(run,{'operator_client':server.client_id})
        env=host_environment(dict(os.environ));env.update(server.endpoint_environment())
        env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        root=Path(__file__).resolve().parents[1]
        def cli(action):
            child=subprocess.Popen([sys.executable,'-X','utf8','-B',str(root/'gg-flow'),'--timeout','3',action,run],
                cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    server.drain(lambda action,payload,expected:self.service.assistant_command(action,payload,expected,client_id=server.client_id))
                    try:out,err=child.communicate(timeout=.02);break
                    except subprocess.TimeoutExpired:pass
                else:self.fail('Owned CLI timed out')
                self.assertEqual(child.returncode,0,err.decode('utf-8','replace'))
                return json.loads(out)
            finally:
                if child.poll() is None:child.terminate();child.communicate(timeout=3)
        receipt=self.service.status()['control_receipt']
        self.assertEqual(cli('status')['control_receipt'],receipt)
        event=next(x for x in cli('events')['events'] if x['cursor']==receipt['event_cursor'])
        self.assertEqual(event['control_receipt'],receipt)
        self.assertEqual(self.store.snapshot(run)['counts']['total'],3)

    def test_actual_qml_views_present_receipt_review_gap_and_recommendation(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
        os.environ['QML_DISABLE_DISK_CACHE']='1'
        from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        app=QGuiApplication.instance() or QGuiApplication([])
        run,ids=self.create(independent=True);review=self.source_then_claim_review(run,ids)
        self.store.fail(review['id'],review['lease'],'REVIEW_REJECTED',outcome=dict(verdict='REJECT',summary='Mismatch',
            recommendation=dict(reason='Read current source',conditions=['Exact revision'],stop_when='User cancels')))
        self.service.pause();status=self.service.status();history=self.service.events(limit=200)
        service=self.service
        class Host(QObject):
            @Slot(str,result=str)
            def flowTuiJobDetail(host,job_id):return json.dumps(service.detail(job_id))
        root=Path(__file__).resolve().parents[1]
        for name in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=name):
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(root/'qml/components'/name)))
                self.assertTrue(component.isReady(),[x.toString() for x in component.errors()])
                host=Host()
                item=component.createWithInitialProperties({'width':1000,'height':800,'surfaceHost':host})
                self.assertIsNotNone(item)
                try:
                    flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost')
                    self.assertIsNotNone(flow);flow.setProperty('statusJson',json.dumps(status))
                    app.processEvents()
                    label=flow.findChild(QObject,'flowControlReceipt');self.assertIsNotNone(label)
                    self.assertIn('arbetsjobb 4 → 4',label.property('text'))
                    self.assertIn('extern effekt ej observerad',label.property('text'))
                    wrapper=engine.newQObject(flow)
                    value=wrapper.property('refreshHistory').callWithInstance(wrapper,[engine.toScriptValue(history)])
                    self.assertFalse(value.isError(),value.toString())
                    shown=flow.property('historyText')
                    self.assertIn('Rekommendation (ingen åtgärd): Read current source',shown)
                    self.assertIn('Villkor: Exact revision',shown)
                    self.assertIn('Stoppunkt: User cancels',shown)
                    value=wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(review['id'])])
                    self.assertFalse(value.isError(),value.toString())
                    self.assertIn('Granskaren avvisade underlaget',flow.property('jobDetail'))
                finally:
                    item.deleteLater();component.deleteLater();engine.deleteLater();host.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    app.processEvents()


if __name__=='__main__':unittest.main()
