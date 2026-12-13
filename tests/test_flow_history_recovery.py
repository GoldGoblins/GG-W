"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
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
from backend.flow_tui import FlowService
from backend.flow_store import FlowStore
from backend.flow_ui_bridge import FlowUiBridge
from backend import flow_operator as op
from backend.platform_support import host_environment
class FlowHistoryRecoveryTests(unittest.TestCase):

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
        run = self.store.create_run('Owned recovery fixture', cfg, {'fixture': 'recovery016'})
        ids = self.store.add_jobs(run, specs)
        self.service._selected = run
        return (run, ids)

    def events(self, run, job=''):
        rows = []
        after = 0
        while True:
            page = self.store.events(run, job_id=job, after=after, limit=7)
            rows.extend(page['events'])
            if page['next_cursor'] is None:
                return rows
            after = page['next_cursor']

    def test_prior_attempt_rejection_is_durable_deduped_and_preserves_accepted_work(self):
        run, ids = self.run_id([dict(key='keep', prompt='keep'), dict(key='retry', prompt='retry')], max_inflight=2, retries=1)
        self.store.control(run, 'resume')
        keep, first = self.store.claim(run, 'owned-first', 2)
        self.assertTrue(self.store.complete(keep['id'], keep['lease'], {'ok': True, 'output': 'Accepted independently'}))
        accepted = self.store.job(ids[0])
        self.assertTrue(self.store.fail(first['id'], first['lease'], 'RATE_LIMIT', True))
        second = self.store.claim(run, 'owned-second')[0]
        self.assertEqual(second['attempts'], 2)
        before = self.store.job(ids[1])
        self.assertFalse(self.store.complete(first['id'], first['lease'], {'ok': True, 'output': 'Too late'}))
        self.assertEqual(self.store.job(ids[1]), before)
        self.assertEqual(self.store.job(ids[0]), accepted)
        rejected = [event for event in self.events(run) if event['kind'] == 'COMPLETE_REJECTED']
        self.assertEqual([(event['attempt'], event['reason']) for event in rejected], [(1, 'OLD_ATTEMPT')])
        count = len(self.events(run))
        self.assertFalse(self.store.complete(first['id'], first['lease'], {'ok': True, 'output': 'Repeated'}))
        self.assertEqual(len(self.events(run)), count)
        self.assertTrue(self.store.complete(second['id'], second['lease'], {'ok': True, 'output': 'Accepted retry'}))
        completed = self.store.job(ids[1])
        self.assertFalse(self.store.fail(second['id'], second['lease'], 'DEADLINE'))
        self.assertEqual(self.store.job(ids[1]), completed)
        history = self.events(run)
        self.service.close()
        reopened = FlowService(self.case / 'flow.sqlite', providers={})
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.store.events(run, limit=200)['events'], history)
        self.assertEqual(reopened.store.job(ids[0]), accepted)
        self.assertEqual(reopened.store.run(run)['scope'], {'fixture': 'recovery016'})
        private = json.dumps(history)
        self.assertNotIn(first['lease'], private)
        self.assertNotIn(second['lease'], private)
        self.assertNotIn('lease_fingerprint', private)

    def test_old_lease_wait_reclaim_reason_and_new_attempt_are_distinct(self):
        run, ids = self.run_id([dict(key='source', prompt='source')], max_inflight=1, retries=1)
        self.store.control(run, 'resume')
        first = self.store.claim(run, 'previous-process', lease_s=30)[0]
        detail = self.service.detail(ids[0])
        self.assertTrue(detail['recovery']['waiting_on_previous_lease'])
        self.assertFalse(detail['recovery']['reclaim_pending'])
        self.assertEqual(self.store.claim(run, 'new-process'), [])
        self.store.db.execute('UPDATE jobs SET lease_until=? WHERE id=?', (time.time() - 1, ids[0]))
        self.assertTrue(self.service.detail(ids[0])['recovery']['reclaim_pending'])
        self.assertEqual(self.store.recover(run), 1)
        second = self.store.claim(run, self.service.runtime._owner)[0]
        detail = self.service.detail(ids[0])
        self.assertFalse(detail['recovery']['waiting_on_previous_lease'])
        self.assertEqual(detail['recovery']['attempt'], 2)
        history = self.events(run, ids[0])
        reclaim = next((event for event in history if event['kind'] == 'LEASE_RECLAIMED'))
        self.assertEqual((reclaim['attempt'], reclaim['reason']), (1, 'LEASE_EXPIRED'))
        self.assertFalse(self.store.fail(ids[0], first['lease'], 'CANCELLED'))
        self.assertTrue(self.store.complete(ids[0], second['lease'], {'ok': True, 'output': 0}))

    def test_cancel_and_error_status_do_not_store_raw_error_payloads(self):
        run, ids = self.run_id([dict(key='work', prompt='work')], retries=0)
        self.store.control(run, 'resume')
        first = self.store.claim(run, 'owned-failure')[0]
        self.assertTrue(self.store.fail(ids[0], first['lease'], 'arbitrary fixture content PRIVATE_PAYLOAD'))
        history = self.events(run)
        failure = next((event for event in history if event['kind'] == 'RESULT_REJECTED'))
        self.assertEqual(failure['reason'], 'DETAIL_AVAILABLE')
        self.assertNotIn('PRIVATE_PAYLOAD', json.dumps(history))
        run2, ids2 = self.run_id([dict(key='cancel', prompt='cancel')])
        self.store.control(run2, 'resume')
        active = self.store.claim(run2, 'owned-cancel')[0]
        self.store.control(run2, 'cancel')
        decision = self.store.job(ids2[0])
        self.assertFalse(self.store.complete(ids2[0], active['lease'], {'ok': True, 'output': 'late'}))
        self.assertEqual(self.store.job(ids2[0]), decision)
        self.assertIn('ATTEMPT_CANCELLED', [event['kind'] for event in self.events(run2)])
        self.assertEqual(self.events(run2)[-1]['reason'], 'ALREADY_DECIDED')

    def test_failed_transaction_rolls_back_events_and_result_together(self):
        run, ids = self.run_id([dict(key='one', prompt='one')])
        self.store.control(run, 'resume')
        job = self.store.claim(run, 'owned-atomic')[0]
        before = self.events(run)
        self.store.db.execute("CREATE TRIGGER owned_history_fault AFTER UPDATE ON jobs WHEN NEW.state='COMPLETED' BEGIN SELECT RAISE(ABORT,'owned fault'); END")
        try:
            with self.assertRaises(Exception):
                self.store.complete(ids[0], job['lease'], {'ok': True, 'output': 'result'})
        finally:
            self.store.db.execute('DROP TRIGGER owned_history_fault')
        self.assertEqual(self.events(run), before)
        self.assertEqual(self.store.job(ids[0])['state'], 'RUNNING')
        self.assertEqual(self.store.job(ids[0])['result'], {})

    def test_legacy_history_is_explicitly_incomplete_and_validation_is_strict(self):
        run, ids = self.run_id([dict(key='legacy', prompt='legacy')])
        for name in ('flow_record_run', 'flow_record_run_change', 'flow_record_job', 'flow_record_job_change'):
            self.store.db.execute('DROP TRIGGER ' + name)
        self.store.db.execute('DROP TABLE flow_events')
        self.store.db.execute('DROP TABLE flow_attempt_identity')
        self.service.close()
        reopened = FlowService(self.case / 'flow.sqlite', providers={})
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.store.events(run)['events'], [])
        self.assertFalse(reopened.store.events(run)['history_complete_from_start'])
        self.assertEqual(reopened.store.events(run, through=0)['through_cursor'], 0)
        for values in ({'after': True}, {'after': -1}, {'after': 2 ** 63}, {'limit': True}, {'limit': 201}, {'through': True}, {'through': -1}, {'through': 1}):
            with self.assertRaises(ValueError):
                reopened.store.events(run, **values)
        other = reopened.store.create_run('different', {}, {})
        with self.assertRaisesRegex(ValueError, 'FLOW_JOB_UNKNOWN'):
            reopened.store.events(other, job_id=ids[0])

    def test_writer_open_before_history_migration_still_works_without_udf(self):
        spec = importlib.util.spec_from_file_location('frozen015_store', ROOT / 'backend/flow_store.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        path = self.case / 'before-migration.sqlite'
        old = legacy.FlowStore(path)
        self.addCleanup(old.close)
        run = old.create_run('Existing 015 writer', {}, {})
        ids = old.add_jobs(run, [dict(key='a', prompt='a'), dict(key='b', prompt='b', depends_on=['a'])])
        old.control(run, 'resume')
        job = old.claim(run, 'old-writer')[0]
        new = FlowStore(path)
        self.addCleanup(new.close)
        self.assertTrue(old.complete(ids[0], job['lease'], {'ok': True, 'output': 'Existing connection accepted'}))
        self.assertEqual(new.job(ids[1])['state'], 'READY')
        history = new.events(run)
        self.assertFalse(history['history_complete_from_start'])
        self.assertIn('RESULT_ACCEPTED', [row['kind'] for row in history['events']])

    def test_failed_history_migration_rolls_back_ddl_and_releases_writer_lock(self):
        spec = importlib.util.spec_from_file_location('frozen015_fault_store', ROOT / 'backend/flow_store.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        path = self.case / 'migration-fault.sqlite'
        old = legacy.FlowStore(path)
        self.addCleanup(old.close)
        old.db.execute('CREATE TABLE flow_events(cursor INTEGER PRIMARY KEY)')
        with self.assertRaises(Exception):
            FlowStore(path)
        self.assertIsNone(old.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='flow_attempt_identity'").fetchone())
        old.db.execute('BEGIN IMMEDIATE')
        old.db.execute('ROLLBACK')

    def test_cli_exact_run_cursor_and_public_projection_match_workspace(self):
        run, ids = self.run_id([dict(key='job-' + str(i), prompt='no execution') for i in range(260)])
        server = op.FlowOperatorServer(self.case / 'endpoint')
        self.addCleanup(server.close)
        self.store.bind_scope(run, {'operator_client': server.client_id, 'fixture': 'read-only'})
        env = host_environment(dict(os.environ))
        env.update(server.endpoint_environment())
        env['GG_DESKTOP_STATE_ROOT'] = str(self.case / 'empty-state')
        code = 'import sys,runpy;sys.path[:0]=' + repr([str(stage), str(ROOT)]) + ';runpy.run_path(' + repr(str(ROOT / 'gg-flow')) + ',run_name="__main__")'

        def cli(*args):
            child = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', code, '--timeout', '4', 'events', run, *args], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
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
                    self.fail('Owned CLI did not finish before deadline')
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
        first = cli('--limit', '17')
        self.assertEqual(first, self.service.events(limit=17))
        self.assertTrue(first['truncated'])
        second = cli('--after', str(first['next_cursor']), '--limit', '17')
        self.assertGreater(second['events'][0]['cursor'], first['events'][-1]['cursor'])
        seen = self.events(run)
        self.assertEqual(len({row['cursor'] for row in seen}), len(seen))
        self.assertEqual([row['cursor'] for row in seen], sorted((row['cursor'] for row in seen)))
        self.assertEqual(len([row for row in seen if row['kind'] == 'JOB_CREATED']), 260)
        jobpage = cli('--job-id', ids[0])
        self.assertTrue(all((row['job_id'] == ids[0] for row in jobpage['events'])))
        with self.assertRaisesRegex(ValueError, 'FLOW_OPERATOR_RUN_NOT_OWNED'):
            self.service.assistant_command('events', {'run_id': run}, None, client_id='different')
        self.assertNotIn('operator_client', json.dumps(first))
        self.assertNotIn('lease_fingerprint', json.dumps(first))
        watermark = first['through_cursor']
        self.store.add_jobs(run, [dict(key='appended-after-export-start', prompt='later')])
        self.assertGreater(self.store.events(run)['through_cursor'], watermark)
        frozen = []
        after = 0
        while True:
            page = cli('--after', str(after), '--through', str(watermark), '--limit', '83')
            self.assertEqual(page['through_cursor'], watermark)
            frozen.extend(page['events'])
            if page['next_cursor'] is None:
                break
            after = page['next_cursor']
        self.assertEqual(frozen, seen)

    def test_both_real_qml_surfaces_page_attempt_history_and_clear_changed_run(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
        os.environ['QML_DISABLE_DISK_CACHE'] = '1'
        from PySide6.QtCore import QObject, Signal, Slot, QUrl
        from PySide6.QtGui import QGuiApplication, QFont, QFontDatabase
        from PySide6.QtQml import QQmlEngine, QQmlComponent
        from PySide6.QtQuick import QQuickWindow, QQuickItem
        from backend.flow_ui_bridge import FlowUiBridge
        app = QGuiApplication.instance() or QGuiApplication([])
        for font in ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/consola.ttf'):
            QFontDatabase.addApplicationFont(font)
        QFont.insertSubstitution('monospace', 'Consolas')
        app.setFont(QFont('Segoe UI', 10))
        run, ids = self.run_id([dict(key='history', prompt='history')], retries=10, max_calls=20)
        self.store.control(run, 'resume')
        for index in range(8):
            job = self.store.claim(run, 'prior-owner')[0]
            self.store.fail(ids[0], job['lease'], 'RATE_LIMIT', True)
        current = self.store.claim(run, 'prior-owner')[0]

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
                invoke('loadDetail', ids[0])
                self.assertTrue(surface.property('recoveryWaiting'))
                self.assertEqual(surface.property('recoveryAttempt'), 9)
                self.assertIn('ATTEMPT_STARTED', surface.property('historyText'))
                first = surface.property('historyText')
                self.assertTrue(item.findChild(QQuickItem, 'flowHistoryNext').isEnabled())
                invoke('historyPage', True)
                self.assertNotEqual(surface.property('historyText'), first)
                self.assertNotEqual(surface.property('historyCursor'), '0')
                invoke('historyPage', False)
                self.assertEqual(surface.property('historyText'), first)
                self.assertEqual(surface.property('historyCursor'), '0')
                other = self.store.create_run('Different selected run', dict(self.service.config), {})
                self.service._selected = other
                invoke('refresh')
                status = json.loads(surface.property('statusJson'))
                self.assertEqual(surface.property('selectedJob'), '', dict(status_matches_new_run=(status.get('run') or {}).get('id') == other, last_run_matches=surface.property('lastRun') == other, selected_service_matches=self.service._selected == other, status_has_error=bool(status.get('error'))))
                self.assertEqual(surface.property('historyText'), '')
                self.assertEqual(surface.property('historyNext'), '')
                self.assertFalse(surface.property('recoveryWaiting'))
                self.service._selected = run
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
