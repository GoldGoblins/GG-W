"""Wallet result/status policy on explicit account, transport and SDK seams.

No live nodes or actors are created. Local-lock cases use disposable protected
test profiles; these checks do not establish native admission or execution.
"""
from contextlib import ExitStack,nullcontext
from copy import deepcopy
import json
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_wallets as wallets


class WalletRegistrationOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.pin={'genesis_hash':'a'*64}
        self.address='d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        self.raw=b'PUBLIC exact signed original; signatures are outside this policy test'
        self.core={'state':{'height':20}}
        self.verified={'financial_account_exists':False,'certificate_height':'20',
            'financial_account':None}
        self.outcome={'state':'OUTCOME_UNRESOLVED','matches_original':False}
        self.authorization={'intent':{'wallet':{'expires_height':'100'}}}
        self.submission_state='UNSENT';self.work_calls=0;self.transport_calls=0
        self.submit_calls=0;self.response={'state':'MEMPOOL_ACCEPTED','mempool_code':0}
        self.account=SimpleNamespace(name='Wallet',public_address=lambda:self.address,
            anchor=lambda:deepcopy(self.pin),original=Mock(return_value=self.raw),
            pending_authorization=Mock(return_value=self.raw),batch_count=lambda:1,
            operation_submission_status=lambda raw:{'state':self.submission_state},
            remember_account=Mock(),sign_operation=Mock(),review_wallet_registration=Mock())
        self.node=SimpleNamespace(anchor=self.pin,binary='PUBLIC SDK seam',_stamp=None)
        self.node.selected_proof=Mock(side_effect=lambda kind,address,**kw:{'kind':kind})
        self.controller=SimpleNamespace(accounts={'Wallet':self.account},_node=lambda:self.node,
            _cancel=threading.Event(),_transfers={},_wallet_jobs={},_wallet_prepared={},
            _code=lambda error:str(error),dispatch=self.submit)
        self.job={'state':'REGISTERING','batch':'1'}
        self.controller._wallet_jobs[self.account.name]=self.job
        self.stack.enter_context(patch.object(wallets,'_policy',side_effect=lambda controller:
            (self.node,deepcopy(self.core),{'active':True})))
        self.stack.enter_context(patch.object(wallets.financial,'verify_account',
            side_effect=lambda *a,**kw:deepcopy(self.verified)))
        self.decode=self.stack.enter_context(patch.object(wallets.operations,'decode_authorization',
            side_effect=lambda *a,**kw:deepcopy(self.authorization)))
        self.stack.enter_context(patch.object(wallets.operations,'receipt_selector',return_value='PUBLIC selector'))
        self.sdk_outcome=self.stack.enter_context(patch.object(wallets.operations,'outcome',
            side_effect=lambda *a,**kw:deepcopy(self.outcome)))

    def submit(self,command,args):
        # The durable exact-original guard is an explicit account seam here;
        # its real atomic persistence is covered by the account journal tests.
        self.assertEqual(command,'protocol.operation_submit')
        self.assertEqual(args,{'profile':'Wallet','attempts':65536})
        self.submit_calls+=1
        if self.submission_state!='UNSENT':
            raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED')
        self.work_calls+=1;self.submission_state='ATTEMPTED';self.transport_calls+=1
        if isinstance(self.response,Exception):raise self.response
        return deepcopy(self.response)

    def drive(self):
        wallets._drive(self.controller,self.account,self.job)

    def status(self):
        return wallets.status(self.controller,{'profile':self.account.name})

    def assert_original_unchanged(self):
        self.assertEqual(self.account.original('1'),self.raw)
        self.account.sign_operation.assert_not_called()
        self.account.review_wallet_registration.assert_not_called()
        self.assertEqual(self.controller._transfers,{})

    def test_native_rejection_reaches_status_as_only_public_reason_and_uint32(self):
        secret='PUBLIC fake private transport payload must never appear'
        self.response={'state':'MEMPOOL_REJECTED','mempool_code':17,
            'rejection_code':'GG_MINING_WORK_INVALID','log':secret,'data':secret,'codespace':secret}
        self.drive();result=self.status()
        self.assertEqual(self.job['state'],'UNRESOLVED')
        self.assertEqual(self.job['error'],'GG_MINING_WORK_INVALID')
        self.assertEqual(self.job['mempool_code'],17)
        self.assertEqual(result['state'],'UNRESOLVED')
        self.assertEqual(result['error'],'GG_MINING_WORK_INVALID')
        self.assertEqual(result['mempool_code'],17)
        self.assertNotIn(secret,json.dumps(result));self.assertNotIn(secret,json.dumps(self.job))
        self.assertFalse(result['exists']);self.assertFalse(result['mining_started'])
        self.assertEqual((self.work_calls,self.transport_calls),(1,1))
        self.assert_original_unchanged()

    def test_unknown_native_reason_cannot_become_a_public_error_even_with_gg_prefix(self):
        for reason in ('GG_PRIVATE_SECRET_VALUE','secret=value','GG_MINING_WORK_INVALID\nsecret',
                       {'private':'value'},None):
            with self.subTest(reason=reason):
                self.submission_state='UNSENT'
                self.response={'state':'MEMPOOL_REJECTED','mempool_code':1,
                    'rejection_code':reason,'log':'PUBLIC hidden log'}
                self.drive();result=self.status()
                self.assertEqual(result['state'],'UNRESOLVED')
                self.assertEqual(result['error'],'GG_PROTOCOL_OPERATION_MEMPOOL_REJECTED')
                self.assertEqual(self.job['error'],'GG_PROTOCOL_OPERATION_MEMPOOL_REJECTED')
                self.assertNotIn('PUBLIC hidden log',json.dumps(result))

    def test_malformed_numeric_codes_never_change_rejection_to_acceptance(self):
        for code in (-1,2**32,True,0.0,'0',None,[],{}):
            with self.subTest(code=code):
                self.submission_state='UNSENT';self.job['mempool_code']=99
                self.response={'state':'MEMPOOL_REJECTED','mempool_code':code,
                    'rejection_code':'GG_MINING_WORK_INVALID'}
                self.drive();result=self.status()
                self.assertEqual(result['state'],'UNRESOLVED')
                self.assertNotIn('mempool_code',self.job)
                self.assertNotIn('mempool_code',result)
        for code in (0,2**32-1):
            with self.subTest(valid_uint32=code):
                self.submission_state='UNSENT'
                self.response={'state':'MEMPOOL_REJECTED','mempool_code':code}
                self.drive();result=self.status()
                self.assertEqual(result['state'],'UNRESOLVED')
                self.assertEqual(result['mempool_code'],code)

    def test_mempool_acceptance_waits_for_matching_sdk_receipt_and_consumed_nonce(self):
        self.drive();self.assertEqual(self.job['state'],'REGISTERING')
        self.assertEqual(self.status()['state'],'REGISTERING')
        for matches,state,exists,nonce in (
                (False,'WALLET_REGISTERED',True,1),
                (True,'OUTCOME_UNRESOLVED',True,1),
                (True,'WALLET_REGISTERED',False,0),
                (True,'WALLET_REGISTERED',True,0)):
            with self.subTest(matches=matches,state=state,exists=exists,nonce=nonce):
                self.outcome={'matches_original':matches,'state':state,'receipt':{'PUBLIC':'receipt'}}
                self.verified.update(financial_account_exists=exists,
                    financial_account={'nonce':str(nonce)} if exists else None)
                self.assertEqual(self.status()['state'],'REGISTERING')
        self.outcome={'matches_original':True,'state':'WALLET_REGISTERED','receipt':{'PUBLIC':'receipt'}}
        self.verified.update(financial_account_exists=True,financial_account={'nonce':'1'})
        result=self.status()
        self.assertEqual(result['state'],'REGISTERED');self.assertTrue(result['account_verified'])
        self.assertTrue(result['exists']);self.assertEqual(result['receipt'],{'PUBLIC':'receipt'})
        self.assertEqual(self.sdk_outcome.call_args.args[0],self.raw)
        self.assertEqual((self.work_calls,self.transport_calls),(1,1))
        self.assert_original_unchanged()

    def test_matching_sdk_receipt_resolves_historical_rejection_even_after_local_expiry(self):
        self.response={'state':'MEMPOOL_REJECTED','mempool_code':1,
            'rejection_code':'GG_MINING_WORK_INVALID'}
        self.drive();self.core['state']['height']=101
        self.assertEqual(self.status()['state'],'EXPIRED')
        self.outcome={'matches_original':True,'state':'WALLET_REGISTERED','receipt':{'PUBLIC':'receipt'}}
        self.verified.update(financial_account_exists=True,financial_account={'nonce':'1'})
        self.assertEqual(self.status()['state'],'REGISTERED')
        self.assertEqual(self.job['error'],'GG_MINING_WORK_INVALID')
        self.assertEqual(self.job['state'],'REGISTERED')
        self.assertEqual((self.work_calls,self.transport_calls),(1,1))
        self.assert_original_unchanged()

    def test_rejected_or_uncertain_claimed_original_never_mines_or_transports_again(self):
        for response in ({'state':'MEMPOOL_REJECTED','mempool_code':1},
                         ValueError('GG_PROTOCOL_OPERATION_UNAVAILABLE'),
                         ValueError('GG_PROTOCOL_ACCOUNT_BUSY')):
            with self.subTest(response=type(response).__name__):
                self.submission_state='UNSENT';self.work_calls=0;self.transport_calls=0
                before_submits=self.submit_calls
                self.response=response;self.drive()
                self.assertEqual(self.submit_calls,before_submits+1)
                self.assertEqual(self.job['state'],'UNRESOLVED')
                self.assertEqual(self.submission_state,'ATTEMPTED')
                for _ in range(3):self.assertEqual(self.status()['state'],'UNRESOLVED')
                with patch.object(wallets,'_start') as start:
                    with self.assertRaisesRegex(ValueError,'EXISTING_OR_PENDING'):
                        wallets.dispatch(self.controller,'protocol.wallet_continue',{'profile':'Wallet'})
                start.assert_not_called()
                self.drive()  # Accidental worker reentry still meets the durable guard first.
                self.assertEqual(self.job['state'],'UNRESOLVED')
                self.assertEqual((self.work_calls,self.transport_calls),(1,1))
                self.assert_original_unchanged()

    def test_uncertain_exception_text_is_not_retained_or_exposed(self):
        for message in ('PUBLIC fake private token=value','GG_PRIVATE_SECRET_VALUE'):
            with self.subTest(message=message):
                self.submission_state='UNSENT';self.response=ValueError(message)
                self.drive();result=self.status()
                self.assertEqual(self.job['state'],'UNRESOLVED')
                self.assertEqual(self.job['error'],'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED')
                self.assertEqual(result['error'],'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED')
                self.assertNotIn(message,json.dumps(self.job));self.assertNotIn(message,json.dumps(result))

    def test_status_redacts_old_untrusted_job_diagnostics_without_a_submission(self):
        self.job.update(state='UNRESOLVED',error='GG_PRIVATE_HISTORICAL_SECRET',
            mempool_code=True,log='PUBLIC fake raw native log')
        result=self.status()
        self.assertEqual(result['error'],'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED')
        self.assertNotIn('mempool_code',result)
        self.assertNotIn('GG_PRIVATE_HISTORICAL_SECRET',json.dumps(result))
        self.assertNotIn('PUBLIC fake raw native log',json.dumps(result))
        self.assertEqual(self.submit_calls,0)

    def test_anchor_expired_worker_error_remains_expired_without_transport_retries(self):
        self.controller.dispatch=Mock(side_effect=ValueError('GG_WALLET_REGISTRATION_ANCHOR_EXPIRED'))
        self.drive();result=self.status()
        self.assertEqual(result['state'],'EXPIRED')
        self.assertEqual(result['error'],'GG_WALLET_REGISTRATION_ANCHOR_EXPIRED')
        self.controller.dispatch.assert_called_once()
        self.assertEqual((self.work_calls,self.transport_calls),(0,0))

    def test_local_busy_account_wait_releases_to_one_original_submission(self):
        # Reuse the retained-original fixture, including its ArtifactBudget,
        # real account lock/claim and real operation dispatch. SDK proof and
        # LIGHT transport remain explicit local seams; no actor is started.
        self.stack.close()
        from tests import test_protocol_operation_work_window as operation_fixtures
        fixture=operation_fixtures.WalletOperationWorkWindowTests('runTest')
        self.addCleanup(fixture.doCleanups);fixture.setUp();fixture.use_light()
        app=fixture.app;account=fixture.account;job={'state':'REGISTERING','batch':'1'}
        wait_seen=threading.Event();observed=[];dispatch=app.dispatch
        def submit(command,args):
            result=dispatch(command,args);observed.append(result)
            if result.get('state')=='WAIT_FOR_ACCOUNT_UNLOCK':wait_seen.set()
            return result
        app.dispatch=submit
        with patch.object(wallets.operations,'assemble',wraps=wallets.operations.assemble) as work,\
                patch.object(account,'claim_operation_submission',wraps=account.claim_operation_submission) as claim,\
                patch.object(fixture.node,'verification',side_effect=lambda:nullcontext()) as verification,\
                patch.object(app,'_dispatch',wraps=app._dispatch) as admitted:
            worker=threading.Thread(target=wallets._drive,args=(app,account,job),daemon=True)
            account._lock.acquire()
            try:
                worker.start();self.assertTrue(wait_seen.wait(2),'local lock wait was not observed')
                self.assertEqual(observed[0],{'state':'WAIT_FOR_ACCOUNT_UNLOCK','broadcast_attempts':0,
                    'operation_executed_asserted':False})
                work.assert_not_called();claim.assert_not_called();admitted.assert_not_called()
                verification.assert_not_called();fixture.node._transport.call.assert_not_called()
            finally:
                account._lock.release();worker.join(3)
                if worker.is_alive():app._cancel.set();worker.join(2)
            self.assertFalse(worker.is_alive());self.assertEqual(job['state'],'REGISTERING')
            self.assertEqual(work.call_count,1);claim.assert_called_once_with(fixture.raw)
            self.assertEqual(admitted.call_count,1);self.assertEqual(verification.call_count,1)
        fixture.node._transport.call.assert_called_once()
        self.assertEqual(observed[-1]['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(account.operation_submission_status(fixture.raw)['state'],'ATTEMPTED')
        self.assertEqual(account.original('1'),fixture.raw);self.assertEqual(account.batch_count(),1)

    def test_local_busy_account_claimed_before_release_stops_without_work_or_transport(self):
        self.stack.close()
        from tests import test_protocol_operation_work_window as operation_fixtures
        fixture=operation_fixtures.WalletOperationWorkWindowTests('runTest')
        self.addCleanup(fixture.doCleanups);fixture.setUp();fixture.use_light()
        app=fixture.app;account=fixture.account;job={'state':'REGISTERING','batch':'1'}
        wait_seen=threading.Event();dispatch=app.dispatch;observed=[]
        def submit(command,args):
            result=dispatch(command,args);observed.append(result)
            if result.get('state')=='WAIT_FOR_ACCOUNT_UNLOCK':wait_seen.set()
            return result
        app.dispatch=submit
        with patch.object(wallets.operations,'assemble',wraps=wallets.operations.assemble) as work,\
                patch.object(account,'claim_operation_submission',wraps=account.claim_operation_submission) as claim,\
                patch.object(fixture.node,'verification',side_effect=lambda:nullcontext()) as verification,\
                patch.object(app,'_dispatch',wraps=app._dispatch) as admitted:
            worker=threading.Thread(target=wallets._drive,args=(app,account,job),daemon=True)
            account._lock.acquire()
            try:
                worker.start();self.assertTrue(wait_seen.wait(2),'local lock wait was not observed')
                self.assertEqual(observed[0],{'state':'WAIT_FOR_ACCOUNT_UNLOCK','broadcast_attempts':0,
                    'operation_executed_asserted':False})
                work.assert_not_called();claim.assert_not_called();admitted.assert_not_called()
                verification.assert_not_called();fixture.node._transport.call.assert_not_called()
                account.claim_operation_submission(fixture.raw)
            finally:
                account._lock.release();worker.join(3)
                if worker.is_alive():app._cancel.set();worker.join(2)
            self.assertFalse(worker.is_alive());self.assertEqual(job['state'],'UNRESOLVED')
            self.assertEqual(job['error'],'GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED')
            work.assert_not_called();claim.assert_called_once_with(fixture.raw)
            self.assertEqual(admitted.call_count,1);self.assertEqual(verification.call_count,1)
        fixture.node._transport.call.assert_not_called()
        self.assertEqual(account.operation_submission_status(fixture.raw)['state'],'ATTEMPTED')
        self.assertEqual(account.original('1'),fixture.raw);self.assertEqual(account.batch_count(),1)


if __name__=='__main__':unittest.main()
