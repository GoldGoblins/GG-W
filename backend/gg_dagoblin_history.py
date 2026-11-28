"""Read the retained public TESTNET journal with the existing native SDK."""
import base64
from contextlib import closing, contextmanager
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import threading
import time

from backend import gg_consensus as native
from backend import gg_financial_protocol as protocol
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_financial_dag import verify_receipt
from backend.gg_financial_wire import MAX_PAYMENTS
from backend.gg_node_store import pack, unpack
from backend.gg_protocol_producer import core_id, decode_core
from backend.platform_files import is_link


REQUEST = 'gg.financial.history-query.v1'
RESPONSE = 'gg.financial.history-query.result.v1'
MAX_ORIGINAL = 32 * 1024 * 1024
MAX_PROOF = 256 * 1024
MAX_DETAILED_INCLUSION_HEADERS = 128
MAX_COMMITTEE_TRANSITIONS = 128
EMPTY_VOLUME = (0, '', 0, 0)
_read_lane = threading.Lock()


def _inclusion_time(value, error):
    if type(value) is not str or re.fullmatch(r'[1-9][0-9]{0,18}', value) is None:
        raise ValueError(error)
    return int(value)


def _inclusion_heights(rows, start, count, current_height, error):
    if type(rows) is not list or not count > 0 or len(rows) != count:
        raise ValueError(error)
    hashes = set()
    included = {}
    previous_height = previous_time = 0
    for position, row in enumerate(rows, start):
        if type(row) is not dict or row.get('index') != str(position):
            raise ValueError(error)
        block, height = row.get('block'), row.get('height')
        stamp = _inclusion_time(row.get('time_ns'), error)
        producer = row.get('producer_key')
        if (type(block) is not str or re.fullmatch('[0-9a-f]{64}', block) is None or block in hashes
                or ('producer_key' in row and (type(producer) is not str or re.fullmatch('[0-9a-f]{64}', producer) is None))
                or type(height) is not int or not 1 <= height <= current_height
                or any(type(row.get(key)) is not int or row[key] < 0 for key in ('applied', 'rejected'))
                or height < previous_height
                or (stamp != previous_time if height == previous_height else stamp <= previous_time)):
            raise ValueError(error)
        hashes.add(block)
        included[height] = (stamp, included.get(height, (stamp, 0))[1] + 1)
        previous_height, previous_time = height, stamp
    return included


def _check_inclusion_sdk_window(window, included, error):
    first, last = min(included), max(included)
    if type(window) is not list or len(window) != last - first + 1 or len(window) > MAX_DETAILED_INCLUSION_HEADERS:
        raise ValueError(error)
    previous_time = 0
    for height, row in enumerate(window, first):
        if type(row) is not dict or type(row.get('height')) is not int or row['height'] != height:
            raise ValueError(error)
        stamp = _inclusion_time(row.get('time_ns'), error)
        if (stamp <= previous_time
                or any(type(row.get(key)) is not int or row[key] < 0 for key in ('dag_blocks', 'operations'))):
            raise ValueError(error)
        if height in included:
            expected_time, positions = included[height]
            if row.get('kind') != 'FINANCIAL_DAG' or stamp != expected_time or row['dag_blocks'] < positions:
                raise ValueError(error)
        elif row.get('kind') not in ('EMPTY', 'OPERATIONS_ONLY', 'CUT') or row['dag_blocks'] != 0:
            raise ValueError(error)
        previous_time = stamp


def _check_inclusion_routes(reply, route_wallets, error):
    size = len(route_wallets)
    if reply.get('route_wallets') != route_wallets:
        raise ValueError(error)
    for row in reply['blocks']:
        routes = row.get('applied_routes')
        if (type(routes) is not list or len(routes) != size
                or any(type(counts) is not list or len(counts) != size
                       or any(type(count) is not int or count < 0 for count in counts) or counts[index] != 0
                       for index, counts in enumerate(routes))
                or sum(map(sum, routes)) > row['applied']):
            raise ValueError(error)


def inclusion_selector(start, limit, *, include_sdk_window=False, route_wallets=None):
    selector = {'start': str(start), 'limit': limit}
    if include_sdk_window:
        selector['include_sdk_window'] = True
    if route_wallets is not None:
        selector['route_wallets'] = route_wallets
    return selector


def check_inclusion_page(reply, state, selector, *, error='GG_SCAN_RETAINED_RESULT'):
    """Bind the native result to the exact certified state and requested rows."""
    if (type(reply) is not dict or reply.get('schema') != 'gg.financial.history-inclusion.v1'
            or type(reply.get('height')) is not int or reply['height'] != state['height']
            or reply.get('state_root') != state['state_root']):
        raise ValueError(error)
    start = int(selector['start'])
    count = min(selector['limit'], int(state['financial_dag']['blocks']) - start + 1)
    included = _inclusion_heights(reply.get('blocks'), start, count, state['height'], error)
    page = {'blocks': reply['blocks']}
    if 'route_wallets' in selector:
        _check_inclusion_routes(reply, selector['route_wallets'], error)
        page['route_wallets'] = selector['route_wallets']
    if selector.get('include_sdk_window'):
        window = reply.get('sdk_window')
        _check_inclusion_sdk_window(window, included, error)
        page['sdk_window'] = window
    return page


def _volume_cache_path():
    from backend.application_paths import STATE_ROOT
    return STATE_ROOT / 'dagoblin-payment-volume.json'


def read_payment_volume(genesis, *, path=None):
    """Return a previously SDK-verified prefix from this desktop profile."""
    from backend.gg_local_testnet import read_json
    from backend.gg_node_vault import crypt

    if os.name != 'nt':
        return EMPTY_VOLUME
    path = _volume_cache_path() if path is None else path
    try:
        if any(is_link(parent) for parent in path.parents):
            return EMPTY_VOLUME
        sealed = base64.b64decode(read_json(path, 8192)['verified_volume'], validate=True)
        record = json.loads(crypt(sealed, genesis, 'payment_volume', path.parent, decrypt=True))
        if type(record) is not list or len(record) != 4:
            return EMPTY_VOLUME
        blocks, last, amount, applied = record
        if (type(blocks) is int and 0 < blocks <= 2**63-1
                and type(last) is str and re.fullmatch(r'[0-9a-f]{64}', last)
                and type(applied) is int and 0 <= applied <= min(2**63-1, blocks * MAX_PAYMENTS)
                and type(amount) is int and applied <= amount <= applied * (2**64-1)):
            return blocks, last, amount, applied
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    return EMPTY_VOLUME


def save_payment_volume(genesis, prefix, *, path=None):
    from backend.gg_local_testnet import atomic_json
    from backend.gg_node_vault import crypt

    if os.name != 'nt' or not prefix[0]:
        return
    path = _volume_cache_path() if path is None else path
    if any(is_link(parent) for parent in path.parents) or read_payment_volume(genesis, path=path)[0] >= prefix[0]:
        return
    sealed = crypt(pack(prefix), genesis, 'payment_volume', path.parent)
    atomic_json(path, {'verified_volume': base64.b64encode(sealed).decode('ascii')})


def advance_payment_volume(runtime, genesis, target, prefix, *, retained_cache=None):
    """Extend an exact verified prefix without turning an incomplete sum into a total."""
    from backend.gg_protocol_node import OwnedProtocolNode
    from backend.gg_dagoblin_explorer import _check_source

    source = runtime.node
    generation = getattr(runtime, '_connection_generation', 0)
    deadline = time.monotonic() + 16

    def advance(node, packet):
        height, previous, amount, count = prefix
        if packet['genesis_hash'] != genesis:
            raise ValueError('GG_SCAN_VOLUME_SOURCE')
        state = packet['state']
        commitment = state['financial_dag']
        certified = int(commitment['blocks'])
        if certified < target:
            raise ValueError('GG_SCAN_VOLUME_SOURCE')
        epoch = node._node
        retained = getattr(node, 'retained', False)

        def query(selector):
            reply = (node._call('volume', selector) if retained else
                     node._query('/gg/financial-dag/payment-volume', state['height'], pack(selector)))
            _check_source(runtime, source, generation)
            if node._node is not epoch:
                raise ValueError('GG_SCAN_SOURCE_CHANGED')
            if (type(reply) is not dict or reply.get('height') != state['height']
                    or reply.get('state_root') != state['state_root']):
                raise ValueError('GG_SCAN_VOLUME_PROOF')
            return reply

        end_limit = target
        if not retained and retained_cache is not None:
            selector = {'start': str(height + 1), 'limit': 0, 'live': True}
            if previous:
                selector['previous'] = previous
            try:
                live = query(selector)
            except ValueError as exc:
                if str(exc) != 'GG_VALIDATOR_QUERY_REJECTED':
                    raise
            else:
                base, base_applied, base_last, delta, last = _live_payment_volume(live, commitment)
                seed = retained_cache.get('volume_base')
                if base == 0:
                    seed = (epoch, EMPTY_VOLUME)
                elif base == height:
                    seed = (epoch, prefix)
                if base == 0 or base == height:
                    if live.get('origin') is True:
                        retained_cache['volume_base'] = seed
                if seed is not None and seed[0] is epoch and seed[1][0] == base:
                    _, previous_base, base_total, base_count = seed[1]
                    if base_count != base_applied or previous_base != base_last:
                        raise ValueError('GG_SCAN_VOLUME_PROOF')
                    if certified == base:
                        return seed[1]
                    return certified, last, base_total + delta, int(commitment['applied'])
                # Freeze the scan target while the network keeps appending.
                # A disconnected view can hold a newer display value while
                # reconstructing the anchor used by this native process.
                if base < height:
                    partial = retained_cache.get('volume_backfill')
                    height, previous, amount, count = (partial[2] if partial is not None
                        and partial[0] is epoch and partial[1] == base else EMPTY_VOLUME)
                end_limit = base
        if height >= end_limit:
            return prefix
        start = height + 1
        selector = {'start': str(start), 'limit': min(64, end_limit - height)}
        if previous:
            selector['previous'] = previous
        reply = query(selector)
        if (reply.get('schema') != 'gg.financial.payment-volume.v1' or reply.get('start') != str(start)
                or any(type(reply.get(k)) is not str for k in ('end','last_block','amount_atomic'))
                or not re.fullmatch(r'[1-9][0-9]{0,18}', reply['end'])
                or not re.fullmatch(r'[0-9a-f]{64}', reply['last_block'])
                or not re.fullmatch(r'0|[1-9][0-9]{0,38}', reply['amount_atomic'])):
            raise ValueError('GG_SCAN_VOLUME_PROOF')
        end, applied = int(reply['end']), reply.get('applied')
        total = int(reply['amount_atomic'])
        if (not start <= end < start + selector['limit'] or type(applied) is not int
                or not 0 <= applied <= (end-start+1)*MAX_PAYMENTS or not applied <= total <= applied*(2**64-1)
                or count+applied > int(commitment['applied'])
                or end == certified and count+applied != int(commitment['applied'])):
            raise ValueError('GG_SCAN_VOLUME_PROOF')
        result = end, reply['last_block'], amount + total, count + applied
        if end_limit != target or height < prefix[0]:
            if end == end_limit:
                retained_cache['volume_base'] = epoch, result
                retained_cache.pop('volume_backfill', None)
            elif height < prefix[0]:
                retained_cache['volume_backfill'] = epoch, end_limit, result
        return result if end > prefix[0] else prefix

    if type(source) is OwnedProtocolNode and source.process_ready() and source.anchor['genesis_hash'] == genesis:
        return advance(source, source.certified_state())
    with serialized_history_read(2):
        _check_source(runtime, source, generation)
        key = (runtime, source, generation, genesis)
        cached_key, node = retained_cache.get('retained', (None, None)) if retained_cache is not None else (None, None)
        if cached_key != key or int(node.certified_state()['state']['financial_dag']['blocks']) < target:
            node = open_history(genesis, deadline)
        if node is None:
            raise ValueError('GG_SCAN_VOLUME_SOURCE')
        node.deadline = deadline
        try:
            result = advance(node, node.certified_state())
        except (OSError, ValueError):
            if retained_cache is not None:
                retained_cache.pop('retained', None)
            raise
        if retained_cache is not None:
            retained_cache['retained'] = key, node
        return result


def _live_payment_volume(reply, commitment):
    if (reply.get('schema') != 'gg.financial.payment-volume.live.v1'
            or any(type(reply.get(key)) is not str for key in ('start', 'end', 'base_applied', 'amount_atomic', 'last_block'))
            or any(not re.fullmatch(r'0|[1-9][0-9]{0,18}', reply[key]) for key in ('start', 'end', 'base_applied'))
            or not re.fullmatch(r'0|[1-9][0-9]{0,38}', reply['amount_atomic'])):
        raise ValueError('GG_SCAN_VOLUME_PROOF')
    base, end, base_applied, atomic = (int(reply[key]) for key in ('start', 'end', 'base_applied', 'amount_atomic'))
    base -= 1
    applied, last, base_last = reply.get('applied'), reply['last_block'], reply.get('base_block', '')
    if (not 0 <= base <= end or end != int(commitment['blocks']) or type(applied) is not int
            or not 0 <= applied <= (end - base) * MAX_PAYMENTS or not applied <= atomic <= applied * (2**64 - 1)
            or base_applied + applied != int(commitment['applied'])
            or type(base_last) is not str or (not re.fullmatch(r'[0-9a-f]{64}', base_last) if base else base_last != '')
            or (end > base or last) and not re.fullmatch(r'[0-9a-f]{64}', last)):
        raise ValueError('GG_SCAN_VOLUME_PROOF')
    return base, base_applied, base_last, atomic, last


def _needs_committee_witnesses(certificate):
    if 'committee_transitions' in certificate:
        return False
    try:
        state = certificate['state']['protocol']
        pending = state.get('pending_committee')
        committee = pending['next'] if pending is not None else state['committee']
        return 0 < int(committee['epoch']) <= MAX_COMMITTEE_TRANSITIONS
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return False


@contextmanager
def serialized_history_read(timeout):
    # Wallet and GGScan share the native verifier's finite subprocess slots.
    if not _read_lane.acquire(timeout=timeout):
        raise TimeoutError('GG_SCAN_RETAINED_READ_BUSY')
    try:
        yield
    finally:
        _read_lane.release()


def _stored_certificate(path, anchor):
    """Project public fields only. The profile database is a locator, not trust."""
    if (not path.is_file() or path.stat().st_nlink != 1
            or any(is_link(item) for item in (path, *path.parents))):
        return None
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=.25)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        row = db.execute("""SELECT json_extract(CAST(record AS TEXT), '$.body.certificate'),
            json_extract(CAST(record AS TEXT), '$.body.fault') FROM state
            WHERE id=1 AND length(record)<=1048576""").fetchone()
    if row is None or row[0] is None:
        return None
    if row[1] != '' or type(row[0]) is not str or len(row[0].encode('utf-8')) > MAX_PROOF:
        raise ValueError('GG_SCAN_RETAINED_CERTIFICATE')
    try:
        packet = json.loads(row[0])
        height, _ = certificate_tip(packet, anchor)
    except (ValueError, RecursionError):
        raise ValueError('GG_SCAN_RETAINED_CERTIFICATE') from None
    return height, packet


def open_history(genesis, deadline, *, checkpoint=None, testnet_root=None):
    """Use the active presentation's profile and a separately remembered pin."""
    from backend import gg_consensus_profile, gg_local_testnet, gg_observer_profile
    from backend.gg_local_testnet_worker import LocalTestnetTopology
    from backend.gg_protocol_connections import read_catalog
    from backend.gg_protocol_setup import read_public
    from backend.local_node_observation import source_reader

    local_root = gg_local_testnet._root(testnet_root)
    if testnet_root is not None:
        marker = gg_local_testnet.read_json(local_root / 'workspace.json', 8192)
        if (marker.get('schema') != 'gg.local-testnet.workspace.v1'
                or marker.get('environment') != 'TESTNET' or marker.get('host') != '127.0.0.1'):
            raise ValueError('GG_SCAN_RETAINED_WORKSPACE')
        view, entries = {}, []
    else:
        view = source_reader().view().get('parallel_dag') or {}
        entries = [e for e in read_catalog()['connections']
            if e['bootstrap']['pin']['genesis'].get('protocol', {}).get('environment') == 'TESTNET']
    network = view.get('protocol_network') or {}
    observed_chain = view.get('genesis_hash') if view.get('environment') == 'TESTNET' else None
    pins = {e['bootstrap']['pin']['genesis_hash']: e['bootstrap']['pin'] for e in entries}
    local_pin = local_root / 'public' / 'pin.json'
    local_anchor = None
    if local_pin.is_file():
        local_anchor = protocol.validate_pin(read_public(str(local_pin)))
        if local_anchor['genesis'].get('protocol', {}).get('environment') == 'TESTNET':
            if testnet_root is not None and genesis is not None and genesis != local_anchor['genesis_hash']:
                raise ValueError('GG_SCAN_RETAINED_WRONG_CHAIN')
            pins.setdefault(local_anchor['genesis_hash'], local_anchor)
    chain = genesis or observed_chain or (next(iter(pins)) if len(pins) == 1 else None)
    if chain not in pins:
        return None
    anchor = pins[chain]
    minimum_height = certificate_tip(checkpoint, anchor)[0] if checkpoint is not None else 0
    local_profiles = {}
    topology = LocalTestnetTopology(local_root)
    if local_anchor == anchor and topology.manifest_path.is_file():
        manifest = topology._load()
        if manifest['genesis_hash'] == chain:
            directory = local_root / 'data' / 'goldgoblins' / 'consensus-validators'
            for index, row in enumerate(manifest['nodes']):
                name = row['validator']
                local_profiles[index, name] = (gg_consensus_profile.profile_path(name, directory=directory), 'validator.sqlite3')
    candidates = []
    if observed_chain == chain and network.get('native_profile'):
        name = network['native_profile']
        owner = gg_consensus_profile if network.get('node_role') == 'VALIDATOR' else gg_observer_profile
        if isinstance(name, str) and owner.NAME.fullmatch(name):
            database = 'validator.sqlite3' if owner is gg_consensus_profile else 'observer.sqlite3'
            index = network.get('local_testnet_validator_index')
            if owner is gg_consensus_profile and type(index) is int and 0 <= index < 4:
                if (index, name) in local_profiles:
                    candidates.append(local_profiles[index, name])
            else:
                candidates.append((owner.profile_path(name), database))
    candidates.extend(local_profiles.values())
    candidates.extend((gg_observer_profile.profile_path(e['native_profile']), 'observer.sqlite3')
        for e in entries if e['bootstrap']['pin'] == anchor)
    certificates = []
    unavailable = False
    for profile, database in dict.fromkeys(candidates):
        if time.monotonic() >= deadline:
            raise TimeoutError('GG_SCAN_READ_TIMEOUT')
        root = profile / 'native'
        store = root / 'gg-financial-dag.leveldb'
        if not store.is_dir() or any(is_link(item) for item in (store, *store.parents)):
            continue
        try:
            saved = _stored_certificate(profile / database, anchor)
            if saved is not None:
                height, certificate = saved
                if height >= minimum_height:
                    certificates.append((height, root, certificate))
        except (sqlite3.Error, ValueError):
            unavailable = True
    for _, root, certificate in sorted(certificates, key=lambda item: item[0], reverse=True):
        if time.monotonic() >= deadline:
            raise TimeoutError('GG_SCAN_READ_TIMEOUT')
        try:
            return SavedHistory(root, anchor, checkpoint if checkpoint is not None else certificate, deadline)
        except ValueError as error:
            if str(error) != 'GG_CONSENSUS_CERTIFICATE_INVALID':
                raise
            unavailable = True
    if unavailable:
        raise ValueError('GG_SCAN_RETAINED_CERTIFICATE_READ')
    return None


class SavedHistory:
    """Adapter for the same pinned explorer queries used against a live node."""
    retained = True

    def __init__(self, root, anchor, certificate, deadline):
        self.root = root
        self.anchor = anchor
        self.certificate = certificate
        self.deadline = deadline
        self._node = object()
        self._blocks = {}
        self._located_receipt = None
        self.binary = native._installed_binary(native.TOOLS)
        self.stamp = native._validate_binary_at(native.TOOLS, self.binary)
        try:
            native._verify_public(certificate, self.binary, self.stamp, detached=True)
        except ValueError as error:
            if str(error) != 'GG_CONSENSUS_CERTIFICATE_INVALID' or not _needs_committee_witnesses(certificate):
                raise
            try:
                completed = self._call('certificate', None)
            except ValueError as unavailable:
                if str(unavailable) not in ('GG_FINANCIAL_HISTORY_QUERY_CERTIFICATE', 'GG_FINANCIAL_HISTORY_QUERY_SOURCE',
                                            'GG_FINANCIAL_ARCHIVE_CERTIFICATE', 'GG_FINANCIAL_ARCHIVE_CERTIFICATE_FLOOR'):
                    raise
                raise error from None
            if (type(completed) is not dict or set(completed) != protocol.BASE | {'committee_transitions'}
                    or any(completed[key] != certificate[key] for key in protocol.BASE)):
                raise ValueError('GG_CONSENSUS_CERTIFICATE_INVALID') from None
            native._verify_public(completed, self.binary, self.stamp, detached=True)
            self.certificate = completed

    def process_ready(self):
        return True  # An independent saved certificate, with no process or socket.

    def certified_state(self):
        return self.certificate

    def _call(self, action, selector):
        from backend.gg_native_pipe_lifecycle import FINANCIAL_HISTORY

        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('GG_SCAN_READ_TIMEOUT')
        stat = self.binary.stat()
        if (stat.st_size, stat.st_mtime_ns) != self.stamp:
            raise ValueError('GG_CONSENSUS_BINARY_CHANGED')
        request = {'schema': REQUEST, 'root': str(self.root), **self.anchor,
            'certificate': self.certificate, 'action': action}
        if selector is not None:
            request['selector'] = selector
        try:
            result = FINANCIAL_HISTORY.run([str(self.binary), 'financial-history-query'], input=pack(request),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=native._environment(),
                timeout=min(remaining, 14 if action == 'volume' else 10), creationflags=native.native_pipe_creation_flags())
        except subprocess.TimeoutExpired:
            raise TimeoutError('GG_SCAN_RETAINED_READ_TIMEOUT') from None
        limit = (MAX_ORIGINAL * 4 // 3 + 4096) if action == 'original' else MAX_PROOF
        if len(result.stdout) > limit:
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        reply = json.loads(result.stdout)
        if result.returncode:
            error = reply.get('error')
            if error == 'GG_FINANCIAL_CERTIFIED_RECEIPT' and action == 'block':
                raise ValueError('GG_VALIDATOR_QUERY_REJECTED')
            raise ValueError(error if type(error) is str and error.startswith('GG_') and len(error) <= 100
                else 'GG_SCAN_RETAINED_READ_FAILED')
        if reply.get('schema') != RESPONSE or reply.get('kind') != action:
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        return reply['result']

    def _query(self, path, height, data):
        if path != '/gg/financial-dag/recent-blocks' or height != self.certificate['state']['height']:
            raise ValueError('GG_SCAN_RETAINED_QUERY')
        reply = self._call('recent', unpack(data))
        proofs = reply['proofs']
        if not isinstance(proofs, list) or len(proofs) != len(reply['blocks']):
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        self._blocks = {proof['context']['block_hash']: proof for proof in proofs}
        return reply

    def transaction_locator(self, identifier, top):
        reply = self._call('find', {'transaction_id': identifier, 'start': str(top)})
        if (type(reply) is not dict or set(reply) != {'schema', 'match', 'next_start'}
                or reply['schema'] != 'gg.financial.history-find.v1'):
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        match, next_start = reply['match'], reply['next_start']
        if next_start is not None and (type(next_start) is not str
                or re.fullmatch(r'[1-9][0-9]{0,19}', next_start) is None or int(next_start) >= top):
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        if match is not None and (next_start is not None or type(match) is not dict
                or set(match) != {'block', 'index', 'receipt'}
                or type(match['block']) is not str or re.fullmatch('[0-9a-f]{64}', match['block']) is None
                or type(match['index']) is not int or not 0 <= match['index'] < MAX_PAYMENTS
                or type(match['receipt']) is not dict):
            raise ValueError('GG_SCAN_RETAINED_RESULT')
        self._located_receipt = match
        return match, next_start

    def inclusion(self, start, limit):
        return self.inclusion_page(start, limit)['blocks']

    def inclusion_page(self, start, limit, *, include_sdk_window=False, route_wallets=None):
        selector = inclusion_selector(start, limit, include_sdk_window=include_sdk_window, route_wallets=route_wallets)
        reply = self._call('inclusion', selector)
        return check_inclusion_page(reply, self.certificate['state'], selector)

    def selected_verification(self, kind, selector, *, packet):
        if packet is not self.certificate:
            raise ValueError('GG_SCAN_RETAINED_CERTIFICATE')
        if kind == 'account':
            from backend.gg_financial_dag import account_address, verify_account

            address = account_address(selector)
            witness = self._call('account', {'address': address})
            proof = {**packet, 'financial_account': witness, 'expected_financial_account': address}
            return proof, verify_account(proof, self.anchor, address, binary=self.binary,
                                         stamp=self.stamp, detached=True)
        if kind == 'registry':
            proof = {**packet, 'financial_registry': self._call('registry', selector),
                     'expected_financial_registry': selector}
            verified = native._verify_public(proof, self.binary, self.stamp, detached=True)
            protocol._check_registry_result(verified, selector)
            return proof, verified
        if kind == 'block':
            proof = self._blocks.get(selector)
            if proof is None:
                proof = self._call('block', {'block': selector})
            result = {**packet, 'financial_block': proof, 'expected_financial_block': selector}
            verified = native._verify_public(result, self.binary, self.stamp, detached=True)
            if (verified.get('financial_block_verified') is not True
                    or verified['financial_block']['context']['block_hash'] != selector):
                raise ValueError('GG_FINANCIAL_BLOCK_PROOF')
            return result, verified
        if kind != 'receipt':
            raise ValueError('GG_SCAN_RETAINED_QUERY')
        locator = {k: selector[k] for k in ('block', 'index')}
        match = self._located_receipt
        proof = match['receipt'] if match and all(match[k] == v for k, v in locator.items()) else self._call('receipt', locator)
        result = {**packet, 'financial_receipt': proof, 'expected_financial_receipt': selector}
        verified = verify_receipt(result, self.anchor, expected_transaction_id=selector['transaction_id'],
            binary=self.binary, stamp=self.stamp, detached=True)
        return result, verified

    def original_core(self, identifier, *, check):
        proof = self._call('original', {'block': identifier})
        if proof.get('schema') != 'gg.financial.original-core.v1' or proof.get('block') != identifier:
            raise ValueError('GG_SCAN_RETAINED_ORIGINAL')
        raw = base64.b64decode(proof['data'], validate=True)
        check()
        if (not 0 < len(raw) <= MAX_ORIGINAL or len(raw) != proof['total_bytes']
                or hashlib.sha256(raw).hexdigest() != proof['wire_hash']
                or core_id(decode_core(raw, self.anchor)) != identifier):
            raise ValueError('GG_SCAN_RETAINED_ORIGINAL')
        return raw
