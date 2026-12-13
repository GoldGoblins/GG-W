"""Frozen role packets and genuinely bounded proposal writes in owned queues."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from backend.flow_role_inputs import RoleInputs,SCHEMA,validate
from backend.flow_runtime import FlowRuntime
from backend.flow_tui import FlowService
from backend.test_artifact_budget import ArtifactBudget


def policy(mode='READ_ONLY',inputs=None,outputs=None):
    return dict(schema=SCHEMA,mode=mode,input_files=inputs or [],output_files=outputs or [])


class FlowRoleInputTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.workspace=self.budget.path/'workspace';self.workspace.mkdir()
        (self.workspace/'source.txt').write_text('Owned original revision one',encoding='utf-8')
        self.service=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(self.service.close)
        self.store=self.service.store
        self.service.configure({'workspace':str(self.workspace),'max_calls':10,'max_inflight':2})

    def add_run(self,role='worker',mode='READ_ONLY',outputs=None):
        run=self.store.create_run('Owned role task',self.service.config,{})
        ids=self.store.add_jobs(run,[dict(key='role',role=role,prompt='Only selected input',provider='fixture',
            role_contract=policy(mode,['source.txt'],outputs))])
        self.store.control(run,'resume');job=self.store.claim(run,'owned-role')[0]
        self.service._selected=run
        return run,job

    def test_role_contract_denies_private_inputs_and_reviewer_write_mode(self):
        for value,role in ((policy('CANDIDATE_WRITER',outputs=['out.md']),'reviewer'),
                (policy(inputs=['.env']),'worker'),(policy(inputs=['../outside.txt']),'worker'),
                (policy('CANDIDATE_WRITER',outputs=['../out.md']),'worker')):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):validate(value,role)

    def test_frozen_bytes_stay_bound_and_read_role_cannot_use_write_tool(self):
        run,job=self.add_run(role='reviewer')
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with packet.bound(self.budget.path/'packet'):
            (self.workspace/'source.txt').write_text('Changed original revision two',encoding='utf-8')
            self.assertEqual(packet.read_input('source-0.txt'),'Owned original revision one')
            with self.assertRaises(PermissionError):packet.write_candidate('out.md','DENIED')
            with self.assertRaises(PermissionError):packet.read_input('../source.txt')
            self.assertFalse(list(packet.output.iterdir()))
            packet.completion='COMPLETED'
        self.assertTrue(self.store.record_role_io(packet))
        self.assertFalse(self.store.record_role_io(packet))
        receipt=self.service.detail(job['id'])['role_io']['record']
        self.assertEqual(receipt['denied_api_writes'],1)
        self.assertEqual(receipt['allowed_tools'],['read_frozen_input'])
        self.assertEqual(receipt['candidate_outputs'],[])
        self.assertEqual((self.workspace/'source.txt').read_text(encoding='utf-8'),'Changed original revision two')

    def test_write_tool_limits_names_bytes_and_only_writes_declared_candidate(self):
        run,job=self.add_run(mode='CANDIDATE_WRITER',outputs=['candidate.md'])
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with packet.bound(self.budget.path/'packet'):
            for name,text in (('../outside.md','x'),('other.md','x'),('candidate.md','x'*4097)):
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):packet.write_candidate(name,text)
            packet.write_candidate('candidate.md','Owned unapplied proposal')
            self.assertEqual((packet.output/'candidate.md').read_text(encoding='utf-8'),'Owned unapplied proposal')
            self.assertEqual((self.workspace/'source.txt').read_text(encoding='utf-8'),'Owned original revision one')
            packet.completion='COMPLETED'
        self.store.record_role_io(packet)
        self.assertEqual(self.service.detail(job['id'])['role_io']['record']['candidate_outputs'][0]['text'],'Owned unapplied proposal')

    def test_write_tool_revalidates_task_before_file_io_and_retains_prior_partial_data(self):
        run,job=self.add_run(mode='CANDIDATE_WRITER',outputs=['first.md','second.md'])
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with packet.bound(self.budget.path/'packet'):
            packet.write_candidate('first.md','Saved before task changed')
            self.store.bind_scope(run,{'fixture':'different task'})
            with self.assertRaises(PermissionError):packet.write_candidate('second.md','MUST NOT BE WRITTEN')
            self.assertFalse((packet.output/'second.md').exists())
            packet.completion='STOPPED'
        self.store.record_role_io(packet)
        view=self.service.detail(job['id'])['role_io']['record']
        self.assertEqual(view['candidate_outputs'][0]['text'],'Saved before task changed')
        self.assertEqual(view['missing_output_files'],['second.md'])

    def test_stored_role_receipt_rejects_spoofed_authority_or_false_source_fields(self):
        run,job=self.add_run(role='reviewer')
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with packet.bound(self.budget.path/'packet'):pass
        self.store.record_role_io(packet)
        original=self.service.detail(job['id'])['role_io']['record']
        for update in ({'action_authority':'ALL'},{'allowed_tools':['write_source']},
                {'sources':[dict(original['sources'][0],private_scope='IGNORED')]}):
            body=dict(original,**update)
            self.store.db.execute('UPDATE flow_role_io SET body=?',(json.dumps(body),))
            with self.assertRaises(ValueError):self.service.detail(job['id'])
        self.store.db.execute('UPDATE flow_role_io SET body=?',(json.dumps(original),))

    def test_native_runtime_separates_writer_from_readonly_reviewer_and_preserves_partial(self):
        self.service.import_plan(dict(request='Owned bounded writer queue',jobs=[dict(key='write',prompt='Prepare two proposals',
            role_contract=policy('CANDIDATE_WRITER',['source.txt'],['first.md','second.md']))]))
        run=self.service._selected;self.service._prepare_run(run)
        writer=next(j for j in self.store.snapshot(run)['jobs'] if j['role']=='worker')
        reviewer=next(j for j in self.store.snapshot(run)['jobs'] if j['role']=='reviewer')
        self.assertEqual(reviewer['role_contract']['mode'],'READ_ONLY')
        seen=[];outer=self
        class Provider:
            def execute(provider,job,cancelled=None):
                packet=job.get('_native_role_inputs')
                if packet is not None:
                    with tempfile.TemporaryDirectory(dir=outer.budget.path) as scratch:
                        with packet.bound(Path(scratch)/'role'):
                            seen.append(job['role'])
                            if job['role']=='worker':
                                packet.write_candidate('first.md','First saved part')
                                packet.completion='STOPPED'
                                return dict(ok=False,error='TIMEOUT',retryable=False)
                            raise AssertionError('Failed writer cannot release reviewer')
                raise AssertionError('Unbound role must not execute')
        runtime=FlowRuntime(self.store,{'codex':Provider()},lambda current:True,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CAPACITY'));self.addCleanup(runtime.close)
        runtime.start(run);deadline=time.monotonic()+4
        while time.monotonic()<deadline and runtime.status(run)['execution']['running']:time.sleep(.005)
        self.assertFalse(runtime.status(run)['execution']['running'])
        self.assertEqual(seen,['worker'])
        view=self.service.detail(writer['id'])['role_io']['record']
        self.assertEqual(view['completion'],'STOPPED');self.assertEqual(view['candidate_outputs'][0]['name'],'first.md')
        self.assertEqual(view['missing_output_files'],['second.md'])
        self.assertEqual(self.store.job(reviewer['id'])['state'],'BLOCKED')
        runtime.close();self.service.close()
        reopened=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(reopened.close)
        reopened._selected=run
        self.assertEqual(reopened.detail(writer['id'])['role_io']['record'],view)
        self.assertFalse(reopened.runtime.status(run)['execution']['running'])

    def test_successful_writer_reviewer_reads_native_saved_proposal_and_denied_write(self):
        self.service.import_plan(dict(request='Owned frozen review queue',jobs=[dict(key='write',prompt='Prepare proposal',
            role_contract=policy('CANDIDATE_WRITER',['source.txt'],['candidate.md']))]))
        run=self.service._selected;self.service._prepare_run(run);outer=self;seen=[]
        class Provider:
            def execute(provider,job,cancelled=None):
                packet=job.get('_native_role_inputs')
                if packet is not None:
                    with tempfile.TemporaryDirectory(dir=outer.budget.path) as scratch:
                        with packet.bound(Path(scratch)/'role'):
                            if job['role']=='worker':packet.write_candidate('candidate.md','Saved actual candidate')
                            else:
                                record=json.loads(packet.read_input('prerequisite-0.json'))
                                if job['role']=='reviewer':
                                    saved=record['role_io']['record']['candidate_outputs'][0]
                                    outer.assertEqual(saved['text'],'Saved actual candidate')
                                else:
                                    outer.assertEqual(job['role'],'integrator')
                                    outer.assertEqual(record['role'],'reviewer')
                                    outer.assertEqual(record['result']['output']['verdict'],'APPROVE')
                                    outer.assertEqual(record['role_io']['contract']['mode'],'READ_ONLY')
                                with outer.assertRaises(PermissionError):packet.write_candidate('candidate.md','POISON')
                            packet.completion='COMPLETED';seen.append(job['role'])
                return dict(ok=True,output={'summary':'Owned result','verdict':'APPROVE' if job['role']=='reviewer' else 'COMPLETE'})
        runtime=FlowRuntime(self.store,{'codex':Provider()},lambda current:True,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CAPACITY'));self.addCleanup(runtime.close)
        runtime.start(run);deadline=time.monotonic()+4
        while time.monotonic()<deadline and runtime.status(run)['execution']['running']:time.sleep(.005)
        self.assertEqual(runtime.status(run)['run']['state'],'COMPLETED')
        self.assertEqual(seen,['worker','reviewer','integrator'])
        review=next(j for j in self.store.snapshot(run)['jobs'] if j['role']=='reviewer')
        self.assertEqual(self.service.detail(review['id'])['role_io']['record']['denied_api_writes'],1)

    def test_actual_qml_views_show_saved_partial_role_output_and_missing_files(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
        os.environ['QML_DISABLE_DISK_CACHE']='1'
        from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        app=QGuiApplication.instance() or QGuiApplication([])
        run,job=self.add_run(mode='CANDIDATE_WRITER',outputs=['first.md','second.md'])
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        with packet.bound(self.budget.path/'packet'):
            packet.write_candidate('first.md','Visible saved partial proposal')
            packet.completion='STOPPED'
        self.store.record_role_io(packet)
        self.store.fail(job['id'],job['lease'],'TIMEOUT')
        service=self.service
        class Host(QObject):
            @Slot(str,result=str)
            def flowTuiJobDetail(host,job_id):return json.dumps(service.detail(job_id))
        root=Path(__file__).resolve().parents[1]
        for name in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=name):
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(root/'qml/components'/name)))
                self.assertTrue(component.isReady(),[x.toString() for x in component.errors()])
                host=Host();item=component.createWithInitialProperties({'width':1000,'height':800,'surfaceHost':host})
                self.assertIsNotNone(item)
                try:
                    flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost')
                    self.assertIsNotNone(flow);app.processEvents()
                    wrapper=engine.newQObject(flow)
                    value=wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(job['id'])])
                    self.assertFalse(value.isError(),value.toString())
                    shown=flow.property('jobDetail')
                    for text in ('CANDIDATE_WRITER','STOPPED','write_candidate','Visible saved partial proposal','second.md',
                            'source.txt','ingen behörighet','Historiskt rollkvitto'):
                        self.assertIn(text,shown)
                finally:
                    item.deleteLater();component.deleteLater();engine.deleteLater();host.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()

    def test_existing_codex_adapter_uses_frozen_workspace_and_bounded_candidate_api(self):
        from tests import test_flow_providers as fixtures
        fixture=fixtures.ProviderTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        (fixture.workspace/'source.txt').write_text('Native adapter own source',encoding='utf-8')
        self.service.configure({'workspace':str(fixture.workspace)})
        run,job=self.add_run(mode='CANDIDATE_WRITER',outputs=['candidate.md'])
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        class FakeRoleCodex(fixtures.FakeCodex):
            def __call__(runner,argv,**options):
                if 'sandbox' in argv and any('FLOW_ROLE_READ_OK' in str(arg) for arg in argv):
                    return 0,b'FLOW_ROLE_READ_OK\nFLOW_ROLE_INPUT_WRITE_DENIED\nFLOW_ROLE_ORIGINAL_READ_DENIED\nFLOW_ROLE_CANDIDATE_DENIED',b'','NONE'
                return super().__call__(argv,**options)
        fake=FakeRoleCodex(stdout=fixtures.events(dict(summary='Owned proposal',findings=[],artifacts=['candidate.md'],
            verdict='COMPLETE',candidate_files=[dict(name='candidate.md',text='Actual bounded candidate')])))
        provider=fixture.provider(fake,authorize=lambda effect:dict(task_id='fixture',target_object_id='flow.run.'+run,target_source_revision='fixture'))
        result=provider.execute(dict(job,workspace=str(fixture.workspace),context='{}',_native_role_inputs=packet))
        self.assertTrue(result['ok'],result)
        self.assertNotEqual(fake.prompt['workspace'],str(fixture.workspace))
        self.assertEqual(packet.receipt['candidate_outputs'][0]['text'],'Actual bounded candidate')
        self.assertFalse(packet.workspace.exists(),'Provider-owned snapshot must be removed after the attempt')
        self.assertTrue(self.store.record_role_io(packet))

    def test_timeout_adapter_cannot_save_late_complete_json_as_role_output(self):
        from tests import test_flow_providers as fixtures
        fixture=fixtures.ProviderTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        (fixture.workspace/'source.txt').write_text('Native adapter own source',encoding='utf-8')
        self.service.configure({'workspace':str(fixture.workspace)})
        run,job=self.add_run(mode='CANDIDATE_WRITER',outputs=['candidate.md'])
        packet=RoleInputs(self.store,job,self.store.run(run),'{}')
        class FakeStoppedCodex(fixtures.FakeCodex):
            def __call__(runner,argv,**options):
                if 'sandbox' in argv and any('FLOW_ROLE_READ_OK' in str(arg) for arg in argv):
                    return 0,b'FLOW_ROLE_READ_OK\nFLOW_ROLE_INPUT_WRITE_DENIED\nFLOW_ROLE_ORIGINAL_READ_DENIED\nFLOW_ROLE_CANDIDATE_DENIED',b'','NONE'
                result=super().__call__(argv,**options)
                return (*result[:3],'TIMEOUT') if 'exec' in argv and '--help' not in argv else result
        fake=FakeStoppedCodex(stdout=fixtures.events(dict(summary='Late owned proposal',findings=[],artifacts=[],
            verdict='COMPLETE',candidate_files=[dict(name='candidate.md',text='MUST NOT BE SAVED')])))
        provider=fixture.provider(fake,authorize=lambda effect:dict(task_id='fixture',target_object_id='flow.run.'+run,target_source_revision='fixture'))
        result=provider.execute(dict(job,workspace=str(fixture.workspace),context='{}',_native_role_inputs=packet))
        self.assertFalse(result['ok']);self.assertEqual(result['error'],'TIMEOUT')
        self.assertEqual(packet.receipt['candidate_outputs'],[])
        self.assertEqual(packet.receipt['missing_output_files'],['candidate.md'])
        self.assertEqual(packet.receipt['completion'],'STOPPED')

    @unittest.skipUnless(os.name=='nt' and os.environ.get('GG_TEST_CODEX_ISOLATION')=='1',
        'opt-in existing native sandbox role probe only, no model/network/install')
    def test_existing_native_sandbox_reads_frozen_input_and_denies_actual_mutation(self):
        from backend.flow_providers import CodexProvider,_environment
        from backend.platform_support import windows_codex_binary
        binary=windows_codex_binary();self.assertTrue(binary,'Already-installed native CLI required')
        for mode in ('READ_ONLY','CANDIDATE_WRITER'):
            with self.subTest(mode=mode):
                run,job=self.add_run(role='reviewer' if mode=='READ_ONLY' else 'worker',mode=mode,
                    outputs=['candidate.md'] if mode=='CANDIDATE_WRITER' else [])
                packet=RoleInputs(self.store,job,self.store.run(run),'{}')
                scratch=self.budget.path/('native-'+mode);scratch.mkdir()
                home=scratch/'empty-home';home.mkdir()
                provider=CodexProvider(binary=binary,codex_home=home,workspace_root=self.workspace)
                with packet.bound(scratch/'packet'):
                    error=packet.preflight(provider,scratch=scratch,env=_environment(home,scratch),
                        cancelled=lambda:False,deadline=time.monotonic()+25)
                    self.assertEqual(error,'')
                    self.assertEqual(packet.read_input('source-0.txt'),'Owned original revision one')
                    if mode=='READ_ONLY':
                        with self.assertRaises(PermissionError):packet.write_candidate('candidate.md','DENIED')
                    else:packet.write_candidate('candidate.md','Bounded native host proposal')
                self.assertEqual(packet.receipt['preflight']['input_mutation'],'DENIED')
                self.assertEqual(packet.receipt['preflight']['raw_candidate_write'],'DENIED')
                self.assertEqual(packet.receipt['preflight']['original_directory_read'],'DENIED')


if __name__=='__main__':unittest.main()
