"""Independent public payment interoperability, no SDK/node/profile/network use."""
from copy import deepcopy
import ast
import builtins
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from nacl.signing import SigningKey

from backend import gg_account_address as addresses
from backend import gg_ed25519 as signature_profile
from backend import gg_financial_dag as financial
from backend import gg_financial_protocol as protocol
from backend import gg_financial_wire as wire
from backend.gg_node_store import pack

PROJECT = Path(__file__).resolve().parents[1]
EXAMPLES = PROJECT / 'support/gg-cli/examples'
MODULE = EXAMPLES / 'native_payment.py'


def load_reference():
    spec = importlib.util.spec_from_file_location('gg_independent_native_payment_example', MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reference = load_reference()
VECTORS = json.loads((EXAMPLES / 'native_payment_vectors.json').read_text(encoding='utf-8'))


def canonical(value):
    """Test-side independent serialization; never calls the example serializer."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def trust():
    # Deliberately incomplete codec-only fixture, never a deployable genesis.
    return dict(genesis=deepcopy(VECTORS['codec_genesis']), genesis_hash=VECTORS['genesis_hash'])


def document(payment):
    return canonical(dict(schema=wire.PAYMENT_DOCUMENT, genesis_hash=VECTORS['genesis_hash'],
                          payments=[payment]))


def policy(minimum='0', rate='0'):
    return dict(schema='gg.financial.economic-policy.v1', epoch_reward_atomic='0',
                epoch_seconds='60', fee_per_byte_atomic=rate, halving_epochs='1',
                initial_supply_atomic='1', max_supply_atomic=str(reference.MAX_U64),
                min_fee_atomic=minimum, tail_reward_atomic='0', treasury_account='', treasury_bps=0)


class IndependentPaymentTests(unittest.TestCase):
    def setUp(self):
        # Fresh disposable RAM keys only; no seed/private bytes are exposed.
        self.signer = SigningKey.generate()
        self.other = SigningKey.generate()
        self.body = dict(amount_atomic='1', chain_id=VECTORS['codec_genesis']['chain_id'],
                         genesis_hash=VECTORS['genesis_hash'], max_fee_atomic='0', nonce='0',
                         recipient=bytes(self.other.verify_key).hex(),
                         sender=bytes(self.signer.verify_key).hex(), version=2)

    def independent_payment(self, body=None):
        body = deepcopy(self.body if body is None else body)
        return dict(body=body, signature=self.signer.sign(canonical(body)).signature.hex())

    def decode(self, payment, context=None):
        return wire.decode_payment_document(document(payment), trust() if context is None else context)

    def test_reference_import_has_only_stdlib_and_pinned_provider_dependencies(self):
        tree = ast.parse(MODULE.read_text(encoding='utf-8'))
        imports = {node.module.split('.')[0] for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom)}
        imports |= {name.name.split('.')[0] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for name in node.names}
        self.assertTrue(imports <= sys.stdlib_module_names | {'nacl'})
        expected_address = addresses.format_address(self.body['sender'])
        original = builtins.__import__
        def isolated(name, *args, **kwargs):
            if name.split('.')[0] == 'backend':
                raise AssertionError('EXAMPLE_MUST_NOT_IMPORT_GG_BACKEND')
            return original(name, *args, **kwargs)
        with patch('builtins.__import__', side_effect=isolated):
            fresh = load_reference()
            self.assertEqual(fresh.PROVIDER_VERSION, '1.6.2')
            self.assertEqual(fresh.format_address(bytes(self.signer.verify_key)),
                             expected_address)

    def test_fixed_public_vectors_match_exact_bytes_signatures_and_native_decoder(self):
        self.assertTrue(VECTORS['test_only'])
        self.assertFalse(VECTORS['valid_protocol_genesis'])
        self.assertFalse(VECTORS['certified_execution'])
        self.assertEqual(hashlib.sha256(canonical(VECTORS['codec_genesis'])).hexdigest(),
                         VECTORS['genesis_hash'])
        with self.assertRaises(ValueError):
            protocol.validate_pin(trust())
        for vector in VECTORS['vectors']:
            with self.subTest(vector=vector['name']):
                payment = vector['payment']
                self.assertEqual(reference.signing_bytes(payment['body']), vector['signing_ascii'].encode('ascii'))
                self.assertEqual(reference.envelope_bytes(payment), vector['envelope_ascii'].encode('ascii'))
                self.assertEqual(reference.document_bytes(payment), vector['document_ascii'].encode('ascii'))
                self.assertEqual(len(reference.envelope_bytes(payment)), vector['envelope_bytes'])
                self.assertEqual(reference.transaction_id(payment), vector['transaction_id'])
                self.assertEqual(wire.intent_id(pack(payment)), vector['transaction_id'])
                self.assertEqual(wire.decode_payment_document(vector['document_ascii'].encode('ascii'), trust()), [payment])
                signature_profile.verify_signature(bytes.fromhex(payment['body']['sender']),
                    reference.signing_bytes(payment['body']), bytes.fromhex(payment['signature']))
        self.assertEqual(reference.SIGNATURE_PROFILE, signature_profile.SIGNATURE_PROFILE)

    def test_fresh_independent_signature_matches_callback_and_actual_codec(self):
        independently_signed = self.independent_payment()
        calls = []
        def signer(raw):
            calls.append(raw)
            return self.signer.sign(raw).signature
        generated = reference.sign_payment(self.body, signer)
        self.assertEqual(calls, [canonical(self.body)])
        self.assertEqual(generated, independently_signed)
        self.assertEqual(self.decode(generated), [generated])
        self.assertEqual(reference.verify_payment(generated, chain_id=self.body['chain_id'],
                         genesis_hash=self.body['genesis_hash']), generated)

    def test_signature_has_no_added_domain_and_id_hashes_envelope_not_document(self):
        payment = self.independent_payment()
        bad = deepcopy(payment)
        bad['signature'] = self.signer.sign(reference.INTENT_DOMAIN + canonical(self.body)).signature.hex()
        with self.assertRaises(ValueError): self.decode(bad)
        raw = reference.envelope_bytes(payment)
        self.assertEqual(reference.transaction_id(payment),
                         hashlib.sha256(b'GG-ORDERED-MONETARY-v1\0INTENT\0' + raw).hexdigest())
        self.assertNotEqual(reference.transaction_id(payment),
                            hashlib.sha256(reference.INTENT_DOMAIN + document(payment)).hexdigest())

    def test_unsigned_human_aliases_become_canonical_wire_keys(self):
        args = {key: value for key, value in self.body.items() if key != 'version'}
        args.update(sender='0x' + self.body['sender'], recipient='0x' + self.body['recipient'])
        body = reference.payment_body(**args)
        self.assertEqual(body, self.body)
        for raw in (body['sender'], body['recipient']):
            human = reference.format_address(bytes.fromhex(raw))
            self.assertEqual(len(human), 66)
            self.assertEqual(reference.parse_address(human), addresses.parse_address(human))
        bad = self.independent_payment()
        bad['body']['sender'] = '0x' + bad['body']['sender']
        with self.assertRaises(ValueError): reference.envelope_bytes(bad)
        with self.assertRaises(ValueError): self.decode(bad)

    def test_invalid_or_small_order_keys_are_not_valid_addresses(self):
        for value in ('0x' + 'ab' * 20, self.body['sender'].upper(), '0X' + self.body['sender'],
                      '00' * 32, '01' + '00' * 31, 'ff' * 32, b'public', None):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ValueError): reference.parse_address(value)
        with self.assertRaises(ValueError): reference.format_address(bytes(32))

    def test_every_signed_body_mutation_is_rejected_by_both_verifiers(self):
        payment = self.independent_payment()
        changes = dict(amount_atomic='2', max_fee_atomic='1', nonce='1',
                       recipient=bytes(SigningKey.generate().verify_key).hex(),
                       sender=bytes(SigningKey.generate().verify_key).hex(),
                       chain_id='ggnet:' + '1' * 24, genesis_hash='1' * 64, version=1)
        for field, value in changes.items():
            bad = deepcopy(payment); bad['body'][field] = value
            with self.subTest(field=field):
                with self.assertRaises(ValueError): reference.envelope_bytes(bad)
                with self.assertRaises(ValueError): self.decode(bad)

    def test_independently_resigned_cross_chain_and_genesis_are_rejected(self):
        for field, value in (('chain_id', 'ggnet:' + '2' * 24), ('genesis_hash', '2' * 64)):
            changed = dict(self.body, **{field: value})
            signed = self.independent_payment(changed)
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, 'PAYMENT_NETWORK_MISMATCH'):
                    reference.verify_payment(signed, chain_id=self.body['chain_id'],
                                             genesis_hash=self.body['genesis_hash'])
                with self.assertRaises(ValueError): self.decode(signed)

    def test_noncanonical_document_bytes_and_duplicate_keys_are_rejected(self):
        payment = self.independent_payment(); raw = document(payment)
        value = json.loads(raw)
        for bad in (b' ' + raw, raw + b'\n', json.dumps(value, indent=2).encode('ascii'),
                    raw.replace(b'"nonce":"0"', b'"nonce":"0","nonce":"0"', 1),
                    canonical(dict(value, extra=True)), bytearray(raw), raw.decode('ascii')):
            with self.subTest(kind=type(bad).__name__):
                with self.assertRaises(ValueError): wire.decode_payment_document(bad, trust())

    def test_native_uint64_edges_authenticate_without_claiming_state_execution(self):
        body = dict(self.body, nonce=str(reference.MAX_U64),
                    max_fee_atomic=str(reference.MAX_U64), amount_atomic=str(reference.MAX_U64))
        payment = reference.sign_payment(body, lambda raw: self.signer.sign(raw).signature)
        self.assertEqual(self.decode(payment), [payment])
        # Native authentication accepts these bounds; no balance or next-nonce
        # execution is attempted by this codec-only test.

    def test_invalid_decimal_counters_are_rejected_before_signer_is_called(self):
        for field in ('nonce', 'max_fee_atomic', 'amount_atomic'):
            for value in ('00', '01', '-1', '+1', '1.0', '1e3', ' 1', '1 ',
                          str(reference.MAX_U64 + 1), '9' * 21, '١', 1, True, None):
                bad = dict(self.body, **{field: value}); signer = Mock()
                with self.subTest(field=field, value_type=type(value).__name__):
                    with self.assertRaises(ValueError): reference.sign_payment(bad, signer)
                    signer.assert_not_called()
                    independently_signed = self.independent_payment(bad)
                    with self.assertRaises(ValueError): self.decode(independently_signed)
        with self.assertRaises(ValueError):
            reference.sign_payment(dict(self.body, amount_atomic='0'), Mock())

    def test_native_maximum_supply_and_reserved_roles_remain_external_checks(self):
        signed = self.independent_payment(dict(self.body, amount_atomic='2'))
        reference.verify_payment(signed, chain_id=self.body['chain_id'], genesis_hash=self.body['genesis_hash'])
        limited = trust(); limited['genesis']['protocol']['economics']['max_supply_atomic'] = '1'
        with self.assertRaises(ValueError): self.decode(signed, limited)
        for field, key in (('sender', signed['body']['sender']), ('recipient', signed['body']['recipient'])):
            reserved = trust(); reserved['genesis']['validators'] = [key]
            with self.subTest(role_account=field):
                with self.assertRaises(ValueError): self.decode(signed, reserved)

    def test_signature_profile_rejects_noncanonical_s_and_nonprime_r(self):
        payment = self.independent_payment(); raw = bytes.fromhex(payment['signature'])
        self.assertLess(int.from_bytes(raw[32:], 'little'), reference.GROUP_ORDER)
        for bad_signature in (raw[:32] + reference.GROUP_ORDER.to_bytes(32, 'little'),
                              raw[:32] + (int.from_bytes(raw[32:], 'little') + reference.GROUP_ORDER).to_bytes(32, 'little'),
                              b'\x01' + bytes(31) + raw[32:], b'\xff' * 32 + raw[32:]):
            bad = dict(payment, signature=bad_signature.hex())
            with self.subTest(signature_prefix=bad_signature[:1].hex()):
                with self.assertRaises(ValueError): reference.envelope_bytes(bad)
                with self.assertRaises(ValueError): self.decode(bad)

    def test_shape_and_provider_drift_fail_without_signing(self):
        for body in (dict(self.body, extra='x'), {k: v for k, v in self.body.items() if k != 'nonce'},
                     dict(self.body, version=True), dict(self.body, version=1),
                     dict(self.body, recipient=self.body['sender'])):
            signer = Mock()
            with self.assertRaises(ValueError): reference.sign_payment(body, signer)
            signer.assert_not_called()
        with patch.object(reference.nacl, '__version__', '0.0.0'):
            with self.assertRaisesRegex(ValueError, 'PROVIDER_VERSION'):
                reference.format_address(bytes(self.signer.verify_key))

    def test_callback_errors_wrong_owner_and_bad_returns_never_retry(self):
        for callback in (Mock(side_effect=RuntimeError('PUBLIC-signer-detail-not-for-errors')),
                         Mock(return_value=b'x' * 63), Mock(return_value='0' * 128),
                         Mock(side_effect=lambda raw: self.other.sign(raw).signature)):
            with self.assertRaises(ValueError) as caught:
                reference.sign_payment(self.body, callback)
            self.assertEqual(callback.call_count, 1)
            self.assertNotIn('PUBLIC-signer-detail', str(caught.exception))

    def test_caller_mutation_during_callback_cannot_change_the_signed_copy(self):
        original = deepcopy(self.body)
        def signer(raw):
            self.body['amount_atomic'] = '999'
            return self.signer.sign(raw).signature
        signed = reference.sign_payment(self.body, signer)
        self.assertEqual(signed['body'], original)
        self.assertEqual(self.decode(signed), [signed])

    def test_fee_fixed_points_match_actual_policy_quote_and_exact_envelope_bytes(self):
        for minimum, rate in (('0', '0'), ('3', '2'), ('499', '1'),
                              ('999', '17'), (str(reference.MAX_U64), '0')):
            genesis = trust()['genesis']; genesis['protocol']['economics'] = policy(minimum, rate)
            expected = protocol.quote_payment(genesis, self.body['genesis_hash'], self.body['sender'],
                                             self.body['recipient'], '1', 0)
            result = reference.quote_payment(self.body, min_fee_atomic=minimum, fee_per_byte_atomic=rate)
            self.assertEqual(result, expected)
            signed = reference.sign_payment(result, lambda raw: self.signer.sign(raw).signature)
            size = len(reference.envelope_bytes(signed))
            self.assertEqual(int(result['max_fee_atomic']), int(minimum) + int(rate) * size)
            self.assertNotEqual(size, len(reference.document_bytes(signed)))
        for vector in VECTORS['vectors']:
            quoted = reference.quote_payment(vector['payment']['body'], **vector['policy_fee_inputs'])
            self.assertEqual(quoted, vector['payment']['body'])

    def test_fee_overflow_and_invalid_inputs_reject_without_signature_or_rounding(self):
        for minimum, rate in ((str(reference.MAX_U64), '1'), ('0', str(reference.MAX_U64)),
                              ('01', '1'), ('0', '-1'), (True, '0')):
            with self.subTest(minimum=minimum, rate=rate):
                with self.assertRaises(ValueError):
                    reference.quote_payment(self.body, min_fee_atomic=minimum, fee_per_byte_atomic=rate)
                genesis = trust()['genesis']; genesis['protocol']['economics'] = policy(minimum, rate)
                with self.assertRaises(ValueError):
                    protocol.quote_payment(genesis, self.body['genesis_hash'], self.body['sender'],
                                           self.body['recipient'], '1', 0)


if __name__ == '__main__':
    unittest.main()
