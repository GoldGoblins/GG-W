"""Task binding, public state and durable FLOW facade integration."""
import ast
import json
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from backend.flow_tui import FlowService, ENGINE
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]


class Motor:
    def __init__(self):
        self.calls = []

    def describe(self):
        return [dict(id='codex', available=True)]

    def execute(self, job, cancelled):
        self.calls.append(job['role'])
        if job['role'] == 'planner':
            output = dict(summary='plan', jobs=[dict(key='one', prompt='inspect')])
        else:
            output = dict(summary='result', verdict='APPROVE' if job['role'] == 'reviewer' else 'COMPLETE', findings=[], artifacts=[])
        return dict(ok=True, output=output, usage={})


class FlowFacadeTests(unittest.TestCase):
    def setUp(self):
        # The motor is synthetic; admission-pressure behavior belongs to the
        # dedicated runtime tests, not the machine's current desktop load.
        capacity=patch('backend.flow_runtime.resource_capacity',
                       side_effect=lambda path,active,configured:(min(2,configured),'SYNTHETIC_MOTOR'))
        capacity.start()
        self.addCleanup(capacity.stop)
        self.temp = tempfile.TemporaryDirectory(prefix='gg-flow-service-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.motor, self.token = Motor(), None
        self.service = FlowService(self.budget.path / 'flow.sqlite', providers=self.motor,
                                   authorization=lambda _: self.token)
        self.addCleanup(self.service.close)

    def bind(self, run_id):
        target = self.service.approval_request(run_id)['context']
        record = dict(status='APPROVED', task_id='test-task',
            target_object_id=target['object_id'], target_source_revision=target['sha256'])
        with patch('backend.live_mandate_store.validate_record', return_value=record):
            self.service.bind_approval(run_id, record)
        self.token = dict(record)

    def test_exact_approval_then_real_pipeline_coordinator(self):
        status = self.service.submit('Inspect the approved task')
        run = status['run']['id']
        self.assertEqual(status['run']['state'], 'PAUSED')
        self.assertTrue(status['approval_required'])
        self.assertEqual(self.motor.calls, [])
        # An unrelated active approved task cannot start this saved queue.
        self.token = dict(task_id='unrelated', target_object_id='other', target_source_revision='x')
        self.service.start()
        self.assertEqual(self.motor.calls, [])
        self.bind(run)
        self.service.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status = self.service.status()
            if status['run']['state'] in ('COMPLETED', 'FAILED'):
                break
            time.sleep(.03)
        self.assertEqual(status['run']['state'], 'COMPLETED', status)
        self.assertEqual(self.motor.calls, ['planner', 'worker', 'reviewer', 'integrator'])
        self.assertEqual(status['result']['output']['summary'], 'result')
        public = json.dumps(status)
        for private in ('target_source_revision', 'task_id', 'lease', 'binding', 'spec'):
            self.assertNotIn('"' + private + '"', public)

    def test_append_invalidates_approval_and_no_total_agent_config(self):
        self.service.configure(dict(max_inflight=64, max_calls=20000))
        status = self.service.import_plan(dict(request='many', jobs=[dict(key='a', prompt='a')]))
        run = status['run']['id']
        self.bind(run)
        captured = self.service.store.run(run)
        self.assertFalse(self.service.status()['approval_required'])
        self.service.add_jobs([dict(key='b', prompt='b', depends_on=['a'])])
        self.assertFalse(self.service._allowed(captured))
        self.assertTrue(self.service.status()['approval_required'])
        self.service.start()
        self.assertEqual(self.motor.calls, [])
        self.assertEqual(self.service.status()['limits']['max_calls'], 20000)
        with self.assertRaises(ValueError):
            self.service.configure(dict(max_agents=10000))

    def test_bulk_import_10001_and_manual_plan_gets_review_and_final_result(self):
        count = 10001
        self.service.configure(dict(max_calls=20000))
        status = self.service.import_plan(dict(request='large manual task', jobs=[
            dict(key=str(i), prompt='inspect', depends_on=[str(i-1)] if i else [])
            for i in reversed(range(count))]))
        self.assertEqual(status['counts']['total'], count)
        self.service.start()
        status = self.service.status()
        self.assertEqual(self.motor.calls, [])
        self.assertEqual(status['run']['state'], 'PAUSED')
        self.assertGreater(status['counts']['total'], count)
        with self.service.store._lock:
            reviewed = self.service.store.db.execute("SELECT COUNT(*) FROM dependencies d JOIN jobs j ON j.id=d.dependency_id WHERE j.run_id=? AND j.role='worker'", (status['run']['id'],)).fetchone()[0]
        self.assertEqual(reviewed, count + count - 1)  # tree edges plus the worker chain
        with self.assertRaisesRegex(ValueError, 'ALREADY_STARTED'):
            self.service.add_jobs([dict(key='late', prompt='late')])
        self.assertLess(len(json.dumps(status)), 120000)
        self.budget.check_budget()

    def test_wrong_target_cannot_bind_and_other_run_detail_is_rejected(self):
        status = self.service.submit('one')
        first = status['run']['id']
        first_job = status['jobs'][0]['id']
        second = self.service.submit('two')['run']['id']
        target = self.service.approval_request(first)['context']
        record = dict(status='APPROVED', task_id='test', target_object_id=target['object_id'], target_source_revision=target['sha256'])
        with patch('backend.live_mandate_store.validate_record', return_value=record):
            with self.assertRaisesRegex(ValueError, 'TARGET_CHANGED'):
                self.service.bind_approval(second, record)
        with self.assertRaisesRegex(ValueError, 'UNKNOWN'):
            self.service.detail(first_job)

    def test_rebudget_keeps_completed_results_and_requires_fresh_target_approval(self):
        self.service.configure(dict(max_calls=1, max_inflight=1))
        self.service.submit('A bounded task')
        run = self.service.status()['run']['id']
        self.bind(run)
        old_target = self.service.approval_request(run)['context']['sha256']
        self.service.start()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status = self.service.status()
            if status['run']['state'] == 'PAUSED' and not status['execution']['running']:
                break
            time.sleep(.02)
        self.assertEqual(status['execution']['capacity_reason'], 'CALL_BUDGET')
        self.assertEqual(status['counts']['completed'], 1)
        status = self.service.rebudget(dict(max_calls=20, deadline_s=60))
        self.assertTrue(status['approval_required'])
        self.assertEqual(status['run']['state'], 'PAUSED')
        self.assertEqual(status['counts']['completed'], 1)
        self.assertNotEqual(old_target, self.service.approval_request(run)['context']['sha256'])
        self.assertEqual(self.motor.calls, ['planner'])
        self.bind(run)
        self.service.start()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status = self.service.status()
            if status['run']['state'] == 'COMPLETED':
                break
            time.sleep(.02)
        self.assertEqual(status['run']['state'], 'COMPLETED')
        self.assertEqual(self.motor.calls, ['planner', 'worker', 'reviewer', 'integrator'])

    def test_failed_grant_closure_is_durable_and_retried(self):
        self.service.submit('one bounded task')
        run = self.service.status()['run']['id']
        self.bind(run)
        old = self.service.store.run(run)
        old['scope']['receipt'] = dict(request_capture_sha256='a' * 64, approval_scope_revision='b' * 64)
        self.service.store.bind_scope(run, old['scope'])
        record = dict(old['scope']['binding'], status='APPROVED')
        class Mandates:
            def __init__(self, root):
                pass
            def get(self, capture):
                return record
        with patch('backend.live_mandate_store.MandateStore', Mandates), \
             patch('backend.live_mandate_store.consume', side_effect=OSError('fixture')):
            self.service.rebudget(dict(max_calls=200))
            self.assertTrue(self.service.store.cleanup_pending('a' * 64))
        with patch('backend.live_mandate_store.MandateStore', Mandates), \
             patch('backend.live_mandate_store.consume') as consume:
            self.service.status()
            self.assertFalse(self.service.store.cleanup_pending('a' * 64))
            consume.assert_called_once()
        self.assertEqual(self.motor.calls, [])

    def test_native_chat_approval_binds_real_private_gate_and_closes_it(self):
        """Actual approval/store/service code; synthetic human and model fixtures."""
        from backend import live_mandate_store, task_scoped_action_grant
        import copy
        import hashlib
        self.service._authorization = None
        run = self.service.submit('Synthetic integration task')['run']['id']
        target = self.service.approval_request(run)['context']
        mandates = live_mandate_store.MandateStore(self.budget.path / 'mandates')
        mandates.initialize()
        capture, revision = 'c' * 64, 'd' * 64
        intent = dict(capability_human_id='flow.readonly', target_object_id=target['object_id'],
                      target_source_revision=target['sha256'], binding_sha256='b' * 64,
                      effect_class='FLOW_MODEL_READONLY')
        request = dict(origin_id='fixture', task_id='fixture-task',
                       approval_scope=dict(ready_core=dict(risk_class='YELLOW')))
        pending = dict(pending_id='fixture-pending', request_capture_sha256=capture,
            approval_scope_revision=revision, action_intent=intent,
            mandate_result=dict(task_id='fixture-task', mandate_requirement='EXPLICIT_REQUIRED',
                                approval_request=request), flow_operation=run)
        live_mandate_store.put_pending(mandates, pending)
        source = (PROJECT / 'main.py').read_text(encoding='utf-8')
        method = next(n for n in ast.walk(ast.parse(source))
                      if isinstance(n, ast.FunctionDef) and n.name == '_approve_chat_native_mandate')
        namespace = dict(copy=copy, Path=Path, live_mandate_store=live_mandate_store,
            task_scoped_action_grant=task_scoped_action_grant,
            _chat_mandate_sha=lambda v: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest(),
            action_task_continuity=SimpleNamespace(record_action_dispatch=lambda *args: None))
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(PROJECT / 'main.py'), 'exec'), namespace)
        host = SimpleNamespace(resume_flow_operation=lambda identifier: self.service.start())
        settings_observations=[]
        bridge = SimpleNamespace(_live_mandate_store=mandates, _task_ledger=object(),
            _settings_action_observe=lambda pending,state,*args:settings_observations.append(state),
            _resident_chat=SimpleNamespace(_surface_host=host), _append=lambda *args: None)
        with patch('backend.flow_tui.service', return_value=self.service):
            namespace['_approve_chat_native_mandate'](bridge, pending_id='fixture-pending', pending=pending,
                approver_id='human:fixture', request=request, action_intent=intent,
                current_manifest_sha256='0' * 64, context_reference='@current',
                workspace_object_id='fixture-workspace', persist_action_approval=lambda: None)
        self.assertEqual(settings_observations,['APPROVED_SCOPE','DISPATCHED'])
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            status = self.service.status()
            if status['run']['state'] == 'COMPLETED':
                break
            time.sleep(.02)
        self.assertEqual(status['run']['state'], 'COMPLETED')
        self.assertEqual(self.motor.calls, ['planner', 'worker', 'reviewer', 'integrator'])
        self.assertEqual(mandates.get(capture)['status'], 'CONSUMED')
        self.assertIsNone(task_scoped_action_grant.runtime_authorize_effect('network', store_root=mandates.root))

    def test_both_desktop_paths_use_shared_flow_and_native_gate(self):
        from backend.grok_worker_contract import ENGINE_TARGETS
        self.assertIn(ENGINE, ENGINE_TARGETS)
        hole = (PROJECT / 'qml/components/FlowTuiHole.qml').read_text(encoding='utf-8')
        self.assertIn('flowTuiInputBar', hole)
        self.assertIn('ChatNode', hole)
        self.assertIn('onFlowTuiChanged', hole)
        self.assertNotIn('interval: 400', hole)
        wrapper = (PROJECT / 'qml/components/AgentFlowSurface.qml').read_text(encoding='utf-8')
        self.assertIn('FlowTuiHole', wrapper)
        source = (PROJECT / 'main.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        methods = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        for name in ('_capture_flow_operation', '_approve_chat_native_mandate', '_submit_mandate'):
            method = ast.get_source_segment(source, methods[name])
            self.assertIn('flow_operation', method)
        self.assertIn('bind_approval(run_id, approved_record', source)
        self.assertIn('resume(run_id)', source)


if __name__ == '__main__':
    unittest.main()
