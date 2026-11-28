"""Owned relay policy tests: PUBLIC storage, simulated context/IPC/SDK.

No real NodeProfile/ObserverProfile/context constructor, SDK executable, key
vault, relay endpoint or network is opened. Real sender SQLite and signatures
use existing PUBLIC fixture keys. Context/type/lifetime, framed transport and
native cryptographic results are explicit seams, not interoperability proof.
"""
from contextlib import ExitStack
from copy import deepcopy
import os
from pathlib import Path
import sqlite3
import struct
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

from backend import gg_external_payment_sender as sender,gg_external_payment_relay as adapter
from backend import gg_owned_public_verification as owned
from backend.gg_native_resources import LOW
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_protocol_transport import ProofTransportClient,SCHEMA
from backend.gg_observer_profile import ObserverProfile,PUBLIC_SCHEMAS
from backend.gg_node_store import pack,unpack
from backend.gg_dag_checkpoint import certificate_tip
from backend.platform_files import secure_open
from tests import test_external_payment_sender as base
from tests.test_financial_general_clients import public_key



class PublicPipeProcess:
    def __init__(self,case):
        self.case=case;self.returncode=None;self.condition=threading.Condition();self.output=bytearray()
        self.requests=[];self.ids=[];self.sent_at=[];self.response_error=None;self.bad_frame=None;self.wrong_id=False
        self.kills=0;self.block=None;self.entered=threading.Event();self.reading=threading.Event();self.epoch=0;self.height=10
        self.stdin=types.SimpleNamespace(write=self.write,flush=lambda:None)
        self.stdout=types.SimpleNamespace(read=self.read)
    def poll(self):return self.returncode
    def kill(self):
        with self.condition:self.kills+=1;self.returncode=-9;self.condition.notify_all()
    def packet(self,height=None):
        value=self.case.packet(self.height if height is None else height)
        value['state']['protocol']['committee']={'epoch':str(self.epoch)};return value
    def write(self,raw):
        size=struct.unpack('>I',raw[:4])[0];assert size==len(raw)-4
        frame=unpack(raw[4:]);request=frame['payload'];self.requests.append(request);self.ids.append(frame['id']);self.sent_at.append(time.monotonic())
        if request['method']==self.block:self.entered.set();return len(raw)
        if request['method']=='state':value=self.packet()
        elif request['method']=='transition':value={'state':{'protocol':{'pending_committee':{'next':{'epoch':str(request['epoch'])}}}}}
        elif request['method']=='query':
            value=self.case.receipt()[0]['financial_receipt'] if request['path'].endswith('/receipt') else {'PUBLIC':'account-proof-seam'}
        elif request['method']=='account_challenge':
            value={'schema':'gg.protocol.relay-admission-challenge.v1','job':self.case.job,'certificate':self.packet(11),'monetary_reward_asserted':False}
        elif request['method']=='account_open':
            self.case.assertEqual(self.case.book.status(self.case.original)['state'],'ATTEMPTED');value={'state':'UPLOAD_OPEN','offset':0}
        elif request['method']=='account_chunk':
            import base64
            value={'state':'UPLOADING','offset':len(base64.b64decode(request['data'],validate=True))}
        elif request['method']=='account_finish':
            assert request['retry'] is False;value={'state':'DURABLE_RECEIVER_ORIGINALS','document_hash':request['document_hash']}
        else:raise AssertionError('unexpected method')
        response=pack({'schema':SCHEMA,'event':'RESPONSE','genesis_hash':frame['genesis_hash'],'id':frame['id']+(1 if self.wrong_id else 0),
            **({'error':self.response_error} if self.response_error else {'payload':value})})
        with self.condition:self.output.extend(self.bad_frame or struct.pack('>I',len(response))+response);self.condition.notify_all()
        return len(raw)
    def read(self,size):
        with self.condition:
            while not self.output and self.returncode is None:self.reading.set();self.condition.wait(.1)
            result=bytes(self.output[:size]);del self.output[:size];return result


@unittest.skipUnless(os.name=='nt','sender store is Windows only')
class ExternalPaymentRelayTests(unittest.TestCase):
    def setUp(self):
        self.case=base.ExternalPaymentSenderTests('test_original_is_opaque_and_cannot_be_forged_or_mutated')
        self.addCleanup(self.case.doCleanups);self.case.setUp()
        # Later SDK seams retire before the sender fixture restores its hooks.
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        c=self.case
        profile=object.__new__(ObserverProfile);profile._lock=threading.RLock();profile._closed=profile._failed=False
        profile._db=sqlite3.connect(':memory:');profile._lease=secure_open(c.owner.root/'PUBLIC-observer.lock',os.O_RDWR|os.O_CREAT|os.O_EXCL)
        profile.native_node_signer=lambda:public_key(901)
        profile._body={'schema':next(iter(PUBLIC_SCHEMAS)),'certificate':None,'fault':''}
        profile.anchor=lambda:deepcopy(c.pin);profile._recovery_intent=lambda:None
        self.profile_writes=[]
        def write_profile(changes):
            self.profile_writes.append(deepcopy(changes));profile._body.update(deepcopy(changes))
        profile._write=write_profile
        self.profile=profile;self.addCleanup(self.close_profile)
        self.process=PublicPipeProcess(c);transport=object.__new__(ProofTransportClient)
        transport.process=self.process;transport._control=threading.RLock();transport._write_lock=threading.RLock()
        transport._counter=0;transport._last_request=0;transport._backoff=0;transport._closed=False
        transport.anchor=c.pin;transport.stamp=None;transport._protected_owners=(c.owner,profile)
        transport._transport_budget=LOW.transport();transport._peer_budget=LOW.transport()
        node=object.__new__(LightProtocolNode);node.owner=c.owner;node.profile=profile;node._transport=transport;node._node={'process':self.process}
        node.endpoint={'host':'127.0.0.1','port':50123,'server_key':public_key(902).pubkey().hex()}
        node.node_key=public_key(901).pubkey().hex();node._lock=threading.RLock()
        node._packet=None;node._tip=None;node._fault='';node._verified_at=None;node._last_contact=None
        node.process_ready=lambda:not node._fault and self.process.poll() is None
        self.node=node;self.transport=transport
        context=object.__new__(owned.OwnedPublicVerification);context._node_ref=node;context._owner_ref=c.owner;context._profile_ref=profile
        context._deadline=time.monotonic()+5;context._caller_cancel=c.book.cancellation;context._pin_raw=pack(c.pin)
        context._binary_path=c.relay.binary;context._binary_stamp=c.relay.stamp;context.epoch=0
        def check():
            if context._caller_cancel.is_set():raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CANCELLED')
            if time.monotonic()>=context.deadline:raise ValueError('GG_OWNED_PUBLIC_VERIFIER_DEADLINE')
        context.check=check;self.refreshes=[];self.appended=[]
        context.refresh=lambda:self.refreshes.append(True)
        def append(value):
            epoch=int(value['state']['protocol']['pending_committee']['next']['epoch'])
            self.assertEqual(epoch,context.epoch+1);context.epoch=epoch;self.appended.append(epoch)
        context.append=append;self.context=context
        token=owned._ACTIVE.set(context);self.addCleanup(owned._ACTIVE.reset,token)
        def forbidden_sdk(*args,**kwargs):raise AssertionError('unexpected actual native verifier')
        forbidden_sdk._owned_public_verification_v1=True
        self.stack.enter_context(patch.object(sender.native,'_verify_public',forbidden_sdk))
        self.sdk=[]
        def account(*args,**kwargs):self.assertIs(owned.current(),context);self.sdk.append('account');return deepcopy(c.account)
        def selected(*args,**kwargs):self.assertIs(owned.current(),context);self.sdk.append('selected');return {'verified':True}
        def admission(*args,**kwargs):self.assertIs(owned.current(),context);self.sdk.append('admission');return deepcopy(c.job)
        def receipt(*args,**kwargs):self.assertIs(owned.current(),context);self.sdk.append('receipt');return c.receipt()[1]
        def mine(*args,**kwargs):kwargs['check']();return {'PUBLIC':'solution-seam'},1,False
        for target,name,callback in ((sender.financial,'verify_account',account),(sender.protocol,'verify_selected',selected),(sender.inbox,'admission_job',admission),(sender.financial,'verify_receipt',receipt),(sender.economy,'mine_work',mine)):
            self.stack.enter_context(patch.object(target,name,side_effect=callback))
        self.stack.enter_context(patch.object(owned.history,'history',side_effect=AssertionError('legacy global history forbidden')))
        node.certified_state=lambda:(_ for _ in ()).throw(AssertionError('global LIGHT state forbidden'))
        node.selected_proof=lambda *a,**k:(_ for _ in ()).throw(AssertionError('global LIGHT selected proof forbidden'))
        self.relay=None
    def close_profile(self):
        self.profile._db.close();os.close(self.profile._lease);self.profile._closed=True
    def start_relay(self):
        self.relay=adapter.OwnedLightExternalPaymentRelay(self.node,self.context)
        self.addCleanup(self.retire_relay);self.case.relay=self.relay;return self.relay
    def retire_relay(self):
        until=time.monotonic()+1
        while not self.relay._resource_retired:
            try:self.relay.close()
            except sender.pipes.NativePipeStopPending:
                if time.monotonic()>=until:raise
                time.sleep(.005)
    def send(self):
        return self.case.book.send_once(self.case.original,self.relay,check=lambda:None,deadline=self.context.deadline)
    def thread_call(self,callback,errors):
        def run():
            token=owned._ACTIVE.set(self.context)
            try:callback()
            except BaseException as error:errors.append(error)
            finally:owned._ACTIVE.reset(token)
        thread=threading.Thread(target=run);thread.start();return thread
    def test_no_context_never_uses_generic_sdk_or_mutates(self):
        relay=self.start_relay();token=owned._ACTIVE.set(None)
        try:
            with self.assertRaisesRegex(ValueError,'VERIFIER_REQUIRED'):self.send()
        finally:owned._ACTIVE.reset(token)
        self.assertEqual(self.sdk,[]);self.assertEqual(self.process.requests,[])
    def test_same_owner_pin_cancel_deadline_and_hook_are_required(self):
        self.start_relay();original=self.context._caller_cancel
        self.context._caller_cancel=threading.Event()
        try:
            with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):self.send()
        finally:self.context._caller_cancel=original
        with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):
            self.case.book.send_once(self.case.original,self.relay,check=lambda:None,deadline=self.context.deadline-.01)
        with patch.object(sender.native,'_verify_public',lambda *a,**k:None):
            with self.assertRaisesRegex(ValueError,'HOOK_REQUIRED'):self.send()
        self.assertEqual(self.sdk,[]);self.assertEqual(self.process.requests,[])
    def test_owner_pin_and_binary_context_changes_are_rejected_before_ipc(self):
        self.start_relay()
        for attr,value in (('_owner_ref',object()),('_pin_raw',pack({'PUBLIC':'foreign pin'})),('_binary_path',Path('/PUBLIC-other'))):
            saved=getattr(self.context,attr);setattr(self.context,attr,value)
            try:
                with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):self.send()
            finally:setattr(self.context,attr,saved)
        self.assertEqual(self.sdk,[]);self.assertEqual(self.process.requests,[])
    def test_one_original_uses_owned_raw_transport_and_finish_false_only(self):
        self.start_relay();result=self.send();self.assertEqual(result['state'],'DELIVERED')
        methods=[v['method'] for v in self.process.requests]
        self.assertEqual(methods,['state','query','account_challenge','account_open','account_chunk','account_finish'])
        self.assertIs(self.process.requests[-1]['retry'],False)
        before=deepcopy(self.process.requests);self.assertEqual(self.send(),result);self.assertEqual(self.process.requests,before)
        self.assertIn('selected',self.sdk);self.assertIn('account',self.sdk);self.assertIn('admission',self.sdk)
    def test_exact_receipt_uses_same_active_verifier_and_disposes_only_original(self):
        relay=self.start_relay();self.send();self.process.height=12
        packet=relay.receipt_proof('b'*64,0,self.case.book.status(self.case.original)['txid'],deadline=self.context.deadline)
        actual=self.case.book.observe(self.case.original,packet,check=lambda:None)
        self.assertEqual(actual['state'],'APPLIED');self.assertEqual(self.sdk.count('receipt'),2)
    def test_observe_without_owned_context_has_zero_native_calls(self):
        packet,_=self.case.receipt();token=owned._ACTIVE.set(None)
        try:
            with self.assertRaisesRegex(ValueError,'VERIFIER_REQUIRED'):self.case.book.observe(self.case.original,packet,check=lambda:None)
        finally:owned._ACTIVE.reset(token)
        self.assertEqual(self.sdk,[])
    def test_normal_adapter_close_does_not_stop_owned_light(self):
        relay=self.start_relay();self.retire_relay();self.assertEqual(self.process.kills,0)
        self.assertIsNone(self.process.poll());self.assertTrue(relay._resource_retired)
    def test_transition_catchup_is_bounded_and_never_uses_light_global_path(self):
        relay=self.start_relay();self.process.epoch=8
        with self.assertRaisesRegex(ValueError,'CATCHUP_REQUIRED'):relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.appended,[1,2,3,4,5,6]);self.assertEqual(len(self.process.requests),7)
    def test_existing_counter_pacing_and_peer_backoff_are_preserved(self):
        relay=self.start_relay();self.transport._counter=40;self.process.response_error='GG_PROTOCOL_RELAY_LIMIT'
        for _ in range(2):
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_RELAY_LIMIT'):relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.process.ids,[41,42]);self.assertEqual(self.transport._backoff,.27)
        interval=max(self.transport._transport_budget['client_interval_micros'],self.transport._peer_budget['client_interval_micros'])/1000000
        self.assertGreaterEqual(self.process.sent_at[1]-self.process.sent_at[0],interval*.9)
        self.assertFalse(self.transport._closed)
    def test_finish_retry_true_and_changed_deadline_never_reach_ipc(self):
        relay=self.start_relay()
        with self.assertRaisesRegex(ValueError,'RETRY_FORBIDDEN'):relay.finish('a'*64,retry=True,deadline=self.context.deadline)
        with self.assertRaisesRegex(ValueError,'DEADLINE_CHANGED'):relay.certified_packet(deadline=self.context.deadline-.01)
        self.assertEqual(self.process.requests,[])
    def test_private_dispatch_rejects_operation_pool_and_unlisted_queries(self):
        relay=self.start_relay()
        for value in ({'method':'operation'},{'method':'pool_job'},{'method':'account_codec'},
                {'method':'query','path':'/gg/unsafe','height':0,'selector':None}):
            with self.assertRaisesRegex(ValueError,'RELAY_METHOD'):relay._request(value,self.context.deadline)
        self.assertEqual(self.process.requests,[])
    def malformed_reply(self,*,wrong_id):
        relay=self.start_relay();self.process.wrong_id=wrong_id
        if not wrong_id:self.process.bad_frame=struct.pack('>I',adapter.MAX_FRAME+1)+b'PUBLIC UNCONSUMED BODY'
        with self.assertRaisesRegex(ValueError,'RELAY_RESPONSE' if wrong_id else 'FRAME_LIMIT'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertTrue(self.transport._closed);before=deepcopy(self.process.requests)
        with self.assertRaisesRegex(ValueError,'RELAY_STOPPED'):self.transport.call({'method':'state'})
        self.assertEqual(self.process.requests,before)
    def test_partial_oversize_frame_poisons_transport_before_next_normal_user(self):
        self.malformed_reply(wrong_id=False)
    def test_wrong_response_id_poisons_transport_before_next_normal_user(self):
        self.malformed_reply(wrong_id=True)
    def test_prewrite_cancel_reserves_no_counter_and_next_normal_user_has_no_gap(self):
        relay=self.start_relay();before_reserve=threading.Event();resume=threading.Event();actual_lock=relay._lock;errors=[]
        def pause(lock,deadline):
            if lock is relay._state:before_reserve.set();resume.wait(1)
            return actual_lock(lock,deadline)
        relay._lock=pause
        worker=self.thread_call(lambda:relay.certified_packet(deadline=self.context.deadline),errors)
        try:
            self.assertTrue(before_reserve.wait(1));self.case.book.cancellation.set();resume.set();worker.join(1)
            self.assertFalse(worker.is_alive());self.assertTrue(errors);self.assertEqual(self.transport._counter,0)
            self.assertFalse(self.transport._closed);self.assertEqual(self.process.requests,[])
            self.transport.call({'method':'state'});self.assertEqual(self.process.ids,[1]);self.assertEqual(self.process.kills,0)
        finally:resume.set();worker.join(1)
    def test_transport_epoch_replacement_is_rejected_before_ipc(self):
        relay=self.start_relay();self.node._node={'process':self.process}
        with self.assertRaisesRegex(ValueError,'EPOCH_CHANGED'):relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.process.requests,[])
    def test_cancel_after_claim_interrupts_only_exact_captured_transport(self):
        relay=self.start_relay();self.process.block='account_open';errors=[]
        worker=self.thread_call(self.send,errors)
        try:
            self.assertTrue(self.process.entered.wait(2));self.assertTrue(self.process.reading.wait(1));self.case.book.cancellation.set();worker.join(1)
            self.assertFalse(worker.is_alive());self.assertTrue(errors);self.assertEqual(self.process.kills,1)
            self.assertFalse(getattr(self.transport,'_terminal_error',''))
            self.assertEqual(self.case.book._db.execute('SELECT state,attempted FROM originals').fetchone(),('ATTEMPTED',1))
            self.assertNotIn('account_chunk',[r['method'] for r in self.process.requests])
        finally:
            self.case.book.cancellation.set();relay.request_stop();worker.join(1)
    def test_same_absolute_deadline_interrupts_read_without_new_timeout(self):
        self.context._deadline=time.monotonic()+.15;relay=self.start_relay();self.process.block='state'
        started=time.monotonic()
        with self.assertRaises(ValueError):relay.certified_packet(deadline=self.context.deadline)
        self.assertLess(time.monotonic()-started,1);self.assertEqual(self.process.kills,1)
        self.assertEqual(self.transport._terminal_error,'GG_PROTOCOL_RELAY_DEADLINE')
    def test_busy_close_retains_adapter_fence_until_exact_request_retires(self):
        relay=self.start_relay();self.process.block='state';errors=[]
        worker=self.thread_call(lambda:relay.certified_packet(deadline=self.context.deadline),errors)
        try:
            self.assertTrue(self.process.entered.wait(1))
            with self.assertRaises(sender.pipes.NativePipeStopPending):relay.close()
            self.assertFalse(relay._resource_retired);self.assertIn(relay,self.case.owner._native_pipe_resources)
        finally:relay.request_stop();worker.join(1)
        self.assertFalse(worker.is_alive());self.retire_relay();self.assertTrue(relay._resource_retired)
    def test_cancelled_waiter_never_clears_another_inflight_request(self):
        relay=self.start_relay();self.process.block='state';first_errors=[];second_errors=[]
        first=self.thread_call(lambda:relay.certified_packet(deadline=self.context.deadline),first_errors)
        self.assertTrue(self.process.entered.wait(1));relay._state.acquire()
        try:
            second=self.thread_call(lambda:relay.certified_packet(deadline=self.context.deadline),second_errors)
            self.case.book.cancellation.set();second.join(.5)
            self.assertFalse(second.is_alive());self.assertTrue(second_errors);self.assertTrue(relay._inflight)
        finally:relay._state.release();relay.request_stop();first.join(1)
        self.assertFalse(first.is_alive());self.assertTrue(first_errors)
    def test_paused_kill_cannot_outlive_our_control_and_hit_a_later_normal_user(self):
        relay=self.start_relay();self.process.block='state';errors=[]
        kill_entered=threading.Event();kill_resume=threading.Event();kill_done=threading.Event();normal_entered=threading.Event()
        original_kill=self.process.kill
        def paused_kill():
            kill_entered.set();kill_resume.wait(1);original_kill();kill_done.set()
        self.process.kill=paused_kill
        worker=self.thread_call(lambda:relay.certified_packet(deadline=self.context.deadline),errors)
        normal=None
        try:
            self.assertTrue(self.process.entered.wait(1));relay.request_stop();self.assertTrue(kill_entered.wait(1))
            # Make the blocked request readable while the kill is paused. Its
            # finally must retain transport control until the OS call returns.
            response=pack({'schema':SCHEMA,'event':'RESPONSE','genesis_hash':self.case.pin['genesis_hash'],
                'id':self.transport._counter,'payload':self.process.packet()})
            with self.process.condition:
                self.process.output.extend(struct.pack('>I',len(response))+response);self.process.condition.notify_all()
            def normal_user():
                with self.transport._control:
                    self.assertTrue(kill_done.is_set());self.assertTrue(self.transport._closed);normal_entered.set()
            normal=threading.Thread(target=normal_user);normal.start()
            self.assertFalse(normal_entered.wait(.05));self.assertTrue(worker.is_alive())
            with self.assertRaises(sender.pipes.NativePipeStopPending):relay.close()
            self.assertFalse(relay._resource_retired)
        finally:
            kill_resume.set();worker.join(1)
            if normal is not None:normal.join(1)
        self.assertFalse(worker.is_alive());self.assertTrue(normal_entered.is_set());self.assertTrue(errors)
        self.assertEqual(self.process.kills,1)


    def set_floor(self,packet,*,cached=True,saved=True):
        if saved:self.profile._body['certificate']=deepcopy(packet)
        if cached:
            self.node._packet=deepcopy(packet)
            self.node._tip=certificate_tip(packet,self.case.pin)

    def test_first_verified_read_persists_floor_before_publishing_cache(self):
        relay=self.start_relay();original=self.profile._write
        seen=[]
        def commit(changes):
            seen.append((deepcopy(self.node._packet),self.node._tip));original(changes)
        self.profile._write=commit
        packet=relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(seen,[(None,None)])
        self.assertEqual(self.profile.public_certificate(),packet)
        self.assertEqual(self.node._packet,packet)
        self.assertEqual(self.node._tip,certificate_tip(packet,self.case.pin))

    def test_lower_verified_read_cannot_rewind_saved_or_cached_floor(self):
        for cached,saved in ((True,True),(False,True),(True,False)):
            with self.subTest(cached=cached,saved=saved):
                self.node._packet=None;self.node._tip=None;self.profile._body['certificate']=None
                old=self.process.packet(20);self.set_floor(old,cached=cached,saved=saved)
                relay=self.relay or self.start_relay();before=deepcopy(self.profile._body)
                with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):
                    relay.certified_packet(deadline=self.context.deadline)
                self.assertEqual(self.profile._body,before)
                self.assertEqual(self.node._tip,certificate_tip(old,self.case.pin) if cached else None)

    def test_interrupted_profile_commit_remains_floor_when_node_cache_lags(self):
        self.set_floor(self.process.packet(20),cached=False)
        self.set_floor(self.process.packet(10),saved=False)
        relay=self.start_relay();self.process.height=19
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(certificate_tip(self.profile.public_certificate(),self.case.pin)[0],20)
        self.assertEqual(self.node._tip[0],10)
        self.process.height=20;packet=relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.node._packet,packet)

    def test_new_adapter_keeps_same_nodes_higher_floor(self):
        relay=self.start_relay();self.process.height=20
        relay.certified_packet(deadline=self.context.deadline);self.retire_relay()
        self.relay=None;relay=self.start_relay();self.process.height=19
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.node._tip[0],20)

    def test_failed_durable_floor_commit_does_not_advance_node_cache(self):
        old=self.process.packet(9);self.set_floor(old)
        relay=self.start_relay()
        with patch.object(self.profile,'_write',side_effect=OSError('PUBLIC durable write failure')):
            with self.assertRaises(OSError):relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.node._packet,old)
        self.assertEqual(self.profile.public_certificate(),old)

    def test_cancellation_during_valid_floor_commit_returns_no_proof(self):
        relay=self.start_relay();original=self.profile._write
        def commit(changes):
            original(changes);self.case.book.cancellation.set()
        self.profile._write=commit
        with self.assertRaisesRegex(ValueError,'STOPPED|CANCELLED'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.node._packet,self.profile.public_certificate())
        self.assertEqual(self.node._tip[0],10)

    def test_valid_floor_commit_past_deadline_returns_no_proof(self):
        relay=self.start_relay();self.context._deadline=relay._deadline=time.monotonic()+.1
        original=self.profile._write
        def commit(changes):
            original(changes);time.sleep(.15)
        self.profile._write=commit
        with self.assertRaisesRegex(ValueError,'STOPPED|DEADLINE'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.node._packet,self.profile.public_certificate())
        self.assertEqual(self.node._tip[0],10)

    def test_same_height_conflict_verifies_both_proofs_before_durable_evidence(self):
        old=self.process.packet();old['signed_header']['commit']['block_id']['hash']='f'*64
        self.set_floor(old);relay=self.start_relay();verified=[]
        with patch.object(adapter.protocol,'verify_selected',side_effect=lambda packet,*a,**k:verified.append(deepcopy(packet))):
            with self.assertRaisesRegex(ValueError,'CONFLICTING_CERTIFICATE'):
                relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(len(verified),2)
        self.assertEqual(verified[1],old)
        evidence=self.profile._body['conflict_evidence']
        self.assertIn(old,evidence['certificates']);self.assertIn(verified[0],evidence['certificates'])
        self.assertEqual(self.profile._body['fault'],'GG_CONSENSUS_CONFLICTING_CERTIFICATE')
        self.assertEqual(self.node._packet,old)

    def test_invalid_prior_proof_cannot_create_durable_conflict(self):
        old=self.process.packet();old['signed_header']['commit']['block_id']['hash']='f'*64
        self.set_floor(old);relay=self.start_relay();calls=[]
        def verify(packet,*a,**k):
            calls.append(packet)
            if len(calls)==2:raise ValueError('GG_CONSENSUS_CERTIFICATE_INVALID')
        with patch.object(adapter.protocol,'verify_selected',side_effect=verify):
            with self.assertRaisesRegex(ValueError,'CERTIFICATE_INVALID'):
                relay.certified_packet(deadline=self.context.deadline)
        self.assertNotIn('conflict_evidence',self.profile._body)
        self.assertEqual(self.node._fault,'')

    def test_node_tip_must_match_its_cached_packet(self):
        old=self.process.packet();self.set_floor(old);self.node._tip=(11,'a'*64)
        relay=self.start_relay()
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_CONTEXT'):
            relay.certified_packet(deadline=self.context.deadline)
        self.assertEqual(self.profile.public_certificate(),old)

    def test_busy_node_lock_obeys_existing_absolute_deadline(self):
        relay=self.start_relay();self.node._lock=threading.Lock();self.node._lock.acquire()
        try:
            self.context._deadline=relay._deadline=time.monotonic()+.05
            started=time.monotonic()
            with self.assertRaisesRegex(ValueError,'STOPPED|DEADLINE'):
                relay.certified_packet(deadline=self.context.deadline)
            self.assertLess(time.monotonic()-started,.5)
        finally:self.node._lock.release()
        self.assertEqual(self.profile_writes,[])


if __name__=='__main__':unittest.main()
