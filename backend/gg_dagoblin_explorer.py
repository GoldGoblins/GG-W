"""Bounded read-only exploration of the currently owned DAGoblin test chain."""
import base64
from contextlib import nullcontext
import json
import re
import time

from backend import gg_financial_wire as wire
from backend.gg_account_address import format_address, parse_address
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_node_store import pack, unpack
from backend.omni_assets import format_atomic


BLOCK_PAGE = 12
PAYMENT_PAGE = 15
BLOCKS_PER_SCAN = 4
READ_SECONDS = 18
PROOF_CLEANUP_SECONDS = 12
COMMANDS = {
    'protocol.scan_account': {'address', 'certificate_path', 'testnet_root', 'proof_path'},
    'protocol.scan_producer': {'producer_key', 'testnet_root'},
    'protocol.scan_overview': {'cursor', 'testnet_root'},
    'protocol.scan_search': {'query', 'cursor', 'testnet_root'},
    'protocol.scan_receipt': {'transaction_id', 'block_hash', 'index', 'certificate_path', 'testnet_root', 'proof_path'},
    'protocol.scan_wallet': {'chain_id', 'asset_id', 'address', 'cursor', 'testnet_root'},
    'protocol.scan_inclusion': {'start', 'limit', 'include_sdk_window', 'route_wallets',
                                'certificate_path', 'page_path', 'testnet_root'},
}


def _number(value, *, zero=False):
    if type(value) is int:
        value = str(value)
    return wire.counter(value, positive=not zero, maximum=2**64 - 1)


def _hash(value):
    if type(value) is not str or wire.HASH.fullmatch(value) is None:
        raise ValueError('GG_SCAN_HASH')
    return value


def _position(value, maximum):
    if value is None:
        return maximum, None
    if type(value) is not str or re.fullmatch(r'[1-9][0-9]{0,19}(?::[0-9]{1,5})?', value) is None:
        raise ValueError('GG_SCAN_CURSOR')
    block, separator, index = value.partition(':')
    order = min(_number(block), maximum)
    if order != int(block) or separator and not 0 <= int(index) < wire.MAX_PAYMENTS:
        raise ValueError('GG_SCAN_CURSOR')
    return order, int(index) if separator else None


def _check_source(runtime, source, generation):
    if (runtime.node is not source or getattr(runtime, '_connection_generation', 0) != generation
            or source is not None and runtime._cancel.is_set()):
        raise ValueError('GG_SCAN_SOURCE_CHANGED')


class _Read:
    def __init__(self, runtime, node, source, deadline, generation, checkpoint=None, *, exact_checkpoint=False):
        self.runtime = runtime
        self.node = node
        self.source = source
        self.epoch = node._node
        self.deadline = deadline
        self.generation = generation
        self.core = node.certified_state() if checkpoint is None else checkpoint
        self.exact_checkpoint = exact_checkpoint
        self.state = self.core['state']
        self.height = self.state['height'] + 1
        self.blocks = int(self.state['financial_dag']['blocks'])
        self.check()

    def check(self):
        _check_source(self.runtime, self.source, self.generation)
        if self.node._node is not self.epoch or not self.node.process_ready():
            raise ValueError('GG_SCAN_SOURCE_CHANGED')
        if time.monotonic() >= self.deadline:
            raise TimeoutError('GG_SCAN_READ_TIMEOUT')

    def check_selected_checkpoint(self, proof):
        if self.exact_checkpoint:
            from backend.gg_financial_protocol import BASE

            if not isinstance(proof, dict) or any(proof.get(field) != self.core[field] for field in BASE):
                raise ValueError('GG_SCAN_CHECKPOINT_MISMATCH')

    def discover(self, start, limit):
        self.check()
        page = self.node._query('/gg/financial-dag/recent-blocks', self.state['height'],
            pack({'start': str(start), 'limit': limit}))
        if (not isinstance(page, dict) or page.get('schema') != 'gg.financial.recent-blocks.v1'
                or page.get('height') != self.state['height'] or page.get('state_root') != self.state['state_root']
                or not isinstance(page.get('blocks'), list) or len(page['blocks']) != limit):
            raise ValueError('GG_SCAN_DISCOVERY_INVALID')
        found = []
        for offset, row in enumerate(page['blocks']):
            if not isinstance(row, dict) or row.get('index') != str(start + offset):
                raise ValueError('GG_SCAN_DISCOVERY_INVALID')
            found.append((start + offset, _hash(row.get('block'))))
        return found

    def account_with_proof(self, address):
        self.check()
        proof, verified = self.node.selected_verification('account', address, packet=self.core)
        self.check()
        self.check_selected_checkpoint(proof)
        exists = verified.get('financial_account_exists')
        if (verified.get('financial_account_verified') is not True
                or verified.get('financial_account_address') != address
                or str(verified.get('certificate_height')) != str(self.height)
                or type(exists) is not bool):
            raise ValueError('GG_SCAN_ACCOUNT_INVALID')
        account = verified['financial_account']
        row = {'address': format_address(address), 'exists': exists,
                'balance_atomic': account['balance_atomic'] if exists else None,
                'balance': format_atomic(_number(account['balance_atomic'], zero=True), 6) if exists else None,
                'nonce': account['nonce'] if exists else None,
                'verification': 'SDK_VERIFIED_ACCOUNT'}
        return row, proof

    def producer(self, key):
        from backend.gg_financial_protocol import _check_registry_result

        self.check()
        selector = {'namespace': 'producers', 'key': key}
        _, verified = self.node.selected_verification('registry', selector, packet=self.core)
        self.check()
        _check_registry_result(verified, selector)
        exists = verified.get('financial_registry_exists')
        if type(exists) is not bool or str(verified.get('certificate_height')) != str(self.height):
            raise ValueError('GG_SCAN_PRODUCER_INVALID')
        record = (unpack(base64.b64decode(verified['financial_registry_value'], validate=True))
                  if exists else None)
        return {'producer_key': key, 'exists': exists,
                'certified_sequence': record['sequence'] if exists else None,
                'certified_head': record['head'] if exists else None,
                'verification': 'SDK_VERIFIED_PRODUCER_REGISTRY'}

    def block(self, identifier, position=None):
        self.check()
        _, verified = self.node.selected_verification('block', identifier, packet=self.core)
        proof = verified['financial_block']
        number = _number(proof['context']['order_index'])
        if verified.get('financial_block_verified') is not True or position is not None and number != position:
            raise ValueError('GG_SCAN_BLOCK_INVALID')
        summary = proof['summary']
        return {'block_number': str(number), 'block_hash': identifier, 'transactions': summary['transactions'],
            'applied': summary['applied'], 'rejected': summary['rejected'], 'producer': proof['creator']['key'],
            'certificate_height': self.height}

    def payments(self, block):
        self.check()
        raw = self.node.original_core(block['block_hash'], check=self.check)
        body = unpack(raw)['body']
        if len(body['payments']) != block['transactions']:
            raise ValueError('GG_SCAN_PAYMENT_COUNT')
        self.check()
        return body['payments']

    def row(self, block, index, payment, transaction=None):
        transaction = transaction or wire.intent_id(pack(payment))
        body = payment['body']
        all_applied = block['rejected'] == 0 and block['applied'] == block['transactions']
        return {'transaction_id': transaction, 'sender': format_address(body['sender']),
            'recipient': format_address(body['recipient']), 'amount': format_atomic(_number(body['amount_atomic']), 6),
            'amount_atomic': body['amount_atomic'], 'symbol': 'GG-TEST', 'fee_atomic': None,
            'status': 'APPLIED' if all_applied else 'INCLUDED', 'verification': 'SDK_CERTIFIED_BLOCK',
            'block_hash': block['block_hash'], 'block_number': block['block_number'],
            'certificate_height': self.height, 'index': index, 'time': None}

    def receipt(self, identifier, index, transaction, address=None):
        row, _ = self.receipt_with_proof(identifier, index, transaction, address)
        return row

    def locate_live_receipt(self, transaction, top):
        self.check()
        page = self.node._query('/gg/financial-dag/find-receipt', self.state['height'],
            pack({'start': str(top), 'transaction_id': transaction}))
        self.check()
        if (type(page) is not dict or set(page) != {'schema', 'height', 'state_root', 'match', 'next_start'}
                or page['schema'] != 'gg.financial.history-find.v1'
                or type(page['height']) is not int or page['height'] != self.state['height']
                or page['state_root'] != self.state['state_root']):
            raise ValueError('GG_SCAN_RECEIPT_SEARCH_INVALID')
        match, next_start = page['match'], page['next_start']
        if match is not None:
            if (next_start is not None or type(match) is not dict or set(match) != {'block', 'index'}
                    or type(match['index']) is not int or not 0 <= match['index'] < wire.MAX_PAYMENTS):
                raise ValueError('GG_SCAN_RECEIPT_SEARCH_INVALID')
            return self.receipt(_hash(match['block']), match['index'], transaction), None
        if next_start is not None and (type(next_start) is not str or _number(next_start) >= top):
            raise ValueError('GG_SCAN_RECEIPT_SEARCH_INVALID')
        return None, next_start

    def receipt_with_proof(self, identifier, index, transaction, address=None):
        self.check()
        if not 0 <= index < wire.MAX_PAYMENTS:
            raise ValueError('GG_SCAN_PAYMENT_INDEX')
        packet, verified = self.node.selected_verification('receipt',
            {'block': identifier, 'index': index, 'transaction_id': transaction}, packet=self.core)
        self.check_selected_checkpoint(packet)
        proof = packet['financial_receipt']
        payment = proof['payment']
        context = proof['context']
        if (verified.get('financial_receipt_verified') is not True or context['block_hash'] != identifier
                or wire.intent_id(pack(payment)) != transaction
                or address is not None and address not in (payment['body']['sender'], payment['body']['recipient'])):
            raise ValueError('GG_SCAN_RECEIPT_INVALID')
        block = {**proof['summary'], 'block_hash': identifier, 'block_number': str(_number(context['order_index']))}
        leaf = verified['financial_receipt']
        row = {**self.row(block, index, payment, transaction), 'status': leaf['outcome'],
            'fee_atomic': leaf['fee_atomic'], 'verification': 'SDK_VERIFIED_RECEIPT'}
        return row, packet

    def overview(self, cursor):
        top, index = _position(cursor, self.blocks)
        if index is not None:
            raise ValueError('GG_SCAN_CURSOR')
        start = max(1, top - BLOCK_PAGE + 1)
        discovered = self.discover(start, top - start + 1) if top else []
        return {'kind': 'overview', 'blocks': [self.block(h, n) for n, h in reversed(discovered)],
            'next_cursor': str(start - 1) if start > 1 else None}

    def scan(self, cursor, *, address=None, transaction=None, block=None):
        top, start_index = _position(cursor, self.blocks)
        if block is not None:
            number = int(block['block_number'])
            if cursor is not None and top != number:
                raise ValueError('GG_SCAN_CURSOR')
            top = number
        first = max(1, top - BLOCKS_PER_SCAN + 1)
        if not top:
            return [], None
        discovered = [(top, block['block_hash'])] if block else self.discover(first, top - first + 1)
        rows = []
        for number, identifier in reversed(discovered):
            if number != top and time.monotonic() >= self.deadline - 6:
                return rows, str(number)
            current = block or self.block(identifier, number)
            payments = self.payments(current)
            highest = start_index if number == top and start_index is not None else len(payments) - 1
            if highest >= len(payments):
                raise ValueError('GG_SCAN_CURSOR')
            for index in range(highest, -1, -1):
                if index % 256 == 0:
                    self.check()
                payment = payments[index]
                if address is not None and address not in (payment['body']['sender'], payment['body']['recipient']):
                    continue
                digest = wire.intent_id(pack(payment))
                if transaction is not None:
                    if digest == transaction:
                        return [self.receipt(identifier, index, digest)], None
                    continue
                rows.append(self.row(current, index, payment, digest))
                if len(rows) == PAYMENT_PAGE:
                    if index:
                        return rows, f'{number}:{index - 1}'
                    return rows, str(number - 1) if number > 1 and block is None else None
        return rows, str(first - 1) if first > 1 and block is None else None

    def native_hash_lookup(self, transaction, cursor):
        """Use owned consensus inputs for discovery, then check the exact SDK receipt."""
        from backend.gg_protocol_producer import core_id
        top = self.state['height'] if cursor is None else _number(cursor.removeprefix('h:'))
        if top > self.state['height']:
            raise ValueError('GG_SCAN_CURSOR')
        bottom = max(1, top - 31)
        for height in range(top, bottom - 1, -1):
            self.check()
            remaining = self.deadline - time.monotonic()
            if height != top and remaining <= 4:
                return None, f'h:{height}'
            result = self.node._rpc('block', {'height': str(height)}, timeout=min(3, remaining),
                block_response_limit=24 * 1024 * 1024)
            consensus = result['block']
            header = consensus['header']
            if header['chain_id'] != self.node.anchor['genesis']['chain_id'] or int(header['height']) != height:
                raise ValueError('GG_SCAN_DISCOVERY_INVALID')
            for candidate in consensus['data'].get('txs') or ():
                package = json.loads(base64.b64decode(candidate, validate=True))
                if not isinstance(package, dict) or package.get('schema') != 'gg.financial-dag.batch.v2':
                    continue
                for encoded in package['blocks']:
                    core = json.loads(base64.b64decode(encoded, validate=True))
                    for index, payment in enumerate(core['body']['payments']):
                        if index % 256 == 0:
                            self.check()
                        if wire.intent_id(pack(payment)) == transaction:
                            identifier = core_id({'body': core['body'], 'signature': core['signature']})
                            return self.receipt(identifier, index, transaction), None
        return None, f'h:{bottom - 1}' if bottom > 1 else None


def query(runtime, action, args):
    """The selected certificate pins each reply, including older wallet receipts."""
    if action == 'account':
        args = {**args, 'address': parse_address(args.get('address'))}
    source = runtime.node
    generation = getattr(runtime, '_connection_generation', 0)
    scope = {} if action == 'account' else {key: args[key] for key in ('chain_id', 'asset_id', 'address') if key in args}
    testnet_root = args.get('testnet_root')
    if 'testnet_root' in args and type(testnet_root) is not str:
        raise ValueError('GG_LOCAL_TESTNET_ROOT')
    ready = testnet_root is None and source is not None and source.process_ready()
    inclusion = action == 'inclusion'
    chain = scope.get('chain_id', '').removeprefix('dagoblin-testnet:')
    if not chain and source is not None and testnet_root is None:
        chain = source.anchor['genesis_hash']
    checkpoint = None
    if inclusion and 'page_path' in args and 'certificate_path' not in args:
        raise ValueError('GG_SCAN_INCLUSION_CERTIFICATE')
    if 'certificate_path' in args:
        from backend import gg_financial_protocol as protocol
        from backend.gg_dagoblin_history import MAX_PROOF
        from backend.gg_protocol_setup import read_public

        invalid = 'GG_SCAN_INCLUSION_CERTIFICATE' if inclusion else 'GG_SCAN_CHECKPOINT'
        packet = read_public(args['certificate_path'], MAX_PROOF)
        if not isinstance(packet, dict) or not protocol.BASE <= packet.keys():
            raise ValueError(invalid)
        checkpoint = {key: value for key, value in packet.items()
                      if key in protocol.BASE or key == 'committee_transitions'}
        checkpoint_chain = _hash(checkpoint['genesis_hash'])
        if chain and chain != checkpoint_chain:
            raise ValueError(invalid)
        chain = checkpoint_chain
    live_deadline = None
    if ready and (inclusion or checkpoint is not None):
        from backend.gg_consensus_process import (
            NativeLiveHistoryUnavailable, NativeProofHeightUnavailable, NativeQueryPathUnsupported,
        )
        from backend.gg_protocol_node import OwnedProtocolNode

        if not inclusion:
            height, _ = certificate_tip(checkpoint, source.anchor)
            # ABCI interprets application height zero as the latest height.
            live_exact = height > 1
        else:
            live_exact = type(source) is OwnedProtocolNode
        if live_exact:
            live_deadline = time.monotonic() + READ_SECONDS
            try:
                return _query_node(runtime, source, source, action, args, scope, live_deadline, generation,
                                   checkpoint=checkpoint)
            except (NativeQueryPathUnsupported, NativeLiveHistoryUnavailable, NativeProofHeightUnavailable):
                pass
    if not inclusion and checkpoint is None and ready and source.snapshot().get('connection_state') != 'UNOBSERVED':
        return _query_node(runtime, source, source, action, args, scope, time.monotonic() + READ_SECONDS, generation)
    from backend.gg_dagoblin_history import open_history, serialized_history_read

    wait = READ_SECONDS if live_deadline is None else live_deadline - time.monotonic()
    if wait <= 0:
        raise TimeoutError('GG_SCAN_READ_TIMEOUT')
    with serialized_history_read(wait):
        _check_source(runtime, source, generation)
        deadline = time.monotonic() + READ_SECONDS if live_deadline is None else live_deadline
        history_scope = {'testnet_root': testnet_root} if testnet_root is not None else {}
        if checkpoint is not None:
            node = open_history(chain, deadline, checkpoint=checkpoint, **history_scope)
        else:
            node = open_history(chain or None, deadline, **history_scope)
        _check_source(runtime, source, generation)
        if node is not None:
            if checkpoint is not None and not inclusion:
                saved = node.certified_state()
                if any(saved.get(key) != checkpoint[key] for key in protocol.BASE):
                    raise ValueError('GG_SCAN_CHECKPOINT_MISMATCH')
            return _query_node(runtime, node, source, action, args, scope, deadline, generation)
    # A ready node without contact can still hold historical proofs locally.
    # Give the verified saved journal priority in that case.
    if ready and not inclusion and checkpoint is None:
        return _query_node(runtime, source, source, action, args, scope, deadline, generation)
    return {'state': 'UNAVAILABLE', 'message': 'Ingen sparad verifierad DAGoblin-historik för nätverket.', **scope}


def _query_node(runtime, node, source, action, args, scope, deadline, generation, *, checkpoint=None):
    _check_source(runtime, source, generation)
    if node.anchor['genesis'].get('protocol', {}).get('environment') != 'TESTNET':
        raise ValueError('GG_SCAN_TESTNET_ONLY')
    contract = node.anchor['genesis_hash']
    address = None
    if 'chain_id' in args:
        chain = 'dagoblin-testnet:' + contract
        if args['chain_id'] != chain or args.get('asset_id') != chain + '/native:GG-TEST':
            raise ValueError('GG_SCAN_WRONG_WALLET_ASSET')
        address = parse_address(args['address'])
    verification = getattr(node, 'verification', None)
    # Light's hard verifier deadline requires a restart if breached. The scan
    # has its own shorter deadline so routine pagination retires the verifier.
    with verification(deadline=deadline + PROOF_CLEANUP_SECONDS) if verification is not None else nullcontext():
        exact_checkpoint = action in ('account', 'receipt') and 'certificate_path' in args
        read = _Read(runtime, node, source, deadline, generation, checkpoint, exact_checkpoint=exact_checkpoint)
        cursor = args.get('cursor')
        export_proof = action in ('account', 'receipt') and 'proof_path' in args
        if action == 'receipt':
            row, proof = read.receipt_with_proof(_hash(args['block_hash']), _number(args['index'], zero=True),
                _hash(args['transaction_id']), address)
            result = {'kind': 'transaction', 'transaction': row}
        elif action == 'account':
            row, proof = read.account_with_proof(args['address'])
            result = {'kind': 'account', 'genesis_hash': contract, 'account': row}
        elif action == 'producer':
            result = {'kind': 'producer', 'genesis_hash': contract,
                      'producer': read.producer(_hash(args['producer_key']))}
        elif action == 'list' and address is not None:
            rows, next_cursor = read.scan(cursor, address=address)
            result = {'kind': 'address', 'rows': rows, 'next_cursor': next_cursor}
        elif action == 'overview':
            result = read.overview(cursor)
        elif action == 'inclusion':
            start = _number(args['start'])
            limit = args.get('limit', BLOCK_PAGE)
            include_sdk_window = args.get('include_sdk_window', False)
            if type(limit) is not int or not 1 <= limit <= 16 or start > read.blocks or type(include_sdk_window) is not bool:
                raise ValueError('GG_SCAN_INCLUSION_RANGE')
            route_options = {}
            if 'route_wallets' in args:
                wallets = args['route_wallets']
                if type(wallets) is not list or not 2 <= len(wallets) <= 5:
                    raise ValueError('GG_SCAN_INCLUSION_WALLETS')
                wallets = [parse_address(wallet) for wallet in wallets]
                if len(set(wallets)) != len(wallets):
                    raise ValueError('GG_SCAN_INCLUSION_WALLETS')
                route_options['route_wallets'] = wallets
            if not getattr(node, 'retained', False):
                route_options['packet'] = read.core
            _, certificate_hash = certificate_tip(read.core, node.anchor)
            try:
                page = node.inclusion_page(start, limit, include_sdk_window=include_sdk_window, **route_options)
            finally:
                read.check()
            result = {'kind': 'inclusion', 'genesis_hash': contract, 'certificate_hash': certificate_hash, **page}
        elif action == 'search':
            result = _search(read, args['query'], cursor)
        elif action == 'transaction':
            # Wallet history starts with certified DAG positions so long runs
            # of empty SDK heights do not hide the newest actual payments.
            result = _transaction(read, _hash(args['transaction_id']), cursor, prefer_native=False)
        else:
            raise ValueError('GG_SCAN_ACTION')
        if exact_checkpoint:
            _, certificate_hash = certificate_tip(read.core, node.anchor)
            result.update(genesis_hash=contract, certificate_hash=certificate_hash, state_root=read.state['state_root'])
        read.check()
        if export_proof:
            from backend.gg_protocol_setup import write_public

            if not getattr(node, 'retained', False):
                from backend.gg_committee_history import with_detached_transitions

                proof = with_detached_transitions(proof, check=read.check)
                if action == 'account':
                    from backend.gg_financial_dag import verify_account

                    verify_account(proof, node.anchor, args['address'], detached=True)
                else:
                    from backend.gg_protocol_setup import verify_detached_receipt

                    verify_detached_receipt(proof, node.anchor, row['transaction_id'])
                read.check()
            result['proof_export'] = write_public(args['proof_path'], proof)
        provenance = 'RETAINED' if node is not source else 'LIVE' if checkpoint is not None else 'NODE'
        response = {'state': 'READY', 'certificate_height': read.height, 'source': provenance, **scope, **result}
        if action == 'inclusion' and 'page_path' in args:
            from backend.gg_protocol_setup import write_public
            response['page_export'] = write_public(args['page_path'], response)
        return response


def _search(read, query, cursor):
    if type(query) is not str:
        raise ValueError('GG_SCAN_QUERY')
    if cursor is not None and (type(cursor) is not str or len(cursor) > 28):
        raise ValueError('GG_SCAN_CURSOR')
    query = query.strip().lower()
    if query.startswith('0x'):
        address = parse_address(query)
        rows, next_cursor = read.scan(cursor, address=address)
        return {'kind': 'address', 'address': format_address(address), 'rows': rows, 'next_cursor': next_cursor}
    block = None
    if re.fullmatch(r'[1-9][0-9]{0,19}', query):
        number = _number(query)
        if number > read.blocks:
            return {'kind': 'block', 'state': 'NOT_FOUND'}
        _, identifier = read.discover(number, 1)[0]
        block = read.block(identifier, number)
    elif cursor is None:
        try:
            block = read.block(_hash(query))
        except ValueError as error:
            from backend.gg_consensus_process import OwnedCertificateReadDeferred

            if isinstance(error, OwnedCertificateReadDeferred) or str(error) not in (
                    'GG_VALIDATOR_QUERY_REJECTED', 'GG_PROTOCOL_RELAY_QUERY'):
                raise
    elif ':' in cursor and not cursor.startswith(('h:', 'r:')):
        # A block-detail cursor may also be passed with a hash lookup.
        wanted, _ = _position(cursor, read.blocks)
        _, at_position = read.discover(wanted, 1)[0]
        if at_position == query:
            block = read.block(query, wanted)
    if block is not None:
        rows, next_cursor = read.scan(cursor, block=block)
        return {'kind': 'block', 'blocks': [block], 'rows': rows, 'next_cursor': next_cursor}
    return _transaction(read, _hash(query), cursor)


def _transaction(read, identifier, cursor, *, prefer_native=True):
    if getattr(read.node, 'retained', False) and (cursor is None or cursor.startswith('r:')):
        top = read.blocks if cursor is None else _number(cursor.removeprefix('r:'))
        if top > read.blocks:
            raise ValueError('GG_SCAN_CURSOR')
        match, more = read.node.transaction_locator(identifier, top) if top else (None, None)
        if match:
            return {'kind': 'transaction', 'transaction': read.receipt(match['block'], match['index'], identifier)}
        return {'kind': 'transaction', 'state': 'PARTIAL' if more else 'NOT_FOUND',
            'next_cursor': 'r:' + more if more else None}
    role = getattr(read.node, 'role', None)
    if role in ('VALIDATOR', 'REPLICA', 'LIGHT') and (cursor is None or cursor.startswith('r:')):
        from backend.gg_consensus_process import NativeQueryPathUnsupported

        top = read.blocks if cursor is None else _number(cursor.removeprefix('r:'))
        if top > read.blocks:
            raise ValueError('GG_SCAN_CURSOR')
        try:
            row, more = read.locate_live_receipt(identifier, top) if top else (None, None)
        except ValueError as error:
            if not isinstance(error, NativeQueryPathUnsupported) and (
                    role != 'LIGHT' or str(error) not in ('GG_PROTOCOL_RELAY_QUERY', 'GG_VALIDATOR_QUERY_PATH_UNSUPPORTED')):
                raise
            if role == 'LIGHT':
                cursor = None
            elif cursor is not None:
                cursor = str(top)
        else:
            if row is not None:
                return {'kind': 'transaction', 'transaction': row}
            if more is not None or role != 'LIGHT':
                return {'kind': 'transaction', 'state': 'PARTIAL' if more else 'NOT_FOUND',
                    'next_cursor': 'r:' + more if more else None}
            # A relay's locator can lead to a verified receipt. An empty
            # answer carries no proof of absence. Fall back to signed cores.
            cursor = None
    # LIGHT can scan from authenticated canonical positions. A full replica
    # can also discover a transaction from its own native block store.
    if (prefer_native and role in ('VALIDATOR', 'REPLICA')
            and (cursor is None or cursor.startswith('h:'))):
        try:
            row, next_cursor = read.native_hash_lookup(identifier, cursor)
        except ValueError as error:
            if str(error) not in ('GG_VALIDATOR_RPC_RESPONSE', 'GG_VALIDATOR_RPC_UNAVAILABLE'):
                raise
            # An archived/oversized consensus payload is not evidence of
            # absence. Fall back to canonical DAG paging from its newest end.
            cursor = None
        else:
            if row is not None:
                return {'kind': 'transaction', 'transaction': row}
            return {'kind': 'transaction', 'state': 'PARTIAL' if next_cursor else 'NOT_FOUND', 'next_cursor': next_cursor}
    rows, next_cursor = read.scan(cursor, transaction=identifier)
    if rows:
        return {'kind': 'transaction', 'transaction': rows[0]}
    return {'kind': 'transaction', 'state': 'PARTIAL' if next_cursor else 'NOT_FOUND', 'next_cursor': next_cursor}
