"""A read poll cannot interrupt an owned asynchronous payment transfer."""
from collections import OrderedDict
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from backend.gg_protocol_runtime import ProtocolRuntime
from backend.gg_protocol_light import LightProtocolNode


class PaymentBusyStatusTests(unittest.TestCase):
    def controller(self,state='SENDING'):
        controller=ProtocolRuntime();node=LightProtocolNode.__new__(LightProtocolNode)
        node.verification=Mock(side_effect=AssertionError('busy poll opened verifier'))
        controller.node=node
        controller.accounts['Public']=SimpleNamespace(_lock=Mock(acquire=Mock(return_value=False)))
        controller._payment_records=OrderedDict([('a'*64,{'profile':'Public','transaction_id':'a'*64,'state':state})])
        return controller

    def test_busy_transfer_keeps_pending_state_without_execution_assertion(self):
        controller=self.controller()
        value=controller.dispatch('protocol.payment_status',{'profile':'Public','transaction_id':'a'*64})
        self.assertEqual(value['state'],'SENDING');self.assertTrue(value['verification_pending'])
        self.assertIs(value['payments_executed_asserted'],False);self.assertNotIn('receipt',value)

    def test_busy_unknown_transaction_cannot_borrow_another_records_status(self):
        controller=self.controller()
        with self.assertRaisesRegex(ValueError,'ACCOUNT_BUSY'):
            controller.dispatch('protocol.payment_status',{'profile':'Public','transaction_id':'b'*64})

    def test_nonstatus_proof_command_keeps_nonblocking_busy_guard(self):
        controller=self.controller()
        with self.assertRaisesRegex(ValueError,'ACCOUNT_BUSY'):
            controller.dispatch('protocol.account_observe',{'profile':'Public'})

    def test_busy_status_retains_transaction_identifier_validation(self):
        controller=self.controller()
        for identifier in ([],None,'invalid'):
            with self.assertRaisesRegex(ValueError,'PAYMENT_TRANSACTION_ID'):
                controller.dispatch('protocol.payment_status',{'profile':'Public','transaction_id':identifier})
