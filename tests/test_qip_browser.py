"""Installed QIP browser regressions: actual Qt Chromium Workers and same bytes."""
from __future__ import annotations
import ast
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DEPENDENCIES = Path(os.environ.get('GG_QIP_TEST_DEPENDENCY_ROOT', str(ROOT)))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(DEPENDENCIES / 'tests'))
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                  QT_QUICK_CONTROLS_STYLE='Basic', PYTHONDONTWRITEBYTECODE='1')
os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = ('--disable-background-networking --use-gl=angle '
    '--use-angle=swiftshader --enable-unsafe-swiftshader')

from backend import qip_lab as core
from backend import application_paths
from backend.test_artifact_budget import ArtifactBudget
from tools import qip_text_recipe as recipe
from test_qip_pipeline import wasm, section, leb
from PySide6.QtCore import QObject, QUrl, Slot, QMetaObject, QTimer, QPointF, QCoreApplication, QEvent
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtWidgets import QApplication
from shiboken6 import delete, isValid


def fixed_wasm(**kwargs):
    raw = wasm(**kwargs)
    pages = max(1, ((kwargs.get('output_length') or 0) + 65535) // 65536)
    return raw.replace(section(5, b'\x01\x00' + leb(pages)),
                       section(5, b'\x01\x01' + leb(pages) + leb(pages)), 1)


def bridge(*, desktop=False):
    source = (ROOT / 'backend/chat_surface_host.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ChatSurfaceHost')
    names = {'qipPrepareBrowser', 'qipBrowserDocument', 'qipStartRecipe', 'qipStart',
             'qipInspect', 'qipStatus', 'qipCancel', 'qipRun'}
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)
               and (node.name in names or (desktop and
                    (node.name.startswith('_desk_') or node.name == '_poll_desktop_operator')))]
    assert names.issubset({node.name for node in methods})
    fixture = ast.Module(body=[ast.ClassDef(name='Bridge', bases=[ast.Name(id='QObject', ctx=ast.Load())],
        keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    namespace = {'QObject': QObject, 'Slot': Slot, 'qip_lab': core, 'json': json,
                 'time': time, 'os': os, 'Path': Path, 'Any': object}
    exec(compile(ast.fix_missing_locations(fixture), 'exact-product-qip-slots', 'exec'), namespace)
    return namespace['Bridge']()


class DenyRemote(QWebEngineUrlRequestInterceptor):
    def __init__(self):
        super().__init__()
        self.remote = []

    def interceptRequest(self, info):
        if info.requestUrl().scheme() in ('http', 'https', 'ws', 'wss', 'ftp'):
            self.remote.append(info.requestUrl().scheme())
            info.block(True)


@unittest.skipUnless(shutil.which('node'), 'Actual Node is required for three-engine parity')
class BrowserQipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QtWebEngineQuick.initialize()
        cls.app = QApplication.instance() or QApplication([])
        if os.name == 'nt':
            for name in ('consola.ttf', 'consolab.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts' / name))
            QFont.insertSubstitution('monospace', 'Consolas')
        cls.app.setFont(QFont('Consolas'))

    def setUp(self):
        self.outer = tempfile.TemporaryDirectory(prefix='gg-qip-browser-test-')
        self.addCleanup(self.outer.cleanup)
        self.budget = ArtifactBudget(Path(self.outer.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.scratch = self.budget.path
        self.patch = patch.object(application_paths, 'PROJECT_ROOT', ROOT)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.profile = QWebEngineProfile()
        self.interceptor = DenyRemote()
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.page = QWebEnginePage(self.profile)
        loaded = []
        self.page.loadFinished.connect(loaded.append)
        self.page.setHtml(core.browser_document(), QUrl.fromLocalFile(str(ROOT / 'knowledge/qip-web/runner.html')))
        self.wait(lambda: loaded, 'Browser document did not load')
        self.assertTrue(loaded[-1])
        self.assertTrue(self.js('Boolean(window.QipBrowser)'), 'Standalone browser asset failed to initialize')
        self.addCleanup(self.close_page)

    def close_page(self):
        self.assertEqual(self.interceptor.remote, [], 'Browser attempted remote traffic')
        self.js('window.QipBrowser.cancel()')
        delete(self.page)
        delete(self.profile)
        self.app.processEvents()
        self.budget.check_budget()

    def wait(self, check, message, seconds=8):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = check()
            if value:
                return value
            QTest.qWait(5)
            time.sleep(.005)  # Let bounded native worker and pipe-reader threads progress too.
        raise AssertionError(message)

    def js(self, expression):
        result = []
        self.page.runJavaScript('JSON.stringify((' + expression + '))', lambda raw: result.append(raw))
        self.wait(lambda: bool(result), 'Browser callback failed')
        return json.loads(result[0])

    def start(self, plan):
        return self.js('window.QipBrowser.start(' + json.dumps(plan, ensure_ascii=True) + ')')

    def result(self):
        return self.wait(lambda: (value if value['state'] != 'RUNNING' else None)
                         if (value := self.js('window.QipBrowser.status()')) else None,
                         'Worker did not terminate')

    def plan(self, modules=None, data=b'\xff\x00\x80A\tB\r\n', seconds=2, step_seconds=1, output=65536):
        modules = modules or [recipe.component_bytes('drop-cr'), recipe.component_bytes('tab-space')]
        paths = []
        for i, raw in enumerate(modules):
            path = self.scratch / f'step-{i}.wasm'
            path.write_bytes(raw)
            paths.append(path)
        spec = {'schema': core.PIPELINE_SCHEMA,
                'input': {'bytes_base64': base64.b64encode(data).decode(), 'mime': 'application/octet-stream'},
                'parameters': {'timeout_seconds': seconds, 'max_output_bytes': output},
                'steps': [{'path': str(path), 'revision': hashlib.sha256(raw).hexdigest(),
                    'input_mime': 'application/octet-stream', 'output_mime': 'application/octet-stream',
                    'parameters': {'timeout_seconds': step_seconds, 'max_output_bytes': min(output, 65536)}}
                    for path, raw in zip(paths, modules)]}
        source = self.scratch / 'recipe.json'
        source.write_text(json.dumps(spec), encoding='utf-8')
        prepared = core.prepare_browser(str(source), recipe=True)
        self.assertEqual(prepared['state'], 'READY', prepared)
        return prepared, spec, source

    def test_exact_native_cli_browser_recipe_and_immutable_snapshot(self):
        path = recipe.write_example(self.scratch / 'text')
        spec = json.loads(path.read_text(encoding='utf-8'))
        native = core.run_pipeline(spec)
        command = [sys.executable, '-X', 'utf8', '-B', '-m', 'backend.qip_lab', 'pipeline', '--spec', str(path)]
        cli = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=12)
        self.assertEqual(cli.returncode, 0, cli.stderr.decode('utf-8', 'replace'))
        cli = json.loads(cli.stdout)
        prepared = core.prepare_browser(str(path), recipe=True)
        self.assertEqual(prepared['state'], 'READY')
        Path(spec['steps'][0]['path']).write_bytes(b'changed after preparation')
        self.start(prepared)
        prepared['steps'][0]['module_base64'] = 'AA=='  # caller mutation cannot change this run
        actual = self.result()
        for value in (native, cli, actual):
            self.assertEqual(value['state'], 'DONE', value)
            self.assertTrue(value['deterministic'])
        for key in ('output_base64', 'output_bytes', 'output_mime'):
            self.assertEqual(actual[key], native[key])
            self.assertEqual(actual[key], cli[key])
        for index in range(2):
            for key in ('component_revision', 'output_base64', 'output_bytes', 'input_mime', 'output_mime'):
                self.assertEqual(actual['steps'][index][key], native['steps'][index][key])
                self.assertEqual(actual['steps'][index][key], cli['steps'][index][key])
        self.assertEqual(base64.b64decode(actual['output_base64']).decode(), 'Name Value\nRäka 42\n')
        self.assertEqual([row['inspection']['bytes'] for row in actual['steps']], [134, 140])
        self.assertEqual(self.js('performance.getEntriesByType("resource").length'), 0)
        self.budget.check_budget()

    def test_opaque_binary_intermediates_match_native(self):
        plan, spec, _ = self.plan(data=bytes(range(256)))
        native = core.run_pipeline(spec)
        self.start(plan)
        actual = self.result()
        self.assertEqual(actual['state'], 'DONE', actual)
        self.assertEqual(actual['output_base64'], native['output_base64'])
        self.assertEqual([r['output_base64'] for r in actual['steps']], [r['output_base64'] for r in native['steps']])

    def test_module_and_input_at_finite_byte_limits(self):
        raw = recipe.component_bytes('drop-cr')
        padding = core.MAX_MODULE_BYTES - len(raw) - 1 - len(leb(core.MAX_MODULE_BYTES - len(raw)))
        padded = raw + section(0, b'\x00' + bytes(padding - 1))
        self.assertEqual(len(padded), core.MAX_MODULE_BYTES)
        plan, spec, _ = self.plan(modules=[padded, recipe.component_bytes('tab-space')],
                                  data=bytes(range(256)) * 256, seconds=4, step_seconds=2)
        native = core.run_pipeline(spec)
        self.assertEqual(native['state'], 'DONE', native)
        self.start(plan)
        actual = self.result()
        self.assertEqual(actual['state'], 'DONE', actual)
        self.assertEqual(actual['output_base64'], native['output_base64'])
        self.assertEqual(actual['input_bytes'], 65536)
        oversized = json.loads(json.dumps(plan))
        oversized['steps'][0]['module_base64'] = base64.b64encode(padded + b'\0').decode()
        self.assertEqual(self.start(oversized)['state'], 'BLOCKED')

    def test_worker_malformed_revision_imports_and_output_limit(self):
        plan, _, _ = self.plan()
        for raw, reason in [(b'bad wasm', 'QIP_BAD_WASM_HEADER'),
                            (fixed_wasm(imports=True), 'QIP_HOST_IMPORTS')]:
            changed = json.loads(json.dumps(plan))
            changed['steps'][0]['module_base64'] = base64.b64encode(raw).decode()
            changed['steps'][0]['component_revision'] = hashlib.sha256(raw).hexdigest()
            self.start(changed)
            actual = self.result()
            self.assertEqual((actual['state'], actual['reason'], actual['failed_step']), ('ERROR', reason, 1))
        plan['steps'][0]['component_revision'] = '0' * 64
        self.start(plan)
        actual = self.result()
        self.assertEqual((actual['state'], actual['reason']), ('ERROR', 'QIP_REVISION_MISMATCH'))
        plan, _, _ = self.plan(modules=[fixed_wasm(output_length=8), fixed_wasm()], output=4)
        self.start(plan)
        actual = self.result()
        self.assertEqual((actual['state'], actual['reason']), ('ERROR', 'QIP_OUTPUT_LIMIT'))

    def test_timeout_and_cancel_preserve_actual_completed_steps(self):
        plan, _, _ = self.plan(modules=[fixed_wasm(), fixed_wasm(loop=True)], step_seconds=0.15)
        self.start(plan)
        actual = self.result()
        self.assertEqual((actual['state'], actual['failed_step']), ('TIMEOUT', 2), actual)
        self.assertEqual([r['state'] for r in actual['steps']], ['DONE', 'TIMEOUT'])
        plan['steps'][1]['parameters']['timeout_seconds'] = 4
        plan['budget']['timeout_seconds'] = 4
        self.start(plan)
        self.wait(lambda: len(self.js('window.QipBrowser.status()')['steps']) == 1, 'First step never completed')
        cancelled = self.js('window.QipBrowser.cancel()')
        self.assertEqual(cancelled['state'], 'CANCELLED')
        self.assertEqual([r['state'] for r in cancelled['steps']], ['DONE'])
        fresh, _, _ = self.plan()
        self.start(fresh)
        actual = self.result()
        self.assertEqual(actual['state'], 'DONE', actual)
        QTest.qWait(200)
        self.assertEqual(self.js('window.QipBrowser.status()')['output_base64'], actual['output_base64'])

    def test_completed_message_cannot_publish_after_elapsed_deadline(self):
        plan, _, _ = self.plan(step_seconds=0.1, seconds=0.1)
        # Delay the timer task and block the browser's main event loop while a
        # real Worker finishes. Publication itself must enforce the deadline.
        script = '''(function(plan) {
          const original = window.setTimeout;
          window.setTimeout = (fn, ms) => original(fn, ms + 1000);
          try {
            const result = window.QipBrowser.start(plan);
            const until = performance.now() + 300;
            while (performance.now() < until) {}
            return result;
          } finally { window.setTimeout = original; }
        })(''' + json.dumps(plan) + ')'
        self.js(script)
        actual = self.result()
        self.assertEqual((actual['state'], actual['failed_step']), ('TIMEOUT', 1), actual)
        self.assertNotIn('output_base64', actual)

    def test_finite_bounds_and_unbounded_native_compatibility(self):
        unbounded = self.scratch / 'unbounded.wasm'
        unbounded.write_bytes(wasm())
        self.assertEqual(core.run_bytes(str(unbounded), b'abc')['state'], 'DONE')
        self.assertEqual(core.prepare_browser(str(unbounded))['reason'], 'QIP_BROWSER_DECLARED_MAX_REQUIRED')
        plan, _, _ = self.plan()
        for raw, reason in [(wasm(), 'QIP_BROWSER_DECLARED_MAX_REQUIRED'),
                            (fixed_wasm().replace(section(5, b'\x01\x01\x01\x01'),
                              section(5, b'\x01\x01' + leb(2049) + leb(2049))), 'QIP_MEMORY_LIMIT')]:
            changed = json.loads(json.dumps(plan))
            changed['steps'][0]['module_base64'] = base64.b64encode(raw).decode()
            changed['steps'][0]['component_revision'] = hashlib.sha256(raw).hexdigest()
            self.start(changed)
            self.assertEqual(self.result()['reason'], reason)
        for key, value in [('timeout_seconds', 33), ('max_output_bytes', 1048577)]:
            changed = json.loads(json.dumps(plan))
            changed['budget'][key] = value
            self.assertEqual(self.start(changed)['state'], 'BLOCKED')
        changed = json.loads(json.dumps(plan))
        changed['input_base64'] = base64.b64encode(bytes(65537)).decode()
        self.assertEqual(self.start(changed)['state'], 'BLOCKED')

    def test_browser_and_native_render_abi_remain_equivalent(self):
        source = (ROOT / 'knowledge/qip-web/qip-worker.js').read_text(encoding='utf-8')
        browser = source[source.index('  function globalValue('):source.index('  async function execute(')]
        native = core._NODE_RUNNER[core._NODE_RUNNER.index('function globalValue('):core._NODE_RUNNER.index('async function main(')]
        native = native.replace('return Buffer.from(new Uint8Array(exp.memory.buffer, outputPtr, outputLen));',
                                'return new Uint8Array(exp.memory.buffer, outputPtr, outputLen).slice();')
        self.assertEqual(''.join(browser.split()), ''.join(native.split()))

    def test_retire_active_browser_scene_exits_cleanly(self):
        child = subprocess.run([sys.executable, '-X', 'utf8', '-X', 'faulthandler', '-B',
                                str(Path(__file__)), '--retire-active-browser'],
            cwd=ROOT, timeout=18, capture_output=True, text=True, encoding='utf-8', errors='replace',
            env=dict(os.environ, TEMP=str(self.scratch), TMP=str(self.scratch),
                     GG_DESKTOP_STATE_ROOT=str(self.scratch / 'retire-state'),
                     GG_DESKTOP_DATA_ROOT=str(self.scratch / 'retire-data')))
        self.assertEqual(child.returncode, 0, (child.stdout + child.stderr)[-4000:])
        self.assertIn('PASS active-browser-retirement', child.stdout)
        self.budget.check_budget()

    def test_existing_qip_pane_lazy_browser_recipe_render_status_cancel(self):
        engine = QQmlEngine()
        warnings = []
        engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
        component = QQmlComponent(engine)
        source = (ROOT / 'qml/components/QipSurface.qml').read_text(encoding='utf-8')
        component.setData(source.encode(), QUrl.fromLocalFile(str(DEPENDENCIES / 'qml/components/QipSurface.qml')))
        self.wait(lambda: component.status() != QQmlComponent.Loading, 'QIP QML import did not complete')
        self.assertFalse(component.isError(), [error.toString() for error in component.errors()])
        root = component.create()
        self.assertIsNotNone(root)
        host = bridge()
        window = QQuickWindow()
        root.setParentItem(window.contentItem())
        root.setWidth(1000)
        root.setHeight(700)
        root.setProperty('surfaceHost', host)
        window.show()  # The explicitly offscreen platform creates no OS window or focus.
        invoke = engine.evaluate('(function(root, name, args) { return root[name].apply(root, args); })')
        def call(name, *args):
            value = invoke.call([engine.newQObject(root), engine.toScriptValue(name), engine.toScriptValue(list(args))])
            self.assertFalse(value.isError(), value.toString())
            return value.toVariant()
        try:
            self.assertIsNone(root.findChild(QObject, 'qipBrowserRuntime'))
            button = root.findChild(QObject, 'qipBrowserMode')
            self.assertIsNotNone(button)
            button.clicked.emit()
            self.assertTrue(root.property('browserMode'))
            path = recipe.write_example(self.scratch / 'qml-text')
            self.assertTrue(call('runRecipe', str(path)))
            try:
                self.wait(lambda: root.property('jobState') == 'DONE', 'QIP pane browser recipe failed')
            except AssertionError as error:
                runtime = root.findChild(QObject, 'qipBrowserRuntime')
                raise AssertionError(str(error) + '; state=' + str(root.property('jobState'))
                    + '; notice=' + str(root.property('notice')) + '; report=' + str(root.property('reportJson'))
                    + '; runtime=' + str(runtime is not None) + '; ready='
                    + str(runtime.property('ready') if runtime else None) + '; warnings=' + str(warnings)) from error
            report = json.loads(root.property('reportJson'))
            self.assertEqual(report['engine'], 'browser')
            self.assertEqual(base64.b64decode(report['output_base64']).decode(), 'Name Value\nRäka 42\n')
            self.assertEqual(len(report['steps']), 2)
            self.assertFalse(root.property('browserActive'))
            terminal_generation = root.property('browserGeneration')
            spec = json.loads(path.read_text(encoding='utf-8'))
            self.assertTrue(call('inspectFile', spec['steps'][0]['path']))
            self.assertGreater(root.property('browserGeneration'), terminal_generation)
            replacement = recipe.component_bytes('tab-space')
            Path(spec['steps'][0]['path']).write_bytes(replacement)
            self.assertTrue(call('runModule'))
            self.wait(lambda: root.property('jobState') == 'DONE', 'QIP pane single render failed')
            single = json.loads(root.property('reportJson'))
            self.assertEqual(single['engine'], 'browser')
            self.assertEqual(single['component_revision'], hashlib.sha256(replacement).hexdigest())
            self.assertEqual(single['inspection']['component_revision'], single['component_revision'])
            looping = self.scratch / 'qml-loop.wasm'
            looping.write_bytes(fixed_wasm(loop=True))
            self.assertTrue(call('inspectFile', str(looping)))
            self.assertTrue(call('runModule'))
            self.assertTrue(call('cancelModule'))
            self.wait(lambda: root.property('jobState') == 'CANCELLED', 'QIP pane cancel did not complete')
            self.assertFalse(warnings, warnings)
            self.assertEqual(self.app.platformName(), 'offscreen', 'Owned scene must not create an OS window')
        finally:
            if root.property('running'):
                call('cancelModule')
                QTest.qWait(50)
            call('clearModule')
            QTest.qWait(50)
            root.setParentItem(None)
            root.deleteLater()
            component.deleteLater()
            QTest.qWait(50)
            engine.deleteLater()
            window.deleteLater()
            QTest.qWait(50)
            self.app.processEvents()

    def test_exact_qip_popup_location_select_cancel_and_scope_rejection(self):
        from backend import desktop_operator as operator
        engine = QQmlEngine()
        window_component = QQmlComponent(engine)
        window_component.setData(b'''import QtQuick
import QtQuick.Controls
ApplicationWindow {
 id: main; width:1000; height:780; visible:true; title:"Owned QIP picker test"
 property real deskX:41; property real deskY:42; property string deskShape:"pointer"
 property bool deskFromChrome:false
 TextField { objectName:"outsideQipInput"; x:20; y:20; width:170 }
 Item { objectName:"deskAgentCursor";width:10;height:10;z:10001;x:main.deskX;y:main.deskY
   Rectangle {anchors.fill:parent;color:"gold"} }
}''', QUrl('file:///owned-qip-picker.qml'))
        self.assertFalse(window_component.isError(), [e.toString() for e in window_component.errors()])
        main = window_component.create()
        host = bridge(desktop=True)
        host._qml_root = main
        host._external_embed = None
        host._desk_job = None
        host._desk_dispatching = False
        host._desk_observation_seq = 0
        host._desk_timer = QTimer(host)
        host._gpt_tui_busy = lambda: False
        host._tui_hole = lambda: None
        host.walletCaptureToken = lambda: 0
        host.walletCaptureAllowed = lambda token: token == 0
        host._desk_payment_target = lambda cmd, previous=None: None
        component = QQmlComponent(engine)
        source = (ROOT / 'qml/components/QipSurface.qml').read_text(encoding='utf-8')
        # Import the actual rendered component as a named QML type. Only its
        # dependency import location is adjusted to reuse installed theme files.
        fixture_root = self.scratch / 'picker-app'
        fixture_components = fixture_root / 'qml/components'
        fixture_components.mkdir(parents=True)
        dependencies_url = QUrl.fromLocalFile(str(DEPENDENCIES / 'qml/components')).toString()
        source = source.replace('import "." as RuntimeTheme', 'import "' + dependencies_url + '" as RuntimeTheme')
        source = source.replace('import QtQuick\n', 'import QtQuick\nimport "' + dependencies_url + '"\n', 1)
        (fixture_components / 'QipSurface.qml').write_text(source, encoding='utf-8')
        fixture_patch = patch.object(application_paths, 'PROJECT_ROOT', fixture_root)
        fixture_patch.start()
        self.addCleanup(fixture_patch.stop)
        named = ('import QtQuick\nimport "' + QUrl.fromLocalFile(str(fixture_components)).toString()
                 + '" as GG\nGG.QipSurface {}')
        component.setData(named.encode(), QUrl.fromLocalFile(str(fixture_root / 'picker-shell.qml')))
        self.wait(lambda: component.status() != QQmlComponent.Loading, 'Actual QipSurface import stalled')
        root = component.create()
        self.assertIsNotNone(root)
        root.setParent(main)
        root.setParentItem(main.contentItem())
        root.setWidth(1000)
        root.setHeight(700)
        root.setY(60)
        root.setProperty('surfaceHost', host)
        invoke = engine.evaluate('(function(root, name, args) { return root[name].apply(root, args); })')
        def call(name, *args):
            value = invoke.call([engine.newQObject(root), engine.toScriptValue(name), engine.toScriptValue(list(args))])
            self.assertFalse(value.isError(), value.toString())
            return value.toVariant()
        path = recipe.write_example(self.scratch / 'picker-text')
        wasm_path = self.scratch / 'picker-text/drop-cr.wasm'
        owners = [root.findChild(QObject, name) for name in ('qipRecipeDialog', 'qipWasmDialog')]
        self.assertTrue(all(owners))
        try:
            for owner, target in zip(owners, (path, wasm_path)):
                owner.setProperty('currentFolder', QUrl.fromLocalFile(str(target.parent)))
                accepted = []
                owner.accepted.connect(lambda: accepted.append(True))
                QMetaObject.invokeMethod(owner, 'open')
                self.wait(lambda: owner.property('visible'), 'Actual QIP file picker did not open')
                QTest.qWait(60)
                title = owner.property('title')
                command = operator.validate_command(dict(schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND,
                    command_id='deskop-qip-picker-fixture', action='KEY', text='Ctrl+L', window_title=title))
                windows = tuple(self.app.topLevelWindows())
                focus = self.app.focusWindow()
                host._desk_bind_dialog(command)
                scope = host._desk_popup_bound_scope()
                self.assertIs(scope['owner'], owner)
                self.assertIs(scope['controller'], root)
                host._desk_send_key('Ctrl+L')
                bar, field, content, folder = host._desk_folder_parts(main)
                self.assertIs(host._desk_input_focus(main), field)
                field.setProperty('privateSensitive', True)
                before = field.property('text')
                with self.assertRaises(RuntimeError):
                    host._desk_send_key('Ctrl+A')
                self.assertEqual(field.property('text'), before)
                field.setProperty('privateSensitive', False)
                host._desk_send_key('Ctrl+A')
                host._desk_send_key('Backspace')
                for char in str(target):
                    host._desk_send_char(char)
                self.assertEqual(field.property('text'), str(target))
                host._desk_send_key('Enter')
                self.wait(lambda: accepted, 'Actual typed QIP file path was not selected')
                host._desk_release_dialog()
                self.assertFalse(owner.property('visible'))
                self.assertEqual(tuple(self.app.topLevelWindows()), windows)
                self.assertIs(self.app.focusWindow(), focus)
                self.assertEqual(main.findChild(QObject, 'outsideQipInput').property('text'), '')
                if target == path:
                    self.wait(lambda: root.property('jobState') in {'DONE', 'ERROR', 'BLOCKED', 'TIMEOUT'},
                              'Selected native recipe did not finish')
                    report = json.loads(root.property('reportJson'))
                    self.assertEqual(report['state'], 'DONE', report)
                    self.assertEqual(len(report['steps']), 2)
                else:
                    self.assertEqual(json.loads(root.property('reportJson'))['state'], 'READY')
                accepted.clear()
                QMetaObject.invokeMethod(owner, 'open')
                QTest.qWait(60)
                host._desk_bind_dialog(command)
                host._desk_send_key('Ctrl+L')
                pending = [host._desk_popup_bound_scope()['popup']]
                cancel_buttons = []
                retained = []
                while pending:
                    item = pending.pop()
                    retained.append(item)
                    if not item.isVisible() or not item.isEnabled():
                        continue
                    if host._desk_inherits(item, 'QQuickAbstractButton'):
                        role = QQmlExpression(qmlContext(owner), item,
                            'PickerControls.DialogButtonBox.buttonRole === PickerControls.DialogButtonBox.RejectRole')
                        value = role.evaluate()
                        if isinstance(value, tuple):
                            value = value[0]
                        if not role.hasError() and value is True:
                            cancel_buttons.append(item)
                    pending.extend(item.childItems())
                self.assertEqual(len(cancel_buttons), 1)
                button = cancel_buttons[0]
                point = button.mapToItem(main.contentItem(), QPointF(button.width()/2, button.height()/2))
                host._desk_send_click(round(point.x()), round(point.y()), 'left')
                self.wait(lambda: not owner.property('visible'), 'QIP picker did not cancel')
                host._desk_release_dialog()
                self.assertFalse(accepted, 'Cancel must not select or run a file')
                # The inherited context-menu path uses this exact owner's
                # Controls namespace and cannot create an external window.
                QMetaObject.invokeMethod(owner, 'open')
                QTest.qWait(60)
                host._desk_bind_dialog(command)
                host._desk_send_key('Ctrl+L')
                _bar, field, _content, _folder = host._desk_folder_parts(main)
                point = field.mapToItem(main.contentItem(), QPointF(field.width()/2, field.height()/2))
                host._desk_send_click(round(point.x()), round(point.y()), 'right')
                menu_expression = QQmlExpression(qmlContext(owner), field, 'PickerControls.ContextMenu.menu')
                menu = menu_expression.evaluate()
                if isinstance(menu, tuple):
                    menu = menu[0]
                self.assertFalse(menu_expression.hasError())
                type_expression = QQmlExpression(qmlContext(owner), field,
                    'PickerControls.ContextMenu.menu.popupType === PickerControls.Popup.Item')
                popup_type = type_expression.evaluate()
                if isinstance(popup_type, tuple):
                    popup_type = popup_type[0]
                self.assertIs(popup_type, True)
                self.assertTrue(menu.property('visible'))
                self.assertEqual(tuple(self.app.topLevelWindows()), windows)
                self.assertIs(self.app.focusWindow(), focus)
                QMetaObject.invokeMethod(menu, 'close')
                QMetaObject.invokeMethod(owner, 'close')
                host._desk_release_dialog()
            # A matching title/objectName outside a real QipSurface stays rejected.
            fake_component = QQmlComponent(engine)
            fake_component.setData(b'''import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
Item {
 objectName:"workspaceQipPane"; property var surfaceHost:null
 FileDialog {objectName:"qipRecipeDialog";title:"RUN LOCAL QIP RECIPE";
 options:FileDialog.DontUseNativeDialog;popupType:Popup.Item;modality:Qt.NonModal}
}''', QUrl('file:///unowned-qip-picker.qml'))
            fake = fake_component.create()
            fake.setParent(main)
            fake.setParentItem(main.contentItem())
            fake.setProperty('surfaceHost', host)
            dummy = fake.findChild(QObject, 'qipRecipeDialog')
            QMetaObject.invokeMethod(dummy, 'open')
            QTest.qWait(50)
            with self.assertRaises(RuntimeError):
                host._desk_dialog_window('RUN LOCAL QIP RECIPE')
            QMetaObject.invokeMethod(dummy, 'close')
            fake.deleteLater()
            fake_component.deleteLater()
        finally:
            if getattr(host, '_desk_window_title', ''):
                host._desk_release_dialog()
            for owner in owners:
                QMetaObject.invokeMethod(owner, 'close')
            if root.property('running'):
                call('cancelModule')
                QTest.qWait(60)
            call('clearModule')
            main.close()
            root.deleteLater()
            component.deleteLater()
            window_component.deleteLater()
            QTest.qWait(50)
            engine.deleteLater()
            main.deleteLater()
            host.deleteLater()
            QTest.qWait(50)


def retire_active_browser():
    """Ordinary QObject retirement during an actual looping browser Worker.

    No clearModule/cancel call, delayed test teardown workaround or OS window
    is used. Page retirement itself must destroy its Worker and fence callbacks.
    """
    QtWebEngineQuick.initialize()
    app = QApplication([])
    with tempfile.TemporaryDirectory(prefix='gg-qip-retire-') as raw:
        with ArtifactBudget(Path(raw)) as budget, patch.object(application_paths, 'PROJECT_ROOT', ROOT):
            module = budget.path / 'loop.wasm'
            module.write_bytes(fixed_wasm(loop=True))
            engine = QQmlEngine()
            warnings = []
            engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
            component = QQmlComponent(engine)
            source = (ROOT / 'qml/components/QipSurface.qml').read_text(encoding='utf-8')
            component.setData(source.encode(), QUrl.fromLocalFile(str(DEPENDENCIES / 'qml/components/QipSurface.qml')))
            began = time.monotonic()
            while component.status() == QQmlComponent.Loading and time.monotonic() - began < 5:
                QTest.qWait(10)
            assert not component.isError(), [error.toString() for error in component.errors()]
            root = component.create()
            assert root is not None
            window = QQuickWindow()
            root.setParentItem(window.contentItem())
            root.setWidth(1000)
            root.setHeight(700)
            host = bridge()
            root.setProperty('surfaceHost', host)
            root.setProperty('browserMode', True)
            window.show()
            invoke = engine.evaluate('(function(root, name, args) { return root[name].apply(root, args); })')
            def call(name, *args):
                result = invoke.call([engine.newQObject(root), engine.toScriptValue(name), engine.toScriptValue(list(args))])
                assert not result.isError(), result.toString()
                return result.toVariant()
            assert call('inspectFile', str(module))
            assert call('runModule')
            began = time.monotonic()
            while root.property('jobState') != 'RUNNING' and time.monotonic() - began < 5:
                QTest.qWait(5)
                time.sleep(.005)
            assert root.property('jobState') == 'RUNNING', (root.property('notice'), warnings)
            runtime = root.findChild(QObject, 'qipBrowserRuntime')
            assert runtime is not None
            retired = []
            root.destroyed.connect(lambda: retired.append(True))
            root.deleteLater()  # Ordinary QML scene retirement; no explicit stop/clear.
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            assert retired == [True] and not isValid(root) and not isValid(runtime)
            QTest.qWait(300)
            assert window.findChild(QObject, 'qipBrowserRuntime') is None
            assert not warnings, warnings
            window.close()
            engine.deleteLater()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            budget.check_budget()
    print('PASS active-browser-retirement', flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--retire-active-browser']:
        retire_active_browser()
    else:
        unittest.main(verbosity=2)
