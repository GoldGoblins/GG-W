"""File-bound pause/stop decisions; data files never grant execution authority."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

SCHEMA='gg.flow-control-decision.v1'
MAX_BYTES=32768
_ID=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_SHA=re.compile(r'^[a-f0-9]{64}$')


def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def target_revision(store,run):
    return hashlib.sha256(encoded(dict(run_id=run['id'],generation=run['generation'],
        request=run['request'],config=run['config'],scope=run['scope'],expires=run['expires'],
        state=run['state'],plan=store.plan_digest(run['id'])))).hexdigest()


def validate(value):
    keys={'schema','decision_id','run_id','action','target_revision','prepared_at','intended_event','action_authority'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!=SCHEMA
            or not isinstance(value['run_id'],str) or not _ID.fullmatch(value['run_id'])
            or value['action'] not in ('pause','cancel')
            or not isinstance(value['target_revision'],str) or not _SHA.fullmatch(value['target_revision'])
            or type(value['prepared_at']) not in (int,float) or not math.isfinite(value['prepared_at']) or value['prepared_at']<=0
            or value['intended_event']!='CONTROL_OBSERVED' or value['action_authority']!='NONE'):
        raise ValueError('FLOW_DECISION_INVALID')
    key=hashlib.sha256(encoded({k:v for k,v in value.items() if k!='decision_id'})).hexdigest()
    if value['decision_id']!=key:raise ValueError('FLOW_DECISION_ID_CHANGED')
    return dict(value)


def prepare(store,run_id,action):
    if action not in ('pause','cancel'):raise ValueError('FLOW_DECISION_ACTION_INVALID')
    def read():
        run=store.run(run_id)
        value=dict(schema=SCHEMA,run_id=run_id,action=action,target_revision=target_revision(store,run),
            prepared_at=time.time(),intended_event='CONTROL_OBSERVED',action_authority='NONE')
        value['decision_id']=hashlib.sha256(encoded(value)).hexdigest()
        return validate(value)
    return store._tx(read)


def read_file(source):
    from backend import workbench_registry as registry
    from backend.platform_files import secure_open,NOFOLLOW,CLOEXEC,NONBLOCK
    path,metadata=registry._package_regular_path(source)
    if metadata.st_size>MAX_BYTES:raise ValueError('FLOW_DECISION_FILE_LIMIT')
    with os.fdopen(secure_open(path,os.O_RDONLY|NOFOLLOW|CLOEXEC|NONBLOCK),'rb') as stream:
        before=os.fstat(stream.fileno());raw=stream.read(MAX_BYTES+1);after=os.fstat(stream.fileno())
    identity=lambda info:(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)
    if (len(raw)>MAX_BYTES or identity(before)!=identity(after) or identity(metadata)!=identity(after)
            or identity(path.stat(follow_symlinks=False))!=identity(after)):
        raise ValueError('FLOW_DECISION_FILE_CHANGED')
    def unique(rows):
        result={}
        for key,value in rows:
            if key in result:raise ValueError('FLOW_DECISION_DUPLICATE_FIELD')
            result[key]=value
        return result
    document=validate(json.loads(raw.decode('utf-8'),object_pairs_hook=unique,
        parse_constant=lambda value:(_ for _ in ()).throw(ValueError('FLOW_DECISION_INVALID'))))
    return dict(document=document,file=dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))


def publish(destination,document):
    """Publish a new artifact; an existing or uncertain target is never replaced."""
    from backend.package_transfer import _destination,_publish_new
    from backend import workbench_registry as registry
    from backend.platform_files import secure_open,sync_directory
    target,parent_id=_destination(str(destination));raw=encoded(document)+b'\n'
    if len(raw)>1024*1024:raise ValueError('FLOW_DECISION_OUTPUT_LIMIT')
    with tempfile.TemporaryDirectory(prefix='.gg-flow-decision-',dir=target.parent) as scratch:
        pending=Path(scratch)/'decision.json'
        with os.fdopen(secure_open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        _,current=registry._package_regular_path(target.parent,directory=True)
        if (current.st_dev,current.st_ino)!=parent_id:raise ValueError('FLOW_DECISION_DESTINATION_CHANGED')
        _publish_new(pending,target)
    durability='FILE_SYNCED'
    try:sync_directory(target.parent)
    except OSError:durability='DIRECTORY_SYNC_UNCONFIRMED'
    return dict(path=str(target),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),durability=durability)


def record(store,run_id,decision_id):
    if not isinstance(decision_id,str) or not _SHA.fullmatch(decision_id):raise ValueError('FLOW_DECISION_ID_INVALID')
    row=store.db.execute('SELECT body FROM flow_control_decisions WHERE run_id=? AND decision_id=?',(run_id,decision_id)).fetchone()
    if not row:return None
    value=json.loads(row['body'])
    keys={'schema','document','file','decision_status','event_cursor','control','observation','filters_ran','action_authority'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!='gg.flow-control-decision-record.v1'
            or value['action_authority']!='NONE' or value['decision_status'] not in ('APPLIED','NO_CHANGE','STALE')
            or type(value['event_cursor']) is not int or value['event_cursor']<1
            or not isinstance(value['filters_ran'],list)
            or value['filters_ran']!=['DECISION_SCHEMA','FILE_CONTENT','EXACT_RUN','DELIVERY_ID','CURRENT_TARGET']+
                ([] if value['decision_status']=='STALE' else ['CONTROL_STATE'])):
        raise ValueError('FLOW_DECISION_RECORD_INVALID')
    document=validate(value['document'])
    if document['run_id']!=run_id or document['decision_id']!=decision_id:raise ValueError('FLOW_DECISION_RECORD_INVALID')
    source=value['file'];observation=value['observation']
    if (not isinstance(source,dict) or set(source)!={'path','bytes','sha256'}
            or not isinstance(source['path'],str) or not Path(source['path']).is_absolute() or len(source['path'])>4096
            or type(source['bytes']) is not int or not 1<=source['bytes']<=MAX_BYTES
            or not isinstance(source['sha256'],str) or not _SHA.fullmatch(source['sha256'])
            or not isinstance(observation,dict) or set(observation)!={'run_state','counts','external_effect','provider_dispatch'}
            or observation['external_effect']!='NOT_OBSERVED' or observation['provider_dispatch'] is not False
            or observation['run_state'] not in ('READY','RUNNING','PAUSED','FAILED','COMPLETED','CANCELLED')
            or not isinstance(observation['counts'],dict)
            or set(observation['counts'])-{'ready','waiting','running','completed','failed','blocked','cancelled','total'}
            or any(type(n) is not int or n<0 for n in observation['counts'].values())
            or observation['counts'].get('total')!=sum(n for key,n in observation['counts'].items() if key!='total')
            or (value['decision_status']=='APPLIED')!=(value['control'] is not None)):
        raise ValueError('FLOW_DECISION_RECORD_INVALID')
    event=store.db.execute('SELECT run_id,state,kind FROM flow_events WHERE cursor=?',(value['event_cursor'],)).fetchone()
    if not event or event['run_id']!=run_id or event['kind']!='CONTROL_DECISION_OBSERVED' or event['state']!=observation['run_state']:
        raise ValueError('FLOW_DECISION_RECORD_INVALID')
    if value['control'] is not None:
        control=store._control_body(store._json(value['control']))
        if (control['run_id']!=run_id or control['action']!=document['action']
                or control['observed']['state']!=observation['run_state'] or control['observed']['counts']!=observation['counts']):
            raise ValueError('FLOW_DECISION_RECORD_INVALID')
        linked=store.db.execute('SELECT body FROM flow_control_receipts WHERE event_cursor=? AND run_id=?',
            (control['event_cursor'],run_id)).fetchone()
        if not linked or json.loads(linked['body'])!=control:raise ValueError('FLOW_DECISION_RECORD_INVALID')
    return value


def _save(store,run,bundle,control,status,filters):
    event=store.db.execute("INSERT INTO flow_events(run_id,kind,state,reason,created) VALUES(?,'CONTROL_DECISION_OBSERVED',?,?,?)",
        (run['id'],run['state'],'DECISION_'+status,time.time()))
    value=dict(schema='gg.flow-control-decision-record.v1',document=bundle['document'],file=bundle['file'],
        decision_status=status,event_cursor=event.lastrowid,control=control,
        observation=dict(run_state=run['state'],counts=store._control_counts(run['id']),
            external_effect='NOT_OBSERVED',provider_dispatch=False),
        filters_ran=filters,action_authority='NONE')
    store.db.execute('INSERT INTO flow_control_decisions(decision_id,run_id,body) VALUES(?,?,?)',
        (bundle['document']['decision_id'],run['id'],store._json(value)))
    return value


def begin_control(store,run,action,source):
    """Read exact file and deduplicate inside the existing control transaction."""
    bundle=read_file(source);document=bundle['document']
    if document['run_id']!=run['id'] or document['action']!=action:raise ValueError('FLOW_DECISION_TARGET_INVALID')
    filters=['DECISION_SCHEMA','FILE_CONTENT','EXACT_RUN','DELIVERY_ID']
    previous=record(store,run['id'],document['decision_id'])
    if previous:
        seen=store.db.execute('SELECT duplicate_cursor FROM flow_control_decisions WHERE decision_id=?',(document['decision_id'],)).fetchone()
        if seen['duplicate_cursor'] is None:
            event=store.db.execute("INSERT INTO flow_events(run_id,kind,state,reason,created) VALUES(?,'CONTROL_DECISION_DUPLICATE',?,'ALREADY_OBSERVED',?)",
                (run['id'],run['state'],time.time()))
            store.db.execute('UPDATE flow_control_decisions SET duplicate_cursor=? WHERE decision_id=?',(event.lastrowid,document['decision_id']))
        return bundle,dict(status='DUPLICATE',filters_ran=filters,decision_record=previous,new_control=False)
    filters+=['CURRENT_TARGET']
    if document['target_revision']!=target_revision(store,run):
        previous=_save(store,run,bundle,None,'STALE',filters)
        return bundle,dict(status='STALE',filters_ran=filters,decision_record=previous,new_control=False)
    return bundle,None


def finish_control(store,run,bundle,control):
    value=_save(store,run,bundle,control,'APPLIED' if control else 'NO_CHANGE',
        ['DECISION_SCHEMA','FILE_CONTENT','EXACT_RUN','DELIVERY_ID','CURRENT_TARGET','CONTROL_STATE'])
    return dict(status=value['decision_status'],filters_ran=value['filters_ran'],decision_record=value,new_control=control is not None)


def observe(store,runtime,run_id,decision_id):
    with store._lock:
        saved=record(store,run_id,decision_id)
    current=runtime.status(run_id)
    observed_at=time.time()
    page=store.snapshot(run_id,state='COMPLETED',limit=24)
    return dict(schema='gg.flow-control-decision-observation.v1',decision_id=decision_id,
        decision_status=saved['decision_status'] if saved else 'NO_CONTROL_RECORDED',decision_record=saved,
        execution_observation=dict(observed_at=observed_at,run_state=current['run']['state'],
            reason=current['run']['reason'],counts=current['counts'],execution=current['execution']),
        partial_outcomes=[dict(job_id=job['id'],key=job['key'],state=job['state'],attempt=job['attempts'],
            result_available=bool(job['result']),open_with='detail') for job in page['jobs']],
        partial_outcomes_truncated=page['next_cursor'] is not None,partial_outcomes_observed_at=time.time(),
        observation_consistency='SEPARATE_READS',new_control=False,action_authority='NONE')
