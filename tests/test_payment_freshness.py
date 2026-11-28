"""Admission ages a verified header, not its older state or observer cache.

Structural fixtures mock the owned SDK boundary; they are not certificates.
"""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock,patch
from backend import gg_protocol_payments as payments
from backend import gg_protocol_payment_relay as payment_relay
from backend.gg_protocol_payments import _fresh


class PaymentFreshnessTests(unittest.TestCase):
    def test_relay_worker_uses_the_reviewed_original_batch(self):
        controller=SimpleNamespace(_view_lock=threading.RLock())
        account=SimpleNamespace(name='Payer')
        record={'batch':'7','document_hash':'a'*64,'state':'SENDING'}
        relay=SimpleNamespace(_transfer_account=Mock(),_relay_views={account.name:{
            'state':'DURABLE_RECEIVER_ORIGINALS','document_hash':record['document_hash']}})

        payments._relay_send(controller,relay,account,record)

        relay._transfer_account.assert_called_once_with(account,'7')
        self.assertEqual(record['state'],'RELAY_ACCEPTED')

    def fixture(self):
        core={'state':{'protocol':{'time_ns':'8000000000'}},
              'signed_header':{'header':{'time':'1970-01-01T00:00:10Z'}}}
        node=SimpleNamespace(process_ready=lambda:True,certified_state=Mock(return_value=core))
        controller=SimpleNamespace(node=node,_cancel=SimpleNamespace(is_set=lambda:False),
            snapshot=Mock(return_value={'node_ready':False,'connection_state':'UNOBSERVED'}))
        return controller,node,core

    def test_busy_validator_uses_only_the_reviewed_signed_relay(self):
        from backend.gg_ed25519 import Keypair

        for route_changed in (False,True):
            with self.subTest(route_changed=route_changed):
                controller,node,core=self.fixture()
                node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
                node.node_key='local-node';controller._node=lambda:node;controller._control=threading.RLock()
                controller._view_lock=threading.RLock();controller._transfers={}
                controller.owner=SimpleNamespace(descriptor=lambda:{
                    'public_keys':['owner','local','reserved-relay']})
                controller._drains={};controller._relay_policy={'accept_accounts':True,'producer_slot':1}
                producer=SimpleNamespace(reconcile=Mock(return_value=(core,{
                    'invite':{'body':{'node_key':node.node_key}}})),
                    pending_broadcasts=Mock(return_value=[('retained','ATTEMPTED')]))
                controller.producer=producer
                controller.dispatch=Mock(side_effect=AssertionError('unexpected creator operation'))
                sender,recipient=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2))
                raw=b'exact signed original'
                payment={'body':{'sender':sender,'recipient':recipient,'amount_atomic':'1',
                    'max_fee_atomic':'2','nonce':'0','genesis_hash':'3'*64}}
                summary={'max_total_fee_atomic':'2','first_nonce':'0'}
                account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_body={'batch_head':'head'},
                    public_address=lambda:sender,anchor=lambda:node.anchor,
                    next_batch_reference=lambda:{'number':'1'},
                    review=Mock(return_value=SimpleNamespace(_head='head',summary=lambda:summary)),
                    sign=Mock(return_value=raw))
                controller.accounts={account.name:account}
                relay_node=SimpleNamespace(_node=object(),process_ready=lambda:True,
                    _call=Mock(return_value={'schema':'gg.protocol.payment-capabilities.v1',
                        'accepts_payment_originals':True,'receipt_lookup':True,'payment_admission_ready':True,
                        'payments_executed_asserted':False}))
                binding={'connection_id':'signed-connection','profile':object()}
                relay=SimpleNamespace(node=relay_node,_node=lambda:relay_node,_cancel=threading.Event(),
                    _payment_relay_binding=binding,_transfers={})
                def transfer(profile,batch):
                    relay._relay_views={profile.name:{'state':'DURABLE_RECEIVER_ORIGINALS',
                        'document_hash':payments.hashlib.sha256(raw).hexdigest()}}
                relay._transfer_account=Mock(side_effect=transfer)
                controller._payment_relay_runtime=relay
                with patch.object(payment_relay,'_selection',return_value=({},binding)) as select, \
                        patch.object(payment_relay,'_same_source',return_value=True), \
                        patch.object(payment_relay,'_check_source'), \
                        patch.object(payments,'_fresh',return_value=core),patch.object(payments,'_recipient'), \
                        patch.object(payments,'_sender_witness',return_value=core), \
                        patch.object(payments.wire,'decode_payment_document',return_value=[payment]):
                    draft=payments.prepare(controller,{'profile':account.name,'recipient':'0x'+recipient,'amount_atomic':'1'})
                    # The local producer becomes free after review. It must
                    # not replace the authenticated route of this payment.
                    producer.pending_broadcasts.return_value=[]
                    if route_changed:
                        relay_node._node=object()
                        with self.assertRaisesRegex(ValueError,'GG_PAYMENT_ROUTE_CHANGED'):
                            payments.confirm(controller,{'review_id':draft['review_id']})
                        account.sign.assert_not_called()
                        relay._transfer_account.assert_not_called()
                    else:
                        with controller._control:
                            result=payments.confirm(controller,{'review_id':draft['review_id']})
                            worker=controller._transfers[account.name]
                            worker.join(2)
                            self.assertFalse(worker.is_alive())
                        account.sign.assert_called_once()
                        relay._transfer_account.assert_called_once_with(account,'1')
                        self.assertFalse(result['payments_executed_asserted'])
                        self.assertEqual(controller._payment_records[result['transaction_id']]['state'],'RELAY_ACCEPTED')
                    select.assert_called_once()
                    self.assertEqual(producer.reconcile.call_count,2)
                    controller.dispatch.assert_not_called()

    def test_busy_locally_reviewed_payment_does_not_choose_a_relay(self):
        controller,node,core=self.fixture()
        node.role='VALIDATOR';node.node_key='local-node'
        controller.owner=SimpleNamespace(descriptor=lambda:{'public_keys':['owner','local']})
        controller.producer=SimpleNamespace(
            reconcile=lambda key:(core,{'invite':{'body':{'node_key':node.node_key}}}),
            pending_broadcasts=lambda key:[('retained','ATTEMPTED')])
        controller._relay_policy=None;controller._drains={}
        with patch.object(payment_relay,'ensure',
                side_effect=ValueError('GG_PROTOCOL_PAYMENT_RELAY_CONFIGURATION_REQUIRED')) as ensure:
            with self.assertRaisesRegex(ValueError,'GG_PAYMENT_LOCAL_PRODUCER_BUSY'):
                payments._route(controller,node)
            ensure.assert_called_once()
            ensure.reset_mock()
            with self.assertRaisesRegex(ValueError,'GG_PAYMENT_LOCAL_PRODUCER_BUSY'):
                payments._route(controller,node,reviewed_key='local')
            ensure.assert_not_called()

    def test_stale_display_cannot_override_actual_fresh_certified_contact(self):
        controller,node,core=self.fixture()
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=11000000000):
            self.assertIs(_fresh(controller,node),core)
        node.certified_state.assert_called_once();controller.snapshot.assert_not_called()

    def test_stale_certificate_is_still_denied(self):
        controller,node,core=self.fixture()
        core['state']['protocol']['time_ns']='16000000001'
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=16000000001):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,'NETWORK_UNVERIFIED'):_fresh(controller,node)
        self.assertEqual(node.certified_state.call_count,2)

    def test_fresh_header_keeps_older_state_clock_and_requires_a_header(self):
        controller,node,core=self.fixture()
        core['state']['protocol']['time_ns']='0'
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=11000000000):
            self.assertIs(_fresh(controller,node),core)
            self.assertEqual(core['state']['protocol']['time_ns'],'0')
            for value in ({},{'header':{'time':'not-a-signed-time'}}):
                core['signed_header']=value
                with self.subTest(header=value),self.assertRaisesRegex(ValueError,'NETWORK_UNVERIFIED'):
                    _fresh(controller,node)

    def test_header_far_in_the_future_is_still_denied(self):
        controller,node,_=self.fixture()
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=4000000000):
            with self.assertRaisesRegex(ValueError,'NETWORK_UNVERIFIED'):_fresh(controller,node)

    def test_changed_target_is_denied_before_any_query(self):
        controller,node,_=self.fixture();controller.node=object()
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):_fresh(controller,node)
        node.certified_state.assert_not_called()

    def test_unsigned_review_can_wait_for_a_fresh_signed_header(self):
        controller,node,stale=self.fixture()
        fresh={**stale,'signed_header':{'header':{'time':'1970-01-01T00:00:16Z'}}}
        controller._cancel.wait=Mock(return_value=False)
        elapsed=[0]
        def read_certificate():
            elapsed[0]+=6.5
            return stale if elapsed[0]<18 else fresh
        node.certified_state.side_effect=read_certificate
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=16000000001), \
                patch('backend.gg_protocol_payments.time.monotonic',side_effect=lambda:elapsed[0]):
            self.assertIs(_fresh(controller,node,await_header=True),fresh)
        self.assertEqual(node.certified_state.call_count,3)
        self.assertEqual(controller._cancel.wait.call_count,2)

    def test_wait_budget_cannot_be_extended_by_slow_verified_reads(self):
        controller,node,stale=self.fixture()
        controller._cancel.wait=Mock(return_value=False)
        elapsed=[0]
        def read_certificate():
            elapsed[0]+=8
            return stale
        node.certified_state.side_effect=read_certificate
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=16000000001), \
                patch('backend.gg_protocol_payments.time.monotonic',side_effect=lambda:elapsed[0]):
            with self.assertRaisesRegex(ValueError,'NETWORK_UNVERIFIED'):
                _fresh(controller,node,await_header=True)
        self.assertEqual(node.certified_state.call_count,3)
        self.assertEqual(controller._cancel.wait.call_count,2)

    def test_wait_cannot_follow_a_restarted_native_epoch(self):
        controller,node,_=self.fixture()
        node._node=object()
        def replace_epoch(_):
            node._node=object()
            return False
        controller._cancel.wait=replace_epoch
        with patch('backend.gg_protocol_payments.time.time_ns',return_value=16000000001):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
                _fresh(controller,node,await_header=True)
        node.certified_state.assert_called_once()

    def test_local_payment_keeps_durable_work_while_waiting_for_a_submission_window(self):
        self.assert_wait_reuses_durable_local_payment_work('WAIT_FOR_CERTIFIED_WORK_WINDOW')

    def test_local_payment_keeps_durable_work_while_waiting_for_credits(self):
        self.assert_wait_reuses_durable_local_payment_work('WAITING_FOR_RESOURCE_BUDGET')

    def assert_wait_reuses_durable_local_payment_work(self,wait_state):
        block='b'*64
        node=SimpleNamespace(_check_start=Mock(),_node=object())
        attempts=[]
        cancel=threading.Event()
        @contextmanager
        def reserve(selected,check,*,cancel):
            self.assertIs(selected,node)
            self.assertIs(cancel,controller._cancel)
            check();attempts.append('locked')
            try:yield
            finally:attempts.append('released')
        def mine(*args,**kwargs):
            self.assertEqual(attempts[-1],'locked')
            outcome='MEMPOOL_ACCEPTED' if kwargs['use_retained'] else wait_state
            return {'state':'DURABLE_NETWORK_WORK'},{'state':outcome}
        producer=SimpleNamespace(
            pending_broadcasts=Mock(return_value=((block,'UNSENT'),)),
            mine_and_submit_exact=Mock(side_effect=mine))
        claim=Mock()
        controller=SimpleNamespace(node=node,producer=producer,_cancel=cancel,_producer_work_scope=reserve,
            _creator_payment_claim=Mock(return_value=claim))
        def await_retry(*args,**kwargs):
            self.assertEqual(attempts[-1],'released')
        with patch.object(payments,'_await_work_retry',side_effect=await_retry) as wait:
            payments._regular_send(controller,node,None,{'block':block},'producer')
        wait.assert_called_once()
        self.assertEqual(wait.call_args.args[1]['state'],wait_state)
        if wait_state=='WAITING_FOR_RESOURCE_BUDGET':
            self.assertEqual(wait.call_args.kwargs,{'poll_seconds':.25})
        self.assertEqual(attempts,['locked','released','locked','released'])
        self.assertEqual([call.kwargs['use_retained'] for call in producer.mine_and_submit_exact.call_args_list],[False,True])
        self.assertTrue(all(call.kwargs['claim_creator_payments'] is claim for call in producer.mine_and_submit_exact.call_args_list))

    def test_epoch_retry_waits_for_a_successor_to_the_first_head_after_rollover(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        def status(height,seconds):
            return {'catching_up':False,'latest_block_height':str(height),
                    'latest_block_time':f'1970-01-01T00:00:{seconds:02}Z'}
        node._work_head_observation=Mock(side_effect=[status(21,9),status(22,10),status(22,10),status(23,11)])
        node._work_epoch_predecessor_observed=Mock(return_value=False)
        cancel=SimpleNamespace(wait=Mock(return_value=False))
        outcome={'reason':'EPOCH_HEADROOM','next_epoch_start_ns':10_000_000_000,'wait_after_certificate_height':20}
        payments._await_work_retry(node,outcome,cancel,payments.time.monotonic()+10,Mock())
        self.assertEqual(node._work_head_observation.call_count,4)
        self.assertEqual(cancel.wait.call_count,3)
        self.assertTrue(all(call.args==(0.05,) for call in cancel.wait.call_args_list))
        node._work_head_observation=Mock(return_value=status(23,11))
        outcome.update(reason='CERTIFIED_EPOCH_ADVANCE_PENDING',wait_after_certificate_height=22)
        payments._await_work_retry(node,outcome,cancel,payments.time.monotonic()+10,Mock())
        node._work_head_observation.assert_called_once()

    def test_epoch_retry_rechecks_unavailable_predecessor_at_the_same_head(self):
        from backend.gg_protocol_node import OwnedProtocolNode

        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock()
        node._check_start=Mock()
        node._work_head_observation=Mock(return_value={
            'catching_up':False,'latest_block_height':'22',
            'latest_block_time':'1970-01-01T00:00:11Z'})
        predecessor={'canonical':True,'signed_header':{'header':{
            'height':'21','time':'1970-01-01T00:00:10Z'}}}
        node._rpc=Mock(side_effect=[TimeoutError(),{**predecessor,'canonical':False},predecessor])
        cancel=SimpleNamespace(wait=Mock(return_value=False))
        outcome={'reason':'EPOCH_HEADROOM','next_epoch_start_ns':10_000_000_000,
            'wait_after_certificate_height':20}

        payments._await_work_retry(node,outcome,cancel,payments.time.monotonic()+1,Mock())

        self.assertEqual(node._work_head_observation.call_count,3)
        self.assertEqual([call.args for call in node._rpc.call_args_list],
            [('commit',{'height':'21'})]*3)
        self.assertEqual(cancel.wait.call_count,2)
        node._rpc=Mock(return_value={**predecessor,'signed_header':{'header':{
            'height':'21','time':'1970-01-01T00:00:09Z'}}})
        self.assertIs(node._work_epoch_predecessor_observed(22,10_000_000_000,.05),False)

    def test_verified_post_rollover_state_wakes_without_another_native_head(self):
        from backend.gg_protocol_node import OwnedProtocolNode
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._lock=threading.RLock();node._fault=''
        node._node={'process':object()};node._verified_native_epoch=node._node
        node._tip=(22,'a'*64)
        node._packet={'state':{'height':21,'protocol':{'time_ns':'10000000000'}},
            'signed_header':{'header':{'time':'1970-01-01T00:00:11Z'}}}
        outcome={'reason':'EPOCH_HEADROOM','next_epoch_start_ns':10_000_000_000,'wait_after_certificate_height':20}
        cancel=SimpleNamespace(wait=Mock(return_value=False))
        node._work_head_observation=Mock(side_effect=AssertionError('verified rollover waited for native status'))
        check=Mock()
        payments._await_work_retry(node,outcome,cancel,payments.time.monotonic()+10,check)
        self.assertEqual(check.call_count,2)
        node._work_head_observation.assert_not_called()
        cancel.wait.assert_not_called()

        # A new header can still certify the last state of the old epoch.
        node._packet['state']['protocol']['time_ns']='9999999999'
        self.assertFalse(node._verified_work_epoch_advanced(20,10_000_000_000))
        node._packet['state']['protocol']['time_ns']='10000000000'
        self.assertFalse(node._verified_work_epoch_advanced(22,10_000_000_000))
        node._node={'process':object()}
        self.assertFalse(node._verified_work_epoch_advanced(20,10_000_000_000))

    def test_background_observer_cannot_advance_payer_floor_during_payment_review(self):
        from backend.gg_protocol_node import OwnedProtocolNode

        controller,_,core=self.fixture()
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        node.node_key='local-node'
        node.selected_proof=Mock(return_value=core)
        node.account_witness=Mock(return_value=core)
        key='1'*64;recipient='2'*64
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_body={'batch_head':'head'},
            public_address=lambda:key,anchor=lambda:node.anchor,next_batch_reference=lambda:{'number':'1'})
        controller.node=node;controller.accounts={'Payer':account};controller._transfers={};controller._node=lambda:node
        controller.owner=node.owner=SimpleNamespace(_meta={'protocol_producer':{}},
            descriptor=lambda:{'public_keys':['owner','primary','producer']})
        controller._relay_policy=None;controller._drains={}
        controller.producer=None
        producer=SimpleNamespace(reconcile=Mock(return_value=(core,{'invite':{'body':{'node_key':node.node_key}}})),
            pending_broadcasts=Mock(side_effect=[[('retained','ATTEMPTED')],[],[]]),original=Mock(return_value=b'core'))

        def route_command(command,args):
            if command=='protocol.producer_open':
                self.assertEqual(args,{})
                controller.producer=producer
                return
            self.assertEqual((command,args),('protocol.submit_account',{
                'profile':account.name,'producer_slot':1,'transactions_per_block':1}))
            return {'cores':[{'block':'approved-core'}]}

        controller.dispatch=Mock(side_effect=route_command)
        blocked=[]

        def observer_cannot_advance():
            acquired=account._lock.acquire(blocking=False)
            blocked.append(not acquired)
            if acquired:account._lock.release()

        def fresh(*args,**kwargs):
            observer=threading.Thread(target=observer_cannot_advance)
            observer.start();observer.join()
            return core

        summary={'max_total_fee_atomic':'1','first_nonce':'0'}
        account.review=Mock(return_value=SimpleNamespace(_head='head',summary=lambda:summary))
        account.sign=Mock(return_value=b'signed')
        payment={'body':{'amount_atomic':'10'}}
        core_body={'payments':[payment],'producer_key':'producer'}
        with patch.object(payments,'_fresh',side_effect=fresh),patch.object(payments,'_recipient'), \
                patch('backend.gg_protocol_payment_relay.ensure',side_effect=AssertionError('owned payment went through relay')), \
                patch.object(payments.wire,'decode_payment_document',return_value=[payment]), \
                patch('backend.gg_protocol_producer.decode_core',return_value={'body':core_body}), \
                patch.object(payments,'_record',return_value={}),patch.object(payments,'_hint'), \
                patch.object(payments,'_regular_send') as send, \
                patch.object(payments,'parse_address',return_value=recipient), \
                patch.object(payments,'format_address',side_effect=lambda address:'0x'+address):
            review=payments.prepare(controller,{'profile':account.name,'recipient':'0x'+recipient,'amount_atomic':'10'})
            result=payments.confirm(controller,{'review_id':review['review_id']})
            controller._transfers[account.name].join(2)
            self.assertEqual(result['state'],'SENDING')
            self.assertEqual(result['block'],'approved-core')
            self.assertEqual(send.call_args.args[-1],'producer')

        self.assertEqual(blocked,[True,True])
        self.assertEqual(account.review.call_count,2)
        self.assertEqual([call.args[0] for call in controller.dispatch.call_args_list],['protocol.producer_open','protocol.submit_account'])
        self.assertEqual([call.args[0] for call in producer.reconcile.call_args_list],['primary','producer','producer'])
        self.assertTrue(all(call.kwargs['verifier']==(node.binary,node._stamp) for call in account.review.call_args_list))
        account.sign.assert_called_once()

    def test_payment_file_freezes_review_and_submits_one_exact_signed_batch(self):
        from backend.gg_ed25519 import Keypair
        from backend.gg_protocol_setup import write_public

        controller,node,core=self.fixture()
        node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        sender,first_key,second_key=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2,3))
        first='0x'+first_key;second='0x'+second_key
        outputs=[{'recipient':first,'amount_atomic':'10'},{'recipient':second,'amount_atomic':'15'}]
        summary={'payments':2,'total_atomic':'25','max_total_fee_atomic':'20','first_nonce':'7'}
        review=SimpleNamespace(_head='head',summary=lambda:summary)
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_body={'batch_head':'head'},
            public_address=lambda:sender,anchor=lambda:node.anchor,next_batch_reference=lambda:{'number':'11'},
            review=Mock(return_value=review),sign=Mock(return_value=b'signed'))
        controller.accounts={'Payer':account};controller._transfers={};controller._node=lambda:node
        controller.dispatch=Mock(return_value={'state':'MEMPOOL_ACCEPTED'})
        with TemporaryDirectory() as directory, patch.object(payments,'_fresh',return_value=core), \
                patch.object(payments,'_recipient') as check_recipient, patch.object(payments,'_sender_witness'), \
                patch.object(payments,'_batch_route',return_value='producer'):
            path=str(Path(directory)/'pay.json')
            write_public(path,outputs)
            draft=payments.prepare(controller,{'profile':account.name,'payments_path':path})
            self.assertEqual(draft['payment_count'],2)
            self.assertEqual(draft['recipients'],[{'address':first,'amount_atomic':'10'},{'address':second,'amount_atomic':'15'}])
            account.sign.assert_not_called()
            controller.dispatch.assert_not_called()
            Path(path).write_text('[]',encoding='utf-8')
            result=payments.confirm(controller,{'review_id':draft['review_id']})
            self.assertEqual(result['submission_state'],'MEMPOOL_ACCEPTED')
            self.assertFalse(result['payments_executed_asserted'])
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                payments.confirm(controller,{'review_id':draft['review_id']})
        self.assertEqual([call.args[0] for call in account.review.call_args_list],[outputs,outputs])
        self.assertEqual([call.args[2] for call in check_recipient.call_args_list],[first_key,second_key]*2)
        account.sign.assert_called_once()
        controller.dispatch.assert_called_once_with('protocol.submit_account',{'profile':'Payer','producer_slot':0,
            'transactions_per_block':2,'batch_number':'11'})

    def test_reviewed_payment_file_uses_adaptive_queue_with_active_miner(self):
        from backend.gg_ed25519 import Keypair
        from backend.gg_protocol_node import OwnedProtocolNode
        from backend.gg_protocol_setup import write_public

        controller,_,core=self.fixture()
        node=object.__new__(OwnedProtocolNode)
        node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        node.check_broadcast_ready=Mock()
        node.work_budget=SimpleNamespace(staging_limit=Mock(return_value=1))
        sender,recipient=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2))
        outputs=[{'recipient':'0x'+recipient,'amount_atomic':'10'}]
        summary={'payments':1,'total_atomic':'10','max_total_fee_atomic':'20','first_nonce':'7'}
        review=SimpleNamespace(_head='head',summary=lambda:summary)
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_body={'batch_head':'head'},
            public_address=lambda:sender,anchor=lambda:node.anchor,next_batch_reference=lambda:{'number':'11'},
            review=Mock(return_value=review),sign=Mock(return_value=b'signed'))
        controller.node=node;controller._node=lambda:node;controller.accounts={account.name:account}
        controller._transfers={};controller._mine_thread=SimpleNamespace(is_alive=lambda:True)
        controller._drain_lock=threading.RLock();controller._drains={};controller._retire_completed_drain=Mock()
        controller.owner=SimpleNamespace(descriptor=lambda:{'public_keys':['owner','primary','producer']})
        controller.producer=SimpleNamespace(reconcile=Mock(),pending_broadcasts=Mock(return_value=[]))
        controller.dispatch=Mock(return_value={'state':'DURABLE_SIGNED_CORE_WINDOW'})
        with TemporaryDirectory() as directory, patch.object(payments,'_fresh',return_value=core), \
                patch.object(payments,'_recipient'), patch.object(payments,'_sender_witness'):
            path=str(Path(directory)/'pay.json')
            write_public(path,outputs)
            args={'profile':account.name,'payments_path':path}
            with self.assertRaisesRegex(ValueError,'STOP_MINING_BEFORE_EXACT_SUBMISSION'):
                payments.prepare(controller,args)
            draft=payments.prepare(controller,{**args,'queue_for_mining':True,'producer_slot':1})
            self.assertTrue(draft['queue_for_mining'])
            self.assertEqual(draft['producer_slot'],1)
            controller._drains['producer']={'profile':'Other'}
            with self.assertRaisesRegex(ValueError,'DRAIN_ALREADY_ASSIGNED'):
                payments.confirm(controller,{'review_id':draft['review_id']})
            account.sign.assert_not_called()
            controller._drains['producer']={'profile':account.name}
            draft=payments.prepare(controller,{**args,'queue_for_mining':True,'producer_slot':1})
            Path(path).write_text('[]',encoding='utf-8')
            result=payments.confirm(controller,{'review_id':draft['review_id']})
            self.assertTrue(result['queue_for_mining'])
            self.assertEqual(result['submission_state'],'DURABLE_SIGNED_CORE_WINDOW')
            self.assertFalse(result['payments_executed_asserted'])
        node.work_budget.staging_limit.assert_not_called()
        self.assertEqual(account.review.call_args.args[0],outputs)
        account.sign.assert_called_once()
        self.assertEqual(controller.dispatch.call_args.args,
            ('protocol.submit_account',{'profile':account.name,'producer_slot':1}))

    def test_review_and_sign_payment_file_without_reserving_or_sending_on_a_producer(self):
        from backend.gg_ed25519 import Keypair
        from backend.gg_protocol_setup import write_public

        controller,node,core=self.fixture()
        node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        sender,recipient=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2))
        outputs=[{'recipient':'0x'+recipient,'amount_atomic':'10'}]
        summary={'payments':1,'total_atomic':'10','max_total_fee_atomic':'20','first_nonce':'7'}
        review=SimpleNamespace(_head='head',summary=lambda:summary)
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_body={'batch_head':'head'},
            public_address=lambda:sender,anchor=lambda:node.anchor,next_batch_reference=lambda:{'number':'11'},
            review=Mock(return_value=review),sign=Mock(return_value=b'signed'))
        controller.accounts={account.name:account};controller._node=lambda:node;controller._transfers={}
        controller._mine_thread=SimpleNamespace(is_alive=lambda:True)
        relay_drain={'profile':'ExistingRelay'}
        controller._drains={'producer':relay_drain}
        controller.dispatch=Mock(side_effect=AssertionError('sign-only must not dispatch work'))
        with TemporaryDirectory() as directory, patch.object(payments,'_fresh',return_value=core), \
                patch.object(payments,'_recipient') as verify_recipient, patch.object(payments,'_sender_witness'), \
                patch.object(payments,'_batch_route') as route:
            path=str(Path(directory)/'pay.json')
            write_public(path,outputs)
            args={'profile':account.name,'payments_path':path,'sign_only':True}
            for extra in ({'queue_for_mining':True},{'producer_slot':1},{'batch_number':'11'},{'sign_only':False}):
                with self.assertRaisesRegex(ValueError,'GG_PAYMENT_BATCH_ARGUMENTS'):
                    payments.prepare(controller,{**args,**extra})
            draft=payments.prepare(controller,args)
            self.assertTrue(draft['sign_only'])
            self.assertNotIn('producer_slot',draft)
            self.assertFalse(draft['payment_authorized'])
            account.sign.assert_not_called()
            confirm={'review_id':draft['review_id']}
            Path(path).write_text('[]',encoding='utf-8')
            result=payments.confirm(controller,confirm)
            self.assertTrue(result['sign_only'])
            self.assertEqual(result['submission_state'],'SIGNED_UNSENT')
            self.assertFalse(result['payments_executed_asserted'])
            with self.assertRaisesRegex(ValueError,'GG_PAYMENT_REVIEW_REQUIRED'):
                payments.confirm(controller,confirm)
        self.assertEqual(verify_recipient.call_count,2)
        self.assertEqual(account.review.call_args.args[0],outputs)
        self.assertIsNone(account.review.call_args.kwargs['submission_staging_bytes'])
        account.sign.assert_called_once()
        route.assert_not_called()
        controller.dispatch.assert_not_called()
        self.assertEqual(controller._drains,{'producer':relay_drain})

    def test_explicit_existing_batch_review_resumes_same_original_only_once(self):
        from backend.gg_ed25519 import Keypair

        controller,node,core=self.fixture()
        node.role='VALIDATOR';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        sender,recipient=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2))
        original=[{'body':{'sender':sender,'recipient':recipient,'amount_atomic':'1','max_fee_atomic':'7',
            'nonce':str(nonce)},'signature':'0'*128} for nonce in (7,8)]
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),_account={},public_address=lambda:sender,
            anchor=lambda:node.anchor,original=Mock(return_value=b'exact sealed bytes'),
            remember_account=Mock(),check_payment_submission=Mock(),sign=Mock(),
            payment_submission_status=Mock(return_value={'state':'UNSENT'}))
        controller.accounts={'Payer':account};controller._transfers={};controller._node=lambda:node
        controller.dispatch=Mock(return_value={'state':'MEMPOOL_ACCEPTED'})
        args={'profile':'Payer','batch_number':'11'}
        with patch.object(payments,'_fresh',return_value=core),patch.object(payments,'_recipient'), \
                patch.object(payments,'_sender_witness'),patch.object(payments,'_batch_route',return_value='producer'), \
                patch.object(payments.wire,'decode_payment_document',return_value=original):
            review=payments.prepare(controller,args)
            self.assertTrue(review['signed_original'])
            self.assertEqual(review['max_fee_atomic'],'14')
            controller.dispatch.assert_not_called()
            result=payments.confirm(controller,{'review_id':review['review_id']})
            self.assertEqual(result['submission_state'],'MEMPOOL_ACCEPTED')
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                payments.confirm(controller,{'review_id':review['review_id']})
            account.payment_submission_status.return_value={'state':'ATTEMPTED'}
            with self.assertRaisesRegex(ValueError,'EXISTING_ATTEMPT_READ_ONLY'):
                payments.prepare(controller,args)
        account.sign.assert_not_called()
        controller.dispatch.assert_called_once_with('protocol.submit_account',{'profile':'Payer','producer_slot':0,
            'transactions_per_block':2,'batch_number':'11'})

    def test_light_retained_original_requires_review_and_uses_existing_relay(self):
        from backend.gg_ed25519 import Keypair

        controller,node,core=self.fixture()
        node.role='LIGHT';node._node=object();node.anchor={};node.binary=object();node._stamp=(1,2)
        sender,recipient=(Keypair.from_seed(bytes([seed])*32).pubkey().hex() for seed in (1,2))
        raw=b'exact sealed bytes'
        original=[{'body':{'sender':sender,'recipient':recipient,'amount_atomic':'1','max_fee_atomic':'7','nonce':'7'}}]
        account=SimpleNamespace(name='Payer',_lock=threading.RLock(),public_address=lambda:sender,
            anchor=lambda:node.anchor,original=Mock(return_value=raw),remember_account=Mock(),
            check_payment_submission=Mock(),sign=Mock(side_effect=AssertionError('original is already signed')),
            payment_submission_status=Mock(return_value={'state':'UNSENT'}))
        controller.accounts={account.name:account};controller._transfers={};controller._node=lambda:node
        controller.dispatch=Mock(return_value={'state':'TRANSFER_STARTED'})
        with patch.object(payments,'_fresh',return_value=core),patch.object(payments,'_recipient'), \
                patch.object(payments,'_sender_witness'),patch.object(payments,'_route',return_value=(None,None)) as route, \
                patch.object(payments.wire,'decode_payment_document',return_value=original):
            draft=payments.prepare(controller,{'profile':account.name,'batch_number':'11'})
            self.assertTrue(draft['signed_original'])
            controller.dispatch.assert_not_called()
            result=payments.confirm(controller,{'review_id':draft['review_id']})
            self.assertEqual(result['submission_state'],'TRANSFER_STARTED')
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                payments.confirm(controller,{'review_id':draft['review_id']})
            self.assertEqual(route.call_count,2)
            self.assertEqual(account.check_payment_submission.call_count,2)
        account.sign.assert_not_called()
        controller.dispatch.assert_called_once_with('protocol.submit_account',{
            'profile':account.name,'producer_slot':0,'transactions_per_block':1,'batch_number':'11'})
