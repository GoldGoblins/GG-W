"""Real protected keys/SQLite/signatures; SDK account lookup is a policy seam.

No synthetic certificate is submitted to the native verifier. Separate owned
integration checks must exercise this profile with actual SDK account proofs.
"""
from contextlib import ExitStack,closing
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend import gg_financial_account as accounts,gg_financial_dag as financial,gg_financial_wire as wire
from backend import portable_wallet_vault as portable,gg_node_vault as vault
from backend.gg_parallel_dag import pack
from tests.test_financial_general_clients import public_general_pin,public_key,repin,signed_payment


def policy_packet(anchor,address,*,nonce=0,balance=100000,exists=True,height=1,identifier='a'*64):
    # Deliberately incomplete SDK fixture. Only the explicit lookup seam below
    # consumes this; no cryptographic verifier or live peer receives it.
    return {'schema':'gg.consensus.proof.v1',**deepcopy(anchor),
        'state':{'height':height,'state_root':hashlib.sha256(('PUBLIC policy root '+str(height)).encode()).hexdigest()},
        'signed_header':{'header':{'height':str(height+1)},'commit':{'block_id':{'hash':identifier}}},
        'expected_financial_account':address,
        'financial_account':{'test_policy_account':{'address':address,'nonce':str(nonce),'balance_atomic':str(balance)} if exists else None,
                             'test_policy_requested_address':address}}


def account_policy(packet,trust,address,**options):
    if (packet['genesis']!=trust['genesis'] or packet['genesis_hash']!=trust['genesis_hash']
            or packet['expected_financial_account']!=address or packet['financial_account']['test_policy_requested_address']!=address):raise ValueError('PUBLIC_POLICY_REQUEST_MISMATCH')
    row=packet['financial_account']['test_policy_account']
    return {'financial_account_verified':True,'financial_account_address':address,'financial_account_exists':row is not None,
            'financial_account':deepcopy(row),'financial_account_scope':'EXPLICIT_TEST_SDK_LOOKUP_POLICY_SEAM_NOT_CRYPTOGRAPHY'}


class ProtectedFinancialAccountTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-independent-account-');self.addCleanup(self.temp.cleanup)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(accounts,'ROOT',Path(self.temp.name)/'accounts'))
        self.stack.enter_context(portable.session('PUBLIC independent account vault fixture'))
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.profiles=[];self.addCleanup(self.close_profiles);self.anchor=public_general_pin()

    def close_profiles(self):
        for profile in self.profiles:profile.close()

    def create(self,name='Alice'):
        profile=accounts.AccountProfile.create(name,label='Public account fixture');self.profiles.append(profile);return profile

    def open(self,name='Alice'):
        profile=accounts.AccountProfile.open(name);self.profiles.append(profile);return profile

    def bound(self,name='Alice'):
        profile=self.create(name);profile.bind(self.anchor);return profile

    def packet(self,profile,**options):return policy_packet(self.anchor,profile.public_address(),**options)

    def outputs(self,count=1):return [{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'} for _ in range(count)]

    def test_independent_key_is_protected_and_grants_no_node_or_money(self):
        profile=self.create();view=profile.snapshot();secret=bytes(profile._key)
        self.assertEqual(view['role'],'account');self.assertEqual(view['state'],'UNBOUND')
        self.assertIsNone(view['account_exists']);self.assertEqual(view['signed_batches'],0)
        self.assertFalse(view['hardware_signer']);self.assertFalse(view['whole_disk_rollback_protection'])
        self.assertNotIn('validator',view);self.assertNotIn('protected_key',view)
        raw=(profile.root/'account.sqlite3').read_bytes()
        self.assertNotIn(secret,raw);self.assertNotIn(secret[:32],raw)
        self.assertNotIn(secret[:32].hex().encode(),raw)
        self.assertNotIn(profile.public_address(),financial.reserved_account_keys(self.anchor['genesis']))

    def test_exclusive_cold_open_keeps_same_key_and_network(self):
        profile=self.bound();address=profile.public_address()
        with self.assertRaisesRegex(ValueError,'PROFILE_IN_USE'):accounts.AccountProfile.open('Alice')
        profile.close();resumed=self.open()
        self.assertEqual(resumed.public_address(),address);self.assertEqual(resumed.anchor(),self.anchor)
        self.assertEqual(resumed.snapshot()['signed_batches'],0)

    def test_binding_is_immutable_and_rejects_legacy_or_wrong_pin(self):
        profile=self.bound();other=deepcopy(self.anchor);other['genesis']['chain_id']='ggnet:'+'f'*24
        other['genesis']['financial_dag']['native_chain_id']=other['genesis']['chain_id'];repin(other)
        with self.assertRaisesRegex(ValueError,'NETWORK_ALREADY_BOUND'):profile.bind(other)
        changed=deepcopy(self.anchor);changed['genesis_hash']='0'*64
        with self.assertRaises(ValueError):profile.bind(changed)
        value=profile.anchor();value['genesis']['symbol']='changed'
        self.assertEqual(profile.anchor(),self.anchor)

    def test_signs_5000_actual_payments_after_durable_commit_and_reopens_exactly(self):
        profile=self.bound();packet=self.packet(profile);outputs=self.outputs(5000)
        review=profile.review(outputs,packet);self.assertFalse(review.summary()['signatures_created'])
        raw=profile.sign(review);values=wire.decode_payment_document(raw,self.anchor)
        self.assertEqual(len(values),5000);self.assertEqual([row['body']['nonce'] for row in values],list(range(5000)))
        self.assertEqual({row['body']['sender'] for row in values},{profile.public_address()})
        self.assertEqual(profile.original(),raw);self.assertEqual(profile.snapshot()['next_signing_nonce'],'5000')
        self.assertEqual(pack(json.loads(raw)),raw)
        with patch.object(wire,'verify_signature',side_effect=AssertionError('fresh local signature was checked again')):
            self.assertEqual(profile.pending(packet),raw)
        progress=[];payments=[]
        profile.close()
        with patch.object(wire,'_decode_unique_json',wraps=wire._decode_unique_json) as decoded, \
                patch.object(wire,'verify_signature',wraps=wire.verify_signature) as signatures:
            resumed=accounts.AccountProfile.open('Alice',replay_progress=lambda done,total:progress.append((done,total)),
                payment_replay_progress=lambda *row:payments.append(row))
        self.profiles.append(resumed)
        self.assertEqual(decoded.call_count,1)
        self.assertTrue(decoded.call_args.args[0]==raw,'cold replay parsed different original bytes')
        self.assertEqual(signatures.call_count,5000)
        self.assertEqual(progress,[(0,1),(1,1)])
        self.assertEqual(payments,[(1,1,count,5000) for count in (*range(0,5000,64),5000)])
        self.assertEqual(resumed.original(),raw)
        with patch.object(wire,'decode_payment_document',side_effect=AssertionError('rechecked original after replay')):
            self.assertEqual(resumed.pending(packet),raw)
            self.assertEqual(len(resumed.pending(packet,authenticated=True)),5000)
        with patch.object(resumed._key,'sign_message',side_effect=AssertionError('pending original was resigned')):
            self.assertEqual(resumed.pending(packet),raw)
        self.assertFalse(resumed.snapshot()['payments_executed_asserted'])

    def test_retained_replay_rejects_signed_payments_for_the_wrong_account_or_nonce(self):
        profile=self.bound()
        mismatches=(signed_payment(self.anchor,sender=profile._key,nonce=1),
                    signed_payment(self.anchor,sender=public_key(901)))
        for payment in mismatches:
            with self.subTest(body=payment['body']):
                raw=pack({'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':self.anchor['genesis_hash'],'payments':[payment]})
                with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_ORIGINALS_CORRUPT$'):
                    profile._check_payment_original(raw,0,1,check=lambda:None,retain=True)

    def test_review_is_immutable_foreign_and_stale_reviews_cannot_sign(self):
        profile=self.bound();review=profile.review(self.outputs(),self.packet(profile))
        with self.assertRaises(AttributeError):review._start=100
        other=self.bound('Bob')
        with self.assertRaises(ValueError):other.sign(review)
        with self.assertRaises(ValueError):profile.sign({'verified':True,'outputs':self.outputs()})
        profile.remember_account(self.packet(profile,height=2,balance=100001))
        with self.assertRaisesRegex(ValueError,'REVIEW_STALE'):profile.sign(review)
        with self.assertRaises(ValueError):accounts._AccountReview(None,None,None,None,0,[])
        self.assertEqual(profile.snapshot()['signed_batches'],0)

    def test_newer_certificate_with_identical_own_account_keeps_explicit_review_valid(self):
        profile=self.bound();review=profile.review(self.outputs(),self.packet(profile))
        profile.remember_account(self.packet(profile,height=2))
        raw=profile.sign(review)
        self.assertEqual(len(wire.decode_payment_document(raw,self.anchor)),1)

    def test_payment_preview_cannot_sign_a_provably_oversized_original(self):
        profile=self.bound();packet=self.packet(profile);outputs=self.outputs(3)
        destination=outputs[0]['recipient']
        placeholder=[{'body':{'version':1,'chain_id':self.anchor['genesis']['chain_id'],
            'genesis_hash':self.anchor['genesis_hash'],'sender':profile.public_address(),
            'recipient':destination,'amount_atomic':'1','nonce':nonce},'signature':'0'*128} for nonce in range(3)]
        minimum=wire.work_submission_staging_bytes(len(pack(placeholder)))
        with self.assertRaisesRegex(ValueError,'BATCH_EXCEEDS_RESOURCE_BUDGET'):
            profile.review(outputs,packet,submission_staging_bytes=minimum-1)
        self.assertEqual(profile.snapshot()['signed_batches'],0)
        review=profile.review(outputs,packet,submission_staging_bytes=minimum)
        signed=profile.sign(review)
        self.assertEqual(len(pack(json.loads(signed)['payments'])),len(pack(placeholder)))

    def test_funds_types_roles_and_point_checks_precede_any_signature(self):
        profile=self.bound();packet=self.packet(profile,balance=5)
        cases=[[],self.outputs(6),[{'recipient':profile.public_address(),'amount_atomic':'1'}],
               [{'recipient':'0'*64,'amount_atomic':'1'}],[{'recipient':self.anchor['genesis']['validators'][0],'amount_atomic':'1'}],
               [{'recipient':public_key(900).pubkey().hex(),'amount_atomic':1}],
               [{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'01'}],
               [{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'0'}],
               [{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1','fee':'0'}]]
        for outputs in cases:
            with self.subTest(outputs=outputs),self.assertRaises(ValueError):profile.review(outputs,packet)
        self.assertEqual(profile.snapshot()['signed_batches'],0)

    def test_unfunded_account_and_pending_nonce_cannot_create_new_intent(self):
        profile=self.bound()
        with self.assertRaisesRegex(ValueError,'UNFUNDED'):profile.review(self.outputs(),self.packet(profile,exists=False))
        review=profile.review(self.outputs(3),self.packet(profile,height=2));profile.sign(review)
        with self.assertRaisesRegex(ValueError,'PENDING_ORIGINAL'):profile.review(self.outputs(),self.packet(profile,nonce=1,height=3))

    def test_pending_suffix_preserves_account_envelopes_and_keeps_old_documents(self):
        profile=self.bound();raw=profile.sign(profile.review(self.outputs(3),self.packet(profile)))
        original=json.loads(raw)['payments'];packet=self.packet(profile,nonce=1,height=2)
        remaining=json.loads(profile.pending(packet))['payments']
        self.assertEqual([pack(row) for row in remaining],[pack(row) for row in original[1:]])
        with patch.object(wire,'decode_payment_document',wraps=wire.decode_payment_document) as decode:
            self.assertEqual(json.loads(profile.pending(packet))['payments'],remaining)
            self.assertEqual(profile.pending(packet,authenticated=True).rows(),remaining)
            self.assertEqual(profile.pending(packet,authenticated=True,nonce_limit=2).rows(),original[1:2])
            self.assertEqual(json.loads(profile.pending(packet,nonce_limit=2))['payments'],original[1:2])
            self.assertIsNone(profile.pending(packet,nonce_limit=1))
            advanced=self.packet(profile,nonce=2,height=3)
            self.assertEqual(profile.pending(advanced,authenticated=True).rows(),original[2:])
            decode.assert_not_called()
        altered=json.loads(raw)
        altered['payments'][2]['body']['amount_atomic']='2'
        with patch.object(profile,'_original_for_nonce',return_value=pack(altered)):
            with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_PAYMENT_DOCUMENT_INVALID'):
                profile.pending(advanced,authenticated=True)
        consumed=self.packet(profile,nonce=3,height=4)
        self.assertIsNone(profile.pending(consumed))
        self.assertEqual(profile.snapshot()['payment_state'],'NONCE_CONSUMED_OUTCOME_UNRESOLVED')
        self.assertFalse(profile.snapshot()['payments_executed_asserted'])
        next_raw=profile.sign(profile.review(self.outputs(),consumed))
        self.assertEqual(json.loads(next_raw)['payments'][0]['body']['nonce'],3)
        with patch.object(wire,'decode_payment_document',wraps=wire.decode_payment_document) as decode:
            self.assertEqual(profile.pending(consumed),next_raw)
            decode.assert_not_called()
        self.assertEqual(profile.original(1),raw)
        profile.close();resumed=self.open();self.assertEqual(resumed.original(1),raw);self.assertEqual(resumed.original(2),next_raw)

    def test_creator_queue_bounds_use_a_verified_nonce_and_protected_attempt_without_loading_payments(self):
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        self.anchor = public_protocol_pin()
        profile = self.bound()
        first = self.packet(profile)
        raw = profile.sign(profile.review(self.outputs(6), first))
        creator, other_creator = 'a' * 64, 'b' * 64
        payments = wire.decode_payment_document(raw, self.anchor, authenticated=True)
        verifier = (Path('PUBLIC-verifier'), object())
        with patch.object(profile, '_read_original') as read, patch.object(wire, 'decode_payment_document') as decode:
            self.assertEqual(profile._creator_queue_bounds(creator),
                             {'first_nonce': '0', 'eligible_end_nonce': '6', 'signed_end_nonce': '6', 'payments': 6})
            read.assert_not_called()
            decode.assert_not_called()
        profile.claim_creator_payment_prefix(creator, payments.segment(0, 2))
        with patch.object(profile, '_read_original') as read, patch.object(wire, 'decode_payment_document') as decode:
            with self.assertRaisesRegex(ValueError, '^GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED$'):
                profile._creator_queue_bounds(creator, packet=self.packet(profile, nonce=1, height=2))
            advanced = self.packet(profile, nonce=2, height=3)
            self.assertEqual(profile._creator_queue_bounds(creator, packet=advanced, verifier=verifier),
                             {'first_nonce': '2', 'eligible_end_nonce': '6', 'signed_end_nonce': '6', 'payments': 4})
            self.assertEqual(financial.verify_account.call_args.kwargs, {'binary': verifier[0], 'stamp': verifier[1]})
            with self.assertRaisesRegex(ValueError, '^GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED$'):
                profile._creator_queue_bounds(other_creator)
            with self.assertRaisesRegex(ValueError, '^GG_ACCOUNT_CERTIFICATE_REWIND$'):
                profile._creator_queue_bounds(creator, packet=first)
            read.assert_not_called()
            decode.assert_not_called()
        profile.sign_operation(profile.review_cancellation(advanced))
        with self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_MINING_ACCOUNT_HEAD_NOT_PAYMENT$'):
            profile._creator_queue_bounds(creator)
        self.assertEqual(profile._creator_queue_bounds(creator, packet=self.packet(profile, nonce=3, height=4)),
                         {'first_nonce': '3', 'eligible_end_nonce': '6', 'signed_end_nonce': '6', 'payments': 3})
        self.assertEqual(profile.original(1), raw)

    def test_renewal_ranges_follow_the_certified_nonce_and_respect_cancellation(self):
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        self.anchor=public_protocol_pin()
        profile=self.bound()
        raw=profile.sign(profile.review(self.outputs(4),self.packet(profile)))
        payments=wire.decode_payment_document(raw,self.anchor,authenticated=True)
        creator,first,second='a'*64,'b'*64,'c'*64
        claim=profile._prepare_creator_payment_prefix(creator,payments)
        with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_PAYMENT_RENEWAL_RANGE'):
            claim(3,renewable_cores=((first,1),(second,1)))
        self.assertEqual(profile.payment_submission_status(raw)['state'],'UNSENT')
        claim(3,renewable_cores=((first,1),(second,2)))
        self.assertEqual(profile._creator_renewal_head(creator),(first,0,1))
        self.assertEqual(profile._creator_queue_bounds(creator,allow_renewal=True)['payments'],4)

        certified=self.packet(profile,nonce=1,height=2)
        self.assertEqual(profile._creator_queue_bounds(creator,packet=certified,allow_renewal=True)['payments'],3)
        self.assertEqual(profile._creator_renewal_head(creator),(second,1,3))
        with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
            profile._creator_queue_bounds(creator)
        profile.sign_operation(profile.review_cancellation(certified))
        self.assertIsNone(profile._creator_renewal_head(creator))
        self.assertEqual(profile.original(1),raw)

    def test_legacy_creator_renewal_compares_the_exact_middle_slice_and_respects_cancellation(self):
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        self.anchor=public_protocol_pin()
        profile=self.bound()
        raw=profile.sign(profile.review(self.outputs(5),self.packet(profile)))
        payments=wire.decode_payment_document(raw,self.anchor)
        creator,identifier='a'*64,'b'*64
        profile.claim_creator_payment_prefix(creator,payments[:1])
        certified=self.packet(profile,nonce=1,height=2)
        profile.remember_account(certified)
        profile.claim_creator_payment_prefix(creator,payments[1:3])
        options={'verifier':(Path('PUBLIC-verifier'),None),'check':lambda:None}
        match=identifier,1,3
        before=profile._record_hash
        self.assertIsNone(profile._legacy_creator_renewal(creator,identifier,payments[1:2],certified,**options))
        self.assertIsNone(profile._legacy_creator_renewal(creator,identifier,[payments[1],payments[3]],certified,**options))
        self.assertEqual(profile._legacy_creator_renewal(creator,identifier,payments[1:3],certified,**options),match)
        self.assertEqual(profile._record_hash,before)
        profile.sign_operation(profile.review_cancellation(certified))
        self.assertIsNone(profile._legacy_creator_renewal(creator,identifier,payments[1:3],certified,expected=match,**options))
        self.assertIsNone(profile._creator_renewal_head(creator))
        self.assertEqual(profile.original(1),raw)

    def test_large_pending_original_reuses_verification_only_for_its_exact_bytes_and_genesis(self):
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        self.anchor=public_protocol_pin()
        profile=self.bound();raw=profile.sign(profile.review(self.outputs(3),self.packet(profile)))
        original=json.loads(raw)['payments']
        with patch.object(accounts,'PENDING_AUTH_CACHE_BYTES',1), \
                patch.object(wire,'verify_signature',wraps=wire.verify_signature) as verify_signature:
            first=profile.pending(self.packet(profile),authenticated=True)
            self.assertEqual(first.rows(),original)
            verify_signature.assert_not_called()
            _,verification,nonce=profile._verified_pending_original
            self.assertIs(type(verification),wire._VerifiedPaymentDocument)
            self.assertEqual(nonce,0)
            advanced=self.packet(profile,nonce=1,height=2)
            with patch.object(wire,'unpack',wraps=wire.unpack) as parse:
                part=profile.pending(advanced,authenticated=True,creator='a'*64)
                parse.assert_not_called()
                self.assertEqual(part.segment(0,1).rows(),original[1:2])
                parse.assert_called_once_with(pack(original[1]))
                self.assertEqual(profile.pending(advanced),pack({
                    'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':self.anchor['genesis_hash'],'payments':original[1:]}))
                self.assertEqual(parse.call_count,1)
            self.assertEqual(part.rows(),original[1:])
            limited=profile.pending(advanced,authenticated=True,creator='a'*64,nonce_limit=2)
            self.assertEqual(limited.rows(),original[1:2])
            self.assertEqual(json.loads(profile.pending(advanced,nonce_limit=2))['payments'],original[1:2])
            with patch.object(wire,'_matches_verified_payment_slice',wraps=wire._matches_verified_payment_slice) as match:
                profile.check_creator_payment_prefix('a'*64,limited)
                self.assertIs(match.call_args.kwargs['index'],verification)
                with self.assertRaisesRegex(ValueError,'ORIGINAL_MISMATCH'):
                    profile.check_creator_payment_prefix('a'*64,original[2:])
            self.assertEqual(profile._protected_payment_at_nonce(2),original[2])
            self.assertEqual(profile.payment_submission_status(raw)['state'],'UNSENT')
            verify_signature.assert_not_called()

            other_genesis=deepcopy(self.anchor);other_genesis['genesis']['chain_id']+='-changed'
            with self.assertRaisesRegex(ValueError,'PAYMENT_DOCUMENT_CHANGED'):
                verification.restore(raw,other_genesis)
            # Alter a row outside the restored suffix. The full document
            # digest must fail even when the requested rows are unchanged.
            altered=json.loads(raw);altered['payments'][0]['body']['amount_atomic']='2'
            altered_raw=pack(altered)
            with self.assertRaisesRegex(ValueError,'PAYMENT_DOCUMENT_CHANGED'):
                verification.restore(altered_raw,self.anchor)
            with patch.object(profile,'_original_for_nonce',return_value=altered_raw):
                with self.assertRaisesRegex(ValueError,'PAYMENT_DOCUMENT_INVALID'):
                    profile.pending(self.packet(profile,nonce=1,height=2),authenticated=True)
            verify_signature.assert_called_once()

    def test_unknown_commit_reopens_actual_boundary_without_exposing_or_resigning(self):
        for committed in (False,True):
            with self.subTest(committed=committed):
                profile=self.bound('Commit'+str(committed));packet=self.packet(profile);review=profile.review(self.outputs(3),packet)
                # This fault belongs to the original's own COMMIT. Migration
                # has a distinct durable boundary tested immediately below.
                profile._prepare_journal()
                self.assertEqual(profile._db.execute('PRAGMA user_version').fetchone(),(2,))
                commit=profile._commit;exposed=[]
                def failure():
                    if committed:commit()
                    raise OSError('PUBLIC injected commit response loss')
                with patch.object(profile,'_commit',side_effect=failure):
                    with self.assertRaisesRegex(ValueError,'STORE_WRITE_FAILED'):exposed.append(profile.sign(review))
                self.assertEqual(exposed,[])
                self.assertIsNone(profile._verified_pending_original)
                with self.assertRaises(ValueError):profile.sign(review)
                profile.close();resumed=self.open('Commit'+str(committed))
                self.assertEqual(resumed.snapshot()['signed_batches'],int(committed))
                if committed:
                    raw=resumed.original()
                    with patch.object(resumed._key,'sign_message',side_effect=AssertionError('unknown commit resigned')):self.assertEqual(resumed.pending(packet),raw)
                else:self.assertEqual(resumed.snapshot()['next_signing_nonce'],'0')

    def test_unknown_migration_commit_and_rollback_reply_never_sign_a_new_intent(self):
        for committed,rollback_lost in ((False,False),(True,False),(False,True)):
            with self.subTest(committed=committed,rollback_lost=rollback_lost):
                name='Migrate'+str(committed)+str(rollback_lost);profile=self.bound(name)
                with patch.object(profile,'_prepare_journal',lambda **options:None):
                    raw=profile.sign(profile.review(self.outputs(),self.packet(profile)))
                before=(profile.public_address(),profile._body['batch_head'],profile._body['next_nonce'],profile.batch_count(),
                        profile._body['protected_key'])
                review=profile.review(self.outputs(3),self.packet(profile,nonce=1,height=2))
                connection=profile._db;commit=profile._commit;sign=profile._key.sign_message;messages=[];exposed=[]
                class RollbackOutcome:
                    def __getattr__(self,attribute):return getattr(connection,attribute)
                    def execute(self,sql,*args):
                        result=connection.execute(sql,*args)
                        if sql=='ROLLBACK' and rollback_lost:raise OSError('PUBLIC lost rollback reply')
                        return result
                profile._db=RollbackOutcome()
                def failure():
                    if committed:commit()
                    raise OSError('PUBLIC lost migration commit reply')
                def observed(message):messages.append(message);return sign(message)
                with patch.object(profile,'_commit',side_effect=failure),patch.object(profile._key,'sign_message',side_effect=observed):
                    with self.assertRaisesRegex(ValueError,'STORE_WRITE_FAILED'):exposed.append(profile.sign(review))
                self.assertEqual(exposed,[]);self.assertTrue(profile._failed);self.assertTrue(messages)
                self.assertTrue(all(message.startswith(accounts.DOMAIN+b'HEAD\0') for message in messages),
                                'migration fault reached a new intent signature')
                self.assertEqual((profile.public_address(),profile._body['batch_head'],profile._body['next_nonce'],
                                  profile._body['batch_count'],profile._body['protected_key']),before)
                with self.assertRaises(ValueError):profile.sign(review)
                profile.close();resumed=self.open(name)
                self.assertEqual(resumed._db.execute('PRAGMA user_version').fetchone(),(2 if committed else 1,))
                self.assertEqual((resumed.public_address(),resumed._body['batch_head'],resumed._body['next_nonce'],
                                  resumed.batch_count(),resumed._body['protected_key']),before)
                with patch.object(resumed._key,'sign_message',side_effect=AssertionError('migration recovery resigned')):
                    self.assertEqual(resumed.original('1'),raw)
                following=resumed.sign(resumed.review(self.outputs(),self.packet(resumed,nonce=1,height=3)))
                self.assertEqual(resumed.snapshot()['next_signing_nonce'],'2');self.assertEqual(resumed.original('2'),following)

    def test_cold_replay_rejects_missing_changed_extra_or_wrong_original_metadata(self):
        for kind in ('missing','changed','extra','nonce','link'):
            with self.subTest(kind=kind):
                profile=self.bound('Corrupt'+kind);profile.sign(profile.review(self.outputs(2),self.packet(profile)));path=profile.root/'account.sqlite3';profile.close()
                with closing(sqlite3.connect(path)) as db,db:
                    if kind=='missing':db.execute('DELETE FROM batches')
                    elif kind=='changed':db.execute('UPDATE batches SET document=?',(b'{}',))
                    elif kind=='nonce':db.execute("UPDATE batches SET end_nonce='3'")
                    elif kind=='link':db.execute('UPDATE batches SET hash=?',('0'*64,))
                    else:
                        row=db.execute('SELECT hash,document FROM batches').fetchone()
                        db.execute('INSERT INTO batches VALUES(?,?,?,?,?,?)',(2,'2','4',row[0],'0'*64,row[1]))
                with self.assertRaisesRegex(ValueError,'PROFILE_INVALID'):accounts.AccountProfile.open('Corrupt'+kind)

    def test_external_warm_database_mutation_blocks_new_signatures(self):
        profile=self.bound();review=profile.review(self.outputs(),self.packet(profile))
        profile._db.execute('UPDATE state SET record=record')
        with self.assertRaisesRegex(ValueError,'STORE_CHANGED'):profile.sign(review)

    def test_verified_originals_snapshot_has_immutable_exact_prefix_metadata(self):
        profile=self.bound();originals=[];nonce=0
        empty=profile.verified_originals_snapshot()
        self.assertEqual(dict(empty),{'batch_count':'0','next_signing_nonce':'0','batch_head':profile._body['batch_head'],
            'prefix_count':'0','prefix_sha256':hashlib.sha256(b'GG-ACCOUNT-ORIGINALS-SNAPSHOT-v1\0'+b'0\0').hexdigest()})
        for count in (2,1,2):
            originals.append(profile.sign(profile.review(self.outputs(count),self.packet(profile,nonce=nonce,height=nonce+1))))
            nonce+=count
        for selector,prefix in ((0,0),('0',0),(1,1),('2',2),(None,3)):
            with self.subTest(prefix=selector):
                expected=hashlib.sha256(b'GG-ACCOUNT-ORIGINALS-SNAPSHOT-v1\0'+str(prefix).encode()+b'\0')
                for raw in originals[:prefix]:expected.update(hashlib.sha256(raw).digest())
                with patch.object(profile,'_replay_batches',wraps=profile._replay_batches) as replay,\
                        patch.object(profile,'original',side_effect=AssertionError('snapshot reread individual originals')),\
                        patch.object(profile._key,'sign_message',side_effect=AssertionError('snapshot signed bytes')):
                    snapshot=profile.verified_originals_snapshot(prefix_count=selector)
                self.assertEqual(replay.call_count,1)
                self.assertEqual(dict(snapshot),{'batch_count':'3','next_signing_nonce':'5','batch_head':profile._body['batch_head'],
                    'prefix_count':str(prefix),'prefix_sha256':expected.hexdigest()})
                with self.assertRaises(TypeError):snapshot['batch_count']='changed'
        retained=dict(snapshot)
        profile.sign(profile.review(self.outputs(),self.packet(profile,nonce=5,height=6)))
        self.assertEqual(dict(snapshot),retained)

    def test_verified_originals_snapshot_rejects_noncanonical_or_out_of_range_prefix(self):
        profile=self.bound();profile.sign(profile.review(self.outputs(),self.packet(profile)))
        for selector in (True,False,-1,1.0,float('inf'),float('nan'),'','00','01','-1','1.0',' 1',2,'2',2**53):
            with self.subTest(prefix=repr(selector)),self.assertRaises(ValueError):
                profile.verified_originals_snapshot(prefix_count=selector)

    def test_verified_originals_snapshot_replays_invalid_payment_beyond_short_or_zero_prefix(self):
        for prefix in (0,1):
            with self.subTest(prefix=prefix):
                profile=self.bound('SnapshotCorrupt'+str(prefix));profile.sign(profile.review(self.outputs(),self.packet(profile)))
                original=profile.sign(profile.review(self.outputs(),self.packet(profile,nonce=1,height=2)))
                # An owner-signed head over a well-linked but invalid payment
                # isolates semantic/crypto replay from the SQL mutation guard.
                malformed=json.loads(original);malformed['payments'][0]['body']['nonce']=2
                malformed['payments'][0]['signature']='0'*128;raw=pack(malformed)
                previous=profile._body['batch_head'];link=profile._batch_link(3,2,3,previous,hashlib.sha256(raw).hexdigest())
                profile._write({'batch_count':3,'next_nonce':'3','batch_head':link},batch=(3,'2','3',previous,link,raw))
                exposed=[]
                with self.assertRaises(ValueError):exposed.append(profile.verified_originals_snapshot(prefix_count=prefix))
                self.assertEqual(exposed,[])

    def test_verified_originals_snapshot_streams_archive_and_active_history_and_checks_cursor(self):
        profile=self.bound();originals=[]
        for nonce in range(2):
            originals.append(profile.sign(profile.review(self.outputs(),self.packet(profile,nonce=nonce,height=nonce+1))))
        profile.archive()
        originals.append(profile.sign(profile.review(self.outputs(),self.packet(profile,nonce=2,height=3))))
        self.assertEqual(profile._body['journal']['through'],'2')
        self.assertEqual(profile._db.execute('SELECT id FROM batches ORDER BY id').fetchall(),[(3,)])
        expected=hashlib.sha256(b'GG-ACCOUNT-ORIGINALS-SNAPSHOT-v1\0'+b'3\0')
        for raw in originals:expected.update(hashlib.sha256(raw).digest())
        with patch.object(profile,'_check_payment_original',wraps=profile._check_payment_original) as checked:
            snapshot=profile.verified_originals_snapshot()
        self.assertEqual([call.args[0] for call in checked.call_args_list],originals)
        self.assertEqual(snapshot['prefix_sha256'],expected.hexdigest())
        self.assertEqual(snapshot['batch_count'],'3');self.assertEqual(snapshot['next_signing_nonce'],'3')
        self.assertEqual(profile._segments._readers,0)
        changed=deepcopy(profile._body['journal']);changed['cursor']['next_nonce']='1'
        profile._write({'journal':changed})
        with self.assertRaisesRegex(ValueError,'OWN_JOURNAL_CURSOR'):profile.verified_originals_snapshot(prefix_count=0)
        self.assertEqual(profile._segments._readers,0)

    def test_verified_originals_snapshot_midwalk_cancel_publishes_no_metadata(self):
        profile=self.bound()
        for nonce in range(3):profile.sign(profile.review(self.outputs(),self.packet(profile,nonce=nonce,height=nonce+1)))
        validated=[];exposed=[];verify=profile._check_payment_original
        class Cancelled(RuntimeError):pass
        def observed(raw,start,end,*,check,progress=None,retain=False):
            result=verify(raw,start,end,check=check,progress=progress,retain=retain);validated.append(raw);return result
        def cancel():
            if validated:raise Cancelled('PUBLIC snapshot cancelled after first verified original')
        before=(profile._body['batch_head'],profile._body['next_nonce'],profile.batch_count(),profile._record_hash)
        with patch.object(profile,'_check_payment_original',side_effect=observed),self.assertRaises(Cancelled):
            exposed.append(profile.verified_originals_snapshot(prefix_count=1,check=cancel))
        self.assertEqual(len(validated),1);self.assertEqual(exposed,[])
        self.assertEqual((profile._body['batch_head'],profile._body['next_nonce'],profile.batch_count(),profile._record_hash),before)
        self.assertEqual(profile.verified_originals_snapshot()['batch_count'],'3')

    def test_verified_originals_snapshot_rejects_reentrant_record_or_head_change(self):
        for kind in ('record','head','memory'):
            with self.subTest(change=kind):
                profile=self.bound('Snapshot'+kind)
                profile.sign(profile.review(self.outputs(),self.packet(profile)))
                review=profile.review(self.outputs(),self.packet(profile,nonce=1,height=2))
                changed=[];exposed=[]
                def change_once():
                    if changed:return
                    changed.append(kind)
                    if kind=='record':profile._write({'label':'Public reentrant snapshot change'})
                    elif kind=='head':profile.sign(review)
                    else:profile._body['label']='Public reentrant in-memory snapshot change'
                with self.assertRaises(ValueError):
                    exposed.append(profile.verified_originals_snapshot(prefix_count=0,check=change_once))
                self.assertEqual(changed,[kind]);self.assertEqual(exposed,[])

    def test_verified_rewind_conflict_and_unknown_nonce_do_not_allow_spending(self):
        for kind in ('rewind','conflict','nonce'):
            with self.subTest(kind=kind):
                profile=self.bound('Floor'+kind);profile.remember_account(self.packet(profile,height=3))
                packet=self.packet(profile,height=2 if kind=='rewind' else 3,nonce=1 if kind=='nonce' else 0,
                                   identifier='b'*64 if kind=='conflict' else 'a'*64)
                with self.assertRaises(ValueError):profile.remember_account(packet)
                if kind!='rewind':
                    self.assertEqual(profile.snapshot()['state'],'FAULT');profile.close();resumed=self.open('Floor'+kind)
                    with self.assertRaises(ValueError):resumed.review(self.outputs(),self.packet(resumed,height=4))

    def test_vault_role_and_root_cannot_be_substituted(self):
        profile=self.create();cipher=__import__('base64').b64decode(profile._body['protected_key'])
        for role,root in (('consensus_account',profile.root),('financial_account',profile.root/'another')):
            with self.subTest(role=role,root=str(root)),self.assertRaises(ValueError):vault.crypt(cipher,profile.public_address(),role,root,decrypt=True,storage=profile._body['key_storage'])

    def test_hardlinked_database_and_invalid_names_are_rejected(self):
        for name in ('../Escape','A/B','A\\B','', '1Name'):
            with self.subTest(name=name),self.assertRaises(ValueError):accounts.AccountProfile.create(name,label='Public fixture')
        profile=self.create();path=profile.root/'account.sqlite3';profile.close();os.link(path,profile.root/'extra-link')
        with self.assertRaisesRegex(ValueError,'PROFILE_INVALID'):accounts.AccountProfile.open('Alice')


if __name__=='__main__':unittest.main()
