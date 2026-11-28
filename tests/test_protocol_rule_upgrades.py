"""Successive known-rule clients and protected journals, with explicit SDK seams.

These fixtures certify no native transition. The native batch separately owns
real execution/replay/registry checks. Public roots below are independent
cross-language golden vectors; disposable profiles retain real signatures.
"""
import base64
from copy import deepcopy
import hashlib
import unittest
from unittest.mock import patch

from backend import gg_consensus_profile as validators, gg_financial_economy as economy
from backend import gg_financial_protocol as protocol, gg_protocol_operations as operations
from backend import gg_protocol_upgrade as upgrade, gg_protocol_governance as governance
from backend import gg_protocol_participation as participation
from backend.gg_node_store import pack
from tests.test_financial_account import policy_packet
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests import test_participation_acceptance as participation_fixture


def wallet_policy(*,maximum='8',heights='64',target='f'):
    return {'schema':upgrade.POLICY_SCHEMA,'work_target':target*64,
        'max_work_heights':heights,'max_registrations_per_block':maximum}


def set_height(core,height):
    core['state']['height']=height
    core['state']['state_root']=hashlib.sha256(str(height).encode()).hexdigest()
    core['signed_header']['header']['height']=str(height+1)


def install_legacy(core,pin):
    body={'schema':upgrade.BODY_SCHEMA,'genesis_hash':pin['genesis_hash'],
        'from_committee_root':economy.committee_root(core['state']['protocol']['committee'],pin['genesis_hash']),
        'from_version':'7','next_version':'8','source_commitment':'a'*64,'activation_height':'15','expires_height':'80',
        'wallet_registration':wallet_policy()}
    core['state']['protocol']['upgrade']={'schema':upgrade.STATE_SCHEMA,'body':body,
        'proposal_root':upgrade.validate_upgrade_body(body,pin),'decided_height':'10',
        'registration_height':'0','registrations':'0','wallet_work_anchor':{'height':'10','root':'c'*64},
        'previous_work_anchor':{'height':'5','root':'b'*64}}


def pending_cursor(core,intent,receipt_key,*,decided=None):
    public=core['state']['protocol'];legacy=public['upgrade']
    body=deepcopy(intent['upgrade']['body'])
    height=core['state']['height']+1 if decided is None else decided
    cursor=deepcopy(public.get('rule_upgrades')) if public.get('rule_upgrades') is not None else {
        'schema':upgrade.RULE_STATE_SCHEMA,'version':'8','active_root':legacy['proposal_root'],
        'active_receipt_key':upgrade.ZERO,'head_root':legacy['proposal_root'],'head_receipt_key':upgrade.ZERO,
        **{k:deepcopy(legacy[k]) for k in ('wallet_work_anchor','previous_work_anchor','registration_height','registrations')},
        'wallet_registration':deepcopy(legacy['body']['wallet_registration'])}
    decision={'schema':upgrade.DECISION_SCHEMA,'body':body,'decided_height':str(height),
        'proposal_root':hashlib.sha256(upgrade.RULE_ROOT_DOMAIN+pack(body)).hexdigest()}
    cursor.update(head_root=decision['proposal_root'],head_receipt_key=receipt_key,
        pending={'decision':decision,'receipt_key':receipt_key})
    public['rule_upgrades']=cursor;set_height(core,height)
    return decision


def activate_cursor(core):
    public=core['state']['protocol'];cursor=public['rule_upgrades'];body=cursor['pending']['decision']['body']
    height=int(body['activation_height'])
    cursor.update(version=body['next_version'],active_root=cursor['head_root'],active_receipt_key=cursor['head_receipt_key'])
    if body['rule_schema']==upgrade.HOLDER_FEE_SCHEMA:
        cursor['holder_fees_receipt']=cursor['active_receipt_key']
        public['holder_fees']={}
    elif body['rule_schema']==upgrade.PRODUCER_WORK_OVERLAP_SCHEMA:
        cursor['producer_work_receipt']=cursor['active_receipt_key']
    elif body['rule_schema']==upgrade.SUPPLY_EXPANSION_SCHEMA:
        cursor.update(supply_expansion_receipt=cursor['active_receipt_key'],max_supply_atomic=body['supply_expansion']['max_supply_atomic'])
    else:
        cursor.update(wallet_registration=deepcopy(body['wallet_registration']),registration_height='0',registrations='0',
            wallet_work_anchor={'height':str(height-1),'root':hashlib.sha256(('anchor'+str(height-1)).encode()).hexdigest()})
        cursor.pop('previous_work_anchor',None)
    cursor.pop('pending');set_height(core,height)


class RuleUpgradeClientTests(unittest.TestCase):
    def setUp(self):
        self.pin=public_protocol_pin();self.sender=public_key(50)
        self.core=policy_packet(self.pin,self.sender.pubkey().hex(),height=20,balance=10**12)
        self.core['state']['protocol']={'committee':deepcopy(self.pin['genesis']['protocol']['committee']),
            'pending_committee':None,'upgrade':None,'economics':{'next_epoch':'1'},
            'work_anchor_height':'10','work_anchor_root':'c'*64}
        install_legacy(self.core,self.pin)
        mock=patch.object(protocol,'verify_selected',return_value={'verified':True})
        self.sdk=mock.start();self.addCleanup(mock.stop)

    def draft(self,*,activation='40',expires='80',maximum='2',heights='48',target='e',rule_schema=upgrade.POLICY_SCHEMA):
        return upgrade.make_upgrade_intent(self.core,self.pin,source_commitment='a'*64,
            activation_height=activation,expires_height=expires,
            wallet_registration=wallet_policy(maximum=maximum,heights=heights,target=target),rule_schema=rule_schema)

    def sign(self,intent,keys,*,readiness=False,legacy_domain=False):
        value=deepcopy(intent);root=operations.intent_root(value,self.pin)
        known={public_key(i).pubkey().hex():public_key(i) for i in range(200,216)}
        domain=upgrade.signature_domains(value['upgrade']['body'])[1 if readiness else 0]
        if legacy_domain:domain=upgrade.READY_DOMAIN if readiness else upgrade.BALLOT_DOMAIN
        rows=[]
        for member in self.core['state']['protocol']['committee']['members']:
            if member['validator_key'] not in keys:continue
            message=domain+root.encode()+b'\0'+member['validator_key'].encode();row={'validator_key':member['validator_key']}
            if readiness:
                for role,field in (('account','account_key'),('node','node_key'),('owner','owner_peer_key'),('validator','validator_key')):
                    row[role+'_signature']=known[member[field]].sign_message(message).hex()
            else:row['signature']=known[member['account_key']].sign_message(message).hex()
            rows.append(row)
        value['upgrade']['consents' if readiness else 'ballots']=rows
        return value

    def test_public_golden_bodies_domains_and_unchanged_legacy_root(self):
        trust={'genesis_hash':'1'*64,'genesis':{'protocol':{'environment':'TESTNET','max_work_heights':'64'}}}
        first={'schema':'gg.financial.protocol-upgrade.v2','genesis_hash':'1'*64,'from_committee_root':'2'*64,
            'source_commitment':'3'*64,'activation_height':'40','expires_height':'80','from_version':'8','next_version':'9',
            'previous_upgrade_root':'4'*64,'previous_receipt_key':'0'*64,'rule_schema':'gg.financial.wallet-policy.v1',
            'wallet_registration':wallet_policy()}
        root='2727001e40ea35cdcca111986dd49d493f3e331d2a4ec626bb9b1d47fc0bb187'
        second={**deepcopy(first),'activation_height':'60','expires_height':'100','from_version':'9','next_version':'10',
            'previous_upgrade_root':root,'previous_receipt_key':'e1e9d2274373d733ea64e4e819ddc92b786405ac18549a8faced439e56aea7cb'}
        self.assertEqual(upgrade.validate_upgrade_body(first,trust),root)
        self.assertEqual(upgrade.validate_upgrade_body(second,trust),'fa161ad8ec1e4a5bc4009eceb98803ed0ae6e8fe0e4a8dc4595cf20874506375')
        ballot,ready=upgrade.signature_domains(first)
        self.assertEqual(ballot.hex(),'47472d46494e414e4349414c2d555047524144452d42414c4c4f542d763200')
        self.assertEqual(ready.hex(),'47472d46494e414e4349414c2d555047524144452d52454144592d763200')
        legacy={k:v for k,v in first.items() if k not in ('previous_upgrade_root','previous_receipt_key','rule_schema')}
        legacy.update(schema=upgrade.BODY_SCHEMA,from_version='7',next_version='8')
        self.assertEqual(upgrade.validate_upgrade_body(legacy,trust),'3daa0deefef9de395044186a5a3e5111bb905502c0a8ef86812473c22779510a')
        for name in ('previous_upgrade_root','previous_receipt_key','rule_schema'):
            for value in ('',None):
                with self.subTest(name=name,value=value),self.assertRaises(ValueError):
                    upgrade.validate_upgrade_body({**legacy,name:value},trust)

    def test_supply_expansion_binds_cap_and_each_credit_to_governance_signatures(self):
        public=self.core['state']['protocol']
        addresses=sorted({self.sender.pubkey().hex(),*(r['account_key'] for r in public['committee']['members'])})
        expansion={'max_supply_atomic':'100000000000000',
            'allocations':[{'address':address,'amount_atomic':'1000000000000'} for address in addresses]}
        intent=upgrade.make_upgrade_intent(self.core,self.pin,source_commitment='a'*64,
            activation_height='40',expires_height='80',wallet_registration=public['upgrade']['body']['wallet_registration'],
            rule_schema=upgrade.SUPPLY_EXPANSION_SCHEMA,supply_expansion=expansion)
        voters={r['validator_key'] for r in public['committee']['members'][:3]}
        signed=self.sign(self.sign(intent,voters),voters,readiness=True)
        root=upgrade.verify_upgrade_intent(signed,self.core,self.pin)
        view=governance._summary(signed,self.core,self.pin,root,'a'*64)
        self.assertEqual(view['supply_expansion'],expansion)
        self.assertTrue(view['submission_ready'])
        for change in ('cap','amount','address order'):
            altered=deepcopy(signed)
            issued=altered['upgrade']['body']['supply_expansion']
            if change=='cap':issued['max_supply_atomic']='100000000000001'
            elif change=='amount':issued['allocations'][0]['amount_atomic']='1000000000001'
            else:issued['allocations'].reverse()
            with self.subTest(change=change),self.assertRaises(ValueError):
                upgrade.verify_upgrade_intent(altered,self.core,self.pin)
        pending_cursor(self.core,signed,'e'*64)
        _,cursor=upgrade.rule_state(self.core,self.pin)
        self.assertNotIn('max_supply_atomic',cursor)
        activate_cursor(self.core)
        _,cursor=upgrade.rule_state(self.core,self.pin)
        self.assertEqual(cursor['max_supply_atomic'],expansion['max_supply_atomic'])
        later=self.draft(activation='60',expires='100')
        self.assertEqual(later['upgrade']['body']['supply_expansion_receipt'],cursor['active_receipt_key'])

        policy=cursor['wallet_registration']
        overlap=upgrade.make_upgrade_intent(self.core,self.pin,source_commitment='a'*64,
            activation_height='60',expires_height='100',wallet_registration=policy,
            rule_schema=upgrade.PRODUCER_WORK_OVERLAP_SCHEMA)
        body=overlap['upgrade']['body']
        self.assertEqual(body['supply_expansion_receipt'],cursor['active_receipt_key'])
        self.assertNotIn('supply_expansion',body)
        missing_receipt=deepcopy(overlap)
        missing_receipt['upgrade']['body'].pop('supply_expansion_receipt')
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_UPGRADE_CONTEXT'):
            upgrade.verify_upgrade_intent(missing_receipt,self.core,self.pin,require_quorum=False)
        signed_overlap=self.sign(self.sign(overlap,voters),voters,readiness=True)
        upgrade.verify_upgrade_intent(signed_overlap,self.core,self.pin)
        pending_cursor(self.core,signed_overlap,'f'*64);activate_cursor(self.core)
        _,updated=upgrade.rule_state(self.core,self.pin)
        self.assertEqual(updated['max_supply_atomic'],expansion['max_supply_atomic'])
        self.assertEqual(updated['supply_expansion_receipt'],cursor['active_receipt_key'])
        self.assertEqual(updated['producer_work_receipt'],'f'*64)
        self.assertEqual(updated['wallet_registration'],policy)

    def test_weighted_strict_quorum_matching_readiness_and_domain_rejections(self):
        committee=self.core['state']['protocol']['committee']
        for member,power in zip(committee['members'],('1','1','1','6')):member['power']=power
        economy.validate_committee(committee)  # Four distinct positive-power members are required.
        keys=[r['validator_key'] for r in committee['members']]
        intent=self.sign(self.draft(),{keys[3]});intent=self.sign(intent,{keys[3]},readiness=True)
        with self.assertRaisesRegex(ValueError,'QUORUM'):upgrade.verify_upgrade_intent(intent,self.core,self.pin)
        intent=self.sign(intent,{keys[0],keys[3]})
        with self.assertRaisesRegex(ValueError,'READINESS'):upgrade.verify_upgrade_intent(intent,self.core,self.pin)
        intent=self.sign(intent,{keys[0],keys[3]},readiness=True)
        upgrade.verify_upgrade_intent(intent,self.core,self.pin)
        for bad in (self.sign(intent,set(keys),readiness=True),self.sign(intent,{keys[0],keys[3]},legacy_domain=True)):
            with self.assertRaises(ValueError):upgrade.verify_upgrade_intent(bad,self.core,self.pin)
        bad=deepcopy(intent);bad['upgrade']['consents'][0]['owner_signature']='0'*128
        with self.assertRaises(ValueError):upgrade.verify_upgrade_intent(bad,self.core,self.pin)

    def test_v2_context_versions_source_genesis_predecessor_and_known_rule_are_bound(self):
        intent=self.draft()
        mutations={'genesis_hash':'0'*64,'from_committee_root':'f'*64,'previous_upgrade_root':'f'*64,
            'previous_receipt_key':'d'*64,'from_version':'9','next_version':'10','source_commitment':'0'*64,
            'rule_schema':'gg.unknown.rule.v1','activation_height':'22','expires_height':'20'}
        for name,value in mutations.items():
            bad=deepcopy(intent);bad['upgrade']['body'][name]=value
            with self.subTest(field=name),self.assertRaises(ValueError):
                upgrade.verify_upgrade_intent(bad,self.core,self.pin,require_quorum=False)
        for value in ('08',8,str(2**63-1)):
            bad=deepcopy(intent);bad['upgrade']['body']['from_version']=value
            with self.subTest(version=value),self.assertRaises(ValueError):upgrade.validate_upgrade_intent(bad['upgrade'],self.pin)

    def test_two_client_generations_freeze_legacy_and_expose_pending_current_state(self):
        legacy=pack(self.core['state']['protocol']['upgrade']);first=self.draft()
        self.assertEqual(first['upgrade']['body']['from_version'],'8')
        pending_cursor(self.core,first,'d'*64)
        policy=operations.wallet_registration_policy(self.core,self.pin)
        self.assertEqual(policy['version'],'8');self.assertEqual(policy['policy']['max_registrations_per_block'],'8')
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):self.draft(activation='60',expires='100')
        activate_cursor(self.core)
        second=self.draft(activation='60',expires='100',maximum='3',heights='64')
        self.assertEqual(second['upgrade']['body']['from_version'],'9')
        self.assertEqual(second['upgrade']['body']['previous_upgrade_root'],upgrade.validate_upgrade_body(first['upgrade']['body'],self.pin))
        self.assertEqual(second['upgrade']['body']['previous_receipt_key'],'d'*64)
        pending_cursor(self.core,second,'e'*64)
        self.assertEqual(upgrade.certified_rule_version(self.core),'9')
        activate_cursor(self.core)
        policy=operations.wallet_registration_policy(self.core,self.pin)
        self.assertEqual(policy['version'],'10');self.assertEqual(policy['policy']['max_registrations_per_block'],'3')
        self.assertEqual(pack(self.core['state']['protocol']['upgrade']),legacy)
        self.assertNotIn('history',policy['rule_upgrades']);self.assertNotIn('pending',policy['rule_upgrades'])

    def test_producer_work_overlap_is_signed_once_and_carries_exact_active_receipts(self):
        work=upgrade.PRODUCER_WORK_OVERLAP_SCHEMA
        policy_options={'maximum':'8','heights':'64','target':'f'}
        with self.assertRaises(ValueError):self.draft(rule_schema=work,**policy_options)
        first=self.draft(rule_schema=upgrade.HOLDER_FEE_SCHEMA,**policy_options)
        pending_cursor(self.core,first,'d'*64);activate_cursor(self.core)
        public=self.core['state']['protocol'];cursor=public['rule_upgrades']
        old_wallet=deepcopy(cursor['wallet_registration'])
        old_anchor=deepcopy(cursor['wallet_work_anchor'])
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):
            self.draft(rule_schema=work,activation='60',expires='100')
        intent=self.draft(rule_schema=work,activation='60',expires='100',**policy_options)
        body=intent['upgrade']['body']
        self.assertEqual((body['from_version'],body['next_version']),('9','10'))
        self.assertEqual(body['holder_fees_receipt'],'d'*64)
        self.assertNotIn('producer_work_receipt',body)
        lost_holder=deepcopy(intent);lost_holder['upgrade']['body'].pop('holder_fees_receipt')
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):
            upgrade.verify_upgrade_intent(lost_holder,self.core,self.pin,require_quorum=False)
        keys={row['validator_key'] for row in public['committee']['members'][:3]}
        signed=self.sign(self.sign(intent,keys),keys,readiness=True)
        self.assertEqual(upgrade.verify_upgrade_intent(signed,self.core,self.pin),upgrade.validate_upgrade_body(body,self.pin))
        pending_cursor(self.core,signed,'e'*64)
        self.assertNotIn('producer_work_receipt',upgrade.rule_state(self.core,self.pin)[1])
        activate_cursor(self.core)
        cursor=upgrade.rule_state(self.core,self.pin)[1]
        self.assertEqual(cursor['producer_work_receipt'],'e'*64)
        self.assertEqual(cursor['wallet_registration'],old_wallet)
        self.assertEqual(cursor['wallet_work_anchor'],old_anchor)
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):
            self.draft(rule_schema=work,activation='80',expires='120',**policy_options)
        later=self.draft(activation='80',expires='120')
        later_body=later['upgrade']['body']
        self.assertEqual(later_body['producer_work_receipt'],'e'*64)
        self.assertEqual(later_body['holder_fees_receipt'],'d'*64)
        for value in (None,upgrade.ZERO,'f'*64):
            bad=deepcopy(later);bad['upgrade']['body']['producer_work_receipt']=value
            with self.subTest(marker=value),self.assertRaises(ValueError):
                upgrade.verify_upgrade_intent(bad,self.core,self.pin,require_quorum=False)
        missing=deepcopy(later);missing['upgrade']['body'].pop('producer_work_receipt')
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):
            upgrade.verify_upgrade_intent(missing,self.core,self.pin,require_quorum=False)
        pending_cursor(self.core,later,'f'*64)
        upgrade.rule_state(self.core,self.pin)
        activated=deepcopy(self.core);activate_cursor(activated)
        for value in (None,upgrade.ZERO):
            bad=deepcopy(activated);bad['state']['protocol']['rule_upgrades']['producer_work_receipt']=value
            with self.assertRaises(ValueError):upgrade.rule_state(bad,self.pin)
        pending_cursor(self.core,missing,'f'*64)
        with self.assertRaisesRegex(ValueError,'RULE_UPGRADES'):
            upgrade.rule_state(self.core,self.pin)

    def test_holder_fees_rule_carries_an_earlier_producer_work_receipt(self):
        first=self.draft();pending_cursor(self.core,first,'d'*64);activate_cursor(self.core)
        work=self.draft(rule_schema=upgrade.PRODUCER_WORK_OVERLAP_SCHEMA,activation='60',expires='100')
        invalid=deepcopy(work['upgrade']['body']);invalid['producer_work_receipt']='b'*64
        with self.assertRaisesRegex(ValueError,'UPGRADE_INTENT'):
            upgrade.validate_upgrade_body(invalid,self.pin)
        pending_cursor(self.core,work,'e'*64);activate_cursor(self.core)
        fees=self.draft(rule_schema=upgrade.HOLDER_FEE_SCHEMA,activation='80',expires='120')
        self.assertEqual(fees['upgrade']['body']['producer_work_receipt'],'e'*64)
        self.assertNotIn('holder_fees_receipt',fees['upgrade']['body'])
        pending_cursor(self.core,fees,'f'*64)
        upgrade.rule_state(self.core,self.pin)
        activate_cursor(self.core)
        cursor=upgrade.rule_state(self.core,self.pin)[1]
        self.assertEqual((cursor['producer_work_receipt'],cursor['holder_fees_receipt']),('e'*64,'f'*64))

    def test_cursor_exact_fields_predecessor_pending_and_anchor_shapes_fail_closed(self):
        pending_cursor(self.core,self.draft(),'d'*64)
        valid=deepcopy(self.core['state']['protocol']['rule_upgrades'])
        legacy=self.core['state']['protocol']['upgrade'];height=self.core['state']['height']
        mutations=[('version','9'),('active_root','f'*64),('active_receipt_key','e'*64),('head_root','f'*64),
            ('head_receipt_key','e'*64),('pending',None),('wallet_registration',wallet_policy(maximum='7')),
            ('previous_work_anchor',{'height':'1000','root':'f'*64}),('history',[])]
        for name,value in mutations:
            bad=deepcopy(valid);bad[name]=value
            with self.subTest(field=name),self.assertRaises(ValueError):upgrade.validate_rule_upgrades(bad,legacy,height,self.pin)
        empty=deepcopy(valid);empty.pop('pending');empty.update(head_root=empty['active_root'],head_receipt_key=empty['active_receipt_key'])
        with self.assertRaises(ValueError):upgrade.validate_rule_upgrades(empty,legacy,height,self.pin)
        with self.assertRaises(ValueError):upgrade.validate_rule_upgrades(valid,legacy,40,self.pin)

    def test_pending_rule_update_blocks_committee_transition(self):
        pending_cursor(self.core,self.draft(),'d'*64)
        committee=deepcopy(self.core['state']['protocol']['committee']);committee['epoch']='1'
        intent={'committee':{'body':{'schema':'gg.financial.committee-proposal.v1','genesis_hash':self.pin['genesis_hash'],
            'from_root':economy.committee_root(self.core['state']['protocol']['committee'],self.pin['genesis_hash']),
            'next':committee,'expires_height':'80','unused_key_policy':protocol.UNUSED_KEY_POLICY},'ballots':[],'consents':[]}}
        with self.assertRaisesRegex(ValueError,'COMMITTEE_CONTEXT'):
            operations.verify_committee_intent(intent,self.core,self.pin,require_quorum=False)

    def test_wallet_work_uses_cursor_previous_anchor_and_declared_policy_boundary(self):
        first=self.draft();pending_cursor(self.core,first,'d'*64);activate_cursor(self.core)
        cursor=self.core['state']['protocol']['rule_upgrades'];set_height(self.core,70)
        cursor['previous_work_anchor']=deepcopy(cursor['wallet_work_anchor'])
        cursor['wallet_work_anchor']={'height':'65','root':'f'*64}
        old=cursor['previous_work_anchor'];address=self.sender.pubkey().hex()
        body={'schema':'gg.financial.wallet-registration.v1','address':address,'genesis_hash':self.pin['genesis_hash'],
            'nonce':'c'*64,'anchor_height':old['height'],'anchor_root':old['root'],'expires_height':str(int(old['height'])+48)}
        original={'intent':{'wallet':body},'fee':{'body':{'sender':address},'signature':'0'*128}}
        job=operations.wallet_registration_work_job(original,self.core,self.pin,address)
        self.assertEqual(job['state_height'],old['height']);self.assertEqual(job['network_target'],'e'*64)
        self.assertEqual(job['expires_height'],'87')
        bad=deepcopy(original);legacy=self.core['state']['protocol']['upgrade']['wallet_work_anchor']
        bad['intent']['wallet'].update(anchor_height=legacy['height'],anchor_root=legacy['root'],expires_height='74')
        with self.assertRaisesRegex(ValueError,'ANCHOR_EXPIRED'):
            operations.wallet_registration_work_job(bad,self.core,self.pin,address)

    def test_historical_rule_receipt_stays_valid_after_later_activation(self):
        first=self.draft();payer=self.sender;sender=payer.pubkey().hex()
        fee_body=operations.fee_body(first,self.pin,sender,0,'1000000')
        fee={'body':fee_body,'signature':payer.sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+pack(fee_body)).hex()}
        original=pack({'schema':operations.DOCUMENT,'genesis_hash':self.pin['genesis_hash'],'intent':first,'fee':fee})
        selector=operations.receipt_selector(sender,0)
        decision=pending_cursor(self.core,first,selector['key']);activate_cursor(self.core)
        second=self.draft(activation='60',expires='100',maximum='3',heights='64')
        pending_cursor(self.core,second,'e'*64);activate_cursor(self.core)
        receipt={'schema':'gg.financial.operation-receipt.v2','kind':'PROTOCOL_RULE_UPGRADE_DECIDED',
            'authorization_id':operations.authorization_id(fee),'fee_atomic':'100','height':decision['decided_height'],
            'nonce':'0','sender':sender,'operation_root':decision['proposal_root'],'rule_upgrade':decision}
        self.sdk.return_value={'financial_registry_exists':True,'financial_registry_value':base64.b64encode(pack(receipt)).decode()}
        result=operations.outcome(original,self.core,self.pin)
        self.assertTrue(result['matches_original']);self.assertEqual(result['state'],'PROTOCOL_RULE_UPGRADE_DECIDED')
        controller=type('OutcomeOnly',(),{'dispatch':lambda s,*args:result})()
        view=participation._outcome(controller,None,type('Account',(),{'name':'PUBLIC'})(),'1')
        self.assertTrue(view['decision_certified']);self.assertFalse(view['activation_asserted'])
        for name,value in (('rule_upgrade',None),('height','1'),('kind','PROTOCOL_UPGRADE_DECIDED'),('extra',True)):
            bad=deepcopy(receipt);bad[name]=value
            with self.subTest(field=name),self.assertRaises(ValueError):
                operations.validate_rule_receipt(bad,self.core,self.pin,selector)


class RuleUpgradeProtectedJournalTests(unittest.TestCase):
    def setUp(self):
        self.fixture=participation_fixture.ParticipationAcceptanceTests();self.fixture.setUp()
        self.addCleanup(lambda:self.assertTrue(self.fixture.doCleanups()))
        self.fixture.node.certified_live_state=self.fixture.node.certified_state
        install_legacy(self.fixture.core,self.fixture.pin)

    def draft(self,**args):
        f=self.fixture
        return upgrade.make_upgrade_intent(f.core,f.pin,source_commitment='a'*64,
            activation_height=args.get('activation','40'),expires_height=args.get('expires','80'),
            wallet_registration=wallet_policy(maximum=args.get('maximum','2'),heights='48',target='e'),
            binary=f.node.binary,stamp=f.node._stamp)

    def sign(self,intent,*,readiness=False):
        f=self.fixture;helper=upgrade.sign_upgrade_readiness if readiness else upgrade.sign_upgrade_ballot
        return helper(f.validator,f.owner,f.wallet,intent,f.core,f.pin,binary=f.node.binary,stamp=f.node._stamp)

    def cold(self):
        f=self.fixture;f.validator.close();f.validator=validators.ValidatorProfile.open('Validator')
        f.profiles.append(f.validator);f.node.profile=f.validator;f.app.validators[f.validator.name]=f.validator

    def test_v2_pending_original_is_not_unlocked_by_legacy_plan_and_survives_cold_open(self):
        f=self.fixture;first=self.draft();signed=self.sign(first);journal=deepcopy(f.validator._body['protocol_governance'])
        self.assertTrue(operations.governance_original_pending(first['upgrade']['body'],f.core))
        for readiness in (False,True):
            with self.assertRaisesRegex(ValueError,'PENDING_ORIGINAL_REQUIRED'):self.sign(self.draft(maximum='3'),readiness=readiness)
        self.cold();self.assertEqual(f.validator._body['protocol_governance'],journal)
        self.assertEqual(self.sign(first),signed)
        with self.assertRaisesRegex(ValueError,'PENDING_ORIGINAL_REQUIRED'):self.sign(self.draft(maximum='3'))
        self.assertEqual(f.wallet.batch_count(),0);f.node._rpc.assert_not_called();f.budget.check_budget()

    def test_certified_generation_change_releases_old_votes_but_preserves_old_legacy(self):
        f=self.fixture;first=self.draft();self.sign(first);old=pack(f.core['state']['protocol']['upgrade'])
        pending_cursor(f.core,first,'d'*64)
        self.assertFalse(operations.governance_original_pending(first['upgrade']['body'],f.core))
        with self.assertRaisesRegex(ValueError,'UPGRADE_CONTEXT'):self.draft(activation='60',expires='100')
        activate_cursor(f.core);second=self.draft(activation='60',expires='100',maximum='3')
        self.sign(second,readiness=True);self.sign(second)
        self.cold();record=f.validator._body['protocol_governance']
        self.assertEqual(record['ballot']['body'],second['upgrade']['body'])
        self.assertEqual(record['consent']['body'],second['upgrade']['body'])
        self.assertEqual(pack(f.core['state']['protocol']['upgrade']),old)
        self.assertEqual(f.wallet.batch_count(),0);f.node._rpc.assert_not_called()

    def test_unadmitted_expiry_and_wrong_source_do_not_reset_or_replace_live_original(self):
        f=self.fixture;first=self.draft();self.sign(first);old=pack(f.validator._body['protocol_governance'])
        with patch.object(upgrade,'verified_source_commitment',return_value='b'*64):
            with self.assertRaisesRegex(ValueError,'SOURCE_MISMATCH'):self.sign(first,readiness=True)
        self.assertEqual(pack(f.validator._body['protocol_governance']),old)
        set_height(f.core,81)
        self.assertFalse(operations.governance_original_pending(first['upgrade']['body'],f.core))
        second=self.draft(activation='90',expires='120',maximum='3');self.sign(second)
        self.assertEqual(f.wallet._body['operation_submissions'],{});self.assertEqual(f.wallet.batch_count(),0)
        f.node._rpc.assert_not_called()

    def test_existing_governance_status_exposes_certified_pending_version_and_application_height(self):
        f=self.fixture;first=self.draft();pending_cursor(f.core,first,'d'*64)
        status=f.app.dispatch('protocol.governance_status',{})
        self.assertEqual((status['version'],status['state_height'],status['certificate_height']),('8','21',22))
        self.assertTrue(status['rule_upgrade_pending']);self.assertEqual(status['rule_upgrade_version'],'9')
        self.assertEqual(status['rule_upgrade_activation_height'],'40')
        activate_cursor(f.core);status=f.app.dispatch('protocol.governance_status',{})
        self.assertEqual(status['version'],'9');self.assertFalse(status['rule_upgrade_pending'])
        self.assertIsNone(status['rule_upgrade_version']);self.assertIsNone(status['rule_upgrade_activation_height'])
        choices=f.app.dispatch('protocol.governance_choices',{})
        self.assertEqual(choices['wallet_policy_template'],first['upgrade']['body']['wallet_registration'])
        f.node._rpc.assert_not_called()

    def test_cli_drafts_holder_fee_version_without_signing_or_sending(self):
        from backend.gg_participation_menu import governance_menu

        f=self.fixture
        first=self.draft()
        pending_cursor(f.core,first,'d'*64)
        args={'action':'draft_holder_fees','activation_height':'60','expires_height':'80'}
        self.assertFalse(f.app.dispatch('protocol.governance_choices',{})['holder_fees_draft_available'])
        with self.assertRaisesRegex(ValueError,'HOLDER_FEES_DRAFT_UNAVAILABLE'):
            f.app.dispatch('protocol.governance_review',args)
        activate_cursor(f.core)
        with self.assertRaisesRegex(ValueError,'ARGUMENTS'):
            f.app.dispatch('protocol.governance_review',{**args,'wallet_registration':wallet_policy()})
        self.assertTrue(f.app.dispatch('protocol.governance_choices',{})['holder_fees_draft_available'])

        journal=deepcopy(f.validator._body.get('protocol_governance'))
        output=[]
        for answer in ('nej','ja'):
            answers=iter(('12','80','60',answer))
            governance_menu(f.app,read=lambda _:next(answers),write=output.append)
            proposals=f.app.dispatch('protocol.governance_choices',{})['proposals']
            self.assertEqual(len(proposals),int(answer=='ja'))
        self.assertTrue(any('90 % till blockproducenten' in line for line in output))
        view=proposals[0]
        self.assertEqual((view['from_version'],view['next_version'],view['rule_schema']),('9','10',upgrade.HOLDER_FEE_SCHEMA))
        change=f.proposal(view['proposal_id'])['original']['upgrade']
        self.assertEqual(change['body']['wallet_registration'],first['upgrade']['body']['wallet_registration'])
        self.assertEqual(change['body']['previous_receipt_key'],'d'*64)
        self.assertEqual((change['ballots'],change['consents']),([],[]))
        self.assertFalse(view['submission_ready'])
        self.assertFalse(f.app.dispatch('protocol.governance_status',{})['holder_fees_active'])
        self.assertEqual(f.validator._body.get('protocol_governance'),journal)
        self.assertEqual(f.wallet.batch_count(),0)
        f.node._rpc.assert_not_called()
        f.budget.check_budget()

    def test_cli_reviews_and_saves_unsigned_v10_work_overlap_from_certified_v9(self):
        from backend.gg_participation_menu import governance_menu

        f=self.fixture
        args={'action':'draft_work_overlap','activation_height':'60','expires_height':'80'}
        self.assertFalse(f.app.dispatch('protocol.governance_choices',{})['work_overlap_draft_available'])
        v9=self.draft()
        pending_cursor(f.core,v9,'d'*64)
        with self.assertRaisesRegex(ValueError,'WORK_OVERLAP_DRAFT_UNAVAILABLE'):
            f.app.dispatch('protocol.governance_review',args)
        activate_cursor(f.core)
        self.assertTrue(f.app.dispatch('protocol.governance_choices',{})['work_overlap_draft_available'])
        with self.assertRaisesRegex(ValueError,'ARGUMENTS'):
            f.app.dispatch('protocol.governance_review',{**args,'wallet_registration':wallet_policy()})

        review=f.app.dispatch('protocol.governance_review',args)
        self.assertTrue(review['public_document_write'])
        self.assertFalse(review['network_submission'])
        self.assertFalse(review['signatures_will_be_created'])
        self.assertEqual(review['maximum_broadcast_attempts'],0)
        self.assertEqual(review['max_fee_atomic'],'0')
        f.app.dispatch('protocol.governance_cancel',{'review_id':review['review_id']})
        output=[]
        before=deepcopy(f.validator._body.get('protocol_governance'))
        for answer in ('nej','ja'):
            responses=iter(('13','80','60',answer))
            governance_menu(f.app,read=lambda _:next(responses),write=output.append)
            proposals=f.app.dispatch('protocol.governance_choices',{})['proposals']
            self.assertEqual(len(proposals),int(answer=='ja'))
        self.assertTrue(any('om producentarbete över epokskiftet' in line for line in output))

        view=proposals[0]
        self.assertEqual((view['from_version'],view['next_version'],view['rule_schema']),('9','10',upgrade.PRODUCER_WORK_OVERLAP_SCHEMA))
        intent=f.proposal(view['proposal_id'])['original']
        change=intent['upgrade']
        self.assertEqual(change['body']['wallet_registration'],v9['upgrade']['body']['wallet_registration'])
        self.assertEqual(change['body']['previous_receipt_key'],'d'*64)
        self.assertEqual((change['ballots'],change['consents']),([],[]))
        self.assertFalse(view['submission_ready'])
        self.assertEqual(f.validator._body.get('protocol_governance'),before)
        self.assertEqual(f.wallet.batch_count(),0)
        f.node._rpc.assert_not_called()

        pending_cursor(f.core,intent,'e'*64)
        self.assertFalse(f.app.dispatch('protocol.governance_status',{})['producer_work_overlap_active'])
        self.assertFalse(f.app.dispatch('protocol.governance_choices',{})['work_overlap_draft_available'])
        activate_cursor(f.core)
        self.assertTrue(f.app.dispatch('protocol.governance_status',{})['producer_work_overlap_active'])
        self.assertFalse(f.app.dispatch('protocol.governance_choices',{})['work_overlap_draft_available'])
        f.budget.check_budget()


if __name__=='__main__':unittest.main()
