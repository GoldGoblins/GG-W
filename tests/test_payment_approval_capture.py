"""Real preapproval capture in owned synthetic fixtures; never approve or run."""
from __future__ import annotations
import ast
import copy
import hashlib
import importlib.util
import json
import os
import traceback
from pathlib import Path
from types import MethodType, SimpleNamespace
import unittest
import uuid
from unittest.mock import patch

from backend import action_task_continuity, control_plane_contract, live_mandate_store, task_scoped_action_grant
from backend.chat_capture_diagnostics import CaptureFailure, capture_diagnostic

PROJECT = Path(os.environ.get('GG_PAYMENT_TEST_SOURCE_ROOT', Path(__file__).resolve().parents[1]))
TARGET = Path(os.environ.get('GG_PAYMENT_CAPTURE_CANDIDATE', PROJECT))
spec = importlib.util.spec_from_file_location('gg_payment_capture_source_fixture', PROJECT/'tests/test_local_testnet_payment_modal.py')
payment_fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(payment_fixture)
payment_fixture.CANDIDATE = TARGET


def methods():
    namespace = dict(copy=copy, hashlib=hashlib, json=json, uuid=uuid, PROJECT=PROJECT,
        action_task_continuity=action_task_continuity, live_mandate_store=live_mandate_store,
        normalize_engine_target=lambda value: value, ENGINE_GPT_TUI='GPT_TUI', ENGINE_FLOW_TUI='FLOW_TUI',
        GrokWorkerContractError=ValueError)
    tree = ast.parse((TARGET/'main.py').read_text(encoding='utf-8-sig'))
    names = ('_chat_mandate_sha', '_capture_local_testnet_operation', '_build_chat_native_mandate',
        '_capture_chat_native_mandate', '_capture_pending_mandate', '_supersede_older_chat_native_mandates',
        '_waiting_chat_native_mandates')
    for name in names:
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        node.decorator_list = []
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(TARGET/'main.py'), 'exec'), namespace)
    return {name:namespace[name] for name in names}


class PaymentCaptureTests(unittest.TestCase):
    def setUp(self):
        self.fixture = payment_fixture.PaymentProposalTests('test_main_capture_uses_existing_yellow_exact_task_gate_with_copied_payload')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.path = self.fixture.fixture_budget.path
        self.ledger = control_plane_contract.TaskLedger(self.path/'capture-ledger')
        self.store = live_mandate_store.MandateStore(self.path/'capture-mandates')
        self.store.initialize()
        self.host, self.submissions = self.fixture.host()
        self.notices = []
        self.bridge = SimpleNamespace(_root=SimpleNamespace(property=lambda name:'GPT_TUI'),
            _pending_mandates={}, _mandate_session_id='synthetic-capture-no-authority',
            _task_ledger=self.ledger, _live_mandate_store=self.store,
            _tui_chat_context=lambda:('@current','ws.file.scratch.1'),
            _clear_local_testnet_pending=lambda *args:None)
        for name, function in methods().items():
            if name != '_chat_mandate_sha':
                setattr(self.bridge, name, MethodType(function, self.bridge))
        self.bridge._append = self.notice
        self.host._local_testnet_approval_handler = self.bridge._capture_local_testnet_operation

    def notice(self, *args):
        pending = next(reversed(self.bridge._pending_mandates.values()))
        self.assertEqual(pending['status'], 'CAPTURE_PENDING')
        self.assertEqual(pending['local_testnet_action'], 'client_payment')
        self.assertEqual(pending['local_testnet_payment'], self.host._local_testnet_payment)
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [])
        self.notices.append(args)

    def request(self):
        result = json.loads(self.host.localTestnetPaymentRequest(json.dumps(self.fixture.values())))
        self.assertEqual(self.submissions, [], 'Preapproval capture dispatched work')
        self.assertFalse(self.host._local_testnet_payment_dispatched)
        stored_ui = self.fixture.control if hasattr(self.fixture, 'control') else payment_fixture.control
        record = stored_ui._payment_ui_record()
        self.assertFalse(record['dispatched'])
        self.assertEqual(record['active'], self.host._local_testnet_payment)
        return result

    def pending(self):
        return next(reversed(self.bridge._pending_mandates.values()))

    def assert_blocked(self, result, *, stored='REVOKED', unresolved=False):
        self.assertEqual(result['phase'], 'RESTORED_READ_ONLY' if unresolved else 'REJECTED')
        pending = self.pending()
        self.assertEqual(pending['status'], 'BLOCKED_CAPTURE_FAILED')
        self.assertFalse(pending['operator_ready'])
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [])
        record = self.store.get(pending['request_capture_sha256'])
        if stored is None:
            self.assertIsNone(record)
        else:
            self.assertEqual(record['status'], stored)
            self.assertEqual(record['action_authority'], 'NONE')
            self.assertIsNone(record['approver_id'])
            self.assertIsNone(record['mandate_assertion_sha256'])
        self.assertEqual(result['requires_resolution'], unresolved)
        if unresolved:
            self.assertFalse(result['can_new'])
        diagnostic = result['diagnostic']
        self.assertEqual(diagnostic.get('invalidation_failed', False), unresolved)
        self.assertNotIn('PRIVATE_CAPTURE_SENTINEL', json.dumps(diagnostic))
        self.assertNotIn('C:/private', json.dumps(diagnostic))
        for value in [diagnostic, *diagnostic.get('invalidation_errors', [])]:
            self.assertLessEqual(len(value.get('locations', [])), 6)
            for location in value.get('locations', []):
                self.assertEqual(set(location), {'file','function','line'})
                self.assertNotIn('/', location['file'])
                self.assertNotIn('\\', location['file'])
        return pending, diagnostic

    def test_healthy_full_host_capture_is_pending_typed_and_never_dispatches(self):
        result = self.request()
        self.assertEqual(result['phase'], 'WAITING_APPROVAL')
        self.assertIsNone(result['diagnostic'])
        self.assertEqual(len(self.notices), 1)
        pending = self.pending()
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [pending])
        stored = self.store.get(pending['request_capture_sha256'])
        self.assertEqual(stored['status'], 'PENDING')
        self.assertEqual((stored['action_authority'],stored['general_action_authority']), ('NONE','NONE'))
        self.assertIsNone(stored['approver_id'])
        self.assertIsNone(stored['evaluation_receipt'])
        self.assertEqual(self.ledger.get(action_task_continuity.resident_task_id(pending['action_intent']))['status'], 'WAITING_FOR_USER')

    def test_missing_ledger_is_stage_diagnosed_without_store_or_eligible_orphan(self):
        self.bridge._task_ledger = None
        result = self.request()
        pending, diagnostic = self.assert_blocked(result, stored=None)
        self.assertEqual(diagnostic['stage'], 'capture.ledger')
        self.assertEqual(diagnostic['error_type'], 'ActionTaskContinuityError')
        self.assertEqual(self.notices, [])

    def test_failed_notice_revokes_exact_capture_and_retains_blocked_audit(self):
        self.bridge._append = lambda *args: (_ for _ in ()).throw(RuntimeError('PRIVATE_CAPTURE_SENTINEL C:/private'))
        pending, diagnostic = self.assert_blocked(self.request())
        self.assertEqual(diagnostic['stage'], 'capture.notice')
        record = self.ledger.get(action_task_continuity.resident_task_id(pending['action_intent']))
        self.assertEqual(record['status'], 'BLOCKED')
        self.assertEqual(record['last_reason'], 'BLOCKED_CAPTURE_FAILED')
        evidence = self.ledger.get_object(record['mandate_sha256'])
        self.assertEqual(evidence['capture_failure']['stage'], 'capture.notice')
        bucket = self.store.objects/pending['request_capture_sha256']
        self.assertEqual(len(list(bucket.glob('*.json'))), 2, 'PENDING and REVOKED audit must remain')

    def test_failed_revocation_is_visible_and_prevents_new_intent(self):
        self.bridge._append = lambda *args: (_ for _ in ()).throw(RuntimeError('PRIVATE_CAPTURE_SENTINEL'))
        with patch.object(live_mandate_store, 'revoke', side_effect=OSError('PRIVATE_CAPTURE_SENTINEL')):
            _, diagnostic = self.assert_blocked(self.request(), stored='PENDING', unresolved=True)
        self.assertEqual(diagnostic['invalidation_errors'][0]['stage'], 'capture.invalidate_store')

    def test_capture_exception_formatting_never_repeats_private_error_text(self):
        self.bridge._append = lambda *args: (_ for _ in ()).throw(RuntimeError('PRIVATE_CAPTURE_SENTINEL'))
        with self.assertRaises(CaptureFailure) as caught:
            self.bridge._capture_local_testnet_operation('client_payment', self.fixture.draft())
        self.assertNotIn('PRIVATE_CAPTURE_SENTINEL', ''.join(traceback.format_exception(caught.exception)))
        self.assertEqual(caught.exception.capture_diagnostic['stage'], 'capture.notice')

    def test_partial_store_index_failure_discovers_owned_record_and_revokes(self):
        original = Path.open
        failed = []
        def open_file(path, *args, **kwargs):
            mode = args[0] if args else kwargs.get('mode','r')
            if path == self.store.index and mode == 'a' and not failed:
                failed.append(True)
                raise OSError('PRIVATE_CAPTURE_SENTINEL')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'open', new=open_file):
            _, diagnostic = self.assert_blocked(self.request())
        self.assertEqual(failed, [True])
        self.assertEqual(diagnostic['stage'], 'capture.store')

    def test_duplicate_capture_leaves_previous_owner_and_audit_unchanged(self):
        self.request()
        old = copy.deepcopy(self.pending())
        stored = self.store.get(old['request_capture_sha256'])
        record = self.ledger.get(action_task_continuity.resident_task_id(old['action_intent']))
        with self.assertRaises(CaptureFailure) as caught:
            self.bridge._capture_local_testnet_operation('client_payment', self.host._local_testnet_payment)
        self.assertEqual(caught.exception.capture_diagnostic['stage'], 'capture.preflight')
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertEqual(self.pending(), old)
        self.assertEqual(self.store.get(old['request_capture_sha256']), stored)
        self.assertEqual(self.ledger.get(record['task_id']), record)
        self.assertEqual(self.submissions, [])

    def test_superseding_failure_remains_inside_the_capture_transaction(self):
        self.bridge._supersede_older_chat_native_mandates = lambda **kwargs: (_ for _ in ()).throw(RuntimeError('PRIVATE_CAPTURE_SENTINEL'))
        _, diagnostic = self.assert_blocked(self.request())
        self.assertEqual(diagnostic['stage'], 'capture.supersede')

    def test_activation_ledger_failure_cannot_make_ram_approval_eligible(self):
        original = action_task_continuity.capture_action_task
        calls = []
        def capture(ledger, pending):
            calls.append(pending['status'])
            if pending['status'] == 'WAITING_APPROVAL':
                raise OSError('PRIVATE_CAPTURE_SENTINEL')
            return original(ledger, pending)
        with patch.object(action_task_continuity, 'capture_action_task', side_effect=capture):
            _, diagnostic = self.assert_blocked(self.request())
        self.assertEqual(diagnostic['stage'], 'capture.activate')
        self.assertEqual(calls, ['CAPTURE_PENDING','WAITING_APPROVAL','BLOCKED_CAPTURE_FAILED'])

    def test_failed_audit_persistence_is_reported_separately(self):
        original = action_task_continuity.capture_action_task
        def capture(ledger, pending):
            if pending['status'] == 'BLOCKED_CAPTURE_FAILED':
                raise OSError('PRIVATE_CAPTURE_SENTINEL')
            return original(ledger, pending)
        self.bridge._append = lambda *args: (_ for _ in ()).throw(RuntimeError('PRIVATE_CAPTURE_SENTINEL'))
        with patch.object(action_task_continuity, 'capture_action_task', side_effect=capture):
            _, diagnostic = self.assert_blocked(self.request(), unresolved=True)
        self.assertEqual(diagnostic['invalidation_errors'][0]['stage'], 'capture.invalidate_ledger')

    def test_stale_revalidation_after_reserve_preserves_unsent_draft(self):
        control = payment_fixture.control
        original = control.reserve_payment_ui
        def reserve(payment):
            original(payment)
            self.fixture.selected['observation']['selection_revision'] += 1
        with patch.object(control, 'reserve_payment_ui', side_effect=reserve):
            result = self.request()
        self.assertEqual(result['phase'], 'REJECTED')
        self.assertEqual(result['diagnostic']['stage'], 'capture.request')
        self.assertEqual(result['diagnostic']['error_type'], 'ValueError')
        saved = control.read_json(control._root()/'payment-capture-error.json')
        self.assertEqual(saved['schema'], 'gg.local-testnet.capture-error.v1')
        self.assertEqual(saved['diagnostic'], result['diagnostic'])
        self.assertNotIn('PRIVATE_CAPTURE_SENTINEL', json.dumps(saved))
        self.assertEqual(self.bridge._pending_mandates, {})
        self.assertIsNone(self.store.active_record())

    def test_payment_scopes_are_exact_existing_helper_effects_and_start_is_unchanged(self):
        for action in ('client_payment','client_payment_resolve','start'):
            result, intent = self.bridge._build_chat_native_mandate(user_text='Fixed public fixture operation',
                chat_scope=dict(risk_class='YELLOW',local_testnet_action=action),
                workspace_context=dict(object_id='local.dagoblin.'+action,sha256='a'*64))
            scope = ' '.join(result['approval_request']['approval_scope']['ready_core']['scope'])
            if action == 'start':
                self.assertIn('900 seconds and 512 MiB', scope)
            else:
                self.assertIn('45 seconds', scope)
                self.assertIn('existing separately approved', scope)
                self.assertNotIn('512 MiB', scope)
                self.assertNotIn('900 seconds', scope)
            self.assertEqual(intent['action_authority'], 'NONE')

    def test_diagnostic_excludes_exception_payload_and_both_path_separators(self):
        namespace = {}
        exec(compile("def fault():\n raise PermissionError('PRIVATE_CAPTURE_SENTINEL')\n", 'C:\\private\\source.py', 'exec'), namespace)
        try:
            namespace['fault']()
        except PermissionError as error:
            value = capture_diagnostic(error, 'untrusted-stage')
        self.assertEqual(value['stage'], 'payment.unknown')
        self.assertEqual(value['locations'][-1]['file'], 'source.py')
        self.assertNotIn('PRIVATE_CAPTURE_SENTINEL', json.dumps(value))
        self.assertNotIn('private', json.dumps(value))

    def startup_bridge(self):
        app_root = self.path/'startup-vendor'/'app-state'
        app_root.mkdir(parents=True)
        runtime = self.path/'startup-runtime'
        runtime.mkdir()
        namespace = dict(STATE_ROOT=app_root, private_runtime_root=lambda:runtime,
            control_contract=control_plane_contract, live_mandate_store=live_mandate_store,
            task_scoped_action_grant=SimpleNamespace(DEFAULT_MANDATE_ROOT=self.path/'startup-mandates',
                revoke_blocked_runtime_scope=task_scoped_action_grant.revoke_blocked_runtime_scope))
        tree = ast.parse((TARGET/'main.py').read_text(encoding='utf-8-sig'))
        node = next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='initialize_startup_task_state')
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(TARGET/'main.py'),'exec'),namespace)
        bridge = SimpleNamespace(_task_ledger=None,_live_mandate_store=None,_ledger_error='',
            _recover_selfdev_records=lambda runtime:None,_block_unrecoverable_autonomy_records=lambda:None)
        return namespace['initialize_startup_task_state'],bridge,app_root

    def test_fresh_ledger_uses_owned_app_state_when_vendor_parent_has_another_owner(self):
        initialize,bridge,app_root = self.startup_bridge()
        original = control_plane_contract.owned_by_current_user
        def owned(path):
            return False if Path(path)==app_root.parent else original(path)
        with patch.object(control_plane_contract,'owned_by_current_user',side_effect=owned):
            initialize(bridge)
        self.assertEqual(bridge._ledger_error,'')
        self.assertEqual(bridge._task_ledger.root,app_root/'workbench-control-v2')
        self.assertIsNotNone(bridge._live_mandate_store)

    def test_existing_v2_ledger_is_kept_in_place(self):
        initialize,bridge,app_root = self.startup_bridge()
        old = app_root.parent/'workbench-control-v2'
        control_plane_contract.TaskLedger(old)
        marker = old/'preserved-note.txt'
        marker.write_text('existing private record',encoding='utf-8')
        initialize(bridge)
        self.assertEqual(bridge._ledger_error,'')
        self.assertEqual(bridge._task_ledger.root,old)
        self.assertEqual(marker.read_text(encoding='utf-8'),'existing private record')
        self.assertFalse((app_root/'workbench-control-v2').exists())


if __name__ == '__main__':
    unittest.main()
