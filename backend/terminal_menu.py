"""Numbered presentation of shared service commands; no network logic here."""
from datetime import datetime, timedelta
import time
from backend.gg_participation_menu import MESSAGES as PARTICIPATION_MESSAGES
from backend.gg_account_address import format_address

MESSAGES = {
    'GG_PROTOCOL_POOL_LIGHT_REQUIRED':'Poolarbete här kräver din egen anslutna Light-klient.',
    'GG_PROTOCOL_POOL_WALLET_REQUIRED':'Välj en egen registrerad och verifierad wallet först.',
    'GG_PROTOCOL_POOL_REVIEW_CHANGED':'Walleten, poolvillkoren eller anslutningen har ändrats. Granska poolarbetet igen.',
    'GG_PROTOCOL_MINING_SOURCE_CHANGED':'Noden eller anslutningen har ändrats. Granska miningstarten igen.',
    'GG_PROTOCOL_MINING_ACCOUNT_REQUIRED':'Välj en öppen wallet med verifierat konto på samma nätverk.',
    'GG_PROTOCOL_MINING_ACCOUNT_EMPTY':'Walleten har ingen signerad betalningskö kvar att bearbeta.',
    'GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED':'Walletens signerade kö har ändrats. Granska miningstarten igen.',
    'GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE':'Producenten har ett sparat block utanför den granskade betalningskön.',
    'GG_PROTOCOL_MINING_ACCOUNT_REVIEW_REQUIRED':'Kontoköns producent har ett tidigare sändningsförsök som behöver granskas före schemalagd start.',
    'GG_PROTOCOL_MINING_RELAY_SLOT_REQUIRED':'Välj en annan producentplats för den lokala walletkön än reläets plats.',
    'GG_PROTOCOL_MINING_RELAY_MODE':'Granska ett mottaget relädokument separat för att starta detta arbete.',
    'GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH':'Det valda dokumentet hör till en annan producentplats.',
    'GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY':'Reläet har inga mottagna betalningar redo för detta arbete.',
    'GG_PROTOCOL_MINING_RELAY_REVIEW_REQUIRED':'Reläets producentkö väntar på granskning av ett tidigare sändningsförsök.',
    'GG_PROTOCOL_MINING_ACCOUNT_HEAD_NOT_PAYMENT':'Nästa post i walleten är inte en signerad betalning som den här producenten kan skicka.',
    'GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED':'Nästa betalning ligger redan i ett sändningsförsök. Kontrollera dess kvitto och status före en ny start.',
    'GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED':'Reläanslutningen eller dess mottagna betalningar har ändrats. Granska körningen igen.',
    'GG_PROTOCOL_MINING_FULL_NODE_REQUIRED':'Miningstart kräver din egen anslutna fullnod. Light kan inte starta egen blockproduktion här.',
    'GG_PROTOCOL_MINING_RECONNECTING':'Återanslutning pågår. Invänta verifierade nätverksbevis före miningstart.',
    'GG_PROTOCOL_WORK_DURATION':'Välj en ändlig miningtid mellan 1 och 3600 sekunder.',
    'GG_PROTOCOL_MINING_START_TIME':'Ange en starttid inom tio minuter med formatet TT:MM:SS.',
    'GG_PROTOCOL_MINING_START_MISSED':'Den gemensamma starttiden passerade. Granska en ny starttid.',
    'GG_PROTOCOL_MINING_TERMINAL_DEADLINE':'Terminalens återstående tid räcker inte för hela miningperioden.',
    'GG_PROTOCOL_START_WALLET_TIMEOUT':'Walletens kontobevis blev inte klart i tid för miningstarten.',
    'GG_PROTOCOL_START_CERTIFICATE_TIMEOUT':'Noden fick inget verifierat certifikat i tid för miningstarten.',
    'GG_PROTOCOL_PRODUCER_OPEN_REQUIRED':'Producenten kunde inte öppnas på den här noden.',
    'GG_PROTOCOL_PRODUCER_NOT_REGISTERED':'Producenten saknar verifierad registrering. Ingen registrering skapas av miningknappen.',
    'GG_PROTOCOL_PRODUCER_OWNER':'Producentregistreringen hör till en annan nod eller ägare.',
    'GG_PROTOCOL_WORK_ALREADY_RUNNING':'Mining pågår redan. Stoppa det befintliga arbetet först.',
    'GG_PROTOCOL_STOP_MINING_BEFORE_EXACT_SUBMISSION':'Stoppa kontinuerlig mining före den valda utbetalningens separata engångsarbete.',
    'GG_PROTOCOL_EXACT_BATCH_SINGLE_BLOCK_REQUIRED':'Det valda originalet är för stort för detta engångsflöde. Originalet är bevarat.',
    'GG_PROTOCOL_RECONNECT_SELECTION_REQUIRED':'Välj Anslut som Light eller Anslut som vanlig nod först.',
    'GG_PROTOCOL_RECONNECT_ALREADY_RUNNING':'Återanslutning pågår redan. Kontrollera Status eller välj Koppla från för att avbryta.',
    'GG_PROTOCOL_HOST_VALIDATOR_REQUIRED':'Åtgärden kräver en aktiv validatornod som du äger. Light och vanliga repliker får ingen rösträtt genom parning.',
    'GG_PROTOCOL_HOST_FULL_NODE_REQUIRED':'Åtgärden kräver en aktiv fullnod som du äger.',
    'GG_PROTOCOL_RELAY_REGISTERED_PRODUCER_REQUIRED':'Registrera fullnodens egen producent innan du delar dess anslutningsfil.',
    'GG_PROTOCOL_HOST_SOURCE_CHANGED':'Noden har ändrats. Granska parningen igen.',
    'GG_PROTOCOL_HOST_REVIEW_REQUIRED':'Granska enheten igen före godkännande.',
    'GG_PROTOCOL_JOIN_DISCONNECT_FIRST':'Koppla från noden innan du lägger till nätverket eller den nya enheten.',
    'GG_PROTOCOL_JOIN_REVIEW_REQUIRED':'Granska nätverksunderlaget igen innan du godkänner den nya enheten.',
    'GG_PROTOCOL_JOIN_SOURCE_CHANGED':'Anslutningen har ändrats. Granska nätverksunderlaget igen.',
    'GG_PROTOCOL_JOIN_PREPARED_REQUIRED':'Förberedelsen är inte verifierad. Ingen anslutning startas automatiskt.',
    'GG_PROTOCOL_FULL_NODE_REQUIRED':'Arbetsbeviset kan bara förnyas på producentens egen fulla nod. Light kan inte förnya en annan nods arbete.',
    'GG_PROTOCOL_WORK_RENEWAL_OWNER':'Arbetsbeviset kan bara förnyas på producentens egen fulla nod.',
    'GG_PROTOCOL_PRODUCER_SLOT':'Välj producent 1 eller 2.',
    'GG_PROTOCOL_MINING_COMPUTE':'Välj CPU, GPU eller CPU_GPU.',
    'GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED':'Det finns inget bevarat producentoriginal att förnya här.',
    'GG_PROTOCOL_WORK_RENEWAL_EXISTING_ATTEMPT_REQUIRED':'Förnyelse kräver ett redan försökt producentoriginal med känd lokal försöksmarkering.',
    'GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT':'Det senaste arbetsbeviset gäller fortfarande. Inget nytt sändningsförsök gjordes.',
    'GG_PROTOCOL_WORK_RENEWAL_DUPLICATE_JOB':'Det här arbetet har redan ett försökt sändningsförsök. Kontrollera certifieringen; inget skickas igen automatiskt.',
    'GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW':'Ett tillräckligt nytt arbetsfönster saknas. Vänta på färska nätverksbevis och granska igen.',
    'GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET':'Originalet får inte plats inom den aktuella resursbudgeten. Inget nytt sändningsförsök gjordes.',
    'GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE':'Nätverksbeviset är för gammalt. Vänta på färska bevis och granska igen.',
    'GG_PROTOCOL_WORK_RENEWAL_NOT_NEXT_CORE':'Producentens certifierade följd har ändrats. Kontrollera utfallet och granska igen.',
    'GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED':'Granska producentens arbetsbevis igen före ett nytt uttryckligt godkännande.',
    'GG_PROTOCOL_WORK_RENEWAL_REVIEW_EXPIRED':'Granskningen har gått ut. Ett nytt uttryckligt godkännande krävs.',
    'GG_PROTOCOL_WORK_RENEWAL_REVIEW_CONSUMED':'Granskningen är redan använd. Kontrollera certifieringen innan du gör något mer.',
    'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED':'Arbetsfönstret har ändrats. Granska igen; inget nytt försök sker automatiskt.',
    'GG_PROTOCOL_WORK_RENEWAL_QUEUE_CHANGED':'Plånbokens verifierade kö har ändrats. Granska originalet igen.',
    'GG_PROTOCOL_WORK_RENEWAL_QUEUE_REQUIRED':'Det granskade originalet kan inte kopplas till plånbokens betalningskö.',
    'GG_PROTOCOL_WORK_RENEWAL_SOURCE_CHANGED':'Anslutningen har ändrats. Den gamla granskningen kan inte godkännas.',
    'GG_PROTOCOL_WORK_RENEWAL_CAPACITY':'Gränsen för bevarade arbetsförnyelser är nådd. Inget nytt försök gjordes.',
    'GG_PROTOCOL_WORK_RENEWAL_DEADLINE':'Tidsgränsen för åtgärden nåddes. Kontrollera certifieringen före ett nytt sändningsförsök.',
    'GG_PROTOCOL_WORK_RENEWAL_STOPPED':'Engångsarbetet avbröts. Kontrollera certifieringen; inget återförsök sker automatiskt.',
    'GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED':'Mottagarnodens producentkö behöver åtgärdas. Betalningen har inte signerats eller skickats. Välj en annan betrodd anslutning.',
    'GG_PAYMENT_LOCAL_PRODUCER_BUSY':'Producenten har arbete reserverat. Kontrollera producentkön innan du granskar betalningen igen.',
    'GG_PAYMENT_QUEUED_HEAD_CHANGED':'Betalningen är inte längre först bland producentens osända original. Läs betalningshistoriken igen.',
    'GG_PAYMENT_QUEUED_PRODUCER_REQUIRED':'Noden äger inte producenten som det signerade originalet är bundet till.',
    'GG_PAYMENT_NETWORK_UNVERIFIED':'Aktuella nätverksbevis saknas. Kontrollera anslutningen; ingen ny betalning ska skickas som återhämtning.',
    'GG_PROTOCOL_NO_SAVED_NETWORK':'Ingen betrodd nätverkskonfiguration finns ännu.',
    'GG_PROTOCOL_CHOOSE_NETWORK':'Välj vilket nätverk du vill använda.',
    'GG_PROTOCOL_NETWORK_UNAVAILABLE':'Nätverket kan inte nås just nu. Försök ansluta igen senare.',
    'GG_PROTOCOL_NO_SIGNED_LIGHT_ROUTE':'Nätverket saknar en signerad anslutning för Light.',
    'GG_PROTOCOL_STOP_OWNED_NODE_FIRST':'Koppla från den nuvarande noden innan du byter roll.',
    'GG_LOCAL_TESTNET_NOT_PREPARED':'Ingen befintlig lokal DAGoblin-testkedja hittades.',
    'GG_PROTOCOL_CONNECTION_CANCELLED':'Anslutningen avbröts.',
    'GG_PROTOCOL_CONNECTION_MODE_SETUP_REQUIRED':'Den sparade nätverkskonfigurationen behöver uppdateras från sin ursprungliga nodplan.',
    'GG_NODE_DEVICE_MEMORY_UNAVAILABLE':'Det finns inte tillräckligt med ledigt minne för den inställningen.',
    'GG_PROTOCOL_RECIPIENT_ABSENT':'Mottagarkontot saknas på nätverket. Ingen betalning skickades.',
    'GG_PROTOCOL_RECIPIENT_UNVERIFIABLE':'Mottagaren kan inte verifieras just nu.',
    'GG_PROTOCOL_PAYMENT_REVIEW_REQUIRED':'Granska betalningen igen innan du bekräftar den.',
    'GG_PROTOCOL_PAYMENT_CONNECTION_REQUIRED':'Anslut noden och invänta verifierade nätverksbevis först.',
    'GG_PAYMENT_PRODUCER_OR_RELAY_REQUIRED':'Den här noden saknar en betalningsväg. Välj Light eller konfigurera en egen producent.',
    'GG_PROTOCOL_WALLET_REGISTRATION_INACTIVE':'Walletregistrering är inte aktiverad i nätverkets verifierade regler. Ingen ny wallet skapades.',
    'GG_PROTOCOL_WALLET_POLICY_INACTIVE':'Walletregistrering är inte aktiverad i nätverkets verifierade regler. Ingen ny wallet skapades.',
    'GG_PROTOCOL_WALLET_REVIEW_REQUIRED':'Walletgranskningen gäller inte längre. Registreringen är inte bekräftad.',
    'GG_WALLET_REGISTRATION_INACTIVE':'Walletregistrering är inte aktiverad i nätverkets verifierade regler. Ingen ny wallet skapades.',
    'GG_WALLET_REGISTRATION_EXISTING_OR_PENDING':'Walleten finns redan eller har en väntande registrering. Kontrollera registreringsstatus.',
    'GG_WALLET_REGISTRATION_CONTEXT':'Registreringsgranskningen gäller inte den aktuella anslutningen. Ingen ny bekräftelse görs automatiskt.',
    'GG_WALLET_REGISTRATION_ANCHOR_EXPIRED':'Registreringsutmaningen har gått ut. Ny uttrycklig granskning krävs.',
    'GG_WALLET_REGISTRATION_RENEW_WAIT_ANCHOR':'Väntar på ett nytt certifierat arbetsankare. Kontrollera registreringsstatus senare.',
    'GG_PAYMENT_NETWORK_UNVERIFIED':'Nätverket är inte verifierat i den aktuella anslutningen. Anslut och invänta nätverksbevis först.',
}


def _choose(service, read, write):
    rows = service.dispatch('protocol.connections', {}).get('connections', [])
    if not rows:
        raise ValueError('GG_PROTOCOL_NO_SAVED_NETWORK')
    if len(rows) == 1:
        return rows[0]
    write('Välj nätverk:')
    for index, row in enumerate(rows, 1):
        write(str(index)+'. '+str(row['label'])+' · '+str(row['profile']))
    choice = read('Nummer (Enter avbryter): ').strip()
    if not choice:
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(rows):
        raise ValueError('GG_PROTOCOL_CHOOSE_NETWORK')
    return rows[int(choice)-1]


def _address(row, key='address'):
    value=str(row.get(key) or '')
    return value if not value or value.startswith('0x') else '0x'+value


def _choose_wallet(service, read, write, *, require_ready=False):
    state=service.dispatch('protocol.status',{})
    connection=state.get('connection_state') or (state.get('lan') or {}).get('connection_state')
    if require_ready and (state.get('node_ready') is not True or connection!='CONNECTED'):
        raise ValueError('GG_PROTOCOL_PAYMENT_CONNECTION_REQUIRED')
    rows=[row for row in state.get('own_financial_accounts',[]) if row.get('profile')]
    if not rows:
        write('Ingen egen wallet är tillgänglig. Anslut noden först.')
        return None
    for index,row in enumerate(rows,1):
        write(str(index)+'. '+str(row.get('label') or 'Wallet '+str(index))+' · '+_address(row))
    answer=read('Välj wallet (Enter avbryter): ').strip()
    if not answer:return None
    if not answer.isascii() or not answer.isdigit() or not 1<=int(answer)<=len(rows):
        raise ValueError('GG_PROTOCOL_PAYMENT_WALLET_REQUIRED')
    return rows[int(answer)-1]


def _receipt_verified(value):
    receipt=value.get('receipt') or {}
    height=receipt.get('certificate_height')
    outcome=receipt.get('receipt_outcome') or receipt.get('outcome')
    return (type(height) is int and height>0 and isinstance(outcome,str)
            and bool(outcome)),outcome


def _show_payment(value,write):
    verified,outcome=_receipt_verified(value)
    if (value.get('state')=='CANCELLED' and verified and outcome=='NONCE_CANCELLED'
            and (value.get('receipt') or {}).get('receipt_scope')=='nonce-cancellation'
            and value.get('payments_executed_asserted') is False):
        write('Betalningen avbröts genom verifierad nonce-annullering. Betalningen utfördes inte.')
        return True
    if value.get('state')=='APPLIED' and verified and outcome=='APPLIED':
        write('Betalningen är utförd · verifierat kvitto.')
        return True
    if value.get('state')=='REJECTED' and verified and outcome!='APPLIED':
        write('Betalningen avvisades · verifierat kvitto.')
        return True
    if value.get('state')=='SIGNED_UNSENT':
        write('Signerad · ingen sändning registrerad i den skyddade journalen.')
    elif value.get('state')=='SIGNED_QUEUED':
        write('Signerad · väntar i producentens kö.')
    elif value.get('state')=='UNRESOLVED':
        write('Betalningens utfall är ännu inte verifierat. Kontrollera kvittot; skicka inte igen.')
    else:
        write('Inväntar verifierat betalningskvitto. Ett köbesked betyder inte att betalningen är utförd.')
    return False


def _send_payment(service,read,write):
    wallet=_choose_wallet(service,read,write,require_ready=True)
    if wallet is None:return
    recipient=read('Mottagarens hela 0x-adress (Enter avbryter): ').strip()
    if not recipient:return
    amount=read('Belopp i atomära enheter: ').strip()
    if not amount.isascii() or not amount.isdigit() or amount.startswith('0'):
        raise ValueError('GG_PROTOCOL_PAYMENT_AMOUNT')
    review=service.dispatch('protocol.payment_prepare',{
        'profile':wallet['profile'],'recipient':recipient,'amount_atomic':amount})
    if review.get('state')!='REVIEW' or not review.get('review_id'):
        raise ValueError('GG_PROTOCOL_PAYMENT_REVIEW_REQUIRED')
    write('Från: '+str(review.get('sender') or _address(wallet)))
    write('Till: '+str(review.get('recipient') or recipient))
    write('Belopp: '+str(review.get('amount_atomic',amount))+' atomer')
    write('Nätverksavgift: högst '+str(review.get('max_fee_atomic','Okänd'))+' atomer')
    _confirm_payment_review(service,read,write,wallet['profile'],review)


def _confirm_payment_review(service,read,write,profile,review,*,queued=False):
    prompt=('Skicka det granskade signerade originalet? ja/nej: ' if queued
        else 'Godkänn och skicka denna betalning? ja/nej: ')
    try:
        confirmed=read(prompt).strip().casefold() in ('ja','yes')
    except (EOFError,KeyboardInterrupt):
        try:service.dispatch('protocol.payment_cancel_review',{'review_id':review['review_id']})
        except Exception:pass
        raise
    if not confirmed:
        service.dispatch('protocol.payment_cancel_review',{'review_id':review['review_id']})
        write('Granskningen avbröts. Det signerade originalet ligger kvar i kön.' if queued
            else 'Betalningen avbröts före signering.')
        return
    result=service.dispatch('protocol.payment_confirm',{'review_id':review['review_id']})
    if queued and result.get('transaction_id')!=review['transaction_id']:
        write('Utfallet för det signerade originalet är ännu okänt. Kontrollera kvittot i betalningshistoriken.')
        return
    if _show_payment(result,write):return
    identifier=result.get('transaction_id')
    if not identifier or result.get('state') not in ('SENDING','RELAY_ACCEPTED','OUTCOME_PENDING'):return
    # Observation only. Confirmation/signing/submission is never repeated here.
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        time.sleep(min(1.5,max(0,deadline-time.monotonic())))
        value=service.dispatch('protocol.payment_status',{'profile':profile,'transaction_id':identifier})
        if queued and value.get('transaction_id')!=identifier:
            _show_payment({'state':'UNRESOLVED'},write);return
        verified,_=_receipt_verified(value)
        if verified and value.get('state') in ('APPLIED','REJECTED','CANCELLED'):
            _show_payment(value,write);return
        if value.get('state') in ('SIGNED_UNSENT','SIGNED_QUEUED','UNRESOLVED'):
            _show_payment(value,write);return
    write('Kvittot är ännu inte verifierat. Välj Betalningar/kvitton för att kontrollera senare.')


def _review_queued_payment(service,read,write,profile,original):
    review=service.dispatch('protocol.payment_prepare',{
        'profile':profile,'queued_transaction_id':original['transaction_id']})
    if review.get('state')!='REVIEW' or not review.get('review_id'):
        raise ValueError('GG_PROTOCOL_PAYMENT_REVIEW_REQUIRED')
    if (review.get('queued_original') is not True or review.get('profile')!=profile
            or review.get('transaction_id')!=original['transaction_id']
            or str(review.get('nonce'))!=str(original['nonce'])):
        service.dispatch('protocol.payment_cancel_review',{'review_id':review['review_id']})
        raise ValueError('GG_PAYMENT_QUEUED_HEAD_CHANGED')
    write('Granska väntande signerad betalning')
    for label,field in (('Från','sender'),('Till','recipient'),('TX-hash','transaction_id'),('Nonce','nonce')):
        write(label+' · '+str(review[field]))
    write('Belopp · '+str(review['amount_atomic'])+' atomer')
    write('Nätverksavgift · högst '+str(review['max_fee_atomic'])+' atomer')
    _confirm_payment_review(service,read,write,profile,review,queued=True)


def _start_testnet_validator(service, read, write):
    from backend.application_paths import DEFAULT_DESKTOP_STATE_ROOT
    from backend import gg_local_testnet as testnet
    from backend.gg_financial_protocol import validate_pin

    locations = {testnet.ROOT: 'Terminalens testkedja',
                 DEFAULT_DESKTOP_STATE_ROOT / testnet.ROOT.name: 'GG AI Desktops testkedja'}
    choices = [(root, label) for root, label in locations.items() if (root / 'topology.json').is_file()]
    if not choices:
        raise ValueError('GG_LOCAL_TESTNET_NOT_PREPARED')
    if len(choices) == 1:
        root, label = choices[0]
        write(label)
    else:
        for index, (_, label) in enumerate(choices, 1):
            write(f'{index}. {label}')
        selected = read('Välj testkedja (Enter avbryter): ').strip()
        if selected not in {str(index) for index in range(1, len(choices) + 1)}:
            return
        root, _ = choices[int(selected) - 1]

    role = read('Starta validator A, B, C eller D (Enter avbryter): ').strip().upper()
    if role not in ('A', 'B', 'C', 'D'):
        return
    root = testnet._root(root)
    pin = validate_pin(testnet.read_json(root / 'public' / 'pin.json'))
    state = service.dispatch('protocol.status', {})
    network = state.get('protocol_network') or {}
    service.dispatch('protocol.local_validator_start', {'index': 'ABCD'.index(role),
        'genesis_hash': pin['genesis_hash'], 'expected_generation': network.get('connection_generation', 0),
        'testnet_root': str(root)})
    write(f'Validator {role} startar. Status visar när nätverksbevisen är verifierade.')


def _payment_history(service,read,write):
    wallet=_choose_wallet(service,read,write)
    if wallet is None:return
    cursor=None
    while True:
        args={'profile':wallet['profile'],'limit':10}
        if cursor is not None:args['before_batch']=cursor
        page=service.dispatch('protocol.payment_history',args)
        rows=page.get('payments') or []
        queued=None
        if cursor is None:
            pending=service.dispatch('protocol.payment_history',{'profile':wallet['profile'],'pending_only':True})
            original=pending.get('blocking_original')
            if original:
                kind='betalning' if original['kind']=='PAYMENT' else 'operation'
                write(f"Väntande signerad {kind} · nonce {original['nonce']} · vid certifikat {original['certificate_height']}")
                blocking=pending.get('payments') or []
                if blocking:
                    rows=blocking+[row for row in rows if row.get('transaction_id')!=blocking[0]['transaction_id']]
                    candidate=blocking[0]
                    if (original.get('kind')=='PAYMENT' and original.get('nonce') is not None
                            and str(candidate.get('nonce'))==str(original['nonce'])
                            and candidate.get('state')=='SIGNED_QUEUED' and candidate.get('transaction_id')
                            and candidate.get('profile')==wallet['profile']):
                        queued=candidate
        if not rows:
            write('Inga betalningsoriginal finns på den här sidan.')
            return
        write('Betalningar · välj en rad för att kontrollera kvittot:')
        for index,row in enumerate(rows,1):
            state=row.get('state')
            write(str(index)+'. '+str(row.get('amount_atomic','?'))+' atomer → '+str(row.get('recipient') or '')
                  +' · '+str('I producentens kö' if state=='SIGNED_QUEUED' else state or 'Ej verifierat'))
        next_cursor=page.get('next_before_batch')
        review_option=' · g granska väntande betalning' if queued is not None else ''
        next_option=' · n nästa sida' if next_cursor is not None else ''
        answer=read('Nummer för kvitto'+review_option+next_option+' · Enter tillbaka: ').strip()
        if not answer:return
        if answer.casefold()=='g' and queued is not None:
            _review_queued_payment(service,read,write,wallet['profile'],queued)
            return
        if answer.casefold()=='n' and next_cursor is not None:
            cursor=next_cursor;continue
        if not answer.isascii() or not answer.isdigit() or not 1<=int(answer)<=len(rows):
            write('Välj ett nummer i listan.');continue
        selected=rows[int(answer)-1]
        if not selected.get('transaction_id'):
            write('Betalningen saknar ett läsbart original här.');continue
        value=service.dispatch('protocol.payment_status',{'profile':wallet['profile'],
            'transaction_id':selected['transaction_id'],'search_history':True})
        for label,field in (('TX-hash','transaction_id'),('Från','sender'),('Till','recipient')):
            if value.get(field):write(label+' · '+str(value[field]))
        _show_payment(value,write)
        if value.get('receipt_search')=='PARTIAL':
            write('Inget kvitto i den kontrollerade delen. Välj samma rad för att söka vidare i äldre block.')
        elif value.get('receipt_search')=='NOT_FOUND':
            write('Inget verifierat kvitto hittades i historiken.')


def _wallet_current_network(service,value):
    current=service.dispatch('protocol.status',{})
    contact=current.get('connection_state') or (current.get('lan') or {}).get('connection_state')
    return (current.get('node_ready') is True and contact=='CONNECTED'
            and bool(value.get('genesis_hash')) and value['genesis_hash']==current.get('genesis_hash'))


def _registered_wallet(value,current_network):
    height=value.get('certificate_height')
    return (value.get('state') in ('REGISTERED','REGISTERED_EXISTING')
            and value.get('account_verified') is True and value.get('exists') is True
            and type(height) is int and height>0 and current_network)


def _show_wallet_registration(service,value,write):
    if value.get('address'):write('Walletadress: '+str(value['address']))
    if _registered_wallet(value,_wallet_current_network(service,value)):
        write('Walleten är registrerad · verifierat nätverksbevis.')
        return True
    state=value.get('state')
    if state in ('REGISTERED','REGISTERED_EXISTING'):
        write('Registreringsbeviset är inte verifierat mot den aktuella anslutningen. Anslut till rätt nätverk och kontrollera igen.')
    elif state=='WORK_PENDING':
        write('Engångsarbetet är inte färdigt. Det kan fortsättas uttryckligen; ingen fortsatt mining startas.')
    elif state=='EXPIRED':
        write('Registreringsutmaningen har gått ut. Ny granskning krävs; samma registrering skickas inte igen automatiskt.')
    elif state=='UNRESOLVED':
        write('Registreringens utfall är inte verifierat. Kontrollera status; bekräfta inte samma begäran igen.')
    else:
        write('Inväntar verifierad walletregistrering. Ett köbesked betyder inte att walleten är registrerad.')
    return False


def _observe_wallet_registration(service,value,write):
    if _show_wallet_registration(service,value,write):return value
    profile=value.get('profile')
    if not profile or value.get('state')!='REGISTERING':return value
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        time.sleep(min(1.5,max(0,deadline-time.monotonic())))
        value=service.dispatch('protocol.wallet_status',{'profile':profile})
        if value.get('state') in ('REGISTERED','REGISTERED_EXISTING','WORK_PENDING','EXPIRED','UNRESOLVED'):
            _show_wallet_registration(service,value,write)
            return value
    write('Registreringen är ännu inte verifierad. Välj Walletregistrering/status för att kontrollera senare.')
    return value


def _offer_wallet_work(service,value,read,write):
    if value.get('state')!='WORK_PENDING' or not value.get('profile'):return
    if not _wallet_current_network(service,value):raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    answer=read('Fortsätt det lokala engångsarbetet? ja/nej: ').strip().casefold()
    if answer not in ('ja','yes'):return
    if not _wallet_current_network(service,value):raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    # The core permits this only for the exact protected UNSENT original.
    value=service.dispatch('protocol.wallet_continue',{'profile':value['profile']})
    _observe_wallet_registration(service,value,write)


def _approve_wallet_review(service,review,read,write,*,renewal=None):
    if (review.get('state')!='REVIEW' or not review.get('review_id') or not review.get('profile')
            or review.get('token_fee_atomic')!='0' or review.get('work_is_one_off') is not True
            or review.get('mining_started') is not False or not str(review.get('address') or '').startswith('0x')
            or len(str(review.get('address') or ''))!=66
            or any(c not in '0123456789abcdef' for c in str(review.get('address') or '')[2:])):
        raise ValueError('GG_PROTOCOL_WALLET_REVIEW_REQUIRED')
    if renewal is not None and any(review.get(key)!=renewal.get(key) for key in ('profile','address','genesis_hash')):
        raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
    if not _wallet_current_network(service,review):raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    write(('Samma walletadress: ' if renewal is not None else 'Ny walletadress: ')+str(review['address']))
    write('Tokenavgift: 0. Din enhet gör ett lokalt engångsarbete; ingen fortsatt mining startas.')
    write('Walleten är inte registrerad förrän nätverket har verifierat registreringen.')
    try:
        prompt='Godkänn förnyelsen för samma wallet? ja/nej: ' if renewal is not None else 'Godkänn registreringen av denna wallet? ja/nej: '
        approved=read(prompt).strip().casefold() in ('ja','yes')
    except (EOFError,KeyboardInterrupt):
        try:service.dispatch('protocol.wallet_cancel',{'review_id':review['review_id']})
        except Exception:pass
        raise
    if not approved:
        service.dispatch('protocol.wallet_cancel',{'review_id':review['review_id']})
        write('Registreringen avbröts före bekräftelse.')
        return
    if not _wallet_current_network(service,review):raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    value=service.dispatch('protocol.wallet_confirm',{'review_id':review['review_id']})
    value=_observe_wallet_registration(service,value,write)
    _offer_wallet_work(service,value,read,write)


def _create_wallet(service,read,write):
    label=read('Namn på walleten (Enter avbryter): ').strip()
    if not label:return
    review=service.dispatch('protocol.wallet_prepare',{'label':label})
    _approve_wallet_review(service,review,read,write)


def _offer_wallet_renewal(service,value,read,write):
    if value.get('state')!='EXPIRED' or not value.get('profile'):return
    if not _wallet_current_network(service,value):raise ValueError('GG_PAYMENT_NETWORK_UNVERIFIED')
    answer=read('Förbered en ny granskning för samma wallet? ja/nej: ').strip().casefold()
    if answer not in ('ja','yes'):return
    review=service.dispatch('protocol.wallet_renew_prepare',{'profile':value['profile']})
    _approve_wallet_review(service,review,read,write,renewal=value)


def _wallet_registration_status(service,read,write):
    wallet=_choose_wallet(service,read,write)
    if wallet is None:return
    value=service.dispatch('protocol.wallet_status',{'profile':wallet['profile']})
    value=_observe_wallet_registration(service,value,write)
    if value.get('state')=='EXPIRED':_offer_wallet_renewal(service,value,read,write)
    else:_offer_wallet_work(service,value,read,write)


def _work_target(state):
    network=state.get('protocol_network') or {}
    return (state.get('genesis_hash'),network.get('connection_generation',0),network.get('source_profile'),
        network.get('native_profile'),network.get('node_role'))


def _work_owned_ready(state):
    network=state.get('protocol_network') or {}
    return (network.get('active') is True and bool(network.get('source_profile'))
        and network.get('node_role') in ('REPLICA','VALIDATOR') and state.get('node_ready') is True
        and (state.get('connection_state') or (state.get('lan') or {}).get('connection_state'))=='CONNECTED')


def _renew_producer_work(service,read,write):
    state=service.dispatch('protocol.status',{})
    if not _work_owned_ready(state):raise ValueError('GG_PROTOCOL_FULL_NODE_REQUIRED')
    answer=read('Välj producent 1 eller 2 (Enter avbryter): ').strip()
    if not answer:return
    if answer not in ('1','2'):raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
    compute=read('CPU, GPU eller CPU_GPU (Enter = CPU): ').strip().upper() or 'CPU'
    if compute not in ('CPU','GPU','CPU_GPU'):raise ValueError('GG_PROTOCOL_MINING_COMPUTE')
    review=service.dispatch('protocol.work_renew_review',{'producer_slot':int(answer)-1})
    if (review.get('state')!='WORK_RENEWAL_REVIEW' or not review.get('review_id')
            or type(review.get('payment_count')) is not int or not 0<=review['payment_count']<=50000
            or type(review.get('payment_ids')) is not list or len(review['payment_ids'])!=review['payment_count']
            or any(type(review.get(name)) is not str or not review[name].isascii() or not review[name].isdigit()
                for name in ('total_amount_atomic','max_total_fee_atomic'))
            or review.get('original_core_unchanged') is not True or review.get('payment_signatures_unchanged') is not True
            or review.get('fee_authorizations_unchanged') is not True or review.get('new_payment_signatures') is not False
            or review.get('maximum_additional_broadcasts')!=1 or review.get('automatic_retry') is not False):
        raise ValueError('GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
    identifier=review['review_id']
    def cancel():
        service.dispatch('protocol.work_renew_cancel',{'review_id':identifier})
    try:
        if review.get('original_submission_state')=='LEGACY_UNKNOWN':
            write('Tidigare sändning är okänd. Den verifierade kedjehöjden har passerat det sparade arbetsbevisets sista giltiga höjd.')
        write('Betalningar i samma producentoriginal: '+str(review.get('payment_count','?')))
        write('Sammanlagt belopp: '+str(review.get('total_amount_atomic','?'))+' atomer')
        write('Befintliga avgiftstak: högst '+str(review.get('max_total_fee_atomic','?'))+' atomer sammanlagt')
        write('Beräkning · '+compute.replace('CPU_GPU','CPU + GPU'))
        write('Samma betalnings-ID:n, belopp och signaturer behålls. Ingen ny betalning eller avgiftsauktorisering skapas.')
        write('Du godkänner ett lokalt engångsarbete och högst ett ytterligare sändningsförsök med samma betalningsoriginal. Inga automatiska återförsök.')
        can_queue=review.get('queue_recovery_available') is True
        if can_queue:
            write('Välj kö för att spara återhämtningen för '+str(review['queue_account'])+'. Nästa tidsbegränsade betalningsjobb förnyar beviset vid behov.')
        answer=read('Godkänn detta ytterligare sändningsförsök? ja/nej/kö: ' if can_queue
                    else 'Godkänn detta ytterligare sändningsförsök? ja/nej: ').strip().casefold()
    except (EOFError,KeyboardInterrupt):
        try:cancel()
        except Exception:pass
        raise
    queue=can_queue and answer=='kö'
    if not queue and answer not in ('ja','yes'):
        cancel();write('Granskningen avbröts. Inget nytt sändningsförsök gjordes.');return
    current=service.dispatch('protocol.status',{})
    if not _work_owned_ready(current) or _work_target(current)!=_work_target(state):
        try:cancel()
        except Exception:pass
        raise ValueError('GG_PROTOCOL_WORK_RENEWAL_SOURCE_CHANGED')
    if queue:
        result=service.dispatch('protocol.work_renew_confirm',{'review_id':identifier,'authorize_queue':True})
    else:
        write('Beräknar ett nytt arbetsbevis för samma producentoriginal…')
        result=service.dispatch('protocol.work_renew_confirm',{'review_id':identifier,'attempts':65536,'compute':compute})
    if result.get('state')=='WORK_RENEWAL_QUEUE_AUTHORIZED':
        write('Återhämtningen är sparad. Den används nästa gång du startar ett tidsbegränsat jobb för betalningskön.')
    elif result.get('state') in ('MEMPOOL_ACCEPTED','BROADCAST_PREVIOUSLY_SEEN'):
        write('Inväntar certifiering. Ett köbesked verifierar inte att betalningen är utförd.')
    elif result.get('state')=='BROADCAST_OUTCOME_UNKNOWN':
        write('Sändningsförsöket är registrerat. Utfallet är ännu okänt. Kontrollera betalningens kvitto.')
    elif result.get('state')=='WORK_ATTEMPTS_FINISHED':
        write('Engångsarbetet nådde sin gräns. Inget nytt sändningsförsök gjordes. Ny uttrycklig granskning krävs.')
    elif result.get('state')=='MEMPOOL_REJECTED':
        write('Noden avvisade sändningsförsöket. Utfallet är inte verifierat; kontrollera certifieringen. Inget återförsök sker automatiskt.')
    else:
        write('Utfallet är inte verifierat. Kontrollera betalningens kvitto; inget återförsök sker automatiskt.')


def _join_network(service,read,write):
    bootstrap=read('Betrodd offentlig bootstrap-fil (Enter avbryter): ').strip()
    if not bootstrap:return
    endpoint=read('Betrodd offentlig endpoint-fil (Enter avbryter): ').strip()
    if not endpoint:return
    label=read('Nätverkets namn (Enter = DAGoblin TESTNET): ').strip() or 'DAGoblin TESTNET'
    before=service.dispatch('protocol.status',{})
    review=service.dispatch('protocol.join_review',{'bootstrap_path':bootstrap,'endpoint_path':endpoint,'label':label})
    if (review.get('state')!='JOIN_REVIEW' or not review.get('review_id') or not review.get('label')
            or review.get('environment')!='TESTNET' or review.get('role')!='LIGHT'
            or type(review.get('validator_count')) is not int or review['validator_count']<1
            or review.get('wallet_created') is not False or review.get('node_started') is not False
            or review.get('host_acceptance_required') is not True):
        raise ValueError('GG_PROTOCOL_JOIN_REVIEW_REQUIRED')
    identifier=review['review_id']
    def cancel():service.dispatch('protocol.join_cancel',{'review_id':identifier})
    write('Nätverk: '+str(review['label'])+' · TESTNET · Light')
    write('Validerare i det betrodda underlaget: '+str(review['validator_count']))
    if review.get('local_route_only') is True:
        write('Underlaget pekar på den här datorn. För en annan dator behövs en adress som kan nås därifrån.')
    write('Godkänn att förbereda denna enhet och ett offentligt klientkort. Ingen wallet skapas och ingen nod startas.')
    write('Nätverkets värd måste godkänna klientkortet innan du ansluter.')
    try:approved=read('Godkänn förberedelsen? ja/nej: ').strip().casefold() in ('ja','yes')
    except (EOFError,KeyboardInterrupt):
        try:cancel()
        except Exception:pass
        raise
    if not approved:
        cancel();write('Förberedelsen avbröts. Ingen nod startades.');return
    if _work_target(service.dispatch('protocol.status',{}))!=_work_target(before):
        try:cancel()
        except Exception:pass
        raise ValueError('GG_PROTOCOL_JOIN_SOURCE_CHANGED')
    result=service.dispatch('protocol.join_confirm',{'review_id':identifier})
    if (result.get('state')!='PREPARED' or not result.get('client_card_path') or result.get('role')!='LIGHT'
            or result.get('node_started') is not False or result.get('wallet_created') is not False
            or result.get('private_keys_exported') is not False or result.get('host_acceptance_required') is not True):
        raise ValueError('GG_PROTOCOL_JOIN_PREPARED_REQUIRED')
    write('Enheten är förberedd. Offentligt klientkort: '+str(result['client_card_path']))
    write('Överför bara detta offentliga klientkort till nätverkets värd för godkännande. Privata nycklar exporteras inte.')
    write('Efter värdens godkännande väljer du Anslut som Light i menyn. Ingen anslutning har startats automatiskt.')


def _host_validator(service):
    state=service.dispatch('protocol.status',{});network=state.get('protocol_network') or {}
    if network.get('active') is not True or network.get('node_role') not in ('VALIDATOR','REPLICA'):
        raise ValueError('GG_PROTOCOL_HOST_FULL_NODE_REQUIRED')
    return state


def _host_options(read):
    values={}
    bootstrap=read('Offentlig bootstrap-fil (Enter = sparat startunderlag): ').strip()
    host=read('Värdens IP-adress (Enter = nodens befintliga adress): ').strip()
    port=read('Port (Enter = befintlig port, annars 51830): ').strip()
    if bootstrap:values['bootstrap_path']=bootstrap
    if host:values['host']=host
    if port and (not port.isascii() or not port.isdigit() or not 1<=int(port)<=65535):
        raise ValueError('GG_PROTOCOL_HOST_REVIEW_REQUIRED')
    if port:values['port']=int(port)
    return values


def _show_host_files(value,write):
    for key,label in (('bootstrap_path','Offentlig bootstrap-fil: '),('endpoint_path','Offentlig endpoint-fil: ')):
        if value.get(key):write(label+str(value[key]))
    if value.get('local_route_only') is True:
        write('Adressen gäller bara den här datorn. En annan enhet behöver en adress som kan nås därifrån.')


def _approve_host_pair(service,review,before,read,write):
    if (review.get('state')!='HOST_PAIR_REVIEW' or not review.get('review_id') or not review.get('label')
            or not (review.get('role')=='LIGHT' or review.get('mode')=='REMOVE' and review.get('role')=='EXISTING')
            or review.get('mode') not in ('ADD','REMOVE')
            or review.get('no_consensus_authority') is not True):
        raise ValueError('GG_PROTOCOL_HOST_REVIEW_REQUIRED')
    identifier=review['review_id']
    def cancel():service.dispatch('protocol.host_pair_cancel',{'review_id':identifier})
    write(('Ta bort: ' if review['mode']=='REMOVE' else 'Para: ')+str(review['label'])
        +(' · Light' if review['role']=='LIGHT' else ' · Konfigurerad klient'))
    for key,label in (('wallet_creation_allowed','Skapa wallet'),('payments_allowed','Skicka betalningsoriginal')):
        value=review.get(key);write(label+': '+('tillåtet' if value is True else 'inte tillåtet' if value is False else 'inte angivet i granskningen'))
    write('Enheten får ingen konsensusbehörighet eller rösträtt.')
    if review.get('relay_restart_required') is True:
        write('Bevisreläet behöver öppnas om. GG och fullnoden startas inte om.')
    if review.get('local_route_only') is True:
        write('Adressen gäller bara den här datorn. För en annan enhet behövs en nåbar adress.')
    try:approved=read('Godkänn denna ändring? ja/nej: ').strip().casefold() in ('ja','yes')
    except (EOFError,KeyboardInterrupt):
        try:cancel()
        except Exception:pass
        raise
    if not approved:cancel();write('Granskningen avbröts.');return
    if _work_target(_host_validator(service))!=_work_target(before):
        try:cancel()
        except Exception:pass
        raise ValueError('GG_PROTOCOL_HOST_SOURCE_CHANGED')
    result=service.dispatch('protocol.host_pair_confirm',{'review_id':identifier})
    if result.get('no_consensus_authority') is not True:raise ValueError('GG_PROTOCOL_HOST_REVIEW_REQUIRED')
    if result.get('state')=='PAIRED' and result.get('relay_ready') is True:write('Enheten är parad. Den kan ansluta som Light med sina offentliga anslutningsfiler.')
    elif result.get('state')=='REMOVED':write('Enhetens parning har tagits bort.')
    elif result.get('state') in ('PAIRING_RELAY_UNAVAILABLE','PAIRED'):write('Ändringen är sparad, men bevisreläet är inte tillgängligt. Anslutningen är inte klar.')
    else:write('Parningens utfall är inte verifierat. Kontrollera listan över parade enheter.')
    _show_host_files(result,write)


def _pair_host_client(service,read,write):
    before=_host_validator(service)
    path=read('Signerad offentlig klientfil (Enter avbryter): ').strip()
    if not path:return
    values=_host_options(read);values['client_card_path']=path
    _approve_host_pair(service,service.dispatch('protocol.host_pair_review',values),before,read,write)


def _remove_host_client(service,read,write):
    before=_host_validator(service);clients=service.dispatch('protocol.host_clients',{}).get('clients') or []
    if not clients:write('Inga parade enheter finns.');return
    for index,row in enumerate(clients,1):
        role='Konfigurerad klient' if row.get('role')=='EXISTING' else 'Light' if row.get('role')=='LIGHT' else 'Klient'
        write(str(index)+'. '+str(row.get('label') or 'Enhet')+' · '+role)
    answer=read('Välj enhet att ta bort (Enter avbryter): ').strip()
    if not answer:return
    if not answer.isascii() or not answer.isdigit() or not 1<=int(answer)<=len(clients):raise ValueError('GG_PROTOCOL_HOST_REVIEW_REQUIRED')
    review=service.dispatch('protocol.host_remove_review',{'client_id':clients[int(answer)-1]['id']})
    _approve_host_pair(service,review,before,read,write)


def _export_host_invite(service,read,write):
    _host_validator(service)
    result=service.dispatch('protocol.host_invite_export',_host_options(read))
    if (result.get('state')!='INVITATION_EXPORTED' or result.get('listener_started') is not False
            or not result.get('bootstrap_path') or not result.get('endpoint_path')):
        raise ValueError('GG_PROTOCOL_HOST_REVIEW_REQUIRED')
    _show_host_files(result,write)
    write('Ingen anslutning startades. Ge dessa två offentliga filer till den nya enheten. Para sedan dess offentliga klientkort via Para ny enhet.')


_RECONNECT_ACTIVE=frozenset({'WAITING','RETIRING','CONNECTING','VERIFYING'})


def _show_reconnection(state,write):
    network=state.get('protocol_network') or {};recovery=network.get('reconnection') or {};phase=recovery.get('state')
    if not phase or phase=='IDLE':return False
    labels={'WAITING':'väntar','RETIRING':'stänger föregående anslutning','CONNECTING':'ansluter',
        'VERIFYING':'verifierar nätverksbevis','RESTORED':'återställd','FAILED':'misslyckades','CANCELLED':'avbruten'}
    ready=(state.get('node_ready') is True
        and (state.get('connection_state') or (state.get('lan') or {}).get('connection_state'))=='CONNECTED')
    description=labels.get(phase,'inväntar verifiering')
    if phase=='RESTORED' and not ready:description='inväntar verifierade nätverksbevis'
    write(('Automatisk återanslutning' if recovery.get('automatic') is True else 'Återanslutning')
        +' · försök '+str(recovery.get('attempt',0))+' av '+str(recovery.get('max_attempts',3))+' · '+description)
    return phase in _RECONNECT_ACTIVE


def _reconnect(service,write):
    state=service.dispatch('protocol.status',{});network=state.get('protocol_network') or {}
    if (network.get('reconnection') or {}).get('state') in _RECONNECT_ACTIVE:
        _show_reconnection(state,write);write('Återanslutning pågår redan. Inget extra försök köades.');return
    selected=network.get('connection') or {};role=selected.get('role') or network.get('node_role')
    if not selected.get('connection_id') or role not in ('LIGHT','REPLICA') or network.get('node_role')=='VALIDATOR':
        raise ValueError('GG_PROTOCOL_RECONNECT_SELECTION_REQUIRED')
    service.dispatch('protocol.reconnect',{'connection':selected['connection_id'],'role':role,
        'expected_generation':network.get('connection_generation',0)})
    write('Återanslutning begärd för samma sparade nätverk. Status visar när nya nätverksbevis är verifierade.')


def _mining_identity(service):
    runtime=service._protocol();node=runtime.node
    return (runtime,runtime.owner,node,getattr(node,'_node',None),getattr(runtime,'_connection_generation',0))


def _mining_same(service,source):
    current=_mining_identity(service)
    if any(current[index] is not source[index] for index in range(4)) or current[4]!=source[4]:
        raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')


def _mining_review(service,slot,duration,compute='CPU',*,produce_empty=True,account_profile=None,include_relay=False,
                   relay_document_hash=None,start_at_unix_ms=None):
    if type(slot) is not int or slot not in (0,1):raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
    if type(duration) is not int or not 1<=duration<=3600:raise ValueError('GG_PROTOCOL_WORK_DURATION')
    if compute not in ('CPU','GPU','CPU_GPU'):raise ValueError('GG_PROTOCOL_MINING_COMPUTE')
    if type(produce_empty) is not bool or type(include_relay) is not bool:raise ValueError('GG_PROTOCOL_WORK_MODE')
    relay_only=relay_document_hash is not None
    if relay_only:
        if produce_empty or account_profile is not None or include_relay:
            raise ValueError('GG_PROTOCOL_MINING_RELAY_MODE')
        from backend.gg_financial_protocol import _hash
        _hash(relay_document_hash)
    elif account_profile is not None and produce_empty or include_relay and account_profile is None:
        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_MODE')
    if start_at_unix_ms is not None:
        from backend.gg_protocol_runtime import mining_start_delay_ns
        if produce_empty or account_profile is None and not relay_only:
            raise ValueError('GG_PROTOCOL_MINING_SCHEDULE_SCOPE')
        mining_start_delay_ns(start_at_unix_ms)
    from backend.gg_protocol_producer import _verified_registry_record

    with service._lock:
        source=_mining_identity(service)
        with source[0]._control:
            state=service.dispatch('protocol.status',{});network=state.get('protocol_network') or {}
            if (network.get('reconnection') or {}).get('state') in _RECONNECT_ACTIVE:
                raise ValueError('GG_PROTOCOL_MINING_RECONNECTING')
            if (not _work_owned_ready(state) or source[1] is None or source[2] is None
                    or getattr(source[2],'owner',None) is not source[1]
                    or getattr(source[2],'role',None) not in ('REPLICA','VALIDATOR')):
                raise ValueError('GG_PROTOCOL_MINING_FULL_NODE_REQUIRED')
            owner,node=source[1:3]
            keys=owner.descriptor()['public_keys']
            account_source=source[0]._mining_account_source(account_profile,slot) if account_profile is not None else None
            relay_source=None
            if relay_only:
                relay_source=source[0]._mining_relay_source(None,document_hash=relay_document_hash)
                if relay_source[:2]!=(slot,keys[slot+1]):raise ValueError('GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH')
            elif include_relay:
                relay_source=source[0]._mining_relay_source(slot)
                if relay_source[0]==slot and any(
                        entry.public_address()==account_source[0].public_address() for entry in relay_source[3]):
                    raise ValueError('GG_PROTOCOL_SHARED_CREATOR_WALLET_CONFLICT')
            slots=(slot,relay_source[0]) if include_relay and relay_source[0]!=slot else (slot,)
            for producer_slot in slots:
                packet,verified=node.selected_verification('registry',{'namespace':'producers','key':keys[producer_slot+1]})
                registration=_verified_registry_record(verified)['invite']['body']
                if registration['owner_peer_key']!=keys[0] or registration['node_key']!=node.node_key:
                    raise ValueError('GG_PROTOCOL_PRODUCER_OWNER')
            queue_options={'packet':packet}
            if start_at_unix_ms is not None and relay_source is not None and len(relay_source[3])==1:
                queue_options['require_relay_prefix']=True
            queue_counts=(source[0]._mining_queue_review(account_source,slot,relay_source,**queue_options)
                if account_source is not None or relay_source is not None else {})
            if start_at_unix_ms is not None and account_source is not None and not queue_counts['account_eligible_payments']:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT')
            _mining_same(service,source)
            review={'mode':'PRODUCER','source':source,'target':_work_target(state),'producer_slot':slot,
                'duration_seconds':duration,'compute':compute,'produce_empty':produce_empty,
                'account_profile':account_profile,'account_source':account_source,'relay_source':relay_source,
                'relay_document_hash':relay_document_hash,**queue_counts}
            if start_at_unix_ms is not None:
                review['start_at_unix_ms']=start_at_unix_ms
            if relay_only or include_relay and relay_source[0]==slot:
                entry,=relay_source[3]
                first=int(entry._body['first_nonce']);end=int(entry._body['end_nonce'])
                review.update(relay_sender=format_address(entry.public_address()),
                    relay_payment_count=end-first,relay_first_nonce=str(first),relay_last_nonce=str(end-1))
            return review


def _mining_start(service,review):
    with service._lock:
        _mining_same(service,review['source'])
        with review['source'][0]._control:
            compute=review.get('compute','CPU')
            relay_source=review.get('relay_source')
            relay_document_hash=review.get('relay_document_hash')
            fresh=_mining_review(service,review['producer_slot'],review['duration_seconds'],compute,
                produce_empty=review.get('produce_empty',True),account_profile=review.get('account_profile'),
                include_relay=relay_source is not None and relay_document_hash is None,
                relay_document_hash=relay_document_hash,start_at_unix_ms=review.get('start_at_unix_ms'))
            _mining_same(service,review['source'])
            if fresh['target']!=review['target']:raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
            if fresh['account_source']!=review.get('account_source'):
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
            if relay_source is not None:
                current=fresh['relay_source']
                if (current[:2]!=relay_source[:2] or any(a is not b for a,b in zip(current[2],relay_source[2]))
                        or len(current[3])!=len(relay_source[3])
                        or any(a is not b for a,b in zip(current[3],relay_source[3]))):
                    raise ValueError('GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED')
            queue_minimums={}
            if 'start_at_unix_ms' in review:
                if fresh['account_source'] is not None:
                    minimum=review['account_eligible_payments']
                    if fresh['account_eligible_payments']<minimum:
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT')
                    queue_minimums['minimum_account_payments']=minimum
                if relay_source is not None and len(relay_source[3])==1:
                    minimum=review['relay_remaining_payment_count']
                    if fresh['relay_remaining_payment_count']<minimum:
                        raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_TOO_SHORT')
                    queue_minimums['minimum_relay_payments']=minimum
            service.dispatch('protocol.producer_open',{})
            _mining_same(service,review['source'])
            args={'producer_slot':review['producer_slot'],'duration_seconds':review['duration_seconds']}
            if compute!='CPU':args['compute']=compute
            if not fresh['produce_empty']:args['produce_empty']=False
            if fresh['account_source'] is not None:
                args.update(account_profile=fresh['account_profile'],account_nonce_limit=fresh['account_source'][1])
            if relay_document_hash is not None:args['relay_document_hash']=relay_document_hash
            elif relay_source is not None:args['include_relay']=True
            if 'start_at_unix_ms' in fresh:args['start_at_unix_ms']=fresh['start_at_unix_ms']
            return service.dispatch('protocol.mine_start',{**args,**queue_minimums})


def _mining_stop(service,source,command='protocol.mine_stop'):
    with service._lock:
        _mining_same(service,source)
        with source[0]._control:
            _mining_same(service,source)
            return service.dispatch(command,{})


_MINING_WAITS={
    'WAITING_FOR_SCHEDULED_START':'Inväntar den gemensamma starttiden.',
    'WAIT_FOR_CERTIFIED_WORK_WINDOW':'Inväntar ett certifierat arbetsfönster.',
    'APPROVED_ACCOUNT_QUEUE_COMPLETE':'Kön har nått den godkända gränsen. Se kvitton för utfallet.',
    'WAITING_FOR_PROTOCOL_OPERATION':'Betalningskön inväntar en tidigare walletoperation.',
    'PAUSED_SELECTED_REJECTION':'En betalning avvisades. Kön väntar på granskning.',
    'WORK_EXCEEDS_RESOURCE_BUDGET':'Resursbudgeten rymmer för närvarande inget betalningsblock.',
    'WAITING_FOR_CREATOR_SELECTION':'Inväntar certifiering av producentens befintliga original.',
    'WAITING_FOR_EXISTING_CREATOR_CORES':'Inväntar producentens redan sparade block.',
    'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED':'Arbetsbeviset har gått ut. Uttrycklig granskning krävs.',
    'REVIEW_REQUIRED':'Producentens väntande original behöver granskas.',
    'REJECTED_REQUIRES_REVIEW':'Arbetet avvisades och behöver granskas.',
}


def mining_wait_rows(network):
    statuses=network.get('worker_producer_states')
    rows=[]
    if isinstance(statuses,dict):
        for slot in ('0','1'):
            entry=statuses.get(slot)
            state=entry.get('state') if isinstance(entry,dict) else None
            if isinstance(state,str) and state:
                text=_MINING_WAITS.get(state,'Arbetet väntar på kärnans nästa steg.')
                rows.append(f'Producent {int(slot)+1} · {text}')
    if rows:return rows
    state=network.get('worker_wait')
    return [_MINING_WAITS.get(state,'Arbetet väntar på kärnans nästa steg.')] if isinstance(state,str) and state else []


def _show_mining(value,write):
    network=value.get('protocol_network') or {}
    if network.get('worker_wait')!='WAITING_FOR_SCHEDULED_START':
        write('Mining pågår.' if network.get('worker_active') is True else 'Mining är inte aktiv.')
    for row in mining_wait_rows(network):write(row)
    if network.get('last_error'):write(MESSAGES.get(network['last_error'],'Mining rapporterar ett fel. Kontrollera nodens och producentens status.'))
    write('Arbetsstatus är inte ett kvitto på utbetald belöning.')


def _mining_start_time(text):
    if not text:return None
    try:
        clock=datetime.strptime(text,'%H:%M:%S').time()
    except ValueError:
        raise ValueError('GG_PROTOCOL_MINING_START_TIME') from None
    if clock.isoformat()!=text:raise ValueError('GG_PROTOCOL_MINING_START_TIME')
    now=datetime.now()
    start=datetime.combine(now.date(),clock)
    if start<=now:start+=timedelta(days=1)
    return int(start.timestamp()*1000)


def _start_mining(service,read,write):
    slot=read('Välj producent 1 eller 2, eller R för relädokument (Enter avbryter): ').strip().casefold()
    if not slot:return
    if slot not in ('1','2','r'):raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
    state=service.dispatch('protocol.status',{})
    network=state.get('protocol_network') or {}
    relay=network.get('proof_relay') or {}
    relay_document_hash=None
    if slot=='r':
        relay_slot=relay.get('producer_slot');relay_key=relay.get('producer_key')
        if (relay.get('active') is not True or relay.get('accounts_enabled') is not True
                or type(relay_slot) is not int or relay_slot not in (0,1) or not relay_key):
            raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY')
        assigned=next((row for row in network.get('account_drains',[]) if row.get('producer_key')==relay_key),None)
        documents=[row for row in (network.get('receiver_inbox') or {}).get('documents',[])
            if row.get('producer_key')==relay_key and row.get('receiver_paused_nonce') is None
            and row.get('state') in ('DURABLE_ORIGINALS','WAITING_FOR_EARLIER_NONCE')
            and (assigned is None or row.get('profile')==assigned.get('profile'))]
        if not documents:raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY')
        for index,row in enumerate(documents,1):
            write(f'{index}. Dokument från {format_address(row["sender"])} · nästa nonce {row["next_signing_nonce"]}')
        selected=read('Välj exakt ett mottaget dokument (Enter avbryter): ').strip()
        if not selected:return
        if not selected.isascii() or not selected.isdigit() or not 1<=int(selected)<=len(documents):
            raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY')
        relay_document_hash=documents[int(selected)-1]['document_hash']
        slot=str(relay_slot+1)
    duration=read('Miningtid i sekunder, 1–3600 (Enter = 60): ').strip() or '60'
    if not duration.isascii() or not duration.isdigit():raise ValueError('GG_PROTOCOL_WORK_DURATION')
    account_profile=None
    wallets=_pool_wallets(state) if relay_document_hash is None else []
    if wallets:
        for index,row in enumerate(wallets,1):
            write(str(index)+'. '+str(row.get('label') or row['profile']))
        selected=read('Signerad kö från wallet (Enter använder standardläget): ').strip()
        if selected:
            if not selected.isascii() or not selected.isdigit() or not 1<=int(selected)<=len(wallets):
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REQUIRED')
            account_profile=wallets[int(selected)-1]['profile']
    local_slot=int(slot)-1
    include_relay=False;compute='CPU'
    if account_profile is not None and relay.get('accounts_enabled') is True and (
            relay.get('producer_slot')==1-local_slot
            or relay.get('producer_slot')==local_slot and relay.get('auto_forward') is False):
        include_relay=read('Kör även reläets mottagna betalningar? ja/nej: ').strip().casefold() in ('ja','yes')
    start_at=None
    if account_profile is not None or relay_document_hash is not None:
        compute=read('CPU, GPU eller CPU_GPU (Enter = CPU): ').strip().upper() or 'CPU'
        start_at=_mining_start_time(read('Gemensam start TT:MM:SS (Enter = direkt): ').strip())
    review=_mining_review(service,local_slot,int(duration),compute,
        produce_empty=account_profile is None and relay_document_hash is None,
        account_profile=account_profile,include_relay=include_relay,relay_document_hash=relay_document_hash,start_at_unix_ms=start_at)
    write('Starta mining på denna fullnod · producent '+slot+' · '+duration+' sekunder · '+compute+'.')
    if start_at is not None:write('Gemensam start '+time.strftime('%H:%M:%S',time.localtime(start_at/1000))+'.')
    if account_profile is not None:
        count=format(review['account_eligible_payments'],',').replace(',',' ')
        write(f'Redan signerade betalningar från {account_profile} · {count} redo för mining.')
        write('Noden försöker förnya utgångna arbetsbevis för samma signerade original under körningen.')
    if relay_document_hash is not None:
        write(f'Ett mottaget dokument från {review["relay_sender"]} med {review["relay_payment_count"]} signerade betalningar · '
            f'nonce {review["relay_first_nonce"]}–{review["relay_last_nonce"]} · {compute}.')
    if include_relay:
        relay_slot,_,_,entries=review['relay_source']
        if relay_slot==local_slot:
            write('Wallet och relä använder samma producent och växlar vid certifierad blockgräns.')
            write(f'Relädokument från {review["relay_sender"]} · {review["relay_payment_count"]} betalningar · '
                f'nonce {review["relay_first_nonce"]}–{review["relay_last_nonce"]} · {compute}.')
        else:
            write('Producent '+str(relay_slot+1)+' kör '+str(len(entries))+' mottagna betalningsdokument. Delad beräkning med '+compute+'.')
    if 'relay_remaining_payment_count' in review:
        remaining=format(review['relay_remaining_payment_count'],',').replace(',',' ')
        write(f'Kvar i reläkön · {remaining} betalningar.')
    if read('Godkänn denna ändliga miningstart? ja/nej: ').strip().casefold() not in ('ja','yes'):
        write('Miningstarten avbröts.');return
    _show_mining(_mining_start(service,review),write)


def _pool_wallets(state):
    return [row for row in state.get('own_financial_accounts',[]) if row.get('profile') and row.get('local') is True
        and row.get('exists') is True and row.get('state')=='BOUND' and type(row.get('certificate_height')) is int
        and row['certificate_height']>0 and row.get('verification_scope')=='SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY']


def _pool_terms(info):
    return {key:info.get(key) for key in ('pool_name','commission_bps','operator_address','reward_address',
        'payout_address','offer_hash','producer_key','server_key','reviewed_terms','terms_enforcement')}


def _pool_work_review(service,profile,duration):
    if type(duration) is not int or not 1<=duration<=3600:raise ValueError('GG_PROTOCOL_WORK_DURATION')
    with service._lock:
        source=_mining_identity(service)
        with source[0]._control:
            state=service.dispatch('protocol.status',{});network=state.get('protocol_network') or {}
            if (network.get('reconnection') or {}).get('state') in _RECONNECT_ACTIVE:raise ValueError('GG_PROTOCOL_MINING_RECONNECTING')
            if (network.get('active') is not True or network.get('node_role')!='LIGHT' or state.get('node_ready') is not True
                    or (state.get('connection_state') or (state.get('lan') or {}).get('connection_state'))!='CONNECTED'
                    or source[1] is None or source[2] is None or getattr(source[2],'owner',None) is not source[1]
                    or getattr(source[2],'role',None)!='LIGHT'):raise ValueError('GG_PROTOCOL_POOL_LIGHT_REQUIRED')
            wallet=next((row for row in _pool_wallets(state) if row['profile']==profile),None)
            account=source[0].accounts.get(profile)
            if wallet is None or account is None:raise ValueError('GG_PROTOCOL_POOL_WALLET_REQUIRED')
            address=_address({'address':account.public_address()})
            if address!=_address(wallet):raise ValueError('GG_PROTOCOL_POOL_REVIEW_CHANGED')
            info=service.dispatch('protocol.pool_info',{'account_profile':profile})
            if (info.get('state')!='POOL_INFO_VERIFIED' or info.get('reviewed_terms') is not True
                    or info.get('terms_enforcement')!='SIGNED_OPERATOR_PROMISE' or info.get('payout_address')!=_address(wallet)
                    or type(info.get('commission_bps')) is not int or not 0<=info['commission_bps']<=10000
                    or type(info.get('offer_hash')) is not str or len(info['offer_hash'])!=64
                    or any(c not in '0123456789abcdef' for c in info['offer_hash'])):raise ValueError('GG_PROTOCOL_POOL_REVIEW_CHANGED')
            _mining_same(service,source)
            return {'mode':'POOL','source':source,'target':_work_target(state),'account':account,'account_profile':profile,
                'wallet_address':address,'duration_seconds':duration,'pool':info,'terms':_pool_terms(info)}


def _pool_work_start(service,review):
    with service._lock:
        _mining_same(service,review['source'])
        with review['source'][0]._control:
            state=service.dispatch('protocol.status',{});network=state.get('protocol_network') or {}
            if (network.get('reconnection') or {}).get('state') in _RECONNECT_ACTIVE:raise ValueError('GG_PROTOCOL_MINING_RECONNECTING')
            account=review['source'][0].accounts.get(review['account_profile'])
            wallet=next((row for row in _pool_wallets(state) if row['profile']==review['account_profile']),None)
            if (_work_target(state)!=review['target'] or account is not review['account'] or wallet is None
                    or _address(wallet)!=review['wallet_address']
                    or _address({'address':account.public_address()})!=review['wallet_address']):
                raise ValueError('GG_PROTOCOL_POOL_REVIEW_CHANGED')
            # The shared start re-verifies fresh wallet membership and the
            # exact signed offer. No extra pool_info or job is requested here.
            return service.dispatch('protocol.pool_work_start',{'account_profile':review['account_profile'],
                'duration_seconds':review['duration_seconds'],'attempts':65536,'expected_pool':review['pool']['offer_hash']})


def _show_pool_work(value,write):
    worker=(value.get('protocol_network') or {}).get('pool_worker') or {}
    write('Poolarbete pågår.' if worker.get('state')=='RUNNING' else 'Poolarbete är inte aktivt.')
    write('Andelar funna: '+str(worker.get('shares_found',0))+' · bevarade: '+str(worker.get('shares_retained',0))
        +' · nätverksarbete funnet: '+str(worker.get('network_work_found',0)))
    if worker.get('last_error'):write(MESSAGES.get(worker['last_error'],'Poolarbetet rapporterar ett fel. Kontrollera poolens och anslutningens status.'))
    write('Andelar är inte pengar eller ett kvitto på utbetalning.')


def _start_pool_work(service,read,write):
    state=service.dispatch('protocol.status',{})
    if (state.get('protocol_network') or {}).get('node_role')!='LIGHT':raise ValueError('GG_PROTOCOL_POOL_LIGHT_REQUIRED')
    wallets=_pool_wallets(state)
    if not wallets:raise ValueError('GG_PROTOCOL_POOL_WALLET_REQUIRED')
    for index,row in enumerate(wallets,1):write(str(index)+'. '+str(row.get('label') or 'Wallet')+' · '+_address(row))
    answer=read('Välj egen verifierad wallet (Enter avbryter): ').strip()
    if not answer:return
    if not answer.isascii() or not answer.isdigit() or not 1<=int(answer)<=len(wallets):raise ValueError('GG_PROTOCOL_POOL_WALLET_REQUIRED')
    duration=read('Poolarbetstid i sekunder, 1–3600 (Enter = 60): ').strip() or '60'
    if not duration.isascii() or not duration.isdigit():raise ValueError('GG_PROTOCOL_WORK_DURATION')
    review=_pool_work_review(service,wallets[int(answer)-1]['profile'],int(duration));info=review['pool'];bps=info['commission_bps']
    write('Pool: '+str(info['pool_name'])+' · provision: '+str(bps//100)+','+str(bps%100).zfill(2)+' % · '+duration+' sekunder')
    write('Utbetalningswallet: '+str(info['payout_address']))
    write('Operatörens konto: '+str(info['operator_address'])+' · poolens belöningskonto: '+str(info['reward_address']))
    write('Villkoren är operatörens signerade löfte. Operatören ansvarar för utbetalningen; den är inte automatisk eller garanterad. Andelar är inte pengar.')
    if read('Godkänn detta ändliga poolarbete? ja/nej: ').strip().casefold() not in ('ja','yes'):
        write('Poolstarten avbröts.');return
    _show_pool_work(_pool_work_start(service,review),write)


def certified_rule_label(network):
    version=network.get('certified_rule_version')
    if type(version) is str and 1<=len(version)<=19 and version.isascii() and version.isdecimal() and version[0]!='0':
        return 'v'+version
    return ''


def resource_rows(resources):
    """Describe the selected node's resource facts for both terminal views."""
    if not isinstance(resources, dict):
        return []
    requested = resources.get('requested') or {}
    applied = resources.get('applied') or {}
    kernel = resources.get('kernel') or {}
    group = kernel.get('group') or {}
    rows = []
    verified_group = (kernel.get('verified') is True and group.get('verified') is True
                      and group.get('cpu_rate_scope') == 'THIS_OWNED_NODE_NATIVE_SDK_CHILDREN')
    cpu = group.get('cpu_rate_percent')
    basis_points = requested.get('owner_cpu_basis_points')
    if verified_group and group.get('provider') == 'WINDOWS_JOB_OBJECT' and type(cpu) in (int, float) and 0 < cpu <= 100:
        enclosing = group.get('enclosing_cpu_rate_percent')
        if type(enclosing) in (int, float) and 0 < enclosing < 100:
            rows.append(('CPU-tak · yttre grupp', f'{enclosing:g} %'))
            rows.append(('SDK-tak · relativt', f'{cpu:g} %'))
        else:
            rows.append(('CPU-tak · nodgrupp', f'{cpu:g} %'))
    elif verified_group and group.get('provider') == 'OWNED_PROCESS_REGISTRY':
        rows.append(('CPU-tak · nodgrupp', 'Saknas'))
    elif type(basis_points) is int and 0 < basis_points <= 10000:
        rows.append(('Begärt CPU-tak', f'{basis_points/100:g} %'))
    parallelism = applied.get('go_max_procs')
    if resources.get('native_attested') is True and type(parallelism) is int and parallelism > 0:
        rows.append(('Go · samtidighet', str(parallelism)))
    if kernel.get('verified') is True:
        group_memory = group.get('owner_aggregate_memory_bytes')
        memory = kernel.get('memory_bytes')
        data = kernel.get('data_bytes')
        if verified_group and group.get('owner_aggregate_memory_enforced') is True and type(group_memory) is int and group_memory > 0:
            rows.append(('Minnestak · nodgrupp', f'{group_memory/1048576:g} MiB'))
        elif type(memory) is int and memory > 0:
            rows.append(('Minnestak · per process', f'{memory/1048576:g} MiB'))
        elif type(data) is int and data > 0:
            rows.append(('Datasegment · per process', f'{data/1048576:g} MiB'))
    return rows


def run(service, *, read=input, write=print):
    """Keep the exact same service/session alive between menu selections."""
    while True:
        write('\nGG NÄTVERK\n1. Anslut som Light\n2. Anslut som vanlig nod\n3. Status\n4. Mina wallets\n5. Resursinställningar\n6. Koppla från\n7. Öppna terminalvyn\n8. Kontrollera mottagaradress\n9. Skicka tokens\n10. Betalningar/kvitton\n11. Skapa wallet\n12. Walletregistrering/status\n13. Förnya producentens arbetsbevis\n14. Lägg till nätverk / ny enhet\n15. Para ny enhet\n16. Ta bort parad enhet\n17. Skapa anslutningsfiler\n18. Återanslut\n19. Starta mining\n20. Stoppa mining\n21. Starta Light-poolarbete\n22. Stoppa Light-poolarbete\n23. Min pool / utbetalningar\n24. Registrera egen producent\n25. Nätverksstyrning / förslag\n26. Starta befintlig testnätsvalidator\n27. Öppna sparat relä\n0. Avsluta')
        try:
            choice = read('Välj nummer: ').strip()
            if choice == '0':
                return 'EXIT'
            if choice == '7':
                return 'TUI'
            if choice in ('1','2'):
                network = _choose(service, read, write)
                if network is None:
                    continue
                role = 'LIGHT' if choice == '1' else 'REPLICA'
                write('Ansluter som '+('Light' if role == 'LIGHT' else 'vanlig nod')+'…')
                service.dispatch('protocol.connect', {'connection':network['id'], 'role':role})
                write('Noden har startats. Status visar när aktuella nätverksbevis har verifierats.')
            elif choice == '3':
                state = service.dispatch('protocol.status', {})
                network = state.get('protocol_network') or {}
                role = network.get('node_role') or (network.get('connection') or {}).get('role')
                label = 'Light' if role == 'LIGHT' else 'Vanlig nod' if role == 'REPLICA' else 'Validator' if role=='VALIDATOR' else 'Ej ansluten'
                connection = state.get('connection_state') or (state.get('lan') or {}).get('connection_state')
                recovering=(network.get('reconnection') or {}).get('state') in _RECONNECT_ACTIVE
                ready = not recovering and state.get('node_ready') is True and connection == 'CONNECTED'
                write(label+' · '+('Ansluten och verifierad' if ready else 'Väntar på anslutning och verifiering'))
                version=certified_rule_label(network)
                if version:write('Certifierade regler · '+version)
                _show_reconnection(state,write)
                for name, value in resource_rows(network.get('resources')):
                    write(name+'  '+value)
                count = state.get('certified_transactions')
                if ready and count is not None:
                    write('Verifierade betalningar: '+str(count))
                if role in ('REPLICA','VALIDATOR') and 'worker_active' in network:_show_mining(state,write)
            elif choice == '4':
                rows = service.dispatch('protocol.status', {}).get('own_financial_accounts') or []
                if not rows:
                    write('Inga wallets är verifierade i den aktuella sessionen.')
                for row in rows:
                    address = str(row.get('address') or '')
                    if address and not address.startswith('0x'):
                        address = '0x'+address
                    write(str(row.get('label') or 'Wallet')+' · '+address+' · '+str(row.get('balance_atomic', 'Okänt saldo'))+' atomer')
            elif choice == '5':
                network = _choose(service, read, write)
                if network is None:
                    continue
                write('Enter = automatisk anpassning. Inställningarna används vid nästa anslutning.')
                limits = {}
                for key, prompt in (('cpu_percent','CPU-budget för nodgruppen, procent (1–100): '),
                                    ('memory_mb','Minne, MiB (minst 512): '), ('threads','Antal trådar: ')):
                    value = read(prompt).strip()
                    if value:
                        limits[key] = float(value.replace(',', '.')) if key == 'cpu_percent' else int(value)
                service.dispatch('protocol.connection_settings', {'connection':network['id'], 'limits':limits})
                write('Inställningarna är sparade.')
            elif choice == '6':
                stop=getattr(service,'request_stop',None)
                if callable(stop):stop()
                service.dispatch('protocol.node_stop', {})
                write('Noden är frånkopplad. Wallets och historik är bevarade.')
            elif choice == '8':
                address=read('Mottagarens hela 0x-adress: ').strip()
                result=service.dispatch('protocol.recipient_check',{'address':address})
                if result.get('state')=='EXISTS' and result.get('exists') is True:
                    write('GRÖNT · verifierat konto finns på nätverket.')
                elif result.get('state')=='ABSENT' and result.get('exists') is False:
                    write('RÖTT · kontot saknas. Skicka inte till adressen.')
                else:
                    write('Mottagaren kan inte verifieras. Skicka inte till adressen.')
            elif choice=='9':
                _send_payment(service,read,write)
            elif choice=='10':
                _payment_history(service,read,write)
            elif choice=='11':
                _create_wallet(service,read,write)
            elif choice=='12':
                _wallet_registration_status(service,read,write)
            elif choice=='13':
                _renew_producer_work(service,read,write)
            elif choice=='14':
                _join_network(service,read,write)
            elif choice=='15':
                _pair_host_client(service,read,write)
            elif choice=='16':
                _remove_host_client(service,read,write)
            elif choice=='17':
                _export_host_invite(service,read,write)
            elif choice=='18':
                _reconnect(service,write)
            elif choice=='19':
                _start_mining(service,read,write)
            elif choice=='20':
                _show_mining(_mining_stop(service,_mining_identity(service)),write)
            elif choice=='21':
                _start_pool_work(service,read,write)
            elif choice=='22':
                _show_pool_work(_mining_stop(service,_mining_identity(service),'protocol.pool_work_stop'),write)
            elif choice=='23':
                from backend.gg_pool_operator_menu import run as pool_menu
                pool_menu(service,read=read,write=write)
            elif choice=='24':
                from backend.gg_participation_menu import producer_registration
                producer_registration(service,read=read,write=write)
            elif choice=='25':
                from backend.gg_participation_menu import governance_menu
                governance_menu(service,read=read,write=write)
            elif choice=='26':
                _start_testnet_validator(service,read,write)
            elif choice=='27':
                _host_validator(service)
                if service.dispatch('protocol.host_resume',{}).get('relay_ready') is True:
                    write('Reläet är öppet för de redan parade enheterna.')
            else:
                write('Välj ett nummer i menyn.')
        except (EOFError, KeyboardInterrupt):
            return 'EXIT'
        except (ValueError, OSError, RuntimeError) as error:
            # Never print raw transport errors, paths, credentials or tracebacks.
            fallback=('Nätverksunderlaget kunde inte godkännas. Kontrollera de betrodda offentliga filerna och granska igen.'
                if str(error).startswith('GG_PROTOCOL_JOIN_') else 'Parningen kunde inte genomföras. Kontrollera den offentliga klientfilen och validatornodens status.'
                if str(error).startswith('GG_PROTOCOL_HOST_') else 'Åtgärden kunde inte genomföras. Kontrollera nätverket och inställningarna.')
            write(PARTICIPATION_MESSAGES.get(str(error),MESSAGES.get(str(error),fallback)))
