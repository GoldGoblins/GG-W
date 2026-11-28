"""Remembered-session recovery presentation; no node, transport or signing."""
import ast
from copy import deepcopy
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
import unittest

from backend import terminal_menu

ROOT=Path(__file__).resolve().parents[1]


class ReconnectService:
    def __init__(self,role='LIGHT'):
        self.calls=[]
        self.state={'node_ready':True,'connection_state':'CONNECTED','lan':{'connection_state':'CONNECTED'},
            'certified_transactions':'87','protocol_network':{'active':True,'node_role':role,
                'source_profile':'PublicOwner','native_profile':'PublicClient','connection_generation':4,
                'connection':{'connection_id':'opaque-current','label':'Public TESTNET','role':role}}}
    def dispatch(self,name,args):
        self.calls.append((name,deepcopy(args)))
        return deepcopy(self.state)
    def request_stop(self):self.calls.append(('request_stop',{}))


class ReconnectPresentationTests(unittest.TestCase):
    def menu(self,service,replies):
        answers=iter(replies);rows=[]
        terminal_menu.run(service,read=lambda _:next(answers),write=rows.append)
        return '\n'.join(rows)

    def test_manual_reconnect_uses_only_current_saved_light_or_replica(self):
        for role in ('LIGHT','REPLICA'):
            with self.subTest(role=role):
                service=ReconnectService(role);text=self.menu(service,['18','0'])
                self.assertEqual(service.calls,[('protocol.status',{}),('protocol.reconnect',
                    {'connection':'opaque-current','role':role,'expected_generation':4})])
                self.assertNotIn('opaque-current',text)
        for role in ('LIGHT','VALIDATOR'):
            service=ReconnectService(role)
            if role=='LIGHT':service.state['protocol_network'].pop('connection')
            text=self.menu(service,['18','0'])
            self.assertIn('Anslut som Light',text)
            self.assertFalse(any(name=='protocol.reconnect' for name,_ in service.calls))

    def test_active_recovery_hides_cached_ready_prevents_duplicates_and_stops_first(self):
        service=ReconnectService()
        service.state['protocol_network']['reconnection']={'state':'VERIFYING','automatic':True,'attempt':2,'max_attempts':3}
        text=self.menu(service,['3','18','6','0'])
        self.assertIn('Automatisk återanslutning · försök 2 av 3 · verifierar nätverksbevis',text)
        self.assertNotIn('Ansluten och verifierad',text);self.assertNotIn('Verifierade betalningar: 87',text)
        self.assertFalse(any(name=='protocol.reconnect' for name,_ in service.calls))
        self.assertLess(service.calls.index(('request_stop',{})),service.calls.index(('protocol.node_stop',{})))

    def adapter(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<reconnect adapter>','exec'),scope)
        return scope['networkConnectionRequest']

    def test_queued_reconnect_is_cancelled_before_dispatch_by_priority_disconnect(self):
        service=ReconnectService();queued=[]
        ui=SimpleNamespace(submit=lambda name,callback:queued.append(callback) or '{}',
            interrupt=lambda name,callback:queued.append(callback) or '{}')
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=self.adapter()
        request(host,'reconnect',json.dumps({'connection':'opaque-current','role':'LIGHT','expected_generation':4}))
        request(host,'disconnect','{}')
        self.assertEqual(service.calls,[('request_stop',{})])
        for callback in queued:callback()
        self.assertFalse(any(name=='protocol.reconnect' for name,_ in service.calls))
        self.assertIn(('protocol.node_stop',{}),service.calls)

    def test_host_alias_forwards_one_shared_reconnect_without_economic_commands(self):
        service=ReconnectService()
        ui=SimpleNamespace(submit=lambda name,callback:json.dumps(callback()))
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        values={'connection':'opaque-current','role':'LIGHT','expected_generation':4}
        self.adapter()(host,'reconnect',json.dumps(values))
        self.assertEqual(service.calls,[('protocol.reconnect',values)])

    def test_qt_retry_progress_no_automatic_dispatch_and_cancel_without_node(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtCore import QObject,QMetaObject,QUrl,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.calls=[]
                state=ReconnectService().state;state['protocol_network'].update(active=False,node_role=None,
                    reconnection={'state':'VERIFYING','automatic':True,'attempt':2,'max_attempts':3})
                self.value={'snapshot':state,'choices':{'connections':[{'id':'opaque-current','label':'Public TESTNET','limits':{}}]},'ui_operation':{}}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                self.calls.append((action,json.loads(raw)))
                self.value['ui_operation']={'name':'protocol.'+action,'state':'running'}
                return json.dumps(self.value)
        host=Host();engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolConnectionPopup.qml')))
        popup=component.createWithInitialProperties({'surfaceHost':host})
        self.assertIsNotNone(popup,[error.toString() for error in component.errors()]);window=QQuickWindow()
        def pump():
            end=time.monotonic()+.08
            while time.monotonic()<end:app.processEvents()
        try:
            window.resize(1000,900);popup.setParentItem(window.contentItem());window.show()
            QMetaObject.invokeMethod(popup,'open');pump()
            self.assertEqual(host.calls,[]);self.assertFalse(popup.property('connected'))
            self.assertTrue(popup.findChild(QQuickItem,'connectionSpinner').property('running'))
            self.assertFalse(popup.findChild(QQuickItem,'connectionReconnect').property('enabled'))
            self.assertEqual(popup.findChild(QQuickItem,'connectionDisconnect').property('text'),'Avbryt')
            self.assertTrue(popup.findChild(QQuickItem,'connectionDisconnect').property('enabled'))
            self.assertIn('försök 2 av 3',popup.findChild(QQuickItem,'connectionStatus').property('text'))
            QMetaObject.invokeMethod(popup,'reconnect');pump();self.assertEqual(host.calls,[])
            state=host.value['snapshot'];state.update(node_ready=False,connection_state='DISCONNECTED',lan={'connection_state':'DISCONNECTED'})
            state['protocol_network']['reconnection'].update(state='FAILED',attempt=3)
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionReconnect').property('enabled'))
            QMetaObject.invokeMethod(popup,'reconnect');pump()
            self.assertEqual(host.calls,[('reconnect',{'connection':'opaque-current','role':'LIGHT','expected_generation':4})])
            QMetaObject.invokeMethod(popup,'reconnect');pump();self.assertEqual(len(host.calls),1)
            host.value['ui_operation']={};state.update(node_ready=True,connection_state='CONNECTED',lan={'connection_state':'CONNECTED'})
            state['protocol_network'].update(active=True,node_role='LIGHT')
            state['protocol_network']['reconnection'].update(state='RESTORED',attempt=1)
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(popup.property('connected'));self.assertFalse(popup.findChild(QQuickItem,'connectionSpinner').property('running'))
            state['protocol_network']['node_role']='VALIDATOR'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertFalse(popup.findChild(QQuickItem,'connectionReconnect').isVisible())
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();app.processEvents()


if __name__=='__main__':unittest.main()
