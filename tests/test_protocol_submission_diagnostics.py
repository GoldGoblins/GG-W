"""Submission result redaction policy; RPC/selected records are explicit seams.

No nodes run and these cases do not establish admission or execution.
"""
import hashlib
import sqlite3
import threading
from types import SimpleNamespace
import unittest
from contextlib import ExitStack
from copy import deepcopy
from unittest.mock import patch

from backend import gg_protocol_producer as producer,gg_protocol_operations as operations
from tests.test_protocol_integrated_profiles import public_protocol_pin


class SubmissionDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE protocol_work(identifier TEXT PRIMARY KEY,wire BLOB)')
        self.block='a'*64;raw=b'public wrapper fixture; cryptographic admission is outside this policy test'
        self.db.execute('INSERT INTO protocol_work VALUES(?,?)',(self.block,raw))
        self.engine=object.__new__(producer.ProtocolProducer)
        self.engine._work_verification=None
        self.engine.profile=SimpleNamespace(_lock=threading.RLock(),_db=self.db,
            _meta={'protocol_producer':{'schema':producer.SCHEMA,'broadcast':{self.block:'UNSENT'},
                'work':{self.block:hashlib.sha256(raw).hexdigest()}}})
        self.saved=[]
        def save(state,operation=lambda:None):
            operation();self.saved.append(deepcopy(state));self.engine.profile._meta['protocol_producer']=deepcopy(state)
        self.engine._save=save
        self.engine.anchor=public_protocol_pin()
        self.engine._check=lambda:None
        self.engine._pending=lambda *args:[(self.block,1,len(raw))]
        self.engine.pending_broadcasts=lambda _:((self.block,self.engine.profile._meta['protocol_producer']['broadcast'][self.block]),)
        self.engine.reconcile=lambda key:({'state':{'financial_dag':{'checkpoint':'0','epoch':'1'},'protocol':{}}},{'sequence':'0'})
        self.response={};self.calls=[]
        def rpc(method,request):self.calls.append(method);return dict(self.response)
        self.engine.node=SimpleNamespace(_rpc=rpc)
        # Response formatting is isolated from cryptographic and work-window
        # validity. Strict ordering cases below restore the real stored-work
        # validation method with their own explicit crypto seams.
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stored_work_seam=self.stack.enter_context(patch.object(self.engine,'_verified_retained_work',
            return_value=({'body':{'producer_key':'public producer','sequence':'1'}},{})))
        self.stack.enter_context(patch.object(producer,'_work_context_changed',return_value=False))
        self.stack.enter_context(patch.object(producer,'assess_work_window',return_value={'ready':True,'reason':'READY'}))

    def test_native_rejection_preserves_only_bounded_numeric_code_and_gg_reason(self):
        self.response=dict(code=1,log='GG_MINING_WORK_INVALID',codespace='gg',data='arbitrary secret')
        value=self.engine.submit_pending('public producer')
        self.assertEqual(value,dict(state='MEMPOOL_REJECTED',blocks=1,SDK_selected=False,
            payments_executed_asserted=False,mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID'))
        self.assertEqual(self.calls,['broadcast_tx_sync'])

    def test_success_ack_retains_code_without_asserting_execution_or_unfiltered_log(self):
        self.response=dict(code='0',log='transport text never retained')
        value=self.engine.submit_pending('public producer')
        self.assertEqual(value['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(value['mempool_code'],0)
        self.assertFalse(value['payments_executed_asserted'])
        self.assertNotIn('mempool_reason',value)

    def test_admission_checks_expired_attempt_without_reset_or_another_transport(self):
        self.engine.reconcile=lambda key:({'state':{'height':30}}, {'sequence':'0'})
        self.engine.pending_broadcasts=lambda key:((self.block,'ATTEMPTED'),)
        self.engine._verified_retained_work=lambda *a,**k:({'body':{'sequence':'1'}}, {'expires_height':'20'})
        value=self.engine.payment_admission_status('public producer')
        self.assertFalse(value['ready']);self.assertEqual(self.calls,[]);self.assertEqual(self.saved,[])
        self.engine._verified_retained_work=lambda *a,**k:({'body':{'sequence':'1'}}, {'expires_height':'40'})
        self.assertTrue(self.engine.payment_admission_status('public producer')['ready'])
        self.assertEqual(self.calls,[]);self.assertEqual(self.saved,[])

    def test_arbitrary_or_oversized_native_log_and_non_uint32_code_are_discarded(self):
        for code in (-1,2**32,True):
            for log in ('GG_SECRET=value','GG_'+'A'*129,'GG_Å','GG_BAD\n'):
                with self.subTest(code=code,log=log):
                    # Each response-policy case represents a separate unsent
                    # fixture; production never resets a consumed marker.
                    self.engine.profile._meta['protocol_producer']['broadcast'][self.block]='UNSENT'
                    self.response=dict(code=code,log=log)
                    value=self.engine.submit_pending('public producer')
                    self.assertEqual(value['state'],'MEMPOOL_REJECTED')
                    self.assertNotIn('mempool_code',value)
                    self.assertNotIn('mempool_reason',value)

    def strict_fixture(self,*,stale=False,valid_work=True):
        # Cryptographic seams are explicit; these cases establish ordering and
        # the no-send boundary, not real native proof validity.
        stack=ExitStack();self.addCleanup(stack.close)
        self.engine._verified_retained_work=producer.ProtocolProducer._verified_retained_work.__get__(self.engine)
        job={'worker_key':'b'*64,'share_target':'f'*64}
        core={'body':{'producer_key':'public producer','genesis_hash':self.engine.anchor['genesis_hash'],
            'source_hash':'c'*64,'parents':['0'*64],'rank':'1','sequence':'1','epoch':'1',
            'created_at_ns':'1700000000000000000'},'signature':'public fixture'}
        previous=self.block
        self.block=producer.core_id(core)
        raw=producer.pack({**core,'work':{'job':job}})
        self.db.execute('ALTER TABLE protocol_work ADD COLUMN packet BLOB')
        self.db.execute('UPDATE protocol_work SET identifier=?,wire=?,packet=? WHERE identifier=?',
            (self.block,raw,producer.pack({'packet':{'state':{'height':1}},'prefix':[]}),previous))
        state=self.engine.profile._meta['protocol_producer']
        state['broadcast']={self.block:'UNSENT'}
        state['work']={self.block:hashlib.sha256(raw).hexdigest()}
        self.engine.node.binary='fixture';self.engine.node._stamp='fixture'
        stack.enter_context(patch.object(producer,'decode_core',return_value=core))
        stack.enter_context(patch.object(producer.protocol,'_derive_protected_block_job',
            return_value=SimpleNamespace(document=lambda:job)))
        stack.enter_context(patch.object(producer.economy,'verify_work',return_value=SimpleNamespace(network_work=valid_work)))
        return stack.enter_context(patch.object(producer,'_work_context_changed',return_value=stale))

    def test_durable_send_hook_runs_once_immediately_before_first_transport(self):
        self.strict_fixture();events=[];self.response={'code':0}
        rpc=self.engine.node._rpc
        def transport(method,request):
            self.assertEqual(events,['durable marker'])
            events.append('transport');return rpc(method,request)
        self.engine.node._rpc=transport
        result=self.engine.submit_pending('public producer',before_broadcast=lambda:events.append('durable marker'))
        self.assertEqual(events,['durable marker','transport'])
        self.assertEqual(self.saved[-1]['broadcast'][self.block],'ATTEMPTED')
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(self.calls,['broadcast_tx_sync'])

    def test_failed_durable_marker_never_reaches_transport(self):
        self.strict_fixture()
        def marker():raise OSError('synthetic storage failure')
        with self.assertRaises(OSError):self.engine.submit_pending('public producer',before_broadcast=marker)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.saved[-1]['broadcast'][self.block],'ATTEMPTED')

    def test_known_stale_authenticated_work_reaches_neither_marker_nor_transport(self):
        self.strict_fixture(stale=True);markers=[]
        result=self.engine.submit_pending('public producer',before_broadcast=lambda:markers.append(True))
        self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
        self.assertEqual(result['blocks'],0);self.assertEqual(markers,[]);self.assertEqual(self.calls,[])

    def test_invalid_work_is_not_classified_as_stale_or_sent(self):
        changed=self.strict_fixture(stale=True,valid_work=False);markers=[]
        with self.assertRaisesRegex(ValueError,'WORK_STORE'):
            self.engine.submit_pending('public producer',before_broadcast=lambda:markers.append(True))
        changed.assert_not_called()
        self.assertEqual(markers,[]);self.assertEqual(self.calls,[])


class OperationSubmissionDiagnosticTests(unittest.TestCase):
    def test_operation_acknowledgements_keep_numeric_admission_without_execution(self):
        for code in (0,'0'):
            value=operations.operation_submission_result({'code':code,'log':'GG_WALLET_REGISTRATION_INVALID',
                'data':'PRIVATE fixture token never retained','codespace':'arbitrary'})
            self.assertEqual(value,{'state':'MEMPOOL_ACCEPTED','operation_executed_asserted':False,'mempool_code':0})

    def test_known_native_rejection_is_public_but_gg_shaped_private_text_is_discarded(self):
        for reason in ('GG_WALLET_REGISTRATION_INVALID','GG_WALLET_REGISTRATION_ANCHOR_EXPIRED',
                       'GG_WALLET_REGISTRATION_BLOCK_LIMIT','GG_MINING_WORK_INVALID'):
            value=operations.operation_submission_result({'code':'1','log':reason})
            self.assertEqual(value['rejection_code'],reason)
            self.assertEqual(value['mempool_code'],1);self.assertEqual(value['state'],'MEMPOOL_REJECTED')
            self.assertFalse(value['operation_executed_asserted'])
        for reason in ('GG_PRIVATE_FIXTURE_TOKEN_123456','GG_WALLET_REGISTRATION_INVALID\nPRIVATE',
                       'GG_SECRET=value','GG_'+'A'*200,None,{},['GG_MINING_WORK_INVALID']):
            with self.subTest(kind=type(reason).__name__):
                value=operations.operation_submission_result({'code':2**32-1,'log':reason})
                self.assertEqual(value['rejection_code'],'GG_PROTOCOL_OPERATION_MEMPOOL_REJECTED')
                self.assertNotIn('PRIVATE',repr(value));self.assertNotIn('log',value)

    def test_missing_or_malformed_admission_code_fails_closed_with_fixed_error(self):
        for code in (None,True,-1,2**32,1.0,'+1',' 1','00','١','1\n','9'*200):
            with self.subTest(kind=type(code).__name__),self.assertRaisesRegex(
                    ValueError,'^GG_PROTOCOL_OPERATION_MEMPOOL_RESPONSE$'):
                operations.operation_submission_result({'code':code,'log':'PRIVATE fixture token'})
        for response in (None,[],{'log':'PRIVATE fixture token'}):
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_OPERATION_MEMPOOL_RESPONSE$'):
                operations.operation_submission_result(response)
