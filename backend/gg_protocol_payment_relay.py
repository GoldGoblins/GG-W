"""Borrow an authenticated payment relay without borrowing its financial truth.

The owning full node remains the source of account/receipt verification. This
adapter owns only an auxiliary proof transport, using an already open protected
client identity and the exact signed connection chosen by the user. It never
creates a profile, wallet, owner, pin or chain, and never closes borrowed keys.
"""
from copy import deepcopy
import errno
import tempfile
from pathlib import Path

from backend import gg_native_resources as resources
from backend import gg_protocol_connections as connections
from backend import gg_protocol_setup as setup


def _main_node(controller):
    node=controller._node()
    if controller._cancel.is_set():
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_STOPPED')
    stopped=getattr(controller,'_payment_relay_stop_epoch',None)
    if stopped is not None and stopped[0] is node and stopped[1] is node._node:
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_STOPPED')
    return node


def _selection(controller,node):
    selected=getattr(controller,'_connection_selection',None) or {}
    identifier=selected.get('connection_id')
    if type(identifier) is not str:
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_CONFIGURATION_REQUIRED')
    entries=[row for row in connections.read_catalog()['connections'] if row['id']==identifier]
    if len(entries)!=1:
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_CONFIGURATION_REQUIRED')
    entry=entries[0]
    owner=controller.owner
    if (owner is None or owner.name!=entry['owner_profile'] or node.owner is not owner
            or entry['bootstrap']['pin']!=node.anchor):
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_SOURCE_CHANGED')
    profile=controller.replicas.get(entry['native_profile'])
    if (profile is None or profile.anchor()!=node.anchor
            or profile._body.get('owner_key')!=owner.descriptor()['public_keys'][0]
            or profile._closed or profile._failed or profile._lease is None or profile._db is None):
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_CLIENT_REQUIRED')
    if not entry['endpoints']:
        raise ValueError('GG_PROTOCOL_NO_SIGNED_LIGHT_ROUTE')
    # Preserve the full node's captured owner envelope. A separate Light sizing
    # request could disagree with the already live shared native owner group.
    policy=resources.current(node)
    binding={'node':node,'epoch':node._node,'owner':owner,'owner_db':owner._db,
        'owner_lease':owner._lease,'profile':profile,'profile_db':profile._db,
        'profile_lease':profile._lease,'connection_id':identifier,'resources':policy.wire()}
    return entry,binding


def _same_source(controller,binding):
    node=controller.node
    owner=binding['owner'];profile=binding['profile']
    if (node is not binding['node'] or node is None or node._node is not binding['epoch']
            or controller.owner is not owner or controller._cancel.is_set()
            or not node.process_ready() or owner._closed or owner._failed
            or profile._closed or profile._failed
            or owner._db is not binding['owner_db'] or owner._lease!=binding['owner_lease']
            or profile._db is not binding['profile_db'] or profile._lease!=binding['profile_lease']
            or controller.replicas.get(profile.name) is not profile
            or (getattr(controller,'_connection_selection',None) or {}).get('connection_id')!=binding['connection_id']):
        return False
    stopped=getattr(controller,'_payment_relay_stop_epoch',None)
    return not (stopped is not None and stopped[0] is node and stopped[1] is node._node)


def _check_source(controller,binding):
    if not _same_source(controller,binding):
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_SOURCE_CHANGED')
    if resources.current(binding['node']).wire()!=binding['resources']:
        raise ValueError('GG_NATIVE_RESOURCE_PROFILE_CHANGED')


def _capabilities(aux):
    node=aux._node()
    value=node._call({'method':'account_capabilities'})
    if (type(value) is not dict or value.get('schema')!='gg.protocol.payment-capabilities.v1'
            or value.get('accepts_payment_originals') is not True or value.get('receipt_lookup') is not True
            or value.get('payments_executed_asserted') is not False):
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_UNSUPPORTED')
    return value


def _retire(controller,aux):
    """Prove the auxiliary terminal before dropping any borrowed references."""
    try:
        aux.stop_node()
    except Exception as error:
        # The owner keeps this exact auxiliary, including a partially built
        # native pipe, so a pending retirement can never start a replacement.
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_STOP_PENDING') from error
    if (aux.node is not None or getattr(aux,'_codec_pending_light',None) is not None
            or getattr(aux,'_codec_client',None) is not None
            or any(thread.is_alive() for thread in aux._transfers.values())):
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_STOP_PENDING')
    if getattr(controller,'_payment_relay_runtime',None) is aux:
        controller._payment_relay_runtime=None
    # stop_node does not close these collections. They belonged to the main
    # runtime throughout; clearing references here does not release a profile.
    aux.replicas.clear()
    aux.owner=None


def request_stop(controller):
    """Signal only; the caller retires this transport before releasing keys."""
    node=controller.node
    controller._payment_relay_stop_epoch=(node,node._node if node is not None else None)
    aux=getattr(controller,'_payment_relay_runtime',None)
    if aux is not None and aux is not controller:
        aux.request_stop()


def close(controller):
    """Retire just the borrowed transport; NEVER call auxiliary.close()."""
    with controller._control:
        aux=getattr(controller,'_payment_relay_runtime',None)
        if aux is None:return
        if aux is controller:raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_OWNERSHIP')
        _retire(controller,aux)


def _route_failure(error):
    if isinstance(error,ValueError):
        return str(error) in {
            'GG_PROTOCOL_PAYMENT_RELAY_UNSUPPORTED','GG_PROTOCOL_RELAY_METHOD',
            'GG_PROTOCOL_RELAY_DISCONNECTED','GG_PROTOCOL_RELAY_IDENTITY',
            'GG_PROTOCOL_RELAY_TIMEOUT','GG_PROTOCOL_RELAY_START_TIMEOUT',
            'GG_PROTOCOL_RELAY_RESPONSE','GG_PROTOCOL_RELAY_REQUEST_FAILED',
            'GG_PROTOCOL_RELAY_QUEUE_FULL','GG_PROTOCOL_RELAY_ACCOUNT_ADMISSION_DISABLED'}
    # Do not reinterpret local filesystem/resource failures as route failures.
    if isinstance(error,OSError):
        return (getattr(error,'errno',None) in (errno.ECONNREFUSED,errno.ECONNRESET,errno.ETIMEDOUT,
                errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EPIPE)
            or getattr(error,'winerror',None) in (10051,10054,10060,10061,10065))
    return False


def ensure(controller,*,reviewed=None):
    """Return the current Light runtime or an explicitly prepared relay client.

    A full node's auxiliary uses an existing client identity and public signed
    routes only. It does not own financial profiles or an independent watcher.
    The caller must continue to verify final account/receipt facts on its main
    node, and must keep its finite operation/lifetime bound in force.
    A reviewed connection can only be reused for its exact transport lifetime.
    """
    if reviewed is not None:
        # Stop can hold the command lock while joining the payment worker.
        # Checking an existing connection needs no transport lifecycle lock.
        node=_main_node(controller)
        relay,relay_node,epoch=reviewed
        if (relay.node is not relay_node or relay_node._node is not epoch
                or not relay_node.process_ready() or relay._cancel.is_set()):
            raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
        if relay is controller:
            if node.role!='LIGHT':raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
        else:
            saved=getattr(relay,'_payment_relay_binding',None)
            if getattr(controller,'_payment_relay_runtime',None) is not relay or saved is None:
                raise ValueError('GG_PAYMENT_ROUTE_CHANGED')
            _check_source(controller,saved)
        return relay
    with controller._control:
        node=_main_node(controller)
        existing=getattr(controller,'_payment_relay_runtime',None)
        if existing is not None:
            saved=getattr(existing,'_payment_relay_binding',None)
            if saved is None or not _same_source(controller,saved):
                _retire(controller,existing)
                raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_SOURCE_CHANGED')
        if node.role=='LIGHT':
            if existing is not None:_retire(controller,existing)
            return controller
        if node.role not in ('REPLICA','VALIDATOR'):
            raise ValueError('GG_PROTOCOL_NODE_ROLE')
        entry,binding=_selection(controller,node)
        if existing is not None:
            saved=getattr(existing,'_payment_relay_binding',None)
            try:_check_source(controller,saved)
            except BaseException:
                _retire(controller,existing)
                raise
            if saved['connection_id']!=binding['connection_id'] or saved['profile'] is not binding['profile']:
                _retire(controller,existing)
                raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_SOURCE_CHANGED')
            if existing.node is not None and existing.node.process_ready() and not existing._cancel.is_set():
                try:
                    _capabilities(existing)
                    _check_source(controller,saved)
                    return existing
                except BaseException as error:
                    _retire(controller,existing)
                    _check_source(controller,binding)
                    if not _route_failure(error):raise
            else:
                _retire(controller,existing)

        # Dynamic import avoids a runtime -> payments -> relay -> runtime cycle.
        from backend.gg_protocol_runtime import ProtocolRuntime
        for card in entry['endpoints']:
            _check_source(controller,binding)
            endpoint=setup._endpoint_document(card,entry['bootstrap'])
            aux=ProtocolRuntime()
            aux.owner=controller.owner
            aux.replicas={entry['native_profile']:binding['profile']}
            aux.accounts={}
            aux._payment_relay_binding=binding
            aux._payment_relay_nonpersist_headers=True
            aux._payment_relay_transport_only=True
            aux._payment_relay_binary=node.binary
            aux._payment_relay_stamp=node._stamp
            # Retain before any constructor/start can attach a native child.
            controller._payment_relay_runtime=aux
            temporary=None
            try:
                temporary=tempfile.TemporaryDirectory(prefix='gg-payment-relay-')
                aux._connection_files=temporary
                settings=deepcopy(endpoint)
                settings['resources']=deepcopy(binding['resources'])
                path=Path(temporary.name)/'settings.json'
                setup.write_public(str(path),settings)
                _check_source(controller,binding)
                aux.dispatch('protocol.light_start',{'profile':entry['native_profile'],'settings_path':str(path)})
                _check_source(controller,binding)
                _capabilities(aux)
                _check_source(controller,binding)
                return aux
            except BaseException as error:
                # Successful retirement removes the settings directory via the
                # standard runtime path. Pending retirement retains both refs.
                _retire(controller,aux)
                _check_source(controller,binding)
                if not _route_failure(error):raise
        raise ValueError('GG_PROTOCOL_PAYMENT_RELAY_UNAVAILABLE')
