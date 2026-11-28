"""Explicit Light pairing on an existing owned full node's proof relay.

Owner-signed local configuration grants transport admission only. Existing
account originals, economic guards and consensus membership are untouched.
"""
from copy import deepcopy
import hashlib
import ipaddress
import os
import re
import secrets
import time

from backend import gg_protocol_connections as connections, gg_protocol_setup as setup
from backend import gg_protocol_provisioning as provisioning, gg_financial_protocol as protocol
from backend.gg_consensus_membership import public_label
from backend.gg_consensus_profile import ValidatorProfile
from backend.gg_observer_profile import ObserverProfile,PUBLIC_SCHEMAS
from backend import gg_protocol_endpoint as registered_endpoint
from backend.gg_node_store import NodeProfile, pack
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_protocol_payments import _fresh
from backend.gg_protocol_producer import _verified_registry_record
from backend.gg_protocol_transport import endpoint
from backend.platform_files import atomic_replace, secure_open, set_private_mode, sync_directory

COMMANDS = {
    'protocol.host_clients': set(),
    'protocol.host_resume': set(),
    'protocol.host_invite_export': {'host','port','bootstrap_path'},
    'protocol.host_pair_review': {'client_card_path','host','port','bootstrap_path','proof_only','payment_queue_slot'},
    'protocol.host_remove_review': {'client_id'},
    'protocol.host_pair_confirm': {'review_id'},
    'protocol.host_pair_cancel': {'review_id'},
    'protocol.host_policy_review': {'pool','producer_slot','share_target'},
    'protocol.host_policy_confirm': {'review_id'},
    'protocol.host_policy_cancel': {'review_id'},
}
SCHEMA = 'gg.protocol.host.v1'
REGISTERED_SCHEMA = 'gg.protocol.host.v2'
STORE_SCHEMA = 'gg.protocol.host-store.v1'
META = 'protocol_host'
DOMAIN = b'GG-PROTOCOL-HOST-CONFIG-v1\0'
MAX_BYTES = 1024*1024
MAX_STORE_BYTES = 2*1024*1024
MAX_CLIENTS = 64
POLICY = {'accept_operations','accept_accounts','pool','producer_slot','share_target'}
RELAY_FIELDS = POLICY | {'host','port','base_allowed'}


def _require(value, code='SOURCE_CHANGED'):
    if not value: raise ValueError('GG_PROTOCOL_HOST_'+code)


def _owned(controller,*,require_fresh=True):
    node = controller.node; owner = controller.owner
    _require(type(node) is OwnedProtocolNode and (node.role == 'VALIDATOR' and type(node.profile) is ValidatorProfile
        or node.role == 'REPLICA' and type(node.profile) is ObserverProfile
        and node.profile._body['schema'] in PUBLIC_SCHEMAS), 'FULL_NODE_REQUIRED')
    _require(type(owner) is NodeProfile and node.owner is owner and not owner._closed and not owner._failed
        and owner._db is not None and owner._lease is not None and not node.profile._closed
        and not node.profile._failed and node.profile._lease is not None and node.profile._db is not None
        and node._lease is not None and getattr(node,'_native_resource_attempt',None) is not None, 'OWNED_NODE_REQUIRED')
    signer=node.profile.native_signers()[1] if node.role=='VALIDATOR' else node.profile.native_node_signer()
    _require(node.profile.anchor() == node.anchor and node.node_key == signer.pubkey().hex())
    declared=node.profile.public_invite()['body']['owner_peer_key'] if node.role=='VALIDATOR' else node.profile._body['owner_key']
    _require(owner.descriptor()['public_keys'][0] == declared)
    if require_fresh:
        node.check_broadcast_ready()
        _fresh(controller,node)
    return node,owner


def _identity(node,owner):
    return hashlib.sha256(pack([node.anchor['genesis_hash'],owner.descriptor()['public_keys'][0],node.node_key])).hexdigest()


def _directory(node,owner):
    path = setup._path(str(connections.root()/'hosts'/_identity(node,owner)))
    path.mkdir(parents=True,exist_ok=True,mode=0o700);set_private_mode(path,0o700)
    return path


def _keys(values):
    _require(type(values) is list and len(values) <= MAX_CLIENTS
        and all(type(key) is str for key in values) and len(set(values)) == len(values),'CLIENT_LIMIT')
    for key in values: protocol.financial.account_address(key)
    return list(values)


def _relay(value,node=None,*,server_key=None):
    _require(type(value) is dict and set(value)-{'auto_forward'} == RELAY_FIELDS,'CONFIG')
    endpoint({'host':value['host'],'port':value['port'],'server_key':node.node_key if node is not None else server_key})
    if node is not None: _require(value['port'] != node.member['p2p_port'],'PORT_CONFLICT')
    _keys(value['base_allowed'])
    _require(type(value['accept_operations']) is bool and type(value['accept_accounts']) is bool
        and type(value['producer_slot']) is int and value['producer_slot'] in (0,1),'CONFIG')
    if 'auto_forward' in value:
        _require(type(value['auto_forward']) is bool and value['accept_accounts'],'CONFIG')
    _require(value['pool'] is None or type(value['pool']) is str,'CONFIG')
    if value['share_target'] is not None: protocol._hash(value['share_target'])
    return deepcopy(value)


def _validate_record(value,owner,*,check=lambda:None):
    check();_require(len(pack(value)) <= MAX_BYTES,'CONFIG_LIMIT')
    _require(type(value) is dict and set(value) == {'body','signature'},'CONFIG')
    body = value['body']
    fields = {'schema','genesis_hash','owner_key','server_key','generation','bootstrap','relay','approved','denied','route_intent'}
    registered=type(body) is dict and body.get('schema')==REGISTERED_SCHEMA
    _require(type(body) is dict and set(body) == fields|({'endpoint_card'} if registered else set())
        and body['schema'] in (SCHEMA,REGISTERED_SCHEMA)
        and body['owner_key'] == owner.descriptor()['public_keys'][0]
        and type(body['generation']) is int and 1 <= body['generation'] < 2**63
        and type(body['route_intent']) is bool,'CONFIG')
    protocol._signature(body['owner_key'],value['signature'],DOMAIN+pack(body))
    bundle = provisioning.validate_bootstrap(body['bootstrap'])
    _require(bundle['pin']['genesis_hash'] == body['genesis_hash'],'NETWORK')
    if registered:
        settings=registered_endpoint.validate(body['endpoint_card'],bundle['pin'])
        _require(settings['server_key']==body['server_key']
            and body['endpoint_card']['body']['owner_key']==body['owner_key']
            and settings['host']==body['relay']['host'] and settings['port']==body['relay']['port'],'CONFIG')
    else:
        _require(any(row['node_key'] == body['server_key'] and row['owner_peer_key'] == body['owner_key']
            for row in bundle['pin']['genesis']['protocol']['committee']['members']),'VALIDATOR_REQUIRED')
    _relay(body['relay'],server_key=body['server_key']);_keys(body['denied'])
    _require(type(body['approved']) is list and len(body['approved']) <= MAX_CLIENTS,'CLIENT_LIMIT')
    keys = []
    for card in body['approved']:
        check();client = setup._client_document(card,bundle['pin'])
        _require(client['role'] == 'LIGHT','LIGHT_REQUIRED');keys.append(client['node_key'])
    _keys(keys);_require(not set(keys)&set(body['denied']),'CONFIG')
    return value


def validate_stored_profile(profile,check=lambda:None):
    """Cold protected-state validation; public cache files grant nothing."""
    state = profile._meta.get(META)
    if state is None: return
    _require(type(state) is dict and set(state) == {'schema','records'} and state['schema'] == STORE_SCHEMA
        and type(state['records']) is dict and len(state['records']) <= 64
        and len(pack(state)) <= MAX_STORE_BYTES,'CONFIG_LIMIT')
    for key,value in state['records'].items():
        check();body = _validate_record(value,profile,check=check)['body']
        expected = hashlib.sha256(pack([body['genesis_hash'],body['owner_key'],body['server_key']])).hexdigest()
        _require(key == expected,'CONFIG')


def _read(node,owner):
    state = owner._meta.get(META)
    if state is None: return None
    _require(type(state) is dict and set(state) == {'schema','records'} and state['schema'] == STORE_SCHEMA
        and type(state['records']) is dict and len(state['records']) <= 64
        and len(pack(state)) <= MAX_STORE_BYTES,'CONFIG_LIMIT')
    value = state['records'].get(_identity(node,owner))
    if value is not None:
        _validate_record(value,owner)
        _require(value['body']['bootstrap']['pin'] == node.anchor and value['body']['server_key'] == node.node_key,'NETWORK')
    return deepcopy(value)


def _actual(controller,node):
    value = getattr(controller,'_relay_config',None)
    if value is None:
        _require(controller._relay is None,'RELAY_CONFIG_REQUIRED')
        return None
    return _relay(value,node)


def _desired(controller,node,record,args):
    actual = _actual(controller,node)
    stored = record['body'] if record is not None else None
    value = deepcopy((actual if controller._relay is not None else stored['relay'] if stored else actual) or {
        'host':node.member['host'],'port':51830,'base_allowed':[],
        'accept_operations':True,'accept_accounts':False,'pool':None,'producer_slot':0,'share_target':None})
    if stored and stored['route_intent']:
        value.update(host=stored['relay']['host'],port=stored['relay']['port'])
    for field in ('host','port'):
        if field in args: value[field] = args[field]
    return _relay(value,node)


def _bundle(controller,node,record,args):
    source = None
    if args.get('bootstrap_path') is not None:
        source = args['bootstrap_path'];value = setup.read_public(source)
    elif record is not None:
        value = record['body']['bootstrap']
    else:
        start = getattr(controller,'_operator_start_record',None)
        value = start.get('operator_bundle') if start is not None and start.get('node') is node else None
        if value is None:
            selected = getattr(controller,'_connection_selection',None)
            entries = connections.read_catalog()['connections'] if type(selected) is dict else []
            entry = next((e for e in entries if e['id'] == selected.get('connection_id')
                and e['owner_profile'] == controller.owner.name and e['bootstrap']['pin'] == node.anchor),None)
            value = entry['bootstrap'] if entry is not None else None
    _require(value is not None,'BOOTSTRAP_REQUIRED')
    value = provisioning.validate_bootstrap(value);_require(value['pin'] == node.anchor,'NETWORK')
    return deepcopy(value),source


def _ready(controller):
    relay = controller._relay
    return bool(not getattr(controller,'_host_relay_unavailable','') and relay is not None and controller._relay_session is not None
        and controller._codec_server is not None and relay.alive())


def _effective(base,approved,denied):
    values = list(dict.fromkeys([*base,*[c['body']['node_key'] for c in approved]]))
    result = [key for key in values if key not in denied]
    _keys(result)
    return result


def merge_allowed(controller,node,base):
    """Runtime relay-start hook; durable denials override old manual lists."""
    _keys(base)
    owner = controller.owner
    _require(type(owner) is NodeProfile and node.owner is owner,'OWNED_NODE_REQUIRED')
    with connections.locked(): record = _read(node,owner)
    body = record['body'] if record is not None else {'approved':[],'denied':[]}
    result = _effective(base,body['approved'],body['denied'])
    _require(bool(result),'NO_CLIENTS')
    return result


def clients(controller):
    node,owner = _owned(controller,require_fresh=False)
    with connections.locked(): record = _read(node,owner)
    config = _desired(controller,node,record,{})
    body = record['body'] if record is not None else {'approved':[],'denied':[]}
    cards = {c['body']['node_key']:c['body'] for c in body['approved']}
    rows = [{'id':key,'label':public_label(cards[key]) if key in cards else 'Configured client',
        'role':'LIGHT' if key in cards else 'EXISTING'}
        for key in _effective(config['base_allowed'],body['approved'],body['denied'])]
    resume_available = (record is not None and bool(rows) and not body['route_intent']
                        and _manual_relay(body['relay']) and _relay_inactive(controller))
    return {'clients':rows,'relay_ready':_ready(controller),'resume_available':resume_available,
        'server_host':config['host'],'server_port':config['port'],
        'relay_unavailable':getattr(controller,'_host_relay_unavailable','')}


def _manual_relay(config):
    return not config['accept_accounts'] or config.get('auto_forward') is False


def _relay_inactive(controller):
    return (controller._relay is None and controller._relay_session is None and controller._codec_server is None
            and controller._codec_pending_relay is None and controller._codec_relay_attempt is None)


def _start_relay(controller,config):
    if config['accept_accounts'] and controller.producer is None:
        controller.dispatch('protocol.producer_open',{})
    controller.dispatch('protocol.relay_start',{k:deepcopy(v) for k,v in config.items() if k != 'base_allowed'}
        | {'allowed_peer_keys':list(config['base_allowed'])})


def resume(controller):
    """Reopen the protected relay policy without a pairing or forwarding job."""
    node,owner = _owned(controller)
    with connections.locked(): record = _read(node,owner)
    _require(record is not None,'SAVED_RELAY_REQUIRED')
    body = record['body']
    _require(not body['route_intent'],'ROUTE_CONFIRMATION_REQUIRED')
    config = _relay(body['relay'],node)
    _require(_manual_relay(config),'RESUME_MANUAL_QUEUE_REQUIRED')
    _require(_effective(config['base_allowed'],body['approved'],body['denied']),'NO_CLIENTS')
    if _ready(controller):
        _require(config == _actual(controller,node),'RELAY_UNAVAILABLE')
    else:
        _require(_relay_inactive(controller),'RELAY_UNAVAILABLE')
        _start_relay(controller,config)
        _require(_ready(controller),'RELAY_UNAVAILABLE')
    return {'state':'HOST_RELAY_RESUMED','relay_ready':True}


def _busy(controller):
    now=time.monotonic()
    active_uploads=any(type(row) is not dict or type(row.get('updated')) not in (int,float)
        or now-row['updated']<=120 for row in controller._uploads.values())
    _require(not any(t.is_alive() for t in controller._transfers.values())
        and not (controller._mine_thread is not None and controller._mine_thread.is_alive())
        and not active_uploads and not controller._drains
        and not (controller._inbox is not None and controller._inbox.entries),'BUSY')
    relay = controller._relay
    if relay is not None:
        queue = getattr(relay,'_queue',None);_require(queue is not None,'BUSY')
        with queue.mutex: _require(queue.unfinished_tasks == 0,'BUSY')
    attempt = controller._codec_relay_attempt
    _require(controller._codec_pending_relay is None and (attempt is None or relay is not None
        and attempt.relay is relay and not attempt.constructing and not attempt.cancelled),'BUSY')


def _binding(controller,node,owner):
    return (node,node._node,owner,owner._db,owner._lease,node.profile,node.profile._db,node.profile._lease,
        node._lease,node._native_resource_attempt,getattr(controller,'_connection_generation',0))


def _same_binding(left,right):
    return all(a is b for a,b in zip(left[:4],right[:4])) and left[4] == right[4] and all(
        left[i] is right[i] for i in (5,6,9)) and left[7:9] == right[7:9] and left[10] == right[10]


def _tables(controller):
    if not hasattr(controller,'_host_reviews'): controller._host_reviews = {}
    rows = controller._host_reviews
    for key,row in tuple(rows.items()):
        if time.monotonic()-row['created'] > 120: rows.pop(key)
    return rows


def _queue_producer_key(node,owner,slot):
    keys = owner.descriptor()['public_keys']
    key = keys[slot+1]
    _,verified = node.selected_verification('registry',{'namespace':'producers','key':key})
    registration = _verified_registry_record(verified)['invite']['body']
    _require(registration['owner_peer_key'] == keys[0] and registration['node_key'] == node.node_key,
        'PAYMENT_QUEUE_PRODUCER')
    return key


def review(controller,args,*,remove=False):
    node,owner = _owned(controller,require_fresh=not remove);rows = _tables(controller);_require(len(rows)<2,'REVIEW_LIMIT')
    proof_only = args.get('proof_only',False)
    _require(type(proof_only) is bool and not (remove and 'proof_only' in args),'POLICY')
    queue_slot = args.get('payment_queue_slot')
    if 'payment_queue_slot' in args:
        _require(not remove and not proof_only and type(queue_slot) is int and queue_slot in (0,1),'POLICY')
        _require(node.anchor['genesis']['protocol']['environment'] == 'TESTNET','PAYMENT_QUEUE_NETWORK')
    if not remove:_busy(controller)
    with connections.locked(): record = _read(node,owner)
    config = _desired(controller,node,record,args);bundle,source = _bundle(controller,node,record,args)
    if remove and controller._relay is not None:
        # Revocation must not also activate an unrelated future invitation route.
        config=_actual(controller,node)
    body = record['body'] if record else {'approved':[],'denied':[]}
    if proof_only:
        # Policy belongs to the relay, so a new proof-only pairing cannot
        # downgrade access already granted to other clients on that relay.
        actual = _actual(controller,node)
        stored = body.get('relay')
        live_or_saved = [actual] if actual is not None else []
        if stored is not None and _effective(stored['base_allowed'],body['approved'],body['denied']):
            live_or_saved.append(stored)
        _require(not any(row['accept_operations'] or row['accept_accounts']
            or row['pool'] is not None or row['share_target'] is not None for row in live_or_saved),'PROOF_ONLY_CONFLICT')
        config.update(accept_operations=False,accept_accounts=False,pool=None,share_target=None)
        config.pop('auto_forward',None)
        config = _relay(config,node)
    if remove:
        key = args.get('client_id');protocol.financial.account_address(key)
        _require(key in _effective(config['base_allowed'],body['approved'],body['denied']),'CLIENT_REQUIRED')
        card = next((c for c in body['approved'] if c['body']['node_key'] == key),None)
        label = public_label(card['body']) if card else 'Configured client'
        role = 'LIGHT' if card else 'EXISTING'
    else:
        card = setup.read_public(args.get('client_card_path'),4096)
        client = setup._client_document(card,node.anchor);_require(client['role'] == 'LIGHT','LIGHT_REQUIRED')
        key = client['node_key'];label = public_label(client)
        role = 'LIGHT'
    approved = [c for c in body['approved'] if c['body']['node_key'] != key]
    denied = [k for k in body['denied'] if k != key]
    if remove: denied.append(key)
    else: approved.append(deepcopy(card))
    _require(len(approved)<=MAX_CLIENTS,'CLIENT_LIMIT');_keys(denied)
    allowed = _effective(config['base_allowed'],approved,denied)
    queue_key = None
    if queue_slot is not None:
        _require(allowed == [key],'PAYMENT_QUEUE_CONFLICT')
        # Permissions apply to the entire relay. Preserve every other client
        # and avoid moving an existing route or taking over a different queue.
        for prior in (_actual(controller,node),body.get('relay')):
            if prior is None:continue
            current = _effective(prior['base_allowed'],body['approved'],body['denied'])
            _require(not current or current == [key],'PAYMENT_QUEUE_CONFLICT')
            _require(prior['pool'] is None and prior['share_target'] is None
                and (not prior['accept_accounts'] or prior.get('auto_forward') is False
                    and prior['producer_slot'] == queue_slot),'PAYMENT_QUEUE_CONFLICT')
            _require(not current or (prior['host'],prior['port']) == (config['host'],config['port']),
                'PAYMENT_QUEUE_CONFLICT')
        config.update(accept_operations=False,accept_accounts=True,auto_forward=False,producer_slot=queue_slot)
        config = _relay(config,node)
        queue_key = _queue_producer_key(node,owner,queue_slot)
    identifier = secrets.token_hex(16)
    rows[identifier] = {'created':time.monotonic(),'binding':_binding(controller,node,owner),
        'record':pack(record),'actual':pack(getattr(controller,'_relay_config',None)),
        'settings':pack(node.settings),'start':getattr(controller,'_operator_start_record',None),
        'start_config':pack(getattr(controller,'_operator_start_record',None)['config'])
            if getattr(controller,'_operator_start_record',None) is not None else pack(None),
        'relay':controller._relay,'session':controller._relay_session,'config':config,'bundle':bundle,
        'bootstrap_path':source,'client_card_path':None if remove else args['client_card_path'],
        'card':deepcopy(card),'approved':approved,'denied':denied,'remove':remove,'label':label,'queue_key':queue_key}
    result = {'state':'HOST_PAIR_REVIEW','review_id':identifier,'label':label,'role':role,
        'mode':'REMOVE' if remove else 'ADD','relay_restart_required':controller._relay is not None,
        'wallet_creation_allowed':config['accept_operations'],'payments_allowed':config['accept_accounts'],
        'no_consensus_authority':True,'local_route_only':ipaddress.ip_address(config['host']).is_loopback,
        'server_host':config['host'],'server_port':config['port']}
    if queue_key is not None:
        result.update(deferred_payment_queue=True,producer_slot=queue_slot)
    return result


def policy_review(controller,changes,*,disable_only=False):
    """Review pool intake policy without changing admissions or the route."""
    _require(type(changes) is dict and 'pool' in changes
        and not set(changes)-{'pool','producer_slot','share_target'},'POLICY')
    stopping = changes['pool'] is None
    _require(type(disable_only) is bool and (not disable_only or stopping),'POLICY')
    if stopping:
        _require(changes.get('share_target') is None,'POLICY')
        disable_only = True
    node,owner = _owned(controller,require_fresh=not disable_only)
    rows = _tables(controller);_require(len(rows)<2,'REVIEW_LIMIT')
    if not disable_only:_busy(controller)
    with connections.locked(): record = _read(node,owner)
    config = _actual(controller,node) if controller._relay is not None else _desired(controller,node,record,{})
    body = record['body'] if record else {'approved':[],'denied':[],'route_intent':False}
    if body.get('route_intent') and controller._relay is not None:
        _require(all(config[k] == body['relay'][k] for k in ('host','port')),'ROUTE_INTENT_PENDING')
    config.update(deepcopy(changes));config = _relay(config,node)
    if not stopping:
        _require(config['pool'] in controller.pools,'POOL_REQUIRED')
        _require(controller.pools[config['pool']].trust == node.anchor,'NETWORK')
        _require(bool(_effective(config['base_allowed'],body['approved'],body['denied'])),'NO_CLIENTS')
    bundle,source = _bundle(controller,node,record,{})
    identifier = secrets.token_hex(16)
    rows[identifier] = {'created':time.monotonic(),'binding':_binding(controller,node,owner),
        'record':pack(record),'actual':pack(getattr(controller,'_relay_config',None)),
        'settings':pack(node.settings),'start':getattr(controller,'_operator_start_record',None),
        'start_config':pack(getattr(controller,'_operator_start_record',None)['config'])
            if getattr(controller,'_operator_start_record',None) is not None else pack(None),
        'relay':controller._relay,'session':controller._relay_session,'config':config,'bundle':bundle,
        'bootstrap_path':source,'client_card_path':None,'card':None,
        'approved':deepcopy(body['approved']),'denied':list(body['denied']),
        'remove':disable_only,'label':config['pool'] or 'Pool intake disabled',
        'policy_mode':True,'route_intent':body.get('route_intent',False)}
    return {'state':'HOST_POLICY_REVIEW','review_id':identifier,'pool':config['pool'],
        'producer_slot':config['producer_slot'],'share_target':config['share_target'],
        'relay_restart_required':controller._relay is not None,'pool_work_allowed':not stopping,
        'payments_allowed':config['accept_accounts'],'wallet_creation_allowed':config['accept_operations'],
        'admissions_unchanged':True,'route_unchanged':True,'no_consensus_authority':True}


def _replace(path,value):
    raw = pack(value);_require(len(raw)<=MAX_BYTES,'CONFIG_LIMIT')
    temporary = path.parent/('host-'+secrets.token_hex(12)+'.tmp')
    try:
        with os.fdopen(secure_open(temporary,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        atomic_replace(temporary,path);sync_directory(path.parent)
    finally:
        if temporary.exists(): temporary.unlink()


def _persist(node,owner,record,bundle,config,approved,denied,*,route_intent=False):
    body = {'schema':SCHEMA,'genesis_hash':node.anchor['genesis_hash'],
        'owner_key':owner.descriptor()['public_keys'][0],'server_key':node.node_key,
        'generation':1 if record is None else record['body']['generation']+1,
        'bootstrap':deepcopy(bundle),'relay':deepcopy(config),'approved':deepcopy(approved),
        'denied':list(denied),'route_intent':route_intent}
    if node.role=='REPLICA':
        prior=record['body'].get('endpoint_card') if record is not None else None
        body.update(schema=REGISTERED_SCHEMA,endpoint_card=registered_endpoint.issue(node,owner,
            {'host':config['host'],'port':config['port'],'server_key':node.node_key},prior=prior))
    _require(body['generation'] < 2**63,'CONFIG_LIMIT')
    identity,_ = owner.signers()
    value = {'body':body,'signature':identity.sign_message(DOMAIN+pack(body)).hex()}
    _validate_record(value,owner)
    state = deepcopy(owner._meta.get(META,{'schema':STORE_SCHEMA,'records':{}}))
    state['records'][_identity(node,owner)] = value
    _require(len(state['records']) <= 64 and len(pack(state)) <= MAX_STORE_BYTES,'CONFIG_LIMIT')
    def update():
        owner._meta[META] = state
        owner._put(META,state)
    owner._write(update)
    return value


def _share(node,owner,bundle,config,record):
    if node.role=='REPLICA':card=deepcopy(record['body']['endpoint_card'])
    else:
        key = node.profile.native_signers()[1]
        body = {'schema':'gg.protocol.relay-endpoint.v1','genesis_hash':node.anchor['genesis_hash'],
            'endpoint':endpoint({'host':config['host'],'port':config['port'],'server_key':node.node_key})}
        card = {'body':body,'signature':key.sign_message(setup.ENDPOINT_DOMAIN+pack(body)).hex()}
    setup._endpoint_document(card,bundle)
    directory = _directory(node,owner)
    _replace(directory/'host.json',record)  # Public cache only; never read for admission.
    _replace(directory/'bootstrap.json',bundle);_replace(directory/'endpoint.json',card)
    return {'bootstrap_path':str(directory/'bootstrap.json'),'endpoint_path':str(directory/'endpoint.json')}


def invite_export(controller,args):
    node,owner = _owned(controller)
    with connections.locked():
        record = _read(node,owner);config = _desired(controller,node,record,args)
        bundle,_ = _bundle(controller,node,record,args)
        body = record['body'] if record else {'approved':[],'denied':[]}
        saved = _persist(node,owner,record,bundle,config,body['approved'],body['denied'],route_intent=True)
        files = _share(node,owner,bundle,config,saved)
    return {'state':'INVITATION_EXPORTED',**files,'local_route_only':ipaddress.ip_address(config['host']).is_loopback,
        'listener_started':False,'no_consensus_authority':True}


def confirm(controller,args):
    rows = _tables(controller);request = rows.pop(args.get('review_id'),None)
    _require(request is not None,'REVIEW_REQUIRED')
    node,owner = _owned(controller,require_fresh=not request['remove'])
    _require(_same_binding(request['binding'],_binding(controller,node,owner)))
    _require(pack(getattr(controller,'_relay_config',None)) == request['actual']
        and controller._relay is request['relay'] and controller._relay_session is request['session'])
    start = getattr(controller,'_operator_start_record',None)
    _require(pack(node.settings) == request['settings'] and start is request['start']
        and pack(start['config'] if start is not None else None) == request['start_config'])
    if request['bootstrap_path'] is not None:
        _require(pack(setup.read_public(request['bootstrap_path'])) == pack(request['bundle']))
    if request['client_card_path'] is not None:
        _require(pack(setup.read_public(request['client_card_path'],4096)) == pack(request['card']))
    # A malicious client's busy queue must never veto its own revocation.
    # Existing relay-stop fences preserve already authorized financial work.
    if not request['remove']:_busy(controller)
    persist_started = False
    try:
        with connections.locked():
            record = _read(node,owner);_require(pack(record) == request['record'])
            if request.get('queue_key') is not None:
                slot = request['config']['producer_slot']
                _require(_queue_producer_key(node,owner,slot) == request['queue_key'],'PAYMENT_QUEUE_PRODUCER')
                controller.dispatch('protocol.producer_open',{})
                admission = controller.producer.payment_admission_status(request['queue_key'])
                _require(admission.get('ready') is True,'PAYMENT_QUEUE_PRODUCER_BUSY')
            persist_started = True
            saved = _persist(node,owner,record,request['bundle'],request['config'],request['approved'],request['denied'],
                route_intent=request.get('route_intent',False))
    except Exception as error:
        if persist_started:
            # The protected commit may be uncertain. Revoke the old relay
            # session conservatively; no new listener may follow this error.
            controller._host_relay_unavailable = controller._code(error)
            if controller._relay is not None:
                try: controller.dispatch('protocol.relay_stop',{})
                except Exception: pass
        raise
    policy_mode = request.get('policy_mode',False)
    state = 'HOST_POLICY_SAVED' if policy_mode else 'REMOVED' if request['remove'] else 'PAIRED'
    result = {'state':state,'mode':'POLICY' if policy_mode else 'REMOVE' if request['remove'] else 'ADD',
        'relay_ready':False,'no_consensus_authority':True,'configuration_saved':True}
    if policy_mode:
        result.update(pool=request['config']['pool'],pool_work_allowed=request['config']['pool'] is not None,
            admissions_unchanged=True,route_unchanged=True)
    try:
        if controller._relay is not None: controller.dispatch('protocol.relay_stop',{})
        # A failed/uncertain stop must never open a second relay.
        _require(controller._relay is None and controller._codec_server is None
            and controller._codec_pending_relay is None and controller._codec_relay_attempt is None,'RELAY_UNAVAILABLE')
        result.update(_share(node,owner,request['bundle'],request['config'],saved))
        allowed = _effective(request['config']['base_allowed'],request['approved'],request['denied'])
        if allowed:
            _start_relay(controller,request['config'])
        result['relay_ready'] = _ready(controller)
        _require(result['relay_ready'] or not allowed,'RELAY_UNAVAILABLE')
        controller._host_relay_unavailable = ''
    except Exception as error:
        controller._host_relay_unavailable = controller._code(error)
        result.update(state='PAIRING_RELAY_UNAVAILABLE',requested_state=state,
            relay_unavailable=controller._host_relay_unavailable)
    return result


def dispatch(controller,command,args):
    if command == 'protocol.host_clients': return clients(controller)
    if command == 'protocol.host_resume': return resume(controller)
    if command == 'protocol.host_invite_export': return invite_export(controller,args)
    if command == 'protocol.host_pair_review': return review(controller,args)
    if command == 'protocol.host_remove_review': return review(controller,args,remove=True)
    if command == 'protocol.host_policy_review': return policy_review(controller,args)
    identifier = args.get('review_id')
    _require(type(identifier) is str and re.fullmatch('[0-9a-f]{32}',identifier) is not None,'REVIEW_REQUIRED')
    if command in ('protocol.host_pair_confirm','protocol.host_policy_confirm'): return confirm(controller,args)
    if command in ('protocol.host_pair_cancel','protocol.host_policy_cancel'):
        _tables(controller).pop(identifier,None)
        return {'state':'CANCELLED','paired':False}
    raise ValueError('GG_PROTOCOL_COMMAND')
