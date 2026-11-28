"""Public onboarding presentation fixtures; no filesystem setup or actors."""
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


def reviewed():
    return {'state':'JOIN_REVIEW','review_id':'PUBLIC-review-handle','label':'DAGoblin TESTNET',
        'environment':'TESTNET','role':'LIGHT','validator_count':4,'wallet_created':False,
        'node_started':False,'host_acceptance_required':True,'local_route_only':True}


def prepared():
    return {'state':'PREPARED','connection':'PUBLIC-saved-id','client_card_path':'PUBLIC/client-card.json',
        'role':'LIGHT','node_started':False,'wallet_created':False,'private_keys_exported':False,
        'host_acceptance_required':True}


class JoinService:
    def __init__(self):
        self.calls=[];self.state={'node_ready':False,'protocol_network':{'active':False,'connection_generation':0}}
    def dispatch(self,name,args):
        self.calls.append((name,deepcopy(args)))
        if name=='protocol.status':return deepcopy(self.state)
        if name=='protocol.join_review':return reviewed()
        if name=='protocol.join_confirm':
            self.state['protocol_network']['source_profile']='PUBLIC-new-idle-owner'
            return prepared()
        return {'state':'CANCELLED'}


class JoinMenuTests(unittest.TestCase):
    def run_menu(self,replies):
        service=JoinService();rows=[];answers=iter(replies)
        def read(_):
            value=next(answers)
            if isinstance(value,BaseException):raise value
            return value
        terminal_menu.run(service,read=read,write=rows.append)
        return service,'\n'.join(rows)

    def test_default_label_prepares_once_and_prints_only_public_card_path(self):
        service,text=self.run_menu(['14','PUBLIC/bootstrap.json','PUBLIC/endpoint.json','','ja','0'])
        calls=[(name,args) for name,args in service.calls if name!='protocol.status']
        self.assertEqual(calls,[('protocol.join_review',{'bootstrap_path':'PUBLIC/bootstrap.json',
            'endpoint_path':'PUBLIC/endpoint.json','label':'DAGoblin TESTNET'}),
            ('protocol.join_confirm',{'review_id':'PUBLIC-review-handle'})])
        self.assertIn('4',text);self.assertIn('TESTNET · Light',text)
        self.assertIn('PUBLIC/client-card.json',text);self.assertIn('värd',text)
        self.assertIn('För en annan dator',text)
        self.assertNotIn('PUBLIC-review-handle',text);self.assertNotIn('PUBLIC-saved-id',text)
        self.assertFalse(any(name in ('protocol.connect','protocol.wallet_prepare','protocol.node_start') for name,_ in service.calls))

    def test_no_and_eof_cancel_without_preparing(self):
        for answer in ('nej',EOFError()):
            with self.subTest(answer=type(answer).__name__):
                service,_=self.run_menu(['14','PUBLIC/bootstrap.json','PUBLIC/endpoint.json','Public label',answer,'0'])
                self.assertIn(('protocol.join_cancel',{'review_id':'PUBLIC-review-handle'}),service.calls)
                self.assertFalse(any(name=='protocol.join_confirm' for name,_ in service.calls))


class JoinHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<join adapter>','exec'),scope)
        cls.request=staticmethod(scope['networkConnectionRequest'])

    def host(self):
        service=JoinService()
        ui=SimpleNamespace(try_submit=lambda name,callback:(True,json.dumps(callback())),
            interrupt=lambda name,callback:json.dumps(callback()))
        service.request_stop=lambda:None
        return SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui),service

    def test_idle_owner_adoption_preserves_prepared_result_without_starting_node(self):
        host,service=self.host()
        self.request(host,'join_review',json.dumps({'bootstrap_path':'PUBLIC/bootstrap.json','endpoint_path':'PUBLIC/endpoint.json',
            'label':'DAGoblin TESTNET','expected_generation':0}))
        values=json.dumps({'review_id':'PUBLIC-review-handle','expected_generation':0})
        self.request(host,'join_confirm',values)
        self.assertEqual(host._network_join_result['state'],'PREPARED')
        self.assertEqual(host._network_join_completion_target[1][2],'PUBLIC-new-idle-owner')
        self.request(host,'join_confirm',values)
        self.assertEqual(sum(name=='protocol.join_confirm' for name,_ in service.calls),1)
        self.assertFalse(any(name=='protocol.connect' for name,_ in service.calls))

    def test_generation_change_denies_the_review_handle(self):
        host,service=self.host()
        self.request(host,'join_review',json.dumps({'bootstrap_path':'PUBLIC/bootstrap.json','endpoint_path':'PUBLIC/endpoint.json',
            'label':'DAGoblin TESTNET','expected_generation':0}))
        service.state['protocol_network']['connection_generation']=1
        self.request(host,'join_confirm',json.dumps({'review_id':'PUBLIC-review-handle','expected_generation':0}))
        self.assertFalse(any(name=='protocol.join_confirm' for name,_ in service.calls))
        self.assertEqual(host._network_join_result['error'],'GG_PROTOCOL_JOIN_SOURCE_CHANGED')


class JoinPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])

    def test_empty_catalog_offers_optional_preparation_and_never_connects(self):
        from PySide6.QtCore import QObject,QMetaObject,QUrl,Signal,Slot
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.calls=[];self.value={'choices':{'connections':[]},'snapshot':JoinService().state,
                    'ui_operation':{},'join_result_revision':0}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                self.calls.append((action,json.loads(raw)));self.value['join_result_revision']+=1
                self.value['join_result']=reviewed() if action=='join_review' else prepared() if action=='join_confirm' else {'state':'CANCELLED'}
                if action=='join_confirm':
                    self.value['snapshot']['protocol_network']['source_profile']='PUBLIC-new-idle-owner'
                    self.value['choices']['connections']=[{'id':'PUBLIC-saved-id','label':'DAGoblin TESTNET','limits':{}}]
                return json.dumps(dict(self.value,request_accepted=True))
        host=Host();engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolConnectionPopup.qml')))
        popup=component.createWithInitialProperties({'surfaceHost':host})
        self.assertIsNotNone(popup,[error.toString() for error in component.errors()])
        window=QQuickWindow()
        def pump():
            end=time.monotonic()+.07
            while time.monotonic()<end:self.app.processEvents()
        try:
            window.resize(1000,1000);popup.setParentItem(window.contentItem());window.show()
            QMetaObject.invokeMethod(popup,'open');pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionJoinToggle').isVisible())
            self.assertFalse(popup.findChild(QQuickItem,'connectionJoinReview').isVisible())
            popup.setProperty('joinOpen',True)
            popup.findChild(QQuickItem,'connectionJoinBootstrap').setProperty('text','PUBLIC/bootstrap.json')
            popup.findChild(QQuickItem,'connectionJoinEndpoint').setProperty('text','PUBLIC/endpoint.json')
            QMetaObject.invokeMethod(popup,'reviewJoin');pump()
            self.assertEqual([name for name,_ in host.calls],['join_review'])
            self.assertTrue(popup.findChild(QQuickItem,'connectionJoinConfirm').isVisible())
            QMetaObject.invokeMethod(popup,'confirmJoin');pump()
            self.assertEqual([name for name,_ in host.calls],['join_review','join_confirm'])
            self.assertIn('PUBLIC/client-card.json',popup.findChild(QQuickItem,'connectionJoinCard').property('text'))
            self.assertTrue(popup.findChild(QQuickItem,'connectionJoinCard').isVisible())
            QMetaObject.invokeMethod(popup,'confirmJoin');pump()
            self.assertEqual(sum(name=='join_confirm' for name,_ in host.calls),1)
            QMetaObject.invokeMethod(popup,'close');pump()
            self.assertFalse(popup.findChild(QQuickItem,'connectionJoinToggle').isVisible())
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();self.app.processEvents()


if __name__=='__main__':unittest.main()
