"""Bounded lesson proposals with preserved context and explicit retirement.

Saving experience does not train a model or verify a transferable method.
The old known-answer fixture verification remains a separate mechanism.
"""
from __future__ import annotations

from backend import research_desk as desk

MAX_LESSONS = 2048
MAX_LESSON_BYTES = 16 * 1024 * 1024


def _text(value, limit, *, optional=False):
    if not isinstance(value, str) or '\0' in value or len(value) > limit:
        raise ValueError('LESSON_TEXT_INVALID_OR_TOO_LARGE')
    if not optional and not value.strip():
        raise ValueError('LESSON_CONTEXT_REQUIRED')
    from backend.research_workbench import _redact
    return _redact(value.strip())


def _writer(db):
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')


@desk.atomic_operation
def propose(payload):
    if not isinstance(payload, dict):
        raise ValueError('LESSON_PAYLOAD_REQUIRED')
    name = _text(payload.get('name') or payload.get('title'), 120)
    trigger = _text(payload.get('trigger'), 300)
    raw_steps = payload.get('steps')
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= desk.MAX_STEPS:
        raise ValueError('LESSON_STEPS_REQUIRED')
    steps = [_text(value, 220) for value in raw_steps]
    context = dict(before=_text(payload.get('before'), 8000),
                   after=_text(payload.get('after'), 8000),
                   limitations=_text(payload.get('limitations'), 4000),
                   regression_case=_text(payload.get('regression_case'), 8000))
    source_id = _text(payload.get('source_id', ''), 120, optional=True)
    with desk._db() as db:
        _writer(db)
        source = db.execute('SELECT sha256 FROM sources WHERE id=?', (source_id,)).fetchone() if source_id else None
        if source_id and source is None:
            raise ValueError('LESSON_SOURCE_NOT_FOUND')
        source_version = source['sha256'] if source else ''
        identity = desk._sha(desk._json(dict(name=name, trigger=trigger, steps=steps,
                                           source_id=source_id, source_version=source_version, **context)))
        existing = db.execute('''SELECT l.method_id,m.status FROM method_lessons l
            JOIN methods m ON m.id=l.method_id WHERE l.context_identity=?''', (identity,)).fetchone()
        if existing:
            # Reproposing experience is not verification. An unsupported old
            # or imported VERIFIED flag must never be echoed as a fresh grade.
            # Legacy fixture methods without this lesson identity are untouched.
            if existing['status'] != 'RETIRED':
                db.execute("UPDATE methods SET status='PROPOSED' WHERE id=?", (existing['method_id'],))
            return dict(schema=desk.SCHEMA,
                        status='METHOD_RETIRED' if existing['status'] == 'RETIRED' else 'LESSON_PROPOSED',
                        method_id=existing['method_id'],
                        method_status='RETIRED' if existing['status'] == 'RETIRED' else 'PROPOSED',
                        existing=True, authority='NONE', model_weights_changed=False)
        if db.execute('SELECT COUNT(*) FROM method_lessons').fetchone()[0] >= MAX_LESSONS:
            raise ValueError('LESSON_STORAGE_LIMIT')
        used = db.execute('''SELECT COALESCE(SUM(length(CAST(before_text AS BLOB))+
            length(CAST(after_text AS BLOB))+length(CAST(limitations AS BLOB))+
            length(CAST(regression_case AS BLOB))),0) FROM method_lessons''').fetchone()[0]
        if used + sum(len(value.encode('utf-8')) for value in context.values()) > MAX_LESSON_BYTES:
            raise ValueError('LESSON_TEXT_STORAGE_LIMIT')
        method = desk.add_method(dict(name=name, trigger=trigger, steps=steps, source_id=source_id,
            proof='Lesson proposal: independently test its regression and transfer to a different task.',
            status='PROPOSED'), context_identity=identity)
        row = db.execute('SELECT * FROM methods WHERE id=?', (method['method_id'],)).fetchone()
        db.execute('INSERT INTO method_lessons VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (method['method_id'], identity, context['before'], context['after'],
                    context['limitations'], context['regression_case'], source_id, source_version,
                    desk._method_digest(row), desk._now()))
    return dict(schema=desk.SCHEMA, status='LESSON_PROPOSED', method_id=method['method_id'],
                method_status='PROPOSED', existing=False, authority='NONE', model_weights_changed=False)


def enrich(method, db):
    """Attach bounded context to a copied desk row, without changing its grade."""
    record = db.execute('SELECT * FROM method_lessons WHERE method_id=?', (method['id'],)).fetchone()
    retirement = db.execute('SELECT reason,retired_at FROM method_retirements WHERE method_id=?',
                            (method['id'],)).fetchone()
    if retirement:
        method['retirement_reason'] = retirement['reason']
        method['retired_at'] = retirement['retired_at']
    if not record:
        method['lesson'] = None
        return method
    source = db.execute('SELECT sha256 FROM sources WHERE id=?', (record['source_id'],)).fetchone() if record['source_id'] else None
    freshness = desk.source_freshness(record['source_id']) if record['source_id'] else 'UNREFERENCED'
    if record['source_id'] and (source is None or source['sha256'] != record['source_version']):
        freshness = 'STALE'
    bound = desk._method_digest(method) == record['method_binding']
    method['lesson'] = dict(before=record['before_text'], after=record['after_text'],
        limitations=record['limitations'], regression_case=record['regression_case'],
        source_freshness=freshness, binding_current=bound,
        retirement_reason=retirement['reason'] if retirement else '', reusable=False,
        scope='Proposed experience, not a verified transfer rule or model-weight update')
    if freshness not in {'CURRENT', 'UNREVIEWED', 'UNREFERENCED'} or not bound:
        method['lesson']['review_required'] = True
    else:
        method['lesson']['review_required'] = False
    return method


@desk.atomic_operation
def retire(method_id, reason):
    method_id = _text(method_id, 120)
    reason = _text(reason, 2000)
    with desk._db() as db:
        _writer(db)
        method = db.execute('SELECT id FROM methods WHERE id=?', (method_id,)).fetchone()
        if method is None:
            return dict(schema=desk.SCHEMA, status='METHOD_NOT_FOUND', authority='NONE')
        existing = db.execute('SELECT 1 FROM method_retirements WHERE method_id=?', (method_id,)).fetchone()
        if not existing:
            db.execute('INSERT INTO method_retirements VALUES(?,?,?)', (method_id, reason, desk._now()))
        db.execute("UPDATE methods SET status='RETIRED' WHERE id=?", (method_id,))
    return dict(schema=desk.SCHEMA, status='METHOD_RETIRED', method_id=method_id,
                method_status='RETIRED', authority='NONE')
