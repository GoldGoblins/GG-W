"""Numbered producer/governance views; shared commands own all effects."""
from copy import deepcopy

from backend.gg_protocol_upgrade import HOLDER_FEE_SCHEMA, PRODUCER_WORK_OVERLAP_SCHEMA, SUPPLY_EXPANSION_SCHEMA


MESSAGES = {
    'GG_PROTOCOL_PARTICIPATION_FULL_NODE_REQUIRED':'Registrering kräver din egen anslutna fullnod.',
    'GG_PROTOCOL_PARTICIPATION_REGISTERED_WALLET_REQUIRED':'Välj en egen wallet med verifierad registrering.',
    'GG_PROTOCOL_PARTICIPATION_PRODUCER_ALREADY_REGISTERED':'Producenten är redan registrerad. Kontrollera status.',
    'GG_PROTOCOL_PARTICIPATION_SOURCE_CHANGED':'Noden eller anslutningen har ändrats. Granska åtgärden igen.',
    'GG_PROTOCOL_PARTICIPATION_ACCOUNT_CHANGED':'Walletens original eller nonce har ändrats. Granska igen.',
    'GG_PROTOCOL_PARTICIPATION_CERTIFICATE_CHANGED':'Nätverkets certifierade regler, version eller kommitté har ändrats. Granska igen.',
    'GG_PROTOCOL_PARTICIPATION_REVIEW_EXPIRED':'Granskningen har gått ut. Ett nytt uttryckligt godkännande krävs.',
    'GG_PROTOCOL_PARTICIPATION_REVIEW_REQUIRED':'Granska åtgärden igen före ett nytt godkännande.',
    'GG_PROTOCOL_PARTICIPATION_PENDING_ORIGINAL_REQUIRED':'Walleten har ett annat bevarat original. Kontrollera utfallet först.',
    'GG_PROTOCOL_PARTICIPATION_SUBMISSION_ALREADY_ATTEMPTED':'Originalets sändning har redan försökts. Kontrollera certifierat utfall; skicka inte igen.',
    'GG_PROTOCOL_PARTICIPATION_PROPOSAL_CHANGED':'Förslaget har ändrats. Granska det igen.',
    'GG_PROTOCOL_PARTICIPATION_HOLDER_FEES_DRAFT_UNAVAILABLE':'Den certifierade nätverksstatusen tillåter inget nytt förslag om 90/10-utdelning just nu.',
    'GG_PROTOCOL_PARTICIPATION_WORK_OVERLAP_DRAFT_UNAVAILABLE':'Arbete över epokskiftet kan inte föreslås i det aktuella certifierade nätverksläget.',
    'GG_PROTOCOL_PARTICIPATION_PROPOSAL_LIMIT':'Gränsen på 16 lokala offentliga förslag är nådd. Inget pågående förslag rensas automatiskt.',
    'GG_PROTOCOL_PARTICIPATION_PROPOSAL_STORE_LIMIT':'Den begränsade förslagslagringen är full. Inget gammalt underlag rensas automatiskt.',
    'GG_PROTOCOL_PARTICIPATION_OWNED_VALIDATOR_REQUIRED':'Signering kräver den valda egna validatorns befintliga skyddade roller.',
    'GG_PROTOCOL_PARTICIPATION_VALIDATOR_PROFILE_REQUIRED':'Öppna din egen befintliga validatorprofil först.',
    'GG_PROTOCOL_PARTICIPATION_EXPORT_PATH':'Välj en ny offentlig målfil i en befintlig mapp.',
    'GG_PROTOCOL_UPGRADE_SIGNER':'Den egna validatorn är inte behörig nuvarande medlem för denna uppgraderingsröst.',
    'GG_PROTOCOL_COMMITTEE_SIGNER':'Den egna validatorn får inte signera denna förslagsroll.',
    'GG_PROTOCOL_UPGRADE_SOURCE_MISMATCH':'Den installerade verifierade programversionen matchar inte förslagets källbindning.',
    'GG_PROTOCOL_UPGRADE_QUORUM':'Förslaget saknar nätverkets nödvändiga röstmakt.',
    'GG_COMMITTEE_GOVERNANCE_QUORUM':'Förslaget saknar nätverkets nödvändiga röstmakt.',
    'GG_COMMITTEE_CHANGE_BUDGET':'Den föreslagna medlemsändringen överskrider nätverkets beslutade ändringsgräns.',
}


def _select(rows,read,write,prompt,label):
    if not rows:
        write('Inga val är tillgängliga i den aktuella verifierade anslutningen.')
        return None
    for index,row in enumerate(rows,1):
        write(str(index)+'. '+label(row))
    answer = read(prompt+' (Enter avbryter): ').strip()
    if not answer:
        return None
    if not answer.isascii() or not answer.isdigit() or not 1 <= int(answer) <= len(rows):
        raise ValueError('GG_PROTOCOL_PARTICIPATION_CHOICE')
    return rows[int(answer)-1]


def _wallet(rows,read,write):
    return _select(rows,read,write,'Välj egen registrerad wallet',
        lambda row:str(row.get('label') or 'Wallet')+' · '+str(row.get('address') or ''))


def _proposal_label(row):
    if row.get('kind') == 'upgrade':
        title = {HOLDER_FEE_SCHEMA:'90/10-utdelning',PRODUCER_WORK_OVERLAP_SCHEMA:'Producentarbete över epokskiftet',
            SUPPLY_EXPANSION_SCHEMA:'Utgivning på testnätet'}.get(
            row.get('rule_schema'),'Protokoll')
        return (title+' '+str(row['from_version'])+' → '+str(row['next_version'])
            +' · aktivering '+str(row['activation_height'])+' · röster '+str(row['ballots']))
    if row.get('kind') == 'committee':
        return 'Kommittéförslag · giltigt till höjd '+str(row['expires_height'])+' · röster '+str(row['ballots'])
    return 'Bevarat förslag · kan inte användas i aktuellt certifierat nätverksläge'


def _number(read,prompt,default=None,*,minimum=1,maximum=2**63-1):
    value = read(prompt+(' (Enter = '+str(default)+')' if default is not None else '')+': ').strip()
    if not value and default is not None:
        value = str(default)
    if (not value.isascii() or not value.isdigit() or str(int(value)) != value
            or not minimum <= int(value) <= maximum):
        raise ValueError('GG_PROTOCOL_PARTICIPATION_ARGUMENTS')
    return value


def _show_proposal(value,write):
    write(_proposal_label(value))
    write('Röstmakt: '+str(value.get('approved_power','0'))+' av '+str(value.get('committee_power','?'))
        +' · beredskap/samtycken: '+str(value.get('consents',0)))
    write('Redo för inlämning: '+('ja' if value.get('submission_ready') else 'nej'))
    if value.get('kind') == 'upgrade':
        if value.get('rule_schema') == HOLDER_FEE_SCHEMA:
            write('Betalningsavgifter: 90 % till blockproducenten och 10 % proportionellt till innehavare.')
        elif value.get('rule_schema') == PRODUCER_WORK_OVERLAP_SCHEMA:
            write('Redan löst producentarbete kan godtas strax efter epokskiftet om det uppfyller båda epokernas arbetsmål.')
        elif value.get('rule_schema') == SUPPLY_EXPANSION_SCHEMA:
            expansion = value['supply_expansion']
            write('Föreslaget utbudstak  '+f"{int(expansion['max_supply_atomic']):,}".replace(',',' ')+' atomer')
            for allocation in expansion['allocations']:
                write('0x'+allocation['address']+'  +'+f"{int(allocation['amount_atomic']):,}".replace(',',' ')+' atomer')
        policy = value.get('wallet_registration') or {}
        write('Walletpolicy: arbetsfönster '+str(policy.get('max_work_heights'))+' höjder'
            +' · högst '+str(policy.get('max_registrations_per_block'))+' registreringar per block')
        write('Installerad källbindning matchar: '+('ja' if value.get('installed_source_matches') else 'nej'))
    elif value.get('kind') == 'committee':
        members = (value.get('next_committee') or {}).get('members') or []
        write('Föreslagna medlemmar: '+str(len(members))+' · total röstmakt: '+str(sum(int(r['power']) for r in members)))
        for row in value.get('committee_changes',[]):
            write(row['label']+': röstmakt '+row['previous_power']+' → '+row['proposed_power'])


def _show_result(value,write):
    state = value.get('state')
    if state == 'PUBLIC_PROPOSAL_SAVED':
        write('Det offentliga förslaget och dess bevarade signaturer är sparade.')
        _show_proposal(value['proposal'],write)
    elif state == 'PUBLIC_PROPOSAL_EXPORTED':
        write('Den valda offentliga förslagsfilen är exporterad. Den innehåller inga privata nycklar.')
    elif state == 'REGISTERED':
        write('Producentregistreringen är verifierad i nätverkets certifierade register.')
    elif state == 'NOT_REGISTERED':
        write('Producenten saknar ännu verifierad registrering i nätverkets register.')
    elif state == 'MEMPOOL_ACCEPTED':
        write('Nätverket tog emot originalet i kön. Utförandet är ännu inte certifierat.')
    elif state == 'MEMPOOL_REJECTED':
        write('Kön avvisade sändningen. Kontrollera certifierat utfall; inget skickas igen automatiskt.')
    elif state in ('WORK_ATTEMPTS_FINISHED','WAIT_FOR_CERTIFIED_WORK_WINDOW','WAIT_FOR_NODE_SYNC','STALE_WORK_NOT_BROADCAST'):
        write('Originalet är bevarat. Engångsförsöket väntar på arbete eller färska nätverksbevis. Ny granskning krävs för ett nytt försök.')
    else:
        write('Kontrollera certifierat utfall. Inget nytt försök sker automatiskt.')
    operation = value.get('operation')
    if operation:
        if operation.get('receipt_verified') is True:
            write('Exakt original har verifierat kvitto vid certifikathöjd '+str(operation.get('certificate_height'))+'.')
            if operation.get('decision_certified'):
                write('Beslutet är certifierat. Aktuell protokollstatus visar när ändringen har aktiverats.')
        else:
            write('Exakt original saknar ännu verifierat kvitto.')


def _confirm(service,review,read,write,kind):
    prefix = 'protocol.producer_registration_' if kind == 'registration' else 'protocol.governance_'
    identifier = review['review_id']
    completed = False
    try:
        if kind == 'registration':
            write('Producent '+str(review['producer_slot']+1)+': '+review['label']+' · '+review['platform'])
            write('Belöningswallet: '+review['reward_address'])
            write('Lokalt engångsarbete: högst '+str(review['work_attempts'])+' försök · högst en sändning.')
        else:
            _show_proposal(review['proposal'],write)
            write('Åtgärd: '+{'draft_upgrade':'spara uppgraderingsförslag','draft_holder_fees':'spara osignerat förslag om 90/10-utdelning',
                'draft_work_overlap':'spara osignerat förslag om producentarbete över epokskiftet',
                'draft_supply_expansion':'spara osignerat utgivningsförslag för testnätet',
                'draft_committee':'spara kommittéförslag',
                'ballot':'signera egen röst','readiness':'signera egen lokal beredskap','consent':'signera eget medlemssamtycke',
                'submit':'signera avgiftsmandat och lämna in exakt förslag','import':'importera offentligt förslag',
                'export':'exportera offentligt förslag'}[review['action']])
            if review.get('funding_address'):
                write('Avgiftswallet: '+review['funding_address'])
            if review.get('signer_label'):
                write('Egen signerande validator: '+review['signer_label'])
            if review.get('path'):
                write('Vald offentlig fil: '+review['path'])
            if review['action'] == 'readiness':
                write('Beredskap avser din lokalt verifierade programbindning och ditt operatörsintyg.')
        if review.get('continues_unsent_original'):
            write('Det exakta tidigare signerade originalet bevaras. Det har inget tidigare sändningsförsök.')
        write('Nätverksavgift: högst '+review['max_fee_atomic']+' atomer. Tokenöverföring: 0 atomer.')
        if kind == 'registration':
            write('Registreringen ger producentbehörighet. Mining eller ändrad rösträtt startas inte av detta val.')
        else:
            write('Nätverkets befintliga konsensusregler avgör beslut och aktivering. Lokal adminsignering ger inget ensidigt beslut.')
        if read('Godkänn den granskade åtgärden? ja/nej: ').strip().casefold() not in ('ja','yes'):
            write('Åtgärden avbröts.')
            return
        result = service.dispatch(prefix+'confirm',{'review_id':identifier})
        completed = True
        _show_result(result,write)
    finally:
        if not completed:
            service.dispatch(prefix+'cancel',{'review_id':identifier})


def producer_registration(service,read=input,write=print):
    """Menu 24 entry point; chooses an existing owned wallet and producer."""
    write('PRODUCENTREGISTRERING\n1. Granska och registrera producent\n2. Verifierad registreringsstatus\n0. Tillbaka')
    choice = read('Välj nummer: ').strip()
    if choice in ('','0'):
        return
    if choice not in ('1','2'):
        raise ValueError('GG_PROTOCOL_PARTICIPATION_CHOICE')
    options = service.dispatch('protocol.producer_registration_choices',{})
    slots = options['slots'] if choice == '2' else [r for r in options['slots'] if not r['registered']]
    slot = _select(slots,read,write,'Välj producent',lambda row:row['label']+(' · registrerad' if row['registered'] else ' · inte registrerad'))
    if slot is None:
        return
    if choice == '2':
        _show_result(service.dispatch('protocol.producer_registration_status',{'producer_slot':slot['producer_slot']}),write)
        return
    wallet = _wallet(options['wallets'],read,write)
    if wallet is None:
        return
    label = read('Producentens namn (Enter avbryter): ').strip()
    if not label:
        return
    platforms = [{'platform':p} for p in options['platforms']]
    platform = _select(platforms,read,write,'Välj plattform',lambda row:row['platform'])
    if platform is None:
        return
    attempts = int(_number(read,'Högst antal engångsförsök',options['default_attempts'],maximum=options['maximum_attempts']))
    review = service.dispatch('protocol.producer_registration_review',{'profile':wallet['profile'],
        'producer_slot':slot['producer_slot'],'label':label,'platform':platform['platform'],'attempts':attempts})
    _confirm(service,review,read,write,'registration')


def _committee_draft(options,read,write):
    current = options['current_committee']
    selected = []
    write('Välj befintliga signerade medlemsidentiteter och föreslagen röstmakt. 0 tar bort medlemmen ur förslaget.')
    for candidate in options['committee_candidates']:
        member = candidate['member']
        power = _number(read,candidate['label']+' · föreslagen röstmakt',member['power'] if candidate['existing'] else '0',minimum=0,maximum=2**50-1)
        if power != '0':
            row = deepcopy(member)
            row['power'] = power
            selected.append(row)
    return {'schema':current['schema'],'epoch':str(int(current['epoch'])+1),
        'members':sorted(selected,key=lambda row:row['validator_key'])}


def governance_menu(service,read=input,write=print):
    """Menu 25 entry point; all proposals and effects use common commands."""
    write('STYRNING OCH PROTOKOLL\n1. Certifierad version och policy\n2. Bevarade offentliga förslag\n3. Skapa uppgraderingsförslag'
        '\n4. Skapa kommittéförslag\n5. Signera egen röst\n6. Signera lokal uppgraderingsberedskap\n7. Signera eget medlemssamtycke'
        '\n8. Lämna in färdiggranskat förslag\n9. Importera offentlig förslagsfil\n10. Exportera offentlig förslagsfil'
        '\n11. Verifiera senaste egna styrningskvitto\n12. Skapa förslag om 90/10-utdelning'
        '\n13. Skapa förslag om producentarbete över epokskiftet\n0. Tillbaka')
    choice = read('Välj nummer: ').strip()
    if choice in ('','0'):
        return
    if choice == '1':
        value = service.dispatch('protocol.governance_status',{})
        write('Certifierad protokollversion: '+value['version']+' · certifikathöjd '+str(value['certificate_height']))
        write('Walletregistrering aktiv: '+('ja' if value['wallet_registration_active'] else 'nej'))
        write('90/10-utdelning aktiv: '+('ja' if value.get('holder_fees_active') else 'nej'))
        write('Producentarbete över epokskiftet aktivt: '+('ja' if value.get('producer_work_overlap_active') else 'nej'))
        policy = value.get('wallet_registration_policy')
        if policy:
            write('Walletpolicy: arbetsfönster '+str(policy['max_work_heights'])+' höjder · högst '
                +str(policy['max_registrations_per_block'])+' registreringar per block')
        write('Kommitté: '+str(value['committee_members'])+' medlemmar · epok '+str(value['committee_epoch']))
        write('Uppgradering beslutad: '+('ja' if value['upgrade_decided'] else 'nej')+' · väntande kommittébeslut: '+('ja' if value['pending_committee'] else 'nej'))
        return
    if choice not in tuple(str(i) for i in range(2,14)):
        raise ValueError('GG_PROTOCOL_PARTICIPATION_CHOICE')
    options = service.dispatch('protocol.governance_choices',{})
    if choice == '11':
        wallet = _wallet(options['wallets'],read,write)
        if wallet is not None:
            _show_result(service.dispatch('protocol.governance_status',{'profile':wallet['profile']}),write)
        return
    if choice == '9':
        path = read('Välj offentlig förslagsfil att importera (Enter avbryter): ').strip()
        if not path:
            return
        args = {'action':'import','path':path}
    elif choice in ('12','13'):
        draft = 'holder_fees' if choice == '12' else 'work_overlap'
        if options.get(draft+'_draft_available') is not True:
            raise ValueError('GG_PROTOCOL_PARTICIPATION_'+draft.upper()+'_DRAFT_UNAVAILABLE')
        height = int(options['height'])
        expires = _number(read,'Sista giltiga nätverkshöjd',height+100)
        activation = _number(read,'Föreslagen aktiveringshöjd',height+20)
        args = {'action':'draft_'+draft,'activation_height':activation,'expires_height':expires}
    elif choice in ('3','4'):
        expires = _number(read,'Sista giltiga nätverkshöjd',int(options['height'])+100)
        if choice == '3':
            activation = _number(read,'Föreslagen aktiveringshöjd',int(options['height'])+20)
            policy = deepcopy(options['wallet_policy_template'])
            policy['max_work_heights'] = _number(read,'Walletregistreringens arbetsfönster i höjder',policy['max_work_heights'],maximum=65536)
            policy['max_registrations_per_block'] = _number(read,'Högst walletregistreringar per block',policy['max_registrations_per_block'],maximum=32)
            write('Arbetsmålet använder nätverkets certifierade registreringsmål.')
            args = {'action':'draft_upgrade','activation_height':activation,'expires_height':expires,'wallet_registration':policy}
        else:
            args = {'action':'draft_committee','expires_height':expires,'next_committee':_committee_draft(options,read,write)}
    else:
        candidates = options['proposals'] if choice == '2' else [p for p in options['proposals'] if p.get('kind') != 'unavailable']
        proposal = _select(candidates,read,write,'Välj offentligt förslag',_proposal_label)
        if proposal is None:
            return
        if choice == '2':
            if proposal.get('kind') == 'unavailable':
                write(_proposal_label(proposal))
            else:
                value = service.dispatch('protocol.governance_status',{'proposal_id':proposal['proposal_id']})
                _show_proposal(value['proposal'],write)
            return
        actions = {'5':'ballot','6':'readiness','7':'consent','8':'submit','10':'export'}
        args = {'action':actions[choice],'proposal_id':proposal['proposal_id']}
        if choice in ('5','6','7'):
            validator = _select(options['validators'],read,write,'Välj egen befintlig validator',lambda row:row['label'])
            if validator is None:
                return
            args['profile'] = validator['profile']
        elif choice == '8':
            wallet = _wallet(options['wallets'],read,write)
            if wallet is None:
                return
            args['funding_profile'] = wallet['profile']
        elif choice == '10':
            path = read('Välj ny offentlig målfil (Enter avbryter): ').strip()
            if not path:
                return
            args['path'] = path
    review = service.dispatch('protocol.governance_review',args)
    _confirm(service,review,read,write,'governance')
