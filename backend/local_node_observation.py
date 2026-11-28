"""Bounded per-user, read-only observations of an explicitly started CLI node.

Only the public LAN status is shared. No wallet, signer, command channel, socket
or node is created by a reader. The CLI remains the sole owner of its work.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

import psutil

from backend.application_paths import DATA_HOME
from backend.gg_native_start import parse_recovery_step_progress
from backend.platform_files import secure_open, set_private_mode, NOFOLLOW, atomic_replace, is_link
from backend.platform_support import file_locks
from backend import gg_local_history_status as local_history_status

SCHEMA = 'gg.local-node-observation.v1'
MAX_BYTES = 1024 * 1024
MAX_SOURCES = 16
MAX_SCAN_ENTRIES = 16 * MAX_SOURCES
FRESH_SECONDS = 5.0
RETAIN_SECONDS = 60.0
NAME = re.compile(r'^cli-(?P<pid>[0-9]+)-[0-9a-f]{16}\.json$')
HANDLE = re.compile(r'^observation-[0-9a-f]{32}$')
TESTNET_VISUAL_SCHEMA = 'gg.local-testnet.visual-source.v1'
TESTNET_HISTORY_SCHEMA = 'gg.local-testnet.visual-history.v1'
TESTNET_HISTORY_NAME = 'dag-visualization.json'
CAPACITY_HISTORY_SCHEMA = 'gg.local-testnet.capacity-visualization.v1'
CAPACITY_HISTORY_NAME = 'dag-capacity-visualization.json'
LATEST_HISTORY_SCHEMA = 'gg.local-node-certified-history.v1'
LATEST_HISTORY_NAME = 'dag-latest-certified.json'
CAPACITY_GRAPH_ROWS = 128
CERTIFIED_SAMPLE_TIME = 'certified_observed_monotonic_ns'
TERMINAL_SESSION_DEADLINE = 'terminal_session_deadline_monotonic_ns'
FIELDS = frozenset(('state mode chain_id producer_count worker_count producers finality '
    'canonical_finalized blocks_admitted transactions_validated certified_blocks certified_transactions local_full_history_replayed local_history frontier_size wave_count '
    'limits last_wave live measurements preview admission block_graph events lan dag_stress '
    'dag_resources dag_production dag_consensus dag_proofs native_observers certified_test_accounts test_tokens token_circle protocol_fault test_accounts '
    'financial_accounts own_financial_accounts own_holder_credits financial_account_profiles financial_account_relay rejected_transactions '
    'protocol_network environment economic_state fee_pot_atomic certificate_height certificate_received_at certificate_time_ns network_contact_at producer_rows_scope connection_state state_root role certified_time_ns last_state_advance_at node_key network_id genesis_hash node_ready consensus_signing').split())
FORBIDDEN = frozenset(('private_key secret_key seed mnemonic password secret signer account_keys').split())


def _owned_testnet(body):
    """A presentation grouping marker, never an execution or trust grant."""
    network = body.get('protocol_network') or {}
    marker = network.get('local_testnet') if isinstance(network, dict) else None
    if (type(marker) is not dict or set(marker) != {'schema','topology_hash','genesis_hash',
            'node_index','validator_count','physical_hosts'}
            or marker['schema'] != TESTNET_VISUAL_SCHEMA
            or type(marker['node_index']) is not int or not 0 <= marker['node_index'] < 4
            or type(marker['validator_count']) is not int or marker['validator_count'] != 4
            or type(marker['physical_hosts']) is not int or marker['physical_hosts'] != 1
            or any(type(marker[key]) is not str or re.fullmatch('[0-9a-f]{64}', marker[key]) is None
                for key in ('topology_hash','genesis_hash'))
            or marker['genesis_hash'] != body.get('genesis_hash')
            or body.get('environment') != 'TESTNET' or body.get('mode') != 'FINANCIAL_SDK_CERTIFIED_VIEW'
            or network.get('mode') != 'LOCAL_ACCEPTANCE'
            or (body.get('lan') or {}).get('scope') != 'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE'):
        return None
    return marker


def _testnet_identity(body):
    marker = _owned_testnet(body)
    if marker is None:
        return None
    return (marker['topology_hash'], body.get('chain_id'), body.get('network_id'), body.get('genesis_hash'))


def retain_testnet_visualization(root, body):
    """Keep one bounded public projection; it cannot revive its former owner.

    This cache is a historical presentation report. Original payment/certificate
    verification remains in the native protocol; readers never re-sign or query.
    """
    data = {key: deepcopy(body[key]) for key in FIELDS if key in body}
    data['lan_setup'] = {'active': True, 'coordinator': False, 'invites': []}
    if (_owned_testnet(data) is None or type(data.get('block_graph')) is not dict
            or type(data.get('certificate_height')) is not int or data['certificate_height'] <= 0
            or not data.get('state_root')):
        raise ValueError('GG_NODE_OBSERVATION_TESTNET_HISTORY')
    # Retain the selected summaries for the existing recent-proposals table as
    # well as the graph. Both are bounded by the native runtime's 128-row window.
    # Live command/journal data is unrelated to a historical visual report.
    network = data['protocol_network']
    for key in ('own_journals','account_drains','account_transfers','receiver_inbox','pools','pool_worker',
                'producer_progress','gpu_work','certified_mining_window','local_validator_wallet','local_validator_queue',
                TERMINAL_SESSION_DEADLINE,CERTIFIED_SAMPLE_TIME):
        network.pop(key, None)
    _no_secrets(data)
    packet = {'schema': TESTNET_HISTORY_SCHEMA, 'saved_at': time.time(), 'body': data}
    _write_visualization(Path(root) / TESTNET_HISTORY_NAME, packet)


def _write_visualization(path, packet):
    if any(is_link(part) for part in (path, *path.parents)):
        raise ValueError('GG_NODE_OBSERVATION_PATH')
    raw = (json.dumps(packet, ensure_ascii=False, allow_nan=False, separators=(',', ':'))+'\n').encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise ValueError('GG_NODE_OBSERVATION_SIZE')
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError('GG_NODE_OBSERVATION_PATH')
    temporary = path.with_name('.'+path.name+'.'+secrets.token_hex(8))
    fd = secure_open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
        atomic_replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _capacity_counter(value):
    if type(value) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}', value):
        value = int(value)
    if type(value) is not int or not 0 <= value <= 2**63-1:
        raise ValueError('GG_NODE_OBSERVATION_CAPACITY_COUNTER')
    return value


def _certified_testnet(body):
    network = body.get('protocol_network')
    graph = body.get('block_graph')
    lan = body.get('lan')
    return (body.get('environment') == 'TESTNET'
            and body.get('mode') == 'FINANCIAL_SDK_CERTIFIED_VIEW'
            and isinstance(network, dict) and network.get('mode') == 'LOCAL_ACCEPTANCE'
            and isinstance(lan, dict) and lan.get('scope') == 'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE'
            and isinstance(graph, dict) and graph.get('topology') == 'SDK_CERTIFIED_DAG_SUMMARY_WINDOW'
            and all(type(body.get(key)) is str and body[key] for key in ('chain_id','network_id'))
            and all(type(body.get(key)) is str and re.fullmatch('[0-9a-f]{64}', body[key])
                    for key in ('genesis_hash','state_root'))
            and type(body.get('certificate_height')) is int and body['certificate_height'] > 0)


def _history_progress(body):
    counters = tuple(_capacity_counter(body.get(key)) for key in
                     ('certified_blocks','certified_transactions','rejected_transactions'))
    rows = body['block_graph'].get('blocks')
    if type(rows) is not list or len(rows) > min(CAPACITY_GRAPH_ROWS, counters[0]):
        raise ValueError('GG_NODE_OBSERVATION_LATEST_GRAPH')
    positions = []
    for row in rows:
        if (type(row) is not dict or row.get('state') != 'SDK_CERTIFIED'
                or row.get('canonical_membership_verified') is not True
                or not 0 < _capacity_counter(row.get('certificate_height')) <= body['certificate_height']):
            raise ValueError('GG_NODE_OBSERVATION_LATEST_BLOCK')
        positions.append(_capacity_counter(row.get('canonical_index')))
    if positions != sorted(set(positions)) or positions and not 0 < positions[0] <= positions[-1] <= counters[0]:
        raise ValueError('GG_NODE_OBSERVATION_LATEST_ORDER')
    return counters, (positions[-1] if positions else 0, len(positions))


def _read_latest_history(root):
    from backend.gg_local_testnet import read_json
    path = root / LATEST_HISTORY_NAME
    if any(is_link(part) for part in (path, *path.parents)):
        raise ValueError('GG_NODE_OBSERVATION_PATH')
    packet = read_json(path, MAX_BYTES)
    body = packet.get('body')
    saved = packet.get('saved_at')
    if (set(packet) != {'schema','saved_at','body'} or packet['schema'] != LATEST_HISTORY_SCHEMA
            or type(saved) not in (int,float) or not 0 < saved <= time.time()+1 or type(body) is not dict
            or not _certified_testnet(body)):
        raise ValueError('GG_NODE_OBSERVATION_LATEST_HISTORY')
    _history_progress(body)
    return packet


def _retain_latest_history(root, body, published_at, progress):
    lock = root / '.dag-latest-certified.lock'
    if any(is_link(part) for part in (lock, *lock.parents)):
        raise ValueError('GG_NODE_OBSERVATION_PATH')
    with os.fdopen(secure_open(lock, os.O_CREAT | os.O_RDWR | NOFOLLOW, 0o600), 'r+b') as stream:
        if os.fstat(stream.fileno()).st_nlink != 1:
            raise ValueError('GG_NODE_OBSERVATION_PATH')
        file_locks.flock(stream, file_locks.LOCK_EX | file_locks.LOCK_NB)
        try:
            path = root / LATEST_HISTORY_NAME
            if path.exists():
                try:
                    previous = _read_latest_history(root)
                except ValueError:
                    previous = None
            else:
                previous = None
            if previous is not None:
                if previous['saved_at'] >= published_at:
                    return
                old = previous['body']
                if old['genesis_hash'] == body['genesis_hash']:
                    counters, graph = progress
                    old_counters, old_graph = _history_progress(old)
                    if (any(current < prior for current, prior in zip(counters, old_counters))
                            or counters == old_counters and graph <= old_graph):
                        return
                elif progress[0][0] == 0:
                    return  # Preserve the existing certified activity during a new chain's idle startup.
            projection = deepcopy(body)
            projection['lan_setup'] = {'active': True, 'coordinator': False, 'invites': []}
            network = projection['protocol_network']
            for key in ('own_journals','account_drains','account_transfers','receiver_inbox','pools','pool_worker',
                        'producer_progress','gpu_work','certified_mining_window','local_validator_wallet','local_validator_queue',
                        TERMINAL_SESSION_DEADLINE,CERTIFIED_SAMPLE_TIME):
                network.pop(key, None)
            _write_visualization(path, {'schema': LATEST_HISTORY_SCHEMA, 'saved_at': published_at, 'body': projection})
        finally:
            file_locks.flock(stream, file_locks.LOCK_UN)


def _capacity_totals(body):
    blocks = _capacity_counter(body.get('certified_blocks'))
    applied = _capacity_counter(body.get('certified_transactions'))
    rejected = _capacity_counter(body.get('rejected_transactions'))
    graph = body['block_graph']
    rows = graph.get('blocks')
    if (graph.get('topology') != 'SDK_CERTIFIED_DAG_SUMMARY_WINDOW' or not blocks or not applied
            or type(rows) is not list or not 0 < len(rows) <= min(blocks, CAPACITY_GRAPH_ROWS)):
        raise ValueError('GG_NODE_OBSERVATION_CAPACITY_HISTORY')
    # A rolling window may omit earlier certified blocks. Rows that remain must
    # describe the exact tail of this snapshot and agree with its counters.
    total_applied = total_rejected = 0
    hashes = set()
    for index, row in enumerate(rows, start=blocks - len(rows) + 1):
        if (type(row) is not dict or row.get('state') != 'SDK_CERTIFIED'
                or row.get('canonical_membership_verified') is not True
                or _capacity_counter(row.get('canonical_index')) != index
                or not 0 < _capacity_counter(row.get('certificate_height')) <= body['certificate_height']
                or type(row.get('hash')) is not str or re.fullmatch(r'[0-9a-f]{64}', row['hash']) is None
                or row['hash'] in hashes):
            raise ValueError('GG_NODE_OBSERVATION_CAPACITY_BLOCK')
        hashes.add(row['hash'])
        accepted = _capacity_counter(row.get('applied'))
        refused = _capacity_counter(row.get('rejected'))
        if accepted + refused != _capacity_counter(row.get('transaction_count')):
            raise ValueError('GG_NODE_OBSERVATION_CAPACITY_BLOCK')
        total_applied += accepted
        total_rejected += refused
    if (total_applied > applied or total_rejected > rejected
            or len(rows) == blocks and (total_applied != applied or total_rejected != rejected)):
        raise ValueError('GG_NODE_OBSERVATION_CAPACITY_TOTALS')
    return applied


def retain_capacity_visualization(observation_directory, trial_root):
    """Keep the last measured local trial before its temporary nodes are removed."""
    reader = Reader(observation_directory, testnet_root=trial_root)
    topology, packet = reader._read_testnet_history()
    checked = reader._checked_history_packet(time.monotonic(), topology, packet)
    if checked is None:
        raise ValueError('GG_NODE_OBSERVATION_CAPACITY_HISTORY')
    _capacity_totals(checked['body'])
    _write_visualization(reader.root / CAPACITY_HISTORY_NAME,
        {'schema': CAPACITY_HISTORY_SCHEMA, 'topology': topology, 'visualization': packet})


def _valid_recovery(value,role):
    fields=set(('schema phase requested_role work_done processed_height verified_through last_error basis '
        'node_ready full_original_audit_completed snapshot_trust_used certificate_is_network_liveness '
        'network_contact_asserted consensus_signing').split())
    def counter(item):
        return type(item) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',item) is not None and int(item)<=2**63-1
    if (type(value) is not dict or set(value)!=fields or value['schema']!='gg.owned.recovery-observation.v1'
            or role not in ('VALIDATOR','REPLICA') or value['requested_role']!=role
            or value['basis']!='LOCAL_OWNED_NATIVE_PIPE_REPORT' or not counter(value['work_done'])
            or any(value[key] is not False for key in ('snapshot_trust_used','certificate_is_network_liveness','network_contact_asserted'))
            or any(type(value[key]) is not bool for key in ('node_ready','full_original_audit_completed','consensus_signing'))
            or value['phase'] not in ('STARTING','INVENTORY','ARCHIVE_AUDIT','ARCHIVE_RESTORE','VERIFY_HISTORY',
                'VERIFY_SDK_BINDINGS','SDK_START','READY','FAILED','STOP_PENDING','STOPPED','UNAVAILABLE')
            or type(value['last_error']) is not str or len(value['last_error'])>128
            or any(value[key] is not None and not counter(value[key]) for key in ('processed_height','verified_through'))):return False
    ready=value['phase']=='READY'
    return (value['node_ready']==ready and value['consensus_signing']==(ready and role=='VALIDATOR')
        and (not ready or value['full_original_audit_completed'] or value['verified_through'] is not None)
        and (value['verified_through'] is None or ready))


def observation_root():
    return Path(DATA_HOME) / 'goldgoblins' / 'node-observations'


def _no_secrets(value):
    if isinstance(value, dict):
        if FORBIDDEN.intersection(value):
            raise ValueError('GG_NODE_OBSERVATION_PRIVATE_FIELD')
        for child in value.values():
            _no_secrets(child)
    elif isinstance(value, list):
        for child in value:
            _no_secrets(child)


def _process_started(pid):
    process = psutil.Process(pid)
    if os.name == 'nt':
        if process.username().casefold() != psutil.Process().username().casefold():
            raise ValueError('GG_NODE_OBSERVATION_OWNER')
    elif process.uids().real != os.getuid():
        raise ValueError('GG_NODE_OBSERVATION_OWNER')
    return process.create_time()


class Publisher:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else observation_root()
        self.pid = os.getpid()
        self.started = _process_started(self.pid)
        self.name = f'cli-{self.pid}-{secrets.token_hex(8)}.json'
        self.path = self.root / self.name
        self.sequence = 0
        self._last_publish = -math.inf
        self._retained_progress = None
        self._publish_lock = threading.RLock()

    def publish(self, body):
        with self._publish_lock:
            return self._publish(body)

    def _publish(self, body):
        if not body.get('lan_setup', {}).get('active'):
            self.close()
            return
        now = time.monotonic()
        if now - self._last_publish < .25:
            return
        data = {key: deepcopy(body[key]) for key in FIELDS if key in body}
        setup = body.get('lan_setup', {})
        data['lan_setup'] = {'active': True, 'coordinator': setup.get('coordinator') is True,
            'allow_dag_transactions': setup.get('allow_dag_transactions') is True,
            'ephemeral_keys': setup.get('ephemeral_keys',True) is True,
            'new_pairing_after_restart': setup.get('new_pairing_after_restart',True) is True,
            'invites': [{key: row[key] for key in ('label', 'local', 'node_role', 'allow_dag_transactions','validator_invite_count') if key in row}
                        for row in setup.get('invites', [])[:3]]}
        _no_secrets(data)
        self.sequence += 1
        packet = {'schema': SCHEMA, 'pid': self.pid, 'process_started': self.started,
                  'sequence': self.sequence, 'published_monotonic': now,
                  'published_at': time.time(), 'body': data}
        raw = (json.dumps(packet, ensure_ascii=False, allow_nan=False,
                          separators=(',', ':')) + '\n').encode('utf-8')
        if len(raw) > MAX_BYTES:
            raise ValueError('GG_NODE_OBSERVATION_SIZE')
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink():
            raise ValueError('GG_NODE_OBSERVATION_PATH')
        set_private_mode(self.root, 0o700)
        temporary = self.path.with_suffix('.tmp')
        fd = secure_open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
            atomic_replace(temporary, self.path)
            self._last_publish = now
        finally:
            if temporary.exists():
                temporary.unlink()
        # Contact can lapse after the node verifies a newer certificate. The
        # retained view records that certificate independently of peer status.
        if not (data.get('node_ready') is True and _certified_testnet(data)):
            return
        try:
            progress = _history_progress(data)
            checkpoint = (data['genesis_hash'], progress)
            if checkpoint != self._retained_progress:
                _retain_latest_history(self.root, data, packet['published_at'], progress)
                self._retained_progress = checkpoint
        except (OSError, ValueError):
            # Keep publishing live status and retry the archive on the next publication.
            pass

    def close(self):
        with self._publish_lock:
            return self._close()

    def _close(self):
        # Only this process's exact file is removed; other CLI nodes are untouched.
        if self.root.is_symlink():
            return
        if self.path.exists() and not self.path.is_symlink():
            self.path.unlink()
        self._last_publish = -math.inf


class Reader:
    def __init__(self, root=None, *, testnet_root=None):
        self.root = Path(root) if root is not None else observation_root()
        # Custom observation directories are isolated by default (including
        # tests). Only the application's reader opts into its fixed owned root.
        self.testnet_root = Path(testnet_root) if testnet_root is not None else None
        self._lock = threading.RLock()
        self._packet = None
        self._revision = ()
        self._last_check = -math.inf
        self._body = None
        self._entries = {}
        self._handles = {}
        self._selected_key = None
        self._selected_handle = None
        self._selected_metadata = None
        self._selection_lost = False
        self._return_to_live = False
        self._selection_generation = 0
        self._reader_handle = 'sources-' + secrets.token_hex(16)
        self._automatic_key = None
        self._follow_key = None
        self._sources = {'schema': 'gg.local-node-sources.v1', 'sources': [],
                         'state': 'NONE', 'selection': 'AUTOMATIC',
                         'selected_handle': None, 'selection_revision': 0,
                         'reader_handle': self._reader_handle}

    def _read(self, path, now):
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            return None
        if os.name != 'nt' and (st.st_uid != os.getuid() or st.st_mode & 0o077):
            return None
        fd = secure_open(path, os.O_RDONLY | NOFOLLOW)
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        packet = json.loads(raw)
        if (not isinstance(packet, dict) or packet.get('schema') != SCHEMA
                or type(packet.get('pid')) is not int or packet['pid'] <= 0
                or type(packet.get('sequence')) is not int or packet['sequence'] < 1
                or not isinstance(packet.get('body'), dict)):
            return None
        if not path.name.startswith('cli-'+str(packet['pid'])+'-'):
            return None
        stamp = packet.get('published_monotonic')
        if type(stamp) not in (int, float) or not math.isfinite(stamp) or not -1 <= now - stamp <= RETAIN_SECONDS:
            return None
        started = packet.get('process_started')
        if type(started) not in (int, float) or not math.isfinite(started):
            return None
        if abs(_process_started(packet['pid']) - started) > .01:
            return None
        body = packet['body']
        if (set(body) - (FIELDS | {'lan_setup'}) or not isinstance(body.get('lan_setup'),dict)
                or not isinstance(body.get('lan'),dict) or not isinstance(body.get('block_graph'),dict)
                or not body['lan_setup'].get('active')):
            return None
        scope=body.get('lan', {}).get('scope')
        source_scopes={'PRIVATE_LAN_SEGMENTED_SDK_EXPERIMENT':'SEGMENTED_SDK_CERTIFIED_VIEW',
                      'PRIVATE_LAN_FINANCIAL_SDK_EXPERIMENT':'FINANCIAL_SDK_CERTIFIED_VIEW',
                      'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE':'FINANCIAL_SDK_CERTIFIED_VIEW'}
        if scope!='PRIVATE_LAN_SESSION_EXPERIMENT' and (scope not in source_scopes or body.get('mode')!=source_scopes[scope]):
            return None
        if scope=='LOCAL_TESTNET_PROTOCOL_ACCEPTANCE' and (body.get('environment')!='TESTNET'
                or not isinstance(body.get('protocol_network'),dict)
                or body['protocol_network'].get('mode')!='LOCAL_ACCEPTANCE'):
            return None
        network=body.get('protocol_network')
        if isinstance(network,dict):
            recovery=network.get('recovery_startup')
            if recovery is not None and not _valid_recovery(recovery,network.get('node_role')):return None
            if 'recovery_step_progress' in network and (recovery is None or parse_recovery_step_progress(
                    network['recovery_step_progress'],recovery['phase'],published=True) is None):return None
            if CERTIFIED_SAMPLE_TIME in network:
                value = network[CERTIFIED_SAMPLE_TIME]
                seconds = int(value)/1_000_000_000 if type(value) is str and re.fullmatch(r'[1-9][0-9]{0,18}', value) else None
                if (seconds is None or seconds > stamp or not 0 <= now-seconds < FRESH_SECONDS
                        or body.get('node_ready') is not True or body.get('connection_state') != 'CONNECTED'
                        or not _certified_testnet(body)):
                    network.pop(CERTIFIED_SAMPLE_TIME)
            if CERTIFIED_SAMPLE_TIME not in network:
                network.pop('local_validator_queue',None)
            if TERMINAL_SESSION_DEADLINE in network:
                value=network[TERMINAL_SESSION_DEADLINE]
                seconds=int(value)/10**9 if type(value) is str and re.fullmatch(r'[1-9][0-9]{0,18}',value) else None
                if seconds is not None and now>=seconds and seconds<=stamp+86400:
                    # The process may still be draining owned I/O after its
                    # terminal lifetime. Its last publication is not live.
                    return None
                if seconds is None or seconds>stamp+86400 or not 0<=now-stamp<FRESH_SECONDS:
                    network.pop(TERMINAL_SESSION_DEADLINE)
                else:
                    packet['_terminal_session_expires']=seconds
        _no_secrets(body)
        if 'local_history' in body:
            network = body.get('protocol_network') or {}
            role = network.get('node_role', body.get('role')) if isinstance(network, dict) else None
            if body.get('role') is not None and role != body['role']:
                role = None
            body['local_history'] = local_history_status.normalize_observation(
                body['local_history'], body.get('genesis_hash'), role,
                running=body.get('state') == 'RUNNING')
        packet['_reader_publisher_name'] = path.name
        return packet

    def _history_packet(self, now):
        if self.testnet_root is None:
            return None
        topology, packet = self._read_testnet_history()
        return self._checked_history_packet(now,topology,packet)

    def _read_testnet_history(self):
        from backend import gg_local_testnet as testnet
        root = testnet._root(self.testnet_root)
        marker = testnet.read_json(root/'workspace.json', 8192)
        if (marker.get('schema') != 'gg.local-testnet.workspace.v1'
                or marker.get('environment') != 'TESTNET' or marker.get('host') != '127.0.0.1'):
            raise ValueError('GG_NODE_OBSERVATION_TESTNET_WORKSPACE')
        return testnet.read_json(root/'topology.json'), testnet.read_json(root/TESTNET_HISTORY_NAME, MAX_BYTES)

    def _capacity_history_packet(self,now):
        from backend import gg_local_testnet as testnet
        path=self.root/CAPACITY_HISTORY_NAME
        if any(is_link(part) for part in (path,*path.parents)):return None
        archive=testnet.read_json(path,MAX_BYTES)
        if (set(archive)!={'schema','topology','visualization'}
                or archive['schema']!=CAPACITY_HISTORY_SCHEMA):return None
        packet=self._checked_history_packet(now,archive['topology'],archive['visualization'])
        if packet is None:return None
        body=packet['body']
        applied = _capacity_totals(body)
        body['lan']['label'] = f"Kapacitetsprov · {applied:,} betalningar".replace(',', '\u202f')
        packet['capacity_report']=True
        return packet

    def _checked_history_packet(self,now,topology,packet):
        if type(topology) is not dict or type(packet) is not dict:return None
        body = packet.get('body')
        saved = packet.get('saved_at')
        if (set(packet) != {'schema','saved_at','body'} or packet['schema'] != TESTNET_HISTORY_SCHEMA
                or type(body) is not dict or type(saved) not in (int,float) or not math.isfinite(saved)
                or not 0 < saved <= time.time()+1 or set(body) - (FIELDS | {'lan_setup'})
                or not isinstance(body.get('lan_setup'),dict) or not body['lan_setup'].get('active')
                or type(body.get('lan')) is not dict or type(body.get('block_graph')) is not dict
                or type(body.get('certificate_height')) is not int or body['certificate_height'] <= 0
                or not body.get('state_root')):
            return None
        owned = _owned_testnet(body)
        encoded = json.dumps(topology, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')
        if (owned is None or owned['topology_hash'] != hashlib.sha256(encoded).hexdigest()
                or topology.get('schema') != 'gg.local-testnet.topology.v1'
                or topology.get('environment') != 'TESTNET'
                or topology.get('genesis_hash') != body['genesis_hash']
                or topology.get('chain_id') != body.get('chain_id')):
            return None
        return self._historical_packet(now, body, saved)

    def _latest_history_packet(self, now):
        packet = _read_latest_history(self.root)
        body = packet['body']
        if (set(body) - (FIELDS | {'lan_setup'})
                or body.get('lan_setup') != {'active': True, 'coordinator': False, 'invites': []}):
            return None
        return self._historical_packet(now, body, packet['saved_at'])

    @staticmethod
    def _historical_packet(now, body, saved):
        _no_secrets(body)
        if 'local_history' in body:
            network = body.get('protocol_network') or {}
            role = network.get('node_role', body.get('role'))
            if body.get('role') is not None and role != body['role']:
                role = None
            body['local_history'] = local_history_status.normalize_observation(
                body['local_history'], body.get('genesis_hash'), role, running=False)
        return {'body': body, 'historical': True, 'saved_at': saved,
                'published_monotonic': now-FRESH_SECONDS-1, 'published_at': saved,
                'pid': 0, 'process_started': 0, 'sequence': int(saved*1000)}

    @staticmethod
    def _identity(body):
        """Only public source identities; balances/counters never form identity."""
        network = body.get('protocol_network') or {}
        lan = body.get('lan') or {}
        storage = lan.get('storage') or {}
        if not isinstance(network, dict) or not isinstance(storage, dict):
            raise ValueError('GG_NODE_OBSERVATION_SOURCE_IDENTITY')
        accounts = network.get('account_sources')
        if accounts is None:
            accounts = []
            for name in ('financial_account_profiles', 'own_financial_accounts'):
                values = body.get(name) or []
                if name == 'financial_account_profiles' and isinstance(values, dict):
                    values = values.get('profiles', [])
                if not isinstance(values, list):
                    raise ValueError('GG_NODE_OBSERVATION_SOURCE_IDENTITY')
                for row in values:
                    if isinstance(row, dict):
                        accounts.append({key: row[key] for key in ('profile', 'address', 'public_key') if key in row})
        if not isinstance(accounts, list) or len(accounts) > 256:
            raise ValueError('GG_NODE_OBSERVATION_SOURCE_IDENTITY')
        wallet = network.get('local_validator_wallet')
        index = network.get('local_testnet_validator_index')
        if (type(wallet) is dict and network.get('mode') == 'LOCAL_ACCEPTANCE'
                and network.get('node_role') == 'VALIDATOR' and body.get('environment') == 'TESTNET'
                and type(index) is int and 0 <= index < 4
                and type(wallet.get('profile')) is str and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}', wallet['profile'])
                and type(wallet.get('address')) is str and re.fullmatch('[0-9a-f]{64}', wallet['address'])):
            # The signed association is known before loading the wallet. Its
            # declaration stabilizes the source handle without exposing a signer.
            accounts = [*accounts, {key:wallet[key] for key in ('profile','address')}]
        # Sort public records by encoding so reordering a profile list alone
        # cannot switch source, while adding/removing an account does require
        # a new explicit choice. The packet's no-secret check already ran.
        encoded = sorted({json.dumps(row, sort_keys=True, separators=(',', ':'), allow_nan=False)
                          for row in accounts})
        identity = {'mode': body.get('mode'), 'chain_id': body.get('chain_id'),
                    'network_id': body.get('network_id'), 'genesis_hash': body.get('genesis_hash'),
                    'node_key': body.get('node_key'), 'role': network.get('node_role', body.get('role')),
                    'profile': network.get('source_profile', storage.get('profile')),
                    'native_profile': network.get('native_profile'),
                    'selected_account': (body.get('financial_account_profiles') or {}).get('selected_profile')
                        if isinstance(body.get('financial_account_profiles'), dict) else None,
                    'environment': body.get('environment'), 'accounts': encoded,
                    'owner_keys': storage.get('public_keys'), 'local_testnet': _owned_testnet(body)}
        return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':'),
                                         allow_nan=False).encode('utf-8')).hexdigest()

    @staticmethod
    def _label(value):
        # Display only; this is neither a file path nor a command argument.
        if not isinstance(value, str):
            return ''
        return ''.join(character for character in value[:160]
                       if character >= ' ' and character != '\x7f'
                       and character not in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')

    def _metadata(self, packet, handle, now):
        body = packet['body']; network = body.get('protocol_network') or {}
        lan = body.get('lan') or {}; storage = lan.get('storage') or {}
        # Legacy PAIRING has an idle/stopped DAG motor while its LAN peer
        # is alive. Only v7 LOCAL_ACCEPTANCE uses outer STOPPED for the
        # actual native node. Availability supplies no finality/contact.
        stopped = (lan.get('state') == 'STOPPED'
                   or network.get('mode') == 'LOCAL_ACCEPTANCE' and body.get('state') == 'STOPPED')
        historical = packet.get('historical') is True
        stale = historical or now - packet['published_monotonic'] > FRESH_SECONDS
        return {'handle': handle, 'label': self._label(lan.get('label')) or 'CLI',
                'source_profile': self._label(network.get('source_profile', storage.get('profile'))),
                'native_profile': self._label(network.get('native_profile')),
                'node_role': self._label(network.get('node_role', body.get('role', ''))),
                'environment': self._label(body.get('environment', '')),
                'stale': stale,
                'live': not (stale or stopped) and (network.get('mode') != 'LOCAL_ACCEPTANCE'
                    or body.get('node_ready') is True and body.get('connection_state') == 'CONNECTED'),
                'historical': historical, 'owned_testnet': _owned_testnet(body) is not None,
                'capacity_report': packet.get('capacity_report') is True,
                'available': historical or not stopped}

    def _present(self, now):
        entries = self._entries
        rows = [deepcopy(entry['metadata']) for entry in entries.values()]
        rows.sort(key=lambda row: (row['source_profile'], row['label'], row['handle']))
        selected = None
        selected_handle = None
        if self._return_to_live and self._selected_handle is not None:
            entry = entries.get(self._selected_key)
            if entry is None or entry['handle'] != self._selected_handle or not entry['metadata']['live']:
                self._selected_key = self._selected_handle = self._selected_metadata = None
                self._return_to_live = False
                self._selection_lost = False
                self._selection_generation += 1
        if self._selected_handle is not None:
            entry = entries.get(self._selected_key)
            if (not self._selection_lost and entry is not None
                    and entry['handle'] == self._selected_handle and entry['metadata']['available']):
                selected = entry['packet']; selected_handle = self._selected_handle
            else:
                self._selection_lost = True
            state = 'SELECTED' if selected is not None else 'UNAVAILABLE'
            selected_handle = self._selected_handle
        else:
            fresh = [(key, entry) for key, entry in entries.items()
                     if entry['metadata']['available'] and not entry['metadata']['stale']
                     and not entry['metadata']['historical']]
            held = entries.get(self._automatic_key)
            available_held = held is not None and held['metadata']['available'] and not held['metadata']['historical']
            live = [row for row in fresh if row[1]['metadata']['live']]
            native_live = [row for row in live if _certified_testnet(row[1]['packet']['body'])]
            history = self._historical_testnet_choice(entries)
            candidates = native_live or fresh
            preferred = next((row for row in candidates if row[0] == self._follow_key), None)
            if preferred is not None:
                choice = preferred
            elif not live and history is not None:
                choice = history
            elif len(candidates) == 1:
                choice = candidates[0]
            else:
                choice = self._automatic_testnet_choice(candidates) if candidates else None
                if choice is not None and any(key == self._automatic_key for key, _ in candidates):
                    choice = self._automatic_key, held
                if choice is None and native_live:
                    choice = self._automatic_native_choice(native_live, self._automatic_key)
            if self._follow_key not in entries:
                self._follow_key = None
            if choice is not None:
                self._automatic_key, entry = choice
                selected = entry['packet']; selected_handle = entry['handle']
            elif not fresh and available_held:
                selected = held['packet']; selected_handle = held['handle']
            else:
                self._automatic_key = None
            if selected_handle != self._sources['selected_handle']:
                self._selection_generation += 1
            state = 'SELECTED' if selected is not None else 'CHOICE_REQUIRED' if rows else 'NONE'
        self._sources = {'schema': 'gg.local-node-sources.v1', 'reader_handle': self._reader_handle,
                         'selection_revision': self._selection_generation,
                         'selection': 'EXPLICIT' if self._selected_handle is not None else 'AUTOMATIC',
                         'selected_handle': selected_handle, 'state': state, 'sources': rows,
                         'automatic_testnet': bool(selected is not None and self._selected_handle is None
                             and _owned_testnet(selected['body']) is not None),
                         'selected_source': next((deepcopy(row) for row in rows if row['handle'] == selected_handle),
                             deepcopy(self._selected_metadata) if self._selected_handle is not None else None)}
        catalog_revision = tuple((key, row['handle'], row['packet']['sequence'], row['metadata']['stale'],
                                  row['metadata']['available']) for key, row in sorted(entries.items()))
        self._revision = ((self._reader_handle, self._selection_generation, selected_handle, state, catalog_revision)
                          if rows or self._selected_handle is not None else ())
        if selected is None:
            self._body = None; self._packet = None
            return
        self._packet = selected
        historical = selected.get('historical') is True
        age = max(0, time.time()-selected['saved_at']) if historical else max(0, now - selected['published_monotonic'])
        body = deepcopy(selected['body'])
        stale = historical or age > FRESH_SECONDS
        metrics = body['block_graph'].get('metrics')
        if isinstance(metrics,dict) and metrics.get('rate_basis')=='SDK_CERTIFIED_COUNTER_DELTAS_LOCAL_MONOTONIC_OBSERVATION':
            deadline=metrics.get('valid_until_monotonic')
            if type(deadline) in (int,float) and 0<=deadline<=now:
                metrics.update(bps=None,tps=None,window_seconds=None)
                self._revision+=('CERTIFIED_RATE_EXPIRED',)
        body['observation'] = {'source': 'LOCAL_CLI', 'read_only': True, 'stale': stale,
            'owned_testnet': _owned_testnet(body) is not None, 'historical': historical,
            'age_seconds': round(age, 1), 'node_label': body.get('lan', {}).get('label', ''),
            'source_handle': selected_handle, 'reader_handle': self._reader_handle,
            'selection_revision': self._selection_generation,
            'publication_sequence': selected['sequence'], 'publisher_started_at': selected['process_started'],
            'publisher_pid': selected.get('pid'), 'publisher_name': selected.get('_reader_publisher_name'),
            'basis': 'RETAINED_TESTNET_PRESENTATION_NOT_CURRENT_NETWORK_PROOF' if historical
                else 'PUBLIC_STATUS_FROM_SAME_USER_OWNED_PROCESS'}
        if stale:
            body['node_ready']=False;body['consensus_signing']=False
            body['connection_state']='STALE';body['network_contact_at']=None
            if historical:
                body['state']='STOPPED'
            recovery=(body.get('protocol_network') or {}).get('recovery_startup')
            if isinstance(recovery,dict):
                recovery.update(phase='UNAVAILABLE',node_ready=False,consensus_signing=False,
                    verified_through=None,full_original_audit_completed=False)
            body['lan'].update(connection_state='STALE', authenticated_peers=[])
            if historical:
                body['lan']['state']='STOPPED'
            participation = body['lan'].get('participation')
            if isinstance(participation,dict):
                participation.update(consensus_validator=False,producer=False)
            network = body.get('protocol_network') or {}
            network.pop('recovery_step_progress',None)
            network.pop('gpu_work',None)
            network.pop('certified_mining_window',None)
            network.pop(TERMINAL_SESSION_DEADLINE,None)
            network.pop(CERTIFIED_SAMPLE_TIME,None)
            network.pop('local_validator_wallet',None)
            network.pop('local_validator_queue',None)
            network['worker_active']=False
            if historical:
                network['active']=False
            relay = network.get('proof_relay')
            if isinstance(relay,dict):
                relay.update(active=False,accounts_enabled=False,peers=[])
            body['block_graph'].update(stale=True)
            metrics = body['block_graph'].get('metrics')
            if isinstance(metrics,dict):
                for key in ('bps','tps','proposal_bps','tx_validation_rate'):
                    if key in metrics:
                        metrics[key]=None
            if isinstance(body.get('live'),dict):
                body['live'].update(enabled=False,state='STOPPED' if historical else 'STALE')
            production = body.get('dag_production')
            if isinstance(production,dict):
                production['worker_active']=False
            local_history = body.get('local_history')
            if isinstance(local_history, dict) and local_history.get('state') == 'READY':
                local_history['state'] = 'STALE'
            consensus = body.get('dag_consensus', {})
            if 'own_running' in consensus: consensus['own_running'] = None
            for row in consensus.get('profiles', []):
                row['owned_native_process'] = None
                if 'native_rpc_contact_fresh' in row: row['native_rpc_contact_fresh'] = False
            observers = body.get('native_observers', {})
            observers['own_connected'] = 0; observers['own_running'] = None
            for row in observers.get('profiles', []):
                row['owned_native_process'] = None
                row['local_state_read_from_owned_sdk'] = False
                contact = row.get('native_connection')
                if isinstance(contact, dict): contact.update(state='STALE', connected=False, stale=True)
        self._body = body
        self._revision += (int(age),)

    @staticmethod
    def _one_testnet_group(entries):
        groups = set(); indices = set()
        for key, entry in entries:
            packet = entry['packet']; marker = _owned_testnet(packet['body'])
            if marker is None or marker['node_index'] in indices:
                return False
            indices.add(marker['node_index'])
            groups.add((packet['pid'],packet['process_started'],_testnet_identity(packet['body'])))
        return len(groups) == 1

    @staticmethod
    def _automatic_testnet_choice(entries):
        """One owned cohort may coexist with distinct passive same-chain replicas."""
        owned, peers = [], []
        for row in entries:
            body = row[1]['packet']['body']
            network = body.get('protocol_network') or {}
            if _owned_testnet(body) is not None:
                owned.append(row)
            elif 'local_testnet' in network:
                return None  # A malformed marker is never an unmarked peer.
            else:
                peers.append(row)
        if not owned or not Reader._one_testnet_group(owned):
            return None
        reference = owned[0][1]['packet']['body']
        fields = ('chain_id', 'network_id', 'genesis_hash', 'environment')
        identity = tuple(reference.get(field) for field in fields)
        if (any(type(value) is not str or not value for value in identity)
                or reference['environment'] != 'TESTNET'):
            return None
        node_keys = set()
        for _, entry in owned + peers:
            key = entry['packet']['body'].get('node_key')
            if type(key) is not str or re.fullmatch('[0-9a-f]{64}', key) is None or key in node_keys:
                return None
            node_keys.add(key)
        for _, entry in peers:
            body = entry['packet']['body']; network = body.get('protocol_network') or {}
            role = network.get('node_role')
            if (tuple(body.get(field) for field in fields) != identity
                    or body.get('mode') != 'FINANCIAL_SDK_CERTIFIED_VIEW'
                    or network.get('mode') != 'LOCAL_ACCEPTANCE'
                    or role not in ('REPLICA', 'LIGHT')
                    or body.get('role', role) != role
                    or body.get('consensus_signing') is not False
                    or network.get('worker_active') is not False):
                return None
        if peers and any((entry['packet']['body'].get('protocol_network') or {}).get('node_role') != 'VALIDATOR'
                or entry['packet']['body'].get('role', 'VALIDATOR') != 'VALIDATOR' for _, entry in owned):
            return None
        return min(owned, key=lambda row:
            (0 if _owned_testnet(row[1]['packet']['body'])['node_index'] == 2 else 1,
             _owned_testnet(row[1]['packet']['body'])['node_index']))

    @staticmethod
    def _automatic_native_choice(entries, held):
        bodies = [row['packet']['body'] for _, row in entries]
        fields = ('chain_id','network_id','genesis_hash')
        if len({tuple(body[key] for key in fields) for body in bodies}) != 1:
            return None
        marked = [row for row in entries
                  if 'local_testnet' in row[1]['packet']['body']['protocol_network']]
        if marked and not Reader._one_testnet_group(marked):
            return None
        keys = [body.get('node_key') for body in bodies]
        if any(type(key) is not str or not re.fullmatch('[0-9a-f]{64}', key) for key in keys) or len(set(keys)) != len(keys):
            return None
        # Independent validators can follow the same genesis as the Desktop
        # cohort. Keep one whole account/graph view, preferring the owner.
        return min(marked if marked else entries,
                   key=lambda row: (row[1]['metadata']['node_role'] != 'VALIDATOR', row[0] != held, row[0]))

    @staticmethod
    def _historical_testnet_choice(entries):
        retained = [(key,row) for key,row in entries.items() if row['metadata']['historical']]
        return max(retained, key=lambda entry:entry[1]['packet']['saved_at'], default=None)

    def _refresh(self):
        now = time.monotonic()
        if now - self._last_check < .25 and not any(
                entry['packet'].get('_terminal_session_expires', math.inf)<=now for entry in self._entries.values()):
            return
        self._last_check = now
        packets = []
        scan_rejected = self.root.is_symlink() or self.root.exists() and not self.root.is_dir()
        scan_truncated = False
        if self.root.is_dir() and not self.root.is_symlink():
            try:
                live_pids = set(psutil.pids())
                with os.scandir(self.root) as entries:
                    for index, entry in enumerate(entries):
                        if index >= MAX_SCAN_ENTRIES:
                            packets = []
                            scan_truncated = True
                            break
                        match = NAME.fullmatch(entry.name)
                        if match is None or int(match['pid']) not in live_pids:
                            continue
                        try:
                            path = Path(entry.path)
                            packet = self._read(path, now)
                            if packet:
                                identity = self._identity(packet['body'])
                        except (OSError, ValueError, TypeError, RecursionError, OverflowError, psutil.Error):
                            continue
                        if packet:
                            packets.append((path.name, packet, identity))
                        if len(packets) > MAX_SOURCES:
                            packets = []
                            scan_rejected = True
                            break
            except (OSError, psutil.Error):
                packets = []
                scan_rejected = True
        if not scan_rejected and not scan_truncated and len(packets)<MAX_SOURCES:
            try:
                historical = self._history_packet(now)
                if historical is not None:
                    packets.append(('retained-local-testnet', historical, self._identity(historical['body'])))
            except (OSError, ValueError, TypeError, RecursionError, OverflowError):
                pass
        if not scan_rejected and not scan_truncated and len(packets)<MAX_SOURCES:
            try:
                capacity=self._capacity_history_packet(now)
                if capacity is not None:
                    packets.append(('retained-capacity-testnet',capacity,self._identity(capacity['body'])))
            except (OSError,ValueError,TypeError,RecursionError,OverflowError,AttributeError):
                pass
        if not scan_rejected and len(packets) < MAX_SOURCES:
            try:
                # An incomplete filename scan can still show the last
                # validated presentation as read-only, with no live source.
                latest = self._latest_history_packet(now)
                if latest is not None:
                    packets.append(('retained-latest-testnet', latest, self._identity(latest['body'])))
            except (OSError,ValueError,TypeError,RecursionError,OverflowError,AttributeError):
                pass
        entries = {}; handles = {}
        for name, packet, identity in packets:
            key = (name, packet['pid'], packet['process_started'], identity)
            handle = self._handles.get(key)
            if handle is None or self._selection_lost and handle == self._selected_handle:
                handle = 'observation-' + secrets.token_hex(16)
            handles[key] = handle
            entries[key] = {'packet': packet, 'handle': handle, 'metadata': self._metadata(packet, handle, now)}
        self._entries = entries; self._handles = handles
        self._present(now)

    def snapshot(self):
        with self._lock:
            self._refresh()
            return deepcopy(self._body)

    def telemetry_revision(self):
        with self._lock:
            self._refresh()
            return self._revision

    def view(self, *, include_revision=False):
        """One coherent read: source list and body can never name different nodes."""
        with self._lock:
            self._refresh()
            result = {'local_node_sources': deepcopy(self._sources), 'parallel_dag': deepcopy(self._body)}
            if include_revision:
                result['revision'] = self._revision
            return result

    def matches_owned_testnet_source(self, source, *, genesis_hash, topology_hash) -> bool:
        """Match one held public identity, without asserting financial readiness.

        Only the original existing handle can match here. This read never
        selects, adopts or updates a source.
        """
        fields = {'source_handle','reader_handle','selection_revision','publisher_pid',
                  'publisher_started_at','publisher_name','node_index','node_key'}
        if (type(source) is not dict or set(source) != fields
                or type(source['source_handle']) is not str or not HANDLE.fullmatch(source['source_handle'])
                or type(source['reader_handle']) is not str
                or type(source['selection_revision']) is not int or source['selection_revision'] < 0
                or type(source['publisher_pid']) is not int or source['publisher_pid'] <= 0
                or type(source['publisher_started_at']) not in (int, float)
                or not 0 < source['publisher_started_at'] <= 2**63-1
                or not math.isfinite(source['publisher_started_at'])
                or type(source['publisher_name']) is not str or not NAME.fullmatch(source['publisher_name'])
                or type(source['node_index']) is not int or not 0 <= source['node_index'] < 4
                or type(source['node_key']) is not str or not re.fullmatch('[0-9a-f]{64}', source['node_key'])
                or any(type(value) is not str or not re.fullmatch('[0-9a-f]{64}', value)
                       for value in (genesis_hash, topology_hash))):
            return False
        with self._lock:
            self._refresh()
            if (source['reader_handle'] != self._reader_handle
                    or source['selection_revision'] != self._selection_generation
                    or self._selection_lost or source['source_handle'] != self._sources['selected_handle']):
                return False
            matches = [entry for entry in self._entries.values()
                       if entry['handle'] == source['source_handle']]
            if len(matches) != 1:
                return False
            entry = matches[0]
            packet, metadata = entry['packet'], entry['metadata']
            if (packet.get('historical') is True or metadata.get('historical') is not False
                    or metadata.get('available') is not True):
                return False
            body = packet['body']
            marker = _owned_testnet(body)
            return bool(marker is not None
                and type(packet.get('pid')) is int and packet['pid'] == source['publisher_pid']
                and type(packet.get('process_started')) in (int, float)
                and math.isfinite(packet['process_started'])
                and packet['process_started'] == source['publisher_started_at']
                and packet.get('_reader_publisher_name') == source['publisher_name']
                and marker['node_index'] == source['node_index'] and body.get('node_key') == source['node_key']
                and body.get('genesis_hash') == genesis_hash and marker['genesis_hash'] == genesis_hash
                and marker['topology_hash'] == topology_hash)

    def select_source(self, handle, *, return_to_live=False):
        with self._lock:
            if handle == 'automatic':
                self._refresh()
                self._selected_key = self._selected_handle = self._selected_metadata = None
                self._selection_lost = False
                self._return_to_live = False
                self._automatic_key = None
                self._follow_key = None
                self._selection_generation += 1
                self._present(time.monotonic())
                return self.view()
            if type(handle) is not str or not HANDLE.fullmatch(handle):
                raise ValueError('GG_NODE_OBSERVATION_SOURCE')
            self._refresh()
            match = next(((key, row) for key, row in self._entries.items()
                          if row['handle'] == handle and row['metadata']['available']
                          and (not return_to_live or row['metadata']['live'])), None)
            if match is None:
                raise ValueError('GG_NODE_OBSERVATION_SOURCE_UNAVAILABLE')
            key, row = match
            self._selected_key = key; self._selected_handle = handle
            self._selected_metadata = deepcopy(row['metadata']); self._selection_lost = False
            self._return_to_live = return_to_live
            self._selection_generation += 1
            self._present(time.monotonic())
            return self.view()

    def select_owned_publisher(self, publisher):
        """Presentation follows an explicitly started local service, once.

        Match the actual Publisher object and its live process identity, rather
        than guessing a source by label, list order or advertised profile name.
        """
        if (type(publisher) is not Publisher or Path(publisher.root).absolute() != Path(self.root).absolute()
                or not publisher.path.is_file()):
            return False
        with self._lock:
            self._refresh()
            for key, row in self._entries.items():
                packet = row['packet']
                if (packet.get('_reader_publisher_name') == publisher.name
                        and packet.get('pid') == publisher.pid
                        and packet.get('process_started') == publisher.started
                        and row['metadata']['available'] and not row['metadata']['historical']
                        and not row['metadata']['stale']):
                    self._selected_key = self._selected_handle = self._selected_metadata = None
                    self._selection_lost = False
                    self._return_to_live = False
                    self._follow_key = key
                    self._selection_generation += 1
                    self._present(time.monotonic())
                    return True
            return False


_reader = None
_reader_lock = threading.Lock()


def source_reader():
    global _reader
    root = observation_root()
    with _reader_lock:
        if _reader is None or _reader.root != root:
            from backend import gg_local_testnet
            _reader = Reader(root, testnet_root=gg_local_testnet.ROOT)
        return _reader


def active_source():
    reader = source_reader()
    return reader if reader.telemetry_revision() else None


def select_observation_source(handle):
    """Read-only UI choice, independent of wallet or desktop-only imports."""
    from backend import lan_dag_runtime
    if lan_dag_runtime.active_manager() is not None:
        raise ValueError('GG_NODE_OBSERVATION_OWNED_NODE_ACTIVE')
    value = source_reader().select_source(handle, return_to_live=True)
    value['local_node_sources']['view_available'] = True
    value['lan_dag'] = value['parallel_dag']
    return value
