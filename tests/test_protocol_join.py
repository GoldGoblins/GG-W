"""Disposable real signed onboarding; no live nodes, wallet or genesis creation."""
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import gg_protocol_join as join,gg_protocol_connections as connections
from backend import gg_protocol_runtime as runtime,gg_protocol_setup as setup
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget
from tests import test_protocol_operator_setup as operators


class DeviceJoinTests(unittest.TestCase):
    def setUp(self):
        fixture=operators.ProtectedOperatorWorkflowTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        self.fixture=fixture
        budget=ArtifactBudget(fixture.root);budget.__enter__();self.addCleanup(budget.__exit__,None,None,None)
        fixture.ceremony();fixture.phone()
        self.controller=runtime.ProtocolRuntime();self.addCleanup(self.controller.close)
        self.args={'bootstrap_path':fixture.path('bootstrap.json'),
            'endpoint_path':fixture.path('relay-endpoint.json'),'label':'Min telefon'}

    def review(self):return self.controller.dispatch('protocol.join_review',self.args)

    def confirm(self,review):return self.controller.dispatch('protocol.join_confirm',{'review_id':review['review_id']})

    def test_fresh_device_gets_signed_client_and_idle_saved_connection_without_wallet_or_node(self):
        review=self.review()
        self.assertIsNone(self.controller.owner);self.assertEqual(self.controller.accounts,{})
        self.assertEqual(connections.choices()['connections'],[])
        result=self.confirm(review)
        self.assertEqual(result['state'],'PREPARED');self.assertTrue(result['host_acceptance_required'])
        self.assertFalse(result['wallet_created']);self.assertFalse(result['node_started'])
        self.assertIsNone(self.controller.node);self.assertIsNone(self.controller.producer)
        self.assertEqual(self.controller.accounts,{})
        card=setup.read_public(result['client_card_path']);pin=self.fixture.read('bootstrap.json')['pin']
        verified=setup._client_document(card,pin);self.assertEqual(verified['role'],'LIGHT')
        entry=connections.read_catalog()['connections'][0]
        self.assertEqual(entry['id'],result['connection']);self.assertEqual(entry['account_profiles'],[])
        self.assertEqual(entry['bootstrap']['pin'],pin);self.assertEqual(entry['base_role'],'LIGHT')
        plan=setup.read_public(str(Path(result['client_card_path']).parent/'start/run.json'))
        self.assertFalse(plan['producer']);self.assertIsNone(plan['mining']);self.assertEqual(plan['account_submissions'],[])
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review)
        self.assertEqual(len(connections.read_catalog()['connections']),1)

    def test_cold_reopening_retains_same_local_device_identity_and_saved_public_card(self):
        result=self.confirm(self.review());entry=connections.read_catalog()['connections'][0]
        card=setup.read_public(result['client_card_path']);self.controller.close()
        cold=runtime.ProtocolRuntime();self.addCleanup(cold.close)
        cold.dispatch('protocol.owner_open',{'profile':entry['owner_profile']})
        cold.dispatch('protocol.replica_open',{'profile':entry['native_profile']})
        self.assertEqual(cold.owner.descriptor()['public_keys'][0],card['body']['owner_peer_key'])
        self.assertEqual(cold.replicas[entry['native_profile']].native_node_signer().pubkey().hex(),card['body']['node_key'])
        self.assertEqual(connections.read_catalog()['connections'][0],entry)

    def test_source_change_consumes_review_before_creating_any_identity(self):
        review=self.review();path=Path(self.args['endpoint_path']);original=path.read_bytes()
        card=setup.read_public(str(path));card['signature']='0'*128;path.write_bytes(pack(card))
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):self.confirm(review)
        self.assertIsNone(self.controller.owner);self.assertFalse((connections.root()/'devices').exists())
        path.write_bytes(original)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review)

    def test_cancel_expiry_or_changed_connection_never_creates_identity(self):
        review=self.review();self.controller.dispatch('protocol.join_cancel',{'review_id':review['review_id']})
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review)
        review=self.review()
        with patch.object(join.time,'monotonic',return_value=join.time.monotonic()+121):
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review)
        review=self.review();self.controller._connection_generation=1
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):self.confirm(review)
        self.assertIsNone(self.controller.owner)

    def test_partial_failure_retains_protected_identity_and_public_setup_record(self):
        review=self.review()
        with patch.object(connections,'remember',side_effect=OSError('disposable save failure')):
            with self.assertRaises(OSError):self.confirm(review)
        owner=self.controller.owner;key=owner.descriptor()['public_keys'][0]
        directories=list((connections.root()/'devices').iterdir());self.assertEqual(len(directories),1)
        status=setup.read_public(str(directories[0]/'status.json'));self.assertEqual(status['state'],'INCOMPLETE')
        card=setup.read_public(str(directories[0]/'client-card.json'));self.assertEqual(card['body']['owner_peer_key'],key)
        self.controller.close();cold=runtime.ProtocolRuntime();self.addCleanup(cold.close)
        cold.dispatch('protocol.owner_open',{'profile':status['owner_profile']})
        self.assertEqual(cold.owner.descriptor()['public_keys'][0],key)
        self.assertEqual(connections.choices()['connections'],[])


if __name__=='__main__':unittest.main()
