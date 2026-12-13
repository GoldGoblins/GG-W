"""Actual host worker plus actual transfer core; no provider construction."""
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from backend import package_transfer as transfer


def host_types():
    from PySide6.QtCore import QObject, Qt, Signal, Slot
    from backend import gpt_memory_commands
    project = next(p for p in Path(__file__).resolve().parents if (p / 'backend').is_dir())
    tree = ast.parse(Path(os.environ.get('GG_TRANSFER_HOST_SOURCE', project / 'backend/chat_surface_host.py')).read_text(encoding='utf-8'))
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ChatSurfaceHost')
    names = {'_workbenchPackageSnapshot', '_queueWorkbenchPackage', '_workbenchPackageReference',
             '_workbenchPackageLocation', 'loadWorkbenchPackages', 'preflightWorkbenchPackage',
             'snapshotWorkbenchPackage', 'compareWorkbenchPackage', 'exportWorkbenchPackage',
             'inspectWorkbenchPackageImport', 'importWorkbenchPackage', 'previewWorkbenchPackageImport', '_workbenchPackagePrepared',
             '_workbenchPackageCliResult'}
    methods = [n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in methods} == names
    signals = ast.parse('workbenchPackagesChanged=Signal(str)\nworkbenchPackageResultChanged=Signal(str)\n'
                        'chatTerminalOutput=Signal(str,str)').body
    probe = ast.ClassDef(name='HostProbe', bases=[ast.Name(id='QObject', ctx=ast.Load())],
                        keywords=[], body=signals + methods, decorator_list=[])
    top = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == '_ToolAdapterCatalogReader'
           or isinstance(n, ast.FunctionDef) and n.name in {'_workbench_package_context', '_prepare_workbench_package_job'}]
    scope = dict(QObject=QObject, Qt=Qt, Signal=Signal, Slot=Slot, json=json, os=os, Path=Path,
                 threading=threading, re=__import__('re'), gpt_memory_commands=gpt_memory_commands)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[*top, probe], type_ignores=[])),
                 '<actual transfer host methods>', 'exec'), scope)
    return scope['HostProbe'], scope


class HostTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        from backend import desktop_settings
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.Host, cls.scope = host_types()

    def setUp(self):
        from PySide6.QtCore import QObject
        from backend import application_paths, workbench_registry
        self.registry = workbench_registry
        self.resources = ExitStack(); self.addCleanup(self.resources.close)
        temporary = self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-transfer-host-case-'))
        self.budget = self.resources.enter_context(ArtifactBudget(Path(temporary)))
        self.project = self.budget.path / 'project'; self.project.mkdir()
        self.home = self.budget.path / 'runtime'; self.home.mkdir()
        self.package = self.project / 'skills/owned'; self.package.mkdir(parents=True)
        (self.package / 'SKILL.md').write_text('---\nname: Owned transfer\nversion: "1"\n---\nOwned instruction.\n', encoding='utf-8')
        self.resources.enter_context(patch.object(application_paths, 'PROJECT_ROOT', self.project))
        self.resources.enter_context(patch.object(workbench_registry, 'REGISTRY_PATH', self.budget.path / 'registry.json'))
        self.root = QObject(); self.root.setProperty('engineTarget', 'GPT_TUI')
        self.root.setProperty('dataVaultFolders', [])
        self.hosts = []; self.publications = []; self.results = []
        self.host = self.new_host(self.root)
        self.destination = self.budget.path / 'exported folder'
        self.imported = self.budget.path / 'imported folder'

    def new_host(self, root):
        host = self.Host(); host._qml_root = root
        host._gpt_codex_home = self.home; host._gpt_session_id = 'owned-transfer-session'; host._gpt_grid = None
        host.workbenchPackagesChanged.connect(lambda raw: self.publications.append(json.loads(raw)))
        host.workbenchPackageResultChanged.connect(lambda raw: self.results.append(json.loads(raw)))
        self.hosts.append(host)
        return host

    def tearDown(self):
        for host in self.hosts:
            reader = getattr(host, '_workbench_package_reader', None)
            if reader:
                reader.close()
                if reader._worker: reader._worker.join(timeout=3)
                self.assertFalse(reader._worker and reader._worker.is_alive())
        self.budget.check_budget()

    def wait(self, predicate):
        end = time.monotonic() + 5
        while not predicate() and time.monotonic() < end:
            self.app.processEvents(); threading.Event().wait(.003)
        self.assertTrue(predicate(), 'Owned host request did not reach a terminal reply')

    def ref(self):
        context, _ = self.scope['_workbench_package_context'](self.host._workbenchPackageSnapshot())
        row = self.registry.package_catalog(context)['packages'][0]
        return {key: row[key] for key in ('id', 'source_revision')}

    def operation(self, call, kind):
        before = len(self.results); pending = json.loads(call())
        self.assertEqual(pending.get('state'), 'PENDING', pending)
        self.wait(lambda: len(self.results) > before)
        result = self.results[-1]; self.assertEqual(result['result_kind'], kind)
        return result

    def export(self):
        return self.operation(lambda: self.host.exportWorkbenchPackage(json.dumps(self.ref()), self.destination.as_uri()), 'export')

    def test_actual_preview_worker_returns_exact_readonly_source_and_bound_generation(self):
        self.export()
        review = self.operation(lambda: self.host.inspectWorkbenchPackageImport(str(self.destination)), 'import-review')
        file = next(item for item in review['files'] if item['path'] == 'SKILL.md')
        result = self.operation(lambda: self.host.previewWorkbenchPackageImport(str(self.destination),
            review['review_revision'],file['path'],file['sha256']), 'preview')
        self.assertEqual(result['document']['text'], (self.package/'SKILL.md').read_bytes().decode('utf-8-sig'))
        self.assertFalse(result['document']['editable'])
        self.assertEqual(result['document']['packageReference']['review_revision'],review['review_revision'])
        self.assertEqual(result['action_authority'],'NONE')
        self.assertGreater(result['request_generation'],0)
        self.assertFalse(self.imported.exists())

    def test_preview_worker_keeps_gui_free_and_drops_result_after_motor_change(self):
        from PySide6.QtCore import QTimer
        self.export()
        review = self.operation(lambda: self.host.inspectWorkbenchPackageImport(str(self.destination)), 'import-review')
        file=review['files'][0];entered,release=threading.Event(),threading.Event()
        original=transfer.preview_package_import;before=len(self.results)
        def blocked(*args):
            entered.set();release.wait(4);return original(*args)
        ticks=[];timer=QTimer();timer.setInterval(1);timer.timeout.connect(lambda:ticks.append(True));timer.start()
        try:
            with patch.object(transfer,'preview_package_import',blocked):
                pending=json.loads(self.host.previewWorkbenchPackageImport(str(self.destination),review['review_revision'],file['path'],file['sha256']))
                self.assertEqual(pending['preview_path'],file['path'])
                self.wait(entered.is_set);self.wait(lambda:len(ticks)>=4)
                self.assertEqual(json.loads(self.host.loadWorkbenchPackages())['error'],'PACKAGE_OPERATION_BUSY')
                self.assertEqual(json.loads(self.host.preflightWorkbenchPackage(json.dumps(self.ref())))['error'],'PACKAGE_OPERATION_BUSY')
                self.assertFalse(self.host._workbench_package_mutation_pending)
                self.root.setProperty('engineTarget','GROK_TUI');release.set()
                self.wait(lambda:self.host._workbench_package_pending is None)
            self.assertEqual(len(self.results),before)
            self.assertFalse(self.host._workbench_package_preview_pending)
        finally:
            release.set();timer.stop()

    def test_invalid_preview_binding_has_no_worker_or_io(self):
        with patch.object(transfer,'preview_package_import',side_effect=AssertionError('IO')):
            for revision,path,digest in [('bad','SKILL.md','a'*64),('a'*64,'../SKILL.md','b'*64),('a'*64,'SKILL.md','bad')]:
                result=json.loads(self.host.previewWorkbenchPackageImport(str(self.destination),revision,path,digest))
                self.assertEqual(result['error'],'PACKAGE_PREVIEW_REFERENCE_INVALID')
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))

    def test_actual_export_review_import_and_mounted_catalog_roundtrip(self):
        result = self.export(); self.assertEqual(result['status'], 'EXPORTED')
        review = self.operation(lambda: self.host.inspectWorkbenchPackageImport(self.destination.as_uri()), 'import-review')
        imported = self.operation(lambda: self.host.importWorkbenchPackage(self.destination.as_uri(),
                                   self.imported.as_uri(), review['review_revision']), 'import')
        self.assertEqual(imported['status'], 'IMPORTED')
        self.root.setProperty('dataVaultFolders', [str(self.imported)])
        before = len(self.publications)
        self.host.loadWorkbenchPackages(); self.wait(lambda: len(self.publications) > before)
        rows = self.publications[-1]['packages']
        imported_row = next(row for row in rows if row['root'] == str(self.imported / 'content'))
        self.assertEqual(imported_row['stages']['loading']['status'], 'UNKNOWN')
        self.assertFalse(imported['runtime_verified'])
        self.assertNotIn('payload', imported)

    def test_saved_datavalv_mount_is_discovered_after_fresh_host_for_all_chat_motors(self):
        from PySide6.QtCore import QObject
        from backend.desktop_settings import save_settings, load_settings
        self.export()
        path = self.budget.path / 'settings.json'
        save_settings({'dataVaultFolders': [str(self.destination)]}, path)
        for engine in ('GPT_TUI', 'GROK_TUI', 'FLOW_TUI'):
            with self.subTest(engine=engine):
                root = QObject(); root.setProperty('engineTarget', engine)
                root.setProperty('dataVaultFolders', load_settings(path)['dataVaultFolders'])
                host = self.new_host(root)
                context, _ = self.scope['_workbench_package_context'](host._workbenchPackageSnapshot())
                rows = self.registry.package_catalog(context)['packages']
                self.assertTrue(any(row['root'] == str(self.destination / 'content') for row in rows))
                self.assertTrue(all(row['stages']['loading']['status'] == 'UNKNOWN' for row in rows))

    def test_gui_location_and_snapshot_do_not_stat_or_enumerate(self):
        with patch.object(os, 'stat', side_effect=AssertionError('GUI_STAT')), \
             patch.object(os, 'lstat', side_effect=AssertionError('GUI_LSTAT')), \
             patch.object(os, 'scandir', side_effect=AssertionError('GUI_ENUMERATION')):
            snapshot = self.host._workbenchPackageSnapshot()
            path = self.host._workbenchPackageLocation(self.destination.as_uri())
        self.assertEqual(path, str(self.destination))
        self.assertEqual(snapshot['package_folders'], [])
        self.assertIsNone(getattr(self.host, '_workbench_package_reader', None))

    def test_invalid_paths_and_ref_injection_are_rejected_before_worker(self):
        reference = json.dumps(self.ref())
        for path in ('relative/folder', '//server/share', 'C:/one/../other', 'https://example.org/path', 'bad\0path'):
            with self.subTest(path=path):
                result = json.loads(self.host.exportWorkbenchPackage(reference, path))
                self.assertIn('error', result)
        reference = {**self.ref(), 'root': str(self.package)}
        self.assertIn('error', json.loads(self.host.exportWorkbenchPackage(json.dumps(reference), str(self.destination))))
        self.assertIsNone(getattr(self.host, '_workbench_package_reader', None))

    def test_mutation_is_not_silently_coalesced_and_qt_event_loop_remains_available(self):
        from PySide6.QtCore import QTimer
        entered, release = threading.Event(), threading.Event()
        original = transfer.export_package
        def blocked(*args, **kwargs):
            entered.set(); release.wait(4)
            return original(*args, **kwargs)
        timer = QTimer(); timer.setInterval(1); ticks = []
        timer.timeout.connect(lambda: ticks.append(True)); timer.start()
        try:
            with patch.object(transfer, 'export_package', blocked):
                pending = json.loads(self.host.exportWorkbenchPackage(json.dumps(self.ref()), str(self.destination)))
                self.assertEqual(pending['state'], 'PENDING'); self.wait(entered.is_set)
                self.assertEqual(json.loads(self.host.loadWorkbenchPackages())['error'], 'PACKAGE_OPERATION_BUSY')
                self.assertEqual(json.loads(self.host.snapshotWorkbenchPackage(json.dumps(self.ref())))['error'], 'PACKAGE_OPERATION_BUSY')
                self.wait(lambda: len(ticks) >= 4)
                release.set(); self.wait(lambda: bool(self.results))
            self.assertEqual(len(self.results), 1); self.assertTrue(self.destination.is_dir())
            self.assertIsNone(self.host._workbench_package_pending)
            self.assertFalse(self.host._workbench_package_mutation_pending)
            self.assertEqual(json.loads(self.host.loadWorkbenchPackages())['state'], 'PENDING')
            self.wait(lambda: bool(self.publications))
        finally:
            release.set(); timer.stop()

    def test_mount_scope_change_fences_old_reply_without_replaying_effect(self):
        entered, release = threading.Event(), threading.Event()
        original = transfer.export_package
        def blocked(*args, **kwargs):
            entered.set(); release.wait(4)
            return original(*args, **kwargs)
        try:
            with patch.object(transfer, 'export_package', blocked):
                self.host.exportWorkbenchPackage(json.dumps(self.ref()), str(self.destination))
                self.wait(entered.is_set)
                self.root.setProperty('dataVaultFolders', [str(self.project)])
                release.set()
                self.wait(lambda: self.host._workbench_package_pending is None)
            self.assertTrue(self.destination.is_dir())
            self.assertEqual(self.results, [])
            self.assertFalse(self.host._workbench_package_mutation_pending)
            self.host.loadWorkbenchPackages(); self.wait(lambda: bool(self.publications))
        finally:
            release.set()

    def test_ordinary_mount_is_not_reported_as_broken_package_and_limits_are_explicit(self):
        ordinary = self.budget.path / 'ordinary'; ordinary.mkdir()
        self.root.setProperty('dataVaultFolders', [str(ordinary)] * 17)
        context, omissions = self.scope['_workbench_package_context'](self.host._workbenchPackageSnapshot())
        self.assertTrue(any(item['code'] == 'PACKAGE_MOUNT_LIMIT' for item in omissions))
        self.assertFalse(any(item['code'] == 'PACKAGE_MOUNT_UNAVAILABLE' for item in omissions))
        self.assertLessEqual(len(context['sources']), 48)

    def test_changed_import_review_returns_actual_error_and_no_destination(self):
        self.export()
        review = self.operation(lambda: self.host.inspectWorkbenchPackageImport(str(self.destination)), 'import-review')
        with (self.destination / 'content/SKILL.md').open('ab') as stream:
            stream.write(b'changed')
        result = self.operation(lambda: self.host.importWorkbenchPackage(str(self.destination),
                                str(self.imported), review['review_revision']), 'import')
        self.assertEqual(result['error'], 'PACKAGE_TRANSFER_CONTENT_CHANGED')
        self.assertFalse(self.imported.exists())
        self.assertFalse(self.host._workbench_package_mutation_pending)


if __name__ == '__main__':
    unittest.main()
