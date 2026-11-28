"""Bounded, on-demand transaction history for network-qualified wallet assets."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
from urllib.parse import quote, urlencode

from solders.signature import Signature

from backend import omni_assets as store, omni_rpc
from backend.crypto_contract import validate_pubkey
from backend.crypto_pump_accounts import TOKEN_2022_PROGRAM, TOKEN_PROGRAM, derive_ata

_SOL_SYSTEM = '11111111111111111111111111111111'
_SOL_TOKEN_PROGRAMS = (TOKEN_PROGRAM, TOKEN_2022_PROGRAM)
_SOL_HISTORY_DEPTH = 8
_SOL_MAX_SOURCES = 6
_EVM_TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
_EVM_ADDRESS = re.compile(r'0x[0-9a-fA-F]{40}\Z')
_EVM_WORD = re.compile(r'0x[0-9a-fA-F]{64}\Z')
_HASH = re.compile(r'[0-9a-fA-F]{64}\Z')
_BTC_GENESIS = '000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f'
_RPC_METHODS = frozenset({
    'getSignaturesForAddress', 'getTransaction', 'eth_getLogs',
    'eth_getBlockByNumber', 'eth_getTransactionReceipt',
})


def _object(value):
    return value if isinstance(value, dict) else {}


def _array(value):
    return value if isinstance(value, list) else []


def _natural(value, bits=64):
    if type(value) is int and 0 <= value < (1 << bits):
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,78}', value):
        number = int(value)
        if number < (1 << bits):
            return number
    return None


def _quantity(value):
    if isinstance(value, str) and re.fullmatch(r'0x[0-9a-fA-F]{1,64}', value):
        return int(value, 16)
    return None


def _sol_address(value):
    try:
        return validate_pubkey(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _sol_signature(value):
    if not isinstance(value, str) or not 64 <= len(value) <= 88:
        return None
    try:
        return str(Signature.from_string(value))
    except ValueError:
        return None


def _hex_value(value, pattern):
    return value.lower() if isinstance(value, str) and pattern.fullmatch(value) else None


def _rpc_many(network, calls, *, allow_errors=False):
    if not 1 <= len(calls) <= 16 or any(method not in _RPC_METHODS for method, _ in calls):
        raise ValueError('OMNI_HISTORY_METHOD')
    requests = [
        {'jsonrpc': '2.0', 'id': identifier, 'method': method, 'params': params}
        for identifier, (method, params) in enumerate(calls, 1)
    ]
    single = len(requests) == 1
    reply = omni_rpc._json(network['endpoint'], requests[0] if single else requests,
                           max_bytes=8 * 1024 * 1024)
    replies = [reply] if single else _array(reply)
    results = {}
    for item in replies:
        item = _object(item)
        identifier = item.get('id')
        if type(identifier) is not int or not 1 <= identifier <= len(requests) or identifier in results:
            raise ValueError('OMNI_HISTORY_RESPONSE')
        if 'result' not in item or 'error' in item:
            if not allow_errors:
                raise ValueError('OMNI_HISTORY_RESPONSE')
            results[identifier] = None
        else:
            results[identifier] = item['result']
    if len(results) != len(requests):
        raise ValueError('OMNI_HISTORY_RESPONSE')
    return [results[identifier] for identifier in range(1, len(requests) + 1)]


def _row(asset, transaction_id, sender, recipient, amount, *, fee=None,
         status='APPLIED', block_hash=None, block_number=None, index=0,
         timestamp=None, verification, **extra):
    return {
        'transaction_id': transaction_id, 'sender': sender, 'recipient': recipient,
        'amount': store.format_atomic(amount, asset['decimals']) if amount is not None else None,
        'amount_atomic': str(amount) if amount is not None else None, 'symbol': asset['symbol'],
        'fee_atomic': str(fee) if fee is not None else None, 'status': status,
        'block_hash': block_hash, 'block_number': block_number, 'certificate_height': None,
        'index': index, 'time': timestamp, 'verification': verification, **extra,
    }


def _sol_sources(network, asset, address):
    if asset['namespace'] == 'native':
        return [address], False
    mint = asset['reference']
    associated = [derive_ata(address, mint, program) for program in _SOL_TOKEN_PROGRAMS]
    reply = omni_rpc.rpc(network, 'getTokenAccountsByOwner', [
        address, {'mint': mint}, {'encoding': 'jsonParsed', 'commitment': 'finalized'},
    ])
    accounts = _object(reply).get('value')
    if not isinstance(accounts, list):
        raise ValueError('OMNI_HISTORY_TOKEN_ACCOUNTS')
    other = set()
    for row in accounts:
        row = _object(row)
        account = _object(row.get('account'))
        parsed = _object(_object(account.get('data')).get('parsed'))
        info = _object(parsed.get('info'))
        key = _sol_address(row.get('pubkey'))
        if (not key or account.get('owner') not in _SOL_TOKEN_PROGRAMS or parsed.get('type') != 'account'
                or info.get('mint') != mint or info.get('owner') != address
                or _object(info.get('tokenAmount')).get('decimals') != asset['decimals']):
            raise ValueError('OMNI_HISTORY_TOKEN_ACCOUNT_IDENTITY')
        if key not in associated and key != address:
            other.add(key)
    available = [address, *associated, *sorted(other)]
    return available[:_SOL_MAX_SOURCES], len(available) > _SOL_MAX_SOURCES


def _sol_token_records(transaction, account_keys):
    observed = {}
    for field in ('preTokenBalances', 'postTokenBalances'):
        for record in _array(transaction.get(field)):
            record = _object(record)
            i = record.get('accountIndex')
            if type(i) is not int or not 0 <= i < len(account_keys) or not account_keys[i]:
                continue
            amount = _object(record.get('uiTokenAmount'))
            decimals = amount.get('decimals')
            mint = _sol_address(record.get('mint'))
            if not mint or type(decimals) is not int or not 0 <= decimals <= 255:
                continue
            evidence = (mint, decimals, _sol_address(record.get('owner')), record.get('programId'))
            observed.setdefault(account_keys[i], []).append(evidence)
    return observed


def _sol_token_owner(records, key, asset, program):
    evidence = records.get(key, [])
    for mint, decimals, _, program_id in evidence:
        if mint != asset['reference'] or decimals != asset['decimals'] or program_id not in (None, program):
            return False, None
    owners = {owner for _, _, owner, _ in evidence if owner}
    return bool(evidence), next(iter(owners)) if len(owners) == 1 else None


def _sol_token_amount(info, asset, *, checked):
    if not checked:
        return _natural(info.get('amount'))
    token_amount = _object(info.get('tokenAmount'))
    if info.get('mint') == asset['reference'] and token_amount.get('decimals') == asset['decimals']:
        return _natural(token_amount.get('amount'))
    return None


def _sol_token_action(parsed, info, program, asset, address, records):
    if parsed in ('mintTo', 'mintToChecked', 'burn', 'burnChecked'):
        mint = asset['reference']
        account = _sol_address(info.get('account'))
        if not account or info.get('mint') != mint or _sol_token_owner(records, account, asset, program)[1] != address:
            return None
        amount = _sol_token_amount(info, asset, checked=parsed.endswith('Checked'))
        if amount is None:
            return None
        if parsed.startswith('mintTo'):
            return mint, address, amount, {'activity_kind': 'MINT', 'sender_address_kind': 'MINT'}
        return address, mint, amount, {'activity_kind': 'BURN', 'recipient_address_kind': 'MINT'}
    if parsed not in ('transfer', 'transferChecked', 'transferCheckedWithFee'):
        return None
    source = _sol_address(info.get('source'))
    target = _sol_address(info.get('destination'))
    if not source or not target:
        return None
    source_matches, sender = _sol_token_owner(records, source, asset, program)
    target_matches, recipient = _sol_token_owner(records, target, asset, program)
    if address not in (sender, recipient):
        return None
    if (source in records and not source_matches) or (target in records and not target_matches):
        return None
    amount = _sol_token_amount(info, asset, checked=parsed != 'transfer')
    if amount is None:
        return None
    facts = {
        'sender_address_kind': 'WALLET' if sender else 'TOKEN_ACCOUNT',
        'recipient_address_kind': 'WALLET' if recipient else 'TOKEN_ACCOUNT',
    }
    if parsed == 'transferCheckedWithFee':
        fee_amount = _object(info.get('feeAmount'))
        fee = _natural(fee_amount.get('amount'))
        if fee is None or fee > amount or fee_amount.get('decimals') != asset['decimals']:
            return None
        facts['token_transfer_fee_atomic'] = str(fee)
    return sender or source, recipient or target, amount, facts


def _sol_instructions(message, meta):
    inner = {}
    for group in _array(meta.get('innerInstructions')):
        group = _object(group)
        i = group.get('index')
        if type(i) is int:
            inner.setdefault(i, []).extend(_array(group.get('instructions')))
    for i, instruction in enumerate(_array(message.get('instructions'))):
        yield instruction
        yield from inner.get(i, ())


def _sol_rows(asset, address, signature, expected_slot, response):
    envelope = _object(response)
    transaction = _object(envelope.get('transaction'))
    signatures = _array(transaction.get('signatures'))
    meta = _object(envelope.get('meta'))
    if not signatures or signatures[0] != signature or envelope.get('slot') != expected_slot or 'err' not in meta:
        return None
    message = _object(transaction.get('message'))
    if not isinstance(message.get('instructions'), list):
        return None
    keys = [
        _sol_address(_object(key).get('pubkey') if isinstance(key, dict) else key)
        for key in _array(message.get('accountKeys'))
    ]
    records = _sol_token_records(meta, keys)
    rows = []
    for index, instruction in enumerate(_sol_instructions(message, meta)):
        ix = _object(instruction)
        parsed = _object(ix.get('parsed'))
        info = _object(parsed.get('info'))
        program = ix.get('programId')
        kind = parsed.get('type')
        extra = {}
        if asset['namespace'] == 'native' and program == _SOL_SYSTEM and kind in ('transfer', 'transferWithSeed'):
            sender = _sol_address(info.get('source'))
            recipient = _sol_address(info.get('destination'))
            amount = _natural(info.get('lamports'))
            if not sender or not recipient or amount is None or address not in (sender, recipient):
                continue
        elif asset['namespace'] == 'token' and program in _SOL_TOKEN_PROGRAMS:
            transfer = _sol_token_action(kind, info, program, asset, address, records)
            if transfer is None:
                continue
            sender, recipient, amount, extra = transfer
        else:
            continue
        rows.append(_row(
            asset, signature, sender, recipient, amount, fee=_natural(meta.get('fee')),
            status='APPLIED' if meta['err'] is None else 'REJECTED', block_number=expected_slot,
            index=index, timestamp=_natural(envelope.get('blockTime')), verification='RPC_FINALIZED',
            fee_asset_symbol='SOL', fee_payer=keys[0] if keys else None, **extra,
        ))
    return rows


def _sol_signature_page(reply, before):
    if not isinstance(reply, list) or len(reply) > _SOL_HISTORY_DEPTH:
        raise ValueError('OMNI_HISTORY_SIGNATURE_PAGE')
    page = []
    seen = {before}
    for row in reply:
        row = _object(row)
        signature = _sol_signature(row.get('signature'))
        slot = _natural(row.get('slot'))
        if signature in seen or signature is None or slot is None or (page and slot > page[-1][1]):
            raise ValueError('OMNI_HISTORY_SIGNATURE_PAGE')
        if row.get('confirmationStatus') not in (None, 'finalized'):
            raise ValueError('OMNI_HISTORY_CONFIRMATION')
        seen.add(signature)
        page.append((signature, slot))
    return page


def _sol_history(network, asset, address, position):
    omni_rpc._sol_identity(network)
    sources, limited = _sol_sources(network, asset, address)
    if position is None:
        position = {key: None for key in sources}
    if (not isinstance(position, dict) or not position or any(
            key not in sources or (before is not None and _sol_signature(before) != before)
            for key, before in position.items())):
        raise ValueError('OMNI_HISTORY_CURSOR')
    options = {'commitment': 'finalized', 'limit': _SOL_HISTORY_DEPTH}
    replies = _rpc_many(network, [
        ('getSignaturesForAddress', [key, dict(options, before=before) if before else options])
        for key, before in position.items()
    ])
    pages = {key: _sol_signature_page(reply, position[key]) for key, reply in zip(position, replies)}
    # Read the common newest span before moving any cursor past an unread signature.
    floor = max((page[-1][1] for page in pages.values() if len(page) == _SOL_HISTORY_DEPTH), default=0)
    next_position = {}
    signatures = {}
    for key, page in pages.items():
        included = [(signature, slot) for signature, slot in page if slot >= floor]
        for signature, slot in included:
            if signatures.setdefault(signature, slot) != slot:
                raise ValueError('OMNI_HISTORY_SIGNATURE_SLOT')
        if len(page) == _SOL_HISTORY_DEPTH or len(included) < len(page):
            next_position[key] = included[-1][0] if included else position[key]
    candidates = sorted(signatures.items(), key=lambda entry: (entry[1], entry[0]), reverse=True)
    rows = []
    unread = False
    config = {'encoding': 'jsonParsed', 'commitment': 'finalized', 'maxSupportedTransactionVersion': 0}
    for offset in range(0, len(candidates), 8):
        portion = candidates[offset:offset + 8]
        transactions = _rpc_many(network, [
            ('getTransaction', [signature, config]) for signature, _ in portion
        ], allow_errors=True)
        for (signature, slot), transaction in zip(portion, transactions):
            result = _sol_rows(asset, address, signature, slot, transaction)
            if result is None:
                unread = True
            else:
                rows.extend(result)
    if asset['namespace'] == 'native':
        message = 'SOL-överföringar via System Program i RPC-källans finaliserade historik.'
    else:
        message = 'SPL-överföringar, emissioner och bränningar med styrkt mint och kontoägare. Källan omfattar din adress, associerade tokenkonton och aktuella tokenkonton.'
    if limited:
        message += ' Fler aktuella tokenkonton finns än vad som läses i den här vyn.'
    if unread:
        message += ' Källan saknar läsbara detaljer för vissa signaturer.'
    return rows, next_position or None, message, limited or unread


def _evm_height(network):
    block, = _rpc_many(network, [('eth_getBlockByNumber', ['finalized', False])])
    height = _quantity(_object(block).get('number'))
    if height is None:
        raise ValueError('OMNI_HISTORY_FINALIZED_BLOCK')
    return height


def _evm_position(network, position, window):
    if position is None:
        high = _evm_height(network)
        return max(0, high - window + 1), high, None
    if (not isinstance(position, list) or len(position) != 3 or any(
            type(value) is not int or not 0 <= value < 2**64 for value in position[:2])):
        raise ValueError('OMNI_HISTORY_CURSOR')
    low, high, before = position
    if not low <= high < low + window or (before is not None and (
            type(before) is not int or not 0 <= before < 2**64)):
        raise ValueError('OMNI_HISTORY_CURSOR')
    return low, high, before


def _evm_page(rows, low, high, before, window):
    rows = [row for row in rows if row['block_number'] != high or before is None or row['index'] < before]
    rows.sort(key=lambda row: (row['block_number'], row['index']), reverse=True)
    limit = 24
    if len(rows) > limit:
        last = rows[limit - 1]
        position = [low, last['block_number'], last['index']]
    else:
        position = [max(0, low - window), low - 1, None] if low else None
    return rows[:limit], position


def _evm_erc20(network, asset, address, position):
    window = 256
    low, high, before = _evm_position(network, position, window)
    contract = asset['reference']
    indexed_address = '0x' + address[2:].zfill(64)
    filter_base = {'address': contract, 'fromBlock': hex(low), 'toBlock': hex(high)}
    inbound, outbound = _rpc_many(network, [
        ('eth_getLogs', [dict(filter_base, topics=topics)])
        for topics in ([_EVM_TRANSFER, None, indexed_address], [_EVM_TRANSFER, indexed_address])
    ])
    rows = {}
    if not isinstance(inbound, list) or not isinstance(outbound, list):
        raise ValueError('OMNI_HISTORY_LOGS')
    for record in inbound + outbound:
        log = _object(record)
        topics = _array(log.get('topics'))
        if (log.get('removed') is True or _hex_value(log.get('address'), _EVM_ADDRESS) != contract
                or len(topics) != 3 or _hex_value(topics[0], _EVM_WORD) != _EVM_TRANSFER):
            continue
        parties = [_hex_value(topic, _EVM_WORD) for topic in topics[1:]]
        if any(party is None or party[2:26] != '0' * 24 for party in parties):
            continue
        sender, recipient = ('0x' + party[-40:] for party in parties)
        if address not in (sender, recipient):
            continue
        data = _hex_value(log.get('data'), _EVM_WORD)
        block_hash = _hex_value(log.get('blockHash'), _EVM_WORD)
        txid = _hex_value(log.get('transactionHash'), _EVM_WORD)
        block_number = _quantity(log.get('blockNumber'))
        index = _quantity(log.get('logIndex'))
        if not data or not block_hash or not txid or block_number is None or not low <= block_number <= high or index is None:
            raise ValueError('OMNI_HISTORY_LOG_IDENTITY')
        row = _row(asset, txid, sender, recipient, int(data, 16), block_hash=block_hash,
                   block_number=block_number, index=index, verification='RPC_FINALIZED',
                   fee_asset_symbol=network['symbol'])
        if rows.setdefault((block_number, index), row) != row:
            raise ValueError('OMNI_HISTORY_LOG_IDENTITY')
    page, next_position = _evm_page(rows.values(), low, high, before, window)
    return page, next_position, f'Finaliserade Transfer-händelser för tokenkontraktet, block {low}–{high}.', False


def _evm_native_receipts(network, rows):
    unread = False
    for offset in range(0, len(rows), 12):
        portion = rows[offset:offset + 12]
        replies = _rpc_many(network, [
            ('eth_getTransactionReceipt', [row['transaction_id']]) for row in portion
        ], allow_errors=True)
        for row, reply in zip(portion, replies):
            receipt = _object(reply)
            if (_hex_value(receipt.get('transactionHash'), _EVM_WORD) != row['transaction_id']
                    or _hex_value(receipt.get('blockHash'), _EVM_WORD) != row['block_hash']
                    or _quantity(receipt.get('blockNumber')) != row['block_number']
                    or _quantity(receipt.get('transactionIndex')) != row['index']):
                unread = True
                continue
            status = _quantity(receipt.get('status'))
            if status in (0, 1):
                row['status'] = 'APPLIED' if status else 'REJECTED'
            else:
                unread = True
            if row['recipient'] is None and status == 1:
                row['recipient'] = _hex_value(receipt.get('contractAddress'), _EVM_ADDRESS)
            usage = _quantity(receipt.get('gasUsed'))
            price = _quantity(receipt.get('effectiveGasPrice'))
            if usage is not None and price is not None:
                row['execution_fee_atomic'] = str(usage * price)
    return unread


def _evm_native(network, asset, address, position):
    window = 8
    low, high, before = _evm_position(network, position, window)
    rows = []
    for start in range(low, high + 1, 2):
        heights = range(start, min(start + 2, high + 1))
        blocks = _rpc_many(network, [('eth_getBlockByNumber', [hex(height), True]) for height in heights])
        for height, reply in zip(heights, blocks):
            block = _object(reply)
            block_hash = _hex_value(block.get('hash'), _EVM_WORD)
            transactions = block.get('transactions')
            if _quantity(block.get('number')) != height or not block_hash or not isinstance(transactions, list):
                raise ValueError('OMNI_HISTORY_BLOCK')
            for tx in transactions:
                tx = _object(tx)
                sender = _hex_value(tx.get('from'), _EVM_ADDRESS)
                recipient = _hex_value(tx.get('to'), _EVM_ADDRESS)
                if address not in (sender, recipient):
                    continue
                amount = _quantity(tx.get('value'))
                if not amount:
                    continue
                txid = _hex_value(tx.get('hash'), _EVM_WORD)
                index = _quantity(tx.get('transactionIndex'))
                if (not txid or index is None or not sender
                        or _hex_value(tx.get('blockHash'), _EVM_WORD) != block_hash
                        or _quantity(tx.get('blockNumber')) != height):
                    raise ValueError('OMNI_HISTORY_TX_IDENTITY')
                rows.append(_row(
                    asset, txid, sender, recipient, amount, status='UNKNOWN', block_hash=block_hash,
                    block_number=height, timestamp=_quantity(block.get('timestamp')), index=index,
                    verification='RPC_FINALIZED', fee_asset_symbol=network['symbol'],
                ))
    page, next_position = _evm_page(rows, low, high, before, window)
    unread = _evm_native_receipts(network, page)
    message = f'Direkta överföringar i finaliserade block {low}–{high}. Interna kontraktsöverföringar kräver en indexerad källa.'
    if unread:
        message += ' Vissa transaktionskvitton är inte tillgängliga från källan.'
    return page, next_position, message, unread


def _public_address(network, value):
    if not isinstance(value, str) or len(value) > 160:
        return None
    try:
        return store.address_for(network, value)
    except ValueError:
        return None


def _utxo_rows(asset, address, txid, senders, outputs, **metadata):
    owners = set(senders)
    sender = next(iter(owners)) if len(owners) == 1 else None
    rows = []
    for index, recipient, amount in outputs:
        if amount is None or recipient is None or index is None:
            continue
        if (recipient == address and address not in owners) or (sender == address and recipient != address):
            rows.append(_row(asset, txid, sender, recipient, amount, index=index, **metadata))
    if address in owners and (len(owners) != 1 or not rows):
        rows.append(_row(asset, txid, address, None, None, index=-1, **metadata))
    return rows


def _btc_history(network, asset, address, position):
    if position is not None and _hex_value(position, _HASH) != position:
        raise ValueError('OMNI_HISTORY_CURSOR')
    endpoint = network['endpoint'].rstrip('/')
    if omni_rpc._text(endpoint + '/block-height/0') != _BTC_GENESIS:
        raise ValueError('OMNI_WRONG_CHAIN')
    url = endpoint + '/address/' + quote(address, safe='') + '/txs/chain'
    transactions = omni_rpc._json(url + ('/' + position if position else ''), max_bytes=8 * 1024 * 1024)
    if not isinstance(transactions, list) or len(transactions) > 25:
        raise ValueError('OMNI_HISTORY_BTC_PAGE')
    rows = []
    seen = {position}
    for tx in transactions:
        tx = _object(tx)
        txid = _hex_value(tx.get('txid'), _HASH)
        status = _object(tx.get('status'))
        block_hash = _hex_value(status.get('block_hash'), _HASH)
        height = _natural(status.get('block_height'))
        if not txid or txid in seen or status.get('confirmed') is not True or not block_hash or height is None:
            raise ValueError('OMNI_HISTORY_BTC_TX')
        seen.add(txid)
        senders = [
            _public_address(network, _object(_object(item).get('prevout')).get('scriptpubkey_address'))
            for item in _array(tx.get('vin'))
        ]
        outputs = [
            (index, _public_address(network, item.get('scriptpubkey_address')), _natural(item.get('value')))
            for index, item in enumerate(map(_object, _array(tx.get('vout'))))
        ]
        rows.extend(_utxo_rows(
            asset, address, txid, senders, outputs, fee=_natural(tx.get('fee')), block_hash=block_hash,
            block_number=height, timestamp=_natural(status.get('block_time')),
            verification='RPC_CONFIRMED', fee_asset_symbol='BTC',
        ))
    message = 'Bekräftade Bitcoin-transaktioner. Belopp och motpart visas där en enskild överföring kan härledas från transaktionens utgångar.'
    return rows, txid if len(transactions) == 25 else None, message, False


def _kaspa_history(network, asset, address, position):
    if position is not None and (type(position) is not int or not 0 < position < 2**64):
        raise ValueError('OMNI_HISTORY_CURSOR')
    endpoint = network['endpoint'].rstrip('/')
    if _object(omni_rpc._json(endpoint + '/info/blockdag')).get('networkName') != 'kaspa-mainnet':
        raise ValueError('OMNI_WRONG_CHAIN')
    query = {'limit': 20, 'resolve_previous_outpoints': 'light', 'acceptance': 'accepted'}
    if position:
        query['before'] = position
    url = endpoint + '/addresses/' + quote(address, safe='') + '/full-transactions-page?' + urlencode(query)
    transactions = omni_rpc._json(url, max_bytes=8 * 1024 * 1024)
    if not isinstance(transactions, list) or len(transactions) > 256:
        raise ValueError('OMNI_HISTORY_KASPA_PAGE')
    rows, times = [], []
    seen = set()
    for tx in map(_object, transactions):
        txid = _hex_value(tx.get('transaction_id'), _HASH)
        milliseconds = _natural(tx.get('block_time'))
        if not txid or txid in seen or not milliseconds or (position is not None and milliseconds >= position):
            raise ValueError('OMNI_HISTORY_KASPA_TX')
        times.append(milliseconds)
        seen.add(txid)
        if tx.get('is_accepted') is not True:
            continue
        inputs = [_object(item) for item in _array(tx.get('inputs'))]
        senders = [_public_address(network, item.get('previous_outpoint_address')) for item in inputs]
        outputs = [
            (_natural(item.get('index')), _public_address(network, item.get('script_public_key_address')),
             _natural(item.get('amount')))
            for item in map(_object, _array(tx.get('outputs')))
        ]
        output_total = [amount for _, _, amount in outputs]
        input_total = [_natural(item.get('previous_outpoint_amount')) for item in inputs]
        fee = None
        if input_total and None not in input_total and None not in output_total:
            fee = _natural(sum(input_total) - sum(output_total))
        rows.extend(_utxo_rows(
            asset, address, txid, senders, outputs, fee=fee,
            block_hash=_hex_value(tx.get('accepting_block_hash'), _HASH),
            timestamp=milliseconds / 1000, verification='RPC_ACCEPTED', fee_asset_symbol='KAS',
            accepting_blue_score=_natural(tx.get('accepting_block_blue_score')),
        ))
    rows.sort(key=lambda row: row['time'], reverse=True)
    message = 'Accepterade KAS-transaktioner för adressen. Enskilda belopp visas där transaktionens utgångar kan härledas.'
    return rows, min(times) if times else None, message, False


def _tron_address(network, value):
    if isinstance(value, str) and re.fullmatch(r'41[0-9a-fA-F]{40}', value):
        from backend.crypto_keys import b58encode

        raw = bytes.fromhex(value)
        checksum = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
        value = b58encode(raw + checksum)
    return _public_address(network, value)


def _tron_history(network, asset, address, position):
    def valid_fingerprint(value):
        return isinstance(value, str) and re.fullmatch(r'[0-9a-zA-Z_+/=\-]{1,512}', value)

    if position is not None and not valid_fingerprint(position):
        raise ValueError('OMNI_HISTORY_CURSOR')
    endpoint = network['endpoint'].rstrip('/')
    chain = omni_rpc.rpc(dict(network, endpoint=endpoint + '/jsonrpc'), 'eth_chainId', [])
    if _quantity(chain) != 728126428:
        raise ValueError('OMNI_WRONG_CHAIN')
    query = {'only_confirmed': 'true', 'limit': 20, 'order_by': 'block_timestamp,desc'}
    if position:
        query['fingerprint'] = position
    url = endpoint + '/v1/accounts/' + quote(address, safe='') + '/transactions?' + urlencode(query)
    response = _object(omni_rpc._json(url))
    transactions = response.get('data')
    if response.get('success') is not True or not isinstance(transactions, list) or len(transactions) > 20:
        raise ValueError('OMNI_HISTORY_TRON_PAGE')
    rows = []
    for tx in map(_object, transactions):
        status = _array(tx.get('ret'))
        parsed = _object(tx.get('raw_data'))
        contracts = _array(parsed.get('contract'))
        for index, action in enumerate(map(_object, contracts)):
            if action.get('type') != 'TransferContract':
                continue
            value = _object(_object(action.get('parameter')).get('value'))
            sender = _tron_address(network, value.get('owner_address'))
            recipient = _tron_address(network, value.get('to_address'))
            amount = _natural(value.get('amount'))
            txid = _hex_value(tx.get('txID'), _HASH)
            height = _natural(tx.get('blockNumber'))
            timestamp = _natural(tx.get('block_timestamp'))
            if address not in (sender, recipient) or not sender or not recipient or amount is None:
                continue
            if not txid or height is None or timestamp is None:
                raise ValueError('OMNI_HISTORY_TRON_TX')
            receipt = _object(status[index]) if index < len(status) else {}
            outcome = receipt.get('contractRet')
            rows.append(_row(
                asset, txid, sender, recipient, amount, fee=_natural(receipt.get('fee')),
                status='APPLIED' if outcome == 'SUCCESS' else ('REJECTED' if outcome else 'UNKNOWN'),
                block_number=height, index=index, timestamp=timestamp / 1000,
                verification='RPC_CONFIRMED', fee_asset_symbol='TRX',
            ))
    fingerprint = _object(response.get('meta')).get('fingerprint')
    if fingerprint and (not valid_fingerprint(fingerprint) or fingerprint == position):
        raise ValueError('OMNI_HISTORY_TRON_CURSOR')
    return rows, fingerprint or None, 'Bekräftade direkta TRX-överföringar från TronGrid.', False


def _cardano_page(endpoint, address, position):
    query = {'order': 'block_height.desc,tx_hash.desc', 'limit': 20}
    if position is not None:
        if (not isinstance(position, list) or len(position) != 2 or type(position[0]) is not int
                or not 0 <= position[0] < 2**64 or not isinstance(position[1], str)
                or _hex_value(position[1], _HASH) != position[1]):
            raise ValueError('OMNI_HISTORY_CURSOR')
        height, txid = position
        query['or'] = f'(block_height.lt.{height},and(block_height.eq.{height},tx_hash.lt.{txid}))'
    result = omni_rpc._json(endpoint + '/address_txs?' + urlencode(query), {'_addresses': [address]})
    if not isinstance(result, list) or len(result) > 20:
        raise ValueError('OMNI_HISTORY_CARDANO_PAGE')
    candidates = {}
    for item in map(_object, result):
        txid = _hex_value(item.get('tx_hash'), _HASH)
        height = _natural(item.get('block_height'))
        if not txid or height is None or txid in candidates or (position and [height, txid] >= position):
            raise ValueError('OMNI_HISTORY_CARDANO_TX')
        candidates[txid] = height
    return candidates


def _cardano_history(network, asset, address, position):
    endpoint = network['endpoint'].rstrip('/')
    genesis = omni_rpc._json(endpoint + '/genesis')
    if (not isinstance(genesis, list) or len(genesis) != 1
            or _natural(_object(genesis[0]).get('networkmagic')) != 764824073):
        raise ValueError('OMNI_WRONG_CHAIN')
    candidates = _cardano_page(endpoint, address, position)
    message = 'Bekräftade ADA-transaktioner för den valda betalningsadressen. Belopp visas där enskilda utgångar kan härledas.'
    if not candidates:
        return [], None, message, False
    details = omni_rpc._json(endpoint + '/tx_info', {
        '_tx_hashes': list(candidates), '_inputs': True, '_scripts': True,
    }, max_bytes=8 * 1024 * 1024)
    if not isinstance(details, list) or len(details) > len(candidates):
        raise ValueError('OMNI_HISTORY_CARDANO_DETAILS')
    rows, seen = [], set()

    def payment_address(item):
        return _public_address(network, _object(item.get('payment_addr')).get('bech32'))

    for tx in map(_object, details):
        txid = _hex_value(tx.get('tx_hash'), _HASH)
        height = _natural(tx.get('block_height'))
        block_hash = _hex_value(tx.get('block_hash'), _HASH)
        if txid not in candidates or txid in seen or height != candidates[txid] or not block_hash:
            raise ValueError('OMNI_HISTORY_CARDANO_DETAILS')
        seen.add(txid)
        contracts = _array(tx.get('plutus_contracts'))
        if any(_object(contract).get('valid_contract') is False for contract in contracts):
            continue
        senders = [payment_address(item) for item in map(_object, _array(tx.get('inputs')))]
        outputs = [
            (_natural(item.get('tx_index')), payment_address(item), _natural(item.get('value')))
            for item in map(_object, _array(tx.get('outputs')))
        ]
        rows.extend(_utxo_rows(
            asset, address, txid, senders, outputs, fee=_natural(tx.get('fee')), block_hash=block_hash,
            block_number=height, timestamp=_natural(tx.get('tx_timestamp')),
            verification='RPC_CONFIRMED', fee_asset_symbol='ADA',
        ))
    rows.sort(key=lambda row: (row['block_number'], row['transaction_id']), reverse=True)
    next_position = list(min((height, txid) for txid, height in candidates.items())) if len(candidates) == 20 else None
    incomplete = len(seen) != len(candidates)
    if incomplete:
        message += ' Vissa transaktionsdetaljer saknas hos källan.'
    return rows, next_position, message, incomplete


def _lab_history(asset, address, position):
    from backend import omni_lab

    chain = asset['chain_id']
    value = omni_lab._load()
    if _object(value).get('chain_id') != chain:
        with store.db() as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='lab_history' AND type='table'").fetchone()
            saved = db.execute('SELECT body FROM lab_history WHERE chain_id=?', (chain,)).fetchone() if exists else None
        value = json.loads(saved['body']) if saved else None
    if (_object(value).get('chain_id') != chain or omni_lab.verify(value)['state'] != 'VERIFIED'
            or address not in value['genesis']['validators']):
        raise ValueError('OMNI_HISTORY_LAB_IDENTITY')
    if position is not None and (type(position) is not int or not 1 <= position <= value['height']):
        raise ValueError('OMNI_HISTORY_CURSOR')
    candidates = value['blocks'][:position - 1] if position else value['blocks']
    rows = []
    for receipt in reversed(candidates):
        block = receipt['block']
        envelope = block['tx']
        tx = envelope['body']
        if address not in (tx['sender'], tx['recipient']):
            continue
        if len(rows) == 24:
            return rows, rows[-1]['block_number'], 'Verifierade betalningar från den lokala labbkedjan.', False
        rows.append(_row(
            asset, omni_lab.digest(envelope), tx['sender'], tx['recipient'], int(tx['amount']), fee=int(tx['fee']),
            block_hash=omni_lab.digest(block), block_number=block['height'], verification='LOCAL_LEDGER_REPLAY',
            fee_asset_symbol=asset['symbol'],
        ))
    return rows, None, 'Verifierade betalningar från den lokala labbkedjan.', False


def _decode_cursor(cursor, scope):
    if cursor in ('', None):
        return None
    if not isinstance(cursor, str) or len(cursor) > 2048:
        raise ValueError('OMNI_HISTORY_CURSOR')
    entry = _object(json.loads(cursor))
    if entry.get('scope') != scope or 'position' not in entry:
        raise ValueError('OMNI_HISTORY_CURSOR')
    return entry['position']


def _wallet_identity(chain_id, asset_id, address):
    network = store.network(chain_id)
    asset = store.asset(asset_id)
    if asset['chain_id'] != network['id']:
        raise ValueError('OMNI_HISTORY_ASSET_NETWORK')
    address = store.address_for(network, address)
    if network['family'] != 'gglab':
        with store.db() as db:
            account = db.execute('SELECT 1 FROM accounts WHERE chain_id=? AND address=?', (chain_id, address)).fetchone()
        if not account:
            raise ValueError('OMNI_HISTORY_ACCOUNT')
    return network, asset, address


def list_asset_history(chain_id, asset_id, address, *, cursor=None):
    """Read one page for the selected wallet account and asset."""
    try:
        network, asset, address = _wallet_identity(chain_id, asset_id, address)
    except (KeyError, TypeError, ValueError):
        return {'state': 'UNAVAILABLE', 'rows': [], 'message': 'Välj ett konto och en tillgång på samma nätverk.'}

    family, namespace = network['family'], asset['namespace']
    result = {'chain_id': chain_id, 'asset_id': asset_id, 'address': address, 'rows': []}
    scope = hashlib.sha256(store.pack([chain_id, asset_id, address]).encode()).hexdigest()
    try:
        position = _decode_cursor(cursor, scope)
        if family == 'solana' and namespace in ('native', 'token'):
            page = _sol_history(network, asset, address, position)
        elif family == 'evm' and namespace in ('native', 'erc20'):
            if asset.get('metadata') == 'DECIMALS_UNKNOWN':
                return dict(result, state='UNAVAILABLE', message='Tokenkontraktets decimaler har ännu inte verifierats.')
            omni_rpc._evm_identity(network)
            read = _evm_native if namespace == 'native' else _evm_erc20
            page = read(network, asset, address, position)
        elif family == 'bitcoin' and namespace == 'native':
            page = _btc_history(network, asset, address, position)
        elif family == 'kaspa' and namespace == 'native':
            page = _kaspa_history(network, asset, address, position)
        elif family == 'tron' and namespace == 'native':
            page = _tron_history(network, asset, address, position)
        elif family == 'cardano' and namespace == 'native':
            page = _cardano_history(network, asset, address, position)
        elif family == 'gglab' and namespace == 'native':
            page = _lab_history(asset, address, position)
        else:
            return dict(result, state='UNAVAILABLE', message='Nätverket saknar en ansluten historikkälla för den här tillgången.')
    except (KeyError, TypeError, ValueError, OSError, http.client.HTTPException):
        return dict(result, state='READ_FAILED', message='Transaktionshistoriken kunde inte läsas från källan. Försök igen.')

    rows, next_position, message, incomplete = page
    next_cursor = store.pack({'scope': scope, 'position': next_position}) if next_position is not None else None
    return dict(result, state='PARTIAL' if incomplete else 'READY', rows=rows,
                next_cursor=next_cursor, message=message)
