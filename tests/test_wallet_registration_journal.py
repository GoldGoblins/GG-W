"""Protected originals and real signatures; SDK account/policy lookups are seams.

These disposable profile checks do not establish native consensus acceptance.
Native wallet-rule tests independently exercise actual state transitions.
"""
from contextlib import ExitStack
from pathlib import Path
from copy import deepcopy
import sqlite3
import time
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import patch

from backend import gg_financial_account as accounts,gg_financial_dag as financial
from backend import gg_protocol_operations as operations,portable_wallet_vault as vault
from backend.gg_protocol_runtime import ProtocolRuntime
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_account import policy_packet,account_policy
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests.test_financial_general_clients import public_key


class WalletRegistrationJournalTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='gg-wallet-journal-');self.addCleanup(temporary.cleanup)
        self.budget=ArtifactBudget(Path(temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        stack=ExitStack();self.addCleanup(stack.close)
        stack.enter_context(patch.object(accounts,'ROOT',self.budget.path/'accounts'))
        stack.enter_context(vault.session('PUBLIC disposable wallet registration journal fixture'))
        stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.policy={'active':True,'anchor_height':'10','anchor_root':'a'*64}
        stack.enter_context(patch.object(operations,'wallet_registration_policy',side_effect=lambda *a,**k:dict(self.policy)))
        self.profiles=[];self.addCleanup(lambda:[p.close() for p in self.profiles])
        self.account=accounts.AccountProfile.create('Wallet',label='Public fixture');self.profiles.append(self.account)
        self.pin=public_protocol_pin();self.account.bind(self.pin)

    def packet(self,height=20,*,exists=False,nonce=0):
        return policy_packet(self.pin,self.account.public_address(),height=height,exists=exists,nonce=nonce,balance=1000000 if exists else 0)

    def intent(self,challenge='b'):
        return {'wallet':{'schema':'gg.financial.wallet-registration.v1','address':self.account.public_address(),
            'genesis_hash':self.pin['genesis_hash'],'nonce':challenge*64,'anchor_height':self.policy['anchor_height'],
            'anchor_root':self.policy['anchor_root'],'expires_height':str(int(self.policy['anchor_height'])+64)}}

    def sign(self,*,height=20,renew=False,challenge='b'):
        packet=self.packet(height)
        return self.account.sign_operation(self.account.review_wallet_registration(self.intent(challenge),packet,packet,renew=renew))

    def cold(self):
        self.account.close();self.account=accounts.AccountProfile.open('Wallet');self.profiles.append(self.account)

    def test_free_original_advances_nonce_once_and_transport_claim_survives_cold_open(self):
        raw=self.sign();original=operations.decode_authorization(raw,self.pin)
        self.assertEqual(original['fee']['body']['max_fee_atomic'],'0')
        self.assertEqual(original['fee']['body']['nonce'],'0')
        self.assertEqual(self.account.snapshot()['next_signing_nonce'],'1')
        self.account.claim_operation_submission(raw);self.cold()
        self.assertEqual(self.account.original('1'),raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.account.claim_operation_submission(raw)
        with self.assertRaisesRegex(ValueError,'EXISTING_OR_PENDING'):self.sign()

    def test_expiry_requires_new_anchor_and_explicit_new_original_preserving_old_one(self):
        first=self.sign();self.account.claim_operation_submission(first)
        with self.assertRaisesRegex(ValueError,'RENEW_WAIT_ANCHOR'):self.sign(height=75,renew=True,challenge='c')
        self.policy.update(anchor_height='80',anchor_root='c'*64)
        second=self.sign(height=80,renew=True,challenge='d')
        self.assertNotEqual(first,second);self.assertEqual(self.account.snapshot()['next_signing_nonce'],'1')
        self.assertEqual(self.account.original('1'),first)
        self.assertEqual(self.account.pending_authorization(self.packet(80)),second)
        self.account.claim_operation_submission(second);self.account.archive();self.cold()
        self.assertEqual(self.account.original('1'),first);self.assertEqual(self.account.original('2'),second)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.account.claim_operation_submission(second)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.account.claim_operation_submission(first)

    def test_certified_membership_blocks_registration_without_new_signature(self):
        packet=self.packet(exists=True,nonce=0)
        self.account.remember_account(packet)
        with self.assertRaisesRegex(ValueError,'EXISTING_OR_PENDING'):
            self.account.review_wallet_registration(self.intent(),packet,packet)
        self.assertEqual(self.account.batch_count(),0)

    def test_payment_claim_is_once_even_with_concurrent_confirmations_and_cold_open(self):
        packet=self.packet(exists=True)
        raw=self.account.sign(self.account.review([{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}],packet))
        barrier=threading.Barrier(2);outcomes=[]
        def claim():
            barrier.wait()
            try:outcomes.append(self.account.claim_payment_submission(raw)['state'])
            except ValueError as error:outcomes.append(str(error))
        threads=[threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertCountEqual(outcomes,['PAYMENT_SUBMISSION_CLAIMED','GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'])
        self.cold();self.assertEqual(self.account.original('1'),raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.account.claim_payment_submission(raw)

    def test_exact_payment_guard_reuses_authenticated_original_and_checks_unknown_bytes(self):
        packet=self.packet(exists=True)
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}]
        raw=self.account.sign(self.account.review(outputs,packet))
        self.cold()
        with patch.object(accounts.wire,'decode_payment_document',side_effect=AssertionError('original redecoded')):
            self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(self.account.claim_payment_submission(raw)['state'],'PAYMENT_SUBMISSION_CLAIMED')
            self.assertEqual(self.account.payment_submission_status(raw)['state'],'ATTEMPTED')

        self.account.remember_account(self.packet(height=21,exists=True,nonce=1))
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'NONCES_CONSUMED_OUTCOME_UNRESOLVED')
        document=accounts.unpack(raw);document['payments'][0]['signature']='0'*128
        unknown=accounts.pack(document)
        with self.assertRaisesRegex(ValueError,'DOCUMENT_INVALID'):self.account.payment_submission_status(unknown)
        with self.assertRaisesRegex(ValueError,'DOCUMENT_INVALID'):self.account.claim_payment_submission(unknown)
        self.assertEqual(self.account.original('1'),raw)

    def test_relay_chunk_rechecks_digest_even_after_storage_counters_are_refreshed(self):
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}]*100
        raw=self.account.sign(self.account.review(outputs,self.packet(exists=True)))
        check=lambda:None
        upload=self.account._prepare_relay_payment(None,check=check)
        other=self.account._prepare_relay_payment(None,check=check)
        self.assertEqual(self.account._read_relay_payment_chunk(upload,0,check=check),raw[:accounts.CHUNK_BYTES])
        self.account._claim_relay_payment(upload,check=check)
        with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
            self.account._claim_relay_payment(other,check=check)
        with self.account._lock,self.account._db.blobopen('batches','document',1) as blob:
            blob.seek(accounts.CHUNK_BYTES)
            blob.write(bytes([raw[accounts.CHUNK_BYTES]^1]))
        with self.account._lock:self.account._seal_store()
        with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_ORIGINALS_CORRUPT'):
            self.account._read_relay_payment_chunk(upload,accounts.CHUNK_BYTES,check=check)

    def test_relay_reservation_retires_if_its_batch_is_archived_before_claim(self):
        raw=self.account.sign(self.account.review([{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}],
            self.packet(exists=True)))
        check=lambda:None
        upload=self.account._prepare_relay_payment(None,check=check)
        self.account.archive()
        with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_RELAY_ORIGINAL_CHANGED'):
            self.account._claim_relay_payment(upload,check=check)
        self.assertIsNone(self.account._prepare_relay_payment(None,check=check))
        self.assertEqual(self.account.original(),raw)
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')

    def test_cold_open_authenticates_each_payment_document_once_and_preserves_pending_attempt(self):
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}]
        first=self.account.sign(self.account.review(outputs,self.packet(exists=True)))
        self.account.claim_payment_submission(first)
        advanced=self.packet(height=21,exists=True,nonce=1)
        self.account.remember_account(advanced)
        pending=self.account.sign(self.account.review(outputs,advanced))
        self.account.claim_payment_submission(pending)
        decode=accounts.wire._decode_payment_document
        with patch.object(accounts.wire,'_decode_payment_document',wraps=decode) as checked:
            self.cold()
        self.assertEqual(sum(call.args[0]==first for call in checked.call_args_list),1)
        self.assertEqual(sum(call.args[0]==pending for call in checked.call_args_list),1)
        self.assertEqual(self.account.original('1'),first)
        self.assertEqual(self.account.payment_submission_status(pending)['state'],'ATTEMPTED')
        self.assertEqual(self.account.snapshot()['next_signing_nonce'],'2')

    def test_creator_attempt_allows_only_exact_next_prefix_after_certified_progress(self):
        creator='a'*64
        other='b'*64
        initial=self.packet(exists=True)
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':str(offset+1)} for offset in range(4)]
        raw=self.account.sign(self.account.review(outputs,initial))
        original=accounts.wire.decode_payment_document(raw,self.pin)
        available=self.account.pending(initial,authenticated=True,creator=creator)
        self.assertEqual(available.rows(),original)
        self.account.check_creator_payment_prefix(creator,available.segment(0,2))
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
        changed=deepcopy(original[0]);changed['signature']='0'*128
        for invalid in ([changed],original[1:2],original[:1]+original[2:],original+original[:1]):
            with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):
                self.account.claim_creator_payment_prefix(creator,invalid)
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
        self.assertEqual(self.account.claim_creator_payment_prefix(creator,original[:2])['state'],'PAYMENT_SUBMISSION_CLAIMED')
        self.assertEqual(self.account.pending(initial,authenticated=True).rows(),original)
        for key in (creator,other):
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
                self.account.pending(initial,authenticated=True,creator=key)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.claim_payment_submission(raw)

        self.cold()
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.pending(self.packet(height=21,exists=True,nonce=1),creator=creator)
        progressed=self.packet(height=22,exists=True,nonce=2)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.pending(progressed,creator=other)
        suffix=self.account.pending(progressed,authenticated=True,creator=creator)
        self.assertEqual(suffix.rows(),original[2:])
        self.account.claim_creator_payment_prefix(creator,suffix)
        self.cold()
        entries=self.account._body['payment_submissions']
        self.assertEqual(next(iter(entries.values()))['creator_attempt'],{'key':creator,'until':'4'})
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.check_creator_payment_prefix(creator,original[2:])
        self.assertIsNone(self.account.pending(self.packet(height=23,exists=True,nonce=4),creator=creator))
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'NONCES_CONSUMED_OUTCOME_UNRESOLVED')

    def test_creator_guard_keeps_unlinked_attempts_and_legacy_unknown_unavailable(self):
        creator='a'*64
        packet=self.packet(exists=True)
        raw=self.account.sign(self.account.review([{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}],packet))
        original=accounts.wire.decode_payment_document(raw,self.pin)
        self.account.claim_payment_submission(raw)
        self.cold()
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.pending(packet,creator=creator)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.claim_creator_payment_prefix(creator,original)
        submissions=deepcopy(self.account._body['payment_submissions'])
        next(iter(submissions.values()))['state']='LEGACY_UNKNOWN'
        self.account._write({'payment_submissions':submissions})
        self.cold()
        self.assertEqual(self.account.pending(packet,authenticated=True).rows(),original)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.account.pending(packet,authenticated=True,creator=creator)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.account.claim_creator_payment_prefix(creator,original)

    def test_prepared_creator_attempt_uses_only_a_leading_slice_without_rereading(self):
        creator='a'*64
        packet=self.packet(exists=True)
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':str(n)} for n in (1,2,3)]
        raw=self.account.sign(self.account.review(outputs,packet))
        rows=accounts.wire.decode_payment_document(raw,self.pin)
        with patch.object(self.account,'_original_for_nonce',wraps=self.account._original_for_nonce) as read:
            claim=self.account._prepare_creator_payment_prefix(creator,rows)
            for invalid in (False,0,4):
                with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):claim(invalid)
            self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(claim(2)['state'],'PAYMENT_SUBMISSION_CLAIMED')
            with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):claim(1)
        read.assert_called_once_with(0)
        self.cold()
        entry=next(iter(self.account._body['payment_submissions'].values()))
        self.assertEqual(entry['creator_attempt'],{'key':creator,'until':'2'})
        self.assertEqual(self.account.original(),raw)

    def test_prepared_creator_attempt_expires_when_the_sealed_account_changes(self):
        creator='a'*64
        packet=self.packet(exists=True)
        raw=self.account.sign(self.account.review([{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}],packet))
        rows=accounts.wire.decode_payment_document(raw,self.pin)
        claim=self.account._prepare_creator_payment_prefix(creator,rows)
        self.account.remember_account(self.packet(height=21,exists=True))
        with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):claim(1)
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')

    def test_runtime_claim_uses_each_accounts_count_in_selected_block_prefix(self):
        creator='a'*64
        other=accounts.AccountProfile.create('Second',label='Public fixture')
        self.profiles.append(other)
        other.bind(self.pin)
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':str(n)} for n in (1,2)]
        first,second=self.account,other
        originals={}
        for account in (first,second):
            packet=policy_packet(self.pin,account.public_address(),height=20,exists=True,balance=1000000)
            raw=account.sign(account.review(outputs,packet))
            originals[account]=accounts.wire.decode_payment_document(raw,self.pin)
        self.assertEqual(first._tip,second._tip)
        node=SimpleNamespace(_tip=first._tip)
        cores={block:{'body':{'producer_key':creator,
            'payments':[originals[account][offset] for account in (first,second)]}}
            for offset,block in enumerate(('first','second'))}
        producer=SimpleNamespace(_verified_original=lambda identifier,**_: (None,cores[identifier]))
        runtime=SimpleNamespace(node=node,_node=lambda:node,producer=producer,
            accounts={account.name:account for account in (first,second)},_drains={},_relayed_sources={})
        claim=ProtocolRuntime._creator_payment_claim(runtime,creator,tuple(cores),lambda:None)
        with self.assertRaisesRegex(ValueError,'DRAIN_PENDING_CHANGED'):
            claim(('second',))
        claim(('first',))
        for account in (first,second):
            entry=next(iter(account._body['payment_submissions'].values()))
            self.assertEqual(entry['creator_attempt'],{'key':creator,'until':'1'})

    def test_cold_open_rejects_malformed_persisted_creator_attempt(self):
        creator='a'*64
        invalid=[('UNSENT',{'key':creator,'until':'1'}),('LEGACY_UNKNOWN',{'key':creator,'until':'1'}),
            ('ATTEMPTED',{'key':creator.upper(),'until':'1'}),('ATTEMPTED',{'key':creator,'until':'01'}),
            ('ATTEMPTED',{'key':creator,'until':1}),('ATTEMPTED',{'key':creator,'until':'0'}),
            ('ATTEMPTED',{'key':creator,'until':'3'}),('ATTEMPTED',{'key':creator,'until':'1','extra':'1'})]
        outputs=[{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}]*2
        for index,(state,attempt) in enumerate(invalid):
            with self.subTest(state=state,attempt=attempt):
                name='Invalid'+str(index)
                profile=accounts.AccountProfile.create(name,label='Public fixture');self.profiles.append(profile)
                profile.bind(self.pin)
                packet=policy_packet(self.pin,profile.public_address(),height=20,exists=True,balance=1000000)
                profile.sign(profile.review(outputs,packet))
                submissions=deepcopy(profile._body['payment_submissions'])
                next(iter(submissions.values())).update(state=state,creator_attempt=attempt)
                profile._write({'payment_submissions':submissions})
                with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_STORE'):
                    profile._validate_payment_submissions()
                profile.close()
                with self.assertRaisesRegex(ValueError,'PROFILE_INVALID_OR_UNAVAILABLE'):
                    accounts.AccountProfile.open(name)

    def test_manual_payment_core_creation_ignores_old_miner_stop_but_honors_node_stop(self):
        from backend.gg_protocol_runtime import ProtocolRuntime
        packet=self.packet(exists=True)
        self.account.sign(self.account.review([{'recipient':public_key(50).pubkey().hex(),'amount_atomic':'1'}],packet))
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.execute('CREATE TABLE protocol_cores(identifier TEXT,producer TEXT,core BLOB,sequence INTEGER)')
        db.execute('CREATE INDEX protocol_active ON protocol_cores(producer,sequence)')
        key=public_key(300).pubkey().hex();observed=[]
        def produce(producer,values,size,*,check):
            check();observed.extend(values.rows());return [{'block':'b'*64}]
        controller=ProtocolRuntime();controller.owner=SimpleNamespace(_lock=threading.RLock(),_db=db,
            descriptor=lambda:{'public_keys':['a'*64,key,'c'*64]})
        controller.node=SimpleNamespace(role='VALIDATOR',_node={},process_ready=lambda:True,_check_start=lambda:None,
            binary=self.account._binary,_stamp=self.account._stamp,selected_proof=lambda *args,**kwargs:packet)
        controller.producer=SimpleNamespace(produce_batch=produce)
        controller.accounts[self.account.name]=self.account
        controller._mine_cancel.set();controller._mine_until=time.monotonic()-1
        result=controller.dispatch('protocol.submit_account',{'profile':self.account.name,'transactions_per_block':1})
        self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW');self.assertEqual(len(observed),1)
        self.assertTrue(controller._mine_cancel.is_set())
        controller._cancel.set()
        with self.assertRaisesRegex(ValueError,'TARGET_STOPPED'):
            controller.dispatch('protocol.submit_account',{'profile':self.account.name,'transactions_per_block':1})

    def test_manual_payment_staging_failure_keeps_the_protected_original_unsent(self):
        from backend import gg_protocol_payments as payments
        core=self.packet(exists=True)
        def selected(kind,address,*,packet=None):
            return policy_packet(self.pin,address,height=20,exists=True,balance=1000000)
        node=SimpleNamespace(anchor=self.pin,binary=Path('PUBLIC-unused'),_stamp=None,_node={},role='VALIDATOR',selected_proof=selected)
        observed=[]
        def publish(command,args):
            raw=self.account.original('1')
            observed.append((command,dict(args),self.account.payment_submission_status(raw)['state']))
            # This stops at signed-core staging, before any transport claim.
            raise ValueError('GG_TEST_STAGING_FAILED')
        controller=SimpleNamespace(node=node,_node=lambda:node,accounts={self.account.name:self.account},
            owner=SimpleNamespace(descriptor=lambda:{'public_keys':['fixture-owner','fixture-producer']}),
            _cancel=threading.Event(),_view_lock=threading.RLock(),_transfers={},dispatch=publish,_code=lambda error:str(error))
        with patch.object(payments,'_fresh',return_value=core), patch.object(payments,'_route',return_value=('fixture-producer',None)):
            review=payments.prepare(controller,{'profile':self.account.name,
                'recipient':'0x'+public_key(50).pubkey().hex(),'amount_atomic':'1'})
            result=payments.confirm(controller,{'review_id':review['review_id']})
        self.assertEqual(observed,[('protocol.submit_account',
            {'profile':self.account.name,'producer_slot':0,'transactions_per_block':1},'UNSENT')])
        self.assertEqual(result['state'],'SIGNED_UNSENT')
        self.assertEqual(result['error'],'GG_TEST_STAGING_FAILED')
        raw=self.account.original('1')
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
        self.assertEqual(controller._transfers,{})
        self.cold()
        self.assertEqual(self.account.original('1'),raw)
        self.assertEqual(self.account.payment_submission_status(raw)['state'],'UNSENT')
        self.assertEqual(self.account.claim_payment_submission(raw)['state'],'PAYMENT_SUBMISSION_CLAIMED')

    def test_governance_collection_cannot_mix_proposals_or_invent_quorum(self):
        from backend import gg_protocol_governance as governance,gg_protocol_upgrade as upgrade
        core=self.packet();core['state']['protocol']={'committee':self.pin['genesis']['protocol']['committee']}
        with patch('backend.gg_financial_protocol.verify_selected',return_value={}):
            intent=upgrade.make_upgrade_intent(core,self.pin,source_commitment='a'*64,activation_height='25',expires_height='100',
                wallet_registration={'schema':upgrade.POLICY_SCHEMA,'work_target':'f'*64,'max_work_heights':'64','max_registrations_per_block':'8'})
            merged=governance.merge_upgrade_intents([intent,deepcopy(intent)],core,self.pin)
            self.assertEqual(merged,intent)
            with self.assertRaisesRegex(ValueError,'QUORUM'):
                upgrade.verify_upgrade_intent(merged,core,self.pin)
            changed=deepcopy(intent);changed['upgrade']['body']['source_commitment']='b'*64
            with self.assertRaisesRegex(ValueError,'PROPOSAL_MISMATCH'):
                governance.merge_upgrade_intents([intent,changed],core,self.pin)

    def test_receiver_review_required_blocks_manual_payment_before_any_original(self):
        from backend import gg_protocol_payments as payments
        core=self.packet(exists=True);core['state']['protocol']={'time_ns':str(time.time_ns())}
        from datetime import datetime,timezone
        core['signed_header']={'header':{'time':datetime.now(timezone.utc).isoformat()}}
        def selected(kind,address,*,packet=None):
            return policy_packet(self.pin,address,height=20,exists=True,balance=1000000)
        node=SimpleNamespace(role='LIGHT',anchor=self.pin,binary=Path('PUBLIC-unused'),_stamp=None,_node={},
            process_ready=lambda:True,certified_state=lambda:core,selected_proof=selected,
            _call=lambda value:{'schema':'gg.protocol.payment-capabilities.v1','accepts_payment_originals':True,
                'receipt_lookup':True,'node_admission_ready':True,'payment_admission_ready':False})
        controller=SimpleNamespace(_control=threading.RLock(),_cancel=threading.Event(),_transfers={},
            owner=None,producer=None,
            node=node,_node=lambda:node,accounts={self.account.name:self.account},
            snapshot=lambda:{'node_ready':True,'connection_state':'CONNECTED'})
        with patch('backend.gg_protocol_payment_relay.ensure',return_value=SimpleNamespace(node=node)), \
                self.assertRaisesRegex(ValueError,'RECEIVER_PRODUCER_REVIEW_REQUIRED'):
            payments.prepare(controller,{'profile':self.account.name,'recipient':'0x'+public_key(50).pubkey().hex(),'amount_atomic':'1'})
        self.assertEqual(self.account.batch_count(),0)
        self.assertEqual(self.account.snapshot()['next_signing_nonce'],'0')


if __name__=='__main__':unittest.main()
