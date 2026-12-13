"""FLOW outcome declarations, native contributions and unapproved plan revisions.

These are saved task data. A review, tool label or source sentence never grants
execution authority or independently proves that a person's goal was achieved.
"""
from __future__ import annotations

import hashlib
import json
import re
import time


def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(value):return hashlib.sha256(encoded(value).encode('utf-8')).hexdigest()


def full_reference(run_id,record='task',record_id='',source_path=()):
    return dict(action='outcomes',run_id=run_id,record=record,record_id=str(record_id),source_path=list(source_path))


class _PublicProjection(dict):
    """Only host-created previews may be reused as bounded child projections."""


def public_projection(value,reference,*,byte_limit=256*1024):
    """Byte-bounded display data only; never feed previews back into execution.

    Keep every field and scalar state. Long text has an explicit source record
    and can be reopened in revision-bound chunks through the existing reader.
    Already bounded child projections retain their own source references.
    """
    def clipped(text,cap):
        if len(encoded(text).encode('utf-8'))<=cap:return text
        lo,hi=0,len(text)
        while lo<hi:
            mid=(lo+hi+1)//2
            if len(encoded(text[:mid]).encode('utf-8'))<=cap:lo=mid
            else:hi=mid-1
        return text[:lo]
    for cap in (8192,4096,2048,1024):
        cuts=[];nested=[]
        def walk(item,path=()):
            if isinstance(item,dict):
                if path and isinstance(item,_PublicProjection):
                    if item['projection'].get('truncated'):nested.append(list(path))
                    return item
                return {k:walk(v,(*path,k)) for k,v in item.items()}
            if isinstance(item,list):return [walk(v,(*path,i)) for i,v in enumerate(item)]
            if not isinstance(item,str):return item
            preview=clipped(item,cap)
            if preview!=item:
                cuts.append(dict(path=list(path),original_utf8_bytes=len(item.encode('utf-8')),
                    preview_utf8_bytes=len(preview.encode('utf-8')),full_data=reference(path)))
            return preview
        result=walk(value)
        result['projection']=dict(schema='gg.flow-public-projection.v1',text_is_preview=bool(cuts or nested),
            truncated=bool(cuts or nested),truncations=cuts,nested_projection_paths=nested,byte_limit=byte_limit,
            full_data=reference(()),full_read='outcomes --record RECORD --record-id ID --offset CURSOR --record-revision REVISION',
            execution_inputs_unchanged=True)
        if len(encoded(result).encode('utf-8'))<=byte_limit:return _PublicProjection(result)
    raise ValueError('FLOW_PUBLIC_VIEW_LIMIT')


def validate_read(payload):
    record=payload.get('record');identity=payload.get('record_id','');offset=payload.get('offset',0)
    expected=payload.get('record_revision')
    if (record not in ('task','review','revision','job','review-index','revision-index')
            or not isinstance(identity,str) or len(identity)>128 or type(offset) is not int or not 0<=offset<2**63
            or expected is not None and (not isinstance(expected,str) or not re.fullmatch('[a-f0-9]{64}',expected))
            or offset and expected is None):raise ValueError('FLOW_OUTCOME_READ_INVALID')
    if record in ('review','review-index','revision-index') and identity and (not identity.isdecimal() or int(identity)>=2**63):raise ValueError('FLOW_OUTCOME_READ_INVALID')
    return record,identity,offset,expected


def read_record(store,run,payload):
    """Allowlisted saved data, never SQL/path/auth access. Cursor is characters."""
    record,identity,offset,expected=validate_read(payload)
    with store._lock:
        if record=='task':
            if identity:raise ValueError('FLOW_OUTCOME_READ_INVALID')
            metadata=run['scope'].get('work_report')
            if metadata is not None:metadata=dict(task_owner=metadata['owner'],**{k:v for k,v in metadata.items() if k!='owner'})
            value=dict(request=run['request'],work_report=metadata,outcome_contract=run['scope'].get('outcome_contract'))
        elif record=='review':
            if not identity.isdecimal():raise ValueError('FLOW_OUTCOME_READ_INVALID')
            row=store.db.execute('SELECT body FROM flow_outcome_reviews WHERE run_id=? AND id=?',(run['id'],int(identity))).fetchone()
            if not row:raise ValueError('FLOW_OUTCOME_RECORD_UNKNOWN')
            value=json.loads(row['body'])
        elif record=='revision':
            row=store.db.execute('SELECT body FROM flow_task_revisions WHERE run_id=? AND (source_run=? OR run_id=?)',(identity,run['id'],run['id'])).fetchone()
            if not row:raise ValueError('FLOW_OUTCOME_RECORD_UNKNOWN')
            value=json.loads(row['body'])
        elif record=='job':
            job=store.job(identity)
            if not job or job['run_id']!=run['id']:raise ValueError('FLOW_OUTCOME_RECORD_UNKNOWN')
            value={k:job[k] for k in ('id','key','role','stage','prompt','result') if k in job}
            from backend.flow_handoff import public_view as handoff_view
            from backend.flow_role_inputs import public_view as role_view
            value.update(handoff=handoff_view(store,job),role_io=role_view(store,job))
        else:
            if identity and not identity.isdecimal():raise ValueError('FLOW_OUTCOME_READ_INVALID')
            after=int(identity or 0)
            if record=='review-index':
                rows=store.db.execute('SELECT id AS cursor,id AS record_id FROM flow_outcome_reviews WHERE run_id=? AND id>? ORDER BY id LIMIT 25',(run['id'],after)).fetchall()
            else:
                rows=store.db.execute('SELECT rowid AS cursor,run_id AS record_id FROM flow_task_revisions WHERE source_run=? AND rowid>? ORDER BY rowid LIMIT 25',(run['id'],after)).fetchall()
            value=dict(records=[dict(cursor=r['cursor'],record_id=str(r['record_id'])) for r in rows[:24]],
                next_record_cursor=str(rows[23]['cursor']) if len(rows)>24 else None,records_truncated=len(rows)>24)
        # The chunk is a string, so apply the normal public field filter before
        # serializing it; otherwise nested private keys could evade IPC filtering.
        from backend.flow_operator import _public
        value=_public(value);revision=digest(value);source=encoded(value)
    if expected is not None and revision!=expected:raise ValueError('FLOW_OUTCOME_RECORD_CHANGED')
    if offset>len(source):raise ValueError('FLOW_OUTCOME_READ_INVALID')
    # Bound the whole encoded chunk, including escapes and cursor/header bytes.
    # Leave room for the ordinary host's status/capability routing envelope.
    total_bytes=len(source.encode('utf-8'))
    def chunk(end):
        return dict(schema='gg.flow-outcome-record-chunk.v1',run_id=run['id'],record=record,record_id=identity,
            record_revision=revision,offset=offset,text=source[offset:end],next_cursor=end if end<len(source) else None,
            eof=end==len(source),truncated=end<len(source),total_characters=len(source),total_utf8_bytes=total_bytes,
            byte_limit=16384,reserved_envelope_bytes=1024,cursor_unit='UNICODE_CHARACTERS',format='PUBLIC_RECORD_JSON',action_authority='NONE')
    lo,hi=offset,min(len(source),offset+16384)
    while lo<hi:
        mid=(lo+hi+1)//2
        if len(encoded(chunk(mid)).encode('utf-8'))<=15360:lo=mid
        else:hi=mid-1
    return chunk(lo)


def text(value,limit=4096,empty=False):
    if not isinstance(value,str) or len(value)>limit or (not empty and not value.strip()):raise ValueError('FLOW_OUTCOME_INVALID')
    from backend.research_workbench import _redact
    return _redact(value.strip())


def install(store):
    store.db.executescript('''
        CREATE TABLE IF NOT EXISTS flow_outcome_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL REFERENCES runs(id),body TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS flow_outcome_run ON flow_outcome_reviews(run_id,id);
        CREATE TABLE IF NOT EXISTS flow_task_revisions (
            run_id TEXT PRIMARY KEY REFERENCES runs(id),source_run TEXT NOT NULL REFERENCES runs(id),body TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS flow_task_revision_source ON flow_task_revisions(source_run);
        CREATE TABLE IF NOT EXISTS flow_stale_steps (
            job_id TEXT PRIMARY KEY REFERENCES jobs(id),body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS flow_tool_observations (
            event_cursor INTEGER PRIMARY KEY REFERENCES flow_events(cursor),body TEXT NOT NULL);
    ''')


def validate_contract(value):
    if value is None:return None
    if (not isinstance(value,dict) or set(value)!={'schema','delivery_kind','requirements'}
            or value['schema']!='gg.flow-outcome-contract.v1'
            or value['delivery_kind'] not in ('DRAFT_INSTRUCTION','LOCAL_PROPOSAL','ANALYSIS','GENERIC')
            or not isinstance(value['requirements'],list) or len(value['requirements'])>32):raise ValueError('FLOW_OUTCOME_CONTRACT_INVALID')
    rows=[]
    for row in value['requirements']:
        if (not isinstance(row,dict) or set(row)-{'id','text','job_key','check','file'}
                or not {'id','text','job_key','check'}<=set(row)
                or row.get('check') not in ('HANDOFF_ACCEPTED','RESPONSE_VALID','SAVED_CANDIDATE_FILE')):raise ValueError('FLOW_OUTCOME_CONTRACT_INVALID')
        item={key:text(row[key],2048 if key=='text' else 200) for key in ('id','text','job_key','check')}
        if not re.fullmatch('[A-Za-z0-9._:-]{1,100}',item['id']):raise ValueError('FLOW_OUTCOME_CONTRACT_INVALID')
        if item['check']=='SAVED_CANDIDATE_FILE':item['file']=text(row.get('file'),200)
        elif 'file' in row:raise ValueError('FLOW_OUTCOME_CONTRACT_INVALID')
        rows.append(item)
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('FLOW_OUTCOME_CONTRACT_INVALID')
    return dict(schema=value['schema'],delivery_kind=value['delivery_kind'],requirements=rows)


def task_revision(store,run):
    plan=run['scope'].get('plan_digest') if run['scope'].get('sealed') and not run['config'].get('pipeline') else None
    successor=store.db.execute('SELECT run_id FROM flow_task_revisions WHERE source_run=? ORDER BY rowid DESC LIMIT 1',(run['id'],)).fetchone()
    return digest(dict(request=run['request'],generation=run['generation'],config=run['config'],
        plan=plan or store.plan_digest(run['id']),work_report=run['scope'].get('work_report'),outcome_contract=run['scope'].get('outcome_contract'),
        expires=run['expires'],authority_context_revision=digest({key:run['scope'].get(key) for key in ('binding','mode','operator_client','parent_id','operation_revision')}),
        successor=successor['run_id'] if successor else None))


def assessment_revision(store,run):
    cursor=store.db.execute('SELECT COALESCE(MAX(cursor),0) FROM flow_events WHERE run_id=?',(run['id'],)).fetchone()[0]
    review=store.db.execute('SELECT COALESCE(MAX(id),0) FROM flow_outcome_reviews WHERE run_id=?',(run['id'],)).fetchone()[0]
    return digest(dict(task=task_revision(store,run),cursor=cursor,review=review))


def _reference(job):
    return dict(run_id=job['run_id'],job_id=job['id'],attempt=job['attempts'],key=job['key'],role=job['role'],
        result_revision=digest(job['result']),open_with='detail')


def work_view(store,run):
    contract=validate_contract(run['scope'].get('outcome_contract'));checks=[];candidates=[]
    with store._lock:
        for requirement in (contract or {}).get('requirements',[]):
            row=store.db.execute('SELECT * FROM jobs WHERE run_id=? AND key=?',(run['id'],requirement['job_key'])).fetchone()
            job=store._job(row) if row else None;passed=False;state='NOT_OBSERVED';source='NO_NATIVE_OBSERVATION'
            if job:
                kind=requirement['check']
                if kind=='RESPONSE_VALID' and 'response_contract' in job:
                    from backend.flow_response_contracts import view
                    observation=view(job);passed=observation['format_state']=='VALID'
                    source='HOST_SAVED_RESPONSE_VALIDATION' if passed else 'SAVED_FAILURE_STATE_NO_NEW_PROBE'
                elif kind=='HANDOFF_ACCEPTED' and 'handoff_contract' in job:
                    saved=store.db.execute('SELECT 1 FROM flow_handoff_context WHERE job_id=? AND attempt=?',(job['id'],job['attempts'])).fetchone()
                    passed=bool(saved and job['state']=='COMPLETED' and job['result'].get('handoff_receipt',{}).get('check_status')=='PASSED')
                    source='HOST_FROZEN_HANDOFF_ACCEPTANCE'
                elif kind=='SAVED_CANDIDATE_FILE' and 'role_contract' in job:
                    from backend.flow_role_inputs import public_view
                    record=public_view(store,job).get('record') or {}
                    passed=any(r['name']==requirement['file'] for r in record.get('candidate_outputs',[]))
                    source='HOST_SAVED_UNAPPLIED_CANDIDATE_BYTES'
                state='PASSED' if passed else 'FAILED' if job['state'] in ('COMPLETED','FAILED','BLOCKED','CANCELLED') else 'NOT_OBSERVED'
            check=dict(requirement,state=state,source=source,evidence=_reference(job) if job else None,semantic_goal_verified=False)
            checks.append(check)
            if state=='FAILED':candidates.append(dict(kind='REQUIREMENT_FAILURE',requirement_id=requirement['id'],
                description='Pröva åter det konkreta kravet: '+requirement['text'],evidence=check['evidence'],
                source='OBSERVED_REQUIREMENT_CHECK',status='PROPOSED',action_authority='NONE'))
        reviews=store.db.execute('SELECT id,body FROM flow_outcome_reviews WHERE run_id=? ORDER BY id DESC LIMIT 7',(run['id'],)).fetchall()
        history=[dict(id=row['id'],**json.loads(row['body'])) for row in reviews[:6]];latest=history[0] if history else None
        accepted=store.db.execute("SELECT COUNT(*) FROM jobs WHERE run_id=? AND state='COMPLETED'",(run['id'],)).fetchone()[0]
        delivered=store.db.execute("SELECT COUNT(*) FROM jobs WHERE run_id=? AND state='COMPLETED' AND json_type(result,'$.output') IS NOT NULL AND json_extract(result,'$.output') NOT IN ('{}','[]','', 'null')",(run['id'],)).fetchone()[0]
        files=store.db.execute('''SELECT COALESCE(SUM(json_array_length(r.body,'$.candidate_outputs')),0),
            COALESCE(SUM(json_array_length(r.body,'$.missing_output_files')),0)
            FROM flow_role_io r JOIN jobs j ON j.id=r.job_id WHERE j.run_id=?''',(run['id'],)).fetchone()
        counts={r['state']:r['n'] for r in store.db.execute('SELECT state,COUNT(*) n FROM jobs WHERE run_id=? GROUP BY state',(run['id'],))}
        link=store.db.execute('SELECT body FROM flow_task_revisions WHERE run_id=?',(run['id'],)).fetchone()
        previous=store.db.execute('SELECT run_id,body FROM flow_task_revisions WHERE source_run=? ORDER BY rowid DESC LIMIT 25',(run['id'],)).fetchall()
        version=task_revision(store,run);review_version=assessment_revision(store,run)
    kind=(contract or {}).get('delivery_kind','GENERIC')
    delivery=('DRAFT' if kind=='DRAFT_INSTRUCTION' else 'PARTIAL' if files[1] or (files[0] or delivered) and (counts.get('FAILED') or counts.get('BLOCKED') or counts.get('CANCELLED'))
        else 'OBSERVABLE_RESULT' if delivered or files[0] else 'EMPTY_RESULT' if accepted else 'NOT_OBSERVED')
    for review in history:
        if review.get('interaction_error'):
            full_requirement=next((r['text'] for r in (contract or {}).get('requirements',[]) if r['id']==review.get('requirement_id')),
                (run['scope'].get('work_report') or {}).get('end_condition') or run['request'])
            candidates.append(dict(kind='INTERACTION_ERROR',description=review['interaction_error'],requirement_id=review.get('requirement_id',''),
                requirement_text=full_requirement[:2048],requirement_truncated=len(full_requirement)>2048,
                full_requirement_source='SAVED_OUTCOME_CONTRACT_OR_WORK_REPORT_GOAL',
                source='DECLARED_INTERFACE_REVIEW',review_id=review['id'],evidence=review['evidence'],status='PROPOSED',action_authority='NONE'))
    result=dict(schema='gg.flow-outcome-view.v1',task_revision=version,assessment_revision=review_version,
        checks=checks,check_state='NOT_CONFIGURED' if not checks else 'PASSED' if all(r['state']=='PASSED' for r in checks) else 'NOT_OBSERVED' if all(r['state']=='NOT_OBSERVED' for r in checks) else 'INCOMPLETE_OR_FAILED',
        execution_state=run['state'],observed_outcome='PARTIAL' if delivery=='PARTIAL' else 'FAILED' if run['state']=='FAILED' else delivery,
        delivery=dict(state=delivery,kind=kind,saved_results=accepted,observable_results=delivered,saved_candidate_files=files[0],
            missing_candidate_files=files[1],application_state='NOT_PROVEN',semantic_correctness='NOT_VERIFIED'),
        declared_review=latest,review_history=history,review_history_limit=6,reviews_truncated=len(reviews)>6,
        goal_assessment=latest['goal_assessment'] if latest else 'NOT_EVALUATED',
        remaining_goal=latest['remaining_goal'] if latest else run['request'],goal_verified=False,
        decision_state='AWAITING_CURRENT_CHAT_DECISION',source_text_is_decision=False,review_identity='DECLARED_NOT_AUTHENTICATED',
        improvement_candidates=candidates[:32],candidates_truncated=len(candidates)>32 or len(reviews)>6,
        revision_origin=json.loads(link['body']) if link else None,
        successor_versions=[dict(run_id=r['run_id'],**{k:v for k,v in json.loads(r['body']).items() if k!='source_request'}) for r in previous[:24]],
        successor_versions_truncated=len(previous)>24,
        action_authority='NONE')
    def reference(path):
        if path and path[0]=='declared_review' and latest:
            return full_reference(run['id'],'review',latest['id'],path[1:])
        if len(path)>1 and path[0]=='review_history':
            return full_reference(run['id'],'review',history[path[1]]['id'],path[2:])
        if path and path[0]=='remaining_goal':
            return full_reference(run['id'],'review',latest['id'],('remaining_goal',)) if latest else full_reference(run['id'],source_path=('request',))
        if path and path[0]=='revision_origin':return full_reference(run['id'],'revision',run['id'],path[1:])
        if len(path)>1 and path[0]=='successor_versions':return full_reference(run['id'],'revision',previous[path[1]]['run_id'],path[2:])
        if len(path)>1 and path[0]=='checks':return full_reference(run['id'],source_path=('outcome_contract','requirements',path[1],*path[2:]))
        if len(path)>1 and path[0]=='improvement_candidates':
            row=candidates[path[1]]
            if row.get('review_id'):return full_reference(run['id'],'review',row['review_id'])
        return full_reference(run['id'])
    return public_projection(result,reference)


def validate_review(payload):
    allowed={'expected_revision','outcome','goal_assessment','remaining_goal','requirement_id','interaction_error','note','evidence_jobs'}
    if not isinstance(payload,dict) or set(payload)-allowed:raise ValueError('FLOW_OUTCOME_INVALID')
    if not isinstance(payload.get('expected_revision'),str) or not re.fullmatch('[a-f0-9]{64}',payload['expected_revision']):raise ValueError('FLOW_OUTCOME_INVALID')
    if payload.get('outcome') not in ('EMPTY_INPUT','LOOP','PARTIAL','WRONG_DELIVERY','DRAFT','DELIVERY_READY','FAILED','UNASSESSED'):
        raise ValueError('FLOW_OUTCOME_INVALID')
    if payload.get('goal_assessment') not in ('UNKNOWN','DECLARED_MET','DECLARED_NOT_MET'):raise ValueError('FLOW_OUTCOME_INVALID')
    remaining=text(payload.get('remaining_goal'),8000,empty=payload['goal_assessment']=='DECLARED_MET')
    evidence=payload.get('evidence_jobs',[])
    if not isinstance(evidence,list) or len(evidence)>24 or any(not isinstance(v,str) for v in evidence):raise ValueError('FLOW_OUTCOME_INVALID')
    return dict(payload,remaining_goal=remaining,evidence_jobs=evidence)


def record_review(store,run_id,payload,*,expected_client=None):
    payload=validate_review(payload)
    remaining=payload['remaining_goal'];evidence=payload['evidence_jobs']
    def save():
        run=store.run(run_id)
        if expected_client is not None and run['scope'].get('operator_client')!=expected_client:raise ValueError('FLOW_OPERATOR_RUN_NOT_OWNED')
        if payload.get('expected_revision')!=assessment_revision(store,run):raise ValueError('FLOW_OUTCOME_CHANGED')
        refs=[]
        for job_id in evidence:
            job=store.job(job_id)
            if not job or job['run_id']!=run_id:raise ValueError('FLOW_JOB_UNKNOWN')
            refs.append(_reference(job))
        requirement=text(payload.get('requirement_id',''),100,empty=True)
        if requirement and requirement not in {r['id'] for r in (validate_contract(run['scope'].get('outcome_contract')) or {}).get('requirements',[])}:
            raise ValueError('FLOW_OUTCOME_REQUIREMENT_UNKNOWN')
        body=dict(schema='gg.flow-declared-outcome.v1',task_revision=task_revision(store,run),outcome=payload['outcome'],
            goal_assessment=payload['goal_assessment'],remaining_goal=remaining,requirement_id=requirement,
            interaction_error=text(payload.get('interaction_error',''),4096,empty=True),note=text(payload.get('note',''),4096,empty=True),
            evidence=refs,provenance='EXPLICIT_INTERFACE_DECLARATION',identity_verified=False,goal_verified=False,
            action_authority='NONE',recorded_at=time.time())
        store.db.execute('INSERT INTO flow_outcome_reviews(run_id,body) VALUES(?,?)',(run_id,encoded(body)))
        return body
    return store._tx(save)


def revise(store,source_run,expected_revision,request,jobs,config,work_report,contract,*,expected_client=None):
    """One SQLite transaction retains old versions and invalidates executable use."""
    contract=validate_contract(contract)
    def change():
        source=store.run(source_run)
        if expected_client is not None and source['scope'].get('operator_client')!=expected_client:raise ValueError('FLOW_OPERATOR_RUN_NOT_OWNED')
        if task_revision(store,source)!=expected_revision:raise ValueError('FLOW_TASK_REVISION_CHANGED')
        if store.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND state='RUNNING' LIMIT 1",(source_run,)).fetchone():raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        target=store.create_run(request,dict(config,pipeline=False),{})
        for offset in range(0,len(jobs),1024):store.add_jobs(target,jobs[offset:offset+1024])
        goal_changed=(request!=source['request'] or work_report!=source['scope'].get('work_report') or contract!=source['scope'].get('outcome_contract'))
        seed="SELECT id FROM jobs WHERE run_id=?" if goal_changed else """SELECT old.id FROM jobs old LEFT JOIN jobs new
            ON new.run_id=? AND new.key=old.key WHERE old.run_id=? AND
            (old.role<>'worker' OR new.id IS NULL OR old.spec<>new.spec)"""
        args=(source_run,) if goal_changed else (target,source_run)
        affected=store.db.execute('''WITH RECURSIVE affected(id) AS ('''+seed+'''
            UNION SELECT d.job_id FROM dependencies d JOIN affected a ON d.dependency_id=a.id)
            SELECT j.* FROM jobs j JOIN affected a ON a.id=j.id WHERE j.state IN ('READY','WAITING','BLOCKED')''',args)
        changed_count=0
        for row in affected:
            body=dict(schema='gg.flow-stale-step.v1',source_run=source_run,source_revision=expected_revision,target_run=target,
                previous_state=row['state'],previous_error=row['error'],previous_spec_revision=digest(json.loads(row['spec'])),
                reason='GOAL_CHANGED' if goal_changed else 'PLAN_DEPENDENCY_CHANGED',action_authority='NONE')
            store.db.execute('INSERT OR REPLACE INTO flow_stale_steps VALUES(?,?)',(row['id'],encoded(body)))
            store.db.execute("UPDATE jobs SET state='CANCELLED',error='STALE_TASK_REVISION' WHERE id=?",(row['id'],))
            from backend.flow_metrics import refresh_node
            refresh_node(store,row['id']);changed_count+=1
        origin=dict(source_run=source_run,source_revision=expected_revision,source_request=source['request'],
            stale_pending_steps=changed_count,goal_changed=goal_changed,old_results='OPEN_WITH_EXISTING_DETAIL',
            input_policy='OLD_ANALYSIS_REFERENCE_ONLY_REQUIRES_CURRENT_DECISION',inherited_authority=False,created_at=time.time())
        store.db.execute('INSERT INTO flow_task_revisions VALUES(?,?,?)',(target,source_run,encoded(origin)))
        store.queue_cleanup(source_run,source['scope'])
        source_scope={k:v for k,v in source['scope'].items() if k in ('plan_digest','sealed','work_report','outcome_contract','operator_client','revision_origin')}
        source_scope['retired_by_revision']=target
        store.bind_scope(source_run,source_scope)
        if source['state'] not in ('COMPLETED','FAILED','CANCELLED'):store.control(source_run,'pause',reason='STALE_TASK_REVISION')
        new_scope=dict(revision_origin=origin)
        if work_report is not None:new_scope['work_report']=work_report
        if contract is not None:new_scope['outcome_contract']=contract
        if source['scope'].get('operator_client'):new_scope['operator_client']=source['scope']['operator_client']
        store.bind_scope(target,new_scope)
        return target
    return store._tx(change)


def tool_call(store,job,context_revision,name,resource,input_revision,output_revision,state,error=''):
    if name not in ('read_frozen_input','write_candidate'):raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
    def save():
        identity=store.db.execute('SELECT attempt FROM flow_attempt_identity WHERE job_id=? AND lease_fingerprint=?',
            (job['id'],hashlib.sha256(job['lease'].encode()).hexdigest())).fetchone()
        if not identity:return
        body=dict(schema='gg.flow-native-tool.v1',tool=name,role=job['role'],resource=resource,
            context_revision=context_revision,spec_revision=digest(json.loads(job['spec'])),input_revision=input_revision,
            output_revision=output_revision,state=state,error_code=store._history_reason(error),
            contribution='FROZEN_READ' if state=='RETURNED' and name=='read_frozen_input' else 'UNAPPLIED_CANDIDATE_WRITE' if state=='RETURNED' else 'NO_COMPLETED_TOOL_RESULT',
            source='HOST_ROLE_API',action_authority='NONE')
        validate_tool(body)
        current=store.job(job['id'])
        cursor=store.db.execute('INSERT INTO flow_events(run_id,job_id,attempt,kind,state,reason,created) VALUES(?,?,?,?,?,?,?)',
            (job['run_id'],job['id'],identity['attempt'],'NATIVE_TOOL_OBSERVED',current['state'],body['error_code'],time.time())).lastrowid
        store.db.execute('INSERT INTO flow_tool_observations VALUES(?,?)',(cursor,encoded(body)))
    store._tx(save)


def validate_tool(value):
    keys={'schema','tool','role','resource','context_revision','spec_revision','input_revision','output_revision','state','error_code','contribution','source','action_authority'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!='gg.flow-native-tool.v1'
            or value['tool'] not in ('read_frozen_input','write_candidate') or value['role'] not in ('planner','worker','reviewer','integrator')
            or value['source']!='HOST_ROLE_API' or value['action_authority']!='NONE'
            or value['state'] not in ('RETURNED','DENIED','FAILED') or not isinstance(value['resource'],str) or len(value['resource'])>200
            or not isinstance(value['error_code'],str) or len(value['error_code'])>80
            or value['contribution'] not in ('FROZEN_READ','UNAPPLIED_CANDIDATE_WRITE','NO_COMPLETED_TOOL_RESULT')):raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
    for key in ('context_revision','spec_revision','input_revision','output_revision'):
        if value[key] is None and key in ('input_revision','output_revision'):continue
        if not isinstance(value[key],str) or not re.fullmatch('[a-f0-9]{64}',value[key]):raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
    expected='FROZEN_READ' if value['tool']=='read_frozen_input' else 'UNAPPLIED_CANDIDATE_WRITE'
    if value['state']=='RETURNED':
        if value['input_revision'] is None or value['output_revision'] is None or value['error_code'] or value['contribution']!=expected:
            raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
    elif value['output_revision'] is not None or not value['error_code'] or value['contribution']!='NO_COMPLETED_TOOL_RESULT':
        raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
    return value


def contribution_view(store,job):
    with store._lock:
        rows=store.db.execute('''SELECT e.cursor,e.attempt,t.body FROM flow_events e JOIN flow_tool_observations t ON t.event_cursor=e.cursor
            WHERE e.job_id=? ORDER BY e.cursor DESC LIMIT 25''',(job['id'],)).fetchall()
        counts=[dict(tool=r['tool'],state=r['state'],calls=r['n']) for r in store.db.execute('''
            SELECT json_extract(t.body,'$.tool') tool,json_extract(t.body,'$.state') state,COUNT(*) n
            FROM flow_events e JOIN flow_tool_observations t ON t.event_cursor=e.cursor WHERE e.job_id=? GROUP BY tool,state''',(job['id'],))]
    return dict(schema='gg.flow-step-contributions.v1',role=job['role'],stage=job['stage'],
        spec_revision=digest(json.loads(job['spec'])),saved_result=_reference(job) if job.get('result') else None,
        native_calls=[dict(cursor=r['cursor'],attempt=r['attempt'],**validate_tool(json.loads(r['body']))) for r in rows[:24]],
        native_call_counts=counts,calls_truncated=len(rows)>24,full_history='events',
        unavailable=job.get('error') in ('PROVIDER_UNAVAILABLE','FLOW_PROVIDER_UNAVAILABLE'),
        declared_tools_executed=False,external_effects='NOT_PROVEN',action_authority='NONE')
