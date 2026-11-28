"""Bounded approval-capture diagnostics, with no exception text or authority."""
from __future__ import annotations
from copy import deepcopy
import re

STAGES = frozenset(('capture.request', 'capture.context', 'capture.build',
    'capture.manifest', 'capture.preflight', 'capture.ledger', 'capture.store',
    'capture.notice', 'capture.supersede', 'capture.activate',
    'capture.invalidate_store', 'capture.invalidate_ledger',
    'payment.parse', 'payment.preview', 'payment.reserve', 'payment.approval',
    'payment.resolve', 'payment.unknown'))


def _name(value, maximum, fallback, pattern):
    return value if type(value) is str and len(value) <= maximum and re.fullmatch(pattern, value) else fallback


def capture_diagnostic(error, stage):
    """Copy only a fixed stage, exception class and bounded source locations."""
    if isinstance(error, CaptureFailure):
        return deepcopy(error.capture_diagnostic)
    locations = []
    tb = error.__traceback__
    for _ in range(64):
        if tb is None:
            break
        code = tb.tb_frame.f_code
        filename = code.co_filename.replace('\\', '/').rsplit('/', 1)[-1]
        locations.append(dict(
            file=_name(filename, 100, 'unknown.py', r'[A-Za-z0-9_.-]+\.py'),
            function=_name(code.co_name, 80, 'unknown', r'[A-Za-z0-9_<>.]+'),
            line=tb.tb_lineno if type(tb.tb_lineno) is int and 0 < tb.tb_lineno < 1000000 else 0))
        tb = tb.tb_next
    return dict(stage=stage if stage in STAGES else 'payment.unknown',
        error_type=_name(type(error).__name__, 80, 'Exception', r'[A-Za-z0-9_]+'),
        locations=locations[-6:])


class CaptureFailure(RuntimeError):
    def __init__(self, error, stage, invalidation_errors=()):
        unresolved = bool(invalidation_errors)
        super().__init__('CHAT_APPROVAL_CAPTURE_INVALIDATION_FAILED' if unresolved else 'CHAT_APPROVAL_CAPTURE_FAILED')
        self.capture_invalidation_failed = unresolved
        self.capture_diagnostic = capture_diagnostic(error, stage)
        self.capture_diagnostic['invalidation_failed'] = unresolved
        self.capture_diagnostic['invalidation_errors'] = [capture_diagnostic(value, where)
            for where, value in list(invalidation_errors)[:4]]
