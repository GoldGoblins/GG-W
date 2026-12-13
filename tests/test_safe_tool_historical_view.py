"""Persisted native execution receipts through the real historical view."""
import copy,json,unittest
from pathlib import Path
from backend import workbench_registry as registry,safe_tool_contract as contract
from backend import action_task_continuity as continuity
from backend.control_plane_contract import TaskLedger
from tests import test_safe_tool_permission_receipts as safe_fixture

ROOT=safe_fixture.ROOT

class SafeToolHistoricalViewTests(unittest.TestCase):
    setUp=safe_fixture.PermissionReceiptTests.setUp
    producer=safe_fixture.PermissionReceiptTests.producer
    finish=safe_fixture.PermissionReceiptTests.finish

    def restore(self,pending):
        root=self.budget.path/'ledger';ledger=TaskLedger(root)
        record=continuity.record_action_completion(ledger,pending)
        fresh=TaskLedger(root);record=fresh.get(record['task_id'])
        receipt=fresh.get_object(record['evidence_sha256'])['execution_receipt']
        self.assertFalse(continuity.replay_reusable(record['action_replay_state']))
        return receipt

    def view(self,receipt,operation='READ',adapter='safe-tools'):
        return registry.tool_result_view(adapter,operation,receipt,repo_root=ROOT)

    def assert_non_authoritative(self,view):
        self.assertEqual(view['permission']['evaluation'],'NOT_EVALUATED')
        self.assertEqual(view['permission']['action_authority'],'NONE')
        self.assertEqual(view['permission']['provenance'],'CALLER_SUPPLIED_NATIVE_RESULT')
        self.assertEqual(view['operation_binding']['provenance'],'CALLER_SUPPLIED_NATIVE_RESULT')
        self.assertNotEqual(view['operation_binding']['status'],'VERIFIED')

    def test_real_native_finish_persist_restore_and_view_are_historical_and_unchanged(self):
        pending,response,_,_=self.finish();receipt=self.restore(pending)
        before=json.dumps(receipt,sort_keys=True,separators=(',',':'))
        view=self.view(receipt);report=view['permission']['native_report']
        self.assertEqual(report['kind'],'HISTORICAL_PERMISSION_EVIDENCE')
        self.assertEqual(report['fields'],contract.receipt_permission_evidence(receipt))
        self.assertEqual(report['fields']['status'],'RECORDED')
        self.assertEqual(report['fields']['current_authority'],'NOT_REVALIDATED')
        self.assertEqual(view['operation_binding']['status'],'DECLARED_MATCH')
        self.assert_non_authoritative(view)
        self.assertEqual(json.dumps(view['native_result'],sort_keys=True,separators=(',',':')),before)
        self.assertEqual(json.dumps(receipt,sort_keys=True,separators=(',',':')),before)
        report['fields']['authority']='OWNED_LATER_CHANGE'
        self.assertEqual(self.view(receipt)['permission']['native_report']['fields']['authority'],contract.AUTHORITY)
        self.assertEqual(receipt['permission_evidence']['authority'],contract.AUTHORITY)
        projection=json.dumps(self.view(receipt)['permission']['native_report'])
        for private in ('request_id','sha256','evidence_path','grant_sha256','PRIVATE_PARENT_MARKER'):
            self.assertNotIn(private,projection)

    def test_malformed_stopped_or_parent_mismatched_facts_are_unknown_unverified(self):
        pending,_,_,_=self.finish();receipt=self.restore(pending)
        variants=[dict(receipt,permission_evidence=None),dict(receipt,permission_evidence=[]),
            dict(receipt,result='ACTION_STOPPED',action_executed=False),dict(receipt,action_executed=False),
            dict(receipt,backend='HOST_GIT_FIXED_ARGV'),dict(receipt,network='ALLOWED'),dict(receipt,sudo='YES'),
            dict(receipt,model_inference=True),dict(receipt,permission_evidence=dict(receipt['permission_evidence'],profile='RUN')),
            dict(receipt,permission_evidence=dict(receipt['permission_evidence'],extra='PRIVATE_PARENT_MARKER'))]
        for value in variants:
            value['private_details']={'path':'PRIVATE_PARENT_MARKER','grant':'PRIVATE_PARENT_MARKER'}
            original=copy.deepcopy(value)
            with self.subTest(kind=type(value['permission_evidence']).__name__):
                view=self.view(value);self.assert_non_authoritative(view)
                self.assertEqual(view['permission']['native_report']['kind'],'HISTORICAL_PERMISSION_EVIDENCE')
                self.assertEqual(view['permission']['native_report']['fields']['status'],'UNKNOWN')
                self.assertEqual(view['permission']['native_report']['fields']['authority'],'UNKNOWN')
                self.assertEqual(view['operation_binding']['status'],'NOT_VERIFIED')
                self.assertEqual(view['permission']['operation_binding'],'NOT_VERIFIED')
                self.assertNotIn('PRIVATE_PARENT_MARKER',json.dumps(view['permission']['native_report']))
                self.assertEqual(view['native_result'],original);self.assertEqual(value,original)

    def test_requested_profile_mismatch_keeps_mismatch_and_unknown_facts(self):
        pending,_,_,_=self.finish();receipt=self.restore(pending)
        view=self.view(receipt,operation='RUN');self.assert_non_authoritative(view)
        self.assertEqual(view['operation_binding']['status'],'MISMATCH')
        self.assertEqual(view['permission']['operation_binding'],'MISMATCH')
        self.assertEqual(view['permission']['native_report']['fields']['status'],'UNKNOWN')
        self.assertEqual(view['native_result'],receipt)

    def test_validated_native_block_survives_ledger_as_known_historical_failure(self):
        pending,_,_,_=self.finish(change=lambda value:value.update(status='BLOCK'))
        receipt=self.restore(pending);view=self.view(receipt);self.assert_non_authoritative(view)
        self.assertEqual(receipt['result'],'ACTION_EXECUTION_FAILED');self.assertFalse(receipt['action_executed'])
        report=view['permission']['native_report']
        self.assertEqual(report['kind'],'HISTORICAL_PERMISSION_EVIDENCE')
        self.assertEqual(report['fields']['status'],'RECORDED')
        self.assertEqual(report['fields']['response_status'],'BLOCK')
        self.assertEqual(report['fields']['current_authority'],'NOT_REVALIDATED')
        self.assertEqual(view['native_result'],receipt)

    def test_legacy_absence_and_native_response_branches_keep_existing_behavior(self):
        pending,_,_,_=self.finish();receipt=self.restore(pending)
        legacy=copy.deepcopy(receipt);legacy.pop('permission_evidence')
        view=self.view(legacy)
        self.assertEqual(view['permission']['report_status'],'NOT_REPORTED')
        self.assertIsNone(view['permission']['native_report']);self.assertEqual(view['native_result'],legacy)
        self.assertNotIn('permission_evidence',view['native_result'])
        native_authority=dict(legacy,action_authority='NONE',general_action_authority='NONE',scope_authority='NONE')
        self.assertEqual(self.view(native_authority)['permission']['native_report']['kind'],'NATIVE_AUTHORITY_FIELDS')
        _,_,response,_=self.producer()
        native_view=self.view(response);self.assert_non_authoritative(native_view)
        self.assertEqual(native_view['permission']['native_report']['kind'],'NATIVE_EVIDENCE')
        self.assertEqual(native_view['native_result'],response)
        contract.validate_response(native_view['native_result'],response['request_id'],response['profile'])
        # The extension name on a different parent schema cannot select this
        # historical action-receipt branch or mutate its original native data.
        response=dict(response,permission_evidence=receipt['permission_evidence'])
        self.assertEqual(self.view(response)['permission']['native_report']['kind'],'NATIVE_EVIDENCE')
