"""Protected operation guards and real signatures on declared SDK/RPC seams.

No native network is started. These cases prove work/attempt ordering and
preservation of signed originals, not actual producer registration or finality.
"""
import base64
from copy import deepcopy
from contextlib import ExitStack,closing,contextmanager,nullcontext
import http.client
import json
import os
from pathlib import Path
import socket
import struct
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_operations as operations,gg_protocol_runtime as runtime
from backend import gg_financial_protocol as protocol
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_protocol_light import LightProtocolNode
from tests import test_account_operation_submission as accounts
from tests import test_wallet_registration_journal as wallet_accounts
from tests.test_financial_account import policy_packet
from tests.test_financial_general_clients import public_key


def accepted_operation(calls):
    def post(method,raw,*,before_post):
        before_post()
        calls.append((method,raw))
        return {'code':0}
    return post


def guarded_light_call(effect):
    def call(request,*,deadline,cancel,check,before_write):
        check()
        before_write()
        check()
        return effect(request)
    return call


@contextmanager
def owned_loopback_rpc(node,listener):
    node._node={'process':Mock(poll=Mock(return_value=None))}
    node.owner=getattr(node,'owner',object());node._lock=threading.RLock();node._connection=None
    node.rpc_port=listener.getsockname()[1]
    with patch.object(node,'_rpc',OwnedProtocolNode._rpc.__get__(node)), \
            patch.object(node,'_start_cancelled',return_value=False), \
            patch.object(node,'_owned',return_value=True),patch.object(node,'_unchanged'):
        try:yield
        finally:node._drop_connection()


def read_loopback_post(listener):
    peer,_=listener.accept()
    with peer:
        peer.settimeout(3)
        with peer.makefile('rb') as request:
            first=request.readline(256)
            headers=http.client.parse_headers(request)
            length=int(headers['Content-Length'])
            if not 0<length<=65536:raise ValueError('PUBLIC_LOOPBACK_FRAME_LENGTH')
            return first,json.loads(request.read(length))


class OperationWorkWindowTests(unittest.TestCase):
    setUpBase=accounts.AccountOperationSubmissionTests.setUp
    packet=accounts.AccountOperationSubmissionTests.packet
    sign=accounts.AccountOperationSubmissionTests.sign

    def setUp(self):
        self.setUpBase()
        self.raw=self.sign();self.nonce=0
        self.worker=public_key(400);self.calls=[]
        self.view=policy_packet(self.pin,self.profile.public_address(),nonce=0,height=10,balance=10**12)
        self.view['state'].update(protocol={'economics':{'next_epoch':'0'},'work_anchor_height':'8',
            'work_anchor_root':'a'*64,'time_ns':'1700000000000000000'},financial_dag={'epoch':'1','checkpoint':'0'})
        self.view['signed_header']['header']['time']='2023-11-14T22:13:25Z'
        self.node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        self.node.anchor=self.pin;self.node.binary=Path('PUBLIC-operation-SDK-seam');self.node._stamp=None
        self.node._node={};self.node.check_broadcast_ready=lambda:True
        self.node.process_ready=lambda:True;self.node._check_start=lambda:None
        self.node.certified_state=lambda:deepcopy(self.view)
        def selected(kind,address):
            self.assertEqual(kind,'account')
            packet=deepcopy(self.view)
            packet['financial_account']['test_policy_account']['nonce']=str(self.nonce)
            return packet
        self.node.selected_proof=selected
        self.owner=SimpleNamespace(_closed=False,_failed=False,signers=Mock(return_value=(self.worker,[])))
        self.app=runtime.ProtocolRuntime();self.app.owner=self.owner;self.app.node=self.node
        self.app.accounts[self.profile.name]=self.profile
        self.node._rpc=accepted_operation(self.calls)
        self.stack.enter_context(patch.object(protocol,'verify_selected',return_value={}))
        self.stack.enter_context(patch.object(runtime.time,'time_ns',return_value=1700000005*10**9))

    def submit(self,app=None):
        return (app or self.app).dispatch('protocol.operation_submit',{'profile':self.profile.name,'attempts':1})

    def status(self):
        return self.profile.operation_submission_status(self.raw)['state']

    def pending_transition(self):
        self.view['state']['height']=40
        self.view['signed_header']['header']['height']='41'

    def fresh_window(self):
        self.view['state']['height']=41
        self.view['signed_header']['header']['height']='42'
        self.view['state']['protocol'].update(work_anchor_height='40',work_anchor_root=self.view['state']['state_root'])

    def test_attempted_authorization_stops_before_work_or_worker_key_access(self):
        self.profile.claim_operation_submission(self.raw)
        with patch.object(operations,'assemble') as assemble:
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
        assemble.assert_not_called();self.owner.signers.assert_not_called();self.assertEqual(self.calls,[])

    def test_known_h_transition_does_not_mine_claim_or_post(self):
        self.pending_transition()
        with patch.object(operations,'assemble') as assemble:
            result=self.submit()
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(result['broadcast_attempts'],0);self.assertEqual(self.status(),'UNSENT')
        assemble.assert_not_called();self.owner.signers.assert_not_called();self.assertEqual(self.calls,[])
        self.assertEqual(self.profile.original('1'),self.raw)

    def test_change_after_valid_work_waits_then_reuses_fee_original_for_one_attempt(self):
        assemble=operations.assemble
        def changed(*args,**kwargs):
            result=assemble(*args,**kwargs);self.pending_transition();return result
        with patch.object(operations,'assemble',side_effect=changed):
            self.assertEqual(self.submit()['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(self.calls,[]);self.assertEqual(self.status(),'UNSENT')
        self.fresh_window();self.assertEqual(self.submit()['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1);self.assertEqual(self.profile.batch_count(),1)
        self.assertEqual(self.profile.original('1'),self.raw)
        with patch.object(operations,'assemble') as no_more_work:
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
        no_more_work.assert_not_called();self.assertEqual(len(self.calls),1)

    def test_stable_new_context_rejects_old_work_before_claim(self):
        assemble=operations.assemble
        def changed(*args,**kwargs):
            result=assemble(*args,**kwargs);self.fresh_window();return result
        with patch.object(operations,'assemble',side_effect=changed):
            result=self.submit()
        self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
        self.assertEqual(result['broadcast_attempts'],0);self.assertEqual(self.status(),'UNSENT')
        self.assertEqual(self.calls,[])

    def test_forged_worker_signature_remains_terminal_before_second_window_check(self):
        assemble=operations.assemble
        def damaged(*args,**kwargs):
            operation,cursor,exhausted=assemble(*args,**kwargs)
            operation['producer']['work']['signature']='0'*128
            self.pending_transition();return operation,cursor,exhausted
        with patch.object(operations,'assemble',side_effect=damaged), \
                patch.object(runtime,'assess_work_window',wraps=runtime.assess_work_window) as assess:
            with self.assertRaises(ValueError):self.submit()
        self.assertEqual(assess.call_count,1);self.assertEqual(self.calls,[])
        self.assertEqual(self.status(),'UNSENT')

    def test_nonce_advancing_during_work_stops_before_transport(self):
        assemble=operations.assemble
        def consumed(*args,**kwargs):
            result=assemble(*args,**kwargs);self.nonce=1;return result
        with patch.object(operations,'assemble',side_effect=consumed):
            with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):self.submit()
        self.assertEqual(self.calls,[]);self.assertEqual(self.profile.original('1'),self.raw)

    def test_cancellation_needs_no_worker_or_work_window_even_at_h_transition(self):
        review=self.profile.review_cancellation(self.packet())
        cancel=self.profile.sign_operation(review);self.pending_transition()
        with patch.object(runtime,'assess_work_window',side_effect=AssertionError('cancel gated on PoW')):
            self.assertEqual(self.submit()['state'],'MEMPOOL_ACCEPTED')
        self.owner.signers.assert_not_called();self.assertEqual(len(self.calls),1)
        self.assertEqual(self.profile.original('1'),self.raw);self.assertEqual(self.profile.original('2'),cancel)
        self.assertEqual(self.profile.operation_submission_status(cancel)['state'],'ATTEMPTED')

    def test_cancel_confirmation_binds_fee_and_returns_the_exact_submit_target(self):
        profile={'profile':self.profile.name}
        first=self.app.dispatch('protocol.cancel_review',profile)
        maximum=str(int(first['max_fee_atomic'])+1)
        reviewed=self.app.dispatch('protocol.cancel_review',dict(profile,max_fee_atomic=maximum))
        self.assertEqual(first['operation_root'],reviewed['operation_root'])
        self.assertNotEqual(first['review_id'],reviewed['review_id'])
        for args in (profile,dict(profile,expected_review_id=first['review_id'])):
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_CANCELLATION_REVIEW_CHANGED$'):
                self.app.dispatch('protocol.operation_sign',args)
        self.assertEqual(self.profile.batch_count(),1)
        self.assertEqual(self.calls,[])
        args=dict(profile,expected_review_id=reviewed['review_id'])
        self.fresh_window()
        signed=self.app.dispatch('protocol.operation_sign',args)
        self.assertEqual(signed['state'],'DURABLE_SIGNED_PROTOCOL_AUTHORIZATION')
        raw=self.profile.original(signed['batch_number'])
        decoded=operations.decode_authorization(raw,self.pin)
        self.assertEqual(decoded['fee']['body']['max_fee_atomic'],maximum)
        self.assertEqual(decoded['intent']['cancel']['replaces'],reviewed['replaces'])
        self.assertEqual(signed['authorization_id'],operations.authorization_id(decoded['fee']))
        with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_REVIEW_REQUIRED$'):
            self.app.dispatch('protocol.operation_sign',args)
        with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):
            self.app.dispatch('protocol.operation_submit',dict(profile,expected_authorization='f'*64))
        self.assertEqual(self.calls,[])
        self.assertEqual(self.app.dispatch('protocol.operation_submit',dict(profile,
            expected_authorization=signed['authorization_id']))['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.profile.original('1'),self.raw)

    def test_cancel_confirmation_stops_on_epoch_change_or_stop_before_signature(self):
        profile={'profile':self.profile.name}
        reviewed=self.app.dispatch('protocol.cancel_review',profile)
        args=dict(profile,expected_review_id=reviewed['review_id'])
        original_epoch=self.node._node;self.node._node={}
        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_CANCELLATION_REVIEW_SOURCE_CHANGED$'):
            self.app.dispatch('protocol.operation_sign',args)
        self.node._node=original_epoch
        prepare=self.profile._prepare_journal
        def stopping(**kwargs):
            prepare(**kwargs)
            self.app._cancel.set()
        with patch.object(self.profile,'_prepare_journal',side_effect=stopping), \
                patch.object(self.profile._key,'sign_message',side_effect=AssertionError('signed after stop')):
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_TARGET_STOPPED$'):
                self.app.dispatch('protocol.operation_sign',args)
        self.assertEqual(self.profile.batch_count(),1)
        self.assertEqual(self.profile.original('1'),self.raw)
        self.assertEqual(self.calls,[])

    def test_rejected_or_uncertain_transport_never_allows_new_worker_work(self):
        def reject(*args,before_post):
            before_post()
            return {'code':1}
        self.node._rpc=reject
        self.assertEqual(self.submit()['state'],'MEMPOOL_REJECTED')
        with patch.object(operations,'assemble') as assemble:
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
        assemble.assert_not_called();self.assertEqual(self.status(),'ATTEMPTED')

    def test_concurrent_direct_claim_waits_for_signing_then_loses_the_same_attempt(self):
        entered,release,claim_started=threading.Event(),threading.Event(),threading.Event()
        assemble=operations.assemble;outcomes=[]
        def held(*args,**kwargs):
            entered.set()
            if not release.wait(2):raise ValueError('GG_PUBLIC_TEST_RELEASE_TIMEOUT')
            return assemble(*args,**kwargs)
        def submit():
            try:outcomes.append(self.submit()['state'])
            except Exception as error:outcomes.append(str(error))
        def claim():
            claim_started.set()
            try:outcomes.append(self.profile.claim_operation_submission(self.raw)['state'])
            except Exception as error:outcomes.append(str(error))
        with patch.object(operations,'assemble',side_effect=held):
            first=threading.Thread(target=submit);second=threading.Thread(target=claim)
            first.start()
            try:
                self.assertTrue(entered.wait(1));second.start();self.assertTrue(claim_started.wait(1))
            finally:
                release.set();first.join(3)
                if second.ident is not None:second.join(3)
        self.assertFalse(first.is_alive());self.assertFalse(second.is_alive())
        self.assertCountEqual(outcomes,['MEMPOOL_ACCEPTED','GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED'])
        self.assertEqual(len(self.calls),1)


class WalletOperationWorkWindowTests(unittest.TestCase):
    """Real retained wallet originals/work; certified policy/transport are seams."""
    setUpBase=wallet_accounts.WalletRegistrationJournalTests.setUp
    packet=wallet_accounts.WalletRegistrationJournalTests.packet
    intent=wallet_accounts.WalletRegistrationJournalTests.intent
    sign=wallet_accounts.WalletRegistrationJournalTests.sign
    cold=wallet_accounts.WalletRegistrationJournalTests.cold

    def setUp(self):
        self.setUpBase();self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.policy.update(upgrade=None,policy={'max_work_heights':'64','work_target':'f'*64})
        self.stack.enter_context(patch.object(operations,'_wallet_policy_from_verified',side_effect=lambda *a:deepcopy(self.policy)))
        self.stack.enter_context(patch.object(protocol,'verify_selected',return_value={}))
        self.clock=self.stack.enter_context(patch.object(runtime.time,'time_ns',return_value=1700000005*10**9))
        self.raw=self.sign();self.calls=[];self.events=[]
        self.view=self.packet()
        self.view['state'].update(protocol={'economics':{'next_epoch':'0'},'work_anchor_height':'10',
            'work_anchor_root':'a'*64,'time_ns':'1700000000000000000'},financial_dag={'epoch':'1','checkpoint':'0'})
        self.view['signed_header']['header']['time']='2023-11-14T22:13:25Z'
        self.node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        self.node.anchor=self.pin;self.node.binary=Path('PUBLIC-wallet-SDK-seam');self.node._stamp=None
        self.node._node={};self.node.process_ready=lambda:True;self.node._check_start=lambda:None
        self.node.check_broadcast_ready=lambda:True
        self.node.certified_state=Mock(side_effect=lambda:deepcopy(self.view))
        self.node.selected_proof=Mock(side_effect=lambda *a:deepcopy(self.view))
        self.node._rpc=accepted_operation(self.calls)
        self.app=runtime.ProtocolRuntime();self.app.node=self.node
        self.app.accounts[self.account.name]=self.account

    def submit(self):
        return self.app.dispatch('protocol.operation_submit',{'profile':self.account.name,'attempts':1})

    def assert_unsent(self):
        self.assertEqual(self.account.operation_submission_status(self.raw)['state'],'UNSENT')
        self.assertEqual(self.account.original('1'),self.raw);self.assertEqual(self.account.batch_count(),1)
        self.assertEqual(self.calls,[])

    def test_failed_loopback_connect_preserves_original_across_cold_open(self):
        with socket.socket() as local_socket:
            local_socket.bind(('127.0.0.1',0))
            with owned_loopback_rpc(self.node,local_socket),self.assertRaises(OSError):self.submit()
        self.cold()
        self.assert_unsent()
        self.app.accounts[self.account.name]=self.account
        self.assertEqual(self.submit()['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)

    def test_work_window_closing_after_tcp_setup_never_claims_or_sends(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            with owned_loopback_rpc(self.node,listener), \
                    closing(http.client.HTTPConnection('127.0.0.1',listener.getsockname()[1],timeout=3)) as connection:
                connect=connection.connect
                def delay_after_connect():
                    connect()
                    self.assert_unsent()
                    self.clock.return_value=1700000010*10**9-1
                with patch.object(connection,'connect',side_effect=delay_after_connect), \
                        patch.object(http.client,'HTTPConnection',return_value=connection):
                    result=self.submit()
            peer,_=listener.accept()
            with peer:
                peer.settimeout(3)
                self.assertEqual(peer.recv(1),b'')
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(result['reason'],'EPOCH_HEADROOM')
        self.assertEqual(result['broadcast_attempts'],0)
        self.cold();self.assert_unsent()

    def test_window_closing_after_durable_claim_keeps_attempt_and_sends_nothing(self):
        claim=self.account.claim_operation_submission
        def delayed_claim(raw):
            result=claim(raw)
            self.clock.return_value=1700000010*10**9-1
            return result
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            with owned_loopback_rpc(self.node,listener), \
                    patch.object(self.account,'claim_operation_submission',side_effect=delayed_claim), \
                    self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_OPERATION_WINDOW_EXPIRED_AFTER_CLAIM$'):
                self.submit()
            peer,_=listener.accept()
            with peer:
                peer.settimeout(3)
                self.assertEqual(peer.recv(1),b'')
        self.cold()
        self.assertEqual(self.account.operation_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.account.original('1'),self.raw)

    def test_lost_response_after_loopback_post_retains_exact_attempt_across_cold_open(self):
        captured=[]
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            def receive_and_close():
                try:
                    captured.append(read_loopback_post(listener))
                except (OSError,ValueError,TypeError) as error:
                    captured.append(error)
            sink=threading.Thread(target=receive_and_close,daemon=True)
            sink.start()
            try:
                with owned_loopback_rpc(self.node,listener),self.assertRaises(http.client.RemoteDisconnected):self.submit()
            finally:sink.join(4)
            self.assertFalse(sink.is_alive())
        self.assertEqual(len(captured),1)
        first,request=captured[0]
        self.assertEqual(first,b'POST / HTTP/1.1\r\n')
        self.assertEqual(request['method'],'broadcast_tx_sync')
        from backend.gg_protocol_operation_submission import authorization_from_batch
        original,_=authorization_from_batch(base64.b64decode(request['params']['tx'],validate=True),self.pin)
        self.assertEqual(original,self.raw)
        self.cold();self.app.accounts[self.account.name]=self.account
        self.assertEqual(self.account.operation_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.account.original('1'),self.raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
        self.assertEqual(self.calls,[])

    def epoch_pending(self):
        self.view['signed_header']['header']['time']='2023-11-14T22:13:30Z'

    def use_light(self):
        node=LightProtocolNode.__new__(LightProtocolNode);node.__dict__.update(self.node.__dict__)
        node._stop_signal=threading.Event()
        node.verification=lambda:nullcontext()
        node._call=Mock(return_value={'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True})
        post=lambda value:self.calls.append(('operation',value)) or {'code':0}
        node._transport=SimpleNamespace(_call_operation=Mock(side_effect=guarded_light_call(post)))
        self.node=node;self.app.node=node

    def test_epoch_transition_before_work_after_work_and_owned_claim_preserves_original(self):
        for boundary in (1,2,3):
            self.view['signed_header']['header']['time']='2023-11-14T22:13:25Z'
            reads=[]
            def certified():
                reads.append(True)
                if len(reads)==boundary:self.epoch_pending()
                return deepcopy(self.view)
            self.node.certified_state=Mock(side_effect=certified)
            with self.subTest(boundary=boundary),patch.object(operations,'assemble',wraps=operations.assemble) as assemble,\
                    patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
                result=self.submit()
                self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
                self.assertEqual(result['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING')
                self.assertEqual(result['broadcast_attempts'],0)
                self.assertEqual(assemble.call_count,0 if boundary==1 else 1);claim.assert_not_called()
                self.assert_unsent()

    def test_wallet_global_anchor_rotation_still_claims_and_sends_exactly_once(self):
        self.view['state']['height']=42;self.view['signed_header']['header']['height']='43'
        with patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
            result=self.submit()
            self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(result['mempool_code'],0)
            claim.assert_called_once_with(self.raw)
        self.assertEqual(len(self.calls),1);self.assertEqual(self.account.original('1'),self.raw)
        with patch.object(operations,'assemble') as work:
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
            work.assert_not_called()
        self.assertEqual(len(self.calls),1);self.assertEqual(self.account.batch_count(),1)

    def test_owned_final_dag_commitment_change_defers_stable_wallet_work_without_claim(self):
        for field,value in (('epoch','2'),('checkpoint','1')):
            self.view['state']['financial_dag']={'epoch':'1','checkpoint':'0'}
            reads=[]
            def certified():
                reads.append(True)
                if len(reads)==3:self.view['state']['financial_dag'][field]=value
                return deepcopy(self.view)
            self.node.certified_state=Mock(side_effect=certified)
            with self.subTest(field=field),patch.object(self.account,'claim_operation_submission',
                    wraps=self.account.claim_operation_submission) as claim:
                result=self.submit();claim.assert_not_called()
                self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
                self.assertEqual(result['broadcast_attempts'],0);self.assert_unsent()

    def test_new_stable_epoch_after_work_has_different_job_and_is_not_claimed(self):
        assemble=operations.assemble
        def changed(*args,**kwargs):
            value=assemble(*args,**kwargs)
            self.view['state']['protocol']['economics']['next_epoch']='1'
            self.view['state']['protocol']['time_ns']='1700000010000000000'
            self.view['signed_header']['header']['time']='2023-11-14T22:13:35Z'
            self.clock.return_value=1700000015*10**9
            return value
        with patch.object(operations,'assemble',side_effect=changed),\
                patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
            self.assertEqual(self.submit()['state'],'STALE_WORK_NOT_BROADCAST');claim.assert_not_called()
        self.assert_unsent()

    def test_wallet_own_expiry_is_still_terminal_before_claim(self):
        self.view['state']['height']=74;self.view['signed_header']['header']['height']='75'
        with self.assertRaisesRegex(ValueError,'ANCHOR_EXPIRED'):self.submit()
        self.assert_unsent()

    def test_wallet_invalid_work_is_still_terminal_before_claim(self):
        assemble=operations.assemble
        def damaged(*args,**kwargs):
            operation,cursor,exhausted=assemble(*args,**kwargs)
            operation['wallet']['work']['signature']='0'*128
            return operation,cursor,exhausted
        with patch.object(operations,'assemble',side_effect=damaged):
            with self.assertRaisesRegex(ValueError,'^GG_ED25519_SIGNATURE$'):self.submit()
        self.assert_unsent()

    def test_future_header_rechecked_at_owned_claim_denies_consuming_original(self):
        reads=[]
        def certified():
            reads.append(True)
            if len(reads)==3:self.clock.return_value=1699999999*10**9
            return deepcopy(self.view)
        self.node.certified_state=Mock(side_effect=certified)
        with patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
            result=self.submit();claim.assert_not_called()
        self.assertEqual(result['reason'],'CERTIFICATE_FROM_FUTURE');self.assert_unsent()

    def test_light_final_account_proof_and_capability_reads_cannot_claim_old_epoch_work(self):
        self.use_light()
        self.node._call.side_effect=lambda value:self.epoch_pending() or {
            'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        with patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
            result=self.submit();claim.assert_not_called()
        self.assertEqual(result['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING')
        self.node._transport._call_operation.assert_not_called();self.assert_unsent()

    def test_light_final_dag_commitment_change_defers_stable_wallet_work_without_claim(self):
        self.use_light()
        for field,value in (('epoch','2'),('checkpoint','1')):
            self.view['state']['financial_dag']={'epoch':'1','checkpoint':'0'}
            def changed(request):
                self.view['state']['financial_dag'][field]=value
                return {'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
            self.node._call.side_effect=changed
            with self.subTest(field=field),patch.object(self.account,'claim_operation_submission',
                    wraps=self.account.claim_operation_submission) as claim:
                result=self.submit();claim.assert_not_called()
                self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
                self.assertEqual(result['broadcast_attempts'],0)
                self.node._transport._call_operation.assert_not_called();self.assert_unsent()

    def test_light_final_job_comparison_and_future_clock_run_before_claim(self):
        self.use_light()
        def changed(value):
            self.view['state']['protocol']['economics']['next_epoch']='1'
            self.view['state']['protocol']['time_ns']='1700000010000000000'
            self.view['signed_header']['header']['time']='2023-11-14T22:13:35Z'
            self.clock.return_value=1700000015*10**9
            return {'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        self.node._call.side_effect=changed
        self.assertEqual(self.submit()['state'],'STALE_WORK_NOT_BROADCAST');self.assert_unsent()
        # A separate UNSENT local attempt, still using the same original.
        self.node._call.side_effect=lambda value:setattr(self.clock,'return_value',1700000009*10**9) or {
            'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        result=self.submit();self.assertEqual(result['reason'],'CERTIFICATE_FROM_FUTURE');self.assert_unsent()

    def test_light_stable_wallet_sends_once_and_lost_response_never_reclaims(self):
        self.use_light()
        lost=Mock(side_effect=OSError('PUBLIC lost response fixture'))
        self.node._transport._call_operation.side_effect=guarded_light_call(lost)
        with patch.object(self.account,'claim_operation_submission',wraps=self.account.claim_operation_submission) as claim:
            with self.assertRaises(OSError):self.submit()
            claim.assert_called_once_with(self.raw)
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
            claim.assert_called_once_with(self.raw)
        lost.assert_called_once()
        self.assertEqual(self.account.operation_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.account.original('1'),self.raw)

    def test_light_pipe_pacing_can_expire_work_before_the_durable_claim(self):
        self.use_light()
        def paced(request,*,deadline,cancel,check,before_write):
            check()
            self.clock.return_value=1700000010*10**9-1
            before_write()
            self.fail('expired operation reached pipe')
        self.node._transport._call_operation.side_effect=paced
        result=self.submit()
        self.assertEqual((result['state'],result['reason'],result['broadcast_attempts']),
                         ('WAIT_FOR_CERTIFIED_WORK_WINDOW','EPOCH_HEADROOM',0))
        self.cold();self.assert_unsent()

    def test_light_lost_reply_after_real_pipe_write_preserves_attempt_on_reopen(self):
        from backend.gg_protocol_operation_submission import authorization_from_batch
        from tests.test_protocol_transfer_deadline import TransferDeadlineTests

        self.use_light()
        client=TransferDeadlineTests().client(output=b'')
        self.node._transport=client;self.node._node={'process':client.process}
        captured=[]
        read_fd,write_fd=os.pipe()
        with os.fdopen(read_fd,'rb') as reader,os.fdopen(write_fd,'wb',buffering=0) as writer:
            client.process.stdin=writer
            sink=threading.Thread(target=lambda:captured.append(reader.read()),daemon=True)
            sink.start()
            try:
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_RELAY_DISCONNECTED$'):self.submit()
            finally:
                writer.close();sink.join(3)
            self.assertFalse(sink.is_alive())
        self.assertTrue(client._closed);self.assertEqual(client._counter,1)
        frame,=captured
        self.assertEqual(struct.unpack('>I',frame[:4])[0],len(frame)-4)
        request=json.loads(frame[4:])
        self.assertEqual(request['id'],1);self.assertEqual(request['payload']['method'],'operation')
        raw=base64.b64decode(request['payload']['batch'],validate=True)
        self.assertEqual(authorization_from_batch(raw,self.pin)[0],self.raw)
        self.cold();self.app.accounts[self.account.name]=self.account
        self.assertEqual(self.account.operation_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.account.original('1'),self.raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.submit()
        self.assertEqual(client._counter,1)


if __name__=='__main__':unittest.main()
