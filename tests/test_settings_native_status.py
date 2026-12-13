"""Installed-source native producer -> cached host -> real SETTINGS checks.

No provider, real user state, native desktop input, or permission reevaluation
from any status consumer. Run with the repository's installed interpreter.
"""
from __future__ import annotations
import ast
from contextlib import ExitStack
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import MethodType,SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend import action_execution_eligibility as eligibility, action_task_continuity as continuity
from backend import live_mandate_store as store, task_scoped_action_grant as grant
from backend import control_plane_contract as control
from backend.test_artifact_budget import ArtifactBudget
from tests import test_d67_action_execution_eligibility as d67
from tests.test_d67_action_execution_eligibility import fixture,evaluate
from tests.test_live_mandate_store import _pending
from PySide6.QtCore import QObject,Signal,Slot,QUrl,Qt,QCoreApplication,QEvent
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression,qmlContext
from PySide6.QtQuick import QQuickItem


def installed_methods(path,cls,names,namespace):
    tree=ast.parse((ROOT/path).read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    selected=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name in names]
    if len(selected)!=len(names):raise AssertionError(set(names)-{n.name for n in selected})
    module=ast.Module(body=selected,type_ignores=[]);ast.fix_missing_locations(module)
    exec(compile(module,str(ROOT/path),'exec'),namespace)
    return {name:namespace[name] for name in names}


class NativeStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        ns=dict(Slot=Slot,Signal=Signal,Any=object,json=json,time=time,Qt=Qt,GROK_TUI_TERMINAL_ID='ws.tui.grok')
        names=('_settings_native_context','_settings_action_binding','_begin_settings_native_action',
            '_settings_action_context_matches','_expect_settings_native_task',
            '_observe_settings_native_action','_settings_current_native_action','_settings_native_invalidated',
            '_record_settings_flow_detail','_settings_current_flow_model','_settings_launch_guidance',
            '_settings_permission_base','settingsPermissionStatus','_settingsPermissionPrepared','_flow_ui_changed')
        methods=installed_methods('backend/chat_surface_host.py','ChatSurfaceHost',names,ns)
        methods.update(settingsPermissionChanged=Signal(),flowTuiChanged=Signal(str))
        cls.Host=type('OwnedNativeStatus023Host',(QObject,),methods)
        ns=dict(copy=copy,json=json,hashlib=hashlib,Path=Path,PROJECT=ROOT,
            action_task_continuity=continuity,live_mandate_store=store,task_scoped_action_grant=grant,
            _chat_mandate_sha=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest())
        cls.bridge=installed_methods('main.py','ChatBridge',
            ('_settings_action_begin','_settings_action_observe','_settings_action_expect_task','_approve_chat_native_mandate','_submit_eligible_tool','_eligible_tool_finished','_set_bridge_activity'),ns)

    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.budget=self.stack.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.engine=QQmlEngine();self.warnings=[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(r.toString() for r in rows))
        self.components=[];self.objects=[]
        self.root=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:root;width:900;height:760;visible:true
 property string engineTarget:"GPT_TUI";property string activeChatSession:"private-session-a";property string activeTaskId:""
 property bool settingsOpen:true;property var surfaceHost:null
 property var workspace:scene;property string permissionStatusJson:"{}"
 function setBridgeActivity(busy,taskId){root.activeTaskId=busy ? taskId : ""}
 function refreshSettingsPermissionStatus(){if(root.settingsOpen && root.surfaceHost)root.permissionStatusJson=root.surfaceHost.settingsPermissionStatus(root.engineTarget)}
 onActiveTaskIdChanged:root.refreshSettingsPermissionStatus()
 QtObject {id:scene;objectName:"workspaceState";property string currentContextReference:"@current";property string currentObjectId:"ws.file.context-composer"}
 GG.SettingsPopup {objectName:"popup";visualWidth:360;visualHeight:640;page:"ACTIVITY";visible:true
  permissionStatusJson:root.permissionStatusJson}
}''')
        self.host=self.Host();self.host._qml_root=self.root;self.host._sessions={}
        self.root.setProperty('surfaceHost',self.host)
        self.owner=SimpleNamespace(_root=self.root,_mandate_session_id='private-mandate-session',_pending_mandates={},
            _resident_chat=SimpleNamespace(_surface_host=self.host))
        for name,method in self.bridge.items():setattr(self.owner,name,MethodType(method,self.owner))
        self.owner._append=lambda *args:None
        self.owner._live_mandate_store=None
        self.owner._task_ledger=control.TaskLedger(self.budget.path/'ledger')
        self.host.settingsPermissionChanged.connect(self.update_status)
        self.addCleanup(self.cleanup_qt)
        self.update_status()

    def cleanup_qt(self):
        for obj in reversed(self.objects):
            if hasattr(obj,'close'):obj.close()
            obj.deleteLater()
        self.host.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings,self.warnings)

    def qml(self,text):
        component=QQmlComponent(self.engine)
        component.setData(text.encode(),QUrl.fromLocalFile(str(ROOT/'qml/NativeStatusFixture.qml')))
        self.components.append(component)
        self.assertTrue(component.isReady(),[str(e) for e in component.errors()])
        obj=component.create();self.assertIsNotNone(obj,[str(e) for e in component.errors()])
        self.objects.append(obj)
        for _ in range(5):self.app.processEvents()
        return obj

    def update_status(self):
        self.root.setProperty('permissionStatusJson',self.host.settingsPermissionStatus(self.root.property('engineTarget')))
        self.app.processEvents()

    def value(self):
        return json.loads(self.host.settingsPermissionStatus(self.root.property('engineTarget')))

    def text(self):
        self.update_status()
        item=self.root.findChild(QQuickItem,'settingsPermissionCopy')
        self.assertIsNotNone(item)
        return item.property('text')

    def pending(self,*,effect=None):
        from backend.capability_registry import CapabilityRegistry
        seed=json.loads((ROOT/'config/capability-seeds-v1.json').read_text(encoding='utf-8'))
        item=next(copy.deepcopy(v) for v in seed['capabilities'] if v['human_id']=='tool.safe.dispatch')
        # Reuse D67's real intent/evaluation fixture with a native single-record
        # registry. Unrelated legacy infrastructure executables are not copied.
        item.update(source_path='backend/safe_tool_runner.py',relations=[],depends_on=[])
        actual=hashlib.sha256((ROOT/item['source_path']).read_bytes()).hexdigest()
        item['content_sha256']=actual
        registry=CapabilityRegistry.from_data(repo_root=ROOT,project_root=ROOT,
            seed_data=dict(schema=seed['schema'],capabilities=[item]),manifest={'files':{item['manifest_key']:actual}})
        with patch.object(d67,'registry',return_value=registry):native=fixture()
        pending=dict(pending_id='mandate-'+'f'*32,session_id=self.owner._mandate_session_id,
            status='WAITING_APPROVAL',context_reference='@current',workspace_object_id='ws.file.context-composer',
            manifest_sha256=native['manifest_sha'],request_capture_sha256=native['approval_request']['request_capture_sha256'],
            approval_scope_revision=native['approval_request']['approval_scope_revision'],
            user_text='PRIVATE_FIXTURE_ORIGINAL_REQUEST',route_why='Owned native producer test.',
            action_intent=copy.deepcopy(native['intent']),execution_state='UNUSED',
            evaluation_context={'source_envelope':{'ready_core':{'goal':'Owned native producer test.'}}},
            mandate_result=dict(task_id=native['intent']['task_id'],mandate_requirement='EXPLICIT_REQUIRED',
                approval_request=copy.deepcopy(native['approval_request'])))
        if effect:pending['action_intent']['effect_class']=effect
        self.owner._pending_mandates[pending['pending_id']]=pending
        self.owner._settings_action_begin(pending)
        return pending,native

    def assess(self,pending,native,**overrides):
        result=evaluate(native,**overrides)
        self.owner._settings_action_observe(pending,'ASSESSED',result)
        return result

    def native_close_prefix(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        fn=copy.deepcopy(next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_close'))
        end=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='frame')
        fn.body=fn.body[:end]
        module=ast.Module(body=[fn],type_ignores=[]);ast.fix_missing_locations(module)
        ns=dict(Any=object,MiniVt=type('UnusedMiniVt',(),{}),GROK_TUI_TERMINAL_ID='ws.tui.grok')
        exec(compile(module,str(ROOT/'backend/chat_surface_host.py'),'exec'),ns)
        return ns['_close']

    def test_native_read_assessment_reaches_actual_popup_surface_and_has_no_change_right(self):
        pending,native=self.pending();result=self.assess(pending,native)
        self.assertEqual(result['result'],'EXECUTION_ELIGIBLE')
        observed=self.value()['current_action']
        self.assertEqual(observed['read_access'],'ASSESSED_READ_ONLY')
        self.assertEqual(observed['change_access'],'NONE')
        self.assertEqual(observed['action_authority'],'NONE')
        self.assertEqual(observed['operation'],'READ_LOCAL_SOURCE')
        self.assertEqual(observed['profile'],'READ')
        self.assertIn('Åtgärd: läs lokal källa. Verktygsprofil: READ.',self.text())
        self.assertIn('Läsning: endast läsning. Ändringar: ingen.',self.text())
        self.assertIn('bedömd före körning',self.text())
        self.assertIn('inte omprövad av vyn',self.text())

    def test_native_denied_target_and_replay_are_visible_without_execution(self):
        for overrides,reason in ((dict(current_target_object_id='ws.file.other'),'TARGET_CHANGED'),
                                 (dict(replay_state='DISPATCHED'),'REPLAY_BLOCKED')):
            pending,native=self.pending();result=self.assess(pending,native,**overrides)
            self.assertEqual(result['result'],'EXECUTION_BLOCKED')
            self.assertEqual(self.value()['current_action']['reason'],reason)
            self.assertIn('Resultat: avvisad',self.text())
            self.assertEqual(self.value()['current_action']['operation'],'UNKNOWN')
            self.assertIn('Åtgärd: okänd. Verktygsprofil: READ.',self.text())
            self.owner._settings_action_observe(pending,'DENIED')
            self.assertEqual(self.value()['current_action']['reason'],reason)
            self.assertEqual(pending['execution_state'],'UNUSED')

    def test_actual_bridge_observation_is_before_the_native_rejection_branch(self):
        tree=ast.parse((ROOT/'main.py').read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatBridge')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_submit_mandate')
        native_try=next(n for n in method.body if isinstance(n,ast.Try))
        idx=next(i for i,n in enumerate(native_try.body) if isinstance(n,ast.Expr)
            and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute)
            and n.value.func.attr=='_settings_action_observe')
        observe,reject=native_try.body[idx:idx+2]
        self.assertIsInstance(reject,ast.If)
        module=ast.Module(body=[observe,reject],type_ignores=[]);ast.fix_missing_locations(module)
        pending,native=self.pending()
        decision=evaluate(native,replay_state='DISPATCHED')
        with self.assertRaises(RuntimeError):
            exec(compile(module,str(ROOT/'main.py'),'exec'),dict(self=self.owner,pending=pending,execution_eligibility=decision))
        self.assertEqual(self.value()['current_action']['reason'],'REPLAY_BLOCKED')
        self.assertEqual(pending['status'],'BLOCKED_ELIGIBILITY')

    def approve(self,*,persist_failure=False):
        pending,native=self.pending(effect='write')
        pending['local_testnet_plan']='owned-no-execution-plan'
        self.owner._live_mandate_store=store.MandateStore(self.budget.path/'mandates')
        self.owner._live_mandate_store.initialize();store.put_pending(self.owner._live_mandate_store,pending)
        continuity.capture_action_task(self.owner._task_ledger,pending)
        def persist():
            if persist_failure:raise OSError('owned persistence failure')
            continuity.record_action_approval(self.owner._task_ledger,pending)
        self.owner._approve_chat_native_mandate(pending_id=pending['pending_id'],pending=pending,approver_id='human:fixture',
            request=native['approval_request'],action_intent=pending['action_intent'],current_manifest_sha256=native['manifest_sha'],
            context_reference='@current',workspace_object_id=pending['workspace_object_id'],persist_action_approval=persist)
        return pending

    def test_actual_successful_native_approval_and_ledger_persistence_show_only_task_change_scope(self):
        pending=self.approve()
        actual=self.owner._task_ledger.get(continuity.resident_task_id(pending['action_intent']))
        self.assertEqual(actual['status'],'APPROVED')
        self.assertEqual(self.value()['current_action']['scope'],'TASK_SCOPED')
        self.assertEqual(self.value()['current_action']['change_access'],'TASK_SCOPED_AT_APPROVAL')
        self.assertIn('uppgiftens uttryckliga ändringar vid godkännandet',self.text())
        self.assertEqual(self.value()['current_action']['operation'],'UNKNOWN')
        self.assertEqual(self.value()['current_action']['profile'],'UNKNOWN')
        self.assertIn('Åtgärd: okänd. Verktygsprofil: okänd.',self.text())
        self.assertEqual(pending['execution_state'],'UNUSED')

    def test_failed_approval_persistence_never_publishes_success(self):
        with self.assertRaises(OSError):self.approve(persist_failure=True)
        self.assertIsNone(self.value()['current_action'])
        self.assertNotIn('godkännandet sparades',self.text())

    def test_new_task_rejects_late_old_callback_even_when_public_read_facts_match(self):
        first,native=self.pending();self.assess(first,native)
        old=self.owner._settings_status_observer
        second,native=self.pending();self.assess(second,native)
        self.host._observe_settings_native_action(self.owner,first,old[1],'DENIED')
        self.assertEqual(self.value()['current_action']['decision'],'ELIGIBLE')

    def test_session_target_scope_and_context_drift_invalidate_and_do_not_revive(self):
        for kind in ('session','scope','target','context','engine','chat','task'):
            with self.subTest(kind=kind):
                self.root.setProperty('engineTarget','GPT_TUI');self.root.setProperty('activeChatSession','private-session-a')
                self.root.setProperty('activeTaskId','')
                self.root.property('workspace').setProperty('currentObjectId','ws.file.context-composer')
                self.owner._mandate_session_id='private-mandate-session'
                pending,native=self.pending();self.assess(pending,native)
                if kind=='session':self.owner._mandate_session_id='private-other-session'
                elif kind=='scope':pending['approval_scope_revision']='0'*64
                elif kind=='target':pending['action_intent']['target_source_revision']='0'*64
                elif kind=='context':self.root.property('workspace').setProperty('currentObjectId','ws.file.other')
                elif kind=='engine':self.root.setProperty('engineTarget','GROK_TUI')
                elif kind=='chat':self.root.setProperty('activeChatSession','private-session-b')
                else:self.root.setProperty('activeTaskId','private-unrelated-task')
                self.assertIsNone(self.value()['current_action'])
                self.owner._settings_action_observe(pending,'DENIED')
                self.assertIsNone(self.value()['current_action'])

    def test_late_async_native_binding_snapshot_is_fenced_after_context_change(self):
        pending,native=self.pending();self.assess(pending,native)
        self.host._settings_permission_open=True
        self.host._settings_permission_engine='GPT_TUI'
        self.host._settings_permission_requested_context=self.host._settings_native_context()
        self.host._settings_permission_reader=SimpleNamespace(current=lambda generation:True)
        raw=json.dumps(dict(state='READY',catalog=self.value()))
        self.root.setProperty('activeChatSession','private-next-session')
        self.host._settingsPermissionPrepared(1,raw)
        self.assertIsNone(self.value()['current_action'])
        self.assertIsNone(self.host._settings_permission_cached)

    def test_same_context_queued_ready_cannot_resurrect_replaced_or_closed_native_producers(self):
        pending,native=self.pending();self.assess(pending,native)
        old=self.value()
        old['engine']['flow_dispatch']=dict(provenance='NATIVE_DISPATCH_REQUEST',provider='codex',requested_model='old-request',role='worker')
        raw=json.dumps(dict(state='READY',catalog=old))
        self.host._settings_permission_reader=SimpleNamespace(current=lambda generation:True)
        self.host._settings_permission_engine='GPT_TUI'
        self.host._settings_permission_requested_context=self.host._settings_native_context()
        self.host._settings_permission_open=True
        # A new exact pending action may share every visible scene coordinate.
        pending,native=self.pending()
        self.host._settingsPermissionPrepared(1,raw)
        value=self.value()
        self.assertIsNone(value['current_action'])
        self.assertIsNone(value['engine']['flow_dispatch'])
        self.assertEqual(value['native_binding'],old['native_binding'],'Worker owns only the native-binding snapshot')
        self.host._settings_permission_open=False
        self.assess(pending,native)
        proc=SimpleNamespace(poll=lambda:None)
        self.host._gpt_session_id='private-session-a'
        self.host._sessions['ws.tui.gpt']=dict(proc=proc,settings_launch_guidance=dict(
            proc=proc,session='private-session-a',profiles=('GG Idékompassen',)))
        raw=json.dumps(dict(state='READY',catalog=self.value()))
        self.host._settings_permission_open=True
        self.native_close_prefix()(self.host,'ws.tui.gpt')
        self.host._settingsPermissionPrepared(1,raw)
        value=self.value()
        self.assertIsNone(value['current_action'])
        self.assertIsNone(value['engine']['launch_guidance'])
        self.assertIsNone(value['engine']['flow_dispatch'])
        self.assertNotIn('Läsning: endast läsning.',self.text())

    def test_actual_d68_failed_start_clears_activity_before_wrapper_and_keeps_native_failure_visible(self):
        from backend import action_execution_safe_tool_adapter as adapter
        pending,native=self.pending();decision=self.assess(pending,native)
        pending.update(status='APPROVED_VALID',execution_eligibility=decision)
        continuity.capture_action_task(self.owner._task_ledger,pending)
        self.owner._process=None
        seen=[];starts=[]
        class NoStartProcess:
            ProcessChannelMode=SimpleNamespace(SeparateChannels=0)
            def __init__(self,owner):self.finished=SimpleNamespace(connect=lambda callback:None)
            def setProgram(self,value):pass
            def setArguments(self,value):pass
            def setProcessChannelMode(self,value):pass
            def start(self):starts.append('attempted')
            def waitForStarted(self,timeout):return False
            def errorString(self):return 'Owned failed-start fixture'
            def deleteLater(self):pass
        self.root.activeTaskIdChanged.connect(lambda:seen.append(self.root.property('activeTaskId')))
        namespace=self.owner._submit_eligible_tool.__func__.__globals__
        with patch.dict(namespace,dict(action_execution_safe_tool_adapter=adapter,QProcess=NoStartProcess,
                SAFE_TOOL_RUNNER_PATH=ROOT/'backend/safe_tool_runner.py',
                resolve_workspace_context=lambda identity:dict(source_path=native['target_path'],sha256=native['target_sha']))),\
             patch.object(adapter,'private_runtime_root',return_value=self.budget.path):
            self.owner._submit_eligible_tool(pending_id=pending['pending_id'],pending=pending,
                context_reference='@current',workspace_object_id=pending['workspace_object_id'])
        self.assertEqual(starts,['attempted'])
        self.assertEqual(seen,[decision['safe_tool_request']['request_id'],''])
        self.assertTrue(self.root.property('settingsOpen'))
        self.assertEqual(pending['execution_state'],'CONSUMED_START_FAILED')
        self.assertEqual(self.value()['current_action']['reason'],'START_FAILED')
        self.assertIn('verktyget kunde inte starta',self.text())
        self.assertIsNone(self.owner._process)
        self.assertIsNone(self.owner._state)
        self.root.setProperty('activeTaskId','private-unrelated-later-task')
        self.assertIsNone(self.value()['current_action'],'Failed-start exception must not allow later unrelated task selection')

    def test_native_dispatch_start_failure_and_completion_have_separate_phases(self):
        pending,native=self.pending();pending['execution_eligibility']=evaluate(native)
        self.owner._settings_action_expect_task(pending,'private-native-dispatch')
        self.root.setProperty('activeTaskId','private-native-dispatch')
        pending['execution_state']='DISPATCHED';self.owner._settings_action_observe(pending,'DISPATCHED')
        self.assertEqual(self.value()['current_action']['read_access'],'READ_ONLY_AT_ADMISSION')
        self.assertIn('Åtgärd: läs lokal källa. Verktygsprofil: READ.',self.text())
        self.assertIn('vid körstart',self.text())
        pending['execution_state']='CONSUMED_START_FAILED';self.owner._settings_action_observe(pending,'DISPATCHED')
        self.assertEqual(self.value()['current_action']['reason'],'START_FAILED')
        self.assertIn('verktyget kunde inte starta',self.text())
        self.owner._settings_action_expect_task(pending,'')
        self.root.setProperty('activeTaskId','')
        self.owner._settings_action_observe(pending,'COMPLETED')
        self.assertEqual(self.value()['current_action']['phase'],'COMPLETED')
        self.assertEqual(self.value()['current_action']['decision'],'UNKNOWN')
        self.assertEqual(self.value()['current_action']['operation'],'UNKNOWN')
        self.assertEqual(self.value()['current_action']['profile'],'UNKNOWN')
        pending['execution_receipt']=dict(schema='gg.action-execution-result.v1',result='ACTION_EXECUTION_FAILED',action_executed=False)
        self.owner._settings_action_observe(pending,'COMPLETED')
        self.assertEqual(self.value()['current_action']['decision'],'FAILED')
        self.assertIn('slutresultat visar fel',self.text())
        self.assertEqual(self.value()['current_action']['operation'],'UNKNOWN')
        self.assertEqual(self.value()['current_action']['profile'],'UNKNOWN')
        self.assertIsNone(self.value()['historical'])

    def test_completed_operation_requires_native_validated_receipt_and_matching_request(self):
        from backend import safe_tool_contract as contract
        pending,native=self.pending();checked=evaluate(native)
        pending['execution_eligibility']=checked
        request=checked['safe_tool_request']
        tree=ast.parse((ROOT/'backend/safe_tool_runner.py').read_text(encoding='utf-8'))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_response')
        ns=dict(Any=object,contract=contract,PROCESS_OUTPUT_MAX_BYTES=32768,
            _sha256=lambda value:hashlib.sha256(value).hexdigest())
        module=ast.Module(body=[fn],type_ignores=[]);ast.fix_missing_locations(module)
        exec(compile(module,str(ROOT/'backend/safe_tool_runner.py'),'exec'),ns)
        response=ns['_response'](request,status='PASS',output='Owned native result.',backend='IN_PROCESS_TRACKED_READ')
        receipt=dict(schema='gg.action-execution-result.v1',profile='READ',result='ACTION_EXECUTED',action_executed=True,
            network='NONE',sudo='NO',model_inference=False,backend='IN_PROCESS_TRACKED_READ',
            permission_evidence=contract.permission_evidence(response),request_id=request['request_id'],
            eligibility_binding_sha256=checked['eligibility_binding_sha256'],safe_tool_request_sha256=checked['safe_tool_request_sha256'])
        pending['execution_receipt']=receipt
        self.owner._settings_action_observe(pending,'COMPLETED')
        self.assertIn('Åtgärd: läs lokal källa. Verktygsprofil: READ.',self.text())
        receipt['safe_tool_request_sha256']='0'*64
        self.owner._settings_action_observe(pending,'COMPLETED')
        self.assertIn('Åtgärd: okänd. Verktygsprofil: okänd.',self.text())
        receipt['permission_evidence']['profile']='RUN'
        self.owner._settings_action_observe(pending,'COMPLETED')
        self.assertIn('Åtgärd: okänd. Verktygsprofil: okänd.',self.text())
        self.assertNotIn('Verktygsprofil: RUN',self.text())

    def test_getter_projection_and_actual_qml_render_never_evaluate_grant_or_read_files(self):
        pending,native=self.pending();self.assess(pending,native)
        before={str(p.relative_to(self.budget.path)):p.read_bytes() for p in self.budget.path.rglob('*') if p.is_file()}
        self.text()
        with patch.object(grant,'authorize_effect',side_effect=AssertionError('view minted token')),\
             patch.object(grant,'runtime_authorize_effect',side_effect=AssertionError('view evaluated authority')),\
             patch.object(grant,'runtime_permission_status',side_effect=AssertionError('GUI performed native store IO')),\
             patch('builtins.open',side_effect=AssertionError('GUI file read')),\
             patch.object(Path,'read_bytes',side_effect=AssertionError('GUI file read')),\
             patch.object(Path,'read_text',side_effect=AssertionError('GUI file read')):
            self.assertEqual(self.value()['current_action']['profile'],'READ')
            self.assertIn('endast läsning',self.text())
        after={str(p.relative_to(self.budget.path)):p.read_bytes() for p in self.budget.path.rglob('*') if p.is_file()}
        self.assertEqual(before,after)
        raw=json.dumps(self.value())
        for field in ('PRIVATE_FIXTURE','private-session','mandate-',pending['request_capture_sha256'],
                      pending['action_intent']['target_object_id'],'target_source_revision','pending_id','authorization_sha256'):
            self.assertNotIn(field,raw)

    def test_native_terminal_close_clears_current_and_launch_evidence_without_effect(self):
        pending,native=self.pending();self.assess(pending,native)
        # Execute installed close's real prefix through its owner-removal step.
        close=self.native_close_prefix()
        proc=SimpleNamespace(poll=lambda:None)
        self.host._gpt_session_id='private-session-a'
        self.host._sessions['ws.tui.gpt']=dict(proc=proc,settings_launch_guidance=dict(
            proc=proc,session='private-session-a',profiles=('GG Idékompassen',)))
        self.assertIsNotNone(self.value()['engine']['launch_guidance'])
        closing=[]
        self.host.settingsPermissionChanged.connect(lambda:closing.append(self.value()['engine']['launch_guidance']))
        close(self.host,'ws.tui.gpt')
        self.assertIsNone(self.value()['current_action'])
        self.assertNotIn('ws.tui.gpt',self.host._sessions)
        self.assertTrue(closing)
        self.assertTrue(all(value is None for value in closing),'Closing live process must not recreate launch guidance')

    def test_launch_guidance_requires_exact_running_owner_and_session(self):
        proc=SimpleNamespace(poll=lambda:None)
        self.host._gpt_session_id='private-session-a'
        evidence=dict(proc=proc,session='private-session-a',profiles=('GG Idékompassen',))
        self.host._sessions={'ws.tui.gpt':dict(proc=proc,settings_launch_guidance=evidence)}
        self.assertIn('Instruktioner skickade vid denna sessions start: GG Idékompassen',self.text())
        self.assertEqual(self.value()['engine']['active_turn_profile'],'UNKNOWN')
        self.host._settings_permission_engine='GPT_TUI'
        self.host._settings_permission_requested_context=self.host._settings_native_context()
        self.host._settings_permission_cached=json.dumps(self.value())
        self.host._gpt_session_id='private-different-session'
        self.assertIsNone(self.value()['engine']['launch_guidance'])
        self.host._gpt_session_id='private-session-a';proc.poll=lambda:0
        self.assertIsNone(self.value()['engine']['launch_guidance'])
        source=(ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8')
        tree=ast.parse(source);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        launch=ast.get_source_segment(source,next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_start_gpt_tui'))
        self.assertLess(launch.index('_terminal_process('),launch.index('["settings_launch_guidance"]'))
        self.assertIn('instructions,',launch)

    def test_native_flow_expiry_and_closed_connection_reach_actual_settings_copy(self):
        from backend.flow_ui_bridge import FlowUiBridge
        self.root.setProperty('engineTarget','FLOW_TUI')
        bridge=FlowUiBridge(self.host,self.host._flow_ui_changed,factory=lambda:None)
        self.host._flow_ui=bridge
        try:
            raw=bridge._publish(dict(run=dict(id='private-flow-run',state='PAUSED',expires=1),counts={},execution={}))
            self.assertEqual(json.loads(raw)['status'],'BUDGET_EXPIRED')
            self.assertIn('tidsbudgeten är slut',self.text())
            bridge.close()
            self.assertIn('FLOW: stängd',self.text())
            self.assertIsNone(self.value()['engine']['flow_dispatch'])
        finally:bridge.close()

    def test_real_native_flow_conditions_current_attempt_reaches_model_request_copy(self):
        from tests.test_flow_conditions import FlowConditionsTests
        case=FlowConditionsTests('test_actual_ordinary_native_launch_receipt_survives_close_reopen')
        case.setUp()
        try:
            run,identifier=case.new_run()
            case.service.store.control(run,'resume')
            job=case.service.store.claim(run,'owned-native-fixture',1,lease_s=30)[0]
            current=case.service.store.run(run)
            # The existing native test runner returns locally composed events;
            # no provider executable, network or current user state is involved.
            result=case.pool.submit(case.service.runtime._execute,job,current).result(timeout=5)
            self.assertTrue(result['ok'],result)
            detail=case.service.detail(identifier)
            self.root.setProperty('engineTarget','FLOW_TUI')
            summary=dict(run=dict(id=run,generation=current['generation'],state='RUNNING'),
                jobs=[dict(id=identifier,state='RUNNING',attempts=job['attempts'])])
            self.host._flow_ui=SimpleNamespace(_closed=False,_last_raw=json.dumps(summary))
            self.host._record_settings_flow_detail(identifier,json.dumps(detail))
            model=self.value()['engine']['flow_dispatch']
            self.assertEqual(model['provider'],'codex')
            self.assertEqual(model['requested_model'],'fixture-model')
            self.assertEqual(model['actual_model'],'UNKNOWN')
            self.assertIn('Begärd modell; faktiskt modellval okänt',self.text())
            self.host._settings_permission_engine='FLOW_TUI'
            self.host._settings_permission_requested_context=self.host._settings_native_context()
            self.host._settings_permission_cached=json.dumps(self.value())
            summary['jobs'][0]['attempts']+=1
            self.host._flow_ui._last_raw=json.dumps(summary)
            self.assertIsNone(self.value()['engine']['flow_dispatch'])
            self.assertNotIn('fixture-model',self.text())
        finally:case.doCleanups()

    def test_compiled_installed_main_and_narrow_status_text_geometry(self):
        component=QQmlComponent(self.engine)
        component.setData((ROOT/'qml/Main.qml').read_bytes(),QUrl.fromLocalFile(str(ROOT/'qml/Main.qml')))
        self.components.append(component)
        self.assertTrue(component.isReady(),[str(e) for e in component.errors()])
        pending,native=self.pending();self.assess(pending,native)
        self.text()
        module=self.root.findChild(QQuickItem,'settingsActivityModule')
        text=module.findChild(QQuickItem,'settingsPermissionCopy')
        self.assertGreaterEqual(module.property('implicitHeight'),text.property('implicitHeight')+60)
        self.assertLessEqual(text.property('paintedWidth'),text.width()+1)


if __name__=='__main__':unittest.main(verbosity=2)
