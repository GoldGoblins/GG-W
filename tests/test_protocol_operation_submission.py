"""Protected relay guards and real fee signatures with declared SDK seams."""
import base64
from contextlib import ExitStack,closing
from copy import deepcopy
import http.client
from pathlib import Path
import socket
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_node_store as nodes,portable_wallet_vault as vault
from backend import gg_protocol_operations as operations,gg_financial_protocol as protocol
from backend import gg_financial_dag as financial
from backend import gg_protocol_operation_submission as guard
from backend import gg_protocol_runtime as runtime,gg_protocol_light as light
from backend.gg_protocol_node import OwnedProtocolNode
from backend.test_artifact_budget import ArtifactBudget
from tests.test_durable_node_store import configuration
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests.test_financial_general_clients import public_key
from tests.test_protocol_operation_work_window import guarded_light_call,owned_loopback_rpc,read_loopback_post


class OperationSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-operation-submission-');self.addCleanup(self.temp.cleanup)
        self.budget=ArtifactBudget(Path(self.temp.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(nodes,'ROOT',self.budget.path/'nodes'))
        self.stack.enter_context(vault.session('PUBLIC disposable operation guard fixture'))
        self.owner=nodes.NodeProfile.create('Relay',configuration());self.profiles=[self.owner]
        self.addCleanup(lambda:[item.close() for item in reversed(self.profiles)])
        self.pin=public_protocol_pin();self.nonces={};self.balance=10**12
        self.height=20;self.state_root='f'*64
        self.node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        self.node._node={}
        self.node.anchor=self.pin;self.node.binary=Path('PUBLIC-unused-native');self.node._stamp=None
        self.node.process_ready=lambda:True
        self.node._check_start=lambda:None
        self.node.check_broadcast_ready=lambda:True
        self.node.selected_proof=lambda kind,sender:{'sender':sender,'state':{'height':self.height,'state_root':self.state_root}}
        self.verify=self.stack.enter_context(patch.object(financial,'verify_account',side_effect=lambda packet,*a,**k:
            {'financial_account_verified':True,'financial_account_exists':True,'financial_account':{
                'address':packet['sender'],'nonce':str(self.nonces.get(packet['sender'],0)),
                'balance_atomic':str(self.balance)}}))
        self.stack.enter_context(patch.object(protocol,'verify_selected',new=self.verify))

    def authorization(self,nonce=0,signer=None,*,intent=None):
        signer=public_key(0) if signer is None else signer;sender=signer.pubkey().hex()
        if intent is None:
            intent={'cancel':{'schema':'gg.financial.nonce-cancel.v1','genesis_hash':self.pin['genesis_hash'],
                              'sender':sender,'nonce':str(nonce),'replaces':'a'*64}}
        body={'chain_id':self.pin['genesis']['chain_id'],'genesis_hash':self.pin['genesis_hash'],
              'max_fee_atomic':'1000000','nonce':str(nonce),'operation_root':operations.intent_root(intent,self.pin),
              'schema':operations.FEE,'sender':sender}
        fee={'body':body,'signature':signer.sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+nodes.pack(body)).hex()}
        raw=nodes.pack({'schema':operations.DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'intent':intent,'fee':fee})
        operation={'schema':operations.OPERATION,'fee':fee,**intent}
        return raw,operation,sender

    def batch(self,operation,sequence='1',previous='b'*64):
        return nodes.pack({'schema':'gg.financial-dag.batch.v2','genesis_hash':self.pin['genesis_hash'],
            'blocks':[],'operations':[operation],'previous':previous,'sequence':sequence,
            'source_hash':financial.source_hash(self.pin['genesis']['financial_dag'])})

    def test_mutable_batch_wrappers_keep_the_exact_signed_authorization(self):
        original,operation,_=self.authorization()
        self.assertEqual(guard.authorization_from_batch(self.batch(operation),self.pin)[0],original)
        self.assertEqual(guard.authorization_from_batch(self.batch(operation,'8','c'*64),self.pin)[0],original)
        changed=deepcopy(operation);changed['fee']['body']['max_fee_atomic']='999999'
        with self.assertRaises(ValueError):guard.authorization_from_operation(changed,self.pin)
        self.assertEqual(guard.validate(self.owner)['active'],{})

    def test_new_profile_has_authenticated_fresh_ingress_but_legacy_absence_denies(self):
        self.assertTrue(guard.validate(self.owner)['fresh_from_creation'])
        def legacy():
            self.owner._meta.pop(guard.META);self.owner._db.execute('DELETE FROM metadata WHERE name=?',(guard.META,))
        self.owner._write(legacy);self.owner.close()
        self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        _,operation,_=self.authorization()
        with self.assertRaisesRegex(ValueError,'LEGACY_OPERATION_HISTORY_UNKNOWN'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.verify.assert_not_called()

    def test_duplicate_authorization_is_blocked_across_wrapper_changes_and_cold_open(self):
        raw,operation,_=self.authorization()
        identifier=guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.assertEqual(identifier,operations.authorization_id(nodes.unpack(raw)['fee']))
        self.owner.close();self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation,'2','c'*64))
        self.assertEqual(len(guard.validate(self.owner)['active']),1)

    def test_bad_signature_or_noncurrent_nonce_cannot_consume_ingress(self):
        _,operation,sender=self.authorization();changed=deepcopy(operation)
        changed['fee']['signature']='0'*128
        with self.assertRaises(ValueError):guard.claim_relay_operation(self.owner,self.node,self.batch(changed))
        self.nonces[sender]=1
        with self.assertRaisesRegex(ValueError,'NONCE_NOT_CURRENT'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.assertEqual(guard.validate(self.owner)['active'],{})

    def test_holder_claim_preserves_one_attempt_until_route_and_certified_head_match(self):
        from backend import gg_financial_account as accounts
        raw,operation,sender=self.authorization(intent={'holder_claim':{'schema':operations.HOLDER_CLAIM,'amount_atomic':'2000'}})
        commitment={'checkpoint':'4'}
        packet={'sender':sender,'expected_financial_account':sender,'state':{'height':self.height,
            'state_root':self.state_root,'financial_dag':commitment,'protocol':{'holder_fees':{'reserve':'3000'}}}}
        proof={**self.verify(packet),'financial_account_address':sender,'financial_holder_fee_accrued_atomic':'1999'}
        valid=self.batch(operation,'5',operations._digest(financial.DOMAIN+b'DAG-COMMITMENT\0',commitment))
        wrong_head=self.batch(operation)

        class Account:
            def __init__(inner):
                inner._lock=threading.RLock();inner.claim_operation_submission=Mock()
            def anchor(inner):return self.pin
            def public_address(inner):return sender
            def remember_account(inner,packet):pass

        account=Account();client=light.LightProtocolNode.__new__(light.LightProtocolNode)
        client.anchor=self.pin;client.binary=self.node.binary;client._stamp=None;client._check_start=lambda:None
        client._node={};client._stop_signal=threading.Event()
        client.selected_proof=lambda *args:packet
        capabilities={'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        client._call=lambda query:capabilities
        client._transport=SimpleNamespace(_call_operation=Mock(side_effect=guarded_light_call(lambda request:{'code':0})))
        with patch.object(accounts,'AccountProfile',Account), patch.object(operations,'holder_packet',return_value=packet), \
                patch.object(protocol,'verify_selected',return_value=proof):
            with self.assertRaisesRegex(ValueError,'HOLDER_RELAY_UNAVAILABLE'):
                client.submit_operation(valid,account)
            capabilities['accepts_holder_claims']=True
            with self.assertRaises(light.OperationSubmissionDeferred):client.submit_operation(wrong_head,account)
            with self.assertRaisesRegex(ValueError,'HOLDER_CLAIM_AMOUNT'):client.submit_operation(valid,account)
            with self.assertRaisesRegex(ValueError,'OPERATION_HEAD_CHANGED'):
                guard.claim_relay_operation(self.owner,self.node,wrong_head)
            with self.assertRaisesRegex(ValueError,'HOLDER_CLAIM_AMOUNT'):
                guard.claim_relay_operation(self.owner,self.node,valid)
            account.claim_operation_submission.assert_not_called()
            client._transport._call_operation.assert_not_called()
            self.assertEqual(guard.validate(self.owner)['active'],{})
            proof['financial_holder_fee_accrued_atomic']='2000'
            self.assertEqual(client.submit_operation(valid,account),{'code':0})
            account.claim_operation_submission.assert_called_once_with(raw)
            client._transport._call_operation.assert_called_once()
            self.assertEqual(guard.claim_relay_operation(self.owner,self.node,valid),
                operations.authorization_id(operation['fee']))
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
                guard.claim_relay_operation(self.owner,self.node,valid)

    def test_fresh_relay_accepts_external_wallet_without_a_local_account_profile(self):
        _,operation,sender=self.authorization(signer=public_key(88))
        identifier=guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.assertEqual(guard.validate(self.owner)['active'][identifier]['sender'],sender)
        self.assertFalse((self.budget.path/'accounts').exists())

    def test_valid_new_work_for_the_same_signed_fee_cannot_reset_a_relay_attempt(self):
        invite=self.pin['genesis']['protocol']['initial_producers'][0]
        signer=public_key(303);sender=signer.pubkey().hex();intent={'producer':invite}
        body=operations.fee_body(intent,self.pin,sender,0,max_fee='1000000')
        fee={'body':body,'signature':signer.sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+nodes.pack(body)).hex()}
        raw=nodes.pack({'schema':operations.DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'fee':fee,'intent':intent})
        context={'time_ns':'1700000010000000000','economics':{'next_epoch':'1'},
                 'work_anchor_height':'10','work_anchor_root':'d'*64}
        def packet(sender=sender):return {'sender':sender,'state':{'height':self.height,'state_root':self.state_root,'protocol':deepcopy(context)}}
        self.node.selected_proof=lambda kind,selected:packet(selected)
        first,_,_=operations.assemble(raw,packet(),self.pin,worker=public_key(304),attempts=1)
        damaged=deepcopy(first);damaged['producer']['work']['signature']='0'*128
        with self.assertRaises(ValueError):guard.claim_relay_operation(self.owner,self.node,self.batch(damaged))
        self.assertEqual(guard.validate(self.owner)['active'],{})
        guard.claim_relay_operation(self.owner,self.node,self.batch(first))
        context.update(work_anchor_height='11',work_anchor_root='e'*64)
        self.height=21;self.state_root='e'*64
        second,_,_=operations.assemble(raw,packet(),self.pin,worker=public_key(304),attempts=1)
        self.assertNotEqual(first['producer']['work'],second['producer']['work'])
        self.assertEqual(guard.authorization_from_operation(first,self.pin),guard.authorization_from_operation(second,self.pin))
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(second,'2','c'*64))

    def test_active_capacity_is_retired_by_sdk_nonce_and_is_not_a_lifetime_count(self):
        with patch.object(guard,'MAX_ACTIVE',1):
            for nonce in range(5):
                _,operation,sender=self.authorization(nonce)
                self.nonces[sender]=nonce
                guard.claim_relay_operation(self.owner,self.node,self.batch(operation,str(nonce+1)))
                self.assertEqual(len(guard.validate(self.owner)['active']),1)
                self.nonces[sender]=nonce+1
                self.assertEqual(guard.retire_relay_operations(self.owner,self.node),1)
                self.assertEqual(guard.validate(self.owner)['active'],{})
        _,old,_=self.authorization(0)
        with self.assertRaisesRegex(ValueError,'NONCE_NOT_CURRENT'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(old))

    def test_unresolved_capacity_is_backpressure_without_eviction(self):
        _,first,_=self.authorization();_,second,_=self.authorization(signer=public_key(1))
        with patch.object(guard,'MAX_ACTIVE',1):
            guard.claim_relay_operation(self.owner,self.node,self.batch(first))
            before=deepcopy(guard.validate(self.owner)['active'])
            with self.assertRaisesRegex(ValueError,'ACTIVE_LIMIT'):
                guard.claim_relay_operation(self.owner,self.node,self.batch(second))
            self.assertEqual(guard.validate(self.owner)['active'],before)

    def test_unverified_retirement_cannot_free_an_attempt(self):
        _,operation,sender=self.authorization();guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.nonces[sender]=1;self.verify.side_effect=ValueError('GG_PUBLIC_SDK_FIXTURE_FAILURE')
        self.assertEqual(guard.retire_relay_operations(self.owner,self.node),0)
        self.assertEqual(len(guard.validate(self.owner)['active']),1)

    def test_sdk_retirement_floor_blocks_old_valid_proofs_after_cold_node_switch(self):
        _,operation,sender=self.authorization();guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        self.nonces[sender]=1;self.height=21;self.state_root='e'*64
        self.assertEqual(guard.retire_relay_operations(self.owner,self.node),1)
        self.owner.close();self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        self.nonces[sender]=0;self.height=20;self.state_root='f'*64
        with self.assertRaisesRegex(ValueError,'PROOF_REWIND'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation,'2','c'*64))
        self.height=21;self.state_root='d'*64
        with self.assertRaisesRegex(ValueError,'PROOF_CONFLICT'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation,'3','d'*64))
        self.assertEqual(guard.validate(self.owner)['active'],{})

    def test_prepared_relay_attempts_share_current_durable_guard_and_floor(self):
        _,operation,sender=self.authorization()
        process=object();self.node._node['process']=process
        first=guard.prepare_relay_operation(self.owner,self.node,self.batch(operation))
        second=guard.prepare_relay_operation(self.owner,self.node,self.batch(operation,'2','c'*64))
        self.assertEqual(guard.validate(self.owner)['active'],{})
        with patch.object(self.node,'selected_proof',side_effect=AssertionError('nested RPC during claim')):
            self.node._node['process']=object()
            with self.assertRaisesRegex(ValueError,'RELAY_TARGET_STOPPED'):first()
            self.node._node['process']=process
            identifier=first()
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):second()
        stale=guard.prepare_relay_operation(self.owner,self.node,self.batch(operation))
        self.nonces[sender]=1;self.height=21;self.state_root='e'*64
        self.assertEqual(guard.retire_relay_operations(self.owner,self.node),1)
        with self.assertRaisesRegex(ValueError,'PROOF_REWIND'):stale()
        state=guard.validate(self.owner)
        self.assertNotIn(identifier,state['active'])
        self.assertEqual(state['floors'][self.pin['genesis_hash']]['height'],'21')

    def test_signed_metadata_guard_tampering_is_detected_on_cold_open(self):
        _,operation,_=self.authorization();guard.claim_relay_operation(self.owner,self.node,self.batch(operation))
        forged=deepcopy(self.owner._meta[guard.META]);forged['active']={}
        self.owner._db.execute('UPDATE metadata SET value=? WHERE name=?',(nodes.pack(forged),guard.META))
        self.owner.close()
        with self.assertRaisesRegex(ValueError,'HEAD'):nodes.NodeProfile.open('Relay')

    def test_real_relay_dispatch_persists_before_post_and_rejects_second_wrapper(self):
        _,operation,_=self.authorization();app=runtime.ProtocolRuntime()
        app.owner=self.owner;app.node=self.node;session=object();app._relay_session=session
        app._relay_policy={'accept_operations':True};calls=[]
        def post(method,raw,*,before_post):
            before_post()
            self.assertEqual(len(guard.validate(self.owner)['active']),1)
            calls.append((method,raw));return {'code':0}
        self.node._rpc=post
        with patch.object(app,'_check_relay_session'):
            request={'method':'operation','batch':base64.b64encode(self.batch(operation)).decode('ascii')}
            self.assertEqual(app._relay_request(self.node,'PUBLIC-peer',request,session),{'code':0})
            request['batch']=base64.b64encode(self.batch(operation,'2','c'*64)).decode('ascii')
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
                app._relay_request(self.node,'PUBLIC-peer',request,session)
        self.assertEqual(len(calls),1)

    def test_relay_durable_storage_failure_prevents_post(self):
        _,operation,_=self.authorization();app=runtime.ProtocolRuntime()
        app.owner=self.owner;app.node=self.node;session=object();app._relay_session=session
        app._relay_policy={'accept_operations':True};sent=[]
        def post(method,raw,*,before_post):
            before_post()
            sent.append(raw)
        self.node._rpc=Mock(side_effect=post)
        with patch.object(app,'_check_relay_session'),patch.object(self.owner,'_write',side_effect=OSError('PUBLIC disk fixture')):
            with self.assertRaises(OSError):app._relay_request(self.node,'PUBLIC-peer',
                {'method':'operation','batch':base64.b64encode(self.batch(operation)).decode('ascii')},session)
        self.node._rpc.assert_called_once();self.assertEqual(sent,[])

    def test_relay_failed_tcp_and_lost_response_keep_distinct_durable_attempt_states(self):
        expected,operation,_=self.authorization()
        app=runtime.ProtocolRuntime();app.node=self.node;session=object();app._relay_session=session
        app._relay_policy={'accept_operations':True};app.owner=self.node.owner=self.owner
        raw=self.batch(operation);request={'method':'operation','batch':base64.b64encode(raw).decode('ascii')}
        with socket.socket() as local_socket:
            local_socket.bind(('127.0.0.1',0))
            with owned_loopback_rpc(self.node,local_socket),self.assertRaises(OSError):
                app._relay_request(self.node,'PUBLIC peer',request,session)
        self.owner.close();self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        app.owner=self.node.owner=self.owner
        self.assertEqual(guard.validate(self.owner)['active'],{})
        captured=[]
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            def receive_and_close():
                try:captured.append(read_loopback_post(listener))
                except (OSError,ValueError,TypeError) as error:captured.append(error)
            sink=threading.Thread(target=receive_and_close,daemon=True)
            sink.start()
            try:
                with owned_loopback_rpc(self.node,listener),self.assertRaises(http.client.RemoteDisconnected):
                    app._relay_request(self.node,'PUBLIC peer',request,session)
            finally:sink.join(4)
            self.assertFalse(sink.is_alive())
        self.assertEqual(len(captured),1)
        first,body=captured[0]
        self.assertEqual(first,b'POST / HTTP/1.1\r\n')
        self.assertEqual(body['method'],'broadcast_tx_sync')
        self.assertEqual(base64.b64decode(body['params']['tx'],validate=True),raw)
        self.assertEqual(guard.authorization_from_batch(raw,self.pin)[0],expected)
        self.owner.close();self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        self.assertEqual(len(guard.validate(self.owner)['active']),1)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            guard.claim_relay_operation(self.owner,self.node,self.batch(operation,'2','c'*64))

    def test_relay_replaced_after_tcp_setup_writes_neither_attempt_nor_post(self):
        _,operation,_=self.authorization()
        app=runtime.ProtocolRuntime();app.node=self.node;session=object();app._relay_session=session
        app._relay_policy={'accept_operations':True};app.owner=self.node.owner=self.owner
        request={'method':'operation','batch':base64.b64encode(self.batch(operation)).decode('ascii')}
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            with owned_loopback_rpc(self.node,listener), \
                    closing(http.client.HTTPConnection('127.0.0.1',listener.getsockname()[1],timeout=3)) as connection:
                connect=connection.connect
                def replace_session():
                    connect()
                    app._relay_session=object()
                with patch.object(connection,'connect',side_effect=replace_session), \
                        patch.object(http.client,'HTTPConnection',return_value=connection), \
                        self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_RELAY_TARGET_STOPPED$'):
                    app._relay_request(self.node,'PUBLIC peer',request,session)
            peer,_=listener.accept()
            with peer:
                peer.settimeout(3)
                self.assertEqual(peer.recv(1),b'')
        self.owner.close();self.owner=nodes.NodeProfile.open('Relay');self.profiles.append(self.owner)
        self.assertEqual(guard.validate(self.owner)['active'],{})

    def test_light_generic_operation_paths_cannot_bypass_the_account_guard(self):
        node=light.LightProtocolNode.__new__(light.LightProtocolNode)
        node._check_start=lambda:None;node._transport=SimpleNamespace(call=Mock())
        _,operation,_=self.authorization()
        for call in (lambda:node._rpc('broadcast_tx_sync',self.batch(operation)),
                     lambda:node._call({'method':'operation','batch':'PUBLIC'})):
            with self.assertRaisesRegex(ValueError,'GUARD_REQUIRED'):call()
        node._transport.call.assert_not_called()

    def test_light_terminal_claims_before_transport_and_does_not_retry_a_lost_response(self):
        from backend import gg_financial_account as accounts
        raw,operation,sender=self.authorization();order=[]
        class Account:
            def __init__(inner):inner._lock=threading.RLock();inner.attempted=False
            def anchor(inner):return self.pin
            def public_address(inner):return sender
            def remember_account(inner,packet):order.append('proof')
            def claim_operation_submission(inner,value):
                self.assertEqual(value,raw)
                if inner.attempted:raise ValueError('GG_ACCOUNT_OPERATION_ALREADY_ATTEMPTED')
                inner.attempted=True;order.append('durable-claim')
        account=Account();node=light.LightProtocolNode.__new__(light.LightProtocolNode)
        node._check_start=lambda:None;node.anchor=self.pin;node.selected_proof=lambda *args:{'public':'SDK seam'}
        node._node={};node._stop_signal=threading.Event()
        node._call=lambda value:{'schema':'gg.protocol.payment-capabilities.v1','node_admission_ready':True}
        def call(value):
            self.assertTrue(account.attempted);order.append('transport')
            raise OSError('PUBLIC lost-response fixture')
        wire_call=Mock(side_effect=call)
        node._transport=SimpleNamespace(_call_operation=guarded_light_call(wire_call))
        with patch.object(accounts,'AccountProfile',Account):
            with self.assertRaises(OSError):node.submit_operation(self.batch(operation),account)
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
                node.submit_operation(self.batch(operation,'2','c'*64),account)
        self.assertEqual(order[:3],['proof','durable-claim','transport'])
        wire_call.assert_called_once()

    def test_runtime_local_operation_claims_its_original_before_post(self):
        raw,operation,sender=self.authorization();app=runtime.ProtocolRuntime()
        self.node._node={}
        app.owner=self.owner;app.node=self.node;order=[];attempted=[]
        def claim(value):
            self.assertEqual(value,raw)
            if attempted:raise ValueError('GG_ACCOUNT_OPERATION_ALREADY_ATTEMPTED')
            attempted.append(True);order.append('claim')
        account=SimpleNamespace(_lock=threading.RLock(),public_address=lambda:sender,
            pending_authorization=lambda packet:raw,claim_operation_submission=claim,
            operation_submission_status=lambda raw:{'state':'ATTEMPTED' if attempted else 'UNSENT'})
        app.accounts['External']=account
        self.node.certified_state=lambda:{'state':{'protocol':{'economics':{'next_epoch':'1'},
            'work_anchor_height':'10','work_anchor_root':'a'*64},'financial_dag':{'checkpoint':'0'}}}
        def post(*args,before_post):
            self.assertEqual(order,[])
            before_post()
            order.append('post')
            return {'code':0}
        self.node._rpc=post
        with patch.object(operations,'assemble',return_value=(operation,1,False)):
            result=app.dispatch('protocol.operation_submit',{'profile':'External','attempts':1})
            self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
                app.dispatch('protocol.operation_submit',{'profile':'External','attempts':1})
        self.assertEqual(order,['claim','post'])


if __name__=='__main__':unittest.main()
