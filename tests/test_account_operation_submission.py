"""Real protected account operation guards; SDK account lookups are policy seams.

No nodes, network requests or real user profiles are opened. Fee signatures,
exact original batches, protected account heads and archive/cold validation run
normally inside an owned disposable test budget.
"""
from contextlib import ExitStack
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from backend import gg_financial_account as accounts, gg_financial_dag as financial
from backend import gg_protocol_operations as operations, portable_wallet_vault as vault
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_account import policy_packet,account_policy
from tests.test_protocol_integrated_profiles import public_protocol_pin


class AccountOperationSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='gg-account-op-guard-')
        self.addCleanup(self.temporary.cleanup)
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(accounts,'ROOT',self.budget.path/'accounts'))
        self.stack.enter_context(vault.session('PUBLIC disposable operation guard test password'))
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.profiles=[];self.addCleanup(lambda:[profile.close() for profile in self.profiles])
        self.profile=accounts.AccountProfile.create('OperationOwner',label='Public disposable operation owner')
        self.profiles.append(self.profile)
        self.pin=public_protocol_pin(reward_account=self.profile.public_address())
        self.profile.bind(self.pin)
        self.intent={'producer':deepcopy(self.pin['genesis']['protocol']['initial_producers'][0])}

    def packet(self,nonce=0,height=1):
        return policy_packet(self.pin,self.profile.public_address(),nonce=nonce,height=height,balance=10**12)

    def sign(self,nonce=0,height=1):
        return self.profile.sign_operation(self.profile.review_operation(self.intent,self.packet(nonce,height)))

    def cold(self):
        self.profile.close();self.profile=accounts.AccountProfile.open('OperationOwner');self.profiles.append(self.profile)

    def seal_legacy(self):
        # Generate the exact preceding schema through a real owner-signed head,
        # as an old executable would have persisted it; never edit user files.
        self.profile._check();legacy=deepcopy(self.profile._body)
        legacy['schema']=accounts.ARCHIVE_PROTOCOL_SCHEMA if self.profile._segments is not None else accounts.PROTOCOL_SCHEMA
        legacy.pop('operation_submissions')
        legacy.pop('payment_submissions',None)
        self.profile._db.execute('BEGIN IMMEDIATE');self.profile._body=legacy
        self.profile._put();self.profile._commit()

    def test_new_original_registers_atomically_and_claim_survives_cold_reopen(self):
        raw=self.sign();value=operations.decode_authorization(raw,self.pin)
        identifier=operations.authorization_id(value['fee'])
        row=self.profile._body['operation_submissions'][identifier]
        self.assertEqual(row,{'batch':'1','nonce':'0','document_hash':hashlib.sha256(raw).hexdigest(),'state':'UNSENT'})
        self.assertEqual(self.profile.claim_operation_submission(raw)['state'],'AUTHORIZATION_SUBMISSION_CLAIMED')
        self.cold();self.assertEqual(self.profile.original('1'),raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.profile.claim_operation_submission(raw)
        self.assertEqual(self.profile.batch_count(),1)

    def test_operation_status_is_exact_read_only_and_preserves_consumed_state(self):
        raw=self.sign();before=deepcopy(self.profile._body);changes=self.profile._db.total_changes
        row=self.profile.operation_submission_status(raw)
        self.assertEqual(row['state'],'UNSENT');self.assertEqual(row['batch_number'],'1')
        self.assertEqual(row['document_hash'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.profile._body,before);self.assertEqual(self.profile._db.total_changes,changes)
        self.profile.claim_operation_submission(raw)
        self.assertEqual(self.profile.operation_submission_status(raw)['state'],'ATTEMPTED')

    def test_legacy_operation_status_does_not_migrate_or_invent_unsent(self):
        raw=self.sign();self.seal_legacy();before=deepcopy(self.profile._body);changes=self.profile._db.total_changes
        self.assertEqual(self.profile.operation_submission_status(raw)['state'],'LEGACY_UNKNOWN')
        self.assertEqual(self.profile._body,before);self.assertEqual(self.profile._db.total_changes,changes)

    def test_legacy_pending_authorization_migrates_to_unknown_without_resigning_original(self):
        raw=self.sign();address=self.profile.public_address();head=self.profile._body['batch_head']
        self.seal_legacy();self.cold()
        row=next(iter(self.profile._body['operation_submissions'].values()))
        self.assertEqual(row['state'],'LEGACY_UNKNOWN')
        self.assertEqual(self.profile.public_address(),address);self.assertEqual(self.profile.anchor(),self.pin)
        self.assertEqual(self.profile._body['batch_head'],head);self.assertEqual(self.profile.original('1'),raw)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.profile.claim_operation_submission(raw)

    def test_nonce_proof_retires_active_entry_but_old_original_remains_unclaimable(self):
        raw=self.sign();self.profile.claim_operation_submission(raw)
        self.profile.remember_account(self.packet(nonce=1,height=2))
        self.assertEqual(self.profile._body['operation_submissions'],{})
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.profile.claim_operation_submission(raw)
        self.cold();self.assertEqual(self.profile.original('1'),raw)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.profile.claim_operation_submission(raw)

    def test_concurrent_claims_and_different_owner_reference_share_one_account_reservation(self):
        raw=self.sign();barrier=threading.Barrier(2);outcomes=[]
        def claim():
            barrier.wait()
            try:outcomes.append(self.profile.claim_operation_submission(raw)['state'])
            except ValueError as error:outcomes.append(str(error))
        threads=[threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(3)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertCountEqual(outcomes,['AUTHORIZATION_SUBMISSION_CLAIMED','GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED'])

    def test_foreign_authorization_cannot_consume_other_accounts_guard(self):
        raw=self.sign()
        other=accounts.AccountProfile.create('Other',label='Public other owner');self.profiles.append(other);other.bind(self.pin)
        with self.assertRaisesRegex(ValueError,'SUBMISSION_OWNER'):other.claim_operation_submission(raw)
        self.assertEqual(other._body['operation_submissions'],{})
        self.assertEqual(next(iter(self.profile._body['operation_submissions'].values()))['state'],'UNSENT')

    def test_tampered_guard_or_removed_pending_entry_is_rejected_on_cold_open(self):
        raw=self.sign();self.profile._write({'operation_submissions':{}});self.profile.close()
        with self.assertRaisesRegex(ValueError,'INVALID_OR_UNAVAILABLE'):accounts.AccountProfile.open('OperationOwner')

    def test_claim_commit_failure_cannot_expose_consumed_reservation(self):
        raw=self.sign()
        with patch.object(self.profile,'_commit',side_effect=OSError('PUBLIC reservation commit failure')):
            with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):self.profile.claim_operation_submission(raw)
        self.cold()
        self.assertEqual(next(iter(self.profile._body['operation_submissions'].values()))['state'],'UNSENT')
        self.profile.claim_operation_submission(raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.profile.claim_operation_submission(raw)

    def test_queue_limit_is_active_only_and_checked_before_fee_signature(self):
        with patch.object(accounts,'MAX_OPERATION_SUBMISSIONS',1):
            first=self.sign();review=self.profile.review_cancellation(self.packet())
            with patch.object(self.profile._key,'sign_message',side_effect=AssertionError('fee signed beyond queue limit')):
                with self.assertRaisesRegex(ValueError,'SUBMISSION_LIMIT'):self.profile.sign_operation(review)
            self.profile.claim_operation_submission(first)
            self.profile.remember_account(self.packet(nonce=1,height=2))
            second=self.sign(nonce=1,height=2)
        self.assertEqual(self.profile.batch_count(),2)
        self.assertEqual(len(self.profile._body['operation_submissions']),1)
        self.assertNotEqual(operations.authorization_id(operations.decode_authorization(first,self.pin)['fee']),
                            operations.authorization_id(operations.decode_authorization(second,self.pin)['fee']))

    def test_archived_original_guard_and_claim_remain_exact(self):
        raw=self.sign();self.profile.archive();self.cold()
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_PAYMENT_GUARD_SCHEMA)
        self.assertEqual(self.profile.original('1'),raw)
        self.profile.claim_operation_submission(raw);self.profile.archive();self.cold()
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.profile.claim_operation_submission(raw)
        self.assertEqual(self.profile.original('1'),raw)

    def test_faulted_legacy_account_can_be_inspected_but_never_claims_or_migrates(self):
        raw=self.sign();self.seal_legacy()
        self.profile._write({'fault':'GG_ACCOUNT_UNEXPECTED_NONCE'});self.cold()
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_PROTOCOL_SCHEMA)
        self.assertEqual(self.profile.snapshot()['last_error'],'GG_ACCOUNT_UNEXPECTED_NONCE')
        with self.assertRaisesRegex(ValueError,'UNEXPECTED_NONCE'):self.profile.claim_operation_submission(raw)


if __name__=='__main__':unittest.main()
