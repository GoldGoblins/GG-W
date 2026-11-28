"""Real Qt event delivery and bounded UI calls with delayed offline work."""
from pathlib import Path
import json
import math
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication, QObject
from backend.crypto_ui_runtime import CryptoUiRuntime
from backend import crypto_host as host


def payload():
    return {"wallet": {"pubkey": "1" * 32}, "lab": {"label": "LAB ON", "healthy": True},
            "chart": {"closes": list(range(5000))}, "holdings": [{"symbol": "SOL"}]}


class UiRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def wait(self, condition, timeout=3):
        until = time.monotonic() + timeout
        while not condition() and time.monotonic() < until:
            self.app.processEvents()
            time.sleep(.002)
        self.app.processEvents()
        self.assertTrue(condition(), "Offline worker did not finish")

    def test_explicit_queue_admission_rejects_competing_or_closed_callbacks(self):
        entered,release=threading.Event(),threading.Event();calls=[]
        runtime=CryptoUiRuntime(snapshot=payload,ttl=60)
        self.addCleanup(runtime.close)
        def work():
            entered.set();release.wait(2);calls.append('first')
        try:
            accepted,_=runtime.try_submit('first',work)
            self.assertTrue(accepted);self.assertTrue(entered.wait(1))
            accepted,_=runtime.try_submit('second',lambda:calls.append('second'))
            self.assertFalse(accepted)
        finally:release.set()
        self.wait(lambda:not runtime._running)
        runtime.close()
        self.assertFalse(runtime.try_submit('closed',lambda:calls.append('closed'))[0])
        self.assertEqual(calls,['first'])

    def test_worker_start_failure_rejects_without_executing_callback(self):
        runtime=CryptoUiRuntime(snapshot=payload,ttl=60);self.addCleanup(runtime.close)
        calls=[]
        with patch('backend.crypto_ui_runtime.threading.Thread.start',side_effect=RuntimeError('fixture')):
            accepted,raw=runtime.try_submit('payment',lambda:calls.append('payment'))
        self.assertFalse(accepted)
        self.assertEqual(json.loads(raw)['ui_operation']['error'],'CRYPTO_WORKER_START')
        self.assertEqual(calls,[])

    def test_priority_stop_replaces_a_queued_start_before_it_can_execute(self):
        entered,release=threading.Event(),threading.Event()
        calls=[]
        def snapshot():
            entered.set()
            release.wait(2)
            return payload()
        runtime=CryptoUiRuntime(snapshot=snapshot,ttl=60)
        self.addCleanup(runtime.close)
        try:
            runtime.snapshot()
            self.assertTrue(entered.wait(1))
            runtime.submit('protocol.connect',lambda:calls.append('connect'))
            runtime.interrupt('protocol.node_stop',lambda:calls.append('stop'))
        finally:release.set()
        self.wait(lambda:not runtime._running)
        self.assertEqual(calls,['stop'])
        self.assertEqual(json.loads(runtime.snapshot())['ui_operation']['name'],'protocol.node_stop')

    def test_priority_stop_runs_after_active_start_and_keeps_busy_state(self):
        entered,release=threading.Event(),threading.Event()
        calls=[]
        def start():
            calls.append('connect')
            entered.set()
            release.wait(2)
        runtime=CryptoUiRuntime(snapshot=payload,ttl=60)
        self.addCleanup(runtime.close)
        try:
            runtime.submit('protocol.connect',start)
            self.assertTrue(entered.wait(1))
            raw=runtime.interrupt('protocol.node_stop',lambda:calls.append('stop'))
            self.assertEqual(json.loads(raw)['ui_operation']['state'],'running')
        finally:release.set()
        self.wait(lambda:not runtime._running)
        self.assertEqual(calls,['connect','stop'])
        with self.assertRaises(ValueError):runtime.interrupt('wallet.send',lambda:self.fail('No priority send'))

    def test_snapshot_and_serialization_never_own_ui_lock(self):
        entered, release = threading.Event(), threading.Event()
        runtime = CryptoUiRuntime(snapshot=payload, ttl=60)
        self.addCleanup(runtime.close)
        original = CryptoUiRuntime._encode
        def encode(value):
            entered.set()
            release.wait(2)
            return original(value)
        samples = []
        with patch.object(CryptoUiRuntime, "_encode", side_effect=encode):
            runtime.snapshot()
            self.assertTrue(entered.wait(1))
            try:
                for _ in range(1000):
                    started = time.perf_counter()
                    runtime.snapshot()
                    samples.append((time.perf_counter()-started)*1000)
                self.assertLess(max(samples), 16.7)
                # Submission also uses prepared JSON while the serializer waits.
                started = time.perf_counter()
                raw = runtime.submit("offline_action", lambda: {})
                self.assertLess((time.perf_counter()-started)*1000, 16.7)
                self.assertEqual(json.loads(raw)["ui_operation"]["state"], "running")
            finally:
                release.set()
            self.wait(lambda: not runtime._running)
        print(json.dumps({"cached_ui_reads": 1000, "p95_ms": round(sorted(samples)[949], 4),
                          "max_ms": round(max(samples), 4), "worker_serializer_delayed": True}))

    def test_one_action_and_matching_rail_snapshot(self):
        entered, release = threading.Event(), threading.Event()
        calls, updates = [], []
        def action():
            calls.append(threading.get_ident())
            entered.set()
            release.wait(2)
            return {}
        runtime = CryptoUiRuntime(snapshot=payload, ttl=60)
        self.addCleanup(runtime.close)
        runtime.updated.connect(updates.append)
        runtime.submit("test", action)
        self.assertTrue(entered.wait(1))
        for _ in range(20):
            runtime.submit("test", action)
        release.set()
        self.wait(lambda: not runtime._running and len(updates) >= 2)
        self.assertEqual(len(calls), 1)
        self.assertNotEqual(calls[0], threading.get_ident())
        full, rail = json.loads(runtime.snapshot()), json.loads(runtime.snapshot(rail=True))
        for key in ("wallet", "lab", "holdings", "ui_operation"):
            self.assertEqual(full[key], rail[key])
        self.assertNotIn("chart", rail)
        self.assertEqual(full["ui_operation"]["state"], "done")

    def test_errors_keep_last_good_snapshot_and_hide_exception_values(self):
        runtime = CryptoUiRuntime(snapshot=payload, ttl=60)
        self.addCleanup(runtime.close)
        runtime.snapshot()
        self.wait(lambda: not runtime._running)
        def broken():
            raise ValueError("private-value-must-not-be-echoed")
        runtime.submit("fixture", broken)
        self.wait(lambda: not runtime._running)
        raw = runtime.snapshot()
        self.assertNotIn("private-value", raw)
        self.assertEqual(json.loads(raw)["ui_operation"]["error"], "ValueError")
        self.assertTrue(json.loads(raw)["lab"]["healthy"])

    def test_shutdown_discards_unstarted_action_and_queued_publication(self):
        entered, release = threading.Event(), threading.Event()
        calls, updates = [], []
        def slow():
            entered.set(); release.wait(2)
            return payload()
        runtime = CryptoUiRuntime(snapshot=slow)
        runtime.updated.connect(updates.append)
        runtime.snapshot()
        self.assertTrue(entered.wait(1))
        runtime.submit("must_not_run", lambda: calls.append(True))
        runtime.close()
        release.set()
        self.wait(lambda: not runtime._running)
        self.assertEqual(calls, [])
        # The running notice was delivered synchronously before close; no
        # completed snapshot arrives after close.
        self.assertTrue(all(json.loads(raw)["ui_operation"].get("state") == "running" for raw in updates))

    def test_thread_start_failure_can_be_retried(self):
        runtime = CryptoUiRuntime(snapshot=payload, ttl=60)
        self.addCleanup(runtime.close)
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("fixture")):
            result = json.loads(runtime.submit("retry", lambda: {}))
        self.assertEqual(result["ui_operation"]["error"], "CRYPTO_WORKER_START")
        runtime.submit("retry", lambda: {})
        self.wait(lambda: not runtime._running)
        self.assertEqual(json.loads(runtime.snapshot())["ui_operation"]["state"], "done")

    def test_host_slots_queue_work_and_decode_windows_file_url(self):
        from backend.chat_surface_host import ChatSurfaceHost
        runtime = CryptoUiRuntime(snapshot=payload, ttl=60)
        self.addCleanup(runtime.close)
        class Facade:
            _crypto_runtime = ChatSurfaceHost._crypto_runtime
            _crypto_async = ChatSurfaceHost._crypto_async
            _crypto_ui = runtime
        facade = Facade()
        seen = []
        with patch.object(host, "import_keypair_file", side_effect=lambda path: seen.append(path) or {}):
            raw = ChatSurfaceHost.cryptoImportKeypair(facade, "file:///C:/synthetic%20fixture/keypair.json")
            self.assertEqual(json.loads(raw)["ui_operation"]["name"], "import_wallet")
            self.wait(lambda: not runtime._running)
        self.assertEqual(seen, ["C:/synthetic fixture/keypair.json"])

    def payment_host(self, dispatch):
        from backend.chat_surface_host import ChatSurfaceHost
        surface = ChatSurfaceHost.__new__(ChatSurfaceHost)
        QObject.__init__(surface)
        protocol = SimpleNamespace(owner=None, node=SimpleNamespace(_node=object()))
        surface._network_cli_service = SimpleNamespace(dispatch=dispatch, _protocol=lambda: protocol)
        runtime = surface._network_payment_ui_runtime()
        runtime._ttl = 60
        self.addCleanup(runtime.close)
        return surface, runtime, protocol

    def test_payment_slot_publishes_result_before_slow_status_refresh(self):
        status_started, release_status = threading.Event(), threading.Event()
        calls, updates = [], []
        def dispatch(command, args):
            calls.append(command)
            if command == 'protocol.status':
                sample = calls.count(command)
                if sample > 1:
                    status_started.set()
                    release_status.wait(2)
                return {'node_ready':True,'sample':sample}
            if command == 'protocol.wallet_prepare':
                return {'state':'REVIEW'}
            return {'state':'SENDING','transaction_id':'a'*64}

        surface, runtime, _ = self.payment_host(dispatch)
        surface.networkPaymentUpdated.connect(lambda value: updates.append(json.loads(value)))
        surface.networkPaymentStatus()
        self.wait(lambda: not runtime._running)
        first_fetch = runtime._last_completed
        try:
            acceptance = json.loads(surface.networkPaymentRequest('confirm', '{"review_id":"fixture"}'))
            self.assertTrue(acceptance['request_accepted'])
            self.wait(lambda: updates and updates[-1]['ui_operation'].get('state') == 'done')
            published = updates[-1]
            self.assertEqual(published['result']['state'], 'SENDING')
            self.assertEqual(published['result_revision'], 1)
            self.assertEqual(published['snapshot']['sample'], 1)
            self.assertEqual(runtime._last_completed, first_fetch)
            self.assertFalse(status_started.is_set())
            self.assertEqual(calls, ['protocol.status','protocol.payment_confirm'])

            runtime._last_completed = 0
            self.assertEqual(json.loads(surface.networkPaymentStatus())['result_revision'], 1)
            self.assertTrue(status_started.wait(1))
        finally:
            release_status.set()
        self.wait(lambda: not runtime._running)
        latest = json.loads(surface.networkPaymentStatus())
        self.assertEqual(latest['snapshot']['sample'], 2)
        self.assertEqual(latest['result_revision'], 1)

        surface.networkPaymentRequest('wallet_prepare', '{}')
        self.wait(lambda: not runtime._running)
        latest = json.loads(surface.networkPaymentStatus())
        self.assertEqual(latest['snapshot']['sample'], 3)
        self.assertEqual(latest['last_action'], 'wallet_prepare')

    def test_queued_payment_accepts_a_local_file_path_from_the_desktop_form(self):
        from pathlib import Path

        dispatched = []

        def dispatch(command, args):
            dispatched.append((command, args))
            return {'state': 'REVIEW'}

        surface, runtime, _ = self.payment_host(dispatch)
        path = str(Path('fixture wallet payments.json').resolve())
        request = {'profile': 'Payer', 'payments_path': path, 'queue_for_mining': True}
        self.assertTrue(json.loads(surface.networkPaymentRequest('prepare', json.dumps(request)))['request_accepted'])
        self.wait(lambda: not runtime._running)
        self.assertIn(('protocol.payment_prepare', request), dispatched)

        for invalid in ('https://example.com/payments.json', 'relative.json'):
            with self.subTest(path=invalid), self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_PUBLIC_FILE'):
                surface.networkPaymentRequest('prepare', json.dumps({**request, 'payments_path': invalid}))

    def test_payment_slot_drops_results_after_native_epoch_changes(self):
        started, release = threading.Event(), threading.Event()
        dispatched = []
        def dispatch(command, args):
            dispatched.append(command)
            if command == 'protocol.payment_prepare':
                return {'state':'REVIEW','review_id':'old-review'}
            started.set()
            release.wait(2)
            return {'state':'SENDING','transaction_id':'a'*64}

        surface, runtime, protocol = self.payment_host(dispatch)
        surface.networkPaymentRequest('prepare', '{}')
        self.wait(lambda: not runtime._running)
        self.assertEqual(json.loads(runtime._full)['result']['review_id'], 'old-review')
        try:
            self.assertTrue(json.loads(surface.networkPaymentRequest('confirm', '{}'))['request_accepted'])
            self.assertTrue(started.wait(1))
            protocol.node._node = object()
        finally:
            release.set()
        self.wait(lambda: not runtime._running)
        result = json.loads(runtime._full)
        self.assertIsNone(result['result'])
        self.assertEqual(result['ui_operation']['error'], 'GG_PAYMENT_SOURCE_CHANGED')
        self.assertEqual(dispatched, ['protocol.payment_prepare','protocol.payment_confirm'])

    def test_payment_slot_keeps_journal_status_when_transfer_stops(self):
        def dispatch(command,args):
            if command=='protocol.status':return {'node_ready':True}
            return {'state':'SIGNED_UNSENT','transaction_id':'a'*64,'signed_original_unsubmitted':True,
                'error':'GG_PROTOCOL_RELAY_TRANSFER_STOPPED'}

        surface,runtime,_=self.payment_host(dispatch)
        for action in ('confirm','status'):
            with self.subTest(action=action):
                self.assertTrue(json.loads(surface.networkPaymentRequest(action,'{}'))['request_accepted'])
                self.wait(lambda:not runtime._running)
                result=json.loads(runtime._full)
                self.assertEqual(result['ui_operation']['state'],'done')
                self.assertEqual(result['result']['state'],'SIGNED_UNSENT')
                self.assertEqual(result['result']['transaction_id'],'a'*64)
                self.assertEqual(result['result']['observation_error'],'GG_PROTOCOL_RELAY_TRANSFER_STOPPED')

    def test_payment_slot_routes_explicit_nonce_cancellation_actions(self):
        calls = []

        def dispatch(command, args):
            calls.append((command, args))
            return {'state': 'PUBLIC_RESULT'}

        surface, runtime, _ = self.payment_host(dispatch)
        requests = [
            ('nonce_cancel_review', {'profile': 'Payer', 'transaction_id': 'a' * 64, 'nonce': '4'}),
            ('nonce_cancel_cancel', {'review_id': 'public-discarded-review'}),
            ('nonce_cancel_confirm', {'review_id': 'public-reviewed-original'}),
        ]
        for revision, (action, args) in enumerate(requests, 1):
            self.assertTrue(json.loads(surface.networkPaymentRequest(action, json.dumps(args)))['request_accepted'])
            self.wait(lambda: not runtime._running)
            result = json.loads(runtime._full)
            self.assertEqual(result['last_action'], action)
            self.assertEqual(result['result_revision'], revision)
            self.assertEqual(result['result']['state'], 'PUBLIC_RESULT')
        self.assertEqual(calls, [('protocol.payment_' + action, args) for action, args in requests])

    def test_running_reset_never_reenters_nonreentrant_job_lock(self):
        for reset, lock_name, job_name, read in (
            (host.reset_strategy_factory, "_strategy_factory_lock", "_strategy_factory_job", host.strategy_factory_status),
            (host.reset_desk, "_desk_lock", "_desk_job", host.desk_status),
        ):
            done = threading.Event()
            with patch.object(host, lock_name, threading.Lock()), patch.dict(getattr(host, job_name), state="running"), \
                 patch.object(host, "status_payload", side_effect=lambda: read()):
                thread = threading.Thread(target=lambda: (reset(), done.set()), daemon=True)
                thread.start()
                self.assertTrue(done.wait(1), "Reset deadlocked on its own job lock")

    def test_failed_rpc_preserves_known_balance_and_old_generation_cannot_return(self):
        key = ("1"*32, "testnet")
        with patch.dict(host._rpc_bundle, {key: (1., 10, [{"symbol": "fixture"}])}, clear=True), \
             patch.dict(host._rpc_errors, {}, clear=True), patch.dict(host._rpc_retry_after, {}, clear=True), \
             patch.object(host, "fetch_balance", return_value=15), \
             patch.object(host, "fetch_tokens", side_effect=RuntimeError("offline")):
            host._refresh_bundle(*key, host._rpc_generation)
            self.assertEqual(host._rpc_bundle[key][1], 10)
            self.assertEqual(host._rpc_errors[key], "RPC_UNREACHABLE")
        with patch.dict(host._rpc_bundle, {}, clear=True), patch.object(host, "fetch_balance", return_value=15), \
             patch.object(host, "fetch_tokens", return_value=[]):
            host._refresh_bundle(*key, host._rpc_generation-1)
            self.assertNotIn(key, host._rpc_bundle)


if __name__ == "__main__":
    unittest.main(argv=[__file__])
