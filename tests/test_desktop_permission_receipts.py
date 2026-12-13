"""Actual owned Qt producer, transport/public receipt and uncertain retry."""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QObject,QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from shiboken6 import delete,isValid
from tests.test_desktop_dialog_operator import DialogDeskTests,operator,sensitive_ui_guard,PROJECT
from backend import workbench_registry

class DesktopPermissionTests(unittest.TestCase):
    setUpClass=classmethod(DialogDeskTests.setUpClass.__func__)
    tearDownClass=classmethod(DialogDeskTests.tearDownClass.__func__)
    setUp=DialogDeskTests.setUp
    command=DialogDeskTests.command
    run_command=DialogDeskTests.run_command
    extra_dialog=DialogDeskTests.extra_dialog
    def tearDown(self):
        self.host._desk_timer.stop()
        if getattr(self.host,'_desk_window_title',''):self.host._desk_release_dialog()
        for window in self.windows:
            if isValid(window):window.close()
        if isValid(self.main):self.main.close()
        # Match application shutdown: QML dies while the host remains alive.
        if isValid(self.engine):delete(self.engine)
        self.host._qml_root=None
        if isValid(self.host):delete(self.host)
        self.root_patch.stop();self.sensitive_patch.stop();self.budget.check_budget()

    def facts(self,result,decision,effect='INPUT_EFFECT',task='NOT_EVALUATED'):
        expected=dict(restriction='HISTORICAL_NOT_REVALIDATED',effect_class=effect,decision=decision,
                      task_authorization=task,action_authority='NONE')
        self.assertEqual(result['permission'],expected)
        self.assertEqual(operator.permission_facts(result),expected)
        self.assertNotIn('NO_EFFECT',expected.values());return expected

    def main_input(self):
        self.dialog.hide();self.main.requestActivate();QTest.qWait(20)
        field=self.main.findChild(QObject,'mainInput');field.forceActiveFocus();QTest.qWait(10)
        return field

    def test_native_producer_published_json_and_public_submit_keep_snapshot(self):
        field=self.main_input();command=self.command('KEY',title='',text='Space')
        with patch.object(operator.time,'sleep',side_effect=lambda _:self.host._poll_desktop_operator()):
            public=operator.submit(command,timeout=1)
        QTest.qWait(20)
        self.assertTrue(public['ok']);expected=self.facts(public,'COMPLETED')
        disk=json.loads((self.operator_root/operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertEqual(disk['permission'],expected)
        view=workbench_registry.tool_result_view('desktop','KEY',public,repo_root=PROJECT)
        self.assertEqual(view['permission']['native_report']['kind'],'NATIVE_PERMISSION')
        self.assertEqual(view['permission']['native_report']['fields'],expected)
        self.assertIn('command_fingerprint',disk);self.assertNotIn('command_fingerprint',public)
        self.assertIsNone(self.host._desk_permission_context);self.assertEqual(field.property('text'),' ')
        public['permission']['decision']='OWNED_MUTATION'
        self.assertEqual(json.loads((self.operator_root/operator.RESULT_NAME).read_text())['permission'],expected)

    def test_observation_is_admitted_without_a_task_grant_and_spoof_is_stripped(self):
        spoof=dict(schema=operator.SCHEMA_COMMAND,command_id='deskop-spoof',action='FIND',text='mainButton',
            risk_class='GREEN',permission=dict(decision='COMPLETED',task_authorization='VERIFIED_AT_ADMISSION'))
        command=operator.validate_command(spoof);self.assertNotIn('permission',command)
        self.assertEqual(command['action_authority'],'NONE')
        raw=operator.make_result(command,ok=True,reason_code='FOUND')
        self.assertNotIn('permission',raw);self.assertEqual(operator.permission_facts(raw)['decision'],'UNKNOWN')
        result=self.run_command('FIND',title='',text='mainButton')
        self.assertTrue(result['ok']);self.facts(result,'COMPLETED','OBSERVATION')

    def test_rejection_before_admission_does_not_claim_unauthorized_or_no_effect(self):
        self.host._gpt_tui_busy=lambda:True
        result=self.run_command('TYPE',name='dialogInput',text='abc')
        self.assertEqual(result['reason_code'],'BUSY');self.assertFalse(result['ok'])
        self.facts(result,'REJECTED_BEFORE_ADMISSION')
        self.assertEqual(self.dialog.findChild(QObject,'dialogInput').property('text'),'')

    def test_partial_type_then_busy_preserves_after_admission_history(self):
        original=self.host._desk_send_char
        def partial(character,**kwargs):
            original(character,**kwargs)
            self.host._gpt_tui_busy=lambda:True
        with patch.object(self.host,'_desk_send_char',side_effect=partial):
            result=self.run_command('TYPE',name='dialogInput',text='abc')
        self.assertFalse(result['ok']);self.assertEqual(result['reason_code'],'BUSY')
        self.assertEqual(self.dialog.findChild(QObject,'dialogInput').property('text'),'a')
        self.facts(result,'REJECTED_AFTER_ADMISSION')

    def test_partial_type_then_focus_drift_preserves_after_admission_history(self):
        original=self.host._desk_send_char
        def partial(character,**kwargs):
            original(character,**kwargs)
            self.dialog.findChild(QObject,'dialogButton').forceActiveFocus()
        with patch.object(self.host,'_desk_send_char',side_effect=partial):
            result=self.run_command('TYPE',name='dialogInput',text='abc')
        self.assertFalse(result['ok']);self.assertEqual(result['reason_code'],'DESKTOP_DIALOG_TARGET_INVALID')
        self.assertEqual(self.dialog.findChild(QObject,'dialogInput').property('text'),'a')
        self.facts(result,'REJECTED_AFTER_ADMISSION')

    def test_pointer_motion_before_late_busy_is_not_labeled_no_effect(self):
        from types import SimpleNamespace
        self.main_input();moves=[]
        def move(x,y,shape):
            moves.append((x,y));self.host._gpt_tui_busy=lambda:True
        self.host._external_embed=SimpleNamespace(move_pointer=move)
        result=self.run_command('CLICK',title='',name='mainButton')
        self.assertEqual(result['reason_code'],'BUSY');self.assertTrue(moves)
        self.facts(result,'REJECTED_AFTER_ADMISSION')

    def test_completed_receipt_retry_keeps_snapshot_and_effect_once_after_guard_changes(self):
        field=self.main_input();command=self.command('KEY',title='',text='Space')
        operator._write_exclusive(self.operator_root/operator.COMMAND_NAME,operator._canonical(command))
        real=operator._write_exclusive
        def unavailable(path,data):
            if path.name==operator.RESULT_NAME:raise OSError('OWNED_PUBLICATION_FAILURE')
            return real(path,data)
        with patch.object(operator,'_write_exclusive',side_effect=unavailable):
            self.host._poll_desktop_operator();QTest.qWait(20);self.host._poll_desktop_operator()
            expected=dict(self.host._desk_pending_result[1]['permission'])
            self.assertEqual(field.property('text'),' ')
        self.host.walletCaptureToken=lambda:-1
        with patch.object(operator,'take_command',side_effect=AssertionError('CLAIM_REPLAYED')):
            self.host._poll_desktop_operator()
        result=json.loads((self.operator_root/operator.RESULT_NAME).read_text())
        self.assertEqual(result['permission'],expected);self.facts(result,'COMPLETED')
        self.assertEqual(field.property('text'),' ');self.assertIsNone(self.host._desk_pending_result)
        # A published result whose claim unlink failed is also receipt-only.
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(command))
        self.host._poll_desktop_operator()
        self.assertEqual(json.loads((self.operator_root/operator.RESULT_NAME).read_text()),result)
        self.assertEqual(field.property('text'),' ')

    def test_fresh_host_or_unproven_completion_stays_indeterminate_unknown(self):
        command=self.command('KEY',title='',text='Space')
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(command))
        self.host._poll_desktop_operator()
        result=json.loads((self.operator_root/operator.RESULT_NAME).read_text())
        self.assertEqual(result['reason_code'],'DESKTOP_COMMAND_INDETERMINATE')
        self.assertTrue(result['completion_uncertain']);self.assertFalse(result['ok'])
        self.assertNotIn('permission',result)
        self.assertEqual(operator.permission_facts(result)['decision'],'UNKNOWN')
        self.assertEqual(self.main.findChild(QObject,'mainInput').property('text'),'')

    def test_late_capture_guard_overrides_completed_snapshot(self):
        with patch.object(sensitive_ui_guard,'active',return_value=True):
            result=self.run_command('SNAPSHOT',title='')
        self.assertFalse(result['ok']);self.assertEqual(result['reason_code'],'SENSITIVE_UI_ACTIVE')
        self.assertEqual(result['names'],[]);self.assertEqual(result['image'],'')
        self.facts(result,'REJECTED_AFTER_ADMISSION','OBSERVATION')

    def test_other_command_context_cannot_mint_and_legacy_submit_is_explicit_unknown(self):
        command=self.command('KEY',title='',text='Space')
        self.host._desk_permission_context=dict(fingerprint=operator._command_fingerprint(dict(command,text='Enter')),
            phase='ADMITTED',payment_verified=True)
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(command))
        self.host._desk_finish(command,ok=True,reason_code='KEYED',permission={'decision':'COMPLETED'})
        result=json.loads((self.operator_root/operator.RESULT_NAME).read_text())
        self.assertNotIn('permission',result)
        old=operator.make_result(command,ok=True,reason_code='KEYED')
        real=operator._write_exclusive
        def legacy_reply(path,data):
            real(path,data)
            if path.name==operator.COMMAND_NAME:operator.write_result(old)
        with patch.object(operator,'_write_exclusive',side_effect=legacy_reply):
            public=operator.submit(command,timeout=1)
        self.assertTrue(public['ok']);self.assertEqual(public['reason_code'],'KEYED')
        self.assertNotIn('permission',public)
        self.assertEqual(operator.permission_facts(public)['decision'],'UNKNOWN')
        self.assertEqual(operator.permission_facts(public)['action_authority'],'NONE')

    def test_legacy_submit_result_view_preserves_native_authority_fallback(self):
        command=self.command('KEY',title='',text='Space')
        legacy=operator.make_result(command,ok=True,reason_code='KEYED')
        legacy.pop('command_fingerprint',None)
        real=operator._write_exclusive
        def legacy_reply(path,data):
            real(path,data)
            if path.name==operator.COMMAND_NAME:
                self.assertIsNotNone(operator.take_command(allow_window_target=True,allow_dialog_navigation=True))
                operator.write_result(legacy)
        with patch.object(operator,'_write_exclusive',side_effect=legacy_reply):
            public=operator.submit(command,timeout=1)
        self.assertEqual(public,legacy);self.assertNotIn('permission',public)
        self.assertEqual(operator.permission_facts(public)['decision'],'UNKNOWN')
        view=workbench_registry.tool_result_view('desktop','KEY',public,repo_root=PROJECT)
        self.assertEqual(view['native_result'],legacy)
        self.assertEqual(view['permission']['native_report']['kind'],'NATIVE_AUTHORITY_FIELDS')
        self.assertEqual(view['permission']['evaluation'],'NOT_EVALUATED')
        # A supplied malformed field is sanitized, not returned as forged facts.
        command=dict(command,command_id=command['command_id']+'-malformed')
        legacy=operator.make_result(command,ok=True,reason_code='KEYED')
        legacy['permission']={'decision':'FORGED','action_authority':'TASK_SCOPED'}
        with patch.object(operator,'_write_exclusive',side_effect=legacy_reply):
            public=operator.submit(command,timeout=1)
        self.assertEqual(public['permission']['decision'],'UNKNOWN')
        self.assertEqual(public['permission']['action_authority'],'NONE')
        self.assertEqual(json.loads((self.operator_root/operator.RESULT_NAME).read_text())['permission'],legacy['permission'])

    def test_exact_payment_guard_records_only_historical_verified_admission(self):
        from backend import task_scoped_action_grant as grants
        self.main_input();component=QQmlComponent(self.engine)
        component.setData(b"""import QtQuick
import QtQuick.Controls
Item {objectName:"localTestnetPaymentPopup";width:300;height:180;property var surfaceHost:null
 TextField {objectName:"testPaymentRecipient";x:20;y:20;width:180;height:40}}
""",QUrl('file:///owned-payment-guard.qml'))
        owner=component.create();self.assertIsNotNone(owner)
        owner.setParent(self.main.contentItem());owner.setParentItem(self.main.contentItem())
        owner.setProperty('surfaceHost',self.host)
        authorization=dict(schema=grants.AUTHORIZATION_SCHEMA,authority=grants.ACTION_AUTHORITY,
            general_action_authority=grants.GENERAL_ACTION_AUTHORITY,action_authority=grants.ACTION_AUTHORITY,
            scope_authority=grants.SCOPE_AUTHORITY,grant_status='ACTIVE',task_id='task-owned-permission-fixture',
            pending_id='pending-owned-permission-fixture',grant_sha256='1'*64,effect='desktop.click',
            target_object_id='local.dagoblin.gui_full_cli_payment_plan',target_source_revision='2'*64)
        authorization['authorization_sha256']=grants._sha(authorization)
        authorization=grants.validate_authorization(authorization)
        # Trusted getter boundary is an inert stand-in, matching existing guard
        # fixtures. No grant/approval record, wallet operation or provider exists.
        live=[authorization];del self.host._desk_payment_target;self.host._gpt_tui_busy=lambda:True
        with patch.object(grants,'runtime_authorize_effect',side_effect=lambda effect:copy.deepcopy(live[0])):
            result=self.run_command('CLICK',title='',name='testPaymentRecipient',task_scoped_authorization=authorization)
            self.assertTrue(result['ok'],result['reason_code'])
            self.facts(result,'COMPLETED',task='VERIFIED_AT_ADMISSION')
            result=self.run_command('CLICK',title='',name='testPaymentRecipient',task_scoped_authorization=authorization,
                during=lambda:live.__setitem__(0,None))
        self.assertFalse(result['ok']);self.assertEqual(result['reason_code'],'TARGET_CHANGED')
        self.facts(result,'REJECTED_AFTER_ADMISSION',task='VERIFIED_AT_ADMISSION')

    def test_testnet_proposal_is_a_request_not_an_execution_grant(self):
        self.host._tui_chat_line_handler=lambda *args:None
        self.host._testnet_plan_approval_handler=lambda path:dict(status='APPROVAL_REQUIRED',summary='Owned pending proposal')
        result=self.run_command('REQUEST_TESTNET_APPROVAL',title='',plan_path=str(self.budget.path/'owned-plan.json'))
        self.assertTrue(result['ok']);self.assertEqual(result['reason_code'],'APPROVAL_REQUIRED')
        self.facts(result,'COMPLETED','APPROVAL_REQUEST')

    def test_malformed_or_parent_mismatched_facts_are_unknown(self):
        result=self.run_command('FIND',title='',text='mainButton');self.facts(result,'COMPLETED','OBSERVATION')
        variants=[None,[],dict(result,action=[]),dict(result,ok=False),dict(result,completion_uncertain=True),
            dict(result,reason_code='DESKTOP_COMMAND_INDETERMINATE')]
        for field,value in [('action_authority','TASK_SCOPED'),('decision','REJECTED_BEFORE_ADMISSION'),
                            ('effect_class','INPUT_EFFECT'),('task_authorization','VERIFIED_AT_ADMISSION'),
                            ('restriction',{}),('extra','unsafe')]:
            variants.append(dict(result,permission=dict(result['permission'],**{field:value})))
        for variant in variants:
            with self.subTest(kind=type(variant).__name__):
                facts=operator.permission_facts(variant)
                self.assertEqual(facts['decision'],'UNKNOWN');self.assertEqual(facts['action_authority'],'NONE')
