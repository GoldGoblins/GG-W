"""Protected producer originals for the versioned public native application.

One signature per creator sequence, bounded unresolved cores and replaceable
work wrappers. Selected preimages move to the same owner's synchronous native
journal; compact immutable signing records and certified creator floors stay
in the protected profile. Nonce consumption never substitutes for a receipt.
"""
import base64
from bisect import bisect_right
from collections import OrderedDict
from contextlib import contextmanager,nullcontext
from copy import deepcopy
import hashlib
from http.client import HTTPException
from itertools import accumulate
import time

from backend import gg_financial_protocol as protocol,gg_financial_economy as economy
from backend import gg_financial_dag as financial,gg_financial_wire as wire
from backend.gg_node_store import NodeProfile,SCHEMA_V7,PROTOCOL_ACTIVE_INDEX,pack,unpack
from backend.gg_dag_checkpoint import certificate_tip,make_conflict_evidence
from backend.gg_consensus_process import BroadcastPreviouslySeen
from backend.gg_protocol_work_window import (
    assess_work_window, retained_inclusion_height, submission_claim_reserve_ns,
    submission_wire_limit, submission_wire_time_ns,
)

LEGACY_SCHEMA='gg.protocol.own-producer.v1'
SCHEMA='gg.protocol.own-producer.v2'
RENEWAL_SCHEMA='gg.protocol.own-producer.v3'
DOMAIN=b'GG-PROTOCOL-OWN-PRODUCER-v1\0'
MAX_PENDING_BYTES=48*1024*1024
MAX_ACTIVE_BYTES=512*1024*1024
LEGACY_FIELDS={'schema','anchor','owner_key','producer_keys','head','selected','work','floor','fault'}
FIELDS=LEGACY_FIELDS|{'broadcast'}
BROADCAST_STATES=frozenset({'UNSENT','ATTEMPTED','LEGACY_UNKNOWN'})
_WORK_FIELD=b',"work":'


class BroadcastResponseTimeout(TimeoutError):
    """The protected attempt was consumed before the owned RPC timed out."""

    reason = 'GG_PROTOCOL_BROADCAST_RESPONSE_TIMEOUT'

    def __init__(self, blocks):
        super().__init__(self.reason)
        self.blocks=blocks


class BroadcastResponseLost(OSError):
    """The owned connection failed after the durable attempt was released."""

    reason = 'GG_PROTOCOL_BROADCAST_RESPONSE_LOST'

    def __init__(self, blocks, error):
        super().__init__(*error.args)
        self.blocks=blocks


class _BroadcastDeferredBeforeClaim(ValueError):
    def __init__(self,result):
        super().__init__('GG_PROTOCOL_BROADCAST_DEFERRED_BEFORE_CLAIM')
        self.result=result


def _hash(raw):return hashlib.sha256(raw).hexdigest()
def _encoded_wire_bytes(raw):return 4*((len(raw)+2)//3)
def _core_digest(raw):
    digest=hashlib.sha256(financial.DOMAIN+b'DAG-BLOCK-CORE-v2\0')
    digest.update(raw)
    return digest.hexdigest()

def core_id(core):return _core_digest(pack(core))

def _pack_verified_work(original,solution):
    """Append work to the canonical, already authenticated core bytes."""
    encoded=pack(solution)
    if not original.endswith(b'}') or len(original)+len(_WORK_FIELD)+len(encoded)>wire.MAX_RAW:
        raise ValueError('GG_PROTOCOL_WORK_STORE')
    return b''.join((memoryview(original)[:-1],_WORK_FIELD,encoded,b'}'))

def _empty(anchor,owner):return {'records':0,'wire_bytes':0,'digest':_hash(DOMAIN+b'EMPTY\0'+bytes.fromhex(anchor)+bytes.fromhex(owner))}
def _context_id(context):return _hash(DOMAIN+b'CONTEXT\0'+pack(context))


def _mining_position(identifier,core):
    body=core['body']
    return protocol._MiningPosition(identifier,body['producer_key'],body['genesis_hash'],body['source_hash'],
        tuple(body['parents']),int(body['rank']),int(body['sequence']),int(body['epoch']),int(body['created_at_ns']))


def _validate_broadcast(state,pending=None):
    values=state.get('broadcast')
    if (state.get('schema') not in (SCHEMA,RENEWAL_SCHEMA) or not isinstance(values,dict) or len(values)>16
            or any(type(key) is not str or wire.HASH.fullmatch(key) is None
                   or type(value) is not str or value not in BROADCAST_STATES
                   for key,value in values.items())
            or pending is not None and set(values)!=set(pending)):
        raise ValueError('GG_PROTOCOL_BROADCAST_STORE')
    return values


def _require_unsent(state,identifier):
    status=_validate_broadcast(state).get(identifier)
    if status!='UNSENT':
        raise ValueError('GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED' if status=='ATTEMPTED'
                         else 'GG_PROTOCOL_BROADCAST_REVIEW_REQUIRED')


def _work_context_changed(job,packet,record,sequence):
    """Compare authenticated work with a separately certified live view.

    This predicate grants no trust. Callers verify the exact issued job and
    worker signature before reporting stale work from its result.
    """
    state=packet['state'];current=state['protocol'];height=state['height']
    return (int(record['sequence'])>=sequence or not int(job['state_height'])<=height<=int(job['expires_height'])
        or current['economics']['next_epoch']!=job['epoch'] or current['work_anchor_height']!=job['state_height']
        or current['work_anchor_root']!=job['state_root'] or current['work_target']!=job['network_target'])


def _solution_wire(raw):
    offset=raw.rfind(_WORK_FIELD)
    if offset<0 or len(raw)-offset>8192 or not raw.endswith(b'}'):
        return None
    return raw[offset+len(_WORK_FIELD):-1]


def _previous_job_window(job,solution_wire,packet,record,sequence,anchor,now_ns,**options):
    """Check already authenticated exact work against the live inclusion target."""
    state=packet['state']
    current=state['protocol']
    if (current.get('previous_producer_work') is None or job['epoch']==current['economics']['next_epoch']
            or sequence<=int(record['sequence'])):
        return None
    window=assess_work_window(packet,anchor,now_ns=now_ns,submission=True,retained_job=job,**options)
    if not window['ready'] or 'context_epoch' not in window:return None
    return window if _work_meets_target(job,solution_wire(),state['height'],current['work_target']) else None


def _work_meets_target(job,raw,height,target):
    if type(target) is not str or not wire.HASH.fullmatch(target):raise ValueError('GG_PROTOCOL_WORK_STORE')
    if raw is None:raise ValueError('GG_PROTOCOL_WORK_STORE')
    share=economy.verify_work(job,unpack(raw),height)
    return share.network_work and share.identifier<=target


def _attempt_work_eligible(job,solution_wire,packet,record,sequence,anchor):
    """Assess authenticated sent work against the certified inclusion rules."""
    if not _work_context_changed(job,packet,record,sequence):
        return True
    if sequence<=int(record['sequence']):
        return False
    height=retained_inclusion_height(packet,anchor,job)
    return height is not None and _work_meets_target(job,solution_wire(),height,packet['state']['protocol']['work_target'])


def _window_wait(window,identifier=None):
    result={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':window['reason'],'blocks':0,
            'SDK_selected':False,'payments_executed_asserted':False}
    if identifier is not None:result['block']=identifier
    if 'certificate_height' in window and 'epoch_end_ns' in window:
        height=window['certificate_height']
        if window['reason'] in ('WORK_ANCHOR_HEADROOM','CERTIFIED_ANCHOR_ADVANCE_PENDING') and 'rotation_height' in window:
            # Rotation first affects application R+1. Header R+2 is
            # the first one that certifies it, unless an epoch rolled earlier.
            resume=max(height+1,window['rotation_height']+2)
            if resume<=financial.MAX_COUNTER:result['wait_until_certificate_height']=resume
        if 'context_epoch' not in window and (window['reason'] in ('EPOCH_HEADROOM','CERTIFIED_EPOCH_ADVANCE_PENDING')
                                             or 'wait_until_certificate_height' in result):
            result['next_epoch_start_ns']=window['epoch_end_ns']
            result['wait_after_certificate_height']=height
            for field in ('epoch_headroom_ns','required_epoch_headroom_ns'):
                if field in window:result[field.replace('_ns','_ms')]=window[field]//1_000_000
    return result


def decode_core(raw,trust,*,authenticate_accounts=False,check=lambda:None):
    if not isinstance(raw,bytes) or not 0<len(raw)<=wire.MAX_RAW:raise ValueError('GG_PROTOCOL_CORE_SIZE')
    core=unpack(raw)
    if not isinstance(core,dict) or set(core)!={'body','signature'}:raise ValueError('GG_PROTOCOL_CORE')
    body=core['body'];fields={'created_at_ns','epoch','genesis_hash','parents','payment_root','payments','producer_key','rank','schema','sequence','source_hash'}
    if (not isinstance(body,dict) or set(body)!=fields or body['schema']!='gg.financial-dag.block.v2' or body['genesis_hash']!=trust['genesis_hash']
            or body['source_hash']!=financial.source_hash(trust['genesis']['financial_dag']) or not isinstance(body['payments'],list)
            or len(body['payments'])>wire.MAX_PAYMENTS or not protocol.valid_block_parents(body['parents'])):raise ValueError('GG_PROTOCOL_CORE')
    financial.account_address(body['producer_key'])
    for name in ('epoch','sequence','rank'):wire.counter(body[name],positive=True)
    created=wire.counter(body['created_at_ns'],maximum=financial.MAX_COUNTER-5_000_000_000)
    if created<int(trust['genesis']['financial_dag']['started_at_ns']) or body['payment_root']!=wire.payment_root(body['payments']):raise ValueError('GG_PROTOCOL_CORE')
    protocol._signature(body['producer_key'],core['signature'],financial.DOMAIN+b'DAG-BLOCK-SIGN-v2\0'+pack(body))
    if authenticate_accounts and body['payments']:wire.authenticate_payments(body['payments'],trust,check=check)
    check();return core


def _advance(head,row):
    position,producer,epoch,sequence,identifier,context_hash,wire_hash,size,rank,parent=row
    if (position!=head['records']+1 or position>financial.MAX_COUNTER or not 0<size<=wire.MAX_RAW
            or head['wire_bytes']>financial.MAX_COUNTER-size):raise ValueError('GG_PROTOCOL_SIGNING_INDEX')
    for value in (producer,identifier,context_hash,wire_hash,parent):protocol._hash(value)
    if not 1<=epoch<=financial.MAX_COUNTER or not 1<=sequence<=financial.MAX_COUNTER or not 1<=rank<=financial.MAX_COUNTER:raise ValueError('GG_PROTOCOL_SIGNING_INDEX')
    return {'records':position,'wire_bytes':head['wire_bytes']+size,'digest':_hash(DOMAIN+b'RECORD\0'+bytes.fromhex(head['digest'])+pack(list(row)))}


def _registry(packet,trust,key,*,binary=None,stamp=None):
    result=protocol.verify_selected(packet,trust,registry={'namespace':'producers','key':key},binary=binary,stamp=stamp)
    return _verified_registry_record(result)


def _verified_registry_record(result):
    if result['financial_registry_exists'] is not True:raise ValueError('GG_PROTOCOL_PRODUCER_NOT_REGISTERED')
    raw=base64.b64decode(result['financial_registry_value'],validate=True);record=unpack(raw)
    if pack(record)!=raw:raise ValueError('GG_PROTOCOL_PRODUCER_RECORD')
    return record


def validate_stored_profile(profile,*,binary=None,stamp=None,check=lambda:None):
    state=profile._meta.get('protocol_producer');descriptor=profile.descriptor()
    if (profile._schema_version!=7 or profile.session() is not None or not isinstance(state,dict)
            or not (state.get('schema')==SCHEMA and set(state)==FIELDS
                    or state.get('schema')==LEGACY_SCHEMA and set(state)==LEGACY_FIELDS
                    or state.get('schema')==RENEWAL_SCHEMA and set(state)==FIELDS|{'renewals'})
            or state['owner_key']!=descriptor['public_keys'][0] or state['producer_keys']!=descriptor['public_keys'][1:]
            or state['fault'] not in ('','GG_PROTOCOL_UNKNOWN_SELECTED_CORE','GG_PROTOCOL_CREATOR_REWIND')
            or not isinstance(state['selected'],dict) or set(state['selected'])!=set(state['producer_keys']) or not isinstance(state['work'],dict)
            or len(state['work'])>16):raise ValueError('GG_PROTOCOL_SIGNING_STORE')
    trust=protocol.validate_pin(state['anchor']);head=_empty(trust['genesis_hash'],state['owner_key']);tips={};selected={}
    for key,packet in state['selected'].items():
        check()
        if packet is None:selected[key]=0;continue
        record=_registry(packet,trust,key,binary=binary,stamp=stamp)
        if record['invite']['body']['owner_peer_key']!=state['owner_key']:raise ValueError('GG_PROTOCOL_SIGNING_OWNER')
        selected[key]=int(record['sequence']);tips[key]=record
    contexts=OrderedDict();active_bytes=0;counts={key:0 for key in state['producer_keys']};last={};pending_ids=set()
    for row in profile._db.execute('SELECT position,producer,epoch,sequence,identifier,context_hash,wire_hash,wire_bytes,rank,parent FROM protocol_cores ORDER BY position'):
        check();position,key,epoch,sequence,identifier,context_hash,wire_hash,size,rank,parent=row
        if key not in counts or sequence!=counts[key]+1:raise ValueError('GG_PROTOCOL_SIGNING_SEQUENCE')
        prior=last.get(key)
        origin=financial.DOMAIN+b'DAG-GENESIS\0'+pack({'anchor':trust['genesis_hash'],'source':financial.source_hash(trust['genesis']['financial_dag'])})
        if parent!=(prior[0] if prior else _hash(origin)) or rank<=(prior[1] if prior else 0):raise ValueError('GG_PROTOCOL_SIGNING_PARENT')
        head=_advance(head,row);counts[key]=sequence;last[key]=(identifier,rank)
        shape=profile._db.execute('SELECT length(core),typeof(core) FROM protocol_cores WHERE position=?',(position,)).fetchone()
        if sequence<=selected[key]:
            if shape!=(None,'null'):raise ValueError('GG_PROTOCOL_SELECTED_CORE_DUPLICATE')
        else:
            pending_ids.add(identifier)
            if sequence-selected[key]>8 or shape!=(size,'blob'):raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
            raw=bytes(profile._db.execute('SELECT core FROM protocol_cores WHERE position=?',(position,)).fetchone()[0]);core=decode_core(raw,trust,check=check)
            if (core_id(core)!=identifier or _hash(raw)!=wire_hash or core['body']['producer_key']!=key or int(core['body']['sequence'])!=sequence
                    or int(core['body']['epoch'])!=epoch or int(core['body']['rank'])!=rank or parent not in core['body']['parents']):raise ValueError('GG_PROTOCOL_SIGNING_CORE')
            context=contexts.get(context_hash)
            if context is None:
                shape=profile._db.execute('SELECT length(packet),typeof(packet) FROM protocol_contexts WHERE identifier=?',(context_hash,)).fetchone()
                if shape is None or shape[1]!='blob' or not 0<shape[0]<=256*1024:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
                context=unpack(bytes(profile._db.execute('SELECT packet FROM protocol_contexts WHERE identifier=?',(context_hash,)).fetchone()[0]))
                if (not isinstance(context,dict) or set(context) not in ({'packet','prefix'},{'packet','prefix','foreign_parent'})
                        or _context_id(context)!=context_hash):raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
                base=_registry(context['packet'],trust,key,binary=binary,stamp=stamp)
                if base['invite']['body']['owner_peer_key']!=state['owner_key']:raise ValueError('GG_PROTOCOL_SIGNING_OWNER')
                number=int(base['sequence']);base_parent=base['head'];base_rank=int(base['rank'])
                if not isinstance(context['prefix'],list) or len(context['prefix'])>7:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
                for prefix in context['prefix']:
                    facts=profile._db.execute('SELECT producer,sequence,rank,parent,position FROM protocol_cores WHERE identifier=?',(prefix,)).fetchone()
                    if facts is None or facts[0]!=key or facts[1]!=number+1 or facts[3]!=base_parent or facts[4]>=position or facts[2]<=base_rank:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
                    number,base_parent,base_rank=facts[1],prefix,facts[2]
                parents=[base_parent]
                if 'foreign_parent' in context:
                    witness=context['foreign_parent']
                    try:block=witness['financial_block']['context']['block_hash']
                    except (KeyError,TypeError) as error:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT') from error
                    protocol.verify_selected(witness,trust,block=block,binary=binary,stamp=stamp)
                    candidate=protocol.recent_foreign_parent(witness,context['packet'],key,base_parent)
                    if candidate is None:raise ValueError('GG_PROTOCOL_SIGNING_PARENT')
                    parents.append(candidate[0]);base_rank=max(base_rank,candidate[1])
                context['_derived']=(number+1,base_parent,base_rank+1,key,sorted(parents))
                contexts[context_hash]=context
                if len(contexts)>16:contexts.popitem(last=False)
            if context['_derived']!=(sequence,parent,rank,key,core['body']['parents']):raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
            active_bytes+=size
    if head!=state['head'] or active_bytes>MAX_ACTIVE_BYTES:raise ValueError('GG_PROTOCOL_SIGNING_HEAD')
    if state['schema'] in (SCHEMA,RENEWAL_SCHEMA):_validate_broadcast(state,pending_ids)
    for key,record in tips.items():
        sequence=int(record['sequence'])
        if sequence:
            row=profile._db.execute('SELECT identifier,rank FROM protocol_cores WHERE producer=? AND sequence=?',(key,sequence)).fetchone()
            if row!=(record['head'],int(record['rank'])):raise ValueError('GG_PROTOCOL_UNKNOWN_SELECTED_CORE')
    used_contexts=profile._db.execute('SELECT count(DISTINCT context_hash) FROM protocol_cores INDEXED BY protocol_active WHERE core IS NOT NULL').fetchone()[0]
    if profile._db.execute('SELECT count(*) FROM protocol_contexts').fetchone()[0]!=used_contexts:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT')
    if profile._db.execute('SELECT count(*) FROM protocol_work').fetchone()[0]!=len(state['work']):raise ValueError('GG_PROTOCOL_WORK_STORE')
    for identifier,expected in state['work'].items():
        check();row=profile._db.execute('SELECT length(packet),length(wire) FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
        if row is None or not 0<row[0]<=256*1024 or not 0<row[1]<=wire.MAX_RAW:raise ValueError('GG_PROTOCOL_WORK_STORE')
        packet,raw=profile._db.execute('SELECT packet,wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone();packet=unpack(bytes(packet));raw=bytes(raw)
        if _hash(raw)!=expected:raise ValueError('GG_PROTOCOL_WORK_STORE')
        value=unpack(raw)
        if not isinstance(value,dict) or set(value)!={'body','signature','work'} or not isinstance(packet,dict) or set(packet)!={'packet','prefix'}:raise ValueError('GG_PROTOCOL_WORK_STORE')
        core={'body':value['body'],'signature':value['signature']}
        if core_id(core)!=identifier:raise ValueError('GG_PROTOCOL_WORK_STORE')
        # Work verification authenticates the exact signed payload and target.
        # Causal admission remains native's job. Prefix preimages may already
        # have retired to that same owner's independently replayed SDK journal.
        job=protocol.derive_block_job(core,packet['packet'],trust,core['body']['producer_key'],value['work']['job']['worker_key'],value['work']['job']['share_target'],binary=binary,stamp=stamp)
        share=economy.verify_work(job.document(),value['work'],int(packet['packet']['state']['height']))
        if not share.network_work:raise ValueError('GG_PROTOCOL_WORK_STORE')
    floor=state['floor']
    if floor is not None and (not isinstance(floor,list) or len(floor)!=2 or any(packet is not None and certificate_tip({key:packet[key] for key in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())},trust)[0]>floor[0] for packet in state['selected'].values())):
        raise ValueError('GG_PROTOCOL_SIGNING_FLOOR')
    if state['schema']==RENEWAL_SCHEMA:
        from backend.gg_protocol_work_renewal import validate_records
        validate_records(profile,state,trust,binary=binary,stamp=stamp,check=check)
    return True


class ProtocolProducer:
    def __init__(self,profile,node):
        from backend.gg_protocol_node import OwnedProtocolNode
        if type(profile) is not NodeProfile or type(node) is not OwnedProtocolNode or node.owner is not profile:raise ValueError('GG_PROTOCOL_OWNED_NODE_REQUIRED')
        self.profile=profile;self.node=node;self.anchor=node.anchor;self._closed=False;self._mining_cursors={}
        self._work_verification=None
        self._verified_epoch_positions=OrderedDict()
        self._attempted_work_diagnostics=OrderedDict()
        with profile._lock:
            if profile._schema_version==3:
                if profile.session() is not None or profile._head['entries'] or profile._meta.get('consensus') or profile._meta.get('order_index'):raise ValueError('GG_PROTOCOL_FRESH_OWNER_REQUIRED')
                keys=profile.descriptor()['public_keys'];state={'schema':SCHEMA,'anchor':deepcopy(self.anchor),'owner_key':keys[0],'producer_keys':keys[1:],
                    'head':_empty(self.anchor['genesis_hash'],keys[0]),'selected':{key:None for key in keys[1:]},'work':{},'floor':None,'fault':'','broadcast':{}}
                def bind():
                    for name in ('protocol_contexts','protocol_cores','protocol_work'):profile._db.execute(SCHEMA_V7[name])
                    profile._db.execute(PROTOCOL_ACTIVE_INDEX)
                    profile._db.execute('PRAGMA user_version=7');profile._meta['protocol_producer']=state;profile._put('protocol_producer',state)
                profile._write(bind);profile._schema_version=7
            if profile._schema_version!=7 or profile._meta['protocol_producer']['anchor']!=self.anchor:raise ValueError('GG_PROTOCOL_SIGNING_ANCHOR')
            validate_stored_profile(profile,binary=node.binary,stamp=node._stamp)
            self._version=profile._db.execute('PRAGMA data_version').fetchone()[0]
            if profile._meta['protocol_producer']['schema']==LEGACY_SCHEMA:
                # Earlier versions did not persist a pre-transport marker. An
                # old pending core may already have reached a peer, even when
                # its previous owner crashed without saving an RPC outcome.
                state=deepcopy(profile._meta['protocol_producer']);state['schema']=SCHEMA
                state['broadcast']={row[0]:'LEGACY_UNKNOWN' for row in
                    profile._db.execute('SELECT identifier FROM protocol_cores INDEXED BY protocol_active WHERE core IS NOT NULL')}
                _validate_broadcast(state)
                self._save(state)

    def _check(self):
        self.node._check_start()
        if self._closed or self.profile._schema_version!=7 or self.profile._failed or self.profile._closed or self.profile._meta['protocol_producer']['fault']:
            raise ValueError('GG_PROTOCOL_PRODUCER_UNAVAILABLE')
        if self._version!=self.profile._db.execute('PRAGMA data_version').fetchone()[0]:raise ValueError('GG_PROTOCOL_SIGNING_STORE_CHANGED')

    def _save(self,state,operation=lambda:None):
        def update():operation();self.profile._meta['protocol_producer']=deepcopy(state);self.profile._put('protocol_producer',state)
        self.profile._write(update)

    @contextmanager
    def verified_work_scope(self, *, reuse_live_head=True, reuse_existing=False, observe_submission=None):
        """Reuse authenticated work only within this locked iteration."""
        with self.profile._lock:
            self._check()
            previous=self._work_verification
            if not (reuse_existing and previous is not None and previous['reuse_live_head']==reuse_live_head):
                self._work_verification={'positions':{}, 'anchor_bytes':pack(self.anchor), 'reuse_live_head':reuse_live_head}
            verified=self._work_verification
            prior_observer=verified.get('observe_submission')
            if observe_submission is not None:verified['observe_submission']=observe_submission
            try:yield
            finally:
                if observe_submission is not None:
                    if prior_observer is None:verified.pop('observe_submission',None)
                    else:verified['observe_submission']=prior_observer
                self._work_verification=previous

    def _proof(self,key,*,packet=None,predecessor=None):
        from backend.gg_protocol_node import OwnedProtocolNode
        supplied=packet is not None
        selector={'namespace':'producers','key':key}
        if not supplied and type(self.node) is OwnedProtocolNode:
            if type(getattr(self.node,'_verification_pin',None)) is protocol.VerifiedProtocolPin:
                options={} if predecessor is None else {'predecessor':predecessor}
                packet,verified=self.node.selected_live_registry(selector,**options)
            else:
                packet,verified=self.node.selected_verification('registry',selector)
            if packet.get('genesis_hash')!=self.anchor['genesis_hash'] or packet.get('genesis')!=self.anchor['genesis']:
                raise ValueError('GG_FINANCIAL_PROTOCOL_PROOF')
            record=_verified_registry_record(verified)
        else:
            packet=deepcopy(packet) if supplied else self.node.selected_proof('registry',selector)
            record=_registry(packet,self.anchor,key,binary=self.node.binary,stamp=self.node._stamp)
        if supplied:
            # A request may reuse its observed checkpoint, never a cached proof
            # result. The exact registry proof above is SDK-verified again.
            # A newer/conflicting known tip or a stopped node invalidates it.
            with self.node._lock:
                self.node._check_start()
                if not self.node.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
                if self.node._fault:raise ValueError(self.node._fault)
                core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())}
                tip=certificate_tip(core,self.anchor);known=self.node._tip
                if known is not None and tip[0]==known[0] and tip!=known:
                    evidence=make_conflict_evidence(self.node._packet,core,self.anchor)
                    self.node.profile.remember_conflict(evidence)
                    self.node._fault='GG_CONSENSUS_CONFLICTING_CERTIFICATE'
                    raise ValueError(self.node._fault)
                if known is None or tip!=known:
                    raise ValueError('GG_PROTOCOL_PROOF_SNAPSHOT_CHANGED')
        body=record['invite']['body'];owner=self.profile.descriptor()['public_keys'][0]
        if body['owner_peer_key']!=owner or body['node_key']!=self.node.node_key:raise ValueError('GG_PROTOCOL_PRODUCER_OWNER')
        return packet,record

    def reconcile(self,key,*,packet=None,check=None):
        from backend.gg_protocol_node import OwnedProtocolNode
        with self.profile._lock:
            if check is not None:check()
            self._check();state=deepcopy(self.profile._meta['protocol_producer'])
            verified=self._work_verification
            live_epoch=(self.node._node if packet is None and type(self.node) is OwnedProtocolNode
                and verified is not None and verified['reuse_live_head'] else None)
            if key not in state['producer_keys']:raise ValueError('GG_PROTOCOL_PRODUCER_KEY')
            previous=state['selected'][key]
            same_checkpoint=type(packet) is dict and packet==previous
            # Verify any distinct durable predecessor before the live read.
            # An exact supplied checkpoint serves both only after SDK verification.
            old=None;predecessor=None
            if previous is not None and not same_checkpoint:
                pin=getattr(self.node,'_verification_pin',None)
                trust=pin if type(pin) is protocol.VerifiedProtocolPin and pin.document()==self.anchor else self.anchor
                if packet is None and type(self.node) is OwnedProtocolNode and type(trust) is protocol.VerifiedProtocolPin:
                    def remember(result):
                        nonlocal old
                        old=_verified_registry_record(result)
                    predecessor=(previous,remember)
                else:
                    old=_registry(previous,trust,key,binary=self.node.binary,stamp=self.node._stamp)
            if check is not None:check()
            if predecessor is not None:
                packet,record=self._proof(key,predecessor=predecessor)
                if old is None:raise ValueError('GG_FINANCIAL_REGISTRY_PROOF')
            else:
                packet,record=self._proof(key,packet=packet) if packet is not None else self._proof(key)
            if same_checkpoint:
                if packet!=previous:raise ValueError('GG_PROTOCOL_PROOF_SNAPSHOT_CHANGED')
                old=record
            if check is not None:check()
            self._check();sequence=int(record['sequence'])
            if old is not None and sequence<int(old['sequence']):
                self._save({**state,'fault':'GG_PROTOCOL_CREATOR_REWIND'});raise ValueError('GG_PROTOCOL_CREATOR_REWIND')
            if sequence and self.profile._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND sequence=?',(key,sequence)).fetchone()!=(record['head'],):
                self._save({**state,'fault':'GG_PROTOCOL_UNKNOWN_SELECTED_CORE'});raise ValueError('GG_PROTOCOL_UNKNOWN_SELECTED_CORE')
            state['selected'][key]=packet
            core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())};tip=certificate_tip(core,self.anchor)
            if state['floor'] is not None and tip[0]<state['floor'][0]:raise ValueError('GG_PROTOCOL_CERTIFICATE_REWIND')
            if state['floor'] is not None and tip[0]==state['floor'][0] and list(tip)!=state['floor']:raise ValueError('GG_CONSENSUS_CONFLICTING_CERTIFICATE')
            if old!=record:
                state['floor']=list(tip)
                retired=[row[0] for row in self.profile._db.execute('SELECT identifier FROM protocol_cores INDEXED BY protocol_active WHERE producer=? AND sequence<=? AND core IS NOT NULL',(key,sequence))]
                if state['schema']==RENEWAL_SCHEMA:
                    state['renewals']=[row for row in state['renewals'] if row['core_id'] not in retired]
                for identifier in retired:
                    state['work'].pop(identifier,None);state['broadcast'].pop(identifier,None);self._mining_cursors.pop(identifier,None)
                    self._attempted_work_diagnostics.pop(identifier,None)
                def retire():
                    self.profile._db.execute('UPDATE protocol_cores INDEXED BY protocol_active SET core=NULL WHERE producer=? AND sequence<=? AND core IS NOT NULL',(key,sequence))
                    for identifier in retired:self.profile._db.execute('DELETE FROM protocol_work WHERE identifier=?',(identifier,))
                    self.profile._db.execute('DELETE FROM protocol_contexts WHERE identifier NOT IN (SELECT DISTINCT context_hash FROM protocol_cores INDEXED BY protocol_active WHERE core IS NOT NULL)')
                if check is not None:check()
                self._save(state,retire)
            if live_epoch is not None and self.node._node is live_epoch:
                verified['reconciled']=(key,live_epoch,deepcopy(packet),deepcopy(record))
            return packet,record

    def _pending(self,key,selected):
        rows=list(self.profile._db.execute('SELECT identifier,sequence,length(core) FROM protocol_cores WHERE producer=? AND sequence>? ORDER BY sequence LIMIT 9',(key,selected)))
        if len(rows)>8 or sum(row[2] or 0 for row in rows)>MAX_PENDING_BYTES:raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
        return rows

    def pending_broadcasts(self,key):
        """Read protected attempt states without mining or sending originals.

        An attempted core can only leave this list through independently
        verified creator selection in reconcile. A journaled renewal counts
        as a consumed attempt while the original submission marker persists.
        """
        with self.profile._lock:
            self._check();state=self.profile._meta['protocol_producer']
            if key not in state['producer_keys']:raise ValueError('GG_PROTOCOL_PRODUCER_KEY')
            rows=list(self.profile._db.execute('SELECT identifier,producer FROM protocol_cores INDEXED BY protocol_active WHERE core IS NOT NULL ORDER BY sequence LIMIT 17'))
            values=_validate_broadcast(state,{identifier for identifier,_ in rows})
            renewed={row['core_id'] for row in state.get('renewals',())}
            pending=tuple((identifier,'ATTEMPTED' if identifier in renewed else values[identifier])
                for identifier,producer in rows if producer==key)
            if len(rows)>16 or len(pending)>8:raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
            return pending

    def payment_admission_status(self,key):
        """Refuse new originals behind an expired or unreviewed old attempt.

        This never clears an attempt or infers its economic outcome. Ordinary
        in-flight work may finish; an expired retained wrapper needs an
        explicit operator recovery while its exact original remains guarded.
        """
        with self.profile._lock:
            self._check();packet,record=self.reconcile(key)
            for identifier,state in self.pending_broadcasts(key):
                if state=='LEGACY_UNKNOWN':return {'ready':False,'reason':'GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED'}
                if state!='ATTEMPTED':continue
                row=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
                if row is None:return {'ready':False,'reason':'GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED'}
                if not self._attempt_still_eligible(identifier,bytes(row[0]),packet,record):
                    return {'ready':False,'reason':'GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED'}
            return {'ready':True,'reason':'READY'}

    def _attempt_still_eligible(self,identifier,original,packet,record,*,diagnostic=False):
        """Read the last sealed explicit wrapper; ordinary sends stay guarded."""
        if diagnostic:
            sequence,job=self._diagnostic_attempted_job(identifier,original)
        else:
            core,job=self._verified_retained_work(identifier,original)
            sequence=int(core['body']['sequence'])
        solution=None
        for renewal in self.profile._meta['protocol_producer'].get('renewals',()):
            if renewal['core_id']==identifier:
                solution=renewal['solution']
                job=solution['job']
        return _attempt_work_eligible(job,lambda:pack(solution) if solution is not None else _solution_wire(original),
            packet,record,sequence,self.anchor)

    def _diagnostic_attempted_job(self,identifier,original):
        epoch=getattr(self.node,'_node',None)
        process=epoch.get('process') if isinstance(epoch,dict) else None
        digest=_hash(original)
        if digest!=self.profile._meta['protocol_producer']['work'].get(identifier):
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        if process is None:
            core,job=self._verified_retained_work(identifier,original)
            return int(core['body']['sequence']),job

        context=self._retained_work_context(identifier)
        binding=(digest,_hash(context),_hash(pack(self.anchor)),self.profile._db.total_changes)
        cached=self._attempted_work_diagnostics.get(identifier)
        if cached is not None and cached[0] is epoch and cached[1] is process and cached[2]==binding:
            self._attempted_work_diagnostics.move_to_end(identifier)
            return cached[3]
        core,job=self._verified_retained_work(identifier,original)
        details=(int(core['body']['sequence']),job)
        # A wrapper with predecessors may depend on archived native payloads.
        # Only self-contained work can reuse this diagnostic across iterations.
        if not unpack(context)['prefix']:
            self._attempted_work_diagnostics[identifier]=(epoch,process,binding,details)
            self._attempted_work_diagnostics.move_to_end(identifier)
            if len(self._attempted_work_diagnostics)>16:self._attempted_work_diagnostics.popitem(last=False)
        return details

    def _attempt_context_changed(self,key,packet,record):
        """Local wait diagnostic; no absence proof, retry or guard mutation.

        The finite miner supplies the SDK-verified view it just reconciled.
        Its next decision concerns the first pending creator position. Later
        attempts become eligible for that decision only after predecessor
        selection, so their work does not need verification on this tick.
        """
        with self.profile._lock:
            self._check()
            pending=self.pending_broadcasts(key)
            if not pending or pending[0][1]!='ATTEMPTED':return False
            identifier=pending[0][0]
            row=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
            return row is None or not self._attempt_still_eligible(identifier,bytes(row[0]),packet,record,diagnostic=True)

    def produce(self,key,payments,*,check=lambda:None):
        with self.profile._lock:
            self._check();packet,record=self.reconcile(key)
            return self._produce_reconciled(key,payments,packet,record,check)

    def _produce_reconciled(self,key,payments,packet,record,check):
        """Build from the checked producer context under the outer owner lock."""
        self._check();state=deepcopy(self.profile._meta['protocol_producer']);rows=self._pending(key,int(record['sequence']))
        if len(rows)>=8:raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
        if not isinstance(payments,(list,tuple)) and type(payments) is not wire._AuthenticatedPayments:raise ValueError('GG_PROTOCOL_PAYMENT_INPUT')
        values=wire.authenticate_payments(payments,self.anchor,check=check) if len(payments) else None
        parent=record['head'];rank=int(record['rank']);sequence=int(record['sequence']);prefix=[]
        for identifier,number,_ in rows:
            earlier=self._verified_position(identifier,check)
            if number!=sequence+1 or not protocol.extends_creator(earlier.parents,earlier.rank,parent,rank):raise ValueError('GG_PROTOCOL_SIGNING_SEQUENCE')
            parent=identifier;rank=earlier.rank;sequence=number;prefix.append(identifier)
        context={'packet':packet,'prefix':prefix}
        parents=[parent]
        # Only the first core of a pending prefix needs to link the already
        # certified foreign branch. Subsequent cores extend that connection.
        foreign=self.node.preferred_parent(packet,key,parent) if not prefix else None
        if foreign is not None:
            (identifier,foreign_rank),proof=foreign
            with_foreign={**context,'foreign_parent':proof}
            if len(pack(with_foreign))<=256*1024:
                context=with_foreign;parents.append(identifier);rank=max(rank,foreign_rank)
        created=max(time.time_ns(),int(packet['state']['protocol']['time_ns']))
        payment_root,payment_payload=wire._authenticated_payment_payload(values)
        body={'created_at_ns':str(created),'epoch':packet['state']['financial_dag']['epoch'],'genesis_hash':self.anchor['genesis_hash'],'parents':sorted(parents),
              'payment_root':payment_root,'payments':None,'producer_key':key,'rank':str(rank+1),'schema':'gg.financial-dag.block.v2',
              'sequence':str(sequence+1),'source_hash':financial.source_hash(self.anchor['genesis']['financial_dag'])}
        # These payment envelopes are already canonical. Keep the other fields
        # in the same sorted JSON encoding used for independently read cores.
        body_wire=b'{'+b','.join(pack(name)+b':'+(payment_payload if name=='payments' else pack(value))
                                for name,value in sorted(body.items()))+b'}'
        start,signature_field,end=b'{"body":',b',"signature":"',b'"}'
        overhead=len(start)+len(signature_field)+128+len(end)
        if len(body_wire)+overhead>wire.MAX_RAW-8192:raise ValueError('GG_PROTOCOL_CORE_WORK_WRAPPER_RESERVE')
        signer=self.profile.signers()[1][state['producer_keys'].index(key)]
        # Size, signature and stored bytes share the same canonical body.
        # _authenticate_original below still checks the entire signed core.
        signature=signer.sign_message(financial.DOMAIN+b'DAG-BLOCK-SIGN-v2\0'+body_wire).hex().encode('ascii')
        raw=b''.join((start,body_wire,signature_field,signature,end))
        identifier=_core_digest(raw)
        wire_hash=_hash(raw)
        self._authenticate_original(identifier,raw,(wire_hash,len(raw),len(raw)),check)
        if sum(row[2] for row in rows)+len(raw)>MAX_PENDING_BYTES:raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
        context_raw=pack(context);context_hash=_context_id(context)
        if len(context_raw)>256*1024:raise ValueError('GG_PROTOCOL_SIGNING_CONTEXT_LIMIT')
        active=self.profile._db.execute('SELECT COALESCE(sum(length(core)),0) FROM protocol_cores INDEXED BY protocol_active WHERE core IS NOT NULL').fetchone()[0]
        if active+len(raw)+len(context_raw)>MAX_ACTIVE_BYTES:raise ValueError('GG_PROTOCOL_SIGNING_STORAGE_LIMIT')
        row=(state['head']['records']+1,key,int(body['epoch']),sequence+1,identifier,context_hash,wire_hash,len(raw),rank+1,parent)
        state['head']=_advance(state['head'],row)
        _validate_broadcast(state);state['broadcast'][identifier]='UNSENT'
        state['floor']=list(certificate_tip({name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())},self.anchor))
        def append():
            self.profile._db.execute('INSERT OR IGNORE INTO protocol_contexts VALUES(?,?)',(context_hash,context_raw))
            self.profile._db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?,?,?,?,?,?,?,?)',(*row,raw))
        check();self._save(state,append)
        return {'block':identifier,'state':'DURABLE_SIGNED_CORE','SDK_selected':False,'payments_executed_asserted':False}

    def produce_batch(self,key,payments,size,*,check=lambda:None,core_sizes=None):
        """Reuse a matching pending prefix before signing additional cores."""
        if type(size) is not int or not 1<=size<=wire.MAX_PAYMENTS:raise ValueError('GG_PROTOCOL_PAYMENT_BLOCK_SIZE')
        values=wire.authenticate_payments(payments,self.anchor,check=check)
        if core_sizes is None:
            count=(len(values)+size-1)//size
            if not 1<=count<=wire.MAX_OWN_PIPELINE:raise ValueError('GG_PROTOCOL_PENDING_CORE_LIMIT')
            ends=(*range(size,len(values),size),len(values))
        else:
            if (type(core_sizes) is not tuple or not 1<=len(core_sizes)<=wire.MAX_OWN_PIPELINE
                    or any(type(count) is not int or not 1<=count<=size for count in core_sizes)
                    or sum(core_sizes)!=len(values)):
                raise ValueError('GG_PROTOCOL_PAYMENT_BLOCK_SIZE')
            ends=tuple(accumulate(core_sizes))
        sections=tuple(zip((0,*ends[:-1]),ends))
        with self.verified_work_scope(reuse_existing=True):
            self._check();check()
            reconciled=self._work_verification.get('reconciled')
            if reconciled is not None and reconciled[0]==key and reconciled[1] is self.node._node:
                _,epoch,packet,record=reconciled
                core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())}
                tip=certificate_tip(core,self.anchor)
                try:same_head=self.node.check_broadcast_ready(expected_head=(epoch,tip))
                except TimeoutError:same_head=False
            else:same_head=False
            if not same_head:packet,record=self.reconcile(key,check=check)
            else:self._check();check()
            pending=self._pending(key,int(record['sequence']))
            if len(pending)>len(sections):raise ValueError('GG_PROTOCOL_PENDING_ORIGINAL_REQUIRED')
            result=[]
            for (identifier,_,_),(start,end) in zip(pending,sections):
                desired=values.rows(start,end)
                _,original=self._verified_original(identifier,check=check)
                if original['body']['payments']!=desired:raise ValueError('GG_PROTOCOL_PENDING_ORIGINAL_REQUIRED')
                result.append({'block':identifier,'state':'EXISTING_DURABLE_SIGNED_CORE','SDK_selected':False,'payments_executed_asserted':False})
            for start,end in sections[len(pending):]:
                segment=values.segment(start,end)
                if not pending:
                    # The locked profile had no pending cores at the verified
                    # base. Each new unsent core extends the protected prefix
                    # below. Mining and submission still reconcile live state.
                    result.append(self._produce_reconciled(key,segment,packet,record,check))
                else:
                    result.append(self.produce(key,segment,check=check))
            return result

    def original(self,identifier):
        with self.profile._lock:
            raw,_,_=self._read_authenticated_original(identifier,lambda:None)
            return raw

    def _verified_original(self,identifier,*,check=lambda:None):
        with self.profile._lock:
            raw,core,_=self._read_authenticated_original(identifier,check)
            if core is None:
                # The row's digest binds the verified bytes, not any mutable
                # object a caller received from an earlier read.
                core=unpack(raw)
                check()
            return raw,core

    def _read_authenticated_original(self,identifier,check):
        epoch=getattr(self.node,'_node',None)
        process=epoch.get('process') if isinstance(epoch,dict) else None
        raw,binding=self._checked_original_bytes(identifier,check)
        position=self._cached_original_position(identifier,binding)
        if position is None and binding[2] is not None:
            # The active row was just read and its exact bytes were hashed.
            # Reuse only the immutable metadata from that same native run.
            position=self._cached_epoch_position(identifier,binding,epoch,process)
            if position is not None:
                positions=self._work_verification['positions']
                if identifier in positions or len(positions)<16:
                    positions[identifier]=(binding,position)
                check()
        if position is not None:return raw,None,position
        core,position=self._authenticate_original(identifier,raw,binding,check,native_origin=(epoch,process))
        return raw,core,position

    def _original_binding(self,identifier):
        self._check()
        row=self.profile._db.execute('SELECT wire_hash,wire_bytes,length(core) FROM protocol_cores WHERE identifier=?',(identifier,)).fetchone()
        if row is None:raise ValueError('GG_PROTOCOL_ORIGINAL_UNKNOWN')
        return row

    def _checked_original_bytes(self,identifier,check):
        row=self._original_binding(identifier)
        if row[2] is None:raw=self.node.original_core(identifier,check=check)
        else:raw=bytes(self.profile._db.execute('SELECT core FROM protocol_cores WHERE identifier=?',(identifier,)).fetchone()[0])
        if len(raw)!=row[1] or _hash(raw)!=row[0]:raise ValueError('GG_PROTOCOL_ORIGINAL_CHANGED')
        return raw,row

    def _authenticate_original(self,identifier,raw,binding,check,*,native_origin=None):
        verified=self._work_verification
        cacheable=verified is not None and verified['anchor_bytes']==pack(self.anchor)
        if native_origin is None:
            epoch=getattr(self.node,'_node',None)
            native_origin=(epoch,epoch.get('process') if isinstance(epoch,dict) else None)
        epoch,process=native_origin
        core=decode_core(raw,self.anchor,check=check)
        if _core_digest(raw)!=identifier:raise ValueError('GG_PROTOCOL_ORIGINAL_CHANGED')
        position=_mining_position(identifier,core)
        if cacheable:
            positions=verified['positions']
            if identifier in positions or len(positions)<16:
                positions[identifier]=(binding,position)
            self._remember_epoch_position(identifier,binding,epoch,process,position)
        return core,position

    def _remember_epoch_position(self,identifier,binding,epoch,process,position,*,archived=None):
        verified=self._work_verification
        if (verified is None or process is None or self.node._node is not epoch
                or epoch.get('process') is not process or verified['anchor_bytes']!=pack(self.anchor)):
            return
        bound=(binding[:2],verified['anchor_bytes'])
        self._verified_epoch_positions[identifier]=(epoch,process,bound,position,archived)
        self._verified_epoch_positions.move_to_end(identifier)
        if len(self._verified_epoch_positions)>16:self._verified_epoch_positions.popitem(last=False)

    def _cached_original_position(self,identifier,binding):
        verified=self._work_verification
        if verified is not None:
            cached=verified['positions'].get(identifier)
            if cached is not None and cached[0]==binding and verified['anchor_bytes']==pack(self.anchor):
                return cached[1]
        return None

    def _cached_epoch_position(self,identifier,binding,epoch,process,*,allow_archived=False):
        verified=self._work_verification
        if (verified is None or process is None or self.node._node is not epoch
                or epoch.get('process') is not process or verified['anchor_bytes']!=pack(self.anchor)):
            return None
        cached=self._verified_epoch_positions.get(identifier)
        if (cached is not None and cached[0] is epoch and cached[1] is process
                and cached[2]==(binding[:2],verified['anchor_bytes'])):
            archived=cached[4]
            if archived is not None:
                if not allow_archived or binding[2] is not None:return None
                if self._archived_position_row(identifier)!=archived:raise ValueError('GG_PROTOCOL_WORK_STORE')
                if self.node._fault or not self.node.process_ready():return None
            self._verified_epoch_positions.move_to_end(identifier)
            return cached[3]
        return None

    def _verified_position(self,identifier,check=lambda:None):
        """Recheck the protected binding before reusing a certified parent position."""
        with self.profile._lock:
            check()
            epoch=getattr(self.node,'_node',None)
            process=epoch.get('process') if isinstance(epoch,dict) else None
            if self._work_verification is not None and process is not None:
                row=self._original_binding(identifier)
                if row[2] is None:
                    position=self._cached_epoch_position(identifier,row,epoch,process)
                    if position is not None:
                        check()
                        return position
            _,_,position=self._read_authenticated_original(identifier,check);check()
            return position

    def _retained_work_context(self,identifier):
        stored=self.profile._db.execute('SELECT length(packet),packet FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
        if (stored is None or type(stored[0]) is not int or not 0<stored[0]<=256*1024
                or not isinstance(stored[1],bytes)):
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        return stored[1]

    def _archived_position_row(self,identifier):
        return self.profile._db.execute(
            'SELECT producer, sequence, rank, parent FROM protocol_cores WHERE identifier=? AND core IS NULL',
            (identifier,)).fetchone()

    def _retained_prefix_position(self,identifier,check):
        """Bind a certified retired predecessor without loading its payments."""
        from backend.gg_protocol_node import OwnedProtocolNode
        with self.profile._lock:
            if type(self.node) is not OwnedProtocolNode:
                return self._verified_position(identifier,check)
            binding=self._original_binding(identifier)
            epoch=self.node._node
            process=epoch.get('process') if isinstance(epoch,dict) else None
            if binding[2] is not None or process is None:
                return self._verified_position(identifier,check)
            check()
            cached=self._cached_epoch_position(identifier,binding,epoch,process,allow_archived=True)
            if cached is not None:
                check()
                if self.node._node is not epoch or epoch.get('process') is not process:
                    raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                return cached
            try:
                packet,verified=self.node.selected_verification('block',identifier)
            except TimeoutError:
                return self._verified_position(identifier,check)
            except ValueError as error:
                if str(error)!='GG_VALIDATOR_QUERY_REJECTED':raise
                return self._verified_position(identifier,check)
            check();self._check()
            if self.node._node is not epoch or epoch.get('process') is not process:
                raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            archived=self._archived_position_row(identifier)
            try:
                proof=verified['financial_block'];context=proof['context'];creator=proof['creator']
                source=financial.source_hash(self.anchor['genesis']['financial_dag'])
                genesis=self.anchor['genesis_hash']
                parents=tuple(creator['parents'])
                sequence=wire.counter(creator['sequence'],positive=True)
                rank=wire.counter(creator['rank'],positive=True)
                if (verified['financial_block_verified'] is not True or archived is None
                        or binding!=self._original_binding(identifier)
                        or packet['genesis_hash']!=genesis or context['genesis_hash']!=genesis
                        or context['source_hash']!=source or context['block_hash']!=identifier
                        or archived[:3]!=(creator['key'],sequence,rank) or archived[3] not in parents):
                    raise ValueError()
            except (TypeError,KeyError,ValueError):
                raise ValueError('GG_PROTOCOL_WORK_STORE') from None
            check()
            position=protocol._MiningPrefixPosition(identifier,creator['key'],genesis,source,parents,rank,sequence)
            # A finalized position can be reused on this native run. The
            # retained wrapper and the live submission window are checked separately.
            self._remember_epoch_position(identifier,binding,epoch,process,position,archived=archived)
            return position

    def _checked_work_details(self,identifier,raw,*,single=False,check=lambda:None):
        verified=getattr(self,'_work_verification',None)
        if verified is not None:
            binding=(_hash(raw),_hash(self._retained_work_context(identifier)))
            cached=verified.get(identifier)
            if cached is not None and cached[0]==binding and (not single or cached[2]):
                return cached[1]
        compact=self._retained_work_with_verified_core(identifier,raw) if verified is not None else None
        if compact is None:
            core,job=self._verified_retained_work(identifier,raw,single=single,check=check)
            details=(core['body']['producer_key'],int(core['body']['sequence']),job)
        else:
            position,solution=compact
            job=self._verify_retained_solution(identifier,position,solution,single=single,check=check)
            details=(position.producer,position.sequence,job)
        if verified is not None:verified[identifier]=(binding,details,single)
        return details

    def _retained_work_with_verified_core(self,identifier,raw):
        verified=self._work_verification
        if verified is None or identifier not in verified['positions']:
            return None
        binding=self._original_binding(identifier)
        position=self._cached_original_position(identifier,binding)
        offset=binding[1]-1
        if position is None or not raw.endswith(b'}') or not raw.startswith(_WORK_FIELD,offset):
            return None
        # The exact original was independently authenticated. A canonical
        # work value appended at this byte boundary makes the whole wrapper
        # canonical without decoding and encoding the payment list again.
        original=raw[:offset]+b'}'
        if _hash(original)!=binding[0] or _core_digest(original)!=identifier:
            return None
        return position,unpack(raw[offset+len(_WORK_FIELD):-1])

    def _verified_retained_work(self,identifier,raw,*,single=False,check=lambda:None):
        """Authenticate the original and its stored SDK work before waiting.

        Stale observations cannot make forged work retryable. This runs for
        ordinary runtime submissions as well as the optional durable hook.
        """
        value=unpack(raw)
        if (not isinstance(value,dict) or set(value)!={'body','signature','work'}
                or not isinstance(value['work'],dict)
                or not isinstance(value['work'].get('job'),dict)):
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        core={'body':value['body'],'signature':value['signature']}
        original=pack(core)
        if _core_digest(original)!=identifier:raise ValueError('GG_PROTOCOL_WORK_STORE')
        position=None
        verified=self._work_verification
        if verified is not None and identifier in verified['positions']:
            binding=self._original_binding(identifier)
            if len(original)==binding[1] and _hash(original)==binding[0]:
                position=self._cached_original_position(identifier,binding)
        if position is None:
            core=decode_core(original,self.anchor,check=check)
            position=_mining_position(identifier,core)
        job=self._verify_retained_solution(identifier,position,value['work'],single=single,check=check)
        return core,job

    def _verify_retained_solution(self,identifier,position,solution,*,single,check):
        if not isinstance(solution,dict) or not isinstance(solution.get('job'),dict):
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        check()
        context=unpack(self._retained_work_context(identifier))
        if (not isinstance(context,dict) or set(context)!={'packet','prefix'}
                or not isinstance(context['prefix'],list) or len(context['prefix'])>7
                or any(type(item) is not str or not wire.HASH.fullmatch(item) for item in context['prefix'])
                or len(set(context['prefix']))!=len(context['prefix'])):
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        if single and context['prefix']:raise ValueError('GG_PROTOCOL_SINGLE_BROADCAST_CORE_REQUIRED')
        job=solution['job']
        prefix=[self._retained_prefix_position(earlier,check) for earlier in context['prefix']]
        expected=protocol._derive_protected_block_job(position,context['packet'],self.anchor,
            job.get('worker_key'),job.get('share_target'),prefix=prefix,binary=self.node.binary,stamp=self.node._stamp)
        if job!=expected.document() or not economy.verify_work(job,solution,int(context['packet']['state']['height'])).network_work:
            raise ValueError('GG_PROTOCOL_WORK_STORE')
        return job

    def mine(self,identifier,*,attempts=65536,start=None,check=lambda:None,search=None,prefix_wire_bytes=0,
             defer_compute_wait=False):
        with self.profile._lock:
            result,_=self._mine_locked(identifier,attempts,start,check,search=search,prefix_wire_bytes=prefix_wire_bytes,
                defer_compute_wait=defer_compute_wait)
            return result

    def mine_and_submit_exact(self,key,identifier,*,attempts=65536,use_retained=False,check=lambda:None,
                              claim_creator_payments=None):
        """Mine one protected unsent original and confirm live context before sending."""
        if claim_creator_payments is not None and not callable(claim_creator_payments):
            raise ValueError('GG_PROTOCOL_BROADCAST_CALLBACK')
        protocol._hash(identifier)
        with self.profile._lock:
            pending=self.pending_broadcasts(key)
            if (identifier,'UNSENT') not in pending:
                raise ValueError('GG_PAYMENT_EXISTING_ATTEMPT_READ_ONLY')
            if len(pending)!=1:
                raise ValueError('GG_PROTOCOL_SINGLE_BROADCAST_CORE_REQUIRED')
            if use_retained:
                result={'state':'DURABLE_NETWORK_WORK','block':identifier,'SDK_selected':False}
                prepared=None
            else:
                result,prepared=self._mine_locked(identifier,attempts,None,check,exact=True)
            if result['state']!='DURABLE_NETWORK_WORK':return result,None
            outcome=self._submit_pending(key,check=check,exact_block=identifier,prepared=prepared,
                local_attempts=attempts,claim_creator_payments=claim_creator_payments)
            if prepared is not None and outcome['state'] in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','WORK_EXHAUSTED',
                                                             'WAITING_FOR_RESOURCE_BUDGET'):
                state=deepcopy(self.profile._meta['protocol_producer'])
                _require_unsent(state,identifier)
                check();self._check();self._save(state,self._stage_local_work(state,identifier,prepared[:5]))
            return result,outcome

    def _retained_mining_work(self,identifier,check=lambda:None):
        state=self.profile._meta['protocol_producer']
        if _validate_broadcast(state).get(identifier)!='UNSENT':return None,None
        retained=self.profile._db.execute('SELECT length(wire) FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
        if retained is None:return None,None
        if not 0<retained[0]<=wire.MAX_RAW:raise ValueError('GG_PROTOCOL_WORK_STORE')
        raw=bytes(self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()[0])
        if _hash(raw)!=state['work'].get(identifier):raise ValueError('GG_PROTOCOL_WORK_STORE')
        _,_,job=self._checked_work_details(identifier,raw,check=check)
        return raw,job

    def _mining_window_options(self,wire_bytes,prefix_wire_bytes=0):
        transport_ns=0;assumed_elapsed_ns=0
        period=int(self.anchor['genesis']['protocol']['economics']['epoch_seconds'])
        claim_reserve=submission_claim_reserve_ns(period)
        budget=getattr(self.node,'work_budget',None)
        if budget is not None:
            minimum_wire_bytes=prefix_wire_bytes+wire_bytes
            rate=budget.submission_transport_rate()
            if prefix_wire_bytes:
                # Consider even the most favorable bounded reserve discount.
                # If this cannot fit, let the caller offer the ready prefix.
                assumed_elapsed_ns=period*10**9
            if prefix_wire_bytes or minimum_wire_bytes<=submission_wire_limit(period,rate):
                transport_ns=submission_wire_time_ns(minimum_wire_bytes,rate)
                if not prefix_wire_bytes:
                    claim_reserve=submission_claim_reserve_ns(period,head_transport_ns=transport_ns)
        return {'submission_transport_ns':transport_ns,'reserved_work_elapsed_ns':assumed_elapsed_ns,
                'claim_reserve_ns':claim_reserve}

    def _retained_head_mining_window(self,identifier,packet,now_ns,*,record=None,check=lambda:None):
        """Estimate only the earliest window for an unreserved retained head."""
        with self.profile._lock:
            _,length,retained=self._original_binding(identifier)
            if retained is None or length!=retained or not 0<length<=wire.MAX_RAW:return None
            options=self._mining_window_options(4*((length+2)//3))
            if record is not None and packet['state']['protocol'].get('previous_producer_work') is not None:
                raw,job=self._retained_mining_work(identifier,check)
                if job is not None:
                    sequence=self._verified_position(identifier,check).sequence
                    window=_previous_job_window(job,lambda:_solution_wire(raw),packet,record,sequence,self.anchor,now_ns,**options)
                    if window is not None:return window
            if not options['submission_transport_ns']:return None
        return assess_work_window(packet,self.anchor,now_ns=now_ns,submission=True,**options)

    def _mine_locked(self,identifier,attempts,start,check,*,exact=False,search=None,prefix_wire_bytes=0,
                     defer_compute_wait=False):
        check();core_bytes,core,position=self._read_authenticated_original(identifier,check);check()
        key=position.producer
        verified=self._work_verification
        epoch=getattr(self.node,'_node',None) if exact or verified is not None else None
        old_raw,old=self._retained_mining_work(identifier,check)
        window_options=self._mining_window_options(_encoded_wire_bytes(core_bytes),prefix_wire_bytes)

        def work_window(candidate):
            return assess_work_window(candidate,self.anchor,now_ns=time.time_ns(),submission=True,**window_options)

        # The protected original and retained wrapper have been checked. A
        # Keep the verified creator record for the same native head. Normal
        # mining can also reuse it after a heartbeat if the committed work
        # context still matches. Submission performs its own live checks.
        cached = verified.get('view') if verified is not None else None
        reconciled = verified.get('reconciled') if verified is not None else None
        previous = None
        previous_reservation = None
        if epoch is not None and cached is not None and cached[0]==key and cached[1][0] is epoch:
            previous=cached[1][1:3]
            previous_reservation=cached[1][3]
        if previous is None and epoch is not None and reconciled is not None and reconciled[0]==key and reconciled[1] is epoch:
            previous=reconciled[2:]
        packet = None
        reserved_at = None
        if previous is not None and (previous_window:=work_window(previous[0]))['ready']:
            previous_packet,previous_record=previous
            signed = previous_packet['signed_header']
            tip = (previous_window['certificate_height'], signed['commit']['block_id']['hash'].lower())
            options={}
            if not exact:
                options['work_view']=(previous_packet,previous_window['last_work_height'])
            try:
                reusable=self.node.check_broadcast_ready(expected_head=(epoch,tip),**options)
            except TimeoutError:
                check()
                reusable=False
            if reusable:
                check()
                self._check()
                # The readiness RPC can spend the rest of this certificate's
                # window. Reconcile once through the verified live path before
                # giving up on this still-unsent original.
                if work_window(previous_packet)['ready']:
                    packet, record = previous_packet, previous_record
                    # Each successor using the same certificate contributes
                    # to the elapsed work of this locked prefix.
                    reserved_at = previous_reservation
        if packet is None:
            packet, record = self.reconcile(key)
        if position.sequence<=int(record['sequence']):
            return {'state':'SDK_SELECTED','block':identifier,'payments_executed_asserted':False},None
        _require_unsent(self.profile._meta['protocol_producer'],identifier)
        ready={'state':'DURABLE_NETWORK_WORK','block':identifier,'SDK_selected':False}
        if old is not None and _previous_job_window(old,lambda:_solution_wire(old_raw),packet,record,
                position.sequence,self.anchor,time.time_ns(),**window_options) is not None:
            return {**ready,'encoded_wire_bytes':_encoded_wire_bytes(old_raw)},None
        if reserved_at is None:reserved_at=time.monotonic_ns()
        window=work_window(packet)
        if not window['ready']:return _window_wait(window,identifier),None
        view=(epoch,packet,record,reserved_at) if epoch is not None else None
        if verified is not None and view is not None and verified['reuse_live_head']:
            verified['view']=(key,view)
        rows=self._pending(key,int(record['sequence']));prefix=[];ids=[]
        for previous,_,_ in rows:
            if previous==identifier:break
            prefix.append(self._verified_position(previous,check));ids.append(previous)
        worker=self.profile.signers()[0]
        job=protocol._derive_protected_block_job(position,packet,self.anchor,worker.pubkey().hex(),
            packet['state']['protocol']['work_target'],prefix=prefix,verified_creator=record)
        document=job.document()
        if old is not None:
            retained_ready={**ready,'encoded_wire_bytes':_encoded_wire_bytes(old_raw)}
            if old==document:return retained_ready,None
            # A pool worker may have solved this same immutable core.
            old_target=old['share_target']
            if type(old_target) is str and wire.HASH.fullmatch(old_target) and old_target>=document['network_target']:
                expected=protocol._derive_protected_block_job(position,packet,self.anchor,old['worker_key'],old_target,
                    prefix=prefix,verified_creator=record)
                if old==expected.document():return retained_ready,None
        if defer_compute_wait:
            attempts,retry=search.available_batch(attempts)
            if not attempts:
                return {'state':'WAITING_FOR_RESOURCE_BUDGET','reason':'COMPUTE_BUDGET_WAIT',
                        'retry_after_seconds':retry,'block':identifier,'payments_executed_asserted':False},None
        original=core if exact and core is not None else core_bytes
        result,work=self._solve_local_work(identifier,original,
            packet,worker,document,ids,attempts,start,check,search=search,exact=exact)
        if work is None:return result,None
        if not exact:
            state=deepcopy(self.profile._meta['protocol_producer'])
            check();self._save(state,self._stage_local_work(state,identifier,work))
            if verified is not None:
                _,digest,_,job,context=work
                verified[identifier]=((digest,_hash(context)),(key,position.sequence,job),not ids)
        return {**ready,'encoded_wire_bytes':_encoded_wire_bytes(work[0])},(*work,view)

    def _solve_local_work(self,identifier,original,packet,worker,document,ids,attempts,start,check,*,search=None,exact=False):
        job_hash=_hash(pack(document));cursor=self._mining_cursors.get(identifier)
        if start is None:
            if cursor is not None and cursor[0]==job_hash and cursor[2]:raise ValueError('GG_PROTOCOL_WORK_NONCE_SPACE_EXHAUSTED')
            start=cursor[1] if cursor is not None and cursor[0]==job_hash else 0
        budget=getattr(self.node,'work_budget',None)
        with budget.working() if budget is not None else nullcontext():
            solution,next_nonce,exhausted=economy.mine_work(document,worker,start,attempts,check=check,**({'search':search} if search is not None else {}))
        self._mining_cursors[identifier]=(job_hash,next_nonce,exhausted)
        if solution is None:
            return {'state':'WORK_EXHAUSTED','block':identifier,'next_nonce':str(next_nonce),'nonce_space_exhausted':exhausted},None
        if not economy.verify_work(document,solution,int(packet['state']['height'])).network_work:
            raise ValueError('GG_PROTOCOL_NETWORK_WORK_REQUIRED')
        if type(original) is bytes:
            raw=_pack_verified_work(original,solution)
            core=unpack(original) if exact else None
        else:
            core=original
            raw=pack({**core,'work':solution})
        if len(raw)>wire.MAX_RAW:raise ValueError('GG_PROTOCOL_WORK_STORE')
        digest=_hash(raw);context=pack({'packet':packet,'prefix':ids})
        return None,(raw,digest,core,document,context)

    def _stage_local_work(self,state,identifier,work):
        raw,digest,_,_,context=work
        state['work'][identifier]=digest
        def retain():
            self.profile._db.execute('INSERT OR REPLACE INTO protocol_work VALUES(?,?,?)',(identifier,context,raw))
        return retain

    def work_manifest(self,identifier,job):
        with self.profile._lock:
            self._check()
            _require_unsent(self.profile._meta['protocol_producer'],identifier)
            if type(job) is not protocol.CertifiedMiningJob:raise ValueError('GG_MINING_CERTIFIED_CONTEXT_REQUIRED')
            _,core=self._verified_original(identifier);key=core['body']['producer_key'];document=job.document()
            if document['payload_root']!=identifier or document['genesis_hash']!=self.anchor['genesis_hash']:raise ValueError('GG_MINING_WORK_MANIFEST_CONTEXT')
            body={'block':identifier,'genesis_hash':self.anchor['genesis_hash'],'job':document,'producer_key':key,
                'schema':'gg.financial.work-manifest.v1','sequence':core['body']['sequence']}
            signer=self.profile.signers()[1][self.profile._meta['protocol_producer']['producer_keys'].index(key)]
            return {'body':body,'signature':signer.sign_message(b'GG-FINANCIAL-WORK-MANIFEST-v1\0'+pack(body)).hex()}

    def attach_work(self,identifier,solution,*,expected_job=None,check=lambda:None,packet=None):
        """Retain an independently checked worker solution for an owned core."""
        with self.profile._lock:
            check();self._check();issued=None
            if expected_job is not None:
                if type(expected_job) is not protocol.CertifiedMiningJob:raise ValueError('GG_MINING_CERTIFIED_CONTEXT_REQUIRED')
                issued=expected_job.document()
                if issued['payload_root']!=identifier:raise ValueError('GG_MINING_WORK_INVALID')
                # Cryptographic validity precedes stale classification. A newer
                # SDK epoch can never turn a forged share into retryable work.
                economy.verify_work(issued,solution,int(issued['state_height']))
            _,core=self._verified_original(identifier,check=check);key=core['body']['producer_key']
            packet,record=self.reconcile(key,packet=packet,check=check) if packet is not None else self.reconcile(key)
            if issued is not None and _work_context_changed(issued,packet,record,int(core['body']['sequence'])):raise ValueError('GG_POOL_JOB_STALE')
            if int(core['body']['sequence'])<=int(record['sequence']):return {'state':'SDK_SELECTED','block':identifier,'payments_executed_asserted':False}
            _require_unsent(self.profile._meta['protocol_producer'],identifier)
            if not isinstance(solution,dict) or not isinstance(solution.get('job'),dict):raise ValueError('GG_MINING_WORK_INVALID')
            job=protocol.derive_block_job(core,packet,self.anchor,key,solution['job'].get('worker_key'),solution['job'].get('share_target'),binary=self.node.binary,stamp=self.node._stamp)
            share=economy.verify_work(job.document(),solution,int(packet['state']['height']))
            if not share.network_work:raise ValueError('GG_PROTOCOL_NETWORK_WORK_REQUIRED')
            raw=pack({**core,'work':solution})
            if len(raw)>wire.MAX_RAW:raise ValueError('GG_PROTOCOL_WORK_STORE')
            state=deepcopy(self.profile._meta['protocol_producer']);state['work'][identifier]=_hash(raw)
            context=pack({'packet':packet,'prefix':[]})
            def retain():self.profile._db.execute('INSERT OR REPLACE INTO protocol_work VALUES(?,?,?)',(identifier,context,raw))
            check();self._save(state,retain)
            return {'state':'DURABLE_NETWORK_WORK','block':identifier,'SDK_selected':False}

    def submit_pending(self,key,*,before_broadcast=None,check=None,packet=None,exact_block=None,max_blocks=8,
                       claim_creator_payments=None):
        if before_broadcast is not None and not callable(before_broadcast):
            raise ValueError('GG_PROTOCOL_BROADCAST_CALLBACK')
        if check is not None and not callable(check):raise ValueError('GG_PROTOCOL_BROADCAST_CHECK')
        if type(max_blocks) is not int or not 1<=max_blocks<=8:
            raise ValueError('GG_PROTOCOL_BROADCAST_PREFIX_LIMIT')
        if exact_block is not None:protocol._hash(exact_block)
        return self._submit_pending(key,before_broadcast=before_broadcast,check=check,packet=packet,
            exact_block=exact_block,max_blocks=max_blocks,claim_creator_payments=claim_creator_payments)

    def _submit_pending(self,key,*,before_broadcast=None,check=None,packet=None,exact_block=None,prepared=None,
                        local_attempts=None,max_blocks=8,claim_creator_payments=None):
        from backend.gg_protocol_node import OwnedProtocolNode
        if claim_creator_payments is not None and not callable(claim_creator_payments):
            raise ValueError('GG_PROTOCOL_BROADCAST_CALLBACK')
        budget=getattr(self.node,'work_budget',None)
        with self.profile._lock, budget.working() if budget is not None else nullcontext():
            if check is not None:check()
            self._check()
            owned_node=type(self.node) is OwnedProtocolNode
            node_epoch=self.node._node if owned_node else None
            if budget is not None:work_cpu_start=time.thread_time_ns();work_start=time.perf_counter_ns()
            staging=budget.staging_limit() if budget is not None else None
            protected_head=False
            fresh_work=prepared is not None
            refresh_allowed=packet is None
            if prepared is None and exact_block is not None and refresh_allowed and (exact_block,'UNSENT') in self.pending_broadcasts(key):
                # Authenticate this one retained original before sampling the
                # live certificate. The owner lock seals its row across
                # reconciliation. The transport guard is checked again below.
                row=self.profile._db.execute('SELECT length(wire) FROM protocol_work WHERE identifier=?',(exact_block,)).fetchone()
                if row is not None:
                    if not 0<row[0]<=wire.MAX_RAW:raise ValueError('GG_PROTOCOL_WORK_STORE')
                    raw=bytes(self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(exact_block,)).fetchone()[0])
                    digest=_hash(raw)
                    if digest!=self.profile._meta['protocol_producer']['work'].get(exact_block):raise ValueError('GG_PROTOCOL_WORK_STORE')
                    core,job=self._verified_retained_work(exact_block,raw,single=True)
                    if core['body']['producer_key']!=key:raise ValueError('GG_PROTOCOL_WORK_STORE')
                    prepared=(raw,digest,core,job,None,None)
            if check is not None:check()
            head_checked=False
            reserved_at=None
            protected=()
            period=int(self.anchor['genesis']['protocol']['economics']['epoch_seconds'])
            claim_reserve=submission_claim_reserve_ns(period)
            window_job=None
            def current_window(view,wire_bytes=0,*,before_claim=False):
                elapsed=max(0,time.monotonic_ns()-reserved_at) if reserved_at is not None else 0
                transport_ns=submission_wire_time_ns(wire_bytes,budget.submission_transport_rate()) if wire_bytes and budget is not None else 0
                return assess_work_window(view,self.anchor,now_ns=time.time_ns(),submission=True,
                    reserved_work_elapsed_ns=elapsed,submission_transport_ns=transport_ns,
                    claim_reserve_ns=claim_reserve if before_claim else 0,
                    **({'retained_job':window_job} if window_job is not None else {}))
            view=prepared[5] if prepared is not None else None
            cached_view=(getattr(self,'_work_verification',None) or {}).get('view')
            if view is None and cached_view is not None and cached_view[0]==key:view=cached_view[1]
            if view is not None and type(self.node) is OwnedProtocolNode:
                epoch,mining_packet,mining_record,reserved_at=view
                signed=mining_packet['signed_header']
                tip=(mining_packet['state']['height']+1,signed['commit']['block_id']['hash'].lower())
                window=current_window(mining_packet,before_claim=True)
                if window['ready']:
                    head_checked=self.node.check_broadcast_ready(expected_head=(epoch,tip),
                        work_view=(mining_packet,window['last_work_height']))
                if head_checked:packet,record=mining_packet,mining_record
            if not head_checked:
                reserved_at=None
                if prepared is None and refresh_allowed and exact_block is None and before_broadcast is None:
                    # Authenticate the existing immutable UNSENT prefix before
                    # sampling the short-lived SDK certificate. The owner lock
                    # seals these rows until reconcile and the final window check.
                    protected=self.pending_broadcasts(key)
            deferred=bool(protected) and all(state=='UNSENT' for _,state in protected)
            if deferred:
                pending=[identifier for identifier,_ in protected]
            else:
                if not head_checked:
                    packet,record=self.reconcile(key,packet=packet,check=check) if packet is not None else self.reconcile(key)
                pending=[identifier for identifier,_,_ in self._pending(key,int(record['sequence']))]
            blocks=[];ready=[];jobs=[];size=0
            if before_broadcast is not None and len(pending)>1:
                raise ValueError('GG_PROTOCOL_SINGLE_BROADCAST_CORE_REQUIRED')
            if exact_block is not None and pending and pending!=[exact_block]:
                raise ValueError('GG_PROTOCOL_SINGLE_BROADCAST_CORE_REQUIRED')
            for identifier in pending[:max_blocks]:
                if check is not None:check()
                row=self.profile._db.execute('SELECT length(wire) FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
                if row is None and not fresh_work:break
                length=len(prepared[0]) if prepared is not None else row[0]
                if size+length>wire.MAX_RAW:break
                if staging is not None:
                    required=wire.work_submission_staging_bytes(size+length)
                    if required>staging:
                        if blocks:break
                        staging=budget.staging_limit(protected_bytes=required)
                        if required>staging:
                            return {'state':'WORK_EXCEEDS_RESOURCE_BUDGET','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                        protected_head=True
                _require_unsent(self.profile._meta['protocol_producer'],identifier)
                if prepared is not None:
                    raw,digest,core,job,context,_=prepared
                    if fresh_work and core_id(core)!=identifier:
                        raise ValueError('GG_PROTOCOL_WORK_STORE')
                    if not fresh_work and (row[0]!=len(raw) or digest!=self.profile._meta['protocol_producer']['work'].get(identifier)):
                        raise ValueError('GG_PROTOCOL_WORK_STORE')
                    creator,sequence=core['body']['producer_key'],int(core['body']['sequence'])
                else:
                    raw=bytes(self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()[0])
                    if _hash(raw)!=self.profile._meta['protocol_producer']['work'].get(identifier):raise ValueError('GG_PROTOCOL_WORK_STORE')
                    creator,sequence,job=self._checked_work_details(identifier,raw,single=before_broadcast is not None or exact_block is not None)
                if creator!=key:raise ValueError('GG_PROTOCOL_WORK_STORE')
                size+=len(raw)
                blocks.append(base64.b64encode(raw).decode('ascii'))
                ready.append(identifier)
                jobs.append((job,sequence,_solution_wire(raw)))
            if deferred:
                packet,record=self.reconcile(key,check=check) if check is not None else self.reconcile(key)
                if self.pending_broadcasts(key)!=protected:
                    return {'state':'STALE_WORK_NOT_BROADCAST','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
            if not blocks:return {'state':'NO_READY_WORK','SDK_selected':False}
            window=current_window(packet)
            if refresh_allowed and current_window(packet,before_claim=True)['reason']=='CERTIFICATE_TOO_OLD':
                # The exact retained wrappers were authenticated above, under
                # the owner lock. Fetch a new live proof after that work.
                newer,new_record=self.reconcile(key,check=check) if check is not None else self.reconcile(key)
                if new_record!=record:
                    # Reconciliation may retire originals. Rebuild from the
                    # protected queue before making any transport claim.
                    return {'state':'STALE_WORK_NOT_BROADCAST','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                packet=newer;head_checked=False;reserved_at=None
                window=current_window(packet)
            replacement=prepared[:5] if fresh_work else None
            first_stale=None
            for index,(job,sequence,solution_wire) in enumerate(jobs):
                stale=_work_context_changed(job,packet,record,sequence)
                previous=stale and _previous_job_window(job,lambda:solution_wire,packet,record,
                    sequence,self.anchor,time.time_ns()) is not None
                if index==0 and previous:
                    window_job=job
                if stale and not previous or previous!=(window_job is not None):
                    first_stale=index
                    break
            window=current_window(packet)
            if not window['ready']:return _window_wait(window)
            if first_stale==0:
                if local_attempts is None or prepared is None or ready!=[exact_block]:
                    return {'state':'STALE_WORK_NOT_BROADCAST','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                # Renew only the work wrapper of the exact unsent original.
                # This view already passed SDK verification and reconciliation.
                worker=self.profile.signers()[0]
                job=protocol._derive_block_job(core,packet,self.anchor,key,worker.pubkey().hex(),
                    packet['state']['protocol']['work_target'],verified_creator=record).document()
                result,replacement=self._solve_local_work(exact_block,core,packet,worker,job,[],local_attempts,None,check)
                if replacement is None:return result
                blocks=[base64.b64encode(replacement[0]).decode('ascii')]
            elif first_stale is not None:
                # A successor's work must include the earlier creator
                # positions. Keep the valid prefix and leave the rest unsent.
                blocks=blocks[:first_stale];ready=ready[:first_stale]
            commitment=packet['state']['financial_dag'];batch={'blocks':blocks,'genesis_hash':self.anchor['genesis_hash'],
                'previous':_hash(financial.DOMAIN+b'DAG-COMMITMENT\0'+pack(commitment)),'schema':'gg.financial-dag.batch.v2',
                'sequence':str(int(commitment['checkpoint'])+1),'source_hash':financial.source_hash(self.anchor['genesis']['financial_dag'])}
            request=pack(batch)
            window=current_window(packet)
            if not window['ready']:return _window_wait(window)
            if owned_node:
                if self.node._node is not node_epoch:raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
                tip=(window['certificate_height'],packet['signed_header']['commit']['block_id']['hash'].lower())
                if not self.node.check_broadcast_ready(expected_head=(node_epoch,tip),submission_window=window):
                    return {'state':'STALE_WORK_NOT_BROADCAST','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                window=current_window(packet)
                if not window['ready']:return _window_wait(window)
            if budget is not None:
                # Each additional base64 string contributes quotes and a comma.
                sizes_after_first=tuple(len(block)+3 for block in blocks[1:])
                sizes=tuple(accumulate(sizes_after_first,initial=len(request)-sum(sizes_after_first)))
                # Even a full period cannot carry more than this, including
                # the maximum allowance for an already reserved work attempt.
                rate=budget.submission_transport_rate()
                wire_limit=submission_wire_limit(period,rate,reserved_work_elapsed_ns=period*10**9)
                if sizes[0]>wire_limit:
                    return {'state':'WORK_EXCEEDS_RESOURCE_BUDGET','blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                claim_reserve=submission_claim_reserve_ns(period,head_transport_ns=submission_wire_time_ns(sizes[0],rate))
                eligible=bisect_right(sizes,wire_limit)
                while eligible:
                    window=current_window(packet,sizes[eligible-1],before_claim=True)
                    if window['ready']:break
                    if window['reason']!='EPOCH_HEADROOM':return _window_wait(window)
                    eligible-=1
                if not eligible:return _window_wait(window)
                options={'protected_head':True} if protected_head else {}
                count,wait=budget.affordable_submission_prefix(sizes[:eligible],**options)
                if wait is not None:return {'state':wait,'blocks':0,'SDK_selected':False,'payments_executed_asserted':False}
                sizes=sizes[:count]
                if count<len(blocks):
                    blocks=blocks[:count];ready=ready[:count]
                    batch['blocks']=blocks;request=pack(batch)
            # Framing and connecting the owned socket do not send any payment
            # data. Claim the exact request after those steps and before POST.
            # Once a claim starts, failure never clears the protected marker.
            state=deepcopy(self.profile._meta['protocol_producer'])
            for identifier in ready:
                _require_unsent(state,identifier);state['broadcast'][identifier]='ATTEMPTED'
            if check is not None:check()
            window=current_window(packet,len(request),before_claim=True)
            if not window['ready']:return _window_wait(window)
            observer=(self._work_verification or {}).get('observe_submission')
            journal_elapsed=None
            journal_state='INTERRUPTED'
            post_start=None
            rpc_end=None
            rpc_state='INTERRUPTED'
            claim_started=post_ready=False
            def check_window():
                reserved=current_window(packet,len(request),before_claim=True)
                if not reserved['ready']:raise _BroadcastDeferredBeforeClaim(_window_wait(reserved))
            def claim_post():
                nonlocal claim_started,post_ready,journal_elapsed,journal_state,post_start
                if check is not None:check()
                if claim_started:raise ValueError('GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED')
                self._check()
                if budget is None:check_window()
                else:
                    # The request body is fixed after framing. Recheck all of
                    # its bytes under the current resource budget before claim.
                    _,wait=budget.reserve_submission_prefix(sizes,require_full=True,before_debit=check_window,**options)
                    if wait is not None:raise _BroadcastDeferredBeforeClaim(
                        {'state':wait,'blocks':0,'SDK_selected':False,'payments_executed_asserted':False})
                claim_started=True
                journal_start=time.monotonic_ns() if observer is not None else None
                try:
                    if replacement is None:self._save(state)
                    else:self._save(state,self._stage_local_work(state,exact_block,replacement))
                    if before_broadcast is not None:before_broadcast()
                    if claim_creator_payments is not None:claim_creator_payments(tuple(ready))
                    journal_state='COMPLETED'
                finally:
                    if journal_start is not None:journal_elapsed=time.monotonic_ns()-journal_start
                if check is not None:check()
                if not current_window(packet,len(request))['ready']:
                    raise ValueError('GG_PROTOCOL_BROADCAST_WINDOW_EXPIRED_AFTER_CLAIM')
                post_ready=True
                if observer is not None:post_start=time.monotonic_ns()
            rpc_start=time.monotonic_ns() if observer is not None else None
            try:
                if owned_node:response=self.node._rpc('broadcast_tx_sync',request,before_post=claim_post)
                else:
                    claim_post()
                    response=self.node._rpc('broadcast_tx_sync',request)
                rpc_state='COMPLETED'
            except _BroadcastDeferredBeforeClaim as error:
                return error.result
            except BroadcastPreviouslySeen:
                if not post_ready:raise
                rpc_state='COMPLETED'
                return {'state':'BROADCAST_PREVIOUSLY_SEEN','blocks':len(blocks),'SDK_selected':False,'payments_executed_asserted':False}
            except TimeoutError as error:
                if not post_ready:raise
                rpc_state='RESPONSE_TIMEOUT'
                raise BroadcastResponseTimeout(len(blocks)) from error
            except (OSError,HTTPException) as error:
                if not post_ready:raise
                rpc_state='RESPONSE_LOST'
                raise BroadcastResponseLost(len(blocks),error) from error
            else:
                if observer is not None:rpc_end=time.monotonic_ns()
                if not post_ready:raise ValueError('GG_PROTOCOL_BROADCAST_GUARD_NOT_RUN')
                code=int(response.get('code',1))
                if budget is not None and code==0:
                    budget.observe_submission(len(request),time.thread_time_ns()-work_cpu_start,time.perf_counter_ns()-work_start)
                result={'state':'MEMPOOL_ACCEPTED' if code==0 else 'MEMPOOL_REJECTED','blocks':len(blocks),'SDK_selected':False,'payments_executed_asserted':False}
                if type(response.get('code')) in (int,str) and 0<=code<=0xffffffff:
                    result['mempool_code']=code
                reason=response.get('log')
                if (type(reason) is str and reason.startswith('GG_') and len(reason)<=128
                        and all('A'<=char<='Z' or '0'<=char<='9' or char=='_' for char in reason)):
                    result['mempool_reason']=reason
                return result
            finally:
                if observer is not None:
                    # Publish only after the guarded transport call, outside the
                    # claim-to-POST window and the resource estimator's sample.
                    if rpc_end is None:rpc_end=time.monotonic_ns()
                    rpc_elapsed=rpc_end-(rpc_start if post_start is None else post_start)
                    phases=(('JOURNAL_CLAIM',journal_state,journal_elapsed),
                            ('SUBMISSION_RPC',rpc_state if post_ready else 'NOT_RELEASED',rpc_elapsed))
                    for phase,phase_state,elapsed in phases:
                        if elapsed is None:continue
                        try:observer(phase,{'state':phase_state,'elapsed_ns':elapsed,'prepared_blocks':len(ready)})
                        except Exception:pass  # A telemetry failure cannot change a transport outcome.

    def close(self):
        self._closed=True
        self._verified_epoch_positions.clear()
        self._attempted_work_diagnostics.clear()
