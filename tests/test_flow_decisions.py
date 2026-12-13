"""Owned file/CLI/control/observation chains, with no provider or UI start."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from backend import flow_decisions as decisions
from backend import flow_operator as operator
from backend.flow_store import FlowStore
from backend.flow_tui import FlowService
from backend.platform_support import host_environment
from backend.test_artifact_budget import ArtifactBudget


class FlowDecisionTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.path=self.budget.path/'flow.sqlite'
        self.service=FlowService(self.path,providers={});self.addCleanup(self.service.close)
        self.store=self.service.store
        self.server=operator.FlowOperatorServer(self.budget.path/'endpoint');self.addCleanup(self.server.close)
        config=dict(self.service.config,max_calls=10,retries=1)
        self.run=self.store.create_run('Owned file-bound control fixture',config,{'operator_client':self.server.client_id})
        self.ids=self.store.add_jobs(self.run,[dict(key='left',prompt='Left part'),
            dict(key='right',prompt='Right part',depends_on=['left']),
            dict(key='after',prompt='After both',depends_on=['right'])])
        self.service._selected=self.run
        self.env=host_environment(dict(os.environ));self.env.update(self.server.endpoint_environment())
        self.env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        self.root=Path(__file__).resolve().parents[1]
        self.handler=lambda action,payload,expected:self.service.assistant_command(action,payload,expected,client_id=self.server.client_id)

    def cli(self,*args,expected_exit=0):
        child=subprocess.Popen([sys.executable,'-X','utf8','-B',str(self.root/'gg-flow'),'--timeout','3',*map(str,args)],
            cwd=self.root,env=self.env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                self.server.drain(self.handler)
                try:out,err=child.communicate(timeout=.02);break
                except subprocess.TimeoutExpired:pass
            else:self.fail('Owned CLI command exceeded finite deadline')
            self.assertEqual(child.returncode,expected_exit,err.decode('utf-8','replace')+' '+out.decode('utf-8','replace'))
            self.budget.check_budget()
            return json.loads(out)
        finally:
            if child.poll() is None:child.terminate();child.communicate(timeout=3)

    def proposal(self,action='pause',name='decision.json'):
        path=self.budget.path/name
        result=self.cli('decision-prepare',self.run,action,path)
        self.assertEqual(result['status'],'SAVED_ONLY');self.assertFalse(result['new_control'])
        return path,decisions.read_file(str(path))['document']

    def reopen(self):
        self.service.close()
        self.service=FlowService(self.path,providers={});self.addCleanup(self.service.close)
        self.store=self.service.store;self.service._selected=self.run

    def test_prepare_is_only_saved_data_and_observation_does_not_apply_it(self):
        before=self.store.snapshot(self.run);path,document=self.proposal()
        self.assertEqual(self.store.snapshot(self.run),before)
        output=self.budget.path/'saved-only-observation.json'
        result=self.cli('decision-observe',self.run,path,output)
        self.assertEqual(result['decision_status'],'SAVED_ONLY')
        observed=json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(observed['execution_observation']['run_state'],'READY')
        self.assertEqual(observed['partial_outcomes'],[])
        self.assertEqual(observed['action_authority'],'NONE')
        self.assertEqual(self.store.snapshot(self.run),before)
        self.assertEqual(document['intended_event'],'CONTROL_OBSERVED')

    def test_real_host_public_status_envelope_keeps_decision_document_and_observation(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import QObject,Signal
        from PySide6.QtGui import QGuiApplication
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):flowTuiChanged=Signal(str)
        host=Host();host._flow_operator=self.server
        bridge=FlowUiBridge(host,host.flowTuiChanged.emit,factory=lambda:self.service)
        host._flow_ui_bridge=lambda:bridge
        self.handler=lambda action,payload,expected:ChatSurfaceHost._flow_operator_action(host,action,payload,expected)
        try:
            path,document=self.proposal()
            output=self.budget.path/'host-envelope-observation.json'
            result=self.cli('pause',self.run,'--decision',path,'--observation-output',output)
            self.assertEqual(result['steps'],{'control':'APPLIED','observation':'SAVED'})
            observed=json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(observed['decision_record']['document'],document)
            self.assertEqual(observed['decision_status'],'APPLIED')
            self.assertEqual(observed['runtime_capabilities']['flow_chat_approval'],1)
        finally:
            bridge.close();host.deleteLater();app.processEvents()

    def test_file_binds_real_control_event_and_separate_observed_partial_outcomes(self):
        self.store.control(self.run,'resume')
        left=self.store.claim(self.run,'owned-left')[0]
        self.store.complete(left['id'],left['lease'],dict(ok=True,output={'part':'left','revision':'v1'}))
        right=self.store.claim(self.run,'owned-right')[0]
        path,document=self.proposal()
        output=self.budget.path/'observation.json'
        result=self.cli('pause',self.run,'--decision',path,'--observation-output',output)
        self.assertEqual(result['steps'],{'control':'APPLIED','observation':'SAVED'})
        saved=result['decision_delivery']['decision_record']
        self.assertEqual(saved['file']['sha256'],decisions.read_file(str(path))['file']['sha256'])
        self.assertEqual(saved['document'],document)
        event=next(e for e in self.store.events(self.run,limit=200)['events'] if e['cursor']==saved['control']['event_cursor'])
        self.assertEqual(event['kind'],'CONTROL_OBSERVED');self.assertEqual(event['state'],'PAUSED')
        self.assertEqual(saved['control'],event['control_receipt'])
        observed=json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(observed['decision_status'],'APPLIED')
        self.assertEqual(observed['execution_observation']['counts']['running'],1)
        self.assertEqual(observed['partial_outcomes'][0]['job_id'],left['id'])
        self.assertEqual(observed['observation_consistency'],'SEPARATE_READS')
        self.assertFalse(observed['execution_observation']['execution']['running'])
        self.reopen()
        next_output=self.budget.path/'after-restart.json'
        self.cli('decision-observe',self.run,path,next_output)
        restored=json.loads(next_output.read_text(encoding='utf-8'))
        self.assertEqual(restored['execution_observation']['counts']['running'],1)
        self.assertEqual(self.store.job(right['id'])['state'],'RUNNING')
        self.assertEqual(restored['partial_outcomes'],observed['partial_outcomes'])
        self.assertFalse(restored['new_control'])

    def test_duplicate_delivery_and_late_ack_survive_reopen_without_new_work(self):
        self.store.control(self.run,'resume');left=self.store.claim(self.run,'owned-left')[0]
        self.store.complete(left['id'],left['lease'],dict(ok=True,output={'part':'left'}))
        right=self.store.claim(self.run,'owned-right')[0]
        path,document=self.proposal('cancel')
        original=self.cli('cancel',self.run,'--decision',path)['decision_delivery']['decision_record']
        self.assertFalse(self.store.complete(right['id'],right['lease'],dict(ok=True,output='late')))
        self.reopen()
        first=self.cli('cancel',self.run,'--decision',path)['decision_delivery']
        second=self.cli('cancel',self.run,'--decision',path)['decision_delivery']
        self.assertEqual(first['status'],'DUPLICATE');self.assertFalse(first['new_control'])
        self.assertEqual(first['decision_record'],original);self.assertEqual(second['decision_record'],original)
        self.assertEqual(first['filters_ran'],['DECISION_SCHEMA','FILE_CONTENT','EXACT_RUN','DELIVERY_ID'])
        self.assertFalse(self.store.complete(right['id'],right['lease'],dict(ok=True,output='late-again')))
        events=self.store.events(self.run,limit=200)['events']
        self.assertEqual(sum(e['kind']=='CONTROL_DECISION_DUPLICATE' for e in events),1)
        self.assertEqual(sum(e['kind']=='COMPLETE_REJECTED' and e['job_id']==right['id'] for e in events),1)
        self.assertEqual(self.store.snapshot(self.run)['counts']['total'],3)
        self.assertEqual(self.store.job(left['id'])['result']['output'],{'part':'left'})
        self.assertEqual(self.store.job(right['id'])['state'],'CANCELLED')

    def test_second_step_write_failure_retains_first_outcome_and_retries_only_observation(self):
        path,document=self.proposal();blocked=self.budget.path/'existing.json';blocked.write_text('USER SENTINEL',encoding='utf-8')
        partial=self.cli('pause',self.run,'--decision',path,'--observation-output',blocked,expected_exit=2)
        self.assertEqual(partial['status'],'PARTIAL')
        self.assertEqual(partial['steps'],{'control':'APPLIED','observation':'FAILED_OR_UNCONFIRMED'})
        self.assertFalse(partial['automatic_replay'])
        self.assertEqual(blocked.read_text(encoding='utf-8'),'USER SENTINEL')
        control=partial['decision_delivery']['decision_record']['control']
        self.reopen();output=self.budget.path/'recovered-observation.json'
        recovered=self.cli('decision-observe',self.run,path,output)
        self.assertEqual(recovered['status'],'OBSERVATION_SAVED')
        self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['decision_record']['control'],control)
        self.assertEqual(self.store.run(self.run)['state'],'PAUSED')
        self.assertEqual(sum(e['kind']=='CONTROL_OBSERVED' for e in self.store.events(self.run,limit=200)['events']),1)

    def test_changed_target_and_tampered_file_are_rejected_without_control(self):
        path,document=self.proposal()
        self.store.bind_scope(self.run,{'operator_client':self.server.client_id,'fixture':'changed-target'})
        result=self.cli('pause',self.run,'--decision',path)['decision_delivery']
        self.assertEqual(result['status'],'STALE');self.assertFalse(result['new_control'])
        self.assertEqual(result['filters_ran'],['DECISION_SCHEMA','FILE_CONTENT','EXACT_RUN','DELIVERY_ID','CURRENT_TARGET'])
        self.assertEqual(self.store.run(self.run)['state'],'READY')
        self.reopen()
        self.assertEqual(self.cli('pause',self.run,'--decision',path)['decision_delivery']['decision_record']['decision_status'],'STALE')
        poison=dict(document,action_authority='ALL');path.write_text(json.dumps(poison),encoding='utf-8')
        self.cli('pause',self.run,'--decision',path,expected_exit=2)
        self.assertEqual(self.store.run(self.run)['state'],'READY')
        self.assertFalse(any(e['kind']=='CONTROL_OBSERVED' for e in self.store.events(self.run,limit=200)['events']))

    def test_decision_file_cannot_resume_or_start_model_work(self):
        path,document=self.proposal()
        self.cli('resume',self.run,'--decision',path,expected_exit=2)
        with self.assertRaises(operator.FlowOperatorError):
            operator._payload('resume',dict(run_id=self.run,decision_file=str(path)))
        poisoned=dict(document,action='resume');poisoned.pop('decision_id')
        import hashlib
        poisoned['decision_id']=hashlib.sha256(decisions.encoded(poisoned)).hexdigest()
        path.write_text(json.dumps(poisoned),encoding='utf-8')
        self.cli('pause',self.run,'--decision',path,expected_exit=2)
        view=self.service.status()
        self.assertEqual(view['run']['state'],'READY');self.assertEqual(view['run']['calls'],0)
        self.assertFalse(view['execution']['running'])
        self.assertTrue(all(job['attempts']==0 for job in self.store.snapshot(self.run)['jobs']))

    def test_two_connections_admit_the_same_delivery_once(self):
        path,document=self.proposal();barrier=threading.Barrier(2);results=[];errors=[]
        def worker():
            store=FlowStore(self.path)
            try:barrier.wait(timeout=3);results.append(store.control(self.run,'pause',decision_file=str(path))['decision_delivery'])
            except BaseException as error:errors.append(type(error).__name__)
            finally:store.close()
        threads=[threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=5)
        self.assertFalse(any(t.is_alive() for t in threads));self.assertEqual(errors,[])
        self.assertEqual(sorted(x['status'] for x in results),['APPLIED','DUPLICATE'])
        events=self.store.events(self.run,limit=200)['events']
        self.assertEqual(sum(e['kind']=='CONTROL_OBSERVED' for e in events),1)
        self.assertEqual(self.store.snapshot(self.run)['counts']['total'],3)

    def test_control_and_file_binding_rollback_together_then_valid_retry_applies_once(self):
        path,document=self.proposal('cancel');before=self.store.snapshot(self.run)
        self.store.db.execute("CREATE TRIGGER own_decision_fault BEFORE INSERT ON flow_control_decisions BEGIN SELECT RAISE(ABORT,'owned decision fault'); END")
        try:
            with self.assertRaises(sqlite3.IntegrityError):self.store.control(self.run,'cancel',decision_file=str(path))
        finally:self.store.db.execute('DROP TRIGGER own_decision_fault')
        self.assertEqual(self.store.snapshot(self.run),before)
        self.assertIsNone(self.store.latest_control(self.run))
        self.assertIsNone(decisions.record(self.store,self.run,document['decision_id']))
        self.assertEqual(self.cli('cancel',self.run,'--decision',path)['decision_delivery']['status'],'APPLIED')

    def test_normal_cli_event_export_preserves_control_receipt_and_rejects_forged_binding(self):
        path,document=self.proposal();self.cli('pause',self.run,'--decision',path)
        output=self.budget.path/'events.jsonl';result=self.cli('export-events',self.run,output)
        self.assertEqual(result['status'],'EXPORTED')
        rows=[json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
        event=next(row for row in rows if row.get('kind')=='CONTROL_OBSERVED')
        self.assertEqual(event['control_receipt']['observed']['state'],'PAUSED')
        from backend.flow_history_export import _event,_ExportFailure
        raw={k:v for k,v in event.items() if k!='record'}
        forged=dict(raw,control_receipt=dict(raw['control_receipt'],event_cursor=raw['cursor']+1))
        with self.assertRaises(_ExportFailure):_event(forged,self.run,'',0,raw['cursor']+1)


if __name__=='__main__':unittest.main()
