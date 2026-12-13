"""Export a finite public FLOW event span without changing execution state."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import time

_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_CODE = re.compile(r'^[A-Z][A-Z0-9_]{0,79}$')
_EVENT_FIELDS = {'cursor', 'run_id', 'job_id', 'attempt', 'kind', 'state',
                 'reason', 'created', 'blocked_by'}


class _ExportFailure(ValueError):
    pass


def _error(reason, *, published=False):
    return dict(schema='gg.flow-log-export.v1', status='ERROR', export_status='FAILED',
                reason=reason, published=published, execution_mutated=False)


def _event(value, run_id, job_id, previous, through):
    if (not isinstance(value, dict) or set(value) - {'attempt_outcome', 'attempt_usage', 'model_launch', 'control_receipt','native_tool'} != _EVENT_FIELDS
            or value['run_id'] != run_id
            or type(value['cursor']) is not int or not previous < value['cursor'] <= through
            or type(value['attempt']) is not int or value['attempt'] < 0
            or type(value['created']) not in (int, float) or not math.isfinite(value['created'])
            or not isinstance(value['kind'], str) or not _CODE.fullmatch(value['kind'])
            or not isinstance(value['state'], str) or not _CODE.fullmatch(value['state'])
            or not isinstance(value['reason'], str)
            or (value['reason'] and not _CODE.fullmatch(value['reason']))):
        raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
    for field in ('job_id', 'blocked_by'):
        if not isinstance(value[field], str) or (value[field] and not _ID.fullmatch(value[field])):
            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
    if job_id and value['job_id'] != job_id:
        raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
    if 'native_tool' in value:
        from backend.flow_outcomes import validate_tool
        try:
            if value['kind']!='NATIVE_TOOL_OBSERVED' or not value['job_id'] or value['attempt']<1:raise ValueError('FLOW_TOOL_OBSERVATION_INVALID')
            value=dict(value,native_tool=validate_tool(value['native_tool']))
        except (ValueError,TypeError,KeyError):raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID') from None
    if 'control_receipt' in value:
        from backend.flow_store import FlowStore
        try:
            checked=FlowStore._control_body(FlowStore._json(value['control_receipt']))
            if (value['kind']!='CONTROL_OBSERVED' or checked['run_id']!=run_id
                    or checked['event_cursor']!=value['cursor'] or checked['observed']['state']!=value['state']):
                raise ValueError('FLOW_CONTROL_RECEIPT_INVALID')
            value=dict(value,control_receipt=checked)
        except (ValueError,TypeError,KeyError):
            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID') from None
    if 'model_launch' in value:
        from backend.flow_conditions import validated_launch
        try:
            launch=validated_launch(value['model_launch'])
            if value['kind']!='MODEL_PROCESS_STARTED' or any(launch[k]!=value[k] for k in ('run_id','job_id','attempt')):
                raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
        except (ValueError,TypeError,KeyError):
            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID') from None
    if 'attempt_usage' in value:
        from backend.flow_store import FlowStore
        try:
            if value['kind'] != 'ATTEMPT_USAGE_RECORDED' or not value['job_id'] or value['attempt'] < 1:
                raise ValueError('FLOW_USAGE_INVALID')
            body = FlowStore._json(value['attempt_usage'])
            value = dict(value, attempt_usage=FlowStore._usage_body(body))
        except (AttributeError, ValueError, TypeError, KeyError):
            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID') from None
    if 'attempt_outcome' in value:
        from backend.flow_store import FlowStore
        try:
            body = FlowStore._json(value['attempt_outcome'])
            checked = FlowStore._outcome_event({'attempt_outcome_body': body})
            value = dict(value, attempt_outcome=checked['attempt_outcome'])
        except (AttributeError, ValueError, TypeError, KeyError):
            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID') from None
    return value


def export_history(run_id, destination, fetch_page, *, job_id='', after=0,
                   timeout_s=15, max_bytes=16*1024*1024, clock=time.monotonic):
    """fetch_page(payload, remaining_seconds) uses the existing exact-run events API.

    JSONL contains only public events and explicit captured-span metadata. A
    file write/read error has its own outcome; this function never controls a run.
    """
    if (not isinstance(run_id, str) or not _ID.fullmatch(run_id)
            or not isinstance(job_id, str) or (job_id and not _ID.fullmatch(job_id))
            or type(after) is not int or after < 0
            or type(max_bytes) is not int or max_bytes < 1
            or type(timeout_s) not in (int, float)
            or not math.isfinite(timeout_s) or timeout_s <= 0 or not callable(fetch_page)):
        return _error('FLOW_LOG_EXPORT_ARGUMENTS_INVALID')

    # Reuse the application's existing verified-parent and atomic no-replace
    # publication rules, rather than implementing another platform file mover.
    from backend.package_transfer import _destination, _publish_new
    from backend.platform_files import secure_open, sync_directory
    from backend import workbench_registry as registry
    import os

    try:
        target, parent_identity = _destination(str(destination))
    except (OSError, ValueError, TypeError):
        return _error('FLOW_LOG_EXPORT_DESTINATION_INVALID')

    deadline = clock() + timeout_s
    count = written = 0
    cursor = after
    through = None
    complete_history = None
    digest = hashlib.sha256()
    published = False
    publication_attempted = False
    publication_uncertain = False
    pending = None

    def remaining():
        left = deadline - clock()
        if left <= 0:
            raise _ExportFailure('FLOW_LOG_EXPORT_TIMEOUT')
        return left

    def write(stream, record):
        nonlocal written
        remaining()
        raw = (json.dumps(record, ensure_ascii=False, separators=(',', ':'),
                          allow_nan=False) + '\n').encode('utf-8')
        if written + len(raw) > max_bytes:
            raise _ExportFailure('FLOW_LOG_EXPORT_LIMIT')
        stream.write(raw)
        digest.update(raw)
        written += len(raw)

    try:
        with tempfile.TemporaryDirectory(prefix='.gg-flow-log-', dir=target.parent) as scratch:
            pending = Path(scratch)/'history.jsonl'
            fd = secure_open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                while True:
                    payload = dict(run_id=run_id, after=cursor, limit=200)
                    if job_id:
                        payload['job_id'] = job_id
                    if through is not None:
                        payload['through'] = through
                    try:
                        page = fetch_page(payload, remaining())
                    except Exception:
                        raise _ExportFailure('FLOW_LOG_EXPORT_READ_FAILED') from None
                    remaining()
                    if isinstance(page, dict) and page.get('status') == 'ERROR':
                        raise _ExportFailure('FLOW_LOG_EXPORT_READ_FAILED')
                    if (not isinstance(page, dict) or page.get('schema') != 'gg.flow-events.v1'
                            or not isinstance(page.get('events'), list) or len(page['events']) > 200
                            or type(page.get('through_cursor')) is not int or page['through_cursor'] < 0
                            or type(page.get('truncated')) is not bool
                            or type(page.get('history_complete_from_start')) is not bool):
                        raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
                    if through is None:
                        through = page['through_cursor']
                        complete_history = page['history_complete_from_start']
                        write(stream, dict(schema='gg.flow-log.v1', record='begin', run_id=run_id,
                            job_id=job_id, from_after=after, through_cursor=through,
                            history_complete_from_start=complete_history,
                            new_execution=False, source='FLOW_STORED_EVENTS'))
                    if (page['through_cursor'] != through
                            or page['history_complete_from_start'] != complete_history):
                        raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_CHANGED')
                    for value in page['events']:
                        value = _event(value, run_id, job_id, cursor, through)
                        write(stream, dict(record='event', **value))
                        count += 1
                        cursor = value['cursor']
                    next_cursor = page.get('next_cursor')
                    if not page['truncated']:
                        if next_cursor is not None or (through > after and cursor != through):
                            raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
                        break
                    if (not page['events'] or type(next_cursor) is not int
                            or next_cursor != cursor or cursor >= through):
                        raise _ExportFailure('FLOW_LOG_EXPORT_EVIDENCE_INVALID')
                write(stream, dict(record='end', events=count,
                    last_cursor=cursor if count else None, through_cursor=through, complete=True))
                stream.flush()
                os.fsync(stream.fileno())
            remaining()
            _, info = registry._package_regular_path(target.parent, directory=True)
            if (info.st_dev, info.st_ino) != parent_identity:
                raise _ExportFailure('FLOW_LOG_EXPORT_DESTINATION_CHANGED')
            publication_attempted = True
            try:
                _publish_new(pending, target)
            except Exception:
                publication_uncertain = not pending.exists()
                raise
            published = True
        durability = 'FILE_SYNCED'
        try:
            sync_directory(target.parent)
        except OSError:
            durability = 'DIRECTORY_SYNC_UNCONFIRMED'
        return dict(schema='gg.flow-log-export.v1', status='EXPORTED', export_status='EXPORTED',
            destination=str(target), bytes=written, source_sha256=digest.hexdigest(),
            events=count, from_after=after, through_cursor=through,
            history_complete_from_start=complete_history, published=True,
            durability=durability, execution_mutated=False)
    except _ExportFailure as error:
        return _error(str(error), published=published)
    except (OSError, ValueError, TypeError):
        # A mover can fail after publication: never delete or blindly replay a
        # possibly published target. Ordinary pre-publication failures clean only scratch.
        uncertain = publication_attempted and not published and publication_uncertain
        return _error('FLOW_LOG_EXPORT_PUBLISHED_UNCONFIRMED' if published or uncertain else 'FLOW_LOG_EXPORT_WRITE_FAILED',
                      published='UNKNOWN' if uncertain else published)
