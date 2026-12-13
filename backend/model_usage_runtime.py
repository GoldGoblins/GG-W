"""One background reader for local Codex usage; no provider calls or CLI start."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from PySide6.QtCore import QObject, Signal, Slot

def usage_observation(value, previous=None, *, source, attempted_at):
    """Fixed presentation vocabulary; observations confer no authority."""
    from copy import deepcopy
    import math
    value=deepcopy(value) if isinstance(value,dict) else {}
    state=value.get('source_state')
    if state not in {'READY','EMPTY','UNAVAILABLE','PENDING'}:
        state='READY' if any(value.get(k) is not None for k in
            ('context_used','context_window','session_total','turn_tokens','limit_percent','weekly_percent')) else 'EMPTY'
    old=(previous or {}).get('observation',{})
    if state=='UNAVAILABLE':
        result=deepcopy(previous) if previous else {}
        success=old.get('last_success_at')
    elif state=='PENDING':
        result={};success=None
    else:
        result=value;success=attempted_at
    def stamp(v):
        return v if type(v) in (int,float) and math.isfinite(v) and 0<v<=attempted_at+5 else None
    changed=stamp(result.get('source_changed_at'))
    windows=result.get('rate_limit_windows')
    windows=windows if isinstance(windows,list) and len(windows)<=2 else []
    weekly=next((x for x in windows if x.get('pool')=='CODEX' and x.get('window_minutes')==10080),None)
    chosen=weekly or (windows[0] if windows else {})
    quota_at=stamp(chosen.get('observed_at',result.get('quota_observed_at')))
    result['observation']={
        'schema':'gg.model-observation.v1','source':source,'state':state,
        'last_attempt_at':attempted_at,'last_success_at':success,
        'source_changed_at':changed,'quota_observed_at':quota_at,
        'retained':state=='UNAVAILABLE' and success is not None,
        'error':value.get('source_error') if value.get('source_error') in
            {'SOURCE_MISSING','SOURCE_UNAVAILABLE','SOURCE_READ_FAILED','SOURCE_INVALID'} else ('SOURCE_UNAVAILABLE' if state=='UNAVAILABLE' else None),
        'quota':{'used_percent':chosen.get('used_percent',result.get('limit_percent',result.get('weekly_percent'))),
                 'remaining_percent':chosen.get('remaining_percent'),'window_minutes':chosen.get('window_minutes'),
                 'pool':chosen.get('pool','UNKNOWN'),'reset_at':chosen.get('resets_at',result.get('limit_reset_at')),'expires_at':None},
        'access':{'state':'UNKNOWN','checked_at':None,'source':'NOT_CHECKED'},
        'model':{'id':None,'source':'NOT_OBSERVED'},'action_authority':'NONE'}
    return result


def read_usage(session_id, sessions_root):
    from backend import codex_wallet
    root = Path(sessions_root)
    path = codex_wallet.session_path(session_id, sessions_root=root) if session_id else None
    # A temporarily missing active file must not adopt an unrelated rollout.
    value=codex_wallet.snapshot(session=path, sessions_root=root, allow_latest=not bool(session_id),expected_session_id=session_id or None)
    if session_id and path is None:
        value={**value,'source_state':'UNAVAILABLE','source_error':'SOURCE_MISSING'}
    return value


class ModelUsageRuntime(QObject):
    updated = Signal(str)
    _prepared = Signal(int, str)

    def __init__(self, parent=None, *, source=read_usage):
        super().__init__(parent)
        self._source = source
        self._condition = threading.Condition()
        self._closed = False
        self._selection = None
        self._generation = 0
        self._pending = None
        self._worker = None
        self._published = None
        self._last_success = None
        self._prepared.connect(self._deliver)

    def refresh(self, session_id, sessions_root):
        selection = (str(session_id or ''), str(sessions_root))
        with self._condition:
            if self._closed:
                return
            if selection != self._selection:
                self._selection = selection
                self._generation += 1
                self._published = None
                self._last_success = None
            self._pending = (self._generation, selection)
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, name='gg-model-usage', daemon=True)
                self._worker.start()
            self._condition.notify_all()

    def _run(self):
        while True:
            with self._condition:
                while self._pending is None and not self._closed:
                    self._condition.wait()
                if self._closed:
                    return
                generation, selection = self._pending
                self._pending = None
            attempted_at=time.time()
            try:
                value = self._source(*selection)
                if not isinstance(value,dict):
                    raise ValueError('SOURCE_INVALID')
                json.dumps(value,allow_nan=False)
            except Exception:
                value={'source_state':'UNAVAILABLE','source_error':'SOURCE_READ_FAILED'}
            with self._condition:
                if self._closed:
                    return
                if generation != self._generation:
                    continue
                value=usage_observation(value,self._last_success,source='CODEX_LOCAL_ROLLOUT',attempted_at=attempted_at)
                if value['observation']['state']!='UNAVAILABLE':
                    self._last_success=value
                raw=json.dumps(value,separators=(',', ':'),allow_nan=False)
                self._published=raw
            self._prepared.emit(generation, raw)

    @Slot(int, str)
    def _deliver(self, generation, raw):
        with self._condition:
            if self._closed or generation != self._generation:
                return
        self.updated.emit(raw)

    def close(self):
        with self._condition:
            self._closed = True
            self._pending = None
            self._condition.notify_all()
            worker = self._worker
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=2)
