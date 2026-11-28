"""Remember signed network inputs and connect through the shared CLI runtime.

Only idle LIGHT/REPLICA plans are remembered. Reconnecting never replays their
payments, mining, production or registration options. A saved card is a route
to try, not evidence of a live network; the existing authenticated start and
SDK observer establish that independently.
"""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time

from backend import gg_node_store as nodes
from backend import gg_protocol_setup as setup
from backend.platform_files import atomic_replace, secure_open, set_private_mode
from backend.platform_support import file_locks

SCHEMA = 'gg.protocol.connections.v2'
LEGACY_SCHEMA = 'gg.protocol.connections.v1'
MAX_BYTES = 4*1024*1024
MAX_CONNECTIONS = 16
MAX_ENDPOINTS = 8
MAX_ACCOUNTS = 16
COMMANDS = {'protocol.connections': set(), 'protocol.connection_save': {'path', 'endpoint_path', 'label'},
            'protocol.connection_settings': {'connection', 'limits'},
            'protocol.connect': {'connection', 'role', 'limits', 'expected_generation'}}


def root():
    return setup._path(str(Path(nodes.ROOT).parent/'protocol-connections'))


@contextmanager
def locked():
    directory = root()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    set_private_mode(directory, 0o700)
    fd = secure_open(directory/'catalog.lock', os.O_RDWR | os.O_CREAT, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
        opened = getattr(file_locks, 'fd_opened', None)
        if opened is not None:
            opened(fd)
        deadline = time.monotonic()+3
        while True:
            try:
                file_locks.flock(fd, file_locks.LOCK_EX | file_locks.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError('GG_PROTOCOL_CONNECTION_STORE_BUSY')
                time.sleep(.025)
        yield directory
    finally:
        file_locks.flock(fd, file_locks.LOCK_UN)
        os.close(fd)


def validate_entry(entry):
    from backend import gg_protocol_provisioning as provisioning
    fields = {'id','label','owner_profile','native_profile','base_role','account_profiles','bootstrap','endpoints','limits'}
    if type(entry) is not dict or set(entry) != fields:
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
    if entry['base_role'] not in (None, 'LIGHT', 'REPLICA'):
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
    if (type(entry['label']) is not str or not 0 < len(entry['label']) <= 80
            or any(ord(c) < 32 or ord(c) == 127 for c in entry['label'])):
        raise ValueError('GG_PROTOCOL_CONNECTION_LABEL')
    for field in ('owner_profile','native_profile'):
        if type(entry[field]) is not str or nodes.NAME.fullmatch(entry[field]) is None:
            raise ValueError('GG_PROTOCOL_CONNECTION_PROFILE')
    accounts = entry['account_profiles']
    if (type(accounts) is not list or len(accounts) > MAX_ACCOUNTS
            or any(type(a) is not str or nodes.NAME.fullmatch(a) is None for a in accounts)
            or len(set(accounts)) != len(accounts)):
        raise ValueError('GG_PROTOCOL_CONNECTION_PROFILE')
    bundle = provisioning.validate_bootstrap(entry['bootstrap'])
    identity = hashlib.sha256(nodes.pack([bundle['pin']['genesis_hash'], entry['owner_profile'], entry['native_profile']])).hexdigest()[:24]
    if entry['id'] != identity:
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
    if type(entry['endpoints']) is not list or len(entry['endpoints']) > MAX_ENDPOINTS:
        raise ValueError('GG_PROTOCOL_CONNECTION_ENDPOINT_LIMIT')
    for endpoint in entry['endpoints']:
        setup._endpoint_document(endpoint, bundle)
    if type(entry['limits']) is not dict or set(entry['limits'])-{'cpu_percent','memory_mb','threads'}:
        raise ValueError('GG_NODE_DEVICE_LIMITS')
    return entry


def read_catalog():
    path = root()/'catalog.json'
    if not path.exists():
        return {'schema': SCHEMA, 'connections': []}
    value = setup.read_public(str(path), MAX_BYTES)
    if (type(value) is not dict or set(value) != {'schema','connections'} or value['schema'] not in (SCHEMA, LEGACY_SCHEMA)
            or type(value['connections']) is not list or len(value['connections']) > MAX_CONNECTIONS):
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
    if value['schema'] == LEGACY_SCHEMA:
        # An old catalogue did not record the originating mode. Never infer it
        # from a name, cached certificate or native-start intent. Re-importing
        # the existing operator plan supplies its explicit role without reset.
        for entry in value['connections']:
            if type(entry) is not dict or 'base_role' in entry:
                raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
            entry['base_role'] = None
        value['schema'] = SCHEMA
    for entry in value['connections']:
        validate_entry(entry)
    if len({e['id'] for e in value['connections']}) != len(value['connections']):
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE')
    return value


def write_catalog(directory, value):
    raw = nodes.pack(value)
    if len(raw) > MAX_BYTES:
        raise ValueError('GG_PROTOCOL_CONNECTION_STORE_LIMIT')
    temporary = directory/('catalog-'+secrets.token_hex(12)+'.tmp')
    try:
        with os.fdopen(secure_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_replace(temporary, directory/'catalog.json')
    finally:
        if temporary.exists():
            temporary.unlink()


def remember(config, bundle, endpoint=None, label=None, *, initial_limits=None):
    setup.validate_operator_start(config)
    if config['role'] not in ('LIGHT','REPLICA'):
        return None
    if (config['producer'] or config['mining'] is not None or config['pools'] or config['relay'] is not None
            or config['account_submissions'] or config['pool_work'] is not None):
        return None  # Advanced service plans never become automatic startup effects.
    identity = hashlib.sha256(nodes.pack([bundle['pin']['genesis_hash'], config['owner_profile'], config['native_profile']])).hexdigest()[:24]
    entry = dict(id=identity, label=label or 'DAGoblin TESTNET', owner_profile=config['owner_profile'],
                 native_profile=config['native_profile'], base_role=config['role'], account_profiles=list(config['account_profiles']),
                 bootstrap=deepcopy(bundle), endpoints=[] if endpoint is None else [deepcopy(endpoint)],
                 limits=deepcopy(initial_limits) if initial_limits is not None else {})
    validate_entry(entry)
    with locked() as directory:
        catalog = read_catalog()
        previous = next((e for e in catalog['connections'] if e['id'] == identity), None)
        if previous:
            if previous['bootstrap']['pin'] != entry['bootstrap']['pin']:
                raise ValueError('GG_PROTOCOL_CONNECTION_GENESIS_CHANGED')
            # A re-imported original plan predates wallets added while using
            # this connection. Keep every exact-entry attachment, or refuse
            # the merge rather than silently making a wallet disappear.
            entry['account_profiles'] = list(previous['account_profiles'])
            for name in config['account_profiles']:
                if name not in entry['account_profiles']:
                    entry['account_profiles'].append(name)
            if len(entry['account_profiles']) > MAX_ACCOUNTS:
                raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
            for card in previous['endpoints']:
                if card not in entry['endpoints']:
                    entry['endpoints'].append(card)
            entry['endpoints'] = entry['endpoints'][:MAX_ENDPOINTS]
            if label is None:
                entry['label'] = previous['label']
            entry['limits'] = previous['limits']
            entry['base_role'] = previous['base_role'] or config['role']
        elif len(catalog['connections']) >= MAX_CONNECTIONS:
            raise ValueError('GG_PROTOCOL_CONNECTION_LIMIT')
        catalog['connections'] = [entry]+[e for e in catalog['connections'] if e['id'] != identity]
        write_catalog(directory, catalog)
    return identity


def remember_wallet(controller, account):
    """Attach a live local wallet only to the currently selected connection.

    This remembers discovery, not registration or submission authority. A
    manual operator run has no selected connection to update. Stop clears the
    connection-files handle, so an old selection cannot capture later runs.
    """
    from backend.gg_financial_account import AccountProfile
    selection = getattr(controller, '_connection_selection', None)
    files = getattr(controller, '_connection_files', None)
    if selection is None or files is None:
        return None
    if type(selection) is not dict or type(selection.get('connection_id')) is not str:
        raise ValueError('GG_PROTOCOL_CONNECTION_WALLET_BINDING')
    owner = controller.owner
    node = controller.node
    if (type(account) is not AccountProfile or type(owner) is not nodes.NodeProfile
            or type(account.name) is not str or nodes.NAME.fullmatch(account.name) is None
            or node is None or getattr(node, 'owner', None) is not owner
            or controller.accounts.get(account.name) is not account):
        raise ValueError('GG_PROTOCOL_CONNECTION_WALLET_BINDING')
    with owner._lock, account._lock:
        if (owner._closed or owner._failed or owner._lease is None or owner._db is None
                or account._lease is None):
            raise ValueError('GG_PROTOCOL_CONNECTION_WALLET_BINDING')
        account._check()
        anchor = account.anchor()
        if anchor is None or anchor != node.anchor:
            raise ValueError('GG_PROTOCOL_CONNECTION_WALLET_BINDING')
        with locked() as directory:
            catalog = read_catalog()
            entry = next((e for e in catalog['connections'] if e['id'] == selection['connection_id']), None)
            if (entry is None or entry['owner_profile'] != owner.name or entry['bootstrap']['pin'] != anchor
                    or controller.owner is not owner or controller.node is not node
                    or controller.accounts.get(account.name) is not account
                    or getattr(controller, '_connection_selection', None) is not selection
                    or getattr(controller, '_connection_files', None) is not files):
                raise ValueError('GG_PROTOCOL_CONNECTION_WALLET_BINDING')
            if account.name in entry['account_profiles']:
                return entry['id']
            if len(entry['account_profiles']) >= MAX_ACCOUNTS:
                raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
            entry['account_profiles'].append(account.name)
            write_catalog(directory, catalog)
            return entry['id']


def choices():
    return {'schema': SCHEMA, 'connections': [
        {'id':e['id'], 'label':e['label'], 'profile':e['native_profile'],
         'roles':['LIGHT','REPLICA'], 'has_light_routes':bool(e['endpoints']), 'limits':deepcopy(e['limits']),
         'mode_setup_required':e['base_role'] is None}
        for e in read_catalog()['connections']], 'contact_verified':False}


def save_plan(args):
    config = setup.read_public(args['path'], 16384)
    setup.validate_operator_start(config)
    bundle = setup.read_public(setup._relative(args['path'], config['bootstrap_path']))
    endpoint = setup.read_public(args['endpoint_path']) if args.get('endpoint_path') else None
    if config['role'] == 'LIGHT' and endpoint is None:
        raise ValueError('GG_PROTOCOL_SIGNED_ENDPOINT_REQUIRED')
    identity = remember(config, bundle, endpoint, args.get('label'))
    if identity is None:
        raise ValueError('GG_PROTOCOL_CONNECTION_IDLE_PLAN_REQUIRED')
    return {'state':'SAVED', 'connection':identity, 'node_started':False}


def configure(args):
    limits = args.get('limits')
    if type(limits) is not dict:
        raise ValueError('GG_NODE_DEVICE_LIMITS')
    setup.dispatch(None, 'protocol.device_plan', {'role':'REPLICA', 'limits':limits})
    with locked() as directory:
        catalog = read_catalog()
        candidates = [e for e in catalog['connections'] if args.get('connection') is None or e['id'] == args['connection']]
        if len(candidates) != 1:
            raise ValueError('GG_PROTOCOL_CHOOSE_NETWORK')
        candidates[0]['limits'] = deepcopy(limits)
        write_catalog(directory, catalog)
    return {'state':'SAVED', 'applies_on_next_connection':True, 'node_started':False}


def _mode_profile(controller, entry, role, directory):
    """Separate remote-header cache from full local history; share the wallet.

    Each mode resumes its own protected identity and monotonic checkpoint. A
    new replica starts a genuinely fresh local store, never a reset Light
    checkpoint. The base profile is verified even when using the other mode.
    """
    if entry['base_role'] is None:
        raise ValueError('GG_PROTOCOL_CONNECTION_MODE_SETUP_REQUIRED')
    owner = setup._owner(controller, entry['owner_profile'])
    base = entry['native_profile']
    if base not in controller.replicas:
        controller.dispatch('protocol.replica_open', {'profile':base})
    original = controller.replicas[base]
    if original._body.get('owner_key') != owner.descriptor()['public_keys'][0]:
        raise ValueError('GG_PROTOCOL_OWNER_MISMATCH')
    if original.anchor() != entry['bootstrap']['pin']:
        raise ValueError('GG_PROTOCOL_BOOTSTRAP_PROFILE_MISMATCH')
    if role == entry['base_role']:
        return base
    from backend.gg_observer_profile import profile_path
    name = 'Mode_'+entry['id']+'_'+('L' if role == 'LIGHT' else 'R')
    if name not in controller.replicas:
        if profile_path(name).exists():
            controller.dispatch('protocol.replica_open', {'profile':name})
        else:
            try:
                setup.dispatch(controller, 'protocol.client_create', dict(owner_profile=entry['owner_profile'],
                    profile=name, role=role, bootstrap_path=str(directory/'bootstrap.json'),
                    label=entry['label'][:48]+' / '+role, path=str(directory/'mode-card.json')))
            except ValueError as error:
                if str(error) != 'GG_OBSERVER_PROFILE_EXISTS_USE_RESUME':
                    raise
                controller.dispatch('protocol.replica_open', {'profile':name})
    profile = controller.replicas[name]
    if profile._body.get('owner_key') != owner.descriptor()['public_keys'][0]:
        raise ValueError('GG_PROTOCOL_OWNER_MISMATCH')
    if profile.anchor() != entry['bootstrap']['pin']:
        raise ValueError('GG_PROTOCOL_BOOTSTRAP_PROFILE_MISMATCH')
    return name


def _prefer_route(entry, card):
    with locked() as directory:
        catalog = read_catalog()
        current = next((e for e in catalog['connections'] if e['id'] == entry['id']), None)
        if current is None or any(current[k] != entry[k] for k in ('bootstrap','owner_profile','native_profile','base_role')):
            raise ValueError('GG_PROTOCOL_CONNECTION_GENESIS_CHANGED')
        current['endpoints'] = [deepcopy(card)]+[e for e in current['endpoints'] if e != card]
        current['endpoints'] = current['endpoints'][:MAX_ENDPOINTS]
        write_catalog(directory, catalog)


def connect(controller, args):
    from backend import gg_protocol_reconnect as reconnect
    reconnect.explicit_connect(controller,args)
    generation = args.get('expected_generation', getattr(controller, '_connection_generation', 0))
    if type(generation) is not int or generation != getattr(controller, '_connection_generation', 0):
        raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
    role = args.get('role', 'LIGHT')
    if role not in ('LIGHT','REPLICA'):
        raise ValueError('GG_PROTOCOL_NODE_ROLE')
    entries = read_catalog()['connections']
    if args.get('connection') is not None:
        entries = [e for e in entries if e['id'] == args['connection']]
    if not entries:
        raise ValueError('GG_PROTOCOL_NO_SAVED_NETWORK')
    if len(entries) != 1:
        raise ValueError('GG_PROTOCOL_CHOOSE_NETWORK')
    entry = entries[0]
    if controller.node is not None:
        raise ValueError('GG_PROTOCOL_STOP_OWNED_NODE_FIRST')
    if role == 'LIGHT' and not entry['endpoints']:
        raise ValueError('GG_PROTOCOL_NO_SIGNED_LIGHT_ROUTE')
    # Size before opening protected profiles. This is common to both frontends.
    limits = args.get('limits', entry['limits'])
    setup.dispatch(None, 'protocol.device_plan', {'role':role, 'limits':limits})
    temporary = tempfile.TemporaryDirectory(prefix='gg-network-connect-')
    token = threading.Event()
    controller._connection_cancel = token
    controller._connection_thread = threading.get_ident()
    selected = False
    try:
        directory = Path(temporary.name)
        setup.write_public(str(directory/'bootstrap.json'), entry['bootstrap'])
        profile = _mode_profile(controller, entry, role, directory)
        setup.write_public(str(directory/'options.json'),
            {'account_profiles':entry['account_profiles'], 'device_limits':limits})
        candidates = entry['endpoints'] if role == 'LIGHT' else [None]
        for index, card in enumerate(candidates):
            generation = reconnect.checkpoint(controller,generation)
            if token.is_set() or generation != getattr(controller, '_connection_generation', 0):
                raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
            settings = dict(owner_profile=entry['owner_profile'], profile=profile, role=role,
                bootstrap_path=str(directory/'bootstrap.json'), options_path=str(directory/'options.json'),
                output_dir=str(directory/('attempt-'+str(index))), remember=False)
            if card is not None:
                setup.write_public(str(directory/('endpoint-'+str(index)+'.json')), card)
                settings['endpoint_path'] = str(directory/('endpoint-'+str(index)+'.json'))
            prepared = setup.dispatch(controller, 'protocol.start_plan', settings)
            if token.is_set() or generation != getattr(controller, '_connection_generation', 0):
                raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
            try:
                result = controller.dispatch('protocol.run', {'path':prepared['path']})
            except ValueError as error:
                generation = reconnect.checkpoint(controller,generation)
                operation = controller._reconnect_op
                if operation is not None and operation.thread == threading.get_ident() and str(error) not in reconnect.TRANSIENT:
                    raise
                if not str(error).startswith(('GG_PROTOCOL_RELAY_', 'GG_PROTOCOL_TRANSPORT_')):
                    raise
                continue
            generation = reconnect.checkpoint(controller,generation)
            if token.is_set() or generation != getattr(controller, '_connection_generation', 0):
                controller.stop_node()
                raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
            controller._connection_files = temporary
            controller._connection_selection = {'label':entry['label'], 'role':role, 'routes_tried':index+1,
                'connection_id':entry['id'], 'device_limits':deepcopy(limits)}
            selected = True
            if card is not None:
                try:
                    _prefer_route(entry, card)
                    controller._connection_selection['route_preference_saved'] = True
                except (OSError, ValueError):
                    # A preference cache failure does not turn an authenticated
                    # live node into a failed economic operation or a retry.
                    controller._connection_selection['route_preference_saved'] = False
            result.setdefault('protocol_network', {})['connection'] = deepcopy(controller._connection_selection)
            return result
        raise ValueError('GG_PROTOCOL_NETWORK_UNAVAILABLE')
    finally:
        controller._connection_cancel = None
        controller._connection_thread = None
        if not selected:
            pending = getattr(controller, '_codec_pending_light', None)
            watcher = getattr(controller, '_thread', None)
            if controller.node is not None or pending is not None or watcher is not None and watcher.is_alive():
                controller._connection_files = temporary
            else:
                temporary.cleanup()
