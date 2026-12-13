"""One bounded background lane for Research Workbench database/file reads."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import json
import re
import threading
import uuid

from backend import research_workbench

_LOCK = threading.Lock()
_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='gg-research-desk')
_RESULTS = OrderedDict()
_PENDING = set()
MAX_PENDING = 8


def submit(operation, payload):
    if len(json.dumps(payload, ensure_ascii=True)) > 1024 * 1024:
        return {'status': 'ERROR', 'reason': 'REQUEST_SIZE_LIMIT'}
    # The UI cannot claim work, submit arbitrary receipts, or execute tests.
    if operation not in {'snapshot', 'create_batch', 'control_batch', 'retry_source', 'source_parts',
                         'prose_analyze', 'prose_review',
                         'experiment_create', 'experiment_append', 'experiment_assess', 'experiment_draft', 'experiment_open_experiment',
                         'experiment_list_experiments', 'experiment_source', 'experiment_report', 'experiment_export',
                         'link_batch', 'task_coverage', 'observation', 'source_event', 'source_cards', 'source_card', 'capture_source', 'repository_identity',
                         'record_claim_event', 'replay_claim_event', 'claim_history', 'create_claim', 'cite_claim', 'claims', 'evidence_review', 'source_lineage', 'delivery_summary', 'evaluate_files', 'review_repository_reading',
                         'summarize_source', 'source_report', 'import_source_report'}:
        return {'status': 'ERROR', 'reason': 'UI_OPERATION_NOT_AVAILABLE'}
    return _queue(operation,payload)


def _submit_browser_repository_navigation(payload):
    """Private native-view save; public data submit has no such operation."""
    if len(json.dumps(payload,ensure_ascii=True))>128*1024:
        return {'status':'ERROR','reason':'REQUEST_SIZE_LIMIT'}
    return _queue('__native_repository_navigation',payload)


def _submit_browser_repository_reading(payload):
    if len(json.dumps(payload,ensure_ascii=False).encode('utf-8'))>512*1024:
        return {'status':'ERROR','reason':'REQUEST_SIZE_LIMIT'}
    return _queue('__native_repository_reading',payload)


def _queue(operation,payload):
    with _LOCK:
        if len(_PENDING) >= MAX_PENDING:
            return {'status': 'BUSY'}
        ticket = uuid.uuid4().hex
        _PENDING.add(ticket)
    try:
        _POOL.submit(_execute, ticket, operation, payload)
    except RuntimeError:
        with _LOCK:
            _PENDING.discard(ticket)
        return {'status': 'ERROR', 'reason': 'SERVICE_STOPPED'}
    return {'status': 'QUEUED', 'ticket': ticket}


def _execute(ticket, operation, payload):
    try:
        if operation=='__native_repository_navigation':result=research_workbench._record_browser_repository_navigation(payload)
        elif operation=='__native_repository_reading':result=research_workbench._record_browser_repository_reading(payload)
        else:result=research_workbench.command(operation,payload)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch('[A-Z][A-Z0-9_]{1,100}', str(exc)) else type(exc).__name__
        result = {'status': 'ERROR', 'reason': reason}
    with _LOCK:
        _PENDING.discard(ticket)
        _RESULTS[ticket] = result
        while len(_RESULTS) > 32:
            _RESULTS.popitem(last=False)


def result(ticket):
    with _LOCK:
        if ticket in _PENDING:
            return {'status': 'RUNNING', 'ticket': ticket}
        if ticket not in _RESULTS:
            return {'status': 'ERROR', 'reason': 'REQUEST_EXPIRED'}
        return {'status': 'COMPLETE', 'result': _RESULTS[ticket]}
