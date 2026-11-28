"""Explicit local native budgets; no host detection, authority or activation.

A frozen value is captured once for a concrete owned start. LOW preserves the
legacy launch budgets. New owned LOW starts also require attestation. SERVER is a finite local operator envelope,
never a genesis, peer claim, signing permission or benchmark override.
"""
from bisect import bisect_right
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
import math
import secrets
import threading
import time

from backend.gg_dag_hardware import ResourceBudget,bottleneck_plan

SCHEMA="gg.native.resources.v1"
READY_SCHEMA="gg.native.resources-ready.v1"
DEVICE_BUDGET_SCHEMA='gg.device.work-budget.v1'
DEVICE_BUDGET_EPOCH='device-prestart'
_gpu_available=False
MiB=1024**2
GiB=1024**3


@dataclass(frozen=True,slots=True)
class NativeResources:
    mode:str
    go_max_procs:int
    verify_workers:int
    go_heap_bytes:int
    process_memory_bytes:int
    virtual_bytes:int
    open_files:int
    owner_memory_bytes:int
    owner_cpu_basis_points:int
    maximum_native_children:int

    def __post_init__(self):
        values=(self.go_max_procs,self.verify_workers,self.go_heap_bytes,self.process_memory_bytes,
            self.virtual_bytes,self.open_files,self.owner_memory_bytes,self.owner_cpu_basis_points,
            self.maximum_native_children)
        if any(type(value) is not int for value in values):
            raise ValueError("GG_NATIVE_RESOURCE_PROFILE")
        if self.mode=="LOW":
            if values!=(2,8,256*MiB,512*MiB,8*GiB,1024,0,10000,6):
                raise ValueError("GG_NATIVE_RESOURCE_PROFILE")
            return
        if (self.mode!="SERVER" or not 1<=self.go_max_procs<=256
                or not 1<=self.verify_workers<=self.go_max_procs
                or not 96*MiB<=self.go_heap_bytes<=1<<40
                or not 512*MiB<=self.process_memory_bytes<=1<<40
                or self.go_heap_bytes>self.process_memory_bytes-64*MiB
                or not 8*GiB<=self.virtual_bytes<=1<<44
                or self.virtual_bytes<2*self.process_memory_bytes
                or not 1024<=self.open_files<=65536
                or not self.process_memory_bytes<=self.owner_memory_bytes<=1<<42
                or not 1<=self.owner_cpu_basis_points<=10000
                or not 1<=self.maximum_native_children<=6
                or any(value%MiB for value in (self.go_heap_bytes,self.process_memory_bytes,
                    self.virtual_bytes,self.owner_memory_bytes))):
            raise ValueError("GG_NATIVE_RESOURCE_PROFILE")

    def wire(self):
        return {"schema":SCHEMA,**{name:getattr(self,name) for name in self.__dataclass_fields__}}

    def sdk_rates(self):
        self.__post_init__()
        rate=self.go_max_procs*(64*MiB) if self.mode=="SERVER" else 5120000
        return {"sdk_send_bytes_per_second":rate,"sdk_recv_bytes_per_second":rate}

    def ready(self):
        return {"schema":READY_SCHEMA,"profile":self.wire(),"go_max_procs":self.go_max_procs,
            "go_heap_bytes":self.go_heap_bytes,"verify_workers":self.verify_workers,
            "effective_verify_workers":min(self.go_max_procs,self.verify_workers),
            "commit_wait_ms":10 if self.mode=="SERVER" else 100}

    def transport(self):
        cpu=self.go_max_procs
        server=self.mode=="SERVER"
        rate=min(1024,max(8,cpu*8)) if server else 8
        handlers=min(64,max(2,self.verify_workers)) if server else 2
        count=min(256,max(8,handlers*2)) if server else 8
        return {"schema":"gg.native.transport-budget.v1",
            "connections":min(64,max(8,cpu*2)) if server else 8,
            "requests_per_second":min(8192,max(32,cpu*64)) if server else 32,
            "requests_per_connection_second":rate,"handlers":handlers,"queue_count":count,
            "queue_bytes":count*65536,"client_interval_micros":(1000000+rate-1)//rate if server else 135000,
            "request_seconds":20,"request_bytes":65536,"response_bytes":256*1024+4096}

    def environment(self):
        if self.mode=="LOW":return {"GOMAXPROCS":"2","GOMEMLIMIT":"256MiB"}
        return {"GOMAXPROCS":str(self.go_max_procs),"GOMEMLIMIT":str(self.go_heap_bytes)+"B"}


LOW=NativeResources("LOW",2,8,256*MiB,512*MiB,8*GiB,1024,0,10000,6)


def resolve(value=None):
    if value is None:return LOW
    if type(value) is NativeResources:
        # Constructor validation is mandatory even for a caller-supplied value.
        value.__post_init__()
        return value
    if type(value) is not dict:raise ValueError("GG_NATIVE_RESOURCE_PROFILE")
    if value=={"schema":SCHEMA,"mode":"LOW"}:return LOW
    expected=set(NativeResources.__dataclass_fields__)|{"schema"}
    if set(value)!=expected or value.get("schema")!=SCHEMA or value.get("mode") not in ("LOW","SERVER"):
        raise ValueError("GG_NATIVE_RESOURCE_PROFILE")
    return NativeResources(**{name:value[name] for name in NativeResources.__dataclass_fields__})


def configured(node):
    settings=getattr(node,"settings",None)
    if settings is not None:
        if type(settings) is not dict:raise ValueError("GG_NATIVE_RESOURCE_PROFILE")
        return resolve(settings.get("resources"))
    return resolve(getattr(node,"_resource_profile",None))


def capture(node):
    profile=configured(node)
    node._native_resource_attempt=profile
    return profile


def current(node):
    profile=configured(node)
    captured=getattr(node,"_native_resource_attempt",None)
    if captured is not None and resolve(captured)!=profile:
        raise ValueError("GG_NATIVE_RESOURCE_PROFILE_CHANGED")
    return profile if captured is None else captured


class LiveWorkBudget:
    """Per-node limits for locally initiated work, inside the native envelope."""

    def __init__(self, profile, *, transport_only=False):
        self.profile = resolve(profile)
        limits=self.profile.transport()
        self._frame_bytes=limits['request_bytes']
        if transport_only:
            self._startup_rate=limits['requests_per_connection_second']*limits['request_bytes']
        else:
            self._startup_rate=self.profile.sdk_rates()['sdk_send_bytes_per_second']
        # Leave room for the decoded and authenticated forms of the wire.
        self._staging_capacity = self.profile.go_heap_bytes // 16
        self.lock = threading.RLock()
        self.budget = ResourceBudget()
        self.ram_mib = None
        self.automatic = False
        self.epoch = secrets.token_hex(16)
        self.revision = 0
        self._in_flight = 0
        self.gpu_active = False
        self._samples = deque(maxlen=16)
        self._plan = None
        self._credit = 0.0
        self._updated_at = time.monotonic()

    def _rate(self):
        if self._plan is not None:
            return self._plan['estimated_tps']
        return self._allocated_network_rate()

    def _allocated_network_rate(self):
        return self._startup_rate * self.budget.network * self.budget.overall / 10000

    def _limited(self):
        return self.ram_mib is not None or self.automatic or min(self.budget.overall,self.budget.cpu,self.budget.ram,self.budget.network)<100

    def _burst(self):
        return max(self._frame_bytes,2*self._rate())

    def _credit_at(self, now, *, protected_bytes=0):
        return min(max(self._burst(),protected_bytes),self._credit+(now-self._updated_at)*self._rate())

    def _refill(self, now, *, protected_bytes=0):
        self._credit = self._credit_at(now,protected_bytes=protected_bytes)
        self._updated_at = now

    def cpu_cap_percent(self, budget):
        return max(1, int(self.profile.owner_cpu_basis_points * budget.cpu * budget.overall / 10000)) / 100

    def gpu_queue_cap_percent(self):
        with self.lock:
            return self.budget.gpu * self.budget.overall / 100

    def configure(self, patch=None, *, automatic=None, ram_mib=None, expected_epoch=None, expected_revision=None, apply_cpu=None):
        if (patch is not None and type(patch) is not dict or automatic is not None and type(automatic) is not bool
                or not patch and automatic is None and ram_mib is None):
            raise ValueError('GG_DAG_RESOURCE_BUDGET')
        _validate_work_ram(ram_mib)
        patch = patch or {}
        with self.lock:
            if expected_epoch is not None or expected_revision is not None:
                if expected_epoch != self.epoch or type(expected_revision) is not int or expected_revision != self.revision:
                    raise ValueError('GG_PROTOCOL_RESOURCES_SOURCE_CHANGED')
            proposed = ResourceBudget.from_public({**self.budget.public(), **patch})
            if any(value < 1 for value in proposed.public().values()):
                raise ValueError('GG_DAG_RESOURCE_PERCENT')
            use_auto = self.automatic if automatic is None else automatic
            selected_ram=ram_mib if ram_mib is not None or 'ram' in patch else self.ram_mib
            if proposed == self.budget and use_auto == self.automatic and selected_ram==self.ram_mib:
                return self.snapshot()
            if apply_cpu is not None and (proposed.cpu, proposed.overall) != (self.budget.cpu, self.budget.overall):
                apply_cpu(self.cpu_cap_percent(proposed))
            now = time.monotonic()
            self._refill(now)
            self.budget = proposed
            self.automatic = use_auto
            self.ram_mib = selected_ram
            self._recalculate()
            self._credit = min(self._credit, self._burst())
            self.revision += 1
            return self.snapshot()

    def _recalculate(self):
        if not self._limited() or not self._samples:
            self._plan = None
            return
        data, cpu_time, holding_time, sent, transmit_time = map(sum,zip(*self._samples))
        # The unit is encoded bytes of the actual local submission workload.
        # CPU cost is sampled on the local work thread. RAM space becomes
        # throughput only by using the measured lifetime of that work buffer.
        # The network rate is the owned node's allocation, not NIC speed.
        network=self._startup_rate
        if transmit_time:network=min(network,sent*1e9/transmit_time)
        capacities = {'cpu':data * 1e9 / cpu_time, 'ram':len(self._samples)*self._staging_capacity * 1e9 / holding_time,
            'network':network}
        limits=ResourceBudget.from_public({**self.budget.public(),'ram':100*self._allowed_staging_bytes()/self._staging_capacity})
        self._plan = bottleneck_plan(capacities,limits,active=('cpu','ram','network'))

    def observe_submission(self, size, cpu_ns, elapsed_ns, *, sent_bytes=0, transmit_ns=0):
        if min(size,cpu_ns,elapsed_ns)<=0:
            return
        with self.lock:
            self._refill(time.monotonic())
            self._samples.append((size,cpu_ns,elapsed_ns,sent_bytes,transmit_ns))
            self._recalculate()
            self._credit = min(self._credit,self._burst())

    @contextmanager
    def working(self):
        with self.lock:
            self._in_flight += 1
        try:
            yield
        finally:
            with self.lock:
                self._in_flight -= 1

    def snapshot(self):
        with self.lock:
            supported = dict.fromkeys(self.budget.public(), True)
            supported['gpu'] = self.gpu_active or _gpu_available
            activity = ('ACTIVE' if self._in_flight else 'IDLE') if self.automatic else 'MANUAL'
            staging = self.staging_limit()
            effective = dict.fromkeys(supported)
            if activity=='IDLE':
                effective.update(overall=0,cpu=0,ram=0,network=0)
            elif staging is not None:
                effective.update(ram=100*staging/self._staging_capacity,network=100*self._rate()/self._startup_rate)
                if self._plan is not None:
                    effective['cpu']=self._plan['resources']['cpu']['relative_percent']
                    lowest=min(self._plan['resources'][name]['measured_capacity_tps'] for name in ('cpu','ram','network'))
                    effective['overall']=100*self._rate()/lowest
            return {'scope':'LOCAL_DAG_WORK', 'budget':self.budget.public(),
                'automatic':self.automatic,'activity':activity,'memory_capacity_mib':self._staging_capacity/MiB,'ram_mib':self.ram_mib,
                'effective':{key:None if value is None else round(min(100,value),4) for key,value in effective.items()},
                'supported':supported, 'epoch':self.epoch, 'revision':self.revision,
                'sample_count':len(self._samples),'bottlenecks':list(self._plan['bottlenecks']) if self._plan else [],
                'staging_bytes':0 if activity=='IDLE' else staging,
                'submission_bytes_per_second':0 if activity=='IDLE' else int(self._rate()) if staging is not None else None}

    def staging_limit(self, *, protected_bytes=0):
        with self.lock:
            if not self._limited():return None
            # The planner's RAM percentage estimates average occupancy from
            # buffer lifetime. Peak batch size follows the configured memory
            # ceiling and the same burst used to accrue submission credit.
            return int(min(self._allowed_staging_bytes(),max(protected_bytes,self._burst())))

    def _allowed_staging_bytes(self):
        if self.ram_mib is not None:
            return min(self._staging_capacity,self.ram_mib*MiB)
        return self._staging_capacity*self.budget.ram/100

    def scale(self, count):
        with self.lock:
            percent = self.budget.cpu * self.budget.overall / 100
            if self._plan is not None:percent=self._plan['resources']['cpu']['relative_percent']
            return max(1, int(count * percent / 100))

    def reserve_submission(self, size):
        _, wait = self.reserve_submission_prefix((size,))
        return wait

    def submission_rate(self):
        """Return the adaptive credit rate for locally prepared submissions."""
        with self.lock:
            return max(1,min(self._startup_rate,int(self._rate())))

    def measured_core_limit(self):
        """Let fresh producer cores share the burst once work is measured."""
        with self.lock:
            if self._plan is None:return None
            return int(max(self._frame_bytes,self._rate()))

    def submission_transport_rate(self):
        """Return the configured byte allowance used to budget wire time."""
        with self.lock:
            return max(1,int(self._allocated_network_rate()))

    def affordable_submission_prefix(self, sizes, *, protected_head=False):
        """Select a prefix to frame without spending or reserving byte credit."""
        return self._submission_prefix(sizes,protected_head=protected_head,spend=False)

    def reserve_submission_prefix(self, sizes, *, protected_head=False, require_full=False, before_debit=None):
        """Reserve the largest fitting prefix from increasing wire sizes."""
        return self._submission_prefix(sizes,protected_head=protected_head,spend=True,
            require_full=require_full,before_debit=before_debit)

    def _submission_prefix(self, sizes, *, protected_head, spend, require_full=False, before_debit=None):
        with self.lock:
            protected_bytes=sizes[0] if protected_head else 0
            staging=self.staging_limit(protected_bytes=protected_bytes)
            if staging is None:
                if before_debit is not None:before_debit()
                return len(sizes), None
            if sizes[0] > staging:
                return 0, 'WORK_EXCEEDS_RESOURCE_BUDGET'
            now=time.monotonic()
            credit=self._credit_at(now,protected_bytes=protected_bytes)
            count = bisect_right(sizes, min(credit, staging))
            if count == 0 or require_full and count != len(sizes):
                if spend:
                    self._credit=credit
                    self._updated_at=now
                return 0, 'WAITING_FOR_RESOURCE_BUDGET'
            if spend:
                if before_debit is not None:before_debit()
                self._credit=credit-sizes[count-1]
                self._updated_at=now
            return count, None


def _validate_work_ram(value):
    if value is not None and (type(value) not in (float,int) or not math.isfinite(value) or not 1<=value<=2**20):
        raise ValueError('GG_DAG_RESOURCE_MEMORY')


def validate_work_defaults(value):
    required={'schema','revision','budget','automatic'}
    if (type(value) is not dict or not required<=set(value) or set(value)-required-{'ram_mib'}
            or value['schema']!=DEVICE_BUDGET_SCHEMA or type(value['revision']) is not int
            or not 0<=value['revision']<2**53-1 or type(value['automatic']) is not bool
            or type(value['budget']) is not dict or set(value['budget'])!=set(ResourceBudget().public())):
        raise ValueError('GG_DAG_RESOURCE_BUDGET')
    budget=ResourceBudget.from_public(value['budget']).public()
    if any(percent<1 for percent in budget.values()):
        raise ValueError('GG_DAG_RESOURCE_PERCENT')
    ram_mib=value.get('ram_mib')
    _validate_work_ram(ram_mib)
    return {**value,'budget':budget,'ram_mib':ram_mib}


def read_work_defaults():
    from backend import gg_protocol_connections as connections,gg_protocol_setup as setup
    path=connections.root()/'work-budget.json'
    if not path.exists():
        return {'schema':DEVICE_BUDGET_SCHEMA,'revision':0,'budget':ResourceBudget().public(),'automatic':False,'ram_mib':None}
    return validate_work_defaults(setup.read_public(str(path),4096))


def device_work_budget(value=None):
    value=read_work_defaults() if value is None else validate_work_defaults(value)
    return {'scope':'LOCAL_DAG_WORK','activity':'PRESTART','budget':dict(value['budget']),
        'automatic':value['automatic'],'epoch':DEVICE_BUDGET_EPOCH,'revision':value['revision'],
        'effective':dict.fromkeys(value['budget']),
        'supported':{name:name!='gpu' or _gpu_available for name in value['budget']},'memory_capacity_mib':None,'ram_mib':value['ram_mib']}


def save_work_defaults(patch,automatic,*,ram_mib=None,expected_epoch=None,expected_revision=None):
    from backend import gg_protocol_connections as connections
    from backend.gg_node_store import pack
    from backend.platform_files import atomic_replace,secure_open
    import os

    with connections.locked() as directory:
        current=read_work_defaults()
        if (expected_epoch is not None or expected_revision is not None) and (
                expected_epoch!=DEVICE_BUDGET_EPOCH or expected_revision!=current['revision']):
            raise ValueError('GG_PROTOCOL_RESOURCES_SOURCE_CHANGED')
        controller=LiveWorkBudget(LOW)
        controller.configure(current['budget'],automatic=current['automatic'],ram_mib=current['ram_mib'])
        result=controller.configure(patch,automatic=automatic,ram_mib=ram_mib)
        if all(current[name]==result[name] for name in ('budget','automatic','ram_mib')):
            return device_work_budget(current)
        revised=validate_work_defaults({**current,'budget':result['budget'],
            'automatic':result['automatic'],'ram_mib':result['ram_mib'],'revision':current['revision']+1})
        temporary=directory/('work-budget-'+secrets.token_hex(12)+'.tmp')
        try:
            with os.fdopen(secure_open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
                stream.write(pack(revised));stream.flush();os.fsync(stream.fileno())
            atomic_replace(temporary,directory/'work-budget.json')
        finally:
            temporary.unlink(missing_ok=True)
        return device_work_budget(revised)


_helper_work_defaults=None


def bind_helper_work_defaults(value):
    """One launch snapshot for the helper's private testnet state namespace."""
    global _helper_work_defaults
    _helper_work_defaults=validate_work_defaults(value)


def remember_gpu_probe(available):
    global _gpu_available
    _gpu_available=available is True


def work_budget_patch(value):
    if type(value) is not dict:
        raise ValueError('GG_DAG_RESOURCE_BUDGET')
    normalized=ResourceBudget.from_public(value).public()
    if any(normalized[name]<1 for name in value):
        raise ValueError('GG_DAG_RESOURCE_PERCENT')
    return {name:normalized[name] for name in value}


def starting_work_budget(profile,*,transport_only=False,override=None):
    defaults=read_work_defaults() if _helper_work_defaults is None else _helper_work_defaults
    controller=LiveWorkBudget(profile,transport_only=transport_only)
    patch={} if override is None else work_budget_patch(override)
    ram_mib=None if 'ram' in patch else defaults['ram_mib']
    controller.configure({**defaults['budget'],**patch},automatic=defaults['automatic'],ram_mib=ram_mib)
    return controller


def startup_work_cpu(node):
    import os
    work=getattr(node,'work_budget',None)
    if os.name=='nt' and work is not None:
        return work.cpu_cap_percent(work.budget)
    return None


def bootstrap(node,value):
    profile=current(node);wire=profile.wire()
    if "resources" in value and value["resources"]!=wire:
        raise ValueError("GG_NATIVE_RESOURCE_PROFILE_CHANGED")
    value["resources"]=wire
    return value


def valid_sdk_rates(profile,value):
    try:
        expected=resolve(profile).sdk_rates()
    except (ValueError,TypeError):return False
    return (type(value) is dict and set(value)==set(expected)
        and all(type(value[name]) is int and value[name]==expected[name] for name in expected))


def readiness(node,value):
    profile=current(node)
    value["resources"]=profile.ready()
    value.update(profile.sdk_rates())
    return value



def _kernel_public(lease):
    if lease is None:return None
    facts=lease.facts
    names=("provider","verified","memory_bytes","data_bytes","virtual_address_bytes","open_files",
        "cpu_seconds","active_process_limit","kill_on_close","descendant_process_limit_enforced",
        "limits_applied_before_exec","no_new_privileges","memory_metric")
    result={name:facts[name] for name in names if name in facts}
    group=facts.get("group")
    if type(group) is dict:
        keys=("provider","verified","cpu_rate_percent","cpu_rate_scope","enclosing_cpu_rate_percent","maximum_native_children","lifetime_cpu_seconds",
            "owner_aggregate_memory_bytes","owner_aggregate_memory_enforced","child_count_enforcement",
            "descendant_process_limit_enforced","closed")
        result["group"]={name:group[name] for name in keys if name in group}
    return result


def _observation(profile,expected,actual,lease,running,scope,*,local_limits=None,peer_limits=None,sdk_rates=None):
    from copy import deepcopy
    applied=(deepcopy(actual) if running and profile==expected and valid_readiness(actual)
        and actual["profile"]==expected.wire() else None)
    sdk_valid=valid_sdk_rates(expected,sdk_rates)
    if scope=="OWNED_SDK_NODE" and not sdk_valid:applied=None
    kernel=_kernel_public(lease)
    state=("PROFILE_CHANGED" if profile!=expected else "STOPPED" if not running else
        "AWAITING_NATIVE_ACK" if applied is None else "APPLIED" if kernel and kernel.get("verified") else "KERNEL_UNVERIFIED")
    result={"schema":"gg.native.resource-observation.v1","scope":scope,"state":state,
        "requested":profile.wire(),"captured":expected.wire(),"applied":applied,"kernel":kernel,
        "native_attested":applied is not None,"kernel_and_go_are_separate_facts":True,
        "performance_or_capacity_asserted":False}
    if scope=="OWNED_SDK_NODE":
        result["requested_sdk_rates"]=profile.sdk_rates()
        result["applied_sdk_rates"]=deepcopy(sdk_rates) if applied is not None else None
    if scope=="AUTHENTICATED_TRANSPORT_ONLY":
        result["requested_transport_budget"]=profile.transport()
        result["applied_transport_budget"]=deepcopy(local_limits) if applied is not None and local_limits==expected.transport() else None
        result["authenticated_peer_receive_limits"]=deepcopy(peer_limits) if applied is not None else None
        result["full_sdk_node_running"]=False
    return result


def observation(node,*,scope="OWNED_SDK_NODE"):
    try:
        profile=configured(node)
        captured=resolve(getattr(node,"_native_resource_attempt",profile))
    except ValueError:
        return {"schema":"gg.native.resource-observation.v1","scope":scope,"state":"INVALID_PROFILE",
            "requested":None,"captured":None,"applied":None,"kernel":None,"native_attested":False,
            "kernel_and_go_are_separate_facts":True,"performance_or_capacity_asserted":False}
    epoch=getattr(node,"_node",{})
    process=epoch.get("process")
    ready=epoch.get("_ready")
    running=process is not None and process.poll() is None
    actual=ready.get("resources") if type(ready) is dict and ready.get("process") is process else None
    sdk_rates=ready.get("sdk_rates") if type(ready) is dict and ready.get("process") is process else None
    return _observation(profile,captured,actual,getattr(node,"_lease",None),running,scope,sdk_rates=sdk_rates)


def pipe_observation(pipe,*,node=None):
    ready=getattr(pipe,"ready",{})
    captured=resolve(pipe._resources)
    try:requested=captured if node is None else configured(node)
    except ValueError:return observation(node,scope="AUTHENTICATED_TRANSPORT_ONLY")
    running=pipe.alive()
    if node is not None:
        owners=getattr(pipe,"_protected_owners",())
        running=(running and len(owners)==2 and owners[0] is node.owner and owners[1] is node.profile
            and node._transport is pipe and node._node.get("process") is pipe.process and not node._owner_stopped())
    return _observation(requested,captured,ready.get("resources"),getattr(pipe,"_lease",None),
        running,"AUTHENTICATED_TRANSPORT_ONLY",local_limits=ready.get("local_limits"),peer_limits=ready.get("limits"))

def codec_limits(node,*,transport=None):
    """Merge hook for the separate codec lane; returns facts, never refills.

    The caller binds one RefillBudget/workspace set per owned node+relay epoch.
    LOW remains 8 operations and two 1 MiB workspaces. SERVER is bounded by
    the attested local profile and, for clients, authenticated peer receives.
    """
    profile=current(node)
    observed=(node if transport is None else transport).resource_observation()
    applied=observed.get("applied")
    if (observed.get("state")!="APPLIED" or observed.get("native_attested") is not True or not valid_readiness(applied)
            or applied["profile"]!=profile.wire()):
        raise ValueError("GG_NATIVE_RESOURCE_ACK_REQUIRED")
    budget=profile.transport()
    rate=budget["requests_per_connection_second"]
    peer=observed.get("authenticated_peer_receive_limits")
    if type(peer) is dict:
        # This field already passed the private-pipe strict limit decoder.
        rate=min(rate,peer["requests_per_connection_second"])
    unit=32768+4*((32768+2)//3)+2048
    return {"schema":"gg.native.codec-budget.v1","profile":profile.wire(),"period_seconds":1,
        "byte_burst":rate*unit,"work_burst":rate,"maximum_actors":128,
        "workspaces":2 if profile.mode=="LOW" else min(64,max(2,profile.verify_workers)),
        "workspace_bytes":1024*1024}

def valid_readiness(value):
    if type(value) is not dict:return False
    try:
        profile=resolve(value.get("profile"))
        expected=profile.ready()
        return (set(value)==set(expected) and type(value.get("profile")) is dict
            and all(type(value[name]) is int for name in ("go_max_procs","go_heap_bytes",
                "verify_workers","effective_verify_workers","commit_wait_ms"))
            and value==expected)
    except (KeyError,ValueError,TypeError):return False


def matches(node):
    try:
        current(node)
        return True
    except ValueError:return False
