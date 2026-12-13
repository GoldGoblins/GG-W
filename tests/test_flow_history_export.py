"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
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
import backend
backend.__path__ = [str(stage / 'backend'), *backend.__path__]
from backend.flow_store import FlowStore
from backend.flow_tui import FlowService
from backend import flow_history_export as exporter
from backend import flow_operator as operator
class FlowHistoryExportTests(unittest.TestCase):

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        self.budget = ArtifactBudget(self._case_budget.path)
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.store = FlowStore(self.budget.path / 'events.sqlite')
        self.addCleanup(self.store.close)
        self.run = self.store.create_run('Owned public log fixture', {}, {})
        self.ids = self.store.add_jobs(self.run, [dict(key=f'source-{i}', prompt='owned') for i in range(8)])
        self.target = self.budget.path / 'history.jsonl'
        self.calls = []
        self.before = self.store.snapshot(self.run)

    def fetch(self, payload, left):
        self.assertGreater(left, 0)
        self.calls.append(dict(payload))
        return self.store.events(payload['run_id'], job_id=payload.get('job_id', ''), after=payload['after'], limit=2, through=payload.get('through'))

    def export(self, fetch=None, **kwargs):
        return exporter.export_history(self.run, self.target, fetch or self.fetch, **kwargs)

    def assert_clean(self, result, reason):
        self.assertEqual(result['status'], 'ERROR')
        self.assertEqual(result['reason'], reason)
        self.assertFalse(result['execution_mutated'])
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.budget.path.glob('.gg-flow-log-*')), [])
        self.assertEqual(self.store.snapshot(self.run), self.before)
        self.budget.check_budget()

    def records(self):
        return [json.loads(line) for line in self.target.read_text(encoding='utf-8').splitlines()]

    def test_actual_sqlite_ordered_pages_and_separate_export_receipt(self):
        result = self.export()
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertFalse(result['execution_mutated'])
        records = self.records()
        self.assertEqual(records[0]['record'], 'begin')
        self.assertEqual(records[-1]['record'], 'end')
        events = records[1:-1]
        self.assertEqual(len(events), result['events'])
        self.assertGreater(len(self.calls), 1)
        self.assertEqual([e['cursor'] for e in events], sorted((e['cursor'] for e in events)))
        self.assertEqual(events[-1]['cursor'], result['through_cursor'])
        self.assertTrue(records[0]['history_complete_from_start'])
        self.assertEqual(self.store.snapshot(self.run), self.before)
        self.assertEqual(list(self.budget.path.glob('.gg-flow-log-*')), [])

    def test_concurrent_append_does_not_extend_initial_export_span(self):
        first = True

        def fetch(payload, left):
            nonlocal first
            page = self.fetch(payload, left)
            if first:
                first = False
                self.store.add_jobs(self.run, [dict(key='appended-after-capture', prompt='later')])
            return page
        result = self.export(fetch)
        self.assertEqual(result['status'], 'EXPORTED')
        cursors = [r['cursor'] for r in self.records()[1:-1]]
        current = self.store.events(self.run, limit=200)
        self.assertLess(result['through_cursor'], current['through_cursor'])
        self.assertEqual(max(cursors), result['through_cursor'])
        self.assertTrue(all((c['through'] == result['through_cursor'] for c in self.calls[1:])))

    def test_job_filter_and_empty_span_are_explicit(self):
        result = self.export(job_id=self.ids[0])
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertTrue(all((r['job_id'] == self.ids[0] for r in self.records()[1:-1])))
        self.target.unlink()
        result = self.export(after=result['through_cursor'], job_id=self.ids[0])
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertEqual(result['events'], 0)
        self.assertIsNone(self.records()[-1]['last_cursor'])

    def test_existing_destination_is_never_overwritten_or_fetched(self):
        self.target.write_text('user-owned previous export', encoding='utf-8')
        result = self.export()
        self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_DESTINATION_INVALID')
        self.assertEqual(self.target.read_text(), 'user-owned previous export')
        self.assertFalse(self.calls)
        self.assertEqual(self.store.snapshot(self.run), self.before)

    def test_publication_race_preserves_foreign_file_and_reports_write_failure(self):

        def fetch(payload, left):
            page = self.fetch(payload, left)
            if not self.target.exists():
                self.target.write_text('concurrent user file', encoding='utf-8')
            return page
        result = self.export(fetch)
        self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_WRITE_FAILED')
        self.assertIs(result['published'], False)
        self.assertEqual(self.target.read_text(), 'concurrent user file')
        self.assertEqual(list(self.budget.path.glob('.gg-flow-log-*')), [])

    def test_read_failure_has_own_status_and_cleans_partial_scratch(self):

        def fetch(payload, left):
            if self.calls:
                raise OSError('private-error-value-must-not-be-exported')
            return self.fetch(payload, left)
        result = self.export(fetch)
        self.assert_clean(result, 'FLOW_LOG_EXPORT_READ_FAILED')
        self.assertNotIn('private-error', json.dumps(result))

    def test_disk_failure_keeps_job_and_cleans_unpublished_artifact(self):
        with patch('os.fsync', side_effect=OSError('owned simulated disk failure')):
            result = self.export()
        self.assert_clean(result, 'FLOW_LOG_EXPORT_WRITE_FAILED')

    def test_byte_budget_and_total_deadline_have_own_status(self):
        self.assert_clean(self.export(max_bytes=20), 'FLOW_LOG_EXPORT_LIMIT')
        now = [0.0]

        def fetch(payload, left):
            page = self.fetch(payload, left)
            now[0] = 2.0
            return page
        result = self.export(fetch, timeout_s=1, clock=lambda: now[0])
        self.assert_clean(result, 'FLOW_LOG_EXPORT_TIMEOUT')

    def test_extra_private_fields_and_nonprogressing_cursor_are_rejected(self):

        def private(payload, left):
            page = self.fetch(payload, left)
            page['events'][0]['api_key'] = 'not-a-real-key-owned-fixture'
            return page
        self.assert_clean(self.export(private), 'FLOW_LOG_EXPORT_EVIDENCE_INVALID')
        self.calls.clear()

        def stuck(payload, left):
            page = self.fetch(payload, left)
            page['next_cursor'] = payload['after']
            return page
        self.assert_clean(self.export(stuck), 'FLOW_LOG_EXPORT_EVIDENCE_INVALID')
        self.assertEqual(len(self.calls), 1)

    def test_changed_watermark_and_foreign_event_are_rejected(self):

        def changed(payload, left):
            page = self.fetch(payload, left)
            if 'through' in payload:
                page['through_cursor'] += 1
            return page
        self.assert_clean(self.export(changed), 'FLOW_LOG_EXPORT_EVIDENCE_CHANGED')
        self.calls.clear()

        def foreign(payload, left):
            page = self.fetch(payload, left)
            page['events'][0]['run_id'] = 'foreign-owned-fixture'
            return page
        self.assert_clean(self.export(foreign), 'FLOW_LOG_EXPORT_EVIDENCE_INVALID')

    def test_unknown_publication_is_not_replayed_or_deleted(self):
        from backend import package_transfer
        publish = package_transfer._publish_new
        calls = []

        def moved_then_failed(source, target):
            calls.append(1)
            publish(source, target)
            raise OSError('simulated post-publication failure')
        with patch.object(package_transfer, '_publish_new', moved_then_failed):
            result = self.export()
        self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_PUBLISHED_UNCONFIRMED')
        self.assertEqual(result['published'], 'UNKNOWN')
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.records()[-1]['record'], 'end')
        self.assertEqual(self.store.snapshot(self.run), self.before)

    def test_premature_terminal_page_cannot_claim_complete_export(self):

        def early_end(payload, left):
            page = self.fetch(payload, left)
            page['truncated'] = False
            page['next_cursor'] = None
            return page
        self.assert_clean(self.export(early_end), 'FLOW_LOG_EXPORT_EVIDENCE_INVALID')

    def test_post_publication_cleanup_error_never_invites_blind_retry(self):
        original = tempfile.TemporaryDirectory

        class BrokenCleanup:

            def __init__(self, *args, **kwargs):
                self.owned = original(*args, **kwargs)

            def __enter__(self):
                return self.owned.__enter__()

            def __exit__(self, *args):
                self.owned.__exit__(*args)
                raise OSError('owned simulated cleanup failure')
        with patch.object(tempfile, 'TemporaryDirectory', BrokenCleanup):
            result = self.export()
        self.assertEqual(result['reason'], 'FLOW_LOG_EXPORT_PUBLISHED_UNCONFIRMED')
        self.assertIs(result['published'], True)
        self.assertEqual(self.records()[-1]['record'], 'end')
        self.assertEqual(self.store.snapshot(self.run), self.before)

    def test_directory_sync_warning_preserves_successful_file_export(self):
        with patch('backend.platform_files.sync_directory', side_effect=OSError('owned sync failure')):
            result = self.export()
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertEqual(result['durability'], 'DIRECTORY_SYNC_UNCONFIRMED')
        self.assertTrue(self.target.exists())
        self.assertEqual(self.store.snapshot(self.run), self.before)

    def test_real_cli_uses_existing_exact_run_events_transport(self):
        server = operator.FlowOperatorServer(self.budget.path / 'endpoint')
        self.addCleanup(server.close)
        service = FlowService(self.budget.path / 'service.sqlite', providers={})
        self.addCleanup(service.close)
        run = service.store.create_run('Owned CLI export', {}, {'operator_client': server.client_id})
        service.store.add_jobs(run, [dict(key='owned-cli-data', prompt='fixture')])
        before = service.store.snapshot(run)
        env = dict(os.environ)
        env.update(server.endpoint_environment())
        env['GG_DESKTOP_STATE_ROOT'] = str(self.budget.path / 'empty-state')
        code = 'import sys,runpy;sys.path[:0]=' + repr([str(stage), str(ROOT)]) + ';import backend;backend.__path__=[' + repr(str(stage / 'backend')) + ',*backend.__path__];runpy.run_path(' + repr(str(ROOT / 'gg-flow')) + ',run_name="__main__")'
        process = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', code, '--timeout', '4', 'export-events', run, str(self.target)], env=env, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def cleanup():
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=3)
        self.addCleanup(cleanup)
        deadline = time.monotonic() + 7
        while process.poll() is None and time.monotonic() < deadline:
            server.drain(lambda action, payload, expected: service.assistant_command(action, payload, expected, client_id=server.client_id))
            time.sleep(0.005)
        stdout, stderr = process.communicate(timeout=2)
        self.assertEqual(process.returncode, 0, stderr.decode('utf-8', 'replace'))
        result = json.loads(stdout)
        self.assertEqual(result['status'], 'EXPORTED')
        self.assertFalse(result['execution_mutated'])
        self.assertTrue(all((r.get('run_id', run) == run for r in self.records())))
        self.assertEqual(service.store.snapshot(run), before)
        self.assertNotIn('operator_client', self.target.read_text(encoding='utf-8'))
