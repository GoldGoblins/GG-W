"""Read-only, exact-address SDK preflight shared by CLI and Desktop.

EXISTS means a certified account exists under the active rules. The separate
registration flag describes the certified policy, never the owner's identity.
"""
import time

from backend.gg_account_address import parse_address, format_address
from backend.gg_protocol_work_window import certificate_time_ns


def check(controller, address, *, proof_path=None):
    raw = parse_address(address)
    node = controller._node()
    epoch = getattr(node, '_node', None)
    view = controller.snapshot()
    if view.get('node_ready') is not True or view.get('connection_state') != 'CONNECTED':
        raise ValueError('GG_PROTOCOL_RECIPIENT_UNVERIFIABLE')
    packet, verified = node.selected_verification('account', raw)
    height = int(verified['certificate_height'])
    if height != int(packet['signed_header']['commit']['height']):
        raise ValueError('GG_PROTOCOL_RECIPIENT_SOURCE_CHANGED')
    latest = controller.snapshot()
    if (controller.node is not node or getattr(node, '_node', None) is not epoch
            or controller._cancel.is_set() or not node.process_ready()):
        raise ValueError('GG_PROTOCOL_RECIPIENT_SOURCE_CHANGED')
    if latest.get('node_ready') is not True or latest.get('connection_state') != 'CONNECTED':
        raise ValueError('GG_PROTOCOL_RECIPIENT_UNVERIFIABLE')
    try:
        certified_at = certificate_time_ns(packet)
    except ValueError:
        raise ValueError('GG_PROTOCOL_RECIPIENT_UNVERIFIABLE') from None
    if abs(time.time_ns()-certified_at) > 5_000_000_000:
        raise ValueError('GG_PROTOCOL_RECIPIENT_UNVERIFIABLE')
    now = time.time()
    exists = verified['financial_account_exists']
    state=packet['state']
    plan=state['protocol'].get('upgrade')
    registration_active=bool(plan is not None and int(state['height'])>=int(plan['body']['activation_height']))
    result={'schema':'gg.protocol.recipient-check.v1', 'address':format_address(raw),
        'state':'EXISTS' if exists else 'ABSENT', 'exists':exists,
        'genesis_hash':node.anchor['genesis_hash'], 'node_key':node.node_key,
        'certificate_height':height, 'state_root':state['state_root'],
        'verified_at':now, 'expires_at':now+15,
        'scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_WALLET_OWNER_IDENTITY',
        'registration_protocol_active':registration_active, 'payment_authorized':False}
    if proof_path is not None:
        from backend.gg_protocol_setup import write_public
        result['proof_export']=write_public(proof_path, packet)
    return result
