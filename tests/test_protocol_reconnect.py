"""Same protected identities/idle plans with deterministic transport lifetimes.

No native actor, network or economic command runs. The existing disposable
signed-bootstrap fixture supplies real protected stores; transport/readiness,
timers and observer callbacks are explicit seams, not SDK acceptance evidence.
"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import Mock, patch

from backend import gg_financial_account as accounts, gg_protocol_connections as connections
from backend import gg_protocol_reconnect as reconnect, gg_protocol_runtime as runtime, gg_protocol_setup as setup
from tests import test_connection_wallet_persistence as persistence


class _Timer:
    created = []
    def __init__(self,seconds,callback,args=()):
        self.seconds=seconds;self.callback=callback;self.args=args;self.cancelled=False;self.daemon=False
        self.created.append(self)
    def start(self): pass
    def cancel(self): self.cancelled=True
    def fire(self): self.callback(*self.args)


class _Worker:
    created = []
    def __init__(self,*,target,args,name,daemon):
        self.target=target;self.args=args;self.name=name;self.daemon=daemon;self.created.append(self)
    def start(self): pass
    def run(self): self.target(*self.args)


class ProtocolReconnectTests(unittest.TestCase):
    def setUp(self):
        fixture = persistence.ConnectionWalletPersistenceTests()
        fixture.setUp();self.fixture=fixture
        def close_fixture():
            self.assertTrue(fixture.doCleanups(),'Disposable fixture cleanup failed')
        self.addCleanup(close_fixture)
        self.controller=fixture.controller;self.original=self.controller.dispatch
        self.runs=[];self.closed=[];self.signals=[];self.failures=[];self.ready=True;self.close_error=False
        self.stop_callbacks=[];self.delays=[];self.clock=100.;self.jump=None
        self.node=self.make_node(self.controller.node.profile)
        self.controller.node=self.node
        self.controller._thread=SimpleNamespace(join=lambda seconds:self.stop_callbacks.append('JOIN_OLD_WATCHER'),is_alive=lambda:False)
        self.addCleanup(patch.stopall)
        patch.object(self.controller,'dispatch',side_effect=self.dispatch).start()
        patch.object(self.controller,'snapshot',side_effect=self.snapshot).start()
        patch.object(reconnect.threading,'Timer',_Timer).start()
        patch.object(reconnect.time,'monotonic',side_effect=lambda:self.clock).start()
        patch.object(reconnect,'_wait',side_effect=self.wait).start()
        def retire_unrun_fake_worker():
            # Synthetic workers are intentionally not real threads. Retire a
            # queued fake operation as its real worker's finally would do.
            op=self.controller._reconnect_op
            if op is not None:
                op.cancel.set()
                if op.timer is not None:op.timer.cancel()
                self.controller._reconnect_op=None
        self.addCleanup(retire_unrun_fake_worker)
        _Timer.created=[];_Worker.created=[]

    def make_node(self,profile,*,role='LIGHT'):
        node=object.__new__(runtime.OwnedProtocolNode if role=='REPLICA' else runtime.LightProtocolNode)
        node.owner=self.controller.owner;node.profile=profile;node.anchor=deepcopy(self.fixture.bundle['pin'])
        node.role=role;node._node=object();node._fault='';node._proof_blocked=''
        node._transport=SimpleNamespace(alive=lambda:False)
        node.process_ready=Mock(return_value=role!='REPLICA' or self.ready)
        node.request_stop=lambda:self.signals.append(node)
        def close():
            self.closed.append(node)
            if self.close_error:raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
        node.close=close
        return node

    def snapshot(self):
        return {'protocol_network':{'reconnection':reconnect.observation(self.controller),
            'connection_generation':getattr(self.controller,'_connection_generation',0)}}

    def dispatch(self,command,args):
        if command!='protocol.run':
            self.assertNotIn(command,('protocol.operation_submit','protocol.submit_account','protocol.wallet_confirm',
                'protocol.account_sign','protocol.producer_open','protocol.mine_start','protocol.pool_payout_sign'))
            return self.original(command,args)
        config=setup.read_public(args['path']);self.runs.append(config)
        self.assertEqual(self.controller._thread,None,'old observer was not joined before replacement')
        self.assertFalse(config['producer']);self.assertFalse(config['account_submissions'])
        self.assertIsNone(config['mining']);self.assertFalse(config['pools']);self.assertIsNone(config['relay'])
        self.assertIsNone(config['pool_work'])
        if self.failures:
            error=self.failures.pop(0)
            if error is not None:raise error
        for name in config['account_profiles']:
            self.original('protocol.account_open',{'profile':name})
        profile=self.controller.replicas[config['native_profile']]
        node=self.make_node(profile,role=config['role'])
        reconnect.bind_node(self.controller,node)
        self.controller.node=node
        self.controller._cancel.clear();self.controller._error=''
        self.controller._view={'node_ready':self.ready,'connection_state':'CONNECTED',
            'state_root':'a'*64,'certificate_height':2,'network_contact_at':time.time()}
        self.controller._verified_node=node;self.controller._verified_epoch=node._node
        if config['role']=='REPLICA':reconnect.replica_handoff(self.controller,node)
        return {'state':'TEST_TRANSPORT_STARTED'}

    def wait(self,controller,op,seconds):
        self.delays.append(seconds);self.clock+=self.jump if self.jump is not None else seconds
        reconnect._identity(controller,op)

    def manual(self,**args):
        return self.controller.dispatch('protocol.reconnect',args)['protocol_network']['reconnection']

    def schedule(self,error='GG_PROTOCOL_RELAY_DISCONNECTED'):
        with patch.object(reconnect.threading,'Thread',_Worker):
            return reconnect.schedule(self.controller,self.controller.node,ValueError(error))

    def test_manual_reconnect_uses_same_saved_identity_wallet_and_updated_limits_without_economic_dispatch(self):
        account=self.controller.accounts['PhoneAccount'];address=account.public_address();profile=self.node.profile
        connections.configure({'connection':self.controller._connection_selection['connection_id'],
            'limits':{'cpu_percent':15,'threads':1}})
        result=self.manual()
        self.assertEqual(result['state'],'RESTORED');self.assertFalse(result['automatic'])
        self.assertEqual(len(self.runs),1);self.assertEqual(self.runs[0]['account_profiles'],['PhoneAccount'])
        self.assertIs(self.controller.node.profile,profile);self.assertIn('JOIN_OLD_WATCHER',self.stop_callbacks)
        self.assertEqual(self.runs[0]['owner_profile'],'PhoneOwner')
        self.assertGreater(getattr(self.controller,'_connection_generation',0),0)
        self.assertEqual(account.public_address(),address);self.assertEqual(account.batch_count(),0)
        settings=setup.read_public(str(Path(self.controller._connection_files.name)/'attempt-0'/'settings.json'))
        self.assertEqual(settings['resources']['owner_cpu_basis_points'],1500)
        account.close();self.controller.accounts.pop(account.name)
        cold=accounts.AccountProfile.open(account.name);self.addCleanup(cold.close)
        self.assertEqual(cold.public_address(),address);self.assertEqual(cold.anchor(),self.fixture.bundle['pin'])
        self.assertEqual(cold.batch_count(),0)

    def test_stale_foreign_nonsaved_or_busy_manual_requests_fail_before_stop(self):
        with self.assertRaisesRegex(ValueError,'RECONNECT_CANCELLED'):self.manual(expected_generation=7)
        with self.assertRaisesRegex(ValueError,'RECONNECT_SOURCE_CHANGED'):self.manual(connection='foreign')
        files=self.controller._connection_files;self.controller._connection_files=None
        with self.assertRaisesRegex(ValueError,'RECONNECT_CONNECTION_REQUIRED'):self.manual()
        self.controller._connection_files=files
        self.controller._uploads['PUBLIC pending upload']={}
        with self.assertRaisesRegex(ValueError,'RECONNECT_BUSY'):self.manual()
        self.controller._uploads.clear();self.controller.producer=object()
        with self.assertRaisesRegex(ValueError,'RECONNECT_BUSY'):self.manual()
        self.controller.producer=None
        self.assertEqual(self.closed,[]);self.assertEqual(self.runs,[]);self.assertEqual(self.signals,[])

    def test_uncertain_close_never_retries_close_or_starts_replacement(self):
        self.close_error=True
        result=self.manual()
        self.assertEqual(result['state'],'FAILED');self.assertEqual(result['last_error'],'GG_PROTOCOL_RELAY_STOP_PENDING')
        self.assertEqual(self.closed,[self.node]);self.assertEqual(self.runs,[])

    def test_process_ready_and_old_cache_do_not_claim_restored(self):
        self.ready=False;self.jump=46
        result=self.manual()
        self.assertEqual(result['state'],'FAILED');self.assertEqual(result['last_error'],'GG_PROTOCOL_RECONNECT_DEADLINE')
        self.assertEqual(len(self.runs),1)

    def test_automatic_transient_recovery_has_one_finite_three_attempt_allowance(self):
        self.failures=[ValueError('GG_PROTOCOL_RELAY_DISCONNECTED') for _ in range(3)]
        self.assertTrue(self.schedule());self.assertEqual(len(_Worker.created),1)
        self.assertFalse(self.schedule())
        _Worker.created[0].run()
        value=reconnect.observation(self.controller)
        self.assertEqual(value['state'],'FAILED');self.assertTrue(value['automatic']);self.assertEqual(value['attempt'],3)
        self.assertEqual(len(self.runs),3);self.assertEqual(self.delays,[1,2,4])
        self.assertTrue(self.controller._reconnect_auto_used)
        self.controller.node=self.node;self.controller._cancel.clear()
        self.assertFalse(self.schedule())

    def test_automatic_light_reconnect_keeps_the_active_device_limits(self):
        self.controller.stop_node()
        limits = {'cpu_percent':1,'threads':1,'memory_mb':512}
        connections.connect(self.controller,{'role':'LIGHT','limits':limits})
        limits['cpu_percent'] = 99
        connection_id = self.controller._connection_selection['connection_id']
        connections.configure({'connection':connection_id,'limits':{'cpu_percent':25,'threads':2}})

        self.assertTrue(self.schedule())
        _Worker.created[0].run()
        result = reconnect.observation(self.controller)
        self.assertEqual((result['state'],result['automatic']),('RESTORED',True))
        settings = setup.read_public(str(Path(self.controller._connection_files.name)/'attempt-0'/'settings.json'))
        self.assertEqual(settings['resources']['owner_cpu_basis_points'],100)
        self.assertEqual(settings['resources']['go_max_procs'],1)
        self.assertEqual(settings['resources']['owner_memory_bytes'],512*1024**2)
        self.assertEqual(connections.choices()['connections'][0]['limits'],{'cpu_percent':25,'threads':2})

    def test_proof_faults_conflicts_and_live_transport_recovering_never_schedule(self):
        for code in ('GG_PROTOCOL_CERTIFICATE_REWIND','GG_CONSENSUS_CONFLICTING_CERTIFICATE',
                     'GG_PROTOCOL_RELAY_IDENTITY','GG_PROTOCOL_LIGHT_STATE','GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED'):
            with self.subTest(code=code):self.assertFalse(self.schedule(code))
        self.node._proof_blocked='GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED'
        self.assertFalse(self.schedule());self.node._proof_blocked=''
        self.node._transport.alive=lambda:True
        self.assertFalse(self.schedule('GG_PROTOCOL_NODE_RECOVERING'))
        self.node._transport.alive=lambda:False
        self.assertTrue(self.schedule('GG_PROTOCOL_NODE_RECOVERING'))
        reconnect.cancel(self.controller)

    def test_cancel_before_worker_runs_never_stops_or_replaces_a_later_node(self):
        self.assertTrue(self.schedule());worker=_Worker.created[0]
        self.controller.request_stop()
        later=self.make_node(self.node.profile);self.controller.node=later
        self.controller._cancel.clear();self.signals.clear()
        worker.run()
        self.assertEqual(reconnect.observation(self.controller)['state'],'CANCELLED')
        self.assertIs(self.controller.node,later);self.assertEqual(self.closed,[]);self.assertEqual(self.signals,[])

    def test_late_watchdog_is_fenced_by_operation_node_generation_and_new_intent(self):
        self.assertTrue(self.schedule());op=self.controller._reconnect_op
        later=self.make_node(self.node.profile);self.controller.node=later
        reconnect._deadline(self.controller,op)
        self.assertEqual(self.signals,[]);self.assertFalse(op.cancel.is_set())
        self.controller.node=self.node
        reconnect.explicit_connect(self.controller,{})
        self.signals.clear();reconnect._deadline(self.controller,op)
        self.assertEqual(self.signals,[]);self.assertFalse(self.controller._reconnect_auto_used)

    def test_deadline_signals_only_current_owned_operation_and_marks_failure(self):
        self.assertTrue(self.schedule());op=self.controller._reconnect_op
        op.retirement_started=True
        reconnect._deadline(self.controller,op)
        self.assertTrue(op.cancel.is_set());self.assertEqual(self.signals,[self.node])
        value=reconnect.observation(self.controller)
        self.assertEqual(value['state'],'FAILED');self.assertEqual(value['last_error'],'GG_PROTOCOL_RECONNECT_DEADLINE')
        # A newly bound transport must also be cancellable before publication
        # as controller.node; it is already owned by this exact operation.
        entry=connections.read_catalog()['connections'][0]
        pending=self.make_node(self.node.profile)
        op=reconnect._Operation((entry,self.controller.owner,pending,'LIGHT',{},
            getattr(self.controller,'_connection_generation',0)),True)
        op.retirement_started=True;self.controller._reconnect_op=op
        self.controller.node=None;self.controller._codec_pending_light=pending
        self.signals.clear();reconnect._deadline(self.controller,op)
        self.assertTrue(op.cancel.is_set());self.assertEqual(self.signals,[pending])
        self.controller._codec_pending_light=None

    def test_completed_timer_and_old_verified_epoch_cannot_touch_or_restore_future_session(self):
        result=self.manual();self.assertEqual(result['state'],'RESTORED')
        timer=_Timer.created[-1];self.assertTrue(timer.cancelled)
        later=self.make_node(self.node.profile);self.controller.node=later;self.signals.clear()
        timer.fire();self.assertEqual(self.signals,[])
        prepared=(connections.read_catalog()['connections'][0],self.controller.owner,later,'LIGHT',{},
            getattr(self.controller,'_connection_generation',0))
        op=reconnect._Operation(prepared,False)
        self.assertFalse(reconnect._restored(self.controller,op))

    def test_rebased_internal_stop_requires_exact_generation_owner_and_saved_entry(self):
        self.assertTrue(self.schedule());op=self.controller._reconnect_op;op.thread=threading.get_ident()
        self.assertTrue(reconnect.stop_requested(self.controller));previous=op.generation
        self.controller._connection_generation=previous+2
        self.controller.node=None;self.controller._thread=None
        with self.assertRaisesRegex(ValueError,'RECONNECT_CANCELLED'):reconnect.stopped(self.controller)
        self.assertEqual(op.generation,previous)
        reconnect.cancel(self.controller)

    def test_queued_automatic_operation_never_stops_newly_started_economic_work(self):
        self.assertTrue(self.schedule());worker=_Worker.created[0]
        self.controller._transfers['PUBLIC foreground transfer']=SimpleNamespace(is_alive=lambda:True)
        worker.run()
        value=reconnect.observation(self.controller)
        self.assertEqual(value['state'],'FAILED');self.assertEqual(value['last_error'],'GG_PROTOCOL_RECONNECT_BUSY')
        self.assertEqual(self.closed,[]);self.assertEqual(self.signals,[]);self.assertEqual(self.runs,[])
        self.controller._transfers.clear()

    def test_queued_deadline_cancels_operation_without_signalling_new_foreground_work(self):
        self.assertTrue(self.schedule());op=self.controller._reconnect_op
        self.controller._transfers['PUBLIC foreground transfer']=SimpleNamespace(is_alive=lambda:True)
        reconnect._deadline(self.controller,op)
        self.assertTrue(op.cancel.is_set());self.assertEqual(self.signals,[]);self.assertEqual(self.closed,[])
        self.controller._transfers.clear()

    def test_preflight_time_spends_the_same_deadline_and_cannot_retire_after_expiry(self):
        original=reconnect._prepare
        def slow(controller,args,**options):
            result=original(controller,args,**options);self.clock+=46
            return result
        with patch.object(reconnect,'_prepare',side_effect=slow):
            result=self.manual()
        self.assertEqual(result['state'],'FAILED');self.assertEqual(result['last_error'],'GG_PROTOCOL_RECONNECT_DEADLINE')
        self.assertEqual(self.closed,[]);self.assertEqual(self.signals,[]);self.assertEqual(self.runs,[])

    def test_manual_reconnect_after_explicit_disconnect_resumes_last_exact_saved_connection(self):
        address=self.controller.accounts['PhoneAccount'].public_address();profile=self.node.profile
        self.controller.stop_node()
        self.assertIsNone(self.controller.node);self.assertIsNone(self.controller._connection_files)
        self.assertEqual(reconnect.observation(self.controller)['state'],'IDLE')
        value=self.manual()
        self.assertEqual(value['state'],'RESTORED');self.assertIs(self.controller.node.profile,profile)
        self.assertEqual(self.controller.accounts['PhoneAccount'].public_address(),address)
        self.assertEqual(self.controller.accounts['PhoneAccount'].batch_count(),0)
        self.assertEqual(len(self.runs),1)

    def test_replica_handoff_survives_long_sync_and_requires_later_verified_new_epoch(self):
        self.ready=False
        value=self.manual(role='REPLICA')
        replica=self.controller.node;monitor=self.controller._reconnect_monitor
        self.assertEqual(value['state'],'VERIFYING');self.assertEqual(value['max_attempts'],1)
        self.assertIsNone(self.controller._reconnect_op);self.assertIsNotNone(monitor)
        self.assertTrue(monitor.starting);self.assertTrue(_Timer.created[-1].cancelled)
        self.clock+=10000;self.signals.clear();_Timer.created[-1].fire()
        self.assertIs(self.controller.node,replica);self.assertEqual(self.signals,[])
        self.assertEqual(self.closed,[self.node]);self.assertEqual(len(self.runs),1)
        self.assertEqual(reconnect.observation(self.controller)['state'],'VERIFYING')
        replica._node=object();replica.process_ready.return_value=True
        reconnect.replica_started(self.controller,replica)
        reconnect.verified(self.controller,replica)
        self.assertEqual(reconnect.observation(self.controller)['state'],'VERIFYING')  # Old cached epoch is insufficient.
        self.controller._verified_node=replica;self.controller._verified_epoch=replica._node
        self.controller._view.update(node_ready=True,network_contact_at=time.time())
        reconnect.verified(self.controller,replica)
        self.assertEqual(reconnect.observation(self.controller)['state'],'RESTORED')
        self.assertIsNone(self.controller._reconnect_monitor);self.assertEqual(self.signals,[])

    def test_replica_observer_fault_releases_pending_status_without_restarting_or_stopping_node(self):
        self.ready=False
        self.assertEqual(self.manual(role='REPLICA')['state'],'VERIFYING')
        replica=self.controller.node
        for code,expected in (('GG_PROTOCOL_NODE_RECOVERING','VERIFYING'),
                              ('GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED','VERIFYING'),
                              ('GG_PROTOCOL_PROOF_INVALID','FAILED')):
            with patch.object(self.controller,'_poll',side_effect=ValueError(code)), \
                    patch.object(self.controller._cancel,'wait',return_value=True):
                self.controller._watch()
            self.assertEqual(reconnect.observation(self.controller)['state'],expected)
        self.assertEqual(reconnect.observation(self.controller)['last_error'],'GG_PROTOCOL_PROOF_INVALID')
        self.assertIsNone(self.controller._reconnect_monitor)
        self.assertIs(self.controller.node,replica)
        self.assertEqual(self.closed,[self.node]);self.assertEqual(self.signals,[self.node])
        self.assertEqual(len(self.runs),1)

    def test_light_readiness_wait_keeps_the_failure_of_this_transport(self):
        for blocked, first, expected in (
                ('', 'GG_PROTOCOL_RELAY_TIMEOUT', 'GG_PROTOCOL_RELAY_TIMEOUT'),
                ('GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED', 'GG_OWNED_PUBLIC_VERIFIER_DEADLINE',
                 'GG_OWNED_PUBLIC_VERIFIER_DEADLINE'),
                ('', 'GG_PROTOCOL_NODE_RECOVERING', 'GG_PROTOCOL_RELAY_DISCONNECTED')):
            with self.subTest(first=first):
                self.controller._error=''
                self.node._proof_blocked=blocked
                with patch.object(self.controller,'_poll',side_effect=[
                        ValueError(first), ValueError('GG_PROTOCOL_NODE_RECOVERING')]), \
                        patch.object(self.controller._cancel,'wait',side_effect=[False,True]), \
                        patch.object(reconnect,'schedule',return_value=False):
                    self.controller._watch()
                self.assertEqual(self.controller._error,expected)
                self.assertIs(self.controller.node,self.node)

    def test_stopped_replica_monitor_and_old_poll_cannot_restore_a_future_session(self):
        self.ready=False
        self.assertEqual(self.manual(role='REPLICA')['state'],'VERIFYING')
        replica=self.controller.node;monitor=self.controller._reconnect_monitor
        self.controller.request_stop()
        self.assertIsNone(self.controller._reconnect_monitor)
        future=self.make_node(replica.profile,role='REPLICA');self.controller.node=future
        future.process_ready.return_value=True;self.controller._cancel.clear()
        self.controller._verified_node=future;self.controller._verified_epoch=future._node
        self.controller._view.update(node_ready=True,network_contact_at=time.time())
        before=reconnect.observation(self.controller);self.signals.clear()
        reconnect.replica_started(self.controller,replica);reconnect.verified(self.controller,replica)
        reconnect.replica_failed(self.controller,replica,ValueError('GG_PROTOCOL_RELAY_DISCONNECTED'))
        _Timer.created[-1].fire()
        self.assertEqual(reconnect.observation(self.controller),before)
        self.assertNotEqual(before['state'],'RESTORED');self.assertIs(self.controller.node,future)
        self.assertIsNotNone(monitor);self.assertEqual(self.signals,[])


if __name__=='__main__':
    unittest.main()
