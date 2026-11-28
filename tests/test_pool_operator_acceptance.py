"""Offline operator acceptance: real protected accounts, books and signatures.

SDK lookups, node lifecycle, host persistence/export and producer work/transport
are explicit seams. No native process, listener, peer or canonical state is used;
passing these cases does not establish SDK proof validity or network readiness.
"""
from contextlib import ExitStack, nullcontext
from copy import deepcopy
import hashlib
from pathlib import Path
import queue
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_financial_account as accounts, gg_financial_dag as financial
from backend import gg_financial_wire as wire, gg_protocol_pool_operator as operator
from backend import gg_protocol_host as host, gg_protocol_runtime as runtime
from backend import gg_protocol_producer as producer, portable_wallet_vault as portable
from backend.gg_node_store import pack
from backend.gg_protocol_node import OwnedProtocolNode
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_account import account_policy, policy_packet
from tests.test_financial_general_clients import public_key
from tests import test_financial_account as account_fixture
from tests import test_protected_journal_rotation as pool_fixture


class PoolOperatorAcceptanceTests(unittest.TestCase):
    create = account_fixture.ProtectedFinancialAccountTests.create

    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        scratch = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-pool-operator-')))
        self.budget = self.stack.enter_context(ArtifactBudget(scratch))
        self.temp = SimpleNamespace(name=str(self.budget.path)); self.profiles = []
        self.addCleanup(lambda: [profile.close() for profile in self.profiles])
        self.stack.enter_context(patch.object(accounts, 'ROOT', self.budget.path / 'accounts'))
        self.stack.enter_context(portable.session('PUBLIC disposable operator acceptance fixture'))
        self.stack.enter_context(patch.object(financial, 'verify_account', side_effect=account_policy))
        self.stack.enter_context(patch.object(operator, 'DATA_HOME', self.budget.path))
        self.stack.enter_context(patch.object(runtime, 'DATA_HOME', self.budget.path))

    def prepare(self, *, retain_pool=True):
        self.account, self.book = pool_fixture.ProtectedPoolJournalTests.pool_fixture(self)
        self.pin = self.anchor; self.nonce = 0; self.receipt_outcome = 'REJECTED_NONCE'
        self.db = sqlite3.connect(':memory:'); self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE protocol_cores(position INTEGER PRIMARY KEY,identifier TEXT UNIQUE,producer TEXT,sequence INTEGER,wire_hash TEXT,wire_bytes INTEGER,core BLOB)')
        self.db.execute('CREATE INDEX protocol_active ON protocol_cores(producer,sequence) WHERE core IS NOT NULL')
        keys = [public_key(n).pubkey().hex() for n in (300, 302, 304)]
        self.owner = SimpleNamespace(_closed=False, _failed=False, _db=self.db, _lease=1,
            _lock=threading.RLock(), _meta={}, descriptor=lambda: {'public_keys': keys},
            signers=lambda: (public_key(300), [public_key(302), public_key(304)]))
        self.node = OwnedProtocolNode.__new__(OwnedProtocolNode)
        self.node.owner = self.owner; self.node.profile = self.owner; self.node._lease = 2
        self.node._lock = threading.RLock()
        self.node.role = 'VALIDATOR'; self.node.anchor = self.pin; self.node.settings = {}
        self.node.binary = Path('EXPLICIT_OFFLINE_SDK_LOOKUP_SEAM'); self.node._stamp = None
        self.node.node_key = public_key(301).pubkey().hex()
        self.node.member = {'host': '127.0.0.1', 'p2p_port': 51820}
        self.node._node = {}; self.node._native_resource_attempt = object()
        self.node.process_ready = lambda: True
        self.node._check_start = lambda: None
        self.node.check_broadcast_ready = lambda: None
        self.node.selected_proof = self.selected_proof
        self.node.account_witness = lambda address, *, packet=None: self.selected_proof('account', address, packet=packet)
        self.core = {'state': {'protocol': {'economics': {'next_epoch': '1'}, 'committee': {'epoch': '0'}}}}
        self.stack.enter_context(patch.object(operator, '_fresh', side_effect=lambda *args: deepcopy(self.core)))
        self.stack.enter_context(patch.object(operator, '_contract', side_effect=lambda *args: b'EXPLICIT_OFFLINE_RULES_SEAM'))
        self.controller = runtime.ProtocolRuntime(); self.controller.owner = self.owner; self.controller.node = self.node
        self.controller.accounts = {'Reward': self.account}
        self.controller.pools = {'Pool': self.book} if retain_pool else {}
        self.controller.dispatch = self.transport_dispatch
        self.transport_calls = []; self.broadcasts = []

    def selected_proof(self, kind, selector, *, packet=None):
        if kind == 'account':
            self.assertEqual(selector, self.account.public_address())
            return policy_packet(self.pin, selector, nonce=self.nonce, balance=10**12)
        if kind == 'registry': return {'test_only_registry': True}
        if kind == 'reward': return {'test_only_income': 'income:1'}
        if kind == 'receipt':
            raw = self.db.execute('SELECT core FROM protocol_cores WHERE identifier=?', (selector['block'],)).fetchone()[0]
            payment = producer.decode_core(bytes(raw), self.pin)['body']['payments'][selector['index']]
            return {'test_only_payment': wire.intent_id(pack(payment)), 'test_only_outcome': self.receipt_outcome}
        raise AssertionError('Unexpected offline lookup kind')

    def transport_dispatch(self, command, args):
        self.transport_calls.append((command, deepcopy(args)))
        if command == 'protocol.producer_open':
            raise AssertionError('Acceptance fixture must explicitly supply producer work seam')
        if command == 'protocol.relay_stop':
            self.controller._relay = self.controller._relay_session = self.controller._codec_server = None
            self.controller._relay_config = None
            return {'state': 'OFFLINE_RELAY_STOPPED'}
        if command == 'protocol.relay_start':
            config = deepcopy(args); config['base_allowed'] = config.pop('allowed_peer_keys')
            self.controller._relay_config = config
            self.controller._relay_policy = {key: config[key] for key in host.POLICY}
            self.controller._relay = SimpleNamespace(_queue=queue.Queue(), alive=lambda: True)
            self.controller._relay_session = object(); self.controller._codec_server = object()
            return {'state': 'OFFLINE_RELAY_READY'}
        if command in host.COMMANDS: return host.dispatch(self.controller, command, args)
        return self.controller._dispatch(command, args)

    def review(self, mode, **choices):
        return operator.dispatch(self.controller, 'protocol.pool_operator_review',
            {'mode': mode, 'pool': 'Pool', **choices})

    def confirm(self, review):
        return operator.dispatch(self.controller, 'protocol.pool_operator_confirm', {'review_id': review['review_id']})

    def payout(self):
        review = self.review('PAYOUT', account_profile='Reward', income_index='1')
        self.assertEqual(self.account.batch_count(), 0)
        result = self.confirm(review)
        self.assertEqual(result['payout'], '1:0')
        return self.account.original()

    def retain_core(self, payments):
        source = self.pin['genesis']['financial_dag']; signer = public_key(302)
        origin = hashlib.sha256(financial.DOMAIN + b'DAG-GENESIS\0' + pack(
            {'anchor': self.pin['genesis_hash'], 'source': financial.source_hash(source)})).hexdigest()
        body = {'created_at_ns': source['started_at_ns'], 'epoch': '1', 'genesis_hash': self.pin['genesis_hash'],
            'parents': [origin], 'payment_root': wire.payment_root(payments), 'payments': deepcopy(payments),
            'producer_key': signer.pubkey().hex(), 'rank': '1', 'schema': 'gg.financial-dag.block.v2',
            'sequence': '1', 'source_hash': financial.source_hash(source)}
        core = {'body': body, 'signature': signer.sign_message(financial.DOMAIN + b'DAG-BLOCK-SIGN-v2\0' + pack(body)).hex()}
        raw = pack(core); identifier = producer.core_id(core)
        self.db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?,?,?,?)',
            (1, identifier, signer.pubkey().hex(), 1, hashlib.sha256(raw).hexdigest(), len(raw), raw))
        return identifier

    def test_create_open_keeps_immutable_configuration_and_consumes_review(self):
        self.prepare(retain_pool=False)
        choices = {'account_profile': 'Reward', 'producer_slot': 0,
            'operator': '0x' + self.book.config['operator'], 'commission_bps': 1000}
        review = self.review('CREATE', **choices)
        target = self.budget.path / 'goldgoblins/protocol-pools' / self.owner.descriptor()['public_keys'][0] / 'Pool'
        self.assertFalse(target.exists())
        result = self.confirm(review); created = self.controller.pools['Pool']; self.addCleanup(created.close)
        self.assertEqual(result['state'], 'PROTECTED_POOL_OPEN'); expected = deepcopy(created.config)
        with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'): self.confirm(review)
        created.close(); self.controller.pools.clear()
        reopened = self.confirm(self.review('OPEN', **choices)); self.addCleanup(self.controller.pools['Pool'].close)
        self.assertEqual(reopened['config']['commission_bps'], 1000)
        self.assertEqual(self.controller.pools['Pool'].config, expected)
        with self.assertRaisesRegex(ValueError, 'IMMUTABLE_CONFIG'):
            self.review('OPEN', **{**choices, 'commission_bps': 1001})
        self.assertEqual(self.account.batch_count(), 0); self.budget.check_budget()

    def test_share_stop_preserves_route_admissions_and_originals_with_one_use(self):
        self.prepare(); raw = self.payout(); self.controller.producer = object()
        client = public_key(980).pubkey().hex()
        config = {'host': '127.0.0.1', 'port': 51830, 'base_allowed': [client], 'accept_operations': False,
            'accept_accounts': True, 'pool': None, 'producer_slot': 0, 'share_target': 'e' * 64}
        self.controller._relay_config = deepcopy(config)
        self.controller._relay = SimpleNamespace(_queue=queue.Queue(), alive=lambda: True)
        self.controller._relay_session = object(); self.controller._codec_server = object()
        saved = [None]
        def persist(node, owner, record, bundle, value, approved, denied, **options):
            saved[0] = {'body': {'relay': deepcopy(value), 'approved': approved, 'denied': denied,
                'route_intent': options['route_intent']}}
            return deepcopy(saved[0])
        with patch.object(host, '_owned', return_value=(self.node, self.owner)), \
                patch.object(host, '_read', side_effect=lambda *args: deepcopy(saved[0])), \
                patch.object(host, '_bundle', return_value=({'pin': self.pin}, None)), \
                patch.object(host, '_persist', side_effect=persist), patch.object(host, '_share', return_value={}), \
                patch.object(host.connections, 'locked', side_effect=nullcontext):
            for mode in ('SHARE', 'STOP_SHARE'):
                review = self.review(mode, **({'producer_slot': 0} if mode == 'SHARE' else {}))
                self.assertEqual(self.controller._relay_config['pool'], None if mode == 'SHARE' else 'Pool')
                result = self.confirm(review)
                self.assertEqual(result['state'], 'HOST_POLICY_SAVED')
                self.assertEqual(self.controller._relay_config['pool'], 'Pool' if mode == 'SHARE' else None)
                for field in ('host', 'port', 'base_allowed', 'accept_operations', 'accept_accounts'):
                    self.assertEqual(self.controller._relay_config[field], config[field])
                with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'): self.confirm(review)
        self.assertEqual(self.account.original(), raw); self.assertEqual(self.account.batch_count(), 1)
        self.assertEqual(self.account.payment_submission_status(raw)['state'], 'UNSENT')
        self.assertFalse(self.controller._drains); self.budget.check_budget()

    def test_submit_uses_exact_payout_and_durable_once_only_account_claim(self):
        self.prepare(); raw = self.payout(); payments = wire.decode_payment_document(raw, self.pin)
        issued = []; attempted = False
        work = SimpleNamespace(node=self.node, profile=self.owner, anchor=self.pin)
        def produce_batch(key, values, size, *, check):
            check(); self.assertEqual(values.rows(), payments); self.assertEqual(size, 5000)
            issued.append(self.retain_core(values.rows())); return [{'block': issued[0]}]
        def submit(key, *, before_broadcast, check):
            nonlocal attempted
            check(); attempted = True
            before_broadcast()
            check()
            self.assertEqual(self.account.payment_submission_status(raw)['state'], 'ATTEMPTED')
            self.broadcasts.append(issued[0]); return {'state': 'OFFLINE_TRANSPORT_ACCEPTED', 'payments_executed_asserted': False}
        work.produce_batch = Mock(side_effect=produce_batch)
        work.pending_broadcasts = Mock(side_effect=lambda key: ((issued[0], 'ATTEMPTED' if attempted else 'UNSENT'),) if issued else ())
        work.mine = Mock(return_value={'state': 'DURABLE_NETWORK_WORK'})
        work.verified_work_scope = lambda **options: nullcontext()
        work.submit_pending = Mock(side_effect=submit)
        self.controller.producer = work
        review = self.review('SUBMIT_PAYOUT', account_profile='Reward', payout='1:0', producer_slot=0)
        self.assertEqual(self.broadcasts, []); self.assertEqual(self.account.payment_submission_status(raw)['state'], 'UNSENT')
        result = self.confirm(review)
        self.assertEqual(result['state'], 'OFFLINE_TRANSPORT_ACCEPTED'); self.assertEqual(len(self.broadcasts), 1)
        calls = [args for command, args in self.transport_calls if command == 'protocol.submit_account']
        self.assertEqual(calls, [{'profile': 'Reward', 'producer_slot': 0, 'batch_number': '1', 'transactions_per_block': 5000}])
        work.mine.assert_called_once(); self.assertEqual(work.mine.call_args.kwargs['attempts'], 65536)
        with self.assertRaisesRegex(ValueError, 'PAYOUT_ALREADY_ATTEMPTED'):
            self.review('SUBMIT_PAYOUT', account_profile='Reward', payout='1:0', producer_slot=0)
        self.assertEqual(self.account.original(), raw); self.assertFalse(list(self.book._rows('PAID', '0')))
        self.assertEqual(len(self.broadcasts), 1); self.budget.check_budget()

    def test_verify_marks_paid_only_after_sdk_receipt_policy_reports_applied(self):
        self.prepare(); raw = self.payout(); payments = wire.decode_payment_document(raw, self.pin)
        self.retain_core(payments)
        rejected = self.confirm(self.review('VERIFY_PAYOUT', payout='1:0'))
        self.assertEqual(rejected['state'], 'PAYOUT_RECEIPTS_UNRESOLVED')
        self.assertFalse(list(self.book._rows('PAID', '0')))
        self.receipt_outcome = 'APPLIED'
        verified = self.confirm(self.review('VERIFY_PAYOUT', payout='1:0'))
        self.assertEqual(verified['state'], 'PAYOUT_RECEIPTS_VERIFIED')
        self.assertEqual(len(list(self.book._rows('PAID', '0'))), len(payments))
        self.assertEqual(self.book.liabilities('1')['unpaid'], [])
        self.assertEqual(self.account.original(), raw); self.assertEqual(self.broadcasts, [])
        self.budget.check_budget()


if __name__ == '__main__': unittest.main()
