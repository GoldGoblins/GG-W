"""Human 0x aliases preserve native keys, exact signed bytes and proof bindings.

Protected scratch accounts/signatures are real. Account-state lookup is the
explicit unit seam from test_financial_account, not native proof evidence.
"""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from backend.gg_account_address import format_address,parse_address
from backend import gg_financial_account as accounts,gg_financial_dag as financial
from backend import gg_financial_wire as wire,gg_protocol_setup as setup,gg_protocol_runtime as runtime
from backend import portable_wallet_vault as portable,terminal_cli as terminal
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_general_clients import public_key
from tests.test_financial_account import policy_packet,account_policy
from tests.test_protocol_integrated_profiles import public_protocol_pin


class AccountAddressAliasTests(unittest.TestCase):
    def test_full_public_key_roundtrip_and_strict_native_identity(self):
        raw=public_key(900).pubkey().hex()
        human=format_address(raw)
        self.assertEqual(human,'0x'+raw)
        self.assertEqual(len(human),66)
        self.assertEqual(parse_address(raw),raw)
        self.assertEqual(parse_address(human),raw)
        self.assertEqual(financial.account_address(raw),raw)
        with self.assertRaisesRegex(ValueError,'ACCOUNT_ADDRESS'):
            financial.account_address(human)

    def test_alias_does_not_accept_evm_shortening_noncanonical_hex_or_invalid_points(self):
        raw=public_key(900).pubkey().hex()
        invalid=[None,bytes.fromhex(raw),'0x'+'1'*40,'0x'+'0'*64,'0x'+raw.upper(),
                 '0X'+raw,'0x0x'+raw,' '+raw,raw+' ',raw[:-1],raw+'0']
        for value in invalid:
            with self.subTest(value_type=type(value).__name__),self.assertRaises(ValueError):
                parse_address(value)
        with self.assertRaises(ValueError):format_address('0x'+raw)

    def test_user_account_proof_normalizes_only_the_request_not_native_result(self):
        raw=public_key(901).pubkey().hex()
        packet={'expected_financial_account':raw,'financial_account':{'proof':{'address':raw}}}
        node=Mock();node.selected_proof.return_value=packet
        controller=runtime.ProtocolRuntime()
        try:
            with patch.object(controller,'_node',return_value=node):
                self.assertIs(controller.dispatch('protocol.proof',{'kind':'account','selector':'0x'+raw}),packet)
                node.selected_proof.assert_called_once_with('account',raw)
                node.selected_proof.reset_mock()
                selector={'namespace':'accounts','key':raw}
                controller.dispatch('protocol.proof',{'kind':'registry','selector':selector})
                node.selected_proof.assert_called_once_with('registry',selector)
            self.assertEqual(packet,{'expected_financial_account':raw,'financial_account':{'proof':{'address':raw}}})
            with patch.object(controller,'_node') as accessed:
                with self.assertRaises(ValueError):
                    controller.dispatch('protocol.proof',{'kind':'account','selector':'0x'+'1'*40})
                accessed.assert_not_called()
        finally:
            controller.close()

    def test_protocol_terminal_row_derives_human_address_from_the_canonical_key(self):
        raw=public_key(902).pubkey().hex()
        row={'profile':'Wallet','address':raw,'display_address':'0x'+public_key(903).pubkey().hex(),'balance_atomic':'7'}
        model=terminal.TerminalModel(view=2,state={'lan_dag':{'protocol_network':{'active':True}}})
        lines=model.row_lines(row,0,120)
        self.assertIn('0x'+raw,'\n'.join(lines))
        self.assertNotIn(row['display_address'],'\n'.join(lines))


class ProtectedAccountAddressAliasTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='gg-account-address-')
        self.addCleanup(self.temporary.cleanup)
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(accounts,'ROOT',self.budget.path/'accounts'))
        self.stack.enter_context(portable.session('PUBLIC account alias regression fixture'))
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.profiles=[];self.addCleanup(self.close_profiles)
        self.anchor=public_protocol_pin()

    def close_profiles(self):
        for profile in reversed(self.profiles):profile.close()

    def profile(self,name,*,same_public_fixture=False):
        if same_public_fixture:
            # Deliberately identical public fixture identities in two isolated
            # scratch profiles prove byte equivalence; never submitted to a node.
            with patch.object(accounts,'_new_key',side_effect=lambda:public_key(3000)):
                profile=accounts.AccountProfile.create(name,label='Public alias equivalence fixture')
        else:
            profile=accounts.AccountProfile.create(name,label='Public alias profile fixture')
        self.profiles.append(profile);profile.bind(self.anchor);return profile

    def test_prefixed_and_legacy_inputs_create_identical_real_signed_originals(self):
        raw_profile=self.profile('Raw',same_public_fixture=True)
        alias_profile=self.profile('Alias',same_public_fixture=True)
        recipient=public_key(3001).pubkey().hex()
        raw_review=raw_profile.review([{'recipient':recipient,'amount_atomic':'7'}],
            policy_packet(self.anchor,raw_profile.public_address()))
        alias_review=alias_profile.review([{'recipient':'0x'+recipient,'amount_atomic':'7'}],
            policy_packet(self.anchor,alias_profile.public_address()))
        self.assertEqual(raw_review.summary(),alias_review.summary())
        self.assertEqual(alias_review.summary()['display_sender'],'0x'+alias_profile.public_address())
        raw=raw_profile.sign(raw_review);prefixed=alias_profile.sign(alias_review)
        self.assertEqual(raw,prefixed)
        decoded=wire.decode_payment_document(prefixed,self.anchor)
        self.assertEqual(decoded[0]['body']['recipient'],recipient)
        self.assertEqual(decoded[0]['body']['sender'],alias_profile.public_address())
        self.assertFalse(decoded[0]['body']['recipient'].startswith('0x'))
        self.assertEqual(alias_profile.original(),raw)

    def test_display_snapshot_and_cold_reopen_preserve_key_genesis_and_nonce(self):
        profile=self.profile('Persisted');key=profile.public_address()
        before=deepcopy(profile._body)
        self.assertEqual(profile.snapshot()['display_address'],'0x'+key)
        self.assertEqual(profile.snapshot()['public_key'],key)
        self.assertEqual(profile._body,before)
        profile.close();reopened=accounts.AccountProfile.open('Persisted');self.profiles.append(reopened)
        self.assertEqual(reopened.public_address(),key)
        self.assertEqual(reopened.snapshot()['display_address'],'0x'+key)
        self.assertEqual(reopened.anchor(),self.anchor)
        self.assertEqual(reopened.snapshot()['next_signing_nonce'],'0')
        self.assertNotIn('display_address',reopened._body)

    def test_signed_account_card_keeps_exact_canonical_schema_and_signature(self):
        profile=self.profile('Exported');card=setup._account_card(profile)
        self.assertEqual(set(card),{'body','signature'})
        self.assertEqual(set(card['body']),{'schema','account_key','label'})
        self.assertEqual(card['body']['account_key'],profile.public_address())
        self.assertEqual(setup._allocation_address(card),profile.public_address())
        mutated=deepcopy(card);mutated['body']['account_key']='0x'+profile.public_address()
        with self.assertRaises(ValueError):setup._allocation_address(mutated)


if __name__=='__main__':unittest.main()
