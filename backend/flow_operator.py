"""Private same-desktop FLOW transport. Clients never own model execution.

The active UI owns the service, endpoint and leader lock. Commands contain
only data and a captured expected task binding; the UI revalidates authority.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import threading
import time
import uuid

from backend.platform_files import (NOFOLLOW, atomic_replace, is_link,
    mode_matches, owned_by_current_user, secure_open, set_private_mode)
from backend.platform_support import file_locks, private_runtime_root
from backend.task_scoped_action_grant import runtime_authorize_effect

SCHEMA = 'gg.flow-operator.v1'
MAX_REQUEST_BYTES = 1024 * 1024
MAX_REPLY_BYTES = 1024 * 1024
MAX_PENDING = 64
DRAIN_BATCH = 8
_ACTIONS = frozenset({'fork_checkpoint', 'fork', 'submit', 'status', 'result', 'jobs', 'detail', 'dependencies', 'pause', 'resume', 'cancel', 'events', 'recover', 'decision_prepare', 'decision_observe','outcomes','record_outcome','revise_plan'})
_BINDING = ('task_id', 'target_object_id', 'target_source_revision', 'grant_sha256')
_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_SHA = re.compile(r'^[a-f0-9]{64}$')
_PRIVATE = frozenset({'scope', 'binding', 'receipt', 'expected', 'lease', 'lease_until', 'owner', 'spec',
    'task_scoped_authorization', 'client', 'client_id', 'endpoint', 'session', 'store_root',
    'task_id', 'target_object_id', 'target_source_revision', 'grant_sha256', 'pending_id',
    'request_capture_sha256', 'approval_scope_revision', 'authorization_sha256',
    'access_token', 'refresh_token', 'api_key', 'password', 'GG_FLOW_CLIENT', 'GG_FLOW_ENDPOINT'})


class FlowOperatorError(ValueError):
    pass


def _error(reason, **details):
    return dict(status='ERROR', reason=reason, **details)


# These commands address an existing public run, unlike creation or fork.
_INTERRUPT_RUN_ACTIONS = frozenset({'status', 'result', 'jobs', 'detail',
    'dependencies', 'pause', 'resume', 'cancel', 'events', 'recover', 'wait', 'export-events', 'decision-prepare', 'decision-observe','outcomes','record_outcome','revise_plan','review-outcome','revise-plan'})


def _interrupted(run_id=None):
    value = _error('FLOW_CLIENT_INTERRUPTED', completion_uncertain=True,
                   additional_cancel_requested=False)
    if isinstance(run_id, str) and _ID.fullmatch(run_id):
        value['run_id'] = run_id
    return value


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _decode(text):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise FlowOperatorError('FLOW_DUPLICATE_JSON_FIELD')
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(FlowOperatorError('FLOW_NONFINITE_JSON')))


def _directory(path, *, create=False):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\', '//')):
        raise FlowOperatorError('FLOW_ENDPOINT_INVALID')
    if any(is_link(p) for p in (path, *path.parents)):
        raise FlowOperatorError('FLOW_ENDPOINT_LINK_FORBIDDEN')
    if create:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not owned_by_current_user(path):
            raise FlowOperatorError('FLOW_ENDPOINT_OWNER_INVALID')
        if not mode_matches(path, 0o700):
            set_private_mode(path, 0o700)
    if not path.is_dir() or not owned_by_current_user(path) or not mode_matches(path, 0o700):
        raise FlowOperatorError('FLOW_ENDPOINT_OWNER_INVALID')
    return path


def _regular(path, *, absent=False):
    if is_link(path):
        raise FlowOperatorError('FLOW_ENDPOINT_LINK_FORBIDDEN')
    try:
        info = path.stat(follow_symlinks=False)
    except FileNotFoundError:
        if absent:
            return
        raise FlowOperatorError('FLOW_ENDPOINT_UNAVAILABLE') from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not owned_by_current_user(path):
        raise FlowOperatorError('FLOW_ENDPOINT_FILE_INVALID')


def _atomic(path, value):
    temp = path.parent / ('.flow-' + uuid.uuid4().hex)
    try:
        fd = secure_open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(_json(value).encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        _regular(path, absent=True)
        atomic_replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _descriptor(root):
    path = root / 'endpoint.json'
    _regular(path)
    with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise FlowOperatorError('FLOW_ENDPOINT_INVALID')
    value = _decode(raw)
    if (not isinstance(value, dict) or value.get('schema') != SCHEMA or
        not _ID.fullmatch(str(value.get('session') or '')) or
        not _ID.fullmatch(str(value.get('client') or ''))):
        raise FlowOperatorError('FLOW_ENDPOINT_INVALID')
    return value


def _connect(root):
    for name in ('commands.sqlite', 'commands.sqlite-wal', 'commands.sqlite-shm'):
        _regular(root / name, absent=True)
    db = sqlite3.connect(str(root / 'commands.sqlite'), timeout=3, isolation_level=None,
                         check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def _timeout(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 60:
        raise FlowOperatorError('FLOW_TIMEOUT_INVALID')
    return float(value)


def _expected(value):
    if value is None:
        token = runtime_authorize_effect('flow.delegate')
        value = {key: token.get(key) for key in _BINDING} if isinstance(token, dict) else None
    if value is None:
        return None
    if (not isinstance(value, dict) or set(value) != set(_BINDING) or
        any(not isinstance(value[key], str) for key in _BINDING) or
        not _ID.fullmatch(value['task_id']) or not _ID.fullmatch(value['target_object_id']) or
        not _SHA.fullmatch(value['target_source_revision']) or not _SHA.fullmatch(value['grant_sha256'])):
        raise FlowOperatorError('FLOW_EXPECTED_TASK_INVALID')
    return value


def _payload(action, payload):
    if action not in _ACTIONS or not isinstance(payload, dict):
        raise FlowOperatorError('FLOW_COMMAND_INVALID')
    if len(_json(payload).encode('utf-8')) > MAX_REQUEST_BYTES:
        raise FlowOperatorError('FLOW_REQUEST_TOO_LARGE')
    allowed = {'run_id', 'request_id'}
    if action == 'submit':
        allowed = {'request', 'jobs', 'budget', 'context', 'request_id', 'work_report','outcome_contract'}
        if not isinstance(payload.get('request'), str) or not payload['request'].strip() or len(payload['request']) > 64000:
            raise FlowOperatorError('FLOW_REQUEST_INVALID')
        if 'jobs' in payload and not isinstance(payload['jobs'], list):
            raise FlowOperatorError('FLOW_PLAN_INVALID')
        if 'budget' in payload and (not isinstance(payload['budget'], dict) or
            set(payload['budget']) - {'max_calls', 'max_inflight', 'deadline_s', 'timeout_s', 'retries'}):
            raise FlowOperatorError('FLOW_BUDGET_INVALID')
        if 'context' in payload and (not isinstance(payload['context'], str) or len(payload['context']) > 8000):
            raise FlowOperatorError('FLOW_CONTEXT_INVALID')
    else:
        if not isinstance(payload.get('run_id'), str) or not _ID.fullmatch(payload['run_id']):
            raise FlowOperatorError('FLOW_EXACT_RUN_REQUIRED')
        if action == 'fork':
            allowed.add('checkpoint')
            if not isinstance(payload.get('checkpoint'), str) or not _SHA.fullmatch(payload['checkpoint']):
                raise FlowOperatorError('FLOW_FORK_CHECKPOINT_CHANGED')
        if action in ('record_outcome','revise_plan'):
            allowed.add('expected_revision')
            if not isinstance(payload.get('expected_revision'),str) or not _SHA.fullmatch(payload['expected_revision']):raise FlowOperatorError('FLOW_TASK_REVISION_CHANGED')
            if action=='record_outcome':
                allowed|={'outcome','goal_assessment','remaining_goal','requirement_id','interaction_error','note','evidence_jobs'}
                from backend.flow_outcomes import validate_review
                validate_review({k:v for k,v in payload.items() if k not in ('run_id','request_id')})
            else:
                allowed.add('plan')
                if not isinstance(payload.get('plan'),dict):raise FlowOperatorError('FLOW_PLAN_INVALID')
        if action=='outcomes':
            allowed|={'record','record_id','offset','record_revision'}
            if set(payload)-{'run_id','request_id'}:
                from backend.flow_outcomes import validate_read
                validate_read(payload)
        if action in ('pause','cancel') and 'decision_file' in payload:
            allowed.add('decision_file')
            if not isinstance(payload['decision_file'],str) or not 1<=len(payload['decision_file'])<=4096:
                raise FlowOperatorError('FLOW_DECISION_FILE_INVALID')
        if action=='decision_prepare':
            allowed.add('control_action')
            if payload.get('control_action') not in ('pause','cancel'):
                raise FlowOperatorError('FLOW_DECISION_ACTION_INVALID')
        if action=='decision_observe':
            allowed.add('decision_id')
            if not isinstance(payload.get('decision_id'),str) or not _SHA.fullmatch(payload['decision_id']):
                raise FlowOperatorError('FLOW_DECISION_ID_INVALID')
        if action == 'recover':
            allowed |= {'view', 'job_id', 'after', 'limit', 'blocking'}
            if payload.get('view') == 'events': allowed.add('through')
            if ('through' in payload and (type(payload['through']) is not int or not 0 <= payload['through'] < 2**63)
                    or type(payload.get('after', 0)) is int and payload.get('after', 0) >= 2**63):
                raise FlowOperatorError('FLOW_PAGE_INVALID')
            if payload.get('view', 'snapshot') not in ('snapshot', 'jobs', 'detail', 'dependencies', 'events'):
                raise FlowOperatorError('FLOW_READ_VIEW_INVALID')
            if ('after' in payload and (type(payload['after']) is not int or payload['after'] < 0)
                    or 'limit' in payload and (type(payload['limit']) is not int or not 1 <= payload['limit'] <= 200)
                    or 'blocking' in payload and type(payload['blocking']) is not bool):
                raise FlowOperatorError('FLOW_PAGE_INVALID')
            if ('job_id' in payload and (not isinstance(payload['job_id'], str) or not _ID.fullmatch(payload['job_id']))
                    or payload.get('view') in ('detail', 'dependencies') and not payload.get('job_id')):
                raise FlowOperatorError('FLOW_EXACT_JOB_REQUIRED')
        if action in ('jobs', 'dependencies', 'events'):
            allowed |= {'after', 'limit', 'state'} if action == 'jobs' else {'after', 'limit', 'blocking'} if action == 'dependencies' else {'after', 'limit', 'job_id', 'through'}
            if action == 'events' and 'job_id' in payload and (not isinstance(payload['job_id'], str) or not _ID.fullmatch(payload['job_id'])):
                raise FlowOperatorError('FLOW_EXACT_JOB_REQUIRED')
            if action == 'events' and ('through' in payload and (type(payload['through']) is not int or not 0 <= payload['through'] < 2**63) or type(payload.get('after',0)) is int and payload.get('after',0) >= 2**63):
                raise FlowOperatorError('FLOW_PAGE_INVALID')
            if action == 'dependencies' and 'blocking' in payload and type(payload['blocking']) is not bool:
                raise FlowOperatorError('FLOW_PAGE_INVALID')
            if ('limit' in payload and (type(payload['limit']) is not int or not 1 <= payload['limit'] <= 200)) or ('after' in payload and (type(payload['after']) is not int or payload['after'] < 0)):
                raise FlowOperatorError('FLOW_PAGE_INVALID')
            if 'state' in payload and payload['state'] not in ('', 'READY', 'WAITING', 'RUNNING', 'COMPLETED', 'FAILED', 'BLOCKED', 'CANCELLED'):
                raise FlowOperatorError('FLOW_PAGE_INVALID')
        if action in ('detail', 'dependencies'):
            allowed.add('job_id')
            if not isinstance(payload.get('job_id'), str) or not _ID.fullmatch(payload['job_id']):
                raise FlowOperatorError('FLOW_EXACT_JOB_REQUIRED')
    if set(payload) - allowed:
        raise FlowOperatorError('FLOW_COMMAND_FIELD_INVALID')
    if 'request_id' in payload and (not isinstance(payload['request_id'], str) or not _ID.fullmatch(payload['request_id'])):
        raise FlowOperatorError('FLOW_REQUEST_ID_INVALID')
    return payload


def _public(value, forbidden=()):
    if isinstance(value, dict):
        return {str(k): _public(v, forbidden) for k, v in value.items() if k not in _PRIVATE}
    if isinstance(value, list):
        return [_public(v, forbidden) for v in value]
    if isinstance(value, str):
        for text in forbidden:
            if text and len(text) >= 8:
                value = value.replace(text, '[private]')
    return value


def _runtime_diagnostics(value):
    """An older live desktop cannot prove the updated human chat route.

    Annotate its reply only. Never retry an effect, approve a run, or start a
    replacement runtime because the desktop needs its normal full restart.
    """
    if not isinstance(value, dict) or not value.get('approval_required'):
        return value
    capabilities = value.get('runtime_capabilities') or {}
    version = capabilities.get('flow_chat_approval') if isinstance(capabilities, dict) else None
    if (type(version) is int and version >= 1 and
            value.get('approval_route') in {'READY', 'PENDING', 'CAPTURE_FAILED', 'UNAVAILABLE'}):
        return value
    value = dict(value)
    value.update(status='APPROVAL_ROUTE_UNAVAILABLE', approval_route='UNAVAILABLE',
        runtime_compatibility='LEGACY_APPROVAL_ROUTE_UNVERIFIED', restart_required=True,
        approval_notice='Den aktiva GG-instansen saknar verifierbar FLOW-godkännanderouting. '
            'Be inte om ett nytt ja. Starta om hela GG och fortsätt den sparade konversationen; '
            'QML-omladdning räcker inte. Körningen är kvar och inget godkännande har skapats.')
    value['notice'] = value['approval_notice']
    return value


class FlowOperatorServer:
    def __init__(self, root=None):
        self.root = _directory(Path(root) if root is not None else
            private_runtime_root() / 'flow-operator' / uuid.uuid4().hex, create=True)
        self.client_id, self.instance_id = uuid.uuid4().hex, uuid.uuid4().hex
        self._closed = False
        self._lock = threading.RLock()
        lock_path = self.root / 'leader.lock'
        _regular(lock_path, absent=True)
        self._leader = os.fdopen(secure_open(lock_path, os.O_CREAT | os.O_RDWR | NOFOLLOW, 0o600), 'r+b')
        try:
            file_locks.flock(self._leader, file_locks.LOCK_EX | file_locks.LOCK_NB)
        except BlockingIOError:
            self._leader.close()
            raise FlowOperatorError('FLOW_ENDPOINT_ALREADY_OWNED') from None
        self._db = None
        try:
            self._db = _connect(self.root)
            self._db.executescript('''PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS commands (
                id TEXT PRIMARY KEY, session TEXT NOT NULL, client TEXT NOT NULL,
                action TEXT NOT NULL, payload TEXT NOT NULL, expected TEXT NOT NULL,
                digest TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
                state TEXT NOT NULL, response TEXT NOT NULL DEFAULT '');
              CREATE INDEX IF NOT EXISTS flow_commands_ready ON commands(state,created);
            ''')
            self._db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE state IN ('PENDING','CLAIMED')",
                             (_json(_error('FLOW_ENDPOINT_RESTARTED')),))
            self._descriptor = dict(schema=SCHEMA, session=self.instance_id, client=self.client_id,
                                    pid=os.getpid(), closed=False)
            _atomic(self.root / 'endpoint.json', self._descriptor)
        except BaseException:
            if self._db is not None:
                self._db.close()
            self._leader.close()
            raise

    def endpoint_environment(self):
        if self._closed:
            return {}
        return dict(GG_FLOW_ENDPOINT=str(self.root), GG_FLOW_CLIENT=self.client_id)

    def drain(self, handler):
        if not callable(handler):
            raise TypeError('FLOW_HANDLER_REQUIRED')
        with self._lock:
            if self._closed:
                return 0
            count = 0
            self._db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE state='PENDING' AND expires<?",
                             (_json(_error('FLOW_COMMAND_EXPIRED')), time.time()))
            for _ in range(DRAIN_BATCH):
                self._db.execute('BEGIN IMMEDIATE')
                try:
                    row = self._db.execute("SELECT * FROM commands WHERE state='PENDING' ORDER BY created LIMIT 1").fetchone()
                    if row is None:
                        self._db.execute('COMMIT')
                        break
                    self._db.execute("UPDATE commands SET state='CLAIMED' WHERE id=?", (row['id'],))
                    self._db.execute('COMMIT')
                except BaseException:
                    self._db.execute('ROLLBACK')
                    raise
                expected = None
                try:
                    if row['session'] != self.instance_id or not hmac.compare_digest(row['client'], self.client_id):
                        raise FlowOperatorError('FLOW_STALE_CLIENT')
                    if row['expires'] <= time.time():
                        raise FlowOperatorError('FLOW_COMMAND_EXPIRED')
                    payload = _payload(row['action'], _decode(row['payload']))
                    expected = _decode(row['expected'])
                    if expected is not None:
                        # Validate captured data without resolving a different
                        # currently-active task when the original was None.
                        expected = _expected(expected)
                    value = handler(row['action'], payload, expected)
                    if not isinstance(value, dict):
                        raise FlowOperatorError('FLOW_HANDLER_RESULT_INVALID')
                    forbidden = [self.client_id, self.instance_id, str(self.root), *(expected or {}).values()]
                    value = _public(value, forbidden)
                    response = _json(value)
                    if len(response.encode('utf-8')) > MAX_REPLY_BYTES:
                        response = _json(_error('FLOW_REPLY_TOO_LARGE'))
                except Exception as exc:
                    reason = str(exc) if isinstance(exc, FlowOperatorError) else 'FLOW_OPERATION_FAILED'
                    response = _json(_error(reason))
                self._db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE id=? AND state='CLAIMED'",
                                 (response, row['id']))
                count += 1
            # Keep compact durable receipts, but do not retain repeated full
            # snapshots indefinitely. Expired replies are never re-executed.
            self._db.execute("UPDATE commands SET response=? WHERE state='DONE' AND id NOT IN (SELECT id FROM commands WHERE state='DONE' ORDER BY created DESC LIMIT 64)",
                             (_json(_error('FLOW_REPLY_EXPIRED')),))
            return count

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE state IN ('PENDING','CLAIMED')",
                                 (_json(_error('FLOW_ENDPOINT_CLOSED')),))
                self._descriptor['closed'] = True
                _atomic(self.root / 'endpoint.json', self._descriptor)
            finally:
                try:
                    self._db.close()
                finally:
                    try:
                        file_locks.flock(self._leader, file_locks.LOCK_UN)
                    finally:
                        self._leader.close()


def command(action, payload, timeout_s=15, expected=None):
    """Call the current UI endpoint. No endpoint means no worker fallback."""
    db, key, created = None, None, False
    interrupted_run_id = None
    client_interrupted = False
    try:
        timeout_s = _timeout(timeout_s)
        payload = _payload(action, payload)
        if action in _INTERRUPT_RUN_ACTIONS:
            interrupted_run_id = payload['run_id']
        if action in ('recover', 'fork_checkpoint', 'fork','outcomes','record_outcome','revise_plan'):
            if expected is not None:
                raise FlowOperatorError('FLOW_READ_EFFECT_BINDING_NOT_ACCEPTED')
        else:
            expected = _expected(expected)
        endpoint, client = os.environ.get('GG_FLOW_ENDPOINT', ''), os.environ.get('GG_FLOW_CLIENT', '')
        if not endpoint or not client:
            raise FlowOperatorError('FLOW_ENDPOINT_UNAVAILABLE')
        root = _directory(Path(endpoint))
        descriptor = _descriptor(root)
        if descriptor.get('closed'):
            raise FlowOperatorError('FLOW_ENDPOINT_CLOSED')
        if not hmac.compare_digest(client, descriptor['client']):
            raise FlowOperatorError('FLOW_CLIENT_MISMATCH')
        # A leftover descriptor is not a running UI. Test its actual leader
        # lock without sending signals or trusting a recycled process id.
        _regular(root / 'leader.lock')
        with os.fdopen(secure_open(root / 'leader.lock', os.O_RDWR | NOFOLLOW), 'r+b') as leader:
            try:
                file_locks.flock(leader, file_locks.LOCK_EX | file_locks.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                file_locks.flock(leader, file_locks.LOCK_UN)
                raise FlowOperatorError('FLOW_ENDPOINT_UNAVAILABLE')
        db = _connect(root)
        key = payload.get('request_id') or uuid.uuid4().hex
        content = _json(dict(action=action, payload=payload, expected=expected,
                             session=descriptor['session'], client=client))
        if len(content.encode('utf-8')) > MAX_REQUEST_BYTES:
            raise FlowOperatorError('FLOW_REQUEST_TOO_LARGE')
        digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
        expires = time.time() + timeout_s
        db.execute('BEGIN IMMEDIATE')
        try:
            existing = db.execute('SELECT digest FROM commands WHERE id=?', (key,)).fetchone()
            if existing and existing['digest'] != digest:
                raise FlowOperatorError('FLOW_REQUEST_ID_CONFLICT')
            if not existing:
                if db.execute("SELECT COUNT(*) FROM commands WHERE state IN ('PENDING','CLAIMED')").fetchone()[0] >= MAX_PENDING:
                    raise FlowOperatorError('FLOW_TRANSPORT_BUSY')
                db.execute('INSERT INTO commands(id,session,client,action,payload,expected,digest,created,expires,state) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (key, descriptor['session'], client, action, _json(payload), _json(expected), digest,
                     time.time(), expires, 'PENDING'))
                created = True
            db.execute('COMMIT')
        except (KeyboardInterrupt, EOFError):
            if db.in_transaction:
                try:
                    db.execute('ROLLBACK')
                except (sqlite3.Error, OSError):
                    pass  # Cleanup cannot replace the primary interruption.
            raise
        except BaseException:
            db.execute('ROLLBACK')
            raise
        _atomic(root / 'wake.json', {'wake': uuid.uuid4().hex})
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            row = db.execute('SELECT state,response FROM commands WHERE id=?', (key,)).fetchone()
            if row and row['state'] == 'DONE':
                return _runtime_diagnostics(_public(_decode(row['response']),
                    [client, descriptor['session'], str(root), *(expected or {}).values()]))
            time.sleep(.025)
        db.execute('BEGIN IMMEDIATE')
        try:
            row = db.execute('SELECT state,response FROM commands WHERE id=?', (key,)).fetchone()
            if row and row['state'] == 'DONE':
                value = _decode(row['response'])
            else:
                value = _error('FLOW_TRANSPORT_TIMEOUT', completion_uncertain=bool(row and row['state'] == 'CLAIMED'))
                # A claimed handler may already have prepared work. Preserve
                # its eventual receipt so the same id can retrieve the run
                # without replaying that effect. Only unclaimed work cancels.
                db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE id=? AND state='PENDING'",
                           (_json(value), key))
            db.execute('COMMIT')
        except (KeyboardInterrupt, EOFError):
            if db.in_transaction:
                try:
                    db.execute('ROLLBACK')
                except (sqlite3.Error, OSError):
                    pass  # Cleanup cannot replace the primary interruption.
            raise
        except BaseException:
            db.execute('ROLLBACK')
            raise
        return _runtime_diagnostics(_public(value,
            [client, descriptor['session'], str(root), *(expected or {}).values()]))
    except (KeyboardInterrupt, EOFError):
        # Observation stops; preserve committed PENDING/CLAIMED work and
        # its eventual native receipt. Never cancel, retry or recapture.
        client_interrupted = True
        return _interrupted(interrupted_run_id)
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, FlowOperatorError) else 'FLOW_TRANSPORT_FAILED'
        value = _error(reason)
        if db is not None and key and created:
            try:
                row = db.execute('SELECT state FROM commands WHERE id=?', (key,)).fetchone()
                if row and row['state'] == 'CLAIMED':
                    value['completion_uncertain'] = True
                db.execute("UPDATE commands SET state='DONE',payload='',expected='',response=? WHERE id=? AND state='PENDING'",
                           (_json(value), key))
            except sqlite3.Error:
                value['completion_uncertain'] = True
        return value
    finally:
        if db is not None:
            if client_interrupted:
                try:
                    db.close()
                except (sqlite3.Error, OSError, KeyboardInterrupt, EOFError):
                    pass  # Preserve the primary client-interruption receipt.
            else:
                db.close()


def wait(run_id, timeout_s=30, expected=None):
    """Bounded observation only. A timed-out wait does not start a background poller."""
    try:
        timeout_s = _timeout(timeout_s)
        deadline = time.monotonic() + timeout_s
        latest = {}
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            latest = command('status', {'run_id': run_id}, timeout_s=min(5, remaining), expected=expected)
            if latest.get('status') == 'ERROR':
                return latest
            state = str((latest.get('run') or latest.get('task') or {}).get('state') or latest.get('state') or '')
            if state in ('COMPLETED', 'FAILED', 'CANCELLED', 'PAUSED'):
                return latest
            time.sleep(min(.2, max(0, deadline - time.monotonic())))
        return dict(status='WAIT_TIMEOUT', observation=latest)
    except (KeyboardInterrupt, EOFError):
        return _interrupted(run_id)
    except FlowOperatorError as exc:
        return _error(str(exc))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise FlowOperatorError('FLOW_ARGUMENTS_INVALID')


def main(argv=None):
    interrupted_run_id = None
    try:
        parser = _Parser(prog='gg-flow', description='Use the current GG chat’s FLOW service without opening another conversation.')
        parser.add_argument('--timeout', type=float, default=15)
        sub = parser.add_subparsers(dest='action', required=True)
        submit = sub.add_parser('submit')
        submit.add_argument('--request')
        submit.add_argument('--request-id')
        for action in ('status', 'result', 'pause', 'resume', 'cancel', 'wait'):
            p = sub.add_parser(action)
            p.add_argument('run_id')
            if action in ('pause','cancel'):
                p.add_argument('--decision')
                p.add_argument('--observation-output')
        prepare=sub.add_parser('decision-prepare',help='Save a bound pause/stop decision without applying it')
        prepare.add_argument('run_id');prepare.add_argument('control_action',choices=('pause','cancel'));prepare.add_argument('destination')
        observe=sub.add_parser('decision-observe',help='Save actual status and partial outcomes without applying a decision')
        observe.add_argument('run_id');observe.add_argument('decision');observe.add_argument('destination')
        jobs = sub.add_parser('jobs')
        jobs.add_argument('run_id')
        jobs.add_argument('--after', type=int, default=0)
        jobs.add_argument('--limit', type=int, default=50)
        jobs.add_argument('--state', default='')
        detail = sub.add_parser('detail')
        detail.add_argument('run_id')
        detail.add_argument('job_id')
        dependencies = sub.add_parser('dependencies')
        dependencies.add_argument('run_id')
        dependencies.add_argument('job_id')
        dependencies.add_argument('--after', type=int, default=0)
        dependencies.add_argument('--limit', type=int, default=24)
        dependencies.add_argument('--blocking', action='store_true')
        events = sub.add_parser('events')
        events.add_argument('run_id')
        events.add_argument('--job-id', default='')
        events.add_argument('--after', type=int, default=0)
        events.add_argument('--limit', type=int, default=24)
        events.add_argument('--through', type=int)
        recover = sub.add_parser('recover')
        recover.add_argument('run_id')
        recover.add_argument('--view', choices=('snapshot','jobs','detail','dependencies','events'), default='snapshot')
        recover.add_argument('--job-id')
        recover.add_argument('--after', type=int, default=0)
        recover.add_argument('--limit', type=int, default=50)
        recover.add_argument('--blocking', action='store_true')
        recover.add_argument('--through', type=int)
        export = sub.add_parser('export-events')
        export.add_argument('run_id')
        export.add_argument('destination')
        export.add_argument('--job-id', default='')
        export.add_argument('--after', type=int, default=0)
        export.add_argument('--max-bytes', type=int, default=16*1024*1024)
        export.add_argument('--recovered', action='store_true')
        fork = sub.add_parser('fork')
        fork.add_argument('run_id')
        fork.add_argument('--request-id')
        for action in ('outcomes','review-outcome','revise-plan'):
            data=sub.add_parser(action,help='Read outcomes or save declared review/unapproved revision; JSON on stdin, no execution authority')
            data.add_argument('run_id')
            if action=='outcomes':
                data.add_argument('--record',choices=('task','review','revision','job','review-index','revision-index'))
                data.add_argument('--record-id',default='')
                data.add_argument('--offset',type=int,default=0)
                data.add_argument('--record-revision')
        args = parser.parse_args(argv)
        if (args.action in _INTERRUPT_RUN_ACTIONS and
                isinstance(args.run_id, str) and _ID.fullmatch(args.run_id)):
            interrupted_run_id = args.run_id
        if args.action == 'submit':
            if args.request is None:
                stream = getattr(sys.stdin, 'buffer', sys.stdin)
                data = stream.read(MAX_REQUEST_BYTES + 1)
                if len(data.encode('utf-8') if isinstance(data, str) else data) > MAX_REQUEST_BYTES:
                    raise FlowOperatorError('FLOW_REQUEST_TOO_LARGE')
                payload = _decode(data)
            else:
                payload = {'request': args.request}
            if args.request_id:
                if not isinstance(payload, dict):
                    raise FlowOperatorError('FLOW_COMMAND_INVALID')
                payload['request_id'] = args.request_id
            result = command('submit', payload, timeout_s=args.timeout)
        elif args.action in ('review-outcome','revise-plan'):
            stream=getattr(sys.stdin,'buffer',sys.stdin);raw=stream.read(MAX_REQUEST_BYTES+1)
            if len(raw.encode('utf-8') if isinstance(raw,str) else raw)>MAX_REQUEST_BYTES:raise FlowOperatorError('FLOW_REQUEST_TOO_LARGE')
            data=_decode(raw)
            if not isinstance(data,dict):raise FlowOperatorError('FLOW_COMMAND_INVALID')
            snapshot=command('outcomes',{'run_id':args.run_id},timeout_s=args.timeout)
            if snapshot.get('status')=='ERROR':result=snapshot
            elif args.action=='review-outcome':
                data.setdefault('expected_revision',snapshot.get('assessment_revision'))
                result=command('record_outcome',dict(data,run_id=args.run_id),timeout_s=args.timeout)
            else:
                result=command('revise_plan',dict(run_id=args.run_id,expected_revision=snapshot.get('task_revision'),plan=data),timeout_s=args.timeout)
        elif args.action=='decision-prepare':
            from backend.flow_decisions import validate,publish
            prepared=command('decision_prepare',{'run_id':args.run_id,'control_action':args.control_action},timeout_s=args.timeout)
            if prepared.get('status')=='ERROR':result=prepared
            else:
                document=validate(prepared.get('decision_document'))
                artifact=publish(args.destination,document)
                result=dict(schema='gg.flow-control-decision-file.v1',status='SAVED_ONLY',file=artifact,
                    run_id=args.run_id,decision_id=document['decision_id'],new_control=False,action_authority='NONE')
        elif args.action=='decision-observe':
            from backend.flow_decisions import read_file,publish
            source=read_file(args.decision)
            if source['document']['run_id']!=args.run_id:raise FlowOperatorError('FLOW_DECISION_TARGET_INVALID')
            observation=command('decision_observe',{'run_id':args.run_id,'decision_id':source['document']['decision_id']},timeout_s=args.timeout)
            if observation.get('status')=='ERROR':result=observation
            else:
                observation['source_decision']=source
                if observation['decision_status']=='NO_CONTROL_RECORDED':observation['decision_status']='SAVED_ONLY'
                artifact=publish(args.destination,observation)
                result=dict(schema='gg.flow-control-decision-file.v1',status='OBSERVATION_SAVED',file=artifact,
                    decision_status=observation['decision_status'],new_control=False,action_authority='NONE')
        elif args.action == 'export-events':
            from backend.flow_history_export import export_history
            def fetch_history(payload, left):
                reply = (command('recover', dict(view='events', **payload), timeout_s=min(5, left))
                    if args.recovered else command('events', payload, timeout_s=min(5, left)))
                if reply.get('reason') == 'FLOW_CLIENT_INTERRUPTED':
                    # Preserve interruption across the exporter's ordinary read
                    # error conversion; its owned temporary file still cleans up.
                    raise KeyboardInterrupt
                if not args.recovered:
                    return reply
                if (reply.get('schema') != 'gg.flow-read-recovery.v1' or reply.get('read_only') is not True
                        or reply.get('execution_authority') != 'NONE' or reply.get('control_recovered') is not False
                        or reply.get('view') != 'events'):
                    return _error('FLOW_LOG_EXPORT_READ_CONTEXT_INVALID')
                return reply.get('data')
            result = export_history(args.run_id, args.destination, fetch_history,
                job_id=args.job_id, after=args.after, timeout_s=args.timeout,
                max_bytes=args.max_bytes)
        elif args.action == 'fork':
            preview = command('fork_checkpoint', {'run_id':args.run_id}, timeout_s=args.timeout)
            if preview.get('status') == 'ERROR':
                result = preview
            else:
                result = command('fork', {'run_id':args.run_id, 'checkpoint':preview['checkpoint'],
                    'request_id':args.request_id or uuid.uuid4().hex}, timeout_s=args.timeout)
        elif args.action == 'wait':
            result = wait(args.run_id, timeout_s=args.timeout)
        else:
            payload = {'run_id': args.run_id}
            if args.action=='outcomes' and args.record:
                payload.update(record=args.record,record_id=args.record_id,offset=args.offset)
                if args.record_revision:payload['record_revision']=args.record_revision
            if args.action in ('pause','cancel'):
                if args.observation_output and not args.decision:raise FlowOperatorError('FLOW_DECISION_FILE_REQUIRED')
                if args.decision:payload['decision_file']=str(Path(args.decision).absolute())
            if args.action == 'recover':
                payload.update(view=args.view, after=args.after, limit=args.limit)
                if args.job_id: payload['job_id'] = args.job_id
                if args.through is not None: payload['through'] = args.through
                if args.view == 'dependencies': payload['blocking'] = args.blocking
            if args.action == 'jobs':
                payload.update(after=args.after, limit=args.limit, state=args.state)
            if args.action in ('detail', 'dependencies'):
                payload['job_id'] = args.job_id
            if args.action == 'dependencies':
                payload.update(after=args.after, limit=args.limit, blocking=args.blocking)
            if args.action == 'events':
                payload.update(after=args.after, limit=args.limit)
                if args.job_id:
                    payload['job_id'] = args.job_id
                if args.through is not None:
                    payload['through'] = args.through
            result = command(args.action, payload, timeout_s=args.timeout)
            if args.action in ('pause','cancel') and args.observation_output and result.get('status')!='ERROR':
                from backend.flow_decisions import publish
                delivery=result.get('decision_delivery')
                if not isinstance(delivery,dict):raise FlowOperatorError('FLOW_DECISION_RESULT_INVALID')
                decision_id=delivery['decision_record']['document']['decision_id']
                observation=command('decision_observe',{'run_id':args.run_id,'decision_id':decision_id},timeout_s=args.timeout)
                try:
                    if observation.get('status')=='ERROR':raise ValueError('FLOW_DECISION_OBSERVATION_UNAVAILABLE')
                    artifact=publish(args.observation_output,observation)
                    result=dict(schema='gg.flow-control-decision-apply.v1',status='OBSERVATION_SAVED',
                        decision_delivery=delivery,observation_file=artifact,
                        steps=dict(control=delivery['status'],observation='SAVED'),automatic_replay=False)
                except (OSError,ValueError,TypeError):
                    result=dict(schema='gg.flow-control-decision-apply.v1',status='PARTIAL',
                        decision_delivery=delivery,steps=dict(control=delivery['status'],observation='FAILED_OR_UNCONFIRMED'),
                        next_action='OBSERVE_DECISION_WITHOUT_REAPPLYING_CONTROL',automatic_replay=False)
    except (KeyboardInterrupt, EOFError):
        result = _interrupted(interrupted_run_id)
    except (OSError, ValueError, TypeError) as exc:
        result = _error(str(exc) if isinstance(exc, FlowOperatorError) else 'FLOW_ARGUMENTS_INVALID')
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n')
    if result.get('reason') == 'FLOW_CLIENT_INTERRUPTED':
        return 130
    return 2 if result.get('status') in ('ERROR','PARTIAL') else 0


if __name__ == '__main__':
    raise SystemExit(main())
