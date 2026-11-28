"""Public upgrade ceremony above existing protected roles and operations.

Drafts and collected intents grant no activation. Readiness measures the local
verified build binding and is an operator attestation, not remote measurement.
Only explicit signing commands call the existing protected signing helpers.
"""
from copy import deepcopy

from backend import gg_protocol_upgrade as upgrade
from backend import gg_protocol_setup as setup
from backend.gg_node_store import pack
from backend.gg_protocol_payments import _fresh

COMMANDS={
    'protocol.upgrade_draft':{'activation_height','expires_height','wallet_registration','source_commitment','rule_schema','supply_expansion','path'},
    'protocol.upgrade_review':{'intent_path'},
    'protocol.upgrade_readiness':{'profile','intent_path','path'},
    'protocol.upgrade_ballot':{'profile','intent_path','path'},
    'protocol.upgrade_collect':{'intent_paths','path'},
}
PROOF_COMMANDS=frozenset(COMMANDS)
SIGNING_COMMANDS=frozenset({'protocol.upgrade_readiness','protocol.upgrade_ballot'})
MAX_INPUTS=64


def unlocked(controller,command,args):
    if command not in SIGNING_COMMANDS:return True
    profile=controller.validators.get(args.get('profile'));owner=controller.owner
    if profile is None or owner is None:return False
    if profile.public_invite()['body']['owner_peer_key']!=owner.descriptor()['public_keys'][0]:return False
    reference=profile.account_reference()
    return reference is None or reference['profile'] in controller.accounts


def _output(args):
    if 'path' not in args:raise ValueError('GG_PROTOCOL_UPGRADE_OUTPUT_REQUIRED')
    target=setup._path(args['path'])
    if target.exists():raise ValueError('GG_PROTOCOL_PUBLIC_FILE_EXISTS')
    if not target.parent.is_dir():raise ValueError('GG_PROTOCOL_PUBLIC_FILE_PARENT')
    return str(target)


def _context(controller):
    node=controller._node();epoch=node._node;core=_fresh(controller,node)
    if controller.node is not node or node._node is not epoch or controller._cancel.is_set():
        raise ValueError('GG_PROTOCOL_UPGRADE_SOURCE_CHANGED')
    return node,core


def _summary(intent,packet,trust,root,source):
    """Summarize an intent already verified against this certified context."""
    change=intent['upgrade'];committee=packet['state']['protocol']['committee']['members']
    powers={row['validator_key']:int(row['power']) for row in committee}
    ballots={row['validator_key'] for row in change['ballots']}
    consents={row['validator_key'] for row in change['consents']}
    approved=sum(powers[key] for key in ballots);total=sum(powers.values())
    required=(2*total)//3+1
    approved_ready=sum(powers[key] for key in ballots & consents)
    quorum=approved*3>total*2;readiness=ballots==consents
    result={'schema':'gg.protocol.upgrade-review.v1','proposal_root':root,'genesis_hash':trust['genesis_hash'],
        'source_commitment':change['body']['source_commitment'],
        'installed_source_matches':source==change['body']['source_commitment'],
        'certified_height':packet['state']['height'],'activation_height':change['body']['activation_height'],
        'expires_height':change['body']['expires_height'],'wallet_registration':deepcopy(change['body']['wallet_registration']),
        'approved_power':str(approved),'committee_power':str(total),'ballot_count':len(ballots),
        'quorum_required_power':str(required),'approved_ready_power':str(approved_ready),
        'missing_approved_power':str(max(0,required-approved)),
        'missing_ready_power':str(max(0,required-approved_ready)),
        'readiness_count':len(consents),'quorum_verified':quorum,'readiness_complete':readiness,
        'submission_ready':quorum and readiness,'activated':False,'operation_executed_asserted':False,
        'readiness_scope':'LOCAL_VERIFIED_BUILD_BINDING_AND_OPERATOR_ATTESTATION_NOT_REMOTE_CODE_MEASUREMENT'}
    if change['body'].get('schema')==upgrade.RULE_BODY_SCHEMA:
        result.update({key:deepcopy(change['body'][key]) for key in ('from_version','next_version','rule_schema',
            'previous_upgrade_root','previous_receipt_key')})
        if 'supply_expansion' in change['body']:result['supply_expansion']=deepcopy(change['body']['supply_expansion'])
    return result


def merge_upgrade_intents(intents,packet,trust,*,binary=None,stamp=None):
    """Union public signatures without changing a proposal or inventing votes."""
    if type(intents) is not list or not 1<=len(intents)<=MAX_INPUTS:
        raise ValueError('GG_PROTOCOL_UPGRADE_INPUT_LIMIT')
    body=None;rows={'ballots':{},'consents':{}}
    for intent in intents:
        if type(intent) is not dict or set(intent)!={'upgrade'}:raise ValueError('GG_PROTOCOL_UPGRADE_INTENT')
        change=intent['upgrade'];upgrade.validate_upgrade_intent(change,trust)
        if body is None:body=deepcopy(change['body'])
        elif pack(body)!=pack(change['body']):raise ValueError('GG_PROTOCOL_UPGRADE_PROPOSAL_MISMATCH')
        for kind in rows:
            for row in change[kind]:
                key=row['validator_key'];previous=rows[kind].get(key)
                if previous is not None and previous!=row:raise ValueError('GG_PROTOCOL_UPGRADE_SIGNATURE_CONFLICT')
                rows[kind][key]=deepcopy(row)
    merged={'upgrade':{'body':body,**{kind:[values[key] for key in sorted(values)] for kind,values in rows.items()}}}
    upgrade.verify_upgrade_intent(merged,packet,trust,require_quorum=False,binary=binary,stamp=stamp)
    return merged


def dispatch(controller,command,args):
    if command not in COMMANDS or type(args) is not dict or set(args)-COMMANDS[command]:
        raise ValueError('GG_PROTOCOL_COMMAND')
    required={'protocol.upgrade_draft':{'activation_height','expires_height','wallet_registration','path'},
        'protocol.upgrade_review':{'intent_path'},
        'protocol.upgrade_readiness':{'profile','intent_path','path'},
        'protocol.upgrade_ballot':{'profile','intent_path','path'},
        'protocol.upgrade_collect':{'intent_paths','path'}}
    if not required[command]<=set(args):raise ValueError('GG_PROTOCOL_UPGRADE_ARGUMENTS')
    output=None if command=='protocol.upgrade_review' else _output(args)
    node,core=_context(controller);trust=node.anchor
    if command=='protocol.upgrade_draft':
        source=upgrade.verified_source_commitment(binary=node.binary,stamp=node._stamp)
        if 'source_commitment' in args and args['source_commitment']!=source:
            raise ValueError('GG_PROTOCOL_UPGRADE_SOURCE_MISMATCH')
        intent=upgrade.make_upgrade_intent(core,trust,source_commitment=source,
            activation_height=args['activation_height'],expires_height=args['expires_height'],
            wallet_registration=args['wallet_registration'],rule_schema=args.get('rule_schema',upgrade.POLICY_SCHEMA),
            supply_expansion=args.get('supply_expansion'),binary=node.binary,stamp=node._stamp)
    elif command=='protocol.upgrade_collect':
        paths=args['intent_paths']
        if type(paths) is not list or not 1<=len(paths)<=MAX_INPUTS:raise ValueError('GG_PROTOCOL_UPGRADE_INPUT_LIMIT')
        intent=merge_upgrade_intents([setup.read_public(path,128*1024) for path in paths],core,trust,
            binary=node.binary,stamp=node._stamp)
        source=upgrade.verified_source_commitment(binary=node.binary,stamp=node._stamp)
    else:
        intent=setup.read_public(args['intent_path'],128*1024)
        if command in SIGNING_COMMANDS:
            profile=controller.validators.get(args['profile'])
            if profile is None:raise ValueError('GG_PROTOCOL_PROFILE_OPEN_REQUIRED')
            if profile.anchor()!=trust:raise ValueError('GG_VALIDATOR_NETWORK_ALREADY_BOUND')
            governance=controller._governance_account(profile)
            if governance is not None:governance.bind(trust)
            signer=upgrade.sign_upgrade_readiness if command=='protocol.upgrade_readiness' else upgrade.sign_upgrade_ballot
            signed=signer(profile,controller._owned(),governance,intent,core,trust,binary=node.binary,stamp=node._stamp)
            kind='consents' if command=='protocol.upgrade_readiness' else 'ballots'
            prior={row['validator_key']:row for row in intent['upgrade'][kind]};key=signed['validator_key']
            if key in prior and prior[key]!=signed:raise ValueError('GG_PROTOCOL_UPGRADE_SIGNATURE_CONFLICT')
            prior[key]=signed;intent=deepcopy(intent);intent['upgrade'][kind]=[prior[key] for key in sorted(prior)]
        else:
            upgrade.verify_upgrade_intent(intent,core,trust,require_quorum=False,binary=node.binary,stamp=node._stamp)
        source=upgrade.verified_source_commitment(binary=node.binary,stamp=node._stamp)
    root=upgrade.validate_upgrade_intent(intent['upgrade'],trust)
    view=_summary(intent,core,trust,root,source)
    if output is None:return {'state':'UPGRADE_REVIEW',**view}
    exported=setup.write_public(output,intent)
    return {'state':'PUBLIC_UPGRADE_INTENT_EXPORTED',**view,'export':exported,'intent':intent,
        'private_keys_exported':False,'next_step':'protocol.operation_review' if view['submission_ready'] else 'COLLECT_EXPLICIT_CURRENT_MEMBER_SIGNATURES'}
