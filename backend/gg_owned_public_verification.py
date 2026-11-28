"""Explicit, finite public verification for one already owned LIGHT lifetime.

This does not install a verifier or change the legacy global history cache.
The small, separately reviewed gg_consensus hook is required for activation.
The concrete relay must fetch packets through its bounded exact transport;
Ordinary LIGHT proof scopes may own their complete finite verification path.
Original predecessor-quorum records are shared on disk, never trusted as a
cache head: every fresh native context reconstructs trust from pinned genesis.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import math
import os
from pathlib import Path
import secrets
import stat
import struct
import subprocess
import threading
import time

from backend import gg_committee_history as history
from backend import gg_consensus as native
from backend import gg_native_pipe_lifecycle as pipes
from backend import gg_native_resources as resources
from backend import gg_process_termination as termination
from backend.gg_native_process_policy import contain_owned_native
from backend.gg_native_start import native_pipe_creation_flags
from backend.gg_node_store import pack, unpack, _private_path
from backend.platform_files import secure_open, set_private_mode, sync_directory
from backend.platform_support import file_locks

MAX_SECONDS = 60
_ACTIVE = ContextVar('gg_owned_public_verification', default=None)


def current(*, required=False):
    """Return an explicit context; absence never silently creates ownership."""
    value = _ACTIVE.get()
    if value is None and required:
        raise ValueError('GG_OWNED_PUBLIC_VERIFIER_REQUIRED')
    return value


class _OwnedStream:
    def __init__(self, owner):
        self.owner = owner
        self.process = None
        self.lease = None
        self.closed = False
        self._terminal = self._leaf_closed = False
        self._pipe_index = 0
        self._contain_thread = None
        self._contain_done = threading.Event()
        self._contain_error = None
        self._construction_active = self._retired = False
        self._construction_thread = None
        self._request_lock = threading.Lock()
        self._request = None
        self._close_lock = threading.Lock()
        try:
            with pipes.COMMITTEE_STREAM_INIT.construction(owner._owners) as reservation:
                # Failed admission publishes no descriptor. Once admitted,
                # publish before Popen so uncertain cleanup keeps exact refs.
                self._construction_active = True
                self._construction_thread = threading.get_ident()
                reservation.attach(self)
                owner._streams = (*owner._streams, self)
                owner.check()
                self.process = subprocess.Popen(
                    [str(owner.binary), 'verify-stream'], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    env=native._environment(owner.resources),
                    creationflags=native_pipe_creation_flags())
                # No init byte, certificate or trust material precedes containment.
                self._contain_thread = threading.Thread(target=self._contain,
                    name='GG-owned-public-verifier-containment', daemon=True)
                self._contain_thread.start()
                while not self._contain_done.wait(min(.025, owner.remaining())):
                    owner.check()
                while self._contain_thread.is_alive():
                    owner.check()
                    self._contain_thread.join(min(.025, owner.remaining()))
                owner.check()
                if self._contain_error is not None:
                    raise self._contain_error
                owner.check()
                self.call('init', **deepcopy(owner.pin))
        finally:
            self._construction_active = False

    def _contain(self):
        # The existing OS helper has no deadline argument. Its exact thread
        # remains owned when the caller's finite wait ends. No arbitrary
        # callback, stdin write or trust publication runs on this thread.
        try:
            self.lease = contain_owned_native(self.process, self.owner.owner,
                                              resources=self.owner.resources)
            if (self.closed or self.owner._cancel.is_set()
                    or self.owner._caller_cancel.is_set()
                    or time.monotonic() >= self.owner.deadline):
                self.request_stop()
                if termination.process_terminal(self.process):
                    self.lease.close()
                    self._leaf_closed = True
        except BaseException as error:
            self._contain_error = error
        finally:
            self._contain_done.set()

    def _read(self, length):
        chunks = []
        while length:
            self.owner.check()
            raw = self.process.stdout.read(length)
            if not raw:
                self.owner.check()
                raise ValueError('GG_COMMITTEE_VERIFIER_UNAVAILABLE')
            chunks.append(raw)
            length -= len(raw)
        return b''.join(chunks)

    def call(self, action, **values):
        # Freeze the request before a caller callback can mutate its aliases.
        raw = pack({'schema': 'gg.native.committee-verifier-request.v1',
                    'action': action, **values})
        self.owner.check()
        if self.closed or self.process is None or self.process.poll() is not None:
            raise ValueError('GG_COMMITTEE_VERIFIER_UNAVAILABLE')
        if len(raw) > history.MAX_FRAME:
            raise ValueError('GG_CONSENSUS_PROOF_LIMIT')
        # One record observed by the existing context watcher replaces an
        # unbounded sequence of transient Timer threads. Requests serialize
        # under the context operation; the lock prevents a stale expiry from
        # closing a subsequent request on this same exact stream.
        while not self._request_lock.acquire(blocking=False):
            self.owner.check()
            self.owner._cancel.wait(min(.001, self.owner.remaining()))
        try:
            if self.closed:
                raise ValueError('GG_COMMITTEE_VERIFIER_UNAVAILABLE')
            request = (object(), min(time.monotonic()+6, self.owner.deadline))
            self._request = request
        finally:
            self._request_lock.release()
        try:
            self.process.stdin.write(struct.pack('>I', len(raw)) + raw)
            self.process.stdin.flush()
            length = struct.unpack('>I', self._read(4))[0]
            if not 0 < length <= 8192:
                raise ValueError('GG_COMMITTEE_VERIFIER_RESPONSE')
            result = unpack(self._read(length))
            self.owner.check()
            if not isinstance(result, dict) or result.get('ok') is not True:
                raise ValueError('GG_CONSENSUS_CERTIFICATE_INVALID')
            return result
        finally:
            # A busy watcher may retain ONE completed request until the next
            # serialized call/close. No extra record/thread is allocated.
            if self._request_lock.acquire(blocking=False):
                try:
                    if self._request is request:
                        self._request = None
                finally:
                    self._request_lock.release()

    def expire_request(self, now):
        if not self._request_lock.acquire(blocking=False):
            return
        expired = False
        try:
            if self._request is not None and now >= self._request[1]:
                self.closed = True  # A subsequent request cannot start.
                expired = True
        finally:
            self._request_lock.release()
        if expired:
            self.request_stop()

    def request_stop(self):
        self.closed = True
        process = self.process
        if process is not None:
            try:
                if not termination.process_terminal(process):
                    process.kill()
            except OSError:
                pass

    def close(self):
        if self._retired:
            return
        self.request_stop()
        if not self._close_lock.acquire(blocking=False):
            raise pipes.NativePipeStopPending()
        try:
            if not self._retired:
                self._finish_close()
        finally:
            self._close_lock.release()

    def _finish_close(self):
        if self._construction_active and self._construction_thread != threading.get_ident():
            raise pipes.NativePipeStopPending()
        thread = self._contain_thread
        if thread is not None and thread is not threading.current_thread():
            try:
                thread.join(0)
            except RuntimeError:
                # Thread.start can fail before an OS thread exists. A never
                # started descriptor creates no hidden containment duty.
                if thread.ident is not None or thread.is_alive():
                    raise pipes.NativePipeStopPending() from None
            if thread.is_alive():
                raise pipes.NativePipeStopPending()
        process = self.process
        if process is not None and not self._terminal:
            try:
                termination.wait_process_terminal(process,
                    min(1, max(0, self.owner.deadline - time.monotonic())))
            except (OSError, subprocess.TimeoutExpired):
                pass
            try:
                self._terminal = termination.process_terminal(process)
            except OSError:
                self._terminal = False
            if not self._terminal:
                raise pipes.NativePipeStopPending()
        if self.lease is not None and not self._leaf_closed:
            try:
                self.lease.close()
            except (OSError, RuntimeError):
                raise pipes.NativePipeStopPending() from None
            self._leaf_closed = True
        if process is not None:
            streams = (process.stdin, process.stdout)
            while self._pipe_index < len(streams):
                stream = streams[self._pipe_index]
                if stream is not None:
                    try:
                        stream.close()
                    except (OSError, ValueError):
                        raise pipes.NativePipeStopPending() from None
                self._pipe_index += 1
        # No child/leaf was ever returned is also a completed empty duty, but
        # only after construction and its containment thread are accounted for.
        if process is None:
            self._terminal = True
        if self.lease is None:
            self._leaf_closed = True
        self._request = None
        self._retired = True
        self.owner._streams = tuple(stream for stream in self.owner._streams if stream is not self)


class OwnedPublicVerification(history.CommitteeHistory):
    """No new node, network endpoint, process quota or profile authority.

    `deadline` is absolute monotonic time, at most 60 seconds from construction;
    `cancel` is the caller's Event and `check` its synchronous ownership check.
    This resource closes only its verifier children, never the caller's LIGHT.
    STOP_PENDING retains exact children, leaves, pipes and profile fences.
    Deadlines bound our waits and signal exact children; they cannot preempt
    an OS operation or an arbitrary synchronous caller check in hard realtime.
    """
    def __init__(self, node, *, deadline, cancel, check, retain=None):
        from backend.gg_node_store import NodeProfile
        from backend.gg_observer_profile import ObserverProfile
        from backend.gg_protocol_light import LightProtocolNode
        from backend.gg_financial_protocol import validate_pin
        now = time.monotonic()
        if (type(deadline) not in (int, float) or not math.isfinite(deadline)
                or not 0 < deadline - now <= MAX_SECONDS
                or not isinstance(cancel, threading.Event) or not callable(check)
                or retain is not None and not callable(retain)):
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_BOUND')
        if (type(node) is not LightProtocolNode or type(node.owner) is not NodeProfile
                or type(node.profile) is not ObserverProfile):
            raise ValueError('GG_OWNED_PUBLIC_LIGHT_REQUIRED')
        self._node_ref = node
        self._owner_ref, self._profile_ref = node.owner, node.profile
        self._deadline, self._caller_cancel, self._caller_check = float(deadline), cancel, check
        self._cancel = threading.Event()
        self._watch_done = threading.Event()
        self._lock = threading.RLock()
        self._checking = threading.local()
        self._active_thread = None
        self.closed = self._failed = self._resource_retired = False
        self._owners = self._protected_owners = (self.owner, self.profile)
        self._lifetimes = tuple((o, o._db, o._lease) for o in self._owners)
        self._epoch, self._transport = node._node, node._transport
        self._light_process = self._epoch.get('process')
        self._anchor = node.anchor
        self._pin_raw = pack(validate_pin(deepcopy(node.anchor)))
        self._binary_path, self._binary_stamp = Path(node.binary), node._stamp
        if self.stamp is None:
            raise ValueError('GG_OWNED_PUBLIC_BINARY_STAMP_REQUIRED')
        self._resources_profile = resources.current(node)
        self.epoch = self.bytes = self._historical_epoch = 0
        self._stream = self._historical = None
        self._streams = ()
        self._watcher = None
        self._history_root = Path(history.ROOT).absolute() / self.pin['genesis_hash']
        self._root_identity = None
        try:
            if retain is not None:retain(self)  # Exact initialized duty, before effects.
            with pipes.COMMITTEE_CONTEXT_INIT.construction(self._owners) as reservation:
                reservation.attach(self)
                self.check()
                pipes.bind_owned_pipe(self, self._owners)
                self._check_path()
                self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
                set_private_mode(self.root, 0o700)
                _private_path(self.root, 0o700)
                self._root_identity = self.root.stat(follow_symlinks=False)
                self._watcher = threading.Thread(target=self._watch,
                    name='GG-owned-public-verifier-deadline', daemon=True)
                self._watcher.start()
                self._stream = _OwnedStream(self)
                self.refresh()
        except BaseException:
            self.request_stop()
            try:
                self.close()
            except pipes.NativePipeStopPending:
                pass  # Construction slot and owner fence retain exact refs.
            raise

    @property
    def deadline(self):
        return self._deadline

    @property
    def node(self):
        return self._node_ref

    @property
    def owner(self):
        return self._owner_ref

    @property
    def profile(self):
        return self._profile_ref

    @property
    def binary(self):
        return self._binary_path

    @property
    def stamp(self):
        return self._binary_stamp

    @property
    def resources(self):
        return self._resources_profile

    @property
    def root(self):
        return self._history_root

    @property
    def pin(self):
        return unpack(self._pin_raw)

    def remaining(self):
        self.check()
        return max(0, self.deadline - time.monotonic())

    def check(self):
        if self._cancel.is_set() or self._caller_cancel.is_set():
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CANCELLED')
        if time.monotonic() >= self.deadline:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_DEADLINE')
        if self.closed or self._failed or self._resource_retired:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CLOSED')
        if getattr(self._checking, 'active', False):
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_REENTRANT')
        self._checking.active = True
        try:
            self._caller_check()
        finally:
            self._checking.active = False
        if self._cancel.is_set() or self._caller_cancel.is_set():
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CANCELLED')
        if time.monotonic() >= self.deadline:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_DEADLINE')
        if self.closed or self._failed or self._resource_retired:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CLOSED')
        for owner, database, lease in self._lifetimes:
            if (owner._closed or owner._failed or getattr(owner, '_native_pipe_closing', False)
                    or database is None or lease is None or owner._db is not database
                    or owner._lease != lease):
                raise ValueError('GG_OWNED_PUBLIC_PROFILE_CHANGED')
        node, pin = self.node, self.pin
        if (node.owner is not self.owner or node.profile is not self.profile
                or node._node is not self._epoch or node._transport is not self._transport
                or node._node.get('process') is not self._light_process
                or node.anchor is not self._anchor or node.anchor != pin
                or not isinstance(self.profile._body, dict) or self.profile._body.get('pin') != pin
                or Path(node.binary) != self.binary or node._stamp != self.stamp
                or resources.current(node) != self.resources or not node.process_ready()):
            raise ValueError('GG_OWNED_PUBLIC_LIGHT_EPOCH_CHANGED')
        info = self.binary.stat()
        if (info.st_size, info.st_mtime_ns) != self.stamp:
            raise ValueError('GG_CONSENSUS_BINARY_CHANGED')

    def _watch(self):
        # Only Event and monotonic observations run on this bounded watcher.
        while not self._watch_done.wait(min(.025, max(0, self.deadline-time.monotonic()))):
            if self._caller_cancel.is_set() or time.monotonic() >= self.deadline:
                self.request_stop()
                return
            now = time.monotonic()
            for stream in self._streams:
                stream.expire_request(now)

    @contextmanager
    def _operation(self):
        while not self._lock.acquire(blocking=False):
            self.check()
            self._cancel.wait(min(.025, self.remaining()))
        try:
            if self._active_thread is not None:
                raise ValueError('GG_OWNED_PUBLIC_VERIFIER_REENTRANT')
            self.check()
            self._active_thread = threading.get_ident()
            try:
                yield
                self.check()
            finally:
                self._active_thread = None
        finally:
            self._lock.release()

    def _check_path(self):
        self.check()
        super()._check_path()
        if self._root_identity is not None and not os.path.samestat(
                self._root_identity, self.root.stat(follow_symlinks=False)):
            raise ValueError('GG_COMMITTEE_HISTORY_PATH')

    @contextmanager
    def _disk_lock(self):
        self._check_path()
        path = self.root / 'history.lock'
        fd = secure_open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size not in (0, 1):
                raise ValueError('GG_COMMITTEE_HISTORY_LOCK')
            while True:
                self.check()
                try:
                    file_locks.flock(fd, file_locks.LOCK_EX | file_locks.LOCK_NB)
                    break
                except BlockingIOError:
                    self._cancel.wait(min(.025, self.remaining()))
            if os.fstat(fd).st_size == 0:
                os.write(fd, b'0')
                os.fsync(fd)
            _private_path(path, 0o600)
            self.check()
            yield
        finally:
            os.close(fd)

    def _read(self, epoch):
        self.check()
        result = super()._read(epoch)
        self.check()
        return result

    def _sync(self):
        self.check()
        while self.epoch < history.MAX_RECORDS and self._path(self.epoch + 1).exists():
            self.check()
            raw, value = self._read(self.epoch + 1)
            if self.bytes + len(raw) > history.MAX_BYTES:
                raise ValueError('GG_COMMITTEE_HISTORY_LIMIT')
            result = self._stream.call('transition', transition=value)
            if result.get('epoch') != str(self.epoch + 1):
                raise ValueError('GG_COMMITTEE_HISTORY_RECORD')
            self.epoch += 1
            self.bytes += len(raw)

    def _append(self, value):
        self.check()
        raw = pack(value)
        try:
            epoch = int(value['state']['protocol']['pending_committee']['next']['epoch'])
        except (TypeError, KeyError, ValueError):
            raise ValueError('GG_COMMITTEE_HISTORY_RECORD') from None
        if not 0 < len(raw) <= 256*1024 or self.bytes + len(raw) > history.MAX_BYTES:
            raise ValueError('GG_COMMITTEE_HISTORY_LIMIT')
        if epoch <= self.epoch:
            previous, _ = self._read(epoch)
            if previous != raw:
                raise ValueError('GG_COMMITTEE_HISTORY_DIFFERENT_PREDECESSOR_CERTIFICATE')
            return
        if epoch != self.epoch + 1:
            raise ValueError('GG_COMMITTEE_HISTORY_GAP')
        result = self._stream.call('transition', transition=value)
        if result.get('epoch') != str(epoch):
            raise ValueError('GG_COMMITTEE_HISTORY_RECORD')
        temporary = self.root / ('.pending-' + secrets.token_hex(16))
        try:
            self.check()
            fd = secure_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            set_private_mode(temporary, 0o600)
            self.check()
            os.replace(temporary, self._path(epoch))
            sync_directory(self.root)
            self.epoch = epoch
            self.bytes += len(raw)
        except BaseException:
            self._failed = True
            self.request_stop()  # No unjournaled native trust can be reused.
            raise

    def refresh(self):
        with self._operation(), self._disk_lock():
            self._sync()
            return self.epoch

    def append(self, value):
        value = deepcopy(value)
        with self._operation(), self._disk_lock():
            self._sync()
            self._append(value)

    def transition(self, epoch):
        with self._operation(), self._disk_lock():
            self._sync()
            if type(epoch) is not int or not 1 <= epoch <= self.epoch:
                raise ValueError('GG_COMMITTEE_HISTORY_SELECTOR')
            return self._read(epoch)[1]

    def _verify_owned(self, payload, binary, stamp):
        payload = deepcopy(payload)
        if (Path(binary) != self.binary or stamp != self.stamp
                or not isinstance(payload, dict) or payload.get('genesis') != self.pin['genesis']
                or payload.get('genesis_hash') != self.pin['genesis_hash']
                or payload['genesis'].get('schema') != 'gg.native.genesis.v7'
                or 'committee_trust_path' in payload):
            raise ValueError('GG_OWNED_PUBLIC_PROOF_BINDING')
        with self._operation(), self._disk_lock():
            self._sync()
            packet = deepcopy(payload)
            transitions = packet.pop('committee_transitions', [])
            if not isinstance(transitions, list) or len(transitions) > 128:
                raise ValueError('GG_CONSENSUS_PROOF_LIMIT')
            for index, value in enumerate(transitions, 1):
                self.check()
                try:
                    epoch = value['state']['protocol']['pending_committee']['next']['epoch']
                except (KeyError, TypeError):
                    raise ValueError('GG_COMMITTEE_HISTORY_RECORD') from None
                if epoch != str(index):
                    raise ValueError('GG_COMMITTEE_HISTORY_GAP')
                self._append(value)
            state = packet['state']['protocol']
            needed = int(state['committee']['epoch'])
            if state.get('pending_committee') is not None:
                needed = int(state['pending_committee']['next']['epoch'])
            if not 0 <= needed <= self.epoch:
                raise ValueError('GG_COMMITTEE_HISTORY_GAP')
            if needed == self.epoch:
                return deepcopy(self._stream.call('verify', proof=packet)['result'])
            previous = self._historical
            if (previous is None or previous.closed or previous.process.poll() is not None
                    or self._historical_epoch > needed):
                if previous is not None:
                    previous.close()
                    self._streams = tuple(s for s in self._streams if s is not previous)
                previous = _OwnedStream(self)
                self._historical = previous
                self._historical_epoch = 0
            for epoch in range(self._historical_epoch + 1, needed + 1):
                self.check()
                previous.call('transition', transition=self._read(epoch)[1])
                self._historical_epoch = epoch
            return deepcopy(previous.call('verify', proof=packet)['result'])

    @contextmanager
    def activated(self):
        """Scope all ordinary proof helpers to this owner; hook mandatory."""
        self.check()
        if getattr(native._verify_public, '_owned_public_verification_v1', False) is not True:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_HOOK_REQUIRED')
        previous = current()
        if previous is not None and previous is not self:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_ALREADY_ACTIVE')
        token = _ACTIVE.set(self)
        try:
            yield self
        finally:
            _ACTIVE.reset(token)

    def verify(self, payload):
        # Retain ALL gg_consensus result/schema/quorum/state-root checks.
        payload = deepcopy(payload)
        with self.activated():
            return native._verify_public(payload, self.binary, self.stamp)

    def request_stop(self):
        self._cancel.set()
        self._watch_done.set()
        for stream in self._streams:
            stream.request_stop()

    def close(self):
        if self._resource_retired:
            return
        self.request_stop()
        if not self._lock.acquire(blocking=False):
            raise pipes.NativePipeStopPending()
        try:
            if self._active_thread is not None or getattr(self._checking, 'active', False):
                raise pipes.NativePipeStopPending()
            self.closed = True
            for stream in self._streams:
                stream.close()
            watcher = self._watcher
            if watcher is not None and watcher is not threading.current_thread():
                try:
                    watcher.join(min(.025, max(0, self.deadline-time.monotonic())))
                except RuntimeError:
                    if watcher.ident is not None or watcher.is_alive():
                        raise pipes.NativePipeStopPending() from None
                if watcher.is_alive():
                    raise pipes.NativePipeStopPending()
            self._resource_retired = True
            pipes.release_owned_pipe(self)
        finally:
            self._lock.release()
