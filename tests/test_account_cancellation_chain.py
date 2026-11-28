"""Protected cancellation recovery; SDK account lookup is an explicit seam.

Only disposable keys and exact local journals are used. These checks establish
no native consensus result, transport success or permission to resend originals.
"""
from contextlib import ExitStack
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_financial_account as accounts,gg_financial_dag as financial
from backend import gg_financial_wire as wire
from backend import gg_protocol_operations as operations,portable_wallet_vault as vault
from backend import gg_protocol_payments as payments
from backend.gg_node_store import pack,unpack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_account import policy_packet,account_policy
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


class AccountCancellationChainTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='gg-cancel-chain-');self.addCleanup(temporary.cleanup)
        self.budget=ArtifactBudget(Path(temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(accounts,'ROOT',self.budget.path/'accounts'))
        self.stack.enter_context(vault.session('PUBLIC disposable cancellation-chain fixture'))
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.profiles=[];self.addCleanup(lambda:[profile.close() for profile in self.profiles])
        self.profile=accounts.AccountProfile.create('CancelOwner',label='Public disposable cancellation owner')
        self.profiles.append(self.profile)
        self.pin=public_protocol_pin(reward_account=self.profile.public_address());self.profile.bind(self.pin)
        self.intent={'producer':deepcopy(self.pin['genesis']['protocol']['initial_producers'][0])}

    def packet(self,nonce=0,height=1):
        return policy_packet(self.pin,self.profile.public_address(),nonce=nonce,height=height,balance=10**12)

    def sign(self,nonce=0,height=1):
        return self.profile.sign_operation(self.profile.review_operation(self.intent,self.packet(nonce,height)))

    def cancel(self,nonce=0,height=1):
        return self.profile.sign_operation(self.profile.review_cancellation(self.packet(nonce,height)))

    def identifier(self,raw):
        return operations.authorization_id(operations.decode_authorization(raw,self.pin)['fee'])

    def cold(self):
        self.profile.close();self.profile=accounts.AccountProfile.open('CancelOwner');self.profiles.append(self.profile)

    def append_fixture_authorization(self,intent,nonce,*,replacement=True,schema=None):
        """Owner-sign a malformed history to isolate cold/warm replay checks."""
        body=operations.fee_body(intent,self.pin,self.profile.public_address(),nonce,max_fee='1000000')
        value={'schema':operations.DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'intent':deepcopy(intent),
            'fee':{'body':body,'signature':self.profile._key.sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+pack(body)).hex()}}
        raw=pack(value);operations.decode_authorization(raw,self.pin)
        number=self.profile.batch_count()+1;start=int(self.profile._body['next_nonce']);end=start if replacement else start+1
        previous=self.profile._body['batch_head'];link=self.profile._batch_link(number,start,end,previous,hashlib.sha256(raw).hexdigest())
        rows=deepcopy(self.profile._body['operation_submissions'])
        rows[self.identifier(raw)]={'batch':str(number),'nonce':str(nonce),'document_hash':hashlib.sha256(raw).hexdigest(),'state':'UNSENT'}
        self.profile._write({'schema':schema or self.profile._body['schema'],'operation_submissions':rows,
            'next_nonce':str(end),'batch_count':number,'batch_head':link},batch=(number,str(start),str(end),previous,link,raw))
        return raw

    def cancellation_intent(self,replaces,nonce=0):
        return {'cancel':{'schema':'gg.financial.nonce-cancel.v1','genesis_hash':self.pin['genesis_hash'],
            'sender':self.profile.public_address(),'nonce':str(nonce),'replaces':replaces}}

    def test_new_cancellation_preserves_attempted_originals_and_nonce_after_cold_open(self):
        original=self.sign();self.profile.claim_operation_submission(original)
        first=self.cancel();self.profile.claim_operation_submission(first)
        old_head=self.profile._body['batch_head'];review=self.profile.review_cancellation(self.packet())
        self.assertEqual(unpack(review._intent)['cancel']['replaces'],self.identifier(first))
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_PAYMENT_GUARD_SCHEMA)
        self.assertEqual(self.profile._body['batch_head'],old_head)
        second=self.profile.sign_operation(review)
        self.assertNotEqual(first,second);self.assertEqual(self.profile._body['next_nonce'],'1')
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        self.cold()
        self.assertEqual([self.profile.original(str(i)) for i in range(1,4)],[original,first,second])
        self.assertEqual(self.profile.pending_authorization(self.packet()),second)
        self.assertEqual(self.profile.operation_submission_status(second)['state'],'UNSENT')
        for raw in (original,first):
            self.assertEqual(self.profile.operation_submission_status(raw)['state'],'ATTEMPTED')
            with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.profile.claim_operation_submission(raw)
        self.profile.claim_operation_submission(second);self.cold()
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):self.profile.claim_operation_submission(second)

    def test_legacy_unknown_states_survive_new_chain_and_payment_guard_upgrade(self):
        original=self.sign();first=self.cancel()
        # The preceding executable had no per-authorization attempt journal.
        legacy=deepcopy(self.profile._body);legacy['schema']=accounts.ARCHIVE_PROTOCOL_SCHEMA
        legacy.pop('operation_submissions');legacy.pop('payment_submissions')
        self.profile._db.execute('BEGIN IMMEDIATE');self.profile._body=legacy;self.profile._put();self.profile._commit()
        self.cold();self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_OPERATION_GUARD_SCHEMA)
        second=self.cancel();self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        self.assertEqual(self.profile._body['payment_submissions'],{})
        self.cold()
        for raw in (original,first):
            self.assertEqual(self.profile.operation_submission_status(raw)['state'],'LEGACY_UNKNOWN')
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.profile.claim_operation_submission(raw)
        self.assertEqual(self.profile.operation_submission_status(second)['state'],'UNSENT')
        self.assertEqual(self.profile._body['next_nonce'],'1')

    def test_new_schema_and_original_are_one_commit_and_failure_leaves_old_chain(self):
        original=self.sign();first=self.cancel();review=self.profile.review_cancellation(self.packet())
        with patch.object(self.profile,'_commit',side_effect=OSError('PUBLIC fixture lost commit')):
            with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):self.profile.sign_operation(review)
        self.cold()
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_PAYMENT_GUARD_SCHEMA)
        self.assertEqual(self.profile.batch_count(),2);self.assertEqual(self.profile._body['next_nonce'],'1')
        self.assertEqual(self.profile.original('1'),original);self.assertEqual(self.profile.original('2'),first)
        second=self.cancel();self.assertEqual(self.profile.batch_count(),3)
        self.assertEqual(operations.decode_authorization(second,self.pin)['intent']['cancel']['replaces'],self.identifier(first))

    def test_unlinked_repeated_nonce_is_rejected_by_cold_and_warm_validation(self):
        original=self.sign();self.cancel()
        self.append_fixture_authorization(self.cancellation_intent(self.identifier(original)),0,
            schema=accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        with self.assertRaisesRegex(ValueError,'ORIGINALS_CORRUPT'):
            self.profile._active_cursor_at(self.profile.batch_count(),lambda:None)
        self.profile.close()
        with self.assertRaisesRegex(ValueError,'INVALID_OR_UNAVAILABLE'):accounts.AccountProfile.open('CancelOwner')

    def test_older_schema_rejects_even_correctly_linked_repeated_nonce(self):
        self.sign();first=self.cancel()
        self.append_fixture_authorization(self.cancellation_intent(self.identifier(first)),0)
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_PAYMENT_GUARD_SCHEMA)
        self.profile.close()
        with self.assertRaisesRegex(ValueError,'INVALID_OR_UNAVAILABLE'):accounts.AccountProfile.open('CancelOwner')

    def test_link_to_non_immediate_cancellation_is_rejected_during_review_and_replay(self):
        self.sign();first=self.cancel()
        self.append_fixture_authorization(self.intent,1,replacement=False)
        with self.assertRaisesRegex(ValueError,'CANCELLATION_ORIGINAL_REQUIRED'):
            self.profile.review_cancellation(self.packet())
        self.append_fixture_authorization(self.cancellation_intent(self.identifier(first)),0,
            schema=accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        with self.assertRaisesRegex(ValueError,'ORIGINALS_CORRUPT'):
            self.profile._active_cursor_at(self.profile.batch_count(),lambda:None)
        self.profile.close()
        with self.assertRaisesRegex(ValueError,'INVALID_OR_UNAVAILABLE'):accounts.AccountProfile.open('CancelOwner')

    def test_archive_boundary_checks_previous_original_without_full_replay(self):
        original=self.sign();first=self.cancel();self.profile.archive()
        boundary=deepcopy(self.profile._body['journal']['cursor'])
        self.assertEqual(boundary,{'next_nonce':'1','last_cancel_nonce':'0'})
        second=self.cancel();self.assertEqual(self.profile._body['journal']['cursor'],boundary)
        with patch.object(self.profile,'_replay_batches',side_effect=AssertionError('warm replay scanned old history')):
            cursor,head=self.profile._active_cursor_at(3,lambda:None)
            self.assertEqual(cursor,boundary);self.assertEqual(head,self.profile._body['batch_head'])
            self.profile.archive()
        self.cold()
        self.assertEqual(self.profile._body['journal']['cursor'],boundary)
        self.assertEqual([self.profile.original(str(i)) for i in range(1,4)],[original,first,second])
        self.assertEqual(self.profile.pending_authorization(self.packet()),second)

    def test_archive_boundary_rejects_wrong_link_to_older_authorization(self):
        original=self.sign();self.cancel();self.profile.archive()
        self.append_fixture_authorization(self.cancellation_intent(self.identifier(original)),0,
            schema=accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        with self.assertRaisesRegex(ValueError,'ORIGINALS_CORRUPT'):
            self.profile._active_cursor_at(3,lambda:None)

    def test_reverse_lookup_keeps_earlier_cancel_when_latest_cancel_is_unrelated(self):
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'} for _ in range(2)]
        original=self.profile.sign(self.profile.review(outputs,self.packet()))
        first=self.cancel();second=self.cancel(nonce=1,height=2)
        self.assertEqual(self.profile._original_for_nonce(0),first)
        self.assertEqual(self.profile._original_for_nonce(1),second)
        self.assertNotEqual(self.profile._original_for_nonce(0),original)
        self.profile.archive();self.cold()
        self.assertEqual(self.profile._original_for_nonce(0),first)
        self.assertEqual(self.profile._original_for_nonce(1),second)

    def test_cancel_between_admission_and_claim_blocks_the_superseded_original(self):
        payments=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        raw=self.profile.sign(self.profile.review(payments,self.packet()))
        self.profile.check_payment_submission(raw)
        replacement=self.cancel();self.cold()
        head=self.profile._body['batch_head']
        with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ORIGINAL_MISMATCH'):
            self.profile.claim_payment_submission(raw)
        self.assertEqual(self.profile.original('1'),raw)
        self.assertEqual(self.profile.original('2'),replacement)
        self.assertEqual(self.profile.payment_submission_status(raw)['state'],'UNSENT')
        self.assertEqual(self.profile._body['batch_head'],head)

    def test_stop_during_original_lookup_leaves_protected_submission_unsent(self):
        payments=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        raw=self.profile.sign(self.profile.review(payments,self.packet()))
        original_for_nonce=self.profile._original_for_nonce
        stopped=False

        def lookup(nonce):
            nonlocal stopped
            original=original_for_nonce(nonce)
            stopped=True
            return original

        def check():
            if stopped:raise ValueError('GG_PROTOCOL_RELAY_TRANSFER_STOPPED')

        with patch.object(self.profile,'_original_for_nonce',side_effect=lookup):
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_RELAY_TRANSFER_STOPPED'):
                self.profile.claim_payment_submission(raw,check=check)
        self.cold()
        self.assertEqual(self.profile.payment_submission_status(raw)['state'],'UNSENT')

    def test_interrupted_relay_reports_exact_protected_submission_state(self):
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        raw=self.profile.sign(self.profile.review(outputs,self.packet()))
        with patch.object(accounts,'PENDING_AUTH_CACHE_BYTES',1):
            self.profile.pending(self.packet(),authenticated=True,creator='a'*64)
        payment=wire.decode_payment_document(raw,self.pin)[0]
        node=SimpleNamespace(anchor=self.pin,process_ready=lambda:True)
        record=payments._record(self.profile,payment,'1',raw)
        failure={'state':'TRANSFER_STOPPED_OR_UNRESOLVED','document_hash':record['document_hash'],
            'last_error':'GG_PROTOCOL_RELAY_TRANSFER_STOPPED'}
        relay=SimpleNamespace(_transfer_account=Mock(),_relay_views={self.profile.name:failure})
        controller=SimpleNamespace(_view_lock=threading.RLock(),_node=lambda:node,node=node,
            accounts={self.profile.name:self.profile},_cancel=threading.Event(),_code=str,
            _relay_views=relay._relay_views,_payment_prepared={},_payment_records={record['transaction_id']:record})
        query={'profile':self.profile.name,'transaction_id':record['transaction_id']}
        with patch('backend.gg_protocol_payment_relay.ensure',return_value=SimpleNamespace(
                node=SimpleNamespace(_call=Mock(return_value={'state':'NO_RECEIPT_LOCATION'})))) as ensure:
            payments._relay_send(controller,relay,self.profile,record)
            self.assertEqual(record['state'],'SIGNED_UNSENT')
            result=payments.status(controller,query)
            self.assertEqual(result['state'],'SIGNED_UNSENT')
            self.assertTrue(result['signed_original_unsubmitted'])
            ensure.assert_not_called()
            row_with_wrong_original={**record,'document_hash':'0'*64}
            self.assertFalse(payments._is_unsent(self.profile,row_with_wrong_original,raw))
            self.profile.claim_payment_submission(raw)
            with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
                self.profile.pending(self.packet(),authenticated=True,creator='a'*64)
            result=payments.status(controller,query)
            self.assertEqual(result['state'],'UNRESOLVED')
            self.assertFalse(result['signed_original_unsubmitted'])
        row=payments.history(controller,{'profile':self.profile.name})['payments'][0]
        self.assertEqual(row['state'],'UNRESOLVED')
        self.assertFalse(row['signed_original_unsubmitted'])
        self.assertFalse(row['payments_executed_asserted'])
        relay._transfer_account.assert_called_once_with(self.profile,'1')

        record.update(state='APPLIED',receipt={'receipt_outcome':'APPLIED','certificate_height':3})
        payments._submission_failed(controller,self.profile,record,'GG_PROTOCOL_RELAY_TRANSFER_STOPPED')
        self.assertEqual(record['state'],'APPLIED')
        self.assertEqual(record['receipt']['receipt_outcome'],'APPLIED')

    def test_later_nonce_in_archived_attempt_uses_exact_payment_without_full_replay(self):
        outputs=[{'recipient':public_key(900+i).pubkey().hex(),'amount_atomic':'1'} for i in range(3)]
        raw=self.profile.sign(self.profile.review(outputs,self.packet()))
        rows=wire.decode_payment_document(raw,self.pin)
        self.profile.claim_payment_submission(raw)
        self.cancel();self.profile.archive();self.cold()
        packet=self.packet(nonce=1,height=2)
        self.profile.remember_account(packet)
        head=self.profile._body['batch_head']
        with patch.object(self.profile,'_replay_batches',side_effect=AssertionError('full replay')), \
                patch.object(self.profile._key,'sign_message',side_effect=AssertionError('unexpected review signature')), \
                patch.object(wire,'decode_payment_document',wraps=wire.decode_payment_document) as decode:
            for _ in range(2):
                review=self.profile.review_cancellation(packet)
                self.assertEqual(unpack(review._intent),self.cancellation_intent(wire.intent_id(pack(rows[1])),1))
            decode.assert_called_once()
            journal=self.profile._body['journal']
            self.assertGreaterEqual(int(journal['through']),1)
            row,=list(self.profile._segments.rows(journal,position=1))
            changed=row[4]+b' '
            meta=deepcopy(row[3]);meta['hash']=self.profile._batch_link(1,0,3,meta['previous'],hashlib.sha256(changed).hexdigest())
            with patch.object(self.profile._segments,'rows',return_value=(item for item in [(*row[:3],meta,changed)])):
                with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_ORIGINALS_CORRUPT$'):
                    self.profile.review_cancellation(packet)
            decode.assert_called_once()
        self.assertEqual(self.profile._body['batch_head'],head)
        self.assertEqual(self.profile.original('1'),raw)

    def test_unarchived_chain_schema_survives_archive_and_later_payment_signing(self):
        # Exercise the legacy database variant without forcing early rotation.
        with patch.object(self.profile,'_prepare_journal',return_value=None):
            self.sign();self.cancel();self.cancel()
        self.assertEqual(self.profile._body['schema'],accounts.CANCELLATION_CHAIN_SCHEMA)
        self.profile.archive();self.cold()
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        packet=self.packet(nonce=1,height=2)
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        self.profile.sign(self.profile.review(outputs,packet))
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        self.cold();self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
        self.sign(nonce=2,height=3);self.cold()
        self.assertEqual(self.profile._body['schema'],accounts.ARCHIVE_CANCELLATION_CHAIN_SCHEMA)


if __name__=='__main__':unittest.main()
