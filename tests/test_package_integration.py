"""Actual package worker/backend with Main functions and the Settings chain.

Normal canonical unittest uses the published host/Main fixture factories.
The isolated runner supplies composed source paths and candidate factories.
"""
from contextlib import ExitStack
import hashlib,importlib.util,json,os,socket,subprocess,sys,tempfile,threading,time
from pathlib import Path
import unittest
from unittest.mock import patch

PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend').is_dir())
if str(PROJECT) not in sys.path:sys.path.insert(0,str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget
METRICS={}


def fixture_module(name,packet,filename):
    published=PROJECT/'tests'/filename
    path=(PROJECT/'.runtime/upgrade-candidates'/packet/filename
          if os.environ.get('GG_PACKAGE_INTEGRATION_STAGED')=='1' else published)
    if not path.is_file():raise AssertionError('Package fixture has not been published: '+filename)
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


class PackageIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main_fixture=fixture_module('owned_integrated_main_fixture','package-main010','test_package_main.py')
        cls.host_fixture=fixture_module('owned_integrated_host_fixture','package-host010-v1','test_package_host.py')
        cls.main_fixture.PackageMainTests.setUpClass()
        cls.addClassCleanup(cls.main_fixture.PackageMainTests.doClassCleanups)
        cls.Host,_=cls.host_fixture.host_types()

    def setUp(self):
        from PySide6.QtQml import QQmlComponent
        from backend import application_paths,workbench_registry,research_workbench
        self.registry=workbench_registry
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-package-real-integration-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.project=self.budget.path/'project';self.project.mkdir()
        self.home=self.budget.path/'runtime';self.home.mkdir()
        self.state=self.budget.path/'persisted-registry.json'
        self.resources.enter_context(patch.object(application_paths,'PROJECT_ROOT',self.project))
        self.resources.enter_context(patch.object(self.registry,'REGISTRY_PATH',self.state))
        # These are forbidden effects, not substitutes for package operations.
        self.resources.enter_context(patch.object(research_workbench,'observe',side_effect=AssertionError('JOURNAL_WRITE')))
        self.resources.enter_context(patch.object(research_workbench,'_db',side_effect=AssertionError('RESEARCH_DB')))
        self.resources.enter_context(patch.object(socket,'socket',side_effect=AssertionError('NETWORK_START')))
        self.resources.enter_context(patch.object(subprocess,'Popen',side_effect=AssertionError('PROVIDER_OR_PROCESS_START')))
        original_set_data=QQmlComponent.setData
        def actual_signal_target(component,data,url):
            body=bytes(data)
            if b'Connections {target:packageHost' in body:
                # Fixture-only mock target is replaced with production Main's
                # actual root.surfaceHost signal target, without fake receipts.
                body=body.replace(b'Connections {target:packageHost',b'Connections {target:root.surfaceHost')
                if b'onSurfaceHostChanged:' not in body:
                    body=body.replace(b'Component.onCompleted:root.surfaceHost=packageHost',
                        b'onSurfaceHostChanged:root.invalidateWorkbenchPackages()\n    Component.onCompleted:root.surfaceHost=packageHost')
            return original_set_data(component,body,url)
        self.resources.enter_context(patch.object(QQmlComponent,'setData',actual_signal_target))
        self.main=self.main_fixture.PackageMainTests('test_no_package_io_at_startup_command_open_or_quickopen')
        self.main.setUp();self.addCleanup(self.main.doCleanups)
        self.window=self.main.h.window;self.app=self.main.h.app
        package=self.project/'skills/owned';package.mkdir(parents=True)
        self.instructions=package/'SKILL.md';self.note=package/'note.txt'
        self.instructions.write_text('---\nname: "Owned integration"\nversion: "1.0"\nattachments: ["note.txt"]\n---\nOwned instruction.\n',encoding='utf-8')
        self.note.write_bytes(b'first owned content')
        self.hosts=[];self.attach_host()
        self.popup=None

    def tearDown(self):
        from shiboken6 import isValid
        if self.popup and isValid(self.popup):
            self.popup.setVisible(False);self.popup.deleteLater();self.app.processEvents()
        for host in self.hosts:
            for name in ('_workbench_package_reader','_tool_adapter_catalog_reader'):
                reader=getattr(host,name,None)
                if reader:
                    reader.close()
                    if reader._worker:reader._worker.join(timeout=3)
                    self.assertFalse(reader._worker and reader._worker.is_alive())
        self.budget.check_budget()

    def attach_host(self):
        host=self.Host();host._qml_root=self.window;host._gpt_codex_home=self.home
        host._gpt_session_id='owned-integration-session';host._gpt_grid=None
        self.hosts.append(host);self.host=host
        self.window.setProperty('surfaceHost',host)
        self.app.processEvents()

    def js(self,source):return self.main.js(source)
    def read(self,source):return self.main.read(source)
    def invoke(self,name,*values):return self.main.invoke(name,*values)
    def wait(self,predicate,timeout=5):
        deadline=time.monotonic()+timeout
        while not predicate() and time.monotonic()<deadline:
            self.app.processEvents();threading.Event().wait(.003)
        self.assertTrue(predicate(),'Actual package integration did not complete')
    def refresh(self):
        self.js('packagesRefreshRequested()')
        self.wait(lambda:len(self.read('packageRows()'))==1)
        return self.read('packageRows()')[0]
    def inspect(self,row):
        reference={key:row[key] for key in ('id','source_revision')}
        self.invoke('packagePreflightRequested',json.dumps(reference))
        self.wait(lambda:self.read('currentPackagePreflight()') is not None)
        return self.read('currentPackagePreflight()')

    def test_actual_worker_main_baseline_reload_compare_stale_and_scope(self):
        from backend import workbench_registry
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))
        self.assertFalse(self.state.exists())
        original=self.registry.package_catalog
        with patch.object(self.registry,'package_catalog',wraps=original) as calls:
            self.js('openCommandPalette()');self.app.processEvents()
            self.assertEqual(calls.call_count,0,'Opening COMMANDS started package discovery')
            row=self.refresh()
        self.assertFalse(self.state.exists(),'Read-only refresh wrote registry state')
        receipt=self.inspect(row)
        self.assertEqual(receipt['authority'],'NONE');self.assertFalse(receipt['executed'])
        self.assertEqual(receipt['integration'],'UNKNOWN');self.assertFalse(self.state.exists())
        note=next(ref for ref in receipt['content_refs'] if ref['path']=='note.txt')
        self.assertEqual(note['source_sha256'],hashlib.sha256(self.note.read_bytes()).hexdigest())
        before_json=self.read('JSON.parse(packageResultJson)')
        self.js('executeCommand("package.snapshot")')
        self.assertEqual(self.read('packageBaselines'),[])
        self.wait(lambda:self.state.is_file() and len(self.read('packageBaselines'))==1)
        saved=self.read('packageBaselines')[0];before=self.state.read_bytes()
        self.assertEqual(self.read('JSON.parse(packageResultJson)'),before_json)
        # Recreate the host and a fresh registry module, then read the durable
        # file. No cached list or fake snapshot acknowledgement is used.
        self.host._workbench_package_reader.close();self.host._workbench_package_reader._worker.join(timeout=3)
        spec=importlib.util.spec_from_file_location('backend.workbench_registry',Path(self.registry.__file__))
        fresh=importlib.util.module_from_spec(spec);spec.loader.exec_module(fresh);fresh.REGISTRY_PATH=self.state
        import backend
        self.resources.enter_context(patch.object(backend,'workbench_registry',fresh))
        self.resources.enter_context(patch.dict(sys.modules,{'backend.workbench_registry':fresh}))
        self.registry=fresh;self.attach_host()
        self.assertEqual(self.read('packageRows()'),[])
        self.assertEqual(self.state.read_bytes(),before)
        row=self.refresh();self.assertEqual(self.read('packageBaselines')[0]['id'],saved['id'])
        self.inspect(row)
        self.note.write_bytes(b'changed incoming owned content')
        self.invoke('executeCommand','package.compare.'+saved['id'])
        self.wait(lambda:self.read('packageOperation')=={})
        self.assertIn('ändrade',self.js('commandPalette.statusMessage'))
        self.assertEqual(self.state.read_bytes(),before,'Compare altered the saved baseline')
        direct=fresh.package_baseline_compare(saved['id'],{key:row[key] for key in ('id','source_revision')},
            self.host_fixture.host_types()[1]['_workbench_package_context'](self.host._workbenchPackageSnapshot())[0])
        self.assertEqual(direct['status'],'CHANGED')
        self.assertTrue(any(item['path']=='note.txt' for item in direct['file_differences']))
        self.instructions.write_bytes(self.instructions.read_bytes()+b'changed declaration\n')
        self.invoke('packagePreflightRequested',json.dumps({key:row[key] for key in ('id','source_revision')}))
        self.wait(lambda:self.read('JSON.parse(packageResultJson)').get('uiState')=='STALE')
        self.assertEqual(self.state.read_bytes(),before)
        entered=threading.Event();release=threading.Event();finished=threading.Event();native=fresh.package_catalog
        def blocked(context):
            entered.set();release.wait(3)
            try:return native(context)
            finally:finished.set()
        try:
            with patch.object(fresh,'package_catalog',side_effect=blocked):
                self.js('refreshWorkbenchPackages()');self.wait(entered.is_set)
                self.js('engineTarget="GROK_TUI"');release.set();self.wait(finished.is_set)
                for _ in range(10):self.app.processEvents();threading.Event().wait(.003)
                self.assertEqual(self.read('packageRows()'),[])
        finally:release.set()
        self.js('engineTarget="GPT_TUI"');self.refresh()
        self.js('commandPalette.query="inställningar";commandPalette.selectCommandId("settings.PROFILES")')
        selected=self.js('commandPalette.selectedCommandId()');self.refresh()
        self.assertEqual(self.js('commandPalette.query'),'inställningar')
        self.assertEqual(self.js('commandPalette.selectedCommandId()'),selected)
        self.js('executeCommand("settings.PROFILES")');self.assertTrue(self.js('settingsOpen'))
        METRICS.update(actual_snapshot_records=1,reloaded_baselines=1,incoming_status=direct['status'],
                       byte_changed_file='note.txt',stale_manifest_rejected=True,late_motor_result_dropped=True)

    def test_actual_settings_popup_surface_module_to_host_preflight(self):
        from PySide6.QtCore import QPoint,QPointF,QUrl,Qt
        from PySide6.QtQml import QQmlComponent
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QSignalSpy,QTest
        components=Path(os.environ.get('GG_PACKAGE_INTEGRATION_COMPONENTS',PROJECT/'qml/components'))
        component=QQmlComponent(self.main.h.engine,QUrl.fromLocalFile(str(components/'SettingsPopup.qml')))
        self.popup_component=component
        self.assertTrue(component.isReady(),[item.toString() for item in component.errors()])
        self.popup=component.createWithInitialProperties({'parent':self.window.contentItem(),
            'page':'EXTENSIONS','width':960,'height':700,'visible':False})
        self.assertIsNotNone(self.popup)
        self.main.h.engine.rootContext().setContextProperty('integrationPopup',self.popup)
        self.js('integrationPopup.packagesJson=Qt.binding(function(){return root.packagesJson});'
                'integrationPopup.packageResultJson=Qt.binding(function(){return root.packageResultJson});commandPaletteOpen=false')
        self.popup.packagesRefreshRequested.connect(lambda:self.js('packagesRefreshRequested()'))
        self.popup.packagePreflightRequested.connect(lambda raw:self.invoke('packagePreflightRequested',raw))
        toggles=QSignalSpy(self.popup.extensionEnabledChangedByUser)
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))
        self.popup.setVisible(True);QTest.qWait(40)
        module=self.popup.findChild(QQuickItem,'settingsExtensionsModule');self.assertIsNotNone(module)
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None),'Opening Settings performed package IO')
        def items(parent):
            result=[];pending=[parent]
            while pending:
                item=pending.pop();result.append(item);pending.extend(item.childItems())
            return result
        def click(item):
            point=item.mapToScene(QPointF(item.width()/2,item.height()/2))
            QTest.mouseClick(self.window,Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,QPoint(round(point.x()),round(point.y())))
        refresh=module.findChild(QQuickItem,'settingsPackagesRefreshButton');self.assertIsNotNone(refresh)
        click(refresh);self.wait(lambda:len(self.read('packageRows()'))==1)
        self.wait(lambda:any(item.objectName()=='settingsPackagePreflightButton' for item in items(module)))
        button=next(item for item in items(module) if item.objectName()=='settingsPackagePreflightButton')
        click(button);self.wait(lambda:self.read('currentPackagePreflight()') is not None)
        result=self.read('currentPackagePreflight()')
        self.assertTrue(any(item['path']=='note.txt' for item in result['content_refs']))
        self.assertEqual(toggles.count(),0);self.assertFalse(self.state.exists())
        METRICS['actual_settings_chain_preflight']=True


if __name__=='__main__':unittest.main()
