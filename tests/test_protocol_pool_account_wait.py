"""Real local lock contention; SDK/lifecycle fixtures are explicit policy seams.

No key, filesystem, native process, network or economic actor is started.
"""
from contextlib import contextmanager
from queue import Queue
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_runtime as runtime,gg_owned_public_verification as owned
from backend.gg_protocol_light import LightProtocolNode


class LightPoolAccountWaitTests(unittest.TestCase):
    def fixture(self):
        def profile():
            return SimpleNamespace(_lock=threading.RLock(),_db=object(),_lease=object(),_closed=False,_failed=False)
        control=runtime.ProtocolRuntime();owner=profile();native=profile();account=profile()
        node=LightProtocolNode.__new__(LightProtocolNode)
        node.owner=owner;node.profile=native;node._node={'process':object()}
        checked=threading.Event();node._check_start=Mock(side_effect=checked.set)
        scopes=[]
        @contextmanager
        def verification(*,deadline=None):
            scopes.append(deadline)
            yield
        node.verification=verification;control.node=node;control.owner=owner;control.accounts={'Selected':account}
        result={'state':'EXACT_PUBLIC_RESULT'};control._dispatch=Mock(return_value=result)
        return SimpleNamespace(control=control,node=node,owner=owner,profile=native,account=account,
            checked=checked,scopes=scopes,result=result)

    def contended(self,case,command='protocol.pool_info',args=None):
        held=threading.Event();release=threading.Event();answer=Queue()
        def hold():
            with case.account._lock:
                held.set();release.wait(3)
        def dispatch():
            try:answer.put(('result',case.control.dispatch(command,args or {'account_profile':'Selected'})))
            except BaseException as error:answer.put(('error',error))
        holder=threading.Thread(target=hold);holder.start();self.assertTrue(held.wait(1))
        worker=threading.Thread(target=dispatch);worker.start()
        def cleanup():
            case.control._cancel.set();release.set();worker.join(2);holder.join(2)
            self.assertFalse(worker.is_alive());self.assertFalse(holder.is_alive())
        self.addCleanup(cleanup)
        self.assertTrue(case.checked.wait(1))
        return release,answer,worker

    def payment(self,case,command):
        if command=='protocol.payment_prepare':
            return {'profile':'Selected','recipient':'0x'+'a'*64,'amount_atomic':'1'}
        identifier='b'*32
        case.pending=dict(profile='Selected',account=case.account,node=case.node,
            epoch=case.node._node,review=object())
        case.control._payment_prepared={identifier:case.pending}
        return {'review_id':identifier}

    def test_public_pool_calls_wait_without_control_then_dispatch_once_with_frozen_args(self):
        for command in ('protocol.pool_info','protocol.pool_work_start'):
            with self.subTest(command=command):
                case=self.fixture();args={'account_profile':'Selected'}
                if command.endswith('start'):args.update(expected_pool='f'*64,duration_seconds=20,attempts=1)
                wanted=dict(args);began=time.monotonic();release,answer,worker=self.contended(case,command,args)
                case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])
                self.assertTrue(case.control._control.acquire(blocking=False));case.control._control.release()
                args['account_profile']='ChangedByCaller';release.set();worker.join(2)
                self.assertFalse(worker.is_alive());kind,result=answer.get_nowait()
                self.assertEqual(kind,'result');self.assertIs(result,case.result)
                case.control._dispatch.assert_called_once_with(command,wanted)
                self.assertEqual(len(case.scopes),1);self.assertGreater(case.scopes[0],began)
                self.assertLessEqual(case.scopes[0],began+60.1)

    def test_wait_cancellation_stops_before_verification_or_dispatch(self):
        case=self.fixture();_,answer,worker=self.contended(case)
        case.control._cancel.set();worker.join(1)
        self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
        self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_TARGET_STOPPED')
        case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])
        self.assertTrue(case.control._control.acquire(blocking=False));case.control._control.release()

    def test_control_contention_releases_account_before_waiting(self):
        case=self.fixture();waiting=threading.Event();answer=Queue();original_wait=case.control._cancel.wait
        def wait(seconds):
            waiting.set();return original_wait(seconds)
        case.control._cancel.wait=wait
        def dispatch():
            try:answer.put(('result',case.control.dispatch('protocol.pool_info',{'account_profile':'Selected'})))
            except BaseException as error:answer.put(('error',error))
        case.control._control.acquire();control_held=True;worker=threading.Thread(target=dispatch)
        try:
            worker.start();self.assertTrue(waiting.wait(1));case.control._dispatch.assert_not_called()
            self.assertTrue(case.account._lock.acquire(blocking=False));case.account._lock.release()
            case.control._control.release();control_held=False;worker.join(2)
            self.assertFalse(worker.is_alive());kind,result=answer.get_nowait()
            self.assertEqual(kind,'result');self.assertIs(result,case.result);case.control._dispatch.assert_called_once()
        finally:
            case.control._cancel.set()
            if control_held:case.control._control.release()
            worker.join(2);self.assertFalse(worker.is_alive())

    def test_wait_rejects_account_owner_node_process_epoch_and_profile_replacement(self):
        changes=(lambda c:setattr(c.control,'node',object()),lambda c:setattr(c.control,'owner',object()),
            lambda c:c.control.accounts.update(Selected=object()),lambda c:setattr(c.node,'_node',dict(c.node._node)),
            lambda c:c.node._node.update(process=object()),lambda c:setattr(c.account,'_db',object()),
            lambda c:setattr(c.account,'_lease',object()),lambda c:setattr(c.node,'profile',object()))
        for index,change in enumerate(changes):
            with self.subTest(change=index):
                case=self.fixture();_,answer,worker=self.contended(case);change(case);worker.join(1)
                self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
                self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_TARGET_STOPPED')
                case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])

    def test_wait_deadline_is_finite_before_dispatch(self):
        case=self.fixture()
        with patch.object(runtime,'_LIGHT_POOL_ADMISSION_SECONDS',.05):
            began=time.monotonic();_,answer,worker=self.contended(case);worker.join(1)
        self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
        self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_POOL_ACCOUNT_WAIT_TIMEOUT')
        self.assertLess(time.monotonic()-began,1);case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])

    def test_active_proof_scope_does_not_wait_for_contended_account(self):
        case=self.fixture();active=SimpleNamespace(node=case.node,deadline=time.monotonic()+60,check=Mock())
        # ContextVar state belongs to the dispatch thread, not its parent.
        original=case.control.dispatch
        def nested(command,args):
            token=owned._ACTIVE.set(active)
            try:return original(command,args)
            finally:owned._ACTIVE.reset(token)
        case.control.dispatch=nested
        _,answer,worker=self.contended(case);worker.join(1)
        self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
        self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_ACCOUNT_BUSY')
        case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])

    def test_borrowed_control_does_not_wait_or_release_callers_lock(self):
        case=self.fixture();original=case.control.dispatch;retained=[]
        def nested(command,args):
            with case.control._control:
                try:return original(command,args)
                finally:retained.append(case.control._control._is_owned())
        case.control.dispatch=nested
        _,answer,worker=self.contended(case);worker.join(1)
        self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
        self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_ACCOUNT_BUSY')
        self.assertEqual(retained,[True]);case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])

    def test_active_scope_deadline_is_borrowed_and_remote_busy_is_never_retried(self):
        case=self.fixture();active=SimpleNamespace(node=case.node,deadline=time.monotonic()+20,check=Mock())
        token=owned._ACTIVE.set(active)
        try:
            self.assertIs(case.control.dispatch('protocol.pool_info',{'account_profile':'Selected'}),case.result)
        finally:owned._ACTIVE.reset(token)
        self.assertEqual(case.scopes,[active.deadline]);case.control._dispatch.assert_called_once()
        case=self.fixture();case.control._dispatch.side_effect=ValueError('GG_PROTOCOL_ACCOUNT_BUSY')
        with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_ACCOUNT_BUSY$'):
            case.control.dispatch('protocol.pool_info',{'account_profile':'Selected'})
        case.control._dispatch.assert_called_once();self.assertEqual(len(case.scopes),1)

    def test_payment_calls_wait_before_admission_and_dispatch_once_with_frozen_arguments(self):
        for command in ('protocol.payment_prepare','protocol.payment_confirm'):
            with self.subTest(command=command):
                case=self.fixture();args=self.payment(case,command);wanted=dict(args)
                release,answer,worker=self.contended(case,command,args)
                case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])
                self.assertTrue(case.control._control.acquire(blocking=False));case.control._control.release()
                args[next(iter(args))]='ChangedByCaller';release.set();worker.join(2)
                self.assertFalse(worker.is_alive());kind,result=answer.get_nowait()
                self.assertEqual(kind,'result');self.assertIs(result,case.result)
                case.control._dispatch.assert_called_once_with(command,wanted);self.assertEqual(len(case.scopes),1)

    def test_payment_control_contention_releases_account_before_wait(self):
        for command in ('protocol.payment_prepare','protocol.payment_confirm'):
            with self.subTest(command=command):
                case=self.fixture();args=self.payment(case,command);waiting=threading.Event();answer=Queue()
                original_wait=case.control._cancel.wait
                def wait(seconds):waiting.set();return original_wait(seconds)
                case.control._cancel.wait=wait
                def dispatch():
                    try:answer.put(('result',case.control.dispatch(command,args)))
                    except BaseException as error:answer.put(('error',error))
                case.control._control.acquire();held=True;worker=threading.Thread(target=dispatch)
                try:
                    worker.start();self.assertTrue(waiting.wait(1));case.control._dispatch.assert_not_called()
                    self.assertTrue(case.account._lock.acquire(blocking=False));case.account._lock.release()
                    case.control._control.release();held=False;worker.join(2)
                    self.assertFalse(worker.is_alive());kind,value=answer.get_nowait()
                    self.assertEqual(kind,'result');self.assertIs(value,case.result);case.control._dispatch.assert_called_once()
                finally:
                    case.control._cancel.set()
                    if held:case.control._control.release()
                    worker.join(2);self.assertFalse(worker.is_alive())

    def test_payment_wait_cancel_and_timeout_do_not_dispatch_or_consume_pending_review(self):
        for command in ('protocol.payment_prepare','protocol.payment_confirm'):
            for failure in ('cancel','timeout'):
                with self.subTest(command=command,failure=failure):
                    case=self.fixture();args=self.payment(case,command)
                    with patch.object(runtime,'_LIGHT_POOL_ADMISSION_SECONDS',.08 if failure=='timeout' else 15):
                        _,answer,worker=self.contended(case,command,args)
                        if failure=='cancel':case.control._cancel.set()
                        worker.join(1)
                    self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
                    self.assertEqual(kind,'error')
                    self.assertEqual(str(error),'GG_PROTOCOL_TARGET_STOPPED' if failure=='cancel' else 'GG_PROTOCOL_PAYMENT_ACCOUNT_WAIT_TIMEOUT')
                    case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])
                    if command.endswith('confirm'):self.assertIs(case.control._payment_prepared[args['review_id']],case.pending)

    def test_payment_confirm_wait_rejects_consumed_replaced_or_retargeted_review(self):
        changes=(lambda c,key:c.control._payment_prepared.pop(key),
            lambda c,key:c.control._payment_prepared.update({key:dict(c.pending)}),
            lambda c,key:c.pending.update(profile='Other'),lambda c,key:c.pending.update(account=object()),
            lambda c,key:c.pending.update(node=object()),lambda c,key:c.pending.update(epoch=dict(c.node._node)),
            lambda c,key:c.pending.update(review=object()))
        for index,change in enumerate(changes):
            with self.subTest(change=index):
                case=self.fixture();args=self.payment(case,'protocol.payment_confirm')
                _,answer,worker=self.contended(case,'protocol.payment_confirm',args)
                change(case,args['review_id']);worker.join(1)
                self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
                self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PAYMENT_SOURCE_CHANGED')
                case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])

    def test_payment_nested_scopes_do_not_wait_and_dispatched_busy_error_is_not_retried(self):
        for command in ('protocol.payment_prepare','protocol.payment_confirm'):
            for context in ('active','control'):
                with self.subTest(command=command,context=context):
                    case=self.fixture();args=self.payment(case,command);original=case.control.dispatch
                    active=SimpleNamespace(node=case.node,deadline=time.monotonic()+20,check=Mock())
                    def nested(name,values):
                        if context=='active':
                            token=owned._ACTIVE.set(active)
                            try:return original(name,values)
                            finally:owned._ACTIVE.reset(token)
                        with case.control._control:return original(name,values)
                    case.control.dispatch=nested
                    _,answer,worker=self.contended(case,command,args);worker.join(1)
                    self.assertFalse(worker.is_alive());kind,error=answer.get_nowait()
                    self.assertEqual(kind,'error');self.assertEqual(str(error),'GG_PROTOCOL_ACCOUNT_BUSY')
                    case.control._dispatch.assert_not_called();self.assertEqual(case.scopes,[])
            case=self.fixture();args=self.payment(case,command)
            case.control._dispatch.side_effect=ValueError('GG_PROTOCOL_ACCOUNT_BUSY')
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_ACCOUNT_BUSY$'):case.control.dispatch(command,args)
            case.control._dispatch.assert_called_once_with(command,args);self.assertEqual(len(case.scopes),1)

    def test_unopened_prepare_account_and_non_light_node_keep_ordinary_dispatch_route(self):
        case=self.fixture();case.control.accounts={}
        case.control._dispatch_light_pool_account=Mock(side_effect=AssertionError('unopened account entered wait lane'))
        args={'profile':'Unopened','recipient':'0x'+'a'*64,'amount_atomic':'1'}
        self.assertIs(case.control.dispatch('protocol.payment_prepare',args),case.result)
        case.control._dispatch.assert_called_once_with('protocol.payment_prepare',args)
        case.control._dispatch_light_pool_account.assert_not_called()
        for command in ('protocol.payment_prepare','protocol.payment_confirm'):
            case=self.fixture();args=self.payment(case,command);case.control.node=object()
            case.control._dispatch_light_pool_account=Mock(side_effect=AssertionError('non-LIGHT entered wait lane'))
            self.assertIs(case.control.dispatch(command,args),case.result)
            case.control._dispatch_light_pool_account.assert_not_called();case.control._dispatch.assert_called_once_with(command,args)


if __name__=='__main__':unittest.main()
