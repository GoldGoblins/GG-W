"""Bounded canonical monetary DAG wire and independently verified signing input.

No key generation, activation, wallet access, durable journal or network at import.
Producing a signature here does not by itself supply anti-equivocation storage.
The owned producer journal must retain the exact original before transmission.
"""
import base64
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import re
import struct
import time

from backend.gg_ed25519 import GROUP_ORDER,Keypair,require_public_key,verify_signature
from backend.gg_dag_json import preflight_lan_block
from backend.gg_node_store import _decode_unique_json,unpack
from backend.gg_parallel_dag import pack
from backend import gg_financial_dag as financial

MAX_PAYMENTS=50000
MAX_RAW=32*1024*1024
MAX_BATCH=48*1024*1024
HASH=re.compile(r'[0-9a-f]{64}')
SIGNATURE=re.compile(r'[0-9a-f]{128}')
DOMAIN=financial.DOMAIN
PAYMENT_DOCUMENT='gg.financial.signed-payments.v1'
_PAYMENT_DOCUMENT_SUFFIX=b'],"schema":'+pack(PAYMENT_DOCUMENT)+b'}'
OWN_PREFIX='gg.financial.own-prefix.v1'
MAX_OWN_PIPELINE=8
MAX_PIPELINE_RAW=(MAX_RAW-4096)*3//4
_INPUT_TOKEN=object()
_PAYMENT_OFFSET=struct.Struct('<I')
_PAYMENT_FIELDS=frozenset(('amount_atomic','chain_id','genesis_hash','nonce','recipient','sender','version'))
_PUBLIC_PAYMENT_FIELDS=_PAYMENT_FIELDS|{'max_fee_atomic'}


def _payment_document_prefix(anchor):
    return b'{"genesis_hash":'+pack(anchor)+b',"payments":['


def work_submission_staging_bytes(work_bytes):
    """Base64 representation plus the existing envelope reservation."""
    return 1024+4*((work_bytes+2)//3)


@dataclass(frozen=True,slots=True,repr=False)
class _IndexedPaymentRows:
    document: bytes
    offsets: bytes
    start: int
    end: int

    def __len__(self):
        return self.end-self.start

    def __getitem__(self,key):
        start,end,step=key.indices(len(self))
        if step!=1:raise ValueError('GG_FINANCIAL_INPUT_RANGE')
        return _IndexedPaymentRows(self.document,self.offsets,self.start+start,self.start+max(start,end))

    def __iter__(self):
        width=_PAYMENT_OFFSET.size
        start=_PAYMENT_OFFSET.unpack_from(self.offsets,self.start*width)[0]
        for index in range(self.start+1,self.end+1):
            end=_PAYMENT_OFFSET.unpack_from(self.offsets,index*width)[0]
            yield self.document[start:end-1]  # Exclude the comma or closing bracket.
            start=end


class _AuthenticatedPayments:
    """Immutable local account-authentication result, never a network proof.

    It contains original canonical public envelope bytes. Funds/nonce outcomes
    and selection are deliberately absent; native SDK admission rechecks all
    account signatures independently. JSON cannot construct this local object.
    """
    __slots__=('_anchor','_genesis','_raws')
    def __init__(self,anchor,genesis,raws,*,token=None):
        if token is not _INPUT_TOKEN:raise ValueError('GG_FINANCIAL_LOCAL_AUTHENTICATION_REQUIRED')
        object.__setattr__(self,'_anchor',anchor);object.__setattr__(self,'_genesis',genesis)
        object.__setattr__(self,'_raws',raws if type(raws) is _IndexedPaymentRows else tuple(raws))
    def __setattr__(self,name,value):raise AttributeError('immutable account-signed inputs')
    def __len__(self):return len(self._raws)
    def __deepcopy__(self,memo):return self
    def __repr__(self):return '<AuthenticatedPayments count='+str(len(self))+'>'
    def encoded_lengths(self):
        """Lengths of the exact authenticated envelopes, in signed order."""
        return map(len,self._raws)
    def rows(self,start=0,end=None):
        end=len(self) if end is None else end
        if type(start) is not int or type(end) is not int or not 0<=start<=end<=len(self):raise ValueError('GG_FINANCIAL_INPUT_RANGE')
        return [unpack(raw) for raw in self._raws[start:end]]
    def suffix(self,start):
        if type(start) is not int or not 0<=start<len(self):raise ValueError('GG_FINANCIAL_INPUT_RANGE')
        return _AuthenticatedPayments(self._anchor,self._genesis,self._raws[start:],token=_INPUT_TOKEN)

    def segment(self,start,end):
        if type(start) is not int or type(end) is not int or not 0<=start<end<=len(self):raise ValueError('GG_FINANCIAL_INPUT_RANGE')
        return _AuthenticatedPayments(self._anchor,self._genesis,self._raws[start:end],token=_INPUT_TOKEN)


class _VerifiedPaymentDocument:
    """In-memory signature verification bound to one exact document and genesis."""
    __slots__=('_binding','_offsets')

    def __init__(self,raw,values,*,token):
        if token is not _INPUT_TOKEN:raise ValueError('GG_FINANCIAL_LOCAL_AUTHENTICATION_REQUIRED')
        prefix=_payment_document_prefix(values._anchor)
        if not raw.startswith(prefix):raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_CHANGED')
        offsets=[len(prefix)]
        for encoded in values._raws:
            start=offsets[-1]
            if not raw.startswith(encoded,start):raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_CHANGED')
            offsets.append(start+len(encoded)+1)
        if raw[offsets[-1]-1:]!=_PAYMENT_DOCUMENT_SUFFIX:
            raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_CHANGED')
        # Keep offsets only. A restore must supply and hash the whole original.
        object.__setattr__(self,'_offsets',struct.pack(f'<{len(offsets)}I',*offsets))
        object.__setattr__(self,'_binding',(values._anchor,values._genesis,hashlib.sha256(raw).digest()))

    def __setattr__(self,name,value):raise AttributeError('immutable payment document verification')

    def _indexed_start(self, anchor, digest, offset, total):
        count = len(self._offsets) // _PAYMENT_OFFSET.size - 1
        if (anchor != self._binding[0] or digest != self._binding[2]
                or total != count or not 0 <= offset < count):
            return None
        return _PAYMENT_OFFSET.unpack_from(self._offsets, offset * _PAYMENT_OFFSET.size)[0]

    def restore(self,raw,trust):
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RAW:raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_SIZE')
        anchor=trust['genesis_hash'];genesis=hashlib.sha256(pack(trust['genesis'])).digest()
        if (anchor,genesis,hashlib.sha256(raw).digest())!=self._binding:
            raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_CHANGED')
        count=len(self._offsets)//_PAYMENT_OFFSET.size-1
        rows=_IndexedPaymentRows(raw,self._offsets,0,count)
        return _AuthenticatedPayments(anchor,genesis,rows,token=_INPUT_TOKEN)

    def signed_suffix(self,raw,trust,start):
        values=self.restore(raw,trust)
        if not 0<=start<len(values):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        if start==0:return raw
        first=_PAYMENT_OFFSET.unpack_from(self._offsets)[0]
        offset=_PAYMENT_OFFSET.unpack_from(self._offsets,start*_PAYMENT_OFFSET.size)[0]
        return raw[:first]+raw[offset:]


def counter(value,*,positive=False,maximum=financial.MAX_COUNTER):
    if (type(value) is not str or not re.fullmatch(r'0|[1-9][0-9]{0,19}',value)
            or not int(positive)<=int(value)<=maximum):raise ValueError('GG_FINANCIAL_COUNTER')
    return int(value)


def intent_id(raw):
    return hashlib.sha256(DOMAIN+b'INTENT\0'+raw).hexdigest()


def _payment_rules(genesis):
    schema=genesis['schema']
    public=schema=='gg.native.genesis.v7'
    reserved=financial.reserved_account_keys(genesis) if schema in ('gg.native.genesis.v6','gg.native.genesis.v7') else None
    accounts=genesis['accounts'] if reserved is None else None
    maximum=int(genesis['protocol']['economics']['max_supply_atomic']) if public else 10**12
    return genesis['chain_id'],public,accounts,reserved,maximum


def _payment_body_wire(body,anchor,rules,*,decoded=False):
    chain_id,public,accounts,reserved,maximum=rules
    fields=_PUBLIC_PAYMENT_FIELDS if public else _PAYMENT_FIELDS
    if (not isinstance(body,dict) or (body.keys() if decoded else set(body))!=fields
            or type(body['version']) is not int or body['version']!=(2 if public else 1) or body['chain_id']!=chain_id or body['genesis_hash']!=anchor
            or not public and (type(body['nonce']) is not int or not 0<=body['nonce']<=2**64-1) or body['sender']==body['recipient']):raise ValueError()
    if public:
        counter(body['nonce'],maximum=2**64-1);counter(body['max_fee_atomic'],maximum=2**64-1)
    if reserved is not None:
        for name in ('sender','recipient'):
            if financial.account_address(body[name]) in reserved:raise ValueError()
    elif body['sender'] not in accounts or body['recipient'] not in accounts:raise ValueError()
    counter(body['amount_atomic'],positive=True,maximum=maximum)
    return pack(body)


def _encoded_payment(body_wire, signature):
    return b'{"body":'+body_wire+b',"signature":"'+signature.encode('ascii')+b'"}'


def _verify_payment(payment,anchor,rules,*,decoded=False,document=None,offset=0):
    if not isinstance(payment,dict) or set(payment)!={'body','signature'}:raise ValueError()
    body=payment['body'];signature=payment['signature']
    if type(signature) is not str or not SIGNATURE.fullmatch(signature):raise ValueError()
    body_wire=_payment_body_wire(body,anchor,rules,decoded=decoded)
    if decoded:
        # The strict decoder provided plain objects with exactly these two
        # fields. Lowercase hex needs no escaping in the canonical envelope.
        raw=_encoded_payment(body_wire,signature)
    else:
        raw=pack(payment)
    if len(raw)>2048 or (document is not None and not document.startswith(raw,offset)):raise ValueError()
    verify_signature(bytes.fromhex(body['sender']),body_wire,bytes.fromhex(signature))
    return raw


def check_payment(payment,genesis,anchor):
    """Account authentication only; current nonce/funds are SDK-order outcomes."""
    try:
        _verify_payment(payment,anchor,_payment_rules(genesis))
        return deepcopy(payment)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):raise ValueError('GG_FINANCIAL_PAYMENT_INVALID') from None


def authenticate_payments(payments,trust,*,check=lambda:None):
    """Check account authority before obtaining a short-lived creator context."""
    if type(payments) is _AuthenticatedPayments:
        if payments._anchor!=trust['genesis_hash'] or payments._genesis!=hashlib.sha256(pack(trust['genesis'])).digest():raise ValueError('GG_FINANCIAL_INPUT_ANCHOR')
        check();return payments
    if not isinstance(payments,(list,tuple)) or not 1<=len(payments)<=MAX_PAYMENTS:raise ValueError('GG_FINANCIAL_PAYMENT_COUNT')
    genesis=trust['genesis']
    anchor=trust['genesis_hash']
    try:
        genesis=deepcopy(genesis)
        rules=_payment_rules(genesis)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise ValueError('GG_FINANCIAL_PAYMENT_INVALID') from None
    raws=[];size=0
    for payment in payments:
        check()
        try:
            # The verifier already returns canonical, immutable envelope bytes.
            plain=type(payment) is dict and type(payment.get('body')) is dict
            raw=_verify_payment(payment,anchor,rules,decoded=plain)
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
            raise ValueError('GG_FINANCIAL_PAYMENT_INVALID') from None
        size+=len(raw)
        if size>MAX_RAW:raise ValueError('GG_FINANCIAL_BLOCK_LIMIT')
        raws.append(raw)
    return _AuthenticatedPayments(anchor,hashlib.sha256(pack(genesis)).digest(),raws,token=_INPUT_TOKEN)


def decode_payment_document(raw,trust,*,authenticated=False,check=lambda:None,progress=None):
    """Bounded canonical public input; this reads no private account key.

    Every original account signature is checked before an owned producer can
    retain or transmit it. Nonce/funds outcomes still belong to SDK execution.
    """
    payments,checked=_decode_payment_document(raw,trust,authenticated=authenticated,check=check,progress=progress)
    return checked if authenticated else payments


def _decode_payment_document(raw,trust,*,authenticated,check,progress):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RAW:raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_SIZE')
    try:
        # Use one policy for the entire document, including when the caller
        # runs a cancellation check between rows.
        genesis=deepcopy(trust['genesis'])
        anchor=trust['genesis_hash']
        public=genesis['schema']=='gg.native.genesis.v7'
        preflight_lan_block(raw,MAX_PAYMENTS,payment_fee_field=public)
        prefix=_payment_document_prefix(anchor)
        if not raw.startswith(prefix) or not raw.endswith(_PAYMENT_DOCUMENT_SUFFIX):raise ValueError()
        value=_decode_unique_json(raw)
        if (not isinstance(value,dict) or set(value)!={'schema','genesis_hash','payments'} or value['schema']!=PAYMENT_DOCUMENT
                or value['genesis_hash']!=anchor or not isinstance(value['payments'],list)
                or not 1<=len(value['payments'])<=MAX_PAYMENTS):raise ValueError()
        rules=_payment_rules(genesis)
        digest=hashlib.sha256(pack(genesis)).digest() if authenticated else None
        payments=value['payments']
        originals=[]
        total=len(payments)
        offset=len(prefix)
        end=len(raw)-len(_PAYMENT_DOCUMENT_SUFFIX)
        if progress is not None:progress(0,total)
        for index,payment in enumerate(payments,1):
            check()
            # Compare the bytes used to verify each signature in place. The
            # exact document framing and separators complete the wire check.
            original=_verify_payment(payment,anchor,rules,decoded=True,document=raw,offset=offset)
            offset+=len(original)
            if index<total:
                if not raw.startswith(b',',offset):raise ValueError()
                offset+=1
            elif offset!=end:raise ValueError()
            if authenticated:originals.append(original)
            if progress is not None and (index%64==0 or index==total):progress(index,total)
        if authenticated:
            return payments,_AuthenticatedPayments(anchor,digest,originals,token=_INPUT_TOKEN)
        return payments,None
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_INVALID') from None


def _verify_payment_document_for_reuse(raw,trust,*,check=lambda:None,progress=None,check_rows=None):
    """Allow local journal checks on authenticated rows before retaining offsets."""
    rows,values=_decode_payment_document(raw,trust,authenticated=True,check=check,progress=progress)
    if check_rows is not None:check_rows(rows)
    del rows
    return values,_VerifiedPaymentDocument(raw,values,token=_INPUT_TOKEN)


def _sign_payment_document(key, bodies, trust):
    """Build a canonical document and local provenance from the same signing call."""
    if type(key) is not Keypair:
        raise ValueError('GG_FINANCIAL_PAYMENT_INVALID')
    public = key.pubkey()
    require_public_key(public)
    sender = public.hex()
    genesis, anchor = trust['genesis'], trust['genesis_hash']
    rules = _payment_rules(genesis)
    prefix = _payment_document_prefix(anchor)
    suffix = _PAYMENT_DOCUMENT_SUFFIX
    identity = b'\x01' + bytes(31)
    size = len(prefix) + len(suffix)
    rows = []
    for body in bodies:
        if body.get('sender') != sender:
            raise ValueError('GG_FINANCIAL_PAYMENT_INVALID')
        body_wire = _payment_body_wire(body, anchor, rules)
        # The owned signer computes R from the Ed25519 base point. Enforce
        # the admission profile's additional nonidentity and scalar rules.
        signature = key.sign_message(body_wire)
        if (type(signature) is not bytes or len(signature) != 64
                or signature[:32] == identity or int.from_bytes(signature[32:], 'little') >= GROUP_ORDER):
            raise ValueError('GG_FINANCIAL_PAYMENT_INVALID')
        encoded = _encoded_payment(body_wire, signature.hex())
        size += len(encoded) + bool(rows)
        if len(encoded) > 2048 or size > MAX_RAW or len(rows) >= MAX_PAYMENTS:
            raise ValueError('GG_ACCOUNT_DOCUMENT_LIMIT')
        rows.append(encoded)
    if not rows:
        raise ValueError('GG_ACCOUNT_PAYMENT_COUNT')
    raw = prefix + b','.join(rows) + suffix
    values = _AuthenticatedPayments(anchor, hashlib.sha256(pack(genesis)).digest(), rows, token=_INPUT_TOKEN)
    return raw, _VerifiedPaymentDocument(raw, values, token=_INPUT_TOKEN)


def _matches_verified_payment_slice(raw,anchor,offset,total,payments,*,index=None,digest=None):
    """Compare a slice of an already authenticated canonical payment document."""
    prefix=b'{"genesis_hash":'+pack(anchor)+b',"payments":['
    if not raw.startswith(prefix):return False
    # An index is usable only for the digest of the exact stored bytes that
    # the account just hashed and matched to its signed submission row.
    position = index._indexed_start(anchor, digest, offset, total) if index is not None else None
    if position is None:
        position = len(prefix)
        # Checked envelopes contain this boundary only between payments.
        for _ in range(offset):
            boundary=raw.find(b'},{"body":{',position)
            if boundary<0:return False
            position=boundary+2
    if type(payments) is _AuthenticatedPayments:
        supplied=payments._raws
    else:
        supplied=(pack(payment) if type(payment) is dict else b'' for payment in payments)
    for index,encoded in enumerate(supplied,offset+1):
        if not encoded or not raw.startswith(encoded,position):return False
        position+=len(encoded)
        if not raw.startswith(b']' if index==total else b',',position):return False
        position+=1
    return True


def payment_root(payments,*,encode=pack):
    domain=DOMAIN+b'DAG-PAYMENT-TREE\0'
    leaf_domain=domain+b'L\0'
    parent_domain=domain+b'N\0'
    level=[hashlib.sha256(leaf_domain+encode(payment)).digest() for payment in payments]
    if not level:
        level=[hashlib.sha256(domain+b'EMPTY\0').digest()]
    while len(level)>1:
        if len(level)%2:
            level.append(level[-1])
        level=[hashlib.sha256(parent_domain+left+right).digest()
               for left,right in zip(level[::2],level[1::2])]
    root=level[0]
    return hashlib.sha256(DOMAIN+b'DAG-PAYMENT-ROOT\0'+struct.pack('>Q',len(payments))+root).hexdigest()


def _authenticated_payment_payload(payments):
    """Use the same authenticated originals for the commitment and core body."""
    if payments is not None and type(payments) is not _AuthenticatedPayments:
        raise ValueError('GG_FINANCIAL_LOCAL_AUTHENTICATION_REQUIRED')
    originals=tuple(payments._raws) if payments is not None else ()
    return payment_root(originals,encode=lambda raw:raw),b'['+b','.join(originals)+b']'


def decode_block(raw,source,anchor,epoch,*,allow_previous_epoch=False):
    """Authenticate producer and payload commitment, not payment execution.

    The native CheckTx/SDK path still verifies EVERY payment account signature
    and computes actual nonce/funds outcomes. No decoded 'verified' flag exists.
    """
    try:
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RAW:raise ValueError()
        preflight_lan_block(raw,MAX_PAYMENTS);block=unpack(raw)
        if not isinstance(block,dict) or set(block)!={'body','signature'}:raise ValueError()
        body=block['body']
        origin=counter(body['epoch'],positive=True)
        valid_epoch=origin==epoch or allow_previous_epoch and source['schema'] in financial.LINEAGE_SOURCE_SCHEMAS and origin<epoch
        if (not isinstance(body,dict) or set(body)!={'created_at_ns','epoch','genesis_hash','parents','payment_root','payments','producer_index','rank','schema','sequence','source_hash'}
                or body['schema']!='gg.financial-dag.block.v1' or body['genesis_hash']!=anchor or body['source_hash']!=financial.source_hash(source)
                or not valid_epoch or type(body['producer_index']) is not int or body['producer_index'] not in source['allowed_producers']
                or not isinstance(body['payments'],list) or len(body['payments'])>MAX_PAYMENTS or not isinstance(body['parents'],list)
                or not 1<=len(body['parents'])<=7 or any(type(parent) is not str or not HASH.fullmatch(parent) for parent in body['parents'])
                or body['parents']!=sorted(set(body['parents']))):raise ValueError()
        sequence=counter(body['sequence'],positive=True);rank=counter(body['rank'],positive=True)
        created=counter(body['created_at_ns'],positive=True,maximum=financial.MAX_COUNTER-5_000_000_000)
        if (created<int(source['started_at_ns']) or body['payment_root']!=payment_root(body['payments'])
                or type(block['signature']) is not str or not SIGNATURE.fullmatch(block['signature'])):raise ValueError()
        verify_signature(bytes.fromhex(source['producers'][body['producer_index']]),DOMAIN+b'DAG-BLOCK-SIGN\0'+pack(body),bytes.fromhex(block['signature']))
        return {'hash':hashlib.sha256(DOMAIN+b'DAG-BLOCK\0'+raw).hexdigest(),'producer_index':body['producer_index'],
                'sequence':sequence,'rank':rank,'payments':len(body['payments']),'body':body}
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):raise ValueError('GG_FINANCIAL_BLOCK_INVALID') from None


def _signed_block(context_packet,trust,signer,payments,*,created_at_ns=None,binary=None,stamp=None):
    """Private journal primitive: certify context and payments before signing."""
    financial.verify_producer(context_packet,trust,binary=binary,stamp=stamp)
    source=trust['genesis']['financial_dag'];proof=context_packet['financial_producer'];index=proof['producer_index']
    if not isinstance(signer,Keypair) or signer.pubkey().hex()!=source['producers'][index]:raise ValueError('GG_FINANCIAL_PRODUCER_KEY')
    owned=authenticate_payments(payments,trust).rows()
    created=time.time_ns() if created_at_ns is None else created_at_ns
    if type(created) is not int or not int(source['started_at_ns'])<=created<=financial.MAX_COUNTER-5_000_000_000:raise ValueError('GG_FINANCIAL_BLOCK_TIME')
    return _context_block_wire(proof,trust,signer,owned,created)


def _context_block_wire(proof,trust,signer,owned,created):
    """Private primitive, called after real SDK context and key validation."""
    source=trust['genesis']['financial_dag'];index=proof['producer_index']
    body={'created_at_ns':str(created),'epoch':proof['epoch'],'genesis_hash':trust['genesis_hash'],'parents':[proof['parent']],
          'payment_root':payment_root(owned),'payments':owned,'producer_index':index,'rank':str(counter(proof['parent_rank'])+1),
          'schema':'gg.financial-dag.block.v1','sequence':proof['sequence'],'source_hash':financial.source_hash(source)}
    raw=pack({'body':body,'signature':signer.sign_message(DOMAIN+b'DAG-BLOCK-SIGN\0'+pack(body)).hex()})
    if len(raw)>MAX_RAW:raise ValueError('GG_FINANCIAL_BLOCK_LIMIT')
    return raw


def _signed_chain(context_packet,trust,signer,payments,transactions_per_block,*,prefix=(),created_at_ns=None,binary=None,stamp=None,check=lambda:None):
    """Create a bounded own chain from one actual certified creator context.

    Extensions refer to actual originals created in this call, not invented SDK
    certificates. The owned journal must commit ALL returned wires atomically
    before any one of them can be exposed to transport.
    """
    financial.verify_producer(context_packet,trust,binary=binary,stamp=stamp);check()
    source=trust['genesis']['financial_dag'];proof=deepcopy(context_packet['financial_producer']);index=proof['producer_index']
    if not isinstance(signer,Keypair) or signer.pubkey().hex()!=source['producers'][index]:raise ValueError('GG_FINANCIAL_PRODUCER_KEY')
    values=authenticate_payments(payments,trust,check=check)
    if (type(transactions_per_block) is not int or not 1<=transactions_per_block<=MAX_PAYMENTS or not isinstance(prefix,(tuple,list))
            or len(prefix)+(len(values)+transactions_per_block-1)//transactions_per_block>MAX_OWN_PIPELINE):raise ValueError('GG_FINANCIAL_PIPELINE_LIMIT')
    blocks=len(prefix)+(len(values)+transactions_per_block-1)//transactions_per_block
    if (counter(proof['sequence'],positive=True)+blocks-1>financial.MAX_COUNTER
            or counter(proof['parent_rank'])+blocks>financial.MAX_COUNTER):raise ValueError('GG_FINANCIAL_PIPELINE_COUNTER')
    created=time.time_ns() if created_at_ns is None else created_at_ns
    if type(created) is not int or not int(source['started_at_ns'])<=created<=financial.MAX_COUNTER-5_000_000_000:raise ValueError('GG_FINANCIAL_BLOCK_TIME')
    raws=[];total=0
    for raw in prefix:
        check();record=decode_block(raw,source,trust['genesis_hash'],counter(proof['epoch'],positive=True),allow_previous_epoch=True);body=record['body']
        if (record['producer_index']!=index or record['sequence']!=counter(proof['sequence'],positive=True)
                or body['parents']!=[proof['parent']] or record['rank']!=counter(proof['parent_rank'])+1 or record['payments']==0):
            raise ValueError('GG_FINANCIAL_OWN_PREFIX_INVALID')
        total+=len(raw)
        if total>MAX_PIPELINE_RAW:raise ValueError('GG_FINANCIAL_PIPELINE_LIMIT')
        proof.update(parent=record['hash'],parent_rank=str(record['rank']),sequence=str(record['sequence']+1))
    for start in range(0,len(values),transactions_per_block):
        check()
        if counter(proof['sequence'],positive=True)>financial.MAX_COUNTER or counter(proof['parent_rank'])>=financial.MAX_COUNTER:
            raise ValueError('GG_FINANCIAL_PIPELINE_COUNTER')
        raw=_context_block_wire(proof,trust,signer,values.rows(start,min(len(values),start+transactions_per_block)),created)
        total+=len(raw)
        if total>MAX_PIPELINE_RAW:raise ValueError('GG_FINANCIAL_PIPELINE_LIMIT')
        raws.append(raw)
        proof.update(parent=hashlib.sha256(DOMAIN+b'DAG-BLOCK\0'+raw).hexdigest(),
            parent_rank=str(counter(proof['parent_rank'])+1),sequence=str(counter(proof['sequence'],positive=True)+1))
    check();return raws


def batch(packet,raws):
    """Build a candidate from a controller-verified core packet, no selection claim."""
    if (not isinstance(raws,(list,tuple)) or not 1<=len(raws)<=128 or any(not isinstance(raw,bytes) or not raw for raw in raws)
            or sum(map(len,raws))>MAX_RAW):raise ValueError('GG_FINANCIAL_BATCH_LIMIT')
    source=packet['genesis']['financial_dag'];value=packet['state']['financial_dag']
    records=[decode_block(raw,source,packet['genesis_hash'],counter(value['epoch'],positive=True),allow_previous_epoch=True) for raw in raws]
    if any(record['payments']==0 for record in records):raise ValueError('GG_FINANCIAL_EMPTY_PRODUCTION')
    if len({record['hash'] for record in records})!=len(records):raise ValueError('GG_FINANCIAL_DUPLICATE_BLOCK')
    ordered=sorted(zip(records,raws),key=lambda pair:(pair[0]['rank'],pair[0]['hash']))
    checkpoint=counter(value['checkpoint'])
    if checkpoint==financial.MAX_COUNTER:raise ValueError('GG_FINANCIAL_CHECKPOINT_EXHAUSTED')
    previous=hashlib.sha256(DOMAIN+b'DAG-COMMITMENT\0'+pack(value)).hexdigest()
    raw=pack({'blocks':[base64.b64encode(wire).decode('ascii') for _,wire in ordered],'genesis_hash':packet['genesis_hash'],
              'previous':previous,'schema':'gg.financial-dag.batch.v1','sequence':str(checkpoint+1),'source_hash':financial.source_hash(source)})
    if len(raw)>MAX_BATCH:raise ValueError('GG_FINANCIAL_BATCH_LIMIT')
    return raw,[record for record,_ in ordered]


def encode_own_prefix(trust,raws):
    """Authenticated transport container, never an SDK selection assertion."""
    if (not isinstance(raws,(list,tuple)) or not 1<=len(raws)<=MAX_OWN_PIPELINE
            or any(not isinstance(raw,bytes) or not raw for raw in raws) or sum(map(len,raws))>MAX_PIPELINE_RAW):
        raise ValueError('GG_FINANCIAL_PIPELINE_LIMIT')
    first=unpack(raws[0])['body'];epoch=counter(first['epoch'],positive=True);index=first['producer_index']
    if trust['genesis']['financial_dag']['schema'] in financial.LINEAGE_SOURCE_SCHEMAS:
        epoch=max(counter(unpack(raw)['body']['epoch'],positive=True) for raw in raws)
    value={'schema':OWN_PREFIX,'genesis_hash':trust['genesis_hash'],'source_hash':financial.source_hash(trust['genesis']['financial_dag']),
        'epoch':str(epoch),'producer_index':index,'blocks':[base64.b64encode(raw).decode('ascii') for raw in raws]}
    encoded=pack(value)
    # Use the exact same strict container/lineage checks as its receiver.
    decode_own_prefix(encoded,trust)
    return encoded


def decode_own_prefix(raw,trust):
    try:
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RAW:raise ValueError()
        preflight_lan_block(raw,MAX_OWN_PIPELINE);value=unpack(raw)
        source=trust['genesis']['financial_dag']
        if (not isinstance(value,dict) or set(value)!={'schema','genesis_hash','source_hash','epoch','producer_index','blocks'}
                or value['schema']!=OWN_PREFIX or value['genesis_hash']!=trust['genesis_hash'] or value['source_hash']!=financial.source_hash(source)
                or type(value['producer_index']) is not int or not 0<=value['producer_index']<6
                or not isinstance(value['blocks'],list) or not 1<=len(value['blocks'])<=MAX_OWN_PIPELINE):raise ValueError()
        epoch=counter(value['epoch'],positive=True);remaining=MAX_PIPELINE_RAW;previous=None;raws=[];maximum_origin=0
        for encoded in value['blocks']:
            if type(encoded) is not str or len(encoded)>(remaining+2)//3*4:raise ValueError()
            original=base64.b64decode(encoded,validate=True)
            if len(original)>remaining or base64.b64encode(original).decode('ascii')!=encoded:raise ValueError()
            remaining-=len(original);record=decode_block(original,source,trust['genesis_hash'],epoch,allow_previous_epoch=True)
            maximum_origin=max(maximum_origin,counter(record['body']['epoch'],positive=True))
            if record['producer_index']!=value['producer_index'] or record['payments']==0:raise ValueError()
            if previous is not None and (record['sequence']!=previous['sequence']+1 or record['rank']!=previous['rank']+1
                    or record['body']['parents']!=[previous['hash']]):raise ValueError()
            previous=record;raws.append(original)
        if source['schema'] in financial.LINEAGE_SOURCE_SCHEMAS and maximum_origin!=epoch:raise ValueError()
        return raws
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,RecursionError):raise ValueError('GG_FINANCIAL_OWN_PREFIX_INVALID') from None
