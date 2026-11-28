"""Explicit, offline WAL maintenance for the same four protected test nodes.

No keys are opened, no nodes are started and no histories are reconstructed.
Review is evidence, never permission. The UI uses the existing chat approval
lane for apply; the standalone CLI requires the user's explicit invocation.
"""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import re
import stat
import subprocess
import time
import uuid

from backend import gg_local_testnet as control
from backend import gg_consensus as native
from backend import gg_native_pipe_lifecycle as pipes
from backend.platform_files import NOFOLLOW, is_link, secure_open, atomic_replace, owned_by_current_user
from backend.platform_support import file_locks

SCHEMA='gg.local-testnet.storage-review.v1'
MAX_CACHE=1024**2
MAX_SECONDS=300
MAX_TRANSIENT_BYTES=32*1024**2
_HEX=re.compile(r'[0-9a-f]{64}')


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()


def _digest(value):return hashlib.sha256(_canonical(value)).hexdigest()


def _paths(root):
    tag=hashlib.sha256(os.fsencode(str(root))).hexdigest()[:24]
    directory=root.parent/'local-testnet-storage'/tag
    return directory,directory/'review.json',directory/'cancel.json'


def _safe_directory(path):
    if (not path.is_absolute() or any(is_link(p) for p in (path,*path.parents))
            or not path.is_dir() or not owned_by_current_user(path)):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_PATH')


def _write(path,value):
    raw=_canonical(value)
    if len(raw)>MAX_CACHE:raise ValueError('GG_LOCAL_TESTNET_STORAGE_PLAN_LIMIT')
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    _safe_directory(path.parent)
    if is_link(path) or path.exists() and path.stat().st_nlink!=1:
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_PATH')
    temporary=path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    try:
        with os.fdopen(secure_open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|NOFOLLOW,0o600),'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        atomic_replace(temporary,path)
    finally:temporary.unlink(missing_ok=True)


def _read(root):
    directory,path,_=_paths(root)
    if any(is_link(p) for p in (directory,*directory.parents)):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_PATH')
    if not path.exists():raise FileNotFoundError(path)
    _safe_directory(directory)
    record=control.read_json(path,MAX_CACHE)
    review=record.get('review')
    if (set(record)-{'review','review_sha256','result'} or not isinstance(review,dict)
            or review.get('schema')!=SCHEMA or review.get('root')!=str(root)
            or record.get('review_sha256')!=_digest(review)
            or not isinstance(review.get('plans'),list) or len(review['plans'])!=4
            or type(review.get('generation')) is not int
            or type(review.get('archive_eligible_bytes')) is not int
            or review['archive_eligible_bytes']<0):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_PLAN')
    return record


class _Leases:
    """Retain all exact lock handles if an owned reviewer cannot retire yet."""
    def __init__(self):
        import threading
        self._lock=threading.RLock();self._closed=False;self._failed=False;self.files=[]
    def acquire(self,path,*,size=None):
        _safe_directory(path.parent)
        descriptor=secure_open(path,os.O_RDWR|NOFOLLOW,deny_delete=True)
        try:
            info=os.fstat(descriptor)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or size is not None and info.st_size!=size):
                raise ValueError('GG_LOCAL_TESTNET_STORAGE_LOCK')
            file_locks.flock(descriptor,file_locks.LOCK_EX|file_locks.LOCK_NB)
        except BaseException:os.close(descriptor);raise
        self.files.append(descriptor)
    def close(self):
        with self._lock:
            failure=None
            while self.files:
                descriptor=self.files[-1]
                try:file_locks.flock(descriptor,file_locks.LOCK_UN)
                except OSError as error:failure=failure or error
                try:os.close(descriptor)
                finally:self.files.pop()
            self._closed=True
            if failure:raise failure


@contextmanager
def _stopped(root,expected_generation=None):
    # Retire only the previous exact owned reviewer before attempting its locks.
    with pipes.WAL_REVIEW.operation():pass
    leases=_Leases()
    try:
        _safe_directory(root)
        leases.acquire(root/'control.lock')
        leases.acquire(root/'helper.lock')
        if control.live_owner(root) is not None:
            raise ValueError('GG_LOCAL_TESTNET_STORAGE_BUSY')
        if expected_generation is not None and expected_generation!=control.generation(root):
            raise ValueError('GG_LOCAL_TESTNET_STORAGE_SOURCE_CHANGED')
        for index in range(4):
            profile=root/'data/goldgoblins/consensus-validators'/('LocalVote'+chr(65+index))
            leases.acquire(profile/'owner.lock',size=1)
        yield leases
    except BlockingIOError:raise ValueError('GG_LOCAL_TESTNET_STORAGE_BUSY') from None
    except pipes.NativePipeStopPending as error:
        if error.transferred(leases):leases=None
        raise
    finally:
        if leases is not None:leases.close()


def _topology(root):
    # Only source/public validation methods are used: no constructor, profiles,
    # secret decryption, runtime, network or environment rebinding.
    from backend.gg_local_testnet_worker import LocalTestnetEngine
    reader=LocalTestnetEngine.__new__(LocalTestnetEngine);reader.root=root
    reader._load()
    manifest=reader._manifest
    return manifest,hashlib.sha256((root/'topology.json').read_bytes()).hexdigest()


def _tool():
    tools=native._tools_directory();binary=native._installed_binary(tools)
    stamp=native._validate_binary_at(tools,binary)
    receipt=json.loads((tools/'build-manifest.json').read_text(encoding='utf-8'))
    binding={k:receipt[k] for k in ('source_sha256','binary_sha256')}
    return tools,binary,stamp,binding


def _native_review(path,anchor,tool,leases,deadline,cancelled=lambda:False):
    tools,binary,stamp,_=tool
    info=binary.stat()
    if (info.st_size,info.st_mtime_ns)!=stamp:
        raise ValueError('GG_CONSENSUS_BINARY_CHANGED')
    seconds=min(60,deadline-time.monotonic())
    if seconds<=0:raise ValueError('GG_LOCAL_TESTNET_STORAGE_TIMEOUT')
    request=dict(schema='gg.consensus.wal-review-request.v1',root=str(path),genesis_hash=anchor)
    environment=native._environment();environment.update(GOMEMLIMIT='96MiB',GOMAXPROCS='1')
    try:
        with pipes.WAL_REVIEW.operation(owners=(leases,),close_on_pending=(leases,)) as slot:
            process=subprocess.Popen([str(binary),'consensus-wal-review'],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=tools,env=environment,
                creationflags=native.native_pipe_creation_flags())
            slot.attach(process)
            slot.lease=native.contain(process)
            first=True
            end=time.monotonic()+seconds
            while True:
                if cancelled():raise ValueError('GG_LOCAL_TESTNET_STORAGE_CANCELLED')
                remaining=end-time.monotonic()
                if remaining<=0:raise subprocess.TimeoutExpired(process.args,seconds)
                try:
                    output,_=process.communicate(input=_canonical(request) if first else None,
                        timeout=min(.2,remaining))
                    break
                except subprocess.TimeoutExpired:
                    first=False
            if len(output)>256*1024:
                raise ValueError('GG_LOCAL_TESTNET_STORAGE_REVIEW_FAILED')
            if process.returncode:
                try:code=json.loads(output).get('error','')
                except (ValueError,AttributeError):code=''
                if type(code) is str and re.fullmatch(r'GG_WAL_REVIEW_[A-Z_]{1,100}',code):
                    raise ValueError(code)
                raise ValueError('GG_LOCAL_TESTNET_STORAGE_REVIEW_FAILED')
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_REVIEW_FAILED') from None
    value=json.loads(output)
    if (not isinstance(value,dict) or value.get('schema')!='gg.consensus.wal-review.v1'
            or value.get('root')!=str(path) or value.get('genesis_hash')!=anchor
            or not _HEX.fullmatch(str(value.get('plan_sha256','')))):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_REVIEW_FAILED')
    from backend.gg_consensus_wal_archive import validate_review
    validate_review(value)
    return value


def _summary(record):
    review=record['review'];result=record.get('result') or {}
    return dict(schema=SCHEMA,state=result.get('state','REVIEWED'),nodes=4,
        plan_available=result.get('state')!='COMPLETE' and review['archive_eligible_bytes']>0,
        archive_eligible_bytes=review['archive_eligible_bytes'],seconds_limit=MAX_SECONDS,
        max_transient_bytes=MAX_TRANSIENT_BYTES,readonly=not bool(result),
        result=result)


def summary(root=None):
    root=control._root(root)
    try:return _summary(_read(root))
    except (OSError,ValueError,KeyError,TypeError):
        return dict(schema=SCHEMA,state='NOT_REVIEWED',plan_available=False)


def review(root=None,*,expected_generation=None):
    root=control._root(root);deadline=time.monotonic()+MAX_SECONDS
    cancellation=_cancel_marker(root)
    def cancelled():return _cancel_marker(root)!=cancellation or time.monotonic()>=deadline
    with _stopped(root,expected_generation) as leases:
        topology,revision=_topology(root);tool=_tool()
        try:
            previous=_read(root)
            if previous.get('result',{}).get('state') in ('APPLYING','INCOMPLETE'):
                return _summary(previous)  # Preserve the exact recoverable operation.
        except FileNotFoundError:pass
        plans=[]
        for index in range(4):
            path=root/'data/goldgoblins/consensus-validators'/('LocalVote'+chr(65+index))/'native'
            plans.append(_native_review(path,topology['genesis_hash'],tool,leases,deadline,cancelled))
        body=dict(schema=SCHEMA,root=str(root),generation=control.generation(root),
            topology_sha256=revision,genesis_hash=topology['genesis_hash'],tool=tool[3],plans=plans,
            archive_eligible_bytes=sum(p['archive_eligible_bytes'] for p in plans))
        record=dict(review=body,review_sha256=_digest(body))
        _write(_paths(root)[1],record)
        return _summary(record)


def approval(root=None):
    root=control._root(root);record=_read(root);body=record['review']
    if body['generation']!=control.generation(root) or body['topology_sha256']!=hashlib.sha256((root/'topology.json').read_bytes()).hexdigest():
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_SOURCE_CHANGED')
    if record.get('result',{}).get('state')=='COMPLETE' or body['archive_eligible_bytes']<=0:
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_NOTHING_TO_ARCHIVE')
    return dict(summary=(f"Komprimera den granskade avslutade konsensusloggen för fyra stoppade lokala testnoder "
        f"({body['archive_eligible_bytes']/1024**2:.1f} MiB ingående loggdata). Högst 300 sekunder; "
        "förlustfria verifierade arkiv, högst 32 MiB extra filutrymme åt gången. Samma genesis, signerade original, "
        "SDK-databaser och signeringstillstånd bevaras. Ingen nodstart eller betalning."),
        context=dict(object_id='local.dagoblin.storage_apply',sha256=record['review_sha256'],
            source_path='(local-dagoblin-storage)',provenance='EXACT_LOCAL_TESTNET_STORAGE_OPERATION'))


def cancel(root=None):
    root=control._root(root)
    _write(_paths(root)[2],dict(schema=SCHEMA,nonce=uuid.uuid4().hex))
    return dict(schema=SCHEMA,state='CANCEL_REQUESTED')


def _cancel_marker(root):
    path=_paths(root)[2]
    if not path.exists():
        if is_link(path):raise ValueError('GG_LOCAL_TESTNET_STORAGE_PATH')
        return ''
    value=control.read_json(path,8192)
    if (set(value)!={'schema','nonce'} or value['schema']!=SCHEMA
            or not isinstance(value['nonce'],str) or not re.fullmatch('[0-9a-f]{32}',value['nonce'])):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_CANCEL')
    return value['nonce']


def apply(root=None,*,expected_generation=None,review_sha256=None):
    from backend import gg_consensus_wal_archive as archive
    import shutil
    root=control._root(root);deadline=time.monotonic()+MAX_SECONDS
    # An explicit CLI invocation selects its review now. A queued UI action
    # instead carries the exact review selected by its approved chat request.
    if review_sha256 is None:review_sha256=_read(root)['review_sha256']
    if type(review_sha256) is not str or not _HEX.fullmatch(review_sha256):
        raise ValueError('GG_LOCAL_TESTNET_STORAGE_PLAN')
    cancellation=_cancel_marker(root)
    with _stopped(root,expected_generation) as leases:
        record=_read(root)
        if record['review_sha256']!=review_sha256:
            raise ValueError('GG_LOCAL_TESTNET_STORAGE_SOURCE_CHANGED')
        body=record['review'];topology,revision=_topology(root);tool=_tool()
        if (body['generation']!=control.generation(root) or body['topology_sha256']!=revision
                or body['genesis_hash']!=topology['genesis_hash'] or body['tool']!=tool[3]):
            raise ValueError('GG_LOCAL_TESTNET_STORAGE_SOURCE_CHANGED')
        for index,plan in enumerate(body['plans']):
            expected=root/'data/goldgoblins/consensus-validators'/('LocalVote'+chr(65+index))/'native'
            if plan['root']!=str(expected) or plan['genesis_hash']!=body['genesis_hash']:
                raise ValueError('GG_LOCAL_TESTNET_STORAGE_SOURCE_CHANGED')
        directory,path,cancel_path=_paths(root)
        def cancelled():return _cancel_marker(root)!=cancellation or time.monotonic()>=deadline
        def budget(*_args,**_kwargs):
            if cancelled():raise ValueError('GG_LOCAL_TESTNET_STORAGE_CANCELLED')
            if shutil.disk_usage(root).free<10*1024**3:
                raise ValueError('GG_LOCAL_TESTNET_DISK_SPACE')
        record['result']=dict(state='APPLYING');_write(path,record)
        outcomes=[]
        try:
            for plan in body['plans']:
                budget()
                outcome=archive.apply(plan,revalidate=lambda p=plan:
                    _native_review(Path(p['root']),body['genesis_hash'],tool,leases,deadline,cancelled),
                    cancelled=cancelled,check_budget=budget)
                outcomes.append(outcome)
                if outcome.get('state') not in ('COMPLETE','NOTHING_TO_ARCHIVE'):break
            complete=len(outcomes)==4 and all(v.get('state') in ('COMPLETE','NOTHING_TO_ARCHIVE') for v in outcomes)
            record['result']=dict(state='COMPLETE' if complete else 'INCOMPLETE',nodes=len(outcomes),outcomes=outcomes)
        except BaseException:
            record['result']=dict(state='INCOMPLETE',nodes=len(outcomes),outcomes=outcomes)
            _write(path,record)
            raise
        _write(path,record)
        return _summary(record)
