"""Dedicated protected-profile owner. No secret bytes enter arguments or logs."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import sys
import threading
import time
import traceback


def safe_error(error):
    value = str(error)
    if value.startswith('GG_') and len(value) <= 128 and all(c.isupper() or c.isdigit() or c == '_' for c in value):
        return value
    return 'GG_LOCAL_TESTNET_OPERATION_FAILED'


def exception_location(error):
    """Public source location only; exception text/locals never leave owner."""
    frames=traceback.extract_tb(error.__traceback__)
    if not frames:return None
    frame=frames[-1]
    if (len(frames)>1 and frame.name=='_payment_error'
            and Path(frame.filename).resolve()==Path(__file__).with_name('gg_local_testnet.py').resolve()
            and Path(frames[-2].filename).resolve()==Path(frame.filename).resolve()):
        frame=frames[-2]
    return dict(type=type(error).__name__,function=frame.name,
        file=Path(frame.filename).name,line=frame.lineno)


def bytes_used(root, maximum):
    from backend.platform_files import is_link
    total = count = 0
    stack = [Path(root)]
    while stack:
        folder = stack.pop()
        try:
            entries = list(os.scandir(folder))
        except FileNotFoundError:
            # SDK compaction may retire a directory between checkpoints.
            continue
        for entry in entries:
            try:
                count += 1
                if count > 100000:
                    raise ValueError('GG_LOCAL_TESTNET_FILE_BUDGET')
                path = Path(entry.path)
                if is_link(path):
                    raise ValueError('GG_LOCAL_TESTNET_STORAGE_LINK')
                info = path.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    stack.append(path)
                elif stat.S_ISREG(info.st_mode):
                    total += info.st_size
                else:
                    raise ValueError('GG_LOCAL_TESTNET_STORAGE_TYPE')
                if total > maximum:
                    raise ValueError('GG_LOCAL_TESTNET_STORAGE_BUDGET')
            except FileNotFoundError:
                # A file already removed by the owned SDK occupies no live
                # space; all other I/O and path failures remain fatal.
                continue
    if shutil.disk_usage(root).free < 10 * 1024**3:
        raise ValueError('GG_LOCAL_TESTNET_DISK_SPACE')
    return total


def run(args):
    root = Path(args.root).absolute()
    # Imported modules bind profile roots once. This helper receives its own
    # private state namespace before loading any backend/profile implementation.
    os.environ.update(GG_DATA_HOME=str(root/'data'), XDG_DATA_HOME=str(root/'data'),
        XDG_STATE_HOME=str(root/'state'), GG_DESKTOP_STATE_ROOT=str(root/'state'),
        GG_DESKTOP_DATA_ROOT=str(root/'data'), PYTHONDONTWRITEBYTECODE='1')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from backend import gg_local_testnet as control
    from backend.gg_local_testnet_worker import LocalTestnetEngine
    from backend.gg_native_process_policy import cap_current_testnet_helper
    from backend.gg_native_resources import bind_helper_work_defaults
    from backend.platform_files import secure_open, NOFOLLOW
    from backend.platform_support import file_locks
    root = control._root(root, create=True)
    cpu_rate_percent = cap_current_testnet_helper(20)
    defaults=getattr(args,'work_defaults',None)
    if defaults is not None:
        if len(defaults)>4096:raise ValueError('GG_DAG_RESOURCE_BUDGET')
        bind_helper_work_defaults(json.loads(defaults))
    stream = os.fdopen(secure_open(root/'helper.lock', os.O_CREAT|os.O_RDWR|NOFOLLOW, 0o600), 'r+b')
    file_locks.flock(stream, file_locks.LOCK_EX|file_locks.LOCK_NB)
    db = control.connect(root)
    stop = threading.Event()
    def stopping(*unused):
        stop.set()
    signal.signal(signal.SIGTERM, stopping)
    signal.signal(signal.SIGINT, stopping)
    engine = LocalTestnetEngine(root, Path(args.tools), Path(args.observations))
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='gg-local-testnet')
    future = None
    active = None
    phase = 'PREPARING'
    failure = ''
    diagnostic = None
    started = time.monotonic()
    last_storage = 0.0
    last_publish = 0.0
    measured = 0
    def publish(force=False):
        nonlocal last_publish
        now = time.monotonic()
        if not force and now-last_publish < .5:
            return
        value = control.public(engine.status())
        if active is not None and active['action']=='CLIENT_RECIPIENT_CHECK':
            # Publish a new result only after its control request is DONE.
            # A green hint must not race the helper's single pending-command
            # lane and consume a payment dispatch while that lane is busy.
            value['recipient_check']=None
        value.update(schema=control.SCHEMA, network='DAGoblin', validator_count=4,
            observed_at=time.time(), remaining_seconds=max(0, int(args.seconds-(now-started))),
            storage_bytes=measured, seconds_limit=args.seconds, storage_limit_bytes=args.max_bytes,
            cpu_rate_percent=cpu_rate_percent)
        if phase in ('PREPARING','STARTING','STOPPING','ERROR'):
            value['state'] = phase
        if failure:
            value['last_error'] = failure
        if diagnostic:
            value['diagnostic'] = diagnostic
        value['live'] = value.get('state') in ('RUNNING','DEGRADED')
        try:
            control.atomic_json(root/'status.json', value)
        except PermissionError:
            # A concurrent Desktop reader must not terminate the signer owner.
            # The old observation retains its timestamp and becomes stale.
            return
        last_publish = now
    try:
        while True:
            now = time.monotonic()
            if now-started >= args.seconds:
                failure = 'GG_LOCAL_TESTNET_TIME_BUDGET'
                stop.set()
            if now-last_storage >= 2:
                try:
                    measured = bytes_used(root, args.max_bytes)
                except (OSError, ValueError) as error:
                    failure = safe_error(error)
                    stop.set()
                last_storage = now
            # STOP is admitted even while a probe/start holds the work lane.
            request = db.execute("SELECT * FROM commands WHERE state='PENDING' AND action='STOP' ORDER BY created LIMIT 1").fetchone()
            if request:
                db.execute("UPDATE commands SET state='RUNNING' WHERE id=? AND state='PENDING'", (request['id'],))
                stop.set()
            if stop.is_set():
                phase = 'STOPPING'
                engine.request_stop()
            if future is not None and future.done():
                try:
                    result = control.public(future.result())
                    if active['action'] in ('CLIENT_HOST','CLIENT_WORK_RENEW') and len(json.dumps(result,allow_nan=False).encode('utf-8')) > control.HOST_RESULT_MAX_BYTES:
                        raise ValueError('GG_LOCAL_TESTNET_HOST_OUTPUT_LIMIT')
                    db.execute("UPDATE commands SET state='DONE',result=? WHERE id=?", (json.dumps(result), active['id']))
                    phase = ''
                except BaseException as error:
                    command_error = safe_error(error)
                    command_diagnostic=exception_location(error)
                    if active['action'] in ('CLIENT_HOST','CLIENT_WORK_RENEW','CLIENT_PAYMENT','CLIENT_PAYMENT_RESOLVE'):
                        phase = ''
                    else:
                        failure = command_error
                        phase = 'ERROR'
                        diagnostic=command_diagnostic
                    # Public code locations only: no exception message, locals,
                    # arguments, authority material or signing values.
                    db.execute("UPDATE commands SET state='DONE',result=? WHERE id=?",
                        (json.dumps({'error':command_error,'diagnostic':command_diagnostic}), active['id']))
                    if active['action'] in ('PREPARE','START'):
                        stop.set()
                future, active = None, None
            if stop.is_set() and future is None:
                result = engine.stop()
                phase = '' if result.get('state') == 'STOPPED' else 'STOPPING'
                publish(force=True)
                if result.get('state') == 'STOPPED':
                    db.execute("UPDATE commands SET state='DONE',result=? WHERE state IN ('PENDING','RUNNING')",
                               (json.dumps({'state':'STOPPED'}),))
                    break
            elif not stop.is_set() and future is None:
                db.execute('BEGIN IMMEDIATE')
                try:
                    request = db.execute("SELECT * FROM commands WHERE state='PENDING' AND action!='STOP' ORDER BY created LIMIT 1").fetchone()
                    if request:
                        db.execute("UPDATE commands SET state='RUNNING' WHERE id=? AND state='PENDING'", (request['id'],))
                    db.execute('COMMIT')
                except BaseException:
                    db.execute('ROLLBACK')
                    raise
                if request:
                    payload = json.loads(request['payload'])
                    name = {'PREPARE':'prepare','START':'start','PROBE':'probe_transfer','LIVE':'run_live','NEW_LIVE':'new_live','RECOVER_LIVE':'resume_live',
                            'CLIENT_RELAY_START':'client_relay_start','CLIENT_TRANSFER':'client_transfer','CLIENT_PAYMENT':'client_payment','CLIENT_PAYMENT_RESOLVE':'client_payment_resolve','CLIENT_MINE_START':'client_mine_start','CLIENT_RECIPIENT_CHECK':'client_recipient_check','CLIENT_HOST':'client_host','CLIENT_WORK_RENEW':'client_work_renew',
                            'RECOVERY_CANCEL':'recovery_cancel','RECOVERY_REGISTER':'recovery_register',
                            'STOP_NODE':'stop_node','RESUME_NODE':'resume_node'}.get(request['action'])
                    if name is None:
                        raise ValueError('GG_LOCAL_TESTNET_ACTION')
                    active = request
                    phase = 'PREPARING' if name == 'prepare' else ('STARTING' if name == 'start' else '')
                    method = getattr(engine, name)
                    if name == 'run_live':
                        future = executor.submit(method, count=payload['count'],interval_seconds=payload['interval_seconds'])
                    elif name == 'new_live':
                        future = executor.submit(method,count=payload['count'],interval_seconds=payload['interval_seconds'],
                                                 journal_sha256=payload['journal_sha256'])
                    elif name == 'resume_live':
                        future = executor.submit(method,journal_sha256=payload['journal_sha256'])
                    elif request['action'].startswith(('CLIENT_','RECOVERY_')):
                        future = executor.submit(method,**payload)
                    else:
                        future = executor.submit(method, *([payload['index']] if name in ('stop_node','resume_node') else []))
            publish()
            time.sleep(.1)
    except BaseException as error:
        failure = safe_error(error)
        diagnostic=exception_location(error)
        phase = 'ERROR'
        engine.request_stop()
        try:
            publish(force=True)
        except (OSError, ValueError):
            pass
    finally:
        engine.request_stop()
        executor.shutdown(wait=True, cancel_futures=True)
        for unused in range(5):
            result = engine.close()
            if result.get('state') == 'STOPPED':
                break
            time.sleep(.2)
        phase = '' if result.get('state') == 'STOPPED' else 'ERROR'
        try:
            publish(force=True)
        finally:
            db.close()
            file_locks.flock(stream, file_locks.LOCK_UN)
            stream.close()
    return 0 if not failure else 2


def main():
    project = str(Path(__file__).resolve().parents[1])
    if project not in sys.path:
        sys.path.insert(0, project)
    # Pure limits only: profile modules must still load after run() binds the
    # helper's private environment, never in the parent/default namespace.
    from backend.gg_local_testnet_limits import DEFAULT_STORAGE_BYTES, MAX_STORAGE_BYTES
    parser = argparse.ArgumentParser()
    for name in ('root','tools','observations','instance'):
        parser.add_argument('--'+name, required=True)
    parser.add_argument('--seconds', type=int, default=900)
    parser.add_argument('--max-bytes', type=int, default=DEFAULT_STORAGE_BYTES)
    parser.add_argument('--work-defaults')
    args = parser.parse_args()
    if not 1<=args.seconds<=900 or not 1024**2<=args.max_bytes<=MAX_STORAGE_BYTES:
        return 2
    try:
        return run(args)
    except BaseException as error:
        try:
            from backend import gg_local_testnet as control
            target = control._root(args.root)
            if (target/'workspace.json').is_file():
                control.atomic_json(target/'status.json', dict(schema=control.SCHEMA,state='ERROR',
                    network='DAGoblin',environment='TESTNET',host='127.0.0.1',validator_count=4,
                    nodes=[],live=False,last_error=safe_error(error),observed_at=time.time()))
        except BaseException:
            pass
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
