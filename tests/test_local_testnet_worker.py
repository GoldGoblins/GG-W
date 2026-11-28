"""Owned engine policy/lifecycle tests; native execution is deliberately fake.

Actual signed four-process acceptance belongs to the controller's live probe.
These tests cannot establish certificates or running network readiness.
"""
from contextlib import ExitStack,contextmanager
from copy import deepcopy
from pathlib import Path
import tempfile
import json
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_local_testnet_worker as worker
from backend.test_artifact_budget import ArtifactBudget


class FakeRuntime:
    made = []

    def __init__(self):
        self.index = len(self.made) % 4
        self.made.append(self)
        self.calls = []
        self._drain_lock = threading.RLock()
        self._view_lock = threading.RLock()
        self._control = threading.RLock()
        self.owner = SimpleNamespace(_lock=threading.RLock(), descriptor=lambda: {'public_keys':['owner','producer']})
        self.accounts = {f'LocalGov{chr(65+self.index)}':SimpleNamespace(public_address=lambda: f'account-{self.index}',
            next_batch_reference=lambda: {'number':'1'}, batch_count=lambda:0,_lock=threading.RLock())}
        self.producer = SimpleNamespace(mine=self.mine, submit_pending=self.submit,reconcile=self.reconcile)
        self.node = SimpleNamespace(selected_proof=lambda kind, selector: {
            'financial_receipt':{'receipt':{'leaf':{'outcome':'APPLIED'}}}, 'signed_header':{'commit':{'height':'12'}}})
        self.node.certified_state=lambda:{'state':{'protocol':{'time_ns':str(time.time_ns()),
            'economics':{'next_epoch':'0'},'work_anchor_height':'1','work_anchor_root':'c'*64,'work_target':'f'*64}},
            'signed_header':{'commit':{'height':'20'}}}
        self.running = False
        self.fail_close = False

    def dispatch(self, command, args):
        self.calls.append((command, args))
        if command == 'protocol.run':
            self.running = True
        if command == 'protocol.submit_account':
            return {'cores':[{'block':'a'*64}]}
        return {}

    def mine(self, block, *, attempts, check):
        check()
        self.calls.append(('bounded-work', attempts))
        return {'state':'DURABLE_NETWORK_WORK'}

    def submit(self, key, *, before_broadcast=None):
        if before_broadcast is not None:
            before_broadcast()
        self.calls.append(('broadcast', key))
        return {'state':'MEMPOOL_ACCEPTED'}

    def reconcile(self,key):
        self.calls.append(('reconcile',key))
        return {},{'sequence':'0'}

    def snapshot(self):
        return dict(state='RUNNING' if self.running else 'STOPPED', node_ready=self.running,
            consensus_signing=self.running, connection_state='CONNECTED' if self.running else 'UNOBSERVED',
            certificate_height=10 if self.running else None, certified_blocks=1, certified_transactions=0,
            certified_time_ns=str(time.time_ns()) if self.running else None,
            certificate_time_ns=str(time.time_ns()) if self.running else None,
            protocol_network={'last_error':''}, lan_setup={'active':self.running})

    def request_stop(self):
        self.calls.append(('stop-request', {}))

    def close(self):
        if self.fail_close:
            self.fail_close = False
            raise ValueError('GG_PROTOCOL_WORK_STOP_PENDING')
        self.running = False
        self.calls.append(('close', {}))


class FakePublisher:
    def __init__(self, root=None):
        self.closed = False
    def publish(self, view):
        pass
    def close(self):
        self.closed = True


class LocalTestnetWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-local-engine-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / 'network'
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for module, name in ((worker.owners,'owners'),(worker.validators,'validators'),(worker.accounts,'accounts')):
            self.stack.enter_context(patch.object(module, 'ROOT', self.root/'data'/name))
        self.stack.enter_context(patch.object(worker.native, 'TOOLS', self.root/'tools'))
        self.stack.enter_context(patch.object(worker.native, 'BINARY', self.root/'tools/node.exe'))
        self.validate = self.stack.enter_context(patch.object(worker.native, '_validate_binary_at', return_value=(1,1)))
        self.stack.enter_context(patch.object(worker, 'ProtocolRuntime', FakeRuntime))
        self.stack.enter_context(patch.object(worker, 'Publisher', FakePublisher))
        FakeRuntime.made = []
        self.engine = worker.LocalTestnetEngine(self.root, self.root/'tools', self.root/'observations')
        self.addCleanup(self.engine.close)

    def fixture(self):
        self.engine._manifest = dict(schema=worker.SCHEMA, environment='TESTNET',
            nodes=[dict(self.engine._names(i), plan=f'public/node-{i}/run.json', owner_port=17000+i*2,p2p_port=17001+i*2) for i in range(4)],
            files={}, chain_id='ggnet:'+'b'*24, genesis_hash='c'*64)
        self.stack.enter_context(patch.object(self.engine, 'prepare', return_value={'state':'PREPARED'}))
        self.stack.enter_context(patch.object(self.engine, '_validate_node_plan'))
        return self.engine.start()

    def test_construction_does_not_start_nodes_or_generate_ceremony(self):
        self.assertEqual(FakeRuntime.made, [])
        self.assertFalse((self.root/'public').exists())
        self.assertEqual(self.engine.status()['online'], 0)
        self.assertFalse(self.engine.status()['current_certificate_is_liveness'])

    def work_renew_bridge_fixture(self):
        from backend import gg_local_testnet as control
        self.fixture();runtime=self.engine.runtimes[0];node=runtime.node
        node.process_ready=lambda:True;node._node=object();node.anchor={'PUBLIC':'decoder policy seam'}
        runtime.owner.descriptor=lambda:{'public_keys':['PUBLIC-owner','PUBLIC-producer','PUBLIC-other-slot']}
        runtime.owner._db=SimpleNamespace(execute=lambda *args:SimpleNamespace(fetchone=lambda:('PUBLIC-producer',26,b'PUBLIC retained empty core')))
        runtime._relay_policy=None;runtime._mine_thread=None;runtime._work_renew_reviews={}
        @contextmanager
        def scope(node,check,**options):
            check();yield;check()
        runtime._producer_work_scope=scope
        core={'body':{'producer_key':'PUBLIC-producer','sequence':'26','payments':[]}}
        self.stack.enter_context(patch.object(worker,'decode_core',return_value=core))
        self.stack.enter_context(patch.object(worker,'core_id',return_value='a'*64))
        control.atomic_json(self.root/'owner.json',{'pid':worker.os.getpid(),'instance':'c'*32})
        candidate=SimpleNamespace(profile=runtime.owner,node=node)
        summary={'core_id':'a'*64,'payment_count':0,'sequence':'26'}
        review=SimpleNamespace(_profile=runtime.owner,_node=node,_epoch=node._node,summary=lambda:dict(summary))
        def dispatch(command,args):
            if command=='protocol.work_renew_review':
                runtime._work_renew_reviews['b'*32]=(candidate,review,0)
                return dict(summary,state='WORK_RENEWAL_REVIEW',review_id='b'*32,producer_slot=0)
            runtime._work_renew_reviews.pop(args['review_id'])
            return {'state':'CANCELLED'} if command=='protocol.work_renew_cancel' else dict(
                state='MEMPOOL_ACCEPTED',core_id='a'*64,broadcast_attempts=1,renewal_recorded=True)
        runtime.dispatch=Mock(side_effect=dispatch)
        return runtime,core

    def test_work_renew_bridge_routes_exact_empty_review_confirm_once_and_opaque_cancel(self):
        runtime,_=self.work_renew_bridge_fixture()
        values=dict(index=0,producer_slot=0,expected_core='a'*64,generation=0,owner_instance='c'*32)
        reviewed=self.engine.client_work_renew(mode='review',**values)
        self.assertEqual(reviewed['payment_count'],0);self.assertEqual(reviewed['sequence'],'26')
        result=self.engine.client_work_renew(mode='confirm',review_id='b'*32,attempts=1,**values)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(result['expected_core'],'a'*64)
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.engine.client_work_renew(mode='confirm',review_id='b'*32,attempts=1,**values)
        self.assertEqual(runtime.dispatch.call_count,2)
        self.engine.client_work_renew(mode='review',**values)
        runtime._relay_policy={'accept_accounts':True};runtime._mine_thread=SimpleNamespace(is_alive=lambda:True)
        self.engine.client_work_renew(mode='cancel',review_id='b'*32,**values)
        self.assertEqual(runtime.dispatch.call_args.args,('protocol.work_renew_cancel',{'review_id':'b'*32}))
        self.assertFalse(self.engine._probe_gate.locked());self.assertFalse(self.engine._client_running)
        self.assertFalse(any(call.args[0] in ('protocol.relay_start','protocol.producer_open','protocol.mine_start') for call in runtime.dispatch.call_args_list))

    def test_work_renew_bridge_rejects_foreign_core_slot_payment_or_active_queue_before_effect(self):
        runtime,core=self.work_renew_bridge_fixture()
        values=dict(index=0,mode='review',producer_slot=0,expected_core='a'*64,generation=0,owner_instance='c'*32)
        for change in ({'expected_core':'d'*64},{'producer_slot':1},{'owner_instance':'d'*32},{'generation':1}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.engine.client_work_renew(**{**values,**change})
        core['body']['payments']=[{'PUBLIC':'existing unrelated payment'}]
        with self.assertRaisesRegex(ValueError,'WORK_RENEW_TARGET'):self.engine.client_work_renew(**values)
        core['body']['payments']=[]
        for relay,miner in (({'accept_accounts':True},None),(None,SimpleNamespace(is_alive=lambda:True))):
            runtime._relay_policy=relay;runtime._mine_thread=miner
            with self.assertRaisesRegex(ValueError,'QUEUE_ACTIVE'):self.engine.client_work_renew(**values)
        runtime.dispatch.assert_not_called();self.assertFalse(self.engine._probe_gate.locked())

    def test_client_transfer_uses_existing_owned_runtime_and_keeps_observations_live(self):
        self.fixture();runtime=self.engine.runtimes[1]
        runtime.node.process_ready=lambda:True
        session=Mock()
        def transfer(selected,index,profile,recipient,amount,name,wait_ready,**options):
            self.assertIs(selected,runtime);self.assertEqual(index,1)
            self.assertEqual(profile,'LocalGovB');self.assertEqual(amount,100)
            self.assertEqual(name,'fresh-test')
            self.assertEqual(options['producer_slot'],0)
            self.assertTrue(self.engine._probe_gate.locked())
            self.engine._sampled=[0.0]*4
            self.assertEqual(self.engine.status()['online'],4)
            return {'state':'APPLIED'}
        session.transfer.side_effect=transfer
        self.engine._client_session=session
        self.assertEqual(self.engine.client_transfer(1,'0x'+'a'*64,'100','fresh-test'),{'state':'APPLIED'})
        self.assertFalse(self.engine._probe_gate.locked());self.assertFalse(self.engine._client_running)
        self.assertEqual(len(FakeRuntime.made),4)

    def test_client_transfer_forwards_only_the_selected_owned_slot(self):
        self.fixture();runtime=self.engine.runtimes[2];runtime.node.process_ready=lambda:True
        session=Mock();session.transfer.return_value={'state':'APPLIED'};self.engine._client_session=session
        self.assertEqual(self.engine.client_transfer(2,'0x'+'a'*64,'100','new-slot',producer_slot=1),{'state':'APPLIED'})
        self.assertIs(session.transfer.call_args.args[0],runtime)
        self.assertEqual(session.transfer.call_args.args[2],'LocalGovC')
        self.assertEqual(session.transfer.call_args.kwargs,{'timeout_seconds':45,'producer_slot':1})
        for slot in (True,False,-1,2,1.0,'1',None):
            with self.subTest(slot=slot),self.assertRaisesRegex(ValueError,'PRODUCER_SLOT'):
                self.engine.client_transfer(2,'0x'+'a'*64,'100','bad-slot',producer_slot=slot)
        self.assertEqual(session.transfer.call_count,1)
        self.assertFalse(self.engine._probe_gate.locked());self.assertFalse(self.engine._client_running)
        self.assertEqual(self.engine.client_transfer(2,'0x'+'a'*64,'100','reviewed-slot',producer_slot=1,
            expected_nonce='3',max_fee_atomic='511'),{'state':'APPLIED'})
        self.assertEqual(session.transfer.call_args.kwargs,{'timeout_seconds':45,'producer_slot':1,
            'expected_nonce':'3','max_fee_atomic':'511'})
        self.assertEqual(session.transfer.call_count,2)

    def test_client_controls_refuse_busy_or_missing_node_and_release_gate(self):
        self.engine._probe_gate.acquire()
        try:
            with self.assertRaisesRegex(ValueError,'OPERATION_BUSY'):
                self.engine.client_relay_start(0,'a'*64,18000)
        finally:self.engine._probe_gate.release()
        with self.assertRaisesRegex(ValueError,'NOT_READY'):
            self.engine.client_transfer(0,'0x'+'a'*64,'1','fresh-test')
        self.assertFalse(self.engine._probe_gate.locked());self.assertFalse(self.engine._client_running)
        for malformed in (True, 1.9, 1, '01', '1.0', '1000001'):
            with self.subTest(amount=malformed), self.assertRaisesRegex(ValueError,'TRANSFER_ARGUMENTS'):
                self.engine.client_transfer(0,'0x'+'a'*64,malformed,'fresh-test')

    def test_client_miner_duration_is_local_and_finite(self):
        self.fixture();runtime=self.engine.runtimes[0];runtime.node.process_ready=lambda:True
        self.engine.client_mine_start(0,duration_seconds=30)
        self.assertEqual(runtime.calls[-1],('protocol.mine_start',{'producer_slot':0,
            'duration_seconds':30}))
        with self.assertRaisesRegex(ValueError,'DURATION'):
            self.engine.client_mine_start(0,duration_seconds=121)

    def test_recovery_wrappers_use_only_manifest_owned_profile_and_release_work_gate(self):
        self.fixture();runtime=self.engine.runtimes[2];runtime.node.process_ready=lambda:True
        session=Mock();session.cancel_pending.return_value={'state':'NONCE_CANCELLED'}
        self.engine._recovery_session=session
        value=self.engine.recovery_cancel(2,'a'*64,'cancel-c')
        self.assertEqual(value,{'state':'NONCE_CANCELLED'})
        session.cancel_pending.assert_called_once_with(runtime,2,'LocalGovC',journal_sha256='a'*64,
            request_name='cancel-c',max_fee_atomic='1000000',timeout_seconds=45)
        session.register_slot.side_effect=ValueError('GG_TESTNET_RECOVERY_UNKNOWN')
        with self.assertRaisesRegex(ValueError,'RECOVERY_UNKNOWN'):
            self.engine.recovery_register(2,'cancel-c','register-c')
        self.assertFalse(self.engine._probe_gate.locked());self.assertFalse(self.engine._client_running)
        session.register_slot.assert_called_once_with(runtime,2,'LocalGovC',cancel_request_name='cancel-c',
            producer_slot=1,request_name='register-c',max_fee_atomic='1000000',timeout_seconds=45)

    def test_owned_visualization_keeps_one_native_replica_and_preserves_it_after_stop(self):
        original = FakeRuntime.snapshot
        def observed(runtime):
            value = original(runtime)
            value.update(mode='FINANCIAL_SDK_CERTIFIED_VIEW',environment='TESTNET',
                genesis_hash='c'*64,chain_id='ggnet:'+'b'*24,network_id='d'*64,
                node_key=str(runtime.index+1)*64,state_root='e'*64,
                certified_transactions=runtime.index+60,
                block_graph={'blocks':[{'hash':str(runtime.index+1)*64}],'edges':[],'stale':False},
                dag_proofs={'proven_blocks':[{'hash':str(runtime.index+1)*64}]},
                lan={'scope':'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE','label':'Node '+chr(65+runtime.index)},
                protocol_network={'mode':'LOCAL_ACCEPTANCE','source_profile':'Node'+chr(65+runtime.index)})
            return value
        with patch.object(FakeRuntime,'snapshot',observed):
            self.fixture()
            path = self.root/'dag-visualization.json'
            self.assertTrue(path.is_file())
            before = path.read_bytes()
            saved = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(saved['body']['certified_transactions'],62)
            self.assertEqual(saved['body']['protocol_network']['local_testnet']['node_index'],2)
            self.assertEqual(saved['body']['block_graph']['blocks'],[{'hash':'3'*64}])
            self.assertEqual(saved['body']['dag_proofs']['proven_blocks'],[{'hash':'3'*64}])
            self.engine.stop()
        self.assertEqual(path.read_bytes(),before)

    def test_payment_visualization_uses_only_matching_sdk_selected_summary_and_never_submits(self):
        self.fixture();runtime = self.engine.runtimes[2]
        packet = {'genesis_hash':'c'*64,'financial_block':{'context':{'block_hash':'a'*64}}}
        runtime.node.anchor = {'genesis_hash':'c'*64}
        runtime.node.selected_proof = Mock(return_value=packet)
        runtime._remember_block = Mock()
        calls = deepcopy(runtime.calls)
        self.engine._observe_payment_core(runtime,'a'*64)
        runtime.node.selected_proof.assert_called_once_with('block','a'*64)
        runtime._remember_block.assert_called_once_with(packet)
        self.assertEqual(runtime.calls,calls)
        self.assertEqual(self.engine._visualization_warnings[2],'')
        for invalid in ({'genesis_hash':'d'*64,'financial_block':{'context':{'block_hash':'a'*64}}},
                        {'genesis_hash':'c'*64,'financial_block':{'context':{'block_hash':'b'*64}}}):
            runtime._remember_block.reset_mock();runtime.node.selected_proof.return_value = invalid
            self.engine._observe_payment_core(runtime,'a'*64)
            runtime._remember_block.assert_not_called()
            self.assertEqual(self.engine._visualization_warnings[2],'GG_LOCAL_TESTNET_VISUAL_CORE_UNAVAILABLE')
        runtime.node.selected_proof.side_effect = ValueError('GG_PROTOCOL_READ_FAILED')
        self.engine._observe_payment_core(runtime,'a'*64)
        self.assertEqual(runtime.calls,calls)

    def test_helper_cannot_open_profiles_outside_its_owned_root(self):
        with patch.object(worker.owners, 'ROOT', self.budget.path/'other-user'):
            with self.assertRaisesRegex(ValueError, 'ROOT_OUTSIDE_OWNER'):
                worker.LocalTestnetEngine(self.root, self.root/'tools')
        self.assertEqual(FakeRuntime.made, [])

    def test_start_reuses_existing_runtimes_and_stop_preserves_root(self):
        state = self.fixture()
        self.assertEqual(state['state'], 'RUNNING')
        self.assertEqual(state['online'], 4)
        self.engine.start()
        self.assertEqual(len(FakeRuntime.made), 4)
        self.assertEqual(self.engine.stop()['state'], 'STOPPED')
        self.assertTrue(self.root.is_dir())
        self.assertEqual(self.engine.runtimes, [None]*4)

    def test_stop_pending_retains_ownership_until_retry(self):
        self.fixture()
        first = self.engine.runtimes[0]
        first.fail_close = True
        self.assertEqual(self.engine.stop()['state'], 'STOP_PENDING')
        self.assertIs(self.engine.runtimes[0], first)
        with self.assertRaisesRegex(ValueError, 'STOP_PENDING'):
            self.engine.start()
        self.assertEqual(self.engine.stop()['state'], 'STOPPED')
        self.assertIsNone(self.engine.runtimes[0])

    def test_one_validator_restart_leaves_other_three_owned(self):
        self.fixture()
        original = list(self.engine.runtimes)
        self.engine.stop_node(3)
        self.assertEqual(self.engine.runtimes[:3], original[:3])
        self.engine.resume_node(3)
        self.assertEqual(self.engine.runtimes[:3], original[:3])
        self.assertIsNot(self.engine.runtimes[3], original[3])

    def test_three_validators_degrade_health_without_changing_four_member_committee(self):
        self.fixture()
        value = self.engine.stop_node(3)
        self.assertEqual(value['state'], 'DEGRADED')
        self.assertEqual(value['online'], 3)
        self.assertEqual(value['validators'], 4)
        self.assertEqual(value['certified'], 3)
        self.assertEqual(value['nodes'][3]['state'], 'STOPPED')
        self.assertIsNone(value['nodes'][3]['certificate_height'])
        self.assertEqual(value['nodes'][3]['historical_certificate_height'], 10)
        self.engine.stop_node(2)
        self.assertEqual(self.engine.status()['state'], 'WAITING_FOR_QUORUM')
        with self.assertRaisesRegex(ValueError, 'NOT_READY'):
            self.engine.probe_transfer()
        self.assertFalse((self.root/'probe.json').exists())

    def test_status_does_not_wait_for_probe_or_busy_snapshot(self):
        self.fixture()
        self.engine._probe_gate.acquire()
        self.engine._probe_running = True
        try:
            for runtime in self.engine.runtimes:
                runtime.snapshot = lambda: self.fail('status entered probing runtime')
            began = time.monotonic()
            status = self.engine.status()
            self.assertLess(time.monotonic()-began, .1)
            self.assertTrue(status['probing'])
        finally:
            self.engine._probe_running = False
            self.engine._probe_gate.release()

    def test_live_status_samples_healthy_nodes_without_waiting_for_busy_producer_c(self):
        self.fixture()
        runtime=self.engine.runtimes[2]
        held=threading.Event();release=threading.Event()
        def hold_producer():
            with runtime._drain_lock:
                held.set();release.wait(2)
        thread=threading.Thread(target=hold_producer)
        thread.start()
        self.assertTrue(held.wait(1))
        self.engine._probe_gate.acquire()
        self.engine._live_running=True
        self.engine._sampled=[time.monotonic()-6]*4
        try:
            with patch.object(runtime,'snapshot',side_effect=AssertionError('busy C sampled')), \
                    patch.object(self.engine._publishers[2],'publish') as busy_publish, \
                    patch.object(self.engine._publishers[0],'publish') as healthy_publish:
                began=time.monotonic()
                value=self.engine.status()
                self.assertLess(time.monotonic()-began,.1)
            self.assertEqual(value['state'],'DEGRADED')
            self.assertEqual(value['online'],3)
            self.assertEqual(value['certified'],3)
            self.assertFalse(value['nodes'][2]['ready'])
            self.assertTrue(all(value['nodes'][i]['ready'] for i in (0,1,3)))
            self.assertTrue(all(row['observation_age_s']>=0 for row in value['nodes']))
            busy_publish.assert_not_called()
            healthy_publish.assert_called_once()
        finally:
            self.engine._live_running=False
            self.engine._probe_gate.release()
            release.set();thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_status_clamps_subsample_monotonic_rounding_to_zero(self):
        self.fixture()
        def sample(index,runtime):
            self.engine._sampled[index]=time.monotonic()+.001
        with patch.object(self.engine,'_sample',side_effect=sample):
            value=self.engine.status()
        self.assertTrue(all(row['observation_age_s']==0 for row in value['nodes']))
        self.assertEqual(value['online'],4)

    def test_status_exposes_only_safe_startup_failure_metadata_and_marks_cached_observation(self):
        self.fixture()
        runtime=self.engine.runtimes[0];runtime.node._node={'process':None}
        runtime.node._recovery_failure_record=(runtime.node._node,dict(exception_class='PermissionError',
            source='gg_protected_restore.py:owned_start:402',errno=13,winerror=10013,
            failed_phase='SDK_START',work_done='9007199254740993',processed_height='10269',
            last_error='GG_OWNED_RECOVERY_FAILED',bootstrap='PRIVATE',attempt='PRIVATE'))
        original=runtime.snapshot
        runtime.snapshot=lambda:dict(original(),protocol_network={'last_error':'',
            'recovery_startup':dict(phase='FAILED',work_done='9007199254740993',processed_height='10269',
                verified_through=None,last_error='GG_OWNED_RECOVERY_FAILED',secret='PRIVATE',attempt='PRIVATE')})
        value=self.engine.status()['nodes'][0]['startup']
        self.assertEqual(value['phase'],'FAILED')
        self.assertTrue(value['observation_current'])
        self.assertEqual(value['failure']['exception_class'],'PermissionError')
        self.assertEqual(value['failure']['errno'],13)
        self.assertEqual(value['failure']['processed_height'],'10269')
        self.assertNotIn('PRIVATE',str(value))
        self.engine._sampled=[time.monotonic()-6]*4
        with self.engine._probe_gate:
            cached=self.engine.status()['nodes'][0]['startup']
        self.assertFalse(cached['observation_current'])
        self.assertFalse(self.engine._startup_view(dict(phase='FAILED',work_done=True,
            processed_height='01',verified_through=str(2**63),last_error='GG_Å'),True).get('last_error'))

    def test_observation_file_permission_race_is_soft_and_clears_after_publish(self):
        self.fixture()
        original=list(self.engine.runtimes)
        with patch.object(self.engine._publishers[0],'publish',side_effect=[PermissionError('file shared'),None]):
            busy=self.engine.status()
            self.assertEqual(busy['state'],'RUNNING')
            self.assertEqual(busy['nodes'][0]['observation_warning'],'GG_LOCAL_TESTNET_OBSERVATION_BUSY')
            self.assertEqual(busy['last_error'],'')
            self.assertEqual(self.engine.runtimes,original)
            self.assertEqual(self.engine.status()['nodes'][0]['observation_warning'],'')

    def test_observation_schema_failure_remains_fatal(self):
        self.fixture()
        with patch.object(self.engine._publishers[0],'publish',side_effect=ValueError('GG_OBSERVATION_SCHEMA')):
            with self.assertRaisesRegex(ValueError,'GG_OBSERVATION_SCHEMA'):self.engine.status()

    def test_stale_cached_view_cannot_refresh_publisher_timestamp_or_live_flags(self):
        self.fixture()
        self.engine._probe_gate.acquire()
        self.engine._sampled=[time.monotonic()-6]*4
        publisher=self.engine._publishers[0]
        try:
            with patch.object(publisher,'publish') as publish:
                state=self.engine.status()
                self.assertFalse(state['nodes'][0]['ready'])
                self.assertFalse(state['nodes'][0]['consensus_signing'])
                self.assertIsNone(state['nodes'][0]['certificate_height'])
                publish.assert_not_called()
        finally:
            self.engine._probe_gate.release()
        with patch.object(publisher,'publish') as publish:
            state=self.engine.status()
            self.assertTrue(state['nodes'][0]['ready'])
            self.assertTrue(state['nodes'][0]['consensus_signing'])
            publish.assert_called_once()
            self.assertTrue(publish.call_args.args[0]['node_ready'])

    def test_historical_header_with_fresh_poll_and_state_cannot_publish_readiness(self):
        self.fixture()
        for runtime in self.engine.runtimes:
            original=runtime.snapshot
            runtime.snapshot=lambda original=original:dict(original(),certificate_time_ns=str(time.time_ns()-3600*10**9))
        with patch.object(self.engine._publishers[0],'publish') as publish:
            value=self.engine.status()
        self.assertEqual(value['state'],'STARTING')
        self.assertTrue(value['nodes'][0]['process_ready'])
        self.assertFalse(value['nodes'][0]['clock_current'])
        self.assertFalse(value['nodes'][0]['ready'])
        self.assertFalse(value['nodes'][0]['consensus_signing'])
        self.assertIsNone(value['nodes'][0]['certificate_height'])
        self.assertEqual(value['nodes'][0]['historical_certificate_height'],10)
        publish.assert_not_called()

    def test_fresh_header_keeps_older_state_clock_separate_from_health(self):
        self.fixture()
        state_clock=str(time.time_ns()-3600*10**9)
        for runtime in self.engine.runtimes:
            original=runtime.snapshot
            runtime.snapshot=lambda original=original:dict(original(),certified_time_ns=state_clock)
        with patch.object(self.engine._publishers[0],'publish') as publish:
            value=self.engine.status()
        self.assertEqual(value['state'],'RUNNING')
        self.assertTrue(value['nodes'][0]['clock_current'])
        self.assertTrue(value['nodes'][0]['ready'])
        self.assertEqual(value['nodes'][0]['certified_time_ns'],state_clock)
        self.assertNotEqual(value['nodes'][0]['certificate_time_ns'],state_clock)
        self.assertEqual(publish.call_args.args[0]['certified_time_ns'],state_clock)

    def test_managed_host_header_freshness_keeps_contact_and_node_epoch_guards(self):
        self.fixture();runtime=self.engine.runtimes[2];node=runtime.node
        node._node=object();node.role='VALIDATOR';node.process_ready=lambda:True
        runtime._verified_node=node;runtime._verified_epoch=node._node;runtime.active=True
        view=self.engine._views[2]
        view.update(certified_time_ns=str(time.time_ns()-60*10**9),network_contact_at=time.time())
        source=dict(genesis_hash=self.engine._manifest['genesis_hash'],node_key='d'*64,
            owner_profile='LocalOwnerC',native_profile='LocalValidatorC')
        with patch.object(self.engine,'_client_runtime',return_value=runtime), \
                patch.object(self.engine,'_host_source',return_value=source):
            current=self.engine._managed_host()['snapshot']
            self.assertTrue(current['node_ready'])
            self.assertEqual(current['certified_time_ns'],view['certified_time_ns'])
            self.assertEqual(current['certificate_time_ns'],view['certificate_time_ns'])
            for field,invalid in (('certificate_time_ns',str(time.time_ns()-60*10**9)),
                                  ('certificate_time_ns',None),('network_contact_at',time.time()-6)):
                previous=view[field];view[field]=invalid
                self.assertFalse(self.engine._managed_host()['snapshot']['node_ready'])
                view[field]=previous
            runtime._verified_epoch=object()
            self.assertFalse(self.engine._managed_host()['snapshot']['node_ready'])

    def test_probe_signs_one_intent_then_does_only_bounded_work(self):
        self.fixture()
        samples = iter([dict(nonce=0,balance=10000000,certificate_height=5),
            dict(nonce=0,balance=20000000,certificate_height=5),
            dict(nonce=0,balance=10000000,certificate_height=5),
            dict(nonce=1,balance=8999900,certificate_height=10),
            dict(nonce=0,balance=21000000,certificate_height=10)])
        with patch.object(self.engine, '_account_proof', side_effect=lambda *args: next(samples)), \
                patch.object(self.engine, '_signed_probe_payment', return_value=([{'body':{}}],b'original','1')):
            result = self.engine.probe_transfer()
        self.assertEqual(result['state'], 'VERIFIED')
        self.assertEqual(result['mining_mode'], 'BOUNDED_TRANSFER_PROOF')
        calls = self.engine.runtimes[0].calls
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in calls), 1)
        self.assertEqual([value for command,value in calls if command=='bounded-work'], [1])
        self.assertFalse(any(command=='protocol.mine_start' for command,_ in calls))
        self.assertEqual(result['receipt_outcome'], 'APPLIED')
        self.assertFalse(result['transport_ack_is_execution'])
        self.assertEqual(result['account_batch_number'], '1')
        self.assertIn('signed_document_hash', result)

    def test_existing_verified_probe_requires_fresh_proofs_without_second_payment(self):
        self.fixture()
        old = dict(schema=worker.PROBE_SCHEMA,state='VERIFIED',block='a'*64,genesis_hash=self.engine._manifest['genesis_hash'],
            after_sender=dict(nonce=1,balance=9,certificate_height=8), after_recipient=dict(nonce=0,balance=11,certificate_height=8))
        self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[dict(old['after_sender'],certificate_height=12),dict(old['after_recipient'],certificate_height=12)]):
            result=self.engine.probe_transfer()
        self.assertTrue(result['revalidated_after_resume'])
        self.assertFalse(result['repeated_payment'])
        self.assertFalse(any(command=='protocol.account_sign' for command,_ in self.engine.runtimes[0].calls))

    def pending_record(self):
        return dict(schema=worker.PROBE_SCHEMA,state='IN_PROGRESS',genesis_hash=self.engine._manifest['genesis_hash'],
            amount_atomic=str(worker.AMOUNT),payments=1,
            before_sender=dict(nonce=0,balance=10000000,certificate_height=5),
            before_recipient=dict(nonce=0,balance=20000000,certificate_height=5))

    def test_interrupted_unsigned_probe_is_evidence_only_and_never_re_signed(self):
        self.fixture()
        old=self.pending_record();self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[old['before_sender'],old['before_recipient']]):
            result=self.engine.probe_transfer()
        self.assertEqual(result['state'],'UNSIGNED_INTENT_PRESERVED')
        self.assertTrue(result['review_required'])
        self.assertFalse(result['payment_executed'])
        self.assertEqual(worker.setup.read_public(str(self.root/'probe.json')),old)
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work')
            for command,_ in self.engine.runtimes[0].calls))

    def test_interrupted_applied_probe_revalidates_exact_original_without_rebroadcast(self):
        self.fixture()
        old=self.pending_record();self.engine._write_probe(old)
        after_sender=dict(nonce=1,balance=8999900,certificate_height=12)
        after_recipient=dict(nonce=0,balance=21000000,certificate_height=12)
        with patch.object(self.engine,'_account_proof',side_effect=[after_sender,after_recipient,after_sender,after_sender,after_recipient]), \
                patch.object(self.engine,'_signed_probe_payment',return_value=([{'body':{}}],b'original','1')), \
                patch.object(self.engine,'_existing_probe_core',return_value='a'*64):
            result=self.engine.probe_transfer()
        self.assertEqual(result['state'],'VERIFIED')
        self.assertTrue(result['recovered_existing_intent'])
        self.assertFalse(result['new_signature_created'])
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work','broadcast')
            for command,_ in self.engine.runtimes[0].calls))

    def test_known_unsent_pending_probe_posts_its_first_attempt_only(self):
        self.fixture()
        old=dict(self.pending_record(),submission_attempted=False,broadcast_attempts=0);self.engine._write_probe(old)
        after_sender=dict(nonce=1,balance=8999900,certificate_height=12)
        after_recipient=dict(nonce=0,balance=21000000,certificate_height=12)
        with patch.object(self.engine,'_account_proof',side_effect=[old['before_sender'],old['before_recipient'],old['before_sender'],after_sender,after_recipient]), \
                patch.object(self.engine,'_signed_probe_payment',return_value=([{'body':{}}],b'original','1')), \
                patch.object(self.engine,'_existing_probe_core',return_value='a'*64):
            result=self.engine.probe_transfer()
        self.assertTrue(result['recovered_existing_intent'])
        self.assertEqual(result['block'],'a'*64)
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account')
            for command,_ in self.engine.runtimes[0].calls))
        self.assertEqual([value for command,value in self.engine.runtimes[0].calls if command=='bounded-work'],[1])

    def test_legacy_pending_probe_without_attempt_markers_is_never_resubmitted(self):
        self.fixture();runtime=self.engine.runtimes[0]
        old=self.pending_record();self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[old['before_sender'],old['before_recipient'],old['before_sender']]), \
                patch.object(self.engine,'_signed_probe_payment',return_value=([{'body':{}}],b'original','1')), \
                patch.object(self.engine,'_existing_probe_core',return_value='a'*64):
            with self.assertRaisesRegex(ValueError,'DUPLICATE_SUBMISSION_FORBIDDEN'):
                self.engine.probe_transfer()
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work','broadcast')
                             for command,_ in runtime.calls))
        self.assertNotIn('broadcast_attempts',worker.setup.read_public(str(self.root/'probe.json')))

    def test_probe_durable_marker_failure_prevents_transport(self):
        self.fixture();runtime=self.engine.runtimes[0]
        record=dict(self.pending_record(),submission_attempted=False,broadcast_attempts=0)
        self.engine._write_probe(record);before=(self.root/'probe.json').read_bytes()
        self.engine._probe_deadline=time.monotonic()+45
        original=self.engine._write_probe
        def write(value):
            if value.get('submission_attempted'):raise OSError('synthetic owned disk failure')
            original(value)
        with patch.object(self.engine,'_write_probe',side_effect=write), \
                patch.object(self.engine,'_account_proof',return_value=record['before_sender']):
            with self.assertRaises(OSError):
                self.engine._finish_probe(runtime,'account-0','account-1',record,'a'*64)
        self.assertEqual((self.root/'probe.json').read_bytes(),before)
        self.assertFalse(any(command=='broadcast' for command,_ in runtime.calls))

    def test_probe_rejected_first_submission_cannot_trigger_another_attempt(self):
        self.fixture();runtime=self.engine.runtimes[0]
        record=dict(self.pending_record(),submission_attempted=False,broadcast_attempts=0)
        self.engine._write_probe(record);self.engine._probe_deadline=time.monotonic()+45
        def reject(key,*,before_broadcast):
            before_broadcast();runtime.calls.append(('broadcast',key))
            return dict(state='MEMPOOL_REJECTED',mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')
        with patch.object(runtime.producer,'submit_pending',side_effect=reject), \
                patch.object(self.engine,'_account_proof',return_value=record['before_sender']):
            with self.assertRaisesRegex(ValueError,'TRANSFER_REJECTED'):
                self.engine._finish_probe(runtime,'account-0','account-1',record,'a'*64)
            durable=worker.setup.read_public(str(self.root/'probe.json'))
            with self.assertRaisesRegex(ValueError,'DUPLICATE_SUBMISSION_FORBIDDEN'):
                self.engine._finish_probe(runtime,'account-0','account-1',durable,'a'*64,recovering=True)
        self.assertEqual(durable['broadcast_attempts'],1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)

    def test_signed_original_without_identified_core_cannot_create_another_core(self):
        self.fixture()
        old=self.pending_record();self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[old['before_sender'],old['before_recipient']]), \
                patch.object(self.engine,'_signed_probe_payment',return_value=([{'body':{}}],b'original','1')), \
                patch.object(self.engine,'_existing_probe_core',side_effect=ValueError('GG_LOCAL_TESTNET_PROBE_CORE_NOT_IDENTIFIED')):
            with self.assertRaisesRegex(ValueError,'CORE_NOT_IDENTIFIED'):self.engine.probe_transfer()
        self.assertEqual(worker.setup.read_public(str(self.root/'probe.json'))['state'],'INCOMPLETE')
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work','broadcast')
            for command,_ in self.engine.runtimes[0].calls))

    def test_recovery_authenticates_retained_signature_and_rejects_changed_amount(self):
        self.fixture()
        runtime=self.engine.runtimes[0]
        runtime.node.anchor={'genesis_hash':self.engine._manifest['genesis_hash']}
        account=runtime.accounts['LocalGovA']
        account.batch_count=lambda:1
        account.original=lambda number:b'retained-public-original'
        payment={'body':{'sender':'account-0','recipient':'account-1','amount_atomic':str(worker.AMOUNT),'nonce':'0'}}
        with patch.object(worker.wire,'decode_payment_document',return_value=[payment]) as authenticate:
            result=self.engine._signed_probe_payment(runtime,'LocalGovA','account-0','account-1',self.pending_record())
            self.assertEqual(result[2],'1')
            authenticate.assert_called_once_with(b'retained-public-original',runtime.node.anchor)
            payment['body']['amount_atomic']='2'
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.engine._signed_probe_payment(runtime,'LocalGovA','account-0','account-1',self.pending_record())

    def test_recovery_rejects_unrelated_active_core_before_any_broadcast(self):
        self.fixture()
        runtime=self.engine.runtimes[0]
        runtime.node.anchor={}
        runtime.owner._db=SimpleNamespace(execute=lambda *args:[('a'*64,True),('b'*64,True)])
        runtime.producer.original=lambda identifier:identifier.encode()
        payment=[{'body':{'nonce':'0'}}]
        with patch.object(worker,'decode_core',side_effect=[{'body':{'producer_key':'producer','payments':payment}},
                {'body':{'producer_key':'producer','payments':[]}}]):
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.engine._existing_probe_core(runtime,payment,self.pending_record())
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work','broadcast')
            for command,_ in runtime.calls))

    def test_recovery_does_not_label_missing_committed_original_unsigned(self):
        self.fixture()
        runtime=self.engine.runtimes[0]
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
            self.engine._signed_probe_payment(runtime,'LocalGovA','account-0','account-1',
                dict(self.pending_record(),state='SIGNED',signed_document_hash='a'*64))

    def test_changed_resumed_account_or_incomplete_probe_is_not_replayed(self):
        self.fixture()
        old = dict(schema=worker.PROBE_SCHEMA,state='VERIFIED',genesis_hash=self.engine._manifest['genesis_hash'],
            after_sender=dict(nonce=1,balance=9,certificate_height=8),after_recipient=dict(nonce=0,balance=11,certificate_height=8))
        self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[dict(old['after_sender'],nonce=0),old['after_recipient']]):
            with self.assertRaisesRegex(ValueError,'STATE_CHANGED'):self.engine.probe_transfer()
        self.engine._write_probe(dict(old,state='INCOMPLETE'))
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):self.engine.probe_transfer()
        self.assertFalse(any(command=='protocol.account_sign' for command,_ in self.engine.runtimes[0].calls))

    def test_preparation_rejects_partial_public_state_without_reset(self):
        (self.root/'public').mkdir()
        sentinel=self.root/'public/preserve.txt';sentinel.write_text('preserve')
        with self.assertRaisesRegex(ValueError,'PREPARE_INCOMPLETE'):self.engine.prepare()
        self.assertEqual(sentinel.read_text(),'preserve')
        self.assertEqual(FakeRuntime.made,[])

    def test_manifest_reload_checks_public_files_and_does_not_create_new_profiles(self):
        public=self.root/'public';public.mkdir()
        pin=dict(genesis_hash='c'*64,genesis={'chain_id':'ggnet:'+'b'*24})
        worker.setup.write_public(str(public/'pin.json'),pin)
        manifest=dict(schema=worker.SCHEMA,environment='TESTNET',nodes=[dict(self.engine._names(i),
            plan=f'public/node-{i}/run.json',owner_port=17000+i*2,p2p_port=17001+i*2) for i in range(4)],
            files=self.engine._inventory(),genesis_hash=pin['genesis_hash'],chain_id=pin['genesis']['chain_id'])
        worker.setup.write_public(str(self.engine.manifest_path),manifest)
        with patch.object(worker.protocol,'validate_pin',return_value=pin), \
                patch.object(self.engine,'_validate_local_topology'):
            self.engine.prepare()
            self.assertEqual(FakeRuntime.made,[])
            (public/'pin.json').write_text('altered')
            with self.assertRaisesRegex(ValueError,'TOPOLOGY_CHANGED'):self.engine.prepare()

    def semantic_fixture(self):
        """Fake crypto adapter; exercise real loopback/startup semantic checks."""
        public=self.root/'public';public.mkdir()
        rows=[dict(self.engine._names(i),plan=f'public/node-{i}/run.json',owner_port=17000+i*2,p2p_port=17001+i*2) for i in range(4)]
        invites=[];producers=[]
        for index,row in enumerate(rows):
            body=dict(validator_key=f'{index+1:064x}',node_key=f'{index+11:064x}',account_key=f'{index+21:064x}',
                owner_peer_key=f'{index+31:064x}',host='127.0.0.1',p2p_port=row['p2p_port'],
                label_utf8=worker.membership.label_wire('Local test validator '+chr(65+index)))
            invites.append({'body':body})
            producers.append({'body':dict(node_key=body['node_key'],owner_peer_key=body['owner_peer_key'],reward_account=body['account_key'])})
            worker.setup.write_public(str(public/f'validator-{index}.json'),invites[-1])
            worker.setup.write_public(str(public/f'producer-{index}.json'),producers[-1])
        pin=dict(genesis_hash='c'*64,genesis=dict(schema='gg.native.genesis.v7',chain_id='ggnet:'+'b'*24,
            protocol=dict(environment='TESTNET',committee={'members':[value['body'] for value in invites]},initial_producers=producers)))
        bundle=dict(pin=pin,validator_invites=invites)
        worker.setup.write_public(str(public/'pin.json'),pin)
        worker.setup.write_public(str(public/'bootstrap.json'),bundle)
        for index,row in enumerate(rows):
            directory=public/f'node-{index}';directory.mkdir()
            config=dict(schema='gg.protocol.operator-start.v1',owner_profile=row['owner'],native_profile=row['validator'],
                role='VALIDATOR',settings_path='settings.json',bootstrap_path='bootstrap.json',account_profiles=[row['account']],
                producer=False,mining=None,pools=[],relay=None,account_submissions=[],pool_work=None)
            peers=[dict(host='127.0.0.1',port=other['body']['p2p_port'],
                id=worker.hashlib.sha256(bytes.fromhex(other['body']['node_key'])).digest()[:20].hex())
                for other in invites if other is not invites[index]]
            settings=dict(listen_host='127.0.0.1',p2p_port=row['p2p_port'],max_inbound=64,max_outbound=16,peers=peers)
            for name,value in (('run.json',config),('settings.json',settings),('bootstrap.json',bundle)):
                worker.setup.write_public(str(directory/name),value)
        manifest=dict(schema=worker.SCHEMA,environment='TESTNET',nodes=rows,files=self.engine._inventory(),
            genesis_hash=pin['genesis_hash'],chain_id=pin['genesis']['chain_id'])
        worker.setup.write_public(str(self.engine.manifest_path),manifest)
        self.stack.enter_context(patch.object(worker.protocol,'validate_pin',side_effect=lambda value:value))
        self.stack.enter_context(patch.object(worker.provisioning,'validate_bootstrap',side_effect=lambda value:value))
        self.stack.enter_context(patch.object(worker.membership,'validate_invite',side_effect=lambda value:value['body']))
        self.stack.enter_context(patch.object(worker.protocol,'validate_invite',side_effect=lambda value,genesis:value))
        return manifest

    def rewrite_public_and_inventory(self, relative, change):
        path=self.root/relative
        value=worker.setup.read_public(str(path));change(value)
        path.write_bytes(worker.owners.pack(value))
        manifest=worker.setup.read_public(str(self.engine.manifest_path))
        manifest['files']=self.engine._inventory()
        self.engine.manifest_path.write_bytes(worker.owners.pack(manifest))

    def test_semantically_valid_loopback_topology_passes_before_start(self):
        self.semantic_fixture()
        self.assertEqual(self.engine.prepare()['state'],'PREPARED')
        self.assertEqual(FakeRuntime.made,[])

    def test_manifest_rehash_cannot_authorize_lan_listener_or_peer(self):
        self.semantic_fixture()
        for field in ('listen_host','peer_host'):
            with self.subTest(field=field):
                def change(settings):
                    settings['listen_host']='127.0.0.1'
                    for peer in settings['peers']:peer['host']='127.0.0.1'
                    if field=='listen_host':settings['listen_host']='192.168.1.20'
                    else:settings['peers'][0]['host']='192.168.1.20'
                self.rewrite_public_and_inventory('public/node-0/settings.json',change)
                with self.assertRaisesRegex(ValueError,'LOOPBACK_TOPOLOGY_REQUIRED'):self.engine.prepare()
        self.assertEqual(FakeRuntime.made,[])

    def test_manifest_rehash_cannot_change_owner_validator_account_or_startup_work(self):
        self.semantic_fixture()
        original=worker.setup.read_public(str(self.root/'public/node-0/run.json'))
        mutations={'owner_profile':'LocalOwnerB','native_profile':'LocalVoteB','account_profiles':['LocalGovB'],
            'role':'REPLICA','producer':True,'mining':{'producer_slot':0,'duration_seconds':10}}
        for field,value in mutations.items():
            with self.subTest(field=field):
                def change(config):config.clear();config.update(original);config[field]=value
                self.rewrite_public_and_inventory('public/node-0/run.json',change)
                with self.assertRaises(ValueError):self.engine.prepare()
        self.assertEqual(FakeRuntime.made,[])

    def test_manifest_rehash_cannot_reorder_peers_or_switch_settings_path(self):
        self.semantic_fixture()
        self.rewrite_public_and_inventory('public/node-0/settings.json',lambda settings:settings['peers'].reverse())
        with self.assertRaisesRegex(ValueError,'LOOPBACK_TOPOLOGY_REQUIRED'):self.engine.prepare()
        self.rewrite_public_and_inventory('public/node-0/settings.json',lambda settings:settings['peers'].reverse())
        self.rewrite_public_and_inventory('public/node-0/run.json',lambda config:config.update(settings_path='../node-1/settings.json'))
        with self.assertRaisesRegex(ValueError,'START_PLAN_SCOPE_CHANGED'):self.engine.prepare()
        self.assertEqual(FakeRuntime.made,[])

    def live_fixture(self, *, outcome='APPLIED'):
        self.fixture()
        # These lifecycle fixtures intentionally do not model a protocol
        # certificate. Real preflight arithmetic is covered separately below.
        self.stack.enter_context(patch('backend.gg_protocol_work_window.assess_work_window',
            return_value={'ready':True,'certificate_height':20}))
        runtime = self.engine.runtimes[2]
        sender = bytes(worker.native.Keypair.from_seed(bytes([2])*32).pubkey()).hex()
        recipient = bytes(worker.native.Keypair.from_seed(bytes([3])*32).pubkey()).hex()
        runtime.accounts['LocalGovC'].public_address=lambda:sender
        self.engine.runtimes[3].accounts['LocalGovD'].public_address=lambda:recipient
        runtime.accounts['LocalGovC'].original=lambda reference:b'protected synthetic original'
        runtime.node.anchor={'genesis_hash':self.engine._manifest['genesis_hash']}
        runtime.producer.original=lambda identifier:b'authenticated synthetic core'
        runtime.owner._db=SimpleNamespace(execute=lambda *args:[('a'*64,)])
        payment={'body':{'sender':sender,'recipient':recipient,'nonce':'0','amount_atomic':str(worker.AMOUNT)}}
        self.stack.enter_context(patch.object(self.engine,'_live_original',return_value=([payment],'c'*64,'b'*64)))
        self.stack.enter_context(patch.object(self.engine,'_live_work_context',return_value=('0','1','c'*64,'f'*64)))
        self.stack.enter_context(patch.object(worker,'decode_core',return_value={'body':{'producer_key':'producer','payments':[payment]}}))
        runtime.node.selected_proof=lambda kind,selector:{'financial_receipt':{'receipt':{'leaf':{'outcome':outcome}}},
            'signed_header':{'commit':{'height':'12'}},'expected_financial_receipt':{'transaction_id':'b'*64}}
        for owned in self.engine.runtimes:
            original=owned.snapshot
            owned.snapshot=lambda original=original:dict(original(),certificate_height=20,genesis_hash=self.engine._manifest['genesis_hash'])
        samples=[dict(nonce=0,balance=10000000,certificate_height=5),
            dict(nonce=0,balance=20000000,certificate_height=5),
            dict(nonce=1,balance=8999900,certificate_height=12),
            dict(nonce=0,balance=21000000,certificate_height=12)]
        return runtime,sender,recipient,samples

    def test_live_counts_only_applied_native_receipt_and_preserves_probe(self):
        runtime,sender,recipient,samples=self.live_fixture()
        old_probe={'schema':worker.PROBE_SCHEMA,'state':'VERIFIED','genesis_hash':self.engine._manifest['genesis_hash']}
        worker.setup.write_public(str(self.root/'probe.json'),old_probe)
        before=(self.root/'probe.json').read_bytes()
        with patch.object(self.engine,'_account_proof',side_effect=samples):
            result=self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(result['state'],'COMPLETE')
        self.assertEqual(result['completed'],1)
        self.assertEqual(result['latest_receipts'][0]['receipt_outcome'],'APPLIED')
        self.assertEqual(result['latest_receipts'][0]['after_nonce'],1)
        self.assertEqual((self.root/'probe.json').read_bytes(),before)
        intent=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(len(intent['receipts']),1)
        raw_intent=(self.root/'live-payment-000.json').read_text(encoding='utf-8')
        self.assertIn('0x'+recipient,raw_intent)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual([value for command,value in runtime.calls if command=='bounded-work'],[1])
        self.assertFalse(any(command=='protocol.mine_start' for command,_ in runtime.calls))
        captured=[]
        with patch.object(self.engine._publishers[2],'publish',side_effect=captured.append):
            self.engine.status()
        events=[row for row in captured[-1]['events'] if row['kind']=='PAYMENT_APPLIED']
        self.assertEqual(len(events),1)
        self.assertIn('0x'+sender,events[0]['message'])
        self.assertIn('0x'+recipient,events[0]['message'])

    def completed_new_live_fixture(self):
        """Real durable predecessor/control flow; crypto and sends remain fake."""
        runtime,sender,recipient,samples=self.live_fixture()
        runtime.accounts['LocalGovC'].batch_count=lambda:1
        with patch.object(self.engine,'_account_proof',side_effect=samples):
            self.engine.run_live(count=1,interval_seconds=1)
        path=self.root/'live-workload.json'
        old=path.read_bytes();digest=worker.hashlib.sha256(old).hexdigest()
        # Audit itself is tested independently below and by completed-live tests.
        def audit(record,*,persist=True):
            if not persist:return dict(sender_nonce_matches_job=True,account_batch_count_matches_job=True)
            return self.engine._live_view()
        self.stack.enter_context(patch.object(self.engine,'_revalidate_live',side_effect=audit))
        return runtime,old,digest

    def finish_new_live_fixture(self,record):
        receipt=dict(index=0,account_batch_number='2',before_nonce=1,after_nonce=2,
            before_recipient={'nonce':0},block='d'*64,signed_document_hash='e'*64,
            transaction_id='f'*64,receipt_outcome='APPLIED',certificate_height=30)
        self.engine._write_live(dict(record,state='COMPLETE',phase='COMPLETE',completed=1,
                                     receipts=[receipt],inflight=None))
        return self.engine._live_view()

    def test_explicit_new_live_archives_exact_predecessor_then_retry_does_not_repeat(self):
        runtime,old,digest=self.completed_new_live_fixture()
        original_calls=deepcopy(runtime.calls)
        with patch.object(self.engine,'_continue_live',side_effect=self.finish_new_live_fixture) as send:
            first=self.engine.new_live(count=1,interval_seconds=1,journal_sha256=digest)
            current=(self.root/'live-workload.json').read_bytes()
            second=self.engine.new_live(count=1,interval_seconds=1,journal_sha256=digest)
        self.assertEqual(send.call_count,1)
        self.assertEqual(first,second)
        self.assertEqual(first['previous_journal_sha256'],digest)
        self.assertEqual((self.root/('live-workload-'+digest+'.json')).read_bytes(),old)
        self.assertEqual((self.root/'live-workload.json').read_bytes(),current)
        self.assertEqual(runtime.calls,original_calls)
        self.assertEqual(len(list(self.root.glob('live-workload-*.json'))),1)

    def test_explicit_new_live_rejects_changed_target_or_incomplete_old_job_before_write(self):
        _,old,digest=self.completed_new_live_fixture()
        with patch.object(self.engine,'_continue_live') as send:
            with self.assertRaisesRegex(ValueError,'TARGET_CHANGED'):
                self.engine.new_live(1,1,'0'*64)
            self.assertEqual((self.root/'live-workload.json').read_bytes(),old)
            value=worker.owners.unpack(old);value['state']='INCOMPLETE'
            self.engine._write_live(value)
            changed=(self.root/'live-workload.json').read_bytes()
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.engine.new_live(1,1,worker.hashlib.sha256(changed).hexdigest())
            self.assertEqual((self.root/'live-workload.json').read_bytes(),changed)
        send.assert_not_called()
        self.assertEqual(list(self.root.glob('live-workload-*.json')),[])

    def test_new_live_successor_replay_with_changed_budget_or_incomplete_state_cannot_send(self):
        _,_,digest=self.completed_new_live_fixture()
        with patch.object(self.engine,'_continue_live',side_effect=self.finish_new_live_fixture) as send:
            self.engine.new_live(1,1,digest)
            for count,interval in ((2,1),(1,2)):
                with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                    self.engine.new_live(count,interval,digest)
            successor=self.engine._read_live();successor['state']='INCOMPLETE'
            self.engine._write_live(successor)
            before=(self.root/'live-workload.json').read_bytes()
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.engine.new_live(1,1,digest)
        self.assertEqual(send.call_count,1)
        self.assertEqual((self.root/'live-workload.json').read_bytes(),before)

    def test_new_live_archive_only_crash_retries_exact_bytes_without_second_archive(self):
        _,old,digest=self.completed_new_live_fixture()
        archive=self.root/('live-workload-'+digest+'.json')
        worker.setup.write_public(str(archive),worker.owners.unpack(old))
        with patch.object(self.engine,'_continue_live',side_effect=self.finish_new_live_fixture) as send:
            value=self.engine.new_live(1,1,digest)
        self.assertEqual(value['completed'],1)
        self.assertEqual(send.call_count,1)
        self.assertEqual(archive.read_bytes(),old)
        self.assertEqual(len(list(self.root.glob('live-workload-*.json'))),1)

    def test_new_live_changed_archive_and_archive_budget_fail_without_new_journal(self):
        _,old,digest=self.completed_new_live_fixture()
        archive=self.root/('live-workload-'+digest+'.json')
        worker.setup.write_public(str(archive),{'different':'original'})
        with patch.object(self.engine,'_continue_live') as send:
            with self.assertRaisesRegex(ValueError,'ARCHIVE_CHANGED'):
                self.engine.new_live(1,1,digest)
            self.assertEqual((self.root/'live-workload.json').read_bytes(),old)
            self.assertEqual(worker.setup.read_public(str(archive)),{'different':'original'})
            with patch.object(worker,'LIVE_ARCHIVE_BYTES',1):
                with self.assertRaisesRegex(ValueError,'ARCHIVE_LIMIT'):
                    self.engine.new_live(1,1,digest)
        send.assert_not_called()
        self.assertEqual((self.root/'live-workload.json').read_bytes(),old)

    def test_new_live_requires_no_orphan_signed_batch_and_exact_sender_nonce(self):
        _,old,digest=self.completed_new_live_fixture()
        for nonce,batches in ((False,True),(True,False)):
            with patch.object(self.engine,'_revalidate_live',return_value=dict(
                    sender_nonce_matches_job=nonce,account_batch_count_matches_job=batches)), \
                    patch.object(self.engine,'_continue_live') as send:
                with self.assertRaisesRegex(ValueError,'ACCOUNT_CHANGED'):
                    self.engine.new_live(1,1,digest)
                send.assert_not_called()
            self.assertEqual((self.root/'live-workload.json').read_bytes(),old)
        self.assertEqual(list(self.root.glob('live-workload-*.json')),[])

    def test_new_live_partial_archive_is_never_overwritten_or_used_to_sign(self):
        runtime,old,digest=self.completed_new_live_fixture()
        archive=self.root/('live-workload-'+digest+'.json');archive.write_bytes(b'')
        calls=deepcopy(runtime.calls)
        with patch.object(self.engine,'_continue_live') as send:
            with self.assertRaisesRegex(ValueError,'ARCHIVE_INVALID'):
                self.engine.new_live(1,1,digest)
        send.assert_not_called()
        self.assertEqual(archive.read_bytes(),b'')
        self.assertEqual((self.root/'live-workload.json').read_bytes(),old)
        self.assertEqual(runtime.calls,calls)

    def test_new_live_archive_count_limit_never_prunes_existing_history(self):
        _,old,digest=self.completed_new_live_fixture()
        previous=self.root/('live-workload-'+'0'*64+'.json')
        worker.setup.write_public(str(previous),{'preserved':'previous run'})
        with patch.object(worker,'LIVE_ARCHIVE_LIMIT',1),patch.object(self.engine,'_continue_live') as send:
            with self.assertRaisesRegex(ValueError,'ARCHIVE_LIMIT'):
                self.engine.new_live(1,1,digest)
        send.assert_not_called()
        self.assertEqual(worker.setup.read_public(str(previous)),{'preserved':'previous run'})
        self.assertEqual((self.root/'live-workload.json').read_bytes(),old)
        self.assertEqual(len(list(self.root.glob('live-workload-*.json'))),1)

    def test_new_live_intent_names_do_not_collide_with_prior_signed_intents(self):
        runtime,sender,recipient,samples=self.live_fixture()
        prior=self.root/'live-payment-000.json';prior.write_bytes(b'preserved original intent')
        record=dict(job_id='d'*64)
        with patch.object(self.engine,'_account_proof',side_effect=samples):
            self.engine._live_deadline=time.monotonic()+10
            self.engine._live_transfer(record,0)
        self.assertEqual(prior.read_bytes(),b'preserved original intent')
        new=self.root/('live-'+'d'*64+'-payment-000.json')
        self.assertTrue(new.is_file())
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        with patch.object(self.engine,'_account_proof',side_effect=samples):
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):
                self.engine._live_transfer({'job_id':'../bad'},0)
        self.assertEqual(prior.read_bytes(),b'preserved original intent')

    def once_live_record(self):
        previous='f'*64
        return dict(schema=worker.LIVE_SCHEMA,state='RUNNING',phase='READY',requested=1,completed=0,
            amount_atomic=str(worker.AMOUNT),interval_seconds=1,genesis_hash=self.engine._manifest['genesis_hash'],
            receipts=[],inflight=None,error='',current_revalidated=True,repeated_job=False,
            job_id=self.engine._new_live_identity(1,1,previous),previous_journal_sha256=previous,
            submission_policy='ONCE')

    def test_once_live_reserves_attempt_on_disk_before_post_and_never_refreshes_accepted_work(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        record=self.once_live_record();self.engine._live_deadline=clock[0]+45
        calls=[]
        def selected(*args):
            calls.append(True)
            if len(calls)<3:raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            return receipt(*args)
        original_submit=runtime.producer.submit_pending
        def submit(key,*,before_broadcast):
            def durable():
                before_broadcast()
                retained=worker.setup.read_public(str(self.root/'live-workload.json'))['inflight']
                self.assertTrue(retained['submission_attempted'])
                self.assertEqual(retained['broadcast_attempts'],1)
            return original_submit(key,before_broadcast=durable)
        with patch.object(runtime.producer,'submit_pending',side_effect=submit), \
                patch.object(runtime.node,'selected_proof',side_effect=selected), \
                patch.object(self.engine,'_account_proof',side_effect=[*samples[:2],*samples[:2],*samples[:2],*samples[2:]]), \
                patch.object(self.engine,'_work_context',side_effect=AssertionError('ONCE must not refresh/rebroadcast')):
            item=self.engine._live_transfer(record,0)
        self.assertTrue(item['submission_attempted'])
        self.assertEqual(item['broadcast_attempts'],1)
        self.assertEqual(item['diagnostic']['submission_policy'],'ONCE')
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)

    def test_once_live_rejected_work_stops_after_one_post_even_if_context_changed(self):
        runtime,sender,recipient,samples=self.live_fixture()
        record=self.once_live_record();self.engine._live_deadline=time.monotonic()+45
        def rejected(key,*,before_broadcast):
            before_broadcast();runtime.calls.append(('broadcast',key))
            return dict(state='MEMPOOL_REJECTED',mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')
        with patch.object(runtime.producer,'submit_pending',side_effect=rejected), \
                patch.object(self.engine,'_account_proof',side_effect=samples[:2]), \
                patch.object(self.engine,'_work_context',side_effect=AssertionError('ONCE rejection cannot retry')):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine._live_transfer(record,0)
        retained=worker.setup.read_public(str(self.root/'live-workload.json'))['inflight']
        self.assertEqual(retained['broadcast_attempts'],1)
        self.assertEqual(retained['diagnostic']['mempool_reason'],'GG_MINING_WORK_INVALID')
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)

    def test_once_marker_storage_failure_prevents_the_transport_attempt(self):
        runtime,sender,recipient,samples=self.live_fixture()
        record=self.once_live_record();self.engine._live_deadline=time.monotonic()+45
        original=self.engine._write_live
        def write(value):
            if (value.get('inflight') or {}).get('submission_attempted'):
                raise OSError('synthetic owned disk failure')
            original(value)
        with patch.object(self.engine,'_write_live',side_effect=write), \
                patch.object(self.engine,'_account_proof',side_effect=samples[:2]):
            with self.assertRaises(OSError):self.engine._live_transfer(record,0)
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),0)
        self.assertFalse(worker.setup.read_public(str(self.root/'live-workload.json'))['inflight']['submission_attempted'])

    def test_once_stale_preflight_is_recorded_as_no_send_and_never_posts(self):
        runtime,sender,recipient,samples=self.live_fixture()
        record=self.once_live_record();self.engine._live_deadline=time.monotonic()+45
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='STALE_WORK_NOT_BROADCAST',blocks=0)), \
                patch.object(self.engine,'_account_proof',side_effect=samples[:2]):
            with self.assertRaisesRegex(ValueError,'STALE_WORK_NOT_BROADCAST'):
                self.engine._live_transfer(record,0)
        retained=worker.setup.read_public(str(self.root/'live-workload.json'))['inflight']
        self.assertFalse(retained['submission_attempted'])
        self.assertEqual(retained['broadcast_attempts'],0)
        self.assertFalse(self.engine._live_submission_attempted(retained))
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),0)

    def test_once_cold_recovery_of_ambiguous_or_legacy_attempt_cannot_mine_or_post(self):
        runtime,sender,recipient,samples=self.live_fixture()
        base=self.incomplete_live(sender,recipient)
        for evidence in (dict(submission_attempted=True,broadcast_attempts=1),
                         dict(diagnostic=dict(work_attempts=2,submission_state='MEMPOOL_REJECTED',
                                              mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')),
                         {},dict(submission_attempted=False),dict(broadcast_attempts=0)):
            record={**self.once_live_record(),**base,'job_id':self.once_live_record()['job_id'],
                    'previous_journal_sha256':'f'*64,'inflight':dict(base['inflight'],**evidence)}
            self.engine._write_live(record)
            # Read the durable record again instead of relying on warm fields.
            self.engine._live=None
            digest=worker.hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
            with patch.object(runtime.node,'selected_proof',side_effect=ValueError('GG_VALIDATOR_QUERY_REJECTED')):
                with self.assertRaisesRegex(ValueError,'DUPLICATE_SUBMISSION_FORBIDDEN'):
                    self.engine.resume_live(digest)
            record.pop('job_id');record.pop('previous_journal_sha256')
            self.engine._write_live(record);self.engine._live=None
            digest=worker.hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
            with patch.object(runtime.node,'selected_proof',side_effect=ValueError('GG_VALIDATOR_QUERY_REJECTED')):
                with self.assertRaisesRegex(ValueError,'DUPLICATE_SUBMISSION_FORBIDDEN'):
                    self.engine.resume_live(digest)
        self.assertFalse(any(command in ('bounded-work','broadcast','protocol.account_sign','protocol.submit_account')
                             for command,_ in runtime.calls))

    def test_once_recovery_can_only_read_an_already_applied_receipt(self):
        runtime,sender,recipient,samples=self.live_fixture()
        base=self.incomplete_live(sender,recipient);record=self.once_live_record()
        record.update(state='INCOMPLETE',phase='REVIEW_REQUIRED',inflight=dict(base['inflight'],
                      submission_attempted=True,broadcast_attempts=1))
        self.engine._write_live(record)
        digest=worker.hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
        with patch.object(self.engine,'_account_proof',side_effect=samples[2:]):
            value=self.engine.resume_live(digest)
        self.assertEqual(value['completed'],1)
        self.assertEqual(value['latest_receipts'][0]['broadcast_attempts'],1)
        self.assertFalse(any(command in ('bounded-work','broadcast','protocol.account_sign','protocol.submit_account')
                             for command,_ in runtime.calls))

    def test_receipt_only_recovery_preserves_unknown_legacy_attempt_evidence(self):
        runtime,sender,recipient,samples=self.live_fixture()
        record=self.incomplete_live(sender,recipient)
        diagnostic=dict(work_attempts=2,max_work_attempts=8,submission_state='MEMPOOL_REJECTED',
                        mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')
        record['inflight']['diagnostic']=deepcopy(diagnostic)
        self.engine._write_live(record)
        digest=worker.hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
        with patch.object(self.engine,'_account_proof',side_effect=samples[2:]):
            result=self.engine.resume_live(digest)
        item=result['latest_receipts'][0];after=item['diagnostic']
        for name,value in diagnostic.items():self.assertEqual(after[name],value)
        self.assertEqual(after['recovery_work_attempts'],0)
        self.assertEqual(after['recovery_submission_state'],'ALREADY_SELECTED_ORIGINAL')
        self.assertNotIn('broadcast_attempts',item)
        self.assertNotIn('broadcast_attempts',after)
        self.assertFalse(any(command in ('bounded-work','broadcast','protocol.account_sign','protocol.submit_account')
                             for command,_ in runtime.calls))
    def test_live_audit_can_validate_predecessor_without_mutating_durable_target(self):
        runtime,sender,recipient,samples=self.live_fixture()
        runtime.accounts['LocalGovC'].batch_count=lambda:1
        with patch.object(self.engine,'_account_proof',side_effect=[*samples,
                dict(samples[2],certificate_height=20),dict(samples[3],certificate_height=20)]):
            self.engine.run_live(1,1)
            before=(self.root/'live-workload.json').read_bytes()
            audited=self.engine._revalidate_live(self.engine._read_live(),persist=False)
        self.assertTrue(audited['sender_nonce_matches_job'])
        self.assertTrue(audited['account_batch_count_matches_job'])
        self.assertEqual(audited['verified_receipt_count'],1)
        self.assertEqual((self.root/'live-workload.json').read_bytes(),before)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_completed_live_retry_checks_retained_receipt_without_second_signature(self):
        runtime,sender,recipient,samples=self.live_fixture()
        runtime.accounts['LocalGovC'].batch_count=lambda:1
        with patch.object(self.engine,'_account_proof',side_effect=[*samples,
                dict(samples[2],certificate_height=20),dict(samples[3],certificate_height=20)]):
            self.engine.run_live(count=1,interval_seconds=1)
            result=self.engine.run_live(count=1,interval_seconds=1)
        self.assertTrue(result['historical_receipts_verified'])
        self.assertFalse(result['repeated_job'])
        self.assertEqual(result['completed'],1)
        self.assertEqual(result['verified_receipt_count'],1)
        self.assertEqual(result['fresh_recipient']['nonce'],0)
        self.assertTrue(result['sender_nonce_matches_job'])
        self.assertTrue(result['recipient_nonce_matches_job'])
        self.assertTrue(result['account_batch_count_matches_job'])
        self.assertEqual(result['current_account_batch_count'],'1')
        self.assertEqual(result['distinct_transaction_count'],1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)

    def test_live_revalidation_reports_legitimate_later_activity_without_new_signatures(self):
        runtime,sender,recipient,samples=self.live_fixture()
        runtime.accounts['LocalGovC'].batch_count=lambda:2
        with patch.object(self.engine,'_account_proof',side_effect=[*samples,
                dict(samples[2],nonce=2,certificate_height=20),dict(samples[3],nonce=1,certificate_height=20)]):
            self.engine.run_live(count=1,interval_seconds=1)
            result=self.engine.run_live(count=1,interval_seconds=1)
        self.assertTrue(result['historical_receipts_verified'])
        self.assertTrue(result['current_revalidated'])
        self.assertFalse(result['sender_nonce_matches_job'])
        self.assertFalse(result['recipient_nonce_matches_job'])
        self.assertFalse(result['account_batch_count_matches_job'])
        self.assertEqual(result['last_job_batch_number'],'1')
        self.assertEqual(result['current_account_batch_count'],'2')
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_revalidation_rejects_recipient_proof_older_than_the_verified_receipt(self):
        runtime,sender,recipient,samples=self.live_fixture()
        with patch.object(self.engine,'_account_proof',side_effect=[*samples,
                dict(samples[2],certificate_height=20),dict(samples[3],certificate_height=11)]):
            self.engine.run_live(count=1,interval_seconds=1)
            with self.assertRaisesRegex(ValueError,'RECIPIENT_PROOF_REWIND'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_rejected_receipt_cannot_increment_completed_or_retry_signing(self):
        runtime,sender,recipient,samples=self.live_fixture(outcome='REJECTED')
        with patch.object(self.engine,'_account_proof',side_effect=samples):
            with self.assertRaisesRegex(ValueError,'LIVE_NOT_APPLIED'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(stored['state'],'INCOMPLETE')
        self.assertEqual(stored['completed'],0)
        self.assertEqual(stored['receipts'],[])
        self.assertIn('block',stored['inflight'])
        with self.assertRaisesRegex(ValueError,'LIVE_REVIEW_REQUIRED'):
            self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_reads_rejection_before_any_success_account_delta(self):
        runtime,sender,recipient,samples=self.live_fixture(outcome='REJECTED_FUNDS')
        with patch.object(self.engine,'_account_proof',side_effect=samples[:2]) as proofs:
            with self.assertRaisesRegex(ValueError,'LIVE_NOT_APPLIED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(proofs.call_count,2)
        result=self.engine.status()['live_workload']
        self.assertEqual(result['completed'],0)
        self.assertEqual(result['diagnostic']['receipt_outcome'],'REJECTED_FUNDS')
        self.assertEqual(result['diagnostic']['receipt_certificate_height'],12)
        self.assertEqual(result['diagnostic']['submission_state'],'MEMPOOL_ACCEPTED')

    def test_live_initial_mempool_rejection_is_durable_before_error_without_new_signature(self):
        runtime,sender,recipient,samples=self.live_fixture()
        submitted=dict(state='MEMPOOL_REJECTED',mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID',
                       raw_log='private arbitrary transport text',tx='not retained')
        with patch.object(runtime.producer,'submit_pending',return_value=submitted), \
                patch.object(self.engine,'_account_proof',side_effect=samples[:2]):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        diagnostic=stored['inflight']['diagnostic']
        self.assertEqual(diagnostic,dict(submission_state='MEMPOOL_REJECTED',mempool_code=1,
            mempool_reason='GG_MINING_WORK_INVALID',work_attempts=1,max_work_attempts=1,
            submission_policy='ONCE',broadcast_attempts=0))
        self.assertEqual(stored['state'],'INCOMPLETE')
        self.assertEqual(stored['completed'],0)
        self.assertEqual(stored['inflight']['block'],'a'*64)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        with self.assertRaisesRegex(ValueError,'LIVE_REVIEW_REQUIRED'):
            self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_submission_metadata_discards_unbounded_or_arbitrary_content(self):
        self.assertEqual(self.engine._live_submission_diagnostic(dict(state='unsafe secret',
            mempool_code=True,mempool_reason='GG_SECRET=value',raw_response={'secret':'value'})),
            dict(submission_state='UNOBSERVED'))
        for invalid in (-1,2**32,1.0,'1'):
            with self.subTest(code=invalid):
                self.assertNotIn('mempool_code',self.engine._live_submission_diagnostic(dict(mempool_code=invalid)))
        for invalid in ('GG_'+'A'*129,'GG_Å','GG_123\n'):
            with self.subTest(reason=invalid):
                self.assertNotIn('mempool_reason',self.engine._live_submission_diagnostic(dict(mempool_reason=invalid)))

    def test_live_retires_previously_selected_core_before_new_account_drain(self):
        runtime,sender,recipient,samples=self.live_fixture()
        retired=[]
        dispatch=runtime.dispatch
        def reconcile(key):
            retired.append(key)
            return {},{'sequence':'1'}
        def drain(command,args):
            if command=='protocol.submit_account' and not retired:
                return {'state':'WAITING_FOR_OTHER_OWN_CORES'}
            return dispatch(command,args)
        with patch.object(runtime.producer,'reconcile',side_effect=reconcile), \
                patch.object(runtime,'dispatch',side_effect=drain), \
                patch.object(self.engine,'_account_proof',side_effect=samples):
            result=self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(retired,['producer'])
        self.assertEqual(result['completed'],1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_unknown_pending_queue_retains_bounded_diagnostic_without_mining(self):
        runtime,sender,recipient,samples=self.live_fixture()
        dispatch=runtime.dispatch
        def drain(command,args):
            if command=='protocol.submit_account':return {'state':'WAITING_FOR_OTHER_OWN_CORES'}
            return dispatch(command,args)
        with patch.object(runtime,'dispatch',side_effect=drain), \
                patch.object(self.engine,'_account_proof',side_effect=samples[:2]):
            with self.assertRaisesRegex(ValueError,'LIVE_CORE_UNAVAILABLE'):
                self.engine.run_live(count=1,interval_seconds=1)
        view=self.engine.status()['live_workload']
        self.assertEqual(view['completed'],0)
        self.assertEqual(view['diagnostic']['submission_prepare_state'],'WAITING_FOR_OTHER_OWN_CORES')
        self.assertFalse(any(command in ('bounded-work','broadcast') for command,_ in runtime.calls))

    def pending_work_fixture(self):
        runtime,sender,recipient,samples=self.live_fixture()
        clock=[100.0]
        self.stack.enter_context(patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]))
        def wait(seconds):clock[0]+=max(1.1,seconds);return False
        self.stack.enter_context(patch.object(self.engine._cancel,'wait',side_effect=wait))
        original_receipt=runtime.node.selected_proof
        def pending(*args):raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
        runtime.node.selected_proof=pending
        def packet():
            return {'state':{'protocol':{'time_ns':str(time.time_ns()),'economics':{'next_epoch':'0'},
                'work_anchor_height':'1','work_anchor_root':'c'*64,'work_target':'f'*64}},
                'signed_header':{'commit':{'height':'20'}}}
        runtime.node.certified_state=packet
        def proof(owned,address):return dict(samples[0 if address==sender else 1])
        self.stack.enter_context(patch.object(self.engine,'_account_proof',side_effect=proof))
        return runtime,sender,recipient,samples,clock,original_receipt

    def test_legacy_live_changed_work_context_never_resubmits_same_core(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        old=('0','1','c'*64,'f'*64);new=('1','2','d'*64,'f'*64)
        mine=runtime.producer.mine;blocks=[];proof_calls=[]
        def bounded_mine(block,**kwargs):blocks.append(block);return mine(block,**kwargs)
        def selected(*args):
            proof_calls.append(True)
            if len(proof_calls)<3:raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            return receipt(*args)
        def packet():
            return {'state':{'protocol':{'time_ns':str(time.time_ns()),'economics':{'next_epoch':new[0]},
                'work_anchor_height':new[1],'work_anchor_root':new[2],'work_target':new[3]}},
                'signed_header':{'commit':{'height':'20'}}}
        with patch.object(runtime.node,'selected_proof',side_effect=selected), \
                patch.object(runtime.node,'certified_state',side_effect=packet), \
                patch.object(runtime.producer,'mine',side_effect=bounded_mine), \
                patch.object(self.engine,'_live_work_context',side_effect=[old,new]), \
                patch.object(self.engine,'_account_proof',side_effect=[*samples[:2],*samples[:2],*samples[:2],*samples[2:]]):
            value=self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(value['completed'],1)
        self.assertEqual(blocks,['a'*64])
        self.assertEqual(value['latest_receipts'][0]['diagnostic']['work_attempts'],1)
        self.assertNotIn('work_context_refreshed',value['latest_receipts'][0]['diagnostic'])
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.submit_account' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)
        self.assertFalse(any(command in ('protocol.produce','protocol.mine_start') for command,_ in runtime.calls))
        self.assertEqual(runtime.producer.original('a'*64),b'authenticated synthetic core')

    def test_legacy_live_initial_work_rejection_stops_before_context_retry(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        old=('0','1','c'*64,'f'*64);new=('1','2','d'*64,'f'*64)
        mine=runtime.producer.mine;blocks=[];calls=[]
        def bounded_mine(block,**kwargs):blocks.append(block);return mine(block,**kwargs)
        def selected(*args):
            calls.append(True)
            if len(calls)==1:raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            return receipt(*args)
        with patch.object(runtime.producer,'submit_pending',side_effect=[dict(state='MEMPOOL_REJECTED',
                    mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID'),dict(state='MEMPOOL_ACCEPTED',mempool_code=0)]), \
                patch.object(self.engine,'_live_work_context',side_effect=[old,new]), \
                patch.object(self.engine,'_work_context',return_value=new), \
                patch.object(runtime.producer,'mine',side_effect=bounded_mine), \
                patch.object(runtime.node,'selected_proof',side_effect=selected), \
                patch.object(self.engine,'_account_proof',side_effect=[*samples[:2],*samples[:2],*samples[2:]]):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(blocks,['a'*64])
        diagnostic=self.engine.status()['live_workload']['diagnostic']
        self.assertEqual(diagnostic['mempool_reason'],'GG_MINING_WORK_INVALID')
        self.assertEqual(diagnostic['submission_state'],'MEMPOOL_REJECTED')
        self.assertEqual(diagnostic['work_attempts'],1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.submit_account' for command,_ in runtime.calls),1)

    def test_live_accepted_post_never_reenters_send_loop_for_later_contexts(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        old=('0','1','c'*64,'f'*64);new=('1','2','d'*64,'f'*64);newer=('2','3','e'*64,'f'*64)
        calls=[]
        def selected(*args):
            calls.append(True)
            if len(calls)<4:raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            return receipt(*args)
        with patch.object(runtime.producer,'submit_pending',side_effect=[dict(state='MEMPOOL_ACCEPTED'),
                    dict(state='MEMPOOL_REJECTED',mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID'),
                    dict(state='MEMPOOL_ACCEPTED',mempool_code=0)]), \
                patch.object(self.engine,'_live_work_context',side_effect=[old,new,newer]), \
                patch.object(self.engine,'_work_context',side_effect=[new,newer,newer]), \
                patch.object(runtime.node,'selected_proof',side_effect=selected), \
                patch.object(self.engine,'_account_proof',side_effect=[*samples[:2],*samples[:2],*samples[:2],*samples[:2],*samples[2:]]):
            value=self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(value['completed'],1)
        self.assertEqual(value['latest_receipts'][0]['diagnostic']['work_attempts'],1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_work_rejection_in_unchanged_context_never_remines(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(self.engine.status()['live_workload']['completed'],0)

    def test_live_unrelated_mempool_reason_cannot_authorize_context_retry(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                mempool_code=1,mempool_reason='GG_FINANCIAL_DAG_CAUSAL_SEQUENCE')), \
                patch.object(self.engine,'_work_context',side_effect=AssertionError('unrelated rejection retried')):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)

    def assert_work_rejection_code_never_retries(self,code):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        response=dict(state='MEMPOOL_REJECTED',mempool_reason='GG_MINING_WORK_INVALID')
        if code is not None:response['mempool_code']=code
        with patch.object(runtime.producer,'submit_pending',return_value=response), \
                patch.object(self.engine,'_work_context',side_effect=AssertionError('invalid code retried')):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(self.engine.status()['live_workload']['completed'],0)

    def test_live_missing_rejection_code_cannot_authorize_retry(self):
        self.assert_work_rejection_code_never_retries(None)

    def test_live_boolean_rejection_code_cannot_authorize_retry(self):
        self.assert_work_rejection_code_never_retries(True)

    def test_live_unrelated_rejection_code_cannot_authorize_retry(self):
        self.assert_work_rejection_code_never_retries(2)

    def test_live_string_rejection_code_cannot_authorize_retry(self):
        self.assert_work_rejection_code_never_retries('1')

    def test_live_rejected_changed_context_still_rejects_changed_core_without_resigning(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        original=runtime.producer.original;calls=[]
        def retained(block):
            calls.append(block)
            return original(block) if len(calls)<=2 else b'changed synthetic core'
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                    mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')), \
                patch.object(runtime.producer,'original',side_effect=retained), \
                patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_rejected_work_context_cannot_authorize_a_second_attempt(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        contexts=[]
        def context(state):contexts.append(True);return (str(len(contexts)),'2','d'*64,'f'*64)
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                    mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')), \
                patch.object(self.engine,'_work_context',side_effect=context):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),worker.LIVE_MAX_WORK_ATTEMPTS)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertLess(clock[0]-100,47)
        self.assertEqual(self.engine.status()['live_workload']['completed'],0)

    def test_live_rejected_send_never_enters_the_old_refresh_cancellation_branch(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        mine=runtime.producer.mine;calls=[]
        def bounded_mine(block,**kwargs):
            calls.append(block);value=mine(block,**kwargs)
            if len(calls)==2:self.engine.request_stop()
            return value
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                    mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')) as submit, \
                patch.object(runtime.producer,'mine',side_effect=bounded_mine), \
                patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(calls,['a'*64])
        self.assertEqual(submit.call_count,1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_rejection_needs_current_certified_clock_for_retry(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        packet=runtime.node.certified_state;calls=[]
        def certificate():
            calls.append(True);value=packet()
            if len(calls)>1:value['state']['protocol']['time_ns']=str(time.time_ns()-60*10**9)
            return value
        with patch.object(runtime.producer,'submit_pending',return_value=dict(state='MEMPOOL_REJECTED',
                    mempool_code=1,mempool_reason='GG_MINING_WORK_INVALID')), \
                patch.object(runtime.node,'certified_state',side_effect=certificate), \
                patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)):
            with self.assertRaisesRegex(ValueError,'LIVE_MEMPOOL_REJECTED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)

    def test_live_pending_receipt_with_unchanged_work_does_not_remine_or_extend_timeout(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        with self.assertRaisesRegex(ValueError,'LIVE_RECEIPT_TIMEOUT'):
            self.engine.run_live(count=1,interval_seconds=1)
        value=self.engine.status()['live_workload']
        self.assertEqual(value['state'],'INCOMPLETE')
        self.assertEqual(value['completed'],0)
        self.assertEqual(value['diagnostic']['work_attempts'],1)
        self.assertEqual([value for command,value in runtime.calls if command=='bounded-work'],[1])
        self.assertLess(clock[0]-100,47)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_work_refresh_has_finite_attempt_cap_and_original_receipt_deadline(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        contexts=[];mine=runtime.producer.mine;blocks=[]
        def packet():
            contexts.append(True)
            return {'state':{'protocol':{'time_ns':str(time.time_ns()),'economics':{'next_epoch':str(len(contexts))},
                'work_anchor_height':str(len(contexts)+1),'work_anchor_root':'d'*64,'work_target':'f'*64}},
                'signed_header':{'commit':{'height':'20'}}}
        def bounded_mine(block,**kwargs):blocks.append(block);return mine(block,**kwargs)
        with patch.object(runtime.node,'certified_state',side_effect=packet), \
                patch.object(runtime.producer,'mine',side_effect=bounded_mine):
            with self.assertRaisesRegex(ValueError,'LIVE_RECEIPT_TIMEOUT'):
                self.engine.run_live(count=1,interval_seconds=1)
        value=self.engine.status()['live_workload']
        self.assertEqual(value['state'],'INCOMPLETE')
        self.assertEqual(value['completed'],0)
        self.assertEqual(value['diagnostic']['work_attempts'],worker.LIVE_MAX_WORK_ATTEMPTS)
        self.assertEqual(blocks,['a'*64]*worker.LIVE_MAX_WORK_ATTEMPTS)
        self.assertLess(clock[0]-100,47)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.submit_account' for command,_ in runtime.calls),1)

    def test_live_waiting_for_receipt_never_reads_or_submits_a_replacement_core(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        original=runtime.producer.original;calls=[]
        def retained(block):
            calls.append(block)
            return original(block) if len(calls)<=2 else b'changed synthetic core'
        with patch.object(runtime.producer,'original',side_effect=retained), \
                patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)):
            with self.assertRaisesRegex(ValueError,'LIVE_RECEIPT_TIMEOUT'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='bounded-work' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(self.engine.status()['live_workload']['completed'],0)

    def test_live_cancellation_while_waiting_for_receipt_cannot_broadcast_late(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        mine=runtime.producer.mine;mined=[]
        def bounded_mine(block,**kwargs):
            mined.append(block);value=mine(block,**kwargs)
            return value
        def interrupted_receipt(*args):
            self.engine.request_stop()
            raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
        with patch.object(runtime.producer,'mine',side_effect=bounded_mine), \
                patch.object(runtime.node,'selected_proof',side_effect=interrupted_receipt), \
                patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)):
            with self.assertRaisesRegex(ValueError,'CANCELLED'):
                self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(mined,['a'*64])
        self.assertEqual(sum(command=='broadcast' for command,_ in runtime.calls),1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)
        self.assertEqual(self.engine.status()['live_workload']['completed'],0)

    def test_live_receipt_timeout_does_not_issue_the_prepared_second_transport_call(self):
        runtime,sender,recipient,samples,clock,receipt=self.pending_work_fixture()
        with patch.object(self.engine,'_work_context',return_value=('1','2','d'*64,'f'*64)), \
                patch.object(runtime.producer,'submit_pending',side_effect=[dict(state='MEMPOOL_ACCEPTED'),
                    dict(state='MEMPOOL_REJECTED',mempool_code=1,mempool_reason='GG_FINANCIAL_PROTOCOL')]):
            with self.assertRaisesRegex(ValueError,'LIVE_RECEIPT_TIMEOUT'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        diagnostic=stored['inflight']['diagnostic']
        self.assertEqual(stored['completed'],0)
        self.assertEqual(diagnostic['submission_state'],'MEMPOOL_ACCEPTED')
        self.assertNotIn('mempool_code',diagnostic)
        self.assertNotIn('mempool_reason',diagnostic)
        self.assertEqual(diagnostic['work_attempts'],1)
        self.assertNotIn('work_context_refreshed',diagnostic)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_retained_work_context_requires_matching_store_hash_and_core(self):
        runtime,sender,recipient,samples=self.live_fixture()
        block='a'*64
        job=dict(epoch='2',state_height='32',state_root='d'*64,network_target='f'*64,payload_root=block)
        raw=worker.owners.pack({'work':{'job':job}})
        runtime.owner._meta={'protocol_producer':{'work':{block:worker.hashlib.sha256(raw).hexdigest()}}}
        runtime.owner._db=SimpleNamespace(execute=lambda *args:SimpleNamespace(fetchone=lambda:(raw,)))
        inspect=lambda:worker.LocalTestnetEngine._live_work_context(self.engine,runtime,block)
        self.assertEqual(inspect(),('2','32','d'*64,'f'*64))
        runtime.owner._meta['protocol_producer']['work'][block]='0'*64
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):inspect()
        raw=worker.owners.pack({'work':{'job':dict(job,payload_root='b'*64)}})
        runtime.owner._meta['protocol_producer']['work'][block]=worker.hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):inspect()

    def test_live_wait_requires_fresh_header_work_epoch_and_existing_height_floor(self):
        from tests.test_protocol_work_window import fixture,START,NS
        self.fixture();runtime=self.engine.runtimes[2]
        old,trust=fixture(seconds=5)
        epoch_pending,_=fixture(seconds=105)
        at_floor,_=fixture(epoch=10,seconds=105)
        ready,_=fixture(height=21,epoch=10,seconds=106)
        runtime.node.anchor=trust
        self.engine._live_deadline=time.monotonic()+5
        with patch.object(runtime.node,'certified_state',side_effect=[old,epoch_pending,at_floor,ready]) as certificate, \
                patch.object(worker.time,'time_ns',return_value=(START+106)*NS), \
                patch.object(self.engine._cancel,'wait') as wait, \
                patch.object(self.engine,'_write_live') as publish:
            self.engine._wait_live_clock(runtime,{'phase':'READY'},floor=21)
        self.assertEqual(certificate.call_count,4)
        self.assertEqual(wait.call_count,3)
        self.assertEqual([call.args[0]['phase'] for call in publish.call_args_list],
            ['WAITING_FOR_FRESH_CERTIFICATE']*3)
        self.assertFalse(any(command=='protocol.account_sign' for command,_ in runtime.calls))

    def incomplete_live(self,sender,recipient):
        item=dict(index=0,sender_address=sender,recipient_address=recipient,amount_atomic=str(worker.AMOUNT),
            before_nonce=0,before_sender=dict(nonce=0,balance=10000000,certificate_height=5),
            before_recipient=dict(nonce=0,balance=20000000,certificate_height=5),account_batch_number='1',
            signed_document_hash='c'*64,transaction_id='b'*64,block='a'*64)
        value=dict(schema=worker.LIVE_SCHEMA,state='INCOMPLETE',phase='REVIEW_REQUIRED',requested=1,completed=0,
            amount_atomic=str(worker.AMOUNT),interval_seconds=1,genesis_hash=self.engine._manifest['genesis_hash'],
            receipts=[],inflight=item,error='GG_MINING_BLOCK_CORE',current_revalidated=False)
        self.engine._write_live(value)
        return value

    def test_explicit_recovery_uses_same_selected_original_without_signature_or_broadcast(self):
        runtime,sender,recipient,samples=self.live_fixture()
        self.incomplete_live(sender,recipient)
        import hashlib
        digest=hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
        with patch.object(self.engine,'_account_proof',side_effect=samples[2:]):
            value=self.engine.resume_live(digest)
        self.assertEqual(value['state'],'COMPLETE')
        self.assertEqual(value['completed'],1)
        self.assertTrue(value['latest_receipts'][0]['recovered_existing_original'])
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account','bounded-work','broadcast') for command,_ in runtime.calls))

    def test_explicit_recovery_of_known_unsent_original_can_make_its_first_submission(self):
        runtime,sender,recipient,samples=self.live_fixture()
        record=self.incomplete_live(sender,recipient)
        record['inflight'].update(submission_attempted=False,broadcast_attempts=0)
        self.engine._write_live(record)
        import hashlib
        digest=hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()
        selected=runtime.node.selected_proof;calls=[]
        def proof(kind,selector):
            calls.append(True)
            if len(calls)==1:raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            return selected(kind,selector)
        with patch.object(runtime.node,'selected_proof',side_effect=proof), \
                patch.object(self.engine,'_account_proof',side_effect=samples[2:]):
            value=self.engine.resume_live(digest)
        self.assertEqual(value['completed'],1)
        self.assertEqual([v for command,v in runtime.calls if command=='bounded-work'],[1])
        self.assertFalse(any(command in ('protocol.account_sign','protocol.submit_account') for command,_ in runtime.calls))

    def test_recovery_rejects_changed_journal_before_any_original_or_work_operation(self):
        runtime,sender,recipient,samples=self.live_fixture()
        self.incomplete_live(sender,recipient)
        with self.assertRaisesRegex(ValueError,'RECOVERY_TARGET_CHANGED'):
            self.engine.resume_live('0'*64)
        self.assertFalse(any(command in ('protocol.producer_open','protocol.account_sign','bounded-work','broadcast') for command,_ in runtime.calls))

    def test_recovery_admission_and_approval_bind_exact_durable_journal(self):
        from backend import gg_local_testnet as control
        import json
        control._root(self.root,create=True)
        runtime,sender,recipient,samples=self.live_fixture()
        value=self.incomplete_live(sender,recipient)
        with patch.object(control,'ROOT',self.root),patch.object(control,'live_owner',return_value={'pid':123}), \
                patch.object(control,'_spawn',side_effect=AssertionError('no launch')):
            before=control.approval_request('recover')['context']['sha256']
            control.recover(self.root)
            db=control.connect(self.root)
            try:
                rows=db.execute('SELECT action,payload FROM commands').fetchall()
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['action'],'RECOVER_LIVE')
                self.assertEqual(len(json.loads(rows[0]['payload'])['journal_sha256']),64)
            finally:db.close()
            self.engine._write_live(dict(value,error='GG_CHANGED_REVIEW_CONTEXT'))
            after=control.approval_request('recover')['context']['sha256']
            self.assertNotEqual(before,after)
            self.assertTrue(control.recover(self.root)['busy'])

    def test_live_stop_before_sign_preserves_intent_and_never_signs_late(self):
        runtime,sender,recipient,samples=self.live_fixture()
        write=self.engine._write_live
        def stop_at_signing(value):
            write(value)
            if value.get('phase')=='SIGNING':self.engine.request_stop()
        with patch.object(self.engine,'_account_proof',side_effect=samples),patch.object(self.engine,'_write_live',side_effect=stop_at_signing):
            with self.assertRaisesRegex(ValueError,'CANCELLED'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(stored['state'],'CANCELLED')
        self.assertEqual(stored['inflight']['account_batch_number'],'1')
        self.assertFalse(any(command=='protocol.account_sign' for command,_ in runtime.calls))

    def test_live_stop_after_signature_keeps_original_and_refuses_automatic_replacement(self):
        runtime,sender,recipient,samples=self.live_fixture()
        dispatch=runtime.dispatch
        def stop_after_sign(command,args):
            result=dispatch(command,args)
            if command=='protocol.account_sign':self.engine.request_stop()
            return result
        with patch.object(self.engine,'_account_proof',side_effect=samples),patch.object(runtime,'dispatch',side_effect=stop_after_sign):
            with self.assertRaisesRegex(ValueError,'CANCELLED'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(stored['completed'],0)
        self.assertEqual(stored['inflight']['signed_document_hash'],'c'*64)
        self.assertFalse(any(command=='protocol.submit_account' for command,_ in runtime.calls))
        self.engine._cancel.clear();self.engine._state='RUNNING'
        with self.assertRaisesRegex(ValueError,'LIVE_REVIEW_REQUIRED'):
            self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_releases_probe_gate_between_rounds_and_stop_interrupts_wait(self):
        self.live_fixture()
        visited=[]
        def transfer(record,index):
            self.assertTrue(self.engine._probe_gate.locked());visited.append(index)
            runtime=self.engine.runtimes[2]
            return dict(receipt_outcome='APPLIED',certificate_height=12,verified_at=time.time(),
                sender_address=runtime.accounts['LocalGovC'].public_address(),
                recipient_address=self.engine.runtimes[3].accounts['LocalGovD'].public_address(),amount_atomic=str(worker.AMOUNT))
        def wait(unused):
            self.assertFalse(self.engine._probe_gate.locked())
            self.assertEqual(self.engine.status()['online'],4)
            self.engine.request_stop()
            return True
        with patch.object(self.engine,'_live_transfer',side_effect=transfer),patch.object(self.engine._cancel,'wait',side_effect=wait):
            with self.assertRaisesRegex(ValueError,'CANCELLED'):
                self.engine.run_live(count=2,interval_seconds=1)
        self.assertEqual(visited,[0])
        self.assertEqual(self.engine._live['completed'],1)

    def test_live_unknown_signature_commit_retains_reference_and_blocks_new_signature(self):
        runtime,sender,recipient,samples=self.live_fixture()
        dispatch=runtime.dispatch
        def uncertain_sign(command,args):
            result=dispatch(command,args)
            if command=='protocol.account_sign':raise ValueError('GG_ACCOUNT_COMMIT_UNKNOWN')
            return result
        with patch.object(self.engine,'_account_proof',side_effect=samples),patch.object(runtime,'dispatch',side_effect=uncertain_sign):
            with self.assertRaisesRegex(ValueError,'COMMIT_UNKNOWN'):
                self.engine.run_live(count=1,interval_seconds=1)
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(stored['state'],'INCOMPLETE')
        self.assertEqual(stored['completed'],0)
        self.assertEqual(stored['inflight']['account_batch_number'],'1')
        self.assertFalse(any(command in ('protocol.submit_account','bounded-work','broadcast') for command,_ in runtime.calls))
        with self.assertRaisesRegex(ValueError,'LIVE_REVIEW_REQUIRED'):
            self.engine.run_live(count=1,interval_seconds=1)
        self.assertEqual(sum(command=='protocol.account_sign' for command,_ in runtime.calls),1)

    def test_live_review_and_sign_hold_context_against_background_epoch_credit(self):
        # Real protected account/SQLite/signatures; only SDK account lookup is
        # an explicit policy seam, never native consensus evidence.
        from backend import portable_wallet_vault,gg_financial_dag
        from tests.test_financial_account import policy_packet,account_policy
        from tests.test_financial_general_clients import public_general_pin
        runtime,sender,recipient,samples=self.live_fixture()
        self.stack.enter_context(portable_wallet_vault.session('PUBLIC live signing lock regression fixture'))
        self.stack.enter_context(patch.object(gg_financial_dag,'verify_account',side_effect=account_policy))
        account=worker.accounts.AccountProfile.create('LiveContext',label='Owned signing race fixture')
        self.addCleanup(account.close)
        anchor=public_general_pin();account.bind(anchor)
        runtime.accounts['LocalGovC']=account;runtime.node.anchor=anchor
        sender=account.public_address()
        before=policy_packet(anchor,sender,balance=10000000,height=1)
        credit=policy_packet(anchor,sender,balance=10064000,height=2)
        started,updated,signed=threading.Event(),threading.Event(),threading.Event()
        errors=[];threads=[];review=[];completed_during_signing=[]
        original_dispatch=runtime.dispatch
        def remember_credit():
            started.set()
            try:account.remember_account(credit)
            except BaseException as error:errors.append(error)
            finally:updated.set()
        def dispatch(command,args):
            with runtime._control:
                if command=='protocol.account_review':
                    outputs=worker.owners.unpack((self.root/'live-payment-000.json').read_bytes())
                    review.append(account.review(outputs,before))
                    thread=threading.Thread(target=remember_credit);threads.append(thread);thread.start()
                    if not started.wait(1):raise AssertionError('background updater did not start')
                    return {}
                if command=='protocol.account_sign':
                    account.sign(review.pop(),check=self.engine._check);signed.set();return {}
                if command=='protocol.producer_open':raise ValueError('GG_SYNTHETIC_AFTER_SIGN')
                return original_dispatch(command,args)
        original_write=self.engine._write_live
        def write(value):
            original_write(value)
            if value.get('phase')=='SIGNING':
                completed_during_signing.append(updated.wait(.1))
        # Bypass the helper's mock authenticator from live_fixture and use
        # the actual retained document/signature decoder for this account.
        def authenticate(*args):return worker.LocalTestnetEngine._live_original(self.engine,*args)
        try:
            with patch.object(runtime,'dispatch',side_effect=dispatch), \
                    patch.object(self.engine,'_write_live',side_effect=write), \
                    patch.object(self.engine,'_live_original',side_effect=authenticate), \
                    patch.object(self.engine,'_account_proof',side_effect=samples):
                with self.assertRaisesRegex(ValueError,'SYNTHETIC_AFTER_SIGN'):
                    self.engine.run_live(count=1,interval_seconds=1)
        finally:
            for thread in threads:thread.join(2)
        self.assertEqual(errors,[])
        self.assertTrue(signed.is_set())
        self.assertTrue(updated.is_set())
        self.assertEqual(completed_during_signing,[False])
        self.assertEqual(account.batch_count(),1)
        self.assertEqual(account.snapshot()['account']['balance_atomic'],'10064000')
        stored=worker.setup.read_public(str(self.root/'live-workload.json'))
        self.assertEqual(stored['state'],'INCOMPLETE')
        self.assertIn('signed_document_hash',stored['inflight'])

    def test_live_limits_and_missing_quorum_fail_before_any_signature(self):
        self.live_fixture()
        for count,interval in ((0,1),(101,1),(True,1),(1,0),(1,31),(100,30)):
            with self.subTest(count=count,interval=interval),self.assertRaisesRegex(ValueError,'LIVE_LIMIT'):
                self.engine.run_live(count=count,interval_seconds=interval)
        self.engine.stop_node(0);self.engine.stop_node(1)
        with self.assertRaisesRegex(ValueError,'NOT_READY'):
            self.engine.run_live(count=1,interval_seconds=1)
        self.assertFalse((self.root/'live-workload.json').exists())
        self.assertFalse(any(command=='protocol.account_sign' for runtime in FakeRuntime.made for command,_ in runtime.calls))

    def test_probe_later_verified_balance_progress_is_separate_from_historical_receipt(self):
        self.fixture()
        old=dict(schema=worker.PROBE_SCHEMA,state='VERIFIED',block='a'*64,genesis_hash=self.engine._manifest['genesis_hash'],
            after_sender=dict(nonce=1,balance=9,certificate_height=8),after_recipient=dict(nonce=0,balance=11,certificate_height=8))
        self.engine._write_probe(old)
        current_sender=dict(nonce=2,balance=12,certificate_height=12)
        current_recipient=dict(nonce=0,balance=13,certificate_height=12)
        with patch.object(self.engine,'_account_proof',side_effect=[current_sender,current_recipient]):
            result=self.engine.probe_transfer()
        self.assertTrue(result['historical_receipt_verified'])
        self.assertTrue(result['current_revalidated'])
        self.assertFalse(result['current_balances_match_probe'])
        self.assertEqual(result['after_sender'],old['after_sender'])
        self.assertEqual(result['fresh_sender'],current_sender)
        self.assertFalse(any(command=='protocol.account_sign' for command,_ in self.engine.runtimes[0].calls))
        self.engine._write_probe(old)
        with patch.object(self.engine,'_account_proof',side_effect=[dict(current_sender,nonce=1,certificate_height=8),current_recipient]):
            with self.assertRaisesRegex(ValueError,'STATE_CHANGED'):self.engine.probe_transfer()


if __name__=='__main__':
    unittest.main()
