"""In-memory opened-adapter fixtures; no socket/device/node/signing actor opens."""
from copy import deepcopy
import threading
import time
import unittest

from backend.gg_carrier_link import CarrierTransfer, OpenedAdapter, adapt_mtu, encoded_size, select_adapter
from tests.test_protocol_integrated_profiles import public_protocol_pin, originals


class MemoryLink:
    def __init__(self, encoding="binary", *, name="fixture", priority=100):
        self.writes, self.chunks = [], []
        self.valid, self.check_hook, self.write_hook = True, None, None
        self.adapter = OpenedAdapter(name, encoding, 96, 256, self.check, self.write,
                                     self.read, lambda: None, priority=priority)

    def check(self):
        if self.check_hook:
            self.check_hook()
        if not self.valid:
            raise ValueError("FIXTURE_REVOKED")

    def write(self, value, timeout, cancellation):
        if self.write_hook:
            return self.write_hook(value, timeout, cancellation)
        self.writes.append(value)
        return len(value)

    def read(self, maximum, timeout, cancellation):
        if not self.chunks:
            return b""
        value = self.chunks.pop(0)
        self.chunks[:0] = [value[maximum:]] if len(value) > maximum else []
        return value[:maximum]


class CarrierLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pin = public_protocol_pin()
        cls.raw = originals(cls.pin, count=1)

    def transfer(self, links, **extra):
        return CarrierTransfer([link.adapter for link in links], self.pin,
                               deadline=time.monotonic() + 60, cancellation=threading.Event(), **extra)

    def test_auto_selection_and_encoding_cost_fit_verified_limits(self):
        for encoding in ("binary", "text", "kiss"):
            for wire in (64, 96, 132, 160, 256, 512, 1028):
                with self.subTest(encoding=encoding, wire=wire):
                    if encoded_size(64, encoding) > wire:
                        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_FRAME_MTU"):
                            adapt_mtu(payload_mtu=512, wire_mtu=wire, encoding=encoding)
                    else:
                        mtu = adapt_mtu(payload_mtu=512, wire_mtu=wire, encoding=encoding)
                        self.assertLessEqual(encoded_size(mtu, encoding), wire)
                        if mtu < 512:
                            self.assertGreater(encoded_size(mtu + 1, encoding), wire)
        slow, fast = MemoryLink(name="slow", priority=100), MemoryLink(name="fast", priority=1)
        self.assertIs(select_adapter([slow.adapter, fast.adapter])[0], fast.adapter)
        self.assertIs(select_adapter([slow.adapter, fast.adapter], name="slow")[0], slow.adapter)
        with self.assertRaisesRegex(ValueError, "NO_APPROVED_OPEN_ADAPTER"):
            select_adapter([])
        with self.assertRaisesRegex(ValueError, "ADAPTER_SET"):
            select_adapter([{"connected": True}])

    def test_all_encodings_carry_exact_original_through_fragmented_stream(self):
        for encoding in ("binary", "text", "kiss"):
            with self.subTest(encoding=encoding):
                link, claims = MemoryLink(encoding), []
                sent = self.transfer([link]).send("PAYMENT_ORIGINAL", self.raw,
                    claim_publication=lambda kind, raw: claims.append((kind, raw)))
                self.assertEqual(sent["state"], "CARRIER_WRITTEN")
                self.assertFalse(sent["execution_asserted"])
                self.assertEqual(claims, [("PAYMENT_ORIGINAL", self.raw)])
                data = b"".join(link.writes)
                link.chunks = [data[i:i + 7] for i in range(0, len(data), 7)]
                result = self.transfer([link]).receive()
                self.assertEqual(result["state"], "REASSEMBLED")
                self.assertEqual(result["document"]["raw"], self.raw)
                self.assertFalse(result["document"]["proof_verified"])
                self.assertFalse(result["execution_asserted"])

    def test_ambiguous_write_stops_without_retry_or_fallback(self):
        for behavior in ("short", "zero", "error"):
            first, alternate, calls = MemoryLink(name="first", priority=1), MemoryLink(name="alternate"), []
            def write(data, timeout, cancellation):
                calls.append(data)
                if behavior == "error":
                    raise OSError("fixture private error text")
                return 1 if behavior == "short" else 0
            first.write_hook = write
            transfer = self.transfer([alternate, first])
            result = transfer.send("PAYMENT_ORIGINAL", self.raw, claim_publication=lambda *args: None)
            self.assertEqual((result["state"], len(calls), alternate.writes), ("OUTCOME_UNKNOWN", 1, []))
            self.assertEqual(result["wire_bytes"], 1 if behavior == "short" else 0)
            self.assertNotIn("private", str(result))
            with self.assertRaisesRegex(ValueError, "SESSION_ALREADY_USED"):
                transfer.send("PAYMENT_ORIGINAL", self.raw, claim_publication=lambda *args: None)

    def test_pin_is_frozen_and_claim_precedes_first_publication(self):
        pin, link, order = deepcopy(self.pin), MemoryLink(), []
        transfer = CarrierTransfer([link.adapter], pin, deadline=time.monotonic() + 60,
                                   cancellation=threading.Event())
        pin["genesis_hash"] = "0" * 64
        def write(data, timeout, cancellation):
            self.assertEqual(order, ["claimed"])
            link.writes.append(data)
            return len(data)
        link.write_hook = write
        result = transfer.send("PAYMENT_ORIGINAL", self.raw,
                               claim_publication=lambda *args: order.append("claimed"))
        self.assertEqual(result["state"], "CARRIER_WRITTEN")
        with self.assertRaises(AttributeError):
            transfer.mtu = 512

    def test_adapter_lease_and_single_use_fence_concurrent_sessions(self):
        link = MemoryLink()
        transfer = self.transfer([link])
        with self.assertRaisesRegex(ValueError, "ADAPTER_BUSY"):
            self.transfer([link])
        entered, release = threading.Event(), threading.Event()
        def write(data, timeout, cancellation):
            entered.set()
            if not release.wait(2):
                raise TimeoutError()
            return len(data)
        link.write_hook = write
        reports = []
        thread = threading.Thread(target=lambda: reports.append(transfer.send("PAYMENT_ORIGINAL", self.raw,
                                                claim_publication=lambda *args: None)))
        thread.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(transfer.close()["state"], "STOP_PENDING")
            with self.assertRaisesRegex(ValueError, "SESSION_ALREADY_USED"):
                transfer.receive()
        finally:
            release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(reports[0]["state"], "CARRIER_WRITTEN")
        next_transfer = self.transfer([link])
        self.assertEqual(next_transfer.close()["state"], "CLOSED")
        interrupted = self.transfer([link])
        def interrupt(*args):
            raise KeyboardInterrupt()
        link.write_hook = interrupt
        with self.assertRaises(KeyboardInterrupt):
            interrupted.send("PAYMENT_ORIGINAL", self.raw, claim_publication=lambda *args: None)
        with self.assertRaisesRegex(ValueError, "SESSION_ALREADY_USED"):
            interrupted.receive()
        self.assertEqual(self.transfer([link]).close()["state"], "CLOSED")

    def test_revocation_deadline_and_failed_claim_cannot_start_output(self):
        for mode in ("deadline", "cancel", "claim"):
            link, cancel, now = MemoryLink(), threading.Event(), [100.0]
            transfer = CarrierTransfer([link.adapter], self.pin, deadline=101.0,
                                       cancellation=cancel, clock=lambda: now[0])
            if mode == "deadline":
                link.check_hook = lambda: now.__setitem__(0, 102.0)
            elif mode == "cancel":
                link.check_hook = cancel.set
            def claim(*args):
                if mode == "claim":
                    raise ValueError("FIXTURE_CLAIM_REFUSED")
            result = transfer.send("PAYMENT_ORIGINAL", self.raw, claim_publication=claim)
            self.assertEqual((result["state"], result["write_attempted"], link.writes), ("NOT_WRITTEN", False, []))
        link = MemoryLink()
        link.chunks = [b"\x00\x60GG2"]
        result = self.transfer([link]).receive()
        self.assertEqual(result["state"], "INCOMPLETE")
        self.assertFalse(result["execution_asserted"])


if __name__ == "__main__":
    unittest.main()
