"""Local presentation of the shared, one-use pool operator review API.

This menu owns no pool policy, keys, network route or payout submission loop.
The shared core verifies the exact owned source again when a review is used.
"""


_ERRORS = {
    'GG_PROTOCOL_STOP_MINING_BEFORE_EXACT_SUBMISSION': 'Stoppa kontinuerlig mining före den valda utbetalningens engångsarbete.',
    'GG_PROTOCOL_EXACT_BATCH_SINGLE_BLOCK_REQUIRED': 'Originalet är större än detta engångsflöde tillåter. Inget gammalt original ändras eller delas om.',
    'GG_PROTOCOL_OPERATION_WORK_DEADLINE': 'Engångsarbetets tidsgräns nåddes. Kontrollera det bevarade originalets status.',
    'GG_POOL_OPERATOR_OWNED_VALIDATOR_REQUIRED': 'Anslut din egen validatornod innan du driver en pool.',
    'GG_POOL_OPERATOR_OWNED_NODE_REQUIRED': 'Din egen fullnod är inte redo. Kontrollera anslutningen.',
    'GG_POOL_OPERATOR_OWNED_FULL_NODE_REQUIRED': 'Anslut din egen fullnod innan du driver en pool.',
    'GG_POOL_OPERATOR_FULL_NODE_REQUIRED': 'Anslut din egen fullnod innan du driver en pool.',
    'GG_POOL_OPERATOR_SOURCE_CHANGED': 'Noden eller anslutningen har ändrats. Granska åtgärden igen.',
    'GG_POOL_OPERATOR_REVIEW_REQUIRED': 'Granskningen gäller inte längre. Granska åtgärden igen.',
    'GG_POOL_OPERATOR_REVIEW_EXPIRED': 'Granskningen har gått ut. Granska åtgärden igen.',
    'GG_POOL_OPERATOR_REVIEW_CONSUMED': 'Granskningen är redan använd. Kontrollera poolens aktuella status.',
    'GG_POOL_OPERATOR_WALLET_REQUIRED': 'Välj en egen registrerad och verifierad wallet.',
    'GG_POOL_OPERATOR_PRODUCER_REQUIRED': 'Välj en registrerad producent för poolens belöningskonto.',
    'GG_POOL_OPERATOR_PRODUCER_REWARD_ACCOUNT': 'Producentens registrerade belöningskonto stämmer inte med den valda poolwalleten.',
    'GG_POOL_OPERATOR_BOOK_ALREADY_EXISTS': 'Poolboken finns redan. Välj Öppna pool och använd dess befintliga villkor.',
    'GG_POOL_OPERATOR_IMMUTABLE_CONFIG': 'Poolens sparade belöningskonto, operatör eller provision stämmer inte med dina val.',
    'GG_POOL_OPERATOR_BOOK_PATH': 'Den skyddade poolboken kan inte öppnas på den här platsen.',
    'GG_POOL_OPERATOR_POOL_OPEN_REQUIRED': 'Öppna din befintliga pool först.',
    'GG_POOL_OPERATOR_POOL_NOT_SHARED': 'Poolen delas inte via det nuvarande värdreläet.',
    'GG_POOL_OPERATOR_PAYOUT_REVIEW_PENDING': 'En utbetalningsgranskning är redan öppen för poolen. Avsluta den före en ny.',
    'GG_POOL_OPERATOR_PAYOUT_PREPARE_REQUIRED': 'Det finns ingen bevarad förberedelse för den valda utbetalningen.',
    'GG_POOL_NAME': 'Poolnamnet ska börja med en bokstav och bara innehålla bokstäver, siffror, _ eller -.',
    'GG_POOL_OPERATOR_POOL_NAME': 'Poolnamnet ska börja med en bokstav och bara innehålla bokstäver, siffror, _ eller -.',
    'GG_POOL_ALREADY_OPEN': 'Poolen är redan öppen. Välj den i listan över egna pooler.',
    'GG_POOL_OPEN_REQUIRED': 'Öppna din befintliga pool först.',
    'GG_POOL_BOOK_IN_USE': 'Poolboken används redan. Kontrollera den befintliga nodens status.',
    'GG_POOL_INCOME_REQUIRED': 'Den certifierade inkomsten behöver registreras i poolboken först.',
    'GG_POOL_PAYOUT_ALREADY_RESERVED': 'Utbetalningen är redan förberedd. Kontrollera eller återläs dess skyddade original.',
    'GG_POOL_OWNED_REWARD_ACCOUNT_REQUIRED': 'Utbetalningen kräver poolens eget verifierade belöningskonto.',
    'GG_POOL_REVIEW_STALE_OR_FOREIGN': 'Poolboken eller walleten har ändrats. Granska utbetalningen igen.',
    'GG_POOL_PAYOUT_PREPARE_REQUIRED': 'Det finns ingen bevarad förberedelse för den valda utbetalningen.',
    'GG_POOL_PAYOUT_ORIGINAL_REQUIRED': 'Ett skyddat signerat original saknas. Kontrollera poolens utbetalningsstatus.',
}

_STATES = {
    'PREPARED': 'Förberedd reservation · inte signerad eller betald',
    'ORIGINAL': 'Skyddat signerat original · inte ett betalningskvitto',
    'ORIGINAL_RETAINED': 'Skyddat signerat original · inte ett betalningskvitto',
    'UNSIGNED_REVIEW': 'Granskning före signering · ingen betalning utförd',
    'SIGNED': 'Skyddat signerat original · inte ett betalningskvitto',
    'SIGNED_UNSENT': 'Signerad · inte sänd',
    'DURABLE_SIGNED_POOL_PAYOUT': 'Skyddat signerat original sparat · inte sänt',
    'DURABLE_ORIGINAL_RECOVERED': 'Befintligt skyddat original återläst · inte sänt',
    'SUBMITTED': 'Sänt · inväntar certifierat kvitto',
    'OUTCOME_PENDING': 'Sänt · utfallet är ännu inte certifierat',
    'PAID': 'Certifierat betald',
    'SDK_CERTIFIED_APPLIED': 'Certifierat betald',
    'FRESH_REVIEW_REQUIRED_BEFORE_SIGNING': 'Förberedd · ny granskning krävs före signering',
}


def _address(value):
    value = str(value or '')
    return value if not value or value.startswith('0x') else '0x' + value


def _commission(value):
    if type(value) is not int:
        return 'inte verifierad'
    return str(value // 100) + ',' + str(value % 100).zfill(2) + ' %'


def _error(error):
    code = str(error)
    if code in _ERRORS:
        return _ERRORS[code]
    if 'SOURCE_CHANGED' in code or 'CONTEXT_CHANGED' in code or 'GENERATION' in code:
        return 'Noden, poolen eller anslutningen har ändrats. Kontrollera status och granska igen.'
    if 'REVIEW' in code:
        return 'Granskningen gäller inte längre. Kontrollera utfallet och granska igen.'
    if 'PRODUCER' in code:
        return 'Producenten är inte verifierad för poolens belöningskonto. Kontrollera registreringen.'
    if 'ACCOUNT' in code or 'WALLET' in code:
        return 'Kontot kan inte verifieras för åtgärden. Välj en egen registrerad wallet.'
    if 'RELAY' in code:
        return 'Värdreläet kunde inte ändras. Kontrollera nodens aktuella delningsstatus.'
    return 'Åtgärden kunde inte genomföras. Kontrollera poolens och nodens aktuella status.'


def _choose(rows, prompt, label, read, write):
    if not rows:
        write('Inga verifierade val är tillgängliga här.')
        return None
    for index, row in enumerate(rows, 1):
        write(str(index) + '. ' + label(row))
    answer = read(prompt + ' (Enter avbryter): ').strip()
    if not answer:
        return None
    if not answer.isascii() or not answer.isdigit() or not 1 <= int(answer) <= len(rows):
        write('Välj ett nummer i listan.')
        return None
    return rows[int(answer) - 1]


def _number(prompt, read, *, default=None):
    answer = read(prompt).strip()
    if not answer:
        return default
    if not answer.isascii() or not answer.isdigit():
        raise ValueError('GG_POOL_OPERATOR_NUMBER')
    return int(answer)


def _wallet(status, read, write, prompt='Välj egen verifierad wallet'):
    return _choose([row for row in status.get('accounts', []) if row.get('registered') is True],
                   prompt, lambda row: str(row.get('label') or row.get('account_profile') or 'Wallet')
                   + ' · ' + _address(row.get('address')), read, write)


def _producer(status, read, write):
    return _choose([row for row in status.get('producer_slots', []) if row.get('registered') is True],
                   'Välj registrerad producent', lambda row: 'Producent '
                   + str(int(row['producer_slot']) + 1) + ' · belöningskonto '
                   + _address(row.get('reward_address')), read, write)


def _pool(status, read, write):
    return _choose(status.get('pools') or [], 'Välj egen pool',
                   lambda row: str(row.get('pool') or row.get('name') or 'Pool')
                   + (' · delas' if row.get('sharing') is True else ' · delas inte'), read, write)


def _payout(pool, read, write):
    rows = list(pool.get('payouts') or [])
    for income in pool.get('incomes') or []:
        rows.extend(income.get('payouts') or [])
    return _choose(rows, 'Välj bevarad utbetalning',
                   lambda row: str(row.get('payout') or row.get('identifier') or '')
                   + ' · ' + _STATES.get(row.get('stage') or row.get('state'), 'Kontrollera status'), read, write)


def _show_liabilities(value, write):
    write('Inkomst ' + str(value.get('income_index', '?')) + ' · epok ' + str(value.get('epoch', '?'))
          + ' · certifierad inkomst ' + str(value.get('certified_income_atomic', '?')) + ' atomer')
    if value.get('error'):
        write(_error(value['error']))
        return
    if 'unpaid' in value:
        unpaid = value.get('unpaid') or []
        if not unpaid:
            write('Inga kvarvarande mottagarskulder registrerade för inkomsten.')
        for row in unpaid:
            write('Kvar att betala: ' + _address(row.get('address') or row.get('recipient'))
                  + ' · ' + str(row.get('amount_atomic', '?')) + ' atomer')
    for row in value.get('retained_in_reward_account') or []:
        write('Behålls på belöningskontot: ' + _address(row.get('address')) + ' · '
              + str(row.get('amount_atomic', '?')) + ' atomer')
    for row in value.get('payouts') or []:
        write('Utbetalning ' + str(row.get('payout') or row.get('identifier') or '') + ' · '
              + _STATES.get(row.get('stage') or row.get('state'), 'Utfallet är inte certifierat'))
    if value.get('fees_in_addition_to_worker_amounts') is True:
        write('Nätverksavgifter tillkommer utöver mottagarnas belopp.')


def _show_status(status, write):
    write('Egna pooler · ' + ('egen validatornod redo' if status.get('ready') is True else 'noden är inte redo'))
    rows = status.get('pools') or []
    if not rows:
        write('Ingen egen pool är öppen på den här noden.')
    for row in rows:
        config = row.get('config') or {}
        write(str(row.get('pool') or row.get('name') or 'Pool')
              + (' · delas via värdreläet' if row.get('sharing') is True else ' · delas inte')
              + ' · provision ' + _commission(config.get('commission_bps')))
        write('Belöningskonto: ' + _address(config.get('reward_address') or config.get('reward_account'))
              + ' · operatör: ' + _address(config.get('operator_address') or config.get('operator')))
        if row.get('error'):
            write(_error(row['error']))
        for income in row.get('incomes') or []:
            _show_liabilities(income, write)
        for payout in row.get('payouts') or []:
            write('Utbetalning ' + str(payout.get('payout') or payout.get('identifier') or '') + ' · '
                  + _STATES.get(payout.get('stage') or payout.get('state'), 'Utfallet är inte certifierat'))
        if row.get('history_complete') is False:
            write('En begränsad del av historiken visas. Välj exakt inkomstindex för aktuella skulder.')
    for issue in status.get('errors') or []:
        write(_error(issue.get('error')))
    write('Andelar är inte pengar. Bara verifierade betalningskvitton minskar poolens skulder.')


def _show_review(review, write):
    summary = review.get('summary') or {}
    labels = {'CREATE': 'Skapa och öppna egen pool', 'OPEN': 'Öppna befintlig egen pool',
              'SHARE': 'Dela poolen via befintligt värdrelä', 'STOP_SHARE': 'Sluta dela poolen',
              'INCOME': 'Registrera certifierad poolinkomst',
              'PAYOUT': 'Bevara skyddat utbetalningsoriginal',
              'SUBMIT_PAYOUT': 'Sänd det valda befintliga skyddade originalet en gång',
              'VERIFY_PAYOUT': 'Kontrollera det valda originalets certifierade betalningskvitton'}
    write(labels.get(review.get('mode'), 'Granska poolåtgärd') + ': ' + str(review.get('pool') or ''))
    for key, label in (('reward_address', 'Belöningskonto'), ('operator_address', 'Operatör'),
                       ('account_address', 'Signeringswallet')):
        if summary.get(key):
            write(label + ': ' + _address(summary[key]))
    if summary.get('commission_bps') is not None:
        write('Provision: ' + _commission(summary['commission_bps']))
    if summary.get('producer_slot') is not None:
        write('Producent: ' + str(int(summary['producer_slot']) + 1))
    for key, label in (('income_index', 'Inkomst'), ('pool_income_index', 'Inkomst'),
                       ('certified_income_atomic', 'Certifierad inkomst i atomer'),
                       ('total_atomic', 'Sammanlagt belopp i atomer'),
                       ('first_allocation', 'Första fördelning'),
                       ('last_allocation_exclusive', 'Slut på fördelningsintervall'),
                       ('max_total_fee_atomic', 'Högsta sammanlagda nätverksavgift i atomer'),
                       ('offset', 'Första betalning att kontrollera'),
                       ('limit', 'Högsta antal betalningar att kontrollera'),
                       ('first_payment', 'Första betalning att kontrollera'),
                       ('last_payment_exclusive', 'Slut på betalningssidan'),
                       ('payout', 'Befintlig utbetalning')):
        if key in summary:
            write(label + ': ' + str(summary[key]))
    for payment in summary.get('outputs') or []:
        body = payment.get('body') or payment
        write('Till ' + _address(body.get('recipient') or body.get('address')) + ' · '
              + str(body.get('amount_atomic', '?')) + ' atomer')
        if body.get('max_fee_atomic') is not None:
            write('Högsta avgift för denna betalning: ' + str(body['max_fee_atomic']) + ' atomer')
    if review.get('mode') == 'PAYOUT':
        if summary.get('payout_stage'):
            write(_STATES.get(summary['payout_stage'], 'Utfallet är inte certifierat'))
        write('Godkännandet bevarar endast ett skyddat original. Ingen sändning eller automatisk omsändning sker.')
    elif review.get('mode') == 'SUBMIT_PAYOUT':
        write('Godkänn högst ett sändningsförsök med exakt detta redan signerade original. Ingen ny betalning signeras och inget automatiskt återförsök sker.')
        write('Ett sändnings- eller köbesked är inte ett betalningskvitto. Kontrollera därefter certifierade kvitton.')
    elif review.get('mode') == 'VERIFY_PAYOUT':
        write('Kontrollen läser en avgränsad sida med SDK-verifierade kvitton. Den sänder inga betalningar.')
    elif review.get('mode') == 'SHARE':
        if summary.get('opens_producer') is True:
            write('Den befintliga registrerade producenten öppnas på noden.')
        if summary.get('pool_may_issue_block_jobs') is True:
            write('Poolen får dela ut blockarbetsuppdrag via värdreläet.')
    elif review.get('mode') == 'INCOME':
        write('Endast nätverkets verifierade kredit registreras. Andelar skapar inga pengar.')


def _review(service, status, values, read, write):
    generation = status.get('source_generation', 0)
    review = service.dispatch('protocol.pool_operator_review', {**values, 'expected_generation': generation})
    if review.get('state') != 'POOL_OPERATOR_REVIEW' or not review.get('review_id'):
        raise ValueError('GG_POOL_OPERATOR_REVIEW_REQUIRED')
    identifier = review['review_id']
    _show_review(review, write)
    try:
        confirmed = read('Godkänn exakt denna åtgärd? ja/nej: ').strip().casefold() in ('ja', 'yes')
    except (EOFError, KeyboardInterrupt):
        try:
            service.dispatch('protocol.pool_operator_cancel', {'review_id': identifier, 'expected_generation': generation})
        except Exception:
            pass
        raise
    if not confirmed:
        service.dispatch('protocol.pool_operator_cancel', {'review_id': identifier, 'expected_generation': generation})
        write('Granskningen avbröts.')
        return
    result = service.dispatch('protocol.pool_operator_confirm', {'review_id': identifier, 'expected_generation': generation})
    if result.get('error'):
        write(_error(result['error']))
    elif review.get('mode') == 'SUBMIT_PAYOUT':
        _show_submission(result, write)
    elif review.get('mode') == 'VERIFY_PAYOUT':
        _show_receipts(result, write)
    elif result.get('state') in _STATES:
        write(_STATES[result['state']])
    elif review.get('mode') == 'PAYOUT':
        write('Åtgärden är behandlad. Kontrollera originalets status; inget betalningskvitto har påståtts.')
    else:
        write('Den godkända poolåtgärden är behandlad. Aktuell status visas nedan.')
    _show_status(service.dispatch('protocol.pool_operator_status', {}), write)


def _show_submission(value, write):
    state = value.get('submission_state') or value.get('state')
    labels = {
        'MEMPOOL_ACCEPTED': 'Noden tog emot sändningsförsöket. Utfallet är ännu inte certifierat.',
        'BROADCAST_PREVIOUSLY_SEEN': 'Noden känner redan till originalet. Kontrollera certifierade kvitton.',
        'MEMPOOL_REJECTED': 'Noden avvisade sändningsförsöket. Ingen betalning är verifierad.',
        'SIGNED_UNSENT': 'Originalet är signerat men sändningen är inte bekräftad.',
        'UNRESOLVED': 'Sändningsförsökets utfall är ännu inte verifierat.',
    }
    if value.get('submission_requested') is True:
        write('Ett enda sändningsförsök med det befintliga originalet har begärts. Invänta SDK-verifierade betalningskvitton.')
    else:
        write(labels.get(state, 'Sändningsåtgärden är behandlad. Kontrollera originalets certifierade betalningskvitton.'))
    write('Sändningsstatus betyder inte betald. Ingen automatisk omsändning sker.')


def _show_receipts(value, write):
    write('Kontroll av certifierade utbetalningskvitton · inga betalningar sändes.')
    if value.get('checked_payments') is not None:
        write('Kontrollerade betalningar på sidan: ' + str(value['checked_payments']))
    rows = value.get('receipts') or value.get('results') or []
    for row in rows:
        state = row.get('state') or row.get('stage')
        label = 'Certifierat betald' if state == 'SDK_CERTIFIED_APPLIED' else 'Utfallet är ännu inte verifierat'
        write('Betalning ' + str(row.get('payment_index', '?')) + ' · ' + label)
    for row in value.get('unresolved') or []:
        write('Betalning ' + str(row.get('payment_index', '?')) + ' är fortfarande olöst och kvarstår som skuld.')
    if value.get('history_discovery_bounded') is True or value.get('discovery_complete') is False:
        write('Historiksökningen var avgränsad. Olösta betalningar är fortfarande skulder; en kontroll av en sida bevisar inte hela historiken.')
    if value.get('more_payments') is True and value.get('next_offset') is not None:
        write('Nästa betalningssida börjar vid ' + str(value['next_offset']) + '. Granska nästa sida uttryckligen om du vill fortsätta.')


def run(service, read=input, write=print):
    """Run the local submenu; every effect needs a fresh explicit core review."""
    while True:
        write('Egna pooler · 1 Status/skulder · 2 Skapa pool · 3 Öppna pool · 4 Dela pool'
              + ' · 5 Sluta dela · 6 Registrera inkomst · 7 Granska/signera utbetalning'
              + ' · 8 Återläs skyddat original · 9 Skulder för exakt inkomst'
              + ' · 10 Sänd befintlig utbetalning · 11 Kontrollera utbetalningskvitton · 0 Tillbaka')
        try:
            choice = read('Val: ').strip()
            if choice in ('', '0'):
                return
            if choice not in ('1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11'):
                write('Välj ett nummer i menyn.')
                continue
            status = service.dispatch('protocol.pool_operator_status', {})
            if choice == '1':
                _show_status(status, write)
                continue
            if choice == '9':
                pool = _pool(status, read, write)
                if pool is None:
                    continue
                income = _number('Exakt certifierat inkomstindex (Enter avbryter): ', read)
                if income is None:
                    continue
                details = service.dispatch('protocol.pool_operator_status', {
                    'pool': pool.get('pool') or pool.get('name'), 'income_index': income})
                if details.get('liabilities') is not None:
                    _show_liabilities(details['liabilities'], write)
                else:
                    _show_status(details, write)
                continue
            values = {}
            if choice in ('2', '3'):
                name = read('Poolnamn (Enter avbryter): ').strip()
                if not name:
                    continue
                wallet = _wallet(status, read, write, 'Välj poolens verifierade belöningswallet')
                if wallet is None:
                    continue
                producer = _producer(status, read, write)
                if producer is None:
                    continue
                operator = _wallet(status, read, write, 'Välj operatörens verifierade wallet')
                if operator is None:
                    continue
                commission = _number('Provision i baspunkter (100 = 1 %, Enter avbryter): ', read)
                if commission is None:
                    continue
                values = {'mode': 'CREATE' if choice == '2' else 'OPEN', 'pool': name,
                          'account_profile': wallet['account_profile'], 'operator': operator['address'],
                          'producer_slot': producer['producer_slot'], 'commission_bps': commission}
            else:
                pool = _pool(status, read, write)
                if pool is None:
                    continue
                values['pool'] = pool.get('pool') or pool.get('name')
                if choice == '4':
                    producer = _producer(status, read, write)
                    if producer is None:
                        continue
                    values.update(mode='SHARE', producer_slot=producer['producer_slot'])
                elif choice == '5':
                    values['mode'] = 'STOP_SHARE'
                elif choice in ('6', '7'):
                    income = _number('Certifierat inkomstindex (Enter avbryter): ', read)
                    if income is None:
                        continue
                    values.update(mode='INCOME' if choice == '6' else 'PAYOUT', income_index=income)
                    if choice == '7':
                        wallet = _wallet(status, read, write, 'Välj poolens verifierade belöningswallet')
                        if wallet is None:
                            continue
                        offset = _number('Första fördelning (Enter = 0): ', read, default=0)
                        limit = _number('Antal fördelningar att granska (Enter = 5000): ', read, default=5000)
                        values.update(account_profile=wallet['account_profile'], offset=offset, limit=limit)
                elif choice in ('10', '11'):
                    payout = _payout(pool, read, write)
                    if payout is None:
                        continue
                    values['payout'] = payout.get('payout') or payout.get('identifier')
                    if choice == '10':
                        wallet = _wallet(status, read, write, 'Välj poolens verifierade belöningswallet')
                        if wallet is None:
                            continue
                        producer = _producer(status, read, write)
                        if producer is None:
                            continue
                        values.update(mode='SUBMIT_PAYOUT', account_profile=wallet['account_profile'],
                                      producer_slot=producer['producer_slot'])
                    else:
                        offset = _number('Första betalning att kontrollera (Enter = 0): ', read, default=0)
                        limit = _number('Antal betalningskvitton att kontrollera, högst 32 (Enter = 32): ', read, default=32)
                        values.update(mode='VERIFY_PAYOUT', offset=offset, limit=limit)
                else:
                    wallet = _wallet(status, read, write, 'Välj poolens verifierade belöningswallet')
                    if wallet is None:
                        continue
                    payout = _payout(pool, read, write)
                    if payout is None:
                        continue
                    values.update(mode='PAYOUT', account_profile=wallet['account_profile'],
                                  payout=payout.get('payout') or payout.get('identifier'))
            _review(service, status, values, read, write)
        except (EOFError, KeyboardInterrupt):
            return
        except Exception as error:
            if str(error) == 'GG_POOL_OPERATOR_NUMBER':
                write('Ange ett heltal med siffror. Ingen åtgärd godkändes.')
            else:
                write(_error(error))
