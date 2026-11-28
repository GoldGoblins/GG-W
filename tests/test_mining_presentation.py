"""Finite mining presentation; no producer keys, node or mining actor."""
import ast
import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from backend import terminal_menu
from backend.gg_node_store import pack
from tests.test_financial_general_clients import public_key

ROOT=Path(__file__).resolve().parents[1]


class MiningService:
    def __init__(self,role='REPLICA'):
        self.calls=[];self._lock=threading.RLock();self.keys=['a'*64,'b'*64,'c'*64]
        owner=SimpleNamespace(descriptor=lambda:{'public_keys':self.keys[:]})
        self.registered=set(self.keys[1:]);self.registered_owner=self.keys[0];node_key='d'*64
        self.registry_packet=object()
        def registry(kind,selector):
            if kind!='registry' or selector['namespace']!='producers':raise AssertionError('wrong registry')
            if selector['key'] not in self.registered:return None,{'financial_registry_exists':False}
            record={'invite':{'body':{'owner_peer_key':self.registered_owner,'node_key':node_key}}}
            return self.registry_packet,{'financial_registry_exists':True,'financial_registry_value':base64.b64encode(pack(record)).decode()}
        def queue_review(account_source,slot,relay_source,*,packet,require_relay_prefix=False):
            result={}
            if account_source is not None:result['account_eligible_payments']=7
            if relay_source is not None:result['relay_remaining_payment_count']=2
            return result
        self.runtime=SimpleNamespace(owner=owner,node=SimpleNamespace(owner=owner,role=role,_node=object(),
            node_key=node_key,selected_verification=registry),
            _mining_queue_review=Mock(side_effect=queue_review),
            _control=threading.RLock(),_connection_generation=4)
        self.state={'node_ready':True,'connection_state':'CONNECTED','lan':{'connection_state':'CONNECTED'},
            'protocol_network':{'active':True,'node_role':role,'source_profile':'PublicOwner','native_profile':'PublicNode',
                'connection_generation':4,'worker_active':False,'worker_wait':None,'last_error':''}}
    def _protocol(self):return self.runtime
    def dispatch(self,name,args):
        self.calls.append((name,deepcopy(args)))
        if name=='protocol.mine_start':self.state['protocol_network']['worker_active']=True
        if name=='protocol.mine_stop':self.state['protocol_network']['worker_active']=False
        return deepcopy(self.state)
    def effects(self):return [row for row in self.calls if row[0]!='protocol.status']

    def add_relay_documents(self):
        self.relay_binding=tuple(object() for _ in range(7))
        self.relay_sender=public_key(918).pubkey().hex()
        documents=[{'document_hash':character*64,'sender':self.relay_sender,'producer_key':self.keys[2],'profile':'Relay'+character,
            'state':'DURABLE_ORIGINALS','next_signing_nonce':str(first+3)}
            for character,first in (('1',10),('2',13),('3',16))]
        self.relay_entries={row['document_hash']:SimpleNamespace(public_address=lambda:self.relay_sender,
            _body={'first_nonce':str(int(row['next_signing_nonce'])-3),'end_nonce':row['next_signing_nonce']}) for row in documents}
        documents[2]['producer_key']=self.keys[1]
        self.state['protocol_network'].update(proof_relay={'active':True,'accounts_enabled':True,
            'producer_slot':1,'producer_key':self.keys[2]},receiver_inbox={'documents':documents})

        def relay_source(local_slot,*,document_hash):
            if local_slot is not None:raise AssertionError('relay-only review selected a local slot')
            return 1,self.keys[2],self.relay_binding,(self.relay_entries[document_hash],)

        self.runtime._mining_relay_source=relay_source


class MiningPresentationTests(unittest.TestCase):
    def menu(self,service,replies):
        values=iter(replies);rows=[]
        def read(_):
            value=next(values)
            if isinstance(value,BaseException):raise value
            return value
        terminal_menu.run(service,read=read,write=rows.append);return '\n'.join(rows)

    def test_start_requires_confirmation_then_uses_existing_finite_commands(self):
        service=MiningService();text=self.menu(service,['19','2','','ja','0'])
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),
            ('protocol.mine_start',{'producer_slot':1,'duration_seconds':60})])
        service.runtime._mining_queue_review.assert_not_called()
        self.assertIn('60 sekunder',text);self.assertIn('Mining pågår',text)
        self.assertIn('inte ett kvitto på utbetald belöning',text)

    def test_no_and_eof_never_open_or_start_a_producer(self):
        for answer in ('nej',EOFError()):
            service=MiningService();self.menu(service,['19','1','10',answer,'0'])
            self.assertEqual(service.effects(),[])

    def test_cli_wallet_without_relay_reviews_cpu_gpu_and_common_start(self):
        service=MiningService()
        account=object()
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        service.state['own_financial_accounts']=[{'profile':'Payer','local':True,'exists':True,'state':'BOUND',
            'certificate_height':20,'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'}]
        start=int(time.time())+120
        clock=time.strftime('%H:%M:%S',time.localtime(start))
        output=self.menu(service,['19','1','120','1','CPU_GPU',clock,'ja','0'])
        self.assertIn('Gemensam start '+clock,output)
        self.assertIn('Redan signerade betalningar från Payer · 7 redo för mining.',output)
        service.runtime._mining_queue_review.assert_called_with((account,'12'),0,None,packet=service.registry_packet)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12','minimum_account_payments':7,
            'start_at_unix_ms':start*1000})])

    def test_common_paid_start_binds_reviewed_counts_for_local_and_exact_relay_queue(self):
        service=MiningService()
        account=object()
        relay=(1,service.keys[2],(object(),)*7,(object(),))
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        service.runtime._mining_relay_source=lambda slot:relay
        counts={'account_eligible_payments':7,'relay_remaining_payment_count':2}
        service.runtime._mining_queue_review.side_effect=lambda *args,**kwargs:dict(counts)
        start=(int(time.time())+120)*1000
        review=terminal_menu._mining_review(service,0,120,'CPU_GPU',produce_empty=False,
            account_profile='Payer',include_relay=True,start_at_unix_ms=start)
        service.runtime._mining_queue_review.assert_called_once_with((account,'12'),0,relay,
            packet=service.registry_packet,require_relay_prefix=True)
        for field,reason in (('account_eligible_payments','ACCOUNT_QUEUE_TOO_SHORT'),
                ('relay_remaining_payment_count','RELAY_QUEUE_TOO_SHORT')):
            with self.subTest(field=field):
                counts[field]-=1
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_'+reason):
                    terminal_menu._mining_start(service,review)
                counts[field]+=1
                self.assertEqual(service.effects(),[])
        terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12','include_relay':True,'start_at_unix_ms':start,
            'minimum_account_payments':7,'minimum_relay_payments':2})])

        service.calls.clear()
        relay=(*relay[:3],(*relay[3],object()))
        review=terminal_menu._mining_review(service,0,120,'CPU_GPU',produce_empty=False,
            account_profile='Payer',include_relay=True,start_at_unix_ms=start)
        terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects()[-1],('protocol.mine_start',{
            'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12','include_relay':True,'start_at_unix_ms':start,
            'minimum_account_payments':7}))

    def test_light_recovery_and_changed_actual_epoch_block_start(self):
        service=MiningService('LIGHT');self.menu(service,['19','1','60','0'])
        self.assertEqual(service.effects(),[])
        service=MiningService();service.state['protocol_network']['reconnection']={'state':'VERIFYING'}
        self.menu(service,['19','1','60','0']);self.assertEqual(service.effects(),[])
        service=MiningService();review=terminal_menu._mining_review(service,0,60)
        service.runtime.node._node=object()  # Same labels/generation, different actual native incarnation.
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects(),[])

    def test_mining_requires_exact_registered_producer_before_review_and_start(self):
        service=MiningService()
        service.registered.remove(service.keys[2])
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_PRODUCER_NOT_REGISTERED'):
            terminal_menu._mining_review(service,1,120,'CPU_GPU',produce_empty=False)
        review=terminal_menu._mining_review(service,0,120,'CPU_GPU',produce_empty=False)
        service.registered_owner='e'*64
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_PRODUCER_OWNER'):
            terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects(),[])

    def test_wallet_queue_confirmation_binds_account_object_and_signed_nonce_limit(self):
        for replacement in ((object(),'12'),(None,'13')):
            with self.subTest(wallet_replaced=replacement[0] is not None):
                service=MiningService()
                selected=[object(),'12']
                service.runtime._mining_account_source=lambda name,slot:tuple(selected)
                review=terminal_menu._mining_review(service,1,120,'CPU_GPU',produce_empty=False,account_profile='Payer')
                selected[:]=[replacement[0] or selected[0],replacement[1]]
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED'):
                    terminal_menu._mining_start(service,review)
                self.assertEqual(service.effects(),[])

        service=MiningService()
        account=object()
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        review=terminal_menu._mining_review(service,1,120,'CPU_GPU',produce_empty=False,account_profile='Payer')
        terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':1,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12'})])

    def test_combined_mining_reviews_both_registered_slots_and_exact_relay_source(self):
        service=MiningService()
        account=object()
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        source=[0,service.keys[1],(object(),)*7,(object(),)]
        service.runtime._mining_relay_source=lambda slot:tuple(source)
        options={'produce_empty':False,'account_profile':'Payer','include_relay':True}
        service.registered.remove(service.keys[1])
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_PRODUCER_NOT_REGISTERED'):
            terminal_menu._mining_review(service,1,120,'CPU_GPU',**options)
        service.registered.add(service.keys[1])
        review=terminal_menu._mining_review(service,1,120,'CPU_GPU',**options)
        for index,value in ((2,(object(),)*7),(3,(*source[3],object()))):
            before=source[index];source[index]=value
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED'):
                terminal_menu._mining_start(service,review)
            source[index]=before
        self.assertEqual(service.effects(),[])
        service.state['protocol_network']['proof_relay']={'accounts_enabled':True,'producer_slot':0}
        service.state['own_financial_accounts']=[{'profile':'Payer','local':True,'exists':True,'state':'BOUND',
            'certificate_height':20,'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'}]
        output=self.menu(service,['19','2','120','1','ja','CPU_GPU','','ja','0'])
        self.assertIn('Producent 1 kör 1 mottagna betalningsdokument',output)
        self.assertIn('Redan signerade betalningar från Payer',output)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':1,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12','include_relay':True})])

    def test_shared_creator_menu_binds_both_sources_and_one_registered_slot(self):
        service=MiningService()
        account=SimpleNamespace(public_address=lambda:public_key(919).pubkey().hex())
        entry=SimpleNamespace(public_address=lambda:public_key(920).pubkey().hex(),
            _body={'first_nonce':'22','end_nonce':'26'})
        relay=(1,service.keys[2],(object(),)*7,(entry,))
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        service.runtime._mining_relay_source=lambda slot:relay
        service.state['protocol_network']['proof_relay']={
            'accounts_enabled':True,'producer_slot':1,'auto_forward':False}
        service.state['own_financial_accounts']=[{'profile':'Payer','local':True,'exists':True,'state':'BOUND',
            'certificate_height':20,'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'}]
        service.registered.remove(service.keys[1])
        output=self.menu(service,['19','2','120','1','ja','CPU_GPU','','ja','0'])
        self.assertIn('Wallet och relä använder samma producent',output)
        self.assertIn('4 betalningar · nonce 22–25',output)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':1,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,
            'account_profile':'Payer','account_nonce_limit':'12','include_relay':True})])
        entry.public_address=account.public_address
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_SHARED_CREATOR_WALLET_CONFLICT'):
            terminal_menu._mining_review(service,1,120,'CPU_GPU',produce_empty=False,account_profile='Payer',include_relay=True)

    def test_broker_consumes_confirmation_once_and_stop_needs_no_fresh_quorum(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<mining broker>','exec'),scope)
        service=MiningService();ui=SimpleNamespace(try_submit=lambda name,callback:(True,json.dumps(callback())))
        account=object()
        service.runtime._mining_account_source=lambda name,slot:(account,'12')
        relay=(1,service.keys[2],(object(),)*7,(object(),object()))
        service.runtime._mining_relay_source=lambda slot:relay
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=scope['networkConnectionRequest']
        request(host,'mine_review',json.dumps({'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU',
            'produce_empty':False,'account_profile':'Payer','include_relay':True,'expected_generation':4}))
        self.assertEqual(service.effects(),[])
        self.assertEqual((host._network_mining_result['relay_slot'],host._network_mining_result['relay_documents']),(1,2))
        self.assertEqual(host._network_mining_result['account_eligible_payments'],7)
        self.assertEqual(host._network_mining_result['relay_remaining_payment_count'],2)
        identifier=host._network_mining_result['review_id']
        args=json.dumps({'review_id':identifier,'expected_generation':4})
        request(host,'mine_confirm',args);request(host,'mine_confirm',args)
        self.assertEqual(sum(name=='protocol.mine_start' for name,_ in service.effects()),1)
        self.assertIn(('protocol.mine_start',{'producer_slot':0,'duration_seconds':120,'compute':'CPU_GPU',
            'produce_empty':False,'account_profile':'Payer','account_nonce_limit':'12','include_relay':True}),service.effects())
        service.state.update(node_ready=False,connection_state='DISCONNECTED',lan={'connection_state':'DISCONNECTED'})
        service.state['protocol_network']['last_error']='GG_PROTOCOL_NETWORK_UNVERIFIED'
        request(host,'mine_stop',json.dumps({'expected_generation':4}))
        self.assertEqual(service.effects()[-1],('protocol.mine_stop',{}))
        self.assertFalse(service.state['protocol_network']['worker_active'])

    def test_cli_relay_only_reviews_one_exact_document_without_a_local_wallet(self):
        service=MiningService();service.add_relay_documents()
        service.registered.remove(service.keys[1])
        output=self.menu(service,['19','r','2','120','CPU_GPU','','ja','0'])
        self.assertIn('nästa nonce 16',output)
        self.assertIn('3 signerade betalningar · nonce 13–15 · CPU_GPU',output)
        self.assertIn('Kvar i reläkön · 2 betalningar.',output)
        self.assertNotIn('nästa nonce 19',output)
        self.assertNotIn('2'*64,output)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':1,'duration_seconds':120,'compute':'CPU_GPU','produce_empty':False,'relay_document_hash':'2'*64})])

    def test_cli_relay_only_shows_the_document_already_assigned_to_the_producer(self):
        service=MiningService();service.add_relay_documents()
        service.state['protocol_network']['account_drains']=[{'producer_key':service.keys[2],'profile':'Relay2'}]
        output=self.menu(service,['19','r','1','120','CPU','','nej','0'])
        self.assertIn('nästa nonce 16',output)
        self.assertNotIn('nästa nonce 13',output)
        self.assertEqual(service.effects(),[])

    def test_relay_only_rejects_wrong_slot_mixed_mode_and_replaced_document(self):
        service=MiningService();service.add_relay_documents()
        selected='1'*64
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH'):
            terminal_menu._mining_review(service,0,120,produce_empty=False,relay_document_hash=selected)
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_RELAY_MODE'):
            terminal_menu._mining_review(service,1,120,produce_empty=False,account_profile='Payer',relay_document_hash=selected)
        with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_PROTOCOL_HASH'):
            terminal_menu._mining_review(service,1,120,produce_empty=False,relay_document_hash=True)
        review=terminal_menu._mining_review(service,1,120,produce_empty=False,relay_document_hash=selected)
        service.relay_entries[selected]=deepcopy(service.relay_entries[selected])
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED'):
            terminal_menu._mining_start(service,review)
        self.assertEqual(service.effects(),[])

    def test_broker_relay_only_exposes_review_without_digest_and_confirms_once(self):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<mining broker>','exec'),scope)
        service=MiningService();service.add_relay_documents()
        ui=SimpleNamespace(try_submit=lambda name,callback:(True,json.dumps(callback())))
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=scope['networkConnectionRequest']
        args={'producer_slot':1,'produce_empty':False,'duration_seconds':120,'expected_generation':4}
        request(host,'mine_review',json.dumps(dict(args,relay_document_hash=None)))
        self.assertEqual(host._network_mining_result,{'state':'ERROR','error':'GG_FINANCIAL_PROTOCOL_HASH'})
        request(host,'mine_review',json.dumps(dict(args,relay_document_hash='1'*64)))
        review=host._network_mining_result
        self.assertIs(review['relay_only'],True)
        self.assertEqual((review['relay_slot'],review['relay_documents'],review['relay_payment_count']),(1,1,3))
        self.assertEqual(review['relay_remaining_payment_count'],2)
        self.assertNotIn('account_eligible_payments',review)
        self.assertEqual((review['relay_first_nonce'],review['relay_last_nonce']),('10','12'))
        self.assertEqual(review['relay_sender'],'0x'+service.relay_sender)
        self.assertNotIn('relay_document_hash',review)
        self.assertEqual(service.effects(),[])
        confirmation=json.dumps({'review_id':review['review_id'],'expected_generation':4})
        request(host,'mine_confirm',confirmation);request(host,'mine_confirm',confirmation)
        self.assertEqual(service.effects(),[('protocol.producer_open',{}),('protocol.mine_start',{
            'producer_slot':1,'duration_seconds':120,'produce_empty':False,'relay_document_hash':'1'*64})])

    def test_qt_mining_is_collapsed_manual_and_displays_actual_work_status(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtCore import QObject,QMetaObject,QPointF,Q_ARG,Qt,QUrl,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        from PySide6.QtTest import QTest
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.calls=[];self.review_args=None;self.reject_confirmation=False
                self.value={'snapshot':MiningService().state,'ui_operation':{},
                    'choices':{'connections':[{'id':'public-network','label':'Public TESTNET','limits':{}}]},'mining_result_revision':0}
                self.value['snapshot']['own_financial_accounts']=[{'profile':'Payer','label':'Own test wallet',
                    'local':True,'exists':True,'state':'BOUND','certificate_height':21,
                    'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'}]
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                args=json.loads(raw);self.calls.append(action)
                if action=='mine_confirm' and self.reject_confirmation:
                    return json.dumps(dict(self.value,request_accepted=False))
                self.value['mining_result_revision']+=1
                if action=='mine_review':
                    self.review_args=args
                    result={'state':'MINING_REVIEW','review_id':'public-handle',
                        'producer_slot':args['producer_slot'],'duration_seconds':args['duration_seconds'],
                        'produce_empty':args['produce_empty'],'account_profile':args.get('account_profile')}
                    if 'start_at_unix_ms' in args:result['start_at_unix_ms']=args['start_at_unix_ms']
                    if args.get('account_profile'):result['account_eligible_payments']=7
                    if args.get('include_relay'):result.update(relay_slot=1,relay_documents=2,relay_remaining_payment_count=2)
                    if args.get('relay_document_hash'):result.update(relay_only=True,relay_slot=1,relay_documents=1,
                        relay_sender='0x'+public_key(918).pubkey().hex(),relay_payment_count=3,
                        relay_remaining_payment_count=2,relay_first_nonce='13',relay_last_nonce='15')
                elif action=='mine_confirm':
                    self.value['snapshot']['protocol_network']['worker_active']=True;result={'state':'MINING_START_REQUESTED'}
                elif action=='mine_stop':
                    self.value['snapshot']['protocol_network']['worker_active']=False;result={'state':'MINING_STOP_REQUESTED'}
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
            window.resize(1000,400);popup.setParentItem(window.contentItem());window.show()
            QMetaObject.invokeMethod(popup,'open');pump();normal=popup.height()
            self.assertEqual(host.calls,[]);self.assertFalse(popup.findChild(QQuickItem,'connectionMiningToggle').isVisible())
            popup.setProperty('settingsOpen',True);popup.setProperty('miningOpen',True)
            QMetaObject.invokeMethod(popup,'reviewMining');pump()
            self.assertEqual(host.calls,['mine_review'])
            self.assertTrue(popup.findChild(QQuickItem,'connectionMiningConfirm').isVisible())
            QMetaObject.invokeMethod(popup,'cancelMining');pump();self.assertNotIn('mine_confirm',host.calls)
            popup.findChild(QQuickItem,'connectionMiningProduceEmpty').setProperty('checked',False)
            wallet=popup.findChild(QQuickItem,'connectionMiningWallet')
            self.assertTrue(wallet.isVisible())
            wallet.setProperty('currentIndex',1);pump()
            relay=popup.findChild(QQuickItem,'connectionMiningIncludeRelay')
            self.assertFalse(relay.isVisible())
            host.value['snapshot']['protocol_network']['proof_relay']={'active':True,'accounts_enabled':True,'producer_slot':1}
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(relay.isVisible())
            self.assertFalse(relay.property('checked'))
            relay.setProperty('checked',True)
            QMetaObject.invokeMethod(popup,'reviewMining');pump()
            self.assertEqual(host.review_args['account_profile'],'Payer')
            self.assertIs(host.review_args['include_relay'],True)
            start=popup.findChild(QQuickItem,'connectionMiningStartTime')
            self.assertTrue(start.isVisible())
            target=int(time.time())+120
            start.setProperty('text',time.strftime('%H:%M:%S',time.localtime(target)))
            QMetaObject.invokeMethod(popup,'reviewMining');pump()
            self.assertEqual(host.review_args['start_at_unix_ms'],target*1000)
            start.setProperty('text','')
            QMetaObject.invokeMethod(popup,'reviewMining');pump()
            self.assertIn('köade betalningar',popup.findChild(QQuickItem,'connectionMiningSummary').property('text'))
            self.assertIn('Producent 2 · 2 mottagna',popup.findChild(QQuickItem,'connectionMiningRelaySummary').property('text'))
            self.assertEqual(popup.findChild(QQuickItem,'connectionMiningAccountSummary').property('text'),
                'Redan signerade betalningar från Payer · 7 redo för mining.')
            self.assertEqual(popup.findChild(QQuickItem,'connectionMiningRelayRemaining').property('text'),
                'Kvar i reläkön · 2 betalningar.')
            confirm=popup.findChild(QQuickItem,'connectionMiningConfirm')
            viewport=popup.findChild(QQuickItem,'connectionScroll')
            center=confirm.mapToItem(viewport,QPointF(confirm.width()/2,confirm.height()/2))
            self.assertTrue(viewport.contains(center),center)
            host.reject_confirmation=True
            QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,
                confirm.mapToScene(QPointF(confirm.width()/2,confirm.height()/2)).toPoint())
            pump()
            self.assertEqual(host.calls.count('mine_confirm'),1)
            self.assertTrue(confirm.isVisible())
            self.assertFalse(host.value['snapshot']['protocol_network']['worker_active'])
            host.reject_confirmation=False
            QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,
                confirm.mapToScene(QPointF(confirm.width()/2,confirm.height()/2)).toPoint())
            pump()
            self.assertEqual(host.calls.count('mine_confirm'),2)
            self.assertEqual(popup.findChild(QQuickItem,'connectionMiningStatus').property('text'),'Mining pågår · CPU')
            network=host.value['snapshot']['protocol_network']
            network['worker_producer_states']={'0':{'state':'WAITING_FOR_EXISTING_CREATOR_CORES'},
                '1':{'state':'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED'}}
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            wait=popup.findChild(QQuickItem,'connectionMiningWait')
            self.assertTrue(wait.isVisible())
            self.assertEqual(wait.property('text'),'\n'.join(terminal_menu.mining_wait_rows(network)))
            self.assertIn('Producent 2 · Arbetsbeviset har gått ut.',wait.property('text'))
            network['worker_producer_states']={}
            network['worker_wait']='WAIT_FOR_CERTIFIED_WORK_WINDOW'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertEqual(wait.property('text'),'Inväntar ett certifierat arbetsfönster.')
            network['worker_wait']=None
            gpu={'basis':'OWNED_OPENCL_QUEUE_EVENTS','device':'Test GPU',
                'queue_kernel_percent':.0016,'kernel_ns':1_808_384}
            host.value['snapshot']['protocol_network']['gpu_work']=gpu
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            queue=popup.findChild(QQuickItem,'connectionGpuQueueStatus')
            self.assertTrue(queue.isVisible())
            self.assertEqual(queue.property('text'),'Test GPU · <0,01 % kerneltid i nodens GPU-kö · 1,81 ms')
            gpu['queue_kernel_percent']=None
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertFalse(queue.isVisible())
            host.value['snapshot'].update(node_ready=False,connection_state='DISCONNECTED',lan={'connection_state':'DISCONNECTED'})
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionMiningStop').property('enabled'))
            QMetaObject.invokeMethod(popup,'stopMining');pump()
            self.assertEqual(popup.findChild(QQuickItem,'connectionMiningStatus').property('text'),'Mining är inte aktiv.')
            # Compare the same contact state; a disconnected node deliberately
            # shows the existing connection spinner outside the settings drawer.
            host.value['snapshot'].update(node_ready=True,connection_state='CONNECTED',lan={'connection_state':'CONNECTED'})
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()

            fixture=MiningService();fixture.add_relay_documents()
            network=host.value['snapshot']['protocol_network']
            network.update({field:fixture.state['protocol_network'][field] for field in ('proof_relay','receiver_inbox')})
            documents=network['receiver_inbox']['documents']
            for document in documents:document['receiver_paused_nonce']=None
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            source=popup.findChild(QQuickItem,'connectionMiningRelayDocument')
            self.assertTrue(source.isVisible())
            self.assertEqual(source.property('count'),3)
            QMetaObject.invokeMethod(source,'activated',Q_ARG(int,2));pump()
            self.assertEqual(source.property('currentValue'),'2'*64)
            self.assertFalse(wallet.isVisible())
            documents.reverse()
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertEqual(source.property('currentValue'),'2'*64)
            QMetaObject.invokeMethod(popup,'reviewMining');pump()
            self.assertEqual(host.review_args,{'producer_slot':1,'compute':'CPU','duration_seconds':60,
                'produce_empty':False,'expected_generation':4,'relay_document_hash':'2'*64})
            self.assertIn('ett relädokument',popup.findChild(QQuickItem,'connectionMiningSummary').property('text'))
            self.assertIn('3 signerade betalningar',popup.findChild(QQuickItem,'connectionMiningRelaySummary').property('text'))
            self.assertEqual(popup.findChild(QQuickItem,'connectionMiningRelayRemaining').property('text'),
                'Kvar i reläkön · 2 betalningar.')
            self.assertTrue(confirm.property('enabled'))

            selected=next(row for row in documents if row['document_hash']=='2'*64)
            documents.remove(selected)
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertFalse(popup.findChild(QQuickItem,'connectionMiningReview').property('enabled'))
            self.assertFalse(confirm.property('enabled'))
            previous_confirms=host.calls.count('mine_confirm')
            QMetaObject.invokeMethod(popup,'confirmMining');pump()
            self.assertEqual(host.calls.count('mine_confirm'),previous_confirms)
            self.assertFalse(network['worker_active'])

            popup.setProperty('settingsOpen',False);pump();self.assertAlmostEqual(popup.height(),normal,delta=1)
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();app.processEvents()

    def test_qt_governance_work_overlap_is_an_explicit_unsigned_draft(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtCore import QObject,QMetaObject,QPointF,Qt,QUrl,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        from PySide6.QtTest import QTest

        app=QGuiApplication.instance() or QGuiApplication([])
        proposal={'kind':'upgrade','rule_schema':'gg.financial.producer-work-overlap.v1',
            'from_version':'9','next_version':'10','activation_height':'140','expires_height':'210'}

        class Host(QObject):
            participationUpdated=Signal(str,str)

            def __init__(self):
                super().__init__()
                self.calls=[]
                self.body={'status':{'state':'GOVERNANCE_CHOICES','source_generation':4,
                    'height':100,'work_overlap_draft_available':False},'result_revision':0}

            @Slot(str,result=str)
            def participationStatus(self,kind):
                return json.dumps(self.body)

            @Slot(str,str,str,result=str)
            def participationRequest(self,kind,action,raw):
                args=json.loads(raw)
                self.calls.append((kind,action,args))
                self.body['result_revision']+=1
                if action=='review':
                    self.body['result']={'state':'GOVERNANCE_REVIEW','review_id':'public-review',
                        'action':args['action'],'proposal':proposal,'signatures_will_be_created':False,
                        'network_submission':False}
                else:
                    self.body['result']={'state':'PUBLIC_PROPOSAL_SAVED','proposal':proposal,'network_submission':False}
                return json.dumps({**self.body,'request_accepted':True})

        host=Host();engine=QQmlEngine()
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolParticipationPane.qml')))
        pane=component.createWithInitialProperties({'surfaceHost':host,'kind':'governance'})
        self.assertIsNotNone(pane,[error.toString() for error in component.errors()])
        window=QQuickWindow()

        def click(item):
            center=item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
            self.assertTrue(window.contentItem().contains(QPointF(center)))
            QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,center)
            QTest.qWait(30)

        try:
            window.resize(900,900);pane.setParentItem(window.contentItem());pane.setWidth(800);window.show()
            QTest.qWait(30)
            self.assertEqual(pane.property('governanceAction'),'draft_upgrade')
            choices=pane.findChild(QQuickItem,'participationGovernanceAction')
            choices.setProperty('currentIndex',choices.property('count')-1)
            self.assertEqual(pane.property('governanceAction'),'draft_work_overlap')
            review=pane.findChild(QQuickItem,'participationReview')
            self.assertFalse(review.property('enabled'))
            QMetaObject.invokeMethod(pane,'prepare')
            self.assertEqual(host.calls,[])

            host.body['status']['work_overlap_draft_available']=True
            host.participationUpdated.emit('governance',json.dumps(host.body));QTest.qWait(30)
            activation=pane.findChild(QQuickItem,'participationActivationHeight')
            expires=pane.findChild(QQuickItem,'participationExpiresHeight')
            self.assertTrue(activation.isVisible() and expires.isVisible())
            self.assertFalse(pane.findChild(QQuickItem,'participationRegistrationWorkHeights').isVisible())
            activation.setProperty('text','140');expires.setProperty('text','210')
            self.assertTrue(review.property('enabled'))
            click(review)
            self.assertEqual(host.calls,[('governance','review',{'action':'draft_work_overlap',
                'activation_height':'140','expires_height':'210','expected_generation':4})])
            summary=pane.findChild(QQuickItem,'participationReviewSummary').property('text')
            self.assertIn('Protokoll 9 → 10',summary)
            self.assertIn('sparas osignerat',summary)
            click(pane.findChild(QQuickItem,'participationConfirm'))
            self.assertEqual(host.calls[-1],('governance','confirm',{'review_id':'public-review','expected_generation':4}))
            self.assertEqual(len(host.calls),2)
        finally:
            pane.setParentItem(None);window.close();pane.deleteLater();app.processEvents()


if __name__=='__main__':unittest.main()
