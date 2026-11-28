"""Public signature/client-policy fixtures; certificate lookup is a mock seam.

These tests do not establish native admission, a certificate, a live genesis,
profiles, balances, authority or network acceptance.
"""
from copy import deepcopy
import unittest
from unittest.mock import patch

from backend import gg_protocol_operations as operations
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


def public_committee_intent(height, expiry):
    trust = public_protocol_pin()
    current = trust['genesis']['protocol']['committee']
    following = deepcopy(current)
    following['epoch'] = '1'
    intent = {'committee': {'body': {
        'schema': 'gg.financial.committee-proposal.v1',
        'genesis_hash': trust['genesis_hash'],
        'from_root': operations.economy.committee_root(current, trust['genesis_hash']),
        'next': following, 'expires_height': str(expiry),
        'unused_key_policy': operations.protocol.UNUSED_KEY_POLICY,
    }, 'ballots': [], 'consents': []}}
    root = operations.intent_root(intent, trust)
    signers = {public_key(202 + index * 4).pubkey().hex(): public_key(202 + index * 4)
               for index in range(4)}
    for member in current['members']:
        message = (b'GG-FINANCIAL-COMMITTEE-BALLOT-v1\0' + root.encode()
                   + b'\0' + member['validator_key'].encode())
        intent['committee']['ballots'].append({
            'validator_key': member['validator_key'],
            'signature': signers[member['account_key']].sign_message(message).hex(),
        })
    packet = {'state': {'height': height, 'protocol': {
        'committee': current, 'pending_committee': None,
    }}}
    return intent, packet, trust


class CommitteeExpiryCompatibilityTests(unittest.TestCase):
    def test_inclusive_execution_height_window_keeps_both_adjacent_rejections(self):
        for height in (0, 100):
            for offset, accepted in ((0, False), (1, True), (65536, True),
                                     (65537, True), (65538, False)):
                with self.subTest(certified_height=height, expiry_offset=offset):
                    if height == 0 and offset == 0:
                        # The public intent format independently rejects zero.
                        with self.assertRaises(ValueError):
                            public_committee_intent(height, height + offset)
                        continue
                    intent, packet, trust = public_committee_intent(height, height + offset)
                    with patch.object(operations.protocol, 'verify_selected', return_value={'verified': True}) as lookup:
                        if accepted:
                            self.assertEqual(operations.verify_committee_intent(intent, packet, trust),
                                             operations.intent_root(intent, trust))
                        else:
                            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_COMMITTEE_CONTEXT'):
                                operations.verify_committee_intent(intent, packet, trust)
                        lookup.assert_called_once_with(packet, trust, binary=None, stamp=None)

    def test_same_execution_height_selects_the_activation_plan(self):
        intent, packet, trust = public_committee_intent(100, 65637)
        original = operations.economy.committee_change_plan
        with patch.object(operations.protocol, 'verify_selected', return_value={'verified': True}), \
             patch.object(operations.economy, 'committee_change_plan', wraps=original) as plan:
            operations.verify_committee_intent(intent, packet, trust)
        self.assertEqual(plan.call_args.args[3], 101)
        self.assertEqual(original(*plan.call_args.args)['effective_height'], '103')

    def test_advancing_reference_cannot_refresh_the_signed_expiry(self):
        intent, packet, trust = public_committee_intent(100, 101)
        before = deepcopy(intent)
        with patch.object(operations.protocol, 'verify_selected', return_value={'verified': True}):
            operations.verify_committee_intent(intent, packet, trust)
            packet['state']['height'] = 101
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_COMMITTEE_CONTEXT'):
                operations.verify_committee_intent(intent, packet, trust)
        self.assertEqual(intent, before)

    def test_quorum_account_signature_context_and_certificate_checks_stay_required(self):
        for kind in ('quorum', 'wrong-role-signature', 'pending', 'foreign-root', 'certificate'):
            with self.subTest(kind=kind):
                intent, packet, trust = public_committee_intent(100, 65636)
                if kind == 'quorum':
                    intent['committee']['ballots'] = intent['committee']['ballots'][:2]
                elif kind == 'wrong-role-signature':
                    ballot = intent['committee']['ballots'][0]
                    root = operations.intent_root(intent, trust)
                    message = b'GG-FINANCIAL-COMMITTEE-BALLOT-v1\0' + root.encode() + b'\0' + ballot['validator_key'].encode()
                    signer = next(public_key(200 + index * 4) for index in range(4)
                                  if public_key(200 + index * 4).pubkey().hex() == ballot['validator_key'])
                    ballot['signature'] = signer.sign_message(message).hex()
                elif kind == 'pending':
                    packet['state']['protocol']['pending_committee'] = {'public_fixture': True}
                elif kind == 'foreign-root':
                    intent['committee']['body']['from_root'] = 'f' * 64
                error = ValueError('GG_PUBLIC_CERTIFICATE_FIXTURE_REJECTED') if kind == 'certificate' else None
                with patch.object(operations.protocol, 'verify_selected', side_effect=error,
                                  return_value={'verified': True}):
                    with self.assertRaises(ValueError):
                        operations.verify_committee_intent(intent, packet, trust)


if __name__ == '__main__':
    unittest.main()
