"""Exact, attributed claim links over retained Workbench observations.

SOURCE_BOUND describes a reproducible citation, not verified truth. Relations
are explicit reviewer assertions. This module never fetches sources, executes
their instructions, or promotes research methods.
"""
from __future__ import annotations

import json

from backend import research_desk as desk

MAX_CLAIMS = 4096
MAX_TASK_CLAIMS = 512
MAX_CITATIONS = 32
MAX_CLAIM_TEXT_BYTES = 16 * 1024 * 1024
MAX_CITATION_TEXT_BYTES = 16 * 1024 * 1024
PARTS = {'POST', 'QUOTE', 'ARTICLE', 'IMAGE', 'VIDEO', 'PRIMARY', 'DOCUMENT', 'CODE', 'OTHER'}
RELATIONS = {'SUPPORTS', 'CONTRADICTS', 'CONTEXT'}


def _workbench():
    # Lazy to keep the existing desk/workbench import graph acyclic.
    from backend import research_workbench
    return research_workbench


def _tables(db):
    # Individual DDL statements preserve the caller's writer transaction.
    db.execute('''CREATE TABLE IF NOT EXISTS wb_claims(
        id TEXT PRIMARY KEY, task TEXT NOT NULL, statement TEXT NOT NULL,
        note TEXT NOT NULL, created_at TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS wb_claims_task ON wb_claims(task,created_at)')
    db.execute('''CREATE TABLE IF NOT EXISTS wb_claim_citations(
        id TEXT PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES wb_claims(id),
        session TEXT NOT NULL, observation_id TEXT NOT NULL REFERENCES wb_observations(id),
        version TEXT NOT NULL, quote TEXT NOT NULL, start_offset INTEGER NOT NULL,
        end_offset INTEGER NOT NULL, source_part TEXT NOT NULL, relation TEXT NOT NULL,
        limitation TEXT NOT NULL, created_at TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS wb_citations_claim ON wb_claim_citations(claim_id)')


def _text(value, limit, *, optional=False, strip=True):
    if not isinstance(value, str) or '\0' in value or len(value) > limit:
        raise ValueError('CLAIM_TEXT_INVALID_OR_TOO_LARGE')
    if not optional and not value.strip():
        raise ValueError('CLAIM_TEXT_REQUIRED')
    return _workbench()._redact(value.strip() if strip else value)


def create_claim(task, statement, note=''):
    wb = _workbench()
    task = wb._key(task)
    statement, note = _text(statement, 4000), _text(note, 2000, optional=True)
    claim_id = desk._id('claim', json.dumps([task, statement], ensure_ascii=False))
    with wb._db(write=True) as db:
        _tables(db)
        existing = db.execute('SELECT 1 FROM wb_claims WHERE id=?', (claim_id,)).fetchone()
        if not existing:
            if db.execute('SELECT COUNT(*) FROM wb_claims').fetchone()[0] >= MAX_CLAIMS:
                raise ValueError('CLAIM_STORAGE_LIMIT')
            if db.execute('SELECT COUNT(*) FROM wb_claims WHERE task=?', (task,)).fetchone()[0] >= MAX_TASK_CLAIMS:
                raise ValueError('TASK_CLAIM_LIMIT')
            used = db.execute('SELECT COALESCE(SUM(length(CAST(statement AS BLOB))+length(CAST(note AS BLOB))),0) FROM wb_claims').fetchone()[0]
            if used + len((statement+note).encode('utf-8')) > MAX_CLAIM_TEXT_BYTES:
                raise ValueError('CLAIM_TEXT_STORAGE_LIMIT')
            db.execute('INSERT INTO wb_claims VALUES(?,?,?,?,?)',
                       (claim_id, task, statement, note, desk._now()))
    return wb._result('CLAIM_EXISTS' if existing else 'CLAIM_CREATED', claim_id=claim_id,
                      state='PROPOSED', verified=False, authority='NONE')


def cite_claim(claim_id, session, observation_id, quote, source_part='DOCUMENT',
               relation='SUPPORTS', limitation='', offset=None, expected_version='', context_before='', context_after=''):
    wb = _workbench()
    session = wb._key(session)
    quote = _text(quote, 2400, strip=False)
    limitation = _text(limitation, 2000, optional=True)
    if source_part not in PARTS or relation not in RELATIONS:
        raise ValueError('CLAIM_SOURCE_PART_OR_RELATION_INVALID')
    with wb._db(write=True) as db:
        _tables(db)
        claim = db.execute('SELECT task FROM wb_claims WHERE id=?', (claim_id,)).fetchone()
        if not claim:
            raise ValueError('CLAIM_NOT_FOUND')
        source = db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
                            (observation_id, session)).fetchone()
        if not source:
            raise ValueError('OBSERVATION_NOT_FOUND')
        if desk._sha(source['body']) != source['version']:
            raise ValueError('OBSERVATION_CORRUPT')
        if not isinstance(expected_version,str):raise ValueError('CITATION_VERSION_INVALID')
        if expected_version and expected_version!=source['version']:
            raise ValueError('CITATION_VERSION_CHANGED')
        for context in (context_before,context_after):
            if not isinstance(context,str) or len(context)>64 or '\0' in context:raise ValueError('CITATION_CONTEXT_INVALID')
        if offset is None:
            offset = source['body'].find(quote)
            if offset >= 0 and source['body'].find(quote, offset + 1) >= 0:
                raise ValueError('AMBIGUOUS_QUOTE_REQUIRE_OFFSET')
        if type(offset) is not int or offset < 0 or source['body'][offset:offset+len(quote)] != quote:
            raise ValueError('EXACT_SOURCE_QUOTE_REQUIRED')
        if source['body'][max(0,offset-len(context_before)):offset]!=context_before or source['body'][offset+len(quote):offset+len(quote)+len(context_after)]!=context_after:
            raise ValueError('CITATION_CONTEXT_CHANGED')
        citation_id = desk._id('citation', json.dumps([
            claim_id, session, observation_id, source['version'], offset, quote, source_part, relation]))
        existing = db.execute('SELECT limitation FROM wb_claim_citations WHERE id=?', (citation_id,)).fetchone()
        updated = existing is not None and existing['limitation'] != limitation
        if not existing or updated:
            if not existing and db.execute('SELECT COUNT(*) FROM wb_claim_citations WHERE claim_id=?',
                          (claim_id,)).fetchone()[0] >= MAX_CITATIONS:
                raise ValueError('CLAIM_CITATION_LIMIT')
            used = db.execute('SELECT COALESCE(SUM(length(CAST(quote AS BLOB))+length(CAST(limitation AS BLOB))),0) FROM wb_claim_citations').fetchone()[0]
            delta = (len(limitation.encode('utf-8')) - len(existing['limitation'].encode('utf-8'))
                     if existing else len((quote+limitation).encode('utf-8')))
            # Shrinking annotations must remain possible when a store is already over quota.
            if delta > 0 and used + delta > MAX_CITATION_TEXT_BYTES:
                raise ValueError('CITATION_TEXT_STORAGE_LIMIT')
            if updated:
                db.execute('UPDATE wb_claim_citations SET limitation=? WHERE id=?', (limitation, citation_id))
            else:
                db.execute('INSERT INTO wb_claim_citations VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           (citation_id, claim_id, session, observation_id, source['version'], quote,
                            offset, offset+len(quote), source_part, relation, limitation, desk._now()))
    status = 'CITATION_UPDATED' if updated else ('CITATION_EXISTS' if existing else 'CITATION_RECORDED')
    return wb._result(status,
                      claim_id=claim_id, citation_id=citation_id, verified=False, authority='NONE')


def claims(task='', limit=96):
    wb = _workbench()
    if task:
        task = wb._key(task)
    if type(limit) is not int or not 1 <= limit <= 512:
        raise ValueError('CLAIM_VIEW_LIMIT_INVALID')
    with wb._db(write=True) as db:
        _tables(db)
        where, values = (' WHERE task=?', [task]) if task else ('', [])
        total = db.execute('SELECT COUNT(*) FROM wb_claims'+where, values).fetchone()[0]
        rows = db.execute('SELECT * FROM wb_claims'+where+' ORDER BY rowid DESC LIMIT ?',
                          values+[limit]).fetchall()
        result = []
        for row in rows:
            citations = []
            for citation in db.execute('''SELECT c.*,o.body,o.source,o.title source_title,o.version current_version,
                    o.session current_session FROM wb_claim_citations c
                    LEFT JOIN wb_observations o ON o.id=c.observation_id
                    WHERE c.claim_id=? ORDER BY c.rowid''', (row['id'],)):
                current = (citation['body'] is not None and
                           citation['session'] == citation['current_session'] and
                           citation['version'] == citation['current_version'] and
                           desk._sha(citation['body']) == citation['current_version'] and
                           citation['body'][citation['start_offset']:citation['end_offset']] == citation['quote'])
                citations.append(dict(id=citation['id'], session=citation['session'],
                    observation_id=citation['observation_id'], version=citation['version'],
                    source=citation['source'] or '', title=wb._redact(citation['source_title'] or ''), quote=citation['quote'],
                    offset=citation['start_offset'], end_offset=citation['end_offset'],
                    source_part=citation['source_part'], relation=citation['relation'],
                    limitation=citation['limitation'], state='CURRENT' if current else 'STALE'))
            current = [c for c in citations if c['state'] == 'CURRENT']
            state = ('CONTESTED' if any(c['relation'] == 'CONTRADICTS' for c in current) else
                     'SOURCE_BOUND' if any(c['relation'] == 'SUPPORTS' for c in current) else 'PROPOSED')
            result.append(dict(id=row['id'], task=row['task'], statement=row['statement'],
                note=row['note'], created_at=row['created_at'], state=state, citations=citations,
                stale_citations=sum(c['state'] == 'STALE' for c in citations), verified=False,review=_review_view(db,row['id'])))
    return wb._result('READY', claims=result, total=total, truncated=total > len(result),
                      authority='NONE', scope='Exact stored material only; external source freshness and truth are not established')


def delivery_summary(task, batch_id=''):
    """A review sheet without private receipt, observation or version handles."""
    wb = _workbench()
    task = wb._key(task)
    checks = wb.requirements(task)
    evidence = claims(task, limit=MAX_TASK_CLAIMS)
    coverage = wb.task_coverage(task, batch_id)
    from backend import research_source_reports
    with wb._db() as db:source_summaries=research_source_reports.delivery_sources(db,task)
    source_counts = coverage['source_counts']
    claim_counts = dict(proposed=0, source_bound=0, contested=0, stale_citations=0)
    for claim in evidence['claims']:
        claim_counts[claim['state'].lower()] += 1
        claim_counts['stale_citations'] += claim['stale_citations']
    tests_pass = bool(checks) and all(c['state'] == 'PASS' for c in checks)
    ready = (tests_pass and not claim_counts['proposed'] and not claim_counts['contested'] and
             not claim_counts['stale_citations'] and
             coverage['complete'])
    return wb._result('READY_FOR_REVIEW' if ready else 'UNVERIFIED', authority='NONE',
        scope='Declared tests and retained source links; no execution or publishing authority',
        tests_passed=tests_pass, source_counts=source_counts, all_source_counts=source_counts, claim_counts=claim_counts,
        source_coverage_complete=coverage['complete'], batch_count=coverage['batch_count'],
        required_source_counts=coverage['required_source_counts'],
        cancelled_batches=coverage['cancelled_batches'],
        source_batches=[dict(title=batch['title'], state=batch['state'],
                             branch=batch['branch'], required=batch['required'], reason=batch['reason'],
                             complete=batch['complete'],
                             **{key: batch[key] for key in source_counts}) for batch in coverage['batches']],
        source_omissions=coverage['omissions'], source_omissions_total=coverage['omissions_total'],
        source_omissions_truncated=coverage['omissions_truncated'],
        checks=[dict(title=c['title'], state=c['state'], test_module=c['test_module'],
                     paths=c['paths'], duration_ms=(c['receipt'] or {}).get('duration_ms')) for c in checks],
        claims=[dict(statement=c['statement'], state=c['state'], verified=False,review=c['review'],
                     sources=[dict(source=v['source'], title=v['title'], source_part=v['source_part'],
                                   relation=v['relation'], state=v['state'], limitation=v['limitation'])
                              for v in c['citations']]) for c in evidence['claims']],
        source_summaries=source_summaries,
        usage=wb.usage(task), limitations=[
            'SOURCE_BOUND means an exact source link, not verified truth.',
            'A passing test covers only its declared files and assertions.',
            'Only explicitly linked batches and the requested batch are in scope; unlinked inventory is not inferred.',
            'READ queue status and excerpt usage do not establish review of every content part.',
            'Unknown cost remains unknown; no model quality or token savings are inferred.'])


def evidence_review(claim_id, case_id='', task=''):
    """One read snapshot of all existing quote relations; no verdict mutation.

    A stored quote survives damaged/missing originals. Only a verified exact
    stored revision supplies original context. This never establishes live
    source freshness, semantic support, source independence or factual truth.
    """
    wb = _workbench()
    if not isinstance(claim_id,str) or not claim_id or len(claim_id)>180 or '\0' in claim_id:
        raise ValueError('REVIEW_CLAIM_REQUIRED')
    if not isinstance(case_id,str) or len(case_id)>200 or '\0' in case_id:
        raise ValueError('REVIEW_CASE_INVALID')
    if task:task=wb._key(task)
    with wb._db() as db:
        _tables(db)
        # A single transaction binds statement, citations and source excerpts.
        if not db.in_transaction:db.execute('BEGIN')
        claim=db.execute('SELECT * FROM wb_claims WHERE id=?',(claim_id,)).fetchone()
        if not claim or task and claim['task']!=task:raise ValueError('REVIEW_CLAIM_NOT_FOUND')
        groups={kind:[] for kind in ('SUPPORTS','CONTRADICTS','CONTEXT')}
        cases=[];current_support=False
        rows=db.execute("""SELECT c.*,o.body,o.source,o.title,o.version current_version,
            o.session current_session,o.created_at source_recorded_at
            FROM wb_claim_citations c LEFT JOIN wb_observations o ON o.id=c.observation_id
            WHERE c.claim_id=? ORDER BY c.rowid LIMIT ?""",(claim_id,MAX_CITATIONS+1)).fetchall()
        if len(rows)>MAX_CITATIONS:raise ValueError('REVIEW_CITATION_LIMIT')
        for row in rows:
            same_identity=row['body'] is not None and row['session']==row['current_session']
            intact=same_identity and desk._sha(row['body'])==row['current_version']
            exact=(intact and row['version']==row['current_version'] and type(row['start_offset']) is int
                   and type(row['end_offset']) is int and 0<=row['start_offset']<row['end_offset']<=len(row['body'])
                   and row['body'][row['start_offset']:row['end_offset']]==row['quote'])
            state=('MISSING' if row['body'] is None else 'IDENTITY_CHANGED' if not same_identity else
                   'CORRUPT' if not intact else 'REVISION_CHANGED' if row['version']!=row['current_version'] else
                   'EXACT_STORED_REVISION' if exact else 'QUOTE_INVALID')
            passage=None;provenance={};later=[]
            if exact:
                first=max(0,row['start_offset']-240);last=min(len(row['body']),row['end_offset']+240)
                passage=dict(text=row['body'][first:last],start=first,end=last,quote_start=row['start_offset']-first,
                    quote_end=row['end_offset']-first,complete=first==0 and last==len(row['body']),basis='RETAINED_REDACTED_ORIGINAL')
                source=db.execute('SELECT * FROM wb_observations WHERE id=?',(row['observation_id'],)).fetchone()
                provenance=wb._provenance_view(db,source)
                later=[dict(version=r['version'],recorded_at=r['created_at']) for r in db.execute(
                    'SELECT version,created_at FROM wb_observations WHERE source=? AND rowid>(SELECT rowid FROM wb_observations WHERE id=?) ORDER BY rowid LIMIT 8',
                    (row['source'],row['observation_id']))]
            entry=dict(id=row['id'],relation=row['relation'],quote=row['quote'],offset=row['start_offset'],end_offset=row['end_offset'],
                version=row['version'],session=row['session'],observation_id=row['observation_id'],source_part=row['source_part'],
                limitation=row['limitation'],citation_recorded_at=row['created_at'],source=row['source'] or '',title=row['title'] or '',
                source_recorded_at=row['source_recorded_at'],current_version=row['current_version'] or '',integrity=state,
                source_revision=provenance.get('document_revision'),source_revision_kind=provenance.get('document_revision_kind','UNKNOWN'),
                original_passage=passage,related_later_reads=later,source_freshness='NOT_CHECKED',verified=False,
                retrieval=dict(operation='observation',session=row['session'],observation_id=row['observation_id'],expected_version=row['version'],offset=row['start_offset'],length=4000) if exact else None)
            groups[row['relation']].append(entry)
            current_support=current_support or exact and row['relation']=='SUPPORTS'
            if not exact:
                cases.append(dict(id='source:'+row['id'],kind='RESTORE_EXACT_SOURCE',citation_ids=[row['id']],
                    label='Återöppna det saknade eller ändrade originalet',
                    question='Det sparade citatet finns kvar, men rätt originalrevision kan inte kontrolleras. Vilket exakt underlag behöver återställas?',resolved=False))
        if groups['CONTRADICTS']:
            cases.insert(0,dict(id='contradiction',kind='WEIGH_CONTRADICTION',citation_ids=[r['id'] for r in rows],
                label='Bedöm motsägelsen mot stöd och bakgrund',
                question='Relationerna är deklarerade. Gäller texterna samma sak och villkor, och vilket underlag behövs för att bedöma skillnaden?',resolved=False))
        if not current_support:
            cases.append(dict(id='support',kind='ESTABLISH_SUPPORT',citation_ids=[],label='Pröva om påståendet har giltigt stöd',
                question='Inget aktuellt exakt stödcitat finns i urvalet. Vilket kontrollerbart stöd saknas?',resolved=False))
        cases.append(dict(id='meaning',kind='SEMANTIC_REVIEW',citation_ids=[r['id'] for r in rows],label='Pröva innebörden utan att likställa citat med fakta',
            question='Exakt textbindning visar vad den sparade källan säger. Styrker innehållet påståendet, och vilka osäkerheter återstår?',resolved=False))
        selected=next((c for c in cases if c['id']==case_id),None) if case_id else cases[0]
        if selected is None:raise ValueError('REVIEW_CASE_NOT_FOUND')
        result=wb._result('EVIDENCE_REVIEW',claim=dict(id=claim['id'],task=claim['task'],statement=claim['statement'],note=claim['note'],verified=False),
            source_lineage=_origin_view(db,claim_id,[row for values in groups.values() for row in values]),
            groups=groups,cases=cases,selected_case=selected,state='OPEN_REVIEW',verified=False,resolved=False,authority='NONE',
            limits=dict(citations=MAX_CITATIONS,context_characters_each_side=240,later_related_reads=8),
            scope='Exact retained redacted material only. Source relations are declarations; freshness and factual truth are not established.')
        if len(json.dumps(result,ensure_ascii=False).encode('utf-8'))>512*1024:raise ValueError('REVIEW_RESPONSE_LIMIT')
        return result


ORIGIN_RELATIONS={'PRIMARY','QUOTES','MIRROR','REVISION_OF','DERIVED_FROM','INDEPENDENT_CHECK'}
MAX_ORIGIN_LINKS=96

def _origin_tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wb_citation_origins(
        id TEXT PRIMARY KEY,claim_id TEXT NOT NULL REFERENCES wb_claims(id),
        child TEXT NOT NULL REFERENCES wb_claim_citations(id),parent TEXT,
        relation TEXT NOT NULL,note TEXT NOT NULL,bindings TEXT NOT NULL,created_at TEXT NOT NULL)''')

def _origin_binding(db,claim_id,citation_id):
    row=db.execute('''SELECT c.*,o.body,o.source,o.version actual_version,o.session actual_session
        FROM wb_claim_citations c LEFT JOIN wb_observations o ON o.id=c.observation_id
        WHERE c.id=? AND c.claim_id=?''',(citation_id,claim_id)).fetchone()
    if (row is None or row['body'] is None or row['session']!=row['actual_session']
            or row['version']!=row['actual_version'] or desk._sha(row['body'])!=row['version']
            or type(row['start_offset']) is not int or type(row['end_offset']) is not int
            or not 0<=row['start_offset']<row['end_offset']<=len(row['body'])
            or row['body'][row['start_offset']:row['end_offset']]!=row['quote']):
        raise ValueError('ORIGIN_EXACT_CITATION_REQUIRED')
    return {key:row[key] for key in ('id','session','observation_id','version','source','quote','start_offset','end_offset','source_part')}

def _origin_node(binding):
    return desk._id('origin',json.dumps([binding['session'],binding['observation_id'],binding['version']]))

def _origin_view(db,claim_id,citations):
    _origin_tables(db)
    bindings={}
    for row in citations:
        try:bindings[row['id']]=_origin_binding(db,claim_id,row['id'])
        except ValueError:pass
    stored=db.execute('SELECT * FROM wb_citation_origins WHERE claim_id=? ORDER BY rowid LIMIT ?',
                      (claim_id,MAX_ORIGIN_LINKS+1)).fetchall()
    if len(stored)>MAX_ORIGIN_LINKS:raise ValueError('ORIGIN_LINK_LIMIT')
    links=[];parents={};roots={};nodes={};independent={}
    for binding in bindings.values():nodes[_origin_node(binding)]=binding
    for row in stored:
        try:
            expected=[bindings[row['child']]]+([bindings[row['parent']]] if row['parent'] else [])
            valid=row['relation'] in ORIGIN_RELATIONS and json.loads(row['bindings'])==expected
        except (ValueError,TypeError,KeyError):valid=False
        link={key:row[key] for key in ('id','child','parent','relation','note','created_at')}
        link.update(state='EXACT_DECLARATION' if valid else 'STALE_DECLARATION',verified=False)
        links.append(link)
        if not valid:continue
        child=_origin_node(expected[0]);parent=_origin_node(expected[1]) if row['parent'] else ''
        if row['relation'] in {'PRIMARY','INDEPENDENT_CHECK'}:
            roots[child]=row['relation']
            if row['relation']=='INDEPENDENT_CHECK':
                control=independent.setdefault(child,dict(origin_group=child,citations=[],links=[],verified=False))
                if row['child'] not in control['citations']:control['citations'].append(row['child'])
                control['links'].append(row['id'])
        else:parents.setdefault(child,set()).add(parent)
    cache={}
    def ancestry(node,path=()):
        if node in cache:return cache[node]
        if node in path:return set(),True
        if node in roots:return {node},False
        if not parents.get(node):return set(),True
        found=set();unknown=False
        for parent in parents[node]:
            values,missing=ancestry(parent,path+(node,));found.update(values);unknown=unknown or missing
        cache[node]=(found,unknown);return found,unknown
    groups={};assignments=[];unknown_nodes=set()
    for row in citations:
        binding=bindings.get(row['id'])
        found,unknown=ancestry(_origin_node(binding)) if binding else (set(),True)
        if unknown:unknown_nodes.add(_origin_node(binding) if binding else row['observation_id'])
        assignments.append(dict(citation_id=row['id'],origin_groups=sorted(found),unknown_origin=unknown))
        for origin in found:
            group=groups.setdefault(origin,dict(id=origin,kind=roots[origin],source=nodes[origin]['source'],
                session=nodes[origin]['session'],observation_id=nodes[origin]['observation_id'],version=nodes[origin]['version'],citations=[],verified=False))
            group['citations'].append(row['id'])
    return dict(citations=len(citations),exact_citations=len(bindings),origin_groups=list(groups.values()),
        known_origin_groups=len(groups),unknown_origin_nodes=len(unknown_nodes),assignments=assignments,links=links,
        independent_controls=list(independent.values()),verified=False,authority='NONE',
        scope='Explicit retained-source declarations only. Different origins are not proof of independence; unknown origins stay unknown. Multi-origin derivations may appear in several groups.')

def relate_citations(claim_id,child,relation,parent='',note=''):
    wb=_workbench()
    if not isinstance(relation,str) or relation not in ORIGIN_RELATIONS or not isinstance(child,str) or not isinstance(parent,str):
        raise ValueError('ORIGIN_RELATION_INVALID')
    note=_text(note,1000)
    if (relation=='PRIMARY')!=(not bool(parent)):raise ValueError('ORIGIN_PARENT_REQUIRED')
    with wb._db(write=True) as db:
        _tables(db);_origin_tables(db)
        first=_origin_binding(db,claim_id,child);second=_origin_binding(db,claim_id,parent) if parent else None
        a,b=_origin_node(first),_origin_node(second) if second else ''
        if second and a==b:raise ValueError('ORIGIN_SELF_RELATION')
        if relation=='INDEPENDENT_CHECK' and first['source']==second['source']:
            raise ValueError('ORIGIN_INDEPENDENT_SOURCE_REQUIRED')
        rows=db.execute('SELECT * FROM wb_claim_citations WHERE claim_id=?',(claim_id,)).fetchall()
        current=_origin_view(db,claim_id,rows)
        graph={};root_nodes=set()
        for item in current['links']:
            if item['state']!='EXACT_DECLARATION':continue
            x=_origin_node(_origin_binding(db,claim_id,item['child']))
            if item['relation'] in {'PRIMARY','INDEPENDENT_CHECK'}:root_nodes.add(x)
            elif item['parent']:graph.setdefault(x,set()).add(_origin_node(_origin_binding(db,claim_id,item['parent'])))
        if relation in {'PRIMARY','INDEPENDENT_CHECK'}:
            if graph.get(a):raise ValueError('ORIGIN_ROOT_HAS_PARENT')
        else:
            if a in root_nodes:raise ValueError('ORIGIN_ROOT_HAS_PARENT')
            pending=[b];seen=set()
            while pending:
                node=pending.pop()
                if node==a:raise ValueError('ORIGIN_CYCLE')
                if node in seen:continue
                seen.add(node);pending.extend(graph.get(node,()))
        checked=[first]+([second] if second else [])
        encoded=json.dumps(checked,ensure_ascii=False,sort_keys=True)
        identity=desk._id('origin-link',json.dumps([claim_id,child,parent,relation,checked],sort_keys=True))
        previous=db.execute('SELECT note FROM wb_citation_origins WHERE id=?',(identity,)).fetchone()
        if previous:
            if previous['note']!=note:raise ValueError('ORIGIN_LINK_IMMUTABLE')
            return wb._result('ORIGIN_LINK_EXISTS',link_id=identity,verified=False,authority='NONE')
        if len(current['links'])>=MAX_ORIGIN_LINKS or db.execute('SELECT count(*) FROM wb_citation_origins').fetchone()[0]>=8192:
            raise ValueError('ORIGIN_LINK_LIMIT')
        used=db.execute('SELECT coalesce(sum(length(cast(bindings AS BLOB))+length(cast(note AS BLOB))),0) FROM wb_citation_origins').fetchone()[0]
        if used+len((encoded+note).encode('utf-8'))>16*1024*1024:raise ValueError('ORIGIN_STORAGE_LIMIT')
        db.execute('INSERT INTO wb_citation_origins VALUES(?,?,?,?,?,?,?,?)',
            (identity,claim_id,child,parent or None,relation,note,encoded,desk._now()))
    return wb._result('ORIGIN_LINK_RECORDED',link_id=identity,verified=False,authority='NONE')

def source_lineage(claim_id,task=''):
    review=evidence_review(claim_id,task=task)
    return _workbench()._result('SOURCE_LINEAGE',claim_id=claim_id,**review['source_lineage'])


# Explicit reviewer declarations. None of these labels grants factual truth or
# execution authority; exact source references remain independently checked.
REVIEW_KINDS={'FIRST_OBSERVATION','INTERPRETATION','CLASSIFICATION','CORRECTION',
    'CONFIRMATION','VERIFICATION','ACTION_PROPOSED','FOLLOWUP','CAUSAL_ASSESSMENT'}
CLAIM_TYPES={'UNKNOWN','OPINION','ANECDOTE','REPORTED_SPEECH','INTERPRETATION','VERIFIED_INFORMATION'}
CERTAINTIES={'UNKNOWN','UNVERIFIED','UNCERTAIN','REPORTED','CONFIRMED','REFUTED'}
FINDING_STATES={'OPEN','MISSING_EVIDENCE','FOLLOWUP_REQUIRED','RECHECKED','FALSE_ALARM','REJECTED'}
REVIEW_ROLES={'SUPPORTS','CONTRADICTS','UNRELATED','CONTEXT','OFFICIAL_STATUS','CAUSAL_SUPPORT'}
REVIEW_TIMES={'source_created','detected','interpreted','approved','completed','confirmed','verified',
    'event_at','published_at','fetched_at'}
MAX_REVIEW_EVENTS=128
MAX_REVIEW_REFS=4

def _review_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wb_claim_review_events(
        id TEXT PRIMARY KEY,claim_id TEXT NOT NULL REFERENCES wb_claims(id),
        previous TEXT,request TEXT NOT NULL,payload TEXT NOT NULL,
        payload_digest TEXT NOT NULL,received_at TEXT NOT NULL)""")
    db.execute('CREATE INDEX IF NOT EXISTS wb_claim_review_order ON wb_claim_review_events(claim_id)')
    db.execute("""CREATE TABLE IF NOT EXISTS wb_claim_review_replays(
        id TEXT PRIMARY KEY,event_id TEXT NOT NULL REFERENCES wb_claim_review_events(id),
        request TEXT NOT NULL,replayed_at TEXT NOT NULL)""")

def _review_key(value):
    import re
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,140}',value) or _text(value,140)!=value:
        raise ValueError('REVIEW_STABLE_KEY_INVALID')
    return value

def _review_json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

def _review_assessment(value):
    allowed={'claim_type','certainty','authority','popularity','presentation','record_kind',
        'finding_state','proposed_action','official_status','statement','observation_kind','causal_claim'}
    if not isinstance(value,dict) or set(value)-allowed:raise ValueError('REVIEW_ASSESSMENT_INVALID')
    clean={}
    enums={'claim_type':CLAIM_TYPES,'certainty':CERTAINTIES,'presentation':{'UNKNOWN','SOURCE_DOCUMENT','ARTISTIC_VISUALIZATION'},
        'record_kind':{'CLAIM','FINDING'},'finding_state':FINDING_STATES,
        'observation_kind':{'UNKNOWN','DEMONSTRATION','INCIDENT_REPORT'}}
    for key,item in value.items():
        if key in enums:
            if not isinstance(item,str) or item not in enums[key]:raise ValueError('REVIEW_ASSESSMENT_INVALID')
            clean[key]=item
        else:clean[key]=_text(item,2000,optional=True)
    return clean

def _review_time(value):
    if not isinstance(value,str) or len(value)>80:raise ValueError('REVIEW_DATE_INVALID')
    return _workbench()._date(value)

def _review_head(db,claim_id):
    row=db.execute('SELECT id FROM wb_claim_review_events WHERE claim_id=? ORDER BY rowid DESC LIMIT 1',(claim_id,)).fetchone()
    return row['id'] if row else ''

def _review_limit(db,claim_id,extra):
    if db.execute('SELECT count(*) FROM wb_claim_review_events WHERE claim_id=?',(claim_id,)).fetchone()[0]>=MAX_REVIEW_EVENTS:
        raise ValueError('REVIEW_EVENT_LIMIT')
    if db.execute('SELECT count(*) FROM wb_claim_review_events').fetchone()[0]>=8192:raise ValueError('REVIEW_STORAGE_LIMIT')
    used=db.execute('SELECT coalesce(sum(length(cast(payload AS BLOB))+length(cast(request AS BLOB))),0) FROM wb_claim_review_events').fetchone()[0]
    if extra>32768 or used+extra>16*1024*1024:raise ValueError('REVIEW_STORAGE_LIMIT')

def record_claim_event(claim_id,event_key,kind,note,expected_head='',times=None,assessment=None,evidence=None):
    wb=_workbench();_review_key(claim_id);_review_key(event_key)
    if not isinstance(kind,str) or kind not in REVIEW_KINDS:raise ValueError('REVIEW_KIND_INVALID')
    if not isinstance(expected_head,str) or expected_head and _review_key(expected_head)!=expected_head:raise ValueError('REVIEW_HEAD_INVALID')
    note=_text(note,2000);assessment=_review_assessment({} if assessment is None else assessment)
    times={} if times is None else times
    if not isinstance(times,dict) or set(times)-REVIEW_TIMES:raise ValueError('REVIEW_TIMES_INVALID')
    times={key:_review_time(value) for key,value in times.items()}
    evidence=[] if evidence is None else evidence
    if not isinstance(evidence,list) or len(evidence)>MAX_REVIEW_REFS:raise ValueError('REVIEW_EVIDENCE_LIMIT')
    refs=[]
    for ref in evidence:
        if not isinstance(ref,dict) or set(ref)!={'citation_id','role'} or not isinstance(ref['role'],str) or ref['role'] not in REVIEW_ROLES:
            raise ValueError('REVIEW_REFERENCE_INVALID')
        refs.append(dict(citation_id=_review_key(ref['citation_id']),role=ref['role']))
    if len({r['citation_id'] for r in refs})!=len(refs):raise ValueError('REVIEW_DUPLICATE_REFERENCE')
    if kind in {'CORRECTION','CONFIRMATION','VERIFICATION','FOLLOWUP'} and not refs:raise ValueError('REVIEW_EXACT_EVIDENCE_REQUIRED')
    if kind=='CORRECTION' and not assessment.get('statement'):raise ValueError('REVIEW_CORRECTED_STATEMENT_REQUIRED')
    if kind=='ACTION_PROPOSED' and not assessment.get('proposed_action'):raise ValueError('REVIEW_ACTION_REQUIRED')
    causal=assessment.get('causal_claim','')
    if causal and kind!='CAUSAL_ASSESSMENT':raise ValueError('REVIEW_CAUSAL_STEP_REQUIRED')
    if kind=='CAUSAL_ASSESSMENT' and not causal:raise ValueError('REVIEW_CAUSAL_CLAIM_REQUIRED')
    if (kind=='CAUSAL_ASSESSMENT') != any(r['role']=='CAUSAL_SUPPORT' for r in refs):
        raise ValueError('REVIEW_CAUSAL_EXACT_EVIDENCE_REQUIRED')
    if assessment.get('claim_type')=='VERIFIED_INFORMATION' and kind!='VERIFICATION':raise ValueError('REVIEW_VERIFICATION_STEP_REQUIRED')
    request=dict(kind=kind,note=note,times=times,assessment=assessment,evidence=refs,expected_head=expected_head)
    request_json=_review_json(request);identity=desk._id('review-event',_review_json([claim_id,event_key]))
    with wb._db(write=True) as db:
        _tables(db);_review_tables(db)
        if not db.execute('SELECT 1 FROM wb_claims WHERE id=?',(claim_id,)).fetchone():raise ValueError('REVIEW_CLAIM_NOT_FOUND')
        old=db.execute('SELECT * FROM wb_claim_review_events WHERE id=?',(identity,)).fetchone()
        if old:
            if old['request']!=request_json:raise ValueError('REVIEW_EVENT_IMMUTABLE')
            return wb._result('REVIEW_EVENT_EXISTS',claim_id=claim_id,event_id=identity,head=_review_head(db,claim_id),verified=False,authority='NONE')
        head=_review_head(db,claim_id)
        if head!=expected_head:raise ValueError('REVIEW_HEAD_CHANGED')
        if not head and kind!='FIRST_OBSERVATION':raise ValueError('REVIEW_FIRST_OBSERVATION_REQUIRED')
        if head and kind=='FIRST_OBSERVATION':raise ValueError('REVIEW_FIRST_OBSERVATION_EXISTS')
        bindings=[]
        for ref in refs:
            binding=_origin_binding(db,claim_id,ref['citation_id'])
            source=db.execute('SELECT title,created_at FROM wb_observations WHERE id=?',(binding['observation_id'],)).fetchone()
            frozen=dict(binding=binding,role=ref['role'],title=wb._redact(source['title']),source_recorded_at=source['created_at'])
            if ref['role']=='CAUSAL_SUPPORT':
                frozen['citation_relation']=db.execute('SELECT relation FROM wb_claim_citations WHERE id=? AND claim_id=?',(ref['citation_id'],claim_id)).fetchone()[0]
            bindings.append(frozen)
        official=[b for b in bindings if b['role']=='OFFICIAL_STATUS']
        if assessment.get('official_status'):
            if len(official)!=1 or official[0]['binding']['source_part']!='PRIMARY':raise ValueError('REVIEW_OFFICIAL_PRIMARY_REQUIRED')
            if any(b['binding']['source']==official[0]['binding']['source'] for b in bindings if b['role']!='OFFICIAL_STATUS'):
                raise ValueError('REVIEW_OFFICIAL_SEPARATE_SOURCE_REQUIRED')
        if official and not assessment.get('official_status'):raise ValueError('REVIEW_OFFICIAL_STATUS_TEXT_REQUIRED')
        if causal:
            causal_refs=[b for b in bindings if b['role']=='CAUSAL_SUPPORT']
            # A chronological source cannot be relabelled as causal evidence.
            # A separate exact PRIMARY passage is necessary, and still only
            # establishes the reviewer's attributed assessment, never truth.
            prior=_review_view(db,claim_id,events=True,limit=MAX_REVIEW_EVENTS)
            chronological=[r['binding'] for e in prior['events']
                if e['assessment'].get('observation_kind') in {'DEMONSTRATION','INCIDENT_REPORT'}
                or any(e['times'].get(k) for k in ('event_at','published_at','fetched_at'))
                for r in e['references'] if r['role']!='CAUSAL_SUPPORT']
            def same_passage(left,right):
                left_origin,left_identity=wb._origin_view(left['source'])
                right_origin,right_identity=wb._origin_view(right['source'])
                return ((left_identity.get('document_key') or left_origin)==(right_identity.get('document_key') or right_origin)
                    and left['version']==right['version']
                    and left['start_offset']<right['end_offset'] and right['start_offset']<left['end_offset'])
            if any(r['binding']['source_part']!='PRIMARY' or r.get('citation_relation')!='SUPPORTS'
                    or any(same_passage(r['binding'],old) for old in chronological) for r in causal_refs):
                raise ValueError('REVIEW_CAUSAL_SEPARATE_PRIMARY_REQUIRED')
        received=desk._now();payload=dict(id=identity,claim_id=claim_id,previous=head,received_at=received,
            **request,bindings=bindings,missing_evidence=not bool(bindings))
        encoded=_review_json(payload);_review_limit(db,claim_id,len((request_json+encoded).encode('utf-8')))
        db.execute('INSERT INTO wb_claim_review_events VALUES(?,?,?,?,?,?,?)',
            (identity,claim_id,head or None,request_json,encoded,desk._sha(encoded),received))
    return wb._result('REVIEW_EVENT_RECORDED',claim_id=claim_id,event_id=identity,head=identity,verified=False,authority='NONE')

def replay_claim_event(claim_id,event_id,replay_key,note='',replayed_at=''):
    wb=_workbench();_review_key(claim_id);_review_key(event_id);_review_key(replay_key)
    request=_review_json(dict(note=_text(note,1000,optional=True),replayed_at=_review_time(replayed_at)))
    identity=desk._id('review-replay',_review_json([event_id,replay_key]))
    with wb._db(write=True) as db:
        _tables(db);_review_tables(db)
        event=db.execute('SELECT id FROM wb_claim_review_events WHERE id=? AND claim_id=?',(event_id,claim_id)).fetchone()
        if not event:raise ValueError('REVIEW_EVENT_NOT_FOUND')
        old=db.execute('SELECT * FROM wb_claim_review_replays WHERE id=?',(identity,)).fetchone()
        if old:
            if old['request']!=request:raise ValueError('REVIEW_REPLAY_IMMUTABLE')
            return wb._result('REVIEW_REPLAY_EXISTS',claim_id=claim_id,event_id=event_id,replay_id=identity,verified=False,authority='NONE')
        if db.execute('SELECT count(*) FROM wb_claim_review_replays WHERE event_id=?',(event_id,)).fetchone()[0]>=32 or db.execute('SELECT count(*) FROM wb_claim_review_replays').fetchone()[0]>=8192:
            raise ValueError('REVIEW_REPLAY_LIMIT')
        db.execute('INSERT INTO wb_claim_review_replays VALUES(?,?,?,?)',
            (identity,event_id,request,desk._now()))
    return wb._result('REVIEW_REPLAY_RECORDED',claim_id=claim_id,event_id=event_id,replay_id=identity,verified=False,authority='NONE')

def _review_view(db,claim_id,*,events=False,source='',offset=0,limit=8,initialize=True):
    if initialize:_review_tables(db)
    rows=db.execute('SELECT * FROM wb_claim_review_events WHERE claim_id=? ORDER BY rowid',(claim_id,)).fetchall()
    if len(rows)>MAX_REVIEW_EVENTS:raise ValueError('REVIEW_EVENT_LIMIT')
    current=dict(claim_type='UNKNOWN',certainty='UNKNOWN',authority='',popularity='',presentation='UNKNOWN',
        record_kind='CLAIM',finding_state='OPEN',proposed_action='',official_status='',statement='',
        observation_kind='UNKNOWN',causal_claim='')
    result=[];sources=[];previous='';stale=0;chronology=[]
    causality=dict(state='NOT_ASSESSED',inferred_from_order=False,claim='',event_id='',evidence=[])
    for row in rows:
        try:
            payload=json.loads(row['payload'])
            intact=(desk._sha(row['payload'])==row['payload_digest'] and payload['id']==row['id']
                and payload['claim_id']==claim_id and payload['previous']==previous and (row['previous'] or '')==previous
                and payload['received_at']==row['received_at'] and payload['kind'] in REVIEW_KINDS
                and _review_assessment(payload['assessment'])==payload['assessment'])
        except (ValueError,TypeError,KeyError):intact=False;payload={}
        if not intact:raise ValueError('REVIEW_HISTORY_CORRUPT')
        previous=row['id'];current.update(payload['assessment']);references=[]
        for frozen in payload['bindings']:
            binding=frozen['binding'];origin=binding['source']
            if origin not in sources:sources.append(origin)
            if not events and frozen['role']!='CAUSAL_SUPPORT':continue
            try:valid=_origin_binding(db,claim_id,binding['id'])==binding
            except ValueError:valid=False
            if frozen['role']=='CAUSAL_SUPPORT':
                relation=db.execute('SELECT relation FROM wb_claim_citations WHERE id=? AND claim_id=?',(binding['id'],claim_id)).fetchone()
                valid=valid and frozen.get('citation_relation')=='SUPPORTS' and relation is not None and relation[0]=='SUPPORTS'
            stale+=not valid
            references.append(dict(frozen,state='EXACT_STORED_REVISION' if valid else 'STALE_OR_MISSING',verified=False,
                retrieval=dict(operation='observation',session=binding['session'],observation_id=binding['observation_id'],
                    expected_version=binding['version'],offset=binding['start_offset'],length=4000) if valid else None))
        if payload['assessment'].get('causal_claim'):
            causal_refs=[r for r in references if r['role']=='CAUSAL_SUPPORT']
            causality=dict(state='SOURCE_BOUND_ASSESSMENT' if causal_refs and all(r['state']=='EXACT_STORED_REVISION' for r in causal_refs) else 'STALE_OR_MISSING',
                inferred_from_order=False,claim=payload['assessment']['causal_claim'],event_id=payload['id'],
                evidence=[r['binding']['id'] for r in causal_refs])
        if not events or not source or any(b['binding']['source']==source for b in references):
            chronology.append(dict(event_id=payload['id'],kind=payload['kind'],
                observation_kind=payload['assessment'].get('observation_kind','UNKNOWN'),
                event_at=payload['times'].get('event_at') or None,
                published_at=payload['times'].get('published_at') or None,
                fetched_at=payload['times'].get('fetched_at') or None,
                time_provenance={k:'REVIEWER_DECLARED' if payload['times'].get(k) else 'UNKNOWN'
                    for k in ('event_at','published_at','fetched_at')},recorded_at=payload['received_at']))
        if events and (not source or any(b['binding']['source']==source for b in references)):
            replays=[dict(id=r['id'],event_id=row['id'],recorded_replay_at=r['replayed_at'],**json.loads(r['request']))
                for r in db.execute('SELECT * FROM wb_claim_review_replays WHERE event_id=? ORDER BY rowid',(row['id'],))]
            result.append(dict(payload,references=references,replays=replays,verified=False))
    output=dict(head=previous,event_count=len(rows),current_assessment=current,sources=sources,
        stale_references=stale if events else None,reference_check='CHECKED' if events else 'NOT_CHECKED',
        chronology=chronology[offset:offset+limit] if events else chronology[-8:],chronology_total=len(chronology),
        chronology_truncated=(offset>0 or offset+limit<len(chronology)) if events else len(chronology)>8,
        causality=causality,verified=False,authority='NONE')
    if events:output.update(events=result[offset:offset+limit],offset=offset,limit=limit,total=len(result),truncated=offset+limit<len(result))
    return output

def claim_history(claim_id,task='',source='',offset=0,limit=8):
    wb=_workbench();_review_key(claim_id)
    if task:task=wb._key(task)
    source=_text(source,2048,optional=True)
    if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=8:raise ValueError('REVIEW_PAGE_INVALID')
    with wb._db(write=True) as db:
        _tables(db);_review_tables(db)
        claim=db.execute('SELECT * FROM wb_claims WHERE id=?',(claim_id,)).fetchone()
        if not claim or task and claim['task']!=task:raise ValueError('REVIEW_CLAIM_NOT_FOUND')
        view=_review_view(db,claim_id,events=True,source=source,offset=offset,limit=limit)
        available=[]
        for citation in db.execute('SELECT id FROM wb_claim_citations WHERE claim_id=? ORDER BY rowid',(claim_id,)):
            try:
                binding=_origin_binding(db,claim_id,citation['id'])
                row=db.execute('SELECT title FROM wb_observations WHERE id=?',(binding['observation_id'],)).fetchone()
                available.append(dict(binding,title=wb._redact(row['title'])))
            except ValueError:continue
        result=wb._result('CLAIM_HISTORY',claim=dict(claim),**view,selected_source=source,available_citations=available,
            scope='Explicit reviewer declarations over exact retained citations, not verified truth. Unknown source times remain unknown; replay does not change original events.')
        if len(_review_json(result).encode('utf-8'))>512*1024:raise ValueError('REVIEW_RESPONSE_LIMIT')
        return result
