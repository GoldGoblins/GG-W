"""Current native OS through existing bounded telemetry and status consumers."""
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')
from backend import runtime_environment as runtime
from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]


class RuntimeEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        temporary = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-runtime-status-'))
        self.budget = self.stack.enter_context(ArtifactBudget(Path(temporary)))
        self.stack.enter_context(patch.object(socket, 'socket', side_effect=AssertionError('NO_NETWORK')))

    def tearDown(self):
        self.budget.check_budget()

    def test_native_host_observation_does_not_run_tools_contact_guest_or_infer_update_state(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('NO_PROCESS')):
            value = runtime.snapshot(loaded_app_patch=17)
        self.assertTrue(value['host']['kernel'])
        self.assertLessEqual(value['boot']['value'], time.time())
        self.assertEqual(value['loaded_app_patch'], 17)
        self.assertEqual(value['process']['pid'], os.getpid())
        self.assertEqual(value['guest']['state'], 'NOT_OBSERVED')
        self.assertEqual(value['guest']['kernel_relation'], 'UNKNOWN')
        self.assertEqual(value['vendor_assessment']['update_status'], 'UNKNOWN')
        self.assertEqual(value['vendor_assessment']['reference_status'], 'DECLARED_VENDOR_REFERENCE_NOT_FETCHED')
        for marker in value['restart']['markers']:
            self.assertTrue(marker['source']); self.assertIsInstance(marker['observed_at'], float)
        self.assertTrue(value['sources'])
        self.assertTrue(any(s['observed_at'] is None and s['state']=='NOT_READ' for s in value['sources']))

    @unittest.skipUnless(os.name == 'nt', 'Windows native marker scheme')
    def test_absence_partial_failure_and_pending_marker_have_narrow_scope_and_own_times(self):
        for states, expected in ((['ABSENT','ABSENT'],'NO_MARKER_OBSERVED'),
                (['ABSENT','UNKNOWN'],'UNKNOWN'), (['PRESENT','UNKNOWN'],'REQUIRED_BY_LOCAL_MARKER')):
            markers = [dict(name='Owned marker',source='owned fixture source',state=s,observed_at=12.+i)
                       for i,s in enumerate(states)]
            with self.subTest(states=states), patch.object(runtime,'_windows_markers',return_value=markers):
                result = runtime.snapshot()
            self.assertEqual(result['restart']['state'], expected)
            self.assertEqual([r['observed_at'] for r in result['restart']['markers']], [12.,13.])
            self.assertEqual(result['vendor_assessment']['update_status'], 'UNKNOWN')
            self.assertEqual(result['vendor_assessment']['security_status'], 'UNKNOWN')

    def test_existing_owned_native_worker_reports_actual_child_and_parent_supplied_frozen_patch(self):
        from backend.tmog_worker import TmogWorker
        from backend import app_patch
        frozen = app_patch.LOADED_PATCH.number
        worker = TmogWorker()
        import psutil
        observer=None
        try:
            with patch.object(app_patch, 'LOADED_PATCH', SimpleNamespace(number=999999)):
                value = worker.request('runtime_environment', timeout=4, loaded_app_patch=frozen, application_pid=os.getpid())
            self.assertEqual(value['loaded_app_patch'], frozen)
            observer=psutil.Process(value['process']['pid'])
            self.assertIn(worker.process.pid,[observer.pid,*(p.pid for p in observer.parents())])
            self.assertEqual(value['application_process']['pid'],os.getpid())
            self.assertEqual(value['application_process']['started_at'],psutil.Process().create_time())
            self.assertTrue(value['host']['kernel'])
            self.assertEqual(value['guest']['state'], 'NOT_OBSERVED')
            self.assertEqual(value['action_authority'], 'NONE')
        finally:
            worker.close()
        self.assertIsNotNone(worker.process.poll())
        self.assertFalse(observer and observer.is_running())

    def test_timeout_unavailable_does_not_retry_or_claim_no_reboot_or_discard_parent_patch(self):
        from backend import tmog_worker
        owned = SimpleNamespace(request=lambda *a,**k:(_ for _ in ()).throw(TimeoutError()), close=lambda:closed.append(True))
        closed = []
        with patch.object(tmog_worker, 'TmogWorker', return_value=owned) as factory:
            result = runtime.read_bounded(loaded_app_patch=27)
        self.assertEqual(factory.call_count, 1)
        self.assertEqual(closed, [True])
        self.assertEqual(result['state'], 'UNAVAILABLE')
        self.assertIsNone(result['observed_at'])
        self.assertEqual(result['loaded_app_patch'], 27)
        self.assertEqual(result['vendor_assessment']['update_status'], 'UNKNOWN')

    def test_native_spawn_time_is_subtracted_from_same_four_second_request_budget(self):
        from backend import tmog_worker
        calls=[];closed=[]
        owned=SimpleNamespace(request=lambda *a,**k:calls.append(k) or {'owned':'result'},close=lambda:closed.append(True))
        with patch.object(tmog_worker,'TmogWorker',return_value=owned), \
             patch.object(runtime.time,'monotonic',side_effect=[10.,13.2]):
            self.assertEqual(runtime.read_bounded(loaded_app_patch=11),{'owned':'result'})
        self.assertAlmostEqual(calls[0]['timeout'],.8)
        self.assertEqual(closed,[True])
        calls.clear();closed.clear()
        with patch.object(tmog_worker,'TmogWorker',return_value=owned), \
             patch.object(runtime.time,'monotonic',side_effect=[10.,14.1]):
            result=runtime.read_bounded(loaded_app_patch=11)
        self.assertEqual(result['state'],'UNAVAILABLE')
        self.assertEqual(calls,[]);self.assertEqual(closed,[True])

    def test_actual_owned_silent_observer_times_out_once_and_real_descendants_are_terminal(self):
        from backend.tmog_worker import TmogWorker
        from backend.game_engine_adapter_transport import BoundedWorker
        from backend.platform_support import host_environment
        import psutil,sys
        peer=self.budget.path/'silent.py';ready=self.budget.path/'ready.json'
        peer.write_text('import json,os,sys,time\n'
            'line=sys.stdin.readline()\n'
            + 'open('+repr(str(ready))+',"w").write(json.dumps({"pid":os.getpid()}))\n'
            'time.sleep(30)\n',encoding='utf-8')
        instances=[];results=[]
        def start(worker,*_):
            BoundedWorker._start_worker(worker,[sys.executable,'-X','utf8','-B','-u',str(peer)],host_environment())
            instances.append(worker)
        began=time.monotonic()
        with patch.object(TmogWorker,'_start_worker',start):
            thread=threading.Thread(target=lambda:results.append(runtime.read_bounded(loaded_app_patch=29)))
            thread.start()
            try:
                until=time.monotonic()+3
                while not ready.exists() and time.monotonic()<until:threading.Event().wait(.01)
                self.assertTrue(ready.exists())
                observer=psutil.Process(json.loads(ready.read_text())['pid'])
                thread.join(timeout=6)
                self.assertFalse(thread.is_alive())
                self.assertEqual(results[0]['state'],'UNAVAILABLE')
                self.assertEqual(len(instances),1)
                self.assertIsNotNone(instances[0].process.poll())
                self.assertFalse(observer.is_running())
                self.assertLess(time.monotonic()-began,5.5) # 4s observation + bounded reap
            finally:
                for worker in instances:worker.close()
                thread.join(timeout=2)

    def test_actual_tmogs_existing_inventory_lane_preserves_parent_startup_patch(self):
        from backend import app_patch, tmog_contract
        from backend.tmog_sampler import TmogSampler
        with patch.object(app_patch,'LOADED_PATCH',SimpleNamespace(number=23)):
            sampler = TmogSampler(isolate=False)
        with patch.object(tmog_contract,'pulse',return_value={'schema':tmog_contract.SCHEMA,'cpu_busy':1}), \
             patch.object(tmog_contract,'snapshot',return_value={'schema':tmog_contract.SCHEMA,'page':'SYSTEM'}), \
             patch.object(app_patch,'LOADED_PATCH',SimpleNamespace(number=999999)):
            try:
                sampler.snapshot('SYSTEM')
                deadline = time.monotonic()+7
                while time.monotonic()<deadline:
                    result = json.loads(sampler.snapshot('SYSTEM'))
                    if 'runtime_environment' in result:break
                    threading.Event().wait(.01)
                self.assertIn('runtime_environment',result)
                self.assertEqual(result['runtime_environment']['loaded_app_patch'],23)
                self.assertTrue(result['runtime_environment']['host']['kernel'])
                import psutil
                try:observer=psutil.Process(result['runtime_environment']['process']['pid'])
                except psutil.NoSuchProcess:observer=None # transient bounded reader already reaped
            finally:
                sampler.close()
                for thread in (sampler._meter_thread,sampler._page_thread):
                    if thread:thread.join(timeout=5);self.assertFalse(thread.is_alive())
                self.assertFalse(observer and observer.is_running())

    def test_isolated_sampler_reuses_only_owned_snapshot_worker_and_reaps_native_observer(self):
        from backend.tmog_sampler import TmogSampler
        from backend.tmog_worker import TmogWorker
        import psutil
        sampler=TmogSampler(isolate=True);observer=None
        def collect(op,**kwargs):
            if op=='pulse':return {'schema':'owned-meter-seam','cpu_busy':1}
            if 'snapshot' not in sampler._workers:
                worker=TmogWorker()
                with sampler._lock:sampler._workers['snapshot']=worker
            return {'schema':'owned-inventory-seam','page':'SYSTEM'}
        with patch.object(sampler,'_collect',side_effect=collect):
            try:
                sampler.snapshot('SYSTEM')
                deadline=time.monotonic()+7
                while time.monotonic()<deadline:
                    result=json.loads(sampler.snapshot('SYSTEM'))
                    if 'runtime_environment' in result:break
                    threading.Event().wait(.01)
                self.assertIn('runtime_environment',result)
                self.assertEqual(list(sampler._workers),['snapshot'])
                observer=psutil.Process(result['runtime_environment']['process']['pid'])
                self.assertEqual(result['runtime_environment']['application_process']['pid'],os.getpid())
            finally:
                sampler.close()
                for thread in (sampler._meter_thread,sampler._page_thread):
                    if thread:thread.join(timeout=5);self.assertFalse(thread.is_alive())
                self.assertFalse(observer and observer.is_running())
                self.assertIsNotNone(sampler._workers['snapshot'].process.poll())

    def test_existing_podman_api_enriches_only_actually_read_info_and_never_promotes_matching_kernel(self):
        from backend import container_platform
        info = dict(host=dict(os='linux',kernel='owned-running-kernel',distribution=dict(distribution='owned',version='7'),
                             security=dict(rootless=True)))
        replies = [(0,json.dumps(info),'','NONE'),(0,'','','NONE'),(0,'','','NONE'),(0,'','','NONE')]
        with patch.object(container_platform,'run_bounded',side_effect=replies) as run:
            result = container_platform.runtime_status()
        self.assertEqual(run.call_count,4)
        self.assertEqual(result['environment']['kernel'],'owned-running-kernel')
        self.assertEqual(result['environment']['source'],'NATIVE_PODMAN_INFO_ENGINE_RESPONSE')
        self.assertEqual(result['environment']['reboot_state'],'UNKNOWN')
        self.assertEqual(result['environment']['vendor_update_status'],'UNKNOWN')
        self.assertEqual(result['environment']['kernel_relation'],'UNKNOWN') # info alone is not local VM/proc provenance
        with patch.object(container_platform,'run_bounded',return_value=(1,'','','NONE')) as run:
            failed=container_platform.runtime_status()
        self.assertNotIn('environment',failed)
        self.assertEqual(run.call_count,1)


class RuntimeSelectionCacheTests(unittest.TestCase):
    setUp=RuntimeEnvironmentTests.setUp
    tearDown=RuntimeEnvironmentTests.tearDown

    def wait(self,predicate):
        deadline=time.monotonic()+2
        while not predicate() and time.monotonic()<deadline:threading.Event().wait(.005)
        self.assertTrue(predicate())

    def test_public_system_cache_is_pending_after_clear_or_reselect_without_implicit_probe(self):
        from backend.tmog_sampler import TmogSampler
        chosen=dict(guest_mode='READ',guest_id='a'*64,notice_path=None)
        for selected in (None,chosen,chosen):
            with self.subTest(selected=selected):
                sampler=TmogSampler(isolate=False)
                sampler._pages['SYSTEM']=json.dumps({'runtime_environment':{'guest':{'kernel':'old-selected-fixture'}}})
                sampler._pages['SUMMARY']='{"retained_summary":true}'
                sampler._page_thread=object() # controlled existing lane; no native producer
                with patch.object(sampler,'_start_meters_locked') as start, \
                     patch('backend.runtime_environment.read_bounded',side_effect=AssertionError('NO_IMPLICIT_PROBE')):
                    try:
                        if selected is chosen:
                            sampler.set_runtime_selection(chosen)
                            sampler._pages['SYSTEM']='{"old_same_selection":true}'
                        sampler.set_runtime_selection(selected)
                        start.assert_not_called()
                        value=json.loads(sampler.snapshot('SYSTEM'))
                        self.assertTrue(value['pending'])
                        self.assertNotIn('runtime_environment',value)
                        self.assertEqual(sampler._pages['SUMMARY'],'{"retained_summary":true}')
                        self.assertIsNone(sampler._meter_thread)
                        self.assertTrue(sampler._page_wake.is_set())
                    finally:sampler.close()

    def test_cleared_cached_selection_wakes_same_page_reader_before_normal_sample_interval(self):
        from backend.tmog_sampler import TmogSampler
        sampler=TmogSampler(isolate=False);sampler._live={'cpu_busy':1}
        sampler.set_runtime_selection(dict(guest_mode='READ',guest_id='a'*64,notice_path=None))
        entered=threading.Event();release=threading.Event();calls=[]
        def observe(**kwargs):
            mode=kwargs['selection']['guest_mode'];calls.append(mode)
            if len(calls)==2:entered.set();release.wait(2)
            return dict(guest=dict(state='OBSERVED' if mode=='READ' else 'NOT_OBSERVED',kernel='old-A' if mode=='READ' else None))
        with patch.object(sampler,'_start_meters_locked'), \
             patch.object(sampler,'_collect',return_value={'page':'SYSTEM'}), \
             patch('backend.runtime_environment.read_bounded',side_effect=observe), \
             patch('backend.tmog_sampler.PAGE_SECONDS',60.):
            try:
                sampler.snapshot('SYSTEM')
                self.wait(lambda:json.loads(sampler.snapshot('SYSTEM')).get('runtime_environment',{}).get('guest',{}).get('kernel')=='old-A')
                lane=sampler._page_thread
                sampler.set_runtime_selection(None)
                self.assertTrue(entered.wait(2),'selection clear failed to wake the existing60s-cadence lane')
                self.assertTrue(json.loads(sampler.snapshot('SYSTEM'))['pending'])
                self.assertIs(sampler._page_thread,lane)
                release.set()
                self.wait(lambda:json.loads(sampler.snapshot('SYSTEM')).get('runtime_environment',{}).get('guest',{}).get('state')=='NOT_OBSERVED')
                self.assertEqual(calls,['READ','NONE'])
            finally:
                release.set();sampler.close()
                if sampler._page_thread:sampler._page_thread.join(timeout=2);self.assertFalse(sampler._page_thread.is_alive())

    def test_inflight_a_to_b_to_a_cannot_publish_first_a_as_current_after_reselection(self):
        from backend.tmog_sampler import TmogSampler
        sampler=TmogSampler(isolate=False);sampler._live={'cpu_busy':1}
        selected=dict(guest_mode='READ',guest_id='a'*64,notice_path=None)
        sampler.set_runtime_selection(selected)
        first=threading.Event();release_first=threading.Event();second=threading.Event();release_second=threading.Event();calls=[]
        def observe(**kwargs):
            calls.append(kwargs['selection']['guest_id'])
            if len(calls)==1:first.set();release_first.wait(2);kernel='discarded-A'
            else:second.set();release_second.wait(2);kernel='fresh-A'
            return dict(guest=dict(state='OBSERVED',kernel=kernel))
        with patch.object(sampler,'_start_meters_locked'), \
             patch.object(sampler,'_collect',return_value={'page':'SYSTEM'}), \
             patch('backend.runtime_environment.read_bounded',side_effect=observe), \
             patch('backend.tmog_sampler.PAGE_SECONDS',60.):
            try:
                sampler.snapshot('SYSTEM');self.assertTrue(first.wait(2))
                lane=sampler._page_thread
                sampler.set_runtime_selection(None);sampler.set_runtime_selection(selected)
                self.assertTrue(json.loads(sampler.snapshot('SYSTEM'))['pending'])
                release_first.set();self.assertTrue(second.wait(2))
                self.assertTrue(json.loads(sampler.snapshot('SYSTEM'))['pending'])
                self.assertIs(sampler._page_thread,lane)
                release_second.set()
                self.wait(lambda:json.loads(sampler.snapshot('SYSTEM')).get('runtime_environment',{}).get('guest',{}).get('kernel')=='fresh-A')
                self.assertEqual(calls,['a'*64,'a'*64])
            finally:
                release_first.set();release_second.set();sampler.close()
                if sampler._page_thread:sampler._page_thread.join(timeout=2);self.assertFalse(sampler._page_thread.is_alive())


class RuntimeSettingsUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])

    def test_actual_settings_status_worker_and_real_activity_view_show_sourced_unknowns(self):
        from PySide6.QtCore import QUrl,QObject,QCoreApplication,QEvent
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_prepare_settings_permission_status')
        scope=dict(time=time)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),'<native settings worker>','exec'),scope)
        with tempfile.TemporaryDirectory(prefix='gg-runtime-settings-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                from backend import task_scoped_action_grant
                with patch.object(task_scoped_action_grant,'runtime_permission_status',return_value={'binding_status':'UNKNOWN'}):
                    value=scope['_prepare_settings_permission_status'](dict(schema='gg.settings-permission-status.v1',
                        action_authority='NONE',loaded_app_patch=19))
                engine=QQmlEngine();warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
                component=QQmlComponent(engine)
                qml=('import QtQuick\nimport '+json.dumps((ROOT/'qml/components').as_uri())+'\nWindow {width:800;height:700;visible:true;'
                     'SettingsActivityModule {anchors.fill:parent;permissionStatusJson:'+json.dumps(json.dumps(value))+'}}')
                component.setData(qml.encode(),QUrl());self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
                window=component.create()
                try:
                    self.app.processEvents()
                    text=window.findChild(QObject,'settingsPermissionCopy').property('text')
                    for expected in ('Körande OS/kernel','kontrolltid','Gäst: ej läst','Leverantörsbesked: ej läst',
                                     'uppdaterad/säker: okänt','Laddad app-patch: 19','Statusprovets ålder'):
                        self.assertIn(expected,text)
                    self.assertIn('Källäge Vendor update assessment: NOT_READ · ålder okänd/ej läst',text)
                    self.assertFalse(warnings,warnings)
                finally:
                    window.close();window.deleteLater();component.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    self.app.processEvents();budget.check_budget()

    def test_actual_tmog_system_page_shows_same_native_runtime_summary_as_plain_text(self):
        from PySide6.QtCore import QUrl,QObject,QCoreApplication,QEvent
        from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression,qmlContext
        with tempfile.TemporaryDirectory(prefix='gg-runtime-tmog-ui-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                value=runtime.read_bounded(loaded_app_patch=21)
                engine=QQmlEngine();warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
                component=QQmlComponent(engine)
                qml=('import QtQuick\nimport '+json.dumps((ROOT/'qml/components').as_uri())+'\nWindow {width:1100;height:850;visible:true;'
                     'TmogSurface {anchors.fill:parent;page:"SYSTEM";statusJson:'+json.dumps(json.dumps({'runtime_environment':value}))+'}}')
                component.setData(qml.encode(),QUrl());self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
                window=component.create()
                try:
                    self.app.processEvents()
                    text=window.findChild(QObject,'tmogRuntimeSystemText')
                    self.assertIn('Laddad app-patch: 21',text.property('text'))
                    self.assertIn('Gäst: ej läst',text.property('text'))
                    self.assertIn('Källäge Running OS/kernel: OBSERVED · ålder',text.property('text'))
                    expression=QQmlExpression(qmlContext(text),text,'Number(textFormat)')
                    val=expression.evaluate();val=val[0] if isinstance(val,tuple) else val
                    self.assertFalse(expression.hasError());self.assertEqual(val,0)
                    self.assertFalse(warnings,warnings)
                finally:
                    window.close();window.deleteLater();component.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    self.app.processEvents();budget.check_budget()


if __name__=='__main__':unittest.main()
