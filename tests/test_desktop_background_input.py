"""Actual GG palette and ordinary Qt controls while another app owns focus."""
from __future__ import annotations
import ast,contextlib,json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
from PySide6.QtCore import QObject,QTimer,QUrl,Qt,QEvent,QCoreApplication
from shiboken6 import delete,isValid
from PySide6.QtGui import QGuiApplication,QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from backend.qml_root_reference import MainRootReference,install_main_root_reference
from backend.test_artifact_budget import ArtifactBudget
from backend import desktop_operator as operator
ROOT=(Path(os.environ['GG_DESKTOP_INPUT_APP_ROOT']) if 'GG_DESKTOP_INPUT_APP_ROOT' in os.environ
      else next(p for p in Path(__file__).resolve().parents if (p/'qml/components/CommandPalette.qml').is_file()))
SOURCE=Path(os.environ.get('GG_DESKTOP_INPUT_SOURCE',ROOT/'backend/chat_surface_host.py'))
tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
original=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
definition=ast.parse('class Host(QObject):\n pass\n').body[0]
definition.body=[n for n in original.body if isinstance(n,ast.FunctionDef) and n.name.startswith('_desk_')]
definition.body.insert(0,ast.parse('_qml_root=MainRootReference()').body[0])
scope=dict(QObject=QObject,MainRootReference=MainRootReference,Path=Path,json=json,os=os,time=time,Any=object)
exec(compile(ast.fix_missing_locations(ast.Module(body=[definition],type_ignores=[])),str(SOURCE),'exec'),scope)
Host=scope['Host']
# Reuse the existing receipt-presentation fixture; it grants no authority.
from tests.test_desktop_dialog_operator import Host as ReceiptHost
from backend import desktop_operator as operator
Host._record_settings_permission_result=ReceiptHost._record_settings_permission_result

class MainBackgroundKeysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
    def setUp(self):
        self.phase("setUp")
        self.resources=contextlib.ExitStack();self.addCleanup(self.resources.close)
        self.budget=self.resources.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.engine=QQmlApplicationEngine();warnings=[]
        self.engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        qml='import QtQuick\nimport QtQuick.Controls\nimport "%s" as GG\nApplicationWindow {\n id:root; width:900;height:700;visible:true\n property int dismissed:0;property int bubbled:0;property string selected:"";property bool closeOnExecute:false;property int executions:0\n property real deskX:0;property real deskY:0;property string deskShape:"default";property bool deskFromChrome:false\n Item {objectName:"deskAgentCursor";width:8;height:8}\n GG.CommandPalette {id:palette;objectName:"actualPalette";anchors.fill:parent;visible:false\n  commands:[{id:"first",label:"First"},{id:"second",label:"Second"}]\n  onDismissed:{root.dismissed++;visible=false}\n  onCommandRequested:function(commandId){root.selected=commandId;root.executions++;if(root.closeOnExecute)visible=false}}\n ComboBox {objectName:"ordinaryCombo";x:20;y:620;width:200;model:["one","two","three"];property bool popupOpen:popup.visible}\n FocusScope {id:scope;objectName:"bubbleScope";x:250;y:620;width:200;height:40\n  Keys.onPressed:function(event){if(event.key===Qt.Key_Escape){root.bubbled++;event.accepted=true}}\n  TextField {objectName:"bubbleField";anchors.fill:parent;focus:true}}\n TextField {objectName:"privateField";x:480;y:620;width:150;echoMode:TextInput.Password}\n Item {objectName:"webPane";x:650;y:620;width:100;height:40;property int keyCount:0\n  Keys.onPressed:function(event){keyCount++;event.accepted=true}}\n Window {id:named;objectName:"namedInputWindow";title:"Owned named input";flags:Qt.Dialog;visible:false;width:300;height:150\n  TextField {objectName:"namedInputField";anchors.centerIn:parent;width:200;focus:true\n   Keys.onPressed:function(event){if(event.key===Qt.Key_Return){named.close();event.accepted=true}}}}\n}\n' % (ROOT/'qml/components').as_uri()
        path=self.budget.path/'main.qml';path.write_text(qml,encoding='utf-8')
        self.phase("engine.load.before")
        self.engine.load(QUrl.fromLocalFile(str(path)));self.phase("engine.load.after");self.assertTrue(self.engine.rootObjects(),'\n'.join(warnings[-8:]))
        self.main=self.engine.rootObjects()[0];self.app._gg_qml_engine=self.engine
        self.anchor=install_main_root_reference(self.app,self.engine,self.main)
        self.host=Host();self.host._qml_root=self.main;self.host._external_embed=None
        self.host._desk_job=None;self.host._desk_dispatching=False;self.host._desk_observation_seq=1
        self.host._desk_timer=QTimer(self.host);self.host._desk_timer.setInterval(16)
        self.host._desk_timer.timeout.connect(self.host._desk_tick)
        self.host._gpt_tui_busy=lambda:False;self.host._tui_hole=lambda:None
        self.host.walletCaptureToken=lambda:0;self.host.walletCaptureAllowed=lambda token:token==0
        self.host._desk_payment_target=lambda command,previous=None:None
        self.operator_root=self.budget.path/'operator';self.operator_root.mkdir()
        self.resources.enter_context(patch.object(operator,'ROOT',self.operator_root))
        self.main.findChild(QObject,'actualPalette').setProperty('visible',True)
        self.other=QWindow();self.other.resize(100,100);self.other.show()
        self.addCleanup(self.close_scene)
        QTest.qWait(40);self.other.requestActivate();QTest.qWait(25)
        self.assertFalse(self.main.isActive());self.assertIsNone(self.main.activeFocusItem())
    def phase(self,name):
        if os.environ.get('GG_DESKTOP_INPUT_PHASES')=='1':
            print("PHASE "+self._testMethodName+" "+name,file=sys.stderr,flush=True)
    def close_scene(self):
        self.phase("close.before")
        self.other.close();self.other.deleteLater()
        timer=self.host._desk_timer;timer.stop();timer.timeout.disconnect(self.host._desk_tick)
        self.host._desk_release_dialog()
        # Match startup.run_event_loop: release QML while its Python bridges live.
        self.assertTrue(isValid(self.host));delete(self.engine)
        self.assertFalse(isValid(self.engine));self.phase("engine.deleted.host.alive")
        self.host._desk_job=None
        self.host._desk_scoped_local_refs=();self.host._desk_local_scene_cache=()
        getattr(self.host,'_desk_dialog_lifetimes',{}).clear()
        self.host._qml_root=None
        delete(self.host)
        self.assertFalse(isValid(self.host));self.assertFalse(isValid(timer))
        self.assertEqual(self.host._qml_root_main_reference,(None,None))
        del self.app._gg_main_root_anchor;del self.app._gg_qml_engine
        delete(self.anchor);QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.assertFalse(isValid(self.anchor));self.assertFalse(isValid(self.other))
        self.budget.check_budget();self.phase("close.after")
    def key(self,text,title=''):
        cmd=operator.validate_command(dict(schema=operator.SCHEMA_WINDOW_COMMAND if title else operator.SCHEMA_COMMAND,
            command_id='deskop-main-background-owned',action='KEY',text=text,window_title=title))
        for name in (operator.ACTIVE_NAME,operator.RESULT_NAME):(self.operator_root/name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(cmd))
        try:self.host._desk_start(cmd)
        except Exception as error:self.host._desk_finish(cmd,ok=False,**self.host._desk_failure_fields(error,'COMMAND_START'))
        deadline=time.monotonic()+6
        while self.host._desk_job is not None and time.monotonic()<deadline:QTest.qWait(16)
        self.assertIsNone(self.host._desk_job);QTest.qWait(15)
        result=json.loads((self.operator_root/operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertTrue(self.other.isActive());self.assertIs(QGuiApplication.focusWindow(),self.other)
        self.assertFalse(self.main.isActive())
        return result
    def type_text(self,text):
        from PySide6.QtCore import QPointF
        field=self.main.findChild(QQuickItem,'commandPaletteField')
        point=field.mapToItem(self.main.contentItem(),QPointF(field.width()/2,field.height()/2))
        cmd=operator.validate_command(dict(schema=operator.SCHEMA_COMMAND,command_id='deskop-main-background-type',
            action='TYPE',text=text,x=round(point.x()),y=round(point.y())))
        for name in (operator.ACTIVE_NAME,operator.RESULT_NAME):(self.operator_root/name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(cmd))
        self.host._desk_start(cmd);deadline=time.monotonic()+6
        while self.host._desk_job is not None and time.monotonic()<deadline:QTest.qWait(16)
        self.assertIsNone(self.host._desk_job)
        self.assertTrue(self.other.isActive());self.assertIs(QGuiApplication.focusWindow(),self.other)
        return json.loads((self.operator_root/operator.RESULT_NAME).read_text(encoding='utf-8'))
    def test_actual_palette_escape_dismisses_without_changing_foreground(self):
        before=QGuiApplication.keyboardModifiers()
        result=self.key('Escape')
        self.assertTrue(result['ok'],result['reason_code'])
        self.assertEqual(self.main.property('dismissed'),1)
        self.assertFalse(self.main.findChild(QObject,'actualPalette').property('visible'))
        self.assertEqual(QGuiApplication.keyboardModifiers(),before)
    def test_actual_palette_arrows_and_enter_select_second_command(self):
        self.assertTrue(self.key('ArrowDown')['ok'])
        self.main.setProperty('closeOnExecute',True)
        self.assertTrue(self.key('Enter')['ok'])
        self.assertEqual(self.main.property('selected'),'second')
        self.assertEqual(self.main.property('executions'),1)
        self.assertFalse(self.main.findChild(QObject,'actualPalette').property('visible'))
    def test_ordinary_combobox_and_parent_bubble_use_only_local_chain(self):
        self.main.findChild(QObject,'actualPalette').setProperty('visible',False)
        combo=self.main.findChild(QQuickItem,'ordinaryCombo');combo.forceActiveFocus()
        self.assertTrue(self.key('ArrowDown')['ok'])
        self.assertEqual(combo.property('currentIndex'),1)
        bubble=self.main.findChild(QQuickItem,'bubbleField');bubble.forceActiveFocus()
        self.assertTrue(self.key('Escape')['ok'])
        self.assertEqual(self.main.property('bubbled'),1)
    def test_open_combobox_popup_navigation_keeps_other_window_active(self):
        self.main.findChild(QObject,'actualPalette').setProperty('visible',False)
        combo=self.main.findChild(QQuickItem,'ordinaryCombo');combo.forceActiveFocus()
        self.assertTrue(self.key('Space')['ok']);self.assertTrue(combo.property('popupOpen'))
        self.assertTrue(self.key('ArrowDown')['ok']);self.assertTrue(self.key('Enter')['ok'])
        self.assertEqual(combo.property('currentIndex'),1);self.assertFalse(combo.property('popupOpen'))
    def test_sensitive_guard_and_foreign_reparent_stop_input(self):
        self.host.walletCaptureToken=lambda:-1
        self.assertEqual(self.key('Escape')['reason_code'],'SENSITIVE_UI_ACTIVE')
        self.assertEqual(self.main.property('dismissed'),0)
        self.host.walletCaptureToken=lambda:0
        original=self.host._desk_scoped_local_chain;field=self.main.findChild(QQuickItem,'commandPaletteField')
        parent=field.parentItem()
        def drift(window,**kwargs):
            chain=original(window,**kwargs);field.setParentItem(None);return chain
        try:
            with patch.object(self.host,'_desk_scoped_local_chain',side_effect=drift):
                self.assertEqual(self.key('Escape')['reason_code'],'DESKTOP_INPUT_TARGET_INVALID')
            self.assertEqual(self.main.property('dismissed'),0)
        finally:field.setParentItem(parent)
    def test_password_and_sensitive_ancestor_are_not_keyboard_targets(self):
        self.main.findChild(QObject,'actualPalette').setProperty('visible',False)
        field=self.main.findChild(QQuickItem,'privateField');field.forceActiveFocus()
        self.assertEqual(self.key('Space')['reason_code'],'SENSITIVE_UI_ACTIVE')
        self.assertEqual(field.property('text'),'')
        field=self.main.findChild(QQuickItem,'bubbleField');field.forceActiveFocus()
        parent=field.parentItem();parent.setProperty('privateSensitive',True)
        self.assertEqual(self.key('Space')['reason_code'],'SENSITIVE_UI_ACTIVE')
        self.assertEqual(field.property('text'),'')
    def test_web_and_heavy_ancestors_are_not_keyboard_targets(self):
        self.main.findChild(QObject,'actualPalette').setProperty('visible',False)
        heavy=self.main.findChild(QQuickItem,'webPane');heavy.forceActiveFocus()
        self.assertEqual(self.key('Space')['reason_code'],'DESKTOP_INPUT_TARGET_INVALID')
        self.assertEqual(heavy.property('keyCount'),0)
        field=self.main.findChild(QQuickItem,'bubbleField');parent=field.parentItem()
        parent.setObjectName('workspaceCodeEditor');field.forceActiveFocus()
        self.assertEqual(self.key('Space')['reason_code'],'DESKTOP_INPUT_TARGET_INVALID')
        self.assertEqual(field.property('text'),'')
        class WebViewProbe(QQuickItem):
            def __init__(self):super().__init__();self.keys=0
            def keyPressEvent(self,event):self.keys+=1;event.accept()
        web=WebViewProbe();web.setParentItem(self.main.contentItem());web.setWidth(100);web.setHeight(30);web.forceActiveFocus()
        self.assertEqual(self.key('Space')['reason_code'],'DESKTOP_INPUT_TARGET_INVALID');self.assertEqual(web.keys,0)
        web.setParentItem(None);web.deleteLater()
    def test_named_plain_input_works_and_close_does_not_deliver_to_replacement(self):
        named=self.main.findChild(QWindow,'namedInputWindow');named.show();QTest.qWait(15)
        self.other.requestActivate();QTest.qWait(20)
        self.assertTrue(self.key('Space','Owned named input')['ok'])
        field=named.findChild(QObject,'namedInputField');self.assertEqual(field.property('text'),' ')
        self.assertTrue(self.key('Enter','Owned named input')['ok']);self.assertFalse(named.isVisible())
        self.assertEqual(self.main.property('dismissed'),0)
    def test_background_type_completes_without_changing_foreground(self):
        result=self.type_text('alpha');self.assertTrue(result['ok'],result['reason_code'])
        self.assertEqual(self.main.findChild(QObject,'actualPalette').property('query'),'alpha')
    def test_later_native_char_cannot_take_over_bound_Qt_type_job(self):
        from types import SimpleNamespace
        native=[];enabled=[False]
        self.host._external_embed=SimpleNamespace(click=lambda *args:False,char=lambda ch:native.append(ch) or enabled[0])
        original=self.host._desk_send_char
        def drift(ch,**kwargs):
            original(ch,**kwargs)
            if ch=='a':
                enabled[0]=True;self.main.findChild(QQuickItem,'ordinaryCombo').forceActiveFocus()
        with patch.object(self.host,'_desk_send_char',side_effect=drift):result=self.type_text('abc')
        self.assertEqual(result['reason_code'],'DESKTOP_INPUT_TARGET_INVALID')
        self.assertEqual(self.main.findChild(QObject,'actualPalette').property('query'),'a')
        self.assertEqual(native,['a'])
    def test_scoped_budget_and_bound_window_guard_stop_before_input(self):
        with patch.object(time,'monotonic',side_effect=[0.0,0.201]):
            with self.assertRaisesRegex(RuntimeError,'DESKTOP_OBSERVATION_LIMIT'):
                self.host._desk_scoped_local_chain(self.main)
        with self.assertRaisesRegex(RuntimeError,'DESKTOP_INPUT_TARGET_INVALID'):
            self.host._desk_scoped_local_key(self.other,Qt.Key_Escape,Qt.NoModifier,'')
        self.assertTrue(self.other.isActive());self.assertEqual(self.main.property('dismissed'),0)
    @unittest.skipUnless(os.name=='nt','Existing Windows native priority')
    def test_native_embed_early_priority_remains(self):
        from types import SimpleNamespace
        calls=[];self.host._external_embed=SimpleNamespace(key=lambda key:calls.append(key) or True,char=lambda ch:calls.append(ch) or True)
        self.assertTrue(self.key('Escape')['ok']);self.assertEqual(calls,['Escape'])
        self.host._desk_send_char('x');self.assertEqual(calls,['Escape','x'])
        self.assertEqual(self.main.property('dismissed'),0)
