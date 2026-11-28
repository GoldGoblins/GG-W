"""Durable FLOW coordinator shared by both desktop surfaces."""
from __future__ import annotations
import hashlib
import json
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
        return _digest(dict(request=run['request'], config=run['config'],
                            plan_digest=run['scope'].get('plan_digest', '')))

    def approval_request(self, run_id=None):
        run = self.store.snapshot(run_id or self._selected)['run']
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

    @staticmethod
    def _public_job(job, detail=False):
        keys = ('id', 'seq', 'key', 'role', 'provider', 'model', 'state', 'attempts', 'error')
        out = {k: job[k] for k in keys if k in job}
        if detail:
            out.update(prompt=job.get('prompt', ''), result=job.get('result', {}))
        return out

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
        raw.update(schema=SCHEMA, engine=ENGINE, run=public_run, task=public_run,
            ask=run['request'], config=self.config, roles=run['config']['roles'],
            limits={k: run['config'][k] for k in ('max_inflight','max_calls','deadline_s','timeout_s','retries')},
            providers=providers, approval_required=(not self._allowed(run) and run['state'] not in ('COMPLETED','FAILED','CANCELLED')),
            recent_runs=self._recent(), notice=self._notice)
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
        if self._notice:
            raw['transcript'].append(dict(role='FLOW', kind='STATUS', text=self._notice))
        return raw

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

    def assistant_command(self, action, payload, expected, *, client_id):
        """An assistant tool controls exact owned runs, never the selected UI row."""
        if not isinstance(payload, dict) or not isinstance(client_id, str) or not client_id:
            raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
        expected = self._expected_binding(expected)
        if action == 'submit':
            if set(payload) - {'request', 'jobs', 'budget', 'request_key', 'request_id', 'context'}:
                raise ValueError('FLOW_OPERATOR_REQUEST_INVALID')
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
                    self.import_plan(dict(request=request, jobs=payload['jobs']))
                    # Build a sealed review tree before binding its operation.
                    # start currently has no approval and therefore cannot dispatch.
                    self.start()
                else:
                    self.submit(request)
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
        if action in ('status', 'result'):
            return self.status(run_id)
        if action == 'jobs':
            raw = self.store.snapshot(run_id, after=payload.get('after', 0), limit=payload.get('limit', 50), state=payload.get('state', ''))
            return dict(jobs=[self._public_job(j) for j in raw['jobs']], next_cursor=raw['next_cursor'], counts=raw['counts'])
        if action == 'detail':
            job = self.store.job(payload.get('job_id', ''))
            if not job or job['run_id'] != run_id:
                raise ValueError('FLOW_JOB_UNKNOWN')
            return self._public_job(job, True)
        if action not in ('pause', 'resume', 'cancel'):
            raise ValueError('FLOW_OPERATOR_ACTION_INVALID')
        if action == 'resume':
            if run['scope'].get('mode') == 'PARENT_TASK' and expected != run['scope'].get('binding'):
                raise ValueError('FLOW_PARENT_APPROVAL_REQUIRED')
            self.runtime.resume(run_id)
        elif action == 'pause':
            self.runtime.pause(run_id)
        else:
            self.runtime.cancel(run_id)
        return self.status(run_id)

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

    def _new(self, request, pipeline):
        if self._selected:
            current = self.store.snapshot(self._selected)
            if current['counts']['running'] or current['run']['state'] == 'RUNNING':
                raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
        self._selected = self.store.create_run(request, dict(self.config, pipeline=pipeline), {})
        self._notice = ''
        return self._selected

    def submit(self, text):
        run = self._new(text, True)
        self.store.add_jobs(run, [dict(key='__planner__', role='planner', prompt=text,
                                     **self.config['roles']['planner'])])
        return self.start()

    def import_plan(self, plan):
        if not isinstance(plan, dict) or set(plan) - {'request', 'jobs'}:
            raise ValueError('FLOW_PLAN_INVALID')
        ordered = self._ordered_jobs(plan.get('jobs', []), allow_existing=False)
        self._new(plan.get('request', 'Importerad FLOW-plan'), False)
        return self.add_jobs(ordered)

    def _ordered_jobs(self, jobs, allow_existing=True):
        """Order one received DAG; SQLite remains the unbounded queue."""
        if not isinstance(jobs, list) or not jobs:
            raise ValueError('FLOW_PLAN_INVALID')
        by_key, followers, incoming = {}, {}, {}
        for item in jobs:
            if (not isinstance(item, dict) or item.get('role', 'worker') != 'worker' or
                item.get('provider', 'codex') != 'codex'):
                raise ValueError('FLOW_WORKER_PLAN_REQUIRED')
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
        self.store.bind_scope(self._selected, dict(plan_digest=self.store.plan_digest(self._selected)))
        self._notice = 'Planen är sparad. Starta när alla jobb har lagts till.'
        return self.status()

    def start(self):
        if not self._selected:
            raise ValueError('FLOW_RUN_REQUIRED')
        run = self.store.run(self._selected)
        if not run['config'].get('pipeline') and not run['scope'].get('sealed'):
            self.store.build_review_tree(self._selected,
                dict(role='reviewer', prompt='Independently review every supplied prerequisite. Return APPROVE or REJECT with concise findings, source references and limitations. Reject insufficient evidence; disclose truncated outputs.', **run['config']['roles']['reviewer']),
                dict(role='integrator', prompt='Synthesize the approved review tree into one final report or proposed patch. Preserve evidence and limitations; do not claim model review proves tests passed or apply edits.', **run['config']['roles']['integrator']))
            self.store.bind_scope(self._selected, dict(plan_digest=self.store.plan_digest(self._selected), sealed=True))
        result = self.runtime.start(self._selected)
        self._notice = ('Godkänn den här FLOW-uppgiften i chatten för att starta Codex.'
                        if result['execution']['capacity_reason'] == 'AUTHORIZATION_REQUIRED' else '')
        return self.status()

    def pause(self):
        self.runtime.pause(self._selected)
        self._notice = 'Pausad. Påbörjade jobb får avslutas; nya jobb startas inte.'
        return self.status()

    def resume(self):
        self.runtime.resume(self._selected)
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
        self.runtime.cancel(self._selected)
        self._notice = 'Stoppad. Färdiga resultat finns kvar; pågående körningar avbryts.'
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
