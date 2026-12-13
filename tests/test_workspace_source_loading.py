"""A failed source open preserves the old selected file and its exact buffer."""
import ast
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from backend.platform_files import NOFOLLOW, secure_open
from backend.test_artifact_budget import ArtifactBudget
from tests.test_command_palette import main_function

PROJECT = Path(__file__).resolve().parents[1]
MAIN_SOURCE = (PROJECT / 'main.py').read_text(encoding='utf-8')
WORKSPACE_SOURCE = (PROJECT / 'qml/components/WorkspaceSurface.qml').read_text(encoding='utf-8')


class WorkspaceSourceLoadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_BACKEND', 'software')
        os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        tree = ast.parse(MAIN_SOURCE)
        bridge = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'LiveAidQtBridge')
        method = next(n for n in bridge.body if isinstance(n, ast.FunctionDef) and n.name == '_read_workspace_source')
        constants = {t.id: ast.literal_eval(n.value) for n in bridge.body if isinstance(n, ast.Assign)
                     for t in n.targets if isinstance(t, ast.Name) and t.id in ('_MAX_BUFFER_BYTES', '_LANGUAGE_BY_SUFFIX')}
        self.namespace = dict(Path=Path, os=os, stat=stat, hashlib=hashlib, secure_open=secure_open,
                              NOFOLLOW=NOFOLLOW, PROJECT=self.budget.path, WORKSPACE_CONTEXTS={},
                              WORKSPACE_CONTEXT_MAX_BYTES=16384)
        source = textwrap.dedent(ast.get_source_segment(MAIN_SOURCE, method))
        declarations = ''.join('    ' + name + ' = ' + repr(value) + '\n' for name, value in constants.items())
        exec('class ReadPeer:\n' + declarations + textwrap.indent(source, '    '), self.namespace)
        self.reader = self.namespace['ReadPeer']()

    def tearDown(self):
        self.budget.check_budget()

    def install(self, name, body):
        target = self.budget.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        self.namespace['WORKSPACE_CONTEXTS'][name] = {'relative_path': name}
        return target

    def test_editor_reads_utf8_above_context_limit_and_exact_authoring_boundary(self):
        for size in (24897, 30472, 65536):
            with self.subTest(size=size):
                body = b'// ' + ('\u00e5\u00e4\u00f6'.encode() * (size // 6))
                body = body[:size - 1].decode('utf-8', errors='ignore').encode() + b'\n'
                body += b' ' * (size - len(body))
                self.install('large.qml', body)
                loaded = self.reader._read_workspace_source('large.qml')
                self.assertEqual(loaded['source'].encode('utf-8'), body)
                self.assertEqual(loaded['source_bytes'], size)
                self.assertEqual(loaded['source_sha256'], hashlib.sha256(body).hexdigest())
                self.assertEqual(loaded['disk_write_authority'], 'NONE')
        self.assertIn('WORKSPACE_CONTEXT_MAX_BYTES = 16384', MAIN_SOURCE)

    def test_real_allowlisted_sources_fit_existing_authoring_bound(self):
        from backend.grok_worker_contract import GROK_WORKSPACE_ALLOWLIST
        self.namespace.update(PROJECT=PROJECT, WORKSPACE_CONTEXTS=GROK_WORKSPACE_ALLOWLIST)
        for name in ('ws.file.context-composer', 'ws.file.chat-node', 'ws.file.grok-work-stream'):
            with self.subTest(name=name):
                loaded = self.reader._read_workspace_source(name)
                self.assertEqual(loaded['source'].encode(), (PROJECT / loaded['relative_path']).read_bytes())

    def test_oversize_invalid_utf8_empty_unknown_and_escape_are_rejected(self):
        fixtures = [('large.qml', b'x' * 65537), ('bad.qml', b'\xff'), ('empty.qml', b'')]
        for name, body in fixtures:
            self.install(name, body)
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                self.reader._read_workspace_source(name)
        with self.assertRaises(RuntimeError):
            self.reader._read_workspace_source('unknown')
        self.namespace['WORKSPACE_CONTEXTS']['escape'] = {'relative_path': '../escape.qml'}
        with self.assertRaises(RuntimeError):
            self.reader._read_workspace_source('escape')

    def make_window(self, mode='PASS'):
        from PySide6.QtCore import QObject, QUrl, Slot
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        outer = self
        class SourceBackend(QObject):
            def __init__(self):
                super().__init__()
                self.calls = []
            @Slot(str, result=str)
            def loadSource(self, name):
                self.calls.append(name)
                if mode == 'MALFORMED':
                    return '{'
                if mode == 'FAIL':
                    return json.dumps(dict(status='FAIL', message='Owned source unavailable'))
                try:
                    return json.dumps(outer.reader._read_workspace_source(name))
                except Exception as error:
                    return json.dumps(dict(status='FAIL', message=type(error).__name__ + ':' + str(error)))
        self.backend = SourceBackend()
        self.install('new.qml', b'// Owned new source\n' + b'q' * 20000)
        names = ('resetAuthoringBuffer', 'loadCurrentAuthoringBuffer', 'applyAuthoringSource', 'activate')
        functions = '\n'.join(main_function(WORKSPACE_SOURCE, name) for name in names
                              if '    function ' + name + '(' in WORKSPACE_SOURCE)
        # Declarations come from the real component, with explicit fixture values.
        referenced = set(re.findall(r'root\.([A-Za-z_]\w*)\s*=', functions))
        referenced.update(('currentIndex', 'currentObjectId', 'currentObjectTitle', 'currentObjectType',
                           'currentObjectProvenance', 'currentObjectSourcePath', 'hostKind',
                           'liveAidBackend', 'vaultFiles', 'vaultDocument', 'settingsOpen', 'editorLoaded',
                           'editorDirty', 'liveAidState', 'liveAidEvidenceSummary', 'liveWebPane', 'browseUrl', 'browseBarText'))
        declarations = '\n'.join('property var ' + name + ': null' for name in sorted(referenced))
        fixture = '''import QtQuick
Item {
 id: root
 SIGNALS
 DECLARATIONS
 property string bufferText: codeEditor.text
 property int analysisCalls: 0
 property int activations: 0
 property int resets: 0
 property var observedAtActivation: null
 QtObject { id: codeEditor; property string text: "Owned old buffer" }
 ListModel {
  id: workspaceObjects
  ListElement { objectId: "old.qml"; title: "Old"; objectType: "CODE_FILE"; provenanceClass: "REAL_LOCAL_FILE"; sourcePath: "old.qml" }
  ListElement { objectId: "new.qml"; title: "New"; objectType: "CODE_FILE"; provenanceClass: "REAL_LOCAL_FILE"; sourcePath: "new.qml" }
 }
 function clearExternalChange() { resets += 1 }
 function syncObjectActivities() {}
 function hostKindForType(value) { return "CODE" }
 function updateEditorCursor() {}
 function scheduleLiveAidAnalysis() { analysisCalls += 1 }
 FUNCTIONS
}
'''.replace('SIGNALS', 'signal activeObjectChanged(string objectId, string title)\n onActiveObjectChanged: { activations += 1; observedAtActivation = { objectId: objectId, sourceName: editorSourceName, loaded: editorLoaded, text: codeEditor.text } }').replace('DECLARATIONS', declarations).replace('FUNCTIONS', functions)
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))
        self.component = QQmlComponent(self.engine)
        self.component.setData(fixture.encode(), QUrl.fromLocalFile(str(PROJECT / 'qml/components/OwnedSourceLoading.qml')))
        self.assertTrue(self.component.isReady(), [e.toString() for e in self.component.errors()])
        self.window = self.component.create()
        self.assertIsNotNone(self.window, [e.toString() for e in self.component.errors()])
        self.addCleanup(self.destroy_window)
        for name, value in dict(currentIndex=0, currentObjectId='old.qml', currentObjectTitle='Old',
                                currentObjectType='CODE_FILE', currentObjectProvenance='REAL_LOCAL_FILE',
                                currentObjectSourcePath='old.qml', hostKind='CODE', liveAidBackend=self.backend,
                                vaultFiles={}, vaultDocument=None, settingsOpen=False, editorLoaded=True,
                                editorDirty=True, liveAidState='PASS', liveAidEvidenceSummary='Old evidence').items():
            self.assertTrue(self.window.setProperty(name, value), name)

    def destroy_window(self):
        self.window.deleteLater()
        self.app.processEvents()
        self.engine.deleteLater()
        self.app.processEvents()

    def js(self, source):
        from PySide6.QtQml import QQmlExpression, qmlContext
        call = QQmlExpression(qmlContext(self.window), self.window, source)
        value = call.evaluate()
        self.assertFalse(call.hasError(), call.error().toString())
        return value

    def assert_old_buffer(self):
        for name, expected in dict(currentIndex=0, currentObjectId='old.qml', currentObjectTitle='Old',
                                    currentObjectSourcePath='old.qml', bufferText='Owned old buffer',
                                    editorLoaded=True, editorDirty=True, liveAidState='PASS',
                                    activations=0, resets=0, analysisCalls=0).items():
            self.assertEqual(self.window.property(name), expected, name)
        self.assertIn('Could not open New', self.window.property('liveAidEvidenceSummary'))
        self.assertFalse(self.warnings, self.warnings)

    def test_failed_load_preserves_selection_buffer_and_existing_status(self):
        self.make_window('FAIL')
        self.js('activate(1)')
        self.app.processEvents()
        self.assert_old_buffer()
        self.assertEqual(self.backend.calls, ['new.qml'])

    def test_malformed_load_preserves_selection_and_unsaved_text(self):
        self.make_window('MALFORMED')
        self.js('activate(1)')
        self.assert_old_buffer()

    def test_loader_not_ready_keeps_previous_selection(self):
        self.make_window()
        self.window.setProperty('liveAidBackend', None)
        self.js('activate(1)')
        self.assert_old_buffer()
        self.assertEqual(self.backend.calls, [])

    def test_success_commits_matching_source_once_before_events_are_processed(self):
        self.make_window()
        self.window.setProperty('editorDirty', False)
        self.js('activate(1)')
        expected = self.reader._read_workspace_source('new.qml')
        for name, value in dict(currentIndex=1, currentObjectId='new.qml', currentObjectTitle='New',
                                currentObjectSourcePath='new.qml', editorSourceName='new.qml',
                                editorBaseSha256=expected['source_sha256'], bufferText=expected['source'],
                                editorLoaded=True, editorDirty=False, liveAidState='QUEUED',
                                activations=1, resets=1, analysisCalls=1).items():
            self.assertEqual(self.window.property(name), value, name)
        self.app.processEvents()
        self.assertEqual(self.backend.calls, ['new.qml'])
        self.js('if (observedAtActivation.objectId !== currentObjectId || observedAtActivation.sourceName !== editorSourceName || !observedAtActivation.loaded || observedAtActivation.text !== bufferText) throw new Error("Activation observed a mismatched buffer")')
        self.assertFalse(self.warnings, self.warnings)


if __name__ == '__main__':
    unittest.main()
