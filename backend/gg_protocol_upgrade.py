"""Explicit protocol-upgrade proposals and current-member readiness signatures.

No defaults activate an upgrade. Builders return public documents; signers use
only explicitly supplied existing protected roles and journal before exposure.
"""
from contextlib import nullcontext
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import stat

from backend import gg_financial_protocol as protocol,gg_financial_economy as economy
from backend import gg_financial_dag as financial,gg_financial_wire as wire
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_node_store import pack
from backend.platform_files import secure_open

BODY_SCHEMA='gg.financial.protocol-upgrade.v1'
RULE_BODY_SCHEMA='gg.financial.protocol-upgrade.v2'
POLICY_SCHEMA='gg.financial.wallet-policy.v1'
HOLDER_FEE_SCHEMA='gg.financial.wallet-fee-sharing.v1'
PRODUCER_WORK_OVERLAP_SCHEMA='gg.financial.producer-work-overlap.v1'
SUPPLY_EXPANSION_SCHEMA='gg.financial.testnet-supply-expansion.v1'
SUPPLY_EXPANSION_MAX_ALLOCATIONS=16
_RULE_RECEIPTS=(('holder_fees_receipt',HOLDER_FEE_SCHEMA),('producer_work_receipt',PRODUCER_WORK_OVERLAP_SCHEMA),
                ('supply_expansion_receipt',SUPPLY_EXPANSION_SCHEMA))
STATE_SCHEMA='gg.financial.protocol-upgrade-state.v1'
RULE_STATE_SCHEMA='gg.financial.protocol-rule-upgrades.v1'
DECISION_SCHEMA='gg.financial.rule-upgrade-decision.v1'
ROOT_DOMAIN=b'GG-FINANCIAL-PROTOCOL-UPGRADE-v1\0'
BALLOT_DOMAIN=b'GG-FINANCIAL-UPGRADE-BALLOT-v1\0'
READY_DOMAIN=b'GG-FINANCIAL-UPGRADE-READY-v1\0'
RULE_ROOT_DOMAIN=b'GG-FINANCIAL-PROTOCOL-UPGRADE-v2\0'
RULE_BALLOT_DOMAIN=b'GG-FINANCIAL-UPGRADE-BALLOT-v2\0'
RULE_READY_DOMAIN=b'GG-FINANCIAL-UPGRADE-READY-v2\0'
MAX_HEIGHT=2**63-1
ZERO='0'*64


def signature_domains(body):
    if body.get('schema')==BODY_SCHEMA:return BALLOT_DOMAIN,READY_DOMAIN
    if body.get('schema')==RULE_BODY_SCHEMA:return RULE_BALLOT_DOMAIN,RULE_READY_DOMAIN
    raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')


def _read_build_receipt(path):
    descriptor=secure_open(path,os.O_RDONLY)
    with os.fdopen(descriptor,'rb') as incoming:
        info=os.fstat(incoming.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>16384:
            raise ValueError('GG_CONSENSUS_BUILD_RECEIPT_REQUIRED')
        raw=incoming.read(16385)
        if len(raw)>16384:raise ValueError('GG_CONSENSUS_BUILD_RECEIPT_REQUIRED')
        return raw


def verified_source_commitment(*,binary=None,stamp=None):
    """Derive a local source commitment only from a fully validated build receipt.

    This measures installed local source/binary binding, never a remote peer's
    software. A readiness signature remains that operator's attestation.
    """
    from backend import gg_consensus as native
    selected=Path(binary) if binary is not None else native._installed_binary(native.TOOLS)
    tools=selected.parent
    before=native._validate_binary_at(tools,selected)
    if stamp is not None and before!=stamp:raise ValueError('GG_CONSENSUS_BINARY_CHANGED')
    path=tools/'build-manifest.json'
    raw=_read_build_receipt(path);record=json.loads(raw)
    if type(record) is not dict:raise ValueError('GG_CONSENSUS_BUILD_RECEIPT_REQUIRED')
    value=record.get('source_sha256')
    if type(value) is not str or wire.HASH.fullmatch(value) is None:
        raise ValueError('GG_CONSENSUS_BUILD_RECEIPT_REQUIRED')
    after=native._validate_binary_at(tools,selected)
    if before!=after or _read_build_receipt(path)!=raw:raise ValueError('GG_CONSENSUS_SOURCE_CHANGED_DURING_SIGNING')
    return value


def validate_wallet_policy(value,trust):
    if (type(value) is not dict or set(value)!={'schema','work_target','max_work_heights','max_registrations_per_block'}
            or value['schema']!=POLICY_SCHEMA):raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    protocol._hash(value['work_target'])
    if int(value['work_target'],16)==0:raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    heights=wire.counter(value['max_work_heights'],positive=True,maximum=65536)
    maximum=int(trust['genesis']['protocol']['max_work_heights'])
    if not maximum//2+2<=heights<=maximum:raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    wire.counter(value['max_registrations_per_block'],positive=True,maximum=32)
    return deepcopy(value)


def _validate_supply_expansion(proposal,genesis):
    if type(proposal) is not dict or set(proposal)!={'allocations','max_supply_atomic'}:
        raise ValueError('GG_PROTOCOL_SUPPLY_EXPANSION')
    maximum=economy._number(proposal['max_supply_atomic'],positive=True)
    legacy=int(genesis['protocol']['economics']['max_supply_atomic'])
    allocations=proposal['allocations']
    if maximum<=legacy or type(allocations) is not list or not 1<=len(allocations)<=SUPPLY_EXPANSION_MAX_ALLOCATIONS:
        raise ValueError('GG_PROTOCOL_SUPPLY_EXPANSION')
    reserved=financial.reserved_account_keys(genesis)
    remaining=maximum-legacy
    previous=''
    for entry in allocations:
        if type(entry) is not dict or set(entry)!={'address','amount_atomic'}:
            raise ValueError('GG_PROTOCOL_SUPPLY_EXPANSION')
        address=financial.account_address(entry['address'])
        if address<=previous or address in reserved:raise ValueError('GG_PROTOCOL_SUPPLY_EXPANSION')
        remaining-=economy._number(entry['amount_atomic'],remaining,positive=True)
        previous=address


def validate_upgrade_body(body,trust):
    fields={'schema','genesis_hash','from_committee_root','from_version','next_version','source_commitment',
            'activation_height','expires_height','wallet_registration'}
    schema=body.get('schema') if type(body) is dict else None
    if schema==RULE_BODY_SCHEMA:
        fields|={'previous_upgrade_root','previous_receipt_key','rule_schema'}
        fields|={field for field,_ in _RULE_RECEIPTS if field in body}
        if body.get('rule_schema')==SUPPLY_EXPANSION_SCHEMA:fields.add('supply_expansion')
    if (type(body) is not dict or set(body)!=fields or schema not in (BODY_SCHEMA,RULE_BODY_SCHEMA)
            or body['genesis_hash']!=trust['genesis_hash']
            or trust['genesis']['protocol']['environment']!='TESTNET'):
        raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    if schema==BODY_SCHEMA:
        if body['from_version']!='7' or body['next_version']!='8':raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    else:
        previous=wire.counter(body['from_version'],positive=True,maximum=MAX_HEIGHT-1)
        following=wire.counter(body['next_version'],positive=True,maximum=MAX_HEIGHT)
        kind=body['rule_schema']
        if (previous<8 or following!=previous+1 or kind not in (POLICY_SCHEMA,HOLDER_FEE_SCHEMA,PRODUCER_WORK_OVERLAP_SCHEMA,SUPPLY_EXPANSION_SCHEMA)
                or kind==PRODUCER_WORK_OVERLAP_SCHEMA and previous<9):
            raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        for field in ('previous_upgrade_root','previous_receipt_key'):protocol._hash(body[field])
        if (previous==8)!=(body['previous_receipt_key']==ZERO):raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        if 'holder_fees_receipt' in body:
            protocol._hash(body['holder_fees_receipt'])
            if kind==HOLDER_FEE_SCHEMA or body['holder_fees_receipt']==ZERO:
                raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        if 'producer_work_receipt' in body:
            protocol._hash(body['producer_work_receipt'])
            if previous<10 or kind==PRODUCER_WORK_OVERLAP_SCHEMA or body['producer_work_receipt']==ZERO:
                raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        if 'supply_expansion_receipt' in body:
            protocol._hash(body['supply_expansion_receipt'])
            if previous<9 or kind==SUPPLY_EXPANSION_SCHEMA or body['supply_expansion_receipt']==ZERO:
                raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        if kind==SUPPLY_EXPANSION_SCHEMA:_validate_supply_expansion(body['supply_expansion'],trust['genesis'])
    for field in ('from_committee_root','source_commitment'):protocol._hash(body[field])
    if int(body['source_commitment'],16)==0:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    for field in ('activation_height','expires_height'):wire.counter(body[field],positive=True,maximum=MAX_HEIGHT)
    validate_wallet_policy(body['wallet_registration'],trust)
    return hashlib.sha256((ROOT_DOMAIN if schema==BODY_SCHEMA else RULE_ROOT_DOMAIN)+pack(body)).hexdigest()


def _anchor(value,height):
    if type(value) is not dict or set(value)!={'height','root'}:raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    selected=wire.counter(value['height'],maximum=MAX_HEIGHT);protocol._hash(value['root'])
    if selected>height:raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    return selected


def validate_upgrade_plan(plan,height,trust):
    """Keep the historical v1 plan and its snapshot rules unchanged."""
    fields={'schema','body','proposal_root','decided_height','registration_height','registrations','wallet_work_anchor'}
    if (type(plan) is not dict or not fields<=set(plan) or set(plan)-fields-{'previous_work_anchor'}
            or plan['schema']!=STATE_SCHEMA or type(plan['body']) is not dict or plan['body'].get('schema')!=BODY_SCHEMA
            or validate_upgrade_body(plan['body'],trust)!=plan['proposal_root']):
        raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    decided=wire.counter(plan['decided_height'],positive=True,maximum=MAX_HEIGHT-65536)
    registered_height=wire.counter(plan['registration_height'],maximum=MAX_HEIGHT)
    registered=wire.counter(plan['registrations'],maximum=2**64-1)
    body=plan['body'];policy=validate_wallet_policy(body['wallet_registration'],trust)
    if (decided>height or not decided+2<=int(body['activation_height'])<=decided+65536
            or not decided<=int(body['expires_height'])<=decided+65536 or registered_height>height
            or (registered_height==0)!=(registered==0) or registered>int(policy['max_registrations_per_block'])
            or registered>0 and registered_height<int(body['activation_height'])):
        raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    anchor=_anchor(plan['wallet_work_anchor'],height);previous=plan.get('previous_work_anchor')
    if previous is not None and _anchor(previous,height)>=anchor:raise ValueError('GG_PROTOCOL_WALLET_POLICY')
    return plan


def validate_rule_decision(value,trust,*,height=None):
    if (type(value) is not dict or set(value)!={'schema','body','decided_height','proposal_root'}
            or value['schema']!=DECISION_SCHEMA or type(value['body']) is not dict
            or value['body'].get('schema')!=RULE_BODY_SCHEMA
            or validate_upgrade_body(value['body'],trust)!=value['proposal_root']):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    decided=wire.counter(value['decided_height'],positive=True,maximum=MAX_HEIGHT-65536)
    body=value['body']
    if ((height is not None and decided>height) or not decided+2<=int(body['activation_height'])<=decided+65536
            or not decided<=int(body['expires_height'])<=decided+65536):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    return value


def _rule_matches_cursor(body,cursor,legacy,trust):
    if any(body.get(field)!=cursor.get(field) for field,_ in _RULE_RECEIPTS):
        return False
    kind=body['rule_schema']
    if kind==POLICY_SCHEMA:
        return True
    policy=cursor.get('wallet_registration') or legacy['body']['wallet_registration']
    if body['wallet_registration']!=policy:
        return False
    if kind==HOLDER_FEE_SCHEMA:
        return not cursor.get('holder_fees_receipt') and trust['genesis']['protocol']['economics']['treasury_bps']==0
    if kind==SUPPLY_EXPANSION_SCHEMA:
        return 'supply_expansion_receipt' not in cursor
    return kind==PRODUCER_WORK_OVERLAP_SCHEMA and not cursor.get('producer_work_receipt')


def validate_rule_upgrades(value,legacy,height,trust):
    """Bounded client snapshot checks; SDK authenticates the committed cursor."""
    fields={'schema','version','active_root','active_receipt_key','head_root','head_receipt_key',
            'wallet_registration','wallet_work_anchor','registration_height','registrations'}
    if (type(value) is not dict or not fields<=set(value)
            or set(value)-fields-{'pending','previous_work_anchor','holder_fees_receipt','producer_work_receipt',
                'max_supply_atomic','supply_expansion_receipt'}
            or value['schema']!=RULE_STATE_SCHEMA or legacy is None or height<int(legacy['body']['activation_height'])):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    version=wire.counter(value['version'],positive=True,maximum=MAX_HEIGHT)
    for field in ('active_root','active_receipt_key','head_root','head_receipt_key'):protocol._hash(value[field])
    if 'holder_fees_receipt' in value:
        protocol._hash(value['holder_fees_receipt'])
        if version<9 or value['holder_fees_receipt']==ZERO:raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    if 'producer_work_receipt' in value:
        protocol._hash(value['producer_work_receipt'])
        if version<10 or value['producer_work_receipt']==ZERO:raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    if ('max_supply_atomic' in value)!=('supply_expansion_receipt' in value):raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    if 'supply_expansion_receipt' in value:
        protocol._hash(value['supply_expansion_receipt'])
        maximum=economy._number(value['max_supply_atomic'],positive=True)
        if version<9 or value['supply_expansion_receipt']==ZERO or maximum<=int(trust['genesis']['protocol']['economics']['max_supply_atomic']):
            raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    policy=validate_wallet_policy(value['wallet_registration'],trust)
    if (version<8 or version==8 and 'pending' not in value or value['active_root']==ZERO or value['head_root']==ZERO
            or version==8 and (value['active_root']!=legacy['proposal_root'] or value['active_receipt_key']!=ZERO
                or policy!=legacy['body']['wallet_registration'])
            or version>8 and value['active_receipt_key']==ZERO):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    anchor=_anchor(value['wallet_work_anchor'],height)
    if 'previous_work_anchor' in value and _anchor(value['previous_work_anchor'],height)>=anchor:
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    registered_height=wire.counter(value['registration_height'],maximum=MAX_HEIGHT)
    registered=wire.counter(value['registrations'],maximum=2**64-1)
    if (registered_height>height or (registered_height==0)!=(registered==0)
            or registered>int(policy['max_registrations_per_block'])
            or registered>0 and registered_height<int(legacy['body']['activation_height'])):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    if 'pending' in value:
        pending=value['pending']
        if type(pending) is not dict or set(pending)!={'decision','receipt_key'}:raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
        decision=validate_rule_decision(pending['decision'],trust,height=height);body=decision['body']
        protocol._hash(pending['receipt_key'])
        if (body['from_version']!=value['version'] or body['previous_upgrade_root']!=value['active_root']
                or not _rule_matches_cursor(body,value,legacy,trust)
                or body['previous_receipt_key']!=value['active_receipt_key'] or int(body['activation_height'])<=height
                or pending['receipt_key']==ZERO or pending['receipt_key']==value['active_receipt_key']
                or value['head_root']!=decision['proposal_root'] or value['head_receipt_key']!=pending['receipt_key']):
            raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    elif value['head_root']!=value['active_root'] or value['head_receipt_key']!=value['active_receipt_key']:
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    return value


def rule_state(packet,trust):
    state=packet['state'];public=state['protocol'];height=int(state['height'])
    legacy=public.get('upgrade')
    if legacy is not None:validate_upgrade_plan(legacy,height,trust)
    cursor=public.get('rule_upgrades')
    if 'rule_upgrades' in public:validate_rule_upgrades(cursor,legacy,height,trust)
    if ('holder_fees' in public)!=('holder_fees_receipt' in (cursor or {})):
        raise ValueError('GG_PROTOCOL_RULE_UPGRADES')
    return legacy,cursor


def certified_rule_version(packet):
    """Read the active rule version from an already verified SDK state."""
    state=packet['state']
    public=state['protocol']
    cursor=public.get('rule_upgrades')
    if cursor is not None:return cursor['version']
    legacy=public.get('upgrade')
    if legacy is not None and int(state['height'])>=int(legacy['body']['activation_height']):return '8'
    return '7'


def active_rule_context(packet,trust):
    legacy,cursor=rule_state(packet,trust)
    if legacy is None or int(packet['state']['height'])<int(legacy['body']['activation_height']):
        raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
    if cursor is not None:
        if 'pending' in cursor:raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
        return cursor['version'],cursor['active_root'],cursor['active_receipt_key']
    return '8',legacy['proposal_root'],ZERO


def validate_upgrade_intent(change,trust):
    if type(change) is not dict or set(change)!={'body','ballots','consents'}:
        raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    root=validate_upgrade_body(change['body'],trust)
    for kind,fields in (('ballots',{'validator_key','signature'}),
                        ('consents',{'validator_key','account_signature','node_signature','owner_signature','validator_signature'})):
        values=change[kind]
        if type(values) is not list or len(values)>64:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        previous=''
        for row in values:
            if type(row) is not dict or set(row)!=fields:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
            key=financial.account_address(row['validator_key'])
            if key<=previous:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
            previous=key
            if any(type(row[k]) is not str or wire.SIGNATURE.fullmatch(row[k]) is None for k in fields-{'validator_key'}):
                raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    return root


def verify_upgrade_intent(intent,packet,trust,*,require_quorum=True,binary=None,stamp=None):
    if type(intent) is not dict or set(intent)!={'upgrade'}:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
    change=intent['upgrade'];root=validate_upgrade_intent(change,trust)
    protocol.verify_selected(packet,trust,binary=binary,stamp=stamp)
    state=packet['state'];public=state['protocol'];current=economy.validate_committee(public['committee'])
    height=int(state['height'])+1;body=change['body']
    if (not 0<height<=MAX_HEIGHT-65536 or public.get('pending_committee') is not None
            or body['from_committee_root']!=economy.committee_root(current,trust['genesis_hash'])
            or not height<=int(body['expires_height'])<=height+65536
            or not height+2<=int(body['activation_height'])<=height+65536):
        raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
    if body['schema']==BODY_SCHEMA:
        if public.get('upgrade') is not None or 'rule_upgrades' in public:
            raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
    else:
        version,previous,key=active_rule_context(packet,trust)
        if body['from_version']!=version or body['previous_upgrade_root']!=previous or body['previous_receipt_key']!=key:
            raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
        cursor=public.get('rule_upgrades') or {}
        if not _rule_matches_cursor(body,cursor,public['upgrade'],trust):
            raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
    members={row['validator_key']:row for row in current['members']}
    ballots={row['validator_key']:row for row in change['ballots']}
    consents={row['validator_key']:row for row in change['consents']}
    if not set(ballots)<=set(members) or not set(consents)<=set(members):raise ValueError('GG_PROTOCOL_UPGRADE_SIGNER')
    if require_quorum and set(ballots)!=set(consents):raise ValueError('GG_PROTOCOL_UPGRADE_READINESS')
    ballot_domain,ready_domain=signature_domains(body);approved=0
    for key,row in ballots.items():
        member=members[key]
        protocol._signature(member['account_key'],row['signature'],ballot_domain+root.encode()+b'\0'+key.encode())
        approved+=int(member['power'])
    for key,row in consents.items():
        member=members[key];message=ready_domain+root.encode()+b'\0'+key.encode()
        for role,field in (('account','account_key'),('node','node_key'),('owner','owner_peer_key'),('validator','validator_key')):
            protocol._signature(member[field],row[role+'_signature'],message)
    if require_quorum and approved*3<=2*sum(int(row['power']) for row in current['members']):
        raise ValueError('GG_PROTOCOL_UPGRADE_QUORUM')
    return root


def make_upgrade_intent(packet,trust,*,source_commitment,activation_height,expires_height,wallet_registration,
                        rule_schema=POLICY_SCHEMA,supply_expansion=None,binary=None,stamp=None):
    protocol.verify_selected(packet,trust,binary=binary,stamp=stamp)
    body={'schema':BODY_SCHEMA,'genesis_hash':trust['genesis_hash'],
        'from_committee_root':economy.committee_root(packet['state']['protocol']['committee'],trust['genesis_hash']),
        'from_version':'7','next_version':'8','source_commitment':source_commitment,
        'activation_height':activation_height,'expires_height':expires_height,
        'wallet_registration':deepcopy(wallet_registration)}
    if packet['state']['protocol'].get('upgrade') is not None or 'rule_upgrades' in packet['state']['protocol']:
        version,previous,key=active_rule_context(packet,trust)
        body.update(schema=RULE_BODY_SCHEMA,from_version=version,next_version=str(int(version)+1),
            previous_upgrade_root=previous,previous_receipt_key=key,rule_schema=rule_schema)
        cursor=packet['state']['protocol'].get('rule_upgrades') or {}
        for marker,rule in _RULE_RECEIPTS:
            if marker in cursor and rule_schema!=rule:body[marker]=cursor[marker]
    elif rule_schema!=POLICY_SCHEMA:
        raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
    if supply_expansion is not None:body['supply_expansion']=deepcopy(supply_expansion)
    intent={'upgrade':{'body':body,'ballots':[],'consents':[]}}
    verify_upgrade_intent(intent,packet,trust,require_quorum=False,binary=binary,stamp=stamp)
    return intent


def _from_root(body):
    return body['from_committee_root'] if body.get('schema') in (BODY_SCHEMA,RULE_BODY_SCHEMA) else body['from_root']


def _sign(profile,owner,account_profile,intent,packet,trust,*,readiness,binary=None,stamp=None):
    from backend import gg_protocol_operations as operations
    from backend.gg_financial_account import AccountProfile
    root=verify_upgrade_intent(intent,packet,trust,require_quorum=False,binary=binary,stamp=stamp)
    if verified_source_commitment(binary=binary,stamp=stamp)!=intent['upgrade']['body']['source_commitment']:
        raise ValueError('GG_PROTOCOL_UPGRADE_SOURCE_MISMATCH')
    reference=profile.account_reference()
    if reference is not None and (type(account_profile) is not AccountProfile or account_profile._lease is None
            or account_profile.name!=reference['profile'] or account_profile.public_address()!=reference['public_key']
            or account_profile.anchor()!=trust):raise ValueError('GG_VALIDATOR_OWNED_ACCOUNT_REQUIRED')
    with (account_profile._lock if reference is not None else nullcontext()),owner._lock,profile._lock:
        if reference is not None:account_profile._check()
        identity,_=owner.signers();voter,node=profile.native_signers()
        account=account_profile._key if reference is not None else profile._keys[2]
        key=voter.pubkey().hex();own={'validator_key':key,'node_key':node.pubkey().hex(),
            'account_key':account.pubkey().hex(),'owner_peer_key':identity.pubkey().hex()}
        invite=profile.public_invite()['body']
        if any(invite[k]!=value for k,value in own.items()):raise ValueError('GG_PROTOCOL_OWNER_MISMATCH')
        if profile.anchor() is not None and profile.anchor()!=trust:raise ValueError('GG_VALIDATOR_NETWORK_ALREADY_BOUND')
        if not any(all(row[k]==v for k,v in own.items()) for row in packet['state']['protocol']['committee']['members']):
            raise ValueError('GG_PROTOCOL_UPGRADE_SIGNER')
        tip=[*certificate_tip(packet,trust),packet['state']['state_root']]
        stored=profile._body.get('protocol_governance');kind='consent' if readiness else 'ballot';body=intent['upgrade']['body']
        if stored is not None:
            operations.validate_governance_record(stored,invite)
            if stored['pin']!=trust:raise ValueError('GG_VALIDATOR_NETWORK_ALREADY_BOUND')
            floor=stored['floor']
            if tip[0]<floor[0] or tip[0]==floor[0] and tip!=floor:
                raise ValueError('GG_PROTOCOL_GOVERNANCE_CERTIFICATE_REWIND_OR_CONFLICT')
            for previous in (stored['ballot'],stored['consent']):
                if (previous is not None and previous['body']!=body
                        and _from_root(previous['body'])==body['from_committee_root']
                        and operations.governance_original_pending(previous['body'],packet)):
                    raise ValueError('GG_PROTOCOL_GOVERNANCE_PENDING_ORIGINAL_REQUIRED')
            previous=stored[kind]
            if previous is not None and previous['body']==body:
                if tip!=floor:
                    journal=deepcopy(stored);journal['floor']=tip;profile._write({'protocol_governance':journal})
                return deepcopy(previous['signed'])
        ballot_domain,ready_domain=signature_domains(body)
        message=(ready_domain if readiness else ballot_domain)+root.encode()+b'\0'+key.encode()
        if readiness:
            signed={'validator_key':key,'account_signature':account.sign_message(message).hex(),
                'node_signature':node.sign_message(message).hex(),'owner_signature':identity.sign_message(message).hex(),
                'validator_signature':voter.sign_message(message).hex()}
        else:signed={'validator_key':key,'signature':account.sign_message(message).hex()}
        journal=deepcopy(stored) if stored is not None else {
            'schema':'gg.protocol.governance-originals.v2','pin':deepcopy(trust),'floor':tip,'ballot':None,'consent':None}
        journal.update(schema='gg.protocol.governance-originals.v2',floor=tip)
        journal[kind]={'body':deepcopy(body),'signed':signed}
        operations.validate_governance_record(journal,invite)
        profile._write({'protocol_governance':journal})
        return deepcopy(signed)


def sign_upgrade_readiness(profile,owner,account_profile,intent,packet,trust,*,binary=None,stamp=None):
    return _sign(profile,owner,account_profile,intent,packet,trust,readiness=True,binary=binary,stamp=stamp)


def sign_upgrade_ballot(profile,owner,account_profile,intent,packet,trust,*,binary=None,stamp=None):
    return _sign(profile,owner,account_profile,intent,packet,trust,readiness=False,binary=binary,stamp=stamp)
