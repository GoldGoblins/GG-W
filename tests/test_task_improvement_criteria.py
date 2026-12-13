"""Task criteria survive verified source/continuity and never grant effects."""
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]


def criteria():
    return [dict(id=kind, dimension=kind, requirement=property_, recipe=recipe, expected=expected)
            for kind, property_, recipe, expected in (
                ('appearance', 'Keep the selected theme', 'Capture the same title and compare fixed color/geometry', 'Same theme and title geometry'),
                ('simulation', 'Recover the simulated interrupted task', 'Run the owned interrupted fixture twice', 'One complete simulated result'),
                ('behavior', 'Real save survives restart', 'Save the owned note, restart the normal app and reopen it', 'Exact real saved note remains'))]


class ImprovementCriteriaTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        outer = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-criteria-'))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(outer)))
        roots = {'GG_DESKTOP_STATE_ROOT':'state', 'GG_DESKTOP_DATA_ROOT':'data',
                 'GG_DATA_HOME':'datahome', 'GG_USER_HOME':'home', 'GG_USER_CODEX_HOME':'codex',
                 'GG_LONG_MEMORY_ROOT':'memory', 'GG_RESEARCH_DESK_ROOT':'research',
                 'GG_RUNTIME_DIR':'runtime'}
        self.contexts.enter_context(patch.dict(os.environ, {**{key:str(self.budget.path/name) for key,name in roots.items()},
                                                             'TEMP':str(self.budget.path), 'TMP':str(self.budget.path),
                                                             'PYTHONDONTWRITEBYTECODE':'1'}))
        self.C = importlib.import_module('backend.action_task_continuity')
        self.K = importlib.import_module('backend.control_plane_contract')
        self.W = importlib.import_module('main')
        self.D = importlib.import_module('backend.action_done_when')
        self.S = importlib.import_module('backend.semantic_closure')
        self.ledger = self.K.TaskLedger(self.budget.path/'ledger')
        self.messages = []
        self.host = SimpleNamespace(_task_ledger=self.ledger, _root=SimpleNamespace(property=lambda _name:'GROK_TUI'),
                                    _pending_mandates={}, _live_mandate_store=None, _active=lambda:False,
                                    _dispatch_visual_command=lambda *args,**kwargs:False,
                                    _append=lambda *args:self.messages.append(args))
        self.host._control_criteria=lambda *args:self.W.ChatBridge._control_criteria(self.host,*args)
        self.host._submit_control=lambda *args:self.W.ChatBridge._submit_control(self.host,*args)
        self.goal = 'Improve the original task while keeping its theme'
        self.workspace = self.W._chat_identity_workspace_context('ws.file.context-composer')

    def tearDown(self):
        self.budget.check_budget()

    def build(self, workspace=None):
        mandate, intent = self.W.ChatBridge._build_chat_native_mandate(
            self.host, user_text=self.goal, chat_scope=dict(risk_class='YELLOW', external=False),
            workspace_context=workspace or self.workspace)
        from tests.test_d72_task_continuity import pending
        value = pending()
        value.update(user_text=self.goal, action_intent=intent, evaluation_context=mandate['evaluation_context'],
                     workspace_object_id=self.workspace['object_id'], mandate_result=mandate)
        return value, mandate

    def capture_raw(self, workspace=None):
        pending, mandate = self.build(workspace)
        record=self.C.capture_action_task(self.ledger, pending)
        self.host._pending_mandates={record['task_id']:pending}
        return record,pending,mandate

    def install(self, definitions=None, goal=None):
        command='/criteria '+json.dumps(dict(goal=goal or self.goal,criteria=definitions if definitions is not None else criteria()))
        self.W.ChatBridge.submit(self.host,command,'@current',self.workspace['object_id'])
        self.assertEqual(self.messages[-1][0], 'GG CONTROL', self.messages[-1])
        return self.messages[-1][2]

    def capture(self, workspace=None):
        if not self.ledger.all():
            self.capture_raw()
            self.install()
        return self.capture_raw(workspace)

    def test_actual_chat_ingress_persists_source_and_inspect_without_changing_grants(self):
        record, value, mandate = self.capture()
        self.assertEqual(mandate['evaluation_context']['source_envelope']['ready_core']['improvement_criteria'], criteria())
        source = self.ledger.get_object(record['mandate_sha256'])
        self.assertEqual(source['evaluation_context']['source_envelope']['ready_core']['improvement_criteria'], criteria())
        self.assertEqual(self.C.task_improvement_criteria(self.ledger, record), criteria())
        fake = SimpleNamespace(_task_ledger=self.ledger, _task_record=self.ledger.get, _next_task_step=lambda _record:'ACTION_REVALIDATION_REQUIRED')
        text = self.W.ChatBridge._control_status(fake, record['task_id'])
        for criterion in criteria():
            for field in ('dimension','requirement','recipe','expected'):
                self.assertIn(criterion[field], text)
        self.assertEqual(record['action_replay_state'], 'UNUSED')
        self.assertEqual(record['grant_sha256'], '')
        self.assertEqual(mandate['action_authority'], 'NONE')
        self.assertIsNone(value['approval_receipt'])

    def test_definition_change_changes_action_and_approval_binding(self):
        first, first_mandate = self.build()
        self.capture()
        first,first_mandate=self.build()
        definitions=criteria();definitions[2]['expected']='A different explicitly chosen real outcome'
        self.install(definitions)
        second, second_mandate = self.build()
        self.assertNotEqual(first['action_intent']['binding_sha256'], second['action_intent']['binding_sha256'])
        self.assertNotEqual(first_mandate['approval_request']['approval_scope_revision'], second_mandate['approval_request']['approval_scope_revision'])

    def test_fresh_process_inspect_resume_preserves_three_dimensions_and_no_replay(self):
        record, _, _ = self.capture()
        code = '''import json,sys
from pathlib import Path
from types import SimpleNamespace
from backend.control_plane_contract import TaskLedger
from backend.action_task_continuity import task_improvement_criteria,capture_action_task,record_action_approval
from main import ChatBridge,_chat_identity_workspace_context
ledger=TaskLedger(Path(sys.argv[1])); record=ledger.get(sys.argv[2])
host=SimpleNamespace(_task_ledger=ledger,_task_record=ledger.get,_next_task_step=lambda r:'ACTION_REVALIDATION_REQUIRED')
report=dict(criteria=task_improvement_criteria(ledger,record),inspect=ChatBridge._control_status(host,sys.argv[2]),resume=ChatBridge._resume_task(host,sys.argv[2],'@current','ws.file.context-composer'),replay=record['action_replay_state'],count=len(ledger.all()))
host._pending_mandates={};host._root=SimpleNamespace(property=lambda name:'GPT_TUI')
mandate,intent=ChatBridge._build_chat_native_mandate(host,user_text=record['goal'],chat_scope=dict(risk_class='YELLOW',external=False),workspace_context=_chat_identity_workspace_context('ws.file.context-composer'))
from tests.test_d72_task_continuity import pending
value=pending();value.update(user_text=record['goal'],action_intent=intent,evaluation_context=mandate['evaluation_context'],workspace_object_id='ws.file.context-composer')
fresh=capture_action_task(ledger,value)
report.update(ordinary_capture_criteria=task_improvement_criteria(ledger,fresh),new_gate=fresh['status'],grant_empty=fresh['grant_sha256']=='')
prompts=[];host._resident_chat=SimpleNamespace(submit=lambda request,*args:prompts.append(request['prompt']));host._append=lambda *args:None
value['status']='APPROVED_VALID';record_action_approval(ledger,value)
ChatBridge._dispatch_approved_chat_task(host,pending=value,context_reference='@current',workspace_object_id='ws.file.context-composer')
report['motor_prompt']=prompts[0]
print(json.dumps(report,ensure_ascii=False))
'''
        child = subprocess.run([sys.executable,'-X','utf8','-B','-c',code,str(self.ledger.root),record['task_id']],
                               cwd=PROJECT, env=dict(os.environ), capture_output=True, text=True, encoding='utf-8',
                               timeout=20, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertEqual(child.returncode, 0, child.stderr[-1500:])
        result = json.loads(child.stdout)
        self.assertEqual(result['criteria'], criteria())
        self.assertEqual(result['replay'], 'RESTART_BLOCKED')
        self.assertEqual(result['count'], 2)
        self.assertIn('REPLAY=FORBIDDEN', result['resume'])
        self.assertIn('NEW_TASK_ID=NONE', result['resume'])
        self.assertIn('Save the owned note', result['inspect'])
        self.assertIn('Save the owned note', result['resume'])
        self.assertEqual(result['ordinary_capture_criteria'],criteria())
        self.assertEqual(result['new_gate'],'WAITING_FOR_USER')
        self.assertTrue(result['grant_empty'])
        self.assertIn('Save the owned note',result['motor_prompt'])

    def test_repeated_restart_and_new_motor_prompt_keep_exact_recipes(self):
        record, value, _ = self.capture()
        for _ in range(3):
            self.ledger = self.K.TaskLedger(self.ledger.root)
            record = self.ledger.get(record['task_id'])
            self.assertEqual(self.C.task_improvement_criteria(self.ledger, record), criteria())
        captured = []
        for index,motor in enumerate(('GPT_TUI','GROK_TUI')):
            workspace = dict(self.workspace, sha256=('d' if index == 0 else 'e')*64)
            self.host._task_ledger=self.ledger
            self.host._pending_mandates={}
            new_record, value, _ = self.capture(workspace)
            self.assertNotEqual(new_record['task_id'], record['task_id'])
            self.assertEqual(new_record['action_replay_state'], 'UNUSED')
            value['status'] = 'APPROVED_VALID'
            self.C.record_action_approval(self.ledger, value)
            fake = SimpleNamespace(_task_ledger=self.ledger,
                                   _root=SimpleNamespace(property=lambda _name,motor=motor:motor),
                                   _resident_chat=SimpleNamespace(submit=lambda request,*args:captured.append(request['prompt'])),
                                   _append=lambda *args:None)
            self.W.ChatBridge._dispatch_approved_chat_task(fake,pending=value,
                context_reference='@current',workspace_object_id=self.workspace['object_id'])
            self.assertIn('Save the owned note', captured[-1])
            self.assertIn('simulation does not prove actual behavior', captured[-1])
        self.assertEqual(len(captured), 2)

    def test_explicit_same_goal_continuation_inherits_definitions_only(self):
        parent, _, _ = self.capture()
        metadata = dict(self.workspace, sha256='d'*64)
        self.host._pending_mandates={}
        child, pending, _ = self.capture(metadata)
        self.assertNotEqual(child['task_id'], parent['task_id'])
        self.assertEqual(self.C.task_improvement_criteria(self.ledger, child), criteria())
        self.assertEqual(child['status'], 'WAITING_FOR_USER')
        self.assertEqual(child['action_replay_state'], 'UNUSED')
        self.assertEqual(child['grant_sha256'], '')
        self.assertIsNone(pending['approval_receipt'])

    def test_continuation_rejects_wrong_goal_target_version_and_definition(self):
        parent, _, _ = self.capture()
        reference = self.C.improvement_criteria_reference(self.ledger, parent['task_id'])
        for field,value in (('goal','another goal'),('workspace_object_id','ws.other'),('revision','e'*64)):
            ready = dict(goal=self.goal,criteria_from_task=deepcopy(reference))
            target = self.workspace['object_id']
            if field=='workspace_object_id':target=value
            elif field=='revision':ready['criteria_from_task']['revision']=value
            else:ready[field]=value
            with self.assertRaises(self.C.ActionTaskContinuityError):
                self.C.prepare_improvement_criteria(self.ledger, ready, workspace_object_id=target)
        ready = dict(goal=self.goal,criteria_from_task=reference,improvement_criteria=criteria())
        ready['improvement_criteria'][0]['expected']='Changed'
        with self.assertRaisesRegex(self.C.ActionTaskContinuityError,'CONTINUATION_DRIFT'):
            self.C.prepare_improvement_criteria(self.ledger,ready,workspace_object_id=self.workspace['object_id'])

    def test_unlinked_task_does_not_infer_criteria_from_same_goal(self):
        self.capture_raw()
        workspace = dict(self.workspace,sha256='d'*64)
        record, _, _ = self.capture_raw(workspace)
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,record), [])

    def test_invalid_definitions_reject_before_publication_and_return_owned_data(self):
        original = criteria()
        parsed = self.C.validate_improvement_criteria(original)
        parsed[0]['recipe']='mutated'
        self.assertNotEqual(parsed, original)
        invalid = []
        for key,value in (('dimension','all'),('recipe',''),('expected','x'*2049)):
            item=criteria();item[0][key]=value;invalid.append(item)
        invalid.extend([criteria()+[criteria()[0]],criteria()*11,{'appearance':'yes'}])
        for value in invalid:
            with self.assertRaises(self.C.ActionTaskContinuityError):self.C.validate_improvement_criteria(value)
        self.assertEqual(self.ledger.all(), [])
        self.assertEqual(list(self.ledger.objects_root.iterdir()), [])

    def test_orchestrator_ingress_preserves_typed_data_and_legacy_criteria(self):
        from backend.orchestrator_ingress import prepare_or_block
        from tests.test_d71_action_done_when import fixture
        envelope = fixture()['evaluation_context']['source_envelope']
        envelope['ready_core']['improvement_criteria']=criteria()
        result=prepare_or_block(envelope=envelope,verified_context=dict(source_path='fixture',object_id='ws.file.context-composer',sha256='c'*64))
        self.assertEqual(result['task_seed']['ready_core']['improvement_criteria'],criteria())
        self.assertEqual(result['task_seed']['ready_core']['acceptance_criteria'],envelope['ready_core']['acceptance_criteria'])
        self.assertEqual(result['action_authority'],'NONE')

    def proof(self,request):
        return self.S.SemanticEvidence(request_sha256=self.S.digest_json(request),source_sha256=request['source_sha256'],
            semantic_contract_sha256=request['semantic_contract_sha256'],status='PASS',verifier_class='TASK_SPECIFIC_VERIFIER',
            verifier_id='fixture-reviewed-criterion',proof_sha256='f'*64,limitation='Synthetic contract fixture')

    def evaluate(self, data, **kwargs):
        return self.D.evaluate_action_done_when(**deepcopy(data),**kwargs)

    def typed_completion(self):
        from tests.test_d71_action_done_when import fixture
        data=fixture()
        data['evaluation_context']['source_envelope']['ready_core']['improvement_criteria']=criteria()
        return data

    def test_generic_semantic_pass_does_not_satisfy_unverified_typed_criteria(self):
        data=self.typed_completion(); initial=self.evaluate(data)
        overall=self.S.SemanticEvidence(request_sha256=initial['semantic_request_sha256'],source_sha256=initial['source_sha256'],
            semantic_contract_sha256=initial['completion_contract_sha256'],status='PASS',verifier_class='TASK_SPECIFIC_VERIFIER',
            verifier_id='fixture-overall',proof_sha256='f'*64,limitation='')
        result=self.evaluate(data,semantic_evidence=overall)
        self.assertEqual(result['result'],'EVIDENCE_REQUIRED')
        self.assertFalse(result['semantic_done'])
        self.assertTrue(all(not item['closure']['semantic_done'] for item in result['improvement_criteria_results']))

    def test_simulation_proof_cannot_be_relabelled_as_behavior_proof(self):
        data=self.typed_completion(); initial=self.evaluate(data)
        simulation=next(row for row in initial['improvement_criteria_results'] if row['dimension']=='simulation')
        evidence=self.proof(simulation['request'])
        with self.assertRaises(self.S.SemanticClosureError):
            self.evaluate(data,criterion_evidence={'behavior':evidence})
        result=self.evaluate(data,criterion_evidence={'simulation':evidence})
        actual=next(row for row in result['improvement_criteria_results'] if row['dimension']=='behavior')
        self.assertFalse(actual['closure']['semantic_done'])
        self.assertFalse(result['semantic_done'])

    def test_untrusted_self_claim_and_plain_dict_are_not_verified_criterion_evidence(self):
        data=self.typed_completion();initial=self.evaluate(data)
        request=initial['improvement_criteria_results'][0]['request']
        proof=self.proof(request)
        with self.assertRaises(self.S.SemanticClosureError):
            self.evaluate(data,criterion_evidence={'appearance':replace(proof,verifier_class='AI_SELF_ASSERTION')})
        with self.assertRaisesRegex(RuntimeError,'EVIDENCE_INVALID'):
            self.evaluate(data,criterion_evidence={'appearance':dict(status='PASS',dimension='appearance')})

    def test_each_bound_criterion_and_overall_proof_are_required_to_close(self):
        data=self.typed_completion();initial=self.evaluate(data)
        proofs={row['id']:self.proof(row['request']) for row in initial['improvement_criteria_results']}
        checked=self.evaluate(data,criterion_evidence=proofs)
        self.assertFalse(checked['semantic_done'])
        overall=self.S.SemanticEvidence(request_sha256=initial['semantic_request_sha256'],source_sha256=initial['source_sha256'],
            semantic_contract_sha256=initial['completion_contract_sha256'],status='PASS',verifier_class='TASK_SPECIFIC_VERIFIER',
            verifier_id='fixture-overall',proof_sha256='f'*64,limitation='')
        closed=self.evaluate(data,criterion_evidence=proofs,semantic_evidence=overall)
        self.assertTrue(closed['semantic_done'])
        self.assertEqual(closed['result'],'PASS')
        self.assertEqual(closed['completion_contract']['improvement_criteria'],criteria())

    def test_changed_recipe_invalidates_previous_dimension_proof(self):
        data=self.typed_completion();initial=self.evaluate(data)
        proof=self.proof(initial['improvement_criteria_results'][2]['request'])
        data['evaluation_context']['source_envelope']['ready_core']['improvement_criteria'][2]['recipe']='A different real check'
        with self.assertRaises(self.S.SemanticClosureError):
            self.evaluate(data,criterion_evidence={'behavior':proof})

    def test_legacy_task_retains_text_criteria_and_contract_shape(self):
        from tests.test_d71_action_done_when import fixture
        result=self.evaluate(fixture())
        self.assertNotIn('improvement_criteria',result['completion_contract'])
        self.assertNotIn('improvement_criteria_results',result)
        self.assertEqual(len(result['completion_contract']['acceptance_criteria']),2)

    def test_native_chat_criteria_command_uses_the_same_data_route(self):
        self.capture()
        notices=[]
        self.host._tui_chat_context=lambda:('@current',self.workspace['object_id'])
        self.host._show_tui_notice=lambda terminal,text:notices.append(text)
        self.assertTrue(self.W.ChatBridge._handle_tui_chat_line(self.host,'ws.tui.gpt','/criteria'))
        self.assertIn('Save the owned note',notices[0])
        self.assertTrue(self.W.ChatBridge._handle_tui_chat_line(self.host,'ws.tui.grok','/criteria'))
        self.assertEqual(notices[0],notices[1])
        private_path='C:/private/ledger/'+('a'*64)
        self.host._control_criteria=Mock(side_effect=OSError(private_path))
        self.host._submit_resident_prompt=Mock()
        self.assertTrue(self.W.ChatBridge._handle_tui_chat_line(self.host,'ws.tui.gpt','/criteria'))
        self.assertEqual(notices[-1],'Kravdata: CRITERIA_STORAGE_FAILED')
        self.assertNotIn(private_path,notices[-1])
        self.W.ChatBridge.submit(self.host,'/criteria','@current',self.workspace['object_id'])
        self.assertIn('CRITERIA_STORAGE_FAILED',self.messages[-1][2])
        self.assertNotIn(private_path,self.messages[-1][2])
        self.host._submit_resident_prompt.assert_not_called()

    def test_no_current_or_ambiguous_or_other_workspace_never_chooses_a_task(self):
        with self.assertRaisesRegex(RuntimeError,'NO_CURRENT_TASK'):
            self.host._control_criteria(None,'@current',self.workspace['object_id'])
        first,_,_=self.capture_raw()
        self.host._pending_mandates={}
        self.goal='A different task sharing this same surface'
        self.capture_raw()
        self.host._pending_mandates={}
        with self.assertRaisesRegex(RuntimeError,'AMBIGUOUS'):
            self.host._control_criteria(None,'@current',self.workspace['object_id'])
        with self.assertRaisesRegex(RuntimeError,'NO_CURRENT_TASK'):
            self.host._control_criteria(dict(goal=first['goal'],criteria=criteria()),'@current','ws.other')

    def test_write_failure_preserves_previous_definitions_and_valid_pending_gate(self):
        record,value,_=self.capture_raw()
        value['status']='APPROVED_VALID';self.C.record_action_approval(self.ledger,value)
        before=self.ledger.get(record['task_id'])
        original=deepcopy(value)
        self.host._live_mandate_store=SimpleNamespace(get=lambda _key:dict(status='APPROVED'))
        with patch.object(self.ledger,'update',side_effect=OSError('owned publication failure')),patch.object(self.W.live_mandate_store,'revoke') as revoke:
            with self.assertRaises(OSError):self.host._control_criteria(dict(goal=self.goal,criteria=criteria()),'@current',self.workspace['object_id'])
            revoke.assert_not_called()
        self.assertEqual(self.ledger.get(record['task_id']),before)
        self.assertEqual(value,original)
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,before),[])
        with patch.object(self.W.live_mandate_store,'revoke',return_value=dict(status='REVOKED')) as revoke:
            self.install()
            revoke.assert_called_once()
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,self.ledger.get(record['task_id'])),criteria())

    def test_revocation_failure_after_commit_is_explicit_and_same_version_retry_works(self):
        record,value,_=self.capture_raw()
        value['status']='APPROVED_VALID';self.C.record_action_approval(self.ledger,value)
        approved=dict(status='APPROVED')
        self.host._live_mandate_store=SimpleNamespace(get=lambda _key:dict(approved))
        definition=dict(goal=self.goal,criteria=criteria())
        with patch.object(self.W.live_mandate_store,'revoke',side_effect=OSError('owned revoke failure')):
            with self.assertRaisesRegex(RuntimeError,'CRITERIA_SAVED_APPROVAL_REVOKE_PENDING'):
                self.host._control_criteria(definition,'@current',self.workspace['object_id'])
        committed=self.ledger.get(record['task_id'])
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,committed),criteria())
        self.assertTrue(value['criteria_revalidation_required'])
        self.assertEqual(committed['action_replay_state'],'RESTART_BLOCKED')
        with patch.object(self.W.live_mandate_store,'revoke',side_effect=lambda *args,**kwargs:approved.update(status='REVOKED')) as revoke:
            text=self.host._control_criteria(definition,'@current',self.workspace['object_id'])
            self.assertIn('UNCHANGED',text)
            self.assertEqual(revoke.call_count,1)
        self.assertEqual(self.ledger.get(record['task_id'])['continuity_sha256'],committed['continuity_sha256'])
        self.assertEqual(approved['status'],'REVOKED')

    def test_queued_old_dispatch_is_fenced_before_submit_and_late_effect_evidence_is_kept(self):
        record,value,_=self.capture_raw()
        cached=deepcopy(value)
        self.install()
        submitted=Mock()
        fake=SimpleNamespace(_task_ledger=self.ledger,_resident_chat=SimpleNamespace(submit=submitted))
        for pending in (value,cached):
            with self.assertRaisesRegex(self.C.ActionTaskContinuityError,'REVALIDATION_REQUIRED'):
                self.W.ChatBridge._dispatch_approved_chat_task(fake,pending=pending,context_reference='@current',workspace_object_id=self.workspace['object_id'])
        submitted.assert_not_called()
        cached['execution_receipt']=dict(status='PASS',fixture='previous real action receipt')
        cached['action_done_when']=dict(result='PASS',semantic_done=True)
        original_effects=record['effects_sha256']
        with self.assertRaisesRegex(self.C.ActionTaskContinuityError,'REVALIDATION_REQUIRED'):
            self.C.record_action_completion(self.ledger,cached)
        current=self.ledger.get(record['task_id'])
        self.assertEqual(current['status'],'BLOCKED')
        self.assertEqual(current['done_when'],'')
        self.assertEqual(current['effects_sha256'],original_effects)
        snapshot=self.ledger.get_object(current['continuity_sha256'])
        old_effect=self.ledger.get_object(snapshot['late_effects_sha256'])
        self.assertEqual(old_effect['execution_receipt'],cached['execution_receipt'])
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,current),criteria())
        with self.assertRaises(self.C.ActionTaskContinuityError):self.C.record_action_completion(self.ledger,cached)
        self.assertEqual(self.ledger.get(record['task_id'])['continuity_sha256'],current['continuity_sha256'])

    def test_v1_child_v2_restart_then_ordinary_capture_preserves_latest_explicit_lineage(self):
        parent,old_pending,_=self.capture()
        # A live current pending remains stable for an identical safe retry.
        same,_=self.build()
        self.assertEqual(same['action_intent']['binding_sha256'],old_pending['action_intent']['binding_sha256'])
        definitions=criteria();definitions[2]['recipe']='Restart again and compare the real second version'
        self.install(definitions)
        old_source=deepcopy(old_pending['evaluation_context'])
        self.host._pending_mandates={}
        child,value,_=self.capture_raw()
        self.assertNotEqual(child['task_id'],parent['task_id'])
        self.assertEqual(value['evaluation_context']['source_envelope']['ready_core']['improvement_criteria'],definitions)
        self.assertEqual(old_pending['evaluation_context'],old_source)
        self.ledger=self.K.TaskLedger(self.ledger.root)
        self.host._task_ledger=self.ledger;self.host._pending_mandates={}
        newest,next_pending,_=self.capture_raw()
        self.assertNotEqual(newest['task_id'],child['task_id'])
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,newest),definitions)
        self.assertEqual(newest['action_replay_state'],'UNUSED')
        self.assertEqual(newest['grant_sha256'],'')

    def test_valid_object_hash_from_another_task_or_goal_is_not_current_criteria(self):
        record,_,_=self.capture()
        own=self.ledger.get_object(record['continuity_sha256'])
        for field,value in (('resident_task_id','task-'+'e'*32),('goal','A different verified goal')):
            foreign=deepcopy(own);foreign[field]=value
            reference=self.ledger.put_object(foreign)
            changed=dict(record,continuity_sha256=reference)
            with self.assertRaisesRegex(self.C.ActionTaskContinuityError,'SOURCE_BINDING_MISMATCH'):
                self.C.task_improvement_criteria(self.ledger,changed)

    def test_store_read_failure_after_commit_also_has_partial_ack_and_safe_retry(self):
        record,value,_=self.capture_raw()
        self.host._live_mandate_store=SimpleNamespace(get=Mock(side_effect=OSError('owned store read failure')))
        definition=dict(goal=self.goal,criteria=criteria())
        with self.assertRaisesRegex(RuntimeError,'CRITERIA_SAVED_APPROVAL_REVOKE_PENDING'):
            self.host._control_criteria(definition,'@current',self.workspace['object_id'])
        committed=self.ledger.get(record['task_id'])
        self.assertEqual(self.C.task_improvement_criteria(self.ledger,committed),criteria())
        self.assertTrue(value['criteria_revalidation_required'])
        self.host._live_mandate_store.get=Mock(return_value=dict(status='APPROVED'))
        with patch.object(self.W.live_mandate_store,'revoke',return_value=dict(status='REVOKED')) as revoke:
            self.assertIn('UNCHANGED',self.host._control_criteria(definition,'@current',self.workspace['object_id']))
            revoke.assert_called_once()
        self.assertEqual(self.ledger.get(record['task_id'])['continuity_sha256'],committed['continuity_sha256'])


if __name__=='__main__':unittest.main()
