"""Adaptive public-document transport over source-supplied, already open links.

This is the common driver interface, not a device opener or authority boundary.
The owning application must open the exact approved target and supply a fresh
target/authority/lifecycle check. Advertisements and discovery plans cannot
construct an adapter. Drivers must implement bounded read/write and idempotent
close; this module starts no threads, processes, sockets, or physical devices.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
import time
import threading
from typing import Callable, Iterable

MAX_WIRE_BYTES = 4 * 1024 * 1024
MAX_FRAMES = 32768
MAX_ADAPTERS = 32


def encoded_size(mtu: int, encoding: str) -> int:
    """Worst-case complete frame size, including delimiters/escaping."""
    if type(mtu) is not int or not 52 <= mtu <= 512:
        raise ValueError("GG_CARRIER_MTU")
    if encoding == "binary":
        return mtu + 2
    if encoding == "text":
        return 4 + 4 * ((mtu + 2) // 3) + 2  # GG2: + base64 + CRLF
    if encoding == "kiss":
        return 2 * (mtu + 1) + 2  # escaped port/command and two FENDs
    raise ValueError("GG_CARRIER_ENCODING")


def adapt_mtu(*, payload_mtu: int, wire_mtu: int, encoding: str,
              requested: int | None = None) -> int:
    """Only lower verified local limits; link reports never upgrade trust."""
    if (type(payload_mtu) is not int or not 1 <= payload_mtu <= 65535
            or type(wire_mtu) is not int or not 1 <= wire_mtu <= 65535
            or requested is not None and (type(requested) is not int or not 64 <= requested <= 512)):
        raise ValueError("GG_CARRIER_LINK_LIMITS")
    encoded_size(64, encoding)
    ceiling = min(payload_mtu, requested or 512, 512)
    for mtu in range(ceiling, 63, -1):
        if encoded_size(mtu, encoding) <= wire_mtu:
            return mtu
    raise ValueError("GG_CARRIER_UNSUPPORTED_FRAME_MTU")


@dataclass(frozen=True)
class OpenedAdapter:
    """Registered in code by the owner after connection, never from JSON.

    check() must raise when the exact target, task, generation, approval or
    device changes. write(data, timeout, cancellation) must write the complete
    supplied frame or report a short write/error; read(maximum, timeout,
    cancellation) returns bounded bytes. Both must obey timeout and cancellation,
    including during I/O. A plugin that cannot bound/cancel its device I/O is
    unsupported. Merely passing a callback is not an approval mechanism.
    """
    name: str
    encoding: str
    payload_mtu: int
    wire_mtu: int
    check: Callable[[], None]
    write: Callable[[bytes, float, object], int]
    read: Callable[[int, float, object], bytes]
    close: Callable[[], None]
    priority: int = 100
    kiss_port: int = 0
    _lease: object = field(default_factory=threading.Lock, init=False, repr=False, compare=False)

    def __post_init__(self):
        if (type(self.name) is not str or re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", self.name) is None
                or type(self.priority) is not int or not 0 <= self.priority <= 65535
                or type(self.kiss_port) is not int or not 0 <= self.kiss_port <= 15
                or not all(callable(value) for value in (self.check, self.write, self.read, self.close))):
            raise ValueError("GG_CARRIER_ADAPTER")
        adapt_mtu(payload_mtu=self.payload_mtu, wire_mtu=self.wire_mtu, encoding=self.encoding)


def select_adapter(adapters: Iterable[OpenedAdapter], *, name: str = "auto",
                   mtu: int | None = None) -> tuple[OpenedAdapter, int]:
    """Choose only from the owner's already-open, approved adapter set.

    No discovery row, unregistered import, probe, reopen or fallback occurs.
    A revocation/check error stops selection; it cannot select a different link.
    """
    if type(name) is not str or re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", name) is None:
        raise ValueError("GG_CARRIER_ADAPTER")
    candidates, names = [], set()
    for index, adapter in enumerate(adapters):
        if (index >= MAX_ADAPTERS or type(adapter) is not OpenedAdapter
                or adapter.name in names):
            raise ValueError("GG_CARRIER_ADAPTER_SET")
        names.add(adapter.name)
        if name == "auto" or name == adapter.name:
            packet_mtu = adapt_mtu(payload_mtu=adapter.payload_mtu, wire_mtu=adapter.wire_mtu,
                                   encoding=adapter.encoding, requested=mtu)
            candidates.append((adapter.priority, adapter.name, adapter, packet_mtu))
    if not candidates:
        raise ValueError("GG_CARRIER_NO_APPROVED_OPEN_ADAPTER")
    _, _, adapter, packet_mtu = min(candidates, key=lambda row: row[:2])
    if adapter.check() is not None:
        raise ValueError("GG_CARRIER_ADAPTER_CHECK")
    return adapter, packet_mtu


class CarrierTransfer:
    """One foreground document, one selected link, one finite I/O budget.

    No retry/failover is permitted after a write is attempted. The caller's
    claim_publication callback must durably bind the exact document before
    first output, using the existing owner/journal policy. It is NOT a new
    economic submission or SDK receipt. Slow carrying happens before fresh
    gateway admission; this API cannot relax its deadlines or finality rules.
    The adapter is borrowed: its owner must close it, retaining STOP_PENDING
    resources if a physical driver cannot yet confirm retirement.
    """
    def __init__(self, adapters, pin, *, deadline, cancellation, name="auto", mtu=None,
                 clock=time.monotonic):
        from backend.gg_transaction_carrier import CarrierReceiver, _pin
        now = clock()
        if (type(deadline) not in (int, float) or not math.isfinite(deadline)
                or not now < deadline <= now + 604800
                or not callable(getattr(cancellation, "is_set", None))):
            raise ValueError("GG_CARRIER_SESSION_LIMITS")
        self._pin = _pin(pin)
        self._receiver = CarrierReceiver(self._pin)
        self._clock, self._deadline, self._cancellation = clock, deadline, cancellation
        self._adapter, self._mtu = select_adapter(adapters, name=name, mtu=mtu)
        self._state_lock = threading.Lock()
        self._state, self._attempted = "READY", False
        self._wire_bytes = 0
        self._lease_held = self._adapter._lease.acquire(blocking=False)
        if not self._lease_held:
            raise ValueError("GG_CARRIER_ADAPTER_BUSY")
        try:
            self._check()
        except BaseException:
            self._release()
            raise

    @property
    def mtu(self):
        return self._mtu

    def _release(self):
        if self._lease_held:
            self._adapter._lease.release()
            self._lease_held = False

    def close(self):
        """Retire this borrowed session; the owner closes the physical link."""
        with self._state_lock:
            if self._state == "ACTIVE":
                return {"state": "STOP_PENDING", "execution_asserted": False}
            self._state = "CLOSED"
            self._release()
            return {"state": "CLOSED", "execution_asserted": False}

    def _check(self):
        if self._cancellation.is_set():
            raise ValueError("GG_CARRIER_CANCELLED")
        remaining = self._deadline - self._clock()
        if not math.isfinite(remaining) or remaining <= 0:
            raise ValueError("GG_CARRIER_DEADLINE")
        if self._adapter.check() is not None:
            raise ValueError("GG_CARRIER_ADAPTER_CHECK")
        if self._cancellation.is_set():
            raise ValueError("GG_CARRIER_CANCELLED")
        remaining = self._deadline - self._clock()
        if not math.isfinite(remaining) or remaining <= 0:
            raise ValueError("GG_CARRIER_DEADLINE")
        return remaining

    def _begin(self):
        with self._state_lock:
            if self._state != "READY":
                raise ValueError("GG_CARRIER_SESSION_ALREADY_USED")
            self._state = "ACTIVE"

    def _report(self, state, **extra):
        with self._state_lock:
            self._state = state
            self._release()
        return {"state": state, "adapter": self._adapter.name, "mtu": self.mtu,
                "wire_bytes": self._wire_bytes, "write_attempted": self._attempted,
                "wire_bytes_scope": "DRIVER_REPORTED_EXCLUDES_UNKNOWN_PARTIAL_IO",
                "execution_asserted": False, **extra}

    def _retire_interrupted(self, *, receiving=False):
        # Also retire on KeyboardInterrupt/SystemExit without swallowing them.
        with self._state_lock:
            if self._state == "ACTIVE":
                self._state = ("INCOMPLETE" if receiving else
                               "OUTCOME_UNKNOWN" if self._attempted else "NOT_WRITTEN")
                self._release()

    def send(self, kind, raw, *, claim_publication):
        from backend.gg_carrier_stream import StreamFramer
        from backend.gg_transaction_carrier import encode_frames
        if not callable(claim_publication):
            raise ValueError("GG_CARRIER_PUBLICATION_CLAIM_REQUIRED")
        self._begin()
        try:
            self._check()
            packets = encode_frames(kind, raw, self._pin, mtu=self.mtu)
            framer = StreamFramer(self._adapter.encoding, maximum_frame=self.mtu,
                                  kiss_port=self._adapter.kiss_port)
            total = sum(len(framer.encode(packet)) for packet in packets)
            if len(packets) > MAX_FRAMES or total > MAX_WIRE_BYTES:
                raise ValueError("GG_CARRIER_WIRE_BUDGET")
            self._check()
            claim_publication(kind, raw)
            self._check()
            for packet in packets:
                encoded = framer.encode(packet)
                remaining = self._check()
                self._attempted = True  # even an exception/zero can be ambiguous
                written = self._adapter.write(encoded, remaining, self._cancellation)
                if type(written) is int and 0 <= written <= len(encoded):
                    self._wire_bytes += written
                if type(written) is not int or written != len(encoded):
                    return self._report("OUTCOME_UNKNOWN", reason="SHORT_OR_INVALID_WRITE")
                self._check()
            return self._report("CARRIER_WRITTEN", frames=len(packets))
        except Exception:
            return self._report("OUTCOME_UNKNOWN" if self._attempted else "NOT_WRITTEN",
                                reason="STOPPED_OR_LINK_ERROR")
        finally:
            self._retire_interrupted()

    def receive(self):
        from backend.gg_carrier_stream import StreamFramer
        self._begin()
        count = 0
        try:
            framer = StreamFramer(self._adapter.encoding, maximum_frame=self.mtu,
                                  kiss_port=self._adapter.kiss_port)
            while True:
                remaining = self._check()
                allowance = min(4096, MAX_WIRE_BYTES - self._wire_bytes)
                if allowance <= 0:
                    return self._report("INCOMPLETE", reason="WIRE_BUDGET")
                chunk = self._adapter.read(allowance, remaining, self._cancellation)
                if type(chunk) is not bytes or len(chunk) > allowance:
                    raise ValueError("GG_CARRIER_DRIVER_READ")
                self._wire_bytes += len(chunk)
                self._check()
                if not chunk:
                    framer.finish()
                    return self._report("INCOMPLETE", reason="END_OF_STREAM")
                complete = None
                for packet in framer.feed(chunk):
                    count += 1
                    if count > MAX_FRAMES:
                        raise ValueError("GG_CARRIER_FRAME_BUDGET")
                    result = self._receiver.receive(self._adapter.name, packet)
                    if result["state"] == "REASSEMBLED":
                        if complete is not None:
                            raise ValueError("GG_CARRIER_MULTIPLE_DOCUMENTS")
                        complete = result
                    elif result["state"] not in ("INCOMPLETE", "DUPLICATE"):
                        return self._report("REJECTED", reason="INVALID_DOCUMENT_OR_FRAME")
                if complete is not None:
                    if self._receiver.snapshot()["queued"]:
                        raise ValueError("GG_CARRIER_MULTIPLE_DOCUMENTS")
                    # Do not silently discard a partial next frame in this read.
                    framer.finish()
                    self._check()
                    return self._report("REASSEMBLED", document=complete, frames=count)
        except Exception:
            return self._report("INCOMPLETE", reason="STOPPED_OR_LINK_ERROR")
        finally:
            self._retire_interrupted(receiving=True)
