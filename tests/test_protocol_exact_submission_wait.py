"""One explicit exact-original command over real disposable protected journals.

Account/core/work signatures, SQLite guards, drain adoption and producer mining
and submission run normally. The shared broadcast fixture supplies documented
SDK/certificate and RPC policy seams, never a native node or network. Its eager
setup mining is suppressed so each case starts with a real UNSENT unmined core.
Clock/event seams advance synchronously: no sleeps, actors or background miner.
"""
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_financial_account as accounts,gg_financial_dag as financial
from backend import gg_financial_wire as wire,gg_protocol_producer as producer
from backend import gg_protocol_inbox as inbox
from backend import gg_protocol_runtime as runtime
from tests import test_protocol_broadcast_guard as broadcast_fixture
from tests import test_protocol_work_renewal as renewal_fixture
from tests.test_financial_account import account_policy,policy_packet
from tests.test_financial_general_clients import public_key


class ExactSubmissionWaitTests(unittest.TestCase):
    def setUp(self):self.prepare()

    def prepare(self):
        # The reused fixture owns a TemporaryDirectory and ArtifactBudget;
        # doCleanups closes profiles, performs its final budget check and
        # removes only that owned scratch tree, including on test failure.
        self.fixture=broadcast_fixture.ProtectedBroadcastGuardTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.bind=self.bind_fixture
        ordinary_produce=producer.ProtocolProducer.produce
        def with_exact_payments(engine,key,payments,**options):
            self.assertEqual(payments,[])
            values=wire.decode_payment_document(self.raw,self.fixture.pin)
            return ordinary_produce(engine,key,values,**options)
        with patch.object(producer.ProtocolProducer,'produce',new=with_exact_payments), \
                patch.object(producer.ProtocolProducer,'mine',return_value={'state':'DURABLE_NETWORK_WORK'}):
            self.fixture.setUp()
        self.engine=self.fixture.engine;self.node=self.engine.node;self.owner=self.fixture.profile
        self.key=self.fixture.key;self.identifier=self.fixture.identifier
        self.runtime=runtime.ProtocolRuntime();self.runtime.owner=self.owner
        self.runtime.node=self.node;self.runtime.producer=self.engine
        self.runtime.accounts={'ExactOwner':self.account}
        self.args={'profile':'ExactOwner','producer_slot':0,'batch_number':'1','transactions_per_block':5000}
        self.clock=100.;self.waits=[];self.on_wait=lambda:None
        clock=SimpleNamespace(monotonic=lambda:self.clock)
        self.fixture.stack.enter_context(patch.object(runtime,'time',clock))
        self.fixture.stack.enter_context(patch.object(runtime.payments,'time',clock))
        self.fixture.stack.enter_context(patch.object(self.node,'_work_head_observation',return_value=None))
        self.fixture.stack.enter_context(patch.object(self.runtime._cancel,'wait',side_effect=self.wait))
        self.fixture.stack.enter_context(patch.object(self.account,'sign',side_effect=AssertionError('original resigned')))
        self.fixture.stack.enter_context(patch.object(self.engine,'produce',side_effect=AssertionError('core reproduced')))
        self.produce_batch=self.fixture.stack.enter_context(patch.object(self.engine,'produce_batch',side_effect=AssertionError('core reproduced')))
        self.fill=self.fixture.stack.enter_context(patch.object(self.runtime,'_fill_drain',wraps=self.runtime._fill_drain))
        self.claim=self.fixture.stack.enter_context(patch.object(self.account,'claim_payment_submission',wraps=self.account.claim_payment_submission))
        self.creator_claim=self.fixture.stack.enter_context(patch.object(self.account,'_commit_creator_payment_claim',
            wraps=self.account._commit_creator_payment_claim))
        self.hash_work=self.fixture.stack.enter_context(patch.object(producer.economy,'mine_work',wraps=producer.economy.mine_work))

    def bind_fixture(self,profile):
        fixture=self.fixture
        fixture.stack.enter_context(patch.object(accounts,'ROOT',fixture.budget.path/'accounts'))
        fixture.stack.enter_context(patch.object(financial,'verify_account',side_effect=account_policy))
        self.account=accounts.AccountProfile.create('ExactOwner',label='Public exact-original wait fixture')
        fixture.profiles.append(self.account);self.account.bind(fixture.pin)
        self.account_packet=policy_packet(fixture.pin,self.account.public_address(),height=10,balance=10**12)
        outputs=[{'recipient':public_key(900).pubkey().hex(),'amount_atomic':'1'}]
        self.raw=self.account.sign(self.account.review(outputs,self.account_packet))
        engine=broadcast_fixture.ProtectedBroadcastGuardTests.bind(fixture,profile)
        node=engine.node;node.role='REPLICA';node._node={'process':object()};node.process_ready=lambda:True
        node.selected_proof=lambda kind,*args,**options:deepcopy(self.account_packet if kind=='account' else fixture.packet)
        node.account_witness=lambda address,*,packet=None:deepcopy(self.account_packet)
        return engine

    def wait(self,seconds):
        self.assertGreater(seconds,0);self.assertLessEqual(seconds,.25)
        # The operation may own the command lane, but no partial protected
        # account/owner/node/drain reservation may span its cancellable wait.
        for lock in (self.account._lock,self.owner._lock,self.node._lock,self.runtime._drain_lock):
            self.assertFalse(lock._is_owned(),'protected reservation retained during exact wait')
        self.waits.append(seconds);self.clock+=seconds;self.on_wait()
        self.fixture.budget.check_budget()
        return self.runtime._cancel.is_set()

    def dispatch(self):return self.runtime.dispatch('protocol.submit_account',self.args)

    def recovery_review(self):
        self.node.settings=None
        with patch.object(runtime.payments,'_fresh',return_value=self.fixture.packet):
            return self.runtime.dispatch('protocol.payment_prepare',{'profile':self.account.name,'recover_retained':True})

    def test_ordinary_send_exposes_pending_original_before_producer_contention(self):
        payment={'profile':self.account.name,'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}
        before=self.account._record_hash
        with patch.object(runtime.payments,'_fresh',return_value=self.fixture.packet), \
                patch.object(runtime.payments,'_recipient'), \
                patch.object(runtime.payments,'_route',side_effect=ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')) as route:
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED'):
                self.runtime.dispatch('protocol.payment_prepare',payment)
            route.assert_not_called()
            self.assertEqual(self.account._record_hash,before)
            self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),height=11,nonce=1,balance=10**12)
            with self.assertRaisesRegex(ValueError,'GG_PAYMENT_LOCAL_PRODUCER_BUSY'):
                self.runtime.dispatch('protocol.payment_prepare',payment)
            route.assert_called_once()
        self.assertEqual(self.account.original('1'),self.raw)
        self.assertEqual(self.fixture.calls,[])

    def test_pending_history_reads_exact_original_without_claiming_or_repeating_it(self):
        args={'profile':self.account.name,'pending_only':True}
        original=wire.decode_payment_document(self.raw,self.fixture.pin)[0]
        identifier=wire.intent_id(accounts.pack(original))
        expected={'nonce':'0','certificate_height':11,'kind':'PAYMENT'}
        for state in ('SIGNED_UNSENT','UNRESOLVED'):
            with self.subTest(state=state):
                before=self.account._record_hash
                result=self.runtime.dispatch('protocol.payment_history',args)
                self.assertEqual(result['blocking_original'],expected)
                self.assertFalse(result['history_is_execution_proof'])
                self.assertEqual(len(result['payments']),1)
                row=result['payments'][0]
                self.assertEqual((row['transaction_id'],row['state']),(identifier,state))
                self.assertFalse(row['payments_executed_asserted'])
                self.assertEqual(self.account._record_hash,before)
                self.assertEqual(self.fixture.calls,[])
                if state=='SIGNED_UNSENT':self.account.claim_payment_submission(self.raw)
        self.account.remember_account(policy_packet(self.fixture.pin,self.account.public_address(),height=11,nonce=1,balance=10**12))
        result=self.runtime.dispatch('protocol.payment_history',args)
        self.assertIsNone(result['blocking_original'])
        self.assertEqual(result['payments'],[])
        self.assertEqual(self.account.original('1'),self.raw)

    def test_history_distinguishes_a_claimed_prefix_from_the_bound_creator_queue(self):
        profile=self.account.name
        pin=self.fixture.pin
        sender=self.account.public_address()
        packet=policy_packet(pin,sender,height=11,nonce=1,balance=10**12)
        outputs=[{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}]*3
        raw=accounts.AccountProfile.sign(self.account,self.account.review(outputs,packet))
        payments=wire.decode_payment_document(raw,pin)
        self.account.claim_creator_payment_prefix(self.key,payments[:1])

        def history(**options):
            result=self.runtime.dispatch('protocol.payment_history',{'profile':profile,**options})
            return [row for row in result['payments'] if row['batch']=='2']

        self.assertEqual(history(pending_only=True)[0]['state'],'UNRESOLVED')
        rows=history()
        self.assertEqual([(row['nonce'],row['state']) for row in rows],
            [('3','SIGNED_QUEUED'),('2','SIGNED_QUEUED'),('1','UNRESOLVED')])
        self.assertTrue(all(not row['signed_original_unsubmitted'] and not row['payments_executed_asserted'] for row in rows))
        nonce_two=rows[1]['transaction_id']
        self.account.remember_account(policy_packet(pin,sender,height=12,nonce=2,balance=10**12))
        before=self.account._record_hash
        pending=history(pending_only=True)[0]
        self.assertEqual((pending['transaction_id'],pending['state']),(nonce_two,'SIGNED_QUEUED'))
        status=self.runtime.dispatch('protocol.payment_status',{'profile':profile,'transaction_id':nonce_two})
        self.assertEqual(status['state'],'SIGNED_QUEUED')
        self.assertFalse(status['signed_original_unsubmitted'])
        self.account.check_creator_payment_prefix(self.key,payments[1:])
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.check_creator_payment_prefix(public_key(902).pubkey().hex(),payments[1:])
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.account.check_payment_submission(raw)
        self.assertEqual(self.account._record_hash,before)
        self.assertEqual(self.fixture.calls,[])

        self.account.remember_account(policy_packet(pin,sender,height=13,nonce=3,balance=10**12))
        rows=history()
        self.assertEqual([(row['nonce'],row['state']) for row in rows],
            [('3','SIGNED_QUEUED'),('2','UNRESOLVED'),('1','UNRESOLVED')])

    def _queued_original(self):
        pin=self.fixture.pin
        sender=self.account.public_address()
        self.fixture.record.update(sequence='1',rank='1',head=self.identifier)
        self.fixture.packet['state']['height']=20
        self.fixture.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        self.assertEqual(self.engine.pending_broadcasts(self.key),())
        packet=policy_packet(pin,sender,height=19,nonce=1,balance=10**12)
        outputs=[{'recipient':public_key(901).pubkey().hex(),'amount_atomic':str(index)} for index in (1,2,3)]
        raw=accounts.AccountProfile.sign(self.account,self.account.review(outputs,packet))
        payments=wire.decode_payment_document(raw,pin)
        self.account.claim_creator_payment_prefix(self.key,payments[:1])
        self.creator_claim.reset_mock()
        self.account_packet=policy_packet(pin,sender,height=20,nonce=2,balance=10**12)
        return raw,payments,{'profile':self.account.name,
            'queued_transaction_id':wire.intent_id(producer.pack(payments[1]))}

    def _manual_receiver_original(self):
        relay_account=accounts.AccountProfile.create('RelaySender',label='Manual receiver fixture')
        self.fixture.profiles.append(relay_account)
        pin=self.fixture.pin
        relay_account.bind(pin)
        proof=policy_packet(pin,relay_account.public_address(),height=20,balance=10**12)
        raw=relay_account.sign(relay_account.review([
            {'recipient':self.account.public_address(),'amount_atomic':'1'}],proof))
        book=self.runtime._inbox=inbox.ProtocolInbox(self.owner,pin)
        self.runtime._relay_policy={'accept_accounts':True,'auto_forward':False,'producer_slot':0}
        entry=book.accept(raw,self.key)
        self.runtime._schedule_inbox()
        self.assertEqual(self.runtime._drains[self.key]['state'],'DURABLE_RECEIVER_ORIGINALS')
        return entry

    def test_exact_queued_payment_uses_one_post_even_if_its_response_is_lost(self):
        raw,payments,args=self._queued_original()
        entry=self._manual_receiver_original()
        receiver_before=deepcopy(entry._body)
        rpc=self.node._rpc
        def response_lost(method,request,*,before_post):
            rpc(method,request,before_post=before_post)
            self.assertEqual(self.engine.pending_broadcasts(self.key),((result['block'],'ATTEMPTED'),))
            self.assertEqual(self.account.payment_submission_status(raw,include_creator_queue=True)['creator_queue'],(3,4))
            raise OSError('fixture lost the response after POST')

        def stage(key,values,*,check):
            return producer.ProtocolProducer.produce(self.engine,key,values,check=check)

        with patch.object(runtime.payments,'_fresh',return_value=self.fixture.packet), \
                patch.object(self.engine,'produce',side_effect=stage) as produce, \
                patch.object(self.node,'_rpc',side_effect=response_lost), \
                patch.object(runtime.payments.threading,'Thread') as thread:
            with self.assertRaisesRegex(ValueError,'^GG_PAYMENT_QUEUED_HEAD_CHANGED$'):
                self.runtime.dispatch('protocol.payment_prepare',{**args,
                    'queued_transaction_id':wire.intent_id(producer.pack(payments[2]))})
            review=self.runtime.dispatch('protocol.payment_prepare',args)
            self.assertEqual((review['transaction_id'],review['nonce'],review['amount_atomic']),
                (args['queued_transaction_id'],'2','2'))
            self.assertTrue(review['signed_original'])
            self.assertFalse(review['payment_authorized'])
            produce.assert_not_called();thread.assert_not_called()
            self.assertEqual(self.fixture.calls,[])
            confirmation={'review_id':review['review_id']}
            result=self.runtime.dispatch('protocol.payment_confirm',confirmation)
            produce.assert_called_once()
            thread.return_value.start.assert_called_once()
            self.assertEqual(result['state'],'SENDING')
            self.assertFalse(result['payments_executed_asserted'])
            self.assertEqual(producer.unpack(self.engine.original(result['block']))['body']['payments'],payments[1:2])
            options=thread.call_args.kwargs
            options['target'](*options['args'],**options['kwargs'])
            thread.return_value.is_alive.return_value=False
            self.assertEqual(len(self.fixture.calls),1)
            with self.assertRaisesRegex(ValueError,'^GG_PAYMENT_REVIEW_REQUIRED$'):
                self.runtime.dispatch('protocol.payment_confirm',confirmation)
            with self.assertRaisesRegex(ValueError,'^GG_PAYMENT_QUEUED_HEAD_CHANGED$'):
                self.runtime.dispatch('protocol.payment_prepare',args)

        self.assertEqual(self.account.original('2'),raw)
        self.assertEqual(self.account.batch_count(),2)
        self.creator_claim.assert_called_once_with(sha256(raw).hexdigest(),self.key,3)
        self.account.sign.assert_not_called()
        self.assertEqual(entry._body,receiver_before)
        self.assertEqual(self.runtime._drains[self.key]['issued'],{})

    def test_durable_receiver_window_blocks_queued_payment_even_after_confirmation(self):
        raw,payments,args=self._queued_original()
        entry=self._manual_receiver_original()
        first=entry._body['first_nonce']
        window={'floor_sequence':'1','first_nonce':first,'count':1,'size':1}
        block=producer.ProtocolProducer.produce(self.engine,self.key,payments[1:2])['block']

        with patch.object(runtime.payments,'_fresh',return_value=self.fixture.packet), \
                patch.object(runtime.payments.threading,'Thread') as thread:
            review=self.runtime.dispatch('protocol.payment_prepare',args)
            entry.remember_window(window)
            self.assertEqual(self.runtime._drains[self.key]['issued'],{})
            with self.assertRaisesRegex(ValueError,'^GG_PAYMENT_LOCAL_PRODUCER_BUSY$'):
                self.runtime.dispatch('protocol.payment_prepare',args)
            self.runtime._drains.pop(self.key)
            with self.assertRaisesRegex(ValueError,'^GG_PAYMENT_LOCAL_PRODUCER_BUSY$'):
                self.runtime.dispatch('protocol.payment_confirm',{'review_id':review['review_id']})
            thread.assert_not_called()

            entry.remember_window(None)
            self.runtime._schedule_inbox()
            review=self.runtime.dispatch('protocol.payment_prepare',args)
            result=self.runtime.dispatch('protocol.payment_confirm',{'review_id':review['review_id']})
            self.assertEqual(result['block'],block)
            entry.remember_window(window)
            selected=thread.call_args.kwargs
            selected['target'](*selected['args'],**selected['kwargs'])
            self.assertEqual(self.runtime._payment_records[args['queued_transaction_id']]['error'],
                'GG_PAYMENT_LOCAL_PRODUCER_BUSY')

        self.assertEqual(self.fixture.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((block,'UNSENT'),))
        self.assertEqual(self.account.payment_submission_status(raw,include_creator_queue=True)['creator_queue'],(2,4))
        self.creator_claim.assert_not_called()
        self.assertEqual(entry._body['window'],window)

    def test_queued_payment_reuses_the_exact_unsent_core_after_wallet_reopen(self):
        raw,payments,args=self._queued_original()
        block=producer.ProtocolProducer.produce(self.engine,self.key,payments[1:2])['block']
        original=self.engine.original(block)
        self.account.close()
        self.account=accounts.AccountProfile.open('ExactOwner')
        self.fixture.profiles.append(self.account)
        self.runtime.accounts['ExactOwner']=self.account

        with patch.object(runtime.payments,'_fresh',return_value=self.fixture.packet), \
                patch.object(runtime.payments.threading,'Thread') as thread:
            review=self.runtime.dispatch('protocol.payment_prepare',args)
            result=self.runtime.dispatch('protocol.payment_confirm',{'review_id':review['review_id']})
            self.assertEqual(result['block'],block)
            # No signing/transport in review or before the one-shot worker runs.
            self.assertEqual(self.account.original('2'),raw)
            self.assertEqual(self.engine.original(block),original)
            self.assertEqual(self.engine.pending_broadcasts(self.key),((block,'UNSENT'),))
            self.assertEqual(self.fixture.calls,[])
            selected=thread.call_args.kwargs
            self.runtime.accounts['ExactOwner']=None
            selected['target'](*selected['args'],**selected['kwargs'])
            self.assertEqual(self.fixture.calls,[])
            self.assertEqual(self.engine.pending_broadcasts(self.key),((block,'UNSENT'),))

    def test_explicit_retained_review_binds_unlinked_attempt_and_submits_once(self):
        self.account.claim_payment_submission(self.raw)
        with self.assertRaisesRegex(ValueError,'ALREADY_ATTEMPTED'):
            self.dispatch()
        review=self.recovery_review()
        self.assertTrue(review['retained_recovery'])
        self.assertTrue(review['previous_delivery_unknown'])
        self.assertEqual(review['payment_count'],1)
        self.assertFalse(review['new_payment_signatures'])
        self.assertEqual(self.fixture.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        args={'review_id':review['review_id']}
        result=self.runtime.dispatch('protocol.payment_confirm',args)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertFalse(result['payments_executed_asserted'])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(len(self.fixture.calls),1)
        entry=next(iter(self.account._body['payment_submissions'].values()))
        self.assertEqual(entry['creator_attempt'],{'key':self.key,'until':'1'})
        self.assertEqual(self.account.original('1'),self.raw)
        self.produce_batch.assert_not_called()
        with self.assertRaisesRegex(ValueError,'PAYMENT_REVIEW_REQUIRED'):
            self.runtime.dispatch('protocol.payment_confirm',args)

    def test_retained_review_rejects_existing_creator_binding_or_unused_original(self):
        with self.assertRaisesRegex(ValueError,'RECOVERY_SOURCE_CHANGED'):
            self.recovery_review()
        self.account.claim_payment_submission(self.raw,creator=self.key)
        with self.assertRaisesRegex(ValueError,'RECOVERY_SOURCE_CHANGED'):
            self.recovery_review()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.fixture.calls,[])

    def test_retained_confirmation_refuses_changed_sender_nonce(self):
        self.account.claim_payment_submission(self.raw)
        review=self.recovery_review()
        self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),height=11,nonce=1,balance=10**12)
        with self.assertRaisesRegex(ValueError,'SUBMISSION_ORIGINAL_MISMATCH'):
            self.runtime.dispatch('protocol.payment_confirm',{'review_id':review['review_id']})
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.fixture.calls,[])

    def window_wait(self):
        return {'ready':False,'reason':'EPOCH_HEADROOM'}

    def test_certified_epoch_wait_avoids_repeated_proofs_and_then_posts_once(self):
        assess=producer.assess_work_window
        boundary=producer.time.time_ns()+1_600_000_000
        observations=[]
        proof_reads=[]
        def paced_window(*args,**kwargs):
            if not observations:
                return {**self.window_wait(),'epoch_end_ns':boundary,'certificate_height':11}
            return assess(*args,**kwargs)
        def next_head(_):
            head=((11,boundary-1),(12,boundary),(13,boundary))[len(observations)]
            observations.append(head)
            proof_reads.append(reconcile.call_count)
            self.assert_unsent()
            return head
        with patch.object(producer,'assess_work_window',side_effect=paced_window), \
                patch.object(runtime.payments,'work_retry_head',side_effect=next_head), \
                patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile:
            result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(self.waits,[.2,.2])
        self.assertEqual(len(observations),3)
        self.assertEqual(proof_reads,[proof_reads[0]]*3)
        self.assertGreater(reconcile.call_count,proof_reads[-1])
        self.assert_exact_claim()
        self.assertEqual(len(self.fixture.calls),1)
        self.assert_preserved()

    def test_epoch_wait_can_wake_when_first_sample_is_already_a_successor(self):
        boundary=producer.time.time_ns()//10**9*10**9
        stamp=datetime.fromtimestamp(boundary//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        earlier=datetime.fromtimestamp(boundary//10**9-1,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        outcome={'reason':'EPOCH_HEADROOM','next_epoch_start_ns':boundary,'wait_after_certificate_height':11}
        info={'catching_up':False,'latest_block_height':'13','latest_block_time':stamp}
        successor={**info,'latest_block_height':'14'}
        for predecessor_time,head_count in ((stamp,1),(earlier,2)):
            with self.subTest(head_count=head_count):
                self.waits.clear()
                commit={'canonical':True,'signed_header':{'header':{'height':'12','time':predecessor_time}}}
                with patch.object(self.node,'_work_head_observation',side_effect=(info,successor)) as head, \
                        patch.object(self.node,'_rpc',return_value=commit) as rpc:
                    runtime.payments._await_work_retry(self.node,outcome,self.runtime._cancel,self.clock+1,
                        self.assert_unsent,poll_seconds=.2)
                self.assertEqual(head.call_count,head_count)
                self.assertEqual(rpc.call_args.args,('commit',{'height':'12'}))
                self.assertLessEqual(rpc.call_args.kwargs['timeout'],.2)
                self.assertEqual(self.waits,[.2]*(head_count-1))
                self.assert_unsent()

    def assert_preserved(self):
        self.assertEqual(self.account.original('1'),self.raw)
        self.assertEqual(self.account.batch_count(),1)
        self.assertEqual(self.engine.original(self.identifier),self.fixture.original)
        self.assertEqual(self.owner._db.execute('SELECT identifier,sequence FROM protocol_cores').fetchall(),[(self.identifier,1)])
        self.produce_batch.assert_not_called();self.fill.assert_called_once()
        self.assertIsNone(self.runtime._mine_thread)

    def assert_unsent(self):
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'UNSENT')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.creator_claim.assert_not_called();self.claim.assert_not_called()
        self.assertEqual(self.fixture.calls,[])

    def assert_exact_claim(self):
        self.creator_claim.assert_called_once_with(sha256(self.raw).hexdigest(),self.key,1)
        self.claim.assert_not_called()

    def test_old_account_attempt_holds_retained_unsent_core_after_reopen(self):
        self.account.claim_payment_submission(self.raw)
        self.account.close()
        self.account=accounts.AccountProfile.open('ExactOwner')
        self.fixture.profiles.append(self.account)
        self.fixture.bind=lambda profile:broadcast_fixture.ProtectedBroadcastGuardTests.bind(self.fixture,profile)
        self.fixture.cold()
        self.engine,self.owner=self.fixture.engine,self.fixture.profile
        self.node=self.engine.node
        self.node.role='REPLICA';self.node._node={'process':object()};self.node.process_ready=lambda:True
        self.node.account_witness=lambda *args,**kwargs:deepcopy(self.account_packet)
        self.runtime=runtime.ProtocolRuntime();self.runtime.owner=self.owner;self.runtime.node=self.node
        self.runtime.producer=self.engine;self.runtime.accounts={'ExactOwner':self.account}
        pending=self.engine.pending_broadcasts(self.key)
        args={name:value for name,value in self.args.items() if name!='batch_number'}
        with patch.object(self.engine,'produce_batch') as stage,patch.object(self.engine,'mine') as mine:
            with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED$'):
                self.runtime.dispatch('protocol.submit_account',args)
            # Cold start can find the retained UNSENT core even with no drain.
            self.runtime._drains.clear()
            with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED$'):
                self.runtime._submit_mined_prefix(self.key,pending,lambda:None)
            stage.assert_not_called();mine.assert_not_called()
        self.assertEqual(self.account.original('1'),self.raw)
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.engine.original(self.identifier),self.fixture.original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.fixture.calls,[])

    def test_ordinary_creator_claims_account_prefix_and_core_before_its_one_rpc(self):
        args={name:value for name,value in self.args.items() if name!='batch_number'}
        self.runtime.dispatch('protocol.submit_account',args)
        self.advance_verified_account_tree()
        rpc=self.node._rpc
        def inspect_claim(method,request,*,before_post):
            self.assert_unsent()
            def claim_and_inspect():
                before_post()
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
                self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'ATTEMPTED')
            return rpc(method,request,before_post=claim_and_inspect)
        check=lambda:None
        with patch.object(self.node,'_rpc',side_effect=inspect_claim), \
                patch.object(self.node,'check_broadcast_ready',return_value=True), \
                patch.object(self.node,'account_witness',wraps=self.node.account_witness) as witness, \
                self.runtime._producer_work_scope(self.node,check):
            result=self.runtime._submit_mined_prefix(self.key,self.engine.pending_broadcasts(self.key),check)
        witness.assert_not_called()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(self.account.snapshot()['certificate_height'],11)
        self.assertEqual(len(self.fixture.calls),1)
        self.assertIsNone(self.runtime._submit_mined_prefix(self.key,self.engine.pending_broadcasts(self.key),lambda:None))
        self.assertEqual(len(self.fixture.calls),1)
        self.claim.assert_not_called();self.assert_preserved()

    def advance_verified_account_tree(self):
        # This fixture already uses a named SDK verification seam. Represent
        # the next verified block with unchanged account membership.
        tree={'hash':'a'*64};root='a'*64
        self.account_packet['state'].update(account_tree=tree,account_root=root)
        self.account.remember_account(self.account_packet)
        self.fixture.packet['state'].update(height=11,account_tree=tree,account_root=root)
        self.fixture.packet['signed_header']['header']['height']='12'
        self.node._packet=deepcopy(self.fixture.packet)
        self.node._tip=(12,'f'*64);self.node._fault=''
        self.node._verified_native_epoch=self.node._node
        self.account_packet['state']['height']=11
        self.account_packet['signed_header']['header']['height']='12'

    def test_paid_creator_claim_is_recoverable_from_the_reopened_signed_wallet(self):
        args={name:value for name,value in self.args.items() if name!='batch_number'}
        self.runtime.dispatch('protocol.submit_account',args)
        self.advance_verified_account_tree()
        drain=self.runtime._drains[self.key]
        self.assertIn(self.identifier,drain['issued'])
        drain.update(scoped_account=self.account,nonce_limit=1,renewable_cores={self.identifier})
        check=lambda:None
        with patch.object(self.node,'check_broadcast_ready',return_value=True), \
                self.runtime._producer_work_scope(self.node,check):
            result=self.runtime._submit_mined_prefix(self.key,self.engine.pending_broadcasts(self.key),check)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.fixture.calls),1)
        self.account.close()
        reopened=accounts.AccountProfile.open('ExactOwner')
        self.fixture.profiles.append(reopened)
        self.runtime.accounts[reopened.name]=reopened
        self.runtime._drains.clear()
        self.assertEqual(reopened._creator_renewal_head(self.key),(self.identifier,0,1))
        self.assertIsNone(reopened._creator_renewal_head('b'*64))
        self.assertEqual(self.runtime._mining_account_source(reopened.name,0),(reopened,'1'))
        self.assertEqual(reopened.original(1),self.raw)

    def review_legacy_creator_claim(self):
        args={name:value for name,value in self.args.items() if name!='batch_number'}
        self.runtime.dispatch('protocol.submit_account',args)
        self.advance_verified_account_tree()
        check=lambda:None
        with self.runtime._producer_work_scope(self.node,check):
            self.runtime._submit_mined_prefix(self.key,self.engine.pending_broadcasts(self.key),check)
        self.assertEqual(len(self.fixture.calls),1)
        self.fixture.calls.clear()
        self.assertIsNone(self.account._creator_renewal_head(self.key))
        renewal_fixture.WorkRenewalTests.advance(self.fixture)
        self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),
            height=self.fixture.packet['state']['height'],balance=10**12)
        before=self.account._record_hash
        review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.assertTrue(review['queue_recovery_available'])
        self.assertEqual(review['queue_account'],self.account.name)
        self.assertEqual(self.account._record_hash,before)
        return {'review_id':review['review_id'],'authorize_queue':True}

    def test_reviewed_legacy_creator_recovery_survives_wallet_reopen_without_post(self):
        args=self.review_legacy_creator_claim()
        with patch.object(producer.economy,'mine_work',side_effect=AssertionError('authorization cannot mine')):
            result=self.runtime.dispatch('protocol.work_renew_confirm',args)
        self.assertEqual(result['state'],'WORK_RENEWAL_QUEUE_AUTHORIZED')
        self.assertEqual(result['broadcast_attempts'],0)
        self.assertFalse(result['payments_executed_asserted'])
        self.assertEqual(self.fixture.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.account.close()
        reopened=accounts.AccountProfile.open('ExactOwner')
        self.fixture.profiles.append(reopened)
        self.runtime.accounts[reopened.name]=reopened
        self.assertEqual(reopened._creator_renewal_head(self.key),(self.identifier,0,1))
        self.assertEqual(reopened.original(1),self.raw)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.runtime.dispatch('protocol.work_renew_confirm',args)

    def test_legacy_recovery_refuses_when_sender_nonce_advanced_after_review(self):
        args=self.review_legacy_creator_claim()
        self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),
            height=self.fixture.packet['state']['height'],nonce=1,balance=10**12)
        before=self.account._record_hash
        with self.assertRaisesRegex(ValueError,'QUEUE_CHANGED'):
            self.runtime.dispatch('protocol.work_renew_confirm',args)
        self.assertEqual(self.account._record_hash,before)
        self.assertIsNone(self.account._creator_renewal_head(self.key))
        self.assertEqual(self.fixture.calls,[])

    def test_creator_claim_reads_current_witness_for_changed_tree_or_node_instance(self):
        self.advance_verified_account_tree()
        check=lambda:None
        same=deepcopy(self.node._packet)
        for changed in ('tree','node'):
            with self.subTest(changed=changed):
                self.node._packet=deepcopy(same)
                self.node._verified_native_epoch=self.node._node
                if changed=='tree':self.node._packet['state']['account_tree']={'hash':'c'*64}
                else:self.node._verified_native_epoch=object()
                # Observe the fresh-proof boundary without changing the
                # durable witness for the other case in this test.
                with patch.object(self.node,'account_witness',side_effect=ValueError('PUBLIC_CURRENT_WITNESS_REQUIRED')) as witness, \
                        self.runtime._producer_work_scope(self.node,check):
                    with self.assertRaisesRegex(ValueError,'PUBLIC_CURRENT_WITNESS_REQUIRED'):
                        self.runtime._creator_payment_claim(self.key,(self.identifier,),check,reuse_account_tree=True)
                witness.assert_called_once()
                self.assert_unsent()
        self.assertEqual(self.fixture.calls,[])

    def test_staged_core_wait_uses_account_proof_without_reloading_signed_document(self):
        args={name:value for name,value in self.args.items() if name!='batch_number'}
        self.runtime.dispatch('protocol.submit_account',args)
        with patch.object(self.account,'pending',wraps=self.account.pending) as pending, \
                patch.object(self.account,'remember_account',wraps=self.account.remember_account) as remember:
            result=self.runtime._fill_drain(self.key)
        self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
        pending.assert_not_called()
        remember.assert_called_once()
        self.assert_unsent()

    def test_certified_progress_reads_the_next_reviewed_original_once_before_staging(self):
        self.assertEqual(self.dispatch()['state'], 'MEMPOOL_ACCEPTED')
        previous = self.runtime._drains[self.key]
        self.runtime._drains[self.key] = {
            'profile': self.account.name, 'scoped_account': self.account, 'size': 5000,
            'state': previous['state'], 'issued': previous['issued'], 'nonce_limit': 2,
        }
        packet = self.fixture.packet
        packet['state']['height'] = 20
        packet['signed_header']['header']['height'] = '21'
        self.node._tip = (21, 'f'*64)
        self.node._fault = ''
        self.account_packet = policy_packet(self.fixture.pin, self.account.public_address(),
            height=20, nonce=1, balance=10**12-1)
        outputs = [{'recipient': public_key(901).pubkey().hex(), 'amount_atomic': '1'}] * 2
        raw = accounts.AccountProfile.sign(self.account, self.account.review(outputs, self.account_packet))
        self.fixture.record.update(sequence='1', rank='1', head=self.identifier)
        self.engine.reconcile(self.key)

        new_proof = policy_packet(self.fixture.pin, self.account.public_address(),
            height=21, nonce=1, balance=10**12-1)
        drain = self.runtime._drains[self.key]
        issued = drain['issued'].copy()

        class IssuedDuringAccountUpdate(dict):
            def items(issued_map):
                self.account.remember_account(new_proof)
                return super().items()

        drain['issued'] = IssuedDuringAccountUpdate(issued)
        with patch.object(self.account, '_original_for_nonce', wraps=self.account._original_for_nonce) as read:
            self.assertEqual(self.runtime._fill_drain(self.key)['state'], 'WAITING_FOR_ACCOUNT_PROOF')
            read.assert_not_called()
        self.produce_batch.assert_not_called()

        drain['issued'] = issued
        self.account_packet = new_proof
        read_original = self.account._original_for_nonce
        verifications = financial.verify_account.call_count
        with patch.object(self.account, '_original_for_nonce', wraps=read_original) as read, \
                patch.object(self.produce_batch, 'side_effect', lambda *args, **options:
                    producer.ProtocolProducer.produce_batch(self.engine, *args, **options)):
            result = self.runtime._fill_drain(self.key)

        self.assertEqual(result['state'], 'DURABLE_SIGNED_CORE_WINDOW')
        read.assert_called_once_with(1)
        self.assertEqual(financial.verify_account.call_count - verifications, 1)
        core = self.engine.original(result['cores'][0]['block'])
        self.assertEqual(producer.decode_core(core, self.fixture.pin)['body']['payments'],
            wire.decode_payment_document(raw, self.fixture.pin)[:1])
        self.assertEqual(self.account.original('1'), self.raw)
        self.assertEqual(self.account.original('2'), raw)
        self.assertEqual(self.account.payment_submission_status(raw)['state'], 'UNSENT')
        self.assertEqual(len(self.fixture.calls), 1)

    def test_exact_batch_reuses_work_verified_during_submission_attempt(self):
        read_original=self.account.original
        find_original=self.account._original_for_nonce

        def read_before_attempt(read,*args):
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            return read(*args)

        with patch.object(self.engine,'_verified_retained_work',wraps=self.engine._verified_retained_work) as verify, \
                patch.object(self.account,'original',side_effect=lambda *args:read_before_attempt(read_original,*args)), \
                patch.object(self.account,'_original_for_nonce',side_effect=lambda *args:read_before_attempt(find_original,*args)):
            result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        verify.assert_not_called()
        self.assert_exact_claim()
        self.assertEqual(len(self.fixture.calls),1)
        events=self.runtime._producer_events
        self.assertEqual([event['stage'] for event in events], [
            'PREPARING_ORIGINALS','DRAIN_RESULT','PREPARING_WORK','WORK_RESULT',
            'CHECKING_SUBMISSION','SUBMISSION_RESULT'])
        self.assertEqual(events[-1]['state'],'MEMPOOL_ACCEPTED')
        self.assert_preserved()
        self.account.close()
        cold=accounts.AccountProfile.open('ExactOwner')
        try:
            row=cold._body['payment_submissions'][sha256(self.raw).hexdigest()]
            self.assertEqual(row['creator_attempt'],{'key':self.key,'until':'1'})
            self.assertEqual(cold.original('1'),self.raw)
            self.assertEqual(cold.payment_submission_status(self.raw)['state'],'ATTEMPTED')
        finally:cold.close()

    def test_window_wait_then_ready_adopts_cold_core_once_claims_once_and_posts_once(self):
        # No issued drain exists, exactly as after a cold command/resume. A
        # stopped continuous miner must not cancel this separate finite action.
        self.runtime._mine_cancel.set();self.runtime._mine_until=1
        assess=producer.assess_work_window;count=[0]
        def window(*args,**options):
            count[0]+=1
            return self.window_wait() if count[0]==1 else assess(*args,**options)
        with patch.object(producer,'assess_work_window',side_effect=window):result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(self.waits,[.2])
        self.assertEqual(self.hash_work.call_count,1);self.assert_exact_claim()
        self.assertEqual(len(self.fixture.calls),1);self.assertEqual(self.fixture.calls[0][0],'broadcast_tx_sync')
        self.assertEqual(self.runtime._drains[self.key]['issued'],{self.identifier:{'first':0,'last':0}})
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'ATTEMPTED')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assert_preserved()

    def test_exact_claim_rejects_account_head_change_after_producer_commit(self):
        save=self.engine._save

        def save_with_new_account_proof(state,*args):
            save(state,*args)
            if state['broadcast'].get(self.identifier)=='ATTEMPTED':
                self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),height=11,balance=10**12)
                self.account.remember_account(self.account_packet)

        with patch.object(self.engine,'_save',side_effect=save_with_new_account_proof):
            with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH$'):
                self.dispatch()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'UNSENT')
        self.creator_claim.assert_not_called()
        self.assertEqual(self.fixture.calls,[])
        self.assert_preserved()

    def test_distinct_exact_batch_waits_for_certified_prior_core_and_nonce(self):
        self.assertEqual(self.dispatch()['state'],'MEMPOOL_ACCEPTED')
        prior=self.runtime._drains[self.key]
        self.node.certified_state=lambda:deepcopy(self.fixture.packet)
        second={**self.args,'batch_number':'2'}
        with self.assertRaisesRegex(ValueError,'CREATOR_DRAIN_ALREADY_ASSIGNED'):
            self.runtime.dispatch('protocol.submit_account',second)
        self.assertIs(self.runtime._drains[self.key],prior)
        self.assertEqual(len(self.fixture.calls),1)

        packet=self.fixture.packet
        packet['state']['height']=20
        packet['signed_header']['header']['height']='21'
        self.node._tip=(21,'f'*64);self.node._fault=''
        self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),height=20,nonce=1,balance=10**12-1)
        outputs=[{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}]
        second_raw=accounts.AccountProfile.sign(self.account,self.account.review(outputs,self.account_packet))
        read=self.node.selected_proof
        def missing_block(kind,*args,**options):
            if kind=='block':raise ValueError('GG_FINANCIAL_BLOCK_PROOF')
            return read(kind,*args,**options)
        with patch.object(self.node,'selected_proof',side_effect=missing_block):
            with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_BLOCK_PROOF'):
                self.runtime.dispatch('protocol.submit_account',second)
        self.assertIs(self.runtime._drains[self.key],prior)
        self.assertEqual(self.account.payment_submission_status(second_raw)['state'],'UNSENT')
        self.assertEqual(len(self.fixture.calls),1)

        self.fixture.record.update(sequence='1',rank='1',head=self.identifier)
        with patch.object(self.produce_batch,'side_effect',lambda *args,**kwargs:
                producer.ProtocolProducer.produce_batch(self.engine,*args,**kwargs)), \
                patch.object(self.engine.produce,'side_effect',lambda *args,**kwargs:
                    producer.ProtocolProducer.produce(self.engine,*args,**kwargs)):
            self.assertEqual(self.runtime.dispatch('protocol.submit_account',second)['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.fixture.calls),2)
        self.assertEqual(self.account.original('1'),self.raw)
        self.assertEqual(self.account.original('2'),second_raw)
        self.assertEqual(self.account.payment_submission_status(second_raw)['state'],'ATTEMPTED')
        with self.assertRaisesRegex(ValueError,'CREATOR_DRAIN_ALREADY_ASSIGNED'):
            self.dispatch()
        self.assertEqual(len(self.fixture.calls),2)

    def test_cold_drain_retires_certified_predecessor_before_sending_new_batch(self):
        self.assertEqual(self.dispatch()['state'],'MEMPOOL_ACCEPTED')
        self.runtime._drains.clear()
        packet=self.fixture.packet
        packet['state']['height']=20
        packet['signed_header']['header']['height']='21'
        self.node._tip=(21,'f'*64);self.node._fault=''
        self.account_packet=policy_packet(self.fixture.pin,self.account.public_address(),height=20,nonce=1,balance=10**12-1)
        self.fixture.record.update(sequence='1',rank='1',head=self.identifier)
        outputs=[{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}]
        second=accounts.AccountProfile.sign(self.account,self.account.review(outputs,self.account_packet))
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

        with patch.object(self.produce_batch,'side_effect',lambda *args,**kwargs:
                producer.ProtocolProducer.produce_batch(self.engine,*args,**kwargs)), \
                patch.object(self.engine.produce,'side_effect',lambda *args,**kwargs:
                    producer.ProtocolProducer.produce(self.engine,*args,**kwargs)):
            result=self.runtime.dispatch('protocol.submit_account',{**self.args,'batch_number':'2'})
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.fixture.calls),2)
        (new_identifier,state),=self.engine.pending_broadcasts(self.key)
        self.assertNotEqual(new_identifier,self.identifier)
        self.assertEqual(state,'ATTEMPTED')
        self.assertEqual(self.account.original('1'),self.raw)
        self.assertEqual(self.account.payment_submission_status(second)['state'],'ATTEMPTED')

    def test_stale_preclaim_work_refreshes_only_wrapper_and_preserves_exact_core(self):
        submit=self.engine.submit_pending;submits=[]
        def change_certified_context(*args,**options):
            submits.append(True)
            if len(submits)==1:self.fixture.packet['state']['protocol']['work_anchor_root']='c'*64
            return submit(*args,**options)
        with patch.object(self.engine,'submit_pending',side_effect=change_certified_context):result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(len(submits),2)
        self.assertEqual(self.waits,[.2]);self.assertEqual(self.hash_work.call_count,2)
        self.assert_exact_claim();self.assertEqual(len(self.fixture.calls),1)
        self.assert_preserved()

    def test_window_closing_inside_submit_reuses_retained_work_without_duplicate_hashing(self):
        original=self.node.check_broadcast_ready;checks=[];now=producer.time.time_ns.return_value
        def closing_window(**kwargs):
            checks.append(True)
            if len(checks)==2:producer.time.time_ns.return_value=now+4_500_000_000
            return original(**kwargs)
        self.on_wait=lambda:setattr(producer.time.time_ns,'return_value',now)
        with patch.object(self.node,'check_broadcast_ready',side_effect=closing_window):result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(self.waits,[.2])
        self.assertEqual(self.hash_work.call_count,1);self.assert_exact_claim()
        self.assertEqual(len(self.fixture.calls),1);self.assert_preserved()

    def test_delayed_account_proof_crosses_window_before_claim_then_finishes_once(self):
        proof=self.node.account_witness;rpc=self.node._rpc;reads=[]
        now=producer.time.time_ns.return_value
        def delayed_proof(address,*,packet=None):
            # All SDK/proof reads precede both durable guards. The one actual
            # outbound submission below must follow both durable guards.
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'UNSENT')
            value=proof(address,packet=packet)
            reads.append(True)
            # Initial account admission and drain reads are followed by
            # this fresh pre-submit read; its latency closes the window.
            if len(reads)==3:producer.time.time_ns.return_value=now+4_500_000_000
            return value
        def guarded_rpc(method,request,*,before_post):
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'UNSENT')
            def claimed():
                before_post()
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
                self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'ATTEMPTED')
            return rpc(method,request,before_post=claimed)
        self.on_wait=lambda:setattr(producer.time.time_ns,'return_value',now)
        with patch.object(self.node,'account_witness',side_effect=delayed_proof), \
                patch.object(self.node,'_rpc',side_effect=guarded_rpc):result=self.dispatch()
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(len(reads),4)
        self.assertEqual(self.waits,[.2]);self.assertEqual(self.hash_work.call_count,1)
        self.assert_exact_claim();self.assertEqual(len(self.fixture.calls),1)
        self.assert_preserved()

    def test_wait_stops_for_cancel_original_deadline_source_epoch_and_lifetime_changes(self):
        changes=(('cancel',self.runtime,'_cancel',None),('deadline',None,None,None),
            ('node',self.runtime,'node',object()),('owner',self.runtime,'owner',object()),
            ('producer',self.runtime,'producer',object()),('epoch',self.node,'_node',{}),
            ('account_database',self.account,'_db',object()),('account_lease',self.account,'_lease',object()),
            ('owner_lease',self.owner,'_lease',object()),('closed_account',self.account,'_closed',True),
            ('native_profile',self.node,'profile',object()),('node_lease',self.node,'_lease',object()),
            ('anchor',self.node,'anchor',{}),
            ('node_process',None,None,None),('account_source',None,None,None))
        for label,target,attribute,value in changes:
            with self.subTest(change=label),ExitStack() as changes_stack:
                self.runtime._cancel.clear();self.clock=100.;self.waits.clear()
                self.fill.reset_mock()
                def change():
                    if label=='cancel':self.runtime._cancel.set()
                    elif label=='deadline':self.clock=190.
                    elif label=='node_process':changes_stack.enter_context(patch.dict(self.node._node,process=object()))
                    elif label=='account_source':changes_stack.enter_context(patch.dict(self.runtime.accounts,ExactOwner=object()))
                    else:changes_stack.enter_context(patch.object(target,attribute,value,create=True))
                self.on_wait=change
                with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
                    with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_TARGET_STOPPED$'):self.dispatch()
                self.assertEqual(self.waits,[.2]);self.claim.assert_not_called()
            self.assert_unsent()
        self.runtime._cancel.clear();self.assertEqual(self.hash_work.call_count,0);self.assert_preserved()

    def test_original_byte_change_and_external_account_claim_stop_before_work_or_post(self):
        with ExitStack() as changes:
            self.on_wait=lambda:changes.enter_context(patch.object(self.account,'original',return_value=self.raw+b' '))
            with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_DRAIN_ORIGINAL_CHANGED$'):self.dispatch()
        self.assert_unsent();self.fill.reset_mock();self.waits.clear()
        # Simulate another authorized claimant using the actual protected
        # account method, not a status mock or a reversible marker reset.
        self.on_wait=lambda:self.account.claim_payment_submission(self.raw)
        with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
            with self.assertRaisesRegex(ValueError,'^GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED$'):self.dispatch()
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'ATTEMPTED')
        self.claim.assert_called_once_with(self.raw);self.assertEqual(self.fixture.calls,[])
        self.assertEqual(self.hash_work.call_count,0);self.assert_preserved()

    def test_exact_pending_core_or_drain_change_cannot_authorize_a_new_attempt(self):
        with ExitStack() as changes:
            def change_drain():
                current=self.runtime._drains[self.key]
                changes.enter_context(patch.dict(current,issued={'0'*64:{'first':0,'last':0}}))
            self.on_wait=change_drain
            with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_DRAIN_PENDING_CHANGED$'):self.dispatch()
        self.assert_unsent();self.fill.reset_mock();self.waits.clear()
        with ExitStack() as changes:
            def change_range():
                current=self.runtime._drains[self.key]
                changes.enter_context(patch.dict(current,issued={self.identifier:{'first':0,'last':1}}))
            self.on_wait=change_range
            with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_DRAIN_PENDING_CHANGED$'):self.dispatch()
        self.assert_unsent();self.fill.reset_mock();self.waits.clear()
        def consume_core():
            state=deepcopy(self.owner._meta['protocol_producer']);state['broadcast'][self.identifier]='ATTEMPTED'
            self.engine._save(state)
        self.on_wait=consume_core
        with patch.object(producer,'assess_work_window',return_value=self.window_wait()):
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_DRAIN_PENDING_CHANGED$'):self.dispatch()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.account.payment_submission_status(self.raw)['state'],'UNSENT')
        self.claim.assert_not_called();self.assertEqual(self.fixture.calls,[])
        self.assertEqual(self.hash_work.call_count,0);self.assert_preserved()

    def test_submission_dispositions_and_uncertain_transport_are_terminal_without_replay(self):
        for index,outcome in enumerate(('accepted','rejected','previously_seen','unknown')):
            if index:self.fixture.doCleanups();self.prepare()
            with self.subTest(outcome=outcome):
                def rpc(method,request,*,before_post):
                    before_post()
                    self.fixture.calls.append((method,request))
                    if outcome=='unknown':raise OSError('PUBLIC response unavailable')
                    if outcome=='previously_seen':raise producer.BroadcastPreviouslySeen()
                    return {'code':0 if outcome=='accepted' else 1,'log':'GG_PUBLIC_REJECTED'}
                self.node._rpc=rpc
                if outcome=='unknown':
                    with self.assertRaisesRegex(OSError,'PUBLIC response unavailable'):self.dispatch()
                else:
                    expected={'accepted':'MEMPOOL_ACCEPTED','rejected':'MEMPOOL_REJECTED','previously_seen':'BROADCAST_PREVIOUSLY_SEEN'}[outcome]
                    self.assertEqual(self.dispatch()['state'],expected)
                self.assertEqual(self.waits,[]);self.assertEqual(len(self.fixture.calls),1)
                self.assert_exact_claim();self.assert_preserved()
                with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):self.dispatch()
                self.assertEqual(len(self.fixture.calls),1);self.assertEqual(self.hash_work.call_count,1)

    def test_retryable_label_after_a_protected_claim_does_not_replay(self):
        # A future producer regression must not turn even a nominal WAIT into
        # retry authority after it has consumed either once-only guard.
        for index,callback in enumerate((True,False)):
            if index:self.fixture.doCleanups();self.prepare()
            with self.subTest(account_claim=callback):
                def claimed_wait(key,*,before_broadcast,check):
                    check();state=deepcopy(self.owner._meta['protocol_producer'])
                    state['broadcast'][self.identifier]='ATTEMPTED';self.engine._save(state)
                    if callback:before_broadcast()
                    return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','payments_executed_asserted':False}
                with patch.object(self.engine,'submit_pending',side_effect=claimed_wait) as submit:
                    if callback:self.assertEqual(self.dispatch()['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
                    else:
                        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_DRAIN_PENDING_CHANGED$'):self.dispatch()
                submit.assert_called_once();self.assertEqual(self.waits,[])
                if callback:self.assert_exact_claim()
                else:self.creator_claim.assert_not_called()
                self.assertEqual(self.fixture.calls,[])
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
                self.assert_preserved()


if __name__=='__main__':unittest.main()
