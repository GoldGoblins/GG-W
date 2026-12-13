"""Private durable FLOW DAG. Total jobs are limited by resources, not a row cap.

Only admission is bounded. Leases fence late replies and SQLite transactions
make multiple claimers share the same call/concurrency budget.
"""
from __future__ import annotations

import json
import hashlib
import re
import math
from pathlib import Path
import sqlite3
import threading
import time
import uuid

CLAIM_BATCH = 256
RECOVERY_BATCH = 256
PAUSE_REASONS = frozenset({'USER_PAUSE', 'AUTHORIZATION_REQUIRED', 'AUTHORIZATION_CHANGED','STALE_TASK_REVISION',
    'DEADLINE', 'CALL_BUDGET', 'PARENT_DEADLINE', 'PARENT_CALL_BUDGET',
    'PROVIDER_LOGIN_REQUIRED', 'RUNTIME_ERROR', 'RUNTIME_CLOSED',
    'HANDOFF_REQUIRED_SOURCE_MISSING','HANDOFF_REQUIRED_SOURCE_REVISION','HANDOFF_REQUIRED_SOURCE_POSITION'})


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

            CREATE TABLE IF NOT EXISTS flow_forks (
              run_id TEXT PRIMARY KEY REFERENCES runs(id),
              source_run_id TEXT NOT NULL REFERENCES runs(id),
              source_plan TEXT NOT NULL, checkpoint TEXT NOT NULL, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS flow_fork_jobs (
              job_id TEXT PRIMARY KEY REFERENCES jobs(id),
              source_job_id TEXT NOT NULL REFERENCES jobs(id),
              retained INTEGER NOT NULL, evidence_run TEXT NOT NULL,
              evidence_job TEXT NOT NULL, evidence_attempt INTEGER NOT NULL,
              result_digest TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS approval_cleanup (
              capture TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL);
        """)
        # Existing standalone FLOW queues remain usable. Migration is serialized
        # with other writers, including simultaneous desktop instances.
        def migrate():
            job_columns = {row['name'] for row in self.db.execute('PRAGMA table_info(jobs)')}
            if 'blocked_by' not in job_columns:
                self.db.execute("ALTER TABLE jobs ADD COLUMN blocked_by TEXT NOT NULL DEFAULT ''")
            edge_columns = {row['name'] for row in self.db.execute('PRAGMA table_info(dependencies)')}
            for column in ('requirement', 'receipt'):
                if column not in edge_columns:
                    self.db.execute("ALTER TABLE dependencies ADD COLUMN " + column + " TEXT NOT NULL DEFAULT '{}'")
            if 'reason' not in edge_columns:
                self.db.execute("ALTER TABLE dependencies ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
            if 'parent_id' not in {row['name'] for row in self.db.execute('PRAGMA table_info(runs)')}:
                self.db.execute("ALTER TABLE runs ADD COLUMN parent_id TEXT NOT NULL DEFAULT ''")
            self.db.execute('CREATE INDEX IF NOT EXISTS flow_parent_runs ON runs(parent_id,id)')
            self.db.execute("""CREATE INDEX IF NOT EXISTS flow_operator_requests ON runs(
                json_extract(scope,'$.operator_client'),json_extract(scope,'$.request_key'))""")
            from backend.flow_conditions import install
            install(self)
        self._tx(migrate)
        try:
            self.db.executescript("\n            BEGIN IMMEDIATE;\n            CREATE TABLE IF NOT EXISTS flow_attempt_identity (\n                job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,\n                lease_fingerprint TEXT NOT NULL, PRIMARY KEY(job_id,attempt));\n            CREATE INDEX IF NOT EXISTS flow_attempt_lookup\n                ON flow_attempt_identity(job_id,lease_fingerprint);\n            CREATE TABLE IF NOT EXISTS flow_events (\n                cursor INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id),\n                job_id TEXT NOT NULL DEFAULT '', attempt INTEGER NOT NULL DEFAULT 0,\n                kind TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',\n                created REAL NOT NULL, blocked_by TEXT NOT NULL DEFAULT '');\n            CREATE INDEX IF NOT EXISTS flow_run_events ON flow_events(run_id,cursor);\n            CREATE INDEX IF NOT EXISTS flow_job_events ON flow_events(job_id,cursor);\n            CREATE TRIGGER IF NOT EXISTS flow_record_run AFTER INSERT ON runs BEGIN\n                INSERT INTO flow_events(run_id,kind,state,created)\n                VALUES(NEW.id,'RUN_CREATED',NEW.state,(julianday('now')-2440587.5)*86400);\n            END;\n            CREATE TRIGGER IF NOT EXISTS flow_record_run_change AFTER UPDATE ON runs\n            WHEN OLD.state<>NEW.state OR OLD.reason<>NEW.reason OR OLD.generation<>NEW.generation\n                 OR OLD.config<>NEW.config OR OLD.scope<>NEW.scope BEGIN\n                INSERT INTO flow_events(run_id,kind,state,reason,created)\n                VALUES(NEW.id,CASE WHEN OLD.state<>NEW.state THEN 'RUN_STATE_CHANGED'\n                    WHEN OLD.config<>NEW.config THEN 'RUN_LIMITS_CHANGED'\n                    WHEN OLD.scope<>NEW.scope THEN 'RUN_SCOPE_CHANGED' ELSE 'RUN_REASON_CHANGED' END,\n                    NEW.state,CASE WHEN length((CASE WHEN instr(NEW.reason,':')>0 THEN substr(NEW.reason,1,instr(NEW.reason,':')-1) ELSE NEW.reason END))<=80 AND ((CASE WHEN instr(NEW.reason,':')>0 THEN substr(NEW.reason,1,instr(NEW.reason,':')-1) ELSE NEW.reason END)='' OR (substr((CASE WHEN instr(NEW.reason,':')>0 THEN substr(NEW.reason,1,instr(NEW.reason,':')-1) ELSE NEW.reason END),1,1) GLOB '[A-Z]' AND (CASE WHEN instr(NEW.reason,':')>0 THEN substr(NEW.reason,1,instr(NEW.reason,':')-1) ELSE NEW.reason END) NOT GLOB '*[^A-Z0-9_]*')) THEN (CASE WHEN instr(NEW.reason,':')>0 THEN substr(NEW.reason,1,instr(NEW.reason,':')-1) ELSE NEW.reason END) ELSE 'DETAIL_AVAILABLE' END,(julianday('now')-2440587.5)*86400);\n            END;\n            CREATE TRIGGER IF NOT EXISTS flow_record_job AFTER INSERT ON jobs BEGIN\n                INSERT INTO flow_events(run_id,job_id,attempt,kind,state,created)\n                VALUES(NEW.run_id,NEW.id,NEW.attempts,'JOB_CREATED',NEW.state,(julianday('now')-2440587.5)*86400);\n            END;\n            CREATE TRIGGER IF NOT EXISTS flow_record_job_change AFTER UPDATE ON jobs\n            WHEN OLD.state<>NEW.state OR OLD.error<>NEW.error OR OLD.attempts<>NEW.attempts BEGIN\n                INSERT INTO flow_events(run_id,job_id,attempt,kind,state,reason,created,blocked_by)\n                VALUES(NEW.run_id,NEW.id,NEW.attempts,\n                    CASE WHEN NEW.attempts>OLD.attempts THEN 'ATTEMPT_STARTED'\n                    WHEN OLD.state='RUNNING' AND NEW.state='READY' AND NEW.error='LEASE_EXPIRED' THEN 'LEASE_RECLAIMED'\n                    WHEN OLD.state='RUNNING' AND NEW.state='READY' THEN 'RETRY_SCHEDULED'\n                    WHEN NEW.state='COMPLETED' AND NEW.attempts=0 THEN 'SOURCE_RETAINED'\n                    WHEN NEW.state='COMPLETED' AND json_valid(NEW.result) AND json_extract(NEW.result,'$.flow_origin.kind')='SOURCE_CACHE_REUSED' THEN 'SOURCE_CACHE_REUSED'\n                    WHEN NEW.state='COMPLETED' THEN 'RESULT_ACCEPTED'\n                    WHEN NEW.state='BLOCKED' THEN 'DEPENDENCY_BLOCKED'\n                    WHEN NEW.state='CANCELLED' THEN 'ATTEMPT_CANCELLED'\n                    WHEN NEW.state='FAILED' THEN 'RESULT_REJECTED' ELSE 'JOB_STATE_CHANGED' END,\n                    NEW.state,CASE WHEN length((CASE WHEN instr(NEW.error,':')>0 THEN substr(NEW.error,1,instr(NEW.error,':')-1) ELSE NEW.error END))<=80 AND ((CASE WHEN instr(NEW.error,':')>0 THEN substr(NEW.error,1,instr(NEW.error,':')-1) ELSE NEW.error END)='' OR (substr((CASE WHEN instr(NEW.error,':')>0 THEN substr(NEW.error,1,instr(NEW.error,':')-1) ELSE NEW.error END),1,1) GLOB '[A-Z]' AND (CASE WHEN instr(NEW.error,':')>0 THEN substr(NEW.error,1,instr(NEW.error,':')-1) ELSE NEW.error END) NOT GLOB '*[^A-Z0-9_]*')) THEN (CASE WHEN instr(NEW.error,':')>0 THEN substr(NEW.error,1,instr(NEW.error,':')-1) ELSE NEW.error END) ELSE 'DETAIL_AVAILABLE' END,(julianday('now')-2440587.5)*86400,NEW.blocked_by);\n            END;\n\n            CREATE TABLE IF NOT EXISTS flow_attempt_outcomes (\n                job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,\n                event_cursor INTEGER NOT NULL UNIQUE REFERENCES flow_events(cursor),\n                body TEXT NOT NULL, PRIMARY KEY(job_id,attempt));\n            COMMIT;\n")
            def migrate_usage():
                if 'usage_body' not in {row['name'] for row in self.db.execute('PRAGMA table_info(flow_attempt_identity)')}:
                    self.db.execute("ALTER TABLE flow_attempt_identity ADD COLUMN usage_body TEXT NOT NULL DEFAULT ''")
            self._tx(migrate_usage)
            self.db.execute('''CREATE TABLE IF NOT EXISTS flow_control_receipts (
                event_cursor INTEGER PRIMARY KEY REFERENCES flow_events(cursor),
                run_id TEXT NOT NULL REFERENCES runs(id), body TEXT NOT NULL)''')
            self.db.execute('CREATE INDEX IF NOT EXISTS flow_control_by_run ON flow_control_receipts(run_id,event_cursor)')
            self.db.execute('''CREATE TABLE IF NOT EXISTS flow_control_decisions (
                decision_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
                body TEXT NOT NULL, duplicate_cursor INTEGER REFERENCES flow_events(cursor))''')
            self.db.execute('''CREATE TABLE IF NOT EXISTS flow_role_io (
                job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,
                body TEXT NOT NULL, PRIMARY KEY(job_id,attempt))''')
            self.db.execute('''CREATE TABLE IF NOT EXISTS flow_handoff_context (
                job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,
                context TEXT NOT NULL, created REAL NOT NULL, metrics TEXT NOT NULL DEFAULT '{}', PRIMARY KEY(job_id,attempt))''')
            if 'metrics' not in {row['name'] for row in self.db.execute('PRAGMA table_info(flow_handoff_context)')}:
                self.db.execute("ALTER TABLE flow_handoff_context ADD COLUMN metrics TEXT NOT NULL DEFAULT '{}'")
            from backend.flow_metrics import install
            install(self)
            from backend.flow_outcomes import install
            install(self)
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            self.db.close()
            raise

    @staticmethod
    def _history_reason(value):
        # History is a status record, never a second raw provider/error log.
        code = str(value or '').split(':', 1)[0]
        return code if not code or re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', code) else 'DETAIL_AVAILABLE'

    def _rejected_ack(self, row, lease, operation):
        if row is None or not isinstance(lease, str) or not 1 <= len(lease) <= 128:
            return
        fingerprint = hashlib.sha256(lease.encode('utf-8')).hexdigest()
        prior = self.db.execute('SELECT attempt FROM flow_attempt_identity WHERE job_id=? AND lease_fingerprint=?',
                                (row['id'], fingerprint)).fetchone()
        # A pre-update active attempt can be recognized without inventing old history.
        attempt = prior['attempt'] if prior else row['attempts'] if row['lease'] == lease else None
        if attempt is None:
            return
        reason = ('OLD_ATTEMPT' if attempt != row['attempts'] else
                  'LEASE_EXPIRED' if row['state']=='RUNNING' and row['lease_until'] < time.time() else
                  'ALREADY_DECIDED' if row['state'] != 'RUNNING' else 'ATTEMPT_NOT_CURRENT')
        # Repeated delivery is observable once and cannot grow an unbounded duplicate log.
        exists = self.db.execute("SELECT 1 FROM flow_events WHERE job_id=? AND attempt=? AND kind=? AND reason=? LIMIT 1",
                                 (row['id'], attempt, operation + '_REJECTED', reason)).fetchone()
        if not exists:
            self.db.execute('INSERT INTO flow_events(run_id,job_id,attempt,kind,state,reason,created) VALUES(?,?,?,?,?,?,?)',
                            (row['run_id'], row['id'], attempt, operation + '_REJECTED', row['state'], reason, time.time()))

    def record_usage(self, job_id, lease, result):
        """One receipt per real attempt, including rejected or late content.

        A late provider report may account for spent tokens, but cannot update
        job state, dependencies, accepted results or another attempt's receipt.
        """
        from backend.flow_providers import usage_receipt
        def record():
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            identity = self.db.execute('SELECT attempt,usage_body FROM flow_attempt_identity WHERE job_id=? AND lease_fingerprint=?',
                (job_id, hashlib.sha256(lease.encode('utf-8')).hexdigest())).fetchone()
            if row is None or identity is None or identity['usage_body']:
                return False
            receipt=usage_receipt(result,row['provider'],row['role']);body=self._json(receipt)
            self.db.execute('UPDATE flow_attempt_identity SET usage_body=? WHERE job_id=? AND attempt=?',
                (body, job_id, identity['attempt']))
            from backend.flow_metrics import record_usage
            record_usage(self,row,receipt)
            self.db.execute('INSERT INTO flow_events(run_id,job_id,attempt,kind,state,created) VALUES(?,?,?,?,?,?)',
                (row['run_id'], job_id, identity['attempt'], 'ATTEMPT_USAGE_RECORDED', row['state'], time.time()))
            return True
        return self._tx(record)

    def attempt_usage(self, job_id, limit=24):
        """Bounded recent receipts; existing paginated events expose full history."""
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError('FLOW_PAGE_INVALID')
        with self._lock:
            if self.db.execute('SELECT 1 FROM jobs WHERE id=?', (job_id,)).fetchone() is None:
                raise ValueError('FLOW_JOB_UNKNOWN')
            count = self.db.execute("SELECT COUNT(*),SUM(CASE WHEN usage_body<>'' THEN 1 ELSE 0 END) FROM flow_attempt_identity WHERE job_id=?", (job_id,)).fetchone()
            total, recorded = count[0], count[1] or 0
            rows = self.db.execute("SELECT attempt,usage_body FROM flow_attempt_identity WHERE job_id=? AND usage_body<>'' ORDER BY attempt DESC LIMIT ?", (job_id, limit)).fetchall()
            return dict(schema='gg.flow-job-usage.v1', recorded_attempts=recorded,
                unreported_attempts=total-recorded, coverage='RECORDED_ATTEMPTS_ONLY',
                recent=[dict(attempt=row['attempt'], **self._usage_body(row['usage_body'])) for row in rows],
                history_truncated=recorded>limit, full_history='events', cost=None, cost_state='UNKNOWN')

    @staticmethod
    def _usage_body(body):
        from backend.flow_providers import validate_usage_receipt
        if not isinstance(body, str) or not body or len(body.encode('utf-8')) > 8192:
            raise ValueError('FLOW_USAGE_INVALID')
        try:
            return validate_usage_receipt(json.loads(body))
        except (ValueError, TypeError, KeyError, RecursionError):
            raise ValueError('FLOW_USAGE_INVALID') from None

    def events(self, run_id, *, job_id='', after=0, limit=24, through=None):
        if (type(after) is not int or not 0 <= after < 2**63
                or type(limit) is not int or not 1 <= limit <= 200
                or (through is not None and (type(through) is not int or not 0 <= through < 2**63))):
            raise ValueError('FLOW_PAGE_INVALID')
        with self._lock:
            self._run(run_id)
            if job_id:
                job = self.db.execute('SELECT run_id FROM jobs WHERE id=?', (job_id,)).fetchone()
                if not job or job['run_id'] != run_id:
                    raise ValueError('FLOW_JOB_UNKNOWN')
            condition = ' AND job_id=?' if job_id else ''
            maximum = self.db.execute('SELECT COALESCE(MAX(cursor),0) FROM flow_events WHERE run_id=?'+condition,
                                     (run_id,job_id) if job_id else (run_id,)).fetchone()[0]
            if through is None:
                through = maximum
            elif through > maximum:
                raise ValueError('FLOW_PAGE_INVALID')
            parameters = (run_id, after, through, job_id, limit+1) if job_id else (run_id, after, through, limit+1)
            rows = self.db.execute('SELECT cursor,run_id,job_id,attempt,kind,state,reason,created,blocked_by, '
                '(SELECT body FROM flow_attempt_outcomes o WHERE o.event_cursor=flow_events.cursor) AS attempt_outcome_body, '
                '(SELECT body FROM flow_tool_observations t WHERE t.event_cursor=flow_events.cursor) AS native_tool_body, '
                "CASE WHEN kind='ATTEMPT_USAGE_RECORDED' THEN (SELECT usage_body FROM flow_attempt_identity a WHERE a.job_id=flow_events.job_id AND a.attempt=flow_events.attempt) END AS attempt_usage_body, CASE WHEN kind='MODEL_PROCESS_STARTED' THEN (SELECT json_extract(body,'$.model_launch') FROM flow_condition_snapshots c WHERE c.job_id=flow_events.job_id AND c.attempt=flow_events.attempt) END AS model_launch_body FROM flow_events "
                'WHERE run_id=? AND cursor>? AND cursor<=?' + condition + ' ORDER BY cursor LIMIT ?', parameters).fetchall()
            events = [self._outcome_event(row) for row in rows[:limit]]
            for event in events:
                control = self.db.execute('SELECT body FROM flow_control_receipts WHERE event_cursor=?',
                                          (event['cursor'],)).fetchone()
                if control:
                    receipt = self._control_body(control['body'])
                    if receipt['run_id']!=run_id or receipt['event_cursor']!=event['cursor']:
                        raise ValueError('FLOW_CONTROL_RECEIPT_INVALID')
                    event['control_receipt'] = receipt
            origin = self.db.execute("SELECT 1 FROM flow_events WHERE run_id=? AND kind='RUN_CREATED' LIMIT 1", (run_id,)).fetchone()
            return dict(schema='gg.flow-events.v1', events=events,
                next_cursor=rows[limit-1]['cursor'] if len(rows)>limit else None,
                truncated=len(rows)>limit, through_cursor=through, history_complete_from_start=bool(origin))

    @staticmethod
    def _review_outcome(value):
        if not isinstance(value, dict) or value.get('verdict') != 'REJECT':
            return None
        from backend.research_workbench import _redact
        redacted, truncated = False, False
        def clean(text, cap):
            nonlocal redacted, truncated
            if not isinstance(text, str):
                truncated = True
                return ''
            if len(text) > 65536:
                text = text[:65536]; truncated = True
            original = text
            text = _redact(text)
            text = re.sub(r"(?i)(--(?:password|passwd|secret|token|api[_-]?key)\s+)(?:\"[^\"]*\"|'[^']*'|\S+)", r"\1[REDACTED]", text)
            text = re.sub(r'(?i)\b(?:bearer|basic)\s+\S+', '[REDACTED]', text)
            text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]', ' ', text)
            redacted = redacted or text != original
            encoded = text.encode('utf-8')
            if len(encoded) > cap:
                text = encoded[:cap].decode('utf-8','ignore'); truncated = True
            return text
        summary = clean(value.get('summary', ''), 1024)
        findings = value.get('findings', [])
        if not isinstance(findings, list):
            findings = []; truncated = True
        if len(findings)>6: truncated = True
        if any(not isinstance(item,str) for item in findings[:6]): truncated = True
        findings = [clean(item,384) for item in findings[:6] if isinstance(item,str)]
        out = dict(schema='gg.flow-attempt-outcome.v1',verdict='REJECT',summary=summary,
            findings=findings,redacted=redacted,truncated=truncated,
            provenance='UNTRUSTED_REVIEW_OUTPUT',action_authority='NONE')
        recommendation = value.get('recommendation')
        if isinstance(recommendation, dict):
            conditions = recommendation.get('conditions', [])
            if not isinstance(conditions, list): conditions = []; truncated = True
            if any(not isinstance(item,str) for item in conditions[:4]):truncated=True
            out['recommendation'] = dict(reason=clean(recommendation.get('reason', ''), 512),
                conditions=[clean(item, 192) for item in conditions[:4] if isinstance(item, str)],
                stop_when=clean(recommendation.get('stop_when', ''), 384),
                effect='INFORMATION_ONLY', action_authority='NONE')
            out['redacted'], out['truncated'] = redacted, truncated or len(conditions)>4
        while len(FlowStore._json(out).encode('utf-8'))>4096:
            out['truncated'] = True
            if out.get('recommendation'):out.pop('recommendation')
            elif out['findings']:out['findings'].pop()
            else:out['summary']=out['summary'][:len(out['summary'])//2]
        return out

    @staticmethod
    def _outcome_event(row):
        event = dict(row)
        native=event.pop('native_tool_body',None)
        if native:
            from backend.flow_outcomes import validate_tool
            event['native_tool']=validate_tool(json.loads(native))
        launch = event.pop('model_launch_body', None)
        if launch is not None:
            from backend.flow_conditions import validated_launch
            event['model_launch']=validated_launch(json.loads(launch))
        usage = event.pop('attempt_usage_body', None)
        if usage is not None:
            event['attempt_usage'] = FlowStore._usage_body(usage)
        body = event.pop('attempt_outcome_body', None)
        if body is None:return event
        if not isinstance(body,str) or len(body.encode('utf-8'))>4096:raise ValueError('FLOW_OUTCOME_INVALID')
        value = json.loads(body)
        keys = {'schema','verdict','summary','findings','redacted','truncated','provenance','action_authority'}
        if (not isinstance(value,dict) or set(value) not in (keys, keys | {'recommendation'})
                or value['schema']!='gg.flow-attempt-outcome.v1' or value['verdict']!='REJECT'
                or value['provenance']!='UNTRUSTED_REVIEW_OUTPUT' or value['action_authority']!='NONE'
                or type(value['redacted']) is not bool or type(value['truncated']) is not bool
                or not isinstance(value['summary'],str) or len(value['summary'].encode('utf-8'))>1024
                or not isinstance(value['findings'],list) or len(value['findings'])>6
                or any(not isinstance(item,str) or len(item.encode('utf-8'))>384 for item in value['findings'])):
            raise ValueError('FLOW_OUTCOME_INVALID')
        if 'recommendation' in value:
            item = value['recommendation']
            if (not isinstance(item, dict) or set(item) != {'reason','conditions','stop_when','effect','action_authority'}
                    or item['effect'] != 'INFORMATION_ONLY' or item['action_authority'] != 'NONE'
                    or not isinstance(item['reason'], str) or len(item['reason'].encode('utf-8'))>512
                    or not isinstance(item['stop_when'], str) or len(item['stop_when'].encode('utf-8'))>384
                    or not isinstance(item['conditions'], list) or len(item['conditions'])>4
                    or any(not isinstance(text, str) or len(text.encode('utf-8'))>192 for text in item['conditions'])):
                raise ValueError('FLOW_OUTCOME_INVALID')
        event['attempt_outcome']=value
        return event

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

    def fork_checkpoint(self, run_id):
        """Fingerprint saved rows, never a claim about current source-input versions."""
        import hashlib
        with self._lock:
            run = self._run(run_id)
            if run['state'] == 'RUNNING' or self.db.execute(
                    "SELECT 1 FROM jobs WHERE run_id=? AND state='RUNNING' LIMIT 1", (run_id,)).fetchone():
                raise ValueError('FLOW_FORK_SOURCE_BUSY')
            if self.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND role='planner' AND state<>'COMPLETED' LIMIT 1", (run_id,)).fetchone():
                raise ValueError('FLOW_FORK_PLAN_INCOMPLETE')
            count = self.db.execute("SELECT COUNT(*) FROM jobs WHERE run_id=? AND role='worker'", (run_id,)).fetchone()[0]
            if not count:
                raise ValueError('FLOW_FORK_SOURCE_EMPTY')
            digest = hashlib.sha256()
            digest.update(self._json({key: run[key] for key in
                ('id', 'request', 'state', 'generation', 'calls')}).encode('utf-8'))
            for row in self.db.execute('SELECT id,seq,spec,state,attempts,result,error FROM jobs WHERE run_id=? ORDER BY seq', (run_id,)):
                digest.update(self._json(dict(row)).encode('utf-8')); digest.update(b'\n')
            for row in self.db.execute('SELECT d.* FROM dependencies d JOIN jobs j ON j.id=d.job_id WHERE j.run_id=? ORDER BY j.seq,d.dependency_id', (run_id,)):
                digest.update(self._json(dict(row)).encode('utf-8')); digest.update(b'\n')
            return dict(source_run=run_id, source_plan=self.plan_digest(run_id),
                        checkpoint=digest.hexdigest(), workers=count)

    def fork_origin(self, run_id):
        with self._lock:
            row = self.db.execute('SELECT * FROM flow_forks WHERE run_id=?', (run_id,)).fetchone()
            if row is None:
                return {}
            return dict(kind='FORK', source_run=row['source_run_id'], source_plan=row['source_plan'],
                        checkpoint=row['checkpoint'], created=row['created'],
                        result_policy='SOURCE_RETAINED_WORKER_DATA', cache_policy='NONE',
                        input_versions='UNVERIFIED', fresh_review_required=True)

    def result_origin(self, job_id):
        with self._lock:
            row = self.db.execute('SELECT f.*,j.run_id FROM flow_fork_jobs f JOIN jobs j ON j.id=f.job_id WHERE f.job_id=?', (job_id,)).fetchone()
            if row is None or not row['retained']:
                return dict(kind='CURRENT_RUN')
            origin = self.fork_origin(row['run_id'])
            return dict(kind='SOURCE_RETAINED', source_run=origin['source_run'],
                        source_job=row['source_job_id'], checkpoint=origin['checkpoint'],
                        evidence_run=row['evidence_run'], evidence_job=row['evidence_job'],
                        evidence_attempt=row['evidence_attempt'], result_digest=row['result_digest'],
                        cache_policy='NONE', input_versions='UNVERIFIED', new_effect=False)

    def fork_run(self, source_run, checkpoint, config):
        """Create an unapproved READY draft from saved workers, with fresh review later.

        Configuration is an explicit new proposal, never copied source authority.
        Source reviewers/integrators and unmaterialized planning are not reused.
        """
        import hashlib
        allowed = {'roles', 'workspace', 'pipeline', 'max_inflight', 'max_calls',
                   'deadline_s', 'timeout_s', 'retries', 'reasoning'}
        if not isinstance(config, dict) or set(config)-allowed:
            raise ValueError('FLOW_CONFIGURATION_INVALID')
        if not isinstance(checkpoint, str) or len(checkpoint) != 64:
            raise ValueError('FLOW_FORK_CHECKPOINT_CHANGED')
        def clone():
            saved = self.fork_checkpoint(source_run)
            if saved['checkpoint'] != checkpoint:
                raise ValueError('FLOW_FORK_CHECKPOINT_CHANGED')
            source = self._run(source_run)
            target = self.create_run(source['request'], dict(config, pipeline=False), {})
            self.db.execute('INSERT INTO flow_forks VALUES(?,?,?,?,?)',
                (target, source_run, saved['source_plan'], checkpoint, time.time()))
            for row in self.db.execute("SELECT * FROM jobs WHERE run_id=? AND role='worker' ORDER BY seq", (source_run,)):
                spec = json.loads(row['spec'])
                kept = []
                for key in spec.get('depends_on', []):
                    dependency = self.db.execute('SELECT role,state FROM jobs WHERE run_id=? AND key=?', (source_run,key)).fetchone()
                    if dependency is None:
                        raise ValueError('FLOW_FORK_SOURCE_INCONSISTENT')
                    if dependency['role'] == 'worker':
                        kept.append(key)
                    elif dependency['role'] != 'planner' or dependency['state'] != 'COMPLETED' or key in spec.get('prerequisites', {}):
                        raise ValueError('FLOW_FORK_UNSUPPORTED_DEPENDENCY')
                spec['depends_on'] = kept
                job_id = self.add_jobs(target, [spec])[0]
                retained = row['state'] == 'COMPLETED'
                prior = self.result_origin(row['id'])
                if retained:
                    target_job = self.job(job_id)
                    if target_job['state'] != 'READY':
                        raise ValueError('FLOW_FORK_SOURCE_INCONSISTENT')
                    self.db.execute("UPDATE jobs SET state='COMPLETED',result=?,remaining=0 WHERE id=?", (row['result'],job_id))
                self.db.execute('INSERT INTO flow_fork_jobs VALUES(?,?,?,?,?,?,?)',
                    (job_id,row['id'],int(retained),prior.get('evidence_run',source_run),
                     prior.get('evidence_job',row['id']),prior.get('evidence_attempt',row['attempts']),
                     hashlib.sha256(row['result'].encode('utf-8')).hexdigest() if retained else ''))
                if retained:
                    from backend.flow_metrics import refresh_node
                    refresh_node(self,job_id)
            # This is the existing unapproved preparation state, not executable authority.
            scope = dict(plan_digest=self.plan_digest(target), fork_checkpoint=checkpoint)
            for key in ('work_report','outcome_contract'):
                if key in source['scope']:scope[key]=source['scope'][key]
            self.db.execute("UPDATE runs SET reason='FORK_DRAFT',scope=? WHERE id=?", (self._json(scope),target))
            return target
        return self._tx(clone)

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

    @staticmethod
    def _metadata(item, dependencies):
        """Plan data only: stage labels never authorize an action."""
        out = {}
        if 'handoff_contract' in item:
            from backend.flow_handoff import validate
            if 'analysis_inputs' in item or 'response_contract' in item:raise ValueError('HANDOFF_CONTRACT_INVALID')
            out['handoff_contract']=validate(item['handoff_contract'],item.get('role','worker'))
            if 'role_contract' not in item:
                out['role_contract']=dict(schema='gg.flow-role-contract.v1',mode='READ_ONLY',input_files=[],output_files=[])
        if 'role_contract' in item:
            from backend.flow_role_inputs import validate
            if 'analysis_inputs' in item:raise ValueError('FLOW_ROLE_CONTRACT_INVALID')
            out['role_contract']=validate(item['role_contract'],item.get('role','worker'))
            if out['role_contract']['mode']=='CANDIDATE_WRITER' and 'response_contract' in item:
                raise ValueError('FLOW_ROLE_CONTRACT_INVALID')
        if 'response_contract' in item:
            from backend.flow_response_contracts import validate
            if 'analysis_inputs' in item:raise ValueError('FLOW_RESPONSE_CONTRACT_INVALID')
            out['response_contract']=validate(item['response_contract'],role=item.get('role','worker'))
        if 'analysis_inputs' in item:
            from backend.flow_selected_analysis import validate
            out['analysis_inputs'] = validate(item['analysis_inputs'], role=item.get('role', 'worker'),
                stage=item.get('stage', 'analysis'))
        if 'stage' in item:
            if item['stage'] not in ('collection', 'analysis', 'decision', 'action', 'verification'):
                raise ValueError('FLOW_STAGE_INVALID')
            out['stage'] = item['stage']
        if 'prerequisites' in item:
            contracts = item['prerequisites']
            if not isinstance(contracts, dict) or set(contracts) - set(dependencies):
                raise ValueError('FLOW_PREREQUISITE_INVALID')
            normalized = {}
            for key, contract in contracts.items():
                if (not isinstance(contract, dict) or set(contract) - {'description', 'fields', 'verdict'}
                        or not isinstance(contract.get('description', ''), str)
                        or len(contract.get('description', '')) > 1000):
                    raise ValueError('FLOW_PREREQUISITE_INVALID')
                fields = contract.get('fields', [])
                if (not isinstance(fields, list) or len(fields) > 24
                        or any(not isinstance(path, str) or not path or len(path) > 200
                               or any(not part for part in path.split('.')) for path in fields)
                        or contract.get('verdict', '') not in ('', 'APPROVE')):
                    raise ValueError('FLOW_PREREQUISITE_INVALID')
                normalized[key] = dict(description=contract.get('description', ''),
                                       fields=list(dict.fromkeys(fields)), verdict=contract.get('verdict', ''))
            out['prerequisites'] = normalized
        return out

    @staticmethod
    def _requirement(spec, dependency):
        explicit = spec.get('prerequisites', {}).get(dependency['key'], {})
        return dict(description=explicit.get('description') or 'Resultat från ' + dependency['key'],
                    fields=list(dict.fromkeys(['output', *explicit.get('fields', [])])),
                    verdict='APPROVE' if dependency['role'] == 'reviewer' else explicit.get('verdict', ''))

    @staticmethod
    def _assessment(dependency, requirement):
        from backend.flow_metrics import observed
        with observed('verification','backend.flow_store.FlowStore._assessment'):
            return FlowStore._assessment_data(dependency,requirement)

    @staticmethod
    def _assessment_data(dependency, requirement):
        state = dependency['state']
        reason = ''
        if state != 'COMPLETED':
            reason = dependency['error'] or ('PREREQUISITE_FAILED' if state in ('FAILED', 'BLOCKED', 'CANCELLED') else 'PREREQUISITE_PENDING')
        else:
            result = dependency['result']
            for path in requirement.get('fields', []):
                value = result
                for part in path.split('.'):
                    value = value.get(part) if isinstance(value, dict) else None
                if value is None:
                    reason = 'REQUIRED_FIELD_MISSING:' + path
                    break
            if not reason and requirement.get('verdict'):
                output = result.get('output', {}) if isinstance(result, dict) else {}
                if isinstance(output, str):
                    try:
                        output = json.loads(output)
                    except ValueError:
                        output = {}
                if not isinstance(output, dict) or output.get('verdict') != requirement['verdict']:
                    reason = 'REVIEW_APPROVAL_REQUIRED'
        return dict(state='SATISFIED' if not reason else ('WAITING' if state in ('READY', 'WAITING', 'RUNNING') else 'REJECTED'),
                    reason=reason, evidence_job=dependency['id'], attempt=dependency['attempts'])

    def _insert_edge(self, job_id, spec, dependency_id):
        dependency = self._job(self.db.execute('SELECT * FROM jobs WHERE id=?', (dependency_id,)).fetchone())
        requirement = self._requirement(spec, dependency)
        receipt = self._assessment(dependency, requirement)
        rejected = receipt['state'] == 'REJECTED'
        self.db.execute('INSERT INTO dependencies(job_id,dependency_id,requirement,receipt,reason) VALUES(?,?,?,?,?)',
                        (job_id, dependency_id, self._json(requirement), self._json(receipt), receipt['reason'] if rejected else ''))
        if rejected:
            self.db.execute("UPDATE jobs SET state='BLOCKED',error='DEPENDENCY_FAILED',blocked_by=? WHERE id=? AND blocked_by=''",
                            (dependency_id, job_id))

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
                              model=str(item.get('model', '')), depends_on=deps,
                              **self._metadata(item, deps)))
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
                previous=self._run(run_id)['scope']
                metadata={key:previous[key] for key in ('work_report','outcome_contract','revision_origin','operator_client','retired_by_revision') if key in previous}
                self.db.execute('UPDATE runs SET scope=? WHERE id=?',(self._json(metadata),run_id))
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
                    for dependency in dependencies:
                        self._insert_edge(identifier, spec, dependency['id'])
                    resolved[spec['key']] = dict(id=identifier, state=self.db.execute(
                        'SELECT state FROM jobs WHERE id=?', (identifier,)).fetchone()['state'])
                    del pending[spec['key']]
            return [resolved[s['key']]['id'] for s in specs]
        return self._tx(insert)

    def _run(self, run_id):
        row = self.db.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()
        if row is None:
            raise ValueError('FLOW_RUN_UNKNOWN')
        result = dict(row)
        result['config'], result['scope'] = json.loads(row['config']), json.loads(row['scope'])
        result['fork'] = self.fork_origin(run_id)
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
                spec.update(self._metadata(dict(policy,role=role),spec['depends_on']))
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
                for dependency in dependencies:
                    self._insert_edge(identifier, spec, dependency['id'])
                state = self.db.execute('SELECT state FROM jobs WHERE id=?', (identifier,)).fetchone()['state']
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
            from backend.flow_metrics import prepare_workload
            prepare_workload(self,run_id)
            return dict(reviewer=final['id'], integrator=merged['id'], reviewers=reviews,
                        levels=level + 1, workers=workers)
        return self._tx(build)

    def commit_plan(self, job_id, lease, result, jobs,
                    reviewer_spec=None, integrator_spec=None, *, expected_run=None):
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
            if not self._ack_run_current(job, expected_run):
                return False
            if jobs:
                self.add_jobs(job['run_id'], jobs)
            if reviewer_spec is not None:
                self.build_review_tree(job['run_id'], reviewer_spec, integrator_spec)
            if not self.complete(job_id, lease, result, expected_run=expected_run):
                # A lease expiring during a large tree build must roll back the
                # ENTIRE materialization, rather than leave orphaned work.
                raise _StalePlan()
            return True

        try:
            return self._tx(commit)
        except _StalePlan:
            if expected_run is not None:
                # Generated jobs and their dependency changes were rolled back.
                # Recheck the stop fence after rollback. A change rolled back
                # with this transaction is no longer current; an independently
                # committed change must still stop this old acknowledgement.
                def fence():
                    row=self.db.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
                    if row and row['state']=='RUNNING' and row['lease']==lease:
                        self._ack_run_current(row,expected_run)
                self._tx(fence)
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
                selected_spec = json.loads(item['spec'])
                if 'analysis_inputs' in selected_spec:
                    item['analysis_inputs'] = selected_spec['analysis_inputs']
                    item['stage'] = selected_spec.get('stage', 'analysis')
                if 'response_contract' in selected_spec:item['response_contract']=selected_spec['response_contract']
                if 'handoff_contract' in selected_spec:item['handoff_contract']=selected_spec['handoff_contract']
                if 'role_contract' in selected_spec:item['role_contract']=selected_spec['role_contract']
                item.update(state='RUNNING', attempts=row['attempts'] + 1, lease=lease,
                            lease_until=now + lease_s, owner=owner)
                self.db.execute('INSERT INTO flow_attempt_identity(job_id,attempt,lease_fingerprint) VALUES(?,?,?)',
                                (row['id'], item['attempts'], hashlib.sha256(lease.encode('utf-8')).hexdigest()))
                claimed.append(item)
            self.db.execute('UPDATE runs SET calls=calls+? WHERE id=?', (len(claimed), run_id))
            if claimed:
                self.db.execute('''INSERT INTO flow_metric_capacity VALUES(?,?) ON CONFLICT(run_id)
                    DO UPDATE SET peak_leases=MAX(peak_leases,excluded.peak_leases)''',(run_id,active+len(claimed)))
            if parent is not None:
                self.db.execute('UPDATE parents SET calls=calls+? WHERE id=?',
                                (len(claimed), run['parent_id']))
            return claimed
        return self._tx(claim)

    @staticmethod
    def _job(row):
        item = dict(row)
        item['result'] = json.loads(item['result'])
        spec = json.loads(item['spec'])
        if 'analysis_inputs' in spec: item['analysis_inputs'] = spec['analysis_inputs']
        if 'response_contract' in spec:item['response_contract']=spec['response_contract']
        if 'handoff_contract' in spec:item['handoff_contract']=spec['handoff_contract']
        if 'role_contract' in spec:item['role_contract']=spec['role_contract']
        item['stage'] = spec.get('stage') or {'planner': 'decision', 'reviewer': 'verification', 'integrator': 'decision'}.get(item['role'], 'analysis')
        item['receipt'] = dict(job_id=item['id'], stage=item['stage'], state=item['state'],
                               attempt=item['attempts'], evidence_job=item['id'])
        return item

    def _settle(self, run_id):
        if self.db.execute("SELECT 1 FROM jobs WHERE run_id=? AND state IN ('READY','WAITING','RUNNING') LIMIT 1", (run_id,)).fetchone():
            return
        # Retained worker data cannot finish an unprepared fork before fresh review.
        # Use durable origin and real hierarchy, not a mutable scope label.
        if self.db.execute("""SELECT 1 FROM flow_forks f WHERE f.run_id=? AND
                (SELECT COUNT(DISTINCT j.role) FROM jobs j WHERE j.run_id=f.run_id
                 AND j.role IN ('reviewer','integrator') AND NOT EXISTS
                 (SELECT 1 FROM flow_fork_jobs origin WHERE origin.job_id=j.id))<2""",
                (run_id,)).fetchone():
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
            self.db.execute("""UPDATE jobs SET state='BLOCKED',error='DEPENDENCY_FAILED',blocked_by=?
                WHERE state IN ('READY','WAITING') AND id IN
                (SELECT job_id FROM dependencies WHERE dependency_id=?)""", (parent['id'], parent['id']))

    def _ack_run_current(self, row, expected_run):
        """Called only inside the same writer transaction as the acknowledgement.

        Runtime acknowledgements supply their immutable dispatch snapshot. An
        external writer cannot change its task between this comparison and the
        result/dependency/plan mutation: BEGIN IMMEDIATE owns that boundary.
        Standalone low-level Store users may omit the runtime snapshot.
        """
        if expected_run is None:return True
        if not isinstance(expected_run,dict) or expected_run.get('id')!=row['run_id']:
            raise ValueError('FLOW_ACK_CONTEXT_INVALID')
        keys=('generation','request','config','scope','expires')
        if any(key not in expected_run for key in keys):raise ValueError('FLOW_ACK_CONTEXT_INVALID')
        run=self._run(row['run_id'])
        if (run['state'] not in ('COMPLETED','FAILED','CANCELLED') and
                all(run[key]==expected_run[key] for key in keys)):
            return True
        if run['state'] not in ('COMPLETED','FAILED','CANCELLED'):
            retry=row['attempts']<=run['config']['retries']
            self.db.execute("UPDATE jobs SET state=?,error='AUTHORIZATION_CHANGED',lease='',lease_until=0,ready_at=? WHERE id=?",
                ('READY' if retry else 'FAILED',time.time(),row['id']))
            if not retry:self._block_descendants(row['id'])
            # Do not settle this stopped run into COMPLETED/FAILED. Revalidation
            # is required before any continuation; prior accepted data is kept.
            self.control(row['run_id'],'pause',reason='AUTHORIZATION_CHANGED')
            from backend.flow_metrics import refresh_node
            refresh_node(self,row['id'])
        return False

    def complete(self, job_id, lease, result, *, expected_run=None):
        encoded = self._json(result)
        if len(encoded.encode('utf-8')) > 65536:
            raise ValueError('FLOW_RESULT_TOO_LARGE')
        def finish():
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row or row['state'] != 'RUNNING' or row['lease'] != lease or row['lease_until'] < time.time():
                self._rejected_ack(row, lease, 'COMPLETE')
                return False
            if not self._ack_run_current(row, expected_run):
                return False
            body=result
            contract=json.loads(row['spec']).get('response_contract')
            if contract is not None:
                from backend.flow_response_contracts import check
                from backend.flow_metrics import observed
                with observed('verification','backend.flow_response_contracts.check'):
                    body=dict(result,response_validation=check(contract,result.get('output') if isinstance(result,dict) else None))
            if 'handoff_contract' in json.loads(row['spec']):
                from backend.flow_handoff import complete_receipt
                from backend.flow_metrics import observed
                with observed('verification','backend.flow_handoff.complete_receipt'):
                    body=dict(body,handoff_receipt=complete_receipt(self,self._job(row),self._run(row['run_id']),body))
            encoded_body=self._json(body)
            if len(encoded_body.encode('utf-8'))>65536:raise ValueError('FLOW_RESULT_TOO_LARGE')
            self.db.execute("UPDATE jobs SET state='COMPLETED',result=?,lease='',lease_until=0 WHERE id=?", (encoded_body, job_id))
            dependency = self._job(self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone())
            # Stream outgoing edges: a wide fan-out does not become a Python list.
            for edge in self.db.execute('SELECT job_id,requirement FROM dependencies WHERE dependency_id=?', (job_id,)):
                receipt = self._assessment(dependency, json.loads(edge['requirement']))
                rejected = receipt['state'] == 'REJECTED'
                self.db.execute('UPDATE dependencies SET receipt=?,reason=? WHERE job_id=? AND dependency_id=?',
                                (self._json(receipt), receipt['reason'] if rejected else '', edge['job_id'], job_id))
                if rejected:
                    self.db.execute("UPDATE jobs SET state='BLOCKED',error='DEPENDENCY_FAILED',blocked_by=? WHERE id=? AND state='WAITING'",
                                    (job_id, edge['job_id']))
                    self._block_descendants(edge['job_id'])
                else:
                    self.db.execute("UPDATE jobs SET remaining=remaining-1 WHERE id=? AND state='WAITING'", (edge['job_id'],))
                    self.db.execute("UPDATE jobs SET state='READY' WHERE id=? AND state='WAITING' AND remaining=0", (edge['job_id'],))
            from backend.flow_metrics import refresh_node
            refresh_node(self,job_id)
            self._settle(row['run_id'])
            return True
        return self._tx(finish)

    def fail(self, job_id, lease, error, retryable=False, retry_after_s=0, *, outcome=None, expected_run=None):
        if (type(retry_after_s) not in (int, float) or not math.isfinite(retry_after_s)
                or retry_after_s < 0):
            raise ValueError('FLOW_RETRY_DELAY_INVALID')
        def fail():
            row = self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row or row['state'] != 'RUNNING' or row['lease'] != lease or row['lease_until'] < time.time():
                self._rejected_ack(row, lease, 'FAIL')
                return False
            if not self._ack_run_current(row, expected_run):
                return False
            run = self._run(row['run_id'])
            retry = retryable and row['attempts'] <= run['config']['retries']
            self.db.execute("UPDATE jobs SET state=?,error=?,lease='',lease_until=0,ready_at=? WHERE id=?",
                            ('READY' if retry else 'FAILED', str(error)[:2000], time.time() + max(0, retry_after_s), job_id))
            # Failure state, event and selected public rationale commit together.
            review = self._review_outcome(outcome) if row['role']=='reviewer' else None
            if review is not None:
                event = self.db.execute("SELECT cursor FROM flow_events WHERE job_id=? AND attempt=? AND kind IN ('RESULT_REJECTED','RETRY_SCHEDULED') ORDER BY cursor DESC LIMIT 1",
                                        (job_id,row['attempts'])).fetchone()
                if event is None:raise ValueError('FLOW_OUTCOME_EVENT_REQUIRED')
                self.db.execute('INSERT INTO flow_attempt_outcomes(job_id,attempt,event_cursor,body) VALUES(?,?,?,?)',
                                (job_id,row['attempts'],event['cursor'],self._json(review)))
            if not retry:
                self._block_descendants(job_id)
            from backend.flow_metrics import refresh_node
            refresh_node(self,job_id)
            self._settle(row['run_id'])
            return True
        return self._tx(fail)

    def control(self, run_id, action, *, reason=None, decision_file=None):
        if action not in ('pause', 'resume', 'cancel') or (reason is not None and
                (action != 'pause' or not isinstance(reason,str) or reason not in PAUSE_REASONS)) or (
                decision_file is not None and action not in ('pause','cancel')):
            raise ValueError('FLOW_CONTROL_INVALID')
        def control():
            run = self._run(run_id)
            decision_bundle=None
            if decision_file is not None:
                from backend.flow_decisions import begin_control
                decision_bundle,delivery=begin_control(self,run,action,decision_file)
                if delivery is not None:return dict(run,decision_delivery=delivery)
            before_counts = self._control_counts(run_id)
            if action == 'cancel' and run['state'] not in ('COMPLETED', 'FAILED', 'CANCELLED'):
                self.db.execute("UPDATE runs SET state='CANCELLED',generation=generation+1,reason='USER_STOP' WHERE id=?", (run_id,))
                self.db.execute("UPDATE jobs SET state='CANCELLED',lease='',lease_until=0 WHERE run_id=? AND state IN ('READY','WAITING','RUNNING')", (run_id,))
                from backend.flow_metrics import refresh_node
                for stopped in self.db.execute("SELECT id FROM jobs WHERE run_id=? AND state='CANCELLED' AND attempts>0",(run_id,)):
                    refresh_node(self,stopped['id'])
            elif action == 'pause' and (run['state'] in ('READY', 'RUNNING') or
                    (run['state']=='PAUSED' and reason is not None)):
                self.db.execute("UPDATE runs SET state='PAUSED',reason=? WHERE id=?", (reason or 'USER_PAUSE',run_id))
            elif action == 'resume' and run['state'] in ('READY', 'PAUSED'):
                self.db.execute("UPDATE runs SET state='RUNNING',reason='' WHERE id=?", (run_id,))
            elif action not in ('pause', 'resume', 'cancel'):
                raise ValueError('FLOW_CONTROL_INVALID')
            current = self._run(run_id)
            receipt=None
            # A control decision observes only this durable state transaction;
            # it never claims provider shutdown or an external effect.
            if (current['state'],current['reason'],current['generation']) != (run['state'],run['reason'],run['generation']):
                event = self.db.execute("INSERT INTO flow_events(run_id,kind,state,reason,created) VALUES(?,'CONTROL_OBSERVED',?,?,?)",
                    (run_id,current['state'],self._history_reason(current['reason']),time.time()))
                receipt = dict(schema='gg.flow-control-receipt.v1', run_id=run_id,
                    event_cursor=event.lastrowid, action=action, reason=self._history_reason(current['reason']),
                    before=dict(state=run['state'],generation=run['generation'],counts=before_counts),
                    observed=dict(state=current['state'],generation=current['generation'],counts=self._control_counts(run_id)),
                    jobs_added=0, provider_dispatch=False, external_effect='NOT_OBSERVED',
                    record_source='FLOW_STORE_CONTROL_TRANSACTION', action_authority='NONE')
                self.db.execute('INSERT INTO flow_control_receipts VALUES(?,?,?)',
                    (event.lastrowid,run_id,self._json(receipt)))
            if decision_bundle is not None:
                from backend.flow_decisions import finish_control
                current['decision_delivery']=finish_control(self,current,decision_bundle,receipt)
            return current
        return self._tx(control)

    def _control_counts(self, run_id):
        rows = self.db.execute('SELECT state,COUNT(*) AS n FROM jobs WHERE run_id=? GROUP BY state',(run_id,))
        counts = {row['state'].lower():row['n'] for row in rows}
        counts['total'] = sum(counts.values())
        return counts

    @staticmethod
    def _control_body(body):
        try:
            item = json.loads(body)
            keys = {'schema','run_id','event_cursor','action','reason','before','observed','jobs_added',
                'provider_dispatch','external_effect','record_source','action_authority'}
            if (not isinstance(item,dict) or set(item)!=keys or item['schema']!='gg.flow-control-receipt.v1'
                    or item['action'] not in ('pause','resume','cancel') or item['jobs_added']!=0
                    or type(item['jobs_added']) is not int or type(item['event_cursor']) is not int or item['event_cursor']<1
                    or not isinstance(item['run_id'],str) or not item['run_id'] or len(item['run_id'])>128
                    or not isinstance(item['reason'],str) or item['reason']!=FlowStore._history_reason(item['reason'])
                    or item['provider_dispatch'] is not False or item['external_effect']!='NOT_OBSERVED'
                    or item['record_source']!='FLOW_STORE_CONTROL_TRANSACTION' or item['action_authority']!='NONE'):
                raise ValueError()
            for key in ('before','observed'):
                state=item[key]
                if (not isinstance(state,dict) or set(state)!={'state','generation','counts'}
                        or state['state'] not in ('READY','RUNNING','PAUSED','FAILED','COMPLETED','CANCELLED')
                        or type(state['generation']) is not int or state['generation']<0
                        or not isinstance(state['counts'],dict)
                        or set(state['counts'])-{'ready','waiting','running','completed','failed','blocked','cancelled','total'}
                        or any(type(n) is not int or n<0 for n in state['counts'].values())
                        or state['counts'].get('total')!=sum(n for k,n in state['counts'].items() if k!='total')):
                    raise ValueError()
            if item['before']['counts']['total']!=item['observed']['counts']['total']:
                raise ValueError()
            return item
        except (ValueError,TypeError,KeyError):
            raise ValueError('FLOW_CONTROL_RECEIPT_INVALID') from None

    def latest_control(self, run_id):
        with self._lock:
            self._run(run_id)
            row=self.db.execute('SELECT event_cursor,body FROM flow_control_receipts WHERE run_id=? ORDER BY event_cursor DESC LIMIT 1',(run_id,)).fetchone()
            if row:
                receipt=self._control_body(row['body'])
                if receipt['run_id']!=run_id or receipt['event_cursor']!=row['event_cursor']:
                    raise ValueError('FLOW_CONTROL_RECEIPT_INVALID')
                return receipt
            return None

    def record_role_io(self,producer):
        from backend.flow_role_inputs import RoleInputs,validate_receipt
        if not isinstance(producer,RoleInputs) or producer.store is not self or producer.receipt is None:return False
        def write():
            job=self.job(producer.job['id'])
            if job is None:return False
            identity=self.db.execute('SELECT attempt FROM flow_attempt_identity WHERE job_id=? AND lease_fingerprint=?',
                (job['id'],hashlib.sha256(producer.job['lease'].encode('utf-8')).hexdigest())).fetchone()
            if identity is None or identity['attempt']!=producer.job['attempts'] or self.db.execute(
                    'SELECT 1 FROM flow_role_io WHERE job_id=? AND attempt=?',(job['id'],identity['attempt'])).fetchone():return False
            body=self._json(validate_receipt(producer.receipt,job))
            if len(body.encode('utf-8'))>65536:raise ValueError('FLOW_ROLE_RECEIPT_LIMIT')
            self.db.execute('INSERT INTO flow_role_io VALUES(?,?,?)',(job['id'],identity['attempt'],body))
            self.db.execute("INSERT INTO flow_events(run_id,job_id,attempt,kind,state,created) VALUES(?,?,?,'ROLE_IO_RECORDED',?,?)",
                (job['run_id'],job['id'],identity['attempt'],job['state'],time.time()))
            return True
        return self._tx(write)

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
                    from backend.flow_metrics import refresh_node
                    refresh_node(self,row['id'])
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

    def dependency_status(self, job_id):
        """Search the complete direct edge set before choosing a bounded page."""
        with self._lock:
            counts = self.db.execute("""SELECT COUNT(*) AS total,
                COALESCE(SUM(j.state<>'COMPLETED' OR d.reason<>''),0) AS unsatisfied
                FROM dependencies d JOIN jobs j ON j.id=d.dependency_id WHERE d.job_id=?""", (job_id,)).fetchone()
            row = self.db.execute("""SELECT j.*,d.requirement AS edge_requirement,d.reason AS edge_reason
                FROM dependencies d JOIN jobs j ON j.id=d.dependency_id
                WHERE d.job_id=? AND (j.state<>'COMPLETED' OR d.reason<>'')
                ORDER BY CASE WHEN j.id=(SELECT blocked_by FROM jobs WHERE id=d.job_id) THEN 0
                     WHEN d.reason<>'' OR j.state IN ('FAILED','BLOCKED','CANCELLED') THEN 1 ELSE 2 END,j.seq LIMIT 1""", (job_id,)).fetchone()
            blocker = None
            if row:
                requirement = json.loads(row['edge_requirement'])
                reason = row['edge_reason'] or row['error'] or 'PREREQUISITE_PENDING'
                description = requirement.get('description') or 'Resultat från ' + row['key']
                blocker = dict(job_id=row['id'], key=row['key'], state=row['state'], reason=reason,
                               description=description, evidence_job=row['id'],
                               message='Förkrav ' + row['key'] + ': ' + reason + ' · ' + description)
            return dict(total=counts['total'], unsatisfied=counts['unsatisfied'], blocker=blocker)

    def dependencies(self, job_id, limit=24, after=0, blocking=False):
        with self._lock:
            limit = max(1, min(200, int(limit)))
            after = int(after or 0)
            if after < 0 or type(blocking) is not bool:
                raise ValueError('FLOW_PAGE_INVALID')
            status = self.dependency_status(job_id)
            condition = " AND (j.state<>'COMPLETED' OR d.reason<>'')" if blocking else ''
            rows = self.db.execute("""SELECT j.*,d.requirement AS edge_requirement,d.receipt AS edge_receipt,
                d.reason AS edge_reason FROM dependencies d JOIN jobs j ON j.id=d.dependency_id
                WHERE d.job_id=? AND j.seq>?""" + condition + ' ORDER BY j.seq LIMIT ?',
                (job_id, after, limit + 1)).fetchall()
            jobs = []
            for row in rows[:limit]:
                job = self._job(row)
                requirement = json.loads(row['edge_requirement']) or dict(description='Resultat från ' + job['key'], fields=[], verdict='')
                receipt = json.loads(row['edge_receipt'])
                # Legacy edges and pending attempts are projected from current persisted state.
                if not receipt or job['state'] != 'COMPLETED':
                    receipt = self._assessment(job, requirement)
                job.update(requirement=requirement, verification=receipt,
                           satisfied=receipt['state'] == 'SATISFIED')
                jobs.append(job)
            return dict(jobs=jobs, total=status['total'], unsatisfied=status['unsatisfied'],
                        blocker=status['blocker'], blocking_only=blocking,
                        matching_total=status['unsatisfied'] if blocking else status['total'],
                        next_cursor=rows[limit-1]['seq'] if len(rows) > limit else None,
                        truncated=len(rows) > limit)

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
            scope = {k: v for k, v in run['scope'].items() if k in ('plan_digest', 'sealed', 'work_report','outcome_contract','revision_origin','operator_client','retired_by_revision')}
            self.queue_cleanup(run_id, run['scope'])
            self.db.execute("UPDATE runs SET config=?,scope=?,expires=?,state='READY',reason='' WHERE id=?",
                            (self._json(config), self._json(scope), time.time() + config['deadline_s'], run_id))
            from backend.flow_metrics import prepare_workload
            prepare_workload(self,run_id)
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
