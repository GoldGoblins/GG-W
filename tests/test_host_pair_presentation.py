"""Manual host pairing presentation; public fixtures, no nodes or signing."""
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


class HostService:
    def __init__(self):
        self.calls=[];self.mode='ADD';self.relay_ready=True
        self.state={'node_ready':True,'environment':'TESTNET','genesis_hash':'a'*64,'lan':{'connection_state':'CONNECTED'},
            'protocol_network':{'active':True,'node_role':'VALIDATOR','source_profile':'PublicOwner',
                'native_profile':'PublicValidator','connection_generation':4}}
    def dispatch(self,name,args):
        self.calls.append((name,deepcopy(args)))
        if name=='protocol.status':return deepcopy(self.state)
        if name=='protocol.host_clients':return {'clients':[{'id':'opaque-phone','label':'Telefon','role':'LIGHT'},
            {'id':'opaque-tablet','label':'Surfplatta','role':'LIGHT'}],'relay_ready':self.relay_ready,
            'resume_available':not self.relay_ready,'server_host':'192.0.2.1','server_port':51830}
        if name=='protocol.host_resume':
            self.relay_ready=True
            return {'state':'HOST_RELAY_RESUMED','relay_ready':True}
        if name in ('protocol.host_pair_review','protocol.host_remove_review'):
            self.mode='REMOVE' if name=='protocol.host_remove_review' else 'ADD'
            queue_slot=args.get('payment_queue_slot')
            return {'state':'HOST_PAIR_REVIEW','review_id':'opaque-review','label':'Surfplatta' if self.mode=='REMOVE' else 'Telefon',
                'role':'EXISTING' if self.mode=='REMOVE' else 'LIGHT','mode':self.mode,'relay_restart_required':True,
                'wallet_creation_allowed':args.get('proof_only') is not True and queue_slot is None,
                'payments_allowed':queue_slot is not None,'deferred_payment_queue':queue_slot is not None,
                'producer_slot':queue_slot,'no_consensus_authority':True,'local_route_only':False}
        if name=='protocol.host_pair_confirm':
            self.state['protocol_network']['revision']=99  # A relay restart leaves the node/owner identity intact.
            return {'state':'REMOVED' if self.mode=='REMOVE' else 'PAIRED','relay_ready':True,
                'bootstrap_path':'PUBLIC/bootstrap.json','endpoint_path':'PUBLIC/endpoint.json','no_consensus_authority':True}
        if name=='protocol.host_invite_export':return {'state':'INVITATION_EXPORTED','listener_started':False,
            'bootstrap_path':'PUBLIC/bootstrap.json','endpoint_path':'PUBLIC/endpoint.json','local_route_only':False}
        return {'state':'CANCELLED'}


class HostPairPresentationTests(unittest.TestCase):
    def menu(self,replies,service=None):
        service=service or HostService();values=iter(replies);rows=[]
        def read(_):
            value=next(values)
            if isinstance(value,BaseException):raise value
            return value
        terminal_menu.run(service,read=read,write=rows.append)
        return service,'\n'.join(rows)

    def test_pairing_reviews_exact_permissions_then_confirms_without_other_start(self):
        service,text=self.menu(['15','PUBLIC/client-card.json','','','','ja','0'])
        calls=[row for row in service.calls if row[0]!='protocol.status']
        self.assertEqual(calls,[('protocol.host_pair_review',{'client_card_path':'PUBLIC/client-card.json'}),
            ('protocol.host_pair_confirm',{'review_id':'opaque-review'})])
        self.assertIn('Skapa wallet: tillåtet',text);self.assertIn('Skicka betalningsoriginal: inte tillåtet',text)
        self.assertIn('GG och fullnoden startas inte om',text)
        class Unavailable(HostService):
            def dispatch(self,name,args):
                value=super().dispatch(name,args)
                if name=='protocol.host_pair_confirm':value['relay_ready']=False
                return value
        _,text=self.menu(['15','PUBLIC/client-card.json','','','','ja','0'],Unavailable())
        self.assertIn('inte tillgängligt',text);self.assertNotIn('Den kan ansluta som Light',text)
        self.assertIn('PUBLIC/bootstrap.json',text);self.assertIn('PUBLIC/endpoint.json',text)
        self.assertNotIn('opaque-',text)

    def test_cancel_eof_and_numbered_removal_keep_ids_internal(self):
        for answer in ('nej',EOFError()):
            with self.subTest(answer=type(answer).__name__):
                service,_=self.menu(['15','PUBLIC/client-card.json','','','',answer,'0'])
                self.assertIn(('protocol.host_pair_cancel',{'review_id':'opaque-review'}),service.calls)
                self.assertFalse(any(name=='protocol.host_pair_confirm' for name,_ in service.calls))
        service,text=self.menu(['16','2','ja','0'])
        self.assertIn(('protocol.host_remove_review',{'client_id':'opaque-tablet'}),service.calls)
        self.assertIn('Surfplatta',text);self.assertNotIn('opaque-',text)
        self.assertIn('Konfigurerad klient',text)

    def test_invitation_is_one_explicit_export_and_light_cannot_host(self):
        service,text=self.menu(['17','','','','0'])
        self.assertEqual([name for name,_ in service.calls if name!='protocol.status'],['protocol.host_invite_export'])
        self.assertIn('Ingen anslutning startades',text)
        service=HostService();service.state['protocol_network']['node_role']='LIGHT'
        _,text=self.menu(['15','0'],service)
        self.assertIn('aktiv fullnod',text)
        self.assertFalse(any(name.startswith('protocol.host_') for name,_ in service.calls))

    def test_menu_reopens_existing_relay_once(self):
        service,text=self.menu(['27','0'])
        self.assertEqual([row for row in service.calls if row[0]!='protocol.status'],
                         [('protocol.host_resume',{})])
        self.assertIn('Reläet är öppet',text)

    def test_host_adapter_consumes_once_preserves_relay_restart_and_fences_target(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<host pairing adapter>','exec'),scope)
        service=HostService();ui=SimpleNamespace(try_submit=lambda name,callback:(True,json.dumps(callback())))
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=scope['networkConnectionRequest']
        request(host,'host_review',json.dumps({'client_card_path':'PUBLIC/client-card.json','expected_generation':4}))
        request(host,'host_list',json.dumps({'expected_generation':4}))
        values=json.dumps({'review_id':'opaque-review','expected_generation':4})
        request(host,'host_confirm',values)
        self.assertEqual(host._network_host_result['state'],'PAIRED')
        request(host,'host_confirm',values)
        self.assertEqual(sum(name=='protocol.host_pair_confirm' for name,_ in service.calls),1)
        request(host,'host_review',json.dumps({'client_card_path':'PUBLIC/client-card.json','expected_generation':4}))
        service.state['protocol_network']['connection_generation']=5
        request(host,'host_confirm',values)
        self.assertEqual(sum(name=='protocol.host_pair_confirm' for name,_ in service.calls),1)
        request(host,'host_resume',json.dumps({'expected_generation':4}))
        self.assertFalse(any(name=='protocol.host_resume' for name,_ in service.calls))
        request(host,'host_resume',json.dumps({'expected_generation':5}))
        self.assertEqual(host._network_host_result['state'],'HOST_RELAY_RESUMED')

    def test_qt_host_section_is_collapsed_and_files_require_explicit_actions(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtCore import QObject,QMetaObject,QUrl,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            localTestnetUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.service=HostService();self.calls=[];self.testnet_calls=[];self.testnet_options=[];self.testnet_pending=False;self.testnet_error='';self.testnet_value=None
                self.value={'choices':{'connections':[{'id':'opaque-network','label':'Public TESTNET','limits':{}}]},
                    'snapshot':self.service.state,'host_result_revision':0,'ui_operation':{}}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(result=str)
            def localTestnetStatus(self):
                if self.testnet_value is not None:return json.dumps(self.testnet_value)
                controls=(self.value.get('snapshot') or {}).get('local_testnet_control') or {}
                alive=controls.get('helper_alive') is True
                return json.dumps(dict(state='RUNNING' if alive else 'STOPPED',helper_alive=alive,
                    approval_pending=self.testnet_pending,last_error=self.testnet_error))
            @Slot(str,result=str)
            @Slot(str,str,result=str)
            def localTestnetRequest(self,action,options=''):
                self.testnet_calls.append(action)
                self.testnet_options.append(json.loads(options) if options else None)
                self.testnet_pending=action in ('start','storage_apply')
                if self.testnet_value is not None:
                    self.testnet_value=dict(self.testnet_value,approval_pending=self.testnet_pending,requested_action=action)
                return self.localTestnetStatus()
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                args=json.loads(raw);args.pop('expected_generation',None);self.calls.append(action)
                command={'host_list':'protocol.host_clients','host_resume':'protocol.host_resume','host_invite':'protocol.host_invite_export','host_review':'protocol.host_pair_review',
                    'host_confirm':'protocol.host_pair_confirm','host_cancel':'protocol.host_pair_cancel'}[action]
                self.value['host_result']=self.service.dispatch(command,args);self.value['host_result_revision']+=1
                return json.dumps(dict(self.value,request_accepted=True))
        host=Host();engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolConnectionPopup.qml')))
        popup=component.createWithInitialProperties({'surfaceHost':host})
        self.assertIsNotNone(popup,[error.toString() for error in component.errors()]);window=QQuickWindow()
        def pump():
            end=time.monotonic()+.07
            while time.monotonic()<end:app.processEvents()
        try:
            window.resize(1000,1100);popup.setParentItem(window.contentItem());window.show()
            QMetaObject.invokeMethod(popup,'open');pump();normal=popup.height()
            self.assertEqual(host.calls,[])
            self.assertFalse(popup.findChild(QQuickItem,'connectionHostToggle').isVisible())
            popup.setProperty('settingsOpen',True);popup.setProperty('hostOpen',True)
            host.service.relay_ready=False
            QMetaObject.invokeMethod(popup,'loadHost');pump()
            resume=popup.findChild(QQuickItem,'connectionHostResume')
            self.assertTrue(resume.isVisible())
            QMetaObject.invokeMethod(popup,'resumeHost');pump()
            self.assertFalse(resume.isVisible())
            QMetaObject.invokeMethod(popup,'exportHost');pump()
            self.assertEqual(host.calls,['host_list','host_resume','host_invite'])
            self.assertIn('PUBLIC/endpoint.json',popup.findChild(QQuickItem,'connectionHostFiles').property('text'))
            self.assertIn('Ingen anslutning startades',popup.property('hostMessage'))
            popup.findChild(QQuickItem,'connectionHostClientCard').setProperty('text','PUBLIC/client-card.json')
            popup.findChild(QQuickItem,'connectionHostProofOnly').setProperty('checked',True)
            QMetaObject.invokeMethod(popup,'reviewHost');pump()
            self.assertEqual(host.calls[-1],'host_review');self.assertNotIn('host_confirm',host.calls)
            self.assertTrue(host.service.calls[-1][1]['proof_only'])
            self.assertTrue(popup.findChild(QQuickItem,'connectionHostConfirm').isVisible())
            self.assertIn('Skapa wallet: inte tillåtet',popup.findChild(QQuickItem,'connectionHostPermissions').property('text'))
            self.assertIn('skicka betalningsoriginal: inte tillåtet',popup.findChild(QQuickItem,'connectionHostPermissions').property('text'))
            QMetaObject.invokeMethod(popup,'confirmHost');pump()
            self.assertEqual(host.calls.count('host_confirm'),1)
            self.assertIn('parad',popup.property('hostMessage'))
            QMetaObject.invokeMethod(popup,'confirmHost');pump()
            self.assertEqual(host.calls.count('host_confirm'),1)
            proofOnly=popup.findChild(QQuickItem,'connectionHostProofOnly')
            queueChoice=popup.findChild(QQuickItem,'connectionHostPaymentQueue')
            self.assertFalse(queueChoice.isVisible())
            proofOnly.setProperty('checked',False);pump()
            self.assertTrue(queueChoice.isVisible());self.assertEqual(queueChoice.property('currentIndex'),0)
            queueChoice.setProperty('currentIndex',2)
            self.assertEqual(host.calls.count('host_confirm'),1)
            QMetaObject.invokeMethod(popup,'reviewHost');pump()
            self.assertEqual(host.service.calls[-1][1]['payment_queue_slot'],1)
            self.assertNotIn('proof_only',host.service.calls[-1][1])
            self.assertEqual(host.calls.count('host_confirm'),1)
            summary=popup.findChild(QQuickItem,'connectionHostQueueSummary')
            self.assertTrue(summary.isVisible());self.assertIn('Producent 2',summary.property('text'))
            self.assertIn('separat godkänd miningstart',summary.property('text'))
            QMetaObject.invokeMethod(popup,'cancelHost');pump()
            self.assertEqual(host.calls[-1],'host_cancel')
            popup.setProperty('settingsOpen',False);pump();self.assertAlmostEqual(popup.height(),normal,delta=1)
            managed=deepcopy(host.value)
            managed['choices']={'connections':[]}
            managed['snapshot']['protocol_network'].update(managed_local_testnet=True,connection_generation=7)
            host.value=managed
            QMetaObject.invokeMethod(popup,'refresh');pump()
            popup.setProperty('settingsOpen',True);pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionHostToggle').isVisible())
            for name in ('connectionCpu','connectionSaveSettings'):
                self.assertIsNone(popup.findChild(QQuickItem,name),name)
            for name in ('connectionRole','connectionConnect','connectionDisconnect',
                    'connectionMiningToggle','connectionWorkToggle',
                    'connectionPoolOperatorToggle','connectionProducerRegistrationToggle','connectionGovernanceToggle'):
                self.assertFalse(popup.findChild(QQuickItem,name).isVisible(),name)
            inactive=deepcopy(host.value)
            inactive['snapshot']['protocol_network'].update(active=False,managed_local_testnet=False)
            inactive['snapshot']['local_testnet_control']={'prepared':True,'helper_alive':False}
            host.value=inactive
            QMetaObject.invokeMethod(popup,'refresh');pump()
            start=popup.findChild(QQuickItem,'connectionTestnetStart')
            self.assertTrue(start.isVisible());self.assertTrue(start.isEnabled())
            storage=popup.findChild(QQuickItem,'connectionTestnetStorage')
            self.assertEqual(storage.property('currentIndex'),0)
            host.testnet_value=dict(existing_topology=True,helper_alive=False,state='STOPPED',storage_bytes=700*1024**2)
            host.localTestnetUpdated.emit(host.localTestnetStatus());pump()
            self.assertEqual(storage.property('currentIndex'),1)
            self.assertIn('1 GiB',start.property('text'))
            self.assertEqual(popup.property('testnetMaxBytes'),1024**3)
            popup.setProperty('testnetStorageChoice',2);pump()
            self.assertIn('2 GiB',start.property('text'))
            self.assertEqual(popup.property('testnetMaxBytes'),2 * 1024**3)
            QMetaObject.invokeMethod(start,'clicked');pump()
            self.assertEqual(host.testnet_calls,['start'])
            self.assertEqual(host.testnet_options,[dict(seconds=900,max_bytes=2 * 1024**3)])
            self.assertIn('godkännande',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            host.testnet_value=None
            managed['snapshot']['local_testnet_control']={'prepared':True,'helper_alive':True}
            host.value=managed
            QMetaObject.invokeMethod(popup,'refresh');pump()
            stop=popup.findChild(QQuickItem,'connectionTestnetStop')
            self.assertTrue(stop.isVisible());self.assertFalse(start.isVisible())
            self.assertNotIn('godkännande',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            QMetaObject.invokeMethod(stop,'clicked');pump()
            self.assertEqual(host.testnet_calls,['start','stop'])
            host.value=inactive;host.testnet_pending=False;host.testnet_error='GG_LOCAL_TESTNET_STORAGE_BUDGET'
            host.localTestnetUpdated.emit(host.localTestnetStatus());pump()
            self.assertIn('lagringsgränsen',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            self.assertNotIn('godkännande',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            host.value={'error':'GG_TESTNET_SNAPSHOT_UNAVAILABLE','ui_operation':{}}
            host.testnet_value=dict(existing_topology=True,helper_alive=False,state='STOPPED',last_error='GG_LOCAL_TESTNET_STORAGE_BUDGET')
            QMetaObject.invokeMethod(popup,'refresh');pump()
            self.assertTrue(start.isVisible());self.assertTrue(start.isEnabled());self.assertTrue(storage.isVisible())
            self.assertEqual(popup.property('error'),'GG_TESTNET_SNAPSHOT_UNAVAILABLE')
            self.assertIn('Åtgärden kunde inte genomföras',popup.findChild(QQuickItem,'connectionStatus').property('text'))
            self.assertIn('lagringsgränsen',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            host.testnet_value=dict(existing_topology=True,helper_alive=False,state='STOPPED',
                storage_maintenance=dict(plan_available=True,archive_eligible_bytes=4096))
            QMetaObject.invokeMethod(popup,'refresh');pump()
            review=popup.findChild(QQuickItem,'connectionStorageReview')
            apply=popup.findChild(QQuickItem,'connectionStorageApply')
            self.assertTrue(review.isVisible());self.assertTrue(apply.isVisible())
            QMetaObject.invokeMethod(review,'clicked');pump()
            self.assertEqual(host.testnet_calls[-1],'storage_review')
            QMetaObject.invokeMethod(apply,'clicked');pump()
            self.assertEqual(host.testnet_calls[-1],'storage_apply')
            self.assertIsNone(host.testnet_options[-1])
            self.assertIn('Komprimeringen väntar',popup.findChild(QQuickItem,'connectionTestnetResult').property('text'))
            host.testnet_value=dict(existing_topology=True,helper_alive=False,state='STOPPED',
                ui_operation=dict(state='running',name='local_testnet_storage_apply'))
            QMetaObject.invokeMethod(popup,'refresh');pump()
            self.assertFalse(start.isEnabled());self.assertFalse(review.isEnabled())
            cancel=popup.findChild(QQuickItem,'connectionStorageCancel')
            self.assertTrue(cancel.isVisible());QMetaObject.invokeMethod(cancel,'clicked');pump()
            self.assertEqual(host.testnet_calls[-1],'storage_cancel')
            host.value=inactive
            host.testnet_value=dict(existing_topology=False,helper_alive=False,state='NOT_PREPARED')
            QMetaObject.invokeMethod(popup,'refresh');pump()
            self.assertFalse(start.isVisible());self.assertFalse(storage.isVisible());self.assertFalse(stop.isVisible())
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();app.processEvents()


if __name__=='__main__':unittest.main()
