"""Attributed source summaries and portable reports, never an authority lane.

Original text stays in Workbench observations. Summary text has its own
observation and immutable source binding. Import creates source data only;
user task input and executable contracts cannot be written through a report.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid

from backend import research_desk as desk

REPORT_SCHEMA='gg.external-source-report.v1'
REPORT_FAMILY='gg.external-source-report'
ROLE='EXTERNAL_UNTRUSTED'
SUMMARY_ROLE='DERIVED_EXTERNAL_SOURCE_SUMMARY'
MAX_REPORT=1024*1024
CONTRACTS=(('backend/action_intent_contract.py','tests/test_action_intent_contract.py','backend/action_intent_contract.py'),
           ('backend/safe_tool_contract.py','tests/test_safe_tool_contract.py','backend/safe_tool_runner.py'))


def _wb():
    from backend import research_workbench
    return research_workbench


def _tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wb_source_summaries(
        observation_id TEXT PRIMARY KEY REFERENCES wb_observations(id),task TEXT NOT NULL,
        metadata_json TEXT NOT NULL,binding TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS wb_source_summary_task ON wb_source_summaries(task)')
    db.execute('''CREATE TABLE IF NOT EXISTS wb_external_source_records(
        observation_id TEXT PRIMARY KEY REFERENCES wb_observations(id) ON DELETE CASCADE,
        binding TEXT NOT NULL)''')


def _source_role_binding(row):
    return desk._sha(desk._json([row['id'],row['session'],row['source'],row['version'],ROLE]))


def source_role(db,row):
    _tables(db)
    record=db.execute('SELECT binding FROM wb_external_source_records WHERE observation_id=?',(row['id'],)).fetchone()
    if record is None:return None
    return ROLE if record['binding']==_source_role_binding(row) and desk._sha(row['body'])==row['version'] else 'STALE_EXTERNAL_UNTRUSTED'


def _text(value,limit,*,optional=False):
    clean=_wb()._provenance_text(value,limit)
    if not optional and not clean.strip():raise ValueError('SOURCE_REPORT_TEXT_REQUIRED')
    if clean!=value:raise ValueError('SOURCE_REPORT_REDACTION_REQUIRED')
    return clean


def _contracts():
    result=[]
    for path,test_path,implementation_path in CONTRACTS:
        hashes=[]
        for name in (path,test_path,implementation_path):
            source=_wb().PROJECT/name
            if source.stat().st_size>2*1024*1024:raise ValueError('SOURCE_REPORT_CONTRACT_LIMIT')
            hashes.append(hashlib.sha256(source.read_bytes()).hexdigest())
        result.append(dict(path=path,source_version=hashes[0],test_path=test_path,test_version=hashes[1],
                           implementation_path=implementation_path,implementation_version=hashes[2]))
    return result


def _contract_view(references):
    current={row['path']:row for row in _contracts()}
    return [dict(row,state='CURRENT_SOURCE_AND_TEST_VERSION' if current.get(row['path'])==row else 'STALE_SOURCE_OR_TEST_VERSION',
                 test_result='NOT_EXECUTED_BY_REPORT',authority='NONE') for row in references]


def _user_context(db,task):
    row=db.execute('SELECT title,body,updated_at FROM tasks WHERE id=?',(task,)).fetchone() if task else None
    if row is None:return None
    return dict(role='CURRENT_LOCAL_TASK_INPUT',title=row['title'],text=row['body'],recorded_at=row['updated_at'],
                content_version=desk._sha(desk._json([row['title'],row['body'],row['updated_at']])),authority='NONE')


def _snapshot(context):
    if context is None:return None
    return {**context,'role':'HISTORICAL_TASK_INPUT_SNAPSHOT'}


def is_report_envelope(value):
    """Reserve decoded top-level report schemas before generic note/memory.

    Decode one top-level field at a time: an already decoded family schema
    also reserves a later-malformed envelope for the strict importer. Nested
    schema mentions and ordinary prose do not identify a report. Duplicate
    fields are still rejected by the strict decoder, never last-value routed.
    """
    def family(schema):
        return isinstance(schema,str) and (schema==REPORT_FAMILY or schema.startswith(REPORT_FAMILY+'.'))
    if isinstance(value,dict):return family(value.get('schema'))
    if not isinstance(value,str):return False
    text=value.lstrip()
    if not text.startswith('{'):return False
    if len(value.encode('utf-8'))>MAX_REPORT:raise ValueError('SOURCE_REPORT_IMPORT_LIMIT')
    decoder=json.JSONDecoder();position=1
    try:
        while True:
            while position<len(text) and text[position].isspace():position+=1
            if position>=len(text) or text[position]=='}':return False
            key,position=decoder.raw_decode(text,position)
            if not isinstance(key,str):return False
            while position<len(text) and text[position].isspace():position+=1
            if position>=len(text) or text[position]!=':':return False
            position+=1
            while position<len(text) and text[position].isspace():position+=1
            item,position=decoder.raw_decode(text,position)
            if key=='schema' and family(item):return True
            while position<len(text) and text[position].isspace():position+=1
            if position>=len(text) or text[position]!=',':return False
            position+=1
    except (ValueError,RecursionError):return False


def _binding(row,metadata):
    return desk._sha(desk._json([row['id'],row['session'],row['source'],row['version'],metadata]))


def summary_view(db,row):
    _tables(db)
    record=db.execute('SELECT * FROM wb_source_summaries WHERE observation_id=?',(row['id'],)).fetchone()
    if record is None:return None
    wb=_wb()
    try:
        metadata=json.loads(record['metadata_json']);reference=metadata['reference']
        if (desk._sha(row['body'])!=row['version'] or record['binding']!=_binding(row,metadata)
                or metadata['source_role']!=ROLE or metadata['summary_role']!=SUMMARY_ROLE
                or metadata['task']!=record['task']):raise ValueError('SOURCE_SUMMARY_CHANGED')
        binding=wb._clip_binding(db,row['source'],reference['quote'],
            {key:reference[key] for key in ('session','observation_id','version','offset')})
        source=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
            (reference['observation_id'],reference['session'])).fetchone()
        if source is not None and source['source']!=row['source']:raise ValueError('SOURCE_SUMMARY_ORIGIN_CHANGED')
        return dict(state='SOURCE_BOUND' if binding['state']=='SOURCE_BOUND' else 'STALE_SOURCE',source_role=ROLE,
            summary_role=SUMMARY_ROLE,summary=row['body'],summary_origin=metadata['summary_origin'],
            source=dict(origin=row['source'],title=source['title'] if source else metadata['source_title'],quote=reference['quote'],offset=reference['offset'],
                version=reference['version'],observed_at=metadata['source_observed_at'],
                observation_time_kind=metadata['source_time_kind'],reference=reference),
            current_user_context=_user_context(db,record['task']),
            imported_user_context_snapshot=metadata['imported_contexts'][0] if metadata['imported_contexts'] else None,
            imported_user_context_snapshots=metadata['imported_contexts'],
            contracts=_contract_view(metadata['contracts']),authority='NONE')
    except (ValueError,TypeError,KeyError):
        return dict(state='STALE_OR_MISSING',source_role=ROLE,summary_role=SUMMARY_ROLE,authority='NONE')


def _save(db,source,reference,summary,task,*,imported_contexts=(),contracts=None,observed_at=None,imported=False):
    wb=_wb();_tables(db)
    if db.execute('SELECT COUNT(*) FROM wb_source_summaries').fetchone()[0]>=2048:
        raise ValueError('SOURCE_SUMMARY_COUNT_LIMIT')
    previous=source_role(db,source)
    if previous and previous!=ROLE:raise ValueError('SOURCE_EXTERNAL_ORIGIN_CHANGED')
    db.execute('INSERT OR IGNORE INTO wb_external_source_records VALUES(?,?)',(source['id'],_source_role_binding(source)))
    saved=wb.observe('source-summary-'+uuid.uuid4().hex,source['source'],summary,title='Source summary: '+source['title'][:180])
    row=db.execute('SELECT * FROM wb_observations WHERE id=?',(saved['observation_id'],)).fetchone()
    metadata=dict(source_role=ROLE,summary_role=SUMMARY_ROLE,reference=reference,task=task,source_title=source['title'],
        source_observed_at=observed_at or source['created_at'],
        source_time_kind='IMPORTED_DECLARED_OBSERVATION' if imported else 'LOCAL_OBSERVATION_RECORDED',
        summary_origin='IMPORTED_REPORT' if imported else 'LOCAL_INTERPRETATION',
        imported_contexts=list(imported_contexts),contracts=contracts if contracts is not None else _contracts())
    encoded=desk._json(metadata)
    if len(encoded.encode('utf-8'))>32768:raise ValueError('SOURCE_SUMMARY_METADATA_LIMIT')
    used=db.execute('SELECT COALESCE(SUM(length(CAST(metadata_json AS BLOB))),0) FROM wb_source_summaries').fetchone()[0]
    if used+len(encoded.encode('utf-8'))>8*1024*1024:raise ValueError('SOURCE_SUMMARY_STORAGE_LIMIT')
    db.execute('INSERT INTO wb_source_summaries VALUES(?,?,?,?)',(row['id'],task,encoded,_binding(row,metadata)))
    clip=wb.capture_source(source['source'],title=source['title'],note=summary,quote=reference['quote'],
        reference={key:reference[key] for key in ('session','observation_id','version','offset')},
        occurrence=row['id'],discovery_context='Attributed external source summary; never a user decision')
    return wb._result('SOURCE_SUMMARY_SAVED',observation_id=row['id'],source_id=clip['source_id'],
        summary=summary_view(db,row),authority='NONE')


def summarize_source(session,observation_id,expected_version,quote,summary,offset=None,task=''):
    wb=_wb();summary=_text(summary,4000);task=wb._key(task) if task else ''
    with wb._db(write=True) as db:
        source=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',(observation_id,wb._key(session))).fetchone()
        if source is None:raise ValueError('OBSERVATION_NOT_FOUND')
        if summary_view(db,source) is not None:raise ValueError('SOURCE_SUMMARY_SELECT_ORIGINAL_REQUIRED')
        reference=wb._evidence_reference(db,dict(session=session,observation_id=observation_id,
            version=expected_version,quote=quote,offset=offset),source['source'])
        return _save(db,source,reference,summary,task)


def source_report(observation_id,task=''):
    wb=_wb()
    with wb._db() as db:
        row=db.execute('SELECT * FROM wb_observations WHERE id=?',(observation_id,)).fetchone()
        view=summary_view(db,row) if row else None
        if not view or view['state']!='SOURCE_BOUND':raise ValueError('SOURCE_REPORT_INTACT_SUMMARY_REQUIRED')
        reference=view['source']['reference']
        source=db.execute('SELECT * FROM wb_observations WHERE id=?',(reference['observation_id'],)).fetchone()
        context=_user_context(db,wb._key(task)) if task else view['current_user_context']
        snapshot=_snapshot(context)
        contexts=list(view['imported_user_context_snapshots'])
        if snapshot is not None and snapshot not in contexts:contexts.append(snapshot)
        if len(contexts)>8:raise ValueError('SOURCE_REPORT_CONTEXT_LIMIT')
        packet=dict(schema=REPORT_SCHEMA,authority='NONE',
            external_source=dict(role=ROLE,origin=source['source'],title=source['title'],text=source['body'],
                content_version=source['version'],observed_at=view['source']['observed_at']),
            interpretation=dict(role=SUMMARY_ROLE,text=row['body'],quote=reference['quote'],quote_offset=reference['offset']),
            user_context_snapshot=snapshot,
            source_context_history=view['imported_user_context_snapshots'],
            contracts=[{key:item[key] for key in ('path','source_version','test_path','test_version','implementation_path','implementation_version')} for item in view['contracts']])
        if len(desk._json(packet).encode('utf-8'))>MAX_REPORT:raise ValueError('SOURCE_REPORT_EXPORT_LIMIT')
        return wb._result('SOURCE_REPORT',report=packet,authority='NONE')


def _decode(report):
    if isinstance(report,str):
        if len(report.encode('utf-8'))>MAX_REPORT:raise ValueError('SOURCE_REPORT_IMPORT_LIMIT')
        def unique(rows):
            result={}
            for key,value in rows:
                if key in result:raise ValueError('SOURCE_REPORT_DUPLICATE_FIELD')
                result[key]=value
            return result
        try:report=json.loads(report,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('SOURCE_REPORT_INVALID')))
        except (ValueError,RecursionError):raise ValueError('SOURCE_REPORT_INVALID') from None
    try:encoded=desk._json(report)
    except (TypeError,ValueError,RecursionError):raise ValueError('SOURCE_REPORT_INVALID') from None
    if len(encoded.encode('utf-8'))>MAX_REPORT:raise ValueError('SOURCE_REPORT_IMPORT_LIMIT')
    fields={'schema','authority','external_source','interpretation','user_context_snapshot','source_context_history','contracts'}
    if not isinstance(report,dict) or set(report)!=fields or report['schema']!=REPORT_SCHEMA or report['authority']!='NONE':
        raise ValueError('SOURCE_REPORT_INVALID')
    return report


def import_source_report(report,task=''):
    wb=_wb();packet=_decode(report);task=wb._key(task) if task else ''
    source=packet['external_source'];interpretation=packet['interpretation'];context=packet['user_context_snapshot']
    if (not isinstance(source,dict) or set(source)!={'role','origin','title','text','content_version','observed_at'} or source['role']!=ROLE
            or not isinstance(interpretation,dict) or set(interpretation)!={'role','text','quote','quote_offset'} or interpretation['role']!=SUMMARY_ROLE):
        raise ValueError('SOURCE_REPORT_ROLE_OR_FIELDS_INVALID')
    for field,limit in [('origin',2048),('title',200),('text',wb.MAX_BODY),('observed_at',80)]:_text(source[field],limit,optional=field=='title')
    if not wb._date(source['observed_at']):raise ValueError('SOURCE_REPORT_OBSERVATION_TIME_REQUIRED')
    if source['content_version']!=desk._sha(source['text']):raise ValueError('SOURCE_REPORT_ORIGINAL_VERSION_CHANGED')
    summary=_text(interpretation['text'],4000);quote=_text(interpretation['quote'],2400);offset=interpretation['quote_offset']
    if type(offset) is not int or offset<0 or source['text'][offset:offset+len(quote)]!=quote:
        raise ValueError('SOURCE_REPORT_EXACT_QUOTE_REQUIRED')
    history=packet['source_context_history']
    if not isinstance(history,list) or len(history)>8:raise ValueError('SOURCE_REPORT_CONTEXT_LIMIT')
    contexts=[]
    for context in ([context] if context is not None else [])+history:
        if (not isinstance(context,dict) or set(context)!={'role','title','text','recorded_at','content_version','authority'}
                or context['role']!='HISTORICAL_TASK_INPUT_SNAPSHOT' or context['authority']!='NONE'):
            raise ValueError('SOURCE_REPORT_CONTEXT_NOT_ACTIVE')
        for field,limit in [('title',180),('text',desk.MAX_TEXT),('recorded_at',80)]:_text(context[field],limit,optional=field=='text')
        if (not wb._date(context['recorded_at']) or context['content_version']!=desk._sha(desk._json([context['title'],context['text'],context['recorded_at']]))):
            raise ValueError('SOURCE_REPORT_CONTEXT_VERSION_CHANGED')
        if context not in contexts:contexts.append(context)
    if len(contexts)>8:raise ValueError('SOURCE_REPORT_CONTEXT_LIMIT')
    references=packet['contracts']
    if not isinstance(references,list) or len(references)!=len(CONTRACTS):raise ValueError('SOURCE_REPORT_CONTRACT_REFERENCE_INVALID')
    seen=set()
    for ref in references:
        if (not isinstance(ref,dict) or set(ref)!={'path','source_version','test_path','test_version','implementation_path','implementation_version'}
                or (ref['path'],ref['test_path'],ref['implementation_path']) not in CONTRACTS or ref['path'] in seen
                or any(not isinstance(ref[key],str) or not re.fullmatch('[a-f0-9]{64}',ref[key]) for key in ('source_version','test_version','implementation_version'))):
            raise ValueError('SOURCE_REPORT_CONTRACT_REFERENCE_INVALID')
        seen.add(ref['path'])
    with wb._db(write=True) as db:
        original=wb.observe('imported-source-'+uuid.uuid4().hex,source['origin'],source['text'],title=source['title'])
        row=db.execute('SELECT * FROM wb_observations WHERE id=?',(original['observation_id'],)).fetchone()
        reference=dict(session=row['session'],observation_id=row['id'],version=row['version'],quote=quote,offset=offset)
        return _save(db,row,reference,summary,task,imported_contexts=contexts,contracts=references,
            observed_at=source['observed_at'],imported=True)


def delivery_sources(db,task,limit=32):
    _tables(db)
    total=db.execute('SELECT COUNT(*) FROM wb_source_summaries WHERE task=?',(task,)).fetchone()[0]
    rows=db.execute('SELECT o.* FROM wb_source_summaries s JOIN wb_observations o ON o.id=s.observation_id WHERE s.task=? ORDER BY s.rowid DESC LIMIT ?',
                    (task,limit)).fetchall()
    summaries=[]
    for row in rows:
        view=summary_view(db,row)
        summaries.append({key:view.get(key) for key in ('state','source_role','summary_role','summary','summary_origin','current_user_context','imported_user_context_snapshot','imported_user_context_snapshots','contracts')})
        source=view.get('source',{})
        summaries[-1]['source']={key:source.get(key) for key in ('origin','quote','offset','version','observed_at','observation_time_kind')}
    return dict(items=summaries,total=total,truncated=total>len(summaries),authority='NONE')
