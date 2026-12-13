"""Real Qt host-reader contract with bounded actual package enumeration."""
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend/chat_surface_host.py').is_file())
if str(PROJECT) not in sys.path:sys.path.insert(0,str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget
SOURCE=Path(os.environ.get('GG_PACKAGE_HOST_SOURCE',PROJECT/'backend/chat_surface_host.py'))
METRICS={}


def host_types():
    from PySide6.QtCore import QObject,Slot,Signal,Qt
    from backend import gpt_memory_commands
    tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
    owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
    names={'_workbenchPackageSnapshot','_queueWorkbenchPackage','_workbenchPackageReference',
           'loadWorkbenchPackages','preflightWorkbenchPackage','snapshotWorkbenchPackage',
           'compareWorkbenchPackage','_workbenchPackagePrepared','_workbenchPackageCliResult','_run_gpt_shared_command',
           'toolAdapterCatalog','_toolAdapterCatalogPrepared','shutdown'}
    methods=[n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in methods}==names
    signals=ast.parse('workbenchPackagesChanged=Signal(str)\nworkbenchPackageResultChanged=Signal(str)\n'
                     'toolAdapterCatalogChanged=Signal(str)\nchatTerminalOutput=Signal(str,str)').body
    cls=ast.ClassDef(name='HostProbe',bases=[ast.Name(id='QObject',ctx=ast.Load())],keywords=[],body=signals+methods,decorator_list=[])
    top=[n for n in tree.body if (isinstance(n,ast.ClassDef) and n.name=='_ToolAdapterCatalogReader')
         or (isinstance(n,ast.FunctionDef) and n.name in {'_workbench_package_context','_prepare_workbench_package_job'})]
    shared=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_GPT_SHARED_COMMANDS' for t in n.targets))
    scope=dict(QObject=QObject,Slot=Slot,Signal=Signal,Qt=Qt,json=json,os=os,Path=Path,
               threading=threading,gpt_memory_commands=gpt_memory_commands,re=__import__('re'))
    exec(compile(ast.fix_missing_locations(ast.Module(body=[shared,*top,cls],type_ignores=[])),
                 '<actual bounded package host methods>','exec'),scope)
    return scope['HostProbe'],scope


class PackageHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        os.environ.setdefault('QSG_RHI_BACKEND','software')
        os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        cls.Host,cls.scope=host_types()

    def setUp(self):
        from PySide6.QtCore import QObject
        from backend import workbench_registry,application_paths
        self.registry=workbench_registry
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-package-host-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.project=self.budget.path/'project';self.project.mkdir()
        self.home=self.budget.path/'runtime';self.home.mkdir()
        self.resources.enter_context(patch.object(application_paths,'PROJECT_ROOT',self.project))
        self.resources.enter_context(patch.object(workbench_registry,'package_baselines',return_value={'baselines':[],'omissions':[]},create=True))
        self.host=self.Host();self.root=QObject();self.root.setProperty('engineTarget','GPT_TUI')
        self.host._qml_root=self.root;self.host._gpt_codex_home=self.home;self.host._gpt_session_id='owned-session'
        self.host._gpt_grid=None
        self.publications=[];self.results=[];self.output=[]
        self.host.workbenchPackagesChanged.connect(lambda raw:self.publications.append(json.loads(raw)))
        self.host.workbenchPackageResultChanged.connect(lambda raw:self.results.append(json.loads(raw)))
        self.host.chatTerminalOutput.connect(lambda terminal,raw:self.output.append((terminal,raw)))
        self.write(self.project/'skills/own/SKILL.md','---\nname: Own\nversion: "1.0"\n---\nOwned.\n')

    def tearDown(self):
        reader=getattr(self.host,'_workbench_package_reader',None)
        if reader:
            reader.close()
            if reader._worker:reader._worker.join(timeout=3)
            self.assertFalse(reader._worker and reader._worker.is_alive())
        reader=getattr(self.host,'_tool_adapter_catalog_reader',None)
        if reader:
            reader.close()
            if reader._worker:reader._worker.join(timeout=3)
        self.app.processEvents();self.budget.check_budget()

    def write(self,path,text):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(text.encode('utf-8'))

    def wait(self,predicate,seconds=3):
        deadline=time.monotonic()+seconds
        while not predicate() and time.monotonic()<deadline:
            self.app.processEvents();threading.Event().wait(.002)
        self.assertTrue(predicate(),'Bounded Qt wait expired')

    def snapshot(self):return self.host._workbenchPackageSnapshot()

    def reference(self):
        context,_=self.scope['_workbench_package_context'](self.snapshot())
        row=self.registry.package_catalog(context)['packages'][0]
        return {'id':row['id'],'source_revision':row['source_revision']}

    def test_no_startup_scan_and_gui_snapshot_has_no_filesystem_io(self):
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))
        with patch.object(os,'stat',side_effect=AssertionError('GUI_STAT')),\
             patch.object(os,'lstat',side_effect=AssertionError('GUI_LSTAT')),\
             patch.object(os,'scandir',side_effect=AssertionError('GUI_ENUMERATION')):
            snapshot=self.snapshot()
        self.assertEqual(snapshot['engine'],'GPTUI')
        self.assertEqual(snapshot['runtime_home'],str(self.home))
        tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
        owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        init=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
        self.assertFalse(any(isinstance(n,ast.Attribute) and n.attr in {'loadWorkbenchPackages','_queueWorkbenchPackage'} for n in ast.walk(init)))

    def test_actual_enumeration_covers_only_known_skill_system_and_cache_levels(self):
        self.write(self.home/'skills/local/SKILL.md','---\nname: Local\nversion: "1"\n---\n')
        self.write(self.home/'skills/.system/builtin/SKILL.md','---\nname: Builtin\nversion: "1"\n---\n')
        self.write(self.home/'plugins/cache/provider/native/2/.codex-plugin/plugin.json',json.dumps({'name':'Native','version':'2'}))
        self.write(self.home/'private/unvisited/SKILL.md','DO_NOT_SCAN')
        self.write(self.home/'auth.json','OWNED_PRIVATE_SENTINEL')
        paths=[];original=os.scandir
        with patch.object(os,'scandir',side_effect=lambda p:(paths.append(str(p)),original(p))[1]):
            receipt=json.loads(self.host.loadWorkbenchPackages())
            self.assertEqual(receipt['state'],'PENDING');self.wait(lambda:bool(self.publications))
        result=self.publications[-1]
        self.assertEqual({r['name'] for r in result['packages']},{'Own','Local','Builtin','Native'})
        self.assertNotIn(str(self.home),paths)
        self.assertFalse(any('private' in p or 'auth.json' in p for p in paths))
        for row in result['packages']:
            for phase in ('installation','loading','integration'):
                self.assertEqual(row['stages'][phase]['status'],'UNKNOWN')
        self.assertEqual(result['baselines'],[])
        METRICS['known_runtime_packages']=len(result['packages'])

    def test_flow_ui_is_gptui_chat_and_grok_home_remains_unverified(self):
        self.root.setProperty('engineTarget','FLOW_TUI')
        snapshot=self.snapshot();self.assertEqual(snapshot['engine'],'GPTUI');self.assertEqual(snapshot['provider'],'codex')
        context,omissions=self.scope['_workbench_package_context'](snapshot)
        self.assertEqual(context['engine'],'GPTUI')
        self.assertIsNone(self.registry.package_catalog(context)['policy'])
        self.root.setProperty('engineTarget','GROK_TUI')
        context,omissions=self.scope['_workbench_package_context'](self.snapshot())
        self.assertEqual(context['sources'],[])
        self.assertIn('PACKAGE_RUNTIME_ROOT_NOT_BOUND',{v['code'] for v in omissions})

    def test_invalid_runtime_root_is_rejected_before_metadata(self):
        snapshot=self.snapshot();snapshot['runtime_home']='//server/share'
        original_stat=os.stat;original_lstat=os.lstat
        def guarded(call,path,*args,**kwargs):
            if str(path).startswith(('\\\\','//')):raise AssertionError('NETWORK_METADATA')
            return call(path,*args,**kwargs)
        with patch.object(os,'stat',side_effect=lambda p,*a,**k:guarded(original_stat,p,*a,**k)),\
             patch.object(os,'lstat',side_effect=lambda p,*a,**k:guarded(original_lstat,p,*a,**k)):
            context,omissions=self.scope['_workbench_package_context'](snapshot)
        self.assertEqual(context['sources'],[])
        self.assertIn('PACKAGE_RUNTIME_ROOT_UNAVAILABLE',{v['code'] for v in omissions})

    def test_real_qt_timer_and_text_input_remain_live_while_catalog_worker_blocks(self):
        from PySide6.QtCore import QTimer,QUrl,QObject,Qt
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest
        entered=threading.Event();release=threading.Event();original=self.registry.package_catalog
        def blocked(context):entered.set();release.wait(3);return original(context)
        engine=QQmlEngine();component=QQmlComponent(engine)
        component.setData(b'import QtQuick\nTextInput {width:200;height:40;focus:true}',QUrl())
        editor=component.create();self.assertIsNotNone(editor)
        window=QQuickWindow();editor.setParentItem(window.contentItem());window.resize(300,80);window.show()
        editor.forceActiveFocus();self.app.processEvents()
        ticks=[];timer=QTimer();timer.setInterval(1);timer.timeout.connect(lambda:ticks.append(True))
        try:
            with patch.object(self.registry,'package_catalog',side_effect=blocked):
                self.host.loadWorkbenchPackages();self.wait(entered.is_set)
                timer.start();QTest.keyClick(window,Qt.Key.Key_A)
                self.wait(lambda:len(ticks)>=3)
                self.assertEqual(editor.property('text'),'a');self.assertFalse(self.publications)
                release.set();self.wait(lambda:bool(self.publications))
        finally:
            release.set();timer.stop();window.close();editor.setParentItem(None);editor.deleteLater();window.deleteLater()
        METRICS['timer_ticks_while_blocked']=len(ticks)

    def test_one_worker_one_latest_pending_and_same_ref_generation_fence(self):
        entered=threading.Event();release=threading.Event();original=self.registry.package_catalog;calls=[]
        def blocked(context):calls.append(True);entered.set();release.wait(3);return original(context)
        try:
            with patch.object(self.registry,'package_catalog',side_effect=blocked):
                self.host.loadWorkbenchPackages();self.wait(entered.is_set)
                reader=self.host._workbench_package_reader;worker=reader._worker
                last=None
                for _ in range(12):last=json.loads(self.host.loadWorkbenchPackages())
                self.assertIs(reader._worker,worker);self.assertEqual(reader._pending,last['generation'])
                release.set();self.wait(lambda:bool(self.publications))
                self.assertEqual(len(self.publications),1);self.assertEqual(len(calls),2)
        finally:release.set()

    def test_late_results_are_discarded_after_motor_home_or_session_changes(self):
        original=self.registry.package_catalog
        for field in ('motor','home','session'):
            entered=threading.Event();release=threading.Event();self.publications.clear()
            def blocked(context):entered.set();release.wait(3);return original(context)
            try:
                with patch.object(self.registry,'package_catalog',side_effect=blocked):
                    self.host.loadWorkbenchPackages();self.wait(entered.is_set)
                    if field=='motor':self.root.setProperty('engineTarget','GROK_TUI')
                    if field=='home':self.host._gpt_codex_home=self.home/'other'
                    if field=='session':self.host._gpt_session_id='other-owned-session'
                    release.set();self.wait(lambda:self.host._workbench_package_reader._pending is None)
                    for _ in range(15):self.app.processEvents();threading.Event().wait(.003)
                    self.assertEqual(self.publications,[],field)
            finally:
                release.set();self.root.setProperty('engineTarget','GPT_TUI');self.host._gpt_codex_home=self.home;self.host._gpt_session_id='owned-session'

    def test_ref_schema_blocks_caller_roots_before_worker_and_errors_keep_ref(self):
        ref=self.reference()
        for value in ({**ref,'root':str(self.project)}, {'id':ref['id']}, {'id':ref['id'],'source_revision':'short'}):
            result=json.loads(self.host.preflightWorkbenchPackage(json.dumps(value)))
            self.assertEqual(result['error'],'PACKAGE_REFERENCE_INVALID')
        self.assertIsNone(getattr(self.host,'_workbench_package_reader',None))
        import backend.research_workbench as wb
        with patch.object(wb,'package_preflight',side_effect=ValueError('PACKAGE_SOURCE_CHANGED'),create=True):
            self.host.preflightWorkbenchPackage(json.dumps(ref));self.wait(lambda:bool(self.results))
        self.assertEqual(self.results[-1]['reference'],ref)
        self.assertEqual(self.results[-1]['error'],'PACKAGE_SOURCE_CHANGED')

    def test_only_explicit_snapshot_dispatch_may_write_and_compare_is_readonly(self):
        import backend.research_workbench as wb
        ref=self.reference();target=self.budget.path/'owned-baseline.json';writes=[]
        def snapshot(reference,context):
            target.write_text('owned',encoding='utf-8');writes.append(reference)
            return {'baseline_id':'0'*64,'status':'SNAPSHOT','reference':reference}
        def compare(identity,reference,context):
            self.assertEqual(target.read_text(encoding='utf-8'),'owned')
            return {'status':'UNCHANGED','reference':reference}
        with patch.object(wb,'package_preflight',return_value={'status':'STATIC_REVIEW','integration':'UNKNOWN'},create=True),\
             patch.object(self.registry,'package_baseline_snapshot',side_effect=snapshot,create=True),\
             patch.object(self.registry,'package_baseline_compare',side_effect=compare,create=True):
            self.host.preflightWorkbenchPackage(json.dumps(ref));self.wait(lambda:len(self.results)==1)
            self.assertFalse(target.exists());self.assertEqual(self.results[-1]['result_kind'],'preflight')
            self.host.snapshotWorkbenchPackage(json.dumps(ref));self.wait(lambda:len(self.results)==2)
            self.assertEqual(len(writes),1)
            before=target.stat().st_mtime_ns
            self.host.compareWorkbenchPackage('0'*64,json.dumps(ref));self.wait(lambda:len(self.results)==3)
            self.assertEqual(target.stat().st_mtime_ns,before);self.assertEqual(len(writes),1)
            self.assertEqual(self.results[-1]['result_kind'],'compare')

    def test_cli_uses_same_context_and_does_not_block_gui(self):
        module=self.scope['gpt_memory_commands'];entered=threading.Event();release=threading.Event();contexts=[]
        original=module.run
        def blocked(command,*,package_context=None):
            contexts.append(package_context);entered.set();release.wait(3)
            return original(command,package_context=package_context)
        try:
            with patch.object(module,'run',side_effect=blocked):
                self.assertTrue(self.host._run_gpt_shared_command('/skills'))
                self.wait(entered.is_set);self.assertEqual(self.output,[])
                release.set();self.wait(lambda:bool(self.output))
            self.assertEqual(contexts[0]['engine'],'GPTUI')
            self.assertIn('Own',self.output[-1][1]);self.assertIn('loaded=UNKNOWN',self.output[-1][1])
        finally:release.set()

    def test_worker_error_is_bounded_and_does_not_expose_exception_payload(self):
        with patch.object(self.registry,'package_catalog',side_effect=OSError('OWNED_PRIVATE_PAYLOAD')):
            self.host.loadWorkbenchPackages();self.wait(lambda:bool(self.publications))
        self.assertEqual(self.publications[-1]['error'],'PACKAGE_OPERATION_UNAVAILABLE')
        self.assertNotIn('OWNED_PRIVATE_PAYLOAD',json.dumps(self.publications))

    def test_shutdown_prefix_closes_package_reader_and_drops_active_results(self):
        entered=threading.Event();release=threading.Event();original=self.registry.package_catalog
        def blocked(context):entered.set();release.wait(3);return original(context)
        class StopAfterPackageClose(Exception):pass
        class Capture:
            def close(self):raise StopAfterPackageClose()
        self.host._gpt_capture_reader=Capture()
        try:
            with patch.object(self.registry,'package_catalog',side_effect=blocked):
                self.host.loadWorkbenchPackages();self.wait(entered.is_set)
                with self.assertRaises(StopAfterPackageClose):self.host.shutdown()
                release.set();self.host._workbench_package_reader._worker.join(timeout=3);self.app.processEvents()
                self.assertEqual(self.publications,[])
                self.assertEqual(json.loads(self.host.loadWorkbenchPackages())['error'],'PACKAGE_HOST_CLOSED')
        finally:release.set()

    def test_default_commands_reader_request_shape_is_preserved(self):
        reader=self.scope['_ToolAdapterCatalogReader']()
        entered=threading.Event();release=threading.Event();publications=[]
        reader.prepared.connect(lambda generation,raw:publications.append(json.loads(raw)))
        def blocked():entered.set();release.wait(3);return {'operations':[]}
        try:
            with patch.object(self.registry,'tool_adapter_catalog',side_effect=blocked):
                reader.request();self.wait(entered.is_set)
                latest=reader.request();self.assertEqual(reader._pending,latest)
                release.set();self.wait(lambda:bool(publications))
                self.assertEqual(publications[-1]['generation'],latest)
                self.assertEqual(publications[-1]['catalog'],{'operations':[]})
        finally:release.set();reader.close();reader._worker.join(timeout=3)

    def test_missing_known_roots_and_source_budget_have_explicit_omissions(self):
        context,omissions=self.scope['_workbench_package_context'](self.snapshot())
        self.assertIn('PACKAGE_ROOT_NOT_PRESENT',{r['code'] for r in omissions})
        for index in range(49):
            self.write(self.home/('skills/skill'+str(index)+'/SKILL.md'),'---\nname: Owned\n---\n')
        context,omissions=self.scope['_workbench_package_context'](self.snapshot())
        self.assertEqual(len(context['sources']),48)
        self.assertIn('PACKAGE_SOURCE_BUDGET',{r['code'] for r in omissions})

    def test_native_skill_junction_is_omitted_without_general_alias_trust(self):
        import stat
        native=self.home/'skills/own';native.mkdir(parents=True)
        metadata=os.stat(native);linked=os.stat_result((stat.S_IFLNK|0o777,*tuple(metadata)[1:]))
        original=os.stat
        def stating(path,*args,**kwargs):
            if Path(path)==native and kwargs.get('follow_symlinks') is False:return linked
            return original(path,*args,**kwargs)
        with patch.object(os,'stat',side_effect=stating):
            context,omissions=self.scope['_workbench_package_context'](self.snapshot())
        self.assertEqual(context['sources'],[])
        self.assertIn('PACKAGE_NATIVE_ALIAS_OR_ROOT_OMITTED',{r['code'] for r in omissions})
        self.assertEqual(self.registry.package_catalog(context)['packages'][0]['name'],'Own')

    def test_same_reference_older_preflight_cannot_replace_latest_generation(self):
        import backend.research_workbench as wb
        entered=threading.Event();release=threading.Event();calls=[];ref=self.reference()
        def blocked(reference,context):
            calls.append(True);number=len(calls);entered.set();release.wait(3)
            return {'reference':reference,'marker':number,'integration':'UNKNOWN'}
        try:
            with patch.object(wb,'package_preflight',side_effect=blocked,create=True):
                self.host.preflightWorkbenchPackage(json.dumps(ref));self.wait(entered.is_set)
                for _ in range(10):self.host.preflightWorkbenchPackage(json.dumps(ref))
                release.set();self.wait(lambda:bool(self.results))
                self.assertEqual(len(self.results),1);self.assertEqual(self.results[0]['marker'],2)
                self.assertEqual(self.results[0]['reference'],ref);self.assertEqual(len(calls),2)
        finally:release.set()

    def test_cli_failure_is_visible_and_worker_rejects_nonlisting_commands(self):
        self.host._workbench_package_closed=True
        self.assertTrue(self.host._run_gpt_shared_command('/skills'))
        self.assertIn('inventory unavailable',self.output[-1][1])
        module=self.scope['gpt_memory_commands']
        with patch.object(module,'run',side_effect=AssertionError('NONLIST_COMMAND')):
            result=self.scope['_prepare_workbench_package_job']({'snapshot':self.snapshot(),
                'operation':'cli','command':'/flush','reference':None})
        self.assertEqual(result['data']['error'],'PACKAGE_OPERATION_INVALID')

    def test_listing_worker_cannot_start_network_processes_or_write(self):
        import socket,subprocess
        from backend import platform_files
        original=platform_files.secure_open;reads=[]
        def secured(path,flags,*args,**kwargs):
            reads.append(str(path))
            self.assertEqual(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND),0)
            return original(path,flags,*args,**kwargs)
        with patch.object(socket,'socket',side_effect=AssertionError('NETWORK_START')),\
             patch.object(subprocess,'Popen',side_effect=AssertionError('PROCESS_START')),\
             patch.object(self.registry,'save_state',side_effect=AssertionError('STATE_WRITE')),\
             patch.object(platform_files,'secure_open',side_effect=secured),\
             patch.object(Path,'write_text',side_effect=AssertionError('FILE_WRITE')),\
             patch.object(Path,'write_bytes',side_effect=AssertionError('FILE_WRITE')):
            self.host.loadWorkbenchPackages();self.wait(lambda:bool(self.publications))
        self.assertEqual(self.publications[-1]['packages'][0]['name'],'Own')
        self.assertTrue(reads)


if __name__=='__main__':unittest.main()
