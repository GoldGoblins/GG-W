"""Local source-bound guides and courses; learner records are separate data.

Templates arrange retained excerpts. They do not generate factual explanations
or start a model. Authored modules and their citations remain reviewable.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import time
import uuid

from backend import knowledge_atlas as atlas

SCHEMA='gg.knowledge-study.v1'
TEMPLATES={
    'OVERVIEW':('Overview','Selected source passages','Questions to investigate'),
    'GUIDED_QUESTIONS':('Learning question','Evidence from selected sources','Review and next question'),
    'WORKED_STEPS':('Starting point','Source-bound steps','Check and reflect'),
}
KINDS={'GUIDE','EXPLANATION','QUIZ','EXERCISE','CARD'}
MAX_MATERIALS=128
MAX_REVISIONS=512


def _encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def _text(value,limit,empty=False):
    if not isinstance(value,str) or len(value)>limit or '\0' in value or not empty and not value.strip():raise ValueError('STUDY_TEXT_INVALID')
    return value


def _citation(raw,root):
    fields={'source_id','revision','page','quote'}
    if not isinstance(raw,dict) or not fields<=set(raw) or set(raw)-fields-{'source_title','start','end'}:raise ValueError('STUDY_CITATION_INVALID')
    atlas._require_native_evidence(raw)
    _text(raw['source_id'],160);_text(raw['revision'],160);_text(raw['quote'],4000)
    if type(raw['page']) is not int:raise ValueError('STUDY_CITATION_INVALID')
    page=atlas.source_page(raw['source_id'],raw['page'],root=root,revision=raw['revision'])
    if page.get('status')!='PAGE_TEXT':raise ValueError('STUDY_ORIGINAL_UNAVAILABLE')
    if raw['quote'] not in page['text']:raise ValueError('STUDY_QUOTE_NOT_ON_PAGE')
    if 'start' in raw or 'end' in raw:
        start,end=raw.get('start'),raw.get('end')
        if type(start) is not int or type(end) is not int or not 0<=start<end<=len(page['text']) or page['text'][start:end]!=raw['quote']:
            raise ValueError('STUDY_SOURCE_SPAN_INVALID')
    else:
        start=page['text'].index(raw['quote']);end=start+len(raw['quote'])
        if page['text'].find(raw['quote'],start+1)>=0:raise ValueError('STUDY_SOURCE_SPAN_REQUIRED')
    return dict(raw,source_title=page['source_title'],start=start,end=end)


def _validate(payload,root):
    if not isinstance(payload,dict) or set(payload)!={'schema','title','audience','level','subject','instructions','template','sources','modules'} or payload['schema']!=SCHEMA:
        raise ValueError('STUDY_SCHEMA_INVALID')
    result=copy.deepcopy(payload)
    for field in ('title','audience','level','subject'):_text(result[field],240)
    _text(result['instructions'],4000,True)
    if result['template'] not in TEMPLATES:raise ValueError('STUDY_TEMPLATE_UNKNOWN')
    sources=result['sources']
    if not isinstance(sources,list) or not 1<=len(sources)<=16:raise ValueError('STUDY_SOURCES_REQUIRED')
    result['sources']=[_citation(s,root) for s in sources]
    modules=result['modules']
    if not isinstance(modules,list) or not 1<=len(modules)<=32:raise ValueError('STUDY_MODULES_REQUIRED')
    seen=set()
    for module in modules:
        fields={'key','title','kind','markdown','sources','requires','quiz'}
        if not isinstance(module,dict) or set(module) not in (fields,fields|{'card'}):raise ValueError('STUDY_MODULE_INVALID')
        _text(module['key'],64);_text(module['title'],240);_text(module['markdown'],16000)
        if module['key'] in seen or module['kind'] not in KINDS:raise ValueError('STUDY_MODULE_INVALID')
        refs=module['sources'];requires=module['requires']
        if not isinstance(refs,list) or not refs or any(type(i) is not int or not 0<=i<len(sources) for i in refs) or len(set(refs))!=len(refs):raise ValueError('STUDY_MODULE_SOURCES_REQUIRED')
        if not isinstance(requires,list) or len(requires)>32 or any(not isinstance(k,str) or k not in seen for k in requires):raise ValueError('STUDY_MODULE_ORDER_INVALID')
        if len(set(requires))!=len(requires):raise ValueError('STUDY_MODULE_ORDER_INVALID')
        quiz=module['quiz']
        if module['kind']=='QUIZ':
            if not isinstance(quiz,dict) or set(quiz)!={'question','choices','answer','explanation'}:raise ValueError('STUDY_QUIZ_INVALID')
            _text(quiz['question'],2000);_text(quiz['explanation'],4000)
            if not isinstance(quiz['choices'],list) or not 2<=len(quiz['choices'])<=6 or type(quiz['answer']) is not int or not 0<=quiz['answer']<len(quiz['choices']):raise ValueError('STUDY_QUIZ_INVALID')
            for choice in quiz['choices']:_text(choice,2000)
            if len(set(quiz['choices']))!=len(quiz['choices']):raise ValueError('STUDY_QUIZ_INVALID')
        elif quiz is not None:raise ValueError('STUDY_QUIZ_INVALID')
        card=module.get('card')
        if module['kind']=='CARD':
            if not isinstance(card,dict) or set(card)!={'front','back','hint'}:raise ValueError('STUDY_CARD_INVALID')
            _text(card['front'],2000);_text(card['back'],4000);_text(card['hint'],2000,True)
        elif card is not None:raise ValueError('STUDY_CARD_INVALID')
        seen.add(module['key'])
    if len(_encoded(result).encode('utf-8'))>256*1024:raise ValueError('STUDY_SIZE_LIMIT')
    return result


def draft(sources,*,title,audience,level,subject,instructions='',template='OVERVIEW',root=None):
    """An explicit extractive draft, preserving selected source Markdown."""
    modules=[]
    if not isinstance(sources,list) or not 1<=len(sources)<=16:raise ValueError('STUDY_SOURCES_REQUIRED')
    for i,source in enumerate(sources):
        quote=source.get('quote','') if isinstance(source,dict) else ''
        if template=='GUIDED_QUESTIONS':quote='Vilket stöd ger källan för '+subject+'?\n\n'+quote+'\n\nVilka frågor återstår?'
        elif template=='WORKED_STEPS':quote='Steg '+str(i+1)+' i det bevarade underlaget:\n\n'+quote+'\n\nKontrollera steget mot originalet innan du går vidare.'
        modules.append(dict(key='section-'+str(i+1),title=subject+' '+str(i+1),kind='GUIDE',
            markdown=quote,sources=[i],requires=[],quiz=None))
    return _validate(dict(schema=SCHEMA,title=title,audience=audience,level=level,subject=subject,
        instructions=instructions,template=template,sources=sources,modules=modules),root)


def _tables(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS study_material(id TEXT NOT NULL,revision TEXT NOT NULL,previous TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(id,revision));
        CREATE TABLE IF NOT EXISTS study_learners(id TEXT PRIMARY KEY,label TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS study_progress(id TEXT PRIMARY KEY,learner TEXT NOT NULL,material TEXT NOT NULL,revision TEXT NOT NULL,module TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL);
    ''')


def _material(db,material,revision=None):
    row=db.execute('SELECT * FROM study_material WHERE id=?'+(' AND revision=?' if revision else '')+' ORDER BY rowid DESC LIMIT 1',
                   (material,revision) if revision else (material,)).fetchone()
    if not row:raise ValueError('STUDY_MATERIAL_NOT_FOUND')
    return dict(row)


def save(payload,*,root=None,material=None,expected_revision=None):
    clean=_validate(payload,root);body=_encoded(clean)
    with atlas._LOCK,atlas._db(root) as db:
        _tables(db);db.execute('BEGIN IMMEDIATE')
        if material:
            old=_material(db,material)
            if old['revision']!=expected_revision:raise ValueError('STUDY_REVISION_CHANGED')
            previous=old['revision']
        else:
            if expected_revision is not None:raise ValueError('STUDY_REVISION_CHANGED')
            if db.execute('SELECT count(DISTINCT id) FROM study_material').fetchone()[0]>=MAX_MATERIALS:raise ValueError('STUDY_LIBRARY_LIMIT')
            material='study-'+uuid.uuid4().hex;previous=''
        # A restored older body gets a new immutable revision. Re-saving an
        # unchanged head stays idempotent and cannot silently move the head.
        revision=previous if material and previous and old['body']==body else hashlib.sha256(_encoded([body,previous]).encode('utf-8')).hexdigest()
        if not db.execute('SELECT 1 FROM study_material WHERE id=? AND revision=?',(material,revision)).fetchone():
            if db.execute('SELECT count(*) FROM study_material').fetchone()[0]>=MAX_REVISIONS:raise ValueError('STUDY_HISTORY_LIMIT')
            db.execute('INSERT INTO study_material VALUES(?,?,?,?,?)',(material,revision,previous,body,time.time()))
        atlas._store_limit(db,atlas._root(root))
    return open_material(material,revision=revision,root=root)


def library(*,root=None):
    with atlas._LOCK,atlas._db(root) as db:
        _tables(db)
        rows=db.execute('SELECT * FROM study_material m WHERE NOT EXISTS(SELECT 1 FROM study_material n WHERE n.id=m.id AND n.rowid>m.rowid) ORDER BY rowid DESC LIMIT 128')
        items=[dict(id=r['id'],revision=r['revision'],**{k:json.loads(r['body'])[k] for k in ('title','audience','level','subject','template')}) for r in rows]
        learners=[dict(r) for r in db.execute('SELECT * FROM study_learners ORDER BY rowid LIMIT 128')]
    return dict(status='STUDY_LIBRARY',items=items,learners=learners,network_requests=0,model_calls=0)


def open_material(material,*,revision=None,learner=None,root=None):
    with atlas._LOCK,atlas._db(root) as db:
        _tables(db);record=_material(db,material,revision);latest=_material(db,material);body=json.loads(record['body'])
        history=[dict(r) for r in db.execute('SELECT revision,previous,created FROM study_material WHERE id=? ORDER BY rowid DESC LIMIT 512',(material,))]
        rows=[dict(r) for r in db.execute('SELECT module,body FROM study_progress WHERE learner=? AND material=? AND revision=? ORDER BY rowid',(learner,material,record['revision']))] if learner else []
    progress={r['module']:json.loads(r['body']) for r in rows}
    freshness=[]
    for source in body['sources']:
        page=atlas.source_page(source['source_id'],source['page'],root=root,revision=source['revision'])
        state='MISSING' if page.get('status')!='PAGE_TEXT' else 'HISTORICAL' if page.get('historical') else 'CURRENT'
        freshness.append(dict(source_id=source['source_id'],revision=source['revision'],page=source['page'],state=state))
    return dict(status='STUDY_MATERIAL',id=material,revision=record['revision'],material=body,history=history,
        historical=latest['revision']!=record['revision'],learner=learner,progress=progress,source_states=freshness,
        resume_module=rows[-1]['module'] if rows else body['modules'][0]['key'],
        action_authority='NONE',network_requests=0,model_calls=0,
        content_status='AUTHORED_WITH_EXACT_QUOTES_NOT_AUTOMATIC_FACT_VALIDATION',
        learning_status='RECORDED_ACTIVITY_NOT_PROOF_OF_UNDERSTANDING')


def add_learner(label,*,root=None):
    label=_text(label,120)
    with atlas._LOCK,atlas._db(root) as db:
        _tables(db)
        if db.execute('SELECT count(*) FROM study_learners').fetchone()[0]>=128:raise ValueError('STUDY_LEARNER_LIMIT')
        learner='learner-'+uuid.uuid4().hex
        db.execute('INSERT INTO study_learners VALUES(?,?)',(learner,label));atlas._store_limit(db,atlas._root(root))
    return dict(status='STUDY_LEARNER',id=learner,label=label)


def record_progress(material,revision,learner,module,*,answer=None,complete=False,note='',root=None):
    for value,limit in ((material,160),(revision,160),(learner,160),(module,64)):_text(value,limit)
    if type(complete) is not bool:raise ValueError('STUDY_PROGRESS_INVALID')
    _text(note,4000,True)
    with atlas._LOCK,atlas._db(root) as db:
        _tables(db);db.execute('BEGIN IMMEDIATE');record=_material(db,material,revision);body=json.loads(record['body'])
        if not db.execute('SELECT 1 FROM study_learners WHERE id=?',(learner,)).fetchone():raise ValueError('STUDY_LEARNER_NOT_FOUND')
        selected=next((m for m in body['modules'] if m['key']==module),None)
        if not selected:raise ValueError('STUDY_MODULE_NOT_FOUND')
        previous={r['module']:json.loads(r['body']) for r in db.execute('SELECT module,body FROM study_progress WHERE learner=? AND material=? AND revision=? ORDER BY rowid',(learner,material,revision))}
        if any(not previous.get(k,{}).get('complete') for k in selected['requires']):raise ValueError('STUDY_PREREQUISITE_INCOMPLETE')
        correct=None;feedback='SELF_REPORTED_ACTIVITY'
        if selected['kind']=='QUIZ':
            if type(answer) is not int or not 0<=answer<len(selected['quiz']['choices']):raise ValueError('STUDY_ANSWER_REQUIRED')
            correct=answer==selected['quiz']['answer'];complete=correct
            feedback=selected['quiz']['explanation']
        elif selected['kind']=='CARD':
            if answer not in ('REVEALED','RECALLED','AGAIN'):raise ValueError('STUDY_CARD_REVIEW_REQUIRED')
            complete=answer=='RECALLED';feedback='SELF_ASSESSED_CARD_RECALL_NOT_VERIFIED_UNDERSTANDING'
        elif answer is not None:_text(answer,4000,True)
        value=dict(complete=complete,answer=answer,correct=correct,note=note,feedback=feedback,recorded_at=time.time())
        if db.execute('SELECT count(*) FROM study_progress').fetchone()[0]>=8192:raise ValueError('STUDY_PROGRESS_HISTORY_LIMIT')
        db.execute('INSERT INTO study_progress VALUES(?,?,?,?,?,?,?)',('progress-'+uuid.uuid4().hex,learner,material,revision,module,_encoded(value),time.time()))
        atlas._store_limit(db,atlas._root(root))
    return open_material(material,revision=revision,learner=learner,root=root)


def markdown(material,revision,*,root=None):
    record=open_material(material,revision=revision,root=root);body=record['material'];parts=['# '+body['title'],
        'Audience: '+body['audience']+'\nLevel: '+body['level']+'\nSubject: '+body['subject'],
        'Instructions: '+body['instructions'],'Structure: '+' / '.join(TEMPLATES[body['template']]),
        'Source-bound authored guide; exact citations do not establish factual or educational correctness.']
    for module in body['modules']:
        parts+=['## '+module['title'],module['markdown']]
        if module['quiz']:
            q=module['quiz'];parts+=[q['question'],'\n'.join(str(i+1)+'. '+s for i,s in enumerate(q['choices'])),'Expected: '+str(q['answer']+1)+'\n'+q['explanation']]
        if module.get('card'):
            card=module['card'];parts+=['Card: '+card['front'],'Hint: '+card['hint'],'Answer: '+card['back']]
        parts+=['Sources: '+', '.join('[S'+str(i+1)+']' for i in module['sources'])]
    for i,source in enumerate(body['sources']):
        parts+=['### S'+str(i+1)+' — '+source['source_title']+' · page '+str(source['page']),source['quote']]
    return dict(status='STUDY_MARKDOWN',id=record['id'],revision=record['revision'],text='\n\n'.join(parts)+'\n',source_states=record['source_states'])


def command(op,payload,*,root=None):
    try:
        if not isinstance(payload,dict):raise ValueError('STUDY_REQUEST_INVALID')
        if op=='study-library':return library(root=root)
        if op=='study-draft':return dict(status='STUDY_DRAFT',material=draft(root=root,**payload),generation='LOCAL_EXTRACTIVE_TEMPLATE_NO_MODEL')
        if op=='study-save':return save(payload.get('material'),root=root,material=payload.get('id'),expected_revision=payload.get('expected_revision'))
        if op=='study-open':return open_material(payload.get('id'),revision=payload.get('revision'),learner=payload.get('learner'),root=root)
        if op=='study-learner':return add_learner(payload.get('label'),root=root)
        if op=='study-progress':return record_progress(payload.get('id'),payload.get('revision'),payload.get('learner'),payload.get('module'),answer=payload.get('answer'),complete=payload.get('complete',False),note=payload.get('note',''),root=root)
        if op=='study-markdown':return markdown(payload.get('id'),payload.get('revision'),root=root)
        if op=='study-source':
            source=_citation(payload.get('source'),root)
            page=atlas.source_page(source['source_id'],source['page'],revision=source['revision'],root=root)
            start,end=source['start'],source['end'];prefix_end=min(end,start+2000)
            return dict(status='STUDY_SOURCE',source=dict(source,
                citation_span=dict(start=start,end=end,quote=source['quote']),
                selection_coverage='FULL' if prefix_end==end else 'PREFIX',
                selection=dict(start=start,end=prefix_end,quote=page['text'][start:prefix_end])))
        raise ValueError('STUDY_OPERATION_UNKNOWN')
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,RecursionError,OverflowError) as exc:
        return dict(status='ERROR',reason=str(exc) if isinstance(exc,ValueError) else 'STUDY_UNAVAILABLE',action_authority='NONE')
