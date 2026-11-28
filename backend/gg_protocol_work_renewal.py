"""One protected transport attempt per renewed work envelope.

The manual path reviews an exact original. A running paid producer can use
the same verifier for an original issued during that run. The signed core,
original work and submission markers remain durable. Each renewed envelope
is journaled before transport.
"""
import base64
from contextlib import contextmanager,ExitStack,nullcontext
from copy import deepcopy
from dataclasses import dataclass
import hashlib
from http.client import HTTPException
from pathlib import Path
import time

from backend import gg_financial_protocol as protocol,gg_financial_economy as economy
from backend import gg_financial_wire as wire,gg_financial_dag as financial
from backend.gg_node_store import pack,unpack,OPTIONAL_META_LIMITS
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_protocol_work_window import (
    assess_work_window,submission_claim_reserve_ns,submission_wire_limit,submission_wire_time_ns,
)

SCHEMA='gg.protocol.own-producer.v3'
RECORD_SCHEMA='gg.protocol.work-renewal.v1'
LEGACY_RECORD_SCHEMA='gg.protocol.work-renewal.v2'
MAX_RECORDS=8
MAX_BYTES=512*1024
JOB_DOMAIN=b'GG-PROTOCOL-WORK-RENEWAL-JOB-v1\0'
_TOKEN=object()
_FIELDS={'schema','core_id','previous_wrapper_hash','wrapper_hash','job_digest','context','solution','state'}
_WINDOW_ERRORS=('GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW','GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE')


class _WindowUnavailable(ValueError):
    def __init__(self,code,retry_at_ns,*,window=None,phase=None):
        super().__init__(code)
        self.retry_at_ns=retry_at_ns
        self.window=window
        self.phase=phase


def _producer_module():
    from backend import gg_protocol_producer
    return gg_protocol_producer


def _hash(raw):return hashlib.sha256(raw).hexdigest()
def _job_digest(job):return _hash(JOB_DOMAIN+pack(job))


def _require(value,code='GG_PROTOCOL_WORK_RENEWAL_STORE'):
    if not value:raise ValueError(code)


def _tip(packet,trust):
    fields=protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())
    return list(certificate_tip({name:packet[name] for name in fields},trust))


def _floor(previous,tip):
    if previous is not None:
        _require(tip[0]>=previous[0],'GG_PROTOCOL_WORK_RENEWAL_PROOF_REWIND')
        _require(tip[0]!=previous[0] or tip==previous,'GG_PROTOCOL_WORK_RENEWAL_PROOF_CONFLICT')


def _original_rows(profile,identifier):
    row=profile._db.execute('SELECT producer,sequence,wire_hash,wire_bytes,core FROM protocol_cores WHERE identifier=?',(identifier,)).fetchone()
    _require(row is not None and type(row[4]) is bytes and 0<len(row[4])<=wire.MAX_RAW,
        'GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED')
    work=profile._db.execute('SELECT length(packet),length(wire),packet,wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
    _require(work is not None and type(work[2]) is bytes and type(work[3]) is bytes
        and 0<work[0]<=256*1024 and 0<work[1]<=wire.MAX_RAW,
        'GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED')
    return row,work[2:]


def _authenticate_original(state,trust,identifier,rows,*,binary,stamp,check):
    p=_producer_module();check()
    row,work=rows
    key,sequence,digest,size,raw=row
    core=p.decode_core(raw,trust,authenticate_accounts=True,check=check)
    _require(len(raw)==size and _hash(raw)==digest and p._core_digest(raw)==identifier
        and core['body']['producer_key']==key and key in state['producer_keys'] and int(core['body']['sequence'])==sequence)
    context=unpack(bytes(work[0]));old_raw=bytes(work[1]);wrapped=unpack(old_raw)
    _require(type(context) is dict and set(context)=={'packet','prefix'} and type(context['prefix']) is list
        and len(context['prefix'])<=7 and type(wrapped) is dict and set(wrapped)=={'body','signature','work'}
        and {'body':wrapped['body'],'signature':wrapped['signature']}==core
        and state['work'].get(identifier)==_hash(old_raw))
    solution=wrapped['work'];job=solution['job']
    expected=protocol._derive_protected_block_job(p._mining_position(identifier,core),context['packet'],trust,job['worker_key'],job['share_target'],
        binary=binary,stamp=stamp).document()
    share=economy.verify_work(expected,solution,int(context['packet']['state']['height']))
    _require(share.network_work is True)
    check()
    return core,old_raw,job


def _original(profile,state,trust,identifier,*,binary=None,stamp=None,check=lambda:None):
    """Authenticate retained bytes during cold journal validation."""
    check()
    return _authenticate_original(state,trust,identifier,_original_rows(profile,identifier),
        binary=binary,stamp=stamp,check=check)


def _require_next(core,record,owner_key):
    body=core['body'];invite=record['invite']['body']
    _require(invite['owner_peer_key']==owner_key and invite['producer_key']==body['producer_key']
        and int(body['sequence'])==int(record['sequence'])+1
        and protocol.extends_creator(body['parents'],int(body['rank']),record['head'],int(record['rank'])),
        'GG_PROTOCOL_WORK_RENEWAL_NOT_NEXT_CORE')


def _exact_next(core,packet,trust,owner_key,*,binary=None,stamp=None):
    key=core['body']['producer_key'];selector={'namespace':'producers','key':key}
    verified=protocol.verify_selected(packet,trust,registry=selector,binary=binary,stamp=stamp)
    _require(verified.get('financial_registry_exists') is True,'GG_PROTOCOL_WORK_RENEWAL_PRODUCER_PROOF')
    record=unpack(base64.b64decode(verified['financial_registry_value'],validate=True))
    _require_next(core,record,owner_key)
    return record


def validate_records(profile,state,trust,*,binary=None,stamp=None,check=lambda:None):
    """Cold validation of every unresolved immutable renewal and predecessor link.

    Certified selection may retire a core's rows together with its original
    work. Capacity never evicts an unresolved record.
    """
    if state.get('schema')!=SCHEMA:
        _require('renewals' not in state)
        return True
    rows=state.get('renewals')
    _require(type(rows) is list and len(rows)<=MAX_RECORDS and len(pack(rows))<=MAX_BYTES)
    _require(state['anchor']==trust and state['owner_key']==profile.descriptor()['public_keys'][0]
        and state['producer_keys']==profile.descriptor()['public_keys'][1:])
    original={};latest={};jobs=set();floor=None
    for row in rows:
        check()
        _require(type(row) is dict and set(row)==_FIELDS and row['state']=='ATTEMPTED')
        for name in ('core_id','previous_wrapper_hash','wrapper_hash','job_digest'):
            _require(type(row[name]) is str and wire.HASH.fullmatch(row[name]) is not None)
        identifier=row['core_id']
        submission=state['broadcast'].get(identifier)
        _require((row['schema'],submission) in ((RECORD_SCHEMA,'ATTEMPTED'),(LEGACY_RECORD_SCHEMA,'LEGACY_UNKNOWN')))
        if identifier not in original:
            original[identifier]=_original(profile,state,trust,identifier,binary=binary,stamp=stamp,check=check)
        core,old_raw,old_job=original[identifier]
        previous=latest.get(identifier,(_hash(old_raw),old_job))
        _require(row['previous_wrapper_hash']==previous[0] and row['wrapper_hash']!=previous[0])
        context=row['context']
        _require(type(context) is dict and set(context)=={'packet','prefix'} and context['prefix']==[]
            and type(context['packet']) is dict and len(pack(context['packet']))<=256*1024)
        packet=context['packet'];record=_exact_next(core,packet,trust,state['owner_key'],binary=binary,stamp=stamp)
        if submission=='LEGACY_UNKNOWN':
            _require(int(packet['state']['height'])>int(previous[1]['expires_height']),
                'GG_PROTOCOL_WORK_RENEWAL_LEGACY_WORK_NOT_EXPIRED')
        solution=row['solution'];job=solution['job']
        _require(job['worker_key']==state['owner_key'])
        expected=protocol.derive_block_job(core,packet,trust,core['body']['producer_key'],state['owner_key'],
            packet['state']['protocol']['work_target'],prefix=[],binary=binary,stamp=stamp).document()
        share=economy.verify_work(expected,solution,int(packet['state']['height']))
        _require(share.network_work is True and row['job_digest']==_job_digest(expected)
            and row['job_digest'] not in jobs and row['job_digest']!=_job_digest(old_job)
            and row['wrapper_hash']==_hash(pack({**core,'work':solution})))
        _require(_producer_module()._work_context_changed(previous[1],packet,record,int(core['body']['sequence'])),
            'GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT')
        tip=_tip(packet,trust);_floor(floor,tip);floor=tip
        latest[identifier]=(row['wrapper_hash'],expected);jobs.add(row['job_digest'])
    if floor is not None:
        _require(state.get('floor') is not None)
        _floor(floor,state['floor'])
    check()
    return True


def _repair_selected_checkpoints(profile,check):
    """Recover the coverage pointer written by the old renewal save path."""
    state=deepcopy(profile._meta['protocol_producer'])
    _require(state.get('schema')==SCHEMA,'GG_PROTOCOL_WORK_RENEWAL_REPAIR_UNSUPPORTED')
    trust=protocol.validate_pin(state['anchor']);p=_producer_module();repaired=False
    validate_records(profile,state,trust,check=check)
    for key,packet in state['selected'].items():
        check()
        first=profile._db.execute('SELECT identifier,sequence FROM protocol_cores INDEXED BY protocol_active '
            'WHERE producer=? AND core IS NOT NULL ORDER BY sequence LIMIT 1',(key,)).fetchone()
        if packet is None or first is None:continue
        current=p._registry(packet,trust,key)
        selected=int(current['sequence'])
        if selected<first[1]:continue
        row=profile._db.execute('SELECT identifier,rank FROM protocol_cores WHERE producer=? AND sequence=?',
            (key,selected)).fetchone()
        next_core=profile._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND sequence=? AND core IS NOT NULL',
            (key,selected+1)).fetchone()
        _require(row==(current['head'],int(current['rank'])) and next_core is not None and any(
            renewal['core_id']==next_core[0] and renewal['context']['packet']==packet for renewal in state['renewals']),
            'GG_PROTOCOL_WORK_RENEWAL_REPAIR_PROOF')
        earlier=next((row['context']['packet'] for row in state['renewals'] if row['core_id']==first[0]),None)
        _require(earlier is not None,'GG_PROTOCOL_WORK_RENEWAL_REPAIR_PROOF')
        predecessor=p._registry(earlier,trust,key)
        owner=current['invite']['body'];prior_owner=predecessor['invite']['body']
        _require(int(predecessor['sequence'])==first[1]-1 and _tip(earlier,trust)[0]<_tip(packet,trust)[0]
            and owner['owner_peer_key']==prior_owner['owner_peer_key']==state['owner_key']
            and owner['node_key']==prior_owner['node_key'],'GG_PROTOCOL_WORK_RENEWAL_REPAIR_PROOF')
        state['selected'][key]=deepcopy(earlier);repaired=True
    _require(repaired,'GG_PROTOCOL_WORK_RENEWAL_REPAIR_PROOF')
    return state


def _owned(producer,review=None,check=lambda:None):
    from backend.gg_protocol_node import OwnedProtocolNode
    from backend.gg_node_store import NodeProfile
    p=_producer_module();_require(type(producer) is p.ProtocolProducer,'GG_PROTOCOL_WORK_RENEWAL_OWNER')
    profile=producer.profile;node=producer.node
    _require(type(profile) is NodeProfile and type(node) is OwnedProtocolNode and node.owner is profile
        and not profile._closed and not profile._failed and profile._lease is not None and profile._db is not None
        and not producer._closed and producer.anchor==node.anchor,'GG_PROTOCOL_WORK_RENEWAL_OWNER')
    check();producer._check()
    if review is not None:
        _require(review._producer is producer and review._profile is profile and review._node is node
            and review._epoch is node._node and review._database is profile._db and review._lease==profile._lease
            and review._pin==pack(node.anchor) and review._binary==str(Path(node.binary)) and review._stamp==node._stamp,
            'GG_PROTOCOL_WORK_RENEWAL_REVIEW_FOREIGN_OR_STALE')
    return profile,node


def _fresh(packet,trust,*,phase=None,review_only=False,transport_ns=0,claim_reserve_ns=0):
    now=time.time_ns()
    window=assess_work_window(packet,trust,now_ns=now,submission=True,
        submission_transport_ns=transport_ns,claim_reserve_ns=claim_reserve_ns)
    reason=window['reason']
    retry_at=None
    if (reason in ('EPOCH_HEADROOM','CERTIFICATE_TOO_OLD') and now>=window['header_time_ns']
            and window['epoch_headroom_ns']<window['required_epoch_headroom_ns']):
        # A newer certificate in this epoch cannot increase its remaining time.
        retry_at=window['epoch_end_ns']
    if abs(now-window['header_time_ns'])>5_000_000_000 or reason=='CERTIFICATE_TOO_OLD':
        freshness_reason=('CERTIFICATE_FROM_FUTURE' if window['header_time_ns']-now>5_000_000_000
                          else 'CERTIFICATE_TOO_OLD')
        raise _WindowUnavailable('GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE',retry_at,
            window={**window,'ready':False,'reason':freshness_reason},phase=phase)
    # A fresh, authenticated creator view can bind a read-only review while
    # new work is waiting for the certified epoch or anchor to advance.
    if not (window['ready'] is True or review_only and reason in (
            'EPOCH_HEADROOM', 'WORK_ANCHOR_HEADROOM',
            'CERTIFIED_EPOCH_ADVANCE_PENDING', 'CERTIFIED_ANCHOR_ADVANCE_PENDING')):
        raise _WindowUnavailable('GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW',retry_at,window=window,phase=phase)
    return window


def _validated_state(producer,key,check):
    profile,node=_owned(producer,check=check);state=deepcopy(profile._meta['protocol_producer'])
    keys=profile.descriptor()['public_keys']
    _require(state.get('schema') in ('gg.protocol.own-producer.v2',SCHEMA)
        and state['owner_key']==keys[0] and state['producer_keys']==keys[1:]
        and key in state['producer_keys'] and state['anchor']==producer.anchor,'GG_PROTOCOL_WORK_RENEWAL_OWNER')
    validate_records(profile,state,producer.anchor,binary=node.binary,stamp=node._stamp,check=check)
    _require(len(state.get('renewals',[]))<MAX_RECORDS,'GG_PROTOCOL_WORK_RENEWAL_CAPACITY')
    return state


@dataclass(frozen=True,slots=True)
class _RetainedOriginal:
    identifier: str
    rows: tuple
    core: dict
    work_hash: str
    original_job: dict
    previous_hash: str
    previous_job: dict
    previous_solution: dict | None
    submission: str


def _prepare_original(producer,state,identifier,check,*,review=None):
    submission=state['broadcast'].get(identifier)
    _require(submission in ('ATTEMPTED','LEGACY_UNKNOWN'),'GG_PROTOCOL_WORK_RENEWAL_EXISTING_ATTEMPT_REQUIRED')
    rows=_original_rows(producer.profile,identifier)
    core_row,(context,old_raw)=rows
    work_hash=_hash(old_raw)
    if review is None:
        node=producer.node
        core,_,old_job=_authenticate_original(state,producer.anchor,identifier,rows,
            binary=node.binary,stamp=node._stamp,check=check)
    else:
        # The single-use review authenticated the exact bytes. Reuse that
        # result only within its owner, database, binary and node lifetime.
        _require(core_row[:4]==review._core_locator and core_row[4]==review._core
            and work_hash==review._original_work_hash==state['work'].get(identifier)
            and _hash(context)==review._original_context_hash,'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')
        core=unpack(core_row[4]);old_job=unpack(review._original_job)
        check()
    previous_hash=work_hash;previous_job=old_job;previous_solution=None
    for row in state.get('renewals',[]):
        if row['core_id']==identifier:
            previous_hash=row['wrapper_hash'];previous_solution=row['solution'];previous_job=previous_solution['job']
    return _RetainedOriginal(identifier,rows,core,work_hash,old_job,previous_hash,previous_job,previous_solution,submission)


def _live_work(producer,key,state,original,check,*,review_only=False,phase='BEFORE_HASH'):
    packet,record=producer._proof(key);check()
    _require_next(original.core,record,state['owner_key'])
    if original.submission=='LEGACY_UNKNOWN':
        _require(int(packet['state']['height'])>int(original.previous_job['expires_height']),
            'GG_PROTOCOL_WORK_RENEWAL_LEGACY_WORK_NOT_EXPIRED')
    p=_producer_module();position=p._mining_position(original.identifier,original.core)
    def solution_wire():
        if original.previous_solution is not None:return pack(original.previous_solution)
        return p._solution_wire(original.rows[1][1])
    _require(not p._attempt_work_eligible(original.previous_job,solution_wire,packet,record,position.sequence,producer.anchor),
        'GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT')
    expected=protocol._derive_protected_block_job(position,packet,producer.anchor,state['owner_key'],
        packet['state']['protocol']['work_target'],verified_creator=record).document()
    digest=_job_digest(expected)
    _require(digest!=_job_digest(original.original_job) and all(row['job_digest']!=digest for row in state.get('renewals',[])),
        'GG_PROTOCOL_WORK_RENEWAL_DUPLICATE_JOB')
    window=_fresh(packet,producer.anchor,phase=phase,review_only=review_only)
    _floor(state.get('floor'),_tip(packet,producer.anchor))
    return expected,packet,window


class _Review:
    __slots__=('_producer','_profile','_node','_epoch','_database','_lease','_pin','_binary','_stamp',
        '_key','_identifier','_core','_core_locator','_original_work_hash','_original_context_hash','_original_job',
        '_previous_hash','_head','_history','_job',
        '_submission','_queue','_summary','_used','_token','_created_mono')
    def __init__(self,producer,key,state,original,job,window,*,queue=None,token=None):
        _require(token is _TOKEN,'GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
        core=original.core;identifier=original.identifier
        previous=original.previous_hash;submission=original.submission
        payments=core['body']['payments'];ids=tuple(wire.intent_id(pack(row)) for row in payments)
        summary={'state':'WORK_RENEWAL_REVIEW','core_id':identifier,'producer_key':key,'sequence':core['body']['sequence'],
            'genesis_hash':producer.anchor['genesis_hash'],'source':'PROTECTED_EXISTING_CORE_AND_SDK_CONTEXT',
            'core_count':1,'payment_count':len(payments),'payment_ids':list(ids),
            'total_amount_atomic':str(sum(int(row['body']['amount_atomic']) for row in payments)),
            'max_total_fee_atomic':str(sum(int(row['body']['max_fee_atomic']) for row in payments)),
            'previous_wrapper_hash':previous,'job_digest':_job_digest(job),'window':window,
            'original_core_unchanged':True,'original_work_retained':True,'fee_authorizations_unchanged':True,
            'payment_signatures_unchanged':True,'new_payment_signatures':False,'payments_executed_asserted':False,
            'additional_wrapper_post':True,'maximum_additional_broadcasts':1,'automatic_retry':False,
            'challenge_refreshed_on_confirm':True,'original_submission_state':submission}
        if queue is not None:
            summary.update(queue_recovery_available=True,queue_account=queue[0].name)
        values={'_producer':producer,'_profile':producer.profile,'_node':producer.node,'_epoch':producer.node._node,
            '_database':producer.profile._db,'_lease':producer.profile._lease,'_pin':pack(producer.anchor),
            '_binary':str(Path(producer.node.binary)),'_stamp':producer.node._stamp,'_key':key,'_identifier':identifier,
            '_core':original.rows[0][4],'_core_locator':original.rows[0][:4],'_original_work_hash':original.work_hash,
            '_original_context_hash':_hash(original.rows[1][0]),'_original_job':pack(original.original_job),
            '_previous_hash':previous,'_head':pack(state['head']),
            '_history':pack(state.get('renewals',[])),'_job':pack(job),'_submission':submission,
            '_queue':queue,'_summary':pack(summary),'_used':False,'_token':token,'_created_mono':time.monotonic()}
        for name,value in values.items():object.__setattr__(self,name,value)
    def __setattr__(self,name,value):raise AttributeError('immutable work renewal review')
    def __repr__(self):return '<GG exact work renewal review>'
    def summary(self):return unpack(self._summary)


def _record(identifier,previous,packet,solution,wrapper_hash,submission):
    _require(len(pack(packet))<=256*1024)
    schema=LEGACY_RECORD_SCHEMA if submission=='LEGACY_UNKNOWN' else RECORD_SCHEMA
    return {'schema':schema,'core_id':identifier,'previous_wrapper_hash':previous,
        'wrapper_hash':wrapper_hash,'job_digest':_job_digest(solution['job']),
        'context':{'packet':deepcopy(packet),'prefix':[]},'solution':deepcopy(solution),'state':'ATTEMPTED'}


def _capacity(state,row):
    rows=[*state.get('renewals',[]),row]
    _require(len(rows)<=MAX_RECORDS and len(pack(rows))<=MAX_BYTES,'GG_PROTOCOL_WORK_RENEWAL_CAPACITY')
    target={**state,'schema':SCHEMA,'renewals':rows}
    _require(len(pack(target))<=OPTIONAL_META_LIMITS['protocol_producer'],'GG_PROTOCOL_WORK_RENEWAL_CAPACITY')
    return rows


def review(producer,key,*,check=lambda:None,wait_for_certificate=None,inspect_queue=None):
    deadline=time.monotonic()+15
    _require(callable(check) and (wait_for_certificate is None or callable(wait_for_certificate)),
        'GG_PROTOCOL_WORK_RENEWAL_CHECK')
    def check_review():
        check()
        _require(time.monotonic()<deadline,'GG_PROTOCOL_WORK_RENEWAL_DEADLINE')
    profile,_=_owned(producer,check=check_review)
    with _locked(profile,check_review):
        state=_validated_state(producer,key,check_review)
        _,record=producer._proof(key);check_review()
        row=profile._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND sequence=? AND core IS NOT NULL',
            (key,int(record['sequence'])+1)).fetchone()
        _require(row is not None,'GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED')
        original=_prepare_original(producer,state,row[0],check_review)
        # The review binds the original. Transmission headroom is required
        # only by confirmation. Refresh a stale view under the same lock.
        while True:
            check_review()
            try:
                job,packet,window=_live_work(producer,key,state,original,check_review,review_only=True,phase='REVIEW')
            except ValueError as error:
                if wait_for_certificate is None or str(error) not in _WINDOW_ERRORS:raise
                check_review();wait_for_certificate(min(.1,max(0,deadline-time.monotonic())))
            else:break
        _require(profile._meta['protocol_producer']==state and _original_rows(profile,original.identifier)==original.rows,
            'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')
        _check_capacity_estimate(state,original,job,packet)
        queue=None if inspect_queue is None or original.submission!='ATTEMPTED' else inspect_queue(original,packet,check_review)
        result=_Review(producer,key,state,original,job,window,queue=queue,token=_TOKEN)
        check_review();return result


def _check_capacity_estimate(state,original,job,packet,*,max_nonce=2**64-1):
    estimate={'job':job,'nonce':str(max_nonce),'schema':'gg.financial.mining-solution.v1','signature':'0'*128}
    _capacity(state,_record(original.identifier,original.previous_hash,packet,estimate,'0'*64,original.submission))
    return len(pack(estimate))


def _single_batch(anchor,packet,block):
    commitment=packet['state']['financial_dag']
    return {'blocks':[block],'genesis_hash':anchor['genesis_hash'],
        'previous':_hash(financial.DOMAIN+b'DAG-COMMITMENT\0'+pack(commitment)),
        'schema':'gg.financial-dag.batch.v2','sequence':str(int(commitment['checkpoint'])+1),
        'source_hash':financial.source_hash(anchor['genesis']['financial_dag'])}


def _check_work_staging(budget,wrapped_bytes):
    code='GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET'
    _require(0<wrapped_bytes<=wire.MAX_RAW,code)
    if budget is not None:
        required=wire.work_submission_staging_bytes(wrapped_bytes)
        available=budget.staging_limit(protected_bytes=required)
        _require(available is None or required<=available,code)


def _submission_timing(period,budget,request_bytes):
    transport_ns=0
    if budget is not None:
        rate=budget.submission_transport_rate()
        _require(request_bytes<=submission_wire_limit(period,rate),'GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET')
        transport_ns=submission_wire_time_ns(request_bytes,rate)
    return transport_ns,submission_claim_reserve_ns(period,head_transport_ns=transport_ns)


def _submission_credit_wait():
    return {'state':'WAITING_FOR_RESOURCE_BUDGET','reason':'WAITING_FOR_RESOURCE_BUDGET',
        'broadcast_attempts':0,'renewal_recorded':False,'payments_executed_asserted':False}


def _matches(review,state,original):
    _require(original.previous_hash==review._previous_hash and pack(state['head'])==review._head
        and original.submission==review._submission and pack(state.get('renewals',[]))==review._history,
        'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')

def _consume_review(producer,review,check):
    _require(review._used is False,'GG_PROTOCOL_WORK_RENEWAL_REVIEW_CONSUMED')
    _require(0<=time.monotonic()-review._created_mono<=120,'GG_PROTOCOL_WORK_RENEWAL_REVIEW_EXPIRED')
    object.__setattr__(review,'_used',True)
    state=_validated_state(producer,review._key,check)
    original=_prepare_original(producer,state,review._identifier,check,review=review)
    _matches(review,state,original)
    return state,original

def authorize_queue(producer,review,authorize,*,check):
    """Authorize recovery of one reviewed original. This does not search or POST."""
    _require(type(review) is _Review and review._token is _TOKEN and review._queue is not None,
        'GG_PROTOCOL_WORK_RENEWAL_QUEUE_REQUIRED')
    profile,_=_owned(producer,review,check)
    with _locked(profile,check):
        state,original=_consume_review(producer,review,check)
        _,packet,_=_live_work(producer,review._key,state,original,check,review_only=True)
        authorize(original,packet,check,expected=review._queue)
        return {'state':'WORK_RENEWAL_QUEUE_AUTHORIZED','core_id':original.identifier,
            'payment_count':len(original.core['body']['payments']),'broadcast_attempts':0,
            'payments_executed_asserted':False}


@contextmanager
def _locked(profile,check):
    while not profile._lock.acquire(blocking=False):
        check();time.sleep(.025)
    try:
        check();yield
    finally:profile._lock.release()


def confirm(producer,review,*,attempts=65536,check=lambda:None,wait_for_certificate=None,deadline=None,
            search_context=None,defer_work_window=False,check_claim_packet=None,search_cursor=None):
    _require(type(attempts) is int and 1<=attempts<=1<<20,'GG_PROTOCOL_WORK_ATTEMPTS')
    _require(callable(check) and (wait_for_certificate is None or callable(wait_for_certificate))
        and (check_claim_packet is None or callable(check_claim_packet)),
        'GG_PROTOCOL_WORK_RENEWAL_CHECK')
    _require(type(review) is _Review and review._token is _TOKEN,'GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
    local_deadline=time.monotonic()+15
    deadline=local_deadline if deadline is None else min(local_deadline,deadline)
    wait_for=time.sleep if wait_for_certificate is None else wait_for_certificate
    profile,node=_owned(producer,review,check)
    def owned_check():
        _require(time.monotonic()<deadline,'GG_PROTOCOL_WORK_RENEWAL_DEADLINE')
        _owned(producer,review,check)
    with _locked(profile,owned_check),ExitStack() as resources:
        state,original=_consume_review(producer,review,owned_check)
        identifier=original.identifier

        def check_original():
            owned_check()
            _require(profile._meta['protocol_producer']==state and _original_rows(profile,identifier)==original.rows,
                'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')

        worker=profile.signers()[0]
        _require(worker.pubkey().hex()==state['owner_key'],'GG_PROTOCOL_WORK_RENEWAL_OWNER')
        period=int(producer.anchor['genesis']['protocol']['economics']['epoch_seconds'])
        original_raw=original.rows[0][4]
        budget=getattr(node,'work_budget',None)
        # Open the owned compute worker before sampling the short work window.
        search=resources.enter_context(search_context) if search_context is not None else None
        if search_context is not None:_require(callable(search),'GG_PROTOCOL_WORK_RENEWAL_SEARCH')
        # Wait only before mining, using the same authenticated rows under the
        # same lock. A usable window includes the proposed request and claim.
        while True:
            owned_check()
            try:
                job,packet,_=_live_work(producer,review._key,state,original,owned_check)
                digest=_job_digest(job)
                start=search_cursor[1] if search_cursor is not None and search_cursor[0]==digest else 0
                work_attempts=min(attempts,economy.MAX_MONEY-start+1)
                max_nonce=start+work_attempts-1
                work_size=_check_capacity_estimate(state,original,job,packet,max_nonce=max_nonce)
                wrapped_size=len(original_raw)+len(b',"work":')+work_size
                _check_work_staging(budget,wrapped_size)
                batch_envelope_size=len(pack(_single_batch(producer.anchor,packet,'')))
                batch_size=batch_envelope_size+4*((wrapped_size+2)//3)
                transport,claim=_submission_timing(period,budget,batch_size)
                check_original()
                _fresh(packet,producer.anchor,phase='REQUEST_BUDGET',transport_ns=transport,claim_reserve_ns=claim)
            except ValueError as error:
                if defer_work_window or str(error) not in _WINDOW_ERRORS:raise
                owned_check()
                retry_at=getattr(error,'retry_at_ns',None)
                delay=.1 if retry_at is None else max(.1,(retry_at-time.time_ns())/1e9)
                wait_for(min(delay,max(0,deadline-time.monotonic())))
            else:break
        if budget is not None and defer_work_window:
            # Nonce digits are the only variable-length part of the solution.
            # Wait only if even the shortest possible request lacks credit.
            shortest_wrapper=wrapped_size-len(str(max_nonce))+len(str(start))
            shortest_batch=batch_envelope_size+4*((shortest_wrapper+2)//3)
            _,wait=budget.affordable_submission_prefix((shortest_batch,),protected_head=True)
            owned_check()
            if wait=='WAITING_FOR_RESOURCE_BUDGET':return _submission_credit_wait()
        if search_cursor is not None:
            from backend.gg_opencl_sha256 import GpuNonceSearch
            if isinstance(search,GpuNonceSearch):
                work_attempts,retry=search.available_batch(work_attempts)
                if not work_attempts:
                    return {'state':'WAITING_FOR_RESOURCE_BUDGET','reason':'COMPUTE_BUDGET_WAIT',
                        'retry_after_seconds':retry,'broadcast_attempts':0,'payments_executed_asserted':False}
        options={'search':search} if search is not None else {}
        with budget.working() if budget is not None else nullcontext():
            solution,next_nonce,exhausted=economy.mine_work(job,worker,start,work_attempts,check=owned_check,**options)
        resources.close()
        owned_check()
        if solution is None:return {'state':'WORK_ATTEMPTS_FINISHED','nonce_space_exhausted':exhausted,
            'job_digest':digest,**({'next_nonce':next_nonce} if search_cursor is not None else {}),
            'broadcast_attempts':0,'renewal_recorded':False,'payments_executed_asserted':False}
        _require(economy.verify_work(job,solution,int(packet['state']['height'])).network_work is True)
        producer_module=_producer_module()
        wrapped=producer_module._pack_verified_work(original_raw,solution)
        _check_work_staging(budget,len(wrapped))
        wrapper_hash=_hash(wrapped);block=base64.b64encode(wrapped).decode('ascii')
        check_original()
        fresh_job,packet,window=_live_work(producer,review._key,state,original,owned_check,phase='AFTER_HASH')
        _require(fresh_job==job,'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')
        if check_claim_packet is not None:check_claim_packet(packet)
        _require(economy.verify_work(job,solution,int(packet['state']['height'])).network_work is True
            and wrapper_hash!=original.previous_hash)
        row=_record(identifier,original.previous_hash,packet,solution,wrapper_hash,original.submission)
        rows=_capacity(state,row)
        # Existing history was validated before obtaining the work window.
        # The appended row binds the fresh proof, exact original and new job.
        updated=deepcopy(state)
        # The selected checkpoint covers compacted rows. Only reconcile may
        # advance it together with retirement of the covered originals.
        updated.update(schema=SCHEMA,renewals=rows,floor=_tip(packet,producer.anchor))
        from backend.gg_consensus_process import BroadcastPreviouslySeen
        encoded=pack(_single_batch(producer.anchor,packet,block))
        transport_ns,claim_reserve=_submission_timing(period,budget,len(encoded))
        _require(node.check_broadcast_ready(expected_head=(review._epoch,tuple(updated['floor'])),submission_window=window),
            'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')
        check_original()
        _fresh(packet,producer.anchor,phase='BEFORE_TRANSPORT',transport_ns=transport_ns,claim_reserve_ns=claim_reserve)
        journal_started=post_ready=False
        def check_credit_window():
            owned_check()
            _fresh(packet,producer.anchor,phase='BEFORE_BUDGET_DEBIT',transport_ns=transport_ns,
                claim_reserve_ns=claim_reserve)

        def claim_post():
            nonlocal journal_started,post_ready
            _require(not journal_started,'GG_PROTOCOL_WORK_RENEWAL_REVIEW_CONSUMED')
            check_original()
            _fresh(packet,producer.anchor,phase='AFTER_CONNECT',transport_ns=transport_ns,claim_reserve_ns=claim_reserve)
            if budget is not None:
                count,wait=budget.reserve_submission_prefix((len(encoded),),protected_head=True,
                    before_debit=check_credit_window)
                if count==0 and wait=='WAITING_FOR_RESOURCE_BUDGET' and defer_work_window:
                    raise producer_module._BroadcastDeferredBeforeClaim(_submission_credit_wait())
                _require(count==1,'GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET')
            # The owned socket has connected and the request is framed. Any
            # uncertain commit stays final, and a commit error cannot POST.
            journal_started=True
            producer._save(updated)
            owned_check();_fresh(packet,producer.anchor,phase='AFTER_JOURNAL',transport_ns=transport_ns)
            post_ready=True
        try:response=node._rpc('broadcast_tx_sync',encoded,before_post=claim_post)
        except producer_module._BroadcastDeferredBeforeClaim as error:
            if journal_started:raise
            return error.result
        except BroadcastPreviouslySeen:
            if not post_ready:raise
            outcome='BROADCAST_PREVIOUSLY_SEEN'
        except (OSError,ValueError,HTTPException):
            if not post_ready:raise
            outcome='BROADCAST_OUTCOME_UNKNOWN'
        else:
            _require(post_ready,'GG_PROTOCOL_BROADCAST_GUARD_NOT_RUN')
            code=response.get('code') if isinstance(response,dict) else None
            if type(code) is str and 0<len(code)<=10 and code.isascii() and code.isdecimal():code=int(code)
            if type(code) is int and 0<=code<=0xffffffff:
                outcome='MEMPOOL_ACCEPTED' if code==0 else 'MEMPOOL_REJECTED'
            else:outcome='BROADCAST_OUTCOME_UNKNOWN'
        return {'state':outcome,
            'broadcast_attempts':1,'renewal_recorded':True,'core_id':identifier,'payments_executed_asserted':False}
