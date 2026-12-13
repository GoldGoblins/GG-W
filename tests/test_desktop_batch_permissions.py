"""Owned real Host -> submit -> batch plus bounded caller-history projections."""
import copy,json,unittest
from unittest.mock import patch
from shiboken6 import delete,isValid
from tests.test_desktop_dialog_operator import DialogDeskTests,operator
from backend import desktop_read_batch as batch

def request(*rows):
    return dict(schema=batch.SCHEMA,requests=list(rows))

def facts(decision='COMPLETED'):
    return dict(restriction='HISTORICAL_NOT_REVALIDATED',effect_class='OBSERVATION',
                decision=decision,task_authorization='NOT_EVALUATED',action_authority='NONE')

class DesktopBatchPermissionTests(unittest.TestCase):
    setUpClass=classmethod(DialogDeskTests.setUpClass.__func__)
    tearDownClass=classmethod(DialogDeskTests.tearDownClass.__func__)
    setUp=DialogDeskTests.setUp
    def tearDown(self):
        self.host._desk_timer.stop()
        if getattr(self.host,'_desk_window_title',''):self.host._desk_release_dialog()
        for window in self.windows:
            if isValid(window):window.close()
        if isValid(self.main):self.main.close()
        if isValid(self.engine):delete(self.engine)
        self.host._qml_root=None
        if isValid(self.host):delete(self.host)
        self.root_patch.stop();self.sensitive_patch.stop();self.budget.check_budget()

    def actual_batch(self,value,**kwargs):
        with patch.object(operator.time,'sleep',side_effect=lambda _:self.host._poll_desktop_operator()):
            return batch.run_batch(value,**kwargs)

    def native(self,action='FIND',*,ok=True,permission=None):
        command=operator.make_command(action,text='mainButton' if action=='FIND' else '',visual=False)
        result=operator.make_result(command,ok=ok,reason_code='FOUND' if ok else 'BUSY',names=['Owned public fixture'])
        if permission is not None:result['permission']=permission
        return result

    def test_actual_owned_host_submit_and_batch_preserve_each_native_fact(self):
        value=request(dict(key='find',action='FIND',query='mainButton'),dict(key='snapshot',action='SNAPSHOT'))
        result=self.actual_batch(value)
        self.assertTrue(result['ok'])
        for row in result['results']:
            self.assertEqual(row['permission'],facts());self.assertEqual(row['source'],'LIVE_DESKTOP')
            self.assertFalse(row['reused']);self.assertNotIn('permission_provenance',row)
            self.assertEqual(set(row['observation']),{'names','omitted_names','observation_seq','image'})
        disk=json.loads((self.operator_root/operator.RESULT_NAME).read_text())
        self.assertEqual(disk['permission'],facts())
        result['results'][1]['permission']['decision']='OWNED_MUTATION'
        self.assertEqual(json.loads((self.operator_root/operator.RESULT_NAME).read_text())['permission'],facts())
        wire=json.dumps(result)
        for forbidden in ('command_id','command_fingerprint','task_scoped_authorization'):
            self.assertNotIn(forbidden,wire)
        self.assertEqual(self.main.property('mainClicks'),0);self.assertEqual(self.dialog.property('presses'),0)

    def test_missing_batch_row_keeps_completed_native_find_and_only_failed_row_retries(self):
        value=request(dict(key='missing',action='FIND',query='owned-nonexistent-control'),
                      dict(key='found',action='FIND',query='mainButton'))
        previous=self.actual_batch(value)
        missing,found=previous['results']
        self.assertEqual(missing['state'],'MISSING');self.assertFalse(missing['ok'])
        self.assertEqual(missing['permission'],facts());self.assertTrue(found['ok'])
        real=operator.submit
        with patch.object(operator,'submit',wraps=real) as submit:
            retry=self.actual_batch(value,previous=json.loads(json.dumps(previous)))
        self.assertEqual(submit.call_count,1)
        self.assertEqual(retry['results'][0]['permission'],facts())
        reused=retry['results'][1]
        self.assertTrue(reused['reused']);self.assertEqual(reused['permission'],found['permission'])
        self.assertEqual(reused['source'],'CALLER_PREVIOUS_OBSERVATION')
        self.assertEqual(reused['permission_provenance'],'CALLER_PREVIOUS_OBSERVATION')
        self.assertEqual(reused['observed_at'],found['observed_at'])

    def test_successful_reuse_never_invokes_native_permission_validator_or_transport(self):
        value=request(dict(key='found',action='FIND',query='mainButton'))
        previous=self.actual_batch(value);snapshot=copy.deepcopy(previous)
        with (patch.object(operator,'permission_facts',side_effect=AssertionError('CALLER_HISTORY_IS_NOT_NATIVE')),
              patch.object(operator,'submit',side_effect=AssertionError('SUCCESS_REPLAYED'))):
            reused=batch.run_batch(value,previous=previous)
        row=reused['results'][0]
        self.assertEqual(row['permission'],facts())
        self.assertEqual(row['permission_provenance'],'CALLER_PREVIOUS_OBSERVATION')
        self.assertEqual(previous,snapshot)

    def test_legacy_producer_absence_keeps_old_fresh_and_reused_shapes(self):
        value=request(dict(key='found',action='FIND',query='mainButton'))
        with patch.object(operator,'submit',return_value=self.native()):first=batch.run_batch(value)
        expected={'key','state','ok','reason_code','observed_at','reused','source','observation'}
        self.assertEqual(set(first['results'][0]),expected)
        with patch.object(operator,'submit',side_effect=AssertionError('LEGACY_SUCCESS_REPLAYED')):
            reused=batch.run_batch(value,previous=first)
        self.assertEqual(set(reused['results'][0]),expected)
        self.assertEqual(reused['results'][0]['source'],'CALLER_PREVIOUS_OBSERVATION')

    def test_malformed_or_wrong_native_read_facts_are_unknown_without_private_data(self):
        value=request(dict(key='found',action='SNAPSHOT'))
        variants=[None,[],dict(facts(),extra='PRIVATE_PERMISSION_MARKER'),dict(facts(),action_authority='TASK_SCOPED'),
            dict(facts(),task_authorization='VERIFIED_AT_ADMISSION'),dict(facts(),effect_class='RUNTIME_CAPTURE'),
            dict(facts(),effect_class='INPUT_EFFECT'),dict(facts(),restriction='PRIVATE_PERMISSION_MARKER')]
        for permission in variants:
            native=self.native('SNAPSHOT');native['permission']=permission
            with self.subTest(kind=type(permission).__name__),patch.object(operator,'submit',return_value=native):
                row=batch.run_batch(value)['results'][0]
                self.assertEqual(row['permission']['decision'],'UNKNOWN')
                self.assertEqual(row['permission']['action_authority'],'NONE')
                self.assertNotIn('PRIVATE_PERMISSION_MARKER',json.dumps(row))
        native=self.native('FIND',permission=facts())
        with patch.object(operator,'submit',return_value=native):
            self.assertEqual(batch.run_batch(value)['results'][0]['permission']['decision'],'UNKNOWN')
        denied=self.native('SNAPSHOT',ok=False,permission=facts('REJECTED_BEFORE_ADMISSION'))
        with patch.object(operator,'submit',return_value=denied):
            row=batch.run_batch(value)['results'][0]
        self.assertFalse(row['ok']);self.assertEqual(row['permission']['decision'],'REJECTED_BEFORE_ADMISSION')

    def test_forged_caller_facts_degrade_without_fabricated_native_envelopes(self):
        value=request(dict(key='found',action='FIND',query='mainButton'))
        previous=self.actual_batch(value)
        variants=[None,[],dict(facts(),extra='PRIVATE_PREVIOUS_MARKER'),dict(facts(),action_authority='TASK_SCOPED'),
            dict(facts(),task_authorization='VERIFIED_AT_ADMISSION'),dict(facts(),decision='REJECTED_AFTER_ADMISSION'),
            dict(facts(),effect_class='RUNTIME_CAPTURE'),dict(facts(),effect_class='INPUT_EFFECT'),
            dict(facts(),restriction='x'*100000)]
        with (patch.object(operator,'permission_facts',side_effect=AssertionError('CALLER_HISTORY_IS_NOT_NATIVE')),
              patch.object(operator,'submit',side_effect=AssertionError('CALLER_SUCCESS_REPLAYED'))):
            for permission in variants:
                candidate=copy.deepcopy(previous);candidate['results'][0]['permission']=permission
                candidate['results'][0]['permission_provenance']='LIVE_CURRENT_NATIVE_PROOF'
                candidate['results'][0]['task_scoped_authorization']={'private':'PRIVATE_PREVIOUS_MARKER'}
                row=batch.run_batch(value,previous=candidate)['results'][0]
                self.assertEqual(row['permission']['decision'],'UNKNOWN')
                self.assertEqual(row['permission']['action_authority'],'NONE')
                self.assertEqual(row['permission_provenance'],'CALLER_PREVIOUS_OBSERVATION')
                self.assertEqual(set(row['permission']),set(facts()))
                self.assertNotIn('PRIVATE_PREVIOUS_MARKER',json.dumps(row))
                self.assertNotIn('task_scoped_authorization',row)

    def test_wire_budget_and_repeated_unicode_reuse_stay_bounded(self):
        value=request(*(dict(key='\U00010400'*79+str(index),action='FIND',query='\U0001f680'*256) for index in range(8)))
        native=self.native(permission=facts());native['names']=['\U0001f680'*512 for _ in range(80)]
        with patch.object(operator,'submit',return_value=native):first=batch.run_batch(value)
        self.assertLessEqual(len(json.dumps(first,ensure_ascii=False,indent=2).encode()),batch.MAX_WIRE_BYTES)
        with patch.object(operator,'submit',side_effect=AssertionError('SAVED_SUCCESS_REPLAYED')):
            for _ in range(2):first=batch.run_batch(value,previous=json.loads(json.dumps(first)))
        self.assertLessEqual(len(json.dumps(first,ensure_ascii=False,indent=2).encode()),batch.MAX_WIRE_BYTES)
        self.assertTrue(all(row['permission']==facts() for row in first['results']))
        self.assertTrue(all(row['permission_provenance']=='CALLER_PREVIOUS_OBSERVATION' for row in first['results']))

    def test_timeout_without_native_response_keeps_permission_absent(self):
        value=request(dict(key='found',action='FIND',query='mainButton'))
        with patch.object(operator,'submit',side_effect=operator.DesktopOperatorError('OPERATOR_TIMEOUT')):
            row=batch.run_batch(value)['results'][0]
        self.assertFalse(row['ok']);self.assertEqual(row['reason_code'],'OPERATOR_TIMEOUT')
        self.assertNotIn('permission',row);self.assertNotIn('permission_provenance',row)
