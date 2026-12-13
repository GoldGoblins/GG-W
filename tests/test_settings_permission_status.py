"""Installed native permission observation and real SETTINGS data propagation."""
from __future__ import annotations
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend import task_scoped_action_grant as grant, live_mandate_store as store
from backend import control_plane_contract as control, omni_gpt_profiles as omni
from backend.test_artifact_budget import ArtifactBudget
from tests.test_live_mandate_store import _pending, _receipt
from PySide6.QtCore import QCoreApplication,QEvent,QObject,Signal,Slot,QUrl,Qt
from PySide6.QtGui import QGuiApplication,QFont,QFontDatabase
from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression,qmlContext
from PySide6.QtQuick import QQuickItem


def methods(path,class_name,names,namespace):
    tree=ast.parse((ROOT/path).read_text(encoding='utf-8'))
    cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==class_name)
    selected=[node for node in cls.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names]
    if len(selected)!=len(names):raise AssertionError(names)
    # Execute exact installed methods against owned QObject/transport fixtures;
    # importing/constructing the full desktop host would start unrelated services.
    code=ast.Module(body=selected,type_ignores=[]);ast.fix_missing_locations(code)
    exec(compile(code,str(ROOT/path),'exec'),namespace)
    return {name:namespace[name] for name in names}


def qml_block(source,anchor):
    start=source.index(anchor);cursor=source.index('{',start)+1;depth=1
    while depth:
        char=source[cursor]
        if char in "\"'":
            quote=char;cursor+=1
            while source[cursor]!=quote:cursor+=2 if source[cursor]=='\\' else 1
        elif source.startswith('//',cursor):cursor=source.index('\n',cursor)
        elif char=='{':depth+=1
        elif char=='}':depth-=1
        cursor+=1
    return source[start:cursor]


class PermissionStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        if os.name=='nt':
            for name in ('consola.ttf','consolab.ttf','seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'/name))
            QFont.insertSubstitution('monospace','Consolas')
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
        namespace=dict(Slot=Slot,Signal=Signal,QObject=QObject,Qt=Qt,threading=threading,Any=object,json=json,time=time,GROK_TUI_TERMINAL_ID='ws.tui.grok')
        nodes=[node for node in tree.body if getattr(node,'name','') in {'_ToolAdapterCatalogReader','_prepare_settings_permission_status'}]
        code=ast.Module(body=nodes,type_ignores=[]);ast.fix_missing_locations(code)
        exec(compile(code,str(ROOT/'backend/chat_surface_host.py'),'exec'),namespace)
        selected=methods('backend/chat_surface_host.py','ChatSurfaceHost',
            ('_settings_native_context','_settings_action_binding','_settings_action_context_matches','_settings_current_native_action',
             '_settings_current_flow_model','_settings_launch_guidance',
             'settingsPermissionStatus','_record_settings_permission_result','_settings_permission_base',
             'requestSettingsPermissionStatus','cancelSettingsPermissionStatus','_settingsPermissionPrepared'),namespace)
        selected.update(settingsPermissionChanged=Signal())
        cls.Host=type('OwnedNativeStatusHost',(QObject,),selected)

    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        outer=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-permission-case022-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(outer)))
        self.state=self.budget.path/'state';self.state.mkdir()
        self.store=store.MandateStore(self.state/'mandate-store');self.store.initialize()
        self.ledger=control.TaskLedger(self.state/'workbench-control-v2')
        self.stack.enter_context(patch.object(grant,'STATE_ROOT',self.state))
        self.stack.enter_context(patch.object(grant,'DEFAULT_MANDATE_ROOT',self.store.root))
        self.capture='c'*64;self.scope='d'*64
        store.put_pending(self.store,_pending(capture=self.capture,scope=self.scope))
        self.approved=store.approve(self.store,request_capture_sha256=self.capture,approval_scope_revision=self.scope,
            approver_id='human:fixture',mandate_assertion_sha256='e'*64,
            evaluation_receipt=_receipt(self.capture,self.scope,'e'*64))
        grant.publish_runtime_scope(grant.issue_from_approved_record(self.approved),store_root=self.store.root,
                                    allowed_hosts=['fixture.test'])
        self.action=self.ledger.create('task-'+'b'*32,'ACTION','APPROVED','Fixture exact action','@current','ws.tui.fixture',
            original_intent='Fixture exact action',why='Fixture exact action',source_task_id=self.approved['task_id'],
            action_binding_sha256='b'*64,state_base_revision='1'*64,continuity_sha256='2'*64,
            mandate_sha256='3'*64,evidence_sha256='4'*64,effects_sha256='5'*64,action_replay_state='UNUSED')
        self.host=self.Host();self.host._sessions={}
        self.addCleanup(self.host.deleteLater)
        self.addCleanup(self.close_reader)

    def close_reader(self):
        reader=getattr(self.host,'_settings_permission_reader',None)
        if reader is not None:
            reader.close()
            worker=reader._worker
            if worker is not None:worker.join(timeout=2)

    def refresh(self,engine='GPT_TUI'):
        self.host.requestSettingsPermissionStatus(engine)
        end=time.monotonic()+3
        while time.monotonic()<end:
            self.app.processEvents()
            result=json.loads(self.host.settingsPermissionStatus(engine))
            if result.get('observed_at'):return result
            time.sleep(.002)
        self.fail('Owned permission reader did not publish')

    def files(self):
        return {str(p.relative_to(self.state)):p.read_bytes() for p in self.state.rglob('*') if p.is_file()}

    def test_passive_snapshot_reuses_native_guard_without_tokens_or_writes(self):
        before=self.files()
        with patch.object(grant,'issue_from_approved_record',side_effect=AssertionError('view must not mint a grant')),\
             patch.object(grant,'authorize_effect',side_effect=AssertionError('view must not authorize an effect')),\
             patch.object(store.MandateStore,'initialize',side_effect=AssertionError('view must not initialize a store')),\
             patch.object(control,'TaskLedger',side_effect=AssertionError('view must not restart a ledger')):
            value=grant.runtime_permission_status(host='fixture.test')
            host=self.refresh()
        self.assertEqual(value['binding_status'],'ELIGIBLE')
        self.assertEqual(value['action_authority'],'NONE')
        self.assertEqual(value['current_request'],'UNKNOWN')
        self.assertEqual(value['effect_evaluation'],'NOT_EVALUATED')
        self.assertEqual(host['native_binding']['binding_status'],'ELIGIBLE')
        self.assertEqual(before,self.files())
        self.assertIsNotNone(grant.runtime_authorize_effect('desktop.click',host='fixture.test'))
        self.assertIsNone(grant.runtime_authorize_effect('desktop.click',host='other.test'))
        self.assertEqual(grant.runtime_permission_status(host='other.test')['binding_status'],'HOST_NOT_ALLOWED')
        self.assertEqual(grant.runtime_permission_status()['change_authority'],'UNKNOWN')

    def test_native_consumed_revoked_restart_and_target_drift_remain_denied(self):
        before=self.files()
        restarted=control.TaskLedger(self.ledger.root)
        for kwargs in ({},{'store_root':self.store.root}):
            self.assertIsNone(grant.runtime_authorize_effect('desktop.click',**kwargs))
            observed=grant.runtime_permission_status(**kwargs)
            self.assertEqual(observed['binding_status'],'RESTART_BLOCKED')
            self.assertEqual(observed['action_authority'],'NONE')
        self.assertTrue(grant.revoke_blocked_runtime_scope(self.store,restarted))
        self.assertEqual(grant.runtime_permission_status()['lifecycle'],'REVOKED')
        self.assertEqual(grant.runtime_permission_status()['binding_status'],'RECORD_UNAVAILABLE')
        self.assertIsNone(grant.runtime_authorize_effect('desktop.click'))
        self.assertNotEqual(before,self.files())

    def test_owned_store_consumption_and_source_mismatch_are_not_current_rights(self):
        # A separate owned store retains its native independent lifecycle.
        store.consume(self.store,request_capture_sha256=self.capture,approval_scope_revision=self.scope)
        self.assertEqual(grant.runtime_permission_status()['lifecycle'],'CONSUMED')
        self.assertIsNone(grant.runtime_authorize_effect('desktop.click'))
        empty=self.budget.path/'empty';empty.mkdir()
        self.assertEqual(grant.runtime_permission_status(store_root=empty)['binding_status'],'NO_RUNTIME_BINDING')
        self.assertEqual(list(empty.iterdir()),[])

    def receipt(self):
        from backend.safe_tool_contract import PERMISSION_EVIDENCE_SCHEMA,AUTHORITY
        return dict(schema='gg.action-execution-result.v1',profile='READ',result='ACTION_EXECUTED',action_executed=True,
            network='NONE',sudo='NO',model_inference=False,backend='BUILTIN_READ',
            permission_evidence=dict(schema=PERMISSION_EVIDENCE_SCHEMA,status='RECORDED',
                provenance='VALIDATED_SAFE_TOOL_RESPONSE',response_status='PASS',profile='READ',current_authority='NOT_REVALIDATED',
                authority=AUTHORITY,effect_class='READ_ONLY',network_authority='NONE',persistent_write_authority='NONE',backend='BUILTIN_READ'))

    def test_bounded_native_history_is_distinct_from_fresh_binding_and_unknown_receipts(self):
        from backend.workbench_registry import settings_permission_result
        from backend.safe_tool_contract import RESPONSE_BACKENDS
        receipt=self.receipt();backend=next(iter(RESPONSE_BACKENDS))
        receipt['backend']=receipt['permission_evidence']['backend']=backend
        receipt['not_public']='PRIVATE_FIXTURE_BODY'
        projected=settings_permission_result('safe-tools','READ',receipt)
        self.assertEqual(projected['provenance'],'VALIDATED_SAFE_TOOL_RECEIPT')
        self.assertEqual(projected['persistent_write_authority'],'NONE')
        self.assertEqual(projected['current_authority'],'NOT_REVALIDATED')
        self.assertNotIn('PRIVATE_FIXTURE_BODY',json.dumps(projected))
        self.host._record_settings_permission_result('safe-tools','READ',receipt)
        control.TaskLedger(self.ledger.root)
        snapshot=self.refresh()
        self.assertEqual(snapshot['native_binding']['binding_status'],'RESTART_BLOCKED')
        self.assertEqual(snapshot['historical']['status'],'PASS')
        self.assertEqual(snapshot['historical']['action_authority'],'NONE')
        broken=dict(receipt,profile='RUN')
        self.assertEqual(settings_permission_result('safe-tools','READ',broken)['status'],'UNKNOWN')
        self.assertEqual(settings_permission_result('safe-tools','READ',{})['profile'],'UNKNOWN')
        for field in ('request_capture_sha256','target_object_id','task_id','allowed_hosts','grant_sha256','PRIVATE_FIXTURE_BODY'):
            self.assertNotIn(field,json.dumps(snapshot))

    def test_native_desktop_history_requires_exact_validated_public_facts(self):
        from backend.workbench_registry import settings_permission_result
        from backend.desktop_operator import SCHEMA_RESULT
        result=dict(schema=SCHEMA_RESULT,action='SNAPSHOT',ok=True,reason_code='FIXTURE_COMPLETED',
            permission=dict(restriction='HISTORICAL_NOT_REVALIDATED',effect_class='OBSERVATION',
                decision='COMPLETED',task_authorization='NOT_EVALUATED',action_authority='NONE'))
        observed=settings_permission_result('desktop','SNAPSHOT',result)
        self.assertEqual(observed['provenance'],'NATIVE_DESKTOP_RECEIPT')
        self.assertEqual(observed['effect_class'],'OBSERVATION')
        self.assertEqual(observed['current_authority'],'NOT_REVALIDATED')
        self.assertEqual(observed['action_authority'],'NONE')
        self.assertEqual(settings_permission_result('desktop','CLICK',result)['status'],'UNKNOWN')
        result['completion_uncertain']=True
        self.assertEqual(settings_permission_result('desktop','SNAPSHOT',result)['status'],'UNKNOWN')

    def test_native_desktop_publication_retry_records_once_without_replaying_effect(self):
        from backend import desktop_operator
        namespace={}
        poll=methods('backend/chat_surface_host.py','ChatSurfaceHost',('_poll_desktop_operator',),namespace)['_poll_desktop_operator']
        receipt=dict(schema=desktop_operator.SCHEMA_RESULT,action='SNAPSHOT',ok=True,reason_code='FIXTURE_COMPLETED',
            permission=dict(restriction='HISTORICAL_NOT_REVALIDATED',effect_class='OBSERVATION',
                decision='COMPLETED',task_authorization='NOT_EVALUATED',action_authority='NONE'))
        command={'action':'SNAPSHOT'};pending=(command,receipt)
        self.host._desk_pending_result=pending;self.host._desk_job=None;self.host._desk_dispatching=False
        self.host._desk_start=Mock(side_effect=AssertionError('Completed effect must not replay'))
        notices=[];self.host.settingsPermissionChanged.connect(lambda:notices.append(True))
        with patch.object(desktop_operator,'publish_completed_result',side_effect=[OSError('Owned transient publication failure'),None]) as publish,\
             patch.object(desktop_operator,'take_command',return_value=None) as take:
            poll(self.host)
            self.assertIs(self.host._desk_pending_result,pending)
            self.assertFalse(hasattr(self.host,'_settings_permission_history'))
            self.assertFalse(self.host._desk_dispatching)
            poll(self.host)
            self.assertIsNone(self.host._desk_pending_result)
            self.assertEqual(self.host._settings_permission_history['status'],'COMPLETED')
            self.assertEqual(self.host._settings_permission_history['current_authority'],'NOT_REVALIDATED')
            self.assertEqual(notices,[True])
            self.assertEqual(publish.call_count,2)
            self.assertEqual(publish.call_args_list[0].args,pending)
            self.assertEqual(publish.call_args_list[1].args,pending)
            self.assertEqual(take.call_count,0)
            poll(self.host)
            self.assertEqual(take.call_count,1)
            self.assertEqual(notices,[True])
        self.host._desk_start.assert_not_called()

    def test_selected_engine_transport_and_guidance_provenance_never_fill_model_or_active_profile(self):
        omni._context_observations.clear()
        self.host._sessions={'ws.tui.gpt':{'proc':SimpleNamespace(poll=lambda:None)}}
        value=json.loads(self.host.settingsPermissionStatus('FLOW_TUI'))
        self.assertEqual(value['engine']['selected'],'FLOW_TUI')
        self.assertEqual(value['engine']['transport'],'GPT_TUI')
        self.assertEqual(value['engine']['process'],'RUNNING')
        self.assertEqual(value['engine']['guidance']['status'],'UNKNOWN')
        omni._observe_built_context('[PROFILE idekompassen · GG Idékompassen]\n[/PROFILE idekompassen]', 'GPT_TUI','SESSION_DEVELOPER')
        value=json.loads(self.host.settingsPermissionStatus('GPT_TUI'))
        self.assertEqual(value['engine']['guidance']['profiles'],['GG Idékompassen'])
        self.assertEqual(value['engine']['guidance']['status'],'BUILT_NOT_DELIVERY_PROOF')
        for field in ('model','provider','active_turn_profile'):self.assertEqual(value['engine'][field],'UNKNOWN')
        self.assertEqual(json.loads(self.host.settingsPermissionStatus('GROK_TUI'))['engine']['guidance']['status'],'UNKNOWN')
        self.host._flow_ui=SimpleNamespace(_closed=False,_last_raw=json.dumps({'status':'BUDGET_EXPIRED','private':'PRIVATE_FIXTURE_BODY'}))
        self.assertEqual(json.loads(self.host.settingsPermissionStatus('FLOW_TUI'))['flow_last_native_status'],'BUDGET_EXPIRED')
        self.host._flow_ui._closed=True
        self.assertEqual(json.loads(self.host.settingsPermissionStatus('FLOW_TUI'))['flow_last_native_status'],'CLOSED')
        self.host._shutdown_in_progress=True
        with patch.object(grant,'runtime_permission_status',side_effect=AssertionError('closed host must not read store')):
            value=json.loads(self.host.settingsPermissionStatus('GPT_TUI'))
        self.assertEqual(value['native_binding']['binding_status'],'HOST_CLOSED')

    def test_existing_worker_keeps_gui_responsive_coalesces_and_fences_old_context_or_close(self):
        entered=threading.Event();release=threading.Event();calls=[]
        actual=grant.runtime_permission_status
        def delayed():
            calls.append(threading.get_ident())
            if len(calls)==1:
                entered.set();self.assertTrue(release.wait(2))
            return actual()
        with patch.object(grant,'runtime_permission_status',side_effect=delayed):
            start=time.monotonic();self.host.requestSettingsPermissionStatus('GPT_TUI')
            self.assertLess(time.monotonic()-start,.1)
            self.assertTrue(entered.wait(1))
            self.host.requestSettingsPermissionStatus('GROK_TUI')
            self.host.requestSettingsPermissionStatus('FLOW_TUI')
            cached=json.loads(self.host.settingsPermissionStatus('FLOW_TUI'))
            self.assertIsNone(cached['observed_at'])
            self.assertEqual(cached['native_binding']['binding_status'],'UNKNOWN')
            self.host.cancelSettingsPermissionStatus()
            release.set()
            end=time.monotonic()+.1
            while time.monotonic()<end:self.app.processEvents()
            self.assertIsNone(json.loads(self.host.settingsPermissionStatus('FLOW_TUI'))['observed_at'])
            self.assertEqual(len(calls),1,'Replaced requests and cancel must not create filesystem work')
            value=self.refresh('GROK_TUI')
            self.assertEqual(value['engine']['selected'],'GROK_TUI')
            self.assertTrue(all(ident!=threading.get_ident() for ident in calls))
            count=len(calls);end=time.monotonic()+.1
            while time.monotonic()<end:self.app.processEvents()
            self.assertEqual(len(calls),count,'No polling after snapshot')

    def test_observer_capacity_failure_is_unknown_and_does_not_change_native_guard(self):
        # Observer-specific I/O bounds are not new native authorization policy.
        bucket=self.store.objects/self.capture
        for i in range(260):(bucket/('fixture-'+str(i)+'.txt')).write_bytes(b'')
        self.assertEqual(grant.runtime_permission_status()['binding_status'],'UNAVAILABLE')
        self.assertIsNotNone(grant.runtime_authorize_effect('desktop.click'))

    def test_observer_byte_budget_does_not_initialize_or_change_native_record(self):
        path=next((self.store.objects/self.capture).glob('*APPROVED.json'))
        original=path.read_bytes();path.write_bytes(original+b' '*(65537-len(original)))
        self.assertEqual(grant.runtime_permission_status()['binding_status'],'UNAVAILABLE')
        self.assertIsNotNone(grant.runtime_authorize_effect('desktop.click'))

    def test_real_built_context_observes_only_included_known_profiles(self):
        knowledge=self.budget.path/'knowledge';profile=knowledge/'GG-idekompassen';profile.mkdir(parents=True)
        (profile/'README.md').write_text('Owned Idekompass fixture guidance.',encoding='utf-8')
        stubs={
            'backend.system_one_contract':SimpleNamespace(decide_turn=lambda _: {},format_compact=lambda _:''),
            'backend.thought_desk':SimpleNamespace(sit=lambda *a,**k: {},render_research_context=lambda *a,**k:''),
            'backend.long_memory':SimpleNamespace(render=lambda *a,**k:''),
            'backend.blender_reference_workflow':SimpleNamespace(render_context=lambda *a,**k:'')}
        omni._context_observations.clear()
        with patch.dict(sys.modules,stubs):
            context=omni.build_context('Owned query',root=knowledge,max_chars=6000,engine_target='GPT_TUI',context_kind='COMPOSER')
        self.assertIn('[PROFILE idekompassen ·',context)
        record=omni.context_observation('GPT_TUI')
        self.assertEqual(record['kind'],'COMPOSER')
        self.assertEqual(record['profiles'],['GG Idékompassen'])
        self.assertEqual(record['action_authority'],'NONE')
        self.assertNotIn('Owned query',json.dumps(record))
        record['profiles'].append('attempted mutation')
        self.assertEqual(omni.context_observation('GPT_TUI')['profiles'],['GG Idékompassen'])

    def test_real_popup_surface_activity_propagation_refresh_and_plain_user_copy(self):
        engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component=QQmlComponent(engine)
        source='''import QtQuick
import COMPONENTS as GG
Window {id:root;width:800;height:700;visible:true;property int refreshes:0
 GG.SettingsPopup {objectName:"popup";width:760;height:660;page:"ACTIVITY";visible:true
  onPermissionStatusRequested:root.refreshes+=1}
}'''.replace('COMPONENTS',json.dumps((ROOT/'qml/components').as_uri()))
        component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/PermissionFixture.qml')))
        self.assertTrue(component.isReady(),[r.toString() for r in component.errors()])
        window=component.create();self.assertIsNotNone(window)
        try:
            end=time.monotonic()+2
            while time.monotonic()<end:
                self.app.processEvents()
                if window.findChild(QQuickItem,'settingsActivityModule'):break
            popup=window.findChild(QQuickItem,'popup');self.assertIsNotNone(popup)
            module=window.findChild(QQuickItem,'settingsActivityModule');self.assertIsNotNone(module)
            text=module.findChild(QQuickItem,'settingsPermissionCopy');self.assertIsNotNone(text)
            snapshot=self.host.settingsPermissionStatus('GPT_TUI')
            popup.setProperty('permissionStatusJson',snapshot);self.app.processEvents()
            self.assertIn('Vald motor: GPTUI',text.property('text'))
            self.assertIn('Den aktuella åtgärdens rätt är okänd',text.property('text'))
            self.assertNotIn('ELIGIBLE',text.property('text'))
            self.assertNotIn('UNKNOWN',text.property('text'))
            button=module.findChild(QQuickItem,'settingsPermissionRefresh');self.assertIsNotNone(button)
            call=QQmlExpression(qmlContext(button),button,'clicked()');call.evaluate()
            self.assertFalse(call.hasError(),call.error().toString());self.app.processEvents()
            self.assertEqual(window.property('refreshes'),1)
            popup.setProperty('permissionStatusJson','{}');self.app.processEvents()
            self.assertIn('Ingen aktuell ögonblicksbild',text.property('text'))
            # Narrow composition keeps all status text inside the frame.
            popup.setProperty('visualWidth',360);self.app.processEvents()
            self.assertGreaterEqual(module.property('implicitHeight'),text.property('implicitHeight')+60)
            self.assertEqual(window.property('refreshes'),1,'No automatic polling or refresh loop')
        finally:
            window.setVisible(False);window.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            self.app.processEvents()
        self.assertFalse(warnings,warnings)

    def test_actual_main_and_native_completion_hooks_stay_read_only_and_connected(self):
        qml=(ROOT/'qml/Main.qml').read_text(encoding='utf-8')
        self.assertIn('onSettingsOpenChanged: root.refreshSettingsPermissionStatus()',qml)
        self.assertIn('onPermissionStatusRequested: root.refreshSettingsPermissionStatus()',qml)
        self.assertIn('function onSettingsPermissionChanged() { root.pullSettingsPermissionStatus() }',qml)
        activity=(ROOT/'qml/components/SettingsActivityModule.qml').read_text(encoding='utf-8')
        self.assertNotIn('Timer',activity)
        self.assertIn('readonly property bool narrow',activity)
        observed=[]
        native=SimpleNamespace(eligible_tool_finished=lambda *a,**k:None)
        continuity=SimpleNamespace(record_action_completion=lambda *a,**k:None)
        namespace={'QProcess':SimpleNamespace(ExitStatus=object),'action_execution_safe_tool_adapter':native,
                   'action_task_continuity':continuity,'resolve_workspace_context':lambda *a:None}
        fn=methods('main.py','ChatBridge',('_eligible_tool_finished',),namespace)['_eligible_tool_finished']
        receipt=self.receipt()
        bridge=SimpleNamespace(_state={'pending_id':'fixture'},_pending_mandates={'fixture':{'execution_receipt':receipt}},
            _task_ledger=object(),_resident_chat=SimpleNamespace(_surface_host=SimpleNamespace(
                _record_settings_permission_result=lambda *args:observed.append(args))))
        observer=methods('main.py','ChatBridge',('_settings_action_observe',),{})['_settings_action_observe']
        bridge._settings_action_observe=observer.__get__(bridge)
        expect=methods('main.py','ChatBridge',('_settings_action_expect_task',),{})['_settings_action_expect_task']
        bridge._settings_action_expect_task=expect.__get__(bridge)
        fn(bridge,0,None)
        self.assertEqual(len(observed),1)
        self.assertEqual(observed[0],('safe-tools','READ',receipt))
        desk=(ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8')
        self.assertIn('self._record_settings_permission_result("desktop", str(cmd.get("action") or ""), pending[1])',desk)

    def test_actual_main_observer_functions_drive_qt_popup_async_and_close_fence(self):
        installed=(ROOT/'qml/Main.qml').read_text(encoding='utf-8')
        funcs='\n'.join(qml_block(installed,'    function '+name+'(') for name in
            ('settingsPermissionVisible','pullSettingsPermissionStatus','refreshSettingsPermissionStatus'))
        engine=QQmlEngine();engine.rootContext().setContextProperty('statusHost',self.host)
        warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component=QQmlComponent(engine)
        source='''import QtQuick
import COMPONENTS as GG
Window {id:root;width:800;height:700;visible:true
 property var surfaceHost:statusHost;property var workspace:null
 property bool settingsOpen:false;property string engineTarget:"GPT_TUI";property string permissionStatusJson:"{}"
 onSettingsOpenChanged:root.refreshSettingsPermissionStatus()
 FUNCS
 Connections {target:root.surfaceHost;function onSettingsPermissionChanged(){root.pullSettingsPermissionStatus()}}
 GG.SettingsPopup {objectName:"popup";width:760;height:660;page:"ACTIVITY";visible:root.settingsOpen
 permissionStatusJson:root.permissionStatusJson;onPermissionStatusRequested:root.refreshSettingsPermissionStatus()}
}'''.replace('COMPONENTS',json.dumps((ROOT/'qml/components').as_uri())).replace('FUNCS',funcs)
        component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/PermissionMainFixture.qml')))
        self.assertTrue(component.isReady(),[r.toString() for r in component.errors()])
        window=component.create();self.assertIsNotNone(window)
        try:
            window.setProperty('settingsOpen',True)
            end=time.monotonic()+3;copy=None
            while time.monotonic()<end:
                self.app.processEvents();copy=window.findChild(QQuickItem,'settingsPermissionCopy')
                if copy is not None and 'grundkontroll passerad' in copy.property('text'):break
                time.sleep(.002)
            self.assertIsNotNone(copy)
            self.assertIn('grundkontroll passerad',copy.property('text'))
            window.setProperty('settingsOpen',False);self.app.processEvents()
            self.assertEqual(window.property('permissionStatusJson'),'{}')
            self.assertFalse(self.host._settings_permission_open)
        finally:
            window.setVisible(False);window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()
        self.assertFalse(warnings,warnings)

    def test_actual_workspace_deferred_settings_branch_propagates_status_and_refresh(self):
        installed=(ROOT/'qml/components/WorkspaceSurface.qml').read_text(encoding='utf-8')
        branch=qml_block(installed,'            DeferredSurface { property string uiColorScope: "ui.widget.WorkspaceSurface.DeferredSurface.7";')
        properties='\n'.join('property '+kind+' '+name+':'+value for kind,name,value in (
            ('bool','settingsOpen','true'),('bool','keepSettings','true'),('real','chatWidthRatio','.31'),('int','telemetryWidth','168'),
            ('color','accentColor','"#87afd7"'),('var','paletteRoles','({})'),('color','frameBorder','"#6a6a6a"'),
            ('int','frameRadius','4'),('bool','showDemoFixtures','false'),('bool','showProductSourceTabs','false'),
            ('bool','showOpenTabInInput','false'),('bool','showInnerEditorChrome','true'),('string','hostKind','"CODE"'),
            ('string','engineTarget','"GPT_TUI"'),('int','utilityHeight','112'),('bool','desktopShell','false'),
            ('string','permissionStatusJson',json.dumps(self.host.settingsPermissionStatus('GPT_TUI')))))
        signals='signal permissionStatusRequested()\n'+ '\n'.join('signal '+line for line in (
            'chatWidthRatioRequested(real value)','telemetryWidthRequested(int value)','accentColorRequested(color value)',
            'paletteRolesRequested(var value)','frameBorderRequested(color value)','frameRadiusRequested(int value)',
            'demoVisibilityRequested(bool value)','productSourceTabsRequested(bool value)','showOpenTabInInputRequested(bool value)',
            'showInnerEditorChromeRequested(bool value)','engineTargetRequested(string value)','utilityHeightRequested(int value)',
            'desktopShellRequested(bool value)'))
        engine=QQmlEngine();warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component=QQmlComponent(engine)
        source=('import QtQuick\nimport '+json.dumps((ROOT/'qml/components').as_uri())+'\nWindow {id:root;width:800;height:700;visible:true;property int refreshes:0\n'
            +properties+'\n'+signals+'\nonPermissionStatusRequested:root.refreshes+=1\n'
            +'function setHostKind(value){} function spawnHostInstance(){} function closeSettings(){}\n'+branch+'\n}')
        component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/components/PermissionWorkspaceFixture.qml')))
        self.assertTrue(component.isReady(),[r.toString() for r in component.errors()])
        window=component.create();self.assertIsNotNone(window)
        try:
            end=time.monotonic()+3;copy=None
            while time.monotonic()<end:
                self.app.processEvents();copy=window.findChild(QQuickItem,'settingsPermissionCopy')
                if copy is not None:break
                time.sleep(.002)
            self.assertIsNotNone(copy)
            self.assertIn('Vald motor: GPTUI',copy.property('text'))
            button=window.findChild(QQuickItem,'settingsPermissionRefresh');self.assertIsNotNone(button)
            call=QQmlExpression(qmlContext(button),button,'clicked()');call.evaluate()
            self.assertFalse(call.hasError(),call.error().toString());self.app.processEvents()
            self.assertEqual(window.property('refreshes'),1)
        finally:
            window.setVisible(False);window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()
        self.assertFalse(warnings,warnings)


if __name__=='__main__':unittest.main(verbosity=2)
