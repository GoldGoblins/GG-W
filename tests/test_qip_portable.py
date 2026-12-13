"""Portable QIP installed regressions: actual Node + native Qt, no main/provider jobs."""
from __future__ import annotations

import ast
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                  QT_QUICK_CONTROLS_STYLE='Basic', PYTHONDONTWRITEBYTECODE='1')

from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from PySide6.QtCore import QObject, QUrl, Slot, Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest, QSignalSpy
from shiboken6 import delete
from test_qip_pipeline import wasm


from backend import qip_lab as core
from tools import qip_text_recipe as recipe

PAIRS = {name: (None, (ROOT / name).read_text(encoding='utf-8')) for name in (
    'backend/chat_surface_host.py', 'qml/components/QipSurface.qml', 'tools/qip_text_recipe.py')}


def native_bridge():
    """Use the exact new/existing Qt slots from the rendered product host.

    The whole main host is deliberately not constructed: only the owned QIP
    fixture is registered in the offscreen engine; no desktop/provider/session.
    """
    tree = ast.parse(PAIRS['backend/chat_surface_host.py'][1])
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ChatSurfaceHost')
    names = {'qipStartRecipe', 'qipStart', 'qipInspect', 'qipStatus', 'qipCancel', 'qipRun'}
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in methods} == names
    namespace = {'QObject': QObject, 'Slot': Slot, 'qip_lab': core, 'json': json}
    fixture = ast.Module(body=[ast.ClassDef(name='Bridge', bases=[ast.Name(id='QObject', ctx=ast.Load())],
                         keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    exec(compile(ast.fix_missing_locations(fixture), 'exact-product-qip-slots', 'exec'), namespace)
    return namespace['Bridge']()


@unittest.skipUnless(shutil.which('node'), 'Actual installed Node required')
class PortableQipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == 'nt':
            for name in ('consola.ttf', 'consolab.ttf', 'consolai.ttf', 'consolaz.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts' / name))
            QFont.insertSubstitution('monospace', 'Consolas')
        cls.app.setFont(QFont('Consolas'))

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-qip-portable023-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path
        temp = patch.object(tempfile, 'tempdir', str(self.root))
        temp.start()
        self.addCleanup(temp.stop)
        self.path = recipe.write_example(self.root / 'example')
        self.spec = json.loads(self.path.read_text(encoding='utf-8'))
        self.engine = QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda errors: self.warnings.extend(e.toString() for e in errors))
        # Same product pane in an owned offscreen Window, following the existing
        # Research UI fixture's engine/root ownership instead of manual Item GC.
        source = PAIRS['qml/components/QipSurface.qml'][1]
        source = source.replace('Item {\n    id: root\n',
                                'Window { width: 1000; height: 720; visible: true\n'
                                'property int fixtureNonNative: FileDialog.DontUseNativeDialog\n'
                                'property int fixtureItemPopup: Popup.Item\n'
                                'Item {\n    anchors.fill: parent\n    id: root\n', 1) + '\n}\n'
        # A staging overlay may borrow unchanged installed theme/control assets;
        # the pane source above is always the exact selected product source.
        dependencies = Path(os.environ.get('GG_QIP_TEST_DEPENDENCY_ROOT', ROOT))
        self.engine.loadData(source.encode(), QUrl.fromLocalFile(str(dependencies / 'qml/components/QipSurface.qml')))
        self.assertTrue(self.engine.rootObjects(), '\n'.join(self.warnings))
        self.window = self.engine.rootObjects()[0]
        self.pane = self.window.findChild(QQuickItem, 'workspaceQipPane')
        self.assertIsNotNone(self.pane)
        self.bridge = native_bridge()
        QQmlEngine.setObjectOwnership(self.bridge, QQmlEngine.CppOwnership)
        self.pane.setProperty('surfaceHost', self.bridge)
        QTest.qWait(20)
        self.addCleanup(self.dispose)

    def dispose(self):
        with core._JOBS_LOCK:
            jobs = list(core._JOBS)
        for job_id in jobs:
            if core.job_status(job_id)['state'] in {'RUNNING', 'CANCELLING'}:
                core.cancel(job_id)
                self.wait_job(job_id)
        self.window.close()
        delete(self.engine)
        QTest.qWait(5)
        self.budget.check_budget()

    def invoke(self, name, *args):
        expression = '(function(item) { return item.' + name + '(' + ','.join(json.dumps(arg) for arg in args) + '); })'
        function = self.engine.evaluate(expression)
        result = function.call([self.engine.newQObject(self.pane)])
        self.assertFalse(result.isError(), result.toString())
        return result

    def wait_job(self, job_id, seconds=6):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = core.job_status(job_id)
            if value['state'] not in {'RUNNING', 'CANCELLING'}:
                return value
            self.app.processEvents()
            time.sleep(.01)  # let the real Python worker/pipe-reader threads run
        self.fail('Owned QIP worker did not terminate')

    def native_run(self, path=None):
        began = time.monotonic()
        self.assertTrue(self.invoke('runRecipe', str(path or self.path)).toBool())
        self.assertLess(time.monotonic() - began, .5)
        job_id = self.pane.property('jobId')
        self.assertTrue(job_id)
        result = self.wait_job(job_id)
        self.invoke('pollModule')
        self.assertEqual(self.pane.property('jobState'), result['state'])
        self.assertEqual(json.loads(self.pane.property('reportJson')), result)
        return result

    @staticmethod
    def comparable(result):
        return {'state': result['state'], 'output_base64': result.get('output_base64'),
                'output_bytes': result.get('output_bytes'), 'output_mime': result.get('output_mime'),
                'steps': [{key: row.get(key) for key in ('step', 'state', 'component_revision',
                         'input_bytes', 'input_mime', 'output_mime', 'output_bytes', 'output_base64',
                         'deterministic')} for row in result['steps']]}

    def write_spec(self, value):
        self.path.write_text(json.dumps(value), encoding='utf-8')

    def test_actual_example_cli_native_parity_and_every_intermediate_visible(self):
        # Generator itself is also exercised as its product CLI in an owned file.
        generator = self.root / 'qip_text_recipe.py'
        generator.write_text(PAIRS['tools/qip_text_recipe.py'][1], encoding='utf-8')
        code, stdout, stderr, trigger = run_bounded(
            [sys.executable, '-X', 'utf8', '-B', str(generator), '--directory', str(self.root / 'cli-generated')],
            cwd=ROOT, timeout=5, max_output_bytes=8192,
            env={'TEMP': str(self.root), 'TMP': str(self.root), 'PYTHONPATH': str(ROOT)})
        self.assertEqual((code, trigger), (0, 'NONE'), stderr.decode('utf-8', 'replace'))
        cli_path = Path(stdout.decode('utf-8').strip())
        cli_spec = json.loads(cli_path.read_text(encoding='utf-8'))
        self.assertEqual([row['revision'] for row in cli_spec['steps']],
                         [row['revision'] for row in self.spec['steps']])
        # Exact same files and component revisions through CLI and native.
        code, stdout, stderr, trigger = run_bounded(
            [sys.executable, '-X', 'utf8', '-B', '-m', 'backend.qip_lab', 'pipeline', '--spec', str(self.path)],
            cwd=ROOT, timeout=8, max_output_bytes=65536, env={'TEMP': str(self.root), 'TMP': str(self.root)})
        self.assertEqual((code, trigger), (0, 'NONE'), stderr.decode('utf-8', 'replace'))
        cli = json.loads(stdout)
        native = self.native_run()
        self.assertEqual(cli['state'], 'DONE', cli)
        self.assertEqual(self.comparable(cli), self.comparable(native))
        expected = ['Name\tValue\nRäka\t42\n', 'Name Value\nRäka 42\n']
        for index, row in enumerate(native['steps']):
            self.assertEqual(base64.b64decode(row['output_base64']).decode('utf-8'), expected[index])
            self.assertEqual(row['component_revision'], self.spec['steps'][index]['revision'])
            self.assertEqual(row['inspection']['imports'], [])
            self.assertEqual(row['inspection']['memories'], [{'min': 1, 'max': 1, 'min_bytes': 65536,
                                                              'max_bytes': 65536, 'limit_ok': True}])
        inspector = self.pane.findChild(QObject, 'qipRecipeReport')
        self.assertIsNotNone(inspector)
        self.assertEqual(json.loads(inspector.property('text')), native)
        self.assertTrue(inspector.property('readOnly'))
        self.assertEqual(len(json.loads(inspector.property('text'))['steps']), 2)
        self.assertFalse(self.warnings, '\n'.join(self.warnings))
        self.budget.check_budget()

    def test_invalid_late_step_imports_and_stale_revision_execute_nothing(self):
        original = json.loads(json.dumps(self.spec))
        with patch.object(core, 'run_bounded', side_effect=AssertionError('Rejected recipe executed')):
            invalid = json.loads(json.dumps(original))
            invalid['steps'][-1]['output_mime'] = 'bad mime'
            self.write_spec(invalid)
            before = len(core._JOBS)
            bad = json.loads(self.bridge.qipStartRecipe(str(self.path)))
            self.assertEqual(bad['state'], 'BLOCKED')
            self.assertEqual(len(core._JOBS), before)
            self.write_spec(original)
            component = Path(original['steps'][1]['path'])
            component.write_bytes(wasm(imports=True))
            imported = self.native_run()
            self.assertEqual(imported['state'], 'BLOCKED')
            self.assertEqual(imported['reason'], 'QIP_HOST_IMPORTS')
            self.assertEqual(imported['steps'], [])
            component.write_bytes(recipe.component_bytes('drop-cr'))
            stale = self.native_run()
            self.assertEqual(stale['reason'], 'QIP_REVISION_MISMATCH')
            self.assertEqual(stale['steps'], [])
            self.assertEqual(json.loads(self.bridge.qipStartRecipe('-'))['reason'], 'QIP_LOCAL_SPEC_REQUIRED')
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_native_shared_deadline_and_cancel_keep_actual_completed_step(self):
        looping = self.root / 'loop.wasm'
        looping.write_bytes(wasm(loop=True))
        self.spec['steps'][1]['path'] = str(looping)
        self.spec['steps'][1]['revision'] = hashlib.sha256(looping.read_bytes()).hexdigest()
        self.spec['parameters']['timeout_seconds'] = .8
        self.write_spec(self.spec)
        result = self.native_run()
        self.assertEqual(result['state'], 'TIMEOUT', result)
        self.assertEqual([row['state'] for row in result['steps']], ['DONE', 'TIMEOUT'])
        self.assertEqual(base64.b64decode(result['steps'][0]['output_base64']).decode('utf-8'), 'Name\tValue\nRäka\t42\n')
        self.assertLess(result['steps'][1]['budget']['timeout_seconds'], .8)
        self.spec['parameters']['timeout_seconds'] = 4
        self.write_spec(self.spec)
        entered_second = threading.Event()
        launches = []
        real_run = core.run_bounded

        def observe_launch(*args, **kwargs):
            launches.append(args[0][-2])
            if len(launches) == 2:
                entered_second.set()
            return real_run(*args, **kwargs)

        with patch.object(core, 'run_bounded', side_effect=observe_launch):
            self.assertTrue(self.invoke('runRecipe', str(self.path)).toBool())
            active = self.pane.property('jobId')
            deadline = time.monotonic() + 3
            while not entered_second.is_set() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(entered_second.is_set())
            # The single existing registry prevents concurrent recipe/module jobs.
            busy = core.start(str(looping), '')
            self.assertEqual(busy['reason'], 'QIP_ALREADY_RUNNING')
            self.assertTrue(self.invoke('cancelModule').toBool())
            result = self.wait_job(active)
            self.invoke('pollModule')
        self.assertEqual(result['state'], 'CANCELLED', result)
        self.assertEqual(result['steps'][0]['state'], 'DONE')
        self.assertEqual(result['steps'][1]['state'], 'CANCELLED')
        self.assertEqual(result['job_id'], active)
        self.assertEqual(self.pane.property('jobState'), 'CANCELLED')
        self.assertEqual(len(launches), 2)
        inspector = self.pane.findChild(QObject, 'qipRecipeReport')
        self.assertEqual(json.loads(inspector.property('text')), result)
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_generator_conditions_and_single_component_path_retained(self):
        for text, reason in [('a\rb', 'LONE_CR_NOT_SUPPORTED'), ('x' * 65537, 'TEXT_INPUT_TOO_LARGE')]:
            with self.assertRaisesRegex(ValueError, reason):
                recipe.write_example(self.root / 'invalid', text)
            self.assertFalse((self.root / 'invalid').exists())
        before = {path.name: path.read_bytes() for path in self.path.parent.iterdir()}
        with self.assertRaisesRegex(FileExistsError, 'EXAMPLE_TARGET_EXISTS'):
            recipe.write_example(self.path.parent)
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.path.parent.iterdir()})
        component = self.spec['steps'][1]['path']
        self.assertTrue(self.invoke('inspectFile', component).toBool())
        input_area = self.pane.findChild(QObject, 'qipInput')
        input_area.setProperty('text', 'å\t42')
        self.assertTrue(self.invoke('runModule').toBool())
        value = self.wait_job(self.pane.property('jobId'))
        self.invoke('pollModule')
        self.assertEqual(value['state'], 'DONE')
        self.assertEqual(value['output_text'], 'å 42')
        self.assertEqual(input_area.property('text'), 'å\t42')
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_full_size_and_binary_bytes_remain_lossless_across_steps(self):
        for raw in (b'\xff\0\x80\xc0\xaf\xfe', b'\t' * 65536, b'', '😀\tA\r\n'.encode()):
            self.spec['input'] = {'bytes_base64': base64.b64encode(raw).decode(), 'mime': 'application/octet-stream'}
            for row in self.spec['steps']:
                row['input_mime'] = row['output_mime'] = 'application/octet-stream'
            self.write_spec(self.spec)
            value = self.native_run()
            self.assertEqual(value['state'], 'DONE', value)
            self.assertEqual(base64.b64decode(value['steps'][0]['output_base64']), raw.replace(b'\r', b''))
            self.assertEqual(base64.b64decode(value['output_base64']), raw.replace(b'\r', b'').replace(b'\t', b' '))
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_cancel_before_publication_keeps_finished_intermediates(self):
        entered, finish = threading.Event(), threading.Event()
        real_pipeline = core.run_pipeline

        def finish_after_cancel(spec, **kwargs):
            value = real_pipeline(spec, **kwargs)
            entered.set()
            if not finish.wait(3):
                raise TimeoutError('Owned publication fixture timed out')
            return value

        with patch.object(core, 'run_pipeline', side_effect=finish_after_cancel):
            self.assertTrue(self.invoke('runRecipe', str(self.path)).toBool())
            deadline = time.monotonic() + 3
            while not entered.is_set() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            try:
                self.assertTrue(entered.is_set())
                self.assertTrue(self.invoke('cancelModule').toBool())
            finally:
                finish.set()
            value = self.wait_job(self.pane.property('jobId'))
            self.invoke('pollModule')
        self.assertEqual(value['state'], 'CANCELLED', value)
        self.assertEqual([row['state'] for row in value['steps']], ['DONE', 'DONE'])
        self.assertEqual(base64.b64decode(value['output_base64']).decode('utf-8'), 'Name Value\nRäka 42\n')
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_file_choosers_are_same_scene_nonmodal_and_do_not_activate_a_window(self):
        before = QGuiApplication.focusWindow()
        activation = QSignalSpy(self.window.activeChanged)
        names = ('qipRecipeDialog', 'qipWasmDialog')
        for name in names:
            dialog = self.pane.findChild(QObject, name)
            self.assertIsNotNone(dialog)
            def value(prop):
                function = self.engine.evaluate('(function(dialog) { return Number(dialog.' + prop + '); })')
                result = function.call([self.engine.newQObject(dialog)])
                self.assertFalse(result.isError(), result.toString())
                return result.toInt()
            self.assertEqual(value('popupType'), self.window.property('fixtureItemPopup'))
            self.assertNotEqual(value('options') & self.window.property('fixtureNonNative'), 0)
            self.assertEqual(value('modality'), Qt.WindowModality.NonModal.value)
            self.assertIs(dialog.property('parentWindow'), self.window)
            function = self.engine.evaluate('(function(dialog) { dialog.open(); })')
            function.call([self.engine.newQObject(dialog)])
            self.app.processEvents()
            time.sleep(.02)
            self.assertTrue(dialog.property('visible'))
            self.assertIs(QGuiApplication.focusWindow(), before)
            function = self.engine.evaluate('(function(dialog) { dialog.close(); })')
            function.call([self.engine.newQObject(dialog)])
            self.app.processEvents()
            self.assertFalse(dialog.property('visible'))
            self.assertIs(QGuiApplication.focusWindow(), before)
        self.assertEqual(activation.count(), 0)
        self.assertNotIn('requestActivate', PAIRS['qml/components/QipSurface.qml'][1])
        self.assertNotIn('.raise(', PAIRS['qml/components/QipSurface.qml'][1])
        self.assertFalse(self.warnings, '\n'.join(self.warnings))

    def test_atomic_example_write_and_publication_failure_leave_no_partial_or_staging(self):
        from backend import package_transfer
        marker = self.root / 'user-owned.txt'
        marker.write_text('retain', encoding='utf-8')
        before = set(self.root.iterdir())
        destination = self.root / 'retry-example'
        original_open = Path.open
        writes = []

        def fail_second(path, mode='r', *args, **kwargs):
            if mode == 'xb' and path.suffix == '.wasm':
                writes.append(path.name)
                if len(writes) == 2:
                    raise OSError('INJECTED_SECOND_WRITE_FAILURE')
            return original_open(path, mode, *args, **kwargs)

        with patch.object(Path, 'open', new=fail_second):
            with self.assertRaisesRegex(OSError, 'INJECTED_SECOND_WRITE_FAILURE'):
                recipe.write_example(destination)
        self.assertEqual(writes, ['drop-cr.wasm', 'tab-space.wasm'])
        self.assertFalse(destination.exists())
        self.assertEqual(set(self.root.iterdir()), before)
        with patch.object(package_transfer, '_publish_new', side_effect=OSError('INJECTED_PUBLICATION_FAILURE')) as publish:
            with self.assertRaisesRegex(OSError, 'INJECTED_PUBLICATION_FAILURE'):
                recipe.write_example(destination)
            self.assertEqual(publish.call_count, 1)
        self.assertFalse(destination.exists())
        self.assertEqual(set(self.root.iterdir()), before)
        path = recipe.write_example(destination)
        self.assertEqual({p.name for p in path.parent.iterdir()}, {'drop-cr.wasm', 'tab-space.wasm', 'recipe.json'})
        self.assertEqual(marker.read_text(encoding='utf-8'), 'retain')
        self.assertFalse(any(self.root.glob('.gg-qip-example-*')))
        self.budget.check_budget()


if __name__ == '__main__':
    class ImmediateResult(unittest.TextTestResult):
        def addFailure(self, test, err):
            super().addFailure(test, err)
            self.stream.write(self._exc_info_to_string(err, test))
            self.stream.flush()

        def addError(self, test, err):
            super().addError(test, err)
            self.stream.write(self._exc_info_to_string(err, test))
            self.stream.flush()

    unittest.main(verbosity=2, testRunner=unittest.TextTestRunner(verbosity=2, resultclass=ImmediateResult))
