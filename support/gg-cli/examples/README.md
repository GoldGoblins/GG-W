# Independent native-v7 payment example

This offline example implements the public payment encoding without importing
GG's backend, account store or signer. It uses Python's standard library and the
already required `PyNaCl==1.6.2`. It creates no keys or files, opens no profiles,
and has no network or command-line signing interface.

This is source interoperability evidence. It has not submitted an independently
constructed payment to a live node or obtained an SDK-certified APPLIED receipt.
It is not a complete wallet, receipt verifier, transport client or public-network
activation. The existing Desktop/CLI round trip used GG's common signer and
does not establish independent-wallet acceptance.

## Addresses and exact bytes

A human account address is lowercase `0x` followed by the **entire 32-byte
Ed25519 public key**: 64 hexadecimal digits after the prefix, 66 characters
total. It is not an Ethereum/EVM 20-byte address. `format_address(bytes)` checks
the public point; `parse_address(str)` accepts this human form or the raw
64-hex form. Both enforce the native nonidentity prime-order key profile.
Signed documents contain raw keys without `0x`; aliases belong only at unsigned
input boundaries.

The native-v7 payment has exactly these body fields:

| Field | Encoding |
| --- | --- |
| `amount_atomic` | Positive canonical decimal string, at most `2**64-1`; the pinned policy's maximum supply is a further bound |
| `chain_id` | `ggnet:` followed by 24 lowercase hexadecimal digits |
| `genesis_hash` | The independently pinned 64-hex genesis hash |
| `max_fee_atomic` | Canonical decimal string in `0..2**64-1` |
| `nonce` | Canonical decimal string in `0..2**64-1`; an executable next nonce must also satisfy native state/exhaustion rules |
| `recipient`, `sender` | Distinct raw lowercase 64-hex Ed25519 public keys |
| `version` | JSON integer `2` |

Canonical JSON uses sorted object keys, separators `,` and `:`, ASCII escapes,
no whitespace and no nonfinite numbers. Counters are strings, not JSON numbers;
no leading zero, plus sign, exponent or fractional form is accepted.

The signing message is **only the canonical body JSON bytes**, without an added
domain prefix or prehash. A caller-provided signer returns a detached 64-byte
Ed25519 signature. The envelope is
`{"body":<body>,"signature":<128 lowercase hex digits>}`.
The maintained PyNaCl primitives enforce the native
`GG-Ed25519-PrimeOrder-v1` application profile: canonical nonidentity prime-order
public key and R, canonical S strictly below the Ed25519 group order, and a valid
signature over the exact body bytes. This example implements no curve arithmetic.

The transaction identifier is lowercase SHA-256 of:

```text
b"GG-ORDERED-MONETARY-v1\0INTENT\0" + canonical_signed_envelope_bytes
```

The one-payment ingress document has exactly `genesis_hash`, `payments` and
`schema`, with schema `gg.financial.signed-payments.v1`. The transaction ID hashes
the envelope, not that outer document. Body, envelope and document bytes are
separate values.

## Caller-owned signing and review

An application can import `native_payment.py` directly from this directory:

```python
from native_payment import payment_body, quote_payment, sign_payment, document_bytes

def reviewed_original(pin, certified_account, recipient, amount_atomic, signer):
    # The caller verifies pin/account proofs, policy, recipient and signing UI.
    body = payment_body(
        chain_id=pin["chain_id"], genesis_hash=pin["genesis_hash"],
        sender=certified_account["address"], recipient=recipient,
        amount_atomic=amount_atomic, nonce=certified_account["nonce"],
        max_fee_atomic="0",
    )
    body = quote_payment(
        body, min_fee_atomic=pin["min_fee_atomic"],
        fee_per_byte_atomic=pin["fee_per_byte_atomic"],
    )
    # Obtain the user's approval of this exact body before calling signer.
    payment = sign_payment(body, signer)
    return document_bytes(payment)
```

`signer(message_bytes)` is supplied by the caller's existing signing system.
The module never requests a seed, private-key argument or wallet path. The
example calls the callback once and verifies its returned signature against the
declared sender; it never retries a callback failure. Returned data is public
signed data. Do not print or serialize private material from the signer.

The caller must authenticate the actual genesis/committee/account proofs,
reject reserved validator/node/owner/producer keys as payment accounts, check
maximum supply, available funds and the exact current nonce, review economic
policy, and provide durable ownership of each nonce. `verify_payment` checks the
signature against explicitly supplied chain/genesis values; it is not a genesis
ceremony or SDK certificate verifier.

Before exposing an original to transport, retain the **exact signed original**
and atomically claim its permitted transmission attempt in a durable,
account-bound journal. Coordinate that journal across processes and devices.
After a lost reply, query the existing transaction's certified outcome; do not
sign a replacement, reset a nonce, create another genesis or automatically send
the original again. A hash alone provides no transmission or nonce guard.
Ordinary peer gossip of already known bytes is a separate network concern.
This module deliberately has no wallet journal or sending API.

## Fee size and boundaries

`quote_payment` computes the same bounded fixed point as the native-v7 Python
codec: `min_fee_atomic + fee_per_byte_atomic * signed_envelope_bytes`.
The fee field itself changes the byte count, so it is recalculated until stable.
The signature placeholder is 128 hexadecimal characters. Outer document and
transport framing bytes do not enter this calculation. Fees, amounts, funds and
nonce outcomes are still checked by native execution; syntactic authentication
of an underfunded or underpriced original does not mean it can execute.

The public zero-fee vector's envelope is **499 bytes**; the byte-priced vector
is **509 bytes**. These are canonical JSON envelope measurements for these
specific synthetic payments. They are not a claim of only a few bytes on the
wire, a bandwidth measurement, global ledger cost, mobile resource acceptance
or throughput acceptance.

## Public vectors and local checks

`native_payment_vectors.json` contains two fixed public signatures, addresses,
exact signing/envelope/document ASCII and transaction IDs. Its keys were
generated transiently for these fixtures; no private key or seed is retained.
The file is explicitly TEST ONLY. Its minimal `codec_genesis` is intentionally
not a valid deployable protocol genesis, and none of its data comes from a
user's chain or profiles. It must not be used to initialize a network.

From a source checkout:

```text
python -B -m unittest discover -s tests -p test_native_payment_example.py
```

These tests independently sign fresh synthetic messages with PyNaCl, then use
the actual GG canonical decoder and signature profile to verify compatibility.
They also exercise altered bodies, cross-chain/genesis inputs, decimal and
UInt64 edges, canonical bytes, reserved-role rejection, signature-profile edges
and exact fee-byte quotation. No SDK node, wallet profile or network is used.
Live independent transport and APPLIED-receipt acceptance remain a later S7 gate.

Canonical implementation references in the source distribution:

- `backend/gg_financial_wire.py`: payment/document authentication and transaction ID.
- `backend/gg_ed25519.py`: application signature admission profile.
- `backend/gg_account_address.py`: human/native address boundary.
- `backend/gg_financial_protocol.py`: native-v7 body and fee quotation.
- `backend/gg_financial_economy.py`: fee formula and economic bounds.
