"""Control an explicitly started, persistent loopback DAGoblin test network.

Reading status creates no profiles/processes. One hidden helper owns the four
protected runtimes; Desktop and CLI exchange only public observations/actions.
"""
from __future__ import annotations
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid

from backend.application_paths import STATE_ROOT
from backend.platform_files import NOFOLLOW, is_link, secure_open, set_private_mode, atomic_replace
from backend.platform_support import file_locks, host_environment
from backend.platform_process import background_options
from backend.gg_local_testnet_limits import (
    DEFAULT_STORAGE_BYTES as DEFAULT_BYTES,
    MAX_STORAGE_BYTES as MAX_BYTES,
)

SCHEMA = 'gg.local-testnet.v1'
ROOT = STATE_ROOT / 'dagoblin-local-testnet'
MAX_SECONDS = 900
COMMANDS = {'PREPARE','START','PROBE','LIVE','NEW_LIVE','RECOVER_LIVE','STOP','STOP_NODE','RESUME_NODE',
            'CLIENT_RELAY_START','CLIENT_TRANSFER','CLIENT_PAYMENT','CLIENT_PAYMENT_RESOLVE','CLIENT_MINE_START','CLIENT_RECIPIENT_CHECK','CLIENT_HOST','CLIENT_WORK_RENEW','RECOVERY_CANCEL','RECOVERY_REGISTER'}
FORBIDDEN = {'private_key','secret_key','seed','mnemonic','password','protected_key','protected_keys','ciphertext'}
HOST_MAX_BYTES = 16 * 1024
HOST_RESULT_MAX_BYTES = 256 * 1024
HOST_COMMANDS = {
    'protocol.node_resources': {'budget','automatic','ram_mib','expected_epoch','expected_revision'},
    'protocol.host_clients': set(),
    'protocol.host_invite_export': {'host','port','bootstrap_path'},
    'protocol.host_pair_review': {'client_card_path','host','port','bootstrap_path'},
    'protocol.host_remove_review': {'client_id'},
    'protocol.host_pair_confirm': {'review_id'},
    'protocol.host_pair_cancel': {'review_id'},
}
HOST_SOURCE_FIELDS = {'root','generation','owner_instance','genesis_hash','topology_hash','index',
    'owner_profile','owner_key','native_profile','node_key','source_epoch'}


def _root(value=None, create=False):
    path = Path(ROOT if value is None else value)
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\','//')):
        raise ValueError('GG_LOCAL_TESTNET_ROOT')
    if any(is_link(p) for p in (path, *path.parents)):
        raise ValueError('GG_LOCAL_TESTNET_ROOT_LINK')
    if create:
        existed = path.exists()
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        marker = path / 'workspace.json'
        if existed and not marker.is_file() and any(path.iterdir()):
            raise ValueError('GG_LOCAL_TESTNET_UNKNOWN_WORKSPACE')
        set_private_mode(path, 0o700)
        if not marker.exists():
            atomic_json(marker, {'schema':'gg.local-testnet.workspace.v1','environment':'TESTNET','host':'127.0.0.1'})
        if read_json(marker).get('schema') != 'gg.local-testnet.workspace.v1':
            raise ValueError('GG_LOCAL_TESTNET_UNKNOWN_WORKSPACE')
    return path


def read_json(path, maximum=256*1024):
    path = Path(path)
    if is_link(path) or not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > maximum:
        raise ValueError('GG_LOCAL_TESTNET_PUBLIC_FILE')
    with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('GG_LOCAL_TESTNET_PUBLIC_FILE')
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError('GG_LOCAL_TESTNET_PUBLIC_FILE')
    return value


def public(value):
    if isinstance(value, dict):
        if FORBIDDEN.intersection(value):
            raise ValueError('GG_LOCAL_TESTNET_PRIVATE_OUTPUT')
        return {k: public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [public(v) for v in value]
    return value


def atomic_json(path, value):
    path = Path(path)
    if is_link(path) or path.exists() and path.stat().st_nlink != 1:
        raise ValueError('GG_LOCAL_TESTNET_OUTPUT_LINK')
    raw = (json.dumps(public(value), ensure_ascii=False, allow_nan=False, separators=(',', ':'))+'\n').encode('utf-8')
    if len(raw) > 256*1024:
        raise ValueError('GG_LOCAL_TESTNET_OUTPUT_LIMIT')
    temp = path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    fd = secure_open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def connect(path):
    target = Path(path) / 'control.sqlite'
    for name in ('control.sqlite','control.sqlite-wal','control.sqlite-shm'):
        item = Path(path)/name
        if is_link(item) or item.exists() and item.stat().st_nlink != 1:
            raise ValueError('GG_LOCAL_TESTNET_CONTROL_LINK')
    db = sqlite3.connect(str(target), timeout=3, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript("""PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS commands(id TEXT PRIMARY KEY, action TEXT NOT NULL,
        payload TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, result TEXT NOT NULL DEFAULT '{}');
      CREATE INDEX IF NOT EXISTS local_commands ON commands(state,created);
      CREATE TABLE IF NOT EXISTS payment_admissions(request_name TEXT PRIMARY KEY,
        command_id TEXT NOT NULL UNIQUE, payload_hash TEXT NOT NULL);""")
    set_private_mode(target, 0o600)
    return db


@contextmanager
def control_lock(root):
    target = Path(root)/'control.lock'
    if is_link(target) or target.exists() and target.stat().st_nlink != 1:
        raise ValueError('GG_LOCAL_TESTNET_CONTROL_LINK')
    stream = os.fdopen(secure_open(target, os.O_CREAT | os.O_RDWR | NOFOLLOW, 0o600), 'r+b')
    try:
        file_locks.flock(stream, file_locks.LOCK_EX)
        yield
    finally:
        file_locks.flock(stream, file_locks.LOCK_UN)
        stream.close()


def live_owner(root):
    import psutil
    try:
        owner = read_json(Path(root)/'owner.json', 8192)
        process = psutil.Process(owner['pid'])
        if abs(process.create_time()-owner['created']) > .001:
            return None
        args = process.cmdline()
        helper = str(Path(__file__).with_name('gg_local_testnet_process.py').resolve())
        if (helper not in args or '--instance' not in args or
            args[args.index('--instance')+1] != owner['instance'] or '--root' not in args or
            Path(args[args.index('--root')+1]).resolve() != Path(root).resolve()):
            return None
        return owner
    except (OSError, ValueError, KeyError, IndexError, psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def status(root=None):
    path = _root(root)
    empty = dict(schema=SCHEMA, state='NOT_PREPARED', network='DAGoblin', environment='TESTNET',
                 host='127.0.0.1', validator_count=4, nodes=[], live=False, last_error='',
                 existing_topology=(path/'topology.json').is_file())
    if not path.exists():
        return empty
    try:
        value = public(read_json(path/'status.json'))
    except (OSError, ValueError):
        if (path/'topology.json').is_file():
            empty['state'] = 'PREPARED'
        return empty
    alive = live_owner(path) is not None
    value['existing_topology']=(path/'topology.json').is_file()
    value['helper_alive'] = alive
    value['live'] = alive and value.get('state') in ('RUNNING','DEGRADED')
    if not alive:
        if value.get('state') in ('RUNNING','DEGRADED','WAITING_FOR_QUORUM','STARTING','PREPARING','STOPPING','STOP_PENDING'):
            value.update(state='STOPPED', last_error='GG_LOCAL_TESTNET_HELPER_STOPPED')
        value.update(live=False, online=0, certified=0, certified_height=None, remaining_seconds=0)
        for node in value.get('nodes', []):
            if node.get('certificate_height') is not None:
                node['historical_certificate_height'] = node['certificate_height']
            node.update(state='STOPPED', ready=False, connected=False,
                        consensus_signing=False, certificate_height=None)
        if isinstance(value.get('probe'), dict):
            value['probe']['current_revalidated'] = False
        if isinstance(value.get('live_workload'), dict):
            workload = value['live_workload']
            workload['current_revalidated'] = False
            if workload.get('state') == 'RUNNING':
                workload.update(state='INCOMPLETE', phase='INTERRUPTED',
                                error='GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
    elif alive and time.time() - value.get('observed_at', 0) > 8:
        value.update(live=False, stale=True, online=0, certified=0, certified_height=None)
        for node in value.get('nodes', []):
            if node.get('certificate_height') is not None:
                node['historical_certificate_height'] = node['certificate_height']
            node.update(state='UNOBSERVED', ready=False, connected=False,
                        consensus_signing=False, certificate_height=None)
        for name in ('probe','live_workload'):
            if isinstance(value.get(name), dict):
                value[name]['current_revalidated'] = False
    managed = value.get('managed_host')
    if managed is not None and not isinstance(managed, dict):
        value.pop('managed_host', None)
    if isinstance(managed, dict):
        source = managed.get('source')
        try:
            owner = live_owner(path)
            _host_parameters(managed.get('index'), 'protocol.host_clients', {}, source)
            if (owner is None or source['root'] != str(path) or source['owner_instance'] != owner['instance']
                    or source['generation'] != generation(path)
                    or not 0 <= time.time() - value.get('observed_at', 0) <= 5):
                raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
        except (OSError, ValueError, KeyError, TypeError):
            value.pop('managed_host', None)
    return value


def _spawn(root, seconds, max_bytes):
    from backend import gg_consensus
    from backend.gg_native_resources import read_work_defaults
    from backend.local_node_observation import observation_root
    helper = Path(__file__).with_name('gg_local_testnet_process.py').resolve()
    instance = uuid.uuid4().hex
    argv = [sys.executable,'-X','utf8','-B',str(helper),'--root',str(root),'--tools',str(gg_consensus.TOOLS),
            '--observations',str(observation_root()),'--instance',instance,'--seconds',str(seconds),'--max-bytes',str(max_bytes)]
    argv.extend(('--work-defaults',json.dumps(read_work_defaults(),separators=(',',':'),allow_nan=False)))
    env = host_environment({'PATH':os.environ.get('PATH',''),'PYTHONDONTWRITEBYTECODE':'1'})
    # Match multiprocessing's Windows venv launch: bypass the redirector so
    # Popen.pid is the signer helper, while getpath preserves the same venv.
    base_python = getattr(sys, '_base_executable', sys.executable)
    if os.name == 'nt' and os.path.normcase(sys.executable) != os.path.normcase(base_python):
        argv[0] = base_python
        env['__PYVENV_LAUNCHER__'] = sys.executable
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=env, cwd=Path(__file__).resolve().parents[1], shell=False, **background_options())
    import psutil
    try:
        created = psutil.Process(proc.pid).create_time()
        atomic_json(root/'owner.json', dict(pid=proc.pid, created=created, instance=instance))
    except BaseException:
        proc.terminate()
        raise
    return proc


def generation(root=None):
    path = _root(root)
    try:
        value = read_json(path/'control-generation.json', 8192)
        if value.get('schema') != 'gg.local-testnet.generation.v1' or type(value.get('generation')) is not int:
            raise ValueError('GG_LOCAL_TESTNET_GENERATION')
        return value['generation']
    except FileNotFoundError:
        return 0
    except ValueError:
        if not (path/'control-generation.json').exists():
            return 0
        raise


def _live_parameters(count, interval_seconds):
    if (type(count) is not int or not 1 <= count <= 100 or
            type(interval_seconds) is not int or not 1 <= interval_seconds <= 30 or
            (count - 1) * interval_seconds > 840):
        raise ValueError('GG_LOCAL_TESTNET_LIVE_LIMITS')
    return dict(count=count, interval_seconds=interval_seconds)


def _recovery_parameters(root=None):
    path=_root(root)/'live-workload.json'
    value=read_json(path)
    if value.get('state')!='INCOMPLETE' or not isinstance(value.get('inflight'),dict):
        raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
    _live_parameters(value.get('requested'),value.get('interval_seconds'))
    with os.fdopen(secure_open(path,os.O_RDONLY|NOFOLLOW),'rb') as stream:
        raw=stream.read(256*1024+1)
    if len(raw)>256*1024 or json.loads(raw)!=value:
        raise ValueError('GG_LOCAL_TESTNET_LIVE_RECOVERY_TARGET_CHANGED')
    return dict(journal_sha256=hashlib.sha256(raw).hexdigest())


def _new_live_parameters(root, count, interval_seconds, journal_sha256=None):
    parameters = _live_parameters(count, interval_seconds)
    if journal_sha256 is None:
        path = _root(root)/'live-workload.json'
        value = read_json(path)
        if (value.get('schema') != 'gg.local-testnet.live-workload.v1'
                or value.get('state') != 'COMPLETE' or value.get('inflight')
                or type(value.get('completed')) is not int
                or not 1 <= value['completed'] <= 100
                or value['completed'] != value.get('requested')
                or not isinstance(value.get('receipts'), list)
                or len(value['receipts']) != value['completed']):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb') as stream:
            raw = stream.read(256*1024+1)
        if len(raw) > 256*1024 or json.loads(raw) != value:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_RECOVERY_TARGET_CHANGED')
        journal_sha256 = hashlib.sha256(raw).hexdigest()
    if (type(journal_sha256) is not str or len(journal_sha256) != 64
            or any(char not in '0123456789abcdef' for char in journal_sha256)):
        raise ValueError('GG_LOCAL_TESTNET_LIVE_RECOVERY_TARGET_CHANGED')
    return dict(parameters, journal_sha256=journal_sha256)


def _client_parameters(action,index,*,peer_key=None,port=None,recipient=None,amount_atomic=None,
                       request_name=None,timeout_seconds=45,duration_seconds=90,producer_slot=0,
                       accept_operations=False,accept_accounts=True):
    import re
    if type(index) is not int or not 0<=index<4:
        raise ValueError('GG_LOCAL_TESTNET_NODE_INDEX')
    if type(producer_slot) is not int or producer_slot not in (0,1):
        raise ValueError('GG_LOCAL_TESTNET_CLIENT_PRODUCER_SLOT')
    if action=='CLIENT_RELAY_START':
        if (type(peer_key) is not str or re.fullmatch('[0-9a-f]{64}',peer_key) is None
                or type(port) is not int or not 1024<=port<=65535
                or type(accept_operations) is not bool or type(accept_accounts) is not bool):
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_RELAY_ARGUMENTS')
        return dict(index=index,peer_key=peer_key,port=port,accept_operations=accept_operations,
                    accept_accounts=accept_accounts,producer_slot=producer_slot)
    if action=='CLIENT_MINE_START':
        if type(duration_seconds) is not int or not 1<=duration_seconds<=120:
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_WORK_DURATION')
        return dict(index=index,duration_seconds=duration_seconds,producer_slot=producer_slot)
    from backend.gg_account_address import parse_address
    address=parse_address(recipient)
    if action=='CLIENT_RECIPIENT_CHECK':
        from backend.gg_account_address import format_address
        return dict(index=index,recipient=format_address(address))
    if (type(amount_atomic) is not str or re.fullmatch('[1-9][0-9]{0,6}',amount_atomic) is None
            or int(amount_atomic)>1_000_000 or type(request_name) is not str
            or re.fullmatch('[a-z][a-z0-9-]{0,47}',request_name) is None
            or type(timeout_seconds) is not int or not 1<=timeout_seconds<=45):
        raise ValueError('GG_LOCAL_TESTNET_CLIENT_TRANSFER_ARGUMENTS')
    from backend.gg_account_address import format_address
    return dict(index=index,recipient=format_address(address),amount_atomic=amount_atomic,
                request_name=request_name,timeout_seconds=timeout_seconds,producer_slot=producer_slot)


def _account_recovery_parameters(action,index,*,journal_sha256=None,request_name=None,
        cancel_request_name=None,producer_slot=1,max_fee_atomic='1000000',timeout_seconds=45):
    import re
    valid_name=lambda value:type(value) is str and re.fullmatch('[a-z][a-z0-9-]{0,47}',value) is not None
    if (type(index) is not int or index!=2 or not valid_name(request_name)
            or type(timeout_seconds) is not int or not 1<=timeout_seconds<=45
            or type(max_fee_atomic) is not str or re.fullmatch('[1-9][0-9]{0,6}',max_fee_atomic) is None
            or int(max_fee_atomic)>1_000_000):
        raise ValueError('GG_LOCAL_TESTNET_ACCOUNT_RECOVERY_ARGUMENTS')
    payload=dict(index=index,request_name=request_name,max_fee_atomic=max_fee_atomic,timeout_seconds=timeout_seconds)
    if action=='RECOVERY_CANCEL':
        if type(journal_sha256) is not str or re.fullmatch('[0-9a-f]{64}',journal_sha256) is None:
            raise ValueError('GG_LOCAL_TESTNET_ACCOUNT_RECOVERY_TARGET')
        payload['journal_sha256']=journal_sha256
    else:
        if not valid_name(cancel_request_name) or type(producer_slot) is not int or producer_slot!=1:
            raise ValueError('GG_LOCAL_TESTNET_ACCOUNT_RECOVERY_TARGET')
        payload.update(cancel_request_name=cancel_request_name,producer_slot=producer_slot)
    return payload


def _work_renew_parameters(index,mode,producer_slot,expected_core,*,review_id=None,attempts=None):
    """Closed, empty-core-only bridge; never accepts a protocol command name."""
    import re
    if (type(index) is not int or not 0<=index<4 or type(producer_slot) is not int or producer_slot not in (0,1)
            or type(mode) is not str or mode not in ('review','confirm','cancel')
            or type(expected_core) is not str or re.fullmatch('[0-9a-f]{64}',expected_core) is None):
        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_ARGUMENTS')
    value=dict(index=index,mode=mode,producer_slot=producer_slot,expected_core=expected_core)
    if mode=='review':
        if review_id is not None or attempts is not None:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_ARGUMENTS')
    else:
        if type(review_id) is not str or re.fullmatch('[0-9a-f]{32}',review_id) is None:
            raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_REVIEW')
        value['review_id']=review_id
        if mode=='confirm':
            if type(attempts) is not int or not 1<=attempts<=1<<20:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_ARGUMENTS')
            value['attempts']=attempts
        elif attempts is not None:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_ARGUMENTS')
    return value


def _work_renew_payload(value):
    import re
    if type(value) is not dict:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_ARGUMENTS')
    base=_work_renew_parameters(value.get('index'),value.get('mode'),value.get('producer_slot'),value.get('expected_core'),
        review_id=value.get('review_id'),attempts=value.get('attempts'))
    if (set(value)!=set(base)|{'generation','owner_instance'} or type(value['generation']) is not int or value['generation']<0
            or type(value['owner_instance']) is not str or re.fullmatch('[0-9a-f]{32}',value['owner_instance']) is None):
        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_SOURCE_CHANGED')
    return dict(base,generation=value['generation'],owner_instance=value['owner_instance'])


def _host_parameters(index, host_command, args, source):
    """Public observation is an exact request target, never worker authority."""
    import re
    if (type(index) is not int or not 0 <= index < 4 or type(host_command) is not str
            or host_command not in HOST_COMMANDS or type(args) is not dict
            or set(args) - HOST_COMMANDS[host_command]
            or type(source) is not dict or set(source) != HOST_SOURCE_FIELDS
            or source.get('index') != index or type(source.get('index')) is not int
            or type(source.get('generation')) is not int or source['generation'] < 0):
        raise ValueError('GG_LOCAL_TESTNET_HOST_ARGUMENTS')
    for field in ('genesis_hash','topology_hash','owner_key','node_key'):
        if type(source[field]) is not str or re.fullmatch('[0-9a-f]{64}', source[field]) is None:
            raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    for field in ('owner_instance','source_epoch'):
        if type(source[field]) is not str or re.fullmatch('[0-9a-f]{32}', source[field]) is None:
            raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    for field in ('owner_profile','native_profile'):
        if type(source[field]) is not str or re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}', source[field]) is None:
            raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    if type(source['root']) is not str or len(source['root']) > 4096 or str(_root(source['root'])) != source['root']:
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    payload = dict(index=index, host_command=host_command, args=args, source=source)
    try:
        raw = json.dumps(public(payload), ensure_ascii=True, sort_keys=True, allow_nan=False).encode('ascii')
    except (TypeError, ValueError):
        raise ValueError('GG_LOCAL_TESTNET_HOST_ARGUMENTS') from None
    if len(raw) > HOST_MAX_BYTES:
        raise ValueError('GG_LOCAL_TESTNET_HOST_ARGUMENTS')
    return json.loads(raw)


def _current_host_source(path, source):
    value = status(path)
    managed = value.get('managed_host')
    managed = managed if isinstance(managed,dict) else {}
    if (managed.get('managed_local_testnet') is not True or managed.get('source') != source
            or managed.get('index') != source['index']):
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    return value


def command(action, root=None, *, seconds=900, max_bytes=DEFAULT_BYTES, index=None,
            count=60, interval_seconds=5, expected_generation=None, journal_sha256=None,
            peer_key=None,port=None,recipient=None,amount_atomic=None,request_name=None,
            timeout_seconds=45,duration_seconds=90,producer_slot=0,
            cancel_request_name=None,max_fee_atomic='1000000',payment=None,resolution=None,
            accept_operations=False,accept_accounts=True,host_command=None,host_args=None,host_source=None,
            renew_mode=None,expected_core=None,review_id=None,attempts=None):
    if action not in COMMANDS:
        raise ValueError('GG_LOCAL_TESTNET_ACTION')
    if type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS or type(max_bytes) is not int or not 1024**2 <= max_bytes <= MAX_BYTES:
        raise ValueError('GG_LOCAL_TESTNET_BUDGET')
    if index is not None and (type(index) is not int or not 0 <= index < 4):
        raise ValueError('GG_LOCAL_TESTNET_NODE_INDEX')
    if action=='CLIENT_PAYMENT':
        _payment_shape(payment)
    payload = ({'payment':json.loads(json.dumps(payment,allow_nan=False))} if action == 'CLIENT_PAYMENT' else
               {'resolution':validate_payment_resolution_context(resolution)} if action == 'CLIENT_PAYMENT_RESOLVE' else
               _host_parameters(index,host_command,host_args,host_source) if action == 'CLIENT_HOST' else
               _work_renew_parameters(index,renew_mode,producer_slot,expected_core,review_id=review_id,attempts=attempts) if action=='CLIENT_WORK_RENEW' else
               _live_parameters(count, interval_seconds) if action == 'LIVE' else
               _new_live_parameters(root,count,interval_seconds,journal_sha256) if action == 'NEW_LIVE' else
               _client_parameters(action,index,peer_key=peer_key,port=port,recipient=recipient,
                   amount_atomic=amount_atomic,request_name=request_name,timeout_seconds=timeout_seconds,
                   duration_seconds=duration_seconds,producer_slot=producer_slot,
                   accept_operations=accept_operations,accept_accounts=accept_accounts) if action.startswith('CLIENT_') else
               _account_recovery_parameters(action,index,journal_sha256=journal_sha256,request_name=request_name,
                   cancel_request_name=cancel_request_name,producer_slot=producer_slot,
                   max_fee_atomic=max_fee_atomic,timeout_seconds=timeout_seconds) if action.startswith('RECOVERY_') else
               _recovery_parameters(root) if action=='RECOVER_LIVE' else {'index':index})
    if action in ('LIVE','NEW_LIVE') and index is not None:
        raise ValueError('GG_LOCAL_TESTNET_LIVE_LIMITS')
    captured = generation(root) if expected_generation is None else expected_generation
    if action == 'CLIENT_HOST' and (type(captured) is not int or captured != payload['source']['generation']):
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    path = _root(root, create=action in ('PREPARE','START','STOP'))
    if action == 'CLIENT_HOST' and str(path) != payload['source']['root']:
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    if action=='CLIENT_PAYMENT' and (str(path)!=payment['root'] or path!=_root()):
        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_ADMISSION_ROOT')
    if not path.exists():
        return status(path)
    with control_lock(path):
        current = generation(path)
        if action == 'STOP':
            atomic_json(path/'control-generation.json', {'schema':'gg.local-testnet.generation.v1','generation':current+1})
        elif current != captured:
            return dict(status(path), cancelled=True, requested=action)
        alive = live_owner(path)
        if action == 'CLIENT_HOST':
            _current_host_source(path, payload['source'])
        if not alive and action not in ('PREPARE','START'):
            return status(path)
        if not alive and action == 'START':
            check_start_storage(max_bytes, path)
        if action=='CLIENT_WORK_RENEW':
            owner=read_json(path/'owner.json',8192)
            payload=_work_renew_payload(dict(payload,generation=current,owner_instance=owner.get('instance')))
        db = connect(path)
        try:
            db.execute('BEGIN IMMEDIATE')
            if not alive:
                db.execute("UPDATE commands SET state='DONE',result=? WHERE state IN ('PENDING','RUNNING')",
                           (json.dumps({'error':'GG_LOCAL_TESTNET_INTERRUPTED'}),))
            payment_hash=None
            if action=='CLIENT_PAYMENT':
                from backend.gg_node_store import pack
                payment_hash=hashlib.sha256(pack(payload)).hexdigest()
                admitted=db.execute('SELECT payload_hash FROM payment_admissions WHERE request_name=?',
                    (payment['request_name'],)).fetchone()
                if admitted is not None:
                    if admitted['payload_hash']!=payment_hash:
                        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_ADMISSION_CHANGED')
                    db.execute('COMMIT')
                    return dict(status(path),payment_admission='ALREADY_ADMITTED',requested=action)
                # Pre-migration DONE rows also consumed this request identity.
                # Indexed new admissions are excluded from this legacy scan.
                legacy=db.execute("SELECT id,payload FROM commands WHERE action='CLIENT_PAYMENT' AND NOT EXISTS "
                    '(SELECT 1 FROM payment_admissions WHERE command_id=commands.id)')
                for old in legacy:
                    previous_payload=json.loads(old['payload'])
                    if (previous_payload.get('payment') or {}).get('request_name')==payment['request_name']:
                        if previous_payload!=payload:
                            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_ADMISSION_CHANGED')
                        db.execute('INSERT INTO payment_admissions VALUES(?,?,?)',
                            (payment['request_name'],old['id'],payment_hash))
                        db.execute('COMMIT')
                        return dict(status(path),payment_admission='ALREADY_ADMITTED',requested=action)
                record=_payment_ui_record()
                if (record['active']!=payment or record['dispatched'] is not False
                        or payment['request_name'] in record['closed']):
                    raise ValueError('GG_LOCAL_TESTNET_PAYMENT_EXISTING_READ_ONLY')
            pending = db.execute("SELECT id,payload FROM commands WHERE state IN ('PENDING','RUNNING') AND action=? LIMIT 1", (action,)).fetchone()
            previous = json.loads(pending['payload']) if pending else None
            if action=='CLIENT_TRANSFER' and isinstance(previous,dict):
                previous=dict(previous);previous.setdefault('producer_slot',0)
            if action=='CLIENT_RELAY_START' and isinstance(previous,dict):
                previous=dict(previous);previous.setdefault('accept_accounts',True)
            if pending and previous != payload:
                db.execute('COMMIT')
                return dict(status(path), pending=True, requested=action, busy=True,
                    **({'payment_admission':'BUSY_NOT_QUEUED'} if action=='CLIENT_PAYMENT' else {}))
            if not pending:
                if action != 'STOP' and db.execute("SELECT 1 FROM commands WHERE state IN ('PENDING','RUNNING') LIMIT 1").fetchone():
                    db.execute('COMMIT')
                    return dict(status(path), pending=True, requested=action, busy=True,
                        **({'payment_admission':'BUSY_NOT_QUEUED'} if action=='CLIENT_PAYMENT' else {}))
                identifier=uuid.uuid4().hex
                if action=='CLIENT_PAYMENT':
                    validate_payment_context(payment)
                    record=_payment_ui_record()
                    if (record['active']!=payment or record['dispatched'] is not False
                            or payment['request_name'] in record['closed']):
                        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_EXISTING_READ_ONLY')
                    # Write before queue admission. A crash/commit failure
                    # leaves a consumed marker, never permission to retry.
                    record['dispatched']=True
                    atomic_json(path/'payment-ui.json',record)
                    db.execute('INSERT INTO payment_admissions VALUES(?,?,?)',
                        (payment['request_name'],identifier,payment_hash))
                db.execute('INSERT INTO commands(id,action,payload,state,created) VALUES(?,?,?,?,?)',
                           (identifier, action, json.dumps(payload), 'PENDING', time.time()))
            elif action in ('CLIENT_HOST','CLIENT_WORK_RENEW'):
                identifier = pending['id']
            db.execute('COMMIT')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK')
            raise
        finally:
            db.close()
        if not alive:
            _spawn(path, seconds, max_bytes)
    value = status(path)
    value.update(pending=True, requested=action)
    if action in ('CLIENT_HOST','CLIENT_WORK_RENEW'):
        value['command_id'] = identifier
    if action=='CLIENT_PAYMENT':
        value['payment_admission']='ADMITTED'
    if value['state'] in ('NOT_PREPARED','STOPPED') and action in ('PREPARE','START'):
        value['state'] = 'PREPARING' if action == 'PREPARE' else 'STARTING'
    return value


def prepare(root=None, expected_generation=None): return command('PREPARE', root, expected_generation=expected_generation)
def start(root=None, seconds=900, max_bytes=DEFAULT_BYTES, expected_generation=None): return command('START', root, seconds=seconds, max_bytes=max_bytes, expected_generation=expected_generation)
def stop(root=None): return command('STOP', root)
def probe(root=None, expected_generation=None): return command('PROBE', root, expected_generation=expected_generation)
def live(root=None, count=60, interval_seconds=5, expected_generation=None):
    return command('LIVE', root, count=count, interval_seconds=interval_seconds, expected_generation=expected_generation)


def new_live(root=None, count=20, interval_seconds=5, expected_generation=None, journal_sha256=None):
    """Explicit next test; retries may reuse their exact captured predecessor."""
    return command('NEW_LIVE',root,count=count,interval_seconds=interval_seconds,
                   expected_generation=expected_generation,journal_sha256=journal_sha256)


def client_relay_start(index,peer_key,port,*,root=None,expected_generation=None,accept_operations=False,
                       accept_accounts=True,producer_slot=0):
    return command('CLIENT_RELAY_START',root,index=index,peer_key=peer_key,port=port,
                   expected_generation=expected_generation,accept_operations=accept_operations,
                   accept_accounts=accept_accounts,producer_slot=producer_slot)


def client_host(index, command_name, args, source, *, root=None, expected_generation=None):
    return command('CLIENT_HOST',root,index=index,host_command=command_name,host_args=args,host_source=source,
        expected_generation=source.get('generation') if expected_generation is None and type(source) is dict else expected_generation)


def client_work_renew(index,mode,producer_slot,expected_core,*,review_id=None,attempts=None,root=None,expected_generation=None):
    return command('CLIENT_WORK_RENEW',root,index=index,renew_mode=mode,producer_slot=producer_slot,
        expected_core=expected_core,review_id=review_id,attempts=attempts,expected_generation=expected_generation)


def work_renew_result(command_id,*,root=None,expected_generation=None):
    """Read one exact queued renewal result; never dispatch or retry it."""
    path=_root(root);captured=generation(path) if expected_generation is None else expected_generation
    state,payload,result=_read_command_result(command_id,'CLIENT_WORK_RENEW',path)
    target=_work_renew_payload(payload);owner=read_json(path/'owner.json',8192)
    if (type(captured) is not int or captured!=generation(path) or target['generation']!=captured
            or owner.get('instance')!=target['owner_instance']):
        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_SOURCE_CHANGED')
    return dict(command_id=command_id,state='ERROR' if state=='DONE' and result.get('error') else state,
        result=result,target=target)


def _read_command_result(command_id,action,path):
    import re,stat
    from contextlib import closing
    if (action not in ('CLIENT_HOST','CLIENT_WORK_RENEW') or type(command_id) is not str
            or re.fullmatch('[0-9a-f]{32}',command_id) is None):
        raise ValueError('GG_LOCAL_TESTNET_HOST_COMMAND_REQUIRED')
    target=path/'control.sqlite'
    for name in ('control.sqlite','control.sqlite-wal','control.sqlite-shm'):
        item=path/name
        if is_link(item) or item.exists() and item.stat().st_nlink!=1:raise ValueError('GG_LOCAL_TESTNET_CONTROL_LINK')
    fd=secure_open(target,os.O_RDONLY|NOFOLLOW)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=MAX_BYTES:
            raise ValueError('GG_LOCAL_TESTNET_CONTROL_LINK')
        with closing(sqlite3.connect(target.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA query_only=ON')
            size=db.execute('SELECT length(payload),length(result) FROM commands WHERE id=? AND action=?',(command_id,action)).fetchone()
            if (size is None or type(size[0]) is not int or not 0<=size[0]<=HOST_MAX_BYTES
                    or type(size[1]) is not int or not 0<=size[1]<=HOST_RESULT_MAX_BYTES):
                raise ValueError('GG_LOCAL_TESTNET_HOST_COMMAND_REQUIRED')
            row=db.execute('SELECT state,payload,result FROM commands WHERE id=? AND action=?',(command_id,action)).fetchone()
        current=target.stat()
        if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):raise ValueError('GG_LOCAL_TESTNET_CONTROL_LINK')
    finally:os.close(fd)
    payload=json.loads(row[1]);result=public(json.loads(row[2]))
    if type(result) is not dict or row[0] not in ('PENDING','RUNNING','DONE'):raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    return row[0],payload,result


def host_result(command_id, source, *, root=None):
    """Read exactly one queued host outcome; never submit or replay anything."""
    import re
    if type(command_id) is not str or re.fullmatch('[0-9a-f]{32}', command_id) is None:
        raise ValueError('GG_LOCAL_TESTNET_HOST_COMMAND_REQUIRED')
    _host_parameters(source.get('index') if type(source) is dict else None,'protocol.host_clients',{},source)
    path = _root(root)
    if str(path) != source['root']:
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    _current_host_source(path,source)
    state,payload,result=_read_command_result(command_id,'CLIENT_HOST',path)
    if (type(payload) is not dict or set(payload) != {'index','host_command','args','source'}
            or _host_parameters(payload['index'],payload['host_command'],payload['args'],payload['source']) != payload
            or payload['source'] != source):
        raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
    _current_host_source(path,source)
    return dict(command_id=command_id,state='ERROR' if state=='DONE' and result.get('error') else state,
        result=result,source=source)


def client_transfer(index,recipient,amount_atomic,request_name,*,root=None,
                    timeout_seconds=45,expected_generation=None,producer_slot=0):
    return command('CLIENT_TRANSFER',root,index=index,recipient=recipient,amount_atomic=amount_atomic,
                   request_name=request_name,timeout_seconds=timeout_seconds,expected_generation=expected_generation,
                   producer_slot=producer_slot)


def client_mine_start(index,*,duration_seconds=90,root=None,expected_generation=None,producer_slot=0):
    return command('CLIENT_MINE_START',root,index=index,duration_seconds=duration_seconds,
                   expected_generation=expected_generation,producer_slot=producer_slot)


def client_recipient_check(index,recipient,*,root=None,expected_generation=None):
    return command('CLIENT_RECIPIENT_CHECK',root,index=index,recipient=recipient,
                   expected_generation=expected_generation)


def recovery_cancel(journal_sha256,request_name,*,root=None,max_fee_atomic='1000000',timeout_seconds=45,expected_generation=None):
    return command('RECOVERY_CANCEL',root,index=2,journal_sha256=journal_sha256,request_name=request_name,
        max_fee_atomic=max_fee_atomic,timeout_seconds=timeout_seconds,expected_generation=expected_generation)


def recovery_register(cancel_request_name,request_name,*,root=None,producer_slot=1,
        max_fee_atomic='1000000',timeout_seconds=45,expected_generation=None):
    return command('RECOVERY_REGISTER',root,index=2,cancel_request_name=cancel_request_name,request_name=request_name,
        producer_slot=producer_slot,max_fee_atomic=max_fee_atomic,timeout_seconds=timeout_seconds,
        expected_generation=expected_generation)


def recover(root=None,expected_generation=None):
    return command('RECOVER_LIVE',root,expected_generation=expected_generation)


def start_options(options=None):
    """Normalize only explicitly selected, finite helper startup limits."""
    if options is None:
        options = {}
    if not isinstance(options, dict) or set(options) - {'seconds', 'max_bytes'}:
        raise ValueError('GG_LOCAL_TESTNET_BUDGET')
    seconds = options.get('seconds', MAX_SECONDS)
    max_bytes = options.get('max_bytes', DEFAULT_BYTES)
    if (type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS
            or type(max_bytes) is not int or not 1024**2 <= max_bytes <= MAX_BYTES):
        raise ValueError('GG_LOCAL_TESTNET_BUDGET')
    return dict(seconds=seconds, max_bytes=max_bytes)


def check_start_storage(max_bytes, root=None):
    """Check the proposed limit on disk before queuing or launching a helper."""
    from backend.gg_local_testnet_process import bytes_used

    path = _root(root)
    if path.exists():
        bytes_used(path, max_bytes)


def storage_review(root=None,*,expected_generation=None):
    from backend.gg_local_testnet_storage import review
    return review(_root(root),expected_generation=expected_generation)


def storage_apply(root=None,*,expected_generation=None,review_sha256=None):
    from backend.gg_local_testnet_storage import apply
    return apply(_root(root),expected_generation=expected_generation,review_sha256=review_sha256)


def storage_cancel(root=None,*,expected_generation=None):
    from backend.gg_local_testnet_storage import cancel
    return cancel(_root(root))


def approval_request(action, *, count=60, interval_seconds=5, payment=None, options=None):
    if options is not None and action != 'start':
        raise ValueError('GG_LOCAL_TESTNET_BUDGET')
    if action=='storage_apply':
        if payment is not None:raise ValueError('GG_LOCAL_TESTNET_PAYMENT_ARGUMENTS')
        from backend.gg_local_testnet_storage import approval
        return approval(_root())
    if action == 'client_payment_resolve':
        resolution = validate_payment_resolution_context(payment)
        revision = resolution_digest(resolution)
        original = resolution['payment']
        summary = (f"Kontrollera det befintliga DAGoblin TESTNET-kvittot för {original['amount_atomic']} atomära testenheter "
                   f"från {original['sender']} till {original['recipient']}. Högst 45 sekunder; "
                   "ingen ny signatur, gruvberäkning eller omsändning. Endast monetär läsning och uppdatering av kvittostatus.")
        return dict(summary=summary, context=dict(object_id='local.dagoblin.client_payment_resolve',sha256=revision,
            source_path='(local-dagoblin-testnet)',provenance='EXACT_LOCAL_TESTNET_OPERATION'))
    if action == 'client_payment':
        payment = validate_payment(payment)
        revision = hashlib.sha256(json.dumps(payment, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()
        summary = (f"Skicka en ny lokal DAGoblin TESTNET-betalning om {payment['amount_atomic']} atomära testenheter "
                   f"från {payment['sender']} till {payment['recipient']}. Ett nytt betalningsuppdrag, högst 45 sekunder; "
                   "endast testtillgångar. APPLIED kräver verifierat konsensuskvitto; inget automatiskt nytt försök.")
        return dict(summary=summary, context=dict(object_id='local.dagoblin.client_payment', sha256=revision,
            source_path='(local-dagoblin-testnet)', provenance='EXACT_LOCAL_TESTNET_OPERATION'))
    if payment is not None:
        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_ARGUMENTS')
    if action not in ('prepare','start','probe','live','new_live','recover'):
        raise ValueError('GG_LOCAL_TESTNET_ACTION')
    descriptor = dict(action=action, root=str(_root()), schema=SCHEMA, host='127.0.0.1',
                      validators=4, seconds=MAX_SECONDS, max_bytes=DEFAULT_BYTES)
    if action == 'start':
        descriptor.update(start_options(options))
    if action == 'live':
        descriptor.update(_live_parameters(count, interval_seconds), amount_atomic=1_000_000)
    if action == 'new_live':
        descriptor.update(_new_live_parameters(None,count,interval_seconds),amount_atomic=1_000_000)
    if action == 'recover':
        descriptor.update(_recovery_parameters(),amount_atomic=1_000_000)
    topology = _root()/'topology.json'
    if topology.is_file():
        if is_link(topology) or topology.stat().st_nlink != 1 or topology.stat().st_size > 128*1024:
            raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY')
        descriptor['topology_revision'] = hashlib.sha256(topology.read_bytes()).hexdigest()
    descriptor['generation'] = generation()
    revision = hashlib.sha256(json.dumps(descriptor, sort_keys=True).encode()).hexdigest()
    summary = ('Förbered vårt lokala DAGoblin TESTNET med fyra nya skyddade validatorprofiler och gemensam testgenesis.'
               if action == 'prepare' else
               'Starta vårt lokala DAGoblin TESTNET med fyra validatorer på 127.0.0.1, '
               f"nya skyddade testprofiler vid behov och högst {descriptor['seconds']} sekunders drift / "
               f"{descriptor['max_bytes'] / 1024**2:g} MiB tillstånd. Befintlig historik bevaras."
               if action == 'start' else
               'Prova en signerad lokal DAGoblin-testöverföring och verifiera konsensuskvittot. Endast testtillgångar.'
               if action == 'probe' else
               'Återuppta exakt den sparade ofullständiga DAGoblin-testkörningen: verifiera och färdigställ '
               'samma signerade original och samma block utan ersättningssignatur, sedan endast den ursprungliga '
               'körningens återstående godkända betalningar inom oförändrad lokal tids- och lagringsgräns.'
               if action == 'recover' else
               f'Starta ett nytt avgränsat prov efter den exakt identifierade avslutade körningen: '
               f'högst {count} nya lokala testbetalningar om 1 000 000 atomära testenheter med '
               f'{interval_seconds} sekunders mellanrum. Tidigare signerade original och kvitton bevaras; '
               'ingen ny testgenesis och ingen förlängning av nodernas tids- eller lagringsgräns.'
               if action == 'new_live' else
               f'Kör högst {count} signerade DAGoblin-testbetalningar om 1 000 000 atomära testenheter, '
               f'med minst {interval_seconds} sekunder mellan betalningar, inom samma lokala körnings tids- och lagringsgräns. '
               'Räkna endast native-verifierade APPLIED-kvitton; inget huvudnät eller automatisk återstart.')
    return dict(summary=summary, context=dict(object_id='local.dagoblin.'+action, sha256=revision,
                source_path='(local-dagoblin-testnet)', provenance='EXACT_LOCAL_TESTNET_OPERATION'))

# Public, finite native payment UI. These descriptors never grant approval.
PAYMENT_CAP_SCHEMA = 'gg.local-testnet.payment-capabilities.v1'
PAYMENT_SCHEMA = 'gg.local-testnet.payment-draft.v1'
PAYMENT_FIELDS = frozenset(('schema root genesis_hash topology_hash generation owner_instance '
    'index profile sender recipient amount_atomic nonce producer_slot request_name timeout_seconds source').split())


def _payment_error():
    raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')


def _payment_slot_eligible(runtime, key, cached):
    """Advisory only: read existing protected rows, never reconcile or resend."""
    # producer=False plans deliberately have no ProtocolProducer object yet.
    # The already-open owner is sufficient for a bounded read-only advisory.
    profile = getattr(runtime, 'owner', None)
    lock = getattr(profile, '_lock', None)
    if lock is None or not lock.acquire(blocking=False):
        return False
    try:
        selected = cached.get('certified_sequence')
        if (cached.get('identity_basis') != 'SIGNED_REGISTRATION_AND_SDK_CERTIFIED_RECORD'
                or type(selected) is not str or not selected.isdigit()):
            return False
        selected = int(selected)
        if profile._failed or profile._closed:
            return False
        if profile._schema_version == 3 and 'protocol_producer' not in profile._meta:
            return selected == 0
        from backend.gg_protocol_producer import _validate_broadcast
        state = profile._meta['protocol_producer']
        if profile._schema_version != 7 or state['anchor'] != runtime.node.anchor or state.get('fault'):
            return False
        active = list(profile._db.execute('SELECT identifier,producer FROM protocol_cores INDEXED BY protocol_active '
            'WHERE core IS NOT NULL ORDER BY sequence LIMIT 17'))
        if len(active) > 16:
            return False
        protected = _validate_broadcast(state,{identifier for identifier,_ in active})
        pending = {identifier:protected[identifier] for identifier,producer in active if producer == key}
        if not pending:
            return True
        if any(marker == 'LEGACY_UNKNOWN' for marker in pending.values()):
            return False
        rows = list(profile._db.execute('SELECT identifier,sequence FROM protocol_cores INDEXED BY protocol_active '
            'WHERE producer=? AND core IS NOT NULL ORDER BY sequence LIMIT 9', (key,)))
        if len(rows) > 8 or {row[0] for row in rows} != set(pending) or any(row[1] > selected for row in rows):
            return False
        head = profile._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND sequence=?',
                                   (key,selected)).fetchone()
        # B4 can be SDK-selected while its ATTEMPTED bytes remain retained.
        # Only the normal ClientSession preflight may perform its reconciliation.
        return selected > 0 and head == (cached.get('last_block'),)
    except (AttributeError, KeyError, TypeError, ValueError, sqlite3.Error):
        return False
    finally:
        lock.release()


def payment_capability_slice(engine):
    """At most four cached SDK account rows; no RPC, signing or new runtime."""
    from backend.gg_node_store import pack
    from backend.gg_financial_dag import account_address
    manifest = engine._manifest or {}
    rows = []
    current = engine._state in ('RUNNING', 'DEGRADED') and not engine._cancel.is_set()
    topology = hashlib.sha256(pack(manifest)).hexdigest()
    for index, runtime in enumerate(tuple(engine.runtimes)[:4]):
        if runtime is None:
            continue
        try:
            view = engine._views[index]
            profile = manifest['nodes'][index]['account']
            account = runtime.accounts[profile]
            sender = account.public_address()
            node = runtime.node
            if (node.anchor['genesis_hash'] != manifest['genesis_hash']
                    or account.anchor() != node.anchor or runtime.owner is None):
                continue
            proofs = [row for row in view.get('own_financial_accounts', [])
                      if row.get('profile') == profile and row.get('address') == sender]
            if len(proofs) != 1:
                continue
            proof = proofs[0]
            age = time.monotonic() - engine._sampled[index]
            clock = view.get('certificate_time_ns')
            fresh = (current and 0 <= age <= 5 and view.get('node_ready') is True
                and view.get('connection_state') == 'CONNECTED' and type(clock) is str and clock.isdigit()
                and abs(time.time_ns() - int(clock)) <= 4_000_000_000
                and proof.get('verification_scope') == 'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'
                and proof.get('exists') is True and proof.get('state') == 'BOUND'
                and type(proof.get('certificate_height')) is int and proof['certificate_height'] > 0)
            # This immutable public header is already held by the owned signer;
            # do not refresh profiles or persist/repair anything for a UI read.
            next_nonce = str(account._body['next_nonce'])
            keys = runtime.owner.descriptor()['public_keys']
            slots = []
            for slot in range(min(2, max(0, len(keys) - 1))):
                key = account_address(keys[slot + 1])
                registered = [row for row in view.get('producers', [])
                              if row.get('producer_key') == key and row.get('local_signer_ready') is True]
                if len(registered) == 1 and _payment_slot_eligible(runtime, key, registered[0]):
                    slots.append(slot)
            # Pending local producer metadata is not a certified outcome.
            # Common ClientSession performs the existing normal SDK reconcile
            # and rejects unrelated unresolved originals before account signing.
            available = bool(fresh and slots and str(proof.get('nonce')) == next_nonce
                and not engine._probe_gate.locked())
            rows.append(dict(index=index, label='Node ' + chr(65 + index), profile=profile,
                sender='0x' + sender, node_key=node.node_key, nonce=str(proof.get('nonce')),
                publisher_name=engine._publishers[index].name,
                balance_atomic=str(proof.get('balance_atomic')), certificate_height=proof.get('certificate_height'),
                producer_slots=slots, available=available, fresh=bool(fresh)))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return dict(schema=PAYMENT_CAP_SCHEMA, genesis_hash=manifest.get('genesis_hash'),
                topology_hash=topology, accounts=rows, cached_sdk_accounts=True,busy=engine._probe_gate.locked())


def payment_view(snapshot=None):
    """Only the fixed owned service and the server-selected fresh source qualify."""
    from backend.gg_node_store import pack
    from backend.platform_files import owned_by_current_user
    from backend.local_node_observation import source_reader
    empty = dict(available=False, source_current=False, accounts=[], reason='GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
    try:
        path = _root()
        if (not path.is_dir() or not owned_by_current_user(path)
                or read_json(path/'workspace.json').get('schema') != 'gg.local-testnet.workspace.v1'):
            return empty
        owner = live_owner(path)
        state = snapshot if snapshot is not None else status(path)
        if (owner is None or state.get('helper_alive') is not True or state.get('live') is not True
                or state.get('stale') is True or state.get('environment') != 'TESTNET'
                or state.get('host') != '127.0.0.1'):
            return empty
        manifest = read_json(path/'topology.json', 128*1024)
        topology = hashlib.sha256(pack(manifest)).hexdigest()
        caps = state.get('client_payments') or {}
        if (manifest.get('schema') != 'gg.local-testnet.topology.v1'
                or manifest.get('environment') != 'TESTNET' or len(manifest.get('nodes', [])) != 4
                or caps.get('schema') != PAYMENT_CAP_SCHEMA or caps.get('topology_hash') != topology
                or caps.get('genesis_hash') != manifest.get('genesis_hash')
                or state.get('genesis_hash') != manifest.get('genesis_hash')
                or type(caps.get('accounts')) is not list or len(caps['accounts']) > 4):
            return empty
        selected = source_reader().view().get('parallel_dag') or {}
        observation = selected.get('observation') or {}
        marker = (selected.get('protocol_network') or {}).get('local_testnet') or {}
        if (observation.get('stale') is not False or observation.get('historical') is True
                or observation.get('owned_testnet') is not True or selected.get('node_ready') is not True
                or observation.get('publisher_pid') != owner['pid']
                or type(observation.get('publisher_started_at')) not in (int,float)
                or abs(observation['publisher_started_at'] - owner['created']) > .01
                or marker.get('topology_hash') != topology or marker.get('genesis_hash') != manifest['genesis_hash']
                or selected.get('genesis_hash') != manifest['genesis_hash']
                or not any(row.get('index') == marker.get('node_index') and row.get('node_key') == selected.get('node_key')
                           and row.get('publisher_name') == observation.get('publisher_name')
                           and row.get('fresh') is True for row in caps['accounts'])):
            return empty
        source = {name: observation.get(name) for name in ('source_handle', 'reader_handle', 'selection_revision',
            'publisher_pid','publisher_started_at','publisher_name')}
        source.update(node_index=marker['node_index'],node_key=selected['node_key'])
        if (type(source['source_handle']) is not str or type(source['reader_handle']) is not str
                or type(source['selection_revision']) is not int):
            return empty
        return dict(available=any(row.get('available') is True for row in caps['accounts']), source_current=True,
            accounts=caps['accounts'], root=str(path), genesis_hash=manifest['genesis_hash'],
            topology_hash=topology, generation=generation(path), owner_instance=owner['instance'], source=source,
            recipient_check=state.get('recipient_check'),reason='')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return empty


def ui_status():
    value = status()
    value['payment_ui'] = payment_view(value)
    from backend.gg_local_testnet_storage import summary
    value['storage_maintenance'] = summary()
    return value


def current_recipient_check(view):
    """A presentation hint only; signing independently rechecks membership."""
    value=view.get('recipient_check')
    if (type(value) is not dict or view.get('source_current') is not True
            or any(value.get(k)!=view.get(k) for k in ('genesis_hash','generation','owner_instance'))
            or type(value.get('verified_at')) not in (int,float)
            or type(value.get('expires_at')) not in (int,float)
            or not 0<=time.time()-value['verified_at']<=15
            or value['expires_at']<=time.time()):
        return None
    return value


class PaymentNotReadyError(ValueError):
    """Unsigned preview may wait for this exact known cohort/account only."""
    def __init__(self, context):
        super().__init__('GG_LOCAL_TESTNET_PAYMENT_NOT_READY')
        self.context = json.loads(json.dumps(context, allow_nan=False))


def _payment_identity_hint(index, producer_slot, recipient):
    """Identify an unsigned wait only; never supply a source or financial state.

    Publication freshness and eligible-slot observations may lag the exact
    still-owned cohort. They must recover before any draft is reserved.
    """
    import re
    from backend.gg_node_store import pack
    from backend.platform_files import owned_by_current_user
    try:
        if (type(index) is not int or not 0 <= index < 4
                or type(producer_slot) is not int or producer_slot not in (0, 1)
                or type(recipient) is not str or re.fullmatch(r'0x[0-9a-f]{64}', recipient) is None):
            return None
        path = _root()
        if not path.is_dir() or not owned_by_current_user(path):
            return None
        owner, captured_generation = live_owner(path), generation(path)
        if (type(owner) is not dict or type(owner.get('pid')) is not int or owner['pid'] <= 0
                or type(owner.get('created')) not in (int, float) or not math.isfinite(owner['created'])
                or owner['created'] <= 0 or type(owner.get('instance')) is not str or not owner['instance']
                or type(captured_generation) is not int or captured_generation < 0
                or read_json(path/'workspace.json').get('schema') != 'gg.local-testnet.workspace.v1'):
            return None
        manifest = read_json(path/'topology.json', 128*1024)
        nodes = manifest.get('nodes')
        genesis = manifest.get('genesis_hash')
        if (manifest.get('schema') != 'gg.local-testnet.topology.v1'
                or manifest.get('environment') != 'TESTNET'
                or type(genesis) is not str or re.fullmatch(r'[0-9a-f]{64}', genesis) is None
                or type(nodes) is not list or len(nodes) != 4
                or any(type(row) is not dict or type(row.get('account')) is not str
                       or re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', row['account']) is None for row in nodes)
                or len({row['account'] for row in nodes}) != 4):
            return None
        topology = hashlib.sha256(pack(manifest)).hexdigest()
        state = status(path)
        if type(state) is not dict:
            return None
        observed = state.get('observed_at')
        now = time.time()
        if (state.get('schema') != SCHEMA or state.get('environment') != 'TESTNET'
                or state.get('host') != '127.0.0.1' or state.get('genesis_hash') != genesis
                or state.get('helper_alive') is not True or state.get('state') not in ('RUNNING','DEGRADED')
                or type(state.get('live')) is not bool
                or ('stale' in state and type(state['stale']) is not bool)
                or type(observed) not in (int, float) or not math.isfinite(observed)
                or not owner['created'] <= observed <= now):
            return None
        caps = state.get('client_payments')
        if (type(caps) is not dict or caps.get('schema') != PAYMENT_CAP_SCHEMA
                or caps.get('cached_sdk_accounts') is not True or caps.get('genesis_hash') != genesis
                or caps.get('topology_hash') != topology or type(caps.get('accounts')) is not list
                or len(caps['accounts']) > 4
                or any(type(row) is not dict or type(row.get('index')) is not int
                       or not 0 <= row['index'] < 4 for row in caps['accounts'])
                or len({row['index'] for row in caps['accounts']}) != len(caps['accounts'])):
            return None
        rows = [row for row in caps['accounts'] if row['index'] == index]
        if len(rows) != 1:
            return None
        row = rows[0]
        slots = row.get('producer_slots')
        if (row.get('profile') != nodes[index]['account'] or type(row.get('sender')) is not str
                or re.fullmatch(r'0x[0-9a-f]{64}', row['sender']) is None or recipient == row['sender']
                or type(slots) is not list or not 0 <= len(slots) <= 2
                or any(type(slot) is not int or slot not in (0, 1) for slot in slots)
                or len(set(slots)) != len(slots)):
            return None
        if _root() != path or live_owner(path) != owner or generation(path) != captured_generation:
            return None
        return dict(root=str(path), genesis_hash=genesis, topology_hash=topology,
            generation=captured_generation, owner_instance=owner['instance'], index=index,
            profile=row['profile'], sender=row['sender'])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return None


def new_payment(values):
    import re
    from backend.gg_account_address import parse_address, format_address
    if (type(values) is not dict or set(values) != {'index','producer_slot','recipient','amount_atomic'}
            or type(values['index']) is not int or type(values['producer_slot']) is not int
            or not 0 <= values['index'] < 4 or values['producer_slot'] not in (0,1)
            or type(values['amount_atomic']) is not str or not re.fullmatch('[1-9][0-9]{0,6}', values['amount_atomic'])
            or int(values['amount_atomic']) > 1_000_000):
        _payment_error()
    recipient = format_address(parse_address(values['recipient']))
    if recipient != values['recipient']:
        _payment_error()
    view = payment_view()
    candidates = [row for row in view.get('accounts', []) if row.get('index') == values['index']]
    if len(candidates) == 0:
        context = _payment_identity_hint(values['index'], values['producer_slot'], recipient)
        if context is not None:
            raise PaymentNotReadyError(context)
    if len(candidates) != 1:
        _payment_error()
    account = candidates[0]
    if recipient == account['sender']:
        _payment_error()
    slots = account.get('producer_slots')
    if (type(slots) is not list or not 0 <= len(slots) <= 2
            or any(type(slot) is not int or slot not in (0,1) for slot in slots)
            or len(set(slots)) != len(slots)):
        _payment_error()
    if values['producer_slot'] not in slots:
        context = _payment_identity_hint(values['index'], values['producer_slot'], recipient)
        expected = {**{name:view.get(name) for name in
            ('root','genesis_hash','topology_hash','generation','owner_instance')},
            **{name:account.get(name) for name in ('index','profile','sender')}}
        if context is not None and view.get('source_current') is True and context == expected:
            raise PaymentNotReadyError(context)
        _payment_error()
    if account.get('available') is not True:
        fields=('root','genesis_hash','topology_hash','generation','owner_instance')
        if (account.get('available') is False and view.get('source_current') is True
                and all(type(view.get(name)) is str and view[name] for name in fields if name!='generation')
                and re.fullmatch(r'[0-9a-f]{64}',view['genesis_hash'])
                and re.fullmatch(r'[0-9a-f]{64}',view['topology_hash'])
                and type(view.get('generation')) is int and view['generation']>=0
                and type(account.get('index')) is int and account['index']==values['index']
                and type(account.get('profile')) is str and account['profile']
                and type(account.get('sender')) is str and re.fullmatch(r'0x[0-9a-f]{64}',account['sender'])):
            raise PaymentNotReadyError({**{name:view[name] for name in fields},
                **{name:account[name] for name in ('index','profile','sender')}})
        _payment_error()
    draft = dict(schema=PAYMENT_SCHEMA, root=view['root'], genesis_hash=view['genesis_hash'],
        topology_hash=view['topology_hash'], generation=view['generation'], owner_instance=view['owner_instance'],
        source=view['source'], index=account['index'], profile=account['profile'], sender=account['sender'],
        recipient=recipient, amount_atomic=values['amount_atomic'], nonce=account['nonce'],
        producer_slot=values['producer_slot'], request_name='pay-'+uuid.uuid4().hex[:24], timeout_seconds=45)
    return validate_payment(draft)


def _read_payment_fee_pin(path):
    if is_link(path/'public'):
        _payment_error()
    return read_json(path/'public/pin.json')


def check_payment_fee_pin(payment):
    """Check that the genesis document already verified at review is still present."""
    from backend.gg_node_store import pack
    path = _root()
    if payment['root'] != str(path):
        _payment_error()
    pin = _read_payment_fee_pin(path)
    expected = payment['genesis_hash']
    if (set(pin) != {'genesis','genesis_hash'} or pin['genesis_hash'] != expected
            or hashlib.sha256(pack(pin['genesis'])).hexdigest() != expected):
        _payment_error()


def payment_fee_quote(payment, *, pin=None):
    """Derive the exact cap from a V1 draft; never create or approve a review."""
    from backend import gg_financial_protocol as protocol
    from backend.gg_account_address import parse_address
    _payment_shape(payment)
    path = _root()
    if payment['root'] != str(path):
        _payment_error()
    if pin is None:
        pin = _read_payment_fee_pin(path)
    pin = protocol.validate_pin(pin)
    if (pin['genesis_hash'] != payment['genesis_hash']
            or pin['genesis']['protocol']['environment'] != 'TESTNET'):
        _payment_error()
    nonce = protocol.economy._number(payment['nonce'], 2**64-1)
    return protocol.quote_payment(pin['genesis'], pin['genesis_hash'],
        parse_address(payment['sender']), parse_address(payment['recipient']),
        payment['amount_atomic'], nonce)['max_fee_atomic']


def validate_payment(payment):
    import re
    if (type(payment) is not dict or set(payment) != PAYMENT_FIELDS or payment.get('schema') != PAYMENT_SCHEMA
            or type(payment.get('request_name')) is not str or not re.fullmatch('pay-[0-9a-f]{24}', payment['request_name'])
            or type(payment.get('timeout_seconds')) is not int or payment['timeout_seconds'] != 45
            or type(payment.get('index')) is not int or type(payment.get('producer_slot')) is not int
            or type(payment.get('generation')) is not int):
        _payment_error()
    view = payment_view()
    if view.get('available') is not True:
        _payment_error()
    for name in ('root','genesis_hash','topology_hash','generation','owner_instance','source'):
        if payment[name] != view[name]:
            _payment_error()
    rows = [row for row in view['accounts'] if row.get('index') == payment['index']]
    if len(rows) != 1:
        _payment_error()
    row = rows[0]
    if (row.get('available') is not True or any(payment[name] != row[name] for name in ('profile','sender','nonce'))
            or payment['producer_slot'] not in row['producer_slots']):
        _payment_error()
    normalized = _client_parameters('CLIENT_TRANSFER', payment['index'], recipient=payment['recipient'],
        amount_atomic=payment['amount_atomic'], request_name=payment['request_name'],
        producer_slot=payment['producer_slot'], timeout_seconds=payment['timeout_seconds'])
    if normalized['recipient'] != payment['recipient'] or payment['recipient'] == payment['sender']:
        _payment_error()
    return json.loads(json.dumps(payment, allow_nan=False))


def validate_payment_context(payment):
    """Authenticate one reserved intent's identity, never its financial readiness.

    A stale publication may still identify the exact user-selected source.
    Worker validation and the SDK transfer must establish fresh financial proof
    before any signature; this check only admits the once-confirmed intent.
    """
    from backend.gg_node_store import pack
    from backend.local_node_observation import source_reader
    from backend.platform_files import owned_by_current_user
    import re
    _payment_shape(payment)
    path = _root()
    owner = live_owner(path)
    if (not path.is_dir() or not owned_by_current_user(path)
            or read_json(path/'workspace.json').get('schema') != 'gg.local-testnet.workspace.v1'
            or type(payment.get('generation')) is not int or payment['generation'] < 0
            or type(payment.get('nonce')) is not str or re.fullmatch(r'0|[1-9][0-9]{0,19}',payment['nonce']) is None
            or int(payment['nonce']) > 2**64-1
            or payment['root'] != str(path) or generation(path) != payment['generation']
            or type(owner) is not dict or owner.get('instance') != payment['owner_instance']):
        _payment_error()
    manifest = read_json(path/'topology.json', 128*1024)
    if (manifest.get('schema') != 'gg.local-testnet.topology.v1'
            or manifest.get('environment') != 'TESTNET'
            or type(manifest.get('nodes')) is not list or len(manifest['nodes']) != 4
            or manifest.get('genesis_hash') != payment['genesis_hash']
            or hashlib.sha256(pack(manifest)).hexdigest() != payment['topology_hash']
            or manifest['nodes'][payment['index']].get('account') != payment['profile']):
        _payment_error()
    # A current certified contradiction invalidates the old intent. Missing or
    # stale financial evidence supplies no positive authority here; the worker
    # must still recover and verify it before signing.
    current_status = status(path)
    if type(current_status) is not dict or current_status.get('helper_alive') is not True:
        _payment_error()
    caps = (current_status.get('client_payments') or {})
    if type(caps) is not dict:
        _payment_error()
    if (caps.get('schema') == PAYMENT_CAP_SCHEMA and caps.get('cached_sdk_accounts') is True
            and caps.get('genesis_hash') == payment['genesis_hash']
            and caps.get('topology_hash') == payment['topology_hash']
            and type(caps.get('accounts')) is list):
        rows = [row for row in caps['accounts'] if type(row) is dict and row.get('index') == payment['index']]
        if len(rows) > 1:
            _payment_error()
        if rows and rows[0].get('fresh') is True:
            row = rows[0]
            if (any(row.get(name) != payment[name] for name in ('profile','sender','nonce'))
                    or row.get('available') is True and payment['producer_slot'] not in row.get('producer_slots',[])):
                _payment_error()
    fields = ('source_handle','reader_handle','selection_revision','publisher_pid',
              'publisher_started_at','publisher_name','node_index','node_key')
    source = payment['source']
    if (type(source) is not dict or set(source) != set(fields)
            or any(type(source.get(name)) is not str or not source[name]
                   for name in ('source_handle','reader_handle','publisher_name','node_key'))
            or type(source.get('selection_revision')) is not int or source['selection_revision'] < 0
            or type(source.get('node_index')) is not int or not 0 <= source['node_index'] < 4
            or type(source.get('publisher_pid')) is not int or source['publisher_pid'] != owner.get('pid')
            or type(source.get('publisher_started_at')) not in (int,float)
            or not math.isfinite(source['publisher_started_at'])
            or abs(source['publisher_started_at']-owner['created']) > .01
            or source_reader().matches_owned_testnet_source(source,
                genesis_hash=payment['genesis_hash'],topology_hash=payment['topology_hash']) is not True):
        _payment_error()
    if live_owner(path) != owner or generation(path) != payment['generation']:
        _payment_error()
    return json.loads(json.dumps(payment,allow_nan=False))


def client_payment(payment):
    """Dispatch only from the separately approved host continuation."""
    _payment_shape(payment)
    return command('CLIENT_PAYMENT', payment=payment, expected_generation=payment['generation'])


def validate_worker_payment(engine, payment, *, identity_only=False):
    """Recheck actual owned runtime identity immediately before common transfer."""
    from backend.gg_node_store import pack
    import re
    if (type(payment) is not dict or set(payment) != PAYMENT_FIELDS or payment.get('schema') != PAYMENT_SCHEMA
            or type(payment.get('timeout_seconds')) is not int or payment['timeout_seconds'] != 45
            or type(payment.get('request_name')) is not str or not re.fullmatch('pay-[0-9a-f]{24}', payment['request_name'])
            or type(payment.get('generation')) is not int):
        _payment_error()
    if type(identity_only) is not bool:
        _payment_error()
    _payment_shape(payment)
    _validate_worker_payment_fence(engine,{name:payment[name] for name in PAYMENT_FENCE_FIELDS})
    runtime = engine._client_runtime(payment['index'],require_ready=False)
    account = runtime.accounts.get(payment['profile'])
    if (engine._manifest['nodes'][payment['index']]['account'] != payment['profile']
            or account is None or '0x'+account.public_address() != payment['sender']
            or account.anchor() != runtime.node.anchor
            or account.snapshot().get('next_signing_nonce') != payment['nonce']):
        _payment_error()
    keys = runtime.owner.descriptor().get('public_keys')
    if (type(keys) not in (list,tuple) or not 2 <= len(keys) <= 3
            or payment['producer_slot']+1 >= len(keys)):
        _payment_error()
    normalized = _client_parameters('CLIENT_TRANSFER', payment['index'], recipient=payment['recipient'],
        amount_atomic=payment['amount_atomic'], request_name=payment['request_name'],
        timeout_seconds=payment['timeout_seconds'], producer_slot=payment['producer_slot'])
    if normalized['recipient'] != payment['recipient'] or payment['recipient'] == payment['sender']:
        _payment_error()
    if identity_only:
        return normalized
    engine._sample(payment['index'], runtime)
    rows = [row for row in payment_capability_slice(engine)['accounts'] if row['index'] == payment['index']]
    if not rows:
        raise PaymentNotReadyError({name:payment[name] for name in
            ('root','genesis_hash','topology_hash','generation','owner_instance','index','profile','sender')})
    if (len(rows) != 1 or any(payment[name] != rows[0].get(name) for name in ('profile','sender','nonce'))
            or type(rows[0].get('available')) is not bool or type(rows[0].get('fresh')) is not bool
            or type(rows[0].get('producer_slots')) is not list
            or any(type(slot) is not int or slot not in (0,1) for slot in rows[0]['producer_slots'])
            or len(set(rows[0]['producer_slots'])) != len(rows[0]['producer_slots'])):
        _payment_error()
    if (rows[0]['available'] is not True or rows[0]['fresh'] is not True
            or payment['producer_slot'] not in rows[0]['producer_slots']):
        # A missing advisory slot can be owner-lock/cache contention. It
        # authorizes nothing: the same bounded unsigned wait must obtain all
        # eligibility evidence before the sole common transfer call.
        raise PaymentNotReadyError({name:payment[name] for name in
            ('root','genesis_hash','topology_hash','generation','owner_instance','index','profile','sender')})
    return normalized


PAYMENT_UI_SCHEMA = 'gg.local-testnet.payment-ui.v1'
PAYMENT_UI_BYTES = 64 * 1024


def _payment_ui_record():
    path = _root()/'payment-ui.json'
    record = read_json(path, PAYMENT_UI_BYTES) if path.exists() else dict(schema=PAYMENT_UI_SCHEMA,active=None,dispatched=False,closed=[])
    if (set(record) != {'schema','active','dispatched','closed'} or record['schema'] != PAYMENT_UI_SCHEMA
            or type(record['dispatched']) is not bool or type(record['closed']) is not list or len(record['closed']) > 32
            or any(type(name) is not str for name in record['closed'])):
        _payment_error()
    if record['active'] is not None:
        _payment_shape(record['active'])
        if record['active']['root'] != str(_root()):
            _payment_error()
    return record


def _payment_shape(payment):
    import re
    if (type(payment) is not dict or set(payment) != PAYMENT_FIELDS or payment.get('schema') != PAYMENT_SCHEMA
            or type(payment.get('request_name')) is not str or not re.fullmatch('pay-[0-9a-f]{24}', payment['request_name'])
            or type(payment.get('timeout_seconds')) is not int or payment['timeout_seconds'] != 45):
        _payment_error()
    values = _client_parameters('CLIENT_TRANSFER', payment['index'], recipient=payment['recipient'],
        amount_atomic=payment['amount_atomic'], request_name=payment['request_name'],
        timeout_seconds=45, producer_slot=payment['producer_slot'])
    if values['recipient'] != payment['recipient']:
        _payment_error()
    from backend.gg_account_address import parse_address,format_address
    if format_address(parse_address(payment['sender'])) != payment['sender']:
        _payment_error()


def restore_payment_ui():
    """Public state restores only an identity to inspect; never an approval."""
    from backend.gg_node_store import pack
    record = _payment_ui_record()
    if record['active'] is not None:
        return record['active']
    # A missing UI pointer must not hide a durable UI-created ClientSession
    # request. Recover only its exact existing identity, with no reusable grant.
    paths = sorted((_root()/'client-session').glob('request-pay-*.json'))
    if len(paths) > 32:
        _payment_error()
    for path in paths:
        request = read_json(path, 128*1024)
        name = path.stem[len('request-'):]
        if name in record['closed']:
            continue
        payload = request.get('payload') or {}
        if (request.get('schema') != 'gg.local-testnet.client-request.v1' or request.get('request_name') != name
                or request.get('payload_hash') != hashlib.sha256(pack(payload)).hexdigest()):
            _payment_error()
        manifest = read_json(_root()/'topology.json', 128*1024)
        recovered = dict(schema=PAYMENT_SCHEMA,root=str(_root()),genesis_hash=payload['genesis_hash'],
            topology_hash=hashlib.sha256(pack(manifest)).hexdigest(),generation=-1,
            owner_instance='READ_ONLY_RESTORED_NO_APPROVAL',source=None,index=payload['node_index'],
            profile=payload['profile'],sender=payload['sender'],recipient=payload['recipient'],
            amount_atomic=payload['amount_atomic'],nonce='READ_ONLY',producer_slot=payload.get('producer_slot',0),
            request_name=name,timeout_seconds=45)
        _payment_shape(recovered)
        return recovered
    return None


def reserve_payment_ui(payment):
    payment = validate_payment(payment)
    with control_lock(_root()):
        if restore_payment_ui() is not None:
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_EXISTING_READ_ONLY')
        record = _payment_ui_record()
        record.update(active=payment,dispatched=False)
        atomic_json(_root()/'payment-ui.json',record)


def mark_payment_ui_dispatched(payment):
    with control_lock(_root()):
        record = _payment_ui_record()
        if record['active'] != payment:
            _payment_error()
        record['dispatched'] = True
        atomic_json(_root()/'payment-ui.json',record)


def payment_dispatch_state(payment):
    """Conservative local evidence after an admission error; never a grant."""
    _payment_shape(payment)
    with control_lock(_root()):
        record=_payment_ui_record()
        if record['active']!=payment or record['dispatched'] is not False:
            return 'READ_ONLY'
        db=connect(_root())
        try:
            if db.execute('SELECT 1 FROM payment_admissions WHERE request_name=?',
                    (payment['request_name'],)).fetchone() is not None:
                return 'READ_ONLY'
            for row in db.execute("SELECT payload FROM commands WHERE action='CLIENT_PAYMENT'"):
                if (json.loads(row['payload']).get('payment') or {}).get('request_name')==payment['request_name']:
                    return 'READ_ONLY'
        finally:db.close()
        if (_root()/'client-session'/('request-'+payment['request_name']+'.json')).exists():
            return 'READ_ONLY'
        return 'UNSENT'


def _terminal_pre_sign_failure(payment, record):
    """A terminal admitted command never entered its mandatory signing journal.

    This is local UI recovery evidence, not a network receipt or permission to
    replay the consumed request. ClientSession writes its request before any
    signing; an existing request/intent always requires normal resolution.
    """
    from backend.gg_node_store import pack
    path = _root()
    if (record['active'] != payment or record['dispatched'] is not True
            or payment['request_name'] in record['closed']):
        return False
    directory = path/'client-session'
    if is_link(directory):
        return False
    for prefix in ('request-','intent-'):
        journal = directory/(prefix+payment['request_name']+'.json')
        if is_link(journal) or journal.exists():
            return False
    target = path/'control.sqlite'
    if not target.is_file():
        return False
    for name in ('control.sqlite','control.sqlite-wal','control.sqlite-shm'):
        item = path/name
        if is_link(item) or item.exists() and item.stat().st_nlink != 1:
            return False
    db = sqlite3.connect(target.as_uri()+'?mode=ro',uri=True,timeout=3)
    try:
        row = db.execute('SELECT a.payload_hash,c.action,c.state,'
            'CASE WHEN length(c.payload)<=65536 THEN c.payload END,'
            'CASE WHEN length(c.result)<=65536 THEN c.result END '
            'FROM payment_admissions a JOIN commands c ON c.id=a.command_id '
            'WHERE a.request_name=?',(payment['request_name'],)).fetchone()
    finally:
        db.close()
    if row is None or row[1:3] != ('CLIENT_PAYMENT','DONE') or row[3] is None or row[4] is None:
        return False
    payload, result = json.loads(row[3]), json.loads(row[4])
    expected = {'payment':payment}
    return (payload == expected and row[0] == hashlib.sha256(pack(expected)).hexdigest()
        and type(result) is dict and type(result.get('error')) is str
        and result['error'].startswith('GG_') and 3 < len(result['error']) <= 160)


def payment_terminal_pre_sign_failure(payment):
    """Read-only local failure check; never assert APPLIED or clear a marker."""
    try:
        _payment_shape(payment)
        return _terminal_pre_sign_failure(payment,_payment_ui_record())
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return False


def close_failed_payment_ui(payment):
    """Explicit New payment archives a terminal pre-sign failure's UI only.

    Its admission/command and all original data remain unchanged, so the old
    request stays consumed. No worker or signing operation is invoked here.
    """
    _payment_shape(payment)
    with control_lock(_root()):
        record = _payment_ui_record()
        if not _terminal_pre_sign_failure(payment,record):
            _payment_error()
        if len(record['closed']) >= 32:
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UI_BUDGET')
        record['closed'].append(payment['request_name'])
        record.update(active=None,dispatched=False)
        atomic_json(_root()/'payment-ui.json',record)


def close_payment_ui(payment, *, require_unsent=False):
    """Only the host's explicit proved-complete or known-unsent reset calls this."""
    with control_lock(_root()):
        record = _payment_ui_record()
        current = restore_payment_ui()
        if current != payment:
            _payment_error()
        if require_unsent and (record['dispatched'] is not False
                or (_root()/'client-session'/('request-'+payment['request_name']+'.json')).exists()):
            _payment_error()
        if len(record['closed']) >= 32:
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UI_BUDGET')
        record['closed'].append(payment['request_name'])
        record.update(active=None,dispatched=False)
        atomic_json(_root()/'payment-ui.json',record)


def validate_payment_resolution(payment):
    """Existing-request evidence only: an old generation never authorizes send."""
    from backend.gg_node_store import pack
    _payment_shape(payment)
    path = _root()
    current = status(path)
    owner = live_owner(path)
    if (payment['root'] != str(path) or owner is None or current.get('helper_alive') is not True
            or current.get('live') is not True or current.get('stale') is True):
        _payment_error()
    manifest = read_json(path/'topology.json',128*1024)
    if (payment['genesis_hash'] != manifest['genesis_hash']
            or payment['topology_hash'] != hashlib.sha256(pack(manifest)).hexdigest()
            or manifest['nodes'][payment['index']]['account'] != payment['profile']):
        _payment_error()
    accounts = (current.get('client_payments') or {}).get('accounts') or []
    if not any(row.get('index') == payment['index'] and row.get('profile') == payment['profile']
               and row.get('sender') == payment['sender'] for row in accounts):
        _payment_error()
    return json.loads(json.dumps(payment,allow_nan=False))


PAYMENT_FENCE_FIELDS = ('root','genesis_hash','topology_hash','generation','owner_instance','source')
PAYMENT_RESOLUTION_SCHEMA = 'gg.local-testnet.payment-resolution-request.v1'


def resolution_digest(resolution):
    from backend.gg_node_store import pack
    return hashlib.sha256(pack(resolution)).hexdigest()


def new_payment_resolution(payment):
    payment = validate_payment_resolution(payment)
    if restore_payment_ui() != payment:
        _payment_error()
    view = payment_view()
    if view.get('source_current') is not True:
        _payment_error()
    # This is a new READ-ONLY operation identity, never a new payment UUID.
    resolution = dict(schema=PAYMENT_RESOLUTION_SCHEMA,resolution_id='resolve-'+uuid.uuid4().hex[:24],
        payment=payment,fence={name:view[name] for name in PAYMENT_FENCE_FIELDS})
    return validate_payment_resolution_context(resolution)


def validate_payment_resolution_context(resolution):
    import re
    if (type(resolution) is not dict or set(resolution) != {'schema','resolution_id','payment','fence'}
            or resolution.get('schema') != PAYMENT_RESOLUTION_SCHEMA
            or type(resolution.get('resolution_id')) is not str
            or not re.fullmatch('resolve-[0-9a-f]{24}',resolution['resolution_id'])):
        _payment_error()
    validate_payment_resolution(resolution['payment'])
    view = payment_view()
    if (view.get('source_current') is not True
            or resolution['fence'] != {name:view[name] for name in PAYMENT_FENCE_FIELDS}):
        _payment_error()
    return json.loads(json.dumps(resolution,allow_nan=False))


def client_payment_resolve(resolution):
    resolution = validate_payment_resolution_context(resolution)
    return command('CLIENT_PAYMENT_RESOLVE',resolution=resolution,
                   expected_generation=resolution['fence']['generation'])


def validate_worker_payment_resolution(engine,payment):
    from backend.gg_node_store import pack
    _payment_shape(payment)
    if (payment['root'] != str(engine.root) or payment['genesis_hash'] != engine._manifest['genesis_hash']
            or payment['topology_hash'] != hashlib.sha256(pack(engine._manifest)).hexdigest()
            or engine._manifest['nodes'][payment['index']]['account'] != payment['profile']):
        _payment_error()
    runtime = engine._client_runtime(payment['index'])
    account = runtime.accounts.get(payment['profile'])
    if account is None or '0x'+account.public_address() != payment['sender'] or account.anchor() != runtime.node.anchor:
        _payment_error()
    return runtime


def _validate_worker_payment_fence(engine,fence):
    from backend.gg_node_store import pack
    owner = read_json(engine.root/'owner.json',8192)
    if (type(fence) is not dict or set(fence) != set(PAYMENT_FENCE_FIELDS)
            or fence['root'] != str(engine.root) or owner.get('pid') != os.getpid()
            or owner.get('instance') != fence['owner_instance']
            or generation(engine.root) != fence['generation']
            or hashlib.sha256(pack(engine._manifest)).hexdigest() != fence['topology_hash']
            or engine._manifest['genesis_hash'] != fence['genesis_hash']):
        _payment_error()
    source = fence['source']
    if (type(source) is not dict or type(source.get('node_index')) is not int
            or not 0 <= source['node_index'] < 4):
        _payment_error()
    index = source['node_index']
    runtime = engine._client_runtime(index,require_ready=False)
    if (source.get('publisher_pid') != owner['pid']
            or type(source.get('publisher_started_at')) not in (int,float)
            or abs(source['publisher_started_at']-owner['created']) > .01
            or source.get('publisher_name') != engine._publishers[index].name
            or source.get('node_key') != runtime.node.node_key):
        _payment_error()


def validate_worker_payment_resolution_context(engine,resolution):
    import re
    if (type(resolution) is not dict or set(resolution) != {'schema','resolution_id','payment','fence'}
            or resolution.get('schema') != PAYMENT_RESOLUTION_SCHEMA
            or type(resolution.get('resolution_id')) is not str
            or not re.fullmatch('resolve-[0-9a-f]{24}',resolution['resolution_id'])):
        _payment_error()
    _validate_worker_payment_fence(engine,resolution['fence'])
    return validate_worker_payment_resolution(engine,resolution['payment'])
