"""Private Windows stop event for one exact owned Popen and launch epoch.

Unused until launch/READY/stop callers explicitly integrate this module. Import
does not load a Windows DLL or start anything. POSIX and unbound processes are
unsupported here so existing caller behavior remains in charge.

The event is not an SDK storage-close attestation. A cooperative outcome means
only that the owned process became kernel-terminal without our forced kill.
"""
from __future__ import annotations

import copy
import ctypes
from ctypes import wintypes
import math
import os
import subprocess
import threading
import time

from backend import gg_process_termination as termination

ENVIRONMENT_KEY = 'GG_NATIVE_STOP_EVENT_HANDLE'
CONTROL = 'WINDOWS_EVENT_V1'
GRACE_SECONDS = 4.0
FORCE_SECONDS = 3.0
_WINDOWS = os.name == 'nt'
_POPEN_TYPE = subprocess.Popen
_REGISTRY = {}
_LOCK = threading.RLock()
_KERNEL = None


class NativeStopControlError(ValueError):
    """A public error code, never a handle, epoch or environment dump."""


def _error(code):
    return NativeStopControlError(code)


def _clock():
    return time.monotonic()


def _kernel():
    global _KERNEL
    with _LOCK:
        if _KERNEL is None:
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL,
                                           wintypes.BOOL, wintypes.LPCWSTR]
            kernel.CreateEventW.restype = wintypes.HANDLE
            kernel.GetCurrentProcess.argtypes = []
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            kernel.DuplicateHandle.argtypes = [wintypes.HANDLE, wintypes.HANDLE,
                wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD,
                wintypes.BOOL, wintypes.DWORD]
            kernel.DuplicateHandle.restype = wintypes.BOOL
            kernel.GetHandleInformation.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel.GetHandleInformation.restype = wintypes.BOOL
            kernel.GetProcessId.argtypes = [wintypes.HANDLE]
            kernel.GetProcessId.restype = wintypes.DWORD
            kernel.SetEvent.argtypes = [wintypes.HANDLE]
            kernel.SetEvent.restype = wintypes.BOOL
            kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.TerminateProcess.restype = wintypes.BOOL
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel.CloseHandle.restype = wintypes.BOOL
            _KERNEL = kernel
        return _KERNEL


def _close(kernel, handle):
    if handle is not None and not kernel.CloseHandle(handle):
        raise _error('GG_NATIVE_STOP_HANDLE_CLOSE_FAILED')


class _Control:
    def __init__(self, epoch):
        if epoch is None or isinstance(epoch, (bool, int, float, str, bytes)):
            raise _error('GG_NATIVE_STOP_EPOCH_REQUIRED')
        self.epoch = epoch
        self.kernel = _kernel()
        self.parent_event = self.child_event = None
        self.process = self.process_handle = None
        self.ready = False
        self.first_stop = self.grace_deadline = self.force_deadline = None
        self.wait_grace_deadline = self.wait_force_deadline = None
        self.signal_attempted = self.signal_failed = self.force_attempted = False
        self.force_issued = False
        self.closed = False
        self.lock = threading.RLock()
        original = None
        try:
            original = self.kernel.CreateEventW(None, True, False, None)
            if not original:
                raise _error('GG_NATIVE_STOP_EVENT_CREATE_FAILED')
            current = self.kernel.GetCurrentProcess()
            for field, access, inherit in (('parent_event', 0x0002, False),
                                            ('child_event', 0x00100000, True)):
                handle = wintypes.HANDLE()
                if not self.kernel.DuplicateHandle(current, original, current,
                        ctypes.byref(handle), access, inherit, 0):
                    raise _error('GG_NATIVE_STOP_EVENT_DUPLICATE_FAILED')
                setattr(self, field, handle.value)
                flags = wintypes.DWORD()
                if (not self.kernel.GetHandleInformation(handle, ctypes.byref(flags))
                        or bool(flags.value & 1) != inherit):
                    raise _error('GG_NATIVE_STOP_EVENT_INHERITANCE_INVALID')
        except BaseException:
            try:
                self.close_unlaunched()
            finally:
                _close(self.kernel, original)
                original = None
            raise
        finally:
            if original is not None:
                try:
                    _close(self.kernel, original)
                except BaseException:
                    self.close_unlaunched()
                    raise

    def close_child_duplicate(self):
        if self.child_event is not None:
            _close(self.kernel, self.child_event)
            self.child_event = None

    def close_unlaunched(self):
        problem = None
        for field in ('child_event', 'parent_event'):
            handle = getattr(self, field)
            if handle is not None:
                try:
                    _close(self.kernel, handle)
                    setattr(self, field, None)
                except NativeStopControlError as error:
                    problem = error
        if problem is not None:
            raise problem

    def owned(self, epoch=None):
        process = self.process
        if (process is None or not isinstance(process, _POPEN_TYPE)
                or process._handle is not self.process_handle
                or self.kernel.GetProcessId(self.process_handle) != process.pid):
            raise _error('GG_NATIVE_STOP_PROCESS_BINDING_CHANGED')
        if epoch is not None and epoch is not self.epoch:
            raise _error('GG_NATIVE_STOP_EPOCH_CHANGED')


def _lookup(process):
    if not _WINDOWS:
        return None
    with _LOCK:
        return _REGISTRY.get(process)


def _launch_options(control, kwargs):
    selected = dict(kwargs)
    if selected.get('shell', False):
        raise _error('GG_NATIVE_STOP_DIRECT_CHILD_REQUIRED')
    if selected.get('close_fds', True) is not True:
        raise _error('GG_NATIVE_STOP_EXPLICIT_HANDLE_LIST_REQUIRED')
    selected['close_fds'] = True
    environment = dict(os.environ if selected.get('env') is None else selected['env'])
    # A parent's stale or caller-supplied value can never choose this event.
    for key in list(environment):
        if type(key) is not str:
            raise _error('GG_NATIVE_STOP_ENVIRONMENT_INVALID')
        if key.casefold() == ENVIRONMENT_KEY.casefold():
            del environment[key]
    environment[ENVIRONMENT_KEY] = str(control.child_event)
    selected['env'] = environment
    startup = selected.get('startupinfo')
    try:
        startup = subprocess.STARTUPINFO() if startup is None else copy.copy(startup)
        attributes = copy.deepcopy(startup.lpAttributeList or {})
        handles = list(attributes.get('handle_list', []))
    except (AttributeError, TypeError, ValueError):
        raise _error('GG_NATIVE_STOP_STARTUPINFO_INVALID') from None
    if control.child_event not in handles:
        handles.append(control.child_event)
    attributes['handle_list'] = handles
    startup.lpAttributeList = attributes
    selected['startupinfo'] = startup
    return selected


def _bind(control, process):
    if not isinstance(process, _POPEN_TYPE):
        raise _error('GG_NATIVE_STOP_OWNED_POPEN_REQUIRED')
    control.process = process
    control.process_handle = process._handle
    control.owned()
    with _LOCK:
        if process in _REGISTRY:
            raise _error('GG_NATIVE_STOP_ALREADY_BOUND')
        _REGISTRY[process] = control


def popen(*args, epoch, **kwargs):
    """Launch one actual child; only Windows gains the private stop binding.

    On failure after launch, abort only the exact created child. A child whose
    terminality cannot be proved remains in the registry with its event alive.
    """
    if not _WINDOWS:
        return subprocess.Popen(*args, **kwargs)
    control = _Control(epoch)
    process = None
    try:
        selected = _launch_options(control, kwargs)
        process = subprocess.Popen(*args, **selected)
        control.close_child_duplicate()
        _bind(control, process)
        return process
    except BaseException:
        try:
            control.close_child_duplicate()
        except NativeStopControlError:
            pass  # A launched child must still be aborted before propagating.
        if process is None:
            control.close_unlaunched()
        elif isinstance(process, _POPEN_TYPE):
            control.process = process
            control.process_handle = process._handle
            with _LOCK:
                existing = _REGISTRY.get(process)
                foreign = existing is not None and existing is not control
                if not foreign:
                    _REGISTRY[process] = control
            if foreign:
                # A policy hook returned an older/sibling controlled Popen.
                # This invocation must not adopt, signal or close its event.
                control.close_unlaunched()
                raise
            # Retain the Popen produced by this invocation even if registration
            # failed. No PID search, adoption or unrelated child is involved.
            try:
                stop_and_wait(process, epoch=control.epoch)
                close_after_terminal(process, epoch=control.epoch)
            except BaseException:
                raise _error('GG_NATIVE_STOP_SPAWN_ABORT_PENDING') from None
        else:
            control.close_unlaunched()
        raise


def expected_fields(process):
    control = _lookup(process)
    if control is None:
        return {}
    with control.lock:
        if control.closed:
            return {}
        control.owned()
        return {'stop_control': CONTROL}


def mark_ready(process, *, epoch=None):
    """Called by the parent only after full SDK READY and identity checks."""
    control = _lookup(process)
    if control is None:
        return False
    with control.lock:
        if control.closed:
            return False
        control.owned(epoch)
        if control.first_stop is not None:
            raise _error('GG_NATIVE_STOP_ALREADY_REQUESTED')
        if termination.process_terminal(process):
            raise _error('GG_NATIVE_STOP_READY_PROCESS_TERMINAL')
        control.ready = True
        return True


def is_ready(process):
    control = _lookup(process)
    if control is None:
        return False
    with control.lock:
        if control.closed:
            return False
        control.owned()
        return control.ready


def request_stop(process, *, epoch=None):
    """Nonblocking signal; repeated calls cannot renew either deadline."""
    control = _lookup(process)
    if control is None:
        return False
    with control.lock:
        if control.closed:
            return False
        control.owned(epoch)
        if control.first_stop is None:
            control.first_stop = _clock()
            control.grace_deadline = control.first_stop + (GRACE_SECONDS if control.ready else 0)
            control.force_deadline = control.grace_deadline + FORCE_SECONDS
            control.wait_grace_deadline = control.grace_deadline
            control.wait_force_deadline = control.force_deadline
        if not control.signal_attempted:
            control.signal_attempted = True
            control.signal_failed = not bool(control.kernel.SetEvent(control.parent_event))
        if control.signal_failed:
            raise _error('GG_NATIVE_STOP_EVENT_SIGNAL_FAILED')
        return {'ready': control.ready, 'grace_deadline': control.grace_deadline,
                'force_deadline': control.force_deadline}


def _deadline(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
        raise _error('GG_NATIVE_STOP_FINITE_DEADLINE_REQUIRED')
    return value


def _wait_terminal(control, *, force):
    # Short synchronous kernel waits also honor a deadline shortened by a
    # concurrent group stopper; no timer, worker or background loop is created.
    while True:
        with control.lock:
            control.owned()
            deadline = (control.wait_force_deadline if force else
                        min(control.wait_grace_deadline, control.wait_force_deadline))
            remaining = max(0, deadline - _clock())
        try:
            termination.wait_process_terminal(control.process, min(.05, remaining))
            return True
        except subprocess.TimeoutExpired:
            if remaining <= 0:
                return False
        except OSError:
            raise _error('GG_NATIVE_STOP_TERMINAL_UNPROVED') from None


def prepare_stop(process, *, epoch=None, grace_deadline=None, force_deadline=None):
    """Signal and shorten the original deadlines without waiting or forcing."""
    control = _lookup(process)
    if control is None:
        return False
    _deadline(grace_deadline)
    _deadline(force_deadline)
    try:
        request_stop(process, epoch=epoch)
    except NativeStopControlError as error:
        if str(error) != 'GG_NATIVE_STOP_EVENT_SIGNAL_FAILED':
            raise
    with control.lock:
        if control.closed:
            return False
        control.owned(epoch)
        if grace_deadline is not None:
            control.wait_grace_deadline = min(control.wait_grace_deadline, grace_deadline)
        if force_deadline is not None:
            control.wait_force_deadline = min(control.wait_force_deadline, force_deadline)
        return {'ready': control.ready,
                'grace_deadline': min(control.wait_grace_deadline, control.wait_force_deadline),
                'force_deadline': control.wait_force_deadline}


def force_if_due(process, *, epoch=None):
    """Nonblocking exact-handle force, only after the first effective grace.

    A group calls this for every due child before spending any force-wait
    budget. No deadline, worker, timer, PID lookup or second force is created.
    """
    control = _lookup(process)
    if control is None:
        return False
    with control.lock:
        if control.closed:
            return False
        control.owned(epoch)
        if control.first_stop is None:
            raise _error('GG_NATIVE_STOP_NOT_REQUESTED')
        grace = min(control.wait_grace_deadline, control.wait_force_deadline)
        terminal = termination.process_terminal(process)
        if not terminal and _clock() >= grace and not control.force_attempted:
            control.force_attempted = True
            # Popen.kill may trust a cached returncode. Borrow the exact bound
            # handle instead. A failed attempt is never recorded as issued.
            if control.kernel.TerminateProcess(control.process_handle, 1):
                control.force_issued = True
            elif not termination.process_terminal(process):
                raise _error('GG_NATIVE_STOP_PENDING') from None
            terminal = termination.process_terminal(process)
        return {'terminal': terminal, 'force_attempted': control.force_attempted,
                'forced': control.force_issued, 'grace_deadline': grace,
                'force_deadline': control.wait_force_deadline}


def stop_and_wait(process, *, epoch=None, grace_deadline=None, force_deadline=None):
    """Use the first 4+3 second envelope, or pre-READY's 0+3 abort envelope.

    Group deadlines may only shorten that envelope. Success retains the event
    until close_after_terminal performs its own fresh exact terminal check.
    """
    prepared = prepare_stop(process, epoch=epoch, grace_deadline=grace_deadline,
                            force_deadline=force_deadline)
    if not prepared:
        return False
    control = _lookup(process)
    if control is None:
        return False
    _wait_terminal(control, force=False)
    if not termination.process_terminal(process):
        force_if_due(process, epoch=epoch)
        if not _wait_terminal(control, force=True):
            raise _error('GG_NATIVE_STOP_PENDING')
    if not termination.process_terminal(process):
        raise _error('GG_NATIVE_STOP_TERMINAL_UNPROVED')
    with control.lock:
        control.owned(epoch)
        mode = (('FORCED_TIMEOUT' if control.ready else 'FORCED_STARTUP_ABORT')
                if control.force_issued else 'COOPERATIVE_TERMINAL')
        return {'state': mode, 'terminal': True, 'forced': control.force_issued,
                'force_attempted': control.force_attempted, 'ready_attested': control.ready,
                'exit_code': process.returncode, 'storage_close_asserted': False,
                'grace_deadline': control.grace_deadline, 'force_deadline': control.force_deadline,
                'effective_grace_deadline': min(control.wait_grace_deadline, control.wait_force_deadline),
                'effective_force_deadline': control.wait_force_deadline}


def close_after_terminal(process, *, epoch=None):
    control = _lookup(process)
    if control is None:
        return False
    with control.lock:
        if control.closed:
            return False
        control.owned(epoch)
        try:
            terminal = termination.process_terminal(process)
        except OSError:
            raise _error('GG_NATIVE_STOP_TERMINAL_UNPROVED') from None
        if not terminal:
            raise _error('GG_NATIVE_STOP_PENDING')
        control.close_child_duplicate()
        if control.parent_event is not None:
            _close(control.kernel, control.parent_event)
            control.parent_event = None
        control.closed = True
        with _LOCK:
            if _REGISTRY.get(process) is control:
                del _REGISTRY[process]
        return True
