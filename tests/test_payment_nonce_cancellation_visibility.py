"""Protected local originals/signatures; explicit SDK proof policy seam.

No actor, network, live profile or native SDK process is started. Disposable
protected accounts, payment signatures, cancellation fee signatures and journal
lookups are real. Only certified account/registry/financial-receipt SDK results
are policy seams; these fixtures do not claim native certificate verification.
"""
from collections import OrderedDict
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import base64
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_financial_account as accounts,gg_financial_dag as financial
from backend import gg_financial_wire as wire,gg_protocol_operations as operations
from backend import gg_protocol_payments as payments,portable_wallet_vault as vault
from backend import terminal_menu
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_financial_account import policy_packet,account_policy
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin


class PaymentNonceCancellationVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='gg-payment-cancel-view-')
        self.addCleanup(self.temporary.cleanup)
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(accounts,'ROOT',self.budget.path/'accounts'))
        self.stack.enter_context(vault.session('PUBLIC disposable cancellation visibility fixture'))
        self.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.account=accounts.AccountProfile.create('CancelVisibility',label='Public disposable account')
        self.addCleanup(self.account.close)
        self.pin=public_protocol_pin(reward_account=self.account.public_address());self.account.bind(self.pin)
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        self.account.sign(self.account.review(outputs,self.account_packet(nonce=0,height=1)))
        self.raw=self.account.sign(self.account.review(outputs,self.account_packet(nonce=1,height=2)))
        self.payment=wire.decode_payment_document(self.raw,self.pin)[0]
        self.cancel_raw=self.account.sign_operation(self.account.review_cancellation(self.account_packet(nonce=1,height=3)))
        self.cancellation=operations.decode_authorization(self.cancel_raw,self.pin)
        fee=self.cancellation['fee']['body']
        self.receipt={'schema':'gg.financial.operation-receipt.v1','kind':'NONCE_CANCELLED',
            'authorization_id':operations.authorization_id(self.cancellation['fee']),
            'sender':fee['sender'],'nonce':fee['nonce'],'operation_root':fee['operation_root'],
            'height':'4','fee_atomic':'1000'}
        self.proof_calls=[];self.registry_receipt=deepcopy(self.receipt);self.sdk_error=None
        self.node=SimpleNamespace(anchor=self.pin,binary=Path('PUBLIC-unused-sdk'),_stamp=None,
            process_ready=lambda:True,certified_state=self.certified_state,selected_proof=self.selected_proof)
        self.record=payments._record(self.account,self.payment,'2',self.raw)
        self.identifier=self.record['transaction_id']
        self.controller=SimpleNamespace(node=self.node,_node=lambda:self.node,accounts={self.account.name:self.account},
            _cancel=threading.Event(),_view_lock=threading.RLock(),_relay_views={},
            _payment_records=OrderedDict([(self.identifier,self.record)]),
            snapshot=lambda:{'node_ready':True,'connection_state':'CONNECTED'},_code=lambda error:str(error))
        self.sdk=self.stack.enter_context(patch.object(operations.protocol,'verify_selected',side_effect=self.sdk_registry))
        from backend import gg_protocol_payment_relay as relay
        self.discovery=Mock(return_value={'state':'NO_RECEIPT_LOCATION'})
        self.ensure=self.stack.enter_context(patch.object(relay,'ensure',return_value=SimpleNamespace(node=SimpleNamespace(_call=self.discovery))))
        # A read-only status may not create payment or operation authorizations.
        self.stack.enter_context(patch.object(self.account,'sign',side_effect=AssertionError('status signed a payment')))
        self.stack.enter_context(patch.object(self.account,'sign_operation',side_effect=AssertionError('status signed an operation')))

    def account_packet(self,nonce=2,height=5):
        return policy_packet(self.pin,self.account.public_address(),nonce=nonce,height=height,balance=10**12)

    def certified_state(self):
        state_ns=str(time.time_ns())
        header_time=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
        return {'state':{'height':5,'protocol':{'time_ns':state_ns}},
                'signed_header':{'header':{'time':header_time}}}

    def selected_proof(self,kind,selector,*,packet=None):
        self.proof_calls.append((kind,deepcopy(selector)))
        if kind=='account':return self.account_packet()
        if kind=='receipt':return {'PUBLIC':'financial receipt SDK policy seam'}
        if kind!='registry':raise AssertionError(kind)
        return {'state':{'height':5},'PUBLIC_selector':deepcopy(selector),'PUBLIC_receipt':deepcopy(self.registry_receipt)}

    def sdk_registry(self,packet,trust,*,registry=None,**options):
        if self.sdk_error:raise ValueError(self.sdk_error)
        self.assertEqual(trust,self.pin)
        fee=self.cancellation['fee']['body']
        self.assertEqual(registry,operations.receipt_selector(fee['sender'],fee['nonce']))
        self.assertEqual(packet['PUBLIC_selector'],registry)
        receipt=packet['PUBLIC_receipt']
        return {'financial_registry_exists':receipt is not None,
            'financial_registry_value':base64.b64encode(pack(receipt)).decode() if receipt is not None else ''}

    def status(self):
        return payments.status(self.controller,{'profile':self.account.name,'transaction_id':self.identifier})

    def use_cancellation(self,raw):
        self.cancel_raw=raw;self.cancellation=operations.decode_authorization(raw,self.pin)
        fee=self.cancellation['fee']['body']
        self.receipt={'schema':'gg.financial.operation-receipt.v1','kind':'NONCE_CANCELLED',
            'authorization_id':operations.authorization_id(self.cancellation['fee']),
            'sender':fee['sender'],'nonce':fee['nonce'],'operation_root':fee['operation_root'],
            'height':'4','fee_atomic':'1000'}
        self.registry_receipt=deepcopy(self.receipt)

    def supersede_cancellation(self,count=1):
        for _ in range(count):
            fee=self.cancellation['fee']['body']
            height=int(self.account._body['certificate']['state']['height'])+1
            review=self.account.review_cancellation(self.account_packet(nonce=int(fee['nonce']),height=height),
                max_fee=str(int(fee['max_fee_atomic'])+1000000))
            # Build the real protected fixture before observation. Calling the
            # class method preserves the instance's no-signing status sentinel.
            self.use_cancellation(accounts.AccountProfile.sign_operation(self.account,review))

    def test_exact_protected_cancel_and_sdk_receipt_are_terminal_without_relay_lookup(self):
        before=self.account.batch_count();changes=self.account._db.total_changes
        with patch.object(self.account._key,'sign_message',side_effect=AssertionError('read-only status signed metadata')):
            result=self.status()
        self.assertEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)
        self.assertEqual(result['receipt']['receipt_scope'],'nonce-cancellation')
        self.assertEqual(result['receipt']['receipt_outcome'],'NONCE_CANCELLED')
        self.assertEqual(result['receipt']['replaces'],self.identifier)
        self.assertEqual(self.proof_calls,[('registry',operations.receipt_selector(self.account.public_address(),'1'))])
        self.sdk.assert_called_once();self.ensure.assert_not_called();self.discovery.assert_not_called()
        self.assertEqual(self.account.batch_count(),before);self.assertEqual(self.account._db.total_changes,changes)
        lines=[];self.assertTrue(terminal_menu._show_payment(result,lines.append))
        self.assertIn('nonce-annullering',lines[0]);self.assertIn('utfördes inte',lines[0])

    def test_status_waits_for_its_exact_local_producer_then_verifies_the_outcome(self):
        worker=Mock()
        worker.is_alive.return_value=True
        self.record.update(state='SENDING',_local_worker=worker)
        result=self.status()
        self.assertEqual(result['state'],'SENDING')
        self.assertIs(result['payments_executed_asserted'],False)
        self.assertNotIn('_local_worker',result)
        self.assertEqual(self.proof_calls,[])
        self.sdk.assert_not_called();self.ensure.assert_not_called()
        worker.is_alive.return_value=False
        self.assertEqual(self.status()['state'],'CANCELLED')
        self.sdk.assert_called_once()

    def test_consumed_nonce_and_receiver_ack_without_operation_receipt_are_insufficient(self):
        self.account.remember_account(self.account_packet())
        self.registry_receipt=None
        self.controller._relay_views[self.account.name]={'state':'DURABLE_RECEIVER_ORIGINALS',
            'document_hash':self.record['document_hash']}
        result=self.status()
        self.assertEqual(result['state'],'RELAY_ACCEPTED');self.assertIs(result['payments_executed_asserted'],False)
        self.assertNotIn('receipt',result)

    def test_manual_status_follows_history_pages_without_relay_or_resubmission(self):
        from backend import gg_dagoblin_explorer as explorer

        self.registry_receipt=None
        args={'profile':self.account.name,'transaction_id':self.identifier,'search_history':True}
        fields=('transaction_id','sender','recipient','amount_atomic')
        row={key:self.record[key] for key in fields}
        row.update(verification='SDK_VERIFIED_RECEIPT',certificate_height=6,
            block_hash='b'*64,index=7,status='APPLIED')
        wrong={**row,'transaction_id':'a'*64}
        with patch.object(explorer,'query',side_effect=[
            {'state':'PARTIAL','next_cursor':'401'}, {'transaction':wrong}, {'transaction':row}
        ]) as lookup:
            pending=payments.status(self.controller,args)
            self.assertEqual(pending['receipt_search'],'PARTIAL')
            self.assertIs(pending['payments_executed_asserted'],False)
            invalid=payments.status(self.controller,args)
            self.assertEqual(invalid['error'],'GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
            self.assertIs(invalid['payments_executed_asserted'],False)
            verified=payments.status(self.controller,args)
        self.assertEqual([call.args[2]['cursor'] for call in lookup.call_args_list],[None,'401','401'])
        self.assertEqual(verified['state'],'APPLIED')
        self.assertEqual(verified['receipt'],{'receipt_outcome':'APPLIED','certificate_height':6})
        self.assertNotIn('receipt_search',verified)
        self.ensure.assert_not_called()
        self.assertEqual(self.account.batch_count(),3)

    def test_owned_status_rechecks_newest_receipt_page_without_starting_light(self):
        from backend import gg_dagoblin_explorer as explorer,gg_protocol_node

        self.registry_receipt=None
        self.record['_history_cursor']='r:41'
        row={key:self.record[key] for key in ('transaction_id','sender','recipient','amount_atomic')}
        row.update(verification='SDK_VERIFIED_RECEIPT',certificate_height=6,
            block_hash='b'*64,index=7,status='APPLIED')
        with (
            patch.object(gg_protocol_node,'OwnedProtocolNode',type(self.node)),
            patch.object(self.account,'payment_submission_status',return_value={'state':'ATTEMPTED'}),
            patch.object(explorer,'query',side_effect=[
                {'state':'PARTIAL','next_cursor':'r:96'},
                {'transaction':row},
            ]) as lookup,
        ):
            pending=self.status()
            self.assertFalse(pending['payments_executed_asserted'])
            self.assertNotIn('receipt',pending)
            self.assertEqual(self.record['_history_cursor'],'r:41')
            applied=self.status()
        self.assertEqual([call.args[2] for call in lookup.call_args_list],
                         [{'transaction_id':self.identifier,'cursor':None}]*2)
        self.assertEqual(applied['state'],'APPLIED')
        self.assertEqual(applied['receipt'],{'receipt_outcome':'APPLIED','certificate_height':6})
        self.assertNotIn('_history_cursor',self.record)
        self.ensure.assert_not_called()
        self.discovery.assert_not_called()
        self.assertEqual(self.account.batch_count(),3)

    def test_closed_wallet_reads_exact_original_and_retained_receipt_without_a_key(self):
        from backend import gg_dagoblin_explorer as explorer

        db=self.account.root/'account.sqlite3'
        scope={'profile':self.account.name,'genesis_hash':self.pin['genesis_hash'],
            'address':self.record['sender']}
        self.account.close()
        before=db.read_bytes()
        self.controller.accounts.clear()
        self.controller.node=None
        self.controller._cancel.set()
        wallet={'chain_id':'dagoblin-testnet:'+self.pin['genesis_hash'],'address':scope['address']}
        wallet['asset_id']=wallet['chain_id']+'/native:GG-TEST'
        evidence={**wallet,'source':'RETAINED','certificate_height':6}
        row={key:self.record[key] for key in ('transaction_id','sender','recipient','amount_atomic')}
        row.update(verification='SDK_VERIFIED_RECEIPT',certificate_height=6,block_hash='b'*64,index=7,status='APPLIED')
        with (
            patch.object(accounts.vault,'crypt',side_effect=AssertionError('read decrypted the wallet')),
            patch.object(explorer,'query',side_effect=[
                {**evidence,'state':'PARTIAL','next_cursor':'r:41'},
                {**evidence,'certificate_height':7,'state':'NOT_FOUND','next_cursor':None},
                {**evidence,'transaction':{**row,'sender':'0x'+'f'*64}},
                {**evidence,'transaction':row},
            ]) as lookup,
        ):
            waiting=payments.history(self.controller,{**scope,'pending_only':True})
            self.assertEqual(waiting['blocking_original']['kind'],'CANCELLATION')
            self.assertFalse(waiting['history_is_execution_proof'])
            self.assertEqual(waiting['payments'][0]['transaction_id'],self.identifier)
            query={**scope,'transaction_id':self.identifier,'search_history':True}
            self.assertEqual(payments.status(self.controller,query)['receipt_search'],'PARTIAL')
            absent=payments.status(self.controller,query)
            self.assertEqual(absent['receipt_search'],'NOT_FOUND')
            self.assertEqual(absent['receipt_search_height'],6)
            self.assertFalse(absent['payments_executed_asserted'])
            invalid=payments.status(self.controller,query)
            self.assertEqual(invalid['error'],'GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
            self.assertFalse(invalid['payments_executed_asserted'])
            applied=payments.status(self.controller,query)
        self.assertEqual(applied['receipt'],{'receipt_outcome':'APPLIED','certificate_height':6,'source':'RETAINED'})
        self.assertEqual([call.args[2]['cursor'] for call in lookup.call_args_list],[None,'r:41',None,None])
        for call in lookup.call_args_list:
            self.assertEqual({key:call.args[2][key] for key in wallet},wallet)
        self.assertEqual(db.read_bytes(),before)
        self.assertFalse(self.controller.accounts)
        self.ensure.assert_not_called()

    def test_exact_sdk_receipt_cannot_cancel_without_own_protected_cancellation(self):
        with patch.object(self.account,'_original_for_nonce',return_value=self.raw):
            result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.sdk.assert_not_called()

    def test_target_original_fields_are_checked_before_any_operation_proof(self):
        for field,value in (('sender','0x'+public_key(901).pubkey().hex()),('nonce','0'),
                ('document_hash','f'*64),('batch','1')):
            with self.subTest(field=field):
                saved=self.record[field];self.record[field]=value;self.sdk.reset_mock();self.proof_calls.clear()
                try:
                    result=self.status()
                    self.assertNotEqual(result['state'],'CANCELLED');self.sdk.assert_not_called()
                    self.assertNotIn('registry',[kind for kind,_ in self.proof_calls])
                finally:self.record[field]=saved

    def test_foreign_genesis_fails_before_operation_proof(self):
        self.record['genesis_hash']='f'*64
        with self.assertRaisesRegex(ValueError,'NETWORK_ALREADY_BOUND'):self.status()
        self.sdk.assert_not_called();self.assertEqual(self.proof_calls,[])

    def test_each_exact_receipt_binding_is_required(self):
        for field,value in (('schema','gg.financial.payment-receipt.v1'),('kind','PRODUCER_REGISTERED'),
                ('authorization_id','f'*64),('sender',public_key(901).pubkey().hex()),
                ('nonce','2'),('operation_root','f'*64)):
            with self.subTest(field=field):
                self.registry_receipt=deepcopy(self.receipt);self.registry_receipt[field]=value
                result=self.status()
                self.assertNotEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)

    def test_sdk_verification_failure_never_asserts_cancellation(self):
        self.sdk_error='PUBLIC_NATIVE_PROOF_INVALID'
        result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)

    def test_certified_cancellation_stays_terminal_when_later_proof_is_unavailable(self):
        self.assertEqual(self.status()['state'],'CANCELLED');self.registry_receipt=None
        self.controller._relay_views[self.account.name]={'state':'TRANSFER_STOPPED_OR_UNRESOLVED',
            'document_hash':self.record['document_hash']}
        self.assertEqual(self.status()['state'],'CANCELLED');self.ensure.assert_not_called()

    def test_ordinary_applied_and_rejected_financial_receipts_keep_existing_semantics(self):
        self.record.update(block='b'*64,index=0);self.registry_receipt=None
        for outcome,state in (('APPLIED','APPLIED'),('INSUFFICIENT_FUNDS','REJECTED')):
            with self.subTest(outcome=outcome):
                self.record['error']='GG_PAYMENT_NETWORK_UNVERIFIED'
                proof={'financial_receipt':{'outcome':outcome},'certificate_height':6}
                with patch.object(financial,'verify_receipt',return_value=proof) as verify, \
                        patch.object(payments,'_fresh',side_effect=AssertionError('receipt used the send freshness gate')):
                    result=self.status()
                self.assertEqual(result['state'],state)
                self.assertNotIn('error',result)
                self.assertEqual(result['payments_executed_asserted'],state=='APPLIED')
                self.assertEqual(result['receipt'],{'receipt_outcome':outcome,'certificate_height':6})
                self.assertEqual(verify.call_args.kwargs['expected_transaction_id'],self.identifier)
                self.assertIn(('receipt',{'block':'b'*64,'index':0,'transaction_id':self.identifier}),self.proof_calls)

    def test_late_receipt_from_replaced_native_epoch_cannot_be_applied(self):
        self.record.update(block='b'*64,index=0);self.registry_receipt=None
        def verified_then_retargeted(*args,**kwargs):
            self.node._node=object()
            return {'financial_receipt':{'outcome':'APPLIED'},'certificate_height':6}
        with patch.object(financial,'verify_receipt',side_effect=verified_then_retargeted), \
                self.assertRaisesRegex(ValueError,'GG_PAYMENT_SOURCE_CHANGED'):
            self.status()
        self.assertNotEqual(self.record['state'],'APPLIED')
        self.assertNotIn('receipt',self.record)

    def test_consecutive_protected_cancellation_chain_uses_only_latest_sdk_receipt(self):
        first=self.cancel_raw;self.supersede_cancellation(2)
        latest=self.cancel_raw;count=self.account.batch_count();changes=self.account._db.total_changes
        with patch.object(self.account._key,'sign_message',side_effect=AssertionError('chain observation signed')):
            result=self.status()
        self.assertEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)
        self.assertEqual(result['receipt']['authorization_id'],operations.authorization_id(self.cancellation['fee']))
        self.assertEqual(result['receipt']['replaces'],self.cancellation['intent']['cancel']['replaces'])
        self.assertNotEqual(result['receipt']['replaces'],self.identifier)
        self.assertEqual(result['receipt']['cancelled_transaction_id'],self.identifier)
        self.assertEqual(result['receipt']['receipt_scope'],'nonce-cancellation')
        self.assertEqual(self.account.original('3'),first);self.assertEqual(self.account.original(str(count)),latest)
        self.assertEqual(self.account._db.total_changes,changes)
        self.sdk.assert_called_once();self.ensure.assert_not_called();self.discovery.assert_not_called()

    def test_predecessor_receipt_cannot_certify_the_latest_cancellation(self):
        earlier_receipt=deepcopy(self.receipt);self.supersede_cancellation()
        self.registry_receipt=earlier_receipt
        result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)

    def test_missing_adjacent_predecessor_cannot_be_replaced_by_an_older_matching_nonce(self):
        self.supersede_cancellation(2)
        previous_position=str(self.account.batch_count()-1)
        older=self.account.original(str(self.account.batch_count()-2));protected_original=self.account.original
        # Explicit corrupt-read seam: all returned authorizations are real
        # signed protected originals, but the immediate predecessor is absent.
        def missing_predecessor(number=None):
            return older if str(number)==previous_position else protected_original(number)
        with patch.object(self.account,'original',side_effect=missing_predecessor):result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.sdk.assert_not_called()

    def test_corrupt_predecessor_signature_fails_before_native_receipt_lookup(self):
        previous=deepcopy(self.cancellation);previous['fee']['signature']='0'*128
        self.supersede_cancellation();previous_position=str(self.account.batch_count()-1)
        corrupted=pack(previous);protected_original=self.account.original
        # Explicit corrupt-read seam; no tampered row is committed to storage.
        def corrupt_predecessor(number=None):
            return corrupted if str(number)==previous_position else protected_original(number)
        with patch.object(self.account,'original',side_effect=corrupt_predecessor):result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.sdk.assert_not_called()

    def test_latest_batch_search_is_bounded_by_protected_journal_count(self):
        self.supersede_cancellation();count=self.account.batch_count();visited=[]
        protected_batches=self.account._all_batches
        def undiscoverable_latest(*,reverse=False,**options):
            if not reverse:
                yield from protected_batches(reverse=reverse,**options)
                return
            for position in range(count,0,-1):
                visited.append(position);yield position,{},self.raw
            raise AssertionError('status exceeded protected journal count')
        with patch.object(self.account,'_all_batches',side_effect=undiscoverable_latest):result=self.status()
        self.assertNotEqual(result['state'],'CANCELLED');self.assertEqual(len(visited),count)
        self.sdk.assert_not_called()

    def test_chain_base_can_bind_an_exact_older_nonadjacent_payment_batch(self):
        other=accounts.AccountProfile.create('OlderCancelBase',label='Public older cancellation base')
        self.addCleanup(other.close);other.bind(self.pin);self.account=other
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'} for _ in range(3)]
        raw=other.sign(other.review(outputs,self.account_packet(nonce=0,height=1)))
        other.sign_operation(other.review_cancellation(self.account_packet(nonce=0,height=2)))
        base=other.sign_operation(other.review_cancellation(self.account_packet(nonce=1,height=3)))
        self.use_cancellation(base)
        target=wire.decode_payment_document(raw,self.pin)[1]
        self.record=payments._record(other,target,'1',raw);self.identifier=self.record['transaction_id']
        self.controller.accounts={other.name:other}
        self.controller._payment_records=OrderedDict([(self.identifier,self.record)])
        # Batch 2 cancels nonce 0; batch 3 directly cancels nonce 1 in batch 1.
        # A new batch 4 may replace batch 3 without requiring batch 1 adjacency.
        self.supersede_cancellation()
        with patch.object(other._key,'sign_message',side_effect=AssertionError('older base observation signed')):
            result=self.status()
        self.assertEqual(result['state'],'CANCELLED');self.assertIs(result['payments_executed_asserted'],False)
        self.assertEqual(result['receipt']['cancelled_transaction_id'],self.identifier)
        self.sdk.assert_called_once();self.ensure.assert_not_called()


if __name__=='__main__':unittest.main()
