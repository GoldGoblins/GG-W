"""Exact-address preflight orchestration; SDK verification is an explicit seam.

Real positive/negative native proof acceptance belongs to the finite live test.
No actor, signer, wallet creation or transport is started by these tests.
"""
from copy import deepcopy
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_recipients as recipients
from backend import gg_local_testnet as local
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget


class RecipientChecks(unittest.TestCase):
    def setUp(self):
        from backend.gg_ed25519 import Keypair
        self.address=Keypair.from_seed(bytes(range(32))).pubkey().hex()
        self.now_ns=1_700_000_000_000_000_000
        patch.object(recipients.time,'time_ns',return_value=self.now_ns).start()
        self.core={'state':{'protocol':{'time_ns':str(self.now_ns)},'state_root':'b'*64},
                   'signed_header':{'header':{'time':'2023-11-14T22:13:20Z'},'commit':{'height':'42'}}}
        self.proof={'proof':'SDK seam'}
        self.verifier=Mock(return_value={'financial_account_exists':True,'certificate_height':42})
        self.node=SimpleNamespace(anchor={'genesis_hash':'c'*64},node_key='d'*64,process_ready=lambda:True,
            selected_verification=Mock(side_effect=lambda kind,address:
                ({**deepcopy(self.core),**self.proof},self.verifier(kind,address))))
        self.controller=SimpleNamespace(node=self.node,_node=lambda:self.node,_cancel=threading.Event(),
            snapshot=lambda:{'node_ready':True,'connection_state':'CONNECTED'})
        self.addCleanup(patch.stopall)

    def test_existing_account_is_exact_genesis_bound_read_only_and_expires(self):
        value=recipients.check(self.controller,'0x'+self.address)
        self.assertEqual(value['state'],'EXISTS')
        self.assertEqual(value['address'],'0x'+self.address)
        self.assertEqual(value['expires_at']-value['verified_at'],15)
        self.assertFalse(value['payment_authorized'])
        self.assertFalse(value['registration_protocol_active'])
        self.node.selected_verification.assert_called_once_with('account',self.address)
        self.verifier.assert_called_once_with('account',self.address)

    def test_authenticated_absence_is_distinct_from_network_or_proof_failure(self):
        self.verifier.return_value['financial_account_exists']=False
        self.assertEqual(recipients.check(self.controller,self.address)['state'],'ABSENT')
        self.verifier.side_effect=ValueError('GG_FINANCIAL_ACCOUNT_INVALID')
        with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_ACCOUNT_INVALID'):
            recipients.check(self.controller,self.address)

    def test_export_preserves_the_verified_packet_and_refuses_overwrites_or_stale_proofs(self):
        document={'certificate':{'height':18446744073709551615},'expected_financial_account':self.address}
        self.proof=document
        with tempfile.TemporaryDirectory() as scratch,ArtifactBudget(Path(scratch)) as budget:
            target=budget.path/'proof.json'
            value=recipients.check(self.controller,'0x'+self.address,proof_path=str(target))
            self.assertEqual(target.read_bytes(),pack({**self.core,**document}))
            self.assertTrue(value['proof_export']['public_only'])
            self.assertFalse(value['payment_authorized'])
            with self.assertRaisesRegex(ValueError,'PUBLIC_FILE_EXISTS'):
                recipients.check(self.controller,self.address,proof_path=str(target))
            self.core['signed_header']['header']['time']='2023-11-14T22:12:20Z'
            invalid=budget.path/'stale.json'
            with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):
                recipients.check(self.controller,self.address,proof_path=str(invalid))
            self.assertFalse(invalid.exists())

    def test_unready_invalid_or_disconnected_target_never_queries_proof(self):
        with self.assertRaises(ValueError):recipients.check(self.controller,'0xbroken')
        self.controller.snapshot=lambda:{'node_ready':False,'connection_state':'CONNECTED'}
        with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):recipients.check(self.controller,self.address)
        self.node.selected_verification.assert_not_called()

    def test_source_or_contact_loss_during_verification_blocks_result(self):
        for change in ('node','restart','cancel','contact'):
            with self.subTest(change=change):
                self.controller.node=self.node;self.controller._cancel.clear()
                self.controller.snapshot=lambda:{'node_ready':True,'connection_state':'CONNECTED'}
                def verify(*a,**kw):
                    if change=='node':self.controller.node=object()
                    elif change=='restart':self.node._node=object()
                    elif change=='cancel':self.controller._cancel.set()
                    else:self.controller.snapshot=lambda:{'node_ready':True,'connection_state':'UNOBSERVED'}
                    return {'financial_account_exists':True,'certificate_height':42}
                self.verifier.side_effect=verify
                with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED|UNVERIFIABLE'):
                    recipients.check(self.controller,self.address)

    def test_old_certificate_or_mismatched_proof_height_is_not_current(self):
        self.core['signed_header']['header']['time']='2023-11-14T22:12:20Z'
        with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):recipients.check(self.controller,self.address)
        self.core['signed_header']['header']['time']='2023-11-14T22:13:20Z'
        self.verifier.return_value['certificate_height']=41
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):recipients.check(self.controller,self.address)

    def test_current_certificate_accepts_older_application_clock_for_membership_or_absence(self):
        self.core['state']['protocol']['time_ns']=str(self.now_ns-60_000_000_000)
        for exists,expected in ((True,'EXISTS'),(False,'ABSENT')):
            with self.subTest(exists=exists):
                self.verifier.return_value['financial_account_exists']=exists
                value=recipients.check(self.controller,self.address)
                self.assertEqual(value['state'],expected)
                self.assertFalse(value['payment_authorized'])

    def test_future_certificate_is_rejected_even_with_current_application_clock(self):
        self.core['signed_header']['header']['time']='2023-11-14T22:13:26Z'
        with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):
            recipients.check(self.controller,self.address)

    def test_certificate_age_limit_remains_five_seconds_in_both_directions(self):
        for stamp in ('2023-11-14T22:13:15Z','2023-11-14T22:13:25Z'):
            with self.subTest(stamp=stamp):
                self.core['signed_header']['header']['time']=stamp
                self.assertEqual(recipients.check(self.controller,self.address)['state'],'EXISTS')
        for stamp in ('2023-11-14T22:13:14.999999999Z','2023-11-14T22:13:25.000000001Z'):
            with self.subTest(stamp=stamp):
                self.core['signed_header']['header']['time']=stamp
                with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):
                    recipients.check(self.controller,self.address)

    def test_missing_or_malformed_certificate_time_is_never_replaced_by_application_time(self):
        for header in (None,{}, {'time':None},{'time':'invalid'},
                       {'time':'2023-11-14T22:13:20.0000000000Z'}):
            with self.subTest(header=header):
                self.core['signed_header']['header']=header
                with self.assertRaisesRegex(ValueError,'UNVERIFIABLE'):
                    recipients.check(self.controller,self.address)

    def test_cached_hint_expires_and_cannot_cross_helper_or_generation(self):
        now=time.time()
        value=dict(verified_at=now,expires_at=now+15,genesis_hash='g',generation=1,owner_instance='o')
        view=dict(source_current=True,recipient_check=value,genesis_hash='g',generation=1,owner_instance='o')
        self.assertEqual(local.current_recipient_check(view),value)
        for key,new in (('generation',2),('owner_instance','other'),('genesis_hash','other')):
            changed=deepcopy(view);changed[key]=new
            self.assertIsNone(local.current_recipient_check(changed))
        value['verified_at']=now-16
        self.assertIsNone(local.current_recipient_check(view))


if __name__=='__main__':unittest.main()
