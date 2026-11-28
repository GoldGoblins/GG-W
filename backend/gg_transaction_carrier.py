"""Pure, bounded GG2 carrier for existing account originals and public proofs.

The caller supplies an independently trusted existing protocol pin. No function
opens a wallet, creates a key, invokes the SDK, submits, retries or transmits.
Reassembly is only transport integrity and (for originals) account authority;
funds, nonce, execution, quorum and proof selection remain existing gateway/SDK
checks with their own fresh admission and once-only journals.
"""
import base64
import binascii
import hashlib
import json
import math
import struct
import time
from types import MappingProxyType

from backend import gg_financial_protocol as protocol
from backend import gg_financial_wire as payment_wire
from backend import gg_protocol_operations as operations
from backend import omni_transport as framing
from backend.gg_node_store import pack


SCHEMA='gg.transaction-carrier.document.v1'
ENVELOPE=struct.Struct('!4sB32sI32s')
PAYMENT_ORIGINAL=1
OPERATION_AUTHORIZATION=2
SDK_PROOF=3
KINDS=MappingProxyType({'PAYMENT_ORIGINAL':PAYMENT_ORIGINAL,
    'OPERATION_AUTHORIZATION':OPERATION_AUTHORIZATION,'SDK_PROOF':SDK_PROOF})
RAW_CAPS=MappingProxyType({PAYMENT_ORIGINAL:4096,OPERATION_AUTHORIZATION:131072,SDK_PROOF:262144})
MAX_ENVELOPE=framing.GG2.max_message
MAX_INPUT_FRAMES=framing.GG2.max_parts
MAX_TEXT_FRAME=4+((512+2)//3)*4
# These are existing SDK proof field names, never peer-chosen expectations.
PROOF_EXTENSIONS=frozenset({'committee_transitions','financial_account','financial_receipt',
    'financial_producer','financial_registry','financial_block','financial_reward'})
MAX_PROOF_DEPTH=64
MAX_PROOF_ITEMS=32768
# Exact normalized field names, matching the terminal's private-input vocabulary.
# Public keys, validator keys, proofs and signatures remain legitimate fields.
PRIVATE_PROOF_FIELDS=frozenset({'password','passphrase','mnemonic','words','answers','privatekey',
    'private_key','secret_key','secret','seed','seed_phrase','validator_seed','node_seed','signing_key',
    'protected_key','protected_keys','ciphertext'})


def _kind(value):
    if type(value) is str and value in KINDS:return KINDS[value]
    if type(value) is int and value in RAW_CAPS:return value
    raise ValueError('GG_CARRIER_KIND')


def _pin(value):
    # Codec validation does not establish trust: the caller must already own
    # this pin. Nothing from the envelope is ever used to choose/import it.
    return protocol.validate_pin(value)


def _proof_value(raw):
    # Existing public proof exports can be pretty-printed JSON. Keep their
    # exact carrier bytes while rejecting duplicate keys and non-JSON numbers.
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError()
            result[key]=value
        return result
    def finite(value):
        result=float(value)
        if not math.isfinite(result):raise ValueError()
        return result
    def invalid_constant(value):raise ValueError()
    try:return json.loads(raw,object_pairs_hook=unique,parse_float=finite,parse_constant=invalid_constant)
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        raise ValueError('GG_CARRIER_PROOF_STRUCTURE') from None


def _assert_public_proof(value):
    """Bounded iterative field audit before any untrusted proof is re-packed.

    This rejects private-shaped fields, including those nested inside lists;
    it cannot establish that an arbitrary opaque string contains no secrets.
    Errors deliberately contain only a stable GG code, never a key or value.
    """
    pending=[(value,0)];items=1
    while pending:
        current,depth=pending.pop()
        if depth>MAX_PROOF_DEPTH:raise ValueError('GG_CARRIER_PROOF_LIMIT')
        if type(current) is dict:
            items+=2*len(current)  # Both field names and child values count.
            if items>MAX_PROOF_ITEMS:raise ValueError('GG_CARRIER_PROOF_LIMIT')
            for key,child in current.items():
                if key.strip().casefold().replace('-','_') in PRIVATE_PROOF_FIELDS:
                    raise ValueError('GG_CARRIER_PROOF_PRIVATE_FIELDS')
                pending.append((child,depth+1))
        elif type(current) is list:
            items+=len(current)
            if items>MAX_PROOF_ITEMS:raise ValueError('GG_CARRIER_PROOF_LIMIT')
            pending.extend((child,depth+1) for child in current)


def _authenticate(kind,raw,pin):
    if type(raw) is not bytes or not 1<=len(raw)<=RAW_CAPS[kind]:raise ValueError('GG_CARRIER_RAW_SIZE')
    if kind==PAYMENT_ORIGINAL:
        payment_wire.decode_payment_document(raw,pin)
        return 'ACCOUNT_SIGNATURE'
    if kind==OPERATION_AUTHORIZATION:
        operations.decode_authorization(raw,pin)
        return 'ACCOUNT_AUTHORIZATION'
    proof=_proof_value(raw)
    _assert_public_proof(proof)
    if (type(proof) is not dict or not protocol.BASE<=set(proof)
            or set(proof)-protocol.BASE-PROOF_EXTENSIONS or proof['schema']!='gg.consensus.proof.v1'
            or proof['genesis_hash']!=pin['genesis_hash'] or pack(proof['genesis'])!=pack(pin['genesis'])
            or type(proof['state']) is not dict or type(proof['signed_header']) is not dict):
        raise ValueError('GG_CARRIER_PROOF_STRUCTURE')
    for key in PROOF_EXTENSIONS&set(proof):
        if type(proof[key]) is not (list if key=='committee_transitions' else dict):
            raise ValueError('GG_CARRIER_PROOF_STRUCTURE')
    # BASE plus the extension allowlist excludes committee_trust_path and ALL
    # top-level expected_* keys. A later owned verifier supplies selectors.
    return 'UNVERIFIED'


def encode_document(kind,raw,pin):
    """Wrap exact original/public bytes after bounded local authentication."""
    kind=_kind(kind)
    if type(raw) is not bytes or not 1<=len(raw)<=RAW_CAPS[kind]:raise ValueError('GG_CARRIER_RAW_SIZE')
    pin=_pin(pin);_authenticate(kind,raw,pin)
    return ENVELOPE.pack(b'GGTC',kind,bytes.fromhex(pin['genesis_hash']),len(raw),hashlib.sha256(raw).digest())+raw


def _decode_document(envelope,pin):
    if type(envelope) is not bytes or not ENVELOPE.size<len(envelope)<=MAX_ENVELOPE:
        raise ValueError('GG_CARRIER_ENVELOPE_SIZE')
    magic,kind,anchor,size,digest=ENVELOPE.unpack_from(envelope)
    kind=_kind(kind)
    if magic!=b'GGTC' or size!=len(envelope)-ENVELOPE.size or not 1<=size<=RAW_CAPS[kind]:
        raise ValueError('GG_CARRIER_ENVELOPE')
    if anchor!=bytes.fromhex(pin['genesis_hash']):raise ValueError('GG_CARRIER_GENESIS')
    raw=envelope[ENVELOPE.size:]
    if hashlib.sha256(raw).digest()!=digest:raise ValueError('GG_CARRIER_DIGEST')
    authentication=_authenticate(kind,raw,pin)
    return {'schema':SCHEMA,'state':'REASSEMBLED','kind':next(name for name,value in KINDS.items() if value==kind),
        'genesis_hash':pin['genesis_hash'],'document_hash':digest.hex(),'raw':raw,
        'authentication':authentication,'proof_verified':False,'execution_asserted':False}


def decode_document(envelope,pin):
    """REASSEMBLED never asserts SDK proof verification or execution."""
    if type(envelope) is not bytes or not ENVELOPE.size<len(envelope)<=MAX_ENVELOPE:
        raise ValueError('GG_CARRIER_ENVELOPE_SIZE')
    return _decode_document(envelope,_pin(pin))


def _packet(packet):
    if type(packet) is not bytes or not framing.HEADER.size<len(packet)<=512 or packet[:3]!=b'GG2':
        raise ValueError('GG_CARRIER_FRAME')
    return packet


def frame_to_text(packet):
    """One canonical ASCII line; default 96-byte packet yields 132 chars."""
    return 'GG2:'+base64.b64encode(_packet(packet)).decode('ascii')


def frame_from_text(line):
    if type(line) is not str or not 4<len(line)<=MAX_TEXT_FRAME or not line.startswith('GG2:'):
        raise ValueError('GG_CARRIER_TEXT_FRAME')
    try:
        packet=base64.b64decode(line[4:],validate=True)
    except (ValueError,binascii.Error):raise ValueError('GG_CARRIER_TEXT_FRAME') from None
    _packet(packet)
    if frame_to_text(packet)!=line:raise ValueError('GG_CARRIER_TEXT_FRAME')
    return packet


def encode_frames(kind,raw,pin,*,mtu=96,expires=None,now=None,text=False):
    if type(text) is not bool:raise ValueError('GG_CARRIER_FORMAT')
    envelope=encode_document(kind,raw,pin)
    packets=framing.fragment(envelope,mtu,expires,now,profile='GG2')
    return [frame_to_text(packet) for packet in packets] if text else packets


class CarrierReceiver:
    """Bounded in-memory GG2 receiver. Its duplicate cache is not a journal.

    Replay after expiry/restart can reassemble again and still cannot execute.
    The later explicit gateway must enforce durable once-only admission.
    """
    def __init__(self,pin,*,clock=time.time,bytes_per_minute=4194304,storage_bytes=1048576,max_messages=4):
        self._pin=_pin(pin)
        self._receiver=framing.Receiver(bytes_per_minute,storage_bytes,max_messages,clock,profile='GG2')

    def receive(self,peer,frame):
        try:packet=frame_from_text(frame) if type(frame) is str else _packet(frame)
        except ValueError:return {'state':'INVALID_FRAME','execution_asserted':False}
        result=self._receiver.receive(peer,packet)
        if result['state']=='DELIVERED':
            try:return _decode_document(result['data'],self._pin)
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
                return {'state':'INVALID_DOCUMENT','execution_asserted':False}
        result=dict(result,execution_asserted=False)
        if result['state']=='PARTIAL':result.update(state='INCOMPLETE',reason='MISSING_FRAGMENTS')
        return result

    def snapshot(self):
        return dict(self._receiver.snapshot(),profile='GG2',execution_asserted=False)


def reassemble_frames(frames,pin,*,peer='carrier',clock=time.time):
    """Decode one bounded frame batch; loss/expiry cannot become execution."""
    if isinstance(frames,(str,bytes,bytearray)):raise ValueError('GG_CARRIER_FRAME_BATCH')
    receiver=CarrierReceiver(pin,clock=clock);complete=None;last=None;count=0
    for frame in frames:
        count+=1
        if count>MAX_INPUT_FRAMES:raise ValueError('GG_CARRIER_INPUT_FRAME_LIMIT')
        last=receiver.receive(peer,frame)
        if last['state']=='REASSEMBLED':
            if complete is not None:raise ValueError('GG_CARRIER_MULTIPLE_DOCUMENTS')
            complete=last
        elif last['state'] not in ('INCOMPLETE','DUPLICATE'):
            return last
    snapshot=receiver.snapshot()
    if complete is not None:
        if snapshot['queued']:raise ValueError('GG_CARRIER_MULTIPLE_DOCUMENTS')
        return complete
    return {'state':'INCOMPLETE','reason':'EXPIRED' if snapshot['expired'] else 'MISSING_FRAGMENTS',
        'frames_received':count,'queued':snapshot['queued'],'execution_asserted':False}


decode_frames=reassemble_frames


def kiss_encode(packet,*,port=0):
    """Pure KISS data framing only, not AX.25 addressing or a TNC driver."""
    _packet(packet)
    if type(port) is not int or not 0<=port<=15:raise ValueError('GG_CARRIER_KISS_PORT')
    raw=bytes([port<<4])+packet
    return b'\xc0'+raw.replace(b'\xdb',b'\xdb\xdd').replace(b'\xc0',b'\xdb\xdc')+b'\xc0'


def kiss_decode(frame,*,expected_port=0):
    if type(expected_port) is not int or not 0<=expected_port<=15:raise ValueError('GG_CARRIER_KISS_PORT')
    if type(frame) is not bytes or not 3<=len(frame)<=1028 or frame[:1]!=b'\xc0' or frame[-1:]!=b'\xc0':
        raise ValueError('GG_CARRIER_KISS_FRAME')
    decoded=bytearray();offset=1
    while offset<len(frame)-1:
        value=frame[offset];offset+=1
        if value==0xc0:raise ValueError('GG_CARRIER_KISS_FRAME')
        if value==0xdb:
            if offset>=len(frame)-1 or frame[offset] not in (0xdc,0xdd):raise ValueError('GG_CARRIER_KISS_FRAME')
            value=0xc0 if frame[offset]==0xdc else 0xdb;offset+=1
        decoded.append(value)
        if len(decoded)>513:raise ValueError('GG_CARRIER_KISS_FRAME')
    if not decoded or decoded[0]!=expected_port<<4:raise ValueError('GG_CARRIER_KISS_COMMAND')
    return _packet(bytes(decoded[1:]))
