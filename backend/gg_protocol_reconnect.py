"""Finite same-connection recovery; no economic operation is replayed.

Automatic recovery is one bounded allowance per explicit connection intent.
Only a remembered idle Light observer may spend it. Native identity stores,
wallet originals and verified certificate floors remain owned by the runtime.
"""
from copy import deepcopy
import threading
import time

from backend import gg_protocol_connections as connections, gg_protocol_setup as setup
from backend.gg_node_store import NodeProfile, pack
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_protocol_node import OwnedProtocolNode

COMMANDS = {'protocol.reconnect':{'connection','role','limits','expected_generation'}}
ACTIVE = {'WAITING','RETIRING','CONNECTING','VERIFYING'}
TRANSIENT = frozenset({
    'GG_PROTOCOL_RELAY_DISCONNECTED','GG_PROTOCOL_RELAY_STOPPED','GG_PROTOCOL_RELAY_TIMEOUT',
    'GG_PROTOCOL_RELAY_START_TIMEOUT','GG_PROTOCOL_LIGHT_STOPPED','GG_PROTOCOL_NETWORK_UNAVAILABLE',
    'GG_PROTOCOL_TRANSPORT_DISCONNECTED','GG_PROTOCOL_TRANSPORT_STOPPED','GG_PROTOCOL_TRANSPORT_TIMEOUT',
    'GG_EXTERNAL_RELAY_STOPPED',
})
SECONDS = 45
MAX_ATTEMPTS = 3


def _require(value,code):
    if not value: raise ValueError('GG_PROTOCOL_RECONNECT_'+code)


def initialize(controller):
    controller._reconnect_lock = threading.RLock()
    controller._reconnect_op = None
    controller._reconnect_monitor = None
    controller._reconnect_auto_used = False
    controller._reconnect_status = {'state':'IDLE','automatic':False,'attempt':0,'max_attempts':MAX_ATTEMPTS,'last_error':''}


def _status(controller,op,state,*,error=''):
    with controller._reconnect_lock:
        if controller._reconnect_op is not op: return
        controller._reconnect_status = {'state':state,'automatic':op.automatic,'attempt':op.attempt,
            'max_attempts':1 if op.role == 'REPLICA' else MAX_ATTEMPTS,'last_error':error}


def observation(controller):
    # Status records are replaced as whole immutable-by-convention values.
    # snapshot already owns _view_lock; never invert it with cancellation.
    return deepcopy(controller._reconnect_status)


def _entry(controller,identifier):
    entry = next((e for e in connections.read_catalog()['connections'] if e['id'] == identifier),None)
    _require(entry is not None,'CONNECTION_REQUIRED')
    return entry


def _fingerprint(entry):
    return pack({k:entry[k] for k in ('id','owner_profile','native_profile','base_role','bootstrap','account_profiles')}
        | {'endpoints':sorted((pack(c).decode('utf-8') for c in entry['endpoints']))})


def _idle(controller):
    node = controller.node
    _require(node is None or node.role in ('LIGHT','REPLICA'),'BUSY')
    _require(controller.producer is None and not controller.pools and controller._relay is None
        and controller._codec_server is None and controller._codec_pending_relay is None
        and controller._codec_relay_attempt is None and not controller._uploads and not controller._drains
        and not (controller._inbox is not None and controller._inbox.entries)
        and not (controller._mine_thread is not None and controller._mine_thread.is_alive())
        and not any(t.is_alive() for t in controller._transfers.values()),'BUSY')
    for record in (controller._operator_start_record,controller._operator_start_request):
        if record is None: continue
        config = record['config']
        _require(not config.get('producer') and config.get('mining') is None and not config.get('pools')
            and config.get('relay') is None and not config.get('account_submissions') and config.get('pool_work') is None,'BUSY')


def _prepare(controller,args,*,automatic=False):
    generation = args.get('expected_generation',getattr(controller,'_connection_generation',0))
    _require(type(generation) is int and generation == getattr(controller,'_connection_generation',0),'CANCELLED')
    selected = getattr(controller,'_connection_selection',None)
    _require(type(selected) is dict and type(selected.get('connection_id')) is str,'CONNECTION_REQUIRED')
    _require(getattr(controller,'_connection_files',None) is not None
        or not automatic and controller.node is None,'CONNECTION_REQUIRED')
    identifier = selected['connection_id']
    _require(args.get('connection',identifier) == identifier,'SOURCE_CHANGED')
    entry = _entry(controller,identifier)
    owner = controller.owner;node = controller.node
    _require(type(owner) is NodeProfile and not owner._closed and not owner._failed and owner._lease is not None
        and owner._db is not None and owner.name == entry['owner_profile'],'SOURCE_CHANGED')
    base = controller.replicas.get(entry['native_profile'])
    _require(base is not None and not base._closed and not base._failed and base._lease is not None
        and base.anchor() == entry['bootstrap']['pin']
        and base._body['owner_key'] == owner.descriptor()['public_keys'][0],'SOURCE_CHANGED')
    if node is not None:
        _require(node.owner is owner and node.anchor == entry['bootstrap']['pin'],'SOURCE_CHANGED')
    role = args.get('role',selected.get('role'))
    _require(role in ('LIGHT','REPLICA'),'ROLE')
    # Automatic recovery resumes the device envelope of this live connection.
    # An explicit reconnect can still adopt updated saved settings or overrides.
    default_limits = selected.get('device_limits',entry['limits']) if automatic else entry['limits']
    limits = deepcopy(args.get('limits',default_limits))
    setup.dispatch(None,'protocol.device_plan',{'role':role,'limits':limits})
    _idle(controller)
    return entry,owner,node,role,limits,generation


class _Operation:
    def __init__(self,prepared,automatic,*,deadline=None):
        self.entry,self.owner,self.node,self.role,self.limits,self.generation = prepared
        self.fingerprint = _fingerprint(self.entry)
        self.database = self.owner._db;self.lease = self.owner._lease
        self.automatic = automatic;self.cancel = threading.Event()
        self.deadline = time.monotonic()+SECONDS if deadline is None else deadline
        self.attempt = 0;self.thread = None;self.timer = None;self.stop_generation = None;self.timed_out = False
        self.retirement_started = False
        self.handed_off = False


def _identity(controller,op):
    _require(controller._reconnect_op is op and not op.cancel.is_set(),'CANCELLED')
    _require(op.handed_off or time.monotonic() < op.deadline,'DEADLINE')
    _require(controller.owner is op.owner and not op.owner._closed and not op.owner._failed
        and op.owner._db is op.database and op.owner._lease == op.lease,'SOURCE_CHANGED')
    _require(getattr(controller,'_connection_generation',0) == op.generation,'CANCELLED')
    # Preflight already verified the complete signed bootstrap/cards. Polling
    # compares those exact values without repeatedly opening cold SDK verifiers.
    catalog = setup.read_public(str(connections.root()/'catalog.json'),connections.MAX_BYTES)
    _require(type(catalog) is dict and catalog.get('schema') == connections.SCHEMA
        and type(catalog.get('connections')) is list and len(catalog['connections']) <= connections.MAX_CONNECTIONS,'SOURCE_CHANGED')
    entries = [e for e in catalog['connections'] if type(e) is dict and e.get('id') == op.entry['id']]
    _require(len(entries) == 1 and _fingerprint(entries[0]) == op.fingerprint,'SOURCE_CHANGED')
    if controller.node is not None:
        _require(controller.node is op.node and controller.node.owner is op.owner
            and controller.node.anchor == op.entry['bootstrap']['pin'],'SOURCE_CHANGED')


def checkpoint(controller,generation=None):
    """Fence a connect boundary, rebased only by a completed owned stop."""
    op = controller._reconnect_op
    if op is None or op.thread != threading.get_ident(): return generation
    if op.node is None and controller.node is not None: op.node = controller.node
    _identity(controller,op)
    return op.generation


def bind_node(controller,node):
    op = controller._reconnect_op
    if op is None or op.thread != threading.get_ident(): return
    _identity(controller,op)
    _require(node.owner is op.owner and node.anchor == op.entry['bootstrap']['pin'],'SOURCE_CHANGED')
    op.node = node


def stop_requested(controller):
    """Called before runtime cancellation; never wait for its command lock."""
    with controller._reconnect_lock:
        controller._reconnect_monitor = None
        op = controller._reconnect_op
        if op is None:
            controller._reconnect_status = {'state':'IDLE','automatic':False,'attempt':0,
                'max_attempts':MAX_ATTEMPTS,'last_error':''}
            return False
        internal = op.thread == threading.get_ident() and not op.cancel.is_set()
        if internal:
            op.stop_generation = getattr(controller,'_connection_generation',0)
        else:
            op.cancel.set()
            _status(controller,op,'FAILED' if op.timed_out else 'CANCELLED',
                error='GG_PROTOCOL_RECONNECT_DEADLINE' if op.timed_out else '')
        return internal


def stopped(controller):
    op = controller._reconnect_op
    if op is None or op.thread != threading.get_ident() or op.stop_generation is None: return
    _require(not op.cancel.is_set(),'CANCELLED')
    _require(getattr(controller,'_connection_generation',0) == op.stop_generation+1,'CANCELLED')
    _require(controller.node is None and controller._codec_pending_light is None and controller._codec_client is None
        and controller._thread is None,'STOP_PENDING')
    op.generation = getattr(controller,'_connection_generation',0);op.node = None;op.stop_generation = None
    _identity(controller,op)


def cancel(controller,*,reset=False):
    with controller._reconnect_lock:
        controller._reconnect_monitor = None
        op = controller._reconnect_op
        if op is not None:
            op.cancel.set();_status(controller,op,'CANCELLED')
        if reset: controller._reconnect_auto_used = False
        if op is None:
            controller._reconnect_status = {'state':'IDLE','automatic':False,'attempt':0,
                'max_attempts':MAX_ATTEMPTS,'last_error':''}


def explicit_connect(controller,args):
    generation = args.get('expected_generation',getattr(controller,'_connection_generation',0))
    if type(generation) is not int or generation != getattr(controller,'_connection_generation',0):
        raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
    with controller._reconnect_lock:
        op = controller._reconnect_op
        if op is not None and op.thread == threading.get_ident(): return
        cancel(controller,reset=True)
        if op is not None and op.retirement_started and controller.node is op.node: controller.request_stop()


def _deadline(controller,op):
    # Hold the operation lock through the stop signal: a late timer can never
    # race a completed operation into stopping a future explicit connection.
    with controller._reconnect_lock:
        if controller._reconnect_op is not op or op.cancel.is_set() or op.handed_off: return
        if getattr(controller,'_connection_generation',0) != op.generation: return
        current = controller.node
        pending = controller._codec_pending_light
        if current is not None and current is not op.node: return
        if current is None and pending is not None and pending is not op.node: return
        op.timed_out = True;op.cancel.set();_status(controller,op,'FAILED',error='GG_PROTOCOL_RECONNECT_DEADLINE')
        if op.retirement_started: controller.request_stop()


def _restored(controller,op):
    node = controller.node
    if node is None or node is not op.node: return False
    with controller._view_lock:
        value = controller._view
        return bool(not controller._error and controller._verified_node is node and controller._verified_epoch is node._node
            and type(value) is dict and value.get('node_ready') is True and value.get('connection_state') == 'CONNECTED'
            and value.get('state_root') and type(value.get('certificate_height')) is int and value['certificate_height']>0
            and type(value.get('network_contact_at')) in (int,float) and 0 <= time.time()-value['network_contact_at'] <= 5
            and node.process_ready())


class _ReplicaMonitor:
    def __init__(self,controller,op):
        self.node = op.node;self.owner = op.owner;self.database = op.database;self.lease = op.lease
        self.profile = self.node.profile;self.profile_database = self.profile._db;self.profile_lease = self.profile._lease
        self.generation = op.generation;self.pin = pack(self.node.anchor);self.connection = op.entry['id']
        self.epoch = self.node._node;self.starting = not self.node.process_ready();self.attempt = op.attempt


def _monitor_valid(controller,monitor):
    node = monitor.node;owner = monitor.owner;profile = monitor.profile
    selected = getattr(controller,'_connection_selection',None)
    return bool(controller._reconnect_monitor is monitor and not controller._cancel.is_set()
        and controller.node is node and type(node) is OwnedProtocolNode and node.role == 'REPLICA'
        and controller.owner is owner and node.owner is owner and not owner._closed and not owner._failed
        and owner._db is monitor.database and owner._lease == monitor.lease
        and node.profile is profile and not profile._closed and not profile._failed
        and profile._db is monitor.profile_database and profile._lease == monitor.profile_lease
        and getattr(controller,'_connection_generation',0) == monitor.generation
        and pack(node.anchor) == monitor.pin and type(selected) is dict and selected.get('connection_id') == monitor.connection)


def _monitor_status(controller,monitor,state,error=''):
    if controller._reconnect_monitor is monitor:
        controller._reconnect_status = {'state':state,'automatic':False,'attempt':monitor.attempt,
            'max_attempts':1,'last_error':error}


def replica_handoff(controller,node):
    """The ordinary owned async observer now owns this one Replica startup."""
    with controller._reconnect_lock:
        op = controller._reconnect_op
        if op is None or op.thread != threading.get_ident() or op.automatic or op.role != 'REPLICA': return
        if op.handed_off: return
        _identity(controller,op)
        _require(node is op.node and type(node) is OwnedProtocolNode and node.role == 'REPLICA','SOURCE_CHANGED')
        if controller._operator_start_state == 'FAILED':
            raise ValueError(controller._operator_start_error or 'GG_PROTOCOL_RECONNECT_START_FAILED')
        op.handed_off = True
        if op.timer is not None: op.timer.cancel()
        monitor = _ReplicaMonitor(controller,op);controller._reconnect_monitor = monitor
        _monitor_status(controller,monitor,'VERIFYING')
        if _restored(controller,monitor):
            _monitor_status(controller,monitor,'RESTORED');controller._reconnect_monitor = None


def replica_started(controller,node):
    # Called by the existing async startup worker, outside _view_lock. This
    # one transition binds a placeholder startup epoch to its actual child.
    with controller._reconnect_lock:
        monitor = controller._reconnect_monitor
        if monitor is None or monitor.node is not node or not monitor.starting: return
        if not _monitor_valid(controller,monitor): return
        monitor.epoch = node._node;monitor.starting = False


def verified(controller,node):
    """A verified poll can finish a handed-off Replica; it never starts work."""
    with controller._reconnect_lock:
        monitor = controller._reconnect_monitor
        if monitor is None or monitor.node is not node: return
        if not _monitor_valid(controller,monitor) or not monitor.starting and monitor.epoch is not node._node:
            _monitor_status(controller,monitor,'CANCELLED','GG_PROTOCOL_RECONNECT_SOURCE_CHANGED')
            controller._reconnect_monitor = None;return
        if monitor.starting: return
        if _restored(controller,monitor):
            _monitor_status(controller,monitor,'RESTORED');controller._reconnect_monitor = None


def replica_failed(controller,node,error):
    with controller._reconnect_lock:
        monitor = controller._reconnect_monitor
        if monitor is None or monitor.node is not node or not _monitor_valid(controller,monitor): return
        _monitor_status(controller,monitor,'FAILED',controller._code(error));controller._reconnect_monitor = None


def _wait(controller,op,seconds):
    _identity(controller,op)
    if op.cancel.wait(min(seconds,max(0,op.deadline-time.monotonic()))): _require(False,'CANCELLED')
    _identity(controller,op)


def _execute(controller,op):
    op.thread = threading.get_ident()
    op.timer = threading.Timer(max(0,op.deadline-time.monotonic()),_deadline,args=(controller,op))
    op.timer.daemon = True;op.timer.start()
    locked = False
    try:
        while not controller._control.acquire(timeout=.05): _identity(controller,op)
        locked = True;_identity(controller,op);_idle(controller)
        for index,delay in enumerate((1,2,4)):
            op.attempt = index+1;_status(controller,op,'WAITING')
            if op.automatic or index: _wait(controller,op,delay)
            _identity(controller,op);_idle(controller)
            op.retirement_started = True
            _status(controller,op,'RETIRING');controller.stop_node();_identity(controller,op)
            _status(controller,op,'CONNECTING')
            try:
                connections.connect(controller,{'connection':op.entry['id'],'role':op.role,
                    'limits':op.limits,'expected_generation':op.generation})
                if op.handed_off: return
                if op.role == 'REPLICA':
                    checkpoint(controller);replica_handoff(controller,controller.node);return
                checkpoint(controller);_status(controller,op,'VERIFYING')
                while not _restored(controller,op):
                    error = controller._error
                    if error and transient(controller,controller.node,error): raise ValueError(error)
                    if error and error not in ('GG_PROTOCOL_NODE_RECOVERING','GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED'):
                        raise ValueError(error)
                    _wait(controller,op,.1)
                _status(controller,op,'RESTORED');return
            except Exception as error:
                _identity(controller,op)
                code = controller._code(error)
                if op.role == 'REPLICA': raise
                if (code not in TRANSIENT and not transient(controller,controller.node,code)) or index == MAX_ATTEMPTS-1: raise
                _status(controller,op,'WAITING',error=code)
        _require(False,'ATTEMPTS_FINISHED')
    except Exception as error:
        code = 'GG_PROTOCOL_RECONNECT_DEADLINE' if op.timed_out else controller._code(error)
        _status(controller,op,'CANCELLED' if op.cancel.is_set() and not op.timed_out else 'FAILED',error=code)
        # Retire only this operation's exact node. An uncertain close is final;
        # no replacement or ordinary economic action follows it.
        if (locked and op.retirement_started and op.stop_generation is None and controller._reconnect_op is op
                and getattr(controller,'_connection_generation',0) == op.generation
                and controller.owner is op.owner and op.owner._db is op.database and op.owner._lease == op.lease
                and controller.node is op.node and controller.node is not None):
            try: controller.stop_node()
            except Exception: pass
    finally:
        if op.timer is not None: op.timer.cancel()
        if locked: controller._control.release()
        with controller._reconnect_lock:
            if controller._reconnect_op is op: controller._reconnect_op = None


def manual(controller,args):
    deadline = time.monotonic()+SECONDS
    with controller._reconnect_lock:
        prepared = _prepare(controller,args)
        _require(controller._reconnect_op is None,'BUSY')
        controller._reconnect_monitor = None
        controller._reconnect_auto_used = False
        op = _Operation(prepared,False,deadline=deadline);controller._reconnect_op = op
        _status(controller,op,'WAITING')
    _execute(controller,op)
    return controller.snapshot()


def transient(controller,node,code):
    if (type(node) is not LightProtocolNode or node.role != 'LIGHT' or controller._cancel.is_set()
            or getattr(node,'_fault','') or getattr(node,'_proof_blocked','')): return False
    if code == 'GG_PROTOCOL_NODE_RECOVERING':
        transport = getattr(node,'_transport',None)
        return transport is not None and not transport.alive()
    return code in TRANSIENT


def schedule(controller,node,error):
    deadline = time.monotonic()+SECONDS
    code = controller._code(error)
    if not transient(controller,node,code): return False
    with controller._reconnect_lock:
        if controller._reconnect_op is not None or controller._reconnect_auto_used or controller.node is not node: return False
        try:
            prepared = _prepare(controller,{'role':'LIGHT'},automatic=True)
            _require(prepared[2] is node,'SOURCE_CHANGED')
        except (ValueError,OSError,KeyError): return False
        controller._reconnect_auto_used = True
        op = _Operation(prepared,True,deadline=deadline);controller._reconnect_op = op
        _status(controller,op,'WAITING',error=code)
        worker = threading.Thread(target=_execute,args=(controller,op),name='GG-bounded-Light-reconnect',daemon=True)
        try: worker.start()
        except Exception as error:
            _status(controller,op,'FAILED',error=controller._code(error));controller._reconnect_op = None
            return False
        return True
