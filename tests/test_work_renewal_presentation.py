"""Work-only manual presentation fixtures; no node, signatures or network."""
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


def review():
    return {'state':'WORK_RENEWAL_REVIEW','review_id':'PUBLIC-private-handle','producer_slot':1,
        'payment_count':1,'total_amount_atomic':'9007199254740993','max_total_fee_atomic':'123',
        'payment_ids':['a'*64],'original_core_unchanged':True,'payment_signatures_unchanged':True,
        'fee_authorizations_unchanged':True,'new_payment_signatures':False,'maximum_additional_broadcasts':1,
        'automatic_retry':False,'payments_executed_asserted':False,'original_submission_state':'LEGACY_UNKNOWN'}


class Service:
    def __init__(self):
        self.calls=[]
        self.queue_available=False
        self.state={'genesis_hash':'b'*64,'node_ready':True,'lan':{'connection_state':'CONNECTED'},
            'protocol_network':{'active':True,'node_role':'REPLICA','source_profile':'PublicOwner',
                'native_profile':'PublicNode','connection_generation':4}}
        self.result={'state':'MEMPOOL_ACCEPTED','payments_executed_asserted':False}

    def dispatch(self,command,args):
        self.calls.append((command,deepcopy(args)))
        if command=='protocol.status':return deepcopy(self.state)
        if command=='protocol.work_renew_review':
            return dict(review(),queue_recovery_available=True,queue_account='PublicWallet') if self.queue_available else review()
        if command=='protocol.work_renew_confirm':return deepcopy(self.result)
        return {'state':'CANCELLED','payments_executed_asserted':False}


class WorkRenewalMenuTests(unittest.TestCase):
    def run_menu(self,answers,service=None):
        service=service or Service();rows=[];values=iter(answers)
        def read(_):
            value=next(values)
            if isinstance(value,BaseException):raise value
            return value
        terminal_menu.run(service,read=read,write=rows.append)
        return service,'\n'.join(rows)

    def test_menu_maps_producer_two_and_confirms_exactly_one_shared_command(self):
        service,text=self.run_menu(['13','2','cpu_gpu','ja','0'])
        calls=[row for row in service.calls if row[0].startswith('protocol.work_renew_')]
        self.assertEqual(calls,[('protocol.work_renew_review',{'producer_slot':1}),
            ('protocol.work_renew_confirm',{'review_id':'PUBLIC-private-handle','attempts':65536,'compute':'CPU_GPU'})])
        self.assertIn('Beräkning · CPU + GPU',text)
        self.assertIn('9007199254740993 atomer',text);self.assertIn('123 atomer',text)
        self.assertIn('ytterligare sändningsförsök',text);self.assertIn('Inväntar certifiering',text)
        self.assertIn('Tidigare sändning är okänd.',text)
        self.assertNotIn('PUBLIC-private-handle',text);self.assertNotIn('a'*64,text)
        self.assertNotIn('Betalningen är utförd',text)

    def test_no_and_eof_discard_review_without_confirming(self):
        for answer in ('nej',EOFError()):
            with self.subTest(answer=type(answer).__name__):
                service,_=self.run_menu(['13','1','GPU',answer,'0'])
                self.assertIn(('protocol.work_renew_cancel',{'review_id':'PUBLIC-private-handle'}),service.calls)
                self.assertFalse(any(name=='protocol.work_renew_confirm' for name,_ in service.calls))

    def test_light_cannot_review_and_work_exhaustion_does_not_claim_a_post(self):
        service=Service();service.state['protocol_network']['node_role']='LIGHT'
        self.run_menu(['13','0'],service)
        self.assertFalse(any(name.startswith('protocol.work_renew_') for name,_ in service.calls))
        service=Service();service.result={'state':'WORK_ATTEMPTS_FINISHED'}
        _,text=self.run_menu(['13','1','','ja','0'],service)
        self.assertIn(('protocol.work_renew_confirm',{'review_id':'PUBLIC-private-handle','attempts':65536,'compute':'CPU'}),service.calls)
        self.assertIn('Inget nytt sändningsförsök gjordes',text)
        self.assertNotIn('Inväntar certifiering',text)

    def test_changed_connection_cancels_instead_of_confirming(self):
        service=Service();answers=iter(['1','GPU','ja'])
        def read(_):
            value=next(answers)
            if value=='ja':service.state['protocol_network']['connection_generation']=5
            return value
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            terminal_menu._renew_producer_work(service,read,lambda _:None)
        self.assertFalse(any(name=='protocol.work_renew_confirm' for name,_ in service.calls))
        self.assertIn(('protocol.work_renew_cancel',{'review_id':'PUBLIC-private-handle'}),service.calls)

    def test_uncertain_attempt_points_to_receipt_without_confirming_again(self):
        service=Service();service.result={'state':'BROADCAST_OUTCOME_UNKNOWN','renewal_recorded':True}
        _,text=self.run_menu(['13','1','','ja','0'],service)
        self.assertIn('Sändningsförsöket är registrerat. Utfallet är ännu okänt. Kontrollera betalningens kvitto.',text)
        self.assertEqual(sum(name=='protocol.work_renew_confirm' for name,_ in service.calls),1)

    def test_queue_choice_saves_recovery_instead_of_confirming_a_post(self):
        service=Service();service.queue_available=True
        service.result={'state':'WORK_RENEWAL_QUEUE_AUTHORIZED','broadcast_attempts':0}
        _,text=self.run_menu(['13','1','','kö','0'],service)
        self.assertIn(('protocol.work_renew_confirm',{'review_id':'PUBLIC-private-handle','authorize_queue':True}),service.calls)
        self.assertIn('Återhämtningen är sparad',text)
        self.assertNotIn('Beräknar ett nytt arbetsbevis',text)


class WorkRenewalHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[];scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<connection presentation>','exec'),scope)
        cls.request=staticmethod(scope['networkConnectionRequest'])

    def host(self):
        service=Service()
        def submit(name,callback):callback();return True,'{}'
        ui=SimpleNamespace(try_submit=submit,submit=lambda name,callback:callback() or '{}',
            interrupt=lambda name,callback:callback() or '{}')
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        service.request_stop=lambda:None
        return host,service

    def test_adapter_exposes_result_and_consumes_confirm_once(self):
        host,service=self.host()
        self.request(host,'work_review',json.dumps({'producer_slot':1,'expected_generation':4}))
        self.assertEqual(host._network_work_result['state'],'WORK_RENEWAL_REVIEW')
        values=json.dumps({'review_id':'PUBLIC-private-handle','attempts':65536,'expected_generation':4})
        self.request(host,'work_confirm',values);self.request(host,'work_confirm',values)
        self.assertEqual(sum(name=='protocol.work_renew_confirm' for name,_ in service.calls),1)
        self.assertEqual(host._network_work_result['state'],'ERROR')

    def test_runtime_generation_change_denies_confirmation(self):
        host,service=self.host()
        self.request(host,'work_review',json.dumps({'producer_slot':0,'expected_generation':4}))
        service.state['protocol_network']['connection_generation']=5
        self.request(host,'work_confirm',json.dumps({'review_id':'PUBLIC-private-handle','expected_generation':4}))
        self.assertFalse(any(name=='protocol.work_renew_confirm' for name,_ in service.calls))
        self.assertEqual(host._network_work_result['error'],'GG_PROTOCOL_WORK_RENEWAL_SOURCE_CHANGED')

    def test_unverified_contact_denies_confirmation(self):
        host,service=self.host()
        self.request(host,'work_review',json.dumps({'producer_slot':0,'expected_generation':4}))
        service.state['lan']['connection_state']='UNOBSERVED'
        self.request(host,'work_confirm',json.dumps({'review_id':'PUBLIC-private-handle','expected_generation':4}))
        self.assertFalse(any(name=='protocol.work_renew_confirm' for name,_ in service.calls))
        self.assertEqual(host._network_work_result['error'],'GG_PROTOCOL_FULL_NODE_REQUIRED')

    def test_priority_disconnect_invalidates_queued_confirmation(self):
        host,service=self.host()
        self.request(host,'work_review',json.dumps({'producer_slot':0,'expected_generation':4}))
        queued=[]
        ui=SimpleNamespace(try_submit=lambda name,callback:(queued.append(callback) is None,'{}'),
            interrupt=lambda name,callback:queued.append(callback) or '{}')
        host._network_connection_ui_runtime=lambda:ui
        self.request(host,'work_confirm',json.dumps({'review_id':'PUBLIC-private-handle','expected_generation':4}))
        self.request(host,'disconnect','{}')
        for callback in queued:callback()
        self.assertFalse(any(name=='protocol.work_renew_confirm' for name,_ in service.calls))
        self.assertIn(('protocol.node_stop',{}),service.calls)


class WorkRenewalPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        os.environ.setdefault('QT_QUICK_BACKEND','software')
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])

    def test_review_is_optional_single_confirm_and_target_change_clears_it(self):
        from PySide6.QtCore import QObject,QMetaObject,QPointF,QUrl,Signal,Slot
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        class Host(QObject):
            networkConnectionUpdated=Signal(str)
            def __init__(self):
                super().__init__();self.calls=[]
                self.contact_at_review='CONNECTED'
                self.queue_available=False
                self.value={'choices':{'connections':[{'id':'public-network','label':'Public fixture','limits':{}}]},
                    'snapshot':Service().state,'ui_operation':{},'work_result_revision':0}
            @Slot(result=str)
            def networkConnectionStatus(self):return json.dumps(self.value)
            @Slot(str,str,result=str)
            def networkConnectionRequest(self,action,raw):
                self.calls.append((action,json.loads(raw)));self.value['work_result_revision']+=1
                if action=='work_review':self.value['snapshot']['lan']['connection_state']=self.contact_at_review
                self.value['work_result']=review() if action=='work_review' else {'state':'MEMPOOL_ACCEPTED' if action=='work_confirm' else 'CANCELLED'}
                if action=='work_review' and self.queue_available:
                    self.value['work_result'].update(queue_recovery_available=True,queue_account='PublicWallet')
                if self.calls[-1][1].get('authorize_queue') is True:
                    self.value['work_result']={'state':'WORK_RENEWAL_QUEUE_AUTHORIZED','broadcast_attempts':0}
                return json.dumps(dict(self.value,request_accepted=True))
        host=Host()
        engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ProtocolConnectionPopup.qml')))
        popup=component.createWithInitialProperties({'surfaceHost':host})
        self.assertIsNotNone(popup,[e.toString() for e in component.errors()])
        window=QQuickWindow()
        def pump():
            end=time.monotonic()+.08
            while time.monotonic()<end:self.app.processEvents()
        try:
            window.resize(1000,1000);popup.setParentItem(window.contentItem());window.show()
            QMetaObject.invokeMethod(popup,'open');pump()
            normal_height=popup.height()
            self.assertFalse(popup.findChild(QQuickItem,'connectionWorkToggle').isVisible())
            popup.setProperty('settingsOpen',True);popup.setProperty('workOpen',True);pump()
            QMetaObject.invokeMethod(popup,'reviewWork');pump()
            self.assertEqual([action for action,_ in host.calls],['work_review'])
            self.assertTrue(popup.findChild(QQuickItem,'connectionWorkConfirm').isVisible())
            self.assertTrue(popup.findChild(QQuickItem,'connectionWorkLegacyStatus').isVisible())
            summary=popup.findChild(QQuickItem,'connectionWorkSummary')
            confirmation=popup.findChild(QQuickItem,'connectionWorkConfirm')
            viewport=popup.findChild(QQuickItem,'connectionScroll')
            self.assertIn('9007199254740993',summary.property('text'))
            self.assertGreaterEqual(summary.mapToItem(viewport,QPointF(0,0)).y(),0)
            self.assertLessEqual(confirmation.mapToItem(viewport,QPointF(0,confirmation.height())).y(),viewport.height())
            self.assertGreater(viewport.property('contentItem').property('contentY'),0)
            popup.findChild(QQuickItem,'connectionMiningCompute').setProperty('currentIndex',2)
            QMetaObject.invokeMethod(popup,'confirmWork');pump()
            self.assertEqual([action for action,_ in host.calls],['work_review','work_confirm'])
            self.assertEqual(host.calls[-1][1]['compute'],'CPU_GPU')
            self.assertIn('Inväntar certifiering',popup.property('workMessage'))
            QMetaObject.invokeMethod(popup,'confirmWork');pump()
            self.assertEqual(sum(action=='work_confirm' for action,_ in host.calls),1)

            host.value['work_result_revision']+=1
            host.value['work_result']={'state':'BROADCAST_OUTCOME_UNKNOWN','renewal_recorded':True}
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertEqual(popup.property('workMessage'),
                'Sändningsförsöket är registrerat. Utfallet är ännu okänt. Kontrollera betalningens kvitto.')
            self.assertFalse(confirmation.isVisible())

            host.value['work_result_revision']+=1
            host.value['work_result']={'state':'ERROR','error':'GG_PROTOCOL_WORK_RENEWAL_DEADLINE'}
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertIn('Tidsgränsen',popup.property('workMessage'))
            self.assertFalse(confirmation.isVisible())

            host.contact_at_review='UNOBSERVED'
            QMetaObject.invokeMethod(popup,'reviewWork');pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionWorkSummary').isVisible())
            self.assertFalse(confirmation.isEnabled())
            self.assertIn('Inväntar verifierad kontakt',popup.findChild(QQuickItem,'connectionWorkResult').property('text'))
            QMetaObject.invokeMethod(popup,'confirmWork');pump()
            self.assertEqual(sum(action=='work_confirm' for action,_ in host.calls),1)
            host.value['snapshot']['lan']['connection_state']='CONNECTED'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertTrue(confirmation.isVisible())
            self.assertTrue(confirmation.isEnabled())

            host.value['snapshot']['lan']['connection_state']='UNOBSERVED'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            host.value['snapshot']['protocol_network']['connection_generation']=5
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            host.value['snapshot']['lan']['connection_state']='CONNECTED'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            self.assertFalse(confirmation.isVisible())
            host.queue_available=True;host.contact_at_review='CONNECTED'
            popup.setProperty('workOpen',True)
            QMetaObject.invokeMethod(popup,'reviewWork');pump()
            self.assertTrue(popup.findChild(QQuickItem,'connectionWorkAuthorizeQueue').isVisible())
            QMetaObject.invokeMethod(popup,'authorizeWorkQueue');pump()
            self.assertEqual(host.calls[-1],('work_confirm',{'review_id':'PUBLIC-private-handle',
                'authorize_queue':True,'expected_generation':5}))
            self.assertIn('Återhämtningen är sparad',popup.property('workMessage'))
            host.value['snapshot']['protocol_network']['node_role']='LIGHT'
            host.networkConnectionUpdated.emit(json.dumps(host.value));pump()
            before_calls=len(host.calls)
            QMetaObject.invokeMethod(popup,'reviewWork');pump()
            self.assertEqual(len(host.calls),before_calls)
            self.assertFalse(popup.findChild(QQuickItem,'connectionWorkToggle').isVisible())
            popup.setProperty('settingsOpen',False);pump()
            self.assertAlmostEqual(popup.height(),normal_height,delta=1)
            self.assertFalse(warnings,warnings)
        finally:
            popup.setParentItem(None);window.close();popup.deleteLater();self.app.processEvents()


if __name__=='__main__':unittest.main()
