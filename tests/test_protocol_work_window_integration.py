"""Signed disposable producer work across a known H/H-1 window change.

The shared fixture declares SDK/registry/transport seams, not native finality.
Core/work signatures and protected ONCE metadata run normally. No native
process or network is started, and the owned fixture removes its artifacts.
"""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import threading
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_producer as producer
from backend.gg_native_resources import LiveWorkBudget
from tests import test_protocol_broadcast_guard as guard
from tests import test_protocol_mining_wait as waiting
from tests.test_protocol_integrated_profiles import originals


class WorkWindowIntegrationTests(unittest.TestCase):
    setUp=guard.ProtectedBroadcastGuardTests.setUp
    bind=guard.ProtectedBroadcastGuardTests.bind
    cold=guard.ProtectedBroadcastGuardTests.cold
    controller=waiting.MiningWaitTests.controller
    run_ticks=waiting.MiningWaitTests.run_ticks

    def known_transition(self,kind='anchor'):
        self.packet['state']['height']=40
        header=self.packet['signed_header']['header'];header['height']='41'
        if kind=='epoch':
            genesis=self.pin['genesis'];epoch=int(self.packet['state']['protocol']['economics']['next_epoch'])
            seconds=genesis['genesis_time_unix']+(epoch+1)*int(genesis['protocol']['economics']['epoch_seconds'])
            header['time']=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

    def fresh_window(self):
        self.packet['state']['height']=41
        self.packet['signed_header']['header']['height']='42'
        self.packet['state']['protocol'].update(work_anchor_height='40',work_anchor_root='b'*64)

    def corrupt_retained_signature(self):
        raw=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()[0]
        value=producer.unpack(bytes(raw));value['work']['signature']='0'*128;raw=producer.pack(value)
        state=deepcopy(self.profile._meta['protocol_producer']);state['work'][self.identifier]=hashlib.sha256(raw).hexdigest()
        self.engine._save(state,lambda:self.profile._db.execute('UPDATE protocol_work SET wire=? WHERE identifier=?',(raw,self.identifier)))

    def assert_known_transition_wait(self,kind,reason):
        self.known_transition(kind);markers=[]
        original=self.engine.original(self.identifier)
        retained=self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()
        with patch.object(producer.economy,'mine_work') as mine,patch.object(self.profile,'signers') as signers:
            result=self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(result['reason'],reason);self.assertEqual(result['blocks'],0)
        if kind=='anchor':self.assertEqual(result['wait_until_certificate_height'],42)
        mine.assert_not_called();signers.assert_not_called()
        for callback in (None,lambda:markers.append(True)):
            result=self.engine.submit_pending(self.key,before_broadcast=callback)
            self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
            self.assertEqual(result['reason'],reason);self.assertEqual(result['blocks'],0)
        self.assertEqual(markers,[]);self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),original)
        self.assertEqual(self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone(),retained)

    def test_known_anchor_change_signs_sends_and_consumes_nothing(self):
        self.assert_known_transition_wait('anchor','CERTIFIED_ANCHOR_ADVANCE_PENDING')

    def test_known_epoch_change_signs_sends_and_consumes_nothing(self):
        self.assert_known_transition_wait('epoch','CERTIFIED_EPOCH_ADVANCE_PENDING')

    def test_anchor_wait_reconciles_after_the_certifying_successor_height(self):
        self._exercise_anchor_wait(epoch_rotates_earlier=False)

    def test_anchor_wait_can_resume_earlier_at_a_new_economic_epoch(self):
        self._exercise_anchor_wait(epoch_rotates_earlier=True)

    def _exercise_anchor_wait(self,*,epoch_rotates_earlier):
        controller=self.controller();node=self.engine.node
        self.packet['state']['height']=24
        header=self.packet['signed_header']['header'];header['height']='25'
        window=producer.assess_work_window(self.packet,self.pin,now_ns=producer.time.time_ns(),submission=True)
        self.assertEqual(window['reason'],'WORK_ANCHOR_HEADROOM')
        heights=(26,28) if epoch_rotates_earlier else (26,41,42)
        observations=[];proof_reads=[];clock=[100.]
        boundary=window['epoch_end_ns']
        wall=[producer.time.time_ns()]

        def status(timeout):
            self.assertLessEqual(timeout,.05)
            self.assertFalse(self.profile._lock._is_owned())
            self.assertFalse(controller._control._is_owned())
            self.assertFalse(self.calls)
            height=heights[len(observations)]
            observations.append(height);proof_reads.append(reconcile.call_count)
            stamp=header['time']
            if height==heights[-1]:
                if epoch_rotates_earlier:
                    wall[0]=boundary
                    stamp=datetime.fromtimestamp(boundary//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                    self.packet['state']['protocol']['economics']['next_epoch']=str(window['epoch']+1)
                    self.packet['state']['protocol'].update(time_ns=str(boundary),work_anchor_height='26',work_anchor_root='b'*64)
                    self.packet['state']['height']=height-1
                    header.update(height=str(height),time=stamp)
                else:self.fresh_window()
            return {'catching_up':False,'latest_block_height':str(height),'latest_block_time':stamp}

        def wait(seconds):
            clock[0]+=seconds;wall[0]+=round(seconds*10**9)
            return bool(self.calls)

        with patch.object(node,'_work_head_observation',side_effect=status), \
                patch.object(producer.time,'time_ns',side_effect=lambda:wall[0]), \
                patch.object(producer.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile:
            controller._mine(self.key,5,False)
        self.assertEqual(observations,list(heights))
        self.assertEqual(proof_reads,[proof_reads[0]]*len(heights))
        self.assertGreater(reconcile.call_count,proof_reads[-1])
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_queued_mining_waits_for_the_rollover_successor_then_checks_the_proof(self):
        controller=self.controller();node=self.engine.node
        window=producer.assess_work_window(self.packet,self.pin,now_ns=producer.time.time_ns(),submission=True)
        boundary=window['epoch_end_ns']
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        wall=[boundary-min(3*10**9,period*10**9//3)+1]
        clock=[100.];seen=[];predecessors=[]
        reconcile=Mock(wraps=self.engine.reconcile)
        broadcast=node._rpc

        def rpc(method,request,**options):
            if method!='commit':return broadcast(method,request,**options)
            self.assertEqual(request,{'height':'12'})
            predecessors.append(request['height'])
            if len(predecessors)==1:raise TimeoutError()
            stamp=datetime.fromtimestamp(boundary//10**9-1,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            return {'canonical':True,'signed_header':{'header':{'height':'12','time':stamp}}}

        def status(timeout):
            self.assertLessEqual(timeout,1)
            self.assertEqual(reconcile.call_count,2)
            self.assertFalse(self.calls)
            self.assertFalse(self.profile._lock._is_owned())
            self.assertFalse(controller._control._is_owned())
            self.assertFalse(controller._drain_lock._is_owned())
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            height,seconds=((12,-1),(13,0),(13,0),(14,0))[len(seen)]
            seen.append(height)
            if height==14:
                self.packet['state']['height']=13
                self.packet['state']['protocol']['economics']['next_epoch']=str(window['epoch']+1)
                self.packet['state']['protocol'].update(time_ns=str(boundary),work_anchor_height='12',work_anchor_root='b'*64)
            stamp=datetime.fromtimestamp(boundary//10**9+seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            if height==14:self.packet['signed_header']['header'].update(height='14',time=stamp)
            return {'catching_up':False,'latest_block_height':str(height),'latest_block_time':stamp}

        def wait(seconds):
            clock[0]+=seconds;wall[0]+=round(seconds*10**9)
            return bool(self.calls)

        with patch.object(node,'_work_head_observation',side_effect=status), \
                patch.object(node,'_rpc',side_effect=rpc), \
                patch.object(producer.time,'time_ns',side_effect=lambda:wall[0]), \
                patch.object(producer.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(self.engine,'reconcile',reconcile):
            controller._mine(self.key,8,False)
        self.assertEqual(seen,[12,13,13,14])
        self.assertEqual(predecessors,['12','12'])
        self.assertGreater(reconcile.call_count,2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_unsolved_core_waits_before_any_worker_key_or_signature(self):
        state=deepcopy(self.profile._meta['protocol_producer']);state['work'].pop(self.identifier)
        self.engine._save(state,lambda:self.profile._db.execute('DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        self.known_transition()
        with patch.object(producer.economy,'mine_work') as mine,patch.object(self.profile,'signers') as signers:
            result=self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        mine.assert_not_called();signers.assert_not_called()
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_closed_work_window_does_not_decode_an_authenticated_original_again(self):
        state=deepcopy(self.profile._meta['protocol_producer']);state['work'].pop(self.identifier)
        self.engine._save(state,lambda:self.profile._db.execute('DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        self.known_transition()
        with self.engine.verified_work_scope():
            self.engine._verified_original(self.identifier)
            with patch.object(producer,'unpack',wraps=producer.unpack) as decode:
                result=self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertFalse(any(call.args[0]==self.original for call in decode.call_args_list))
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_closed_window_defers_new_staging_but_keeps_existing_core_reconciliation(self):
        controller=self.controller()
        controller.node.work_budget=LiveWorkBudget(None)
        account=object()
        controller.accounts['LocalAccount']=account
        drain={'profile':'LocalAccount','scoped_account':account,'issued':{},
               'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS'}
        controller._drains[self.key]=drain
        controller._fill_drain.return_value={'state':'APPROVED_ACCOUNT_QUEUE_COMPLETE'}
        check=Mock()
        self.known_transition()

        wait=controller._prepare_mining_drain(self.key,check=check,registry_proof=self.packet,pending=())
        self.assertEqual(wait['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(wait['reason'],'CERTIFIED_ANCHOR_ADVANCE_PENDING')
        self.assertEqual(wait['wait_until_certificate_height'],42)
        self.assertEqual(drain['state'],wait['state'])
        controller._fill_drain.assert_not_called()
        check.assert_called_once()

        pending=self.engine.pending_broadcasts(self.key)
        self.assertEqual(pending,((self.identifier,'UNSENT'),))
        controller._prepare_mining_drain(self.key,check=check,registry_proof=self.packet,pending=pending)
        controller._fill_drain.assert_called_once()
        controller._fill_drain.reset_mock()

        self.fresh_window()
        controller._prepare_mining_drain(self.key,check=check,registry_proof=self.packet,pending=())
        controller._fill_drain.assert_called_once()
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.calls,[])

    def test_worker_authenticates_unsent_head_and_retained_work_before_live_reconciliation(self):
        controller=self.controller()
        order=[]
        authenticate=self.engine._verified_position
        retained=self.engine._retained_mining_work
        reconcile=self.engine.reconcile
        def prepare(identifier,check):
            order.append(('prepare',identifier))
            return authenticate(identifier,check)
        def read_retained(identifier,check):
            order.append(('retained',identifier))
            return retained(identifier,check)
        def read(key,**kwargs):
            order.append(('reconcile',key))
            return reconcile(key,**kwargs)
        with patch.object(self.engine,'_verified_position',side_effect=prepare), \
                patch.object(self.engine,'_retained_mining_work',side_effect=read_retained), \
                patch.object(self.engine,'reconcile',side_effect=read):
            self.run_ticks(controller,1,produce_empty=False)
        self.assertEqual(order[:3],[('prepare',self.identifier),('retained',self.identifier),('reconcile',self.key)])
        self.assertEqual(len(self.calls),1)

    def test_already_selected_head_reconciles_after_retained_preload_fails(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        controller=self.controller()
        with patch.object(self.engine,'_retained_mining_work',side_effect=TimeoutError) as preload, \
                patch.object(controller,'_wait_mining_retry',return_value=True):
            controller._mine(self.key,5,produce_empty=False)
        preload.assert_called_once()
        self.assertEqual(self.engine.pending_broadcasts(self.key),())
        self.assertEqual(self.calls,[])

    def test_retired_position_is_reused_only_with_same_protected_binding_and_native_process(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        self.assertIsNone(self.profile._db.execute('SELECT length(core) FROM protocol_cores WHERE identifier=?',
            (self.identifier,)).fetchone()[0])
        node=self.engine.node
        node._node={'process':object()}
        node.selected_verification=Mock(side_effect=ValueError('GG_VALIDATOR_QUERY_REJECTED'))
        node.original_core=Mock(return_value=self.original)
        with self.engine.verified_work_scope():
            self.engine._retained_mining_work(following)
            position=self.engine._verified_position(self.identifier)
        with self.engine.verified_work_scope():
            self.engine._retained_mining_work(following)
            self.assertIs(self.engine._verified_position(self.identifier),position)
        self.assertEqual(node.original_core.call_count,1)
        node._node['process']=object()
        with self.engine.verified_work_scope():
            self.assertEqual(self.engine._verified_position(self.identifier),position)
        self.assertEqual(node.original_core.call_count,2)
        self.profile._db.execute('UPDATE protocol_cores SET wire_hash=? WHERE identifier=?',
            ('0'*64,self.identifier))
        with self.engine.verified_work_scope():
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ORIGINAL_CHANGED'):
                self.engine._verified_position(self.identifier)
        self.assertEqual(node.original_core.call_count,3)
        self.assertEqual(self.calls,[])

    def test_authenticated_active_position_survives_certified_retirement_without_archive_fetch(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        node=self.engine.node
        node._node={'process':object()}
        node.original_core=Mock(side_effect=AssertionError('the retired prefix was already authenticated'))
        with self.engine.verified_work_scope():
            position=self.engine._verified_position(self.identifier)
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node.selected_verification=Mock(side_effect=ValueError('GG_VALIDATOR_QUERY_REJECTED'))
        with self.engine.verified_work_scope():
            self.assertIs(self.engine._verified_position(self.identifier),position)
            self.engine._retained_mining_work(following)
        node.original_core.assert_not_called()
        self.assertEqual(self.calls,[])

    def _retained_work_with_archived_prefix(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        context,retained=self.profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',
            (following,)).fetchone()
        self.assertEqual(producer.unpack(context)['prefix'],[self.identifier])
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        self.assertIsNone(self.profile._db.execute('SELECT length(core) FROM protocol_cores WHERE identifier=?',
            (self.identifier,)).fetchone()[0])

        body=producer.unpack(self.original)['body']
        block={'context':{'block_hash':self.identifier,'genesis_hash':body['genesis_hash'],
                         'source_hash':body['source_hash'],'order_index':'1'},
               'creator':{'key':body['producer_key'],'producer_index':-1,'parents':body['parents'],
                          'sequence':body['sequence'],'rank':body['rank']}}
        node=self.engine.node
        node.role='VALIDATOR';node._fault='';node._node={'process':object()};node.process_ready=lambda:True
        packet={**deepcopy(self.packet),'financial_block':deepcopy(block),'expected_financial_block':self.identifier}
        verified={'financial_block_verified':True,'financial_block':block}
        return following,retained,packet,verified

    def test_compact_archived_prefix_derives_the_same_retained_job_without_a_full_read(self):
        following,retained,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node
        node.selected_verification=Mock(return_value=(packet,verified))
        node.original_core=Mock(side_effect=AssertionError('certified prefix must use only the compact proof'))
        with self.engine.verified_work_scope():
            raw,job=self.engine._retained_mining_work(following)
        self.assertEqual(raw,retained)
        self.assertEqual(job,producer.unpack(retained)['work']['job'])
        node.selected_verification.assert_called_once_with('block',self.identifier)
        node.original_core.assert_not_called()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_reuses_the_proof_until_the_native_process_changes(self):
        following,retained,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node
        node.selected_verification=Mock(return_value=(packet,verified))
        node.original_core=Mock(side_effect=AssertionError('certified prefix must use the compact proof'))
        expected=(retained,producer.unpack(retained)['work']['job'])
        for _ in range(2):
            with self.engine.verified_work_scope():
                self.assertEqual(self.engine._retained_mining_work(following),expected)
        node.selected_verification.assert_called_once_with('block',self.identifier)
        node._node['process']=object()
        with self.engine.verified_work_scope():
            self.assertEqual(self.engine._retained_mining_work(following),expected)
        self.assertEqual(node.selected_verification.call_count,2)
        node.original_core.assert_not_called()
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_cannot_reuse_a_changed_protected_parent(self):
        following,_,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node
        node.selected_verification=Mock(return_value=(packet,verified))
        node.original_core=Mock(return_value=self.original)
        with self.engine.verified_work_scope():
            self.engine._retained_mining_work(following)
        self.profile._db.execute('UPDATE protocol_cores SET parent=? WHERE identifier=?',('0'*64,self.identifier))
        node.selected_verification.side_effect=TimeoutError()
        with self.engine.verified_work_scope(), self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):
            self.engine._retained_mining_work(following)
        node.selected_verification.assert_called_once_with('block',self.identifier)
        node.original_core.assert_not_called()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_does_not_replace_full_original_authentication(self):
        following,_,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node
        node.selected_verification=Mock(return_value=(packet,verified))
        node.original_core=Mock(return_value=self.original)
        with self.engine.verified_work_scope():
            self.engine._retained_mining_work(following)
        with self.engine.verified_work_scope():
            position=self.engine._verified_position(self.identifier)
        self.assertIs(type(position),producer.protocol._MiningPosition)
        node.original_core.assert_called_once()
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_rejects_a_proof_that_does_not_bind_to_the_protected_row(self):
        following,_,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node
        node.original_core=Mock(side_effect=AssertionError('a proof mismatch must not use the fallback'))
        cases=(('context','block_hash','0'*64),('context','genesis_hash','0'*64),
               ('context','source_hash','0'*64),('creator','key','0'*64),
               ('creator','sequence','2'),('creator','rank','2'),('creator','parents',['0'*64]))
        for section,field,value in cases:
            with self.subTest(field=field):
                wrong=deepcopy(verified)
                wrong['financial_block'][section][field]=value
                changed_packet={**packet,'financial_block':deepcopy(wrong['financial_block'])}
                with patch.object(node,'selected_verification',return_value=(changed_packet,wrong)) as proof, \
                        self.engine.verified_work_scope(), self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):
                    self.engine._retained_mining_work(following)
                proof.assert_called_once_with('block',self.identifier)
        node.original_core.assert_not_called()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_falls_back_to_the_bound_original_on_unavailable_proof(self):
        following,retained,_,_=self._retained_work_with_archived_prefix()
        node=self.engine.node
        for error in (TimeoutError(),ValueError('GG_VALIDATOR_QUERY_REJECTED')):
            with self.subTest(error=type(error).__name__):
                node._node={'process':object()}
                with patch.object(node,'selected_verification',side_effect=error) as proof, \
                        patch.object(node,'original_core',return_value=self.original) as original, \
                        self.engine.verified_work_scope():
                    raw,job=self.engine._retained_mining_work(following)
                proof.assert_called_once_with('block',self.identifier)
                original.assert_called_once()
                self.assertEqual(original.call_args.args,(self.identifier,))
                self.assertEqual(raw,retained)
                self.assertEqual(job,producer.unpack(retained)['work']['job'])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_rejects_an_sdk_verification_failure_without_fallback(self):
        following,_,_,_=self._retained_work_with_archived_prefix()
        node=self.engine.node
        with patch.object(node,'selected_verification',side_effect=ValueError('GG_FINANCIAL_BLOCK_PROOF')), \
                patch.object(node,'original_core') as original, self.engine.verified_work_scope(), \
                self.assertRaisesRegex(ValueError,'GG_FINANCIAL_BLOCK_PROOF'):
            self.engine._retained_mining_work(following)
        original.assert_not_called()
        self.assertEqual(self.calls,[])

    def test_compact_archived_prefix_cannot_cross_an_owned_process_replacement(self):
        following,_,packet,verified=self._retained_work_with_archived_prefix()
        node=self.engine.node

        def read_proof(kind,identifier):
            self.assertEqual((kind,identifier),('block',self.identifier))
            node._node['process']=object()
            return packet,verified

        with patch.object(node,'selected_verification',side_effect=read_proof), \
                patch.object(node,'original_core') as original, self.engine.verified_work_scope(), \
                self.assertRaisesRegex(ValueError,'GG_PROTOCOL_TARGET_STOPPED'):
            self.engine._retained_mining_work(following)
        original.assert_not_called()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_active_position_reuses_verification_across_scopes_after_rereading_bytes(self):
        node=self.engine.node
        node._node={'process':object()}
        with patch.object(producer,'decode_core',wraps=producer.decode_core) as decode, \
                patch.object(self.engine,'_checked_original_bytes',wraps=self.engine._checked_original_bytes) as read:
            with self.engine.verified_work_scope():
                position=self.engine._verified_position(self.identifier)
            with self.engine.verified_work_scope():
                self.assertIs(self.engine._verified_position(self.identifier),position)
            self.assertEqual(read.call_count,2)
            decode.assert_called_once()

            node._node={'process':object()}
            with self.engine.verified_work_scope():
                self.assertEqual(self.engine._verified_position(self.identifier),position)
            self.assertEqual(decode.call_count,2)
            changed=self.original[:-1]+b' '
            self.profile._db.execute('UPDATE protocol_cores SET core=? WHERE identifier=?',(changed,self.identifier))
            with self.engine.verified_work_scope(), self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ORIGINAL_CHANGED'):
                self.engine._verified_position(self.identifier)
            self.assertEqual(read.call_count,4)
            self.assertEqual(decode.call_count,2)
        self.assertEqual(self.calls,[])

    def test_archive_read_during_native_replacement_does_not_seed_new_process_cache(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node
        node._node={'process':object()}
        reads=[]
        def archived(identifier,*,check):
            self.assertEqual(identifier,self.identifier)
            reads.append(identifier)
            if len(reads)==1:node._node={'process':object()}
            return self.original
        node.original_core=archived
        for _ in range(3):
            with self.engine.verified_work_scope():
                self.engine._verified_position(self.identifier)
        self.assertEqual(len(reads),2)
        self.assertEqual(self.calls,[])

    def test_worker_refreshes_closed_head_before_deferring_the_exact_original(self):
        self.engine.node._node={'process':object()}
        self.known_transition('epoch')
        with self.engine.verified_work_scope():
            self.engine.reconcile(self.key)
            with patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                    patch.object(self.engine.node,'check_broadcast_ready',return_value=True) as live, \
                    patch.object(producer.economy,'mine_work') as solve:
                result=self.engine.mine(self.identifier,attempts=1)
        live.assert_not_called()
        reconcile.assert_called_once_with(self.key)
        solve.assert_not_called()
        self.assertEqual(result['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.calls,[])

    def test_unsent_core_waits_before_mining_when_its_bytes_cannot_fit_current_epoch(self):
        following=self.engine.produce(self.key,[])['block']
        original=self.engine.original(following)
        now=producer.time.time_ns()
        window=producer.assess_work_window(self.packet,self.pin,now_ns=now,submission=True)
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        reserve=min(3*10**9,period*10**9//3)
        late=window['epoch_end_ns']-reserve
        self.assertTrue(producer.assess_work_window(self.packet,self.pin,now_ns=late,submission=True)['ready'])
        self.engine.node.work_budget=budget=LiveWorkBudget(None)
        with patch.object(budget,'submission_transport_rate',return_value=4*4*((len(original)+2)//3)):
            producer.time.time_ns.return_value=late
            with patch.object(producer.economy,'mine_work') as mine, patch.object(self.profile,'signers') as signers:
                result=self.engine.mine(following,attempts=1)
            mine.assert_not_called();signers.assert_not_called()
            self.assertEqual(result['reason'],'EPOCH_HEADROOM')
            self.assertEqual(result['wait_after_certificate_height'],window['certificate_height'])
            self.assertEqual(self.calls,[])
            self.assertEqual(self.engine.original(following),original)
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),(following,'UNSENT')))
            producer.time.time_ns.return_value=now
            self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')

    def test_invalid_retained_crypto_is_terminal_before_any_wait_classification(self):
        self.corrupt_retained_signature();self.known_transition();markers=[]
        with patch.object(producer,'assess_work_window',wraps=producer.assess_work_window) as assess:
            with self.assertRaises(ValueError):self.engine.mine(self.identifier,attempts=1)
            for callback in (None,lambda:markers.append(True)):
                with self.assertRaises(ValueError):self.engine.submit_pending(self.key,before_broadcast=callback)
        assess.assert_not_called();self.assertEqual(markers,[]);self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_plain_submission_cannot_send_an_old_wrapper_in_a_fresh_new_context(self):
        self.known_transition();self.fresh_window()
        result=self.engine.submit_pending(self.key)
        self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
        self.assertEqual(result['blocks'],0);self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_finite_runtime_waits_then_mines_the_new_context_and_posts_once(self):
        self.known_transition();controller=self.controller()
        self.engine.mine=Mock(wraps=self.engine.mine)
        self.engine.submit_pending=Mock(wraps=self.engine.submit_pending)
        self.engine.produce=Mock(wraps=self.engine.produce)
        def wake(tick):
            if tick==2:self.fresh_window()
        self.run_ticks(controller,5,on_wait=wake)
        self.engine.mine.assert_called_once()
        self.engine.submit_pending.assert_called_once();self.engine.produce.assert_not_called()
        self.assertEqual(len(self.calls),1);self.assertEqual(controller._mine_error,'')
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_runtime_window_wait_keeps_its_original_finite_deadline(self):
        self.known_transition();controller=self.controller();clock=[100.];waits=[]
        def wait(seconds):
            waits.append(round(seconds,3));clock[0]+=seconds
            return False
        with patch.object(producer.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(self.engine,'submit_pending') as submit,patch.object(producer.economy,'mine_work') as mine:
            controller._mine(self.key,.6)
        self.assertEqual(waits,[.25,.25,.1]);submit.assert_not_called();mine.assert_not_called()
        self.assertEqual(controller._mine_wait,'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(controller._mine_error,'');self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_change_between_mine_and_submit_never_sends_the_retained_old_wrapper(self):
        controller=self.controller();mine=self.engine.mine
        def change(identifier,**options):
            result=mine(identifier,**options);self.known_transition();return result
        with patch.object(self.engine,'mine',side_effect=change),patch.object(self.engine,'submit_pending',wraps=self.engine.submit_pending) as submit:
            self.run_ticks(controller,3)
        submit.assert_called_once();self.assertEqual(self.calls,[])
        self.assertEqual(controller._mine_wait,'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(controller._mine_error,'')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_concurrent_waiters_leave_one_future_protected_attempt(self):
        second=self.bind(self.profile);self.known_transition()
        def race():
            barrier=threading.Barrier(2);outcomes=[]
            def submit(engine):
                barrier.wait()
                try:outcomes.append(engine.submit_pending(self.key)['state'])
                except ValueError as error:outcomes.append(str(error))
            threads=[threading.Thread(target=submit,args=(engine,)) for engine in (self.engine,second)]
            for thread in threads:thread.start()
            for thread in threads:thread.join(3)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
            return outcomes
        self.assertEqual(race(),['WAIT_FOR_CERTIFIED_WORK_WINDOW']*2)
        self.assertEqual(self.calls,[])
        self.fresh_window();self.engine.mine(self.identifier,attempts=1)
        self.assertCountEqual(race(),['MEMPOOL_ACCEPTED','GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED'])
        self.assertEqual(len(self.calls),1)

    def test_authenticated_multi_core_prefix_still_submits_one_batch(self):
        following=self.engine.produce(self.key,[])['block']
        self.engine.mine(following,attempts=1)
        result=self.engine.submit_pending(self.key)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(result['blocks'],2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
                         ((self.identifier,'ATTEMPTED'),(following,'ATTEMPTED')))

    def test_mined_work_preserves_the_authenticated_original_bytes(self):
        payments=producer.wire.decode_payment_document(originals(self.pin,count=2),self.pin)
        following=self.engine.produce(self.key,payments)['block']
        parse=producer.unpack
        with self.engine.verified_work_scope():
            self.engine._verified_position(following)
            original=self.engine.original(following)

            def unpack_other_records(raw):
                self.assertNotEqual(raw,original,'Mining should reuse the authenticated original bytes')
                return parse(raw)

            with patch.object(producer,'unpack',side_effect=unpack_other_records):
                result=self.engine.mine(following,attempts=1)
            self.assertEqual(result['state'],'DURABLE_NETWORK_WORK')
        retained,=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(following,)).fetchone()
        core=parse(original)
        self.assertEqual(retained,producer.pack({**core,'work':parse(retained)['work']}))
        verified,_=self.engine._verified_retained_work(following,retained)
        self.assertEqual(verified,core)
        self.assertEqual(self.calls,[])

    def test_protected_prefix_derives_the_same_job_after_one_core_authentication(self):
        following=self.engine.produce(self.key,[])['block']
        core=producer.unpack(self.engine.original(following))
        prefix=producer.unpack(self.engine.original(self.identifier))
        worker=self.profile.signers()[0].pubkey().hex()
        expected=producer.protocol.derive_block_job(core,self.packet,self.pin,self.key,worker,'f'*64,
            prefix=[prefix],binary=self.engine.node.binary,stamp=self.engine.node._stamp).document()
        with patch.object(producer,'decode_core',wraps=producer.decode_core) as authenticate:
            with self.engine.verified_work_scope():
                previous=self.engine._verified_position(self.identifier)
                for _ in range(3):
                    self.assertIs(self.engine._verified_position(self.identifier),previous)
                self.assertEqual(authenticate.call_count,1)
                position=self.engine._verified_position(following)
                actual=producer.protocol._derive_protected_block_job(position,self.packet,self.pin,worker,'f'*64,
                    prefix=[previous],verified_creator=self.record).document()
                self.assertEqual(actual,expected)
                self.assertEqual(authenticate.call_count,2)
            self.engine._verified_position(self.identifier)
            self.assertEqual(authenticate.call_count,3)

    def test_changed_original_bytes_invalidate_the_compact_position(self):
        with self.engine.verified_work_scope():
            self.engine._verified_position(self.identifier)
            original=self.engine.original(self.identifier)
            self.profile._db.execute('UPDATE protocol_cores SET core=? WHERE identifier=?',
                (original[:-1]+b' ',self.identifier))
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ORIGINAL_CHANGED'):
                self.engine._verified_position(self.identifier)
        self.assertEqual(self.calls,[])

    def test_worker_reuses_only_authenticated_work_and_checks_the_current_native_head(self):
        following=self.engine.produce(self.key,[])['block']
        self.engine.mine(following,attempts=1)
        controller=self.controller()
        self.engine.node._node={'process':object()}
        with patch.object(self.engine,'_verify_retained_solution',wraps=self.engine._verify_retained_solution) as verify, \
                patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                patch.object(self.engine.node,'check_broadcast_ready',return_value=True) as live:
            self.run_ticks(controller,1)
        self.assertEqual(verify.call_count,2)
        # Both retained cores reuse the iteration's one authenticated context.
        reconcile.assert_called_once_with(self.key)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(controller._mine_last_submission['blocks'],2)
        # The first two probes allow mining reuse. The last probe vetoes an expired
        # window after preparing the exact bytes and before the durable claim.
        self.assertEqual(live.call_count,4)
        first_mine,second_mine,submission_check,claim_check=live.call_args_list
        self.assertIs(first_mine.kwargs['expected_head'][0],self.engine.node._node)
        self.assertEqual(second_mine,first_mine)
        self.assertEqual(first_mine.kwargs['work_view'],submission_check.kwargs['work_view'])
        self.assertEqual(submission_check.kwargs['expected_head'],first_mine.kwargs['expected_head'])
        self.assertIn('work_view',submission_check.kwargs)
        self.assertEqual(claim_check.kwargs['expected_head'],first_mine.kwargs['expected_head'])
        self.assertIn('submission_window',claim_check.kwargs)
        self.assertIsNone(self.engine._work_verification)

    def test_work_context_mutation_cannot_hit_the_iteration_cache(self):
        with self.engine.verified_work_scope():
            self.engine.mine(self.identifier,attempts=1)
            packet=producer.unpack(self.engine._retained_work_context(self.identifier))
            packet['prefix']=['malformed']
            self.profile._db.execute('UPDATE protocol_work SET packet=? WHERE identifier=?',
                (producer.pack(packet),self.identifier))
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):
                self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_retained_wrapper_reuses_exact_protected_original_but_rejects_changed_core(self):
        self.engine.mine(self.identifier,attempts=1)
        retained,=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()
        with patch.object(producer,'decode_core',wraps=producer.decode_core) as decode:
            with self.engine.verified_work_scope():
                self.engine._verified_position(self.identifier)
                core,job=self.engine._verified_retained_work(self.identifier,retained)
                self.assertEqual(producer.core_id(core),self.identifier)
                self.assertEqual(job,producer.unpack(retained)['work']['job'])
                self.assertEqual(self.engine._checked_work_details(self.identifier,retained),(self.key,1,job))
                self.assertEqual(decode.call_count,1)
                forged=producer.unpack(retained)
                forged['work']['signature']='0'*128
                with self.assertRaisesRegex(ValueError,'GG_ED25519_SIGNATURE'):
                    self.engine._checked_work_details(self.identifier,producer.pack(forged))
                with self.assertRaisesRegex(ValueError,'GG_NODE_STORE_ENCODING'):
                    self.engine._checked_work_details(self.identifier,retained[:-1]+b' }')
                forged['signature']='0'*len(forged['signature'])
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):
                    self.engine._verified_retained_work(self.identifier,producer.pack(forged))
                self.assertEqual(decode.call_count,1)
            self.engine._verified_retained_work(self.identifier,retained)
            self.assertEqual(decode.call_count,2)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_changed_native_head_still_requires_fresh_reconciliation(self):
        self.engine.node._node={'process':object()}
        with self.engine.verified_work_scope():
            self.engine.mine(self.identifier,attempts=1)
            self.known_transition();self.fresh_window()
            with patch.object(self.engine.node,'check_broadcast_ready',return_value=False) as live, \
                    patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as verify:
                result=self.engine.submit_pending(self.key)
        live.assert_called_once()
        verify.assert_called_once()
        self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_worker_submits_only_ready_prefix_when_next_core_must_wait(self):
        following=self.engine.produce(self.key,[])['block']
        self.engine.mine(following,attempts=1)
        held=self.engine.original(following)
        mine=self.engine.mine
        controller=self.controller()

        def wait_on_second(identifier,**options):
            if identifier==following:
                return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'EPOCH_HEADROOM'}
            return mine(identifier,**options)

        with patch.object(self.engine,'mine',side_effect=wait_on_second):
            self.run_ticks(controller,4)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(controller._mine_last_submission['blocks'],1)
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(self.engine.pending_broadcasts(self.key),
                         ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        self.assertEqual(self.engine.original(following),held)


if __name__=='__main__':unittest.main()
