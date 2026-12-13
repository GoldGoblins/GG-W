"""FLOW dependency contracts through actual SQLite, CLI and both QML surfaces."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
ROOT = next(path for path in Path(__file__).resolve().parents if (path/'backend/flow_store.py').is_file())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.test_artifact_budget import ArtifactBudget

def tests(stage, budget=None):
    import backend
    backend.__path__ = [str(stage / 'backend'), *backend.__path__]
    from backend.flow_store import FlowStore
    from backend.flow_tui import FlowService
    from backend import flow_operator as op
    from backend.platform_support import host_environment

    class DependencyTests(unittest.TestCase):
        def setUp(self):
            self.budget = budget
            if self.budget is None:
                self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
                self.budget.__enter__()
                self.addCleanup(self.budget.__exit__, None, None, None)
            self.case = self.budget.path / ('case-' + self._testMethodName)
            self.case.mkdir()
            self.service = FlowService(self.case / 'flow.sqlite', providers={})
            self.addCleanup(self.service.close)
            self.store = self.service.store

        def run_id(self, specs, **config):
            run = self.store.create_run('Owned local dependency contract', config, {})
            ids = self.store.add_jobs(run, specs)
            self.service._selected = run
            return run, ids

        def test_rejected_field_is_durable_and_blocks_chain_before_paging(self):
            specs = [dict(key='source', prompt='read', stage='collection'),
                     dict(key='analysis', prompt='analyze', stage='analysis', depends_on=['source'],
                          prerequisites={'source': dict(description='Source revision required', fields=['output.revision'])}),
                     dict(key='decision', prompt='propose', stage='decision', depends_on=['analysis'])]
            run, ids = self.run_id(specs)
            self.assertEqual(ids, self.store.add_jobs(run, specs))
            self.store.control(run, 'resume')
            claimed = self.store.claim(run, 'owned-case')[0]
            self.assertTrue(self.store.complete(claimed['id'], claimed['lease'], {'ok': True, 'output': {'summary': 'No revision'}}))
            self.assertEqual(self.store.job(ids[1])['state'], 'BLOCKED')
            self.assertEqual(self.store.job(ids[2])['blocked_by'], ids[1])
            direct = self.service.detail(ids[1])['dependency_status']['blocker']
            self.assertEqual(direct['reason'], 'REQUIRED_FIELD_MISSING:output.revision')
            self.assertEqual(direct['evidence_job'], ids[0])
            self.assertEqual(self.store.snapshot(run)['run']['state'], 'FAILED')
            self.assertEqual(self.store.claim(run, 'owned-case'), [])
            page = self.service.dependencies(ids[1], blocking=True)
            self.assertEqual(page['jobs'][0]['verification']['state'], 'REJECTED')
            self.service.close()
            reopened = FlowService(self.case / 'flow.sqlite', providers={})
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.detail(ids[1])['dependency_status']['blocker'], direct)
            self.assertEqual(reopened.detail(ids[2])['dependency_status']['blocker']['job_id'], ids[1])

        def test_accepted_contracts_and_five_distinct_stage_receipts(self):
            stages = ('collection', 'analysis', 'decision', 'action', 'verification')
            specs = [dict(key=stage, stage=stage, prompt=stage, depends_on=[stages[index-1]] if index else [],
                          **({'prerequisites': {stages[index-1]: dict(fields=['output.evidence'])}} if index else {}))
                     for index, stage in enumerate(stages)]
            run, ids = self.run_id(specs)
            self.store.control(run, 'resume')
            for index, stage_name in enumerate(stages):
                job = self.store.claim(run, 'owned-stage')[0]
                self.assertEqual(job['id'], ids[index])
                self.assertTrue(self.store.complete(job['id'], job['lease'], dict(ok=True, output={'evidence': stage_name})))
                detail = self.service.detail(job['id'])
                self.assertEqual(detail['receipt'], dict(job_id=job['id'], stage=stage_name,
                    state='COMPLETED', attempt=1, evidence_job=job['id']))
            self.assertEqual(self.store.snapshot(run)['run']['state'], 'COMPLETED')
            self.assertEqual(self.service.dependencies(ids[-1])['jobs'][0]['verification']['state'], 'SATISFIED')
            # A stage label never changes execution scope or adds an action executor.
            self.assertEqual(self.store.run(run)['scope'], {})

        def test_mandatory_review_contract_stops_followers(self):
            run, ids = self.run_id([dict(key='review', prompt='check', role='reviewer'),
                                   dict(key='follow', prompt='next', depends_on=['review'])])
            self.store.control(run, 'resume')
            job = self.store.claim(run, 'owned-review')[0]
            self.store.complete(job['id'], job['lease'], dict(ok=True, output={'verdict': 'REJECT'}))
            self.assertEqual(self.store.job(ids[1])['state'], 'BLOCKED')
            blocker = self.service.detail(ids[1])['dependency_status']['blocker']
            self.assertEqual(blocker['reason'], 'REVIEW_APPROVAL_REQUIRED')
            self.assertEqual(self.store.claim(run, 'owned-review'), [])

        def test_new_edges_require_output_and_preserve_falsey_data(self):
            for index, output in enumerate((None, False, 0, '', [], {})):
                with self.subTest(output=output):
                    run, ids = self.run_id([dict(key='source', prompt='read'),
                        dict(key='follower', prompt='next', depends_on=['source'])])
                    self.store.control(run, 'resume')
                    job = self.store.claim(run, 'owned-default')[0]
                    self.assertTrue(self.store.complete(job['id'], job['lease'], dict(ok=True, output=output)))
                    edge = self.service.dependencies(ids[1])['jobs'][0]
                    self.assertEqual(edge['requirement']['fields'], ['output'])
                    self.assertEqual(edge['satisfied'], output is not None)
                    self.assertEqual(self.store.job(ids[1])['state'], 'BLOCKED' if output is None else 'READY')
            run, ids = self.run_id([dict(key='absent', prompt='read'),
                dict(key='follower', prompt='next', depends_on=['absent'], prerequisites={'absent': {'fields': []}})])
            self.store.control(run, 'resume')
            job = self.store.claim(run, 'owned-absent')[0]
            self.assertTrue(self.store.complete(job['id'], job['lease'], dict(ok=True)))
            self.assertEqual(self.service.detail(ids[1])['dependency_status']['blocker']['reason'], 'REQUIRED_FIELD_MISSING:output')
            self.assertEqual(self.store.claim(run, 'owned-absent'), [])

        def test_planner_materialization_preserves_concrete_requirements(self):
            from backend.flow_runtime import FlowRuntime
            run, ids = self.run_id([dict(key='plan', prompt='plan', role='planner')])
            self.store.control(run, 'resume')
            planner = self.store.claim(run, 'owned-planner')[0]
            runtime = FlowRuntime(self.store, {}, lambda current: True)
            self.addCleanup(runtime.close)
            result = dict(ok=True, output=dict(jobs=[
                dict(key='source', prompt='collect', stage='collection'),
                dict(key='analysis', prompt='analyze', stage='analysis', depends_on=['source'],
                     prerequisites={'source': dict(description='Exact revision', fields=['output.revision'])})]))
            self.assertTrue(runtime._materialize(planner, self.store.run(run), result))
            rows = self.store.snapshot(run)['jobs']
            analysis = next(row for row in rows if row['key'].endswith(':analysis'))
            source = next(row for row in rows if row['key'].endswith(':source'))
            self.assertEqual(analysis['stage'], 'analysis')
            edge = next(row for row in self.store.dependencies(analysis['id'])['jobs'] if row['id']==source['id'])
            self.assertEqual(edge['requirement']['fields'], ['output', 'output.revision'])
            self.assertEqual(edge['requirement']['description'], 'Exact revision')
            self.assertEqual(self.store.run(run)['calls'], 1)

        def test_late_blocker_after_200_and_gap_free_dependency_pages(self):
            count = 260
            specs = [dict(key=f'source-{i:03}', prompt='source') for i in range(count)]
            specs += [dict(key='join', prompt='join', depends_on=[item['key'] for item in specs]),
                      dict(key='final', prompt='final', depends_on=['join'])]
            run, ids = self.run_id(specs, max_inflight=count, max_calls=count, retries=0)
            self.store.control(run, 'resume')
            jobs = self.store.claim(run, 'owned-wide', count)
            # CLAIM_BATCH is deliberately smaller than this graph.
            while len(jobs) < count:
                for job in jobs:
                    if self.store.job(job['id'])['state'] == 'RUNNING':
                        self.store.complete(job['id'], job['lease'], {'output': {'evidence': 'ok'}})
                jobs.extend(self.store.claim(run, 'owned-wide', count))
            last = jobs[-1]
            for job in jobs[:-1]:
                if self.store.job(job['id'])['state'] == 'RUNNING':
                    self.store.complete(job['id'], job['lease'], {'output': {'evidence': 'ok'}})
            self.store.fail(last['id'], last['lease'], 'SOURCE_UNAVAILABLE')
            first = self.service.dependencies(ids[-2], limit=24)
            self.assertTrue(first['truncated'])
            self.assertNotIn(last['id'], [job['id'] for job in first['jobs']])
            self.assertEqual(first['blocker']['job_id'], last['id'])
            self.assertEqual(first['blocker']['reason'], 'SOURCE_UNAVAILABLE')
            blocking = self.service.dependencies(ids[-2], blocking=True)
            self.assertEqual([job['id'] for job in blocking['jobs']], [last['id']])
            seen, after = [], 0
            while True:
                page = self.service.dependencies(ids[-2], after=after, limit=17)
                seen.extend(job['id'] for job in page['jobs'])
                if page['next_cursor'] is None:
                    break
                after = page['next_cursor']
            self.assertEqual(seen, ids[:count])
            self.assertEqual(len(set(seen)), count)
            terminal = self.service.detail(ids[-1])
            self.assertEqual(terminal['dependency_status']['blocker']['job_id'], ids[-2])
            self.assertEqual(self.service.detail(ids[-2])['dependency_status']['blocker'], first['blocker'])
            self.budget.check_budget()

        def test_recovery_keeps_direct_provenance_and_rejects_late_reply(self):
            run, ids = self.run_id([dict(key='root', prompt='root'),
                                   dict(key='child', prompt='child', depends_on=['root']),
                                   dict(key='leaf', prompt='leaf', depends_on=['child'])], retries=0)
            self.store.control(run, 'resume')
            job = self.store.claim(run, 'owned-expiry', lease_s=1)[0]
            self.store.db.execute('UPDATE jobs SET lease_until=? WHERE id=?', (time.time()-1, job['id']))
            self.assertEqual(self.store.recover(run), 1)
            self.assertFalse(self.store.complete(job['id'], job['lease'], {'output': 'late'}))
            self.assertEqual(self.service.detail(ids[1])['dependency_status']['blocker']['reason'], 'LEASE_EXPIRED')
            self.assertEqual(self.service.detail(ids[2])['dependency_status']['blocker']['job_id'], ids[1])

        def test_first_persisted_cause_survives_later_failure_of_earlier_row(self):
            run, ids = self.run_id([dict(key='earlier', prompt='first'), dict(key='later', prompt='later'),
                                   dict(key='join', prompt='join', depends_on=['earlier', 'later'])], max_inflight=2)
            self.store.control(run, 'resume')
            jobs = self.store.claim(run, 'owned-first-cause', 2)
            self.store.fail(jobs[1]['id'], jobs[1]['lease'], 'FIRST_FAILURE')
            self.store.fail(jobs[0]['id'], jobs[0]['lease'], 'LATER_FAILURE')
            self.assertEqual(self.store.job(ids[-1])['blocked_by'], ids[1])
            self.assertEqual(self.service.detail(ids[-1])['dependency_status']['blocker']['job_id'], ids[1])
            self.assertEqual(self.service.detail(ids[-1])['dependency_status']['blocker']['reason'], 'FIRST_FAILURE')

        def test_invalid_contracts_and_exact_run_ownership(self):
            run, ids = self.run_id([dict(key='a', prompt='a')])
            for update in ({'stage': 'launch-authorized'}, {'prerequisites': {'outside': {'fields': ['output.x']}}},
                           {'depends_on': ['a'], 'prerequisites': {'a': {'fields': ['']}}}):
                with self.assertRaises(ValueError):
                    self.store.add_jobs(run, [dict(key='invalid', prompt='invalid', **update)])
            other = self.store.create_run('other', {}, {})
            self.service._selected = other
            with self.assertRaisesRegex(ValueError, 'FLOW_JOB_UNKNOWN'):
                self.service.dependencies(ids[0])
            with self.assertRaisesRegex(ValueError, 'FLOW_OPERATOR_RUN_NOT_OWNED'):
                self.service.assistant_command('dependencies', {'run_id': run, 'job_id': ids[0]}, None, client_id='not-owner')

        def test_real_cli_and_service_share_the_exact_public_blocker(self):
            run, ids = self.run_id([dict(key=f'p-{i}', prompt='source') for i in range(30)] +
                                   [dict(key='join', prompt='join', depends_on=[f'p-{i}' for i in range(30)])])
            server = op.FlowOperatorServer(self.case / 'endpoint')
            self.addCleanup(server.close)
            self.store.bind_scope(run, {'operator_client': server.client_id})
            environment = host_environment(dict(os.environ))
            environment.update(server.endpoint_environment())
            environment['GG_DESKTOP_STATE_ROOT'] = str(self.case / 'empty-state')
            code = 'import sys,runpy;sys.path[:0]=' + repr([str(stage), str(ROOT)]) + ';runpy.run_path(' + repr(str(ROOT/'gg-flow')) + ',run_name="__main__")'
            def cli(*arguments):
                process = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', code,
                    '--timeout', '4', 'dependencies', run, ids[-1], *arguments], cwd=ROOT, env=environment,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.addCleanup(lambda: process.kill() if process.poll() is None else None)
                deadline = time.monotonic() + 7
                while process.poll() is None and time.monotonic() < deadline:
                    server.drain(lambda action, payload, expected: self.service.assistant_command(action, payload, expected, client_id=server.client_id))
                    time.sleep(.005)
                out, err = process.communicate(timeout=2)
                self.assertEqual(process.returncode, 0, err.decode('utf-8', 'replace'))
                return json.loads(out)
            first = cli('--blocking', '--limit', '7')
            second = cli('--blocking', '--limit', '7', '--after', str(first['next_cursor']))
            self.assertEqual(first['blocker'], self.service.detail(ids[-1])['dependency_status']['blocker'])
            self.assertEqual([job['seq'] for job in first['jobs']], list(range(1, 8)))
            self.assertEqual([job['seq'] for job in second['jobs']], list(range(8, 15)))
            self.assertEqual(first['matching_total'], 30)
            self.assertEqual(first['jobs'][0]['requirement']['description'], 'Resultat från p-0')
            self.assertNotIn('scope', first)

        def test_legacy_migration_preserves_specs_and_completion_contract(self):
            path = self.case/'legacy.sqlite'
            old = FlowStore(path)
            try:
                run = old.create_run('legacy', {}, {})
                ids = old.add_jobs(run, [dict(key='a', prompt='a'), dict(key='b', prompt='b', depends_on=['a'])])
                digest = old.plan_digest(run)
                # Build the actual pre-feature schema without loading a stale
                # source copy. Rows/spec bytes and known legacy columns remain.
                # A genuine pre-feature fixture cannot retain newer history
                # triggers referencing the columns that this fixture removes.
                for trigger in ('flow_record_run', 'flow_record_run_change', 'flow_record_job', 'flow_record_job_change'):
                    old.db.execute('DROP TRIGGER IF EXISTS ' + trigger)
                old.db.execute('DROP TABLE IF EXISTS flow_events')
                old.db.execute('DROP TABLE IF EXISTS flow_attempt_identity')
                for column in ('requirement', 'receipt', 'reason'):
                    old.db.execute('ALTER TABLE dependencies DROP COLUMN ' + column)
                old.db.execute('ALTER TABLE jobs DROP COLUMN blocked_by')
                self.assertEqual([row['name'] for row in old.db.execute('PRAGMA table_info(dependencies)')], ['job_id', 'dependency_id'])
            finally:
                old.close()
            current = FlowStore(path)
            self.addCleanup(current.close)
            self.assertEqual(current.plan_digest(run), digest)
            current.control(run, 'resume')
            job = current.claim(run, 'migration')[0]
            self.assertTrue(current.complete(job['id'], job['lease'], {}))
            self.assertEqual(current.job(ids[1])['state'], 'READY')
            self.assertEqual(current.dependencies(ids[1])['unsatisfied'], 0)

        def test_real_qml_public_chain_navigation_and_paging(self):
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
            run, ids = self.run_id([dict(key=f'input-{i}', prompt='input') for i in range(30)] +
                                   [dict(key='join', prompt='join', depends_on=[f'input-{i}' for i in range(30)],
                                         prerequisites={'input-0': {'description': 'Exact <b>revision</b>'}}),
                                    dict(key='final', prompt='final', depends_on=['join'])])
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
                def flowTuiJobDetail(host, job_id):
                    return host.bridge.request('detail', job_id)
                @Slot(str, str, int, bool, result=str)
                def flowTuiDependencies(host, job_id, after, limit, blocking):
                    return host.bridge.request('dependencies', job_id, after=after, limit=limit, blocking=blocking)
            for name in ('FlowTuiHole.qml', 'AgentFlowSurface.qml'):
                engine = QQmlEngine()
                warnings = []
                engine.warnings.connect(lambda values: warnings.extend(v.toString() for v in values))
                component = QQmlComponent(engine, QUrl.fromLocalFile(str(stage/'qml/components'/name)))
                self.assertEqual(component.status(), QQmlComponent.Status.Ready, [v.toString() for v in component.errors()])
                host = Host()
                item = component.createWithInitialProperties({'surfaceHost': host, 'width': 1050, 'height': 780})
                self.assertIsNotNone(item, [v.toString() for v in component.errors()])
                window = QQuickWindow()
                window.resize(1050, 780)
                item.setParentItem(window.contentItem())
                window.show()
                def pump():
                    end = time.monotonic() + .04
                    while time.monotonic() < end:
                        app.processEvents()
                        time.sleep(.001)
                try:
                    pump()
                    surface = item if name == 'FlowTuiHole.qml' else item.findChild(QQuickItem, 'flowTuiHost')
                    wrapper = engine.newQObject(surface)
                    def invoke(method, *args):
                        result = wrapper.property(method).callWithInstance(wrapper, [engine.toScriptValue(a) for a in args])
                        self.assertFalse(result.isError(), result.toString())
                        pump()
                    invoke('loadDetail', ids[-1])
                    direct = self.service.detail(ids[-1])['dependency_status']['blocker']
                    self.assertIn(direct['message'], surface.property('jobDetail'))
                    invoke('openPrerequisite', direct['job_id'])
                    self.assertEqual(surface.property('selectedJob'), ids[-2])
                    self.assertEqual(item.findChild(QQuickItem, 'flowDependencyList').property('count'), 12)
                    pending, visual, label = [window.contentItem()], 0, None
                    while pending and visual < 5000:
                        node = pending.pop()
                        visual += 1
                        if node.objectName() == 'flowDependencyLabel' and node.isVisible():
                            self.assertEqual(node.property('textFormat'), 0)
                            if 'Exact <b>revision</b>' in node.property('text'):
                                label = node
                        pending.extend(node.childItems())
                    self.assertIsNotNone(label)
                    self.assertEqual(label.property('textFormat'), 0)
                    self.assertIn('Exact <b>revision</b>', label.property('text'))
                    self.assertTrue(item.findChild(QQuickItem, 'flowDependencyNext').isEnabled())
                    invoke('dependencyPage', True)
                    self.assertEqual(surface.property('dependencyCursor'), '12')
                    invoke('dependencyPage', False)
                    self.assertEqual(surface.property('dependencyCursor'), '0')
                    invoke('openPrerequisite', ids[0])
                    self.assertIn('input-0', surface.property('jobDetail'))
                    invoke('previousDetail')
                    self.assertEqual(surface.property('selectedJob'), ids[-2])
                    invoke('previousDetail')
                    self.assertEqual(surface.property('selectedJob'), ids[-1])
                    if name == 'AgentFlowSurface.qml':
                        self.store.control(run, 'resume')
                        for job, output in zip(self.store.claim(run, 'owned-ui-data', 2), (0, False)):
                            self.assertTrue(self.store.complete(job['id'], job['lease'], dict(ok=True, output=output)))
                        invoke('loadDetail', ids[0])
                        self.assertIn('\n\n0\n', surface.property('jobDetail'))
                        invoke('loadDetail', ids[1])
                        self.assertIn('\n\nfalse\n', surface.property('jobDetail'))
                    forbidden = ('ReferenceError', 'TypeError', 'Unable to assign', 'Binding loop')
                    self.assertFalse([value for value in warnings if any(word in value for word in forbidden)], warnings)
                finally:
                    window.hide()
                    item.setParentItem(None)
                    item.deleteLater()
                    window.deleteLater()
                    engine.deleteLater()
                    host.deleteLater()
                    pump()

    return unittest.defaultTestLoader.loadTestsFromTestCase(DependencyTests)

def load_tests(loader, standard_tests, pattern):
    return tests(ROOT)

if __name__ == '__main__':
    unittest.main()
