"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from pathlib import Path
import argparse, ast, contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, time, unittest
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
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
import backend
backend.__path__ = [str(stage / 'backend'), *backend.__path__]
from backend.flow_tui import FlowService, default_config
from backend.flow_operator import FlowOperatorServer
from backend.flow_ui_bridge import FlowUiBridge
from backend import flow_operator as op
from PySide6.QtCore import QObject, Slot, Signal, QUrl, QTimer, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
app = QGuiApplication.instance() or QGuiApplication([])
app.setQuitOnLastWindowClosed(False)
source = (stage / 'backend/chat_surface_host.py').read_text(encoding='utf-8')
tree = ast.parse(source)
original = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ChatSurfaceHost'))
methods = {'_flow_ui_bridge', '_flow_operator_action', '_flow_ui_changed', 'flowTuiForkCheckpoint', 'flowTuiForkRun', 'flowTuiStatus', 'flowTuiStart', 'flowTuiResume', 'flowTuiPause', 'flowTuiStop', 'flowTuiReset', 'flowTuiJobs', 'flowTuiJobDetail', 'flowTuiDependencies', 'flowTuiEvents'}
cls = ast.parse('class Host(QObject):\n flowTuiChanged=Signal(str)\n').body[0]
cls.body += [n for n in original.body if isinstance(n, ast.FunctionDef) and n.name in methods]
namespace = dict(QObject=QObject, Slot=Slot, Signal=Signal, QTimer=QTimer, json=json, Any=object)
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), '<actual staged host ingress>', 'exec'), namespace)
Host = namespace['Host']
class Providers:

    def describe(self):
        return []

    def __getitem__(self, key):
        raise AssertionError('PROVIDER_MUST_NOT_START')

    def submit(self, *args, **kwargs):
        raise AssertionError('PROVIDER_MUST_NOT_START')
class FlowForkIngressTests(unittest.TestCase):

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        self.area = self._case_budget.path / self.id().split('.')[-1]
        self.area.mkdir()
        self.service = FlowService(self.area / 'flow.sqlite', providers=Providers(), authorization=lambda run: False)
        self.server = FlowOperatorServer(self.area / 'endpoint')
        self.asked = []
        self.emitted = []
        self.host = Host()
        self.bridge = FlowUiBridge(self.host, self.emitted.append, factory=lambda: self.service, approval_handler=self.asked.append, approval_input_available=lambda: True)
        self.host._flow_ui = self.bridge
        self.host._flow_operator = self.server
        self.engine = None
        self.window = None
        self.surface = None
        cfg = dict(default_config(), pipeline=False, max_calls=9)
        self.run = self.service.store.create_run('Owned saved source task', cfg, {'operator_client': self.server.client_id, 'source_note': 'untrusted saved data'})
        self.ids = self.service.store.add_jobs(self.run, [dict(key='a', prompt='source A'), dict(key='b', prompt='source B', depends_on=['a'])])
        self.service.store.control(self.run, 'resume')
        j = self.service.store.claim(self.run, 'owned fixture')[0]
        self.service.store.complete(j['id'], j['lease'], {'ok': True, 'output': {'summary': '<b>retained data</b>'}})
        self.service.store.control(self.run, 'pause')
        self.service._selected = self.run
        self.service.config = dict(default_config(), workspace=str(self.area), max_calls=77)

    def tearDown(self):
        if self.window is not None:
            self.window.close()
        if self.engine is not None:
            self.engine.deleteLater()
        self.bridge.close()
        self.service.close()
        self.server.close()
        self.host.deleteLater()
        QTest.qWait(20)
        self._case_budget.check_budget()

    def cli(self, arguments):

        def invoke():
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                code = op.main(['--timeout', '3', *arguments])
            return (code, json.loads(stream.getvalue()))
        with patch.dict(os.environ, self.server.endpoint_environment()), patch.object(op, 'runtime_authorize_effect', side_effect=AssertionError('NO_GRANT_LOOKUP_FOR_FORK')):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(invoke)
                deadline = time.monotonic() + 7
                while not future.done() and time.monotonic() < deadline:
                    self.server.drain(self.host._flow_operator_action)
                    app.processEvents()
                    time.sleep(0.005)
                return future.result(timeout=1)

    def wire(self, action, payload):
        return self.service.assistant_command(action, payload, None, client_id=self.server.client_id)

    def checkpoint(self):
        return self.wire('fork_checkpoint', {'run_id': self.run})['checkpoint']

    def assert_fresh(self, target):
        run = self.service.store.run(target)
        self.assertNotEqual(target, self.run)
        self.assertEqual(run['calls'], 0)
        self.assertEqual(run['parent_id'], '')
        self.assertNotIn('binding', run['scope'])
        self.assertNotIn('source_note', run['scope'])
        self.assertEqual(run['config']['max_calls'], 77)
        rows = self.service.store.snapshot(target)['jobs']
        self.assertTrue(all((j['attempts'] == 0 for j in rows)))
        retained = next((j for j in rows if j['key'] == 'a'))
        self.assertEqual(retained['state'], 'COMPLETED')
        self.assertEqual(self.service.store.result_origin(retained['id'])['kind'], 'SOURCE_RETAINED')
        self.assertTrue(all((j['result'] == {} for j in rows if j['role'] in ('reviewer', 'integrator'))))
        self.assertTrue(self.service.status(target)['approval_required'])
        return rows

    def mount(self):
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(stage / 'qml/components/FlowTuiHole.qml')))
        self.assertEqual(self.component.status(), QQmlComponent.Ready, [e.toString() for e in self.component.errors()])
        self.surface = self.component.createWithInitialProperties({'surfaceHost': self.host, 'width': 1200, 'height': 1000})
        self.assertIsNotNone(self.surface, [e.toString() for e in self.component.errors()])
        self.window = QQuickWindow()
        self.window.resize(1200, 1000)
        self.surface.setParentItem(self.window.contentItem())
        self.window.show()
        QTest.qWait(25)

    def item(self, name):
        pending = [self.surface]
        seen = 0
        started = time.monotonic()
        deadline = started + 0.2
        names = []
        while pending and seen < 2048 and (time.monotonic() < deadline):
            node = pending.pop()
            seen += 1
            if node.objectName():
                names.append(node.objectName())
            if node.objectName() == name:
                return node
            pending.extend((child for child in node.childItems() if child.isVisible()))
        self.last_find = dict(seen=seen, pending=len(pending), seconds=round(time.monotonic() - started, 3), names=names[-32:])
        return None

    def click(self, name):
        item = self.item(name)
        self.assertIsNotNone(item, name)
        self.assertTrue(item.isVisible(), name)
        self.assertTrue(item.property('enabled'), name)
        p = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        ancestry=[];node=item
        while node is not None:
            local=node.mapFromScene(p)
            ancestry.append(dict(name=node.objectName(),width=node.width(),height=node.height(),
                at_x=local.x(),at_y=local.y(),clip=node.clip()))
            node=node.parentItem()
        self.fixture_input=getattr(self,"fixture_input",[])+[dict(control=name,scene_x=p.x(),scene_y=p.y(),
            window_width=self.window.width(),window_height=self.window.height(),ancestors=ancestry)]
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, p.toPoint())
        QTest.qWait(20)

    def test_actual_cli_creates_fresh_review_draft_without_provider_or_grant(self):
        code, value = self.cli(['fork', self.run, '--request-id', 'owned-cli-fork'])
        self.assertEqual(code, 0, value)
        rows = self.assert_fresh(value['run']['id'])
        self.assertTrue(any((j['role'] == 'reviewer' for j in rows)))
        self.assertTrue(any((j['role'] == 'integrator' for j in rows)))
        self.assertEqual(self.asked, [], 'Fork is a draft; fresh Start/resume asks later')
        self.assertEqual(self.service.store.run(self.run)['config']['max_calls'], 9)

    def test_exact_checkpoint_drift_rejects_without_creating_target(self):
        checkpoint = self.checkpoint()
        before = len(self.service.store.runs())
        self.service.store.add_jobs(self.run, [dict(key='changed-source-plan', prompt='Owned added source job')])
        with self.assertRaisesRegex(ValueError, 'FLOW_FORK_CHECKPOINT_CHANGED'):
            self.wire('fork', dict(run_id=self.run, checkpoint=checkpoint, request_id='drift'))
        self.assertEqual(len(self.service.store.runs()), before)

    def test_fork_receipt_same_id_is_idempotent_and_changed_payload_conflicts(self):
        payload = dict(run_id=self.run, checkpoint=self.checkpoint(), request_id='same-fork')
        one = self.wire('fork', payload)['run']['id']
        two = self.wire('fork', payload)['run']['id']
        self.assertEqual(one, two)
        with self.assertRaisesRegex(ValueError, 'FLOW_IDEMPOTENCY_CONFLICT'):
            self.wire('fork', dict(payload, checkpoint='0' * 64))
        self.assertEqual(len(self.service.store.runs()), 2)

    def test_fork_publication_rolls_back_each_gap_and_same_request_retries_once(self):
        store = self.service.store
        tables = ('runs', 'jobs', 'dependencies', 'flow_forks', 'flow_fork_jobs', 'flow_events', 'flow_attempt_identity', 'flow_review_frontier')

        def counts():
            return {name: store.db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0] for name in tables}
        real_status = self.service.status

        def outside_status(*args, **kwargs):
            self.assertFalse(store.db.in_transaction, 'Service status crossed the store transaction')
            return real_status(*args, **kwargs)
        with patch.object(self.service, 'status', side_effect=outside_status), patch.object(self.service.runtime, 'start', side_effect=AssertionError('NO_RUNTIME_START_FOR_FORK')):
            for phase in ('clone', 'prepare', 'bind'):
                with self.subTest(phase=phase):
                    self.service._selected = self.run
                    self.service._notice = 'owned original notice'
                    payload = dict(run_id=self.run, checkpoint=self.checkpoint(), request_id='rollback-' + phase)
                    before = counts()
                    source = store.run(self.run)
                    marker = 'OWNED_FAILURE_AFTER_' + phase.upper()
                    if phase == 'clone':
                        original = store.fork_run

                        def fail(*args, **kwargs):
                            original(*args, **kwargs)
                            raise ValueError(marker)
                        owner, method = (store, 'fork_run')
                    elif phase == 'prepare':
                        original = self.service._prepare_run

                        def fail(*args, **kwargs):
                            original(*args, **kwargs)
                            raise ValueError(marker)
                        owner, method = (self.service, '_prepare_run')
                    else:
                        original = store.bind_scope

                        def fail(run_id, scope):
                            original(run_id, scope)
                            if scope.get('request_key') == payload['request_id']:
                                raise ValueError(marker)
                        owner, method = (store, 'bind_scope')
                    with patch.object(owner, method, side_effect=fail):
                        with self.assertRaisesRegex(ValueError, marker):
                            self.wire('fork', payload)
                    self.assertEqual(counts(), before, 'A failed fork left saved draft/review/history rows')
                    self.assertEqual(store.run(self.run), source)
                    self.assertEqual(self.service._selected, self.run)
                    self.assertEqual(self.service._notice, 'owned original notice')
                    self.assertIsNone(store.find_operator_run(self.server.client_id, payload['request_id']))
                    first = self.wire('fork', payload)['run']['id']
                    second = self.wire('fork', payload)['run']['id']
                    self.assertEqual(first, second)
                    self.assertEqual(self.service._selected, first)
                    self.assertEqual(counts()['runs'], before['runs'] + 1)
                    rows = self.assert_fresh(first)
                    self.assertTrue(any((row['role'] == 'reviewer' for row in rows)))
                    self.assertTrue(any((row['role'] == 'integrator' for row in rows)))
                    self.assertFalse(store.db.in_transaction)
                    self.assertEqual(self.asked, [])

    def test_fork_reply_loss_after_commit_retries_existing_draft(self):
        store = self.service.store
        payload = dict(run_id=self.run, checkpoint=self.checkpoint(), request_id='reply-loss')

        def lost_reply(*args, **kwargs):
            self.assertFalse(store.db.in_transaction)
            raise ValueError('OWNED_REPLY_FAILURE')
        with patch.object(self.service, 'status', side_effect=lost_reply), patch.object(self.service.runtime, 'start', side_effect=AssertionError('NO_RUNTIME_START_FOR_FORK')):
            with self.assertRaisesRegex(ValueError, 'OWNED_REPLY_FAILURE'):
                self.wire('fork', payload)
        committed = self.service._selected
        self.assertNotEqual(committed, self.run)
        self.assertEqual(store.find_operator_run(self.server.client_id, payload['request_id'])['id'], committed)
        self.assertEqual(self.wire('fork', payload)['run']['id'], committed)
        self.assertEqual(len(store.runs()), 2)
        rows = self.assert_fresh(committed)
        self.assertTrue(any((row['role'] == 'reviewer' for row in rows)))
        self.assertTrue(any((row['role'] == 'integrator' for row in rows)))
        self.assertEqual(self.asked, [])

    def test_foreign_source_read_recovery_does_not_authorize_fork(self):
        self.service.store.bind_scope(self.run, {'operator_client': 'other-client'})
        with self.assertRaisesRegex(ValueError, 'FLOW_OPERATOR_RUN_NOT_OWNED'):
            self.wire('fork_checkpoint', dict(run_id=self.run))
        with self.assertRaisesRegex(ValueError, 'FLOW_OPERATOR_RUN_NOT_OWNED'):
            self.wire('fork', dict(run_id=self.run, checkpoint='0' * 64))
        self.assertEqual(len(self.service.store.runs()), 1)

    def test_wire_rejects_unknown_authority_fields_and_malformed_checkpoints(self):
        for value in (True, '', 'x' * 64):
            with self.assertRaisesRegex(op.FlowOperatorError, 'FLOW_FORK_CHECKPOINT_CHANGED'):
                op._payload('fork', dict(run_id=self.run, checkpoint=value))
        with self.assertRaisesRegex(op.FlowOperatorError, 'FLOW_COMMAND_FIELD_INVALID'):
            op._payload('fork', dict(run_id=self.run, checkpoint='0' * 64, grant='forbidden data'))

    def test_actual_qml_preview_confirm_and_origin_are_distinct_from_resume(self):
        self.mount()
        self.assertEqual(len(self.service.store.runs()), 1)
        self.click('flowForkPreview')
        self.assertEqual(len(self.service.store.runs()), 1)
        self.click('flowForkConfirm')
        target = self.service._selected
        self.assert_fresh(target)
        self.assertEqual(self.asked, [])
        origin = self.item('flowForkOrigin')
        self.assertIsNotNone(origin, getattr(self, 'last_find', {}))
        self.assertTrue(origin.property('visible'))
        self.assertIn('sparad arbetarplan', origin.property('text'))
        self.assertFalse('godkänd' in origin.property('text'))
        retained = self.service.store.snapshot(target)['jobs'][0]
        self.surface.loadDetail(retained['id'])
        self.assertIn('Sparat källresultat', self.surface.property('jobDetail'))
        self.assertIn('ingen ny körning', self.surface.property('jobDetail'))
        self.assertIn('<b>retained data</b>', self.surface.property('jobDetail'))
        detail = self.item('flowJobDetail')
        self.assertIsNotNone(detail)
        from PySide6.QtQml import QQmlExpression, qmlContext
        expression = QQmlExpression(qmlContext(detail), detail, 'textFormat === TextEdit.PlainText')
        value = expression.evaluate()
        self.assertFalse(expression.hasError())
        self.assertTrue(value[0] if isinstance(value, tuple) else value)

    def test_qml_checkpoint_drift_has_explanation_and_keeps_source_selection(self):
        self.mount()
        self.click('flowForkPreview')
        self.service.store.rebudget(self.run, {'max_calls': 10})
        self.click('flowForkConfirm')
        self.assertEqual(self.service._selected, self.run)
        self.assertEqual(len(self.service.store.runs()), 1)
        self.assertIn('har ändrats', self.surface.property('statusJson'))

    def test_start_new_qml_fork_requests_only_fresh_exact_run_and_dispatches_none(self):
        self.mount()
        self.click('flowForkPreview')
        self.click('flowForkConfirm')
        target = self.service._selected
        self.click('flowStart')
        self.assertEqual(self.asked, [target])
        self.assert_fresh(target)
        self.assertNotIn(self.run, self.asked)
        self.assertEqual(self.service.store.run(target)['calls'], 0)
        self.assertTrue(any((j['role'] == 'reviewer' for j in self.service.store.snapshot(target)['jobs'])))
