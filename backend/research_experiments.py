"""Finite local experiment drafts in the existing Workbench database.

No execution, model calls, network, automatic truth, adoption or revenue claim.
Raw declarations and saved source spans remain separate from calculations.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import html
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
import threading
import uuid

from backend import research_desk as desk, research_evaluation as evaluation

SCHEMA='gg.research-experiment.v1'
CALCULATION='gg.experiment.delta-loss-and-components.v1'
MAX_REVISIONS=64
MAX_STORAGE=16*1024**2
MAX_DOCUMENT=2*1024**2
STATES={'OBSERVED','MISSING','INACTIVE','LATER_CHANGE','CONTRADICTION'}


def _wb():
    from backend import research_workbench
    return research_workbench


def _json(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def _sha(value):return hashlib.sha256(_json(value).encode('utf-8')).hexdigest()


def _safe(value):
    evaluation._bounded(value)
    if _wb()._redact_json(_json(value))!=_json(value):raise ValueError('EXPERIMENT_PRIVATE_DATA_REJECTED')


def _text(value,limit=500,optional=False):
    if not isinstance(value,str) or len(value)>limit or '\0' in value or (not optional and not value.strip()):raise ValueError('EXPERIMENT_TEXT_INVALID')
    if _wb()._redact(value)!=value:raise ValueError('EXPERIMENT_PRIVATE_DATA_REJECTED')
    return value


def _number(value):
    if value is None:return None
    if type(value) not in (int,float) or not math.isfinite(value) or abs(value)>10**12:raise ValueError('EXPERIMENT_FINITE_NUMBER_REQUIRED')
    return value


def _time(value):
    value=_text(value,40);parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None:raise ValueError('EXPERIMENT_TIMEZONE_REQUIRED')
    return parsed.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')


def _month(value):
    value=_text(value,7)
    if len(value)!=7 or datetime.strptime(value,'%Y-%m').strftime('%Y-%m')!=value:raise ValueError('EXPERIMENT_MONTH_REQUIRED')
    return value


def _months(start,end):
    start,end=_month(start),_month(end);sy,sm=map(int,start.split('-'));ey,em=map(int,end.split('-'))
    a,b=sy*12+sm-1,ey*12+em-1
    if not 0<=b-a<120:raise ValueError('EXPERIMENT_PERIOD_LIMIT')
    return [f'{n//12:04d}-{n%12+1:02d}' for n in range(a,b+1)]


def _tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wb_experiment_revisions(
        experiment_id TEXT NOT NULL,revision INTEGER NOT NULL,parent_binding TEXT NOT NULL,
        binding TEXT NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL,
        PRIMARY KEY(experiment_id,revision))''')


def _read(db,experiment_id,revision=None):
    _tables(db);experiment_id=_text(experiment_id,80)
    if revision is not None and (type(revision) is not int or revision<1):raise ValueError('EXPERIMENT_REVISION_REQUIRED')
    row=db.execute('SELECT * FROM wb_experiment_revisions WHERE experiment_id=? '+('AND revision=?' if revision else 'ORDER BY revision DESC LIMIT 1'),(experiment_id,revision) if revision else (experiment_id,)).fetchone()
    if row is None:raise ValueError('EXPERIMENT_NOT_FOUND')
    value=json.loads(row['body'])
    if _sha(value)!=row['binding']:raise ValueError('EXPERIMENT_REVISION_CORRUPT')
    return value,row['binding']


def _artifact(db,value,stage,content):
    body=_json(content)
    if len(body.encode('utf-8'))>512*1024:raise ValueError('EXPERIMENT_ARTIFACT_LIMIT')
    # Workbench's active transaction is reused by observe, including its
    # existing redaction, observation-count, global and per-session quotas.
    session=value['experiment_id']
    saved=_wb().observe(session,'local:research-experiment/'+session,body,stage+' draft',content_format='JSON')
    return dict(stage=stage,artifact_id=saved['observation_id'],reference=dict(session=session,observation_id=saved['observation_id'],expected_version=saved['version'],offset=0,length=min(48000,len(body))),
                revision=value['revision'],role='LOCAL_DRAFT_DECLARATION',external_effect='NOT_PERFORMED',revenue='UNKNOWN')


def _save(db,value,parent,stage,content):
    _tables(db)
    if value['revision']>MAX_REVISIONS:raise ValueError('EXPERIMENT_REVISION_LIMIT')
    value['artifacts'].append(_artifact(db,value,stage,content))
    body=_json(value)
    used=db.execute('SELECT COALESCE(SUM(length(CAST(body AS BLOB))),0) FROM wb_experiment_revisions').fetchone()[0]
    if len(body.encode('utf-8'))>MAX_DOCUMENT or used+len(body.encode('utf-8'))>MAX_STORAGE:raise ValueError('EXPERIMENT_STORAGE_LIMIT')
    db.execute('INSERT INTO wb_experiment_revisions VALUES(?,?,?,?,?,?)',(value['experiment_id'],value['revision'],parent,_sha(value),body,desk._now()))
    return _view(value,_sha(value))


def _source(db,reference):
    if not isinstance(reference,dict) or set(reference)!={'session','observation_id','version','offset','length'}:raise ValueError('EXPERIMENT_SOURCE_REFERENCE_REQUIRED')
    if type(reference['offset']) is not int or type(reference['length']) is not int or reference['offset']<0 or not 1<=reference['length']<=12000:raise ValueError('EXPERIMENT_SOURCE_SPAN_LIMIT')
    row=db.execute('SELECT * FROM wb_observations WHERE session=? AND id=?',(reference['session'],reference['observation_id'])).fetchone()
    if row is None or row['version']!=reference['version'] or desk._sha(row['body'])!=row['version']:raise ValueError('EXPERIMENT_SOURCE_CHANGED')
    quote=row['body'][reference['offset']:reference['offset']+reference['length']]
    if len(quote)!=reference['length']:raise ValueError('EXPERIMENT_SOURCE_SPAN_INVALID')
    return dict(reference=deepcopy(reference),quote=quote,source=row['source'],title=row['title'],recorded_at=row['created_at'],role='ATTRIBUTED_SOURCE_DATA')


def _refs(db,values):
    if not isinstance(values,list) or len(values)>8:raise ValueError('EXPERIMENT_SOURCE_COUNT_LIMIT')
    return [_source(db,v) for v in values]


def _component(db,c):
    if not isinstance(c,dict):raise ValueError('EXPERIMENT_COMPONENT_REQUIRED')
    state=c.get('state')
    if state not in STATES:raise ValueError('EXPERIMENT_COMPONENT_STATE')
    refs=_refs(db,c.get('references',[]))
    if state!='MISSING' and not refs:raise ValueError('EXPERIMENT_STATUS_EVIDENCE_REQUIRED')
    value=_number(c.get('value'))
    if state=='MISSING' and value is not None or state=='INACTIVE' and value!=0:raise ValueError('EXPERIMENT_MISSING_IS_NOT_ZERO')
    return dict(component_id=_text(c.get('component_id'),80),period=_month(c.get('period')),data_version=_text(c.get('data_version'),80),
                state=state,value=value,references=refs,effective_at=_time(c['effective_at']) if c.get('effective_at') else None,
                observed_at=_time(c['observed_at']) if c.get('observed_at') else None,note=_text(c.get('note',''),2000,True),
                status_basis='SOURCE_ATTRIBUTED_DECLARATION_NOT_INDEPENDENT_VERIFICATION')


def create(spec):
    _safe(spec)
    if not isinstance(spec,dict):raise ValueError('EXPERIMENT_SPEC_REQUIRED')
    months=_months(spec.get('start_month'),spec.get('end_month'))
    population=spec.get('population');variants=spec.get('variants');seeds=spec.get('attempt_seeds')
    if not isinstance(population,list) or not 1<=len(population)<=128 or not isinstance(variants,list) or not 1<=len(variants)<=8 or not isinstance(seeds,list) or not 1<=len(seeds)<=8:raise ValueError('EXPERIMENT_DESIGN_LIMIT')
    variants=[_text(v,80) for v in variants];seeds=[_text(v,80) for v in seeds]
    if len(set(variants))!=len(variants) or len(set(seeds))!=len(seeds):raise ValueError('EXPERIMENT_DUPLICATE_DESIGN')
    sample_seed=_text(spec.get('sample_seed'),80);sample_size=spec.get('sample_size')
    if type(sample_size) is not int or not 1<=sample_size<=len(population):raise ValueError('EXPERIMENT_SAMPLE_SIZE')
    method=spec.get('method')
    if method is not None:
        if not isinstance(method,dict) or method.get('kind')!='DELTA_LOSS' or method.get('direction') not in ('HIGHER_IS_BETTER','LOWER_IS_BETTER'):raise ValueError('EXPERIMENT_METHOD_UNSUPPORTED')
        method=dict(kind='DELTA_LOSS',direction=method['direction'],description=_text(method.get('description'),2000),unit=_text(method.get('unit'),80))
    denominator=spec.get('denominator')
    if denominator is not None and (type(denominator) is not int or not 1<=denominator<=8192):raise ValueError('EXPERIMENT_DENOMINATOR')
    with _wb()._db(write=True) as db:
        rows=[];seen=set()
        for case in population:
            key=_text(case.get('case_id'),80);month=_month(case.get('month'))
            if key in seen or month not in months:raise ValueError('EXPERIMENT_CASE_INVALID')
            seen.add(key)
            versions=case.get('component_versions',{})
            if not isinstance(versions,dict) or len(versions)>16:raise ValueError('EXPERIMENT_COMPONENT_LIMIT')
            versions={_text(k,80):_text(v,80) for k,v in versions.items()}
            reason=_text(case.get('exclude_reason',''),1000,True)
            rows.append(dict(case_id=key,month=month,label=_text(case.get('label',key),200),baseline_raw=_number(case.get('baseline_raw')),
                             references=_refs(db,case.get('references',[])),exclude_reason=reason,component_versions=versions))
        eligible=[r for r in rows if not r['exclude_reason']]
        if sample_size>len(eligible):raise ValueError('EXPERIMENT_SAMPLE_EXCEEDS_ELIGIBLE')
        ranked=sorted(eligible,key=lambda r:(_sha(['SHA256_RANK_V1',sample_seed,r['case_id']]),r['case_id']))
        chosen={r['case_id'] for r in ranked[:sample_size]}
        for r in rows:r.update(included=r['case_id'] in chosen,selection_reason=r['exclude_reason'] or ('SELECTED_SHA256_RANK' if r['case_id'] in chosen else 'OUTSIDE_DETERMINISTIC_SAMPLE'))
        if not chosen or len(chosen)*len(variants)*len(seeds)>1024:raise ValueError('EXPERIMENT_EXPECTED_SLOT_LIMIT')
        identity='experiment-'+uuid.uuid4().hex
        value=dict(schema=SCHEMA,experiment_id=identity,revision=1,title=_text(spec.get('title'),200),months=months,population=sorted(rows,key=lambda r:r['case_id']),
                   sample_seed=sample_seed,sample_size=sample_size,sampling='SHA256_RANK_V1_OVER_CASE_ID',variants=variants,attempt_seeds=seeds,method=method,denominator=denominator,
                   filter=_text(spec.get('filter','No extra filter'),2000),steps=_text(spec.get('steps','Declare sources; save attempts; assess; draft report'),4000),
                   attempts=[],artifacts=[],assessment=None,report=None,workflow_state='RESEARCH_DRAFT',external_effect='NOT_PERFORMED',revenue='UNKNOWN',authority='NONE')
        return _save(db,value,'','RESEARCH',dict(spec=spec,normalized_design={k:v for k,v in value.items() if k not in ('artifacts','assessment','report')}))


def _next(db,identity,expected_revision):
    value,parent=_read(db,identity)
    if type(expected_revision) is not int or value['revision']!=expected_revision:raise ValueError('EXPERIMENT_REVISION_CHANGED')
    value['revision']+=1
    return value,parent


def append(experiment_id,expected_revision,attempts,workflow_state='RESEARCH_DRAFT'):
    _safe(attempts)
    if not isinstance(attempts,list) or not 1<=len(attempts)<=128 or workflow_state not in ('RESEARCH_DRAFT','INTERRUPTED'):raise ValueError('EXPERIMENT_ATTEMPT_LIMIT')
    with _wb()._db(write=True) as db:
        value,parent=_next(db,experiment_id,expected_revision);seen={a['attempt_id'] for a in value['attempts']}
        cases={c['case_id'] for c in value['population'] if c['included']}
        for attempt in attempts:
            aid=_text(attempt.get('attempt_id'),80)
            if aid in seen or attempt.get('case_id') not in cases or attempt.get('variant') not in value['variants'] or attempt.get('seed') not in value['attempt_seeds']:raise ValueError('EXPERIMENT_ATTEMPT_BINDING')
            seen.add(aid);state=attempt.get('state')
            if state not in ('SUCCESS','FAILED','ABORTED'):raise ValueError('EXPERIMENT_ATTEMPT_STATE')
            components=attempt.get('components',[])
            if not isinstance(components,list) or len(components)>64:raise ValueError('EXPERIMENT_COMPONENT_LIMIT')
            value['attempts'].append(dict(attempt_id=aid,case_id=attempt['case_id'],variant=attempt['variant'],seed=attempt['seed'],state=state,
                raw_value=_number(attempt.get('raw_value')),assessment_text=_text(attempt.get('assessment_text',''),4000,True),
                failure=_text(attempt.get('failure',''),2000,True),references=_refs(db,attempt.get('references',[])),components=[_component(db,c) for c in components]))
        if len(value['attempts'])>1024:raise ValueError('EXPERIMENT_ATTEMPT_LIMIT')
        value.update(workflow_state=workflow_state,assessment=None,report=None)
        return _save(db,value,parent,'RESEARCH',dict(appended_attempts=value['attempts'][-len(attempts):],workflow_state=workflow_state))


def _reference_health(db,saved):
    ref=saved['reference'];row=db.execute('SELECT version,body FROM wb_observations WHERE id=? AND session=?',(ref['observation_id'],ref['session'])).fetchone()
    return 'CURRENT_SAVED_OBSERVATION' if row and row['version']==ref['version'] and desk._sha(row['body'])==ref['version'] and row['body'][ref['offset']:ref['offset']+ref['length']]==saved['quote'] else 'MISSING_OR_CHANGED_SAVED_OBSERVATION'


def _component_value(case,attempt,as_of,max_age_days,db):
    entries=attempt['components'];selected=[];explanations=[]
    for identity,version in sorted(case['component_versions'].items()):
        matches=[c for c in entries if c['component_id']==identity and c['period']==case['month'] and c['data_version']==version]
        if not matches:explanations.append(identity+': MISSING selected period/version');continue
        if len({_json([m['state'],m['value']]) for m in matches})>1:explanations.append(identity+': CONTRADICTION in same period/version');continue
        c=matches[0];selected.append(c)
        for declaration in matches:
            if any(_reference_health(db,s)!='CURRENT_SAVED_OBSERVATION' for s in declaration['references']):explanations.append(identity+': MISSING_OR_CHANGED_SAVED_OBSERVATION; frozen quote retained')
            if declaration['state'] not in ('OBSERVED','INACTIVE') or declaration['value'] is None:explanations.append(identity+': '+declaration['state'])
            if declaration['effective_at'] and declaration['effective_at']>as_of:explanations.append(identity+': LATER effective status than assessment time')
            if declaration['observed_at'] is None:explanations.append(identity+': source observation time UNKNOWN')
            elif declaration['observed_at']>as_of:explanations.append(identity+': LATER observation than assessment time')
            elif (datetime.fromisoformat(as_of.replace('Z','+00:00'))-datetime.fromisoformat(declaration['observed_at'].replace('Z','+00:00'))).total_seconds()>max_age_days*86400:explanations.append(identity+': STALE source exceeds declared age limit')
    # Other periods and later source status stay visible, never overwrite a match.
    timeline=[]
    for c in entries:
        age=(datetime.fromisoformat(as_of.replace('Z','+00:00'))-datetime.fromisoformat(c['observed_at'].replace('Z','+00:00'))).total_seconds() if c['observed_at'] else None
        timeline.append(dict(c,selected=c in selected,age_seconds=age,age_status='UNKNOWN' if age is None else 'LATER_THAN_ASSESSMENT' if age<0 else 'STALE' if age>max_age_days*86400 else 'WITHIN_DECLARED_LIMIT'))
    return (None if explanations else sum(c['value'] for c in selected)),explanations,timeline


def calculate(value,as_of,max_age_days,objection,db):
    rows=[];all_periods=[];missing_periods=[]
    for month in value['months']:
        eligible=[c for c in value['population'] if c['month']==month and c['included']]
        observed=[a for a in value['attempts'] if a['case_id'] in {c['case_id'] for c in eligible}]
        measured=[a for a in observed if a['state']=='SUCCESS' and (a['raw_value'] is not None or any(c['state'] in ('OBSERVED','INACTIVE') and c['value'] is not None and c['period']==month for c in a['components']))]
        state='NO_SELECTED_CASES' if not eligible else 'NO_OBSERVATIONS' if not measured else 'OBSERVATIONS_PRESENT'
        all_periods.append(dict(month=month,state=state,selected_cases=len(eligible),attempts=len(observed),observed_measurements=len(measured)))
        if state!='OBSERVATIONS_PRESENT':missing_periods.append(month)
    for case in value['population']:
        if not case['included']:continue
        for variant in value['variants']:
            for seed in value['attempt_seeds']:
                matches=[a for a in value['attempts'] if a['case_id']==case['case_id'] and a['variant']==variant and a['seed']==seed]
                for a in matches or [None]:
                    gaps=[];timeline=[];raw=a['raw_value'] if a else None
                    measured=raw
                    if a is None:gaps.append('MISSING_ATTEMPT')
                    elif a['state']!='SUCCESS':gaps.append(a['state']+': '+a['failure'])
                    bound_sources=case['references']+(a['references'] if a else [])
                    if any(_reference_health(db,s)!='CURRENT_SAVED_OBSERVATION' for s in bound_sources):gaps.append('MISSING_OR_CHANGED_SAVED_OBSERVATION; frozen quote retained')
                    if a and case['component_versions']:
                        measured,why,timeline=_component_value(case,a,as_of,max_age_days,db);gaps.extend(why)
                    if measured is None:gaps.append('RAW_OR_COMPOSITE_VALUE_UNKNOWN')
                    if case['baseline_raw'] is None:gaps.append('BASELINE_UNKNOWN')
                    if value['method'] is None:gaps.append('METHOD_UNKNOWN')
                    loss=None
                    if not gaps:
                        loss=measured-case['baseline_raw']
                        if value['method']['direction']=='HIGHER_IS_BETTER':loss=-loss
                    identity='R'+_sha([value['experiment_id'],case['case_id'],variant,seed,a['attempt_id'] if a else 'MISSING'])[:12]
                    rows.append(dict(row_id=identity,case_id=case['case_id'],month=case['month'],variant=variant,seed=seed,attempt_id=a['attempt_id'] if a else None,
                        state=a['state'] if a else 'MISSING',raw_value=raw,baseline_raw=case['baseline_raw'],composite_value=measured if case['component_versions'] else None,
                        loss=loss,assessment_text=a['assessment_text'] if a else '',explanation=gaps or ['Derived DELTA_LOSS; positive is degradation'],
                        components=timeline,sources=[dict(s,current_reference_state=_reference_health(db,s)) for s in bound_sources+[s for c in timeline for s in c['references']]],
                        value_basis='CALLER_REPORTED_OR_SOURCE_ATTRIBUTED_NOT_VERIFIED'))
    known=[r['loss'] for r in rows if r['loss'] is not None];numerator=sum(known) if known else None
    denominator=value['denominator'];gaps=[]
    if denominator is None:gaps.append('DENOMINATOR_UNKNOWN')
    elif denominator!=len(rows):gaps.append('DECLARED_DENOMINATOR_DIFFERS_FROM_ALL_ATTEMPT_ROWS')
    if len(known)!=len(rows):gaps.append('MISSING_OR_BLOCKED_ROWS_REMAIN_IN_DESIGN')
    if value['method'] is None:gaps.append('METHOD_UNKNOWN')
    variant_summaries=[]
    for variant in value['variants']:
        subset=[r for r in rows if r['variant']==variant];losses=[r['loss'] for r in subset if r['loss'] is not None]
        complete=len(losses)==len(subset) and denominator==len(rows) and value['method'] is not None
        variant_summaries.append(dict(variant=variant,all_rows=len(subset),known_rows=len(losses),denominator=len(subset),mean_loss=sum(losses)/len(subset) if complete else None,median_known_loss=statistics.median(losses) if losses else None))
    return dict(calculation_revision=CALCULATION,as_of=as_of,max_age_days=max_age_days,open_objection=objection,rows=rows,periods=all_periods,missing_periods=missing_periods,
        included_case_ids=[c['case_id'] for c in value['population'] if c['included']],excluded_cases=[dict(case_id=c['case_id'],reason=c['selection_reason']) for c in value['population'] if not c['included']],
        expected_slots=sum(c['included'] for c in value['population'])*len(value['variants'])*len(value['attempt_seeds']),all_attempt_rows=len(rows),known_loss_rows=len(known),
        raw_numerator=numerator,declared_denominator=denominator,mean_loss=None if gaps else numerator/denominator,
        median_known_loss=statistics.median(known) if known else None,median_scope='Known derived losses only; blocked/missing rows explicitly excluded from this median',
        top_contributions=[dict(row_id=r['row_id'],loss=r['loss']) for r in sorted((r for r in rows if r['loss'] is not None),key=lambda r:(-abs(r['loss']),r['row_id']))[:10]],
        gaps=gaps,variant_summaries=variant_summaries,aggregate_scope='ALL_INCLUDED_VARIANTS_AND_ALL_ATTEMPTS; not a best-attempt selection',method=value['method'],filter=value['filter'],steps=value['steps'])


def assess(experiment_id,expected_revision,as_of,max_age_days=30,open_objection='Not independently corroborated'):
    as_of=_time(as_of);open_objection=_text(open_objection,4000)
    if type(max_age_days) is not int or not 0<=max_age_days<=3650:raise ValueError('EXPERIMENT_AGE_LIMIT')
    with _wb()._db(write=True) as db:
        value,parent=_next(db,experiment_id,expected_revision)
        value['assessment']=calculate(value,as_of,max_age_days,open_objection,db);value['report']=None;value['workflow_state']='ASSESSMENT_DRAFT'
        return _save(db,value,parent,'ASSESSMENT',value['assessment'])


def draft(experiment_id,expected_revision,note='Local review draft'):
    with _wb()._db(write=True) as db:
        value,parent=_next(db,experiment_id,expected_revision)
        if value['assessment'] is None:raise ValueError('EXPERIMENT_ASSESSMENT_REQUIRED')
        value['report']=dict(note=_text(note,4000),rows=deepcopy(value['assessment']['rows']),
                             calculation_revision=value['assessment'].get('calculation_revision','UNKNOWN'),created_at=desk._now())
        value['workflow_state']='REPORT_DRAFT'
        return _save(db,value,parent,'REPORT',value['report'])


def _view(value,binding):return dict(status='EXPERIMENT_READY',experiment=value,binding=binding,authority='NONE',model_calls=0)


def open_experiment(experiment_id,revision=None):
    with _wb()._db() as db:value,binding=_read(db,experiment_id,revision)
    return _view(value,binding)


def list_experiments():
    with _wb()._db() as db:
        _tables(db);rows=db.execute('SELECT experiment_id,MAX(revision) AS revision FROM wb_experiment_revisions GROUP BY experiment_id ORDER BY MAX(rowid) DESC LIMIT 64').fetchall()
        result=[]
        for r in rows:
            value,binding=_read(db,r['experiment_id'],r['revision'])
            result.append(dict(experiment_id=value['experiment_id'],revision=value['revision'],title=value['title'],workflow_state=value['workflow_state']))
    return dict(status='EXPERIMENT_LIST',experiments=result,limit=64)


def source(experiment_id,revision,reference):
    saved=open_experiment(experiment_id,revision)['experiment']
    available=[]
    for c in saved['population']:available.extend(c['references'])
    for a in saved['attempts']:
        available.extend(a['references'])
        for c in a['components']:available.extend(c['references'])
    found=next((s for s in available if s['reference']==reference),None)
    if found is None:raise ValueError('EXPERIMENT_SOURCE_NOT_BOUND')
    ref=found['reference']
    try:
        current=_wb().observation(ref['session'],ref['observation_id'],expected_version=ref['version'],offset=ref['offset'],length=ref['length'])
        if current['text']!=found['quote']:raise ValueError('EXPERIMENT_SOURCE_CHANGED')
        return dict(status='EXPERIMENT_SOURCE_OPEN',source=found,current=current)
    except ValueError as error:return dict(status='EXPERIMENT_SOURCE_UNAVAILABLE',reason=str(error),saved_snapshot=found)


def _chart_svg(rows,scale=None):
    e=lambda v:html.escape(str(v),quote=True)
    highest=scale if scale is not None else max([abs(r['loss']) for r in rows if r['loss'] is not None]+[1])
    parts=[]
    for i,r in enumerate(rows):
        y=20+i*24;loss=r['loss'];w=abs(loss or 0)/highest*220;x=350-w if loss is not None and loss<0 else 350
        bar=f'<rect x="{x}" y="{y}" width="{max(w,1)}" height="16" fill="{"#ac3333" if loss>0 else "#32735a"}"/>' if loss is not None else ''
        parts.append(f'<a href="#row-{r["row_id"]}"><text x="5" y="{y+12}" font-size="12">{r["row_id"]}</text>{bar}<text x="590" y="{y+12}" font-size="12">{e(loss) if loss is not None else "UNKNOWN"}</text></a>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="750" height="{max(60,len(rows)*24+30)}"><title>Known per-row delta loss; positive means degradation. Unknown is not zero.</title><line x1="350" x2="350" y1="0" y2="{len(rows)*24+30}" stroke="black"/>'+''.join(parts)+'</svg>'


def _report(value):
    if value['report'] is None:raise ValueError('EXPERIMENT_REPORT_REQUIRED')
    rows=value['report']['rows']
    if len(rows)>128:raise ValueError('EXPERIMENT_SHORT_REPORT_ROW_LIMIT')
    sources={_json(s['reference']):s for r in rows for s in r['sources']}
    sources=[dict(s,anchor='S'+str(i+1).zfill(4)) for i,(_,s) in enumerate(sorted(sources.items()))]
    anchors={_json(s['reference']):s['anchor'] for s in sources}
    e=lambda v:html.escape(str(v),quote=True)
    assessment=value['assessment'];svg=_chart_svg(rows)
    calculation_revision=value['report'].get('calculation_revision',assessment.get('calculation_revision','UNKNOWN'))
    head=f'''<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"><title>{e(value['title'])}</title>
<style>body{{font:10pt sans-serif;max-width:1000px;margin:2em auto;color:#151515}}td,th{{border:1px solid #bbb;padding:4px;vertical-align:top}}table{{border-collapse:collapse;width:100%}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}section{{page-break-inside:avoid}}a{{color:#164d91}}</style></head><body>
<h1>{e(value['title'])}</h1><p>LOCAL RESEARCH / ASSESSMENT / REPORT DRAFT. Revenue UNKNOWN. External effect NOT PERFORMED. Source declarations are not independent verification.</p>
<p>Experiment {e(value['experiment_id'])}; saved revision {value['revision']}; calculation {e(calculation_revision)}; source as-of {e(assessment['as_of'])}.</p>
<p>Periods {e(', '.join(value['months']))}; missing periods {e(assessment['missing_periods'])}; sample {e(value['sampling'])} / seed {e(value['sample_seed'])}; attempt seeds {e(value['attempt_seeds'])}.</p>
<p>Steps: {e(value['steps'])}. Filter: {e(value['filter'])}. Method: {e(value['method'])}. Declared denominator: {e(value['denominator'])}. Expected slots: {assessment['expected_slots']}; all attempt rows {assessment['all_attempt_rows']}; known losses {assessment['known_loss_rows']}.</p>
<p>Actual derived mean loss: {e(assessment['mean_loss'])}; known-loss median {e(assessment['median_known_loss'])}; median scope {e(assessment['median_scope'])}; top contributions {e(assessment['top_contributions'])}; gaps {e(assessment['gaps'])}.</p>
<p>Included {e(assessment['included_case_ids'])}. Excluded {e(assessment['excluded_cases'])}. Open objection: {e(assessment['open_objection'])}. Report note: {e(value['report']['note'])}.</p>
<h2>Same-row graph</h2>GRAPH_IMAGE<h2>Review rows</h2><table><tr><th>Row / case / period / variant / seed</th><th>Raw and baseline</th><th>Derived loss</th><th>Assessment / gaps</th><th>Exact saved evidence</th></tr>'''
    body=[]
    for r in rows:
        links=' '.join(f'<a href="#source-{anchors[_json(s["reference"])]}">{anchors[_json(s["reference"])]}</a>' for s in r['sources']) or 'UNSOURCED DECLARATION; raw row retained below'
        body.append(f'<tr id="row-{r["row_id"]}"><td>{r["row_id"]}<br>{e(r["case_id"])} / {e(r["month"])} / {e(r["variant"])} / {e(r["seed"])} / {e(r["state"])}</td><td>Reported raw {e(r["raw_value"])}<br>Baseline {e(r["baseline_raw"])}<br>Composite {e(r["composite_value"])}</td><td>{e(r["loss"])}</td><td>{e(r["assessment_text"])}<br>{e(r["explanation"])}</td><td>{links}</td></tr>')
    body.append('</table><h2>Exact saved source spans</h2>')
    for s in sources:
        ref=s['reference']
        marker='Evidence '+s['anchor']+' '+_sha(ref)[:12]
        body.append(f'<section id="source-{s["anchor"]}"><h3>{marker}</h3><p>{e(s["title"])} · {e(s["source"])} · observation {e(ref["observation_id"])} · version {e(ref["version"])} · offset {ref["offset"]} · length {ref["length"]} · recorded {e(s["recorded_at"])} · {e(s["role"])}</p><pre>{e(s["quote"])}</pre></section>')
    for r in rows:
        body.append(f'<section><h3>Declared row input {r["row_id"]}</h3><pre>{e(_json({k:v for k,v in r.items() if k!="sources"}))}</pre></section>')
    result=head.replace('GRAPH_IMAGE',svg)+''.join(body)+'</body></html>'
    if len(result.encode('utf-8'))>MAX_DOCUMENT:raise ValueError('EXPERIMENT_REPORT_SIZE_LIMIT')
    return dict(html=result,svg=svg,row_ids=[r['row_id'] for r in rows],sources=sources,calculation_revision=calculation_revision)


def report(experiment_id,revision=None):
    value=open_experiment(experiment_id,revision)['experiment'];rendered=_report(value)
    return dict(status='EXPERIMENT_REPORT',experiment_id=experiment_id,revision=value['revision'],**rendered)


def export(experiment_id,revision,path,format='HTML'):
    from backend.platform_files import is_link
    from backend.platform_support import local_file_path
    chosen=local_file_path(str(path)).expanduser()
    if str(chosen).startswith(('\\\\','//')) or any(is_link(p) for p in (chosen,*chosen.parents)):raise ValueError('EXPERIMENT_LOCAL_EXPORT_REQUIRED')
    chosen=chosen.absolute()
    if chosen.suffix.lower()!=('.html' if format=='HTML' else '.pdf') or format not in ('HTML','PDF'):raise ValueError('EXPERIMENT_EXPORT_FORMAT')
    value=open_experiment(experiment_id,revision)['experiment']
    rendered=_report(value);content=rendered['html'].encode('utf-8')
    if format=='PDF':
        try:
            from PySide6.QtCore import QUrl,QMarginsF
            from PySide6.QtGui import QGuiApplication,QTextDocument,QPageSize,QPageLayout,QFont,QFontDatabase,QImage,QTextOption,QTextCursor,QTextTable,QTextLength
            from PySide6.QtPrintSupport import QPrinter
            import pymupdf as fitz
        except ImportError:
            return dict(status='PDF_UNAVAILABLE',reason='OPTIONAL_PDF_SUPPORT_NOT_INSTALLED',html_available=True,external_effect='NOT_PERFORMED')
        from backend.test_artifact_budget import ArtifactBudget
        application=QGuiApplication.instance()
        if application is None:
            if threading.current_thread()!=threading.main_thread():raise ValueError('EXPERIMENT_PRINT_GUI_REQUIRED')
            application=QGuiApplication([])
        if os.name=='nt':
            font=Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'/'arial.ttf'
            if font.is_file():QFontDatabase.addApplicationFont(str(font))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            target=scratch.path/'draft.pdf';printer=QPrinter(QPrinter.PrinterMode.ScreenResolution)
            # HTML pixel/image dimensions are logical 96-dpi units, while text
            # is specified in physical points. HighResolution's device dpi must
            # not turn body prose into sub-point microtext.
            printer.setResolution(96);printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat);printer.setOutputFileName(str(target));printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageMargins(QMarginsF(12,12,12,12),QPageLayout.Unit.Millimeter)
            document=QTextDocument();document.setDefaultFont(QFont('Arial',10))
            option=document.defaultTextOption();option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);document.setDefaultTextOption(option)
            # One tall raster cannot split across printed pages. Use bounded
            # graph pages, all with the same full-report scale and row IDs.
            rows=value['report']['rows'];charts=[];scale=max([abs(r['loss']) for r in rows if r['loss'] is not None]+[1])
            for index in range(0,max(1,len(rows)),24):
                svg=_chart_svg(rows[index:index+24],scale)
                image=QImage.fromData(svg.encode('utf-8'),'SVG')
                if image.isNull():raise ValueError('EXPERIMENT_PRINT_CHART_UNAVAILABLE')
                url='inline:chart-'+str(index);document.addResource(QTextDocument.ResourceType.ImageResource,QUrl(url),image)
                charts.append('<p><img width="700" src="'+url+'"></p>')
            printable=rendered['html'].replace(rendered['svg'],''.join(charts))
            document.setHtml(printable);document.setPageSize(printer.pageRect(QPrinter.Unit.DevicePixel).size())
            def fit_tables(frame):
                if isinstance(frame,QTextTable):
                    fmt=frame.format();fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength,100))
                    fmt.setColumnWidthConstraints([QTextLength(QTextLength.Type.PercentageLength,p) for p in (27,16,10,31,16)]);frame.setFormat(fmt)
                for child in frame.childFrames():fit_tables(child)
            fit_tables(document.rootFrame())
            block=document.begin()
            while block.isValid():
                cursor=QTextCursor(block);fmt=block.blockFormat();fmt.setNonBreakableLines(False);cursor.setBlockFormat(fmt);block=block.next()
            document.print_(printer);scratch.check_budget()
            with fitz.open(target) as pdf:
                # Insert real in-file GoTo links from printed source IDs to the
                # corresponding printed source heading, never a made-up URI.
                destinations={}
                for s in rendered['sources']:
                    # The controlled, version-bound heading is the destination;
                    # an unrelated matching short ID in source prose is not.
                    marker='Evidence '+s['anchor']+' '+_sha(s['reference'])[:12]
                    hits=[(i,r) for i,p in enumerate(pdf) for r in p.search_for(marker)]
                    if not hits:raise ValueError('EXPERIMENT_PRINT_SOURCE_MISSING')
                    destinations[s['anchor']]=hits[-1]
                for anchor,(pindex,rectangle) in destinations.items():
                    for i,p in enumerate(pdf):
                        for rect in p.search_for(anchor):
                            p.insert_link({'kind':fitz.LINK_GOTO,'from':rect,'page':pindex,'to':rectangle.tl})
                for p in pdf:
                    for link in p.get_links():
                        if link['kind']==fitz.LINK_URI and link.get('uri','').startswith('#'):p.delete_link(link)
                content=pdf.tobytes(garbage=4,deflate=True)
    with chosen.open('xb') as handle:handle.write(content)
    return dict(status='EXPERIMENT_EXPORTED',path=str(chosen),format=format,bytes=len(content),row_ids=rendered['row_ids'],source_anchors=[s['anchor'] for s in rendered['sources']],external_effect='NOT_PERFORMED',revenue='UNKNOWN')
