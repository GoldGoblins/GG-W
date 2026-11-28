"""Semantic operation guards in the existing authenticated owner metadata.

Local account sends use AccountProfile's own guard. This module authenticates
wire operations and bounds remote relay admission independently of work/batch
wrappers. A relay guard absent from an older profile is never assumed fresh.
"""
from copy import deepcopy

from backend.gg_node_store import pack, unpack
from backend import gg_protocol_operations as operations
from backend import gg_financial_protocol as protocol, gg_financial_economy as economy
from backend import gg_financial_dag as financial, gg_financial_wire as wire

META = 'protocol_operation_ingress'
LEGACY_SCHEMA = 'gg.protocol.operation-ingress.v1'
SCHEMA = 'gg.protocol.operation-ingress.v2'
MAX_ACTIVE = 4096
MAX_NETWORKS = 64


def initial(owner_key):
    return {'schema':SCHEMA,'owner_key':owner_key,'fresh_from_creation':True,'active':{},'cursor':0,'floors':{}}


def validate(profile):
    state=profile._meta.get(META)
    if state is None:return None
    if (type(state) is not dict or set(state)!={'schema','owner_key','fresh_from_creation','active','cursor','floors'}
            or state['schema'] not in (LEGACY_SCHEMA,SCHEMA) or state['owner_key']!=profile._meta['descriptor']['public_keys'][0]
            or state['fresh_from_creation'] is not True or type(state['active']) is not dict
            or len(state['active'])>MAX_ACTIVE or type(state['cursor']) is not int
            or not 0<=state['cursor']<=MAX_ACTIVE or type(state['floors']) is not dict
            or len(state['floors'])>MAX_NETWORKS):
        raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_STORE')
    for identifier,row in state['active'].items():
        if (type(identifier) is not str or wire.HASH.fullmatch(identifier) is None
                or type(row) is not dict or set(row) not in ({'genesis_hash','sender','nonce'},
                    {'genesis_hash','sender','nonce','expires_height'})
                or any(type(row[name]) is not str or wire.HASH.fullmatch(row[name]) is None
                       for name in ('genesis_hash','sender'))):
            raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_STORE')
        wire.counter(row['nonce'],maximum=2**64-2)
        if 'expires_height' in row:
            if state['schema']!=SCHEMA or row['nonce']!='0':raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_STORE')
            wire.counter(row['expires_height'],positive=True,maximum=2**63-1)
        if row['genesis_hash'] not in state['floors']:raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_STORE')
    for genesis,row in state['floors'].items():
        if (type(genesis) is not str or wire.HASH.fullmatch(genesis) is None
                or type(row) is not dict or set(row)!={'height','state_root'}
                or type(row['state_root']) is not str or wire.HASH.fullmatch(row['state_root']) is None):
            raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_STORE')
        wire.counter(row['height'],maximum=2**63-1)
    return state


def authorization_from_operation(operation,trust):
    if (type(operation) is not dict or operation.get('schema')!=operations.OPERATION
            or len(pack(operation))>operations.MAX_OPERATION):
        raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
    kinds=set(operation)-{'schema','fee'}
    if len(kinds)!=1 or not kinds<={'producer','committee','cancel','upgrade','wallet','holder_claim'}:
        raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
    kind=next(iter(kinds));value=operation[kind]
    if kind=='producer':
        if type(value) is not dict or set(value)!={'invite','work'}:
            raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
        value=value['invite']
    if kind=='wallet':
        if type(value) is not dict or set(value)!={'body','work'}:
            raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
        value=value['body']
    raw=pack({'schema':operations.DOCUMENT,'genesis_hash':trust['genesis_hash'],
              'intent':{kind:value},'fee':operation.get('fee')})
    operations.decode_authorization(raw,trust)
    return raw


def authorization_from_batch(raw,trust):
    if type(raw) is not bytes or not 0<len(raw)<=operations.MAX_OPERATION+4096:
        raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
    batch=unpack(raw)
    if (type(batch) is not dict or set(batch)!={'blocks','operations','genesis_hash','previous','schema','sequence','source_hash'}
            or batch['schema']!='gg.financial-dag.batch.v2' or batch['blocks']!=[]
            or type(batch['operations']) is not list or len(batch['operations'])!=1
            or batch['genesis_hash']!=trust['genesis_hash']
            or batch['source_hash']!=financial.source_hash(trust['genesis']['financial_dag'])
            or type(batch['previous']) is not str or wire.HASH.fullmatch(batch['previous']) is None):
        raise ValueError('GG_PROTOCOL_OPERATION_SUBMISSION')
    wire.counter(batch['sequence'],positive=True)
    operation=batch['operations'][0]
    return authorization_from_operation(operation,trust),operation


def at_certified_head(raw,packet):
    batch=unpack(raw);commitment=packet['state']['financial_dag']
    return (batch['previous']==operations._digest(financial.DOMAIN+b'DAG-COMMITMENT\0',commitment)
            and batch['sequence']==str(int(commitment['checkpoint'])+1))


def _account(node,sender,*,allow_absent=False,packet=None):
    if packet is None:packet=node.selected_proof('account',sender)
    result=financial.verify_account(packet,node.anchor,sender,binary=node.binary,stamp=node._stamp)
    if (result.get('financial_account_verified') is not True
            or type(result.get('financial_account_exists')) is not bool):
        raise ValueError('GG_PROTOCOL_OPERATION_ACCOUNT_PROOF')
    if result['financial_account_exists'] is False:
        if allow_absent:return packet,0,None
        raise ValueError('GG_PROTOCOL_OPERATION_ACCOUNT_PROOF')
    if result['financial_account'].get('address',sender)!=sender:raise ValueError('GG_PROTOCOL_OPERATION_ACCOUNT_PROOF')
    return packet,wire.counter(result['financial_account']['nonce'],maximum=2**64-1),result['financial_account']


def _verify_operation(operation,original,packet,node):
    trust=node.anchor;intent=original['intent'];fee=original['fee']['body']
    if 'committee' in intent:
        operations.verify_committee_intent(intent,packet,trust,binary=node.binary,stamp=node._stamp)
    if 'upgrade' in intent:
        from backend.gg_protocol_upgrade import verify_upgrade_intent
        verify_upgrade_intent(intent,packet,trust,binary=node.binary,stamp=node._stamp)
    if 'wallet' in intent:
        address=intent['wallet']['address'];solution=operation['wallet']['work']
        if address in financial.reserved_account_keys(trust['genesis']):raise ValueError('GG_PROTOCOL_WALLET_REGISTRATION')
        expected=operations.wallet_registration_work_job(original,packet,trust,address)
        if (type(solution) is not dict or solution.get('job')!=expected
                or not economy.verify_work(expected,solution,int(packet['state']['height'])).network_work):
            raise ValueError('GG_PROTOCOL_NETWORK_WORK_REQUIRED')
        return 0
    if 'producer' in intent:
        solution=operation['producer']['work'];state=packet['state']['protocol'];policy=trust['genesis']['protocol']
        if type(solution) is not dict or type(solution.get('job')) is not dict:
            raise ValueError('GG_MINING_WORK_INVALID')
        height=int(state['work_anchor_height']);invite=intent['producer']
        expected={'epoch':state['economics']['next_epoch'],'expires_height':str(height+int(policy['max_work_heights'])),
            'genesis_hash':trust['genesis_hash'],'job_nonce':invite['body']['nonce'],
            'network_target':policy['registration_work_target'],
            'payload_root':operations._digest(b'GG-FINANCIAL-REGISTRATION-WORK-v1\0',{'fee':original['fee'],'invite':invite}),
            'reward_account':invite['body']['reward_account'],'schema':'gg.financial.mining-job.v1',
            'share_target':solution['job'].get('share_target'),'state_height':str(height),'state_root':state['work_anchor_root'],
            'worker_key':solution['job'].get('worker_key')}
        if not economy.verify_work(expected,solution,int(packet['state']['height'])).network_work:
            raise ValueError('GG_PROTOCOL_NETWORK_WORK_REQUIRED')
    minimum=int(economy.minimum_fee(trust['genesis']['protocol']['economics'],len(pack(operation))))
    if minimum>int(fee['max_fee_atomic']):raise ValueError('GG_PROTOCOL_OPERATION_FEE_LIMIT')
    return minimum


def _save(profile,state):
    state['schema']=SCHEMA
    def update():
        profile._meta[META]=deepcopy(state);profile._put(META,state)
    profile._write(update)


def _retire(state,genesis_hash,sender,nonce,*,height=None):
    values=[key for key,row in state['active'].items()
            if row['genesis_hash']==genesis_hash and (row['sender']==sender and int(row['nonce'])<nonce
                or height is not None and 'expires_height' in row and int(row['expires_height'])<height)]
    for key in values:state['active'].pop(key)
    return len(values)


def _advance_floor(state,genesis_hash,packet):
    selected=packet.get('state')
    if (type(selected) is not dict or type(selected.get('height')) is not int
            or not 0<=selected['height']<=2**63-1 or type(selected.get('state_root')) is not str
            or wire.HASH.fullmatch(selected['state_root']) is None):
        raise ValueError('GG_PROTOCOL_OPERATION_ACCOUNT_PROOF')
    previous=state['floors'].get(genesis_hash)
    if previous is not None:
        if selected['height']<int(previous['height']):raise ValueError('GG_PROTOCOL_OPERATION_PROOF_REWIND')
        if selected['height']==int(previous['height']) and selected['state_root']!=previous['state_root']:
            raise ValueError('GG_PROTOCOL_OPERATION_PROOF_CONFLICT')
    elif len(state['floors'])>=MAX_NETWORKS:raise ValueError('GG_PROTOCOL_OPERATION_NETWORK_CONTEXT_LIMIT')
    state['floors'][genesis_hash]={'height':str(selected['height']),'state_root':selected['state_root']}


def claim_relay_operation(profile,node,raw):
    """Reserve one verified incoming authorization before its first app POST."""
    return prepare_relay_operation(profile,node,raw)()


def prepare_relay_operation(profile,node,raw):
    """Read SDK proofs now and return a local journal claim for the POST guard."""
    with profile._lock:
        state=validate(profile)
        legacy=state is None
    if legacy:
        from backend import gg_protocol_wallet_ingress as wallet_ingress
        if wallet_ingress.supported(profile,node.anchor):
            return wallet_ingress.prepare_claim(profile,node,raw)
        raise ValueError('GG_PROTOCOL_RELAY_LEGACY_OPERATION_HISTORY_UNKNOWN')
    pin=deepcopy(node.anchor);epoch=getattr(node,'_node',None)
    process=epoch.get('process') if isinstance(epoch,dict) else None
    raw_original,operation=authorization_from_batch(raw,pin)
    original=operations.decode_authorization(raw_original,pin);fee=original['fee']['body']
    identifier=operations.authorization_id(original['fee'])
    wallet='wallet' in original['intent']
    sender=fee['sender'];holder=original['intent'].get('holder_claim')
    packet=None
    if holder is not None:
        packet=operations.holder_packet(node,sender,{'namespace':'holder_fees','key':sender})
        if not at_certified_head(raw,packet):raise ValueError('GG_PROTOCOL_OPERATION_HEAD_CHANGED')
        operations.verify_holder_claim(holder,packet,node.anchor,sender,binary=node.binary,stamp=node._stamp)
    packet,nonce,account=_account(node,sender,allow_absent=wallet,packet=packet)
    if wallet and account is not None:raise ValueError('GG_WALLET_ALREADY_REGISTERED')
    minimum=_verify_operation(operation,original,packet,node)
    if nonce!=int(fee['nonce']):raise ValueError('GG_PROTOCOL_OPERATION_NONCE_NOT_CURRENT')
    if not wallet and int(account['balance_atomic'])<minimum:raise ValueError('GG_PROTOCOL_OPERATION_FEE_FUNDS')
    def claim():
        with profile._lock:
            if (getattr(node,'_node',None) is not epoch or node.anchor!=pin
                    or isinstance(epoch,dict) and epoch.get('process') is not process):
                raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
            # Certified retirement may have advanced independently while the
            # socket was opened. Rebase on the live protected journal.
            state=deepcopy(validate(profile))
            if state is None:raise ValueError('GG_PROTOCOL_RELAY_LEGACY_OPERATION_HISTORY_UNKNOWN')
            _advance_floor(state,pin['genesis_hash'],packet)
            retired=_retire(state,pin['genesis_hash'],sender,nonce,height=packet['state']['height'])
            if identifier in state['active']:
                if retired:_save(profile,state)
                raise ValueError('GG_PROTOCOL_OPERATION_ALREADY_ATTEMPTED')
            if len(state['active'])>=MAX_ACTIVE:
                if retired:_save(profile,state)
                raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_ACTIVE_LIMIT')
            state['active'][identifier]={'genesis_hash':pin['genesis_hash'],'sender':sender,'nonce':fee['nonce']}
            if wallet:state['active'][identifier]['expires_height']=original['intent']['wallet']['expires_height']
            _save(profile,state)
        return identifier

    return claim


def retire_relay_operations(profile,node,maximum=2):
    """Retire only SDK-proven consumed nonces; bounded maintenance, no POST."""
    if profile is None:return 0
    if type(maximum) is not int or not 1<=maximum<=16:raise ValueError('GG_PROTOCOL_OPERATION_RETIRE_LIMIT')
    with profile._lock:
        state=validate(profile)
        legacy=state is None
        if not legacy:
            if not state['active']:return 0
            keys=sorted(state['active']);start=state['cursor']%len(keys)
            selected=[deepcopy(state['active'][keys[(start+i)%len(keys)]]) for i in range(min(maximum,len(keys)))]
    if legacy:
        from backend import gg_protocol_wallet_ingress as wallet_ingress
        return wallet_ingress.retire(profile,node,maximum=maximum) if wallet_ingress.supported(profile,node.anchor) else 0
    observed=[]
    for row in selected:
        if row['genesis_hash']!=node.anchor['genesis_hash']:continue
        try:packet,nonce,_=_account(node,row['sender'],allow_absent='expires_height' in row)
        except (ValueError,OSError):continue
        observed.append((row['sender'],nonce,packet))
    with profile._lock:
        state=deepcopy(validate(profile));retired=0
        for sender,nonce,packet in observed:
            try:_advance_floor(state,node.anchor['genesis_hash'],packet)
            except ValueError as error:
                if str(error)=='GG_PROTOCOL_OPERATION_PROOF_REWIND':continue
                raise
            retired+=_retire(state,node.anchor['genesis_hash'],sender,nonce,height=packet['state']['height'])
        state['cursor']=(start+len(selected))%max(1,len(state['active']))
        _save(profile,state)
    return retired
