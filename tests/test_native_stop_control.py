"""Actual disposable Windows Python children; no SDK, profiles or networking."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import importlib.util
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend import gg_native_stop_control as stop
from backend import gg_process_termination as termination
from backend.test_artifact_budget import ArtifactBudget


CHILD = r'''
import ctypes,json,os,sys,time
from ctypes import wintypes as w
value=os.environ['GG_NATIVE_STOP_EVENT_HANDLE']
handle=int(value)
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.WaitForSingleObject.restype=w.DWORD
k.SetEvent.argtypes=[w.HANDLE];k.SetEvent.restype=w.BOOL
k.GetHandleInformation.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)];k.GetHandleInformation.restype=w.BOOL
flags=w.DWORD()
valid=bool(k.GetHandleInformation(handle,ctypes.byref(flags)))
initial=k.WaitForSingleObject(handle,0)==258
ctypes.set_last_error(0)
denied=not k.SetEvent(handle) and ctypes.get_last_error()==5
result=dict(bound=valid,canonical=value==str(handle) and handle>0,
    initially_unsignalled=initial,signal_right_denied=denied)
if 'TEST_EXTRA_SYNC_HANDLE' in os.environ:
    extra=w.DWORD()
    result['extra_explicit_handle_valid']=bool(k.GetHandleInformation(int(os.environ['TEST_EXTRA_SYNC_HANDLE']),ctypes.byref(extra)))
print(json.dumps(result),flush=True)
if sys.argv[1]=='wait':
    raise SystemExit(0 if k.WaitForSingleObject(handle,15000)==0 else 9)
if sys.argv[1]=='ignore':time.sleep(15)
'''


@unittest.skipUnless(os.name == 'nt', 'Windows event implementation')
class NativeStopControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-stop-control-test-')
        self.budget = ArtifactBudget(Path(self.temp.name));self.budget.__enter__()
        self.children = []
        self.threads = []
        self.addCleanup(self.cleanup)

    def cleanup(self):
        problem = None
        for process in reversed(self.children):
            try:
                if not termination.process_terminal(process):
                    # Test owns this exact child; never a searched PID.
                    stop._kernel().TerminateProcess(process._handle, 1)
                termination.wait_process_terminal(process, 3)
                stop.close_after_terminal(process)
                for pipe in (process.stdin, process.stdout, process.stderr):
                    if pipe is not None:pipe.close()
                process._handle.Close()
            except BaseException as error:problem = error
        for thread in self.threads:
            thread.join(1)
            if thread.is_alive():problem=AssertionError('OWNED_READER_OR_WAITER_NOT_TERMINAL')
        try:self.budget.__exit__(None,None,None)
        finally:self.temp.cleanup()
        if problem is not None:raise problem

    def spawn(self, mode='wait', *, epoch=None, **kwargs):
        epoch = object() if epoch is None else epoch
        selected = dict(cwd=self.budget.path, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW)
        selected.update(kwargs)
        process=stop.popen([sys.executable,'-I','-B','-c',CHILD,mode],epoch=epoch,**selected)
        self.children.append(process)
        messages=queue.Queue()
        reader=threading.Thread(target=lambda:messages.put(process.stdout.readline()),daemon=True)
        self.threads.append(reader)
        reader.start()
        try:body=json.loads(messages.get(timeout=3))
        finally:reader.join(.1)
        fields={'bound','canonical','initially_unsignalled','signal_right_denied'}
        if 'TEST_EXTRA_SYNC_HANDLE' in selected.get('env',{}):fields.add('extra_explicit_handle_valid')
        self.assertEqual(set(body),fields)
        self.assertTrue(all(body.values()))
        return process,epoch

    def test_import_has_no_dll_or_process_effect(self):
        spec=importlib.util.spec_from_file_location('gg_stop_import_probe',Path(stop.__file__))
        module=importlib.util.module_from_spec(spec)
        with patch.object(ctypes,'WinDLL',side_effect=AssertionError('DLL_AT_IMPORT')), \
                patch.object(subprocess,'Popen',side_effect=AssertionError('PROCESS_AT_IMPORT')):
            spec.loader.exec_module(module)
        self.assertIsNone(module._KERNEL);self.assertEqual(module._REGISTRY,{})

    def test_child_wait_only_parent_modify_only_and_explicit_ready(self):
        process,epoch=self.spawn()
        self.assertEqual(stop.expected_fields(process),{'stop_control':'WINDOWS_EVENT_V1'})
        self.assertFalse(stop.is_ready(process))
        control=stop._REGISTRY[process]
        self.assertIsNone(control.child_event)
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        kernel.WaitForSingleObject.restype=wintypes.DWORD
        ctypes.set_last_error(0)
        self.assertEqual(kernel.WaitForSingleObject(control.parent_event,0),0xffffffff)
        self.assertEqual(ctypes.get_last_error(),5)
        self.assertTrue(stop.mark_ready(process,epoch=epoch))
        result=stop.stop_and_wait(process,epoch=epoch)
        self.assertEqual(result['state'],'COOPERATIVE_TERMINAL')
        self.assertTrue(result['terminal']);self.assertFalse(result['forced'])
        self.assertFalse(result['storage_close_asserted'])
        self.assertTrue(stop.close_after_terminal(process,epoch=epoch))
        self.assertEqual(stop.expected_fields(process),{})
        self.assertFalse(stop.close_after_terminal(process))

    def test_once_signal_and_same_first_deadlines(self):
        process,epoch=self.spawn('ignore');stop.mark_ready(process,epoch=epoch)
        control=stop._REGISTRY[process];actual=control.kernel;calls=[]
        class CountSignals:
            def __getattr__(self,name):return getattr(actual,name)
            def SetEvent(self,handle):calls.append(True);return actual.SetEvent(handle)
        control.kernel=CountSignals()
        with patch.object(stop,'_clock',return_value=100):first=stop.request_stop(process)
        with patch.object(stop,'_clock',return_value=103):second=stop.request_stop(process)
        self.assertEqual(first,second);self.assertEqual(first['grace_deadline'],104)
        self.assertEqual(first['force_deadline'],107);self.assertEqual(len(calls),1)
        with patch.object(stop,'_clock',return_value=104.1):
            result=stop.stop_and_wait(process,grace_deadline=999,force_deadline=999)
        self.assertEqual(result['state'],'FORCED_TIMEOUT')
        self.assertEqual(result['grace_deadline'],104);self.assertEqual(result['force_deadline'],107)

    def test_pre_ready_abort_has_no_four_second_grace(self):
        process,_=self.spawn('ignore');began=time.monotonic()
        result=stop.stop_and_wait(process)
        self.assertEqual(result['state'],'FORCED_STARTUP_ABORT');self.assertTrue(result['forced'])
        self.assertLess(time.monotonic()-began,1)
        self.assertAlmostEqual(result['force_deadline']-result['grace_deadline'],3)

    def test_ready_real_grace_expires_once_before_forced_timeout(self):
        process,_=self.spawn('ignore');stop.mark_ready(process)
        began=time.monotonic();first=stop.request_stop(process)
        time.sleep(.05);self.assertEqual(stop.request_stop(process),first)
        result=stop.stop_and_wait(process)
        elapsed=time.monotonic()-began
        self.assertEqual(result['state'],'FORCED_TIMEOUT')
        self.assertGreaterEqual(elapsed,3.8);self.assertLess(elapsed,7.2)

    def test_request_is_nonblocking_during_concurrent_wait(self):
        process,_=self.spawn('ignore');stop.mark_ready(process)
        result=[];failure=[];now=time.monotonic()
        def wait():
            try:result.append(stop.stop_and_wait(process,grace_deadline=now+.3,force_deadline=now+1))
            except BaseException as error:failure.append(error)
        worker=threading.Thread(target=wait);self.threads.append(worker);worker.start()
        end=time.monotonic()+1
        while stop._REGISTRY[process].first_stop is None and time.monotonic()<end:time.sleep(.001)
        began=time.monotonic();request=stop.request_stop(process)
        self.assertLess(time.monotonic()-began,.1)
        worker.join(2);self.assertFalse(worker.is_alive());self.assertFalse(failure)
        self.assertEqual(result[0]['grace_deadline'],request['grace_deadline'])

    def test_group_signals_all_then_shared_deadlines_do_not_multiply(self):
        processes=[self.spawn('ignore')[0] for _ in range(2)]
        for process in processes:stop.mark_ready(process)
        began=time.monotonic();plans=[stop.request_stop(process) for process in processes]
        grace=min(plan['grace_deadline'] for plan in plans)
        force=min(plan['force_deadline'] for plan in plans)
        # Explicit shorter group fixture envelope, not a change to the default.
        grace=min(grace,began+.15);force=min(force,began+1)
        for process in processes:
            self.assertTrue(stop.stop_and_wait(process,grace_deadline=grace,force_deadline=force)['terminal'])
        self.assertLess(time.monotonic()-began,1.2)

    def test_old_epoch_and_sibling_cannot_signal_new_attempt(self):
        first,old_epoch=self.spawn();second,new_epoch=self.spawn()
        stop.mark_ready(first,epoch=old_epoch);stop.mark_ready(second,epoch=new_epoch)
        with self.assertRaisesRegex(stop.NativeStopControlError,'EPOCH_CHANGED'):
            stop.request_stop(second,epoch=old_epoch)
        self.assertIsNone(stop._REGISTRY[second].first_stop)
        stop.stop_and_wait(first);stop.close_after_terminal(first)
        self.assertFalse(stop.request_stop(first));self.assertFalse(termination.process_terminal(second))
        stop.stop_and_wait(second,epoch=new_epoch)

    def test_unknown_and_posix_paths_do_not_touch_process(self):
        process=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(15)'],
            cwd=self.budget.path,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.children.append(process)
        for mode in (True,False):
            with patch.object(stop,'_WINDOWS',mode):
                self.assertEqual(stop.expected_fields(process),{})
                self.assertFalse(stop.mark_ready(process));self.assertFalse(stop.request_stop(process))
                self.assertFalse(stop.prepare_stop(process));self.assertFalse(stop.force_if_due(process))
                self.assertFalse(stop.stop_and_wait(process));self.assertFalse(stop.close_after_terminal(process))
        self.assertFalse(termination.process_terminal(process))

    def test_close_rejects_cached_exit_code_and_force_uses_exact_handle(self):
        process,_=self.spawn('ignore');stop.mark_ready(process);process.returncode=0
        with self.assertRaisesRegex(stop.NativeStopControlError,'STOP_PENDING'):
            stop.close_after_terminal(process)
        self.assertIn(process,stop._REGISTRY)
        result=stop.stop_and_wait(process,grace_deadline=time.monotonic(),force_deadline=time.monotonic()+1)
        self.assertEqual(result['state'],'FORCED_TIMEOUT');self.assertTrue(result['terminal'])
        self.assertNotEqual(result['exit_code'],0)

    def test_retargeted_owned_handle_is_rejected_before_signal(self):
        first,_=self.spawn('ignore');second,_=self.spawn('ignore')
        original=first._handle;first._handle=second._handle
        try:
            with self.assertRaisesRegex(stop.NativeStopControlError,'PROCESS_BINDING_CHANGED'):
                stop.request_stop(first)
            self.assertIsNone(stop._REGISTRY[first].first_stop)
        finally:first._handle=original

    def test_handle_tampered_after_wait_cannot_publish_a_terminal_outcome(self):
        first,epoch=self.spawn();second,_=self.spawn('ignore')
        stop.mark_ready(first,epoch=epoch)
        original_handle=first._handle;actual=termination.process_terminal;calls=[]
        def tamper_after_proof(process):
            result=actual(process)
            if process is first:
                calls.append(True)
                if len(calls)==2:first._handle=second._handle
            return result
        try:
            with patch.object(termination,'process_terminal',side_effect=tamper_after_proof):
                with self.assertRaisesRegex(stop.NativeStopControlError,'PROCESS_BINDING_CHANGED'):
                    stop.stop_and_wait(first,epoch=epoch)
            self.assertEqual(len(calls),2)
            self.assertIn(first,stop._REGISTRY)
            self.assertIsNotNone(stop._REGISTRY[first].parent_event)
            self.assertFalse(actual(second))
        finally:first._handle=original_handle

    def test_startupinfo_merge_is_deep_and_replaces_stale_ambient_event(self):
        control=stop._Control(object())
        try:
            startup=subprocess.STARTUPINFO();startup.dwFlags=7
            startup.lpAttributeList={'handle_list':[123],'custom':{'values':[1]}}
            environment={stop.ENVIRONMENT_KEY:'STALE_INVALID','KEEP':'yes'}
            options=stop._launch_options(control,{'env':environment,'startupinfo':startup})
            self.assertEqual(startup.lpAttributeList['handle_list'],[123])
            self.assertEqual(options['startupinfo'].lpAttributeList['handle_list'][0],123)
            options['startupinfo'].lpAttributeList['custom']['values'].append(2)
            self.assertEqual(startup.lpAttributeList['custom']['values'],[1])
            self.assertEqual(environment[stop.ENVIRONMENT_KEY],'STALE_INVALID')
            self.assertNotEqual(options['env'][stop.ENVIRONMENT_KEY],'STALE_INVALID')
            self.assertEqual(options['env']['KEEP'],'yes');self.assertTrue(options['close_fds'])
        finally:control.close_unlaunched()

    def test_windows_case_variant_environment_keys_cannot_select_the_child_event(self):
        environment=dict(os.environ)
        for key in list(environment):
            if key.casefold()==stop.ENVIRONMENT_KEY.casefold():del environment[key]
        environment.update({stop.ENVIRONMENT_KEY:'STALE_CANONICAL',
            stop.ENVIRONMENT_KEY.lower():'STALE_LOWERCASE',
            'Gg_Native_Stop_Event_Handle':'STALE_MIXED_CASE'})
        control=stop._Control(object())
        try:
            selected=stop._launch_options(control,{'env':environment})['env']
            aliases=[key for key in selected if key.casefold()==stop.ENVIRONMENT_KEY.casefold()]
            self.assertEqual(aliases,[stop.ENVIRONMENT_KEY])
            self.assertTrue(selected[stop.ENVIRONMENT_KEY].isascii())
            self.assertTrue(selected[stop.ENVIRONMENT_KEY].isdecimal())
            self.assertEqual(environment[stop.ENVIRONMENT_KEY.lower()],'STALE_LOWERCASE')
        finally:control.close_unlaunched()
        process,_=self.spawn(env=environment)
        stop.mark_ready(process);self.assertEqual(stop.stop_and_wait(process)['state'],'COOPERATIVE_TERMINAL')

    def test_windows_controlled_shell_intermediary_is_rejected_without_a_child(self):
        before=len(stop._REGISTRY)
        with self.assertRaisesRegex(stop.NativeStopControlError,'DIRECT_CHILD_REQUIRED'):
            stop.popen([sys.executable,'-B','-c','pass'],epoch=object(),shell=True)
        self.assertEqual(len(stop._REGISTRY),before)

    def test_current_popen_policy_hook_is_used_and_real_child_stays_bound(self):
        original=subprocess.Popen;calls=[]
        def policy(*args,**kwargs):
            calls.append(True)
            return original(*args,**kwargs)
        with patch.object(subprocess,'Popen',side_effect=policy):
            process,_=self.spawn()
        self.assertEqual(len(calls),1)
        self.assertIsInstance(process,stop._POPEN_TYPE)
        self.assertEqual(stop.expected_fields(process),{'stop_control':'WINDOWS_EVENT_V1'})
        stop.mark_ready(process);self.assertTrue(stop.stop_and_wait(process)['terminal'])

    def test_policy_hook_rejection_launches_nothing_and_closes_unlaunched_events(self):
        kernel=stop._kernel();kernel.GetProcessHandleCount.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.GetProcessHandleCount.restype=wintypes.BOOL
        def count():
            value=wintypes.DWORD();self.assertTrue(kernel.GetProcessHandleCount(kernel.GetCurrentProcess(),ctypes.byref(value)));return value.value
        before=count();bindings=len(stop._REGISTRY)
        with patch.object(subprocess,'Popen',side_effect=PermissionError('PUBLIC_POLICY_DENIED')) as policy:
            with self.assertRaisesRegex(PermissionError,'PUBLIC_POLICY_DENIED'):
                stop.popen([sys.executable,'-B','-c','pass'],epoch=object())
        self.assertEqual(policy.call_count,1);self.assertEqual(count(),before)
        self.assertEqual(len(stop._REGISTRY),bindings)

    def test_hook_returning_old_controlled_child_cannot_stop_or_adopt_it(self):
        process,epoch=self.spawn('ignore');stop.mark_ready(process,epoch=epoch)
        existing=stop._REGISTRY[process];parent_event=existing.parent_event
        kernel=stop._kernel();kernel.GetProcessHandleCount.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.GetProcessHandleCount.restype=wintypes.BOOL
        def count():
            value=wintypes.DWORD();self.assertTrue(kernel.GetProcessHandleCount(kernel.GetCurrentProcess(),ctypes.byref(value)));return value.value
        before=count()
        with patch.object(subprocess,'Popen',return_value=process):
            with self.assertRaisesRegex(stop.NativeStopControlError,'ALREADY_BOUND'):
                stop.popen([sys.executable,'-B','-c','pass'],epoch=object())
        self.assertIs(stop._REGISTRY[process],existing)
        self.assertEqual(existing.parent_event,parent_event);self.assertIs(existing.epoch,epoch)
        self.assertIsNone(existing.first_stop);self.assertFalse(existing.signal_attempted)
        self.assertFalse(termination.process_terminal(process));self.assertEqual(count(),before)

    def test_inherited_extra_explicit_handle_is_preserved_without_ambient_inheritance(self):
        kernel=stop._kernel();extra=kernel.CreateEventW(None,True,False,None)
        current=kernel.GetCurrentProcess();inherited=wintypes.HANDLE()
        self.assertTrue(kernel.DuplicateHandle(current,extra,current,ctypes.byref(inherited),0x100000,True,0))
        try:
            startup=subprocess.STARTUPINFO();startup.lpAttributeList={'handle_list':[inherited.value]}
            environment=dict(os.environ);environment['TEST_EXTRA_SYNC_HANDLE']=str(inherited.value)
            process,_=self.spawn(startupinfo=startup,env=environment)
            self.assertEqual(startup.lpAttributeList['handle_list'],[inherited.value])
            stop.mark_ready(process);self.assertEqual(stop.stop_and_wait(process)['state'],'COOPERATIVE_TERMINAL')
        finally:kernel.CloseHandle(inherited);kernel.CloseHandle(extra)

    def test_failed_constructor_and_spawn_release_event_handles(self):
        kernel=stop._kernel();kernel.GetProcessHandleCount.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.GetProcessHandleCount.restype=wintypes.BOOL
        def count():
            value=wintypes.DWORD();self.assertTrue(kernel.GetProcessHandleCount(kernel.GetCurrentProcess(),ctypes.byref(value)));return value.value
        before=count()
        class FailSecondDuplicate:
            def __init__(self):self.calls=0
            def __getattr__(self,name):return getattr(kernel,name)
            def DuplicateHandle(self,*args):
                self.calls+=1
                return False if self.calls==2 else kernel.DuplicateHandle(*args)
        with patch.object(stop,'_kernel',return_value=FailSecondDuplicate()):
            with self.assertRaisesRegex(stop.NativeStopControlError,'DUPLICATE_FAILED'):stop._Control(object())
        self.assertEqual(count(),before)

        for _ in range(12):
            with self.assertRaises(OSError):stop.popen([str(self.budget.path/'not-a-program.exe')],epoch=object())
        self.assertEqual(count(),before)
        with self.assertRaisesRegex(stop.NativeStopControlError,'HANDLE_LIST_REQUIRED'):
            stop.popen([sys.executable,'-B','-c','pass'],epoch=object(),close_fds=False)
        self.assertEqual(count(),before)

    def test_opaque_epoch_is_required_before_any_child_is_launched(self):
        for epoch in (None,False,0,1.5,'old-epoch',b'old-epoch'):
            with self.assertRaisesRegex(stop.NativeStopControlError,'EPOCH_REQUIRED'):
                stop.popen([sys.executable,'-B','-c','pass'],epoch=epoch)

    def test_bind_failure_aborts_exact_actual_child_before_closing_event(self):
        captured=[];epoch=object()
        def reject(control,process):captured.append(process);raise ValueError('PUBLIC_BIND_FIXTURE_FAILURE')
        with patch.object(stop,'_bind',side_effect=reject), \
                patch.object(stop,'stop_and_wait',wraps=stop.stop_and_wait) as waiter, \
                patch.object(stop,'close_after_terminal',wraps=stop.close_after_terminal) as closer:
            with self.assertRaisesRegex(ValueError,'PUBLIC_BIND_FIXTURE_FAILURE'):
                stop.popen([sys.executable,'-I','-B','-c','import time;time.sleep(15)'],epoch=epoch,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertIs(waiter.call_args.kwargs['epoch'],epoch)
            self.assertIs(closer.call_args.kwargs['epoch'],epoch)
        self.children.extend(captured);self.assertEqual(len(captured),1)
        self.assertTrue(termination.process_terminal(captured[0]));self.assertNotIn(captured[0],stop._REGISTRY)

    def test_force_failure_retains_event_and_never_renews_or_rekills(self):
        process,_=self.spawn('ignore');control=stop._REGISTRY[process];actual=control.kernel;calls=[]
        class DeniedForce:
            def __getattr__(self,name):return getattr(actual,name)
            def TerminateProcess(self,*args):calls.append(True);return False
        control.kernel=DeniedForce()
        try:
            with self.assertRaisesRegex(stop.NativeStopControlError,'STOP_PENDING'):stop.stop_and_wait(process)
            deadline=control.force_deadline
            with self.assertRaisesRegex(stop.NativeStopControlError,'STOP_PENDING'):
                stop.stop_and_wait(process,force_deadline=time.monotonic())
            shortened=control.wait_force_deadline
            began=time.monotonic()
            with self.assertRaisesRegex(stop.NativeStopControlError,'STOP_PENDING'):
                stop.stop_and_wait(process)
            self.assertLess(time.monotonic()-began,.1)
            self.assertEqual(control.wait_force_deadline,shortened)
            self.assertEqual(control.force_deadline,deadline);self.assertEqual(len(calls),1)
            self.assertIn(process,stop._REGISTRY);self.assertIsNotNone(control.parent_event)
        finally:control.kernel=actual

    def test_concurrent_group_shortening_bounds_an_already_waiting_stopper(self):
        process,_=self.spawn('ignore');stop.mark_ready(process)
        control=stop._REGISTRY[process];actual=control.kernel;failures=[]
        class DeniedForce:
            def __getattr__(self,name):return getattr(actual,name)
            def TerminateProcess(self,*args):return False
        control.kernel=DeniedForce()
        def wait():
            try:stop.stop_and_wait(process)
            except stop.NativeStopControlError as error:failures.append(str(error))
        worker=threading.Thread(target=wait);self.threads.append(worker);worker.start()
        end=time.monotonic()+1
        while control.first_stop is None and time.monotonic()<end:time.sleep(.001)
        began=time.monotonic()
        try:
            with self.assertRaisesRegex(stop.NativeStopControlError,'STOP_PENDING'):
                stop.stop_and_wait(process,grace_deadline=began+.05,force_deadline=began+.15)
            worker.join(.5)
            self.assertFalse(worker.is_alive());self.assertEqual(failures,['GG_NATIVE_STOP_PENDING'])
            self.assertLess(time.monotonic()-began,.5)
        finally:control.kernel=actual

    def test_exit_racing_failed_force_is_not_reported_as_successful_forcing(self):
        process,_=self.spawn('ignore');stop.mark_ready(process)
        control=stop._REGISTRY[process];actual=control.kernel
        class ExitRace:
            def __getattr__(self,name):return getattr(actual,name)
            def TerminateProcess(self,handle,code):
                # Kernel retirement races the controller's attempted call.
                self_result=actual.TerminateProcess(handle,code)
                if not self_result:raise AssertionError('RACE_FIXTURE_CANNOT_RETIRE_OWN_CHILD')
                termination.wait_process_terminal(process,1)
                return False
        control.kernel=ExitRace()
        try:
            result=stop.stop_and_wait(process,grace_deadline=time.monotonic(),force_deadline=time.monotonic()+1)
            self.assertTrue(result['force_attempted']);self.assertFalse(result['forced'])
            self.assertFalse(control.force_issued);self.assertFalse(result['storage_close_asserted'])
        finally:control.kernel=actual

    def test_nonfinite_deadlines_reject_before_stop_and_ready_after_stop_is_rejected(self):
        process,_=self.spawn('ignore')
        for value in (float('nan'),float('inf'),True,'4'):
            with self.assertRaisesRegex(stop.NativeStopControlError,'FINITE_DEADLINE'):
                stop.stop_and_wait(process,grace_deadline=value)
        self.assertIsNone(stop._REGISTRY[process].first_stop)
        stop.request_stop(process)
        with self.assertRaisesRegex(stop.NativeStopControlError,'ALREADY_REQUESTED'):stop.mark_ready(process)

    def test_nonblocking_prepare_and_due_force_preserve_exact_epoch_first_deadlines_and_single_force(self):
        process,epoch=self.spawn('ignore');control=stop._REGISTRY[process]
        with self.assertRaisesRegex(stop.NativeStopControlError,'NOT_REQUESTED'):stop.force_if_due(process,epoch=epoch)
        self.assertIsNone(control.first_stop);self.assertFalse(control.force_attempted)
        stop.mark_ready(process,epoch=epoch);actual=control.kernel;calls=[]
        class CountForce:
            def __getattr__(self,name):return getattr(actual,name)
            def TerminateProcess(self,handle,code):
                self_case.assertIs(handle,process._handle);calls.append((handle,code))
                return actual.TerminateProcess(handle,code)
        self_case=self;control.kernel=CountForce()
        try:
            with patch.object(stop,'_clock',return_value=100):
                prepared=stop.prepare_stop(process,epoch=epoch)
            self.assertEqual(prepared,{'ready':True,'grace_deadline':104,'force_deadline':107})
            with self.assertRaisesRegex(stop.NativeStopControlError,'EPOCH_CHANGED'):stop.force_if_due(process,epoch=object())
            with patch.object(stop,'_clock',return_value=103.5):
                waiting=stop.force_if_due(process,epoch=epoch)
            self.assertFalse(waiting['force_attempted']);self.assertFalse(waiting['forced']);self.assertEqual(calls,[])
            with patch.object(stop,'_clock',return_value=104):
                forced=stop.force_if_due(process,epoch=epoch)
            self.assertTrue(forced['force_attempted']);self.assertTrue(forced['forced'])
            termination.wait_process_terminal(process,3)
            with patch.object(stop,'_clock',return_value=106):
                repeated=stop.prepare_stop(process,epoch=epoch,grace_deadline=200,force_deadline=203)
                terminal=stop.force_if_due(process,epoch=epoch)
            self.assertEqual(repeated,prepared);self.assertTrue(terminal['terminal']);self.assertEqual(len(calls),1)
            self.assertIsNotNone(control.parent_event);self.assertIn(process,stop._REGISTRY)
        finally:control.kernel=actual


if __name__=='__main__':unittest.main()
