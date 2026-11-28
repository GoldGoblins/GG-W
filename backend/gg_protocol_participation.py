"""Reviewed producer admission, public governance and holder fee claims.

Public proposal identifiers are local selectors, never authority. Only a fresh,
one-use in-process review authorizes signing or one bounded submission. Status,
reconnect and catalogue discovery never send, renew or change a node's role.
"""
from copy import deepcopy
import base64
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from backend import gg_financial_dag as financial, gg_financial_economy as economy
from backend import gg_financial_protocol as protocol, gg_protocol_operations as operations
from backend import gg_financial_wire as wire
from backend import gg_protocol_governance as governance, gg_protocol_upgrade as upgrade
from backend import gg_protocol_setup as setup, gg_protocol_connections as connections
from backend.gg_account_address import format_address,parse_address
from backend.gg_consensus_membership import public_label
from backend.gg_node_store import pack, unpack
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_protocol_payments import _fresh
from backend.platform_files import atomic_replace, secure_open, sync_directory

COMMANDS = {
    'protocol.producer_registration_choices': set(),
    'protocol.producer_registration_review': {'profile','producer_slot','label','platform','max_fee_atomic','attempts'},
    'protocol.producer_registration_confirm': {'review_id'},
    'protocol.producer_registration_cancel': {'review_id'},
    'protocol.producer_registration_status': {'profile','producer_slot','batch_number'},
    'protocol.governance_choices': set(),
    'protocol.governance_status': {'proposal_id','profile','batch_number'},
    'protocol.governance_review': {'action','proposal_id','profile','funding_profile','max_fee_atomic',
        'activation_height','expires_height','wallet_registration','next_committee','path'},
    'protocol.governance_confirm': {'review_id'},
    'protocol.governance_cancel': {'review_id'},
    'protocol.holder_wallet_status': {'profile','genesis_hash','address','batch_number'},
    'protocol.holder_wallet_review': {'profile','genesis_hash','address','amount_atomic','max_fee_atomic'},
    'protocol.holder_wallet_confirm': {'review_id'},
    'protocol.holder_wallet_cancel': {'review_id'},
    'protocol.holder_wallet_proof': {'profile','genesis_hash','address','batch_number'},
    'protocol.payment_nonce_cancel_review': {'profile','transaction_id','nonce'},
    'protocol.payment_nonce_cancel_confirm': {'review_id'},
    'protocol.payment_nonce_cancel_cancel': {'review_id'},
}
PROOF_COMMANDS = frozenset(command for command in COMMANDS if not command.endswith('_cancel'))
MAX_REVIEWS = 8
MAX_PROPOSALS = 16
MAX_STORE_BYTES = 4*1024*1024
REVIEW_SECONDS = 120
IDENTIFIER = re.compile(r'[0-9a-f]{32}')
STORE_SCHEMA = 'gg.protocol.public-proposals.v1'
_ACTIONS = {
    'draft_upgrade': {'activation_height','expires_height','wallet_registration'},
    'draft_holder_fees': {'activation_height','expires_height'},
    'draft_work_overlap': {'activation_height','expires_height'},
    'draft_supply_expansion': {'activation_height','expires_height','supply_expansion'},
    'draft_committee': {'expires_height','next_committee'},
    'ballot': {'proposal_id','profile'},
    'readiness': {'proposal_id','profile'},
    'consent': {'proposal_id','profile'},
    'submit': {'proposal_id','funding_profile','max_fee_atomic'},
    'import': {'path'},
    'export': {'proposal_id','path'},
}


def _require(value, code):
    if not value:
        raise ValueError('GG_PROTOCOL_PARTICIPATION_'+code)


def _tables(controller):
    if not hasattr(controller, '_participation_reviews'):
        controller._participation_reviews = {}
    rows = controller._participation_reviews
    now = time.monotonic()
    for key, row in tuple(rows.items()):
        if now-row['created'] > REVIEW_SECONDS:
            rows.pop(key)
    return rows


def clear_reviews(controller):
    """Called by runtime observation reset/stop; public documents survive."""
    getattr(controller, '_participation_reviews', {}).clear()


def unlocked(controller, command, args):
    if command.endswith('_cancel'):
        return True
    if command.endswith('_confirm'):
        row = _tables(controller).get(args.get('review_id'))
        return row is not None and all(controller.accounts.get(a.name) is a for a in row['accounts'])
    if command in ('protocol.holder_wallet_status','protocol.holder_wallet_review','protocol.holder_wallet_proof'):
        return args.get('profile') in controller.accounts
    if command == 'protocol.producer_registration_review':
        return args.get('profile') in controller.accounts and controller.owner is not None
    if command == 'protocol.payment_nonce_cancel_review':
        return args.get('profile') in controller.accounts
    if command == 'protocol.governance_review':
        if args.get('action') in ('ballot','readiness','consent'):
            name = args.get('profile')
            return governance.unlocked(controller, 'protocol.upgrade_ballot', {'profile':name})
        if args.get('action') == 'submit':
            return args.get('funding_profile') in controller.accounts
    return True


def _context(controller, *, full=False):
    node = controller._node()
    if full:
        _require(type(node) is OwnedProtocolNode, 'FULL_NODE_REQUIRED')
    owner = controller._owned()
    _require(getattr(node, 'owner', None) is owner, 'OWNED_NODE_REQUIRED')
    for profile in (owner, node.profile):
        _require(not profile._closed and not profile._failed and profile._db is not None
            and profile._lease is not None, 'SOURCE_CHANGED')
    core = _fresh(controller, node, await_header=full)
    protocol.verify_selected(core, node.anchor, binary=node.binary, stamp=node._stamp)
    return node, owner, core


def _binding(controller, node, owner, accounts=(), validator=None):
    profiles = (owner, node.profile, *accounts, *((validator,) if validator is not None else ()))
    return {'node':node, 'epoch':node._node, 'owner':owner, 'node_lease':getattr(node,'_lease',None),
        'attempt':getattr(node,'_native_resource_attempt',None), 'binary':str(node.binary),
        'stamp':node._stamp, 'anchor':pack(node.anchor), 'settings':pack(getattr(node,'settings',None)),
        'generation':getattr(controller,'_connection_generation',0),
        'profiles':tuple((p,p._db,p._lease) for p in profiles)}


def _same_binding(controller, binding):
    node = binding['node']
    _require(controller.node is node and node._node is binding['epoch']
        and controller.owner is binding['owner'] and not controller._cancel.is_set()
        and getattr(node,'_lease',None) is binding['node_lease']
        and getattr(node,'_native_resource_attempt',None) is binding['attempt']
        and str(node.binary) == binding['binary'] and node._stamp == binding['stamp']
        and pack(node.anchor) == binding['anchor'] and pack(getattr(node,'settings',None)) == binding['settings']
        and getattr(controller,'_connection_generation',0) == binding['generation'], 'SOURCE_CHANGED')
    for profile, database, lease in binding['profiles']:
        _require(not profile._closed and not profile._failed and profile._db is database
            and profile._lease == lease and database is not None and lease is not None, 'SOURCE_CHANGED')


def _account(controller, name, node, core):
    account = controller.accounts.get(name)
    _require(account is not None and account.anchor() == node.anchor, 'REGISTERED_WALLET_REQUIRED')
    packet = node.selected_proof('account', account.public_address(), packet=core)
    result = financial.verify_account(packet, node.anchor, account.public_address(), binary=node.binary, stamp=node._stamp)
    _require(result['financial_account_exists'] is True, 'REGISTERED_WALLET_REQUIRED')
    account.remember_account(packet)
    return account, packet


def _account_heads(accounts):
    return tuple((a.name,a.public_address(),a._body['batch_head'],str(a._body['next_nonce']),
        str(a._account['financial_account']['nonce'])) for a in accounts)


def _semantic_contract(node, core):
    """Rules approved by the operator, excluding ordinary chain progress.

    Heights, state/commitment roots, timestamps, issuance/epoch counters, work
    anchors and per-block wallet registration counts are not authority. Their
    fresh validity is checked by the existing SDK and intent verifiers instead
    of requiring byte-identical certificates between review and confirmation.
    """
    public = core['state']['protocol']
    policy = operations.wallet_registration_policy(core,node.anchor,binary=node.binary,stamp=node._stamp)
    decision = public.get('upgrade')
    return pack({'committee':public['committee'],'pending_committee':public.get('pending_committee'),
        'version':policy['version'],'wallet_registration_active':policy['active'],
        'wallet_registration_policy':policy['policy'],
        'upgrade_decision':None if decision is None else {key:decision[key] for key in ('body','proposal_root','decided_height')},
        'economic_rules_hash':public['economics']['rules_hash'],
        'economic_policy':node.anchor['genesis']['protocol']['economics']})


def _prepare(controller, kind, node, owner, core, *, accounts=(), validator=None, **values):
    rows = _tables(controller)
    _require(len(rows) < MAX_REVIEWS, 'REVIEW_LIMIT')
    identifier = secrets.token_hex(16)
    rows[identifier] = {'kind':kind, 'created':time.monotonic(), 'binding':_binding(controller,node,owner,accounts,validator),
        'semantic_contract':_semantic_contract(node,core),'review_height':int(core['state']['height']),
        'accounts':accounts, 'account_heads':_account_heads(accounts), 'validator':validator,
        'governance_head':pack(validator._body.get('protocol_governance')) if validator is not None else None, **values}
    return identifier


def _consume(controller, args, kind):
    identifier = args.get('review_id')
    _require(type(identifier) is str and IDENTIFIER.fullmatch(identifier) is not None, 'REVIEW_REQUIRED')
    rows=_tables(controller)
    row = rows.get(identifier)
    _require(row is not None and row['kind'] == kind, 'REVIEW_REQUIRED')
    rows.pop(identifier)
    _require(0 <= time.monotonic()-row['created'] <= REVIEW_SECONDS, 'REVIEW_EXPIRED')
    _same_binding(controller, row['binding'])
    _require(all(controller.accounts.get(a.name) is a for a in row['accounts']), 'ACCOUNT_CHANGED')
    validator = row['validator']
    if validator is not None:
        _require(controller.validators.get(validator.name) is validator
            and pack(validator._body.get('protocol_governance')) == row['governance_head'], 'SOURCE_CHANGED')
    node, owner, core = _context(controller, full=kind in ('registration','payment_nonce_cancel'))
    _require(int(core['state']['height']) >= row['review_height']
        and _semantic_contract(node,core) == row['semantic_contract'], 'CERTIFICATE_CHANGED')
    # Exactly one fresh core above supplies every confirmation account proof
    # and signing helper. Ordinary blocks may credit an account, but cannot
    # change its reviewed identity, certified nonce or local original chain.
    for account in row['accounts']:
        _account(controller,account.name,node,core)
    _require(_account_heads(row['accounts']) == row['account_heads'], 'ACCOUNT_CHANGED')
    return row, node, owner, core


def _wallet_choices(controller, node, core):
    rows = []
    for name, account in tuple(controller.accounts.items()):
        if account.anchor() != node.anchor:
            continue
        packet = node.selected_proof('account', account.public_address(), packet=core)
        result = financial.verify_account(packet,node.anchor,account.public_address(),binary=node.binary,stamp=node._stamp)
        if result['financial_account_exists'] is True:
            rows.append({'profile':name,'label':account.snapshot()['label'],'address':format_address(account.public_address()),
                'registered':True,'balance_atomic':result['financial_account']['balance_atomic']})
    return rows


def _slot(args):
    slot = args.get('producer_slot', 0)
    _require(type(slot) is int and slot in (0,1), 'PRODUCER_SLOT')
    return slot


def _registered(node, owner, slot, core):
    selector = {'namespace':'producers','key':owner.descriptor()['public_keys'][slot+1]}
    packet = node.selected_proof('registry', selector, packet=core)
    result = protocol.verify_selected(packet,node.anchor,registry=selector,binary=node.binary,stamp=node._stamp)
    return result['financial_registry_exists'] is True


def registration_choices(controller):
    node, owner, core = _context(controller, full=True)
    return {'state':'PRODUCER_REGISTRATION_CHOICES','wallets':_wallet_choices(controller,node,core),
        'slots':[{'producer_slot':slot,'label':'Producent '+str(slot+1),'registered':_registered(node,owner,slot,core)} for slot in (0,1)],
        'platforms':['windows','linux','termux','other'],'default_attempts':65536,'maximum_attempts':2**20,
        'certificate_height':core['state']['height']+1,'mining_started':False,'voting_rights_changed':False}


def registration_review(controller, args):
    _require({'profile','producer_slot','label','platform'} <= set(args), 'ARGUMENTS')
    node, owner, core = _context(controller, full=True)
    slot = _slot(args)
    _require(not _registered(node,owner,slot,core), 'PRODUCER_ALREADY_REGISTERED')
    attempts = args.get('attempts',65536)
    _require(type(attempts) is int and 1 <= attempts <= 2**20, 'WORK_ATTEMPTS')
    _require(type(args['label']) is str and 1 <= len(args['label'].encode('utf-8')) <= 96
        and not any(ord(c)<32 or ord(c)==127 for c in args['label']), 'LABEL')
    _require(args['platform'] in ('windows','linux','termux','other'), 'PLATFORM')
    account, packet = _account(controller,args['profile'],node,core)
    with account._lock:
        original = account.pending_authorization(packet)
        if original is not None:
            value = operations.decode_authorization(original,node.anchor)
            invite = value['intent'].get('producer',{}).get('body',{})
            _require(invite.get('producer_key') == owner.descriptor()['public_keys'][slot+1]
                and invite.get('reward_account') == account.public_address()
                and invite.get('platform') == args['platform']
                and invite.get('label_utf8') == base64.b64encode(args['label'].encode('utf-8')).decode(), 'PENDING_ORIGINAL_REQUIRED')
            status = account.operation_submission_status(original)
            _require(status['state'] == 'UNSENT', 'SUBMISSION_ALREADY_ATTEMPTED')
            fee = value['fee']['body']
            _require('max_fee_atomic' not in args or args['max_fee_atomic'] == fee['max_fee_atomic'], 'FEE_CHANGED')
            review = None
            batch = status['batch_number']
        else:
            controller.dispatch('protocol.registration_review', {k:v for k,v in args.items() if k != 'attempts'})
            review = controller.reviews.pop(account.name)
            value = {'intent':unpack(review._intent)}
            fee = unpack(review._fee)
            batch = account.next_batch_reference()['number']
        identifier = _prepare(controller,'registration',node,owner,core,accounts=(account,),review=review,
            original=original,intent=pack(value['intent']),fee=pack(fee),batch=str(batch),slot=slot,attempts=attempts)
    return {'state':'PRODUCER_REGISTRATION_REVIEW','review_id':identifier,'profile':account.name,
        'producer_slot':slot,'label':args['label'],'platform':args['platform'],'reward_address':format_address(account.public_address()),
        'max_fee_atomic':fee['max_fee_atomic'],'amount_transferred_atomic':'0','work_attempts':attempts,
        'work_is_one_off':True,'maximum_broadcast_attempts':1,'continues_unsent_original':original is not None,
        'mining_started':False,'node_role_changed':False,'voting_rights_changed':False,'operation_executed_asserted':False}


def _submit_once(controller, node, account, row):
    _same_binding(controller,row['binding'])
    original = account.original(row['batch'])
    value = operations.decode_authorization(original,node.anchor)
    _require(pack(value['intent']) == row['intent'] and pack(value['fee']['body']) == row['fee'], 'ORIGINAL_CHANGED')
    if row.get('original') is not None:
        _require(original == row['original'], 'ORIGINAL_CHANGED')
    # Existing durable UNSENT/ATTEMPTED claim is the sole transport gate. This
    # wrapper never resets it and never loops on waiting/work-pending results.
    result = controller.dispatch('protocol.operation_submit',{'profile':account.name,'attempts':row.get('attempts',1),
        'expected_authorization':operations.authorization_id(value['fee'])})
    return {'state':result['state'],'profile':account.name,'batch_number':row['batch'],
        'reason':result.get('reason') or result.get('rejection_code'),'operation_executed_asserted':False,'mining_started':False,
        'node_role_changed':False,'voting_rights_changed':False,'automatic_retry':False}


def payment_nonce_cancel_review(controller, args):
    _require(set(args)=={'profile','transaction_id','nonce'}, 'ARGUMENTS')
    transaction_id=protocol._hash(args['transaction_id'])
    nonce=wire.counter(args['nonce'],maximum=2**64-2)
    node,owner,core=_context(controller,full=True)
    account,packet=_account(controller,args['profile'],node,core)
    with account._lock:
        _require(nonce==account._nonce(account._account), 'ACCOUNT_CHANGED')
        pending=account._original_batch_for_nonce(nonce)
        _require(pending is not None, 'ORIGINAL_CHANGED')
        batch,raw=pending
        original=None
        review=None
        if unpack(raw).get('schema')==wire.PAYMENT_DOCUMENT:
            review=account.review_cancellation(packet)
            intent,fee=unpack(review._intent),unpack(review._fee)
            batch=account.next_batch_reference()['number']
        else:
            signed=operations.decode_authorization(raw,node.anchor)
            intent,fee=signed['intent'],signed['fee']['body']
            original=raw
        _require(set(intent)=={'cancel'} and intent['cancel']['replaces']==transaction_id
            and intent['cancel']['nonce']==str(nonce), 'ORIGINAL_CHANGED')
        if original is not None:
            _require(account.operation_submission_status(raw)['state']=='UNSENT', 'CANCELLATION_ALREADY_ATTEMPTED')
        identifier=_prepare(controller,'payment_nonce_cancel',node,owner,core,accounts=(account,),
            review=review,original=original,intent=pack(intent),fee=pack(fee),batch=str(batch),
            transaction_id=transaction_id,nonce=str(nonce))
    return {'state':'PAYMENT_NONCE_CANCELLATION_REVIEW','review_id':identifier,'profile':account.name,
        'sender':format_address(account.public_address()),'transaction_id':transaction_id,'nonce':str(nonce),
        'max_fee_atomic':fee['max_fee_atomic'],'existing_original':original is not None,
        'operation_executed_asserted':False}


def payment_nonce_cancel_confirm(controller, args):
    row,node,_,core=_consume(controller,args,'payment_nonce_cancel')
    account=row['accounts'][0]
    with account._lock:
        def check():
            _same_binding(controller,row['binding'])
            _require(node.process_ready(), 'SOURCE_CHANGED')

        packet=node.selected_proof('account',account.public_address(),packet=core)
        if row['original'] is None:
            fresh=account.review_cancellation(packet,max_fee=unpack(row['fee'])['max_fee_atomic'])
            _require(fresh._head==row['review']._head and fresh._intent==row['intent'] and fresh._fee==row['fee']
                and str(account.next_batch_reference()['number'])==row['batch'], 'ORIGINAL_CHANGED')
            account.sign_operation(fresh,check=check)
        else:
            raw=row['original']
            _require(account.pending_authorization(packet)==raw
                and account.operation_submission_status(raw)['state']=='UNSENT', 'ORIGINAL_CHANGED')
        try:
            check()
            result=_submit_once(controller,node,account,row)
        except (OSError,ValueError,RuntimeError,TimeoutError) as error:
            result={'state':'SIGNED_OUTCOME_PENDING','reason':controller._code(error)}
        submission='UNKNOWN'
        try:
            raw=account.original(row['batch'])
            submission=account.operation_submission_status(raw)['state']
        except (OSError,ValueError,sqlite3.Error):
            pass
    return {'state':'PAYMENT_NONCE_CANCELLATION_RESULT','profile':account.name,'transaction_id':row['transaction_id'],
        'nonce':row['nonce'],'batch_number':row['batch'],'submission_state':result['state'],
        'cancellation_submission':submission,'submission_reason':result.get('reason'),
        'automatic_retry':False,'operation_executed_asserted':False}


def _holder_target(controller, args):
    _require({'profile','genesis_hash','address'} <= set(args), 'ARGUMENTS')
    node, owner, core = _context(controller)
    account = controller.accounts.get(args['profile'])
    _require(node.anchor['genesis']['protocol']['environment']=='TESTNET'
        and node.anchor['genesis_hash']==args['genesis_hash'] and account is not None
        and account.anchor()==node.anchor and account.public_address()==parse_address(args['address']), 'ACCOUNT_CHANGED')
    return node, owner, core, account


def _holder_packet(node, core, account):
    address=account.public_address()
    return operations.holder_packet(node,address,{'namespace':'holder_fees','key':address},packet=core)


def holder_wallet_status(controller,args):
    node, _, core, account = _holder_target(controller,args)
    with account._lock:
        packet = _holder_packet(node,core,account)
        result = operations.holder_balance(packet,node.anchor,account.public_address(),binary=node.binary,stamp=node._stamp)
        result['profile']=account.name
        batch = args.get('batch_number',str(account.batch_count()))
        if batch=='0':return result
        raw = account.original(batch)
        document = unpack(raw)
        claim = (document.get('intent') or {}).get('holder_claim') if document.get('schema')==operations.DOCUMENT else None
        if claim is None:
            _require('batch_number' not in args, 'ORIGINAL_CHANGED')
            return result
        original = operations.decode_authorization(raw,node.anchor)
        outcome = controller.dispatch('protocol.operation_outcome',{'profile':account.name,'batch_number':batch})
        state = outcome['state']
        if state=='NO_OPERATION_RECEIPT':
            if account.pending_authorization(packet)==raw:
                state=account.operation_submission_status(raw)['state']
        result['operation']={'batch_number':str(batch),'amount_atomic':claim['amount_atomic'],
            'max_fee_atomic':original['fee']['body']['max_fee_atomic'],'submission_state':state,
            'nonce_outcome_resolved':outcome['nonce_outcome_resolved']}
        if outcome.get('holder_credit'):
            result['operation']['holder_credit']=outcome['holder_credit']
    return result


def holder_wallet_proof(controller,args):
    """Export public witnesses selected by the exact account or retained original."""
    node, _, core, account = _holder_target(controller,args)
    address=account.public_address()
    with account._lock:
        if 'batch_number' in args:
            raw=account.original(args['batch_number'])
            original=operations.decode_authorization(raw,node.anchor)
            _require(original['fee']['body']['sender']==address and 'holder_claim' in original['intent'],'ORIGINAL_CHANGED')
            selector=operations.receipt_selector(address,original['fee']['body']['nonce'])
            packet=operations.holder_packet(node,address,selector,packet=core)
            receipt=operations.outcome(raw,packet,node.anchor,binary=node.binary,stamp=node._stamp)
            _require('holder_credit' in receipt,'HOLDER_RECEIPT_REQUIRED')
        else:
            selector={'namespace':'holder_fees','key':address}
            packet=operations.holder_packet(node,address,selector,packet=core)
            operations.holder_balance(packet,node.anchor,address,binary=node.binary,stamp=node._stamp)
    return {'state':'PUBLIC_HOLDER_PROOF','profile':account.name,'address':format_address(address),
        'genesis_hash':node.anchor['genesis_hash'],'certificate_height':packet['state']['height']+1,
        'trust':{**node.anchor,'expected_financial_account':address,'expected_financial_registry':selector},'packet':packet}


def holder_wallet_review(controller,args):
    amount=args.get('amount_atomic')
    wire.counter(amount,positive=True,maximum=operations.MAX_COUNTER)
    node, owner, core, account = _holder_target(controller,args)
    intent={'holder_claim':{'schema':operations.HOLDER_CLAIM,'amount_atomic':amount}}
    with account._lock:
        packet=_holder_packet(node,core,account)
        original=account.pending_authorization(packet)
        if original is not None:
            value=operations.decode_authorization(original,node.anchor)
            _require(value['intent']==intent, 'PENDING_ORIGINAL_REQUIRED')
            status=account.operation_submission_status(original)
            _require(status['state']=='UNSENT','SUBMISSION_ALREADY_ATTEMPTED')
            fee=value['fee']['body'];batch=status['batch_number']
            _require('max_fee_atomic' not in args or args['max_fee_atomic']==fee['max_fee_atomic'],'FEE_CHANGED')
            operations.verify_holder_claim(intent['holder_claim'],packet,node.anchor,account.public_address(),
                binary=node.binary,stamp=node._stamp)
            review=None
        else:
            review=account.review_operation(intent,packet,max_fee=args.get('max_fee_atomic'))
            fee=unpack(review._fee);batch=account.next_batch_reference()['number']
        rows=_tables(controller)
        for key,previous in tuple(rows.items()):
            if previous['kind']=='holder' and previous['accounts']==(account,):rows.pop(key)
        identifier=_prepare(controller,'holder',node,owner,core,accounts=(account,),review=review,original=original,
            intent=pack(intent),fee=pack(fee),batch=str(batch))
    return {'state':'HOLDER_CLAIM_REVIEW','review_id':identifier,'profile':account.name,
        'address':format_address(account.public_address()),'genesis_hash':node.anchor['genesis_hash'],
        'amount_atomic':amount,'max_fee_atomic':fee['max_fee_atomic'],'existing_original':original is not None,
        'automatic_retry':False,'operation_executed_asserted':False}


def holder_wallet_confirm(controller,args):
    row,node,_,core=_consume(controller,args,'holder')
    account=row['accounts'][0];intent=unpack(row['intent'])
    with account._lock:
        packet=_holder_packet(node,core,account)
        if row['original'] is None:
            review=account.review_operation(intent,packet,max_fee=unpack(row['fee'])['max_fee_atomic'])
            _require(review._intent==row['intent'] and review._fee==row['fee'] and review._head==row['review']._head,
                'ACCOUNT_CHANGED')
            _require(account.next_batch_reference()['number']==row['batch'],'ORIGINAL_CHANGED')
            account.sign_operation(review,check=lambda:_same_binding(controller,row['binding']))
        else:
            _require(account.pending_authorization(packet)==row['original'],'ORIGINAL_CHANGED')
        try:result=_submit_once(controller,node,account,row)
        except (OSError,ValueError,RuntimeError,TimeoutError) as error:
            result={'state':'SIGNED_OUTCOME_PENDING','batch_number':row['batch'],'profile':account.name,
                'reason':controller._code(error),'operation_executed_asserted':False,'automatic_retry':False}
        return {**result,'genesis_hash':node.anchor['genesis_hash'],'address':format_address(account.public_address())}


def registration_confirm(controller,args):
    row, node, owner, core = _consume(controller,args,'registration')
    account, packet = _account(controller,row['accounts'][0].name,node,core)
    _require(not _registered(node,owner,row['slot'],core), 'PRODUCER_ALREADY_REGISTERED')
    intent = unpack(row['intent'])
    invite = protocol.validate_invite(intent['producer'],node.anchor['genesis'])['body']
    descriptor = owner.descriptor()['public_keys']
    _require(invite['owner_peer_key'] == descriptor[0] and invite['producer_key'] == descriptor[row['slot']+1]
        and invite['node_key'] == node.node_key and invite['reward_account'] == account.public_address(), 'SOURCE_CHANGED')
    with account._lock:
        if row['original'] is None:
            fresh = account.review_operation(intent,packet,max_fee=unpack(row['fee'])['max_fee_atomic'])
            _require(fresh.summary() == row['review'].summary() and fresh._intent == row['intent']
                and fresh._fee == row['fee'], 'ACCOUNT_CHANGED')
            controller.reviews[account.name] = fresh
            try:
                controller.dispatch('protocol.operation_sign',{'profile':account.name})
            finally:
                controller.reviews.pop(account.name,None)
        else:
            _require(account.pending_authorization(packet) == row['original'], 'ORIGINAL_CHANGED')
            _require(pack(operations.fee_body(intent,node.anchor,account.public_address(),unpack(row['fee'])['nonce'],
                unpack(row['fee'])['max_fee_atomic'])) == row['fee'], 'FEE_CHANGED')
        return _submit_once(controller,node,account,row)


def _outcome(controller,node,account,batch):
    result = controller.dispatch('protocol.operation_outcome',{'profile':account.name,'batch_number':batch})
    matched = result.get('matches_original') is True
    return {'state':result['state'],'matches_original':matched,'certificate_height':result.get('certificate_height'),
        'receipt_verified':matched and result.get('nonce_outcome_resolved') is True,
        'operation_executed_asserted':matched and result['state'] in ('PRODUCER_REGISTERED','COMMITTEE_DECIDED','PROTOCOL_UPGRADE_DECIDED','PROTOCOL_RULE_UPGRADE_DECIDED'),
        'decision_certified':matched and result['state'] in ('COMMITTEE_DECIDED','PROTOCOL_UPGRADE_DECIDED','PROTOCOL_RULE_UPGRADE_DECIDED'),
        'activation_asserted':False,
        'fee_atomic':result.get('receipt',{}).get('fee_atomic') if matched else None,
        'automatic_retry':False}


def registration_status(controller,args):
    node, owner, core = _context(controller,full=True)
    slot = _slot(args)
    result = {'state':'REGISTERED' if _registered(node,owner,slot,core) else 'NOT_REGISTERED',
        'producer_slot':slot,'certificate_height':core['state']['height']+1,'mining_started':False,'automatic_retry':False}
    if 'profile' in args:
        account, packet = _account(controller,args['profile'],node,core)
        raw = account.original(args['batch_number']) if 'batch_number' in args else account.pending_authorization(packet)
        if raw is not None:
            value = operations.decode_authorization(raw,node.anchor)
            _require(value['intent'].get('producer',{}).get('body',{}).get('producer_key')
                == owner.descriptor()['public_keys'][slot+1], 'ORIGINAL_CHANGED')
            batch = args.get('batch_number') or account.operation_submission_status(raw)['batch_number']
            result['operation'] = _outcome(controller,node,account,batch)
    return result


def _store_read(directory):
    path = directory/'public-proposals.json'
    if not path.exists():
        return {'schema':STORE_SCHEMA,'proposals':[]}
    value = setup.read_public(str(path),MAX_STORE_BYTES)
    _require(type(value) is dict and set(value) == {'schema','proposals'} and value['schema'] == STORE_SCHEMA
        and type(value['proposals']) is list and len(value['proposals']) <= MAX_PROPOSALS, 'PROPOSAL_STORE')
    identifiers = set()
    for row in value['proposals']:
        _require(type(row) is dict and set(row) == {'id','genesis_hash','original','intent'}
            and type(row['id']) is str and IDENTIFIER.fullmatch(row['id']) is not None
            and row['id'] not in identifiers, 'PROPOSAL_STORE')
        protocol._hash(row['genesis_hash'])
        _require(len(pack(row['original'])) <= operations.MAX_OPERATION and len(pack(row['intent'])) <= operations.MAX_OPERATION,
            'PROPOSAL_STORE')
        identifiers.add(row['id'])
    return value


def _store_write(directory,value):
    raw = pack(value)
    _require(len(raw) <= MAX_STORE_BYTES, 'PROPOSAL_STORE_LIMIT')
    target = directory/'public-proposals.json'
    setup._path(str(target))
    temporary = directory/('proposal-'+secrets.token_hex(12)+'.tmp')
    try:
        with os.fdopen(secure_open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        atomic_replace(temporary,target)
        sync_directory(directory)
    finally:
        if temporary.exists():
            temporary.unlink()


def _verify(intent,node,core,*,quorum=False):
    _require(type(intent) is dict and len(intent) == 1 and set(intent) <= {'upgrade','committee'}, 'PROPOSAL_REQUIRED')
    if 'upgrade' in intent:
        return upgrade.verify_upgrade_intent(intent,core,node.anchor,require_quorum=quorum,binary=node.binary,stamp=node._stamp)
    return operations.verify_committee_intent(intent,core,node.anchor,require_quorum=quorum,binary=node.binary,stamp=node._stamp)


def _merge(intents,node,core):
    _require(type(intents) is list and 1 <= len(intents) <= governance.MAX_INPUTS, 'PROPOSAL_INPUT_LIMIT')
    if 'upgrade' in intents[0]:
        return governance.merge_upgrade_intents(intents,core,node.anchor,binary=node.binary,stamp=node._stamp)
    root = None
    body = None
    signatures = {'ballots':{},'consents':{}}
    for intent in intents:
        current = _verify(intent,node,core)
        _require('committee' in intent and root in (None,current), 'PROPOSAL_CHANGED')
        root = current
        body = deepcopy(intent['committee']['body'])
        for kind,rows in signatures.items():
            for signature in intent['committee'][kind]:
                key = signature['validator_key']
                _require(key not in rows or rows[key] == signature, 'SIGNATURE_CONFLICT')
                rows[key] = deepcopy(signature)
    merged = {'committee':{'body':body,**{kind:[rows[k] for k in sorted(rows)] for kind,rows in signatures.items()}}}
    _verify(merged,node,core)
    return merged


def _proposal(controller,identifier,node,core):
    _require(type(identifier) is str and IDENTIFIER.fullmatch(identifier) is not None, 'PROPOSAL_REQUIRED')
    with connections.locked() as directory:
        entry = next((deepcopy(r) for r in _store_read(directory)['proposals'] if r['id'] == identifier),None)
    _require(entry is not None and entry['genesis_hash'] == node.anchor['genesis_hash'], 'PROPOSAL_REQUIRED')
    _verify(entry['original'],node,core)
    merged = _merge([entry['original'],entry['intent']],node,core)
    _require(pack(merged) == pack(entry['intent']), 'PROPOSAL_STORE')
    return entry


def _save_proposal(node,core,intent,identifier=None,*,expected=None):
    root = _verify(intent,node,core)
    with connections.locked() as directory:
        store = _store_read(directory)
        matching = None
        for entry in store['proposals']:
            if entry['genesis_hash'] != node.anchor['genesis_hash']:
                continue
            if operations.intent_root(entry['intent'],node.anchor) == root:
                matching = entry
                break
        if identifier is not None:
            _require(matching is not None and matching['id'] == identifier, 'PROPOSAL_CHANGED')
        if expected is not None:
            _require(matching is not None and pack(matching['intent']) == expected, 'PROPOSAL_CHANGED')
        if matching is None:
            _require(len(store['proposals']) < MAX_PROPOSALS, 'PROPOSAL_LIMIT')
            matching = {'id':secrets.token_hex(16),'genesis_hash':node.anchor['genesis_hash'],
                'original':deepcopy(intent),'intent':deepcopy(intent)}
            store['proposals'].append(matching)
        else:
            matching['intent'] = _merge([matching['original'],matching['intent'],intent],node,core)
        _store_write(directory,store)
        return matching['id']


def _proposal_view(intent,node,core,identifier=None):
    root = _verify(intent,node,core)
    kind = next(iter(intent))
    change = intent[kind]
    current = core['state']['protocol']['committee']['members']
    powers = {r['validator_key']:int(r['power']) for r in current}
    approved = sum(powers.get(r['validator_key'],0) for r in change['ballots'])
    total = sum(powers.values())
    try:
        _verify(intent,node,core,quorum=True)
        ready = True
    except ValueError as error:
        if str(error) not in ('GG_PROTOCOL_UPGRADE_QUORUM','GG_PROTOCOL_UPGRADE_READINESS',
                'GG_COMMITTEE_GOVERNANCE_QUORUM','GG_PROTOCOL_COMMITTEE_CONSENT'):
            raise
        ready = False
    view = {'proposal_id':identifier,'kind':kind,'expires_height':change['body']['expires_height'],
        'ballots':len(change['ballots']),'consents':len(change['consents']),'approved_power':str(approved),
        'committee_power':str(total),'submission_ready':ready,'operation_executed_asserted':False,
        'unilateral_consensus_override':False}
    if kind == 'upgrade':
        source = upgrade.verified_source_commitment(binary=node.binary,stamp=node._stamp)
        detail = governance._summary(intent,core,node.anchor,root,source)
        view.update(from_version=change['body']['from_version'],next_version=change['body']['next_version'],
            activation_height=detail['activation_height'],wallet_registration=deepcopy(detail['wallet_registration']),
            rule_schema=detail.get('rule_schema',upgrade.POLICY_SCHEMA),
            installed_source_matches=detail['installed_source_matches'],
            **{key:detail[key] for key in ('quorum_required_power','approved_ready_power',
                'missing_approved_power','missing_ready_power')})
        if 'supply_expansion' in detail:view['supply_expansion']=deepcopy(detail['supply_expansion'])
    else:
        following = change['body']['next']['members']
        previous = {r['validator_key']:r for r in current}
        next_rows = {r['validator_key']:r for r in following}
        labels = {r['validator_key']:'Nuvarande medlem '+str(i) for i,r in enumerate(current,1)}
        changes = []
        for index,key in enumerate(sorted(set(previous)|set(next_rows)),1):
            before = previous.get(key,{}).get('power','0')
            after = next_rows.get(key,{}).get('power','0')
            if before != after:
                changes.append({'label':labels.get(key,'Ny föreslagen medlem '+str(index)),
                    'previous_power':before,'proposed_power':after})
        view.update(next_committee=deepcopy(change['body']['next']),committee_changes=changes)
    return view


def _holder_fees_draft_available(node,core,policy):
    genesis=node.anchor['genesis']['protocol']
    public=core['state']['protocol']
    cursor=policy.get('rule_upgrades') or {}
    return (genesis['environment']=='TESTNET' and genesis['economics']['treasury_bps']==0
        and policy['active'] and public.get('pending_committee') is None
        and 'pending' not in cursor and 'holder_fees_receipt' not in cursor)


def _work_overlap_draft_available(node,core,policy):
    cursor=policy.get('rule_upgrades') or {}
    return (node.anchor['genesis']['protocol']['environment']=='TESTNET' and policy['active']
        and int(policy['version'])>=9 and core['state']['protocol'].get('pending_committee') is None
        and 'pending' not in cursor and 'producer_work_receipt' not in cursor)


def governance_status(controller,args):
    node, owner, core = _context(controller)
    policy = operations.wallet_registration_policy(core,node.anchor,binary=node.binary,stamp=node._stamp)
    public = core['state']['protocol']
    cursor=policy.get('rule_upgrades');pending=cursor.get('pending') if cursor is not None else None
    next_rule=pending['decision']['body'] if pending is not None else None
    result = {'state':'CERTIFIED_GOVERNANCE','certificate_height':core['state']['height']+1,'state_height':str(core['state']['height']),
        'version':policy['version'],'wallet_registration_active':policy['active'],'wallet_registration_policy':deepcopy(policy['policy']),
        'holder_fees_active':'holder_fees' in public,
        'producer_work_overlap_active':cursor is not None and 'producer_work_receipt' in cursor,
        'max_supply_atomic':(cursor or {}).get('max_supply_atomic',node.anchor['genesis']['protocol']['economics']['max_supply_atomic']),
        'rule_upgrade_pending':pending is not None,
        'rule_upgrade_activation_height':next_rule['activation_height'] if next_rule is not None else None,
        'rule_upgrade_version':next_rule['next_version'] if next_rule is not None else None,
        'committee_members':len(public['committee']['members']),'committee_epoch':public['committee']['epoch'],
        'pending_committee':public.get('pending_committee') is not None,'upgrade_decided':public.get('upgrade') is not None,
        'local_admin_is_consensus_authority':False,'automatic_retry':False}
    if 'proposal_id' in args:
        entry = _proposal(controller,args['proposal_id'],node,core)
        result['proposal'] = _proposal_view(entry['intent'],node,core,entry['id'])
    if 'profile' in args:
        account, packet = _account(controller,args['profile'],node,core)
        raw = account.original(args['batch_number']) if 'batch_number' in args else account.pending_authorization(packet)
        if raw is None and account.batch_count():
            candidate = account.original()
            if unpack(candidate).get('schema') == operations.DOCUMENT:
                raw = candidate
        if raw is not None:
            document = unpack(raw)
            if document.get('schema') == operations.DOCUMENT:
                value = operations.decode_authorization(raw,node.anchor)
                if set(value['intent']) <= {'upgrade','committee'}:
                    batch = args.get('batch_number')
                    if batch is None:
                        # Protected submission rows locate a signed original;
                        # they never prove its consensus outcome or authorize a send.
                        identifier = operations.authorization_id(value['fee'])
                        entry = account._body.get('operation_submissions',{}).get(identifier)
                        batch = entry['batch'] if entry is not None else str(account.batch_count())
                        _require(account.original(batch) == raw, 'ORIGINAL_CHANGED')
                    result['operation'] = _outcome(controller,node,account,batch)
        if 'operation' not in result:
            result['operation'] = {'state':'NO_GOVERNANCE_ORIGINAL_IN_SELECTED_BATCH','receipt_verified':False,
                'automatic_retry':False,'operation_executed_asserted':False}
    return result


def governance_choices(controller):
    node, owner, core = _context(controller)
    validators = []
    current = core['state']['protocol']['committee']
    candidates = {row['validator_key']:{'label':'Nuvarande medlem '+str(index),'member':deepcopy(row),'existing':True}
        for index,row in enumerate(current['members'],1)}
    for name, profile in tuple(controller.validators.items()):
        invite = profile.public_invite()['body']
        if invite['owner_peer_key'] == owner.descriptor()['public_keys'][0] and profile.anchor() in (None,node.anchor):
            label = public_label(invite)
            validators.append({'profile':name,'label':label})
            key = invite['validator_key']
            if key in candidates:
                candidates[key]['label'] = label
            else:
                member = {field:invite[field] for field in ('validator_key','node_key','owner_peer_key','account_key')}
                member['power'] = '1'
                candidates[key] = {'label':label,'member':member,'existing':False}
    proposals = []
    with connections.locked() as directory:
        entries = deepcopy(_store_read(directory)['proposals'])
    for entry in entries:
        if entry['genesis_hash'] != node.anchor['genesis_hash']:
            continue
        try:
            _verify(entry['original'],node,core)
            _require(pack(_merge([entry['original'],entry['intent']],node,core)) == pack(entry['intent']), 'PROPOSAL_STORE')
            proposals.append(_proposal_view(entry['intent'],node,core,entry['id']))
        except ValueError as error:
            proposals.append({'proposal_id':entry['id'],'kind':'unavailable','submission_ready':False,
                'state':'CURRENT_CERTIFIED_CONTEXT_UNAVAILABLE','error':controller._code(error)})
    base = node.anchor['genesis']['protocol']
    policy=operations._wallet_policy_from_verified(core,node.anchor)
    template=deepcopy(policy['policy']) if policy['active'] else {
        'schema':upgrade.POLICY_SCHEMA,'work_target':base['registration_work_target'],
        'max_work_heights':str(base['max_work_heights']),'max_registrations_per_block':'1'}
    return {'state':'GOVERNANCE_CHOICES','wallets':_wallet_choices(controller,node,core),'validators':validators,
        'proposals':proposals,'height':core['state']['height'],
        'current_committee':deepcopy(current),'committee_candidates':list(candidates.values()),
        'wallet_policy_template':template,
        'holder_fees_draft_available':_holder_fees_draft_available(node,core,policy),
        'work_overlap_draft_available':_work_overlap_draft_available(node,core,policy),
        'maximum_local_proposals':MAX_PROPOSALS,'maximum_signature_inputs':governance.MAX_INPUTS,
        'admin_does_not_override_consensus':True}


def governance_review(controller,args):
    action = args.get('action')
    _require(type(action) is str and action in _ACTIONS, 'ACTION')
    _require(set(args) == {'action'}|_ACTIONS[action] or action == 'submit'
        and set(args) == {'action','proposal_id','funding_profile'}, 'ARGUMENTS')
    node, owner, core = _context(controller)
    accounts = ()
    validator = None
    entry = None
    review = None
    original = None
    fee = None
    batch = None
    path = None
    if action in ('draft_upgrade','draft_holder_fees','draft_work_overlap','draft_supply_expansion'):
        source = upgrade.verified_source_commitment(binary=node.binary,stamp=node._stamp)
        rule_schema=upgrade.POLICY_SCHEMA
        if action=='draft_upgrade':
            wallet_policy=args['wallet_registration']
        else:
            policy=operations._wallet_policy_from_verified(core,node.anchor)
            wallet_policy=policy['policy']
            if action=='draft_holder_fees':
                _require(_holder_fees_draft_available(node,core,policy),'HOLDER_FEES_DRAFT_UNAVAILABLE')
                rule_schema=upgrade.HOLDER_FEE_SCHEMA
            elif action=='draft_work_overlap':
                _require(_work_overlap_draft_available(node,core,policy),'WORK_OVERLAP_DRAFT_UNAVAILABLE')
                rule_schema=upgrade.PRODUCER_WORK_OVERLAP_SCHEMA
            else:
                rule_schema=upgrade.SUPPLY_EXPANSION_SCHEMA
        intent = upgrade.make_upgrade_intent(core,node.anchor,source_commitment=source,
            activation_height=args['activation_height'],expires_height=args['expires_height'],
            wallet_registration=wallet_policy,rule_schema=rule_schema,supply_expansion=args.get('supply_expansion'),
            binary=node.binary,stamp=node._stamp)
    elif action == 'draft_committee':
        intent = {'committee':{'body':{'schema':'gg.financial.committee-proposal.v1',
            'genesis_hash':node.anchor['genesis_hash'],'from_root':economy.committee_root(core['state']['protocol']['committee'],node.anchor['genesis_hash']),
            'next':deepcopy(args['next_committee']),'expires_height':args['expires_height'],
            'unused_key_policy':protocol.UNUSED_KEY_POLICY},'ballots':[],'consents':[]}}
        _verify(intent,node,core)
    elif action == 'import':
        path = str(setup._path(args['path']))
        intent = setup.read_public(path,operations.MAX_OPERATION)
        _verify(intent,node,core)
    else:
        entry = _proposal(controller,args['proposal_id'],node,core)
        intent = entry['intent']
        if action == 'export':
            path = str(setup._path(args['path']))
            _require(not Path(path).exists() and Path(path).parent.is_dir(), 'EXPORT_PATH')
        elif action in ('ballot','readiness','consent'):
            validator = controller.validators.get(args['profile'])
            _require(validator is not None, 'VALIDATOR_PROFILE_REQUIRED')
            _require(action != 'readiness' or 'upgrade' in intent, 'ACTION')
            _require(action != 'consent' or 'committee' in intent, 'ACTION')
            _require(governance.unlocked(controller,'protocol.upgrade_ballot',{'profile':validator.name}), 'OWNED_VALIDATOR_REQUIRED')
            reference = validator.account_reference()
            if reference is not None:
                account, packet = _account(controller,reference['profile'],node,core)
                _require(account.public_address() == reference['public_key'], 'OWNED_VALIDATOR_REQUIRED')
                accounts = (account,)
        elif action == 'submit':
            _verify(intent,node,core,quorum=True)
            account, packet = _account(controller,args['funding_profile'],node,core)
            accounts = (account,)
            with account._lock:
                original = account.pending_authorization(packet)
                if original is not None:
                    value = operations.decode_authorization(original,node.anchor)
                    _require(pack(value['intent']) == pack(intent), 'PENDING_ORIGINAL_REQUIRED')
                    submission = account.operation_submission_status(original)
                    _require(submission['state'] == 'UNSENT', 'SUBMISSION_ALREADY_ATTEMPTED')
                    fee = value['fee']['body']
                    _require('max_fee_atomic' not in args or args['max_fee_atomic'] == fee['max_fee_atomic'], 'FEE_CHANGED')
                    batch = submission['batch_number']
                else:
                    review = account.review_operation(intent,packet,max_fee=args.get('max_fee_atomic'),committee_packet=core)
                    fee = unpack(review._fee)
                    batch = account.next_batch_reference()['number']
    view = _proposal_view(intent,node,core,entry['id'] if entry else None)
    identifier = _prepare(controller,'governance',node,owner,core,accounts=accounts,validator=validator,
        action=action,intent=pack(intent),proposal_id=entry['id'] if entry else None,path=path,review=review,
        original=original,fee=pack(fee) if fee else None,batch=str(batch) if batch is not None else None,attempts=1)
    return {'state':'GOVERNANCE_REVIEW','review_id':identifier,'action':action,'proposal':view,
        'max_fee_atomic':fee['max_fee_atomic'] if fee else '0','amount_transferred_atomic':'0',
        'signatures_will_be_created':action in ('ballot','readiness','consent') or action == 'submit' and original is None,
        'continues_unsent_original':original is not None,
        'network_submission':action == 'submit','maximum_broadcast_attempts':1 if action == 'submit' else 0,
        'public_document_write':action.startswith('draft_') or action in ('import','export','ballot','readiness','consent'),
        'path':path,'profile':args.get('profile') or args.get('funding_profile'),
        'funding_address':format_address(accounts[0].public_address()) if action == 'submit' else None,
        'signer_label':public_label(validator.public_invite()['body']) if validator is not None else None,
        'node_role_changed':False,'mining_started':False,'unilateral_consensus_override':False,
        'readiness_scope':'LOCAL_VERIFIED_BUILD_BINDING_AND_OPERATOR_ATTESTATION_NOT_REMOTE_CODE_MEASUREMENT'}


def _sign_governance(controller,row,node,core):
    intent = unpack(row['intent'])
    validator = row['validator']
    account = row['accounts'][0] if row['accounts'] else None
    # Use the exact-core helpers behind the existing commands. Their protected
    # account/owner/validator checks and durable vote journals remain mandatory;
    # the file-oriented command adapters would fetch a different certificate.
    _same_binding(controller,row['binding'])
    if 'upgrade' in intent:
        _require(validator.anchor() == node.anchor, 'OWNED_VALIDATOR_REQUIRED')
        signer = upgrade.sign_upgrade_readiness if row['action'] == 'readiness' else upgrade.sign_upgrade_ballot
        signed = signer(validator,controller._owned(),account,intent,core,node.anchor,binary=node.binary,stamp=node._stamp)
        kind = 'consents' if row['action'] == 'readiness' else 'ballots'
    else:
        signed = operations.sign_committee(validator,controller._owned(),intent,core,node.anchor,
            consent=row['action'] == 'consent',account_profile=account,binary=node.binary,stamp=node._stamp)
        kind = 'consents' if row['action'] == 'consent' else 'ballots'
    signed_intent = deepcopy(intent)
    change = signed_intent[next(iter(signed_intent))]
    prior = {r['validator_key']:r for r in change[kind]}
    key = signed['validator_key']
    _require(key not in prior or prior[key] == signed, 'SIGNATURE_CONFLICT')
    prior[key] = signed
    change[kind] = [prior[k] for k in sorted(prior)]
    _same_binding(controller,row['binding'])
    return _merge([intent,signed_intent],node,core)


def governance_confirm(controller,args):
    row, node, owner, core = _consume(controller,args,'governance')
    intent = unpack(row['intent'])
    _verify(intent,node,core)
    if row['proposal_id'] is not None:
        entry = _proposal(controller,row['proposal_id'],node,core)
        _require(pack(entry['intent']) == row['intent'], 'PROPOSAL_CHANGED')
    action = row['action']
    if action == 'export':
        exported = setup.write_public(row['path'],intent)
        return {**exported,'state':'PUBLIC_PROPOSAL_EXPORTED','proposal_id':row['proposal_id'],
            'network_submission':False,'operation_executed_asserted':False}
    if action == 'import':
        _require(pack(setup.read_public(row['path'],operations.MAX_OPERATION)) == row['intent'], 'PROPOSAL_CHANGED')
    if action in ('ballot','readiness','consent'):
        intent = _sign_governance(controller,row,node,core)
    elif action == 'submit':
        _verify(intent,node,core,quorum=True)
        account, packet = _account(controller,row['accounts'][0].name,node,core)
        with account._lock:
            if row['original'] is None:
                fresh = account.review_operation(intent,packet,max_fee=unpack(row['fee'])['max_fee_atomic'],committee_packet=core)
                _require(fresh.summary() == row['review'].summary() and fresh._intent == row['intent']
                    and fresh._fee == row['fee'], 'ACCOUNT_CHANGED')
                controller.reviews[account.name] = fresh
                try:
                    controller.dispatch('protocol.operation_sign',{'profile':account.name})
                finally:
                    controller.reviews.pop(account.name,None)
            else:
                _require(account.pending_authorization(packet) == row['original'], 'ORIGINAL_CHANGED')
                _require(pack(operations.fee_body(intent,node.anchor,account.public_address(),unpack(row['fee'])['nonce'],
                    unpack(row['fee'])['max_fee_atomic'])) == row['fee'], 'FEE_CHANGED')
            return _submit_once(controller,node,account,row)
    identifier = _save_proposal(node,core,intent,row['proposal_id'],expected=row['intent'] if row['proposal_id'] else None)
    return {'state':'PUBLIC_PROPOSAL_SAVED','proposal_id':identifier,'proposal':_proposal_view(intent,node,core,identifier),
        'private_keys_exported':False,'network_submission':False,'operation_executed_asserted':False,
        'node_role_changed':False,'automatic_retry':False}


def dispatch(controller,command,args):
    if command not in COMMANDS or type(args) is not dict or set(args)-COMMANDS[command]:
        raise ValueError('GG_PROTOCOL_COMMAND')
    if command.endswith('_cancel'):
        identifier = args.get('review_id')
        _require(type(identifier) is str and IDENTIFIER.fullmatch(identifier) is not None, 'REVIEW_REQUIRED')
        rows=_tables(controller)
        kind={'protocol.holder_wallet_cancel':'holder','protocol.producer_registration_cancel':'registration',
            'protocol.governance_cancel':'governance','protocol.payment_nonce_cancel_cancel':'payment_nonce_cancel'}[command]
        if rows.get(identifier,{}).get('kind')==kind:
            rows.pop(identifier,None)
        return {'state':'CANCELLED','broadcast_attempts':0,'operation_executed_asserted':False}
    if command == 'protocol.producer_registration_choices': return registration_choices(controller)
    if command == 'protocol.producer_registration_review': return registration_review(controller,args)
    if command == 'protocol.producer_registration_confirm': return registration_confirm(controller,args)
    if command == 'protocol.producer_registration_status': return registration_status(controller,args)
    if command == 'protocol.governance_choices': return governance_choices(controller)
    if command == 'protocol.governance_status': return governance_status(controller,args)
    if command == 'protocol.governance_review': return governance_review(controller,args)
    if command == 'protocol.governance_confirm': return governance_confirm(controller,args)
    if command == 'protocol.holder_wallet_status': return holder_wallet_status(controller,args)
    if command == 'protocol.holder_wallet_review': return holder_wallet_review(controller,args)
    if command == 'protocol.holder_wallet_confirm': return holder_wallet_confirm(controller,args)
    if command == 'protocol.holder_wallet_proof': return holder_wallet_proof(controller,args)
    if command == 'protocol.payment_nonce_cancel_review': return payment_nonce_cancel_review(controller,args)
    if command == 'protocol.payment_nonce_cancel_confirm': return payment_nonce_cancel_confirm(controller,args)
    raise ValueError('GG_PROTOCOL_COMMAND')
