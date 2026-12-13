"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget
import os
import tempfile
from pathlib import Path
ROOT=Path(os.environ.get("GG_TEST_APP_ROOT",next(p for p in Path(__file__).resolve().parents if (p/"backend").is_dir())))
SOURCE=Path(os.environ.get("GG_TEST_SOURCE_ROOT",ROOT))
stage=SOURCE
FACTS={}
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
os.environ.setdefault("QT_QUICK_BACKEND","software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE","Basic")
os.environ["QML_DISABLE_DISK_CACHE"]="1"
from backend.test_artifact_budget import ArtifactBudget
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'
from PySide6.QtGui import QGuiApplication
qt_app = QGuiApplication.instance() or QGuiApplication([])
import backend
backend.__path__ = [str(stage / 'backend'), *backend.__path__]
from backend.flow_tui import FlowService, default_config
from backend.flow_providers import CodexProvider, ProviderRegistry, _environment, _run_isolated
from backend import flow_selected_analysis as cache
from backend.platform_support import windows_codex_binary
class FlowSelectedAnalysisTests(unittest.TestCase):
    serial = 0

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        type(self).serial += 1
        self.root = self._case_budget.path / ('case-%03d' % self.serial)
        self.root.mkdir()
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.note = self.workspace / 'note.md'
        self.note.write_bytes(b'Original selected text.\n')
        self.home = self.root / 'clean-home'
        self.home.mkdir()
        (self.home / 'config.toml').write_text('model="fixture-model"\nmodel_reasoning_effort="low"\n')
        (self.root / 'producer').mkdir()
        self.binary = self.root / 'producer/owned.exe'
        self.binary.write_bytes(b'fixture-producer-1')
        self.invocations = []
        self.runner_error = ''
        self.summary = 'Accepted selected text analysis.'
        self.cancel_after = None
        self.provider = CodexProvider(binary=self.binary, codex_home=self.home, workspace_root=self.workspace, authorize=lambda effect: None, runner=self.runner)
        self.provider._authorized = lambda job: True
        self.provider._preflight = lambda **kwargs: ''
        self.registry = ProviderRegistry({'codex': self.provider})
        self.service = FlowService(self.root / 'flow.sqlite', providers=self.registry, authorization=lambda run: False)
        self.service.runtime.authorize = lambda run: True
        self.addCleanup(self.service.close)
        self.service.analysis_cache.entries = lambda: {'owned': ('Owned selected source', self.workspace, None)}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='owned-cache-check')
        self.addCleanup(self.pool.shutdown, wait=True)
        self.contract = dict(schema=cache.SCHEMA, kind='SELECTED_LOCAL_TEXT_V1', sources=[dict(kind='DATA_VAULT_TEXT', root_key='owned', relative='note.md', version='CURRENT')], freshness=dict(kind='SELECTED_BYTES', max_age_s=3600))

    def lookup(self, job_id):
        return self.pool.submit(self.service.lookup_selected_analysis, job_id).result(timeout=10)

    def runner(self, argv, **kwargs):
        self.invocations.append(list(argv))
        if argv[-2:] == ['exec', '--help']:
            return (0, b'--ignore-user-config --ignore-rules --ephemeral --output-schema --json --strict-config', b'', 'NONE')
        if 'sandbox' in argv:
            return (0, b'FLOW_SELECTED_CLOSED', b'', 'NONE')
        request = json.loads(Path(kwargs['stdin_path']).read_text())
        if request['role'] == 'worker':
            snapshot = Path(request['workspace'])
            try:
                self.assertEqual(Path(kwargs['cwd']), snapshot)
                self.assertEqual(sorted((p.name for p in snapshot.iterdir())), ['0000.md'])
                self.assertEqual((snapshot / '0000.md').read_bytes(), self.note.read_bytes().decode('utf-8-sig').replace('\r\n', '\n').encode())
            except AssertionError as error:
                self.runner_error = str(error)
                raise
        output = dict(summary=self.summary if request['role'] == 'worker' else 'Reviewed exact candidate.', findings=['Selected text only.'], artifacts=[], verdict='APPROVE' if request['role'] == 'reviewer' else 'COMPLETE')
        events = [dict(type='item.completed', item=dict(type='agent_message', text=json.dumps(output))), dict(type='turn.completed', usage=dict(input_tokens=7, output_tokens=8))]
        if self.cancel_after:
            self.cancel_after()
        return (0, '\n'.join((json.dumps(x) for x in events)).encode(), b'', 'NONE')

    def new_run(self, review=True, **changes):
        cfg = default_config()
        cfg.update(workspace=str(self.workspace), reasoning='low', max_calls=20)
        cfg.update(changes)
        run = self.service.store.create_run('Analyze only the selected source.', cfg, {})
        jobs = [dict(key='analysis', role='worker', prompt='Summarize selected input.', stage='analysis', analysis_inputs=self.contract)]
        if review:
            jobs.append(dict(key='review', role='reviewer', prompt='Review complete candidate.', depends_on=['analysis']))
        ids = self.service.store.add_jobs(run, jobs)
        return (run, ids)

    def execute_next(self, run):
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'fixture-native-owner', 1, lease_s=30)[0]
        current = self.service.store.run(run)
        result = self.pool.submit(self.service.runtime._execute, job, current).result(timeout=10)
        self.assertTrue(result.get('ok'), (result, self.runner_error))
        self.service.runtime._settle(job, current, result)
        return (job, result)

    def accepted(self):
        run, ids = self.new_run()
        self.execute_next(run)
        self.execute_next(run)
        rows = self.service.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='accepted'").fetchall()
        self.assertEqual(len(rows), 1)
        return (run, ids, json.loads(rows[0]['body']))

    def test_actual_ingress_persists_and_rejects_caller_proof(self):
        run, ids = self.new_run()
        self.assertEqual(self.service.store.job(ids[0])['analysis_inputs'], self.contract)
        invalid = [dict(self.contract, closed=True), dict(self.contract, receipt={}), dict(self.contract, sources=self.contract['sources'] * 2), dict(self.contract, sources=[dict(self.contract['sources'][0], version='HISTORICAL')])]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.service._ordered_jobs([dict(key='x', prompt='x', analysis_inputs=value)])
        for stage in ('action', 'decision', 'verification', 'collection'):
            with self.assertRaises(ValueError):
                cache.validate(self.contract, stage=stage)
        self.assertFalse(self.invocations)

    def test_real_native_provider_flow_admits_data_and_lookup_has_no_effect(self):
        source, ids, body = self.accepted()
        run, reader = self.new_run(review=False)
        before = self.service.store.run(run)
        seen = len(self.invocations)
        hit = self.lookup(reader[0])
        self.assertEqual(hit['status'], 'CACHE_MATCH', hit)
        self.assertEqual(hit['output'], body['output'])
        self.assertEqual(hit['provenance']['source_run'], source)
        self.assertNotEqual(run, source)
        self.assertEqual(hit['producer_limit']['resolved_revision'], 'UNKNOWN')
        for field in ('new_execution', 'new_effect', 'current_approval', 'resumed_attempt', 'fork_retained_data'):
            self.assertIs(hit[field], False)
        self.assertEqual(hit['fresh_provider_calls'], 0)
        self.assertEqual(len(self.invocations), seen)
        self.assertEqual(self.service.store.run(run), before)
        self.assertEqual(self.service.store.job(reader[0])['state'], 'READY')
        self.assertFalse(any(self.service.analysis_cache.snapshot_root.iterdir()))
        detail = self.service._public_job(self.service.store.job(reader[0]), True)
        self.assertEqual(detail['analysis_cache']['status'], 'CACHE_MATCH_AT_CHECK')
        self.assertFalse(detail['analysis_cache']['current_freshness_proven'])

    def test_actual_second_worker_cache_hit_skips_provider_requires_fresh_review_and_keeps_budget(self):
        source, ids = self.new_run(max_calls=2)
        self.execute_next(source)
        self.execute_next(source)
        accepted = json.loads(self.service.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='accepted'").fetchone()[0])
        reader, rids = self.new_run(max_calls=2)
        self.service.store.add_jobs(reader, [dict(key='after-review', prompt='pending', depends_on=['review'])])
        original = self.provider.execute
        worker_calls = []

        def guard(job, *args, **kwargs):
            if job['role'] == 'worker':
                worker_calls.append(job['id'])
                raise AssertionError('EXACT_CACHE_HIT_MUST_NOT_INVOKE_PROVIDER')
            return original(job, *args, **kwargs)
        with patch.object(self.provider, 'execute', guard):
            worker, result = self.execute_next(reader)
            self.assertEqual(result['flow_origin']['kind'], 'SOURCE_CACHE_REUSED')
            self.assertEqual(result['usage'], {})
            self.assertEqual(result['flow_origin']['fresh_provider_calls'], 0)
            self.assertFalse(result['flow_origin']['new_effect'])
            self.assertEqual(self.service.store.run(reader)['calls'], 1)
            self.assertEqual(self.service.store.job(rids[1])['state'], 'READY')
            self.assertNotEqual(self.service.store.run(reader)['state'], 'COMPLETED')
            self.execute_next(reader)
            self.assertEqual(self.service.store.job(rids[1])['attempts'], 1)
            self.assertEqual(self.service.store.run(reader)['calls'], 2)
            self.assertEqual(self.service.store.claim(reader, 'fixture-native-owner', 1, lease_s=30), [])
        self.assertEqual(worker_calls, [])
        saved = self.service.store.db.execute("SELECT body FROM flow_analysis_records WHERE kind='accepted'").fetchall()
        self.assertEqual(len(saved), 1)
        self.assertEqual(json.loads(saved[0][0])['accepted'], accepted['accepted'])
        self.assertEqual(json.loads(saved[0][0])['source_run'], source)
        if hasattr(self.service.store, 'events'):
            events = self.service.store.events(reader, limit=50)['events']
            self.assertTrue(any((x['kind'] == 'SOURCE_CACHE_REUSED' for x in events)))
            self.assertFalse(any((x['kind'] == 'RESULT_ACCEPTED' and x['job_id'] == worker['id'] for x in events)))
            from backend.flow_history_export import export_history
            target = self.root / 'cache-origin-events.jsonl'

            def fetch(payload, left):
                payload = dict(payload)
                payload.pop('run_id', None)
                return self.service.store.events(reader, **payload)
            exported = export_history(reader, target, fetch, max_bytes=128 * 1024)
            self.assertEqual(exported['status'], 'EXPORTED', exported)
            exported_rows = [json.loads(line) for line in target.read_text().splitlines()]
            self.assertTrue(any((row.get('kind') == 'SOURCE_CACHE_REUSED' for row in exported_rows)))

    def test_real_qml_detail_displays_asof_historical_cache_without_new_effect(self):
        from PySide6.QtCore import QObject, Slot, QUrl
        from PySide6.QtQml import QQmlEngine, QQmlComponent
        self.accepted()
        reader, rids = self.new_run(review=False)
        self.lookup(rids[0])
        detail = self.service._public_job(self.service.store.job(rids[0]), True)
        self.assertEqual(detail['analysis_cache']['status'], 'CACHE_MATCH_AT_CHECK')
        self.assertFalse(detail['analysis_cache']['current_freshness_proven'])
        self.assertFalse(detail['analysis_cache']['new_effect'])

        class Host(QObject):

            @Slot(str, result=str)
            def flowTuiJobDetail(host, job):
                return json.dumps(detail)

            @Slot(str, str, int, bool, result=str)
            def flowTuiDependencies(host, *args):
                return json.dumps({'jobs': []})
        engine = QQmlEngine()
        component = QQmlComponent(engine)
        component.setData((stage / 'qml/components/FlowTuiHole.qml').read_bytes(), QUrl.fromLocalFile(str(ROOT / 'qml/components/FlowTuiHole.qml')))
        self.assertEqual(component.status(), QQmlComponent.Ready, [e.toString() for e in component.errors()])
        host = Host()
        item = component.createWithInitialProperties({'surfaceHost': host, 'width': 1000, 'height': 750})
        self.assertIsNotNone(item, [e.toString() for e in component.errors()])
        wrapper = engine.newQObject(item)
        result = wrapper.property('loadDetail').callWithInstance(wrapper, [engine.toScriptValue(rids[0])])
        self.assertFalse(result.isError(), result.toString())
        text = item.property('jobDetail')
        self.assertIn('CACHE_MATCH_AT_CHECK', text)
        self.assertIn('historisk godkänd analysdata', text)
        self.assertIn('aktuell färskhet ej återkontrollerad', text)
        self.assertIn('Ingen ny körning, effekt eller nytt godkännande', text)
        self.assertIn('Accepted selected text analysis.', text)
        self.assertIsNotNone(item.findChild(QObject, 'flowJobDetail'))
        item.deleteLater()
        qt_app.processEvents()

    def test_default_broad_and_fork_retained_are_not_cache(self):
        run = self.service.store.create_run('broad', default_config(), {})
        job = self.service.store.add_jobs(run, [dict(key='broad', prompt='inspect workspace')])[0]
        value = self.lookup(job)
        self.assertEqual(value['status'], 'CACHE_INCOMPLETE')
        self.assertEqual(value['reason'], 'INPUT_SCOPE_UNVERIFIED')
        self.assertFalse(self.invocations)

    def test_raw_bom_crlf_and_source_identity_order_changes_miss(self):
        self.accepted()
        run, ids = self.new_run(review=False)
        for raw in (b'Original selected text.\r\n', b'\xef\xbb\xbfOriginal selected text.\n', b'Changed.\n'):
            self.note.write_bytes(raw)
            self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')
        self.note.write_bytes(b'Original selected text.\n')
        self.assertEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')
        other = self.workspace / 'other.md'
        other.write_bytes(self.note.read_bytes())
        self.contract['sources'][0]['relative'] = 'other.md'
        newrun, newids = self.new_run(review=False)
        self.assertNotEqual(self.lookup(newids[0])['status'], 'CACHE_MATCH')
        self.contract['sources'] = [dict(kind='DATA_VAULT_TEXT', root_key='owned', relative=name, version='CURRENT') for name in ('note.md', 'other.md')]
        orderrun, orderids = self.new_run(review=False)
        job = self.service.store.job(orderids[0])
        current = self.service.store.run(orderrun)
        first = self.service.analysis_cache.prepare(job, current, self.service.runtime._context(job, current)).key
        self.contract['sources'].reverse()
        orderrun, orderids = self.new_run(review=False)
        job = self.service.store.job(orderids[0])
        current = self.service.store.run(orderrun)
        second = self.service.analysis_cache.prepare(job, current, self.service.runtime._context(job, current)).key
        self.assertNotEqual(first, second)

    def test_request_budget_local_config_schema_instruction_policy_and_binary_change_miss(self):
        self.accepted()
        run, ids = self.new_run(review=False)
        baseline = self.lookup(ids[0])
        self.assertEqual(baseline['status'], 'CACHE_MATCH')
        from backend import flow_providers
        patches = [(cache, 'REVISION', 'changed'), (cache, 'POLICY_REVISION', 'changed'), (cache, 'TRANSFORM', 'changed'), (flow_providers, '_instructions', lambda role: 'changed'), (flow_providers, '_schema', lambda role: {'changed': True})]
        for module, name, value in patches:
            with patch.object(module, name, value):
                self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH', name)
        prior = self.binary.stat()
        self.binary.write_bytes(b'fixture-producer-2')
        os.utime(self.binary, ns=(prior.st_atime_ns, prior.st_mtime_ns))
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')
        self.binary.write_bytes(b'fixture-producer-1')
        (self.home / 'config.toml').write_text('model="different-model"\nmodel_reasoning_effort="low"\n')
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')
        (self.home / 'config.toml').write_text('model="fixture-model"\nmodel_reasoning_effort="low"\n')
        run, ids = self.new_run(review=False, max_calls=21)
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')

    def test_ttl_and_corrupted_record_never_hit(self):
        source, _, body = self.accepted()
        run, ids = self.new_run(review=False)
        body['accepted'] = time.time() - 4000
        self.service.store.db.execute("UPDATE flow_analysis_records SET body=? WHERE kind='accepted'", (cache.encoded(body).decode(),))
        self.assertEqual(self.lookup(ids[0])['status'], 'CACHE_STALE')
        body['accepted'] = time.time()
        body['output']['summary'] = 'forged'
        self.service.store.db.execute("UPDATE flow_analysis_records SET body=? WHERE kind='accepted'", (cache.encoded(body).decode(),))
        self.assertEqual(self.lookup(ids[0])['status'], 'CACHE_INCOMPLETE')

    def test_ttl_expiry_during_verify_is_stale_before_publication(self):
        source, ids, accepted = self.accepted()
        reader, rids = self.new_run(review=False)
        clock = [accepted['accepted'] + 3599]
        original = cache.Prepared.verify

        def expires(prepared):
            original(prepared)
            clock[0] = accepted['accepted'] + 3601
        with patch.object(cache.time, 'time', lambda: clock[0]), patch.object(cache.Prepared, 'verify', expires):
            result = self.lookup(rids[0])
        self.assertEqual(result['status'], 'CACHE_STALE', result)
        self.assertEqual(result['reason'], 'AGE_EXPIRED_DURING_VERIFICATION')
        self.assertNotIn('output', result)
        FACTS['expiry_during_verify'] = 'CACHE_STALE/AGE_EXPIRED_DURING_VERIFICATION'

    def test_parallel_preflights_keep_shared_selected_root_immutable(self):
        runa, idsa = self.new_run(review=False)
        runb, idsb = self.new_run(review=False)
        prepared = []
        for run, ids in ((runa, idsa), (runb, idsb)):
            job = self.service.store.job(ids[0])
            current = self.service.store.run(run)
            current = dict(current, calls=current['calls'] + 1)
            value = self.service.analysis_cache.prepare(job, current, self.service.runtime._context(job, current))
            value.materialize()
            prepared.append(value)
        self.assertEqual(prepared[0].workspace, prepared[1].workspace)
        entered = threading.Barrier(3)
        release = threading.Barrier(3)
        original = self.provider.runner

        def overlap(argv, **kwargs):
            if 'sandbox' in argv:
                probe = argv[argv.index('-c', argv.index('--')) + 1]
                self.assertIn(".open('r+b')", probe)
                self.assertNotIn('write_text', probe)
                self.assertNotIn('.write(', probe)
                entered.wait(timeout=3)
                release.wait(timeout=3)
            return original(argv, **kwargs)
        results = []
        try:
            with patch.object(self.provider, 'runner', overlap), ThreadPoolExecutor(max_workers=2) as pool:
                futures = []
                for n, value in enumerate(prepared):
                    scratch = self.root / ('overlap-attempt-%d' % n)
                    scratch.mkdir()
                    futures.append(pool.submit(value.preflight, self.provider, scratch=scratch, env=_environment(self.home, scratch), cancelled=lambda: False, deadline=time.monotonic() + 8))
                try:
                    entered.wait(timeout=3)
                    for value in prepared:
                        value.verify()
                        self.assertEqual(sorted((p.name for p in value.workspace.iterdir())), ['0000.md'])
                        self.assertEqual((value.workspace / '0000.md').read_bytes(), self.note.read_bytes())
                    release.wait(timeout=3)
                    results = [f.result(timeout=3) for f in futures]
                finally:
                    entered.abort()
                    release.abort()
            self.assertEqual(results, ['', ''])
            for value in prepared:
                value.verify()
        finally:
            for value in prepared:
                value.release()
        self.assertFalse(any(self.service.analysis_cache.snapshot_root.iterdir()))
        FACTS['parallel_preflight'] = dict(workers=2, shared_root_immutable=True, model_read_verify_overlap=True)

    def test_truncated_reviewer_and_worker_claim_cannot_admit(self):
        self.summary = 'x' * 1700
        run, ids = self.new_run()
        self.execute_next(run)
        self.execute_next(run)
        self.assertEqual(self.service.store.db.execute("SELECT COUNT(*) FROM flow_analysis_records WHERE kind='accepted'").fetchone()[0], 0)
        run, ids = self.new_run(review=False)
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')

    def test_source_drift_before_review_and_stop_during_publication_reject(self):
        run, ids = self.new_run()
        self.execute_next(run)
        self.note.write_bytes(b'drift before acceptance\n')
        self.execute_next(run)
        self.assertEqual(self.service.store.db.execute("SELECT COUNT(*) FROM flow_analysis_records WHERE kind='accepted'").fetchone()[0], 0)
        self.note.write_bytes(b'Original selected text.\n')
        self.accepted()
        run, ids = self.new_run(review=False)
        original = cache.Prepared.verify

        def stop(prepared):
            self.service.store.control(run, 'cancel')
            return original(prepared)
        with patch.object(cache.Prepared, 'verify', stop):
            self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')

    def test_typed_missing_native_preparation_and_private_source_guards(self):
        result = self.provider.execute(dict(role='worker', prompt='x', analysis_inputs=self.contract))
        self.assertEqual(result['error'], 'FLOW_ANALYSIS_NATIVE_INPUT_REQUIRED')
        self.assertFalse(self.invocations)
        self.contract['sources'][0]['relative'] = '../note.md'
        run, ids = self.new_run(review=False)
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')

    def test_dependency_bytes_and_publication_drift_reject_match(self):

        def setup_dependency_run():
            cfg = default_config()
            cfg.update(workspace=str(self.workspace), reasoning='low', max_calls=20)
            run = self.service.store.create_run('Analyze only the selected source.', cfg, {})
            jobs = [dict(key='prerequisite', prompt='source data'), dict(key='analysis', prompt='Summarize selected input.', analysis_inputs=self.contract, depends_on=['prerequisite']), dict(key='review', role='reviewer', prompt='Review complete candidate.', depends_on=['analysis'])]
            ids = self.service.store.add_jobs(run, jobs)
            self.service.store.control(run, 'resume')
            prerequisite = self.service.store.claim(run, 'fixture-native-owner', 1, lease_s=30)[0]
            self.service.store.complete(prerequisite['id'], prerequisite['lease'], dict(ok=True, output={'text': 'first prerequisite bytes'}))
            return (run, ids)
        run, ids = setup_dependency_run()
        self.execute_next(run)
        self.execute_next(run)
        reader, readerids = setup_dependency_run()
        self.assertEqual(self.lookup(readerids[1])['status'], 'CACHE_MATCH')
        row = self.service.store.job(readerids[0])
        changed = dict(row['result'])
        changed['output'] = {'text': 'different prerequisite bytes'}
        self.service.store.db.execute('UPDATE jobs SET result=? WHERE id=?', (cache.encoded(changed).decode(), readerids[0]))
        self.assertNotEqual(self.lookup(readerids[1])['status'], 'CACHE_MATCH')
        self.service.store.db.execute('UPDATE jobs SET result=? WHERE id=?', (cache.encoded(row['result']).decode(), readerids[0]))
        original = cache.Prepared.verify

        def drift(prepared):
            self.service.store.db.execute('UPDATE jobs SET result=? WHERE id=?', (cache.encoded(changed).decode(), readerids[0]))
            return original(prepared)
        with patch.object(cache.Prepared, 'verify', drift):
            self.assertNotEqual(self.lookup(readerids[1])['status'], 'CACHE_MATCH')

    def test_unsupported_closure_fails_typed_before_model_and_retained_has_no_admission(self):
        run, ids = self.new_run()
        realrunner = self.provider.runner

        def denied(argv, **kwargs):
            if 'sandbox' in argv:
                return (1, b'', b'owned denial', 'NONE')
            return realrunner(argv, **kwargs)
        self.provider.runner = denied
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'fixture-native-owner', 1, lease_s=30)[0]
        result = self.service.runtime._execute(job, self.service.store.run(run))
        self.assertEqual(result['error'], 'FLOW_ANALYSIS_READ_CLOSURE_UNAVAILABLE')
        self.assertFalse(any(('exec' in args and '--help' not in args for args in self.invocations)))
        self.provider.runner = realrunner
        source, ids, body = self.accepted()
        retained, rids = self.new_run(review=True)
        accepted_output = dict(ok=True, output=body['output'])
        self.service.store.db.execute("UPDATE jobs SET state='COMPLETED',remaining=0,attempts=0,result=? WHERE id=?", (cache.encoded(accepted_output).decode(), rids[0]))
        self.service.store.db.execute("UPDATE jobs SET state='READY',remaining=0 WHERE id=?", (rids[1],))
        self.execute_next(retained)
        count = self.service.store.db.execute("SELECT COUNT(*) FROM flow_analysis_records WHERE kind='accepted' AND job_id=?", (rids[0],)).fetchone()[0]
        self.assertEqual(count, 0)
        self.contract['sources'][0]['relative'] = 'auth.json'
        (self.workspace / 'auth.json').write_text('{"owned":"not a secret"}')
        run, ids = self.new_run(review=False)
        self.assertNotEqual(self.lookup(ids[0])['status'], 'CACHE_MATCH')

    def test_real_installed_cli_selected_read_closure_no_model(self):
        binary = windows_codex_binary() if os.name == 'nt' else None
        if not binary:
            self.skipTest('installed native Windows CLI unavailable')
        canonical_probe = load('selected_canonical_process_helper', ROOT / 'backend/flow_providers.py')
        native_diagnostic = []

        def native_runner(*args, **kwargs):
            value = canonical_probe._run_isolated(*args, **kwargs)
            if value[0]:
                native_diagnostic.append(value[2].decode('utf-8', 'replace')[:2000])
            return value
        provider = CodexProvider(binary=binary, codex_home=self.home, workspace_root=self.workspace, runner=native_runner)
        self.registry.providers['codex'] = provider
        self.service.analysis_cache.providers = self.registry
        run, ids = self.new_run(review=False)
        job = self.service.store.job(ids[0])
        current = self.service.store.run(run)
        current = dict(current, calls=current['calls'] + 1)
        prepared = self.service.analysis_cache.prepare(job, current, self.service.runtime._context(job, current))
        prepared.materialize()
        scratch = self.root / 'actual-attempt'
        scratch.mkdir()
        try:
            result = prepared.preflight(provider, scratch=scratch, env=_environment(self.home, scratch), cancelled=lambda: False, deadline=time.monotonic() + 25)
            self.assertEqual(result, '', native_diagnostic)
            self.assertTrue(prepared.closed)
            FACTS['native_read_closure'] = dict(selected_read=True, outside_source_denied=True, unrelated_scratch_denied=True, selected_write_denied=True, model_calls=0, binary=prepared.producer['cli'], strict_config='EXEC_ONLY_SANDBOX_REJECTS_FLAG')
            prepared.verify()
            clean = self.root / 'feature-home'
            clean.mkdir()
            feature_policy = [p for p in prepared.policy(provider, scratch) if p != '--strict-config']
            args = [binary, *feature_policy, 'features', 'list']
            code, out, _, trigger = canonical_probe._run_isolated(args, cwd=scratch, env=_environment(clean, scratch), timeout=10, max_output_bytes=32768, cancelled=lambda: False, scratch=scratch)
            self.assertEqual((code, trigger), (0, 'NONE'))
            lines = {x.split()[0]: x.split()[-1] for x in out.decode().splitlines() if x.split()}
            for feature in ('shell_tool', 'code_mode', 'code_mode_host', 'workspace_dependencies', 'skill_search'):
                self.assertEqual(lines.get(feature), 'false', feature)
            FACTS['installed_effective_features'] = {f: lines.get(f) for f in ('shell_tool', 'unified_exec', 'code_mode', 'code_mode_host', 'workspace_dependencies', 'skill_search')}
        finally:
            prepared.release()
        self.assertFalse(any(self.service.analysis_cache.snapshot_root.iterdir()))

    def test_blocked_cli_hash_keeps_gui_heartbeat_detail_and_status_responsive(self):
        from PySide6.QtCore import QTimer
        app = qt_app
        source, ids, body = self.accepted()
        run, reader = self.new_run(review=False)
        entered, released = (threading.Event(), threading.Event())
        original = cache.binary_version

        def blocked(path):
            entered.set()
            if not released.wait(5):
                raise AssertionError('owned blocked read not released')
            return original(path)
        ticks = []
        timer = QTimer()
        timer.setInterval(5)
        timer.timeout.connect(lambda: ticks.append(time.monotonic()))

        def progress(future):
            self.assertTrue(entered.wait(2))
            timer.start()
            start = time.monotonic()
            reads = 0
            while time.monotonic() - start < 0.08:
                detail = self.service._public_job(self.service.store.job(reader[0]), True)
                self.service.status(run)
                reads += 1
                app.processEvents()
                time.sleep(0.003)
            timer.stop()
            self.assertGreaterEqual(len(ticks), 4)
            self.assertGreaterEqual(reads, 4)
            self.assertFalse(detail['analysis_cache']['current_freshness_proven'])
            self.assertLess(time.monotonic() - start, 0.5)
            FACTS.setdefault('blocked_read_responsiveness', []).append(dict(heartbeat_ticks=len(ticks), detail_status_reads=reads, seconds=round(time.monotonic() - start, 3)))
            released.set()
            future.result(timeout=3)
        with patch.object(cache, 'binary_version', blocked):
            try:
                progress(self.pool.submit(self.service.lookup_selected_analysis, reader[0]))
            finally:
                released.set()
                timer.stop()
        entered.clear()
        released.clear()
        ticks.clear()
        with patch.object(cache, 'binary_version', blocked):
            try:
                review = self.service.store.job(ids[1])
                progress(self.pool.submit(self.service.analysis_cache.accept, review))
            finally:
                released.set()
                timer.stop()
