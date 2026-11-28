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
               relation='SUPPORTS', limitation='', offset=None):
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
        if offset is None:
            offset = source['body'].find(quote)
            if offset >= 0 and source['body'].find(quote, offset + 1) >= 0:
                raise ValueError('AMBIGUOUS_QUOTE_REQUIRE_OFFSET')
        if type(offset) is not int or offset < 0 or source['body'][offset:offset+len(quote)] != quote:
            raise ValueError('EXACT_SOURCE_QUOTE_REQUIRED')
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
            for citation in db.execute('''SELECT c.*,o.body,o.source,o.version current_version,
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
                    source=citation['source'] or '', quote=citation['quote'],
                    offset=citation['start_offset'], end_offset=citation['end_offset'],
                    source_part=citation['source_part'], relation=citation['relation'],
                    limitation=citation['limitation'], state='CURRENT' if current else 'STALE'))
            current = [c for c in citations if c['state'] == 'CURRENT']
            state = ('CONTESTED' if any(c['relation'] == 'CONTRADICTS' for c in current) else
                     'SOURCE_BOUND' if any(c['relation'] == 'SUPPORTS' for c in current) else 'PROPOSED')
            result.append(dict(id=row['id'], task=row['task'], statement=row['statement'],
                note=row['note'], created_at=row['created_at'], state=state, citations=citations,
                stale_citations=sum(c['state'] == 'STALE' for c in citations), verified=False))
    return wb._result('READY', claims=result, total=total, truncated=total > len(result),
                      authority='NONE', scope='Exact stored material only; external source freshness and truth are not established')


def delivery_summary(task, batch_id=''):
    """A review sheet without private receipt, observation or version handles."""
    wb = _workbench()
    task = wb._key(task)
    checks = wb.requirements(task)
    evidence = claims(task, limit=MAX_TASK_CLAIMS)
    source_counts = None
    if batch_id:
        with wb._db() as db:
            if not db.execute('SELECT 1 FROM wb_batches WHERE id=?', (batch_id,)).fetchone():
                raise ValueError('BATCH_NOT_FOUND')
            source_counts = wb._counts(db, batch_id)
    claim_counts = dict(proposed=0, source_bound=0, contested=0, stale_citations=0)
    for claim in evidence['claims']:
        claim_counts[claim['state'].lower()] += 1
        claim_counts['stale_citations'] += claim['stale_citations']
    tests_pass = bool(checks) and all(c['state'] == 'PASS' for c in checks)
    ready = (tests_pass and not claim_counts['proposed'] and not claim_counts['contested'] and
             not claim_counts['stale_citations'] and
             (source_counts is None or not any(source_counts[k] for k in ['pending', 'active', 'blocked'])))
    return wb._result('READY_FOR_REVIEW' if ready else 'UNVERIFIED', authority='NONE',
        scope='Declared tests and retained source links; no execution or publishing authority',
        tests_passed=tests_pass, source_counts=source_counts, claim_counts=claim_counts,
        checks=[dict(title=c['title'], state=c['state'], test_module=c['test_module'],
                     paths=c['paths'], duration_ms=(c['receipt'] or {}).get('duration_ms')) for c in checks],
        claims=[dict(statement=c['statement'], state=c['state'], verified=False,
                     sources=[dict(source=v['source'], source_part=v['source_part'],
                                   relation=v['relation'], state=v['state'], limitation=v['limitation'])
                              for v in c['citations']]) for c in evidence['claims']],
        usage=wb.usage(task), limitations=[
            'SOURCE_BOUND means an exact source link, not verified truth.',
            'A passing test covers only its declared files and assertions.',
            'Unknown cost remains unknown; no model quality or token savings are inferred.'])
