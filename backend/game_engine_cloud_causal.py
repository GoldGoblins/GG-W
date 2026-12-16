"""Bounded native backend for the existing coordinate-authoritative learner.

The GUI submits finite requests and receives completion signals. One installed
Node host owns the native row pool; it never schedules learning or saves a model.
Only the existing parent workbench can admit and checkpoint a returned trial.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading

from backend.application_paths import PROJECT_ROOT, STATE_ROOT
from backend.game_engine_adapter_transport import BoundedWorker, MAX_MESSAGE
from backend.platform_build import build_environment, build_tool
from backend.platform_process import background_options
from backend.platform_support import find_executable

_OPS = frozenset(('capability', 'seed', 'run', 'release'))
_ID = re.compile(r'[A-Za-z0-9:_-]{1,96}\Z')
_MAX_PENDING = 20
_MAX_PENDING_BYTES = 24 * 1024**2
_EMPTY_WORKER_GRACE = 3.0
_BUILD_LOCK = threading.Lock()
_FLAGS = ('/nologo', '/O2', '/MD', '/TC', '/fp:strict', '/LD')


def native_binary(*, cache_root=None):
    """Compile one current kernel using installed tools; retain its runtime only."""
    if os.name != 'nt':
        raise RuntimeError('CAUSAL_NATIVE_PLATFORM_UNAVAILABLE')
    node = find_executable('node')
    if not node:
        raise RuntimeError('CAUSAL_NATIVE_NODE_UNAVAILABLE')
    source = PROJECT_ROOT / 'native/cloud-causal/causal.c'
    raw = source.read_bytes()
    if not 0 < len(raw) <= 1024**2:
        raise RuntimeError('CAUSAL_NATIVE_SOURCE_INVALID')
    abi = subprocess.check_output([node, '-p', 'JSON.stringify({abi:process.versions.modules,arch:process.arch,platform:process.platform})'],
                                  timeout=5, **background_options()).strip()
    key = hashlib.sha256(raw + b'\0' + abi + repr(_FLAGS).encode()).hexdigest()
    root = Path(cache_root) if cache_root is not None else STATE_ROOT / 'native/cloud-causal'
    target = root / key[:24] / 'causal.node'
    manifest = target.with_suffix('.json')
    with _BUILD_LOCK:
        if target.is_file() and manifest.is_file() and manifest.stat().st_size <= 1024:
            try:
                record = json.loads(manifest.read_text(encoding='utf-8'))
                if (record.get('source') == key and 0 < target.stat().st_size <= 2 * 1024**2
                        and record.get('binary') == hashlib.sha256(target.read_bytes()).hexdigest()):
                    return node, target
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        root.mkdir(parents=True, exist_ok=True)
        # All compiler scratch is owned by this invocation and always removed.
        with tempfile.TemporaryDirectory(prefix='build-', dir=root) as temporary:
            scratch = Path(temporary)
            frozen = scratch / 'causal.c'
            frozen.write_bytes(raw)
            binary = scratch / 'causal.node'
            env = build_environment()
            env.update(TEMP=str(scratch), TMP=str(scratch))
            command = [build_tool('cl.exe', env), *_FLAGS, str(frozen),
                       '/Fo' + str(scratch / 'causal.obj'), '/Fe' + str(binary),
                       '/link', '/IMPLIB:' + str(scratch / 'causal.lib'),
                       '/PDB:' + str(scratch / 'causal.pdb')]
            built = subprocess.run(command, cwd=scratch, env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=35, **background_options())
            if built.returncode or not binary.is_file() or not 0 < binary.stat().st_size <= 2 * 1024**2:
                raise RuntimeError('CAUSAL_NATIVE_BUILD_UNAVAILABLE')
            target.parent.mkdir(parents=True, exist_ok=True)
            record = {'source':key,'binary':hashlib.sha256(binary.read_bytes()).hexdigest()}
            os.replace(binary, target)
            metadata = scratch / 'causal.json'
            metadata.write_text(json.dumps(record,separators=(',',':')),encoding='utf-8')
            os.replace(metadata, manifest)
        return node, target


class _Worker(BoundedWorker):
    def __init__(self):
        node, binary = native_binary()
        script = PROJECT_ROOT / 'native/cloud-causal/worker.mjs'
        self._start_worker([node, '--max-old-space-size=256', str(script), str(binary)],
                           os.environ.copy())


class CloudCausalSession:
    """One bounded queue; callbacks never execute under the admission lock.

    Cancelling a lane invalidates its queued/in-flight receipts immediately.
    Its already executing finite kernel may unwind, but cannot publish or save.
    Closing the pane/application also terminates the owned child off the GUI.
    """
    def __init__(self, complete, *, worker_factory=None):
        self._complete = complete
        self._factory = worker_factory or _Worker
        self._lock = threading.Lock()
        self._pending = {}
        self._bytes = 0
        self._queue = queue.Queue(maxsize=_MAX_PENDING)
        self._worker = None
        self._closer = None
        self._closed = False
        self._thread = threading.Thread(target=self._serve, name='gg-causal-native', daemon=True)
        self._thread.start()

    @staticmethod
    def _parse(raw):
        if not isinstance(raw, str) or len(raw) > MAX_MESSAGE:
            raise ValueError('CAUSAL_NATIVE_REQUEST_INVALID')
        def pairs(items):
            out = {}
            for key, value in items:
                if key in out:
                    raise ValueError('CAUSAL_NATIVE_REQUEST_INVALID')
                out[key] = value
            return out
        value = json.loads(raw, object_pairs_hook=pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if not isinstance(value, dict):
            raise ValueError('CAUSAL_NATIVE_REQUEST_INVALID')
        return value

    def request(self, action, raw=''):
        try:
            if action == 'cancel':
                value = self._parse(raw)
                if set(value) != {'lane'} or not isinstance(value['lane'], str) or not _ID.fullmatch(value['lane']):
                    raise ValueError()
                self.cancel(value['lane'])
                return {'status': 'PASS'}
            if action != 'submit':
                raise ValueError()
            value, size = self.parse_submission(raw)
            with self._lock:
                if self._closed:
                    return {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_CLOSED'}
                if value['id'] in self._pending:
                    return {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_DUPLICATE_REQUEST'}
                if len(self._pending) >= _MAX_PENDING or self._bytes + size > _MAX_PENDING_BYTES:
                    return {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_QUEUE_FULL'}
                job = dict(value, size=size, cancelled=False)
                self._pending[value['id']] = job
                self._bytes += size
                try:
                    self._queue.put_nowait(job)
                except queue.Full:
                    self._pending.pop(value['id'])
                    self._bytes -= size
                    return {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_QUEUE_FULL'}
            return {'status': 'PENDING'}
        except (ValueError, TypeError, RecursionError, UnicodeError):
            return {'status': 'ERROR', 'error': 'CAUSAL_NATIVE_REQUEST_INVALID'}

    @classmethod
    def parse_submission(cls, raw):
        value = cls._parse(raw)
        if (set(value) != {'id', 'op', 'data'} or not isinstance(value['id'], str)
                or not _ID.fullmatch(value['id']) or value['op'] not in _OPS
                or not isinstance(value['data'], dict)):
            raise ValueError('CAUSAL_NATIVE_REQUEST_INVALID')
        lane = value['data'].get('lane')
        size = len(raw.encode('utf-8'))
        if not isinstance(lane, str) or not _ID.fullmatch(lane) or size > MAX_MESSAGE:
            raise ValueError('CAUSAL_NATIVE_REQUEST_INVALID')
        return value, size

    def _emit(self, identifier, answer):
        try:
            raw = json.dumps(answer, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            if len(raw.encode('utf-8')) > MAX_MESSAGE:
                raw = '{"status":"ERROR","error":"CAUSAL_NATIVE_RESPONSE_CAPACITY"}'
        except (ValueError, TypeError, RecursionError, UnicodeError):
            raw = '{"status":"ERROR","error":"CAUSAL_NATIVE_RESPONSE_INVALID"}'
        try:
            self._complete(identifier, raw)
        except (ValueError, TypeError, RuntimeError):
            # A destroyed Qt receiver is not a reason to retain a model/job.
            pass

    def _serve(self):
        # This thread serializes seed/run/release. A quiet lane can still own
        # a model, so only arm retirement after the last explicit release.
        resident_lanes = set()
        retire = False
        while True:
            try:
                job = self._queue.get(timeout=_EMPTY_WORKER_GRACE if retire else None)
            except queue.Empty:
                with self._lock:
                    if self._closed:
                        return
                    if self._pending:
                        continue
                    idle, self._worker = self._worker, None
                retire = False
                if idle is not None:
                    idle.close()
                idle = None
                continue
            if job is None:
                return
            with self._lock:
                if self._closed:
                    return
                if job['cancelled']:
                    job = None
                    continue
            try:
                if self._worker is None and job['op'] == 'release' and set(job['data']) == {'lane'}:
                    result = {'released': True}
                else:
                    result = self._execute(job)
                if job['op'] == 'seed':
                    resident_lanes.add(job['data']['lane'])
                    retire = False
                elif job['op'] == 'release':
                    resident_lanes.discard(job['data']['lane'])
                    retire = not resident_lanes and self._worker is not None
                answer = {'status': 'PASS', 'result': result}
            except Exception as error:
                worker = self._worker
                # Protocol/domain errors leave a healthy source intact. A
                # stopped child is never silently replaced for an in-flight job.
                if worker is not None and getattr(worker, 'closed', False):
                    self._worker = None
                    resident_lanes.clear()
                    retire = False
                code = str(error)
                if not re.fullmatch(r'[A-Z][A-Z0-9_]{2,100}', code):
                    code = 'CAUSAL_NATIVE_UNAVAILABLE' if self._worker is None else 'CAUSAL_NATIVE_FAILED'
                answer = {'status': 'ERROR', 'error': code}
            with self._lock:
                current = self._pending.get(job['id'])
                if current is job:
                    self._pending.pop(job['id'])
                    self._bytes -= job['size']
                publish = current is job and not job['cancelled'] and not self._closed
            if publish:
                self._emit(job['id'], answer)
            # Do not keep the last wire seed/result alive while idle on get().
            job = result = answer = current = worker = None

    def _execute(self, job):
        worker = self._worker
        if worker is None:
            worker = self._factory()
            with self._lock:
                closed = self._closed
                if not closed:
                    self._worker = worker
            if closed:
                worker.close()
                return
        return worker.request(job['op'], timeout=20, **job['data'])

    def cancel(self, lane):
        cancelled = []
        with self._lock:
            for identifier, job in list(self._pending.items()):
                if job['data']['lane'] == lane:
                    job['cancelled'] = True
                    self._pending.pop(identifier)
                    self._bytes -= job['size']
                    cancelled.append(identifier)
            # Retire cancelled queued inputs now, including their large seed
            # strings. Repeated cancel/reseed must not fill a physical queue
            # with requests that no longer count against its logical budget.
            kept = []
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                if item is None or not item['cancelled']:
                    kept.append(item)
            for item in kept:
                self._queue.put_nowait(item)
        for identifier in cancelled:
            self._emit(identifier, {'status': 'ERROR', 'error': 'GEOMETRIC_CANCELLED'})

    def close(self, *, wait=False, timeout=40):
        with self._lock:
            if self._closed:
                closer = self._closer
            else:
                self._closed = True
                for job in self._pending.values():
                    job['cancelled'] = True
                self._pending.clear()
                self._bytes = 0
                worker = self._worker
                self._worker = None
                while True:
                    try:
                        self._queue.get_nowait()
                    except queue.Empty:
                        break
                self._queue.put_nowait(None)
                closer = (threading.Thread(target=worker.close, name='gg-causal-native-close', daemon=True)
                          if worker is not None else None)
                self._closer = closer
                if closer is not None:
                    closer.start()
        if wait:
            self._thread.join(timeout=max(0, timeout))
            if closer is not None:
                closer.join(timeout=max(0, timeout))
            return not self._thread.is_alive() and (closer is None or not closer.is_alive())
        return None
