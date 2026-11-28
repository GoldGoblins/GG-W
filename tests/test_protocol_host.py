"""Protected host admission and real public signatures, without native actors.

Only native genesis review and the live node/relay transport lifecycle are
explicit seams. These tests make no execution or actual network assertions.
"""
from base64 import b64encode
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import queue
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_consensus_profile as validators, gg_observer_profile as observers
from backend import gg_financial_account as accounts, gg_node_store as nodes
from backend import gg_protocol_host as host, gg_protocol_provisioning as provisioning
from backend import gg_protocol_runtime as runtime, gg_protocol_setup as setup
from backend import portable_wallet_vault as vault
from backend.test_artifact_budget import ArtifactBudget
from tests import test_protocol_operator_setup as operators


class ProtocolHostTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-host-pairing-')
        self.addCleanup(temporary.cleanup)
        self.stack = ExitStack();self.addCleanup(self.stack.close)
        self.budget = self.stack.enter_context(ArtifactBudget(Path(temporary.name)))
        root = self.budget.path
        for module,directory in ((nodes,'owners'),(validators,'validators'),(accounts,'accounts'),(observers,'observers')):
            self.stack.enter_context(patch.object(module,'ROOT',root/directory))
        self.stack.enter_context(vault.session('PUBLIC disposable host pairing fixture password'))
        fixture = operators.ProtectedOperatorWorkflowTests()
        fixture.root = root;fixture.files = root/'public';fixture.files.mkdir()
        fixture.native_reviews = [];fixture.private_seeds = [];self.fixture = fixture
        self.stack.enter_context(patch.object(provisioning,'validate_pin_native',side_effect=fixture.native_review))
        self.stack.enter_context(patch.object(runtime.OwnedProtocolNode,'start',side_effect=AssertionError('native actor')))
        self.stack.enter_context(patch.object(runtime.LightProtocolNode,'start',side_effect=AssertionError('Light actor')))
        self.stack.enter_context(patch.object(runtime,'ProofTransportServer',side_effect=AssertionError('native relay actor')))
        self.bundle = fixture.ceremony();fixture.phone()
        self.card_path = fixture.path('phone-card.json')
        self.client_key = fixture.read('phone-card.json')['body']['node_key']
        self.controller = self.open_host()
        self.calls = [];self.fail_close = False
        self.original = self.controller.dispatch
        self.stack.enter_context(patch.object(self.controller,'dispatch',side_effect=self.lifecycle))

    def open_host(self):
        controller = runtime.ProtocolRuntime()
        def close():
            controller.node = None;controller._relay = None;controller._codec_server = None
            controller._codec_pending_relay = None;controller._codec_relay_attempt = None;controller._relay_session = None
            controller.close()
        self.addCleanup(close)
        controller.dispatch('protocol.owner_open',{'profile':'Owner0'})
        controller.dispatch('protocol.validator_open',{'profile':'Validator0'})
        profile = controller.validators['Validator0']
        node = object.__new__(runtime.OwnedProtocolNode)
        node.owner = controller.owner;node.profile = profile;node.anchor = deepcopy(self.bundle['pin'])
        node.role = 'VALIDATOR';node.node_key = profile.native_signers()[1].pubkey().hex()
        node._lease = object();node._native_resource_attempt = object();node._node = {'process':object()}
        node.settings = {'PUBLIC_TEST_ONLY':'NO_NATIVE_LISTENER'}
        invite = profile.public_invite()['body']
        node.member = {'host':invite['host'],'p2p_port':invite['p2p_port']}
        node.process_ready = Mock(return_value=True);node.check_broadcast_ready = Mock(return_value=True)
        node.certified_live_state = Mock(side_effect=lambda:{
            'signed_header':{'header':{'time':datetime.now(timezone.utc).isoformat()}}})
        controller.node = node
        controller._operator_start_record = {'node':node,'config':{'PUBLIC_TEST_ONLY':True},'operator_bundle':deepcopy(self.bundle)}
        return controller

    def lifecycle(self,command,args):
        if command == 'protocol.relay_stop':
            self.calls.append(('STOP',None))
            if self.fail_close: raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
            self.controller._relay = None;self.controller._codec_server = None
            self.controller._codec_pending_relay = None;self.controller._codec_relay_attempt = None
            self.controller._relay_session = None;self.controller._relay_policy = None
            return {'state':'TEST_RELAY_STOPPED'}
        if command == 'protocol.relay_start':
            allowed = host.merge_allowed(self.controller,self.controller.node,args['allowed_peer_keys'])
            self.calls.append(('START',deepcopy(args)))
            relay = SimpleNamespace(_queue=queue.Queue(),alive=lambda:True)
            self.controller._relay = relay;self.controller._codec_server = object();self.controller._relay_session = object()
            self.controller._codec_relay_attempt = SimpleNamespace(relay=relay,constructing=False,cancelled=False)
            policy = {k:args.get(k,False if k in ('accept_accounts','accept_operations') else 0 if k == 'producer_slot' else None)
                for k in host.POLICY}
            if 'auto_forward' in args:policy['auto_forward'] = args['auto_forward']
            self.controller._relay_policy = deepcopy(policy)
            self.controller._relay_config = {'host':args['host'],'port':args['port'],
                'base_allowed':deepcopy(args['allowed_peer_keys']),**policy}
            self.controller._host_relay_unavailable = ''
            self.assertTrue(allowed)
            return {'state':'TEST_RELAY_STARTED'}
        return self.original(command,args)

    def review(self,**args):
        return self.controller.dispatch('protocol.host_pair_review',{'client_card_path':self.card_path,**args})

    def confirm(self,review):
        return self.controller.dispatch('protocol.host_pair_confirm',{'review_id':review['review_id']})

    def record(self):
        return host._read(self.controller.node,self.controller.owner)

    def test_invitation_precedes_client_admission_and_pins_the_lan_route_for_pairing(self):
        value = self.controller.dispatch('protocol.host_invite_export',{'host':'192.168.1.20','port':51831})
        self.assertEqual(value['state'],'INVITATION_EXPORTED');self.assertFalse(value['listener_started'])
        self.assertFalse(value['local_route_only']);self.assertEqual(self.calls,[])
        self.assertEqual(setup.read_public(value['bootstrap_path']),self.bundle)
        route = setup._endpoint_document(setup.read_public(value['endpoint_path']),self.bundle)
        self.assertEqual((route['host'],route['port']),('192.168.1.20',51831))
        view = self.controller.dispatch('protocol.host_clients',{})
        self.assertEqual(view['clients'],[]);self.assertFalse(view['relay_ready'])
        review = self.review()
        self.assertEqual((review['server_host'],review['server_port']),('192.168.1.20',51831))
        self.assertFalse(review['payments_allowed']);self.assertTrue(review['wallet_creation_allowed'])
        self.assertEqual(self.confirm(review)['state'],'PAIRED')
        self.assertEqual(self.calls[-1][1]['host'],'192.168.1.20')
        self.controller.dispatch('protocol.relay_stop',{})
        self.controller.dispatch('protocol.host_invite_export',{'host':'127.0.0.1','port':51831})
        self.assertFalse(self.controller.dispatch('protocol.host_clients',{})['resume_available'])
        with self.assertRaisesRegex(ValueError,'HOST_ROUTE_CONFIRMATION_REQUIRED'):
            self.controller.dispatch('protocol.host_resume',{})
        self.assertEqual([call[0] for call in self.calls],['START','STOP'])

    def test_proof_only_pairing_reuses_the_signed_client_without_operation_ingress(self):
        self.controller.dispatch('protocol.host_invite_export',{'host':'127.0.0.1','port':51831})
        review = self.review(proof_only=True)
        self.assertFalse(review['wallet_creation_allowed'])
        self.assertFalse(review['payments_allowed'])
        self.assertEqual(self.calls,[])
        self.assertTrue(self.confirm(review)['relay_ready'])
        command, arguments = self.calls[0]
        self.assertEqual((command,arguments['host'],arguments['port']),('START','127.0.0.1',51831))
        self.assertFalse(arguments['accept_operations'])
        self.assertFalse(arguments['accept_accounts'])
        self.assertIsNone(arguments['pool'])
        self.assertEqual(host.merge_allowed(self.controller,self.controller.node,[]),[self.client_key])
        self.assertIsNone(self.controller.producer)
        self.assertFalse(self.controller.accounts)

    def test_proof_only_review_cannot_change_an_existing_relay_policy(self):
        self.assertTrue(self.confirm(self.review())['relay_ready'])
        original = self.record()
        for listening in (True,False):
            if not listening:
                self.controller.dispatch('protocol.relay_stop',{})
                self.controller._relay_config = None
            calls = list(self.calls)
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_HOST_PROOF_ONLY_CONFLICT'):
                self.review(proof_only=True)
            self.assertEqual(self.calls,calls)
            self.assertEqual(self.record(),original)

    def certify_queue_producer(self,slot):
        node = self.controller.node
        keys = node.owner.descriptor()['public_keys']
        record = {'invite':{'body':{'owner_peer_key':keys[0],'node_key':node.node_key}}}
        node.selected_verification = Mock(return_value=({}, {'financial_registry_exists':True,
            'financial_registry_value':b64encode(nodes.pack(record)).decode('ascii')}))
        return keys[slot+1]

    def test_deferred_queue_pairing_is_read_only_until_confirmation(self):
        key = self.certify_queue_producer(1)
        value = self.review(payment_queue_slot=1)
        self.assertTrue(value['deferred_payment_queue']);self.assertEqual(value['producer_slot'],1)
        self.assertTrue(value['payments_allowed']);self.assertFalse(value['wallet_creation_allowed'])
        self.assertEqual(self.calls,[]);self.assertIsNone(self.record());self.assertIsNone(self.controller.producer)

        producer = Mock()
        producer.payment_admission_status.return_value = {'ready':True}
        dispatch = self.original
        def open_producer(command,args):
            if command == 'protocol.producer_open':
                self.calls.append(('OPEN',None));self.controller.producer = producer
                return {'state':'PROTECTED_PRODUCER_OPEN'}
            return dispatch(command,args)
        with patch.object(self,'original',side_effect=open_producer):
            result = self.confirm(value)
        self.assertEqual(result['state'],'PAIRED');self.assertTrue(result['relay_ready'])
        self.assertEqual([call[0] for call in self.calls],['OPEN','START'])
        producer.payment_admission_status.assert_called_once_with(key)
        self.controller.node.selected_verification.assert_called_with('registry',{'namespace':'producers','key':key})
        relay = self.record()['body']['relay']
        self.assertTrue(relay['accept_accounts']);self.assertFalse(relay['accept_operations'])
        self.assertFalse(relay['auto_forward']);self.assertEqual(relay['producer_slot'],1)
        self.assertIsNone(relay['pool']);self.assertIsNone(relay['share_target'])
        self.assertEqual(host.merge_allowed(self.controller,self.controller.node,[]),[self.client_key])
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'):self.confirm(value)

    def test_deferred_queue_confirms_against_current_certified_producer(self):
        self.certify_queue_producer(0)
        value = self.review(payment_queue_slot=0)
        self.controller.node.selected_verification.return_value = ({},{'financial_registry_exists':False})
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_PRODUCER_NOT_REGISTERED'):self.confirm(value)
        self.assertEqual(self.calls,[]);self.assertIsNone(self.record());self.assertIsNone(self.controller.producer)

    def test_saved_deferred_queue_restores_producer_before_opening_relay(self):
        self.certify_queue_producer(1)
        producer=Mock()
        producer.payment_admission_status.return_value={'ready':True}
        dispatch=self.original
        def open_producer(command,args):
            if command=='protocol.producer_open':
                self.calls.append(('OPEN',None))
                self.controller.producer=producer
                return {'state':'PROTECTED_PRODUCER_OPEN'}
            return dispatch(command,args)
        with patch.object(self,'original',side_effect=open_producer):
            self.assertTrue(self.confirm(self.review(payment_queue_slot=1))['relay_ready'])
            prior=self.record()
            self.lifecycle('protocol.relay_stop',{})
            self.controller.producer=None
            self.calls.clear()
            self.assertTrue(self.controller.dispatch('protocol.host_clients',{})['resume_available'])
            with patch.object(host,'_persist',side_effect=AssertionError('rewrote saved pairing')), \
                    patch.object(host,'_share',side_effect=AssertionError('exported new routes')):
                self.assertEqual(self.controller.dispatch('protocol.host_resume',{})['state'],'HOST_RELAY_RESUMED')
                self.assertTrue(self.controller.dispatch('protocol.host_resume',{})['relay_ready'])
        self.assertEqual([call[0] for call in self.calls],['OPEN','START'])
        self.assertEqual(self.record(),prior)
        self.assertFalse(self.calls[-1][1]['auto_forward'])
        producer.payment_admission_status.assert_called_once()

    def test_resume_refuses_a_saved_policy_that_would_forward_the_inbox(self):
        node,owner=self.controller.node,self.controller.owner
        self.assertTrue(self.confirm(self.review())['relay_ready'])
        self.controller.dispatch('protocol.relay_stop',{})
        prior=self.record()
        policy={**prior['body']['relay'],'accept_accounts':True}
        host._persist(node,owner,prior,self.bundle,policy,prior['body']['approved'],[])
        self.assertFalse(self.controller.dispatch('protocol.host_clients',{})['resume_available'])
        with self.assertRaisesRegex(ValueError,'HOST_RESUME_MANUAL_QUEUE_REQUIRED'):
            self.controller.dispatch('protocol.host_resume',{})
        self.assertEqual([call[0] for call in self.calls],['START','STOP'])

    def test_deferred_queue_cannot_change_another_client_policy_or_active_route(self):
        for named in ({'payment_queue_slot':True},{'payment_queue_slot':1,'proof_only':True}):
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_HOST_POLICY'):self.review(**named)
        self.assertTrue(self.confirm(self.review(proof_only=True,host='127.0.0.1'))['relay_ready'])
        saved = self.record()
        calls = list(self.calls)
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_HOST_PAYMENT_QUEUE_CONFLICT'):
            self.review(payment_queue_slot=1,port=51831)
        self.assertEqual(self.record(),saved);self.assertEqual(self.calls,calls)
        other_key = self.controller.owner.descriptor()['public_keys'][1]
        saved['body']['relay']['base_allowed'] = [other_key]
        self.controller._relay_config['base_allowed'] = [other_key]
        with patch.object(host,'_read',return_value=saved):
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_HOST_PAYMENT_QUEUE_CONFLICT'):
                self.review(payment_queue_slot=1)
        self.assertEqual(self.calls,calls);self.assertIsNone(self.controller.producer)

    def test_pair_once_persists_and_cold_reopens_without_economic_effects(self):
        review = self.review();result = self.confirm(review)
        self.assertEqual(result['state'],'PAIRED');self.assertTrue(result['relay_ready'])
        self.assertEqual([c[0] for c in self.calls],['START'])
        config = self.controller._relay_config
        self.assertEqual(config['base_allowed'],[]);self.assertTrue(config['accept_operations'])
        self.assertFalse(config['accept_accounts']);self.assertIsNone(config['pool'])
        self.assertIsNone(self.controller.producer);self.assertFalse(self.controller.accounts)
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)
        self.controller.node = None;self.controller._relay = None;self.controller._codec_server = None
        self.controller._codec_relay_attempt = None;self.controller._relay_session = None;self.controller.close()
        cold = self.open_host()
        host.validate_stored_profile(cold.owner)
        view = host.clients(cold)
        self.assertEqual(view['clients'],[{'id':self.client_key,'label':'Public phone light client','role':'LIGHT'}])
        self.assertFalse(view['relay_ready']);self.assertFalse(cold.accounts);self.assertIsNone(cold.producer)
        self.assertEqual(host.merge_allowed(cold,cold.node,[]),[self.client_key])
        self.budget.check_budget()

    def test_removal_durable_deny_overrides_old_manual_allowlist_and_replayed_public_file(self):
        self.lifecycle('protocol.relay_start',{'host':'127.0.0.1','port':51830,'allowed_peer_keys':[self.client_key],
            'accept_operations':False,'accept_accounts':False})
        self.confirm(self.review())
        cache = host._directory(self.controller.node,self.controller.owner)/'host.json'
        old_cache = cache.read_bytes()
        review = self.controller.dispatch('protocol.host_remove_review',{'client_id':self.client_key})
        result = self.confirm(review)
        self.assertEqual(result['state'],'REMOVED');self.assertFalse(result['relay_ready'])
        self.assertEqual(self.record()['body']['denied'],[self.client_key])
        cache.write_bytes(old_cache)  # A valid older signature is only a cache.
        with self.assertRaisesRegex(ValueError,'HOST_NO_CLIENTS'):
            host.merge_allowed(self.controller,self.controller.node,[self.client_key])
        self.assertFalse(self.controller.dispatch('protocol.host_clients',{})['clients'])
        with self.assertRaisesRegex(ValueError,'HOST_NO_CLIENTS'):
            self.controller.dispatch('protocol.host_resume',{})
        before = len(self.calls)
        result = self.confirm(self.review())
        self.assertEqual(result['state'],'PAIRED');self.assertEqual(self.record()['body']['denied'],[])
        self.assertEqual(len(self.calls),before+1)
        self.assertFalse(self.controller._relay_config['accept_operations'])
        self.assertFalse(self.controller._relay_config['accept_accounts'])

    def test_changed_file_epoch_settings_generation_and_expiry_consume_review_without_admission(self):
        source = Path(self.card_path);original = source.read_bytes()
        review = self.review()
        # Change the actual canonical document, not only its whitespace.
        card = setup.read_public(str(source));card['body']['label_utf8'] = 'Q2hhbmdlZA=='
        source.write_bytes(nodes.pack(card))
        with self.assertRaisesRegex(ValueError,'HOST_SOURCE_CHANGED'): self.confirm(review)
        source.write_bytes(original)
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)
        review = self.review();self.controller.node._node = {'process':object()}
        with self.assertRaisesRegex(ValueError,'HOST_SOURCE_CHANGED'): self.confirm(review)
        review = self.review();self.controller.node.settings['changed'] = True
        with self.assertRaisesRegex(ValueError,'HOST_SOURCE_CHANGED'): self.confirm(review)
        review = self.review()
        self.controller.dispatch('protocol.host_invite_export',{'host':'127.0.0.2'})
        with self.assertRaisesRegex(ValueError,'HOST_SOURCE_CHANGED'): self.confirm(review)
        review = self.review()
        self.controller._host_reviews[review['review_id']]['created'] -= 121
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.record()['body']['approved'],[])

    def test_busy_work_or_queued_handler_refuses_hot_restart_before_persistence(self):
        self.confirm(self.review());record = deepcopy(self.record())
        self.controller._relay._queue.put('PUBLIC pending request')
        with self.assertRaisesRegex(ValueError,'HOST_BUSY'): self.review()
        self.controller._relay._queue.get_nowait();self.controller._relay._queue.task_done()
        review = self.review();self.controller._uploads['PUBLIC queued upload'] = {}
        with self.assertRaisesRegex(ValueError,'HOST_BUSY'): self.confirm(review)
        self.controller._uploads.clear()
        self.assertEqual(self.record(),record)
        self.assertEqual([c[0] for c in self.calls],['START'])

    def test_uncertain_close_keeps_saved_revocation_and_never_opens_another_relay(self):
        self.confirm(self.review())
        review = self.controller.dispatch('protocol.host_remove_review',{'client_id':self.client_key})
        self.fail_close = True
        result = self.confirm(review)
        self.assertEqual(result['state'],'PAIRING_RELAY_UNAVAILABLE');self.assertFalse(result['relay_ready'])
        self.assertEqual(result['requested_state'],'REMOVED')
        self.assertEqual(result['relay_unavailable'],'GG_PROTOCOL_RELAY_STOP_PENDING')
        self.assertEqual([c[0] for c in self.calls],['START','STOP'])
        self.assertEqual(self.record()['body']['denied'],[self.client_key])
        self.assertFalse(self.controller.dispatch('protocol.host_clients',{})['relay_ready'])
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)

    def test_cross_genesis_replica_cards_and_replica_host_are_refused(self):
        source = Path(self.card_path);card = setup.read_public(str(source))
        card['body']['genesis_hash'] = '0'*64;source.write_bytes(nodes.pack(card))
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CLIENT_CARD'): self.review()
        self.fixture.step('protocol.client_export',owner_profile='PhoneOwner',profile='PhoneClient',role='REPLICA',
            path=self.fixture.path('replica-card.json'))
        with self.assertRaisesRegex(ValueError,'HOST_LIGHT_REQUIRED'):
            self.review(client_card_path=self.fixture.path('replica-card.json'))
        self.controller.node.role = 'REPLICA'
        with self.assertRaisesRegex(ValueError,'HOST_FULL_NODE_REQUIRED'):
            self.controller.dispatch('protocol.host_clients',{})
        self.controller.node.role = 'VALIDATOR'
        self.assertIsNone(self.record());self.assertEqual(self.calls,[])

    def test_export_failure_keeps_protected_authorization_but_does_not_start_or_retry(self):
        review = self.review()
        with patch.object(host,'_share',side_effect=OSError('disposable public export failure')):
            result = self.confirm(review)
        self.assertEqual(result['state'],'PAIRING_RELAY_UNAVAILABLE');self.assertTrue(result['configuration_saved'])
        self.assertEqual(result['requested_state'],'PAIRED')
        self.assertFalse(result['relay_ready']);self.assertTrue(result['relay_unavailable'])
        self.assertEqual(self.record()['body']['approved'][0]['body']['node_key'],self.client_key)
        self.assertEqual(self.calls,[])
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)

    def test_public_cache_without_protected_metadata_never_grants_admission_and_cold_validation_checks_signature(self):
        self.controller.dispatch('protocol.host_invite_export',{})
        record = deepcopy(self.record());cache = host._directory(self.controller.node,self.controller.owner)/'host.json'
        self.assertTrue(cache.exists())
        # Dispose only this test's sealed metadata through its actual journal.
        def remove():
            self.controller.owner._meta.pop(host.META)
            self.controller.owner._db.execute('DELETE FROM metadata WHERE name=?',(host.META,))
        self.controller.owner._write(remove)
        self.assertIsNone(self.record())
        with self.assertRaisesRegex(ValueError,'HOST_NO_CLIENTS'):
            host.merge_allowed(self.controller,self.controller.node,[])
        record['body']['generation'] += 1  # The old signature cannot cover it.
        state = {'schema':host.STORE_SCHEMA,'records':{host._identity(self.controller.node,self.controller.owner):record}}
        def corrupt():
            self.controller.owner._meta[host.META] = state;self.controller.owner._put(host.META,state)
        self.controller.owner._write(corrupt)
        with self.assertRaises(ValueError): host.validate_stored_profile(self.controller.owner)

    def test_stale_sdk_does_not_block_local_listing_or_durable_revocation(self):
        self.lifecycle('protocol.relay_start',{'host':'127.0.0.1','port':51830,'allowed_peer_keys':[self.client_key],
            'accept_operations':False,'accept_accounts':False})
        self.controller.node.check_broadcast_ready.side_effect = ValueError('GG_PROTOCOL_NODE_CATCHING_UP')
        self.controller.node.certified_live_state.side_effect = AssertionError('revocation asked for network proof')
        self.controller._uploads['PUBLIC busy client']={'updated':time.monotonic()}
        self.controller._relay._queue.put('PUBLIC busy request')
        view = self.controller.dispatch('protocol.host_clients',{})
        self.assertEqual(view['clients'][0]['role'],'EXISTING')
        review = self.controller.dispatch('protocol.host_remove_review',{'client_id':self.client_key})
        self.assertEqual(review['role'],'EXISTING')
        result = self.confirm(review)
        self.assertEqual(result['state'],'REMOVED');self.assertFalse(result['relay_ready'])
        self.assertEqual(self.record()['body']['denied'],[self.client_key])
        self.controller._uploads.clear()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_NODE_CATCHING_UP'): self.review()

    def test_uncertain_protected_commit_stops_old_relay_and_never_starts_or_reuses_review(self):
        self.confirm(self.review())
        review = self.controller.dispatch('protocol.host_remove_review',{'client_id':self.client_key})
        original = self.controller.owner._write
        def uncertain(operation):
            original(operation)
            raise ValueError('GG_NODE_STORE_WRITE_FAILED')
        with patch.object(self.controller.owner,'_write',side_effect=uncertain):
            with self.assertRaisesRegex(ValueError,'GG_NODE_STORE_WRITE_FAILED'): self.confirm(review)
        self.assertEqual(self.record()['body']['denied'],[self.client_key])
        self.assertEqual([c[0] for c in self.calls],['START','STOP'])
        self.assertFalse(self.controller.dispatch('protocol.host_clients',{})['relay_ready'])
        with self.assertRaisesRegex(ValueError,'HOST_REVIEW_REQUIRED'): self.confirm(review)


if __name__ == '__main__':
    unittest.main()
