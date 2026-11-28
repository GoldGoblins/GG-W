"""Manual work renewal with real disposable journals/signatures and SDK seams.

Outbound calls use mock seams or an isolated loopback socket. Certificate-shaped
fixtures never claim SDK quorum or actual execution.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
import base64
import hashlib
import http.client
import json
import socket
import unittest
from unittest.mock import ANY,Mock,patch

from backend import gg_protocol_work_renewal as renewal,gg_protocol_producer as producer
from backend import gg_financial_wire as wire
from backend.gg_native_resources import LiveWorkBudget
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.gg_protocol_node import OwnedProtocolNode
from tests import test_protocol_broadcast_guard as broadcast_fixture
from tests.test_protocol_integrated_profiles import originals


class WorkRenewalTests(unittest.TestCase):
    def bind(self,profile):
        engine=broadcast_fixture.ProtectedBroadcastGuardTests.bind(self,profile)
        engine.node._node={'PUBLIC':'disposable epoch'}
        return engine

    def cold(self):return broadcast_fixture.ProtectedBroadcastGuardTests.cold(self)

    def setUp(self):
        ordinary_produce=producer.ProtocolProducer.produce
        def with_payment(engine,key,payments,**kwargs):
            payment=wire.decode_payment_document(originals(self.pin,count=1),self.pin)
            return ordinary_produce(engine,key,payment,**kwargs)
        with patch.object(producer.ProtocolProducer,'produce',new=with_payment):
            broadcast_fixture.ProtectedBroadcastGuardTests.setUp(self)
        self.engine.submit_pending(self.key);self.calls.clear()
        self.old_work=self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()
        self.old_core=self.engine.original(self.identifier)
        self.old_transaction=wire.intent_id(pack(unpack(self.old_core)['body']['payments'][0]))
        self.advance()

    def advance(self):
        state=self.packet['state'];public=state['protocol'];when=int(public['time_ns'])+10_000_000_000
        state['height']+=80;state['state_root']=hashlib.sha256(('PUBLIC root '+str(state['height'])).encode()).hexdigest()
        public.update(time_ns=str(when),work_anchor_height=str(state['height']),work_anchor_root=state['state_root'])
        public['economics']['next_epoch']=str(int(public['economics']['next_epoch'])+1)
        seconds,nanos=divmod(when,10**9)
        header=self.packet['signed_header']['header'];header['height']=str(state['height']+1)
        header['time']=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{nanos:09d}Z'
        self.stack.enter_context(patch.object(renewal.time,'time_ns',return_value=when))

    def rows(self):return self.profile._meta['protocol_producer'].get('renewals',[])

    def assert_originals_preserved(self):
        self.assertEqual(self.engine.original(self.identifier),self.old_core)
        self.assertEqual(self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone(),self.old_work)
        state=self.profile._meta['protocol_producer']
        self.assertEqual(state['broadcast'][self.identifier],'ATTEMPTED')
        self.assertEqual(state['work'][self.identifier],hashlib.sha256(self.old_work[1]).hexdigest())

    def test_five_wallet_plan_binds_a_sealed_range_before_the_attempt_tail(self):
        from backend.gg_testnet_plan_approval import _five_wallet_recovery_input, TestnetPlanError

        payment=unpack(self.old_core)['body']['payments'][0]['body']
        first=int(payment['nonce'])
        end=first+1
        tail=end+1
        other='f'*64
        self.assertNotEqual(other,self.identifier)
        attempt={'key':self.key,'until':str(tail),
            'renewal_ranges':[[self.identifier,str(first),str(end)],[other,str(end),str(tail)]]}
        entry={'first_nonce':str(first),'end_nonce':str(tail),'state':'ATTEMPTED','creator_attempt':attempt}
        wallet={'anchor':self.pin,'public_key':payment['sender'],'payment_submissions':{'batch':entry}}
        root=self.profile.root
        invite={'owner_peer_key':self.profile.descriptor()['public_keys'][0]}
        self.profile.close()

        def check():
            return _five_wallet_recovery_input(root.parent,{'owner':'GuardOwner'},invite,
                wallet,(0,self.identifier))

        with patch('backend.gg_node_store.profile_path',return_value=root):
            evidence=check()
            self.assertEqual(evidence[1],hashlib.sha256(self.old_core).hexdigest())
            attempt['renewal_ranges'][0][0]='e'*64
            with self.assertRaisesRegex(TestnetPlanError,'FIVE_WALLET_RECOVERY_SOURCE'):
                check()
            del attempt['renewal_ranges']
            with self.assertRaisesRegex(TestnetPlanError,'FIVE_WALLET_RECOVERY_SOURCE'):
                check()
            attempt['until']=str(end)
            self.assertEqual(check(),evidence)
        self.assertEqual(self.calls,[])

    def test_review_is_immutable_exact_and_does_not_migrate_or_sign(self):
        before=deepcopy(self.profile._meta['protocol_producer'])
        with patch.object(renewal.economy,'mine_work',side_effect=AssertionError('Review cannot mine')):
            review=renewal.review(self.engine,self.key)
        summary=review.summary()
        self.assertEqual(summary['payment_ids'],[self.old_transaction]);self.assertEqual(summary['total_amount_atomic'],'1')
        self.assertEqual(summary['core_count'],1);self.assertEqual(summary['payment_count'],1)
        self.assertTrue(summary['additional_wrapper_post']);self.assertEqual(summary['maximum_additional_broadcasts'],1)
        self.assertFalse(summary['automatic_retry']);self.assertFalse(summary['payments_executed_asserted'])
        self.assertTrue(summary['challenge_refreshed_on_confirm'])
        self.assertTrue(summary['fee_authorizations_unchanged']);self.assertTrue(summary['payment_signatures_unchanged'])
        with self.assertRaises(AttributeError):review._job=b'changed'
        summary['payment_ids'].clear();self.assertEqual(review.summary()['payment_ids'],[self.old_transaction])
        self.assertEqual(self.profile._meta['protocol_producer'],before);self.assertEqual(self.calls,[])

    def test_current_verified_header_accepts_older_state_in_same_epoch_without_mutation(self):
        public=self.packet['state']['protocol'];genesis=self.pin['genesis']
        epoch_start=(genesis['genesis_time_unix']+int(public['economics']['next_epoch'])*
                     int(genesis['protocol']['economics']['epoch_seconds']))*10**9
        public['time_ns']=str(epoch_start)
        now=epoch_start+6_000_000_000
        seconds,nanos=divmod(now,10**9)
        self.packet['signed_header']['header']['time']=(
            datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{nanos:09d}Z')
        before=deepcopy(self.packet['state']);metadata=deepcopy(self.profile._meta['protocol_producer'])
        with patch.object(renewal.time,'time_ns',return_value=now),patch.object(renewal.economy,'mine_work') as mine:
            summary=renewal.review(self.engine,self.key).summary()
            mine.assert_not_called()
        self.assertTrue(summary['window']['ready'])
        self.assertEqual(summary['window']['epoch_headroom_ns'],4_000_000_000)
        self.assertEqual(self.packet['state'],before)
        self.assertEqual(self.profile._meta['protocol_producer'],metadata)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_readonly_review_can_bind_original_with_short_epoch_headroom(self):
        before=deepcopy(self.profile._meta['protocol_producer'])
        now=renewal.time.time_ns()+3_000_000_000
        with patch.object(renewal.time,'time_ns',return_value=now),patch.object(renewal.economy,'mine_work') as mine:
            info=renewal.review(self.engine,self.key).summary()
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW'):
                renewal._fresh(self.packet,self.pin)
        self.assertEqual(info['payment_ids'],[self.old_transaction])
        self.assertEqual(info['window']['reason'],'EPOCH_HEADROOM')
        self.assertFalse(info['window']['ready'])
        self.assertEqual(self.profile._meta['protocol_producer'],before)
        self.assertEqual(self.calls,[]);mine.assert_not_called()

    def test_readonly_review_binds_original_while_certified_work_is_closed(self):
        initial=deepcopy(self.packet)
        protocol=initial['state']['protocol'];genesis=self.pin['genesis']
        period=int(genesis['protocol']['economics']['epoch_seconds'])
        epoch_end=(genesis['genesis_time_unix']+(int(protocol['economics']['next_epoch'])+1)*period)*10**9
        rotation=int(protocol['work_anchor_height'])+int(genesis['protocol']['max_work_heights'])//2
        before=deepcopy(self.profile._meta['protocol_producer'])
        for reason,height,now in (
                ('CERTIFIED_EPOCH_ADVANCE_PENDING',initial['state']['height'],epoch_end),
                ('WORK_ANCHOR_HEADROOM',rotation-4,int(protocol['time_ns'])),
                ('CERTIFIED_ANCHOR_ADVANCE_PENDING',rotation,int(protocol['time_ns']))):
            with self.subTest(reason=reason):
                self.packet=deepcopy(initial)
                self.packet['state']['height']=height
                self.packet['signed_header']['header'].update(height=str(height+1),
                    time=datetime.fromtimestamp(now//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
                with patch.object(renewal.time,'time_ns',return_value=now), \
                        patch.object(renewal.economy,'mine_work') as mine:
                    wait=Mock(side_effect=AssertionError('read-only review waited for a submission window'))
                    review=renewal.review(self.engine,self.key,wait_for_certificate=wait)
                    with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW'):
                        renewal._fresh(self.packet,self.pin)
                    wait.assert_not_called();mine.assert_not_called()
                self.assertEqual(review.summary()['payment_ids'],[self.old_transaction])
                self.assertEqual(review.summary()['window']['reason'],reason)
                self.assertFalse(review.summary()['window']['ready'])
                self.assertEqual(self.profile._meta['protocol_producer'],before)
                self.assertEqual(self.calls,[])

        with patch.object(renewal.economy,'mine_work',wraps=renewal.economy.mine_work) as mine:
            def next_window(_):
                mine.assert_not_called()
                self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])
                self.advance()

            result=renewal.confirm(self.engine,review,attempts=1,wait_for_certificate=next_window)
            mine.assert_called_once()
        self.assertEqual(result['broadcast_attempts'],1)
        self.assertEqual(len(self.rows()),1);self.assertEqual(len(self.calls),1)
        self.assert_originals_preserved()

    def test_attempted_original_waits_for_certified_v10_overlap_to_end(self):
        job=unpack(self.old_work[1])['work']['job']
        genesis=self.pin['genesis']
        period=int(genesis['protocol']['economics']['epoch_seconds'])
        epoch=int(job['epoch'])+1
        boundary=(genesis['genesis_time_unix']+epoch*period)*10**9
        cutoff=boundary+min(5*10**9,period*10**9//2)
        state=self.packet['state'];state['height']=33
        state['protocol'].update(economics={'next_epoch':str(epoch)},work_anchor_height='33',
            rule_upgrades={'version':'10','producer_work_receipt':'d'*64},previous_producer_work={
                'epoch':job['epoch'],'anchor_height':job['state_height'],
                'anchor_root':job['state_root'],'target':job['network_target']})
        header=self.packet['signed_header']['header'];header['height']='34'
        before=deepcopy(self.profile._meta['protocol_producer'])
        with patch.object(renewal.economy,'mine_work') as mine:
            for now in (cutoff-1,cutoff):
                seconds,nanos=divmod(now,10**9)
                header['time']=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{nanos:09d}Z'
                state['protocol']['time_ns']=str(now)
                with patch.object(renewal.time,'time_ns',return_value=now):
                    if now<cutoff:
                        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT'):
                            renewal.review(self.engine,self.key)
                    else:
                        self.assertEqual(renewal.review(self.engine,self.key).summary()['payment_ids'],[self.old_transaction])
            mine.assert_not_called()
        self.assertEqual(self.profile._meta['protocol_producer'],before)
        self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_old_or_future_header_stops_review_before_mining_journal_or_post(self):
        header_time=int(self.packet['state']['protocol']['time_ns'])
        for delta in (-5_000_000_001,5_000_000_001):
            with self.subTest(now_offset_ns=delta),patch.object(renewal.time,'time_ns',return_value=header_time+delta),\
                    patch.object(renewal.economy,'mine_work') as mine:
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE'):
                    renewal.review(self.engine,self.key)
                mine.assert_not_called()
                self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_malformed_state_or_header_retains_work_window_context_error(self):
        for change in ('state_time','missing_header','malformed_header','header_before_state','epoch'):
            packet=deepcopy(self.packet)
            if change=='state_time':packet['state']['protocol']['time_ns']='invalid'
            elif change=='missing_header':del packet['signed_header']
            elif change=='malformed_header':packet['signed_header']['header']['time']='invalid'
            elif change=='header_before_state':
                packet['state']['protocol']['time_ns']=str(int(packet['state']['protocol']['time_ns'])+1)
            else:
                packet['state']['protocol']['economics']['next_epoch']=str(
                    int(packet['state']['protocol']['economics']['next_epoch'])+1)
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_WINDOW_CONTEXT'):
                renewal._fresh(packet,self.pin)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_confirmation_rechecks_capacity_before_mining_refreshed_challenge(self):
        review=renewal.review(self.engine,self.key)
        with patch.object(renewal,'MAX_BYTES',1),patch.object(renewal.economy,'mine_work') as mine:
            with self.assertRaisesRegex(ValueError,'WORK_RENEWAL_CAPACITY'):
                renewal.confirm(self.engine,review,attempts=1)
        mine.assert_not_called();self.assertEqual(self.calls,[]);self.assertEqual(self.rows(),[])

    def test_native_epoch_advance_stops_confirmation_before_renewal_record(self):
        review=renewal.review(self.engine,self.key)
        window=review.summary()['window'];node=self.engine.node
        node._tip=(window['certificate_height'],'f'*64);node._fault=''
        epoch_end=datetime.fromtimestamp(window['epoch_end_ns']//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        node._status=Mock(return_value={'sync_info':{'catching_up':False,'latest_block_hash':'e'*64,
            'latest_block_height':str(node._tip[0]+1),'latest_block_time':epoch_end}})
        node.check_broadcast_ready=OwnedProtocolNode.check_broadcast_ready.__get__(node)
        metadata=deepcopy(self.profile._meta['protocol_producer'])

        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED'):
            renewal.confirm(self.engine,review,attempts=32)

        node._status.assert_called_once_with()
        self.assertEqual(self.profile._meta['protocol_producer'],metadata)
        self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_confirm_journals_new_wrapper_before_one_post_and_keeps_originals(self):
        review=renewal.review(self.engine,self.key);sent=[]
        def post(method,raw,*,before_post):
            self.assertEqual(self.rows(),[])
            before_post()
            self.assertEqual(method,'broadcast_tx_sync');self.assertEqual(len(self.rows()),1)
            self.assertEqual(self.rows()[0]['state'],'ATTEMPTED');sent.append(unpack(raw));return {'code':0}
        self.engine.node._rpc=Mock(side_effect=post)
        result=renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertFalse(result['payments_executed_asserted'])
        self.assertEqual(self.profile._meta['protocol_producer']['schema'],renewal.SCHEMA)
        wrapped=unpack(__import__('base64').b64decode(sent[0]['blocks'][0]))
        self.assertEqual(pack({'body':wrapped['body'],'signature':wrapped['signature']}),self.old_core)
        self.assertEqual(wire.intent_id(pack(wrapped['body']['payments'][0])),self.old_transaction)
        self.assert_originals_preserved()
        with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):renewal.confirm(self.engine,review,attempts=1)
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):self.engine.submit_pending(self.key)
        self.assertEqual(self.engine.node._rpc.call_count,1)

    def test_confirm_reuses_reviewed_original_while_waiting_for_fresh_certificates(self):
        review=renewal.review(self.engine,self.key)
        proof=self.engine._proof
        mine=renewal.economy.mine_work
        events=[]

        def certified_view(*args,**kwargs):
            events.append('certificate')
            return proof(*args,**kwargs)

        def next_window(_):
            events.append('wait')
            self.advance()

        def work(*args,**kwargs):
            events.append('work')
            return mine(*args,**kwargs)

        now=renewal.time.time_ns()+3_000_000_000
        with patch.object(renewal.time,'time_ns',return_value=now), \
                patch.object(renewal.time,'sleep',side_effect=next_window), \
                patch.object(renewal,'_authenticate_original',side_effect=AssertionError('reviewed bytes re-authenticated')), \
                patch.object(self.engine,'_proof',side_effect=certified_view), \
                patch.object(renewal.economy,'mine_work',side_effect=work):
            result=renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(events,['certificate','wait','certificate','work','certificate'])
        self.assertEqual(result['broadcast_attempts'],1)
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(len(self.calls),1)
        self.assert_originals_preserved()

    def test_changed_original_bytes_after_review_cannot_reuse_the_authentication(self):
        mutations=(
            ('UPDATE protocol_cores SET core=? WHERE identifier=?',self.old_core),
            ('UPDATE protocol_work SET packet=? WHERE identifier=?',self.old_work[0]),
            ('UPDATE protocol_work SET wire=? WHERE identifier=?',self.old_work[1]),
        )
        for sql,original in mutations:
            with self.subTest(sql=sql):
                review=renewal.review(self.engine,self.key)
                self.profile._db.execute(sql,(b'!'+original[1:],self.identifier))
                try:
                    with patch.object(self.engine,'_proof') as proof,patch.object(renewal.economy,'mine_work') as mine:
                        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED'):
                            renewal.confirm(self.engine,review,attempts=1)
                    proof.assert_not_called();mine.assert_not_called()
                    self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])
                finally:self.profile._db.execute(sql,(original,self.identifier))
        self.assert_originals_preserved()

    def test_changed_retained_context_during_mining_cannot_claim_or_post(self):
        review=renewal.review(self.engine,self.key)
        mine=renewal.economy.mine_work

        def change_retained_context(*args,**kwargs):
            solution=mine(*args,**kwargs)
            context=unpack(self.old_work[0])
            context['prefix']=[self.identifier]
            self.profile._db.execute('UPDATE protocol_work SET packet=? WHERE identifier=?',
                (pack(context),self.identifier))
            return solution

        try:
            with patch.object(renewal.economy,'mine_work',side_effect=change_retained_context):
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED'):
                    renewal.confirm(self.engine,review,attempts=1)
            self.assertEqual(self.rows(),[])
            self.assertEqual(self.calls,[])
        finally:
            self.profile._db.execute('UPDATE protocol_work SET packet=? WHERE identifier=?',
                (self.old_work[0],self.identifier))
        self.assert_originals_preserved()

    def test_cold_validation_preserves_records_and_does_not_reuse_review(self):
        review=renewal.review(self.engine,self.key);renewal.confirm(self.engine,review,attempts=1)
        before=deepcopy(self.rows());self.cold()
        renewal.validate_records(self.profile,self.profile._meta['protocol_producer'],self.pin,
            binary=self.engine.node.binary,stamp=self.engine.node._stamp)
        self.assertEqual(self.rows(),before);self.assert_originals_preserved()
        with self.assertRaisesRegex(ValueError,'REVIEW_FOREIGN_OR_STALE'):renewal.confirm(self.engine,review,attempts=1)
        with self.assertRaisesRegex(ValueError,'PREVIOUS_WORK_CURRENT'):renewal.review(self.engine,self.key)

    def renew_successor_of_certified_original(self):
        following=self.engine.produce(self.key,[])['block']
        self.engine.mine(following,attempts=1)
        state=deepcopy(self.profile._meta['protocol_producer'])
        # Model both previously offered originals from one protected batch.
        state['broadcast'][following]='ATTEMPTED'
        self.engine._save(state)
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        self.advance()
        cutoff=self.packet['state']['height']
        selected=deepcopy(self.initial_record)
        selected.update(sequence='1',rank=unpack(self.old_core)['body']['rank'],head=self.identifier)

        def verified(packet,*args,**kwargs):
            record=selected if packet['state']['height']>=cutoff else self.initial_record
            return {'financial_registry_exists':True,'financial_registry_value':base64.b64encode(pack(record)).decode('ascii')}

        self.stack.enter_context(patch.object(renewal.protocol,'verify_selected',side_effect=verified))
        next_review=renewal.review(self.engine,self.key)
        self.assertEqual(next_review.summary()['core_id'],following)
        next_result=renewal.confirm(self.engine,next_review,attempts=1)
        self.assertEqual(next_result['broadcast_attempts'],1)
        return state['selected'][self.key]

    def test_renewing_successor_does_not_advance_compaction_checkpoint(self):
        checkpoint=self.renew_successor_of_certified_original()
        states=self.profile._meta['protocol_producer']
        self.assertEqual(states['selected'][self.key],checkpoint)
        self.assertEqual(len(self.rows()),2)
        self.cold()
        self.assertEqual(self.profile._meta['protocol_producer'],states)
        self.assert_originals_preserved()

    def test_explicit_repair_restores_only_coverage_pointer_and_preserves_originals(self):
        self.renew_successor_of_certified_original()
        damaged=deepcopy(self.profile._meta['protocol_producer'])
        damaged['selected'][self.key]=damaged['renewals'][1]['context']['packet']
        self.engine._save(damaged)
        expected=deepcopy(damaged)
        expected['selected'][self.key]=damaged['renewals'][0]['context']['packet']
        before=self.profile._db.execute('SELECT * FROM protocol_cores ORDER BY position').fetchall()
        work=self.profile._db.execute('SELECT * FROM protocol_work ORDER BY identifier').fetchall()
        self.profile.close()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_SELECTED_CORE_DUPLICATE'):
            NodeProfile.open('GuardOwner',migrate=False)
        with closing(NodeProfile.open('GuardOwner',migrate=False,repair_renewal_checkpoint=True)) as repaired:
            self.assertEqual(repaired._meta['protocol_producer'],expected)
            self.assertEqual(repaired._db.execute('SELECT * FROM protocol_cores ORDER BY position').fetchall(),before)
            self.assertEqual(repaired._db.execute('SELECT * FROM protocol_work ORDER BY identifier').fetchall(),work)
        self.cold()
        self.assertEqual(self.profile._meta['protocol_producer'],expected)
        self.assert_originals_preserved()

    def test_repair_refuses_checkpoint_without_exact_renewal_evidence(self):
        self.renew_successor_of_certified_original()
        self.advance()
        damaged=deepcopy(self.profile._meta['protocol_producer'])
        damaged['selected'][self.key]=deepcopy(self.packet)
        damaged['floor']=renewal._tip(self.packet,self.pin)
        self.engine._save(damaged)
        self.profile.close()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_RENEWAL_REPAIR_PROOF'):
            NodeProfile.open('GuardOwner',migrate=False,repair_renewal_checkpoint=True)
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_SELECTED_CORE_DUPLICATE'):
            NodeProfile.open('GuardOwner',migrate=False)

    def test_sdk_selection_atomically_retires_only_resolved_renewals_and_cold_opens_empty_v3(self):
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        original=deepcopy(self.profile._meta['protocol_producer']);posts=len(self.calls)
        self.assertEqual(self.packet['state']['height'],90)
        selected=deepcopy(self.initial_record)
        selected.update(sequence='1',rank=unpack(self.old_core)['body']['rank'],head=self.identifier)
        # Old retained proofs must remain seq0 after a newer proof selects seq1.
        # A mutable global record would make reconcile's old==record shortcut
        # incorrectly skip retirement and would invalidate the issuance proof.
        def verified(packet,*args,**kwargs):
            record=selected if packet['state']['height']>=91 else self.initial_record
            return {'financial_registry_exists':True,
                'financial_registry_value':base64.b64encode(pack(record)).decode('ascii')}
        with patch.object(renewal.protocol,'verify_selected',side_effect=verified):
            self.engine.reconcile(self.key)  # Unselected seq0 cannot reclaim any unresolved row.
            self.assertEqual(self.rows(),original['renewals']);self.assert_originals_preserved()
            self.packet['state'].update(height=91,state_root='a'*64)
            self.packet['signed_header']['header']['height']='92'
            with patch.object(self.profile,'_seal',side_effect=OSError('PUBLIC atomic-retirement failure')):
                with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):self.engine.reconcile(self.key)
            self.assertEqual(self.profile._meta['protocol_producer'],original)
            self.assertEqual(self.profile._db.execute('SELECT core FROM protocol_cores WHERE identifier=?',
                (self.identifier,)).fetchone(),(self.old_core,))
            self.assertEqual(self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',
                (self.identifier,)).fetchone(),self.old_work)
            self.cold()
            self.assertEqual(self.rows(),original['renewals'])
            self.engine.reconcile(self.key)
            state=self.profile._meta['protocol_producer']
            self.assertEqual(state['schema'],renewal.SCHEMA);self.assertEqual(state['renewals'],[])
            self.assertNotIn(self.identifier,state['broadcast']);self.assertNotIn(self.identifier,state['work'])
            self.assertEqual(self.profile._db.execute('SELECT core FROM protocol_cores WHERE identifier=?',
                (self.identifier,)).fetchone(),(None,))
            self.assertIsNone(self.profile._db.execute('SELECT identifier FROM protocol_work WHERE identifier=?',
                (self.identifier,)).fetchone())
            self.cold()
            self.assertEqual(self.profile._meta['protocol_producer']['schema'],renewal.SCHEMA)
            self.assertEqual(self.rows(),[])
            renewal.validate_records(self.profile,self.profile._meta['protocol_producer'],self.pin,
                binary=self.engine.node.binary,stamp=self.engine.node._stamp)
        self.assertEqual(len(self.calls),posts)

    def test_second_review_uses_latest_attempted_work_and_links_exact_predecessor(self):
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        first=deepcopy(self.rows()[0])
        with self.assertRaisesRegex(ValueError,'PREVIOUS_WORK_CURRENT'):renewal.review(self.engine,self.key)
        self.advance()
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        self.assertEqual(len(self.rows()),2)
        self.assertEqual(self.rows()[1]['previous_wrapper_hash'],first['wrapper_hash'])
        self.assertNotEqual(self.rows()[1]['job_digest'],first['job_digest'])
        self.cold();self.assertEqual(len(self.rows()),2);self.assert_originals_preserved()

    def test_preconfirm_job_drift_refreshes_only_unsigned_challenge_once(self):
        review=renewal.review(self.engine,self.key);self.advance()
        mine=renewal.economy.mine_work
        with patch.object(renewal.economy,'mine_work',side_effect=mine) as work:
            result=renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(work.call_count,1)
        self.assertNotEqual(self.rows()[0]['job_digest'],review.summary()['job_digest'])
        self.assertEqual(len(self.calls),1);self.assert_originals_preserved()
        with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):renewal.confirm(self.engine,review,attempts=1)

    def test_job_drift_after_work_cannot_claim_or_post_a_different_context(self):
        review=renewal.review(self.engine,self.key);mine=renewal.economy.mine_work
        def drift(*args,**kwargs):
            value=mine(*args,**kwargs);self.advance();return value
        with patch.object(renewal.economy,'mine_work',side_effect=drift):
            with self.assertRaisesRegex(ValueError,'CONTEXT_CHANGED'):renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_new_owned_history_cannot_be_authorized_by_old_review(self):
        review=renewal.review(self.engine,self.key)
        self.engine.produce(self.key,[])  # A different explicit disposable original changes the protected head.
        with patch.object(renewal.economy,'mine_work') as mine:
            with self.assertRaisesRegex(ValueError,'CONTEXT_CHANGED'):renewal.confirm(self.engine,review,attempts=1)
            mine.assert_not_called()
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[]);self.assert_originals_preserved()

    def test_ttl_ownership_and_finite_attempt_bounds_precede_mining(self):
        review=renewal.review(self.engine,self.key)
        with patch.object(renewal.time,'monotonic',return_value=review._created_mono+121),\
                patch.object(renewal.economy,'mine_work') as mine:
            with self.assertRaisesRegex(ValueError,'REVIEW_EXPIRED'):renewal.confirm(self.engine,review,attempts=1)
            mine.assert_not_called();self.assertFalse(review._used)
        for attempts in (0,-1,True,1.0,(1<<20)+1):
            with self.assertRaisesRegex(ValueError,'WORK_ATTEMPTS'):renewal.confirm(self.engine,review,attempts=attempts)
        self.engine.node._node={'PUBLIC':'changed epoch'}
        with self.assertRaisesRegex(ValueError,'REVIEW_FOREIGN_OR_STALE'):renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])

    def test_no_solution_is_finite_and_consumes_only_the_review(self):
        review=renewal.review(self.engine,self.key)
        with patch.object(renewal.economy,'mine_work',return_value=(None,1,False)) as mine:
            result=renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(result['state'],'WORK_ATTEMPTS_FINISHED');self.assertEqual(result['broadcast_attempts'],0)
        mine.assert_called_once();self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])
        with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):renewal.confirm(self.engine,review,attempts=1)

    def test_precommit_failure_never_posts_and_unknown_post_keeps_new_attempt(self):
        review=renewal.review(self.engine,self.key)
        with patch.object(self.engine,'_save',side_effect=OSError('PUBLIC commit failure')):
            with self.assertRaises(OSError):renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])
        second=renewal.review(self.engine,self.key)
        node=self.engine.node
        node._node['process']=Mock(poll=Mock(return_value=None))
        node._connection=None
        with socket.socket() as listener,ThreadPoolExecutor(max_workers=1) as pool:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            node.rpc_port=listener.getsockname()[1]

            def receive_without_reply():
                peer,_=listener.accept()
                with peer,peer.makefile('rb') as request:
                    peer.settimeout(3)
                    self.assertEqual(request.readline().split()[:2],[b'POST',b'/'])
                    headers=http.client.parse_headers(request)
                    body=json.loads(request.read(int(headers['Content-Length'])))
                    self.assertEqual(body['method'],'broadcast_tx_sync')
                    self.assertEqual(len(self.rows()),1)

            received=pool.submit(receive_without_reply)
            with patch.object(node,'_rpc',OwnedProtocolNode._rpc.__get__(node)), \
                    patch.object(node,'_start_cancelled',return_value=False), \
                    patch.object(node,'_owned',return_value=True),patch.object(node,'_unchanged'):
                result=renewal.confirm(self.engine,second,attempts=1)
            received.result(timeout=3)
        self.assertEqual(result,{'state':'BROADCAST_OUTCOME_UNKNOWN','broadcast_attempts':1,
            'renewal_recorded':True,'core_id':self.identifier,'payments_executed_asserted':False})
        self.assertEqual(len(self.rows()),1)
        self.cold();self.assertEqual(len(self.rows()),1)
        with self.assertRaisesRegex(ValueError,'PREVIOUS_WORK_CURRENT'):renewal.review(self.engine,self.key)

    def test_uncertain_commit_ack_cannot_post_and_cold_keeps_durable_attempt(self):
        review=renewal.review(self.engine,self.key);commit=self.profile._commit
        def lost_ack():
            commit();raise OSError('PUBLIC committed acknowledgement unavailable')
        with patch.object(self.profile,'_commit',side_effect=lost_ack):
            with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(self.calls,[])
        self.cold();self.assertEqual(len(self.rows()),1);self.assert_originals_preserved()
        with self.assertRaisesRegex(ValueError,'PREVIOUS_WORK_CURRENT'):renewal.review(self.engine,self.key)

    def test_cold_rejects_duplicate_job_broken_link_and_changed_work_signature(self):
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        original=deepcopy(self.profile._meta['protocol_producer'])
        for change in ('duplicate','link','signature','wrapper'):
            state=deepcopy(original)
            if change=='duplicate':state['renewals'].append(deepcopy(state['renewals'][0]))
            elif change=='link':state['renewals'][0]['previous_wrapper_hash']='a'*64
            elif change=='signature':state['renewals'][0]['solution']['signature']='0'*128
            else:state['renewals'][0]['wrapper_hash']='a'*64
            with self.assertRaises(ValueError):renewal.validate_records(self.profile,state,self.pin,
                binary=self.engine.node.binary,stamp=self.engine.node._stamp)
        self.assertEqual(self.rows(),original['renewals']);self.assert_originals_preserved()

    def test_capacity_never_evicts_existing_unresolved_attempts(self):
        renewal.confirm(self.engine,renewal.review(self.engine,self.key),attempts=1)
        before=deepcopy(self.rows());self.advance()
        with patch.object(renewal,'MAX_RECORDS',1):
            with self.assertRaisesRegex(ValueError,'CAPACITY'):renewal.review(self.engine,self.key)
        with patch.object(renewal,'MAX_BYTES',len(pack(before))+1):
            with self.assertRaisesRegex(ValueError,'CAPACITY'):renewal.review(self.engine,self.key)
        self.assertEqual(self.rows(),before);self.assert_originals_preserved()

    def test_unsent_originals_use_the_regular_first_submission(self):
        state=deepcopy(self.profile._meta['protocol_producer']);state['broadcast'][self.identifier]='UNSENT'
        self.engine._save(state)
        with self.assertRaisesRegex(ValueError,'EXISTING_ATTEMPT_REQUIRED'):renewal.review(self.engine,self.key)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])

    def test_legacy_original_keeps_its_history_after_one_approved_post(self):
        state=deepcopy(self.profile._meta['protocol_producer']);state['broadcast'][self.identifier]='LEGACY_UNKNOWN'
        self.engine._save(state)
        request=renewal.review(self.engine,self.key)
        self.assertEqual(request.summary()['original_submission_state'],'LEGACY_UNKNOWN')
        self.assertEqual(request.summary()['payment_ids'],[self.old_transaction])
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'LEGACY_UNKNOWN'),))
        result=renewal.confirm(self.engine,request,attempts=1)
        self.assertEqual(result['broadcast_attempts'],1)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.rows()[0]['schema'],renewal.LEGACY_RECORD_SCHEMA)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'LEGACY_UNKNOWN')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):renewal.confirm(self.engine,request,attempts=1)
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.old_core)
        self.assertEqual(self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone(),self.old_work)
        self.assertEqual(len(self.calls),1)

    def test_legacy_work_requires_certified_height_past_original_expiry(self):
        state=deepcopy(self.profile._meta['protocol_producer']);state['broadcast'][self.identifier]='LEGACY_UNKNOWN'
        self.engine._save(state)
        original_job=unpack(self.old_work[1])['work']['job']
        self.packet['state']['height']=int(original_job['expires_height'])
        with self.assertRaisesRegex(ValueError,'LEGACY_WORK_NOT_EXPIRED'):renewal.review(self.engine,self.key)
        self.assertEqual(self.rows(),[]);self.assertEqual(self.calls,[])

    def test_renewal_defers_before_saving_when_only_the_unbudgeted_window_fits(self):
        request=renewal.review(self.engine,self.key)
        window=request.summary()['window']
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)

        def native_ready(**kwargs):
            renewal.time.time_ns.return_value=window['epoch_end_ns']-3_500_000_000
            return True

        with patch.object(node,'check_broadcast_ready',side_effect=native_ready), \
                patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve, \
                patch.object(self.engine,'_save',wraps=self.engine._save) as save:
            with self.assertRaisesRegex(ValueError,'WORK_RENEWAL_WORK_WINDOW'):
                renewal.confirm(self.engine,request,attempts=1)
        reserve.assert_not_called()
        save.assert_not_called()
        self.assertEqual(self.calls,[])
        self.cold()
        self.assertEqual(self.rows(),[])
        self.assert_originals_preserved()

    def test_confirmation_waits_for_transport_headroom_before_mining(self):
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        review=renewal.review(self.engine,self.key)
        window=review.summary()['window']
        now=window['epoch_end_ns']-4_700_000_000
        solution={'job':unpack(review._job),'nonce':'0','schema':'gg.financial.mining-solution.v1','signature':'0'*128}
        wrapper=producer._pack_verified_work(self.old_core,solution)
        encoded=pack(renewal._single_batch(self.pin,self.packet,base64.b64encode(wrapper).decode('ascii')))
        rate=5*len(encoded)  # Exactly 400 ms of transport at this test rate.
        confirmed=[]

        with patch.object(renewal.time,'time_ns',return_value=now), \
                patch.object(budget,'submission_transport_rate',return_value=rate), \
                patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve, \
                patch.object(self.engine,'_save',wraps=self.engine._save) as save, \
                patch.object(renewal.economy,'mine_work',wraps=renewal.economy.mine_work) as mine:
            self.assertTrue(renewal._fresh(self.packet,self.pin,claim_reserve_ns=1_500_000_000)['ready'])

            def next_window(delay):
                mine.assert_not_called();save.assert_not_called();reserve.assert_not_called()
                self.assertEqual(self.calls,[])
                confirmed.append(delay)
                self.advance()

            with patch.object(renewal.time,'sleep',side_effect=next_window):
                result=renewal.confirm(self.engine,review,attempts=1)
        self.assertEqual(confirmed,[4.7]);mine.assert_called_once();save.assert_called_once()
        self.assertEqual(result['broadcast_attempts'],1);self.assertEqual(len(self.calls),1)
        reserve.assert_called_once_with((len(self.calls[0][1]),),protected_head=True,before_debit=ANY)
        self.assert_originals_preserved()

    def test_renewal_uses_credit_for_the_exact_encoded_request(self):
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'network':25})
        request=renewal.review(self.engine,self.key)
        with patch.object(budget,'reserve_submission_prefix',return_value=(0,'WAITING_FOR_RESOURCE_BUDGET')):
            with self.assertRaisesRegex(ValueError,'WORK_RENEWAL_RESOURCE_BUDGET'):
                renewal.confirm(self.engine,request,attempts=1)
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.calls,[])
        self.assert_originals_preserved()
        budget._updated_at-=1
        next_review=renewal.review(self.engine,self.key)
        with patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
            result=renewal.confirm(self.engine,next_review,attempts=1)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)
        reserve.assert_called_once_with((len(self.calls[0][1]),),protected_head=True,before_debit=ANY)
        self.assert_originals_preserved()

    def test_expiry_while_acquiring_budget_does_not_debit_or_record_a_renewal(self):
        request=renewal.review(self.engine,self.key)
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'network':25})
        reserve=budget.reserve_submission_prefix
        before=(budget._credit,budget._updated_at)

        def expired(size,**kwargs):
            renewal.time.time_ns.return_value+=6_000_000_000
            return reserve(size,**kwargs)

        with patch.object(budget,'reserve_submission_prefix',side_effect=expired):
            with self.assertRaises(renewal._WindowUnavailable) as caught:
                renewal.confirm(self.engine,request,attempts=1)
        self.assertEqual(caught.exception.phase,'BEFORE_BUDGET_DEBIT')
        self.assertEqual((budget._credit,budget._updated_at),before)
        self.assertEqual((self.rows(),self.calls),([],[]))
        self.assert_originals_preserved()

    def test_paid_renewal_preview_allows_the_shortest_nonce_with_exact_credit(self):
        node=self.engine.node
        with patch.object(renewal.time,'monotonic',return_value=100):
            node.work_budget=budget=LiveWorkBudget(None)
            budget.configure({'network':25})
            review=renewal.review(self.engine,self.key)
            solution={'job':unpack(review._job),'nonce':'0','schema':'gg.financial.mining-solution.v1','signature':'0'*128}
            wrapped=producer._pack_verified_work(self.old_core,solution)
            shortest=pack(renewal._single_batch(self.pin,self.packet,base64.b64encode(wrapped).decode('ascii')))
            budget._credit=len(shortest)
            result=renewal.confirm(self.engine,review,attempts=65536,defer_work_window=True)
        self.assertEqual((result['state'],result['broadcast_attempts']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(len(self.calls[0][1]),len(shortest))
        self.assertEqual(budget._credit,0)
        self.assert_originals_preserved()

    def test_paid_renewal_preview_does_not_claim_credit_at_the_transport_boundary(self):
        node=self.engine.node
        rpc=node._rpc
        with patch.object(renewal.time,'monotonic',return_value=100):
            node.work_budget=budget=LiveWorkBudget(None)
            budget.configure({'network':25})
            budget._credit=budget._burst()
            request=renewal.review(self.engine,self.key)

            def connect(method,encoded,*,before_post):
                self.assertEqual(method,'broadcast_tx_sync')
                credit=int(budget._credit_at(100))
                self.assertGreaterEqual(credit,len(encoded))
                self.assertIsNone(budget.reserve_submission(credit))
                return rpc(method,encoded,before_post=before_post)

            with patch.object(node,'_rpc',side_effect=connect) as transport:
                result=renewal.confirm(self.engine,request,attempts=1,defer_work_window=True)
            transport.assert_called_once()
        self.assertEqual((result['state'],result['broadcast_attempts']),('WAITING_FOR_RESOURCE_BUDGET',0))
        self.assertFalse(result['renewal_recorded'])
        self.assertEqual((self.rows(),self.calls),([],[]))
        self.assert_originals_preserved()

    def test_saved_renewal_with_expired_window_cannot_post(self):
        request=renewal.review(self.engine,self.key)
        save=self.engine._save
        def delayed_ack(state):
            save(state)
            now=renewal.time.time_ns()
            self.stack.enter_context(patch.object(renewal.time,'time_ns',return_value=now+6_000_000_000))
        with patch.object(self.engine,'_save',side_effect=delayed_ack):
            with self.assertRaisesRegex(ValueError,'STALE_CERTIFICATE'):
                renewal.confirm(self.engine,request,attempts=1)
        self.assertEqual(self.calls,[])
        self.assertEqual(len(self.rows()),1)
        self.assert_originals_preserved()

    def test_expiry_during_transport_setup_does_not_record_a_renewal_or_spend_credit(self):
        request=renewal.review(self.engine,self.key)
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        node._node['process']=Mock(poll=Mock(return_value=None))
        node._connection=None
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            node.rpc_port=listener.getsockname()[1]
            with closing(http.client.HTTPConnection('127.0.0.1',node.rpc_port,timeout=3)) as connection:
                connect=connection.connect
                def delayed_connection():
                    connect()
                    self.assertEqual(self.rows(),[])
                    renewal.time.time_ns.return_value+=6_000_000_000
                with patch.object(node,'_rpc',OwnedProtocolNode._rpc.__get__(node)), \
                        patch.object(node,'_start_cancelled',return_value=False), \
                        patch.object(node,'_owned',return_value=True), \
                        patch.object(node,'_unchanged'), \
                        patch.object(connection,'connect',side_effect=delayed_connection), \
                        patch.object(http.client,'HTTPConnection',return_value=connection), \
                        patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
                    with self.assertRaisesRegex(ValueError,'STALE_CERTIFICATE'):
                        renewal.confirm(self.engine,request,attempts=1)
                peer,_=listener.accept()
                with peer:
                    peer.settimeout(3)
                    self.assertEqual(peer.recv(1),b'')
        reserve.assert_not_called()
        self.assertEqual(self.rows(),[])
        with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):
            renewal.confirm(self.engine,request,attempts=1)
        self.cold();self.assertEqual(self.rows(),[])
        self.assert_originals_preserved()

    def test_connection_failure_does_not_record_a_renewal_and_cannot_replay_the_review(self):
        request=renewal.review(self.engine,self.key)
        with patch.object(self.engine.node,'_rpc',side_effect=TimeoutError('PUBLIC connection timeout')) as transport:
            with self.assertRaises(TimeoutError):renewal.confirm(self.engine,request,attempts=1)
            with self.assertRaisesRegex(ValueError,'REVIEW_CONSUMED'):
                renewal.confirm(self.engine,request,attempts=1)
        transport.assert_called_once()
        self.cold();self.assertEqual(self.rows(),[])
        self.assert_originals_preserved()


if __name__=='__main__':unittest.main()
