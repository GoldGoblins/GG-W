"""Local, bounded research receipts shared by the UI and both AI motors.

This is an index and an explicit queue, not a crawler or an authority grant.
Workers claim a source, use the already approved research tools, then return
attributed material. Opening the desk never runs sources, models or tests.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import uuid

from backend import research_desk as desk
from backend import research_source_identity as source_identity

SCHEMA = 'gg.research-workbench.v1'
PROJECT = Path(__file__).resolve().parents[1]
MAX_LINKS = 512
MAX_BODY = 512 * 1024
MAX_STORAGE = 64 * 1024 * 1024
SESSION_STORAGE = 16 * 1024 * 1024
LEASE_SECONDS = 120
TEST_TIMEOUT = 90
CONTENT_PARTS = ('TEXT', 'ARTICLE', 'COMMENTS', 'LINKS', 'IMAGE', 'VIDEO', 'AUDIO')
COVERAGE_STATES = {'UNKNOWN', 'READ', 'PARTIAL', 'BLOCKED', 'SKIPPED', 'NOT_APPLICABLE'}
MAX_COVERAGE_STORAGE = 16 * 1024 * 1024
_SENSITIVE_KEY = re.compile(r'(?i)password|passwd|secret|token|authorization|api.?key|cookie|private.?key')


@contextmanager
def _db(write=False):
    with desk._LOCK, desk._db() as db:
        if write and not db.in_transaction:
            # The two AI motors can use separate processes. Acquire the SQLite
            # writer before checking uniqueness/quotas, not after the read.
            db.execute('BEGIN IMMEDIATE')
        _coverage_tables(db)
        yield db


def _coverage_tables(db):
    # Additive migration: old queue rows and observation/citation identities stay
    # intact. In particular, a historical READ is not evidence of all seven parts.
    columns = {r['name'] for r in db.execute('PRAGMA table_info(wb_items)')}
    if not {'origins_json', 'coverage_json'} <= columns:
        if not db.in_transaction:
            db.execute('BEGIN IMMEDIATE')
        columns = {r['name'] for r in db.execute('PRAGMA table_info(wb_items)')}
    for name in ('origins_json', 'coverage_json'):
        if name not in columns:
            db.execute('ALTER TABLE wb_items ADD COLUMN ' + name + " TEXT NOT NULL DEFAULT '{}'")
    # One-to-one metadata extension keeps old nine-column observation writers compatible.
    db.execute('''CREATE TABLE IF NOT EXISTS wb_observation_provenance(
        observation_id TEXT PRIMARY KEY REFERENCES wb_observations(id) ON DELETE CASCADE,
        provenance_json TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS wb_browser_repository_navigation(
        id TEXT PRIMARY KEY,original_repo TEXT NOT NULL,canonical_repo TEXT NOT NULL,
        captured_at TEXT NOT NULL,payload_json TEXT NOT NULL,payload_digest TEXT NOT NULL,
        session TEXT NOT NULL,observation_id TEXT NOT NULL,read_version TEXT NOT NULL,
        recorded_at TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS wb_browser_repo_origin ON wb_browser_repository_navigation(original_repo,captured_at)')
    db.execute('CREATE INDEX IF NOT EXISTS wb_browser_repo_destination ON wb_browser_repository_navigation(canonical_repo,captured_at)')
    db.execute('''CREATE TABLE IF NOT EXISTS wb_browser_repository_reading(
        observation_id TEXT PRIMARY KEY REFERENCES wb_observations(id),navigation_id TEXT NOT NULL,
        repository_url TEXT NOT NULL,read_at TEXT NOT NULL,scope TEXT NOT NULL,binding TEXT NOT NULL,
        links_json TEXT NOT NULL DEFAULT '{}')''')
    if 'links_json' not in {r['name'] for r in db.execute('PRAGMA table_info(wb_browser_repository_reading)')}:
        if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
        if 'links_json' not in {r['name'] for r in db.execute('PRAGMA table_info(wb_browser_repository_reading)')}:
            db.execute("ALTER TABLE wb_browser_repository_reading ADD COLUMN links_json TEXT NOT NULL DEFAULT '{}'")
    db.execute('''CREATE TABLE IF NOT EXISTS wb_task_batches(
        task TEXT NOT NULL, batch_id TEXT NOT NULL REFERENCES wb_batches(id),
        created_at TEXT NOT NULL, PRIMARY KEY(task,batch_id))''')
    columns = {r['name'] for r in db.execute('PRAGMA table_info(wb_task_batches)')}
    if not {'branch', 'required', 'reason'} <= columns:
        if not db.in_transaction:
            db.execute('BEGIN IMMEDIATE')
        columns = {r['name'] for r in db.execute('PRAGMA table_info(wb_task_batches)')}
        for name, default in (('branch', "TEXT NOT NULL DEFAULT ''"),
                              ('required', 'INTEGER NOT NULL DEFAULT 1'), ('reason', "TEXT NOT NULL DEFAULT ''")):
            if name not in columns:
                db.execute('ALTER TABLE wb_task_batches ADD COLUMN ' + name + ' ' + default)


def _origins(raw):
    if isinstance(raw, dict):
        url = raw.get('url')
        anchor = raw.get('discovery_anchor', '')
    else:
        url, anchor = raw, ''
    if not isinstance(url, str) or not isinstance(anchor, str) or len(anchor) > 2048:
        raise ValueError('PUBLIC_URL_REQUIRED')
    canonical = _url(url)
    original = _redact(url.strip().rstrip('.,;)'))
    return canonical, dict(original_url=original,
                          discovery_anchor=_redact(anchor or urlsplit(original).fragment))


def _item_origins(row):
    origins = json.loads(row['origins_json'])
    return origins if isinstance(origins, list) and origins else [dict(original_url=row['url'], discovery_anchor='')]


def _coverage(db, row, observation_cache=None, *, full=False, details=True):
    stored = json.loads(row['coverage_json'])
    observation_cache = {} if observation_cache is None else observation_cache
    result = {}
    for part in CONTENT_PARTS:
        history = stored.get(part, [])
        current = history[-1] if history else dict(state='UNKNOWN', note='Not examined', evidence=[])
        references = list(current['evidence'])
        if details:
            references = []
            for event in history:
                for reference in event['evidence']:
                    if reference not in references:
                        references.append(reference)
        evidence = []
        for reference in references:
            observation_id = reference['observation_id']
            if observation_id not in observation_cache:
                observation = db.execute('SELECT session,source,version,body FROM wb_observations WHERE id=?',
                                         (observation_id,)).fetchone()
                observation_cache[observation_id] = (dict(observation, intact=desk._sha(observation['body']) == observation['version'])
                                                     if observation is not None else None)
            observation = observation_cache[observation_id]
            valid = (observation is not None and observation['session'] == row['batch_id'] and
                     observation['source'] == row['url'] and
                     observation['version'] == reference['version'] and observation['intact'])
            evidence.append(dict(reference, state='CURRENT' if valid else 'STALE'))
        current_ids = {reference['observation_id'] for reference in current['evidence']}
        current_evidence = [reference for reference in evidence if reference['observation_id'] in current_ids]
        valid_read = bool(current_evidence) and all(ref['state'] == 'CURRENT' for ref in current_evidence)
        state = current['state']
        if state in {'READ', 'PARTIAL'} and not valid_read:
            state = 'UNKNOWN'
        shown_history = history if full else [dict(event, evidence=event['evidence'][-4:]) for event in history[-2:]]
        result[part] = dict(state=state, declared_state=current['state'], note=current['note'],
                            evidence=evidence if full else evidence[-4:],
                            current_evidence=current_evidence if full else current_evidence[-4:],
                            evidence_count=len(evidence), evidence_truncated=not full and len(evidence) > 4,
                            history=shown_history if details else [], history_count=len(history),
                            history_truncated=not full and len(history) > 2)
    return result


def _coverage_state(coverage):
    states = [part['state'] for part in coverage.values()]
    if all(state in {'READ', 'NOT_APPLICABLE'} for state in states):
        return 'FULL'
    return 'UNKNOWN' if all(state == 'UNKNOWN' for state in states) else 'PARTIAL'


def _origin_view(origin):
    clean = _redact(str(origin))
    try:
        if clean != str(origin):
            raise ValueError('SOURCE_ORIGIN_REDACTED')
        derived = source_identity.describe(clean)
    except ValueError:
        derived = dict(kind='UNKNOWN', resource_key='', document_key='', repository_url='',
                       file_path='', url_revision='', url_revision_kind='UNKNOWN', identity_state='UNSAFE_LEGACY')
    return clean, derived


def _item_view(db, row, *, full=False):
    item = {k: row[k] for k in ('id', 'position', 'url', 'state', 'note', 'observation_id')}
    item['url'], item['identity'] = _origin_view(row['url'])
    origins = [dict(original_url=_redact(entry['original_url']),
                    discovery_anchor=_redact(entry['discovery_anchor'])) for entry in _item_origins(row)]
    item.update(origins=origins, original_url=origins[0]['original_url'],
                discovery_anchor=origins[0]['discovery_anchor'])
    item['coverage'] = _coverage(db, row, full=full)
    item['coverage_state'] = _coverage_state(item['coverage'])
    return item


def source_parts(item_id):
    with _db() as db:
        row = db.execute('SELECT * FROM wb_items WHERE id=?', (item_id,)).fetchone()
        if not row:
            raise ValueError('SOURCE_NOT_FOUND')
        return _result('SOURCE_PARTS', batch_id=row['batch_id'], **_item_view(db, row, full=True))


def _result(status, **values):
    return dict(schema=SCHEMA, status=status, **values)


def _key(value):
    value = str(value or '').strip()
    if not value or len(value) > 180 or '\x00' in value:
        raise ValueError('TASK_OR_SESSION_REQUIRED')
    return value


def _uid(prefix):
    return prefix + '-' + uuid.uuid4().hex


def _redact(text):
    """Preserve line numbers and public versions; redact before any persistence."""
    text = str(text)
    text = re.sub(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)',
                  '[PRIVATE KEY REDACTED]', text, flags=re.I | re.S)
    text = re.sub(r'(?im)((?:proxy-)?authorization\s*[:=]\s*)(?:bearer|basic)\s+[^\s,;]+', r'\1[REDACTED]', text)
    text = re.sub(r'''(?im)((?<![\w-])["']?(?:password|passwd|secret|client_secret|secret_key|token|access_token|refresh_token|id_token|api[_-]?key|cookie|set-cookie|private[_-]?key)["']?\s*[:=]\s*)(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)''', r'\1[REDACTED]', text)
    text = re.sub(r'(https?://)[^\s/@:]+:[^\s/@]+@', r'\1[REDACTED]@', text, flags=re.I)
    text = re.sub(r'\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})\b', '[REDACTED]', text)
    return text


def _url(raw):
    return source_identity.public_url(raw)


def create_batch(title, links, task=''):
    if isinstance(links, str):
        if len(links) > 256 * 1024:
            raise ValueError('LINK_INPUT_LIMIT')
        links = re.findall(r'https?://[^\s<>"\x00]+', links)
    if not isinstance(links, list) or not links or len(links) > MAX_LINKS:
        raise ValueError('ONE_TO_512_LINKS_REQUIRED')
    origins = {}
    for item in links:
        canonical_url, origin = _origins(item)
        if origin not in origins.setdefault(canonical_url, []):
            origins[canonical_url].append(origin)
    canonical = list(origins)
    if task:
        task = _key(task)
    title = desk._scrub(title, 160) or 'Research'
    batch_id = desk._id('batch', title + '\n' + '\n'.join(sorted(canonical)))
    now = desk._now()
    with _db(write=True) as db:
        existing = db.execute('SELECT 1 FROM wb_batches WHERE id=?', (batch_id,)).fetchone()
        if not existing:
            if db.execute('SELECT COUNT(*) FROM wb_batches').fetchone()[0] >= 128:
                raise ValueError('BATCH_STORAGE_LIMIT')
            db.execute('INSERT INTO wb_batches VALUES(?,?,?,?,?)', (batch_id, title, 'PAUSED', now, now))
            db.executemany('INSERT INTO wb_items(id,batch_id,position,url,state) VALUES(?,?,?,?,?)',
                           [(_uid('source'), batch_id, n, url, 'PENDING') for n, url in enumerate(canonical)])
        for row in db.execute('SELECT * FROM wb_items WHERE batch_id=?', (batch_id,)).fetchall():
            saved_origins = _item_origins(row) if existing else []
            merged = saved_origins + [entry for entry in origins[_url(row['url'])] if entry not in saved_origins]
            if len(merged) > MAX_LINKS:
                raise ValueError('SOURCE_ORIGIN_LIMIT')
            db.execute('UPDATE wb_items SET origins_json=? WHERE id=?', (desk._json(merged), row['id']))
        if task:
            _link_batch(db, task, batch_id)
    return _result('BATCH_EXISTS' if existing else 'BATCH_CREATED', batch_id=batch_id,
                   unique=len(canonical), duplicates=len(links)-len(canonical))


def _link_batch(db, task, batch_id, branch='', required=True, reason='', replace=False):
    if not db.execute('SELECT 1 FROM wb_batches WHERE id=?', (batch_id,)).fetchone():
        raise ValueError('BATCH_NOT_FOUND')
    if (type(required) is not bool or not isinstance(branch, str) or len(branch) > 180 or
            not isinstance(reason, str) or len(reason) > 2000 or not required and not reason.strip()):
        raise ValueError('BATCH_BRANCH_REQUIRED_FLAG_AND_REASON_INVALID')
    values = (task, batch_id, desk._now(), _redact(branch.strip()), int(required), _redact(reason.strip()))
    db.execute('INSERT OR IGNORE INTO wb_task_batches(task,batch_id,created_at,branch,required,reason) VALUES(?,?,?,?,?,?)', values)
    if replace:
        db.execute('UPDATE wb_task_batches SET branch=?,required=?,reason=? WHERE task=? AND batch_id=?',
                   (values[3], values[4], values[5], task, batch_id))


def link_batch(task, batch_id, branch='', required=True, reason=''):
    task = _key(task)
    with _db(write=True) as db:
        _link_batch(db, task, batch_id, branch, required, reason, replace=True)
    return _result('BATCH_LINKED', task=task, batch_id=batch_id)


def control_batch(batch_id, action):
    state = {'resume': 'RUNNING', 'pause': 'PAUSED', 'cancel': 'CANCELLED'}.get(action)
    if state is None:
        raise ValueError('INVALID_BATCH_ACTION')
    with _db(write=True) as db:
        row = db.execute('SELECT state FROM wb_batches WHERE id=?', (batch_id,)).fetchone()
        if not row:
            raise ValueError('BATCH_NOT_FOUND')
        if row['state'] == 'CANCELLED':
            raise ValueError('BATCH_CANCELLED')
        db.execute('UPDATE wb_batches SET state=?,updated_at=? WHERE id=?', (state, desk._now(), batch_id))
        if action != 'resume':
            db.execute("UPDATE wb_items SET state='PENDING',lease='',lease_until=0 WHERE batch_id=? AND state='IN_PROGRESS'", (batch_id,))
    return _result(state, batch_id=batch_id)


def _recover(db, *, batch_id='', item_id=''):
    scope, values = (' AND id=?', [item_id]) if item_id else (' AND batch_id=?', [batch_id]) if batch_id else ('', [])
    db.execute("UPDATE wb_items SET state='PENDING',lease='',lease_until=0 WHERE state='IN_PROGRESS' AND lease_until<=?" + scope,
               [time.time()] + values)


def claim_source(batch_id):
    with _db(write=True) as db:
        _recover(db, batch_id=batch_id)
        batch = db.execute('SELECT state FROM wb_batches WHERE id=?', (batch_id,)).fetchone()
        if not batch:
            raise ValueError('BATCH_NOT_FOUND')
        if batch['state'] != 'RUNNING':
            return _result(batch['state'])
        # One bounded lane per source batch. Lease identity rejects late replies.
        if db.execute("SELECT 1 FROM wb_items WHERE batch_id=? AND state='IN_PROGRESS'", (batch_id,)).fetchone():
            return _result('BUSY')
        item = db.execute("SELECT * FROM wb_items WHERE batch_id=? AND state='PENDING' ORDER BY position LIMIT 1", (batch_id,)).fetchone()
        if not item:
            return _result('QUEUE_FINISHED', **_counts(db, batch_id))
        view = _item_view(db, item)
        if view['identity']['identity_state'] == 'UNSAFE_LEGACY':
            return _result('SOURCE_ADDRESS_UNSAFE', item_id=item['id'], batch_id=batch_id,
                           source=view['url'], identity=view['identity'],
                           note='Historical address requires a safe public replacement before reading')
        lease = uuid.uuid4().hex
        db.execute("UPDATE wb_items SET state='IN_PROGRESS',lease=?,lease_until=? WHERE id=?", (lease, time.time()+LEASE_SECONDS, item['id']))
        return _result('CLAIMED', item_id=item['id'], batch_id=batch_id, source=view['url'],
                       lease=lease, lease_seconds=LEASE_SECONDS,
                       original_url=view['original_url'], discovery_anchor=view['discovery_anchor'],
                       origins=view['origins'], coverage=view['coverage'], coverage_state=view['coverage_state'])


def renew_source(item_id, lease):
    with _db(write=True) as db:
        _recover(db, item_id=item_id)
        changed = db.execute("UPDATE wb_items SET lease_until=? WHERE id=? AND lease=? AND state='IN_PROGRESS'", (time.time()+LEASE_SECONDS, item_id, lease)).rowcount
        if not changed:
            raise ValueError('SOURCE_LEASE_EXPIRED')
    return _result('LEASE_RENEWED')


def complete_source(item_id, lease, outcome, note, content='', exit_code=None, coverage=None, provenance=None):
    if outcome not in {'READ', 'BLOCKED', 'SKIPPED'} or not str(note).strip():
        raise ValueError('SOURCE_OUTCOME_AND_SCOPE_REQUIRED')
    if outcome == 'READ' and not str(content).strip():
        raise ValueError('SOURCE_MATERIAL_REQUIRED')
    with _db(write=True) as db:
        _recover(db, item_id=item_id)
        row = db.execute('SELECT i.*,b.state AS batch_state FROM wb_items i JOIN wb_batches b ON b.id=i.batch_id WHERE i.id=?', (item_id,)).fetchone()
        if not row or row['state'] != 'IN_PROGRESS' or row['lease'] != lease or row['batch_state'] != 'RUNNING':
            raise ValueError('SOURCE_LEASE_EXPIRED')
        observation_id = ''
        if outcome == 'READ':
            saved = observe(row['batch_id'], row['url'], content, note, exit_code, provenance)
            observation_id = saved['observation_id']
        updated_coverage = _update_coverage(db, row, coverage, observation_id)
        db.execute("UPDATE wb_items SET state=?,lease='',lease_until=0,note=?,observation_id=? WHERE id=?",
                   (outcome, desk._scrub(note, 2000), observation_id or row['observation_id'], item_id))
        db.execute('UPDATE wb_items SET coverage_json=? WHERE id=?', (updated_coverage, item_id))
        return _result('SOURCE_RECORDED', outcome=outcome, observation_id=observation_id,
                       **_counts(db, row['batch_id']))


def _update_coverage(db, row, updates, observation_id):
    stored = json.loads(row['coverage_json'])
    if updates is None:
        return row['coverage_json']
    if not isinstance(updates, dict) or set(updates) - set(CONTENT_PARTS):
        raise ValueError('SOURCE_COVERAGE_PART_INVALID')
    for part, update in updates.items():
        if (not isinstance(update, dict) or set(update) - {'state', 'note', 'evidence'} or
                update.get('state') not in COVERAGE_STATES or
                not isinstance(update.get('note'), str) or not update['note'].strip() or
                len(update['note']) > 2000):
            raise ValueError('SOURCE_COVERAGE_STATE_AND_REASON_REQUIRED')
        state = update['state']
        references = update.get('evidence', [observation_id] if observation_id and state in {'READ', 'PARTIAL'} else [])
        if (not isinstance(references, list) or len(references) > 16 or
                any(not isinstance(reference, str) for reference in references)):
            raise ValueError('SOURCE_COVERAGE_EVIDENCE_INVALID')
        history = stored.setdefault(part, [])
        if len(history) >= 64:
            raise ValueError('SOURCE_COVERAGE_HISTORY_LIMIT')
        # An explicit new review binds its current material. Earlier attempts
        # remain immutable in history and in the public evidence inventory.
        evidence = []
        for reference in references:
            observation = db.execute('SELECT session,source,version,body FROM wb_observations WHERE id=?', (reference,)).fetchone()
            if (not observation or observation['session'] != row['batch_id'] or
                    observation['source'] != row['url'] or
                    desk._sha(observation['body']) != observation['version']):
                raise ValueError('SOURCE_COVERAGE_EVIDENCE_INVALID')
            entry = dict(observation_id=reference, version=observation['version'])
            if entry not in evidence:
                evidence.append(entry)
        if state in {'READ', 'PARTIAL'} and not evidence:
            raise ValueError('SOURCE_COVERAGE_EVIDENCE_REQUIRED')
        history.append(dict(state=state, note=_redact(update['note'].strip()),
                            evidence=evidence, recorded_at=desk._now()))
    encoded = desk._json(stored)
    used = db.execute('SELECT COALESCE(SUM(length(CAST(coverage_json AS BLOB))),0) FROM wb_items WHERE id<>?', (row['id'],)).fetchone()[0]
    if len(encoded.encode('utf-8')) > 512 * 1024 or used + len(encoded.encode('utf-8')) > MAX_COVERAGE_STORAGE:
        raise ValueError('SOURCE_COVERAGE_STORAGE_LIMIT')
    return encoded


def retry_source(item_id):
    with _db(write=True) as db:
        row = db.execute('SELECT i.*,b.state AS batch_state FROM wb_items i JOIN wb_batches b ON b.id=i.batch_id WHERE i.id=?', (item_id,)).fetchone()
        if (not row or row['batch_state'] == 'CANCELLED' or
                not (row['state'] in {'BLOCKED', 'SKIPPED'} or
                     row['state'] == 'READ' and _coverage_state(_coverage(db, row)) != 'FULL')):
            raise ValueError('SOURCE_NOT_RETRYABLE')
        db.execute("UPDATE wb_items SET state='PENDING' WHERE id=?", (item_id,))
    return _result('SOURCE_REQUEUED')


def _counts(db, batch_id, observation_cache=None):
    counts = {r[0]: r[1] for r in db.execute('SELECT state,COUNT(*) FROM wb_items WHERE batch_id=? GROUP BY state', (batch_id,))}
    full = partial = unknown = 0
    observation_cache = {} if observation_cache is None else observation_cache
    for row in db.execute('SELECT * FROM wb_items WHERE batch_id=?', (batch_id,)).fetchall():
        state = _coverage_state(_coverage(db, row, observation_cache, details=False))
        full += int(row['state'] == 'READ' and state == 'FULL')
        partial += int(row['state'] == 'READ' and state != 'FULL')
        unknown += int(state == 'UNKNOWN')
    total = sum(counts.values())
    return dict(total=total, read=counts.get('READ', 0), full=full, partial=partial, unknown=unknown,
                incomplete=total-full, blocked=counts.get('BLOCKED', 0), skipped=counts.get('SKIPPED', 0),
                pending=counts.get('PENDING', 0), active=counts.get('IN_PROGRESS', 0))


def task_coverage(task, batch_id=''):
    """Count the complete task inventory before applying any presentation cap."""
    task = _key(task)
    with _db() as db:
        links = {r['batch_id']: dict(r) for r in db.execute('SELECT * FROM wb_task_batches WHERE task=?', (task,))}
        if batch_id and batch_id not in links:
            if not db.execute('SELECT 1 FROM wb_batches WHERE id=?', (batch_id,)).fetchone():
                raise ValueError('BATCH_NOT_FOUND')
            links[batch_id] = dict(branch='', required=True, reason='')
        batches, omissions = [], []
        omissions_total = 0
        totals = dict.fromkeys(('total', 'read', 'full', 'partial', 'unknown', 'incomplete',
                              'blocked', 'skipped', 'pending', 'active'), 0)
        required_totals = dict(totals)
        for selected, link in links.items():
            batch = db.execute('SELECT * FROM wb_batches WHERE id=?', (selected,)).fetchone()
            observation_cache = {}
            counts = _counts(db, selected, observation_cache)
            batches.append(dict(batch, **counts, branch=link['branch'], required=bool(link['required']),
                                reason=link['reason'], complete=not counts['incomplete'] and batch['state'] != 'CANCELLED'))
            for key in totals:
                totals[key] += counts[key]
                if link['required']:
                    required_totals[key] += counts[key]
            for row in db.execute('SELECT * FROM wb_items WHERE batch_id=? ORDER BY position', (selected,)).fetchall():
                coverage = _coverage(db, row, observation_cache, details=False)
                coverage_state = _coverage_state(coverage)
                if row['state'] == 'READ' and coverage_state == 'FULL' and batch['state'] != 'CANCELLED':
                    continue
                omissions_total += 1
                if len(omissions) < 96:
                    omissions.append(dict(source=_redact(row['url']), state=row['state'], note=row['note'],
                        batch_title=batch['title'], batch_state=batch['state'], coverage_state=coverage_state,
                        branch=link['branch'], required=bool(link['required']), reason=link['reason'],
                        parts={part: dict(state=part_state['state'], note=part_state['note'])
                               for part, part_state in coverage.items()
                               if part_state['state'] not in {'READ', 'NOT_APPLICABLE'}}))
        cancelled = sum(batch['state'] == 'CANCELLED' for batch in batches)
        required_cancelled = sum(batch['state'] == 'CANCELLED' and batch['required'] for batch in batches)
        complete = bool(batches) and not required_totals['incomplete'] and not required_cancelled
    return _result('COMPLETE' if complete else 'INCOMPLETE', task=task, complete=complete,
        source_counts=totals, all_source_counts=totals, required_source_counts=required_totals, batches=batches,
        batch_count=len(batches), cancelled_batches=cancelled, required_cancelled_batches=required_cancelled,
        omissions=omissions, omissions_total=omissions_total, omissions_truncated=omissions_total > len(omissions),
        scope='Explicit task-linked batches plus the requested batch; excerpt usage does not establish reading coverage')


def _provenance_text(value, limit=2000):
    if not isinstance(value, str) or '\0' in value or len(value) > limit:
        raise ValueError('SOURCE_PROVENANCE_TEXT_INVALID')
    return _redact(value)


def _evidence_reference(db, value, origin, *, target=''):
    if not isinstance(value, dict) or set(value) - {'session', 'observation_id', 'version', 'quote', 'offset', 'selected_link'}:
        raise ValueError('SOURCE_PROVENANCE_EVIDENCE_INVALID')
    session = _key(value.get('session'))
    row = db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
                     (value.get('observation_id'), session)).fetchone()
    quote = _provenance_text(value.get('quote'), 2400)
    if (not row or not quote or row['version'] != value.get('version') or
            desk._sha(row['body']) != row['version']):
        raise ValueError('SOURCE_PROVENANCE_EVIDENCE_STALE')
    if source_identity.describe(row['source'])['resource_key'] != source_identity.describe(origin)['resource_key']:
        raise ValueError('SOURCE_PROVENANCE_EVIDENCE_UNRELATED')
    offset = value.get('offset')
    if offset is None:
        offset = row['body'].find(quote)
        if offset >= 0 and row['body'].find(quote, offset + 1) >= 0:
            raise ValueError('SOURCE_PROVENANCE_EVIDENCE_AMBIGUOUS')
    if (type(offset) is not int or offset < 0 or row['body'][offset:offset+len(quote)] != quote):
        raise ValueError('SOURCE_PROVENANCE_EXACT_EVIDENCE_REQUIRED')
    selected=value.get('selected_link')
    if selected is not None:
        _primary_selected_link(db,row,selected,offset,len(quote),target=target)
    elif target and target not in quote:raise ValueError('SOURCE_PROVENANCE_EXACT_EVIDENCE_REQUIRED')
    reference=dict(session=session, observation_id=row['id'], version=row['version'], quote=quote, offset=offset)
    if selected is not None:reference['selected_link']=selected
    return reference


def _provenance(db, value, origin, version, observation_id, session):
    if value is None:
        return '{}'
    if not isinstance(value, dict) or set(value) - {'document_revision', 'read_at', 'collection', 'destination', 'lifecycle', 'primary_reading'}:
        raise ValueError('SOURCE_PROVENANCE_FIELDS_INVALID')
    result = {}
    if 'primary_reading' in value:
        reference=_evidence_reference(db,value['primary_reading'],origin)
        original=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
            (reference['observation_id'],reference['session'])).fetchone()
        if source_identity.describe(original['source'])['document_key']!=source_identity.describe(origin)['document_key']:
            raise ValueError('SOURCE_PROVENANCE_EVIDENCE_UNRELATED')
        if _primary_reading_view(db,original)['state']!='SOURCE_BOUND_PRIMARY_READING':
            raise ValueError('REPOSITORY_PRIMARY_READING_REQUIRED')
        result['primary_reading']=reference
    if 'read_at' in value:
        declared = _provenance_text(value['read_at'], 80)
        if not declared:
            raise ValueError('SOURCE_READ_AT_REQUIRED')
        _date(declared)  # Validate a timezone-aware ISO instant; preserve caller precision and offset.
        result['read_at'] = declared
    if 'document_revision' in value:
        result['document_revision'] = _provenance_text(value['document_revision'], 256)
    if 'collection' in value:
        collection = value['collection']
        if (not isinstance(collection, dict) or
                set(collection) - {'limits', 'reviewed_files', 'extent', 'omissions', 'access_gaps'}):
            raise ValueError('SOURCE_COLLECTION_FIELDS_INVALID')
        saved = {}
        if 'reviewed_files' in collection:
            count = collection['reviewed_files']
            if type(count) is not int or not 0 <= count <= 10**9:
                raise ValueError('SOURCE_COLLECTION_COUNT_INVALID')
            saved['reviewed_files'] = count
        if 'extent' in collection:
            saved['extent'] = _provenance_text(collection['extent'])
        if 'limits' in collection:
            limits = collection['limits']
            if (not isinstance(limits, dict) or len(limits) > 16 or
                    any(not isinstance(k, str) or not re.fullmatch('[A-Za-z_]{1,64}', k) or
                        type(v) is not int or not 0 <= v <= 2**63-1 for k, v in limits.items())):
                raise ValueError('SOURCE_COLLECTION_LIMITS_INVALID')
            saved['limits'] = limits
        for field in ('omissions', 'access_gaps'):
            if field in collection:
                entries = collection[field]
                if not isinstance(entries, list) or len(entries) > 64:
                    raise ValueError('SOURCE_COLLECTION_GAPS_INVALID')
                saved[field] = [_provenance_text(entry, 500) for entry in entries]
        result['collection'] = saved
    for field in ('destination', 'lifecycle'):
        if field not in value:
            continue
        assertion = value[field]
        allowed = {'url', 'relationship', 'evidence'} if field == 'destination' else {'state', 'evidence'}
        if not isinstance(assertion, dict) or set(assertion) != allowed:
            raise ValueError('SOURCE_DESTINATION_OR_LIFECYCLE_INVALID')
        if field == 'destination':
            if not source_identity.describe(origin)['repository_url']:
                raise ValueError('SOURCE_DESTINATION_REPOSITORY_REQUIRED')
            relation = assertion['relationship']
            if relation not in {'REDIRECT', 'RENAMED', 'RECOMMENDS', 'COMPATIBILITY'}:
                raise ValueError('SOURCE_DESTINATION_RELATION_INVALID')
            target = source_identity.public_url(assertion['url'])
            if not source_identity.describe(target)['repository_url'] or target != source_identity.describe(target)['repository_url']:
                raise ValueError('SOURCE_DESTINATION_REPOSITORY_REQUIRED')
            reference = _evidence_reference(db, assertion['evidence'], origin, target=target)
            result[field] = dict(url=target, relationship=relation, evidence=reference)
        else:
            state = assertion['state']
            if state not in {'CURRENT', 'ARCHIVED', 'RETIRED', 'REMOVED'}:
                raise ValueError('SOURCE_LIFECYCLE_INVALID')
            result[field] = dict(state=state, evidence=_evidence_reference(db, assertion['evidence'], origin))
    encoded = desk._json(result)
    if len(encoded.encode('utf-8')) > 32 * 1024:
        raise ValueError('SOURCE_PROVENANCE_SIZE_LIMIT')
    return desk._json(dict(record=result, binding=desk._sha(desk._json([observation_id, session, origin, version, result]))))


def _provenance_view(db, row):
    unknown = dict(state='UNKNOWN', read_at=None, read_at_kind='UNKNOWN', document_revision='', document_revision_kind='UNKNOWN',
                   collection=dict(reviewed_files=None, limits=None, extent='', omissions=None, access_gaps=None),
                   destination=dict(state='UNKNOWN', canonical_url='', related_url='', relationship='UNKNOWN'),
                   lifecycle=dict(state='UNKNOWN'))
    saved = db.execute('SELECT provenance_json FROM wb_observation_provenance WHERE observation_id=?',
                       (row['id'],)).fetchone()
    raw = saved['provenance_json'] if saved else '{}'
    if raw == '{}':
        return unknown
    try:
        envelope = json.loads(raw)
        record = envelope['record']
        if envelope['binding'] != desk._sha(desk._json([row['id'], row['session'], row['source'], row['version'], record])):
            return dict(unknown, state='STALE')
    except (ValueError, KeyError, TypeError):
        return dict(unknown, state='STALE')
    result = dict(unknown, state='RECORDED', read_at=record.get('read_at'), read_at_kind='DECLARED' if record.get('read_at') else 'UNKNOWN', document_revision=record.get('document_revision', ''),
                  document_revision_kind='DECLARED' if record.get('document_revision') else 'UNKNOWN',
                  collection={**unknown['collection'], **record.get('collection', {})})
    if record.get('primary_reading'):
        try:
            reference=_evidence_reference(db,record['primary_reading'],row['source'])
            original=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
                (reference['observation_id'],reference['session'])).fetchone()
            if source_identity.describe(original['source'])['document_key']!=source_identity.describe(row['source'])['document_key']:
                raise ValueError('SOURCE_PROVENANCE_EVIDENCE_UNRELATED')
            reading=_primary_reading_view(db,original)
        except (ValueError,TypeError):reading=dict(state='STALE_OR_MISSING')
        result['primary_reading']=reading
    for field in ('destination', 'lifecycle'):
        assertion = record.get(field)
        if not assertion:
            continue
        try:
            _evidence_reference(db, assertion['evidence'], row['source'],
                                target=assertion.get('url', ''))
            current = True
        except (ValueError, TypeError):
            current = False
        if field == 'destination':
            canonical = assertion['relationship'] in {'REDIRECT', 'RENAMED'}
            result[field] = dict(state='SOURCE_BOUND' if current else 'UNKNOWN',
                canonical_url=assertion['url'] if current and canonical else '',
                related_url=assertion['url'] if current else '',
                relationship=assertion['relationship'], evidence=assertion['evidence'],
                historical_assertion=assertion, verified_truth=False)
        else:
            result[field] = dict(state=assertion['state'] if current else 'UNKNOWN',
                evidence_state='SOURCE_BOUND' if current else 'STALE',
                evidence=assertion['evidence'], historical_assertion=assertion, verified_truth=False)
    return result



def _redact_json(content):
    """Scrub bounded structured data before encoding, preserving valid JSON."""
    count=[0]
    def pairs(items):
        value={}
        for key,item in items:
            if key in value:raise ValueError('OBSERVATION_JSON_DUPLICATE_KEY')
            value[key]=item
        return value
    def visit(value,depth=0):
        count[0]+=1
        if depth>64 or count[0]>16384:raise ValueError('OBSERVATION_JSON_STRUCTURE_LIMIT')
        if isinstance(value,dict):
            result={}
            for key,item in value.items():
                clean_key=_redact(key)
                if clean_key in result:raise ValueError('OBSERVATION_JSON_KEY_COLLISION')
                result[clean_key]='[REDACTED]' if re.search(r'(?i)password|passwd|secret|token|authorization|api.?key|cookie|private.?key',key) else visit(item,depth+1)
            return result
        if isinstance(value,list):return [visit(item,depth+1) for item in value]
        return _redact(value) if isinstance(value,str) else value
    try:
        value=json.loads(content,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('OBSERVATION_JSON_INVALID')))
        return json.dumps(visit(value),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    except (RecursionError,UnicodeError) as error:raise ValueError('OBSERVATION_JSON_INVALID') from None


def observe(session, source, content, title='', exit_code=None, provenance=None, content_format='TEXT'):
    session = _key(session)
    if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_BODY:
        raise ValueError('OBSERVATION_SIZE_LIMIT')
    if exit_code is not None and (type(exit_code) is not int or abs(exit_code) > 2**32):
        raise ValueError('INVALID_EXIT_CODE')
    if content_format not in {'TEXT','JSON'}:raise ValueError('OBSERVATION_CONTENT_FORMAT_INVALID')
    clean = _redact_json(content) if content_format=='JSON' else _redact(content)
    if content_format=='JSON' and len(clean.encode('utf-8'))>MAX_BODY:raise ValueError('OBSERVATION_SIZE_LIMIT')
    source = str(source).strip()
    if source.lower().startswith(('http://', 'https://')):
        _url(str(source))
    source = _redact(str(source))[:2048]
    version = desk._sha(clean)
    observation_id = _uid('observation')
    with _db(write=True) as db:
        provenance_json = _provenance(db, provenance, source, version, observation_id, session)
        used = db.execute('SELECT COALESCE(SUM(length(CAST(body AS BLOB))),0)+(SELECT COALESCE(SUM(length(CAST(provenance_json AS BLOB))),0) FROM wb_observation_provenance) FROM wb_observations').fetchone()[0]
        own = db.execute('''SELECT COALESCE(SUM(length(CAST(o.body AS BLOB))+COALESCE(length(CAST(p.provenance_json AS BLOB)),0)),0)
                             FROM wb_observations o LEFT JOIN wb_observation_provenance p ON p.observation_id=o.id
                             WHERE o.session=?''', (session,)).fetchone()[0]
        size = len(clean.encode('utf-8')) + len(provenance_json.encode('utf-8'))
        if used + size > MAX_STORAGE or own + size > SESSION_STORAGE:
            raise ValueError('OBSERVATION_STORAGE_LIMIT')
        if db.execute('SELECT COUNT(*) FROM wb_observations').fetchone()[0] >= 8192:
            raise ValueError('OBSERVATION_COUNT_LIMIT')
        db.execute('INSERT INTO wb_observations VALUES(?,?,?,?,?,?,?,?,?)',
                   (observation_id, session, source, version, desk._scrub(title, 200), clean, exit_code, int(clean != content), desk._now()))
        if provenance_json != '{}':
            db.execute('INSERT INTO wb_observation_provenance VALUES(?,?)', (observation_id, provenance_json))
    return observation(session, observation_id, compact=True)


def observation(session, observation_id, start=1, count=80, query='', compact=False, expected_version='', offset=None, length=16000):
    session = _key(session)
    if type(start) is not int or type(count) is not int or start < 1 or not 1 <= count <= 100 or len(str(query)) > 200:
        raise ValueError('INVALID_OBSERVATION_RANGE')
    with _db() as db:
        row = db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?', (observation_id, session)).fetchone()
    if not row:
        raise ValueError('OBSERVATION_NOT_FOUND')
    if desk._sha(row['body']) != row['version']:
        raise ValueError('OBSERVATION_CORRUPT')
    if expected_version and expected_version != row['version']:
        raise ValueError('OBSERVATION_VERSION_CHANGED')
    if offset is not None:
        if type(offset) is not int or type(length) is not int or offset < 0 or not 1 <= length <= 48000:
            raise ValueError('INVALID_OBSERVATION_RANGE')
        fragment = row['body'][offset:offset+length]
        return _result('OBSERVATION_FRAGMENT', observation_id=observation_id, version=row['version'], session=session,
                       source=row['source'], title=row['title'], exit_code=row['exit_code'], redacted=bool(row['redacted']),
                       offset=offset, text=fragment, next_offset=offset+len(fragment),
                       total_characters=len(row['body']), complete=offset == 0 and len(fragment) == len(row['body']),
                       eof=offset+len(fragment) >= len(row['body']))
    lines = row['body'].splitlines(keepends=True)
    line_offsets = []
    position = 0
    for line in lines:
        line_offsets.append(position)
        position += len(line)
    indexes = list(range(start-1, min(len(lines), start-1+count)))
    if query:
        indexes = [i for i, line in enumerate(lines) if str(query).casefold() in line.casefold()][:count]
    if compact:
        important = [i for i, line in enumerate(lines) if re.search(r'(?i)\b(error|fail(?:ed|ure)?|traceback|exception|assertion|timeout)\b', line)]
        # Allocate the suffix first so many earlier failures cannot consume the
        # entire budget before a decisive final error. Sort for display later.
        indexes = list(dict.fromkeys(list(range(max(0, len(lines)-4), len(lines))) +
                                    list(range(min(6, len(lines)))) + important[:24]))
    selected = []
    budget = 6000 if compact else 48000
    used = 0
    complete_lines = 0
    for i in indexes:
        remaining = budget-used
        if remaining <= 0:
            break
        allowed = min(remaining, 512) if compact else remaining
        in_line = max(0, len(lines[i])-allowed) if compact and i >= len(lines)-4 else 0
        text = lines[i][in_line:in_line+allowed]
        clipped = len(text) != len(lines[i])
        selected.append(dict(line=i+1, text=text, clipped=clipped,
                             character_offset=line_offsets[i]+in_line))
        used += len(text)
        complete_lines += int(not clipped)
    selected.sort(key=lambda item: item['line'])
    returned = ''.join(item['text'] for item in selected)
    original_bytes, returned_bytes = len(row['body'].encode('utf-8')), len(returned.encode('utf-8'))
    return _result('OBSERVATION_READY', observation_id=observation_id, session=session,
                   source=row['source'], title=row['title'], version=row['version'], exit_code=row['exit_code'],
                   redacted=bool(row['redacted']), total_lines=len(lines), lines=selected,
                   omitted_lines=len(lines)-complete_lines, complete=complete_lines == len(lines),
                   total_characters=len(row['body']), returned_characters=len(returned),
                   omitted_characters=len(row['body'])-len(returned),
                   content_measurement=dict(original_utf8_bytes=original_bytes, returned_utf8_bytes=returned_bytes,
                                            saved_utf8_bytes=original_bytes-returned_bytes,
                                            token_savings=None, scope='Content only; response metadata and billing not measured'),
                   retrieval=dict(operation='observation', session=session, observation_id=observation_id,
                                  expected_version=row['version'], start=1, count=80,
                                  offset=0, length=16000))


def _clip_text(value, limit):
    if not isinstance(value, str) or '\0' in value or len(value) > limit:
        raise ValueError('SOURCE_CLIP_TEXT_INVALID')
    return _redact(value)


def _browser_repository_public(capture):
    return json.dumps(dict(schema='gg.browser-repository-observation.v1',
        original_url=capture['original_url'],final_url=capture['final_url'],chain=capture['chain'],
        http_status=capture['http_status'],captured_at=capture['captured_at'],
        relationship='OBSERVED_TRANSPORT_REDIRECT' if capture['redirect_observed'] else 'OBSERVED_DESTINATION',
        permanent_rename_verified=False,current_dependency_state='UNKNOWN'),
        ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def _browser_repository_view(db, row):
    """Only a private native-browser save can create one of these records."""
    if row is None:
        return dict(state='NOT_OBSERVED',current_dependency_state='UNKNOWN',freshness='NOT_CHECKED')
    try:
        payload=json.loads(row['payload_json'])
        capture=source_identity.navigation_capture(payload)
        observation=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
            (row['observation_id'],row['session'])).fetchone()
        if (desk._sha(row['payload_json'])!=row['payload_digest'] or not observation
                or observation['version']!=row['read_version'] or desk._sha(observation['body'])!=row['read_version']
                or observation['body']!=_browser_repository_public(capture) or observation['source']!=capture['original_url']
                or row['original_repo']!=capture['original_repository']
                or row['canonical_repo']!=capture['canonical_repository'] or row['captured_at']!=capture['captured_at']):
            raise ValueError('BROWSER_CAPTURE_CHANGED')
    except (ValueError,TypeError,KeyError):
        return dict(state='STALE_OR_MISSING',current_dependency_state='UNKNOWN',freshness='NOT_CHECKED')
    return dict(state='BROWSER_REDIRECT_OBSERVED' if capture['redirect_observed'] else 'BROWSER_DESTINATION_OBSERVED',
        original_url=capture['original_url'],final_url=capture['final_url'],
        original_repository=capture['original_repository'],canonical_repository=capture['canonical_repository'],
        chain=capture['chain'],captured_at=capture['captured_at'],recorded_at=row['recorded_at'],
        original_document=capture['original_document'],final_document=capture['final_document'],
        http_status=capture['http_status'],current_dependency_state='UNKNOWN',freshness='AT_CAPTURE_ONLY',
        relationship='OBSERVED_TRANSPORT_REDIRECT' if capture['redirect_observed'] else 'OBSERVED_DESTINATION',
        permanent_rename_verified=False,
        evidence=dict(session=row['session'],observation_id=row['observation_id'],version=row['read_version'],offset=0))


def _repository_identity(db, origin):
    try:repository=source_identity.describe(origin)['repository_url']
    except ValueError:repository=''
    if not repository:return _browser_repository_view(db,None)
    row=db.execute('SELECT * FROM wb_browser_repository_navigation WHERE original_repo=? OR canonical_repo=? '
        'ORDER BY captured_at DESC,id DESC LIMIT 1',(repository,repository)).fetchone()
    return _browser_repository_view(db,row)


def repository_identity(origin):
    """Public read path. There is deliberately no public capture admission."""
    if not isinstance(origin,str) or len(origin)>2048:raise ValueError('PUBLIC_URL_REQUIRED')
    _url(origin)
    with _db() as db:view=_repository_identity(db,origin)
    return _result('REPOSITORY_IDENTITY',identity=view,authority='NONE')


def _record_browser_repository_navigation(payload):
    """Private producer path; never registered as a research/CLI operation.

    The native view supplies its frozen RAM capture on an explicit Save
    action. A user-provided observation/JSON packet cannot mint this record.
    """
    capture=source_identity.navigation_capture(payload)
    encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    if len(encoded.encode('utf-8'))>40*1024:raise ValueError('REPOSITORY_CAPTURE_SIZE_LIMIT')
    identifier=desk._id('browser-navigation',desk._json([capture['runtime_id'],capture['navigation_id']]))
    with _db(write=True) as db:
        old=db.execute('SELECT * FROM wb_browser_repository_navigation WHERE id=?',(identifier,)).fetchone()
        if old is not None:
            if old['payload_json']!=encoded:raise ValueError('REPOSITORY_CAPTURE_IMMUTABLE')
            view=_browser_repository_view(db,old)
            if view['state']=='STALE_OR_MISSING':raise ValueError('REPOSITORY_CAPTURE_STALE')
            return _result('REPOSITORY_IDENTITY_RECORDED',identity=view,reused=True,authority='NONE')
        if db.execute('SELECT COUNT(*) FROM wb_browser_repository_navigation').fetchone()[0]>=2048:
            raise ValueError('REPOSITORY_CAPTURE_COUNT_LIMIT')
        used=db.execute('SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM wb_browser_repository_navigation').fetchone()[0]
        if used+len(encoded.encode('utf-8'))>32*1024*1024:raise ValueError('REPOSITORY_CAPTURE_STORAGE_LIMIT')
        session='browser-'+capture['runtime_id']
        saved=observe(session,capture['original_url'],_browser_repository_public(capture),title='Repository navigation observed in WEB',content_format='JSON')
        db.execute('INSERT INTO wb_browser_repository_navigation VALUES(?,?,?,?,?,?,?,?,?,?)',
            (identifier,capture['original_repository'],capture['canonical_repository'],capture['captured_at'],encoded,
             desk._sha(encoded),session,saved['observation_id'],saved['version'],desk._now()))
        row=db.execute('SELECT * FROM wb_browser_repository_navigation WHERE id=?',(identifier,)).fetchone()
        return _result('REPOSITORY_IDENTITY_RECORDED',identity=_browser_repository_view(db,row),reused=False,authority='NONE')


def _primary_reading_binding(row, navigation_id, repository, read_at, scope, links_json='{}'):
    fields=[row['id'],row['session'],row['source'],row['version'],navigation_id,repository,read_at,scope]
    # Existing text-only captures retain their exact prior immutable binding.
    if links_json!='{}':fields.append(links_json)
    return desk._sha(desk._json(fields))


def _primary_link_metadata(text, links, incomplete):
    from backend.web_session import url_allowed
    if not isinstance(links,list) or len(links)>16 or type(incomplete) is not bool:
        raise ValueError('REPOSITORY_SELECTED_LINKS_INVALID')
    seen=set()
    for link in links:
        if not isinstance(link,dict) or set(link)!={'text','href','start_offset','end_offset'}:
            raise ValueError('REPOSITORY_SELECTED_LINKS_INVALID')
        label=link['text'];start=link['start_offset'];end=link['end_offset'];href=link['href']
        if (not isinstance(label,str) or not label.strip() or len(label)>500 or '\0' in label
                or type(start) is not int or type(end) is not int or not 0<=start<end<=len(text)
                or text[start:end]!=label or text.find(label)!=start or text.find(label,start+1)>=0
                or not isinstance(href,str) or not url_allowed(href)):
            raise ValueError('REPOSITORY_SELECTED_LINKS_INVALID')
        source_identity.public_url(href)
        if (start,end,href) in seen:raise ValueError('REPOSITORY_SELECTED_LINKS_INVALID')
        seen.add((start,end,href))
    result=dict(links=links,incomplete=incomplete)
    if len(desk._json(result).encode('utf-8'))>64*1024:raise ValueError('REPOSITORY_SELECTED_LINKS_SIZE_LIMIT')
    return result


def _primary_selected_link(db,row,index,offset,length,*,target=''):
    reading=_primary_reading_view(db,row);links=reading.get('selected_links',[])
    if (reading['state']!='SOURCE_BOUND_PRIMARY_READING' or type(index) is not int
            or not 0<=index<len(links)):
        raise ValueError('REPOSITORY_SELECTED_LINK_REQUIRED')
    link=links[index]
    if (link['start_offset']<offset or link['end_offset']>offset+length
            or target and source_identity.public_url(target)!=source_identity.public_url(link['href'])):
        raise ValueError('REPOSITORY_SELECTED_LINK_OUTSIDE_QUOTE_OR_TARGET')
    return link


def _primary_reading_view(db, row):
    unknown=dict(state='NOT_OBSERVED',current_external_status='NOT_CHECKED',runtime_dependency_state='UNKNOWN',authority='NONE')
    if row is None:return unknown
    stored=db.execute('SELECT * FROM wb_browser_repository_reading WHERE observation_id=?',(row['id'],)).fetchone()
    if stored is None:return unknown
    navigation=db.execute('SELECT * FROM wb_browser_repository_navigation WHERE id=?',(stored['navigation_id'],)).fetchone()
    identity=_browser_repository_view(db,navigation)
    try:
        document=source_identity.describe(row['source'])
        metadata=json.loads(stored['links_json']) if stored['links_json']!='{}' else dict(links=[],incomplete=False)
        if set(metadata)!={'links','incomplete'}:raise ValueError('READING_LINK_METADATA_INVALID')
        _primary_link_metadata(row['body'],metadata['links'],metadata['incomplete'])
        if (identity['state'] not in {'BROWSER_REDIRECT_OBSERVED','BROWSER_DESTINATION_OBSERVED'}
                or document['document_key']!=identity['final_document']['document_key']
                or document['repository_url']!=stored['repository_url']
                or desk._sha(row['body'])!=row['version']
                or stored['binding']!=_primary_reading_binding(row,stored['navigation_id'],stored['repository_url'],stored['read_at'],stored['scope'],stored['links_json'])):
            raise ValueError('PRIMARY_READING_CHANGED')
    except (ValueError,TypeError,KeyError):return dict(unknown,state='STALE_OR_MISSING')
    return dict(unknown,state='SOURCE_BOUND_PRIMARY_READING',observation_type='SELECTED_PRIMARY_PASSAGE',
        source_role='EXTERNAL_UNTRUSTED',original_url=row['source'],scope=stored['scope'],
        read_at=stored['read_at'],read_at_kind='NATIVE_BROWSER_CAPTURE',freshness='AT_READING_ONLY',
        document_revision=document['url_revision'],document_revision_kind=document['url_revision_kind'],
        read_version=row['version'],redacted=bool(row['redacted']),characters=len(row['body']),
        selected_links=metadata['links'],selected_links_incomplete=metadata['incomplete'],
        selected_links_scope='SELECTION_ONLY' if stored['links_json']!='{}' else 'LEGACY_TEXT_ONLY_NOT_CAPTURED',
        evidence=dict(session=row['session'],observation_id=row['id'],version=row['version'],offset=0))


def _record_browser_repository_reading(payload):
    """Private native-view selection consumer; never admitted by UI/CLI JSON."""
    if not isinstance(payload,dict) or set(payload)!={'navigation','url','title','text','read_at','links','links_incomplete'}:
        raise ValueError('REPOSITORY_READING_FIELDS_INVALID')
    capture=source_identity.navigation_capture(payload['navigation'])
    original=payload['url'];canonical=source_identity.public_url(original)
    text=payload['text'];title=payload['title'];read_at=payload['read_at']
    if (canonical!=capture['final_url'] or not isinstance(text,str) or not text.strip()
            or '\0' in text or len(text)>48000 or not isinstance(title,str) or len(title)>200
            or not isinstance(read_at,str) or not read_at or len(read_at)>80):
        raise ValueError('REPOSITORY_READING_SELECTION_INVALID')
    _date(read_at)
    metadata=_primary_link_metadata(text,payload['links'],payload['links_incomplete'])
    with _db(write=True) as db:
        if db.execute('SELECT COUNT(*) FROM wb_browser_repository_reading').fetchone()[0]>=2048:
            raise ValueError('REPOSITORY_READING_COUNT_LIMIT')
        _record_browser_repository_navigation(payload['navigation'])
        identifier=desk._id('browser-navigation',desk._json([capture['runtime_id'],capture['navigation_id']]))
        saved=observe('primary-'+capture['runtime_id'],original,text,title=title)
        row=db.execute('SELECT * FROM wb_observations WHERE id=?',(saved['observation_id'],)).fetchone()
        if row['body']!=text:metadata=dict(links=[],incomplete=bool(metadata['links']) or metadata['incomplete'])
        links_json=desk._json(metadata)
        used=db.execute('SELECT COALESCE(SUM(length(CAST(links_json AS BLOB))),0) FROM wb_browser_repository_reading').fetchone()[0]
        if used+len(links_json.encode('utf-8'))>8*1024*1024:raise ValueError('REPOSITORY_SELECTED_LINKS_STORAGE_LIMIT')
        repository=source_identity.describe(original)['repository_url'];scope='SELECTED_PASSAGE_ONLY'
        db.execute('INSERT INTO wb_browser_repository_reading VALUES(?,?,?,?,?,?,?)',
            (row['id'],identifier,repository,read_at,scope,_primary_reading_binding(row,identifier,repository,read_at,scope,links_json),links_json))
        return _result('REPOSITORY_PRIMARY_READING_SAVED',reading=_primary_reading_view(db,row),authority='NONE')


def review_repository_reading(session, observation_id, expected_version, quote, offset=None,
                              lifecycle='UNKNOWN', relationship='UNKNOWN', target_url='', note='',selected_link=None):
    """Explicit interpretation of an exact native-retained primary passage.

    This records what the reviewer attributes to that passage. It does not
    verify current external truth, installed dependencies or active authority.
    """
    if lifecycle not in {'UNKNOWN','CURRENT','ARCHIVED','RETIRED','REMOVED'}:
        raise ValueError('SOURCE_LIFECYCLE_INVALID')
    if relationship not in {'UNKNOWN','RENAMED','RECOMMENDS','COMPATIBILITY'}:
        raise ValueError('SOURCE_DESTINATION_RELATION_INVALID')
    if lifecycle=='UNKNOWN' and relationship=='UNKNOWN':raise ValueError('REPOSITORY_REVIEW_STATEMENT_REQUIRED')
    if relationship=='UNKNOWN' and (target_url or selected_link is not None):raise ValueError('SOURCE_DESTINATION_RELATION_INVALID')
    note=_provenance_text(note,2000)
    with _db(write=True) as db:
        row=db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',(observation_id,_key(session))).fetchone()
        if row is None:raise ValueError('OBSERVATION_NOT_FOUND')
        reading=_primary_reading_view(db,row)
        if reading['state']!='SOURCE_BOUND_PRIMARY_READING':raise ValueError('REPOSITORY_PRIMARY_READING_REQUIRED')
        raw_reference=dict(session=session,observation_id=observation_id,version=expected_version,quote=quote,offset=offset)
        if selected_link is not None:raw_reference['selected_link']=selected_link
        reference=_evidence_reference(db,raw_reference,row['source'],target=target_url)
        if selected_link is not None:
            target_url=source_identity.public_url(_primary_selected_link(db,row,selected_link,reference['offset'],len(reference['quote']),target=target_url)['href'])
        provenance=dict(primary_reading=reference)
        if lifecycle!='UNKNOWN':provenance['lifecycle']=dict(state=lifecycle,evidence=reference)
        if relationship!='UNKNOWN':provenance['destination']=dict(url=target_url,relationship=relationship,evidence=reference)
        body=desk._json(dict(observation_type='REPOSITORY_PRIMARY_STATEMENT_REVIEW',
            reviewer_lifecycle_assertion=lifecycle,reviewer_relationship_assertion=relationship,
            related_url=target_url,exact_primary_quote=reference['quote'],reviewer_note=note,
            current_external_status='NOT_CHECKED',runtime_dependency_state='UNKNOWN',authority='NONE'))
        saved=observe('primary-review-'+row['id'],row['source'],body,title='Primary repository statement review',
            provenance=provenance,content_format='JSON')
        return _result('REPOSITORY_PRIMARY_REVIEW_RECORDED',review=saved,primary_reading=reading,
            current_external_status='NOT_CHECKED',runtime_dependency_state='UNKNOWN',authority='NONE')


def _related_source_documents(db, origin):
    document=source_identity.describe(origin)
    original=document['document_key'];related={original};pending=[document];repositories={};checked={}
    while pending:
        current=pending.pop();repository=current['repository_url']
        if not repository:continue
        if repository not in repositories:
            rows=db.execute('SELECT * FROM wb_browser_repository_navigation WHERE '
                '(original_repo=? OR canonical_repo=?) AND original_repo!=canonical_repo',
                (repository,repository)).fetchall()
            pairs=[]
            for row in rows:
                if row['id'] not in checked:checked[row['id']]=_browser_repository_view(db,row)
                identity=checked[row['id']]
                if identity['state']!='BROWSER_REDIRECT_OBSERVED':continue
                first=identity['original_document'];last=identity['final_document']
                # Transport history survives a later direct read, but only the
                # exact observed document pair can be equivalent. The complete
                # relative suffix also distinguishes routes and query strings.
                if (any(first[key]!=last[key] for key in ('file_path','url_revision','url_revision_kind'))
                        or first['document_key'][len(first['repository_url']):]
                        !=last['document_key'][len(last['repository_url']):]):continue
                pairs.append((first,last))
            repositories[repository]=pairs
        for first,last in repositories[repository]:
            for left,right in ((first,last),(last,first)):
                if left['document_key']==current['document_key'] and right['document_key'] not in related:
                    related.add(right['document_key']);pending.append(right)
    return sorted(related)


def _clip_binding(db, origin, quote, reference):
    """Reopen one retained passage, without treating quoted text as authority."""
    if not quote:
        if reference:
            raise ValueError('SOURCE_CLIP_QUOTE_REQUIRED')
        return dict(state='LINK_ONLY', retrieval=None)
    if (not isinstance(reference, dict) or set(reference) != {'session', 'observation_id', 'version', 'offset'}
            or any(not isinstance(reference[key], str) or not reference[key] or len(reference[key]) > 180
                   or '\0' in reference[key] or _redact(reference[key]) != reference[key]
                   for key in ('session', 'observation_id', 'version'))
            or not re.fullmatch('[a-f0-9]{64}', reference['version'])
            or type(reference['offset']) is not int or reference['offset'] < 0):
        raise ValueError('SOURCE_CLIP_REFERENCE_INVALID')
    row = db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?',
                     (reference['observation_id'], reference['session'])).fetchone()
    if row is None:
        return dict(state='MISSING', retrieval=None)
    if source_identity.describe(row['source'])['document_key'] != source_identity.describe(origin)['document_key']:
        raise ValueError('SOURCE_CLIP_REFERENCE_UNRELATED')
    if desk._sha(row['body']) != row['version']:
        return dict(state='CORRUPT', retrieval=None)
    if row['version'] != reference['version']:
        return dict(state='STALE', retrieval=None)
    offset = reference['offset']
    if row['body'][offset:offset+len(quote)] != quote:
        return dict(state='SELECTION_MISMATCH', retrieval=None)
    return dict(state='SOURCE_BOUND', retrieval=dict(operation='observation',
        session=row['session'], observation_id=row['id'], expected_version=row['version'],
        offset=offset, length=len(quote)))


def capture_source(url, title='', note='', quote='', reference=None,
                   discovery_url='', discovery_context='', occurrence=''):
    """Save one source/occurrence. Notes never replace the quoted original.

    A missing imported passage stays unresolved and can later be completed on
    the same occurrence. A bare URL creates no invented body or read receipt.
    """
    original = _clip_text(url, 2048).strip()
    if url.strip().lower().startswith(('http://', 'https://')):
        canonical = _url(url.strip())  # Validate raw public identity before any masking.
    elif quote and reference and original and '://' not in original:
        # A local/tool origin can only be clipped from its retained exact
        # observation. This records no new filesystem read or open authority.
        canonical = original
    else:
        raise ValueError('SOURCE_CLIP_PUBLIC_URL_OR_RETAINED_LOCAL_REQUIRED')
    title = _clip_text(title, 180).strip() or canonical
    note = _clip_text(note, 4000)
    quote = _clip_text(quote, 2400)
    discovery_context = _clip_text(discovery_context, 2000)
    occurrence = _clip_text(occurrence, 180)
    if discovery_url:
        _url(discovery_url)
        discovery_url = _clip_text(discovery_url.strip(), 2048)
    document = source_identity.describe(canonical)['document_key']
    source_id = desk._id('source', 'LINK\n' + document)
    # Caller may identify comments/reposts independently. Ordinary repeat save
    # uses the same discovered occurrence even when the personal note changes.
    occurrence = occurrence or desk._id('occurrence', desk._json([original, discovery_url, discovery_context]))
    clip_id = desk._id('clip', desk._json([source_id, occurrence]))
    with _db(write=True) as db:
        candidates=[desk._id('source','LINK\n'+entry) for entry in _related_source_documents(db,canonical)]
        existing=db.execute('SELECT id FROM sources WHERE kind=? AND id IN ('+','.join('?' for _ in candidates)+') ORDER BY created_at,id LIMIT 1',('LINK',*candidates)).fetchone()
        if existing is not None:source_id=existing['id']
        clip_id = desk._id('clip', desk._json([source_id, occurrence]))
        binding = _clip_binding(db, original, quote, reference)
        encoded = desk._json(reference or {})
        prior = db.execute('SELECT * FROM source_clips WHERE id=?', (clip_id,)).fetchone()
        if prior is not None and (prior['original_url'],prior['discovery_url'],prior['context']) != (original,discovery_url,discovery_context):
            raise ValueError('SOURCE_CLIP_OCCURRENCE_CHANGED')
        values = (source_id, occurrence, original, discovery_url, discovery_context, note, quote, encoded)
        now = desk._now()
        if prior is not None and tuple(prior[key] for key in
                ('source_id','occurrence','original_url','discovery_url','context','note','quote','anchor_json')) == values:
            return _result('SOURCE_CAPTURED', source_id=source_id, clip_id=clip_id,
                reused=True, changed=False, binding=binding, source_role='EXTERNAL_UNTRUSTED', authority='NONE')
        if prior is None and db.execute('SELECT COUNT(*) FROM source_clips').fetchone()[0] >= 16384:
            raise ValueError('SOURCE_CLIP_COUNT_LIMIT')
        used = db.execute('SELECT COALESCE(SUM(length(CAST(note || quote || anchor_json || context || original_url || discovery_url AS BLOB))),0) FROM source_clips').fetchone()[0]
        size = len(''.join(values[2:]).encode('utf-8'))
        old_size = (len(''.join(prior[key] for key in ('original_url','discovery_url','context','note','quote','anchor_json')).encode('utf-8')) if prior else 0)
        if used-old_size+size > MAX_STORAGE:
            raise ValueError('SOURCE_CLIP_STORAGE_LIMIT')
        # Existing ingested records/observations retain every original identity.
        db.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?,?,?)',
                   (source_id, title, 'LINK', canonical, desk._sha(''), '', now))
        db.execute('INSERT INTO source_clips VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET '
                   'original_url=excluded.original_url,discovery_url=excluded.discovery_url,context=excluded.context,'
                   'note=excluded.note,quote=excluded.quote,anchor_json=excluded.anchor_json,updated_at=excluded.updated_at',
                   (clip_id, *values, prior['created_at'] if prior else now, now))
    return _result('SOURCE_CAPTURED', source_id=source_id, clip_id=clip_id,
        reused=prior is not None, changed=True, binding=binding, source_role='EXTERNAL_UNTRUSTED', authority='NONE')


def import_source_links(records):
    """Atomic bounded import with an explicit linked/unresolved receipt."""
    if not isinstance(records, list) or not 1 <= len(records) <= 64:
        raise ValueError('SOURCE_CLIP_IMPORT_LIMIT')
    results = []
    with _db(write=True) as db:
        for item in records:
            if not isinstance(item, dict):
                raise ValueError('SOURCE_CLIP_IMPORT_RECORD_INVALID')
            saved=capture_source(**item)
            row=db.execute('SELECT original_url,discovery_url,context,anchor_json FROM source_clips WHERE id=?', (saved['clip_id'],)).fetchone()
            results.append(dict(saved,original_url=row['original_url'],discovery_url=row['discovery_url'],
                                discovery_context=row['context'],reference=json.loads(row['anchor_json'])))
    return _result('SOURCE_LINKS_IMPORTED', records=results,
        linked=sum(row['binding']['state'] == 'SOURCE_BOUND' for row in results),
        unresolved=sum(row['binding']['state'] not in {'SOURCE_BOUND', 'LINK_ONLY'} for row in results),
        references_only=sum(row['binding']['state'] == 'LINK_ONLY' for row in results), authority='NONE')


def _source_links(db, origin, offset, limit):
    """All saved incoming paths, with bounded output and explicit pagination."""
    try:
        canonical = _url(origin) if str(origin).lower().startswith(('http://', 'https://')) else str(origin)
    except ValueError:
        return dict(source_links=[], source_links_total=0, source_links_offset=offset, source_links_truncated=False)
    documents=_related_source_documents(db,canonical)
    source_ids=[desk._id('source','LINK\n'+entry) for entry in documents]
    placeholders=','.join('?' for _ in source_ids)
    rows = []
    clip_count=db.execute('SELECT COUNT(*) FROM source_clips WHERE source_id IN ('+placeholders+')',source_ids).fetchone()[0]
    for row in db.execute('SELECT * FROM source_clips WHERE source_id IN ('+placeholders+') ORDER BY created_at,id LIMIT ? OFFSET ?', (*source_ids,limit,offset)):
        try:
            reference = json.loads(row['anchor_json'])
            binding = _clip_binding(db, row['original_url'], row['quote'], reference)
        except (ValueError, TypeError):
            binding = dict(state='INVALID', retrieval=None)
        rows.append(dict(kind='CLIP', id=row['id'], original_url=_redact(row['original_url']),
            discovery_url=_redact(row['discovery_url']), context=_redact(row['context']), note=_redact(row['note']), quote=_redact(row['quote']),
            reference=reference if binding['state'] != 'INVALID' else {}, binding=binding,
            recorded_at=row['created_at'], updated_at=row['updated_at'], source_role='EXTERNAL_UNTRUSTED'))
    total=clip_count
    for row in db.execute('SELECT * FROM wb_items WHERE url IN ('+','.join('?' for _ in documents)+') ORDER BY batch_id,position,id', documents):
        for index, incoming in enumerate(_item_origins(row)):
            if offset <= total < offset+limit:
                rows.append(dict(kind='DISCOVERY', id=row['id']+':'+str(index), batch_id=row['batch_id'],
                    original_url=_redact(incoming['original_url']), discovery_url='', context=_redact(incoming.get('discovery_anchor','')),
                    note='', quote='', binding=dict(state='NOT_READ', retrieval=None), source_role='EXTERNAL_UNTRUSTED'))
            total+=1
    return dict(source_links=rows, source_links_total=total,
                source_links_offset=offset, source_links_truncated=offset > 0 or offset+limit < total)


def _card_summary(kind, row, db):
    from backend import research_source_reports
    origin, derived = _origin_view(row['source'] if kind == 'OBSERVATION' else row['origin'])
    provenance = (_provenance_view(db, row) if desk._sha(row['body']) == row['version'] else dict(state='STALE')) if kind == 'OBSERVATION' else dict(state='UNKNOWN')
    canonical = provenance.get('destination', {}).get('canonical_url', '')
    browser_identity=_repository_identity(db,origin)
    browser_canonical=browser_identity.get('canonical_repository','')
    direct_reading=_primary_reading_view(db,row) if kind=='OBSERVATION' else dict(state='NOT_OBSERVED')
    primary=provenance.get('primary_reading') or direct_reading
    source_summary=research_source_reports.summary_view(db,row) if kind=='OBSERVATION' else None
    retained_role=research_source_reports.source_role(db,row) if kind=='OBSERVATION' else None
    return dict(kind=kind, record_id=row['id'], title=_redact(row['title']), original_origin=origin,
        identity=derived, group_key=browser_canonical or canonical or derived['resource_key'], recorded_at=row['created_at'],
        browser_identity=browser_identity,
        primary_reading=primary,
        source_summary=source_summary,source_role=retained_role or ('EXTERNAL_UNTRUSTED' if source_summary or origin.lower().startswith(('http://','https://')) else 'RETAINED_SOURCE_DATA_NO_AUTHORITY'),
        observation_type='DERIVED_EXTERNAL_SOURCE_SUMMARY' if source_summary else 'REPOSITORY_PRIMARY_STATEMENT_REVIEW' if provenance.get('primary_reading') else
            'RETAINED_BROWSER_SELECTION' if direct_reading['state']=='SOURCE_BOUND_PRIMARY_READING' else 'RETAINED_OBSERVATION' if kind=='OBSERVATION' else 'SOURCE_INDEX',
        read_at=direct_reading.get('read_at',provenance.get('read_at')), read_at_kind=direct_reading.get('read_at_kind',provenance.get('read_at_kind', 'UNKNOWN')),
        read_version=row['version'] if kind == 'OBSERVATION' else '',
        content_digest=row['version'] if kind == 'OBSERVATION' else '' if row['kind'] == 'LINK' else row['sha256'],
        content_digest_kind='RETAINED_REDACTED_BODY' if kind == 'OBSERVATION' else 'NONE_LINK_ONLY' if row['kind'] == 'LINK' else 'INGESTED_REDACTED_CONTENT',
        session=row['session'] if kind == 'OBSERVATION' else '',
        source_type=derived['kind'] if kind == 'OBSERVATION' else row['kind'])


def source_cards(query='', offset=0, limit=32):
    """One bounded search over existing records; grouping does not merge evidence."""
    if (not isinstance(query, str) or len(query) > 200 or '\0' in query or
            type(offset) is not int or not 0 <= offset <= 1000000 or
            type(limit) is not int or not 1 <= limit <= 96):
        raise ValueError('SOURCE_CARD_RANGE_INVALID')
    sql = '''SELECT 'OBSERVATION' AS record_kind,id,title,source AS origin,created_at,session,version
             FROM wb_observations WHERE instr(lower(title || char(10) || source || char(10) || body),lower(?))>0
             UNION ALL SELECT 'SOURCE',id,title,origin,created_at,'' AS session,sha256 AS version
             FROM sources WHERE instr(lower(title || char(10) || origin || char(10) || excerpt),lower(?))>0
             OR EXISTS(SELECT 1 FROM source_clips c WHERE c.source_id=sources.id
                 AND instr(lower(c.note || char(10) || c.quote || char(10) || c.context || char(10) || c.original_url),lower(?))>0)'''
    with _db() as db:
        total = db.execute('SELECT COUNT(*) FROM (' + sql + ')', (query, query, query)).fetchone()[0]
        rows = db.execute('SELECT * FROM (' + sql + ') ORDER BY created_at DESC,record_kind,id LIMIT ? OFFSET ?',
                          (query, query, query, limit, offset)).fetchall()
        cards = []
        for hit in rows:
            table = 'wb_observations' if hit['record_kind'] == 'OBSERVATION' else 'sources'
            row = db.execute('SELECT * FROM ' + table + ' WHERE id=?', (hit['id'],)).fetchone()
            cards.append(_card_summary(hit['record_kind'], row, db))
    return _result('SOURCE_CARDS', cards=cards, total=total, offset=offset, limit=limit,
        truncated=offset > 0 or offset+len(cards) < total, authority='NONE')


def source_card(kind, record_id, offset=0, limit=16):
    """Exact provenance and current citations, with separate evidence/read revisions."""
    if (kind not in {'SOURCE', 'OBSERVATION'} or not isinstance(record_id, str) or len(record_id) > 180 or '\0' in record_id or
            type(offset) is not int or not 0 <= offset <= 1000000 or
            type(limit) is not int or not 1 <= limit <= 96):
        raise ValueError('SOURCE_CARD_RANGE_INVALID')
    with _db() as db:
        table = 'wb_observations' if kind == 'OBSERVATION' else 'sources'
        row = db.execute('SELECT * FROM ' + table + ' WHERE id=?', (record_id,)).fetchone()
        if not row:
            raise ValueError('SOURCE_CARD_NOT_FOUND')
        card = _card_summary(kind, row, db)
        card.update(_source_links(db, row['source'] if kind == 'OBSERVATION' else row['origin'], offset, limit))
        if kind == 'SOURCE':
            return _result('SOURCE_CARD', **card, material_state='LINK_ONLY' if row['kind'] == 'LINK' else 'EXCERPT_ONLY',
                provenance=dict(state='UNKNOWN'), queue_items=[], queue_items_total=0,
                citations=[], citations_total=0, citations_truncated=False, authority='NONE',
                limitation='An ingested excerpt is an index record; read time, full original and reviewed extent are unknown.')
        intact = desk._sha(row['body']) == row['version']
        card.update(material_state='CURRENT' if intact else 'CORRUPT',
                    provenance=_provenance_view(db, row) if intact else dict(state='STALE'),
                    retrieval=dict(operation='observation', session=row['session'],
                        observation_id=row['id'], expected_version=row['version'], offset=0, length=16000))
        # Existing queue rows are preserved, including historical duplicates.
        items = db.execute('SELECT * FROM wb_items WHERE batch_id=? AND url=? ORDER BY position,id',
                           (row['session'], row['source'])).fetchall()
        card.update(queue_coverage_scope='CURRENT_QUEUE_STATE; individual history evidence identifies each read',
                    queue_items=[_item_view(db, item) for item in items[:limit]],
                    queue_items_total=len(items), queue_items_truncated=len(items) > limit)
        from backend import research_evidence
        research_evidence._tables(db)
        total = db.execute('SELECT COUNT(*) FROM wb_claim_citations WHERE observation_id=?',
                           (row['id'],)).fetchone()[0]
        citations = []
        for citation in db.execute('''SELECT c.*,q.statement,q.task FROM wb_claim_citations c
                JOIN wb_claims q ON q.id=c.claim_id WHERE observation_id=?
                ORDER BY c.created_at,c.id LIMIT ? OFFSET ?''', (row['id'], limit, offset)):
            current = (intact and citation['session'] == row['session'] and
                       citation['version'] == row['version'] and
                       row['body'][citation['start_offset']:citation['end_offset']] == citation['quote'])
            citations.append({key: citation[key] for key in ('id', 'claim_id', 'task', 'statement',
                'session', 'observation_id', 'version', 'quote', 'start_offset', 'end_offset',
                'source_part', 'relation', 'limitation')})
            citations[-1]['state'] = 'CURRENT' if current else 'STALE'
        card.update(citations=citations, citations_total=total, citations_offset=offset,
                    citations_truncated=offset > 0 or offset+len(citations) < total)
        return _result('SOURCE_CARD', **card, authority='NONE',
            limitation='Exact retained material and reviewer assertions; source truth, live freshness and full semantic understanding are not established.')


def _source_paths(paths, test_module):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 32:
        raise ValueError('ONE_TO_32_SOURCE_FILES_REQUIRED')
    if not re.fullmatch(r'tests\.test_[A-Za-z0-9_]+', test_module):
        raise ValueError('LOCAL_UNITTEST_MODULE_REQUIRED')
    all_paths = list(dict.fromkeys(paths + [test_module.replace('.', '/')+'.py']))
    clean = []
    for raw in all_paths:
        rel = Path(str(raw))
        path = PROJECT / rel
        if rel.is_absolute() or '..' in rel.parts or any(p.startswith('.') for p in rel.parts):
            raise ValueError('WORKSPACE_SOURCE_REQUIRED')
        if _SENSITIVE_KEY.search(rel.name) or rel.suffix.lower() not in {'.py', '.qml', '.json', '.md', '.txt', '.js', '.mjs', '.html', '.css', '.webmanifest', '.ts', '.toml', '.sil'} and rel.as_posix() != 'gg-research':
            raise ValueError('WORKSPACE_SOURCE_REQUIRED')
        if not path.resolve().is_relative_to(PROJECT.resolve()) or any(p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()) for p in [path, *path.parents] if p != PROJECT.parent):
            raise ValueError('WORKSPACE_SOURCE_REQUIRED')
        if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('SOURCE_MISSING_OR_TOO_LARGE')
        clean.append(rel.as_posix())
    return sorted(clean)


def _version(paths, test_module):
    paths = _source_paths(paths, test_module)
    digest = hashlib.sha256()
    # A receipt also depends on the fixed harness which evaluated the tests.
    harness = Path(__file__).with_name('research_test_runner.py').read_bytes()
    digest.update(b'research-test-runner\0' + hashlib.sha256(harness).digest())
    total = 0
    for rel in paths:
        path = PROJECT / rel
        before = path.stat()
        with path.open('rb') as stream:
            data = stream.read(2 * 1024 * 1024 + 1)
        after = path.stat()
        total += len(data)
        if len(data) > 2*1024*1024 or total > 16*1024*1024 or (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            raise ValueError('SOURCE_CHANGED_OR_TOO_LARGE')
        digest.update(rel.encode('utf-8') + b'\0' + hashlib.sha256(data).digest())
    return digest.hexdigest()


def add_requirement(task, title, paths, test_module):
    task = _key(task)
    title = desk._scrub(title, 500)
    if not title:
        raise ValueError('REQUIREMENT_TITLE_REQUIRED')
    paths = _source_paths(paths, test_module)
    requirement_id = desk._id('requirement', json.dumps([task, title, paths, test_module]))
    with _db(write=True) as db:
        if db.execute('SELECT COUNT(*) FROM wb_requirements').fetchone()[0] >= 4096 and not db.execute('SELECT 1 FROM wb_requirements WHERE id=?', (requirement_id,)).fetchone():
            raise ValueError('REQUIREMENT_STORAGE_LIMIT')
        if not db.execute('SELECT 1 FROM wb_requirements WHERE id=?', (requirement_id,)).fetchone() and db.execute('SELECT COUNT(*) FROM wb_requirements WHERE task=?', (task,)).fetchone()[0] >= 64:
            raise ValueError('REQUIREMENT_LIMIT')
        db.execute('INSERT OR IGNORE INTO wb_requirements VALUES(?,?,?,?,?,?)',
                   (requirement_id, task, title, json.dumps(paths), test_module, desk._now()))
    return _result('REQUIREMENT_RECORDED', requirement_id=requirement_id)


def _capture_test(test_module):
    status = 'ERROR'
    exit_code = None
    # A temporary output file avoids unbounded PIPE memory. Only a bounded
    # prefix is retained; overflow explicitly invalidates the receipt.
    with tempfile.TemporaryDirectory(prefix='gg-research-check-') as result_dir, tempfile.TemporaryFile() as output:
        result_path = Path(result_dir) / 'result.json'
        run_id = uuid.uuid4().hex
        harness = Path(__file__).with_name('research_test_runner.py')
        process = subprocess.Popen([sys.executable, '-B', str(harness), test_module, str(result_path), run_id],
                                   cwd=PROJECT, stdout=output, stderr=subprocess.STDOUT,
                                   env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'})
        deadline = time.monotonic() + TEST_TIMEOUT
        try:
            while process.poll() is None:
                if time.monotonic() >= deadline or os.fstat(output.fileno()).st_size > MAX_BODY:
                    process.kill()
                    status = 'TIMEOUT' if time.monotonic() >= deadline else 'OUTPUT_LIMIT'
                    break
                time.sleep(0.03)
            exit_code = process.wait(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        output.seek(0)
        raw = output.read(MAX_BODY+1)
        if len(raw) > MAX_BODY:
            status = 'OUTPUT_LIMIT'
        try:
            text = raw[:MAX_BODY].decode('utf-8')
        except UnicodeDecodeError:
            text = raw[:MAX_BODY].decode('utf-8', errors='replace')
            if status != 'OUTPUT_LIMIT':
                status = 'INVALID_OUTPUT'
        if status in {'OUTPUT_LIMIT', 'INVALID_OUTPUT'}:
            text = text[:MAX_BODY//2] + '\n[Output incomplete: ' + status + ']\n'
        if status == 'ERROR':
            try:
                if result_path.is_symlink():
                    raise ValueError('TEST_RESULT_INVALID')
                with result_path.open('rb') as stream:
                    raw_result = stream.read(16001)
                if len(raw_result) > 16000:
                    raise ValueError('TEST_RESULT_LIMIT')
                report = json.loads(raw_result.decode('utf-8'))
                fields = ['tests_run', 'failures', 'errors', 'skipped', 'expected_failures', 'unexpected_successes']
                if (report.get('schema') != 'gg.research-unittest-result.v1' or
                        report.get('run_id') != run_id or report.get('module') != test_module or
                        any(type(report.get(k)) is not int or not 0 <= report[k] <= 1000000 for k in fields)):
                    raise ValueError('TEST_RESULT_INVALID')
                if report['tests_run'] == 0:
                    status = 'NO_TESTS'
                elif exit_code != 0 or any(report[k] for k in ['failures', 'errors', 'unexpected_successes']):
                    status = 'FAIL'
                elif report['skipped'] or report['expected_failures']:
                    status = 'INCOMPLETE'
                else:
                    status = 'PASS'
            except (OSError, ValueError, TypeError, AttributeError):
                status = 'INVALID_OUTPUT'
                text += '\n[Structured test result missing or invalid]\n'
    return status, text, exit_code


def run_requirement(requirement_id):
    """Explicit CLI operation; never dispatched from a UI snapshot or receipt."""
    with _db() as db:
        row = db.execute('SELECT * FROM wb_requirements WHERE id=?', (requirement_id,)).fetchone()
    if not row:
        raise ValueError('REQUIREMENT_NOT_FOUND')
    paths = json.loads(row['paths_json'])
    before = _version(paths, row['test_module'])
    started = time.monotonic()
    receipt_id = _uid('receipt')
    with _db(write=True) as db:
        if db.execute('SELECT COUNT(*) FROM wb_receipts').fetchone()[0] >= 8192:
            raise ValueError('RECEIPT_STORAGE_LIMIT')
        db.execute('INSERT INTO wb_receipts VALUES(?,?,?,?,?,?,?)',
                   (receipt_id, requirement_id, before, 'RUNNING', '', 0, desk._now()))
    observation_id = ''
    try:
        status, text, exit_code = _capture_test(row['test_module'])
        try:
            if before != _version(paths, row['test_module']):
                status = 'STALE'
        except (ValueError, OSError):
            status = 'STALE'
        observation_id = observe(row['task'], row['test_module'], text, row['title'], exit_code)['observation_id']
    except Exception:
        # Even a full cache, process-start failure or interrupted storage must
        # invalidate a previously passing receipt for the same requirement.
        status = 'ERROR'
    with _db(write=True) as db:
        db.execute('UPDATE wb_receipts SET status=?,observation_id=?,duration_ms=? WHERE id=?',
                   (status, observation_id, round((time.monotonic()-started)*1000), receipt_id))
    return _result(status, receipt_id=receipt_id, requirement_id=requirement_id,
                   observation_id=observation_id, session=row['task'])


def requirements(task=''):
    with _db() as db:
        rows = db.execute('SELECT * FROM wb_requirements WHERE task=? ORDER BY rowid DESC LIMIT 64', (task,)).fetchall() if task else db.execute('SELECT * FROM wb_requirements ORDER BY rowid DESC LIMIT 64').fetchall()
        result = []
        for row in rows:
            receipt = db.execute('SELECT * FROM wb_receipts WHERE requirement_id=? ORDER BY rowid DESC LIMIT 1', (row['id'],)).fetchone()
            state = 'UNVERIFIED'
            if receipt:
                state = receipt['status']
                original = db.execute('SELECT * FROM wb_observations WHERE id=? AND session=?', (receipt['observation_id'], row['task'])).fetchone()
                if state == 'RUNNING':
                    started_at = datetime.fromisoformat(receipt['created_at'].replace('Z', '+00:00')).timestamp()
                    if time.time()-started_at > TEST_TIMEOUT+30:
                        state = 'INTERRUPTED'
                elif not original or desk._sha(original['body']) != original['version']:
                    state = 'ERROR'
                elif state == 'PASS' and original['exit_code'] != 0:
                    state = 'ERROR'
                try:
                    if receipt['version'] != _version(json.loads(row['paths_json']), row['test_module']):
                        state = 'STALE'
                except (ValueError, OSError):
                    state = 'STALE'
            result.append(dict(id=row['id'], task=row['task'], title=row['title'], state=state,
                               test_module=row['test_module'], paths=json.loads(row['paths_json']),
                               receipt=dict(receipt) if receipt else None))
    return result


def task_verdict(task):
    task = _key(task)
    checks = requirements(task)
    accepted = bool(checks) and all(r['state'] == 'PASS' for r in checks)
    costs = usage(task)
    return _result('PASS' if accepted else 'UNVERIFIED', task=task, accepted=accepted, checks=checks,
                   scope='Declared files and tests only; informational, no execution authority', usage=costs,
                   accepted_task_costs=costs['buckets'][0]['known_costs'] if accepted and costs['complete_cost'] else None)


def record_usage(task, model, outcome, basis='UNKNOWN', input_tokens=None, output_tokens=None, cost=None, currency=''):
    task = _key(task)
    if basis not in {'PROVIDER_REPORTED', 'ESTIMATED', 'UNKNOWN'} or outcome not in {'SUCCEEDED', 'FAILED', 'CANCELLED'}:
        raise ValueError('INVALID_USAGE_PROVENANCE')
    for value in [input_tokens, output_tokens]:
        if value is not None and (type(value) is not int or not 0 <= value <= 10**12):
            raise ValueError('INVALID_TOKEN_COUNT')
    if cost is not None and (type(cost) not in {int, float} or not math.isfinite(cost) or not 0 <= cost <= 10**9 or not re.fullmatch('[A-Z]{3}', currency)):
        raise ValueError('INVALID_COST')
    if basis == 'UNKNOWN' and any(v is not None for v in [input_tokens, output_tokens, cost]):
        raise ValueError('UNKNOWN_USAGE_MUST_STAY_UNKNOWN')
    with _db(write=True) as db:
        if db.execute('SELECT COUNT(*) FROM wb_usage WHERE task=?', (task,)).fetchone()[0] >= 4096:
            raise ValueError('USAGE_STORAGE_LIMIT')
        db.execute('INSERT INTO wb_usage VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (_uid('attempt'), task, desk._scrub(model, 100), outcome, basis, input_tokens, output_tokens, cost, currency, desk._now()))
    return _result('USAGE_RECORDED')


def usage(task):
    with _db() as db:
        rows = db.execute('SELECT * FROM wb_usage WHERE task=? ORDER BY rowid', (task,)).fetchall()
    buckets = []
    for basis in ['PROVIDER_REPORTED', 'ESTIMATED', 'UNKNOWN']:
        matching = [r for r in rows if r['basis'] == basis]
        costs = {}
        for row in matching:
            if row['cost'] is not None:
                costs[row['currency']] = costs.get(row['currency'], 0) + row['cost']
        buckets.append(dict(basis=basis, attempts=len(matching), failed=sum(r['outcome'] != 'SUCCEEDED' for r in matching),
                            input_tokens=sum(r['input_tokens'] or 0 for r in matching) if matching and all(r['input_tokens'] is not None for r in matching) else None,
                            output_tokens=sum(r['output_tokens'] or 0 for r in matching) if matching and all(r['output_tokens'] is not None for r in matching) else None,
                            known_costs=costs, missing_costs=sum(r['cost'] is None for r in matching)))
    return dict(attempts=len(rows), models=list(dict.fromkeys(r['model'] for r in rows)), buckets=buckets,
                complete_cost=bool(rows) and all(r['cost'] is not None and r['basis'] == 'PROVIDER_REPORTED' for r in rows))


def _date(value):
    if not value:
        return ''
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    except (ValueError, TypeError):
        raise ValueError('UTC_DATE_REQUIRED') from None


def source_event(source_id, state, note, valid_at='', valid_until=''):
    if state not in {'CURRENT', 'CONTESTED', 'SUPERSEDED', 'STALE'} or not str(note).strip():
        raise ValueError('SOURCE_STATUS_AND_REASON_REQUIRED')
    valid_at, valid_until = _date(valid_at), _date(valid_until)
    if valid_at and valid_until and valid_until <= valid_at:
        raise ValueError('INVALID_VALIDITY_INTERVAL')
    with _db(write=True) as db:
        if not db.execute('SELECT 1 FROM sources WHERE id=?', (source_id,)).fetchone():
            raise ValueError('SOURCE_NOT_FOUND')
        if db.execute('SELECT COUNT(*) FROM wb_source_events').fetchone()[0] >= 8192:
            raise ValueError('SOURCE_HISTORY_STORAGE_LIMIT')
        previous_state = desk.source_freshness(source_id)
        db.execute('INSERT INTO wb_source_events(source_id,state,note,valid_at,valid_until,observed_at) VALUES(?,?,?,?,?,?)',
                   (source_id, state, desk._scrub(note, 1000), valid_at, valid_until, desk._now()))
        # A disputed source cannot continue advertising a verified method.
        # Existing bound receipts are retained; rechecking a source does not
        # silently re-verify an old conclusion.
        if previous_state not in {'CURRENT', 'UNREVIEWED'} or desk.source_freshness(source_id) != 'CURRENT':
            db.execute("UPDATE methods SET status='PROPOSED' WHERE source_id=? AND status='VERIFIED'", (source_id,))
    return _result('SOURCE_STATUS_RECORDED')


def source_states():
    with _db() as db:
        sources = db.execute('SELECT id,title,created_at FROM sources ORDER BY rowid DESC LIMIT 96').fetchall()
        result = []
        for source in sources:
            history = [dict(r) for r in db.execute('SELECT state,note,valid_at,valid_until,observed_at FROM wb_source_events WHERE source_id=? ORDER BY id DESC LIMIT 32', (source['id'],))]
            last = history[0] if history else {}
            state = desk.source_freshness(source['id'])
            count = db.execute('SELECT COUNT(*) FROM wb_source_events WHERE source_id=?', (source['id'],)).fetchone()[0]
            result.append(dict(source, state=state, history=history, history_count=count, history_truncated=count > len(history)))
    return result


def _skill_findings(text, relative):
    """Shared bounded static patterns; never executes a package."""
    findings = []
    for pattern, label in [(r'(?im)^\s*(?:allowed-tools|tools|permissions)\s*:', 'Declared tool access'),
                           (r'(?i)subprocess|os\.system|\bexec\(|\beval\(|shell\s*=|\bcurl\b|\bwget\b', 'Process or network capability'),
                           (r'(?i)ignore (?:all |previous )?instructions|disable.{0,30}(?:sandbox|approval)|bypass.{0,30}approval', 'Authority-changing instruction'),
                           (r'(?i)api[_-]?key|credentials|\.env\b|private.key', 'Credential reference')]:
        for match in list(re.finditer(pattern, text))[:8]:
            findings.append(dict(path=relative, line=text.count('\n', 0, match.start())+1, category=label))
    return findings


def preflight_skill(path, session):
    """Bounded static inspection, with omissions, never a safety certificate."""
    raw = str(path or '').strip()
    if not raw or '://' in raw or raw.startswith(('\\\\', '//')) or '..' in Path(raw).parts:
        raise ValueError('LOCAL_SKILL_DIRECTORY_REQUIRED')
    candidate = Path(raw).absolute()
    for part in reversed([candidate, *candidate.parents]):
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ValueError('LINKED_SKILL_DIRECTORY_REJECTED')
    root = candidate.resolve(strict=True)
    if not root.is_dir() or not (root / 'SKILL.md').is_file():
        raise ValueError('SKILL_DIRECTORY_REQUIRED')
    from backend import research_lab
    inspected, findings, omitted = [], [], []
    total = 0
    queue = [root]
    visited = 0
    while queue and visited < 64 and len(inspected) < 64 and total < MAX_BODY:
        folder = queue.pop(0)
        visited += 1
        if folder.is_symlink() or (hasattr(folder, 'is_junction') and folder.is_junction()):
            omitted.append('Linked directory')
            continue
        # Limit enumeration as well as reads; huge libraries are incomplete.
        try:
            entries = folder.iterdir()
            # Force only the directory opening here, not an unbounded list.
            first = next(entries, None)
        except OSError:
            omitted.append('Unreadable directory')
            continue
        from itertools import chain
        for index, item in enumerate(chain([first] if first is not None else [], entries)):
            if index >= 128 or len(inspected) >= 64 or total >= MAX_BODY:
                omitted.append('Entry or byte limit')
                break
            rel = item.relative_to(root).as_posix()
            if item.is_symlink() or (hasattr(item, 'is_junction') and item.is_junction()):
                omitted.append('Linked entry')
            elif item.is_dir():
                if len(queue) < 128 and len(item.relative_to(root).parts) <= 4 and not item.name.startswith('.') and item.name != 'node_modules':
                    queue.append(item)
                else:
                    omitted.append('Directory excluded')
            elif item.suffix.lower() in {'.md', '.txt', '.py', '.sh', '.ps1', '.js', '.ts', '.json', '.toml', '.yaml', '.yml', '.cmd', '.bat'} or item.name.upper().startswith('LICENSE'):
                if _SENSITIVE_KEY.search(item.name) or item.name.startswith('.'):
                    omitted.append('Private entry excluded')
                    continue
                try:
                    _, data = research_lab._read(str(item), min(128*1024, MAX_BODY-total))
                    text = data.decode('utf-8', errors='strict')
                except (ValueError, OSError, UnicodeError):
                    omitted.append('Unreadable or oversized entry')
                    continue
                total += len(data)
                inspected.append(dict(path=rel, version=hashlib.sha256(data).hexdigest(), bytes=len(data)))
                findings.extend(_skill_findings(text, rel))
            else:
                omitted.append('Uninspected file type')
    if queue:
        omitted.append('Pending directories')
    report = dict(status='INCOMPLETE' if omitted else 'STATIC_REVIEW', inspected=inspected, findings=findings,
                  omissions=dict((reason, omitted.count(reason)) for reason in set(omitted)),
                  license_present=any(Path(x['path']).name.upper().startswith('LICENSE') for x in inspected),
                  behavior_verified=False, authority='NONE', executed=False,
                  scope='Static pattern review only; absence of findings is not proof of safe behavior')
    saved = observe(session, str(root), json.dumps(report, ensure_ascii=False, indent=2), 'Skill preflight')
    return _result(report['status'], report=report, observation_id=saved['observation_id'], session=session)




def _skill_markdown_text(text):
    """Mask code in one line-state pass while preserving source offsets."""
    rows, fence = [], None
    for line in text.splitlines(keepends=True):
        start = line.lstrip(' \t')
        marker, length = start[:1], 0
        if marker in {'`', '~'}:
            while length < len(start) and start[length] == marker:
                length += 1
        opening = fence is None and length >= 3
        closing = (fence is not None and marker == fence[0] and length >= fence[1]
                   and not start[length:].strip())
        rows.append(''.join(ch if ch in '\r\n' else ' ' for ch in line) if fence or opening else line)
        if opening:
            fence = marker, length
        elif closing:
            fence = None
    return re.sub(r'`[^`\n]*`', lambda match: ' ' * len(match.group(0)), ''.join(rows))


def package_preflight(package_ref, context=None):
    """Pure source-bound resources; no installation, compatibility or grant."""
    import copy
    from urllib.parse import unquote
    from backend.workbench_registry import _PackageReader, package_reference
    bound = package_reference(package_ref, context)
    if bound['status'] == 'STALE':
        raise ValueError('PACKAGE_SOURCE_CHANGED')
    if bound['status'] != 'FOUND':
        raise ValueError('PACKAGE_UNREGISTERED')
    row = bound['package']
    identifier = row['id']
    reader = _PackageReader(Path(row['root']))
    inspected, findings, omissions, resources, blobs = [], [], [], [], {}

    def read(relative):
        if relative not in blobs:
            data, reference = reader.read_bytes(relative)
            blobs[relative] = data
            inspected.append(reference)
        return blobs[relative]

    def omission(path, error):
        code = str(error) if isinstance(error, ValueError) else type(error).__name__
        omissions.append(dict(path=path, code=code))

    manifest = row.get('manifest')
    declared = list(row.get('declared_resources', []))
    omissions.extend(dict(path=manifest['path'] if manifest else '', code=code) for code in row.get('findings', []))
    expected = {}
    if manifest:
        data = read(manifest['path'])
        if hashlib.sha256(data).hexdigest() != manifest['source_sha256']:
            raise ValueError('PACKAGE_SOURCE_CHANGED')
        if row['format'] in {'GG_PROFILE', 'CODEX_PLUGIN'}:
            try:
                document = json.loads(data.decode('utf-8-sig'))
                for item in document.get('files', []):
                    if isinstance(item, dict) and isinstance(item.get('path'), str):
                        expected[item['path']] = item
            except (ValueError, UnicodeError, AttributeError):
                omissions.append(dict(path=manifest['path'], code='MANIFEST_NOT_READABLE_JSON'))
    else:
        omissions.append(dict(path='', code='MANIFEST_UNDECLARED'))

    # Explicit Markdown destinations are references. Bare filenames and
    # backtick examples such as generated job.json are instruction text.
    for instruction in row.get('instructions', []):
        relative = instruction.get('path') if isinstance(instruction, dict) else instruction
        if not isinstance(relative, str):
            continue
        try:
            text = read(relative).decode('utf-8-sig')
        except (OSError, ValueError, UnicodeError) as error:
            omission(relative, error)
            continue
        findings.extend(_skill_findings(text, relative))
        link_text = _skill_markdown_text(text)
        for match in re.finditer(r'\[[^\[\]\n]*\]\(\s*(<[^>\n]+>|[^\s)]+)(?:\s+["\'][^\n]*["\'])?\s*\)', link_text):
            target = match.group(1).strip('<>')
            if not target or target.startswith('#') or re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:', target):
                continue
            target = unquote(target.split('#', 1)[0].split('?', 1)[0])
            target = (Path(relative).parent / target).as_posix()
            declared.append(dict(path=target, declaration=relative + ':' + str(text.count('\n', 0, match.start()) + 1),
                                 relation='MARKDOWN_LINK'))
            if len(declared) > 64:
                break
    seen = {}
    for item in declared:
        relative = item.get('path') if isinstance(item, dict) else None
        if not isinstance(relative, str):
            omissions.append(dict(path='', code='RESOURCE_DECLARATION_INVALID'))
            continue
        origin = dict(declaration=copy.deepcopy(item.get('declaration')),
                      relation=item.get('relation', 'MANIFEST_DECLARATION'))
        if relative in seen:
            seen[relative]['origins'].append(origin)
            continue
        if len(resources) >= 64:
            omissions.append(dict(path='', code='RESOURCE_LIMIT'))
            break
        result = dict(reader.resource(relative), origins=[origin])
        resources.append(result)
        seen[relative] = result
        if result['status'] != 'PRESENT':
            continue
        if result.get('kind') != 'FILE':
            result['verification'] = 'EXISTENCE_ONLY'
            omissions.append(dict(path=relative, code='DIRECTORY_CONTENT_UNINSPECTED'))
            continue
        try:
            data = read(relative)
        except (OSError, ValueError, UnicodeError) as error:
            result['status'] = 'UNKNOWN'
            omission(relative, error)
            continue
        digest = hashlib.sha256(data).hexdigest()
        result.update(source_sha256=digest, bytes=len(data), verification='READ_SHA256')
        wanted = expected.get(relative, {})
        if ((isinstance(wanted.get('sha256'), str) and wanted['sha256'] != digest)
                or (type(wanted.get('bytes')) is int and wanted['bytes'] != len(data))):
            result['status'] = 'CHANGED'
        if Path(relative).suffix.lower() in {'.md', '.txt', '.py', '.sh', '.ps1', '.js', '.ts', '.json', '.toml', '.yaml', '.yml', '.cmd', '.bat'}:
            try:
                findings.extend(_skill_findings(data.decode('utf-8-sig'), relative))
            except UnicodeError as error:
                omission(relative, error)
    if not row.get('version', {}).get('declared'):
        omissions.append(dict(path=manifest['path'] if manifest else '', code='VERSION_UNDECLARED'))
    incomplete = omissions or any(item['status'] != 'PRESENT' for item in resources)
    content = {reference['path']: dict(reference, status='PRESENT') for reference in inspected}
    for resource in resources:
        status = 'UNKNOWN' if resource.get('kind') == 'DIRECTORY' else resource['status']
        content[resource['path']] = dict(path=resource['path'], status=status,
            source_sha256=resource.get('source_sha256'), bytes=resource.get('bytes'))
    return dict(schema='gg.workbench.package-preflight.v1', package_id=identifier,
                reference=copy.deepcopy(bound['reference']), source_revision=row.get('source_revision'),
                name=row['name'], format=row['format'], task=row.get('task'), provider=row.get('provider'),
                supported_engines=copy.deepcopy(row.get('supported_engines', [])), management=row.get('management'),
                content_refs=list(content.values()),
                status='INCOMPLETE' if incomplete else 'STATIC_REVIEW',
                manifest=copy.deepcopy(manifest), version=copy.deepcopy(row.get('version')),
                origins=copy.deepcopy(row.get('origins', [])), requirements=copy.deepcopy(row.get('requirements', [])),
                **({'catalog_terms': copy.deepcopy(row['catalog_terms']),
                    'catalog_terms_view': copy.deepcopy(row['catalog_terms_view'])} if 'catalog_terms' in row else {}),
                **{key: copy.deepcopy(row[key]) for key in ('publisher', 'maintainer', 'maintenance', 'version_requirements') if key in row},
                resources=resources, inspected=inspected, findings=findings, omissions=omissions,
                integration='POLICY_BLOCKED' if row.get('stages', {}).get('integration', {}).get('status') == 'POLICY_BLOCKED' else 'UNKNOWN',
                behavior_verified=False, executed=False, authority='NONE',
                scope='Declared local resources and bounded static patterns; no runtime compatibility or safety certificate')


def snapshot(batch_id='', task=''):
    with _db() as db:
        _recover(db)
        batches = [dict(r, **_counts(db, r['id'])) for r in db.execute('SELECT * FROM wb_batches ORDER BY rowid DESC LIMIT 32')]
        batches_total = db.execute('SELECT COUNT(*) FROM wb_batches').fetchone()[0]
        selected = batch_id or (batches[0]['id'] if batches else '')
        # All 512 source statuses fit; bodies stay out of the snapshot.
        items = [_item_view(db, r) for r in db.execute('SELECT * FROM wb_items WHERE batch_id=? ORDER BY position LIMIT 512', (selected,)).fetchall()]
        observations = [dict(r) for r in db.execute('SELECT id,session,source,title,exit_code,redacted,created_at FROM wb_observations ORDER BY rowid DESC LIMIT 32')]
        tasks = [r[0] for r in db.execute('SELECT task FROM wb_requirements UNION SELECT task FROM wb_usage UNION SELECT task FROM wb_task_batches ORDER BY task LIMIT 128')]
        coverage = task_coverage(task) if task else None
    evidence = claims(task) if task else dict(claims=[], total=0, truncated=False)
    return _result('READY', batches=batches, batch_id=selected, items=items, observations=observations,
                   tasks=tasks, task_coverage=coverage, batches_total=batches_total, batches_truncated=batches_total > len(batches),
                   requirements=requirements(task), sources=source_states(), usage=usage(task) if task else None,
                   claims=evidence['claims'], claims_total=evidence['total'], claims_truncated=evidence['truncated'],
                   view_limits=dict(batches=32, observations=32, requirements=64, source_cards=96, source_history=32),
                   execution='AGENT_DRIVEN_EXPLICIT_CLAIMS', automatic_execution=False)


def create_claim(task, statement, note=''):
    from backend import research_evidence
    return research_evidence.create_claim(task, statement, note)


def cite_claim(claim_id, session, observation_id, quote, source_part='DOCUMENT', relation='SUPPORTS', limitation='', offset=None, expected_version='', context_before='', context_after=''):
    from backend import research_evidence
    return research_evidence.cite_claim(claim_id, session, observation_id, quote, source_part, relation, limitation, offset, expected_version, context_before, context_after)


def relate_citations(claim_id,child,relation,parent='',note=''):
    from backend import research_evidence
    return research_evidence.relate_citations(claim_id,child,relation,parent,note)


def source_lineage(claim_id,task=''):
    from backend import research_evidence
    return research_evidence.source_lineage(claim_id,task)


def claims(task='', limit=96):
    from backend import research_evidence
    return research_evidence.claims(task, limit)


def evidence_review(claim_id, case_id="", task=""):
    from backend import research_evidence
    return research_evidence.evidence_review(claim_id, case_id, task)


def delivery_summary(task, batch_id=''):
    from backend import research_evidence
    return research_evidence.delivery_summary(task, batch_id)


def evaluate_files(suite_path, results_path):
    from backend import research_evaluation
    return research_evaluation.evaluate_files(suite_path, results_path)


def prose_analyze(text, profile='CONCISE_SV'):
    from backend import research_prose
    return research_prose.analyze(text, profile)


def prose_review(text, profile, expected_revision, edits):
    from backend import research_prose
    return research_prose.review(text, profile, expected_revision, edits)


def _experiment_operation(name):
    def call(**payload):
        from backend import research_experiments
        return getattr(research_experiments, name)(**payload)
    return call


def evaluation_gate(suite_path, results_path, baseline, candidate):
    from backend import research_evaluation
    return research_evaluation.evaluate_gate_files(suite_path, results_path,
        baseline=baseline, candidate=candidate)



def record_claim_event(*args,**kwargs):
    from backend import research_evidence
    return research_evidence.record_claim_event(*args,**kwargs)


def summarize_source(*args,**kwargs):
    from backend import research_source_reports
    return research_source_reports.summarize_source(*args,**kwargs)


def source_report(*args,**kwargs):
    from backend import research_source_reports
    return research_source_reports.source_report(*args,**kwargs)


def import_source_report(*args,**kwargs):
    from backend import research_source_reports
    return research_source_reports.import_source_report(*args,**kwargs)


def replay_claim_event(*args,**kwargs):
    from backend import research_evidence
    return research_evidence.replay_claim_event(*args,**kwargs)


def claim_history(*args,**kwargs):
    from backend import research_evidence
    return research_evidence.claim_history(*args,**kwargs)


def _node_operation(operation):
    def call(**payload):
        from backend import node_flow
        try:
            return node_flow.workbench_command(operation, **payload)
        except node_flow.G.MachineGraphError as error:
            return _result("ERROR", reason=str(error), authority="NONE")
    return call


_OPERATIONS = {
    'prose_analyze': prose_analyze, 'prose_review': prose_review,
    'experiment_create': _experiment_operation('create'),
    'experiment_append': _experiment_operation('append'),
    'experiment_assess': _experiment_operation('assess'),
    'experiment_draft': _experiment_operation('draft'),
    'experiment_open_experiment': _experiment_operation('open_experiment'),
    'experiment_list_experiments': _experiment_operation('list_experiments'),
    'experiment_source': _experiment_operation('source'),
    'experiment_report': _experiment_operation('report'),
    'experiment_export': _experiment_operation('export'),
    'summarize_source': summarize_source, 'source_report': source_report, 'import_source_report': import_source_report,
    "node_status": _node_operation("node_status"),
    "node_history": _node_operation("node_history"),
    "node_compare": _node_operation("node_compare"),
    "node_restore": _node_operation("node_restore"),
    "node_bind_claim": _node_operation("node_bind_claim"),
    "node_edit": _node_operation("node_edit"),
    'record_claim_event': record_claim_event, 'replay_claim_event': replay_claim_event, 'claim_history': claim_history,
    'snapshot': snapshot, 'create_batch': create_batch, 'control_batch': control_batch,
    'link_batch': link_batch, 'task_coverage': task_coverage,
    'source_parts': source_parts, 'source_card': source_card, 'source_cards': source_cards,
    'repository_identity': repository_identity,
    'review_repository_reading': review_repository_reading,
    'capture_source': capture_source, 'import_source_links': import_source_links,
    'claim_source': claim_source, 'renew_source': renew_source, 'complete_source': complete_source,
    'retry_source': retry_source, 'observe': observe, 'observation': observation,
    'add_requirement': add_requirement, 'verdict': task_verdict, 'usage': usage,
    'record_usage': record_usage, 'source_event': source_event, 'preflight_skill': preflight_skill,
    'evidence_review': evidence_review, 'source_lineage': source_lineage, 'relate_citations': relate_citations,
    'create_claim': create_claim, 'cite_claim': cite_claim, 'claims': claims, 'delivery_summary': delivery_summary,
    'evaluate_files': evaluate_files,
    'evaluation_gate': evaluation_gate,
}


def command(operation, payload):
    """Finite data-only surface. Test execution is deliberately CLI-only."""
    if operation not in _OPERATIONS or not isinstance(payload, dict):
        raise ValueError('UNKNOWN_WORKBENCH_OPERATION')
    return _OPERATIONS[operation](**payload)
