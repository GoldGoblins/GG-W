"""Real pool signatures/protected books; explicit SDK lookup seams, no actors.

Fixture proofs are policy inputs only. certified_state, selected_proof and the
account/registry SDK verifiers are explicit seams; signed-header clock policy
is real. These cases do not assert live network, SDK cryptography, financial
execution, or trustless enforcement of pool terms.
"""
import base64
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_protocol_pool_offer as offers, gg_protocol_runtime as runtime
from backend import gg_financial_account as accounts, gg_financial_dag as financial
from backend import gg_financial_protocol as protocol, portable_wallet_vault as portable
from backend.gg_financial_pool import PoolBook
from backend.gg_node_store import pack
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_protocol_node import OwnedProtocolNode
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


class PoolOfferTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-pool-offer-')))
        self.budget = self.stack.enter_context(ArtifactBudget(root))
        self.stack.enter_context(patch.object(accounts, 'ROOT', self.budget.path / 'accounts'))
        self.stack.enter_context(portable.session('PUBLIC disposable pool offer account fixture'))
        self.pin = public_protocol_pin()
        self.owner, self.server_key, self.producer = [public_key(n).pubkey().hex() for n in (300, 301, 302)]
        self.account = accounts.AccountProfile.create('Selected', label='Disposable selected account')
        self.addCleanup(self.account.close)
        self.account.bind(self.pin)
        self.book = PoolBook.create(self.budget.path / 'pool', public_key(300), self.pin,
            public_key(303).pubkey().hex(), public_key(401).pubkey().hex(), 1000)
        self.addCleanup(self.book.close)
        self.now_ns = 1_700_000_000_000_000_000
        self.stack.enter_context(patch.object(offers.time, 'time_ns', return_value=self.now_ns))
        self.packet = {'state': {'height': 10, 'protocol': {'time_ns': str(self.now_ns)}},
                       'signed_header': {'header': {'time': '2023-11-14T22:13:20Z'}}}
        self.record = {'invite': deepcopy(self.pin['genesis']['protocol']['initial_producers'][0])}
        self.registry = self.stack.enter_context(patch.object(protocol, 'verify_selected', side_effect=self.registry_lookup))
        self.membership = self.stack.enter_context(patch.object(financial, 'verify_account', return_value={'financial_account_exists': True}))
        self.offer = offers.issue(self.book, 'Pool', self.producer, self.server_key)
        self.light = LightProtocolNode.__new__(LightProtocolNode)
        self.light.anchor = self.pin; self.light.binary = Path('EXPLICIT-SDK-POLICY-SEAM'); self.light._stamp = None
        self.light.endpoint = {'server_key': self.server_key}; self.light.role = 'LIGHT'
        self.light.process_ready = lambda: True
        self.light.certified_state = lambda: deepcopy(self.packet)
        self.light.selected_proof = Mock(side_effect=lambda *args, **kwargs: deepcopy(self.packet))
        self.light._call = Mock(return_value={'offer': self.offer, 'certificate': deepcopy(self.packet)})
        self.controller = runtime.ProtocolRuntime(); self.controller.node = self.light
        self.controller.accounts = {'Selected': self.account}

    def registry_lookup(self, packet, anchor, **options):
        self.assertEqual(anchor, self.pin)
        self.assertEqual(options['registry'], {'namespace': 'producers', 'key': self.producer})
        return {'financial_registry_exists': True, 'financial_registry_value': base64.b64encode(pack(self.record)).decode()}

    def host(self):
        node = OwnedProtocolNode.__new__(OwnedProtocolNode)
        node.anchor = self.pin; node.node_key = self.server_key
        node.selected_proof = Mock(return_value=deepcopy(self.packet))
        node.process_ready = lambda: True
        host = runtime.ProtocolRuntime(); host.node = node
        host.owner = SimpleNamespace(descriptor=lambda: {'public_keys': [self.owner, self.producer]})
        host.producer = SimpleNamespace(reconcile=Mock(side_effect=AssertionError('read must not reconcile')),
            produce=Mock(side_effect=AssertionError('read must not produce')))
        host._relay_policy = {'pool': 'Pool', 'producer_slot': 0}; host.pools = {'Pool': self.book}
        host._relay_session = object()
        return host, node

    def test_relay_info_is_stable_read_only_and_signed_by_registry_owner(self):
        from backend.gg_external_payment_relay import OwnedLightProofRelay
        relay = OwnedLightProofRelay.__new__(OwnedLightProofRelay)
        relay._validate_request({'method': 'pool_info'})
        for request in ({'method': 'pool_info', 'create': True}, {'method': 'pool_job'}, {'method': 'pool_share'}):
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_LIGHT_PROOF_READ_REQUIRED'):
                relay._validate_request(request)
        host, node = self.host(); head = deepcopy(self.book._head); changes = self.book._db.total_changes
        with patch.object(self.book, 'register_job', side_effect=AssertionError('read must not register')):
            first = host._relay_request(node, public_key(400).pubkey().hex(), {'method': 'pool_info'}, host._relay_session)
            second = host._relay_request(node, public_key(400).pubkey().hex(), {'method': 'pool_info'}, host._relay_session)
        self.assertEqual(first, second)
        self.assertEqual(offers.verify(first['offer'], first['certificate'], self.light)['pool_name'], 'Pool')
        self.assertEqual(self.book._head, head); self.assertEqual(self.book._db.total_changes, changes)
        host.producer.reconcile.assert_not_called(); host.producer.produce.assert_not_called()
        self.budget.check_budget()

    def test_offer_signature_and_assignment_binding_reject_tampering_and_domain_reuse(self):
        changed = deepcopy(self.offer); changed['body']['config']['commission_bps'] = 1001
        with self.assertRaises(ValueError): offers.verify(changed, self.packet, self.light)
        binding = offers.bind(self.book, 'a' * 64, self.offer)
        offers.verify_binding(binding, 'a' * 64, self.offer)
        with self.assertRaises(ValueError): offers.verify_binding(binding, 'b' * 64, self.offer)
        changed = deepcopy(binding); changed['signature'] = self.offer['signature']
        with self.assertRaises(ValueError): offers.verify_binding(changed, 'a' * 64, self.offer)
        changed = deepcopy(self.offer); changed['signature'] = binding['signature']
        with self.assertRaises(ValueError): offers.verify(changed, self.packet, self.light)

    def test_offer_rejects_other_provider_network_invalid_commission_and_extra_fields(self):
        for field in ('node_key', 'owner_peer_key', 'producer_key', 'reward_account'):
            saved = deepcopy(self.record)
            self.record['invite']['body'][field] = public_key(800).pubkey().hex()
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'GG_POOL_PROVIDER_CREATOR_IDENTITY'):
                offers.verify(self.offer, self.packet, self.light)
            self.record = saved
        for field, value in (('genesis_hash', '0' * 64), ('commission_bps', -1), ('commission_bps', 10001), ('commission_bps', True)):
            changed = deepcopy(self.offer); changed['body']['config'][field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, 'GG_POOL_OFFER_CONFIG'):
                offers.verify(changed, self.packet, self.light)
        changed = deepcopy(self.offer); changed['body']['unexpected'] = 'ignored?'
        with self.assertRaisesRegex(ValueError, 'GG_POOL_OFFER_BODY'): offers.verify(changed, self.packet, self.light)

    def test_inspection_checks_exact_selected_existing_account_and_exposes_safe_summary(self):
        before = self.account._db.total_changes
        result = offers.inspect(self.controller, 'Selected')
        self.assertEqual(result['state'], 'POOL_INFO_VERIFIED')
        self.assertEqual(result['payout_address'], '0x' + self.account.public_address())
        self.assertEqual(result['offer_hash'], offers.offer_hash(self.offer))
        self.assertEqual(result['terms_enforcement'], 'SIGNED_OPERATOR_PROMISE')
        self.assertFalse(result['money_created_asserted']); self.assertFalse(result['payments_executed_asserted'])
        self.light._call.assert_called_once_with({'method': 'pool_info'})
        self.membership.assert_called_once_with(self.packet, self.pin, self.account.public_address(), binary=self.light.binary, stamp=None)
        self.assertEqual(self.account._db.total_changes, before)
        self.membership.return_value = {'financial_account_exists': False}; self.light._call.reset_mock()
        with self.assertRaisesRegex(ValueError, 'GG_POOL_ACCOUNT_ABSENT'): offers.inspect(self.controller, 'Selected')
        self.light._call.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_ACCOUNT_PROFILE_OPEN_REQUIRED'): offers.inspect(self.controller, 'Other')
        with patch.object(self.account, 'anchor', return_value={'genesis_hash': '0' * 64}):
            with self.assertRaisesRegex(ValueError, 'GG_ACCOUNT_NETWORK_ALREADY_BOUND'): offers.inspect(self.controller, 'Selected')

    def test_stale_inspection_and_expected_mismatch_never_start_worker_or_mutate_jobs(self):
        self.packet['signed_header']['header']['time'] = '2023-11-14T22:13:10Z'
        with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'): offers.inspect(self.controller, 'Selected')
        self.light._call.assert_not_called()
        self.packet['signed_header']['header']['time'] = '2023-11-14T22:13:20Z'
        self.light._call.return_value['certificate'] = deepcopy(self.packet)
        with patch.object(runtime.threading, 'Thread') as thread:
            with self.assertRaisesRegex(ValueError, 'GG_POOL_OFFER_CHANGED'):
                self.controller._dispatch('protocol.pool_work_start', {'account_profile': 'Selected', 'expected_pool': '0' * 64})
            thread.assert_not_called()
        host, node = self.host(); head = deepcopy(self.book._head)
        with patch.object(self.book, 'register_job') as register:
            with self.assertRaisesRegex(ValueError, 'GG_POOL_OFFER_CHANGED'):
                host._relay_request(node, public_key(400).pubkey().hex(), {'method': 'pool_job',
                    'payout_account': self.account.public_address(), 'expected_pool': '0' * 64}, host._relay_session)
            register.assert_not_called()
        host.producer.reconcile.assert_not_called(); host.producer.produce.assert_not_called()
        self.assertEqual(self.book._head, head)

    def test_current_verified_header_accepts_older_application_clock(self):
        self.packet['state']['protocol']['time_ns'] = str(self.now_ns - 60_000_000_000)
        self.light._call.return_value['certificate'] = deepcopy(self.packet)
        self.assertEqual(offers.inspect(self.controller, 'Selected')['state'], 'POOL_INFO_VERIFIED')
        self.membership.assert_called_once_with(self.packet, self.pin, self.account.public_address(),
                                               binary=self.light.binary, stamp=None)
        self.registry.assert_called_once_with(self.packet, self.pin,
            registry={'namespace': 'producers', 'key': self.producer}, binary=self.light.binary, stamp=None)
        self.light._call.assert_called_once_with({'method': 'pool_info'})

    def test_old_or_future_header_rejects_current_application_clock(self):
        for stamp in ('2023-11-14T22:13:14Z', '2023-11-14T22:13:26Z'):
            with self.subTest(stamp=stamp):
                self.packet['signed_header']['header']['time'] = stamp
                with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'):
                    offers.inspect(self.controller, 'Selected')
                self.light._call.assert_not_called()
                with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'):
                    offers.verify(self.offer, self.packet, self.light)

    def test_header_clock_limit_remains_five_seconds_in_both_directions(self):
        for stamp in ('2023-11-14T22:13:15Z', '2023-11-14T22:13:25Z'):
            with self.subTest(stamp=stamp):
                self.packet['signed_header']['header']['time'] = stamp
                self.assertEqual(offers.verify(self.offer, self.packet, self.light)['pool_name'], 'Pool')
        for stamp in ('2023-11-14T22:13:14.999999999Z', '2023-11-14T22:13:25.000000001Z'):
            with self.subTest(stamp=stamp):
                self.packet['signed_header']['header']['time'] = stamp
                with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'):
                    offers.verify(self.offer, self.packet, self.light)

    def test_missing_or_malformed_header_never_falls_back_to_application_clock(self):
        for signed in (None, {}, {'header': None}, {'header': {}}, {'header': {'time': None}},
                       {'header': {'time': 'invalid'}}, {'header': {'time': '2023-11-14T22:13:20.0000000000Z'}}):
            with self.subTest(signed_header=signed):
                self.packet['signed_header'] = signed
                with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'):
                    offers.inspect(self.controller, 'Selected')
                self.light._call.assert_not_called()
        del self.packet['signed_header']
        with self.assertRaisesRegex(ValueError, 'GG_POOL_NETWORK_UNVERIFIED'):
            offers.inspect(self.controller, 'Selected')
        self.light._call.assert_not_called()

    def test_fresh_header_never_replaces_sdk_account_or_registry_verification(self):
        with patch.object(offers, 'certificate_time_ns') as clock:
            self.membership.side_effect = ValueError('GG_FINANCIAL_ACCOUNT_INVALID')
            with self.assertRaisesRegex(ValueError, 'GG_FINANCIAL_ACCOUNT_INVALID'):
                offers.inspect(self.controller, 'Selected')
            clock.assert_not_called(); self.light._call.assert_not_called()
            self.registry.side_effect = ValueError('GG_FINANCIAL_REGISTRY_INVALID')
            with self.assertRaisesRegex(ValueError, 'GG_FINANCIAL_REGISTRY_INVALID'):
                offers.verify(self.offer, self.packet, self.light)
            clock.assert_not_called()

    def test_reviewed_job_requires_binding_before_mining_and_legacy_shape_remains_exact(self):
        manifest = {'body': {'producer_key': self.producer}}
        job = SimpleNamespace(document=lambda: {'worker_key': public_key(400).pubkey().hex()})
        assignment = {'assignment': 'a' * 64}
        package = {'assignment': {}, 'manifest': manifest, 'certificate': deepcopy(self.packet), 'offer': self.offer,
                   'offer_binding': offers.bind(self.book, 'b' * 64, self.offer)}
        self.light._call.return_value = package; self.controller._check_work = lambda: None
        worker = public_key(400); expected_hash = offers.offer_hash(self.offer)
        with patch.object(protocol, 'derive_manifest_job', return_value=job), \
                patch.object(runtime, 'verify_assignment', return_value=assignment), \
                patch.object(runtime.economy, 'mine_work') as mine:
            with self.assertRaisesRegex(ValueError, 'GG_POOL_OFFER_ASSIGNMENT'):
                self.controller._pool_work_once_legacy(self.account, worker, 1, expected_hash)
            mine.assert_not_called()
            self.light._call.assert_called_once_with({'method': 'pool_job', 'payout_account': self.account.public_address(), 'expected_pool': expected_hash})
            self.light._call.reset_mock()
            with self.assertRaisesRegex(ValueError, 'GG_POOL_WORK_PACKAGE'):
                self.controller._pool_work_once_legacy(self.account, worker, 1)
            self.light._call.assert_called_once_with({'method': 'pool_job', 'payout_account': self.account.public_address()})
            mine.assert_not_called()


if __name__ == '__main__': unittest.main()
