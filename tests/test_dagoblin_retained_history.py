"""Retained history selection with actual SQLite locks and a pinned source."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_dagoblin_explorer as explorer, gg_dagoblin_history as history, gg_local_testnet as testnet
from backend.gg_consensus_process import NativeProofHeightUnavailable, OwnedCertificateReadDeferred, OwnedNativeRPC
from backend.gg_local_testnet_worker import LocalTestnetTopology
from backend.gg_protocol_runtime import ProtocolRuntime
from backend.gg_protocol_setup import read_public
from backend.gg_financial_wire import intent_id
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


class LiveReceiptLookupTests(unittest.TestCase):
    def test_pruned_native_height_is_distinct_from_uncommitted_height_and_other_errors(self):
        rpc = Mock(return_value={'response': {'code': 2, 'log': 'GG_HEIGHT_NOT_RETAINED', 'height': '60'}})
        node = SimpleNamespace(_rpc=rpc)
        path = '/gg/financial-dag/account-proof'
        with self.assertRaises(NativeProofHeightUnavailable):
            OwnedNativeRPC._query(node, path, 40)
        with self.assertRaises(OwnedCertificateReadDeferred) as waiting:
            OwnedNativeRPC._query(node, path, 61)
        self.assertEqual(waiting.exception.reason, 'NATIVE_APP_HEIGHT_PENDING')
        rpc.return_value['response']['log'] = 'GG_NOT_AN_ABSENT_HEIGHT'
        with self.assertRaisesRegex(ValueError, '^GG_VALIDATOR_QUERY_REJECTED$') as rejected:
            OwnedNativeRPC._query(node, path, 40)
        self.assertIs(type(rejected.exception), ValueError)

    def test_native_inclusion_preserves_the_sdk_range_error(self):
        reason = 'GG_FINANCIAL_HISTORY_INCLUSION_RANGE'
        rpc = Mock(return_value={'response': {'code': 3, 'log': reason}})
        node = SimpleNamespace(_rpc=rpc)
        cases = (('/gg/financial-dag/inclusion', reason), ('/gg/state', 'GG_VALIDATOR_QUERY_REJECTED'))
        for path, expected in cases:
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, '^' + expected + '$'):
                OwnedNativeRPC._query(node, path, 40)

    def test_live_cursor_keeps_certificate_and_verified_receipt_binding(self):
        pin = public_protocol_pin()
        state = {'height': 9, 'state_root': 'a'*64, 'financial_dag': {'blocks': '4'}}
        core = {**pin, 'state': state}
        block = 'b'*64
        payment = {'body': {'sender': public_key(101).pubkey().hex(),
                            'recipient': public_key(102).pubkey().hex(), 'amount_atomic': '9'}}
        identifier = intent_id(pack(payment))
        selected = {'payment': payment, 'context': {'block_hash': block, 'order_index': '2'},
                    'summary': {'applied': 1, 'rejected': 0, 'transactions': 1}}
        verified = {'financial_receipt_verified': True,
                    'financial_receipt': {'outcome': 'APPLIED', 'fee_atomic': '515'}}
        node = SimpleNamespace(anchor=pin, _node=object(), role='VALIDATOR', process_ready=lambda: True,
                               certified_state=lambda: core, snapshot=lambda: {'connection_state': 'CONNECTED'},
                               selected_verification=Mock(return_value=({'financial_receipt': selected}, verified)),
                               _query=Mock())
        runtime = SimpleNamespace(node=node, _cancel=SimpleNamespace(is_set=lambda: False))
        page = {'schema': 'gg.financial.history-find.v1', 'height': 9, 'state_root': 'a'*64,
                'match': None, 'next_start': '2'}
        node._query.return_value = page
        request = {'transaction_id': identifier}
        reply = explorer.query(runtime, 'transaction', request)
        self.assertEqual((reply['state'], reply['next_cursor']), ('PARTIAL', 'r:2'))
        node.selected_verification.assert_not_called()

        match = {**page, 'match': {'block': block, 'index': 0}, 'next_start': None}
        node._query.return_value = match
        reply = explorer.query(runtime, 'transaction', {**request, 'cursor': 'r:2'})
        self.assertEqual(reply['transaction']['verification'], 'SDK_VERIFIED_RECEIPT')
        node._query.assert_called_with('/gg/financial-dag/find-receipt', 9,
                                       pack({'start': '2', 'transaction_id': identifier}))
        node.selected_verification.assert_called_once_with('receipt',
            {'block': block, 'index': 0, 'transaction_id': identifier}, packet=core)

        for invalid in ({**match, 'state_root': 'c'*64}, {**page, 'next_start': '4'}):
            node._query.return_value = invalid
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_RECEIPT_SEARCH_INVALID'):
                explorer.query(runtime, 'transaction', request)
        node._query.return_value = match
        with self.assertRaisesRegex(ValueError, 'GG_SCAN_RECEIPT_INVALID'):
            explorer.query(runtime, 'transaction', {'transaction_id': 'c'*64})

    def test_busy_block_hash_read_does_not_turn_into_a_transaction_search(self):
        error = OwnedCertificateReadDeferred('BLOCK_PROOF_BUSY')
        read = SimpleNamespace(block=Mock(side_effect=error))
        with patch.object(explorer, '_transaction') as transaction:
            with self.assertRaises(OwnedCertificateReadDeferred) as yielded:
                explorer._search(read, 'a'*64, None)
        self.assertIs(yielded.exception, error)
        transaction.assert_not_called()


class PinnedPaymentReadTests(unittest.TestCase):
    def setUp(self):
        self.pin = public_protocol_pin()
        self.core = {**self.pin, 'schema': 'gg.consensus.proof.v1',
            'state': {'height': 40, 'state_root': 'a'*64, 'financial_dag': {'blocks': '1'}},
            'signed_header': {'header': {'height': '41'}, 'commit': {'block_id': {'hash': 'B'*64}}}}
        self.address = public_key(101).pubkey().hex()
        self.payment = {'body': {'sender': self.address, 'recipient': public_key(102).pubkey().hex(),
                                 'amount_atomic': '9'}}
        self.receipt = {'block_hash': 'c'*64, 'index': 0, 'transaction_id': intent_id(pack(self.payment))}
        budget = self.enterContext(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.path = budget.path/'checkpoint.json'
        self.path.write_bytes(pack(self.core))

    def selected(self, kind, selector, *, packet):
        if kind == 'account':
            return {**packet, 'financial_account': {}}, {
                'financial_account_verified': True, 'financial_account_address': selector,
                'certificate_height': '41', 'financial_account_exists': True,
                'financial_account': {'balance_atomic': '192', 'nonce': '12'}}
        self.assertEqual(selector, {'block': self.receipt['block_hash'], 'index': 0,
                                    'transaction_id': self.receipt['transaction_id']})
        proof = {'payment': self.payment, 'context': {'block_hash': self.receipt['block_hash'], 'order_index': '1'},
                 'summary': {'applied': 1, 'rejected': 0, 'transactions': 1}}
        return {**packet, 'financial_receipt': proof}, {'financial_receipt_verified': True,
                'financial_receipt': {'outcome': 'APPLIED', 'fee_atomic': '515'}}

    def runtime(self):
        runtime = ProtocolRuntime()
        runtime.node = SimpleNamespace(anchor=self.pin, _node=object(), process_ready=lambda: True,
            certified_state=Mock(side_effect=AssertionError('no latest read in a pinned query')),
            selected_verification=Mock(side_effect=self.selected))
        return runtime

    def test_account_and_receipt_return_the_same_requested_commit_from_separate_nodes(self):
        from backend.terminal_cli import parse_command

        account_node, receipt_node = self.runtime(), self.runtime()
        request = {'certificate_path': str(self.path)}
        account = account_node.dispatch('protocol.scan_account', {**request, 'address': '0x' + self.address})
        receipt_command = ':protocol.scan_receipt ' + json.dumps({**request, **self.receipt})
        receipt = receipt_node.dispatch(*parse_command(receipt_command))
        for result in (account, receipt):
            self.assertEqual((result['source'], result['certificate_height'], result['certificate_hash'],
                              result['state_root'], result['genesis_hash']),
                             ('LIVE', 41, 'b'*64, 'a'*64, self.pin['genesis_hash']))
        self.assertEqual(account['account']['balance_atomic'], '192')
        self.assertEqual(receipt['transaction']['status'], 'APPLIED')
        self.assertEqual(receipt['transaction']['fee_atomic'], '515')
        for runtime in (account_node, receipt_node):
            self.assertEqual(runtime.node.selected_verification.call_args.kwargs['packet'], self.core)
            runtime.node.certified_state.assert_not_called()

    def test_pinned_account_export_writes_only_the_detached_verified_proof(self):
        runtime = self.runtime()
        output = self.path.with_name('account.json')
        args = {'certificate_path': str(self.path), 'address': self.address, 'proof_path': str(output)}
        proof = {**self.core, 'financial_account': {}}
        with patch('backend.gg_financial_dag.verify_account', side_effect=ValueError('GG_FINANCIAL_ACCOUNT_INVALID')) as verify:
            with self.assertRaisesRegex(ValueError, 'GG_FINANCIAL_ACCOUNT_INVALID'):
                runtime.dispatch('protocol.scan_account', args)
            verify.assert_called_once_with(proof, self.pin, self.address, detached=True)
            self.assertFalse(output.exists())

        with patch('backend.gg_financial_dag.verify_account') as verify:
            result = runtime.dispatch('protocol.scan_account', args)
            verify.assert_called_once_with(proof, self.pin, self.address, detached=True)
            self.assertEqual(result['proof_export']['state'], 'EXPORTED')
            self.assertEqual(read_public(str(output)), proof)
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_PUBLIC_FILE_EXISTS'):
                runtime.dispatch('protocol.scan_account', args)
            self.assertEqual(read_public(str(output)), proof)

    def test_account_verify_keeps_absence_distinct_from_a_zero_balance(self):
        from backend import gg_protocol_setup

        pin_path = self.path.with_name('pin.json')
        pin_path.write_bytes(pack(self.pin))
        proof = {**self.core, 'financial_account': {}}
        self.path.write_bytes(pack(proof))
        command = 'protocol.account_verify'
        args = {'pin_path': str(pin_path), 'proof_path': str(self.path), 'address': '0x' + self.address}
        for account in (None, {'balance_atomic': '0', 'nonce': '1'}):
            with self.subTest(account=account), patch('backend.gg_financial_dag.verify_account', return_value={
                'financial_account': account, 'financial_account_exists': account is not None, 'state_root': 'a'*64,
            }) as verify:
                result = gg_protocol_setup.dispatch(None, command, args)
                verify.assert_called_once_with(proof, self.pin, self.address, detached=True)
                self.assertEqual((result['certificate_height'], result['certificate_hash'], result['state_root']),
                                 (41, 'b'*64, 'a'*64))
                self.assertEqual(result['account_exists'], account is not None)
                self.assertEqual((result['balance_atomic'], result['nonce']), (None, None) if account is None else ('0', '1'))
                self.assertTrue(result['account_verified'])
                self.assertFalse(result['network_liveness_asserted'])

    def test_portable_proof_uses_only_the_selected_committee_witnesses(self):
        from backend import gg_committee_history

        core = {**self.core, 'state': {**self.core['state'], 'protocol': {
            'committee': {'epoch': '0'}, 'pending_committee': {'next': {'epoch': '1'}},
        }}}
        self.path.write_bytes(pack(core))
        parent = self.path.parent/'committee'
        journal = parent/self.pin['genesis_hash']
        journal.mkdir(parents=True)
        witness = {'state': {'height': 40, 'protocol': {'pending_committee': {'next': {'epoch': '1'}}}}}
        first = journal/'0000000001.json'
        ahead = journal/'0000000002.json'
        first.write_bytes(pack(witness))
        ahead.write_bytes(b'The next epoch is outside this request')
        runtime = self.runtime()
        path = self.path.with_name('account.json')
        args = {'certificate_path': str(self.path), 'address': self.address, 'proof_path': str(path)}
        proof = {**core, 'financial_account': {}, 'committee_transitions': [witness]}
        with patch.object(gg_committee_history, 'ROOT', parent), \
                patch('backend.gg_financial_dag.verify_account') as verify:
            runtime.dispatch('protocol.scan_account', args)
            verify.assert_called_once_with(proof, self.pin, self.address, detached=True)
            self.assertEqual(read_public(str(path)), proof)
            self.assertEqual(read_public(str(self.path)), core)

            wrong_height = {**witness, 'state': {**witness['state'], 'height': 41}}
            first.write_bytes(pack(wrong_height))
            failed = path.with_name('future.json')
            with self.assertRaisesRegex(ValueError, 'GG_COMMITTEE_HISTORY_RECORD'):
                runtime.dispatch('protocol.scan_account', {**args, 'proof_path': str(failed)})
            self.assertFalse(failed.exists())

            first.unlink()
            with self.assertRaisesRegex(ValueError, 'GG_COMMITTEE_HISTORY_GAP'):
                runtime.dispatch('protocol.scan_account', {**args, 'proof_path': str(failed)})
            self.assertFalse(failed.exists())
            verify.assert_called_once()

    def test_pinned_read_rejects_a_foreign_genesis_and_substituted_proof(self):
        runtime = self.runtime()
        request = {'certificate_path': str(self.path), 'address': self.address}
        self.path.write_bytes(pack({**self.core, 'genesis_hash': 'd'*64}))
        with self.assertRaisesRegex(ValueError, '^GG_SCAN_CHECKPOINT$'):
            runtime.dispatch('protocol.scan_account', request)
        runtime.node.selected_verification.assert_not_called()

        self.path.write_bytes(pack(self.core))
        alternate = {**self.core, 'state': {**self.core['state'], 'state_root': 'e'*64}}
        runtime.node.selected_verification.side_effect = lambda kind, selector, **_: self.selected(kind, selector, packet=alternate)
        with self.assertRaisesRegex(ValueError, 'GG_SCAN_CHECKPOINT_MISMATCH'):
            runtime.dispatch('protocol.scan_account', request)
        export = self.path.with_name('receipt.json')
        with self.assertRaisesRegex(ValueError, 'GG_SCAN_CHECKPOINT_MISMATCH'):
            runtime.dispatch('protocol.scan_receipt', {**self.receipt, 'certificate_path': str(self.path),
                                                       'proof_path': str(export)})
        self.assertFalse(export.exists())

    def test_unavailable_live_pin_uses_only_matching_retained_base_or_reports_unavailable(self):
        runtime = self.runtime()
        runtime.node.selected_verification.side_effect = NativeProofHeightUnavailable()
        args = {'certificate_path': str(self.path), 'address': self.address}
        retained = {**self.core, 'committee_transitions': []}

        def selected(kind, selector, *, packet):
            self.assertIs(packet, retained)
            return self.selected(kind, selector, packet=packet)

        saved = SimpleNamespace(anchor=self.pin, _node=object(), retained=True,
            certified_state=lambda: retained, process_ready=lambda: True, selected_verification=Mock(side_effect=selected))
        with patch.object(history, 'open_history', return_value=saved) as read:
            result = runtime.dispatch('protocol.scan_account', args)
            self.assertEqual((result['source'], result['certificate_hash']), ('RETAINED', 'b'*64))
            self.assertEqual(read.call_args.kwargs, {'checkpoint': self.core})
            saved.selected_verification.assert_called_once()

            read.return_value = None
            self.assertEqual(runtime.dispatch('protocol.scan_account', args)['state'], 'UNAVAILABLE')
            runtime.node.certified_state.assert_not_called()

            read.return_value = saved
            saved.certified_state = lambda: {**retained, 'state': {**retained['state'], 'state_root': 'e'*64}}
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_CHECKPOINT_MISMATCH'):
                runtime.dispatch('protocol.scan_account', args)
            saved.selected_verification.assert_called_once()

    def test_genesis_pin_never_uses_abci_height_zero_as_latest(self):
        runtime = self.runtime()
        genesis = {**self.core, 'state': {**self.core['state'], 'height': 0},
            'signed_header': {**self.core['signed_header'], 'header': {'height': '1'}}}
        self.path.write_bytes(pack(genesis))
        with patch.object(history, 'open_history', return_value=None) as read:
            result = runtime.dispatch('protocol.scan_account', {'certificate_path': str(self.path), 'address': self.address})
            self.assertEqual(result['state'], 'UNAVAILABLE')
            self.assertEqual(read.call_args.kwargs, {'checkpoint': genesis})
        runtime.node.selected_verification.assert_not_called()
        runtime.node.certified_state.assert_not_called()


class RetainedHistorySelectionTests(unittest.TestCase):
    def test_hash_locator_requires_a_decreasing_cursor_or_exact_receipt_locator(self):
        saved = history.SavedHistory.__new__(history.SavedHistory)
        payment_id = 'a'*64
        empty = {'schema': 'gg.financial.history-find.v1', 'match': None, 'next_start': None}
        match = {'block': 'b'*64, 'index': 0, 'receipt': {}}
        with patch.object(saved, '_call') as read:
            for reply, expected in ((empty, (None, None)), (dict(empty, next_start='8'), (None, '8')),
                                    (dict(empty, match=match), (match, None))):
                read.return_value = reply
                self.assertEqual(saved.transaction_locator(payment_id, 10), expected)
                read.assert_called_with('find', {'transaction_id': payment_id, 'start': '10'})
            for malformed in (dict(empty, next_start='10'), dict(empty, next_start='01'),
                              dict(empty, next_start=9), dict(empty, next_start='8', match=match),
                              dict(empty, match=dict(match, index=False)), dict(empty, match=dict(match, receipt=[])),
                              dict(empty, match=dict(match, block='x'))):
                read.return_value = malformed
                with self.subTest(reply=malformed), self.assertRaisesRegex(ValueError, 'GG_SCAN_RETAINED_RESULT'):
                    saved.transaction_locator(payment_id, 10)

    def test_account_read_uses_detached_verification_against_saved_certificate(self):
        pin = public_protocol_pin()
        address = public_key(101).pubkey().hex()
        account = {'address': address, 'balance_atomic': '1200', 'nonce': '9'}
        witness = {'proof': {'address': address}}
        core = {**pin, 'state': {'height': 9, 'financial_dag': {'blocks': '4'}}}
        node = object.__new__(history.SavedHistory)
        node.certificate, node.anchor = core, pin
        node.binary, node.stamp = Path('verified-native'), (7, 8)
        node._node = object()
        node._call = Mock(return_value=witness)
        runtime = ProtocolRuntime()
        response = {'financial_account': account, 'financial_account_address': address,
                    'financial_account_exists': True, 'financial_account_verified': True,
                    'certificate_height': 10}
        with patch.object(history, 'open_history', return_value=node), \
                patch('backend.gg_financial_dag.verify_account', return_value=response) as verify:
            result = runtime.dispatch('protocol.scan_account', {'address': '0x' + address})
            self.assertEqual((result['source'], result['certificate_height']), ('RETAINED', 10))
            self.assertEqual(result['account'], {**account, 'address': '0x' + address,
                'exists': True, 'balance': '0.0012', 'verification': 'SDK_VERIFIED_ACCOUNT'})
            node._call.assert_called_once_with('account', {'address': address})
            verify.assert_called_once_with({**core, 'financial_account': witness, 'expected_financial_account': address},
                pin, address, binary=node.binary, stamp=node.stamp, detached=True)
            verify.return_value = {**response, 'certificate_height': 11}
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_ACCOUNT_INVALID'):
                runtime.dispatch('protocol.scan_account', {'address': address})

    def test_cli_exports_only_the_selected_verified_receipt_and_preserves_existing_file(self):
        runtime = ProtocolRuntime()
        runtime.stop_node()
        pin = public_protocol_pin()
        core = {**pin, 'state': {'height': 9, 'financial_dag': {'blocks': '1'}}}
        block = 'c'*64
        payment = {'body': {'sender': public_key(101).pubkey().hex(),
                            'recipient': public_key(102).pubkey().hex(), 'amount_atomic': '9'}}
        identifier = intent_id(pack(payment))
        selector = {'block': block, 'index': 0, 'transaction_id': identifier}
        leaf = {'outcome': 'APPLIED', 'fee_atomic': '515'}
        proof = {**core, 'expected_financial_receipt': selector,
                 'financial_receipt': {'payment': payment, 'context': {'block_hash': block, 'order_index': '1'},
                                       'summary': {'applied': 1, 'rejected': 0, 'transactions': 1}}}
        verified = {'financial_receipt_verified': True, 'financial_receipt': leaf}
        saved = SimpleNamespace(anchor=pin, _node=object(), retained=True, process_ready=lambda: True,
                                certified_state=lambda: core, selected_verification=lambda *_args, **_kw: (proof, verified))
        fields = {'block_hash': block, 'index': 0, 'transaction_id': identifier}
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch, \
                patch.object(history, 'open_history', return_value=saved):
            path = scratch.path/'kvitto.json'
            row = runtime.dispatch('protocol.scan_receipt', fields)
            self.assertNotIn('proof_export', row)
            self.assertNotIn('financial_receipt', row)
            args = {**fields, 'proof_path': str(path)}
            exported = runtime.dispatch('protocol.scan_receipt', args)
            self.assertEqual(exported['proof_export']['state'], 'EXPORTED')
            original = path.read_bytes()
            self.assertEqual(read_public(str(path)), proof)
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_PUBLIC_FILE_EXISTS'):
                runtime.dispatch('protocol.scan_receipt', args)
            self.assertEqual(path.read_bytes(), original)

            rejected = scratch.path/'rejected.json'
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_RECEIPT_INVALID'):
                runtime.dispatch('protocol.scan_receipt', {**args, 'transaction_id': 'd'*64, 'proof_path': str(rejected)})
            self.assertFalse(rejected.exists())

            def source_change(*_args, **_kw):
                runtime.request_stop()
                return proof, verified

            saved.selected_verification = source_change
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_SOURCE_CHANGED'):
                runtime.dispatch('protocol.scan_receipt', {**args, 'proof_path': str(rejected)})
            self.assertFalse(rejected.exists())

            saved.retained = False
            saved.snapshot = lambda: {'connection_state': 'CONNECTED'}
            saved.selected_verification = lambda *_args, **_kw: (proof, verified)
            runtime.node = saved
            runtime._cancel.clear()
            with patch('backend.gg_protocol_setup.verify_detached_receipt', side_effect=ValueError('GG_FINANCIAL_RECEIPT_INVALID')) as detach:
                with self.assertRaisesRegex(ValueError, 'GG_FINANCIAL_RECEIPT_INVALID'):
                    runtime.dispatch('protocol.scan_receipt', {**args, 'proof_path': str(rejected)})
                detach.assert_called_once_with(proof, pin, identifier)
            self.assertFalse(rejected.exists())
            runtime.node = None

    def test_saved_rotated_certificate_requires_detached_proof_of_the_exact_same_header(self):
        pin = public_protocol_pin()
        bare = {**pin, 'schema': 'gg.consensus.proof.v1', 'signed_header': {'header': {'height': '41'}},
                'state': {'height': 40, 'protocol': {'committee': {'epoch': '1'}}}}
        complete = {**bare, 'committee_transitions': [{'fixture_transition': 1}]}
        binary = Path('installed-native-verifier.exe')
        bad_proof = ValueError('GG_CONSENSUS_CERTIFICATE_INVALID')
        with patch.object(history.native, '_installed_binary', return_value=binary), \
                patch.object(history.native, '_validate_binary_at', return_value=(1, 2)), \
                patch.object(history.native, '_verify_public', side_effect=[bad_proof, {}]) as verify, \
                patch.object(history.SavedHistory, '_call', return_value=complete) as read:
            result = history.SavedHistory(Path('existing'), pin, bare, time.monotonic()+10)
            self.assertEqual(result.certified_state(), complete)
            self.assertEqual(verify.call_count, 2)
            verify.assert_called_with(complete, binary, (1, 2), detached=True)
            read.assert_called_once_with('certificate', None)

            verify.reset_mock()
            verify.side_effect = [bad_proof]
            read.return_value = {**complete, 'state': {**bare['state'], 'height': 41}}
            with self.assertRaisesRegex(ValueError, 'GG_CONSENSUS_CERTIFICATE_INVALID'):
                history.SavedHistory(Path('existing'), pin, bare, time.monotonic()+10)
            verify.assert_called_once_with(bare, binary, (1, 2), detached=True)

            verify.side_effect = [bad_proof]
            read.reset_mock()
            with self.assertRaisesRegex(ValueError, 'GG_CONSENSUS_CERTIFICATE_INVALID'):
                history.SavedHistory(Path('existing'), pin, complete, time.monotonic()+10)
            read.assert_not_called()

    def test_inclusion_page_requires_the_requested_positions_and_complete_sdk_span(self):
        saved=history.SavedHistory.__new__(history.SavedHistory)
        saved.certificate={'state':{'height':240,'state_root':'a'*64,
                                    'financial_dag':{'blocks':'13'}}}
        reply={'schema':'gg.financial.history-inclusion.v1','height':240,'state_root':'a'*64,
            'blocks':[
                {'index':'12','block':'b'*64,'height':39,'time_ns':'390','applied':83,'rejected':0,'producer_key':'e'*64},
                {'index':'13','block':'c'*64,'height':41,'time_ns':'410','applied':14,'rejected':1},
            ],
            'sdk_window':[
                {'height':39,'time_ns':'390','kind':'FINANCIAL_DAG','dag_blocks':2,'operations':0},
                {'height':40,'time_ns':'400','kind':'EMPTY','dag_blocks':0,'operations':0},
                {'height':41,'time_ns':'410','kind':'FINANCIAL_DAG','dag_blocks':1,'operations':0},
            ]}
        with patch.object(saved,'_call',return_value=reply) as read:
            self.assertEqual(saved.inclusion_page(12,4,include_sdk_window=True),
                {'blocks':reply['blocks'],'sdk_window':reply['sdk_window']})
            read.assert_called_once_with('inclusion',{'start':'12','limit':4,'include_sdk_window':True})

        for change in ('short page','wrong position','duplicate block','reversed times',
                       'missing sdk height','mismatched sdk time','extra dag package','invalid producer key'):
            with self.subTest(change=change):
                result=deepcopy(reply)
                blocks, window = result['blocks'], result['sdk_window']
                if change=='short page':blocks.pop()
                elif change=='wrong position':blocks[1]['index']='14'
                elif change=='duplicate block':blocks[1]['block']=blocks[0]['block']
                elif change=='reversed times':blocks[1]['time_ns']='389'
                elif change=='missing sdk height':window.pop(1)
                elif change=='mismatched sdk time':window[0]['time_ns']='389'
                elif change=='invalid producer key':blocks[0]['producer_key']=None
                else:window[1].update(kind='FINANCIAL_DAG',dag_blocks=1)
                with patch.object(saved,'_call',return_value=result):
                    with self.assertRaisesRegex(ValueError,'GG_SCAN_RETAINED_RESULT'):
                        saved.inclusion_page(12,4,include_sdk_window=True)

    def test_inclusion_page_requires_routes_bound_to_the_requested_wallet_order(self):
        saved=history.SavedHistory.__new__(history.SavedHistory)
        saved.certificate={'state':{'height':240,'state_root':'a'*64,'financial_dag':{'blocks':'12'}}}
        wallets=['b'*64,'c'*64]
        block={'index':'12','block':'d'*64,'height':39,'time_ns':'390','applied':4,'rejected':2,
               'applied_routes':[[0,3],[1,0]]}
        reply={'schema':'gg.financial.history-inclusion.v1','height':240,'state_root':'a'*64,
               'route_wallets':wallets,'blocks':[block]}
        with patch.object(saved,'_call',return_value=reply) as read:
            self.assertEqual(saved.inclusion_page(12,1,route_wallets=wallets),
                             {'blocks':[block],'route_wallets':wallets})
            read.assert_called_once_with('inclusion',{'start':'12','limit':1,'route_wallets':wallets})
        invalid_routes=([[0,4],[1,0]],[[0,True],[1,0]],[[1,3],[0,0]],[[0,3]],None)
        for changed in [dict(reply, route_wallets=wallets[::-1]),
                        *(dict(reply,blocks=[dict(block,applied_routes=value)]) for value in invalid_routes)]:
            with self.subTest(changed=changed), patch.object(saved,'_call',return_value=changed):
                with self.assertRaisesRegex(ValueError,'GG_SCAN_RETAINED_RESULT'):
                    saved.inclusion_page(12,1,route_wallets=wallets)

    def test_cli_exports_one_pinned_inclusion_page_without_overwriting_or_saving_failed_reads(self):
        from backend.terminal_cli import parse_command

        runtime = ProtocolRuntime()
        runtime.stop_node()
        pin = public_protocol_pin()
        state = {'height': 40, 'state_root': 'a'*64, 'financial_dag': {'blocks': '1'}}
        core = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': state,
                'signed_header': {'header': {'height': '41'}, 'commit': {'block_id': {'hash': 'B'*64}}}}
        block = {'index': '1', 'block': 'c'*64, 'height': 39, 'time_ns': '390', 'applied': 1, 'rejected': 0}
        header = {'height': 39, 'time_ns': '390', 'kind': 'FINANCIAL_DAG', 'dag_blocks': 1, 'operations': 0}
        reply = {'schema': 'gg.financial.history-inclusion.v1', 'height': 40, 'state_root': 'a'*64,
                 'blocks': [block], 'sdk_window': [header]}
        saved = history.SavedHistory.__new__(history.SavedHistory)
        saved.anchor = pin
        saved.certificate = core
        saved._node = object()
        saved._call = Mock(return_value=reply)
        command = 'protocol.scan_inclusion'
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch, \
                patch.object(history, 'open_history', return_value=saved) as open_history:
            certificate = scratch.path/'window-end.json'
            certificate.write_bytes(pack(core))
            path = scratch.path/'page.json'
            args = {'start': '1', 'limit': 1, 'include_sdk_window': True, 'page_path': str(path)}
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_INCLUSION_CERTIFICATE'):
                runtime.dispatch(command, args)
            open_history.assert_not_called()
            self.assertFalse(path.exists())

            args['certificate_path'] = str(certificate)
            response = runtime.dispatch(*parse_command(':' + command + ' ' + json.dumps(args)))
            self.assertEqual(response.pop('page_export')['state'], 'EXPORTED')
            self.assertEqual(read_public(str(path)), response)
            self.assertEqual((response['source'], response['certificate_hash'], response['sdk_window']),
                             ('RETAINED', 'b'*64, [header]))
            self.assertEqual(open_history.call_args.kwargs['checkpoint'], core)
            saved._call.assert_called_once_with('inclusion', {'start': '1', 'limit': 1, 'include_sdk_window': True})
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_PUBLIC_FILE_EXISTS'):
                runtime.dispatch(command, args)
            self.assertEqual(path.read_bytes(), original)

            bad_path = scratch.path/'bad-page.json'
            saved._call.return_value = {**reply, 'state_root': 'd'*64}
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_RETAINED_RESULT'):
                runtime.dispatch(command, {**args, 'page_path': str(bad_path)})
            self.assertFalse(bad_path.exists())

    def test_protocol_proof_exports_the_current_certificate_without_overwriting(self):
        pin = public_protocol_pin()
        packet = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': {'height': 39}, 'signed_header': {}}
        runtime = ProtocolRuntime()
        runtime.node = SimpleNamespace(certified_state=lambda: packet, process_ready=lambda: True,
                                       binary=Path('installed-native-verifier.exe'), _stamp=(1, 2))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch, \
                patch.object(history.native, '_verify_public') as verify:
            path = scratch.path / 'window-end.json'
            args = {'kind': 'certificate', 'path': str(path)}
            self.assertEqual(runtime.dispatch('protocol.proof', args), packet)
            verify.assert_called_once_with(packet, runtime.node.binary, runtime.node._stamp, detached=True)
            self.assertEqual(read_public(str(path)), packet)
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_PUBLIC_FILE_EXISTS'):
                runtime.dispatch('protocol.proof', args)
            self.assertEqual(read_public(str(path)), packet)
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CERTIFICATE_SELECTOR'):
                runtime.dispatch('protocol.proof', {**args, 'selector': '1'})

    def test_ready_node_without_contact_prefers_history_for_its_pinned_chain(self):
        pin = public_protocol_pin()
        source = SimpleNamespace(anchor=pin, process_ready=lambda: True,
            snapshot=lambda: {'connection_state': 'UNOBSERVED'})
        runtime = SimpleNamespace(node=source, _cancel=SimpleNamespace(is_set=lambda: False))
        saved = object()
        request = {'query': '446'}
        with patch.object(history, 'open_history', return_value=saved) as open_history, \
                patch.object(explorer, '_query_node') as read:
            self.assertIs(explorer.query(runtime, 'search', request), read.return_value)
            chain, deadline = open_history.call_args.args
            self.assertEqual(chain, pin['genesis_hash'])
            read.assert_called_once_with(runtime, saved, source, 'search', request, {}, deadline, 0)
            open_history.return_value = None
            read.reset_mock()
            self.assertIs(explorer.query(runtime, 'search', request), read.return_value)
            self.assertIs(read.call_args.args[1], source)
            source.snapshot = lambda: {'connection_state': 'CONNECTED'}
            open_history.reset_mock()
            read.reset_mock()
            self.assertIs(explorer.query(runtime, 'search', request), read.return_value)
            self.assertIs(read.call_args.args[1], source)
            open_history.assert_not_called()

    def test_inclusion_routes_to_retained_history_and_keeps_the_requested_certificate(self):
        pin = public_protocol_pin()
        source = SimpleNamespace(anchor=pin, process_ready=lambda: True,
            snapshot=lambda: {'connection_state': 'CONNECTED'})
        runtime = SimpleNamespace(node=source, _cancel=SimpleNamespace(is_set=lambda: False))
        checkpoint = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': {}, 'signed_header': {}}
        request = {'start': '446', 'certificate_path': 'window-end.json'}
        with patch.object(history, 'open_history') as open_history, \
                patch('backend.gg_protocol_setup.read_public', return_value={**checkpoint, 'financial_block': {}}), \
                patch.object(explorer, '_query_node') as read:
            self.assertIs(explorer.query(runtime, 'inclusion', request), read.return_value)
            chain, deadline = open_history.call_args.args
            self.assertEqual(chain, pin['genesis_hash'])
            self.assertEqual(open_history.call_args.kwargs, {'checkpoint': checkpoint})
            read.assert_called_once_with(runtime, open_history.return_value, source, 'inclusion', request, {}, deadline, 0)
            source.anchor = {**pin, 'genesis_hash': 'f'*64}
            open_history.reset_mock()
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_INCLUSION_CERTIFICATE'):
                explorer.query(runtime, 'inclusion', request)
            open_history.assert_not_called()

    def test_inclusion_uses_running_owned_node_with_the_requested_certificate(self):
        from backend.gg_protocol_node import OwnedProtocolNode

        pin = public_protocol_pin()
        source = object.__new__(OwnedProtocolNode)
        source.anchor = pin
        source.process_ready = Mock(return_value=True)
        runtime = SimpleNamespace(node=source, _connection_generation=4)
        checkpoint = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': {}, 'signed_header': {}}
        request = {'start': '446', 'certificate_path': 'window-end.json'}
        with patch('backend.gg_protocol_setup.read_public', return_value=checkpoint), \
                patch.object(history, 'open_history') as open_history, \
                patch.object(explorer, '_query_node') as read:
            self.assertIs(explorer.query(runtime, 'inclusion', request), read.return_value)
            self.assertEqual(read.call_args.args[:5], (runtime, source, source, 'inclusion', request))
            self.assertEqual(read.call_args.args[7], 4)
            self.assertEqual(read.call_args.kwargs, {'checkpoint': checkpoint})
            open_history.assert_not_called()

    def test_unavailable_live_history_can_fallback_but_certificate_failure_cannot(self):
        from backend.gg_consensus_process import NativeLiveHistoryUnavailable
        from backend.gg_protocol_node import OwnedProtocolNode

        pin = public_protocol_pin()
        source = object.__new__(OwnedProtocolNode)
        source.anchor = pin
        source.process_ready = Mock(return_value=True)
        runtime = SimpleNamespace(node=source, _cancel=SimpleNamespace(is_set=lambda: False))
        checkpoint = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': {}, 'signed_header': {}}
        request = {'start': '446', 'certificate_path': 'window-end.json'}
        saved_result = {'source': 'RETAINED'}
        with patch('backend.gg_protocol_setup.read_public', return_value=checkpoint), \
                patch.object(history, 'open_history') as open_history, \
                patch.object(explorer, '_query_node', side_effect=[NativeLiveHistoryUnavailable(), saved_result]) as read:
            self.assertIs(explorer.query(runtime, 'inclusion', request), saved_result)
            self.assertEqual(open_history.call_args.kwargs, {'checkpoint': checkpoint})
            self.assertIs(read.call_args.args[1], open_history.return_value)
            open_history.reset_mock()
            read.side_effect = ValueError('GG_FINANCIAL_LIVE_HISTORY_CERTIFICATE')
            with self.assertRaisesRegex(ValueError, 'GG_FINANCIAL_LIVE_HISTORY_CERTIFICATE'):
                explorer.query(runtime, 'inclusion', request)
            open_history.assert_not_called()

    def test_explicit_journal_never_switches_to_a_connected_source(self):
        source = SimpleNamespace(anchor=public_protocol_pin(), process_ready=lambda: True,
            snapshot=lambda: {'connection_state': 'CONNECTED'})
        runtime = SimpleNamespace(node=source, _cancel=SimpleNamespace(is_set=lambda: False))
        args = {'query': '526', 'testnet_root': str(Path(tempfile.gettempdir()).resolve())}
        with patch.object(history, 'open_history', return_value=None) as open_history, \
                patch.object(explorer, '_query_node') as read:
            self.assertEqual(explorer.query(runtime, 'search', args)['state'], 'UNAVAILABLE')
            self.assertEqual(open_history.call_args.args[0], None)
            self.assertEqual(open_history.call_args.kwargs, {'testnet_root': args['testnet_root']})
            read.assert_not_called()

    def test_disconnect_keeps_saved_reads_available_and_changes_invalidate_inflight_reads(self):
        runtime = ProtocolRuntime()
        runtime.stop_node()
        self.assertTrue(runtime._cancel.is_set())
        self.assertIsNone(runtime.node)
        pin = public_protocol_pin()
        packet = {**pin, 'state': {'height': 9, 'financial_dag': {'blocks': '0'}}}
        saved = SimpleNamespace(anchor=pin, _node=object(), process_ready=lambda: True,
                                certified_state=lambda: packet)

        def change_generation(*_args, **_kwargs):
            runtime.request_stop()
            return saved

        with patch.object(history, 'open_history', return_value=saved) as open_history:
            result = runtime.dispatch('protocol.scan_overview', {})
            self.assertEqual((result['state'], result['source'], result['certificate_height']),
                             ('READY', 'RETAINED', 10))
            open_history.side_effect = change_generation
            with self.assertRaisesRegex(ValueError, 'GG_SCAN_SOURCE_CHANGED'):
                runtime.dispatch('protocol.scan_overview', {})

    def test_busy_validator_uses_the_highest_retained_certificate_for_the_same_pin(self):
        pin = public_protocol_pin()
        names = ['ValidatorA', 'ValidatorB', 'ValidatorC', 'ValidatorD']
        chain = pin['genesis_hash']
        manifest = {'genesis_hash': chain, 'nodes': [{'validator': name} for name in names]}
        view = {'parallel_dag': {'environment': 'TESTNET', 'genesis_hash': chain,
            'protocol_network': {'node_role': 'VALIDATOR', 'native_profile': names[0],
                'local_testnet_validator_index': 0}}}
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            public = scratch.path / 'public'
            public.mkdir()
            (public / 'pin.json').write_bytes(history.pack(pin))
            (scratch.path / 'topology.json').write_bytes(history.pack(manifest))
            testnet.atomic_json(scratch.path / 'workspace.json',
                {'schema': 'gg.local-testnet.workspace.v1', 'environment': 'TESTNET', 'host': '127.0.0.1'})
            validators = scratch.path / 'data' / 'goldgoblins' / 'consensus-validators'
            databases = []
            for name, height in zip(names, (40, 35, 39, 36)):
                profile = validators / name
                (profile / 'native' / 'gg-financial-dag.leveldb').mkdir(parents=True)
                packet = {**pin, 'schema': 'gg.consensus.proof.v1', 'state': {'height': height, 'state_root': 'a'*64},
                    'signed_header': {'header': {'height': str(height+1)}, 'commit': {'block_id': {'hash': 'b'*64}}}}
                if height == 39:
                    # Structural fixture. The detached verifier receives the
                    # original transition list and decides whether it is valid.
                    packet['committee_transitions'] = [{'fixture_transition': height}]
                database = profile / 'validator.sqlite3'
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute('CREATE TABLE state (id INTEGER PRIMARY KEY, record BLOB)')
                    db.execute('INSERT INTO state VALUES (1, ?)', (json.dumps({'body': {'certificate': packet, 'fault': ''}}),))
                databases.append(database)
            with closing(sqlite3.connect(databases[0])) as writer, \
                    patch.object(testnet, 'ROOT', scratch.path), \
                    patch.object(LocalTestnetTopology, '_load', return_value=manifest), \
                    patch('backend.gg_protocol_connections.read_catalog', return_value={'connections': []}), \
                    patch('backend.local_node_observation.source_reader') as reader, \
                    patch.object(history, 'SavedHistory') as verified:
                writer.execute('BEGIN EXCLUSIVE')
                reader.return_value.view.return_value = view
                with self.assertRaises(sqlite3.OperationalError) as busy:
                    history._stored_certificate(databases[0], pin)
                self.assertEqual(busy.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
                deadline = time.monotonic()+8
                self.assertIs(history.open_history(chain, deadline), verified.return_value)
                root, anchor, certificate, deadline_used = verified.call_args.args
                self.assertEqual(root, validators / names[2] / 'native')
                self.assertEqual(anchor, pin)
                self.assertEqual(certificate['state']['height'], 39)
                self.assertEqual(certificate['committee_transitions'], [{'fixture_transition': 39}])
                self.assertEqual(deadline_used, deadline)
                with patch.object(testnet, 'ROOT', scratch.path / 'outside'), \
                        patch('backend.gg_protocol_connections.read_catalog', side_effect=AssertionError('default catalog')), \
                        patch('backend.local_node_observation.source_reader', side_effect=AssertionError('default source')):
                    self.assertIs(history.open_history(chain, deadline, testnet_root=str(scratch.path)), verified.return_value)
                    verified.assert_called_with(root, anchor, certificate, deadline)
                    with self.assertRaisesRegex(ValueError, 'GG_SCAN_RETAINED_WRONG_CHAIN'):
                        history.open_history('f'*64, deadline, testnet_root=str(scratch.path))
                verified.reset_mock()
                checkpoint = {**certificate, 'state': {**certificate['state'], 'height': 37},
                    'signed_header': {**certificate['signed_header'], 'header': {'height': '38'}}}
                self.assertIs(history.open_history(chain, deadline, checkpoint=checkpoint), verified.return_value)
                verified.assert_called_with(root, anchor, checkpoint, deadline)
                future = {**certificate, 'state': {**certificate['state'], 'height': 99},
                    'signed_header': {**certificate['signed_header'], 'header': {'height': '100'}}}
                with self.assertRaisesRegex(ValueError, 'GG_SCAN_RETAINED_CERTIFICATE_READ'):
                    history.open_history(chain, deadline, checkpoint=future)
                self.assertEqual(verified.call_count, 1)
                verified.reset_mock()
                verified.side_effect = [ValueError('GG_CONSENSUS_CERTIFICATE_INVALID'), verified.return_value]
                self.assertIs(history.open_history(chain, deadline), verified.return_value)
                checked = [call.args[0] for call in verified.call_args_list[-2:]]
                self.assertEqual(checked, [validators / names[2] / 'native', validators / names[3] / 'native'])
                verified.side_effect = None
                databases[3].write_bytes(b'invalid database')
                self.assertIs(history.open_history(chain, deadline), verified.return_value)
                self.assertEqual(verified.call_args.args[0], validators / names[2] / 'native')
                for damaged in databases[1:3]:
                    damaged.write_bytes(b'invalid database')
                with self.assertRaisesRegex(ValueError, 'GG_SCAN_RETAINED_CERTIFICATE_READ'):
                    history.open_history(chain, deadline)
                self.assertEqual(verified.call_count, 3)
