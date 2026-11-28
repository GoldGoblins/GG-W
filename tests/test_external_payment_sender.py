"""Owned scratch and PUBLIC fixture keys; no user profile or SDK/network use.

The owner is an explicit NodeProfile lifecycle seam, never create/open(). Real
metadata/payment signatures and real SQLite durability run. The exact typed
OwnedPublicVerification is an explicit policy seam, never its constructor;
SDK account/work/receipt results and relay calls are not certified proof.
"""
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock,patch

from nacl.signing import SigningKey
from backend import gg_external_payment_sender as sender
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.platform_files import secure_open,set_private_mode
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


def public_owner_seam(root,*,create):
    owner=object.__new__(NodeProfile);owner.root=Path(root);owner.name='PUBLIC-owner'
    owner._lock=threading.RLock();owner._closed=False;owner._failed=False
    owner._db=sqlite3.connect(':memory:');owner._keys=[public_key(601+i) for i in range(3)]
    owner._meta={'descriptor':{'public_keys':[key.pubkey().hex() for key in owner._keys]}}
    owner._lease=secure_open(owner.root/'PUBLIC-owner.lock',os.O_RDWR|(os.O_CREAT|os.O_EXCL if create else 0),0o600)
    if create:os.write(owner._lease,b'0');os.fsync(owner._lease)
    return owner


def public_verification_seam(book,relay,*,deadline=None):
    """Typed context metadata only; starts no SDK, watcher or profile."""
    context=object.__new__(sender.owned.OwnedPublicVerification)
    context._owner_ref=book.owner;context._profile_ref=None;context._node_ref=None
    context._pin_raw=pack(book.pin);context._binary_path=relay.binary;context._binary_stamp=relay.stamp
    context._deadline=time.monotonic()+30 if deadline is None else deadline
    context._caller_cancel=book.cancellation
    def check():
        if context._caller_cancel.is_set():raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CANCELLED')
        if time.monotonic()>=context.deadline:raise ValueError('GG_OWNED_PUBLIC_VERIFIER_DEADLINE')
    context.check=check
    return context


class Relay(sender.ExternalPaymentRelay):
    def __init__(self,case):
        self.case=case;self.owner=case.owner;self.pin=case.pin;self.binary=Path('/PUBLIC-unused-sdk')
        self.stamp=(123,456);self.worker_key=public_key(901).pubkey().hex();self.receiver_key=public_key(902).pubkey().hex()
        self.events=[];self.failure=None;self.challenge_height=11;self.verification=getattr(case,'verification',None)
    def check(self):pass
    def account_proof(self,address,*,deadline):self.events.append('proof');return self.case.packet(10)
    def challenge(self,header,*,deadline):
        self.events.append('challenge')
        return dict(schema='gg.protocol.relay-admission-challenge.v1',job=self.case.job,
            certificate=self.case.packet(self.challenge_height),monetary_reward_asserted=False)
    def solve(self,job,*,deadline,check):check();self.events.append('solve');return {'PUBLIC':'work-policy-seam'}
    def open(self,header,solution,*,deadline):
        self.events.append('open')
        self.case.assertEqual(self.case.book.status(self.case.original)['state'],'ATTEMPTED')
        # This direct disk read proves the committed row exists before the
        # first mutating callback, rather than trusting a cached Python flag.
        self.case.assertEqual(self.case.book._db.execute('SELECT state,attempted FROM originals').fetchone(),('ATTEMPTED',1))
        if self.failure=='open':raise OSError('PUBLIC private-looking detail not to expose')
        return {'state':'UPLOAD_OPEN','offset':0}
    def chunk(self,document_hash,raw,*,deadline):
        self.events.append('chunk')
        if self.failure=='chunk':raise OSError('PUBLIC lost chunk reply')
        return {'offset':len(raw)}
    def finish(self,document_hash,*,retry,deadline):
        self.events.append(('finish',retry))
        if self.failure=='finish':raise OSError('PUBLIC lost finish reply')
        return {'state':'DURABLE_RECEIVER_ORIGINALS','document_hash':document_hash}


class SecureDeleteDenyingOpenTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-delete-denying-open-')
        self.budget=ArtifactBudget(self.temp.name);self.budget.__enter__();self.addCleanup(self.cleanup)
    def cleanup(self):
        try:self.budget.__exit__(None,None,None)
        finally:self.temp.cleanup()
    @unittest.skipUnless(os.name=='nt','Windows FILE_SHARE_DELETE contract')
    def test_original_readwrite_handle_blocks_file_replacement_until_closed(self):
        path=self.budget.path/'PUBLIC-guarded';other=self.budget.path/'PUBLIC-other'
        other.write_bytes(b'PUBLIC replacement');fd=secure_open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL,deny_delete=True)
        try:
            os.write(fd,b'PUBLIC original');os.fsync(fd)
            for action in (lambda:path.rename(self.budget.path/'PUBLIC-moved'),path.unlink,lambda:os.replace(other,path)):
                with self.assertRaises(OSError):action()
            os.lseek(fd,0,os.SEEK_SET);self.assertEqual(os.read(fd,64),b'PUBLIC original')
            self.assertEqual(path.read_bytes(),b'PUBLIC original');self.assertEqual(other.read_bytes(),b'PUBLIC replacement')
        finally:os.close(fd)
        os.replace(other,path);self.assertEqual(path.read_bytes(),b'PUBLIC replacement')
    @unittest.skipUnless(os.name=='nt','Windows FILE_SHARE_DELETE contract')
    def test_original_handle_blocks_owned_parent_directory_rename(self):
        parent=self.budget.path/'PUBLIC-parent';parent.mkdir();path=parent/'PUBLIC-file'
        fd=secure_open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL,deny_delete=True)
        try:
            with self.assertRaises(OSError):parent.rename(self.budget.path/'PUBLIC-renamed-parent')
            self.assertTrue(path.is_file())
        finally:os.close(fd)
        parent.rename(self.budget.path/'PUBLIC-renamed-parent')
    @unittest.skipUnless(os.name=='nt','Windows FILE_SHARE_DELETE contract')
    def test_default_share_delete_behavior_is_unchanged(self):
        path=self.budget.path/'PUBLIC-default';fd=secure_open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL)
        try:
            os.write(fd,b'PUBLIC default');moved=path.rename(self.budget.path/'PUBLIC-default-moved')
            self.assertEqual(moved.read_bytes(),b'PUBLIC default')
        finally:os.close(fd)
    def test_invalid_mode_is_rejected_before_creating_file(self):
        path=self.budget.path/'PUBLIC-invalid'
        with self.assertRaises(ValueError):secure_open(path,os.O_RDWR|os.O_CREAT,deny_delete=1)
        self.assertFalse(path.exists())
    @unittest.skipIf(os.name=='nt','POSIX must fail closed without pathname ownership')
    def test_posix_delete_denying_mode_is_explicitly_unsupported(self):
        path=self.budget.path/'PUBLIC-unsupported'
        with self.assertRaises(NotImplementedError):secure_open(path,os.O_RDWR|os.O_CREAT,deny_delete=True)
        self.assertFalse(path.exists())


@unittest.skipUnless(os.name=='nt','External journal requires Windows pathname ownership')
class ExternalPaymentSenderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-external-original-test-')
        self.budget=ArtifactBudget(self.temp.name);self.budget.__enter__();self.books=[]
        self.stack=ExitStack();self.addCleanup(self.cleanup)
        root=self.budget.path/'PUBLIC-owner';root.mkdir(mode=0o700);set_private_mode(root,0o700)
        # No real NodeProfile is opened or created. Only this public fixture
        # owner lifetime/metadata identity participates in the storage tests.
        self.owner=public_owner_seam(root,create=True)
        self.pin=public_protocol_pin();self.key=SigningKey(hashlib.sha256(b'PUBLIC external-payment policy fixture').digest())
        self.now_ns=(int(time.time())//10*10+5)*10**9
        self.stack.enter_context(patch.object(sender.time,'time_ns',side_effect=lambda:self.now_ns))
        self.address=bytes(self.key.verify_key).hex();self.recipient=public_key(903).pubkey().hex()
        self.raw=self.document();self.job={'PUBLIC':'verified-admission-policy-seam'}
        self.account={'financial_account_exists':True,'financial_account':{'nonce':'0','balance_atomic':'10000000'}}
        self.stack.enter_context(patch.object(sender.native,'_validate_binary_at',return_value=(123,456)))
        self.stack.enter_context(patch.object(sender.financial,'verify_account',side_effect=lambda *a,**k:deepcopy(self.account)))
        self.stack.enter_context(patch.object(sender.inbox,'admission_job',return_value=self.job))
        self.stack.enter_context(patch.object(sender.economy,'verify_work',return_value=None))
        self.book=self.new();self.original=self.book.retain(self.raw,check=lambda:None);self.relay=Relay(self)
        self.bind_verification_seam()
    def bind_verification_seam(self):
        # Keep the mandatory production _verification checks intact. Only the
        # owned context's SDK/lifecycle implementation is this declared seam.
        if not hasattr(self,'stack'):self.stack=ExitStack()
        self.verification=public_verification_seam(self.book,self.relay)
        self.relay.verification=self.verification
        token=sender.owned._ACTIVE.set(self.verification)
        self.stack.callback(sender.owned._ACTIVE.reset,token)
        def no_actual_sdk(*args,**kwargs):raise AssertionError('Unexpected SDK call outside declared proof seam')
        no_actual_sdk._owned_public_verification_v1=True
        self.stack.enter_context(patch.object(sender.native,'_verify_public',no_actual_sdk))
    def cleanup(self):
        for book in reversed(self.books):book.close()
        self.stack.close();self.owner._db.close();os.close(self.owner._lease);self.owner._closed=True
        try:self.budget.__exit__(None,None,None)
        finally:self.temp.cleanup()
    def new(self,*,create=True,pin=None):
        factory=sender.ExternalDocumentJournal.create if create else sender.ExternalDocumentJournal.open
        book=factory(self.owner,self.pin if pin is None else pin,check=lambda:None);self.books.append(book);return book
    def document(self,*,nonce=0,amount='1',pin=None):
        pin=self.pin if pin is None else pin
        body=sender.protocol.quote_payment(pin['genesis'],pin['genesis_hash'],self.address,self.recipient,amount,nonce)
        payment={'body':body,'signature':self.key.sign(pack(body)).signature.hex()}
        return pack({'schema':sender.wire.PAYMENT_DOCUMENT,'genesis_hash':pin['genesis_hash'],'payments':[payment]})
    def packet(self,height,*,block=None):
        start=self.pin['genesis']['genesis_time_unix'];seconds=self.now_ns//10**9
        stamp=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        return {'schema':'gg.consensus.proof.v1',**deepcopy(self.pin),'state':{'height':height-1,'state_root':'a'*64,
            'protocol':{'economics':{'next_epoch':str((seconds-start)//10)},'work_anchor_height':'0',
                'work_anchor_root':'b'*64,'time_ns':str(seconds*10**9)}},
            'signed_header':{'header':{'height':str(height),'time':stamp},'commit':{'height':str(height),'block_id':{'hash':block or format(height,'064x')}}}}
    def send(self):
        # Real activation sets/restores the ContextVar on worker threads too.
        with self.verification.activated():
            return self.book.send_once(self.original,self.relay,check=lambda:None,deadline=self.verification.deadline)
    def reopen(self):
        self.book.close();self.book=self.new(create=False);self.original=self.book.retain(self.raw,check=lambda:None)
        self.bind_verification_seam()
    def test_original_is_opaque_and_cannot_be_forged_or_mutated(self):
        with self.assertRaisesRegex(ValueError,'RETAINED_ORIGINAL_REQUIRED'):sender.ExternalSignedOriginal(self.book,1,'0'*64)
        with self.assertRaises(AttributeError):self.original._number=2
        with self.assertRaisesRegex(ValueError,'RETAINED_ORIGINAL_REQUIRED'):self.book.status({'_number':1})
    def test_missing_active_context_never_queries_or_attempts_original(self):
        token=sender.owned._ACTIVE.set(None)
        try:
            with self.assertRaisesRegex(ValueError,'VERIFIER_REQUIRED'):
                self.book.send_once(self.original,self.relay,check=lambda:None,deadline=self.verification.deadline)
        finally:sender.owned._ACTIVE.reset(token)
        self.assertEqual(self.relay.events,[]);self.assertFalse(self.book.status(self.original)['attempted'])
    def test_wrong_context_owner_pin_event_or_deadline_never_queries(self):
        for attr,value in (('_owner_ref',object()),('_pin_raw',pack({'PUBLIC':'foreign pin'})),('_caller_cancel',threading.Event())):
            saved=getattr(self.verification,attr);setattr(self.verification,attr,value)
            try:
                with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):
                    self.book.send_once(self.original,self.relay,check=lambda:None,deadline=self.verification.deadline)
            finally:setattr(self.verification,attr,saved)
        with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):
            self.book.send_once(self.original,self.relay,check=lambda:None,deadline=self.verification.deadline-.01)
        self.assertEqual(self.relay.events,[]);self.assertFalse(self.book.status(self.original)['attempted'])
    def test_active_context_without_owned_hook_never_queries(self):
        with patch.object(sender.native,'_verify_public',lambda *args:None):
            with self.assertRaisesRegex(ValueError,'HOOK_REQUIRED'):
                self.book.send_once(self.original,self.relay,check=lambda:None,deadline=self.verification.deadline)
        self.assertEqual(self.relay.events,[])
    def test_observe_without_active_context_never_calls_receipt_sdk(self):
        packet,result=self.receipt();token=sender.owned._ACTIVE.set(None)
        try:
            with patch.object(sender.financial,'verify_receipt',return_value=result) as sdk:
                with self.assertRaisesRegex(ValueError,'VERIFIER_REQUIRED'):self.book.observe(self.original,packet,check=lambda:None)
                sdk.assert_not_called()
        finally:sender.owned._ACTIVE.reset(token)
        self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def test_reentrant_callback_cannot_replace_active_send_context(self):
        other=public_verification_seam(self.book,self.relay,deadline=self.verification.deadline);tokens=[]
        def check():
            if not tokens:tokens.append(sender.owned._ACTIVE.set(other))
        try:
            with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):
                self.book.send_once(self.original,self.relay,check=check,deadline=self.verification.deadline)
        finally:
            for token in reversed(tokens):sender.owned._ACTIVE.reset(token)
        self.assertEqual(self.relay.events,[]);self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def test_post_sdk_callback_cannot_commit_receipt_under_another_context(self):
        packet,result=self.receipt();other=public_verification_seam(self.book,self.relay);calls=[];tokens=[]
        def check():
            calls.append(True)
            if len(calls)==2:tokens.append(sender.owned._ACTIVE.set(other))
        try:
            with patch.object(sender.financial,'verify_receipt',return_value=result) as sdk:
                with self.assertRaisesRegex(ValueError,'VERIFICATION_BINDING'):self.book.observe(self.original,packet,check=check)
                self.assertEqual(sdk.call_count,1)
        finally:
            for token in reversed(tokens):sender.owned._ACTIVE.reset(token)
        self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def test_committed_attempt_precedes_first_mutation_and_finish_cannot_retry(self):
        result=self.send()
        self.assertEqual(result['state'],'DELIVERED');self.assertTrue(result['attempted']);self.assertIsNone(result['receipt'])
        self.assertEqual(self.relay.events,['proof','challenge','solve','open','chunk',('finish',False)])
        before=list(self.relay.events);self.assertEqual(self.send(),result);self.assertEqual(self.relay.events,before)
    def test_each_lost_reply_keeps_attempt_consumed_after_real_cold_store_reopen(self):
        self.relay.failure='finish'
        with self.assertRaisesRegex(ValueError,'GG_EXTERNAL_DELIVERY_UNRESOLVED') as caught:self.send()
        self.assertNotIn('PUBLIC',str(caught.exception));self.assertEqual(self.book.status(self.original)['state'],'ATTEMPTED')
        before=list(self.relay.events);self.reopen();self.assertEqual(self.send()['state'],'ATTEMPTED');self.assertEqual(self.relay.events,before)
    def test_open_and_chunk_errors_never_allow_mutation_on_reentry(self):
        self.relay.failure='open'
        with self.assertRaisesRegex(ValueError,'DELIVERY_UNRESOLVED'):self.send()
        before=list(self.relay.events);self.send();self.assertEqual(self.relay.events,before)
    def test_chunk_lost_reply_does_not_reach_finish_or_reupload(self):
        self.relay.failure='chunk'
        with self.assertRaisesRegex(ValueError,'DELIVERY_UNRESOLVED'):self.send()
        self.assertNotIn(('finish',False),self.relay.events);before=list(self.relay.events);self.send();self.assertEqual(self.relay.events,before)
    def test_different_valid_signature_at_same_sender_nonce_is_rejected_before_network(self):
        with self.assertRaisesRegex(ValueError,'NONCE_OR_TRANSACTION_CONFLICT'):self.book.retain(self.document(amount='2'),check=lambda:None)
        self.assertEqual(self.relay.events,[])
    def test_same_exact_original_is_idempotent_without_new_rows_or_attempt(self):
        again=self.book.retain(self.raw,check=lambda:None)
        self.assertEqual(self.book.status(again),self.book.status(self.original))
        self.assertEqual(self.book._db.execute('SELECT count(*) FROM originals').fetchone(),(1,))
    def test_tampered_state_cannot_reset_claimed_attempt(self):
        self.send();self.book._db.execute("UPDATE originals SET state='SIGNED',attempted=0")
        before=list(self.relay.events)
        with self.assertRaisesRegex(ValueError,'AUTHENTICATION_FAILED'):self.send()
        self.assertEqual(self.relay.events,before)
    def test_deleted_or_altered_original_fails_complete_head_authentication(self):
        self.book._db.execute('DELETE FROM originals')
        with self.assertRaisesRegex(ValueError,'AUTHENTICATION_FAILED'):self.book.status(self.original)
    def test_changed_document_bytes_are_not_authenticated_by_secondary_indexes(self):
        self.book._db.execute('UPDATE originals SET document=?',(self.document(nonce=1),))
        with self.assertRaisesRegex(ValueError,'AUTHENTICATION_FAILED'):self.book.status(self.original)
    def test_malformed_signature_and_noncanonical_document_never_retained(self):
        value=unpack(self.raw);value['payments'][0]['signature']='0'*128
        for bad in (pack(value),b' '+self.raw,self.raw+b'\n'):
            with self.assertRaises(ValueError):self.book.retain(bad,check=lambda:None)
        self.assertEqual(self.book._db.execute('SELECT count(*) FROM originals').fetchone(),(1,));self.assertEqual(self.relay.events,[])
    def test_other_genesis_fails_before_retention_or_sender_rebind(self):
        changed=deepcopy(self.pin);changed['genesis']['protocol']['expected_blocks_per_epoch']='1001'
        changed['genesis_hash']=hashlib.sha256(pack(changed['genesis'])).hexdigest()
        with self.assertRaises(ValueError):self.book.retain(self.document(pin=changed),check=lambda:None)
        self.book.close()
        with self.assertRaisesRegex(ValueError,'AUTHENTICATION_FAILED'):self.new(create=False,pin=changed)
    def test_nonce_consumed_is_unresolved_not_applied_and_never_opens_upload(self):
        self.account['financial_account']['nonce']='1';result=self.send()
        self.assertEqual(result['state'],'NONCE_UNRESOLVED');self.assertFalse(result['attempted']);self.assertIsNone(result['receipt'])
        self.assertEqual(self.relay.events,['proof']);before=list(self.relay.events)
        self.account['financial_account']['nonce']='0';self.send();self.assertEqual(self.relay.events,before)
    def test_insufficient_funds_and_underpriced_fee_are_rejected_before_attempt(self):
        self.account['financial_account']['balance_atomic']='0'
        with self.assertRaisesRegex(ValueError,'REVIEW_FUNDS'):self.send()
        self.assertFalse(self.book.status(self.original)['attempted']);self.assertNotIn('open',self.relay.events)
    def test_authenticated_but_underpriced_original_is_not_exposed(self):
        value=unpack(self.document(nonce=1));body=value['payments'][0]['body'];body['max_fee_atomic']='0'
        value['payments'][0]['signature']=self.key.sign(pack(body)).signature.hex();self.raw=pack(value)
        self.original=self.book.retain(self.raw,check=lambda:None);self.account['financial_account']['nonce']='1'
        with self.assertRaisesRegex(ValueError,'REVIEW_FEE'):self.send()
        self.assertFalse(self.book.status(self.original)['attempted']);self.assertEqual(self.relay.events,['proof'])
    def test_challenge_cannot_rewind_the_preceding_verified_account_proof(self):
        self.relay.challenge_height=9
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):self.send()
        self.assertFalse(self.book.status(self.original)['attempted']);self.assertNotIn('open',self.relay.events)
    def challenge_packet(self,packet):
        self.relay.challenge=lambda header,**kw:dict(schema='gg.protocol.relay-admission-challenge.v1',
            job=self.job,certificate=packet,monetary_reward_asserted=False)
    def test_old_or_future_valid_certificate_is_a_read_only_wait_not_attempt(self):
        now=self.now_ns;self.now_ns=now-12*10**9;old=self.packet(11);self.now_ns=now
        self.challenge_packet(old);result=self.send()
        self.assertEqual(result['state'],'SIGNED');self.assertEqual(result['work_window']['reason'],'CERTIFICATE_TOO_OLD')
        self.assertFalse(result['attempted']);self.assertEqual(self.relay.events,['proof'])
        self.now_ns=now+5*10**9;future=self.packet(11);self.now_ns=now
        self.challenge_packet(future);result=self.send()
        self.assertEqual(result['work_window']['reason'],'CERTIFICATE_FROM_FUTURE');self.assertFalse(result['attempted'])
    def test_known_anchor_transition_leaves_original_signed_and_does_not_mine(self):
        self.relay.challenge_height=33;result=self.send()
        self.assertEqual(result['work_window']['reason'],'CERTIFIED_ANCHOR_ADVANCE_PENDING')
        self.assertEqual(result['state'],'SIGNED');self.assertEqual(self.relay.events,['proof','challenge'])
    def test_known_certified_epoch_transition_never_opens_upload(self):
        packet=self.packet(11);self.now_ns+=6*10**9
        packet['signed_header']['header']['time']=datetime.fromtimestamp(self.now_ns//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.challenge_packet(packet);result=self.send()
        self.assertEqual(result['work_window']['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING');self.assertFalse(result['attempted'])
        self.assertNotIn('open',self.relay.events)
    def test_freshness_is_rechecked_after_mining_before_claim_and_mutation(self):
        original_solve=self.relay.solve
        def delayed(*args,**kwargs):
            value=original_solve(*args,**kwargs);self.now_ns+=6*10**9;return value
        self.relay.solve=delayed;result=self.send()
        self.assertEqual(result['state'],'SIGNED');self.assertFalse(result['attempted'])
        self.assertEqual(result['work_window']['reason'],'CERTIFICATE_TOO_OLD');self.assertNotIn('open',self.relay.events)
    def test_wrong_owner_or_changed_lifetime_cannot_send(self):
        self.relay.owner=object()
        with self.assertRaisesRegex(ValueError,'RELAY_BINDING'):self.send()
        self.assertEqual(self.relay.events,[])
        self.owner._db=object()
        try:
            with self.assertRaisesRegex(ValueError,'OWNER_UNAVAILABLE'):self.book.status(self.original)
        finally:self.owner._db=self.book._owner_db
    def test_nonfinite_or_unbounded_deadline_never_calls_transport(self):
        for value in (float('nan'),float('inf'),True,time.monotonic()-1,time.monotonic()+1000):
            with self.assertRaisesRegex(ValueError,'FINITE_BUDGET'):self.book.send_once(self.original,self.relay,check=lambda:None,deadline=value)
        self.assertEqual(self.relay.events,[])
    def receipt(self,*,exact=True,outcome='APPLIED',raw=None,height=12):
        payment=unpack(self.raw if raw is None else raw)['payments'][0];txid=sender.wire.intent_id(pack(payment));packet=self.packet(height)
        leaf={'transaction_id':txid,'outcome':outcome}
        packet.update(financial_receipt={'payment':payment if exact else {},'receipt':{'leaf':leaf}},
            expected_financial_receipt={'block':'b'*64,'index':0,'transaction_id':txid})
        result={'financial_receipt_verified':True,'financial_receipt':leaf,'certificate_height':height}
        return packet,result
    def observe_fixture(self,*,original=None,packet=None,result=None):
        if packet is None:packet,result=self.receipt()
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            return self.book.observe(self.original if original is None else original,packet,check=lambda:None,binary=self.relay.binary)
    def applied_during_relay(self,phase,expected_events):
        original=getattr(self.relay,phase)
        def callback(*args,**kwargs):
            value=original(*args,**kwargs);self.observe_fixture();return value
        setattr(self.relay,phase,callback)
        result=self.send()
        self.assertEqual(result['state'],'APPLIED');self.assertEqual(result['receipt']['outcome'],'APPLIED')
        self.assertEqual(self.relay.events,expected_events)
        self.reopen();self.assertEqual(self.book.status(self.original),result)
    def test_finish_callback_exact_applied_survives_ack_and_cold_reopen(self):
        self.applied_during_relay('finish',['proof','challenge','solve','open','chunk',('finish',False)])
    def test_open_callback_exact_applied_prevents_chunk_and_finish(self):
        self.applied_during_relay('open',['proof','challenge','solve','open'])
    def test_chunk_callback_exact_applied_prevents_finish(self):
        self.applied_during_relay('chunk',['proof','challenge','solve','open','chunk'])
    def test_account_callback_exact_applied_prevents_every_mutating_call(self):
        self.applied_during_relay('account_proof',['proof'])
    def test_challenge_callback_exact_applied_prevents_mining_and_upload(self):
        self.applied_during_relay('challenge',['proof','challenge'])
    def test_solve_callback_exact_applied_prevents_every_mutating_call(self):
        self.applied_during_relay('solve',['proof','challenge','solve'])
    def test_initial_check_callback_exact_applied_prevents_even_account_query(self):
        called=[]
        def check():
            if not called:called.append(True);self.observe_fixture()
        result=self.book.send_once(self.original,self.relay,check=check,deadline=self.verification.deadline)
        self.assertEqual(result['state'],'APPLIED');self.assertEqual(self.relay.events,[])
    def test_relay_check_callback_exact_applied_prevents_even_account_query(self):
        called=[]
        def check():
            if not called:called.append(True);self.observe_fixture()
        self.relay.check=check
        self.assertEqual(self.send()['state'],'APPLIED');self.assertEqual(self.relay.events,[])
    def test_check_after_durable_claim_observes_applied_before_any_upload(self):
        called=[]
        def check():
            if not called and self.book.status(self.original)['state']=='ATTEMPTED':
                called.append(True);self.observe_fixture()
        result=self.book.send_once(self.original,self.relay,check=check,deadline=self.verification.deadline)
        self.assertEqual(result['state'],'APPLIED');self.assertTrue(result['attempted'])
        self.assertEqual(self.relay.events,['proof','challenge','solve'])
    def test_reentrant_delivery_during_account_query_cannot_reset_attempted(self):
        inner=Relay(self)
        def proof(*args,**kwargs):
            self.relay.events.append('proof')
            delivered=self.book.send_once(self.original,inner,check=lambda:None,deadline=self.verification.deadline)
            self.assertEqual(delivered['state'],'DELIVERED')
            self.account['financial_account']['nonce']='1';return self.packet(12)
        self.relay.account_proof=proof
        result=self.send()
        self.assertEqual(result['state'],'DELIVERED');self.assertTrue(result['attempted'])
        self.assertEqual(self.relay.events,['proof'])
        self.reopen();self.assertEqual(self.book.status(self.original),result)
    def test_other_original_proof_during_solve_cannot_rewind_floor_or_claim(self):
        raw=self.document(nonce=1);other=self.book.retain(raw,check=lambda:None)
        packet,result=self.receipt(raw=raw,height=20);original=self.relay.solve
        def solve(*args,**kwargs):
            value=original(*args,**kwargs)
            self.observe_fixture(original=other,packet=packet,result=result);return value
        self.relay.solve=solve
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):self.send()
        self.assertEqual(self.book._tip[0],20);self.assertEqual(self.book.status(other)['state'],'APPLIED')
        self.assertFalse(self.book.status(self.original)['attempted']);self.assertNotIn('open',self.relay.events)
        self.reopen();self.assertEqual(self.book._tip[0],20)
    def observe_rejected_with_reentrant_applied(self,callback_index):
        applied,applied_result=self.receipt();rejected,rejected_result=self.receipt(outcome='REJECTED_NONCE',height=13)
        rejected['expected_financial_receipt']['block']='c'*64;calls=[]
        def check():
            index=len(calls);calls.append(index)
            if index==callback_index:self.observe_fixture(packet=applied,result=applied_result)
        with patch.object(sender.financial,'verify_receipt',return_value=rejected_result):
            result=self.book.observe(self.original,rejected,check=check,binary=self.relay.binary)
        self.assertEqual(result['state'],'APPLIED');self.assertEqual(result['receipt']['block'],'b'*64)
        self.assertEqual(result['receipt']['outcome'],'APPLIED');self.assertEqual(self.book._tip[0],13)
        self.reopen();self.assertEqual(self.book.status(self.original),result)
    def test_observe_initial_check_cannot_erase_inner_exact_applied(self):
        self.observe_rejected_with_reentrant_applied(0)
    def test_observe_postverification_check_cannot_erase_inner_exact_applied(self):
        self.observe_rejected_with_reentrant_applied(1)
    def test_mutable_challenge_cannot_refresh_its_verified_timestamp_during_solve(self):
        packet=self.packet(11);original_time=packet['signed_header']['header']['time'];self.challenge_packet(packet)
        original=self.relay.solve
        def solve(*args,**kwargs):
            value=original(*args,**kwargs);self.now_ns+=4500000000
            changed=datetime.fromtimestamp(self.now_ns//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            self.assertNotEqual(changed,original_time);packet['signed_header']['header']['time']=changed
            return value
        self.relay.solve=solve;result=self.send()
        self.assertEqual(result['state'],'SIGNED');self.assertFalse(result['attempted'])
        self.assertEqual(result['work_window']['reason'],'CERTIFICATE_TOO_OLD');self.assertNotIn('open',self.relay.events)
    def test_solve_receives_detached_job_not_the_expected_verified_job(self):
        original=self.relay.solve;seen=[]
        def solve(job,**kwargs):
            seen.append(deepcopy(job));job['PUBLIC']='changed adapter argument';return original(job,**kwargs)
        self.relay.solve=solve
        with patch.object(sender.economy,'verify_work',side_effect=lambda job,*args:self.assertEqual(job,seen[0])):
            self.assertEqual(self.send()['state'],'DELIVERED')
    def test_observe_snapshots_exact_proof_before_callback_can_rewrite_receipt_reference(self):
        packet,result=self.receipt();calls=[];verified=[]
        def verify(snapshot,*args,**kwargs):
            verified.append(deepcopy(snapshot['expected_financial_receipt']));return result
        def check():
            calls.append(True)
            if len(calls)==2:packet['expected_financial_receipt'].update(block='c'*64,index=1)
        with patch.object(sender.financial,'verify_receipt',side_effect=verify):
            actual=self.book.observe(self.original,packet,check=check,binary=self.relay.binary)
        self.assertEqual(verified,[dict(block='b'*64,index=0,transaction_id=actual['txid'])])
        self.assertEqual(actual['receipt']['block'],'b'*64);self.assertEqual(actual['receipt']['index'],0)
    def test_retention_check_can_append_another_original_without_losing_or_renumbering_it(self):
        outer=self.document(nonce=1);inner=self.document(nonce=2);calls=[]
        def check():
            if not calls:calls.append(self.book.retain(inner,check=lambda:None))
        retained=self.book.retain(outer,check=check)
        self.assertEqual(self.book.status(retained)['nonce'],'1');self.assertEqual(self.book.status(calls[0])['nonce'],'2')
        self.assertEqual(self.book._db.execute('SELECT count(*) FROM originals').fetchone(),(3,))
    def test_only_exact_certified_receipt_can_mark_applied_not_receiver_ack_or_nonce(self):
        self.send();packet,result=self.receipt(exact=False)
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            with self.assertRaisesRegex(ValueError,'EXACT_RECEIPT'):self.book.observe(self.original,packet,check=lambda:None,binary=self.relay.binary,stamp=self.relay.stamp)
        self.assertEqual(self.book.status(self.original)['state'],'DELIVERED')
        packet,result=self.receipt()
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            actual=self.book.observe(self.original,packet,check=lambda:None,binary=self.relay.binary,stamp=self.relay.stamp)
        self.assertEqual(actual['state'],'APPLIED');before=list(self.relay.events);self.reopen();self.send();self.assertEqual(self.relay.events,before)
    def test_invalid_receipt_verifier_result_cannot_dispose_original(self):
        packet,result=self.receipt();result['financial_receipt_verified']=False
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            with self.assertRaisesRegex(ValueError,'EXACT_RECEIPT'):self.book.observe(self.original,packet,check=lambda:None,binary=self.relay.binary)
        self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def test_later_rejected_duplicate_cannot_erase_an_exact_verified_applied_receipt(self):
        packet,result=self.receipt()
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            initial=self.book.observe(self.original,packet,check=lambda:None,binary=self.relay.binary)
        later,result=self.receipt(outcome='REJECTED_NONCE');later.update(self.packet(13));later['expected_financial_receipt']['block']='c'*64
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            actual=self.book.observe(self.original,later,check=lambda:None,binary=self.relay.binary)
        self.assertEqual(actual['state'],'APPLIED');self.assertEqual(actual['receipt'],initial['receipt']);self.assertEqual(self.relay.events,[])
    def test_two_distinct_applied_events_for_same_exact_original_latch_conflict(self):
        packet,result=self.receipt()
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            self.book.observe(self.original,packet,check=lambda:None,binary=self.relay.binary)
        later,result=self.receipt();later.update(self.packet(13));later['expected_financial_receipt']['block']='c'*64
        with patch.object(sender.financial,'verify_receipt',return_value=result):
            with self.assertRaisesRegex(ValueError,'CONFLICTING_RECEIPT'):
                self.book.observe(self.original,later,check=lambda:None,binary=self.relay.binary)
        self.assertEqual(self.relay.events,[])
    def test_commit_failure_prevents_the_first_mutation_and_latches_store(self):
        actual=self.book._db
        class FailedCommit:
            def __getattr__(self,name):return getattr(actual,name)
            def execute(self,sql,*args):
                if sql=='COMMIT':raise sqlite3.OperationalError('PUBLIC failed commit')
                return actual.execute(sql,*args)
        self.book._db=FailedCommit()
        try:
            with self.assertRaises(sqlite3.OperationalError):self.send()
            self.assertNotIn('open',self.relay.events);self.assertTrue(self.book._failed)
            self.assertFalse(actual.in_transaction)
            with self.assertRaisesRegex(ValueError,'STORE_UNAVAILABLE'):self.book.status(self.original)
        finally:self.book._db=actual
    def test_private_store_does_not_create_or_modify_any_account_profile_schema(self):
        tables=list(self.owner._db.execute("SELECT name FROM sqlite_master"))
        self.assertEqual(tables,[]);self.assertEqual(self.book.path.parent,self.owner.root/'external-payment-sender')
        with self.assertRaises(FileExistsError):self.new(create=True)
    def test_second_live_store_cannot_replace_exclusively_owned_database(self):
        with self.assertRaises(sqlite3.OperationalError):self.new(create=False)
        self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def test_new_template_store_uses_only_anchored_wal_and_bounded_checkpoint(self):
        self.assertEqual(self.book._db.execute('PRAGMA journal_mode').fetchone(),('wal',))
        self.assertEqual(self.book._db.execute('PRAGMA locking_mode').fetchone(),('exclusive',))
        self.assertEqual(self.book._db.execute('PRAGMA synchronous').fetchone(),(3,))
        self.assertIs(self.book._db.getconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE),True)
        self.assertEqual(self.book._db.execute('PRAGMA wal_autocheckpoint').fetchone(),(1,))
        self.assertEqual(self.book._db.execute('PRAGMA quick_check').fetchone(),('ok',))
        self.assertEqual({p.name for p in self.book.root.iterdir()},{self.book.path.name,self.book.wal_path.name})
        self.send();self.assertEqual(self.book.wal_path.stat().st_size,0)
        self.reopen();self.assertEqual(self.book.status(self.original)['state'],'DELIVERED')
        self.assertEqual({p.name for p in self.book.root.iterdir()},{self.book.path.name,self.book.wal_path.name})
    def test_close_keeps_both_original_handles_until_sqlite_has_closed(self):
        actual=self.book._db;held=[]
        class ObserveClose:
            def __getattr__(self,name):return getattr(actual,name)
            def close(inner):
                for fd,path in ((self.book._file,self.book.path),(self.book._wal_file,self.book.wal_path)):
                    held.append(os.path.samestat(os.fstat(fd),os.stat(path,follow_symlinks=False)))
                    with self.assertRaises(OSError):path.rename(self.owner.root/('PUBLIC-close-'+path.name))
                actual.close()
        self.book._db=ObserveClose();self.book.close()
        self.assertEqual(held,[True,True]);self.assertIsNone(self.book._file);self.assertIsNone(self.book._wal_file)
    def unavailable_close_config(self,*,unsupported):
        self.book.close();actual_connect=sender.sqlite3.connect;calls=[]
        class UnavailableConfig:
            def __init__(self,connection):self.connection=connection
            def __getattr__(self,name):return getattr(self.connection,name)
            def setconfig(self,*args):
                if unsupported:raise sqlite3.NotSupportedError('PUBLIC unavailable option')
            def getconfig(self,*args):return False
            def execute(self,sql,*args):calls.append(sql);return self.connection.execute(sql,*args)
        with patch.object(sender.sqlite3,'connect',side_effect=lambda *a,**k:UnavailableConfig(actual_connect(*a,**k))):
            with self.assertRaisesRegex(ValueError,'STORE_DURABILITY'):self.new(create=False)
        self.assertEqual(calls,[])
    def test_unavailable_no_close_checkpoint_option_fails_closed_before_sql(self):
        self.unavailable_close_config(unsupported=True)
    def test_unconfirmed_no_close_checkpoint_option_fails_closed_before_sql(self):
        self.unavailable_close_config(unsupported=False)
    def test_failed_checkpoint_never_uploads_but_committed_wal_cold_recovers_attempt(self):
        actual=self.book._db;actual.execute('PRAGMA wal_autocheckpoint=0');before=self.book.path.read_bytes()
        class FailedCheckpoint:
            def __getattr__(self,name):return getattr(actual,name)
            def execute(self,sql,*args):
                if sql=='PRAGMA wal_checkpoint(TRUNCATE)':raise sqlite3.OperationalError('PUBLIC checkpoint failure')
                return actual.execute(sql,*args)
        self.book._db=FailedCheckpoint()
        try:
            with self.assertRaisesRegex(sqlite3.OperationalError,'PUBLIC checkpoint failure'):self.send()
            self.assertTrue(self.book._failed);self.assertFalse(actual.in_transaction);self.assertNotIn('open',self.relay.events)
            self.assertEqual(self.book.path.read_bytes(),before);wal=self.book.wal_path.read_bytes();self.assertTrue(wal)
        finally:self.book._db=actual
        self.book.close()
        self.assertEqual(self.book.path.read_bytes(),before);self.assertEqual(self.book.wal_path.read_bytes(),wal)
        self.reopen();status=self.book.status(self.original)
        self.assertEqual(status['state'],'ATTEMPTED');self.assertTrue(status['attempted'])
        events=list(self.relay.events);self.assertEqual(self.send(),status);self.assertEqual(self.relay.events,events)
        self.assertEqual({p.name for p in self.book.root.iterdir()},{self.book.path.name,self.book.wal_path.name})
    def test_corrupted_public_empty_template_fails_hash_before_use(self):
        self.assertEqual(len(sender._empty_database()),20480)
        corrupted=sender._EMPTY_DATABASE_B64[:-2]+'A='
        with patch.object(sender,'_EMPTY_DATABASE_B64',corrupted):
            with self.assertRaises(ValueError):sender._empty_database()
    def test_connect_cannot_replace_anchored_database_with_foreign_wal_database(self):
        self.book.close();decoy=self.owner.root/'PUBLIC-decoy.sqlite3'
        connection=sqlite3.connect(decoy);connection.execute('PRAGMA journal_mode=WAL');connection.execute('CREATE TABLE public_decoy(value TEXT)');connection.close()
        before=decoy.read_bytes();actual_connect=sender.sqlite3.connect;blocked=[]
        def connect(*args,**kwargs):
            for action in (lambda:self.book.path.rename(self.owner.root/'PUBLIC-moved-db'),lambda:os.replace(decoy,self.book.path)):
                try:action();blocked.append(False)
                except OSError:blocked.append(True)
            return actual_connect(*args,**kwargs)
        with patch.object(sender.sqlite3,'connect',side_effect=connect):self.book=self.new(create=False)
        self.original=self.book.retain(self.raw,check=lambda:None)
        self.assertEqual(blocked,[True,True]);self.assertEqual(decoy.read_bytes(),before)
        self.assertEqual(self.book.status(self.original)['state'],'SIGNED')
    def connect_hardlink_before_pragma(self,which):
        self.book.close();path=self.book.path if which=='database' else self.book.wal_path
        alias=self.owner.root/'PUBLIC-post-connect-alias';actual_connect=sender.sqlite3.connect;calls=[]
        class RecordSQL:
            def __init__(self,connection):self.connection=connection
            def __getattr__(self,name):return getattr(self.connection,name)
            def execute(self,sql,*args):calls.append(sql);return self.connection.execute(sql,*args)
        def connect(*args,**kwargs):
            connection=actual_connect(*args,**kwargs);os.link(path,alias);return RecordSQL(connection)
        try:
            with patch.object(sender.sqlite3,'connect',side_effect=connect):
                with self.assertRaisesRegex(ValueError,'STORE_BOUNDARY'):self.new(create=False)
            self.assertEqual(calls,[])
        finally:
            if alias.exists():alias.unlink()
    def test_database_alias_after_connect_is_rejected_before_any_pragma(self):
        self.connect_hardlink_before_pragma('database')
    def test_wal_alias_after_connect_is_rejected_before_any_pragma(self):
        self.connect_hardlink_before_pragma('wal')
    def foreign_sidecar_during_transaction(self,suffix):
        decoy=self.owner.root/'PUBLIC-foreign-sidecar';decoy.write_bytes(b'PUBLIC foreign bytes'*400);set_private_mode(decoy,0o600)
        before=decoy.read_bytes();alias=self.book.path.with_name(self.book.path.name+suffix);actual=self.book._db
        class InjectSidecar:
            def __getattr__(self,name):return getattr(actual,name)
            def execute(self,sql,*args):
                if sql=='BEGIN IMMEDIATE' and not alias.exists():os.link(decoy,alias)
                return actual.execute(sql,*args)
        self.book._db=InjectSidecar()
        try:
            with self.assertRaisesRegex(ValueError,'STORE_LAYOUT'):self.send()
            self.assertEqual(decoy.read_bytes(),before);self.assertTrue(alias.exists())
            self.assertNotIn('open',self.relay.events);self.assertTrue(self.book._failed)
        finally:
            self.book._db=actual;self.book.close()
            if alias.exists():alias.unlink()
        self.assertEqual(decoy.read_bytes(),before)
    def test_foreign_rollback_sidecar_is_never_adopted_or_mutated(self):
        self.foreign_sidecar_during_transaction('-journal')
    def test_foreign_shm_sidecar_is_never_adopted_or_mutated(self):
        self.foreign_sidecar_during_transaction('-shm')
    def test_guarded_wal_cannot_be_replaced_and_profile_parent_cannot_be_renamed(self):
        decoy=self.owner.root/'PUBLIC-wal-decoy';decoy.write_bytes(b'PUBLIC WAL foreign bytes');before=decoy.read_bytes()
        for action in (lambda:self.book.wal_path.rename(self.owner.root/'PUBLIC-moved-wal'),lambda:os.replace(decoy,self.book.wal_path),lambda:self.book.root.rename(self.owner.root/'PUBLIC-moved-store')):
            with self.assertRaises(OSError):action()
        self.assertEqual(decoy.read_bytes(),before);self.assertEqual(self.send()['state'],'DELIVERED')
    def crash_claim(self,phase):
        self.book.close();raw_path=self.budget.path/'PUBLIC-original.json';raw_path.write_bytes(self.raw);set_private_mode(raw_path,0o600)
        child=r'''
import os,sys,time
from pathlib import Path
from unittest.mock import patch
from tests.test_external_payment_sender import ExternalPaymentSenderTests,Relay,public_owner_seam
from tests.test_protocol_integrated_profiles import public_protocol_pin
from backend import gg_external_payment_sender as sender
case=ExternalPaymentSenderTests('test_original_is_opaque_and_cannot_be_forged_or_mutated')
case.owner=public_owner_seam(Path(sys.argv[1]),create=False);case.pin=public_protocol_pin()
case.book=sender.ExternalDocumentJournal.open(case.owner,case.pin,check=lambda:None)
case.raw=Path(sys.argv[2]).read_bytes();case.original=case.book.retain(case.raw,check=lambda:None)
case.now_ns=(int(time.time())//10*10+5)*10**9;case.job={'PUBLIC':'verified-admission-policy-seam'}
case.account={'financial_account_exists':True,'financial_account':{'nonce':'0','balance_atomic':'10000000'}}
case.relay=Relay(case);case.bind_verification_seam();actual=case.book._db;actual.execute('PRAGMA cache_size=2')
class CrashCommit:
    def __getattr__(self,name):return getattr(actual,name)
    def execute(self,sql,*args):
        if sql=='COMMIT' and sys.argv[3]=='before':os._exit(41)
        result=actual.execute(sql,*args)
        if sql=='COMMIT' and sys.argv[3]=='after':os._exit(42)
        return result
case.book._db=CrashCommit()
with patch.object(sender.time,'time_ns',side_effect=lambda:case.now_ns),patch.object(sender.native,'_validate_binary_at',return_value=(123,456)),patch.object(sender.financial,'verify_account',return_value=case.account),patch.object(sender.inbox,'admission_job',return_value=case.job),patch.object(sender.economy,'verify_work',return_value=None):case.send()
raise SystemExit(90)
'''
        self.budget.check_budget()
        result=subprocess.run([sys.executable,'-X','utf8','-B','-c',child,str(self.owner.root),str(raw_path),phase],timeout=20,capture_output=True)
        self.assertEqual(result.returncode,41 if phase=='before' else 42)
        self.assertGreater(self.book.wal_path.stat().st_size,0)
        self.budget.check_budget();self.reopen();state=self.book.status(self.original)
        self.assertEqual(state['state'],'SIGNED' if phase=='before' else 'ATTEMPTED')
        self.assertEqual(state['attempted'],phase=='after');self.assertEqual(self.relay.events,[])
        if phase=='after':self.assertEqual(self.send(),state);self.assertEqual(self.relay.events,[])
        self.assertEqual({p.name for p in self.book.root.iterdir()},{self.book.path.name,self.book.wal_path.name})
        self.budget.check_budget()
    def test_actual_process_crash_before_claim_commit_cold_recovers_signed(self):
        self.crash_claim('before')
    def test_actual_process_crash_after_claim_commit_cold_recovers_once_attempt(self):
        self.crash_claim('after')
    def test_hardlinked_database_is_rejected_before_sqlite_open(self):
        self.book.close();alias=self.owner.root/'PUBLIC-hardlink'
        os.link(self.book.path,alias)
        try:
            with self.assertRaisesRegex(ValueError,'STORE_BOUNDARY'):self.new(create=False)
        finally:alias.unlink()
    def test_actual_commit_followed_by_lost_commit_reply_cold_reopens_as_attempted(self):
        actual=self.book._db
        class LostCommitReply:
            def __getattr__(self,name):return getattr(actual,name)
            def execute(self,sql,*args):
                result=actual.execute(sql,*args)
                if sql=='COMMIT':raise sqlite3.OperationalError('PUBLIC lost commit reply')
                return result
        self.book._db=LostCommitReply()
        try:
            with self.assertRaises(sqlite3.OperationalError):self.send()
            self.assertTrue(self.book._failed);self.assertNotIn('open',self.relay.events)
        finally:self.book._db=actual
        self.reopen();before=list(self.relay.events)
        self.assertEqual(self.send()['state'],'ATTEMPTED');self.assertEqual(self.relay.events,before)
    def test_conflicting_verified_certificate_latches_a_protected_fault_across_reopen(self):
        packet=self.packet(10,block='f'*64);self.challenge_packet(packet)
        with self.assertRaisesRegex(ValueError,'CONFLICTING_CERTIFICATE'):self.send()
        self.assertNotIn('open',self.relay.events);self.book.close();self.book=self.new(create=False)
        with self.assertRaisesRegex(ValueError,'CONFLICTING_CERTIFICATE'):self.book.retain(self.raw,check=lambda:None)
    def test_owner_close_fence_retains_busy_sender_until_mutating_call_retires(self):
        entered=threading.Event();resume=threading.Event();errors=[]
        original_open=self.relay.open
        def blocked(*args,**kwargs):entered.set();resume.wait(1);return original_open(*args,**kwargs)
        self.relay.open=blocked
        def run():
            try:self.send()
            except BaseException as error:errors.append(error)
        worker=threading.Thread(target=run);worker.start()
        try:
            self.assertTrue(entered.wait(1))
            with self.assertRaises(sender.pipes.NativePipeStopPending):self.book.close()
            self.assertIsNotNone(self.book._db);self.assertFalse(self.book._resource_retired)
        finally:resume.set();worker.join(2)
        self.assertFalse(worker.is_alive());self.assertTrue(errors);self.assertNotIn('chunk',self.relay.events)
        self.book.close();self.assertTrue(self.book._resource_retired)


if __name__=='__main__':unittest.main()
