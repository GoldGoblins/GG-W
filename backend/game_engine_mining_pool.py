"""Explicit Bitcoin Stratum V1 modes. Never follow a peer's redirect."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import io
import json
import re
import select
import socket
import ssl
import time

HOST, PORT = 'btc.solopool.eu', 3338
DIFF_ONE = 0xffff << 208
MAX_FRAME = 65_536


class MiningError(Exception):
    """Only locally defined messages may reach the UI."""


def hash256(data):
    return sha256(sha256(data).digest()).digest()


def payout_script(address):
    from backend.bitcoin_address import CHARSET, b58decode, convertbits, validate
    try:
        address = validate(address)
        if address.startswith(('3', '1')):
            payload = b58decode(address)[1:21]
            if address.startswith('3'):
                return b'\xa9\x14' + payload + b'\x87'
            return b'\x76\xa9\x14' + payload + b'\x88\xac'
        words = [CHARSET.index(c) for c in address[3:-6]]
        program = bytes(convertbits(words[1:], 5, 8, False))
        return bytes([0 if not words[0] else 80 + words[0], len(program)]) + program
    except (ValueError, TypeError):
        raise MiningError("Ange en giltig offentlig BTC-adress.") from None


def check_payout(coinbase, script, *, shared=False):
    """Solo requires our script. A shared template pays the pool's current window."""
    stream = io.BytesIO(coinbase)

    def read(n):
        if n > 10000 or len(part := stream.read(n)) != n:
            raise MiningError("Ofullständig coinbase.")
        return part

    def size():
        first = read(1)[0]
        if first < 253:
            return first
        if first != 253:
            raise MiningError("För stor coinbase.")
        return int.from_bytes(read(2), 'little')

    read(4)
    if size() != 1 or read(36) != bytes(32) + b'\xff'*4:
        raise MiningError("Ogiltig coinbase i pooljobbet.")
    sig = read(size())
    if not 2 <= len(sig) <= 100 or not 1 <= sig[0] <= min(5, len(sig)-1):
        raise MiningError("Blockhöjd saknas.")
    height = int.from_bytes(sig[1:1+sig[0]], 'little')
    if not 1 <= height < 64 * 210_000:
        raise MiningError("Ogiltig blockhöjd.")
    read(4)
    paid = 0
    for _ in range(size()):
        amount = int.from_bytes(read(8), 'little')
        dest = read(size())
        if amount and not shared and dest != script:
            raise MiningError("Stopp. Pooljobbet betalar till en annan adress.")
        paid += amount
        if paid > 21_000_000 * 100_000_000:
            raise MiningError("Ogiltigt belopp i coinbase.")
    read(4)
    if stream.read(1) or paid <= 0 or paid < (5_000_000_000 >> (height // 210_000)):
        raise MiningError("Utbetalningen kunde inte verifieras.")
    return height


def raw(value, length=None):
    if (not isinstance(value, str) or len(value) % 2 or
            (length is not None and len(value) != 2 * length) or
            not re.fullmatch('[a-fA-F0-9]*', value)):
        raise MiningError("Felaktigt dataformat från poolen.")
    return bytes.fromhex(value)


def compact_target(bits):
    exponent = bits >> 24
    mantissa = bits & 0x7fffff
    if not (3 <= exponent <= 32 and mantissa and not bits & 0x800000):
        raise MiningError("Ogiltigt blockmål.")
    return mantissa << (8 * (exponent - 3))


@dataclass(frozen=True)
class Job:
    prefix: bytes
    target: int
    height: int
    share: int
    name: str = ''
    extra: str = ''
    stamp: str = ''


def template(params, extra1, extra2, difficulty, script, *, shared=False):
    name, previous, left, right, branches, version, bits, stamp, clean = params
    if (not isinstance(name, str) or not 1 <= len(name) <= 128 or
            not isinstance(branches, list) or len(branches) > 32 or type(clean) is not bool):
        raise MiningError("Ogiltigt jobb från poolen.")
    tx = raw(left) + extra1 + extra2 + raw(right)
    height = check_payout(tx, script, shared=shared)
    root = hash256(tx)
    for branch in branches:
        root = hash256(root + raw(branch, 32))
    # V1 sends prevhash in network order within each 32-bit word.
    prev = raw(previous, 32)
    prev = b''.join(prev[i:i+4][::-1] for i in range(0, 32, 4))
    target = compact_target(int.from_bytes(raw(bits, 4), 'big'))
    if target > DIFF_ONE:
        raise MiningError("Jobbet har ett ogiltigt BTC-mål.")
    prefix = raw(version, 4)[::-1] + prev + root + raw(stamp, 4)[::-1] + raw(bits, 4)[::-1]
    return Job(prefix, target, height, int(DIFF_ONE / difficulty), name, extra2.hex(), stamp)


class SoloPool:
    """One connection for all lanes. Never follow redirects or print peer input."""
    shared = False
    label = 'SoloPool.eu · TLS'

    def __init__(self, address):
        self.address = address
        self.script = payout_script(address)
        self.sock = None
        self.buffer = b''
        self.authorized = False
        self.subscription = None
        self.next_diff = Fraction(1)
        self.request_id = 2
        self.pending = {}
        self.job = None
        self.variants = {}
        self.accepted = self.rejected = self.sent = 0
        self.last_job = time.monotonic()

    def _connect(self):
        ctx = ssl.create_default_context()
        with socket.create_connection((HOST, PORT), timeout=5) as conn:
            return ctx.wrap_socket(conn, server_hostname=HOST)

    def connect(self, stopped):
        self.sock = self._connect()
        if stopped():
            return
        self.last_job = time.monotonic()
        self.sock.settimeout(2)
        self.send(1, 'mining.subscribe', ['Logiklabb/1.0'])
        self.send(2, 'mining.authorize', [self.address, 'x'])
        if self.shared:
            self.send(0, 'mining.suggest_difficulty', [1])

    def close(self):
        if self.sock:
            self.sock.close()

    def send(self, ident, method, params):
        self.sock.sendall(json.dumps(dict(id=ident, method=method, params=params)).encode() + b'\n')

    def receive(self, msg):
        method = msg.get('method')
        params = msg.get('params', [])
        ident = msg.get('id')
        ok = msg.get('result')
        if method == 'mining.set_difficulty':
            value, = params
            if type(value) not in (int, float) or not .000001 <= value <= 1e30:
                raise MiningError("Ogiltig svårighetsgrad.")
            self.next_diff = Fraction(str(value))
        elif method == 'mining.notify':
            if not self.subscription:
                raise MiningError("Saknar prenumeration på pooljobb.")
            # Keep extranonce2 monotone across duplicate/reissued notifications.
            if self.job and params == self.params:
                return
            self.params = params
            self.diff = self.next_diff
            self.advance()
        elif method == 'mining.set_extranonce':
            self.subscribe(*params)
            self.job = None
            self.variants.clear()
        elif method == 'client.reconnect':
            raise MiningError("Poolen begärde en ny anslutning. Passet stoppat.")
        elif method:
            return
        elif ident == 1:
            if msg.get('error') or not isinstance(ok, list) or len(ok) != 3:
                raise MiningError("Poolen nekade prenumerationen.")
            self.subscribe(ok[1], ok[2])
        elif ident == 2:
            if ok is not True or msg.get('error'):
                raise MiningError("Poolen nekade inloggningen.")
            self.authorized = True
        elif ident in self.pending:
            self.pending.pop(ident)
            if ok is True and not msg.get('error'):
                self.accepted += 1
            else:
                self.rejected += 1

    def subscribe(self, extra, length):
        if type(length) is not int or not 1 <= length <= 16 or len(extra) > 64:
            raise MiningError("Ogiltig extranonce.")
        self.subscription = raw(extra), length
        self.serial = 0

    def advance(self):
        self.variants.clear()
        self.job = self.variant(0)
        self.last_job = time.monotonic()

    def variant(self, page, *, sequential=False):
        # A page is another allowed extranonce2 of the SAME pool job.
        if page in self.variants:
            return self.variants[page]
        first, length = self.subscription
        if self.serial >= 1 << (8 * length):
            raise MiningError("Poolens extranonce-utrymme är slut.")
        extra = self.serial.to_bytes(length, 'big')
        job = template(self.params, first, extra, self.diff, self.script, shared=self.shared)
        if sequential:
            # The compact scheduler uses consecutive pages, with at most
            # one active descriptor for submission. Never reuse its serial.
            self.variants.clear()
        self.variants[page] = job
        self.serial += 1
        return job

    def poll(self):
        ready = self.authorized and self.job
        if time.monotonic() - self.last_job > (90 if ready else 15):
            raise MiningError("Jobbet har gått ut. Starta ett nytt pass.")
        if self.pending and time.monotonic() - min(self.pending.values()) > 20:
            raise MiningError("Poolen svarade inte på arbetsprovet.")
        if ((not self.shared and self.sock.pending()) or
                select.select([self.sock], [], [], 0 if ready else .12)[0]):
            data = self.sock.recv(16384)
            if not data:
                raise MiningError("Poolen stängde anslutningen.")
            self.buffer += data
            if len(self.buffer) > MAX_FRAME or self.buffer.count(b'\n') > 128:
                raise MiningError("För stort poolsvar.")
            while b'\n' in self.buffer:
                line, self.buffer = self.buffer.split(b'\n', 1)
                if line.strip():
                    self.receive(json.loads(line))
        return self.job if self.authorized else None

    def submit(self, job, nonce):
        if (not self.authorized or len(self.pending) >= 16 or
                not any(job is active for active in self.variants.values())):
            raise MiningError("Arbetsprovet kunde inte skickas.")
        self.request_id += 1
        self.send(self.request_id, 'mining.submit',
                  [self.address, job.name, job.extra, job.stamp, f'{nonce:08x}'])
        self.pending[self.request_id] = time.monotonic()
        self.sent += 1


class DirectPool(SoloPool):
    """Public BTC address only. The shared V1 endpoint uses plain TCP."""
    shared = True
    label = 'DirectPool · PPLNS · TCP'

    def _connect(self):
        return socket.create_connection(('stratum.directpool.io', 3333), timeout=5)
