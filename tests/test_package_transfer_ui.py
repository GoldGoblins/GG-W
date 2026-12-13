"""Actual Qt transfer controller, Main bridge and host/core in owned folders."""
import ast
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from tests.test_command_palette import main_function

PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend').is_dir())


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


class TransferUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        from backend import desktop_settings
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        from tests import test_package_transfer_host as host_fixture
        # Add the existing production persistence slot to the bounded host factory.
        original_parse=ast.parse
        source=Path(os.environ.get('GG_TRANSFER_HOST_SOURCE', PROJECT/'backend/chat_surface_host.py')).read_text(encoding='utf-8')
        tree=original_parse(source)
        owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        saved=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='saveDesktopSettingsWithStatus')
        original_fix=ast.fix_missing_locations
        def add_slot(node):
            if isinstance(node,ast.Module):
                for item in node.body:
                    if isinstance(item,ast.ClassDef) and item.name=='HostProbe':item.body.append(saved)
            return original_fix(node)
        with patch.object(ast,'fix_missing_locations',add_slot):
            cls.Host,_=host_fixture.host_types()

    def setUp(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from backend import application_paths,desktop_settings,workbench_registry
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        temporary=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-transfer-ui-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(temporary)))
        self.project=self.budget.path/'project';self.project.mkdir()
        self.home=self.budget.path/'runtime';self.home.mkdir()
        self.package=self.project/'skills/owned';self.package.mkdir(parents=True)
        (self.package/'SKILL.md').write_text('---\nname: Owned UI\nversion: "1"\nresources: ["note.txt"]\n---\nOwned instruction\n',encoding='utf-8')
        (self.package/'note.txt').write_bytes(b'Owned attachment\r\n')
        self.resources.enter_context(patch.object(application_paths,'PROJECT_ROOT',self.project))
        self.resources.enter_context(patch.object(desktop_settings,'SETTINGS_PATH',self.budget.path/'settings.json'))
        self.resources.enter_context(patch.object(workbench_registry,'REGISTRY_PATH',self.budget.path/'registry.json'))
        self.parent=self.budget.path/'chosen';self.parent.mkdir()
        self.components=Path(os.environ.get('GG_TRANSFER_UI_COMPONENTS', self.budget.path/'components'))
        if 'GG_TRANSFER_UI_COMPONENTS' not in os.environ:
            self.components.mkdir()
            # Exercise real Qt dialogs without an interactive native Windows picker in tests.
            controller=(PROJECT/'qml/components/PackageTransferController.qml').read_text(encoding='utf-8')
            controller=controller.replace('        objectName: "packageTransferFolderPicker"',
                '        options: PackageDialogs.FolderDialog.DontUseNativeDialog\n        objectName: "packageTransferFolderPicker"',1)
            (self.components/'PackageTransferController.qml').write_text(controller,encoding='utf-8')
            (self.components/'SettingsExtensionsModule.qml').write_bytes((PROJECT/'qml/components/SettingsExtensionsModule.qml').read_bytes())
        self.engine=QQmlEngine();self.warnings=[]
        self.window=None;self.host=None
        self.addCleanup(self.close_qt)
        self.engine.warnings.connect(lambda rows:self.warnings.extend(r.toString() for r in rows))
        self.component=QQmlComponent(self.engine)
        main=Path(os.environ.get('GG_TRANSFER_UI_MAIN', PROJECT/'qml/Main.qml')).read_text(encoding='utf-8')
        functions=('packagePlain','packageRef','packageRefMatches','packageRows','currentPackage',
            'currentPackagePreflight','invalidateWorkbenchPackages','packagePendingReceipt','refreshWorkbenchPackages',
            'acceptWorkbenchPackages','requestPackagePreflight','requestPackageBaseline','acceptWorkbenchPackageResult',
            'packageCommandLabel','packageCommandOrigin','packageCommandRows','packageTransferRows','packageTransferNotice',
            'publishPackageImportPreview','attachImportedPackage','persistDesktopSettings','acceptDesktopSettingsReceipt','colorHex',
            'executeCommand')
        declarations=[]
        package_properties=('packagesJson','packageResultJson','packageBaselines','packageCatalogData','packagePreflightData',
            'packageSelection','packageOperation','packageRefreshPending','packageRefreshSelection','packageContextEpoch',
            'desktopSettingsReceiptJson','desktopSettingsStatus','desktopSettingsDetail')
        for name in package_properties:
            declaration=re.search(r'(?m)^    property [^\n]*\b'+name+r':[^\n]*$',main)
            self.assertIsNotNone(declaration,name);declarations.append(declaration.group())
        for key,prop in desktop_settings._ROOT_KEYS.items():
            value=desktop_settings.DEFAULTS[key]
            if key=='engineTarget':value='GPT_TUI'
            declarations.append('property var '+prop+':'+json.dumps(value))
        helpers='\n'.join(main_function(main,name) for name in functions)
        controller_start=main.index('    PackageTransferController {')
        controller_end=main.index('\n    DataVault {',controller_start)
        controller=main[controller_start:controller_end].replace('PackageTransferController {','Transfer.PackageTransferController {',1)
        fixture='''import QtQuick
import COMPONENTS as Transfer
import RUNTIME as RuntimeTheme
Window {
 id:root;width:1000;height:800;visible:true
 property var surfaceHost:null
 property bool desktopSettingsHydrating:false
 property string openedSettings:""
 property bool commandPaletteOpen:true
 property var workspace:workspaceStub
 Item {id:workspaceStub
  property bool editorDirty:false
  property var openedDocument:null
  function openVaultFile(branch,path,document){openedDocument=JSON.parse(JSON.stringify(document));return true}
 }
 PROPERTIES
 onDataVaultFoldersChanged:root.invalidateWorkbenchPackages()
 RuntimeTheme.CommandPalette {
  id:commandPalette
  objectName:"ownedActualCommandPalette"
  width:root.width;height:root.height
  commands:root.packageCommandRows()
  visible:true
 }
 function openSettingsPage(page){root.openedSettings=page}
 function commandPaletteRows(){return root.packageCommandRows()}
 function quickOpenRows(){return []}
 HELPERS
 CONTROLLER
 Connections {target:root.surfaceHost;ignoreUnknownSignals:true
  function onWorkbenchPackagesChanged(raw){root.acceptWorkbenchPackages(raw)}
  function onWorkbenchPackageResultChanged(raw){root.acceptWorkbenchPackageResult(raw)}
 }
}'''.replace('COMPONENTS',json.dumps(self.components.as_uri())).replace('RUNTIME',json.dumps((PROJECT/'qml/components').as_uri())).replace('PROPERTIES','\n'.join(declarations)).replace('HELPERS',helpers).replace('CONTROLLER',controller)
        self.component.setData(fixture.encode('utf-8'),QUrl())
        self.assertTrue(self.component.isReady(),[e.toString() for e in self.component.errors()])
        self.window=self.component.create();self.assertIsNotNone(self.window)
        from PySide6.QtCore import QObject
        self.controller=self.window.findChild(QObject,'packageTransferController')
        self.picker=self.window.findChild(QObject,'packageTransferFolderPicker')
        self.host=self.Host();self.host._qml_root=self.window;self.host._gpt_codex_home=self.home
        self.host._gpt_session_id='owned-ui-session';self.host._gpt_grid=None
        self.window.setProperty('surfaceHost',self.host);self.app.processEvents()

    def tearDown(self):
        reader=getattr(self.host,'_workbench_package_reader',None) if self.host else None
        if reader:
            reader.close()
            if reader._worker:reader._worker.join(timeout=3)
            self.assertFalse(reader._worker and reader._worker.is_alive())
        self.budget.check_budget()

    def close_qt(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        import shiboken6
        if self.window is not None and shiboken6.isValid(self.window):
            self.window.setVisible(False);self.window.deleteLater()
        if shiboken6.isValid(self.component):self.component.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        if shiboken6.isValid(self.engine):self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()

    def js(self,expression,owner=None):
        from PySide6.QtQml import QQmlExpression,qmlContext
        owner=owner or self.window
        call=QQmlExpression(qmlContext(owner),owner,expression);result=call.evaluate()
        self.assertFalse(call.hasError(),call.error().toString())
        if isinstance(result,tuple) and len(result)==2 and isinstance(result[1],bool):result=result[0]
        return result.toVariant() if hasattr(result,'toVariant') else result

    def invoke(self,name,*args,controller=False):
        return self.js(name+'('+','.join(json.dumps(a) for a in args)+')',self.controller if controller else self.window)

    def wait(self,predicate):
        end=time.monotonic()+5
        while not predicate() and time.monotonic()<end:
            self.app.processEvents();threading.Event().wait(.003)
        self.assertTrue(predicate(),'Owned UI transfer did not settle')

    def ready_package(self):
        self.assertTrue(self.invoke('refreshWorkbenchPackages'))
        self.wait(lambda:self.js('packageRows().length')==1)
        row=self.js('packageRows()[0]');reference={key:row[key] for key in ('id','source_revision')}
        self.assertTrue(self.invoke('requestPackagePreflight',json.dumps(reference)))
        self.wait(lambda:self.js('currentPackagePreflight()!==null'))
        return reference

    def transfer(self,kind,folder):
        self.assertTrue(self.invoke('runAction','transfer.'+kind,controller=True))
        self.assertTrue(self.invoke('acceptFolder',Path(folder).as_uri(),controller=True))
        self.wait(lambda:not self.js('!!operation.kind',self.controller))
        return self.js('notice',self.controller)

    def export(self):
        self.ready_package();self.transfer('export',self.parent)
        folders=list(self.parent.iterdir());self.assertEqual(len(folders),1)
        return folders[0]

    def test_no_startup_package_io_and_controller_has_no_visual_panel(self):
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))
        self.assertFalse(self.controller.property('visible'))
        self.assertEqual(self.controller.property('width'),0)
        self.assertFalse(self.js('!!review.review_revision',self.controller))
        self.assertEqual(len(self.invoke('commandRows',controller=True)),4)

    def reviewed_source_row(self):
        exported=self.export();self.transfer('review',exported)
        return next(row for row in self.js('packageCommandRows()')
                    if row.get('packagePreviewPath')=='SKILL.md')

    def test_actual_palette_source_action_opens_verified_readonly_worker_document(self):
        row=self.reviewed_source_row()
        self.assertTrue(self.invoke('executeCommand',row['id']))
        self.wait(lambda:self.js('workspace.openedDocument') is not None)
        document=self.js('workspace.openedDocument')
        self.assertFalse(document['editable'])
        self.assertEqual(document['text'],(self.package/'SKILL.md').read_bytes().decode('utf-8-sig'))
        self.assertEqual(document['packageReference']['provenance'],'UNTRUSTED_PACKAGE_SOURCE')
        self.assertEqual(document['revision'],row['packagePreviewSha256'])
        self.assertFalse(self.js('commandPaletteOpen'))

    def test_dirty_buffer_blocks_preview_before_request_and_before_late_open(self):
        from backend import package_transfer
        row=self.reviewed_source_row();self.js('workspace.editorDirty=true')
        self.assertFalse(self.invoke('executeCommand',row['id']))
        self.assertFalse(self.js('!!operation.kind',self.controller))
        self.assertIsNone(self.js('workspace.openedDocument'))
        self.js('workspace.editorDirty=false')
        entered,release=threading.Event(),threading.Event();original=package_transfer.preview_package_import
        def blocked(*args):
            entered.set();release.wait(4);return original(*args)
        try:
            with patch.object(package_transfer,'preview_package_import',blocked):
                self.assertTrue(self.invoke('executeCommand',row['id']));self.wait(entered.is_set)
                self.js('workspace.editorDirty=true');release.set()
                self.wait(lambda:not self.js('!!operation.kind',self.controller))
            self.assertIsNone(self.js('workspace.openedDocument'))
            self.assertIn('Spara',self.js('notice',self.controller))
        finally:release.set()

    def test_changed_context_drops_preview_and_forged_readonly_result_cannot_open(self):
        from backend import package_transfer
        row=self.reviewed_source_row();original=package_transfer.preview_package_import
        def altered(*args):
            result=original(*args);result['document']['editable']=True;return result
        with patch.object(package_transfer,'preview_package_import',altered):
            self.assertTrue(self.invoke('executeCommand',row['id']))
            self.wait(lambda:not self.js('!!operation.kind',self.controller))
        self.assertIsNone(self.js('workspace.openedDocument'))
        self.assertIn('saknar',self.js('notice',self.controller))
        entered,release=threading.Event(),threading.Event()
        def blocked(*args):
            entered.set();release.wait(4);return original(*args)
        try:
            with patch.object(package_transfer,'preview_package_import',blocked):
                self.assertTrue(self.invoke('executeCommand',row['id']));self.wait(entered.is_set)
                self.js('packageContextEpoch+=1');release.set()
                self.wait(lambda:self.host._workbench_package_pending is None)
            self.assertIsNone(self.js('workspace.openedDocument'))
        finally:release.set()

    def test_full_main_shell_compiles_and_existing_floating_panels_coexist(self):
        from PySide6.QtCore import QObject,QUrl
        from PySide6.QtQml import QQmlComponent
        source=Path(os.environ.get('GG_TRANSFER_UI_MAIN', PROJECT/'qml/Main.qml')).read_text(encoding='utf-8')
        source=source.replace('import QtQuick\n','import QtQuick\nimport '
            +json.dumps(self.components.as_uri())+' as TransferCandidate\n',1)
        source=source.replace('    PackageTransferController {','    TransferCandidate.PackageTransferController {',1)
        component=QQmlComponent(self.engine)
        component.setData(source.encode('utf-8'),QUrl.fromLocalFile(str(PROJECT/'qml/Main.qml')))
        self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
        window=component.create();self.assertIsNotNone(window,[e.toString() for e in component.errors()])
        try:
            controller=window.findChild(QObject,'packageTransferController')
            self.assertIsNotNone(controller);self.assertFalse(controller.property('visible'))
            self.assertTrue(self.js('surfaceHost===null',window))
            self.js('openSettingsPage("EXTENSIONS");walletOpen=true;openCommandPalette()',window)
            self.app.processEvents()
            for name in ('settingsPopup','walletPopup','commandPalette'):
                panel=window.findChild(QObject,name)
                self.assertIsNotNone(panel,name)
                self.assertTrue(panel.property('visible'),name)
                self.assertFalse(panel.property('modal'),name)
                self.assertFalse(panel.property('dim'),name)
        finally:
            window.setProperty('visible',False);window.deleteLater();component.deleteLater();self.app.processEvents()

    def test_import_review_retains_component_metadata_in_actual_settings_row(self):
        skill = self.package/'SKILL.md'
        skill.write_text(skill.read_text(encoding='utf-8').replace('---\n',
            '---\npublisher: Community\nmaintainer: Team\nmaintenance: Upstream active\nversion_requirements: ["Python >=3.11"]\nrequirements: ["Local SDK"]\n',1),encoding='utf-8')
        exported=self.export();self.transfer('review',exported)
        preview=json.loads(self.window.property('packagesJson'))[0]
        self.assertEqual(preview['publisher'],'Community')
        self.assertEqual(preview['maintainer'],'Team')
        self.assertEqual(preview['version_requirements'],['Python >=3.11'])
        self.assertEqual(preview['requirements'],['Local SDK'])

    def test_actual_export_review_import_mount_save_and_catalog_roundtrip(self):
        from backend.desktop_settings import load_settings
        exported=self.export()
        self.transfer('review',exported)
        self.assertTrue(self.js('validReview()',self.controller))
        preview=json.loads(self.window.property('packagesJson'))[0]
        self.assertTrue(preview['_importReviewData']['files'])
        self.assertTrue(self.invoke('runAction','transfer.details',controller=True))
        self.assertEqual(self.window.property('openedSettings'),'EXTENSIONS')
        self.transfer('import',self.parent)
        self.wait(lambda:self.js('packageRows().length')==2)
        mounts=self.js('dataVaultFolders');self.assertEqual(len(mounts),1)
        self.assertTrue((Path(mounts[0])/'content/note.txt').is_file())
        self.assertEqual(load_settings(self.budget.path/'settings.json')['dataVaultFolders'],mounts)
        self.assertIn('genväg sparad',self.js('notice',self.controller))
        self.assertIn('genväg sparad',self.js('commandPalette.statusMessage'))
        self.assertFalse(self.js('validReview()',self.controller))

    def test_preflight_request_keeps_inspect_selected_when_snapshot_row_appears(self):
        self.assertTrue(self.invoke('refreshWorkbenchPackages'))
        self.wait(lambda:self.js('packageRows().length')==1)
        row=self.js('packageRows()[0]');reference={key:row[key] for key in ('id','source_revision')}
        self.js('commandPalette.query="förkontrollera owned ui"')
        command='package.inspect.'+row['id']
        self.assertTrue(self.js('commandPalette.selectCommandId('+json.dumps(command)+')'))
        self.assertEqual(self.js('commandPalette.selectedCommandId()'),command)
        self.assertTrue(self.invoke('requestPackagePreflight',json.dumps(reference)))
        self.assertEqual(self.js('commandPalette.selectedCommandId()'),command)
        self.wait(lambda:self.js('currentPackagePreflight()!==null'))
        self.assertEqual(self.js('commandPalette.selectedCommandId()'),command)
        self.assertEqual(self.js('commandPalette.query'),'förkontrollera owned ui')
        self.assertTrue(self.js('commandPalette.filteredCommands().some(function(row){return row.id==="package.snapshot"})'))

    def test_missing_primary_instruction_disables_import_after_real_review(self):
        with (self.package/'SKILL.md').open('ab') as stream:
            stream.write(b'password="OWNED_DUMMY_VALUE"\n')
        exported=self.export();self.transfer('review',exported)
        self.assertTrue(self.js('validReview()',self.controller))
        rows=self.invoke('commandRows',controller=True)
        selected=next(row for row in rows if row['id']=='package.transfer.import')
        self.assertFalse(selected['available'])
        self.assertFalse(self.invoke('runAction','transfer.import',controller=True))
        self.assertEqual(len(list(self.parent.iterdir())),1)

    def test_failed_mount_save_does_not_claim_rollback_of_imported_files(self):
        from backend import desktop_settings
        exported=self.export();self.transfer('review',exported)
        with patch.object(desktop_settings,'save_settings',side_effect=OSError('owned save failure')):
            self.transfer('import',self.parent)
            self.wait(lambda:self.js('packageRows().length')==2)
        mount=self.js('dataVaultFolders')[0]
        self.assertTrue((Path(mount)/'content/SKILL.md').is_file())
        self.assertIn('inte bekräftad',self.js('notice',self.controller))

    def test_catalog_refresh_invalidates_review_and_allows_explicit_reinspection(self):
        exported=self.export();self.transfer('review',exported)
        self.assertTrue(self.js('validReview()',self.controller))
        self.assertTrue(self.invoke('refreshWorkbenchPackages'))
        self.wait(lambda:not self.js('packageRefreshPending'))
        self.assertFalse(self.js('validReview()',self.controller))
        self.assertFalse(any(row['available'] for row in self.invoke('commandRows',controller=True)
                             if row['id']=='package.transfer.import'))
        self.assertFalse(self.invoke('runAction','transfer.details',controller=True))
        self.transfer('review',exported)
        rows=json.loads(self.window.property('packagesJson'))
        self.assertEqual(rows[0]['id'],'import-review')
        self.assertTrue(self.invoke('runAction','transfer.details',controller=True))
        self.assertTrue(any(row['available'] for row in self.invoke('commandRows',controller=True)
                            if row['id']=='package.transfer.import'))

    def test_context_change_discards_review_and_picker_before_import(self):
        exported=self.export();self.transfer('review',exported)
        self.assertTrue(self.invoke('runAction','transfer.import',controller=True))
        self.js('packageContextEpoch+=1')
        self.assertFalse(self.invoke('acceptFolder',self.parent.as_uri(),controller=True))
        self.assertFalse(self.js('validReview()',self.controller))
        self.assertEqual(len(list(self.parent.iterdir())),1)

    def test_changed_payload_after_review_is_not_imported(self):
        exported=self.export();self.transfer('review',exported)
        (exported/'content/note.txt').write_bytes(b'changed after review')
        self.transfer('import',self.parent)
        self.assertEqual(len(list(self.parent.iterdir())),1)
        self.assertEqual(self.js('dataVaultFolders'),[])
        self.assertIn('slutfördes inte',self.js('notice',self.controller))

    def test_stale_generation_malformed_and_false_readiness_do_not_become_review(self):
        self.js('operation=({kind:"import-review",epoch:contextEpoch,generation:9,bundle_root:"owned"})',self.controller)
        for value in ('null','[]','{}','broken',json.dumps({'result_kind':'import-review','request_generation':8,'runtime_verified':True})):
            self.assertFalse(self.invoke('acceptResult',value,controller=True))
        self.assertFalse(self.js('validReview()',self.controller))
        self.assertEqual(self.js('operation.generation',self.controller),9)

    def test_review_is_not_an_executable_native_package_row(self):
        exported=self.export();self.transfer('review',exported)
        row=self.invoke('reviewRow',controller=True)
        self.assertEqual(row['id'],'import-review')
        self.assertFalse(self.invoke('packageRef',row))
        self.assertTrue(row['_importReviewData']['files'])

    def test_actual_existing_settings_preview_lists_files_without_activation_or_rich_text(self):
        from PySide6.QtCore import QObject,QUrl
        from PySide6.QtQml import QQmlComponent
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        exported=self.export();self.transfer('review',exported)
        row=self.invoke('reviewRow',controller=True)
        row['name']='<b>Owned preview</b>'
        path=self.components/'SettingsExtensionsModule.qml'
        component=QQmlComponent(self.engine)
        component.setData(path.read_bytes(),QUrl.fromLocalFile(str(PROJECT/'qml/components/SettingsExtensionsModule.qml')))
        self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
        module=component.create();self.assertIsNotNone(module)
        try:
            module.setParentItem(self.js('contentItem'))
            module.setProperty('width',850);module.setProperty('height',650)
            module.setProperty('packagesJson',json.dumps([row]));QTest.qWait(35);self.app.processEvents()
            items=[];pending=[module];seen=set()
            while pending:
                current=pending.pop()
                if id(current) in seen:continue
                seen.add(id(current));items.append(current)
                if isinstance(current,QQuickItem):pending.extend(current.childItems())
                pending.extend(current.children())
            def named(name):return next((item for item in items if item.objectName()==name),None)
            button=named('settingsPackagePreflightButton')
            self.assertIsNotNone(button)
            self.assertEqual(button.property('text'),'GRANSKAD')
            self.assertFalse(button.property('enabled'));self.assertFalse(button.property('checkable'))
            title=named('settingsExtensionTitle')
            self.assertIn('<b>Owned preview</b>',title.property('text'))
            self.assertTrue(self.js('textFormat===Text.PlainText',title))
            tooltip=named('settingsPackageTooltip')
            self.assertIn('note.txt',tooltip.property('text'))
            self.assertIn('SKILL.md',tooltip.property('text'))
            self.assertIn('INSTRUCTION',tooltip.property('text'))
            self.assertFalse(re.search(r'\b[a-f0-9]{64}\b',tooltip.property('text')))
        finally:
            module.deleteLater();component.deleteLater();self.app.processEvents()


    def test_auto_mount_rejects_protected_parent_before_transfer_files_or_shortcut(self):
        from backend import data_vault, desktop_settings, package_transfer
        exported = self.export()
        self.transfer('review', exported)
        settings = self.budget.path / 'settings.json'
        before_settings = settings.read_bytes() if settings.exists() else None
        for name in ('.runtime', 'sessions'):
            parent = self.budget.path / name / 'Owned parent'
            parent.mkdir(parents=True)
            with self.subTest(parent=name):
                with patch.object(package_transfer, 'import_package', side_effect=AssertionError('TRANSFER_BEFORE_ADMISSION')):
                    notice = self.transfer('import', parent)
                self.assertIn('Datavalvet', notice)
                self.assertEqual(list(parent.iterdir()), [])
                self.assertEqual(self.js('dataVaultFolders'), [])
                self.assertEqual(settings.read_bytes() if settings.exists() else None, before_settings)
                self.assertTrue(self.js('validReview()', self.controller))
                with self.assertRaises(ValueError):
                    data_vault.select_folder(str(parent))
        self.assertEqual(desktop_settings.load_settings(settings)['dataVaultFolders'], [])
        self.assertFalse(list(self.budget.path.rglob('.gg-package-*')))
        self.budget.check_budget()

    def test_auto_mount_allowed_import_opens_preserved_raw_original_in_actual_vault(self):
        import hashlib
        from backend import data_vault, desktop_settings
        raw = b'\xef\xbb\xbfOwned Swedish \xc3\x96\xc3\xa4 text\r\nsecond original line\r\n'
        (self.package / 'note.txt').write_bytes(raw)
        exported = self.export()
        self.transfer('review', exported)
        self.transfer('import', self.parent)
        self.wait(lambda: len(self.js('dataVaultFolders')) == 1)
        mounts = self.js('dataVaultFolders')
        target = Path(mounts[0])
        self.assertEqual(data_vault.select_folder(str(target)), str(target.resolve()))
        entries = data_vault.roots(mounts)
        branch = next(key for key, (_, path, _) in entries.items()
                      if key.startswith('folder-') and path == target)
        rows = data_vault.list_folder(entries, branch, 'content')['rows']
        self.assertIn('note.txt', [row['label'] for row in rows])
        opened = data_vault.read_file(entries, branch, 'content/note.txt')
        self.assertEqual(opened['text'], raw.decode('utf-8-sig').replace('\r\n', '\n'))
        self.assertEqual(opened['revision'], hashlib.sha256(raw).hexdigest())
        self.assertTrue(opened['editable'])
        self.assertEqual((target / 'content/note.txt').read_bytes(), raw)
        self.assertEqual((target / 'content/SKILL.md').read_bytes(), (self.package / 'SKILL.md').read_bytes())
        self.assertEqual(desktop_settings.load_settings(self.budget.path / 'settings.json')['dataVaultFolders'], mounts)
        self.assertIn('genväg sparad', self.js('notice', self.controller))
        self.budget.check_budget()

    def test_auto_mount_worker_rejects_private_leaf_and_protected_root_before_publication(self):
        from backend import data_vault, package_transfer, gpt_memory_commands
        exported = self.export()
        self.transfer('review', exported)
        review = self.js('review', self.controller)
        replies = []
        self.host.workbenchPackageResultChanged.connect(lambda raw: replies.append(json.loads(raw)))
        private_root = self.budget.path / 'Private runtime'
        external_memory = self.budget.path / 'External shared memory'
        # A private root can be the new leaf itself, with an otherwise allowed
        # visible parent; its absence must not turn it into a public mount.
        with patch.object(data_vault, 'STATE_ROOT', private_root), \
             patch.object(gpt_memory_commands, 'GROK_WORKSPACE_MEMORY', external_memory):
            for target in (self.parent / '.hidden', private_root, external_memory):
                with self.subTest(target=target.name):
                    before = len(replies)
                    with patch.object(package_transfer, 'import_package', side_effect=AssertionError('TRANSFER_BEFORE_ADMISSION')):
                        pending = json.loads(self.host.importWorkbenchPackage(str(exported), str(target), review['review_revision']))
                        self.assertEqual(pending['state'], 'PENDING')
                        self.wait(lambda: len(replies) > before)
                    self.assertEqual(replies[-1]['error'], 'PACKAGE_TRANSFER_DATAVAULT_DESTINATION_INVALID')
                    self.assertFalse(target.exists())
                    self.assertEqual(self.js('dataVaultFolders'), [])
        self.assertFalse(list(self.budget.path.rglob('.gg-package-*')))

    def test_generic_transfer_keeps_hidden_non_mounted_destination_support(self):
        from backend import data_vault, package_transfer
        exported = self.export()
        review = package_transfer.inspect_package_import(exported)
        parent = self.budget.path / '.runtime' / 'Generic owned'
        parent.mkdir(parents=True)
        target = parent / 'Imported'
        imported = package_transfer.import_package(exported, target, review['review_revision'])
        self.assertEqual(imported['status'], 'IMPORTED')
        self.assertEqual((target / 'content/note.txt').read_bytes(), (self.package / 'note.txt').read_bytes())
        self.assertFalse(imported['runtime_verified'])
        self.assertEqual(self.js('dataVaultFolders'), [])
        with self.assertRaises(ValueError):
            data_vault.select_folder(str(target))
        entries = data_vault.roots([str(target)])
        branch = next(key for key in entries if key.startswith('folder-'))
        with self.assertRaises(ValueError):
            data_vault.read_file(entries, branch, 'content/note.txt')
        self.assertFalse(list(parent.glob('.gg-package-*')))


if __name__=='__main__':unittest.main()
