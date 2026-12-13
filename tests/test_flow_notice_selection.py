"""Regressions for real FLOW service run-selection status ownership."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest

from backend.flow_tui import FlowService
from backend.test_artifact_budget import ArtifactBudget

ROLES={r:dict(provider='fixture',model='synthetic') for r in ('planner','worker','reviewer','integrator')}

class NoModel:
    def __init__(self): self.calls=0
    def describe(self): return []
    def execute(self,*a,**k):
        self.calls+=1
        raise AssertionError('NO_MODEL_ALLOWED')

class FlowNoticeSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.resources=ExitStack()
        self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-flow-notice-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.motor=NoModel()
        self.service=FlowService(self.budget.path/'owned.sqlite',providers=self.motor,authorization=lambda scope:None)
        self.addCleanup(self.service.close)
    def tearDown(self):
        self.assertEqual(self.motor.calls,0)
        self.budget.check_budget()
    def run_data(self,label,paused=False):
        cfg=dict(max_inflight=1,max_calls=4,deadline_s=60,timeout_s=2,retries=0,
                 roles=ROLES,pipeline=False,workspace=str(self.budget.path))
        rid=self.service.store.create_run(label,cfg,{})
        self.service.store.add_jobs(rid,[dict(key='only',role='worker',provider='fixture',model='synthetic',prompt='Data only; never execute',depends_on=[])])
        if paused: self.service.store.control(rid,'pause')
        return rid
    def assert_no_stale_stop(self,value,run,label):
        self.assertEqual(value['run']['id'],run)
        self.assertEqual(value['ask'],label)
        self.assertEqual(value['notice'],'')
        self.assertEqual(value['transcript'],[dict(role='YOU',kind='REQUEST',text=label)])
        self.assertEqual(value['counts']['cancelled'],0)
        self.assertEqual(value['counts']['total'],1)
    def test_cancel_then_select_other_paused_or_ready_has_no_previous_notice(self):
        cancelled=self.run_data('cancelled owned data')
        self.service.select_run(cancelled)
        stopped=self.service.stop()
        self.assertEqual(stopped['run']['state'],'CANCELLED')
        self.assertIn('Avbruten',stopped['notice'])
        for paused in (True,False):
            with self.subTest(paused=paused):
                other=self.run_data('selected owned data',paused=paused)
                self.service.select_run(cancelled)
                before=self.service.store.snapshot(other)
                selected=self.service.select_run(other)
                self.assertEqual(selected['run']['state'],'PAUSED' if paused else 'READY')
                self.assert_no_stale_stop(selected,other,'selected owned data')
                self.assertEqual(self.service.store.snapshot(other),before)
    def test_successful_change_clears_plan_notice_but_same_and_unknown_preserve_it(self):
        first=self.run_data('first owned data')
        other=self.run_data('second owned data')
        self.service.select_run(first)
        self.service.add_jobs([dict(key='second',role='worker',provider='codex',model='synthetic',prompt='Never execute',depends_on=[])])
        notice=self.service.status()['notice']
        self.assertTrue(notice)
        self.assertEqual(self.service.select_run(first)['notice'],notice)
        with self.assertRaisesRegex(ValueError,'FLOW_RUN_UNKNOWN'):
            self.service.select_run('owned-missing-run')
        self.assertEqual(self.service.status()['run']['id'],first)
        self.assertEqual(self.service.status()['notice'],notice)
        self.assert_no_stale_stop(self.service.select_run(other),other,'second owned data')
    def test_refused_active_switch_preserves_selected_notice_and_state(self):
        active=self.run_data('active data only')
        other=self.run_data('other data only',paused=True)
        self.service.select_run(active)
        self.service.add_jobs([dict(key='second',role='worker',provider='codex',model='synthetic',prompt='Never execute',depends_on=[])])
        self.service.store.control(active,'resume')
        job=self.service.store.claim(active,'data-setup',1,30)[0]
        before=self.service.status()
        with self.assertRaisesRegex(ValueError,'FLOW_PAUSE_CURRENT_RUN_FIRST'):
            self.service.select_run(other)
        after=self.service.status()
        for k in ('run','notice','transcript','counts','continuation'):
            self.assertEqual(after[k],before[k],k)
        self.assertEqual(after['run']['id'],active)
        self.service.store.control(active,'cancel')
    def test_real_qt_bridge_replaces_cancelled_transcript_on_history_select(self):
        from backend.flow_ui_bridge import FlowUiBridge
        from PySide6.QtCore import QObject
        first=self.run_data('first Qt owned data',paused=True)
        other=self.run_data('second Qt owned data',paused=True)
        parent=QObject()
        self.qt_parent=parent
        published=[]
        bridge=FlowUiBridge(parent,published.append,factory=lambda:self.service)
        self.addCleanup(bridge.close)
        json.loads(bridge.request('select_run',first))
        stopped=json.loads(bridge.request('stop'))
        self.assertIn('Avbruten',stopped['notice'])
        selected=json.loads(bridge.request('select_run',other))
        self.assert_no_stale_stop(selected,other,'second Qt owned data')
        self.assertEqual(selected['run']['state'],'PAUSED')
        self.assertNotIn('Avbruten',published[-1])
        again=json.loads(bridge.request('select_run',first))
        self.assertEqual(again['run']['state'],'CANCELLED')
        self.assertIn('Avbruten',again['notice'])
        self.assertIn('Avbruten',again['transcript'][-1]['text'])

if __name__=='__main__': unittest.main()

