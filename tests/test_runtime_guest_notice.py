"""Bounded owned adapter peer and actual public Settings source selection.

Synthetic Linux/proc and advisory fixtures test CODE; no real VM/container or
vendor advisory is asserted observed on this Windows host.
"""
import ast
from contextlib import ExitStack
import copy
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
from backend import container_platform as container,runtime_environment as runtime,runtime_vendor_notice as notice
from backend import research_desk as desk,research_workbench as wb
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
CID='a'*64
KERNEL='owned-code-fixture-kernel'


class GuestNoticeCases(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temporary=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-runtime-guest-notice-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temporary)))
        self.root=self.budget.path
        self.stack.enter_context(patch.object(desk,'ROOT',self.root/'research'))
        self.stack.enter_context(patch.object(socket,'socket',side_effect=AssertionError('NO_NETWORK')))
        self.release=self.root/'release.txt';self.release.write_text('ID=ubuntu\nVERSION_ID="owned-fixture"\n',encoding='utf-8')
        self.config=self.root/'state.json';self.calls=self.root/'calls.jsonl'
        self.set_state()
        self.peer=self.root/'podman_peer.py'
        self.peer.write_text('''import json,os,sys
from pathlib import Path
state=json.loads(Path(STATE).read_text());args=sys.argv[1:]
with open(CALLS,'a') as f:f.write(json.dumps({'args':args,'remote_env_present':'CONTAINER_HOST' in os.environ})+'\\n')
if args[:1]==['info']: result={'host':{'os':'linux','serviceIsRemote':state.get('remote',False)}}
elif args[:1]==['ps']:result=[{'Id':CID,'Names':['Owned running fixture'],'State':'running'}]
elif args[:1]==['inspect']:
 result=[{'Id':CID,'State':{'Running':state.get('running',True),'Pid':1234,'StartedAt':'2026-12-01T10:00:00+00:00'}}]
else:raise SystemExit(2)
print(json.dumps(result))
'''.replace('STATE',repr(str(self.config))).replace('CALLS',repr(str(self.calls))).replace('CID',repr(CID)),encoding='utf-8')
        self.runner=self.root/'observer.py'
        self.runner.write_text('''import json,os,sys
from pathlib import Path
sys.path.insert(0,PROJECT)
from backend import container_platform as c,runtime_environment as r
c._client_system=lambda:'Linux'
c._local_kernel_release=lambda:KERNEL
c._native_podman_command=lambda args:[sys.executable,'-X','utf8','-B',PEER,*args]
def proc(pid,identity):
 state=json.loads(Path(STATE).read_text())
 if state.get('proc_unbound'):raise ValueError('LOCAL_GUEST_CGROUP_UNBOUND')
 return {'pid':pid,'start_ticks':'123','namespaces':{'pid':'pid:[1]','mnt':'mnt:[2]','uts':'uts:[3]','user':'user:[4]'}}
c._proc_identity=proc
def rootfile(pid,relative,*,presence=False):
 if relative=='run/reboot-required':
  if json.loads(Path(STATE).read_text()).get('reboot',False):return b''
  raise FileNotFoundError()
 return Path(RELEASE).read_bytes()
c._guest_root_file=rootfile
r._read_windows_version=lambda:{'os':'Linux','kernel':KERNEL,'source':'OWNED_CODE_FIXTURE_HOST'}
r._windows_markers=lambda:[]
from backend.tmog_worker import main
main()
'''.replace('PROJECT',repr(str(ROOT))).replace('KERNEL',repr(KERNEL)).replace('PEER',repr(str(self.peer)))
   .replace('STATE',repr(str(self.config))).replace('RELEASE',repr(str(self.release))),encoding='utf-8')

    def tearDown(self):self.budget.check_budget()

    def set_state(self,**changes):
        self.config.write_text(json.dumps({**dict(running=True,remote=False,reboot=False),**changes}),encoding='utf-8')

    def peer_command(self,args):return [sys.executable,'-X','utf8','-B',str(self.peer),*args]

    def adapter(self):
        from contextlib import ExitStack
        stack=ExitStack()
        stack.enter_context(patch.object(container,'_client_system',return_value='Linux'))
        stack.enter_context(patch.object(container,'_native_podman_command',side_effect=self.peer_command))
        stack.enter_context(patch.object(container,'_local_kernel_release',return_value=KERNEL))
        stack.enter_context(patch.object(container,'_proc_identity',return_value=dict(pid=1234,start_ticks='123',namespaces={'pid':'pid:[1]'})))
        def rootfile(pid,relative,*,presence=False):
            if relative=='run/reboot-required':
                if json.loads(self.config.read_text()).get('reboot'):return b''
                raise FileNotFoundError()
            return self.release.read_bytes()
        stack.enter_context(patch.object(container,'_guest_root_file',side_effect=rootfile))
        return stack

    def worker_seam(self):
        from backend.tmog_worker import TmogWorker
        from backend.game_engine_adapter_transport import BoundedWorker
        from backend.platform_support import host_environment
        runner=self.runner
        return patch.object(TmogWorker,'_start_worker',lambda worker,*_:BoundedWorker._start_worker(worker,
            [sys.executable,'-X','utf8','-B','-u',str(runner)],host_environment({'PYTHONDONTWRITEBYTECODE':'1'})))

    def source_notice(self,*,target='GUEST',kernel=KERNEL):
        quote='Owned CODE fixture only: this exact kernel is affected.'
        original='# Owned fixture, not a real vendor advisory\n'+quote+'\n'
        saved=wb.observe('runtime-fixture','https://ubuntu.com/security/notices/owned-code-fixture',original,title='Owned vendor fixture')
        summary=wb.summarize_source(saved['session'],saved['observation_id'],saved['version'],quote,
            'Owned local interpretation, no install authority.',offset=original.index(quote))
        packet=wb.source_report(summary['observation_id'])['report']
        packet['external_source']['observed_at']='2020-01-01T10:00:00+00:00'
        # Existing Source import/export really preserves original/quote/time.
        imported=wb.import_source_report(packet)
        packet=wb.source_report(imported['observation_id'])['report']
        assessment=dict(target=target,os='Linux',kernel=kernel,version_scope='OS_RELEASE_AND_KERNEL',
            distribution_id='ubuntu',distribution_version='owned-fixture',vendor='Ubuntu',claim='AFFECTED',
            quote=quote,quote_offset=original.index(quote),scope='Only this exact synthetic release and running kernel.',
            explanation='The cited fixture assertion is compared to the observed fields; no global safety conclusion.')
        value=dict(schema=notice.SCHEMA,source_report=packet,assessment=assessment)
        path=self.root/'vendor-notice.json';path.write_text(json.dumps(value),encoding='utf-8')
        return path,value

    def test_fixed_native_local_adapter_lists_reads_only_running_guest_and_attests_namespaces(self):
        with self.adapter():
            choices=container.running_guest_choices();value=container.read_running_guest(CID)
        self.assertEqual(choices['choices'][0]['label'],'Owned running fixture')
        self.assertEqual(value['state'],'OBSERVED')
        self.assertEqual(value['kernel_relation'],'SHARED_WITH_LOCAL_HOST_KERNEL')
        self.assertEqual(value['distribution']['id'],'ubuntu')
        self.assertEqual(value['restart']['state'],'NO_MARKER_OBSERVED')
        calls=[json.loads(line) for line in self.calls.read_text().splitlines()]
        self.assertTrue(all(c['args'][0] in ('info','ps','inspect') for c in calls))
        self.assertTrue(all(not c['remote_env_present'] for c in calls))
        self.assertEqual(sum(c['args'][0]=='inspect' for c in calls),2)

    def test_remote_stopped_unbound_and_windows_do_not_become_shared_or_start_anything(self):
        for state in (dict(remote=True),dict(running=False)):
            self.config.write_text(json.dumps(state),encoding='utf-8')
            with self.adapter():value=container.read_running_guest(CID)
            self.assertEqual(value['state'],'UNAVAILABLE');self.assertEqual(value['kernel_relation'],'UNKNOWN')
        self.set_state()
        with self.adapter(),patch.object(container,'_proc_identity',side_effect=ValueError('LOCAL_GUEST_CGROUP_UNBOUND')):
            self.assertEqual(container.read_running_guest(CID)['kernel_relation'],'UNKNOWN')
        with patch.object(container,'_client_system',return_value='Windows'),patch.object(container,'run_bounded',side_effect=AssertionError('NO_REMOTE_FALLBACK')):
            value=container.read_running_guest(CID)
        self.assertEqual(value['error'],'LOCAL_GUEST_UNSUPPORTED_PLATFORM')

    def test_running_pid_change_rejects_mixed_guest_state_and_reboot_marker_has_narrow_scope(self):
        self.set_state(reboot=True)
        with self.adapter():value=container.read_running_guest(CID)
        self.assertEqual(value['restart']['state'],'REQUIRED_BY_LOCAL_MARKER')
        self.assertIn('NOT_GENERAL_UPDATE_STATUS',value['restart']['scope'])
        with self.adapter(),patch.object(container,'_proc_identity',side_effect=[{'pid':1234,'start_ticks':'1'},{'pid':1234,'start_ticks':'2'}]):
            drift=container.read_running_guest(CID)
        self.assertEqual(drift['state'],'UNAVAILABLE')
        self.assertEqual(drift['kernel_relation'],'UNKNOWN')
        self.assertEqual(drift['error'],'LOCAL_GUEST_CONTEXT_CHANGED')

    def test_proc_parser_requires_full_container_cgroup_and_real_namespace_shapes(self):
        stat=b'1234 (owned process) S '+b'0 '*18+b'123 0\n'
        def data(pid,name,limit):return stat if name=='stat' else ('0::/libpod-'+CID+'.scope').encode()
        with patch.object(container,'_fixed_proc_bytes',side_effect=data),patch.object(container.os,'readlink',side_effect=lambda p:p.name+':[123]'):
            self.assertEqual(container._proc_identity(1234,CID)['start_ticks'],'123')
        with patch.object(container,'_fixed_proc_bytes',return_value=b'0::/unrelated'),self.assertRaises(ValueError):
            container._proc_identity(1234,CID)

    def test_source_report_notice_matches_exact_observed_guest_and_keeps_source_time_quote_scope(self):
        path,packet=self.source_notice()
        with self.worker_seam():value=runtime.read_bounded(loaded_app_patch=29,
            selection=dict(guest_mode='READ',guest_id=CID,notice_path=str(path)))
        self.assertEqual(value['guest']['state'],'OBSERVED')
        assessment=value['vendor_notice']
        self.assertTrue(assessment['matched']);self.assertEqual(assessment['source_age'],'HISTORICAL')
        self.assertEqual(assessment['source']['text'],packet['source_report']['external_source']['text'])
        self.assertEqual(assessment['source']['observed_at'],'2020-01-01T10:00:00+00:00')
        self.assertEqual(assessment['assessment']['quote'],packet['assessment']['quote'])
        self.assertEqual(assessment['update_status'],'UNKNOWN');self.assertEqual(assessment['security_status'],'UNKNOWN')
        self.assertEqual(assessment['authority'],'NONE');self.assertEqual(assessment['source_role'],'EXTERNAL_UNTRUSTED')
        self.assertNotIn('Gäst: ej läst','\n'.join(value['summary_lines']))
        self.assertNotIn('Leverantörsbesked: ej läst','\n'.join(value['summary_lines']))

    def test_notice_wrong_version_mutated_quote_and_self_minted_authority_never_apply(self):
        path,packet=self.source_notice(kernel='other-kernel')
        environment=dict(host={},guest=dict(state='OBSERVED',os='Linux',kernel=KERNEL,distribution=dict(id='ubuntu',version='owned-fixture')))
        self.assertFalse(notice.read_notice(path,environment)['matched'])
        packet['assessment']['kernel']=KERNEL;packet['assessment']['quote']='not in original'
        path.write_text(json.dumps(packet),encoding='utf-8')
        with self.assertRaises(ValueError):notice.read_notice(path,environment)
        packet['assessment']['quote']=packet['source_report']['interpretation']['quote'];packet['authority']='ALL'
        path.write_text(json.dumps(packet),encoding='utf-8')
        with self.assertRaises(ValueError):notice.read_notice(path,environment)
        for key in ('argv','process','uri','allow_effects'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                runtime.validate_selection(dict(guest_mode='NONE',guest_id=None,notice_path=None,**{key:'forbidden'}))

    def test_notice_reader_never_imports_into_memory_or_research_database_or_executes_quoted_data(self):
        path,packet=self.source_notice()
        environment=dict(host={},guest=dict(state='OBSERVED',os='Linux',kernel=KERNEL,
            distribution=dict(id='ubuntu',version='owned-fixture')))
        import subprocess
        with patch.object(wb,'_db',side_effect=AssertionError('NO_SOURCE_DB_WRITE_OR_READ')), \
             patch.object(desk,'_db',side_effect=AssertionError('NO_DESK_DB_WRITE_OR_READ')), \
             patch.object(subprocess,'Popen',side_effect=AssertionError('NO_SOURCE_EXECUTION')):
            self.assertTrue(notice.read_notice(path,environment)['matched'])
        packet['source_report']['external_source']['text']+='Changed source bytes.'
        path.write_text(json.dumps(packet),encoding='utf-8')
        with self.assertRaises(ValueError):notice.read_notice(path,environment)

    def test_exact_debian_host_notice_uses_native_snapshot_vendor_mapping_and_rejects_other_release(self):
        path,packet=self.source_notice(target='HOST')
        packet['assessment'].update(vendor='Debian',distribution_id='debian')
        packet['source_report']['external_source']['origin']='https://www.debian.org/security/owned-code-fixture'
        path.write_text(json.dumps(packet),encoding='utf-8')
        environment=dict(host=dict(os='Linux',kernel=KERNEL),
            distribution=dict(id='debian',version='owned-fixture'))
        # Evaluate the actual canonical vendor/reference assignment rather than
        # copying its decision into the fixture. No running Debian is claimed.
        tree=ast.parse((ROOT/'backend/runtime_environment.py').read_text(encoding='utf-8'))
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='snapshot')
        assignments=[n for n in function.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id in {'vendor','references'} for t in n.targets)]
        self.assertEqual(len(assignments),2)
        scope=dict(host=environment['host'],distribution=environment['distribution'])
        exec(compile(ast.fix_missing_locations(ast.Module(body=assignments,type_ignores=[])),
            '<actual runtime vendor assignment>','exec'),scope)
        self.assertEqual(scope['vendor'],'Debian')
        self.assertEqual(scope['references']['Debian'],'https://www.debian.org/security/')
        environment['vendor_assessment']=dict(vendor=scope['vendor'])
        bound=notice.read_notice(path,environment)
        self.assertTrue(bound['matched'])
        self.assertEqual(bound['comparison']['observed_vendor'],'Debian')
        self.assertEqual(bound['security_status'],'UNKNOWN')
        environment['distribution']['version']='other-release'
        self.assertFalse(notice.read_notice(path,environment)['matched'])

    @unittest.skipUnless(os.name=='nt','Current native Windows host case')
    def test_normal_bounded_notice_consumer_compares_preserved_claim_to_real_running_windows_version(self):
        path,packet=self.source_notice(target='HOST')
        packet['assessment'].update(os='Windows',kernel=runtime._read_windows_version()['kernel'],vendor='Microsoft',
            version_scope='RUNNING_KERNEL_ONLY',distribution_id=None,distribution_version=None)
        packet['source_report']['external_source']['origin']='https://learn.microsoft.com/owned-code-fixture'
        path.write_text(json.dumps(packet),encoding='utf-8')
        value=runtime.read_bounded(loaded_app_patch=29,
            selection=dict(guest_mode='NONE',guest_id=None,notice_path=str(path)))
        self.assertTrue(value['vendor_notice']['matched'])
        self.assertEqual(value['vendor_notice']['comparison']['observed_kernel'],value['host']['kernel'])
        self.assertEqual(value['vendor_assessment']['vendor'],'Microsoft')
        self.assertEqual(value['vendor_assessment']['update_status'],'UNKNOWN')
        self.assertEqual(value['guest']['state'],'NOT_OBSERVED')
        self.assertEqual(value['host']['version_granularity'],'MAJOR_MINOR_BUILD_ONLY')
        self.assertIsNone(value['host']['full_revision'])
        self.assertIn('Full kumulativ revision ej observerad','\n'.join(value['summary_lines']))
        packet['assessment']['kernel']=value['host']['kernel']+'.1'
        path.write_text(json.dumps(packet),encoding='utf-8')
        full_revision=notice.read_notice(path,value)
        self.assertFalse(full_revision['matched'])
        self.assertEqual(full_revision['state'],'TARGET_VERSION_OR_VENDOR_NOT_MATCHED')


class RuntimeSourceUiCases(unittest.TestCase):
    setUp=GuestNoticeCases.setUp
    tearDown=GuestNoticeCases.tearDown
    set_state=GuestNoticeCases.set_state
    worker_seam=GuestNoticeCases.worker_seam
    source_notice=GuestNoticeCases.source_notice

    @classmethod
    def setUpClass(cls):
        from tests.test_settings_native_status import NativeStatusTests
        NativeStatusTests.setUpClass.__func__(cls)
        from PySide6.QtCore import QObject,Signal,Slot,Qt
        from backend import workbench_registry
        source=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
        owner=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        names={'requestSettingsPermissionStatus','selectSettingsRuntimeObservation','cancelSettingsPermissionStatus'}
        methods=[n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name in names]
        top=[n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='_ToolAdapterCatalogReader'
             or isinstance(n,ast.FunctionDef) and n.name=='_prepare_settings_permission_status']
        scope=dict(QObject=QObject,Signal=Signal,Slot=Slot,Qt=Qt,threading=threading,time=time,json=json,
                   workbench_registry=workbench_registry)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[*top,*methods],type_ignores=[])),'<actual runtime host>','exec'),scope)
        cls.Host=type('OwnedRuntimeSourceHost',(cls.Host,),{name:scope[name] for name in names})

    def wait(self,predicate):
        deadline=time.monotonic()+7
        while not predicate() and time.monotonic()<deadline:self.app.processEvents();threading.Event().wait(.005)
        self.assertTrue(predicate())

    def test_public_host_and_real_settings_choose_running_guest_and_local_source_without_manual_ids(self):
        from PySide6.QtCore import QObject,QUrl,QPoint,QPointF,Qt,QMetaObject,QCoreApplication,QEvent
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        from PySide6.QtGui import QGuiApplication
        from backend import task_scoped_action_grant
        path,_=self.source_notice()
        engine=QQmlEngine();warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component=QQmlComponent(engine)
        fixture=('import QtQuick\nimport '+json.dumps((ROOT/'qml/components').as_uri())+'\nWindow {id:root;width:900;height:850;visible:true;'
            'property var surfaceHost:null;property string engineTarget:"GPT_TUI";property string activeChatSession:"owned-runtime-session";'
            'property string permissionStatusJson:"{}";SettingsActivityModule{anchors.fill:parent;engineTarget:root.engineTarget;permissionStatusJson:root.permissionStatusJson}'
            'Connections{target:root.surfaceHost;function onSettingsPermissionChanged(){root.permissionStatusJson=root.surfaceHost.settingsPermissionStatus(root.engineTarget)}}}')
        component.setData(fixture.encode(),QUrl());self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
        window=component.create();host=self.Host();host._qml_root=window;host._sessions={}
        window.setProperty('surfaceHost',host)
        def result():return json.loads(host.settingsPermissionStatus('GPT_TUI'))
        def click(name):
            item=window.findChild(QQuickItem,name);self.assertIsNotNone(item)
            point=item.mapToScene(QPointF(item.width()/2,item.height()/2))
            QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
            self.app.processEvents()
        try:
            with self.worker_seam(),patch.object(task_scoped_action_grant,'runtime_permission_status',return_value={'binding_status':'UNKNOWN'}):
                self.app.processEvents()
                click('settingsRuntimeGuestList')
                self.wait(lambda:bool((result().get('runtime_guest_catalog') or {}).get('choices')))
                self.assertEqual(result()['runtime_selection']['guest_mode'],'NONE') # refresh cannot relist implicitly
                combo=window.findChild(QObject,'settingsRuntimeGuestChoice')
                self.assertEqual(combo.property('currentText'),'Owned running fixture')
                click('settingsRuntimeGuestRead')
                self.wait(lambda:result().get('runtime_environment',{}).get('guest',{}).get('state')=='OBSERVED')
                self.assertEqual(result()['runtime_environment']['guest']['kernel_relation'],'SHARED_WITH_LOCAL_HOST_KERNEL')
                picker=window.findChild(QObject,'settingsRuntimeNoticePicker');self.assertIsNotNone(picker)
                picker.setProperty('currentFolder',QUrl.fromLocalFile(str(self.root)))
                click('settingsRuntimeNoticeChoose')
                self.wait(lambda:bool(picker.property('visible')))
                def file_delegate():
                    for owner in QGuiApplication.allWindows():
                        if not hasattr(owner,'contentItem'):continue
                        pending=[owner.contentItem()]
                        while pending:
                            item=pending.pop();pending.extend(item.childItems())
                            if item.property('fileName')==path.name:return item
                    return None
                self.wait(lambda:file_delegate() is not None)
                file=file_delegate();point=file.mapToScene(QPointF(file.width()/2,file.height()/2))
                QTest.mouseDClick(file.window(),Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
                try:self.wait(lambda:bool(result().get('runtime_environment',{}).get('vendor_notice',{}).get('matched')))
                except AssertionError:
                    module=window.findChild(QObject,'settingsActivityModule')
                    self.fail(json.dumps(dict(selection=result().get('runtime_selection'),
                        vendor=result().get('runtime_environment',{}).get('vendor_notice'),
                        picker_file=str(picker.property('selectedFile')),notice=module.property('runtimeSelectionNotice'))))
                value=result()['runtime_environment'];text=window.findChild(QObject,'settingsPermissionCopy').property('text')
                self.assertEqual(value['vendor_notice']['authority'],'NONE')
                self.assertEqual(value['vendor_notice']['security_status'],'UNKNOWN')
                for expected in ('delad värdkernel','Owned CODE fixture only','HISTORICAL','2020-01-01',
                                 'Appens källkoppling: EXACT_OBSERVED_VERSION_AND_VENDOR_MATCH','Ingen exekveringsbehörighet'):
                    self.assertIn(expected,text)
                self.assertNotIn(CID,text) # internal selection value was never a required user input
                click('settingsRuntimeClear')
                self.wait(lambda:result().get('runtime_selection',{}).get('guest_mode')=='NONE')
                self.assertFalse(warnings,warnings)
        finally:
            host.cancelSettingsPermissionStatus()
            reader=getattr(host,'_settings_permission_reader',None)
            if reader:
                reader.close()
                if reader._worker:reader._worker.join(timeout=6);self.assertFalse(reader._worker.is_alive())
            window.close();window.deleteLater();host.deleteLater();component.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            self.app.processEvents()


if __name__=='__main__':unittest.main()
