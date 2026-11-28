"""Protected protocol profile/inbox boundaries, using real local signatures.

SDK lookup is an explicitly incomplete policy seam here. These tests never
claim that such a seam is a certificate, execution, balance or live network;
the combined native/owned-node suite must independently verify those facts.
All files and keys belong to disposable test roots.
"""
import base64
from contextlib import ExitStack,nullcontext
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import threading
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_consensus_profile as validators,gg_financial_account as accounts
from backend import gg_financial_protocol as protocol,gg_financial_economy as economy
from backend import gg_financial_dag as financial,gg_financial_wire as wire
from backend import gg_protocol_inbox as inbox,gg_protocol_operations as operations
from backend import gg_observer_profile as observers
from backend import gg_protocol_runtime as runtime
from backend import gg_consensus as native
from backend.gg_financial_pool import PoolBook
from backend import gg_node_store as nodes,portable_wallet_vault as vault
from backend.gg_ed25519 import SIGNATURE_PROFILE,verify_signature
from backend.gg_node_store import pack,unpack
from tests.test_durable_node_store import configuration
from tests.test_financial_general_clients import public_key
from tests.test_financial_account import policy_packet,account_policy


def public_protocol_pin(member=None,*,reward_account=None):
    """Reproducible public TESTNET fixture, with explicit easy test-only work."""
    committee=[]
    for index in range(4):
        fields=('validator_key','node_key','account_key','owner_peer_key')
        row={name:public_key(200+index*4+offset).pubkey().hex() for offset,name in enumerate(fields)}
        row['power']='1';committee.append(row)
    if member is not None:committee[0]={name:member[name] for name in committee[0]}
    committee.sort(key=lambda row:row['validator_key'])
    owner,node,producer,reward=[public_key(300+index) for index in range(4)]
    source={'allowed_producers':[],'native_chain_id':'ggnet:'+'c'*24,'network_id':'d'*64,
            'policy':financial.policy(protocol.SOURCE),'producers':[producer.pubkey().hex()],
            'schema':protocol.SOURCE,'signature_profile':SIGNATURE_PROFILE,'started_at_ns':'1700000000000000000'}
    genesis={'accounts':None,'chain_id':source['native_chain_id'],'decimals':6,
             'financial_accounts':{'allocations':[{'address':public_key(0).pubkey().hex(),'balance_atomic':'1000000000000'}],
                                   'max_accounts':'4294967296','schema':'gg.financial.account-genesis.v1'},
             'financial_dag':source,'genesis_time_unix':1700000000,'schema':protocol.GENESIS,
             'supply_atomic':'1000000000000','symbol':'GG-TEST','validators':[row['validator_key'] for row in committee]}
    body={'chain_id':genesis['chain_id'],'label_utf8':base64.b64encode(b'Public test producer').decode(),
          'network_id':source['network_id'],'node_key':node.pubkey().hex(),'nonce':'e'*64,
          'owner_peer_key':owner.pubkey().hex(),'platform':'linux','producer_key':producer.pubkey().hex(),
          'reward_account':reward.pubkey().hex() if reward_account is None else reward_account,
          'schema':'gg.financial.producer-registration.v1','unused_key_policy':protocol.UNUSED_KEY_POLICY}
    message=b'GG-FINANCIAL-PRODUCER-REGISTRATION-v1\0'+pack(body)
    invite={'body':body,'node_signature':node.sign_message(message).hex(),'owner_signature':owner.sign_message(message).hex(),
            'producer_signature':producer.sign_message(message).hex()}
    genesis['protocol']={'committee':{'epoch':'0','members':committee,'schema':'gg.financial.public-committee.v1'},
        'economics':{'epoch_reward_atomic':'64000','epoch_seconds':'10','fee_per_byte_atomic':'1','halving_epochs':'100',
                     'initial_supply_atomic':genesis['supply_atomic'],'max_supply_atomic':'2000000000000','min_fee_atomic':'10',
                     'schema':'gg.financial.economic-policy.v1','tail_reward_atomic':'1','treasury_account':'','treasury_bps':0},
        'environment':'TESTNET','expected_blocks_per_epoch':'1000','initial_producers':[invite],'initial_work_target':'f'*64,
        'max_committee_change_bps':3333,'max_epoch_participants':'65536','max_producer_entries':'4294967296',
        'max_work_heights':'64','max_work_target':'f'*64,'min_work_target':'0'*63+'1','registration_work_target':'f'*64,
        'schema':'gg.financial.protocol-genesis.v1'}
    return protocol.validate_pin({'genesis':genesis,'genesis_hash':hashlib.sha256(pack(genesis)).hexdigest()})


def originals(trust,*,start=0,count=3,signer=None):
    signer=public_key(0) if signer is None else signer;rows=[]
    for nonce in range(start,start+count):
        body=protocol.quote_payment(trust['genesis'],trust['genesis_hash'],signer.pubkey().hex(),public_key(50).pubkey().hex(),'1',nonce)
        rows.append({'body':body,'signature':signer.sign_message(pack(body)).hex()})
    return pack({'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':trust['genesis_hash'],'payments':rows})


class ProducerInviteVerificationTests(unittest.TestCase):
    def test_reuse_is_bound_to_exact_invite_signature_and_body(self):
        genesis=public_protocol_pin()['genesis']
        invite=genesis['protocol']['initial_producers'][0]
        cache=protocol._verify_producer_invite_signature
        cache.cache_clear()
        self.addCleanup(cache.cache_clear)
        with patch.object(protocol,'verify_signature',wraps=verify_signature) as checked:
            self.assertEqual(protocol.validate_invite(invite,genesis),invite)
            self.assertEqual(protocol.validate_invite(deepcopy(invite),genesis),invite)
            self.assertEqual(checked.call_count,3)
            changed=deepcopy(invite)
            changed['body']['platform']='termux'
            with self.assertRaisesRegex(ValueError,'GG_ED25519_SIGNATURE'):
                protocol.validate_invite(changed,genesis)
            changed=deepcopy(invite)
            changed['node_signature']=invite['owner_signature']
            with self.assertRaisesRegex(ValueError,'GG_ED25519_SIGNATURE'):
                protocol.validate_invite(changed,genesis)
            self.assertEqual(checked.call_count,5)

    def test_validated_public_pin_is_detached_and_new_proofs_still_reach_sdk(self):
        trust=public_protocol_pin()
        pin=protocol.VerifiedProtocolPin(trust)
        expected=pin.document()
        trust['genesis']['symbol']='GG'
        pin.document()['genesis']['symbol']='GG'
        self.assertEqual(pin.document(),expected)
        packet={**deepcopy(expected),'state':{'height':1}}
        with patch.object(native,'_verify_public',return_value={'verified':True}) as verify:
            self.assertEqual(protocol.verify_selected(packet,pin,binary=Path('PUBLIC-verifier')),
                             {'verified':True})
            packet['genesis']['symbol']='GG'
            with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_PROTOCOL_PROOF'):
                protocol.verify_selected(packet,pin,binary=Path('PUBLIC-verifier'))
            verify.assert_called_once()


class ProtocolProfileInboxTests(unittest.TestCase):
    def test_full_replica_audit_is_local_and_distinct_from_validator_audit(self):
        self.stack.enter_context(patch.object(observers,'ROOT',Path(self.temp.name)/'observers'))
        packet={'schema':'gg.consensus.proof.v1',**deepcopy(self.pin),
                'state':{'height':8,'state_root':'a'*64},
                'signed_header':{'header':{'height':'9'},'commit':{'block_id':{'hash':'b'*64}}}}
        receipt={'schema':validators.STARTUP_AUDIT_SCHEMA,'genesis_hash':self.pin['genesis_hash'],
            'source':financial.source_hash(self.pin['genesis']['financial_dag']),'certificate_height':9,
            'certificate_block':'b'*64,'state_root':'a'*64,'journal':'c'*64,'time_ns':'1000',
            'next_segment':1,'cache_sha256':'d'*64,'archives':{'segments':0,'digest':'e'*64}}
        def profile(name,*,native=True):
            item=observers.ObserverProfile.create_for_protocol(name,self.owner,self.pin,label=name)
            self.profiles.append(item);item.remember_certificate(packet)
            if native:
                self.assertTrue(item.claim_native_start())
                path=item.root/'native';path.mkdir(mode=0o700);observers.set_private_mode(path,0o700)
            return item
        first=profile('Replica')
        self.assertFalse(hasattr(first,'native_signers'))
        before=first._db.execute('SELECT record FROM state WHERE id=1').fetchone()
        self.assertTrue(first.remember_startup_audit(receipt))
        self.assertEqual(first._db.execute('SELECT record FROM state WHERE id=1').fetchone(),before)
        first.close();first=observers.ObserverProfile.open('Replica');self.profiles.append(first)
        file=first.root/validators.STARTUP_AUDIT_FILE;original=file.read_bytes()
        self.assertEqual(first.public_startup_audit(),receipt)
        _,_,_,binding=first._startup_audit_context()
        validator_message=validators.STARTUP_AUDIT_DOMAIN+pack({'binding':binding,'receipt':receipt})
        wrong_role=first.native_node_signer().sign_message(validator_message).hex()
        file.write_bytes(pack({'receipt':receipt,'signature':wrong_role}))
        self.assertIsNone(first.public_startup_audit())
        file.write_bytes(original)
        other=profile('Other')
        foreign=other.root/validators.STARTUP_AUDIT_FILE
        foreign.write_bytes(original);observers.set_private_mode(foreign,0o600)
        self.assertIsNone(other.public_startup_audit())
        archive=profile('Archive',native=False)
        self.assertFalse(archive.remember_startup_audit(receipt))
        archive.prepare_recovery('f'*64,packet)
        archive.finish_recovery('f'*64,packet)
        self.assertFalse(archive.supports_startup_audit())
        self.assertIsNone(archive.public_startup_audit())

    def test_public_light_certificate_floor_survives_without_claiming_local_sdk_history(self):
        self.stack.enter_context(patch.object(observers,'ROOT',Path(self.temp.name)/'observers'))
        pin=public_protocol_pin()
        profile=observers.ObserverProfile.create_for_protocol('Light',self.owner,pin,label='Light profile')
        self.profiles.append(profile)
        # This is solely a structural journal policy seam, not an SDK proof.
        # The real four-SDK/light integration verifies cryptography separately.
        packet={'schema':'gg.consensus.proof.v1',**deepcopy(pin),
                'state':{'height':1,'state_root':'a'*64},
                'signed_header':{'header':{'height':'2'},'commit':{'block_id':{'hash':'b'*64}}}}
        self.assertFalse(profile.snapshot()['native_started'])
        profile.remember_certificate(packet)
        profile.close()
        profile=observers.ObserverProfile.open('Light');self.profiles.append(profile)
        self.assertEqual(profile.public_certificate(),packet)
        self.assertFalse(profile.snapshot()['native_started'])
        self.assertFalse((profile.root/'native').exists())
        older=deepcopy(packet);older['state']['height']=0;older['signed_header']['header']['height']='1'
        with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):profile.remember_certificate(older)
        # Claiming a future full replica's first bootstrap remains fresh.
        self.assertTrue(profile.claim_native_start())

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-public-profiles-');self.addCleanup(self.temp.cleanup)
        self.stack=ExitStack();self.addCleanup(self.stack.close);root=Path(self.temp.name)
        self.stack.enter_context(patch.object(nodes,'ROOT',root/'nodes'))
        self.stack.enter_context(patch.object(validators,'ROOT',root/'validators'))
        self.stack.enter_context(patch.object(accounts,'ROOT',root/'accounts'))
        self.stack.enter_context(vault.session('PUBLIC disposable protocol profile test password'))
        self.profiles=[];self.addCleanup(self.close_profiles)
        self.owner=nodes.NodeProfile.create('Owner',configuration());self.profiles.append(self.owner)
        self.pin=public_protocol_pin()

    def close_profiles(self):
        for item in reversed(self.profiles):item.close()

    def account(self,name='Gov'):
        item=accounts.AccountProfile.create(name,label='Public governance wallet');self.profiles.append(item);return item

    def validator(self,account,name='Validator'):
        item=validators.ValidatorProfile.create_for_protocol(name,self.owner,label='Public validator',p2p_port=22101,account=account)
        self.profiles.append(item);return item

    def bound_validator(self):
        wallet=self.account();profile=self.validator(wallet)
        member={**profile.public_invite()['body'],'power':'1'};pin=public_protocol_pin(member)
        profile.bind_protocol(pin,account=wallet);return profile,wallet,pin

    def test_existing_local_validator_selects_exact_scoped_profiles_and_releases_leases(self):
        self._check_existing_local_validator_start(explicit_root=False)

    def test_existing_local_validator_selects_explicit_root_over_terminal_default(self):
        self._check_existing_local_validator_start(explicit_root=True)

    def test_missed_linked_wallet_mining_schedule_leaves_original_validator_running(self):
        self._check_existing_local_validator_start(explicit_root=True, missed_schedule=True)

    def test_stopping_linked_wallet_mining_before_wallet_load_keeps_validator_running(self):
        self._check_existing_local_validator_start(explicit_root=True, cancelled_schedule=True)

    def _check_existing_local_validator_start(self, *, explicit_root, missed_schedule=False,cancelled_schedule=False):
        from backend import gg_local_testnet
        from backend.gg_local_testnet_worker import LocalTestnetTopology
        from backend.gg_consensus_membership import validate_invite

        root=Path(self.temp.name)/'local-testnet'
        scope=root/'data'/'goldgoblins'
        with patch.object(nodes,'ROOT',scope/'dag-nodes'), \
                patch.object(validators,'ROOT',scope/'consensus-validators'), \
                patch.object(accounts,'ROOT',scope/'financial-accounts'):
            owner=nodes.NodeProfile.create('Owner',configuration())
            self.profiles.append(owner)
            with patch.object(self,'owner',owner):
                validator,wallet,pin=self.bound_validator()
            validator.claim_native_start()
            (validator.root/'native').mkdir()
            invite=validate_invite(validator.public_invite())
            profiles=(owner,validator,wallet)
            paths=[item.root for item in profiles]
            for item in reversed(profiles):
                item.close()

        controller=runtime.ProtocolRuntime()
        self.addCleanup(controller.close)
        plan={'owner_profile':owner.name,'native_profile':validator.name,'account_profiles':[wallet.name],
              'role':'VALIDATOR'}
        settings={'public_fixture':True}
        args={'index':0,'genesis_hash':pin['genesis_hash'],'expected_generation':0}
        default_root=root
        if explicit_root:
            args['testnet_root']=str(root)
            default_root=root.with_name('independent-terminal-testnet')
            args['work_budget']={'overall':100,'cpu':5,'gpu':5,'network':100}
            args['mining']={'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
                            'start_at_unix_ms':runtime.time.time_ns()//10**6+60_000}
        entered=threading.Event();release=threading.Event();open_account=accounts.AccountProfile.open
        self.addCleanup(release.set)
        node=Mock(anchor=pin,_stop_signal=threading.Event(),_node=object(),_tip=(7,'a'*64),
            binary=Path('PUBLIC-owned-native-verifier'),_stamp=(20,30))
        node.process_ready.return_value=True
        def start_native(profile,settings,*,generation,linked_wallet,work_budget=None):
            controller.node=node
            controller._local_validator_wallet=(linked_wallet[0],linked_wallet[2],'VERIFYING')
            controller._bind_operator_start(node)
            controller._start_local_validator_wallet(node,generation,*linked_wallet)
            return {'state':'RECOVERING'}
        def load(name,*,binary,stamp,directory,check,expected_anchor,expected_address,replay_progress,payment_replay_progress):
            self.assertEqual((expected_anchor,expected_address),(pin,invite['account_key']))
            self.assertIs(binary,node.binary)
            self.assertIs(stamp,node._stamp)
            replay_progress(2,5)
            payment_replay_progress(3,5,64,160)
            entered.set()
            if not release.wait(5):raise RuntimeError('fixture wallet release timeout')
            return open_account(name,binary=binary,stamp=stamp,directory=directory,check=check,expected_anchor=expected_anchor,
                expected_address=expected_address,replay_progress=replay_progress)
        with patch.object(gg_local_testnet,'ROOT',default_root), \
                patch.object(gg_local_testnet,'live_owner',return_value=None), \
                patch.object(LocalTestnetTopology,'validator_start',return_value=(plan,settings,pin,invite)) as read_plan, \
                patch.object(runtime.vault,'provider',return_value='WINDOWS_DPAPI'), \
                patch.object(accounts.AccountProfile,'open',side_effect=load), \
                 patch.object(controller,'_start_native_node',side_effect=start_native) as start, \
                 patch.object(controller,'_start_extras') as extras, \
                 patch.object(controller,'_mining_account_source') as mining_source:
            with self.assertRaisesRegex(ValueError,'CONNECTION_CANCELLED'):
                controller.dispatch('protocol.local_validator_start',{**args,'expected_generation':2})
            if explicit_root:
                for invalid in (None,True,'relative-testnet'):
                    with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_ROOT'):
                        controller.dispatch('protocol.local_validator_start',{**args,'testnet_root':invalid})
                for invalid in (None,{'cpu':0},{'gpu':True},{'unknown':5}):
                    with self.assertRaisesRegex(ValueError,'GG_DAG_RESOURCE'):
                        controller.dispatch('protocol.local_validator_start',{**args,'work_budget':invalid})
            read_plan.assert_not_called()
            if explicit_root:
                invalid={**args['mining'],'start_at_unix_ms':runtime.time.time_ns()//10**6-1}
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_MINING_START_TIME$'):
                    controller.dispatch('protocol.local_validator_start',{**args,'mining':invalid})
                start.assert_not_called()
                self.assertIsNone(controller.owner)
                read_plan.reset_mock()
            self.assertEqual(controller.dispatch('protocol.local_validator_start',args)['state'],'RECOVERING')
            read_plan.assert_called_once_with(0,pin['genesis_hash'])
            self.assertTrue(entered.wait(3))
            self.assertIs(controller.node,node)
            self.assertEqual(controller.accounts,{})
            self.assertEqual(controller._local_validator_wallet[3],{'done':'2','total':'5','percent':40,
                'payments':{'batch':'3','done':'64','total':'160','percent':40}})
            if explicit_root:
                self.assertIsNone(controller._operator_start_request)
                self.assertEqual(controller._operator_pending['linked_mining_account'],(wallet.name,invite['account_key']))
                controller._advance_operator_start(True)
                self.assertEqual(controller._operator_start_state,'WAITING_FOR_WALLET')
                extras.assert_not_called()
                mining_source.assert_not_called()
                if cancelled_schedule:
                    with patch.object(controller,'snapshot',return_value={}):
                        controller.dispatch('protocol.mine_stop',{})
                    self.assertIsNone(controller._operator_pending)
                    self.assertEqual(controller._operator_start_state,'NODE_STARTED')
                    self.assertFalse(controller._cancel.is_set())
                    # A later explicit job's shared worker reset cannot revive
                    # the startup request that was consumed by mine_stop.
                    controller._mine_cancel.clear()
            with self.assertRaisesRegex(ValueError,'WALLET_PENDING_OR_UNAVAILABLE'):
                controller.dispatch('protocol.account_open',{'profile':wallet.name})
            release.set()
            controller._local_validator_wallet_thread.join(5)
            self.assertFalse(controller._local_validator_wallet_thread.is_alive())
            opened=(controller.owner,controller.validators[validator.name],controller.accounts[wallet.name])
            self.assertEqual([item.root for item in opened],paths)
            overrides={'work_budget':args['work_budget']} if explicit_root else {}
            start.assert_called_once_with(opened[1],settings,generation=1,
                linked_wallet=(wallet.name,scope/'financial-accounts',invite['account_key']),**overrides)
            self.assertEqual(opened[2].snapshot()['signed_batches'],0)
            if explicit_root and not cancelled_schedule:
                controller._advance_operator_start(True)
                self.assertEqual(controller._operator_start_state,'WAITING_FOR_WALLET')
                extras.assert_not_called()
                mining_source.assert_not_called()

                # This is only a projection of a poll result. It does not assert
                # that the unit fixture has a real certificate or signed queue.
                opened[2]._tip=node._tip
                controller._verified_node=node
                controller._verified_epoch=object()
                controller._view={'connection_state':'CONNECTED'}
                controller._account_views=[{'profile':wallet.name,'address':invite['account_key'],
                                            'certificate_height':node._tip[0]}]
                controller._advance_operator_start(True)
                self.assertEqual(controller._operator_start_state,'WAITING_FOR_WALLET')
                extras.assert_not_called()
                mining_source.assert_not_called()

                controller._verified_epoch=node._node
                if missed_schedule:
                    with patch.object(runtime.time,'time_ns',return_value=args['mining']['start_at_unix_ms']*10**6):
                        controller._advance_operator_start(True)
                    self.assertEqual(controller._operator_start_state,'NODE_STARTED')
                    self.assertEqual(controller._operator_start_error,'GG_PROTOCOL_MINING_START_MISSED')
                    self.assertIs(controller.node,node)
                    self.assertFalse(controller._cancel.is_set())
                    mining_source.assert_not_called()
                else:
                    mining_source.return_value=(opened[2],'99')
                    controller._advance_operator_start(True)
                    self.assertEqual(controller._operator_start_state,'READY')
                    mining_source.assert_called_once_with(wallet.name,0)
                    config={**plan,'producer':True,'mining':{**args['mining'],'account_profile':wallet.name,
                                                            'account_nonce_limit':'99'}}
                    extras.assert_called_once_with(config,node,operator=True)
                self.assertIsNone(controller._operator_pending)
                controller._advance_operator_start(True)
                self.assertEqual(extras.call_count,0 if missed_schedule else 1)
            if cancelled_schedule:
                controller._advance_operator_start(True)
                self.assertIs(controller.node,node)
                extras.assert_not_called()
                mining_source.assert_not_called()
            controller.dispatch('protocol.node_stop',{})
            self.assertTrue(all(item._closed for item in opened))
            self.assertIsNone(controller._local_validator_index)

            # The same scoped files can be opened again. A substituted
            # account binding must fail before starting and release every lease.
            start.reset_mock()
            read_plan.return_value=(plan,settings,pin,{**invite,'account_key':'0'*64})
            with self.assertRaisesRegex(ValueError,'VALIDATOR_SOURCE_CHANGED'):
                controller.dispatch('protocol.local_validator_start',{**args,'expected_generation':2})
            start.assert_not_called()
            self.assertIsNone(controller.owner)
            self.assertEqual(controller.validators,{})
            self.assertEqual(controller.accounts,{})

    def test_linked_validator_wallet_refuses_wrong_key_and_disposes_a_late_open(self):
        controller=runtime.ProtocolRuntime()
        self.addCleanup(controller.close)
        profile=Mock(anchor=lambda:self.pin,public_address=lambda:'a'*64)
        node=Mock(anchor=self.pin,_stop_signal=threading.Event())
        controller.node=node
        controller._connection_generation=generation=0
        with patch.object(accounts.AccountProfile,'open',return_value=profile):
            controller._start_local_validator_wallet(node,generation,'Gov',Path('unused'),'b'*64)
            controller._local_validator_wallet_thread.join(3)
        self.assertEqual(controller._local_validator_wallet,('Gov','b'*64,'UNAVAILABLE'))
        self.assertFalse(controller.accounts)
        profile.close.assert_called_once()
        profile.reset_mock()

        def cancelled(*args,**kwargs):
            controller.request_stop()
            return profile
        with patch.object(accounts.AccountProfile,'open',side_effect=cancelled):
            controller._start_local_validator_wallet(node,generation,'Gov',Path('unused'),'a'*64)
            controller._local_validator_wallet_thread.join(3)
        self.assertFalse(controller.accounts)
        profile.close.assert_called_once()

    def test_linked_validator_wallet_rejects_a_changed_owned_verifier(self):
        wallet=self.account();address=wallet.public_address();wallet.bind(self.pin)
        packet=policy_packet(self.pin,address)
        packet['financial_account']['proof']={'address':address}
        with patch.object(financial,'verify_account',side_effect=account_policy):
            wallet.remember_account(packet)
        wallet.close()
        binary=Path(self.temp.name)/'disposable-owned-verifier'
        binary.write_bytes(b'PUBLIC verified test executable identity')
        stat=binary.stat();stamp=(stat.st_size,stat.st_mtime_ns)
        binary.write_bytes(b'PUBLIC changed')
        controller=runtime.ProtocolRuntime();self.addCleanup(controller.close)
        node=Mock(anchor=self.pin,_stop_signal=threading.Event(),binary=binary,_stamp=stamp)
        controller.node=node;controller._connection_generation=0
        with patch.object(native,'_pack_checked_proof',wraps=native._pack_checked_proof) as checked:
            controller._start_local_validator_wallet(node,controller._connection_generation,wallet.name,wallet.root.parent,address)
            controller._local_validator_wallet_thread.join(3)
        checked.assert_called_once()
        self.assertEqual(checked.call_args.args[1:],(binary,stamp))
        self.assertEqual(controller._local_validator_wallet,(wallet.name,address,'UNAVAILABLE'))
        self.assertFalse(controller.accounts)

    def book(self):return inbox.ProtocolInbox(self.owner,self.pin)

    def packet(self,nonce=0,*,height=1):return policy_packet(self.pin,public_key(0).pubkey().hex(),nonce=nonce,height=height)

    def test_validator_references_one_independent_wallet_and_preserves_it_cold(self):
        wallet=self.account();profile=self.validator(wallet);invite=profile.public_invite()
        self.assertEqual(len(profile._keys),2);self.assertEqual(len(profile._body['protected_keys']),2)
        self.assertEqual(profile.account_reference(),{'profile':'Gov','public_key':wallet.public_address()})
        self.assertEqual(invite['body']['account_key'],wallet.public_address())
        self.assertNotIn(wallet.public_address(),[row['public'] for row in profile._body['protected_keys']])
        public=[key.pubkey().hex() for key in profile.native_signers()]
        profile.close();reopened=validators.ValidatorProfile.open('Validator');self.profiles.append(reopened)
        self.assertEqual(reopened.public_invite(),invite);self.assertEqual(reopened.account_reference()['profile'],'Gov')
        self.assertEqual([key.pubkey().hex() for key in reopened.native_signers()],public)
        with self.assertRaisesRegex(ValueError,'PROFILE_IN_USE'):accounts.AccountProfile.open('Gov')
        self.assertEqual(wallet.snapshot()['signed_batches'],0)

    def test_invalid_validator_membership_cannot_bind_its_wallet(self):
        wallet=self.account();profile=self.validator(wallet)
        with self.assertRaisesRegex(ValueError,'NOT_A_MEMBER'):profile.bind_protocol(self.pin,account=wallet)
        self.assertIsNone(wallet.anchor());self.assertIsNone(profile.anchor())

    def test_bound_validator_requires_the_actual_leased_referenced_wallet(self):
        profile,wallet,pin=self.bound_validator();other=self.account('Other')
        self.assertEqual(wallet.anchor(),pin)
        with self.assertRaisesRegex(ValueError,'OWNED_ACCOUNT_REQUIRED'):profile.bind_protocol(pin,account=other)
        wallet.close()
        with self.assertRaisesRegex(ValueError,'OWNED_ACCOUNT_REQUIRED'):profile.bind_protocol(pin,account=wallet)
        self.assertEqual(profile.anchor(),pin)

    def test_owned_witness_is_verified_at_the_protected_wallet_boundary(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        wallet=self.account();wallet.bind(self.pin)
        address=wallet.public_address()
        packet=policy_packet(self.pin,address,height=2)
        response=packet.pop('financial_account');packet.pop('expected_financial_account')
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._fault='';node._packet=deepcopy(packet)
        node.process_ready=lambda:True
        node.anchor=self.pin;node.binary=Path('PUBLIC-verifier');node._stamp=None
        node._query=Mock(return_value=response)
        node.certified_state=Mock(return_value=deepcopy(packet))
        with patch.object(financial,'verify_account',side_effect=account_policy) as verify:
            witness=node.account_witness(address,packet=packet)
            node.certified_state.assert_not_called()
            verify.assert_not_called()
            self.assertEqual(wallet.remember_account(witness,verifier=(node.binary,None))['certificate_height'],3)
            verify.assert_called_once()
            verify.reset_mock()
            witness=node.account_witness(address)
            node.certified_state.assert_called_once()
            verify.assert_not_called()
            self.assertEqual(wallet.remember_account(witness,verifier=(node.binary,None))['certificate_height'],3)
            verify.assert_called_once()
            witness['financial_account']['test_policy_requested_address']='b'*64
            with self.assertRaisesRegex(ValueError,'PUBLIC_POLICY_REQUEST_MISMATCH'):
                wallet.remember_account(witness,verifier=(node.binary,None))
            self.assertEqual(wallet.snapshot()['certificate_height'],3)

    def test_account_display_reuses_a_verified_balance_only_for_the_same_tree(self):
        wallet=self.account();wallet.bind(self.pin)
        original=policy_packet(self.pin,wallet.public_address(),height=2)
        original['state'].update(account_tree={'hash':'a'*64},account_root='a'*64)
        with patch.object(financial,'verify_account',side_effect=account_policy) as verify:
            wallet.remember_account(original)
            self.assertEqual(wallet._unchanged_observation(original)['certificate_height'],3)
            fork=deepcopy(original);fork['signed_header']['commit']['block_id']['hash']='b'*64
            self.assertIsNone(wallet._unchanged_observation(fork))
            newer=deepcopy(original);newer['state']['height']=3;newer['signed_header']['header']['height']='4'
            self.assertEqual(wallet._unchanged_observation(newer)['certificate_height'],3)
            newer['state']['account_tree']={'hash':'d'*64}
            self.assertIsNone(wallet._unchanged_observation(newer))
            verify.assert_called_once()
        self.assertEqual(wallet.snapshot()['certificate_height'],3)

    def test_linked_mining_refreshes_an_unchanged_account_at_the_current_certificate(self):
        wallet=self.account();wallet.bind(self.pin)
        address=wallet.public_address()
        old=policy_packet(self.pin,address,height=2)
        old['state'].update(account_tree={'hash':'a'*64},account_root='a'*64)
        current=policy_packet(self.pin,address,height=3)
        current['state'].update(account_tree=old['state']['account_tree'],account_root='a'*64,
                                financial_dag={'blocks':'0','applied':'0'})
        node=runtime.OwnedProtocolNode.__new__(runtime.OwnedProtocolNode)
        node.role='VALIDATOR';node.anchor=self.pin;node.binary=Path('PUBLIC-verifier');node._stamp=None
        node._lock=threading.RLock();node._node=object();node._packet=current
        node._tip=(4,current['signed_header']['commit']['block_id']['hash'])
        node.process_ready=lambda:True
        node.poll=Mock(return_value={'state':'RUNNING','connection_state':'CONNECTED'})
        node.snapshot=Mock(return_value={'producers':[]})
        node.account_witness=Mock(return_value=current)
        controller=runtime.ProtocolRuntime();self.addCleanup(controller.close)
        controller.accounts={wallet.name:wallet}
        pending={'node':node,'linked_mining_account':(wallet.name,address),'deadline':None,
                 'config':{'mining':{'start_at_unix_ms':runtime.time.time_ns()//10**6+60_000}}}
        with patch.object(financial,'verify_account',side_effect=account_policy), \
                patch.object(controller,'node',node),patch.object(controller,'_owned',return_value=self.owner), \
                patch.object(controller,'snapshot'),patch.object(runtime.reconnect,'verified'), \
                patch.object(runtime.operation_submission,'retire_relay_operations'):
            wallet.remember_account(old)
            controller._poll_verified()
            self.assertEqual(controller._account_views[0]['certificate_height'],3)
            self.assertFalse(controller._linked_mining_ready(pending))
            node.account_witness.assert_not_called()

            with patch.object(controller,'_operator_pending',{**pending,'deadline':0}):
                controller._poll_verified()
            node.account_witness.assert_not_called()
            with patch.object(controller,'_operator_pending',pending):
                controller._poll_verified()
                self.assertTrue(controller._linked_mining_ready(pending))
                self.assertEqual(controller._account_views[0]['certificate_height'],4)
                controller._poll_verified()
            node.account_witness.assert_called_once_with(address,packet=current)

    def test_linked_validator_publishes_eligible_local_queue_without_another_proof_or_write(self):
        wallet=self.account();wallet.bind(self.pin)
        address=wallet.public_address()
        packet=policy_packet(self.pin,address,height=3)
        packet['state'].update(account_tree={'hash':'a'*64},account_root='a'*64,
                               financial_dag={'blocks':'0','applied':'0'})
        node=runtime.OwnedProtocolNode.__new__(runtime.OwnedProtocolNode)
        node.role='VALIDATOR';node.anchor=self.pin;node.profile=SimpleNamespace(name='Validator')
        node.node_key='d'*64;node.settings={'peers':[]};node._lock=threading.RLock()
        node._node=node._verified_native_epoch=object();node._packet=packet
        node._alive=node.process_ready=node.sync_ready=lambda:True
        node.local_history_observation=lambda:None;node.resource_observation=lambda:{}
        node.account_witness=Mock(side_effect=AssertionError('unexpected account proof'))
        first_key=self.owner.descriptor()['public_keys'][1]
        node.snapshot=Mock(return_value={'producers':[{'producer_key':first_key,'record_height':3,'local_signer_ready':True}]})
        node.poll=Mock(side_effect=lambda **options:{'state':'RUNNING','connection_state':'CONNECTED',
            'node_ready':True,'state_root':packet['state']['state_root'],'certificate_height':4,
            'network_contact_at':runtime.time.time(),'_certified_observed_monotonic_ns':runtime.monotonic_ns()})
        controller=runtime.ProtocolRuntime();self.addCleanup(controller.close)
        controller._local_validator_index=1
        controller._local_validator_wallet=(wallet.name,address,'VERIFIED')
        controller.accounts={wallet.name:wallet}
        with patch.object(financial,'verify_account',side_effect=account_policy):
            wallet.sign(wallet.review([{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]*3,packet))
        with patch.object(controller,'node',node),patch.object(controller,'owner',self.owner), \
                patch.object(controller,'_observe_recent'),patch.object(controller,'_certified_graph',return_value={}), \
                patch.object(runtime.reconnect,'verified'),patch.object(runtime.operation_submission,'retire_relay_operations'), \
                patch.object(wallet,'remember_account',side_effect=AssertionError('unexpected wallet write')), \
                patch.object(wallet,'_creator_queue_bounds',wraps=wallet._creator_queue_bounds) as bounds:
            first=controller._poll_verified()['protocol_network']['local_validator_queue']
            self.assertEqual((first['profile'],first['validator_index'],first['certificate_height']),(wallet.name,1,4))
            self.assertEqual(first['slots'],[
                {'producer_slot':slot,'registry_state':registry,'state':'READY','payments':3,
                 'first_nonce':'0','eligible_end_nonce':'3','signed_end_nonce':'3'}
                for slot,registry in enumerate(('VERIFIED','UNOBSERVED'))])
            self.assertEqual(controller._poll_verified()['protocol_network']['local_validator_queue'],first)
            self.assertEqual(bounds.call_count,2)
            self.assertTrue(all(call.kwargs == {'allow_renewal':True} for call in bounds.call_args_list))
            with patch.object(runtime,'monotonic_ns',return_value=runtime.monotonic_ns()+6_000_000_000):
                self.assertNotIn('local_validator_queue',controller.snapshot()['protocol_network'])
            with patch.object(node,'_node',object()):
                self.assertNotIn('local_validator_queue',controller.snapshot()['protocol_network'])
            node.role='REPLICA'
            self.assertNotIn('local_validator_queue',controller._poll_verified()['protocol_network'])
            node.account_witness.assert_not_called()

    def test_certificate_floor_reuses_one_anchor_without_allowing_rewind(self):
        profile,_,pin=self.bound_validator();profile.claim_native_start()
        def packet(height):
            return {'schema':'gg.consensus.proof.v1',**pin,'state':{'height':height,'state_root':'b'*64},
                    'signed_header':{'header':{'height':str(height+1)},'commit':{'block_id':{'hash':'c'*64}}}}

        # The profile consumes caller-verified proofs. These fixtures cover
        # its protected storage boundary and do not stand in for the SDK.
        profile.remember_certificate(packet(1))
        with patch.object(profile,'anchor',wraps=profile.anchor) as checked:
            profile.remember_certificate(packet(2))
            checked.assert_called_once()
        verified_pin=protocol.VerifiedProtocolPin(pin)
        with patch.object(protocol,'validate_pin',side_effect=AssertionError('validated pin repeated')):
            profile.remember_certificate(packet(3),verified_pin=verified_pin)
            with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND'):
                profile.remember_certificate(packet(2),verified_pin=verified_pin)
        different=protocol.VerifiedProtocolPin(self.pin)
        with self.assertRaisesRegex(ValueError,'PROTOCOL_ANCHOR'):
            profile.remember_certificate(packet(4),verified_pin=different)
        self.assertEqual(profile.public_certificate(),packet(3))
        profile.close();reopened=validators.ValidatorProfile.open(profile.name);self.profiles.append(reopened)
        self.assertEqual(reopened.public_certificate(),packet(3))

    def test_unopened_validator_has_no_signer(self):
        with self.assertRaisesRegex(ValueError,'KEYS_UNAVAILABLE'):validators.ValidatorProfile('Unopened').native_signers()

    def test_governance_ballot_uses_referenced_wallet_without_allocating_money_nonce(self):
        profile,wallet,pin=self.bound_validator();current=pin['genesis']['protocol']['committee'];next_committee=deepcopy(current);next_committee['epoch']='1'
        body={'expires_height':'20','from_root':economy.committee_root(current,pin['genesis_hash']),'genesis_hash':pin['genesis_hash'],
              'next':next_committee,'schema':'gg.financial.committee-proposal.v1','unused_key_policy':protocol.UNUSED_KEY_POLICY}
        intent={'committee':{'body':body,'ballots':[],'consents':[]}}
        packet=policy_packet(pin,wallet.public_address());packet.pop('expected_financial_account');packet.pop('financial_account')
        packet['state']['protocol']={'committee':current,'pending_committee':None}
        # Only the SDK lookup is a seam. Intent/role checks, real Ed25519
        # signatures, private SQLite and cold journal validation remain real.
        with patch.object(protocol,'verify_selected',return_value={'verified':True}):
            signed=operations.sign_committee(profile,self.owner,intent,packet,pin,account_profile=wallet)
            root=operations.intent_root(intent,pin);message=b'GG-FINANCIAL-COMMITTEE-BALLOT-v1\0'+root.encode()+b'\0'+signed['validator_key'].encode()
            verify_signature(bytes.fromhex(wallet.public_address()),message,bytes.fromhex(signed['signature']))
            with patch.object(wallet._key,'sign_message',side_effect=AssertionError('original ballot resigned')):
                self.assertEqual(operations.sign_committee(profile,self.owner,intent,packet,pin,account_profile=wallet),signed)
                newer=deepcopy(packet);newer['state']['height']=2;newer['state']['state_root']='b'*64;newer['signed_header']['header']['height']='3'
                self.assertEqual(operations.sign_committee(profile,self.owner,intent,newer,pin,account_profile=wallet),signed)
            with self.assertRaisesRegex(ValueError,'CERTIFICATE_REWIND_OR_CONFLICT'):
                operations.sign_committee(profile,self.owner,intent,packet,pin,account_profile=wallet)
            conflicting=deepcopy(intent);conflicting['committee']['body']['expires_height']='21'
            with self.assertRaisesRegex(ValueError,'PENDING_ORIGINAL_REQUIRED'):
                operations.sign_committee(profile,self.owner,conflicting,newer,pin,account_profile=wallet)
        self.assertEqual(wallet.snapshot()['next_signing_nonce'],'0');self.assertEqual(wallet.snapshot()['signed_batches'],0)
        profile.close();reopened=validators.ValidatorProfile.open(profile.name);self.profiles.append(reopened)
        self.assertEqual(reopened._body['protocol_governance']['ballot']['signed'],signed)
        self.assertEqual(len(reopened._body['protocol_governance']['floor']),3)

    def test_inbox_ack_retains_exact_signed_originals_and_window_across_cold_load(self):
        raw=originals(self.pin);book=self.book();key=self.owner.descriptor()['public_keys'][1]
        entry=book.accept(raw,key);entry.remember_window({'floor_sequence':'0','first_nonce':'0','count':1,'size':5000});entry.pause(0)
        recovered=self.book();same=recovered.entries[hashlib.sha256(raw).hexdigest()]
        self.assertEqual(same.raw,raw);self.assertEqual(same._body['window'],entry._body['window']);self.assertEqual(same._body['paused_nonce'],'0')
        self.assertFalse(same.snapshot()['payments_executed_asserted']);self.assertEqual(len(recovered.accept(raw,key)._payments),3)
        self.assertEqual(recovered.snapshot()['retained_documents'],1)

    def test_inbox_gap_suffix_and_terminal_nonce_do_not_invent_payment_outcomes(self):
        raw=originals(self.pin,start=2);book=self.book();entry=book.accept(raw,self.owner.descriptor()['public_keys'][1])
        with patch.object(financial,'verify_account',side_effect=account_policy):
            self.assertIsNone(entry.pending(self.packet(0)))
            self.assertEqual(entry.snapshot()['state'],'WAITING_FOR_EARLIER_NONCE')
            suffix=entry.pending(self.packet(3,height=2))
            self.assertEqual(suffix.rows(),unpack(raw)['payments'][1:])
            self.assertIsNone(entry.pending(self.packet(5,height=3)))
            self.assertEqual(entry.snapshot()['state'],'NONCES_CONSUMED_OUTCOME_UNRESOLVED')
            self.assertFalse(entry.snapshot()['payments_executed_asserted']);self.assertEqual(book.snapshot()['retained_documents'],0)
            self.assertEqual(self.book().snapshot()['retained_documents'],0)

    def test_inbox_checks_real_signatures_before_durable_ack(self):
        raw=originals(self.pin);value=unpack(raw);value['payments'][0]['body']['amount_atomic']='2'
        book=self.book()
        with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_PAYMENT_DOCUMENT_INVALID'):book.accept(pack(value),self.owner.descriptor()['public_keys'][1])
        self.assertEqual(list(book.root.iterdir()),[])

    def test_inbox_write_failure_has_no_ack_and_reclaims_only_its_pending_file(self):
        raw=originals(self.pin);book=self.book();target=book.root/'unrelated.keep';target.write_bytes(b'keep')
        with patch.object(inbox.os,'replace',side_effect=OSError('PUBLIC injected local disk failure')):
            with self.assertRaises(OSError):book.accept(raw,self.owner.descriptor()['public_keys'][1])
        self.assertEqual(book.snapshot()['retained_documents'],0)
        self.assertEqual(sorted(path.name for path in book.root.iterdir()),['unrelated.keep'])

    def test_inbox_cold_recovery_reclaims_unacknowledged_documents_and_partial_staging(self):
        raw=originals(self.pin);book=self.book();identifier=hashlib.sha256(raw).hexdigest()
        book._write(book._path(identifier,'.document'),raw)
        partial=book.root/('.pending-'+'a'*32);partial.write_bytes(b'{partial')
        unrelated=book.root/'unrelated.keep';unrelated.write_bytes(b'keep')
        resumed=self.book();self.assertEqual(resumed.snapshot()['retained_documents'],0)
        self.assertEqual(sorted(path.name for path in book.root.iterdir()),['unrelated.keep'])

    def test_inbox_foreign_owner_or_changed_admission_never_becomes_a_new_original(self):
        raw=originals(self.pin);book=self.book();entry=book.accept(raw,self.owner.descriptor()['public_keys'][1])
        path=book._path(entry._body['document_hash'],'.admission.json');record=unpack(path.read_bytes())
        record['body']['paused_nonce']='1';path.write_bytes(pack(record))
        with self.assertRaises(ValueError):self.book()

    def test_stop_reopens_exact_pool_history_after_workers_join_and_old_relay_is_invalid(self):
        wallet=self.account('PoolReward');pin=public_protocol_pin(reward_account=wallet.public_address());wallet.bind(pin)
        owner=self.owner
        class NativeLifecycleSeam:
            def __init__(self):self.closed=False
            def request_stop(self):pass
            def process_ready(self):return not self.closed
            def close(self):self.closed=True
        class Controller(runtime.ProtocolRuntime):
            def dispatch(self,command,args):
                if command=='protocol.node_start':
                    self.node=NativeLifecycleSeam();self.node.anchor=pin;self.node.binary=None;self.node._stamp=None;self._cancel.clear()
                    self._bind_operator_start(self.node);self._operator_process_started(self.node,self._operator_start_record);return {}
                return super().dispatch(command,args)
            def snapshot(self):return {'active':self.active}
        controller=Controller();controller.owner=owner;controller.accounts[wallet.name]=wallet
        controller.replicas['Replica']=SimpleNamespace(anchor=lambda:pin,snapshot=lambda:{})
        controller.dispatch('protocol.node_start',{})
        args={'pool':'Pool','account_profile':wallet.name,'operator':public_key(800).pubkey().hex(),'commission_bps':25}
        with patch.object(runtime,'DATA_HOME',Path(self.temp.name)/'pool-data'):
            controller.dispatch('protocol.pool_create',args);book=controller.pools['Pool'];self.addCleanup(book.close)
            # SDK registry lookup is the seam; creator signature, hash work,
            # share verification, signed journal and cold replay remain real.
            creator=public_key(302);worker=public_key(801);identifier='7'*64;invite=pin['genesis']['protocol']['initial_producers'][0]
            job={'epoch':'0','expires_height':'65','genesis_hash':pin['genesis_hash'],
                 'job_nonce':hashlib.sha256(b'GG-FINANCIAL-WORK-NONCE-v1\0'+(identifier+invite['body']['nonce']).encode()).hexdigest(),
                 'network_target':'f'*64,'payload_root':identifier,'reward_account':wallet.public_address(),'schema':'gg.financial.mining-job.v1',
                 'share_target':'f'*64,'state_height':'1','state_root':'a'*64,'worker_key':worker.pubkey().hex()}
            body={'block':identifier,'genesis_hash':pin['genesis_hash'],'job':job,'producer_key':creator.pubkey().hex(),
                  'schema':'gg.financial.work-manifest.v1','sequence':'1'}
            manifest={'body':body,'signature':creator.sign_message(b'GG-FINANCIAL-WORK-MANIFEST-v1\0'+pack(body)).hex()}
            selected={'financial_registry_exists':True,'financial_registry_value':base64.b64encode(pack({'invite':invite,'sequence':'0'})).decode()}
            packet={'state':{'protocol':{'work_anchor_height':'1','economics':{'next_epoch':'0'},'work_target':'f'*64,'work_anchor_root':'a'*64}}}
            with patch.object(protocol,'verify_selected',return_value=selected):certified=protocol.derive_manifest_job(manifest,packet,pin,worker.pubkey().hex())
            assignment=book.register_job(certified,public_key(802).pubkey().hex());solution,_,_=economy.mine_work(job,worker,0,1)
            self.assertIsNotNone(solution);book.accept_share(assignment['body']['assignment'],solution,1)
            before=deepcopy(book._head);root=book.root;session=object();controller._relay_session=session;old_node=controller.node
            controller._pool_reviews['OldReview']=object();worker_saw_open=[]
            def finishing_worker():
                controller._cancel.wait(2);worker_saw_open.append(book._db is not None)
            thread=threading.Thread(target=finishing_worker);controller._mine_thread=thread;thread.start()
            controller.stop_node()
            self.assertFalse(thread.is_alive());self.assertEqual(worker_saw_open,[True]);self.assertTrue(old_node.closed)
            self.assertIsNone(book._db);self.assertIsNone(book._lease);self.assertEqual(controller.pools,{});self.assertEqual(controller._pool_reviews,{})
            with self.assertRaisesRegex(ValueError,'TARGET_STOPPED'):controller._relay_request(old_node,worker.pubkey().hex(),{'method':'pool_job'},session)
            config={'schema':'gg.protocol.local-start.v2','owner_profile':owner.name,'native_profile':'Replica','role':'REPLICA',
                    'settings_path':'settings.json','account_profiles':[wallet.name],'producer':False,'mining':None,
                    'pools':[{**args,'create':False}],'relay':None,'account_submissions':[],'pool_work':None}
            with patch.object(runtime,'read_public',side_effect=lambda path,*args:deepcopy(config) if str(path)=='start.json' else {}),\
                    patch.object(runtime,'local_acceptance',side_effect=lambda value,*args:protocol.validate_pin(value)):
                for _ in range(2):
                    self.assertTrue(controller.dispatch('protocol.run',{'path':'start.json'})['active'])
                    controller._advance_operator_start(False);self.assertNotIn('Pool',controller.pools)
                    controller._advance_operator_start(True)
                    reopened=controller.pools['Pool'];self.addCleanup(reopened.close)
                    self.assertEqual(reopened.root,root);self.assertEqual(reopened._head,before);self.assertEqual(reopened._head['events'],2)
                    self.assertEqual(reopened._get('JOB',assignment['body']['assignment'])['data']['job'],job)
                    controller.stop_node()


class NativeProofDispatchBoundaryTests(unittest.TestCase):
    def test_local_proposal_work_stays_separate_from_the_certified_round(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        from tests.test_financial_account import policy_packet

        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node.process_ready=lambda:True
        node._node={};epoch=(node._node,10000)
        node._check_proof_epoch=Mock(return_value=epoch)
        node.anchor=public_protocol_pin()
        packet=policy_packet(node.anchor,public_key(0).pubkey().hex(),height=8)
        node._packet={name:packet[name] for name in protocol.BASE}
        node._packet['signed_header']['commit']['round']=3
        node._verified_native_epoch=node._node
        prepare={'height':10,'input_count':4,'proposal_bytes':2500000,'execution_ns':2000000,
            'durable_stage_ns':1000000,'total_ns':4000000,'outcome':'PREPARED'}
        old={'schema':'gg.financial.local-proposal-work.v1','prepare':prepare,'process':None}
        node._public_query=Mock(return_value=old,side_effect=[ValueError('GG_VALIDATOR_QUERY_REJECTED'),old])
        service=runtime.ProtocolRuntime();service.node=node

        result=service.dispatch('protocol.proposal_observation',{})
        self.assertEqual(result['certified_commit'],{'height':9,'round':3})
        self.assertEqual(result['local_abci_work']['prepare'],prepare)
        self.assertEqual([request.args for request in node._public_query.call_args_list],[
            (epoch,'/gg/protocol/local-proposal-work',0,b'v3'),(epoch,'/gg/protocol/local-proposal-work',0,b'')])
        node._public_query.side_effect=None
        node._verified_native_epoch={}
        self.assertIsNone(service.dispatch('protocol.proposal_observation',{})['certified_commit'])
        node._public_query.return_value['schema']='gg.financial.local-proposal-work.v2'
        admission={'checked':4,'epoch_mismatch':2,'anchor_mismatch':1,'other_mining_work':0,'other_rejected':1}
        prepare['admission']=admission
        self.assertEqual(service.dispatch('protocol.proposal_observation',{})['local_abci_work']['prepare']['admission'],admission)
        admission['other_rejected']=2
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID'):
            service.dispatch('protocol.proposal_observation',{})
        admission['other_rejected']=1
        prepare['total_ns']=1
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID'):
            service.dispatch('protocol.proposal_observation',{})

        timed={**prepare,'total_ns':4000000,'started_unix_ns':'1795852130000000000','lock_wait_ns':400000}
        empty={**timed,'height':11,'input_count':0,'proposal_bytes':0,'outcome':'EMPTY',
            'admission':dict.fromkeys(admission,0)}
        node._public_query.return_value={'schema':'gg.financial.local-proposal-work.v3',
            'prepare':timed,'process':None,'empty_prepare':empty,'empty_process':None}
        result=service.dispatch('protocol.proposal_observation',{})['local_abci_work']
        self.assertEqual((result['prepare']['height'],result['empty_prepare']['height']),(10,11))
        for invalid in ({'lock_wait_ns':2000000},{'input_count':1},{'started_unix_ns':'9999999999999999999'}):
            node._public_query.return_value['empty_prepare']={**empty,**invalid}
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID'):
                service.dispatch('protocol.proposal_observation',{})

    def test_receipt_with_exact_transaction_queries_only_position_and_verifies_both(self):
        from backend.gg_protocol_node import OwnedProtocolNode

        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node.process_ready=lambda:True
        node.anchor={'genesis_hash':'a'*64};node.binary=Path('PUBLIC-verifier');node._stamp=None
        node.certified_state=lambda:{'state':{'height':4}}
        node.original_core=Mock(side_effect=AssertionError('redundant archived core read'))
        node._query=Mock(return_value={'receipt':'sdk fixture'})
        position={'block':'b'*64,'index':1};selector={**position,'transaction_id':'c'*64}
        with patch('backend.gg_financial_dag.verify_receipt') as verify:
            packet=node.selected_proof('receipt',selector)
            self.assertEqual(packet['expected_financial_receipt'],selector)
            verify.assert_called_once_with(packet,node.anchor,expected_transaction_id='c'*64,binary=node.binary,stamp=None)
        node._query.assert_called_once_with('/gg/financial-dag/receipt',4,pack(position))
        node.original_core.assert_not_called()

    def test_ephemeral_rpc_reserves_all_configured_peer_p2p_ports(self):
        from backend.gg_protocol_node import OwnedProtocolNode

        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node.member={'p2p_port':53010}
        node.settings={'peers':[{'port':53011},{'port':53012}]}
        self.assertEqual(node._native_forbidden_ports(),{53010,53011,53012})

    def test_detached_public_verification_does_not_open_committee_history(self):
        payload = {'genesis': {'schema': protocol.GENESIS, 'chain_id': 'test'},
                   'state': {'height': 4, 'state_root': 'b' * 64}}
        expected = {'verified': True, 'schema': 'gg.consensus.proof-result.v1',
                    'chain_id': 'test', 'state_height': 4, 'certificate_height': 5,
                    'state_root': 'b' * 64, 'validator_count': 4, 'voting_power_total': '4',
                    'quorum_voting_power_required': '3', 'quorum_required': None,
                    'committee_trust_scope': 'PINNED_GENESIS_AND_PRECEDING_COMMITTEE_QUORUM_CERTIFICATES'}
        binary = Path('PUBLIC-verifier')
        process = subprocess.CompletedProcess([str(binary), 'verify'], 0, pack(expected))
        with patch.object(native.native_pipes.LEGACY_VERIFY, 'run', return_value=process) as launched, \
                patch('backend.gg_committee_history.history', side_effect=AssertionError('opened shared history')):
            self.assertEqual(native._verify_public(payload, binary, None, detached=True), expected)
        self.assertEqual(launched.call_args.args[0], [str(binary), 'verify'])
        self.assertEqual(launched.call_args.kwargs['input'], pack(payload))

    def test_protocol_first_header_queries_genesis_and_still_requires_sdk_verification(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        for height in (1,2):
            with self.subTest(header_height=height):
                node=OwnedProtocolNode.__new__(OwnedProtocolNode)
                node._lock=threading.RLock();node._fault='';node._tip=None;node._packet=None
                node.process_ready=lambda:True
                node.anchor={'genesis':{'schema':'gg.native.genesis.v7'},'genesis_hash':'a'*64}
                node._verification_pin=object()
                node.binary=Path('PUBLIC-unused-verifier');node._stamp=None
                node._status=Mock(return_value={'sync_info':{'latest_block_height':str(height)}})
                state={'height':height-1,'state_root':'b'*64,'protocol':{'committee':{'epoch':'0'}}}
                current={**deepcopy(state),'height':height,'state_root':'c'*64}
                def query(path,selected=None):
                    # Match ABCI's actual height-zero meaning: latest, not
                    # genesis. The old first-header query must fail this seam.
                    if path=='/gg/genesis':return deepcopy(state)
                    return deepcopy(current if selected==0 else state)
                node._query=Mock(side_effect=query)
                header={'header':{'height':str(height),'app_hash':state['state_root']},
                        'commit':{'block_id':{'hash':'d'*64}}}
                node._rpc=Mock(return_value={'signed_header':header})
                node.profile=SimpleNamespace(remember_certificate=Mock())
                known=SimpleNamespace(epoch=0,refresh=Mock(),append=Mock())
                def verify_boundary(packet,*args,**kwargs):
                    self.assertEqual(packet['state']['height']+1,height)
                    self.assertEqual(packet['state']['state_root'],header['header']['app_hash'])
                # This is a verifier-dispatch/query boundary regression, not
                # evidence of cryptography or an actually running SDK node.
                with patch('backend.gg_committee_history.history',return_value=known),\
                        patch.object(protocol,'verify_selected',side_effect=verify_boundary) as verified:
                    packet=node.certified_state()
                    expected_query=('/gg/genesis',) if height==1 else ('/gg/state',height-1)
                    node._query.assert_called_once_with(*expected_query)
                    verified.assert_called_once_with(packet,node._verification_pin,binary=node.binary,stamp=None)
                    node.profile.remember_certificate.assert_called_once_with(packet)
                    self.assertEqual(node._tip,(height,'d'*64))
                    node.profile.remember_certificate.reset_mock()
                    verified.reset_mock();node._rpc.reset_mock();node._query.reset_mock()
                    repeated=node.certified_state()
                    self.assertEqual(repeated,packet)
                    self.assertIsNot(repeated['state'],node._packet['state'])
                    node._rpc.assert_called_once_with('commit',{'height':str(height)})
                    node._query.assert_not_called()
                    verified.assert_not_called()
                    node.profile.remember_certificate.assert_not_called()
                    node._rpc.return_value={'signed_header':{**header,'commit':{'block_id':{'hash':'e'*64}}}}
                    verified.side_effect=ValueError('GG_PUBLIC_CERTIFICATE_REJECTED')
                    with self.assertRaisesRegex(ValueError,'GG_PUBLIC_CERTIFICATE_REJECTED'):
                        node.certified_state()
                    node._query.assert_called_once_with(*expected_query)
                    node.profile.remember_certificate.assert_not_called()
                    self.assertEqual(node._packet,packet)

    def test_missing_genesis_schema_still_requires_native_rejection(self):
        # Missing schema selects no public committee history. Neither a failed
        # native verifier nor an unverified response may turn it into success.
        payload={'genesis':{},'state':{'height':1,'state_root':'b'*64}}
        for code,stdout in ((1,b''),(0,b'{}')):
            result=subprocess.CompletedProcess(['PUBLIC verifier'],code,stdout)
            with self.subTest(code=code),patch.object(native.native_pipes.LEGACY_VERIFY,'run',return_value=result) as launched,\
                    patch('backend.gg_committee_history.history',side_effect=AssertionError('missing schema opened public history')):
                with self.assertRaisesRegex(ValueError,'GG_CONSENSUS_CERTIFICATE_INVALID'):native._verify_public(payload,Path('PUBLIC-verifier'),None)
                self.assertEqual(launched.call_args.args[0][-1],'verify')

    def test_new_live_certificate_and_registry_selection_use_one_sdk_check(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._tip=None;node._packet=None
        node.process_ready=lambda:True
        node.anchor=public_protocol_pin();node._verification_pin=protocol.VerifiedProtocolPin(node.anchor)
        node.binary=Path('PUBLIC-verifier');node._stamp=None
        core={**node.anchor,'schema':'gg.consensus.proof.v1',
              'state':{'height':5,'state_root':'a'*64,'protocol':{'committee':{'epoch':'0'}}},
              'signed_header':{'header':{'height':'6'},'commit':{'block_id':{'hash':'b'*64}}}}
        node._read_live_certificate=Mock(return_value=(deepcopy(core),False))
        node._query=Mock(return_value={'fixture':'raw SDK registry proof'})
        node.profile=SimpleNamespace(remember_certificate=Mock())
        selector={'namespace':'producers','key':'c'*64}
        with patch.object(protocol,'verify_selected',side_effect=ValueError('GG_FINANCIAL_REGISTRY_PROOF')) as verify:
            with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_REGISTRY_PROOF'):
                node.selected_verification('registry',selector)
            node.profile.remember_certificate.assert_not_called()
            self.assertIsNone(node._tip)
            verify.reset_mock()
            verify.side_effect=None
            verify.return_value={'financial_registry_exists':False}
            packet,result=node.selected_verification('registry',selector)
            verify.assert_called_once_with(packet,node._verification_pin,registry=selector,binary=node.binary,stamp=None)
            node.profile.remember_certificate.assert_called_once_with(core)
            self.assertEqual(node._packet,core)
            self.assertEqual(node._tip,(6,'b'*64))
            self.assertIs(result['financial_registry_exists'],False)
            self.assertEqual(node._query.call_args.args[1],core['state']['height'])

    def test_prepared_live_read_stores_only_the_checked_native_certificate(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._tip=None;node._packet=None
        node.anchor=public_protocol_pin();node._verification_pin=protocol.VerifiedProtocolPin(node.anchor)
        node.binary=Path('PUBLIC-verifier');node._stamp=None
        core={**node.anchor,'schema':'gg.consensus.proof.v1',
              'state':{'height':5,'state_root':'a'*64,'protocol':{'committee':{'epoch':'0'}}},
              'signed_header':{'header':{'height':'6'},'commit':{'block_id':{'hash':'b'*64}}}}
        node._read_live_certificate=Mock(return_value=(deepcopy(core),False))
        node.profile=SimpleNamespace(remember_certificate=Mock())
        result={'verified':True,'schema':'gg.consensus.proof-result.v1',
                'state_height':5,'certificate_height':6,'state_root':'a'*64,
                'chain_id':node.anchor['genesis']['chain_id'],'validator_count':4,
                'voting_power_total':'4','quorum_voting_power_required':'3',
                'committee_trust_scope':'PINNED_GENESIS_AND_PRECEDING_COMMITTEE_QUORUM_CERTIFICATES'}
        def native_proof(acquire):
            self.assertEqual(acquire(0),core)
            return deepcopy(result)
        context=SimpleNamespace(verify_after_journal_read=native_proof)
        with patch('backend.gg_committee_history.history',return_value=context):
            result['state_root']='c'*64
            with self.assertRaisesRegex(ValueError,'GG_CONSENSUS_CERTIFICATE_INVALID'):
                node.certified_live_state()
            node.profile.remember_certificate.assert_not_called()
            self.assertIsNone(node._tip)
            result['state_root']='a'*64
            self.assertEqual(node.certified_live_state(),core)
            node.profile.remember_certificate.assert_called_once_with(core)
            self.assertEqual(node._tip,(6,'b'*64))

        selector={'namespace':'producers','key':'d'*64}
        node._tip=None;node._packet=None;node.profile.remember_certificate.reset_mock()
        node._query=Mock(return_value={'public':'registry proof dispatch seam'})
        result.update(financial_registry_verified=True,financial_registry_namespace='producers',
                      financial_registry_key='e'*64,financial_registry_exists=False)
        def native_registry(acquire):
            packet=acquire(0)
            self.assertEqual(packet['expected_financial_registry'],selector)
            self.assertEqual({name:packet[name] for name in protocol.BASE},core)
            return deepcopy(result)
        context.verify_after_journal_read=native_registry
        with patch('backend.gg_committee_history.history',return_value=context):
            with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_REGISTRY_PROOF'):
                node.selected_live_registry(selector)
            node.profile.remember_certificate.assert_not_called()
            result['financial_registry_key']=selector['key']
            proof,checked=node.selected_live_registry(selector)
            self.assertIs(checked['financial_registry_exists'],False)
            self.assertEqual(proof['expected_financial_registry'],selector)
            node.profile.remember_certificate.assert_called_once_with(core)

        witness={'public':'combined registry witness'}
        node._tip=None;node._packet=None;node.profile.remember_certificate.reset_mock()
        node._query=Mock(return_value={'schema':'gg.financial.registry-state-proof.v1','state':core['state'],'registry':witness})
        def read_combined(*,read_state):
            return {**core,'state':read_state(5)},False
        node._read_live_certificate=read_combined
        with patch('backend.gg_committee_history.history',return_value=context):
            proof,_=node.selected_live_registry(selector)
        self.assertEqual(proof['financial_registry'],witness)
        node._query.assert_called_once_with('/gg/financial-dag/registry-state-proof',5,pack(selector),maximum=256*1024)

    def test_owned_registry_transport_timeout_leaves_the_next_read_to_the_caller(self):
        from backend.gg_consensus_process import OwnedCertificateReadTimeout
        from backend.gg_protocol_node import OwnedProtocolNode

        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock()
        node.anchor=public_protocol_pin()
        node._verification_pin=protocol.VerifiedProtocolPin(node.anchor)
        node.binary=Path('PUBLIC-verifier');node._stamp=None
        node._read_live_certificate=Mock(side_effect=OwnedCertificateReadTimeout())
        node.selected_verification=Mock()
        selector={'namespace':'producers','key':'c'*64}
        with patch.object(native,'_verify_live_public',side_effect=lambda read,*args:read(0)):
            with self.assertRaises(OwnedCertificateReadTimeout):
                node.selected_live_registry(selector)
        node._read_live_certificate.assert_called_once()
        node.selected_verification.assert_not_called()
        self.assertIsNone(node._live_journal_read_deadline)

    def test_registry_state_only_falls_back_when_the_owned_sdk_lacks_the_path(self):
        from backend.gg_consensus_process import NativeQueryPathUnsupported
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        selector={'namespace':'producers','key':'a'*64}
        state={'height':3}
        node._query=Mock(side_effect=[ValueError('GG_VALIDATOR_QUERY_REJECTED'),NativeQueryPathUnsupported(),state,state])
        with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_QUERY_REJECTED'):
            node._registry_state(3,selector)
        self.assertEqual(node._registry_state(3,selector),(state,None))
        self.assertEqual(node._registry_state(3,selector),(state,None))
        self.assertEqual([call.args[0] for call in node._query.call_args_list],
            ['/gg/financial-dag/registry-state-proof']*2+['/gg/state']*2)

    def test_selected_proof_only_reuses_its_own_exact_verified_certificate(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._fault='';node.role='VALIDATOR'
        node.process_ready=lambda:True
        node.anchor={'genesis_hash':'a'*64};node.binary=Path('PUBLIC-verifier');node._stamp=None
        node._packet={'state':{'height':4,'state_root':'b'*64}}
        node.certified_state=lambda:deepcopy(node._packet)
        node._query=Mock(return_value={'test_only':'SDK lookup seam'})
        identifier='c'*64
        with patch.object(protocol,'verify_selected',return_value={}) as verifier:
            for packet in (None,deepcopy(node._packet)):
                verified=node.selected_proof('block',identifier,packet=packet)
                verifier.assert_called_once_with(verified,node.anchor,binary=node.binary,stamp=None,block=identifier)
                node._query.assert_called_once()
                verifier.reset_mock();node._query.reset_mock()
            verified_packet,verdict=node.selected_verification('block',identifier)
            verifier.assert_called_once_with(verified_packet,node.anchor,binary=node.binary,stamp=None,block=identifier)
            self.assertEqual(verdict,{})
            verifier.reset_mock();node._query.reset_mock()
            foreign={'state':{'height':4,'state_root':'d'*64}}
            verifier.side_effect=ValueError('GG_PUBLIC_CERTIFICATE_REJECTED')
            with self.assertRaisesRegex(ValueError,'GG_PUBLIC_CERTIFICATE_REJECTED'):
                node.selected_proof('block',identifier,packet=foreign)
            verifier.assert_called_once_with(foreign,node.anchor,binary=node.binary,stamp=None)
            node._query.assert_not_called()

    def test_producer_poll_reuses_display_rows_only_at_the_same_certified_root(self):
        from backend.gg_protocol_light import LightProtocolNode
        from backend.gg_protocol_node import OwnedProtocolNode
        for kind in (OwnedProtocolNode,LightProtocolNode):
            with self.subTest(role=kind.__name__):
                node=kind.__new__(kind)
                if kind is OwnedProtocolNode:node.role='VALIDATOR'
                node._lock=threading.RLock();node._record_cursor=0
                node._registry_observation=None;node._registry_observed_count=0
                first,second='a'*64,'b'*64
                node.anchor={'genesis':{'financial_dag':{'producers':[first,second]}}}
                packet={'state':{'height':7,'protocol':{'producer_root':{'count':'2','hash':'c'*64}}}}
                node.certified_state=lambda:deepcopy(packet)
                node._rpc=Mock(return_value={'peers':[]});node.selected_proof=Mock()
                node._refresh_local_history=Mock();node.snapshot=Mock(return_value={})
                node.endpoint={'server_key':'f'*64,'host':'127.0.0.1'};node.verification=nullcontext
                node.poll(maximum_records=1);node.poll(maximum_records=1)
                self.assertEqual([call.args[1]['key'] for call in node.selected_proof.call_args_list],[first,second])
                node.selected_proof.reset_mock();packet['state']['height']=8
                node.poll();node.selected_proof.assert_not_called()
                packet['state']['protocol']['producer_root']['hash']='d'*64
                node.poll();self.assertEqual(node.selected_proof.call_count,2)

    def test_nonobject_genesis_is_rejected_before_verifier_dispatch(self):
        with patch.object(native.native_pipes.LEGACY_VERIFY,'run',side_effect=AssertionError('bad shape launched verifier')):
            for payload in (None,[],{'genesis':None},{'genesis':[]}):
                with self.subTest(payload=payload),self.assertRaisesRegex(ValueError,'GG_CONSENSUS_CERTIFICATE_INVALID'):
                    native._verify_public(payload,Path('PUBLIC-verifier'),None)


class ProtocolStartOrchestrationTests(unittest.TestCase):
    """Child lifecycle seams only; no mock is presented as an actual node."""
    def config(self):
        return {'schema':'gg.protocol.local-start.v2','owner_profile':'Owner','native_profile':'Native','role':'VALIDATOR',
                'settings_path':'settings.json','account_profiles':['Pay'],'producer':True,
                'mining':{'producer_slot':0,'duration_seconds':60},'pools':[],'relay':None,'account_submissions':[],'pool_work':None}

    def controller(self,*,fail=None,reference='Gov'):
        class LifecycleSeam(runtime.ProtocolRuntime):
            def __init__(self):super().__init__();self.calls=[];self.stopped=False;self.bound=[]
            def dispatch(self,command,args):
                if command=='protocol.run':return super().dispatch(command,args)
                self.calls.append((command,deepcopy(args)))
                if command==fail:raise ValueError('PUBLIC child startup failure')
                if command=='protocol.owner_open':self.owner=SimpleNamespace(name=args['profile'])
                elif command in ('protocol.validator_open','protocol.replica_open'):
                    profile=SimpleNamespace(anchor=lambda:{'test_pin':True},account_reference=lambda:{'profile':reference} if reference else None)
                    (self.validators if command=='protocol.validator_open' else self.replicas)[args['profile']]=profile
                elif command=='protocol.account_open':self.accounts[args['profile']]=SimpleNamespace(bind=lambda pin:self.bound.append((args['profile'],deepcopy(pin))))
                elif command in ('protocol.node_start','protocol.light_start'):
                    self.node=SimpleNamespace(process_ready=lambda:True,request_stop=lambda:setattr(self,'stop_requested',True),
                        verification=nullcontext)  # Synthetic orchestration, no SDK proof claim.
                    self._bind_operator_start(self.node);self._operator_process_started(self.node,self._operator_start_record)
                return {}
            def snapshot(self):return {'active':self.active}
            def stop_node(self):self.stopped=True;self.node=None
        return LifecycleSeam()

    def run_config(self,controller,config):
        with patch.object(runtime,'read_public',side_effect=lambda path,*args:deepcopy(config) if str(path)=='start.json' else {'test_settings':True}),\
                patch.object(runtime,'local_acceptance',side_effect=lambda pin,*args:pin),patch.object(runtime,'endpoint',return_value=None):
            return controller.dispatch('protocol.run',{'path':'start.json'})

    def test_start_opens_governance_wallet_once_before_node_and_runs_whole_configuration(self):
        controller=self.controller();config=self.config();config['account_profiles'].append('Gov')
        config['pools']=[{'pool':'Pool','account_profile':'Pay','operator':public_key(700).pubkey().hex(),'commission_bps':25,'create':False}]
        config['relay']={'host':'127.0.0.1','port':22109,'allowed_peer_keys':[public_key(701).pubkey().hex()]}
        config['account_submissions']=[{'profile':'Pay'}]
        self.assertTrue(self.run_config(controller,config)['active'])
        self.assertNotIn('protocol.producer_open',[command for command,args in controller.calls])
        controller._advance_operator_start(False)
        self.assertNotIn('protocol.producer_open',[command for command,args in controller.calls])
        controller._advance_operator_start(True)
        calls=[command for command,args in controller.calls]
        self.assertEqual([args['profile'] for command,args in controller.calls if command=='protocol.account_open'],['Pay','Gov'])
        self.assertLess(calls.index('protocol.account_open'),calls.index('protocol.node_start'))
        self.assertLess(calls.index('protocol.pool_open'),calls.index('protocol.relay_start'))
        self.assertLess(calls.index('protocol.submit_account'),calls.index('protocol.mine_start'))
        self.assertEqual([name for name,pin in controller.bound],['Pay','Gov'])

    def test_auto_governance_wallet_counts_towards_bounded_start(self):
        controller=self.controller();config=self.config();config['account_profiles']=['Account'+str(index) for index in range(16)]
        with self.assertRaisesRegex(ValueError,'ACCOUNT_PROFILE_LIMIT'):self.run_config(controller,config)
        self.assertNotIn('protocol.node_start',[command for command,args in controller.calls])

    def test_bad_start_inputs_fail_before_any_profile_or_node_is_opened(self):
        cases=[lambda cfg:cfg['account_profiles'].append([]),lambda cfg:cfg.update(owner_profile='../outside'),
               lambda cfg:cfg.update(settings_path=None),lambda cfg:cfg['mining'].update(duration_seconds=0),
               lambda cfg:cfg.update(producer=False),lambda cfg:cfg.update(pool_work={'account_profile':'Pay'})]
        for mutate in cases:
            controller=self.controller();config=self.config();mutate(config)
            with self.subTest(config=config),self.assertRaises(ValueError):self.run_config(controller,config)
            self.assertEqual(controller.calls,[])

    def test_partial_child_start_failure_stops_native_lifecycle(self):
        controller=self.controller(fail='protocol.relay_start');config=self.config();config['relay']={}
        self.assertTrue(self.run_config(controller,config)['active'])
        controller._advance_operator_start(False)
        self.assertIsNotNone(controller._operator_pending)
        controller._advance_operator_start(True)
        self.assertEqual(controller._operator_start_state,'FAILED');self.assertIsNone(controller._operator_pending)
        self.assertEqual(controller._operator_start_error,'GG_PROTOCOL_OPERATION_UNAVAILABLE')
        self.assertTrue(controller.stop_requested)
        controller.stop_node()
        self.assertTrue(controller.stopped);self.assertFalse(controller.active)
        self.assertNotIn('protocol.mine_start',[command for command,args in controller.calls])

    def test_light_worker_start_can_receive_originals_without_hosting_or_voting(self):
        controller=self.controller(reference=None);config=self.config()
        config.update(role='LIGHT',producer=False,mining=None,pool_work={'account_profile':'Pay','duration_seconds':20,'attempts':64})
        def open_local_wallet(name,*,check):
            check()
            self.assertIsNone(controller.node)
            controller.dispatch('protocol.account_open',{'profile':name})
            return controller.accounts[name]
        with patch.object(runtime.AccountProfile,'open',side_effect=open_local_wallet):
            self.assertTrue(self.run_config(controller,config)['active'])
        self.assertNotIn('protocol.pool_work_start',[command for command,args in controller.calls])
        controller._advance_operator_start(True)
        calls=[command for command,args in controller.calls]
        self.assertLess(calls.index('protocol.account_open'),calls.index('protocol.light_start'))
        self.assertEqual(controller.bound,[('Pay',{'test_pin':True})])
        self.assertIn('protocol.light_start',calls);self.assertIn('protocol.pool_work_start',calls)
        self.assertNotIn('protocol.node_start',calls);self.assertNotIn('protocol.producer_open',calls)


if __name__=='__main__':unittest.main()
