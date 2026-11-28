"""One manual CLI/Desktop pool workflow over the protected pool/account APIs.

Reviews create no registration, block, nonce, payment or mining actor. PAYOUT
retains originals; only explicit SUBMIT_PAYOUT requests their once-only transport.
Finite proof continuation keeps the same UNSENT original. Its durable transport
claim belongs immediately before the RPC, never before local proof work.
"""
import base64
from contextlib import closing, ExitStack
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time

from backend import gg_financial_dag as financial, gg_financial_protocol as protocol
from backend import gg_financial_economy as economy, gg_financial_wire as wire
from backend import gg_protocol_host as host
from backend import gg_protocol_participation as participation
from backend.application_paths import DATA_HOME
from backend.gg_account_address import format_address, parse_address
from backend.gg_financial_account import AccountProfile
from backend.gg_financial_pool import PoolBook, DOMAIN as POOL_DOMAIN, MAX_FILE
from backend.gg_node_store import pack, unpack
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_protocol_payments import _fresh
from backend.gg_protocol_producer import decode_core, core_id
from backend.platform_files import is_link, secure_open

COMMANDS = {
    'protocol.pool_operator_status': {'pool', 'income_index'},
    'protocol.pool_operator_review': {'mode', 'pool', 'account_profile', 'producer_slot', 'operator',
        'commission_bps', 'income_index', 'offset', 'limit', 'payout', 'expected_generation'},
    'protocol.pool_operator_confirm': {'review_id', 'expected_generation'},
    'protocol.pool_operator_cancel': {'review_id', 'expected_generation'},
}
MODES = {'OPEN', 'CREATE', 'SHARE', 'STOP_SHARE', 'INCOME', 'PAYOUT', 'SUBMIT_PAYOUT', 'VERIFY_PAYOUT'}


def _require(value, code='SOURCE_CHANGED'):
    if not value: raise ValueError('GG_POOL_OPERATOR_' + code)


def _error(error):
    value = str(error)
    return value if re.fullmatch(r'GG_[A-Z0-9_]{1,120}', value) else 'GG_POOL_OPERATOR_UNAVAILABLE'


def _generation(controller, args):
    current = getattr(controller, '_connection_generation', 0)
    if 'expected_generation' in args:
        _require(type(args['expected_generation']) is int and args['expected_generation'] == current)
    return current


def _context(controller, *, fresh=True):
    node = controller.node; owner = controller.owner
    _require(type(node) is OwnedProtocolNode and node.role in ('VALIDATOR','REPLICA'), 'OWNED_FULL_NODE_REQUIRED')
    _require(owner is not None and node.owner is owner and not owner._closed and not owner._failed
        and owner._db is not None and owner._lease is not None and node._lease is not None
        and not node.profile._closed and not node.profile._failed and node.profile._db is not None
        and node.profile._lease is not None and not controller._cancel.is_set(), 'OWNED_NODE_REQUIRED')
    return node, owner, _fresh(controller, node) if fresh else None


def _epoch(core):
    if core is None: return None
    state = core['state']['protocol']
    return (str(state['economics']['next_epoch']), str(state['committee']['epoch']))


def _contract(node, core):
    if core is None: return None
    return participation._semantic_contract(node, core)


def _account(controller, name, node, core):
    account = controller.accounts.get(name)
    _require(type(account) is AccountProfile, 'ACCOUNT_OPEN_REQUIRED')
    account._check(); _require(account.anchor() == node.anchor, 'ACCOUNT_NETWORK')
    packet = node.selected_proof('account', account.public_address(), packet=core)
    result = financial.verify_account(packet, node.anchor, account.public_address(), binary=node.binary, stamp=node._stamp)
    _require(result.get('financial_account_exists') is True, 'REGISTERED_ACCOUNT_REQUIRED')
    return result


def _producer(node, owner, slot, core):
    _require(type(slot) is int and slot in (0, 1), 'PRODUCER_SLOT')
    keys = owner.descriptor()['public_keys']; key = keys[slot + 1]
    selector = {'namespace': 'producers', 'key': key}
    packet = node.selected_proof('registry', selector, packet=core)
    result = protocol.verify_selected(packet, node.anchor, registry=selector, binary=node.binary, stamp=node._stamp)
    _require(result.get('financial_registry_exists') is True, 'REGISTERED_PRODUCER_REQUIRED')
    record = unpack(base64.b64decode(result['financial_registry_value'], validate=True)); invite = record['invite']['body']
    _require(invite['producer_key'] == key and invite['owner_peer_key'] == keys[0]
        and invite['node_key'] == node.node_key, 'OWN_PRODUCER_REQUIRED')
    return key, invite['reward_account']


def _config(config):
    return {'commission_bps': config['commission_bps'], 'operator_address': format_address(config['operator']),
        'reward_address': format_address(config['reward_account']), 'schema': config['schema']}


def _book(controller, name, node, owner):
    book = controller.pools.get(name)
    _require(type(book) is PoolBook, 'POOL_OPEN_REQUIRED')
    book._check()
    _require(book.trust == node.anchor and book.config['control_key'] == owner.descriptor()['public_keys'][0], 'OWN_POOL_REQUIRED')
    return book


def _disk(node, owner, name, choices, *, create=False):
    root = Path(DATA_HOME) / 'goldgoblins/protocol-pools' / owner.descriptor()['public_keys'][0] / name
    _require(not str(root).startswith(('\\\\', '//')) and not any(is_link(p) for p in (root, *root.parents)), 'BOOK_PATH')
    if create:
        _require(not root.exists(), 'BOOK_ALREADY_EXISTS'); return (str(root), None)
    path = root / 'pool.sqlite3'; lock = root / 'book.lock'
    _require(root.is_dir() and not is_link(path) and not is_link(lock), 'BOOK_PATH')
    fd = secure_open(path, os.O_RDONLY, 0o600)
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= MAX_FILE, 'BOOK_PATH')
        with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True, timeout=0)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            row = db.execute('SELECT length(record) FROM head WHERE id=1').fetchone()
            _require(row is not None and 0 < row[0] <= 16384, 'BOOK_HEAD')
            raw = bytes(db.execute('SELECT record FROM head WHERE id=1').fetchone()[0]); signed = unpack(raw)
        protocol._signature(owner.descriptor()['public_keys'][0], signed['signature'], POOL_DOMAIN + b'HEAD\0' + pack(signed['body']))
        _require(pack(signed) == raw and signed['body']['config'] == choices, 'IMMUTABLE_CONFIG')
        current = path.stat(); lease = lock.stat()
        _require((current.st_dev, current.st_ino) == (info.st_dev, info.st_ino) and stat.S_ISREG(lease.st_mode)
            and lease.st_nlink == 1 and lease.st_size == 1, 'BOOK_PATH')
        return (str(root), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, lease.st_dev, lease.st_ino, raw)
    finally: os.close(fd)


def _account_intent(account, proof):
    if account is None: return None
    body = account._body; proof = proof if proof is not None else account._account
    nonce = account._nonce(proof) if proof is not None else None
    pending = account._original_for_nonce(nonce) if nonce is not None else None
    return pack([account.public_address(), nonce, body['next_nonce'], body['batch_head'], body['batch_count'],
        body.get('operation_submissions'), body.get('payment_submissions'),
        hashlib.sha256(pending).hexdigest() if pending is not None else None])


def _binding(controller, node, owner, core, account, book, *, account_proof=None, contract=None):
    start = getattr(controller, '_operator_start_record', None)
    objects = (node, node._node, owner, owner._db, node.profile, node.profile._db,
        getattr(node, '_native_resource_attempt', None), account, account._db if account else None,
        book, book._db if book else None, controller._relay, controller._relay_session, start, controller.producer)
    values = (owner._lease, node.profile._lease, node._lease, getattr(controller, '_connection_generation', 0),
        contract if contract is not None else _contract(node, core), pack(node.anchor), pack(node.settings), account._lease if account else None,
        _account_intent(account, account_proof), book._lease if book else None,
        pack(book.config) if book else None,
        pack(getattr(controller, '_relay_config', None)), pack(start['config'] if start else None))
    return objects, values


def _same(left, right):
    return all(a is b for a, b in zip(left[0], right[0])) and left[1] == right[1]


def _release(controller, row):
    if row.get('host_review'):
        controller.dispatch('protocol.host_pair_cancel', {'review_id': row['host_review']})
    if row.get('payout_review') is not None and controller._pool_reviews.get(row['pool']) is row['payout_review']:
        controller._pool_reviews.pop(row['pool'], None)


def _tables(controller):
    if not hasattr(controller, '_pool_operator_reviews'): controller._pool_operator_reviews = {}
    rows = controller._pool_operator_reviews
    for identifier, row in tuple(rows.items()):
        if time.monotonic() - row['created'] > 120:
            rows.pop(identifier); _release(controller, row)
    return rows


def clear_reviews(controller):
    """Consume ephemeral intentions before stop/reset; originals stay intact."""
    rows = getattr(controller, '_pool_operator_reviews', {})
    controller._pool_operator_reviews = {}
    errors = []
    for row in tuple(rows.values()):
        try: _release(controller, row)
        except Exception as error:
            errors.append(_error(error))
            getattr(controller, '_host_reviews', {}).pop(row.get('host_review'), None)
            if getattr(controller, '_pool_reviews', {}).get(row['pool']) is row.get('payout_review'):
                getattr(controller, '_pool_reviews', {}).pop(row['pool'], None)
    return {'cleared_reviews': len(rows), 'errors': errors}


def _liabilities(value):
    result = deepcopy(value)
    for field in ('unpaid', 'retained_in_reward_account'):
        result[field] = [{**row, 'address': format_address(row['address'])} for row in value[field]]
    return result


def _payout(book, payout, account=None, *, recover=False, maximum=None):
    _require(type(payout) is str and re.fullmatch(r'[0-9]+:[0-9]+', payout), 'PAYOUT_ID')
    prepared = book._get('PREPARED', payout); _require(prepared is not None, 'PAYOUT_PREPARE_REQUIRED')
    reference = prepared['data']['account_batch']
    original = book._get('ORIGINAL', payout)
    raw = base64.b64decode(original['data']['document'], validate=True) if original else None
    if raw is None and recover:
        _require(account is not None, 'OWNED_REWARD_ACCOUNT_REQUIRED')
        number = int(reference['number']) if isinstance(reference, dict) else reference
        if account.batch_count() >= number: raw = account.original(reference)
    _require(raw is not None, 'PAYOUT_ORIGINAL_REQUIRED')
    payments = wire.decode_payment_document(raw, book.trust)
    if maximum is not None: _require(1 <= len(payments) <= maximum, 'PAYOUT_SINGLE_CORE_LIMIT')
    if account is not None:
        _require(account.public_address() == book.config['reward_account'] and account.original(reference) == raw,
            'PAYOUT_ORIGINAL_MISMATCH')
    if recover: _require(book.resume_original(payout, account) == raw, 'PAYOUT_ORIGINAL_MISMATCH')
    return prepared, raw, payments


def _outputs(payments):
    return [{'recipient': format_address(p['body']['recipient']), 'amount_atomic': p['body']['amount_atomic'],
        'max_fee_atomic': p['body']['max_fee_atomic']} for p in payments]


def _verify_payout(controller, row, node, owner, core):
    """Discover bounded own cores; only the existing SDK receipt path marks PAID."""
    book = row['book']; payout = row['payout']; _, raw, payments = _payout(book, payout)
    _require(raw == row['raw'], 'PAYOUT_ORIGINAL_MISMATCH')
    offset, end = row['payment_range']; receipts = []; unresolved = []; pending = {}
    contract = _contract(node, core)
    snapshot = _binding(controller, node, owner, core, None, book, contract=contract)
    deadline = time.monotonic() + 30; scanned = 0; stop_reason = None
    def check():
        _require(time.monotonic() < deadline, 'RECEIPT_DEADLINE')
        _require(not controller._cancel.is_set() and _same(snapshot,
            _binding(controller, node, owner, None, None, book, contract=contract)))
        node._check_start(); book._check()
    for index in range(offset, end):
        check(); identifier = wire.intent_id(pack(payments[index]))
        if book._get('PAID', identifier) is not None:
            receipts.append({'payment_index': index, 'state': 'SDK_CERTIFIED_APPLIED'})
        else: pending[pack(payments[index])] = index
    # Stream metadata only; at most one bounded original is resident per core.
    # The protected owner index locates originals, never establishes finality.
    with owner._lock:
        keys = owner.descriptor()['public_keys'][1:3]
        with closing(owner._db.execute('SELECT identifier,wire_hash,wire_bytes FROM protocol_cores WHERE producer IN (?,?) ORDER BY position DESC LIMIT 256', keys)) as rows:
            for identifier, digest, size in rows:
                if not pending: break
                try:
                    check(); scanned += 1
                    shape = owner._db.execute('SELECT length(core) FROM protocol_cores WHERE identifier=?', (identifier,)).fetchone()
                    _require(shape is not None and (shape[0] is None or 0 < shape[0] <= wire.MAX_RAW), 'CORE_ORIGINAL_MISMATCH')
                    raw_core = node.original_core(identifier) if shape[0] is None else bytes(owner._db.execute(
                        'SELECT core FROM protocol_cores WHERE identifier=?', (identifier,)).fetchone()[0])
                    _require(len(raw_core) == size and hashlib.sha256(raw_core).hexdigest() == digest, 'CORE_ORIGINAL_MISMATCH')
                    original = decode_core(raw_core, node.anchor, check=check)
                    _require(core_id(original) == identifier, 'CORE_ORIGINAL_MISMATCH')
                    for position, payment in enumerate(original['body']['payments']):
                        if position % 64 == 0: check()
                        encoded = pack(payment); index = pending.get(encoded)
                        if index is None: continue
                        try:
                            packet = node.selected_proof('receipt', {'block': identifier, 'index': position}, packet=core)
                            check(); book.remember_applied(payout, index, packet)
                            receipts.append({'payment_index': index, 'state': 'SDK_CERTIFIED_APPLIED'}); pending.pop(encoded)
                        except Exception as error:
                            if _error(error) in ('GG_POOL_OPERATOR_SOURCE_CHANGED', 'GG_POOL_OPERATOR_RECEIPT_DEADLINE'): raise
                            # Keep looking: an earlier exact core may hold the
                            # selected receipt. A failed lookup never marks PAID.
                            stop_reason = _error(error)
                except Exception as error:
                    stop_reason = _error(error)
                    if stop_reason in ('GG_POOL_OPERATOR_SOURCE_CHANGED', 'GG_POOL_OPERATOR_RECEIPT_DEADLINE',
                            'GG_PROTOCOL_TARGET_STOPPED', 'GG_PROTOCOL_NODE_RECOVERING'): break
    for index in sorted(pending.values()):
        unresolved.append({'payment_index': index, 'reason': stop_reason or 'GG_POOL_PAYOUT_RECEIPT_NOT_DISCOVERED'})
    return {'state': 'PAYOUT_RECEIPTS_UNRESOLVED' if unresolved else 'PAYOUT_RECEIPTS_VERIFIED',
        'payout': payout, 'receipts': sorted(receipts, key=lambda r: r['payment_index']), 'unresolved': unresolved,
        'checked_payments': end - offset, 'offset': offset, 'next_offset': end, 'more_payments': end < len(payments),
        'cores_scanned': scanned, 'discovery_complete': not unresolved, 'read_only': True}


def _history(book, selected=None):
    # Bounded discovery is explicitly partial; exact liabilities always come
    # from PoolBook, never adapter-side share/commission arithmetic.
    indices = []; complete = True
    with closing(book._all_events()) as events:
        for count, (_, _, _, _, raw) in enumerate(events):
            if count >= 4096: complete = False; break
            event = book._decode_event(raw)
            if event['kind'] == 'INCOME' and event['identifier'] not in indices:
                if len(indices) == 16: complete = False; break
                indices.append(event['identifier'])
    if selected is not None and selected not in indices: indices = [selected, *indices[:15]]; complete = False
    result = []
    for index in indices:
        value = _liabilities(book.liabilities(index)); payouts = []
        for row in book._rows('PREPARED', value['epoch']):
            if row['data']['income'] != index: continue
            original = book._get('ORIGINAL', row['identifier']); stage = 'PREPARED'
            if original:
                stage = 'ORIGINAL_RETAINED'
                payments = wire.decode_payment_document(base64.b64decode(original['data']['document'], validate=True), book.trust)
                if payments and all(book._get('PAID', wire.intent_id(pack(payment))) is not None for payment in payments):
                    stage = 'SDK_CERTIFIED_APPLIED'
            payouts.append({'payout': row['identifier'], 'state': stage, 'stage': stage,
                'first_allocation': row['data']['offset'], 'last_allocation_exclusive': row['data']['end']})
            if len(payouts) == 64: complete = False; break
        value['payouts'] = payouts; result.append(value)
    return result, complete


def status(controller, args):
    node = controller.node; owner = controller.owner; core = None
    result = {'schema': 'gg.protocol.pool-operator.v1', 'state': 'POOL_OPERATOR_STATUS',
        'source_role': getattr(node, 'role', 'STOPPED'), 'source_generation': _generation(controller, {}),
        'epoch': None, 'ready': False, 'pools': [], 'accounts': [], 'producer_slots': [], 'errors': [],
        'payments_executed_asserted': False}
    try:
        node, owner, core = _context(controller); result.update(ready=True, epoch=_epoch(core)[0])
    except Exception as error:
        result['errors'].append({'scope': 'source', 'error': _error(error)})
    for name, account in tuple(controller.accounts.items()):
        row = {'account_profile': name, 'registered': None}
        try:
            with account._lock:
                account._check(); row['address'] = format_address(account.public_address())
                if core is not None: _account(controller, name, node, core); row['registered'] = True
        except Exception as error:
            row['error'] = _error(error)
            if str(error) == 'GG_POOL_OPERATOR_REGISTERED_ACCOUNT_REQUIRED': row['registered'] = False
        result['accounts'].append(row)
    keys = owner.descriptor()['public_keys'][1:3] if owner is not None and not owner._closed and not owner._failed else []
    for slot, key in enumerate(keys):
        row = {'producer_slot': slot, 'producer_key': key, 'registered': None}
        try:
            if core is not None:
                _, address = _producer(node, owner, slot, core); row.update(registered=True, reward_address=format_address(address))
        except Exception as error:
            row['error'] = _error(error)
            if str(error) == 'GG_POOL_OPERATOR_REGISTERED_PRODUCER_REQUIRED': row['registered'] = False
        result['producer_slots'].append(row)
    policy = getattr(controller, '_relay_policy', None) or {}
    for name, book in tuple(controller.pools.items()):
        row = {'pool': name, 'sharing': bool(host._ready(controller) and policy.get('pool') == name)}
        try:
            with book._lock:
                book._check(); row['config'] = _config(book.config)
                if core is not None: _book(controller, name, node, owner)
                selected = args.get('income_index') if args.get('pool') == name else None
                if selected is not None: selected = str(economy._number(selected, 2**32, positive=True))
                row['incomes'], row['history_complete'] = _history(book, selected)
                if selected is not None:
                    result['liabilities'] = next(value for value in row['incomes'] if value['income_index'] == selected)
            if row['sharing']: row['producer_slot'] = policy['producer_slot']
        except Exception as error: row['error'] = _error(error)
        result['pools'].append(row)
    if getattr(controller, '_host_relay_unavailable', ''):
        result['errors'].append({'scope': 'host', 'error': _error(controller._host_relay_unavailable)})
    return result


def review(controller, args):
    _generation(controller, args); mode = args.get('mode'); name = args.get('pool')
    _require(type(mode) is str and mode in MODES, 'MODE')
    _require(type(name) is str and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', name), 'POOL_NAME')
    fields = {'OPEN': {'account_profile', 'producer_slot', 'operator', 'commission_bps'},
        'CREATE': {'account_profile', 'producer_slot', 'operator', 'commission_bps'},
        'SHARE': {'producer_slot'}, 'STOP_SHARE': set(), 'INCOME': {'income_index'},
        'PAYOUT': {'account_profile', 'payout'} if 'payout' in args else {'account_profile', 'income_index', 'offset', 'limit'},
        'SUBMIT_PAYOUT': {'account_profile', 'payout', 'producer_slot'},
        'VERIFY_PAYOUT': {'payout', 'offset', 'limit'}}[mode]
    _require(not set(args) - fields - {'mode', 'pool', 'expected_generation'}, 'CHOICES')
    rows = _tables(controller); _require(len(rows) < 2, 'REVIEW_LIMIT')
    node, owner, core = _context(controller, fresh=mode != 'STOP_SHARE')
    book = controller.pools.get(name); account = None
    row = {'created': time.monotonic(), 'mode': mode, 'pool': name, 'choices': deepcopy(args)}
    with ExitStack() as locks:
        locks.callback(lambda: None if row.get('_retained') else _release(controller, row))
        if mode in ('OPEN', 'CREATE', 'PAYOUT', 'SUBMIT_PAYOUT'):
            account = controller.accounts.get(args.get('account_profile'))
            _require(type(account) is AccountProfile, 'ACCOUNT_OPEN_REQUIRED'); locks.enter_context(account._lock)
            row['account_proof'] = _account(controller, args['account_profile'], node, core)
        if book is not None: locks.enter_context(book._lock); _book(controller, name, node, owner)
        summary = {'pool': name}; effect = mode
        if mode in ('OPEN', 'CREATE'):
            key, reward = _producer(node, owner, args.get('producer_slot'), core)
            _require(account.public_address() == reward, 'PRODUCER_REWARD_ACCOUNT')
            operator = parse_address(args.get('operator')); commission = args.get('commission_bps')
            # The core constructor owns config validation; this object owns no
            # database, lease or new key and cannot create a book.
            target = Path(DATA_HOME) / 'goldgoblins/protocol-pools' / owner.descriptor()['public_keys'][0] / name
            expected = PoolBook(target, owner.signers()[0], node.anchor, reward, operator, commission, binary=node.binary, stamp=node._stamp).config
            if book is not None:
                _require(mode == 'OPEN' and book.config == expected, 'IMMUTABLE_CONFIG')
            else: row['disk'] = _disk(node, owner, name, expected, create=mode == 'CREATE')
            row['config'] = deepcopy(expected)
            summary.update(_config(expected), account_profile=args['account_profile'], producer_slot=args['producer_slot'], producer_key=key)
        elif mode in ('SHARE', 'STOP_SHARE'):
            book = _book(controller, name, node, owner)
            if mode == 'SHARE':
                key, reward = _producer(node, owner, args.get('producer_slot'), core)
                _require(reward == book.config['reward_account'], 'PRODUCER_REWARD_ACCOUNT')
                summary.update(producer_slot=args['producer_slot'], producer_key=key,
                    opens_producer=controller.producer is None, pool_may_issue_block_jobs=True)
                row['opens_producer'] = controller.producer is None
                changes = {'pool': name, 'producer_slot': args['producer_slot']}
            else:
                policy = getattr(controller, '_relay_policy', None) or getattr(controller, '_relay_config', None) or {}
                _require(policy.get('pool') == name, 'POOL_NOT_SHARED')
                changes = {'pool': None, 'share_target': None}
            public = host.policy_review(controller, changes, disable_only=mode == 'STOP_SHARE')
            row['host_review'] = public['review_id']; summary.update(_config(book.config))
        elif mode == 'INCOME':
            book = _book(controller, name, node, owner)
            index = str(economy._number(args.get('income_index'), 2**32, positive=True))
            packet = node.selected_proof('reward', {'index': index, 'address': book.config['reward_account']}, packet=core)
            value = protocol.verify_selected(packet, node.anchor, reward={'index': index, 'address': book.config['reward_account']}, binary=node.binary, stamp=node._stamp)
            row.update(income_index=index, credit=pack([value['financial_reward_epoch'], value['financial_reward_credit']]))
            summary.update(income_index=index, epoch=value['financial_reward_epoch'], certified_income_atomic=value['financial_reward_credit']['amount_atomic'], reward_address=format_address(book.config['reward_account']))
        elif mode in ('SUBMIT_PAYOUT', 'VERIFY_PAYOUT'):
            book = _book(controller, name, node, owner); payout = args.get('payout')
            prepared, raw, payments = _payout(book, payout, account, recover=mode == 'SUBMIT_PAYOUT',
                maximum=5000 if mode == 'SUBMIT_PAYOUT' else None)
            row.update(payout=payout, raw=raw)
            summary.update(payout=payout, income_index=prepared['data']['income'],
                max_total_fee_atomic=prepared['data']['max_total_fee_atomic'], reward_address=format_address(book.config['reward_account']))
            if mode == 'SUBMIT_PAYOUT':
                key, _ = _producer(node, owner, args.get('producer_slot'), core)
                state = account.payment_submission_status(raw)['state']; _require(state == 'UNSENT', 'PAYOUT_ALREADY_ATTEMPTED')
                reference = prepared['data']['account_batch']; row['batch_number'] = str(reference['number'] if isinstance(reference, dict) else reference)
                row['opens_producer'] = controller.producer is None
                summary.update(outputs=_outputs(payments), payments=len(payments), submission_state=state,
                    producer_slot=args['producer_slot'], producer_key=key, opens_producer=row['opens_producer'],
                    one_time_submission=True, no_retry=True, finite_work_attempts=65536,
                    continues_same_original=True, maximum_broadcast_attempts=1)
                effect = 'SUBMIT_EXACT_PAYOUT_ONCE'
            else:
                offset = args.get('offset', 0); limit = args.get('limit', 32)
                _require(type(offset) is int and 0 <= offset < len(payments)
                    and type(limit) is int and 1 <= limit <= 32, 'RECEIPT_PAGE')
                end = min(len(payments), offset + limit); row['payment_range'] = (offset, end)
                summary.update(first_payment=offset, last_payment_exclusive=end, payments=end-offset,
                    outputs=_outputs(payments[offset:end]), read_only=True, receipts_only=True)
                effect = 'VERIFY_AND_RETAIN_CERTIFIED_PAYOUT_RECEIPTS'
        else:
            book = _book(controller, name, node, owner)
            _require(account.public_address() == book.config['reward_account'], 'OWNED_REWARD_ACCOUNT_REQUIRED')
            _require(not any(r['pool'] == name and r['mode'] == 'PAYOUT' for r in rows.values()), 'PAYOUT_REVIEW_PENDING')
            payout = args.get('payout')
            if payout is not None:
                _require(type(payout) is str and re.fullmatch(r'[0-9]+:[0-9]+', payout), 'PAYOUT_ID')
                prepared = book._get('PREPARED', payout); _require(prepared is not None, 'PAYOUT_PREPARE_REQUIRED')
                original = book._get('ORIGINAL', payout); row['payout'] = payout
                summary.update(payout=payout, income_index=prepared['data']['income'], first_allocation=prepared['data']['offset'], last_allocation_exclusive=prepared['data']['end'], payout_stage='ORIGINAL_RETAINED' if original else 'PREPARED', max_total_fee_atomic=prepared['data']['max_total_fee_atomic'])
                raw = base64.b64decode(original['data']['document'], validate=True) if original else None
                if raw is None:
                    reference = prepared['data']['account_batch']; number = int(reference['number']) if isinstance(reference, dict) else reference
                    if account.batch_count() >= number: raw = account.original(reference)
                if raw is not None:
                    payments = wire.decode_payment_document(raw, node.anchor)
                    summary['outputs'] = _outputs(payments)
                else: summary['original_available'] = False
                effect = 'RECOVER_PROTECTED_PAYOUT_ORIGINAL'
            else:
                _require(type(args.get('limit', 5000)) is int and 1 <= args.get('limit', 5000) <= 5000, 'PAYOUT_PAGE')
                choices = {'pool': name, 'account_profile': args['account_profile'], 'income_index': args.get('income_index'), 'offset': args.get('offset', 0), 'limit': args.get('limit', 5000)}
                public = controller._pool_command('protocol.pool_payout_review', choices)
                payout_review = controller._pool_reviews[name]; row['payout_review'] = payout_review
                summary.update({k: v for k, v in public.items() if k not in ('sender', 'first_nonce')})
                summary.update(income_index=str(payout_review.income), payout=str(payout_review.income) + ':' + str(payout_review.offset),
                    payout_stage='UNSIGNED_REVIEW', outputs=[{'recipient': format_address(address), 'amount_atomic': amount, 'max_fee_atomic': fee}
                        for (address, amount), fee in zip(payout_review.account_review._outputs, payout_review.account_review._fees)])
                effect = 'SIGN_AND_RETAIN_PAYOUT_ORIGINAL'
        row.update(account=account, book=book, binding=_binding(controller, node, owner, core, account, book,
            account_proof=row.get('account_proof')))
        row['_retained'] = True
    identifier = secrets.token_hex(16); rows[identifier] = row
    return {'state': 'POOL_OPERATOR_REVIEW', 'review_id': identifier, 'mode': mode, 'pool': name,
        'expires_in_seconds': 120, 'effect': effect, 'summary': summary,
        'broadcasts_original': mode == 'SUBMIT_PAYOUT', 'payments_executed_asserted': False}


def confirm(controller, args):
    _generation(controller, args); row = _tables(controller).pop(args.get('review_id'), None)
    _require(row is not None, 'REVIEW_REQUIRED')
    try:
        mode = row['mode']; choices = row['choices']; name = row['pool']
        node, owner, core = _context(controller, fresh=mode != 'STOP_SHARE')
        account = row['account']; book = row['book']
        with ExitStack() as locks:
            if account is not None: locks.enter_context(account._lock); account._check()
            if book is not None: locks.enter_context(book._lock); _book(controller, name, node, owner)
            _require(controller.accounts.get(choices.get('account_profile')) is account if account else True)
            account_proof = _account(controller, choices['account_profile'], node, core) if account is not None else None
            _require(controller.pools.get(name) is book and _same(row['binding'], _binding(controller, node, owner, core, account, book,
                account_proof=account_proof)))
            if mode in ('OPEN', 'CREATE', 'SHARE', 'SUBMIT_PAYOUT'):
                _, reward = _producer(node, owner, choices['producer_slot'], core)
                if mode != 'SUBMIT_PAYOUT':
                    _require(reward == (row['config'] if mode in ('OPEN', 'CREATE') else book.config)['reward_account'], 'PRODUCER_REWARD_ACCOUNT')
            if mode in ('OPEN', 'CREATE'):
                if book is None:
                    _require(row['disk'] == _disk(node, owner, name, row['config'], create=mode == 'CREATE'))
                    output = controller._pool_command('protocol.pool_create' if mode == 'CREATE' else 'protocol.pool_open', {'pool': name, 'account_profile': choices['account_profile'], 'operator': row['config']['operator'], 'commission_bps': row['config']['commission_bps']})
                else: output = {'state': 'PROTECTED_POOL_OPEN'}
                output['config'] = _config(row['config'])
            elif mode in ('SHARE', 'STOP_SHARE'):
                if row.get('opens_producer'): controller.dispatch('protocol.producer_open', {})
                output = controller.dispatch('protocol.host_pair_confirm', {'review_id': row['host_review']}); row.pop('host_review')
            elif mode == 'INCOME':
                selector = {'index': row['income_index'], 'address': book.config['reward_account']}
                packet = node.selected_proof('reward', selector, packet=core)
                value = protocol.verify_selected(packet, node.anchor, reward=selector, binary=node.binary, stamp=node._stamp)
                _require(row['credit'] == pack([value['financial_reward_epoch'], value['financial_reward_credit']]), 'INCOME_CHANGED')
                output = _liabilities(book.record_income(row['income_index'], packet)); output['state'] = 'CERTIFIED_POOL_INCOME_RECORDED'
            elif mode == 'SUBMIT_PAYOUT':
                _, raw, _ = _payout(book, row['payout'], account, recover=True, maximum=5000)
                _require(raw == row['raw'] and account.payment_submission_status(raw)['state'] == 'UNSENT', 'PAYOUT_ALREADY_ATTEMPTED')
                if row.get('opens_producer'): controller.dispatch('protocol.producer_open', {})
                output = controller.dispatch('protocol.submit_account', {'profile': choices['account_profile'],
                    'producer_slot': choices['producer_slot'], 'batch_number': row['batch_number'], 'transactions_per_block': 5000})
                output.update(payout=row['payout'], submission_requested=True, no_retry=True,
                    finite_work_attempts=65536, continues_same_original=True, maximum_broadcast_attempts=1)
            elif mode == 'VERIFY_PAYOUT': output = _verify_payout(controller, row, node, owner, core)
            elif row.get('payout') is not None:
                output = controller._pool_command('protocol.pool_resume', {'pool': name, 'account_profile': choices['account_profile'], 'payout': row['payout']})
            else:
                _require(controller._pool_reviews.get(name) is row['payout_review'], 'PAYOUT_REVIEW_CHANGED')
                prior = row['payout_review']
                packet = node.selected_proof('account', account.public_address(), packet=core)
                # Re-establish the core's required head binding after ordinary
                # observation/share/receipt progress; intent and fees must match.
                current = book.review_payout(prior.income, account, packet, offset=prior.offset, limit=prior.end-prior.offset)
                _require(current.prepared == prior.prepared and current.account_review._outputs == prior.account_review._outputs
                    and current.account_review._fees == prior.account_review._fees, 'PAYOUT_REVIEW_CHANGED')
                controller._pool_reviews[name] = current; row['payout_review'] = current
                output = controller._pool_command('protocol.pool_payout_sign', {'pool': name, 'account_profile': choices['account_profile']})
            if mode == 'PAYOUT':
                output['payout'] = row.get('payout') or str(row['payout_review'].income) + ':' + str(row['payout_review'].offset)
            return {**output, 'mode': mode, 'pool': name, 'broadcasts_original': mode == 'SUBMIT_PAYOUT', 'payments_executed_asserted': False}
    finally: _release(controller, row)


def dispatch(controller, command, args):
    if command not in COMMANDS or type(args) is not dict or set(args) - COMMANDS[command]:
        raise ValueError('GG_PROTOCOL_COMMAND')
    if command == 'protocol.pool_operator_status': return status(controller, args)
    if command == 'protocol.pool_operator_review': return review(controller, args)
    if command == 'protocol.pool_operator_confirm': return confirm(controller, args)
    if command == 'protocol.pool_operator_cancel':
        _generation(controller, args); row = _tables(controller).pop(args.get('review_id'), None)
        if row is not None: _release(controller, row)
        return {'state': 'CANCELLED', 'payments_executed_asserted': False}
    raise ValueError('GG_PROTOCOL_COMMAND')
