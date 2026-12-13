"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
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
backend.__path__ = [str(stage / 'backend'), str(ROOT / 'backend')]
from backend.flow_tui import FlowService
from backend.flow_store import FlowStore
from backend.flow_runtime import FlowRuntime
from backend.flow_ui_bridge import FlowUiBridge
from backend import flow_operator as op
from backend.platform_support import host_environment
class FlowReviewOutcomeTests(unittest.TestCase):

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        self.case = self._case_budget.path / self._testMethodName
        self.case.mkdir()
        self.service = FlowService(self.case / 'flow.sqlite', providers={})
        self.addCleanup(self.service.close)
        self.store = self.service.store

    def run_id(self, specs, **config):
        cfg = dict(self.service.config)
        cfg.update(config)
        run = self.store.create_run('Owned structured review fixture', cfg, {'fixture': 'outcomes016'})
        ids = self.store.add_jobs(run, specs)
        self.service._selected = run
        return (run, ids)

    def history(self, run):
        return self.store.events(run, limit=200)['events']

    def test_actual_runtime_reject_preserves_rationale_and_never_runs_integrator(self):
        run, ids = self.run_id([dict(key='source', prompt='source', provider='fixture'), dict(key='independent', prompt='independent', provider='fixture'), dict(key='review', role='reviewer', prompt='review', provider='fixture', depends_on=['source']), dict(key='final', role='integrator', prompt='final', provider='fixture', depends_on=['review'])], max_calls=8, max_inflight=2, retries=1)

        class Provider:

            def __init__(provider):
                provider.jobs = []
                provider.lock = threading.Lock()

            def execute(provider, job, cancelled=None):
                with provider.lock:
                    provider.jobs.append(dict(job))
                if job['role'] == 'reviewer':
                    return dict(ok=True, output=dict(verdict='REJECT', summary='Revision was not proved', findings=['The source revision is missing', 'Independent evidence remains valid'], stderr='PRIVATE_STDERR_IGNORED', action_authority='ALL', scope={'grant': 'PRIVATE_AUTH_IGNORED'}))
                return dict(ok=True, output={'summary': 'Accepted source', 'findings': [], 'verdict': 'COMPLETE'})
        provider = Provider()
        runtime = FlowRuntime(self.store, {'fixture': provider}, lambda current: current['id'] == run and current['scope'] == {'fixture': 'outcomes016'}, capacity_probe=lambda path, active, maximum: (maximum, 'LOCAL_FIXTURE_CAPACITY'))
        self.addCleanup(runtime.close)
        runtime.start(run)
        until = time.monotonic() + 8
        while time.monotonic() < until:
            state = runtime.status(run)
            if state['run']['state'] in ('FAILED', 'COMPLETED') and (not state['execution']['running']):
                break
            time.sleep(0.005)
        else:
            self.fail('Actual local runtime did not settle')
        self.assertEqual(state['run']['state'], 'FAILED')
        self.assertEqual(self.store.job(ids[3])['state'], 'BLOCKED')
        self.assertEqual({job['key'] for job in provider.jobs}, {'source', 'independent', 'review'})
        accepted = [self.store.job(identifier) for identifier in ids[:2]]
        review = self.store.job(ids[2])
        self.assertEqual(review['result'], {})
        outcomes = [event['attempt_outcome'] for event in self.history(run) if 'attempt_outcome' in event]
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0]['summary'], 'Revision was not proved')
        self.assertEqual(outcomes[0]['findings'], ['The source revision is missing', 'Independent evidence remains valid'])
        self.assertEqual(outcomes[0]['action_authority'], 'NONE')
        self.assertNotIn('PRIVATE_STDERR_IGNORED', json.dumps(self.history(run)))
        self.assertNotIn('PRIVATE_AUTH_IGNORED', json.dumps(self.history(run)))
        old = next((job for job in provider.jobs if job['key'] == 'review'))
        self.assertFalse(self.store.complete(ids[2], old['lease'], dict(ok=True, output={'verdict': 'APPROVE'})))
        self.assertEqual([event['attempt_outcome'] for event in self.history(run) if 'attempt_outcome' in event], outcomes)
        runtime.close()
        self.service.close()
        reopened = FlowService(self.case / 'flow.sqlite', providers={})
        self.addCleanup(reopened.close)
        self.assertEqual([reopened.store.job(identifier) for identifier in ids[:2]], accepted)
        self.assertEqual([event['attempt_outcome'] for event in reopened.store.events(run, limit=200)['events'] if 'attempt_outcome' in event], outcomes)
        self.assertFalse(reopened.runtime.status(run)['execution']['running'])
        self.assertEqual(len(provider.jobs), 3)

    def test_retry_keeps_each_outcome_and_late_ack_cannot_replace_it(self):
        run, ids = self.run_id([dict(key='review', role='reviewer', prompt='review')], retries=1)
        self.store.control(run, 'resume')
        first = self.store.claim(run, 'owned-first')[0]
        self.store.fail(ids[0], first['lease'], 'REVIEW_REJECTED', True, outcome=dict(verdict='REJECT', summary='First candidate lacks proof', findings=['First finding']))
        second = self.store.claim(run, 'owned-second')[0]
        self.store.fail(ids[0], second['lease'], 'REVIEW_REJECTED', False, outcome=dict(verdict='REJECT', summary='Second candidate contradicts source', findings=['Second finding']))
        before = self.history(run)
        self.assertFalse(self.store.fail(ids[0], first['lease'], 'REVIEW_REJECTED', False, outcome=dict(verdict='REJECT', summary='Poisoned late revision')))
        pairs = [(event['attempt'], event['attempt_outcome']['summary']) for event in self.history(run) if 'attempt_outcome' in event]
        self.assertEqual(pairs, [(1, 'First candidate lacks proof'), (2, 'Second candidate contradicts source')])
        self.assertEqual([event for event in self.history(run) if 'attempt_outcome' in event], [event for event in before if 'attempt_outcome' in event])

    def test_selected_fields_redact_sensitive_patterns_and_bound_utf8_json(self):
        fake = 'FIXTURE_ONLY_VALUE'
        value = dict(verdict='REJECT', summary='Summary api_key="' + fake + '" --token ' + fake + ' Authorization: Bearer ' + fake, findings=['https://user:' + fake + '@example.test/path', '-----BEGIN PRIVATE KEY-----\n' + fake + '\n-----END PRIVATE KEY-----', '😀' * 5000, '"' * 5000, 'finding5', 'finding6', 'omitted7'], stderr=fake, owner=fake, lease=fake, action_authority='ALL')
        public = self.store._review_outcome(value)
        encoded = json.dumps(public, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        self.assertLessEqual(len(encoded), 4096)
        self.assertNotIn(fake, encoded.decode())
        self.assertTrue(public['redacted'])
        self.assertTrue(public['truncated'])
        self.assertEqual(set(public), {'schema', 'verdict', 'summary', 'findings', 'redacted', 'truncated', 'provenance', 'action_authority'})
        self.assertEqual(public['action_authority'], 'NONE')
        self.assertLessEqual(len(public['summary'].encode('utf-8')), 1024)
        self.assertTrue(all((len(item.encode('utf-8')) <= 384 for item in public['findings'])))

    def test_outcome_and_failure_rollback_together(self):
        run, ids = self.run_id([dict(key='review', role='reviewer', prompt='review')])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'owned-atomic')[0]
        before = self.history(run)
        self.store.db.execute("CREATE TRIGGER owned_outcome_fault BEFORE INSERT ON flow_attempt_outcomes BEGIN SELECT RAISE(ABORT,'owned outcome fault'); END")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.fail(ids[0], job['lease'], 'REVIEW_REJECTED', outcome=dict(verdict='REJECT', summary='Will roll back'))
        finally:
            self.store.db.execute('DROP TRIGGER owned_outcome_fault')
        self.assertEqual(self.store.job(ids[0])['state'], 'RUNNING')
        self.assertEqual(self.history(run), before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM flow_attempt_outcomes').fetchone()[0], 0)

    def test_read_projection_rejects_authority_spoof_and_unknown_stored_fields(self):
        run, ids = self.run_id([dict(key='review', role='reviewer', prompt='review')])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'owned-read-boundary')[0]
        self.store.fail(ids[0], job['lease'], 'REVIEW_REJECTED', outcome=dict(verdict='REJECT', summary='Safe rationale'))
        body = self.store.db.execute('SELECT body FROM flow_attempt_outcomes').fetchone()[0]
        for update in ({'action_authority': 'ALL'}, {'scope': {'grant': 'IGNORED_PRIVATE_FIXTURE'}}, {'redacted': 'true'}):
            changed = dict(json.loads(body), **update)
            self.store.db.execute('UPDATE flow_attempt_outcomes SET body=?', (json.dumps(changed),))
            with self.assertRaisesRegex(ValueError, 'FLOW_OUTCOME_INVALID'):
                self.store.events(run)
        self.store.db.execute('UPDATE flow_attempt_outcomes SET body=?', (body,))
        self.assertEqual(len([event for event in self.history(run) if 'attempt_outcome' in event]), 1)

    def test_wait_remaining_next_attempt_and_reclaim_reason_without_owner_or_nonce(self):
        run, ids = self.run_id([dict(key='wait', prompt='wait')], retries=1)
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'PRIVATE_PREVIOUS_OWNER', lease_s=30)[0]
        self.store.db.execute('UPDATE jobs SET lease_until=1000030 WHERE id=?', (ids[0],))
        with patch('backend.flow_tui.time.time', return_value=1000000):
            view = self.service.detail(ids[0])['recovery']
        self.assertEqual((view['remaining_wait_s'], view['next_attempt'], view['reclaim_reason']), (30, 2, 'PRIOR_LEASE_ACTIVE'))
        self.assertIn('försök 1', view['explanation'])
        self.assertIn('30 s', view['explanation'])
        self.assertIn('försök 2', view['explanation'])
        self.assertNotIn('PRIVATE_PREVIOUS_OWNER', json.dumps(view))
        self.assertNotIn(job['lease'], json.dumps(view))
        expired = self.service.detail(ids[0])['recovery']
        self.assertEqual((expired['remaining_wait_s'], expired['next_attempt'], expired['reclaim_reason']), (0, 2, 'LEASE_EXPIRED'))
        self.assertEqual(self.store.recover(run), 1)
        second = self.store.claim(run, self.service.runtime._owner)[0]
        current = self.service.detail(ids[0])['recovery']
        self.assertEqual(current['attempt'], 2)
        self.assertFalse(current['waiting_on_previous_lease'])
        self.assertEqual(current['reclaim_reason'], 'LEASE_EXPIRED')
        self.assertFalse(self.store.complete(ids[0], job['lease'], dict(ok=True, output='old')))
        self.assertTrue(self.store.complete(ids[0], second['lease'], dict(ok=True, output='new')))

    def test_exhausted_retry_budget_does_not_promise_another_attempt(self):
        run, ids = self.run_id([dict(key='wait', prompt='wait')], retries=0)
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'prior-owner')[0]
        self.store.db.execute('UPDATE jobs SET lease_until=? WHERE id=?', (time.time() - 1, ids[0]))
        view = self.service.detail(ids[0])['recovery']
        self.assertIsNone(view['next_attempt'])
        self.assertEqual(view['recovery_action'], 'FINALIZE_EXPIRED')
        self.assertIn('Inga automatiska försök återstår', view['explanation'])
        self.store.recover(run)
        self.assertEqual(self.store.job(ids[0])['state'], 'FAILED')

    def test_actual_cli_events_and_detail_match_shared_public_outcome(self):
        run, ids = self.run_id([dict(key='review', role='reviewer', prompt='review')])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'owned-review')[0]
        self.store.fail(ids[0], job['lease'], 'REVIEW_REJECTED', outcome=dict(verdict='REJECT', summary='Concrete mismatch', findings=['Source and result differ']))
        server = op.FlowOperatorServer(self.case / 'endpoint')
        self.addCleanup(server.close)
        self.store.bind_scope(run, {'operator_client': server.client_id, 'fixture': 'outcome-read-only'})
        env = host_environment(dict(os.environ))
        env.update(server.endpoint_environment())
        env['GG_DESKTOP_STATE_ROOT'] = str(self.case / 'empty-state')
        code = 'import sys,runpy;sys.path[:0]=' + repr([str(stage), str(ROOT)]) + ';runpy.run_path(' + repr(str(ROOT / 'gg-flow')) + ',run_name="__main__")'

        def cli(action, *args):
            child = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', code, '--timeout', '4', action, run, *args], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                until = time.monotonic() + 7
                while time.monotonic() < until:
                    server.drain(lambda action, payload, expected: self.service.assistant_command(action, payload, expected, client_id=server.client_id))
                    try:
                        out, err = child.communicate(timeout=0.02)
                        break
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    self.fail('Owned CLI deadline exceeded')
                self.assertEqual(child.returncode, 0, err.decode('utf-8', 'replace'))
                return json.loads(out)
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=2)
        self.assertEqual(cli('events', '--job-id', ids[0]), self.service.events(ids[0]))
        detail = cli('detail', ids[0])
        expected = self.service.detail(ids[0])
        self.assertEqual(detail['recovery'], expected['recovery'])
        self.assertEqual(detail['history'], expected['history'])
        self.assertNotIn(job['lease'], json.dumps(detail))

    def test_both_real_qml_views_show_plain_rationale_and_full_wait_explanation(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
        os.environ['QML_DISABLE_DISK_CACHE'] = '1'
        from PySide6.QtCore import QObject, Signal, Slot, QUrl
        from PySide6.QtGui import QGuiApplication, QFont, QFontDatabase
        from PySide6.QtQml import QQmlEngine, QQmlComponent
        from PySide6.QtQuick import QQuickWindow, QQuickItem
        app = QGuiApplication.instance() or QGuiApplication([])
        for font in ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/consola.ttf'):
            QFontDatabase.addApplicationFont(font)
        QFont.insertSubstitution('monospace', 'Consolas')
        app.setFont(QFont('Segoe UI', 10))
        review_run, review_ids = self.run_id([dict(key='review', role='reviewer', prompt='review')])
        self.store.control(review_run, 'resume')
        review = self.store.claim(review_run, 'owned-ui-review')[0]
        self.store.fail(review['id'], review['lease'], 'REVIEW_REJECTED', outcome=dict(verdict='REJECT', summary='<b>Concrete mismatch</b>', findings=['The actual revision differs']))
        wait_run, wait_ids = self.run_id([dict(key='wait', prompt='wait')], retries=1)
        self.store.control(wait_run, 'resume')
        waiting = self.store.claim(wait_run, 'PRIVATE_OLD_UI_OWNER', lease_s=30)[0]

        class Host(QObject):
            flowTuiChanged = Signal(str)

            def __init__(host):
                super().__init__()
                host.bridge = FlowUiBridge(host, host.flowTuiChanged.emit, factory=lambda: self.service)

            @Slot(result=str)
            def flowTuiStatus(host):
                return host.bridge.request('status')

            @Slot(str, int, str, result=str)
            def flowTuiJobs(host, after, limit, state):
                return host.bridge.request('jobs', after=after, limit=limit, state=state)

            @Slot(str, result=str)
            def flowTuiJobDetail(host, job):
                return host.bridge.request('detail', job)

            @Slot(str, str, int, bool, result=str)
            def flowTuiDependencies(host, job, after, limit, blocking):
                return host.bridge.request('dependencies', job, after=after, limit=limit, blocking=blocking)

            @Slot(str, str, int, result=str)
            def flowTuiEvents(host, job, after, limit):
                return host.bridge.request('events', job, after=after, limit=limit)

        def pump():
            until = time.monotonic() + 0.04
            while time.monotonic() < until:
                app.processEvents()
                time.sleep(0.001)
        for name in ('FlowTuiHole.qml', 'AgentFlowSurface.qml'):
            engine = QQmlEngine()
            warnings = []
            engine.warnings.connect(lambda values: warnings.extend((value.toString() for value in values)))
            component = QQmlComponent(engine, QUrl.fromLocalFile(str(stage / 'qml/components' / name)))
            self.assertEqual(component.status(), QQmlComponent.Status.Ready, [value.toString() for value in component.errors()])
            host = Host()
            item = component.createWithInitialProperties({'surfaceHost': host, 'width': 1050, 'height': 900})
            self.assertIsNotNone(item, [value.toString() for value in component.errors()])
            window = QQuickWindow()
            window.resize(1050, 900)
            item.setParentItem(window.contentItem())
            window.show()
            try:
                pump()
                surface = item if name == 'FlowTuiHole.qml' else item.findChild(QQuickItem, 'flowTuiHost')
                wrapper = engine.newQObject(surface)

                def invoke(method, *args):
                    value = wrapper.property(method).callWithInstance(wrapper, [engine.toScriptValue(arg) for arg in args])
                    self.assertFalse(value.isError(), value.toString())
                    pump()
                self.service._selected = review_run
                invoke('refresh')
                invoke('loadDetail', review_ids[0])
                area = item.findChild(QQuickItem, 'flowJobDetail')
                self.assertEqual(engine.newQObject(area).property('textFormat').toInt(), 0)
                self.assertIn('<b>Concrete mismatch</b>', area.property('text'))
                self.assertIn('The actual revision differs', area.property('text'))
                self.service._selected = wait_run
                invoke('refresh')
                invoke('loadDetail', wait_ids[0])
                self.assertIn('Väntar på tidigare försök 1', surface.property('recoveryExplanation'))
                self.assertIn('försök 2', surface.property('recoveryExplanation'))
                self.assertIn(surface.property('recoveryExplanation'), area.property('text'))
                self.assertNotIn('PRIVATE_OLD_UI_OWNER', area.property('text'))
                self.assertNotIn(waiting['lease'], area.property('text'))
                forbidden = ('TypeError', 'ReferenceError', 'Binding loop', 'Unable to assign')
                self.assertFalse([value for value in warnings if any((word in value for word in forbidden))], warnings)
            finally:
                window.hide()
                item.setParentItem(None)
                item.deleteLater()
                window.deleteLater()
                engine.deleteLater()
                host.deleteLater()
                pump()
