"""Light pool presentation with explicit fake service; no native work or IO."""
import ast
from copy import deepcopy
import json
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest

from backend import terminal_menu

ROOT=Path(__file__).resolve().parents[1]
ADDRESS='a'*64


class PoolService:
    def __init__(self):
        self._lock=threading.RLock();self.calls=[];owner=object()
        self.account=SimpleNamespace(public_address=lambda:ADDRESS)
        self.runtime=SimpleNamespace(owner=owner,node=SimpleNamespace(owner=owner,role='LIGHT',_node=object()),
            accounts={'OwnWallet':self.account},_control=threading.RLock(),_connection_generation=4)
        wallet={'profile':'OwnWallet','label':'Min wallet','address':ADDRESS,'exists':True,'local':True,'state':'BOUND',
            'certificate_height':10,'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'}
        self.state={'node_ready':True,'connection_state':'CONNECTED','lan':{'connection_state':'CONNECTED'},
            'own_financial_accounts':[wallet], 'protocol_network':{'active':True,'node_role':'LIGHT','source_profile':'PublicOwner',
                'native_profile':'PublicLight','connection_generation':4,'worker_active':False,'pool_worker':None}}
        self.info={'state':'POOL_INFO_VERIFIED','pool_name':'PublicPool','commission_bps':125,'operator_address':'0x'+'b'*64,
            'reward_address':'0x'+'c'*64,'payout_address':'0x'+ADDRESS,'offer_hash':'d'*64,'producer_key':'e'*64,
            'server_key':'f'*64,'reviewed_terms':True,'terms_enforcement':'SIGNED_OPERATOR_PROMISE'}
    def _protocol(self):return self.runtime
    def dispatch(self,name,args):
        self.calls.append((name,deepcopy(args)))
        if name=='protocol.pool_info':return deepcopy(self.info)
        if name=='protocol.pool_work_start':
            # Explicit seam for the core's fresh signed-offer verification.
            if args['expected_pool']!=self.info['offer_hash']:raise ValueError('GG_POOL_OFFER_CHANGED')
            self.state['protocol_network'].update(worker_active=True,pool_worker={'state':'RUNNING','shares_found':5,
                'shares_retained':3,'network_work_found':1,'last_error':''})
        elif name=='protocol.pool_work_stop':
            self.state['protocol_network']['worker_active']=False
            self.state['protocol_network']['pool_worker']['state']='STOPPED'
        elif name!='protocol.status':raise AssertionError('Unexpected presentation command: '+name)
        return deepcopy(self.state)


class PoolWorkPresentationTests(unittest.TestCase):
    def menu(self,service,replies):
        values=iter(replies);rows=[]
        def read(_):
            value=next(values)
            if isinstance(value,BaseException):raise value
            return value
        terminal_menu.run(service,read=read,write=rows.append);return '\n'.join(rows)

    def test_explicit_wallet_terms_confirmation_starts_only_pinned_pool(self):
        service=PoolService();text=self.menu(service,['21','1','','ja','0'])
        self.assertEqual([name for name,_ in service.calls if name!='protocol.status'],['protocol.pool_info','protocol.pool_work_start'])
        self.assertIn(('protocol.pool_work_start',{'account_profile':'OwnWallet','duration_seconds':60,'attempts':65536,'expected_pool':'d'*64}),service.calls)
        self.assertIn('PublicPool · provision: 1,25 % · 60 sekunder',text)
        self.assertIn('0x'+ADDRESS,text);self.assertIn('inte automatisk eller garanterad',text)
        self.assertIn('Andelar funna: 5 · bevarade: 3',text);self.assertNotIn('d'*64,text)

    def test_no_and_eof_never_request_a_job_or_start_worker(self):
        for answer in ('nej',EOFError()):
            service=PoolService();self.menu(service,['21','1','60',answer,'0'])
            self.assertEqual([name for name,_ in service.calls if name!='protocol.status'],['protocol.pool_info'])

    def test_unverified_wallet_reconnection_wallet_and_native_epoch_changes_are_blocked(self):
        service=PoolService();service.state['own_financial_accounts'][0]['exists']=False
        with self.assertRaisesRegex(ValueError,'WALLET_REQUIRED'):terminal_menu._pool_work_review(service,'OwnWallet',60)
        service=PoolService();service.state['protocol_network']['reconnection']={'state':'VERIFYING'}
        with self.assertRaisesRegex(ValueError,'RECONNECTING'):terminal_menu._pool_work_review(service,'OwnWallet',60)
        for change in ('wallet','epoch'):
            service=PoolService();review=terminal_menu._pool_work_review(service,'OwnWallet',60)
            if change=='wallet':service.runtime.accounts['OwnWallet']=SimpleNamespace(public_address=lambda:ADDRESS)
            else:service.runtime.node._node=object()
            with self.assertRaises(ValueError):terminal_menu._pool_work_start(service,review)
            self.assertFalse(any(name=='protocol.pool_work_start' for name,_ in service.calls))

    def test_changed_signed_offer_is_delegated_to_core_without_extra_ui_info_query(self):
        service=PoolService();review=terminal_menu._pool_work_review(service,'OwnWallet',60)
        service.info.update(commission_bps=200,offer_hash='1'*64)
        with self.assertRaisesRegex(ValueError,'OFFER_CHANGED'):terminal_menu._pool_work_start(service,review)
        self.assertEqual(sum(name=='protocol.pool_info' for name,_ in service.calls),1)
        self.assertFalse(service.state['protocol_network']['worker_active'])

    def test_broker_consumes_once_and_stops_without_fresh_quorum(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<pool broker>','exec'),scope)
        service=PoolService();ui=SimpleNamespace(try_submit=lambda name,callback:(True,json.dumps(callback())))
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=scope['networkConnectionRequest']
        request(host,'pool_review',json.dumps({'account_profile':'OwnWallet','duration_seconds':60,'expected_generation':4}))
        self.assertFalse(service.state['protocol_network']['worker_active'])
        args=json.dumps({'review_id':host._network_mining_result['review_id'],'expected_generation':4})
        request(host,'pool_confirm',args);request(host,'pool_confirm',args)
        self.assertEqual(sum(name=='protocol.pool_work_start' for name,_ in service.calls),1)
        service.state.update(node_ready=False,connection_state='DISCONNECTED')
        request(host,'pool_stop',json.dumps({'expected_generation':4}))
        self.assertEqual(service.state['protocol_network']['pool_worker']['state'],'STOPPED')

    def test_qt_light_wallet_terms_and_real_worker_counters_remain_manual(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtCore import QObject,QMetaObject,QUrl,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.service=PoolService();self.calls=[]
                self.value={'snapshot':self.service.state,'choices':{'connections':[{'id':'public-network','label':'Public TESTNET','limits':{}}]},
                    'ui_operation':{},'mining_result_revision':0}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                args=json.loads(raw);self.calls.append(action);self.value['mining_result_revision']+=1
                if action=='pool_review':result={'state':'POOL_WORK_REVIEW','review_id':'public-handle',
                    'account_profile':'OwnWallet','duration_seconds':args['duration_seconds'],'pool':self.service.info}
                elif action=='pool_confirm':
                    self.service.dispatch('protocol.pool_work_start',{'expected_pool':'d'*64});result={'state':'POOL_WORK_START_REQUESTED'}
                elif action=='pool_stop':
                    self.service.dispatch('protocol.pool_work_stop',{});result={'state':'POOL_WORK_STOP_REQUESTED'}
                else:result={'state':'CANCELLED'}
                self.value['mining_result']=result;return json.dumps(dict(self.value,request_accepted=True))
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
            QMetaObject.invokeMethod(popup,'open');pump();normal=popup.height();self.assertEqual(host.calls,[])
            popup.setProperty('settingsOpen',True);popup.setProperty('miningOpen',True)
            self.assertEqual(popup.findChild(QQuickItem,'connectionPoolWallet').property('count'),1)
            QMetaObject.invokeMethod(popup,'reviewPool');pump();self.assertEqual(host.calls,['pool_review'])
            self.assertIn('1,25 %',popup.findChild(QQuickItem,'connectionPoolSummary').property('text'))
            self.assertIn('0x'+ADDRESS,popup.findChild(QQuickItem,'connectionPoolPayout').property('text'))
            QMetaObject.invokeMethod(popup,'cancelMining');pump();self.assertNotIn('pool_confirm',host.calls)
            QMetaObject.invokeMethod(popup,'reviewPool');pump();QMetaObject.invokeMethod(popup,'confirmPool');pump()
            self.assertIn('Andelar funna: 5 · bevarade: 3',popup.findChild(QQuickItem,'connectionPoolStatus').property('text'))
            host.value['snapshot'].update(node_ready=False,connection_state='DISCONNECTED',lan={'connection_state':'DISCONNECTED'})
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionMiningStop').property('enabled'))
            QMetaObject.invokeMethod(popup,'stopMining');pump()
            self.assertIn('Poolarbete är inte aktivt',popup.findChild(QQuickItem,'connectionPoolStatus').property('text'))
            host.value['snapshot'].update(node_ready=True,connection_state='CONNECTED',lan={'connection_state':'CONNECTED'})
            host.networkConnectionUpdated.emit(json.dumps(host.value));popup.setProperty('settingsOpen',False);pump()
            self.assertAlmostEqual(popup.height(),normal,delta=1);self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();app.processEvents()


if __name__=='__main__':unittest.main()
