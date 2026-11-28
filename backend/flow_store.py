"""Private durable FLOW DAG. Total jobs are limited by resources, not a row cap.

Only admission is bounded. Leases fence late replies and SQLite transactions
make multiple claimers share the same call/concurrency budget.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sqlite3
import threading
import time
import uuid

CLAIM_BATCH = 256
RECOVERY_BATCH = 256


class _StalePlan(Exception):
    pass


class FlowStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False,
                                  isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS runs (
              id TEXT PRIMARY KEY, request TEXT NOT NULL, state TEXT NOT NULL,
              config TEXT NOT NULL, scope TEXT NOT NULL, created REAL NOT NULL,
              expires REAL NOT NULL, calls INTEGER NOT NULL DEFAULT 0,
              generation INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '',
              parent_id TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS parents (
              id TEXT PRIMARY KEY, binding TEXT NOT NULL, receipt TEXT NOT NULL,
              config TEXT NOT NULL, expires REAL NOT NULL, calls INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
              seq INTEGER NOT NULL, key TEXT NOT NULL, role TEXT NOT NULL,
              prompt TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
              spec TEXT NOT NULL, state TEXT NOT NULL, remaining INTEGER NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 0, lease TEXT NOT NULL DEFAULT '',
              lease_until REAL NOT NULL DEFAULT 0, owner TEXT NOT NULL DEFAULT '',
              ready_at REAL NOT NULL DEFAULT 0, result TEXT NOT NULL DEFAULT '{}',
              error TEXT NOT NULL DEFAULT '', UNIQUE(run_id,key), UNIQUE(run_id,seq));
            CREATE TABLE IF NOT EXISTS dependencies (
              job_id TEXT NOT NULL REFERENCES jobs(id),
              dependency_id TEXT NOT NULL REFERENCES jobs(id),
              PRIMARY KEY(job_id,dependency_id));
            CREATE TABLE IF NOT EXISTS flow_block_queue(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS flow_review_frontier (
              run_id TEXT NOT NULL, level INTEGER NOT NULL,
              position INTEGER NOT NULL, job_id TEXT NOT NULL REFERENCES jobs(id),
              PRIMARY KEY(run_id,level,position));
            CREATE INDEX IF NOT EXISTS flow_ready ON jobs(run_id,state,ready_at,seq);
            CREATE INDEX IF NOT EXISTS flow_pages ON jobs(run_id,seq);
            CREATE INDEX IF NOT EXISTS flow_dependents ON dependencies(dependency_id,job_id);
            CREATE TABLE IF NOT EXISTS approval_cleanup (
              capture TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL);
        """)
        # Existing standalone FLOW queues remain usable. Migration is serialized
        # with other writers, including simultaneous desktop instances.
        def migrate():
            if 'parent_id' not in {row['name'] for row in self.db.execute('PRAGMA table_info(runs)')}:
                self.db.execute("ALTER TABLE runs ADD COLUMN parent_id TEXT NOT NULL DEFAULT ''")
            self.db.execute('CREATE INDEX IF NOT EXISTS flow_parent_runs ON runs(parent_id,id)')
            self.db.execute("""CREATE INDEX IF NOT EXISTS flow_operator_requests ON runs(
                json_extract(scope,'$.operator_client'),json_extract(scope,'$.request_key'))""")
        self._tx(migrate)

    def _tx(self, fn):
        with self._lock:
            # Composition is only within this connection's owned RLock; another
            # thread cannot inherit a transaction. The outer transaction owns
            # commit/rollback, including atomic planner materialization.
            if self.db.in_transaction:
                return fn()
            self.db.execute('BEGIN IMMEDIATE')
            try:
                value = fn()
                self.db.execute('COMMIT')
                return value
            except BaseException:
                self.db.execute('ROLLBACK')
                raise

    @staticmethod
    def _json(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)

    def create_run(self, request, config, scope):
        if not isinstance(request, str) or not request.strip() or len(request) > 64000:
            raise ValueError('FLOW_REQUEST_INVALID')
        cfg = dict(config)
        for key, default in (('max_inflight', 4), ('max_calls', 128), ('deadline_s', 3600),
                             ('timeout_s', 300), ('retries', 1)):
            value = cfg.setdefault(key, default)
            if type(value) not in (int, float) or value < (0 if key == 'retries' else 1):
                raise ValueError('FLOW_BUDGET_INVALID:' + key)
            if not math.isfinite(value):
                raise ValueError('FLOW_BUDGET_INVALID:' + key)
            if key in ('max_inflight', 'max_calls', 'retries') and type(value) is not int:
                raise ValueError('FLOW_BUDGET_INTEGER_REQUIRED:' + key)
        identifier = uuid.uuid4().hex
        now = time.time()
        self._tx(lambda: self.db.execute(
            'INSERT INTO runs(id,request,state,config,scope,created,expires) VALUES(?,?,?,?,?,?,?)',
            (identifier, request.strip(), 'READY', self._json(cfg), self._json(scope), now,
             now + cfg['deadline_s'])))
        return identifier

    @staticmethod
    def _parent_budget(config):
        required = ('max_inflight', 'max_calls', 'deadline_s', 'timeout_s', 'retries')
        if not isinstance(config, dict) or any(key not in config for key in required):
            raise ValueError('FLOW_PARENT_BUDGET_INVALID')
        value = dict(config)
        for key in required:
            number = value[key]
            if (type(number) not in (int, float) or not math.isfinite(number)
                    or number < (0 if key == 'retries' else 1)):
                raise ValueError('FLOW_PARENT_BUDGET_INVALID')
            if key in ('max_inflight', 'max_calls', 'retries') and type(number) is not int:
                raise ValueError('FLOW_PARENT_BUDGET_INVALID')
        return value

    def register_parent(self, parent_id, binding, receipt, config, expires):
        """Store a trusted host's approved budget; this method grants no effects.

        Re-registering the same approval never refreshes time or call allowance.
        The service must independently validate the approved record and current
        task binding before submitting work or accepting any model result.
        """
        if (not isinstance(parent_id, str) or not parent_id or len(parent_id) > 200
                or not isinstance(binding, dict) or not isinstance(receipt, dict)
                or any(not isinstance(binding.get(key), str) or not binding[key]
                       for key in ('task_id', 'target_object_id', 'target_source_revision'))
                or type(expires) not in (int, float) or not math.isfinite(expires) or expires <= 0):
            raise ValueError('FLOW_PARENT_INVALID')
        config = self._parent_budget(config)
        encoded = self._json(binding), self._json(receipt), self._json(config)
        if any(len(text.encode('utf-8')) > 65536 for text in encoded):
            raise ValueError('FLOW_PARENT_INVALID')
        def register():
            existing = self.db.execute('SELECT * FROM parents WHERE id=?', (parent_id,)).fetchone()
            if existing:
                if tuple(existing[key] for key in ('binding', 'receipt', 'config')) != encoded:
                    raise ValueError('FLOW_PARENT_IDENTITY_CONFLICT')
            else:
                self.db.execute('INSERT INTO parents(id,binding,receipt,config,expires) VALUES(?,?,?,?,?)',
                                (parent_id, *encoded, expires))
            return self._parent(parent_id)
        return self._tx(register)

    def _parent(self, parent_id):
        row = self.db.execute('SELECT * FROM parents WHERE id=?', (parent_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        for key in ('binding', 'receipt', 'config'):
            result[key] = json.loads(result[key])
        return result

    def parent(self, parent_id):
        """Private delegation state, excluded from public service snapshots."""
        with self._lock:
            return self._parent(parent_id)

    def find_operator_run(self, client_id, request_key):
        """Resolve a tool's idempotency key within its exact private client."""
        if (not isinstance(client_id, str) or not client_id or len(client_id) > 256
                or not isinstance(request_key, str) or not request_key or len(request_key) > 256):
            raise ValueError('FLOW_OPERATOR_REFERENCE_INVALID')
        with self._lock:
            row = self.db.execute("""SELECT id FROM runs
                WHERE json_extract(scope,'$.operator_client')=?
                AND json_extract(scope,'$.request_key')=? ORDER BY created DESC LIMIT 1""",
                (client_id, request_key)).fetchone()
            return self._run(row['id']) if row else None

    def attach_parent(self, run_id, parent_id):
        """Bind an unstarted child without changing its parent's approved caps."""
        def attach():
            run, parent = self._run(run_id), self._parent(parent_id)
            if parent is None:
                raise ValueError('FLOW_PARENT_UNKNOWN')
            if (run['state'] not in ('READY', 'PAUSED') or run['calls']
                    or run['parent_id'] not in ('', parent_id)):
                raise ValueError('FLOW_PARENT_ATTACH_INVALID')
            if any(run['config'][key] > parent['config'][key]
                   for key in ('max_inflight', 'max_calls', 'timeout_s', 'retries')):
                raise ValueError('FLOW_PARENT_BUDGET_EXCEEDED')
            self.db.execute('UPDATE runs SET parent_id=?,expires=? WHERE id=?',
                            (parent_id, min(run['expires'], parent['expires']), run_id))
        self._tx(attach)

    def add_jobs(self, run_id, jobs, *, prepare_only=False):
        # This is a transport/read-set bound, not a total-job bound. Append more batches.
        if not isinstance(jobs, list) or not jobs or len(jobs) > 1024:
            raise ValueError('FLOW_BATCH_REQUIRES_1_TO_1024_JOBS')
        specs = []
        for item in jobs:
            if not isinstance(item, dict):
                raise ValueError('FLOW_JOB_INVALID')
            key, prompt = item.get('key'), item.get('prompt')
            deps = item.get('depends_on', [])
            if (not isinstance(key, str) or not key or len(key) > 200 or
                not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 64000 or
                not isinstance(deps, list) or
                any(not isinstance(d, str) or not d for d in deps) or
                len(deps) != len(set(deps))):
                raise ValueError('FLOW_JOB_INVALID')
            role = item.get('role', 'worker')
            if role not in ('planner', 'worker', 'reviewer', 'integrator'):
                raise ValueError('FLOW_ROLE_INVALID')
            specs.append(dict(key=key, prompt=prompt, role=role,
                              provider=str(item.get('provider', 'codex')),
                              model=str(item.get('model', '')), depends_on=deps))
        if len({s['key'] for s in specs}) != len(specs):
            raise ValueError('FLOW_DUPLICATE_BATCH_KEY')

        def insert():
            run = self.db.execute('SELECT state,calls FROM runs WHERE id=?', (run_id,)).fetchone()
            if not run or run['state'] in ('CANCELLED', 'COMPLETED', 'FAILED'):
                raise ValueError('FLOW_RUN_NOT_APPENDABLE')
            if prepare_only:
                if run['state'] not in ('READY', 'PAUSED') or run['calls']:
                    raise ValueError('FLOW_PLAN_ALREADY_STARTED')
                # Admission and invalidation share the writer transaction. A
                # concurrent dispatcher cannot use the old approval for new jobs.
                self.db.execute("UPDATE runs SET scope='{}' WHERE id=?", (run_id,))
            pending = {s['key']: s for s in specs}
            resolved = {}
            # Look up only referenced keys, never load the whole queue.
            for key in set(pending) | {d for s in specs for d in s['depends_on']}:
                row = self.db.execute('SELECT id,state,spec FROM jobs WHERE run_id=? AND key=?',
                                      (run_id, key)).fetchone()
                if row:
                    resolved[key] = row
            for key, spec in list(pending.items()):
                if key in resolved:
                    if resolved[key]['spec'] != self._json(spec):
                        raise ValueError('FLOW_IDEMPOTENCY_CONFLICT')
                    del pending[key]
            if any(d not in resolved and d not in pending for s in specs for d in s['depends_on']):
                raise ValueError('FLOW_DEPENDENCY_MISSING')
            seq = self.db.execute('SELECT COALESCE(MAX(seq),0) FROM jobs WHERE run_id=?',
                                  (run_id,)).fetchone()[0]
            while pending:
                ready = [s for s in pending.values() if all(d in resolved for d in s['depends_on'])]
                if not ready:
                    raise ValueError('FLOW_DEPENDENCY_CYCLE')
                for spec in ready:
                    seq += 1
                    identifier = uuid.uuid4().hex
                    dependencies = [resolved[d] for d in spec['depends_on']]
                    blocked = any(d['state'] in ('FAILED', 'BLOCKED', 'CANCELLED') for d in dependencies)
                    remaining = sum(d['state'] != 'COMPLETED' for d in dependencies)
                    state = 'BLOCKED' if blocked else ('WAITING' if remaining else 'READY')
                    self.db.execute('''INSERT INTO jobs(id,run_id,seq,key,role,prompt,provider,model,
                        spec,state,remaining) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                        (identifier, run_id, seq, spec['key'], spec['role'], spec['prompt'],
                         spec['provider'], spec['model'], self._json(spec), state, remaining))
                    self.db.executemany('INSERT INTO dependencies(job_id,dependency_id) VALUES(?,?)',
                                        ((identifier, d['id']) for d in dependencies))
                    resolved[spec['key']] = dict(id=identifier, state=state)
                    del pending[spec['key']]
            return [resolved[s['key']]['id'] for s in specs]
        return self._tx(insert)

    def _run(self, run_id):
        row = self.db.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()
        if row is None:
            raise ValueError('FLOW_RUN_UNKNOWN')
        result = dict(row)
        result['config'], result['scope'] = json.loads(row['config']), json.loads(row['scope'])
        return result

    def run(self, run_id):
        """Read current private task binding without fetching jobs or counts."""
        with self._lock:
            return self._run(run_id)

    def build_review_tree(self, run_id, reviewer_spec, integrator_spec, width=6):
        """Atomically cover every worker with a bounded, fresh review hierarchy.

        SQLite holds each level; Python retains at most ``width`` prerequisites.
        Deterministic keys/specs make replay of the final planner safe. This is
        graph materialization only and does not run models or grant authority.
        """
        if type(width) is not int or not 2 <= width <= 24:
            raise ValueError('FLOW_REVIEW_WIDTH_INVALID')
        reviewer = dict(reviewer_spec)
        integrator = dict(integrator_spec)
        reviewer.setdefault('prompt', 'Independently review all supplied prerequisites. Return JSON with verdict APPROVE or REJECT, summary, findings and artifacts. Preserve verified findings, evidence and limitations for the next reviewer. Reject unsupported conclusions; do not execute or write anything.')
        integrator.setdefault('prompt', 'Synthesize the final approved review into one report or proposed patch, preserving evidence and limitations. Return data only; never execute or apply the patch.')
        for spec in (reviewer, integrator):
            if (not isinstance(spec.get('prompt'), str) or not spec['prompt'].strip()
                    or len(spec['prompt']) > 64000):
                raise ValueError('FLOW_REVIEW_SPEC_INVALID')

        def build():
            run = self._run(run_id)
            if run['state'] in ('CANCELLED', 'COMPLETED', 'FAILED'):
                raise ValueError('FLOW_RUN_NOT_APPENDABLE')
            self.db.execute('DELETE FROM flow_review_frontier WHERE run_id=?', (run_id,))
            self.db.execute("INSERT INTO flow_review_frontier SELECT run_id,0,seq,id FROM jobs WHERE run_id=? AND role='worker'", (run_id,))
            workers = self.db.execute('SELECT COUNT(*) FROM flow_review_frontier WHERE run_id=? AND level=0', (run_id,)).fetchone()[0]
            if not workers:
                raise ValueError('FLOW_REVIEW_REQUIRES_WORKERS')
            seq = self.db.execute('SELECT COALESCE(MAX(seq),0) FROM jobs WHERE run_id=?', (run_id,)).fetchone()[0]

            def put(key, role, policy, dependencies):
                nonlocal seq
                spec = dict(key=key, role=role, prompt=policy['prompt'],
                            provider=str(policy.get('provider', 'codex')),
                            model=str(policy.get('model', '')),
                            depends_on=[row['key'] for row in dependencies])
                encoded = self._json(spec)
                existing = self.db.execute('SELECT id,key,state,spec FROM jobs WHERE run_id=? AND key=?', (run_id, key)).fetchone()
                if existing:
                    if existing['spec'] != encoded:
                        raise ValueError('FLOW_IDEMPOTENCY_CONFLICT')
                    return dict(existing)
                blocked = any(row['state'] in ('FAILED', 'BLOCKED', 'CANCELLED') for row in dependencies)
                remaining = sum(row['state'] != 'COMPLETED' for row in dependencies)
                state = 'BLOCKED' if blocked else ('WAITING' if remaining else 'READY')
                seq += 1
                identifier = uuid.uuid4().hex
                self.db.execute('''INSERT INTO jobs(id,run_id,seq,key,role,prompt,provider,model,
                    spec,state,remaining) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                    (identifier, run_id, seq, key, role, spec['prompt'], spec['provider'],
                     spec['model'], encoded, state, remaining))
                self.db.executemany('INSERT INTO dependencies(job_id,dependency_id) VALUES(?,?)',
                                    ((identifier, row['id']) for row in dependencies))
                return dict(id=identifier, key=key, state=state)

            level, reviews = 0, 0
            while True:
                position, groups, final = 0, 0, None
                while True:
                    rows = self.db.execute('''SELECT f.position,j.id,j.key,j.state
                        FROM flow_review_frontier f JOIN jobs j ON j.id=f.job_id
                        WHERE f.run_id=? AND f.level=? AND f.position>?
                        ORDER BY f.position LIMIT ?''', (run_id, level, position, width)).fetchall()
                    if not rows:
                        break
                    position = rows[-1]['position']
                    final = put(f'__review__.{level}.{groups}', 'reviewer', reviewer, rows)
                    groups += 1
                    reviews += 1
                    self.db.execute('INSERT INTO flow_review_frontier VALUES(?,?,?,?)',
                                    (run_id, level + 1, groups, final['id']))
                self.db.execute('DELETE FROM flow_review_frontier WHERE run_id=? AND level=?', (run_id, level))
                if groups == 1:
                    break
                level += 1
            merged = put('__integrator__', 'integrator', integrator, [final])
            self.db.execute('DELETE FROM flow_review_frontier WHERE run_id=?', (run_id,))
            return dict(reviewer=final['id'], integrator=merged['id'], reviewers=reviews,
                        levels=level + 1, workers=workers)
        return self._tx(build)

    def commit_plan(self, job_id, lease, result, jobs,
                    reviewer_spec=None, integrator_spec=None):
        """Fence and atomically store one planner page and its generated DAG."""
        if not isinstance(jobs, list):
            raise ValueError('FLOW_PLAN_JOBS_INVALID')
        if (reviewer_spec is None) != (integrator_spec is None):
            raise ValueError('FLOW_PLAN_FINAL_POLICY_REQUIRED')

        def commit():
            job = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if (not job or job['role'] != 'planner' or job['state'] != 'RUNNING'
                    or job['lease'] != lease or job['lease_until'] < time.time()):
                return False
            if jobs:
                self.add_jobs(job['run_id'], jobs)
            if reviewer_spec is not None:
                self.build_review_tree(job['run_id'], reviewer_spec, integrator_spec)
            if not self.complete(job_id, lease, result):
                # A lease expiring during a large tree build must roll back the
                # ENTIRE materialization, rather than leave orphaned work.
                raise _StalePlan()
            return True

        try:
            return self._tx(commit)
        except _StalePlan:
            return False

    def claim(self, run_id, owner, limit=1, lease_s=360):
        if (type(limit) is not int or limit < 0 or type(lease_s) not in (int, float)
                or not math.isfinite(lease_s) or lease_s <= 0):
            raise ValueError('FLOW_CLAIM_LIMIT_INVALID')
        def claim():
            run = self._run(run_id)
            if run['state'] != 'RUNNING':
                return []
            self._settle(run_id)
            if self._run(run_id)['state'] != 'RUNNING':
                return []
            now, cfg = time.time(), run['config']
            parent = None
            if run['parent_id']:
                parent = self._parent(run['parent_id'])
                if parent is None:
                    self.db.execute("UPDATE runs SET state='PAUSED',reason='PARENT_BINDING_MISSING' WHERE id=?", (run_id,))
                    return []
                if now >= parent['expires'] or parent['calls'] >= parent['config']['max_calls']:
                    self.db.execute("UPDATE runs SET state='PAUSED',reason=? WHERE id=?",
                                    ('PARENT_DEADLINE' if now >= parent['expires'] else 'PARENT_CALL_BUDGET', run_id))
                    return []
                # A prior child can have lost its owner before its lease was
                # acknowledged. Fence expired sibling attempts before reusing
                # global capacity; their already spent calls stay spent.
                while True:
                    stale = self.db.execute("""SELECT DISTINCT r.id FROM runs r
                        JOIN jobs j ON j.run_id=r.id WHERE r.parent_id=?
                        AND j.state='RUNNING' AND j.lease_until<? LIMIT ?""",
                        (run['parent_id'], time.time(), RECOVERY_BATCH)).fetchall()
                    if not stale:
                        break
                    for sibling in stale:
                        self.recover(sibling['id'])
                if self._run(run_id)['state'] != 'RUNNING':
                    return []
            if now >= run['expires'] or run['calls'] >= cfg['max_calls']:
                self.db.execute("UPDATE runs SET state='PAUSED',reason=? WHERE id=?",
                                ('DEADLINE' if now >= run['expires'] else 'CALL_BUDGET', run_id))
                return []
            active = self.db.execute("SELECT COUNT(*) FROM jobs WHERE run_id=? AND state='RUNNING'",
                                     (run_id,)).fetchone()[0]
            count = max(0, min(limit, CLAIM_BATCH, cfg['max_inflight'] - active,
                               cfg['max_calls'] - run['calls']))
            if parent is not None:
                parent_active = self.db.execute("""SELECT COUNT(*) FROM jobs j
                    JOIN runs r ON r.id=j.run_id WHERE r.parent_id=? AND j.state='RUNNING'""",
                    (run['parent_id'],)).fetchone()[0]
                count = max(0, min(count, parent['config']['max_inflight'] - parent_active,
                                   parent['config']['max_calls'] - parent['calls']))
            rows = self.db.execute("SELECT * FROM jobs WHERE run_id=? AND state='READY' AND ready_at<=? ORDER BY seq LIMIT ?",
                                   (run_id, now, count)).fetchall()
            claimed = []
            for row in rows:
                lease = uuid.uuid4().hex
                self.db.execute("UPDATE jobs SET state='RUNNING',attempts=attempts+1,lease=?,lease_until=?,owner=? WHERE id=?",
                                (lease, now + lease_s, owner, row['id']))
                item = dict(row)
                item.update(state='RUNNING', attempts=row['attempts'] + 1, lease=lease,
                            lease_until=now + lease_s, owner=owner)
                claimed.append(item)
            self.db.execute('UPDATE runs SET calls=calls+? WHERE id=?', (len(claimed), run_id))
            if parent is not None:
                self.db.execute('UPDATE parents SET calls=calls+? WHERE id=?',
                                (len(claimed), run['parent_id']))
            return claimed
        return self._tx(claim)

    @staticmethod
    def _job(row):
        item = dict(row)
        item['result'] = json.loads(item['result'])
        return item

    def _settle(self, run_id):
        if self.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND state IN ('READY','WAITING','RUNNING') LIMIT 1", (run_id,)).fetchone():
            return
        count = self.db.execute('SELECT COUNT(*) FROM jobs WHERE run_id=?', (run_id,)).fetchone()[0]
        failed = self.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND state IN ('FAILED','BLOCKED') LIMIT 1", (run_id,)).fetchone()
        if count:
            self.db.execute("UPDATE runs SET state=? WHERE id=? AND state IN ('RUNNING','PAUSED','READY')",
                            ('FAILED' if failed else 'COMPLETED', run_id))

    def _block_descendants(self, job_id):
        # SQLite holds the frontier; Python retains one row even for arbitrarily
        # wide graphs. Iteration also avoids recursive CTE/stack depth limits.
        self.db.execute('DELETE FROM flow_block_queue')
        self.db.execute('INSERT INTO flow_block_queue VALUES(?)', (job_id,))
        while True:
            parent = self.db.execute('SELECT id FROM flow_block_queue LIMIT 1').fetchone()
            if not parent:
                break
            self.db.execute('DELETE FROM flow_block_queue WHERE id=?', (parent['id'],))
            self.db.execute("""INSERT OR IGNORE INTO flow_block_queue
                SELECT j.id FROM dependencies d JOIN jobs j ON j.id=d.job_id
                WHERE d.dependency_id=? AND j.state IN ('READY','WAITING')""", (parent['id'],))
            self.db.execute("""UPDATE jobs SET state='BLOCKED',error='DEPENDENCY_FAILED'
                WHERE state IN ('READY','WAITING') AND id IN
                (SELECT job_id FROM dependencies WHERE dependency_id=?)""", (parent['id'],))

    def complete(self, job_id, lease, result):
        encoded = self._json(result)
        if len(encoded.encode('utf-8')) > 65536:
            raise ValueError('FLOW_RESULT_TOO_LARGE')
        def finish():
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row or row['state'] != 'RUNNING' or row['lease'] != lease or row['lease_until'] < time.time():
                return False
            self.db.execute("UPDATE jobs SET state='COMPLETED',result=?,lease='',lease_until=0 WHERE id=?", (encoded, job_id))
            self.db.execute("UPDATE jobs SET remaining=remaining-1 WHERE id IN (SELECT job_id FROM dependencies WHERE dependency_id=?) AND state='WAITING'", (job_id,))
            self.db.execute("UPDATE jobs SET state='READY' WHERE state='WAITING' AND remaining=0 AND id IN (SELECT job_id FROM dependencies WHERE dependency_id=?)", (job_id,))
            self._settle(row['run_id'])
            return True
        return self._tx(finish)

    def fail(self, job_id, lease, error, retryable=False, retry_after_s=0):
        if (type(retry_after_s) not in (int, float) or not math.isfinite(retry_after_s)
                or retry_after_s < 0):
            raise ValueError('FLOW_RETRY_DELAY_INVALID')
        def fail():
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row or row['state'] != 'RUNNING' or row['lease'] != lease or row['lease_until'] < time.time():
                return False
            run = self._run(row['run_id'])
            retry = retryable and row['attempts'] <= run['config']['retries']
            self.db.execute("UPDATE jobs SET state=?,error=?,lease='',lease_until=0,ready_at=? WHERE id=?",
                            ('READY' if retry else 'FAILED', str(error)[:2000], time.time() + max(0, retry_after_s), job_id))
            if not retry:
                self._block_descendants(job_id)
            self._settle(row['run_id'])
            return True
        return self._tx(fail)

    def control(self, run_id, action):
        def control():
            run = self._run(run_id)
            if action == 'cancel' and run['state'] not in ('COMPLETED', 'FAILED', 'CANCELLED'):
                self.db.execute("UPDATE runs SET state='CANCELLED',generation=generation+1,reason='USER_STOP' WHERE id=?", (run_id,))
                self.db.execute("UPDATE jobs SET state='CANCELLED',lease='',lease_until=0 WHERE run_id=? AND state IN ('READY','WAITING','RUNNING')", (run_id,))
            elif action == 'pause' and run['state'] in ('READY', 'RUNNING'):
                self.db.execute("UPDATE runs SET state='PAUSED',reason='USER_PAUSE' WHERE id=?", (run_id,))
            elif action == 'resume' and run['state'] in ('READY', 'PAUSED'):
                self.db.execute("UPDATE runs SET state='RUNNING',reason='' WHERE id=?", (run_id,))
            elif action not in ('pause', 'resume', 'cancel'):
                raise ValueError('FLOW_CONTROL_INVALID')
            return self._run(run_id)
        return self._tx(control)

    def recover(self, run_id):
        def recover():
            cfg = self._run(run_id)['config']
            count, expired_at = 0, time.time()
            while True:
                rows = self.db.execute("SELECT id,attempts FROM jobs WHERE run_id=? AND state='RUNNING' AND lease_until<? ORDER BY seq LIMIT ?", (run_id, expired_at, RECOVERY_BATCH)).fetchall()
                if not rows:
                    break
                for row in rows:
                    state = 'READY' if row['attempts'] <= cfg['retries'] else 'FAILED'
                    self.db.execute("UPDATE jobs SET state=?,lease='',lease_until=0,error='LEASE_EXPIRED' WHERE id=?", (state, row['id']))
                    if state == 'FAILED':
                        self._block_descendants(row['id'])
                count += len(rows)
            self._settle(run_id)
            return count
        return self._tx(recover)

    def snapshot(self, run_id, after=0, limit=50, state=''):
        with self._lock:
            run = self._run(run_id)
            limit = max(1, min(200, int(limit)))
            where = 'run_id=? AND seq>?'
            args = [run_id, int(after or 0)]
            if state:
                where += ' AND state=?'
                args.append(state)
            rows = self.db.execute('SELECT * FROM jobs WHERE ' + where + ' ORDER BY seq LIMIT ?', (*args, limit + 1)).fetchall()
            counts = {s: 0 for s in ('ready', 'waiting', 'running', 'completed', 'failed', 'blocked', 'cancelled')}
            for row in self.db.execute('SELECT state,COUNT(*) AS n FROM jobs WHERE run_id=? GROUP BY state', (run_id,)):
                counts[row['state'].lower()] = row['n']
            counts['total'] = sum(counts.values())
            result_row = self.db.execute("SELECT result FROM jobs WHERE run_id=? AND role='integrator' AND state='COMPLETED' ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
            return dict(run=run, counts=counts, jobs=[self._job(r) for r in rows[:limit]],
                        next_cursor=rows[limit-1]['seq'] if len(rows) > limit else None,
                        transcript=[], result=json.loads(result_row[0]) if result_row else {})

    def dependencies(self, job_id, limit=24):
        with self._lock:
            total = self.db.execute('SELECT COUNT(*) FROM dependencies WHERE job_id=?', (job_id,)).fetchone()[0]
            rows = self.db.execute('SELECT j.* FROM dependencies d JOIN jobs j ON j.id=d.dependency_id WHERE d.job_id=? ORDER BY j.seq LIMIT ?', (job_id, max(1, min(200, int(limit))))).fetchall()
            return dict(jobs=[self._job(r) for r in rows], total=total)

    def job(self, job_id):
        with self._lock:
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            return self._job(row) if row else None

    def runs(self, limit=20):
        with self._lock:
            return [self._run(r[0]) for r in self.db.execute('SELECT id FROM runs ORDER BY created DESC LIMIT ?', (max(1, min(100, limit)),)).fetchall()]

    def close(self):
        with self._lock:
            self.db.close()

    def bind_scope(self, run_id, scope):
        """Private binding from the trusted human approval path only."""
        self._tx(lambda: self.db.execute('UPDATE runs SET scope=? WHERE id=?',
                                        (self._json(scope), run_id)))

    def plan_digest(self, run_id):
        import hashlib
        digest = hashlib.sha256()
        with self._lock:
            for row in self.db.execute('SELECT spec FROM jobs WHERE run_id=? ORDER BY seq', (run_id,)):
                digest.update(row[0].encode('utf-8'))
                digest.update(b'\n')
        return digest.hexdigest()

    def rebudget(self, run_id, changes):
        allowed = {'max_inflight', 'max_calls', 'deadline_s', 'timeout_s', 'retries'}
        if not isinstance(changes, dict) or not changes or set(changes) - allowed:
            raise ValueError('FLOW_BUDGET_INVALID')
        for key, value in changes.items():
            if type(value) is not int or value < (0 if key == 'retries' else 1):
                raise ValueError('FLOW_BUDGET_INVALID')
        def amend():
            run = self._run(run_id)
            if run['parent_id']:
                raise ValueError('FLOW_PARENT_REBUDGET_REQUIRED')
            active = self.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND state='RUNNING' LIMIT 1", (run_id,)).fetchone()
            if run['state'] not in ('READY', 'PAUSED') or active:
                raise ValueError('FLOW_PAUSE_CURRENT_RUN_FIRST')
            config = dict(run['config'], **changes)
            if config['max_calls'] <= run['calls']:
                raise ValueError('FLOW_CALL_BUDGET_ALREADY_SPENT')
            scope = {k: v for k, v in run['scope'].items() if k in ('plan_digest', 'sealed')}
            self.queue_cleanup(run_id, run['scope'])
            self.db.execute("UPDATE runs SET config=?,scope=?,expires=?,state='READY',reason='' WHERE id=?",
                            (self._json(config), self._json(scope), time.time() + config['deadline_s'], run_id))
            return self._run(run_id)
        return self._tx(amend)

    def queue_cleanup(self, run_id, scope):
        receipt = scope.get('receipt') or {}
        if receipt.get('request_capture_sha256') and scope.get('binding'):
            self._tx(lambda: self.db.execute('INSERT OR IGNORE INTO approval_cleanup VALUES(?,?,?)',
                (receipt['request_capture_sha256'], run_id, self._json(scope))))

    def pending_cleanup(self, limit=8):
        with self._lock:
            return [dict(capture=r['capture'], scope=json.loads(r['payload']))
                    for r in self.db.execute('SELECT capture,payload FROM approval_cleanup LIMIT ?', (limit,))]

    def finish_cleanup(self, capture):
        self._tx(lambda: self.db.execute('DELETE FROM approval_cleanup WHERE capture=?', (capture,)))

    def cleanup_pending(self, capture):
        with self._lock:
            return self.db.execute('SELECT 1 FROM approval_cleanup WHERE capture=?', (capture,)).fetchone() is not None
