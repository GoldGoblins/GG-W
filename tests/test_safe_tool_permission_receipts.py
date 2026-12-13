"""Native producer -> receipt -> fresh ledger -> actual consumer regression."""
from __future__ import annotations
import ast,copy,hashlib,importlib.util,json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from backend import safe_tool_contract as contract
from backend import action_execution_safe_tool_adapter as adapter
from backend import action_effect_observer,action_effect_recovery,action_done_when
from backend import action_task_continuity as continuity
from backend.control_plane_contract import TaskLedger
from backend.test_artifact_budget import ArtifactBudget
from tests.test_d69_action_effect_observer import fixture as observer_fixture
from tests.test_d71_action_done_when import fixture as consumer_fixture

ROOT=Path(os.environ.get('GG_RECEIPT_SOURCE_ROOT',Path(__file__).resolve().parents[1]))

class PermissionReceiptTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__();self.addCleanup(self.budget.__exit__,None,None,None)

    def producer(self):
        intent,eligibility,old_response,workspace=observer_fixture()
        intent=dict(consumer_fixture()['action_intent'],**intent,
            capability_contract_sha256='1'*64,capability_execution_revision_sha256='2'*64,
            capability_metadata_sha256='3'*64)
        request=contract.validate_request(dict(schema=contract.REQUEST_SCHEMA,
            request_id='tool-'+'c'*32,profile='READ',arguments={'path':'projects/gg-ai-desktop/'+workspace['source_path']}))
        tree=ast.parse((ROOT/'backend/safe_tool_runner.py').read_text(encoding='utf-8'))
        function=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='_response')
        scope=dict(Any=object,contract=contract,PROCESS_OUTPUT_MAX_BYTES=32768,
                   _sha256=lambda value:hashlib.sha256(value).hexdigest())
        exec(compile(ast.Module(body=[function],type_ignores=[]),'<actual native SafeTools producer>','exec'),scope)
        response=scope['_response'](request,status='PASS',output=old_response['output'],backend='IN_PROCESS_TRACKED_READ')
        eligibility=adapter.action_execution_eligibility._decision(intent=intent,
            target_source_path=workspace['source_path'],request_capture_sha256='4'*64,
            approval_scope_revision='5'*64,mandate_assertion_sha256='6'*64,manifest_sha256='7'*64,
            result='EXECUTION_ELIGIBLE',reason_code='OWNED_RESPONSE_FINISH_FIXTURE',safe_tool_request=request,
            safe_tool_request_sha256=hashlib.sha256(contract.canonical_request_json(request).encode()).hexdigest())
        return intent,eligibility,response,workspace

    def finish(self,*,change=None,exit_code=0,stopped=False):
        intent,eligibility,response,workspace=self.producer()
        evidence=self.budget.path/'evidence';evidence.mkdir()
        request=eligibility['safe_tool_request'];request_path=self.budget.path/'request.json'
        request_path.write_text(contract.canonical_request_json(request),encoding='utf-8')
        (evidence/'request.json').write_text(contract.canonical_request_json(request),encoding='utf-8')
        if change:change(response)
        response_path=evidence/'response.json'
        before=json.dumps(response,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
        response_path.write_bytes(before)
        value=consumer_fixture();value['action_intent'].update(intent)
        value.update(execution_receipt=None,actual_effect_observation=None,action_effect_recovery=None)
        pending=dict(value,pending_id='owned-receipt',user_text='Inspect the owned local source.',
            context_reference='@current',workspace_object_id=workspace['object_id'],status='EXECUTION_RUNNING',
            execution_state='DISPATCHED',execution_eligibility=eligibility,
            permission_evidence={'authority':'CALLER_MUST_NOT_PROMOTE'})
        state=dict(kind='mandated_tool',evidence=str(evidence),request_path=str(request_path),
            request_id=request['request_id'],profile='READ',context='@current',workspace=workspace['object_id'],
            pending_id=pending['pending_id'],eligibility_binding_sha256=eligibility['eligibility_binding_sha256'],
            safe_tool_request_sha256=hashlib.sha256(contract.canonical_request_json(request).encode()).hexdigest())
        if stopped:state['stop_requested']='1'
        process=SimpleNamespace(readAllStandardError=lambda:b'',deleteLater=lambda:None)
        calls=[]
        self.messages=[]
        host=SimpleNamespace(_process=process,_state=state,_pending_mandates={pending['pending_id']:pending},
            _append=lambda *args:self.messages.append(args),_set_bridge_activity=lambda *args:None,_mark_stopped=lambda *args:calls.append('stopped'))
        # This is inert receipt data, not a grant or approver. No dispatch or
        # provider is started. All existing response/eligibility/effect/completion
        # validators remain real and validate the captured owned request.
        adapter.eligible_tool_finished(host,exit_code,None,resolve_workspace_context_fn=lambda _:dict(workspace))
        self.assertEqual(response_path.read_bytes(),before,'native v1 response bytes changed')
        self.assertIsNone(host._process);self.assertIsNone(host._state)
        self.budget.check_budget()
        return pending,response,workspace,calls

    def test_validated_native_permission_survives_fresh_ledger_and_actual_consumer(self):
        pending,response,workspace,_=self.finish()
        self.assertEqual(pending['execution_state'],'CONSUMED_PASS',pending['execution_receipt']['reason_code'])
        receipt=pending['execution_receipt'];expected=contract.permission_evidence(response)
        self.assertEqual(receipt['schema'],'gg.action-execution-result.v1')
        self.assertEqual(receipt['permission_evidence'],expected)
        self.assertEqual(expected['current_authority'],'NOT_REVALIDATED')
        self.assertEqual(set(expected),{'schema','status','provenance','response_status','profile','current_authority','authority',
            'effect_class','network_authority','persistent_write_authority','backend'})
        self.assertEqual(pending['actual_effect_observation']['result'],'MATCH')
        self.assertIsNotNone(pending['action_effect_recovery'],self.messages)
        self.assertEqual(pending['action_effect_recovery']['new_action_authority_granted'],False)
        self.assertIn('action_done_when',pending,self.messages)
        self.assertEqual(pending['action_done_when']['result'],'EVIDENCE_REQUIRED')
        ledger_root=self.budget.path/'ledger';ledger=TaskLedger(ledger_root)
        record=continuity.record_action_completion(ledger,pending)
        restored_ledger=TaskLedger(ledger_root)
        restored=restored_ledger.get(record['task_id'])
        payload=restored_ledger.get_object(restored['evidence_sha256'])
        restored_receipt=payload['execution_receipt']
        self.assertEqual(restored_receipt,receipt)
        self.assertFalse(continuity.replay_reusable(restored['action_replay_state']))
        projected=contract.receipt_permission_evidence(restored_receipt)
        self.assertEqual(projected,expected)
        before=json.dumps(restored_receipt,sort_keys=True)
        result=action_done_when.evaluate_action_done_when(action_intent=pending['action_intent'],
            evaluation_context=pending['evaluation_context'],execution_receipt=restored_receipt,
            actual_effect_observation=pending['actual_effect_observation'],
            action_effect_recovery=pending['action_effect_recovery'],semantic_evidence=None)
        self.assertEqual(result,pending['action_done_when'])
        self.assertEqual(json.dumps(restored_receipt,sort_keys=True),before)
        projected['authority']='LOCAL_TEST_MUTATION'
        self.assertEqual(contract.receipt_permission_evidence(restored_receipt),expected)
        self.assertNotIn('output_sha256',expected);self.assertNotIn('request_id',expected)

    def test_bad_native_permission_cannot_be_promoted_from_caller_or_raw_response(self):
        pending,response,_,_=self.finish(change=lambda value:value['evidence'].update(authority='TASK_SCOPED'))
        self.assertEqual(pending['execution_state'],'CONSUMED_FAILED')
        projection=contract.receipt_permission_evidence(pending['execution_receipt'])
        self.assertEqual(projection['status'],'UNKNOWN');self.assertEqual(projection['authority'],'UNKNOWN')
        self.assertEqual(projection['current_authority'],'NOT_REVALIDATED')
        self.assertNotIn('NO_EFFECT',projection.values())
        self.assertIsNone(pending.get('actual_effect_observation'))

    def test_failed_runner_has_unknown_snapshot_without_invented_no_effect(self):
        pending,_,_,_=self.finish(exit_code=7)
        self.assertEqual(pending['execution_state'],'CONSUMED_FAILED')
        self.assertEqual(contract.receipt_permission_evidence(pending['execution_receipt'])['status'],'UNKNOWN')
        self.assertNotIn('NO_EFFECT',pending['execution_receipt']['permission_evidence'].values())

    def test_validated_block_response_keeps_its_native_facts_on_failed_receipt(self):
        pending,response,_,_=self.finish(change=lambda value:value.update(status='BLOCK'))
        self.assertEqual(pending['execution_state'],'CONSUMED_FAILED')
        evidence=contract.receipt_permission_evidence(pending['execution_receipt'])
        self.assertEqual(evidence,contract.permission_evidence(response))
        self.assertEqual(evidence['response_status'],'BLOCK')
        self.assertEqual(evidence['current_authority'],'NOT_REVALIDATED')
        self.assertIsNone(pending['actual_effect_observation'])

    def test_stopped_runner_snapshot_is_unknown_and_existing_stop_semantics_remain(self):
        pending,_,_,calls=self.finish(stopped=True)
        self.assertEqual(calls,['stopped']);self.assertEqual(pending['execution_state'],'CONSUMED_STOPPED')
        self.assertEqual(contract.receipt_permission_evidence(pending['execution_receipt'])['status'],'UNKNOWN')
        self.assertNotIn('NO_EFFECT',pending['execution_receipt']['permission_evidence'].values())

    def test_legacy_and_malformed_receipts_stay_unknown_with_no_new_authority(self):
        legacy={'schema':'gg.action-execution-result.v1','result':'ACTION_EXECUTED',
                'network':'NONE','action_executed':True,'risk_class':'GREEN','action_authority':'TASK_SCOPED'}
        unknown=contract.receipt_permission_evidence(legacy)
        self.assertEqual(unknown['status'],'UNKNOWN');self.assertEqual(unknown['authority'],'UNKNOWN')
        _,_,response,_=self.producer();good=contract.permission_evidence(response)
        variants=[None,[],{'schema':'wrong','permission_evidence':good}]
        for field,value in [('backend',[]),('authority','TASK_SCOPED'),('current_authority','VALID'),
                            ('network_authority','ALLOWED'),('status','UNKNOWN'),('extra','unsafe')]:
            variants.append(dict(legacy,permission_evidence=dict(good,**{field:value})))
        for receipt in variants:
            with self.subTest(receipt_type=type(receipt).__name__):
                self.assertEqual(contract.receipt_permission_evidence(receipt),unknown)
        self.assertNotIn('permission_evidence',legacy)

    def test_copied_snapshot_cannot_change_parent_outcome_or_backend(self):
        _,_,response,_=self.producer();snapshot=contract.permission_evidence(response)
        receipt=dict(schema='gg.action-execution-result.v1',result='ACTION_EXECUTED',action_executed=True,
            actual_effect_verified=True,profile='READ',backend='IN_PROCESS_TRACKED_READ',network='NONE',
            sudo='NO',model_inference=False,permission_evidence=snapshot)
        self.assertEqual(contract.receipt_permission_evidence(receipt),snapshot)
        for fields in [dict(result='ACTION_STOPPED',action_executed=False),dict(action_executed=False),
                       dict(result='ACTION_EXECUTION_FAILED'),dict(backend='HOST_GIT_FIXED_ARGV'),
                       dict(profile='RUN'),dict(network='ALLOWED'),dict(sudo='YES'),dict(model_inference=True)]:
            with self.subTest(fields=fields):
                self.assertEqual(contract.receipt_permission_evidence(dict(receipt,**fields))['status'],'UNKNOWN')

    def test_native_v1_schema_and_existing_backends_remain_strict(self):
        _,_,response,_=self.producer()
        expected={'schema','request_id','status','profile','output','evidence'}
        self.assertEqual(set(response),expected)
        for backend in contract.RESPONSE_BACKENDS:
            value=copy.deepcopy(response);value['evidence']['backend']=backend
            checked=contract.validate_response(value,value['request_id'],value['profile'])
            self.assertEqual(checked,value)
        wrong=dict(response,permission_evidence=contract.permission_evidence(response))
        with self.assertRaises(ValueError):contract.validate_response(wrong,response['request_id'],response['profile'])
        for field in ('request_id','profile'):
            with self.assertRaises(ValueError):contract.permission_evidence(dict(response,**{field:None}))
