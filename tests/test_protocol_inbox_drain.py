"""Drain races/recovery with real signed originals and protected inbox files.

The core index/producer callbacks and SDK account/creator/receipt lookups are
explicit lifecycle policy doubles. They are NOT certificates, native execution
or a live network. Payment, producer and inbox-admission signatures are real.
The independent four-SDK runtime test remains the monetary acceptance proof.
"""
import base64
from contextlib import ExitStack, nullcontext
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_protocol_runtime as runtime, gg_protocol_inbox as inbox
from backend import gg_protocol_producer as producer, gg_financial_protocol as protocol
from backend import gg_financial_dag as financial, gg_financial_wire as wire
from backend import gg_node_store as nodes, portable_wallet_vault as vault
from backend.gg_native_resources import LiveWorkBudget
from backend.gg_node_store import pack, unpack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_durable_node_store import configuration
from tests.test_protocol_integrated_profiles import public_protocol_pin, originals
from tests.test_financial_general_clients import public_key
from tests.test_financial_account import policy_packet, account_policy


class RetiringCoreIndex:
    """Real SQLite rows; callback runs after a selected read, like reconcile."""
    def __init__(self, db): self.db=db;self.after_read=None
    def execute(self, sql, values=()):
        cursor=self.db.execute(sql,values)
        if self.after_read is not None and sql.startswith('SELECT core IS NULL'):
            rows=cursor.fetchall();callback=self.after_read;self.after_read=None;callback()
            return SimpleNamespace(fetchone=lambda:rows[0] if rows else None)
        return cursor


class CapturedForwarder:
    """A scheduled worker, run synchronously by the policy test when needed."""
    instances=[]
    def __init__(self,*,target,args,name,daemon):
        self.target=target;self.args=args;self.name=name;self.live=False;self.instances.append(self)
    def start(self):self.live=True
    def is_alive(self):return self.live
    def run(self):
        try:self.target(*self.args)
        finally:self.live=False


class ObservedContentionLock:
    """Real reentrant lock; report only a failed nonblocking reservation."""
    def __init__(self):self.lock=threading.RLock();self.contended=threading.Event()
    def acquire(self,blocking=True,timeout=-1):
        result=self.lock.acquire(blocking,timeout) if blocking else self.lock.acquire(False)
        if not result:self.contended.set()
        return result
    def release(self):self.lock.release()


class InboxDrainTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='gg-inbox-drain-');self.addCleanup(self.temporary.cleanup)
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(nodes,'ROOT',self.budget.path/'nodes'))
        self.stack.enter_context(vault.session('PUBLIC disposable queue regression password'))
        self.owner=nodes.NodeProfile.create('DrainOwner',configuration());self.addCleanup(self.owner.close)
        self.identity,self.creators=self.owner.signers();self.creator=self.creators[0];self.key=self.creator.pubkey().hex()
        self.pin=public_protocol_pin();genesis=deepcopy(self.pin['genesis'])
        invite=deepcopy(genesis['protocol']['initial_producers'][0]);body=invite['body']
        body.update(owner_peer_key=self.identity.pubkey().hex(),producer_key=self.key)
        # Exact existing producer-invite domain; validate_pin checks all PoPs.
        message=b'GG-FINANCIAL-PRODUCER-REGISTRATION-v1\0'+pack(body)
        invite.update(owner_signature=self.identity.sign_message(message).hex(),
                      producer_signature=self.creator.sign_message(message).hex(),
                      node_signature=public_key(301).sign_message(message).hex())
        genesis['protocol']['initial_producers']=[invite];genesis['financial_dag']['producers']=[self.key]
        self.pin=protocol.validate_pin({'genesis':genesis,'genesis_hash':hashlib.sha256(pack(genesis)).hexdigest()})
        self.raw=originals(self.pin,count=96);self.payments=unpack(self.raw)['payments']
        self.source=self.pin['genesis']['financial_dag']
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE protocol_cores(identifier TEXT PRIMARY KEY,producer TEXT,sequence INTEGER,core BLOB)')
        self.db.execute('CREATE INDEX protocol_active ON protocol_cores(producer,sequence) WHERE core IS NOT NULL')
        self.index=RetiringCoreIndex(self.db);self.cores={};self.signed=[]
        self.controller=runtime.ProtocolRuntime()
        self.controller.owner=SimpleNamespace(_lock=self.owner._lock,_db=self.index,descriptor=self.owner.descriptor)
        self.packet=policy_packet(self.pin,public_key(0).pubkey().hex(),nonce=0,height=1)
        self.selected_sequence=1;self.outcome='REJECTED_FUNDS';self.lookups=[]
        self.node=SimpleNamespace(anchor=self.pin,binary=Path('PUBLIC-SDK-LOOKUP-POLICY-SEAM'),_stamp=None,_lock=threading.RLock(),
                                  selected_proof=self.selected_proof)
        self.controller.node=self.node;self.controller._check_work=lambda:None
        self.engine=SimpleNamespace(_verified_original=self.verified_original,verified_work_scope=lambda **_:nullcontext(),
            produce_batch=Mock(side_effect=self.produce_batch))
        self.controller.producer=self.engine
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.stack.enter_context(patch.object(protocol,'verify_selected',side_effect=self.registry_policy))
        self.issue([],1,retired=True)
        self.book=inbox.ProtocolInbox(self.owner,self.pin)
        self.entry=self.book.accept(self.raw,self.key);self.controller._inbox=self.book

    def registry_policy(self,packet,trust,**options):
        # Only this explicitly declared SDK lookup seam is replaced. No caller
        # treats these dictionaries as cryptographically verified certificates.
        value=packet['financial_registry']['PUBLIC_policy_record']
        return {'financial_registry_exists':True,'financial_registry_value':base64.b64encode(pack(value)).decode()}

    def selected_proof(self,kind,selector,*,packet=None):
        self.lookups.append((kind,deepcopy(selector),deepcopy(packet)))
        if kind=='account':
            self.assertIsNone(packet);return deepcopy(self.packet)
        self.assertIsNotNone(packet)
        expected={name:self.packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in self.packet else set())}
        self.assertEqual(packet,expected)
        self.assertEqual(packet['state']['height'],self.packet['state']['height'])
        self.assertEqual(packet['state']['state_root'],self.packet['state']['state_root'])
        self.assertNotIn('financial_account',packet);self.assertNotIn('expected_financial_account',packet)
        if kind=='registry':
            return {**deepcopy(packet),'financial_registry':{'PUBLIC_policy_record':{'sequence':str(self.selected_sequence)}}}
        if kind=='receipt':return {**deepcopy(packet),'financial_receipt':{'receipt':{'leaf':{'outcome':self.outcome}}}}
        raise AssertionError(kind)

    def issue(self,payments,sequence,*,retired=False):
        parent=next((identifier for identifier,raw in self.cores.items() if int(unpack(raw)['body']['sequence'])==sequence-1),
                    hashlib.sha256(b'PUBLIC-unit-origin').hexdigest())
        body={'created_at_ns':self.source['started_at_ns'],'epoch':'1','genesis_hash':self.pin['genesis_hash'],
              'parents':[parent],'payment_root':wire.payment_root(payments),'payments':deepcopy(payments),
              'producer_key':self.key,'rank':str(sequence),'schema':'gg.financial-dag.block.v2','sequence':str(sequence),
              'source_hash':financial.source_hash(self.source)}
        core={'body':body,'signature':self.creator.sign_message(financial.DOMAIN+b'DAG-BLOCK-SIGN-v2\0'+pack(body)).hex()}
        raw=pack(core);producer.decode_core(raw,self.pin,authenticate_accounts=True)
        identifier=producer.core_id(core);self.cores[identifier]=raw;self.signed.append(identifier)
        self.db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?)',(identifier,self.key,sequence,None if retired else raw))
        return identifier

    def verified_original(self,identifier,*,check):
        raw=self.cores[identifier]
        return raw,producer.decode_core(raw,self.pin,authenticate_accounts=True,check=check)

    def produce_batch(self,key,payments,size,*,check):
        check();self.assertEqual(key,self.key)
        if type(payments) is wire._AuthenticatedPayments:
            payments=payments.rows()
        next_sequence=self.db.execute('SELECT COALESCE(max(sequence),0)+1 FROM protocol_cores WHERE producer=?',(key,)).fetchone()[0]
        return [{'block':self.issue(payments[start:start+size],next_sequence+offset)}
                for offset,start in enumerate(range(0,len(payments),size))]

    def schedule(self):
        self.controller._schedule_inbox();return self.controller._drains[self.key]

    def window(self,*,count=1,size=5000):
        self.entry.remember_window({'floor_sequence':'1','first_nonce':'0','count':count,'size':size})

    def local_account(self):
        # Separate local AccountProfile interface seam; exact signed document
        # bytes and all queue logic remain the same, with no InboxEntry branch.
        value=SimpleNamespace(name='PUBLIC-local-account',_lock=threading.RLock(),_account=None,
                              _nonce=inbox.InboxEntry._nonce,public_address=self.entry.public_address)
        def pending(packet):value._account=account_policy(packet,self.pin,value.public_address());return self.raw if int(value._account['financial_account']['nonce'])<96 else None
        value.pending=pending;value.snapshot=lambda:{'next_signing_nonce':'96'}
        self.controller.accounts[value.name]=value
        self.controller._drains[self.key]={'profile':value.name,'size':5000,'state':'DURABLE_ORIGINALS','issued':{},'remaining_originals':None}
        return value

    def test_exact_96_known_core_waits_when_reconcile_retires_between_sql_reads(self):
        identifier=self.issue(self.payments,2);drain=self.schedule();drain['issued'][identifier]={'first':0,'last':95}
        self.index.after_read=lambda:self.db.execute('UPDATE protocol_cores SET core=NULL WHERE identifier=?',(identifier,))
        with patch.object(self.creator,'sign_message',side_effect=AssertionError('duplicate core signature')):
            result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),2)
        self.assertIsNone(self.db.execute('SELECT core FROM protocol_cores WHERE identifier=?',(identifier,)).fetchone()[0])
        self.assertEqual(drain['issued'][identifier],{'first':0,'last':95})

    def test_same_retirement_race_is_blocked_for_local_account_drain(self):
        identifier=self.issue(self.payments,2);self.local_account()
        self.controller._drains[self.key]['issued'][identifier]={'first':0,'last':95}
        self.index.after_read=lambda:self.db.execute('UPDATE protocol_cores SET core=NULL WHERE identifier=?',(identifier,))
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION');self.engine.produce_batch.assert_not_called()

    def test_refill_preserves_pending_ranges_and_selected_rejection(self):
        self.node.role='VALIDATOR'
        self.node._node={}
        self.node._check_start=lambda:None
        account=self.local_account()
        identifier=self.issue(self.payments,2,retired=True)
        drain=self.controller._drains[self.key]
        drain['issued'][identifier]={'first':0,'last':95}
        args={'profile':account.name,'transactions_per_block':32}

        result=self.controller.dispatch('protocol.submit_account',args)
        self.assertEqual(result['state'],'WAITING_FOR_ACCOUNT_PROOF')
        self.assertIs(self.controller._drains[self.key],drain)
        self.assertEqual(drain['size'],32)
        self.assertEqual(drain['issued'],{identifier:{'first':0,'last':95}})

        self.selected_sequence=2
        result=self.controller.dispatch('protocol.submit_account',args)
        self.assertEqual(result['state'],'PAUSED_SELECTED_REJECTION')
        result=self.controller.dispatch('protocol.submit_account',args)
        self.assertEqual(result['state'],'PAUSED_SELECTED_REJECTION')
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(len(self.signed),2)

    def test_newer_retirement_does_not_mix_old_account_with_new_receipt(self):
        identifier=self.issue(self.payments,2,retired=True);drain=self.schedule();drain['issued'][identifier]={'first':0,'last':95}
        self.selected_sequence=1
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_ACCOUNT_PROOF')
        self.assertEqual([kind for kind,_,_ in self.lookups],['account','registry'])
        self.engine.produce_batch.assert_not_called();self.assertIsNone(self.entry._body['paused_nonce'])

    def test_selected_rejection_uses_same_base_certificate_and_pauses_without_resigning(self):
        identifier=self.issue(self.payments,2,retired=True);drain=self.schedule();drain['issued'][identifier]={'first':0,'last':95}
        self.selected_sequence=2
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'PAUSED_SELECTED_REJECTION');self.assertEqual(result['outcome'],'REJECTED_FUNDS')
        self.assertEqual(self.entry._body['paused_nonce'],'0');self.assertNotIn(self.key,self.controller._drains)
        self.assertEqual([kind for kind,_,_ in self.lookups],['account','registry','receipt'])
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),2)

    def test_retired_core_receipt_congestion_waits_at_the_same_nonce_boundary(self):
        identifier=self.issue(self.payments,2,retired=True)
        drain=self.schedule()
        drain['issued'][identifier]={'first':0,'last':95}
        self.selected_sequence=2
        retained=deepcopy(self.entry._body)
        selected=self.node.selected_proof

        def deferred(kind,selector,*,packet=None):
            if kind=='receipt':raise runtime.OwnedCertificateReadDeferred('RECEIPT_PROOF_BUSY')
            return selected(kind,selector,packet=packet)

        with patch.object(self.node,'selected_proof',side_effect=deferred):
            result=self.controller._prepare_mining_drain(self.key,check=self.controller._check_work)
        self.assertEqual(result,{'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'RECEIPT_PROOF_BUSY',
                                'payments_executed_asserted':False})
        self.assertEqual(drain['issued'],{identifier:{'first':0,'last':95}})
        self.assertEqual(self.entry._body,retained)
        self.assertEqual(self.entry.raw,self.raw)
        result=self.controller._prepare_mining_drain(self.key,check=self.controller._check_work)
        self.assertEqual(result['state'],'PAUSED_SELECTED_REJECTION')
        self.assertEqual(result['outcome'],'REJECTED_FUNDS')
        self.assertEqual([kind for kind,_,_ in self.lookups],['account','registry','account','registry','receipt'])
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(len(self.signed),2)

    def test_pinned_registry_retains_committee_chain_without_account_payload_extras(self):
        identifier=self.issue(self.payments,2,retired=True);drain=self.schedule();drain['issued'][identifier]={'first':0,'last':95}
        self.packet['committee_transitions']=[]
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_ACCOUNT_PROOF')
        pinned=self.lookups[-1][2]
        self.assertEqual(pinned['committee_transitions'],[])
        self.assertNotIn('financial_account',pinned);self.engine.produce_batch.assert_not_called()

    def test_existing_pending_prefix_is_adopted_even_without_window_or_issued_map(self):
        identifier=self.issue(self.payments,2);drain=self.schedule()
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(drain['issued'],{identifier:{'first':0,'last':95}})
        self.assertEqual(self.entry._body['window']['floor_sequence'],'1')
        self.engine.produce_batch.assert_not_called()

    def test_repeat_run_plan_binds_the_preserved_relay_window(self):
        from backend.gg_testnet_plan_approval import _five_wallet_relay_input

        def plan_inputs():
            return _five_wallet_relay_input(self.book.root,self.pin,self.book.owner_key,set())

        sender, before=plan_inputs()
        self.window()
        admission=self.book.root/(before[1]+'.admission.json')
        saved=admission.read_bytes()
        self.assertEqual(plan_inputs(),(sender,[hashlib.sha256(saved).hexdigest(),before[1]]))
        self.assertNotEqual(hashlib.sha256(saved).hexdigest(),before[0])
        self.assertEqual(admission.read_bytes(),saved)
        self.assertEqual((self.book.root/(before[1]+'.document')).read_bytes(),self.raw)

        invalid=deepcopy(self.entry._body)
        invalid['window']['first_nonce']=invalid['end_nonce']
        self.book._save(invalid)  # An owned signature cannot make an out-of-range reservation valid.
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_INBOX_SIGNING_WINDOW'):
            plan_inputs()
        self.engine.produce_batch.assert_not_called()

    def test_matching_96_prefix_before_empty_core_stays_issued_after_retirement_and_cold_reload(self):
        prefix=self.issue(self.payments,2);trailing=self.issue([],3);drain=self.schedule()
        with patch.object(self.creator,'sign_message',side_effect=AssertionError('duplicate queue core signature')):
            result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_EXISTING_CREATOR_CORES')
        self.assertEqual(drain['issued'],{prefix:{'first':0,'last':95}})
        self.assertEqual(self.entry._body['window'],{'floor_sequence':'1','first_nonce':'0','count':1,'size':5000})
        self.assertNotIn(trailing,drain['issued'])
        self.db.execute('UPDATE protocol_cores SET core=NULL WHERE sequence>=2')
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_ACCOUNT_PROOF')
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),3)
        self.book=inbox.ProtocolInbox(self.owner,self.pin);self.entry=self.book.entries[hashlib.sha256(self.raw).hexdigest()]
        self.controller._inbox=self.book;self.controller._drains.clear();self.controller._relayed_sources.clear()
        recovered=self.schedule()
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_ACCOUNT_PROOF')
        self.assertEqual(recovered['issued'],{prefix:{'first':0,'last':95}})
        self.assertEqual(self.entry._body['window']['count'],1)
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),3)

    def test_empty_persisted_window_does_not_cache_missing_core_before_first_issue(self):
        self.window();drain=self.schedule()
        self.controller._recover_inbox_window(self.entry,drain,0,check=self.controller._check_work)
        self.assertNotIn('window_loaded',drain)
        first=self.controller._fill_drain(self.key)
        self.assertEqual(first['state'],'DURABLE_SIGNED_CORE_WINDOW');self.assertEqual(len(first['cores']),1)
        self.assertEqual(self.engine.produce_batch.call_count,1)
        again=self.controller._fill_drain(self.key)
        self.assertEqual(again['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(self.engine.produce_batch.call_count,1);self.assertEqual(len(self.signed),2)

    def test_budgeted_inbox_window_survives_interrupted_signing_and_can_grow_next_window(self):
        self.schedule()
        limit=runtime._CORE_ENVELOPE_RESERVE+sum(4*((len(pack(row))+3)//3) for row in self.payments[:16])
        self.node.work_budget=SimpleNamespace(staging_limit=lambda:limit,
            submission_transport_rate=lambda:2_000_000,working=nullcontext)
        with patch.object(wire._AuthenticatedPayments,'rows',side_effect=AssertionError('Sizing materialized an authenticated payment')), \
                patch.object(self.engine,'produce_batch',side_effect=OSError('PUBLIC interrupted before signing')):
            with self.assertRaisesRegex(OSError,'interrupted before signing'):
                self.controller._fill_drain(self.key)
        self.assertEqual(self.entry._body['window'],{'floor_sequence':'1','first_nonce':'0','count':1,'size':16})
        self.assertEqual(len(self.signed),1)

        self.book=inbox.ProtocolInbox(self.owner,self.pin)
        self.entry=self.book.entries[hashlib.sha256(self.raw).hexdigest()]
        self.controller._inbox=self.book;self.controller._drains.clear();self.controller._relayed_sources.clear()
        drain=self.schedule()
        self.node.work_budget.staging_limit=lambda:1_000_000
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
        self.assertEqual(len(result['cores']),1)
        first=result['cores'][0]['block']
        self.assertEqual(unpack(self.cores[first])['body']['payments'],self.payments[:16])
        self.assertEqual(drain['issued'],{first:{'first':0,'last':15}})
        document_hash=hashlib.sha256(self.raw).hexdigest()
        with patch.object(self.book.owner,'_db',self.db):
            location=self.book.receipt_location(document_hash,'15')
            self.assertEqual((location['block'],location['index']),(first,15))
            self.assertFalse(location['payments_executed_asserted'])
            self.assertEqual(self.book.receipt_location(document_hash,'16')['state'],'RECEIPT_LOCATION_UNAVAILABLE')

        self.db.execute('UPDATE protocol_cores SET core=NULL WHERE identifier=?',(first,))
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=16,height=3)
        result=self.controller._fill_drain(self.key)
        self.assertEqual(len(result['cores']),1)
        second=result['cores'][0]['block']
        self.assertEqual(unpack(self.cores[second])['body']['payments'],self.payments[16:])
        self.assertEqual(self.entry._body['window']['first_nonce'],'16')
        self.assertEqual(drain['issued'],{second:{'first':16,'last':95}})

    def test_existing_inbox_window_waits_if_nonce_moves_inside_an_unissued_core(self):
        self.window(count=1,size=16);self.schedule()
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=8,height=2)
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_ACCOUNT_PROOF')
        self.assertEqual(self.entry._body['window']['size'],16)
        self.engine.produce_batch.assert_not_called()

    def test_budgeted_inbox_window_waits_if_another_core_appears_before_reservation(self):
        self.schedule()
        def staging_limit():
            self.issue([],2)
            return 1_000_000
        self.node.work_budget=SimpleNamespace(staging_limit=staging_limit,
            submission_transport_rate=lambda:2_000_000,working=nullcontext)
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_EXISTING_CREATOR_CORES')
        self.assertIsNone(self.entry._body['window'])
        self.engine.produce_batch.assert_not_called()

    def test_new_window_uses_owned_sender_certificate_when_not_supplied_by_miner(self):
        drain=self.schedule()
        node=runtime.OwnedProtocolNode.__new__(runtime.OwnedProtocolNode)
        node.anchor=self.pin
        node._node={}
        node._verified_native_epoch=node._node
        node._fault=''
        node.process_ready=lambda:True
        node._packet={name:self.packet[name] for name in protocol.BASE}
        node.account_witness=Mock(return_value=self.packet)
        node.work_budget=LiveWorkBudget(None)
        self.controller.node=node
        closed={'ready':False,'reason':'EPOCH_HEADROOM','certificate_height':2,
            'epoch_end_ns':10_000_000_000}
        opened={'ready':True,'reason':'READY','epoch_headroom_ns':7_000_000_000}
        with patch.object(runtime,'assess_work_window',side_effect=[closed,opened]) as assess:
            wait=self.controller._fill_drain(self.key)
            self.assertEqual(wait['reason'],'EPOCH_HEADROOM')
            self.assertEqual(drain['issued'],{})
            self.assertIsNone(self.entry._body['window'])
            self.engine.produce_batch.assert_not_called()
            result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
        self.assertEqual([call.args[0] for call in assess.call_args_list],[node._packet,node._packet])
        self.engine.produce_batch.assert_called_once()

    def test_new_complete_window_does_not_fetch_retired_original_between_blocks(self):
        drain=self.schedule()
        drain['size']=32
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
        first,second,third=[row['block'] for row in result['cores']]
        self.assertEqual(drain['window_loaded'],pack(self.entry._body['window']))
        self.db.execute('UPDATE protocol_cores SET core=NULL WHERE identifier=?',(first,))
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=32,height=3)
        with patch.object(self.engine,'_verified_original',side_effect=AssertionError('already verified window fetched again')):
            followup=self.controller._fill_drain(self.key)
        self.assertEqual(followup['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(drain['issued'],{second:{'first':32,'last':63},third:{'first':64,'last':95}})
        self.assertEqual(self.engine.produce_batch.call_count,1)

    def test_inbox_uses_current_reconciled_certificate_for_one_account_verification(self):
        self.issue(self.payments,2)
        self.schedule()
        node=runtime.OwnedProtocolNode.__new__(runtime.OwnedProtocolNode)
        node.anchor=self.pin
        node._node={}
        node._verified_native_epoch=node._node
        node._tip=(2,'PUBLIC-test-tip')
        node._fault=''
        node._packet={name:self.packet[name] for name in protocol.BASE}
        node.process_ready=lambda:True
        node.account_witness=Mock(return_value=self.packet)
        self.controller.node=node
        registry_packet={**node._packet,'financial_registry':{'PUBLIC_policy_record':{'sequence':'1'}}}
        before=financial.verify_account.call_count
        result=self.controller._fill_drain(self.key,registry_proof=registry_packet)
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
        node.account_witness.assert_called_once_with(self.entry.public_address(),packet=node._packet)
        self.assertEqual(financial.verify_account.call_count-before,1)

    def test_sender_proof_timeout_waits_before_reserving_or_signing_relay_originals(self):
        self._check_sender_proof_deferral(TimeoutError('timed out'), 'ACCOUNT_PROOF_READ_TIMEOUT')

    def test_sender_proof_busy_waits_before_reserving_or_signing_relay_originals(self):
        reason = 'ACCOUNT_PROOF_BUSY'
        self._check_sender_proof_deferral(runtime.OwnedCertificateReadDeferred(reason), reason)

    def _check_sender_proof_deferral(self, error, reason):
        drain=self.schedule()
        before=deepcopy(self.entry._body)
        with patch.object(self.node,'selected_proof',side_effect=error) as read:
            wait=self.controller._prepare_mining_drain(self.key,check=self.controller._check_work)
        read.assert_called_once()
        self.assertEqual(wait,{'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':reason,
            'payments_executed_asserted':False})
        self.assertEqual(self.entry._body,before)
        self.assertEqual(self.entry.raw,self.raw)
        self.assertEqual(drain['issued'],{})
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(self.controller._producer_events[-1]['reason'],reason)

        result=self.controller._prepare_mining_drain(self.key,check=self.controller._check_work)
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
        self.assertEqual(len(result['cores']),1)
        self.assertEqual(self.entry.raw,self.raw)
        self.engine.produce_batch.assert_called_once()

    def test_timeout_after_relay_window_reservation_remains_terminal(self):
        drain=self.schedule()
        self.engine.produce_batch.side_effect=TimeoutError('timed out after window reservation')
        with self.assertRaises(TimeoutError):
            self.controller._prepare_mining_drain(self.key,check=self.controller._check_work)
        self.assertIsNotNone(self.entry._body['window'])
        self.assertEqual(self.entry.raw,self.raw)
        self.assertEqual(drain['issued'],{})
        self.engine.produce_batch.assert_called_once()

    def test_cold_partial_window_and_three_nonce_waves_never_reissue_96_originals(self):
        self.window(count=3,size=32);first=self.issue(self.payments[:32],2)
        self.book=inbox.ProtocolInbox(self.owner,self.pin);self.entry=self.book.entries[hashlib.sha256(self.raw).hexdigest()]
        self.controller._inbox=self.book;drain=self.schedule()
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(drain['issued'][first],{'first':0,'last':31});self.assertNotIn('window_loaded',drain)
        for nonce,sequence in ((32,3),(64,4)):
            self.db.execute('UPDATE protocol_cores SET core=NULL WHERE sequence<?',(sequence,))
            identifier=self.issue(self.payments[nonce:nonce+32],sequence)
            self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=nonce,height=sequence)
            self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_CREATOR_SELECTION')
            self.assertEqual(drain['issued'][identifier],{'first':nonce,'last':nonce+31})
        self.assertIn('window_loaded',drain)
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=96,height=5)
        done=self.controller._fill_drain(self.key)
        self.assertEqual(done['state'],'NONCES_CONSUMED_RECEIPTS_STILL_REQUIRED')
        self.assertNotIn(self.key,self.controller._drains);self.assertEqual(self.book.entries,{})
        self.controller._schedule_inbox();self.assertEqual(self.controller._drains,{})
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),4)
        status=self.book.status(hashlib.sha256(self.raw).hexdigest())
        self.assertFalse(status['payments_executed_asserted'])
        self.assertEqual(status['state'],'NONCES_CONSUMED_OUTCOME_UNRESOLVED')

    def test_local_submission_can_reclaim_a_certified_consumed_receiver_queue(self):
        prior=self.schedule()
        self.node._node=object();self.node._check_start=lambda:None;self.node.role='VALIDATOR'
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=95,height=2)
        local=SimpleNamespace(name='LocalQueue',_lock=threading.RLock())
        self.controller.accounts[local.name]=local
        args={'profile':local.name,'producer_slot':0}
        identifier=hashlib.sha256(self.raw).hexdigest()

        with patch.object(self.controller,'_fill_drain',return_value={'state':'LOCAL_STAGE'}) as fill:
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED'):
                self.controller.dispatch('protocol.submit_account',args)
            self.assertIs(self.controller._drains[self.key],prior)
            self.assertIs(self.book.entries[identifier],self.entry)
            fill.assert_not_called()

            self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=96,height=3)
            self.assertEqual(self.controller.dispatch('protocol.submit_account',args),{'state':'LOCAL_STAGE'})
            self.assertEqual(self.controller._drains[self.key]['profile'],local.name)
            fill.assert_called_once()

        self.assertNotIn(self.entry.name,self.controller._relayed_sources)
        reopened=inbox.ProtocolInbox(self.owner,self.pin)
        status=reopened.status(identifier)
        self.assertEqual(status['state'],'NONCES_CONSUMED_OUTCOME_UNRESOLVED')
        self.assertFalse(status['payments_executed_asserted'])
        self.assertEqual(reopened.entries,{})
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),1)

    def test_receiver_reservation_from_replaced_book_cannot_retire_current_entry(self):
        self.node._node=object();self.node._check_start=lambda:None
        prior=self.schedule()
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=96,height=3)
        current=inbox.ProtocolInbox(self.owner,self.pin)
        self.controller._inbox=current
        self.controller._retire_completed_drain(self.key,'LocalQueue',None)
        self.assertIs(self.controller._drains[self.key],prior)
        self.assertIn(hashlib.sha256(self.raw).hexdigest(),current.entries)
        self.assertEqual(self.lookups,[])

    def test_missing_issued_core_or_changed_original_window_fails_without_new_signature(self):
        identifier=self.issue(self.payments,2);drain=self.schedule();drain['issued'][identifier]={'first':0,'last':95}
        self.db.execute('DELETE FROM protocol_cores WHERE identifier=?',(identifier,))
        with self.assertRaisesRegex(ValueError,'DRAIN_ISSUED_CORE_MISSING'):self.controller._fill_drain(self.key)
        self.window();self.issue(self.payments[1:],2)
        with self.assertRaisesRegex(ValueError,'SIGNING_WINDOW_CONFLICT'):
            self.controller._recover_inbox_window(self.entry,drain,0,check=self.controller._check_work)
        self.engine.produce_batch.assert_not_called()

    def test_cold_partial_creation_uses_persisted_size_only_for_unissued_suffix(self):
        self.window(count=3,size=32);first=self.issue(self.payments[:32],2,retired=True)
        self.book=inbox.ProtocolInbox(self.owner,self.pin);self.entry=self.book.entries[hashlib.sha256(self.raw).hexdigest()]
        self.controller._inbox=self.book;drain=self.schedule()
        self.assertEqual(self.entry._body['window']['size'],32)
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=32,height=3)
        result=self.controller._fill_drain(self.key)
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW');self.assertEqual(len(result['cores']),2)
        self.assertEqual(len(self.signed),4)
        self.assertEqual(unpack(self.cores[first])['body']['payments'],self.payments[:32])
        for offset,row in enumerate(result['cores']):
            core=unpack(self.cores[row['block']])
            self.assertEqual(core['body']['sequence'],str(offset+3))
            self.assertEqual(core['body']['payments'],self.payments[32+offset*32:64+offset*32])
        self.assertEqual(self.entry._body['window']['floor_sequence'],'1')
        self.controller._recover_inbox_window(self.entry,drain,32,check=self.controller._check_work)
        self.assertIn('window_loaded',drain)
        self.assertEqual(self.controller._fill_drain(self.key)['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(self.engine.produce_batch.call_count,1)

    def test_cold_window_skips_consumed_retired_payload_but_verifies_active_or_overlapping_payloads(self):
        self.window(count=3,size=32)
        first=self.issue(self.payments[:32],2,retired=True)
        second=self.issue(self.payments[32:64],3)
        third=self.issue(self.payments[64:96],4)
        self.book=inbox.ProtocolInbox(self.owner,self.pin)
        self.entry=self.book.entries[hashlib.sha256(self.raw).hexdigest()]
        self.controller._inbox=self.book
        drain=self.schedule()
        self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=32,height=3)
        with patch.object(self.engine,'_verified_original',wraps=self.verified_original) as original:
            result=self.controller._fill_drain(self.key)
            self.assertEqual([call.args[0] for call in original.call_args_list],[second,third])
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
        self.assertNotIn(first,drain['issued'])
        self.assertEqual(set(drain['issued']),{second,third})
        self.engine.produce_batch.assert_not_called()

        for nonce,retired in ((31,True),(32,False)):
            with self.subTest(nonce=nonce,retired=retired):
                if not retired:
                    self.db.execute('UPDATE protocol_cores SET core=? WHERE identifier=?',(self.cores[first],first))
                recovered={'issued':{}}
                with patch.object(self.engine,'_verified_original',wraps=self.verified_original) as original:
                    self.controller._recover_inbox_window(self.entry,recovered,nonce,check=self.controller._check_work)
                    self.assertEqual([call.args[0] for call in original.call_args_list],[first,second,third])

    def test_pool_queue_wait_retries_only_inside_existing_cancelled_bounded_loop(self):
        worker=public_key(400);self.node.profile=SimpleNamespace(native_node_signer=lambda:worker)
        account=SimpleNamespace(public_address=self.entry.public_address);calls=[]
        def wait_for_creator(*arguments):
            calls.append(arguments)
            if len(calls)==3:self.controller._mine_cancel.set()
            raise ValueError('GG_POOL_WAITING_FOR_CREATOR_QUEUE')
        with patch.object(self.controller,'_pool_work_once',side_effect=wait_for_creator), \
             patch.object(self.controller._mine_cancel,'wait',side_effect=lambda seconds:self.controller._mine_cancel.is_set()) as wait:
            self.controller._pool_work(account,1,1)
        self.assertEqual(len(calls),3);self.assertTrue(all(value.args==(.2,) for value in wait.call_args_list))
        self.assertEqual(self.controller._mine_error,'');self.assertEqual(self.controller._operation_cursors,{})
        self.assertEqual(self.controller._pool_worker['shares_found'],0)
        self.assertEqual(self.controller._pool_worker['shares_retained'],0)
        self.assertFalse(self.controller._pool_worker['money_created_asserted'])
        self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),1)

    def test_pool_other_errors_stay_terminal_and_duration_is_not_extended(self):
        self.node.profile=SimpleNamespace(native_node_signer=lambda:public_key(400))
        account=SimpleNamespace(public_address=self.entry.public_address)
        with patch.object(self.controller,'_pool_work_once',side_effect=ValueError('GG_MINING_WORK_INVALID')) as once:
            self.controller._pool_work(account,1,1)
        self.assertEqual(once.call_count,1);self.assertEqual(self.controller._mine_error,'GG_MINING_WORK_INVALID')
        self.controller._mine_error=''
        with patch.object(self.controller,'_pool_work_once',side_effect=ValueError('GG_POOL_WAITING_FOR_CREATOR_QUEUE')) as once, \
             patch.object(runtime.time,'monotonic',side_effect=[100.,100.,101.]), \
             patch.object(self.controller._mine_cancel,'wait',return_value=False) as wait:
            self.controller._pool_work(account,1,1)
        self.assertEqual(once.call_count,1);wait.assert_called_once_with(.2)

    def test_scheduler_does_not_resurrect_completed_or_replaced_book_snapshot(self):
        for action in ('mark_done','replace_book'):
            with self.subTest(action=action):
                if not self.book.entries:self.entry=self.book.accept(self.raw,self.key)
                book=self.book;entry=self.entry;controller=self.controller
                controller._inbox=book;controller._drains.clear();controller._relayed_sources.clear()
                packet=policy_packet(self.pin,entry.public_address(),nonce=96,height=3)
                class CompleteBeforeDrainLock:
                    def __enter__(self):
                        if action=='mark_done':book.mark_done(entry,packet)
                        else:controller._inbox=inbox.ProtocolInbox(self_owner,self_pin)
                    def __exit__(self,*arguments):return False
                self_owner=self.owner;self_pin=self.pin
                previous=controller._drain_lock
                try:
                    controller._drain_lock=CompleteBeforeDrainLock()
                    controller._schedule_inbox()
                finally:controller._drain_lock=previous
                self.assertEqual(controller._drains,{})
                self.assertEqual(controller._relayed_sources,{})
                self.engine.produce_batch.assert_not_called();self.assertEqual(len(self.signed),1)

    def forwarding(self):
        CapturedForwarder.instances=[]
        self.controller._relay_policy={'accept_accounts':True,'producer_slot':0}
        self.controller._relay=object();self.controller._relay_session=object();self.controller._codec_server=object()
        self.node._node={'process':object()};self.node._check_start=Mock();self.node.request_stop=Mock()
        self.stack.enter_context(patch.object(self.controller,'_codec_validate',return_value=None))
        return self.stack.enter_context(patch.object(runtime.threading,'Thread',CapturedForwarder))

    def begin_forwarding(self):
        self.forwarding();self.controller._start_inbox_forwarding()
        self.assertEqual(len(CapturedForwarder.instances),1)
        return CapturedForwarder.instances[0]

    def forwarding_engine(self,*,consumed=True):
        states={};submitted=[]
        def pending(key):
            return [(identifier,states.get(identifier,'UNSENT')) for identifier, in self.db.execute(
                'SELECT identifier FROM protocol_cores WHERE core IS NOT NULL ORDER BY sequence')]
        def reconcile(key):
            if submitted and consumed:
                self.packet=policy_packet(self.pin,self.entry.public_address(),nonce=96,height=9)
                self.db.execute('UPDATE protocol_cores SET core=NULL WHERE sequence>1')
            return self.packet,{}
        def mine(identifier,*,attempts,check):
            check();return {'state':'DURABLE_NETWORK_WORK'}
        def submit(key,*,check,claim_creator_payments,max_blocks=8):
            check();identifiers=[identifier for identifier,_ in pending(key)[:max_blocks]]
            for identifier in identifiers:states[identifier]='ATTEMPTED'
            claim_creator_payments(tuple(identifiers))
            submitted.append(identifiers);check()
            return {'state':'MEMPOOL_ACCEPTED'}
        self.engine.reconcile=Mock(side_effect=reconcile)
        self.engine.pending_broadcasts=Mock(side_effect=pending)
        self.engine._verified_original=lambda identifier,*,check:(self.cores[identifier],unpack(self.cores[identifier]))
        self.engine._attempt_context_changed=Mock(return_value=False)
        self.engine.mine=Mock(side_effect=mine);self.engine.submit_pending=Mock(side_effect=submit)
        return submitted

    def test_completed_account_upload_actually_schedules_one_finite_worker_and_duplicates_do_not_renew(self):
        self.forwarding();raw=originals(self.pin,count=95);header=inbox.document_header(raw,self.pin)
        peer=public_key(502).pubkey().hex();identifier=header['document_hash']
        def finish():
            self.controller._uploads[(peer,identifier)]={'header':header,'data':bytearray(raw),'updated':runtime.time.monotonic()}
            return self.controller._relay_account_request(self.node,peer,
                {'method':'account_finish','document_hash':identifier,'retry':False},self.controller._relay_session)
        result=finish()
        self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS');self.assertIn(identifier,self.book.entries)
        self.assertEqual(len(CapturedForwarder.instances),1);thread=CapturedForwarder.instances[0]
        deadline=thread.args[-1]
        self.assertEqual(thread.name,'GG-protocol-inbox-forwarding');self.assertEqual(self.controller._drains[self.key]['profile'],self.entry.name)
        finish();self.assertEqual(len(CapturedForwarder.instances),1);self.assertEqual(thread.args[-1],deadline)
        thread.live=False
        finish();self.assertEqual(len(CapturedForwarder.instances),1)
        self.assertEqual(self.controller._inbox_forwarded,{hashlib.sha256(self.raw).hexdigest()})
        self.assertNotIn(identifier,self.controller._inbox_forwarded)
        # A terminal first document frees the next original's own full window;
        # merely expiring its worker above did not spend that later budget.
        self.book.mark_done(self.entry,policy_packet(self.pin,self.entry.public_address(),nonce=96,height=3))
        self.controller._drains.clear();self.controller._start_inbox_forwarding()
        self.assertEqual(len(CapturedForwarder.instances),2)
        self.assertEqual(self.controller._inbox_forwarded,{identifier})
        self.assertEqual(CapturedForwarder.instances[1].args[2],(self.book.entries[identifier],))
        self.engine.produce_batch.assert_not_called()

    def test_forwarder_uses_existing_three_core_window_once_and_stops_after_durable_terminal(self):
        self.forwarding_engine();drain=self.schedule();drain['size']=32
        thread=self.begin_forwarding()
        with patch.object(self.controller._mine_cancel,'wait',return_value=False):thread.run()
        self.assertFalse(thread.live);self.assertEqual(self.engine.mine.call_count,3)
        self.assertEqual(self.engine.submit_pending.call_count,1);self.assertEqual(self.engine.produce_batch.call_count,1)
        forwarded=[unpack(self.cores[identifier])['body']['payments'] for identifier in self.signed[1:]]
        self.assertEqual([payment for part in forwarded for payment in part],self.payments)
        self.assertEqual(self.entry.raw,self.raw);self.assertEqual(self.book.entries,{})
        self.controller._start_inbox_forwarding()
        self.assertEqual(self.controller._inbox_forwarded,set());self.assertEqual(len(CapturedForwarder.instances),1)
        self.assertIsNone(self.controller._mine_until)

    def test_forwarder_wakes_on_owned_head_and_still_waits_for_certified_selection(self):
        self.forwarding_engine(consumed=False);thread=self.begin_forwarding()
        controller=self.controller;node=self.node;process=node._node['process']
        node._node['_ready']={'process':process,'resources':{'commit_wait_ms':10}}
        node._tip=(11,'f'*64)
        clock=[thread.args[-1]-120];observations=[];waits=[]

        def head(timeout):
            self.assertLessEqual(timeout,.01)
            for lock in (controller._control,controller._drain_lock,self.owner._lock,self.book._lock,node._lock):
                self.assertFalse(lock._is_owned())
            observations.append(clock[0])
            if len(observations)==1:return None
            return {'catching_up':False,'latest_block_height':'12','latest_block_time':'2023-11-14T22:13:21Z'}

        def wait(seconds):
            waits.append(seconds);clock[0]+=seconds
            if len(waits)==3:controller._mine_cancel.set()
            return controller._mine_cancel.is_set()

        node._work_head_observation=head
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait):
            thread.run()
        self.assertEqual(waits,[.01,.01,.01]);self.assertEqual(len(observations),2)
        self.assertEqual(self.engine.reconcile.call_count,2)
        self.engine.mine.assert_called_once();self.engine.submit_pending.assert_called_once()
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertIn(hashlib.sha256(self.raw).hexdigest(),self.book.entries)
        self.assertEqual(self.entry.raw,self.raw)

    def test_expired_relay_certificate_wakes_before_first_submission(self):
        self.forwarding_engine();thread=self.begin_forwarding()
        controller=self.controller;node=self.node;process=node._node['process']
        node._node['_ready']={'process':process,'resources':{'commit_wait_ms':100}}
        node._tip=(11,'f'*64)
        clock=[thread.args[-1]-120];waits=[];observations=[]
        self.engine.mine.side_effect=(
            {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'CERTIFICATE_TOO_OLD'},
            {'state':'DURABLE_NETWORK_WORK'},
        )

        def head(timeout):
            if not observations:self.engine.submit_pending.assert_not_called()
            observations.append(self.engine.reconcile.call_count)
            return {'catching_up':False,'latest_block_height':'12','latest_block_time':'2023-11-14T22:13:21Z'}

        def wait(seconds):
            waits.append(seconds);clock[0]+=seconds
            return False

        node._work_head_observation=head
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait):
            thread.run()
        self.assertEqual(waits,[.1,.1]);self.assertEqual(observations,[1,2])
        self.engine.submit_pending.assert_called_once()
        self.assertEqual(self.engine.reconcile.call_count,3)
        self.assertEqual(self.book.entries,{})

    def test_relay_can_retain_light_originals_until_operator_starts_work(self):
        self.forwarding()
        self.controller._relay_policy['auto_forward']=False
        raw=originals(self.pin,count=95)
        header=inbox.document_header(raw,self.pin)
        peer=public_key(502).pubkey().hex()
        identifier=header['document_hash']
        self.controller._uploads[(peer,identifier)]={'header':header,'data':bytearray(raw),
            'updated':runtime.time.monotonic()}
        result=self.controller._relay_account_request(self.node,peer,
            {'method':'account_finish','document_hash':identifier,'retry':False},self.controller._relay_session)
        self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS')
        self.assertEqual(self.book.entries[identifier].raw,raw)
        self.assertEqual(CapturedForwarder.instances,[])
        self.assertEqual(self.controller._inbox_forwarded,set())
        self.engine.produce_batch.assert_not_called()

    def test_relay_only_requires_one_eligible_document_on_the_matching_slot(self):
        self.forwarding()
        self.forwarding_engine()
        controller=self.controller
        controller._relay_policy['auto_forward']=False
        self.node.role='VALIDATOR'
        identifier=self.entry._body['document_hash']
        args={'producer_slot':0,'produce_empty':False,'relay_document_hash':identifier}
        invalid=[
            ({'relay_document_hash':'invalid'},'GG_FINANCIAL_PROTOCOL_HASH'),
            ({'relay_document_hash':'f'*64},'GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY'),
            ({'producer_slot':1},'GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH'),
            ({'produce_empty':True},'GG_PROTOCOL_MINING_RELAY_MODE'),
            ({'producer_slots':[0,1]},'GG_PROTOCOL_MINING_RELAY_MODE'),
            ({'account_profile':'Local'},'GG_PROTOCOL_MINING_RELAY_MODE'),
            ({'account_nonce_limit':'6'},'GG_PROTOCOL_MINING_RELAY_MODE'),
            ({'include_relay':True},'GG_PROTOCOL_MINING_RELAY_MODE'),
        ]
        for overrides,reason in invalid:
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(ValueError,'^'+reason+'$'):
                    controller.dispatch('protocol.mine_start',{**args,**overrides})
        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_MINING_RELAY_MODE$'):
            controller.dispatch('protocol.mine_start',{'produce_empty':False,'relay_document_hash':identifier})
        self.entry.pause(0)
        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY$'):
            controller.dispatch('protocol.mine_start',args)
        self.assertEqual(CapturedForwarder.instances,[])
        self.assertEqual(controller._drains,{})
        self.assertIsNone(controller._mine_relay_scope)
        self.assertEqual(controller._inbox_forwarded,set())
        self.engine.mine.assert_not_called()
        self.engine.submit_pending.assert_not_called()

    def test_relay_only_worker_does_not_touch_other_admitted_documents(self):
        self.forwarding()
        submitted=self.forwarding_engine()
        controller=self.controller
        controller._relay_policy['auto_forward']=False
        self.node.role='VALIDATOR'
        identifier=self.entry._body['document_hash']
        args={'producer_slot':0,'duration_seconds':5,'produce_empty':False,'relay_document_hash':identifier}
        old_time=int(self.entry._body['received_at_ns'])-1
        other_key=self.owner.descriptor()['public_keys'][2]
        with patch.object(runtime.time,'time_ns',return_value=old_time):
            earlier=self.book.accept(originals(self.pin,count=1,signer=public_key(813)),self.key)
            other=self.book.accept(originals(self.pin,count=1,signer=public_key(815)),other_key)
        other.pause(0)
        with patch.object(controller,'snapshot',return_value={}), patch.object(runtime.threading,'Thread') as worker:
            controller.dispatch('protocol.mine_start',args)
            actor=worker.call_args.kwargs
        self.assertEqual(actor['args'][0],((0,self.key),))
        self.assertEqual(controller._mine_relay_scope[3],(self.entry,))
        self.assertEqual(controller._drains,{})
        later=self.book.accept(originals(self.pin,count=1,signer=public_key(814)),self.key)
        clock=[100.]

        def wait(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(self.node,'selected_proof',wraps=self.node.selected_proof) as proof, \
                patch.object(controller,'_mine_iteration') as local:
            actor['target'](*actor['args'],**actor['kwargs'])
        local.assert_not_called()
        self.assertEqual(len(submitted),1)
        sent=[row for core in submitted[0] for row in unpack(self.cores[core])['body']['payments']]
        self.assertEqual(sent,self.payments)
        self.assertEqual(set(self.book.entries),{
            earlier._body['document_hash'],later._body['document_hash'],other._body['document_hash']})
        self.assertFalse(any(call.args==('account',other.public_address()) for call in proof.call_args_list))
        self.assertEqual(other._body['paused_nonce'],'0')
        self.assertNotIn(other.name,controller._relayed_sources)
        self.assertEqual(controller._inbox_forwarded,{identifier})
        self.assertEqual(controller._drains,{})
        self.assertIsNone(controller._mine_relay_scope)
        self.assertIsNone(controller._mine_until)
        self.assertEqual(set(controller._mine_slot_states),{'0'})
        other.pause(None)
        controller._schedule_inbox()
        self.assertEqual(controller._drains[self.key]['profile'],earlier.name)
        self.assertEqual(controller._drains[other_key]['profile'],other.name)

    def test_relay_only_worker_start_failure_releases_exact_scope(self):
        self.forwarding()
        self.forwarding_engine()
        controller=self.controller
        controller._relay_policy['auto_forward']=False
        self.node.role='VALIDATOR'
        identifier=self.entry._body['document_hash']
        args={'producer_slot':0,'produce_empty':False,'relay_document_hash':identifier}
        with patch.object(runtime.threading,'Thread') as worker:
            worker.return_value.start.side_effect=RuntimeError('PUBLIC worker startup failure')
            with self.assertRaisesRegex(RuntimeError,'PUBLIC worker startup failure'):
                controller.dispatch('protocol.mine_start',args)
        self.assertIsNone(controller._mine_thread)
        self.assertIsNone(controller._mine_relay_scope)
        self.assertEqual(controller._drains,{})
        self.assertEqual(controller._inbox_forwarded,set())
        self.assertIs(self.book.entries[identifier],self.entry)
        self.engine.mine.assert_not_called()
        self.engine.submit_pending.assert_not_called()

    def test_reviewed_combined_worker_uses_only_the_relay_documents_captured_at_start(self):
        self.forwarding()
        submitted=self.forwarding_engine()
        controller=self.controller
        self.node.role='VALIDATOR'
        local_key=self.owner.descriptor()['public_keys'][2]
        account=SimpleNamespace(name='ReviewedLocal')
        old_time=int(self.entry._body['received_at_ns'])-1
        with patch.object(runtime.time,'time_ns',return_value=old_time):
            paused=self.book.accept(originals(self.pin,count=1,signer=public_key(813)),self.key)
        paused.pause(0)
        args={'producer_slot':1,'duration_seconds':5,'produce_empty':False,'include_relay':True,
              'account_profile':account.name,'account_nonce_limit':'6'}
        with patch.object(controller,'_mining_account_source',return_value=(account,'6')), \
                patch.object(controller,'snapshot',return_value={}),patch.object(runtime.threading,'Thread') as worker:
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_MODE'):
                controller.dispatch('protocol.mine_start',{key:value for key,value in args.items() if key!='account_nonce_limit'})
            with patch.object(self.engine,'pending_broadcasts',return_value=(('a'*64,'ATTEMPTED'),)), \
                    patch.object(self.engine,'payment_admission_status',create=True,return_value={'ready':False}) as admission:
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_RELAY_REVIEW_REQUIRED'):
                    controller.dispatch('protocol.mine_start',args)
                admission.assert_called_once_with(self.key)
            worker.assert_not_called()
            worker.return_value.start.side_effect=RuntimeError('PUBLIC worker startup failure')
            with self.assertRaisesRegex(RuntimeError,'PUBLIC worker startup failure'):
                controller.dispatch('protocol.mine_start',args)
            self.assertNotIn(local_key,controller._drains)
            self.assertIsNone(controller._mine_relay_scope)
            self.assertIsNone(controller._mine_thread)
            worker.return_value.start.side_effect=None
            controller.dispatch('protocol.mine_start',args)
            actor=worker.call_args.kwargs
        self.assertEqual(actor['args'][0],((1,local_key),(0,self.key)))
        self.assertEqual(controller._drains[local_key]['nonce_limit'],6)
        self.assertIs(controller._drains[local_key]['scoped_account'],account)
        self.assertEqual(controller._mine_relay_scope[3],(self.entry,))
        paused.pause(None)
        late=self.book.accept(originals(self.pin,count=1,signer=public_key(814)),self.key)
        clock=[100.]

        def local_tick(node,key,produce_empty,max_blocks,search):
            self.assertEqual(key,local_key)
            self.assertFalse(produce_empty)
            controller._schedule_inbox()
            self.assertEqual(controller._drains[self.key]['profile'],self.entry.name)
            return None,.25,None,True

        def wait(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller,'_mine_iteration',side_effect=local_tick) as local:
            actor['target'](*actor['args'],**actor['kwargs'])
        local.assert_called_once()
        self.assertEqual(len(submitted),1)
        sent=[row for identifier in submitted[0] for row in unpack(self.cores[identifier])['body']['payments']]
        self.assertEqual(sent,self.payments)
        self.assertEqual(set(self.book.entries),{paused._body['document_hash'],late._body['document_hash']})
        self.assertEqual(controller._inbox_forwarded,{self.entry._body['document_hash']})
        self.assertNotIn(local_key,controller._drains)
        self.assertIsNone(controller._mine_relay_scope)
        self.assertEqual(set(controller._mine_slot_states),{'0','1'})

    def test_reviewed_combined_worker_adopts_the_existing_local_payment_queue(self):
        self.forwarding()
        self.forwarding_engine()
        controller = self.controller
        self.node.role = 'VALIDATOR'
        local_key = self.owner.descriptor()['public_keys'][2]
        account = SimpleNamespace(name='ReviewedLocal')
        controller.accounts[account.name] = account
        core_id = hashlib.sha256(b'PUBLIC previously staged local core').hexdigest()
        args = {'producer_slot': 1, 'duration_seconds': 5, 'produce_empty': False,
                'include_relay': True, 'account_profile': account.name, 'account_nonce_limit': '6'}

        def stage_local_queue(key, **_):
            self.assertEqual(key, local_key)
            drain = controller._drains[key]
            drain.update(state='DURABLE_SIGNED_CORE_WINDOW', remaining_originals=3,
                         issued={core_id: {'first': 0, 'last': 2}},
                         deferred_work=(1, {'state': 'WAIT_FOR_CERTIFIED_WORK_WINDOW'}))
            return {'state': drain['state']}

        with patch.object(controller, '_fill_drain', side_effect=stage_local_queue):
            controller.dispatch('protocol.submit_account', {
                'profile': account.name, 'producer_slot': 1, 'transactions_per_block': 3})
        prior = controller._drains[local_key]
        expected = deepcopy(prior)

        with patch.object(controller, '_mining_account_source', return_value=(account, '6')), \
                patch.object(controller, 'snapshot', return_value={}), \
                patch.object(runtime.threading, 'Thread') as worker:
            with self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED$'):
                controller.dispatch('protocol.mine_start', {**args, 'account_nonce_limit': '5'})
            worker.assert_not_called()
            worker.return_value.start.side_effect = RuntimeError('PUBLIC worker startup failure')
            with self.assertRaisesRegex(RuntimeError, 'PUBLIC worker startup failure'):
                controller.dispatch('protocol.mine_start', args)
            self.assertIs(controller._drains[local_key], prior)
            self.assertEqual(prior, expected)
            self.assertIsNone(controller._mine_relay_scope)
            self.assertIsNone(controller._mine_thread)
            self.assertEqual(controller._inbox_forwarded, set())

            worker.return_value.start.side_effect = None
            controller.dispatch('protocol.mine_start', args)
            actor = worker.call_args.kwargs

        adopted = controller._drains[local_key]
        self.assertIs(actor['kwargs']['scoped_drain'], adopted)
        self.assertEqual(actor['args'][0], ((1, local_key), (0, self.key)))
        self.assertEqual(actor['kwargs']['relay_scope'][3], (self.entry,))
        self.assertIs(adopted['scoped_account'], account)
        self.assertEqual(adopted['nonce_limit'], 6)
        self.assertEqual({field: adopted[field] for field in expected}, expected)
        self.assertIsNot(adopted['issued'], prior['issued'])
        self.assertIsNot(adopted['deferred_work'][1], prior['deferred_work'][1])
        self.engine.produce_batch.assert_not_called()
        self.engine.mine.assert_not_called()
        self.engine.submit_pending.assert_not_called()

    def test_reviewed_combined_worker_rejects_a_queue_with_another_binding(self):
        self.forwarding()
        self.forwarding_engine()
        controller = self.controller
        self.node.role = 'VALIDATOR'
        local_key = self.owner.descriptor()['public_keys'][2]
        account = SimpleNamespace(name='ReviewedLocal')
        controller.accounts[account.name] = account
        args = {'producer_slot': 1, 'produce_empty': False, 'include_relay': True,
                'account_profile': account.name, 'account_nonce_limit': '6'}
        drain = {'profile': account.name, 'size': 5000, 'state': 'QUEUED_DURABLE_ACCOUNT_ORIGINALS',
                 'issued': {}, 'remaining_originals': 6}
        cases = (
            ('different wallet', {'profile': 'OtherLocal'}, {}),
            ('exact batch', {'batch_number': 1, 'batch_sha256': 'a' * 64}, {}),
            ('reviewed wallet', {'scoped_account': account, 'nonce_limit': 6}, {}),
            ('relayed document', {}, {account.name: self.entry}),
        )

        with patch.object(controller, '_mining_account_source', return_value=(account, '6')), \
                patch.object(runtime.threading, 'Thread') as worker:
            for label, binding, relayed_sources in cases:
                with self.subTest(binding=label), patch.dict(controller._relayed_sources, relayed_sources):
                    prior = {**drain, **binding}
                    controller._drains[local_key] = prior
                    with self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED$'):
                        controller.dispatch('protocol.mine_start', args)
                    self.assertIs(controller._drains[local_key], prior)
            worker.assert_not_called()

        self.assertIsNone(controller._mine_relay_scope)
        self.assertEqual(controller._inbox_forwarded, set())
        self.engine.submit_pending.assert_not_called()

    def test_reviewed_combined_worker_does_not_use_a_replacement_relay_at_start(self):
        self.forwarding()
        submitted=self.forwarding_engine()
        controller=self.controller
        local_key=self.owner.descriptor()['public_keys'][2]
        with controller._control:
            scope=controller._mining_relay_source(1)
            controller._relay_session=object()
        with patch.object(controller,'_mine_iteration',return_value=(None,.25,None,True)) as local:
            controller._mine_slots(((0,self.key),(1,local_key)),5,False,8,relay_scope=scope)
        local.assert_called_once_with(self.node,local_key,False,8,None)
        self.assertEqual(controller._mine_slot_states['0']['reason'],'GG_PROTOCOL_INBOX_FORWARD_STOPPED')
        self.assertEqual(submitted,[])
        self.assertEqual(self.book.entries[self.entry._body['document_hash']].raw,self.raw)

    def test_dual_worker_keeps_local_slot_when_exact_relay_session_stops(self):
        self.forwarding()
        self.controller._relay_policy['auto_forward']=False
        submitted=self.forwarding_engine(consumed=False)
        drain=self.schedule();drain['size']=32
        controller=self.controller
        local_calls=[]
        clock=[100.]

        def local_tick(node,key,produce_empty,max_blocks,search):
            local_calls.append(key)
            if len(local_calls)==1:
                self.assertEqual(len(submitted),1)
                controller._relay_session=None
                return None,.25,None,False
            return None,.25,None,True

        def wait(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller,'_mine_iteration',side_effect=local_tick):
            controller._mine_slots(((0,self.key),(1,'local-slot')),5,False,8)
        self.assertEqual(local_calls,['local-slot','local-slot'])
        self.assertEqual(len(submitted),1)
        self.assertEqual(self.engine.submit_pending.call_count,1)
        self.assertEqual(controller._mine_slot_states['0']['reason'],'GG_PROTOCOL_INBOX_FORWARD_STOPPED')
        self.assertEqual(self.entry.raw,self.raw)

    def test_dual_worker_wakes_relay_early_and_keeps_local_slot_due_time(self):
        self.forwarding();self.controller._relay_policy['auto_forward']=False
        self.forwarding_engine();controller=self.controller;node=self.node
        process=node._node['process']
        node._node['_ready']={'process':process,'resources':{'commit_wait_ms':10}}
        node._tip=(11,'f'*64)
        clock=[100.];observations=[];local_times=[]

        def head(timeout):
            observations.append(clock[0])
            return {'catching_up':False,'latest_block_height':'12','latest_block_time':'2023-11-14T22:13:21Z'}

        def local_tick(*args):
            local_times.append(clock[0])
            if len(local_times)==2:self.assertEqual(self.book.entries,{})
            return None,.25,None,len(local_times)==2

        def wait(seconds):
            clock[0]+=seconds
            return False

        node._work_head_observation=head
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller,'_mine_iteration',side_effect=local_tick):
            controller._mine_slots(((0,self.key),(1,'local-slot')),5,False,8)
        self.assertEqual(observations,[100.01]);self.assertEqual(local_times,[100.,100.25])
        self.engine.submit_pending.assert_called_once()
        self.assertEqual(self.entry.raw,self.raw)

    def test_ambiguous_issued_attempt_is_polled_without_second_mine_submit_or_deadline_extension(self):
        self.forwarding_engine(consumed=False);thread=self.begin_forwarding();waits=[]
        reconcile=self.engine.reconcile.side_effect
        interrupted=[]
        def read_selection(key):
            if self.engine.submit_pending.call_count and not interrupted:
                interrupted.append(True)
                raise TimeoutError('certificate read expired')
            return reconcile(key)
        self.engine.reconcile.side_effect=read_selection
        def wait(seconds):
            waits.append(seconds)
            if len(waits)==3:self.controller._mine_cancel.set()
            return self.controller._mine_cancel.is_set()
        with patch.object(self.controller._mine_cancel,'wait',side_effect=wait):thread.run()
        self.assertEqual(interrupted,[True]);self.assertEqual(len(waits),3)
        self.assertEqual(self.controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(self.controller._mine_error,'')
        self.assertEqual(self.engine.mine.call_count,1);self.assertEqual(self.engine.submit_pending.call_count,1)
        self.assertGreaterEqual(self.engine.reconcile.call_count,3);self.assertEqual(self.engine.produce_batch.call_count,1)
        self.controller._start_inbox_forwarding();self.assertEqual(len(CapturedForwarder.instances),1)
        self.assertEqual(self.entry.raw,self.raw);self.assertEqual(self.controller._inbox_forwarded,{hashlib.sha256(self.raw).hexdigest()})

    def test_dual_worker_keeps_local_slot_running_during_relay_certificate_timeout(self):
        self.forwarding()
        self.controller._relay_policy['auto_forward']=False
        submitted=self.forwarding_engine(consumed=False)
        self.schedule()['size']=32
        controller=self.controller
        reconcile=self.engine.reconcile.side_effect
        interrupted=[]
        local_calls=[]
        clock=[100.]

        def read_selection(key):
            if submitted and not interrupted:
                interrupted.append(True)
                raise TimeoutError('certificate read expired')
            return reconcile(key)

        def local_tick(node,key,produce_empty,max_blocks,search):
            local_calls.append(key)
            if len(local_calls)==2:
                self.assertEqual(controller._mine_slot_states['0'],
                    {'state':'WAITING_FOR_CREATOR_SELECTION','reason':''})
                controller._mine_cancel.set()
            return None,.25,None,False

        def wait(seconds):
            clock[0]+=seconds
            return False

        self.engine.reconcile.side_effect=read_selection
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller,'_mine_iteration',side_effect=local_tick):
            controller._mine_slots(((0,self.key),(1,'local-slot')),5,False,8)
        self.assertEqual(interrupted,[True])
        self.assertEqual(local_calls,['local-slot','local-slot'])
        self.assertEqual(len(submitted),1)
        self.assertEqual(len(submitted[0]),3)
        self.assertEqual([call.args[0] for call in self.engine.mine.call_args_list],submitted[0])
        self.engine.submit_pending.assert_called_once()
        self.assertEqual(self.entry.raw,self.raw)

    def test_inbox_certificate_timeout_without_attempt_keeps_existing_terminal_behavior(self):
        self.forwarding_engine(consumed=False);thread=self.begin_forwarding()
        self.engine.reconcile.side_effect=TimeoutError('certificate read expired')
        with patch.object(self.controller._mine_cancel,'wait') as wait:thread.run()
        wait.assert_not_called()
        self.engine.mine.assert_not_called();self.engine.submit_pending.assert_not_called()
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(self.controller._mine_error,'GG_PROTOCOL_OPERATION_UNAVAILABLE')
        self.assertEqual(self.entry.raw,self.raw)

    def test_inbox_owned_registry_read_waits_without_staging_an_original(self):
        self.forwarding_engine(consumed=False);thread=self.begin_forwarding()
        self.engine.reconcile.side_effect=runtime.OwnedCertificateReadTimeout()

        def stop_on_wait(_seconds):
            self.assertEqual(self.controller._producer_events[-1]['reason'],'CREATOR_REGISTRY_READ_TIMEOUT')
            self.controller._mine_cancel.set()
            return True

        with patch.object(self.controller._mine_cancel,'wait',side_effect=stop_on_wait) as wait:
            thread.run()
        wait.assert_called_once()
        self.engine.produce_batch.assert_not_called()
        self.engine.mine.assert_not_called();self.engine.submit_pending.assert_not_called()
        self.assertEqual(self.controller._mine_error,'')
        self.assertEqual(self.entry.raw,self.raw)

    def test_retained_attempt_reports_review_state_without_forwarding_a_mixed_queue(self):
        self.forwarding_engine(consumed=False)
        self.forwarding()
        head=self.issue(self.payments[:32],2)
        successor=self.issue(self.payments[32:64],3)
        controller=self.controller
        binding=(self.node,self.node._node,self.engine,self.book,controller._relay,
                 controller._relay_session,controller._codec_server)
        for marker,expired,expected,reason in (
            ('ATTEMPTED',True,'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED','GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED'),
            ('LEGACY_UNKNOWN',False,'REVIEW_REQUIRED',''),
        ):
            with self.subTest(marker=marker):
                controller._mine_wait=None
                controller._mine_error=''
                self.engine.pending_broadcasts.side_effect=None
                self.engine.pending_broadcasts.return_value=((head,marker),(successor,'UNSENT'))
                self.engine._attempt_context_changed.return_value=expired
                result,delay,head,finished=controller._mine_inbox_iteration(self.key,binding,(self.entry,),lambda:None)
                self.assertIsNone(result)
                self.assertEqual(delay,.25);self.assertIsNone(head)
                self.assertEqual(finished,expired)
                self.assertEqual(controller._mine_wait,expected)
                self.assertEqual(controller._mine_error,reason)
                self.assertEqual(controller._producer_events[-1]['state'],expected)
        self.engine.mine.assert_not_called()
        self.engine.submit_pending.assert_not_called()
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(self.entry.raw,self.raw)

    def test_inbox_epoch_wait_releases_relay_reservation_and_observes_session_change(self):
        self.forwarding_engine(consumed=False)
        self.window()
        original=self.issue(self.payments,2)
        before=deepcopy(self.entry._body)
        controller=self.controller
        node=runtime.OwnedProtocolNode.__new__(runtime.OwnedProtocolNode)
        node.__dict__.update(vars(self.node))
        node.process_ready=lambda:True
        node.account_witness=Mock(side_effect=lambda address,*,packet:deepcopy(self.packet))
        self.node=controller.node=node
        thread=self.begin_forwarding()

        genesis=self.pin['genesis']
        boundary=genesis['genesis_time_unix']+int(genesis['protocol']['economics']['epoch_seconds'])
        stamp=datetime.fromtimestamp(boundary,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.packet['state']['protocol']={'economics':{'next_epoch':'0'},'time_ns':str((boundary-1)*10**9),
                                          'work_anchor_height':'1','work_anchor_root':'b'*64}
        self.packet['signed_header']['header']['time']=stamp

        def await_retry(node,result,cancel,deadline,check,*,poll_seconds):
            self.assertIs(node,self.node)
            self.assertEqual(result['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING')
            self.assertEqual(result['wait_after_certificate_height'],2)
            self.assertEqual(result['next_epoch_start_ns'],boundary*10**9)
            self.assertEqual(deadline,thread.args[-1]);self.assertIs(cancel,controller._mine_cancel)
            self.assertFalse(controller._control._is_owned())
            self.assertFalse(controller._drain_lock._is_owned())
            self.assertFalse(self.book._lock._is_owned())
            self.assertFalse(self.owner._lock._is_owned())
            check()
            controller._relay_session=object()
            check()

        with patch.object(runtime.payments,'_await_work_retry',side_effect=await_retry) as wait, \
                patch.object(controller._mine_cancel,'wait',side_effect=AssertionError('expected certified epoch wait')):
            thread.run()
        wait.assert_called_once();node.account_witness.assert_not_called()
        self.engine.mine.assert_not_called();self.engine.submit_pending.assert_not_called()
        self.engine.produce_batch.assert_not_called()
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_INBOX_FORWARD_STOPPED')
        self.assertEqual(self.entry.raw,self.raw)
        self.assertEqual(self.entry._body,before)
        self.assertEqual(self.engine.pending_broadcasts(self.key),[(original,'UNSENT')])

    def test_foreign_creator_core_is_never_mined_or_submitted_by_receiver_work(self):
        foreign=self.issue([],2);self.forwarding_engine();thread=self.begin_forwarding()
        with patch.object(self.controller._mine_cancel,'wait',side_effect=lambda seconds:self.controller._mine_cancel.set() or True):thread.run()
        self.engine.mine.assert_not_called();self.engine.submit_pending.assert_not_called();self.engine.produce_batch.assert_not_called()
        self.assertEqual(self.controller._mine_wait,'WAITING_FOR_EXISTING_CREATOR_CORES')
        self.assertEqual(unpack(self.cores[foreign])['body']['payments'],[])

    def test_reviewed_relay_can_send_matching_head_before_unrelated_suffix(self):
        head=self.issue(self.payments,2);foreign=self.issue([],3)
        original_suffix=self.cores[foreign]
        submitted=self.forwarding_engine(consumed=False);thread=self.begin_forwarding()
        with patch.object(self.controller._mine_cancel,'wait',side_effect=lambda seconds:self.controller._mine_cancel.set() or True):
            thread.run()
        self.assertEqual(submitted,[[head]])
        self.assertEqual([call.args[0] for call in self.engine.mine.call_args_list],[head])
        self.assertEqual(self.engine.pending_broadcasts(self.key),[(head,'ATTEMPTED'),(foreign,'UNSENT')])
        self.assertEqual(self.cores[foreign],original_suffix)
        self.assertEqual(self.entry.raw,self.raw)
        self.engine.produce_batch.assert_not_called()

    def test_manual_worker_precedence_idle_and_concurrent_admission_kicks_share_one_thread(self):
        native_thread=threading.Thread;self.forwarding()
        self.controller._mine_thread=SimpleNamespace(is_alive=lambda:True)
        self.controller._start_inbox_forwarding();self.assertEqual(CapturedForwarder.instances,[])
        self.assertEqual(self.controller._inbox_forwarded,set())
        self.controller._mine_thread=None;start=threading.Event()
        threads=[native_thread(target=lambda:(start.wait(1),self.controller._start_inbox_forwarding())) for _ in range(4)]
        for thread in threads:thread.start()
        start.set()
        for thread in threads:thread.join(1);self.assertFalse(thread.is_alive())
        self.assertEqual(len(CapturedForwarder.instances),1)
        CapturedForwarder.instances[0].live=False
        self.book.mark_done(self.entry,policy_packet(self.pin,self.entry.public_address(),nonce=96,height=3))
        self.controller._start_inbox_forwarding();self.assertEqual(len(CapturedForwarder.instances),1)
        self.assertEqual(self.controller._inbox_forwarded,set())

    def test_changed_relay_epoch_or_cancel_stops_before_network_work_and_retains_original(self):
        for change in ('epoch','session','cancel','deadline'):
            with self.subTest(change=change):
                self.controller._mine_cancel.clear();self.controller._cancel.clear();self.controller._inbox_forwarded.clear()
                self.forwarding_engine();thread=self.begin_forwarding()
                if change=='epoch':self.node._node={'process':object()}
                elif change=='session':self.controller._relay_session=object()
                elif change=='cancel':self.controller._cancel.set()
                if change=='deadline':
                    with patch.object(runtime.time,'monotonic',return_value=thread.args[-1]):thread.run()
                else:thread.run()
                self.engine.mine.assert_not_called();self.engine.submit_pending.assert_not_called()
                self.assertEqual(self.entry.raw,self.raw);self.assertIsNone(self.controller._mine_until)


class ProducerWorkReservationTests(unittest.TestCase):
    """Actual thread/lock contention, without profiles, SDK or native actors."""
    def controller(self):
        value=runtime.ProtocolRuntime();value.owner=SimpleNamespace(_lock=threading.RLock())
        value.node=SimpleNamespace(_lock=threading.RLock())
        entry=SimpleNamespace(_lock=threading.RLock())
        value._inbox=SimpleNamespace(_lock=threading.RLock(),entries={'PUBLIC-entry':entry})
        value.accounts={'PUBLIC-account':SimpleNamespace(_lock=threading.RLock())}
        value._relayed_sources={'PUBLIC-entry':entry}
        return value

    def test_relay_command_contention_observes_own_cancel_and_deadline_before_handoff(self):
        for reason in ('cancel','deadline'):
            with self.subTest(reason=reason):
                controller=self.controller();session=object();controller._relay_session=session
                checking=threading.Event();done=threading.Event();clock=[100.];entered=[];errors=[]
                def check():
                    checking.set()
                    if controller._mine_cancel.is_set() or clock[0]>=101.:
                        raise ValueError('GG_PROTOCOL_INBOX_FORWARD_STOPPED')
                def run():
                    try:
                        with controller._relay_command_lock(controller.node,session,check=check):entered.append(True)
                    except ValueError as error:errors.append(str(error))
                    finally:done.set()
                controller._control.acquire();thread=threading.Thread(target=run,daemon=True);thread.start()
                try:
                    self.assertTrue(checking.wait(1))
                    if reason=='cancel':controller._mine_cancel.set()
                    else:clock[0]=101.
                    self.assertTrue(done.wait(1),'own bound was hidden behind the held command lock')
                    self.assertEqual(entered,[]);self.assertEqual(errors,['GG_PROTOCOL_INBOX_FORWARD_STOPPED'])
                    self.assertFalse(controller._cancel.is_set());self.assertIs(controller._relay_session,session)
                finally:controller._control.release();thread.join(1)
                self.assertFalse(thread.is_alive())

    def test_node_owner_and_book_owner_cycles_release_partial_reservations_and_cancel(self):
        for resource in ('node','book'):
            with self.subTest(resource=resource):
                controller=self.controller();contended=ObservedContentionLock();done=threading.Event();entered=[];errors=[]
                if resource=='node':controller.node._lock=contended
                else:controller._inbox._lock=contended
                def check():
                    if controller._mine_cancel.is_set():raise ValueError('GG_PROTOCOL_INBOX_FORWARD_STOPPED')
                def run():
                    try:
                        with controller._producer_work_scope(controller.node,check):entered.append(True)
                    except ValueError as error:errors.append(str(error))
                    finally:done.set()
                contended.acquire();thread=threading.Thread(target=run,daemon=True);thread.start()
                try:
                    self.assertTrue(contended.contended.wait(1))
                    # This is the observer's node->owner order, or status's
                    # book->owner order. The worker must retain no owner lock
                    # while waiting for the resource held by this thread.
                    acquired=controller.owner._lock.acquire(timeout=.5)
                    self.assertTrue(acquired,'worker retained owner while waiting for node/book')
                    if acquired:controller.owner._lock.release()
                    acquired=controller._control.acquire(timeout=.5)
                    self.assertTrue(acquired,'worker retained command lane during lock contention')
                    if acquired:controller._control.release()
                    controller._mine_cancel.set()
                    self.assertTrue(done.wait(1),'contended reservation ignored own cancellation')
                    self.assertEqual(entered,[]);self.assertEqual(errors,['GG_PROTOCOL_INBOX_FORWARD_STOPPED'])
                finally:contended.release();controller._mine_cancel.set();thread.join(1)
                self.assertFalse(thread.is_alive())


if __name__=='__main__':unittest.main()
