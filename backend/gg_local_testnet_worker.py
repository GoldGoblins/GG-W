"""Owned local DAGoblin-v7 engine for a dedicated, task-scoped helper.

The helper's data home must already be below ``root`` before importing backend
modules. Only public ceremony documents are written here; profile code owns
DPAPI/encrypted signers and native signing history. Construction starts nothing.
"""
from __future__ import annotations

from copy import deepcopy
from http.client import HTTPException
import hashlib
import importlib.util
import json
import os
import re
import secrets
from pathlib import Path
import socket
import threading
import time

from backend import gg_consensus as native
from backend import gg_consensus_membership as membership
from backend import gg_consensus_profile as validators
from backend import gg_financial_account as accounts
from backend import gg_financial_protocol as protocol
from backend import gg_financial_wire as wire
from backend import gg_node_store as owners
from backend import gg_protocol_setup as setup
from backend import gg_protocol_provisioning as provisioning
from backend.gg_protocol_runtime import ProtocolRuntime
from backend.gg_protocol_producer import decode_core,core_id
from backend.local_node_observation import Publisher, TESTNET_VISUAL_SCHEMA, retain_testnet_visualization
from backend.platform_files import is_link, secure_open, NOFOLLOW, sync_directory, atomic_replace
from backend.gg_account_address import format_address
from backend.gg_protected_restore import recovery_failure,RECOVERY_PHASES

SCHEMA = 'gg.local-testnet.topology.v1'
PROBE_SCHEMA = 'gg.local-testnet.transfer-probe.v1'
LIVE_SCHEMA = 'gg.local-testnet.live-workload.v1'
COUNT = 4
AMOUNT = 1_000_000
LIVE_MAX_WORK_ATTEMPTS = 1
LIVE_ARCHIVE_LIMIT = 32
LIVE_ARCHIVE_BYTES = 8 * 1024**2


def _code(error):
    value = str(error)
    return value if value.startswith('GG_') and len(value) <= 128 and all(c.isupper() or c.isdigit() or c == '_' for c in value) else 'GG_LOCAL_TESTNET_OPERATION_FAILED'


def _ceremony():
    path = native.PROJECT_ROOT / 'support/dagoblin/prepare_protocol_ceremony.py'
    spec = importlib.util.spec_from_file_location('gg_local_testnet_ceremony', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalTestnetTopology:
    """Read and authenticate the existing loopback launch documents."""

    def __init__(self, root: Path):
        from backend.gg_local_testnet import _root
        self.root = _root(root)

    @property
    def manifest_path(self):
        return self.root / 'topology.json'

    def validator_start(self, index, genesis_hash):
        if type(index) is not int or not 0 <= index < COUNT:
            raise ValueError('GG_LOCAL_TESTNET_VALIDATOR_INDEX')
        manifest = self._load()
        if manifest['genesis_hash'] != genesis_hash:
            raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY_CHANGED')
        config, settings = self._validate_node_plan(index, manifest)
        return config, settings, self._bootstrap['pin'], self._invites[index]

    def _inventory(self):
        result = {}
        for path in sorted((self.root / 'public').rglob('*')):
            if path.is_dir():
                if is_link(path):
                    raise ValueError('GG_LOCAL_TESTNET_PUBLIC_LINK')
                continue
            if is_link(path) or path.stat().st_nlink != 1:
                raise ValueError('GG_LOCAL_TESTNET_PUBLIC_LINK')
            result[path.relative_to(self.root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        return result

    def _load(self):
        manifest = setup.read_public(str(self.manifest_path), 128 * 1024)
        if (not isinstance(manifest, dict) or set(manifest) != {'schema','environment','nodes','files','genesis_hash','chain_id'}
                or manifest['schema'] != SCHEMA or manifest['environment'] != 'TESTNET'
                or not isinstance(manifest['nodes'], list) or len(manifest['nodes']) != COUNT
                or manifest['files'] != self._inventory()):
            raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY_CHANGED')
        for index, row in enumerate(manifest['nodes']):
            expected = self._names(index)
            if (not isinstance(row, dict) or set(row) != {'owner','validator','account','plan','owner_port','p2p_port'}
                    or any(row[k] != expected[k] for k in expected)
                    or row['plan'] != 'public/node-' + str(index) + '/run.json'):
                raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY_CHANGED')
        ports = [row[field] for row in manifest['nodes'] for field in ('owner_port','p2p_port')]
        if (any(type(port) is not int or not 1024 <= port <= 65535 for port in ports)
                or len(set(ports)) != COUNT * 2):
            raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY_CHANGED')
        pin = setup.read_public(str(self.root / 'public/pin.json'))
        protocol.validate_pin(pin)
        if pin['genesis_hash'] != manifest['genesis_hash'] or pin['genesis']['chain_id'] != manifest['chain_id']:
            raise ValueError('GG_LOCAL_TESTNET_TOPOLOGY_CHANGED')
        self._validate_local_topology(manifest, pin)
        self._manifest = manifest
        return manifest

    def _validate_local_topology(self, manifest, pin):
        """A self-edited inventory cannot grant LAN or startup operations."""
        if (pin['genesis'].get('schema') != 'gg.native.genesis.v7'
                or pin['genesis']['protocol'].get('environment') != 'TESTNET'
                or len(pin['genesis']['protocol']['committee']['members']) != COUNT
                or len(pin['genesis']['protocol']['initial_producers']) != COUNT):
            raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
        bundle = provisioning.validate_bootstrap(setup.read_public(str(self.root / 'public/bootstrap.json')))
        if bundle['pin'] != pin or len(bundle['validator_invites']) != COUNT:
            raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
        by_key = {value['body']['validator_key']:value for value in bundle['validator_invites']}
        invites = []
        for index, row in enumerate(manifest['nodes']):
            original = setup.read_public(str(self.root / f'public/validator-{index}.json'), 4096)
            body = membership.validate_invite(original)
            if (body['host'] != '127.0.0.1' or body['p2p_port'] != row['p2p_port']
                    or membership.public_label(body) != 'Local test validator ' + chr(65+index)
                    or by_key.get(body['validator_key']) != original):
                raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
            producer = setup.read_public(str(self.root / f'public/producer-{index}.json'), 4096)
            producer_body = protocol.validate_invite(producer, pin['genesis'])['body']
            if (producer not in pin['genesis']['protocol']['initial_producers']
                    or any(producer_body[field] != body[field] for field in ('node_key','owner_peer_key'))
                    or producer_body['reward_account'] != body['account_key']):
                raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
            invites.append(body)
        if len({body['validator_key'] for body in invites}) != COUNT:
            raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
        # Keep authenticated immutable expectations for the immediate dispatch
        # check as well as validating all files before any node starts.
        self._bootstrap = deepcopy(bundle)
        self._invites = deepcopy(invites)
        for index in range(COUNT):
            self._validate_node_plan(index, manifest)

    def _validate_node_plan(self, index, manifest=None):
        manifest = manifest if manifest is not None else self._manifest
        row = manifest['nodes'][index]
        directory = self.root / f'public/node-{index}'
        config = setup.read_public(str(directory / 'run.json'), 16384)
        setup.validate_operator_start(config)
        expected = dict(schema='gg.protocol.operator-start.v1', owner_profile=row['owner'],
            native_profile=row['validator'], role='VALIDATOR', settings_path='settings.json',
            bootstrap_path='bootstrap.json', account_profiles=[row['account']], producer=False,
            mining=None, pools=[], relay=None, account_submissions=[], pool_work=None)
        if config != expected:
            raise ValueError('GG_LOCAL_TESTNET_START_PLAN_SCOPE_CHANGED')
        if setup.read_public(str(directory / 'bootstrap.json')) != self._bootstrap:
            raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
        own = self._invites[index]
        peers = [{'host':body['host'], 'port':body['p2p_port'],
                  'id':hashlib.sha256(bytes.fromhex(body['node_key'])).digest()[:20].hex()}
                 for body in sorted(self._invites, key=lambda value:value['validator_key'])
                 if body['node_key'] != own['node_key']]
        settings = setup.read_public(str(directory / 'settings.json'), 16384)
        expected_settings = dict(listen_host='127.0.0.1', p2p_port=row['p2p_port'],
                                 max_inbound=64, max_outbound=16, peers=peers)
        if settings != expected_settings or any(peer['host'] != '127.0.0.1' for peer in peers):
            raise ValueError('GG_LOCAL_TESTNET_LOOPBACK_TOPOLOGY_REQUIRED')
        return config, settings

    @staticmethod
    def _names(index):
        letter = chr(ord('A') + index)
        return dict(owner='LocalOwner' + letter, validator='LocalVote' + letter, account='LocalGov' + letter)

class LocalTestnetEngine(LocalTestnetTopology):
    def __init__(self, root: Path, tools: Path, observation_root: Path | None = None):
        super().__init__(Path(root).absolute())
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        # This catches an incorrectly initialized helper before it can touch
        # any remembered user profile outside the dedicated task root.
        for module in (owners, validators, accounts):
            if not Path(module.ROOT).absolute().is_relative_to(self.root):
                raise ValueError('GG_LOCAL_TESTNET_PROFILE_ROOT_OUTSIDE_OWNER')
        self.tools = Path(tools).absolute()
        native.TOOLS = self.tools
        native.BINARY = native._installed_binary(self.tools)
        self.observation_root = Path(observation_root) if observation_root is not None else None
        self.runtimes = [None] * COUNT
        self._publishers = [None] * COUNT
        self._observation_warnings = [''] * COUNT
        self._visualization_warnings = [''] * COUNT
        self._views = [{} for _ in range(COUNT)]
        self._sampled = [0.0] * COUNT
        self._last_visualization = -float('inf')
        self._manifest = None
        self._bootstrap = None
        self._invites = None
        self._state = 'NEW'
        self._error = ''
        self._lock = threading.RLock()
        self._probe_gate = threading.Lock()
        self._cancel = threading.Event()
        self._probe = None
        self._probe_deadline = None
        self._probe_running = False
        self._live = None
        self._live_running = False
        self._live_gate = threading.Lock()
        self._live_deadline = None
        self._client_session = None
        self._client_running = False
        self._host_epochs = {}
        self._recovery_session = None
        self._closed = False

    def _step(self, command, **args):
        self._check()
        runtime = ProtocolRuntime()
        try:
            return runtime.dispatch(command, args)
        finally:
            runtime.close()

    @staticmethod
    def _ports():
        reservations = []
        try:
            for _ in range(COUNT * 2):
                value = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                value.bind(('127.0.0.1', 0))
                reservations.append(value)
            return [value.getsockname()[1] for value in reservations]
        finally:
            for value in reservations:
                value.close()

    def _prepare_fresh(self):
        public = self.root / 'public'
        if public.exists():
            raise ValueError('GG_LOCAL_TESTNET_PREPARE_INCOMPLETE')
        public.mkdir(mode=0o700)
        path = lambda name: str(public / name)
        ports = self._ports()
        self._step('protocol.context_create', path=path('context.json'))
        nodes = []
        for index in range(COUNT):
            row = self._names(index)
            row.update(owner_port=ports[index*2], p2p_port=ports[index*2+1], plan=f'public/node-{index}/run.json')
            self._step('protocol.owner_create', profile=row['owner'], label='Local test node ' + chr(65+index),
                       host='127.0.0.1', port=row['owner_port'], allowed_cidr='127.0.0.0/8')
            self._step('protocol.validator_create', owner_profile=row['owner'], profile=row['validator'],
                       account_profile=row['account'], label='Local test validator ' + chr(65+index), p2p_port=row['p2p_port'])
            self._step('protocol.validator_invite_export', profile=row['validator'], path=path(f'validator-{index}.json'))
            self._step('protocol.initial_producer_export', owner_profile=row['owner'], profile=row['validator'],
                       context_path=path('context.json'), producer_slot=0, label='Local test producer ' + chr(65+index),
                       platform='windows' if os.name == 'nt' else 'linux', path=path(f'producer-{index}.json'))
            nodes.append(row)
        policy = json.loads((native.PROJECT_ROOT / 'support/dagoblin/protocol-testnet-policy.example.json').read_text(encoding='utf-8'))
        setup.write_public(path('policy.json'), policy)
        ceremony = _ceremony()
        invitations = [path(f'validator-{i}.json') for i in range(COUNT)]
        producers = [path(f'producer-{i}.json') for i in range(COUNT)]
        setup.write_public(path('genesis-spec.json'), ceremony.prepare_genesis(path('context.json'), invitations, producers, path('policy.json')))
        self._step('protocol.genesis_assemble', spec_path=path('genesis-spec.json'), path=path('pin.json'))
        for index, row in enumerate(nodes):
            self._step('protocol.genesis_endorse', owner_profile=row['owner'], profile=row['validator'],
                       pin_path=path('pin.json'), path=path(f'endorsement-{index}.json'))
        endorsements = [path(f'endorsement-{i}.json') for i in range(COUNT)]
        setup.write_public(path('bootstrap-spec.json'), ceremony.prepare_bootstrap(path('pin.json'), invitations, endorsements))
        self._step('protocol.bootstrap_assemble', spec_path=path('bootstrap-spec.json'), path=path('bootstrap.json'))
        self._step('protocol.bootstrap_review', path=path('bootstrap.json'))
        for index, row in enumerate(nodes):
            self._step('protocol.start_plan', owner_profile=row['owner'], profile=row['validator'],
                       bootstrap_path=path('bootstrap.json'), role='VALIDATOR', output_dir=path(f'node-{index}'))
        pin = setup.read_public(path('pin.json'))
        manifest = dict(schema=SCHEMA, environment='TESTNET', nodes=nodes, files=self._inventory(),
                        genesis_hash=pin['genesis_hash'], chain_id=pin['genesis']['chain_id'])
        setup.write_public(str(self.manifest_path), manifest)
        return self._load()

    def prepare(self):
        with self._lock:
            if self._closed:
                raise ValueError('GG_LOCAL_TESTNET_CLOSED')
            native._validate_binary_at(self.tools, native._installed_binary(self.tools))
            if self.manifest_path.exists():
                self._load()
            else:
                self._prepare_fresh()
            if not self._live_running and (self.root/'live-workload.json').exists():
                old = self._read_live()
                self._live = dict(old, current_revalidated=False)
            self._state = 'PREPARED' if not any(self.runtimes) else self._state
        return self.status()

    def start(self):
        if self._state == 'STOP_PENDING' and any(self.runtimes):
            raise ValueError('GG_LOCAL_TESTNET_STOP_PENDING')
        self._cancel.clear()
        self.prepare()
        with self._lock:
            self._check()
            self._state = 'STARTING'
            if self._probe is not None:
                self._probe = dict(self._probe, current_revalidated=False)
            try:
                for index in range(COUNT):
                    self._check()
                    if self.runtimes[index] is not None:
                        continue
                    self._validate_node_plan(index)
                    runtime = ProtocolRuntime()
                    self.runtimes[index] = runtime
                    runtime.dispatch('protocol.run', {'path': str(self.root / self._manifest['nodes'][index]['plan'])})
                    self._publishers[index] = Publisher(root=self.observation_root)
            except BaseException as error:
                self._error = _code(error)
                self.request_stop()
                self._state = 'STOP_PENDING'
                raise
        return self.status()

    def _sample(self, index, runtime):
        # Snapshot's lock order is drain -> view -> owner. Never wait for a
        # producer/native proof while the RPC thread is answering status.
        owner = getattr(runtime, 'owner', None)
        locks = [getattr(runtime, name, None) for name in ('_drain_lock','_view_lock')]
        if owner is not None:
            locks.append(getattr(owner, '_lock', None))
        acquired = []
        try:
            for lock in locks:
                if lock is not None:
                    if not lock.acquire(blocking=False):
                        return
                    acquired.append(lock)
            try:
                self._views[index] = runtime.snapshot()
                self._sampled[index] = time.monotonic()
            except (ValueError, OSError, RuntimeError) as error:
                self._error = _code(error)
        finally:
            for lock in reversed(acquired):
                lock.release()

    def status(self):
        probing = self._probe_running
        busy = self._probe_gate.locked()
        rows = []
        visualizations = []
        for index, runtime in enumerate(tuple(self.runtimes)):
            if runtime is not None and (not busy or (self._live_running or getattr(self, '_client_running', False)) and not probing):
                self._sample(index, runtime)
            view = deepcopy(self._views[index])
            age=max(0,time.monotonic()-self._sampled[index]) if self._sampled[index] else None
            fresh = runtime is not None and age is not None and age <= 5
            process_ready=bool(fresh and view.get('node_ready'))
            clock = view.get('certificate_time_ns')
            clock_current = bool(fresh and type(clock) is str and clock.isdigit()
                and abs(time.time_ns()-int(clock)) <= 4_000_000_000)
            if not fresh:
                view.update(connection_state='UNOBSERVED',node_ready=False,consensus_signing=False)
                if isinstance(view.get('lan'), dict):
                    view['lan'].update(connection_state='UNOBSERVED', authenticated_peers=[])
            if not clock_current:
                view.update(node_ready=False,consensus_signing=False)
            manifest = self._manifest or {}
            network = view.get('protocol_network')
            if (isinstance(network,dict) and network.get('mode') == 'LOCAL_ACCEPTANCE'
                    and view.get('genesis_hash') == manifest.get('genesis_hash')
                    and view.get('chain_id') == manifest.get('chain_id')):
                network['local_testnet'] = dict(schema=TESTNET_VISUAL_SCHEMA,
                    topology_hash=hashlib.sha256(owners.pack(manifest)).hexdigest(),
                    genesis_hash=manifest['genesis_hash'],node_index=index,
                    validator_count=COUNT,physical_hosts=1)
            live = getattr(self, '_live', None) or {}
            if live.get('current_revalidated') and view.get('genesis_hash') == (self._manifest or {}).get('genesis_hash'):
                height = view.get('certificate_height')
                events = []
                for receipt in live.get('receipts', [])[-16:]:
                    if (receipt.get('receipt_outcome') == 'APPLIED' and type(height) is int
                            and height >= receipt['certificate_height']):
                        events.append(dict(kind='PAYMENT_APPLIED', ts=receipt['verified_at'],
                            message=f"{format_address(receipt['sender_address'])} → {format_address(receipt['recipient_address'])} · "
                                    f"{receipt['amount_atomic']} testenheter · APPLIED · certifikat {receipt['certificate_height']}"))
                view['events'] = (list(reversed(events)) + list(view.get('events', [])))[:32]
            publisher = self._publishers[index]
            if publisher is not None and fresh and clock_current:
                try:
                    publisher.publish(view)
                except PermissionError:
                    # Windows can temporarily retain a desktop reader's file
                    # handle. Observation sharing cannot stop owned signing.
                    self._observation_warnings[index] = 'GG_LOCAL_TESTNET_OBSERVATION_BUSY'
                else:
                    self._observation_warnings[index] = ''
                if (isinstance(view.get('block_graph'),dict) and view.get('state_root')
                        and type(view.get('certificate_height')) is int
                        and view['certificate_height'] > 0
                        and isinstance((view.get('protocol_network') or {}).get('local_testnet'),dict)):
                    visualizations.append((index,view))
            network = view.get('protocol_network') or {}
            startup=self._startup_view(network.get('recovery_startup'),fresh)
            node=getattr(runtime,'node',None) if runtime is not None else None
            failure=recovery_failure(node) if node is not None and hasattr(node,'_node') else None
            if failure is not None:
                startup=startup or dict(phase='UNAVAILABLE',observation_current=fresh)
                startup['failure']=failure
            rows.append(dict(label='Node ' + chr(65+index), state='STOPPED' if runtime is None else view.get('state','STOPPED'),
                ready=bool(fresh and view.get('node_ready')), consensus_signing=bool(fresh and view.get('consensus_signing')),
                process_ready=process_ready,
                connected=bool(fresh and view.get('connection_state') == 'CONNECTED'),
                certificate_height=view.get('certificate_height') if fresh and clock_current else None,
                historical_certificate_height=view.get('certificate_height') if not (fresh and clock_current) else None,
                certified_blocks=view.get('certified_blocks') if fresh else None,
                certified_transactions=view.get('certified_transactions') if fresh else None, last_error=network.get('last_error',''),
                observation_warning=self._observation_warnings[index],
                visualization_warning=self._visualization_warnings[index],
                startup=startup,
                operator_start=network.get('operator_start'),clock_current=clock_current,
                certificate_time_ns=clock if fresh else None,
                certified_time_ns=view.get('certified_time_ns') if fresh else None,
                observation_age_s=round(age,3) if age is not None else None))
        if visualizations and time.monotonic()-self._last_visualization >= 1:
            index, view = min(visualizations,key=lambda row:(0 if row[0] == 2 else 1,row[0]))
            try:
                retain_testnet_visualization(self.root, view)
            except (OSError,ValueError):
                self._observation_warnings[index] = 'GG_LOCAL_TESTNET_VISUAL_HISTORY_UNAVAILABLE'
            else:
                self._last_visualization = time.monotonic()
        if self._state in ('STARTING','RUNNING','DEGRADED','WAITING_FOR_QUORUM'):
            healthy = sum(bool(r['ready'] and r['connected'] and r['certificate_height'] and r['clock_current']) for r in rows)
            self._state = ('RUNNING' if healthy == COUNT else 'DEGRADED' if healthy >= 3
                           else 'WAITING_FOR_QUORUM' if any(r['certificate_height'] for r in rows) else 'STARTING')
        manifest = self._manifest or {}
        from backend.gg_local_testnet import payment_capability_slice
        payment_capabilities = payment_capability_slice(self)
        return dict(managed_host=self._managed_host(),client_payments=payment_capabilities, recipient_check=deepcopy(getattr(self,'_recipient_check',None)), payment_resolution=deepcopy(getattr(self, '_payment_resolution', None)), schema='gg.local-testnet.worker.v1', state=self._state, engine='DAGOBLIN_V7_COMETBFT',
            environment='TESTNET', host='127.0.0.1', validators=COUNT, physical_hosts=1, nodes=rows,
            online=sum(r['ready'] for r in rows), certified=sum(bool(r['ready'] and r['certificate_height']) for r in rows),
            clock_sync_pending=bool(sum(r['process_ready'] for r in rows)>=3 and any(not r['clock_current'] for r in rows if r['process_ready'])),
            chain_id=manifest.get('chain_id'), genesis_hash=manifest.get('genesis_hash'),
            current_certificate_is_liveness=False, probing=probing, probe=deepcopy(self._probe),
            live_workload=self._live_view(), last_error=self._error,
            client_session=self._client_session.snapshot() if getattr(self, '_client_session', None) is not None else None,
            account_recovery=self._recovery_session.snapshot() if getattr(self, '_recovery_session', None) is not None else None)

    def _recoveries(self):
        if getattr(self, '_recovery_session', None) is None:
            from backend.gg_testnet_recovery import RecoverySession
            self._recovery_session = RecoverySession(self.root, self._check)
        return self._recovery_session

    def recovery_cancel(self,index,journal_sha256,request_name,max_fee_atomic='1000000',timeout_seconds=45):
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running=True
        try:
            runtime=self._client_runtime(index)
            profile=self._manifest['nodes'][index]['account']
            return self._recoveries().cancel_pending(runtime,index,profile,journal_sha256=journal_sha256,
                request_name=request_name,max_fee_atomic=max_fee_atomic,timeout_seconds=timeout_seconds)
        finally:
            self._client_running=False
            self._probe_gate.release()

    def recovery_register(self,index,cancel_request_name,request_name,producer_slot=1,
            max_fee_atomic='1000000',timeout_seconds=45):
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running=True
        try:
            runtime=self._client_runtime(index)
            profile=self._manifest['nodes'][index]['account']
            return self._recoveries().register_slot(runtime,index,profile,cancel_request_name=cancel_request_name,
                producer_slot=producer_slot,request_name=request_name,max_fee_atomic=max_fee_atomic,
                timeout_seconds=timeout_seconds)
        finally:
            self._client_running=False
            self._probe_gate.release()

    def _clients(self):
        if getattr(self, '_client_session', None) is None:
            from backend.gg_testnet_client_session import ClientSession
            self._client_session = ClientSession(self.root, self._check)
        return self._client_session

    def _client_runtime(self, index, *, require_ready=True):
        self._check()
        if type(index) is not int or not 0 <= index < COUNT:
            raise ValueError('GG_LOCAL_TESTNET_NODE_INDEX')
        runtime = self.runtimes[index]
        if runtime is None or runtime.node is None or require_ready and not runtime.node.process_ready():
            raise ValueError('GG_LOCAL_TESTNET_NOT_READY')
        return runtime

    def _host_source(self, index, runtime):
        from backend import gg_local_testnet as control, gg_protocol_host as host
        node=runtime.node;owner=runtime.owner
        if (node is None or owner is None or node.owner is not owner or owner._closed or owner._failed
                or owner._db is None or owner._lease is None or node.profile._closed or node.profile._failed
                or node.profile._db is None or node.profile._lease is None or node._lease is None
                or self._manifest is None or node.anchor['genesis_hash'] != self._manifest['genesis_hash']):
            raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
        helper=control.read_json(self.root/'owner.json',8192)
        if helper.get('pid') != os.getpid():
            raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
        binding=host._binding(runtime,node,owner)
        with self._lock:
            previous=self._host_epochs.get(index)
            if previous is None or not host._same_binding(previous[0],binding):
                previous=(binding,secrets.token_hex(16));self._host_epochs[index]=previous
        source=dict(root=str(self.root),generation=control.generation(self.root),owner_instance=helper['instance'],
            genesis_hash=self._manifest['genesis_hash'],topology_hash=hashlib.sha256(owners.pack(self._manifest)).hexdigest(),
            index=index,owner_profile=owner.name,owner_key=owner.descriptor()['public_keys'][0],
            native_profile=node.profile.name,node_key=node.node_key,source_epoch=previous[1])
        control._host_parameters(index,'protocol.host_clients',{},source)
        return source

    def _managed_host(self):
        """Bounded observation of Node C; only client_host can bind authority."""
        from backend.gg_local_testnet import HOST_MAX_BYTES
        index=2
        try:
            runtime=self._client_runtime(index,require_ready=False)
            source=self._host_source(index,runtime);node=runtime.node
            view=self._views[index];network=view.get('protocol_network') or {}
            clock=view.get('certificate_time_ns');contact=view.get('network_contact_at')
            current=(0 <= time.monotonic()-self._sampled[index] <= 5
                and type(clock) is str and clock.isdigit() and abs(time.time_ns()-int(clock)) <= 4_000_000_000
                and type(contact) in (int,float) and 0 <= time.time()-contact <= 5
                and view.get('node_ready') is True and view.get('connection_state') == 'CONNECTED'
                and runtime._verified_node is node and runtime._verified_epoch is node._node and node.process_ready())
            snapshot={key:deepcopy(view[key]) for key in ('schema','state','genesis_hash','chain_id','environment',
                'node_key','state_root','certificate_height','certified_time_ns','certificate_time_ns','network_contact_at',
                'node_ready','connection_state') if key in view}
            connection_generation=int(hashlib.sha256(owners.pack(source)).hexdigest()[:13],16)
            snapshot.update(genesis_hash=source['genesis_hash'],node_key=source['node_key'],
                node_ready=bool(current),connection_state='CONNECTED' if current else 'UNOBSERVED')
            if not current:
                snapshot.update(state='UNOBSERVED',state_root=None,certificate_height=None,network_contact_at=None)
            snapshot['protocol_network']={key:deepcopy(network[key]) for key in ('node_role','source_profile',
                'native_profile','worker_active','last_error','proof_relay','operator_start','resources') if key in network}
            snapshot['protocol_network'].update(active=bool(runtime.active),node_role=node.role,
                source_profile=source['owner_profile'],native_profile=source['native_profile'],
                managed_local_testnet=True,connection_generation=connection_generation)
            value=dict(managed_local_testnet=True,observation_only=True,index=index,source=source,
                source_generation=connection_generation,snapshot=snapshot)
            if len(owners.pack(value)) > HOST_MAX_BYTES:
                raise ValueError('GG_LOCAL_TESTNET_HOST_OUTPUT_LIMIT')
            return value
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            return None

    def client_host(self,index,host_command,args,source):
        from backend import gg_local_testnet as control
        values=control._host_parameters(index,host_command,args,source)
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running=True
        try:
            runtime=self._client_runtime(index,require_ready=False)
            with runtime._control:
                if values['source'] != self._host_source(index,runtime):
                    raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
                self._check()
                result=control.public(runtime.dispatch(host_command,values['args']))
                if len(owners.pack(result)) > control.HOST_RESULT_MAX_BYTES:
                    raise ValueError('GG_LOCAL_TESTNET_HOST_OUTPUT_LIMIT')
                return result
        finally:
            self._client_running=False
            self._probe_gate.release()

    def _wait_client_work(self, runtime, check):
        from backend.gg_protocol_work_window import assess_work_window
        while True:
            check()
            # certified_state authenticates this exact packet with the native
            # SDK. Extra headroom is local test scheduling, not a wire rule.
            packet = runtime.node.certified_state()
            window = assess_work_window(packet, runtime.node.anchor, now_ns=time.time_ns(),
                headroom_blocks=4, min_epoch_headroom_ns=1_000_000_000,
                max_certificate_age_ns=4_000_000_000)
            if window['ready']:
                return
            self._cancel.wait(.1)

    def client_relay_start(self, index, peer_key, port, *, accept_operations=False,accept_accounts=True,producer_slot=0):
        if type(accept_operations) is not bool or type(accept_accounts) is not bool:
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_RELAY_ARGUMENTS')
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running = True
        try:
            runtime = self._client_runtime(index)
            return self._clients().start_relay(runtime, index, peer_key, port,
                accept_operations=accept_operations,accept_accounts=accept_accounts,producer_slot=producer_slot)
        finally:
            self._client_running = False
            self._probe_gate.release()

    def client_payment(self, payment):
        from backend.gg_local_testnet import validate_worker_payment, PaymentNotReadyError
        from backend import gg_financial_protocol as protocol
        from backend.gg_account_address import parse_address
        started = time.monotonic()
        captured = deepcopy(payment)
        operation_deadline = started + 45
        preflight_deadline = min(operation_deadline, started + 8)
        validate_worker_payment(self, captured, identity_only=True)
        runtime = self._client_runtime(captured['index'], require_ready=False)
        node, owner = runtime.node, runtime.owner
        epoch = node._node
        node_key, anchor = node.node_key, node.anchor
        anchor_content = deepcopy(anchor)
        owner_keys = tuple(owner.descriptor()['public_keys'])
        account = runtime.accounts.get(captured['profile'])

        def source_check():
            self._check()
            if time.monotonic() >= operation_deadline:
                raise ValueError('GG_TESTNET_CLIENT_TIMEOUT')
            if (self._client_runtime(captured['index'], require_ready=False) is not runtime
                    or runtime.node is not node or node._node is not epoch or runtime.owner is not owner
                    or runtime.accounts.get(captured['profile']) is not account
                    or node.node_key != node_key or node.anchor is not anchor or node.anchor != anchor_content
                    or tuple(owner.descriptor()['public_keys']) != owner_keys):
                raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')

        def preflight_check():
            source_check()
            if time.monotonic() >= preflight_deadline:
                raise ValueError('GG_LOCAL_TESTNET_PAYMENT_READINESS_TIMEOUT')

        def pre_sign_check():
            source_check()
            validate_worker_payment(self, captured, identity_only=True)
            source_check()

        while True:
            preflight_check()
            try:
                values = validate_worker_payment(self, captured)
            except PaymentNotReadyError:
                # Only a positively identified unsigned readiness gap may wait.
                # Identity changes and all other failures leave this one attempt.
                preflight_check()
                self._cancel.wait(min(.1, max(0, preflight_deadline-time.monotonic())))
                continue
            preflight_check()
            break
        # The helper has its own data namespace. Quote from the exact owned
        # runtime anchor already fenced above, not the GUI's default root.
        pin = protocol.validate_pin(anchor_content)
        if (pin['genesis_hash'] != captured['genesis_hash']
                or pin['genesis']['protocol']['environment'] != 'TESTNET'):
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
        nonce = protocol.economy._number(captured['nonce'], 2**64-1)
        max_fee = protocol.quote_payment(pin['genesis'], pin['genesis_hash'],
            parse_address(captured['sender']), parse_address(captured['recipient']),
            captured['amount_atomic'], nonce)['max_fee_atomic']
        values.update(expected_nonce=captured['nonce'],
            max_fee_atomic=max_fee,
            operation_deadline=operation_deadline, pre_sign_check=pre_sign_check)
        preflight_check()
        result = self.client_transfer(**values)
        self._remember_payment_resolution(captured, result)
        return result

    def client_recipient_check(self,index,recipient):
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running=True
        self._recipient_check=None
        try:
            from backend.gg_local_testnet import generation,read_json
            captured=generation(self.root)
            try:
                runtime=self._client_runtime(index)
                result=runtime.dispatch('protocol.recipient_check',{'address':recipient})
            except (OSError,ValueError,KeyError,TypeError,HTTPException) as error:
                result=dict(address=recipient,state='UNVERIFIABLE',exists=None,verified_at=time.time(),
                    expires_at=time.time()+15,genesis_hash=self._manifest['genesis_hash'],error=_code(error))
            if generation(self.root)!=captured:
                return {'state':'UNVERIFIABLE','error':'GG_PROTOCOL_RECIPIENT_SOURCE_CHANGED'}
            result.update(index=index,generation=captured,
                owner_instance=read_json(self.root/'owner.json',8192)['instance'])
            self._recipient_check=result
            return deepcopy(result)
        finally:
            self._client_running=False
            self._probe_gate.release()

    def client_payment_resolve(self, resolution):
        from backend.gg_local_testnet import validate_worker_payment_resolution_context, resolution_digest
        runtime = validate_worker_payment_resolution_context(self, resolution)
        payment = resolution['payment']
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running = True
        try:
            result = self._clients().transfer(runtime, payment['index'], payment['profile'], payment['recipient'],
                int(payment['amount_atomic']), payment['request_name'], self._wait_client_work,
                timeout_seconds=45, producer_slot=payment['producer_slot'], existing_only=True)
            self._remember_payment_resolution(payment, result, resolution_digest(resolution))
            return result
        finally:
            self._client_running = False
            self._probe_gate.release()

    def _remember_payment_resolution(self, payment, result, resolution_sha256=None):
        from backend.gg_local_testnet import read_json
        if (result.get('state') != 'APPLIED' or result.get('receipt_outcome') != 'APPLIED'
                or type(result.get('certificate_height')) is not int or result['certificate_height'] <= 0
                or any((result.get('payload') or {}).get(name) != payment[name]
                       for name in ('sender','recipient','amount_atomic','genesis_hash'))):
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_RECEIPT_REQUIRED')
        owner = read_json(self.root/'owner.json',8192)
        if owner.get('pid') != os.getpid():
            raise ValueError('GG_LOCAL_TESTNET_PAYMENT_OWNER_CHANGED')
        self._payment_resolution = dict(state='APPLIED',receipt_outcome='APPLIED',
            request_name=payment['request_name'],certificate_height=result['certificate_height'],
            payload={name:payment[name] for name in ('sender','recipient','amount_atomic','genesis_hash')},
            owner_instance=owner['instance'],resolution_sha256=resolution_sha256)

    def client_transfer(self, index, recipient, amount_atomic, request_name, timeout_seconds=45, producer_slot=0,
            *, expected_nonce=None, max_fee_atomic=None, operation_deadline=None, pre_sign_check=None):
        if type(producer_slot) is not int or producer_slot not in (0,1):
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_PRODUCER_SLOT')
        if (type(amount_atomic) is not str or re.fullmatch(r'[1-9][0-9]{0,6}', amount_atomic) is None
                or int(amount_atomic) > 1_000_000):
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_TRANSFER_ARGUMENTS')
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running = True
        try:
            runtime = self._client_runtime(index)
            profile = self._manifest['nodes'][index]['account']
            review_bounds = {}
            if expected_nonce is not None or max_fee_atomic is not None:
                review_bounds = dict(expected_nonce=expected_nonce,max_fee_atomic=max_fee_atomic)
            if operation_deadline is not None:
                review_bounds['operation_deadline'] = operation_deadline
            if pre_sign_check is not None:
                review_bounds['pre_sign_check'] = pre_sign_check
            return self._clients().transfer(runtime, index, profile, recipient, int(amount_atomic),
                request_name, self._wait_client_work, timeout_seconds=timeout_seconds,producer_slot=producer_slot,
                **review_bounds)
        finally:
            self._client_running = False
            self._probe_gate.release()

    def client_mine_start(self, index, duration_seconds=90,producer_slot=0):
        if type(duration_seconds) is not int or not 1 <= duration_seconds <= 120:
            raise ValueError('GG_LOCAL_TESTNET_CLIENT_WORK_DURATION')
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        try:
            runtime = self._client_runtime(index)
            return runtime.dispatch('protocol.mine_start', {'producer_slot':producer_slot,
                'duration_seconds':duration_seconds})
        finally:
            self._probe_gate.release()

    def client_work_renew(self,index,mode,producer_slot,expected_core,generation,owner_instance,review_id=None,attempts=None):
        """Explicit one-wrapper recovery of one exact existing EMPTY core."""
        from backend import gg_local_testnet as control
        target=control._work_renew_payload(dict(control._work_renew_parameters(index,mode,producer_slot,expected_core,
            review_id=review_id,attempts=attempts),generation=generation,owner_instance=owner_instance))
        if not self._probe_gate.acquire(blocking=False):raise ValueError('GG_LOCAL_TESTNET_OPERATION_BUSY')
        self._client_running=True
        try:
            runtime=self._client_runtime(index);node=runtime.node;epoch=node._node;owner=runtime.owner
            deadline=time.monotonic()+15
            def check():
                self._check();helper=control.read_json(self.root/'owner.json',8192)
                if (time.monotonic()>=deadline or control.generation(self.root)!=generation
                        or helper.get('pid')!=os.getpid() or helper.get('instance')!=owner_instance
                        or self.runtimes[index] is not runtime or runtime.node is not node or node._node is not epoch
                        or runtime.owner is not owner):raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_SOURCE_CHANGED')
            with runtime._producer_work_scope(node,check,cancel=self._cancel):
                check()
                if mode!='cancel':
                    if ((runtime._relay_policy or {}).get('accept_accounts') or runtime._mine_thread is not None and runtime._mine_thread.is_alive()):
                        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_QUEUE_ACTIVE')
                    key=owner.descriptor()['public_keys'][producer_slot+1]
                    row=owner._db.execute('SELECT producer,sequence,core FROM protocol_cores WHERE identifier=?',(expected_core,)).fetchone()
                    if row is None or type(row[2]) is not bytes:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_TARGET')
                    core=decode_core(row[2],node.anchor,authenticate_accounts=True,check=check);body=core['body']
                    if (core_id(core)!=expected_core or row[0]!=key or body['producer_key']!=key
                            or int(body['sequence'])!=row[1] or body['payments']!=[]):
                        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_TARGET')
                if mode=='review':
                    result=runtime.dispatch('protocol.work_renew_review',{'producer_slot':producer_slot})
                    if (result.get('core_id')!=expected_core or result.get('payment_count')!=0
                            or result.get('producer_slot')!=producer_slot or result.get('sequence')!=body['sequence']):
                        if type(result.get('review_id')) is str:
                            runtime.dispatch('protocol.work_renew_cancel',{'review_id':result['review_id']})
                        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_TARGET')
                else:
                    request=runtime._work_renew_reviews.get(review_id)
                    if request is None:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
                    candidate,review,slot=request;summary=review.summary()
                    if (slot!=producer_slot or summary.get('core_id')!=expected_core or summary.get('payment_count')!=0
                            or candidate.profile is not owner or candidate.node is not node
                            or review._profile is not owner or review._node is not node or review._epoch is not epoch):
                        raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_TARGET')
                    result=runtime.dispatch('protocol.work_renew_cancel',{'review_id':review_id}) if mode=='cancel' else runtime.dispatch(
                        'protocol.work_renew_confirm',{'review_id':review_id,'attempts':attempts})
                    if result.get('core_id',expected_core)!=expected_core:raise ValueError('GG_LOCAL_TESTNET_WORK_RENEW_TARGET')
                check()
                result=control.public(dict(result,core_id=expected_core,**{name:target[name] for name in
                    ('mode','index','producer_slot','expected_core','generation','owner_instance')}))
                if len(owners.pack(result))>control.HOST_RESULT_MAX_BYTES:raise ValueError('GG_LOCAL_TESTNET_HOST_OUTPUT_LIMIT')
                return result
        finally:
            self._client_running=False;self._probe_gate.release()

    @staticmethod
    def _startup_view(value,fresh):
        if (type(value) is not dict or type(value.get('phase')) is not str
                or value['phase'] not in RECOVERY_PHASES):return None
        result=dict(phase=value['phase'],observation_current=bool(fresh),basis='LOCAL_OWNED_NATIVE_PIPE_REPORT')
        for name in ('work_done','processed_height','verified_through'):
            item=value.get(name)
            if (type(item) is str and item.isascii() and item.isdigit() and len(item)<=19
                    and (item=='0' or not item.startswith('0')) and int(item)<=2**63-1):result[name]=item
            elif item is None:result[name]=None
        error=value.get('last_error')
        if error=='':result['last_error']=''
        elif (type(error) is str and error.startswith('GG_') and len(error)<=128
                and all('A'<=char<='Z' or '0'<=char<='9' or char=='_' for char in error)):
            result['last_error']=error
        return result

    def request_stop(self):
        self._cancel.set()
        self._state = 'STOP_PENDING'
        for runtime in tuple(self.runtimes):
            if runtime is not None:
                runtime.request_stop()

    def stop(self):
        self.request_stop()
        if not self._live_gate.acquire(timeout=8):
            self._error = 'GG_LOCAL_TESTNET_LIVE_STOP_PENDING'
            return self.status()
        if not self._probe_gate.acquire(timeout=8):
            self._live_gate.release()
            self._error = 'GG_LOCAL_TESTNET_PROBE_STOP_PENDING'
            return self.status()
        try:
            for index, runtime in enumerate(tuple(self.runtimes)):
                if runtime is None:
                    continue
                try:
                    runtime.close()
                except (ValueError, OSError, RuntimeError) as error:
                    self._error = _code(error)
                    continue
                self.runtimes[index] = None
                publisher = self._publishers[index]
                if publisher is not None:
                    publisher.close()
                    self._publishers[index] = None
            self._state = 'STOP_PENDING' if any(self.runtimes) else 'STOPPED'
            return self.status()
        finally:
            self._probe_gate.release()
            self._live_gate.release()

    def stop_node(self, index):
        if type(index) is not int or not 0 <= index < COUNT:
            raise ValueError('GG_LOCAL_TESTNET_NODE_INDEX')
        runtime = self.runtimes[index]
        if runtime is not None:
            runtime.request_stop()
            runtime.close()
            self.runtimes[index] = None
            if self._publishers[index] is not None:
                self._publishers[index].close()
                self._publishers[index] = None
        return self.status()

    def resume_node(self, index):
        if type(index) is not int or not 0 <= index < COUNT:
            raise ValueError('GG_LOCAL_TESTNET_NODE_INDEX')
        if self._cancel.is_set():
            raise ValueError('GG_LOCAL_TESTNET_STOP_REQUESTED')
        self.prepare()
        if self.runtimes[index] is None:
            self._validate_node_plan(index)
            runtime = ProtocolRuntime()
            self.runtimes[index] = runtime
            runtime.dispatch('protocol.run', {'path': str(self.root / self._manifest['nodes'][index]['plan'])})
            self._publishers[index] = Publisher(root=self.observation_root)
        self._state = 'STARTING'
        return self.status()

    def _check(self):
        if self._cancel.is_set():
            raise ValueError('GG_LOCAL_TESTNET_CANCELLED')
        if self._probe_deadline is not None and time.monotonic() >= self._probe_deadline:
            raise ValueError('GG_LOCAL_TESTNET_TRANSFER_TIMEOUT')
        if self._live_deadline is not None and time.monotonic() >= self._live_deadline:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_TIME_BUDGET')

    def _live_view(self):
        value = deepcopy(getattr(self, '_live', None))
        if value is None:
            return None
        receipts = value.pop('receipts', [])
        value['latest_receipts'] = receipts[-16:]
        inflight = value.pop('inflight', None)
        value['recoverable']=bool(value.get('state')=='INCOMPLETE' and isinstance(inflight,dict)
            and inflight.get('index')==value.get('completed')
            and all(type(inflight.get(key))is str and len(inflight[key])==64
                    and all(char in '0123456789abcdef' for char in inflight[key])
                    for key in ('block','signed_document_hash','transaction_id'))
            and type(inflight.get('account_batch_number'))is str and inflight['account_batch_number'].isdigit()
            and int(inflight['account_batch_number'])>0)
        if isinstance(inflight,dict) and isinstance(inflight.get('diagnostic'),dict):
            value['diagnostic'] = deepcopy(inflight['diagnostic'])
        return value

    def _read_live(self):
        value = setup.read_public(str(self.root/'live-workload.json'), 256*1024)
        if (value.get('schema') != LIVE_SCHEMA or value.get('genesis_hash') != self._manifest['genesis_hash']
                or type(value.get('requested')) is not int or not 1 <= value['requested'] <= 100
                or type(value.get('interval_seconds')) is not int or not 1 <= value['interval_seconds'] <= 30
                or value.get('amount_atomic') != str(AMOUNT) or type(value.get('completed')) is not int
                or not 0 <= value['completed'] <= value['requested']
                or not isinstance(value.get('receipts'), list) or len(value['receipts']) != value['completed']
                or value.get('state') not in ('RUNNING','COMPLETE','INCOMPLETE','CANCELLED')):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        if 'job_id' in value or 'previous_journal_sha256' in value:
            previous = value.get('previous_journal_sha256')
            if (not self._live_digest(previous) or value.get('job_id') != self._new_live_identity(
                    value['requested'], value['interval_seconds'], previous)):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        if value.get('submission_policy','ONCE') != 'ONCE':
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        return value

    @staticmethod
    def _live_digest(value):
        return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)

    @staticmethod
    def _new_live_identity(count, interval_seconds, journal_sha256):
        return hashlib.sha256(owners.pack(dict(previous_journal_sha256=journal_sha256,
            requested=count, interval_seconds=interval_seconds))).hexdigest()

    def _archive_live(self, old, journal_sha256):
        """Preserve exact predecessor bytes once; never prune to admit work."""
        raw = owners.pack(old)
        if hashlib.sha256(raw).hexdigest() != journal_sha256:
            raise ValueError('GG_LOCAL_TESTNET_NEW_LIVE_TARGET_CHANGED')
        archive = self.root / ('live-workload-'+journal_sha256+'.json')
        paths = []
        for path in self.root.glob('live-workload-*.json'):
            paths.append(path)
            if len(paths) > LIVE_ARCHIVE_LIMIT:
                raise ValueError('GG_LOCAL_TESTNET_LIVE_ARCHIVE_LIMIT')
        total = 0
        for path in paths:
            name = path.name[len('live-workload-'):-len('.json')]
            if (not self._live_digest(name) or is_link(path) or not path.is_file()
                    or path.stat().st_nlink != 1 or not 0 < path.stat().st_size <= 256*1024):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_ARCHIVE_INVALID')
            total += path.stat().st_size
        existing = archive.exists()
        if (len(paths) > LIVE_ARCHIVE_LIMIT or total > LIVE_ARCHIVE_BYTES
                or not existing and (len(paths) >= LIVE_ARCHIVE_LIMIT or total+len(raw) > LIVE_ARCHIVE_BYTES)):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ARCHIVE_LIMIT')
        if existing:
            if owners.pack(setup.read_public(str(archive),256*1024)) != raw:
                raise ValueError('GG_LOCAL_TESTNET_LIVE_ARCHIVE_CHANGED')
        else:
            setup.write_public(str(archive), old)
        return archive

    def _write_live(self, value):
        target, temporary = self.root/'live-workload.json', self.root/'.live-writing.json'
        if temporary.exists():
            raise ValueError('GG_LOCAL_TESTNET_LIVE_WRITE_INCOMPLETE')
        setup.write_public(str(temporary), value)
        try:
            atomic_replace(temporary, target)
            sync_directory(self.root)
        finally:
            temporary.unlink(missing_ok=True)
        self._live = deepcopy(value)

    def _live_ready(self):
        self._check()
        view = self.status()
        healthy = sum(bool(row['process_ready'] and row['connected'] and
            (row['certificate_height'] or row['historical_certificate_height'])) for row in view['nodes'])
        if (view['state'] not in ('STARTING','RUNNING','DEGRADED') or healthy < 3
                or any(self.runtimes[index] is None for index in (2,3))):
            raise ValueError('GG_LOCAL_TESTNET_NOT_READY')

    def _wait_live_clock(self,runtime,record,*,floor=0):
        from backend.gg_protocol_work_window import assess_work_window
        end=min(self._live_deadline,time.monotonic()+60)
        while time.monotonic()<end:
            self._check()
            packet=runtime.node.certified_state()
            window=assess_work_window(packet,runtime.node.anchor,now_ns=time.time_ns(),
                headroom_blocks=4,min_epoch_headroom_ns=1_000_000_000,
                max_certificate_age_ns=4_000_000_000)
            if window['ready'] and window['certificate_height']>floor:
                return
            record=dict(record,phase='WAITING_FOR_FRESH_CERTIFICATE')
            self._write_live(record)
            self._cancel.wait(.25)
        raise ValueError('GG_LOCAL_TESTNET_FRESH_CLOCK_TIMEOUT')

    def _live_original(self, runtime, profile, sender, recipient, record):
        raw = runtime.accounts[profile].original(record['account_batch_number'])
        payments = wire.decode_payment_document(raw, runtime.node.anchor)
        if len(payments) != 1:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ORIGINAL_MISMATCH')
        body = payments[0]['body']
        digest = hashlib.sha256(raw).hexdigest()
        transaction = wire.intent_id(owners.pack(payments[0]))
        if (body['sender'] != sender or body['recipient'] != recipient or body['amount_atomic'] != str(AMOUNT)
                or int(body['nonce']) != record['before_nonce']
                or record.get('sender_address') != sender or record.get('recipient_address') != recipient
                or record.get('amount_atomic') != str(AMOUNT)
                or record.get('signed_document_hash', digest) != digest
                or record.get('transaction_id', transaction) != transaction):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ORIGINAL_MISMATCH')
        return payments, digest, transaction

    def _live_transfer(self, record, index):
        runtime = self.runtimes[2]
        profile = self._manifest['nodes'][2]['account']
        sender = runtime.accounts[profile].public_address()
        recipient = self.runtimes[3].accounts[self._manifest['nodes'][3]['account']].public_address()
        # Keep the ordinary review's nonce/balance context stable until its
        # durable signature is committed. The observer otherwise remembers
        # newer epoch-credit proofs between these two explicit dispatches.
        # Match dispatch's lock order: control -> account, never the inverse.
        with runtime._control, runtime.accounts[profile]._lock:
            before_sender, before_recipient = self._account_proof(runtime,sender), self._account_proof(runtime,recipient)
            job = record.get('job_id')
            if job is not None and not self._live_digest(job):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
            intent = self.root/(f'live-{job}-payment-{index:03d}.json' if job else f'live-payment-{index:03d}.json')
            item = dict(index=index, sender_address=sender, recipient_address=recipient, amount_atomic=str(AMOUNT),
                        before_nonce=before_sender['nonce'], before_sender=before_sender, before_recipient=before_recipient,
                        account_batch_number=runtime.accounts[profile].next_batch_reference()['number'])
            item.update(submission_attempted=False,broadcast_attempts=0)
            record = dict(record, phase='REVIEW', inflight=item)
            self._write_live(record)
            setup.write_public(str(intent), [{'recipient':format_address(recipient),'amount_atomic':str(AMOUNT)}])
            runtime.dispatch('protocol.account_review', {'profile':profile,'payments_path':str(intent)})
            record = dict(record, phase='SIGNING')
            self._write_live(record)
            self._check()
            runtime.dispatch('protocol.account_sign', {'profile':profile})
            payments, digest, transaction = self._live_original(runtime,profile,sender,recipient,item)
        item = dict(item, signed_document_hash=digest, transaction_id=transaction)
        record = dict(record, phase='SIGNED', inflight=item)
        self._write_live(record)
        self._check()
        runtime.dispatch('protocol.producer_open', {})
        producer_key = runtime.owner.descriptor()['public_keys'][1]
        # Match the ordinary mining loop: retire SDK-selected cores before
        # the account drain compares its next nonce window with active work.
        runtime.producer.reconcile(producer_key)
        queued = runtime.dispatch('protocol.submit_account', {'profile':profile,'producer_slot':0,'transactions_per_block':1})
        cores = queued.get('cores') if isinstance(queued,dict) else None
        if not isinstance(cores,list) or len(cores) != 1 or not isinstance(cores[0].get('block'),str):
            queue_state = queued.get('state','UNOBSERVED') if isinstance(queued,dict) else 'UNOBSERVED'
            if (type(queue_state) is not str or len(queue_state)>80
                    or any(not (char.isupper() or char.isdigit() or char=='_') for char in queue_state)):
                queue_state = 'UNOBSERVED'
            item = dict(item,diagnostic=dict(submission_prepare_state=queue_state))
            self._write_live(dict(record,inflight=item))
            raise ValueError('GG_LOCAL_TESTNET_LIVE_CORE_UNAVAILABLE')
        block = cores[0]['block']
        core = decode_core(runtime.producer.original(block), runtime.node.anchor)
        if core['body']['producer_key'] != producer_key or core['body']['payments'] != payments:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_CORE_MISMATCH')
        with runtime.owner._lock:
            pending = list(runtime.owner._db.execute(
                'SELECT identifier FROM protocol_cores WHERE producer=? AND core IS NOT NULL ORDER BY position LIMIT 2', (producer_key,)))
        if pending != [(block,)]:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_UNRELATED_CORE')
        item = dict(item, block=block)
        record = dict(record, phase='CORE_READY', inflight=item)
        self._write_live(record)
        return self._finish_live_core(runtime,record,item)

    @staticmethod
    def _work_context(protocol_state):
        return (str(protocol_state['economics']['next_epoch']),str(protocol_state['work_anchor_height']),
                protocol_state['work_anchor_root'],protocol_state['work_target'])

    def _observe_payment_core(self, runtime, block):
        """Add an SDK-verified selected summary, never a receipt-shaped point.

        Recent-page discovery is deliberately small. Explicit test cores must
        also enter the same bounded graph after a cold start, even when more
        than sixteen later cores exist. An auxiliary read failure cannot turn
        an already applied payment into a failed payment or trigger a resend.
        """
        index = next((i for i,value in enumerate(self.runtimes) if value is runtime),None)
        try:
            if index is None:
                return
            packet = runtime.node.selected_proof('block', block)
            if (packet['genesis_hash'] != self._manifest['genesis_hash']
                    or packet['genesis_hash'] != runtime.node.anchor['genesis_hash']
                    or packet['financial_block']['context']['block_hash'] != block):
                raise ValueError('GG_LOCAL_TESTNET_VISUAL_CORE_MISMATCH')
            runtime._remember_block(packet)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RuntimeError):
            if index is not None:
                self._visualization_warnings[index] = 'GG_LOCAL_TESTNET_VISUAL_CORE_UNAVAILABLE'
        else:
            self._visualization_warnings[index] = ''

    def _live_work_context(self,runtime,block):
        """Read only the retained public wrapper; its signed-core bytes cannot change."""
        with runtime.owner._lock:
            row=runtime.owner._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(block,)).fetchone()
            if row is None:return None
            raw=bytes(row[0])
            expected=runtime.owner._meta['protocol_producer']['work'].get(block)
            if hashlib.sha256(raw).hexdigest()!=expected:
                raise ValueError('GG_PROTOCOL_WORK_STORE')
            job=owners.unpack(raw)['work']['job']
            if job['payload_root']!=block:
                raise ValueError('GG_PROTOCOL_WORK_STORE')
            return (str(job['epoch']),str(job['state_height']),job['state_root'],job['network_target'])

    @staticmethod
    def _live_submission_diagnostic(submitted):
        state=submitted.get('state','UNOBSERVED')
        if (type(state) is not str or len(state)>80
                or any(not ('A'<=char<='Z' or '0'<=char<='9' or char=='_') for char in state)):
            state='UNOBSERVED'
        diagnostic=dict(submission_state=state)
        code=submitted.get('mempool_code')
        if type(code) is int and 0<=code<=0xffffffff:diagnostic['mempool_code']=code
        reason=submitted.get('mempool_reason')
        if (type(reason) is str and reason.startswith('GG_') and len(reason)<=128
                and all('A'<=char<='Z' or '0'<=char<='9' or char=='_' for char in reason)):
            diagnostic['mempool_reason']=reason
        return diagnostic

    @staticmethod
    def _live_submission_attempted(item):
        """An old ambiguous attempt is consumed, never permission to resend."""
        attempted=item.get('submission_attempted')
        count=item.get('broadcast_attempts')
        if (attempted is not None and type(attempted) is not bool
                or count is not None and (type(count) is not int or count not in (0,1))):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        if attempted is None or count is None:
            # The pre-ONCE implementation persisted diagnostics after POST.
            # An older CORE_READY record can therefore hide an interrupted
            # send even when it contains no work/submission diagnostic yet.
            return True
        diagnostic=item.get('diagnostic') or {}
        if not isinstance(diagnostic,dict):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        if (attempted is False and count == 0
                and diagnostic.get('submission_state') == 'STALE_WORK_NOT_BROADCAST'):
            return False
        # Older successor jobs had no durable POST marker. Their retained
        # work/submission diagnostic means a send may already have occurred.
        old_work=diagnostic.get('work_attempts')
        return (attempted is True or count == 1
            or type(old_work) is int and old_work > 0
            or diagnostic.get('submission_state') in ('MEMPOOL_ACCEPTED','MEMPOOL_REJECTED','BROADCAST_PREVIOUSLY_SEEN'))

    def _finish_live_core(self,runtime,record,item,*,recover=False):
        sender,recipient=item['sender_address'],item['recipient_address']
        before_sender,before_recipient=item['before_sender'],item['before_recipient']
        block,transaction=item['block'],item['transaction_id']
        if 'job_id' in record and not self._live_digest(record['job_id']):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
        producer_key=runtime.owner.descriptor()['public_keys'][1]
        runtime.producer.original(block)
        deadline=min(self._live_deadline,time.monotonic()+45)
        def bounded_check():
            self._check()
            if time.monotonic()>=deadline:raise ValueError('GG_LOCAL_TESTNET_LIVE_RECEIPT_TIMEOUT')
        already_selected=False
        if recover:
            try:
                receipt=runtime.node.selected_proof('receipt',{'block':block,'index':0})
            except (ValueError,OSError):
                pass
            else:
                if (receipt['financial_receipt']['receipt']['leaf']['outcome']!='APPLIED'
                        or receipt['expected_financial_receipt']['transaction_id']!=transaction):
                    raise ValueError('GG_LOCAL_TESTNET_LIVE_NOT_APPLIED')
                already_selected=True
        if not already_selected and self._live_submission_attempted(item):
            raise ValueError('GG_LOCAL_TESTNET_DUPLICATE_SUBMISSION_FORBIDDEN')
        self._check()
        if already_selected:
            submitted={'state':'ALREADY_SELECTED_ORIGINAL'}
            diagnostic=deepcopy(item.get('diagnostic') or {})
            diagnostic.update(recovery_submission_state='ALREADY_SELECTED_ORIGINAL',recovery_work_attempts=0)
        else:
            work = runtime.producer.mine(block, attempts=1, check=bounded_check)
            if work.get('state') not in ('DURABLE_NETWORK_WORK','SDK_SELECTED'):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_WORK_EXHAUSTED')
            bounded_check()
            def before_broadcast():
                nonlocal item,record
                self._check()
                if self._live_submission_attempted(item):
                    raise ValueError('GG_LOCAL_TESTNET_DUPLICATE_SUBMISSION_FORBIDDEN')
                # Reserve the sole attempt durably before transport. A
                # crash after this record is deliberately not retried.
                item=dict(item,submission_attempted=True,broadcast_attempts=1)
                record=dict(record,phase='WAITING_FOR_RECEIPT',inflight=item)
                self._write_live(record)
            submitted=runtime.producer.submit_pending(producer_key,before_broadcast=before_broadcast)
            diagnostic=dict(self._live_submission_diagnostic(submitted),work_attempts=1,
                max_work_attempts=1,submission_policy='ONCE',broadcast_attempts=item['broadcast_attempts'])
        item = dict(item,diagnostic=diagnostic)
        record = dict(record, phase='WAITING_FOR_RECEIPT', inflight=item)
        self._write_live(record)

        if submitted.get('state') == 'STALE_WORK_NOT_BROADCAST':
            raise ValueError('GG_LOCAL_TESTNET_STALE_WORK_NOT_BROADCAST')
        if submitted.get('state') == 'MEMPOOL_REJECTED':
            raise ValueError('GG_LOCAL_TESTNET_LIVE_MEMPOOL_REJECTED')
        last_diagnostic_write = time.monotonic()
        while time.monotonic() < deadline:
            self._check()
            receipt = None
            try:
                # A selected rejection may leave nonce/balance unchanged.
                # Query its authenticated outcome before waiting for deltas.
                receipt = runtime.node.selected_proof('receipt', {'block':block,'index':0})
                outcome = receipt['financial_receipt']['receipt']['leaf']['outcome']
                diagnostic.update(receipt_outcome=outcome,
                    receipt_certificate_height=int(receipt['signed_header']['commit']['height']))
                diagnostic.pop('receipt_error',None)
                if (outcome != 'APPLIED' or receipt['expected_financial_receipt']['transaction_id'] != transaction):
                    item = dict(item,diagnostic=deepcopy(diagnostic))
                    self._write_live(dict(record,inflight=item))
                    raise ValueError('GG_LOCAL_TESTNET_LIVE_NOT_APPLIED')
            except (ValueError,OSError) as error:
                if str(error) == 'GG_LOCAL_TESTNET_LIVE_NOT_APPLIED':
                    raise
                diagnostic['receipt_error'] = _code(error)
            try:
                after_sender = self._account_proof(runtime,sender)
                after_recipient = self._account_proof(runtime,recipient)
                diagnostic.update(observed_sender=after_sender,observed_recipient=after_recipient)
                diagnostic.pop('account_error',None)
                if (receipt is not None and after_sender['nonce'] == before_sender['nonce']+1
                        and after_recipient['nonce'] == before_recipient['nonce']
                        and after_sender['certificate_height'] >= before_sender['certificate_height']
                        and after_recipient['certificate_height'] >= before_recipient['certificate_height']
                        and after_recipient['balance'] >= before_recipient['balance']+AMOUNT):
                    self._check()
                    item = dict(item, after_nonce=after_sender['nonce'], after_sender=after_sender,
                        after_recipient=after_recipient, receipt_outcome='APPLIED',
                        certificate_height=int(receipt['signed_header']['commit']['height']), verified_at=time.time(),
                        recovered_existing_original=recover,diagnostic=deepcopy(diagnostic))
                    self._observe_payment_core(runtime,block)
                    return item
            except (ValueError,OSError) as error:
                self._error = _code(error)
                diagnostic['account_error'] = self._error
            if time.monotonic()-last_diagnostic_write >= 1:
                item = dict(item,diagnostic=deepcopy(diagnostic))
                self._write_live(dict(record,inflight=item))
                last_diagnostic_write = time.monotonic()
            self._cancel.wait(.1)
        item = dict(item,diagnostic=deepcopy(diagnostic))
        self._write_live(dict(record,inflight=item))
        raise ValueError('GG_LOCAL_TESTNET_LIVE_RECEIPT_TIMEOUT')

    def _revalidate_live(self, record, *, persist=True):
        runtime = self.runtimes[2]
        profile = self._manifest['nodes'][2]['account']
        sender = runtime.accounts[profile].public_address()
        recipient = self.runtimes[3].accounts[self._manifest['nodes'][3]['account']].public_address()
        previous_nonce = None
        for index,item in enumerate(record['receipts']):
            self._check()
            _, _, transaction = self._live_original(runtime,profile,sender,recipient,item)
            if item.get('index') != index or previous_nonce is not None and item['before_nonce'] != previous_nonce:
                raise ValueError('GG_LOCAL_TESTNET_LIVE_ORIGINAL_MISMATCH')
            receipt = runtime.node.selected_proof('receipt', {'block':item['block'],'index':0})
            if (receipt['financial_receipt']['receipt']['leaf']['outcome'] != 'APPLIED'
                    or receipt['expected_financial_receipt']['transaction_id'] != transaction
                    or int(receipt['signed_header']['commit']['height']) < item['certificate_height']):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_NOT_APPLIED')
            previous_nonce = item['before_nonce']+1
            self._observe_payment_core(runtime,item['block'])
        current = self._account_proof(runtime,sender)
        fresh_recipient = self._account_proof(runtime,recipient)
        receipt_floor = max((row['certificate_height'] for row in record['receipts']),default=0)
        if (previous_nonce is None or current['nonce'] < previous_nonce
                or current['certificate_height'] < receipt_floor):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_NONCE_REWIND')
        if fresh_recipient['certificate_height'] < receipt_floor:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_RECIPIENT_PROOF_REWIND')
        last_batch = max(int(row['account_batch_number']) for row in record['receipts'])
        batch_count = runtime.accounts[profile].batch_count()
        # Later legitimate activity is distinct from re-executing this job.
        # Publish exact comparisons rather than treating new outside activity
        # as a failure of the already authenticated historical receipts.
        audit = dict(verified_receipt_count=len(record['receipts']),
            expected_sender_nonce=previous_nonce,sender_nonce_matches_job=current['nonce']==previous_nonce,
            expected_recipient_nonce=record['receipts'][-1]['before_recipient']['nonce'],
            recipient_nonce_matches_job=fresh_recipient['nonce']==record['receipts'][-1]['before_recipient']['nonce'],
            last_job_batch_number=str(last_batch),current_account_batch_count=str(batch_count),
            account_batch_count_matches_job=batch_count==last_batch,
            distinct_transaction_count=len({row['transaction_id'] for row in record['receipts']}),
            distinct_core_count=len({row['block'] for row in record['receipts']}),
            distinct_account_batch_count=len({row['account_batch_number'] for row in record['receipts']}))
        result = dict(record, current_revalidated=True, repeated_job=False, historical_receipts_verified=True,
                      fresh_sender=current,fresh_recipient=fresh_recipient,**audit,phase='COMPLETE',error='')
        if not persist:
            return result
        self._write_live(result)
        return self._live_view()

    def new_live(self, count, interval_seconds, journal_sha256):
        """Explicit new task following one exact completed job; retry is not new work."""
        if (type(count) is not int or not 1 <= count <= 100 or type(interval_seconds) is not int
                or not 1 <= interval_seconds <= 30 or (count-1)*interval_seconds > 840
                or not self._live_digest(journal_sha256)):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_LIMIT')
        if not self._live_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ALREADY_RUNNING')
        self._live_running = True
        self._live_deadline = time.monotonic()+885
        created = False
        try:
            self._live_ready()
            if self._probe_running:
                raise ValueError('GG_LOCAL_TESTNET_PROBE_ALREADY_RUNNING')
            old = self._read_live()
            identity = self._new_live_identity(count,interval_seconds,journal_sha256)
            if old.get('previous_journal_sha256') == journal_sha256:
                if (old.get('job_id') != identity or old['requested'] != count
                        or old['interval_seconds'] != interval_seconds or old['state'] != 'COMPLETE'
                        or old['completed'] != count or old.get('inflight')):
                    raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
                with self._probe_gate:
                    return self._revalidate_live(old)
            if hashlib.sha256(owners.pack(old)).hexdigest() != journal_sha256:
                raise ValueError('GG_LOCAL_TESTNET_NEW_LIVE_TARGET_CHANGED')
            if old['state'] != 'COMPLETE' or old['completed'] != old['requested'] or old.get('inflight'):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
            with self._probe_gate:
                audit = self._revalidate_live(old,persist=False)
                if not audit['sender_nonce_matches_job'] or not audit['account_batch_count_matches_job']:
                    raise ValueError('GG_LOCAL_TESTNET_NEW_LIVE_ACCOUNT_CHANGED')
                self._check()
                if hashlib.sha256(owners.pack(self._read_live())).hexdigest() != journal_sha256:
                    raise ValueError('GG_LOCAL_TESTNET_NEW_LIVE_TARGET_CHANGED')
                self._archive_live(old,journal_sha256)
                record = dict(schema=LIVE_SCHEMA,state='RUNNING',phase='READY',requested=count,completed=0,
                    amount_atomic=str(AMOUNT),interval_seconds=interval_seconds,genesis_hash=self._manifest['genesis_hash'],
                    receipts=[],inflight=None,error='',current_revalidated=True,repeated_job=False,
                    job_id=identity,previous_journal_sha256=journal_sha256,submission_policy='ONCE')
                self._write_live(record)
                created = True
            return self._continue_live(record)
        except Exception as error:
            if created:
                self._fail_live(error)
            raise
        finally:
            self._live_running = False
            self._live_deadline = None
            self._live_gate.release()

    def run_live(self, count=60, interval_seconds=5):
        """One explicit durable payment job; retries never mint another workload."""
        if (type(count) is not int or not 1 <= count <= 100 or type(interval_seconds) is not int
                or not 1 <= interval_seconds <= 30 or (count-1)*interval_seconds > 840):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_LIMIT')
        if not self._live_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ALREADY_RUNNING')
        self._live_running = True
        self._live_deadline = time.monotonic()+885
        try:
            self._live_ready()
            if (self.root/'live-workload.json').exists():
                old = self._read_live()
                self._live = dict(old, current_revalidated=False)
                if (old['requested'] != count or old['interval_seconds'] != interval_seconds
                        or old['state'] != 'COMPLETE' or old['completed'] != count or old.get('inflight')):
                    raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
                with self._probe_gate:
                    return self._revalidate_live(old)
            if self._probe_running:
                raise ValueError('GG_LOCAL_TESTNET_PROBE_ALREADY_RUNNING')
            if (self.root/'probe.json').exists():
                probe = setup.read_public(str(self.root/'probe.json'),16384)
                if probe.get('state') != 'VERIFIED':
                    raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
            record = dict(schema=LIVE_SCHEMA,state='RUNNING',phase='READY',requested=count,completed=0,
                amount_atomic=str(AMOUNT),interval_seconds=interval_seconds,genesis_hash=self._manifest['genesis_hash'],
                receipts=[],inflight=None,error='',current_revalidated=True,repeated_job=False,submission_policy='ONCE')
            self._write_live(record)
            return self._continue_live(record)
        except Exception as error:
            self._fail_live(error)
            raise
        finally:
            self._live_running = False
            self._live_deadline = None
            self._live_gate.release()

    def _continue_live(self,record):
            next_at = time.monotonic()+(record['interval_seconds'] if record['completed'] else 0)
            for index in range(record['completed'],record['requested']):
                while time.monotonic() < next_at:
                    self._check()
                    self._cancel.wait(min(.2,next_at-time.monotonic()))
                self._live_ready()
                self._wait_live_clock(self.runtimes[2],record)
                began = time.monotonic()
                with self._probe_gate:
                    self._check()
                    item = self._live_transfer(record,index)
                    record = dict(record, completed=index+1, receipts=[*record['receipts'],item],
                                  inflight=None,phase='WAITING_INTERVAL')
                    self._write_live(record)
                next_at = began+record['interval_seconds']
            record = dict(record,state='COMPLETE',phase='COMPLETE')
            self._write_live(record)
            return self._live_view()

    def _fail_live(self,error):
            self._error = _code(error)
            if self._live and self._live.get('state') == 'RUNNING':
                failed = dict(self._live,state='CANCELLED' if self._cancel.is_set() else 'INCOMPLETE',
                    phase='STOPPED' if self._cancel.is_set() else 'REVIEW_REQUIRED',error=self._error,
                    review_required=True,current_revalidated=False)
                self._write_live(failed)

    def resume_live(self,journal_sha256):
        """Explicit recovery of the exact retained job/original/core, never replacement signing."""
        if not self._live_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ALREADY_RUNNING')
        self._live_running=True;self._live_deadline=time.monotonic()+885
        try:
            self._live_ready()
            old=self._read_live()
            if hashlib.sha256((self.root/'live-workload.json').read_bytes()).hexdigest()!=journal_sha256:
                raise ValueError('GG_LOCAL_TESTNET_LIVE_RECOVERY_TARGET_CHANGED')
            item=old.get('inflight')
            if (old['state']!='INCOMPLETE' or not isinstance(item,dict) or item.get('index')!=old['completed']
                    or old['completed']>=old['requested'] or not all(item.get(k) for k in
                    ('block','transaction_id','signed_document_hash','account_batch_number'))):
                raise ValueError('GG_LOCAL_TESTNET_LIVE_REVIEW_REQUIRED')
            runtime=self.runtimes[2];profile=self._manifest['nodes'][2]['account']
            sender=runtime.accounts[profile].public_address()
            recipient=self.runtimes[3].accounts[self._manifest['nodes'][3]['account']].public_address()
            payments,_,_=self._live_original(runtime,profile,sender,recipient,item)
            runtime.dispatch('protocol.producer_open',{})
            core=decode_core(runtime.producer.original(item['block']),runtime.node.anchor)
            key=runtime.owner.descriptor()['public_keys'][1]
            if core['body']['producer_key']!=key or core['body']['payments']!=payments:
                raise ValueError('GG_LOCAL_TESTNET_LIVE_CORE_MISMATCH')
            record=dict(old,state='RUNNING',phase='RECOVERING_EXACT_ORIGINAL',error='',current_revalidated=False)
            self._write_live(record)
            self._wait_live_clock(runtime,record,floor=item['before_sender']['certificate_height'])
            with self._probe_gate:
                runtime.producer.reconcile(key)
                with runtime.owner._lock:
                    pending=list(runtime.owner._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND core IS NOT NULL ORDER BY position LIMIT 2',(key,)))
                if pending not in ([],[(item['block'],)]):
                    raise ValueError('GG_LOCAL_TESTNET_LIVE_UNRELATED_CORE')
                completed=self._finish_live_core(runtime,record,item,recover=True)
                record=dict(record,completed=old['completed']+1,receipts=[*old['receipts'],completed],inflight=None,
                    current_revalidated=True,recovered_existing_job=True,phase='WAITING_INTERVAL')
                self._write_live(record)
            return self._continue_live(record)
        except Exception as error:
            self._fail_live(error)
            raise
        finally:
            self._live_running=False;self._live_deadline=None
            self._live_gate.release()

    def _write_probe(self, value):
        target = self.root / 'probe.json'
        temporary = self.root / '.probe-writing.json'
        if temporary.exists():
            raise ValueError('GG_LOCAL_TESTNET_PROBE_WRITE_INCOMPLETE')
        setup.write_public(str(temporary), value)
        os.replace(temporary, target)
        sync_directory(self.root)
        self._probe = deepcopy(value)

    def _account_proof(self, runtime, address):
        self._check()
        node = runtime.node
        packet = node.selected_proof('account', address)
        result = protocol.verify_selected(packet, node.anchor, binary=node.binary, stamp=node._stamp)
        if not result.get('financial_account_verified') or not result.get('financial_account_exists'):
            raise ValueError('GG_LOCAL_TESTNET_ACCOUNT_PROOF')
        account = result['financial_account']
        if account.get('address', address) != address:
            raise ValueError('GG_LOCAL_TESTNET_ACCOUNT_PROOF')
        return dict(nonce=int(account['nonce']), balance=int(account['balance_atomic']),
                    certificate_height=int(result['certificate_height']))

    def _signed_probe_payment(self, runtime, profile, sender, recipient, record):
        """Authenticate one retained original; this path never signs anything."""
        account = runtime.accounts[profile]
        count = account.batch_count()
        if count == 0:
            if record.get('signed_document_hash') or record.get('state') in ('SIGNED','CORE_READY'):
                raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
            return None
        number = record.get('account_batch_number')
        if number is None:
            if count != 1:
                raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
            number = '1'
        raw = account.original(number)
        payments = wire.decode_payment_document(raw, runtime.node.anchor)
        if len(payments) != 1:
            raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        body = payments[0]['body']
        if (body['sender'] != sender or body['recipient'] != recipient or body['amount_atomic'] != str(AMOUNT)
                or int(body['nonce']) != record['before_sender']['nonce']
                or record.get('signed_document_hash', hashlib.sha256(raw).hexdigest()) != hashlib.sha256(raw).hexdigest()):
            raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        return payments, raw, str(number)

    def _existing_probe_core(self, runtime, payments, record):
        key = runtime.owner.descriptor()['public_keys'][1]
        with runtime.owner._lock:
            rows = list(runtime.owner._db.execute('SELECT identifier,core IS NOT NULL FROM protocol_cores WHERE producer=? ORDER BY position LIMIT 9', (key,)))
        if len(rows) > 8:
            raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        matches = []
        for identifier, active in rows:
            self._check()
            core = decode_core(runtime.producer.original(identifier), runtime.node.anchor)
            if core['body']['producer_key'] == key and core['body']['payments'] == payments:
                matches.append(identifier)
            elif active:
                # submit_pending must not publish an unrelated pending core.
                raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        if len(matches) != 1 or record.get('block', matches[0]) != matches[0]:
            raise ValueError('GG_LOCAL_TESTNET_PROBE_CORE_NOT_IDENTIFIED')
        return matches[0]

    def _finish_probe(self, runtime, sender, recipient, record, block, *, recovering=False):
        """At most one durable send; ambiguous recovery only reads receipts."""
        self._check()
        before_sender, before_recipient = record['before_sender'], record['before_recipient']
        current = self._account_proof(runtime, sender)
        if current['nonce'] not in (before_sender['nonce'], before_sender['nonce'] + 1):
            raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        if current['nonce'] == before_sender['nonce']:
            if self._live_submission_attempted(record):
                raise ValueError('GG_LOCAL_TESTNET_DUPLICATE_SUBMISSION_FORBIDDEN')
            work = runtime.producer.mine(block, attempts=1, check=self._check)
            if work.get('state') not in ('DURABLE_NETWORK_WORK', 'SDK_SELECTED'):
                raise ValueError('GG_LOCAL_TESTNET_TRANSFER_WORK_EXHAUSTED')
            self._check()
            def before_broadcast():
                self._check()
                if self._live_submission_attempted(record):
                    raise ValueError('GG_LOCAL_TESTNET_DUPLICATE_SUBMISSION_FORBIDDEN')
                record.update(submission_attempted=True,broadcast_attempts=1)
                self._write_probe(record)
            submitted = runtime.producer.submit_pending(runtime.owner.descriptor()['public_keys'][1],
                                                        before_broadcast=before_broadcast)
            record['diagnostic']=dict(self._live_submission_diagnostic(submitted),
                work_attempts=1,submission_policy='ONCE',broadcast_attempts=record['broadcast_attempts'])
            self._write_probe(record)
            if submitted.get('state') == 'STALE_WORK_NOT_BROADCAST':
                raise ValueError('GG_LOCAL_TESTNET_STALE_WORK_NOT_BROADCAST')
            if submitted.get('state') == 'MEMPOOL_REJECTED':
                raise ValueError('GG_LOCAL_TESTNET_TRANSFER_REJECTED')
        while time.monotonic() < self._probe_deadline:
            self._check()
            try:
                after_sender = self._account_proof(runtime, sender)
                after_recipient = self._account_proof(runtime, recipient)
                if after_sender['nonce'] == before_sender['nonce'] + 1 and after_recipient['balance'] >= before_recipient['balance'] + AMOUNT:
                    receipt = runtime.node.selected_proof('receipt', {'block':block,'index':0})
                    if receipt['financial_receipt']['receipt']['leaf']['outcome'] != 'APPLIED':
                        raise ValueError('GG_LOCAL_TESTNET_TRANSFER_NOT_APPLIED')
                    self._check()
                    record.update(state='VERIFIED', after_sender=after_sender, after_recipient=after_recipient,
                        native_proofs_verified=True, signed_originals_durable=True, transport_ack_is_execution=False,
                        block=block, receipt_outcome='APPLIED', mining_mode='BOUNDED_TRANSFER_PROOF', work_attempt_limit=1,
                        receipt_certificate_height=int(receipt['signed_header']['commit']['height']),
                        recovered_existing_intent=recovering, new_signature_created=not recovering,
                        current_revalidated=True, repeated_payment=False)
                    self._observe_payment_core(runtime,block)
                    self._write_probe(record)
                    return deepcopy(record)
            except (ValueError, OSError) as error:
                if self._cancel.is_set():
                    raise ValueError('GG_LOCAL_TESTNET_CANCELLED') from None
                self._error = _code(error)
            time.sleep(.1)
        raise ValueError('GG_LOCAL_TESTNET_TRANSFER_TIMEOUT')

    def _recover_probe(self, runtime, sender_profile, sender, recipient, old):
        if (old.get('schema') != PROBE_SCHEMA or old.get('state') not in ('IN_PROGRESS','INCOMPLETE','SIGNED','CORE_READY')
                or old.get('genesis_hash') != self._manifest['genesis_hash'] or old.get('amount_atomic') != str(AMOUNT)
                or old.get('payments') != 1):
            raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        self._probe = dict(old, current_revalidated=False)
        sender_now = self._account_proof(runtime, sender)
        recipient_now = self._account_proof(runtime, recipient)
        for now, prior in ((sender_now,old['before_sender']),(recipient_now,old['before_recipient'])):
            if now['certificate_height'] < prior['certificate_height']:
                raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
        signed = self._signed_probe_payment(runtime, sender_profile, sender, recipient, old)
        if signed is None:
            unchanged = all(now[key] == prior[key] for now,prior in
                ((sender_now,old['before_sender']),(recipient_now,old['before_recipient'])) for key in ('nonce','balance'))
            if not unchanged:
                raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
            self._probe = dict(old, state='UNSIGNED_INTENT_PRESERVED', review_required=True,
                durable_signed_originals=0, payment_executed=False, new_signature_created=False,
                fresh_sender=sender_now, fresh_recipient=recipient_now, current_revalidated=True)
            return deepcopy(self._probe)
        payments, raw, number = signed
        runtime.dispatch('protocol.producer_open', {})
        block = self._existing_probe_core(runtime, payments, old)
        record = dict(old, state='IN_PROGRESS', block=block, account_batch_number=number,
            signed_document_hash=hashlib.sha256(raw).hexdigest(), transaction_id=wire.intent_id(owners.pack(payments[0])))
        self._write_probe(record)
        return self._finish_probe(runtime, sender, recipient, record, block, recovering=True)

    def probe_transfer(self):
        if self._live_running:
            raise ValueError('GG_LOCAL_TESTNET_LIVE_ALREADY_RUNNING')
        if not self._probe_gate.acquire(blocking=False):
            raise ValueError('GG_LOCAL_TESTNET_PROBE_ALREADY_RUNNING')
        try:
            self._probe_running = True
            self._check()
            healthy = sum(bool(view.get('node_ready') and view.get('connection_state') == 'CONNECTED'
                and time.monotonic()-self._sampled[index] <= 5) for index, view in enumerate(self._views)
                if self.runtimes[index] is not None)
            if self._state not in ('RUNNING','DEGRADED') or healthy < 3 or any(self.runtimes[i] is None for i in (0,1)):
                raise ValueError('GG_LOCAL_TESTNET_NOT_READY')
            self._probe_deadline = time.monotonic() + 45
            runtime = self.runtimes[0]
            sender_profile = self._manifest['nodes'][0]['account']
            recipient_profile = self._manifest['nodes'][1]['account']
            sender = runtime.accounts[sender_profile].public_address()
            recipient = self.runtimes[1].accounts[recipient_profile].public_address()
            if (self.root / 'probe.json').exists():
                old = setup.read_public(str(self.root / 'probe.json'), 16384)
                if (old.get('schema') != PROBE_SCHEMA
                        or old.get('genesis_hash') != self._manifest['genesis_hash']):
                    raise ValueError('GG_LOCAL_TESTNET_PROBE_REVIEW_REQUIRED')
                if old.get('state') != 'VERIFIED':
                    return self._recover_probe(runtime, sender_profile, sender, recipient, old)
                self._probe = dict(old, current_revalidated=False)
                fresh_sender = self._account_proof(runtime, sender)
                fresh_recipient = self._account_proof(runtime, recipient)
                exact = True
                for current, previous in ((fresh_sender,old['after_sender']),(fresh_recipient,old['after_recipient'])):
                    same = current['nonce'] == previous['nonce'] and current['balance'] == previous['balance']
                    if (current['nonce'] < previous['nonce'] or current['certificate_height'] < previous['certificate_height']
                            or not same and current['certificate_height'] <= previous['certificate_height']):
                        raise ValueError('GG_LOCAL_TESTNET_PROBE_STATE_CHANGED')
                    exact = exact and same
                receipt = runtime.node.selected_proof('receipt', {'block':old['block'],'index':0})
                if receipt['financial_receipt']['receipt']['leaf']['outcome'] != 'APPLIED':
                    raise ValueError('GG_LOCAL_TESTNET_TRANSFER_NOT_APPLIED')
                self._check()
                result = dict(old, revalidated_after_resume=True, current_revalidated=True,
                    fresh_sender=fresh_sender, fresh_recipient=fresh_recipient, repeated_payment=False,
                    historical_receipt_verified=True, current_balances_match_probe=exact,
                    fresh_receipt_certificate_height=int(receipt['signed_header']['commit']['height']))
                self._observe_payment_core(runtime,old['block'])
                self._write_probe(result)
                return deepcopy(result)
            before_sender = self._account_proof(runtime, sender)
            before_recipient = self._account_proof(runtime, recipient)
            record = dict(schema=PROBE_SCHEMA, state='IN_PROGRESS', amount_atomic=str(AMOUNT),
                before_sender=before_sender, before_recipient=before_recipient, payments=1,
                genesis_hash=self._manifest['genesis_hash'],submission_policy='ONCE',
                submission_attempted=False,broadcast_attempts=0)
            self._write_probe(record)
            intent = self.root / 'probe-payments.json'
            setup.write_public(str(intent), [{'recipient':recipient, 'amount_atomic':str(AMOUNT)}])
            runtime.dispatch('protocol.account_review', {'profile':sender_profile,'payments_path':str(intent)})
            reference = runtime.accounts[sender_profile].next_batch_reference()
            record.update(account_batch_number=reference['number'])
            self._write_probe(record)
            self._check()
            runtime.dispatch('protocol.account_sign', {'profile':sender_profile})
            signed = self._signed_probe_payment(runtime, sender_profile, sender, recipient, record)
            if signed is None:
                raise ValueError('GG_LOCAL_TESTNET_TRANSFER_ORIGINAL_UNAVAILABLE')
            payments, raw, number = signed
            record.update(state='SIGNED', account_batch_number=number,
                signed_document_hash=hashlib.sha256(raw).hexdigest(), transaction_id=wire.intent_id(owners.pack(payments[0])))
            self._write_probe(record)
            self._check()
            runtime.dispatch('protocol.producer_open', {})
            queued = runtime.dispatch('protocol.submit_account', {'profile':sender_profile,'producer_slot':0,'transactions_per_block':1})
            cores = queued.get('cores') if isinstance(queued, dict) else None
            if not isinstance(cores, list) or len(cores) != 1 or not isinstance(cores[0].get('block'), str):
                raise ValueError('GG_LOCAL_TESTNET_TRANSFER_CORE_UNAVAILABLE')
            block = cores[0]['block']
            record.update(state='CORE_READY', block=block)
            self._write_probe(record)
            return self._finish_probe(runtime, sender, recipient, record, block)
        except (ValueError, OSError) as error:
            self._error = _code(error)
            if self._probe and self._probe.get('state') in ('IN_PROGRESS','SIGNED','CORE_READY'):
                failed = dict(self._probe, state='INCOMPLETE', last_error=self._error)
                self._write_probe(failed)
            raise
        finally:
            self._probe_deadline = None
            self._probe_running = False
            self._probe_gate.release()

    def close(self):
        result = self.stop()
        if result['state'] == 'STOPPED':
            self._closed = True
        return result
