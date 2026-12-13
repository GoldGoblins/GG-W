"""Staged read-scope predicate; not a grant or a production-wired endpoint.

Only trusted native selection code may call capture_from_native_selection.
No JSON command can supply NativeReadFrame or invoke capture. Persisted scope
remains provenance data. Production wiring must provide an actual native
current-task/view callback and reuse the existing public read projection.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


@dataclass(frozen=True, slots=True)
class NativeReadFrame:
    session_id: str
    request_id: str
    context_reference: str
    workspace_object_id: str

    def valid(self):
        return (all(isinstance(value,str) and value.strip() and len(value)<=256
                    and not any(ord(char)<32 for char in value)
                    for value in (self.session_id,self.request_id,self.workspace_object_id))
                and self.context_reference in ('@current','@workspace'))


@dataclass(frozen=True, slots=True)
class _Selection:
    frame: NativeReadFrame
    client_id: str
    run_id: str
    source_scope: str
    target_revision: str
    plan_revision: str


class ReadRecovery:
    """One native selected historical read scope, independent of execution."""
    def __init__(self, store, native_frame):
        self._store=store
        self._native_frame=native_frame
        self._selection=None

    def clear(self):
        self._selection=None

    def _frame(self):
        try:
            frame=self._native_frame() if callable(self._native_frame) else None
        except Exception:
            frame=None
        if not isinstance(frame,NativeReadFrame) or not frame.valid():
            raise ValueError('FLOW_READ_NATIVE_CONTEXT_UNAVAILABLE')
        return frame

    def _identity(self,run_id):
        run=self._store.run(run_id)
        actual_plan=self._store.plan_digest(run_id)
        # This is content equality, not proof that any approval is active.
        # It checks the actual current plan, not merely its saved hash label.
        source_scope=_digest(run['scope'])
        target=dict(request=run['request'],config=run['config'],plan_digest=actual_plan)
        checkpoint=(run.get('fork') or {}).get('checkpoint')
        if checkpoint:target['fork_checkpoint']=checkpoint
        from backend.flow_tui import _digest as operation_digest
        target_revision=operation_digest(target)
        return source_scope,target_revision,actual_plan

    def capture_from_native_selection(self,run_id,client_id):
        """Private native-event seam only; never expose it as an operator action."""
        self.clear()
        if not isinstance(run_id,str) or not run_id or not isinstance(client_id,str) or not client_id:
            raise ValueError('FLOW_READ_SELECTION_INVALID')
        frame=self._frame()
        identity=self._identity(run_id)
        if self._frame()!=frame:
            raise ValueError('FLOW_READ_NATIVE_CONTEXT_CHANGED')
        self._selection=_Selection(frame,client_id,run_id,*identity)

    def _check(self,run_id,client_id):
        selected=self._selection
        if selected is None:
            raise ValueError('FLOW_READ_SELECTION_REQUIRED')
        if client_id!=selected.client_id or run_id!=selected.run_id:
            raise ValueError('FLOW_READ_RUN_NOT_SELECTED')
        if self._frame()!=selected.frame:
            self.clear()
            raise ValueError('FLOW_READ_NATIVE_CONTEXT_CHANGED')
        if self._identity(run_id)!=(selected.source_scope,selected.target_revision,selected.plan_revision):
            self.clear()
            raise ValueError('FLOW_READ_SOURCE_CHANGED')
        return selected

    def read(self,view,payload,*,client_id,public_reader):
        """Guard one bounded read; controls and caller context are not accepted.

        public_reader is a private production callback, never a wire argument.
        It must use existing pure store/public projections, not service.status,
        runtime.status, approval checks, board publishing or a runtime action.
        """
        if view not in ('snapshot','jobs','detail','dependencies','events') or not isinstance(payload,dict):
            raise ValueError('FLOW_READ_VIEW_INVALID')
        allowed={'run_id','after','limit'}
        if view in ('detail','dependencies','events'):allowed.add('job_id')
        if view=='dependencies':allowed.add('blocking')
        if view=='events':allowed.add('through')
        if 'through' in payload and (type(payload['through']) is not int or not 0<=payload['through']<2**63):
            raise ValueError('FLOW_READ_PAGE_INVALID')
        if set(payload)-allowed:
            raise ValueError('FLOW_READ_FIELDS_INVALID')
        run_id=payload.get('run_id')
        if not isinstance(run_id,str) or not run_id:
            raise ValueError('FLOW_READ_RUN_REQUIRED')
        if ('after' in payload and (type(payload['after']) is not int or not 0<=payload['after']<2**63)
                or 'limit' in payload and (type(payload['limit']) is not int or not 1<=payload['limit']<=200)
                or 'blocking' in payload and type(payload['blocking']) is not bool):
            raise ValueError('FLOW_READ_PAGE_INVALID')
        job_id=payload.get('job_id','')
        if view in ('detail','dependencies') and (not isinstance(job_id,str) or not job_id):
            raise ValueError('FLOW_READ_JOB_REQUIRED')
        if not isinstance(job_id,str):raise ValueError('FLOW_READ_JOB_REQUIRED')
        selected=self._check(run_id,client_id)
        if job_id:
            job=self._store.job(job_id)
            if not job or job['run_id']!=run_id:raise ValueError('FLOW_READ_JOB_UNKNOWN')
        if not callable(public_reader):raise ValueError('FLOW_READ_PROJECTION_UNAVAILABLE')
        value=public_reader(view,dict(payload))
        # Do not publish a late read after native selection/task/source drift.
        if self._check(run_id,client_id) is not selected:
            raise ValueError('FLOW_READ_SELECTION_CHANGED')
        return dict(schema='gg.flow-read-recovery.v1',read_only=True,
                    execution_authority='NONE',control_recovered=False,
                    source_approval='NOT_REVALIDATED',view=view,data=value)

PUBLIC_READ_ERRORS=frozenset(('FLOW_READ_NATIVE_CONTEXT_UNAVAILABLE', 'FLOW_READ_SELECTION_INVALID', 'FLOW_READ_NATIVE_CONTEXT_CHANGED', 'FLOW_READ_SELECTION_REQUIRED', 'FLOW_READ_RUN_NOT_SELECTED', 'FLOW_READ_SOURCE_CHANGED', 'FLOW_READ_VIEW_INVALID', 'FLOW_READ_FIELDS_INVALID', 'FLOW_READ_RUN_REQUIRED', 'FLOW_READ_PAGE_INVALID', 'FLOW_READ_JOB_REQUIRED', 'FLOW_READ_JOB_UNKNOWN', 'FLOW_READ_PROJECTION_UNAVAILABLE', 'FLOW_READ_SELECTION_CHANGED', 'FLOW_READ_VIEW_UNAVAILABLE', 'FLOW_JOB_UNKNOWN'))
