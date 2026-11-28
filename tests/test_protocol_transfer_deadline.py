"""Bounded real transport calls over in-memory fake pipes, never native actors.

These tests exercise framing, cancellation and ownership only. They neither
authenticate a physical peer nor claim SDK/payment execution or timing capacity.
All fixtures stay in RAM; event waits have finite cleanup paths.
"""
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import ANY, Mock

from backend import gg_protocol_transport as transport
from backend import gg_protocol_light as light
from tests import test_protocol_transport_history as history_fixture
from tests.test_protocol_transport_history import FakeProcess, framed


ANCHOR = 'a' * 64


def response(number=1, **changes):
    return {'schema': transport.SCHEMA, 'event': 'RESPONSE',
            'genesis_hash': ANCHOR, 'id': number, 'payload': {'PUBLIC': 'read-only'}, **changes}


class TransferDeadlineTests(unittest.TestCase):
    def setUp(self):
        lifecycle = history_fixture.TransportBoundaryTests()
        self.addCleanup(lifecycle.doCleanups)
        lifecycle.setUp()

    def client(self, output=None):
        client = transport.ProofTransportClient.__new__(transport.ProofTransportClient)
        client.process = FakeProcess(framed(response()) if output is None else output)
        client._control = threading.RLock()
        client._write_lock = threading.RLock()
        client._counter = 0
        client._last_request = 0
        client._backoff = 0
        client.last_contact = None
        client._closed = False
        client.stamp = None
        client._protected_owners = ()
        client.anchor = {'genesis_hash': ANCHOR}
        return client

    def worker(self, function):
        errors, results = [], []
        done = threading.Event()

        def run():
            try:
                results.append(function())
            except BaseException as error:
                errors.append(error)
            finally:
                done.set()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread, done, errors, results

    def blocked(self, client):
        process = client.process
        entered, release = threading.Event(), threading.Event()
        killed = []

        def read(size):
            entered.set()
            release.wait(1.2)
            return b''

        def kill():
            killed.append(process)
            FakeProcess.kill(process)
            release.set()

        process.stdout = SimpleNamespace(read=read)
        process.kill = kill
        return process, entered, release, killed

    def test_expiry_precancel_and_contended_locks_never_hand_off(self):
        cancel = threading.Event()
        cancel.set()
        for bounds in ({'deadline': time.monotonic() - 1},
                       {'deadline': time.monotonic() + .5, 'cancel': cancel}):
            client = self.client()
            with self.subTest(bounds=tuple(bounds)), self.assertRaises(ValueError):
                client.call({'method': 'state'}, **bounds)
            self.assertEqual(client.process.stdin.getvalue(), b'')
            self.assertEqual(client._counter, 0)
            self.assertFalse(client._closed)
            self.assertIsNone(client.process.poll())
        for name in ('_control', '_write_lock'):
            client = self.client()
            lock = getattr(client, name)
            lock.acquire()
            thread = None
            try:
                thread, done, errors, results = self.worker(
                    lambda: client.call({'method': 'state'}, deadline=time.monotonic() + .12))
                self.assertTrue(done.wait(.6), 'deadline must also bound lock acquisition')
                self.assertTrue(errors)
                self.assertEqual(results, [])
                self.assertEqual(client.process.stdin.getvalue(), b'')
                self.assertEqual(client._counter, 0)
                self.assertFalse(client._closed)
            finally:
                lock.release()
                if thread is not None:
                    thread.join(.5)
            self.assertFalse(thread.is_alive())

    def test_backoff_cancel_and_policy_rejection_do_not_consume_request(self):
        client = self.client()
        client._backoff = 1
        client._last_request = time.monotonic()
        cancel, checked = threading.Event(), threading.Event()
        thread, done, errors, _ = self.worker(lambda: client.call(
            {'method': 'state'}, deadline=time.monotonic() + .8, cancel=cancel, check=checked.set))
        try:
            self.assertTrue(checked.wait(.4))
            cancel.set()
            self.assertTrue(done.wait(.5))
            self.assertTrue(errors)
            self.assertEqual(client.process.stdin.getvalue(), b'')
            self.assertFalse(client._closed)
        finally:
            cancel.set()
            thread.join(.5)
        client = self.client()

        def rejected():
            raise ValueError('GG_PUBLIC_POLICY_CANCELLED')

        with self.assertRaisesRegex(ValueError, 'GG_PUBLIC_POLICY_CANCELLED'):
            client.call({'method': 'state'}, deadline=time.monotonic() + .5, check=rejected)
        self.assertEqual((client._counter, client.process.stdin.getvalue()), (0, b''))
        self.assertFalse(client._closed)
        self.assertEqual(client.call({'method': 'state'}, deadline=time.monotonic() + .5), {'PUBLIC': 'read-only'})

    def test_blocked_response_deadline_or_cancel_retires_pipe_without_retry(self):
        for mode in ('deadline', 'cancel'):
            client = self.client()
            process, entered, release, killed = self.blocked(client)
            cancel = threading.Event()
            thread, done, errors, results = self.worker(lambda: client.call(
                {'method': 'state'}, deadline=time.monotonic() + (.15 if mode == 'deadline' else .8), cancel=cancel))
            try:
                self.assertTrue(entered.wait(.4))
                if mode == 'cancel':
                    cancel.set()
                self.assertTrue(done.wait(.6))
                self.assertTrue(errors)
                self.assertEqual(results, [])
                self.assertEqual(killed, [process])
                self.assertTrue(client._closed)
                before = process.stdin.getvalue()
                with self.assertRaises(ValueError):
                    client.call({'method': 'state'}, deadline=time.monotonic() + .3)
                self.assertEqual(process.stdin.getvalue(), before)
                self.assertEqual(client._counter, 1)
            finally:
                cancel.set()
                release.set()
                thread.join(.5)
            self.assertFalse(thread.is_alive())

    def test_expired_handoff_never_redirects_kill_to_replacement_process(self):
        client = self.client()
        original, entered, release, killed = self.blocked(client)
        replacement = FakeProcess(framed(response(2)))
        replacement.kill = Mock(side_effect=lambda: FakeProcess.kill(replacement))
        thread, done, errors, _ = self.worker(lambda: client.call(
            {'method': 'state'}, deadline=time.monotonic() + .15))
        try:
            self.assertTrue(entered.wait(.4))
            client.process = replacement
            self.assertTrue(done.wait(.6))
            self.assertTrue(errors)
            self.assertEqual(killed, [original])
            replacement.kill.assert_not_called()
            self.assertIsNone(replacement.poll())
            self.assertEqual(replacement.stdin.getvalue(), b'')
        finally:
            release.set()
            thread.join(.5)

    def test_delayed_kill_keeps_control_until_captured_kill_finishes(self):
        client = self.client()
        process, reading, release_read, killed = self.blocked(client)
        kill_entered, release_kill, kill_done, later_entered = (threading.Event() for _ in range(4))
        old_kill = process.kill

        def kill():
            kill_entered.set()
            release_kill.wait(1.2)
            old_kill()
            kill_done.set()

        process.kill = kill
        first, done, errors, _ = self.worker(lambda: client.call(
            {'method': 'state'}, deadline=time.monotonic() + .12))
        later = None
        observations = []

        def next_user():
            with client._control:
                observations.append((kill_done.is_set(), client._closed))
                later_entered.set()

        try:
            self.assertTrue(reading.wait(.4))
            self.assertTrue(kill_entered.wait(.5))
            release_read.set()
            later = threading.Thread(target=next_user, daemon=True)
            later.start()
            self.assertFalse(later_entered.wait(.05))
            self.assertFalse(done.is_set())
            release_kill.set()
            self.assertTrue(done.wait(.5))
            self.assertTrue(later_entered.wait(.4))
            self.assertTrue(errors)
            self.assertEqual(observations, [(True, True)])
            self.assertEqual(killed, [process])
        finally:
            release_read.set()
            release_kill.set()
            first.join(.5)
            if later is not None:
                later.join(.5)
        self.assertFalse(first.is_alive())

    def test_malformed_or_truncated_response_and_partial_write_never_retry(self):
        replies = (b'\0\0\0', struct.pack('>I', 8) + b'{}',
                   struct.pack('>I', transport.MAX_FRAME + 1),
                   framed(response(id=2)), framed(response(genesis_hash='b' * 64)),
                   framed(response(event='TRAFFIC')), framed({'schema': transport.SCHEMA, 'event': 'RESPONSE', 'genesis_hash': ANCHOR, 'id': 1}))
        for raw in replies:
            client = self.client(raw)
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                client.call({'method': 'state'}, deadline=time.monotonic() + .4)
            self.assertTrue(client._closed)
            self.assertIsNotNone(client.process.poll())
            before = client.process.stdin.getvalue()
            with self.assertRaises(ValueError):
                client.call({'method': 'state'}, deadline=time.monotonic() + .2)
            self.assertEqual(client.process.stdin.getvalue(), before)
        client = self.client()
        writes = []
        client.process.stdin = SimpleNamespace(write=lambda raw: (writes.append(raw), len(raw) - 1)[1], flush=lambda: None)
        with self.assertRaises(ValueError):
            client.call({'method': 'state'}, deadline=time.monotonic() + .4)
        self.assertTrue(client._closed)
        self.assertEqual(len(writes), 1)

    def test_authenticated_peer_error_allows_fallback_and_light_forwards_bounds(self):
        peer_error = response()
        peer_error.pop('payload')
        peer_error['error'] = 'GG_PROTOCOL_RELAY_METHOD'
        client = self.client(framed(peer_error) + framed(response(2)))
        with self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_RELAY_METHOD$'):
            client.call({'method': 'account_codec'}, deadline=time.monotonic() + .5)
        self.assertFalse(client._closed)
        self.assertIsNone(client.process.poll())
        self.assertEqual(client.call({'method': 'state'}, deadline=time.monotonic() + .5), {'PUBLIC': 'read-only'})
        self.assertEqual(client._counter, 2)
        node = light.LightProtocolNode.__new__(light.LightProtocolNode)
        node._check_start = lambda: None
        node._proof_relay = None
        node._proof_thread = None
        node._transport = SimpleNamespace(call=Mock(return_value={'PUBLIC': True}))
        until, cancel, check = time.monotonic() + .5, threading.Event(), Mock()
        request = {'method': 'state'}
        self.assertEqual(node._call(request, deadline=until, cancel=cancel, check=check), {'PUBLIC': True})
        node._transport.call.assert_called_once_with(request, deadline=until, cancel=cancel, check=check)
        node._proof_relay=SimpleNamespace(request=Mock(return_value={'PUBLIC':'proof-only'}))
        node._proof_thread=threading.get_ident()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_LIGHT_PROOF_READ_REQUIRED'):
            node._call(request,deadline=until,cancel=cancel,check=check)
        node._proof_relay.request.assert_not_called()
        self.assertEqual(node._call(request),{'PUBLIC':'proof-only'})

    def test_operation_framing_and_expired_deadline_do_not_enter_before_write(self):
        request={'method':'operation','batch':'PUBLIC'}
        client=self.client();claim=Mock()
        with self.assertRaisesRegex(ValueError,'LIGHT_OPERATION_GUARD_REQUIRED'):
            client.call(request)
        for body,until,code in (({'method':'operation','batch':'A'*65536},time.monotonic()+1,'REQUEST_LIMIT'),
                                (request,time.monotonic()-1,'RELAY_DEADLINE')):
            with self.subTest(code=code),self.assertRaisesRegex(ValueError,code):
                client._call_operation(body,deadline=until,cancel=None,check=None,before_write=claim)
        claim.assert_not_called();self.assertEqual(client._counter,0)
        self.assertEqual(client.process.stdin.getvalue(),b'');self.assertFalse(client._closed)

    def test_operation_claim_disk_error_preserves_original_exception_and_pipe(self):
        client=self.client();failure=OSError('PUBLIC local journal unavailable')
        with self.assertRaises(OSError) as caught:
            client._call_operation({'method':'operation','batch':'PUBLIC'},deadline=time.monotonic()+1,
                                   cancel=None,check=None,before_write=Mock(side_effect=failure))
        self.assertIs(caught.exception,failure)
        self.assertEqual(client._counter,0);self.assertEqual(client.process.stdin.getvalue(),b'')
        self.assertFalse(client._closed)
        self.assertEqual(client.call({'method':'state'},deadline=time.monotonic()+1),{'PUBLIC':'read-only'})

    def test_cancel_at_last_policy_check_after_watcher_start_never_hands_off(self):
        from unittest.mock import patch

        client = self.client()
        process = client.process
        process.kill = Mock(side_effect=lambda: FakeProcess.kill(process))
        watcher_started, checking, release_check = (threading.Event() for _ in range(3))
        cancel = threading.Event()
        original_start = threading.Thread.start

        def start(thread):
            result = original_start(thread)
            if thread.name == 'GG-relay-request-deadline':
                watcher_started.set()
            return result

        def policy():
            if watcher_started.is_set() and not checking.is_set():
                checking.set()
                release_check.wait(1.2)

        thread = None
        with patch.object(transport.threading.Thread, 'start', start):
            try:
                thread, done, errors, results = self.worker(lambda: client.call(
                    {'method': 'state'}, deadline=time.monotonic() + .8, cancel=cancel, check=policy))
                self.assertTrue(checking.wait(.4))
                cancel.set()
                self.assertFalse(done.wait(.05))
                self.assertEqual(process.stdin.getvalue(), b'')
                process.kill.assert_not_called()
                release_check.set()
                self.assertTrue(done.wait(.5))
                self.assertTrue(errors)
                self.assertEqual(results, [])
                self.assertEqual((client._counter, process.stdin.getvalue()), (0, b''))
                process.kill.assert_not_called()
                self.assertFalse(client._closed)
            finally:
                cancel.set()
                release_check.set()
                if thread is not None:
                    thread.join(.5)
        self.assertEqual(client.call({'method': 'state'}, deadline=time.monotonic() + .5), {'PUBLIC': 'read-only'})
        process.kill.assert_not_called()

    def test_blocked_policy_after_handoff_cannot_prevent_deadline_retirement(self):
        client = self.client()
        process = client.process
        checking, release_check, killed = (threading.Event() for _ in range(3))

        def policy():
            if process.stdin.getvalue() and not checking.is_set():
                checking.set()
                release_check.wait(1.2)

        def kill():
            FakeProcess.kill(process)
            killed.set()

        process.kill = kill
        thread, done, errors, results = self.worker(lambda: client.call(
            {'method': 'state'}, deadline=time.monotonic() + .15, check=policy))
        try:
            self.assertTrue(checking.wait(.4))
            self.assertTrue(killed.wait(.6), 'policy callback must not hold the expiry fence')
            self.assertFalse(done.is_set())
            release_check.set()
            self.assertTrue(done.wait(.5))
            self.assertTrue(errors)
            self.assertEqual(results, [])
            self.assertTrue(client._closed)
            self.assertEqual(client._counter, 1)
        finally:
            release_check.set()
            thread.join(.5)


class RuntimeTransferDeadlineTests(unittest.TestCase):
    def test_one_budget_includes_account_wait_and_rejects_finish_after_expiry(self):
        from contextlib import nullcontext
        from unittest.mock import patch
        from backend import gg_protocol_runtime as runtime_module

        clock = [100.0]
        raw = b'PUBLIC synthetic retained original; not a signed payment'
        digest, job = 'd' * 64, {'PUBLIC': 'admission-fixture'}
        calls, scopes = [], []

        class BusyOnceLock:
            def __init__(self):
                self.first = True
                self.lock = threading.Lock()

            def acquire(self, blocking=False):
                if self.first:
                    self.first = False
                    clock[0] = 145.0  # Account wait consumes the original budget.
                    return False
                return self.lock.acquire(blocking=blocking)

            def release(self):
                self.lock.release()

        account = SimpleNamespace(name='PUBLIC-account', _lock=BusyOnceLock(),
            public_address=Mock(return_value='b' * 64), remember_account=Mock(),
            original=Mock(return_value=raw), claim_payment_submission=Mock(),
            check_payment_submission=Mock(),
            pending=Mock(side_effect=AssertionError('Exact retained batch only')))
        worker = SimpleNamespace(pubkey=lambda: bytes.fromhex('c' * 64))
        node = SimpleNamespace(role='LIGHT', anchor={'genesis_hash': ANCHOR},
            endpoint={'server_key': 'c' * 64}, binary='PUBLIC-unused-verifier', _stamp=None,
            profile=SimpleNamespace(native_node_signer=lambda: worker),
            _check_start=Mock(), selected_proof=Mock(return_value={'PUBLIC': 'account-proof'}))

        def verification(**bounds):
            scopes.append((bounds['deadline'], clock[0]))
            return nullcontext()

        def exchange(value, **bounds):
            calls.append((value, bounds))
            bounds['check']()
            clock[0] += 10
            method = value['method']
            if method == 'account_codec':
                raise ValueError('GG_PROTOCOL_RELAY_METHOD')
            if method == 'account_challenge':
                return {'schema': 'gg.protocol.relay-admission-challenge.v1',
                        'job': job, 'certificate': {'PUBLIC': 'certificate'},
                        'monetary_reward_asserted': False}
            if method == 'account_open':
                account.claim_payment_submission.assert_not_called()
                return {'state': 'UPLOAD_OPEN', 'offset': 0}
            if method == 'account_chunk':
                account.claim_payment_submission.assert_called_once_with(raw,check=ANY)
                self.assertEqual(account.remember_account.call_count, 2)
                return {'offset': len(raw)}
            if method == 'account_finish':
                clock[0] = 401.0
                return {'state': 'DURABLE_RECEIVER_ORIGINALS', 'document_hash': digest}
            raise AssertionError('Unexpected transport method')

        node.verification, node._call = verification, exchange
        runtime = runtime_module.ProtocolRuntime.__new__(runtime_module.ProtocolRuntime)
        runtime._cancel = threading.Event()
        runtime._node = lambda: node
        runtime.node = node
        runtime._codec_cell = Mock(return_value=object())
        runtime._codec_validate = Mock()
        runtime._mark_legacy_verification = Mock()
        runtime._relay_views, runtime._revision = {}, 0
        with patch.object(runtime_module, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                patch.object(runtime_module.inbox, 'document_header', return_value={'document_hash': digest}), \
                patch.object(runtime_module.inbox, 'admission_job', return_value=job), \
                patch.object(runtime_module.economy, 'mine_work', return_value=({'PUBLIC': 'solution'}, None, None)):
            runtime._transfer_account(account, '6')
        view = runtime._relay_views[account.name]
        self.assertEqual(view['state'], 'TRANSFER_STOPPED_OR_UNRESOLVED')
        self.assertEqual(view['last_error'], 'GG_PROTOCOL_RELAY_TRANSFER_STOPPED')
        self.assertFalse(view['payments_executed_asserted'])
        self.assertEqual(view['uploaded_bytes'], len(raw))
        self.assertEqual([value['method'] for value, _ in calls],
                         ['account_codec', 'account_challenge', 'account_open', 'account_chunk', 'account_finish'])
        self.assertTrue(all(bounds['deadline'] == 400.0 and bounds['cancel'] is runtime._cancel
                            and bounds['check'] is calls[0][1]['check'] for _, bounds in calls))
        self.assertEqual(scopes[0], (205.0, 145.0))
        self.assertTrue(all(0 < until - began <= 60 for until, began in scopes))
        self.assertFalse(calls[-1][0]['retry'])
        account.original.assert_called_once_with('6')
        account.check_payment_submission.assert_called_once_with(raw)
        account.claim_payment_submission.assert_called_once_with(raw,check=ANY)
        account.pending.assert_not_called()
        self.assertTrue(account._lock.acquire(blocking=False))
        account._lock.release()


class ManualPaymentDeadlineTests(unittest.TestCase):
    """Unsigned readiness waits and one-shot signing use in-memory actors only."""

    def worker_fixture(self):
        from backend.gg_local_testnet_worker import LocalTestnetEngine

        clock, waits = [100.0], []

        class Cancel:
            cancelled = False

            def wait(self, seconds):
                waits.append(seconds)
                clock[0] += seconds

        cancel = Cancel()
        owner_keys = ['a'*64, 'b'*64, 'c'*64]
        runtime = SimpleNamespace(node=SimpleNamespace(_node=object(), node_key='f'*64,
            anchor={'genesis_hash': ANCHOR, 'PUBLIC': {'identity': 'same'}}),
            owner=SimpleNamespace(descriptor=Mock(return_value={'public_keys': owner_keys})),
            accounts={'PUBLIC-account': object()})
        engine = LocalTestnetEngine.__new__(LocalTestnetEngine)
        engine._cancel = cancel
        engine._client_runtime = Mock(return_value=runtime)

        def check():
            if cancel.cancelled:
                raise ValueError('GG_LOCAL_TESTNET_CANCELLED')

        engine._check = check
        engine.client_transfer = Mock(return_value={'PUBLIC': 'one transfer result'})
        engine._remember_payment_resolution = Mock()
        payment = dict(index=0, profile='PUBLIC-account', nonce='7', timeout_seconds=45)
        normalized = dict(index=0, recipient='0x'+'e'*64, amount_atomic='1',
            request_name='pay-'+'a'*24, timeout_seconds=45, producer_slot=1)
        return engine, runtime, payment, normalized, clock, waits, cancel

    def test_preflight_and_transfer_share_one_deadline_and_one_call(self):
        from unittest.mock import patch
        from backend import gg_local_testnet as control, gg_local_testnet_worker as worker_module
        from backend import gg_testnet_client_session as session_module
        from backend import gg_financial_protocol as protocol
        from backend.gg_account_address import parse_address
        from tests.test_protocol_integrated_profiles import public_protocol_pin
        from tests.test_financial_general_clients import public_key

        engine, runtime, payment, normalized, clock, waits, _ = self.worker_fixture()
        pin=public_protocol_pin();runtime.node.anchor=pin
        normalized['recipient']='0x'+public_key(1).pubkey().hex()
        payment.update(genesis_hash=pin['genesis_hash'],sender='0x'+public_key(0).pubkey().hex(),
            recipient=normalized['recipient'],amount_atomic=normalized['amount_atomic'])
        fee=protocol.quote_payment(pin['genesis'],pin['genesis_hash'],parse_address(payment['sender']),
            parse_address(payment['recipient']),payment['amount_atomic'],int(payment['nonce']))['max_fee_atomic']
        validations, opportunities = [], []

        def validate(current, captured, *, identity_only=False):
            validations.append((identity_only, captured['nonce'], captured is payment))
            if not identity_only and sum(not row[0] for row in validations) < 3:
                payment['nonce'] = '99'  # Later caller mutation cannot alter the frozen review.
                raise control.PaymentNotReadyError({'PUBLIC': 'unchanged identity'})
            return dict(normalized)

        def transfer(**values):
            opportunities.append('transfer')
            self.assertEqual(values['operation_deadline'], 145.0)
            self.assertEqual(values['expected_nonce'], '7')
            self.assertEqual(values['max_fee_atomic'],fee)
            values['pre_sign_check']()
            opportunities.append('sign permitted')
            session = session_module.ClientSession.__new__(session_module.ClientSession)
            session.check = Mock()
            bounded = session._bounded(values['timeout_seconds'],
                operation_deadline=values['operation_deadline'])
            clock[0] = 144.999
            bounded()
            clock[0] = 145.0
            with self.assertRaisesRegex(ValueError, '^GG_TESTNET_CLIENT_TIMEOUT$'):
                bounded()
            return {'PUBLIC': 'one transfer result'}

        engine.client_transfer.side_effect = transfer
        virtual_time = SimpleNamespace(monotonic=lambda: clock[0])
        with patch.object(worker_module, 'time', virtual_time), \
                patch.object(session_module, 'time', virtual_time), \
                patch.object(control, 'validate_worker_payment', side_effect=validate):
            result = engine.client_payment(payment)
        self.assertEqual(result, {'PUBLIC': 'one transfer result'})
        self.assertEqual(waits, [.1, .1])
        self.assertTrue(all(nonce == '7' and not original for _, nonce, original in validations))
        self.assertEqual(sum(not identity for identity, _, _ in validations), 3)
        self.assertEqual(opportunities, ['transfer', 'sign permitted'])
        engine.client_transfer.assert_called_once()
        engine._remember_payment_resolution.assert_called_once()

    def test_unsigned_preflight_expires_without_transfer_or_restarted_budget(self):
        from unittest.mock import patch
        from backend import gg_local_testnet as control, gg_local_testnet_worker as worker_module

        engine, _, payment, normalized, clock, waits, _ = self.worker_fixture()

        def validate(current, captured, *, identity_only=False):
            if not identity_only:
                raise control.PaymentNotReadyError({'PUBLIC': 'unchanged identity'})
            return dict(normalized)

        with patch.object(worker_module, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                patch.object(control, 'validate_worker_payment', side_effect=validate), \
                patch.object(control, 'payment_fee_quote') as quote:
            with self.assertRaisesRegex(ValueError, '^GG_LOCAL_TESTNET_PAYMENT_READINESS_TIMEOUT$'):
                engine.client_payment(payment)
        self.assertGreaterEqual(clock[0], 108.0)
        self.assertLessEqual(clock[0], 108.000001)
        self.assertTrue(waits and all(0 < seconds <= .1 for seconds in waits))
        self.assertLessEqual(sum(waits), 8.000001)
        quote.assert_not_called()
        engine.client_transfer.assert_not_called()
        engine._remember_payment_resolution.assert_not_called()

    def test_worker_transfer_forwards_the_original_deadline_and_signature_fence_once(self):
        from backend.gg_local_testnet_worker import LocalTestnetEngine

        engine, runtime, _, normalized, _, _, _ = self.worker_fixture()
        engine._probe_gate = threading.Lock()
        engine._manifest = {'nodes': [{'account': 'PUBLIC-account'}]}
        session = SimpleNamespace(transfer=Mock(return_value={'PUBLIC': 'one result'}))
        engine._clients = Mock(return_value=session)
        engine._wait_client_work = Mock()
        source_check = Mock()
        result = LocalTestnetEngine.client_transfer(engine, **normalized,
            expected_nonce='7', max_fee_atomic='516', operation_deadline=145.0, pre_sign_check=source_check)
        self.assertEqual(result, {'PUBLIC': 'one result'})
        session.transfer.assert_called_once_with(runtime, 0, 'PUBLIC-account', normalized['recipient'], 1,
            normalized['request_name'], engine._wait_client_work, timeout_seconds=45, producer_slot=1,
            expected_nonce='7', max_fee_atomic='516', operation_deadline=145.0, pre_sign_check=source_check)
        self.assertFalse(engine._client_running)
        self.assertFalse(engine._probe_gate.locked())

    def test_hard_drift_cancellation_and_slow_validation_never_retry_transfer(self):
        from unittest.mock import patch
        from backend import gg_local_testnet as control, gg_local_testnet_worker as worker_module

        for mode in ('hard', 'source', 'owner_keys', 'node_key', 'anchor_replace', 'anchor_content', 'cancel', 'expired'):
            with self.subTest(mode=mode):
                engine, runtime, payment, normalized, clock, waits, cancel = self.worker_fixture()
                full_calls = []

                def validate(current, captured, *, identity_only=False):
                    if identity_only:
                        return dict(normalized)
                    full_calls.append(captured)
                    if mode == 'hard':
                        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
                    if mode == 'source':
                        runtime.node._node = object()
                    if mode == 'owner_keys':
                        runtime.owner.descriptor()['public_keys'][2] = '9'*64
                    if mode == 'node_key':
                        runtime.node.node_key = '9'*64
                    if mode == 'anchor_replace':
                        runtime.node.anchor = dict(runtime.node.anchor)
                    if mode == 'anchor_content':
                        runtime.node.anchor['PUBLIC']['identity'] = 'changed'
                    if mode == 'expired':
                        clock[0] = 145.0
                        return dict(normalized)
                    raise control.PaymentNotReadyError({'PUBLIC': 'unchanged identity'})

                if mode == 'cancel':
                    previous_wait = cancel.wait

                    def cancel_wait(seconds):
                        previous_wait(seconds)
                        cancel.cancelled = True

                    cancel.wait = cancel_wait
                with patch.object(worker_module, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                        patch.object(control, 'validate_worker_payment', side_effect=validate), \
                        patch.object(control, 'payment_fee_quote') as quote:
                    with self.assertRaises(ValueError):
                        engine.client_payment(payment)
                self.assertEqual(len(full_calls), 1)
                self.assertEqual(len(waits), 1 if mode == 'cancel' else 0)
                quote.assert_not_called()
                engine.client_transfer.assert_not_called()
                engine._remember_payment_resolution.assert_not_called()

    def session_fixture(self, *, existing=False):
        from contextlib import nullcontext
        from backend.gg_testnet_client_session import ClientSession

        class MemoryPath:
            def __init__(self, name=''):
                self.name = name

            def __truediv__(self, name):
                return MemoryPath(name)

            def exists(self):
                return existing and self.name.startswith('request-')

            def __str__(self):
                return 'PUBLIC-memory/' + self.name

        events, clock = [], [100.0]
        node = SimpleNamespace(anchor={'genesis_hash': ANCHOR}, node_key='f'*64)
        account = SimpleNamespace(_lock=threading.RLock(), anchor=lambda: node.anchor,
            public_address=lambda: 'd'*64, snapshot=lambda: {'next_signing_nonce': '7'},
            next_batch_reference=lambda: {'number': '12'})
        registered = {'invite': {'body': {'producer_key': 'c'*64, 'owner_peer_key': 'a'*64,
            'node_key': node.node_key, 'reward_account': 'd'*64}}}
        runtime = SimpleNamespace(node=node, accounts={'PUBLIC-account': account},
            owner=SimpleNamespace(descriptor=lambda: {'public_keys': ['a'*64, 'b'*64, 'c'*64]}),
            producer=SimpleNamespace(reconcile=Mock(return_value=(None, registered)),
                pending_broadcasts=Mock(return_value=[])))

        def dispatch(command, args):
            if command == 'protocol.account_review':
                events.append('review')
                return dict(sender='d'*64, payments=1, total_atomic='1', first_nonce='7', max_total_fee_atomic='516')
            if command == 'protocol.account_sign':
                events.append('sign')
                raise ValueError('GG_PUBLIC_STOP_AT_SIGN_CALL')
            if command == 'protocol.producer_open':
                return {}
            raise AssertionError('Unexpected dispatch')

        runtime.dispatch = Mock(side_effect=dispatch)
        session = ClientSession.__new__(ClientSession)
        session.check = Mock()
        session.directory = MemoryPath()
        session._requests = {}
        session._locked = lambda check: nullcontext()
        session._controlled = lambda current, check: nullcontext()
        session._runtime = Mock(return_value=node)
        session._save = Mock()
        session._write = Mock()
        session._account_pair = Mock(return_value=(dict(exists=True, nonce=7, balance_atomic='1000'),
            dict(exists=True, nonce=3, balance_atomic='1000')))
        return session, runtime, events, clock

    def test_source_callback_is_immediately_before_one_new_signature_and_can_abort_it(self):
        from unittest.mock import patch
        from backend import gg_testnet_client_session as module

        for mode in ('allowed', 'drift', 'expiry'):
            with self.subTest(mode=mode):
                session, runtime, events, clock = self.session_fixture()

                def source_check():
                    events.append('source')
                    if mode == 'drift':
                        raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
                    if mode == 'expiry':
                        clock[0] = 145.0

                with patch.object(module, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                        patch.object(module.financial, 'account_address', side_effect=lambda value: value):
                    with self.assertRaises(ValueError):
                        session.transfer(runtime, 0, 'PUBLIC-account', '0x'+'e'*64, 1, 'PUBLIC-request',
                            Mock(), expected_nonce='7', max_fee_atomic='516', producer_slot=1,
                            operation_deadline=145.0, pre_sign_check=source_check)
                self.assertEqual(events, ['review', 'source'] + (['sign'] if mode == 'allowed' else []))
                self.assertEqual(sum(call.args[0] == 'protocol.account_sign' for call in runtime.dispatch.call_args_list),
                    1 if mode == 'allowed' else 0)

    def test_outer_deadline_caps_but_never_extends_the_session_timeout(self):
        from unittest.mock import patch
        from backend import gg_testnet_client_session as module

        session, _, _, clock = self.session_fixture()
        with patch.object(module, 'time', SimpleNamespace(monotonic=lambda: clock[0])):
            check = session._bounded(5, operation_deadline=145.0)
            clock[0] = 105.0
            with self.assertRaisesRegex(ValueError, '^GG_TESTNET_CLIENT_TIMEOUT$'):
                check()
            expired = session._bounded(45, operation_deadline=104.0)
            with self.assertRaisesRegex(ValueError, '^GG_TESTNET_CLIENT_TIMEOUT$'):
                expired()
            for invalid in (True, float('nan'), float('inf'), '145'):
                with self.subTest(invalid=type(invalid).__name__), self.assertRaisesRegex(ValueError,
                        '^GG_TESTNET_CLIENT_TIMEOUT_LIMIT$'):
                    session._bounded(45, operation_deadline=invalid)

    def test_existing_request_stays_proof_only_without_source_callback_or_sign(self):
        from unittest.mock import patch
        from backend import gg_testnet_client_session as module

        session, runtime, events, clock = self.session_fixture(existing=True)
        record = dict(payload=dict(node_index=0, profile='PUBLIC-account', genesis_hash=None,
            sender='0x'+'d'*64, recipient='0x'+'e'*64, amount_atomic='1', producer_slot=1),
            block='b'*64, transaction_id='c'*64)
        runtime.node.anchor['genesis_hash'] = record['payload']['genesis_hash'] = ANCHOR
        session._read = Mock(return_value=record)
        session._validate_record = Mock(return_value=record)
        session._original = Mock()
        session._completion = Mock(return_value={'state': 'APPLIED'})
        session._observe_safely = Mock()
        session._summary = Mock(return_value={'state': 'APPLIED'})
        source_check = Mock(side_effect=AssertionError('Existing request cannot sign again'))
        with patch.object(module, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                patch.object(module.financial, 'account_address', side_effect=lambda value: value):
            result = session.transfer(runtime, 0, 'PUBLIC-account', '0x'+'e'*64, 1, 'PUBLIC-request', Mock(),
                producer_slot=1, operation_deadline=145.0, pre_sign_check=source_check)
        self.assertEqual(result, {'state': 'APPLIED'})
        self.assertEqual(events, [])
        runtime.dispatch.assert_not_called()
        source_check.assert_not_called()


if __name__ == '__main__':
    unittest.main()
