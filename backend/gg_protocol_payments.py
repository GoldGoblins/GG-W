"""Shared manual payment workflow; UI adapters hold no signing/nonce logic.

Reviews are ephemeral exact intentions. Originals and transport claims belong
to the protected account/creator journals. Receipt lookups never resubmit.
"""
from copy import deepcopy
from collections import OrderedDict
from contextlib import closing,contextmanager
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time

from backend import gg_financial_dag as financial, gg_financial_wire as wire
from backend.gg_account_address import parse_address,format_address
from backend.gg_node_store import pack,unpack
from backend.gg_protocol_work_window import certificate_time_ns,work_retry_head
from backend.platform_files import is_link,secure_open,set_private_mode

JOURNAL_WALLET_FIELDS={'genesis_hash','address'}
COMMANDS={
    'protocol.payment_prepare':{'profile','recipient','amount_atomic','payments_path','batch_number','queue_for_mining','producer_slot','recover_retained','queued_transaction_id','sign_only'},
    'protocol.payment_confirm':{'review_id'},
    'protocol.payment_cancel_review':{'review_id'},
    'protocol.payment_status':{'profile','transaction_id','search_history'}|JOURNAL_WALLET_FIELDS,
    'protocol.payment_history':{'profile','before_batch','limit','pending_only'}|JOURNAL_WALLET_FIELDS,
}
SIGNED_HEADER_REFRESH_SECONDS=15
_NEW_PAYMENT_ROUTE=object()


def _tables(controller):
    if not hasattr(controller,'_payment_prepared'):controller._payment_prepared={}
    if not hasattr(controller,'_payment_records'):controller._payment_records=OrderedDict()
    while len(controller._payment_records)>256:controller._payment_records.popitem(last=False)
    return controller._payment_prepared,controller._payment_records


def _journal_account(controller,name):
    if name not in controller.accounts:controller.dispatch('protocol.account_open',{'profile':name})
    account=controller.accounts[name];node=controller.node
    trust=account.anchor()
    if trust is None or node is not None and trust!=node.anchor:
        raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
    return account


def _account(controller,name):
    account=_journal_account(controller,name);node=controller._node()
    return account,node


@contextmanager
def _read_journal_account(controller,args):
    fields=JOURNAL_WALLET_FIELDS & args.keys()
    genesis=address=None
    if fields:
        if (fields!=JOURNAL_WALLET_FIELDS or type(args['genesis_hash']) is not str
                or not wire.HASH.fullmatch(args['genesis_hash'])):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
        genesis=args['genesis_hash']
        address=parse_address(args['address'])
    name=args['profile'];node=controller.node

    def check(account):
        trust=account.anchor()
        if (trust is None or node is not None and trust!=node.anchor
                or genesis is not None and (trust['genesis_hash']!=genesis or account.public_address()!=address)):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')

    if name in controller.accounts or node is not None and node.process_ready():
        account=_journal_account(controller,name)
        check(account)
        yield account
        return
    from backend.gg_financial_account import AccountProfile,profile_path

    directory=None;pin=None
    if genesis is not None and not profile_path(name).is_dir():
        from backend import gg_local_testnet
        from backend.gg_local_testnet_worker import COUNT, LocalTestnetTopology

        root=gg_local_testnet._root()
        topology=LocalTestnetTopology(root)
        index=next((i for i in range(COUNT) if topology._names(i)['account']==name),None)
        if index is not None:
            config,_,pin,invite=topology.validator_start(index,genesis)
            if config['account_profiles']!=[name] or invite['account_key']!=address:
                raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
            directory=root/'data'/'goldgoblins'/'financial-accounts'
    deadline=time.monotonic()+18

    def checking():
        if time.monotonic()>=deadline:raise TimeoutError('GG_PAYMENT_JOURNAL_READ_TIMEOUT')
        if controller.node is not node:raise ValueError('GG_PAYMENT_SOURCE_CHANGED')

    with closing(AccountProfile.open(name,directory=directory,expected_anchor=pin,
            expected_address=address,check=checking,read_only=True)) as account:
        check(account)
        yield account


def _source_active(controller,node,epoch):
    return (controller.node is node and getattr(node,'_node',None) is epoch
            and not controller._cancel.is_set() and node.process_ready())


def _fresh(controller,node,*,await_header=False):
    from backend.gg_protocol_node import OwnedProtocolNode
    epoch=getattr(node,'_node',None)
    deadline=None
    # A long verified operation can outlive the UI observer's cached view.
    # Query the exact live node; a stale display is not an admission proof.
    # Header H certifies state H-1. Age the SDK-verified signed header,
    # preserving the older application clock for economic/work checks.
    while _source_active(controller,node,epoch):
        core=node.certified_live_state() if type(node) is OwnedProtocolNode else node.certified_state()
        if not _source_active(controller,node,epoch):break
        now=time.monotonic()
        if deadline is not None and now>=deadline:raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
        try: age=time.time_ns()-certificate_time_ns(core)
        except ValueError:
            raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED') from None
        if -5_000_000_000<=age<=5_000_000_000:return core
        # Before signing, a short wait can obtain a fresh verified header from
        # this exact owner. Future timestamps and other proof failures stop.
        if not await_header or age<0:raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
        if deadline is None:deadline=now+SIGNED_HEADER_REFRESH_SECONDS
        remaining=deadline-now
        if remaining<=0:raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
        if controller._cancel.wait(min(.25,remaining)):break
        if time.monotonic()>=deadline:raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    raise ValueError('GG_PAYMENT_SOURCE_CHANGED')


def _recipient(node,core,address):
    from backend.gg_protocol_node import OwnedProtocolNode
    if isinstance(node,OwnedProtocolNode):
        _,result=node.selected_verification('account',address,packet=core)
    else:
        packet=node.selected_proof('account',address,packet=core)
        result=financial.verify_account(packet,node.anchor,address,binary=node.binary,stamp=node._stamp)
    if not result['financial_account_exists']:raise ValueError('GG_PROTOCOL_RECIPIENT_ABSENT')


def _sender_witness(node,account,*,packet=None):
    from backend.gg_protocol_node import OwnedProtocolNode
    address=account.public_address()
    if type(node) is OwnedProtocolNode:
        return node.account_witness(address,packet=packet)
    return node.selected_proof('account',address,packet=packet)


def _review_payment(account,node,outputs,core,*,batch):
    work=getattr(node,'work_budget',None) if batch else None
    staging=work.staging_limit() if work is not None else None
    return account.review(outputs,_sender_witness(node,account,packet=core),
        verifier=(node.binary,node._stamp),submission_staging_bytes=staging)

def _route(controller,node,*,reviewed_key=_NEW_PAYMENT_ROUTE,reviewed_relay=None,account_profile=None):
    from backend.gg_protocol_node import OwnedProtocolNode
    if reviewed_key is None and reviewed_relay is None:
        raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
    owner=controller.owner
    if (reviewed_key is not None and controller.producer is None
            and type(node) is OwnedProtocolNode and node.owner is owner
            and owner is not None and owner._meta.get('protocol_producer') is not None):
        # The payment form can be the first use of an existing local producer
        # after restart. Open its protected journal through the shared command.
        controller.dispatch('protocol.producer_open',{})
    busy=False
    if reviewed_key is not None and node.role!='LIGHT' and controller.producer is not None:
        slots=list(enumerate(owner.descriptor()['public_keys'][1:]))
        if reviewed_key is not _NEW_PAYMENT_ROUTE:
            slots=[(slot,key) for slot,key in slots if key==reviewed_key]
            if not slots:raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
        policy=controller._relay_policy or {}
        for slot,key in slots:
            try:
                _,record=controller.producer.reconcile(key)
            except ValueError as error:
                if str(error)!='GG_PROTOCOL_PRODUCER_NOT_REGISTERED':raise
                continue
            if record.get('invite',{}).get('body',{}).get('node_key')==node.node_key:
                # The payment review holds the account lock. The submission
                # command rechecks reservations under the drain lock.
                drain=controller._drains.get(key)
                reserved=(drain is not None and ('scoped_account' in drain or 'batch_number' in drain
                    or drain['profile']!=account_profile)
                    or policy.get('accept_accounts') and policy.get('producer_slot')==slot)
                if not reserved and not controller.producer.pending_broadcasts(key):return key,None
                busy=True
    if reviewed_key is not _NEW_PAYMENT_ROUTE and reviewed_key is not None:
        raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY' if busy else 'GG_PAYMENT_ROUTE_CHANGED')
    from backend.gg_protocol_payment_relay import ensure
    try:
        relay=ensure(controller,reviewed=reviewed_relay)
    except ValueError as error:
        if busy and str(error) in ('GG_PROTOCOL_PAYMENT_RELAY_CONFIGURATION_REQUIRED',
                'GG_PROTOCOL_PAYMENT_RELAY_CLIENT_REQUIRED','GG_PROTOCOL_NO_SIGNED_LIGHT_ROUTE'):
            raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY') from error
        raise
    # Capture the authenticated transport and its lifetime before the form
    # becomes signable. Confirmation and the worker use this same connection.
    relay_node=relay.node
    route=(relay,relay_node,relay_node._node)
    value=relay_node._call({'method':'account_capabilities'})
    if (type(value) is not dict or value.get('schema')!='gg.protocol.payment-capabilities.v1'
            or value.get('accepts_payment_originals') is not True or value.get('receipt_lookup') is not True):
        raise ValueError('GG_PAYMENT_ROUTE_READ_ONLY')
    if value.get('payment_admission_ready') is False:
        raise ValueError('GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED')
    return None,route


def _batch_route(controller,node,*,original_payments=None,queue_profile=None,producer_slot=0):
    from backend.gg_protocol_node import OwnedProtocolNode
    if node.role=='LIGHT' and original_payments is not None:
        key,_=_route(controller,node)
        return key
    if type(node) is not OwnedProtocolNode:
        raise ValueError('GG_PAYMENT_BATCH_FULL_NODE_REQUIRED')
    miner=controller._mine_thread
    if queue_profile is None and miner is not None and miner.is_alive():
        raise ValueError('GG_PROTOCOL_STOP_MINING_BEFORE_EXACT_SUBMISSION')
    node.check_broadcast_ready()
    controller.dispatch('protocol.producer_open',{})
    key=controller.owner.descriptor()['public_keys'][producer_slot+1]
    if queue_profile is not None:
        if getattr(controller,'_mine_shared_key',None)==key:
            raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
        controller._retire_completed_drain(key,queue_profile,None)
        with controller._drain_lock:
            drain=controller._drains.get(key)
            if drain is not None:
                if drain['profile']!=queue_profile or 'batch_number' in drain:
                    raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                return key
    controller.producer.reconcile(key)
    pending=controller.producer.pending_broadcasts(key)
    if pending:
        if original_payments is None or len(pending)!=1 or pending[0][1]!='UNSENT':
            raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')
        from backend.gg_protocol_producer import decode_core
        core=decode_core(controller.producer.original(pending[0][0]),node.anchor)
        if core['body']['payments']!=original_payments:
            raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')
    return key


def _review_signed_batch(account,node,batch_number,core):
    if type(batch_number) is not str or re.fullmatch('[1-9][0-9]{0,19}',batch_number) is None:
        raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    raw=account.original(batch_number)
    if account.payment_submission_status(raw)['state']!='UNSENT':
        raise ValueError('GG_PAYMENT_EXISTING_ATTEMPT_READ_ONLY')
    original=wire.decode_payment_document(raw,node.anchor)
    sender=account.public_address()
    if not original or any(payment['body']['sender']!=sender for payment in original):
        raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_OWNER')
    account.remember_account(_sender_witness(node,account,packet=core),verifier=(node.binary,node._stamp))
    start=int(original[0]['body']['nonce'])
    try:account.check_payment_submission(raw)
    except ValueError as error:
        if str(error) not in ('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED',
                'GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH','GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED'):
            raise
        raise ValueError('GG_PAYMENT_EXISTING_ATTEMPT_READ_ONLY') from None
    work=getattr(node,'work_budget',None)
    staging=work.staging_limit() if work is not None else None
    if staging is not None and wire.work_submission_staging_bytes(len(pack(original)))>staging:
        raise ValueError('GG_PAYMENT_SIGNED_BATCH_EXCEEDS_RESOURCE_BUDGET')
    return raw,original,{'payments':len(original),'first_nonce':str(start),
        'total_atomic':str(sum(int(payment['body']['amount_atomic']) for payment in original)),
        'max_total_fee_atomic':str(sum(int(payment['body'].get('max_fee_atomic','0')) for payment in original))}


def _public(record):
    fields=('state','profile','transaction_id','sender','recipient','amount_atomic','max_fee_atomic',
            'nonce','batch','receipt','error','block','index','receipt_search','receipt_search_height',
            'receipt_search_source','cancellation_submission')
    return {k:deepcopy(record[k]) for k in fields if k in record}|{
        'payments_executed_asserted':record.get('state')=='APPLIED',
        'signed_original_unsubmitted':record.get('state')=='SIGNED_UNSENT'}


def _is_unsent(account,record,raw=None):
    try:
        if raw is None:raw=account.original(record['batch'])
        return (hashlib.sha256(raw).hexdigest()==record['document_hash']
                and account.payment_submission_status(raw)['state']=='UNSENT')
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        return False


def _journal_payment_state(previous,submission,nonce):
    if previous not in ('OUTCOME_PENDING','UNRESOLVED','SIGNED_UNSENT','SIGNED_QUEUED'):
        return previous
    if submission.get('state')=='UNSENT':return 'SIGNED_UNSENT'
    queue=submission.get('creator_queue')
    if queue is not None and queue[0]<=int(nonce)<queue[1]:return 'SIGNED_QUEUED'
    return 'OUTCOME_PENDING' if previous=='OUTCOME_PENDING' else 'UNRESOLVED'


def _submission_failed(controller,account,record,reason,raw=None):
    # Account verification precedes the view lock. Failure to read the journal
    # cannot establish that the exact original is still eligible to send.
    state='SIGNED_UNSENT' if _is_unsent(account,record,raw) else 'UNRESOLVED'
    with controller._view_lock:
        if record.get('state') not in ('APPLIED','REJECTED','CANCELLED'):
            record.update(state=state,error=reason)


def _record(account,payment,batch,raw):
    body=payment['body']
    return {'state':'OUTCOME_PENDING','profile':account.name,'transaction_id':wire.intent_id(pack(payment)),
        'sender':format_address(body['sender']),'recipient':format_address(body['recipient']),
        'amount_atomic':str(body['amount_atomic']),'max_fee_atomic':str(body.get('max_fee_atomic','0')),
        'nonce':str(body['nonce']),'batch':str(batch),'genesis_hash':body['genesis_hash'],
        'document_hash':hashlib.sha256(raw).hexdigest()}


def _journal_payment_rows(account,raw,trust):
    if not account._read_only:
        return wire.decode_payment_document(raw,trust)
    document=unpack(raw)
    rows=document.get('payments')
    if (set(document)!={'schema','genesis_hash','payments'} or document['schema']!=wire.PAYMENT_DOCUMENT
            or document['genesis_hash']!=trust['genesis_hash'] or type(rows) is not list
            or not 1<=len(rows)<=wire.MAX_PAYMENTS):
        raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
    return rows


def _journal_payment_record(account,trust,payment,batch,raw):
    if account._read_only:
        wire.check_payment(payment,trust['genesis'],trust['genesis_hash'])
        if payment['body']['sender']!=account.public_address():
            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
    return _record(account,payment,batch,raw)


def _locator(account,genesis,identifier,value=None):
    """Optional local discovery cache, never authority or proof of execution.

    Corrupt/missing hints may lose discovery, never permit signing or bypass
    exact transaction-ID SDK receipt verification. Originals remain protected.
    """
    with account._lock:
        account._check();path=account.root/'receipt-locators.sqlite'
        for item in (path,path.with_name(path.name+'-wal'),path.with_name(path.name+'-shm')):
            if is_link(item) or item.exists() and item.stat().st_nlink!=1:
                raise ValueError('GG_PAYMENT_LOCATOR_PATH')
        if not path.exists():
            if value is None:return None
            fd=secure_open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        db=sqlite3.connect(str(path) if value is not None else path.as_uri()+'?mode=ro',uri=value is None,timeout=3)
        try:
            if value is not None:
                if (wire.HASH.fullmatch(value['block']) is None or type(value['index']) is not int
                        or not 0<=value['index']<wire.MAX_PAYMENTS):raise ValueError('GG_PAYMENT_LOCATOR_VALUE')
                db.execute('CREATE TABLE IF NOT EXISTS locators(transaction_id TEXT PRIMARY KEY,genesis TEXT NOT NULL,block TEXT NOT NULL,position INTEGER NOT NULL,batch TEXT NOT NULL)')
                db.execute('INSERT OR REPLACE INTO locators VALUES(?,?,?,?,?)',
                    (identifier,genesis,value['block'],value['index'],value['batch']))
                db.commit();set_private_mode(path,0o600);return None
            row=db.execute('SELECT block,position,batch FROM locators WHERE transaction_id=? AND genesis=?',
                (identifier,genesis)).fetchone()
            if row is None:return None
            if (type(row[0]) is not str or wire.HASH.fullmatch(row[0]) is None
                    or type(row[1]) is not int or not 0<=row[1]<wire.MAX_PAYMENTS):
                return None
            return {'block':row[0],'index':row[1],'batch':row[2]}
        finally:db.close()


def _hint(account,identifier,value=None):
    try:return _locator(account,account.anchor()['genesis_hash'],identifier,value)
    except (OSError,ValueError,KeyError,sqlite3.Error):return None


def _cancelled(account,node,record,*,check):
    """Resolve an exact protected cancellation chain and its native SDK outcome.

    A consumed account nonce or a receiver acknowledgement is not cancellation
    evidence. The operation receipt proves cancellation, never payment execution.
    """
    from backend import gg_protocol_operations as operations
    nonce=wire.counter(record['nonce'],maximum=operations.MAX_COUNTER-1)
    with account._lock:
        account._check();raw=account._original_for_nonce(nonce)
        if raw is None or unpack(raw).get('schema')!=operations.DOCUMENT:return False
        cancellation=operations.decode_authorization(raw,node.anchor)
        if 'cancel' not in cancellation['intent']:return False
        # Re-read the old immutable payment from the protected journal. Neither
        # the in-memory row nor its optional locator can identify another target.
        original=account.original(record['batch'])
        if hashlib.sha256(original).hexdigest()!=record['document_hash']:
            raise ValueError('GG_PAYMENT_ORIGINAL_REQUIRED')
        targets=[payment for payment in wire.decode_payment_document(original,node.anchor)
            if wire.intent_id(pack(payment))==record['transaction_id']]
        if len(targets)!=1:raise ValueError('GG_PAYMENT_ORIGINAL_REQUIRED')
        target=_record(account,targets[0],record['batch'],original)
        fields=('profile','transaction_id','sender','recipient','amount_atomic','max_fee_atomic','nonce','genesis_hash','document_hash')
        if (any(record.get(field)!=target[field] for field in fields)
                or targets[0]['body']['sender']!=account.public_address()):
            raise ValueError('GG_PAYMENT_ORIGINAL_REQUIRED')
        fee=cancellation['fee']['body'];own=account.public_address()
        count=int(account.batch_count());target_position=int(record['batch'])
        link=cancellation;position=None
        # A direct cancellation may target an older retained payment batch.
        # Superseding cancellation links must be consecutive protected batches;
        # neither matching nonces nor a search for a convenient ancestor suffice.
        for _ in range(count):
            link_fee=link['fee']['body'];cancel=link['intent'].get('cancel')
            if (type(cancel) is not dict or cancel['sender']!=own or cancel['nonce']!=record['nonce']
                    or cancel['genesis_hash']!=record['genesis_hash'] or link_fee['sender']!=own
                    or link_fee['nonce']!=record['nonce'] or link_fee['genesis_hash']!=record['genesis_hash']):return False
            if cancel['replaces']==record['transaction_id']:break
            if position is None:
                expected_position=count
                with closing(account._all_batches(reverse=True)) as rows:
                    for _ in range(count):
                        row=next(rows,None)
                        if row is None:break
                        index,_,candidate=row
                        if index!=expected_position:raise ValueError('GG_PAYMENT_CANCELLATION_CHAIN')
                        expected_position-=1
                        if candidate==raw:
                            position=index;break
                if position is None or account.original(str(position))!=raw:return False
            previous_position=position-1
            if previous_position<=target_position:return False
            previous=operations.decode_authorization(account.original(str(previous_position)),node.anchor)
            if 'cancel' not in previous['intent'] or cancel['replaces']!=operations.authorization_id(previous['fee']):return False
            link=previous;position=previous_position
        else:return False
    selector=operations.receipt_selector(fee['sender'],fee['nonce'])
    packet=node.selected_proof('registry',selector)
    result=operations.outcome(raw,packet,node.anchor,binary=node.binary,stamp=node._stamp)
    receipt=result.get('receipt');height=result.get('certificate_height')
    identifier=operations.authorization_id(cancellation['fee'])
    if (result.get('state')!='NONCE_CANCELLED' or result.get('matches_original') is not True
            or type(receipt) is not dict or receipt.get('schema')!='gg.financial.operation-receipt.v1'
            or receipt.get('kind')!='NONCE_CANCELLED' or receipt.get('authorization_id')!=identifier
            or receipt.get('sender')!=fee['sender'] or receipt.get('nonce')!=fee['nonce']
            or receipt.get('operation_root')!=fee['operation_root'] or type(height) is not int or height<=0):return False
    check()
    record.update(state='CANCELLED',receipt={'receipt_outcome':'NONCE_CANCELLED','certificate_height':height,
        'receipt_scope':'nonce-cancellation','authorization_id':identifier,'sender':fee['sender'],
        'nonce':fee['nonce'],'operation_root':fee['operation_root'],
        'replaces':cancellation['intent']['cancel']['replaces'],'cancelled_transaction_id':record['transaction_id']})
    record.pop('error',None)
    return True


def prepare(controller,args):
    if 'queued_transaction_id' in args:
        return _prepare_queued_payment(controller,args)
    sign_only='sign_only' in args
    if sign_only and (args['sign_only'] is not True or set(args)!={'profile','payments_path','sign_only'}):
        raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    if 'recover_retained' in args:
        return _prepare_retained_recovery(controller,args)
    prepared,_=_tables(controller)
    queue=args.get('queue_for_mining',False)
    if 'queue_for_mining' in args and (type(queue) is not bool or 'payments_path' not in args or 'batch_number' in args):
        raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    slot=args.get('producer_slot',0)
    if 'producer_slot' in args and (not queue or type(slot) is not int or slot not in (0,1)):
        raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
    account,node=_account(controller,args['profile'])
    if controller._transfers.get(account.name) is not None and controller._transfers[account.name].is_alive():
        raise ValueError('GG_PAYMENT_TRANSFER_RUNNING')
    resume='batch_number' in args
    batch=resume or 'payments_path' in args
    if resume:
        if set(args)!={'profile','batch_number'}:raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    elif batch:
        from backend.gg_protocol_setup import read_public
        if set(args)-{'queue_for_mining','producer_slot','sign_only'}!={'profile','payments_path'}:raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
        outputs=read_public(args['payments_path'],32*1024*1024)
        if type(outputs) is not list or not 1<=len(outputs)<=wire.MAX_PAYMENTS:
            raise ValueError('GG_ACCOUNT_PAYMENT_COUNT')
        totals={}
        for row in outputs:
            if type(row) is not dict or set(row)!={'recipient','amount_atomic'}:
                raise ValueError('GG_ACCOUNT_PAYMENT_INTENT')
            address=parse_address(row['recipient'])
            amount=wire.counter(row['amount_atomic'],positive=True,maximum=2**64-1)
            totals[address]=totals.get(address,0)+amount
        recipients=tuple(totals)
    else:
        recipient=parse_address(args['recipient']);amount=args['amount_atomic']
        wire.counter(amount,positive=True,maximum=2**64-1)
        if recipient==account.public_address():raise ValueError('GG_PAYMENT_SELF_RECIPIENT')
        outputs=[{'recipient':format_address(recipient),'amount_atomic':amount}]
        recipients=(recipient,)
    # The miner acquires the drain lock before the account lock.
    relay_route=None
    if queue:key=_batch_route(controller,node,queue_profile=account.name,producer_slot=slot)
    # The background observer also advances this account's durable floor.
    # Keep it on the same certificate while building the unsigned review.
    with account._lock:
        core=_fresh(controller,node,await_header=node.role!='LIGHT')
        if resume:
            raw,original,summary=_review_signed_batch(account,node,args['batch_number'],core)
            totals={}
            for payment in original:
                body=payment['body'];address=body['recipient']
                totals[address]=totals.get(address,0)+int(body['amount_atomic'])
            recipients=tuple(totals);outputs=None;review=None
        for address in recipients:_recipient(node,core,address)
        if resume:
            key=_batch_route(controller,node,original_payments=original)
        else:
            if not queue:
                key=_batch_route(controller,node) if batch and not sign_only else None
            review=_review_payment(account,node,outputs,core,batch=batch and not queue and not sign_only)
            summary=review.summary()
            if not batch:
                # A busy producer must not hide an older signed wallet original.
                key,relay_route=_route(controller,node,account_profile=account.name)
                if key is not None:
                    slot=controller.owner.descriptor()['public_keys'][1:].index(key)
    identifier=secrets.token_hex(16)
    # Replacing an unsigned form invalidates its old confirmation handle.
    for old in [k for k,r in prepared.items() if r['profile']==account.name]:prepared.pop(old)
    if len(prepared)>=16:raise ValueError('GG_PAYMENT_REVIEW_LIMIT')
    prepared[identifier]={'review':review,'outputs':outputs,'profile':account.name,'node':node,'epoch':node._node,
        'account':account,'summary':summary,'producer_key':key,'created_at':time.monotonic(),
        'batch':batch,'queue_for_mining':queue,'producer_slot':slot,'recipients':recipients}
    if relay_route is not None:prepared[identifier]['relay_route']=relay_route
    if resume:
        prepared[identifier].update(batch_number=args['batch_number'],batch_digest=hashlib.sha256(raw).digest())
    if sign_only:prepared[identifier]['sign_only']=True
    public={'state':'REVIEW','review_id':identifier,'profile':account.name,'sender':format_address(account.public_address()),
        'amount_atomic':summary['total_atomic'] if batch else amount,'max_fee_atomic':summary['max_total_fee_atomic'],
        'nonce':summary['first_nonce'],'payment_authorized':False}
    if batch:
        workflow={'sign_only':True} if sign_only else {'queue_for_mining':queue,'producer_slot':slot}
        return {**public,'batch_review':True,'signed_original':resume,**workflow,'payment_count':summary['payments'],'recipient_count':len(recipients),
            'recipients':[{'address':format_address(address),'amount_atomic':str(totals[address])} for address in recipients[:8]]}
    return {**public,'recipient':format_address(recipient)}


def _prepare_retained_recovery(controller,args):
    from backend.gg_protocol_node import OwnedProtocolNode
    from backend.gg_protocol_runtime import local_acceptance

    slot=args.get('producer_slot',0)
    if (not {'profile','recover_retained'}<=set(args)<= {'profile','recover_retained','producer_slot'}
            or args['recover_retained'] is not True or type(slot) is not int or slot not in (0,1)):
        raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    account,node=_account(controller,args['profile'])
    if type(node) is not OwnedProtocolNode:
        raise ValueError('GG_PAYMENT_BATCH_FULL_NODE_REQUIRED')
    local_acceptance(node.anchor,node.settings)
    controller.dispatch('protocol.producer_open',{})
    producer=controller.producer
    key=controller.owner.descriptor()['public_keys'][slot+1]
    epoch=node._node
    deadline=time.monotonic()+30
    def check():
        if (time.monotonic()>=deadline or not _source_active(controller,node,epoch)
                or controller.producer is not producer or controller.accounts.get(account.name) is not account):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')

    with controller._producer_work_scope(node,check,cancel=controller._cancel):
        _check_recovery_idle(controller,key,account)
        producer.reconcile(key,check=check)
        pending=producer.pending_broadcasts(key)
        if not pending or any(state!='UNSENT' for _,state in pending):
            raise ValueError('GG_PAYMENT_RECOVERY_UNSENT_CORES_REQUIRED')
        proof=_sender_witness(node,account,packet=_fresh(controller,node))
        original=account.pending(proof,verifier=(node.binary,node._stamp),authenticated=True)
        if not original:
            raise ValueError('GG_PAYMENT_RECOVERY_ORIGINAL_REQUIRED')
        nonce=account._nonce(account._account)
        raw=account._original_for_nonce(nonce)
        digest=hashlib.sha256(raw).hexdigest()
        # Check every retained candidate against this one original before
        # presenting the review. These checks never claim either journal.
        controller._creator_payment_claim(key,tuple(core for core,_ in pending),check,recovery=(account,digest))
        totals={}
        fees=0
        for payment in original.rows():
            body=payment['body']
            totals[body['recipient']]=totals.get(body['recipient'],0)+int(body['amount_atomic'])
            fees+=int(body['max_fee_atomic'])
        check()

    prepared,_=_tables(controller)
    for old in [k for k,row in prepared.items() if row['profile']==account.name]:prepared.pop(old)
    if len(prepared)>=16:raise ValueError('GG_PAYMENT_REVIEW_LIMIT')
    identifier=secrets.token_hex(16)
    prepared[identifier]={'recover_retained':True,'profile':account.name,'node':node,'epoch':epoch,'account':account,
        'producer':producer,'producer_key':key,'pending':pending,'digest':digest,'created_at':time.monotonic()}
    return {'state':'REVIEW','review_id':identifier,'profile':account.name,'sender':format_address(account.public_address()),
        'batch_review':True,'signed_original':True,'retained_recovery':True,'previous_delivery_unknown':True,
        'retained_block_count':len(pending),'payment_count':len(original),'recipient_count':len(totals),
        'recipients':[{'address':format_address(address),'amount_atomic':str(amount)} for address,amount in list(totals.items())[:8]],
        'amount_atomic':str(sum(totals.values())),'max_fee_atomic':str(fees),'nonce':str(nonce),
        'new_payment_signatures':False,'maximum_broadcasts':1,'payment_authorized':False}


def _queued_receiver_available(controller,key,account,drain):
    """Read the producer's receiver reservations under the work scope."""
    from backend.gg_protocol_inbox import InboxEntry

    book=controller._inbox
    if book is None:return drain is None
    sender=account.public_address()
    if any(candidate._body['window'] is not None or candidate.public_address()==sender
            for candidate in book.entries.values() if candidate._body['producer_key']==key):
        return False
    if drain is None:return True

    policy=controller._relay_policy or {}
    if (policy.get('accept_accounts') is not True or policy.get('auto_forward') is not False
            or policy.get('pool') is not None or drain.get('state')!='DURABLE_RECEIVER_ORIGINALS'
            or drain.get('issued')!={} or 'scoped_account' in drain or 'batch_number' in drain):
        return False
    slot=policy.get('producer_slot')
    keys=controller.owner.descriptor()['public_keys'][1:]
    if type(slot) is not int or not 0<=slot<len(keys) or keys[slot]!=key:return False
    entry=controller._relayed_sources.get(drain.get('profile'))
    return (type(entry) is InboxEntry and entry.book is book and entry._body['producer_key']==key
            and book.entries.get(entry._body['document_hash']) is entry)


def _check_recovery_idle(controller,key,account,*,queued=False,worker=None):
    drain=controller._drains.get(key)
    receiver_busy=not _queued_receiver_available(controller,key,account,drain) if queued else drain is not None
    if (controller._mine_thread is not None and controller._mine_thread.is_alive()
            or receiver_busy):
        raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')
    transfer=controller._transfers.get(account.name)
    if transfer is not None and transfer is not worker and transfer.is_alive():
        raise ValueError('GG_PAYMENT_TRANSFER_RUNNING')


def _queued_payment_context(controller,node,account,producer,identifier,check):
    """Recheck one exact original at the current certified account nonce."""
    proof=_sender_witness(node,account,packet=_fresh(controller,node))
    check()
    with account._lock:
        account.remember_account(proof,verifier=(node.binary,node._stamp))
        if not account._account['financial_account_exists']:
            raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
        nonce=account._nonce(account._account)
        original=account._indexed_payment_original(nonce)
        if original is None:raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
        raw,digest,_,_,batch=original
        journal=account._body['payment_submissions'][digest]
        attempt=journal.get('creator_attempt')
        if journal['state']!='ATTEMPTED' or attempt is None or nonce<int(attempt['until']):
            raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
        key=attempt['key']
        if key not in controller.owner.descriptor()['public_keys'][1:]:
            raise ValueError('GG_PAYMENT_QUEUED_PRODUCER_REQUIRED')
        values=account._pending_payments(authenticated=True,creator=key,nonce_limit=nonce+1)
        if values is None or len(values)!=1:raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
        row=values.rows(0,1)[0]
        record=_record(account,row,batch,raw)
        if record['transaction_id']!=identifier:raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')

    _check_recovery_idle(controller,key,account,queued=True)
    producer.reconcile(key,check=check)
    pending=producer.pending_broadcasts(key)
    block=None
    if pending:
        if len(pending)!=1 or pending[0][1]!='UNSENT':
            raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')
        block=pending[0][0]
        _,core=producer._verified_original(block,check=check)
        if core['body']['producer_key']!=key or core['body']['payments']!=[row]:
            raise ValueError('GG_PAYMENT_LOCAL_PRODUCER_BUSY')
    check()
    return (key,block,record['document_hash'],record['nonce']),values,record


def _prepare_queued_payment(controller,args):
    from backend.gg_protocol_node import OwnedProtocolNode

    identifier=args['queued_transaction_id']
    if set(args)!={'profile','queued_transaction_id'} or type(identifier) is not str or not wire.HASH.fullmatch(identifier):
        raise ValueError('GG_PAYMENT_BATCH_ARGUMENTS')
    account,node=_account(controller,args['profile'])
    if type(node) is not OwnedProtocolNode:raise ValueError('GG_PAYMENT_BATCH_FULL_NODE_REQUIRED')
    controller.dispatch('protocol.producer_open',{})
    producer=controller.producer
    epoch=node._node
    deadline=time.monotonic()+30
    def check():
        if (time.monotonic()>=deadline or not _source_active(controller,node,epoch) or controller.producer is not producer
                or controller.accounts.get(account.name) is not account):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')

    with controller._producer_work_scope(node,check,cancel=controller._cancel):
        binding,_,record=_queued_payment_context(controller,node,account,producer,identifier,check)
        prepared,_=_tables(controller)
        for old in [key for key,row in prepared.items() if row['profile']==account.name]:prepared.pop(old)
        if len(prepared)>=16:raise ValueError('GG_PAYMENT_REVIEW_LIMIT')
        review_id=secrets.token_hex(16)
        prepared[review_id]={'profile':account.name,'account':account,'node':node,'epoch':epoch,'producer':producer,
            'queued_transaction_id':identifier,'binding':binding,'created_at':time.monotonic()}
    return {**_public(record),'state':'REVIEW','review_id':review_id,'signed_original':True,
        'queued_original':True,'payment_authorized':False}


def _confirm_queued_payment(controller,request):
    node,account,producer=request['node'],request['account'],request['producer']
    deadline=time.monotonic()+30
    def check_source():
        if (not _source_active(controller,node,request['epoch']) or controller.producer is not producer
                or controller.accounts.get(account.name) is not account):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')

    def check():
        if time.monotonic()>=deadline:raise ValueError('GG_PAYMENT_WORK_STOPPED')
        check_source()

    identifier=request['queued_transaction_id']
    with controller._producer_work_scope(node,check,cancel=controller._cancel):
        binding,values,record=_queued_payment_context(controller,node,account,producer,identifier,check)
        if binding!=request['binding']:raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
        key,block,_,_=binding
        if block is None:block=producer.produce(key,values,check=check)['block']
        check()
        record.update(block=block,index=0,state='SENDING')
        _hint(account,identifier,record)
        _,records=_tables(controller)
        records[identifier]=record
        def check_work():
            if controller._transfers.get(account.name) is not worker:
                raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
            _check_recovery_idle(controller,key,account,queued=True,worker=worker)

        worker=threading.Thread(target=_regular_send,args=(controller,node,account,record,key),
            kwargs={'check_source':check_source,'check_work':check_work},name='GG-payment-once',daemon=True)
        record['_local_worker']=worker
        controller._transfers[account.name]=worker
        worker.start()
    return _public(record)


def _confirm_retained_recovery(controller,request):
    node,account,producer=request['node'],request['account'],request['producer']
    key,pending=request['producer_key'],request['pending']
    deadline=time.monotonic()+90
    def check():
        if (time.monotonic()>=deadline or not _source_active(controller,node,request['epoch'])
                or controller.producer is not producer or controller.accounts.get(account.name) is not account):
            raise ValueError('GG_PAYMENT_RECOVERY_SOURCE_CHANGED')

    while True:
        with controller._producer_work_scope(node,check,cancel=controller._cancel):
            _check_recovery_idle(controller,key,account)
            producer.reconcile(key,check=check)
            if producer.pending_broadcasts(key)!=pending:
                raise ValueError('GG_PAYMENT_RECOVERY_SOURCE_CHANGED')
            result=controller._submit_mined_prefix(key,pending,check,recovery=(account,request['digest']))
            if result is None:
                return {'state':'WORK_ATTEMPTS_FINISHED','retained_recovery':True,'payments_executed_asserted':False}
            if result['state'] not in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WAITING_FOR_RESOURCE_BUDGET'):
                return {**result,'retained_recovery':True}
            # Only prune work waits before any journal claim. The protected
            # creator marker wins even if a future result is misclassified.
            if producer.pending_broadcasts(key)!=pending:
                raise ValueError('GG_PAYMENT_RECOVERY_SOURCE_CHANGED')
        _await_work_retry(node,result,controller._cancel,deadline,check,poll_seconds=.2)


def _anchor_work_retry_status(node,outcome,timeout):
    """Return when an owned head warrants another independent proof read."""
    previous=outcome['wait_after_certificate_height']
    epoch_start=outcome['next_epoch_start_ns']
    if node._verified_work_epoch_advanced(previous,epoch_start):return True
    head=work_retry_head(node._work_head_observation(timeout))
    if head is None:return None
    height,header_time=head
    # A new economic epoch can move the anchor before height rotation.
    # At its first header the normal proof check can still require a successor.
    return height>=outcome['wait_until_certificate_height'] or height>previous and header_time>=epoch_start


def _epoch_work_retry_status(node,outcome,crossed,deadline,check,*,probe_seconds):
    """Take one bounded scheduling observation before another full proof read."""
    previous=outcome['wait_after_certificate_height']
    epoch_start=outcome['next_epoch_start_ns']
    if node._verified_work_epoch_advanced(previous,epoch_start):
        check()
        return True,crossed
    remaining=deadline-time.monotonic()
    if remaining<=0:return None,crossed
    head=work_retry_head(node._work_head_observation(min(1,remaining)))
    check()
    if head is None:return None,crossed
    height,header_time=head
    if height<=previous or header_time<epoch_start:return False,crossed
    # Header H certifies state H-1. A raw status only schedules an
    # independent SDK read once it indicates the successor is available.
    if outcome['reason']=='CERTIFIED_EPOCH_ADVANCE_PENDING':crossed=previous
    if crossed is not None:return height>crossed,crossed
    if height>previous+1:
        probe_timeout=min(.2,probe_seconds,deadline-time.monotonic())
        if probe_timeout<=0:return False,None
        predecessor_ready=node._work_epoch_predecessor_observed(height,epoch_start,probe_timeout)
        check()
        # A skipped header may already be in the new epoch. An unavailable
        # predecessor must not force another successor that is already present.
        if predecessor_ready is None:return False,None
        return predecessor_ready,height
    return False,height


def _await_work_retry(node,outcome,cancel,deadline,check,*,poll_seconds=.05):
    from backend.gg_protocol_node import OwnedProtocolNode
    epoch_start=outcome.get('next_epoch_start_ns');previous=outcome.get('wait_after_certificate_height')
    if type(node) is not OwnedProtocolNode or epoch_start is None or previous is None:
        cancel.wait(min(poll_seconds,max(0,deadline-time.monotonic())));return
    if 'wait_until_certificate_height' in outcome:
        until=min(deadline,time.monotonic()+4)
        while (remaining:=until-time.monotonic())>0:
            check()
            ready=_anchor_work_retry_status(node,outcome,min(.05,remaining))
            check()
            if ready is True:return
            delay=poll_seconds if ready is None else min(.05,poll_seconds)
            if cancel.wait(min(delay,max(0,until-time.monotonic()))) or ready is None:return
        return
    crossed=None
    until=min(deadline,time.monotonic()+4)
    while time.monotonic()<until:
        check()
        ready,crossed=_epoch_work_retry_status(node,outcome,crossed,until,check,probe_seconds=poll_seconds)
        if ready is True:return
        if ready is None:
            cancel.wait(min(poll_seconds,max(0,until-time.monotonic())))
            break
        if cancel.wait(min(.25,poll_seconds,max(0,until-time.monotonic()))):return


def _regular_send(controller,node,account,record,key,*,check_source=None,check_work=None):
    deadline=time.monotonic()+90;epoch=node._node
    def check():
        if (time.monotonic()>=deadline or controller._cancel.is_set()
                or controller.node is not node or node._node is not epoch):
            raise ValueError('GG_PAYMENT_WORK_STOPPED')
        if check_source is not None:check_source()
        node._check_start()
    try:
        work_ready=False
        for _ in range(128):
            with controller._producer_work_scope(node,check,cancel=controller._cancel):
                if check_work is not None:check_work()
                claim=controller._creator_payment_claim(key,(record['block'],),check)
                work,response=controller.producer.mine_and_submit_exact(key,record['block'],attempts=65536,
                    use_retained=work_ready,check=check,claim_creator_payments=claim)
            work_ready=work.get('state')=='DURABLE_NETWORK_WORK'
            outcome=response if response is not None else work
            state=outcome.get('state')
            if state=='SDK_SELECTED':return
            if state in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WORK_EXHAUSTED',
                         'WAITING_FOR_RESOURCE_BUDGET'):
                if outcome.get('nonce_space_exhausted'):raise ValueError('GG_PAYMENT_WORK_EXHAUSTED')
                if state=='STALE_WORK_NOT_BROADCAST':work_ready=False
                options={'poll_seconds':.25} if state=='WAITING_FOR_RESOURCE_BUDGET' else {}
                _await_work_retry(node,outcome,controller._cancel,deadline,check,**options);continue
            if state not in ('MEMPOOL_ACCEPTED','BROADCAST_PREVIOUSLY_SEEN'):
                raise ValueError('GG_PAYMENT_SUBMISSION_UNRESOLVED')
            return
        raise ValueError('GG_PAYMENT_WORK_EXHAUSTED')
    except Exception as error:
        _submission_failed(controller,account,record,controller._code(error))


def _relay_send(controller,relay,account,record,*,reviewed=None):
    try:
        if reviewed is not None:
            from backend.gg_protocol_payment_relay import ensure
            ensure(controller,reviewed=reviewed)
        relay._transfer_account(account,record['batch'])
    except Exception as error:
        _submission_failed(controller,account,record,controller._code(error))
        return
    transfer=relay._relay_views.get(account.name,{})
    if transfer.get('state')=='DURABLE_RECEIVER_ORIGINALS' and transfer.get('document_hash')==record['document_hash']:
        with controller._view_lock:
            if record.get('state') not in ('APPLIED','REJECTED','CANCELLED'):
                record['state']='RELAY_ACCEPTED'
                record.pop('error',None)
    else:
        _submission_failed(controller,account,record,transfer.get('last_error','GG_PAYMENT_SUBMISSION_UNRESOLVED'))


def confirm(controller,args):
    prepared,records=_tables(controller)
    request=prepared.pop(args['review_id'],None)
    if request is None:raise ValueError('GG_PAYMENT_REVIEW_REQUIRED')
    account=request['account'];node=request['node']
    queue=request.get('queue_for_mining',False)
    sign_only=request.get('sign_only') is True
    slot=request.get('producer_slot',0)
    if (controller.node is not node or node._node is not request['epoch']
            or controller.accounts.get(account.name) is not account or time.monotonic()-request['created_at']>120):
        raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
    if request.get('recover_retained'):
        return _confirm_retained_recovery(controller,request)
    if 'queued_transaction_id' in request:
        return _confirm_queued_payment(controller,request)
    def check():
        if controller._cancel.is_set() or controller.node is not node or node._node is not request['epoch']:
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
    relay_route=None
    if queue:key=_batch_route(controller,node,queue_profile=account.name,producer_slot=slot)
    with account._lock:
        core=_fresh(controller,node,await_header=node.role!='LIGHT')
        for address in request['recipients']:_recipient(node,core,address)
        if 'batch_number' in request:
            batch=request['batch_number']
            raw,original,summary=_review_signed_batch(account,node,batch,core)
            if hashlib.sha256(raw).digest()!=request['batch_digest'] or summary!=request['summary']:
                raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
            if _batch_route(controller,node,original_payments=original)!=request['producer_key']:
                raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
        else:
            if request['review']._head!=account._body['batch_head']:raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
            review=_review_payment(account,node,request['outputs'],core,batch=request['batch'] and not queue and not sign_only)
            if review.summary()!=request['summary']:raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
            if sign_only:key=None
            elif not queue:
                if request['batch']:
                    key=_batch_route(controller,node)
                else:
                    key,relay_route=_route(controller,node,reviewed_key=request['producer_key'],
                        reviewed_relay=request.get('relay_route'),account_profile=account.name)
            if key!=request['producer_key']:raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
            if not request['batch'] and key is not None:
                keys=controller.owner.descriptor()['public_keys'][1:]
                if not 0<=slot<len(keys) or keys[slot]!=key:raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
            batch=account.next_batch_reference()['number']
            raw=account.sign(review,check=check)
    if sign_only:
        return {'state':'BATCH_RESULT','profile':account.name,'batch':str(batch),'sender':format_address(account.public_address()),
            'payment_count':request['summary']['payments'],'amount_atomic':request['summary']['total_atomic'],
            'sign_only':True,'submission_state':'SIGNED_UNSENT','payments_executed_asserted':False}
    if request['batch']:
        submission_reason=''
        try:
            check()
            submission_args={'profile':account.name,'producer_slot':slot}
            if not queue:
                submission_args.update(transactions_per_block=request['summary']['payments'],batch_number=batch)
            outcome=controller.dispatch('protocol.submit_account',submission_args)
            submission=outcome['state']
            reason=outcome.get('mempool_reason') or outcome.get('reason')
            if isinstance(reason,str) and re.fullmatch('[A-Z][A-Z0-9_]{1,127}',reason):submission_reason=reason
        except Exception as error:
            # This review already produced a durable original. Read its actual
            # transport disposition and require the ordinary recovery path.
            try:submission='SIGNED_UNSENT' if account.payment_submission_status(raw)['state']=='UNSENT' else 'UNRESOLVED'
            except Exception:submission='UNRESOLVED'
            submission_reason=controller._code(error)
        return {'state':'BATCH_RESULT','profile':account.name,'batch':str(batch),'sender':format_address(account.public_address()),
            'payment_count':request['summary']['payments'],'amount_atomic':request['summary']['total_atomic'],
            'queue_for_mining':queue,'submission_state':submission,'submission_reason':submission_reason,'payments_executed_asserted':False}
    payment=wire.decode_payment_document(raw,node.anchor)[0]
    body=payment['body'];identifier=wire.intent_id(pack(payment))
    record=_record(account,payment,batch,raw);record['state']='SIGNED_UNSENT'
    records[identifier]=record
    try:
        check()
        if request['producer_key'] is None:
            relay=relay_route[0]
            worker=threading.Thread(target=_relay_send,args=(controller,relay,account,record),
                kwargs={'reviewed':relay_route},name='GG-payment-relay-once',daemon=True)
            relay._transfers[account.name]=worker
        else:
            # The shared miner and this exact worker both reserve the same
            # protected account prefix at the creator's one-shot send boundary.
            queued=controller.dispatch('protocol.submit_account',{'profile':account.name,'producer_slot':slot,'transactions_per_block':1})
            cores=queued.get('cores',[])
            if len(cores)!=1:raise ValueError('GG_PAYMENT_CORE_UNAVAILABLE')
            from backend.gg_protocol_producer import decode_core
            block=cores[0]['block'];original=decode_core(controller.producer.original(block),node.anchor)
            if (original['body']['producer_key']!=request['producer_key']
                    or original['body']['payments']!=[payment]):raise ValueError('GG_PAYMENT_CORE_MISMATCH')
            record.update(block=block,index=0)
            _hint(account,identifier,record)
            worker=threading.Thread(target=_regular_send,args=(controller,node,account,record,request['producer_key']),
                name='GG-payment-once',daemon=True)
        record.update(state='SENDING',_local_worker=worker)
        controller._transfers[account.name]=worker;worker.start()
    except Exception as error:
        _submission_failed(controller,account,record,controller._code(error),raw)
    return _public(record)


def _blocking_original(account,records):
    """Read the original at the last verified account nonce without claiming it."""
    from backend import gg_protocol_operations as operations

    trust=account.anchor()
    with account._lock:
        account._check()
        if account._account is None or not account._account['financial_account_exists']:
            return None,None
        nonce=account._nonce(account._account)
        if nonce>=int(account._body['next_nonce']):return None,None
        original=account._original_batch_for_nonce(nonce)
        if original is None:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        batch,raw=original
        context={'nonce':str(nonce),'certificate_height':account._tip[0]}
        if unpack(raw).get('schema')==operations.DOCUMENT:
            authorization=operations.decode_authorization(raw,trust)
            fee=authorization['fee']['body']
            if fee['sender']!=account.public_address() or fee['nonce']!=str(nonce):
                raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            context.update(kind='OPERATION',authorization_id=operations.authorization_id(authorization['fee']))
            cancellation=authorization['intent'].get('cancel')
            if cancellation is None:return context,None
            submission=account.operation_submission_status(raw)['state']
            payment_original=account._indexed_payment_original(nonce,include_replaced=True)
            if payment_original is None:
                # Legacy journals can predate the payment-submission index.
                with closing(account._all_batches(reverse=True)) as rows:
                    for position,meta,_ in rows:
                        if int(meta['start_nonce'])<=nonce<int(meta['end_nonce']):
                            payment_original=(account.original(str(position)),None,None,None,position)
                            break
            if payment_original is None:return context,None
            payment_raw,_,_,_,payment_batch=payment_original
            if unpack(payment_raw).get('schema')!=wire.PAYMENT_DOCUMENT:return context,None
            matches=[payment for payment in _journal_payment_rows(account,payment_raw,trust)
                if payment['body']['sender']==account.public_address() and payment['body']['nonce']==str(nonce)]
            if len(matches)!=1:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            record=_journal_payment_record(account,trust,matches[0],payment_batch,payment_raw)
            identifier=record['transaction_id']
            # A superseding CLI cancellation is still visible for receipt checks.
            # Only the directly linked exact UNSENT authorization can be reviewed here.
            disposition=submission if cancellation['replaces']==identifier else 'UNKNOWN'
            previous=records.get(identifier)
            if previous is None or previous['profile']!=account.name:
                record['state']='UNRESOLVED'
                records[identifier]=record
            else:
                record=previous
            return {**context,'kind':'CANCELLATION'},_public({**record,'cancellation_submission':disposition})
        matches=[payment for payment in _journal_payment_rows(account,raw,trust)
            if payment['body']['sender']==account.public_address() and int(payment['body']['nonce'])==nonce]
        if len(matches)!=1:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        record=_journal_payment_record(account,trust,matches[0],batch,raw)
        try:submission=account.payment_submission_status(raw,include_creator_queue=True)
        except (ValueError,OSError,sqlite3.Error):submission={}
        record['state']=_journal_payment_state('UNRESOLVED',submission,nonce)
        identifier=record['transaction_id']
        previous=records.get(identifier)
        if previous is None or previous['profile']!=account.name:
            records[identifier]=record
        return {**context,'kind':'PAYMENT'},_public(record)


def history(controller,args):
    with _read_journal_account(controller,args) as account:
        return _history(controller,account,args)


def _history(controller,account,args):
    _,records=_tables(controller)
    trust=account.anchor()
    pending_only=args.get('pending_only',False)
    if type(pending_only) is not bool or pending_only and set(args)-JOURNAL_WALLET_FIELDS!={'profile','pending_only'}:
        raise ValueError('GG_PAYMENT_HISTORY_ARGUMENTS')
    if pending_only:
        original,payment=_blocking_original(account,records)
        return {'blocking_original':original,'payments':[payment] if payment is not None else [],
            'next_before_batch':None,'history_is_execution_proof':False}
    limit=args.get('limit',20)
    if type(limit) is not int or not 1<=limit<=50:raise ValueError('GG_PAYMENT_HISTORY_LIMIT')
    cursor=args.get('before_batch');position=None
    if cursor is None:batch=int(account.batch_count())
    else:
        if type(cursor) is not str or re.fullmatch(r'[1-9][0-9]{0,19}(?::[0-9]{1,9})?',cursor) is None:
            raise ValueError('GG_PAYMENT_HISTORY_CURSOR')
        parts=cursor.split(':');batch=int(parts[0]);position=int(parts[1]) if len(parts)>1 else None
        if batch>int(account.batch_count()):raise ValueError('GG_PAYMENT_HISTORY_CURSOR')
    rows=[];next_cursor=None
    while batch>0 and len(rows)<limit:
        raw=account.original(str(batch));value=unpack(raw)
        if value.get('schema')!=wire.PAYMENT_DOCUMENT:batch-=1;position=None;continue
        payments=_journal_payment_rows(account,raw,trust)
        try:submission=account.payment_submission_status(raw,include_creator_queue=True)
        except (ValueError,OSError,sqlite3.Error):submission={}
        index=len(payments)-1 if position is None else position
        if not 0<=index<len(payments):raise ValueError('GG_PAYMENT_HISTORY_CURSOR')
        while index>=0 and len(rows)<limit:
            payment=payments[index];body=payment['body'];identifier=wire.intent_id(pack(payment))
            record=records.get(identifier)
            if record is None:
                record=_journal_payment_record(account,trust,payment,batch,raw)
                records[identifier]=record
            state=_journal_payment_state(record['state'],submission,body['nonce'])
            rows.append(_public({**record,'state':state}));index-=1
        if index>=0:next_cursor=str(batch)+':'+str(index);break
        batch-=1;position=None
        if batch>0:next_cursor=str(batch)
    if batch<=0:next_cursor=None
    return {'payments':rows,'next_before_batch':next_cursor,'history_is_execution_proof':False}


def _retained_status(controller,account,record,hint,*,search_history):
    """Read an exact receipt from the pinned SDK history with a stopped node."""
    if not search_history or record['state'] in ('APPLIED','REJECTED','CANCELLED'):
        return _public(record)
    from backend import gg_dagoblin_explorer as explorer

    node=controller.node
    generation=getattr(controller,'_connection_generation',0)
    trust=account.anchor()
    if record['sender']!=format_address(account.public_address()) or trust['genesis_hash']!=record['genesis_hash']:
        raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
    chain='dagoblin-testnet:'+record['genesis_hash']
    args={'chain_id':chain,'asset_id':chain+'/native:GG-TEST','address':record['sender'],
          'transaction_id':record['transaction_id']}
    cursor, first_height=record.get('_retained_receipt_cursor',(None,None))
    try:
        if hint is not None and cursor is None:
            result=explorer.query(controller,'receipt',{**args,'block_hash':hint['block'],'index':hint['index']})
        else:
            result=explorer.query(controller,'transaction',{**args,'cursor':cursor})
        if (controller.node is not node or getattr(controller,'_connection_generation',0)!=generation
                or controller.accounts.get(account.name,account) is not account or account.anchor()!=trust):
            raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
        with account._lock:
            account._check()
        if result.get('state')=='UNAVAILABLE':
            raise ValueError('GG_PAYMENT_RETAINED_RECEIPT_UNAVAILABLE')
        height=result.get('certificate_height')
        if (result.get('source')!='RETAINED' or type(height) is not int or height<=0
                or any(result.get(key)!=args[key] for key in ('chain_id','asset_id','address'))):
            raise ValueError('GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
        row=result.get('transaction')
        if row is not None:
            if (row.get('verification')!='SDK_VERIFIED_RECEIPT' or row.get('certificate_height')!=height
                    or any(row.get(k)!=record[k] for k in ('transaction_id','sender','recipient','amount_atomic'))):
                raise ValueError('GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
            outcome=row['status']
            record.update(state='APPLIED' if outcome=='APPLIED' else 'REJECTED',
                block=row['block_hash'],index=row['index'],
                receipt={'receipt_outcome':outcome,'certificate_height':height,'source':'RETAINED'})
            for name in ('receipt_search','receipt_search_height','receipt_search_source','_retained_receipt_cursor'):
                record.pop(name,None)
        else:
            state=result.get('state')
            next_cursor=result.get('next_cursor')
            if state not in ('PARTIAL','NOT_FOUND') or (state=='PARTIAL')!=(type(next_cursor) is str):
                raise ValueError('GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
            covered=min(first_height,height) if first_height is not None else height
            if state=='PARTIAL':
                record['_retained_receipt_cursor']=next_cursor,covered
            else:
                record.pop('_retained_receipt_cursor',None)
            record.update(receipt_search=state,receipt_search_height=covered,receipt_search_source='RETAINED')
    except (OSError,ValueError,KeyError,TypeError) as error:
        if str(error)=='GG_SCAN_CURSOR':
            record.pop('_retained_receipt_cursor',None)
        record['error']=controller._code(error)
    else:
        record.pop('error',None)
    return _public(record)


def status(controller,args):
    identifier=args['transaction_id']
    if type(identifier) is not str or wire.HASH.fullmatch(identifier) is None:raise ValueError('GG_PAYMENT_TRANSACTION_ID')
    search_history=args.get('search_history',False)
    if type(search_history) is not bool:raise ValueError('GG_PAYMENT_HISTORY_SEARCH')
    with _read_journal_account(controller,args) as account:
        return _status(controller,account,identifier,search_history=search_history)


def _status(controller,account,identifier,*,search_history):
    _,records=_tables(controller)
    node=controller.node
    live=node is not None and node.process_ready()
    epoch=getattr(node,'_node',None)
    def check():
        if not _source_active(controller,node,epoch):raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
    if live:check()
    record=records.get(identifier);hint=_hint(account,identifier)
    if record is None and hint is not None:
        raw=account.original(hint['batch'])
        trust=account.anchor()
        for payment in _journal_payment_rows(account,raw,trust):
            if wire.intent_id(pack(payment))==identifier:
                record=_journal_payment_record(account,trust,payment,hint['batch'],raw);records[identifier]=record;break
    if record is None or record['profile']!=account.name:raise ValueError('GG_PAYMENT_ORIGINAL_REQUIRED')
    if account.anchor()['genesis_hash']!=record['genesis_hash']:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
    if not live:return _retained_status(controller,account,record,hint,search_history=search_history)
    worker=record.get('_local_worker')
    if worker is not None:
        if worker.is_alive():
            # This exact local worker still owns the work and submission.
            # Receipt polling can contend with its live certificate on the
            # same node. The next poll after exit verifies the SDK outcome.
            check()
            return _public(record)
        record.pop('_local_worker',None)
    # Exact receipt proofs attest history. Keep the source and SDK checks,
    # while leaving the signed-header age requirement in payment admission.
    try:
        if _cancelled(account,node,record,check=check):return _public(record)
    except (OSError,ValueError,KeyError,TypeError) as error:
        record['error']=controller._code(error)
    check()
    # A previously SDK-certified cancellation is terminal even if a subsequent
    # proof lookup is temporarily unavailable. It never falls into relay lookup.
    if record.get('state')=='CANCELLED':return _public(record)
    relay=getattr(controller,'_payment_relay_runtime',None) or controller
    transfer=relay._relay_views.get(account.name,{})
    if transfer.get('document_hash')==record['document_hash']:
        if transfer.get('state')=='TRANSFER_STOPPED_OR_UNRESOLVED':
            _submission_failed(controller,account,record,transfer.get('last_error','GG_PAYMENT_SUBMISSION_UNRESOLVED'))
        elif transfer.get('state')=='DURABLE_RECEIVER_ORIGINALS' and record.get('state') not in ('APPLIED','REJECTED'):
            record['state']='RELAY_ACCEPTED'
    elif record['state'] in ('SIGNED_UNSENT','SIGNED_QUEUED','OUTCOME_PENDING','UNRESOLVED'):
        submission={}
        try:
            raw=account.original(record['batch'])
            if hashlib.sha256(raw).hexdigest()==record['document_hash']:
                submission=account.payment_submission_status(raw,include_creator_queue=True)
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):pass
        record['state']=_journal_payment_state(record['state'],submission,record['nonce'])
    location={'block':record['block'],'index':record['index']} if 'block' in record else None
    if location is None and hint is not None:location={'block':hint['block'],'index':hint['index']}
    from backend.gg_protocol_node import OwnedProtocolNode
    owned=isinstance(node,OwnedProtocolNode)
    if location is None and not search_history:
        check()
        if record['state'] in ('SIGNED_UNSENT','SIGNED_QUEUED'):return _public(record)
        if not owned:
            from backend.gg_protocol_payment_relay import ensure
            relay=ensure(controller)
            discovered=relay.node._call({'method':'account_receipt','document_hash':record['document_hash'],'nonce':record['nonce']})
            if discovered.get('state')=='RECEIPT_LOCATION':
                location={'block':discovered.get('block'),'index':discovered.get('index')}
    check()
    if location is None and not (owned or search_history):return _public(record)
    try:
        if location is None:
            from backend import gg_dagoblin_explorer as explorer
            # A polling payment can arrive in the newest page after a miss.
            # Only explicit history searches advance towards older pages.
            result=explorer.query(controller,'transaction',{
                'transaction_id':identifier,'cursor':record.get('_history_cursor') if search_history else None})
            check()
            row=result.get('transaction')
            if row is None:
                if not search_history:return _public(record)
                cursor=result.get('next_cursor')
                if result.get('state')=='PARTIAL' and type(cursor) is str:
                    record.update(receipt_search='PARTIAL',_history_cursor=cursor)
                    record.pop('error',None)
                elif result.get('state')=='NOT_FOUND':
                    record['receipt_search']='NOT_FOUND'
                    record.pop('_history_cursor',None)
                    record.pop('error',None)
                return _public(record)
            if (row.get('verification')!='SDK_VERIFIED_RECEIPT'
                    or type(row.get('certificate_height')) is not int or row['certificate_height']<=0
                    or any(row.get(k)!=record[k] for k in ('transaction_id','sender','recipient','amount_atomic'))):
                raise ValueError('GG_PAYMENT_HISTORY_RECEIPT_MISMATCH')
            location={'block':row['block_hash'],'index':row['index']}
            outcome=row['status'];height=row['certificate_height']
        else:
            selector={**location,'transaction_id':identifier}
            if owned:
                _,proof=node.selected_verification('receipt',selector)
            else:
                packet=node.selected_proof('receipt',selector)
                proof=financial.verify_receipt(packet,node.anchor,expected_transaction_id=identifier,binary=node.binary,stamp=node._stamp)
            outcome=proof['financial_receipt']['outcome'];height=int(proof['certificate_height'])
        check()
        record.update(state='APPLIED' if outcome=='APPLIED' else 'REJECTED',block=location['block'],index=location['index'],
            receipt={'receipt_outcome':outcome,'certificate_height':height})
        for name in ('receipt_search','receipt_search_height','receipt_search_source','_history_cursor','_retained_receipt_cursor'):
            record.pop(name,None)
        _hint(account,identifier,record)
        with account._lock:
            account_packet=node.selected_proof('account',account.public_address())
            check()
            account.remember_account(account_packet,verifier=(node.binary,node._stamp))
    except (OSError,ValueError,KeyError,TypeError) as error:
        record['error']=controller._code(error)
    else:
        record.pop('error',None)
    check()
    return _public(record)


def dispatch(controller,command,args):
    if command=='protocol.payment_prepare':return prepare(controller,args)
    if command=='protocol.payment_confirm':return confirm(controller,args)
    if command=='protocol.payment_cancel_review':
        _tables(controller)[0].pop(args['review_id'],None)
        return {'state':'CANCELLED','signatures_created':False}
    if command=='protocol.payment_status':return status(controller,args)
    if command=='protocol.payment_history':return history(controller,args)
    raise ValueError('GG_PROTOCOL_COMMAND')
