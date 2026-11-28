"""First-device setup over existing signed bootstrap and client primitives.

This prepares an idle Light connection and a public client card. It creates no
genesis, wallet, listener, financial signature or automatic network activity.
The host still explicitly admits the new client identity.
"""
from copy import deepcopy
import ipaddress
import os
import re
import secrets
import time

from backend import gg_protocol_connections as connections,gg_protocol_setup as setup
from backend import gg_protocol_provisioning as provisioning
from backend.gg_node_store import pack
from backend.platform_files import atomic_replace,secure_open,set_private_mode,sync_directory

COMMANDS={
    'protocol.join_review':{'bootstrap_path','endpoint_path','label'},
    'protocol.join_confirm':{'review_id'},
    'protocol.join_cancel':{'review_id'},
}


def _require(value,code):
    if not value:raise ValueError('GG_PROTOCOL_JOIN_'+code)


def _idle(controller):
    _require(controller.node is None and not controller.active,'DISCONNECT_FIRST')


def _tables(controller):
    if not hasattr(controller,'_join_reviews'):controller._join_reviews={}
    rows=controller._join_reviews
    for key,row in tuple(rows.items()):
        if time.monotonic()-row['created']>120:rows.pop(key)
    return rows


def _label(value):
    _require(type(value) is str and 0<len(value)<=48 and len(value.encode('utf-8'))<=96
        and not any(ord(c)<32 or ord(c)==127 for c in value),'LABEL')
    return value


def _capacity():
    _require(len(connections.read_catalog()['connections'])<connections.MAX_CONNECTIONS,'CONNECTION_LIMIT')


def review(controller,args):
    _idle(controller);rows=_tables(controller);_require(len(rows)<2,'REVIEW_LIMIT')
    label=_label(args.get('label','DAGoblin TESTNET'))
    bundle=provisioning.validate_bootstrap(setup.read_public(args.get('bootstrap_path')))
    pin=bundle['pin']
    _require(pin['genesis']['protocol']['environment']=='TESTNET','TESTNET_REQUIRED')
    card=setup.read_public(args.get('endpoint_path'));route=setup._endpoint_document(card,bundle)
    _capacity()
    owner=controller.owner
    if owner is not None:
        state=owner._meta.get('protocol_producer')
        _require(state is None or state['anchor']==pin,'OWNER_NETWORK')
    identifier=secrets.token_hex(16)
    rows[identifier]={'created':time.monotonic(),'bundle':deepcopy(bundle),'card':deepcopy(card),
        'bootstrap_path':args['bootstrap_path'],'endpoint_path':args['endpoint_path'],'label':label,
        'owner':owner,'generation':getattr(controller,'_connection_generation',0)}
    return {'state':'JOIN_REVIEW','review_id':identifier,'label':label,'environment':'TESTNET','role':'LIGHT',
        'validator_count':len(pin['genesis']['validators']),'local_route_only':ipaddress.ip_address(route['host']).is_loopback,
        'wallet_created':False,'node_started':False,'private_keys_exported':False,'host_acceptance_required':True}


def _status(directory,value):
    temporary=directory/('status-'+secrets.token_hex(8)+'.tmp')
    try:
        with os.fdopen(secure_open(temporary,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as stream:
            stream.write(pack(value));stream.flush();os.fsync(stream.fileno())
        atomic_replace(temporary,directory/'status.json')
        sync_directory(directory)
    finally:
        if temporary.exists():temporary.unlink()


def confirm(controller,args):
    _idle(controller);rows=_tables(controller)
    request=rows.pop(args['review_id'],None);_require(request is not None,'REVIEW_REQUIRED')
    _require(controller.owner is request['owner'] and getattr(controller,'_connection_generation',0)==request['generation'],
        'SOURCE_CHANGED')
    _require(pack(setup.read_public(request['bootstrap_path']))==pack(request['bundle'])
        and pack(setup.read_public(request['endpoint_path']))==pack(request['card']),'SOURCE_CHANGED')
    _capacity()
    directory=connections.root()/'devices'
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    directory=setup._path(str(directory))
    set_private_mode(directory,0o700)
    suffix=secrets.token_hex(6);directory=directory/suffix;directory.mkdir(mode=0o700)
    set_private_mode(directory,0o700)
    label=request['label'];bundle=request['bundle'];pin=bundle['pin']
    owner_name=controller.owner.name if controller.owner is not None else 'Device_'+suffix
    client_name='Client_'+suffix
    status={'schema':'gg.protocol.device-setup.v1','state':'PREPARING','owner_profile':owner_name,
        'native_profile':client_name,'genesis_hash':pin['genesis_hash'],'role':'LIGHT',
        'wallet_created':False,'node_started':False,'private_keys_exported':False}
    _status(directory,status)
    try:
        setup.write_public(str(directory/'bootstrap.json'),bundle)
        setup.write_public(str(directory/'endpoint.json'),request['card'])
        if controller.owner is None:
            controller.dispatch('protocol.owner_create',{'profile':owner_name,'label':label,'host':'127.0.0.1',
                'port':49152+secrets.randbelow(16384),'allowed_cidr':'127.0.0.0/8'})
        status['state']='OWNER_READY';_status(directory,status)
        setup.dispatch(controller,'protocol.client_create',{'owner_profile':owner_name,'profile':client_name,
            'role':'LIGHT','bootstrap_path':str(directory/'bootstrap.json'),'label':label,
            'path':str(directory/'client-card.json')})
        status['state']='CLIENT_READY';_status(directory,status)
        # Already opened wallets for this exact chain can follow the new local
        # connection. Creating a new device never generates a wallet offline.
        names=[name for name,account in controller.accounts.items() if account.anchor()==pin]
        setup.write_public(str(directory/'options.json'),{'account_profiles':names})
        result=setup.dispatch(controller,'protocol.start_plan',{'owner_profile':owner_name,'profile':client_name,
            'role':'LIGHT','bootstrap_path':str(directory/'bootstrap.json'),'endpoint_path':str(directory/'endpoint.json'),
            'options_path':str(directory/'options.json'),'output_dir':str(directory/'start'),'remember':False})
        config=setup.read_public(result['path'],16384)
        identity=connections.remember(config,bundle,request['card'],label)
        status.update(state='PREPARED',connection=identity);_status(directory,status)
        return {'state':'PREPARED','connection':identity,'role':'LIGHT','node_started':False,'wallet_created':False,
            'private_keys_exported':False,'host_acceptance_required':True,'client_card_path':str(directory/'client-card.json')}
    except Exception:
        # Protected keys and the public setup record survive partial failure.
        # Nothing is deleted or silently regenerated by an automatic retry.
        status['state']='INCOMPLETE'
        try:_status(directory,status)
        except (OSError,ValueError):pass
        raise


def dispatch(controller,command,args):
    if command=='protocol.join_review':return review(controller,args)
    identifier=args.get('review_id')
    _require(type(identifier) is str and re.fullmatch('[0-9a-f]{32}',identifier) is not None,'REVIEW_REQUIRED')
    if command=='protocol.join_cancel':
        _tables(controller).pop(identifier,None)
        return {'state':'CANCELLED','node_started':False,'wallet_created':False}
    if command=='protocol.join_confirm':return confirm(controller,args)
    raise ValueError('GG_PROTOCOL_COMMAND')
