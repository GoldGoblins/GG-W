"""A preactivation, wallet-only ingress journal for existing protected owners.

The frozen certificate proves that this lane predates the first possible valid
wallet registration. It never reconstructs unknown ordinary operation history
or grants network authority. Exact authorizations are claimed before transport.
"""
from copy import deepcopy
import time

from backend.gg_node_store import pack
from backend import gg_financial_protocol as protocol, gg_financial_wire as wire
from backend import gg_protocol_operations as operations
from backend import gg_protocol_operation_submission as guard
from backend.gg_protocol_work_window import certificate_time_ns

META='protocol_wallet_ingress'
SCHEMA='gg.protocol.wallet-ingress.v1'
MAX_ACTIVE=4096
MAX_INSTALL_PROOF=512*1024
MAX_STATIC_BYTES=512*1024


def _installation(packet,pin,*,binary=None,stamp=None,verified=False):
    if type(packet) is not dict or len(pack(packet))>MAX_INSTALL_PROOF:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_INSTALL_PROOF')
    policy=(operations._wallet_policy_from_verified(packet,pin) if verified else
            operations.wallet_registration_policy(packet,pin,binary=binary,stamp=stamp))
    if policy.get('active') is not False or policy.get('version')!='7' or policy.get('upgrade') is None:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_PREACTIVATION_REQUIRED')
    return policy['upgrade']['proposal_root']


def validate(profile,*,verify_proof=False,binary=None,stamp=None,check=lambda:None):
    """Validate sealed bookkeeping; cold-open also rechecks the frozen SDK proof."""
    state=profile._meta.get(META)
    if state is None:return None
    fields={'schema','owner_key','pin','upgrade_root','install_proof','active','cursor','floors'}
    if (type(state) is not dict or set(state)!=fields or state['schema']!=SCHEMA
            or state['owner_key']!=profile._meta['descriptor']['public_keys'][0]
            or type(state['upgrade_root']) is not str or wire.HASH.fullmatch(state['upgrade_root']) is None
            or type(state['active']) is not dict or len(state['active'])>MAX_ACTIVE
            or type(state['cursor']) is not int or not 0<=state['cursor']<=MAX_ACTIVE
            or type(state['floors']) is not dict):
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_STORE')
    pin=protocol.validate_pin(state['pin']);genesis=pin['genesis_hash']
    check()
    root=_installation(state['install_proof'],pin,binary=binary,stamp=stamp,verified=not verify_proof)
    check()
    if root!=state['upgrade_root'] or set(state['floors'])!={genesis}:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_STORE')
    floor=state['floors'][genesis];installed=state['install_proof']['state']
    if (type(floor) is not dict or set(floor)!={'height','state_root'}
            or type(floor['state_root']) is not str or wire.HASH.fullmatch(floor['state_root']) is None):
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_STORE')
    height=wire.counter(floor['height'],maximum=2**63-1)
    if height<installed['height'] or height==installed['height'] and floor['state_root']!=installed['state_root']:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_STORE')
    for identifier,row in state['active'].items():
        if (type(identifier) is not str or wire.HASH.fullmatch(identifier) is None
                or type(row) is not dict or set(row)!={'genesis_hash','sender','nonce','expires_height'}
                or row['genesis_hash']!=genesis or row['nonce']!='0'
                or type(row['sender']) is not str or wire.HASH.fullmatch(row['sender']) is None):
            raise ValueError('GG_PROTOCOL_WALLET_INGRESS_STORE')
        wire.counter(row['expires_height'],positive=True,maximum=2**63-1)
    return state


def supported(profile,pin,*,upgrade_root=None):
    """Read capability only: matching installed pin/root, never an action grant."""
    if profile is None:return False
    with profile._lock:
        state=validate(profile)
        return (state is not None and state['pin']==pin
                and (upgrade_root is None or state['upgrade_root']==upgrade_root))


def _owned(profile,node,epoch,pin):
    if (getattr(node,'owner',None) is not profile or node._node is not epoch[0] or node.profile is not epoch[1] or node.anchor!=pin
            or profile._closed or profile._failed or profile._lease is None
            or node.profile.anchor()!=pin or node.profile._closed or node.profile._failed or node.profile._lease is None):
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_OWNER_CHANGED')
    node._check_start()


def _save(profile,state):
    def update():
        profile._meta[META]=deepcopy(state);profile._put(META,state)
    profile._write(update)


def install(profile,node,packet=None):
    """Install only from this live owned node's current committed inactive plan.

    A supplied review packet is only compared with the newly fetched core; it
    can never replace the live SDK proof or reopen history after activation.
    """
    pin=deepcopy(node.anchor);epoch=(node._node,node.profile);_owned(profile,node,epoch,pin)
    current=node.certified_state()
    root=_installation(current,pin,binary=node.binary,stamp=node._stamp)
    try:
        certified_at=certificate_time_ns(current)
    except ValueError:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_FRESH_CERTIFICATE_REQUIRED') from None
    if abs(time.time_ns()-certified_at)>5_000_000_000:
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_FRESH_CERTIFICATE_REQUIRED')
    if packet is not None:
        if (type(packet) is not dict or packet.get('genesis_hash')!=pin['genesis_hash']
                or packet.get('state',{}).get('height')!=current['state']['height']
                or packet.get('state',{}).get('state_root')!=current['state']['state_root']
                or (packet.get('state',{}).get('protocol',{}).get('upgrade') or {}).get('proposal_root')!=root):
            raise ValueError('GG_PROTOCOL_WALLET_INGRESS_INSTALL_CONTEXT_CHANGED')
    with profile._lock:
        _owned(profile,node,epoch,pin)
        if guard.validate(profile) is not None:
            raise ValueError('GG_PROTOCOL_WALLET_INGRESS_LEGACY_ONLY')
        previous=validate(profile)
        if previous is not None:
            if previous['pin']!=pin or previous['upgrade_root']!=root:
                raise ValueError('GG_PROTOCOL_WALLET_INGRESS_INSTALL_CONTEXT_CHANGED')
            return {'state':'WALLET_INGRESS_ALREADY_INSTALLED','upgrade_root':root,'wallet_only':True}
        state={'schema':SCHEMA,'owner_key':profile._meta['descriptor']['public_keys'][0],
            'pin':pin,'upgrade_root':root,'install_proof':deepcopy(current),'active':{},'cursor':0,'floors':{}}
        guard._advance_floor(state,pin['genesis_hash'],current)
        if len(pack(state))>MAX_STATIC_BYTES:raise ValueError('GG_PROTOCOL_WALLET_INGRESS_INSTALL_PROOF')
        _save(profile,state)
    return {'state':'WALLET_INGRESS_INSTALLED','upgrade_root':root,'wallet_only':True}


def _bound(state,node,packet):
    if state is None or state['pin']!=node.anchor:
        raise ValueError('GG_PROTOCOL_RELAY_LEGACY_OPERATION_HISTORY_UNKNOWN')
    policy=operations.wallet_registration_policy(packet,node.anchor,binary=node.binary,stamp=node._stamp)
    if (policy.get('active') is not True or (policy.get('upgrade') or {}).get('proposal_root')!=state['upgrade_root']):
        raise ValueError('GG_PROTOCOL_WALLET_INGRESS_UPGRADE_CONTEXT')


def claim(profile,node,raw):
    """Verify and durably reserve this one wallet authorization before POST."""
    return prepare_claim(profile,node,raw)()


def prepare_claim(profile,node,raw):
    """Read the active wallet rule and account proof ahead of socket setup."""
    pin=deepcopy(node.anchor);epoch=(node._node,node.profile);_owned(profile,node,epoch,pin)
    raw_original,operation=guard.authorization_from_batch(raw,pin)
    original=operations.decode_authorization(raw_original,pin)
    if set(original['intent'])!={'wallet'}:
        raise ValueError('GG_PROTOCOL_RELAY_LEGACY_OPERATION_HISTORY_UNKNOWN')
    fee=original['fee']['body']
    if fee['nonce']!='0' or fee['max_fee_atomic']!='0' or fee['sender']!=original['intent']['wallet']['address']:
        raise ValueError('GG_PROTOCOL_WALLET_FEE_AUTHORIZATION')
    with profile._lock:
        installed=deepcopy(validate(profile))
        if installed is None:raise ValueError('GG_PROTOCOL_RELAY_LEGACY_OPERATION_HISTORY_UNKNOWN')
    packet,nonce,account=guard._account(node,fee['sender'],allow_absent=True)
    _bound(installed,node,packet)
    if account is not None:raise ValueError('GG_WALLET_ALREADY_REGISTERED')
    if nonce!=0:raise ValueError('GG_PROTOCOL_OPERATION_NONCE_NOT_CURRENT')
    guard._verify_operation(operation,original,packet,node)
    identifier=operations.authorization_id(original['fee'])
    def claim_prepared():
        with profile._lock:
            _owned(profile,node,epoch,pin)
            state=deepcopy(validate(profile))
            if (state is None or state['pin']!=installed['pin'] or state['upgrade_root']!=installed['upgrade_root']
                    or guard.validate(profile) is not None):
                raise ValueError('GG_PROTOCOL_WALLET_INGRESS_UPGRADE_CONTEXT')
            guard._advance_floor(state,pin['genesis_hash'],packet)
            retired=guard._retire(state,pin['genesis_hash'],fee['sender'],0,height=packet['state']['height'])
            if identifier in state['active']:
                if retired:_save(profile,state)
                raise ValueError('GG_PROTOCOL_OPERATION_ALREADY_ATTEMPTED')
            if len(state['active'])>=MAX_ACTIVE:
                if retired:_save(profile,state)
                raise ValueError('GG_PROTOCOL_OPERATION_INGRESS_ACTIVE_LIMIT')
            state['active'][identifier]={'genesis_hash':pin['genesis_hash'],'sender':fee['sender'],'nonce':'0',
                'expires_height':original['intent']['wallet']['expires_height']}
            _save(profile,state)
        return identifier

    return claim_prepared


def retire(profile,node,maximum=2):
    """Bounded SDK retirement by consumed nonce or certified body expiration."""
    if profile is None:return 0
    if type(maximum) is not int or not 1<=maximum<=16:raise ValueError('GG_PROTOCOL_OPERATION_RETIRE_LIMIT')
    pin=deepcopy(node.anchor);epoch=(node._node,node.profile);_owned(profile,node,epoch,pin)
    with profile._lock:
        state=validate(profile)
        if state is None or not state['active']:return 0
        if state['pin']!=pin:raise ValueError('GG_PROTOCOL_WALLET_INGRESS_UPGRADE_CONTEXT')
        keys=sorted(state['active']);start=state['cursor']%len(keys)
        selected=[deepcopy(state['active'][keys[(start+i)%len(keys)]]) for i in range(min(maximum,len(keys)))]
    observed=[]
    for row in selected:
        try:
            packet,nonce,_=guard._account(node,row['sender'],allow_absent=True)
            _bound(state,node,packet)
        except (ValueError,OSError):continue
        observed.append((row['sender'],nonce,packet))
    with profile._lock:
        _owned(profile,node,epoch,pin)
        state=deepcopy(validate(profile));retired=0
        if state is None or state['pin']!=pin:raise ValueError('GG_PROTOCOL_WALLET_INGRESS_UPGRADE_CONTEXT')
        for sender,nonce,packet in observed:
            try:guard._advance_floor(state,pin['genesis_hash'],packet)
            except ValueError as error:
                if str(error)=='GG_PROTOCOL_OPERATION_PROOF_REWIND':continue
                raise
            retired+=guard._retire(state,pin['genesis_hash'],sender,nonce,height=packet['state']['height'])
        state['cursor']=(start+len(selected))%max(1,len(state['active']))
        _save(profile,state)
    return retired
