"""Durable FLOW coordinator shared by both desktop surfaces."""
from __future__ import annotations
import hashlib
import json
import math
import os
import threading
import time
from pathlib import Path
from backend.application_paths import STATE_ROOT, WORKSPACE_ROOT
from backend.flow_store import FlowStore

SCHEMA = 'gg.flow-tui.v2'
ENGINE = 'FLOW_TUI'
ACTION_AUTHORITY = 'TASK_SCOPED'
EXECUTION_MODEL = 'DURABLE_ADAPTIVE_DAG'
MAX_REQUEST_CHARS = 64000
ROLES = ('planner', 'worker', 'reviewer', 'integrator')
FLOW_BUDGET_PREFIX = 'GG FLOW delegation v1 '


def budget_from_request(request):
    """Budget data lives in approved scope; the locked mandate schema is unchanged."""
    core = (request.get('approval_scope') or {}).get('ready_core') or {}
    scope = core.get('scope', [])
    if not isinstance(scope, list):
        return None
    entries = [s[len(FLOW_BUDGET_PREFIX):] for s in scope if isinstance(s, str) and s.startswith(FLOW_BUDGET_PREFIX)]
    if not entries:
        return None
    if len(entries) != 1:
        raise ValueError('FLOW_PARENT_BUDGET_INVALID')
    try:
        budget = json.loads(entries[0])
    except (ValueError, TypeError):
        raise ValueError('FLOW_PARENT_BUDGET_INVALID') from None
    keys = {'max_calls', 'max_inflight', 'deadline_s', 'timeout_s', 'retries'}
    if (not isinstance(budget, dict) or set(budget) != keys or
        any(type(v) is not int or v < (0 if k == 'retries' else 1) for k, v in budget.items())):
        raise ValueError('FLOW_PARENT_BUDGET_INVALID')
    return budget


def default_config():
    return dict(roles={r: dict(provider='codex', model='') for r in ROLES},
                max_inflight=max(1, min(4, os.cpu_count() or 1)), max_calls=128,
                deadline_s=3600, timeout_s=300, retries=1,
                workspace=str(WORKSPACE_ROOT), pipeline=True)


def configured_task_budget():
    # Reuse the user's visible next-run settings without constructing another
    # service or borrowing any authority. The chat approval freezes these caps.
    current = globals().get('_SERVICE')
    config = current.config if current is not None and not current._closed else default_config()
    return {k: config[k] for k in ('max_calls','max_inflight','deadline_s','timeout_s','retries')}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode('utf-8')).hexdigest()

WORK_REPORT_SCHEMA='gg.flow-work-report.v1'


def validate_work_report(value):
    if value is None:return None
    keys={'owner','work_version','allowed_tools','end_condition','decisions','open_comments'}
    if not isinstance(value,dict) or set(value)!=keys:
        raise ValueError('FLOW_WORK_REPORT_INVALID')
    from backend.research_workbench import _redact
    def text(v,cap):
        if not isinstance(v,str) or not v.strip() or len(v)>cap or any(ord(c)<32 for c in v):
            raise ValueError('FLOW_WORK_REPORT_INVALID')
        return _redact(v.strip())
    result={key:text(value[key],128 if key in ('owner','work_version') else 2048)
            for key in ('owner','work_version','end_condition')}
    for key in ('allowed_tools','decisions','open_comments'):
        items=value[key]
        if not isinstance(items,list) or len(items)>32:raise ValueError('FLOW_WORK_REPORT_INVALID')
        result[key]=[text(item,96 if key=='allowed_tools' else 2048) for item in items]
    if len(json.dumps(result,ensure_ascii=False).encode('utf-8'))>16384:
        raise ValueError('FLOW_WORK_REPORT_LIMIT')
    return result


def work_report_view(store, run, *, approval_required=None):
    # Metadata describes this saved task; it is not an executable tool grant,
    # an assertion that tests passed, or proof that the user's goal is met.
    metadata=validate_work_report(run['scope'].get('work_report'))
    if metadata is not None:
        metadata=dict(task_owner=metadata['owner'],**{k:v for k,v in metadata.items() if k!='owner'})
    with store._lock:
        counts={row['state']:row['n'] for row in store.db.execute('SELECT state,COUNT(*) n FROM jobs WHERE run_id=? GROUP BY state',(run['id'],))}
        verified=store.db.execute("""SELECT COUNT(*) FROM dependencies d JOIN jobs j ON j.id=d.dependency_id
            WHERE j.run_id=? AND j.state='COMPLETED' AND json_valid(d.receipt)
            AND json_extract(d.receipt,'$.state')='SATISFIED'
            AND json_extract(d.receipt,'$.evidence_job')=j.id
            AND json_extract(d.receipt,'$.attempt')=j.attempts""",(run['id'],)).fetchone()[0]
        rows=store.db.execute("""SELECT id,key,state,attempts,seq FROM jobs WHERE run_id=?
            AND state IN ('COMPLETED','FAILED','BLOCKED','CANCELLED') ORDER BY seq DESC LIMIT 25""",(run['id'],)).fetchall()
        latest=store.db.execute("""SELECT e.cursor,j.id,j.key,j.attempts FROM flow_events e JOIN jobs j ON j.id=e.job_id
            WHERE e.run_id=? AND e.kind IN ('RESULT_ACCEPTED','SOURCE_CACHE_REUSED','SOURCE_RETAINED') ORDER BY e.cursor DESC LIMIT 1""",(run['id'],)).fetchone()
        latest_verified=store.db.execute("""SELECT e.cursor,j.id,j.key,j.attempts FROM flow_events e JOIN jobs j ON j.id=e.job_id
            WHERE e.run_id=? AND j.state='COMPLETED' AND e.kind IN ('RESULT_ACCEPTED','SOURCE_CACHE_REUSED','SOURCE_RETAINED')
            AND EXISTS(SELECT 1 FROM dependencies d WHERE d.dependency_id=j.id AND json_valid(d.receipt)
                AND json_extract(d.receipt,'$.state')='SATISFIED' AND json_extract(d.receipt,'$.evidence_job')=j.id
                AND json_extract(d.receipt,'$.attempt')=j.attempts) ORDER BY e.cursor DESC LIMIT 1""",(run['id'],)).fetchone()
    def evidence(row):
        return dict(kind='FLOW_SAVED_JOB',job_id=row['id'],key=row['key'],attempt=row['attempts'],
                    open_with='detail',run_id=run['id']) if row else None
    pending=sum(counts.get(key,0) for key in ('READY','WAITING','RUNNING'))
    expired=time.time()>=run['expires']
    terminal=run['state'] in ('COMPLETED','FAILED','CANCELLED')
    approval=('NOT_REQUIRED_TERMINAL' if terminal else 'BLOCKED_TIME_BUDGET' if expired and pending else 'WAITING_APPROVAL' if approval_required is True or not run['scope'].get('binding')
              else 'CURRENTLY_AUTHORIZED' if approval_required is False else 'NOT_REVALIDATED')
    result=dict(schema=WORK_REPORT_SCHEMA,goal=run['request'],metadata=metadata,
        metadata_state='SAVED' if metadata else 'UNKNOWN_LEGACY',run_id=run['id'],state=run['state'],
        completed=counts.get('COMPLETED',0),verified_prerequisites=verified,
        verification_kind='NATIVE_PREREQUISITE_CONTRACT_ONLY',approval=approval,
        pending=pending,outside_time_budget=pending if expired else 0,deadline=run['expires'],
        remaining_goal=run['request'],goal_assessment='NOT_EVALUATED',
        last_completed_step=evidence(latest),last_verified_step=evidence(latest_verified),
        evidence=[dict(evidence(row),state=row['state']) for row in rows[:24]],
        evidence_truncated=len(rows)>24,full_evidence='jobs/detail/events',
        declared_tools_authority='NONE_REVALIDATE_CURRENT_TASK',action_authority='NONE')
    from backend.flow_outcomes import work_view,public_projection,full_reference
    result['outcome']=work_view(store,run)
    result['remaining_goal']=result['outcome']['remaining_goal']
    result['goal_assessment']=result['outcome']['goal_assessment']
    return public_projection(result,lambda path:full_reference(run['id'],source_path=
        ('request',) if path and path[0] in ('goal','remaining_goal') else ('work_report',*path[1:]) if path and path[0]=='metadata' else ()),byte_limit=384*1024)


def job_artifact_receipt(job):
    result=job.get('result',{})
    output=result.get('output',{}) if isinstance(result,dict) else {}
    refs=output.get('artifacts',[]) if isinstance(output,dict) else []
    if not isinstance(refs,list):refs=[]
    from backend.research_workbench import _redact
    refs=[_redact(ref[:1024]) for ref in refs[:64] if isinstance(ref,str)]
    accepted=job['state']=='COMPLETED' and bool(result)
    return dict(schema='gg.flow-job-artifacts.v1',job_id=job['id'],attempt=job['attempts'],
        accepted_result=dict(storage='EXISTING_FLOW_JOB_RESULT',sha256=_digest(result)) if accepted else None,
        references=[dict(reference=ref,provenance='UNTRUSTED_MODEL_REFERENCE',file_verified=False) for ref in refs],
        references_truncated=isinstance(output,dict) and isinstance(output.get('artifacts'),list) and len(output['artifacts'])>64,
        result_file_state='NOT_PUBLISHED',external_files_read=False,action_authority='NONE')


class FlowService:
    def __init__(self, path=None, *, providers=None, authorization=None):
        from backend.flow_runtime import FlowRuntime
        if providers is None:
            from backend.flow_providers import ProviderRegistry
            providers = ProviderRegistry(delegate_authorize=self._provider_parent_authorized)
        from backend.platform_files import secure_open, NOFOLLOW
        from backend.platform_support import file_locks
        path = Path(path or STATE_ROOT / 'flow' / 'jobs.sqlite')
        path.parent.mkdir(parents=True, exist_ok=True)
        self._leader = os.fdopen(secure_open(path.with_suffix('.owner.lock'),
            os.O_CREAT | os.O_RDWR | NOFOLLOW, 0o600), 'r+b')
        try:
            file_locks.flock(self._leader, file_locks.LOCK_EX | file_locks.LOCK_NB)
        except OSError:
            self._leader.close()
            raise ValueError('FLOW_SERVICE_ALREADY_OWNED') from None
        try:
            self.store = FlowStore(path)
            self.providers, self._authorization = providers, authorization
            self.config, self._selected = default_config(), None
            self._closed, self._notice = False, ''
            self._cleanup_lock = threading.RLock()
            self.runtime = FlowRuntime(self.store, providers, self._allowed,
                                       on_change=self._runtime_changed)
            from backend.flow_selected_analysis import SelectedAnalysisCache
            self.analysis_cache = SelectedAnalysisCache(self.store, providers, self.runtime)
            self.runtime.analysis_cache = self.analysis_cache
            runs = self.store.runs(1)
            if runs:
                self._selected = runs[0]['id']
                if runs[0]['state'] == 'RUNNING':
                    self.store.control(self._selected, 'pause')
        except BaseException:
            if hasattr(self, 'store'):
                self.store.close()
            file_locks.flock(self._leader, file_locks.LOCK_UN)
            self._leader.close()
            raise

    def _allowed(self, run):
        current = self.store.run(run['id'])
        if (current['state'] in ('COMPLETED', 'FAILED', 'CANCELLED') or
            current['generation'] != run.get('generation') or
            current['scope'] != run.get('scope') or
            self._target_revision(current) != self._target_revision(run)):
            return False
        scope = run.get('scope') or {}
        binding = scope.get('binding') or {}
        if not binding:
            return False
        if self._authorization:
            token = self._authorization(scope)
        else:
            from backend.task_scoped_action_grant import runtime_authorize_effect
            token = runtime_authorize_effect('flow.model.readonly',
                store_root=Path(scope['store_root']) if scope.get('store_root') else None)
        if scope.get('mode') == 'PARENT_TASK':
            parent = self.store.parent(scope.get('parent_id', ''))
            return (parent is not None and time.time() < parent['expires'] and
                    parent['binding'] == binding and isinstance(token, dict) and
                    all(token.get(k) == binding.get(k) for k in
                        ('task_id', 'target_object_id', 'target_source_revision', 'grant_sha256')) and
                    scope.get('operation_revision') == self._target_revision(run))
        return (isinstance(token, dict) and all(token.get(k) == binding.get(k)
            for k in ('task_id', 'target_object_id', 'target_source_revision')) and
            binding.get('target_object_id') == 'flow.run.' + run['id'] and
            binding.get('target_source_revision') == self._target_revision(run))

    @staticmethod
    def _target_revision(run):
        target = dict(request=run['request'], config=run['config'],
                      plan_digest=run['scope'].get('plan_digest', ''))
        if 'work_report' in run['scope']:target['work_report']=validate_work_report(run['scope']['work_report'])
        if 'outcome_contract' in run['scope']:target['outcome_contract']=run['scope']['outcome_contract']
        if 'retired_by_revision' in run['scope']:target['retired_by_revision']=run['scope']['retired_by_revision']
        checkpoint = (run.get('fork') or {}).get('checkpoint')
        if checkpoint:
            target['fork_checkpoint'] = checkpoint
        return _digest(target)

    def approval_request(self, run_id=None):
        run = self.store.snapshot(run_id or self._selected)['run']
        if run.get('fork') and not run['scope'].get('sealed'):
            raise ValueError('FLOW_FORK_PREPARE_REQUIRED')
        cfg = run['config']
        return dict(summary=('FLOW: ' + run['request'][:1500] +
            '. Codex läser och lämnar förslag. Högst ' + str(cfg['max_calls']) +
            ' modellkörningar, ' + str(cfg['max_inflight']) +
            ' samtidigt, tidsbudget ' + str(cfg['deadline_s']) + ' sekunder.'),
            context=dict(object_id='flow.run.' + run['id'], sha256=self._target_revision(run),
                         source_path='(flow-run)', provenance='EXACT_FLOW_RUN'), allowed_hosts=[])

    def bind_approval(self, run_id, record, *, store_root=None):
        from backend.live_mandate_store import validate_record
        record = validate_record(record)
        target = self.approval_request(run_id)['context']
        if (record['status'] != 'APPROVED' or record['target_object_id'] != target['object_id'] or
            record['target_source_revision'] != target['sha256']):
            raise ValueError('FLOW_APPROVAL_TARGET_CHANGED')
        scope = self.store.snapshot(run_id)['run']['scope']
        scope['binding'] = {k: record[k] for k in ('task_id', 'target_object_id', 'target_source_revision')}
        scope['receipt'] = {k: record[k] for k in ('request_capture_sha256', 'approval_scope_revision') if k in record}
        if store_root is not None:
            scope['store_root'] = str(store_root)
        self.store.bind_scope(run_id, scope)

    def _public_job(self, job, detail=False):
        keys = ('id', 'seq', 'key', 'role', 'provider', 'model', 'state', 'attempts', 'error', 'stage', 'receipt')
        out = {k: job[k] for k in keys if k in job}
        origin = (job.get('result') or {}).get('flow_origin')
        if isinstance(origin, dict) and origin.get('kind') == 'SOURCE_CACHE_REUSED': out['data_origin'] = origin
        out['result_origin'] = self.store.result_origin(job['id'])
        out['job_receipt']=dict(job['receipt'])
        with self.store._lock:
            stale=self.store.db.execute('SELECT body FROM flow_stale_steps WHERE job_id=?',(job['id'],)).fetchone()
        out['stale']=json.loads(stale['body']) if stale else None
        if detail:out['job_receipt']['artifacts']=job_artifact_receipt(job)
        if job.get('error') in ('PROVIDER_UNAVAILABLE','FLOW_PROVIDER_UNAVAILABLE'):
            out['error_message']='Motorn saknas: '+str(job['provider'])+'. Ingen modellstart kan styrkas.'
        if detail:
            out.update(prompt=job.get('prompt', ''), result=job.get('result', {}))
            from backend.flow_response_contracts import view
            out['response_validation']=view(job)
            from backend.flow_role_inputs import public_view
            out['role_io']=public_view(self.store,job)
            from backend.flow_handoff import public_view
            out['handoff']=public_view(self.store,job)
            from backend.flow_metrics import job_view
            out['measurements']=job_view(self.store,job)
            from backend.flow_outcomes import contribution_view
            out['contributions']=contribution_view(self.store,job)
        if detail or job.get('state') in ('WAITING', 'BLOCKED'):
            out['dependency_status'] = self.store.dependency_status(job['id'])
        if detail:
            out['dependencies'] = self._public_dependencies(job['id'])
            from backend.flow_conditions import public_view
            out['conditions'] = public_view(self.store, job)
            out['analysis_cache'] = self.analysis_cache.observe(job['id'])
            out['history'] = self.store.events(job['run_id'], job_id=job['id'])
            out['usage'] = self.store.attempt_usage(job['id'])
            from backend.flow_conditions import model_launch_view
            out['model_launch']=model_launch_view(self.store,job)
            out['work_report']=work_report_view(self.store,self.store.run(job['run_id']))
            out['recovery'] = self._recovery_view(job)
            if job['role']=='reviewer':out['review_status'] = self._review_status(job)
        if detail:
            from backend.flow_outcomes import public_projection,full_reference
            out=public_projection(out,lambda path:full_reference(job['run_id'],'job',job['id'],path),byte_limit=768*1024)
        return out

    @staticmethod
    def _review_status(job):
        state, reason = job['state'], job.get('error', '')
        output=(job.get('result') or {}).get('output')
        if isinstance(output,str):
            try:output=json.loads(output)
            except ValueError:output=None
        accepted=state=='COMPLETED' and isinstance(output,dict) and output.get('verdict')=='APPROVE'
        if accepted:code='ACCEPTED';text='Granskningen är godkänd.'
        elif state=='CANCELLED':code='CANCELLED';text='Granskningen är avbruten. Sena svar ändrar inte beslutet.'
        elif reason in ('REVIEW_RESPONSE_MISSING','PROVIDER_RESULT_MISSING_OUTPUT'):
            code='MISSING';text='Granskningssvar saknas. Underlaget finns kvar; efterföljande steg godkänns inte.'
        elif 'TIMEOUT' in reason or reason=='LEASE_EXPIRED':
            code='TIMED_OUT';text='Granskningssvar kom inte inom väntetiden. Underlaget finns kvar.'
        elif reason=='REVIEW_REJECTED':code='REJECTED';text='Granskaren avvisade underlaget. Motivering finns i historiken.'
        elif state in ('FAILED','BLOCKED','COMPLETED'):
            code='UNAVAILABLE';text='Granskningen kunde inte godkännas. Underlaget finns kvar; efterföljande steg spärras.'
        else:code='WAITING';text='Väntar på granskning. Tidigare underlag bevaras; inget slutligt godkännande finns.'
        return dict(state=code, explanation=text, reason=FlowStore._history_reason(reason),
                    result_accepted=accepted, action_authority='NONE')

    def _recovery_view(self, job):
        now = time.time()
        running = job['state']=='RUNNING'
        waiting = running and job['owner'] != self.runtime._owner and job['lease_until']>now
        pending = running and job['lease_until']<=now
        remaining = max(0,math.ceil(job['lease_until']-now)) if waiting else 0
        attempt = job['attempts']
        retries = self.store.run(job['run_id'])['config']['retries']
        retry_allowed = attempt<=retries
        next_attempt = attempt+1 if (waiting or pending or job['state']=='READY') and retry_allowed else None
        reason = self.store._history_reason(job['error'])
        if waiting:
            action='WAIT_PREVIOUS_ATTEMPT';reclaim='PRIOR_LEASE_ACTIVE'
            explanation='Väntar på tidigare försök '+str(attempt)+' i cirka '+str(remaining)+' s.'
            explanation += (' Därefter kan försök '+str(next_attempt)+' återtas.' if next_attempt else ' Inga automatiska försök återstår.')
        elif pending:
            action='RECLAIM_RETRY' if retry_allowed else 'FINALIZE_EXPIRED';reclaim='LEASE_EXPIRED'
            explanation=('Tidigare försök '+str(attempt)+' har löpt ut; försök '+str(next_attempt)+' kan återtas.'
                         if next_attempt else 'Tidigare försök har löpt ut. Inga automatiska försök återstår.')
        elif job['state']=='READY' and attempt:
            action='RETRY_READY';reclaim=reason
            explanation='Försök '+str(next_attempt or attempt+1)+' väntar. Tidigare orsak: '+(reason or 'okänd')+'.'
        else:
            action='CURRENT_ATTEMPT' if running else 'SAVED_STATE';reclaim=reason
            explanation='Sparat läge '+job['state']+' · försök '+str(attempt)+'.'
        return dict(attempt=attempt,waiting_on_previous_lease=waiting,reclaim_pending=pending,
            lease_expires_at=job['lease_until'] if running else None,state=job['state'],reason=reason,
            remaining_wait_s=remaining,next_attempt=next_attempt,reclaim_reason=reclaim,
            recovery_action=action,explanation=explanation)

    def _public_dependencies(self, job_id, after=0, limit=24, blocking=False):
        page = self.store.dependencies(job_id, after=after, limit=limit, blocking=blocking)
        page['jobs'] = [dict(self._public_job(job), requirement=job['requirement'],
                             verification=job['verification'], satisfied=job['satisfied']) for job in page['jobs']]
        return page

    def _recent(self):
        return [dict(id=r['id'], request=r['request'][:160], state=r['state']) for r in self.store.runs()]

    def status(self, run_id=None):
        self._drain_cleanup()
        providers = self.providers.describe() if hasattr(self.providers, 'describe') else []
        selected = run_id or self._selected
        if not selected:
            return dict(schema=SCHEMA, engine=ENGINE, run={}, task={}, ask='', counts={'total': 0},
                config=self.config, roles=self.config['roles'], providers=providers, jobs=[],
                next_cursor=None, transcript=[], result={}, execution={}, recent_runs=self._recent())
        raw = self.runtime.status(selected)
        run = raw['run']
        if run['state'] in ('COMPLETED', 'FAILED', 'CANCELLED'):
            self._finish_approval(run)
        public_run = {k: v for k, v in run.items() if k not in ('scope', 'parent_id')}
        notice = self._notice if selected == self._selected else ''
        if run['state'] in ('COMPLETED', 'FAILED', 'CANCELLED'):
            notice = self._control_notice(raw)
        raw.update(schema=SCHEMA, engine=ENGINE, run=public_run, task=public_run,
            ask=run['request'], config=self.config, roles=run['config']['roles'],
            limits={k: run['config'][k] for k in ('max_inflight','max_calls','deadline_s','timeout_s','retries')},
            providers=providers, approval_required=(not self._allowed(run) and run['state'] not in ('COMPLETED','FAILED','CANCELLED')),
            recent_runs=self._recent(), notice=notice)
        raw['work_report']=work_report_view(self.store,run,approval_required=raw['approval_required'])
        raw['control_receipt']=self.store.latest_control(run['id'])
        from backend.flow_metrics import record_status_read,run_view
        record_status_read(self.store,run['id'],len(raw['jobs']))
        raw['measurements']=run_view(self.store,run,raw['execution'])
        raw['fork'] = self.store.fork_origin(run['id'])
        raw['draft'] = run['reason'] == 'FORK_DRAFT' and not run['scope'].get('sealed')
        raw['assistant_managed'] = run['scope'].get('mode') == 'PARENT_TASK'
        if raw['assistant_managed']:
            parent = self.store.parent(run['scope']['parent_id'])
            if parent:
                raw['shared_budget'] = dict(max_calls=parent['config']['max_calls'], used_calls=parent['calls'],
                    remaining_calls=max(0, parent['config']['max_calls'] - parent['calls']),
                    max_inflight=parent['config']['max_inflight'], expires=parent['expires'])
        raw['jobs'] = [self._public_job(j) for j in raw['jobs']]
        raw['transcript'] = [dict(role='YOU', kind='REQUEST', text=run['request'])]
        if raw['result']:
            output = raw['result'].get('output', raw['result'])
            raw['transcript'].append(dict(role='FLOW', kind='RESULT', text=
                output.get('summary', json.dumps(output, ensure_ascii=False)) if isinstance(output, dict) else str(output)))
        if notice:
            raw['transcript'].append(dict(role='FLOW', kind='STATUS', text=notice))
        from backend.flow_outcomes import public_projection,full_reference
        result_job=self.store.db.execute("SELECT id FROM jobs WHERE run_id=? AND role='integrator' AND state='COMPLETED' ORDER BY seq DESC LIMIT 1",(run['id'],)).fetchone() if raw['result'] else None
        def reference(path):
            if path and result_job and (path[0]=='result' or path[0]=='transcript' and len(path)>1 and raw['transcript'][path[1]]['kind']=='RESULT'):
                return full_reference(run['id'],'job',result_job['id'],('result',))
            if len(path)>1 and path[0]=='jobs':return full_reference(run['id'],'job',raw['jobs'][path[1]]['id'],path[2:])
            if len(path)>1 and path[0]=='recent_runs':return full_reference(raw['recent_runs'][path[1]]['id'],source_path=('request',))
            return full_reference(run['id'],source_path=('request',) if path and (path[0]=='ask' or path[0] in ('run','task') and path[-1]=='request' or path[0]=='transcript') else ())
        return public_projection(raw,reference,byte_limit=768*1024)


    def _finish_approval(self, run, persist=True):
        """Close only this completed task's record; never touch another grant."""
        scope = run.get('scope', {})
        # A delegated run borrows its parent's task authority; it never owns
        # or consumes that task's approval when a subtask finishes.
        if scope.get('mode') == 'PARENT_TASK':
            return
        receipt, binding = scope.get('receipt', {}), scope.get('binding', {})
        if not receipt or not binding or scope.get('grant_closed'):
            return
        self.store.queue_cleanup(run['id'], scope)
        self._drain_cleanup()
        if persist and not self.store.cleanup_pending(receipt['request_capture_sha256']):
            scope['grant_closed'] = True
            self.store.bind_scope(run['id'], scope)

    def _drain_cleanup(self):
        """Retry private grant closure on ordinary UI visits, never start work."""
        self._cleanup_lock.acquire()
        try:
            from backend import live_mandate_store
            from backend.task_scoped_action_grant import DEFAULT_MANDATE_ROOT
            for item in self.store.pending_cleanup():
                scope = item['scope']
                receipt, binding = scope['receipt'], scope['binding']
                root = Path(scope.get('store_root') or DEFAULT_MANDATE_ROOT)
                mandates = live_mandate_store.MandateStore(root)
                record = mandates.get(receipt['request_capture_sha256'])
                if record and all(record.get(k) == binding.get(k) for k in
                                  ('task_id', 'target_object_id', 'target_source_revision')):
                    if record['status'] == 'APPROVED':
                        live_mandate_store.consume(mandates, **receipt)
                self.store.finish_cleanup(item['capture'])
        except (OSError, ValueError, KeyError):
            self._notice = 'Körningen är avslutad. Stängning av dess behörighet behöver försöka igen.'
        finally:
            self._cleanup_lock.release()

    def _runtime_changed(self):
        # This private callback does no Qt work. Grant lifetime must not depend
        # on a visible tab or a user asking for a status update.
        run_id = self.runtime._run_id
        if run_id:
            run = self.store.run(run_id)
            if run['state'] in ('COMPLETED', 'FAILED', 'CANCELLED'):
                self._finish_approval(run)

    def register_parent_approval(self, record, approved_request, *, store_root):
        """Trusted native-chat callback; never exposed as an operator action."""
        from backend import live_mandate_store, task_scoped_action_grant
        record = live_mandate_store.validate_record(record)
        def chat_hash(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()
        without_capture = {k: v for k, v in approved_request.items() if k != 'request_capture_sha256'}
        if (approved_request.get('task_id') != record['task_id'] or
            approved_request.get('origin_id') != record['origin_id'] or
            approved_request.get('request_capture_sha256') != record['request_capture_sha256'] or
            chat_hash(without_capture) != record['request_capture_sha256'] or
            approved_request.get('approval_scope_revision') != record['approval_scope_revision'] or
            chat_hash({k: approved_request[k] for k in ('task_id','origin_id','approval_scope')}) != record['approval_scope_revision']):
            raise ValueError('FLOW_PARENT_APPROVAL_CONTENT_CHANGED')
        core = (approved_request.get('approval_scope') or {}).get('ready_core') or {}
        budget = budget_from_request(approved_request)
        if record['status'] != 'APPROVED' or not isinstance(budget, dict):
            raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
        current = live_mandate_store.MandateStore(Path(store_root)).get(record['request_capture_sha256'])
        if not current or current['record_sha256'] != record['record_sha256']:
            raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
        token = task_scoped_action_grant.runtime_authorize_effect('flow.delegate', store_root=Path(store_root))
        exact_grant = task_scoped_action_grant.issue_from_approved_record(record)
        fields = ('task_id', 'target_object_id', 'target_source_revision', 'grant_sha256')
        if (not token or any(token[k] != record[k] for k in fields[:3]) or
            token.get('grant_sha256') != exact_grant['grant_sha256']):
            raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
        binding = {k: token[k] for k in fields}
        parent_id = _digest(binding)
        receipt = {k: record[k] for k in ('request_capture_sha256', 'approval_scope_revision')}
        receipt.update(store_root=str(store_root), goal=str(core.get('goal', ''))[:8000])
        self.store.register_parent(parent_id, binding, receipt, budget,
                                   time.time() + budget['deadline_s'])
        return parent_id

    @staticmethod
    def _expected_binding(token):
        fields = ('task_id', 'target_object_id', 'target_source_revision', 'grant_sha256')
        if not isinstance(token, dict) or any(not isinstance(token.get(k), str) or not token[k] for k in fields):
            return None
        return {k: token[k] for k in fields}

    def assistant_read_view(self, view, payload):
        """Bounded public SELECT projections; does not settle/authorize/publish."""
        run_id = payload['run_id']
        if view in ('detail', 'dependencies'):
            job = self.store.job(payload['job_id'])
            if not job or job['run_id'] != run_id:
                raise ValueError('FLOW_JOB_UNKNOWN')
            if view == 'detail':
                return self._public_job(job, True)
            return self._public_dependencies(job['id'], payload.get('after', 0),
                payload.get('limit', 24), payload.get('blocking', False))
        if view == 'events':
            reader = getattr(self.store, 'events', None)
            if not callable(reader):
                raise ValueError('FLOW_READ_VIEW_UNAVAILABLE')
            return reader(run_id, job_id=payload.get('job_id', ''),
                after=payload.get('after', 0), limit=payload.get('limit', 50), through=payload.get('through'))
        if view not in ('snapshot', 'jobs'):
            raise ValueError('FLOW_READ_VIEW_INVALID')
        raw = self.store.snapshot(run_id, after=payload.get('after', 0), limit=payload.get('limit', 50))
        result = dict(jobs=[self._public_job(job) for job in raw['jobs']],
            next_cursor=raw['next_cursor'], counts=raw['counts'])
        if view == 'snapshot':
            result.update(run={key:value for key,value in raw['run'].items() if key not in ('scope','parent_id')},
                          result=raw['result'])
        return result

    def assistant_command(self, action, payload, expected, *, client_id):
        """An assistant tool controls exact owned runs, never the selected UI row."""
        if not isinstance(payload, dict) or not isinstance(client_id, str) or not client_id:
            raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
        expected = self._expected_binding(expected)
        if action == 'submit':
            if set(payload) - {'request', 'jobs', 'budget', 'request_key', 'request_id', 'context', 'work_report','outcome_contract'}:
                raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
            report=validate_work_report(payload.get('work_report'))
            if payload.get('outcome_contract') is not None and 'jobs' not in payload:raise ValueError('FLOW_OUTCOME_CONTRACT_REQUIRES_PLAN')
            request = payload.get('request')
            if not isinstance(request, str) or not request.strip() or len(request) > MAX_REQUEST_CHARS:
                raise ValueError('FLOW_REQUEST_INVALID')
            # Repeated receipt keys reuse their exact prior operation, including
            # after the caller's timeout. They cannot mutate a saved request.
            request_key = payload.get('request_key') or payload.get('request_id', '')
            if not isinstance(request_key, str) or len(request_key) > 200:
                raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
            assistant_context = payload.get('context', '')
            if not isinstance(assistant_context, str) or len(assistant_context) > 8000:
                raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
            fingerprint = _digest({k: v for k, v in payload.items() if k != 'request_key'})
            if request_key:
                found = self.store.find_operator_run(client_id, request_key)
                if found:
                    if found['scope'].get('request_fingerprint') != fingerprint:
                        raise ValueError('FLOW_IDEMPOTENCY_CONFLICT')
                    return self.status(found['id'])
            parent = self.store.parent(_digest(expected)) if expected else None
            if parent and parent['binding'] == expected:
                token = self._token_for_parent(parent)
                if self._expected_binding(token) != expected:
                    raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
            else:
                parent = None
            cfg = default_config()
            cfg.update(self.config)
            supplied = payload.get('budget', {})
            if not isinstance(supplied, dict) or set(supplied) - {'max_calls','max_inflight','deadline_s','timeout_s','retries'}:
                raise ValueError('FLOW_BUDGET_INVALID')
            if parent:
                for key in ('max_calls','max_inflight','deadline_s','timeout_s','retries'):
                    cfg[key] = min(cfg[key], parent['config'][key])
                remaining = parent['config']['max_calls'] - parent['calls']
                if remaining < 1 or time.time() >= parent['expires']:
                    return dict(status='BUDGET_EXHAUSTED', reason='FLOW_PARENT_BUDGET_EXHAUSTED')
                cfg['max_calls'] = min(cfg['max_calls'], remaining)
            cfg.update(supplied)
            if parent and any(cfg[k] > parent['config'][k] for k in supplied):
                raise ValueError('FLOW_BUDGET_EXCEEDS_PARENT')
            original_config = self.config
            try:
                self.config = cfg
                if payload.get('jobs') is not None:
                    self.import_plan(dict(request=request, jobs=payload['jobs'],work_report=report,outcome_contract=payload.get('outcome_contract')))
                    # Build a sealed review tree before binding its operation.
                    # start currently has no approval and therefore cannot dispatch.
                    self.start()
                else:
                    self.submit(request,work_report=report)
            finally:
                self.config = original_config
            run = self.store.run(self._selected)
            scope = dict(run['scope'], operator_client=client_id, request_key=request_key,
                         request_fingerprint=fingerprint, assistant_context=assistant_context)
            if parent:
                self.store.attach_parent(run['id'], parent['id'])
                scope.update(mode='PARENT_TASK', binding=parent['binding'], parent_id=parent['id'],
                    store_root=parent['receipt']['store_root'], parent_goal=parent['receipt'].get('goal', ''))
                scope['operation_revision'] = self._target_revision(dict(run, scope=scope))
            self.store.bind_scope(run['id'], scope)
            if parent:
                self.runtime.start(run['id'])
            return self.status(run['id'])
        run_id = payload.get('run_id')
        if not isinstance(run_id, str):
            raise ValueError('FLOW_RUN_REQUIRED')
        run = self.store.run(run_id)
        if run['scope'].get('operator_client') != client_id:
            raise ValueError('FLOW_OPERATOR_RUN_NOT_OWNED')
        if action in ('fork_checkpoint', 'fork'):
            if expected is not None:
                raise ValueError('FLOW_FORK_EFFECT_BINDING_NOT_ACCEPTED')
            if action == 'fork_checkpoint':
                return dict(status='OK', **self.fork_checkpoint(run_id))
            checkpoint = payload.get('checkpoint')
            request_key = payload.get('request_id', '')
            fingerprint = _digest(dict(action='fork', source_run=run_id, checkpoint=checkpoint))
            def create_fork():
                # Ownership, clone, review and retry identity publish together.
                # Only store operations occur under its owned transaction lock.
                if self.store.run(run_id)['scope'].get('operator_client') != client_id:
                    raise ValueError('FLOW_OPERATOR_RUN_NOT_OWNED')
                if request_key:
                    found = self.store.find_operator_run(client_id, request_key)
                    if found:
                        if found['scope'].get('request_fingerprint') != fingerprint:
                            raise ValueError('FLOW_IDEMPOTENCY_CONFLICT')
                        return found['id'], False
                self._check_fork_current()
                target = self.store.fork_run(run_id, checkpoint, self.config)
                self._prepare_run(target)
                scope = dict(self.store.run(target)['scope'], operator_client=client_id,
                    request_key=request_key, request_fingerprint=fingerprint)
                self.store.bind_scope(target, scope)
                return target, True
            target, created = self.store._tx(create_fork)
            if created:
                self._select_fork(target)
            return self.status(target)
        if action in ('status', 'result'):
            return self.status(run_id)
        if action=='outcomes':
            if expected is not None:raise ValueError('FLOW_READ_EFFECT_BINDING_NOT_ACCEPTED')
            from backend.flow_outcomes import work_view,read_record
            if set(payload)-{'run_id','request_id','record','record_id','offset','record_revision'}:raise ValueError('FLOW_OUTCOME_READ_INVALID')
            if 'record' in payload:return read_record(self.store,run,payload)
            if set(payload)-{'run_id','request_id'}:raise ValueError('FLOW_OUTCOME_READ_INVALID')
            return work_view(self.store,run)
        if action in ('record_outcome','revise_plan'):
            if expected is not None:raise ValueError('FLOW_READ_EFFECT_BINDING_NOT_ACCEPTED')
            value={k:v for k,v in payload.items() if k not in ('run_id','request_id')}
            if action=='record_outcome':return self.record_outcome(dict(value,run_id=run_id),expected_client=client_id)
            return self.revise_plan(dict(value,run_id=run_id),expected_client=client_id)
        if action=='decision_prepare':
            from backend.flow_decisions import prepare
            if set(payload)-{'run_id','request_id','control_action'}:raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
            return dict(schema='gg.flow-control-decision-preparation.v1',decision_document=prepare(self.store,run_id,payload.get('control_action')),
                new_control=False,action_authority='NONE')
        if action=='decision_observe':
            from backend.flow_decisions import observe
            if set(payload)-{'run_id','request_id','decision_id'}:raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
            return observe(self.store,self.runtime,run_id,payload.get('decision_id'))
        if action == 'jobs':
            raw = self.store.snapshot(run_id, after=payload.get('after', 0), limit=payload.get('limit', 50), state=payload.get('state', ''))
            return dict(jobs=[self._public_job(j) for j in raw['jobs']], next_cursor=raw['next_cursor'], counts=raw['counts'])
        if action == 'events':
            return self.store.events(run_id, job_id=payload.get('job_id', ''), after=payload.get('after', 0), limit=payload.get('limit', 24), through=payload.get('through'))
        if action in ('detail', 'dependencies'):
            job = self.store.job(payload.get('job_id', ''))
            if not job or job['run_id'] != run_id:
                raise ValueError('FLOW_JOB_UNKNOWN')
            if action == 'dependencies':
                return self._public_dependencies(job['id'], payload.get('after', 0), payload.get('limit', 24), payload.get('blocking', False))
            return self._public_job(job, True)
        if action not in ('pause', 'resume', 'cancel'):
            raise ValueError('FLOW_OPERATOR_ACTION_INVALID')
        if action == 'resume':
            if run['scope'].get('mode') == 'PARENT_TASK' and expected != run['scope'].get('binding'):
                raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
            self.runtime.resume(run_id)
        elif action == 'pause':
            controlled=self.runtime.pause(run_id,decision_file=payload.get('decision_file'))
        else:
            controlled=self.runtime.cancel(run_id,decision_file=payload.get('decision_file'))
        result=self.status(run_id)
        if action in ('pause','cancel') and controlled.get('decision_delivery') is not None:
            result['decision_delivery']=controlled['decision_delivery']
        return result

    @staticmethod
    def _token_for_parent(parent):
        from backend.task_scoped_action_grant import runtime_authorize_effect
        return runtime_authorize_effect('flow.delegate', store_root=Path(parent['receipt']['store_root']))

    def _provider_parent_authorized(self, job, network, credentials):
        claimed = self.store.job(job.get('id', ''))
        if (not claimed or claimed['run_id'] != job.get('run_id') or
            claimed['state'] != 'RUNNING' or claimed['lease'] != job.get('lease') or
            claimed['lease_until'] <= time.time()):
            return False
        run = self.store.run(claimed['run_id'])
        scope = run['scope']
        binding = scope.get('binding', {})
        return (scope.get('mode') == 'PARENT_TASK' and self._allowed(run) and
                self._expected_binding(network) == binding and
                self._expected_binding(credentials) == binding)

    def configure(self, config):
        if not isinstance(config, dict) or set(config) - set(default_config()):
            raise ValueError('FLOW_CONFIGURATION_INVALID')
        candidate = dict(self.config)
        candidate.update(config)
        for key in ('max_inflight', 'max_calls', 'deadline_s', 'timeout_s'):
            if type(candidate[key]) is not int or candidate[key] < 1:
                raise ValueError('FLOW_BUDGET_INVALID:' + key)
        if type(candidate['retries']) is not int or candidate['retries'] < 0:
            raise ValueError('FLOW_RETRIES_INVALID')
        roles = candidate.get('roles')
        if not isinstance(roles, dict) or set(roles) != set(ROLES):
            raise ValueError('FLOW_ROLES_INVALID')
        for value in roles.values():
            if (not isinstance(value, dict) or value.get('provider') != 'codex' or
                not isinstance(value.get('model', ''), str) or len(value.get('model', '')) > 200):
                raise ValueError('FLOW_ROLE_CONFIGURATION_INVALID')
        workspace = Path(candidate['workspace'])
        if not workspace.is_absolute() or not workspace.is_dir():
            raise ValueError('FLOW_WORKSPACE_INVALID')
        self.config = candidate
        return self.status()

    def _new(self, request, pipeline, work_report=None, outcome_contract=None):
        if self._selected:
            current = self.store.snapshot(self._selected)
            if current['counts']['running'] or current['run']['state'] == 'RUNNING':
                raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        scope={}
        if work_report is not None:scope['work_report']=work_report
        if outcome_contract is not None:scope['outcome_contract']=outcome_contract
        self._selected = self.store.create_run(request, dict(self.config, pipeline=pipeline), scope)
        self._notice = ''
        return self._selected

    def fork_checkpoint(self, source_run=None):
        return self.store.fork_checkpoint(source_run or self._selected)

    def _check_fork_current(self):
        if self._selected:
            current = self.store.snapshot(self._selected)
            if current['counts']['running'] or current['run']['state'] == 'RUNNING':
                raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')

    def _select_fork(self, target):
        self._selected, self._notice = target, 'Sparad fork. Underlaget kommer från källkörningen; ny granskning och eget godkännande krävs.'

    def fork_run(self, source_run, checkpoint):
        self._check_fork_current()
        # New visible next-run settings, no old approval/budget/transport owner.
        target = self.store.fork_run(source_run, checkpoint, self.config)
        self._select_fork(target)
        return self.status()

    def submit(self, text, *, work_report=None):
        report=validate_work_report(work_report)
        run = self._new(text, True,report)
        self.store.add_jobs(run, [dict(key='__planner__', role='planner', prompt=text,
                                     **self.config['roles']['planner'])])
        return self.start()

    def import_plan(self, plan):
        if not isinstance(plan, dict) or set(plan) - {'request', 'jobs','work_report','outcome_contract'}:
            raise ValueError('FLOW_PLAN_INVALID')
        from backend.flow_outcomes import validate_contract
        outcome_contract=validate_contract(plan.get('outcome_contract'))
        report=validate_work_report(plan.get('work_report'))
        ordered = self._ordered_jobs(plan.get('jobs', []), allow_existing=False)
        self._new(plan.get('request', 'Importerad FLOW-plan'), False,report,outcome_contract)
        return self.add_jobs(ordered)

    def record_outcome(self, payload, *, expected_client=None):
        from backend.flow_outcomes import record_review
        if not isinstance(payload,dict):raise ValueError('FLOW_OUTCOME_INVALID')
        run_id=payload.get('run_id') or self._selected
        record_review(self.store,run_id,{k:v for k,v in payload.items() if k!='run_id'},expected_client=expected_client)
        self._notice='Granskningen är sparad som deklarerade uppgifter. Den verifierar varken användaridentitet, uppnått mål eller behörighet.'
        return self.status(run_id)

    def outcome_record(self,payload):
        from backend.flow_outcomes import read_record
        if (not isinstance(payload,dict) or set(payload)-{'run_id','record','record_id','offset','record_revision'}
                or payload.get('run_id',self._selected)!=self._selected):raise ValueError('FLOW_OUTCOME_READ_INVALID')
        return read_record(self.store,self.store.run(self._selected),payload)

    def revise_plan(self, payload, *, expected_client=None):
        from backend.flow_outcomes import revise,validate_contract
        if not isinstance(payload,dict) or set(payload)-{'run_id','expected_revision','plan'}:raise ValueError('FLOW_PLAN_INVALID')
        self._check_fork_current()
        plan=payload.get('plan')
        if not isinstance(plan,dict) or set(plan)-{'request','jobs','work_report','outcome_contract'}:raise ValueError('FLOW_PLAN_INVALID')
        ordered=self._ordered_jobs(plan.get('jobs'),allow_existing=False)
        report=validate_work_report(plan.get('work_report'));contract=validate_contract(plan.get('outcome_contract'))
        run_id=payload.get('run_id') or self._selected
        target=revise(self.store,run_id,payload.get('expected_revision'),plan.get('request'),ordered,self.config,report,contract,expected_client=expected_client)
        self._selected=target
        self._notice='Ny oauktoriserad planversion. Tidigare analys finns kvar som underlag; aktuell chatbeslutsväg och eget godkännande krävs före körning.'
        return self.status(target)

    def _ordered_jobs(self, jobs, allow_existing=True):
        """Order one received DAG; SQLite remains the unbounded queue."""
        if not isinstance(jobs, list) or not jobs:
            raise ValueError('FLOW_PLAN_INVALID')
        by_key, followers, incoming = {}, {}, {}
        for item in jobs:
            if (not isinstance(item, dict) or item.get('role', 'worker') != 'worker' or
                item.get('provider', 'codex') != 'codex'):
                raise ValueError('FLOW_WORKER_PLAN_REQUIRED')
            if 'analysis_inputs' in item:
                from backend.flow_selected_analysis import validate
                validate(item['analysis_inputs'], role=item.get('role', 'worker'), stage=item.get('stage', 'analysis'))
            if 'handoff_contract' in item:
                from backend.flow_handoff import validate,validate_known_reflection_window
                validate_known_reflection_window(self.store,validate(item['handoff_contract'],item.get('role','worker')))
            key = item.get('key')
            deps = item.get('depends_on', [])
            if (not isinstance(key, str) or not key or key.startswith('__') or key in by_key or
                not isinstance(deps, list) or any(not isinstance(d, str) for d in deps)):
                raise ValueError('FLOW_JOB_INVALID')
            value = dict(self.config['roles']['worker'], **item)
            by_key[key] = value
            incoming[key] = len(set(deps))
            for dep in set(deps):
                followers.setdefault(dep, []).append(key)
        external = set(followers) - set(by_key)
        if external:
            # Additional batches may depend on jobs already saved in this run.
            existing = set()
            if self._selected and allow_existing:
                for dep in external:
                    with self.store._lock:
                        row = self.store.db.execute('SELECT 1 FROM jobs WHERE run_id=? AND key=?', (self._selected, dep)).fetchone()
                    if row:
                        existing.add(dep)
            if existing != external:
                raise ValueError('FLOW_DEPENDENCY_MISSING')
            for dep in external:
                for key in followers[dep]:
                    incoming[key] -= 1
        ready = [k for k in by_key if incoming[k] == 0]
        ordered = []
        for key in ready:
            ordered.append(by_key[key])
            for child in followers.get(key, []):
                incoming[child] -= 1
                if incoming[child] == 0:
                    ready.append(child)
        if len(ordered) != len(by_key):
            raise ValueError('FLOW_DEPENDENCY_CYCLE')
        return ordered

    def add_jobs(self, jobs):
        if not self._selected:
            raise ValueError('FLOW_RUN_REQUIRED')
        current = self.store.run(self._selected)
        if current['calls'] or current['scope'].get('sealed'):
            raise ValueError('FLOW_PLAN_ALREADY_STARTED')
        ordered = self._ordered_jobs(jobs)
        def append():
            for offset in range(0, len(ordered), 1024):
                self.store.add_jobs(self._selected, ordered[offset:offset+1024], prepare_only=True)
        self.store._tx(append)
        self.store.bind_scope(self._selected, dict({k:v for k,v in current['scope'].items() if k in ('work_report','outcome_contract','revision_origin','operator_client','retired_by_revision')},plan_digest=self.store.plan_digest(self._selected)))
        self._notice = 'Planen är sparad. Starta när alla jobb har lagts till.'
        return self.status()

    def _prepare_run(self, run_id):
        run = self.store.run(run_id)
        if not run['config'].get('pipeline') and not run['scope'].get('sealed'):
            with self.store._lock:
                bounded_roles=self.store.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND json_type(spec,'$.role_contract')='object' LIMIT 1",(run_id,)).fetchone() is not None
            reviewer_contract=({'role_contract':dict(schema='gg.flow-role-contract.v1',mode='READ_ONLY',input_files=[],output_files=[])} if bounded_roles else {})
            integrator_contract=dict(reviewer_contract)
            with self.store._lock:
                counts=self.store.db.execute("SELECT COUNT(*) AS total,COUNT(CASE WHEN json_type(spec,'$.handoff_contract')='object' THEN 1 END) AS bounded,MAX(json_extract(spec,'$.handoff_contract.require_sources')) AS evidence,COUNT(json_extract(spec,'$.handoff_contract.reflection')) AS reflective,COUNT(DISTINCT json_extract(spec,'$.handoff_contract.reflection')) AS reflection_versions FROM jobs WHERE run_id=? AND role='worker'",(run_id,)).fetchone()
                last=self.store.db.execute("SELECT spec FROM jobs WHERE run_id=? AND role='worker' AND json_type(spec,'$.handoff_contract')='object' ORDER BY seq DESC LIMIT 1",(run_id,)).fetchone()
            if counts['bounded']:
                if counts['bounded']!=counts['total']:raise ValueError('HANDOFF_ALL_WORKERS_REQUIRE_CONTRACT')
                from backend.flow_handoff import SCHEMA
                handoff=json.loads(last['spec'])['handoff_contract']
                if counts['reflective'] and (counts['reflective']!=counts['bounded'] or counts['reflection_versions']!=1):
                    raise ValueError('HANDOFF_REFLECTION_CONTRACT_MISMATCH')
                base=dict(schema=SCHEMA,sources=[],done_when=handoff['done_when'],
                    next_action='Granska det versionsbundna underlaget',remaining_work=[],
                    require_sources=bool(counts['evidence']),require_review=False)
                if 'reflection' in handoff:base['reflection']=handoff['reflection']
                reviewer_contract['handoff_contract']=dict(base,kind='REVIEWED_ARTIFACT')
                integrator_contract['handoff_contract']=dict(base,kind='FINAL',require_review=True,
                    next_action='Redovisa slutresultat med belägg och kvarvarande arbete')
            self.store.build_review_tree(run_id,
                dict(role='reviewer', prompt='Independently review every supplied prerequisite. Return APPROVE or REJECT with concise findings, source references and limitations. Reject insufficient evidence; disclose truncated outputs.', **run['config']['roles']['reviewer'],**reviewer_contract),
                dict(role='integrator', prompt='Synthesize the approved review tree into one final report or proposed patch. Preserve evidence and limitations; do not claim model review proves tests passed or apply edits.', **run['config']['roles']['integrator'],**integrator_contract))
            prepared = dict({k:v for k,v in run['scope'].items() if k in ('work_report','outcome_contract','revision_origin','operator_client','retired_by_revision')},plan_digest=self.store.plan_digest(run_id), sealed=True)
            if run['scope'].get('fork_checkpoint'):
                prepared['fork_checkpoint'] = run['scope']['fork_checkpoint']
            self.store.bind_scope(run_id, prepared)

    def start(self):
        if not self._selected:
            raise ValueError('FLOW_RUN_REQUIRED')
        self._prepare_run(self._selected)
        result = self.runtime.start(self._selected)
        self._notice = ('Godkänn den här FLOW-uppgiften i chatten för att starta Codex.'
                        if result['execution']['capacity_reason'] == 'AUTHORIZATION_REQUIRED' else '')
        return self.status()

    def pause(self):
        result = self.runtime.pause(self._selected)
        self._notice = self._control_notice(result)
        return self.status()

    def resume(self):
        result = self.runtime.resume(self._selected)
        self._notice = self._control_notice(result)
        return self.status()

    def rebudget(self, changes):
        current = self.runtime.status(self._selected)
        if current['execution']['running'] or current['counts']['running']:
            raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        run = current['run']
        if run['state'] not in ('READY', 'PAUSED'):
            raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        self.store.rebudget(self._selected, changes)
        self._finish_approval(run, persist=False)
        return self.start()

    def stop(self):
        result = self.runtime.cancel(self._selected)
        self._notice = self._control_notice(result)
        return self.status()

    def reset(self):
        if self._selected:
            state = self.store.snapshot(self._selected)
            if state['counts']['running'] or state['run']['state'] == 'RUNNING':
                raise ValueError('FLOW_STOP_OR_PAUSE_FIRST')
        self._selected, self._notice = None, ''
        return self.status()

    def select_run(self, run_id):
        if self._selected and self._selected != run_id:
            state = self.store.snapshot(self._selected)
            if state['counts']['running'] or state['run']['state'] == 'RUNNING':
                raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        self.store.snapshot(run_id)
        if self._selected != run_id:
            self._notice = ''
        self._selected = run_id
        return self.status()

    def jobs(self, after=0, limit=50, state=''):
        if not self._selected:
            return dict(jobs=[], next_cursor=None)
        raw = self.store.snapshot(self._selected, after=after, limit=limit, state=state)
        return dict(jobs=[self._public_job(j) for j in raw['jobs']],
                    next_cursor=raw['next_cursor'], counts=raw['counts'])

    def detail(self, job_id):
        job = self.store.job(job_id)
        if not job or job['run_id'] != self._selected:
            raise ValueError('FLOW_JOB_UNKNOWN')
        return self._public_job(job, True)

    def events(self, job_id='', after=0, limit=24, through=None):
        if not self._selected:
            raise ValueError('FLOW_RUN_REQUIRED')
        return self.store.events(self._selected, job_id=job_id, after=int(after or 0), limit=limit, through=through)

    def lookup_selected_analysis(self, job_id):
        return self.analysis_cache.lookup(job_id)

    def dependencies(self, job_id, after=0, limit=24, blocking=False):
        job = self.store.job(job_id)
        if not job or job['run_id'] != self._selected:
            raise ValueError('FLOW_JOB_UNKNOWN')
        return self._public_dependencies(job_id, after=after, limit=limit, blocking=blocking)

    def close(self):
        if not self._closed:
            self.runtime.close()
            self._runtime_changed()
            self._drain_cleanup()
            self.store.close()
            self._closed = True
            from backend.platform_support import file_locks
            file_locks.flock(self._leader, file_locks.LOCK_UN)
            self._leader.close()

    @staticmethod
    def _control_notice(snapshot):
        state = (snapshot.get("run") or {}).get("state")
        if state == "COMPLETED":
            return "Klar. Resultatet finns kvar."
        if state == "FAILED":
            return "Misslyckad. Befintliga delresultat finns kvar."
        if state == "CANCELLED":
            return "Avbruten. Färdiga delresultat finns kvar."
        continuation = snapshot.get("continuation") or {}
        if continuation.get("requires_budget_review"):
            return "Pausad. Budgeten kräver granskning och återvalidering före fortsättning."
        if continuation.get("next_action") == "REQUEST_APPROVAL":
            if (snapshot.get('run') or {}).get('reason')=='AUTHORIZATION_CHANGED':
                return "Pausad: uppgiften eller dess godkännande har ändrats. Senaste säkra delresultat finns kvar; nytt aktuellt godkännande krävs."
            return "Pausad. Gällande uppgiftsgodkännande krävs före fortsättning."
        if state == "PAUSED":
            return "Pausad. Påbörjade jobb får avslutas; nya jobb startas inte."
        if state == "RUNNING":
            return "Körningen fortsätter inom sin gällande budget och behörighet."
        return ""


_SERVICE = None


def service():
    global _SERVICE
    if _SERVICE is None or _SERVICE._closed:
        _SERVICE = FlowService()
    return _SERVICE


def snapshot():
    return service().status()


def empty():
    return dict(schema=SCHEMA, engine=ENGINE, run={}, counts={'total': 0}, transcript=[])


def submit(text):
    return service().submit(text)


def reset():
    return service().reset()
