"""Actual typed admission gates with public seams; no actors, keys or POSTs."""
from copy import deepcopy
import base64
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_consensus_process import (
    ACCOUNT_PROOF_PATH, BLOCK_PROOF_PATH, ORIGINAL_CORE_PATH, RECEIPT_PROOF_PATH, OwnedCertificateReadDeferred,
)
from backend.gg_protocol_light import LightProtocolNode
from backend import gg_protocol_runtime as runtime,gg_protocol_operations as operations
from backend import gg_protocol_producer as producer,gg_financial_dag as financial
from backend import gg_financial_account as accounts,gg_protocol_wallets as wallets
from backend.gg_node_store import pack


class BroadcastReadinessTests(unittest.TestCase):
    def node(self,sync=False):
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._node={'process':None,'_ready':None}
        node._lock=threading.RLock();node._check_start=Mock();node.process_ready=lambda:True
        node._status=Mock(return_value={'sync_info':{'catching_up':sync}})
        node.anchor={'genesis_hash':'a'*64,'genesis':{'financial_dag':{}}}
        node.binary='PUBLIC-unused';node._stamp=None
        return node

    def test_only_actual_strict_false_status_is_ready(self):
        node=self.node()
        self.assertTrue(node.check_broadcast_ready());node._status.assert_called_once_with()
        node._status.return_value={'sync_info':{'catching_up':True}}
        with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):node.check_broadcast_ready()
        for malformed in ({},{'sync_info':None},{'sync_info':{}},
                          {'sync_info':{'catching_up':0}},{'sync_info':{'catching_up':'false'}}):
            node._status.return_value=malformed
            with self.assertRaisesRegex(ValueError,'NODE_SYNC_STATUS'):node.check_broadcast_ready()

    def test_broadcast_head_match_requires_exact_live_hash_height_and_epoch(self):
        node=self.node();node._fault='';node._tip=(11,'a'*64)
        expected=(node._node,node._tip)
        sync={'catching_up':False,'latest_block_height':'11','latest_block_hash':'A'*64}
        node._status.return_value={'sync_info':sync}
        self.assertTrue(node.check_broadcast_ready(expected_head=expected))
        sync['latest_block_hash']='B'*64
        self.assertFalse(node.check_broadcast_ready(expected_head=expected))
        sync.update(latest_block_hash='A'*64,latest_block_height='12')
        self.assertFalse(node.check_broadcast_ready(expected_head=expected))
        sync['latest_block_height']='11';node._node=dict(node._node)
        self.assertFalse(node.check_broadcast_ready(expected_head=expected))

    def test_owned_submission_obeys_the_verified_overlap_time_and_height_cutoffs(self):
        node=self.node();node._fault='';node._tip=(11,'a'*64)
        expected=(node._node,node._tip)
        normal={'rotation_height':32,'epoch_end_ns':10_000_000_000}
        # The caller has already verified the solved job and the signed
        # overlap context. Native status can veto but cannot create that trust.
        overlap={'rotation_height':40,'epoch_end_ns':15_000_000_000}
        sync={'catching_up':False,'latest_block_height':'11','latest_block_hash':'a'*64,
              'latest_block_time':'1970-01-01T00:00:09.999999999Z'}
        node._status.return_value={'sync_info':sync}
        self.assertTrue(node.check_broadcast_ready(expected_head=expected,submission_window=normal))

        sync['latest_block_time']='1970-01-01T00:00:10Z'
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,submission_window=normal))
        self.assertTrue(node.check_broadcast_ready(expected_head=expected,submission_window=overlap))

        sync.update(latest_block_time='1970-01-01T00:00:14.999999999Z',latest_block_height='39',latest_block_hash='b'*64)
        self.assertTrue(node.check_broadcast_ready(expected_head=expected,submission_window=overlap))
        sync['latest_block_height']='40'
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,submission_window=overlap))
        sync.update(latest_block_time='1970-01-01T00:00:15Z',latest_block_height='39')
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,submission_window=overlap))

        sync.update(latest_block_time='1970-01-01T00:00:10Z',latest_block_height='11')
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,submission_window=overlap))
        self.assertEqual(node._tip,(11,'a'*64))

    def test_owned_head_reuses_a_certificate_only_for_its_exact_known_hash(self):
        node=self.node();node._fault='';node._tip=(11,'a'*64)
        header={'header':{'height':'11'},'commit':{'block_id':{'hash':'a'*64}}}
        node._packet={'signed_header':header,'state':{'height':10}}
        sync={'latest_block_height':'11','latest_block_hash':'A'*64}
        node._status.return_value={'sync_info':sync};node._rpc=Mock(return_value={'signed_header':header})
        packet,verified=node._read_live_certificate()
        self.assertEqual(packet,node._packet);self.assertIsNot(packet,node._packet);self.assertTrue(verified)
        node._rpc.assert_not_called()
        sync['latest_block_hash']='b'*64
        node._read_live_certificate()
        node._rpc.assert_called_once_with('commit',{'height':'11'})

    def test_advanced_head_reuses_work_only_while_the_entire_committed_context_matches(self):
        node=self.node();node._fault='';node._tip=(11,'a'*64)
        sync={'catching_up':False,'latest_block_height':'12','latest_block_hash':'B'*64}
        node._status.return_value={'sync_info':sync}
        selector={'namespace':'producers','key':'c'*64}
        previous={'height':10,'state_root':'a'*64,'account_root':'d'*64,
                  'protocol':{'time_ns':'100','producer_root':{'hash':'e'*64},'work_anchor_height':'8'}}
        witness={'proof':{'path':['test witness']}}
        packet={'state':previous,'expected_financial_registry':selector,'financial_registry':witness}
        latest=deepcopy(previous);latest.update(height=12,state_root='f'*64)
        latest['protocol']['time_ns']='200'
        node._registry_state=Mock(return_value=(latest,deepcopy(witness)))
        expected=(node._node,node._tip)
        self.assertTrue(node.check_broadcast_ready(expected_head=expected,work_view=(packet,13)))
        node._registry_state.assert_called_once_with(12,selector)
        self.assertEqual(node._tip,(11,'a'*64))
        latest['protocol']['work_anchor_height']='9'
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,work_view=(packet,13)))
        latest['protocol']['work_anchor_height']='8';latest['account_root']='0'*64
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,work_view=(packet,13)))
        node._registry_state.reset_mock()
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,work_view=(packet,11)))
        node._registry_state.assert_not_called()

        # Comet can publish the new block before the application commits it.
        # Deserialize the same ABCI response as a real owned query.
        del node._registry_state
        response={'code':2,'log':'GG_HEIGHT_NOT_RETAINED','height':'11'}
        node._rpc=Mock(return_value={'response':response})
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,work_view=(packet,13)))
        self.assertEqual(node._tip,(11,'a'*64))
        response.update(code=3,log='GG_FINANCIAL_REGISTRY_BUSY',height='12')
        self.assertFalse(node.check_broadcast_ready(expected_head=expected,work_view=(packet,13)))
        response.update(code=2,log='GG_HEIGHT_NOT_RETAINED',height='12')
        with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_QUERY_REJECTED'):
            node.check_broadcast_ready(expected_head=expected,work_view=(packet,13))
        response.update(code=3,log='GG_FINANCIAL_REGISTRY_UNAVAILABLE')
        with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_QUERY_REJECTED'):
            node.check_broadcast_ready(expected_head=expected,work_view=(packet,13))
        self.assertEqual(node._tip,(11,'a'*64))

    def test_account_proof_query_distinguishes_transient_reads_from_unavailable_proofs(self):
        node = self.node()
        node._rpc = Mock()
        for reported, code, log, reason in (
            (11, 2, 'GG_HEIGHT_NOT_RETAINED', 'NATIVE_APP_HEIGHT_PENDING'),
            ('11', 2, 'GG_HEIGHT_NOT_RETAINED', 'NATIVE_APP_HEIGHT_PENDING'),
            ('12', 3, 'GG_FINANCIAL_ACCOUNT_BUSY', 'ACCOUNT_PROOF_BUSY'),
            ('12', 2, 'GG_HEIGHT_NOT_RETAINED', None),
            ('13', 2, 'GG_HEIGHT_NOT_RETAINED', None),
            ('-1', 2, 'GG_HEIGHT_NOT_RETAINED', None),
            (False, 2, 'GG_HEIGHT_NOT_RETAINED', None),
            ('11', 3, 'GG_HEIGHT_NOT_RETAINED', None),
            ('12', 3, 'GG_FINANCIAL_ACCOUNT_UNAVAILABLE', None),
            ('12', 3, 'GG_FINANCIAL_ACCOUNT_SELECTOR', None),
        ):
            with self.subTest(reported=reported, code=code, log=log):
                node._rpc.return_value = {'response': {'height': reported, 'code': code, 'log': log}}
                with self.assertRaisesRegex(ValueError, 'GG_VALIDATOR_QUERY_REJECTED') as error:
                    node._query(ACCOUNT_PROOF_PATH, 12, b'public account selector')
                if reason is None:
                    self.assertIs(type(error.exception), ValueError)
                else:
                    self.assertIsInstance(error.exception, OwnedCertificateReadDeferred)
                    self.assertEqual(error.exception.reason, reason)

    def test_congested_selected_proofs_defer_without_reclassifying_unavailable_data(self):
        node = self.node()
        node._rpc = Mock()
        for path, native_prefix, reason in (
            (BLOCK_PROOF_PATH, 'GG_FINANCIAL_BLOCK', 'BLOCK_PROOF_BUSY'),
            (RECEIPT_PROOF_PATH, 'GG_FINANCIAL_RECEIPT', 'RECEIPT_PROOF_BUSY'),
            (ORIGINAL_CORE_PATH, 'GG_ORIGINAL_CORE', 'ORIGINAL_CORE_READ_BUSY'),
        ):
            with self.subTest(path=path):
                height = None if path == ORIGINAL_CORE_PATH else 12
                node._rpc.return_value = {'response': {'code': 3, 'log': native_prefix + '_BUSY', 'height': 12}}
                with self.assertRaises(OwnedCertificateReadDeferred) as error:
                    node._query(path, height, b'public selector')
                self.assertEqual(error.exception.reason, reason)
                node._rpc.return_value = {'response': {'code': 3, 'log': native_prefix + '_UNAVAILABLE', 'height': 12}}
                with self.assertRaisesRegex(ValueError, 'GG_VALIDATOR_QUERY_REJECTED') as error:
                    node._query(path, height, b'public selector')
                self.assertIs(type(error.exception), ValueError)

    def test_observed_sync_readiness_is_epoch_bound_and_runtime_preserves_it(self):
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        process=SimpleNamespace(pid=101);node._node={'process':process}
        node.role='VALIDATOR';node._fault='';node._recovering=False;node._last_error=''
        node.process_ready=lambda:True;node._alive=lambda:True
        node.resource_observation=lambda:{};node.local_history_observation=lambda:{}
        node.node_key='c'*64;node.member={'validator_key':node.node_key}
        node.profile=SimpleNamespace(name='PublicValidator');node.settings={'peers':[]}
        node.owner=SimpleNamespace(name='PublicOwner',descriptor=lambda:{'label':'PublicOwner','public_keys':['a'*64,'b'*64]},
            snapshot=lambda:{'profile':'PublicOwner'})
        node.anchor={'genesis_hash':'d'*64,'genesis':{'chain_id':'public-sync-fixture',
            'financial_dag':{'network_id':'e'*64},'protocol':{'environment':'TESTNET'}}}
        # Already verified historical proof data is an explicit policy seam;
        # this regression exercises status projection, not SDK cryptography.
        node._packet={'signed_header':{'header':{'time':'1970-01-01T00:00:02Z'}},
            'state':{'height':7,'state_root':'f'*64,
            'financial_dag':{'blocks':'3','applied':'2','rejected':'0'},
            'protocol':{'committee':{'members':[{'account_key':'4'*64,'owner_peer_key':'a'*64,
                'validator_key':node.node_key,'node_key':'3'*64,'power':'10'}]},
                'time_ns':'1','economics':{},'fee_pot_atomic':'0','producer_root':{'count':'0'}}}}
        node._tip=(8,'1'*64);node._verified_at=time.time();node._last_contact=time.time()
        node._peers=[{'node_id':'2'*40}];node._published_records=()
        app=runtime.ProtocolRuntime();app.node=node;app.owner=node.owner
        with patch('backend.gg_consensus_process.OwnedNativeRPC._status',
                return_value={'sync_info':{'catching_up':True},'validator_info':{'voting_power':'10'}}) as status:
            self.assertFalse(node.snapshot()['node_ready'])
            node._status();syncing=node.snapshot()
            self.assertEqual(syncing['state'],'SYNCING')
            self.assertFalse(syncing['node_ready']);self.assertFalse(syncing['consensus_signing'])
            self.assertEqual(syncing['state_root'],'f'*64)
            status.return_value={'sync_info':{'catching_up':False},'validator_info':{'voting_power':'10'}};node._status()
            ready=node.snapshot();self.assertTrue(ready['node_ready']);self.assertTrue(ready['consensus_signing'])
            app._view=ready
            for reported in ('0','9',10,None):
                with self.subTest(reported=reported):
                    status.return_value={'sync_info':{'catching_up':False},'validator_info':{'voting_power':reported}}
                    node._status()
                    self.assertTrue(node.snapshot()['node_ready'])
                    self.assertFalse(node.snapshot()['consensus_signing'])
                    self.assertFalse(app.snapshot()['consensus_signing'])
            status.return_value={'sync_info':{'catching_up':False},'validator_info':{'voting_power':'10'}};node._status()
            self.assertTrue(app.snapshot()['consensus_signing'])
            status.return_value={'sync_info':{'catching_up':True}};node._status()
            current=app.snapshot()
            self.assertFalse(current['node_ready']);self.assertFalse(current['consensus_signing'])
            self.assertEqual(current['state_root'],ready['state_root'])
            status.return_value={'sync_info':{'catching_up':False},'validator_info':{'voting_power':'10'}};node._status()
            node._node={'process':SimpleNamespace(pid=102)}
            self.assertFalse(node.snapshot()['node_ready'])
            self.assertFalse(app.snapshot()['node_ready'])
            node._status();app._view=node.snapshot()
            self.assertTrue(app.snapshot()['node_ready'])
            node._packet['state']['protocol']['committee']['members']=[]
            app._view=node.snapshot()
            self.assertTrue(app._view['node_ready'])
            self.assertFalse(app._view['consensus_signing'])
            self.assertFalse(app.snapshot()['consensus_signing'])
            status.return_value={'sync_info':{'catching_up':0}};node._status()
            self.assertFalse(node.snapshot()['node_ready'])

    def operation(self,node):
        app=runtime.ProtocolRuntime();app.node=node;order=[]
        raw=b'PUBLIC exact original'
        account=SimpleNamespace(_lock=threading.RLock(),public_address=lambda:'b'*64,
            pending_authorization=Mock(return_value=raw),
            operation_submission_status=Mock(return_value={'state':'UNSENT'}),
            claim_operation_submission=Mock(side_effect=lambda value:order.append('claim')))
        app.accounts['Public']=account
        core={'state':{'protocol':{'economics':{'next_epoch':'1'},'work_anchor_height':'1','work_anchor_root':'c'*64},
            'financial_dag':{'checkpoint':'0'}}}
        node.certified_state=lambda:deepcopy(core);node.selected_proof=Mock(return_value={})
        def post(*args,before_post):
            before_post()
            order.append('post')
            return {'code':0}
        node._rpc=Mock(side_effect=post)
        return app,account,order

    def test_catching_up_returns_wait_before_account_claim_or_post(self):
        node=self.node(True);app,account,order=self.operation(node)
        result=app.dispatch('protocol.operation_submit',{'profile':'Public','attempts':1})
        self.assertEqual(result['state'],'WAIT_FOR_NODE_SYNC');self.assertEqual(result['broadcast_attempts'],0)
        account.pending_authorization.assert_not_called();account.claim_operation_submission.assert_not_called()
        node._rpc.assert_not_called();self.assertEqual(order,[])

    def submit_operation(self,node):
        app,account,order=self.operation(node)
        original={'intent':{'cancel':{}},'fee':{'body':{'nonce':'1'},'signature':'PUBLIC'}}
        with patch.object(operations,'decode_authorization',return_value=original),\
                patch.object(operations,'assemble',return_value=({'schema':operations.OPERATION},0,False)),\
                patch.object(financial,'source_hash',return_value='d'*64):
            result=app.dispatch('protocol.operation_submit',{'profile':'Public','attempts':1})
        return result,account,order

    def test_sync_rechecked_immediately_before_claim(self):
        node=self.node()
        node._status.side_effect=[{'sync_info':{'catching_up':False}},{'sync_info':{'catching_up':True}}]
        result,account,order=self.submit_operation(node)
        self.assertEqual(result['state'],'WAIT_FOR_NODE_SYNC')
        self.assertEqual(node._status.call_count,2)
        account.claim_operation_submission.assert_not_called();node._rpc.assert_not_called();self.assertEqual(order,[])

    def test_ready_operation_preserves_claim_before_sole_post(self):
        node=self.node();result,account,order=self.submit_operation(node)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(order,['claim','post'])
        self.assertEqual(node._status.call_count,2)
        account.claim_operation_submission.assert_called_once_with(b'PUBLIC exact original')
        node._rpc.assert_called_once()

    def test_producer_gate_precedes_protected_attempt_and_post(self):
        node=self.node(True);identifier='e'*64;key='f'*64;raw=b'PUBLIC work wrapper';order=[]
        node.anchor['genesis']['protocol']={'economics':{'epoch_seconds':'10'}}
        state={'schema':producer.SCHEMA,'broadcast':{identifier:'UNSENT'},'work':{identifier:producer._hash(raw)}}
        cursor=SimpleNamespace(fetchone=lambda:(len(raw),))
        wire_cursor=SimpleNamespace(fetchone=lambda:(raw,))
        profile=SimpleNamespace(_lock=threading.RLock(),_meta={'protocol_producer':state},
            _db=SimpleNamespace(execute=Mock(side_effect=lambda sql,*a:cursor if 'length(wire)' in sql else wire_cursor)))
        engine=producer.ProtocolProducer.__new__(producer.ProtocolProducer)
        engine.profile=profile;engine.node=node;engine.anchor=node.anchor;engine._check=Mock()
        engine._work_verification=None
        node._tip=(11,'a'*64);node._fault=''
        packet={'state':{'financial_dag':{'checkpoint':'0'}},'signed_header':{'commit':{'block_id':{'hash':'a'*64}}}}
        engine.reconcile=Mock(return_value=(packet,{'sequence':'0'}))
        engine._pending=Mock(return_value=[(identifier,0,0)])
        engine.pending_broadcasts=lambda _:((identifier,profile._meta['protocol_producer']['broadcast'][identifier]),)
        engine._verified_retained_work=Mock(return_value=({'body':{'producer_key':key,'sequence':'1'}},{}))
        def save(value):profile._meta['protocol_producer']=value;order.append('claim')
        engine._save=Mock(side_effect=save)
        def post(*args,before_post):
            before_post();order.append('post');return {'code':0}
        node._rpc=Mock(side_effect=post)
        window={'ready':True,'reason':'READY','certificate_height':11,'rotation_height':35,'epoch_end_ns':10_000_000_000}
        with patch.object(producer,'assess_work_window',return_value=window),\
                patch.object(producer,'_work_context_changed',return_value=False),\
                patch.object(financial,'source_hash',return_value='d'*64):
            with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):engine.submit_pending(key)
            engine._save.assert_not_called();node._rpc.assert_not_called()
            self.assertEqual(profile._meta['protocol_producer']['broadcast'][identifier],'UNSENT')
            node._status.return_value={'sync_info':{'catching_up':False,'latest_block_height':'11',
                'latest_block_hash':'a'*64,'latest_block_time':'1970-01-01T00:00:02Z'}}
            self.assertEqual(engine.submit_pending(key)['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(order,['claim','post'])
        self.assertEqual(profile._meta['protocol_producer']['broadcast'][identifier],'ATTEMPTED')

    def rpc_error(self,error,method='broadcast_tx_sync'):
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._start_cancelled=lambda:False;node._unchanged=lambda:None;node._owned=lambda:True
        response=SimpleNamespace(status=200,read=lambda limit:pack({'jsonrpc':'2.0','id':1,'error':error}),will_close=False)
        connection=Mock();connection.sock=None;connection.getresponse.return_value=response
        node._connection=connection;node.rpc_port=1;node.owner=object();node._node={'process':object()}
        node._connection_completed=(connection,node.owner,node._node,node.rpc_port,time.monotonic())
        return node._rpc(method,b'PUBLIC batch' if method=='broadcast_tx_sync' else None)

    def test_only_exact_comet_catching_up_error_gets_bounded_mapping(self):
        error={'code':-32603,'message':'Internal error','data':'endpoint is closed while node is catching up'}
        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_NODE_CATCHING_UP$'):self.rpc_error(error)
        for changed in ({**error,'data':error['data']+' PUBLIC arbitrary data'},
                        {**error,'code':-32603.0},{**error,'extra':'PUBLIC'},
                        {**error,'message':'Changed'}):
            with self.assertRaisesRegex(ValueError,'^GG_VALIDATOR_RPC_UNAVAILABLE$'):self.rpc_error(changed)
        with self.assertRaisesRegex(ValueError,'^GG_VALIDATOR_RPC_UNAVAILABLE$'):self.rpc_error(error,'status')

    def test_relay_checks_sync_before_ingress_claim_or_post(self):
        node=self.node(True);node._rpc=Mock();app=runtime.ProtocolRuntime();app.node=node
        app.owner=SimpleNamespace(_closed=False,_failed=False);session=object();app._relay_session=session
        app._relay_policy={'accept_operations':True}
        raw=pack({'schema':'gg.financial-dag.batch.v2','blocks':[],'operations':[{}],'genesis_hash':node.anchor['genesis_hash']})
        request={'method':'operation','batch':base64.b64encode(raw).decode()};order=[]
        with patch.object(app,'_check_relay_session'),\
                patch.object(runtime.operation_submission,'prepare_relay_operation',return_value=lambda:order.append('claim')) as prepare:
            with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):app._relay_request(node,'PUBLIC peer',request,session)
            prepare.assert_not_called();node._rpc.assert_not_called()
            node._status.return_value={'sync_info':{'catching_up':False}}
            def post(*args,before_post):
                before_post()
                order.append('post')
                return {'code':0}
            node._rpc.side_effect=post
            self.assertEqual(app._relay_request(node,'PUBLIC peer',request,session),{'code':0})
        self.assertEqual(order,['claim','post'])

    def test_capabilities_disable_mutations_while_catching_up_but_keep_receipt_reads(self):
        node=self.node(True);app=runtime.ProtocolRuntime();session=object()
        app.node=node;app._relay_session=session;app._inbox=object()
        app._relay_policy={'accept_accounts':True,'accept_operations':True,'producer_slot':0}
        app.owner=SimpleNamespace(_closed=False,_failed=False,descriptor=lambda:{'public_keys':['a'*64,'b'*64]})
        app.producer=SimpleNamespace(payment_admission_status=Mock(return_value={'ready':True,'reason':''}))
        request={'method':'account_capabilities'}
        with patch.object(app,'_check_relay_session'),patch.object(runtime.operation_submission,'validate',return_value={}):
            result=app._relay_account_request(node,'PUBLIC peer',request,session)
            self.assertFalse(result['node_admission_ready']);self.assertFalse(result['accepts_payment_originals'])
            self.assertFalse(result['accepts_wallet_registrations']);self.assertFalse(result['payment_admission_ready'])
            self.assertEqual(result['node_admission_reason'],'GG_PROTOCOL_NODE_CATCHING_UP')
            self.assertTrue(result['receipt_lookup']);app.producer.payment_admission_status.assert_not_called()
            node._status.return_value={'sync_info':{'catching_up':False}}
            result=app._relay_account_request(node,'PUBLIC peer',request,session)
            self.assertTrue(result['node_admission_ready']);self.assertTrue(result['accepts_payment_originals'])
            self.assertTrue(result['accepts_wallet_registrations']);self.assertTrue(result['payment_admission_ready'])
            self.assertFalse(result['accepts_holder_claims'])
            node._packet={'state':{'protocol':{'holder_fees':{'reserve':'0'}}}}
            node._tip=(21,'PUBLIC verified tip seam')
            result=app._relay_account_request(node,'PUBLIC peer',request,session)
            self.assertTrue(result['accepts_holder_claims'])
            node._status.return_value={'sync_info':{'catching_up':'false'}}
            result=app._relay_account_request(node,'PUBLIC peer',request,session)
            self.assertFalse(result['node_admission_ready'])
            self.assertFalse(result['accepts_holder_claims'])
            self.assertEqual(result['node_admission_reason'],'GG_PROTOCOL_NODE_ADMISSION_UNAVAILABLE')

    def test_light_capability_preflight_requires_explicit_ready_before_local_claim(self):
        pin={'genesis_hash':'a'*64};order=[]
        class Account:
            def __init__(self):self._lock=threading.RLock()
            def anchor(self):return pin
            def public_address(self):return 'b'*64
            def remember_account(self,packet):order.append('proof')
            def claim_operation_submission(self,raw):order.append('claim')
        account=Account();node=LightProtocolNode.__new__(LightProtocolNode)
        node.anchor=pin;node._check_start=Mock();node.selected_proof=Mock(return_value={})
        node._node={};node._stop_signal=threading.Event();node._call=Mock()
        def send(*args,before_write,**kwargs):
            before_write()
            order.append('post')
            return {'code':0}
        node._transport=SimpleNamespace(_call_operation=Mock(side_effect=send))
        good={'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        with patch.object(accounts,'AccountProfile',Account),\
                patch.object(runtime.operation_submission,'authorization_from_batch',return_value=(b'PUBLIC original',{})):
            for capabilities in (None,{}, {**good,'node_admission_ready':False},
                                 {**good,'node_admission_ready':1},{**good,'node_admission_ready':'true'}):
                node._call.return_value=capabilities
                with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):node.submit_operation(b'PUBLIC batch',account)
            self.assertNotIn('claim',order);node._transport._call_operation.assert_not_called()
            order.clear();node._call.return_value=good
            self.assertEqual(node.submit_operation(b'PUBLIC batch',account),{'code':0})
        self.assertEqual(order,['proof','claim','post'])
        node._call.assert_called_with({'method':'account_capabilities'})

    def test_wallet_prepare_rejects_unready_peer_before_creating_any_key(self):
        node=SimpleNamespace(role='LIGHT',_call=Mock());controller=SimpleNamespace()
        good={'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True,'accepts_wallet_registrations':True}
        with patch.object(wallets,'_policy',return_value=(node,{}, {'active':True})),\
                patch.object(accounts.AccountProfile,'create') as create,patch.object(accounts,'profile_path') as path:
            for capabilities in (None,{}, {**good,'node_admission_ready':False},{**good,'node_admission_ready':1}):
                node._call.return_value=capabilities
                with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):wallets.prepare(controller,{})
            create.assert_not_called();path.assert_not_called()
        node._call.return_value=good;wallets._capabilities(node)

    def test_runtime_light_wait_result_is_allowed_only_while_original_remains_unsent(self):
        for consumed in (False,True):
            node=LightProtocolNode.__new__(LightProtocolNode)
            node._node={'process':None,'_ready':None}
            node.process_ready=lambda:True;node._check_start=Mock();node.anchor={'genesis_hash':'a'*64,'genesis':{'financial_dag':{}}}
            from contextlib import nullcontext
            node.verification=lambda:nullcontext()
            node.binary='PUBLIC-unused';node._stamp=None
            app,account,_=self.operation(node)
            if consumed:
                account.operation_submission_status.side_effect=[{'state':'UNSENT'},{'state':'UNSENT'},{'state':'ATTEMPTED'}]
            node.submit_operation=Mock(side_effect=ValueError('GG_PROTOCOL_NODE_CATCHING_UP'))
            original={'intent':{'cancel':{}},'fee':{'body':{'nonce':'1'},'signature':'PUBLIC'}}
            with patch.object(operations,'decode_authorization',return_value=original),\
                    patch.object(operations,'assemble',return_value=({'schema':operations.OPERATION},0,False)),\
                    patch.object(financial,'source_hash',return_value='d'*64):
                if consumed:
                    with self.assertRaisesRegex(ValueError,'NODE_CATCHING_UP'):
                        app.dispatch('protocol.operation_submit',{'profile':'Public','attempts':1})
                else:
                    result=app.dispatch('protocol.operation_submit',{'profile':'Public','attempts':1})
                    self.assertEqual(result['state'],'WAIT_FOR_NODE_SYNC');self.assertEqual(result['broadcast_attempts'],0)


if __name__=='__main__':unittest.main()
