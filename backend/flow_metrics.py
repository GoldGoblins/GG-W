"""Versioned FLOW host observations and event-derived graph timings, no effects."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import math
import re
import sqlite3
import time

DEFINITIONS='gg.flow-measurement-definitions.v1'
_USAGE_AGGREGATE='gg.flow-provider-usage-aggregate.v2'
PHASES={
    'context':'Host construction of the runtime context; not model tokenization.',
    'handoff':'Host source/input handoff preparation, including nested retrieval.',
    'retrieval':'Actual bounded host source-file read; not semantic search quality.',
    'role_packet':'Host freezing of role source/prerequisite files.',
    'cache':'Host selected-analysis cache lookup/preparation.',
    'adapter':'Host provider adapter elapsed time, including local/protocol waits; not pure model compute.',
    'tool_read':'Actual bounded host read_frozen_input call.',
    'tool_write':'Actual bounded host write_candidate attempt; a denied attempt is not a saved file.',
    'settlement':'Host ACK/usage/control handling including nested source/contract checks.',
    'verification':'Actual host handoff/response contract check, not semantic truth or arbitrary test execution.'}
_CURRENT=ContextVar('flow_measurement',default=None)
_END=('RESULT_ACCEPTED','RESULT_REJECTED','RETRY_SCHEDULED','LEASE_RECLAIMED','ATTEMPT_CANCELLED','SOURCE_CACHE_REUSED')
_TRANSITIONS=('JOB_CREATED','JOB_STATE_CHANGED','ATTEMPT_STARTED',*_END,'DEPENDENCY_BLOCKED','SOURCE_RETAINED')


def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def install(store):
    store.db.executescript('''
      CREATE TABLE IF NOT EXISTS flow_metric_attempts (
        job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,
        stage TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(job_id,attempt,stage));
      CREATE TABLE IF NOT EXISTS flow_metric_nodes (
        job_id TEXT PRIMARY KEY REFERENCES jobs(id), run_id TEXT NOT NULL REFERENCES runs(id),
        elapsed REAL, critical REAL, parent TEXT NOT NULL, path_nodes INTEGER NOT NULL,
        complete INTEGER NOT NULL, kind TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS flow_metric_run_path ON flow_metric_nodes(run_id,critical);
      CREATE INDEX IF NOT EXISTS flow_metric_event_attempt ON flow_events(job_id,attempt,cursor);
      CREATE TABLE IF NOT EXISTS flow_metric_reads (
        run_id TEXT PRIMARY KEY REFERENCES runs(id), total INTEGER NOT NULL,
        unchanged INTEGER NOT NULL, rows_read INTEGER NOT NULL, last_cursor INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS flow_metric_usage (run_id TEXT PRIMARY KEY REFERENCES runs(id),body TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS flow_metric_workloads (run_id TEXT PRIMARY KEY REFERENCES runs(id),digest TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS flow_metric_capacity (run_id TEXT PRIMARY KEY REFERENCES runs(id),peak_leases INTEGER NOT NULL);
    ''')
    # Earlier aggregates counted normalized totals and empty accounting receipts
    # as provider reports. Rebuild only those rows from immutable attempt data.
    def migrate_usage():
        for row in store.db.execute('SELECT run_id,body FROM flow_metric_usage'):
            if json.loads(row['body']).get('schema')==_USAGE_AGGREGATE:continue
            value=dict(schema=_USAGE_AGGREGATE,providers={},unverifiable_receipts=0)
            for attempt in store.db.execute('''SELECT j.provider,a.usage_body FROM flow_attempt_identity a
                    JOIN jobs j ON j.id=a.job_id WHERE j.run_id=? AND a.usage_body<>'' ''',(row['run_id'],)):
                try:receipt=store._usage_body(attempt['usage_body'])
                except ValueError:
                    value['unverifiable_receipts']+=1
                    continue
                _reduce_usage(value['providers'],attempt['provider'],receipt)
            store.db.execute('UPDATE flow_metric_usage SET body=? WHERE run_id=?',(encoded(value),row['run_id']))
    store._tx(migrate_usage)


class AttemptTrace:
    def __init__(self,store,job,run,stage):
        if stage not in ('WORKER','SETTLEMENT'):raise ValueError('FLOW_METRIC_STAGE_INVALID')
        self.store,self.job,self.run,self.stage=store,dict(job),dict(run),stage
        self.phases=[];self.aggregates={};self.truncated=False;self.stack=[]

    def __enter__(self):
        self.started=time.time();self.tick=time.monotonic();self.token=_CURRENT.set(self)
        return self

    def __exit__(self,kind,error,tb):
        self.elapsed=time.monotonic()-self.tick;self.ended=time.time();_CURRENT.reset(self.token)
        try:self.save()
        except (ValueError,TypeError,OSError,sqlite3.Error,KeyError):pass  # Optional observation cannot authorize/reject work.

    def save(self):
        def write():
            row=self.store.db.execute('SELECT attempt FROM flow_attempt_identity WHERE job_id=? AND lease_fingerprint=?',
                (self.job['id'],hashlib.sha256(self.job['lease'].encode('utf-8')).hexdigest())).fetchone()
            if row is None or row['attempt']!=self.job['attempts']:return False
            current=self.store.run(self.run['id'])
            value=dict(schema='gg.flow-host-timing.v1',definitions=DEFINITIONS,job_id=self.job['id'],attempt=self.job['attempts'],
                stage=self.stage,started_at=self.started,ended_at=self.ended,elapsed_seconds=self.elapsed,
                phases=self.phases,aggregates=self.aggregates,spans_truncated=self.truncated,
                observation_source='HOST_MONOTONIC_STOPWATCH',intervals_may_overlap=True,
                binding_fields_unchanged=all(current[key]==self.run[key] for key in ('generation','request','config','scope','expires')),
                action_authority='NONE')
            body=encoded(validate_trace(value))
            if len(body.encode('utf-8'))>65536:raise ValueError('FLOW_METRIC_LIMIT')
            return self.store.db.execute('INSERT OR IGNORE INTO flow_metric_attempts VALUES(?,?,?,?)',
                (self.job['id'],self.job['attempts'],self.stage,body)).rowcount==1
        return self.store._tx(write)


@contextmanager
def observed(phase,source):
    trace=_CURRENT.get()
    if trace is None:
        yield {};return
    if phase not in PHASES or not isinstance(source,str) or not re.fullmatch('[A-Za-z0-9._]+',source):
        raise ValueError('FLOW_METRIC_PHASE_INVALID')
    started=time.monotonic();wall=time.time();parent=trace.stack[-1] if trace.stack else None;trace.stack.append(phase)
    counters={};outcome='RETURNED';code=None
    try:yield counters
    except BaseException as error:
        outcome='RAISED';message=str(error)
        code=message if re.fullmatch('[A-Z][A-Z0-9_]{0,79}',message) else type(error).__name__
        raise
    finally:
        elapsed=time.monotonic()-started;trace.stack.pop()
        byte_count=counters.get('bytes')
        if type(byte_count) is not int or byte_count<0:byte_count=None
        group=trace.aggregates.setdefault(phase,dict(calls=0,seconds=0.0,bytes=0,byte_observations=0,raised=0))
        group['calls']+=1;group['seconds']+=elapsed;group['raised']+=outcome=='RAISED'
        if byte_count is not None:group['bytes']+=byte_count;group['byte_observations']+=1
        if len(trace.phases)<64:
            trace.phases.append(dict(phase=phase,source=source,parent_phase=parent,started_at=wall,
                elapsed_seconds=elapsed,outcome=outcome,error_code=code,bytes=byte_count))
        else:trace.truncated=True


def validate_trace(value):
    keys={'schema','definitions','job_id','attempt','stage','started_at','ended_at','elapsed_seconds','phases','aggregates',
        'spans_truncated','observation_source','intervals_may_overlap','binding_fields_unchanged','action_authority'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!='gg.flow-host-timing.v1'
            or value['definitions']!=DEFINITIONS or value['stage'] not in ('WORKER','SETTLEMENT')
            or value['observation_source']!='HOST_MONOTONIC_STOPWATCH' or value['action_authority']!='NONE'
            or value['intervals_may_overlap'] is not True or type(value['spans_truncated']) is not bool
            or type(value['binding_fields_unchanged']) is not bool or not isinstance(value['phases'],list) or len(value['phases'])>64
            or not isinstance(value['aggregates'],dict) or set(value['aggregates'])-set(PHASES)):
        raise ValueError('FLOW_METRIC_INVALID')
    for key in ('started_at','ended_at','elapsed_seconds'):
        number=value[key]
        if type(number) not in (int,float) or not 0<=number<=1e308 or not math.isfinite(number):raise ValueError('FLOW_METRIC_INVALID')
    if (not isinstance(value['job_id'],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',value['job_id'])
            or type(value['attempt']) is not int or value['attempt']<1):raise ValueError('FLOW_METRIC_INVALID')
    for row in value['phases']:
        if (not isinstance(row,dict) or set(row)!={'phase','source','parent_phase','started_at','elapsed_seconds','outcome','error_code','bytes'}
                or row['phase'] not in PHASES or row['parent_phase'] not in (None,*PHASES)
                or row['outcome'] not in ('RETURNED','RAISED') or not isinstance(row['source'],str)
                or not re.fullmatch('[A-Za-z0-9._]+',row['source'])
                or type(row['elapsed_seconds']) not in (int,float) or not 0<=row['elapsed_seconds']<=1e308
                or not math.isfinite(row['elapsed_seconds'])
                or type(row['started_at']) not in (int,float) or not 0<=row['started_at']<=1e308 or not math.isfinite(row['started_at'])
                or row['error_code'] is not None and (not isinstance(row['error_code'],str) or not re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,79}',row['error_code']))
                or row['bytes'] is not None and (type(row['bytes']) is not int or row['bytes']<0)):
            raise ValueError('FLOW_METRIC_INVALID')
    for row in value['aggregates'].values():
        if (not isinstance(row,dict) or set(row)!={'calls','seconds','bytes','byte_observations','raised'}
                or any(type(row[key]) is not int or row[key]<0 for key in ('calls','bytes','byte_observations','raised'))
                or type(row['seconds']) not in (int,float) or not 0<=row['seconds']<=1e308 or not math.isfinite(row['seconds'])):
            raise ValueError('FLOW_METRIC_INVALID')
    return value


def node_events(store,job):
    marks=','.join('?' for _ in _TRANSITIONS)
    ready=waiting=0.0;last=None;invalid=False;first=None;ended=None;attempts=0;closed=0;run_seconds=0.0;upper=0
    starts={};failures=[];failure_count=0
    for event in store.db.execute('SELECT cursor,attempt,kind,state,reason,created FROM flow_events WHERE job_id=? AND kind IN ('+marks+') ORDER BY cursor',(job['id'],*_TRANSITIONS)):
        if last is not None:
            duration=event['created']-last['created']
            if duration<0:invalid=True
            elif last['state']=='READY':ready+=duration
            elif last['state']=='WAITING':waiting+=duration
        last=dict(event)
        if event['kind']=='ATTEMPT_STARTED':
            attempts+=1;starts[event['attempt']]=event['created'];first=event['created'] if first is None else first
        elif event['kind'] in _END and event['attempt'] in starts:
            duration=event['created']-starts.pop(event['attempt']);closed+=1;ended=event['created']
            if duration<0:invalid=True
            else:run_seconds+=duration
            upper+=(event['kind']=='LEASE_RECLAIMED' or
                event['reason']=='LEASE_EXPIRED' and event['kind'] not in ('RESULT_ACCEPTED','SOURCE_CACHE_REUSED'))
            if event['reason'] and event['kind'] not in ('RESULT_ACCEPTED','SOURCE_CACHE_REUSED'):
                failure_count+=1
                if len(failures)<24:failures.append(dict(cursor=event['cursor'],attempt=event['attempt'],kind=event['kind'],code=event['reason'],source='SAVED_EVENT_NOT_SEMANTIC_VERIFICATION'))
    return dict(ready_wait_seconds=None if invalid else ready,dependency_wait_seconds=None if invalid else waiting,
        closed_attempt_seconds=None if invalid or not closed else run_seconds,attempts=attempts,closed_attempts=closed,
        open_attempts=len(starts),lease_upper_bound_intervals=upper,clock_state='INCONSISTENT' if invalid else 'WALL_CLOCK_EVENT_DERIVATION',
        first_started_at=first,last_closed_at=ended,failures=failures,failures_truncated=failure_count>len(failures),
        wait_scope='CLOSED_TRANSITION_INTERVALS_ONLY',open_state=last['state'] if last else None,
        open_since=last['created'] if last and last['state'] in ('READY','WAITING','RUNNING') else None)


def prepare_workload(store,run_id):
    run=store.run(run_id);hasher=hashlib.sha256()
    hasher.update(encoded(dict(request=run['request'],roles=run['config'].get('roles',{}),reasoning=run['config'].get('reasoning',''),
        caps={key:run['config'][key] for key in ('max_calls','max_inflight','timeout_s')})).encode('utf-8'))
    for row in store.db.execute("SELECT spec FROM jobs WHERE run_id=? AND role='worker' ORDER BY key",(run_id,)):
        spec=json.loads(row['spec']);hasher.update(encoded({key:value for key,value in spec.items() if key not in ('depends_on','prerequisites')}).encode('utf-8'))
    store.db.execute('INSERT OR REPLACE INTO flow_metric_workloads VALUES(?,?)',(run_id,hasher.hexdigest()))


def _reduce_usage(providers,name,receipt):
    usage=receipt['usage'];reported=usage['reported']
    provider=providers.setdefault(name,dict(receipts=0,reports=0,empty_receipts=0,counters={},field_reports={},
        derived_counters={},derived_field_reports={},total_sources={},states={},semantics=usage['semantics']))
    provider['receipts']+=1;provider['reports']+=bool(reported);provider['empty_receipts']+=not reported
    state=usage['state'];provider['states'][state]=provider['states'].get(state,0)+1
    origin=usage['total_source'];provider['total_sources'][origin]=provider['total_sources'].get(origin,0)+1
    for key,counter in reported.items():
        provider['counters'][key]=str(int(provider['counters'].get(key,'0'))+int(counter))
        provider['field_reports'][key]=provider['field_reports'].get(key,0)+1
    for key,counter in usage['counters'].items():
        if key in reported:continue
        provider['derived_counters'][key]=str(int(provider['derived_counters'].get(key,'0'))+int(counter))
        provider['derived_field_reports'][key]=provider['derived_field_reports'].get(key,0)+1


def record_usage(store,job,receipt):
    row=store.db.execute('SELECT body FROM flow_metric_usage WHERE run_id=?',(job['run_id'],)).fetchone()
    value=json.loads(row['body']) if row else dict(schema=_USAGE_AGGREGATE,providers={},unverifiable_receipts=0)
    _reduce_usage(value['providers'],job['provider'],receipt)
    store.db.execute('INSERT OR REPLACE INTO flow_metric_usage VALUES(?,?)',(job['run_id'],encoded(value)))


def refresh_node(store,job_id):
    job=store.job(job_id)
    if job is None:return
    events=node_events(store,job);origin=store.result_origin(job_id)
    retained=origin['kind']=='SOURCE_RETAINED';elapsed=0.0 if retained else events['closed_attempt_seconds']
    kind='RETAINED_DATA_NO_CURRENT_COMPUTATION' if retained else 'LEASE_INTERVAL_UPPER_BOUND' if events['lease_upper_bound_intervals'] else 'SAVED_EVENT_ELAPSED'
    row=store.db.execute('''SELECT COUNT(*) AS n,COUNT(m.job_id) AS measured,COALESCE(MIN(m.complete),1) AS complete
        FROM dependencies d LEFT JOIN flow_metric_nodes m ON m.job_id=d.dependency_id WHERE d.job_id=?''',(job_id,)).fetchone()
    parent=store.db.execute('''SELECT m.* FROM dependencies d JOIN flow_metric_nodes m ON m.job_id=d.dependency_id
        WHERE d.job_id=? AND m.critical IS NOT NULL ORDER BY m.critical DESC,m.job_id LIMIT 1''',(job_id,)).fetchone()
    complete=elapsed is not None and row['n']==row['measured'] and bool(row['complete']) and not events['open_attempts']
    critical=elapsed+(parent['critical'] if parent else 0) if complete else None
    store.db.execute('INSERT OR REPLACE INTO flow_metric_nodes VALUES(?,?,?,?,?,?,?,?)',
        (job_id,job['run_id'],elapsed,critical,parent['job_id'] if parent else '',1+(parent['path_nodes'] if parent else 0),int(complete),kind))


def record_status_read(store,run_id,rows):
    def write():
        cursor=store.db.execute('SELECT COALESCE(MAX(cursor),0) FROM flow_events WHERE run_id=?',(run_id,)).fetchone()[0]
        store.db.execute('''INSERT INTO flow_metric_reads VALUES(?,1,0,?,?) ON CONFLICT(run_id) DO UPDATE SET
            total=total+1,unchanged=unchanged+CASE WHEN last_cursor=excluded.last_cursor THEN 1 ELSE 0 END,
            rows_read=rows_read+excluded.rows_read,last_cursor=excluded.last_cursor''',(run_id,rows,cursor))
    store._tx(write)


def job_view(store,job):
    with store._lock:
        rows=store.db.execute('SELECT body FROM flow_metric_attempts WHERE job_id=? ORDER BY attempt DESC,stage LIMIT 32',(job['id'],)).fetchall()
        traces=[validate_trace(json.loads(row['body'])) for row in rows]
        events=node_events(store,job)
        checks=store.dependencies(job['id'],limit=24)
        handoff=(job.get('result') or {}).get('handoff_receipt') if 'handoff_contract' in job else None
    return dict(schema='gg.flow-node-measurements.v1',definitions=DEFINITIONS,events=events,host_intervals=traces,
        interval_limit=32,intervals_truncated=job['attempts']*2>len(rows),
        checks=[dict(job_id=row['id'],key=row['key'],attempt=row['attempts'],source='SAVED_PREREQUISITE_CONTRACT',requirement=row['requirement'],verification=row['verification']) for row in checks['jobs']],
        checks_truncated=checks['next_cursor'] is not None,
        local_source_retrieval_scope='OBSERVED_BOUNDED_PUBLIC_LOCAL_SOURCE_CAPTURES_ONLY',
        data_revision=dict(state='SOURCE_REVISION_AT_ACCEPTANCE_ONLY' if isinstance(handoff,dict) and handoff.get('check_status')=='PASSED' else 'UNKNOWN',
            observed_at=handoff.get('accepted_at') if isinstance(handoff,dict) else None,current_external_freshness='UNKNOWN'),
        external_tools=dict(state='NOT_OBSERVED',seconds=None),model_compute=dict(state='NOT_OBSERVED',seconds=None),
        source_relevance='NOT_ASSESSED',answer_correctness='NOT_ASSESSED',action_authority='NONE')


def run_view(store,run,execution):
    with store._lock:
        counts=store.db.execute('''SELECT COUNT(*) AS total,
            SUM(CASE WHEN state='COMPLETED' AND attempts>0 AND COALESCE(json_extract(result,'$.flow_origin.kind'),'')<>'SOURCE_CACHE_REUSED' THEN 1 ELSE 0 END) AS accepted,
            SUM(CASE WHEN state='COMPLETED' AND attempts=0 THEN 1 ELSE 0 END) AS retained,
            SUM(CASE WHEN state='COMPLETED' AND json_extract(result,'$.flow_origin.kind')='SOURCE_CACHE_REUSED' THEN 1 ELSE 0 END) AS cached,
            SUM(CASE WHEN state='COMPLETED' AND attempts>0 AND json_type(spec,'$.handoff_contract')='object'
                AND json_extract(result,'$.handoff_receipt.check_status')='PASSED'
                AND EXISTS(SELECT 1 FROM flow_handoff_context h WHERE h.job_id=jobs.id AND h.attempt=jobs.attempts) THEN 1 ELSE 0 END) AS checked,
            SUM(CASE WHEN attempts>1 THEN attempts-1 ELSE 0 END) AS retries FROM jobs WHERE run_id=?''',(run['id'],)).fetchone()
        reads=store.db.execute('SELECT * FROM flow_metric_reads WHERE run_id=?',(run['id'],)).fetchone()
        end=store.db.execute('''SELECT m.*,j.key FROM flow_metric_nodes m JOIN jobs j ON j.id=m.job_id
            WHERE m.run_id=? AND j.state IN ('COMPLETED','FAILED','CANCELLED') AND m.critical IS NOT NULL
            ORDER BY critical DESC,job_id LIMIT 1''',(run['id'],)).fetchone()
        path=[];current=end
        while current is not None and len(path)<24:
            path.append(dict(job_id=current['job_id'],key=current['key'],node_seconds=current['elapsed'],kind=current['kind']))
            current=store.db.execute('SELECT m.*,j.key FROM flow_metric_nodes m JOIN jobs j ON j.id=m.job_id WHERE m.job_id=?',(current['parent'],)).fetchone() if current['parent'] else None
        missing=store.db.execute('SELECT COUNT(*) FROM jobs j LEFT JOIN flow_metric_nodes m ON m.job_id=j.id WHERE j.run_id=? AND (m.job_id IS NULL OR m.complete=0)',(run['id'],)).fetchone()[0]
        path.reverse()
        usage=store.db.execute('SELECT body FROM flow_metric_usage WHERE run_id=?',(run['id'],)).fetchone()
        workload=store.db.execute('SELECT digest FROM flow_metric_workloads WHERE run_id=?',(run['id'],)).fetchone()
        capacity=store.db.execute('SELECT peak_leases FROM flow_metric_capacity WHERE run_id=?',(run['id'],)).fetchone()
        span=store.db.execute("SELECT MIN(CASE WHEN kind='ATTEMPT_STARTED' THEN created END) AS first,MAX(CASE WHEN kind IN ('RESULT_ACCEPTED','RESULT_REJECTED','RETRY_SCHEDULED','LEASE_RECLAIMED','ATTEMPT_CANCELLED','SOURCE_CACHE_REUSED') THEN created END) AS last FROM flow_events WHERE run_id=?",(run['id'],)).fetchone()
        satisfied=store.db.execute("SELECT COUNT(*) FROM dependencies d JOIN jobs j ON j.id=d.job_id WHERE j.run_id=? AND json_extract(d.receipt,'$.state')='SATISFIED'",(run['id'],)).fetchone()[0]
        transfers=store.db.execute("""SELECT COALESCE(SUM(json_array_length(result,'$.handoff_receipt.inputs')),0) FROM jobs
            WHERE run_id=? AND state='COMPLETED' AND attempts>0 AND json_type(spec,'$.handoff_contract')='object'
            AND EXISTS(SELECT 1 FROM flow_handoff_context h WHERE h.job_id=jobs.id AND h.attempt=jobs.attempts)""",(run['id'],)).fetchone()[0]
        usage_value=json.loads(usage['body']) if usage else {}
        providers=usage_value.get('providers',{})
        provider_reports=sum(provider['reports'] for provider in providers.values())
    return dict(schema='gg.flow-run-measurements.v1',definitions=DEFINITIONS,
        basis='HOST_OBSERVATIONS_AND_SAVED_EVENTS_PROVIDER_REPORTS_SEPARATE',
        workload_digest=workload['digest'] if workload else None,
        workload_definition='Saved task/worker specs and fixed call/concurrency/timeout caps; dependency topology and retry policy excluded deliberately. Compare displayed policies separately.',
        policy={key:run['config'].get(key) for key in ('max_calls','max_inflight','timeout_s','deadline_s','retries','reasoning')},
        completed_current_results=counts['accepted'] or 0,retained_rows_not_new_computation=counts['retained'] or 0,
        accepted_result_scope='CURRENT_RUN_NON_CACHE_RESULTS_INCLUDING_BEFORE_RESTART',
        cached_results_not_provider_execution=counts['cached'] or 0,actual_handoff_contract_checks=counts['checked'] or 0,
        dispatches=run['calls'],retries=counts['retries'] or 0,
        observed_dispatch_span_seconds=span['last']-span['first'] if span['last'] is not None and span['first'] is not None and span['last']>=span['first'] else None,
        observed_span_definition='Saved first claim to last closed attempt wall-clock event; includes pauses/retry waits, not pure model runtime.',
        satisfied_prerequisite_contracts=satisfied,
        accepted_handoff_transfers=transfers,handoff_definition='Exact accepted incoming artifact revisions delivered by host-frozen handoff; not proof of semantic comprehension.',
        status_reads=dict(total=reads['total'],unchanged_event_watermark=reads['unchanged'],rows_read=reads['rows_read']) if reads else dict(total=0,unchanged_event_watermark=0,rows_read=0),
        read_definition='One public service status projection. Empty means unchanged saved work-event watermark since previous projection; rows read are never accepted computations.',
        capacity=dict(configured=run['config']['max_inflight'],peak_admitted_leases=capacity['peak_leases'] if capacity else None,
            observed_peak=execution.get('peak_inflight') if execution.get('capacity_reason')!='NOT_ACTIVE_RUN' else None,
            current_resource_cap=execution.get('capacity') if execution.get('capacity_reason')!='NOT_ACTIVE_RUN' else None,
            source='SAVED_CONFIG_SAVED_PEAK_LEASE_ADMISSION_AND_CURRENT_INSTANCE_LAST_RESOURCE_SAMPLE'),
        critical_path=dict(state='COMPLETE_OBSERVED_GRAPH' if not missing and run['state']=='COMPLETED' else 'PARTIAL_OBSERVED_GRAPH' if end else 'UNKNOWN',
            seconds=end['critical'] if end else None,nodes=end['path_nodes'] if end else None,path=path,path_truncated=current is not None,
            definition='Longest dependency path weighted by closed claim-to-state-transition wall-clock intervals; excludes READY/prerequisite waiting, reported separately. All lease-expiry intervals are upper bounds, retained rows have zero current execution. Not model compute or an observed causal scheduling chain.'),
        monetary_cost=dict(state='UNKNOWN',amount=None,currency=None,source='NO_VERIFIED_PRICE_OR_INVOICE'),
        provider_reported_usage=dict(state='OBSERVED_REPORTS_ONLY' if provider_reports else 'NOT_OBSERVED',
            provenance='UNTRUSTED_PROVIDER_REPORTED',providers=providers,reports=provider_reports,
            receipts=sum(provider['receipts'] for provider in providers.values()),reduction=_USAGE_AGGREGATE,
            unverifiable_receipts=usage_value.get('unverifiable_receipts',0),
            derived_provenance='HOST_DERIVED_FROM_REPORTED_COUNTERS',
            coverage='VALIDATED_SAVED_ATTEMPT_RECEIPTS_FOR_RUN',money_estimated=False),
        model_compute=dict(state='NOT_OBSERVED',seconds=None),source_relevance='NOT_ASSESSED',answer_correctness='NOT_ASSESSED',
        action_authority='NONE')
