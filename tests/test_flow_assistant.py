"""Same-chat delegation using real private grants and test-only model motors."""
import copy
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import live_mandate_store as mandates, task_scoped_action_grant as grants
from backend.flow_tui import FlowService, FLOW_BUDGET_PREFIX, budget_from_request
from backend.test_artifact_budget import ArtifactBudget
from backend.platform_process import background_options
from tests.test_flow_tui import Motor

ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class FlowAssistantTests(unittest.TestCase):
    def setUp(self):
        # This in-process synthetic motor does not launch model processes.
        # Keep task/budget tests independent of unrelated host RAM pressure.
        capacity=patch('backend.flow_runtime.resource_capacity',
                       side_effect=lambda path,active,configured:(min(2,configured),'SYNTHETIC_MOTOR'))
        capacity.start()
        self.addCleanup(capacity.stop)
        self.temp = tempfile.TemporaryDirectory(prefix='gg-flow-assistant-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.state = self.budget.path / 'state'
        self.mandates = mandates.MandateStore(self.state / 'mandate-store')
        self.mandates.initialize()
        self.motor = Motor()
        self.service = FlowService(self.budget.path / 'flow.sqlite', providers=self.motor)
        self.addCleanup(self.service.close)

    def parent(self, **changes):
        budget = dict(max_calls=20, max_inflight=2, deadline_s=60, timeout_s=5, retries=1)
        budget.update(changes)
        core = dict(owner='GG', goal='Inspect the same approved project task', expected_value='Evidence',
            scope=['Same approved task', FLOW_BUDGET_PREFIX + json.dumps(budget, sort_keys=True)],
            forbidden_scope=['scope expansion'], risk_class='YELLOW', stop_conditions=['scope drift'],
            expected_artifacts=['report'], acceptance_criteria=['same task'])
        scope = dict(ready_core=core, selected_action_node_id='1'*64, action_trace_sha256='2'*64,
                     state_base_revision='3'*64)
        request = dict(schema='gg.mandate-approval-request.v1', task_id='fixture-parent-task',
            origin_id='fixture-parent-origin', approval_scope=scope,
            source_binding={k: '4'*64 for k in ('task_envelope_sha256','goal_chain_sha256','action_trace_sha256',
                'hypothesis_state_sha256','state_base_capture_sha256','revalidation_result_sha256')},
            mandate_requirement='EXPLICIT_REQUIRED')
        request['approval_scope_revision'] = digest({k: request[k] for k in ('task_id','origin_id','approval_scope')})
        request['request_capture_sha256'] = digest(request)
        pending = dict(pending_id='fixture-parent-pending',
            request_capture_sha256=request['request_capture_sha256'], approval_scope_revision=request['approval_scope_revision'],
            action_intent=dict(capability_human_id='chat.task-scoped.local', target_object_id='fixture-project',
                               target_source_revision='5'*64, binding_sha256='6'*64),
            mandate_result=dict(task_id=request['task_id'], mandate_requirement='EXPLICIT_REQUIRED', approval_request=request))
        mandates.put_pending(self.mandates, pending)
        receipt = dict(schema='gg.mandate-evaluation-result.v1', request_capture_sha256=request['request_capture_sha256'],
            approval_scope_revision=request['approval_scope_revision'], current_approval_scope_revision=request['approval_scope_revision'],
            mandate_assertion_sha256='7'*64, result='MANDATE_VALID', reason_code='APPROVAL_SCOPE_MATCH')
        record = mandates.approve(self.mandates, request_capture_sha256=request['request_capture_sha256'],
            approval_scope_revision=request['approval_scope_revision'], approver_id='human:synthetic-fixture',
            mandate_assertion_sha256='7'*64, evaluation_receipt=receipt)
        grants.publish_runtime_scope(grants.issue_from_approved_record(record), store_root=self.mandates.root)
        parent_id = self.service.register_parent_approval(record, request, store_root=self.mandates.root)
        token = grants.runtime_authorize_effect('flow.delegate', store_root=self.mandates.root)
        return parent_id, self.service._expected_binding(token), record, request

    def settle(self, run_id):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            status = self.service.status(run_id)
            if status['run']['state'] in ('COMPLETED','FAILED','CANCELLED','PAUSED') and not status['execution']['running']:
                return status
            time.sleep(.01)
        self.fail('bounded fixture did not settle')

    def test_delegation_uses_real_parent_grant_and_leaves_parent_approved(self):
        parent, expected, record, request = self.parent()
        started = self.service.assistant_command('submit', {'request':'Inspect one part', 'request_id':'part-one'}, expected, client_id='fixture-client')
        status = self.settle(started['run']['id'])
        self.assertEqual(status['run']['state'], 'COMPLETED')
        self.assertEqual(self.motor.calls, ['planner','worker','reviewer','integrator'])
        self.assertEqual(self.service.store.parent(parent)['calls'], 4)
        self.assertEqual(self.mandates.get(record['request_capture_sha256'])['status'], 'APPROVED')
        self.assertTrue(status['assistant_managed'])
        text = json.dumps(status)
        for field in ('parent_id','operator_client','scope','grant_sha256','target_source_revision'):
            self.assertNotIn('"'+field+'"', text)

    def test_multiple_delegations_share_one_total_budget(self):
        parent, expected, record, request = self.parent(max_calls=6)
        first = self.service.assistant_command('submit', {'request':'first'}, expected, client_id='fixture-client')
        self.assertEqual(self.settle(first['run']['id'])['run']['state'], 'COMPLETED')
        second = self.service.assistant_command('submit', {'request':'second'}, expected, client_id='fixture-client')
        second = self.settle(second['run']['id'])
        self.assertEqual(second['run']['state'], 'PAUSED')
        self.assertEqual(second['execution']['capacity_reason'], 'PARENT_CALL_BUDGET')
        self.assertEqual(self.service.store.parent(parent)['calls'], 6)
        self.assertEqual(len(self.motor.calls), 6)
        exhausted = self.service.assistant_command('submit', {'request':'third'}, expected, client_id='fixture-client')
        self.assertEqual(exhausted['status'], 'BUDGET_EXHAUSTED')

    def test_expected_none_does_not_borrow_a_later_active_parent(self):
        parent, expected, record, request = self.parent()
        result = self.service.assistant_command('submit', {'request':'unbound request'}, None, client_id='fixture-client')
        self.assertTrue(result['approval_required'])
        self.assertEqual(result['run']['state'], 'PAUSED')
        self.assertEqual(self.motor.calls, [])
        self.assertEqual(self.service.store.parent(parent)['calls'], 0)

    def test_same_request_receipt_reuses_exact_run_and_other_client_cannot_control_it(self):
        parent, expected, record, request = self.parent()
        payload = {'request':'one scoped request', 'request_id':'same-receipt'}
        result = self.service.assistant_command('submit', payload, expected, client_id='fixture-client')
        self.settle(result['run']['id'])
        repeated = self.service.assistant_command('submit', payload, expected, client_id='fixture-client')
        self.assertEqual(result['run']['id'], repeated['run']['id'])
        self.assertEqual(len(self.motor.calls), 4)
        with self.assertRaisesRegex(ValueError, 'CONFLICT'):
            self.service.assistant_command('submit', dict(payload, request='changed'), expected, client_id='fixture-client')
        with self.assertRaisesRegex(ValueError, 'NOT_OWNED'):
            self.service.assistant_command('cancel', {'run_id':result['run']['id']}, expected, client_id='other-client')

    def test_parent_approval_content_cannot_be_rewritten(self):
        parent, expected, record, request = self.parent()
        tampered = copy.deepcopy(request)
        tampered['approval_scope']['ready_core']['scope'][-1] = FLOW_BUDGET_PREFIX + json.dumps(dict(max_calls=99999))
        with self.assertRaisesRegex(ValueError, 'CONTENT_CHANGED'):
            self.service.register_parent_approval(record, tampered, store_root=self.mandates.root)
        self.assertEqual(self.service.store.parent(parent)['config']['max_calls'], 20)

    def test_reissued_same_target_grant_cannot_borrow_old_approved_budget(self):
        parent, expected, record, request = self.parent()
        changed = dict(expected, grant_sha256='f'*64)
        with patch('backend.task_scoped_action_grant.runtime_authorize_effect', return_value=changed):
            with self.assertRaisesRegex(ValueError, 'APPROVAL_REQUIRED'):
                self.service.register_parent_approval(record, request, store_root=self.mandates.root)
        self.assertEqual(self.service.store.parent(parent)['calls'], 0)

    def test_native_chat_capture_renders_budget_in_same_approval_question(self):
        parent, expected, record, request = self.parent()
        source = (ROOT / 'main.py').read_text(encoding='utf-8')
        method = next(n for n in ast.walk(ast.parse(source))
                      if isinstance(n, ast.FunctionDef) and n.name == '_capture_chat_native_mandate')
        namespace = dict(copy=copy)
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(ROOT/'main.py'), 'exec'), namespace)
        captured = []
        def capture(**kwargs):
            captured.append(kwargs)
            return 'fixture-pending'
        bridge = SimpleNamespace(_build_chat_native_mandate=lambda **kwargs: ({'approval_request':request}, {}),
            _capture_pending_mandate=capture, _pending_mandates={'fixture-pending':{}},
            _supersede_older_chat_native_mandates=lambda **kwargs: None)
        call = namespace['_capture_chat_native_mandate']
        kwargs = dict(user_text='same approved task', chat_scope={}, workspace_context={},
                      context_reference='@current', workspace_object_id='fixture')
        call(bridge, **kwargs)
        self.assertIn('20 agentanrop totalt', captured[-1]['approval_summary'])
        no_flow = copy.deepcopy(request)
        no_flow['approval_scope']['ready_core']['scope'] = ['ordinary task']
        bridge._build_chat_native_mandate = lambda **kwargs: ({'approval_request':no_flow}, {})
        call(bridge, **kwargs)
        self.assertEqual(captured[-1]['approval_summary'], 'same approved task')

    def test_budget_scope_remains_compatible_with_locked_mandate_schema(self):
        from tests.test_live_mandate_store import _load_k7k
        parent, expected, record, request = self.parent()
        core = request['approval_scope']['ready_core']
        _load_k7k()._validate_ready_core(core)
        self.assertEqual(budget_from_request(request)['max_calls'], 20)
        self.assertNotIn('flow_budget', core)

    def test_next_task_budget_uses_visible_configuration_without_fixed_call_ceiling(self):
        from backend.flow_tui import configured_task_budget
        self.service.configure(dict(max_calls=15000, max_inflight=32))
        with patch('backend.flow_tui._SERVICE', self.service):
            budget = configured_task_budget()
        self.assertEqual(budget['max_calls'], 15000)
        self.assertEqual(budget['max_inflight'], 32)
        self.assertEqual(self.motor.calls, [])

    def test_second_service_cannot_pause_or_take_over_active_desktop_queue(self):
        run = self.service.store.create_run('owned active task', self.service.config, {})
        self.service.store.control(run, 'resume')
        with self.assertRaisesRegex(ValueError, 'ALREADY_OWNED'):
            FlowService(self.service.store.path, providers=Motor())
        self.assertEqual(self.service.store.run(run)['state'], 'RUNNING')
        path = self.service.store.path
        self.service.close()
        reopened = FlowService(path, providers=Motor())
        try:
            self.assertEqual(reopened.store.run(run)['state'], 'PAUSED')
            self.assertEqual(reopened.providers.calls, [])
        finally:
            reopened.close()

    def test_parent_provider_permission_requires_a_real_reserved_claim(self):
        from backend.flow_providers import CodexProvider
        parent, expected, record, request = self.parent()
        cfg = dict(self.service.config, max_calls=20, max_inflight=2, deadline_s=60, timeout_s=5, retries=1)
        run = self.service.store.create_run('one claimed task', cfg, {})
        self.service.store.add_jobs(run, [{'key':'one','prompt':'inspect'}])
        self.service.store.attach_parent(run, parent)
        scope = dict(mode='PARENT_TASK', binding=expected, parent_id=parent, store_root=str(self.mandates.root))
        scope['operation_revision'] = self.service._target_revision(dict(self.service.store.run(run), scope=scope))
        self.service.store.bind_scope(run, scope)
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'fixture')[0]
        authorize = lambda effect: grants.runtime_authorize_effect(effect, store_root=self.mandates.root)
        provider = CodexProvider(authorize=authorize, delegate_authorize=self.service._provider_parent_authorized)
        self.assertTrue(provider._authorized(job))
        self.assertFalse(CodexProvider(authorize=authorize)._authorized(job))
        self.assertFalse(provider._authorized(dict(job, lease='wrong-lease')))
        self.service.store.control(run, 'cancel')
        self.assertFalse(provider._authorized(job))

    def test_real_cli_qt_watcher_service_and_parent_budget_same_chat(self):
        """Real subprocess + Qt RPC + real grants; the model motor is synthetic."""
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QApplication
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        from backend.flow_operator import FlowOperatorServer
        from backend import action_task_continuity, control_plane_contract
        app = QApplication.instance() or QApplication([])
        parent, expected, record, request = self.parent()
        # The CLI child treats this temporary state as its normal desktop
        # root. Persist the same native ACTION source that a live approved
        # chat has; the child's default-store continuity guard stays active.
        ledger = control_plane_contract.TaskLedger(self.state / 'workbench-control-v2')
        intent = dict(task_id=record['task_id'],
            binding_sha256=record['action_intent_binding_sha256'],
            state_base_revision=request['approval_scope']['state_base_revision'],
            target_object_id=record['target_object_id'],
            target_source_revision=record['target_source_revision'])
        action_task_continuity.record_action_approval(ledger, dict(
            user_text=request['approval_scope']['ready_core']['goal'],
            status='APPROVED_VALID', execution_state='UNUSED', action_intent=intent,
            pending_id=record['pending_id'], context_reference='@fixture',
            workspace_object_id=record['target_object_id'],
            request_capture_sha256=record['request_capture_sha256'],
            approval_scope_revision=record['approval_scope_revision'],
            approver_id=record['approver_id'],
            mandate_assertion_sha256=record['mandate_assertion_sha256'],
            approval_receipt=record['evaluation_receipt'],
            mandate_result=dict(approval_request=request)))
        class Host(QObject):
            flowTuiChanged = Signal(str)
        host = Host()
        host._flow_ui = FlowUiBridge(host, host.flowTuiChanged.emit, factory=lambda: self.service)
        host._flow_ui_bridge = lambda: host._flow_ui
        host._flow_operator_action = lambda action, payload, expected: ChatSurfaceHost._flow_operator_action(host, action, payload, expected)
        host._poll_flow_operator = lambda directory='': ChatSurfaceHost._poll_flow_operator(host, directory)
        with patch('backend.flow_operator.FlowOperatorServer', side_effect=lambda: FlowOperatorServer(self.budget.path/'endpoint')):
            server = ChatSurfaceHost._ensure_flow_operator(host)
        children = []
        def cli(*args):
            env = dict(os.environ, **server.endpoint_environment(), GG_DESKTOP_STATE_ROOT=str(self.state))
            process = subprocess.Popen([__import__('sys').executable, '-X','utf8','-B', str(ROOT/'gg-flow'), *args],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **background_options())
            children.append(process)
            deadline = time.monotonic() + 12
            out = err = None
            while time.monotonic() < deadline:
                app.processEvents()
                # Drain Windows stdout/stderr while Qt handles IPC. Waiting
                # for exit first deadlocks when the status exceeds pipe size.
                try:
                    out, err = process.communicate(timeout=min(.02,max(.001,deadline-time.monotonic())))
                    break
                except subprocess.TimeoutExpired:
                    pass
            if out is None:
                process.kill()
                out, err = process.communicate(timeout=3)
            self.assertEqual(process.returncode, 0, 'CLI fixture failed')
            self.assertEqual(err, b'')
            self.assertNotIn(server.client_id.encode(), out)
            self.assertNotIn(b'grant_sha256', out)
            return json.loads(out)
        try:
            first = cli('submit','--request','Inspect one task part', '--request-id','fixture-cli-once')
            self.assertTrue(first['assistant_managed'], 'CLI did not bind its native fixture parent')
            run_id = first['run']['id']
            final = cli('--timeout','8','wait',run_id)
            diagnostics = dict(assistant_managed=final.get('assistant_managed'),
                state=final['run']['state'], reason=final['run'].get('reason'),
                capacity_reason=final.get('execution', {}).get('capacity_reason'))
            self.assertEqual(final['run']['state'], 'COMPLETED', diagnostics)
            result = cli('result',run_id)
            self.assertEqual(result['result']['output']['summary'], 'result')
            self.assertEqual(self.service.store.parent(parent)['calls'], 4)
            self.assertEqual(self.mandates.get(record['request_capture_sha256'])['status'], 'APPROVED')
            self.assertEqual(self.motor.calls, ['planner','worker','reviewer','integrator'])
        finally:
            for process in children:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=3)
            ChatSurfaceHost._close_flow_operator(host)
            host._flow_ui.close()
            host.deleteLater()
            app.processEvents()
        self.budget.check_budget()


if __name__ == '__main__':
    unittest.main()
