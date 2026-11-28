"""Bounded offline participation acceptance with real protected local profiles.

SDK proofs, the installed-build receipt, clock and final transport are explicit
seams. No native node, network or application is started. Local signatures,
proposal files, fee originals, work and durable submission guards remain real.
"""
from contextlib import ExitStack
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from backend import gg_consensus_profile as validators
from backend import gg_financial_account as accounts, gg_financial_dag as financial
from backend import gg_financial_protocol as protocol, gg_node_store as nodes
from backend import gg_financial_wire as wire
from backend import gg_protocol_connections as connections
from backend import gg_protocol_operations as operations
from backend import gg_protocol_participation as participation
from backend import gg_protocol_runtime as runtime, gg_protocol_setup as setup
from backend import gg_protocol_upgrade as upgrade, portable_wallet_vault as vault
from backend.gg_node_store import pack, unpack
from backend.gg_protocol_node import OwnedProtocolNode
from backend.test_artifact_budget import ArtifactBudget
from tests.test_durable_node_store import configuration
from tests.test_financial_account import account_policy, policy_packet
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


class ParticipationAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-participation-acceptance-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for module, name in ((nodes, 'nodes'), (accounts, 'accounts'), (validators, 'validators')):
            self.stack.enter_context(patch.object(module, 'ROOT', self.budget.path / name))
        self.stack.enter_context(vault.session('PUBLIC disposable participation acceptance fixture'))
        self.profiles = []
        self.addCleanup(lambda: [item.close() for item in reversed(self.profiles)])
        self.owner = nodes.NodeProfile.create('Owner', configuration())
        self.profiles.append(self.owner)
        self.binary = Path('PUBLIC-offline-SDK-seam')
        self.wallet = accounts.AccountProfile.create('Wallet', label='Public acceptance wallet', binary=self.binary)
        self.profiles.append(self.wallet)
        self.validator = validators.ValidatorProfile.create_for_protocol(
            'Validator', self.owner, label='Public acceptance validator', p2p_port=22101, account=self.wallet)
        self.profiles.append(self.validator)
        member = {**self.validator.public_invite()['body'], 'power': '1'}
        self.pin = public_protocol_pin(member, reward_account=self.wallet.public_address())
        self.validator.bind_protocol(self.pin, account=self.wallet)
        self.nonce = 0
        self.core = policy_packet(self.pin, self.wallet.public_address(), height=20, balance=10**12)
        self.core.pop('expected_financial_account')
        self.core.pop('financial_account')
        self.core['signed_header']['header']['time'] = '2023-11-14T22:13:32Z'
        self.core['state']['financial_dag'] = {'checkpoint': '0'}
        self.core['state']['protocol'] = {
            'committee': deepcopy(self.pin['genesis']['protocol']['committee']),
            'pending_committee': None, 'upgrade': None,
            'economics': {'next_epoch': '1', 'rules_hash': 'b' * 64},
            'work_anchor_height': '10', 'work_anchor_root': 'c' * 64,
            'time_ns': '1700000012000000000',
        }
        self.stack.enter_context(patch('time.time_ns', return_value=1700000012000000000))
        self.stack.enter_context(patch.object(financial, 'verify_account', side_effect=account_policy))
        self.sdk = self.stack.enter_context(patch.object(protocol, 'verify_selected', side_effect=self.sdk_proof))
        self.stack.enter_context(patch.object(upgrade, 'verified_source_commitment', return_value='a' * 64))
        self.node = OwnedProtocolNode.__new__(OwnedProtocolNode)
        self.node.owner = self.owner
        self.node.profile = self.validator
        self.node.anchor = self.pin
        self.node.binary = self.binary
        self.node._stamp = None
        self.node._node = {}
        self.node._lease = object()
        self.node._native_resource_attempt = object()
        self.node.settings = {}
        self.node.role = 'VALIDATOR'
        self.node.node_key = self.validator.native_signers()[1].pubkey().hex()
        self.node.process_ready = lambda: True
        self.node._check_start = lambda: None
        self.node.check_broadcast_ready = lambda: True
        self.node.certified_state = lambda: self.core
        self.node.certified_live_state = self.node.certified_state
        self.node.selected_proof = self.selected_proof
        self.sent = []
        self.node._rpc = Mock(side_effect=self.transport)
        self.app = runtime.ProtocolRuntime()
        self.app.owner = self.owner
        self.app.node = self.node
        self.app.accounts[self.wallet.name] = self.wallet
        self.app.validators[self.validator.name] = self.validator

    def sdk_proof(self, packet, trust, **options):
        self.assertEqual(trust, self.pin)
        self.assertEqual(options.get('binary'), self.node.binary)
        self.assertIs(options.get('stamp'), self.node._stamp)
        if 'registry' in options:
            self.assertEqual(packet['selected_registry'], options['registry'])
            return {'financial_registry_exists': False}
        return {'verified': True}

    def selected_proof(self, kind, selector, *, packet=None):
        core = self.core if packet is None else packet
        if kind == 'account':
            value = policy_packet(self.pin, selector, nonce=self.nonce,
                                  height=core['state']['height'], balance=10**12)
            value['state'] = deepcopy(core['state'])
            value['signed_header'] = deepcopy(core['signed_header'])
            return value
        self.assertEqual(kind, 'registry')
        return {**deepcopy(core), 'selected_registry': deepcopy(selector)}

    def transport(self, method, raw, *, before_post):
        self.assertEqual(method, 'broadcast_tx_sync')
        original = self.wallet.original()
        self.assertEqual(self.wallet.operation_submission_status(original)['state'], 'UNSENT')
        before_post()
        self.assertEqual(self.wallet.operation_submission_status(original)['state'], 'ATTEMPTED')
        self.sent.append(raw)
        return {'code': 0}

    def advance(self):
        height = self.core['state']['height'] + 1
        self.core = deepcopy(self.core)
        self.core['state']['height'] = height
        self.core['state']['state_root'] = hashlib.sha256(str(height).encode()).hexdigest()
        self.core['signed_header']['header']['height'] = str(height + 1)

    def producer_review(self):
        return self.app.dispatch('protocol.producer_registration_review', {
            'profile': self.wallet.name, 'producer_slot': 0,
            'label': 'Public producer', 'platform': 'linux', 'attempts': 1})

    def confirm(self, review, kind='governance'):
        return self.app.dispatch('protocol.' + kind + '_confirm', {'review_id': review['review_id']})

    def committee_draft(self):
        following = deepcopy(self.core['state']['protocol']['committee'])
        following['epoch'] = '1'
        review = self.app.dispatch('protocol.governance_review', {
            'action': 'draft_committee', 'expires_height': '80', 'next_committee': following})
        result = self.confirm(review)
        return result['proposal_id']

    def proposal(self, identifier):
        store = setup.read_public(str(connections.root() / 'public-proposals.json'), participation.MAX_STORE_BYTES)
        return next(row for row in store['proposals'] if row['id'] == identifier)

    def import_intent(self, intent, name):
        path = self.budget.path / name
        setup.write_public(str(path), intent)
        review = self.app.dispatch('protocol.governance_review', {'action': 'import', 'path': str(path)})
        return self.confirm(review)

    def public_signatures(self, intent, *, readiness=False, limit=None):
        """Sign public fixture members with their existing deterministic test keys."""
        value = deepcopy(intent)
        kind = next(iter(value))
        root = operations.intent_root(value, self.pin)
        keys = {public_key(index).pubkey().hex(): public_key(index) for index in range(200, 216)}
        rows = []
        for member in self.core['state']['protocol']['committee']['members']:
            if member['account_key'] not in keys:
                continue
            domain = upgrade.signature_domains(value[kind]['body'])[1 if readiness else 0] if kind == 'upgrade' else b'GG-FINANCIAL-COMMITTEE-BALLOT-v1\0'
            message = domain + root.encode() + b'\0' + member['validator_key'].encode()
            row = {'validator_key': member['validator_key']}
            if readiness:
                for role, field in (('account', 'account_key'), ('node', 'node_key'),
                                    ('owner', 'owner_peer_key'), ('validator', 'validator_key')):
                    row[role + '_signature'] = keys[member[field]].sign_message(message).hex()
            else:
                row['signature'] = keys[member['account_key']].sign_message(message).hex()
            rows.append(row)
        value[kind]['consents' if readiness else 'ballots'] = rows if limit is None else rows[:limit]
        return value

    def test_registration_choices_wait_for_fresh_certificate_on_same_full_node(self):
        old_head = deepcopy(self.core)
        old_head['signed_header']['header']['time'] = '2023-11-14T22:13:23Z'
        with patch.object(self.node,'certified_live_state',side_effect=[old_head,self.core]) as headers, \
                patch.object(self.app._cancel,'wait',return_value=False) as wait:
            choices = self.app.dispatch('protocol.producer_registration_choices',{})
        self.assertEqual(choices['state'],'PRODUCER_REGISTRATION_CHOICES')
        self.assertEqual(len(choices['slots']),2)
        self.assertEqual(headers.call_count,2)
        wait.assert_called_once()
        self.node._rpc.assert_not_called()
        self.assertEqual(self.wallet.batch_count(),0)

    def test_producer_review_is_unsigned_then_height_progress_confirms_once(self):
        with patch.object(self.wallet, 'sign_operation', wraps=self.wallet.sign_operation) as sign:
            review = self.producer_review()
            self.assertEqual(self.wallet.batch_count(), 0)
            self.assertEqual(self.wallet._body['next_nonce'], '0')
            self.assertEqual(self.wallet._body['operation_submissions'], {})
            sign.assert_not_called()
            self.node._rpc.assert_not_called()
            self.advance()
            result = self.confirm(review, 'producer_registration')
            self.assertEqual(result['state'], 'MEMPOOL_ACCEPTED')
            self.assertEqual(sign.call_count, 1)
            self.assertEqual(self.wallet.batch_count(), 1)
            self.assertEqual(len(self.sent), 1)
            original = self.wallet.original('1')
            self.assertEqual(operations.decode_authorization(original, self.pin)['intent']['producer']['body']['label_utf8'],
                             'UHVibGljIHByb2R1Y2Vy')
            with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'):
                self.confirm(review, 'producer_registration')
            with self.assertRaisesRegex(ValueError, 'SUBMISSION_ALREADY_ATTEMPTED'):
                self.producer_review()
            self.assertEqual(self.wallet.original('1'), original)
            self.assertEqual(len(self.sent), 1)
        self.budget.check_budget()

    def test_holder_wallet_can_cancel_and_confirmation_uses_one_exact_original(self):
        self.core['state']['protocol']['holder_fees']={'reserve':'3000'}
        target={'profile':self.wallet.name,'genesis_hash':self.pin['genesis_hash'],
                'address':'0x'+self.wallet.public_address()}
        def verified(packet,trust,**options):
            result=self.sdk_proof(packet,trust,**options)
            if options.get('registry',{}).get('namespace')=='holder_fees':
                address=self.wallet.public_address()
                return {**account_policy(packet,trust,address),'financial_account_address':address,
                        'financial_holder_fee_accrued_atomic':'3000'}
            return result
        with patch.object(protocol,'verify_selected',side_effect=verified), \
                patch.object(participation,'_semantic_contract',return_value=b'PUBLIC holder rule fixture'):
            status=self.app.dispatch('protocol.holder_wallet_status',target)
            self.assertEqual(status['claimable_atomic'],'3000')
            with self.assertRaisesRegex(ValueError,'ACCOUNT_CHANGED'):
                self.app.dispatch('protocol.holder_wallet_review',
                    {**target,'address':'0x'+public_key(50).pubkey().hex(),'amount_atomic':'2000'})
            command='protocol.holder_wallet_review';args={**target,'amount_atomic':'2000'}
            review=self.app.dispatch(command,args)
            self.app.dispatch('protocol.holder_wallet_cancel',{'review_id':review['review_id']})
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review,'holder_wallet')
            self.assertEqual(self.wallet.batch_count(),0)
            self.node._rpc.assert_not_called()
            review=self.app.dispatch(command,args)
            self.advance()
            result=self.confirm(review,'holder_wallet')
            self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
            self.assertFalse(result['operation_executed_asserted'])
            self.assertEqual(self.wallet.batch_count(),1)
            self.assertEqual(len(self.sent),1)
            original=operations.decode_authorization(self.wallet.original('1'),self.pin)
            self.assertEqual(original['intent'],{'holder_claim':{'schema':operations.HOLDER_CLAIM,'amount_atomic':'2000'}})
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.confirm(review,'holder_wallet')
        self.budget.check_budget()

    def test_changed_semantics_or_certified_nonce_reject_before_sign_or_send(self):
        with patch.object(self.wallet, 'sign_operation', wraps=self.wallet.sign_operation) as sign:
            review = self.producer_review()
            self.core['state']['protocol']['economics']['rules_hash'] = 'd' * 64
            with self.assertRaisesRegex(ValueError, 'CERTIFICATE_CHANGED'):
                self.confirm(review, 'producer_registration')
            self.core['state']['protocol']['economics']['rules_hash'] = 'b' * 64
            review = self.producer_review()
            self.nonce = 1
            self.advance()
            with self.assertRaisesRegex(ValueError, 'ACCOUNT_CHANGED|UNEXPECTED_NONCE'):
                self.confirm(review, 'producer_registration')
            sign.assert_not_called()
            self.node._rpc.assert_not_called()
            self.assertEqual(self.wallet.snapshot()['signed_batches'], 0)

    def pending_payment(self):
        packet = self.selected_proof('account', self.wallet.public_address())
        raw = self.wallet.sign(self.wallet.review([
            {'recipient': '0x' + public_key(50).pubkey().hex(), 'amount_atomic': '1'},
        ], packet))
        payment = wire.decode_payment_document(raw, self.pin)[0]
        return raw, {'profile': self.wallet.name, 'nonce': payment['body']['nonce'],
                     'transaction_id': wire.intent_id(pack(payment))}

    def test_nonce_cancel_review_binds_original_and_confirmation_sends_once(self):
        payment, target = self.pending_payment()
        command = 'protocol.payment_nonce_cancel_review'
        with self.assertRaisesRegex(ValueError, 'ORIGINAL_CHANGED'):
            self.app.dispatch(command, {**target, 'transaction_id': 'f' * 64})
        with self.assertRaisesRegex(ValueError, 'ACCOUNT_CHANGED'):
            self.app.dispatch(command, {**target, 'nonce': '1'})
        review = self.app.dispatch(command, target)
        self.app.dispatch('protocol.payment_nonce_cancel_cancel', {'review_id': review['review_id']})
        with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'):
            self.confirm(review, 'payment_nonce_cancel')
        review = self.app.dispatch(command, target)
        with patch.object(self.node, '_node', object()):
            with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGED'):
                self.confirm(review, 'payment_nonce_cancel')
        self.assertEqual(self.wallet.batch_count(), 1)
        self.node._rpc.assert_not_called()

        review = self.app.dispatch(command, target)
        self.advance()
        result = self.confirm(review, 'payment_nonce_cancel')
        self.assertEqual(result['submission_state'], 'MEMPOOL_ACCEPTED')
        self.assertEqual(result['cancellation_submission'], 'ATTEMPTED')
        self.assertFalse(result['operation_executed_asserted'])
        self.assertEqual(self.wallet.original('1'), payment)
        signed = operations.decode_authorization(self.wallet.original('2'), self.pin)
        self.assertEqual(signed['intent']['cancel']['replaces'], target['transaction_id'])
        self.assertEqual(signed['fee']['body']['nonce'], target['nonce'])
        self.assertEqual(signed['fee']['body']['max_fee_atomic'], review['max_fee_atomic'])
        with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'):
            self.confirm(review, 'payment_nonce_cancel')
        with self.assertRaisesRegex(ValueError, 'CANCELLATION_ALREADY_ATTEMPTED'):
            self.app.dispatch(command, target)
        self.node._rpc.assert_called_once()

    def test_nonce_cancellation_reopens_unsent_original_and_preserves_uncertain_attempt(self):
        payment, target = self.pending_payment()
        command = 'protocol.payment_nonce_cancel_review'
        review = self.app.dispatch(command, target)
        with patch.object(self.node, 'check_broadcast_ready', side_effect=ValueError('GG_PROTOCOL_NODE_CATCHING_UP')):
            result = self.confirm(review, 'payment_nonce_cancel')
        original = self.wallet.original('2')
        self.assertEqual(result['submission_state'], 'WAIT_FOR_NODE_SYNC')
        self.assertEqual(result['cancellation_submission'], 'UNSENT')
        self.node._rpc.assert_not_called()

        def pending():
            found = self.app.dispatch('protocol.payment_history', {'profile': self.wallet.name, 'pending_only': True})
            self.assertEqual(found['blocking_original']['kind'], 'CANCELLATION')
            self.assertEqual(found['payments'][0]['transaction_id'], target['transaction_id'])
            return found['payments'][0]

        self.assertEqual(pending()['cancellation_submission'], 'UNSENT')
        review = self.app.dispatch(command, target)
        self.assertTrue(review['existing_original'])

        def lost_response(method, raw, *, before_post):
            self.transport(method, raw, before_post=before_post)
            raise TimeoutError('PUBLIC lost response')

        self.node._rpc.side_effect = lost_response
        with patch.object(self.wallet, 'sign_operation', wraps=self.wallet.sign_operation) as signer:
            result = self.confirm(review, 'payment_nonce_cancel')
            signer.assert_not_called()
        self.assertEqual(result['submission_state'], 'SIGNED_OUTCOME_PENDING')
        self.assertEqual(result['cancellation_submission'], 'ATTEMPTED')
        self.assertFalse(result['operation_executed_asserted'])
        self.assertEqual(pending()['cancellation_submission'], 'ATTEMPTED')
        self.assertEqual(self.wallet.original('1'), payment)
        self.assertEqual(self.wallet.original('2'), original)
        with self.assertRaisesRegex(ValueError, 'CANCELLATION_ALREADY_ATTEMPTED'):
            self.app.dispatch(command, target)
        self.node._rpc.assert_called_once()

    def test_public_files_persist_original_and_union_verified_signatures(self):
        identifier = self.committee_draft()
        original = deepcopy(self.proposal(identifier)['original'])
        first = self.public_signatures(original, limit=1)
        second = self.public_signatures(original, limit=2)
        self.assertEqual(self.import_intent(first, 'first.json')['proposal_id'], identifier)
        self.assertEqual(self.import_intent(second, 'second.json')['proposal_id'], identifier)
        saved = self.proposal(identifier)
        self.assertEqual(saved['original'], original)
        self.assertEqual(saved['intent'], second)
        operations.verify_committee_intent(saved['intent'], self.core, self.pin, require_quorum=False,
                                           binary=self.node.binary, stamp=self.node._stamp)
        path = self.budget.path / 'export.json'
        review = self.app.dispatch('protocol.governance_review', {
            'action': 'export', 'proposal_id': identifier, 'path': str(path)})
        self.assertFalse(path.exists())
        self.assertEqual(self.confirm(review)['state'], 'PUBLIC_PROPOSAL_EXPORTED')
        self.assertEqual(setup.read_public(str(path)), second)
        self.assertEqual(self.wallet.batch_count(), 0)
        self.node._rpc.assert_not_called()
        self.budget.check_budget()

    def test_governance_signers_receive_exact_core_and_durable_claim_precedes_send(self):
        review = self.app.dispatch('protocol.governance_review', {
            'action': 'draft_upgrade', 'activation_height': '60', 'expires_height': '80',
            'wallet_registration': {'schema': upgrade.POLICY_SCHEMA, 'work_target': 'f' * 64,
                                    'max_work_heights': '64', 'max_registrations_per_block': '1'}})
        identifier = self.confirm(review)['proposal_id']
        for action, helper in (('ballot', 'sign_upgrade_ballot'), ('readiness', 'sign_upgrade_readiness')):
            with patch.object(upgrade, helper, wraps=getattr(upgrade, helper)) as signer:
                review = self.app.dispatch('protocol.governance_review', {
                    'action': action, 'proposal_id': identifier, 'profile': self.validator.name})
                signer.assert_not_called()
                self.advance()
                self.confirm(review)
                signer.assert_called_once()
                self.assertIs(signer.call_args.args[0], self.validator)
                self.assertIs(signer.call_args.args[1], self.owner)
                self.assertIs(signer.call_args.args[2], self.wallet)
                self.assertIs(signer.call_args.args[4], self.core)
                self.assertEqual(signer.call_args.kwargs, {'binary': self.node.binary, 'stamp': self.node._stamp})
        self.assertEqual(self.wallet.batch_count(), 0)
        local = self.proposal(identifier)['intent']
        self.import_intent(self.public_signatures(local), 'ballots.json')
        self.import_intent(self.public_signatures(local, readiness=True), 'readiness.json')
        ready = self.app.dispatch('protocol.governance_status', {'proposal_id': identifier})['proposal']
        self.assertTrue(ready['submission_ready'])
        self.assertEqual(ready['missing_approved_power'], '0')
        self.assertEqual(ready['missing_ready_power'], '0')
        review = self.app.dispatch('protocol.governance_review', {
            'action': 'submit', 'proposal_id': identifier, 'funding_profile': self.wallet.name})
        self.node._rpc.assert_not_called()
        self.assertEqual(self.confirm(review)['state'], 'MEMPOOL_ACCEPTED')
        raw = self.wallet.original('1')
        self.assertEqual(operations.decode_authorization(raw, self.pin)['intent'], self.proposal(identifier)['intent'])
        self.assertEqual(self.wallet.operation_submission_status(raw)['state'], 'ATTEMPTED')
        with self.assertRaisesRegex(ValueError, 'SUBMISSION_ALREADY_ATTEMPTED'):
            self.app.dispatch('protocol.governance_review', {
                'action': 'submit', 'proposal_id': identifier, 'funding_profile': self.wallet.name})
        with self.assertRaisesRegex(ValueError, 'ALREADY_ATTEMPTED'):
            self.app.dispatch('protocol.operation_submit', {'profile': self.wallet.name, 'attempts': 1})
        self.assertEqual(self.wallet.original('1'), raw)
        self.assertEqual(len(self.sent), 1)
        self.budget.check_budget()


class UpgradeProgressTests(unittest.TestCase):
    def test_strict_weighted_quorum_and_matching_readiness(self):
        from backend import gg_protocol_governance as governance
        core = {'state': {'height': 20, 'protocol': {'committee': {'members': [
            {'validator_key': 'a', 'power': '1'},
            {'validator_key': 'b', 'power': '2'},
            {'validator_key': 'c', 'power': '6'}]}}}}
        body = {'source_commitment': 'source', 'activation_height': '30',
                'expires_height': '40', 'wallet_registration': {}}
        intent = {'upgrade': {'body': body, 'ballots': [{'validator_key': 'c'}],
                              'consents': [{'validator_key': 'c'}]}}
        def summary():
            return governance._summary(intent, core, {'genesis_hash': 'genesis'}, 'root', 'source')
        result = summary()
        self.assertEqual(result['quorum_required_power'], '7')
        self.assertFalse(result['submission_ready'])  # Exactly 2/3 is insufficient.
        self.assertEqual(result['missing_approved_power'], '1')
        intent['upgrade']['ballots'].append({'validator_key': 'a'})
        result = summary()
        self.assertTrue(result['quorum_verified'])
        self.assertEqual(result['approved_ready_power'], '6')
        self.assertEqual(result['missing_ready_power'], '1')
        self.assertFalse(result['submission_ready'])
        intent['upgrade']['consents'].append({'validator_key': 'a'})
        self.assertTrue(summary()['submission_ready'])
        intent['upgrade']['consents'].append({'validator_key': 'b'})
        self.assertFalse(summary()['submission_ready'])  # Preserve exact signer-set rule.


if __name__ == '__main__':
    unittest.main()
