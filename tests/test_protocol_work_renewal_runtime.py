"""Shared command routing over disposable real renewal journals; no actors."""
import unittest
import threading
from types import SimpleNamespace
from unittest.mock import Mock,patch
from backend import gg_protocol_runtime as runtime_module,gg_protocol_work_renewal
from backend.gg_native_resources import LiveWorkBudget
from backend.gg_opencl_sha256 import GpuNonceSearch
from backend.gg_financial_account import AccountProfile
from backend.gg_protocol_runtime import ProtocolRuntime
from tests import test_protocol_work_renewal as fixture


class WorkRenewalRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(runtime_module.native_resources, '_gpu_available', False))
        self.fixture=fixture.WorkRenewalTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.runtime=ProtocolRuntime();self.runtime.owner=self.fixture.profile
        self.runtime.node=self.fixture.engine.node;self.runtime.node.process_ready=lambda:True
        self.runtime.producer=self.fixture.engine

    def test_review_confirm_is_one_explicit_post_and_does_not_start_a_miner(self):
        review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.assertEqual(review['state'],'WORK_RENEWAL_REVIEW');self.assertEqual(self.fixture.calls,[])
        result=self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],'attempts':1})
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertFalse(result['payments_executed_asserted'])
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],'attempts':1})
        self.assertEqual(len(self.fixture.calls),1);self.assertIsNone(self.runtime._mine_thread)
        self.fixture.assert_originals_preserved()

    def test_expired_command_deadline_keeps_journaled_transport_outcome(self):
        review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        payload={'review_id':review['review_id'],'attempts':1}
        clock=[runtime_module.time.monotonic()]

        def response_timeout(*args,before_post):
            before_post()
            clock[0]+=16
            raise TimeoutError('PUBLIC broadcast response timeout')

        with patch.object(runtime_module,'time',SimpleNamespace(monotonic=lambda:clock[0])), \
                patch.object(self.runtime.node,'_rpc',side_effect=response_timeout) as transport:
            result=self.runtime.dispatch('protocol.work_renew_confirm',payload)
            self.assertEqual(result['state'],'BROADCAST_OUTCOME_UNKNOWN')
            self.assertEqual(result['broadcast_attempts'],1)
            self.assertTrue(result['renewal_recorded'])
            self.assertFalse(result['payments_executed_asserted'])
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.runtime.dispatch('protocol.work_renew_confirm',payload)
            transport.assert_called_once()
        self.assertEqual(len(self.fixture.rows()),1)
        self.fixture.assert_originals_preserved()

    def test_paid_worker_renews_only_the_original_authorized_in_its_wallet(self):
        engine=self.fixture.engine;key=self.fixture.key;identifier=self.fixture.identifier
        node=self.runtime.node
        self.runtime._mine_until=runtime_module.time.monotonic()+15
        account=Mock(spec=AccountProfile)
        account.name='Wallet';account._lock=threading.RLock();account._nonce.return_value=0
        account._verify_account.return_value=({'financial_account_exists':True},None)
        account._creator_renewal_head.return_value=None
        self.runtime.accounts[account.name]=account
        drain={'profile':account.name,'scoped_account':account,'issued':{},'nonce_limit':1}
        self.runtime._drains[key]=drain

        _,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
        self.assertTrue(finished)
        self.assertEqual(self.fixture.calls,[])

        account._creator_renewal_head.return_value=(identifier,0,1)
        now=gg_protocol_work_renewal.time.time_ns()+3_000_000_000
        with patch.object(gg_protocol_work_renewal.time,'time_ns',return_value=now), \
                patch.object(gg_protocol_work_renewal.time,'sleep',side_effect=AssertionError('worker held a lock while waiting')):
            pending,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
        self.assertFalse(finished)
        self.assertEqual(pending['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertIn(pending['reason'],('EPOCH_HEADROOM','CERTIFICATE_TOO_OLD'))
        self.assertEqual(pending['work_window_phase'],'BEFORE_HASH')
        if pending['reason']=='EPOCH_HEADROOM':
            self.assertGreater(pending['next_epoch_start_ns'],now)
            self.assertGreater(pending['wait_after_certificate_height'],0)
        event=self.runtime._producer_events[-1]
        self.assertEqual((event['reason'],event['work_window_phase']),
                         (pending['reason'],pending['work_window_phase']))
        self.assertEqual(self.fixture.calls,[])
        account._verify_account.assert_not_called()
        self.fixture.advance()

        mine_work=gg_protocol_work_renewal.economy.mine_work
        starts=[]
        def first_range_unsolved(job,worker,start,attempts,**options):
            starts.append(start)
            if len(starts)==1:return None,start+attempts,False
            return mine_work(job,worker,start,attempts,**options)

        with patch.object(runtime_module.payments,'_sender_witness',return_value={}) as witness, \
                patch.object(gg_protocol_work_renewal.economy,'mine_work',side_effect=first_range_unsolved):
            unfinished,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
            self.assertFalse(finished)
            self.assertEqual(unfinished['state'],'WORK_ATTEMPTS_FINISHED')
            self.assertEqual(self.fixture.calls,[])
            self.assertEqual(self.fixture.rows(),[])
            result,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
        self.assertEqual(starts,[0,65536])
        witness.assert_called_once()
        account._verify_account.assert_called_once()
        self.assertFalse(finished)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(engine.pending_broadcasts(key),((identifier,'ATTEMPTED'),))
        self.assertEqual(len(self.fixture.calls),1)
        self.assertEqual(len(self.fixture.rows()),1)
        self.fixture.assert_originals_preserved()

    def test_paid_worker_stops_renewal_if_certified_account_sequence_has_advanced(self):
        key=self.fixture.key;identifier=self.fixture.identifier
        self.runtime._mine_until=runtime_module.time.monotonic()+15
        account=Mock(spec=AccountProfile)
        account.name='Wallet';account._lock=threading.RLock();account._nonce.return_value=1
        account._verify_account.return_value=({'financial_account_exists':True},None)
        account._creator_renewal_head.return_value=(identifier,0,1)
        self.runtime.accounts[account.name]=account
        self.runtime._drains[key]={'profile':account.name,'scoped_account':account,
            'issued':{},'nonce_limit':1}
        with patch.object(runtime_module.payments,'_sender_witness',return_value={}):
            result,_,_,finished=self.runtime._mine_iteration(self.runtime.node,key,False,1,None)
        self.assertTrue(finished)
        self.assertEqual(result['reason'],'GG_PROTOCOL_WORK_RENEWAL_ACCOUNT_SEQUENCE_CHANGED')
        self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])
        self.fixture.assert_originals_preserved()

    def test_paid_worker_waits_for_temporary_submission_credit_and_posts_once_after_refill(self):
        key=self.fixture.key;identifier=self.fixture.identifier
        node=self.runtime.node
        self.runtime._mine_until=runtime_module.time.monotonic()+15
        account=Mock(spec=AccountProfile)
        account.name='Wallet';account._lock=threading.RLock();account._nonce.return_value=0
        account._verify_account.return_value=({'financial_account_exists':True},None)
        account._creator_renewal_head.return_value=(identifier,0,1)
        self.runtime.accounts[account.name]=account
        self.runtime._drains[key]={'profile':account.name,'scoped_account':account,'issued':{},'nonce_limit':1}
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'network':25})
        budget._credit=0
        clock=[budget._updated_at]
        previous_submission={'state':'MEMPOOL_ACCEPTED','blocks':4,'payments_executed_asserted':False}
        self.runtime._mine_last_submission=previous_submission
        with patch.object(runtime_module.native_resources,'time',SimpleNamespace(monotonic=lambda:clock[0])), \
                patch.object(runtime_module.payments,'_sender_witness',return_value={}) as witness, \
                patch.object(gg_protocol_work_renewal.economy,'mine_work',
                             wraps=gg_protocol_work_renewal.economy.mine_work) as mine, \
                patch.object(node,'_rpc',wraps=node._rpc) as transport:
            waiting,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
            self.assertFalse(finished)
            self.assertEqual(waiting['state'],'WAITING_FOR_RESOURCE_BUDGET')
            self.assertEqual(waiting['broadcast_attempts'],0)
            self.assertFalse(waiting['renewal_recorded'])
            self.assertEqual(self.runtime._mine_last_submission,previous_submission)
            self.assertEqual((self.fixture.rows(),self.fixture.calls),([],[]))
            self.assertEqual((budget._credit,budget._updated_at),(0,clock[0]))
            mine.assert_not_called();witness.assert_not_called();transport.assert_not_called()
            self.fixture.assert_originals_preserved()

            clock[0]+=1
            result,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
            self.assertFalse(finished)
            self.assertEqual((result['state'],result['broadcast_attempts']),('MEMPOOL_ACCEPTED',1))
            self.assertEqual(self.runtime._mine_last_submission,{**result,'blocks':1,'SDK_selected':False})
            self.assertTrue(any(event['stage']=='SUBMISSION_RESULT' and event.get('state')=='MEMPOOL_ACCEPTED'
                                for event in self.runtime._producer_events))
            self.assertEqual(len(self.fixture.rows()),1)
            self.assertEqual(len(self.fixture.calls),1)
            self.runtime._mine_iteration(node,key,False,1,None)
            self.assertEqual(len(self.fixture.calls),1)
            mine.assert_called_once();witness.assert_called_once();transport.assert_called_once()
            self.fixture.assert_originals_preserved()

    def test_paid_worker_advances_stale_wallet_head_from_its_reconciled_certificate(self):
        key=self.fixture.key;identifier=self.fixture.identifier
        node=self.runtime.node
        self.runtime._mine_until=runtime_module.time.monotonic()+15
        account=Mock(spec=AccountProfile)
        account.name='Wallet';account._lock=threading.RLock();account._nonce.return_value=0
        account._verify_account.return_value=({'financial_account_exists':True},None)
        account._creator_renewal_head.return_value=('a'*64,0,1)

        def remember(proof,*,verifier):
            self.assertEqual(proof,{'verified':'current account witness'})
            self.assertEqual(verifier,(node.binary,node._stamp))
            self.assertEqual(self.fixture.calls,[])
            account._creator_renewal_head.return_value=(identifier,0,1)

        account.remember_account.side_effect=remember
        self.runtime.accounts[account.name]=account
        self.runtime._drains[key]={'profile':account.name,'scoped_account':account,
            'issued':{},'nonce_limit':1}
        with patch.object(runtime_module.payments,'_sender_witness',return_value={'verified':'current account witness'}) as witness:
            result,_,_,finished=self.runtime._mine_iteration(node,key,False,1,None)
        self.assertFalse(finished)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(witness.call_count,2)
        account.remember_account.assert_called_once()
        self.assertEqual(len(self.fixture.calls),1)
        self.assertEqual(len(self.fixture.rows()),1)
        self.fixture.assert_originals_preserved()

    def test_hybrid_renewal_prepares_the_owned_worker_before_refresh_and_closes_before_post(self):
        review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        node=self.runtime.node;node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'cpu':20,'gpu':20})
        stages=[]
        def start(search):
            self.assertTrue(search.hybrid);self.assertEqual((search.cpu_percent(),search.percent()),(20,20))
            stages.append('worker ready')
        def find_nonce(search,header,start,attempts,target,check):
            check();self.assertTrue(budget.gpu_active);stages.append('nonce search');return start
        def stop(search,*args):
            self.assertTrue(budget.gpu_active);self.assertEqual(self.fixture.rows(),[]);stages.append('worker closed')
        original_proof=self.fixture.engine._proof
        def proof(key):
            stages.append('certificate');return original_proof(key)

        with patch.object(GpuNonceSearch,'__enter__',autospec=True,side_effect=start), \
                patch.object(GpuNonceSearch,'__call__',autospec=True,side_effect=find_nonce), \
                patch.object(GpuNonceSearch,'__exit__',autospec=True,side_effect=stop), \
                patch.object(budget,'reserve_submission_prefix',return_value=(1,None)), \
                patch.object(self.fixture.engine,'_proof',side_effect=proof):
            result=self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],
                'attempts':1,'compute':'CPU_GPU'})
        self.assertEqual(stages,['worker ready','certificate','nonce search','worker closed','certificate'])
        self.assertEqual(result['broadcast_attempts'],1);self.assertEqual(len(self.fixture.calls),1)
        self.assertFalse(budget.gpu_active);self.assertIsNone(self.runtime._gpu_search)
        self.assertIsNone(self.runtime._mine_thread);self.fixture.assert_originals_preserved()

    def test_competing_miner_does_not_consume_the_gpu_renewal_review(self):
        review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.runtime._mine_thread=SimpleNamespace(is_alive=lambda:True)
        with patch.object(GpuNonceSearch,'__enter__') as open_worker:
            with self.assertRaisesRegex(ValueError,'WORK_ALREADY_RUNNING'):
                self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],'compute':'GPU'})
        open_worker.assert_not_called()
        self.assertIn(review['review_id'],self.runtime._work_renew_reviews)
        self.assertEqual(self.fixture.rows(),[]);self.assertEqual(self.fixture.calls,[])

    def test_cancel_and_network_reset_cannot_leave_a_usable_review(self):
        for reset in (False,True):
            review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
            if reset:self.runtime._reset_observation()
            else:self.runtime.dispatch('protocol.work_renew_cancel',{'review_id':review['review_id']})
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],'attempts':1})
        self.assertEqual(self.fixture.calls,[])

    def test_invalid_review_identifiers_fail_closed(self):
        for identifier in (None,[],0,'invalid'):
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':identifier})
        self.assertEqual(self.fixture.calls,[])

    def test_readonly_window_wait_prepares_one_review_without_a_post(self):
        from backend import gg_protocol_work_renewal
        live_work=gg_protocol_work_renewal._live_work
        refreshes=[]
        def refresh(*args,**kwargs):
            refreshes.append(True)
            if len(refreshes)==1:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE')
            return live_work(*args,**kwargs)
        with patch.object(gg_protocol_work_renewal,'_live_work',side_effect=refresh), \
                patch.object(gg_protocol_work_renewal,'_authenticate_original',
                    wraps=gg_protocol_work_renewal._authenticate_original) as authenticate, \
                patch.object(self.runtime._cancel,'wait',return_value=False) as wait:
            value=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.assertEqual(value['state'],'WORK_RENEWAL_REVIEW');wait.assert_called_once_with(.1)
        self.assertEqual(len(refreshes),2);authenticate.assert_called_once()
        self.assertEqual(self.fixture.rows(),[]);self.assertEqual(self.fixture.calls,[])

    def test_cancelling_readonly_window_wait_never_allocates_an_attempt(self):
        from backend import gg_protocol_work_renewal
        def stop(_):self.runtime._cancel.set();return True
        with patch.object(gg_protocol_work_renewal,'_live_work',side_effect=ValueError('GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW')), \
                patch.object(self.runtime._cancel,'wait',side_effect=stop):
            with self.assertRaisesRegex(ValueError,'WORK_RENEWAL_STOPPED'):
                self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.assertEqual(self.runtime._work_renew_reviews,{});self.assertEqual(self.fixture.calls,[])

    def test_readonly_review_does_not_enable_an_inactive_producer(self):
        self.runtime.producer=None
        value=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.assertEqual(value['state'],'WORK_RENEWAL_REVIEW');self.assertIsNone(self.runtime.producer)
        self.runtime.dispatch('protocol.work_renew_cancel',{'review_id':value['review_id']})
        self.assertEqual(self.fixture.calls,[])

    def test_confirm_epoch_wait_uses_outer_deadline_and_stops_on_cancellation(self):
        for cancel in (False,True):
            with self.subTest(cancel=cancel):
                self.runtime._cancel.clear()
                review=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
                started=runtime_module.time.monotonic();clock=[started]
                retries=[]

                def closed_window(*args,**kwargs):
                    retries.append(True)
                    clock[0]=started+14.75
                    boundary=runtime_module.time.time_ns()+4_700_000_000
                    raise gg_protocol_work_renewal._WindowUnavailable('GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW',boundary)

                def wait(seconds):
                    if cancel:self.runtime._cancel.set()
                    else:clock[0]+=seconds
                    return cancel

                with patch.object(runtime_module.time,'monotonic',side_effect=lambda:clock[0]), \
                        patch.object(gg_protocol_work_renewal,'_live_work',side_effect=closed_window), \
                        patch.object(self.runtime._cancel,'wait',side_effect=wait) as wake, \
                        patch.object(gg_protocol_work_renewal.economy,'mine_work') as mine:
                    with self.assertRaisesRegex(ValueError,'WORK_RENEWAL_STOPPED' if cancel else 'WORK_RENEWAL_DEADLINE'):
                        self.runtime.dispatch('protocol.work_renew_confirm',{'review_id':review['review_id'],'attempts':1})
                self.assertEqual(retries,[True]);wake.assert_called_once_with(.25);mine.assert_not_called()
                self.assertEqual(self.runtime._work_renew_reviews,{})
                self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])
                self.fixture.assert_originals_preserved()

    def test_review_and_confirm_reservations_release_owner_and_observe_cancel_epoch_deadline(self):
        node=self.runtime.node;original_lock=node._lock;epoch=node._node
        for command in ('review','confirm'):
            for reason in ('cancel','epoch','deadline'):
                with self.subTest(command=command,reason=reason):
                    self.runtime._cancel.clear();node._node=epoch;node._lock=original_lock
                    args={'producer_slot':0}
                    if command=='confirm':
                        reviewed=self.runtime.dispatch('protocol.work_renew_review',args)
                        args={'review_id':reviewed['review_id'],'attempts':1}
                    lock=threading.RLock();contended=threading.Event();done=threading.Event();errors=[];clock=[100.]
                    class ContendedNodeLock:
                        def acquire(self,blocking=True):
                            value=lock.acquire(blocking)
                            if not value:contended.set()
                            return value
                        def release(self):lock.release()
                    node._lock=ContendedNodeLock();lock.acquire()
                    def run():
                        try:self.runtime.dispatch('protocol.work_renew_'+command,args)
                        except ValueError as error:errors.append(str(error))
                        finally:done.set()
                    with patch.object(runtime_module,'time',SimpleNamespace(monotonic=lambda:clock[0])), \
                            patch.object(gg_protocol_work_renewal,command,side_effect=AssertionError('work before complete lock reservation')) as effect, \
                            patch.object(self.fixture.profile,'descriptor',wraps=self.fixture.profile.descriptor) as descriptor:
                        thread=threading.Thread(target=run,daemon=True);thread.start()
                        try:
                            self.assertTrue(contended.wait(1));descriptor.assert_not_called();effect.assert_not_called()
                            owned=self.fixture.profile._lock.acquire(timeout=.5)
                            self.assertTrue(owned,'renewal retained owner while waiting for observer-owned node')
                            if owned:self.fixture.profile._lock.release()
                            if reason=='cancel':self.runtime._cancel.set()
                            elif reason=='epoch':node._node=object()
                            else:clock[0]=116.
                            self.assertTrue(done.wait(1))
                            expected='DEADLINE' if reason=='deadline' else 'STOPPED'
                            self.assertEqual(errors,['GG_PROTOCOL_WORK_RENEWAL_'+expected])
                            effect.assert_not_called()
                        finally:lock.release();self.runtime._cancel.set();thread.join(1)
                    self.assertFalse(thread.is_alive());node._lock=original_lock;node._node=epoch
                    self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])
                    self.assertEqual(self.runtime._work_renew_reviews,{})
                    self.fixture.assert_originals_preserved()

    def test_outer_command_lane_deadline_precedes_review_confirm_and_cancel_map_mutation(self):
        for command in ('review','confirm','cancel'):
            with self.subTest(command=command):
                self.runtime._cancel.clear();args={'producer_slot':0}
                if command!='review':
                    reviewed=self.runtime.dispatch('protocol.work_renew_review',args)
                    args={'review_id':reviewed['review_id']}
                    if command=='confirm':args['attempts']=1
                before=dict(self.runtime._work_renew_reviews);clock=[100.];started=threading.Event();done=threading.Event();errors=[];reads=[0]
                def now():
                    value=clock[0];reads[0]+=1
                    if reads[0]>=2:started.set()
                    return value
                def run():
                    try:self.runtime.dispatch('protocol.work_renew_'+command,args)
                    except ValueError as error:errors.append(str(error))
                    finally:done.set()
                self.runtime._control.acquire()
                with patch.object(runtime_module,'time',SimpleNamespace(monotonic=now)), \
                        patch.object(self.runtime,'_dispatch',side_effect=AssertionError('expired command entered its effect lane')) as effect:
                    thread=threading.Thread(target=run,daemon=True);thread.start()
                    try:
                        self.assertTrue(started.wait(1));clock[0]=116.
                        self.assertTrue(done.wait(1),'outer command lock hid renewal deadline')
                        effect.assert_not_called();self.assertEqual(errors,['GG_PROTOCOL_WORK_RENEWAL_DEADLINE'])
                        self.assertEqual(self.runtime._work_renew_reviews,before)
                    finally:self.runtime._control.release();thread.join(1)
                self.assertFalse(thread.is_alive())
                for identifier in before:self.runtime.dispatch('protocol.work_renew_cancel',{'review_id':identifier})
                self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])

    def test_control_wait_uses_remaining_budget_inside_readonly_proof_before_publication(self):
        clock=[100.];started=threading.Event();done=threading.Event();errors=[];original=self.fixture.engine._proof;reads=[0]
        def now():
            value=clock[0];reads[0]+=1
            if reads[0]>=2:started.set()
            return value
        def proof(*args,**options):
            value=original(*args,**options);clock[0]=116.;return value
        def run():
            try:self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
            except ValueError as error:errors.append(str(error))
            finally:done.set()
        self.runtime._control.acquire();held=True
        with patch.object(runtime_module,'time',SimpleNamespace(monotonic=now)), \
                patch.object(self.fixture.engine,'_proof',side_effect=proof) as lookup, \
                patch.object(gg_protocol_work_renewal,'_exact_next',wraps=gg_protocol_work_renewal._exact_next) as later_proof:
            thread=threading.Thread(target=run,daemon=True);thread.start()
            try:
                self.assertTrue(started.wait(1));clock[0]=114.
                self.runtime._control.release();held=False
                self.assertTrue(done.wait(1));self.assertEqual(errors,['GG_PROTOCOL_WORK_RENEWAL_DEADLINE'])
                lookup.assert_called_once();later_proof.assert_not_called()
            finally:
                if held:self.runtime._control.release()
                self.runtime._cancel.set();thread.join(1)
        self.assertFalse(thread.is_alive());self.assertEqual(self.runtime._work_renew_reviews,{})
        self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])
        self.fixture.assert_originals_preserved()

    def test_cancel_is_only_opaque_cleanup_even_after_stop_and_rejects_extra_fields_before_lock(self):
        reviewed=self.runtime.dispatch('protocol.work_renew_review',{'producer_slot':0})
        self.runtime._cancel.set()
        self.assertEqual(self.runtime.dispatch('protocol.work_renew_cancel',{'review_id':reviewed['review_id']})['state'],'CANCELLED')
        self.assertEqual(self.runtime._work_renew_reviews,{})
        control=self.runtime._control
        rejected=unittest.mock.Mock(side_effect=AssertionError('invalid cancel reached command lock'))
        self.runtime._control=SimpleNamespace(acquire=rejected)
        try:
            for args in ({},{'review_id':[]},{'review_id':'b'*64},{'review_id':'b'*32,'attempts':1}):
                with self.subTest(args=args),self.assertRaises(ValueError):self.runtime.dispatch('protocol.work_renew_cancel',args)
        finally:self.runtime._control=control
        rejected.assert_not_called();self.assertEqual(self.fixture.calls,[]);self.assertEqual(self.fixture.rows(),[])
