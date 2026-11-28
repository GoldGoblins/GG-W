"""Disposable recovery policy harness; no live profiles, nodes or network.

Original payment/core, producer invite and new fee signatures are real. Native
SDK results, protected account/owner storage and command transport are explicit
policy seams, separately covered by their real protected/native test suites.
All files belong to the owned temporary artifact budget and are removed.
"""
from contextlib import ExitStack
from copy import deepcopy
import base64
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_testnet_recovery as recovery
from backend import gg_financial_protocol as protocol,gg_financial_wire as wire
from backend import gg_protocol_operations as operations
from backend.gg_node_store import pack,unpack
from backend.gg_protocol_producer import core_id,LEGACY_SCHEMA,SCHEMA as PRODUCER_SCHEMA
from backend.test_artifact_budget import ArtifactBudget
from backend import gg_node_store as nodes
from tests import test_protocol_broadcast_guard as owner_guard
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests.test_financial_general_clients import public_key


class FixtureAccount:
    def __init__(self,runtime,raw):
        self.runtime=runtime;self._lock=threading.RLock();self.root=runtime.root/'accounts/LocalGovC'
        self.next_nonce=72;self.batch_count=72;self.originals={'72':raw};self.statuses={};self.remembered=71
    def anchor(self):return self.runtime.pin
    def public_address(self):return public_key(303).pubkey().hex()
    def snapshot(self):return {'next_signing_nonce':str(self.next_nonce)}
    def next_batch_reference(self):return {'number':str(self.batch_count+1)}
    def original(self,number):
        if str(number) not in self.originals:raise ValueError('GG_ACCOUNT_BATCH_SELECTOR')
        return self.originals[str(number)]
    def pending_authorization(self,packet):
        self.remembered=int(packet['financial_account']['nonce'])
        for number,raw in reversed(tuple(self.originals.items())):
            value=unpack(raw)
            if value['schema']==operations.DOCUMENT and int(value['fee']['body']['nonce'])==self.remembered:return raw
        return None
    def operation_submission_status(self,raw):
        value=operations.decode_authorization(raw,self.anchor())
        return {'state':self.statuses[operations.authorization_id(value['fee'])]}


class FixtureOwner:
    """Declared protected-store seam using NodeProfile's actual field names."""
    def __init__(self,**values):self.__dict__.update(values)


class FixtureRuntime:
    def __init__(self,root):
        self.root=root;self._control=threading.RLock();self.calls=[];self.nonce=71;self.height=10
        self.pin=public_protocol_pin();self.registered=None;self.receipts={};self.review=None
        self.responses=[];self.fail_sign=False;self.fail_post=False;self.after_apply_failure=False
        self.receipt_available=True;self.post_hook=None
        sender=public_key(303);recipient=public_key(500).pubkey().hex()
        body=protocol.quote_payment(self.pin['genesis'],self.pin['genesis_hash'],sender.pubkey().hex(),recipient,'1000000',71)
        self.payment={'body':body,'signature':sender.sign_message(pack(body)).hex()}
        raw=pack({'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'payments':[self.payment]})
        self.account=FixtureAccount(self,raw);self.accounts={'LocalGovC':self.account}
        invite=self.pin['genesis']['protocol']['initial_producers'][0]
        keys=[invite['body']['owner_peer_key'],invite['body']['producer_key'],public_key(304).pubkey().hex()]
        core_body={'created_at_ns':'1700000000000000000','epoch':'1','genesis_hash':self.pin['genesis_hash'],
            'parents':['b'*64],'payment_root':wire.payment_root([self.payment]),'payments':[self.payment],
            'producer_key':keys[1],'rank':'72','schema':'gg.financial-dag.block.v2','sequence':'72',
            'source_hash':protocol.financial.source_hash(self.pin['genesis']['financial_dag'])}
        core={'body':core_body,'signature':public_key(302).sign_message(protocol.financial.DOMAIN+b'DAG-BLOCK-SIGN-v2\0'+pack(core_body)).hex()}
        self.block=core_id(core);core_raw=pack(core);self.transaction=wire.intent_id(pack(self.payment))
        db=sqlite3.connect(':memory:',check_same_thread=False)
        db.execute('CREATE TABLE protocol_cores(identifier TEXT,producer TEXT,sequence INTEGER,wire_hash TEXT,wire_bytes INTEGER,core BLOB)')
        db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?,?,?)',(self.block,keys[1],72,hashlib.sha256(core_raw).hexdigest(),len(core_raw),core_raw))
        db.execute('CREATE TABLE protocol_work(identifier TEXT,packet BLOB,wire BLOB)')
        old_wire=b'opaque retained old wrapper, never submitted by this harness'
        db.execute('INSERT INTO protocol_work VALUES(?,?,?)',(self.block,b'opaque retained context',old_wire))
        self.owner=FixtureOwner(name='LocalOwnerC',root=root/'owners/LocalOwnerC',_lock=threading.RLock(),_db=db,
            _closed=False,_failed=False,_schema_version=7,_keys=[None]*3,
            _lease=os.open(root/'fixture-owner.lock',os.O_RDWR|os.O_CREAT,0o600),
            descriptor=lambda:{'public_keys':keys},_meta={'protocol_producer':{
                'schema':PRODUCER_SCHEMA,'anchor':self.pin,'broadcast':{self.block:'LEGACY_UNKNOWN'},
                'work':{self.block:hashlib.sha256(old_wire).hexdigest()}}})
        self.node=SimpleNamespace(role='VALIDATOR',process_ready=lambda:True,anchor=self.pin,
            node_key=invite['body']['node_key'],binary='PUBLIC-SDK-SEAM',_stamp=None,
            profile=SimpleNamespace(name='LocalVoteC',root=root/'validators/LocalVoteC'),
            certified_state=self.certified_state,selected_proof=self.selected_proof)
        public=root/'public';public.mkdir()
        recovery.setup.write_public(str(public/'pin.json'),self.pin)
        recovery.setup.write_public(str(public/'producer-2.json'),invite)
        nodes=[{'owner':'LocalOwner'+letter,'validator':'LocalVote'+letter,'account':'LocalGov'+letter} for letter in 'ABCD']
        manifest={'schema':'gg.local-testnet.topology.v1','environment':'TESTNET','nodes':nodes,
            'genesis_hash':self.pin['genesis_hash'],'chain_id':self.pin['genesis']['chain_id'],
            'files':{'public/pin.json':recovery._digest(self.pin),'public/producer-2.json':recovery._digest(invite)}}
        recovery.setup.write_public(str(root/'topology.json'),manifest)
        self.old={'schema':'gg.local-testnet.live-workload.v1','state':'INCOMPLETE','requested':20,'completed':11,
            'receipts':[{'historical_fixture':i} for i in range(11)],'genesis_hash':self.pin['genesis_hash'],
            'inflight':{'index':11,'account_batch_number':'72','before_nonce':71,'sender_address':sender.pubkey().hex(),
                'recipient_address':recipient,'amount_atomic':'1000000','transaction_id':self.transaction,
                'signed_document_hash':hashlib.sha256(raw).hexdigest(),'block':self.block,
                'diagnostic':{'work_attempts':2,'submission_state':'MEMPOOL_REJECTED'}}}
        recovery.setup.write_public(str(root/'live-workload.json'),self.old)
        self.journal_hash=recovery._digest(self.old)

    def certified_state(self):
        return {'schema':'gg.consensus.proof.v1',**deepcopy(self.pin),
            'state':{'height':self.height,'state_root':hashlib.sha256(str(self.height).encode()).hexdigest(),
                'protocol':{'economics':{'next_epoch':'0'},'time_ns':'1700000005000000000',
                    'work_anchor_height':'8','work_anchor_root':'a'*64}},
            'signed_header':{'header':{'height':str(self.height+1),'time':'2023-11-14T22:13:25Z'},
                'commit':{'height':str(self.height+1),'block_id':{'hash':f'{self.height:064x}'}}}}

    def selected_proof(self,kind,selector,*,packet=None):
        self.calls.append(('proof',kind));packet=deepcopy(packet or self.certified_state())
        if kind=='account':
            packet['financial_account']={'address':selector,'nonce':str(self.nonce),'balance_atomic':'2499000000'}
        elif kind=='registry':
            value=self.registered if selector['namespace']=='producers' else self.receipts.get(selector['key'])
            if selector['namespace']=='operations' and not self.receipt_available:value=None
            packet.update(test_registry=value,test_selector=selector)
        else:raise AssertionError(kind)
        return packet

    def verify_selected(self,packet,anchor,*,registry=None,**kwargs):
        if registry is None:return {}
        if packet['test_selector']!=registry:raise ValueError('GG_PUBLIC_SELECTOR_MISMATCH')
        value=packet['test_registry']
        return {'financial_registry_exists':value is not None,
            'financial_registry_value':base64.b64encode(pack(value)).decode() if value is not None else ''}

    def verify_account(self,packet,anchor,address,**kwargs):
        row=packet['financial_account']
        if row['address']!=address:raise ValueError('GG_PUBLIC_ADDRESS_MISMATCH')
        return {'financial_account_verified':True,'financial_account_exists':True,
            'financial_account':deepcopy(row),'certificate_height':packet['state']['height']+1}

    def apply(self,raw):
        value=operations.decode_authorization(raw,self.pin);fee=value['fee']['body']
        kind='NONCE_CANCELLED' if 'cancel' in value['intent'] else 'PRODUCER_REGISTERED'
        receipt={'schema':'gg.financial.operation-receipt.v1','kind':kind,'nonce':fee['nonce'],
            'sender':fee['sender'],'operation_root':fee['operation_root'],'authorization_id':operations.authorization_id(value['fee']),
            'height':str(self.height+1),'fee_atomic':'1000'}
        selector=operations.receipt_selector(fee['sender'],fee['nonce']);self.receipts[selector['key']]=receipt
        self.nonce+=1;self.height+=2
        if kind=='PRODUCER_REGISTERED':self.registered={'invite':value['intent']['producer'],'sequence':'0','rank':'0','head':'b'*64}

    def dispatch(self,command,args):
        self.calls.append((command,deepcopy(args)))
        if command in ('protocol.cancel_review','protocol.registration_review'):
            sender=self.account.public_address()
            if command=='protocol.cancel_review':
                intent={'cancel':{'genesis_hash':self.pin['genesis_hash'],'nonce':str(self.nonce),'replaces':self.transaction,
                    'schema':'gg.financial.nonce-cancel.v1','sender':sender}}
            else:
                body=deepcopy(self.pin['genesis']['protocol']['initial_producers'][0]['body'])
                body.update(producer_key=public_key(304).pubkey().hex(),label_utf8=base64.b64encode(args['label'].encode()).decode(),
                    platform=args['platform'],nonce='e'*64)
                message=b'GG-FINANCIAL-PRODUCER-REGISTRATION-v1\0'+pack(body)
                invite={'body':body,'owner_signature':public_key(300).sign_message(message).hex(),
                    'node_signature':public_key(301).sign_message(message).hex(),'producer_signature':public_key(304).sign_message(message).hex()}
                protocol.validate_invite(invite,self.pin['genesis']);intent={'producer':invite}
            fee=operations.fee_body(intent,self.pin,sender,self.nonce,args['max_fee_atomic'])
            self.review=(intent,fee)
            return {'kind':next(iter(intent)),'nonce':fee['nonce'],'max_fee_atomic':fee['max_fee_atomic'],
                'operation_root':fee['operation_root'],'review_id':'a'*32}
        if command=='protocol.operation_sign':
            if self.fail_sign:raise ValueError('GG_PUBLIC_SIGN_FAILURE')
            intent,body=self.review
            if 'cancel' in intent and args.get('expected_review_id')!='a'*32:raise ValueError('GG_PUBLIC_REVIEW_MISMATCH')
            self.account.batch_count+=1
            value={'schema':operations.DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'intent':intent,
                'fee':{'body':body,'signature':public_key(303).sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+pack(body)).hex()}}
            raw=pack(value);self.account.originals[str(self.account.batch_count)]=raw
            self.account.statuses[operations.authorization_id(value['fee'])]='UNSENT'
            if 'cancel' not in intent:self.account.next_nonce+=1
            return {'state':'DURABLE_SIGNED_PROTOCOL_AUTHORIZATION'}
        if command=='protocol.operation_submit':
            raw=self.account.pending_authorization(self.selected_proof('account',self.account.public_address()))
            state=self.responses.pop(0) if self.responses else 'MEMPOOL_ACCEPTED'
            if state in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WORK_ATTEMPTS_FINISHED'):
                return {'state':state}
            value=operations.decode_authorization(raw,self.pin);identifier=operations.authorization_id(value['fee'])
            if args.get('expected_authorization')!=identifier:raise ValueError('GG_PUBLIC_AUTHORIZATION_MISMATCH')
            if self.account.statuses[identifier]!='UNSENT':raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED')
            self.account.statuses[identifier]='ATTEMPTED'
            if self.post_hook:self.post_hook()
            self.calls.append(('POST',identifier))
            if self.fail_post:raise OSError('private uncertain transport fixture detail')
            if state=='MEMPOOL_ACCEPTED':self.apply(raw)
            if self.after_apply_failure:raise OSError('lost response after actual fixture application')
            return {'state':state}
        if command=='protocol.operation_outcome':
            raw=self.account.original(args['batch_number']);value=operations.decode_authorization(raw,self.pin)
            selector=operations.receipt_selector(self.account.public_address(),value['fee']['body']['nonce'])
            return operations.outcome(raw,self.selected_proof('registry',selector),self.pin,binary='PUBLIC',stamp=None)
        raise AssertionError(command)


class RecoverySessionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-testnet-recovery-');self.addCleanup(self.temp.cleanup)
        self.budget=ArtifactBudget(Path(self.temp.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=self.budget.path/'testnet';self.root.mkdir();self.runtime=FixtureRuntime(self.root)
        self.addCleanup(self.runtime.owner._db.close)
        self.addCleanup(os.close,self.runtime.owner._lease)
        self.session=recovery.RecoverySession(self.root,self.budget.check_budget)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(recovery,'NodeProfile',FixtureOwner))
        self.stack.enter_context(patch.object(recovery,'validate_stored_profile',return_value=True))
        self.stack.enter_context(patch.object(recovery.protocol,'verify_selected',side_effect=self.runtime.verify_selected))
        self.stack.enter_context(patch.object(recovery.financial,'verify_account',side_effect=self.runtime.verify_account))
        self.stack.enter_context(patch.object(recovery.time,'time_ns',return_value=1700000005000000000))

    def cancel(self,**kwargs):
        values={'journal_sha256':self.runtime.journal_hash,'request_name':'cancel-C'};values.update(kwargs)
        return self.session.cancel_pending(self.runtime,2,'LocalGovC',**values)
    def register(self,**kwargs):
        values={'cancel_request_name':'cancel-C','request_name':'register-C'};values.update(kwargs)
        return self.session.register_slot(self.runtime,2,'LocalGovC',**values)
    def record(self,name='cancel-C'):
        return recovery.setup.read_public(str(self.session.directory/('request-'+name+'.json')))
    def protected_old(self):
        db=self.runtime.owner._db
        return (list(db.execute('SELECT * FROM protocol_cores')),list(db.execute('SELECT * FROM protocol_work')),
                deepcopy(self.runtime.owner._meta),(self.root/'live-workload.json').read_bytes(),
                (self.root/'public/pin.json').read_bytes(),(self.root/'public/producer-2.json').read_bytes())
    def effects(self):return [name for name,args in self.runtime.calls if name in ('protocol.operation_sign','protocol.operation_submit','POST')]

    def test_constructor_is_inert(self):
        self.assertFalse(self.session.directory.exists());self.assertEqual(self.session.snapshot()['requests'],[])
        self.assertFalse(self.session.directory.exists());self.assertEqual(self.effects(),[])

    def test_exact_cancellation_preserves_history_and_quarantines_old_slot(self):
        before=self.protected_old();result=self.cancel()
        self.assertEqual(result['state'],'NONCE_CANCELLED');self.assertEqual(result['new_batch_number'],'73')
        self.assertEqual(result['broadcast_attempts'],1);self.assertEqual(self.runtime.nonce,72)
        self.assertEqual(self.runtime.account.next_nonce,72);self.assertEqual(self.protected_old(),before)
        value=operations.decode_authorization(self.runtime.account.original('73'),self.runtime.pin)
        self.assertEqual(value['intent']['cancel']['replaces'],self.runtime.transaction)
        self.assertEqual(value['fee']['body']['nonce'],'71')
        self.assertNotEqual(result['authorization_id'],self.runtime.transaction)
        quarantine=self.session.snapshot()['quarantine']
        self.assertTrue(quarantine['scheduling_only']);self.assertFalse(quarantine['retired'])
        self.assertEqual(quarantine['producer_slot'],0);self.assertFalse(self.session.directory.is_relative_to(self.root/'public'))

    def test_separate_registration_requires_cancel_receipt_and_exact_owned_registry(self):
        self.cancel();before=self.protected_old();result=self.register()
        self.assertEqual(result['state'],'PRODUCER_REGISTERED');self.assertEqual(result['new_batch_number'],'74')
        self.assertEqual(self.runtime.nonce,73);self.assertEqual(self.runtime.account.next_nonce,73)
        self.assertEqual(self.runtime.registered['invite']['body']['producer_key'],public_key(304).pubkey().hex())
        self.assertEqual(self.protected_old(),before)
        self.assertEqual(self.effects().count('protocol.operation_sign'),2);self.assertEqual(self.effects().count('POST'),2)

    def test_repeated_and_cold_requests_only_audit_exact_outcomes(self):
        self.cancel();self.register();self.runtime.calls.clear()
        self.session=recovery.RecoverySession(self.root,self.budget.check_budget)
        self.assertEqual(self.cancel()['state'],'NONCE_CANCELLED');self.assertEqual(self.register()['state'],'PRODUCER_REGISTERED')
        self.assertEqual(self.effects(),[])

    def test_request_payload_or_old_journal_drift_stops_without_effects(self):
        self.cancel();self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'PAYLOAD_CHANGED'):self.cancel(max_fee_atomic='999999')
        old=deepcopy(self.runtime.old);old['inflight']['before_nonce']=70
        (self.root/'live-workload.json').write_bytes(pack(old))
        with self.assertRaisesRegex(ValueError,'OLD_JOURNAL'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_nonpending_nonce_and_signing_nonce_drift_cannot_create_an_authorization(self):
        self.runtime.nonce=72
        with self.assertRaisesRegex(ValueError,'NONCE_NOT_PENDING'):self.cancel()
        self.runtime.nonce=71;self.runtime.account.next_nonce=73
        with self.assertRaisesRegex(ValueError,'NONCE_NOT_PENDING'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_sign_failure_consumes_request_and_never_signs_again(self):
        self.runtime.fail_sign=True
        with self.assertRaisesRegex(ValueError,'SIGN_FAILURE'):self.cancel()
        self.assertEqual(self.record()['state'],'SIGNING');self.runtime.calls.clear()
        with self.assertRaises(ValueError):self.cancel()
        self.assertEqual(self.effects(),[])
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_BUDGET'):self.cancel(request_name='different-cancel')

    def test_uncertain_post_and_subsequent_receipt_audit_never_repost(self):
        self.runtime.fail_post=True
        with self.assertRaises(OSError):self.cancel()
        self.assertTrue(self.record()['may_have_broadcast']);self.assertEqual(self.effects().count('POST'),1)
        self.assertEqual(self.record()['broadcast_attempts'],1)
        self.assertFalse(self.record()['attempt_count_is_lower_bound'])
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'OUTCOME_UNRESOLVED'):self.cancel()
        self.assertEqual(self.effects(),[])
        self.runtime.apply(self.runtime.account.original('73'))
        self.assertEqual(self.cancel()['state'],'NONCE_CANCELLED');self.assertEqual(self.effects(),[])

    def test_crash_while_submission_check_is_proof_only_even_if_protected_unsent(self):
        dispatch=self.runtime.dispatch
        def interrupted(command,args):
            if command=='protocol.operation_submit':raise OSError('fixture interruption before protected claim')
            return dispatch(command,args)
        with patch.object(self.runtime,'dispatch',side_effect=interrupted):
            with self.assertRaises(OSError):self.cancel()
        self.assertEqual(self.record()['state'],'SUBMISSION_CHECK');self.assertTrue(self.record()['may_have_broadcast'])
        self.assertTrue(self.record()['attempt_count_is_lower_bound'])
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'OUTCOME_UNRESOLVED'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_prepost_local_states_can_continue_but_make_only_one_post(self):
        self.runtime.responses=['WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WORK_ATTEMPTS_FINISHED','MEMPOOL_ACCEPTED']
        observed=[]
        self.runtime.post_hook=lambda:observed.append(self.record())
        self.assertEqual(self.cancel()['state'],'NONCE_CANCELLED')
        self.assertEqual(self.effects().count('protocol.operation_submit'),4);self.assertEqual(self.effects().count('POST'),1)
        self.assertEqual(len(observed),1);self.assertEqual(observed[0]['state'],'SUBMISSION_CHECK')
        self.assertTrue(observed[0]['may_have_broadcast']);self.assertIn('authorization_id',observed[0])

    def test_wrong_cancel_receipt_cannot_unlock_registration(self):
        self.cancel();self.runtime.calls.clear()
        receipt=next(iter(self.runtime.receipts.values()));receipt['authorization_id']='f'*64
        with self.assertRaisesRegex(ValueError,'OUTCOME_UNRESOLVED'):self.register()
        self.assertEqual(self.effects(),[])

    def test_registration_receipt_without_exact_registry_never_passes(self):
        self.cancel();dispatch=self.runtime.dispatch
        def wrong_registry(command,args):
            result=dispatch(command,args)
            if command=='protocol.operation_submit' and self.runtime.registered is not None:
                self.runtime.registered['invite']['body']['reward_account']=public_key(600).pubkey().hex()
            return result
        with patch.object(self.runtime,'dispatch',side_effect=wrong_registry):
            with self.assertRaisesRegex(ValueError,'CLIENT_TIMEOUT'):self.register(timeout_seconds=.15)
        self.assertEqual(self.effects().count('POST'),2)
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'REGISTRY_UNRESOLVED'):self.register()
        self.assertEqual(self.effects(),[])

    def test_registration_requires_cancel_and_slot_one_before_any_effect(self):
        with self.assertRaisesRegex(ValueError,'CANCELLATION_REQUIRED'):self.register()
        with self.assertRaisesRegex(ValueError,'RECOVERY_SLOT'):self.register(producer_slot=0)
        self.assertEqual(self.effects(),[])

    def test_legacy_unknown_mapping_is_validated_read_only_and_survives_later_migration(self):
        meta=self.runtime.owner._meta['protocol_producer'];meta['schema']=LEGACY_SCHEMA;meta.pop('broadcast')
        before=self.protected_old()
        with patch.object(recovery,'validate_stored_profile',return_value=True) as validate:
            self.assertEqual(self.cancel()['state'],'NONCE_CANCELLED')
        validate.assert_called_once();self.assertEqual(self.protected_old(),before)
        meta['schema']=PRODUCER_SCHEMA;meta['broadcast']={self.runtime.block:'LEGACY_UNKNOWN'}
        self.runtime.calls.clear();self.assertEqual(self.cancel()['state'],'NONCE_CANCELLED');self.assertEqual(self.effects(),[])

    def test_missing_current_marker_and_invalid_legacy_store_fail_before_fees(self):
        meta=self.runtime.owner._meta['protocol_producer'];meta.pop('broadcast')
        with self.assertRaisesRegex(ValueError,'OLD_ATTEMPT'):self.cancel()
        meta['schema']=LEGACY_SCHEMA
        with patch.object(recovery,'validate_stored_profile',side_effect=ValueError('GG_PROTOCOL_SIGNING_HEAD')):
            with self.assertRaisesRegex(ValueError,'SIGNING_HEAD'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_bounds_owner_and_task_budget_are_enforced_before_new_signatures(self):
        for kwargs in ({'max_fee_atomic':'1000001'},{'max_fee_atomic':'01'},{'timeout_seconds':46},{'request_name':'../bad'}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):self.cancel(**kwargs)
        self.runtime.owner.root=self.root.parent/'foreign-owner'
        with self.assertRaisesRegex(ValueError,'PROFILE_ROOT'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_duplicate_new_cancellation_request_cannot_exceed_two_fee_budget(self):
        self.cancel()
        # Same-name audit is allowed; a differently named cancellation cannot
        # consume another signature even when local metadata is made current.
        with self.assertRaises(ValueError):self.cancel(request_name='cancel-again')
        self.assertEqual(self.effects().count('protocol.operation_sign'),1)
        self.assertEqual(self.effects().count('POST'),1)

    def test_unreadable_guard_after_failed_post_keeps_unknown_attempt_lower_bound(self):
        status=self.runtime.account.operation_submission_status
        def unreadable(raw):
            if 'ATTEMPTED' in self.runtime.account.statuses.values():raise ValueError('GG_PUBLIC_STATUS_UNAVAILABLE')
            return status(raw)
        self.runtime.fail_post=True
        with patch.object(self.runtime.account,'operation_submission_status',side_effect=unreadable):
            with self.assertRaises(OSError):self.cancel()
        record=self.record();self.assertTrue(record['may_have_broadcast'])
        self.assertEqual(record['attempt_status'],'UNKNOWN');self.assertTrue(record['attempt_count_is_lower_bound'])
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'OUTCOME_UNRESOLVED'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_local_work_budget_is_finite_and_does_not_consume_a_post(self):
        self.runtime.responses=['WORK_ATTEMPTS_FINISHED']*3
        with patch.object(recovery,'MAX_SUBMIT_CALLS',3):
            with self.assertRaisesRegex(ValueError,'WORK_BUDGET'):self.cancel()
        self.assertEqual(self.effects().count('protocol.operation_submit'),3)
        self.assertEqual(self.effects().count('POST'),0);self.assertEqual(self.record()['broadcast_attempts'],0)
        self.assertFalse(self.record()['may_have_broadcast'])
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError,'OUTCOME_UNRESOLVED'):self.cancel()
        self.assertEqual(self.effects(),[])

    def test_registration_wait_deadline_precedes_new_fee_signature(self):
        self.cancel();self.runtime.calls.clear()
        with patch.object(recovery,'assess_work_window',return_value={'ready':False,'reason':'PUBLIC_WAIT'}):
            with self.assertRaisesRegex(ValueError,'CLIENT_TIMEOUT'):self.register(timeout_seconds=.1)
        self.assertEqual(self.effects(),[])
        self.assertFalse((self.session.directory/'request-register-C.json').exists())

    def test_control_contention_uses_the_same_deadline_without_signing(self):
        entered,release=threading.Event(),threading.Event()
        def held():
            with self.runtime._control:entered.set();release.wait(2)
        thread=threading.Thread(target=held);thread.start();self.assertTrue(entered.wait(1))
        try:
            with self.assertRaisesRegex(ValueError,'CLIENT_TIMEOUT'):self.cancel(timeout_seconds=.05)
        finally:release.set();thread.join(1)
        self.assertFalse(thread.is_alive());self.assertEqual(self.effects(),[])

    def test_separate_recovery_sessions_share_one_fee_signature_and_one_post(self):
        other=recovery.RecoverySession(self.root,self.budget.check_budget);barrier=threading.Barrier(2);results=[]
        def run(session):
            barrier.wait()
            try:results.append(session.cancel_pending(self.runtime,2,'LocalGovC',journal_sha256=self.runtime.journal_hash,request_name='cancel-C')['state'])
            except Exception as error:results.append(str(error))
        threads=[threading.Thread(target=run,args=(session,)) for session in (self.session,other)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(3)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(results,['NONCE_CANCELLED']*2)
        self.assertEqual(self.effects().count('protocol.operation_sign'),1);self.assertEqual(self.effects().count('POST'),1)

    def test_changed_scheduling_quarantine_blocks_registration(self):
        self.cancel();self.runtime.calls.clear()
        path=self.session.directory/'quarantine.json';value=recovery.setup.read_public(str(path))
        value['target']['old_block']='e'*64;path.write_bytes(pack(value))
        with self.assertRaisesRegex(ValueError,'QUARANTINE_CHANGED'):self.register()
        self.assertEqual(self.effects(),[])

    def test_request_size_cap_preserves_the_existing_record(self):
        self.cancel();path=self.session.directory/'request-cancel-C.json';before=path.read_bytes()
        value=self.record();value['oversized']='x'*recovery.MAX_BYTES
        with self.assertRaisesRegex(ValueError,'JOURNAL_LIMIT'):self.session._save(path,value)
        self.assertEqual(path.read_bytes(),before)


class RecoveryRealOwnerTests(unittest.TestCase):
    """Exercise _old with an actual sealed NodeProfile and a cold reopen.

    SDK registry lookup remains the declared broadcast-guard fixture seam.
    The owner lease, v7 tables, protected head, producer history, core/work
    signatures and cold validation are real; no native process is started.
    """
    bind=owner_guard.ProtectedBroadcastGuardTests.bind

    def setUp(self):
        create=nodes.NodeProfile.create
        with patch.object(nodes.NodeProfile,'create',side_effect=lambda name,config:create('LocalOwnerC',config)):
            owner_guard.ProtectedBroadcastGuardTests.setUp(self)
        self.engine.submit_pending(self.key)
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20;self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        sender=public_key(303);recipient=public_key(500).pubkey().hex()
        body=protocol.quote_payment(self.pin['genesis'],self.pin['genesis_hash'],sender.pubkey().hex(),recipient,'1000000',71)
        payment={'body':body,'signature':sender.sign_message(pack(body)).hex()}
        raw=pack({'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'payments':[payment]})
        block=self.engine.produce(self.key,[payment])['block'];self.engine.mine(block,attempts=1)
        legacy=deepcopy(self.profile._meta['protocol_producer']);legacy['schema']=LEGACY_SCHEMA;legacy.pop('broadcast')
        self.engine._save(legacy)
        self.profile.close();self.profile=nodes.NodeProfile.open('LocalOwnerC');self.profiles.append(self.profile)
        self.assertFalse(hasattr(self.profile,'_check'))
        runtime=FixtureRuntime(self.budget.path);fixture_owner=runtime.owner
        self.addCleanup(fixture_owner._db.close);self.addCleanup(os.close,fixture_owner._lease)
        runtime.owner=self.profile;runtime.pin=self.pin;runtime.node.anchor=self.pin
        runtime.node.node_key=self.pin['genesis']['protocol']['initial_producers'][0]['body']['node_key']
        runtime.account.originals['72']=raw;runtime.block=block;runtime.transaction=wire.intent_id(pack(payment))
        old=deepcopy(runtime.old);old['genesis_hash']=self.pin['genesis_hash']
        old['inflight'].update(block=block,transaction_id=runtime.transaction,signed_document_hash=hashlib.sha256(raw).hexdigest())
        (self.budget.path/'live-workload.json').write_bytes(pack(old));runtime.journal_hash=recovery._digest(old)
        invite=self.pin['genesis']['protocol']['initial_producers'][0]
        (self.budget.path/'public/pin.json').write_bytes(pack(self.pin))
        (self.budget.path/'public/producer-2.json').write_bytes(pack(invite))
        manifest=recovery.setup.read_public(str(self.budget.path/'topology.json'))
        manifest.update(genesis_hash=self.pin['genesis_hash'],chain_id=self.pin['genesis']['chain_id'])
        manifest['files'].update({'public/pin.json':recovery._digest(self.pin),'public/producer-2.json':recovery._digest(invite)})
        (self.budget.path/'topology.json').write_bytes(pack(manifest))
        self.runtime=runtime;self.session=recovery.RecoverySession(self.budget.path,self.budget.check_budget)

    def old(self):
        # A two-core disposable history exercises the exact production owner
        # API; only the task-specific expected creator sequence is shortened.
        with patch.object(recovery,'OLD_SEQUENCE',2):
            return self.session._old(self.runtime,2,'LocalGovC',self.runtime.journal_hash,self.budget.check_budget)

    def test_cold_real_owner_full_validation_uses_actual_lifecycle_without_check_method(self):
        before=deepcopy(self.profile._meta);changes=self.profile._db.total_changes
        with patch.object(recovery,'validate_stored_profile',wraps=recovery.validate_stored_profile) as validate:
            account,target=self.old()
        validate.assert_called_once();self.assertIs(account,self.runtime.account)
        self.assertEqual(target['old_marker'],'LEGACY_UNKNOWN')
        self.assertEqual(self.profile._meta,before);self.assertEqual(self.profile._db.total_changes,changes)
        self.assertIsNotNone(self.profile._lease);self.assertEqual(self.runtime.calls,[])

    def test_real_owner_missing_lease_or_fault_cannot_reach_recovery(self):
        lease=self.profile._lease
        try:
            self.profile._lease=None
            with self.assertRaisesRegex(ValueError,'OWNER_UNAVAILABLE'):self.old()
        finally:self.profile._lease=lease
        try:
            self.profile._failed=True
            with self.assertRaisesRegex(ValueError,'OWNER_UNAVAILABLE'):self.old()
        finally:self.profile._failed=False
        self.assertEqual(self.runtime.calls,[])

    def test_real_owner_db_change_invalidates_validation_cache_before_any_effect(self):
        self.old()
        self.profile._db.execute('UPDATE protocol_cores SET wire_hash=? WHERE identifier=?',('f'*64,self.runtime.block))
        with self.assertRaises(ValueError):self.old()
        self.assertEqual(self.runtime.calls,[])


if __name__=='__main__':unittest.main()
