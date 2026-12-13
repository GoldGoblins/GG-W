"""Owned FLOW stop/status consistency, races and real CLI/Qt facade checks."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend.flow_runtime import FlowRuntime
from backend.flow_store import FlowStore
from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
ROLES={role:dict(provider='fixture',model='synthetic') for role in ('planner','worker','reviewer','integrator')}


class Motor:
    def __init__(self, blocked=False):
        self.blocked=blocked
        self.started=threading.Event()
        self.release=threading.Event()
        self.cancel_seen=threading.Event()
        self.calls=[]
    def describe(self):
        return [dict(id='fixture',available=True)]
    def execute(self,job,cancelled):
        self.calls.append(job['id'])
        self.started.set()
        if self.blocked:
            end=time.monotonic()+3
            while not self.release.wait(.005):
                if cancelled():
                    self.cancel_seen.set()
                if time.monotonic()>=end:
                    raise AssertionError('OWNED_BARRIER_DEADLINE')
        return dict(ok=True,output=dict(summary='synthetic owned result'),usage={})


class FlowStopConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.resources=ExitStack()
        self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-flow-stop-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.resources.enter_context(patch.dict(os.environ,{
            'GG_DESKTOP_STATE_ROOT':str(self.budget.path/'state'),
            'GG_DESKTOP_DATA_ROOT':str(self.budget.path/'data'),
            'GG_DATA_HOME':str(self.budget.path/'datahome'),
            'GG_USER_HOME':str(self.budget.path/'home'),
            'GG_USER_CODEX_HOME':str(self.budget.path/'codex'),
            'GG_RUNTIME_DIR':str(self.budget.path/'runtime'),
            'TEMP':str(self.budget.path),'TMP':str(self.budget.path),
            'PYTHONDONTWRITEBYTECODE':'1'}))
        self.store=FlowStore(self.budget.path/'flow.sqlite')
        self.addCleanup(self.store.close)
        self.authorized=True
    def tearDown(self):
        self.budget.check_budget()
    def run_jobs(self,n=1,*,store=None,scope=None,**config):
        store=store or self.store
        cfg=dict(max_inflight=1,max_calls=20,deadline_s=30,timeout_s=2,retries=0,
                 roles=ROLES,pipeline=False,workspace=str(PROJECT))
        cfg.update(config)
        run=store.create_run('Owned synthetic stop task',cfg,scope or {})
        store.add_jobs(run,[dict(key='job-'+str(i),role='worker',provider='fixture',model='synthetic',
                                 prompt='Return synthetic data only',depends_on=[]) for i in range(n)])
        return run
    def runtime(self,motor):
        runtime=FlowRuntime(self.store,{'fixture':motor},lambda run:self.authorized,
                            capacity_probe=lambda path,active,configured:(configured,'SYNTHETIC_CAPACITY'))
        self.addCleanup(runtime.close)
        self.addCleanup(motor.release.set)
        return runtime
    def wait(self,predicate,timeout=5):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            result=predicate()
            if result:return result
            self.app.processEvents()
            time.sleep(.005)
        self.fail('OWNED_FLOW_CONDITION_TIMEOUT')
    def settled(self,runtime,run):
        self.wait(lambda:not runtime.status(run)['execution']['running'])
        return runtime.status(run)
    def complete_in_store(self,run):
        self.store.control(run,'resume')
        jobs=self.store.claim(run,'synthetic-owned-completer',1,30)
        self.assertEqual(len(jobs),1)
        self.assertTrue(self.store.complete(jobs[0]['id'],jobs[0]['lease'],dict(ok=True,output=dict(summary='stored result'))))

    def test_cancel_completed_is_idempotent_and_preserves_original_result(self):
        run=self.run_jobs()
        runtime=self.runtime(Motor())
        runtime.start(run)
        self.wait(lambda:self.store.run(run)['state']=='COMPLETED')
        self.settled(runtime,run)
        old=self.store.snapshot(run)
        reason=runtime._reason
        for _ in range(2):
            observed=runtime.cancel(run)
            self.assertEqual(observed['run'],old['run'])
            self.assertEqual(observed['result'],old['result'])
            self.assertEqual(observed['jobs'][0]['result'],old['jobs'][0]['result'])
            self.assertEqual(observed['execution']['capacity_reason'],'COMPLETED')
            self.assertEqual(observed['continuation']['next_action'],'NONE')
            self.assertFalse(observed['continuation']['resume_eligible'])
            self.assertEqual(runtime._reason,reason)

    def test_inactive_cancel_pause_and_terminal_resume_never_stop_active_other_run(self):
        completed=self.run_jobs();self.complete_in_store(completed)
        other=self.run_jobs();active=self.run_jobs()
        motor=Motor(True);runtime=self.runtime(motor)
        runtime.start(active);self.assertTrue(motor.started.wait(2))
        before=runtime.status(active)['execution'];reason=runtime._reason
        runtime.cancel(other)
        runtime.pause(other)
        runtime.cancel(completed)
        terminal=runtime.resume(completed)
        self.assertEqual(terminal['run']['state'],'COMPLETED')
        self.assertFalse(runtime._stop.is_set())
        self.assertEqual(runtime._run_id,active)
        self.assertEqual(runtime._reason,reason)
        after=runtime.status(active)['execution']
        for key in ('desired_inflight','actual_inflight','peak_inflight','capacity_reason','running'):
            self.assertEqual(after[key],before[key],key)
        foreign=runtime.status(other)
        self.assertEqual(foreign['run']['state'],'CANCELLED')
        self.assertFalse(foreign['execution']['running'])
        self.assertEqual(foreign['execution']['actual_inflight'],0)
        self.assertEqual(foreign['execution']['capacity_reason'],'USER_STOP')
        motor.release.set()
        self.wait(lambda:self.store.run(active)['state']=='COMPLETED')

    def test_cancel_before_late_provider_reply_fences_generation_and_result(self):
        run=self.run_jobs();motor=Motor(True);runtime=self.runtime(motor)
        runtime.start(run);self.assertTrue(motor.started.wait(2))
        generation=self.store.run(run)['generation']
        stopped=runtime.cancel(run)
        self.assertEqual(stopped['run']['state'],'CANCELLED')
        self.assertEqual(stopped['run']['reason'],'USER_STOP')
        self.assertEqual(stopped['run']['generation'],generation+1)
        self.assertTrue(motor.cancel_seen.wait(2))
        motor.release.set()
        after=self.settled(runtime,run)
        self.assertEqual(after['counts']['completed'],0)
        self.assertEqual(after['counts']['cancelled'],1)
        self.assertEqual(after['result'],{})
        self.assertFalse(after['continuation']['resume_eligible'])
        self.assertEqual(runtime.cancel(run)['run'],after['run'])

    def test_real_cancel_completion_races_have_one_durable_terminal_outcome(self):
        outcomes=[]
        for _ in range(4):
            run=self.run_jobs();motor=Motor(True);runtime=self.runtime(motor)
            runtime.start(run);self.assertTrue(motor.started.wait(2))
            gate=threading.Barrier(2);errors=[]
            def cancel():
                try:
                    gate.wait(timeout=2)
                    runtime.cancel(run)
                except BaseException as error:errors.append(type(error).__name__)
            stopper=threading.Thread(target=cancel)
            stopper.start()
            gate.wait(timeout=2);motor.release.set()
            stopper.join(timeout=3)
            self.assertFalse(stopper.is_alive());self.assertEqual(errors,[])
            final=self.settled(runtime,run);state=final['run']['state'];outcomes.append(state)
            self.assertIn(state,{'COMPLETED','CANCELLED'})
            self.assertEqual(final['counts']['completed'],1 if state=='COMPLETED' else 0)
            self.assertEqual(final['counts']['cancelled'],1 if state=='CANCELLED' else 0)
            self.assertEqual(final['continuation']['next_action'],'NONE')
            if state=='COMPLETED':self.assertEqual(final['execution']['capacity_reason'],'COMPLETED')
            runtime.close()
        self.assertEqual(len(outcomes),4)

    def test_paused_resume_requires_current_authorization_and_preserves_drain(self):
        run=self.run_jobs(2);motor=Motor(True);runtime=self.runtime(motor)
        runtime.start(run);self.assertTrue(motor.started.wait(2))
        paused=runtime.pause(run)
        self.assertEqual(paused['run']['state'],'PAUSED')
        self.assertEqual(paused['run']['reason'],'USER_PAUSE')
        self.assertTrue(paused['continuation']['requires_current_approval'])
        motor.release.set();self.settled(runtime,run)
        self.assertEqual(len(motor.calls),1)
        self.authorized=False
        refused=runtime.resume(run)
        self.assertEqual(refused['run']['state'],'PAUSED')
        self.assertEqual(refused['continuation']['next_action'],'REQUEST_APPROVAL')
        self.assertFalse(refused['continuation']['resume_eligible'])
        self.assertEqual(len(motor.calls),1)
        self.authorized=True;runtime.resume(run)
        self.wait(lambda:self.store.run(run)['state']=='COMPLETED')
        self.assertEqual(self.settled(runtime,run)['counts']['completed'],2)

    def test_paused_last_job_settles_to_terminal_without_pause_projection(self):
        for expected in ('COMPLETED','FAILED'):
            with self.subTest(expected=expected):
                class OutcomeMotor(Motor):
                    def execute(self,job,cancelled):
                        value=super().execute(job,cancelled)
                        return value if expected=='COMPLETED' else dict(ok=False,error='OWNED_SYNTHETIC_FAILURE',retryable=False)
                run=self.run_jobs();motor=OutcomeMotor(True);runtime=self.runtime(motor)
                runtime.start(run);self.assertTrue(motor.started.wait(2))
                paused=runtime.pause(run)
                self.assertEqual(paused['run']['reason'],'USER_PAUSE')
                motor.release.set()
                self.wait(lambda:self.store.run(run)['state']==expected)
                terminal=self.settled(runtime,run)
                self.assertEqual(terminal['run']['reason'],'USER_PAUSE')
                self.assertEqual(terminal['execution']['capacity_reason'],expected)
                self.assertEqual(terminal['continuation']['reason'],expected)
                self.assertEqual(terminal['continuation']['next_action'],'NONE')
                self.assertFalse(terminal['continuation']['resume_eligible'])
                self.assertEqual(runtime.cancel(run)['run'],terminal['run'])
                runtime.close()

    def test_call_budget_and_deadline_require_review_instead_of_transient_resume(self):
        run=self.run_jobs(2,max_calls=1);motor=Motor();runtime=self.runtime(motor)
        runtime.start(run)
        self.wait(lambda:self.store.run(run)['state']=='PAUSED')
        self.settled(runtime,run)
        before=self.store.run(run)
        status=runtime.resume(run)
        self.assertEqual(status['run'],before)
        self.assertEqual(status['continuation']['next_action'],'REVIEW_BUDGET')
        self.assertTrue(status['continuation']['requires_budget_review'])
        self.assertFalse(status['continuation']['resume_eligible'])
        self.assertEqual(len(motor.calls),1)
        expired=self.run_jobs()
        self.store.control(expired,'pause')
        self.store._tx(lambda:self.store.db.execute('UPDATE runs SET expires=? WHERE id=?',(time.time()-1,expired)))
        frozen=self.store.run(expired)
        observed=runtime.resume(expired)
        self.assertEqual(observed['run'],frozen)
        self.assertEqual(observed['continuation']['reason'],'DEADLINE')

    def test_parent_call_and_time_budgets_are_not_extended_by_resume(self):
        binding=dict(task_id='synthetic-parent',target_object_id='synthetic-target',target_source_revision='a'*64)
        cfg=dict(max_inflight=1,max_calls=1,deadline_s=30,timeout_s=2,retries=0)
        self.store.register_parent('parent',binding,{},cfg,time.time()+30)
        run=self.run_jobs(scope=dict(mode='PARENT_TASK',parent_id='parent'))
        self.store.control(run,'pause')
        self.store._tx(lambda:self.store.db.execute("UPDATE parents SET calls=1 WHERE id='parent'"))
        runtime=self.runtime(Motor())
        status=runtime.resume(run)
        self.assertEqual(status['run']['state'],'PAUSED')
        self.assertEqual(status['continuation']['reason'],'PARENT_CALL_BUDGET')
        self.assertEqual(status['continuation']['next_action'],'REVIEW_BUDGET')
        self.store._tx(lambda:self.store.db.execute("UPDATE parents SET calls=0,expires=? WHERE id='parent'",(time.time()-1,)))
        self.assertEqual(runtime.resume(run)['continuation']['reason'],'PARENT_DEADLINE')

    def test_terminal_projection_survives_fresh_runtime_and_store_reopen(self):
        run=self.run_jobs();runtime=self.runtime(Motor())
        runtime.cancel(run);first=runtime.status(run)
        runtime.close();self.store.close()
        self.store=FlowStore(self.budget.path/'flow.sqlite')
        self.addCleanup(self.store.close)
        fresh=self.runtime(Motor());restored=fresh.status(run)
        for key in ('state','reason','generation'):
            self.assertEqual(restored['run'][key],first['run'][key])
        self.assertEqual(restored['continuation'],first['continuation'])
        self.assertEqual(restored['execution']['capacity_reason'],'USER_STOP')
        self.assertFalse(restored['execution']['running'])

    def test_real_cli_operator_and_qt_workspace_stop_share_completed_state(self):
        from backend import flow_operator as op
        from backend.flow_tui import FlowService
        from backend.flow_ui_bridge import FlowUiBridge
        from PySide6.QtCore import QObject
        server=op.FlowOperatorServer(self.budget.path/'endpoint')
        self.addCleanup(server.close)
        service=FlowService(self.budget.path/'service.sqlite',providers=Motor(),authorization=lambda scope:None)
        self.addCleanup(service.close)
        run=self.run_jobs(store=service.store,scope=dict(operator_client=server.client_id))
        service.store.control(run,'resume')
        job=service.store.claim(run,'synthetic-finished',1,30)[0]
        self.assertTrue(service.store.complete(job['id'],job['lease'],dict(ok=True,output=dict(summary='same stored result'))))
        service._selected=run
        parent=QObject()
        self.qt_parent=parent
        bridge=FlowUiBridge(parent,lambda raw:None,factory=lambda:service)
        self.addCleanup(bridge.close)
        workspace=json.loads(bridge.request('stop'))
        self.assertEqual(workspace['run']['state'],'COMPLETED')
        self.assertIn('Klar',workspace['notice'])
        self.assertNotIn('Stoppad',workspace['notice'])
        env=dict(os.environ);env.update(server.endpoint_environment())
        process=subprocess.Popen([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-flow'),'--timeout','3','cancel',run],
                                 cwd=PROJECT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            end=time.monotonic()+5
            while process.poll() is None and time.monotonic()<end:
                server.drain(lambda action,payload,expected:service.assistant_command(action,payload,expected,client_id=server.client_id))
                self.app.processEvents();time.sleep(.005)
            out,err=process.communicate(timeout=1)
            self.assertEqual(process.returncode,0,err[-500:])
        finally:
            if process.poll() is None:process.kill();process.communicate(timeout=2)
        cli=json.loads(out)
        for key in ('state','reason','generation'):
            self.assertEqual(cli['run'][key],workspace['run'][key])
        self.assertEqual(cli['continuation'],workspace['continuation'])
        self.assertEqual(cli['execution']['capacity_reason'],'COMPLETED')
        self.assertEqual(cli['notice'],workspace['notice'])

    def test_facade_paused_budget_notice_and_terminal_resume_are_truthful(self):
        from backend.flow_tui import FlowService
        service=FlowService(self.budget.path/'facade.sqlite',providers=Motor(),authorization=lambda scope:None)
        self.addCleanup(service.close)
        run=self.run_jobs(store=service.store)
        service._selected=run
        service.store.control(run,'cancel')
        old=service.store.run(run)
        result=service.resume()
        self.assertEqual(result['run']['state'],'CANCELLED')
        self.assertEqual(result['run'],{k:v for k,v in old.items() if k not in ('scope','parent_id')})
        self.assertIn('Avbruten',result['notice'])
        paused=self.run_jobs(store=service.store)
        service.store.control(paused,'pause')
        service.store._tx(lambda:service.store.db.execute('UPDATE runs SET calls=? WHERE id=?',(service.store.run(paused)['config']['max_calls'],paused)))
        service._selected=paused
        result=service.resume()
        self.assertEqual(result['run']['state'],'PAUSED')
        self.assertIn('granskning',result['notice'])


if __name__=='__main__':
    unittest.main()
