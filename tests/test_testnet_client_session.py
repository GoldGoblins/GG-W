"""Disposable policy tests. Native certificates/transport are explicit fakes.

These tests prove bounded control flow and durable no-replay behavior; the
Desktop/CLI live acceptance must separately verify real SDK/native outcomes.
"""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_consensus as native
from backend import gg_testnet_client_session as client
from backend.test_artifact_budget import ArtifactBudget


def key(seed):
    return native.Keypair.from_seed(bytes([seed]) * 32)


class FixtureRuntime:
    def __init__(self):
        self._control = threading.RLock()
        self._mine_thread = None
        self._relay = None
        self.calls = []
        self.reviews = {}
        self.signer = key(20)
        self.sender = key(21).pubkey().hex()
        self.recipient = key(22).pubkey().hex()
        self.producer_key = key(23).pubkey().hex()
        self.owner_key = key(25).pubkey().hex()
        self.producer_keys = [self.producer_key, key(26).pubkey().hex()]
        self.active_producer_key = self.producer_key
        self.other_pending = {}
        self.block = 'a' * 64
        self.applied = False
        self.recipient_exists = True
        self.pending = ()
        self.nonce = 0
        self.balance = 0
        self.receipt_outcome = 'APPLIED'
        self.submit_state = 'MEMPOOL_ACCEPTED'
        self.work_state = 'DURABLE_NETWORK_WORK'
        self.fail_after_marker = False
        self.receipt_available = True
        self.bad_receipt_id = False
        self.before_broadcast = None
        self.node = SimpleNamespace(role='VALIDATOR', process_ready=lambda: True,
            anchor={'genesis_hash': 'b' * 64, 'genesis': {'schema': 'gg.native.genesis.v7',
                'protocol': {'environment': 'TESTNET'}}}, binary='fixture', _stamp=(0, 0),
            node_key=self.signer.pubkey().hex(), certified_state=self.certified_state,
            selected_proof=self.selected_proof,
            profile=SimpleNamespace(native_signers=lambda: (key(24), self.signer)))
        self.owner = SimpleNamespace(descriptor=lambda: {'public_keys': [self.owner_key, *self.producer_keys]})
        self.account = SimpleNamespace(_lock=threading.RLock(), anchor=lambda: deepcopy(self.node.anchor),
            public_address=lambda: self.sender, next_batch_reference=lambda: {'number': '1'},
            snapshot=lambda: {'next_signing_nonce': '0'}, original=lambda reference: b'fixture retained original')
        self.accounts = {'LocalGovB': self.account}
        self.producer = SimpleNamespace(reconcile=self.reconcile, pending_broadcasts=self.pending_broadcasts,
            original=lambda identifier: b'fixture retained core', mine=self.mine, submit_pending=self.submit)

    @property
    def payment(self):
        return {'body': {'sender': self.sender, 'recipient': self.recipient,
                         'amount_atomic': '1000000', 'nonce': '0'}}

    def certified_state(self):
        height = 12 if self.applied else 10
        return {'genesis_hash': self.node.anchor['genesis_hash'],
                'state': {'height': str(height - 1), 'state_root': 'c' * 64},
                'signed_header': {'commit': {'height': str(height)}}}

    def selected_proof(self, kind, selector, *, packet=None):
        self.calls.append(('proof', kind))
        core = deepcopy(packet if packet is not None else self.certified_state())
        if kind == 'account':
            core['selected_account'] = selector
            return core
        if kind == 'receipt':
            if not self.receipt_available or not self.applied:
                raise ValueError('GG_FINANCIAL_RECEIPT_UNAVAILABLE')
            transaction = 'e' * 64 if self.bad_receipt_id else self.transaction
            core.update(financial_receipt={'receipt': {'leaf': {'outcome': self.receipt_outcome,
                'transaction_id': transaction}}}, expected_financial_receipt={'transaction_id': transaction})
            return core
        if kind == 'block':
            core['financial_block'] = {'context': {'block_hash': selector}}
            return core
        raise AssertionError(kind)

    @property
    def transaction(self):
        return client.wire.intent_id(client.pack(self.payment))

    def verify_account(self, packet, anchor, address, **kwargs):
        assert packet['selected_account'] == address
        sender = address == self.sender
        exists = sender or self.recipient_exists or self.applied
        account = None if not exists else {'address': address,
            'nonce': str(self.nonce if sender else 0),
            'balance_atomic': str(10_000_000 if sender else self.balance)}
        return {'financial_account_verified': True, 'financial_account_exists': exists,
                'financial_account': account, 'certificate_height': int(packet['signed_header']['commit']['height'])}

    def verify_receipt(self, packet, anchor, *, expected_transaction_id, **kwargs):
        leaf = packet['financial_receipt']['receipt']['leaf']
        return {'financial_receipt_verified': True, 'financial_receipt': leaf,
                'certificate_height': int(packet['signed_header']['commit']['height'])}

    def reconcile(self, producer_key):
        self.calls.append(('reconcile', producer_key))
        if producer_key not in self.producer_keys:
            raise ValueError('GG_PROTOCOL_PRODUCER_NOT_REGISTERED')
        return {}, {'invite': {'body': {'producer_key': producer_key, 'owner_peer_key': self.owner_key,
            'node_key': self.node.node_key, 'reward_account': self.sender}}}

    def pending_broadcasts(self, producer_key):
        return self.pending if producer_key == self.active_producer_key else self.other_pending.get(producer_key, ())

    def dispatch(self, command, args):
        self.calls.append((command, deepcopy(args)))
        if command == 'protocol.submit_account':
            chosen = self.producer_keys[args['producer_slot']]
            if chosen != self.active_producer_key:
                self.other_pending[self.active_producer_key] = self.pending
                self.pending = self.other_pending.get(chosen, ())
                self.active_producer_key = chosen
            self.pending = ((self.block, 'UNSENT'),)
            return {'cores': [{'block': self.block}]}
        if command == 'protocol.relay_start':
            self._relay = object()
            return {'state': 'AUTHENTICATED_PROOF_RELAY_STARTED', 'endpoint': {
                'host': args['host'], 'port': args['port'], 'server_key': self.node.node_key},
                'policy':{'accept_accounts':args['accept_accounts'],'accept_operations':args['accept_operations'],
                    'producer_slot':args['producer_slot'],'pool':None,'share_target':None}}
        return {}

    def mine(self, block, *, attempts, check):
        check(); self.calls.append(('mine', attempts))
        return {'state': self.work_state}

    def submit(self, producer_key, *, before_broadcast):
        if self.submit_state == 'STALE_WORK_NOT_BROADCAST':
            return {'state': self.submit_state}
        self.calls.append(('protected-marker', producer_key))
        self.pending = ((self.block, 'ATTEMPTED'),)
        before_broadcast()
        if self.before_broadcast is not None:
            self.before_broadcast()
        self.calls.append(('POST', producer_key))
        if self.fail_after_marker:
            raise OSError('uncertain private transport detail must not be persisted')
        if self.submit_state == 'MEMPOOL_ACCEPTED':
            self.applied, self.nonce, self.balance = True, 1, 1_000_000
        return {'state': self.submit_state}

    def _remember_block(self, packet):
        self.calls.append(('remember-block', packet['financial_block']['context']['block_hash']))


class ClientSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-client-session-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / 'network'
        self.root.mkdir()
        self.runtime = FixtureRuntime()
        self.checks = 0
        self.session = client.ClientSession(self.root, self.check)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(client.financial, 'verify_account', side_effect=self.runtime.verify_account))
        self.stack.enter_context(patch.object(client.financial, 'verify_receipt', side_effect=self.runtime.verify_receipt))
        self.stack.enter_context(patch.object(client.protocol, 'verify_selected', return_value={}))
        self.stack.enter_context(patch.object(client.wire, 'decode_payment_document', side_effect=lambda raw, anchor: [self.runtime.payment]))
        self.stack.enter_context(patch.object(client, 'decode_core', side_effect=lambda raw, anchor: {
            'body': {'producer_key': self.runtime.active_producer_key, 'payments': [self.runtime.payment]}}))

    def check(self):
        self.checks += 1
        self.budget.check_budget()

    def wait_ready(self, runtime, check):
        check(); self.runtime.calls.append(('stable-window', {}))

    def transfer(self, *, name='fresh-payment', recipient=None, amount=1_000_000, timeout=45, producer_slot=0):
        return self.session.transfer(self.runtime, 1, 'LocalGovB', recipient or '0x' + self.runtime.recipient,
                                     amount, name, self.wait_ready, timeout_seconds=timeout,producer_slot=producer_slot)

    def record(self, name='fresh-payment'):
        return client.setup.read_public(str(self.session.directory / ('request-' + name + '.json')))

    def test_constructor_and_snapshot_do_not_touch_disk_or_start_services(self):
        self.assertFalse(self.session.directory.exists())
        self.assertEqual(self.session.snapshot()['requests'], [])
        self.assertFalse(self.session.directory.exists())
        self.assertEqual(self.runtime.calls, [])

    def test_one_fresh_payment_and_actual_block_observation_preserve_old_history(self):
        for name in ('probe.json', 'live-workload.json', 'topology.json'):
            (self.root / name).write_bytes(b'old retained history')
        result = self.transfer()
        self.assertEqual(result['state'], 'APPLIED')
        self.assertEqual(result['transaction_id'], self.runtime.transaction)
        self.assertEqual(result['broadcast_attempts'], 1)
        self.assertTrue(result['before_recipient']['exists'])
        self.assertTrue(result['after_recipient']['exists'])
        self.assertEqual(result['after_recipient']['balance_atomic'], '1000000')
        commands = [name for name, args in self.runtime.calls]
        self.assertLess(commands.index('protocol.producer_open'), commands.index('protocol.account_review'))
        self.assertEqual(commands.count('protocol.account_sign'), 1)
        self.assertEqual(commands.count('mine'), 1)
        self.assertEqual(commands.count('POST'), 1)
        self.assertEqual(commands.count('stable-window'), 3)
        self.assertIn(('remember-block', self.runtime.block), self.runtime.calls)
        self.assertLess((self.session.directory / 'request-fresh-payment.json').stat().st_size, client.MAX_JOURNAL_BYTES)
        for name in ('probe.json', 'live-workload.json', 'topology.json'):
            self.assertEqual((self.root / name).read_bytes(), b'old retained history')

    def test_attempt_is_durable_before_possible_post(self):
        observed = []
        self.runtime.before_broadcast = lambda: observed.append(self.record())
        self.transfer()
        self.assertEqual(observed[0]['state'], 'ATTEMPTED')
        self.assertEqual(observed[0]['broadcast_attempts'], 1)

    def test_ui_review_nonce_or_fee_mismatch_never_signs_mines_or_broadcasts(self):
        dispatch = self.runtime.dispatch
        summary = dict(sender=self.runtime.sender, payments=1, total_atomic='1000000',
            first_nonce='0', max_total_fee_atomic='511')
        for field, value in (('max_total_fee_atomic', '512'), ('first_nonce', '1'),
                             ('sender', self.runtime.recipient), ('payments', 2), ('total_atomic', '1')):
            with self.subTest(field=field):
                self.runtime.calls.clear()
                def reviewed(command, args):
                    result = dispatch(command, args)
                    if command == 'protocol.account_review':
                        self.runtime.reviews[args['profile']] = object()
                        return dict(summary, **{field: value})
                    return result
                with patch.object(self.runtime, 'dispatch', side_effect=reviewed):
                    with self.assertRaisesRegex(ValueError, 'GG_TESTNET_CLIENT_REVIEW_CHANGED'):
                        self.session.transfer(self.runtime, 1, 'LocalGovB', '0x'+self.runtime.recipient,
                            1_000_000, 'mismatch-'+field, self.wait_ready,
                            expected_nonce='0', max_fee_atomic='511')
                commands = [name for name, _ in self.runtime.calls]
                self.assertIn('protocol.account_review', commands)
                self.assertNotIn('protocol.account_sign', commands)
                self.assertNotIn('mine', commands)
                self.assertNotIn('POST', commands)
                self.assertNotIn('LocalGovB', self.runtime.reviews)
                self.assertEqual(self.record('mismatch-'+field)['broadcast_attempts'], 0)

    def test_ui_expected_nonce_is_checked_against_fresh_sdk_account_before_review(self):
        with self.assertRaisesRegex(ValueError, 'GG_TESTNET_CLIENT_REVIEW_CHANGED'):
            self.session.transfer(self.runtime, 1, 'LocalGovB', '0x'+self.runtime.recipient,
                1_000_000, 'nonce-changed', self.wait_ready, expected_nonce='1', max_fee_atomic='511')
        commands = [name for name, _ in self.runtime.calls]
        self.assertNotIn('protocol.account_review', commands)
        self.assertNotIn('protocol.account_sign', commands)
        self.assertNotIn('POST', commands)

    def test_ui_review_bounds_sign_once_and_legacy_repeat_remains_readonly_without_fee_inputs(self):
        dispatch = self.runtime.dispatch
        def reviewed(command, args):
            result = dispatch(command, args)
            if command == 'protocol.account_review':
                return dict(sender=self.runtime.sender, payments=1, total_atomic='1000000',
                    first_nonce='0', max_total_fee_atomic='511')
            return result
        with patch.object(self.runtime, 'dispatch', side_effect=reviewed):
            first = self.session.transfer(self.runtime, 1, 'LocalGovB', '0x'+self.runtime.recipient,
                1_000_000, 'reviewed-ui', self.wait_ready, expected_nonce='0', max_fee_atomic='511')
        commands = [name for name, _ in self.runtime.calls]
        self.assertEqual(commands.count('protocol.account_sign'), 1)
        self.assertEqual(commands.count('POST'), 1)
        original = self.record('reviewed-ui')
        self.assertEqual(set(original['payload']), {'node_index','profile','genesis_hash','sender',
            'recipient','amount_atomic','producer_slot'})
        self.assertNotIn('max_fee_atomic', original)
        self.assertNotIn('expected_nonce', original)
        self.session = client.ClientSession(self.root, self.check)
        self.runtime.calls.clear()
        again = self.session.transfer(self.runtime, 1, 'LocalGovB', '0x'+self.runtime.recipient,
            1_000_000, 'reviewed-ui', self.wait_ready, existing_only=True)
        self.assertEqual(again['transaction_id'], first['transaction_id'])
        self.assertTrue(all(name in ('proof', 'remember-block') for name, _ in self.runtime.calls))
        self.assertEqual(self.record('reviewed-ui')['payload'], original['payload'])

    def test_certified_absent_recipient_blocks_before_review_sign_or_broadcast(self):
        self.runtime.recipient_exists=False
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_RECIPIENT_ABSENT'):self.transfer()
        commands=[name for name,_ in self.runtime.calls]
        self.assertNotIn('protocol.account_review',commands)
        self.assertNotIn('protocol.account_sign',commands)
        self.assertNotIn('POST',commands)
        self.assertEqual(self.record()['broadcast_attempts'],0)

    def test_same_request_revalidation_never_signs_mines_or_posts_again(self):
        first = self.transfer()
        self.runtime.calls.clear()
        self.runtime.nonce = 2  # Later legitimate activity does not invalidate old receipt.
        second = self.transfer()
        self.assertEqual(second['transaction_id'], first['transaction_id'])
        self.assertTrue(all(name in ('proof', 'remember-block') for name, args in self.runtime.calls))

    def test_cold_session_revalidation_is_read_only_too(self):
        self.transfer()
        self.session = client.ClientSession(self.root, self.check)
        self.runtime.calls.clear()
        self.assertEqual(self.transfer()['state'], 'APPLIED')
        self.assertTrue(all(name in ('proof', 'remember-block') for name, args in self.runtime.calls))

    def test_same_request_different_payload_fails_before_effects(self):
        self.transfer()
        original = self.record()
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'PAYLOAD_CHANGED'):
            self.transfer(amount=1)
        self.assertEqual(self.record(), original)
        self.assertEqual(self.runtime.calls, [])

    def test_uncertain_post_is_retained_and_cannot_be_replayed(self):
        self.runtime.fail_after_marker = True
        with self.assertRaises(OSError):
            self.transfer()
        self.assertEqual(self.record()['state'], 'ATTEMPTED')
        self.assertEqual(self.record()['broadcast_attempts'], 1)
        self.assertEqual(self.record()['last_error'], 'GG_TESTNET_CLIENT_OPERATION_FAILED')
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'RECEIPT_UNAVAILABLE'):
            self.transfer()
        self.assertTrue(all(name == 'proof' for name, args in self.runtime.calls))

    def test_uncertain_request_can_resolve_from_receipt_without_replay(self):
        self.runtime.fail_after_marker = True
        with self.assertRaises(OSError):
            self.transfer()
        self.runtime.applied, self.runtime.nonce, self.runtime.balance = True, 1, 1_000_000
        self.runtime.calls.clear()
        self.assertEqual(self.transfer()['state'], 'APPLIED')
        self.assertTrue(all(name in ('proof', 'remember-block') for name, args in self.runtime.calls))

    def test_mempool_acceptance_alone_never_becomes_applied(self):
        self.runtime.receipt_available = False
        with self.assertRaisesRegex(ValueError, 'CLIENT_TIMEOUT'):
            self.transfer(timeout=.25)
        self.assertEqual(self.record()['state'], 'ATTEMPTED')
        self.assertEqual(sum(name == 'POST' for name, args in self.runtime.calls), 1)
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'RECEIPT_UNAVAILABLE'):
            self.transfer()
        self.assertTrue(all(name == 'proof' for name, args in self.runtime.calls))

    def test_rejected_or_wrong_transaction_receipt_never_passes(self):
        for bad_id in (False, True):
            with self.subTest(bad_id=bad_id):
                self.runtime.receipt_outcome = 'APPLIED' if bad_id else 'REJECTED'
                self.runtime.bad_receipt_id = bad_id
                with self.assertRaisesRegex(ValueError, 'RECEIPT_NOT_APPLIED'):
                    self.transfer(name='bad-id' if bad_id else 'rejected')
                self.assertEqual(self.record('bad-id' if bad_id else 'rejected')['state'], 'ATTEMPTED')
                self.runtime.pending = (); self.runtime.applied = False; self.runtime.nonce = 0; self.runtime.balance = 0

    def test_sign_failure_leaves_consumed_request_without_retry(self):
        original = self.runtime.dispatch
        def dispatch(command, args):
            if command == 'protocol.account_sign':
                raise ValueError('GG_ACCOUNT_SIGN_INTERRUPTED')
            return original(command, args)
        self.runtime.dispatch = dispatch
        with self.assertRaisesRegex(ValueError, 'SIGN_INTERRUPTED'):
            self.transfer()
        self.assertEqual(self.record()['state'], 'SIGNING')
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'READ_ONLY'):
            self.transfer()
        self.assertEqual(self.runtime.calls, [])

    def test_work_failure_preserves_signed_core_and_does_not_mine_again(self):
        self.runtime.work_state = 'WORK_EXHAUSTED'
        with patch.object(client, 'MAX_MINING_CHUNKS', 3):
            with self.assertRaisesRegex(ValueError, 'WORK_EXHAUSTED'):
                self.transfer()
        self.assertEqual(sum(name == 'mine' for name, args in self.runtime.calls), 3)
        self.assertEqual(self.record()['state'], 'CORE_READY')
        self.assertEqual(self.record()['broadcast_attempts'], 0)
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'RECEIPT_UNAVAILABLE'):
            self.transfer()
        self.assertTrue(all(name == 'proof' for name, args in self.runtime.calls))

    def test_known_stale_work_never_consumes_post_and_request_cannot_restart(self):
        self.runtime.submit_state = 'STALE_WORK_NOT_BROADCAST'
        with patch.object(client, 'MAX_MINING_CHUNKS', 3):
            with self.assertRaisesRegex(ValueError, 'SUBMISSION_NOT_ACCEPTED'):
                self.transfer()
        self.assertEqual(self.record()['state'], 'CORE_READY')
        self.assertEqual(self.record()['broadcast_attempts'], 0)
        self.assertFalse(any(name == 'POST' for name, args in self.runtime.calls))
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'RECEIPT_UNAVAILABLE'):
            self.transfer()
        self.assertTrue(all(name == 'proof' for name, args in self.runtime.calls))

    def test_receipt_without_fresh_account_credit_does_not_pass(self):
        original = self.runtime.verify_account
        def no_credit(packet, anchor, address, **kwargs):
            result = original(packet, anchor, address, **kwargs)
            if address == self.runtime.recipient and result['financial_account_exists']:
                result['financial_account']['balance_atomic'] = '0'
            return result
        with patch.object(client.financial, 'verify_account', side_effect=no_credit):
            with self.assertRaisesRegex(ValueError, 'CLIENT_TIMEOUT'):
                self.transfer(timeout=.25)
        self.assertEqual(self.record()['state'], 'ATTEMPTED')
        self.assertEqual(sum(name == 'POST' for name, args in self.runtime.calls), 1)

    def test_account_pair_requires_same_certificate_height(self):
        original = self.runtime.verify_account
        def other_height(packet, anchor, address, **kwargs):
            result = original(packet, anchor, address, **kwargs)
            if address == self.runtime.recipient:
                result['certificate_height'] += 1
            return result
        with patch.object(client.financial, 'verify_account', side_effect=other_height):
            with self.assertRaisesRegex(ValueError, 'PROOF_HEIGHT'):
                self.transfer()
        self.assertFalse(any(name == 'protocol.account_sign' for name, args in self.runtime.calls))

    def test_task_request_budget_is_finite_and_does_not_sign_to_test_limit(self):
        def cancelled(runtime, check):
            raise ValueError('GG_TASK_CANCELLED')
        for number in range(client.MAX_REQUESTS):
            with self.assertRaisesRegex(ValueError, 'TASK_CANCELLED'):
                self.session.transfer(self.runtime, 1, 'LocalGovB', '0x' + self.runtime.recipient,
                                      1_000_000, 'reserved-' + str(number), cancelled)
        self.assertEqual(len(self.session.snapshot()['requests']), client.MAX_REQUESTS)
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'REQUEST_BUDGET'):
            self.transfer(name='over-budget')
        self.assertEqual(self.runtime.calls, [])
        self.assertEqual(len(list(self.session.directory.glob('request-*.json'))), client.MAX_REQUESTS)

    def test_unrelated_pending_core_fails_before_new_signature(self):
        self.runtime.pending = (('d' * 64, 'LEGACY_UNKNOWN'),)
        with self.assertRaisesRegex(ValueError, 'UNRELATED_CORE'):
            self.transfer()
        self.assertEqual(self.record()['state'], 'RESERVED')
        self.assertFalse(any(name == 'protocol.account_sign' for name, args in self.runtime.calls))

    def test_second_owned_slot_preserves_quarantined_first_slot_and_sends_only_its_new_core(self):
        old=(('d'*64,'LEGACY_UNKNOWN'),)
        self.runtime.pending=old
        result=self.transfer(producer_slot=1)
        self.assertEqual(result['state'],'APPLIED')
        self.assertEqual(result['payload']['producer_slot'],1)
        self.assertEqual(self.runtime.producer.pending_broadcasts(self.runtime.producer_keys[0]),old)
        self.assertEqual([key for name,key in self.runtime.calls if name=='reconcile'],[self.runtime.producer_keys[1]])
        self.assertEqual([key for name,key in self.runtime.calls if name=='POST'],[self.runtime.producer_keys[1]])
        submitted=[args for name,args in self.runtime.calls if name=='protocol.submit_account']
        self.assertEqual(submitted,[{'profile':'LocalGovB','producer_slot':1,'transactions_per_block':1}])
        self.assertEqual(sum(name=='protocol.account_sign' for name,args in self.runtime.calls),1)
        self.runtime.calls.clear()
        self.assertEqual(self.transfer(producer_slot=1)['state'],'APPLIED')
        self.assertFalse(any(name in ('POST','mine','protocol.account_sign','protocol.submit_account') for name,args in self.runtime.calls))
        with self.assertRaisesRegex(ValueError,'PAYLOAD_CHANGED'):self.transfer(producer_slot=0)
        self.assertEqual(self.runtime.producer.pending_broadcasts(self.runtime.producer_keys[0]),old)

    def test_producer_slot_requires_a_real_bounded_owned_key_index(self):
        for slot in (True,False,-1,2,1.0,'1',None):
            with self.subTest(slot=slot),self.assertRaisesRegex(ValueError,'PRODUCER_SLOT'):
                self.transfer(producer_slot=slot)
        self.assertFalse(self.session.directory.exists())
        self.runtime.producer_keys=self.runtime.producer_keys[:1]
        with self.assertRaisesRegex(ValueError,'OWNED_PRODUCER_SLOT'):self.transfer(producer_slot=1)
        self.runtime.producer_keys.extend([key(26).pubkey().hex(),key(27).pubkey().hex()])
        with self.assertRaisesRegex(ValueError,'OWNED_PRODUCER_SLOT'):self.transfer(producer_slot=0)
        self.assertFalse(list(self.session.directory.glob('request-*.json')))
        self.assertEqual(self.runtime.calls,[])

    def test_sdk_registration_binds_selected_slot_to_owner_node_and_reward_account(self):
        reconcile=self.runtime.reconcile
        for field in ('producer_key','owner_peer_key','node_key','reward_account'):
            def wrong(selected,field=field):
                packet,record=reconcile(selected)
                record['invite']['body'][field]=key(28).pubkey().hex()
                return packet,record
            with self.subTest(field=field),patch.object(self.runtime.producer,'reconcile',side_effect=wrong):
                with self.assertRaisesRegex(ValueError,'PRODUCER_BINDING'):
                    self.transfer(name='binding-'+field,producer_slot=1)
        for failure in ('GG_PROTOCOL_PRODUCER_NOT_REGISTERED','GG_PROTOCOL_PRODUCER_UNAVAILABLE'):
            with self.subTest(failure=failure),patch.object(self.runtime.producer,'reconcile',side_effect=ValueError(failure)):
                with self.assertRaisesRegex(ValueError,failure):
                    self.transfer(name='blocked-'+failure[-12:],producer_slot=1)
        self.assertFalse(any(name in ('POST','mine','protocol.account_sign','protocol.account_review') for name,args in self.runtime.calls))

    def test_legacy_default_slot_record_is_only_reaudited_without_payload_rewrite(self):
        self.transfer()
        record=self.record();record['payload'].pop('producer_slot')
        import hashlib
        record['payload_hash']=hashlib.sha256(client.pack(record['payload'])).hexdigest()
        self.session._save(self.session.directory/'request-fresh-payment.json',record)
        old_payload=deepcopy(record['payload']);self.runtime.calls.clear()
        self.assertEqual(self.transfer()['state'],'APPLIED')
        self.assertEqual(self.record()['payload'],old_payload)
        self.assertEqual(self.record()['broadcast_attempts'],1)
        self.assertFalse(any(name in ('POST','mine','protocol.account_sign','protocol.submit_account','reconcile') for name,args in self.runtime.calls))
        with self.assertRaisesRegex(ValueError,'PAYLOAD_CHANGED'):self.transfer(producer_slot=1)

    def test_signing_nonce_drift_fails_before_signature(self):
        self.runtime.account.snapshot = lambda: {'next_signing_nonce': '1'}
        with self.assertRaisesRegex(ValueError, 'ACCOUNT_NOT_FRESH'):
            self.transfer()
        self.assertFalse(any(name == 'protocol.account_sign' for name, args in self.runtime.calls))

    def test_post_marker_failure_never_reaches_transport(self):
        original = self.session._save
        def save(path, record, **kwargs):
            if record['state'] == 'ATTEMPTED':
                raise OSError('disk fixture failure')
            return original(path, record, **kwargs)
        with patch.object(self.session, '_save', side_effect=save):
            with self.assertRaises(OSError):
                self.transfer()
        self.assertEqual(self.runtime.pending, ((self.runtime.block, 'ATTEMPTED'),))
        self.assertFalse(any(name == 'POST' for name, args in self.runtime.calls))
        self.runtime.calls.clear()
        with self.assertRaisesRegex(ValueError, 'RECEIPT_UNAVAILABLE'):
            self.transfer()
        self.assertTrue(all(name == 'proof' for name, args in self.runtime.calls))

    def test_graph_failure_keeps_financial_applied_state(self):
        with patch.object(self.runtime, '_remember_block', side_effect=ValueError('GG_GRAPH_UNAVAILABLE')):
            self.assertEqual(self.transfer()['state'], 'APPLIED')
        self.assertEqual(self.record()['observation_error'], 'GG_GRAPH_UNAVAILABLE')
        self.assertEqual(self.record()['state'], 'APPLIED')

    def test_finite_task_limits_and_canonical_address_are_enforced_before_signing(self):
        for kwargs in ({'amount': 0}, {'amount': 1_000_001}, {'amount': True}, {'timeout': 46},
                       {'timeout': float('nan')}, {'name': '../unsafe'}, {'recipient': self.runtime.recipient}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    self.transfer(**kwargs)
        self.assertFalse(any(name == 'protocol.account_sign' for name, args in self.runtime.calls))

    def test_journal_size_limit_prevents_mutation(self):
        self.transfer()
        before = (self.session.directory / 'request-fresh-payment.json').read_bytes()
        record = self.record(); record['extra'] = 'z' * client.MAX_JOURNAL_BYTES
        with self.assertRaisesRegex(ValueError, 'JOURNAL_LIMIT'):
            self.session._save(self.session.directory / 'request-fresh-payment.json', record)
        self.assertEqual((self.session.directory / 'request-fresh-payment.json').read_bytes(), before)

    def test_relay_is_loopback_one_peer_account_only_and_outside_ceremony(self):
        public = self.root / 'public'; public.mkdir()
        (public / 'bootstrap.json').write_bytes(b'immutable ceremony')
        descriptor = self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400)
        self.assertEqual(descriptor['request'], {'host': '127.0.0.1', 'port': 19400,
            'allowed_peer_keys': [self.runtime.recipient], 'accept_accounts': True,
            'accept_operations': False, 'producer_slot': 0})
        self.assertFalse(Path(descriptor['endpoint_path']).is_relative_to(public))
        signed = client.setup.read_public(descriptor['endpoint_path'])
        self.assertEqual(signed['body']['schema'], 'gg.protocol.relay-endpoint.v1')
        self.assertEqual(signed['body']['genesis_hash'], self.runtime.node.anchor['genesis_hash'])
        self.assertEqual((public / 'bootstrap.json').read_bytes(), b'immutable ceremony')
        before = len(self.runtime.calls)
        self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400)
        self.assertEqual(len(self.runtime.calls), before)

    def test_relay_refuses_other_node_or_existing_unowned_listener(self):
        with self.assertRaisesRegex(ValueError, 'RELAY_BINDING'):
            self.session.start_relay(self.runtime, 1, self.runtime.recipient, 19400)
        self.runtime._relay = object()
        with self.assertRaisesRegex(ValueError, 'UNRELATED_RELAY'):
            self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400)
        self.assertFalse(any(name == 'protocol.relay_start' for name, args in self.runtime.calls))

    def test_operations_only_relay_reaches_normal_policy_without_account_producer_or_inbox(self):
        from backend import gg_local_testnet as local, gg_local_testnet_worker as worker, gg_protocol_runtime as runtime
        from unittest.mock import Mock
        normal = runtime.ProtocolRuntime()
        normal.owner, normal.node = self.runtime.owner, self.runtime.node
        normal.node.owner = normal.owner  # Explicit native-owner construction seam.
        relay, attempt = SimpleNamespace(), SimpleNamespace(constructing=True)
        normal._new_codec_relay = Mock(return_value=(relay, attempt))
        normal._codec_relay_fence = Mock()
        normal._bind_codec = Mock()
        normal._schedule_inbox = Mock(side_effect=AssertionError('Operations-only relay scheduled account originals'))
        inbox = self.stack.enter_context(patch.object(runtime.inbox, 'ProtocolInbox',
            side_effect=AssertionError('Operations-only relay reopened an account inbox')))
        self.stack.enter_context(patch.object(runtime, 'OwnedProtocolNode', SimpleNamespace))
        self.stack.enter_context(patch.object(runtime.host_pairing, 'merge_allowed',
            side_effect=lambda controller, node, keys: list(keys)))
        self.stack.enter_context(patch.object(runtime.native_resources, 'current', return_value=None))
        transport = self.stack.enter_context(patch.object(runtime.ProofTransportServer, '__init__', return_value=None))
        self.stack.enter_context(patch.object(local, 'live_owner', return_value={'pid': 123}))
        self.stack.enter_context(patch.object(local, '_spawn', side_effect=AssertionError('No helper launch in fixture')))
        original_dispatch = self.runtime.dispatch
        def dispatch(command, args):
            if command == 'protocol.relay_start':
                self.runtime.calls.append((command, deepcopy(args)))
                value = normal.dispatch(command, args)
                self.runtime._relay = normal._relay
                return value
            return original_dispatch(command, args)
        self.runtime.dispatch = dispatch
        engine = SimpleNamespace(_probe_gate=threading.Lock(), _client_running=False,
            _client_runtime=lambda index: self.runtime, _clients=lambda: self.session)
        for field in ('accept_accounts', 'accept_operations'):
            for invalid in (0, 1, None, 'false'):
                options = {'accept_accounts': False, 'accept_operations': True, field: invalid}
                with self.subTest(field=field, invalid=invalid):
                    with self.assertRaisesRegex(ValueError, 'CLIENT_RELAY_ARGUMENTS'):
                        local.client_relay_start(0, self.runtime.recipient, 19400, root=self.root, **options)
                    with self.assertRaisesRegex(ValueError, 'CLIENT_RELAY_ARGUMENTS'):
                        worker.LocalTestnetEngine.client_relay_start(engine, 0, self.runtime.recipient, 19400, **options)
                    with self.assertRaisesRegex(ValueError, 'RELAY_BINDING'):
                        self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400, **options)
        local.client_relay_start(0, self.runtime.recipient, 19400, root=self.root,
                                accept_accounts=False, accept_operations=True)
        database = local.connect(self.root)
        try:
            rows = database.execute("SELECT payload FROM commands WHERE action='CLIENT_RELAY_START'").fetchall()
            self.assertEqual(len(rows), 1)
            payload = json.loads(rows[0]['payload'])
        finally:
            database.close()
        self.assertIs(payload['accept_accounts'], False)
        descriptor = worker.LocalTestnetEngine.client_relay_start(engine, **payload)
        self.assertIs(descriptor['request']['accept_accounts'], False)
        self.assertIs(descriptor['request']['accept_operations'], True)
        self.assertEqual(normal._relay_policy, {'accept_accounts': False, 'accept_operations': True,
            'pool': None, 'producer_slot': 0, 'share_target': None})
        self.assertEqual(descriptor['endpoint'], {'host': '127.0.0.1', 'port': 19400,
            'server_key': self.runtime.node.node_key})
        self.assertEqual(descriptor['request']['allowed_peer_keys'], [self.runtime.recipient])
        self.assertFalse(any(name in ('protocol.producer_open', 'reconcile') for name, args in self.runtime.calls))
        inbox.assert_not_called(); normal._schedule_inbox.assert_not_called()
        self.assertIsNone(normal._inbox); self.assertEqual(normal._drains, {})
        transport.assert_called_once()
        self.assertFalse(engine._probe_gate.locked()); self.assertFalse(engine._client_running)
        with self.assertRaisesRegex(ValueError, 'POLICY_RESTART_REQUIRED'):
            self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400, accept_operations=True)
        # A stopped route may explicitly restore account ingress, with the same
        # peer/endpoint and existing producer checks; the legacy default is True.
        self.runtime._relay = None; self.runtime.dispatch = original_dispatch
        restored = self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400)
        self.assertIs(restored['request']['accept_accounts'], True)
        self.assertIs(restored['request']['accept_operations'], False)
        self.assertEqual(restored['endpoint'], descriptor['endpoint'])
        self.assertEqual(restored['request']['allowed_peer_keys'], descriptor['request']['allowed_peer_keys'])

    def test_explicit_reserved_producer_preserves_the_same_listener_and_protected_source(self):
        descriptor=self.session.start_relay(self.runtime,0,self.runtime.recipient,19400,producer_slot=1,accept_operations=True)
        self.assertEqual(descriptor['request']['producer_slot'],1)
        self.assertTrue(descriptor['request']['accept_operations'])
        self.assertEqual(descriptor['request']['allowed_peer_keys'],[self.runtime.recipient])
        with self.assertRaisesRegex(ValueError,'POLICY_RESTART_REQUIRED'):
            self.session.start_relay(self.runtime,0,self.runtime.recipient,19400)

    def test_relay_retries_only_transient_owner_busy_before_any_transport_exists(self):
        original=self.runtime.dispatch;attempts=[]
        def dispatch(command,args):
            if command=='protocol.relay_start':
                attempts.append(True)
                if len(attempts)==1:raise ValueError('GG_NATIVE_PIPE_OWNER_BUSY')
            return original(command,args)
        self.runtime.dispatch=dispatch
        value=self.session.start_relay(self.runtime,0,self.runtime.recipient,19400)
        self.assertEqual(value['state'],'AUTHENTICATED_PROOF_RELAY_STARTED')
        self.assertEqual(len(attempts),2)

    def test_callback_checks_share_the_payment_deadline_and_cancellation(self):
        def stopped(runtime, check):
            raise ValueError('GG_TASK_CANCELLED')
        with self.assertRaisesRegex(ValueError, 'TASK_CANCELLED'):
            self.session.transfer(self.runtime, 1, 'LocalGovB', '0x' + self.runtime.recipient,
                                  1_000_000, 'cancelled', stopped)
        self.assertFalse(any(name == 'protocol.account_sign' for name, args in self.runtime.calls))
        self.assertEqual(self.record('cancelled')['last_error'], 'GG_TASK_CANCELLED')

    def test_unlucky_local_work_chunk_can_continue_before_one_post(self):
        mine = self.runtime.producer.mine
        states = iter(('WORK_EXHAUSTED', 'DURABLE_NETWORK_WORK'))
        def local_work(block, **kwargs):
            self.assertEqual(block, self.runtime.block)
            self.assertEqual(self.record()['broadcast_attempts'], 0)
            self.runtime.work_state = next(states)
            return mine(block, **kwargs)
        self.runtime.producer.mine = local_work
        self.assertEqual(self.transfer()['state'], 'APPLIED')
        chunks = [args for name, args in self.runtime.calls if name == 'mine']
        self.assertEqual(chunks, [client.MINING_ATTEMPTS_PER_CHUNK] * 2)
        self.assertEqual(sum(name == 'protocol.account_sign' for name, args in self.runtime.calls), 1)
        self.assertEqual(sum(name == 'POST' for name, args in self.runtime.calls), 1)

    def test_known_window_wait_can_wake_before_the_first_attempt(self):
        mine = self.runtime.producer.mine
        states = iter(('WAIT_FOR_CERTIFIED_WORK_WINDOW', 'DURABLE_NETWORK_WORK'))
        def local_work(block, **kwargs):
            self.assertEqual(self.runtime.pending, ((block, 'UNSENT'),))
            self.runtime.work_state = next(states)
            return mine(block, **kwargs)
        self.runtime.producer.mine = local_work
        self.assertEqual(self.transfer()['state'], 'APPLIED')
        self.assertEqual(sum(name == 'mine' for name, args in self.runtime.calls), 2)
        self.assertEqual(sum(name == 'POST' for name, args in self.runtime.calls), 1)

    def test_stale_unsent_submission_can_refresh_without_repeating_the_original_post(self):
        for first_state in ('WAIT_FOR_CERTIFIED_WORK_WINDOW', 'STALE_WORK_NOT_BROADCAST'):
            with self.subTest(first_state=first_state):
                original_submit = self.runtime.producer.submit_pending
                calls = []
                def submit(producer_key, **kwargs):
                    calls.append(producer_key)
                    if len(calls) == 1:
                        self.assertEqual(self.record(first_state)['broadcast_attempts'], 0)
                        return {'state': first_state}
                    return original_submit(producer_key, **kwargs)
                self.runtime.producer.submit_pending = submit
                self.assertEqual(self.transfer(name=first_state)['state'], 'APPLIED')
                self.assertEqual(len(calls), 2)
                self.assertEqual(self.record(first_state)['broadcast_attempts'], 1)
                self.runtime.producer.submit_pending = original_submit
                # Each subcase starts a separate disposable fake account view;
                # production never resets account or protected attempt state.
                self.runtime.pending = (); self.runtime.applied = False; self.runtime.nonce = 0; self.runtime.balance = 0
        self.assertEqual(sum(name == 'protocol.account_sign' for name, args in self.runtime.calls), 2)
        self.assertEqual(sum(name == 'POST' for name, args in self.runtime.calls), 2)

    def test_consumed_protected_marker_prevents_another_mine_after_wait(self):
        def consumed(block, **kwargs):
            self.runtime.calls.append(('mine', kwargs['attempts']))
            self.runtime.pending = ((block, 'ATTEMPTED'),)
            return {'state': 'WAIT_FOR_CERTIFIED_WORK_WINDOW'}
        self.runtime.producer.mine = consumed
        with self.assertRaisesRegex(ValueError, 'EXISTING_ATTEMPT_READ_ONLY'):
            self.transfer()
        self.assertEqual(sum(name == 'mine' for name, args in self.runtime.calls), 1)
        self.assertFalse(any(name == 'POST' for name, args in self.runtime.calls))

    def test_misreported_stale_result_cannot_reset_a_consumed_protected_attempt(self):
        def consumed(producer_key, **kwargs):
            self.runtime.pending = ((self.runtime.block, 'ATTEMPTED'),)
            return {'state': 'STALE_WORK_NOT_BROADCAST'}
        self.runtime.producer.submit_pending = consumed
        with self.assertRaisesRegex(ValueError, 'EXISTING_ATTEMPT_READ_ONLY'):
            self.transfer()
        self.assertEqual(sum(name == 'mine' for name, args in self.runtime.calls), 1)
        self.assertFalse(any(name == 'POST' for name, args in self.runtime.calls))

    def test_runtime_control_contention_obeys_transfer_and_relay_deadlines(self):
        entered, release = threading.Event(), threading.Event()
        def hold_control():
            with self.runtime._control:
                entered.set(); release.wait(2)
        holder = threading.Thread(target=hold_control)
        holder.start()
        self.assertTrue(entered.wait(1))
        try:
            with self.assertRaisesRegex(ValueError, 'CLIENT_TIMEOUT'):
                self.transfer(timeout=.05)
            with patch.object(client, 'MAX_TIMEOUT_SECONDS', .05):
                with self.assertRaisesRegex(ValueError, 'CLIENT_TIMEOUT'):
                    self.session.start_relay(self.runtime, 0, self.runtime.recipient, 19400)
        finally:
            release.set(); holder.join(1)
        self.assertFalse(holder.is_alive())
        self.assertFalse(any(name in ('protocol.account_sign', 'protocol.relay_start')
                             for name, args in self.runtime.calls))
        self.assertEqual(self.session.snapshot()['requests'], [])

    def test_separate_sessions_serialize_same_request_before_any_second_signature(self):
        other_session = client.ClientSession(self.root, self.check)
        other_runtime = FixtureRuntime()
        barrier = threading.Barrier(2); results = []
        def transfer(session, runtime):
            barrier.wait()
            try:
                results.append(session.transfer(runtime, 1, 'LocalGovB', '0x' + runtime.recipient,
                                                1_000_000, 'concurrent', self.wait_ready)['state'])
            except ValueError as error:
                results.append(str(error))
        threads = [threading.Thread(target=transfer, args=pair)
                   for pair in ((self.session, self.runtime), (other_session, other_runtime))]
        def account_view(packet, anchor, address, **kwargs):
            selected = other_runtime if other_runtime.applied else self.runtime
            return selected.verify_account(packet, anchor, address, **kwargs)
        with patch.object(client.financial, 'verify_account', side_effect=account_view):
            for thread in threads: thread.start()
            for thread in threads: thread.join(3)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertIn('APPLIED', results)
        combined = self.runtime.calls + other_runtime.calls
        self.assertEqual(sum(name == 'protocol.account_sign' for name, args in combined), 1)
        self.assertEqual(sum(name == 'POST' for name, args in combined), 1)


if __name__ == '__main__':
    unittest.main()
