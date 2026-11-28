"""Certified registered-producer identities for ordinary full-node relays.

The certificate authenticates a transport identity against the existing pin.
It grants no voting role and never substitutes for live SDK state verification.
"""
import base64
from copy import deepcopy

from backend import gg_financial_protocol as protocol
from backend.gg_node_store import pack,unpack
from backend.gg_protocol_transport import endpoint

SCHEMA='gg.protocol.registered-relay-endpoint.v1'
DOMAIN=b'GG-PROTOCOL-REGISTERED-RELAY-ENDPOINT-v1\0'
MAX_BYTES=300*1024
FIELDS={'schema','genesis_hash','endpoint','producer_key','owner_key','certificate'}


def _registered(packet,pin,producer_key,server_key,owner_key,*,binary=None,stamp=None,allow_other_node=False):
    result=protocol.verify_selected(packet,pin,registry={'namespace':'producers','key':producer_key},binary=binary,stamp=stamp)
    if result.get('financial_registry_exists') is not True:return False
    record=unpack(base64.b64decode(result['financial_registry_value'],validate=True))
    invite=record['invite']['body']
    if invite['producer_key']!=producer_key:
        raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_IDENTITY')
    if invite['node_key']!=server_key or invite['owner_peer_key']!=owner_key:
        if allow_other_node:return False
        raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_IDENTITY')
    return True


def validate(value,pin,*,binary=None,stamp=None):
    if (type(value) is not dict or set(value)!={'body','node_signature','owner_signature'}
            or len(pack(value))>MAX_BYTES):raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_CARD')
    body=value['body']
    if (type(body) is not dict or set(body)!=FIELDS or body['schema']!=SCHEMA
            or body['genesis_hash']!=pin['genesis_hash']):raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_CARD')
    settings=endpoint(body['endpoint'])
    protocol._hash(body['producer_key']);protocol._hash(body['owner_key'])
    if not _registered(body['certificate'],pin,body['producer_key'],settings['server_key'],body['owner_key'],binary=binary,stamp=stamp):
        raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_PRODUCER_REQUIRED')
    message=DOMAIN+pack(body)
    protocol._signature(settings['server_key'],value['node_signature'],message)
    protocol._signature(body['owner_key'],value['owner_signature'],message)
    return settings


def issue(node,owner,settings,*,prior=None):
    settings=endpoint(settings);identity=owner.signers()[0]
    key=node.profile.native_node_signer()
    if (settings['server_key']!=node.node_key or key.pubkey().hex()!=node.node_key
            or node.owner is not owner or node.profile._body['owner_key']!=identity.pubkey().hex()):
        raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_IDENTITY')
    if prior is not None:
        previous=validate(prior,node.anchor,binary=node.binary,stamp=node._stamp)
        if previous['server_key']!=node.node_key or prior['body']['owner_key']!=identity.pubkey().hex():
            raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_IDENTITY')
        producer_key=prior['body']['producer_key'];certificate=deepcopy(prior['body']['certificate'])
    else:
        certificate=None;producer_key=None
        for candidate in owner.descriptor()['public_keys'][1:]:
            packet=node.selected_proof('registry',{'namespace':'producers','key':candidate})
            if _registered(packet,node.anchor,candidate,node.node_key,identity.pubkey().hex(),binary=node.binary,stamp=node._stamp,allow_other_node=True):
                producer_key=candidate;certificate=packet;break
        if certificate is None:raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_PRODUCER_REQUIRED')
    body={'schema':SCHEMA,'genesis_hash':node.anchor['genesis_hash'],'endpoint':settings,
        'producer_key':producer_key,'owner_key':identity.pubkey().hex(),'certificate':deepcopy(certificate)}
    message=DOMAIN+pack(body)
    card={'body':body,'node_signature':key.sign_message(message).hex(),'owner_signature':identity.sign_message(message).hex()}
    if len(pack(card))>MAX_BYTES:raise ValueError('GG_PROTOCOL_RELAY_REGISTERED_CARD_LIMIT')
    return card
