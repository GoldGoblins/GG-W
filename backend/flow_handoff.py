"""Opt-in, version-bound FLOW handoffs; source/structure checks grant no effects."""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path
import re
import time

SCHEMA='gg.flow-handoff-contract.v1'
CHECK='SOURCE_REVISION_AND_INPUT_CONTRACT'
MAX_SOURCE=1024*1024
HASH=re.compile('[a-f0-9]{64}')


class HandoffError(ValueError):
    pass


def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def digest(value):return hashlib.sha256(encoded(value)).hexdigest()


def _text(value,limit):
    return isinstance(value,str) and 2<len(value.strip())<=limit and '\x00' not in value


def source_ref(value):
    keys={'path','source_sha256','start_line','end_line'}
    if (not isinstance(value,dict) or set(value)!=keys or not isinstance(value['source_sha256'],str)
            or not HASH.fullmatch(value['source_sha256']) or type(value['start_line']) is not int
            or type(value['end_line']) is not int or not 1<=value['start_line']<=value['end_line']
            or value['end_line']-value['start_line']>39):raise HandoffError('HANDOFF_SOURCE_REFERENCE_INVALID')
    from backend.workbench_registry import _PackageReader
    reader=object.__new__(_PackageReader);reader.root=Path('/')
    try:reader._path(value['path'])
    except (ValueError,TypeError):raise HandoffError('HANDOFF_SOURCE_REFERENCE_INVALID') from None
    return dict(value)


def validate(value,role='worker'):
    keys={'schema','kind','sources','done_when','next_action','remaining_work','require_sources','require_review'}
    if (not isinstance(value,dict) or set(value) not in (keys,keys|{'reflection'}) or value['schema']!=SCHEMA
            or value['kind'] not in ('DRAFT','NOTE','REVIEWED_ARTIFACT','FINAL')
            or role not in ('worker','reviewer','integrator')
            or value['kind']=='REVIEWED_ARTIFACT' and role!='reviewer'
            or value['kind']=='FINAL' and role!='integrator'
            or not isinstance(value['sources'],list) or len(value['sources'])>8
            or not _text(value['done_when'],1000) or not _text(value['next_action'],1000)
            or not isinstance(value['remaining_work'],list) or len(value['remaining_work'])>8
            or any(not _text(item,500) for item in value['remaining_work'])
            or type(value['require_sources']) is not bool or type(value['require_review']) is not bool):
        raise HandoffError('HANDOFF_CONTRACT_INVALID')
    sources=[]
    for row in value['sources']:
        if not isinstance(row,dict) or set(row)!={'kind',*{'path','source_sha256','start_line','end_line'}} or row['kind'] not in ('RAW_SOURCE','DRAFT','CHECKLIST','REVIEWED_ARTIFACT'):
            raise HandoffError('HANDOFF_CONTRACT_INVALID')
        sources.append(dict(source_ref({k:v for k,v in row.items() if k!='kind'}),kind=row['kind']))
    if len({encoded(row) for row in sources})!=len(sources):raise HandoffError('HANDOFF_CONTRACT_INVALID')
    result=dict(value,sources=sources)
    if 'reflection' in value:result['reflection']=reflection_contract(value['reflection'])
    return json.loads(encoded(result))


def reflection_contract(value):
    keys={'schema','observations','previous_revision','corrections','started_at','compare_at'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!='gg.flow-reflection-contract.v1'
            or type(value['started_at']) is not int or not 0<value['started_at']<10**11
            or type(value['compare_at']) is not int or value['compare_at']!=value['started_at']+30*86400
            or not isinstance(value['observations'],list) or not 1<=len(value['observations'])<=8
            or not isinstance(value['corrections'],list) or len(value['corrections'])>8):
        raise HandoffError('HANDOFF_REFLECTION_INVALID')
    ids=set()
    for row in value['observations']:
        if (not isinstance(row,dict) or set(row)!={'id','text','source_ref'} or not isinstance(row['id'],str)
                or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,60}',row['id']) or row['id'] in ids
                or not _text(row['text'],600)):raise HandoffError('HANDOFF_REFLECTION_INVALID')
        source_ref(row['source_ref']);ids.add(row['id'])
    previous=value['previous_revision']
    if previous is not None and (not isinstance(previous,dict) or set(previous)!={'run_id','job_id','revision_sha256'}
            or any(not isinstance(previous[key],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',previous[key]) for key in ('run_id','job_id'))
            or not isinstance(previous['revision_sha256'],str) or not HASH.fullmatch(previous['revision_sha256'])):
        raise HandoffError('HANDOFF_REFLECTION_INVALID')
    seen=set()
    for row in value['corrections']:
        if (not isinstance(row,dict) or set(row)!={'interpretation_id','text'} or not isinstance(row['interpretation_id'],str)
                or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,60}',row['interpretation_id'])
                or row['interpretation_id'] in seen or not _text(row['text'],1000) or previous is None):
            raise HandoffError('HANDOFF_REFLECTION_INVALID')
        seen.add(row['interpretation_id'])
    return json.loads(encoded(value))


def _reflection_context(store,run,contract,sources):
    reflection=contract.get('reflection')
    if reflection is None:return None
    allowed=[{k:v for k,v in row.items() if k in ('path','source_sha256','start_line','end_line')} for row in sources]
    if any(row['source_ref'] not in allowed for row in reflection['observations']):raise HandoffError('HANDOFF_REFLECTION_SOURCE_INVALID')
    previous=reflection['previous_revision']
    if previous is None:return None
    job=store.job(previous['job_id'])
    if job is None or job['run_id']!=previous['run_id'] or job['state']!='COMPLETED':raise HandoffError('HANDOFF_REFLECTION_REVISION_INVALID')
    prior=store.run(job['run_id'])
    if (Path(prior['config']['workspace']).resolve()!=Path(run['config']['workspace']).resolve()
            or prior['scope'].get('operator_client')!=run['scope'].get('operator_client')):
        raise HandoffError('HANDOFF_REFLECTION_NOT_OWNED')
    receipt=_accepted(store,job)
    if receipt['revision_sha256']!=previous['revision_sha256'] or 'reflection' not in receipt:raise HandoffError('HANDOFF_REFLECTION_REVISION_INVALID')
    _same_reflection_window(reflection,receipt['reflection']['contract'])
    ids={row['id'] for row in receipt['reflection']['interpretations']}
    if any(row['interpretation_id'] not in ids for row in reflection['corrections']):raise HandoffError('HANDOFF_REFLECTION_CORRECTION_INVALID')
    corrected={row['interpretation_id'] for row in reflection['corrections']}
    return dict(revision=previous,interpretations=[row for row in receipt['reflection']['interpretations'] if row['id'] in corrected],
        started_at=receipt['reflection']['contract']['started_at'],compare_at=receipt['reflection']['contract']['compare_at'])


def _same_reflection_window(reflection,previous):
    if any(reflection[key]!=previous[key] for key in ('started_at','compare_at')):
        raise HandoffError('HANDOFF_REFLECTION_WINDOW_DRIFT')


def validate_known_reflection_window(store,contract):
    """Reject date drift before creating a normal imported run or any claim.

    Unknown/stale references retain their existing preparation/ACK rejection;
    this early guard only compares an exactly identified accepted reflection.
    """
    reflection=contract.get('reflection');previous=reflection.get('previous_revision') if reflection else None
    if previous is None:return
    with store._lock:
        job=store.job(previous['job_id'])
        if job is None or job['run_id']!=previous['run_id'] or job['state']!='COMPLETED':return
        receipt=_accepted(store,job)
        if receipt['revision_sha256']!=previous['revision_sha256'] or 'reflection' not in receipt:return
        _same_reflection_window(reflection,receipt['reflection']['contract'])


def _sources(workspace,declared):
    from backend.workbench_registry import _PackageReader
    from backend.research_workbench import _redact
    reader=_PackageReader(Path(workspace),max_file=MAX_SOURCE,max_bytes=8*MAX_SOURCE,max_files=8)
    output=[]
    for row in declared:
        from backend.flow_metrics import observed
        try:
            with observed('retrieval','backend.flow_handoff._sources') as observation:
                raw,ref=reader.read_bytes(row['path']);observation['bytes']=len(raw)
            lines=raw.decode('utf-8-sig').splitlines()
        except (ValueError,OSError,UnicodeError):raise HandoffError('HANDOFF_REQUIRED_SOURCE_MISSING') from None
        if ref['source_sha256']!=row['source_sha256']:raise HandoffError('HANDOFF_REQUIRED_SOURCE_REVISION')
        if row['end_line']>len(lines):raise HandoffError('HANDOFF_REQUIRED_SOURCE_POSITION')
        span='\n'.join(lines[row['start_line']-1:row['end_line']]);snippet=span[:1600];clean=_redact(snippet)
        output.append(dict(row,span_sha256=hashlib.sha256(span.encode('utf-8')).hexdigest(),
            excerpt=clean,excerpt_truncated=len(span)>len(snippet),excerpt_redacted=clean!=snippet))
    return output


def _accepted(store,job):
    result=job.get('result') or {};value=result.get('handoff_receipt') if isinstance(result,dict) else None
    if not isinstance(value,dict) or value.get('schema')!='gg.flow-handoff-receipt.v1':
        raise HandoffError('HANDOFF_VERIFICATION_MISSING')
    core={key:item for key,item in value.items() if key!='revision_sha256'}
    origin=store.result_origin(job['id'])
    identity=(job['run_id'],job['id'],job['attempts'])
    if origin['kind']=='SOURCE_RETAINED':
        raw=store.db.execute('SELECT result FROM jobs WHERE id=?',(job['id'],)).fetchone()['result']
        if hashlib.sha256(raw.encode('utf-8')).hexdigest()!=origin['result_digest']:raise HandoffError('HANDOFF_INPUT_REVISION_INVALID')
        identity=(origin['evidence_run'],origin['evidence_job'],origin['evidence_attempt'])
    if (value.get('revision_sha256')!=digest(core) or value.get('output_sha256')!=digest(result.get('output'))
            or (value.get('run_id'),value.get('job_id'),value.get('attempt'))!=identity
            or value.get('contract')!=job.get('handoff_contract')
            or value.get('source_write_authority')!='NONE'):
        raise HandoffError('HANDOFF_INPUT_REVISION_INVALID')
    return value


def context_for(store,job,run):
    contract=validate(job['handoff_contract'],job['role'])
    sources=_sources(run['config']['workspace'],contract['sources']);inputs=[]
    declared=[dict(done_when=contract['done_when'],remaining_work=contract['remaining_work'])]
    dependencies=store.dependencies(job['id'],limit=24)
    if dependencies['next_cursor'] is not None:raise HandoffError('HANDOFF_CONTEXT_LIMIT')
    review=False
    for row in dependencies['jobs']:
        if row['state']!='COMPLETED':raise HandoffError('HANDOFF_VERIFICATION_MISSING')
        receipt=_accepted(store,row)
        for constraint in receipt.get('declared_constraints',[dict(done_when=receipt['contract']['done_when'],remaining_work=receipt['contract']['remaining_work'])]):
            if constraint not in declared:declared.append(constraint)
        review=review or row['role']=='reviewer' and row['result']['output'].get('verdict')=='APPROVE'
        inputs.append(dict(run_id=row['run_id'],job_id=row['id'],key=row['key'],role=row['role'],
            attempt=row['attempts'],kind=receipt['contract']['kind'],revision_sha256=receipt['revision_sha256'],origin=store.result_origin(row['id'])))
        for source in receipt['sources']:
            if source not in sources:sources.append(source)
    if contract['require_review'] and not review:raise HandoffError('HANDOFF_VERIFICATION_MISSING')
    if contract['require_sources'] and not sources:raise HandoffError('HANDOFF_REQUIRED_SOURCE_MISSING')
    if len(sources)>32 or len(declared)>32:raise HandoffError('HANDOFF_CONTEXT_LIMIT')
    prior_reflection=_reflection_context(store,run,contract,sources)
    # Validate inherited original bytes again: a prior acceptance cannot make
    # a disappeared or changed mandatory source current for a later step.
    unique={encoded({k:v for k,v in row.items() if k in ('path','source_sha256','start_line','end_line','kind')}):row for row in sources}
    for offset in range(0,len(unique),8):
        _sources(run['config']['workspace'],[json.loads(item) for item in list(unique)[offset:offset+8]])
    value=dict(schema='gg.flow-handoff-context.v1',task=run['request'],contract=contract,
        sources=sources,inputs=inputs,declared_constraints=declared,required_check=CHECK,
        authority='NONE',verification_kind='ACTUAL_SOURCE_REVISIONS_AND_ACCEPTED_INPUT_CONTRACTS_ONLY')
    if prior_reflection is not None:value['previous_reflection']=prior_reflection
    if len(encoded(value))>18000:raise HandoffError('HANDOFF_CONTEXT_LIMIT')
    return value


class PreparedHandoff:
    def __init__(self,store,job,run):
        self.store,self.job,self.run=store,dict(job),dict(run)
        self.context=context_for(store,job,run)
        self.context_sha256=digest(self.context)
        self.runtime_context_bytes=None
        self.required_error='';self._presence_at=0

    def sources_present(self):
        """Cheap no-follow metadata checks; exact bytes are checked at ACK."""
        if self.required_error:return False
        if time.monotonic()<self._presence_at:return True
        self._presence_at=time.monotonic()+.25
        from backend.workbench_registry import _PackageReader
        try:
            reader=_PackageReader(Path(self.run['config']['workspace']),max_file=MAX_SOURCE,max_bytes=MAX_SOURCE,max_files=1)
            for name in {row['path'] for row in self.context['sources']}:
                entry=reader.resource(name)
                if entry['status']!='PRESENT' or entry['kind']!='FILE':
                    self.required_error='HANDOFF_REQUIRED_SOURCE_MISSING';return False
        except (ValueError,OSError):
            self.required_error='HANDOFF_REQUIRED_SOURCE_MISSING';return False
        return True

    def record(self):
        def write():
            current=self.store.job(self.job['id'])
            if (current is None or current['state']!='RUNNING' or current['lease']!=self.job['lease']
                    or current['attempts']!=self.job['attempts'] or current['lease_until']<=time.time()
                    or not self.store._ack_run_current(current,self.run)):return False
            self.store.db.execute('INSERT INTO flow_handoff_context(job_id,attempt,context,created,metrics) VALUES(?,?,?,?,?)',
                (self.job['id'],self.job['attempts'],encoded(self.context).decode('utf-8'),time.time(),
                    encoded(dict(runtime_context_utf8_bytes=self.runtime_context_bytes)).decode('utf-8')))
            return True
        if not self.store._tx(write):raise HandoffError('HANDOFF_CONTEXT_CHANGED')

    def observe_request(self,request):
        def write():
            job=self.store.job(self.job['id'])
            if (job is None or job['state']!='RUNNING' or job['lease']!=self.job['lease']
                    or job['attempts']!=self.job['attempts'] or job['lease_until']<=time.time()
                    or not self.store._ack_run_current(job,self.run)):raise HandoffError('HANDOFF_CONTEXT_CHANGED')
            row=self.store.db.execute('SELECT metrics FROM flow_handoff_context WHERE job_id=? AND attempt=?',
                (job['id'],job['attempts'])).fetchone()
            if row is None:raise HandoffError('HANDOFF_NATIVE_INPUT_REQUIRED')
            metrics=json.loads(row['metrics']);metrics['native_request_utf8_bytes']=len(request.encode('utf-8'))
            self.store.db.execute('UPDATE flow_handoff_context SET metrics=? WHERE job_id=? AND attempt=?',
                (encoded(metrics).decode('utf-8'),job['id'],job['attempts']))
        self.store._tx(write)


def output_schema(base,context):
    value=json.loads(encoded(base));refs=[{k:v for k,v in source.items() if k in ('path','source_sha256','start_line','end_line')} for source in context['sources']]
    ref=dict(type='object',properties=dict(path=dict(type='string'),source_sha256=dict(type='string'),
        start_line=dict(type='integer'),end_line=dict(type='integer')),required=['path','source_sha256','start_line','end_line'],additionalProperties=False)
    body=dict(type='object',properties=dict(note=dict(type='string',minLength=3,maxLength=4000),
        decision=dict(type='string',minLength=3,maxLength=2000),next_action=dict(type='string',minLength=3,maxLength=1000),
        remaining_work=dict(type='array',maxItems=8,items=dict(type='string',minLength=3,maxLength=500)),
        source_refs=dict(type='array',maxItems=32,items=ref),
        input_revisions=dict(type='array',maxItems=24,items=dict(type='string'))),
        required=['note','decision','next_action','remaining_work','source_refs','input_revisions'],additionalProperties=False)
    if refs:body['properties']['source_refs']['items']['enum']=refs
    if 'reflection' in context['contract']:
        ids=[row['id'] for row in context['contract']['reflection']['observations']]
        observation_ids=dict(type='array',minItems=1,maxItems=8,items=dict(type='string',enum=ids))
        interpretation=dict(type='object',properties=dict(id=dict(type='string'),kind=dict(type='string',enum=['RECURRING_PATTERN','HYPOTHESIS']),
            text=dict(type='string',minLength=3,maxLength=1000),observation_ids=observation_ids),required=['id','kind','text','observation_ids'],additionalProperties=False)
        proposal=dict(type='object',properties=dict(category=dict(type='string',enum=['STOP','HANDOFF','KEEP','ONLY_ME']),
            day_start=dict(type='integer',minimum=1,maximum=30),day_end=dict(type='integer',minimum=1,maximum=30),
            text=dict(type='string',minLength=3,maxLength=1000),observation_ids=observation_ids),
            required=['category','day_start','day_end','text','observation_ids'],additionalProperties=False)
        correction=dict(type='object',properties=dict(interpretation_id=dict(type='string'),text=dict(type='string')),
            required=['interpretation_id','text'],additionalProperties=False)
        body['properties']['reflection']=dict(type='object',properties=dict(interpretations=dict(type='array',minItems=1,maxItems=8,items=interpretation),
            questions=dict(type='array',minItems=5,maxItems=5,items=dict(type='string',minLength=3,maxLength=500)),
            thirty_day_plan=dict(type='array',minItems=4,maxItems=4,items=proposal),
            corrections_applied=dict(type='array',maxItems=8,items=correction)),
            required=['interpretations','questions','thirty_day_plan','corrections_applied'],additionalProperties=False)
        body['required'].append('reflection')
    value['properties']['handoff']=body;value['required'].append('handoff')
    return value


def output_body(value,context):
    keys={'note','decision','next_action','remaining_work','source_refs','input_revisions'}
    if 'reflection' in context['contract']:keys.add('reflection')
    if (not isinstance(value,dict) or set(value)!=keys or not _text(value['note'],4000)
            or not _text(value['decision'],2000) or not _text(value['next_action'],1000)
            or not isinstance(value['remaining_work'],list) or len(value['remaining_work'])>8
            or any(not _text(row,500) for row in value['remaining_work'])
            or not isinstance(value['source_refs'],list) or len(value['source_refs'])>32
            or value['input_revisions']!=[row['revision_sha256'] for row in context['inputs']]):
        raise HandoffError('HANDOFF_OUTPUT_INVALID')
    refs=[source_ref(row) for row in value['source_refs']]
    allowed=[{k:v for k,v in row.items() if k in ('path','source_sha256','start_line','end_line')} for row in context['sources']]
    if (len({encoded(row) for row in refs})!=len(refs) or any(row not in allowed for row in refs)
            or context['contract']['require_sources'] and not refs):raise HandoffError('HANDOFF_EVIDENCE_REQUIRED')
    if 'reflection' in context['contract']:reflection_output(value['reflection'],context['contract']['reflection'])
    return value


def reflection_output(value,contract):
    if (not isinstance(value,dict) or set(value)!={'interpretations','questions','thirty_day_plan','corrections_applied'}
            or not isinstance(value['interpretations'],list) or not 1<=len(value['interpretations'])<=8
            or not isinstance(value['questions'],list) or len(value['questions'])!=5
            or any(not _text(row,500) for row in value['questions'])
            or not isinstance(value['thirty_day_plan'],list) or len(value['thirty_day_plan'])!=4
            or value['corrections_applied']!=contract['corrections']):raise HandoffError('HANDOFF_REFLECTION_OUTPUT_INVALID')
    observations={row['id'] for row in contract['observations']};seen=set();categories=set()
    for row in value['interpretations']:
        if (not isinstance(row,dict) or set(row)!={'id','kind','text','observation_ids'}
                or not isinstance(row['id'],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,60}',row['id'])
                or row['id'] in seen or row['kind'] not in ('RECURRING_PATTERN','HYPOTHESIS') or not _text(row['text'],1000)):
            raise HandoffError('HANDOFF_REFLECTION_OUTPUT_INVALID')
        seen.add(row['id'])
    for row in value['thirty_day_plan']:
        if (not isinstance(row,dict) or set(row)!={'category','day_start','day_end','text','observation_ids'}
                or row['category'] not in ('STOP','HANDOFF','KEEP','ONLY_ME') or row['category'] in categories
                or type(row['day_start']) is not int or type(row['day_end']) is not int
                or not 1<=row['day_start']<=row['day_end']<=30 or not _text(row['text'],1000)):
            raise HandoffError('HANDOFF_REFLECTION_OUTPUT_INVALID')
        categories.add(row['category'])
    for row in value['interpretations']+value['thirty_day_plan']:
        refs=row['observation_ids']
        if not isinstance(refs,list) or not 1<=len(refs)<=8 or any(not isinstance(item,str) or item not in observations for item in refs) or len(set(refs))!=len(refs):
            raise HandoffError('HANDOFF_REFLECTION_OUTPUT_INVALID')
    return value


def complete_receipt(store,job,run,result):
    row=store.db.execute('SELECT context,metrics FROM flow_handoff_context WHERE job_id=? AND attempt=?',
        (job['id'],job['attempts'])).fetchone()
    if row is None:raise HandoffError('HANDOFF_VERIFICATION_MISSING')
    saved=json.loads(row['context']);metrics=json.loads(row['metrics']);current=context_for(store,job,run)
    if saved!=current:raise HandoffError('HANDOFF_INPUT_REVISION_INVALID')
    output=result.get('output')
    if not isinstance(output,dict) or not _text(output.get('summary'),16000):raise HandoffError('HANDOFF_OUTPUT_INVALID')
    body=output_body(output.get('handoff'),saved)
    if job['role']=='reviewer' and output.get('verdict')!='APPROVE':raise HandoffError('HANDOFF_VERIFICATION_MISSING')
    changes=[]
    for reference in saved['inputs']:
        previous=_accepted(store,store.job(reference['job_id']))
        old=previous['note']
        difference=list(difflib.unified_diff(old.splitlines(),body['note'].splitlines(),fromfile=reference['revision_sha256'],tofile='current',lineterm=''))
        text='\n'.join(difference)
        changes.append(dict(input_revision=reference['revision_sha256'],draft_changed=old!=body['note'],
            diff=text[:3000],diff_truncated=len(text)>3000))
    receipt=dict(schema='gg.flow-handoff-receipt.v1',run_id=job['run_id'],job_id=job['id'],attempt=job['attempts'],
        task=saved['task'],
        provider=job['provider'],model=job['model'],contract=saved['contract'],context_sha256=digest(saved),
        model_origin='JOB_SELECTION_NOT_OBSERVED_LAUNCH',
        accepted_at=time.time(),
        output_sha256=digest(output),sources=saved['sources'],inputs=saved['inputs'],declared_constraints=saved['declared_constraints'],note=body['note'],
        decision=body['decision'],next_action=body['next_action'],remaining_work=body['remaining_work'],
        cited_sources=body['source_refs'],draft_changes=changes,required_check=CHECK,check_status='PASSED',
        verification_kind=saved['verification_kind'],semantic_correctness='NOT_VERIFIED',source_write_authority='NONE',
        attempts_until_acceptance=job['attempts'],run_dispatches_until_acceptance=run['calls'],
        context_utf8_bytes=len(encoded(saved)),context_characters=len(encoded(saved).decode('utf-8')),
        runtime_context_utf8_bytes=metrics.get('runtime_context_utf8_bytes'),native_request_utf8_bytes=metrics.get('native_request_utf8_bytes'),
        native_request_observation='PREPARED_FOR_NATIVE_ADAPTER' if metrics.get('native_request_utf8_bytes') is not None else 'NOT_OBSERVED')
    if 'reflection' in saved['contract']:
        receipt['reflection']=dict(body['reflection'],contract=saved['contract']['reflection'],
            source_support='DECLARED_USER_OBSERVATIONS',personality_inference='NOT_ESTABLISHED',
            proposals_only=True,user_corrections=saved['contract']['reflection']['corrections'])
    return dict(receipt,revision_sha256=digest(receipt))


def public_view(store,job):
    if 'handoff_contract' not in job:return None
    with store._lock:
        row=store.db.execute('SELECT context,attempt,created FROM flow_handoff_context WHERE job_id=? ORDER BY attempt DESC LIMIT 1',
            (job['id'],)).fetchone()
        receipt=_accepted(store,job) if job['state']=='COMPLETED' else None
    return dict(schema='gg.flow-handoff-view.v1',contract=job['handoff_contract'],
        context=json.loads(row['context']) if row else None,context_attempt=row['attempt'] if row else None,
        accepted=receipt,required_check=CHECK,check_status='PASSED' if receipt else 'PENDING',
        source_write_authority='NONE')
