"""Opt-in FLOW selected-text historical analysis data; native receipts only.

No executor, grant, provider, or ordinary-job cache. The existing provider owns
launch and calls the native receipt after its actual selected policy preflight.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import threading
import tempfile
import time
import tomllib

from backend import data_vault, research_repository
from backend.platform_files import is_link

SCHEMA = 'gg.flow.selected-analysis.v1'
REVISION = 'gg.flow.selected-analysis.native.2'
POLICY_REVISION = 'selected-snapshot-deny-attempt-state.1'
TRANSFORM = 'utf8-sig-crlf-to-lf.1'
MAX_SOURCE_BYTES = 64 * 1024
MAX_RECORDS = 128
MAX_AGE = 86400


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def validate(value, *, role='worker', stage='analysis'):
    if (role != 'worker' or stage != 'analysis' or not isinstance(value, dict)
            or set(value) != {'schema', 'kind', 'sources', 'freshness'}
            or value.get('schema') != SCHEMA or value.get('kind') != 'SELECTED_LOCAL_TEXT_V1'):
        raise ValueError('FLOW_ANALYSIS_INPUT_INVALID')
    sources, seen = value['sources'], set()
    if not isinstance(sources, list) or not 1 <= len(sources) <= 16:
        raise ValueError('FLOW_ANALYSIS_SOURCES_INVALID')
    for row in sources:
        if (not isinstance(row, dict) or set(row) != {'kind', 'root_key', 'relative', 'version'}
                or row.get('kind') != 'DATA_VAULT_TEXT' or row.get('version') != 'CURRENT'
                or any(not isinstance(row.get(k), str) or not row[k] or len(row[k]) > 1024
                       for k in ('root_key', 'relative'))):
            raise ValueError('FLOW_ANALYSIS_SOURCE_UNSUPPORTED')
        identity = row['root_key'], row['relative']
        if identity in seen:
            raise ValueError('FLOW_ANALYSIS_SOURCE_DUPLICATE')
        seen.add(identity)
    age = value['freshness']
    if (not isinstance(age, dict) or set(age) != {'kind', 'max_age_s'}
            or age.get('kind') != 'SELECTED_BYTES' or type(age.get('max_age_s')) is not int
            or not 1 <= age['max_age_s'] <= MAX_AGE):
        raise ValueError('FLOW_ANALYSIS_FRESHNESS_INVALID')
    return json.loads(encoded(value))


def native_entries():
    # Current desktop settings register shortcuts; callers supply only root keys.
    from backend.desktop_settings import load_settings
    return data_vault.roots(load_settings().get('dataVaultFolders', []))


def binary_version(path):
    path = Path(path)
    if is_link(path):
        raise ValueError('FLOW_ANALYSIS_PRODUCER_UNAVAILABLE')
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > 1024**3:
            raise ValueError('FLOW_ANALYSIS_PRODUCER_UNAVAILABLE')
        sha = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            sha.update(chunk)
        after = os.fstat(stream.fileno())
    identity = research_repository._identity
    if identity(before) != identity(after) or identity(after) != identity(path.stat()):
        raise ValueError('FLOW_ANALYSIS_PRODUCER_CHANGED')
    return dict(path=str(path.resolve()), bytes=before.st_size, sha256=sha.hexdigest())


def _literal(value):
    if isinstance(value, dict):
        return '{' + ','.join(json.dumps(k) + '=' + _literal(v) for k, v in value.items()) + '}'
    return json.dumps(value, ensure_ascii=True)


def selected_policy(provider, scratch, workspace, original):
    """Existing permission profile, with attempt state denied to tool processes.

    Namespace equivalence: per-attempt scratch is always denied below :root deny;
    its generated permission-profile label and host-only log/state paths convey
    no source input and do not enter the model request. All readable roots and
    model-visible snapshot paths remain exact in the cache producer identity.
    """
    args = provider._policy(scratch, workspace)
    for n in range(1, len(args), 2):
        key, value = args[n].split('=', 1)
        if key.startswith('permissions.'):
            policy = tomllib.loads('v=' + value)['v']
            fs = policy['filesystem']
            fs[str(Path(scratch).resolve())] = 'deny'
            fs[str(Path(original).resolve())] = 'deny'
            fs[str(Path(workspace).resolve())] = 'read'
            args[n] = key + '=' + _literal(policy)
    # These are actual installed feature/config names, checked by the packet's
    # clean-home native feature-list / strict-config probes; no invented CLI flag.
    config = {'project_doc_max_bytes': 0, 'project_doc_fallback_filenames': [],
              'include_environment_context': False, 'include_environment_context_time': False,
              'include_permissions_instructions': False}
    for feature in ('shell_tool', 'unified_exec', 'code_mode', 'code_mode_host',
                    'workspace_dependencies', 'skill_search', 'sleep_tool'):
        config['features.' + feature] = False
    return ['--strict-config', *args] + [part for k, v in config.items() for part in ('-c', k + '=' + _literal(v))]


def _coverage(store, runtime, job, run, context):
    value = json.loads(context)
    page = store.dependencies(job['id'], limit=24)
    if (page['truncated'] or value.get('dependency_results_truncated')
            or any(row.get('output_truncated') for row in value.get('dependency_results', []))
            or len(value.get('dependency_results', [])) != page['total']
            or value.get('task') != str(run['request'])
            or value.get('parent_goal') != str(run.get('scope', {}).get('parent_goal', ''))
            or value.get('assistant_context') != str(run.get('scope', {}).get('assistant_context', ''))):
        raise ValueError('FLOW_ANALYSIS_INPUT_SCOPE_INCOMPLETE')
    deps = []
    for row, delivered in zip(page['jobs'], value['dependency_results']):
        result = row.get('result') or {}
        output = result.get('output', result)
        if (row['state'] != 'COMPLETED' or delivered['key'] != row['key']
                or delivered.get('output') != json.dumps(output, ensure_ascii=False, default=str)):
            raise ValueError('FLOW_ANALYSIS_INPUT_SCOPE_INCOMPLETE')
        deps.append(dict(key=row['key'], role=row['role'], state=row['state'],
                         result_sha256=digest(encoded(result)),
                         source_spec_sha256=digest(row['spec'].encode('utf-8'))))
    return deps


class Prepared:
    """Only a native service can issue this in-process value; JSON cannot revive it."""
    def __init__(self, owner, job, run, provider, context):
        from backend.flow_providers import _request, _instructions, _schema
        self.owner, self.job, self.run, self.provider = owner, job, run, provider
        self.contract = validate(job['analysis_inputs'], role=job['role'], stage=job['stage'])
        self.original = Path(run['config']['workspace']).resolve(strict=True)
        from backend.flow_metrics import observed
        with observed('retrieval','backend.flow_selected_analysis.SelectedAnalysisCache.capture'):
            self.manifest,self.files=owner.capture(self.contract,self.original,provider)
        self.workspace = owner.snapshot_root / digest(encoded(self.manifest))
        self.context = context
        self.dependencies = _coverage(owner.store, owner.runtime, job, run, context)
        self.lookup_projection = job['state'] != 'RUNNING'
        defaults = provider._defaults()
        model = job.get('model') or defaults.get('model', '')
        reasoning = run['config'].get('reasoning') or defaults.get('model_reasoning_effort', '')
        if not model:
            raise ValueError('FLOW_ANALYSIS_LOCAL_MODEL_CONFIG_UNKNOWN')
        self.request = _request(job['role'], job['prompt'], self.workspace, context)
        roots = provider._read_roots(self.workspace.parent / 'attempt-state', self.workspace)
        roots.discard(str((self.workspace.parent / 'attempt-state').resolve()))
        self.producer = dict(adapter=REVISION, policy=POLICY_REVISION,
            cli=binary_version(provider.binary), provider=provider.id, model=model,
            reasoning=reasoning, local_defaults=defaults, resolved_revision='UNKNOWN',
            instructions_sha256=digest(_instructions(job['role']).encode('utf-8')),
            schema_sha256=digest(json.dumps(_schema(job['role'])).encode('utf-8')),
            read_roots=sorted(roots), original_denied=str(self.original),
            codex_home_denied=str(provider.codex_home.resolve()),
            python_version=sys.version, namespace_rule='DENIED_ATTEMPT_STATE_V1',
            effective_policy_sha256=digest(encoded(selected_policy(provider,
                self.workspace.parent/'attempt-state', self.workspace, self.original))),
            cli_input_policy='NO_PROJECT_DOC_NO_ENVIRONMENT_NO_DISCOVERY_V1')
        self.identity = dict(manifest=self.manifest, request_sha256=digest(self.request.encode('utf-8')),
                             dependencies=self.dependencies, producer=self.producer,
                             freshness=self.contract['freshness'])
        self.key = digest(encoded(self.identity))
        self.closed = False
        self.active = False

    def verify(self):
        if binary_version(self.provider.binary) != self.producer['cli']:
            raise ValueError('FLOW_ANALYSIS_INPUT_CHANGED')
        if self.provider._defaults() != self.producer['local_defaults']:
            raise ValueError('FLOW_ANALYSIS_PRODUCER_CHANGED')
        manifest, _ = self.owner.capture(self.contract, self.original, self.provider)
        if manifest != self.manifest:
            raise ValueError('FLOW_ANALYSIS_INPUT_CHANGED')
        current = self.owner.store.job(self.job['id'])
        if not current or current['run_id'] != self.job['run_id']:
            raise ValueError('FLOW_ANALYSIS_JOB_CHANGED')
        run = self.owner.store.run(self.run['id'])
        if run['generation'] != self.run['generation'] or run['state'] == 'CANCELLED':
            raise ValueError('FLOW_ANALYSIS_JOB_CHANGED')
        if self.lookup_projection:
            if (current['state'] != self.job['state'] or run['calls']+1 != self.run['calls']
                    or run['config'] != self.run['config']):
                raise ValueError('FLOW_ANALYSIS_JOB_CHANGED')
            projected = dict(run, calls=run['calls']+1)
            context = self.owner.runtime._context(current, projected)
            if context != self.context:
                raise ValueError('FLOW_ANALYSIS_REQUEST_CHANGED')
        else:
            if (current['state'] != 'RUNNING' or current['attempts'] != self.job['attempts']
                    or current['lease'] != self.job['lease']):
                raise ValueError('FLOW_ANALYSIS_JOB_CHANGED')
            context = self.owner.runtime._context(current, self.run)
        if _coverage(self.owner.store, self.owner.runtime, current, self.run, context) != self.dependencies:
            raise ValueError('FLOW_ANALYSIS_DEPENDENCY_CHANGED')
        if self.active:
            names = sorted(p.name for p in self.workspace.iterdir())
            if names != sorted(self.files):
                raise ValueError('FLOW_ANALYSIS_SNAPSHOT_CHANGED')
            for name, body in self.files.items():
                path = self.workspace / name
                actual, _ = research_repository._read(path, self.workspace, path.lstat(), len(body))
                if actual != body:
                    raise ValueError('FLOW_ANALYSIS_SNAPSHOT_CHANGED')

    def materialize(self):
        self.owner.acquire(self)
        self.active = True

    def release(self):
        if self.active:
            self.owner.release(self)
            self.active = False

    def policy(self, provider, scratch):
        return selected_policy(provider, scratch, self.workspace, self.original)

    def preflight(self, provider, *, scratch, env, cancelled, deadline):
        """Real no-model OS probe; no caller closure boolean can replace this."""
        if provider is not self.provider or not self.active:
            return 'FLOW_ANALYSIS_NATIVE_INPUT_REQUIRED'
        selected_name=next(iter(self.files))
        selected=self.workspace/selected_name
        selected_digest=digest(self.files[selected_name])
        unrelated = Path(scratch) / 'unrelated.txt'
        private_probe=tempfile.TemporaryDirectory(prefix='native-probe-',dir=self.owner.snapshot_root)
        outside=Path(private_probe.name)/'outside.txt'
        try:
            clean = Path(scratch) / 'probe-home'
            clean.mkdir()
            clean_env = dict(env, CODEX_HOME=str(clean))
            code, help_text, _, trigger = provider.runner([provider.binary, 'exec', '--help'],
                cwd=scratch, env=clean_env, timeout=min(10, max(.1, deadline-time.monotonic())),
                max_output_bytes=32768, cancelled=cancelled, scratch=scratch)
            required = (b'--ignore-user-config', b'--ignore-rules', b'--ephemeral', b'--output-schema', b'--json', b'--strict-config')
            if code or trigger != 'NONE' or any(flag not in help_text for flag in required):
                return 'FLOW_ANALYSIS_CLI_UNSUPPORTED'
            outside.write_text('FLOW_OUTSIDE_CANARY', encoding='utf-8')
            unrelated.write_text('FLOW_STATE_CANARY', encoding='utf-8')
            # Native source canary must really lie outside every readable root.
            roots = provider._read_roots(scratch, self.workspace) - {str(Path(scratch).resolve())}
            if any(outside.is_relative_to(Path(p)) or self.original.is_relative_to(Path(p))
                   for p in roots):
                return 'FLOW_ANALYSIS_READ_CLOSURE_UNAVAILABLE'
            probe = ("from pathlib import Path;import sys,hashlib;"
                     "assert hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()==sys.argv[4]\n"
                     "for p in sys.argv[2:4]:\n"
                     " try:Path(p).read_text();sys.exit(19)\n"
                     " except PermissionError:pass\n"
                     "try:\n stream=Path(sys.argv[1]).open('r+b');stream.close();sys.exit(20)\n"
                     "except PermissionError:pass\nprint('FLOW_SELECTED_CLOSED')")
            # Installed CLI explicitly rejects --strict-config for sandbox;
            # real analysis exec retains it. Sandbox uses the same -c profile.
            policy=[p for p in self.policy(provider,scratch) if p!='--strict-config']
            argv = [provider.binary, *policy, 'sandbox']
            if sys.platform.startswith('linux'):
                argv.append('linux')
            elif sys.platform == 'darwin':
                argv.append('macos')
            argv += ['--permission-profile', provider._permission_name(scratch), '--include-managed-config',
                     '--', sys.executable, '-X', 'utf8', '-B', '-c', probe,
                     str(selected), str(outside), str(unrelated), selected_digest]
            code, out, _, trigger = provider.runner(argv, cwd=scratch,
                env=clean_env, timeout=min(20, max(.1, deadline-time.monotonic())),
                max_output_bytes=8192, cancelled=cancelled, scratch=scratch)
            if code or trigger != 'NONE' or b'FLOW_SELECTED_CLOSED' not in out:
                return 'FLOW_ANALYSIS_READ_CLOSURE_UNAVAILABLE'
            self.closed = True
            return ''
        finally:
            unrelated.unlink(missing_ok=True)
            private_probe.cleanup()

    def finish(self, provider, result, request):
        if (provider is not self.provider or not self.closed or request != self.request
                or not result.get('ok') or result.get('output', {}).get('verdict') != 'COMPLETE'):
            return
        self.verify()
        self.owner.record('candidate', self.job, dict(key=self.key, identity=self.identity,
            output_sha256=digest(encoded(result['output'])),
            source_run=self.run['id'], source_job=self.job['id'],
            source_attempt=self.job['attempts'], source_plan=self.owner.store.plan_digest(self.run['id']),
            closure='NATIVE_SELECTED_SANDBOX_PASS', captured=time.time()))


class Review:
    def __init__(self, owner, job, run, context):
        self.owner, self.job, self.run = owner, job, run
        try:
            self.dependencies = _coverage(owner.store, owner.runtime, job, run, context)
        except ValueError:
            self.dependencies = None

    def finish(self, provider, result, request):
        if (self.dependencies is not None and result.get('ok')
                and result.get('output', {}).get('verdict') == 'APPROVE'):
            self.owner.record('review', self.job, dict(dependencies=self.dependencies,
                review_output_sha256=digest(encoded(result['output'])), request_sha256=digest(request.encode('utf-8'))))


class SelectedAnalysisCache:
    def __init__(self, store, providers, runtime, *, entries=None):
        self.store, self.providers, self.runtime = store, providers, runtime
        self.entries = entries or native_entries
        self.snapshot_root = store.path.parent / 'selected-analysis-inputs'
        self._lock, self._active = threading.RLock(), {}
        def schema():
            store.db.execute('''CREATE TABLE IF NOT EXISTS flow_analysis_records(
              kind TEXT NOT NULL, job_id TEXT NOT NULL, attempt INTEGER NOT NULL,
              record_key TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL,
              PRIMARY KEY(kind,job_id,attempt))''')
        store._tx(schema)

    def capture(self, contract, workspace, provider):
        entries = self.entries()
        manifest, files, used, paths = [], {}, 0, set()
        for n, source in enumerate(contract['sources']):
            key, relative = source['root_key'], source['relative']
            if key not in entries or key in ('memory', 'site'):
                raise ValueError('FLOW_ANALYSIS_SOURCE_UNAVAILABLE')
            path = data_vault._resolve(entries, key, relative, stat.S_ISREG)
            path = path.absolute()
            if path in paths or not path.is_relative_to(workspace):
                raise ValueError('FLOW_ANALYSIS_SOURCE_OUTSIDE_SCOPE')
            runtime = provider._read_roots(self.snapshot_root/'unreadable-state', self.snapshot_root/'selected')
            runtime.discard(str((self.snapshot_root/'unreadable-state').resolve()))
            runtime.discard(str((self.snapshot_root/'selected').resolve()))
            if any(path.is_relative_to(Path(p)) for p in runtime):
                raise ValueError('FLOW_ANALYSIS_RUNTIME_SOURCE_UNSUPPORTED')
            if path.suffix.casefold() not in data_vault._TEXT_EXTENSIONS and path.name.casefold() not in data_vault._TEXT_NAMES:
                raise ValueError('FLOW_ANALYSIS_TEXT_REQUIRED')
            raw, text = research_repository._read(path, Path(entries[key][1]).absolute(),
                                                   path.lstat(), MAX_SOURCE_BYTES-used)
            delivered = text.replace('\r\n', '\n').encode('utf-8')
            used += len(raw)
            name = '%04d%s' % (n, path.suffix.casefold())
            files[name] = delivered
            manifest.append(dict(source=source, path=str(path), snapshot_file=name,
                raw_sha256=digest(raw), raw_bytes=len(raw), transform=TRANSFORM,
                delivered_sha256=digest(delivered), delivered_bytes=len(delivered),
                scope='EXACT_SELECTED_TEXT_ONLY', implicit_imports=False))
            paths.add(path)
        return manifest, files

    def acquire(self, prepared):
        with self._lock:
            root = self.snapshot_root
            for p in (root, *root.parents):
                if is_link(p):
                    raise ValueError('FLOW_ANALYSIS_SNAPSHOT_LINK')
            root.mkdir(exist_ok=True)
            path = prepared.workspace
            if path.parent != root or path.name != digest(encoded(prepared.manifest)):
                raise ValueError('FLOW_ANALYSIS_SNAPSHOT_INVALID')
            if path in self._active:
                self._active[path] += 1
                return
            # Recover a crash-left snapshot only after comparing every securely
            # read byte and exact finite directory membership to native CURRENT
            # captures. This imports no caller receipt, result or authority.
            if path.exists():
                if is_link(path) or not path.is_dir() or sorted(p.name for p in path.iterdir()) != sorted(prepared.files):
                    raise ValueError('FLOW_ANALYSIS_SNAPSHOT_CHANGED')
                for name, body in prepared.files.items():
                    saved=path/name
                    raw,_=research_repository._read(saved,path,saved.lstat(),len(body))
                    if raw!=body:
                        raise ValueError('FLOW_ANALYSIS_SNAPSHOT_CHANGED')
                self._active[path] = 1
                return
            path.mkdir()
            self._active[path] = 1
            try:
                for name, body in prepared.files.items():
                    with (path/name).open('xb') as stream:
                        stream.write(body)
            except BaseException:
                self.release(prepared)
                raise

    def release(self, prepared):
        with self._lock:
            path = prepared.workspace
            count = self._active.get(path, 0)
            if not count:
                return
            if count > 1:
                self._active[path] -= 1
                return
            if (path.parent != self.snapshot_root or is_link(path)
                    or any(is_link(p) for p in (self.snapshot_root, *self.snapshot_root.parents))
                    or path.resolve(strict=True).parent != self.snapshot_root.resolve(strict=True)):
                raise ValueError('FLOW_ANALYSIS_SNAPSHOT_CHANGED')
            shutil.rmtree(path)
            del self._active[path]

    def provider(self, job):
        values = getattr(self.providers, 'providers', self.providers)
        provider = values.get(job['provider']) if isinstance(values, dict) else None
        from backend.flow_providers import CodexProvider
        if not isinstance(provider, CodexProvider):
            raise ValueError('FLOW_ANALYSIS_PROVIDER_UNSUPPORTED')
        return provider

    def prepare(self, job, run, context):
        return Prepared(self, job, run, self.provider(job), context)

    def record(self, kind, job, body):
        def write():
            self.store.db.execute('INSERT OR REPLACE INTO flow_analysis_records VALUES(?,?,?,?,?,?)',
                (kind, job['id'], job['attempts'], body.get('key', ''), encoded(body).decode(), time.time()))
            self.store.db.execute('''DELETE FROM flow_analysis_records WHERE rowid IN
                (SELECT rowid FROM flow_analysis_records ORDER BY created DESC LIMIT -1 OFFSET ?)''', (MAX_RECORDS,))
        self.store._tx(write)

    def accept(self, reviewer):
        """Called only after current native reviewer completion, never by JSON ingress."""
        # Snapshot bounded rows while holding the SQLite lock. Source and local
        # CLI reads happen after releasing it; GUI status/detail remain free.
        def capture_rows():
            review = self.store.job(reviewer['id'])
            row = self.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='review' AND job_id=? AND attempt=?",
                                         (reviewer['id'], reviewer['attempts'])).fetchone()
            if (not row or review['state'] != 'COMPLETED' or not review['attempts']
                    or review['result'].get('output', {}).get('verdict') != 'APPROVE'):
                return []
            evidence = json.loads(row['body'])
            if evidence['review_output_sha256'] != digest(encoded(review['result']['output'])):
                return []
            page = self.store.dependencies(review['id'], limit=24)
            candidates=[]
            for worker, dependency in zip(page['jobs'], evidence['dependencies']):
                if (worker['role'] != 'worker' or worker['state'] != 'COMPLETED' or not worker['attempts']
                        or dependency['key'] != worker['key']
                        or dependency['result_sha256'] != digest(encoded(worker['result']))):
                    continue
                candidate = self.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='candidate' AND job_id=? AND attempt=?",
                                                  (worker['id'], worker['attempts'])).fetchone()
                if not candidate:
                    continue
                body = json.loads(candidate['body'])
                if (body['closure'] != 'NATIVE_SELECTED_SANDBOX_PASS'
                        or body['output_sha256'] != digest(encoded(worker['result']['output']))):
                    continue
                source_run = self.store.run(worker['run_id'])
                contract = worker.get('analysis_inputs')
                if not contract:
                    continue
                candidates.append((review,worker,body,source_run,contract,evidence))
            return candidates
        candidates=self.store._tx(capture_rows)
        for review,worker,body,source_run,contract,evidence in candidates:
            try:
                # Revalidate CURRENT bytes outside the transaction/owner lock.
                producer = body['identity']['producer']
                native_provider = self.provider(worker)
                if (binary_version(native_provider.binary) != producer['cli']
                        or native_provider._defaults() != producer['local_defaults']
                        or source_run['generation'] != self.store.run(worker['run_id'])['generation']
                        or source_run['state'] == 'CANCELLED'):
                    continue
                manifest, _ = self.capture(contract, Path(source_run['config']['workspace']).resolve(), native_provider)
                if manifest != body['identity']['manifest']:
                    continue
                body.update(output=worker['result']['output'], accepted=time.time(),
                            reviewer=review['id'], review_attempt=review['attempts'],
                            source_job_key=worker['key'],reviewer_key=review['key'])
                def commit():
                    current_review=self.store.job(review['id'])
                    current_worker=self.store.job(worker['id'])
                    current_run=self.store.run(source_run['id'])
                    if (current_review!=review
                            or any(current_worker.get(k)!=worker.get(k) for k in ('id','run_id','state','attempts','result','spec'))
                            or current_run['generation']!=source_run['generation']
                            or current_run['state']=='CANCELLED'):
                        return
                    self.record('accepted',worker,body)
                self.store._tx(commit)
            except (ValueError, KeyError, TypeError, OSError, UnicodeError):
                continue

    def observe(self,job_id):
        """Pure bounded GUI/CLI projection; a previous check is explicitly as-of."""
        with self.store._lock:
            row=self.store.db.execute("SELECT body,created FROM flow_analysis_records WHERE kind='observation' AND job_id=? ORDER BY created DESC LIMIT 1",(job_id,)).fetchone()
        if not row:
            return dict(schema=SCHEMA,status='CACHE_PENDING',reason='BACKGROUND_CHECK_REQUIRED',
                        current_freshness_proven=False,new_execution=False,new_effect=False)
        value=json.loads(row['body'])
        if value.get('status')=='CACHE_MATCH':
            value['status']='CACHE_MATCH_AT_CHECK'
        value.update(current_freshness_proven=False,observation_as_of=row['created'])
        return value

    def lookup(self,job_id):
        if threading.current_thread() is threading.main_thread():
            return self.observe(job_id)
        value=self._lookup(job_id)
        job=self.store.job(job_id)
        if job is not None:self.record('observation',job,value)
        return value

    def _lookup(self, job_id):
        base = dict(schema=SCHEMA, origin='CACHE', new_execution=False, fresh_provider_calls=0,
                    new_effect=False, current_approval=False, cache_data=True,
                    resumed_attempt=False, fork_retained_data=False)
        job = self.store.job(job_id)
        if not job or not job.get('analysis_inputs'):
            return dict(base, status='CACHE_INCOMPLETE', reason='INPUT_SCOPE_UNVERIFIED')
        try:
            run = self.store.run(job['run_id'])
            if run['state'] in ('CANCELLED', 'FAILED'):
                raise ValueError('FLOW_ANALYSIS_CURRENT_RUN_UNAVAILABLE')
            # Read-only projection of the next native request, without claiming
            # a job, debiting a call, changing a lease, or copying authority.
            projected = dict(run, calls=run['calls'] + (job['state'] != 'RUNNING'))
            prepared = self.prepare(job, projected, self.runtime._context(job, projected))
            with self.store._lock:
                row = self.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='accepted' AND record_key=? ORDER BY created DESC LIMIT 1",
                                            (prepared.key,)).fetchone()
            if not row:
                return dict(base, status='CACHE_MISS', reason='NO_ACCEPTED_MATCH')
            body = json.loads(row['body'])
            if not 0 <= time.time()-body['accepted'] <= prepared.contract['freshness']['max_age_s']:
                return dict(base, status='CACHE_STALE', reason='AGE_EXPIRED')
            if body['output_sha256'] != digest(encoded(body['output'])) or body['identity'] != prepared.identity:
                return dict(base, status='CACHE_INCOMPLETE', reason='RECORD_INVALID')
            prepared.verify()
            checked=time.time()
            if not 0 <= checked-body['accepted'] <= prepared.contract['freshness']['max_age_s']:
                return dict(base,status='CACHE_STALE',reason='AGE_EXPIRED_DURING_VERIFICATION')
            # A native reviewer receipt is historical acceptance, never a new gate.
            return dict(base, status='CACHE_MATCH', reason='EXACT_SELECTED_HISTORICAL_DATA',
                output=body['output'], historical_accepted_analysis=True,
                fresh_until=body['accepted']+prepared.contract['freshness']['max_age_s'],
                producer_limit=dict(model=prepared.producer['model'], resolved_revision='UNKNOWN'),
                provenance=dict(source_run=body['source_run'], source_job=body['source_job'],
                    source_attempt=body['source_attempt'], source_plan=body['source_plan'],
                    source_job_key=body['source_job_key'],reviewer_key=body['reviewer_key'],
                    reviewer=body['reviewer'], accepted=body['accepted'], checked=checked))
        except (ValueError, KeyError, TypeError, OSError, UnicodeError) as error:
            reason = str(error)
            if not reason.startswith('FLOW_ANALYSIS_'):
                reason = 'FLOW_ANALYSIS_SOURCE_UNAVAILABLE'
            return dict(base, status='CACHE_INCOMPLETE', reason=reason)
