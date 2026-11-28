"""Independent, offline native-v7 payment codec; no GG backend imports.

Only public inputs and a caller-owned signer callback enter this module. It
does not generate/store keys, discover a network, journal or submit payments.
Authentication of these bytes is not a certified nonce, balance or receipt.
"""
from __future__ import annotations

import hashlib
import json
import re

import nacl
from nacl.bindings import crypto_core_ed25519_is_valid_point, crypto_sign_open
from nacl.exceptions import BadSignatureError

PROVIDER_VERSION = '1.6.2'
SIGNATURE_PROFILE = 'GG-Ed25519-PrimeOrder-v1'
PAYMENT_DOCUMENT = 'gg.financial.signed-payments.v1'
INTENT_DOMAIN = b'GG-ORDERED-MONETARY-v1\0INTENT\0'
MAX_U64 = 2**64 - 1
GROUP_ORDER = 2**252 + 27742317777372353535851937790883648493
BODY_FIELDS = frozenset(('amount_atomic', 'chain_id', 'genesis_hash', 'max_fee_atomic',
                         'nonce', 'recipient', 'sender', 'version'))


def _provider():
    if nacl.__version__ != PROVIDER_VERSION:
        raise ValueError('PAYMENT_PROVIDER_VERSION')


def _counter(value, *, positive=False):
    if (type(value) is not str or re.fullmatch(r'0|[1-9][0-9]{0,19}', value) is None
            or not int(positive) <= int(value) <= MAX_U64):
        raise ValueError('PAYMENT_COUNTER')
    return int(value)


def _hash(value):
    if type(value) is not str or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError('PAYMENT_GENESIS_HASH')
    return value


def _chain(value):
    if type(value) is not str or re.fullmatch(r'ggnet:[0-9a-f]{24}', value) is None:
        raise ValueError('PAYMENT_CHAIN_ID')
    return value


def _public(raw):
    _provider()
    if type(raw) is not bytes or len(raw) != 32 or not crypto_core_ed25519_is_valid_point(raw):
        raise ValueError('PAYMENT_PUBLIC_KEY')
    return raw


def format_address(public_key):
    """Complete 32-byte Ed25519 public key as lowercase 0x + 64 hex digits."""
    return '0x' + _public(public_key).hex()


def parse_address(address):
    """Unsigned input only: return the canonical raw lowercase 64-hex key."""
    if type(address) is not str:
        raise ValueError('PAYMENT_ADDRESS')
    value = address[2:] if address.startswith('0x') else address
    if re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError('PAYMENT_ADDRESS')
    return _public(bytes.fromhex(value)).hex()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _body(value):
    if type(value) is not dict or set(value) != BODY_FIELDS:
        raise ValueError('PAYMENT_BODY_FIELDS')
    if type(value['version']) is not int or value['version'] != 2:
        raise ValueError('PAYMENT_VERSION')
    _chain(value['chain_id']); _hash(value['genesis_hash'])
    for field in ('sender', 'recipient'):
        if parse_address(value[field]) != value[field]:
            raise ValueError('PAYMENT_WIRE_ADDRESS')
    if value['sender'] == value['recipient']:
        raise ValueError('PAYMENT_SELF_TRANSFER')
    _counter(value['amount_atomic'], positive=True)
    _counter(value['nonce']); _counter(value['max_fee_atomic'])
    return dict(value)


def payment_body(*, chain_id, genesis_hash, sender, recipient, amount_atomic,
                 nonce, max_fee_atomic):
    """Build native-v7 bytes from an independently trusted network/account view.

    Counters are decimal strings. Keys may be human 0x aliases at this unsigned
    boundary; the signed wire always contains the raw 64-hex public keys.
    """
    return _body(dict(amount_atomic=amount_atomic, chain_id=chain_id, genesis_hash=genesis_hash,
                      max_fee_atomic=max_fee_atomic, nonce=nonce,
                      recipient=parse_address(recipient), sender=parse_address(sender), version=2))


def signing_bytes(body):
    """Exactly canonical body JSON: payment signatures have NO extra prefix."""
    return _canonical(_body(body))


def _verify(payment):
    if type(payment) is not dict or set(payment) != {'body', 'signature'}:
        raise ValueError('PAYMENT_ENVELOPE')
    body = _body(payment['body']); signature = payment['signature']
    if type(signature) is not str or re.fullmatch(r'[0-9a-f]{128}', signature) is None:
        raise ValueError('PAYMENT_SIGNATURE')
    raw = bytes.fromhex(signature)
    if (int.from_bytes(raw[32:], 'little') >= GROUP_ORDER
            or not crypto_core_ed25519_is_valid_point(raw[:32])):
        raise ValueError('PAYMENT_SIGNATURE')
    try:
        crypto_sign_open(raw + _canonical(body), bytes.fromhex(body['sender']))
    except BadSignatureError:
        raise ValueError('PAYMENT_SIGNATURE') from None
    return dict(body=body, signature=signature)


def sign_payment(body, signer):
    """Call signer(canonical_body_bytes) ONCE; expect a detached 64-byte signature.

    The caller owns secret handling and a durable, nonce-bound original journal.
    This helper has no retry, replacement, broadcasting or replay protection.
    """
    body = _body(body)
    if not callable(signer):
        raise ValueError('PAYMENT_SIGNER_REQUIRED')
    try:
        signature = signer(_canonical(body))
    except Exception:
        raise ValueError('PAYMENT_SIGNER_FAILED') from None
    if type(signature) is not bytes or len(signature) != 64:
        raise ValueError('PAYMENT_SIGNATURE')
    return _verify(dict(body=body, signature=signature.hex()))


def verify_payment(payment, *, chain_id, genesis_hash):
    """Authenticate the original against caller-pinned chain and genesis values.

    This does not verify a genesis ceremony, current funds/nonce, reserved roles,
    fee sufficiency, consensus selection or an APPLIED receipt.
    """
    result = _verify(payment)
    if result['body']['chain_id'] != _chain(chain_id) or result['body']['genesis_hash'] != _hash(genesis_hash):
        raise ValueError('PAYMENT_NETWORK_MISMATCH')
    return result


def envelope_bytes(payment):
    """Canonical signed envelope; signing bytes and document bytes differ."""
    return _canonical(_verify(payment))


def transaction_id(payment):
    return hashlib.sha256(INTENT_DOMAIN + envelope_bytes(payment)).hexdigest()


def document_bytes(payment):
    """One-payment canonical ingress document, without any transport action."""
    payment = _verify(payment)
    return _canonical(dict(genesis_hash=payment['body']['genesis_hash'],
                           payments=[payment], schema=PAYMENT_DOCUMENT))


def quote_payment(body, *, min_fee_atomic, fee_per_byte_atomic):
    """Pure v7 fee fixed point for a caller-authenticated economic policy.

    Fee is min + per-byte * canonical SIGNED ENVELOPE byte count (not the
    ingress document). Detached signatures always have 128 lowercase hex digits.
    No signature callback is called while quoting. The full native economic
    policy, supply, funds and reserved-account checks remain external.
    """
    body = _body(body)
    minimum = _counter(min_fee_atomic); rate = _counter(fee_per_byte_atomic)
    body['max_fee_atomic'] = '0'
    for _ in range(24):
        count = len(_canonical(dict(body=body, signature='0' * 128)))
        fee = minimum + rate * count
        if fee > MAX_U64:
            raise ValueError('PAYMENT_FEE_OVERFLOW')
        if str(fee) == body['max_fee_atomic']:
            return body
        body['max_fee_atomic'] = str(fee)
    raise ValueError('PAYMENT_FEE_DID_NOT_CONVERGE')
