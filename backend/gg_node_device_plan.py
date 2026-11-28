"""Shared device sizing for CLI and Desktop, without starting any node.

This returns a request for the existing native resource policy. Actual applied
limits remain established by SDK READY and the OS policy, never by this plan.
Node role is independent from mining, production and committee membership.
"""
import math
import time

from backend.gg_native_resources import GiB, MiB, NativeResources


def device_snapshot():
    import psutil
    memory = psutil.virtual_memory()
    return {'logical_cpus': psutil.cpu_count(logical=True) or 1,
            'available_bytes': int(memory.available)}


def measure():
    """Bounded local samples with a disposable, domain-separated payment."""
    from backend.gg_dag_hardware import hardware_info
    from backend.gg_financial_wire import check_payment
    from backend.gg_ed25519 import Keypair
    from backend.gg_node_store import pack
    from backend.gg_opencl_sha256 import probe_gpu
    from backend.gg_native_resources import remember_gpu_probe
    import hashlib

    hardware=hardware_info()
    chain='gg-offline-device-measurement'
    anchor=hashlib.sha256(chain.encode('ascii')).hexdigest()
    signer=Keypair.from_seed(hashlib.sha256(b'GG offline device sample, public and disposable').digest())
    recipient=Keypair.from_seed(hashlib.sha256(b'GG offline measurement recipient').digest()).pubkey().hex()
    genesis={'schema':'gg.native.genesis.v7','chain_id':chain,'validators':[],
        'financial_dag':{'producers':[]},'protocol':{'committee':{'members':[]},'initial_producers':[],
            'economics':{'max_supply_atomic':'1'}}}
    body={'version':2,'chain_id':chain,'genesis_hash':anchor,'sender':signer.pubkey().hex(),
        'recipient':recipient,
        'nonce':'0','amount_atomic':'1','max_fee_atomic':'0'}
    payment={'body':body,'signature':signer.sign_message(pack(body)).hex()}
    check_payment(payment,genesis,anchor)
    started=time.perf_counter_ns()
    checks=0
    while checks<256 and time.perf_counter_ns()-started<80_000_000:
        check_payment(payment,genesis,anchor)
        checks+=1
    cpu_elapsed=time.perf_counter_ns()-started

    source=bytes(2*MiB)
    target=bytearray(len(source))
    started=time.perf_counter_ns()
    for _ in range(8):
        target[:]=source
    copy_elapsed=time.perf_counter_ns()-started
    gpu=probe_gpu()
    remember_gpu_probe(gpu is not None)
    return {'scope':'OFFLINE_DEVICE_SAMPLE','cpu_checks_per_second':round(checks*1e9/cpu_elapsed,1) if checks and cpu_elapsed else None,
        'cpu_logical_cores':hardware['logical_cpus'],'memory_total_bytes':hardware['memory_total_bytes'],
        'memory_available_bytes':hardware['memory_available_bytes'],
        'memory_copy_bytes_per_second':round(8*len(source)*1e9/copy_elapsed) if copy_elapsed else None,
        'network_link_bytes_per_second':hardware['network_link_bytes_per_second'],
        'network_basis':hardware['network_basis'],'peer_throughput_bytes_per_second':None,
        'gpu_compute_supported':gpu is not None,'gpu_device_name':gpu['name'] if gpu is not None else None}


def plan(role, limits=None, *, device=None):
    if role not in ('LIGHT', 'REPLICA', 'VALIDATOR'):
        raise ValueError('GG_PROTOCOL_NODE_ROLE')
    if limits is None:
        limits = {}
    if type(limits) is not dict or set(limits)-{'cpu_percent', 'memory_mb', 'threads'}:
        raise ValueError('GG_NODE_DEVICE_LIMITS')
    hardware = device_snapshot() if device is None else device
    if (type(hardware) is not dict or set(hardware) != {'logical_cpus', 'available_bytes'}
            or type(hardware['logical_cpus']) is not int or not 1 <= hardware['logical_cpus'] <= 65536
            or type(hardware['available_bytes']) is not int or hardware['available_bytes'] <= 0):
        raise ValueError('GG_NODE_DEVICE_SNAPSHOT')
    percent = limits.get('cpu_percent', 25)
    if type(percent) not in (int, float) or not math.isfinite(percent) or not 1 <= percent <= 100:
        raise ValueError('GG_NODE_DEVICE_CPU')
    percent = round(float(percent), 2)
    maximum_threads = min(256, hardware['logical_cpus'])
    threads = limits.get('threads')
    if threads is not None and (type(threads) is not int or not 1 <= threads <= maximum_threads):
        raise ValueError('GG_NODE_DEVICE_THREADS')
    automatic_threads = max(1, math.ceil(hardware['logical_cpus']*percent/100))
    if role == 'LIGHT':
        automatic_threads = min(2, automatic_threads)
    threads = min(maximum_threads, automatic_threads) if threads is None else threads
    requested_memory = limits.get('memory_mb')
    if requested_memory is not None and (type(requested_memory) is not int
            or not 512 <= requested_memory <= 1024*1024):
        raise ValueError('GG_NODE_DEVICE_MEMORY')
    # A native process limit is an upper bound, not a memory reservation. The
    # current backend supports no smaller hard process envelope than 512 MiB.
    available_mb = hardware['available_bytes']//MiB
    automatic_memory = max(512, min(512 if role == 'LIGHT' else 4096, available_mb//8))
    memory_mb = automatic_memory if requested_memory is None else requested_memory
    if requested_memory is not None and requested_memory*MiB > hardware['available_bytes']:
        raise ValueError('GG_NODE_DEVICE_MEMORY_UNAVAILABLE')
    memory = memory_mb*MiB
    resources = NativeResources(mode='SERVER', go_max_procs=threads, verify_workers=threads,
        go_heap_bytes=max(96*MiB, (memory_mb//2)*MiB), process_memory_bytes=memory,
        virtual_bytes=max(8*GiB, 2*memory), open_files=1024,
        owner_memory_bytes=memory, owner_cpu_basis_points=round(percent*100), maximum_native_children=6)
    return {'schema': 'gg.node.device-plan.v1', 'role': role,
            'label': 'Light' if role == 'LIGHT' else 'Vanlig nod' if role == 'REPLICA' else 'Validator',
            'device': dict(hardware), 'user_limits': dict(limits), 'resources': resources.wire(),
            'automatic': {'threads': 'threads' not in limits, 'memory': 'memory_mb' not in limits},
            'mining_requested': False, 'production_requested': False,
            'consensus_membership_granted': False, 'limits_applied': False,
            'native_process_memory_is_reservation': False,
            'memory_pressure': hardware['available_bytes'] < 512*MiB}
