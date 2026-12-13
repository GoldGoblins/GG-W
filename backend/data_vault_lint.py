"""Bounded note maintenance proposals in the existing vault review store.

No original writes. A reviewed proposal never executes a merge or repairs a
link. Source identity/revision and scan coverage remain part of every report.
"""
from __future__ import annotations

import hashlib
from bisect import bisect_right
import json
import os
import posixpath
import re
import sqlite3
import stat
import time
import uuid
from pathlib import Path

from backend import data_vault as vault
from backend import data_vault_context as ctx

MAX_NOTES = 128
MAX_ENTRIES = 4096
MAX_BYTES = 4 * 1024 * 1024
MAX_FINDINGS = 256
SECONDS = .5


def _strings(value, maximum, code):
    if (not isinstance(value, list) or len(value) > maximum
            or any(not isinstance(s, str) or not s or len(s) > 240 or any(ord(c) < 32 for c in s) for s in value)
            or len(set(value)) != len(value)):
        raise ValueError(code)
    return value


def _config(value):
    if not isinstance(value, dict) or set(value) != {'allowed_tags', 'mocs', 'planned_links'}:
        raise ValueError('VAULT_LINT_CONFIG_INVALID')
    _strings(value['allowed_tags'], 128, 'VAULT_LINT_TAGS_INVALID')
    _strings(value['mocs'], 32, 'VAULT_LINT_MOCS_INVALID')
    planned = value['planned_links']
    if not isinstance(planned, list) or len(planned) > 128:
        raise ValueError('VAULT_LINT_PLANNED_INVALID')
    for row in planned:
        if not isinstance(row, dict) or set(row) != {'from', 'target'}:
            raise ValueError('VAULT_LINT_PLANNED_INVALID')
        for field in ('from', 'target'):
            ctx.text(row[field], 512, 'VAULT_LINT_PLANNED_INVALID')
    return value


def _visible_text(body):
    """Mask fenced and inline code, preserving Unicode positions and lines."""
    output = []; fence = ''
    for line in body.splitlines(keepends=True):
        marker = re.match(r'^\s{0,3}(`{3,}|~{3,})', line)
        hidden = bool(fence or marker)
        if marker:
            if not fence: fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence): fence = ''
        output.append(re.sub(r'[^\r\n]', ' ', line) if hidden else line)
    def spans(paragraph):
        runs=list(re.finditer(r'`+',paragraph));positions={}
        for i,run in enumerate(runs):positions.setdefault(len(run[0]),[]).append(i)
        masked=list(paragraph);i=0
        while i<len(runs):
            matches=positions[len(runs[i][0])];next_index=bisect_right(matches,i)
            if next_index<len(matches):
                last=matches[next_index];start,end=runs[i].start(),runs[last].end()
                masked[start:end]=[' ' if c not in '\r\n' else c for c in paragraph[start:end]]
                i=last+1
            else:i+=1
        return ''.join(masked)
    # Matching delimiter lengths may contain shorter runs. Code spans can
    # cross a line break, while a blank line ends the containing paragraph.
    return ''.join(spans(p) for p in re.split(r'(\n[ \t]*\n)',''.join(output)))


def _tags(body):
    tags = set(); unknown = False
    lines = body.splitlines()
    if lines and lines[0] == '---':
        end = next((i for i in range(1, min(len(lines), 128)) if lines[i] == '---'), None)
        if end is None: return set(), True, _visible_text(body)
        front = lines[1:end]
        declarations = [line.partition(':')[2].strip() for line in front if line.startswith('tags:')]
        if len(declarations) > 1: unknown = True
        for raw in declarations:
            try:
                values = json.loads(raw)
                _strings(values, 128, 'TAGS')
                tags.update(values)
            except (ValueError, TypeError): unknown = True
        body = '\n'.join(['']*(end+1)+lines[end+1:])
    visible = _visible_text(body)
    tag_text=re.sub(r'!?\[\[[^\]\n]+\]\]|!?\[[^\]\n]+\]\([^)\n]+\)|https?://\S+',
                    lambda m:' '*len(m[0]),visible)
    tags.update(re.findall(r'(?<![\w/])#([\w-]+(?:/[\w-]+)*)',tag_text))
    return tags, unknown, visible


def scan(entries, body, config):
    config = _config(config)
    local, key, root = ctx.scope(entries, body)
    started = time.monotonic(); deadline = started + SECONDS
    notes = {}; gaps = []; findings = []; seen = 0; used = 0
    def finding(kind, path, **extra):
        if len(findings) < MAX_FINDINGS:
            findings.append(dict(id='issue-'+str(len(findings)+1), kind=kind, path=path,
                                 review_state='PENDING', effect='PROPOSAL_ONLY', **extra))
        elif 'FINDING_LIMIT' not in gaps: gaps.append('FINDING_LIMIT')
    def remaining():
        return time.monotonic() < deadline
    for directory, children, files in os.walk(root, followlinks=False,onerror=lambda _:gaps.append('DIRECTORY_UNAVAILABLE')):
        seen += len(children) + len(files)
        children[:] = sorted(n for n in children if vault._visible(n) and not vault._is_reparse(Path(directory)/n))
        if seen > MAX_ENTRIES or not remaining():
            gaps.append('ENTRY_OR_TIME_LIMIT'); break
        for name in sorted(files):
            if not vault._visible(name) or Path(name).suffix.lower() != '.md': continue
            path = (Path(directory)/name).relative_to(root).as_posix()
            if len(notes) >= MAX_NOTES or not remaining():
                gaps.append('NOTE_OR_TIME_LIMIT'); break
            try:
                absolute = vault._resolve(local, key, path, stat.S_ISREG)
                if absolute.stat().st_size + used > MAX_BYTES:
                    gaps.append('BYTE_LIMIT'); continue
                document = ctx.read_stable(local, key, path)
                if 'text' not in document: raise ValueError('TEXT_UNAVAILABLE')
                used += len(document['text'].encode('utf-8'))
                tags, unknown, visible = _tags(document['text'])
                # The existing link parser is capped at128; inspect a sentinel
                # beyond that bound so a full-coverage claim cannot hide loss.
                links = ctx.links(visible, '.md')
                if len(links) >= 128: gaps.append('LINK_LIMIT:'+path)
                notes[path] = dict(path=path, revision=document['revision'], file_identity=document['file_identity'],
                                   tags=sorted(tags), document=document, links=links, visible=visible)
                if unknown: finding('TAG_SYNTAX_UNKNOWN', path, explanation='Only tags: JSON arrays are parsed in frontmatter.')
                if config['allowed_tags']:
                    for tag in sorted(tags-set(config['allowed_tags'])): finding('TAG_OUTSIDE_TAXONOMY', path, tag=tag)
            except (OSError, ValueError, UnicodeError):
                gaps.append('UNREADABLE:'+path)
        if 'NOTE_OR_TIME_LIMIT' in gaps: break
    # Resolve exclusively against the bounded, already read inventory. Never
    # walk an unselected vault again for every missing basename.
    def destination(current, item):
        target = item['path']
        if not target: choices = [current]
        else:
            if target.startswith('/') or ':' in target or '\\' in target: return None, 'OUTSIDE_SCOPE'
            names = [target] + ([target+'.md'] if item['wiki'] and not target.lower().endswith('.md') else [])
            choices = []
            for name in names:
                relative=posixpath.normpath(posixpath.join(posixpath.dirname(current),name));from_root=posixpath.normpath(name)
                candidates=(from_root,relative) if '/' in name and not name.startswith(('./','../')) else (relative,from_root)
                for candidate in candidates:
                    if candidate.startswith('../'): continue
                    try:actual=vault._resolve(local,key,candidate,stat.S_ISREG)
                    except (OSError,ValueError):continue
                    matches=[p for p in notes if p.casefold()==candidate.casefold()]
                    if matches:choices=matches;break
                    return None,'RESOLVED_ASSET' if actual.suffix.lower()!='.md' else 'UNRESOLVED'
                if choices:break
            if not choices and item['wiki'] and '/' not in target:
                choices = [p for p in notes if Path(p).name.casefold() in {n.casefold() for n in names}]
                if len(choices)==1 and gaps:return None,'UNRESOLVED'
        choices = sorted(set(choices))
        if len(choices) > 1: return None, 'AMBIGUOUS'
        if not choices:
            if target:
                # Non-note assets are not scanned for tags/overlap, but their
                # actual existence still prevents a false broken-link claim.
                try:
                    candidate = posixpath.normpath(posixpath.join(posixpath.dirname(current),target))
                    asset = vault._resolve(local,key,candidate,stat.S_ISREG)
                    if asset.suffix.lower() != '.md': return None, 'RESOLVED_ASSET'
                except (OSError,ValueError): pass
            return None, 'UNRESOLVED' if gaps else 'MISSING'
        path = choices[0]
        if item['fragment']:
            fragment = item['fragment']
            try: ctx.select(notes[path]['document'],dict(kind='BLOCK' if fragment.startswith('^') else 'HEADING', target=fragment.lstrip('^') if fragment.startswith('^') else fragment))
            except ValueError: return path, 'ANCHOR_UNRESOLVED'
        return path, 'RESOLVED'
    planned = {(r['from'], r['target']) for r in config['planned_links']}
    covered = set(); seen_planned = set(); exact = {}; paragraphs = {}
    for path, note in notes.items():
        if not remaining(): gaps.append('ANALYSIS_TIME_LIMIT'); break
        for link in note['links']:
            target = link['path'] + ('#'+link['fragment'] if link['fragment'] else '')
            dest, state = destination(path, link)
            if (path,target) in planned: seen_planned.add((path,target))
            if state == 'RESOLVED':
                if path in config['mocs'] and dest != path: covered.add(dest)
            elif state != 'RESOLVED_ASSET':
                is_planned = (path, target) in planned
                if is_planned: seen_planned.add((path, target))
                finding('PLANNED_FORWARD_LINK' if is_planned else 'LINK_'+state, path, target=target, destination=dest)
        prior = exact.setdefault(note['revision'], path)
        if prior != path: finding('MERGE_CANDIDATE_EXACT', path, other=prior, basis='EXACT_ORIGINAL_BYTES')
        # Literal shared prose is an overlap signal, never semantic equivalence.
        for paragraph in re.split(r'\n\s*\n',note['visible']):
            quote = paragraph.strip()
            if not 80 <= len(quote) <= 2000: continue
            digest = ctx.digest(quote.encode('utf-8')); prior = paragraphs.setdefault(digest,path)
            if prior != path and notes[prior]['revision'] != note['revision']:
                finding('MERGE_CANDIDATE_OVERLAP', path, other=prior, quote=quote[:512],paragraph_chars=len(quote),
                        paragraph_sha256=digest,basis='EXACT_SHARED_PARAGRAPH_NOT_SAME_MEANING')
    for moc in config['mocs']:
        if moc not in notes: finding('MOC_UNAVAILABLE', moc)
    if config['mocs']:
        for path in sorted(set(notes)-set(config['mocs'])-covered):
            finding('MOC_COVERAGE_UNKNOWN' if gaps else 'MOC_NOT_LINKED', path, proposed_mocs=config['mocs'])
    for path, target in sorted(planned-seen_planned):
        # Planned links not yet written also belong in the explicit review queue.
        finding('PLANNED_LINK_NOT_OBSERVED', path, target=target)
    sources = [{k:note[k] for k in ('path','revision','file_identity','tags')} for note in notes.values()]
    return ctx.result('VAULT_LINT_REPORT', id='vault-lint-'+uuid.uuid4().hex, context_id=body['id'],
        root_identity=body['root']['identity'], config=config, created=ctx.desk._now(), findings=findings, sources=sources,
        coverage='PARTIAL' if gaps else 'COMPLETE_WITHIN_SELECTED_FOLDER', gaps=sorted(set(gaps)),
        observed_notes=len(notes), observed_bytes=used, directory_entries_seen=seen,
        seconds=time.monotonic()-started, source_writes=0, review_decisions=[],source_state='OBSERVED_AT_SCAN',
        interpretation='STATIC_SYNTAX_AND_LITERAL_OVERLAP_NOT_FACT_TRUTH_OR_AUTOMATIC_MERGE',
        checks=dict(taxonomy='CONFIGURED' if config['allowed_tags'] else 'NOT_CONFIGURED',moc='CONFIGURED' if config['mocs'] else 'NOT_CONFIGURED'),
        limits=dict(notes=MAX_NOTES,entries=MAX_ENTRIES,bytes=MAX_BYTES,seconds=SECONDS,findings=MAX_FINDINGS))


def _tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS vault_lint_reports(id TEXT PRIMARY KEY,context_id TEXT NOT NULL,body TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS vault_lint_decisions(id TEXT PRIMARY KEY,report_id TEXT NOT NULL,issue_id TEXT NOT NULL,body TEXT NOT NULL)')


def command(entries, operation, payload):
    try:return _command(entries,operation,payload)
    except sqlite3.Error:
        return ctx.result('ERROR',reason='VAULT_LINT_STORAGE_UNCERTAIN',source_writes=0,
                          recovery='REOPEN_SAVED_HISTORY_BEFORE_RETRY_NO_AUTOMATIC_REPLAY')


def _command(entries, operation, payload):
    with ctx.database() as db:
        record = ctx.load(db, payload.get('context_id')); body = record['body']
        if operation == 'lint':
            if payload.get('expected_head') != record['id']: raise ValueError('VAULT_CONTEXT_HEAD_CHANGED')
            report = scan(entries, body, payload.get('config'))
            report['context_revision']=record['id']
            raw = json.dumps(report,ensure_ascii=False,separators=(',',':'))
            if len(raw.encode('utf-8')) > 256*1024: raise ValueError('VAULT_LINT_REPORT_LIMIT')
            _tables(db)
            db.execute('BEGIN IMMEDIATE')
            if ctx.load(db,body['id'])['id']!=record['id']:raise ValueError('VAULT_CONTEXT_HEAD_CHANGED')
            ctx.scope(entries,body)
            if db.execute('SELECT count(*) FROM vault_lint_reports').fetchone()[0] >= 64: raise ValueError('VAULT_LINT_HISTORY_LIMIT')
            db.execute('INSERT INTO vault_lint_reports VALUES(?,?,?)',(report['id'],body['id'],raw))
            return report
        _tables(db)
        if operation == 'lint-history' and not payload.get('report_id'):
            rows = db.execute('SELECT id,body FROM vault_lint_reports WHERE context_id=? ORDER BY rowid DESC LIMIT 64',(body['id'],))
            return ctx.result('VAULT_LINT_HISTORY',reports=[dict(id=r['id'],created=json.loads(r['body'])['created']) for r in rows])
        row = db.execute('SELECT body FROM vault_lint_reports WHERE id=? AND context_id=?',(payload.get('report_id'),body['id'])).fetchone()
        if not row: raise ValueError('VAULT_LINT_REPORT_NOT_FOUND')
        report = json.loads(row['body'])
        if report['root_identity']!=body['root']['identity']:raise ValueError('VAULT_LINT_SCOPE_CHANGED')
        if operation == 'lint-open':
            source=next((s for s in report['sources'] if s['path']==payload.get('path')),None)
            if not source: raise ValueError('VAULT_LINT_SOURCE_NOT_OBSERVED')
            # Reuse the vault's existing bounded identity-preserving move
            # lookup. A reused pathname is never permission to substitute a
            # different original; check identity again after the stable read.
            local,key,path=ctx.locate(entries,body,source)
            document=ctx.read_stable(local,key,path)
            if document['file_identity']!=source['file_identity']:raise ValueError('VAULT_LINT_SOURCE_IDENTITY_CHANGED')
            state='CURRENT' if document.get('revision')==source['revision'] else 'CHANGED'
            return ctx.result('VAULT_LINT_SOURCE',document=document,source_state=state,observed_revision=source['revision'],
                moved=path!=source['path'],branch=body['root']['branch'],path=posixpath.join(body['root']['folder'],path))
        if operation == 'lint-review':
            if payload.get('state') not in {'ACCEPTED_PROPOSAL','REJECTED','PENDING'}: raise ValueError('VAULT_LINT_REVIEW_INVALID')
            if not any(f['id'] == payload.get('issue_id') for f in report['findings']): raise ValueError('VAULT_LINT_ISSUE_NOT_FOUND')
            note = ctx.text(payload.get('note',''),1000,'VAULT_LINT_REVIEW_INVALID',True)
            if db.execute('SELECT count(*) FROM vault_lint_decisions').fetchone()[0] >= 4096: raise ValueError('VAULT_LINT_DECISION_LIMIT')
            decision = dict(issue_id=payload['issue_id'],state=payload['state'],note=note,created=ctx.desk._now(),source_writes=0)
            db.execute('INSERT INTO vault_lint_decisions VALUES(?,?,?,?)',('lint-decision-'+uuid.uuid4().hex,report['id'],payload['issue_id'],json.dumps(decision,ensure_ascii=False)))
        elif operation != 'lint-history': raise ValueError('VAULT_OPERATION_UNKNOWN')
        report['review_decisions'] = [json.loads(r[0]) for r in db.execute('SELECT body FROM vault_lint_decisions WHERE report_id=? ORDER BY rowid',(report['id'],))]
    # Current originals are checked separately; the historical proposal stays
    # intact even after a source disappears or changes.
    states = []; deadline = time.monotonic()+SECONDS; used=0;root_current=True
    try:
        local,key,root = ctx.scope(entries,body)
        for source in report['sources']:
            try:
                if time.monotonic()>deadline or used>MAX_BYTES: raise ValueError('RECHECK_LIMIT')
                current = ctx.read_stable(local,key,source['path'])
                used+=len(current.get('text','').encode('utf-8'))
                state = 'CURRENT' if (current.get('revision'),current['file_identity']) == (source['revision'],source['file_identity']) else 'CHANGED'
            except (OSError,ValueError): state = 'UNKNOWN'
            states.append(dict(path=source['path'],state=state))
    except (OSError,ValueError):
        root_current=False;states = [dict(path=s['path'],state='UNKNOWN') for s in report['sources']]
    report['source_states'] = states
    report['root_state']='CURRENT' if root_current else 'UNKNOWN'
    report['source_state'] = 'CURRENT' if root_current and all(s['state']=='CURRENT' for s in states) else 'NEEDS_REVIEW'
    return report
