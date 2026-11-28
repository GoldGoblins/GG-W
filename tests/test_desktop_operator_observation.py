"""Owned semantic traversal and offscreen Qt; no application or live state."""
from __future__ import annotations

import ast
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

from backend import desktop_operator as operator, sensitive_ui_guard
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
METHODS = {
    '_poll_desktop_operator', '_desk_finish', '_desk_tick', '_desk_tick_unchecked', '_desk_class_name',
    '_desk_is_web_surface', '_desk_item_name', '_desk_is_heavy_surface',
    '_desk_child_items', '_desk_loader_item', '_desk_walk_visible',
    '_desk_visible_items', '_desk_item_label', '_desk_item_shown',
    '_desk_list_names', '_desk_list_names_unchecked', '_desk_find', '_desk_point',
    '_desk_plain_echo', '_desk_rejection_text', '_desk_payment_reject', '_desk_payment_hit',
    '_desk_payment_target', '_desk_start', '_desk_send_click', '_desk_send_char',
}
tree = ast.parse((PROJECT / 'backend/chat_surface_host.py').read_text(encoding='utf-8'))
source = next(node for node in tree.body if isinstance(node, ast.ClassDef)
              and node.name == 'ChatSurfaceHost')
definition = ast.parse('class ObservationHost:\n    pass\n').body[0]
definition.body = [node for node in source.body if isinstance(node, ast.FunctionDef)
                   and node.name in METHODS]
scope = {'time': time, 'json': json, 'os': os, 'Any': Any}
exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])),
             '<production desktop observation>', 'exec'), scope)
ObservationHost = scope['ObservationHost']


class Item:
    def __init__(self, name='', *, parent=None, **properties):
        self.name, self.parent = name, parent
        self.properties = dict(visible=True, width=20, height=20, **properties)
        self.children = []
        self.visits = 0
    def objectName(self): return self.name
    def property(self, key): return self.properties.get(key)
    def parentItem(self): return self.parent
    def childItems(self):
        self.visits += 1
        return self.children


def host(root=None):
    value = ObservationHost()
    value._qml_root = root
    value._desk_content_item = lambda: root
    value._desk_point = lambda item: (10, 10)
    value.walletCaptureToken = lambda: 0
    value.walletCaptureAllowed = lambda token: token == 0
    value._desk_job = None
    value._desk_dispatching = False
    value._desk_observation_seq = 1
    value._gpt_tui_busy = lambda: False
    value._desk_timer = SimpleNamespace(stopped=0)
    def stop(): value._desk_timer.stopped += 1
    value._desk_timer.stop = stop
    return value


class DesktopObservationTests(unittest.TestCase):
    @contextmanager
    def scratch(self):
        with tempfile.TemporaryDirectory(prefix='gg-desk-observation-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget, \
                    patch.object(operator, 'ROOT', budget.path / 'operator'), \
                    patch.object(sensitive_ui_guard, 'active', return_value=False):
                yield budget.path
                budget.check_budget()

    def command(self, suffix=''):
        return operator.validate_command(dict(schema=operator.SCHEMA_COMMAND,
            command_id='deskop-public-fixture' + suffix, action='FIND', text='terminal'))

    def test_overlapping_roots_and_unnamed_cycles_are_visited_once(self):
        root, workspace, unnamed = Item(), Item(), Item()
        input_item = Item('terminalCommandInput')
        root.properties['workspace'] = workspace
        root.children = [workspace, unnamed]
        workspace.children = [unnamed, input_item]
        unnamed.children = [workspace, unnamed]
        value = host(root)
        self.assertIs(value._desk_find('terminalCommandInput'), input_item)
        self.assertEqual([root.visits, workspace.visits, unnamed.visits], [1, 1, 1])

    def test_all_node_limit_covers_unnamed_nodes(self):
        root = Item()
        # Every child has two descendants, so the all-node cap (rather than
        # the immediate-child cap or named-result cap) ends this traversal.
        root.children = [Item() for _ in range(800)]
        for item in root.children:
            item.children = [Item(), Item()]
        with self.assertRaisesRegex(RuntimeError, 'OBSERVATION_LIMIT'):
            host(root)._desk_visible_items()

    def test_visible_network_popup_precedes_saturated_background(self):
        for popup_name, control_name in (('protocolConnectionPopup', 'connectionHostReview'),
                                         ('protocolPaymentPopup', 'protocolPaymentBatchFile')):
            with self.subTest(popup=popup_name):
                root, workspace = Item(), Item()
                root.properties['workspace'] = workspace
                workspace.children = [Item('background-' + str(i)) for i in range(220)]
                popup = Item(popup_name)
                control = Item(control_name, parent=popup)
                popup.children = [control]
                root.children = [workspace, popup]
                value = host(root)
                self.assertIs(value._desk_find(control_name), control)
                self.assertLessEqual(len(value._desk_visible_items()), 200)
                popup.properties['visible'] = False
                self.assertIsNone(value._desk_find(control_name))

    def test_payment_popup_and_dag_chrome_precede_opaque_dense_graph(self):
        root, crypto = Item(), Item('workspaceCryptoPane')
        graph = Item('dagBlockRelationsGraph')
        graph.children = [Item('relationBlock', text=str(i)) for i in range(128)]
        button = Item('dagNewTestPayment')
        crypto.children = [graph, button]
        payment = Item('localTestnetPaymentPopup')
        field = Item('testPaymentRecipient', parent=payment)
        payment.children = [field]
        root.children = [crypto] + [Item('background-' + str(i)) for i in range(220)] + [payment]
        value = host(root)
        self.assertIs(value._desk_find('testPaymentRecipient'), field)
        self.assertIs(value._desk_find('dagNewTestPayment'), button)
        self.assertEqual(graph.visits, 0)
        self.assertLessEqual(len(value._desk_visible_items()), 200)

    def test_real_crypto_dense_docked_drawer_and_scoped_busy_input(self):
        # Only production operator methods are compiled. The actual Crypto
        # component tree receives public in-memory fixtures; no host startup,
        # approval store, profile, SDK, node, network or user window is opened.
        script = r'''
import json,time
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from PySide6.QtCore import QObject,Qt,QUrl,Signal,Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow,QQuickItem
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from backend import task_scoped_action_grant as grants
from tests.test_desktop_operator_observation import ObservationHost

app=QApplication([])
rows=[dict(hash=format(i+1,'064x'),parent_hash=format(i,'064x') if i else '',height=i,
           proposer_index=i%4,transaction_count=0) for i in range(128)]
source=dict(handle='fixture-local-node-a',label='Local test node A',available=True,
            stale=False,historical=False,owned_testnet=True,node_role='VALIDATOR',environment='TESTNET')
state={'assets':[], 'local_node_sources':dict(selection='EXPLICIT',state='READY',view_available=True,
       automatic_testnet=True,selected_handle=source['handle'],selected_source=source,sources=[source]),
       'parallel_dag':{'mode':'FINANCIAL_SDK_CERTIFIED_VIEW','node_ready':True,
       'block_graph':{'topology':'CHAIN','blocks':rows},
       'observation':dict(source='LOCAL_CLI',source_handle=source['handle'],node_label=source['label'],
                          read_only=True,owned_testnet=True,stale=False,historical=False)}}
sender='0x'+'a'*64;recipient='0x'+'b'*64
class Probe(QObject):
 omniStatusUpdated=Signal(str)
 localTestnetUpdated=Signal(str)
 def __init__(self):
  super().__init__();self.calls=[];self.results=[];self._desk_job=None;self._external_embed=None
  self.cancel_keys=[];self.reset_phases=[]
  self._desk_observation_seq=0;self.current=(0,0);self.capture_token=0;self.recipient_checks=0
  self.payment=dict(available=True,historical=False,phase='',accounts=[dict(index=0,
      sender=sender,available=True,producer_slots=[0],label='Public fixture')])
  self._desk_timer=SimpleNamespace(start=lambda:None,stop=lambda:None,setInterval=lambda n:None)
 def walletCaptureToken(self):return self.capture_token
 def walletCaptureAllowed(self,token):return token==0
 def _gpt_tui_busy(self):return True
 def _desk_window(self):return self._qml_root
 def _desk_content_item(self):return self._qml_root.contentItem()
 def _desk_current_cursor(self):return self.current
 def _desk_set_cursor(self,x,y,shape):
  self.current=(x,y);self._qml_root.setProperty('deskX',x);self._qml_root.setProperty('deskY',y)
 def _desk_finish(self,cmd,**result):self.results.append(result);self._desk_job=None
 @Slot(result=str)
 def explorerStatus(self):return '{}'
 @Slot(result=str)
 def omniStatus(self):return json.dumps(state)
 @Slot(result=str)
 def localTestnetPaymentStatus(self):return json.dumps(self.payment)
 @Slot(str,result=str)
 def localTestnetRecipientCheck(self,raw):
  self.recipient_checks+=1
  fields=json.loads(raw);self.payment['recipient_check']=dict(address=fields['recipient'],
       index=fields['index'],exists=True,state='EXISTS',verified_at=time.time(),expires_at=time.time()+60)
  return json.dumps(self.payment)
 @Slot(str,result=str)
 def localTestnetPaymentReview(self,raw):
  draft=dict(json.loads(raw),sender=sender,max_fee_atomic='516')
  self.calls.append('review');self.payment.update(phase='REVIEW',draft=draft,can_confirm=True,review_key='fixture-only')
  return json.dumps(self.payment)
 @Slot(str,result=str)
 def localTestnetPaymentConfirm(self,key):
  self.calls.append('confirm');return json.dumps(self.payment)
 @Slot(str,result=str)
 def localTestnetPaymentCancelReview(self,key):
  self.calls.append('cancel');self.cancel_keys.append(key)
  self.payment.pop('draft',None)
  self.payment.update(phase='',review_key='',can_confirm=False,can_new=False)
  return json.dumps(self.payment)
 @Slot(result=str)
 def localTestnetPaymentReset(self):
  self.calls.append('reset');self.reset_phases.append(self.payment['phase'])
  self.payment.pop('draft',None)
  self.payment.update(phase='',review_key='',can_confirm=False,can_new=False,requires_resolution=False)
  return json.dumps(self.payment)
for method in ObservationHost.__dict__:
 if method.startswith('_desk_') and method not in Probe.__dict__:
  setattr(Probe,method,getattr(ObservationHost,method))
probe=Probe();engine=QQmlApplicationEngine();warnings=[]
engine.warnings.connect(lambda items:warnings.extend(row.toString() for row in items))
engine.rootContext().setContextProperty('operatorFixture',probe)
engine.loadData(b"""import QtQuick
import QtQuick.Controls
import "components"
ApplicationWindow {
 id:fixtureWindow;property real deskX:0;property real deskY:0
 width:1900;height:1050;visible:true
 CryptoSurface {anchors.fill:parent;surfaceHost:operatorFixture;page:"OMNI"}
 WebAgentCursor {objectName:"fixtureDesktopCursor";z:10001;shape:"pointer";x:fixtureWindow.deskX-hotX;y:fixtureWindow.deskY-hotY}
 TextField {objectName:"fixtureChatInput";x:5;y:5;width:120;height:26;z:20000}
}""",QUrl(Path.cwd().as_uri()+'/qml/desktop-crypto-operator-fixture.qml'))
roots=engine.rootObjects();assert roots,warnings
window=roots[0];probe._qml_root=window
destroyed=[];window.destroyed.connect(lambda:destroyed.append('window'))
omni=window.findChild(QObject,'omniHub');assert omni is not None
omni.setProperty('page','DAG');QTest.qWait(90)
dashboard=window.findChild(QQuickItem,'parallelDagDashboard');assert dashboard is not None
assert dashboard.property('sourcePickerVisible') is True and dashboard.property('observerReadOnly') is True
assert window.findChild(QQuickItem,'dagSourceBar').property('height')==38
assert 'Local test node A' in window.findChild(QQuickItem,'dagObservationSourcePicker').property('displayText')
graph=window.findChild(QQuickItem,'dagBlockRelationsGraph');assert graph.property('shownCount')==128,graph.property('shownCount')
retained=[app,probe,engine,roots,window,omni,dashboard,graph]
assert len(probe._desk_visible_items())<=200
assert probe._desk_find('dagDetails') is not None
assert probe._desk_find('relationBlock') is None
def auth(action,**changes):
 value=dict(schema=grants.AUTHORIZATION_SCHEMA,authority=grants.ACTION_AUTHORITY,
     general_action_authority=grants.GENERAL_ACTION_AUTHORITY,action_authority=grants.ACTION_AUTHORITY,
     scope_authority=grants.SCOPE_AUTHORITY,grant_status='ACTIVE',task_id='task-public-fixture',
     pending_id='pending-public-fixture',grant_sha256='1'*64,effect='desktop.'+action.lower(),
     target_object_id='local.dagoblin.gui_full_cli_payment_plan',target_source_revision='2'*64)
 value.update(changes);value['authorization_sha256']=grants._sha(value)
 return grants.validate_authorization(value)
live={'value':None}
def command(action,name='',text='',**changes):
 value=dict(action=action,name=name,text=text,x=0,y=0,button='left',task_scoped_authorization=auth(action))
 value.update(changes);return value
def start(cmd):
 probe.results.clear();probe._desk_job=None;live['value']=cmd.get('task_scoped_authorization')
 probe._desk_start(cmd)
 import shiboken6
 assert shiboken6.isValid(window),'fixture window deleted at start'
def effect(before_dispatch=None,during_animation=None):
 assert probe._desk_job is not None,probe.results
 before=(probe.current,probe._desk_job['tx'],probe._desk_job['ty'])
 assert probe._desk_job['step']==0 and probe._desk_job['steps']==22 and probe._desk_job['settle']==2
 ticks=0
 while probe._desk_job is not None and not probe._desk_job.get('typing'):
  if ticks==11 and during_animation is not None:during_animation()
  if ticks==23 and before_dispatch is not None:before_dispatch()
  probe._desk_tick_unchecked();ticks+=1;QTest.qWait(16)
  assert ticks<=24,('animation repeated dispatch',ticks)
 assert ticks==24,('animation/settle shortened',ticks)
 import shiboken6
 assert shiboken6.isValid(window),('fixture window invalid at immediate dispatch',before,
      destroyed,[(type(x).__name__,shiboken6.isValid(x)) for x in engine.rootObjects()])
 app.processEvents()
 assert shiboken6.isValid(window),'fixture window deleted during queued processing'
def click(name):
 start(command('CLICK',name));effect();assert probe.results[-1]['ok'],probe.results
 QTest.qWait(30)
def diagnostic(stage,category):
 assert probe.results[-1]['text']=='DESKTOP_GUARD:'+stage+':'+category,probe.results[-1]
def observed(item,name):
 value=item.property(name)
 return value.toVariant() if hasattr(value,'toVariant') else value
with patch.object(grants,'runtime_authorize_effect',side_effect=lambda effect:deepcopy(live['value'])):
 click('dagDetails')
 assert omni.property('page')=='DAG',('dagDetails changed page',omni.property('page'),probe.current)
 assert dashboard.property('dockAvailable') is True
 assert dashboard.property('paymentDetailsOpened') is True,('details click not delivered',probe.current)
 assert probe._desk_find('dagNewTestPayment') is dashboard.property('testPaymentEntry')
 popup=window.findChild(QQuickItem,'localTestnetPaymentPopup')
 # Opening only views the ordinary form. Keep the real busy/capture gates,
 # then change public snapshots halfway through the unchanged animation.
 probe.capture_token=-1;start(command('CLICK','dagNewTestPayment'))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='SENSITIVE_UI_ACTIVE'
 probe.capture_token=0;start(command('CLICK','dagNewTestPayment',task_scoped_authorization=None))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
 entry=dashboard.property('testPaymentEntry');entry.setObjectName('fixtureOriginalPaymentEntry')
 impostor=QQuickItem(entry.parentItem());impostor.setObjectName('dagNewTestPayment')
 impostor.setWidth(entry.width());impostor.setHeight(entry.height())
 assert probe._desk_find('dagNewTestPayment') is impostor
 start(command('CLICK','dagNewTestPayment'))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
 diagnostic('PAYMENT_ADMISSION','OWNER_MISMATCH')
 impostor.setVisible(False);entry.setObjectName('dagNewTestPayment')
 assert not popup.isVisible() and probe.calls==[]
 live_payment=deepcopy(probe.payment)
 def publish_form_state(available,stale,historical):
  probe.payment=deepcopy(live_payment);probe.payment.update(available=available,historical=historical)
  if not available:probe.payment['accounts']=[]
  source.update(stale=stale,historical=historical)
  state['parallel_dag']['observation'].update(stale=stale,historical=historical)
  probe.omniStatusUpdated.emit(json.dumps(state));probe.localTestnetUpdated.emit('{}');app.processEvents()
 start(command('CLICK','dagNewTestPayment'))
 effect(during_animation=lambda:publish_form_state(False,True,True))
 assert probe.results[-1]['reason_code']=='TARGET_CHANGED' and not popup.isVisible(),probe.results
 diagnostic('PAYMENT_TARGET','DISABLED')
 publish_form_state(True,False,False)
 click('dagNewTestPayment')
 publish_form_state(False,True,True)
 assert observed(dashboard,'paymentStatus')['available'] is False
 assert observed(dashboard,'observation')['stale'] is True and observed(dashboard,'observation')['historical'] is True
 assert observed(popup,'snapshot')['available'] is False and popup.property('formValid') is False
 assert popup.property('hasDraft') is False and popup.property('phase')==''
 submit=probe._desk_find('testPaymentSubmit');assert submit is not None and not submit.isEnabled()
 assert probe._desk_find('testPaymentConfirm') is None
 start(command('CLICK','testPaymentSubmit'))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
 diagnostic('PAYMENT_ADMISSION','DISABLED')
 assert probe.calls==[] and probe.recipient_checks==0
 assert 'Inget aktuellt eget TESTNET-konto' in probe._desk_find('testPaymentStatus').property('text')
 # Normal live account publication restores the same open form; no forced
 # button binding, account index, snapshot or form-valid property is used.
 publish_form_state(True,False,False)
 assert popup.isVisible() and observed(popup,'snapshot')['available'] is True
 assert observed(popup,'account')['sender']==sender and popup.property('formValid') is False
 assert probe.calls==[] and probe.recipient_checks==0
 field=probe._desk_find('testPaymentRecipient');assert field is not None
 assert probe._desk_payment_target(command('CLICK','testPaymentRecipient')) is not None,(
     field.window() is window,field.isVisible(),field.isEnabled(),popup.property('surfaceHost') is probe)
 # Both priority popups remain searchable even when later chrome saturates.
 connection=window.findChild(QQuickItem,'protocolConnectionPopup')
 connection.setVisible(True);app.processEvents()
 assert probe._desk_find('connectionClose') is not None
 assert probe._desk_find('testPaymentRecipient') is field
 connection.setVisible(False)
 for foreign_host in (None,QObject()):
  popup.setProperty('surfaceHost',foreign_host)
  start(command('CLICK','testPaymentRecipient'))
  assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
  diagnostic('PAYMENT_ADMISSION','OWNER_MISMATCH')
  popup.setProperty('surfaceHost',probe)
 # A separate enabled overlay and a clipped center must prevent the initial
 # click, even though the named control remains visible and enabled.
 cover=QQuickItem(window.contentItem());cover.setObjectName('fixtureInputOverlay')
 cover.setWidth(window.width());cover.setHeight(window.height());cover.setZ(30000)
 retained.append(cover);start(command('CLICK','testPaymentRecipient'))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
 diagnostic('PAYMENT_ADMISSION','OCCLUDED')
 cover.setVisible(False)
 saved_parent=field.parentItem()
 clipping=QQuickItem(saved_parent);clipping.setWidth(1);clipping.setHeight(1);clipping.setClip(True)
 retained.append(clipping);field.setParentItem(clipping)
 start(command('CLICK','testPaymentRecipient'))
 assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY'
 diagnostic('PAYMENT_ADMISSION','CLIPPED')
 field.setParentItem(saved_parent);clipping.setVisible(False);QTest.qWait(30)
 for cmd in [command('KEY',text='Enter'),command('CLICK',x=1,y=1),
       command('CLICK','fixtureChatInput'),command('CLICK','terminalCommandInput'),
       command('TYPE','testPaymentRecipient','x\n'),command('TYPE','dagDetails','x'),
       command('CLICK','testPaymentRecipient',text='label'),command('CLICK','testPaymentRecipient',button='right'),
       command('CLICK','testPaymentRecipient',task_scoped_authorization=None)]:
  start(cmd);assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY',(cmd,probe.results)
 cmd=command('CLICK','testPaymentRecipient',task_scoped_authorization=auth('CLICK',target_object_id='local.other'))
 start(cmd);assert probe.results[-1]['reason_code']=='BUSY'
 cmd=command('CLICK','testPaymentRecipient');start(cmd);live['value']=auth('CLICK',target_source_revision='3'*64)
 effect();assert probe.results[-1]['reason_code']=='TARGET_CHANGED'
 diagnostic('PAYMENT_TARGET','AUTH_LIFECYCLE')
 for change in (None,auth('TYPE'),auth('CLICK',pending_id='pending-other-fixture'),auth('CLICK',grant_sha256='4'*64)):
  cmd=command('CLICK','testPaymentRecipient');start(cmd);live['value']=change
  effect();assert probe.results[-1]['reason_code']=='TARGET_CHANGED'
  diagnostic('PAYMENT_TARGET','AUTH_LIFECYCLE')
 cmd=command('CLICK','testPaymentRecipient');start(cmd);probe.capture_token=-1
 effect();assert probe.results[-1]['reason_code']=='TARGET_CHANGED';probe.capture_token=0
 diagnostic('PAYMENT_TARGET','SENSITIVE')
 for state_change in ('hidden','disabled','foreign-host','foreign-window','replaced'):
  cmd=command('CLICK','testPaymentRecipient');start(cmd);assert probe._desk_job,(state_change,probe.results)
  saved_parent=field.parentItem();saved_host=popup.property('surfaceHost')
  if state_change=='hidden':field.setVisible(False)
  elif state_change=='disabled':field.setEnabled(False)
  elif state_change=='foreign-host':popup.setProperty('surfaceHost',None)
  elif state_change=='foreign-window':
   foreign=QQuickWindow();field.setParentItem(foreign.contentItem())
  else:field.setObjectName('fixtureReplaced')
  # The form timer may legitimately restore its enabled binding during the
  # animation; assert a disabled control at the actual dispatch boundary.
  effect((lambda:field.setEnabled(False)) if state_change=='disabled' else None)
  assert probe.results[-1]['reason_code']=='TARGET_CHANGED',(state_change,probe.results)
  diagnostic('PAYMENT_TARGET',{'disabled':'DISABLED','foreign-host':'OWNER_MISMATCH'}.get(state_change,'MISSING'))
  field.setVisible(True);field.setEnabled(True);field.setParentItem(saved_parent)
  field.setObjectName('testPaymentRecipient');popup.setProperty('surfaceHost',saved_host)
  if state_change=='foreign-window':foreign.close();foreign.deleteLater()
  QTest.qWait(30)
 # Failure labels are fixed, reset on every check, and do not change guards.
 cmd=command('CLICK','testPaymentRecipient');live['value']=cmd['task_scoped_authorization']
 previous=probe._desk_payment_target(cmd);assert previous is not None
 assert probe._desk_payment_rejection_category==''
 assert probe._desk_payment_target(cmd,dict(previous,item=cover)) is None
 assert probe._desk_rejection_text('PAYMENT_TARGET')=='DESKTOP_GUARD:PAYMENT_TARGET:IDENTITY_MISMATCH'
 assert probe._desk_payment_target(cmd,dict(previous,authorization={})) is None
 assert probe._desk_rejection_text('PAYMENT_TARGET')=='DESKTOP_GUARD:PAYMENT_TARGET:AUTH_MISMATCH'
 for failure,category in ((RuntimeError('DESKTOP_OBSERVATION_LIMIT'),'TIME_BUDGET'),
                          (RuntimeError('private fixture exception'),'OBSERVATION_UNAVAILABLE')):
  with patch.object(probe,'_desk_find',side_effect=failure):
   assert probe._desk_payment_target(cmd) is None
   assert probe._desk_rejection_text('PAYMENT_TARGET')=='DESKTOP_GUARD:PAYMENT_TARGET:'+category
 assert probe._desk_payment_target(cmd) is not None and probe._desk_payment_rejection_category==''
 # Ordinary Qt click and key dispatch must trigger the real QML field path.
 start(command('TYPE','testPaymentRecipient',recipient));effect()
 assert window.activeFocusItem() is field
 for _ in recipient:probe._desk_tick_unchecked()
 probe._desk_tick_unchecked();assert field.property('text')==recipient
 assert probe.results[-1]['reason_code']=='TYPED'
 assert any('1 @' in row for row in probe._desk_list_names('testPaymentAmount'))
 QTest.qWait(550)
 click('testPaymentSubmit');assert probe.calls==['review'],probe.calls
 assert probe._desk_find('testPaymentConfirm') is not None
 click('testPaymentConfirm');assert probe.calls==['review','confirm']
 # Existing unsigned cancel and proved-terminal reset use the same named,
 # animated pointer path. Neither target can bypass admission/recheck guards.
 reviewed_draft=deepcopy(probe.payment['draft'])
 for name,callback in (('testPaymentCancel','cancel'),('testPaymentNew','reset')):
  if name=='testPaymentNew':
   probe.payment.update(phase='PRE_SIGN_FAILED',draft=reviewed_draft,can_new=True,
       can_confirm=False,requires_resolution=False)
   popup.refresh();QTest.qWait(30)
  button=probe._desk_find(name);assert button is not None and button.isEnabled(),name
  before=list(probe.calls)
  for refusal in ('missing','hidden','disabled','foreign-host','no-authorization'):
   if refusal=='missing':button.setObjectName('fixtureMissingPaymentAction')
   elif refusal=='hidden':button.setVisible(False)
   elif refusal=='disabled':button.setEnabled(False)
   elif refusal=='foreign-host':popup.setProperty('surfaceHost',None)
   cmd=command('CLICK',name,**({'task_scoped_authorization':None} if refusal=='no-authorization' else {}))
   start(cmd)
   assert probe._desk_job is None and probe.results[-1]['reason_code']=='BUSY',(name,refusal,probe.results)
   assert probe.calls==before,(name,refusal,probe.calls)
   button.setObjectName(name);button.setVisible(True);button.setEnabled(True)
   popup.setProperty('surfaceHost',probe)
  start(command('CLICK',name));live['value']=auth('CLICK',target_source_revision='3'*64)
  effect();assert probe.results[-1]['reason_code']=='TARGET_CHANGED',(name,probe.results)
  diagnostic('PAYMENT_TARGET','AUTH_LIFECYCLE');assert probe.calls==before
  click(name)
  assert probe.calls==before+[callback],(name,probe.calls)
  cursor=window.findChild(QQuickItem,'fixtureDesktopCursor')
  assert cursor is not None and cursor.isVisible() and cursor.property('canon')=='pointer'
  assert (window.property('deskX'),window.property('deskY'))==probe.current
 assert probe.cancel_keys==['fixture-only'] and probe.reset_phases==['PRE_SIGN_FAILED']
 assert popup.property('phase')=='' and not popup.property('hasDraft')
 # Fresh public form: one character before focus drift; never type into chat.
 probe.payment=dict(available=True,historical=False,phase='',accounts=[dict(index=0,
      sender=sender,available=True,producer_slots=[0],label='Public fixture')])
 popup.setProperty('submitted',False);popup.refresh();field.setProperty('text','');QTest.qWait(30)
 start(command('TYPE','testPaymentRecipient','bc'));effect();probe._desk_tick_unchecked()
 chat=window.findChild(QQuickItem,'fixtureChatInput');chat.forceActiveFocus()
 probe._desk_tick_unchecked();assert probe.results[-1]['reason_code']=='TARGET_CHANGED'
 diagnostic('FOCUS_RECHECK','FOCUS_DRIFT')
 assert field.property('text')=='b' and chat.property('text')==''
 start(command('TYPE','testPaymentRecipient','cd'));effect();probe._desk_tick_unchecked()
 probe.capture_token=-1;probe._desk_tick_unchecked();probe.capture_token=0
 assert probe.results[-1]['reason_code']=='TARGET_CHANGED' and field.property('text')=='bc'
 diagnostic('PAYMENT_TARGET','SENSITIVE')
 # In compact layout payment stays in the main panel when the drawer closes.
 popup.setVisible(False);window.setWidth(610);QTest.qWait(35)
 assert dashboard.property('dockAvailable') is False
 assert window.findChild(QQuickItem,'dagMainLayout').property('compact') is True
 click('dagDetails');assert probe._desk_find('dagNewTestPayment') is not None,(
     window.findChild(QObject,'dagFactsDrawer').property('visible'),len(probe._desk_visible_items()),
     [(x.objectName(),x.metaObject().className(),x.isVisible()) for x in window.contentItem().childItems()])
 drawer=window.findChild(QObject,'dagFactsDrawer');assert drawer.property('visible') is True
 QTest.keyClick(window,Qt.Key_Escape);QTest.qWait(30)
 assert drawer.property('visible') is False
 cmd=command('CLICK','dagNewTestPayment');live['value']=cmd['task_scoped_authorization']
 assert probe._desk_payment_target(cmd)['owner'] is dashboard
 assert len(probe._desk_visible_items())<=200
 click('dagNewTestPayment');assert popup.isVisible()
target_line=next(index for index,line in enumerate(
    (Path.cwd()/'qml/components/LocalTestnetPaymentPopup.qml').read_text(encoding='utf-8').splitlines(),1)
    if line.strip()=='target:root.surfaceHost')
expected_warnings=(
 f'LocalTestnetPaymentPopup.qml:{target_line}:9: Unable to assign [undefined] to QObject*',)
unexpected=[row for row in warnings if not any(marker in row for marker in expected_warnings)]
assert not unexpected,unexpected[:4]
assert len(warnings)<=10,len(warnings)
window.close();engine.deleteLater();app.processEvents()
print(json.dumps(dict(status='PASS',dense_blocks=128,qt_fixture_only=True,review_callbacks=probe.calls)))
'''
        with self.scratch() as root:
            environment = dict(os.environ, QT_QPA_PLATFORM='offscreen',
                QT_QUICK_CONTROLS_STYLE='Basic', QT_QUICK_BACKEND='software',
                QSG_RHI_BACKEND='software', TEMP=str(root), TMP=str(root),
                XDG_CACHE_HOME=str(root / 'cache'))
            result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', script],
                cwd=PROJECT, env=environment, capture_output=True, text=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'], 'PASS')

    def test_one_time_budget_covers_workspace_content_and_root(self):
        root, workspace = Item(), Item()
        root.properties['workspace'] = workspace
        ticks = iter((0, .05, .1, .25))
        with patch.object(time, 'monotonic', side_effect=lambda: next(ticks)):
            value = host(root)
            value._desk_content_item = lambda: Item()
            with self.assertRaisesRegex(RuntimeError, 'OBSERVATION_LIMIT'):
                value._desk_visible_items()

    def test_rejection_diagnostics_never_copy_untrusted_or_stale_values(self):
        value = host()
        for category in ('private /fixture/path token=fixture-only', [], None):
            value._desk_payment_rejection_category = category
            self.assertEqual(value._desk_rejection_text('PAYMENT_TARGET'),
                             'DESKTOP_GUARD:OBSERVATION_UNAVAILABLE')
        value._desk_payment_rejection_category = 'OWNER_MISMATCH'
        self.assertEqual(value._desk_rejection_text(['private fixture']),
                         'DESKTOP_GUARD:OBSERVATION_UNAVAILABLE')
        self.assertIsNone(value._desk_payment_target({'action': 'KEY'}))
        self.assertEqual(value._desk_rejection_text('PAYMENT_ADMISSION'),
                         'DESKTOP_GUARD:PAYMENT_ADMISSION:COMMAND_SCOPE')

    def test_terminal_output_is_opaque_and_input_remains_discoverable(self):
        root = Item()
        output = Item('terminalOutputScroll')
        output.children = [Item('terminalOutput', text='PUBLIC fixture output')]
        input_item = Item('terminalCommandInput')
        root.children = [output, input_item]
        value = host(root)
        rows = value._desk_list_names('terminal')
        self.assertTrue(any('terminalCommandInput' in row for row in rows))
        self.assertFalse(any('fixture output' in row for row in rows))
        self.assertEqual(output.visits, 0)

    def test_sensitive_or_unproved_ancestry_never_returns_text(self):
        value = host()
        for field in ('privateSensitive', 'sensitiveInput'):
            self.assertEqual(value._desk_item_label(Item(parent=Item(**{field: True}),
                text='PUBLIC protected fixture')), '')
        self.assertEqual(value._desk_item_label(Item(echoMode=2, text='PUBLIC fixture')), '')
        cycle = Item(text='PUBLIC cyclic fixture'); cycle.parent = cycle
        self.assertEqual(value._desk_item_label(cycle), '')
        deep = Item(text='PUBLIC deep fixture'); current = deep
        for _ in range(65):
            current.parent = Item(); current = current.parent
        self.assertEqual(value._desk_item_label(deep), '')
        self.assertEqual(value._desk_item_label(Item(text='PUBLIC visible')), 'PUBLIC visible')

    def test_deleted_wrapper_is_skipped_without_hiding_other_controls(self):
        class Deleted(Item):
            def property(self, key): raise RuntimeError('PUBLIC deleted Qt wrapper')
        root = Item(); good = Item('terminalCommandInput')
        root.children = [Deleted(), good]
        self.assertIs(host(root)._desk_find('terminalCommandInput'), good)

    def test_claim_exception_finishes_once_and_never_replays(self):
        with self.scratch():
            command = self.command(); operator.ensure_root()
            (operator.ROOT / operator.COMMAND_NAME).write_text(json.dumps(command), encoding='utf-8')
            value = host(); calls = []
            def fail(cmd):
                calls.append(cmd)
                value._poll_desktop_operator()  # Synchronous Qt reentry cannot replay.
                raise RuntimeError('PUBLIC synthetic wrapper failure')
            value._desk_start = fail
            value._poll_desktop_operator(); value._poll_desktop_operator()
            result = json.loads((operator.ROOT / operator.RESULT_NAME).read_text(encoding='utf-8'))
            self.assertEqual(result['reason_code'], 'DESKTOP_COMMAND_FAILED')
            self.assertEqual(result['command_id'], command['command_id'])
            self.assertFalse(result['ok']); self.assertEqual(result['names'], [])
            self.assertFalse((operator.ROOT / operator.ACTIVE_NAME).exists())
            self.assertEqual(len(calls), 1); self.assertFalse(value._desk_dispatching)

    def test_finalizer_cannot_replace_or_remove_a_different_active_claim(self):
        with self.scratch():
            operator.ensure_root(); command = self.command(); other = self.command('-other')
            path = operator.ROOT / operator.ACTIVE_NAME
            path.write_text(json.dumps(other), encoding='utf-8')
            value = host(); value._desk_job = {'cmd': command}
            value._desk_finish(command, ok=False, reason_code='PUBLIC_FAILED')
            self.assertIsNone(value._desk_job); self.assertEqual(value._desk_timer.stopped, 1)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), other)
            self.assertFalse((operator.ROOT / operator.RESULT_NAME).exists())

    def test_stale_finalizer_leaves_newer_memory_job_and_timer_untouched(self):
        with self.scratch():
            operator.ensure_root(); command = self.command(); other = self.command('-other')
            path = operator.ROOT / operator.ACTIVE_NAME
            path.write_text(json.dumps(other), encoding='utf-8')
            value = host(); newer = {'cmd': other}; value._desk_job = newer
            value._desk_finish(command, ok=False, reason_code='PUBLIC_FAILED')
            self.assertIs(value._desk_job, newer); self.assertEqual(value._desk_timer.stopped, 0)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), other)
            self.assertFalse((operator.ROOT / operator.RESULT_NAME).exists())

    def test_timer_failure_cannot_repeat_a_character_or_click(self):
        for action in ('TYPE', 'CLICK'):
            with self.subTest(action=action), self.scratch():
                operator.ensure_root()
                command = operator.validate_command(dict(schema=operator.SCHEMA_COMMAND,
                    command_id='deskop-public-fixture', action=action, text='PUBLIC fixture', x=10, y=10))
                (operator.ROOT / operator.ACTIVE_NAME).write_text(json.dumps(command), encoding='utf-8')
                value = host(); events = []
                def fail(*args):
                    events.append(action)
                    raise RuntimeError('PUBLIC synthetic input failure')
                value._desk_send_char = value._desk_send_click = fail
                value._desk_set_cursor = lambda *args: None
                value._desk_job = dict(cmd=command, typing=action == 'TYPE',
                    type_text='PUBLIC fixture', type_index=0, step=0, steps=1,
                    sx=10, sy=10, tx=10, ty=10, shape='pointer', settle=0)
                value._desk_tick(); value._desk_tick()
                self.assertEqual(events, [action]); self.assertIsNone(value._desk_job)
                self.assertFalse((operator.ROOT / operator.ACTIVE_NAME).exists())
                result = json.loads((operator.ROOT / operator.RESULT_NAME).read_text(encoding='utf-8'))
                self.assertFalse(result['ok']); self.assertEqual(result['reason_code'], 'DESKTOP_COMMAND_FAILED')

    def test_named_click_uses_current_position_after_pointer_animation(self):
        root = Item(); target = Item('connectionHostConfirm')
        root.children = [target]; value = host(root); clicks = []; results = []
        value._desk_point = lambda item: (item.properties.get('x', 10), item.properties.get('y', 10))
        value._desk_set_cursor = lambda *args: None
        value._desk_send_click = lambda *args: clicks.append(args)
        value._desk_finish = lambda cmd, **result: results.append(result)
        command = operator.make_command('CLICK', name='connectionHostConfirm')
        value._desk_job = dict(cmd=command, target_item=target, step=0, steps=1,
            sx=10, sy=10, tx=10, ty=10, shape='pointer', settle=0)
        target.properties.update(x=100, y=250)
        value._desk_tick()
        self.assertEqual(clicks, [(100, 250, 'left')])
        self.assertTrue(results[0]['ok'])

    def test_changed_named_target_never_emits_input(self):
        for state in ('replaced', 'hidden', 'disabled', 'sensitive'):
            with self.subTest(state=state):
                root = Item(); target = Item('connectionHostConfirm')
                root.children = [target]; value = host(root); clicks = []; results = []
                value._desk_set_cursor = lambda *args: None
                value._desk_send_click = lambda *args: clicks.append(args)
                value._desk_finish = lambda cmd, **result: results.append(result)
                command = operator.make_command('CLICK', name='connectionHostConfirm')
                value._desk_job = dict(cmd=command, target_item=target, step=0, steps=1,
                    sx=10, sy=10, tx=10, ty=10, shape='pointer', settle=0)
                if state == 'replaced': root.children = [Item('connectionHostConfirm')]
                elif state == 'hidden': target.properties['visible'] = False
                elif state == 'disabled': target.properties['enabled'] = False
                else: value.walletCaptureToken = lambda: -1
                value._desk_tick()
                self.assertEqual(clicks, [])
                self.assertFalse(results[0]['ok'])
                self.assertEqual(results[0]['reason_code'],
                    'SENSITIVE_UI_ACTIVE' if state == 'sensitive' else 'TARGET_CHANGED')
                if state != 'sensitive':
                    self.assertEqual(results[0]['text'], 'DESKTOP_GUARD:ITEM_RECHECK:' +
                                     ('DISABLED' if state == 'disabled' else 'IDENTITY_MISMATCH'))

    def test_actual_offscreen_qt_terminal_shape_without_app_startup(self):
        script = r'''
from PySide6.QtCore import QObject,QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent,QQmlEngine
from PySide6.QtQuick import QQuickItem,QQuickWindow
from tests.test_desktop_operator_observation import ObservationHost,host
app=QGuiApplication([]);window=QQuickWindow();window.setWidth(640);window.setHeight(480)
root=window.contentItem();engine=QQmlEngine();component=QQmlComponent(engine)
component.setData(b"""import QtQuick
Item {
 width:600;height:400
 Flickable {
  objectName:"terminalOutputScroll";width:500;height:300;clip:true
  contentHeight:output.contentHeight
  TextEdit {id:output;objectName:"terminalOutput";width:500;readOnly:true}
 }
 TextInput {objectName:"terminalCommandInput";width:400;height:30;y:350}
}""",QUrl())
workspace=component.create();assert workspace is not None,component.errors();workspace.setParentItem(root)
root.setProperty('workspace',workspace)
output=workspace.findChild(QQuickItem,'terminalOutputScroll')
child=workspace.findChild(QQuickItem,'terminalOutput')
input_item=workspace.findChild(QQuickItem,'terminalCommandInput')
value=host(root);value._desk_point=ObservationHost._desk_point.__get__(value)
value._desk_content_item=lambda:window.contentItem()
assert value._desk_find('terminalCommandInput') is input_item
child.setProperty('text','PUBLIC fixture output\n'*2000);app.processEvents()
assert child.property('contentHeight')>output.height()
assert value._desk_find('terminalCommandInput') is input_item
rows=value._desk_list_names('terminal')
assert any('terminalCommandInput' in row for row in rows),rows
assert not any('fixture output' in row for row in rows),rows
for index in range(220):
    background=QQuickItem(workspace);background.setObjectName('background-'+str(index))
popup=QQuickItem(root);popup.setObjectName('protocolConnectionPopup');popup.setWidth(200);popup.setHeight(100)
review=QQuickItem(popup);review.setObjectName('connectionHostReview');review.setWidth(100);review.setHeight(30)
assert value._desk_find('connectionHostReview') is review
popup.setVisible(False)
assert value._desk_find('connectionHostReview') is None
assert not window.isVisible()
window.close();window.deleteLater();app.processEvents()
print('PASS')
'''
        with self.scratch() as root:
            environment = dict(os.environ, QT_QPA_PLATFORM='offscreen',
                QT_QUICK_BACKEND='software', QSG_RHI_BACKEND='software',
                TEMP=str(root), TMP=str(root), XDG_CACHE_HOME=str(root / 'cache'))
            result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', script],
                cwd=PROJECT, env=environment, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.strip(), 'PASS')


if __name__ == '__main__':
    unittest.main()
