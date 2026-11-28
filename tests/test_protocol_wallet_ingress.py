"""Wallet-only preactivation migration; public SDK seams, no actors or keys.

certified_state and wallet_registration_policy are explicit verification seams;
signed-header freshness and protected metadata admission run without a bypass.
"""
from contextlib import ExitStack
from copy import deepcopy
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_node_store as store
from backend import gg_financial_protocol as protocol,gg_financial_dag as financial
from backend import gg_protocol_operations as operations
from backend import gg_protocol_operation_submission as generic
from backend import gg_protocol_wallet_ingress as lane


class ProtectedMetadata:
    """Transactional metadata seam; real profile sealing has separate tests."""
    def __init__(self):
        self._meta={'descriptor':{'public_keys':['1'*64]}}
        self._lock=threading.RLock();self._lease=object();self._closed=False;self._failed=False
        self.saved={};self.writes=0;self.fail=False

    def _put(self,name,value):
        if self.fail:raise OSError('PUBLIC storage failure')
        self.saved[name]=deepcopy(value)

    def _write(self,operation):
        before=deepcopy(self._meta);saved=deepcopy(self.saved)
        try:operation()
        except BaseException:
            self._meta=before;self.saved=saved
            raise
        self.writes+=1


class WalletIngressTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.owner=ProtectedMetadata();self.pin={'genesis_hash':'a'*64}
        self.root='b'*64;self.sender='c'*64
        self.now_ns=1_700_000_000_000_000_000
        self.stack.enter_context(patch.object(lane.time,'time_ns',return_value=self.now_ns))
        self.core={'genesis_hash':self.pin['genesis_hash'],'state':{'height':20,'state_root':'d'*64,
            'protocol':{'time_ns':str(self.now_ns),'upgrade':{'proposal_root':self.root}}},
            'signed_header':{'header':{'time':'2023-11-14T22:13:20Z'}}}
        actor=SimpleNamespace(anchor=lambda:deepcopy(self.pin),_closed=False,_failed=False,_lease=object())
        self.node=SimpleNamespace(owner=self.owner,profile=actor,anchor=deepcopy(self.pin),
            _node=object(),_check_start=Mock(),binary='PUBLIC-unused',_stamp=None)
        self.node.certified_state=lambda:deepcopy(self.core)
        self.node.selected_proof=lambda kind,sender:deepcopy(self.core)
        self.stack.enter_context(patch.object(protocol,'validate_pin',side_effect=deepcopy))
        self.sdk=self.stack.enter_context(patch.object(operations,'wallet_registration_policy',side_effect=self.policy))
        self.stack.enter_context(patch.object(operations,'_wallet_policy_from_verified',side_effect=self.policy))
        self.account_exists=False;self.nonce=0
        self.account_sdk=self.stack.enter_context(patch.object(financial,'verify_account',side_effect=self.account))
        self.work=Mock(return_value=0)
        self.stack.enter_context(patch.object(generic,'_verify_operation',self.work))
        self.original={'intent':{'wallet':{'address':self.sender,'expires_height':'100'}},
            'fee':{'body':{'sender':self.sender,'nonce':'0','max_fee_atomic':'0'},'signature':'PUBLIC'}}
        self.operation={'schema':operations.OPERATION,'wallet':{'body':{},'work':{}}}
        self.decode=self.stack.enter_context(patch.object(operations,'decode_authorization',side_effect=lambda *a:deepcopy(self.original)))
        self.batch=self.stack.enter_context(patch.object(generic,'authorization_from_batch',
            side_effect=lambda *a:(b'PUBLIC exact authorization',deepcopy(self.operation))))

    def policy(self,packet,*args,**kwargs):
        active=packet['state']['height']>=30
        return {'active':active,'version':'8' if active else '7',
            'upgrade':deepcopy(packet['state']['protocol']['upgrade'])}

    def account(self,packet,pin,sender,**kwargs):
        return {'financial_account_verified':True,'financial_account_exists':self.account_exists,
            'financial_account':{'address':sender,'nonce':str(self.nonce),'balance_atomic':'0'} if self.account_exists else None}

    def activate(self):
        self.core['state'].update(height=30,state_root='e'*64)

    def installed(self):
        lane.install(self.owner,self.node);self.activate()

    def test_install_uses_live_inactive_sdk_core_and_freezes_it_without_generic_reset(self):
        snapshot=deepcopy(self.core)
        result=lane.install(self.owner,self.node,snapshot)
        self.assertEqual(result['state'],'WALLET_INGRESS_INSTALLED')
        self.assertEqual(self.sdk.call_count,1)
        self.assertNotIn(generic.META,self.owner._meta)
        self.assertEqual(lane.validate(self.owner)['install_proof'],snapshot)
        self.assertEqual(self.owner.saved[lane.META],self.owner._meta[lane.META])
        self.core['state']['height']=21
        self.assertEqual(lane.validate(self.owner)['install_proof']['state']['height'],20)
        lane.validate(self.owner,verify_proof=True)
        self.assertEqual(self.sdk.call_count,2)

    def test_first_bootstrap_after_activation_refuses_even_with_old_valid_inactive_proof(self):
        inactive=deepcopy(self.core);self.activate()
        with self.assertRaisesRegex(ValueError,'PREACTIVATION_REQUIRED'):
            lane.install(self.owner,self.node,inactive)
        self.assertNotIn(lane.META,self.owner._meta)
        self.assertEqual(self.owner.writes,0)

    def test_install_requires_current_owner_profile_epoch_and_fresh_certified_time(self):
        self.node.owner=object()
        with self.assertRaisesRegex(ValueError,'OWNER_CHANGED'):lane.install(self.owner,self.node)
        self.node.owner=self.owner;self.core['signed_header']['header']['time']='2023-11-14T22:13:10Z'
        with self.assertRaisesRegex(ValueError,'FRESH_CERTIFICATE_REQUIRED'):lane.install(self.owner,self.node)
        self.core['signed_header']['header']['time']='2023-11-14T22:13:20Z'
        def changed():
            self.node.profile=object()
            return deepcopy(self.core)
        self.node.certified_state=changed
        with self.assertRaisesRegex(ValueError,'OWNER_CHANGED'):lane.install(self.owner,self.node)
        self.assertEqual(self.owner.writes,0)

    def test_current_verified_header_accepts_older_application_clock_and_freezes_exact_core(self):
        self.core['state']['protocol']['time_ns']=str(self.now_ns-60_000_000_000)
        snapshot=deepcopy(self.core)
        result=lane.install(self.owner,self.node,snapshot)
        self.assertEqual(result['state'],'WALLET_INGRESS_INSTALLED')
        self.sdk.assert_called_once_with(snapshot,self.pin,binary=self.node.binary,stamp=None)
        self.assertEqual(lane.validate(self.owner)['install_proof'],snapshot)
        self.assertEqual(self.owner.writes,1)

    def test_old_or_future_header_rejects_current_application_clock_without_writes(self):
        for stamp in ('2023-11-14T22:13:14Z','2023-11-14T22:13:26Z'):
            with self.subTest(stamp=stamp):
                self.core['signed_header']['header']['time']=stamp
                with self.assertRaisesRegex(ValueError,'FRESH_CERTIFICATE_REQUIRED'):
                    lane.install(self.owner,self.node)
                self.assertEqual(self.owner.writes,0);self.assertNotIn(lane.META,self.owner._meta)

    def test_header_clock_limit_remains_five_seconds_in_both_directions(self):
        for stamp in ('2023-11-14T22:13:15Z','2023-11-14T22:13:25Z'):
            with self.subTest(stamp=stamp):
                self.core['signed_header']['header']['time']=stamp
                self.assertIn(lane.install(self.owner,self.node)['state'],
                    ('WALLET_INGRESS_INSTALLED','WALLET_INGRESS_ALREADY_INSTALLED'))
        for stamp in ('2023-11-14T22:13:14.999999999Z','2023-11-14T22:13:25.000000001Z'):
            with self.subTest(stamp=stamp):
                self.core['signed_header']['header']['time']=stamp
                with self.assertRaisesRegex(ValueError,'FRESH_CERTIFICATE_REQUIRED'):
                    lane.install(self.owner,self.node)
        self.assertEqual(self.owner.writes,1)

    def test_missing_or_malformed_header_never_falls_back_to_application_clock(self):
        for signed in (None,{}, {'header':None}, {'header':{}}, {'header':{'time':None}},
                       {'header':{'time':'invalid'}}, {'header':{'time':'2023-11-14T22:13:20.0000000000Z'}}):
            with self.subTest(signed_header=signed):
                self.core['signed_header']=signed
                with self.assertRaisesRegex(ValueError,'FRESH_CERTIFICATE_REQUIRED'):
                    lane.install(self.owner,self.node)
        del self.core['signed_header']
        with self.assertRaisesRegex(ValueError,'FRESH_CERTIFICATE_REQUIRED'):
            lane.install(self.owner,self.node)
        self.assertEqual(self.owner.writes,0);self.assertNotIn(lane.META,self.owner._meta)

    def test_fresh_header_never_replaces_sdk_installation_verification(self):
        self.sdk.side_effect=ValueError('PUBLIC live SDK certificate rejected')
        with patch.object(lane,'certificate_time_ns') as clock:
            with self.assertRaisesRegex(ValueError,'live SDK certificate rejected'):
                lane.install(self.owner,self.node)
            clock.assert_not_called()
        self.assertEqual(self.owner.writes,0);self.assertNotIn(lane.META,self.owner._meta)

    def test_install_rejects_stale_review_and_existing_generic_history(self):
        stale=deepcopy(self.core);stale['state']['state_root']='f'*64
        with self.assertRaisesRegex(ValueError,'INSTALL_CONTEXT_CHANGED'):lane.install(self.owner,self.node,stale)
        self.owner._meta[generic.META]=generic.initial('1'*64)
        before=deepcopy(self.owner._meta[generic.META])
        with self.assertRaisesRegex(ValueError,'LEGACY_ONLY'):lane.install(self.owner,self.node)
        self.assertEqual(self.owner._meta[generic.META],before)
        self.assertNotIn(lane.META,self.owner._meta)

    def test_readcap_requires_same_pin_and_upgrade_root_and_does_not_call_sdk(self):
        self.installed();self.sdk.reset_mock()
        self.assertTrue(lane.supported(self.owner,self.pin,upgrade_root=self.root))
        self.assertFalse(lane.supported(self.owner,{'genesis_hash':'f'*64}))
        self.assertFalse(lane.supported(self.owner,self.pin,upgrade_root='f'*64))
        self.sdk.assert_not_called()

    def test_legacy_route_claims_wallet_once_across_wrappers_and_saved_metadata_reload(self):
        self.installed()
        identifier=generic.claim_relay_operation(self.owner,self.node,b'PUBLIC first wrapper')
        self.work.assert_called_once()
        self.assertIn(identifier,self.owner.saved[lane.META]['active'])
        self.owner._meta[lane.META]=deepcopy(self.owner.saved[lane.META])
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            generic.claim_relay_operation(self.owner,self.node,b'PUBLIC second wrapper')
        self.assertEqual(len(lane.validate(self.owner)['active']),1)
        self.assertNotIn(generic.META,self.owner._meta)

    def test_prepared_wallet_only_claim_rechecks_epoch_and_installed_lane_without_rpc(self):
        self.installed();writes=self.owner.writes
        prepared=generic.prepare_relay_operation(self.owner,self.node,b'PUBLIC first wrapper')
        self.assertEqual(self.owner.writes,writes);self.assertEqual(lane.validate(self.owner)['active'],{})
        epoch=self.node._node
        with patch.object(self.node,'selected_proof',side_effect=AssertionError('nested RPC during claim')):
            self.node._node=object()
            with self.assertRaisesRegex(ValueError,'OWNER_CHANGED'):prepared()
            self.node._node=epoch
            self.owner._meta[generic.META]=generic.initial(self.owner._meta['descriptor']['public_keys'][0])
            with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):prepared()
            del self.owner._meta[generic.META]
            self.assertEqual(self.owner.writes,writes)
            identifier=prepared()
        self.assertIn(identifier,lane.validate(self.owner)['active'])
        self.assertEqual(self.owner.writes,writes+1)

    def test_ordinary_legacy_kinds_remain_denied_and_never_reach_account_or_work(self):
        self.installed()
        for kind in ('cancel','producer','committee','upgrade'):
            self.original['intent']={kind:{}}
            with self.assertRaisesRegex(ValueError,'LEGACY_OPERATION_HISTORY_UNKNOWN'):
                generic.claim_relay_operation(self.owner,self.node,b'PUBLIC ordinary operation')
        self.account_sdk.assert_not_called();self.work.assert_not_called()
        self.assertEqual(lane.validate(self.owner)['active'],{})

    def test_fee_nonce_sender_or_existing_account_cannot_consume_a_claim(self):
        self.installed()
        for name,value in (('nonce','1'),('max_fee_atomic','1'),('sender','f'*64)):
            original=self.original['fee']['body'][name];self.original['fee']['body'][name]=value
            with self.assertRaisesRegex(ValueError,'WALLET_FEE_AUTHORIZATION'):
                lane.claim(self.owner,self.node,b'PUBLIC invalid fee')
            self.original['fee']['body'][name]=original
        self.account_exists=True;self.nonce=1
        with self.assertRaisesRegex(ValueError,'ALREADY_REGISTERED'):lane.claim(self.owner,self.node,b'PUBLIC consumed nonce')
        self.work.assert_not_called();self.assertEqual(lane.validate(self.owner)['active'],{})

    def test_wrong_upgrade_unverified_work_and_storage_failure_never_admit(self):
        self.installed();self.core['state']['protocol']['upgrade']['proposal_root']='f'*64
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):lane.claim(self.owner,self.node,b'PUBLIC wrong upgrade')
        self.core['state']['protocol']['upgrade']['proposal_root']=self.root
        self.work.side_effect=ValueError('PUBLIC invalid work')
        with self.assertRaisesRegex(ValueError,'invalid work'):lane.claim(self.owner,self.node,b'PUBLIC invalid work')
        self.work.side_effect=None;self.owner.fail=True
        with self.assertRaises(OSError):lane.claim(self.owner,self.node,b'PUBLIC failed durable claim')
        self.assertEqual(lane.validate(self.owner)['active'],{})

    def test_capacity_applies_backpressure_until_certified_expiration(self):
        self.installed()
        with patch.object(lane,'MAX_ACTIVE',1):
            lane.claim(self.owner,self.node,b'PUBLIC first')
            before=deepcopy(lane.validate(self.owner)['active'])
            self.original['fee']['signature']='PUBLIC different exact authorization'
            with self.assertRaisesRegex(ValueError,'ACTIVE_LIMIT'):lane.claim(self.owner,self.node,b'PUBLIC second')
            self.assertEqual(lane.validate(self.owner)['active'],before)
            self.core['state'].update(height=101,state_root='f'*64)
            self.assertEqual(generic.retire_relay_operations(self.owner,self.node),1)
            self.assertEqual(lane.validate(self.owner)['active'],{})

    def test_retirement_needs_sdk_consumption_or_expiration_and_preserves_floor(self):
        self.installed();lane.claim(self.owner,self.node,b'PUBLIC wallet')
        self.core['state'].update(height=31,state_root='f'*64)
        self.assertEqual(lane.retire(self.owner,self.node),0)
        self.account_sdk.side_effect=ValueError('PUBLIC SDK rejected')
        self.assertEqual(lane.retire(self.owner,self.node),0)
        self.account_sdk.side_effect=self.account;self.account_exists=True;self.nonce=1
        self.assertEqual(lane.retire(self.owner,self.node),1)
        self.account_exists=False;self.nonce=0;self.core['state'].update(height=30,state_root='e'*64)
        with self.assertRaisesRegex(ValueError,'PROOF_REWIND'):lane.claim(self.owner,self.node,b'PUBLIC old valid proof')
        self.core['state'].update(height=31,state_root='d'*64)
        with self.assertRaisesRegex(ValueError,'PROOF_CONFLICT'):lane.claim(self.owner,self.node,b'PUBLIC conflicting proof')

    def test_frozen_certificate_is_reverified_on_recovery_and_metadata_budget_is_registered(self):
        self.installed()
        self.assertEqual(store.OPTIONAL_META_LIMITS[lane.META],2*1024*1024)
        self.sdk.side_effect=ValueError('PUBLIC frozen SDK certificate rejected')
        with self.assertRaisesRegex(ValueError,'frozen SDK certificate rejected'):
            lane.validate(self.owner,verify_proof=True)


if __name__=='__main__':unittest.main()
