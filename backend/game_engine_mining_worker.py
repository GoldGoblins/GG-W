"""Stateless Logiklabb CPU lane. One bounded slice per request, no network."""
from hashlib import sha256
import json
import struct
import sys

LANES = 10_000
PACK = struct.Struct("<I").pack


def scan(prefix, first, end, target):
    """Lane i owns i, i+10,000, ... for one 76-byte header prefix."""
    if len(prefix) != 76 or not 0 <= first < end <= 2**32 or end - first > LANES:
        raise ValueError("Invalid nonce interval")
    threshold = target.to_bytes(32, "big")
    best = b"\xff" * 32
    hits = []
    for nonce in range(first, end):
        digest = sha256(sha256(prefix + PACK(nonce)).digest()).digest()[::-1]
        if digest < best:
            best = digest
        if digest <= threshold:
            hits.append((nonce, digest.hex()))
    return end - first, nonce, digest.hex(), best.hex(), hits


if __name__ == "__main__":
    for line in sys.stdin.buffer:
        header, start, stop, target = json.loads(line)
        print(json.dumps(scan(bytes.fromhex(header), start, stop, target)), flush=True)
