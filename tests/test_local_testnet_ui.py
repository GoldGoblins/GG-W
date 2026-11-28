"""Local testnet UI/CLI contracts with a synthetic facade, never daemon starts."""
from __future__ import annotations

import copy
from contextlib import redirect_stdout
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import ModuleType
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'

from PySide6.QtCore import QObject, QPointF, QUrl, Signal, Slot
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtWidgets import QApplication

from backend.test_artifact_budget import ArtifactBudget
from backend.gg_local_testnet_limits import MAX_STORAGE_BYTES

ROOT = Path(__file__).resolve().parents[1]


class Facade(ModuleType):
    def __init__(self):
        super().__init__('backend.gg_local_testnet')
        self.calls = []
        self._generation = 0
        self.value = dict(schema='gg.local-testnet.v1', network='DAGoblin', environment='TESTNET',
            state='STOPPED', host='127.0.0.1', validator_count=4, nodes=[], certified_height=0,
            remaining_seconds=0, storage_bytes=0, last_error='')

    def status(self, **kwargs):
        return copy.deepcopy(self.value)

    def generation(self, **kwargs):
        return self._generation

    def check_start_storage(self, maximum):
        if self.value['storage_bytes'] > maximum:
            raise ValueError('GG_LOCAL_TESTNET_STORAGE_BUDGET')

    def storage_cancel(self):
        return self.status()

    def prepare(self, **kwargs):
        self.calls.append(('prepare', kwargs))
        self.value['state'] = 'PREPARED'
        return self.status()

    def start(self, **kwargs):
        self.calls.append(('start', kwargs))
        self.value.update(state='RUNNING', remaining_seconds=900, certified_height=3,
                          genesis_hash='synthetic-public-genesis', nodes=[
            dict(label='Validator '+str(i+1), state='RUNNING', certificate_height=3, ready=True, connected=True) for i in range(4)])
        return self.status()

    def probe(self, **kwargs):
        self.calls.append(('probe', kwargs))
        self.value['probe'] = {'state':'VERIFIED', 'current_revalidated':True}
        return self.status()

    def live(self, **kwargs):
        self.calls.append(('live', kwargs))
        self.value['live_workload'] = {'state':'RUNNING','completed':0,'requested':60}
        return self.status()

    def new_live(self, **kwargs):
        self.calls.append(('new_live',kwargs))
        return self.status()

    def recover(self, **kwargs):
        self.calls.append(('recover',kwargs))
        return self.status()

    def stop(self, **kwargs):
        self.calls.append(('stop', kwargs))
        self._generation += 1
        self.value['state'] = 'STOPPED'
        return self.status()


class PanelHost(QObject):
    localTestnetUpdated = Signal(str)

    def __init__(self):
        super().__init__()
        self.value = Facade().status()
        self.actions = []
        self.status_reads = 0

    @Slot(result=str)
    def localTestnetStatus(self):
        self.status_reads += 1
        return json.dumps(self.value)

    @Slot(str, result=str)
    def localTestnetRequest(self, action):
        self.actions.append(action)
        return json.dumps(dict(self.value, approval_pending=action != 'stop'))


class LocalTestnetUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-local-testnet-ui-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)

    def pump(self, predicate=lambda: False, timeout=.1):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(.005)
        return predicate()

    def test_payment_window_keeps_background_clickable_and_confirms_inside_same_frame(self):
        from PySide6.QtCore import QMetaObject, Qt
        from PySide6.QtGui import QColor
        from PySide6.QtTest import QTest

        class ManualHost(QObject):
            def __init__(self):
                super().__init__()
                self.calls = []
                self.recipient_state='UNVERIFIABLE'
                self.recipient_queries=0
                self.recipient_arguments=[]
                self.admit_recipient=False
                self.hold_recipient=False
                self.review_waits=0
                self.review_attempts=[]
                self.review_failure=False
                self.cancelled_reviews=[]
                self.value = dict(available=True, historical=False, phase='',
                    accounts=[dict(index=1, label='Node B', sender='0x'+'1'*64,
                        producer_slots=[0], available=False),dict(index=0,label='Node A',sender='0x'+'3'*64,
                        producer_slots=[0],available=True)])

            @Slot(result=str)
            def localTestnetPaymentStatus(self):
                return json.dumps(self.value)

            @Slot(str,result=str)
            def localTestnetRecipientCheck(self,raw):
                self.recipient_queries+=1
                values=json.loads(raw)
                self.recipient_arguments.append(values)
                if not self.admit_recipient:
                    return json.dumps(dict(self.value,recipient_check_admitted=False))
                if self.hold_recipient:
                    self.value['recipient_query_pending']=True
                    return json.dumps(dict(self.value,recipient_check_admitted=True))
                now=time.time()
                self.value['recipient_check']=dict(address=values['recipient'],index=values['index'],
                    state=self.recipient_state,exists=True if self.recipient_state=='EXISTS' else False if self.recipient_state=='ABSENT' else None,
                    verified_at=now,expires_at=now+15)
                return json.dumps(dict(self.value,recipient_check_admitted=True))

            @Slot(str, result=str)
            def localTestnetPaymentReview(self, raw):
                values = json.loads(raw)
                self.review_attempts.append(values)
                if self.value.get('phase')=='REVIEW_PREPARING' and not self.value['accounts']:
                    return json.dumps(self.value)
                if self.review_failure:
                    self.value.update(phase='',can_confirm=False,error='GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
                    return json.dumps(self.value)
                if self.review_waits:
                    self.review_waits-=1
                    self.value.update(phase='REVIEW_PREPARING',can_confirm=False,review_key='fixture-preparing')
                    return json.dumps(self.value)
                self.calls.append('review')
                self.value.update(phase='REVIEW', can_confirm=True, review_key=self.value.get('review_key') or 'fixture-review',
                    draft=dict(sender='0x'+'1'*64, recipient=values['recipient'], amount_atomic=values['amount_atomic'],
                        max_fee_atomic='511'))
                return json.dumps(self.value)

            @Slot(str, result=str)
            def localTestnetPaymentCancelReview(self,key):
                if self.value.get('phase')=='REVIEW_PREPARING' and key==self.value.get('review_key'):
                    self.cancelled_reviews.append(key)
                    self.value.update(phase='',review_key='',can_confirm=False)
                return json.dumps(self.value)

            @Slot(str, result=str)
            def localTestnetPaymentConfirm(self, key):
                self.calls.append(('confirm', key))
                self.value.update(phase='WAITING_RECEIPT', can_confirm=False)
                return json.dumps(self.value)

        engine = QQmlEngine()
        warnings = []
        engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPaymentPopup.qml')))
        host = ManualHost()
        popup = component.createWithInitialProperties({'surfaceHost': host})
        self.assertIsNotNone(popup, [error.toString() for error in component.errors()])
        background_component = QQmlComponent(engine)
        background_component.setData(b'import QtQuick.Controls; Button { width:100; height:40; text:"Chat" }', QUrl())
        background = background_component.create()
        clicked = []
        background.clicked.connect(lambda: clicked.append(True))
        window = QQuickWindow()
        try:
            window.resize(1000, 700)
            window.setColor(QColor('#151515'))
            background.setParentItem(window.contentItem())
            popup.setParentItem(window.contentItem())
            window.show()
            self.pump(timeout=.1)
            before = window.grabWindow().pixelColor(150, 80)
            self.assertTrue(QMetaObject.invokeMethod(popup, 'open'))
            self.pump(timeout=.1)
            self.assertEqual(window.grabWindow().pixelColor(150, 80), before, 'Payment dimmed the desktop')
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPointF(50, 20).toPoint())
            self.assertEqual(clicked, [True], 'Payment blocked the chat area')
            def current_account():
                value=popup.property('account')
                return value.toVariant() if hasattr(value,'toVariant') else value
            def refresh():
                QMetaObject.invokeMethod(popup,'refresh')
                self.app.processEvents()
            choice=popup.findChild(QQuickItem,'testPaymentAccount')
            payer=copy.deepcopy(host.value['accounts'][0]);other=copy.deepcopy(host.value['accounts'][1])
            self.assertEqual(popup.property('intendedAccountIndex'),1,'Initial unavailable payer was skipped')
            self.assertEqual(current_account()['sender'],payer['sender'])
            for accounts in ([other],[],[dict(payer,sender='0x'+'4'*64),other]):
                host.value['accounts']=copy.deepcopy(accounts);refresh()
                self.assertEqual(current_account(),{})
                self.assertEqual(popup.property('intendedAccountIndex'),1)
                self.assertEqual(popup.property('intendedAccountSender'),payer['sender'])
            host.value['accounts']=[other,payer];refresh()
            self.assertEqual(current_account()['sender'],payer['sender'])
            self.assertFalse(current_account()['available'])
            choice.forceActiveFocus();QTest.keyClick(window,Qt.Key_Home);self.pump(timeout=.05)
            self.assertEqual(popup.property('intendedAccountIndex'),0,'Explicit activation did not change payer intent')
            # A restored draft selects only its actual sender, including when
            # that row disappears; the other payer must never replace it.
            host.value.update(phase='REVIEW',can_confirm=False,
                draft=dict(sender=payer['sender'],recipient='0x'+'2'*64,amount_atomic='1'))
            refresh();self.assertEqual(popup.property('intendedAccountSender'),payer['sender'])
            host.value['accounts']=[other];refresh();self.assertEqual(current_account(),{})
            host.value['accounts']=[other,dict(payer,available=True)];refresh()
            self.assertEqual(current_account()['sender'],payer['sender'])
            host.value.pop('draft');host.value.update(phase='',can_confirm=False)
            QMetaObject.invokeMethod(popup,'refresh')
            field=popup.findChild(QQuickItem,'testPaymentRecipient');field.setProperty('text','')
            choice.forceActiveFocus();QTest.keyClick(window,Qt.Key_Home);self.pump(timeout=.05)
            self.assertEqual(popup.property('intendedAccountIndex'),0)
            QTest.keyClick(window,Qt.Key_End);self.pump(timeout=.05)
            self.assertEqual(popup.property('intendedAccountIndex'),1)
            host.value['accounts']=[other,payer];refresh()
            field.setProperty('text','0x'+'2'*64)
            self.assertTrue(self.pump(lambda: host.recipient_queries>=1,timeout=1))
            self.assertFalse(popup.property('recipientChecked'),'Rejected admission became proof')
            queries=host.recipient_queries
            field.setProperty('text','0x'+'5'*64);QMetaObject.invokeMethod(popup,'checkRecipient')
            self.assertEqual(host.recipient_queries,queries,'Address edit bypassed global attempt floor')
            field.setProperty('text','0x'+'2'*64)
            host.admit_recipient=True;host.hold_recipient=True
            self.assertTrue(self.pump(lambda: host.recipient_queries>queries,timeout=1.6))
            queries=host.recipient_queries
            self.pump(timeout=1.1)
            self.assertEqual(host.recipient_queries,queries,'Pending lookup overlapped another query')
            self.assertFalse(popup.property('recipientChecked'),'Admission/pending became proof')
            host.hold_recipient=False;host.value['recipient_query_pending']=False;refresh()
            self.assertTrue(self.pump(lambda: host.recipient_queries>queries,timeout=1))
            self.assertFalse(popup.property('recipientChecked'),'UNVERIFIABLE was counted as a negative proof')
            queries=host.recipient_queries
            host.value.update(available=False,historical=True);refresh();self.pump(timeout=.55)
            self.assertEqual(host.recipient_queries,queries,'Historical source admitted a lookup')
            host.value.update(available=True,historical=False);host.recipient_state='ABSENT';refresh()
            self.assertTrue(self.pump(lambda: popup.property('recipientChecked'),timeout=1.6))
            self.assertFalse(popup.property('formValid'))
            self.assertIn('saknas',popup.findChild(QQuickItem,'testPaymentRecipientStatus').property('text'))
            saved_check=copy.deepcopy(host.value['recipient_check'])
            for changes in (dict(state='UNVERIFIABLE',exists=None),dict(state='ABSENT',exists=True),
                    dict(index=0),dict(address='0x'+'5'*64),dict(verified_at=time.time()-16),
                    dict(verified_at='invalid'),dict(expires_at='invalid'),
                    dict(verified_at=time.time()+100),dict(expires_at=saved_check['verified_at'])):
                host.value['recipient_check']=dict(saved_check,**changes);refresh()
                self.assertFalse(popup.property('recipientChecked'),changes)
            host.value['recipient_check']=saved_check;refresh()
            queries=host.recipient_queries;QMetaObject.invokeMethod(popup,'checkRecipient')
            self.assertEqual(host.recipient_queries,queries,'Known negative queued competing work')
            host.recipient_state='EXISTS'
            host.value['recipient_check']['expires_at']=0
            host.value['accounts']=[other,dict(payer,available=True)];refresh()
            self.assertTrue(self.pump(lambda: popup.property('formValid'),timeout=1.6))
            self.assertTrue(all(row['index']==1 for row in host.recipient_arguments))
            self.assertEqual(host.calls,[],'Lookup or restored snapshot initiated a financial action')
            queries=host.recipient_queries
            QMetaObject.invokeMethod(popup,'checkRecipient')
            self.assertEqual(host.recipient_queries,queries,'Unexpired green check queued competing work')
            popup.findChild(QQuickItem,'testPaymentRecipient').setProperty('text','0x'+'3'*64)
            self.assertFalse(popup.property('formValid'),'Address edit retained green status')
            popup.findChild(QQuickItem,'testPaymentRecipient').setProperty('text','0x'+'2'*64)
            self.assertTrue(popup.property('formValid'))

            def click(name):
                item = popup.findChild(QQuickItem, name)
                self.assertTrue(item.isVisible(), name)
                point = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
                QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
                self.pump(timeout=.05)

            host.review_waits=99
            click('testPaymentSubmit')
            self.assertTrue(popup.property('preparing'));self.assertTrue(popup.property('busy'))
            self.assertFalse(field.isEnabled());self.assertFalse(choice.isEnabled())
            self.assertFalse(popup.findChild(QQuickItem,'testPaymentConfirm').isVisible())
            self.assertIn('Inväntar',popup.findChild(QQuickItem,'testPaymentStatus').property('text'))
            click('testPaymentCancel')
            attempts=len(host.review_attempts);self.pump(timeout=.6)
            self.assertEqual(len(host.review_attempts),attempts)
            self.assertFalse(popup.property('preparing'));self.assertEqual(popup.property('preparingRaw'),'')
            host.review_waits=99;click('testPaymentSubmit')
            QMetaObject.invokeMethod(popup,'close');attempts=len(host.review_attempts);self.pump(timeout=.6)
            self.assertFalse(popup.isVisible());self.assertEqual(len(host.review_attempts),attempts)
            self.assertEqual(popup.property('preparingRaw'),'');QMetaObject.invokeMethod(popup,'open')
            self.pump(timeout=.05);self.assertFalse(popup.property('preparing'))
            host.review_waits=0;host.review_failure=True;click('testPaymentSubmit')
            attempts=len(host.review_attempts);self.pump(timeout=.6)
            self.assertEqual(len(host.review_attempts),attempts,'Hard failure automatically retried')
            self.assertEqual(popup.property('preparingRaw'),'');self.assertEqual(host.calls,[])
            host.review_failure=False;host.value['error']='';refresh()
            producer=popup.findChild(QQuickItem,'testPaymentProducer')
            next(row for row in host.value['accounts'] if row['index']==1)['producer_slots']=[0,1]
            refresh();producer.forceActiveFocus();QTest.keyClick(window,Qt.Key_End);self.pump(timeout=.05)
            self.assertEqual(producer.property('currentValue'),1)
            host.review_waits=2
            start=len(host.review_attempts);queries=host.recipient_queries
            click('testPaymentSubmit')
            saved_accounts=copy.deepcopy(host.value['accounts']);host.value['accounts']=[]
            refresh()
            self.assertEqual(current_account(),{})
            self.assertEqual(json.loads(popup.property('preparingRaw'))['producer_slot'],1)
            self.assertEqual(producer.property('displayText'),'Egen producent 2')
            QMetaObject.invokeMethod(popup,'continueReview')
            self.assertTrue(popup.property('preparing'))
            host.value['accounts']=saved_accounts;refresh()
            self.assertEqual(producer.property('currentValue'),1)
            self.assertTrue(self.pump(lambda:popup.property('reviewing'),timeout=1.7))
            self.assertEqual(host.recipient_queries,queries,'Preparing review competed with recipient queries')
            self.assertEqual(len(host.review_attempts)-start,4)
            self.assertTrue(all(values==host.review_attempts[start] for values in host.review_attempts[start:]))
            self.assertEqual(host.review_attempts[-1]['producer_slot'],1)
            self.assertEqual(host.calls, ['review'])
            self.assertEqual(popup.property('phase'), 'REVIEW')
            review_text = popup.findChild(QQuickItem, 'testPaymentReview').property('text')
            self.assertIn('1 atomära testenheter', review_text)
            self.assertIn('högst 511 atomer', review_text)
            click('testPaymentConfirm')
            self.assertEqual(host.calls, ['review', ('confirm', 'fixture-preparing')])
            self.assertTrue(popup.property('busy'))
            host.value.update(phase='APPLIED', requires_resolution=False,
                receipt=dict(receipt_outcome='APPLIED', certificate_height=123), can_new=True)
            QMetaObject.invokeMethod(popup, 'refresh')
            self.pump(timeout=.05)
            self.assertTrue(popup.property('successful'))
            self.assertFalse(popup.property('busy'))
            self.assertFalse(warnings, warnings)
        finally:
            popup.setParentItem(None)
            background.setParentItem(None)
            window.close()
            popup.deleteLater()
            background.deleteLater()
            self.app.processEvents()

    def test_connection_popup_uses_same_role_commands_and_keeps_frame_nonmodal(self):
        from backend.gg_native_resources import LiveWorkBudget
        from PySide6.QtCore import QMetaObject, Qt
        from PySide6.QtGui import QColor
        from PySide6.QtTest import QTest
        class ConnectionHost(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__()
                self.calls=[]
                self.value={'choices':{'connections':[{'id':'fixture-network','label':'GG TESTNET','limits':{'cpu_percent':20}}]},
                    'snapshot':{'protocol_network':{'connection_generation':4}},'ui_operation':{}}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                self.calls.append((action,json.loads(raw)))
                name='protocol.node_resources' if action=='live_resources' else 'protocol.'+action
                self.value['ui_operation']={'name':name,'state':'running'}
                if action=='live_resources':self.value['request_accepted']=True
                return json.dumps(self.value)
        engine=QQmlEngine()
        warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolConnectionPopup.qml')))
        host=ConnectionHost()
        popup=component.createWithInitialProperties({'surfaceHost':host})
        self.assertIsNotNone(popup,[e.toString() for e in component.errors()])
        window=QQuickWindow()
        try:
            window.resize(1000,700)
            window.setColor(QColor('#151515'))
            popup.setParentItem(window.contentItem())
            window.show()
            self.pump(timeout=.1)
            before=window.grabWindow().pixelColor(10,10)
            QMetaObject.invokeMethod(popup,'open')
            self.pump(timeout=.1)
            self.assertEqual(window.grabWindow().pixelColor(10,10),before)
            popup.findChild(QQuickItem,'connectionRole').setProperty('currentIndex',1)
            self.pump(timeout=.05)
            def click(name):
                item=popup.findChild(QQuickItem,name)
                self.assertTrue(item.isVisible(),name)
                QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint())
                self.pump(timeout=.05)
            click('connectionConnect')
            self.assertEqual(host.calls,[('connect',{'connection':'fixture-network','role':'REPLICA','expected_generation':4})])
            self.assertTrue(popup.property('busy'))
            click('connectionDisconnect')
            self.assertEqual(host.calls[-1],('disconnect',{}))
            host.value.update(ui_operation={})
            budget=LiveWorkBudget(None)
            initial=budget.snapshot()
            host.value['snapshot']={'node_ready':True,'lan':{'connection_state':'CONNECTED'},
                'protocol_network':{'active':True,'node_role':'REPLICA','connection_generation':5,
                    'resources':{'work_budget':initial}}}
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            self.assertTrue(popup.property('connected'))
            click('connectionSettingsToggle')
            self.assertTrue(popup.property('liveResourcesAvailable'),warnings)
            def visual_item(item,name):
                if item.objectName()==name:return item
                for child in item.childItems():
                    found=visual_item(child,name)
                    if found is not None:return found
                return None
            field=visual_item(popup,'connectionLiveResource_network')
            self.assertIsNotNone(field,warnings)
            self.assertTrue(field.isVisible())
            self.assertTrue(visual_item(popup,'connectionLiveResource_gpu').isEnabled())
            slider=visual_item(popup,'connectionLiveResourceSlider_network')
            self.assertIsNotNone(slider)
            slider.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_Left)
            self.pump(timeout=.05)
            self.assertEqual(field.property('text'),'99')
            self.assertEqual(host.calls[-1],('disconnect',{}))
            field.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier)
            QTest.keyClick(window,Qt.Key_1)
            QTest.keyClick(window,Qt.Key_0)
            QTest.keyClick(window,Qt.Key_Return)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('live_resources',{'budget':{'network':10},'expected_generation':5,
                'expected_epoch':initial['epoch'],'expected_revision':initial['revision']}))
            host.value['snapshot']['protocol_network']['resources']['work_budget']=budget.configure({'network':10})
            host.value['ui_operation']={'name':'protocol.node_resources','state':'done'}
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            self.assertIn('uppdaterad',popup.findChild(QQuickItem,'connectionLiveResourceResult').property('text'))
            toggle=visual_item(popup,'connectionLiveResourceAutomatic')
            toggle.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_Space)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('live_resources',{'automatic':True,'expected_generation':5,
                'expected_epoch':initial['epoch'],'expected_revision':initial['revision']+1}))
            host.value['snapshot']['protocol_network']['resources']['work_budget']=budget.configure(automatic=True)
            host.value['ui_operation']={'name':'protocol.node_resources','state':'done'}
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            self.assertTrue(toggle.property('checked'))
            ram=visual_item(popup,'connectionLiveResource_ram')
            ram.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier)
            QTest.keyClick(window,Qt.Key_8)
            QTest.keyClick(window,Qt.Key_Space)
            QTest.keyClick(window,Qt.Key_M,Qt.ShiftModifier)
            QTest.keyClick(window,Qt.Key_I)
            QTest.keyClick(window,Qt.Key_B,Qt.ShiftModifier)
            QTest.keyClick(window,Qt.Key_Return)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('live_resources',{'ram_mib':8,'expected_generation':5,
                'expected_epoch':initial['epoch'],'expected_revision':initial['revision']+2}))
            from backend.gg_native_resources import device_work_budget,DEVICE_BUDGET_SCHEMA
            budget_before=device_work_budget({'schema':DEVICE_BUDGET_SCHEMA,'revision':7,'automatic':True,
                'budget':initial['budget'],'ram_mib':8})
            host.value.update(snapshot={'protocol_network':{'active':False,'connection_generation':6}},ui_operation={},
                device_work_budget=budget_before)
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            for name in ('gpu','network'):
                field=visual_item(popup,'connectionLiveResource_'+name)
                self.assertTrue(field.isVisible())
                self.assertTrue(field.isEnabled())
            gpu=visual_item(popup,'connectionLiveResource_gpu')
            gpu.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier)
            QTest.keyClick(window,Qt.Key_5)
            QTest.keyClick(window,Qt.Key_Return)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('live_resources',{'budget':{'gpu':5},'expected_generation':6,
                'expected_epoch':budget_before['epoch'],'expected_revision':7}))
            host.value.update(device_work_budget=device_work_budget({'schema':DEVICE_BUDGET_SCHEMA,'revision':8,
                'automatic':True,'budget':{**initial['budget'],'gpu':5},'ram_mib':8}),
                ui_operation={'name':'protocol.node_resources','state':'done'})
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            self.assertEqual(gpu.property('text'),'5')
            self.assertEqual(visual_item(popup,'connectionLiveResource_ram').property('text'),'8 MiB')
            self.assertIsNone(visual_item(popup,'connectionCpu'))
            measure=visual_item(popup,'connectionMeasureDevice')
            measure.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_Space)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('measure_device',{}))
            host.value['ui_operation']={}
            host.value['snapshot']['local_testnet_control']={
                'prepared':True,'helper_alive':False,'genesis_hash':'c'*64,
            }
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            picker=popup.findChild(QQuickItem,'connectionLocalValidator')
            starter=popup.findChild(QQuickItem,'connectionLocalValidatorStart')
            self.assertTrue(starter.isVisible() and starter.isEnabled())
            picker.setProperty('currentIndex',2)
            starter.forceActiveFocus()
            QTest.keyClick(window,Qt.Key_Space)
            self.pump(timeout=.05)
            self.assertEqual(host.calls[-1],('local_validator_start',{
                'index':2,'genesis_hash':'c'*64,'expected_generation':6,
            }))
            host.value.update(snapshot={'node_ready':True,'lan':{'connection_state':'CONNECTED'},
                'protocol_network':{'active':True,'node_role':'LIGHT','connection_generation':7,
                    'resources':{'work_budget':{**initial,'supported':{**initial['supported'],'gpu':True}}}}},ui_operation={})
            host.networkConnectionUpdated.emit(json.dumps(host.value))
            self.pump(timeout=.05)
            self.assertFalse(gpu.isEnabled())
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None)
            window.close()
            popup.deleteLater()
            self.app.processEvents()

    def cli(self):
        loader = importlib.machinery.SourceFileLoader('gg_local_testnet_cli_fixture', str(ROOT/'gg-local-testnet'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module

    def test_cli_status_is_read_only_and_start_passes_exact_bounded_arguments(self):
        api = Facade()
        cli = self.cli()
        stream = io.StringIO()
        with redirect_stdout(stream):
            self.assertEqual(cli.main(['status'], api=api), 0)
        self.assertEqual(json.loads(stream.getvalue())['state'], 'STOPPED')
        self.assertEqual(api.calls, [])
        stream = io.StringIO()
        with redirect_stdout(stream):
            self.assertEqual(cli.main(['--root',str(self.budget.path),'--seconds','30','--max-bytes','65536','start'], api=api), 0)
        self.assertEqual(api.calls, [('start',{'root':self.budget.path,'seconds':30,'max_bytes':65536})])

    def test_cli_rejects_relative_root_and_oversized_trial_before_mutation(self):
        api, cli = Facade(), self.cli()
        for args in (['--root','../foreign','start'], ['--seconds','901','start'], ['--max-bytes',str(MAX_STORAGE_BYTES+1),'start']):
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args, api=api), 2)
            self.assertEqual(json.loads(stream.getvalue())['last_error'], 'LOCAL_TESTNET_COMMAND_FAILED')
        self.assertEqual(api.calls, [])

    def test_larger_existing_chain_budget_requires_explicit_cli_argument(self):
        api, cli = Facade(), self.cli()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['start'], api=api), 0)
            self.assertEqual(cli.main(['--max-bytes',str(1024*1024**2),'start'], api=api), 0)
            self.assertEqual(cli.main(['--max-bytes',str(2 * 1024**3),'start'], api=api), 0)
        self.assertEqual(api.calls, [
            ('start', {'seconds':900,'max_bytes':512*1024**2}),
            ('start', {'seconds':900,'max_bytes':1024*1024**2}),
            ('start', {'seconds':900,'max_bytes':2 * 1024**3}),
        ])

    def host(self):
        from backend.chat_surface_host import ChatSurfaceHost
        class Host(QObject):
            localTestnetUpdated = Signal(str)
        host = Host()
        names = ('_local_testnet_ui_runtime','set_local_testnet_approval_handler',
                 'set_local_testnet_cancel_handler',
                 'clear_local_testnet_approval_pending','localTestnetStatus','localTestnetRequest',
                 'resume_local_testnet_operation')
        for name in names:
            setattr(host, name, getattr(ChatSurfaceHost, name).__get__(host, Host))
        self.addCleanup(lambda: getattr(host,'_local_testnet_ui',None) and host._local_testnet_ui.close())
        self.addCleanup(host.deleteLater)
        return host

    def test_actual_host_routes_start_through_chat_and_stop_releases_without_approval(self):
        import backend
        api, host, approvals = Facade(), self.host(), []
        with patch.dict(sys.modules, {'backend.gg_local_testnet':api}), patch.object(backend,'gg_local_testnet',api,create=True):
            host.set_local_testnet_approval_handler(approvals.append)
            host.localTestnetStatus()
            self.assertTrue(self.pump(lambda:json.loads(host.localTestnetStatus()).get('state')=='STOPPED',1))
            self.assertEqual(api.calls, [])

            pending = json.loads(host.localTestnetRequest('start'))
            self.assertTrue(pending['approval_pending'])
            host.localTestnetRequest('start')
            self.assertEqual(approvals, ['start'])
            self.assertEqual(api.calls, [])
            host.resume_local_testnet_operation('start')
            self.assertTrue(self.pump(lambda:api.calls and api.calls[-1][0]=='start',1))
            self.assertTrue(self.pump(lambda:json.loads(host.localTestnetStatus()).get('state')=='RUNNING',1))
            host.localTestnetRequest('probe')
            self.assertEqual(approvals, ['start','probe'])
            host.resume_local_testnet_operation('probe')
            self.assertTrue(self.pump(lambda:api.calls[-1][0]=='probe',1))
            self.pump(timeout=.1)
            host.localTestnetRequest('live')
            self.assertEqual(approvals,['start','probe','live'])
            host.resume_local_testnet_operation('live')
            self.assertTrue(self.pump(lambda:api.calls[-1][0]=='live',1))
            self.pump(timeout=.1)
            host.localTestnetRequest('stop')
            self.assertTrue(self.pump(lambda:api.calls[-1][0]=='stop',1))
            self.assertEqual(approvals, ['start','probe','live'])

    def test_cli_explicit_new_test_forwards_bounded_next_job_without_restart(self):
        api,cli=Facade(),self.cli()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['--count','20','--interval-seconds','5','new-live'],api=api),0)
        self.assertEqual(api.calls,[('new_live',dict(count=20,interval_seconds=5))])

    def test_stop_cancels_pending_approval_and_fences_delayed_start_callback(self):
        import backend
        api, host, callbacks, cancelled = Facade(), self.host(), [], []
        runtime = SimpleNamespace(submit=lambda name, callback: callbacks.append(callback) or '{}',
                                  snapshot=lambda:'{}', refresh=lambda:None, close=lambda:None)
        host._local_testnet_ui = runtime
        with patch.dict(sys.modules, {'backend.gg_local_testnet':api}), patch.object(backend,'gg_local_testnet',api,create=True):
            host.set_local_testnet_cancel_handler(lambda:cancelled.append(True))
            host.resume_local_testnet_operation('start')
            self.assertEqual(len(callbacks),1)
            host.localTestnetRequest('stop')
            callbacks[0]()
        self.assertEqual(cancelled,[True])
        self.assertEqual(api.calls,[('stop',{})])

    def test_backend_error_is_visible_without_leaking_raw_exception_text(self):
        import backend
        api, host = Facade(), self.host()
        api.start = lambda **kwargs: {'state':'ERROR','last_error':'LOCAL_TESTNET_START_FAILED'}
        api.stop = lambda: (_ for _ in ()).throw(ValueError('fixture private value'))
        with patch.dict(sys.modules, {'backend.gg_local_testnet':api}), patch.object(backend,'gg_local_testnet',api,create=True):
            host.resume_local_testnet_operation('start')
            self.assertTrue(self.pump(lambda:json.loads(host.localTestnetStatus()).get('ui_operation',{}).get('error')=='LOCAL_TESTNET_START_FAILED',1))
            value = json.loads(host.localTestnetRequest('stop'))
            self.assertEqual(value['last_error'],'LOCAL_TESTNET_STOP_FAILED')
            self.assertNotIn('fixture private value',json.dumps(value))

    def test_stop_during_inflight_start_uses_pinned_generation_and_postcheck(self):
        import backend
        api, host, callbacks = Facade(), self.host(), []
        entered, release = threading.Event(), threading.Event()
        runtime = SimpleNamespace(submit=lambda name, callback: callbacks.append(callback) or '{}',
            snapshot=lambda:'{}', refresh=lambda:None, close=lambda:None)
        host._local_testnet_ui = runtime
        def delayed_start(**kwargs):
            api.calls.append(('start',kwargs))
            entered.set()
            if not release.wait(2):
                raise RuntimeError('SYNTHETIC_START_BARRIER_TIMEOUT')
            api.value['state'] = 'RUNNING'
            return api.status()
        api.start = delayed_start
        outcome = []
        with patch.dict(sys.modules, {'backend.gg_local_testnet':api}), patch.object(backend,'gg_local_testnet',api,create=True):
            host.resume_local_testnet_operation('start')
            thread = threading.Thread(target=lambda:outcome.append(callbacks[0]()))
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                host.localTestnetRequest('stop')
            finally:
                release.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertEqual(api.calls[0],('start',{'expected_generation':0}))
        self.assertEqual([action for action,args in api.calls],['start','stop','stop'])
        self.assertEqual(outcome[0]['state'],'STOPPED')

    def test_real_panel_renders_four_running_nodes_and_control_contract(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        self.assertEqual(component.errors(), [], '\n'.join(e.toString() for e in component.errors()))
        panel = component.create()
        self.assertIsNotNone(panel)
        host = PanelHost()
        try:
            panel.setProperty('width',480)
            panel.setProperty('surfaceHost',host)
            self.pump()
            self.assertFalse(panel.property('running'))
            api = Facade()
            host.value = api.start()
            host.localTestnetUpdated.emit(json.dumps(host.value))
            self.pump()
            self.assertTrue(panel.property('running'))
            self.assertGreater(panel.property('implicitHeight'),100)
            self.assertEqual(host.actions, [])
            probe = panel.findChild(QObject,'localTestnetProbe')
            self.assertIsNotNone(probe)
            probe.clicked.emit()
            self.pump()
            self.assertEqual(host.actions,['probe'])
            items, pending = [], [panel]
            while pending:
                item = pending.pop()
                items.append(item)
                pending.extend(item.childItems())
            texts = [str(x.property('text')) for x in items if x.metaObject().indexOfProperty('text')>=0]
            self.assertTrue(any('Certifierad höjd: 3' in t for t in texts))
            self.assertTrue(all(any('Validator '+str(i+1) in t for t in texts) for i in range(4)))
            self.assertTrue(any('Fler datorer och mobiler' in t for t in texts))
        finally:
            panel.deleteLater()
            host.deleteLater()
            self.pump()
            del component
            del engine

    @staticmethod
    def worker_fixture(online=4, *, state=None, probe=None):
        # Execute the actual serializer without constructing a worker, opening
        # profiles, sampling a real runtime, publishing or starting processes.
        from backend.gg_local_testnet_worker import LocalTestnetEngine
        engine = object.__new__(LocalTestnetEngine)
        engine._probe_running = False
        engine._cancel = threading.Event()
        engine._probe_gate = threading.Lock()
        engine._probe_gate.acquire()
        engine.runtimes = [object() if i < online else None for i in range(4)]
        engine._sampled = [time.monotonic()] * 4
        engine._publishers = [None] * 4
        engine._observation_warnings = [''] * 4
        engine._visualization_warnings = [''] * 4
        engine._last_visualization = -float('inf')
        engine._views = [dict(state='READY', node_ready=True, connection_state='CONNECTED', consensus_signing=True,
            certificate_height=42+i, certified_time_ns=str(time.time_ns()),certificate_time_ns=str(time.time_ns()),certified_blocks=2, certified_transactions=1,
            protocol_network={'last_error':'', 'operator_start':True}) for i in range(4)]
        engine._state = state or 'STARTING'
        engine._manifest = {'chain_id':'synthetic-worker-chain','genesis_hash':'synthetic-public-genesis'}
        engine._probe = probe
        engine._live = None
        engine._live_running = False
        engine._error = ''
        try:
            return engine.status()
        finally:
            engine._probe_gate.release()

    def test_worker_degraded_waiting_and_stop_pending_keep_stop_and_block_start(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel = component.create()
        self.assertIsNotNone(panel)
        host = PanelHost()
        try:
            panel.setProperty('width',480)
            panel.setProperty('surfaceHost',host)
            cases = [self.worker_fixture(3), self.worker_fixture(2), self.worker_fixture(state='STOP_PENDING'),
                     dict(self.worker_fixture(state='ERROR'),helper_alive=True),
                     dict(self.worker_fixture(),live=False,helper_alive=True)]
            self.assertEqual([case['state'] for case in cases[:3]], ['DEGRADED','WAITING_FOR_QUORUM','STOP_PENDING'])
            for value in cases:
                with self.subTest(state=value['state'], live=value.get('live')):
                    host.value = value
                    host.localTestnetUpdated.emit(json.dumps(value))
                    self.pump()
                    self.assertTrue(panel.property('ownsRuntime'))
                    self.assertTrue(panel.findChild(QObject,'localTestnetStop').property('enabled'))
                    self.assertFalse(panel.findChild(QObject,'localTestnetStart').property('enabled'))
                    if value['state'] in ('WAITING_FOR_QUORUM','STOP_PENDING','ERROR') or value.get('live') is False:
                        self.assertFalse(panel.findChild(QObject,'localTestnetProbe').property('enabled'))
            self.assertEqual(host.actions, [])
        finally:
            panel.deleteLater(); host.deleteLater(); self.pump()
            del component
            del engine

    def test_actual_worker_certificate_and_probe_states_are_rendered(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel = component.create()
        self.assertIsNotNone(panel)
        host = PanelHost()
        def texts():
            pending, items = [panel], []
            while pending:
                item = pending.pop(); items.append(item); pending.extend(item.childItems())
            return [str(item.property('text')) for item in items if item.metaObject().indexOfProperty('text') >= 0]
        try:
            panel.setProperty('width',480)
            panel.setProperty('surfaceHost',host)
            host.value = self.worker_fixture(probe={'state':'VERIFIED','current_revalidated':True,'receipt_outcome':'APPLIED'})
            self.assertEqual(host.value['validators'],4)
            self.assertNotIn('height',host.value['nodes'][0])
            host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
            shown = texts()
            self.assertIn('Överföring verifierad',shown)
            self.assertIn('Certifierad höjd: 42',shown)
            self.assertTrue(all(any('Node '+chr(65+i)+': READY · höjd '+str(42+i) == text for text in shown) for i in range(4)))
            for state, label in (('IN_PROGRESS','Överföringsprov pågår'),('INCOMPLETE','Överföringsprov ofullständigt')):
                host.value = self.worker_fixture(probe={'state':state})
                host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
                self.assertIn(label,texts())
                self.assertNotIn('Överföringsprov ej kört',texts())
            host.value = self.worker_fixture(probe={'state':'VERIFIED','current_revalidated':False})
            host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
            self.assertIn('Överföring tidigare verifierad · återverifiering väntar',texts())
        finally:
            panel.deleteLater(); host.deleteLater(); self.pump()
            del component
            del engine

    def test_crypto_dag_integration_keeps_existing_evm_testnet_separate(self):
        source = (ROOT/'qml/components/OmniSurface.qml').read_text(encoding='utf-8')
        dag = source.split('id:dagComponent',1)[1].split('id: consensusComponent',1)[0]
        self.assertNotIn('LocalTestnetPanel',dag)
        self.assertIn('GGParallelDagDashboard',dag)
        self.assertIn('GGTestnetDashboard',source.split('id: testnetComponent',1)[1])

    def test_crypto_dag_matches_original_dashboard_geometry_with_saved_live_receipts(self):
        state = dict(assets=[], parallel_dag=dict(state='STOPPED', producer_count=8))
        names = ['dagMainViewport', 'dagMainLayout', 'dagModeControls', 'dagPrimaryControls',
                 'dagMeasurementsViewport', 'dagRelationsViewport', 'dagAccountsViewport',
                 'dagHistoryViewport', 'dagTransferViewport']
        for width, height in [(975,630), (1050,650), (480,550)]:
            with self.subTest(size=(width,height)):
                engine = QQmlEngine()
                host = PanelHost()
                host.value.update(last_error='GG_LOCAL_TESTNET_LIVE_RECEIPT_TIMEOUT',
                    live_workload=dict(state='INCOMPLETE',completed=5,requested=60,
                        latest_receipts=[dict(receipt_outcome='APPLIED',certificate_height=4203,
                            sender_address='d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a',
                            recipient_address='3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c')]))
                warnings = []
                engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
                windows, items, components = [], [], []
                try:
                    for filename in ['OmniSurface.qml', 'GGParallelDagDashboard.qml']:
                        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components'/filename)))
                        components.append(component)
                        properties = dict(width=width,height=height,state=state,surfaceHost=host)
                        if filename == 'OmniSurface.qml':
                            properties['page'] = 'DAG'
                        item = component.createWithInitialProperties(properties)
                        self.assertIsNotNone(item,[error.toString() for error in component.errors()])
                        items.append(item)
                        window = QQuickWindow()
                        windows.append(window)
                        window.resize(width,height)
                        item.setParentItem(window.contentItem())
                        window.show()
                    self.pump(timeout=.08)
                    integrated = items[0].findChild(QQuickItem,'parallelDagDashboard')
                    baseline = items[1]
                    self.assertIsNotNone(integrated)
                    self.assertEqual((integrated.x(),integrated.y(),integrated.width(),integrated.height()),
                                     (0,0,width,height))
                    self.assertIsNone(items[0].findChild(QObject,'localTestnetPanel'))
                    for name in names:
                        actual, expected = integrated.findChild(QQuickItem,name), baseline.findChild(QQuickItem,name)
                        self.assertIsNotNone(actual,name)
                        self.assertIsNotNone(expected,name)
                        self.assertEqual(actual.isVisible(),expected.isVisible(),name)
                        a, b = actual.mapToItem(integrated,QPointF()), expected.mapToItem(baseline,QPointF())
                        for left,right in zip((a.x(),a.y(),actual.width(),actual.height()),
                                              (b.x(),b.y(),expected.width(),expected.height())):
                            self.assertAlmostEqual(left,right,places=3,msg=name)
                    layout = integrated.findChild(QQuickItem,'dagMainLayout')
                    self.assertEqual(layout.property('desktop'),width>=620)
                    self.assertEqual(host.actions,[])
                    self.assertEqual(host.status_reads,0,'the removed panel must not poll or alter layout')
                    self.assertFalse([w for w in warnings if any(s in w for s in
                        ['ReferenceError','TypeError','Unable to assign','Binding loop'])],warnings)
                finally:
                    for window in windows:
                        window.close()
                    for item in items:
                        item.setParentItem(None)
                        item.deleteLater()
                    for window in windows:
                        window.deleteLater()
                    host.deleteLater()
                    self.pump()
                    components.clear()
                    engine.deleteLater()
                    self.pump()

    def test_live_panel_routes_once_then_shows_verified_receipts_and_full_0x_accounts(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel = component.create()
        self.assertIsNotNone(panel, '\n'.join(error.toString() for error in component.errors()))
        host = PanelHost()
        sender = 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        recipient = '3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c'
        receipt = dict(receipt_outcome='APPLIED',certificate_height=77,
            sender_address=sender,recipient_address=recipient,amount_atomic='1000000',before_nonce=1,after_nonce=2)
        try:
            panel.setProperty('width',600)
            host.value = dict(Facade().start(),live=True,helper_alive=True)
            panel.setProperty('surfaceHost',host); self.pump()
            button = panel.findChild(QObject,'localTestnetLive')
            self.assertTrue(button.property('enabled'))
            button.clicked.emit(); self.pump()
            self.assertEqual(host.actions,['live'])
            host.value = dict(host.value,live_workload=dict(state='RUNNING',phase='WAITING_INTERVAL',
                completed=1,requested=60,current_revalidated=True,latest_receipts=[receipt]))
            host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
            self.assertFalse(button.property('enabled'))
            self.assertFalse(panel.findChild(QObject,'localTestnetProbe').property('enabled'))
            self.assertTrue(panel.findChild(QObject,'localTestnetStop').property('enabled'))
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveProgress').property('text'),
                'Liveprov pågår · 1 / 60 verifierade betalningar')
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveReceipt').property('text'),
                'Senaste kvitto: APPLIED · certifikat 77')
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveAddresses').property('text'),
                'Från 0x'+sender+'\nTill 0x'+recipient)
            self.assertEqual(host.value['live_workload']['latest_receipts'][0]['sender_address'],sender)
            host.value['live_workload'].update(state='COMPLETE',phase='COMPLETE',completed=60)
            host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
            self.assertFalse(button.property('enabled'))
            self.assertEqual(button.property('text'),'Liveprov klart')
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveProgress').property('text'),
                'Liveprov klart · 60 / 60 verifierade betalningar')
            host.value.update(state='STOPPED',live=False,helper_alive=False)
            host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveReceipt').property('text'),
                'Historiskt kvitto: APPLIED · certifikat 77')
            self.assertTrue(panel.findChild(QObject,'localTestnetLiveProgress').property('text').startswith('Tidigare liveprov klart'))
            self.assertEqual(host.actions,['live'])
        finally:
            panel.deleteLater(); host.deleteLater(); self.pump()
            del component
            del engine

    def test_live_panel_refuses_to_invent_progress_or_an_applied_receipt(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel = component.create()
        self.assertIsNotNone(panel)
        host = PanelHost()
        try:
            panel.setProperty('width',600); panel.setProperty('surfaceHost',host)
            for completed,requested in ((61,60),(-1,60),('1',60),(1,101),(1.5,60)):
                with self.subTest(completed=completed,requested=requested):
                    host.value = dict(Facade().start(),live_workload=dict(state='RUNNING',
                        completed=completed,requested=requested,latest_receipts=[dict(receipt_outcome='MEMPOOL_ACCEPTED',certificate_height=4)]))
                    host.localTestnetUpdated.emit(json.dumps(host.value)); self.pump()
                    self.assertEqual(panel.findChild(QObject,'localTestnetLiveProgress').property('text'),
                        'Liveprov pågår · verifierade räknare saknas')
                    self.assertEqual(panel.findChild(QObject,'localTestnetLiveReceipt').property('text'),
                        'Senaste verifierade kvitto saknas')
                    self.assertFalse(panel.findChild(QObject,'localTestnetLiveAddresses').property('visible'))
        finally:
            panel.deleteLater(); host.deleteLater(); self.pump()
            del component
            del engine

    def test_native_dashboard_displays_full_0x_account_without_mutating_raw_source(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/GGParallelDagDashboard.qml')))
        dashboard = component.create()
        self.assertIsNotNone(dashboard, '\n'.join(error.toString() for error in component.errors()))
        address = 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        source = dict(parallel_dag=dict(state='RUNNING',mode='FINANCIAL_SDK_CERTIFIED_VIEW',
            protocol_network={'source_profile':'FixtureOwner','node_role':'VALIDATOR'},
            own_financial_accounts=[dict(address=address,display_address='0x'+address,
                exists=True,balance_atomic='123456789012345678901234567890',nonce='1',certificate_height=4)]))
        try:
            dashboard.setProperty('width',1000); dashboard.setProperty('height',700)
            dashboard.setProperty('state',source); self.pump()
            fact = dashboard.findChild(QObject,'dagFinancialAccountAddress')
            self.assertIsNotNone(fact)
            self.assertEqual(fact.property('value'),'0x'+address)
            self.assertEqual(source['parallel_dag']['own_financial_accounts'][0]['address'],address)
        finally:
            dashboard.deleteLater(); self.pump()
            del component
            del engine

    def test_native_dashboard_shows_only_measured_recovery_step_progress(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/GGParallelDagDashboard.qml')))
        dashboard = component.create()
        self.assertIsNotNone(dashboard, '\n'.join(error.toString() for error in component.errors()))
        recovery = dict(schema='gg.owned.recovery-observation.v1', requested_role='VALIDATOR',
            basis='LOCAL_OWNED_NATIVE_PIPE_REPORT', phase='VERIFY_HISTORY', work_done='1250',
            processed_height='17', verified_through=None, last_error='', node_ready=False,
            full_original_audit_completed=False, snapshot_trust_used=False,
            certificate_is_network_liveness=False, network_contact_asserted=False, consensus_signing=False)
        network = dict(node_role='VALIDATOR', recovery_startup=recovery)
        source = dict(parallel_dag=dict(state='RECOVERING', mode='FINANCIAL_SDK_CERTIFIED_VIEW',
            protocol_network=network, observation=dict(stale=False)))

        def show(step, *, stale=False, **changes):
            view = copy.deepcopy(source)
            current = view['parallel_dag']
            current['observation']['stale'] = stale
            current['protocol_network']['recovery_startup'].update(changes)
            if step is not None:
                current['protocol_network']['recovery_step_progress'] = step
            dashboard.setProperty('state', engine.evaluate('('+json.dumps(view)+')'))
            self.app.processEvents()

        try:
            dashboard.setProperty('width', 1000); dashboard.setProperty('height', 700)
            measure = dict(step='STORE_RECORDS', done='1250', total='2500')
            show(measure)
            progress = dashboard.findChild(QObject, 'dagArchiveStepProgress')
            self.assertIsNotNone(progress)
            self.assertTrue(progress.property('visible'))
            title = dashboard.findChild(QObject, 'dagArchiveStepTitle')
            percent = dashboard.findChild(QObject, 'dagArchiveStepPercent')
            counts = dashboard.findChild(QObject, 'dagArchiveStepCounts')
            bar = dashboard.findChild(QObject, 'dagArchiveStepBar')
            fill = dashboard.findChild(QObject, 'dagArchiveStepFill')
            height = dashboard.findChild(QObject, 'dagArchiveStartupProgress')
            self.assertEqual(title.property('text'), 'Kontrollerar lokala poster')
            self.assertEqual(percent.property('text'), '50 %')
            self.assertEqual(counts.property('text'), '1 250 / 2 500')
            self.assertGreater(bar.property('width'), 0)
            self.assertAlmostEqual(fill.property('width') / bar.property('width'), .5)
            self.assertEqual(height.property('value'), '17 / —')

            show(dict(step='FLOOR_CATCHUP', done='3', total='4'), phase='SDK_START')
            self.assertTrue(progress.property('visible'))
            self.assertEqual(title.property('text'), 'Verifierar fram till sparat certifikat')
            self.assertEqual(percent.property('text'), '75 %')
            show(dict(measure, done='9223372036854775806', total='9223372036854775807'))
            self.assertEqual(percent.property('text'), '99 %')
            show(dict(measure, done='4611686018427387903', total='9223372036854775807'))
            self.assertEqual(percent.property('text'), '49 %')
            show(dict(measure, done='2500'))
            self.assertEqual(percent.property('text'), '100 %')
            show(measure, stale=True)
            self.assertFalse(progress.property('visible'))
            for invalid in (None, dict(measure, extra=True), dict(measure, total='0'), dict(measure, done='2501'), dict(measure, done=1250),
                    dict(measure, step='FLOOR_CATCHUP'), dict(measure, done='9223372036854775807', total='9223372036854775806')):
                with self.subTest(invalid=invalid):
                    show(invalid)
                    self.assertFalse(progress.property('visible'))
                    self.assertEqual(height.property('value'), '17 / —')
            show(measure, phase='READY', node_ready=True, verified_through='23', full_original_audit_completed=True)
            self.assertFalse(progress.property('visible'))
            self.assertEqual(height.property('value'), '17 / 23')
        finally:
            dashboard.deleteLater(); self.pump()
            del component
            del engine

    def test_recovery_button_requires_identified_job_and_current_network(self):
        engine=QQmlEngine()
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel=component.create()
        self.assertIsNotNone(panel)
        host=PanelHost()
        try:
            host.value=dict(state='RUNNING',helper_alive=True,live=True,nodes=[],
                live_workload=dict(state='INCOMPLETE',completed=0,requested=60,recoverable=True))
            panel.setProperty('surfaceHost',host);self.pump()
            button=panel.findChild(QObject,'localTestnetRecover')
            self.assertTrue(button.property('enabled'))
            panel.request('recover')
            self.assertEqual(host.actions,['recover'])
            host.value['live_workload']['recoverable']=False
            host.localTestnetUpdated.emit(json.dumps(host.value));self.pump()
            self.assertFalse(button.property('enabled'))
            host.value.update(live=False,clock_sync_pending=True)
            host.localTestnetUpdated.emit(json.dumps(host.value));self.pump()
            self.assertFalse(button.property('enabled'))
            self.assertEqual(panel.findChild(QObject,'localTestnetState').property('text'),'Synkroniserar verifierad tid')
        finally:
            panel.deleteLater();host.deleteLater();self.pump()
            del component
            del engine

    def test_dead_helper_during_live_job_does_not_lock_restart_or_claim_running_work(self):
        engine = QQmlEngine()
        component = QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/LocalTestnetPanel.qml')))
        panel = component.create()
        self.assertIsNotNone(panel)
        host = PanelHost()
        try:
            host.value = dict(state='STOPPED',helper_alive=False,live=False,nodes=[],
                live_workload=dict(state='RUNNING',completed=2,requested=60,latest_receipts=[]))
            panel.setProperty('width',600); panel.setProperty('surfaceHost',host); self.pump()
            self.assertFalse(panel.property('liveWorkloadRunning'))
            self.assertTrue(panel.findChild(QObject,'localTestnetStart').property('enabled'))
            self.assertFalse(panel.findChild(QObject,'localTestnetLive').property('enabled'))
            self.assertEqual(panel.findChild(QObject,'localTestnetLiveProgress').property('text'),
                'Liveprov avbrutet · 2 / 60 verifierade betalningar')
        finally:
            panel.deleteLater(); host.deleteLater(); self.pump()
            del component
            del engine


if __name__ == '__main__':
    unittest.main()
