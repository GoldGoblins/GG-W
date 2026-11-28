"""Real protected relay identities; SDK registry and transport are explicit seams.

No native node, listener, canonical profile or economic operation is started.
"""
import base64
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_endpoint as endpoints,gg_protocol_host as host
from backend import gg_financial_protocol as protocol,gg_observer_profile as observers,gg_node_store as owners
from backend import gg_protocol_setup as setup
from backend.gg_node_store import pack
from tests import test_protocol_host as host_fixtures


class RegisteredEndpointAcceptanceTests(unittest.TestCase):
    def setUp(self):
        fixture=host_fixtures.ProtocolHostTests();fixture.setUp();self.fixture=fixture
        self.addCleanup(lambda:self.assertTrue(fixture.doCleanups(),'protected fixture cleanup failed'))
        self.controller=fixture.controller;self.node=self.controller.node;self.pin=fixture.bundle['pin']
        profile=observers.ObserverProfile.create_for_protocol('RegisteredReplica',self.controller.owner,self.pin,label='Registered full node')
        self.controller.replicas[profile.name]=profile
        self.node.profile=profile;self.node.role='REPLICA';self.node.node_key=profile.native_node_signer().pubkey().hex()
        self.node.binary=Path('EXPLICIT_OFFLINE_SDK_SEAM');self.node._stamp=None
        self.node.selected_proof=Mock(return_value={'PUBLIC_REGISTRY_CERTIFICATE_SEAM':True})
        self.producer=self.controller.owner.descriptor()['public_keys'][1]
        self.owner_key=self.controller.owner.descriptor()['public_keys'][0]
        self.record={'invite':{'body':{'producer_key':self.producer,'node_key':self.node.node_key,'owner_peer_key':self.owner_key}}}
        def verify(packet,pin,**args):
            self.assertEqual(pin,self.pin)
            present=args['registry']['key']==self.producer
            return {'financial_registry_exists':present,
                'financial_registry_value':base64.b64encode(pack(self.record)).decode() if present else None}
        self.verifier=patch.object(protocol,'verify_selected',side_effect=verify)
        self.verifier.start();self.addCleanup(self.verifier.stop)

    def invite(self):
        return self.controller.dispatch('protocol.host_invite_export',{'host':'127.0.0.1','port':51831})

    def test_registered_full_node_export_binds_real_owner_and_transport_signatures(self):
        result=self.invite();card=setup.read_public(result['endpoint_path'])
        self.assertEqual(card['body']['schema'],endpoints.SCHEMA)
        route=setup._endpoint_document(card,self.fixture.bundle)
        self.assertEqual(route,{'host':'127.0.0.1','port':51831,'server_key':self.node.node_key})
        self.assertFalse(result['listener_started']);self.assertTrue(result['no_consensus_authority'])
        self.assertEqual(self.fixture.calls,[])
        self.assertEqual(host._read(self.node,self.controller.owner)['body']['schema'],host.REGISTERED_SCHEMA)

    def test_tampered_address_signature_and_wrong_registered_owner_are_rejected(self):
        card=setup.read_public(self.invite()['endpoint_path'])
        changed=deepcopy(card);changed['body']['endpoint']['port']+=1
        with self.assertRaises(ValueError):endpoints.validate(changed,self.pin)
        changed=deepcopy(card);changed['node_signature']='0'*128
        with self.assertRaises(ValueError):endpoints.validate(changed,self.pin)
        self.record['invite']['body']['owner_peer_key']='0'*64
        with self.assertRaisesRegex(ValueError,'REGISTERED_IDENTITY'):endpoints.validate(card,self.pin)

    def test_saved_provider_proof_allows_revocation_without_fresh_network_or_queue_veto(self):
        self.invite()
        review=self.fixture.review();self.assertEqual(self.fixture.confirm(review)['state'],'PAIRED')
        self.node.selected_proof.reset_mock()
        self.node.selected_proof.side_effect=ValueError('GG_PUBLIC_FIXTURE_NETWORK_UNAVAILABLE')
        self.node.check_broadcast_ready.side_effect=ValueError('GG_PUBLIC_FIXTURE_NETWORK_UNAVAILABLE')
        self.controller._uploads['public-fixture-busy']={}
        removal=self.controller.dispatch('protocol.host_remove_review',{'client_id':self.fixture.client_key})
        result=self.controller.dispatch('protocol.host_pair_confirm',{'review_id':removal['review_id']})
        self.assertEqual(result['state'],'REMOVED');self.assertTrue(result['configuration_saved'])
        record=host._read(self.node,self.controller.owner)['body']
        self.assertEqual(record['approved'],[]);self.assertIn(self.fixture.client_key,record['denied'])
        self.assertIsNone(self.controller._relay);self.node.selected_proof.assert_not_called()
        self.controller._uploads.clear()

    def test_sealed_provider_metadata_survives_real_owner_cold_reopen(self):
        self.invite();original=deepcopy(self.controller.owner._meta[host.META])
        self.controller.owner.close()
        cold=owners.NodeProfile.open('Owner0');self.addCleanup(cold.close)
        self.assertEqual(cold._meta[host.META],original)
        host.validate_stored_profile(cold)


if __name__=='__main__':unittest.main()
