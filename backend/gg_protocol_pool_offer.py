"""Read-only signed pool terms and reviewed assignment bindings.

These terms are an operator promise, not trustless payout enforcement. No
book events, accounts, jobs, nonces, or actors are created by inspection.
"""
import base64
from copy import deepcopy
import hashlib
import re
import time

from backend import gg_financial_protocol as protocol, gg_financial_dag as financial
from backend.gg_account_address import format_address
from backend.gg_financial_account import AccountProfile
from backend.gg_node_store import pack, unpack
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_protocol_work_window import certificate_time_ns

DOMAIN = b'GG-PROTOCOL-POOL-OFFER-v1\0'
SCHEMA = 'gg.protocol.pool-offer.v1'
BINDING = 'gg.protocol.pool-offer-assignment.v1'
CONFIG_FIELDS = {'commission_bps', 'control_key', 'genesis_hash', 'operator', 'reward_account', 'schema'}


def expected_hash(value):
    if type(value) is not str or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError('GG_POOL_EXPECTED_OFFER')
    return value


def _body(body, anchor):
    if (type(body) is not dict or set(body) != {'pool_name', 'config', 'producer_key', 'server_key', 'schema'}
            or len(pack(body)) > 4096 or body['schema'] != SCHEMA
            or type(body['pool_name']) is not str or re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', body['pool_name']) is None):
        raise ValueError('GG_POOL_OFFER_BODY')
    config = body['config']
    if (type(config) is not dict or set(config) != CONFIG_FIELDS or config['schema'] != 'gg.financial.pool-config.v1'
            or config['genesis_hash'] != anchor['genesis_hash'] or type(config['commission_bps']) is not int
            or not 0 <= config['commission_bps'] <= 10000):
        raise ValueError('GG_POOL_OFFER_CONFIG')
    for key in ('control_key', 'operator', 'reward_account'):
        financial.account_address(config[key])
    for key in ('producer_key', 'server_key'):
        financial.account_address(body[key])
    if {config['operator'], config['reward_account']} & financial.reserved_account_keys(anchor['genesis']):
        raise ValueError('GG_POOL_ACCOUNT_ROLE_COLLISION')
    return body


def offer_hash(offer):
    return hashlib.sha256(DOMAIN + b'TERMS\0' + pack(offer['body'])).hexdigest()


def issue(book, name, producer_key, server_key):
    with book._lock:
        book._check()
        body = _body({'pool_name': name, 'config': deepcopy(book.config), 'producer_key': producer_key,
                      'server_key': server_key, 'schema': SCHEMA}, book.trust)
        return {'body': body, 'signature': book._key.sign_message(DOMAIN + b'TERMS\0' + pack(body)).hex()}


def _fresh(packet):
    try:
        certified_at = certificate_time_ns(packet)
    except ValueError:
        raise ValueError('GG_POOL_NETWORK_UNVERIFIED') from None
    if abs(time.time_ns() - certified_at) > 5_000_000_000:
        raise ValueError('GG_POOL_NETWORK_UNVERIFIED')


def verify(offer, packet, node):
    if type(offer) is not dict or set(offer) != {'body', 'signature'} or len(pack(offer)) > 4608:
        raise ValueError('GG_POOL_OFFER_SIGNATURE')
    body = _body(offer['body'], node.anchor)
    key = body['producer_key']
    selected = protocol.verify_selected(packet, node.anchor, registry={'namespace': 'producers', 'key': key}, binary=node.binary, stamp=node._stamp)
    if selected.get('financial_registry_exists') is not True:
        raise ValueError('GG_POOL_PROVIDER_CREATOR_IDENTITY')
    record = unpack(base64.b64decode(selected['financial_registry_value'], validate=True))
    invite = record['invite']['body']
    if (invite['producer_key'] != key or invite['node_key'] != node.endpoint['server_key']
            or body['server_key'] != node.endpoint['server_key'] or invite['owner_peer_key'] != body['config']['control_key']
            or invite['reward_account'] != body['config']['reward_account']):
        raise ValueError('GG_POOL_PROVIDER_CREATOR_IDENTITY')
    protocol._signature(invite['owner_peer_key'], offer['signature'], DOMAIN + b'TERMS\0' + pack(body))
    _fresh(packet)
    return deepcopy(body)


def require_expected(offer, value):
    if offer_hash(offer) != expected_hash(value):
        raise ValueError('GG_POOL_OFFER_CHANGED')


def bind(book, assignment, offer):
    with book._lock:
        book._check()
        body = {'schema': BINDING, 'assignment': expected_hash(assignment), 'offer_hash': offer_hash(offer)}
        return {'body': body, 'signature': book._key.sign_message(DOMAIN + b'ASSIGNMENT\0' + pack(body)).hex()}


def verify_binding(value, assignment, offer):
    if (type(value) is not dict or set(value) != {'body', 'signature'} or len(pack(value)) > 1024
            or value['body'] != {'schema': BINDING, 'assignment': assignment, 'offer_hash': offer_hash(offer)}):
        raise ValueError('GG_POOL_OFFER_ASSIGNMENT')
    protocol._signature(offer['body']['config']['control_key'], value['signature'], DOMAIN + b'ASSIGNMENT\0' + pack(value['body']))


def inspect(controller, account_profile):
    node = controller._node()
    if type(node) is not LightProtocolNode:
        raise ValueError('GG_PROTOCOL_LIGHT_WORKER_REQUIRED')
    if type(account_profile) is not str:
        raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_OPEN_REQUIRED')
    account = controller.accounts.get(account_profile)
    if type(account) is not AccountProfile:
        raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_OPEN_REQUIRED')
    with account._lock:
        account._check()
    if account.anchor() != node.anchor:
        raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
    core = node.certified_state()
    packet = node.selected_proof('account', account.public_address(), packet=core)
    membership = financial.verify_account(packet, node.anchor, account.public_address(), binary=node.binary, stamp=node._stamp)
    if membership.get('financial_account_exists') is not True:
        raise ValueError('GG_POOL_ACCOUNT_ABSENT')
    _fresh(core); _fresh(packet)
    response = node._call({'method': 'pool_info'})
    if type(response) is not dict or set(response) != {'offer', 'certificate'}:
        raise ValueError('GG_POOL_OFFER_RESPONSE')
    body = verify(response['offer'], response['certificate'], node)
    if controller.node is not node or controller.accounts.get(account_profile) is not account or controller._cancel.is_set() or not node.process_ready():
        raise ValueError('GG_POOL_SOURCE_CHANGED')
    config = body['config']
    return {'schema': 'gg.protocol.pool-info.v1', 'state': 'POOL_INFO_VERIFIED', 'pool_name': body['pool_name'],
            'commission_bps': config['commission_bps'], 'operator_address': format_address(config['operator']),
            'reward_address': format_address(config['reward_account']), 'payout_address': format_address(account.public_address()),
            'payout_account': account.public_address(), 'offer_hash': offer_hash(response['offer']),
            'producer_key': body['producer_key'], 'server_key': body['server_key'], 'reviewed_terms': True,
            'terms_enforcement': 'SIGNED_OPERATOR_PROMISE', 'money_created_asserted': False, 'payments_executed_asserted': False}
