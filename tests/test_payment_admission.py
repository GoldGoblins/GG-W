"""Actual SQLite admission and durable UI markers in owned disposable state.

No helper executes these fixture commands. No signer, node or network starts.
"""
from copy import deepcopy
import json
import threading
import unittest
from unittest.mock import patch

from tests import test_local_testnet_payment_modal as modal

control=modal.control


class PaymentAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.fixture=modal.PaymentProposalTests()
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root
        self.payment=self.fixture.draft();control.reserve_payment_ui(self.payment)
        self.addCleanup(patch.stopall)
        patch.object(control,'_spawn',side_effect=AssertionError('No fixture actor may start')).start()

    def rows(self,table='commands'):
        db=control.connect(self.root)
        try:return [dict(r) for r in db.execute('SELECT * FROM '+table)]
        finally:db.close()

    def test_busy_control_queue_does_not_consume_marker_or_enqueue_payment(self):
        db=control.connect(self.root)
        try:db.execute("INSERT INTO commands VALUES('busy','CLIENT_RECIPIENT_CHECK','{}','PENDING',1,'{}')")
        finally:db.close()
        result=control.client_payment(self.payment)
        self.assertEqual(result['payment_admission'],'BUSY_NOT_QUEUED')
        self.assertFalse(control._payment_ui_record()['dispatched'])
        self.assertEqual(control.payment_dispatch_state(self.payment),'UNSENT')
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.rows('payment_admissions'),[])

    def test_duplicate_parallel_confirmations_enqueue_exactly_one_request(self):
        barrier=threading.Barrier(3);results=[];errors=[]
        def send():
            barrier.wait()
            try:results.append(control.client_payment(deepcopy(self.payment))['payment_admission'])
            except BaseException as error:errors.append(type(error).__name__)
        threads=[threading.Thread(target=send) for _ in range(2)]
        for thread in threads:thread.start()
        barrier.wait()
        for thread in threads:thread.join(5)
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertEqual(errors,[])
        self.assertCountEqual(results,['ADMITTED','ALREADY_ADMITTED'])
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(len(self.rows('payment_admissions')),1)
        self.assertTrue(control._payment_ui_record()['dispatched'])

    def test_completed_request_is_read_only_and_changed_payload_is_rejected(self):
        control.client_payment(self.payment)
        db=control.connect(self.root)
        try:db.execute("UPDATE commands SET state='DONE'")
        finally:db.close()
        self.fixture.account['nonce']='5'  # Old identity stays read-only even after later account activity.
        self.assertEqual(control.client_payment(self.payment)['payment_admission'],'ALREADY_ADMITTED')
        changed=dict(self.payment,amount_atomic='2')
        with self.assertRaisesRegex(ValueError,'ADMISSION_CHANGED'):control.client_payment(changed)
        self.assertEqual(len(self.rows()),1)

    def test_pre_migration_done_request_cannot_be_enqueued_again(self):
        db=control.connect(self.root)
        try:db.execute("INSERT INTO commands VALUES('legacy','CLIENT_PAYMENT',?,'DONE',1,'{}')",
                       (json.dumps({'payment':self.payment}),))
        finally:db.close()
        self.assertEqual(control.client_payment(self.payment)['payment_admission'],'ALREADY_ADMITTED')
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.rows('payment_admissions')[0]['command_id'],'legacy')
        self.assertEqual(control.payment_dispatch_state(self.payment),'READ_ONLY')

    def test_source_or_nonce_change_fails_before_durable_marker(self):
        self.fixture.account['nonce']='5'
        with self.assertRaises(ValueError):control.client_payment(self.payment)
        self.assertFalse(control._payment_ui_record()['dispatched'])
        self.assertEqual(self.rows(),[])

    def test_commit_failure_after_marker_never_enables_another_admission(self):
        connect=control.connect
        class FailedCommit:
            def __init__(self,db):self.db=db
            def __getattr__(self,name):return getattr(self.db,name)
            def execute(self,sql,*args):
                if sql=='COMMIT':raise OSError('fixture commit failure')
                return self.db.execute(sql,*args)
        with patch.object(control,'connect',side_effect=lambda path:FailedCommit(connect(path))):
            with self.assertRaises(OSError):control.client_payment(self.payment)
        self.assertTrue(control._payment_ui_record()['dispatched'])
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.rows('payment_admissions'),[])
        self.assertEqual(control.payment_dispatch_state(self.payment),'READ_ONLY')
        with self.assertRaisesRegex(ValueError,'EXISTING_READ_ONLY'):control.client_payment(self.payment)
        self.assertEqual(self.rows(),[])

    def test_marker_is_durable_before_payment_queue_insert(self):
        atomic=control.atomic_json;seen=[]
        def write(path,value):
            result=atomic(path,value)
            if path.name=='payment-ui.json' and value.get('dispatched'):
                seen.append((control.read_json(path)['dispatched'],len(self.rows())))
            return result
        with patch.object(control,'atomic_json',side_effect=write):control.client_payment(self.payment)
        self.assertEqual(seen,[(True,0)])

    def test_busy_queue_cannot_turn_orphan_consumed_marker_into_known_unsent(self):
        control.mark_payment_ui_dispatched(self.payment)
        db=control.connect(self.root)
        try:db.execute("INSERT INTO commands VALUES('busy','PROBE','{}','RUNNING',1,'{}')")
        finally:db.close()
        with self.assertRaisesRegex(ValueError,'EXISTING_READ_ONLY'):control.client_payment(self.payment)
        self.assertEqual(control.payment_dispatch_state(self.payment),'READ_ONLY')
        self.assertTrue(control._payment_ui_record()['dispatched'])

    def test_different_control_root_is_rejected_before_any_admission(self):
        other=self.root.parent/'other';other.mkdir()
        with self.assertRaisesRegex(ValueError,'ADMISSION_ROOT'):
            control.command('CLIENT_PAYMENT',other,payment=self.payment,expected_generation=7)
        self.assertFalse((other/'control.sqlite').exists())
        self.assertFalse(control._payment_ui_record()['dispatched'])


if __name__=='__main__':unittest.main()
