"""Reuse one untrusted pool observation across protected producer consumers.

The disposable-key/SQLite fixture and core/work verification are real. SDK
registry verification, process readiness, conflict persistence and outbound RPC
are explicit seams; certificate structure and conflict evidence run normally.
No node is started, and these tests make no SDK quorum or network claim.
"""
import base64
from copy import deepcopy
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock,patch

from backend import gg_financial_protocol as protocol,gg_protocol_producer as producer,gg_protocol_runtime as runtime
from backend.gg_dag_checkpoint import certificate_tip,make_conflict_evidence
from backend.gg_financial_pool import PoolBook
from tests import test_protocol_broadcast_guard as guards
from tests.test_financial_general_clients import public_key


class PoolCheckpointTests(unittest.TestCase):
    # Compose only fixture methods; inheriting the test class would duplicate
    # its existing broadcast-guard test suite.
    def bind(self,profile):
        engine=guards.ProtectedBroadcastGuardTests.bind(self,profile);node=engine.node
        node._lock=threading.RLock()
        node.process_ready=lambda:True
        node._tip=certificate_tip(self.packet,self.pin)
        node._packet=deepcopy(self.packet);node._fault=None
        # Persistence belongs to the node profile, not the producer profile.
        # Keep that boundary explicit while testing real conflict structure.
        node.profile=SimpleNamespace(remember_conflict=Mock())
        return engine

    def setUp(self):
        guards.ProtectedBroadcastGuardTests.setUp(self)
        # Replace the composed fixture's structural tip seam with the actual
        # structural helper. SDK verification remains the declared seam.
        self.stack.enter_context(patch.object(producer,'certificate_tip',side_effect=certificate_tip))
        raw=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()[0]
        self.solution=producer.unpack(raw)['work']
        self.core=producer.unpack(self.original)
        document=self.solution['job']
        self.job=protocol.derive_block_job(self.core,self.packet,self.pin,self.key,
            document['worker_key'],document['share_target'],binary=self.engine.node.binary,stamp=None)
        self.fetch=self.stack.enter_context(patch.object(self.engine.node,'selected_proof',
            side_effect=AssertionError('a supplied checkpoint must not fetch a new proof')))

    def selected(self,packet,*args,**kwargs):
        """Declared SDK seam; this result itself is never cached by production."""
        return {'financial_registry_exists':True,
            'financial_registry_value':base64.b64encode(producer.pack(self.initial_record)).decode()}

    def protected(self):
        return (deepcopy(self.profile._meta),
            list(self.profile._db.execute('SELECT * FROM protocol_cores')),
            list(self.profile._db.execute('SELECT * FROM protocol_work')))

    def assert_unsent_unchanged(self,before):
        self.assertEqual(self.protected(),before)
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'UNSENT')
        self.assertEqual(self.calls,[]);self.fetch.assert_not_called()

    def consume(self,name,packet,check=lambda:None):
        if name=='attach':
            return self.engine.attach_work(self.identifier,self.solution,expected_job=self.job,packet=packet,check=check)
        if name=='submit':return self.engine.submit_pending(self.key,packet=packet,check=check)
        if name=='reconcile':return self.engine.reconcile(self.key,packet=packet,check=check)
        raise AssertionError(name)

    def test_each_consumer_independently_sdk_rejects_before_any_mutation_or_fetch(self):
        before=self.protected()
        for consumer in ('reconcile','attach','submit'):
            with self.subTest(consumer=consumer),patch.object(protocol,'verify_selected',
                    side_effect=ValueError('PUBLIC_SDK_REJECTED')) as sdk:
                with self.assertRaisesRegex(ValueError,'^PUBLIC_SDK_REJECTED$'):
                    self.consume(consumer,self.packet)
                sdk.assert_called_once()
                self.assertEqual(sdk.call_args.kwargs['registry'],{'namespace':'producers','key':self.key})
            self.assert_unsent_unchanged(before)

    def test_supplied_packet_is_deepcopied_before_the_sdk_can_observe_caller_mutation(self):
        supplied=deepcopy(self.packet);expected=deepcopy(supplied);seen=[];before=self.protected()
        def mutate_caller(packet,*args,**kwargs):
            seen.append(deepcopy(packet))
            supplied['state']['protocol']['work_target']='e'*64
            supplied['signed_header']['commit']['block_id']['hash']='d'*64
            return self.selected(packet,*args,**kwargs)
        with patch.object(protocol,'verify_selected',side_effect=mutate_caller):
            packet,record=self.engine._proof(self.key,packet=supplied)
        self.assertEqual(seen,[expected]);self.assertEqual(packet,expected)
        self.assertIsNot(packet,supplied);self.assertNotEqual(supplied,expected)
        self.assertEqual(record,self.initial_record);self.assert_unsent_unchanged(before)

    def test_older_newer_and_unknown_known_tip_reject_without_a_claim_or_post(self):
        before=self.protected();height,digest=certificate_tip(self.packet,self.pin)
        for known in ((height+1,digest),(height-1,digest),None):
            self.engine.node._tip=known
            for consumer in ('attach','submit'):
                with self.subTest(known=known,consumer=consumer),patch.object(protocol,'verify_selected',
                        side_effect=self.selected) as sdk:
                    with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_PROOF_SNAPSHOT_CHANGED$'):
                        self.consume(consumer,self.packet)
                    sdk.assert_called_once()
                self.assertIsNone(self.engine.node._fault);self.assert_unsent_unchanged(before)

    def test_same_height_conflict_records_real_evidence_and_latches_before_post(self):
        conflicting=deepcopy(self.packet)
        conflicting['signed_header']['commit']['block_id']['hash']='e'*64
        before=self.protected();node=self.engine.node
        expected=make_conflict_evidence(node._packet,conflicting,self.pin)
        with patch.object(protocol,'verify_selected',side_effect=self.selected):
            with self.assertRaisesRegex(ValueError,'^GG_CONSENSUS_CONFLICTING_CERTIFICATE$'):
                self.engine.submit_pending(self.key,packet=conflicting)
            node.profile.remember_conflict.assert_called_once_with(expected)
            self.assertEqual(node._fault,'GG_CONSENSUS_CONFLICTING_CERTIFICATE')
            with self.assertRaisesRegex(ValueError,'^GG_CONSENSUS_CONFLICTING_CERTIFICATE$'):
                self.engine.submit_pending(self.key,packet=self.packet)
        node.profile.remember_conflict.assert_called_once_with(expected)
        self.assert_unsent_unchanged(before)

    def test_node_stopping_during_sdk_verification_cannot_mutate_or_claim(self):
        before=self.protected();node=self.engine.node
        for consumer in ('attach','submit'):
            node.process_ready=lambda:True
            def stop_after_sdk(packet,*args,**kwargs):
                node.process_ready=lambda:False
                return self.selected(packet,*args,**kwargs)
            with self.subTest(consumer=consumer),patch.object(protocol,'verify_selected',
                    side_effect=stop_after_sdk) as sdk,patch.object(self.engine,'_save',wraps=self.engine._save) as save:
                with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_NODE_RECOVERING$'):
                    self.consume(consumer,self.packet)
                sdk.assert_called_once();save.assert_not_called()
            self.assert_unsent_unchanged(before)

    def test_request_cancellation_before_or_during_sdk_cannot_mutate_or_claim(self):
        before=self.protected()
        for consumer in ('attach','submit'):
            for stage in ('before','during'):
                active=[stage!='before']
                def check():
                    if not active[0]:raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                def cancel_after_sdk(packet,*args,**kwargs):
                    active[0]=False
                    return self.selected(packet,*args,**kwargs)
                with self.subTest(consumer=consumer,stage=stage),patch.object(protocol,'verify_selected',
                        side_effect=cancel_after_sdk) as sdk,patch.object(self.engine,'_save',wraps=self.engine._save) as save:
                    with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_TARGET_STOPPED$'):
                        self.consume(consumer,self.packet,check=check)
                    self.assertEqual(sdk.call_count,0 if stage=='before' else 1);save.assert_not_called()
                self.assert_unsent_unchanged(before)

    def test_fresh_snapshot_is_reverified_per_consumer_and_posts_original_exactly_once(self):
        packet=deepcopy(self.packet)
        with patch.object(protocol,'verify_selected',side_effect=self.selected) as sdk:
            attached=self.consume('attach',packet);after_attach=sdk.call_count
            self.assertEqual(attached['state'],'DURABLE_NETWORK_WORK');self.assertGreater(after_attach,0)
            result=self.consume('submit',packet)
            self.assertGreater(sdk.call_count,after_attach)
            self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(result['blocks'],1)
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED$'):
                self.consume('submit',packet)
        self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0][0],'broadcast_tx_sync')
        batch=producer.unpack(self.calls[0][1]);self.assertEqual(len(batch['blocks']),1)
        submitted=producer.unpack(base64.b64decode(batch['blocks'][0],validate=True))
        self.assertEqual(producer.pack({name:submitted[name] for name in ('body','signature')}),self.original)
        self.assertEqual(submitted['work'],self.solution)
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'ATTEMPTED')
        self.assertEqual(packet,self.packet);self.fetch.assert_not_called()

    def test_pool_callback_reserves_owner_and_node_through_sdk_attach_and_submit(self):
        node=self.engine.node;owner=self.profile;tip=node._tip;seen=[];probed=set()
        book=PoolBook.create(self.budget.path/'pool',owner.signers()[0],self.pin,
            public_key(303).pubkey().hex(),public_key(303).pubkey().hex(),1000)
        self.addCleanup(book.close)
        assignment=book.register_job(self.job,public_key(401).pubkey().hex())['body']['assignment']
        controller=runtime.ProtocolRuntime();controller.owner=owner
        controller.node=node;controller.producer=self.engine
        def reserved(stage):
            seen.append(stage)
            self.assertTrue(controller._control._is_owned())
            self.assertTrue(owner._lock._is_owned());self.assertTrue(node._lock._is_owned())
            self.assertEqual(node._tip,tip);self.assertEqual(node._packet,self.packet)
            if stage in probed:return
            # A read-only contender uses only nonblocking primitive operations:
            # an observer obeying either real lock cannot advance this view.
            acquired=[]
            def contender():
                for lock in (owner._lock,node._lock):
                    held=lock.acquire(blocking=False);acquired.append(held)
                    if held:lock.release()
            thread=threading.Thread(target=contender)
            thread.start();thread.join(3)
            self.assertFalse(thread.is_alive());self.assertEqual(acquired,[False,False]);probed.add(stage)
        def selected(packet,*args,**kwargs):
            reserved('sdk');return self.selected(packet,*args,**kwargs)
        def observed(*args,**kwargs):
            reserved('observe');return deepcopy(self.packet)
        real_attach=self.engine.attach_work;real_submit=self.engine.submit_pending
        def attach(*args,**kwargs):
            reserved('attach');return real_attach(*args,**kwargs)
        def submit(*args,**kwargs):
            reserved('submit');return real_submit(*args,**kwargs)
        held=threading.Event();release=threading.Event();freed=threading.Event();holder_errors=[]
        def hold_node():
            with node._lock:
                held.set()
                if not release.wait(3):holder_errors.append('node-lock holder timed out')
            freed.set()
        holder=threading.Thread(target=hold_node);holder.start()
        def yield_reservation(seconds):
            self.assertEqual(seconds,.025)
            # The relay retains its outer command lock. The failed reservation
            # must release every other partial lock before waiting for node.
            self.assertTrue(controller._control._is_owned())
            self.assertFalse(controller._drain_lock._is_owned());self.assertFalse(owner._lock._is_owned())
            release.set();self.assertTrue(freed.wait(3));return False
        session=object();controller._relay_session=session
        try:
            self.assertTrue(held.wait(3))
            with controller._relay_command_lock(node,session),\
                    patch.object(controller._cancel,'wait',side_effect=yield_reservation) as waited,\
                    patch.object(node,'selected_proof',side_effect=observed) as fetch,\
                    patch.object(protocol,'verify_selected',side_effect=selected),\
                    patch.object(self.engine,'attach_work',side_effect=attach),\
                    patch.object(self.engine,'submit_pending',side_effect=submit):
                result=controller._pool_accept_share(book,{'assignment':assignment,'solution':self.solution},check=lambda:None)
            waited.assert_called_once_with(.025)
        finally:
            release.set();holder.join(3)
        self.assertFalse(holder.is_alive());self.assertEqual(holder_errors,[])
        fetch.assert_called_once_with('registry',{'namespace':'producers','key':self.key})
        self.assertTrue({'observe','sdk','attach','submit'}.issubset(seen))
        self.assertEqual(result['creator_work']['state'],'DURABLE_NETWORK_WORK')
        self.assertEqual(result['submission']['state'],'MEMPOOL_ACCEPTED');self.assertEqual(len(self.calls),1)
        self.assertEqual(len(list(book._rows('SHARE',self.solution['job']['epoch']))),1)
        self.assertIsNone(book._get('INCOME','1'))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertFalse(owner._lock._is_owned());self.assertFalse(node._lock._is_owned())

    def test_old_header_and_epoch_margin_still_wait_without_consuming_original(self):
        before=self.protected();now=int(self.packet['state']['protocol']['time_ns'])
        for elapsed,reason in ((6_000_000_000,'CERTIFICATE_TOO_OLD'),(2_500_000_000,'EPOCH_HEADROOM')):
            with self.subTest(reason=reason),patch.object(producer.time,'time_ns',return_value=now+elapsed):
                result=self.engine.submit_pending(self.key,packet=self.packet)
                self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
                self.assertEqual(result['reason'],reason)
            self.assert_unsent_unchanged(before)


if __name__=='__main__':unittest.main()
