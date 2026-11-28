"""Declared caller/ownership seams only; no SDK process or signing evidence.

Kernel/event mechanics run separately in test_native_stop_control. These tests
exercise callers with explicit control results, including retained failure paths.
"""
from copy import deepcopy
import hashlib
import os
import subprocess
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_consensus as legacy
from backend import gg_consensus_process as shared
from backend import gg_protected_restore as restore
from backend import gg_native_process_policy as policy
from backend import gg_native_resources as resources
from backend import gg_native_stop_control as control
from backend.gg_protocol_diagnostics import failure
from backend.gg_protocol_node import OwnedProtocolNode


class _Node(shared.OwnedNativeRPC):
    def _owner_stopped(self):return False
    def _process_owner(self):return self.owner


def node_fixture():
    node=_Node();node.owner=SimpleNamespace(_failed=False)
    node.profile=SimpleNamespace(_failed=False)
    node._node={'process':Mock(stdin=Mock(),stdout=Mock()),'_ready':None,'_stop_epoch':object()}
    node._lock=threading.RLock();node._monitor_cancel=None;node._connection=None
    node._lease=Mock();node._epoch_stopping=False
    return node


class StopCallerTests(unittest.TestCase):
    def test_normal_controlled_stop_releases_only_after_exact_terminal_proof(self):
        node=node_fixture();epoch=node._node;process=epoch['process'];events=[]
        node._lease.close.side_effect=lambda:events.append('leaf')
        result={'state':'COOPERATIVE_TERMINAL','storage_close_asserted':False}
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}), \
                patch.object(control,'stop_and_wait',side_effect=lambda *a,**k:events.append('stop') or result) as stop, \
                patch.object(shared.termination,'process_terminal',side_effect=lambda p:events.append('terminal') or True), \
                patch.object(control,'close_after_terminal',side_effect=lambda *a,**k:events.append('event')) as close:
            node.stop()
        self.assertEqual(events,['stop','terminal','leaf','event'])
        stop.assert_called_once_with(process,epoch=epoch['_stop_epoch'])
        close.assert_called_once_with(process,epoch=epoch['_stop_epoch'])
        self.assertIsNone(node._node['process']);self.assertIsNone(node._lease)
        self.assertIs(node._last_native_stop,result);process.terminate.assert_not_called();process.kill.assert_not_called()

    def test_controlled_pending_never_closes_event_leaf_or_loses_epoch(self):
        node=node_fixture();epoch=node._node;lease=node._lease;process=epoch['process']
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}), \
                patch.object(control,'stop_and_wait',side_effect=control.NativeStopControlError('GG_NATIVE_STOP_PENDING')), \
                patch.object(control,'close_after_terminal') as close:
            with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_STOP_FAILED'):node.stop()
        self.assertIs(node._node,epoch);self.assertIs(node._lease,lease)
        lease.close.assert_not_called();close.assert_not_called();process.stdin.close.assert_not_called()

    def test_leaf_cleanup_failure_retains_controlled_epoch_and_event_for_retry(self):
        node=node_fixture();epoch=node._node;lease=node._lease;lease.close.side_effect=RuntimeError('PUBLIC leaf failure')
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}), \
                patch.object(control,'stop_and_wait',return_value={'terminal':True}), \
                patch.object(shared.termination,'process_terminal',return_value=True), \
                patch.object(control,'close_after_terminal') as close:
            with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_STOP_CLEANUP_FAILED'):node.stop()
        self.assertIs(node._node,epoch);self.assertIs(node._lease,lease);close.assert_not_called()

    def test_security_stop_has_zero_grace_and_finite_force_deadline(self):
        node=node_fixture();process=node._node['process'];epoch=node._node['_stop_epoch']
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}), \
                patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop, \
                patch.object(control,'close_after_terminal'),patch.object(shared.time,'monotonic',return_value=100), \
                patch.object(shared.termination,'process_terminal',return_value=True):node.stop(force=True)
        stop.assert_called_once_with(process,epoch=epoch,grace_deadline=100,force_deadline=103)

    def test_protocol_request_signals_exact_captured_epoch_without_terminate(self):
        node=object.__new__(OwnedProtocolNode);node._stop_signal=threading.Event();node._drop_connection=Mock()
        process=Mock();epoch=object();node._node={'process':process,'_stop_epoch':epoch}
        with patch.object(control,'request_stop',return_value={'ready':True}) as request:node.request_stop()
        request.assert_called_once_with(process,epoch=epoch);process.terminate.assert_not_called()
        self.assertTrue(node._stop_signal.is_set());self.assertTrue(node._epoch_stopping)

    def test_signal_failure_is_recorded_so_final_stop_can_force_but_binding_failure_is_not_ignored(self):
        node=object.__new__(OwnedProtocolNode);node._stop_signal=threading.Event();node._drop_connection=Mock()
        process=Mock();node._node={'process':process,'_stop_epoch':object()}
        with patch.object(control,'request_stop',side_effect=control.NativeStopControlError('GG_NATIVE_STOP_EVENT_SIGNAL_FAILED')):
            node.request_stop()
        self.assertEqual(node._native_stop_signal_error,'GG_NATIVE_STOP_EVENT_SIGNAL_FAILED')
        with patch.object(control,'request_stop',side_effect=control.NativeStopControlError('GG_NATIVE_STOP_EPOCH_CHANGED')):
            with self.assertRaisesRegex(control.NativeStopControlError,'EPOCH_CHANGED'):node.request_stop()
        process.terminate.assert_not_called()

    def test_start_guard_uses_original_epoch_even_if_controller_is_retargeted(self):
        node=node_fixture();old=Mock();old.poll.return_value=None;epoch=object()
        with patch.object(node,'_start_cancelled',return_value=True), \
                patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop, \
                patch.object(shared.time,'monotonic',return_value=100):
            shared.OwnedNativeRPC._guard_start(node,old,Mock(wait=Mock(return_value=False),is_set=Mock(return_value=False)),threading.Event(),200,epoch)
        stop.assert_called_once_with(old,epoch=epoch,grace_deadline=100,force_deadline=103);old.kill.assert_not_called()

    def test_paused_start_guards_do_not_shorten_ready_grace_after_ordinary_cancellation(self):
        for kind in ('common','protected'):
            with self.subTest(kind=kind):
                node=node_fixture();process=node._node['process'];process.poll.return_value=None
                entered=threading.Event();resume=threading.Event();cancel=threading.Event();errors=[];ready=[]
                def paused():
                    entered.set()
                    if not resume.wait(1):raise AssertionError('PUBLIC_GUARD_NOT_RESUMED')
                    return True
                if kind=='common':
                    epoch=node._node['_stop_epoch'];node._start_cancelled=Mock(side_effect=paused)
                    invoke=lambda:node._guard_start(process,cancel,threading.Event(),float('inf'),epoch)
                else:
                    resource=Mock(node=node,process=process,_protected_lifetimes=());resource.cancel=threading.Event();resource.cancel.set()
                    resource.current.side_effect=paused;epoch=resource
                    invoke=lambda:restore._guard_attempt(resource,cancel,threading.Event(),float('inf'))
                def run():
                    try:invoke()
                    except BaseException as error:errors.append(error)
                def stop(child,**kwargs):
                    self.assertEqual(ready,[True]);self.assertEqual(kwargs,{'epoch':epoch})
                    return {'terminal':True}
                with patch.object(resources,'matches',return_value=True), \
                        patch.object(shared.termination,'process_terminal',return_value=False), \
                        patch.object(control,'mark_ready',side_effect=lambda *a,**k:ready.append(True)), \
                        patch.object(control,'stop_and_wait',side_effect=stop) as stopped:
                    worker=threading.Thread(target=run);worker.start()
                    try:
                        self.assertTrue(entered.wait(1));control.mark_ready(process,epoch=epoch);resume.set();worker.join(1)
                        self.assertFalse(worker.is_alive());self.assertEqual(errors,[]);stopped.assert_called_once()
                    finally:resume.set();worker.join(1)

    def test_completed_guard_cancellation_cannot_mask_simultaneous_security_fault(self):
        for kind in ('common','protected'):
            for security in (False,True):
                with self.subTest(kind=kind,security=security):
                    node=node_fixture();process=node._node['process'];process.poll.return_value=None
                    cancel=Mock(wait=Mock(return_value=False),is_set=Mock(return_value=True));expired=threading.Event()
                    if kind=='common':
                        epoch=node._node['_stop_epoch'];node.profile._failed=security;node._start_cancelled=Mock(return_value=True)
                        invoke=lambda:node._guard_start(process,cancel,expired,200,epoch)
                    else:
                        resource=Mock(node=node,process=process,_protected_lifetimes=());resource.current.return_value=True
                        resource.cancel=threading.Event();resource.cancel.set();epoch=resource
                        if security:resource._check_identity.side_effect=ValueError('GG_OWNED_RECOVERY_ROOT_CHANGED')
                        invoke=lambda:restore._guard_attempt(resource,cancel,expired,200)
                    with patch.object(resources,'matches',return_value=True), \
                            patch.object(shared.termination,'process_terminal',return_value=False), \
                            patch.object(shared.time,'monotonic',return_value=100), \
                            patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop:invoke()
                    if security:stop.assert_called_once_with(process,epoch=epoch,grace_deadline=100,force_deadline=103)
                    else:stop.assert_not_called()

    def test_owner_watch_normal_close_and_resource_failure_have_distinct_stop_modes(self):
        for failed,matches,forced in ((False,True,False),(True,True,True),(False,False,True)):
            with self.subTest(failed=failed,matches=matches):
                node=node_fixture();node.profile._failed=failed;node.stop=Mock();node.close=Mock()
                with patch.object(node,'_start_cancelled',return_value=True),patch.object(resources,'matches',return_value=matches):
                    node._watch_owner(Mock(wait=Mock(return_value=False)))
                if forced:node.stop.assert_called_once_with(force=True)
                else:node.stop.assert_not_called()
                node.close.assert_called_once_with()

    def test_retired_resource_stops_only_retained_popen_and_original_resource_epoch(self):
        old=Mock(stdin=Mock(),stdout=Mock());new=Mock()
        node=SimpleNamespace(_lock=threading.RLock(),_node={'process':new},stop=Mock())
        resource=Mock(node=node,process=old,lease=Mock());resource.current.return_value=False
        with patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop, \
                patch.object(control,'close_after_terminal') as close, \
                patch.object(restore.termination,'process_terminal',return_value=True):restore._stop_attempt(resource)
        stop.assert_called_once_with(old,epoch=resource);close.assert_called_once_with(old,epoch=resource)
        node.stop.assert_not_called();new.terminate.assert_not_called();new.kill.assert_not_called()

    def test_resource_request_signals_retained_process_without_retargeting_node(self):
        resource=object.__new__(restore._HandoffResource);resource.cancel=threading.Event();resource.process=Mock()
        newer=Mock();resource.node=SimpleNamespace(_node={'process':newer})
        with patch.object(control,'request_stop',return_value={'ready':True}) as stop:resource.request_stop()
        stop.assert_called_once_with(resource.process,epoch=resource)
        resource.process.terminate.assert_not_called();newer.terminate.assert_not_called();self.assertTrue(resource.cancel.is_set())

    def test_owned_start_guard_aborts_old_bound_child_even_after_retarget(self):
        resource=Mock(node=Mock(),process=Mock(),_protected_lifetimes=());resource.current.return_value=False
        resource.cancel=threading.Event();expired=threading.Event()
        with patch.object(restore.termination,'process_terminal',return_value=False), \
                patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop, \
                patch.object(restore.time,'monotonic',return_value=100):
            restore._guard_attempt(resource,Mock(wait=Mock(return_value=False),is_set=Mock(return_value=False)),expired,200)
        stop.assert_called_once_with(resource.process,epoch=resource,grace_deadline=100,force_deadline=103)
        resource.process.kill.assert_not_called();self.assertFalse(expired.is_set())

    def test_legacy_control_pending_retains_exact_epoch_leaf_and_event(self):
        process=Mock();lease=Mock();node={'process':process,'lease':lease,'_stop_epoch':object(),'_ready':object()}
        with patch.object(legacy,'_nodes',[node]),patch.object(legacy,'_drop_connection'), \
                patch.object(control,'stop_and_wait',side_effect=control.NativeStopControlError('GG_NATIVE_STOP_PENDING')), \
                patch.object(control,'close_after_terminal') as close:
            with self.assertRaisesRegex(ValueError,'GG_CONSENSUS_STOP_FAILED'):legacy._stop_process(0)
        self.assertIs(node['process'],process);self.assertIs(node['lease'],lease)
        lease.close.assert_not_called();close.assert_not_called();process.kill.assert_not_called()

    def test_rejected_containment_forces_only_created_bound_child(self):
        process=Mock(spec=subprocess.Popen,pid=17);process.poll.return_value=None
        with patch.object(policy,'_owner_open',return_value=False), \
                patch.object(control,'stop_and_wait',return_value={'terminal':True}) as stop, \
                patch.object(control,'close_after_terminal') as close,patch.object(policy.time,'monotonic',return_value=100):
            with self.assertRaisesRegex(ValueError,'GG_NATIVE_OWNER_CLOSED_OR_UNOWNED'):policy.contain_owned_native(process,object())
        stop.assert_called_once_with(process,grace_deadline=100,force_deadline=103);close.assert_called_once_with(process)

    def test_containment_error_survives_unproved_child_exit(self):
        process=Mock(spec=subprocess.Popen,pid=17);process.poll.return_value=None
        pending=control.NativeStopControlError('GG_NATIVE_STOP_PENDING')
        with patch.object(policy,'_owner_open',return_value=False), \
                patch.object(control,'stop_and_wait',side_effect=pending) as stop, \
                patch.object(control,'close_after_terminal') as close, \
                patch.object(policy.time,'monotonic',return_value=100):
            with self.assertRaisesRegex(ValueError,'^GG_NATIVE_OWNER_CLOSED_OR_UNOWNED$') as caught:
                policy.contain_owned_native(process,object())
        report=failure(caught.exception)
        self.assertEqual(report['causes'][0]['code'],'GG_NATIVE_OWNER_CLOSED_OR_UNOWNED')
        self.assertEqual(report['cleanup'],[{'type':'NativeStopControlError','code':'GG_NATIVE_STOP_PENDING'}])
        stop.assert_called_once_with(process,grace_deadline=100,force_deadline=103)
        close.assert_not_called();process.kill.assert_not_called()

    def test_restore_watch_security_failure_forces_exact_resource(self):
        for error,failed,force in (('GG_NATIVE_START_PROFILE_UNAVAILABLE',False,False),
                ('GG_VALIDATOR_START_CANCELLED',False,False),('GG_OWNED_RESTORE_EPOCH_CHANGED',False,False),
                ('GG_OWNED_RECOVERY_ROOT_CHANGED',False,True),('GG_NATIVE_START_PROFILE_UNAVAILABLE',True,True)):
            resource=Mock(node=object(),_protected_owners=(SimpleNamespace(_failed=failed),))
            resource.current.return_value=True;resource.check.side_effect=ValueError(error)
            with patch.object(resources,'matches',return_value=True),patch.object(restore,'_stop_attempt') as stop:
                restore._watch_attempt_owner(resource,Mock(wait=Mock(return_value=False)))
            if force:stop.assert_called_once_with(resource,force=True);resource.close.assert_not_called()
            else:resource.close.assert_called_once_with();stop.assert_not_called()

    def test_normal_cancellation_cannot_mask_changed_root_in_watcher(self):
        resource=Mock(node=object(),_protected_owners=(SimpleNamespace(_failed=False),))
        resource.current.return_value=True;resource.check.side_effect=ValueError('GG_VALIDATOR_START_CANCELLED')
        resource._check_identity.side_effect=ValueError('GG_OWNED_RECOVERY_ROOT_CHANGED')
        with patch.object(resources,'matches',return_value=True),patch.object(restore,'_stop_attempt') as stop:
            restore._watch_attempt_owner(resource,Mock(wait=Mock(return_value=False)))
        stop.assert_called_once_with(resource,force=True);resource.close.assert_not_called()


class _ControlScenario:
    """Explicit deterministic event/terminal seams; no kernel or SDK claim."""
    def __init__(self,ready,delays=None):
        self.now=100.;self.ready=ready;self.delays=delays or {};self.prepared={};self.forced={};self.events=[]
    def prepare(self,process,*,grace_deadline,force_deadline):
        self.events.append(('signal',process,self.now))
        if process not in self.ready:return False
        old=self.prepared.get(process,{'grace_deadline':self.now+(4 if self.ready[process] else 0),
            'force_deadline':self.now+(7 if self.ready[process] else 3)})
        state={'grace_deadline':min(old['grace_deadline'],grace_deadline),
            'force_deadline':min(old['force_deadline'],force_deadline)}
        self.prepared[process]=state;return state
    def terminal(self,process):
        if process not in self.ready:return process.kill.called
        return process in self.forced and self.now>=self.forced[process]+self.delays.get(process,0)
    def force(self,process):
        state=self.prepared[process]
        if not self.terminal(process) and self.now>=state['grace_deadline'] and process not in self.forced:
            self.forced[process]=self.now;self.events.append(('force',process,self.now))
        return {**state,'terminal':self.terminal(process),'force_attempted':process in self.forced,
            'forced':process in self.forced}
    def wait(self,process,seconds):
        self.events.append(('wait',process,self.now,seconds))
        if self.terminal(process):return 0
        self.now+=seconds
        if self.terminal(process):return 0
        raise subprocess.TimeoutExpired('PUBLIC owned group policy fixture',seconds)


class GroupStopTests(unittest.TestCase):
    def group(self,children):
        group=policy._Group.__new__(policy._Group);group._lock=threading.RLock();group._kernel=Mock()
        group._job=object();group._closed=False;group._children=set(children);group._stop_deadlines=None
        group._kernel.CloseHandle.return_value=True;self.addCleanup(group._children.clear)
        return group

    def run_group(self,group,scenario,*,force=False,job_close=True):
        def close_job(job):
            self.assertTrue(all(scenario.terminal(p) for p in group._children))
            scenario.events.append(('job',job,scenario.now));return job_close
        with patch.object(control,'prepare_stop',side_effect=scenario.prepare), \
                patch.object(control,'force_if_due',side_effect=scenario.force), \
                patch.object(control,'stop_and_wait',side_effect=AssertionError('GROUP_MUST_NOT_SERIAL_WAIT')), \
                patch.object(control,'close_after_terminal',side_effect=lambda p:scenario.events.append(('event',p,scenario.now))), \
                patch.object(policy.termination,'process_terminal',side_effect=scenario.terminal), \
                patch.object(policy.termination,'wait_process_terminal',side_effect=scenario.wait), \
                patch.object(policy.time,'monotonic',side_effect=lambda:scenario.now), \
                patch.object(group._kernel,'CloseHandle',side_effect=close_job):group.close(force=force)

    def test_all_unresponsive_sdk_are_forced_at_shared_grace_before_delayed_first_wait(self):
        sdk=[Mock(),Mock()];transport=Mock();group=self.group([*sdk,transport])
        scenario=_ControlScenario(dict.fromkeys(sdk,True),{sdk[0]:2.9,sdk[1]:.1})
        self.run_group(group,scenario)
        self.assertEqual(scenario.forced,{sdk[0]:104,sdk[1]:104})
        force_indexes=[i for i,e in enumerate(scenario.events) if e[0]=='force']
        force_waits=[i for i,e in enumerate(scenario.events) if e[0]=='wait' and e[2]>=104]
        self.assertLess(max(force_indexes),min(force_waits))
        signals=[i for i,e in enumerate(scenario.events) if e[0]=='signal']
        self.assertLess(max(signals),min(i for i,e in enumerate(scenario.events) if e[0]=='wait'))
        self.assertLessEqual(scenario.now,107);self.assertEqual(scenario.events[-1][0],'job')
        transport.kill.assert_called_once_with();self.assertEqual(group._children,set());self.assertIsNone(group._job)

    def test_all_pre_ready_are_forced_immediately_before_any_force_wait(self):
        children=[Mock(),Mock()];group=self.group(children)
        scenario=_ControlScenario(dict.fromkeys(children,False),{children[0]:2.9,children[1]:.1})
        self.run_group(group,scenario)
        self.assertEqual(scenario.forced,dict.fromkeys(children,100))
        forces=[i for i,e in enumerate(scenario.events) if e[0]=='force']
        self.assertLess(max(forces),min(i for i,e in enumerate(scenario.events) if e[0]=='wait'))
        self.assertLessEqual(scenario.now,103);self.assertIsNone(group._job)

    def test_mixed_pre_ready_and_ready_keep_their_distinct_original_deadlines(self):
        startup=Mock();ready=Mock();group=self.group([startup,ready])
        scenario=_ControlScenario({startup:False,ready:True},{startup:2.9,ready:.1})
        self.run_group(group,scenario)
        self.assertEqual(scenario.forced,{startup:100,ready:104})
        self.assertEqual(scenario.prepared[startup]['force_deadline'],103)
        self.assertEqual(scenario.prepared[ready]['force_deadline'],107)

    def test_pre_ready_pending_is_not_rewaited_to_the_normal_seven_second_group_limit(self):
        children=[Mock(),Mock()];group=self.group(children)
        scenario=_ControlScenario(dict.fromkeys(children,False),dict.fromkeys(children,float('inf')))
        with self.assertRaisesRegex(RuntimeError,'GROUP_STOP_FAILED'):self.run_group(group,scenario)
        self.assertEqual(scenario.now,103);self.assertEqual(group._stop_deadlines,(104,107))
        self.assertEqual(scenario.forced,dict.fromkeys(children,100));self.assertEqual(group._children,set(children))

    def test_paused_normal_close_cannot_rewait_a_concurrently_shortened_pending_sdk(self):
        children=[Mock(),Mock()];group=self.group(children)
        scenario=_ControlScenario(dict.fromkeys(children,True),dict.fromkeys(children,float('inf')))
        entered=threading.Event();resume=threading.Event();errors=[];original_wait=scenario.wait
        def normal_close():
            try:group.close()
            except BaseException as error:errors.append(error)
        worker=threading.Thread(target=normal_close)
        def paused_wait(process,seconds):
            if threading.current_thread() is worker and not entered.is_set():
                entered.set()
                if not resume.wait(1):raise AssertionError('PUBLIC_NORMAL_CLOSER_NOT_RESUMED')
            return original_wait(process,seconds)
        with patch.object(control,'prepare_stop',side_effect=scenario.prepare), \
                patch.object(control,'force_if_due',side_effect=scenario.force), \
                patch.object(control,'close_after_terminal') as close, \
                patch.object(policy.termination,'process_terminal',side_effect=scenario.terminal), \
                patch.object(policy.termination,'wait_process_terminal',side_effect=paused_wait), \
                patch.object(policy.time,'monotonic',side_effect=lambda:scenario.now):
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                with self.assertRaisesRegex(RuntimeError,'GROUP_STOP_FAILED'):group.close(force=True)
                resume.set();worker.join(1);self.assertFalse(worker.is_alive())
                self.assertEqual(len(errors),1);self.assertRegex(str(errors[0]),'GG_NATIVE_GROUP_STOP_FAILED')
                # One already-entered <=50ms kernel slice is the only possible
                # scheduling overrun; the old extra four-second wait is absent.
                self.assertLessEqual(scenario.now,103.051);close.assert_not_called()
            finally:resume.set();worker.join(1)
        self.assertEqual(group._stop_deadlines,(100,103));self.assertEqual(group._children,set(children))
        group._kernel.CloseHandle.assert_not_called()

    def test_force_is_shared_zero_grace_and_a_retry_cannot_renew_deadlines(self):
        children=[Mock(),Mock()];group=self.group(children);job=group._job
        scenario=_ControlScenario(dict.fromkeys(children,True),dict.fromkeys(children,float('inf')))
        with self.assertRaisesRegex(RuntimeError,'STOP_FAILED'):self.run_group(group,scenario,force=True)
        self.assertEqual(scenario.forced,dict.fromkeys(children,100));self.assertEqual(group._stop_deadlines,(100,103))
        self.assertIs(group._job,job);self.assertEqual(group._children,set(children))
        self.assertFalse(any(e[0] in {'event','job'} for e in scenario.events))
        scenario.now=120;scenario.delays=dict.fromkeys(children,0);self.run_group(group,scenario)
        self.assertTrue(all(state=={'grace_deadline':100,'force_deadline':103} for state in scenario.prepared.values()))
        self.assertEqual(scenario.forced,dict.fromkeys(children,100))

    def test_failed_job_close_retains_exact_group_references(self):
        process=Mock();group=self.group([process]);job=group._job;scenario=_ControlScenario({process:True})
        with self.assertRaisesRegex(RuntimeError,'GROUP_CLOSE_FAILED'):self.run_group(group,scenario,job_close=False)
        self.assertIs(group._job,job);self.assertEqual(group._children,{process})

    def test_resource_control_failure_uses_forced_close(self):
        group=self.group([]);group._resources=resources.LOW
        with patch.object(group,'_set_cpu',side_effect=RuntimeError('PUBLIC query failure')),patch.object(group,'close') as close:
            with self.assertRaisesRegex(RuntimeError,'PUBLIC query failure'):group.set_cpu(50)
        close.assert_called_once_with(force=True)


class ReadyBindingTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows event-bound SDK launch seam')
    def test_common_launch_requires_marker_and_marks_only_after_full_ready_checks(self):
        node=node_fixture();node.binary=Path('/PUBLIC-unused-native');node.profile.root=Path('/PUBLIC-unused-profile')
        node._node={'process':None,'_ready':None}
        node.settings={'resources':resources.LOW.wire()};node.member={'host':'127.0.0.1','p2p_port':23451}
        node._unchanged=Mock();node._native_bootstrap=Mock(return_value={'public_fixture':'no signer bytes'})
        node._native_ready=lambda p:{'pid':p.pid,'rpc_port':node.rpc_port,'p2p_port':23451}
        node._native_forbidden_ports=lambda:{23451};node._owned=lambda:True;events=[]
        node._check_start=Mock(side_effect=lambda:events.append('check'))
        node._status=Mock(side_effect=lambda:events.append('status'))
        node._after_native_start=Mock(side_effect=lambda:events.append('after'))
        node.snapshot=lambda:{'public_lifecycle_seam':True};process=Mock(pid=17);process.poll.return_value=None
        reserve=Mock();reserve.getsockname.return_value=('127.0.0.1',23450)
        intent=Mock(fresh=False);reservation=Mock(__enter__=Mock(return_value=intent),__exit__=Mock(return_value=False))
        observed=[]
        def read_ready(epoch,child,expected):
            observed.append(deepcopy(expected));epoch['_ready']={'process':child,'resources':resources.LOW.ready()}
        class Thread:
            def __init__(self,*,target,args=(),name='',**kwargs):self.target=target;self.args=args;self.name=name;self.ident=None
            def start(self):
                if self.name=='GG-owned-validator-ready':self.target(*self.args)
            def join(self,timeout=None):pass
        def mark(child,*,epoch):
            self.assertEqual(events[-3:],['status','after','check']);events.append('mark')
        with patch.object(shared,'native_start_budget',return_value={'seconds':12}), \
                patch.object(shared,'_reserve_p2p_endpoint',return_value=reserve),patch.object(shared.socket,'socket',return_value=reserve), \
                patch.object(shared,'contain_owned_native',return_value=Mock()),patch.object(shared,'NativeStartReservation',return_value=reservation), \
                patch.object(shared.threading,'Thread',Thread),patch.object(legacy,'_read_ready',side_effect=read_ready), \
                patch.object(control,'popen',return_value=process) as spawn, \
                patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}), \
                patch.object(control,'mark_ready',side_effect=mark) as marked:
            self.assertEqual(node._launch_native(),{'public_lifecycle_seam':True})
        self.assertEqual(observed[0]['stop_control'],control.CONTROL)
        self.assertIs(spawn.call_args.kwargs['epoch'],node._node['_stop_epoch'])
        marked.assert_called_once_with(process,epoch=node._node['_stop_epoch']);self.assertEqual(events.count('mark'),1)

    def test_restore_ready_requires_exact_control_marker_but_does_not_mark_ready(self):
        node=SimpleNamespace(settings={'resources':resources.LOW.wire()});process=Mock(pid=17)
        frame={'schema':'gg.consensus.protocol-ready.v1','pid':17}
        node._native_ready=lambda p:deepcopy(frame);ready=resources.readiness(node,deepcopy(frame))
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}),patch.object(control,'mark_ready') as mark:
            for marker in (None,'UNSUPPORTED'):
                changed=deepcopy(ready)
                if marker is not None:changed['stop_control']=marker
                with self.assertRaisesRegex(ValueError,'GG_OWNED_RESTORE_READY'):restore._validated_ready_frame(node,process,changed)
            accepted=restore._validated_ready_frame(node,process,{**ready,'stop_control':control.CONTROL})
        self.assertIs(accepted['process'],process);mark.assert_not_called()

    def test_prepared_requires_marker_without_granting_ready_or_changing_ack(self):
        process=Mock(pid=17);node=SimpleNamespace(settings={'resources':resources.LOW.wire()})
        node._native_ready=lambda p:{'schema':'gg.consensus.protocol-ready.v1','pid':p.pid}
        node._alive=lambda:True;node._owned_endpoint=Mock(return_value=True);node._status=Mock()
        resource=Mock(node=node,process=process,resources=resources.LOW,epoch={},rpc_port=23450,
            anchor={'genesis_hash':'a'*64},attempt='b'*32,profile=SimpleNamespace(root=Path('/PUBLIC-unused-profile')))
        resource.cancel=threading.Event()
        frame=resources.readiness(node,node._native_ready(process))
        frame.update(schema='gg.consensus.protocol-prepared.v1',consensus_signing=False)
        with patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}),patch.object(control,'mark_ready') as mark:
            with self.assertRaisesRegex(ValueError,'GG_OWNED_RECOVERY_PREPARED'):restore._ack_prepared_protocol(resource,frame)
            process.stdin.write.assert_not_called()
            restore._ack_prepared_protocol(resource,{**frame,'stop_control':control.CONTROL})
        mark.assert_not_called();process.stdin.write.assert_called_once();process.stdin.close.assert_called_once()
        self.assertEqual(set(resource.epoch),{'_prepared'})

    def test_legacy_requires_exact_ready_and_rpc_identity_before_control_ready(self):
        process=Mock();epoch=object();public='a'*64;node={'process':process,'_ready':None,'_stop_epoch':epoch,'node_id':'b'*40}
        status={'node_info':{'network':'PUBLIC-chain','id':node['node_id']},
            'validator_info':{'address':hashlib.sha256(bytes.fromhex(public)).digest()[:20].hex()}}
        with patch.object(legacy,'_nodes',[node]),patch.object(legacy,'_genesis',{'chain_id':'PUBLIC-chain','validators':[public]}), \
                patch.object(legacy,'_owned',return_value=True),patch.object(legacy,'_rpc',return_value=status), \
                patch.object(control,'expected_fields',return_value={'stop_control':control.CONTROL}),patch.object(control,'mark_ready') as mark:
            with self.assertRaisesRegex(ValueError,'READY_REQUIRED'):legacy._status(0)
            mark.assert_not_called();node['_ready']={'process':process}
            wrong=deepcopy(status);wrong['node_info']['network']='OTHER-chain'
            with patch.object(legacy,'_rpc',return_value=wrong):
                with self.assertRaisesRegex(ValueError,'NODE_IDENTITY'):legacy._status(0)
            mark.assert_not_called();self.assertIs(legacy._status(0),status)
        mark.assert_called_once_with(process,epoch=epoch)


if __name__=='__main__':unittest.main()
