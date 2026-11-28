"""Protected attempted creator waits; no SDK node/certificate claims."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_protocol_runtime as runtime
from backend.gg_node_store import pack
from tests.test_financial_general_clients import public_key
from tests.test_protocol_pool_stale import PoolStaleWorkTests


class PoolCreatorWaitTests(unittest.TestCase):
    setUp = PoolStaleWorkTests.setUp
    change = PoolStaleWorkTests.change

    def host(self, marker='ATTEMPTED'):
        self.profile._meta['protocol_producer']['broadcast'][self.identifier]=marker
        self.controller.owner=SimpleNamespace(_lock=self.profile._lock,_db=self.db,
            descriptor=lambda:{'public_keys':[public_key(300).pubkey().hex(),self.key]})
        self.controller.pools={'Pool':self.book}
        self.controller._relay_policy={'pool':'Pool','producer_slot':0,'share_target':'f'*64}
        self.session=object();self.controller._relay_session=self.session
        self.profile.signers=lambda:(public_key(300),[self.creator])
        return {'method':'pool_job','payout_account':public_key(401).pubkey().hex()}

    def request_job(self,request):
        return self.controller._relay_request(self.node,self.worker.pubkey().hex(),request,self.session)

    def test_actual_manifest_attempt_guard_waits_without_adding_assignment_or_resetting(self):
        request=self.host();before=deepcopy(self.profile._meta);head=deepcopy(self.book._head)
        with self.assertRaisesRegex(ValueError,'^GG_POOL_WAITING_FOR_CREATOR_SELECTION$'):
            self.request_job(request)
        self.assertEqual(self.profile._meta,before);self.assertEqual(self.book._head,head)
        self.assertEqual(self.db.execute('SELECT count(*) FROM protocol_work').fetchone()[0],0)

    def test_unsent_exact_manifest_is_unchanged_and_no_submission_is_attempted(self):
        request=self.host('UNSENT');before=deepcopy(self.profile._meta)
        self.engine.submit_pending=Mock(side_effect=AssertionError('unexpected submission'))
        result=self.request_job(request)
        self.assertEqual(result['manifest']['body']['block'],self.identifier)
        self.assertEqual(result['manifest']['body']['job'],self.job.document())
        self.assertEqual(self.profile._meta,before);self.engine.submit_pending.assert_not_called()

    def test_legacy_unknown_and_malformed_marker_stay_terminal(self):
        for marker,code in (('LEGACY_UNKNOWN','GG_PROTOCOL_BROADCAST_REVIEW_REQUIRED'),
                            ('NOT_A_STATE','GG_PROTOCOL_BROADCAST_STORE')):
            request=self.host(marker);head=deepcopy(self.book._head)
            with self.subTest(marker=marker),self.assertRaisesRegex(ValueError,'^'+code+'$'):
                self.request_job(request)
            self.assertEqual(self.book._head,head)

    def test_changed_valid_core_cannot_be_classified_as_an_attempt_wait(self):
        self.host();changed=deepcopy(self.core);changed['body']['rank']='2'
        from backend import gg_financial_dag as financial
        changed['signature']=self.creator.sign_message(financial.DOMAIN+b'DAG-BLOCK-SIGN-v2\0'+pack(changed['body'])).hex()
        with patch.object(self.engine,'original',return_value=pack(changed)):
            with self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_ORIGINAL_CHANGED$'):
                self.controller._pool_creator_wait(self.node,self.key,self.identifier,self.core)

    def test_corrupt_original_and_forged_share_are_not_retryable_waits(self):
        self.host()
        with patch.object(self.engine,'original',return_value=b'{}'):
            with self.assertRaises(ValueError) as caught:
                self.controller._pool_creator_wait(self.node,self.key,self.identifier,self.core)
            self.assertNotEqual(str(caught.exception),'GG_POOL_WAITING_FOR_CREATOR_SELECTION')
        bad=deepcopy(self.share);bad['solution']['signature']='0'*128
        with patch.object(self.controller,'_pool_creator_wait') as classify:
            with self.assertRaises(ValueError):self.controller._pool_accept_share(self.book,bad)
            classify.assert_not_called()

    def test_stale_selected_core_remains_stale_even_with_attempt_marker(self):
        self.host();self.change('selected-head');before=deepcopy(self.book._head)
        with self.assertRaisesRegex(ValueError,'^GG_POOL_JOB_STALE$'):
            self.controller._pool_accept_share(self.book,self.share)
        self.assertEqual(self.book._head,before)

    def test_claim_race_retains_valid_share_without_income_or_post(self):
        self.host()
        self.engine.submit_pending=Mock(side_effect=AssertionError('must not POST'))
        with self.assertRaisesRegex(ValueError,'^GG_POOL_WAITING_FOR_CREATOR_SELECTION$'):
            self.controller._pool_accept_share(self.book,self.share)
        self.engine.submit_pending.assert_not_called()
        self.assertEqual(len(list(self.book._rows('SHARE','0'))),1)
        self.assertIsNone(self.book._get('INCOME','1'))
        self.assertEqual(self.db.execute('SELECT count(*) FROM protocol_work').fetchone()[0],0)

    def test_only_dedicated_wait_retries_under_existing_finite_worker_deadline(self):
        for code,calls_wanted in (('GG_POOL_WAITING_FOR_CREATOR_SELECTION',2),
                                  ('GG_PROTOCOL_BROADCAST_REVIEW_REQUIRED',1),
                                  ('GG_PROTOCOL_BROADCAST_STORE',1)):
            control=runtime.ProtocolRuntime()
            control.node=SimpleNamespace(profile=SimpleNamespace(native_node_signer=lambda:self.worker))
            calls=[]
            def work(*unused):
                calls.append(1)
                if len(calls)==1:raise ValueError(code)
                control._mine_cancel.set()
            control._pool_work_once=work
            control._pool_work(SimpleNamespace(public_address=lambda:public_key(401).pubkey().hex()),1,1)
            self.assertEqual(len(calls),calls_wanted)
            self.assertEqual(control._pool_worker['state'],'STOPPED')


if __name__=='__main__':unittest.main()
