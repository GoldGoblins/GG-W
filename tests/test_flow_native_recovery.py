"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
import ast, contextlib, importlib.util, io, json, os, re, sys, tempfile, time, types, unittest, uuid
from pathlib import Path
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget
from shiboken6 import isValid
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
def load_candidate():
    names=('backend/flow_read_recovery.py','main.py','backend/chat_surface_host.py',
           'backend/flow_ui_bridge.py','backend/flow_tui.py','backend/flow_operator.py')
    return {name:(SOURCE/name).read_text(encoding='utf-8') for name in names}
QML = 'import QtQuick\nimport QtQuick.Controls\nApplicationWindow {width:1200;height:900;visible:true\n property string engineTarget:"GPT_TUI"\n property string activeChatSession:"synthetic-native-chat-session"\n Item {objectName:"workspaceSurface";anchors.fill:parent\n  property string currentContextReference:"@current"\n  property string currentObjectId:"ws.fixture.flow"\n }\n}'
def extract_class(source, name, methods, namespace, *, extra=''):
    tree = ast.parse(source)
    original = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name))
    cls = ast.parse('class ' + name + '(QObject):\n pass\n').body[0]
    cls.body = ast.parse(extra).body + [n for n in original.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), '<actual staged ' + name + '>', 'exec'), namespace)
    return namespace[name]
class NativeRecoveryWiring(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.stack = contextlib.ExitStack()
        cls.addClassCleanup(cls.cleanup_owner)
        cls.budget = cls.stack.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        cls.stage = cls.budget.path / 'candidate'
        cls.stage.mkdir()
        cls.files = load_candidate()
        for name, source in cls.files.items():
            path = cls.stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding='utf-8')
        env = {key: str(cls.budget.path / key.lower()) for key in ('GG_DESKTOP_STATE_ROOT', 'GG_DESKTOP_DATA_ROOT', 'GG_DATA_HOME', 'GG_USER_HOME', 'GG_USER_CODEX_HOME', 'GG_RUNTIME_DIR', 'GG_LONG_MEMORY_ROOT', 'GG_RESEARCH_DESK_ROOT')}
        cls.stack.enter_context(patch.dict(os.environ, env))
        import backend
        old_path = backend.__path__
        backend.__path__ = [str(cls.stage / 'backend'), *old_path]
        cls.addClassCleanup(lambda: setattr(backend, '__path__', old_path))
        for name in ('flow_read_recovery', 'flow_tui', 'flow_ui_bridge', 'flow_operator'):
            sys.modules.pop('backend.' + name, None)
        from backend.flow_tui import FlowService, default_config
        from backend.flow_ui_bridge import FlowUiBridge
        from backend.flow_operator import FlowOperatorServer
        from backend.flow_store import FlowStore
        from backend.grok_worker_contract import normalize_engine_target, ENGINE_GPT_TUI, ENGINE_GROK_TUI, ENGINE_FLOW_TUI, GROK_TUI_TERMINAL_ID
        from backend.qml_root_reference import MainRootReference, install_main_root_reference
        from PySide6.QtCore import QObject, QUrl, Signal, Slot, QTimer, Qt, QMetaObject, Q_ARG
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        cls.qt = types.SimpleNamespace(**locals())
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        namespace = dict(QObject=QObject, Slot=Slot, Signal=Signal, QTimer=QTimer, json=json, os=os, Path=Path, Any=object, Qt=Qt, MainRootReference=MainRootReference, re=re, GROK_TUI_TERMINAL_ID=GROK_TUI_TERMINAL_ID)
        host_tree = ast.parse(cls.files['backend/chat_surface_host.py'])
        ansi = next((n for n in host_tree.body if isinstance(n, ast.Assign) and any((isinstance(t, ast.Name) and t.id == '_ANSI' for t in n.targets))))
        exec(compile(ast.Module(body=[ansi], type_ignores=[]), '<actual native input ANSI parser>', 'exec'), namespace)
        methods = {'_flow_ui_bridge', '_flow_ui_changed', 'set_flow_read_context_handler', 'set_flow_action_approval_handler', '_flow_operator_action', '_ensure_flow_operator', '_close_flow_operator', 'flowTuiSelectRun', 'flowTuiStatus', 'flowTuiJobs', 'flowTuiJobDetail', 'flowTuiDependencies', 'flowTuiConfig', '_write_chat_terminal', '_scan_tui_input', '_remember_tui_input', 'set_tui_chat_line_handler'}
        cls.Host = extract_class(cls.files['backend/chat_surface_host.py'], 'ChatSurfaceHost', methods, namespace, extra='_qml_root=MainRootReference()\nflowTuiChanged=Signal(str)')

        def resident(parent, root, activity):
            return parent._fixture_transport
        namespace.update(ResidentChatTransport=resident, uuid=uuid, normalize_engine_target=normalize_engine_target, ENGINE_GPT_TUI=ENGINE_GPT_TUI, ENGINE_GROK_TUI=ENGINE_GROK_TUI, ENGINE_FLOW_TUI=ENGINE_FLOW_TUI, parse_chat_approval=lambda _: None, parse_chat_resume_request=lambda _: None, parse_chat_action_request=lambda _: None)
        cls.Controller = extract_class(cls.files['main.py'], 'ChatBridge', {'_capture_flow_read_native_turn', '_current_flow_read_frame', '_handle_tui_chat_line', 'initialize_startup_resident_chat'}, namespace, extra='_root=MainRootReference()')

    @classmethod
    def cleanup_owner(cls):
        if hasattr(cls, 'budget'):
            owned = cls.budget.path
            check = cls.budget.check_budget()
            cls.stack.close()
            cls.storage = {'logical_final_bytes': check['artifact_bytes'], 'removed': not owned.exists()}
            assert not owned.exists()
        else:
            cls.stack.close()

    def setUp(self):
        q = self.qt
        self.engine = q.QQmlApplicationEngine()
        path = self.budget.path / (self.id().split('.')[-1] + '.qml')
        path.write_text(QML, encoding='utf-8')
        self.engine.load(q.QUrl.fromLocalFile(str(path)))
        self.root = self.engine.rootObjects()[0]
        self.app._gg_qml_engine = self.engine
        self.anchor = q.install_main_root_reference(self.app, self.engine, self.root)
        self.workspace = self.root.findChild(q.QQuickItem, 'workspaceSurface')
        self.store = q.FlowStore(self.budget.path / (self.id().split('.')[-1] + '.sqlite'))
        self.run = self.store.create_run('Synthetic prior run, zero providers', q.default_config(), {'operator_client': 'previous-endpoint', 'fixture': 'historical-read-not-approved', 'execution': 'RESTART_BLOCKED_DATA'})
        self.jobs = self.store.add_jobs(self.run, [dict(key='source', prompt='Owned synthetic evidence'), dict(key='join', prompt='Owned synthetic join', depends_on=['source'])])
        self.service = q.FlowService.__new__(q.FlowService)
        s = self.service
        s.store = self.store
        s._selected = None
        s._notice = ''
        s.config = q.default_config()
        s.close = lambda: None

        def status():
            selected = s._selected
            raw = self.store.snapshot(selected) if selected else dict(run={}, jobs=[], counts={}, result={}, next_cursor=None)
            raw['run'] = {k: v for k, v in raw['run'].items() if k not in ('scope', 'parent_id')}
            raw.update(schema='gg.flow-tui.v2', config=s.config, roles=s.config['roles'], providers=[], execution={}, recent_runs=[dict(id=self.run, request='Synthetic prior run', state=self.store.run(self.run)['state'])])
            return raw
        s.status = status
        from backend.flow_selected_analysis import SelectedAnalysisCache
        s.analysis_cache = SelectedAnalysisCache(self.store, {}, None, entries=lambda: {})
        self.host = h = self.Host()
        h._qml_root = self.root
        self.native_process = types.SimpleNamespace(poll=lambda: None)
        h._sessions = {'ws.tui.gpt': {'write_queue': bytearray(), 'proc': self.native_process}}
        h._tui_input_lines = {}
        h._tui_chat_line_handler = None
        h._gpt_input_line = ''
        h._scan_gpt_input = lambda text: ('', [])
        h._remember_gpt_input = lambda *args: None
        h._flush_pty_write = lambda _: True
        self.server = q.FlowOperatorServer(self.budget.path / (self.id().split('.')[-1] + '-endpoint'))
        h._flow_operator = self.server
        self.notifications = []
        self.bridge = q.FlowUiBridge(h, self.notifications.append, factory=lambda: s)
        h._flow_ui = self.bridge
        self.controller = c = self.Controller()
        c._root = self.root
        c._mandate_session_id = 'owned-native-fixture-session'
        c._fixture_transport = types.SimpleNamespace(_surface_host=h, _root=self.root, startup_problem=lambda: '', active_request_id=lambda: '')
        c._set_bridge_activity = lambda *args: None
        c._capture_flow_operation = lambda *args: self.fail('READ_REQUESTED_APPROVAL')
        c._dispatch_visual_command = lambda *args, **kwargs: False
        c._waiting_chat_native_mandates = lambda: []
        c.initialize_startup_resident_chat()
        self.surface = None

    def tearDown(self):
        try:
            self.bridge.close()
            self.server.close()
            self.store.close()
            if self.surface is not None and isValid(self.surface):
                self.surface.deleteLater()
            root = self.controller._root
            if isValid(root):
                root.close()
            self.engine.deleteLater()
            self.qt.QTest.qWait(15)
        finally:
            if hasattr(self.app, '_gg_main_root_anchor'):
                del self.app._gg_main_root_anchor
            if hasattr(self.app, '_gg_qml_engine'):
                del self.app._gg_qml_engine
            for obj in (self.anchor, self.host, self.controller):
                if isValid(obj):
                    obj.deleteLater()
            self.qt.QTest.qWait(5)
            self.budget.check_budget()

    def native_turn(self):
        self.assertTrue(self.host._write_chat_terminal('ws.tui.gpt', 'läs sparad historik\n', user_input=True))
        self.assertIsNotNone(self.controller._current_flow_read_frame())

    def native_select(self):
        raw = self.host.flowTuiSelectRun(self.run)
        self.assertEqual(json.loads(raw)['run']['id'], self.run)
        self.assertIsNotNone(self.bridge._read_recovery)

    def test_actual_registration_native_ingress_and_programmatic_no_capture(self):
        self.assertEqual(self.bridge.read_context.__self__, self.controller)
        self.assertIsNone(self.bridge.read_context())
        self.host._write_chat_terminal('ws.tui.gpt', 'programmatic prompt\n', user_input=False)
        self.assertIsNone(self.bridge.read_context())
        self.native_turn()
        frame = self.bridge.read_context()
        self.assertTrue(frame.request_id.startswith('read-turn-'))
        self.assertNotIn('läs', frame.request_id)
        self.host._write_chat_terminal('ws.tui.gpt', 'another internal write\n', user_input=False)
        self.assertEqual(self.bridge.read_context(), frame)

    def test_native_context_checks_actual_main_workspace_session_and_engine(self):
        self.native_turn()
        original = self.host._sessions['ws.tui.gpt']
        self.host._sessions['ws.tui.gpt'] = {'write_queue': bytearray()}
        self.assertIsNone(self.bridge.read_context())
        self.host._sessions['ws.tui.gpt'] = original
        self.workspace.setProperty('currentObjectId', '')
        self.assertIsNone(self.bridge.read_context())
        self.workspace.setProperty('currentObjectId', 'ws.fixture.flow')
        self.root.setProperty('engineTarget', 'GROK_TUI')
        self.assertIsNone(self.bridge.read_context())
        self.root.setProperty('engineTarget', 'GPT_TUI')
        self.workspace.setParentItem(None)
        self.assertIsNone(self.bridge.read_context())
        self.workspace.setParentItem(self.root.contentItem())
        self.assertIsNotNone(self.bridge.read_context())
        self.root.setProperty('activeChatSession', 'another-native-chat')
        self.assertIsNone(self.bridge.read_context())
        self.root.setProperty('activeChatSession', 'synthetic-native-chat-session')
        self.host._sessions['ws.tui.gpt']['proc'] = types.SimpleNamespace(poll=lambda: None)
        self.assertIsNone(self.bridge.read_context())
        self.host._sessions['ws.tui.gpt']['proc'] = self.native_process
        self.native_process.poll = lambda: 0
        self.assertIsNone(self.bridge.read_context())

    def test_all_native_tui_engines_match_their_actual_input_session(self):
        for engine, terminal in (('GPT_TUI', 'ws.tui.gpt'), ('FLOW_TUI', 'ws.tui.gpt'), ('GROK_TUI', 'ws.tui.grok')):
            with self.subTest(engine=engine):
                self.root.setProperty('engineTarget', engine)
                self.host._sessions.setdefault(terminal, {'write_queue': bytearray(), 'proc': self.native_process})
                self.assertTrue(self.host._write_chat_terminal(terminal, 'läs samma historik\n', user_input=True))
                frame = self.bridge.read_context()
                self.assertIsNotNone(frame)
                self.assertTrue(frame.session_id.endswith(':' + engine))

    def test_read_bookkeeping_failure_keeps_native_line_forwarding(self):

        def fail_read_capture(_):
            raise RuntimeError('Synthetic readonly bookkeeping failure')
        self.controller._capture_flow_read_native_turn = fail_read_capture
        self.assertTrue(self.host._write_chat_terminal('ws.tui.gpt', 'vanlig text\n', user_input=True))
        self.assertIn('vanlig text', self.host._sessions['ws.tui.gpt']['write_queue'].decode())
        self.assertIsNone(self.bridge.read_context())

    def test_resident_request_must_be_current_and_bound_to_the_original_root(self):
        transport = self.controller._resident_chat
        for engine in ('LOCAL_QWEN', 'GROK_WORKER'):
            with self.subTest(engine=engine):
                self.root.setProperty('engineTarget', engine)
                current = transport if engine == 'LOCAL_QWEN' else types.SimpleNamespace(_root=self.root, active_request_id=lambda: '')
                if engine == 'GROK_WORKER':
                    transport._grok = current
                current.active_request_id = lambda: ''
                self.assertIsNone(self.bridge.read_context())
                current.active_request_id = lambda: 'owned-active-native-request'
                self.assertEqual(self.bridge.read_context().request_id, 'owned-active-native-request')
                current._root = None
                self.assertIsNone(self.bridge.read_context())
                current._root = self.root

    def test_replacement_endpoint_requires_fresh_explicit_selection_without_owner_adoption(self):
        self.native_turn()
        self.native_select()
        old = self.server.client_id
        self.server.close()
        self.server = self.qt.FlowOperatorServer(self.budget.path / (self.id().split('.')[-1] + '-replacement'))
        self.host._flow_operator = self.server
        self.assertNotEqual(old, self.server.client_id)
        with self.assertRaisesRegex(ValueError, 'FLOW_READ_RUN_NOT_SELECTED'):
            self.host._flow_operator_action('recover', {'run_id': self.run}, None)
        self.native_select()
        self.assertTrue(self.host._flow_operator_action('recover', {'run_id': self.run}, None)['read_only'])
        self.assertEqual(self.store.run(self.run)['scope']['operator_client'], 'previous-endpoint')

    def test_recover_does_not_auto_capture_or_invoke_status_approval_or_board_publish(self):
        self.native_turn()
        with self.assertRaisesRegex(ValueError, 'FLOW_READ_SELECTION_REQUIRED'):
            self.host._flow_operator_action('recover', {'run_id': self.run}, None)
        self.native_select()
        before = len(self.notifications)
        changes = self.store.db.total_changes
        self.service.status = lambda: self.fail('RECOVERY_CALLED_STATUS')
        self.bridge.approval_handler = lambda *args: self.fail('RECOVERY_REQUESTED_APPROVAL')
        result = self.host._flow_operator_action('recover', {'run_id': self.run}, None)
        self.assertTrue(result['read_only'])
        self.assertFalse(result['control_recovered'])
        self.assertEqual(result['execution_authority'], 'NONE')
        self.assertEqual(len(self.notifications), before)
        self.assertEqual(self.store.db.total_changes, changes)
        self.assertEqual(self.store.run(self.run)['scope']['operator_client'], 'previous-endpoint')
        for control in ('resume', 'pause', 'cancel'):
            with self.assertRaisesRegex(ValueError, 'FLOW_OPERATOR_RUN_NOT_OWNED'):
                self.service.assistant_command(control, {'run_id': self.run}, None, client_id=self.server.client_id)

    def test_new_native_turn_workspace_and_plan_drift_reject_previous_read_selection(self):
        self.native_turn()
        self.native_select()
        self.native_turn()
        with self.assertRaisesRegex(ValueError, 'FLOW_READ_NATIVE_CONTEXT_CHANGED'):
            self.host._flow_operator_action('recover', {'run_id': self.run}, None)
        self.native_select()
        self.workspace.setProperty('currentObjectId', 'ws.changed')
        with self.assertRaisesRegex(ValueError, 'FLOW_READ_NATIVE_CONTEXT_CHANGED'):
            self.host._flow_operator_action('recover', {'run_id': self.run}, None)
        self.native_select()
        self.store.add_jobs(self.run, [dict(key='late', prompt='New actual plan source')])
        with self.assertRaisesRegex(ValueError, 'FLOW_READ_SOURCE_CHANGED'):
            self.host._flow_operator_action('recover', {'run_id': self.run}, None)

    def test_actual_flow_history_activation_captures_but_initial_refresh_does_not(self):
        q = self.qt
        self.native_turn()
        component = q.QQmlComponent(self.engine, q.QUrl.fromLocalFile(str(ROOT / 'qml/components/FlowTuiHole.qml')))
        self.component = component
        self.assertEqual(component.status(), q.QQmlComponent.Status.Ready, [e.toString() for e in component.errors()])
        self.surface = component.createWithInitialProperties({'surfaceHost': self.host, 'width': 1100, 'height': 800})
        self.assertIsNotNone(self.surface, [e.toString() for e in component.errors()])
        self.surface.setParentItem(self.workspace)
        q.QTest.qWait(50)
        self.assertIsNone(self.bridge._read_recovery)
        choice = self.surface.findChild(q.QQuickItem, 'flowRecentRuns')
        self.assertIsNotNone(choice)
        choice.forceActiveFocus()
        q.QTest.keyClick(self.root, q.Qt.Key_Down)
        q.QTest.qWait(30)
        if self.bridge._read_recovery is None:
            q.QTest.keyClick(self.root, q.Qt.Key_Return)
            q.QTest.qWait(30)
        self.assertIsNotNone(self.bridge._read_recovery)
        self.assertEqual(self.service._selected, self.run)

    def test_real_read_command_transport_skips_effect_grants_and_preserves_owner(self):
        from backend import flow_operator as op
        import concurrent.futures
        self.native_turn()
        self.native_select()
        payload = {'run_id': self.run, 'view': 'dependencies', 'job_id': self.jobs[1], 'limit': 1}
        with patch.dict(os.environ, self.server.endpoint_environment()), patch.object(op, 'runtime_authorize_effect', side_effect=AssertionError('READ_GRANT_LOOKUP')):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(op.command, 'recover', payload, 3)
                deadline = time.monotonic() + 4
                while not future.done() and time.monotonic() < deadline:
                    self.server.drain(self.host._flow_operator_action)
                    self.app.processEvents()
                    time.sleep(0.005)
                result = future.result(timeout=1)

            def cli():
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = op.main(['--timeout', '3', 'recover', self.run, '--view', 'detail', '--job-id', self.jobs[0]])
                return (code, json.loads(out.getvalue()))
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(cli)
                deadline = time.monotonic() + 4
                while not future.done() and time.monotonic() < deadline:
                    self.server.drain(self.host._flow_operator_action)
                    self.app.processEvents()
                    time.sleep(0.005)
                code, detail = future.result(timeout=1)
            self.assertEqual(code, 0)
            self.assertEqual(detail['data']['id'], self.jobs[0])
        self.assertTrue(result['read_only'])
        self.assertEqual(result['data']['total'], 1)
        self.assertEqual(self.store.run(self.run)['scope']['operator_client'], 'previous-endpoint')
        for extra in ({'approved': True}, {'native_context': {}}, {'binding': {}}, {'view': 'resume'}):
            with self.assertRaises(op.FlowOperatorError):
                op._payload('recover', {'run_id': self.run, **extra})
