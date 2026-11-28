"""Explicit local acceptance lifecycle for protocol-v7 CLI/Desktop work.

Status creates no key or node. This integration deliberately requires a test
genesis and literal private/loopback endpoints; public activation is a separate
task. The native protocol/economic execution itself is shared with the later
public network, with distinct genesis and test currency domains.
"""
from copy import deepcopy
from collections import deque
from contextlib import ExitStack,contextmanager,nullcontext
import ipaddress
import http.client
import json
import re
import base64
import hashlib
from itertools import islice
import secrets
from pathlib import Path
import threading
import time
from time import monotonic_ns

from backend import gg_financial_protocol as protocol
from backend import gg_protocol_setup as setup
from backend import gg_protocol_connections as connections
from backend import gg_protocol_join as join
from backend import gg_protocol_host as host_pairing
from backend import gg_protocol_reconnect as reconnect
from backend import gg_protocol_pool_offer as pool_offer
from backend import gg_protocol_pool_operator as pool_operator
from backend import gg_protocol_participation as participation
from backend import gg_protocol_payments as payments
from backend import gg_protocol_wallets as wallets
from backend import gg_protocol_wallet_ingress as wallet_ingress
from backend import gg_protocol_work_renewal as work_renewal
from backend import gg_protocol_governance as governance_commands
from backend import gg_protocol_operations as operations
from backend import gg_dagoblin_explorer as explorer
from backend import gg_protocol_operation_submission as operation_submission
from backend.gg_protocol_diagnostics import remember_cleanup_error
from backend import gg_node_vault as vault
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.gg_consensus_profile import ValidatorProfile
from backend.gg_consensus_process import OwnedCertificateReadDeferred,OwnedCertificateReadTimeout
from backend.gg_observer_profile import ObserverProfile
from backend.gg_protocol_node import OwnedProtocolNode,validate_settings
from backend.gg_protocol_light import LightProtocolNode,OperationSubmissionDeferred
from backend.gg_protocol_transport import ProofTransportServer,endpoint
from backend import gg_protocol_inbox as inbox
from backend import gg_native_resources as native_resources
from backend import gg_process_termination as termination
from backend.gg_protocol_producer import BroadcastResponseLost,BroadcastResponseTimeout,ProtocolProducer
from backend.gg_protocol_work_window import (
    assess_work_window,submission_claim_reserve_ns,submission_wire_limit,submission_wire_time_ns,work_retry_head,
)
from backend.gg_financial_account import AccountProfile,profile_path as account_profile_path
from backend.gg_account_address import parse_address,format_address
from backend.gg_financial_pool import PoolBook,verify_assignment
from backend.gg_protocol_producer import decode_core,_work_context_changed,_registry,_window_wait
from backend import gg_financial_economy as economy,gg_financial_wire as wire,gg_financial_dag as financial
from backend import gg_lossless_wire as lossless
from backend.gg_lan_admission import RefillBudget
from backend.application_paths import DATA_HOME
from backend.gg_node_store import _private_path
from backend.platform_files import is_link,secure_open,set_private_mode
import os
import stat

COMMANDS={
 'protocol.run':{'path'},
 'protocol.local_validator_start':{'index','genesis_hash','expected_generation','testnet_root','work_budget','mining'},
 'protocol.status':set(),'protocol.traffic_status':set(),'protocol.proposal_observation':set(),
 'protocol.owner_create':{'profile','label','host','port','allowed_cidr'},'protocol.owner_open':{'profile'},
 'protocol.validator_create':{'profile','label','p2p_port','account_profile','owner_profile'},'protocol.validator_open':{'profile'},
 'protocol.validator_bind':{'profile','pin_path','membership_context_path'},'protocol.replica_create':{'profile','pin_path','label'},'protocol.replica_open':{'profile'},
 'protocol.node_start':{'profile','role','settings_path'},'protocol.node_stop':set(),'protocol.poll':set(),
 'protocol.node_cpu':{'percent'},
 'protocol.node_resources':{'budget','automatic','ram_mib','expected_epoch','expected_revision'},
 'protocol.recipient_check':{'address','proof_path'},
 'protocol.wallet_ingress_install':set(),
 'protocol.replica_restore_start':{'owner_profile','profile','settings_path','path'},
 'protocol.light_start':{'profile','settings_path'},
 'protocol.relay_start':{'host','port','allowed_peer_keys','accept_operations','accept_accounts','auto_forward','pool','producer_slot','share_target'},'protocol.relay_stop':set(),
 'protocol.account_relay_status':{'profile'},
 'protocol.transfer_wait':{'profile','timeout_seconds'},
 'protocol.account_create':{'profile','label'},'protocol.account_open':{'profile'},'protocol.account_bind':{'profile','pin_path'},
 'protocol.account_observe':{'profile'},'protocol.account_review':{'profile','payments_path'},'protocol.account_sign':{'profile'},
 'protocol.registration_review':{'profile','producer_slot','label','platform','max_fee_atomic'},
 'protocol.operation_review':{'profile','intent_path','max_fee_atomic'},'protocol.cancel_review':{'profile','max_fee_atomic'},
 'protocol.holder_status':{'profile'},'protocol.holder_review':{'profile','amount_atomic','max_fee_atomic'},
 'protocol.operation_sign':{'profile','expected_review_id'},'protocol.operation_submit':{'profile','attempts','expected_authorization'},'protocol.operation_outcome':{'profile','batch_number'},
 'protocol.committee_sign':{'profile','intent_path','consent'},
 'protocol.producer_open':set(),'protocol.produce_empty':{'producer_slot'},'protocol.submit_account':{'profile','producer_slot','transactions_per_block','batch_number'},
 'protocol.mine_start':{'producer_slot','producer_slots','duration_seconds','produce_empty','max_blocks_per_submission','compute',
     'account_profile','account_nonce_limit','minimum_account_payments','minimum_relay_payments','include_relay',
     'relay_document_hash','start_at_unix_ms'},'protocol.mine_stop':set(),
 'protocol.work_renew_review':{'producer_slot'},'protocol.work_renew_confirm':{'review_id','attempts','compute','authorize_queue'},'protocol.work_renew_cancel':{'review_id'},
 'protocol.proof':{'kind','selector','path'},
 'protocol.pool_create':{'pool','account_profile','operator','commission_bps'},'protocol.pool_open':{'pool','account_profile','operator','commission_bps'},
 'protocol.pool_ensure':{'pool','account_profile','operator','commission_bps'},
 'protocol.pool_job':{'pool','block','worker_key','payout_account','share_target'},'protocol.pool_share':{'pool','work_path'},
 'protocol.pool_income':{'pool','income_index'},'protocol.pool_liabilities':{'pool','income_index'},
 'protocol.pool_payout_review':{'pool','income_index','account_profile','offset','limit'},'protocol.pool_payout_sign':{'pool','account_profile'},
 'protocol.pool_resume':{'pool','payout','account_profile'},'protocol.pool_payment_receipt':{'pool','payout','payment_index','block','index'},
 'protocol.worker_mine':{'work_path','pool_key','account_profile','attempts'},
 'protocol.pool_info':{'account_profile'},
 'protocol.pool_work_start':{'account_profile','duration_seconds','attempts','expected_pool'},'protocol.pool_work_stop':set(),
}
COMMANDS.update(setup.COMMANDS)
COMMANDS.update(connections.COMMANDS)
COMMANDS.update(join.COMMANDS)
COMMANDS.update(host_pairing.COMMANDS)
COMMANDS.update(reconnect.COMMANDS)
COMMANDS.update(pool_operator.COMMANDS)
COMMANDS.update(participation.COMMANDS)
COMMANDS.update(payments.COMMANDS)
COMMANDS.update(wallets.COMMANDS)
COMMANDS.update(governance_commands.COMMANDS)
COMMANDS.update(explorer.COMMANDS)


def read_public(path,maximum=256*1024):
    target=Path(path).absolute()
    if str(target).startswith(('\\\\','//')) or any(is_link(item) for item in (target,*target.parents)):raise ValueError('GG_PROTOCOL_PUBLIC_FILE')
    fd=secure_open(target,os.O_RDONLY,0o600)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=maximum:raise ValueError('GG_PROTOCOL_PUBLIC_FILE')
        raw=stream.read(maximum+1)
    if len(raw)>maximum:raise ValueError('GG_PROTOCOL_PUBLIC_FILE_LIMIT')
    return unpack(raw)


def local_acceptance(pin,settings=None):
    pin=protocol.validate_pin(pin)
    if pin['genesis']['protocol']['environment']!='TESTNET':raise ValueError('GG_PROTOCOL_LOCAL_TESTNET_REQUIRED')
    if settings is not None:
        settings=validate_settings(settings)
        ranges=tuple(ipaddress.ip_network(value) for value in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8','::1/128','fc00::/7'))
        for host in [settings['listen_host'],*(row['host'] for row in settings['peers'])]:
            address=ipaddress.ip_address(host)
            if not any(address.version==network.version and address in network for network in ranges):
                raise ValueError('GG_PROTOCOL_PUBLIC_ACTIVATION_REQUIRES_SEPARATE_TASK')
    return pin


class _CodecRelayAttempt:
    """A seed is never retired authority while its constructor can resume."""
    def __init__(self,node,relay,session):
        self.node=node;self.owner=node.owner;self.profile=node.profile
        self.epoch=node._node;self.node_process=node._node.get('process')
        self.capture=node._native_resource_attempt;self.relay=relay;self.session=session
        self.constructing=True;self.cancelled=False;self.process=None


class _CodecResources:
    """Private strong-reference binding; payloads cannot construct authority."""
    def __init__(self,node,transport,session,attempt,limits,*,client):
        self.node=node;self.owner=node.owner;self.profile=node.profile
        self.owner_lease=getattr(node.owner,'_lease',None);self.profile_lease=getattr(node.profile,'_lease',None)
        self.epoch=node._node;self.process=self.epoch['process'];self.capture=node._native_resource_attempt
        self.node_lease=getattr(node,'_lease',None)
        self.transport=transport;self.transport_process=transport.process;self.transport_lease=getattr(transport,'_lease',None)
        self.session=session;self.attempt=attempt;self.client=client;self.active=True
        self.limits=deepcopy(limits)
        self.budget=RefillBudget(limits['byte_burst'],limits['work_burst'],maximum_actors=limits['maximum_actors'],period=limits['period_seconds'])
        self.workspaces=threading.BoundedSemaphore(limits['workspaces'])


_LIGHT_POOL_ADMISSION_SECONDS=15
_CORE_ENVELOPE_RESERVE=4096
_PRODUCER_POLL_SECONDS=.25
_RELAY_UPLOAD_IDLE_SECONDS=120
_MINING_ARM_HORIZON_NS=600*10**9
_MINING_ARM_LATE_NS=10**9
_MINING_GPU_PREPARE_NS=15*10**9


def mining_start_delay_ns(start_at):
    if type(start_at) is not int or not 1<=start_at<2**53:
        raise ValueError('GG_PROTOCOL_MINING_START_TIME')
    delay=start_at*10**6-time.time_ns()
    if not 0<delay<=_MINING_ARM_HORIZON_NS:
        raise ValueError('GG_PROTOCOL_MINING_START_TIME')
    return delay


class CertifiedMiningWindow:
    """SDK-certified network deltas within one local worker and native epoch."""

    def __init__(self,node,epoch,started_ns,duration,*,start_utc_ns=None,deadline_ns=None):
        self.node = node
        self.epoch = epoch
        self.started_ns = started_ns
        self.start_utc_ns = start_utc_ns
        self.requested_ms = duration * 1_000
        self.deadline_ns = started_ns + duration * 1_000_000_000 if deadline_ns is None else deadline_ns
        self.finished_ns = None
        self.startup = {}
        self.first = self.last = None
        self.samples = self.payment_updates = 0
        self.largest_sample_gap_ns = self.longest_unchanged_ns = 0
        self.unchanged_since_ns = None

    def observe(self,stamp,blocks,applied):
        end = self.deadline_ns if self.finished_ns is None else self.finished_ns
        if not self.started_ns <= stamp <= end or self.last is not None and stamp <= self.last[0]:
            return
        sample = (stamp,blocks,applied)
        if self.last is None:
            self.first = sample
            self.unchanged_since_ns = stamp
        else:
            self.largest_sample_gap_ns = max(self.largest_sample_gap_ns,stamp-self.last[0])
            if applied > self.last[2]:
                self.payment_updates += 1
                self.unchanged_since_ns = stamp
            else:
                self.longest_unchanged_ns = max(self.longest_unchanged_ns,stamp-self.unchanged_since_ns)
        self.last = sample
        self.samples += 1

    def snapshot(self,now_ns):
        end = min(now_ns,self.deadline_ns) if self.finished_ns is None else self.finished_ns
        measured = self.samples >= 2
        startup = {phase:str(stamp) for phase,stamp in self.startup.copy().items() if stamp<=end}
        return {'basis':'SDK_CERTIFIED_NETWORK_COUNTERS_DURING_LOCAL_WORK',
            'state':'RUNNING' if self.finished_ns is None else 'FINISHED',
            'started_monotonic_ns':str(self.started_ns),
            'start_utc_ns':list(self.start_utc_ns) if self.start_utc_ns is not None else None,
            'deadline_monotonic_ns':str(self.deadline_ns),
            'startup_monotonic_ns':startup,
            'requested_ms':self.requested_ms,
            'elapsed_ms':max(0,end-self.started_ns)//1_000_000,
            'samples':self.samples,'payment_updates':self.payment_updates,
            'certified_blocks':str(self.last[1]-self.first[1]) if measured else None,
            'applied_payments':str(self.last[2]-self.first[2]) if measured else None,
            'sampled_ms':(self.last[0]-self.first[0])//1_000_000 if measured else None,
            'largest_sample_gap_ms':self.largest_sample_gap_ns//1_000_000 if measured else None,
            'longest_unchanged_payments_ms':self.longest_unchanged_ns//1_000_000 if measured else None}


class ProtocolRuntime:
    def __init__(self,*,observation_sink=None):
        self.owner=None;self.node=None;self.producer=None;self.validators={};self.replicas={};self.accounts={};self.reviews={}
        self._cancellation_reviews={}
        self._observation_sink=observation_sink
        self.terminal_session_deadline_ns=None
        self._control=threading.RLock();self._view_lock=threading.RLock();self._cancel=threading.Event();self._mine_cancel=threading.Event()
        self._thread=None;self._mine_thread=None;self._view=None;self._error='';self._mine_error='';self._mine_until=None;self._mine_wait=None;self._revision=0;self._proven_blocks={}
        self._gpu_search=None
        self._gpu_work_window=None
        self._certified_mining_window=None
        self._producer_events=()
        self._mine_last_submission=None
        self._mine_current_slot=None;self._mine_slots_selected=();self._mine_slot_states={}
        self._holder_credit_views={}
        self._drains={};self._drain_lock=threading.RLock();self._operation_cursors={}
        self.pools={};self._pool_reviews={}
        self._relay=None;self._relay_policy=None;self._relay_config=None;self._host_reviews={};self._host_relay_unavailable='';self._account_cursor=0;self._poll_lock=threading.RLock()
        self._pool_worker=None
        self._inbox=None;self._inbox_forwarded=set();self._inbox_forwarding_thread=None;self._relayed_sources={};self._uploads={};self._upload_lock=threading.RLock();self._relay_views={}
        self._mine_relay_scope=None
        self._mine_shared_key=None
        # Original relay request rate remains <=8/s/peer in native transport.
        # Debit encoded request bytes AND declared raw chunks at that same
        # worst-case rate; the bound cannot grow with compression ratio.
        self._codec_upload_budget=RefillBudget(8*(lossless.CHUNK_BYTES+4*((lossless.CHUNK_BYTES+2)//3)+2048),8,maximum_actors=128)
        self._codec_workspaces=threading.BoundedSemaphore(2)
        # Initial LOW cells above are dormant: no codec admission uses them
        # before an actual owned native READY has bound a concrete epoch.
        self._codec_lock=threading.RLock();self._codec_server=None;self._codec_client=None
        self._codec_start_attempt=None;self._codec_pending_light=None;self._codec_pending_relay=None
        self._codec_relay_attempt=None
        self._relay_session=None;self._transfers={}
        self._observations=deque(maxlen=64);self._proof_pending=deque(maxlen=64);self._proof_phase=0
        self._operator_pending=None;self._operator_start_state='NONE';self._operator_start_error=''
        self._operator_start_request=None;self._operator_start_record=None
        self._local_validator_index=None
        self._local_validator_wallet=None
        self._local_validator_queue_cache=None
        self._local_validator_wallet_thread=None
        self._legacy_verification_used=False
        self._work_renew_reviews={}
        self._join_reviews={}
        self._verified_node=None;self._verified_epoch=None
        reconnect.initialize(self)

    @property
    def active(self):return self.node is not None

    def telemetry_revision(self):
        return ('DESKTOP_PROTOCOL',getattr(self,'_connection_generation',0),self._revision)

    def _reset_observation(self):
        """A newly opened node cannot inherit another source's public view."""
        self._operator_pending=None;self._operator_start_state='NONE';self._operator_start_error=''
        self._operator_start_record=None
        self._verified_node=None;self._verified_epoch=None
        if hasattr(self,'_payment_prepared'):self._payment_prepared.clear()
        if hasattr(self,'_wallet_prepared'):self._wallet_prepared.clear()
        self._work_renew_reviews.clear()
        getattr(self,'_join_reviews',{}).clear()
        pool_operator.clear_reviews(self)
        participation.clear_reviews(self)
        with self._view_lock:
            self._view=None;self._account_views=[];self._proven_blocks.clear()
            self._observations.clear();self._proof_pending.clear();self._proof_phase=0
            self._account_cursor=0;self._error='';self._mine_wait=None;self._relay_views.clear()
            self._mine_slot_states={}
            self._producer_events=()
            self._mine_last_submission=None
            self._gpu_work_window=None
            self._certified_mining_window=None
            self._local_validator_queue_cache=None

    def unlocked(self,command,args):
        if command=='protocol.local_validator_start':return False
        if command in explorer.COMMANDS:return True
        if command in participation.COMMANDS:return participation.unlocked(self,command,args)
        if command=='protocol.work_renew_cancel':return True
        if command in ('protocol.work_renew_review','protocol.work_renew_confirm'):
            return self.owner is not None and type(self.node) is OwnedProtocolNode
        if command in governance_commands.COMMANDS:return governance_commands.unlocked(self,command,args)
        if command in ('protocol.wallet_prepare','protocol.wallet_renew_prepare'):return args.get('profile') in self.accounts
        if command=='protocol.wallet_saved':return True
        if command in ('protocol.wallet_status','protocol.wallet_open_saved','protocol.wallet_continue'):
            return args.get('profile') in self.accounts
        if command in ('protocol.payment_status','protocol.payment_history'):
            return args.get('profile') in self.accounts or self.node is None or not self.node.process_ready()
        if command=='protocol.payment_prepare':
            return args.get('profile') in self.accounts
        if command in ('protocol.connections', 'protocol.connection_save', 'protocol.connection_settings'):return True
        if command in setup.COMMANDS:return setup.unlocked(self,command,args)
        if command=='protocol.replica_restore_start':
            return self.owner is not None and self.owner.name==args.get('owner_profile') and args.get('profile') in self.replicas
        if command=='protocol.run':return False
        name=args.get('profile')
        if command.startswith('protocol.owner_'):return self.owner is not None and self.owner.name==name
        if command.startswith('protocol.validator_'):
            if name not in self.validators:return False
            reference=self.validators[name].account_reference()
            return command!='protocol.validator_bind' or reference is None or reference['profile'] in self.accounts
        if command.startswith('protocol.replica_'):return name in self.replicas
        if command.startswith(('protocol.account_','protocol.operation_','protocol.holder_')) or command in ('protocol.registration_review','protocol.cancel_review'):return name in self.accounts
        if command=='protocol.committee_sign':
            if name not in self.validators:return False
            reference=self.validators[name].account_reference()
            return reference is None or reference['profile'] in self.accounts
        if command=='protocol.node_start':return name in (self.validators if args.get('role')=='VALIDATOR' else self.replicas)
        if command=='protocol.light_start':return name in self.replicas
        return True

    def _owned(self):
        if self.owner is None or self.owner._closed or self.owner._failed:raise ValueError('GG_PROTOCOL_OWNER_REQUIRED')
        return self.owner

    def _node(self):
        if self.node is None:raise ValueError('GG_PROTOCOL_NODE_REQUIRED')
        if callable(getattr(self.node,'process_ready',None)) and not self.node.process_ready():
            raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        return self.node

    def _local_resource_target(self, owner_error):
        # Kernel budgets belong to the attached owned process. Its chain
        # proof can still be recovering when the operator needs to tune it.
        node=self.node
        if node is None:raise ValueError('GG_PROTOCOL_NODE_REQUIRED')
        owner=self._owned()
        if node.owner is not owner:raise ValueError(owner_error)
        if self._cancel.is_set() or node._stop_signal.is_set() or not node._alive():
            raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
        return node,owner

    def _governance_account(self,profile):
        reference=profile.account_reference()
        if reference is None:return None
        name=reference['profile']
        if name not in self.accounts:self.dispatch('protocol.account_open',{'profile':name})
        account=self.accounts[name]
        if account.public_address()!=reference['public_key']:raise ValueError('GG_VALIDATOR_ACCOUNT_REFERENCE')
        return account

    def _open_protocol_account(self,name,*,check=None):
        if name in self.accounts:return self.accounts[name]
        if self._local_validator_wallet and name==self._local_validator_wallet[0]:
            raise ValueError('GG_PROTOCOL_LOCAL_VALIDATOR_WALLET_PENDING_OR_UNAVAILABLE')
        if len(self.accounts)>=16:raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
        from backend.gg_owned_public_verification import current
        verification=current()
        if verification is not None:
            if verification.node is not self.node:raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
            check=verification.check
        account=AccountProfile.open(name,**({'check':check} if check is not None else {}))
        self.accounts[name]=account
        return account

    @staticmethod
    def _code(error):
        import re
        text=str(error);return text if re.fullmatch(r'GG_[A-Z0-9_]{1,100}',text) else 'GG_PROTOCOL_OPERATION_UNAVAILABLE'

    def _check_relay_session(self,node,session):
        if self._cancel.is_set() or self.node is not node or session is not self._relay_session:
            raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')

    @contextmanager
    def _relay_command_lock(self,node,session,*,check=None):
        # stop may hold the command lock while joining relay callbacks. A
        # queued callback must observe cancellation without acquiring it.
        while True:
            self._check_relay_session(node,session)
            if check is not None:check()
            if self._control.acquire(timeout=.05):break
        try:
            self._check_relay_session(node,session)
            if check is not None:check()
            yield
        finally:self._control.release()

    @contextmanager
    def _producer_work_scope(self,node,check,*,cancel=None):
        """Reserve the worker's existing locks together, or retain none.

        The observer takes node then owner, while producer methods take owner
        then node. Inbox status also takes book then owner. No partial lock set
        may survive a wait for any of those paths; normal methods reenter only
        after the complete current iteration's metadata/entry locks are ours.
        """
        while True:
            check();acquired=[];identities=set()
            def take(lock):
                if id(lock) in identities:return True
                if not lock.acquire(blocking=False):return False
                acquired.append(lock);identities.add(id(lock));return True
            try:
                ready=take(self._control) and take(self._drain_lock)
                if ready:
                    if self.node is not node or self.owner is None:raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                    book=self._inbox
                    ready=book is None or take(book._lock)
                if ready:
                    accounts=tuple(self.accounts.values())+tuple(self._relayed_sources.values())
                    if book is not None:accounts+=tuple(book.entries.values())
                    ready=all(take(account._lock) for account in accounts)
                if ready:ready=take(self.owner._lock) and take(node._lock)
                if ready:
                    check();yield;return
            finally:
                for lock in reversed(acquired):lock.release()
            # Stop signals do not need the command lane. Even an ordinary
            # mine_stop can take it here: every contended reservation is gone.
            check();(self._mine_cancel if cancel is None else cancel).wait(.025)

    def _poll(self,*,wait_for_accounts=True):
        with self._poll_lock:return self._poll_once(wait_for_accounts=wait_for_accounts)

    def _poll_once(self,*,wait_for_accounts=True):
        from backend.gg_committee_history import legacy_usage
        node=self._node()
        with legacy_usage(self._mark_legacy_verification):
            if type(node) is LightProtocolNode:
                with node.verification():return self._poll_verified(wait_for_accounts=False)
            return self._poll_verified(wait_for_accounts=wait_for_accounts)

    def _linked_validator_queue_rows(self, account, producer_keys, previous):
        """Read only the already checked, sealed wallet metadata under its lock."""
        if (account._body.get('journal') or {}).get('pending') is not None:
            return None
        if previous is not None and previous[:3]==(account,account._record_hash,producer_keys):
            return previous
        rows=[]
        review_errors={'GG_PROTOCOL_MINING_ACCOUNT_HEAD_NOT_PAYMENT','GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED',
                       'GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'}
        for key in producer_keys:
            try:
                bounds=account._creator_queue_bounds(key,allow_renewal=True)
            except (OSError,ValueError) as error:
                reason=self._code(error)
                if reason=='GG_PROTOCOL_MINING_ACCOUNT_EMPTY':rows.append({'state':'EMPTY','payments':0})
                else:rows.append({'state':'REVIEW_REQUIRED' if reason in review_errors else 'UNAVAILABLE','reason':reason})
            else:rows.append({'state':'READY',**bounds})
        return account,account._record_hash,producer_keys,rows

    def _poll_verified(self,*,wait_for_accounts=True):
        node=self._node()
        if callable(getattr(node,'process_ready',None)) and not node.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        with node._lock:
            epoch=node._node
            producer_keys=tuple(self._owned().descriptor()['public_keys'][1:])
            view=node.poll(producer_keys=producer_keys);core=deepcopy(node._packet)
            observed_at_ns=view.get('_certified_observed_monotonic_ns')
            observed_at=observed_at_ns/1_000_000_000 if type(observed_at_ns) is int else time.monotonic()
        view['producers']=node.snapshot()['producers']
        accounts=[]
        syncing_replica=node.role=='REPLICA' and view.get('state')=='SYNCING'
        candidates=() if syncing_replica else tuple(self.accounts.values())
        pending=self._operator_pending or {}
        linked_wallet=pending.get('linked_mining_account') if pending.get('node') is node else None
        validator_queue=None;queue_cache=None
        wallet_ref=self._local_validator_wallet
        index=self._local_validator_index
        if (type(node) is OwnedProtocolNode and node.role=='VALIDATOR' and type(index) is int and 0<=index<4
                and wallet_ref is not None and len(producer_keys)==2 and type(observed_at_ns) is int
                and view.get('node_ready') is True and view.get('connection_state')=='CONNECTED'
                and getattr(node,'_verified_native_epoch',None) is epoch):
            height=core['state']['height']
            registered={row['producer_key'] for row in view['producers']
                        if row.get('record_height')==height and row.get('local_signer_ready') is True}
            validator_queue={'schema':'gg.protocol.local-validator-queue.v1','basis':'OWNED_PROTECTED_WALLET_CERTIFIED_NONCE',
                             'profile':wallet_ref[0],'validator_index':index,'certificate_height':height+1,
                             'slots':[{'producer_slot':slot,'registry_state':'VERIFIED' if key in registered else 'UNOBSERVED',
                                       'state':'UNAVAILABLE'} for slot,key in enumerate(producer_keys)]}
        if linked_wallet is not None:
            deadline=pending['deadline']
            start_at=pending['config']['mining']['start_at_unix_ms']*10**6
            if (self._cancel.is_set() or self._mine_cancel.is_set() or time.time_ns()>=start_at
                    or deadline is not None and time.monotonic()>=deadline):
                linked_wallet=None
        selected=candidates
        if node.role=='LIGHT' and candidates:
            selected=tuple(candidates[(self._account_cursor+index)%len(candidates)] for index in range(min(2,len(candidates))))
            self._account_cursor=(self._account_cursor+len(selected))%len(candidates)
        for account in selected:
            if account.anchor()!=node.anchor:continue
            if not account._lock.acquire(blocking=wait_for_accounts):continue
            try:
                # A payment may have advanced the wallet after this poll
                # captured its certificate. Keep equal-height checks active.
                if account._tip is not None and core['state']['height']+1<account._tip[0]:continue
                snapshot=account._unchanged_observation(core) if (
                    type(account) is AccountProfile and type(node) in (OwnedProtocolNode,LightProtocolNode)) else None
                # A linked payment worker needs an exact current witness even
                # when the account tree still supports an older display proof.
                if snapshot is None or (linked_wallet is not None and linked_wallet==(account.name,account.public_address())
                        and snapshot['certificate_height']!=core['state']['height']+1):
                    if type(node) is OwnedProtocolNode:
                        packet=node.account_witness(account.public_address(),packet=core)
                    else:
                        packet=node.selected_proof('account',account.public_address(),packet=core)
                    account.remember_account(packet,verifier=(node.binary,node._stamp))
                    snapshot=account.snapshot()
                value=snapshot['account']
                if (validator_queue is not None and value is not None and type(account) is AccountProfile
                        and wallet_ref[:3]==(account.name,account.public_address(),'VERIFIED')):
                    # Either the normal observer verified this witness here,
                    # or _unchanged_observation proved the same account tree.
                    queue_cache=self._linked_validator_queue_rows(account,producer_keys,self._local_validator_queue_cache)
                    if queue_cache is not None:
                        for slot,row in zip(validator_queue['slots'],queue_cache[3]):slot.update(row)
            finally:account._lock.release()
            accounts.append({'profile':account.name,'label':snapshot.get('label'),'address':account.public_address(),'display_address':format_address(account.public_address()),'balance_atomic':value['balance_atomic'] if value else None,
                'nonce':value['nonce'] if value else None,'exists':snapshot['account_exists'],'local':True,'state':snapshot['state'],
                'certificate_height':snapshot['certificate_height'],'state_height':snapshot['certificate_height']-1 if snapshot['certificate_height'] else None,
                'verification_scope':'SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'})
        with self._view_lock:
            if self._cancel.is_set() or self.node is not node or node._node is not epoch:raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            if callable(getattr(node,'process_ready',None)) and not node.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
            counters=core['state']['financial_dag'];sample=(observed_at,int(counters['blocks']),int(counters['applied']))
            if self._observations and (sample[1]<self._observations[-1][1] or sample[2]<self._observations[-1][2]):raise ValueError('GG_PROTOCOL_CERTIFIED_COUNTER_REWIND')
            previous={row['profile']:row for row in getattr(self,'_account_views',[])};previous.update({row['profile']:row for row in accounts})
            if validator_queue is not None and self._local_validator_wallet==wallet_ref:
                view['_local_validator_queue']=validator_queue
            self._local_validator_queue_cache=queue_cache
            self._view=view;self._verified_node=node;self._verified_epoch=epoch
            self._account_views=list(previous.values());self._error='';self._revision+=1
            self._observations.append(sample)
            window=self._certified_mining_window
            if (window is not None and window.node is node and window.epoch is epoch
                    and type(observed_at_ns) is int and view.get('node_ready') is True
                    and view.get('connection_state')=='CONNECTED' and view.get('state')=='RUNNING'):
                window.observe(observed_at_ns,sample[1],sample[2])
        # Publish the common certified core/account checkpoint before bounded
        # historical discovery and retirement can delay the next observation.
        if not syncing_replica:self._observe_recent(node,core)
        operation_submission.retire_relay_operations(self.owner,node)
        reconnect.verified(self,node)
        return self.snapshot()

    def _remember_block(self,packet):
        proof=packet['financial_block'];context=proof['context'];creator=proof['creator'];summary=proof['summary']
        row={'hash':context['block_hash'],'genesis_hash':packet['genesis_hash'],'global_index':context['order_index'],'producer_key':creator['key'],'producer_index':-1,
            'sequence':creator['sequence'],'rank':creator['rank'],'parents':list(creator['parents']),'worker_key':creator['worker_key'],'work_hash':creator['work_hash'],
            'transactions':summary['transactions'],'applied':summary['applied'],'rejected':summary['rejected'],
            'state_height':packet['state']['height'],'certificate_height':str(packet['state']['height']+1)}
        with self._view_lock:
            self._proven_blocks[row['hash']]=row
            ordered=sorted(self._proven_blocks,key=lambda key:int(self._proven_blocks[key]['global_index']))
            while len(ordered)>128:self._proven_blocks.pop(ordered.pop(0))
        return row

    def _observe_recent(self,node,core):
        total=int(core['state']['financial_dag']['blocks'])
        if not total:return
        height = core['state']['height']
        genesis = node.anchor['genesis_hash']
        start = max(1, total - 15)
        # Already verified canonical positions answer discovery locally. They
        # remain valid across later certificates on this same chain.
        with self._view_lock:
            known_positions = {int(row['global_index']) for row in self._proven_blocks.values()
                               if row.get('genesis_hash') == genesis and row['state_height'] <= height}
        missing_recent = [index for index in range(start, total + 1) if index not in known_positions]
        if not missing_recent and not self._proof_pending:
            return
        budget=1 if node.role=='LIGHT' else 2
        recent = ()
        if missing_recent:
            # LIGHT verifies one block per pass. Ask for its exact position
            # instead of reloading the other committed rows in the window.
            start, limit = (missing_recent[-1], 1) if node.role == 'LIGHT' else (start, 16)
            selector = {'start': str(start), 'limit': limit}
            page = node._query('/gg/financial-dag/recent-blocks', height, pack(selector))
            if (not isinstance(page,dict) or set(page)!={'blocks','height','schema','state_root'} or page['schema']!='gg.financial.recent-blocks.v1'
                    or page['height']!=height or page['state_root']!=core['state']['state_root']
                    or not isinstance(page['blocks'],list) or len(page['blocks'])!=min(limit,total-start+1)):raise ValueError('GG_PROTOCOL_RECENT_DISCOVERY')
            recent = page['blocks']
            for offset,row in enumerate(recent):
                if not isinstance(row,dict) or set(row)!={'block','index'} or row['index']!=str(start+offset):raise ValueError('GG_PROTOCOL_RECENT_DISCOVERY')
                protocol._hash(row['block'])
        origin=operations._digest(protocol.financial.DOMAIN+b'DAG-GENESIS\0',{'anchor':genesis,'source':protocol.financial.source_hash(node.anchor['genesis']['financial_dag'])})
        for _ in range(budget):
            self._proof_phase+=1;wanted=None
            if self._proof_pending and (not missing_recent or self._proof_phase%2==0):
                identifier,depth=self._proof_pending.popleft()
                with self._view_lock:known=identifier in self._proven_blocks
                if not known:wanted=(identifier,None,depth)
            if wanted is None:
                with self._view_lock:
                    row=next((row for row in reversed(recent) if row['block'] not in self._proven_blocks),None)
                if row is not None:wanted=(row['block'],row['index'],0)
            if wanted is None:break
            identifier,index,depth=wanted;packet=node.selected_proof('block',identifier,packet=core)
            if index is not None and packet['financial_block']['context']['order_index']!=index:raise ValueError('GG_PROTOCOL_RECENT_DISCOVERY_INDEX')
            leaf=self._remember_block(packet);key=leaf['producer_key']
            with node._lock:known=key in node._records
            if not known:node.selected_proof('registry',{'namespace':'producers','key':key},packet=core)
            if depth<7:
                with self._view_lock:known=set(self._proven_blocks)
                queued={entry[0] for entry in self._proof_pending}
                for parent in leaf['parents']:
                    if parent!=origin and parent not in known and parent not in queued:self._proof_pending.append((parent,depth+1));queued.add(parent)

    def _certified_graph(self,view,connected,*,node=None):
        node=self.node if node is None else node
        height=view.get('certificate_height');anchor=node.anchor['genesis_hash'] if node is not None else None
        certified=bool(view.get('state_root') and type(height) is int and height>0)
        leaves=sorted((row for row in self._proven_blocks.values() if certified and row.get('genesis_hash')==anchor and int(row['certificate_height'])<=height),key=lambda row:int(row['global_index']))[-128:]
        keys=sorted({row['producer_key'] for row in leaves})[-32:];indices={key:index for index,key in enumerate(keys)}
        leaves=[row for row in leaves if row['producer_key'] in indices]
        rank_order={rank:index for index,rank in enumerate(sorted({int(row['rank']) for row in leaves}))}
        identities=[]
        for key,index in indices.items():
            record=next((row for row in view.get('producers',[]) if row['producer_key']==key),None)
            identities.append({**deepcopy(record or {}),'index':index,'producer_key':key,'display_name':record['display_name'] if record else 'Producent '+key[:12]})
        blocks=[]
        for index,row in enumerate(leaves):
            blocks.append({'hash':row['hash'],'parent_hashes':list(row['parents']),'height':row['rank'],'rank':row['rank'],
                'layout_rank':rank_order[int(row['rank'])],'producer_sequence':row['sequence'],'proposer_index':indices[row['producer_key']],
                'proposer_key':row['producer_key'],'worker_key':row['worker_key'],'work_hash':row['work_hash'],
                'transaction_count':row['transactions'],'applied':row['applied'],'rejected':row['rejected'],'admission_index':index,
                'canonical_index':row['global_index'],'certificate_height':row['certificate_height'],'state':'SDK_CERTIFIED',
                'sdk_admission_verified':True,'canonical_membership_verified':True,'signature_verified':False,'payload_authenticated':False})
        known={row['hash'] for row in blocks};edges=[{'from':parent,'to':row['hash']} for row in blocks for parent in row['parent_hashes'] if parent in known]
        metrics={'bps':None,'tps':None,'window_seconds':None,'rate_basis':'SDK_CERTIFIED_COUNTER_DELTAS_LOCAL_MONOTONIC_OBSERVATION','tps_basis':'APPLIED_PAYMENTS'}
        if certified and connected and len(self._observations)>=2:
            latest=self._observations[-1];valid_until=latest[0]+5
            if latest[0]<=time.monotonic()<valid_until:
                initial=next(row for row in self._observations if row[0]>=latest[0]-5)
                seconds=latest[0]-initial[0]
                if seconds>=1:
                    metrics.update(bps=(latest[1]-initial[1])/seconds,tps=(latest[2]-initial[2])/seconds,
                        window_seconds=seconds,valid_until_monotonic=valid_until)
        return {'schema':'gg.block-graph.v1','topology':'SDK_CERTIFIED_DAG_SUMMARY_WINDOW','source':'SDK_CERTIFIED_SUMMARIES_NOT_FULL_PAYLOAD_REPLAY',
            'producer_count':max(1,len(indices)),'registered_producer_count':view.get('producer_count'),'producer_identities':identities,
            'blocks':blocks,'edges':edges,'partial_history':True,'history_limit':128,'display_successors':7,
            'canonical_certificate_height':view.get('certificate_height'),'metrics':metrics,'stale':not connected}

    def _watch(self):
        watched=self.node
        while not self._cancel.is_set():
            if self.node is not watched:return
            ready=False
            try:observation=self._poll(wait_for_accounts=False);ready=True
            except (ValueError,OSError,KeyError,http.client.HTTPException) as error:
                code=self._code(error)
                with self._view_lock:
                    if self.node is not watched:return
                    observed=code
                    if code=='GG_PROTOCOL_NODE_RECOVERING' and type(watched) is LightProtocolNode:
                        stopped=watched._transport is not None and not watched._alive()
                        blocked=watched._proof_blocked
                        if stopped or blocked:
                            # Keep the actual failure on this Light session after
                            # subsequent readiness checks start failing.
                            transport_error=getattr(watched._transport,'_terminal_error','')
                            if transport_error:observed=transport_error
                            elif self._error in reconnect.TRANSIENT or self._error in (
                                    'GG_OWNED_PUBLIC_VERIFIER_DEADLINE','GG_PROTOCOL_LIGHT_PROOF_WAIT_STOPPED',
                                    'GG_NATIVE_PIPE_STOP_PENDING','GG_PROTOCOL_RELAY_DEADLINE'):
                                observed=self._error
                            else:observed=blocked or 'GG_PROTOCOL_RELAY_DISCONNECTED'
                    self._error=observed;self._revision+=1
                if code not in ('GG_PROTOCOL_NODE_RECOVERING','GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED'):
                    reconnect.replica_failed(self,watched,error)
                if reconnect.schedule(self,watched,error):return
            else:
                if self._observation_sink is not None and self.node is watched and not self._cancel.is_set():
                    self._observation_sink(observation)
            self._advance_operator_start(ready)
            self._start_inbox_forwarding()
            if self._cancel.wait(1):return

    def _bind_operator_start(self,node):
        """Bind the validated run plan before its owned observer can start."""
        self._operator_failure_diagnostic = None
        request=self._operator_start_request
        if request is None:return
        record={'node':node,'config':deepcopy(request['config']),'operator':request['operator'],
            'requires_certificate':request['extras'],'deadline':None,'attempt':request,
            'operator_bundle':deepcopy(request.get('operator_bundle'))}
        if 'linked_mining_account' in request:
            record['linked_mining_account']=request['linked_mining_account']
        self._operator_start_record=record;self._operator_pending=record
        self._operator_start_state='RECOVERING' if request['config']['role']!='LIGHT' else 'STARTING_NODE'
        self._operator_start_error=''

    def _operator_process_started(self,node,record):
        # A worker must never wait for _control: stop joins it while holding
        # that lock. This short public-state lock performs no IO or joins.
        with self._view_lock:
            if record is None or self._operator_start_record is not record or self.node is not node:return
            if self._cancel.is_set():
                self._operator_pending=None;self._operator_start_state='STOPPED';self._operator_start_error='';return
            if not getattr(node,'process_ready',lambda:False)():return
            if record['requires_certificate']:
                record['deadline']=time.monotonic()+120
                self._operator_start_state='WAITING_FOR_CERTIFICATE'
            else:
                self._operator_pending=None;self._operator_start_state='NODE_STARTED'
            self._operator_start_error='';self._revision+=1

    def _operator_process_failed(self,node,record,error):
        with self._view_lock:
            if record is None or self._operator_start_record is not record or self.node is not node:return
            stopped=self._cancel.is_set()
            self._operator_pending=None;self._operator_start_state='STOPPED' if stopped else 'FAILED'
            self._operator_start_error='' if stopped else self._code(error);self._revision+=1
            if not stopped:
                from backend.gg_protocol_diagnostics import failure
                self._operator_failure_diagnostic = failure(error)

    def _linked_mining_ready(self,pending):
        node=pending['node'];name,address=pending['linked_mining_account']
        if (self._local_validator_wallet or ())[:3]==(name,address,'UNAVAILABLE'):
            raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REQUIRED')
        account=self.accounts.get(name)
        if (account is None or self._verified_node is not node or self._verified_epoch is not node._node
                or (self._view or {}).get('connection_state')!='CONNECTED'):
            return False
        if not account._lock.acquire(blocking=False):return False
        try:
            if account.anchor()!=node.anchor or account.public_address()!=address:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
            tip=getattr(node,'_tip',None)
            return (tip is not None and account._tip==tip and any(
                row['profile']==name and row['address']==address and row['certificate_height']==tip[0]
                for row in self._account_views))
        finally:account._lock.release()

    def _cancel_linked_mining_start(self,pending):
        pending['requires_certificate']=False
        self._operator_pending=None
        ready=getattr(pending['node'],'process_ready',lambda:True)()
        self._operator_start_state='NODE_STARTED' if ready else 'RECOVERING'
        self._operator_start_error='';self._revision+=1

    def _advance_operator_start(self,ready):
        # Reuse the owned observer thread, without blocking another CLI node's
        # startup on quorum. Nonblocking acquisition also lets stop join this
        # thread while its caller holds the command lock.
        if self._operator_pending is None or not self._control.acquire(blocking=False):return
        try:
            pending=self._operator_pending
            if pending is None:return
            if self._cancel.is_set() or self.node is not pending['node']:
                self._operator_pending=None;self._operator_start_state='STOPPED';return
            linked=pending.get('linked_mining_account')
            if linked is not None and self._mine_cancel.is_set():
                self._cancel_linked_mining_start(pending);return
            process_ready=getattr(pending['node'],'process_ready',lambda:True)()
            if not process_ready:return
            if not pending.get('requires_certificate',True):
                self._operator_pending=None;self._operator_start_state='NODE_STARTED';self._operator_start_error='';return
            if pending['deadline'] is None:
                pending['deadline']=time.monotonic()+120
                self._operator_start_state='WAITING_FOR_CERTIFICATE'
            config=pending['config']
            if time.monotonic()>=pending['deadline']:
                self._operator_pending=None
                self._operator_start_error=('GG_PROTOCOL_START_WALLET_TIMEOUT' if self._operator_start_state=='WAITING_FOR_WALLET'
                    else 'GG_PROTOCOL_START_CERTIFICATE_TIMEOUT')
                self._operator_start_state='NODE_STARTED' if linked is not None else 'FAILED'
                self._revision+=1;return
            try:
                if linked is not None and time.time_ns()>=config['mining']['start_at_unix_ms']*10**6:
                    raise ValueError('GG_PROTOCOL_MINING_START_MISSED')
                if not ready:return
                if linked is not None and not self._linked_mining_ready(pending):
                    if self._operator_start_state!='WAITING_FOR_WALLET':
                        self._operator_start_state='WAITING_FOR_WALLET';self._revision+=1
                    return
                # Consume before an effect. The optional linked-wallet run is
                # one request, including a failure to bind its signed range.
                self._operator_pending=None;self._operator_start_state='STARTING_SERVICES'
                if linked is not None:
                    mining=config['mining']
                    _,limit=self._mining_account_source(linked[0],mining['producer_slot'])
                    if mining.get('account_nonce_limit',limit)!=limit:
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
                    config={**config,'mining':{**mining,'account_nonce_limit':limit}}
                self._start_extras(config,pending['node'],operator=pending.get('operator',True))
                self._operator_start_state='STOPPED' if self._cancel.is_set() or self.node is not pending['node'] else 'READY'
                self._operator_start_error=''
            except (ValueError,OSError,KeyError,RuntimeError,http.client.HTTPException) as error:
                stopped=self._cancel.is_set() or self.node is not pending['node']
                self._operator_pending=None
                self._operator_start_state='STOPPED' if stopped else 'NODE_STARTED' if linked is not None else 'FAILED'
                self._operator_start_error='' if stopped or linked is not None and self._mine_cancel.is_set() else self._code(error)
                if not stopped and linked is None:self.request_stop()
            self._revision+=1
        finally:self._control.release()

    def _start_extras(self,config,node,*,operator):
        def check():
            if self._cancel.is_set() or self.node is not node:raise ValueError('GG_PROTOCOL_START_STOPPED')
            if callable(getattr(node,'process_ready',None)) and not node.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        check()
        if config['producer']:self.dispatch('protocol.producer_open',{})
        for row in config.get('pools',[]):
            check();values={name:value for name,value in row.items() if name!='create'}
            self.dispatch(('protocol.pool_ensure' if operator else 'protocol.pool_create') if row['create'] else 'protocol.pool_open',values)
        check()
        if config.get('relay') is not None:self.dispatch('protocol.relay_start',config['relay'])
        for row in config.get('account_submissions',[]):check();self.dispatch('protocol.submit_account',row)
        if config['mining'] is not None:
            check()
            if not config['producer']:raise ValueError('GG_PROTOCOL_MINING_PRODUCER_REQUIRED')
            self.dispatch('protocol.mine_start',config['mining'])
        if config.get('pool_work') is not None:
            check()
            if config['mining'] is not None:raise ValueError('GG_PROTOCOL_TWO_WORK_LOOPS_REQUESTED')
            self.dispatch('protocol.pool_work_start',config['pool_work'])

    def _record_producer_progress(self, stage, result=None):
        """Keep a bounded local timeline of decisions, without retaining originals."""
        event = {'stage': stage}
        if isinstance(result, dict):
            reason = result.get('mempool_reason') or result.get('reason')
            for field, value in (('state', result.get('state')), ('reason', reason),
                                 ('work_window_phase', result.get('work_window_phase'))):
                if isinstance(value, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,100}', value):
                    event[field] = value
            for field in ('blocks', 'prepared_blocks', 'ready_prefix_blocks', 'elapsed_ns',
                          'wait_after_certificate_height', 'wait_until_certificate_height'):
                value = result.get(field)
                if type(value) is int and 0 <= value < 2**63:
                    event[field] = value
            for field in ('epoch_headroom_ms', 'required_epoch_headroom_ms'):
                value = result.get(field)
                if type(value) is int and -2**63 < value < 2**63:
                    event[field] = value
        if self._mine_current_slot is not None:event['producer_slot']=self._mine_current_slot
        events = self._producer_events
        previous = events[-1] if events else {}
        if len(previous) == len(event) + 1 and all(previous.get(key) == value for key, value in event.items()):
            return
        event['monotonic_ns'] = str(monotonic_ns())
        self._producer_events = (*events[-63:], event)

    @contextmanager
    def _time_producer_phase(self, stage):
        started=monotonic_ns()
        state='INTERRUPTED'
        try:
            yield
            state='COMPLETED'
        finally:
            self._record_producer_progress(stage,{'state':state,'elapsed_ns':monotonic_ns()-started})

    def _mark_mining_startup(self, node, phase):
        """Keep the first startup milestones for this native run."""
        window = self._certified_mining_window
        if (window is None or window.finished_ns is not None or window.node is not node
                or window.epoch is not getattr(node, '_node', None)
                or 'preparing_originals' in window.startup or phase in window.startup):
            return
        stamp = monotonic_ns()
        if window.started_ns <= stamp <= window.deadline_ns:
            window.startup[phase] = stamp

    def _mining_account_source(self,name,slot):
        account=self.accounts.get(name) if type(name) is str else None
        node=self._node()
        if not isinstance(account,AccountProfile) or account.anchor()!=node.anchor:
            raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REQUIRED')
        key=self.owner.descriptor()['public_keys'][slot+1]
        return account,account._creator_queue_limit(key,allow_renewal=True)

    def _mining_queue_review(self,account_source,slot,relay_source,*,packet=None,require_relay_prefix=False):
        """Count protected payment inventory at one verified SDK account view."""
        if account_source is None and relay_source is None:return {}
        node=self._node()
        epoch=node._node
        if packet is None or abs(time.time_ns()-payments.certificate_time_ns(packet))>5_000_000_000:
            packet=payments._fresh(self,node)
        else:
            fields=protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())
            packet={name:packet[name] for name in fields}
        verifier=(node.binary,node._stamp)
        quote={}
        relay_prefix_ready=False
        if account_source is not None:
            account,limit=account_source
            key=self.owner.descriptor()['public_keys'][slot+1]
            witness=payments._sender_witness(node,account,packet=packet)
            bounds=account._creator_queue_bounds(key,packet=witness,verifier=verifier,allow_renewal=True)
            if bounds['signed_end_nonce']!=limit:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
            quote['account_eligible_payments']=bounds['payments']
        if relay_source is not None:
            remaining=0
            nonces={}
            for entry in relay_source[3]:
                sender=entry.public_address()
                if sender not in nonces:
                    witness=payments._sender_witness(node,entry,packet=packet)
                    verified=financial.verify_account(witness,node.anchor,sender,binary=verifier[0],stamp=verifier[1])
                    if not verified['financial_account_exists']:
                        raise ValueError('GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED')
                    nonces[sender]=entry._nonce(verified)
                first=int(entry._body['first_nonce'])
                end=int(entry._body['end_nonce'])
                nonce=nonces[sender]
                relay_prefix_ready=relay_prefix_ready or first<=nonce<end
                remaining+=max(0,end-max(first,nonce))
            quote['relay_remaining_payment_count']=remaining
        if not payments._source_active(self,node,epoch):
            raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
        if require_relay_prefix and not relay_prefix_ready:
            if quote.get('relay_remaining_payment_count'):
                raise ValueError('GG_PROTOCOL_INBOX_EARLIER_NONCE_REQUIRED')
            raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY')
        return quote

    def _require_mining_queues(self,account_source,slot,relay_source,*,minimum_account=None,minimum_relay=None):
        # Only a single exact relay document has a reviewed contiguous prefix.
        exact_relay=relay_source if relay_source is not None and len(relay_source[3])==1 else None
        if minimum_relay is not None and exact_relay is None:
            raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_MINIMUM')
        if minimum_account is None and exact_relay is None:return
        quote=self._mining_queue_review(account_source if minimum_account is not None else None,slot,exact_relay,
            require_relay_prefix=exact_relay is not None)
        if minimum_account is not None and quote['account_eligible_payments']<minimum_account:
            raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT')
        if minimum_relay is not None and quote['relay_remaining_payment_count']<minimum_relay:
            raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_TOO_SHORT')

    def _mining_relay_source(self, local_slot, *, document_hash=None):
        # The caller holds the command lock from review or dispatch.
        if document_hash is not None:protocol._hash(document_hash)
        policy=self._relay_policy or {}
        relay_slot=policy.get('producer_slot') if policy.get('accept_accounts') else None
        if relay_slot not in (0,1) or relay_slot==local_slot and (policy.get('auto_forward',True) or policy.get('pool') is not None):
            raise ValueError('GG_PROTOCOL_MINING_RELAY_SLOT_REQUIRED')
        node=self._node();book=self._inbox
        binding=(node,node._node,self.producer,book,self._relay,self._relay_session,self._codec_server)
        self._check_inbox_mining(binding,None)
        key=self.owner.descriptor()['public_keys'][relay_slot+1]
        with self._drain_lock,book._lock:
            entries=tuple(entry for identifier,entry in book.entries.items()
                          if (document_hash is None or identifier==document_hash)
                          and entry._body['producer_key']==key and entry._body['paused_nonce'] is None)
            if not entries:raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY')
            if relay_slot==local_slot and (len(entries)!=1 or any(
                    entry is not entries[0] and entry._body['producer_key']==key and entry._body['window'] is not None
                    for entry in book.entries.values())):
                raise ValueError('GG_PROTOCOL_SHARED_CREATOR_RELAY_SCOPE')
            drain=self._drains.get(key)
            if drain is not None and not any(self._relayed_sources.get(drain['profile']) is entry for entry in entries):
                raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
        if any(state!='UNSENT' for _,state in self.producer.pending_broadcasts(key)):
            admission=self.producer.payment_admission_status(key)
            if not admission['ready']:raise ValueError('GG_PROTOCOL_MINING_RELAY_REVIEW_REQUIRED')
        return relay_slot,key,binding,entries

    def _check_terminal_mining_window(self,duration,*,start_ns=None):
        deadline=self.terminal_session_deadline_ns
        if deadline is None:return
        if start_ns is None:start_ns=monotonic_ns()
        if start_ns+duration*10**9>=deadline:
            raise ValueError('GG_PROTOCOL_MINING_TERMINAL_DEADLINE')

    def _arm_mining(self, args, slot, account, relay_scope):
        start_at=args['start_at_unix_ms']
        delay=mining_start_delay_ns(start_at)
        start=monotonic_ns()+delay
        self._check_terminal_mining_window(args.get('duration_seconds',60),start_ns=start)
        wall_start=start_at*10**6
        node=self._node()
        binding=(node,node._node,self.owner,self.producer,account,relay_scope)
        payload={key:value for key,value in args.items() if key!='start_at_unix_ms'}
        if (self._operator_start_state=='STARTING_SERVICES'
                and (self._operator_start_record or {}).get('linked_mining_account') is not None):
            self._check_work()
        else:self._mine_cancel.clear()
        self._mine_error=''
        self._mine_wait='WAITING_FOR_SCHEDULED_START'
        self._mine_compute=payload.get('compute','CPU')
        self._mine_producer_slot=slot
        self._mine_slots_selected=(slot,)
        self._mine_slot_states={}
        thread=threading.Thread(target=self._run_armed_mining,
            args=(start,wall_start,binding,payload),name='GG-protocol-armed-mining',daemon=True)
        self._mine_thread=thread
        try:
            thread.start()
        except RuntimeError:
            self._mine_thread=None
            self._mine_wait=None
            raise
        return self.snapshot()

    def _run_armed_mining(self, start, wall_start, binding, payload):
        node,epoch,owner,producer,account,relay_scope=binding
        armed=threading.current_thread()
        resources=ExitStack()
        try:
            worker=None
            compute=payload.get('compute','CPU')
            prepare_delay=start-_MINING_GPU_PREPARE_NS-monotonic_ns()
            if compute!='CPU':
                if prepare_delay>0 and self._mine_cancel.wait(prepare_delay/10**9):return
                if (self.node is not node or node._node is not epoch or self.owner is not owner
                        or self.producer is not producer or self._mine_thread is not armed):
                    raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
                self._check_work()
                self._retire_gpu_search()
                deadline=start/10**9+payload.get('duration_seconds',60)
                search=resources.enter_context(self._gpu_nonce_search(compute,deadline,self._check_work,
                    scheduled_start_ns=start))
                worker=(resources,search)
            if self._mine_cancel.wait(max(0,start-monotonic_ns())/10**9):return
            while not self._mine_cancel.is_set() and not self._cancel.is_set():
                if not self._control.acquire(timeout=.025):
                    if monotonic_ns()-start>_MINING_ARM_LATE_NS:
                        raise ValueError('GG_PROTOCOL_MINING_START_MISSED')
                    continue
                try:
                    self._check_work()
                    if (self._mine_thread is not armed or self.node is not node or node._node is not epoch
                            or self.owner is not owner or self.producer is not producer):
                        raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
                    if account is not None and self.accounts.get(payload['account_profile']) is not account:
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
                    slot=payload['producer_slot']
                    if relay_scope is not None:
                        document=payload.get('relay_document_hash')
                        fresh=self._mining_relay_source(None if document is not None else slot,
                            document_hash=document)
                        if fresh!=relay_scope:raise ValueError('GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED')
                    minimum=payload.get('minimum_account_payments')
                    source=None
                    if minimum is not None:
                        source=self._mining_account_source(payload['account_profile'],slot)
                        if source[0] is not account or source[1]!=payload['account_nonce_limit']:
                            raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
                    self._require_mining_queues(source,slot,relay_scope,minimum_account=minimum,
                        minimum_relay=payload.get('minimum_relay_payments'))
                    if (not 0<=time.time_ns()-wall_start<=_MINING_ARM_LATE_NS
                            or not 0<=monotonic_ns()-start<=_MINING_ARM_LATE_NS):
                        raise ValueError('GG_PROTOCOL_MINING_START_MISSED')
                    self._check_work()
                    # Only this live owner can consume the armed command.
                    prepared={'_armed_gpu':worker} if worker is not None else {}
                    self.dispatch('protocol.mine_start',{key:value for key,value in payload.items()
                        if key not in ('minimum_account_payments','minimum_relay_payments')},
                        _armed_start_ns=start,**prepared)
                    return
                finally:self._control.release()
        except (OSError, RuntimeError, ValueError) as error:
            if not self._mine_cancel.is_set() and not self._cancel.is_set():
                self._mine_error=self._code(error)
        finally:
            try:resources.close()
            except (OSError,RuntimeError,ValueError) as error:self._mine_error=self._code(error)
            finally:
                if self._mine_thread is armed:self._mine_wait=None
                self._revision+=1

    def _mine(self,key,duration,produce_empty=True,max_blocks=wire.MAX_OWN_PIPELINE,compute='CPU',*,scoped_drain=None,
            drain_key=None,relay_scope=None,scheduled_start_ns=None,prepared_gpu=None):
        self._producer_events=()
        self._mine_last_submission=None
        end_ns=None if scheduled_start_ns is None else scheduled_start_ns+duration*10**9
        with self._view_lock:
            if prepared_gpu is None:self._gpu_work_window=None
            node=self.node
            epoch=getattr(node,'_node',None)
            window=None
            if epoch is not None:
                utc_before=time.time_ns()
                started=monotonic_ns()
                utc_after=time.time_ns()
                utc_bounds=(str(utc_before),str(utc_after)) if utc_before<=utc_after else None
                window=CertifiedMiningWindow(node,epoch,started,duration,start_utc_ns=utc_bounds,deadline_ns=end_ns)
            self._certified_mining_window=window
        self._record_producer_progress('STARTING')
        shared=relay_scope is not None and scoped_drain is not None and drain_key==relay_scope[1]
        if shared:
            run=self._mine_shared_creator
            options={'relay_scope':relay_scope,'scoped_drain':scoped_drain}
        else:
            run=self._mine_slots if type(key) is tuple else self._mine_loop
            options={'relay_scope':relay_scope} if relay_scope is not None else {}
        try:
            try:
                self._check_terminal_mining_window(duration,start_ns=scheduled_start_ns)
                if end_ns is not None:
                    now=monotonic_ns()
                    if now>=end_ns or not 0<=now-scheduled_start_ns<=_MINING_ARM_LATE_NS:
                        raise ValueError('GG_PROTOCOL_MINING_START_MISSED')
                    options['deadline']=end_ns/10**9
            except ValueError as error:
                self._mine_error=self._code(error)
                self._revision+=1
                self._record_producer_progress('STOPPED',{'reason':self._mine_error})
                return
            if compute=='CPU':
                self._mark_mining_startup(node, 'compute_ready')
                return run(key,duration,produce_empty,max_blocks,**options)
            deadline=time.monotonic()+duration if end_ns is None else options['deadline']
            try:
                context=(self._gpu_nonce_search(compute,deadline,self._check_work) if prepared_gpu is None
                         else nullcontext(prepared_gpu[1]))
                with context as search:
                    remaining=deadline-time.monotonic()
                    if remaining>0 and not self._mine_cancel.is_set():
                        self._mark_mining_startup(node, 'compute_ready')
                        run(key,remaining,produce_empty,max_blocks,search=search,**options)
            except (OSError,RuntimeError,ValueError) as error:
                if self._gpu_search is not None or not self._mine_cancel.is_set() and not self._cancel.is_set():
                    self._mine_error=self._code(error)
                self._revision+=1
            finally:self._record_producer_progress('STOPPED', {'reason': self._mine_error})
        finally:
            with self._view_lock:
                if window is not None and self._certified_mining_window is window:
                    window.finished_ns=min(monotonic_ns(),window.deadline_ns)
                    self._revision+=1
            if scoped_drain is not None or relay_scope is not None:
                with self._drain_lock:
                    if scoped_drain is not None:
                        local_key=key if drain_key is None else drain_key
                        if self._drains.get(local_key) is scoped_drain:del self._drains[local_key]
                    if relay_scope is not None and self._mine_relay_scope is relay_scope:self._mine_relay_scope=None
                    if shared and self._mine_shared_key==drain_key:self._mine_shared_key=None
            if prepared_gpu is not None:
                try:prepared_gpu[0].close()
                except (OSError,RuntimeError,ValueError) as error:
                    self._mine_error=self._code(error)
                    self._record_producer_progress('STOPPED',{'reason':self._mine_error})
                    self._revision+=1

    @contextmanager
    def _gpu_nonce_search(self,compute,deadline,check,*,scheduled_start_ns=None):
        from backend.gg_opencl_sha256 import GpuNonceSearch
        node=self.node;epoch=node._node;owner=self.owner
        work=getattr(node,'work_budget',None)
        def check_worker():
            check()
            if self.node is not node or node._node is not epoch or self.owner is not owner:
                raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
        contain=None
        if os.name=='nt' and type(node) is OwnedProtocolNode:
            from backend.gg_native_process_policy import contain_owned_native
            def contain(process):
                check_worker()
                return contain_owned_native(process,owner,resources=native_resources.current(node))
        search=GpuNonceSearch(hybrid=compute=='CPU_GPU',percent=work.gpu_queue_cap_percent if work else lambda:100,
            cpu_percent=lambda:work.scale(100) if work else 100,check=check_worker,deadline=deadline,contain=contain)
        window=(node,epoch,search,scheduled_start_ns if scheduled_start_ns is not None else monotonic_ns(),None)
        with self._view_lock:self._gpu_work_window=window
        self._gpu_search=search
        try:
            with search:
                native_resources.remember_gpu_probe(True)
                if work is not None:work.gpu_active=True
                yield search
        finally:
            with self._view_lock:
                if self._gpu_work_window is window:
                    self._gpu_work_window=(*window[:4],monotonic_ns())
            if search.process is None:self._gpu_search=None
            if work is not None:work.gpu_active=False

    def _retire_gpu_search(self):
        if self._gpu_search is not None:
            self._gpu_search.close()
            self._gpu_search=None

    def _gpu_work_observation(self,node):
        window=self._gpu_work_window
        if node is None or window is None or window[0] is not node or window[1] is not node._node:
            return None
        _,_,search,started,finished=window
        work=search.measurement()
        end=monotonic_ns() if finished is None else finished
        elapsed=end-started
        if (cpu:=work.get('cpu')) is not None:
            work['cpu']={**cpu,'hashes_per_second':round(1_000_000_000*cpu['attempts']/elapsed) if elapsed>0 else None}
        measured=(work['batches']>0 and work['profiled_batches']==work['batches']
            and 0<=work['kernel_ns']<=elapsed and elapsed>0)
        return {'schema':'gg.local.gpu-work.v1','basis':'OWNED_OPENCL_QUEUE_EVENTS',
            'state':'RUNNING' if finished is None else 'FINISHED',
            'worker_cpu_in_node_group':getattr(search,'worker_cpu_in_node_group',False),
            'started_monotonic_ns':str(started),'observed_monotonic_ns':str(end),
            'queue_kernel_percent':100*work['kernel_ns']/elapsed if measured else None,
            'hashes_per_second':round(1_000_000_000*work['attempts']/elapsed) if elapsed>0 and work['batches'] else None,
            **work}

    def _record_creator_selection_wait(self,producer,key,pending,packet,record):
        if packet is not None and producer._attempt_context_changed(key,packet,record):
            self._mine_wait='WORK_CONTEXT_CHANGED_REVIEW_REQUIRED'
            self._mine_error='GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED'
        elif any(state=='LEGACY_UNKNOWN' for _,state in pending):
            self._mine_wait='REVIEW_REQUIRED'
        else:
            self._mine_wait='WAITING_FOR_CREATOR_SELECTION'
        self._record_producer_progress('WAITING_FOR_SELECTION',{'state':self._mine_wait})
        return self._mine_wait=='WORK_CONTEXT_CHANGED_REVIEW_REQUIRED'

    def _review_creator_queue_recovery(self,original,packet,check,*,expected=None):
        node=self.node;body=original.core['body'];rows=body['payments']
        if not rows or node.anchor['genesis']['protocol'].get('environment')!='TESTNET':return None
        sender=rows[0]['body']['sender']
        account=next((item for item in self.accounts.values() if isinstance(item,AccountProfile)
            and item.public_address()==sender and item.anchor()==node.anchor),None)
        if account is None or expected is not None and account is not expected[0]:
            if expected is not None:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_QUEUE_CHANGED')
            return None
        fields=protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())
        try:
            witness=payments._sender_witness(node,account,packet={field:packet[field] for field in fields})
        except (OwnedCertificateReadDeferred,TimeoutError):
            if expected is not None:raise
            return None
        args=(body['producer_key'],original.identifier,rows,witness)
        options={'verifier':(node.binary,node._stamp),'check':check}
        match=account._legacy_creator_renewal(*args,**options,expected=expected[1] if expected is not None else None)
        if expected is None:return (account,match) if match is not None else None
        if match is None:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_QUEUE_CHANGED')

    def _renew_scoped_mining_attempt(self,key,pending,search,*,certificate=None):
        identifier,state=pending[0]
        drain=self._drains.get(key)
        if (state!='ATTEMPTED' or drain is None or 'scoped_account' not in drain
                or self.accounts.get(drain['profile']) is not drain['scoped_account']
                or 'rejected_nonce' in drain):
            return None
        account=drain['scoped_account'];node=self.node
        if not isinstance(account,AccountProfile):return None
        verifier=(node.binary,node._stamp)

        def sender_witness(packet):
            fields=protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())
            return payments._sender_witness(node,account,packet={field:packet[field] for field in fields})

        def check_claim_packet(packet):
            verified,_=account._verify_account(sender_witness(packet),verifier=verifier)
            self._check_work()
            if not verified['financial_account_exists'] or account._nonce(verified)!=first_nonce:
                raise ValueError('GG_PROTOCOL_WORK_RENEWAL_ACCOUNT_SEQUENCE_CHANGED')

        # The signed wallet journal authorizes this exact protected core.
        # The producer independently verifies its selection and work expiry.
        try:
            renewal=account._creator_renewal_head(key)
            if certificate is not None and renewal is not None and renewal[0]!=identifier:
                # Producer reconciliation can retire the first selected core
                # before the wallet observer advances the certified nonce.
                account.remember_account(sender_witness(certificate),verifier=verifier)
                self._check_work()
                renewal=account._creator_renewal_head(key)
            if renewal is None or renewal[0]!=identifier or renewal[2]>drain['nonce_limit']:return None
            _,first_nonce,_=renewal
            review=work_renewal.review(self.producer,key,check=self._check_work)
            if review._identifier!=identifier:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED')
            job_digest=work_renewal._job_digest(unpack(review._job))
            if drain.get('exhausted_renewal_job')==job_digest:
                result={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'WORK_ATTEMPTS_FINISHED'}
            else:
                cursor=drain.get('renewal_search_cursor',(job_digest,0))
                result=work_renewal.confirm(self.producer,review,check=self._check_work,
                    deadline=self._mine_until,search_context=nullcontext(search) if search is not None else None,
                    defer_work_window=True,check_claim_packet=check_claim_packet,search_cursor=cursor)
                if result['state']=='WORK_ATTEMPTS_FINISHED':
                    if result['nonce_space_exhausted']:
                        drain['exhausted_renewal_job']=result['job_digest']
                        drain.pop('renewal_search_cursor',None)
                    else:
                        drain['renewal_search_cursor']=(result['job_digest'],result['next_nonce'])
                        if search is not None:result={**result,'state':'WORK_EXHAUSTED'}
                elif result.get('renewal_recorded'):
                    drain.pop('renewal_search_cursor',None)
        except work_renewal._WindowUnavailable as error:
            if error.window is None:
                result={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':self._code(error)}
            else:
                result=_window_wait(error.window)
                result['work_window_phase']=error.phase
        except (OwnedCertificateReadDeferred,TimeoutError) as error:
            result={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':self._code(error)}
        except ValueError as error:
            reason=self._code(error)
            if reason in ('GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT',
                          'GG_PROTOCOL_WORK_RENEWAL_CONTEXT_CHANGED','GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED'):
                result={'state':'WAITING_FOR_CREATOR_SELECTION','reason':reason}
            elif reason in ('GG_PROTOCOL_WORK_RENEWAL_CAPACITY','GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET',
                            'GG_PROTOCOL_WORK_RENEWAL_ACCOUNT_SEQUENCE_CHANGED'):
                result={'state':'REVIEW_REQUIRED','reason':reason}
            else:raise
        state=result['state']
        if state=='MEMPOOL_REJECTED':
            self._mine_wait='REJECTED_REQUIRES_REVIEW'
            self._mine_error='GG_PROTOCOL_CORE_MEMPOOL_REJECTED'
        elif state=='REVIEW_REQUIRED':
            self._mine_wait=state;self._mine_error=result['reason']
        elif state in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','WAITING_FOR_RESOURCE_BUDGET'):
            self._mine_wait=state;self._mine_error=''
        elif state in ('WORK_ATTEMPTS_FINISHED','WORK_EXHAUSTED'):
            self._mine_wait='RENEWING_WORK';self._mine_error=''
        else:
            self._mine_wait='WAITING_FOR_CREATOR_SELECTION';self._mine_error=''
        if result.get('broadcast_attempts')==1 and result.get('renewal_recorded') is True:
            self._mine_last_submission={**result,'blocks':1,'SDK_selected':False}
            self._record_producer_progress('SUBMISSION_RESULT',self._mine_last_submission)
        else:
            self._record_producer_progress('WAITING_FOR_SELECTION',result)
        return result

    @staticmethod
    def _reconcile_creator_queue(producer,key):
        try:
            packet,record=producer.reconcile(key)
        except (OwnedCertificateReadDeferred,TimeoutError):
            pending=producer.pending_broadcasts(key)
            if not any(state=='ATTEMPTED' for _,state in pending):
                raise
            # A deferred certificate read says nothing about a consumed
            # attempt. Let the finite worker poll again outside its locks.
            return None,None,pending
        return packet,record,producer.pending_broadcasts(key)

    def _creator_proof_read_wait(self,check,error):
        check()
        self._mine_wait='WAIT_FOR_CERTIFIED_WORK_WINDOW'
        result={'state':self._mine_wait,'reason':error.reason,
                'payments_executed_asserted':False}
        self._record_producer_progress('WAITING_FOR_SELECTION',result)
        return result

    def _submission_retry_head(self,node,result):
        if result is None:return None
        state=result['state']
        if state in ('MEMPOOL_ACCEPTED','BROADCAST_PREVIOUSLY_SEEN','BROADCAST_OUTCOME_UNKNOWN'):
            self._record_producer_progress('WAITING_FOR_SELECTION',{'state':'WAITING_FOR_CREATOR_SELECTION'})
        elif state!='WAIT_FOR_CERTIFIED_WORK_WINDOW' or result.get('reason')!='CERTIFICATE_TOO_OLD':
            return None
        return getattr(node,'_tip',None)

    def _pending_creator_window_wait(self,node,packet,record,pending,check):
        if not pending or packet is None or type(node) is not OwnedProtocolNode:return None
        # At rollover header H still certifies state H-1. A retained core
        # already has its payments. Wait before reopening its account queue.
        window=assess_work_window(packet,node.anchor)
        retained_window=None
        if (window['reason']!='CERTIFIED_EPOCH_ADVANCE_PENDING' and record is not None
                and packet['state']['protocol'].get('previous_producer_work') is not None):
            retained_window=self.producer._retained_head_mining_window(
                pending[0][0],packet,time.time_ns(),record=record,check=check)
            if retained_window is not None and 'context_epoch' in retained_window and retained_window['ready']:
                return None
        if window['reason'] not in ('CERTIFIED_EPOCH_ADVANCE_PENDING','CERTIFIED_ANCHOR_ADVANCE_PENDING'):
            if not window['ready'] or getattr(node,'work_budget',None) is None:return None
            window=retained_window or self.producer._retained_head_mining_window(pending[0][0],packet,time.time_ns())
            if window is None or window['reason'] not in ('EPOCH_HEADROOM','WORK_ANCHOR_HEADROOM'):return None
            if window['reason']=='EPOCH_HEADROOM' and window['epoch_headroom_ns']<=0:return None
        check()
        result=_window_wait(window)
        self._mine_wait=result['state']
        self._record_producer_progress('DRAIN_RESULT',{**result,'ready_prefix_blocks':0})
        return result

    def _mine_iteration(self,node,key,produce_empty,max_blocks,search,*,before_fill=None):
        """Advance one creator without waiting for its next eligible head."""
        wait_seconds=_PRODUCER_POLL_SECONDS
        wait_after=None
        result=None
        self._mark_mining_startup(node, 'waiting_for_producer_locks')
        with self._producer_work_scope(node,self._check_work), self.producer.verified_work_scope():
            self._mark_mining_startup(node, 'producer_locks_acquired')
            pending=self.producer.pending_broadcasts(key)
            if pending and all(state=='UNSENT' for _,state in pending):
                # Authenticate the protected head before acquiring its
                # fresh certificate. Reconciliation can retire it.
                head=pending[0][0]
                with self._time_producer_phase('RETAINED_CORE_CHECK'):
                    self.producer._verified_position(head,self._check_work)
                self._mark_mining_startup(node, 'retained_core_verified')
                try:
                    with self._time_producer_phase('RETAINED_WORK_CHECK'):
                        self.producer._retained_mining_work(head,self._check_work)
                except (OSError,ValueError):
                    # A newer certificate can retire this original.
                    # A surviving head must pass the normal verifier.
                    self._check_work()
            self._mark_mining_startup(node, 'reconciling_creator_selection')
            try:
                with self._time_producer_phase('CREATOR_SELECTION_CHECK'):
                    packet,record,pending=self._reconcile_creator_queue(self.producer,key)
            except (OwnedCertificateReadDeferred,OwnedCertificateReadTimeout) as error:
                return self._creator_proof_read_wait(self._check_work,error),wait_seconds,wait_after,False
            if packet is not None:self._mark_mining_startup(node, 'creator_selection_verified')
            if before_fill is not None and before_fill(packet,pending):
                return result,wait_seconds,None,False
            # Renew only work around this run's own exact, expired original.
            if any(state!='UNSENT' for _,state in pending):
                if self._record_creator_selection_wait(self.producer,key,pending,packet,record):
                    result=self._renew_scoped_mining_attempt(key,pending,search,certificate=packet)
                    if result is None or result['state'] in ('MEMPOOL_REJECTED','REVIEW_REQUIRED'):
                        return result,wait_seconds,wait_after,True
                    wait_after=self._submission_retry_head(node,result)
                if packet is not None and self._mine_wait=='WAITING_FOR_CREATOR_SELECTION':
                    wait_after=getattr(node,'_tip',None)
            else:
                self._mine_wait=None
                result=self._pending_creator_window_wait(node,packet,record,pending,self._check_work)
                if result is not None:return result,wait_seconds,wait_after,False
                # The shared worker assigns its reviewed relay only at a
                # verified boundary. Other inbox entries cannot own this tick.
                if self._mine_shared_key!=key:self._schedule_inbox()
                drain_result=self._prepare_mining_drain(key,check=self._check_work,registry_proof=packet,
                    pending=pending)
                if drain_result and drain_result.get('state')=='WAIT_FOR_CERTIFIED_WORK_WINDOW':
                    self._mine_wait=drain_result['state']
                    return drain_result,wait_seconds,self._submission_retry_head(node,drain_result),False
                with self._drain_lock:
                    drain=self._drains.get(key)
                    draining=drain is not None
                    if draining and 'scoped_account' in drain:
                        if drain['state']=='APPROVED_ACCOUNT_QUEUE_COMPLETE':
                            self._mine_wait=drain['state']
                            return result,wait_seconds,wait_after,True
                        if drain['state'] in ('WAITING_FOR_PROTOCOL_OPERATION','PAUSED_SELECTED_REJECTION',
                                              'WORK_EXCEEDS_RESOURCE_BUDGET'):
                            self._mine_wait=drain['state']
                pending=self.producer.pending_broadcasts(key)
                if not pending and not draining and not produce_empty:wait_seconds=.1
                else:
                    if not pending and not draining:
                        self._check_work();self.producer.produce(key,[],check=self._check_work)
                        pending=self.producer.pending_broadcasts(key)
                    try:
                        result=self._submit_mined_prefix(key,pending,self._check_work,max_blocks,**({'search':search} if search is not None else {}))
                        if result is not None and result['state']=='MEMPOOL_REJECTED':
                            self._mine_wait='REJECTED_REQUIRES_REVIEW'
                            self._mine_error=result.get('mempool_reason') or 'GG_PROTOCOL_CORE_MEMPOOL_REJECTED'
                            return result,wait_seconds,wait_after,True
                        wait_after=self._submission_retry_head(node,result)
                    except ValueError as error:
                        code=self._code(error)
                        if (code=='GG_PROTOCOL_BROADCAST_WINDOW_EXPIRED_AFTER_CLAIM' and drain is not None
                                and any(i in drain.get('renewable_cores',()) for i,_ in pending)):
                            self._mine_wait='WAITING_FOR_CREATOR_SELECTION'
                            self._record_producer_progress('WAITING_FOR_SELECTION',{'state':self._mine_wait,'reason':code})
                            return result,wait_seconds,wait_after,False
                        if code not in ('GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED','GG_PROTOCOL_BROADCAST_REVIEW_REQUIRED'):raise
                        self._mine_wait='REVIEW_REQUIRED' if code=='GG_PROTOCOL_BROADCAST_REVIEW_REQUIRED' else 'WAITING_FOR_CREATOR_SELECTION'
                        self._record_producer_progress('WAITING_FOR_SELECTION', {'state':self._mine_wait,'reason':code})
                if not pending:
                    self._record_producer_progress('WAITING_FOR_ORIGINALS', drain_result)
        return result,wait_seconds,wait_after,False

    def _mine_loop(self,key,duration,produce_empty,max_blocks,*,search=None,deadline=None):
        self._mine_until=time.monotonic()+duration if deadline is None else deadline
        self._mine_wait=None
        node=self.node
        try:
            while not self._mine_cancel.is_set() and not self._cancel.is_set() and time.monotonic()<self._mine_until:
                result,delay,head,finished=self._mine_iteration(node,key,produce_empty,max_blocks,search)
                if finished or self._wait_mining_retry(node,result,delay,self._check_work,previous=head):return
        except (ValueError,OSError) as error:
            if not self._mine_cancel.is_set() and not self._cancel.is_set():self._mine_error=self._code(error)
        finally:
            self._mine_until=None;self._revision+=1
            self._record_producer_progress('STOPPED', {'reason':self._mine_error})

    def _mine_shared_creator(self,key,duration,produce_empty,max_blocks,*,search=None,relay_scope,scoped_drain,deadline=None):
        """Use one creator sequence for a reviewed wallet and relay document."""
        slot,_,binding,(entry,)=relay_scope
        node,_,producer,book,_,_,_=binding
        account=scoped_drain['scoped_account']
        deadline=time.monotonic()+duration if deadline is None else deadline
        self._mine_until=deadline
        active={'wallet':account,'relay':entry}
        switch=False
        relay_finished=False

        def check():
            self._check_inbox_mining(binding,deadline)

        def assign(source):
            if source=='wallet':
                self._drains[key]=scoped_drain
            else:
                drain=self._drains.get(key)
                if drain is not None and drain['profile']!=entry.name:self._drains.pop(key)
                self._schedule_inbox(reviewed=(key,(entry,)))
                if (self._drains.get(key) or {}).get('profile')!=entry.name:
                    raise ValueError('GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED')

        def boundary(packet,pending):
            nonlocal switch,relay_finished
            if packet is None or pending:return False
            drain=self._drains.get(key)
            source=active[turn]
            if drain is None or drain['profile']!=source.name:return False
            # A relay reservation may survive a stop before a core is signed.
            # The creator journal alone cannot establish that it is released.
            end=max((row['last']+1 for row in drain['issued'].values()),default=0)
            window=entry._body['window'] if turn=='relay' else None
            if window is not None:
                reserved=min(int(entry._body['end_nonce']),int(window['first_nonce'])+window['size']*window['count'])
                end=max(end,reserved)
            if not end:return False
            core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())}
            try:
                proof=payments._sender_witness(node,source,packet=core)
                check()
                if turn=='relay':entry.remember_account(proof)
                else:account.remember_account(proof,verifier=(node.binary,node._stamp))
                nonce=source._nonce(source._account)
                if nonce<end:return False
                issued=drain['issued']
                if window is not None:
                    issued=self._shared_relay_window_cores(key,entry,window,reserved,issued,check)
                for identifier,ranges in issued.items():
                    _,verified=node.selected_verification('block',identifier,packet=core)
                    summary=verified['financial_block']['summary']
                    count=ranges['last']-ranges['first']+1
                    if summary['transactions']!=count or summary['applied']!=count or summary['rejected']!=0:
                        raise ValueError('GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW')
                check()
            except (TimeoutError,OwnedCertificateReadDeferred):
                self._mine_wait='WAITING_FOR_ACCOUNT_PROOF'
                return True
            if window is not None:
                if nonce>=int(entry._body['end_nonce']):
                    relay_finished=entry.retire_if_consumed(proof,check=check)
                    if relay_finished:
                        self._drains.pop(key)
                        self._relayed_sources.pop(entry.name,None)
                else:entry.remember_window(None)
            drain['issued'].clear()
            switch=len(active)>1
            return switch or relay_finished

        try:
            with self._producer_work_scope(node,check):
                if book.entries.get(entry._body['document_hash']) is not entry or entry._body['paused_nonce'] is not None:
                    raise ValueError('GG_PROTOCOL_MINING_RELAY_SOURCE_CHANGED')
                reserved=entry._body['window'] is not None
                turn='relay' if reserved else 'wallet'
                pending=producer.pending_broadcasts(key)
                retained_wallet_ranges={}
                previous_end=None
                for index,(identifier,_) in enumerate(pending):
                    _,core=producer._verified_original(identifier,check=check)
                    original=core['body']['payments']
                    senders={row['body']['sender'] for row in original}
                    if index==0 and not reserved:turn='relay' if senders=={entry.public_address()} else 'wallet'
                    if senders!={active[turn].public_address()}:
                        raise ValueError('GG_PROTOCOL_SHARED_CREATOR_ORIGINAL_SCOPE')
                    if turn=='wallet':
                        first=int(original[0]['body']['nonce'])
                        end=first+len(original)
                        if (end>scoped_drain['nonce_limit'] or previous_end is not None and first!=previous_end
                                or any(int(row['body']['nonce'])!=first+offset for offset,row in enumerate(original))):
                            raise ValueError('GG_PROTOCOL_SHARED_CREATOR_ORIGINAL_SCOPE')
                        retained_wallet_ranges[identifier]={'first':first,'last':end-1}
                        previous_end=end
                # The first registry reconciliation can retire these local
                # core bytes. Keep their exact ranges for the certified check.
                scoped_drain['issued'].update(retained_wallet_ranges)
                assign(turn)
            self._mine_current_slot=slot
            while time.monotonic()<deadline and not self._mine_cancel.is_set() and not self._cancel.is_set():
                check()
                switch=False
                relay_finished=False
                if turn=='relay':
                    result,delay,head,finished=self._mine_inbox_iteration(key,binding,(entry,),check,
                        max_blocks=max_blocks,search=search,before_fill=boundary)
                else:
                    result,delay,head,finished=self._mine_iteration(node,key,produce_empty,max_blocks,search,
                        before_fill=boundary)
                finished=finished or relay_finished
                if switch or finished:
                    with self._producer_work_scope(node,check):
                        if finished:
                            consumed=(book.entries.get(entry._body['document_hash']) is not entry if turn=='relay'
                                else self._mine_wait=='APPROVED_ACCOUNT_QUEUE_COMPLETE')
                            if not consumed or producer.pending_broadcasts(key):return
                            del active[turn]
                            if not active:return
                        turn='wallet' if turn=='relay' else 'relay'
                        assign(turn)
                    continue
                if self._wait_mining_retry(node,result,delay,check,previous=head):return
        except (ValueError,OSError) as error:
            if not self._mine_cancel.is_set() and not self._cancel.is_set() and time.monotonic()<deadline:
                self._mine_error=self._code(error)
        finally:
            self._mine_current_slot=None
            self._mine_until=None;self._revision+=1
            self._record_producer_progress('STOPPED',{'reason':self._mine_error})

    def _shared_relay_window_cores(self,key,entry,window,end,issued,check):
        first=int(window['first_nonce']);size=window['size']
        ranges=[{'first':nonce,'last':min(nonce+size,end)-1} for nonce in range(first,end,size)]
        if sorted(issued.values(),key=lambda row:row['first'])==ranges:return issued
        # On resume the durable window may be older than the in-memory drain.
        # Recover its exact originals at the signed producer positions.
        start=int(entry._body['first_nonce']);floor=int(window['floor_sequence'])
        recovered={}
        for index,row in enumerate(ranges,1):
            match=self.owner._db.execute('SELECT identifier FROM protocol_cores WHERE producer=? AND sequence=?',
                (key,floor+index)).fetchone()
            if match is None:raise ValueError('GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW')
            identifier=match[0]
            _,original=self.producer._verified_original(identifier,check=check)
            if original['body']['payments']!=entry._payments.rows(row['first']-start,row['last']+1-start):
                raise ValueError('GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW')
            recovered[identifier]=row
        return recovered

    def _mine_slots(self,slots,duration,produce_empty,max_blocks,*,search=None,relay_scope=None,deadline=None):
        """Schedule explicitly selected creators in the same worker and budget."""
        deadline=time.monotonic()+duration if deadline is None else deadline
        self._mine_until=deadline
        node=self.node
        epoch=node._node
        active=dict(slots)
        ready=dict.fromkeys(active,time.monotonic())
        heads={}
        window_waits={}
        states={}

        def check_window():
            if self.node is not node or node._node is not epoch:raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            self._check_work()

        try:
            if relay_scope is not None:
                relay_slot,_,binding,entries=relay_scope
            else:
                with self._control:
                    policy=self._relay_policy or {}
                    relay_slot=policy.get('producer_slot') if policy.get('accept_accounts') else None
                    if relay_slot in active:
                        book=self._inbox
                        binding=(node,node._node,self.producer,book,self._relay,self._relay_session,self._codec_server)
                        self._check_inbox_mining(binding,deadline)
                        with book._lock:
                            entries=tuple(entry for entry in book.entries.values()
                                          if entry._body['producer_key']==active[relay_slot])
                        self._inbox_forwarded.update(entry._body['document_hash'] for entry in entries)
            while active and not self._mine_cancel.is_set() and not self._cancel.is_set():
                now=time.monotonic()
                if now>=deadline:return
                next_slot=min(ready,key=ready.get)
                delay=min(deadline,ready[next_slot])-now
                if delay>0:
                    head=heads.get(next_slot)
                    if head is not None:
                        if self._wait_mining_progress(node,head,delay):return
                        ready[next_slot]=time.monotonic()
                    elif self._mine_cancel.wait(min(.25,delay)):return
                    continue
                for slot,key in tuple(active.items()):
                    now=time.monotonic()
                    if ready[slot]>now:continue
                    check_window()
                    waiting=window_waits.pop(slot,None)
                    now=time.monotonic()
                    if waiting is not None and now<waiting[2]:
                        outcome,crossed,until=waiting
                        probe_timeout=min(.05,until-now)
                        delay=_PRODUCER_POLL_SECONDS
                        if 'wait_until_certificate_height' in outcome:
                            observation=payments._anchor_work_retry_status(node,outcome,probe_timeout)
                            if observation is False:delay=.05
                        else:
                            observation,crossed=payments._epoch_work_retry_status(
                                node,outcome,crossed,min(now+.05,until),check_window,probe_seconds=probe_timeout)
                        check_window()
                        if observation is not True:
                            if observation is False:window_waits[slot]=(outcome,crossed,until)
                            ready[slot]=min(until,time.monotonic()+delay)
                            continue
                    self._mine_current_slot=slot
                    self._mine_error=''
                    label=str(slot)
                    self._mine_wait=states.get(label,{}).get('state')
                    try:
                        if slot==relay_slot:
                            def check_relay():
                                self._check_inbox_mining(binding,deadline)
                            result,delay,head,finished=self._mine_inbox_iteration(key,binding,entries,check_relay,
                                                                                 max_blocks=max_blocks,search=search)
                        else:
                            result,delay,head,finished=self._mine_iteration(node,key,produce_empty,max_blocks,search)
                    except (ValueError,TimeoutError) as error:
                        reason=self._code(error)
                        relay_failed=slot==relay_slot and (
                            reason in ('GG_PROTOCOL_INBOX_FORWARD_STOPPED','GG_PROTOCOL_RELAY_TARGET_STOPPED')
                            or relay_scope is not None and (isinstance(error,TimeoutError) or reason=='GG_PROTOCOL_CODEC_EPOCH_CHANGED'))
                        if reason not in ('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED',
                                          'GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED',
                                          'GG_PROTOCOL_PRODUCER_NOT_REGISTERED') and not relay_failed:
                            raise
                        self._mine_wait='REVIEW_REQUIRED';self._mine_error=reason
                        finished=True
                    states[label]={'state':self._mine_wait,'reason':self._mine_error}
                    self._mine_slot_states=dict(states)
                    if finished:
                        self._record_producer_progress('STOPPED',{'reason':self._mine_error})
                        del active[slot],ready[slot]
                        heads.pop(slot,None)
                    else:
                        # Keep waits specific to this slot. The next tick still
                        # obtains the normal independently verified work state.
                        state=(result or {}).get('state')
                        boundary=(result or {}).get('next_epoch_start_ns')
                        if state=='WORK_EXHAUSTED':delay=0
                        elif state=='WAITING_FOR_RESOURCE_BUDGET':delay=min(delay,result.get('retry_after_seconds',delay))
                        elif state=='WAIT_FOR_CERTIFIED_WORK_WINDOW' and 'wait_until_certificate_height' in result:
                            window_waits[slot]=(result,None,deadline)
                            delay=min(delay,.05)
                            head=None
                        elif state=='WAIT_FOR_CERTIFIED_WORK_WINDOW' and type(boundary) is int:
                            if result['reason']!='CERTIFIED_EPOCH_ADVANCE_PENDING':
                                delay=max(delay,(boundary-time.time_ns())/1e9)
                            if type(node) is OwnedProtocolNode and type(result.get('wait_after_certificate_height')) is int:
                                window_waits[slot]=(result,None,min(deadline,time.monotonic()+delay+4))
                            head=None
                        heads[slot]=head
                        ready[slot]=time.monotonic()+delay
                    self._mine_error=next((row['reason'] for row in states.values() if row['reason']), '')
        except (ValueError,OSError) as error:
            if not self._mine_cancel.is_set() and not self._cancel.is_set() and time.monotonic()<deadline:
                self._mine_error=self._code(error)
        finally:
            self._mine_current_slot=None
            self._mine_until=None;self._revision+=1
            self._record_producer_progress('STOPPED',{'reason':self._mine_error})

    def _wait_mining_progress(self,node,previous,seconds):
        """Wake for a new owned head, then reconcile with the normal proof."""
        epoch=getattr(node,'_node',None)
        ready=epoch.get('_ready') if type(epoch) is dict else None
        resources=(ready.get('resources') or {}) if ready else {}
        commit_ms=resources.get('commit_wait_ms') if ready and ready.get('process') is epoch.get('process') else None
        if previous is None or commit_ms not in (10,100):
            if self._mine_until is not None:seconds=min(seconds,max(0,self._mine_until-time.monotonic()))
            return self._mine_cancel.wait(seconds)
        interval=commit_ms/1000
        until=min(time.monotonic()+seconds,self._mine_until)
        while (remaining:=until-time.monotonic())>0:
            if self._mine_cancel.wait(min(interval,remaining)) or self._cancel.is_set():
                return True
            remaining=until-time.monotonic()
            if remaining<=0:return False
            if self.node is not node or node._node is not epoch:return True
            # Status only schedules the next read. In particular, a new
            # height does not resolve, replace or release an attempted core.
            head=work_retry_head(node._work_head_observation(min(interval,remaining)))
            if head is not None and head[0]>previous[0]:return False
        return False

    def _creator_payment_claim(self,key,identifiers,check,*,recovery=None,reuse_account_tree=False,
                               wait_on_account_timeout=False):
        """Preflight the protected sources and claim only the actual wire prefix."""
        node,producer=self._node(),self.producer
        accounts={account.public_address():account for account in self.accounts.values()}
        drain=self._drains.get(key) or {}
        scoped_account=drain.get('scoped_account')
        entry=self._relayed_sources.get(drain.get('profile'))
        sources={}
        counts_by_core={}
        for identifier in identifiers:
            check()
            _,core=producer._verified_original(identifier,check=check)
            body=core['body']
            if body['producer_key']!=key:raise ValueError('GG_PROTOCOL_PRODUCER_KEY')
            rows=body['payments']
            if scoped_account is not None and not rows:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE')
            # A durable receiver window is the independent authority for an
            # already handed-off document. Raw retained cores have no such authority.
            if type(entry) is inbox.InboxEntry and identifier in drain.get('issued',{}):
                issued=drain['issued'][identifier];origin=int(entry._body['first_nonce'])
                start,end=issued['first']-origin,issued['last']+1-origin
                if not 0<=start<end<=len(entry._payments) or rows!=entry._payments.rows(start,end):
                    raise ValueError('GG_PROTOCOL_INBOX_SIGNING_WINDOW_CONFLICT')
                rows=[]
            counts={}
            for row in rows:
                source=accounts.get(row['body']['sender'])
                if scoped_account is not None and (source is not scoped_account
                        or int(row['body']['nonce'])>=drain['nonce_limit']):
                    raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE')
                if source is None or self.accounts.get(source.name) is not source:
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
                sources.setdefault(source,[]).append(row)
                counts[source]=counts.get(source,0)+1
            counts_by_core[identifier]=counts

        if recovery is not None and (len(sources)!=1 or recovery[0] not in sources):
            raise ValueError('GG_ACCOUNT_PAYMENT_RECOVERY_SOURCE_CHANGED')
        claim_options={'recovery_digest':recovery[1]} if recovery is not None else {}
        prepared={}
        for account,rows in sources.items():
            if account._tip is None or account._tip!=getattr(node,'_tip',None):
                # This worker owns the node and account locks. A new verified
                # header can bind the very same member leaf without a new GET
                # or a change to the wallet's persisted certificate floor.
                same_tree=(reuse_account_tree and recovery is None and type(account) is AccountProfile
                    and type(node) is OwnedProtocolNode and node._node is not None
                    and getattr(node,'_verified_native_epoch',None) is node._node
                    and not node._fault and node.process_ready() and node._packet is not None
                    and account._matches_certified_account_tree(node._packet))
                if not same_tree:
                    try:proof=payments._sender_witness(node,account)
                    except TimeoutError as error:
                        if not wait_on_account_timeout:raise
                        raise OwnedCertificateReadDeferred('ACCOUNT_PROOF_READ_TIMEOUT') from error
                    account.remember_account(proof,verifier=(node.binary,node._stamp))
            prepared[account]=account._prepare_creator_payment_prefix(key,rows,**claim_options)

        def claim(selected):
            check()
            if self.node is not node or self.producer is not producer or not selected or selected!=identifiers[:len(selected)]:
                raise ValueError('GG_PROTOCOL_DRAIN_PENDING_CHANGED')
            counts={}
            for identifier in selected:
                for account,count in counts_by_core[identifier].items():
                    if self.accounts.get(account.name) is not account:
                        raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
                    counts[account]=counts.get(account,0)+count
            for account,count in counts.items():
                if (account is scoped_account and all(identifier in drain.get('renewable_cores',()) for identifier in selected)):
                    cores=tuple((identifier,counts_by_core[identifier][account]) for identifier in selected)
                    prepared[account](count,renewable_cores=cores)
                else:prepared[account](count)
        return claim

    def _submit_mined_prefix(self,key,pending,check,max_blocks=wire.MAX_OWN_PIPELINE,*,search=None,recovery=None):
        """Offer only the verified contiguous work ready in this iteration."""
        from backend.gg_opencl_sha256 import GpuNonceSearch

        producer=self.producer
        budget=getattr(self.node,'work_budget',None)
        # The GPU worker paces each batch independently, including across jobs.
        # Apply the CPU share to the CPU-only search quantum. The configured
        # prefix limit and the submission byte budget bound the ready work.
        attempts=65536 if search is not None or budget is None else budget.scale(65536)
        ready=0
        prefix_wire_bytes=0
        deferred_work=None
        with producer.verified_work_scope(reuse_existing=True,observe_submission=self._record_producer_progress):
            prefix=pending[:max_blocks]
            if not prefix or any(state!='UNSENT' for _,state in prefix):return None
            drain=self._drains.get(key)
            if drain is not None and 'scoped_account' in drain:
                # Only the authenticated contiguous prefix assigned by this
                # drain can enter proof work. A foreign suffix stays queued.
                end=next((index for index,(identifier,_) in enumerate(prefix)
                    if identifier not in drain['issued']),len(prefix))
                if end==0:raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE')
                prefix=prefix[:end]
            candidate=tuple(identifier for identifier,_ in prefix)
            claim_options={'recovery':recovery} if recovery is not None else {'reuse_account_tree':True}
            claim_options['wait_on_account_timeout']=True
            # Check the head before mining. A closed work window should not
            # entail a full account preflight for every subsequent core.
            try:
                with self._time_producer_phase('ACCOUNT_CLAIM_CHECK'):
                    claim=self._creator_payment_claim(key,candidate[:1],check,**claim_options)
            except OwnedCertificateReadDeferred as error:
                return self._creator_proof_read_wait(check,error)
            options={'search':search} if search is not None else {}
            for identifier,_ in prefix:
                check()
                self._record_producer_progress('PREPARING_WORK')
                if prefix_wire_bytes:options['prefix_wire_bytes']=prefix_wire_bytes
                started=monotonic_ns()
                work=None
                try:
                    # Release the node and account locks before budget
                    # cooldowns. Existing solved work can still join the prefix.
                    pacing={'defer_compute_wait':True} if recovery is None and isinstance(search,GpuNonceSearch) else {}
                    work=producer.mine(identifier,attempts=attempts,check=check,**options,**pacing)
                    check()
                except (OwnedCertificateReadDeferred,OwnedCertificateReadTimeout) as error:
                    # Only this core's read deferred. The ordinary checks
                    # below can still offer the exact ready prefix before it.
                    work=self._creator_proof_read_wait(check,error)
                finally:
                    observation=work if isinstance(work,dict) else {'state':'INTERRUPTED'}
                    self._record_producer_progress('WORK_RESULT',{
                        **observation,'ready_prefix_blocks':ready,'elapsed_ns':monotonic_ns()-started})
                if work['state']!='DURABLE_NETWORK_WORK':
                    if work['state'] in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','WAITING_FOR_RESOURCE_BUDGET'):
                        self._mine_wait=work['state'];deferred_work=work
                    break
                ready+=1
                if budget is not None:prefix_wire_bytes+=work.get('encoded_wire_bytes',0)
            if not ready:
                if (search is not None and recovery is None and work['state']=='WORK_EXHAUSTED'
                        and work.get('nonce_space_exhausted') is False):
                    return work
                return deferred_work
            if producer.pending_broadcasts(key)!=pending:return None
            if ready>1:
                try:
                    with self._time_producer_phase('ACCOUNT_CLAIM_CHECK'):
                        claim=self._creator_payment_claim(key,candidate[:ready],check,**claim_options)
                except OwnedCertificateReadDeferred as error:
                    return self._creator_proof_read_wait(check,error)
            limit={'max_blocks':ready} if ready<len(pending) else {}
            try:
                self._record_producer_progress('CHECKING_SUBMISSION',{'ready_prefix_blocks':ready})
                result=producer.submit_pending(key,check=check,claim_creator_payments=claim,**limit)
            except (OwnedCertificateReadDeferred,OwnedCertificateReadTimeout) as error:
                # A fresh proof can fail within submission. Only the exact
                # original UNSENT queue may return to the worker's read loop.
                if producer.pending_broadcasts(key)!=pending:raise
                return self._creator_proof_read_wait(check,error)
            except (BroadcastResponseTimeout,BroadcastResponseLost) as error:
                # No response establishes neither admission nor rejection.
                # The next tick can only observe the already consumed attempt.
                self._mine_wait='WAITING_FOR_CREATOR_SELECTION'
                result={'state':'BROADCAST_OUTCOME_UNKNOWN','reason':error.reason,'blocks':error.blocks,
                        'SDK_selected':False,'payments_executed_asserted':False}
        self._mine_last_submission=deepcopy(result)
        self._record_producer_progress('SUBMISSION_RESULT',{**result,'ready_prefix_blocks':ready})
        if result['state'] in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST',
                'WAITING_FOR_RESOURCE_BUDGET','WORK_EXCEEDS_RESOURCE_BUDGET'):
            self._mine_wait=result['state']
        return result

    def _wait_mining_retry(self,node,result,seconds,check,*,previous=None):
        if result and result.get('state')=='WORK_EXHAUSTED':
            # The GPU/hybrid worker already paces across calls. Only a search
            # that advanced an original's cursor takes this path.
            return self._mine_cancel.is_set() or self._cancel.is_set()
        if result and result.get('state')=='WAITING_FOR_RESOURCE_BUDGET':
            seconds=min(seconds,result.get('retry_after_seconds',seconds))
        if not result or result.get('state')!='WAIT_FOR_CERTIFIED_WORK_WINDOW':
            return self._wait_mining_progress(node,previous,seconds)
        boundary=result.get('next_epoch_start_ns')
        if type(boundary) is not int:
            return self._wait_mining_progress(node,previous,seconds)
        deadline=self._mine_until
        epoch=node._node

        def finished():
            return (self._mine_cancel.is_set() or self._cancel.is_set() or time.monotonic()>=deadline
                    or self.node is not node or node._node is not epoch)

        if result['reason']!='CERTIFIED_EPOCH_ADVANCE_PENDING' and 'wait_until_certificate_height' not in result:
            delay=min((boundary-time.time_ns())/1e9,deadline-time.monotonic())
            if delay>0 and self._mine_cancel.wait(delay):return True
        if finished():return True

        def check_wait():
            if finished():raise ValueError('GG_PROTOCOL_WORK_STOPPED')
            check()

        # Use the owned head only to schedule the next independently
        # verified iteration. The caller has released its work reservations.
        try:
            payments._await_work_retry(node,result,self._mine_cancel,deadline,check_wait,poll_seconds=seconds)
        except ValueError:
            if not finished():raise
        return finished()

    def _retire_completed_drain(self,key,profile,number):
        """Reconcile a conflicting queue against certified progress before admitting new work."""
        with self._drain_lock:
            prior=self._drains.get(key)
            if prior is None or 'scoped_account' in prior or (prior['profile']==profile and str(prior.get('batch_number'))==str(number)):
                return
            receiver=self._relayed_sources.get(prior['profile'])
            if receiver is None and ('batch_number' not in prior or len(prior['issued'])!=1):
                return
        node=self._node();producer=self.producer;owner=self.owner;epoch=node._node
        deadline=time.monotonic()+15
        def check():
            if (self._cancel.is_set() or self.node is not node or node._node is not epoch
                    or self.producer is not producer or self.owner is not owner or time.monotonic()>=deadline):
                raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            node._check_start()

        with self._producer_work_scope(node,check,cancel=self._cancel):
            if self._drains.get(key) is not prior:return
            if receiver is not None:
                book=self._inbox
                if (book is not receiver.book or self._relayed_sources.get(prior['profile']) is not receiver
                        or book.entries.get(receiver._body['document_hash']) is not receiver
                        or receiver._body['producer_key']!=key):
                    return
                proof=payments._sender_witness(node,receiver)
                if receiver.retire_if_consumed(proof,check=check):
                    self._drains.pop(key)
                    self._relayed_sources.pop(prior['profile'])
                return
            account=self.accounts.get(prior['profile'])
            if account is None:return
            identifier,nonces=next(iter(prior['issued'].items()))
            packet=node.certified_state()
            proof=payments._sender_witness(node,account,packet=packet)
            observed,_=account._verify_account(proof,verifier=(node.binary,node._stamp))
            if account._nonce(observed)<=nonces['last']:return
            node.selected_proof('block',identifier,packet=packet)
            selection=node.selected_proof('registry',{'namespace':'producers','key':key},packet=packet)
            producer.reconcile(key,packet=selection,check=check)
            if identifier in dict(producer.pending_broadcasts(key)):return
            check();self._drains.pop(key)

    def _prepare_mining_drain(self, key, *, check, registry_proof=None, pending=None):
        # The worker already holds the drain reservation. Avoid recording
        # phases for polls with no account work.
        drain = self._drains.get(key)
        if drain is None:
            return self._fill_drain(key, check=check)
        node = self.node
        if (pending == () and registry_proof is not None and type(node) is OwnedProtocolNode
                and getattr(node, 'work_budget', None) is not None and 'scoped_account' in drain
                and self.accounts.get(drain['profile']) is drain['scoped_account']
                and not drain['issued'] and 'rejected_nonce' not in drain
                and drain['state'] != 'APPROVED_ACCOUNT_QUEUE_COMPLETE'):
            # There is no signed or issued core to reconcile. If even the
            # fixed part of the staging window is closed, wait before asking
            # for a sender proof. _fill_drain still checks the actual bytes.
            check()
            period = int(node.anchor['genesis']['protocol']['economics']['epoch_seconds'])
            reserve = submission_claim_reserve_ns(period) + int(_PRODUCER_POLL_SECONDS * 1e9)
            window = assess_work_window(registry_proof, node.anchor, now_ns=time.time_ns(), submission=True,
                claim_reserve_ns=reserve)
            if not window['ready']:
                result = _window_wait(window)
                drain['state'] = result['state']
                self._record_producer_progress('DRAIN_RESULT', result)
                return result
        self._mark_mining_startup(self.node, 'preparing_originals')
        self._record_producer_progress('PREPARING_ORIGINALS')
        result = self._fill_drain(key, check=check, registry_proof=registry_proof, wait_on_proof_read=True)
        if result['state']=='WAIT_FOR_CERTIFIED_WORK_WINDOW':
            self._record_producer_progress('DRAIN_RESULT',result)
        else:
            self._record_producer_progress('DRAIN_RESULT', {
                'state': result['state'], 'blocks': len(result.get('cores', ())),
            })
        return result

    @staticmethod
    def _budgeted_core_sizes(encoded_lengths,block_size,staging_limit,core_limit,check):
        sizes=[];staged_bytes=0;core_bytes=0;core_length=0
        envelope_bytes=_CORE_ENVELOPE_RESERVE
        for index,length in enumerate(encoded_lengths):
            if index%256==0:check()
            payment_bytes=4*((length+3)//3)
            if envelope_bytes+payment_bytes>core_limit:break
            if core_length and (core_length==block_size or core_bytes+payment_bytes>core_limit):
                sizes.append(core_length)
                core_bytes=core_length=0
                if len(sizes)==wire.MAX_OWN_PIPELINE:break
            charge=payment_bytes if core_length else envelope_bytes+payment_bytes
            if staged_bytes+charge>staging_limit:break
            staged_bytes+=charge;core_bytes+=charge;core_length+=1
        if core_length:sizes.append(core_length)
        return tuple(sizes)

    @staticmethod
    def _defer_drain_proof_read(drain,check,error,timeout_reason):
        check()
        drain['state']='WAIT_FOR_CERTIFIED_WORK_WINDOW'
        reason=error.reason if isinstance(error,OwnedCertificateReadDeferred) else timeout_reason
        return {'state':drain['state'],'reason':reason,'payments_executed_asserted':False}

    def _fill_drain(self,key,*,check=None,exact_input=None,registry_proof=None,wait_on_proof_read=False):
        """Fill one bounded creator window from durable account originals.

        More than eight blocks drain over subsequent certified selections.
        A selected rejection pauses the queue for an explicit retry/cancel;
        it never causes automatic replacement signatures or invented success.
        """
        check=self._check_work if check is None else check
        check()
        with self._drain_lock:
            drain=self._drains.get(key)
            if drain is None:return {'state':'NO_ACCOUNT_DRAIN'}
            account=self.accounts.get(drain['profile']) or self._relayed_sources.get(drain['profile']);node=self._node()
            if account is None:raise ValueError('GG_PROTOCOL_DRAIN_SOURCE_MISSING')
            if 'scoped_account' in drain and account is not drain['scoped_account']:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REQUIRED')
            authenticated=None
            inspecting_issued=False
            with account._lock:
                core=None
                packet=None
                if (registry_proof is not None and type(node) is OwnedProtocolNode
                        and getattr(node,'_verified_native_epoch',None) is node._node and not node._fault
                        and node._tip is not None
                        and (account._tip is None or node._tip[0]>=account._tip[0])):
                    fields=protocol.BASE|({'committee_transitions'} if 'committee_transitions' in registry_proof else set())
                    basis={name:registry_proof[name] for name in fields}
                    # Inbox scheduling can advance the tip after reconciliation.
                    if basis==node._packet:core=basis
                reuse_account=(core is not None and type(account) is AccountProfile
                    and drain.get('scoped_account') is account and not drain['issued']
                    and 'batch_number' not in drain and node._node is not None and node.process_ready()
                    and account._matches_certified_account_tree(core))
                if not reuse_account:
                    try:
                        packet=payments._sender_witness(node,account,packet=core)
                    except (TimeoutError,OwnedCertificateReadDeferred) as error:
                        if not wait_on_proof_read:raise
                        # The read has not reserved a window or signed a core.
                        # The finite worker can release its locks and read again.
                        return self._defer_drain_proof_read(drain,check,error,'ACCOUNT_PROOF_READ_TIMEOUT')
                if 'batch_number' in drain:
                    account.remember_account(packet,verifier=(node.binary,node._stamp))
                    nonce=account._nonce(account._account)
                    exact=account.original(drain['batch_number'])
                    digest=hashlib.sha256(exact).hexdigest()
                    if digest!=drain['batch_sha256'] or exact_input is not None and exact_input[0]!=digest:
                        raise ValueError('GG_PROTOCOL_DRAIN_ORIGINAL_CHANGED')
                    authenticated=(wire.decode_payment_document(exact,node.anchor,authenticated=True)
                        if exact_input is None else exact_input[1])
                    first=int(authenticated.rows(0,1)[0]['body']['nonce'])
                    last=int(authenticated.rows(len(authenticated)-1)[0]['body']['nonce'])
                    if nonce>last:
                        self._drains.pop(key,None)
                        return {'state':'NONCES_CONSUMED_RECEIPTS_STILL_REQUIRED','payments_executed_asserted':False}
                    if nonce<first:
                        drain['state']='WAITING_FOR_PRIOR_NONCES';return {'state':drain['state'],'payments_executed_asserted':False}
                    # The sealed account journal records the contiguous nonce
                    # range of this original. Keep only its unconsumed suffix.
                    offset=nonce-first
                    if offset:
                        authenticated=authenticated.suffix(offset)
                    values=authenticated
                elif exact_input is not None:
                    raise ValueError('GG_PROTOCOL_DRAIN_ORIGINAL_CHANGED')
                elif isinstance(account,AccountProfile):
                    inspecting_issued=bool(drain['issued'])
                    nonce_limit=drain.get('nonce_limit')
                    if inspecting_issued:
                        # Resolve the nonce of the already staged core before
                        # loading the rest of the signed payment document.
                        account.remember_account(packet,verifier=(node.binary,node._stamp))
                        verified_account_record = account._record_hash
                    else:
                        options={'nonce_limit':nonce_limit} if nonce_limit is not None else {}
                        if reuse_account:
                            # The current SDK certificate commits the same
                            # account membership. No new durable floor is needed.
                            account._check_payment_creator(key)
                            authenticated=account._pending_payments(authenticated=True,creator=key,**options)
                        else:
                            authenticated=account.pending(packet,verifier=(node.binary,node._stamp),authenticated=True,creator=key,**options)
                    nonce=account._nonce(account._account)
                    if nonce_limit is not None and nonce>=nonce_limit:
                        drain.update(state='APPROVED_ACCOUNT_QUEUE_COMPLETE',remaining_originals=0)
                        return {'state':drain['state'],'payments_executed_asserted':False}
                    values=authenticated
                else:
                    authenticated=account.pending(packet)
                    nonce=account._nonce(account._account)
                    values=authenticated
            if values is not None and type(account) is inbox.InboxEntry:
                self._recover_inbox_window(account,drain,nonce,check=check)
            if drain.get('rejected_nonce')==nonce:return {'state':'PAUSED_SELECTED_REJECTION','payments_executed_asserted':False}
            for identifier,row in list(drain['issued'].items()):
                if nonce>row['last']:
                    del drain['issued'][identifier]
                    if 'renewable_cores' in drain:drain['renewable_cores'].discard(identifier)
                    continue
                if not row['first']<=nonce<=row['last']:continue
                with self.owner._lock:
                    stored=self.owner._db.execute('SELECT core IS NULL,sequence FROM protocol_cores WHERE identifier=?',(identifier,)).fetchone()
                if stored is None:raise ValueError('GG_PROTOCOL_DRAIN_ISSUED_CORE_MISSING')
                if not stored[0]:
                    # A later reconcile may retire this row before the next
                    # query. That cannot authorize a NEW core for these exact
                    # still-unconsumed original nonces. Keep this exact core;
                    # after its first attempt only certified selection is read.
                    drain['state']='WAITING_FOR_CREATOR_SELECTION';return {'state':drain['state']}
                else:
                    # Local retirement can be newer than the account proof.
                    # Query both creator selection and receipt at its exact
                    # verified certificate, without combining selected payloads.
                    core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())}
                    try:
                        creator=node.selected_proof('registry',{'namespace':'producers','key':key},packet=core)
                        selected=_registry(creator,node.anchor,key,binary=node.binary,stamp=node._stamp)
                        if int(selected['sequence'])<stored[1]:
                            drain['state']='WAITING_FOR_ACCOUNT_PROOF';return {'state':drain['state']}
                        receipt=node.selected_proof('receipt',{'block':identifier,'index':nonce-row['first']},packet=core)['financial_receipt']
                    except (TimeoutError,OwnedCertificateReadDeferred) as error:
                        if not wait_on_proof_read:raise
                        return self._defer_drain_proof_read(drain,check,error,'RECEIPT_PROOF_READ_TIMEOUT')
                    outcome=receipt['receipt']['leaf']['outcome']
                    if outcome!='APPLIED':
                        drain.update(state='PAUSED_SELECTED_REJECTION',rejected_nonce=nonce,outcome=outcome)
                        if type(account) is inbox.InboxEntry:account.pause(nonce);self._drains.pop(key,None)
                        return {'state':drain['state'],'outcome':outcome,'payments_executed_asserted':False}
                    drain['state']='WAITING_FOR_ACCOUNT_PROOF';return {'state':drain['state']}
            if inspecting_issued:
                # Reuse the proof checked for this iteration only while its
                # protected account record still matches. No stale nonce may
                # be used if another wallet operation advanced the record.
                with account._lock:
                    check()
                    account._check()
                    if account._record_hash != verified_account_record:
                        drain['state'] = 'WAITING_FOR_ACCOUNT_PROOF'
                        return {'state': drain['state'], 'payments_executed_asserted': False}
                    account._check_payment_creator(key)
                    authenticated = account._pending_payments(authenticated=True, creator=key, nonce_limit=nonce_limit)
                values=authenticated
            if values is None:
                if nonce>=int(account.snapshot()['next_signing_nonce']):
                    self._drains.pop(key,None);self._relayed_sources.pop(drain['profile'],None)
                    return {'state':'NONCES_CONSUMED_RECEIPTS_STILL_REQUIRED','payments_executed_asserted':False}
                drain['state']='WAITING_FOR_PROTOCOL_OPERATION';return {'state':drain['state']}
            if 'nonce_limit' in drain and len(values)>drain['nonce_limit']-nonce:
                authenticated=values=authenticated.segment(0,drain['nonce_limit']-nonce)
            inbox_entry=type(account) is inbox.InboxEntry
            saved_window=account._body['window'] if inbox_entry else None
            block_size=saved_window['size'] if saved_window is not None else drain['size']
            remaining=len(values)
            window_count=min(remaining,wire.MAX_OWN_PIPELINE*block_size)
            if saved_window is not None:
                first=int(saved_window['first_nonce'])
                if nonce<first or (nonce-first)%block_size:
                    drain['state']='WAITING_FOR_ACCOUNT_PROOF';return {'state':drain['state']}
                window_count=min(window_count,first+saved_window['count']*block_size-nonce)
            new_inbox_window=None
            # Existing empty/other-account cores finish first; the creator
            # sequence remains immutable and cannot be overwritten by a queue.
            pending_query='SELECT identifier FROM protocol_cores INDEXED BY protocol_active WHERE producer=? AND core IS NOT NULL ORDER BY sequence LIMIT 8'
            with self.owner._lock:
                pending=list(self.owner._db.execute(pending_query,(key,)))
                matched=[]
                position=0
                for identifier, in pending:
                    _,core=self.producer._verified_original(identifier,check=check)
                    original=core['body']['payments']
                    size=block_size if 'batch_number' in drain or inbox_entry else len(original)
                    end=min(position+size,window_count)
                    desired=authenticated.rows(position,end) if authenticated is not None else values[position:end]
                    if not desired or original!=desired:break
                    matched.append((identifier,{'first':int(desired[0]['body']['nonce']),'last':int(desired[-1]['body']['nonce'])}))
                    position+=len(original)
                if pending and not matched:
                    drain['state']='WAITING_FOR_EXISTING_CREATOR_CORES';return {'state':drain['state']}
            work_budget=getattr(node,'work_budget',None)
            staging=work_budget.staging_limit() if work_budget is not None else None
            core_sizes=None
            shared=getattr(self,'_mine_shared_key',None)==key and not pending and saved_window is None
            if shared:window_count=min(window_count,block_size)
            if work_budget is not None and not pending and 'batch_number' not in drain and saved_window is None:
                # Bound only newly made blocks. An existing signed block, a
                # durable inbox window and a one-shot original stay intact.
                limit=wire.work_submission_staging_bytes(wire.MAX_PIPELINE_RAW)
                if staging is not None:limit=min(staging,limit)
                period=int(node.anchor['genesis']['protocol']['economics']['epoch_seconds'])
                rate=work_budget.submission_transport_rate()
                claim_reserve=submission_claim_reserve_ns(period)
                core_limit=submission_wire_limit(period,rate,claim_reserve_ns=claim_reserve)
                lengths=(authenticated.encoded_lengths() if authenticated is not None
                    else (len(pack(payment)) for payment in values[:window_count]))
                timing_certificate=registry_proof
                if timing_certificate is None and block_size>1 and type(node) is OwnedProtocolNode:
                    # Reading the sender witness on an owned node normally
                    # leaves an independently verified certificate for this
                    # process. Multi-payment queues can size against it.
                    epoch=getattr(node,'_node',None)
                    if (epoch is not None and getattr(node,'_verified_native_epoch',None) is epoch
                            and not getattr(node,'_fault','')):
                        timing_certificate=node._packet
                if timing_certificate is not None:
                    # Leave one poll interval for local staging; the miner
                    # still checks the actual time and envelope independently.
                    first_length=next(authenticated.encoded_lengths()) if authenticated is not None else len(pack(values[0]))
                    minimum=_CORE_ENVELOPE_RESERVE+4*((first_length+3)//3)
                    if minimum<=min(limit,core_limit):
                        staging_reserve=claim_reserve+int(_PRODUCER_POLL_SECONDS*1e9)
                        live_window=assess_work_window(timing_certificate,node.anchor,now_ns=time.time_ns(),submission=True,
                            submission_transport_ns=submission_wire_time_ns(minimum,rate),claim_reserve_ns=staging_reserve)
                        if not live_window['ready']:
                            # A full epoch is not a usable window. A durable core
                            # sized now could exceed the next certified opening
                            # and block every payment behind it.
                            drain['state']='WAIT_FOR_CERTIFIED_WORK_WINDOW'
                            return _window_wait(live_window)
                        core_limit=submission_wire_limit(period,rate,claim_reserve_ns=staging_reserve,
                            epoch_headroom_ns=live_window['epoch_headroom_ns'])
                        limit=min(limit,core_limit)
                    # Keep the whole staging budget available. A smaller
                    # first core need not wait for credit for the whole burst.
                    measured_limit=work_budget.measured_core_limit()
                    if measured_limit is not None:core_limit=min(core_limit,measured_limit)
                core_sizes=self._budgeted_core_sizes(islice(lengths,window_count),block_size,limit,core_limit,check)
                if not core_sizes:
                    drain['state']='WORK_EXCEEDS_RESOURCE_BUDGET';return {'state':drain['state'],'payments_executed_asserted':False}
                if shared:core_sizes=core_sizes[:1]
                if inbox_entry:
                    # An inbox window records uniform nonce ranges. When the
                    # whole uniform plan cannot fit, reserve only its first
                    # fitted core. Later certified nonces can size a new window.
                    if sum(core_sizes)<window_count or any(size!=block_size for size in core_sizes[:-1]):
                        block_size=window_count=core_sizes[0]
                    core_sizes=None
                else:window_count=sum(core_sizes)
            with self.owner._lock:
                if inbox_entry and (account._body['window']!=saved_window or
                        not pending and self.owner._db.execute(pending_query,(key,)).fetchone() is not None):
                    drain['state']='WAITING_FOR_EXISTING_CREATOR_CORES';return {'state':drain['state']}
                if inbox_entry and saved_window is None:
                    if matched:
                        floor=self.owner._db.execute('SELECT sequence-1 FROM protocol_cores WHERE identifier=?',(matched[0][0],)).fetchone()[0]
                        count=len(matched)
                    else:floor=self.owner._db.execute('SELECT COALESCE(max(sequence),0) FROM protocol_cores WHERE producer=?',(key,)).fetchone()[0]
                    if not matched:count=(window_count+block_size-1)//block_size
                    account.remember_window({'floor_sequence':str(floor),'first_nonce':str(nonce),'count':count,'size':block_size})
                    new_inbox_window=account._body['window']
                if matched:
                    # A cold/explicitly retried drain may not yet have an
                    # issued map. Retain even a prefix followed by an empty or
                    # other-account core; it is already signed and must never
                    # be reissued after a later retirement/account-proof race.
                    drain['issued'].update(matched)
                    drain['state']='WAITING_FOR_EXISTING_CREATOR_CORES' if len(matched)<len(pending) else 'WAITING_FOR_CREATOR_SELECTION'
                    return {'state':drain['state']}
                if authenticated is None:work=values[:window_count]
                else:work=authenticated if len(authenticated)==window_count else authenticated.segment(0,window_count)
                with work_budget.working() if work_budget is not None else nullcontext():
                    partition={'core_sizes':core_sizes} if core_sizes is not None else {}
                    rows=self.producer.produce_batch(key,work,block_size,check=check,**partition)
                if new_inbox_window is not None:
                    floor=int(new_inbox_window['floor_sequence'])
                    count=new_inbox_window['count']
                    indexed=tuple(row[0] for row in self.owner._db.execute(
                        'SELECT identifier FROM protocol_cores WHERE producer=? AND sequence>? AND sequence<=? ORDER BY sequence',
                        (key,floor,floor+count)))
                    if len(indexed)!=count or indexed!=tuple(row['block'] for row in rows):
                        raise ValueError('GG_PROTOCOL_INBOX_SIGNING_WINDOW_CONFLICT')
            start=0
            for index,row in enumerate(rows):
                end=min(start+(core_sizes[index] if core_sizes is not None else block_size),window_count)
                if authenticated is not None:
                    first=authenticated.rows(start,start+1)[0];last=authenticated.rows(end-1,end)[0]
                else:first,last=values[start],values[end-1]
                drain['issued'][row['block']]={'first':int(first['body']['nonce']),'last':int(last['body']['nonce'])}
                if 'scoped_account' in drain:drain.setdefault('renewable_cores',set()).add(row['block'])
                start=end
            if new_inbox_window is not None:
                # produce_batch authenticated the exact segments just written.
                # Cold or partially created windows still use full recovery.
                drain['window_loaded']=pack(new_inbox_window)
            drain['state']='DURABLE_SIGNED_CORE_WINDOW';drain['remaining_originals']=remaining
            return {'state':drain['state'],'cores':rows,'remaining_originals':remaining,'payments_executed_asserted':False}

    def _recover_inbox_window(self,entry,drain,nonce,*,check):
        window=entry._body['window']
        if window is None:return
        check()
        floor=int(window['floor_sequence']);start=int(window['first_nonce']);end=min(int(entry._body['end_nonce']),start+window['count']*window['size']);key=entry._body['producer_key']
        if nonce>=end:entry.remember_window(None);drain.pop('window_loaded',None);return
        marker=pack(window)
        if drain.get('window_loaded')==marker:return
        complete=True
        for offset in range(window['count']):
            with self.owner._lock:row=self.owner._db.execute('SELECT identifier,core IS NULL FROM protocol_cores WHERE producer=? AND sequence=?',(key,floor+offset+1)).fetchone()
            if row is None:complete=False;break
            first=start+offset*window['size'];last=min(end,first+window['size'])
            if row[1] and first<last<=nonce:
                # The signed account proof has already passed this retired
                # interval. No payment outcome follows from nonce advancement.
                continue
            _,original=self.producer._verified_original(row[0],check=check)
            payments=original['body']['payments']
            intended=entry._payments.rows(first-int(entry._body['first_nonce']),last-int(entry._body['first_nonce']))
            if (original['body']['producer_key']!=key or int(original['body']['sequence'])!=floor+offset+1
                    or payments!=intended):raise ValueError('GG_PROTOCOL_INBOX_SIGNING_WINDOW_CONFLICT')
            drain['issued'][row[0]]={'first':first,'last':last-1}
        # A crash can persist the window before all of its cores. An empty or
        # partial scan is never a durable negative lookup for later recovery.
        if complete:drain['window_loaded']=marker
        else:drain.pop('window_loaded',None)

    def _schedule_inbox(self,*,reviewed=None):
        book=self._inbox
        if book is None:return
        with book._lock:
            entries=tuple(book.entries.values()) if reviewed is None else reviewed[1]
        with self._drain_lock:
            for entry in sorted(entries,key=lambda value:int(value._body['received_at_ns'])):
                # The entry can finish while this scheduling snapshot waits
                # for drain ownership. Never resurrect it or an older book.
                with book._lock:
                    if self._inbox is not book or book.entries.get(entry._body['document_hash']) is not entry:continue
                key=entry._body['producer_key']
                if reviewed is not None and key!=reviewed[0]:continue
                scope=self._mine_relay_scope
                if scope is not None and key==scope[1] and entry not in scope[3]:continue
                if key in self._drains:continue
                if entry._body['paused_nonce'] is not None:
                    if reviewed is not None:continue
                    with entry._lock:
                        entry.remember_account(self._node().selected_proof('account',entry.public_address()))
                        if entry._nonce(entry._account)<=int(entry._body['paused_nonce']):continue
                        entry.pause(None)
                self._relayed_sources[entry.name]=entry
                self._drains[key]={'profile':entry.name,'size':5000,
                    'state':'DURABLE_RECEIVER_ORIGINALS','issued':{},'remaining_originals':None}

    def _start_inbox_forwarding(self):
        """One finite consumer per admitted document, shared with manual work.

        The watch only takes uncontended metadata locks. Expired/review-required
        active documents retain their started marker; a duplicate cannot renew
        their work window. Only durable terminal removal prunes that marker.
        """
        if self._cancel.is_set() or not self._control.acquire(blocking=False):return
        try:
            policy=self._relay_policy;book=self._inbox;node=self.node
            if (not policy or not policy.get('accept_accounts') or not policy.get('auto_forward',True)
                    or book is None or node is None
                    or self.producer is None or self._relay is None or self._relay_session is None
                    or self._codec_server is None
                    or self._mine_thread is not None and self._mine_thread.is_alive()):return
            if not book._lock.acquire(blocking=False):return
            try:
                # ProtocolInbox removes entries only after its terminal proof
                # is durable; a newly loaded book likewise excludes terminals.
                self._inbox_forwarded.intersection_update(book.entries)
                if not self.owner._lock.acquire(blocking=False):return
                try:key=self.owner.descriptor()['public_keys'][policy['producer_slot']+1]
                finally:self.owner._lock.release()
                eligible=tuple(entry for identifier,entry in book.entries.items()
                    if identifier not in self._inbox_forwarded and entry._body['producer_key']==key
                    and entry._body['paused_nonce'] is None)
                if not eligible or not self._drain_lock.acquire(blocking=False):return
                try:
                    drain=self._drains.get(key)
                    if drain is not None:
                        entry=next((entry for entry in eligible if entry.name==drain['profile']),None)
                        if entry is None:return
                    else:entry=min(eligible,key=lambda entry:int(entry._body['received_at_ns']))
                    entries=(entry,)
                    binding=(node,node._node,self.producer,book,self._relay,self._relay_session,self._codec_server)
                    self._codec_validate(binding[-1])
                    self._inbox_forwarded.update(entry._body['document_hash'] for entry in entries)
                    self._mine_cancel.clear();self._mine_error='';self._mine_wait=None
                    thread=threading.Thread(target=self._forward_inbox,args=(key,binding,entries,time.monotonic()+120),
                        name='GG-protocol-inbox-forwarding',daemon=True)
                    self._mine_slots_selected=(policy['producer_slot'],);self._mine_slot_states={}
                    self._mine_producer_slot=policy['producer_slot']
                    self._mine_thread=thread;self._inbox_forwarding_thread=thread
                    thread.start()
                finally:self._drain_lock.release()
            finally:book._lock.release()
        except (ValueError,OSError,RuntimeError) as error:
            if not self._cancel.is_set():self._mine_error=self._code(error)
        finally:self._control.release()

    def _check_inbox_mining(self,binding,deadline):
        node,epoch,producer,book,relay,session,codec=binding
        if (producer is None or book is None or relay is None or session is None or codec is None
                or self._cancel.is_set() or deadline is not None and (self._mine_cancel.is_set() or time.monotonic()>=deadline)
                or self.node is not node or node._node is not epoch or self.producer is not producer
                or self._inbox is not book or self._relay is not relay or self._relay_session is not session
                or self._codec_server is not codec):raise ValueError('GG_PROTOCOL_INBOX_FORWARD_STOPPED')
        self._codec_validate(codec);node._check_start()

    def _mine_inbox_iteration(self,key,binding,entries,check,*,max_blocks=wire.MAX_OWN_PIPELINE,search=None,before_fill=None):
        node,_,producer,book,_,session,_=binding
        check()
        wait_seconds=_PRODUCER_POLL_SECONDS
        wait_after=None
        result=None

        def active_names():
            with book._lock:
                return {entry.name for entry in entries
                        if book.entries.get(entry._body['document_hash']) is entry
                        and entry._body['paused_nonce'] is None}

        # Normal close/relay policy changes take this same command lane.
        # Stop first sets cancellation, so waiting here cannot hide it
        # behind the command lock held by stop's joining thread.
        self._mark_mining_startup(node, 'waiting_for_producer_locks')
        with (self._producer_work_scope(node,check), self._relay_command_lock(node,session,check=check),
              producer.verified_work_scope()):
            self._mark_mining_startup(node, 'producer_locks_acquired')
            check()
            self._mark_mining_startup(node, 'reconciling_creator_selection')
            try:
                with self._time_producer_phase('CREATOR_SELECTION_CHECK'):
                    packet,record,pending=self._reconcile_creator_queue(producer,key)
            except (OwnedCertificateReadDeferred,OwnedCertificateReadTimeout) as error:
                return self._creator_proof_read_wait(check,error),wait_seconds,wait_after,False
            if packet is None:check()
            else:self._mark_mining_startup(node, 'creator_selection_verified')
            if before_fill is not None and before_fill(packet,pending):
                return result,wait_seconds,None,False
            names=active_names()
            if not names:return result,wait_seconds,wait_after,True
            if any(state!='UNSENT' for _,state in pending):
                finished=self._record_creator_selection_wait(producer,key,pending,packet,record)
                if packet is not None and self._mine_wait=='WAITING_FOR_CREATOR_SELECTION':
                    wait_after=getattr(node,'_tip',None)
                return result,wait_seconds,wait_after,finished
            self._mine_wait=None
            result=self._pending_creator_window_wait(node,packet,record,pending,check)
            if result is not None:return result,wait_seconds,wait_after,False
            # A reviewed relay tick carries a fresh creator proof. An unrelated
            # paused sender must not refresh the live tip and displace that proof.
            scope=self._mine_relay_scope
            self._schedule_inbox(reviewed=(key,entries) if scope is not None and scope[1]==key else None)
            with self._drain_lock:drain=self._drains.get(key)
            if drain is not None and drain['profile'] in names:
                drain_result=self._prepare_mining_drain(key,check=check,registry_proof=packet)
                if drain_result and drain_result.get('state')=='WAIT_FOR_CERTIFIED_WORK_WINDOW':
                    self._mine_wait=drain_result['state']
                    return drain_result,wait_seconds,self._submission_retry_head(node,drain_result),False
                if drain_result and drain_result.get('state')=='WORK_EXCEEDS_RESOURCE_BUDGET':
                    self._mine_wait=drain_result['state']
                    return drain_result,wait_seconds,None,False
                remaining=active_names()
                if drain['profile'] not in remaining:
                    return drain_result,0,None,not remaining
                with self._drain_lock:
                    drain=self._drains.get(key);issued=set(drain['issued']) if drain is not None and drain['profile'] in names else set()
                pending=producer.pending_broadcasts(key)
                # Only the leading issued originals belong to this reviewed
                # relay. A different core behind them must stay unsent.
                prefix_end=next((index for index,(identifier,_) in enumerate(pending)
                    if identifier not in issued),len(pending))
                if prefix_end and all(state=='UNSENT' for _,state in pending):
                    options={'search':search} if search is not None else {}
                    result=self._submit_mined_prefix(key,pending,check,min(max_blocks,prefix_end),**options)
                    if result is not None and result['state']=='MEMPOOL_REJECTED':
                        self._mine_wait='REJECTED_REQUIRES_REVIEW'
                        self._mine_error=result.get('mempool_reason') or 'GG_PROTOCOL_CORE_MEMPOOL_REJECTED'
                        return result,wait_seconds,wait_after,True
                    wait_after=self._submission_retry_head(node,result)
                elif pending:self._mine_wait='WAITING_FOR_EXISTING_CREATOR_CORES'
        return result,wait_seconds,wait_after,False

    def _forward_inbox(self,key,binding,entries,deadline):
        node=binding[0];self._mine_until=deadline
        self._producer_events=()
        self._mine_last_submission=None
        self._record_producer_progress('STARTING')
        def check():
            self._check_inbox_mining(binding,deadline)
        try:
            while True:
                result,delay,head,finished=self._mine_inbox_iteration(key,binding,entries,check)
                if finished or self._wait_mining_retry(node,result,delay,check,previous=head):return
        except (ValueError,OSError) as error:
            if not self._cancel.is_set() and not self._mine_cancel.is_set():self._mine_error=self._code(error)
        finally:
            self._mine_until=None;self._revision+=1
            self._record_producer_progress('STOPPED', {'reason':self._mine_error})

    def _codec_validate(self,cell,*,unpublished=False):
        slot=self._codec_client if cell.client else self._codec_server
        node=cell.node;pipe=cell.transport
        if (slot is not cell or not cell.active or self._cancel.is_set() and not unpublished
                or self.node is not node and not (unpublished and self.node is None)
                or self.owner is not cell.owner
                or node.owner is not cell.owner or node.profile is not cell.profile
                or getattr(node.owner,'_lease',None) is not cell.owner_lease
                or getattr(node.profile,'_lease',None) is not cell.profile_lease
                or node._node is not cell.epoch or node._node.get('process') is not cell.process
                or cell.process is None or cell.process.poll() is not None
                or getattr(node,'_lease',None) is not cell.node_lease
                or getattr(node,'_native_resource_attempt',None) is not cell.capture
                or pipe.process is not cell.transport_process or getattr(pipe,'_lease',None) is not cell.transport_lease
                or getattr(pipe,'_resources',None) is not cell.capture or not pipe.alive()):
            raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        if (getattr(cell.owner,'_closed',False) or getattr(cell.owner,'_failed',False)
                or getattr(cell.profile,'_closed',False) or getattr(cell.profile,'_failed',False)
                or getattr(cell.owner,'_native_pipe_closing',False) or getattr(cell.profile,'_native_pipe_closing',False)):
            raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        owners=getattr(pipe,'_protected_owners',())
        if len(owners)!=2 or owners[0] is not cell.owner or owners[1] is not cell.profile:
            raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        if cell.client:
            if node._transport is not pipe or self._codec_start_attempt is not cell.attempt:
                raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        elif self._relay is not pipe or self._relay_session is not cell.session:
            raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        node._check_start()
        if native_resources.current(node) is not cell.capture:
            raise ValueError('GG_NATIVE_RESOURCE_PROFILE_CHANGED')
        # The hook returns attested facts only: it creates/refills no budget.
        limits=native_resources.codec_limits(node,transport=None if cell.client else pipe)
        if limits!=cell.limits:raise ValueError('GG_NATIVE_RESOURCE_PROFILE_CHANGED')
        if not cell.client:native_resources.codec_limits(node)
        # Observation/ACK refresh must not let a concurrently changed epoch
        # borrow this cell after the first identity fence.
        if (not cell.active or (self._codec_client if cell.client else self._codec_server) is not cell
                or self.node is not node and not (unpublished and self.node is None)
                or self.owner is not cell.owner
                or self._cancel.is_set() and not unpublished
                or node._node is not cell.epoch or node._node.get('process') is not cell.process
                or getattr(node,'_native_resource_attempt',None) is not cell.capture
                or node.owner is not cell.owner or node.profile is not cell.profile
                or getattr(node.owner,'_lease',None) is not cell.owner_lease or getattr(node.profile,'_lease',None) is not cell.profile_lease
                or getattr(node,'_lease',None) is not cell.node_lease or getattr(pipe,'_lease',None) is not cell.transport_lease
                or pipe.process is not cell.transport_process or getattr(pipe,'_resources',None) is not cell.capture
                or cell.client and (node._transport is not pipe or self._codec_start_attempt is not cell.attempt)
                or not cell.client and (self._relay is not pipe or self._relay_session is not cell.session)):
            raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        node._check_start()
        if native_resources.current(node) is not cell.capture:raise ValueError('GG_NATIVE_RESOURCE_PROFILE_CHANGED')
        return cell

    def _bind_codec(self,node,transport,*,session=None,attempt=None,client=False):
        with self._codec_lock:
            previous=self._codec_client if client else self._codec_server
            if previous is not None:
                if previous.node is not node or previous.transport is not transport or previous.session is not session or previous.attempt is not attempt:
                    raise ValueError('GG_PROTOCOL_CODEC_STOP_PENDING')
                return self._codec_validate(previous,unpublished=client and self.node is None)
            if client and (attempt is None or self._codec_start_attempt is not attempt):
                raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
            if getattr(node,'_native_resource_attempt',None) is None:
                raise ValueError('GG_NATIVE_RESOURCE_ACK_REQUIRED')
            limits=native_resources.codec_limits(node,transport=None if client else transport)
            if not client:native_resources.codec_limits(node)
            cell=_CodecResources(node,transport,session,attempt,limits,client=client)
            if client:self._codec_client=cell
            else:self._codec_server=cell
            try:return self._codec_validate(cell,unpublished=client and self.node is None)
            except BaseException:
                # Retain this exact binding until its failed start closes.
                cell.active=False;raise

    def _codec_cell(self,node,*,client=False,session=None):
        with self._codec_lock:
            cell=self._codec_client if client else self._codec_server
            if cell is None:raise ValueError('GG_NATIVE_RESOURCE_ACK_REQUIRED')
            if cell.node is not node or not client and cell.session is not session:
                raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
            return self._codec_validate(cell)

    def _invalidate_codec(self,*,server=False,client=False):
        with self._codec_lock:
            for cell in ((self._codec_server,) if server else ()) + ((self._codec_client,) if client else ()):
                if cell is not None:cell.active=False

    @staticmethod
    def _codec_transport_retired(pipe):
        attempt=getattr(pipe,'_codec_constructor',None)
        if attempt is not None and attempt.constructing:return False
        if not getattr(pipe,'_resource_retired',False) or getattr(pipe,'_lease',None) is not None:return False
        if any(thread.is_alive() for thread in getattr(pipe,'_threads',())):return False
        process=getattr(pipe,'process',None)
        try:return process is None or termination.process_terminal(process)
        except OSError:return False

    def _retire_codec(self,*,server=False,client=False):
        with self._codec_lock:
            for name in (('_codec_server',) if server else ()) + (('_codec_client',) if client else ()):
                cell=getattr(self,name)
                if cell is None:continue
                if cell.active or not self._codec_transport_retired(cell.transport):
                    raise ValueError('GG_PROTOCOL_CODEC_STOP_PENDING')
                if cell.client and any(thread.is_alive() for thread in self._transfers.values()):
                    raise ValueError('GG_PROTOCOL_CODEC_STOP_PENDING')
                setattr(self,name,None)

    def _codec_relay_fence(self,attempt):
        with self._codec_lock:
            node=attempt.node
            if (self._codec_relay_attempt is not attempt or attempt.cancelled or self._cancel.is_set()
                    or self._relay is not attempt.relay or self._relay_session is not attempt.session
                    or self.node is not node or self.owner is not attempt.owner
                    or node.owner is not attempt.owner or node.profile is not attempt.profile
                    or node._node is not attempt.epoch or node._node.get('process') is not attempt.node_process
                    or attempt.node_process is None or attempt.node_process.poll() is not None
                    or getattr(node,'_native_resource_attempt',None) is not attempt.capture):
                raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
            node._check_start()
            if native_resources.current(node) is not attempt.capture:raise ValueError('GG_NATIVE_RESOURCE_PROFILE_CHANGED')

    def _new_codec_relay(self,node,session):
        # Retain the actual instance even if its constructor raises after a
        # native start. Seed only fields needed by its ordinary close method.
        relay=ProofTransportServer.__new__(ProofTransportServer)
        relay._stop=threading.Event();relay._threads=[];relay._closed=True
        relay.process=None;relay._lease=None;relay._protected_owners=()
        relay._native_retired=False;relay._resource_retired=False
        attempt=_CodecRelayAttempt(node,relay,session)
        relay._codec_constructor=attempt;self._codec_relay_attempt=attempt
        spawn=relay._spawn_pipe
        close=relay.close
        def guarded_spawn(profile):
            with self._codec_lock:
                if not attempt.constructing:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
            self._codec_relay_fence(attempt)
            process=spawn(profile)
            # __init__'s assignment has not happened yet. Publish this exact
            # child BEFORE a cancellation exception can bypass that assignment.
            with self._codec_lock:
                attempt.process=process;relay.process=process
            self._codec_relay_fence(attempt)
            return process
        relay._spawn_pipe=guarded_spawn
        def guarded_close():
            with self._codec_lock:
                if attempt.constructing:
                    attempt.cancelled=True
                    relay.request_stop()
                    # __init__ can still reset seed fields or own a not-yet-
                    # returned Popen. Never retire/release that ownership here.
                    raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
            return close()
        relay.close=guarded_close
        return relay,attempt

    def _release_codec_relay_attempt(self,relay):
        attempt=self._codec_relay_attempt
        if attempt is None or attempt.relay is not relay:return
        if attempt.constructing or not self._codec_transport_retired(relay):raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
        self._codec_relay_attempt=None;relay._codec_constructor=None
        # The closed relay no longer needs a closure retaining this runtime.
        if '_spawn_pipe' in relay.__dict__:del relay._spawn_pipe
        if 'close' in relay.__dict__:del relay.close

    def _close_failed_codec_relay(self,relay):
        with self._codec_lock:
            self._relay_session=None;self._relay_policy=None
            if self._codec_relay_attempt is not None:self._codec_relay_attempt.cancelled=True
            self._invalidate_codec(server=True)
        relay.request_stop();relay.close()
        if not self._codec_transport_retired(relay):raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
        self._retire_codec(server=True)
        self._release_codec_relay_attempt(relay)
        if self._relay is relay:self._relay=None
        if self._codec_pending_relay is relay:self._codec_pending_relay=None

    @contextmanager
    def _codec_workspace(self,check,deadline,*,binding=None):
        if binding is None:raise ValueError('GG_NATIVE_RESOURCE_ACK_REQUIRED')
        while True:
            lossless.guard(check,deadline)
            self._codec_validate(binding)
            if binding.workspaces.acquire(timeout=.05):break
        try:
            lossless.guard(check,deadline);self._codec_validate(binding);yield
        finally:binding.workspaces.release()

    def _relay_account_request(self,node,peer,request,session):
        self._check_relay_session(node,session)
        policy=self._relay_policy
        if request.get('method')=='account_capabilities' and set(request)=={'method'}:
            enabled=bool(policy and policy.get('accept_accounts') and self._inbox is not None)
            node_ready=False;node_reason='GG_PROTOCOL_NODE_ADMISSION_UNAVAILABLE'
            try:
                node_ready=node.check_broadcast_ready() is True
                if node_ready:node_reason=''
            except Exception as error:
                if str(error)=='GG_PROTOCOL_NODE_CATCHING_UP':node_reason='GG_PROTOCOL_NODE_CATCHING_UP'
            admission={'ready':False,'reason':'GG_PAYMENT_ROUTE_READ_ONLY'}
            if enabled and node_ready and self.producer is not None:
                key=self.owner.descriptor()['public_keys'][policy['producer_slot']+1]
                admission=self.producer.payment_admission_status(key)
            wallet_route=False;holder_route=False
            if node_ready and policy and policy.get('accept_operations'):
                generic=operation_submission.validate(self._owned())
                if generic is not None:
                    wallet_route=True
                    # This rule cannot deactivate on a successor certificate.
                    # Await the node's verified tip instead of querying on every capability read.
                    certified=getattr(node,'_packet',None) if getattr(node,'_tip',None) else None
                    holder_route=bool(certified and certified['state']['protocol'].get('holder_fees'))
                else:
                    plan=node.certified_state()['state']['protocol'].get('upgrade')
                    wallet_route=bool(plan and wallet_ingress.supported(self._owned(),node.anchor,upgrade_root=plan['proposal_root']))
            return {'schema':'gg.protocol.payment-capabilities.v1','accepts_payment_originals':enabled and node_ready,
                'node_admission_ready':node_ready,'node_admission_reason':node_reason,
                'payment_admission_ready':node_ready and admission['ready'],
                'payment_admission_reason':admission['reason'] if node_ready else node_reason,
                'receipt_lookup':enabled,'accepts_wallet_registrations':wallet_route,'accepts_holder_claims':holder_route,
                'payments_executed_asserted':False}
        if policy is None or not policy.get('accept_accounts') or self._inbox is None:raise ValueError('GG_PROTOCOL_RELAY_ACCOUNT_ADMISSION_DISABLED')
        method=request['method'];now=time.monotonic()
        codec_binding=self._codec_cell(node,session=session) if method in ('account_codec','account_open_codec','account_chunk_codec') else None
        if method=='account_codec' and set(request)=={'method','offer','document_hash'}:
            identifier=(peer,protocol._hash(request['document_hash']))
            with self._upload_lock:
                upload=self._uploads.get(identifier)
                codec='identity' if upload is not None and upload.get('codec') is None else 'gzip'
            return lossless.select(request['offer'],codec)
        if method=='account_challenge' and set(request)=={'method','header'}:
            packet=node.certified_state();self._check_relay_session(node,session)
            job=inbox.admission_job(request['header'],packet,node.anchor,peer,node.node_key,binary=node.binary,stamp=node._stamp)
            return {'schema':'gg.protocol.relay-admission-challenge.v1','job':job,'certificate':packet,'monetary_reward_asserted':False}
        with self._upload_lock:
            for identifier in tuple(self._uploads):
                if now-self._uploads[identifier]['updated']>_RELAY_UPLOAD_IDLE_SECONDS:self._uploads.pop(identifier)
            codec=None
            opening=(method=='account_open' and set(request)=={'method','header','solution'})
            if method=='account_open_codec' and set(request)=={'method','header','solution','codec'}:
                codec=lossless.selection(request['codec']);opening=True
            if opening:
                header=inbox.validate_header(request['header'],node.anchor);identifier=(peer,header['document_hash'])
                if identifier in self._uploads:
                    upload=self._uploads[identifier]
                    if upload.get('codec')!=codec:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_CODEC_CHANGED')
                    result={'state':'UPLOAD_OPEN','offset':len(upload['data'])}
                    if codec is not None:result['codec']=lossless.select(lossless.offer())
                    return result
                if len(self._uploads)>=2 or sum(row['header']['document_bytes'] for row in self._uploads.values())+header['document_bytes']>64*1024*1024:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_LIMIT')
                packet=node.certified_state();self._check_relay_session(node,session)
                expected=inbox.admission_job(header,packet,node.anchor,peer,node.node_key,binary=node.binary,stamp=node._stamp)
                economy.verify_work(expected,request['solution'],packet['state']['height'])
                self._uploads[identifier]={'header':header,'data':bytearray(),'updated':now,'codec':codec}
                result={'state':'UPLOAD_OPEN','offset':0,'admission_is_execution':False}
                if codec is not None:result['codec']=lossless.select(lossless.offer())
                return result
            if method=='account_chunk' and set(request)=={'method','document_hash','offset','data'}:
                identifier=(peer,protocol._hash(request['document_hash']));upload=self._uploads.get(identifier)
                if upload is None:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_REQUIRED')
                if upload.get('codec') is not None:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_CODEC_CHANGED')
                offset=request['offset'];data=base64.b64decode(request['data'],validate=True);current=upload['data']
                if type(offset) is not int or not 0<=offset<=len(current) or not 0<len(data)<=32768 or offset+len(data)>upload['header']['document_bytes']:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RANGE')
                if offset<len(current):
                    if current[offset:offset+len(data)]!=data:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_DIFFERENT_BYTES')
                else:current.extend(data)
                upload['updated']=now;return {'state':'UPLOADING','offset':len(current),'admission_is_execution':False}
            if method=='account_chunk_codec' and set(request)=={'method','document_hash','chunk'}:
                identifier=(peer,protocol._hash(request['document_hash']));upload=self._uploads.get(identifier)
                if upload is None or upload.get('codec')!='gzip':raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_REQUIRED')
                chunk=request['chunk'];current=upload['data'];header=upload['header']
                offset=chunk.get('offset') if isinstance(chunk,dict) else None
                if type(offset) is not int or not 0<=offset<=len(current):raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RANGE')
                def check():
                    if self._cancel.is_set():raise ValueError('GG_PROTOCOL_RELAY_TRANSFER_STOPPED')
                    self._check_relay_session(node,session)
                    self._codec_validate(codec_binding)
                def charge(size):
                    self._codec_validate(codec_binding)
                    if not codec_binding.budget.take(peer,len(pack(request))+size,1):raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_LIMIT')
                upload_deadline=upload['updated']+_RELAY_UPLOAD_IDLE_SECONDS
                with self._codec_workspace(check,upload_deadline,binding=codec_binding):
                    data=lossless.decode(chunk,header['document_hash'],header['document_bytes'],header['document_hash'],offset,
                                         check=check,deadline=upload_deadline,charge=charge)
                if offset<len(current):
                    if current[offset:offset+len(data)]!=data:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_DIFFERENT_BYTES')
                else:current.extend(data)
                upload['updated']=now;return {'state':'UPLOADING','offset':len(current),'admission_is_execution':False}
            if method=='account_finish' and set(request)=={'method','document_hash','retry'}:
                identifier=(peer,protocol._hash(request['document_hash']));upload=self._uploads.get(identifier)
                if upload is None:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_REQUIRED')
                header=upload['header']
                if len(upload['data'])!=header['document_bytes'] or type(request['retry']) is not bool:
                    raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_INCOMPLETE')
                raw=upload['data']=bytes(upload['data'])
                with self._relay_command_lock(node,session):
                    if self.node is not node or session is not self._relay_session or self._inbox is None or self.producer is None:raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
                    key=self.owner.descriptor()['public_keys'][self._relay_policy['producer_slot']+1]
                    def check():self._check_relay_session(node,session)
                    def review(verified_header,rows):
                        check();sender=verified_header['sender']
                        account_packet=node.selected_proof('account',sender)
                        observed=protocol.financial.verify_account(account_packet,node.anchor,sender,binary=node.binary,stamp=node._stamp)
                        nonce=inbox.InboxEntry._nonce(observed)
                        first=int(verified_header['first_nonce'])
                        if nonce<first:raise ValueError('GG_PROTOCOL_INBOX_EARLIER_NONCE_REQUIRED')
                        if nonce<int(verified_header['end_nonce']):
                            total=0
                            for index in range(nonce-first,len(rows)):
                                body=rows[index]['body']
                                total+=wire.counter(body['amount_atomic'],positive=True,maximum=2**64-1)+wire.counter(body['max_fee_atomic'],maximum=2**64-1)
                            if not observed['financial_account_exists'] or int(observed['financial_account']['balance_atomic'])<total:
                                raise ValueError('GG_PROTOCOL_INBOX_REVIEW_FUNDS')
                    entry=self._inbox.accept(raw,key,expected_header=header,review=review,check=check)
                    if request['retry'] and entry._body['paused_nonce'] is not None:entry.pause(None);entry.remember_window(None)
                    self._schedule_inbox()
                    self._start_inbox_forwarding()
                self._uploads.pop(identifier,None)
                return {'state':'DURABLE_RECEIVER_ORIGINALS','document_hash':header['document_hash'],'payments_executed_asserted':False}
            if method=='account_status' and set(request)=={'method','document_hash'}:return self._inbox.status(request['document_hash'])
            if method=='account_receipt' and set(request)=={'method','document_hash','nonce'}:
                return self._inbox.receipt_location(request['document_hash'],request['nonce'])
        raise ValueError('GG_PROTOCOL_RELAY_METHOD')

    def _submit_light_account(self,account,batch_number=None):
        started=time.monotonic();deadline=started+300
        node=self._node()
        if node.role!='LIGHT':raise ValueError('GG_PROTOCOL_LIGHT_CLIENT_REQUIRED')
        work_budget=getattr(node,'work_budget',None)
        if work_budget is not None:work_cpu_start=time.thread_time_ns();work_start=time.perf_counter_ns()
        codec_binding=self._codec_cell(node,client=True)
        last_upload_request=None
        def check():
            now=time.monotonic()
            if self._cancel.is_set() or self.node is not node or now>=deadline:
                raise ValueError('GG_PROTOCOL_RELAY_TRANSFER_STOPPED')
            if last_upload_request is not None and now-last_upload_request>=_RELAY_UPLOAD_IDLE_SECONDS:
                raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_EXPIRED')
            node._check_start()
            self._codec_validate(codec_binding)
        def exchange(value):
            check()
            response=node._call(value,deadline=deadline,cancel=self._cancel,check=check)
            check();return response
        def proof_scope():
            from backend.gg_owned_public_verification import current
            active=current()
            return node.verification(deadline=active.deadline if active is not None else min(deadline,time.monotonic()+60))
        @contextmanager
        def account_scope():
            while not account._lock.acquire(blocking=False):
                check();self._cancel.wait(min(.025,max(0,deadline-time.monotonic())))
            try:
                check();yield
            finally:account._lock.release()
        def staging_fits():
            if work_budget is None:return True
            staging=work_budget.staging_limit(protected_bytes=resident)
            return staging is None or resident<=staging
        upload=None
        raw=None
        # AccountProfile re-verifies inside the owned proof context. Leave
        # that context before any admission or publication RPC.
        with account_scope():
            with proof_scope():
                packet=node.selected_proof('account',account.public_address())
                owned_account=isinstance(account,AccountProfile)
                if owned_account:
                    account.remember_account(packet)
                    upload=account._prepare_relay_payment(batch_number,check=check)
                if upload is None:
                    if batch_number is None:raw=account._pending_payments() if owned_account else account.pending(packet)
                    else:
                        if not owned_account:account.remember_account(packet)
                        raw=account.original(batch_number)
            check()
            if upload is None:
                if raw is None:return {'state':'NO_UNCONSUMED_PAYMENT_ORIGINALS','payments_executed_asserted':False}
                account.check_payment_submission(raw)
                total=len(raw)
                resident=total+2*lossless.CHUNK_BYTES
            else:
                total=upload.document_bytes
                # One decoded chunk, one bounded request and the digest table.
                resident=3*lossless.CHUNK_BYTES+80*len(upload.chunk_digests)
            if not staging_fits():
                result={'state':'WORK_EXCEEDS_RESOURCE_BUDGET','uploaded_bytes':0,'total_bytes':total,'payments_executed_asserted':False}
                self._relay_views[account.name]=result
                return result
        check()
        if upload is None:header=inbox.document_header(raw,node.anchor)
        else:
            header=inbox.validate_header({'schema':'gg.protocol.relay-document-header.v1','genesis_hash':upload.genesis_hash,
                'document_hash':upload.document_hash,'document_bytes':total,'sender':upload.sender,
                'first_nonce':upload.first_nonce,'end_nonce':upload.end_nonce},node.anchor)
        worker=node.profile.native_node_signer()
        self._relay_views[account.name]={'state':'ADMISSION_WORK_PENDING','document_hash':header['document_hash'],'uploaded_bytes':0,'total_bytes':total,'payments_executed_asserted':False}
        codec=None
        try:
            selected=exchange({'method':'account_codec','offer':lossless.offer(),'document_hash':header['document_hash']})
        except ValueError as error:
            # An explicit authenticated old-peer unsupported-method reply is
            # the only fallback. Malformed selections and data never downgrade.
            if str(error)!='GG_PROTOCOL_RELAY_METHOD':raise
        else:codec=lossless.selection(selected)
        if codec is None and work_budget is not None and work_budget.staging_limit() is not None:
            # Base64 has a known lower bound. Avoid consuming the attempt if
            # even full starting credit and the configured rate cannot fit it.
            rate=work_budget.submission_transport_rate()+1
            available=max(2*lossless.CHUNK_BYTES,2*rate)+rate*max(0,deadline-time.monotonic())
            if 4*((total+2)//3)>available:
                result={'state':'WORK_EXCEEDS_RESOURCE_BUDGET','reason':'RELAY_UPLOAD_WIRE_DEADLINE',
                    'document_hash':header['document_hash'],'uploaded_bytes':0,'total_bytes':total,'payments_executed_asserted':False}
                self._relay_views[account.name]=result
                return result
        opened=None
        for _ in range(3):
            challenge=exchange({'method':'account_challenge','header':header})
            if not isinstance(challenge,dict) or set(challenge)!={'schema','job','certificate','monetary_reward_asserted'} or challenge['schema']!='gg.protocol.relay-admission-challenge.v1':raise ValueError('GG_PROTOCOL_RELAY_CHALLENGE')
            # The initial account scope has retired. Verify this separate peer
            # certificate under the same owned LIGHT lifetime, without lending
            # its read-only relay to admission or publication requests.
            with proof_scope():
                expected=inbox.admission_job(header,challenge['certificate'],node.anchor,worker.pubkey().hex(),node.endpoint['server_key'],binary=node.binary,stamp=node._stamp)
                if expected!=challenge['job']:raise ValueError('GG_PROTOCOL_RELAY_CHALLENGE')
            solution,_,_=economy.mine_work(expected,worker,0,2**20,check=check)
            check()
            if solution is None:raise ValueError('GG_PROTOCOL_RELAY_ADMISSION_ATTEMPTS_FINISHED')
            opening={'method':'account_open','header':header,'solution':solution}
            if codec is not None:opening.update(method='account_open_codec',codec=selected)
            opening_started=time.monotonic()
            try:opened=exchange(opening);break
            except ValueError as error:
                if str(error)!='GG_MINING_WORK_INVALID':raise
        if opened is None:raise ValueError('GG_PROTOCOL_RELAY_ADMISSION_CONTEXT_CHANGED')
        if (not isinstance(opened,dict) or opened.get('state')!='UPLOAD_OPEN'
                or type(opened.get('offset')) is not int or opened['offset']!=0
                or (codec is not None and lossless.selection(opened.get('codec'))!=codec)):
            raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RANGE')
        # Bound local waits from each request start. The peer owns the
        # actual expiry, including for an earlier unopened payload.
        last_upload_request=opening_started
        offset=0
        sent_bytes=transmit_ns=0
        while offset<total:
            check();end=min(total,offset+lossless.CHUNK_BYTES)
            if upload is None:original_chunk=raw[offset:end]
            else:
                with account_scope():original_chunk=account._read_relay_payment_chunk(upload,offset,check=check)
            if codec is None:request={'method':'account_chunk','document_hash':header['document_hash'],'offset':offset,'data':base64.b64encode(original_chunk).decode('ascii')}
            else:
                actor='out:'+node.endpoint['server_key']
                def charge(size):
                    self._codec_validate(codec_binding)
                    if not codec_binding.budget.take(actor,size,1):raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_LIMIT')
                with self._codec_workspace(check,deadline,binding=codec_binding):
                    chunk=lossless.encode(original_chunk,header['document_hash'],total,header['document_hash'],offset,
                                          check=check,deadline=deadline,charge=charge)
                request={'method':'account_chunk_codec','document_hash':header['document_hash'],'chunk':chunk}
                self._codec_validate(codec_binding)
            frame_size=len(pack(request)) if work_budget is not None or codec is not None else 0
            if codec is not None and not codec_binding.budget.take(actor,frame_size,0):raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_LIMIT')
            if work_budget is not None:
                while True:
                    check()
                    if not staging_fits():raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RESOURCE_BUDGET')
                    wait=work_budget.reserve_submission(frame_size)
                    if wait is None:break
                    if wait!='WAITING_FOR_RESOURCE_BUDGET':raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RESOURCE_BUDGET')
                    self._relay_views[account.name]={'state':wait,'document_hash':header['document_hash'],
                        'uploaded_bytes':offset,'total_bytes':total,'payments_executed_asserted':False}
                    self._cancel.wait(.05)
            if offset==0:
                # Codec setup, work and headers disclose no signed payment.
                # Recheck the exact original just before the first byte can leave.
                with account_scope():
                    with proof_scope():account.remember_account(node.selected_proof('account',account.public_address()))
                    if not staging_fits():raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RESOURCE_BUDGET')
                    if upload is None:account.claim_payment_submission(raw,check=check)
                    else:account._claim_relay_payment(upload,check=check)
            request_started=time.monotonic()
            if work_budget is None:
                response=exchange(request)
            else:
                sent_at=time.perf_counter_ns()
                response=exchange(request)
                transmit_ns+=time.perf_counter_ns()-sent_at
                sent_bytes+=frame_size
            if not isinstance(response,dict) or response.get('offset')!=end:raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_RANGE')
            last_upload_request=request_started
            offset=end;self._relay_views[account.name]={'state':'TRANSFERRING_SIGNED_ORIGINALS','document_hash':header['document_hash'],'uploaded_bytes':offset,'total_bytes':total,'payments_executed_asserted':False}
        response=exchange({'method':'account_finish','document_hash':header['document_hash'],'retry':False})
        if not isinstance(response,dict) or response.get('state')!='DURABLE_RECEIVER_ORIGINALS' or response.get('document_hash')!=header['document_hash']:raise ValueError('GG_PROTOCOL_RELAY_ADMISSION_OUTCOME')
        self._relay_views[account.name]={'state':'DURABLE_RECEIVER_ORIGINALS','document_hash':header['document_hash'],'uploaded_bytes':total,'total_bytes':total,
            'admission_work_has_monetary_reward':False,'payments_executed_asserted':False,'verification_scope':'AUTHENTICATED_RECEIVER_REPORT_NOT_EXECUTION_PROOF'}
        if work_budget is not None and sent_bytes:
            work_budget.observe_submission(sent_bytes,time.thread_time_ns()-work_cpu_start,time.perf_counter_ns()-work_start,
                sent_bytes=sent_bytes,transmit_ns=transmit_ns)
        return deepcopy(self._relay_views[account.name])

    def _check_work(self):
        if self._mine_cancel.is_set() or self._cancel.is_set() or self._mine_until is not None and time.monotonic()>=self._mine_until:raise ValueError('GG_PROTOCOL_WORK_STOPPED')
        self._node()._check_start()

    def _check_journal(self):
        # Local owned maintenance/signing remains separate from node liveness.
        if self._cancel.is_set():raise ValueError('GG_PROTOCOL_TARGET_STOPPED')

    def _sign_reviewed_cancellation(self,name,account,review,expected):
        bound=self._cancellation_reviews.get(name)
        if type(expected) is not str or bound is None or bound[0]!=expected or bound[1] is not review:
            raise ValueError('GG_PROTOCOL_CANCELLATION_REVIEW_CHANGED')
        _,_,node,epoch,owner,review_account,generation=bound
        def check():
            self._check_journal()
            if (self.node is not node or node._node is not epoch or self.owner is not owner
                    or account is not review_account or self.accounts.get(name) is not account
                    or getattr(self,'_connection_generation',0)!=generation
                    or not node.process_ready()):
                raise ValueError('GG_PROTOCOL_CANCELLATION_REVIEW_SOURCE_CHANGED')
        with account._lock:
            check()
            fresh=account.review_cancellation(node.selected_proof('account',account.public_address()),
                max_fee=review.summary()['max_fee_atomic'])
            check()
            if (fresh._head,fresh._context,fresh._intent,fresh._fee)!=(review._head,review._context,review._intent,review._fee):
                raise ValueError('GG_PROTOCOL_CANCELLATION_REVIEW_CHANGED')
            self.reviews.pop(name);self._cancellation_reviews.pop(name)
            raw=account.sign_operation(review,check=check)
            return {'state':'DURABLE_SIGNED_PROTOCOL_AUTHORIZATION','bytes':len(raw),
                'operation_executed_asserted':False,'authorization_id':operations.authorization_id(unpack(raw)['fee']),
                'batch_number':str(account.batch_count())}

    def _transfer_account(self,account,batch_number=None):
        from backend.gg_committee_history import legacy_usage
        work=getattr(self.node,'work_budget',None)
        try:
            with legacy_usage(self._mark_legacy_verification), work.working() if work is not None else nullcontext():
                if batch_number is None:self._submit_light_account(account)
                else:self._submit_light_account(account,batch_number)
        except Exception as error:
            previous=self._relay_views.get(account.name,{})
            self._relay_views[account.name]={'state':'TRANSFER_STOPPED_OR_UNRESOLVED','document_hash':previous.get('document_hash'),
                'uploaded_bytes':previous.get('uploaded_bytes'),'total_bytes':previous.get('total_bytes'),'last_error':self._code(error),'payments_executed_asserted':False}
        finally:self._revision+=1

    def snapshot(self):
        with self._drain_lock:
            drains=[{'producer_key':key,**{field:row.get(field) for field in ('profile','state','remaining_originals','outcome')}} for key,row in self._drains.items()]
        with self._view_lock:
            view=deepcopy(self._view) if self._view is not None else {'state':'WAITING_FOR_CERTIFICATE','mode':'FINANCIAL_SDK_CERTIFIED_VIEW','producers':[]}
            observed_at_ns=view.pop('_certified_observed_monotonic_ns',None)
            validator_queue=view.pop('_local_validator_queue',None)
            node=self.node;owner=self.owner
            relay=self._relay;relay_policy=self._relay_policy;receiver_inbox=self._inbox;mine_thread=self._mine_thread
            relay_slot=relay_policy['producer_slot'] if relay_policy and relay_policy.get('accept_accounts') else None
            active=node is not None;profile=owner.snapshot() if owner is not None else None
            selected_accounts=tuple(sorted(((name,account) for name,account in tuple(self.accounts.items())
                if active and account.anchor()==node.anchor),key=lambda row:row[0]))
            # A cached certificate view cannot refresh local history or carry
            # a previous process's cold-audit report into a new native epoch.
            from backend import gg_local_history_status as local_history
            view['local_history']=node.local_history_observation() if active and callable(getattr(node,'local_history_observation',None)) else local_history.observation(
                None,None,None,running=False)
            if active:
                # Public configuration identity is available before the first
                # certificate; no balance, finality or traffic is inferred.
                view.update(chain_id=node.anchor['genesis']['chain_id'],genesis_hash=node.anchor['genesis_hash'],
                    network_id=node.anchor['genesis']['financial_dag']['network_id'],node_key=node.node_key,
                    environment=node.anchor['genesis']['protocol']['environment'])
            contact=view.get('network_contact_at')
            if not active or not node._alive() or contact is None or time.time()-contact>5:
                view['connection_state']='UNOBSERVED';view['peers']=[]
            recovering=bool(active and getattr(node,'_recovering',False))
            if recovering:
                # A saved floor is historical. It supplies no live balance,
                # rate, voting power or contact while this attempt replays.
                for key in ('state_root','certified_blocks','certified_transactions','rejected_transactions',
                            'producer_count','economic_state','fee_pot_atomic','account_tree','network_contact_at'):
                    view[key]=None
                view.update(state='RECOVERING',producers=[],committee=[],voting_power='0',
                    consensus_signing=False,node_ready=False,connection_state='UNOBSERVED',peers=[])
            elif not active or not node._alive():
                view.update(state='STOPPED',node_ready=False,consensus_signing=False)
            elif active and callable(getattr(node,'process_ready',None)):
                # Process READY alone is not an SDK/account observation. Keep
                # the current epoch unready until _poll_verified completed.
                sync_ready=getattr(node,'sync_ready',None)
                synced=not callable(sync_ready) or sync_ready()
                view['node_ready']=bool(view.get('node_ready') and view.get('state_root')
                    and type(view.get('certificate_height')) is int and view['certificate_height']>0
                    and node.process_ready() and synced)
                signing_ready=getattr(node,'consensus_signing_ready',None)
                view['consensus_signing']=bool(view.get('consensus_signing') and view['node_ready']
                    and callable(signing_ready) and signing_ready(view.get('voting_power','0')))
                if not synced and node.process_ready():
                    view['state']='SYNCING'
                    if view.get('connection_state')=='CONNECTED':view['connection_state']='SYNCING'
            certified_version=view.pop('certified_rule_version',None)
            height=view.get('certificate_height')
            if not view.get('state_root') or type(height) is not int or height<=0:
                certified_version=None
            recovery_startup=node.recovery_progress() if active and callable(getattr(node,'recovery_progress',None)) else None
            recovery_step=None
            if isinstance(recovery_startup,dict) and 'step_progress' in recovery_startup:
                recovery_startup=dict(recovery_startup)
                recovery_step=recovery_startup.pop('step_progress')
            view['lan_setup']={'active':active,'coordinator':False,'allow_dag_transactions':True,'ephemeral_keys':False,'new_pairing_after_restart':False,'invites':[]}
            view['protocol_network']={'mode':'LOCAL_ACCEPTANCE','active':active,'node_role':node.role if node else None,'source_profile':owner.name if owner else None,
                'certified_rule_version':certified_version,
                'archive_startup':node.restore_progress() if active and callable(getattr(node,'restore_progress',None)) else None,
                'recovery_startup':recovery_startup,
                'native_profile':node.profile.name if node else None,
                'local_testnet_validator_index':self._local_validator_index if active else None,
                'local_validator_wallet':dict(zip(('profile','address','state','original_replay'),self._local_validator_wallet))
                    if active and self._local_validator_wallet else None,
                'resources':node.resource_observation() if active and callable(getattr(node,'resource_observation',None)) else None,
                'account_sources':[{'profile':name,'address':account.public_address()} for name,account in selected_accounts],
                'worker_active':bool(mine_thread and mine_thread.is_alive()),'worker_wait':self._mine_wait,
                'worker_compute':getattr(self,'_mine_compute','CPU') if mine_thread and mine_thread.is_alive() else None,
                'worker_producer_slot':getattr(self,'_mine_producer_slot',None) if mine_thread and mine_thread.is_alive() else None,
                'worker_producer_slots':list(self._mine_slots_selected) if mine_thread and mine_thread.is_alive() else [],
                # Preserve the last per-slot outcome for the current node.
                'worker_producer_states':deepcopy(self._mine_slot_states) if active else {},
                'last_submission':deepcopy(getattr(self,'_mine_last_submission',None)),
                'producer_progress':{'clock':'LOCAL_MONOTONIC_NS',
                    'events':[dict(event) for event in self._producer_events],
                    'payments_executed_asserted':False},
                'last_error':self._operator_start_error or self._mine_error or self._error,'revision':self._revision,
                'operator_start':{'state':self._operator_start_state,'last_error':self._operator_start_error,
                    'startup_state_is_execution_receipt':False,'pending':self._operator_pending is not None,
                    'diagnostic':deepcopy(getattr(self,'_operator_failure_diagnostic',None))},
                'account_drains':drains,'account_transfers':deepcopy(self._relay_views),'receiver_inbox':receiver_inbox.snapshot() if receiver_inbox is not None else None,
                'pool_worker':deepcopy(self._pool_worker),'pools':[{'name':name,**book.snapshot()} for name,book in tuple(self.pools.items())],
                'own_journals':{'schema':'gg.protected.journal-sources.v1','accounts':[account.journal_observation() for name,account in selected_accounts]},
                'proof_relay':{'active':relay is not None and relay.alive(),
                    'accounts_enabled':bool(relay is not None and relay.alive() and relay_policy and relay_policy.get('accept_accounts')),
                    'producer_slot':relay_slot,
                    'producer_key':owner.descriptor()['public_keys'][relay_slot+1] if owner is not None and relay_slot is not None else None,
                    'auto_forward':bool(relay is not None and relay.alive() and relay_policy and relay_policy.get('accept_accounts')
                        and relay_policy.get('auto_forward',True)),
                    'peers':relay.peers() if relay is not None else [],
                    'resources':relay.resource_observation() if relay is not None and callable(getattr(relay,'resource_observation',None)) else None}}
            if recovery_step is not None:
                view['protocol_network']['recovery_step_progress']=recovery_step
            if active and self.terminal_session_deadline_ns is not None:
                view['protocol_network']['terminal_session_deadline_monotonic_ns']=str(self.terminal_session_deadline_ns)
            if (type(observed_at_ns) is int and view.get('node_ready') is True
                    and view.get('connection_state')=='CONNECTED' and view.get('state')=='RUNNING'
                    and self._verified_node is node and self._verified_epoch is node._node
                    and not self._cancel.is_set() and 0<=monotonic_ns()-observed_at_ns<5_000_000_000):
                view['protocol_network']['certified_observed_monotonic_ns']=str(observed_at_ns)
                if (validator_queue is not None and validator_queue['certificate_height']==view.get('certificate_height')
                        and validator_queue['validator_index']==self._local_validator_index and self._local_validator_wallet
                        and validator_queue['profile']==self._local_validator_wallet[0]):
                    cached=self._local_validator_queue_cache
                    if cached is None or (self.accounts.get(validator_queue['profile']) is cached[0]
                            and cached[0]._record_hash==cached[1] and not (cached[0]._closed or cached[0]._failed)):
                        view['protocol_network']['local_validator_queue']=validator_queue
            gpu_work=self._gpu_work_observation(node)
            if gpu_work is not None:view['protocol_network']['gpu_work']=gpu_work
            window=self._certified_mining_window
            if active and window is not None and window.node is node and window.epoch is node._node:
                view['protocol_network']['certified_mining_window']=window.snapshot(monotonic_ns())
            view['own_financial_accounts']=[] if recovering else deepcopy(getattr(self,'_account_views',[]))
            if active and not recovering and view.get('environment')=='TESTNET':
                asset=node.anchor['genesis']
                view['protocol_network']['wallet_asset']={'symbol':asset.get('symbol'),'decimals':asset.get('decimals')}
                addresses={row['address'] for row in view['protocol_network']['account_sources']}
                view['own_holder_credits']=[deepcopy(row) for row in self._holder_credit_views.values()
                    if row['genesis_hash']==view['genesis_hash'] and row['address'] in addresses]
            resources=view['protocol_network']['resources']
            work=getattr(node,'work_budget',None)
            if isinstance(resources,dict) and work is not None and node.process_ready():
                resources['work_budget']=work.snapshot()
            if not active:
                view['device_work_budget']=native_resources.device_work_budget()
            view['protocol_network']['connection_generation'] = getattr(self, '_connection_generation', 0)
            sync_height=getattr(node,'syncing_height',None)
            if active and view.get('state')=='SYNCING' and callable(sync_height):
                height=sync_height()
                if height is not None:view['protocol_network']['sync_height']=height
            view['protocol_network']['reconnection'] = reconnect.observation(self)
            if getattr(self, '_connection_selection', None) is not None:
                view['protocol_network']['connection'] = deepcopy(self._connection_selection)
            if active:
                connected=view.get('connection_state')=='CONNECTED';count=view.get('producer_count')
                certificate_height=view.get('certificate_height')
                certified=bool(view.get('state_root') and type(certificate_height) is int and certificate_height>0)
                proven=[deepcopy(row) for row in self._proven_blocks.values() if certified and row.get('genesis_hash')==node.anchor['genesis_hash'] and int(row['certificate_height'])<=certificate_height]
                proven.sort(key=lambda row:int(row['global_index']))
                view['lan']={'state':'RUNNING','scope':'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE','network_kind':'LOCAL_TESTNET_ACCEPTANCE','connection_state':view.get('connection_state','UNOBSERVED'),'label':owner.descriptor()['label'],
                    'configured_peers':len(node.settings['peers']),'authenticated_peers':[{'label':row.get('label',row['node_id']),'last_seen':view.get('network_contact_at')} for row in view.get('peers',[])] if connected else [],
                    'producer_identities':deepcopy(view.get('producers',[])),'participation':{'role':'light' if node.role=='LIGHT' else 'producer' if self.producer else 'replica','producer':self.producer is not None and any(row.get('local_signer_ready') for row in view.get('producers',[])),
                        'consensus_validator':node.role=='VALIDATOR' and view.get('consensus_signing') is True and int(view.get('voting_power','0'))>0,'replica':node.role=='REPLICA','light_client':node.role=='LIGHT','local_producer_count':sum(row.get('local_signer_ready') is True for row in view.get('producers',[])) if self.producer else 0,
                        'eligible_network_producers':count},'storage':profile,'last_error':self._error}
                view['dag_proofs']={'state':'CERTIFIED' if certified else 'WAITING_FOR_CERTIFICATE','canonical_finality':certified,'history_replayed':False,'certificate_height':certificate_height,
                    'last_error':self._error,'proven_blocks':proven,'verification_scope':'SDK_CERTIFICATES_SELECTED_SUMMARIES_AND_REGISTRY_RECORDS',
                    'account_tree':deepcopy(view.get('account_tree'))}
                members=[]
                for member in view.get('committee',[]):
                    identity=next((row for row in view.get('producers',[]) if row['node_key']==member['node_key']),None)
                    members.append({**deepcopy(member),'label':identity['label'] if identity else 'Validator '+member['validator_key'][:8],
                        'owner_label':member['owner_peer_key'][:12],'local_owner':member['owner_peer_key']==owner.descriptor()['public_keys'][0],
                        'state':'SDK_CERTIFIED_MEMBERSHIP'})
                total=sum(int(row['power']) for row in members)
                view['dag_consensus']={'state':'FAULT' if view.get('state')=='FAULT' else 'CONNECTED' if connected else 'WAITING_FOR_PEERS','validator_count':len(members),'members':members,'anchor_bound':True,
                    'certificate_height':certificate_height if certified else None,
                    'own_running':int(node.role=='VALIDATOR' and view.get('consensus_signing') is True),'profiles':[profile.snapshot() for profile in tuple(self.validators.values())],
                    'voting_power_total':str(total),'quorum_voting_power_required':str(total*2//3+1) if total else None}
                view['canonical_finalized']=view.get('certified_blocks');view['worker_count']=int(view['protocol_network']['worker_active'])
                view['block_graph']=self._certified_graph(view,connected,node=node)
            return view

    def _pool_creator_wait(self,node,key,identifier,core):
        # A wait is not selection. Recheck the exact protected attempt and
        # original under the real owner lock; malformed/changed stores fail.
        with self.producer.profile._lock:
            if dict(self.producer.pending_broadcasts(key)).get(identifier)!='ATTEMPTED':return False
            if decode_core(self.producer.original(identifier),node.anchor)!=core:raise ValueError('GG_PROTOCOL_ORIGINAL_CHANGED')
            return True

    def _pool_request_check(self,node,session=None):
        epoch=node._node;producer=self.producer;until=time.monotonic()+30
        def check():
            if (self._cancel.is_set() or self.node is not node or node._node is not epoch
                    or self.producer is not producer):raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            if time.monotonic()>=until:raise ValueError('GG_PROTOCOL_POOL_REQUEST_DEADLINE')
            if session is not None:self._check_relay_session(node,session)
            else:node._check_start()
        return check

    def _pool_accept_share(self,book,share,*,check=None):
        node=self._node()
        check=self._pool_request_check(node) if check is None else check
        # Borrow the same finite all-or-none reservation as ordinary producer
        # work. Polling and other proof clients cannot advance this checkpoint
        # between verification, retention and the first submission attempt.
        with self._producer_work_scope(node,check,cancel=self._cancel):
            return self._pool_accept_share_checked(node,book,share,check)

    def _pool_accept_share_checked(self,node,book,share,check):
        check()
        if not isinstance(share,dict) or set(share)!={'assignment','solution'}:raise ValueError('GG_POOL_SHARE')
        with book._lock:retained=book._get('JOB',share['assignment'])
        if retained is None:raise ValueError('GG_POOL_JOB_REQUIRED')
        if self.producer is None:raise ValueError('GG_PROTOCOL_PRODUCER_OPEN_REQUIRED')
        job=retained['data']['job']
        # A stale response requires this book's exact issued job, actual hash
        # work and valid worker signature before inspecting newer SDK state.
        economy.verify_work(job,share['solution'],int(job['state_height']))
        identifier=job['payload_root'];core=decode_core(self.producer.original(identifier),node.anchor);key=core['body']['producer_key']
        if getattr(self,'_mine_shared_key',None)==key:raise ValueError('GG_POOL_WAITING_FOR_CREATOR_QUEUE')
        packet=node.selected_proof('registry',{'namespace':'producers','key':key})
        verified=protocol.verify_selected(packet,node.anchor,registry={'namespace':'producers','key':key},binary=node.binary,stamp=node._stamp)
        record=unpack(base64.b64decode(verified['financial_registry_value'],validate=True))
        if _work_context_changed(job,packet,record,int(core['body']['sequence'])):raise ValueError('GG_POOL_JOB_STALE')
        expected=protocol.derive_block_job(core,packet,node.anchor,key,job['worker_key'],job['share_target'],binary=node.binary,stamp=node._stamp)
        if expected.document()!=job:raise ValueError('GG_POOL_JOB_STALE')
        result=book.accept_share(share['assignment'],share['solution'],packet['state']['height'])
        check()
        if result['network_work']:
            try:
                try:
                    result['creator_work']=self.producer.attach_work(identifier,share['solution'],expected_job=expected,check=check,packet=packet)
                except ValueError as error:
                    if str(error)!='GG_POOL_JOB_STALE':raise
                    # The valid share is already durable. A later context
                    # rotation prevents creator submission, not its receipt.
                    result['creator_work']={'state':'STALE_WORK_NOT_BROADCAST','block':identifier,
                        'SDK_selected':False,'payments_executed_asserted':False}
                    check()
                    return result
                check()
                pending=self.producer.pending_broadcasts(key)
                claim=self._creator_payment_claim(key,tuple(item for item,state in pending if state=='UNSENT'),check)
                result['submission']=self.producer.submit_pending(key,packet=packet,check=check,claim_creator_payments=claim)
            except ValueError as error:
                if str(error)=='GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED' and self._pool_creator_wait(node,key,identifier,core):
                    raise ValueError('GG_POOL_WAITING_FOR_CREATOR_SELECTION') from None
                raise
        return result

    def _pool_work_once(self,account,worker,attempts,expected_pool=None):
        from backend.gg_committee_history import legacy_usage
        with legacy_usage(self._mark_legacy_verification):
            if expected_pool is None:return self._pool_work_once_legacy(account,worker,attempts)
            return self._pool_work_once_legacy(account,worker,attempts,expected_pool)

    def _pool_work_once_legacy(self,account,worker,attempts,expected_pool=None):
        node=self._node();self._check_work();node.certified_state()
        request={'method':'pool_job','payout_account':account.public_address()}
        if expected_pool is not None:request['expected_pool']=pool_offer.expected_hash(expected_pool)
        package=node._call(request)
        fields={'assignment','manifest','certificate'}|({'offer','offer_binding'} if expected_pool is not None else set())
        if not isinstance(package,dict) or set(package)!=fields:raise ValueError('GG_POOL_WORK_PACKAGE')
        manifest=package['manifest'];key=manifest['body']['producer_key'];packet=package['certificate']
        expected=protocol.derive_manifest_job(manifest,packet,node.anchor,worker.pubkey().hex(),binary=node.binary,stamp=node._stamp)
        result=protocol.verify_selected(packet,node.anchor,registry={'namespace':'producers','key':key},binary=node.binary,stamp=node._stamp)
        record=unpack(base64.b64decode(result['financial_registry_value'],validate=True))
        if record['invite']['body']['node_key']!=node.endpoint['server_key']:raise ValueError('GG_POOL_PROVIDER_CREATOR_IDENTITY')
        assignment=verify_assignment(package['assignment'],record['invite']['body']['owner_peer_key'],account.public_address(),expected)
        if expected_pool is not None:
            terms=pool_offer.verify(package['offer'],packet,node);pool_offer.require_expected(package['offer'],expected_pool)
            if terms['producer_key']!=key:raise ValueError('GG_POOL_PROVIDER_CREATOR_IDENTITY')
            pool_offer.verify_binding(package['offer_binding'],assignment['assignment'],package['offer'])
        cursor_key=('pool',assignment['assignment']);cursor=self._operation_cursors.get(cursor_key,(0,False))
        if cursor[1]:raise ValueError('GG_PROTOCOL_WORK_NONCE_SPACE_EXHAUSTED')
        solution,next_nonce,exhausted=economy.mine_work(expected.document(),worker,cursor[0],min(attempts,2**64-cursor[0]),check=self._check_work)
        self._operation_cursors[cursor_key]=(next_nonce,exhausted)
        while len(self._operation_cursors)>128:self._operation_cursors.pop(next(iter(self._operation_cursors)))
        if solution is not None:
            share=economy.verify_work(expected.document(),solution,packet['state']['height'])
            self._pool_worker['shares_found']+=1
            if share.network_work:self._pool_worker['network_work_found']+=1
            response=node._call({'method':'pool_share','share':{'assignment':assignment['assignment'],'solution':solution}})
            if not isinstance(response,dict) or response.get('state')!='SHARE_RETAINED':raise ValueError('GG_POOL_SHARE_OUTCOME')
            self._pool_worker['shares_retained']+=1
        self._pool_worker['last_error']=''

    def _pool_work(self,account,duration,attempts,expected_pool=None):
        self._mine_until=time.monotonic()+duration;node=self._node();worker=node.profile.native_node_signer()
        self._pool_worker={'state':'RUNNING','payout_account':account.public_address(),'shares_found':0,'shares_retained':0,'network_work_found':0,'money_created_asserted':False,'last_error':''}
        self._pool_worker.update(reviewed_terms=expected_pool is not None,expected_pool=expected_pool,terms_enforcement='SIGNED_OPERATOR_PROMISE' if expected_pool is not None else None)
        try:
            while not self._mine_cancel.is_set() and not self._cancel.is_set() and time.monotonic()<self._mine_until:
                try:
                    if expected_pool is None:self._pool_work_once(account,worker,attempts)
                    else:self._pool_work_once(account,worker,attempts,expected_pool)
                except ValueError as error:
                    retryable={'GG_POOL_JOB_STALE','GG_MINING_SHARE_ALREADY_ACCEPTED','GG_PROTOCOL_RELAY_LIMIT','GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED','GG_POOL_WAITING_FOR_CREATOR_QUEUE','GG_POOL_WAITING_FOR_CREATOR_SELECTION'}
                    if str(error) not in retryable:raise
                    self._pool_worker['last_error']=str(error)
                self._revision+=1
                if self._mine_cancel.wait(.2):return
        except (ValueError,OSError,KeyError,TypeError) as error:
            if not self._mine_cancel.is_set() and not self._cancel.is_set():self._mine_error=self._code(error);self._pool_worker['last_error']=self._mine_error
        finally:self._pool_worker['state']='STOPPED';self._mine_until=None;self._revision+=1

    def _relay_request(self,node,peer,request,session):
        if self.node is not node or session is not self._relay_session or type(node) is not OwnedProtocolNode or not isinstance(request,dict):raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
        self._check_relay_session(node,session)
        method=request.get('method')
        if type(method) is str and method.startswith('account_'):return self._relay_account_request(node,peer,request,session)
        if method in ('state','state_compact') and set(request)=={'method'}:
            packet=node.certified_state()
            # The client already holds the exact genesis in its local pin.
            # The state, signed header and genesis hash still travel together.
            return {name:value for name,value in packet.items() if name!='genesis'} if method=='state_compact' else packet
        if method=='transition' and set(request)=={'method','epoch'}:
            from backend.gg_committee_history import history
            epoch=request['epoch']
            if type(epoch) is not int or not 1<=epoch<=1000000:raise ValueError('GG_COMMITTEE_HISTORY_SELECTOR')
            node.certified_state();self._check_relay_session(node,session)
            return history(node.anchor,node.binary,node._stamp).transition(epoch)
        if method=='query' and set(request)=={'method','path','height','selector'}:
            allowed={'/gg/financial-dag/registry-proof','/gg/financial-dag/block-proof','/gg/financial-dag/reward-proof',
                '/gg/financial-dag/account-proof','/gg/financial-dag/receipt','/gg/protocol/original-core-chunk',
                '/gg/financial-dag/recent-blocks','/gg/financial-dag/find-receipt'}
            path=request['path'];height=request['height'];selector=request['selector']
            if type(path) is not str or path not in allowed or len(pack(selector))>4096:raise ValueError('GG_PROTOCOL_RELAY_QUERY')
            if path=='/gg/protocol/original-core-chunk':
                if height is not None:raise ValueError('GG_PROTOCOL_RELAY_QUERY')
            elif type(height) is not int or not 0<=height<2**63:raise ValueError('GG_PROTOCOL_RELAY_QUERY')
            return node._query(path,height,pack(selector))
        if method=='operation' and set(request)=={'method','batch'}:
            policy=self._relay_policy
            if policy is None:raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
            if not policy['accept_operations']:raise ValueError('GG_PROTOCOL_RELAY_OPERATION_ADMISSION_DISABLED')
            raw=base64.b64decode(request['batch'],validate=True)
            if not 0<len(raw)<=48*1024:raise ValueError('GG_PROTOCOL_RELAY_REQUEST_LIMIT')
            batch=unpack(raw)
            if (not isinstance(batch,dict) or batch.get('schema')!='gg.financial-dag.batch.v2' or batch.get('blocks')!=[]
                    or not isinstance(batch.get('operations'),list) or len(batch['operations'])!=1
                    or batch.get('genesis_hash')!=node.anchor['genesis_hash'] or pack(batch)!=raw):raise ValueError('GG_PROTOCOL_RELAY_OPERATION_ONLY')
            # The native CheckTx path verifies exact fees, original account
            # signatures, registration work and governance quorum. This reply
            # remains a mempool outcome, never an execution receipt.
            with self._relay_command_lock(node,session):
                if session is not self._relay_session or self.node is not node or self._relay_policy is not policy:
                    raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
                owner=self._owned();epoch=node._node;process=epoch.get('process')
                node.check_broadcast_ready()
                claim=operation_submission.prepare_relay_operation(owner,node,raw)
                claimed=False

                def check_target():
                    self._check_relay_session(node,session)
                    if (self._owned() is not owner or node._node is not epoch or epoch.get('process') is not process
                            or self._relay_policy is not policy or not policy['accept_operations']):
                        raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')

                def claim_post():
                    nonlocal claimed
                    check_target()
                    claim()
                    claimed=True
                    check_target()

                check_target()
                response=node._rpc('broadcast_tx_sync',raw,before_post=claim_post)
                if not claimed:raise ValueError('GG_PROTOCOL_OPERATION_BROADCAST_GUARD_NOT_RUN')
                return response
        if method in ('pool_info','pool_job','pool_share'):
            with self._relay_command_lock(node,session):
                if session is not self._relay_session or self.node is not node:raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
                policy=self._relay_policy;name=policy.get('pool') if policy else None;book=self.pools.get(name)
                if book is None or self.producer is None:raise ValueError('GG_PROTOCOL_POOL_RELAY_DISABLED')
                if method=='pool_info' and set(request)=={'method'}:
                    key=self.owner.descriptor()['public_keys'][policy['producer_slot']+1]
                    offer=pool_offer.issue(book,name,key,node.node_key)
                    return {'offer':offer,'certificate':node.selected_proof('registry',{'namespace':'producers','key':key})}
                if method=='pool_share' and set(request)=={'method','share'}:
                    share=request['share']
                    if not isinstance(share,dict) or share.get('solution',{}).get('job',{}).get('worker_key')!=peer:raise ValueError('GG_POOL_WORKER_PEER_MISMATCH')
                    return self._pool_accept_share(book,share,check=self._pool_request_check(node,session))
                if method=='pool_job' and set(request) in ({'method','payout_account'},{'method','payout_account','expected_pool'}):
                    key=self.owner.descriptor()['public_keys'][policy['producer_slot']+1]
                    if getattr(self,'_mine_shared_key',None)==key:raise ValueError('GG_POOL_WAITING_FOR_CREATOR_QUEUE')
                    offer=None
                    if 'expected_pool' in request:
                        offer=pool_offer.issue(book,name,key,node.node_key);pool_offer.require_expected(offer,request['expected_pool'])
                    check=self._pool_request_check(node,session);check()
                    certificate,_=self.producer.reconcile(key,check=check)
                    self._schedule_inbox()
                    self._fill_drain(key,check=check,registry_proof=certificate)
                    with self.owner._lock:pending=self.owner._db.execute('SELECT identifier FROM protocol_cores INDEXED BY protocol_active WHERE producer=? AND core IS NOT NULL ORDER BY sequence LIMIT 1',(key,)).fetchone()
                    with self._drain_lock:
                        if pending is None and key in self._drains:raise ValueError('GG_POOL_WAITING_FOR_CREATOR_QUEUE')
                    check()
                    identifier=pending[0] if pending else self.producer.produce(key,[],check=check)['block']
                    core=decode_core(self.producer.original(identifier),node.anchor);packet=node.selected_proof('registry',{'namespace':'producers','key':key})
                    selected=protocol.verify_selected(packet,node.anchor,registry={'namespace':'producers','key':key},binary=node.binary,stamp=node._stamp)
                    record=unpack(base64.b64decode(selected['financial_registry_value'],validate=True))
                    if int(record['sequence'])>=int(core['body']['sequence']):raise ValueError('GG_POOL_JOB_STALE')
                    target=policy.get('share_target') or packet['state']['protocol']['work_target']
                    job=protocol.derive_block_job(core,packet,node.anchor,key,peer,target,binary=node.binary,stamp=node._stamp)
                    try:manifest=self.producer.work_manifest(identifier,job)
                    except ValueError as error:
                        if str(error)=='GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED' and self._pool_creator_wait(node,key,identifier,core):
                            raise ValueError('GG_POOL_WAITING_FOR_CREATOR_SELECTION') from None
                        raise
                    check();assignment=book.register_job(job,request['payout_account'])
                    package={'assignment':assignment,'manifest':manifest,'certificate':packet}
                    if offer is not None:package.update(offer=offer,offer_binding=pool_offer.bind(book,assignment['body']['assignment'],offer))
                    return package
        raise ValueError('GG_PROTOCOL_RELAY_METHOD')

    def _pool_command(self,command,args):
        node=self._node();owner=self._owned()
        if command=='protocol.worker_mine':
            package=read_public(args['work_path'],32*1024*1024)
            if not isinstance(package,dict) or set(package)!={'assignment','core','certificate'}:raise ValueError('GG_POOL_WORK_PACKAGE')
            core=decode_core(pack(package['core']),node.anchor);assignment=package['assignment'];account=self.accounts[args['account_profile']]
            if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
            worker=node.profile.native_node_signer() if node.role=='LIGHT' else owner.signers()[0];body=assignment['body'];job_body=body['job']
            proof=node.selected_proof('registry',{'namespace':'producers','key':core['body']['producer_key']})
            expected=protocol.derive_block_job(core,proof,node.anchor,core['body']['producer_key'],worker.pubkey().hex(),job_body['share_target'],binary=node.binary,stamp=node._stamp)
            verified=verify_assignment(assignment,args['pool_key'],account.public_address(),expected)
            attempts=args.get('attempts',65536)
            if type(attempts) is not int or not 1<=attempts<=2**20:raise ValueError('GG_PROTOCOL_WORK_ATTEMPTS')
            cursor_key=('pool',verified['assignment']);cursor=self._operation_cursors.get(cursor_key,(0,False))
            if cursor[1]:raise ValueError('GG_PROTOCOL_WORK_NONCE_SPACE_EXHAUSTED')
            solution,next_nonce,exhausted=economy.mine_work(expected.document(),worker,cursor[0],min(attempts,2**64-cursor[0]),check=self._pool_request_check(node))
            self._operation_cursors[cursor_key]=(next_nonce,exhausted)
            while len(self._operation_cursors)>128:self._operation_cursors.pop(next(iter(self._operation_cursors)))
            return {'state':'SHARE_FOUND' if solution else 'WORK_ATTEMPTS_FINISHED','share':{'assignment':verified['assignment'],'solution':solution} if solution else None,
                    'nonce_space_exhausted':exhausted,'money_created_asserted':False}
        name=args['pool']
        if type(name) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}',name):raise ValueError('GG_POOL_NAME')
        if command in ('protocol.pool_create','protocol.pool_open','protocol.pool_ensure'):
            if name in self.pools:raise ValueError('GG_POOL_ALREADY_OPEN')
            if len(self.pools)>=4:raise ValueError('GG_POOL_RESOURCE_LIMIT')
            account=self.accounts[args['account_profile']]
            if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
            key=owner.signers()[0];root=Path(DATA_HOME)/'goldgoblins/protocol-pools'/key.pubkey().hex()
            if str(root).startswith(('\\\\','//')) or any(is_link(item) for item in (root,*root.parents)):raise ValueError('GG_POOL_BOOK_PATH')
            root.mkdir(mode=0o700,parents=True,exist_ok=True);set_private_mode(root,0o700);_private_path(root,0o700)
            factory=PoolBook.create if command=='protocol.pool_create' or command=='protocol.pool_ensure' and not (root/name).exists() else PoolBook.open
            book=factory(root/name,key,node.anchor,account.public_address(),args['operator'],args['commission_bps'],binary=node.binary,stamp=node._stamp,check=self._check_journal)
            self.pools[name]=book
            return {'state':'PROTECTED_POOL_OPEN','config':deepcopy(book.config),'money_from_shares_asserted':False}
        book=self.pools.get(name)
        if book is None:raise ValueError('GG_POOL_OPEN_REQUIRED')
        if book.trust!=node.anchor:raise ValueError('GG_POOL_NETWORK_ALREADY_BOUND')
        if command=='protocol.pool_job':
            if self.producer is None:raise ValueError('GG_PROTOCOL_PRODUCER_OPEN_REQUIRED')
            core=decode_core(self.producer.original(args['block']),node.anchor);key=core['body']['producer_key']
            packet=node.selected_proof('registry',{'namespace':'producers','key':key})
            job=protocol.derive_block_job(core,packet,node.anchor,key,args['worker_key'],args['share_target'],binary=node.binary,stamp=node._stamp)
            assignment=book.register_job(job,args['payout_account'])
            return {'assignment':assignment,'core':core,'certificate':packet}
        if command=='protocol.pool_share':
            share=read_public(args['work_path'],16384)
            return self._pool_accept_share(book,share)
        if command=='protocol.pool_income':
            index=args['income_index'];packet=node.selected_proof('reward',{'index':index,'address':book.config['reward_account']})
            return book.record_income(index,packet)
        if command=='protocol.pool_liabilities':return book.liabilities(args['income_index'])
        if command=='protocol.pool_payout_review':
            account=self.accounts[args['account_profile']]
            with account._lock:
                packet=node.selected_proof('account',account.public_address());review=book.review_payout(args['income_index'],account,packet,offset=args.get('offset',0),limit=args.get('limit',5000))
            self._pool_reviews[name]=review;return review.summary()
        if command=='protocol.pool_payout_sign':
            review=self._pool_reviews.pop(name,None)
            if review is None:raise ValueError('GG_POOL_REVIEW_REQUIRED')
            raw=book.sign_payout(review,self.accounts[args['account_profile']])
            return {'state':'DURABLE_SIGNED_POOL_PAYOUT','bytes':len(raw),'payments_executed_asserted':False}
        if command=='protocol.pool_resume':
            raw=book.resume_original(args['payout'],self.accounts[args['account_profile']])
            return {'state':'DURABLE_ORIGINAL_RECOVERED' if raw else 'FRESH_REVIEW_REQUIRED_BEFORE_SIGNING','payments_executed_asserted':False}
        if command=='protocol.pool_payment_receipt':
            packet=node.selected_proof('receipt',{'block':args['block'],'index':args['index']})
            return book.remember_applied(args['payout'],args['payment_index'],packet)
        raise ValueError('GG_PROTOCOL_COMMAND')

    def _start_native_node(self, profile, settings, *, generation=None, linked_wallet=None, work_budget=None):
        settings=validate_settings(settings)
        local_acceptance(profile.anchor(),settings)
        options={} if work_budget is None else {'work_budget':work_budget}
        node=OwnedProtocolNode(profile,self._owned(),settings,**options)
        try:
            reconnect.bind_node(self,node)
            with self._view_lock:
                if generation is None:
                    self._cancel.clear()
                elif self._cancel.is_set() or getattr(self,'_connection_generation',0)!=generation:
                    raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
                self._reset_observation()
                if linked_wallet is not None:
                    self._local_validator_wallet=(linked_wallet[0],linked_wallet[2],'VERIFYING')
                self.node=node
        except BaseException:
            node.close()
            raise
        reconnect.checkpoint(self)
        self._bind_operator_start(node)
        self._start_owned_observer(node)
        if linked_wallet is not None:
            self._start_local_validator_wallet(node,generation,*linked_wallet)
        reconnect.replica_handoff(self,node)
        self._revision+=1
        return self.snapshot()

    def _start_local_validator(self, args):
        from backend.gg_consensus_membership import validate_invite
        from backend import gg_local_testnet as testnet
        from backend.gg_local_testnet_worker import LocalTestnetTopology

        generation=args.get('expected_generation')
        if type(generation) is not int or getattr(self,'_connection_generation',0)!=generation:
            raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
        if self.node is not None:
            raise ValueError('GG_PROTOCOL_STOP_OWNED_NODE_FIRST')
        if 'testnet_root' in args and type(args['testnet_root']) is not str:
            raise ValueError('GG_LOCAL_TESTNET_ROOT')
        options={}
        if 'work_budget' in args:
            options['work_budget']=native_resources.work_budget_patch(args['work_budget'])
        root=testnet._root(args.get('testnet_root'))
        if testnet.live_owner(root) is not None:
            raise ValueError('GG_LOCAL_TESTNET_HELPER_ACTIVE')
        plan,settings,pin,invite=LocalTestnetTopology(root).validator_start(args.get('index'),args.get('genesis_hash'))
        account_name=plan['account_profiles'][0]
        request=None
        if 'mining' in args:
            mining=setup.validate_linked_wallet_mining(args['mining'],account_name)
            mining_start_delay_ns(mining['start_at_unix_ms'])
            request={'config':{**plan,'producer':True,'mining':mining},'operator':True,'extras':True,
                'linked_mining_account':(account_name,invite['account_key'])}
        # Switching an idle source releases only profiles this runtime owns.
        # The original stores remain protected by their existing exclusive locks.
        self.close()
        generation+=1  # close() cancels the previous connection intent.
        with self._view_lock:
            if getattr(self,'_connection_generation',0)!=generation:
                raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')
            self._connection_selection=None
            self._cancel.clear()
            if request is not None:self._mine_cancel.clear()
        directory=root/'data'/'goldgoblins'
        profile_name=plan['native_profile']
        self._local_validator_index=args['index']
        try:
            self.owner=NodeProfile.open(plan['owner_profile'],migrate=False,directory=directory/'dag-nodes')
            profile=self.validators[profile_name]=ValidatorProfile.open(profile_name,directory=directory/'consensus-validators')
            if (not profile.snapshot()['native_started'] or profile.anchor()!=pin
                    or validate_invite(profile.public_invite())!=invite
                    or profile.account_reference()!={'profile':account_name,'public_key':invite['account_key']}):
                raise ValueError('GG_LOCAL_TESTNET_VALIDATOR_SOURCE_CHANGED')
            linked_wallet=(account_name,directory/'financial-accounts',invite['account_key'])
            if vault.provider()!='WINDOWS_DPAPI':
                # A portable unlock belongs to the foreground operation and
                # is cleared when it returns.
                account=AccountProfile.open(account_name,directory=linked_wallet[1])
                self.accounts[account_name]=account
                if account.anchor()!=pin or account.public_address()!=linked_wallet[2]:
                    raise ValueError('GG_LOCAL_TESTNET_VALIDATOR_SOURCE_CHANGED')
                linked_wallet=None
            if testnet.live_owner(root) is not None:
                raise ValueError('GG_LOCAL_TESTNET_HELPER_ACTIVE')
            if request is not None:self._operator_start_request=request
            return self._start_native_node(profile,settings,generation=generation,linked_wallet=linked_wallet,**options)
        except BaseException:
            self.stop_node()
            raise
        finally:
            if request is not None and self._operator_start_request is request:self._operator_start_request=None

    def _start_local_validator_wallet(self,node,generation,name,directory,address):
        # The owned node already verified this exact build receipt and binary.
        # Account proof checks still run against that verifier and its stamp.
        binary,stamp=node.binary,node._stamp
        def current():
            return (self.node is node and self._connection_generation==generation and
                not self._cancel.is_set() and not node._stop_signal.is_set())

        def check():
            if not current():raise ValueError('GG_PROTOCOL_CONNECTION_CANCELLED')

        def replay_progress(done,total,*,payments=None):
            with self._view_lock:
                check()
                progress={'done':str(done),'total':str(total),'percent':100*done//total if total else None}
                if payments is not None:progress['payments']=payments
                self._local_validator_wallet=(name,address,'VERIFYING',progress)
                self._revision+=1

        def payment_replay_progress(batch,batches,done,total):
            replay_progress(batch-1,batches,payments={'batch':str(batch),'done':str(done),
                'total':str(total),'percent':100*done//total})

        def load():
            account=None
            try:
                check()
                account=AccountProfile.open(name,binary=binary,stamp=stamp,check=check,directory=directory,expected_anchor=node.anchor,
                    expected_address=address,replay_progress=replay_progress,payment_replay_progress=payment_replay_progress)
                if account.anchor()!=node.anchor or account.public_address()!=address:
                    raise ValueError('GG_LOCAL_TESTNET_VALIDATOR_SOURCE_CHANGED')
                # Shutdown signals cancellation before joining while it owns the
                # command lock. Check it while waiting and again at publication.
                while not self._control.acquire(timeout=.05):check()
                try:
                    with self._view_lock:
                        check()
                        if name in self.accounts or len(self.accounts)>=16:
                            raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
                        self.accounts[name]=account;account=None
                        self._local_validator_wallet=(name,address,'VERIFIED');self._revision+=1
                finally:self._control.release()
            except (OSError,ValueError,RuntimeError):
                with self._view_lock:
                    if current():self._local_validator_wallet=(name,address,'UNAVAILABLE');self._revision+=1
            finally:
                if account is not None:account.close()

        worker=threading.Thread(target=load,name='GG-validator-linked-wallet',daemon=True)
        try:worker.start()
        except RuntimeError:
            with self._view_lock:self._local_validator_wallet=(name,address,'UNAVAILABLE');self._revision+=1
        else:self._local_validator_wallet_thread=worker

    def _start_owned_observer(self,node,*,restore_path=None):
        # The node/worker are published before work. No command lock survives
        # into bootstrap IO, native inventory, full replay or SDK waits.
        node._foreground_cancel=self._cancel;node._recovering=True
        operator_record=self._operator_start_record
        node._recovery_progress_record=(node._node,{
            'schema':'gg.owned.recovery-observation.v1','phase':'STARTING','requested_role':node.role,
            'work_done':'0','processed_height':None,'verified_through':None,'last_error':'',
            'basis':'LOCAL_OWNED_NATIVE_PIPE_REPORT','node_ready':False,'full_original_audit_completed':False,
            'snapshot_trust_used':False,'certificate_is_network_liveness':False,
            'network_contact_asserted':False,'consensus_signing':False})
        def start_and_watch():
            startup_finished=threading.Event()

            def publish_startup():
                while not startup_finished.is_set() and self.node is node and not self._cancel.is_set():
                    try:
                        view=self.snapshot()
                        if (view['state']=='RECOVERING' and not startup_finished.is_set()
                                and self.node is node and not self._cancel.is_set()):
                            self._observation_sink(view)
                    except (OSError,ValueError,KeyError,RuntimeError):
                        # A transient presentation error cannot interrupt node startup.
                        pass
                    startup_finished.wait(1)

            try:
                if self._cancel.is_set() or self.node is not node:node.close();return
                publisher=None
                if self._observation_sink is not None:
                    reporter=threading.Thread(target=publish_startup,name='GG-protocol-startup-observer',daemon=True)
                    try:reporter.start()
                    except RuntimeError:pass
                    else:publisher=reporter
                try:
                    if restore_path is None:node.start()
                    else:node.restore_start(restore_path)
                finally:
                    # Finish publishing recovery before the first live observation.
                    startup_finished.set()
                    if publisher is not None:publisher.join()
                if self._cancel.is_set() or self.node is not node:node.close();return
                reconnect.replica_started(self,node)
                self._operator_process_started(node,operator_record)
                self._watch()
            except BaseException as error:
                try:node.close()
                except BaseException as stop_error:remember_cleanup_error(error,stop_error)
                self._operator_process_failed(node,operator_record,error)
                reconnect.replica_failed(self,node,error)
                if self.node is node:
                    with self._view_lock:self._error=self._code(error);self._revision+=1
            finally:node._recovering=False
        self._thread=threading.Thread(target=start_and_watch,name='GG-protocol-certificate-observer',daemon=True)
        try:self._thread.start()
        except BaseException as error:
            self._operator_process_failed(node,operator_record,error)
            node._recovering=False;node.close();self.node=None;self._thread=None;raise

    def _start_replica_restore(self,args):
        # Publish exact ownership under the command lock, then release it
        # before full replay. The existing owned observer thread performs the
        # finite handoff and continues its normal watch after real readiness.
        if not isinstance(args,dict) or set(args)!=COMMANDS['protocol.replica_restore_start']:
            raise ValueError('GG_PROTOCOL_COMMAND')
        with self._control:
            if self.node is not None:raise ValueError('GG_PROTOCOL_NODE_ALREADY_STARTED')
            self._cancel.clear()
            setup._owner(self,args['owner_profile'])
            profile=self.replicas.get(args['profile'])
            if profile is None:
                profile=ObserverProfile.open(args['profile']);self.replicas[args['profile']]=profile
            settings=validate_settings(read_public(args['settings_path'],16384));local_acceptance(profile.anchor(),settings)
            node=OwnedProtocolNode(profile,self._owned(),settings)
            if self._cancel.is_set():node.close();raise ValueError('GG_VALIDATOR_START_CANCELLED')
            self._reset_observation();self.node=node
            progress={'schema':'gg.owned.archive-start-observation.v1','phase':'STARTING',
                'processed_height':None,'verified_through':None,'last_error':'','basis':'LOCAL_OWNED_NATIVE_PIPE_REPORT',
                'node_ready':False,'full_original_audit_completed':False,'snapshot_trust_used':False,
                'certificate_is_network_liveness':False,'network_contact_asserted':False,'consensus_signing':False}
            node._restore_progress_record=(node._node,progress)
            self._start_owned_observer(node,restore_path=args['path'])
            self._revision+=1
            return self.snapshot()

    def _dispatch_light_pool_account(self,command,args,*,account_profile=None,review_binding=None,
            wait_error='GG_PROTOCOL_POOL_ACCOUNT_WAIT_TIMEOUT'):
        """Wait before admission without retaining a partial account/control lane."""
        from backend.gg_committee_history import legacy_usage
        from backend.gg_owned_public_verification import current
        args=dict(args);profile_name=args['account_profile'] if account_profile is None else account_profile
        node=self.node;owner=self.owner;account=self.accounts.get(profile_name)
        if type(node) is not LightProtocolNode or owner is None or account is None or node.owner is not owner:
            raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
        epoch=node._node;process=epoch.get('process');profile=node.profile
        if review_binding is not None:
            review_id,request=review_binding
            review=request.get('review')
        lifetimes=tuple((item,getattr(item,'_db',None),getattr(item,'_lease',None)) for item in (owner,profile,account))
        ownership=getattr(self._control,'_is_owned',None);borrowed_control=ownership() if callable(ownership) else True
        active=current();now=time.monotonic()
        if active is not None and active.node is not node:raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
        proof_deadline=active.deadline if active is not None else now+60
        wait_deadline=min(proof_deadline,now+_LIGHT_POOL_ADMISSION_SECONDS)
        def check_lane():
            if (self._cancel.is_set() or self.node is not node or self.owner is not owner
                    or node.owner is not owner or node.profile is not profile
                    or self.accounts.get(profile_name) is not account
                    or node._node is not epoch or epoch.get('process') is not process
                    or any(getattr(item,'_closed',True) or getattr(item,'_failed',True)
                        or getattr(item,'_db',None) is not database or getattr(item,'_lease',None)!=lease
                        or database is None or lease is None for item,database,lease in lifetimes)):
                raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            if review_binding is not None and (
                    getattr(self,'_payment_prepared',{}).get(review_id) is not request
                    or args.get('review_id')!=review_id or request.get('profile')!=profile_name
                    or request.get('account') is not account or request.get('node') is not node
                    or request.get('epoch') is not epoch or request.get('review') is not review):
                raise ValueError('GG_PAYMENT_SOURCE_CHANGED')
            if time.monotonic()>=wait_deadline:raise ValueError(wait_error)
            node._check_start()
            if active is not None:active.check()
        while True:
            check_lane();account_locked=account._lock.acquire(blocking=False);control_locked=False
            try:
                if account_locked:
                    control_locked=self._control.acquire(blocking=False)
                    if control_locked:
                        check_lane()
                        with legacy_usage(self._mark_legacy_verification),node.verification(deadline=proof_deadline):
                            return self._dispatch(command,args)
            finally:
                if control_locked:self._control.release()
                if account_locked:account._lock.release()
            # A nested caller may already own node/control locks. Only this
            # helper's reservations can be released before an account wait.
            if active is not None or borrowed_control:raise ValueError('GG_PROTOCOL_ACCOUNT_BUSY')
            check_lane();self._cancel.wait(min(.025,max(0,wait_deadline-time.monotonic())))

    @staticmethod
    def _post_owned_operation(node,account,raw,request,check,*,work_packet,producer_anchor):
        """Leave an operation unsent until owned TCP setup has succeeded."""
        claimed=False

        def work_window_reason():
            if work_packet is None:return None
            window=assess_work_window(work_packet,node.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=producer_anchor)
            return None if window['ready'] else window['reason']

        def claim_post():
            nonlocal claimed
            check()
            if reason:=work_window_reason():raise OperationSubmissionDeferred(reason)
            account.claim_operation_submission(raw)
            claimed=True
            check()
            if work_window_reason():raise ValueError('GG_PROTOCOL_OPERATION_WINDOW_EXPIRED_AFTER_CLAIM')

        response=node._rpc('broadcast_tx_sync',request,before_post=claim_post)
        if not claimed:raise ValueError('GG_PROTOCOL_OPERATION_BROADCAST_GUARD_NOT_RUN')
        return response

    def dispatch(self,command,args,*,_armed_start_ns=None,_armed_gpu=None):
        proof_commands={'protocol.account_open','protocol.account_observe','protocol.account_review',
            'protocol.registration_review','protocol.cancel_review','protocol.operation_review','protocol.holder_status','protocol.holder_review',
            'protocol.operation_submit','protocol.operation_outcome','protocol.proof','protocol.account_relay_status','protocol.recipient_check',
            'protocol.payment_prepare','protocol.payment_confirm','protocol.payment_status','protocol.payment_history',
            'protocol.wallet_prepare','protocol.wallet_renew_prepare','protocol.wallet_confirm','protocol.wallet_status',
            'protocol.wallet_open_saved','protocol.wallet_continue','protocol.wallet_policy',
            'protocol.pool_info'}
        proof_commands.update(governance_commands.PROOF_COMMANDS)
        proof_commands.update(participation.PROOF_COMMANDS)
        if command not in COMMANDS or not isinstance(args,dict) or set(args)-COMMANDS[command]:
            raise ValueError('GG_PROTOCOL_COMMAND')
        if command in explorer.COMMANDS:
            action=command.removeprefix('protocol.scan_')
            return explorer.query(self,'list' if action=='wallet' else action,args)
        if command=='protocol.proposal_observation':
            node=self._node()
            if type(node) is not OwnedProtocolNode:raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_UNAVAILABLE')
            result=node.proposal_work_observation()
            if self.node is not node or self._cancel.is_set():raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
            return result
        if command=='protocol.mine_stop':
            # Mining may hold the command lane until its next cancellation
            # check. Signal it before waiting for the synchronized snapshot.
            self._mine_cancel.set()
        if command=='protocol.reconnect':return reconnect.manual(self,args)
        if command=='protocol.connect':reconnect.explicit_connect(self,args)
        if (type(self.node) is LightProtocolNode and (command=='protocol.pool_info'
                or command=='protocol.pool_work_start' and 'expected_pool' in args)
                and args.get('account_profile') in self.accounts):
            return self._dispatch_light_pool_account(command,args)
        if type(self.node) is LightProtocolNode and command=='protocol.payment_prepare':
            frozen=dict(args);profile=frozen.get('profile')
            # An unopened account retains the ordinary public account-open path.
            if type(profile) is str and profile in self.accounts:
                return self._dispatch_light_pool_account(command,frozen,account_profile=profile,
                    wait_error='GG_PROTOCOL_PAYMENT_ACCOUNT_WAIT_TIMEOUT')
        if type(self.node) is LightProtocolNode and command=='protocol.payment_confirm':
            frozen=dict(args);identifier=frozen.get('review_id')
            if type(identifier) is str and re.fullmatch('[0-9a-f]{32}',identifier) is not None:
                request=getattr(self,'_payment_prepared',{}).get(identifier)
                if type(request) is dict and type(request.get('profile')) is str:
                    profile=request['profile']
                    if self.accounts.get(profile) is request.get('account') and request.get('account') is not None:
                        return self._dispatch_light_pool_account(command,frozen,account_profile=profile,
                            review_binding=(identifier,request),wait_error='GG_PROTOCOL_PAYMENT_ACCOUNT_WAIT_TIMEOUT')
        from backend.gg_committee_history import legacy_usage
        if command in ('protocol.work_renew_review','protocol.work_renew_confirm','protocol.work_renew_cancel'):
            # Renewal's one budget starts before the ordinary command lane.
            # Cancel forgets only its opaque review and also works after stop;
            # it cannot authorize a core, signer, worker or transport.
            deadline=time.monotonic()+15;node=self.node;owner=self.owner;epoch=getattr(node,'_node',None)
            cancelling=command=='protocol.work_renew_cancel'
            if command!='protocol.work_renew_review':
                identifier=args.get('review_id')
                if type(identifier) is not str or re.fullmatch('[0-9a-f]{32}',identifier) is None:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
            def check_lane():
                if not cancelling and (self._cancel.is_set()
                        or self.node is not node or self.owner is not owner or getattr(node,'_node',None) is not epoch):
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_STOPPED')
                if time.monotonic()>=deadline:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_DEADLINE')
            cancel=threading.Event() if cancelling else self._cancel
            while not self._control.acquire(blocking=False):
                check_lane();cancel.wait(min(.025,max(0,deadline-time.monotonic())))
            try:
                check_lane()
                with legacy_usage(self._mark_legacy_verification):
                    result=self._dispatch(command,args,renewal_deadline=deadline,renewal_check=check_lane)
                if command=='protocol.work_renew_confirm' and (result.get('renewal_recorded') is True
                        or result.get('state')=='WORK_RENEWAL_QUEUE_AUTHORIZED'):
                    # Preserve the disposition of this already journaled attempt
                    # even if its RPC response crossed the command deadline.
                    return result
                try:check_lane()
                except ValueError:
                    if command=='protocol.work_renew_review':self._work_renew_reviews.pop(result['review_id'],None)
                    raise
                return result
            finally:self._control.release()
        with self._control,legacy_usage(self._mark_legacy_verification):
            node=self.node
            if type(node) is LightProtocolNode and (command in proof_commands
                    or command=='protocol.operation_sign' and 'expected_review_id' in args
                    or command=='protocol.pool_work_start' and 'expected_pool' in args):
                account=self.accounts.get(args.get('profile',args.get('account_profile')))
                if command=='protocol.holder_wallet_confirm':
                    review=getattr(self,'_participation_reviews',{}).get(args.get('review_id'))
                    if review is not None and review['kind']=='holder':account=review['accounts'][0]
                if account is not None and not account._lock.acquire(blocking=False):
                    if command=='protocol.operation_submit':
                        # This is a local pre-admission lock miss, before any
                        # verification, work or claim. Remote errors are not
                        # evidence that another submission is safe.
                        return {'state':'WAIT_FOR_ACCOUNT_UNLOCK','broadcast_attempts':0,
                            'operation_executed_asserted':False}
                    # The sender owns this lock while gathering its proof and
                    # transferring originals. A status poll must keep showing
                    # that pending transfer, never cancel it or infer execution.
                    if command=='protocol.payment_status':
                        identifier=args.get('transaction_id')
                        if type(identifier) is not str or payments.wire.HASH.fullmatch(identifier) is None:
                            raise ValueError('GG_PAYMENT_TRANSACTION_ID')
                        record=getattr(self,'_payment_records',{}).get(identifier)
                        if record is not None and record.get('profile')==args.get('profile'):
                            result=payments._public(record)
                            if result['state'] not in ('APPLIED','REJECTED','CANCELLED'):
                                result.update(verification_pending=True,wait_reason='GG_PROTOCOL_ACCOUNT_BUSY')
                            return result
                    raise ValueError('GG_PROTOCOL_ACCOUNT_BUSY')
                try:
                    with node.verification():return self._dispatch(command,args)
                finally:
                    if account is not None:account._lock.release()
            if _armed_start_ns is not None:
                prepared={'_armed_gpu':_armed_gpu} if _armed_gpu is not None else {}
                return self._dispatch(command,args,_armed_start_ns=_armed_start_ns,**prepared)
            return self._dispatch(command,args)

    def _mark_legacy_verification(self):self._legacy_verification_used=True

    def _dispatch(self,command,args,*,renewal_deadline=None,renewal_check=None,_armed_start_ns=None,_armed_gpu=None):
        if command in pool_operator.COMMANDS:return pool_operator.dispatch(self,command,args)
        if command in participation.COMMANDS:return participation.dispatch(self,command,args)
        if command in join.COMMANDS:return join.dispatch(self,command,args)
        if command in host_pairing.COMMANDS:return host_pairing.dispatch(self,command,args)
        if command in ('protocol.work_renew_confirm','protocol.work_renew_cancel'):
            identifier=args.get('review_id')
            if type(identifier) is not str or re.fullmatch('[0-9a-f]{32}',identifier) is None:
                raise ValueError('GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
        if command=='protocol.work_renew_cancel':
            if renewal_check is not None:renewal_check()
            self._work_renew_reviews.pop(args['review_id'],None)
            return {'state':'CANCELLED','broadcast_attempts':0,'payments_executed_asserted':False}
        if command=='protocol.work_renew_review':
            node=self._node();owner=self._owned()
            if type(node) is not OwnedProtocolNode:raise ValueError('GG_PROTOCOL_FULL_NODE_REQUIRED')
            slot=args.get('producer_slot',0)
            if type(slot) is not int or slot not in (0,1):raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
            epoch=node._node;deadline=time.monotonic()+15 if renewal_deadline is None else renewal_deadline
            def check_renewal():
                if renewal_check is not None:renewal_check()
                if self._cancel.is_set() or self.node is not node or node._node is not epoch:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_STOPPED')
                if time.monotonic()>=deadline:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_DEADLINE')
                node._check_start()
            with self._producer_work_scope(node,check_renewal,cancel=self._cancel):
                if owner._meta.get('protocol_producer') is None:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED')
                candidate=self.producer if self.producer is not None else ProtocolProducer(owner,node)
                key=owner.descriptor()['public_keys'][slot+1]
                review=work_renewal.review(candidate,key,check=check_renewal,wait_for_certificate=self._cancel.wait,
                    inspect_queue=self._review_creator_queue_recovery)
            check_renewal()
            for identifier,(_,old,old_slot) in tuple(self._work_renew_reviews.items()):
                if old_slot==slot:self._work_renew_reviews.pop(identifier)
            if len(self._work_renew_reviews)>=2:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_CAPACITY')
            identifier=secrets.token_hex(16);result=dict(review.summary(),review_id=identifier,producer_slot=slot)
            check_renewal();self._work_renew_reviews[identifier]=(candidate,review,slot)
            return result
        if command=='protocol.work_renew_confirm':
            authorize_queue=args.get('authorize_queue',False)
            if type(authorize_queue) is not bool or authorize_queue and {'compute','attempts'} & args.keys():
                raise ValueError('GG_PROTOCOL_WORK_RENEWAL_QUEUE_MODE')
            compute=args.get('compute','CPU')
            if compute not in ('CPU','GPU','CPU_GPU'):raise ValueError('GG_PROTOCOL_MINING_COMPUTE')
            if (compute!='CPU' or authorize_queue) and self._mine_thread is not None and self._mine_thread.is_alive():
                raise ValueError('GG_PROTOCOL_WORK_ALREADY_RUNNING')
            request=self._work_renew_reviews.pop(args['review_id'],None)
            if request is None:raise ValueError('GG_PROTOCOL_WORK_RENEWAL_REVIEW_REQUIRED')
            producer,review,_=request;node=self._node();epoch=node._node;deadline=time.monotonic()+15 if renewal_deadline is None else renewal_deadline
            def check_renewal():
                if renewal_check is not None:renewal_check()
                if self._cancel.is_set() or self.node is not node or node._node is not epoch:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_STOPPED')
                if time.monotonic()>=deadline:
                    raise ValueError('GG_PROTOCOL_WORK_RENEWAL_DEADLINE')
                node._check_start()
            with self._producer_work_scope(node,check_renewal,cancel=self._cancel):
                if authorize_queue:
                    return work_renewal.authorize_queue(producer,review,self._review_creator_queue_recovery,check=check_renewal)
                options={}
                if compute!='CPU':
                    self._retire_gpu_search()
                    options['search_context']=self._gpu_nonce_search(compute,deadline,check_renewal)
                return work_renewal.confirm(producer,review,attempts=args.get('attempts',65536),
                    check=check_renewal,wait_for_certificate=self._cancel.wait,deadline=deadline,**options)
        if command=='protocol.wallet_ingress_install':
            node=self._node()
            if type(node) is not OwnedProtocolNode:raise ValueError('GG_PROTOCOL_FULL_NODE_REQUIRED')
            return wallet_ingress.install(self._owned(),node)
        if command in governance_commands.COMMANDS:return governance_commands.dispatch(self,command,args)
        if command in payments.COMMANDS:return payments.dispatch(self,command,args)
        if command in wallets.COMMANDS:return wallets.dispatch(self,command,args)
        if command=='protocol.replica_restore_start':return self._start_replica_restore(args)
        with self._control:
            if command not in COMMANDS or not isinstance(args,dict) or set(args)-COMMANDS[command]:raise ValueError('GG_PROTOCOL_COMMAND')
            if command=='protocol.pool_info':return pool_offer.inspect(self,args['account_profile'])
            if command.startswith('protocol.pool_') and command not in ('protocol.pool_work_start','protocol.pool_work_stop') or command=='protocol.worker_mine':return self._pool_command(command,args)
            name=args.get('profile')
            if command=='protocol.connections':return connections.choices()
            if command=='protocol.connection_save':return connections.save_plan(args)
            if command=='protocol.connection_settings':return connections.configure(args)
            if command=='protocol.connect':return connections.connect(self,args)
            if command=='protocol.local_validator_start':return self._start_local_validator(args)
            if command in setup.COMMANDS:return setup.dispatch(self,command,args)
            if command=='protocol.status':return self.snapshot()
            if command=='protocol.node_resources':
                if ('expected_epoch' in args or 'expected_revision' in args) and (
                        type(args.get('expected_epoch')) is not str or type(args.get('expected_revision')) is not int):
                    raise ValueError('GG_PROTOCOL_RESOURCES_SOURCE_CHANGED')
                if 'automatic' in args and type(args['automatic']) is not bool or 'budget' in args and type(args['budget']) is not dict:
                    raise ValueError('GG_DAG_RESOURCE_BUDGET')
                if self.node is None:
                    selected=native_resources.save_work_defaults(args.get('budget'),args.get('automatic'),ram_mib=args.get('ram_mib'),
                        expected_epoch=args.get('expected_epoch'),expected_revision=args.get('expected_revision'))
                    self._revision+=1
                    return {'state':'RESOURCES_SAVED','work_budget':selected}
                node,owner=self._local_resource_target('GG_PROTOCOL_RESOURCES_LOCAL_OWNER_REQUIRED')
                work=getattr(node,'work_budget',None)
                if work is None:raise ValueError('GG_PROTOCOL_RESOURCES_LOCAL_OWNER_REQUIRED')
                kernel=node.resource_observation().get('kernel') or {}
                group=kernel.get('group') or {}
                apply_cpu=None
                if kernel.get('verified') is True and group.get('verified') is True and group.get('provider')=='WINDOWS_JOB_OBJECT':
                    from backend.gg_native_process_policy import set_owner_cpu_percent
                    apply_cpu=lambda percent:set_owner_cpu_percent(owner,percent)
                selected=work.configure(args.get('budget'),automatic=args.get('automatic'),ram_mib=args.get('ram_mib'),expected_epoch=args.get('expected_epoch'),
                    expected_revision=args.get('expected_revision'),apply_cpu=apply_cpu)
                self._revision+=1
                return {'state':'RESOURCES_APPLIED','work_budget':selected}
            if command=='protocol.node_cpu':
                _,owner=self._local_resource_target('GG_PROTOCOL_CPU_LOCAL_OWNER_REQUIRED')
                from backend.gg_native_process_policy import set_owner_cpu_percent
                facts=set_owner_cpu_percent(owner,args.get('percent'))
                self._revision+=1
                return {'state':'CPU_LIMIT_APPLIED','cpu_rate_percent':facts['cpu_rate_percent']}
            if command=='protocol.traffic_status':
                node=self._node()
                if type(node) is not LightProtocolNode:raise ValueError('GG_PROTOCOL_LIGHT_REQUIRED')
                epoch=node._node;transport=node._transport;process=transport.process
                node._check_start()
                result=transport.traffic_observation()
                node._check_start()
                if self.node is not node or node._node is not epoch or node._transport is not transport or transport.process is not process:
                    raise ValueError('GG_PROTOCOL_TRAFFIC_SOURCE_CHANGED')
                return result
            if command=='protocol.run':
                config=read_public(args['path'],16384)
                fields={'schema','owner_profile','native_profile','role','settings_path','account_profiles','producer','mining'}
                extended={'pools','relay','account_submissions','pool_work'}
                version=config.get('schema') if isinstance(config,dict) else None
                operator=version=='gg.protocol.operator-start.v1'
                required=fields|extended|{'bootstrap_path'} if operator else fields|extended if version=='gg.protocol.local-start.v2' else fields
                if (not isinstance(config,dict) or version not in ('gg.protocol.local-start.v1','gg.protocol.local-start.v2','gg.protocol.operator-start.v1')
                        or set(config)!=required
                        or config['role'] not in ('VALIDATOR','REPLICA','LIGHT') or type(config['producer']) is not bool
                        or not isinstance(config['account_profiles'],list) or len(config['account_profiles'])>16
                        or any(type(value) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}',value)
                               for value in (config['owner_profile'],config['native_profile'],*config['account_profiles']))
                        or type(config['settings_path']) is not str or not 0<len(config['settings_path'])<=4096
                        or len(set(config['account_profiles']))!=len(config['account_profiles'])
                        or not operator and config['mining'] is not None and (not isinstance(config['mining'],dict)
                            or set(config['mining'])!={'producer_slot','duration_seconds'})):
                    raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                pools=config.get('pools',[]);relay=config.get('relay');submissions=config.get('account_submissions',[]);pool_work=config.get('pool_work')
                if (not isinstance(pools,list) or len(pools)>4 or not isinstance(submissions,list) or len(submissions)>16
                        or relay is not None and (not isinstance(relay,dict) or set(relay)-COMMANDS['protocol.relay_start'])
                        or pool_work is not None and (not isinstance(pool_work,dict) or set(pool_work)-COMMANDS['protocol.pool_work_start'])):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                for row in pools:
                    if (not isinstance(row,dict) or set(row)!={'pool','account_profile','operator','commission_bps','create'}
                            or type(row['pool']) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}',row['pool'])
                            or type(row['commission_bps']) is not int or not 0<=row['commission_bps']<=10000
                            or type(row['create']) is not bool or row['account_profile'] not in config['account_profiles']):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                    financial.account_address(row['operator'])
                if len({row['pool'] for row in pools})!=len(pools):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                for row in submissions:
                    if (not isinstance(row,dict) or set(row)-COMMANDS['protocol.submit_account'] or row.get('profile') not in config['account_profiles']
                            or type(row.get('producer_slot',0)) is not int or row.get('producer_slot',0) not in (0,1)
                            or type(row.get('transactions_per_block',5000)) is not int
                            or not 1<=row.get('transactions_per_block',5000)<=wire.MAX_PAYMENTS):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                if pool_work is not None and pool_work.get('account_profile') not in config['account_profiles']:raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                if config['role']=='LIGHT' and (pools or relay is not None):raise ValueError('GG_PROTOCOL_LIGHT_CANNOT_HOST_NATIVE_RELAY_OR_POOL')
                if not operator and config['mining'] is not None:
                    mining=config['mining']
                    if (not config['producer'] or type(mining['producer_slot']) is not int or mining['producer_slot'] not in (0,1)
                            or type(mining['duration_seconds']) is not int or not 1<=mining['duration_seconds']<=3600):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                if pool_work is not None and (config['role']!='LIGHT' or config['mining'] is not None):raise ValueError('GG_PROTOCOL_START_DOCUMENT')
                operator_pin=None;operator_bundle=None
                if operator:
                    setup.validate_operator_start(config)
                    if 'start_at_unix_ms' in (config['mining'] or {}):
                        mining_start_delay_ns(config['mining']['start_at_unix_ms'])
                    from backend import gg_protocol_provisioning
                    bootstrap_path=setup._relative(args['path'],config['bootstrap_path'])
                    operator_bundle=gg_protocol_provisioning.validate_bootstrap(setup.read_public(bootstrap_path))
                    operator_pin=operator_bundle['pin']
                if self.active:raise ValueError('GG_PROTOCOL_NODE_ALREADY_STARTED')
                if self.owner is None:self.dispatch('protocol.owner_open',{'profile':config['owner_profile']})
                elif self.owner.name!=config['owner_profile']:raise ValueError('GG_PROTOCOL_OWNER_ALREADY_OPEN')
                profile_command='protocol.validator_open' if config['role']=='VALIDATOR' else 'protocol.replica_open'
                self.dispatch(profile_command,{'profile':config['native_profile']})
                profile=(self.validators if config['role']=='VALIDATOR' else self.replicas)[config['native_profile']]
                pin=local_acceptance(profile.anchor())
                if operator_pin is not None and pin!=operator_pin:raise ValueError('GG_PROTOCOL_BOOTSTRAP_PROFILE_MISMATCH')
                account_names=list(config['account_profiles'])
                if config['role']=='VALIDATOR' and profile.account_reference() is not None:
                    account_name=profile.account_reference()['profile']
                    if account_name not in account_names:account_names.append(account_name)
                if len(account_names)>16:raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
                if config['role']!='LIGHT':
                    for account_name in account_names:
                        self.dispatch('protocol.account_open',{'profile':account_name});self.accounts[account_name].bind(pin)
                settings_path=Path(config['settings_path'])
                if not settings_path.is_absolute():settings_path=Path(args['path']).absolute().parent/settings_path
                settings=read_public(settings_path,16384)
                if config['role']=='LIGHT':
                    native_resources.resolve(settings.get('resources'))
                    endpoint({key:value for key,value in settings.items() if key!='resources'})
                    if config['producer'] or config['mining'] is not None:raise ValueError('GG_PROTOCOL_LIGHT_WORKER_START_SEPARATELY')
                else:local_acceptance(pin,settings)
                extras=bool(config['producer'] or pools or relay is not None or submissions or config['mining'] is not None or pool_work is not None)
                request={'config':deepcopy(config),'operator':operator,'extras':extras,'operator_bundle':deepcopy(operator_bundle)}
                self._cancel.clear()
                self._operator_start_request=request
                try:
                    if config['role']=='LIGHT':
                        from backend.gg_owned_public_verification import MAX_SECONDS
                        deadline=time.monotonic()+MAX_SECONDS
                        def check_wallet_start():
                            if self._cancel.is_set() or time.monotonic()>=deadline:
                                raise ValueError('GG_PROTOCOL_START_WALLET_TIMEOUT')
                        # Cold local journal replay needs the pinned SDK, but
                        # does not need live relay I/O. Finish it before the
                        # authenticated socket begins its idle timer.
                        for account_name in account_names:
                            check_wallet_start()
                            self._open_protocol_account(account_name,check=check_wallet_start).bind(pin)
                            check_wallet_start()
                        self.dispatch('protocol.light_start',{'profile':config['native_profile'],'settings_path':str(settings_path)})
                    else:self.dispatch('protocol.node_start',{'profile':config['native_profile'],'role':config['role'],'settings_path':str(settings_path)})
                    # The real start path bound its record before its worker.
                    # Do not overwrite fast worker success/failure here.
                    return self.snapshot()
                except BaseException as error:
                    with self._view_lock:
                        stopped=self._cancel.is_set()
                        self._operator_pending=None;self._operator_start_state='STOPPED' if stopped else 'FAILED'
                        self._operator_start_error='' if stopped else self._code(error)
                    self.stop_node();raise
                finally:
                    if self._operator_start_request is request:self._operator_start_request=None
            if command.startswith('protocol.owner_'):
                if self.owner is not None:raise ValueError('GG_PROTOCOL_OWNER_ALREADY_OPEN')
                if command=='protocol.owner_create':
                    self.owner=NodeProfile.create(name,{'label':args['label'],'host':args['host'],'port':args['port'],'allowed_cidr':args['allowed_cidr'],
                        'trusted_coordinator':None,'allow_test_tokens':False,'allow_dag_transactions':True,'bootstrap':None,'node_role':'producer'})
                else:self.owner=NodeProfile.open(name)
                return {'state':'OWNER_OPEN','profile':self.owner.snapshot(),'public_keys':self.owner.descriptor()['public_keys']}
            if command=='protocol.validator_create':
                if name in self.validators:raise ValueError('GG_PROTOCOL_PROFILE_ALREADY_OPEN')
                if args.get('owner_profile') is not None:setup._owner(self,args['owner_profile'])
                account_name=args.get('account_profile') or ('gov_'+name if len(name)<=28 else 'gov_'+name[:19]+'_'+hashlib.sha256(name.encode()).hexdigest()[:8])
                if account_name not in self.accounts:
                    if account_profile_path(account_name).exists():self.dispatch('protocol.account_open',{'profile':account_name})
                    else:self.dispatch('protocol.account_create',{'profile':account_name,'label':'Governance '+name})
                profile=ValidatorProfile.create_for_protocol(name,self._owned(),label=args['label'],p2p_port=args['p2p_port'],account=self.accounts[account_name]);self.validators[name]=profile;return profile.public_invite()
            if command=='protocol.validator_open':
                if name not in self.validators:self.validators[name]=ValidatorProfile.open(name)
                return self.validators[name].public_invite()
            if command=='protocol.validator_bind':
                pin=local_acceptance(read_public(args['pin_path']));context=read_public(args['membership_context_path']) if args.get('membership_context_path') else None
                profile=self.validators.get(name)
                if profile is None:raise ValueError('GG_PROTOCOL_VALIDATOR_OPEN_REQUIRED')
                profile.bind_protocol(pin,membership_context=context,account=self._governance_account(profile));return profile.snapshot()
            if command=='protocol.replica_create':
                if name in self.replicas:raise ValueError('GG_PROTOCOL_PROFILE_ALREADY_OPEN')
                self.replicas[name]=ObserverProfile.create_for_protocol(name,self._owned(),local_acceptance(read_public(args['pin_path'])),label=args['label']);return self.replicas[name].snapshot()
            if command=='protocol.replica_open':
                if name not in self.replicas:self.replicas[name]=ObserverProfile.open(name)
                return self.replicas[name].snapshot()
            if command=='protocol.light_start':
                if self.node is not None:raise ValueError('GG_PROTOCOL_NODE_ALREADY_STARTED')
                if self._codec_pending_light is not None or self._codec_client is not None:raise ValueError('GG_PROTOCOL_CODEC_STOP_PENDING')
                profile=self.replicas.get(name)
                if profile is None:raise ValueError('GG_PROTOCOL_PROFILE_OPEN_REQUIRED')
                local_acceptance(profile.anchor());attempt=object();node=None
                with self._codec_lock:self._codec_start_attempt=attempt
                try:
                    node=LightProtocolNode(profile,self._owned(),read_public(args['settings_path'],16384),
                        binary=getattr(self,'_payment_relay_binary',None),stamp=getattr(self,'_payment_relay_stamp',None),
                        persist_headers=not getattr(self,'_payment_relay_nonpersist_headers',False))
                    with self._codec_lock:
                        reconnect.bind_node(self,node)
                        self._codec_pending_light=node
                        if self._codec_start_attempt is not attempt:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
                    reconnect.checkpoint(self)
                    node.start()
                    self._bind_codec(node,node._transport,attempt=attempt,client=True)
                    self._reset_observation()
                    with self._codec_lock:
                        if self._codec_start_attempt is not attempt:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
                        self.node=node;self._cancel.clear()
                    reconnect.checkpoint(self)
                    self._bind_operator_start(node)
                    self._operator_process_started(node,self._operator_start_record)
                    if not getattr(self,'_payment_relay_transport_only',False):
                        self._thread=threading.Thread(target=self._watch,name='GG-light-certificate-observer',daemon=True);self._thread.start()
                    with self._codec_lock:
                        if self._codec_start_attempt is not attempt:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
                        self._codec_pending_light=None
                    return self.snapshot()
                except BaseException:
                    self._cancel.set();self._codec_start_attempt=None;self._invalidate_codec(client=True)
                    if node is None:raise
                    node.request_stop()
                    watcher=self._thread
                    if watcher is not None and watcher is not threading.current_thread():
                        watcher.join(8)
                        if watcher.is_alive():
                            if self.node is None:self.node=node
                            raise ValueError('GG_PROTOCOL_WORK_STOP_PENDING')
                    try:node.close();self._retire_codec(client=True)
                    except BaseException:
                        if self.node is None:self.node=node
                        raise
                    if self.node is node:self.node=None
                    self._codec_pending_light=None;raise
            if command=='protocol.relay_start':
                node=self._node()
                if type(node) is not OwnedProtocolNode:raise ValueError('GG_PROTOCOL_FULL_NODE_REQUIRED')
                if self._relay is not None or self._codec_server is not None or self._codec_pending_relay is not None or self._codec_relay_attempt is not None:raise ValueError('GG_PROTOCOL_RELAY_ALREADY_STARTED')
                policy={'accept_operations':args.get('accept_operations',False),'accept_accounts':args.get('accept_accounts',False),'pool':args.get('pool'),'producer_slot':args.get('producer_slot',0),'share_target':args.get('share_target')}
                if type(policy['accept_operations']) is not bool or type(policy['accept_accounts']) is not bool or type(policy['producer_slot']) is not int or policy['producer_slot'] not in (0,1):raise ValueError('GG_PROTOCOL_RELAY_POLICY')
                if 'auto_forward' in args:
                    if type(args['auto_forward']) is not bool or not policy['accept_accounts']:
                        raise ValueError('GG_PROTOCOL_RELAY_POLICY')
                    policy['auto_forward']=args['auto_forward']
                base_allowed=deepcopy(args['allowed_peer_keys'])
                allowed=host_pairing.merge_allowed(self,node,base_allowed)
                if policy['pool'] is not None and (policy['pool'] not in self.pools or self.producer is None):raise ValueError('GG_PROTOCOL_POOL_OPEN_REQUIRED')
                if policy['accept_accounts']:
                    if self.producer is None:raise ValueError('GG_PROTOCOL_PRODUCER_OPEN_REQUIRED')
                    owner=self._owned()
                    book=self._inbox
                    if book is not None:
                        if (book.owner is not owner or owner._lease is None or book.anchor!=node.anchor
                                or book.binary!=node.binary or book.stamp!=node._stamp):
                            raise ValueError('GG_PROTOCOL_INBOX_SOURCE_CHANGED')
                        book._check_path()
                    self.producer.reconcile(owner.descriptor()['public_keys'][policy['producer_slot']+1])
                    if book is None:
                        self._inbox=inbox.ProtocolInbox(owner,node.anchor,binary=node.binary,stamp=node._stamp)
                    # A transport restart keeps the document objects held by
                    # the creator drains. Full node stop releases both.
                    self._schedule_inbox()
                if policy['share_target'] is not None:protocol._hash(policy['share_target'])
                key=node.profile.native_signers()[1] if node.role=='VALIDATOR' else node.profile.native_node_signer()
                retry_until=time.monotonic()+4
                while True:
                    with self._codec_lock:
                        if self._cancel.is_set():raise ValueError('GG_PROTOCOL_RELAY_TARGET_STOPPED')
                        self._relay_policy=policy;session=object();self._relay_session=session
                        relay,attempt=self._new_codec_relay(node,session);self._relay=relay;self._codec_pending_relay=relay
                    try:
                        try:
                            self._codec_relay_fence(attempt)
                            ProofTransportServer.__init__(relay,key,node.anchor,args['host'],args['port'],allowed,lambda peer,request,s=session:self._relay_request(node,peer,request,s),binary=node.binary,stamp=node._stamp,owner=node.owner,profile=node.profile,resources=native_resources.current(node))
                        finally:
                            with self._codec_lock:attempt.constructing=False
                        with self._codec_lock:
                            self._codec_relay_fence(attempt)
                            self._bind_codec(node,relay,session=session)
                            self._codec_relay_fence(attempt)
                            self._codec_pending_relay=None
                            self._relay_config={'host':args['host'],'port':args['port'],'base_allowed':base_allowed,**deepcopy(policy)}
                            self._host_relay_unavailable=''
                            return {'state':'AUTHENTICATED_PROOF_RELAY_STARTED','endpoint':{'host':args['host'],'port':args['port'],'server_key':key.pubkey().hex()},'policy':deepcopy(policy)}
                    except BaseException as error:
                        # A concurrent profile observation can deny the initial
                        # reservation. Retry construction after exact cleanup,
                        # keeping the already validated inbox for this command.
                        busy=(isinstance(error,ValueError) and str(error)=='GG_NATIVE_PIPE_OWNER_BUSY'
                              and attempt.process is None and relay.process is None and not attempt.cancelled)
                        self._close_failed_codec_relay(relay)
                        remaining=retry_until-time.monotonic()
                        if not busy or remaining<=0 or self._cancel.wait(min(.025,remaining)):raise
                        if time.monotonic()>=retry_until:raise
            if command=='protocol.relay_stop':
                with self._codec_lock:
                    self._relay_session=None;self._relay_policy=None;self._invalidate_codec(server=True)
                    if self._codec_relay_attempt is not None:self._codec_relay_attempt.cancelled=True
                forward=self._inbox_forwarding_thread
                if forward is not None and forward.is_alive():
                    self._mine_cancel.set();forward.join(8)
                    if forward.is_alive():raise ValueError('GG_PROTOCOL_WORK_STOP_PENDING')
                self._inbox_forwarding_thread=None
                relay=self._relay
                if relay is not None:
                    relay.close()
                    if (self._codec_server is not None or self._codec_pending_relay is relay) and not self._codec_transport_retired(relay):
                        raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
                    self._retire_codec(server=True)
                    self._release_codec_relay_attempt(relay)
                    if self._relay is relay:self._relay=None
                    if self._codec_pending_relay is relay:self._codec_pending_relay=None
                return self.snapshot()
            if command=='protocol.transfer_wait':
                timeout=args.get('timeout_seconds',300)
                if type(timeout) is not int or not 1<=timeout<=300:raise ValueError('GG_PROTOCOL_TRANSFER_WAIT_LIMIT')
                thread=self._transfers.get(name)
                if thread is not None:thread.join(timeout)
                return deepcopy(self._relay_views.get(name,{'state':'NO_TRANSFER_STARTED','payments_executed_asserted':False}))
            if command=='protocol.account_relay_status':
                account=self.accounts[name];node=self._node();view=self._relay_views.get(name,{});identifier=view.get('document_hash')
                if node.role!='LIGHT' or identifier is None:return deepcopy(view)
                response=node._call({'method':'account_status','document_hash':identifier})
                if not isinstance(response,dict) or response.get('state') not in ('DURABLE_RECEIVER_ORIGINALS','NONCES_CONSUMED_OUTCOME_UNRESOLVED','NOT_RETAINED_CHECK_ACCOUNT_PROOF_OR_RESUBMIT'):raise ValueError('GG_PROTOCOL_RELAY_STATUS')
                with account._lock:account.remember_account(node.selected_proof('account',account.public_address()))
                return {'receiver_state':response['state'],'receiver_paused_nonce':response.get('receiver_paused_nonce'),'account':account.snapshot(),
                    'verification_scope':'SDK_ACCOUNT_PROOF_WITH_SEPARATE_RECEIVER_QUEUE_REPORT','payments_executed_asserted':False}
            if command=='protocol.pool_work_start':
                node=self._node()
                if node.role!='LIGHT':raise ValueError('GG_PROTOCOL_LIGHT_WORKER_REQUIRED')
                account=self.accounts[args['account_profile']]
                if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
                duration=args.get('duration_seconds',60);attempts=args.get('attempts',65536)
                if type(duration) is not int or not 1<=duration<=3600 or type(attempts) is not int or not 1<=attempts<=2**20:raise ValueError('GG_PROTOCOL_WORK_DURATION_OR_ATTEMPTS')
                if self._mine_thread is not None and self._mine_thread.is_alive():raise ValueError('GG_PROTOCOL_WORK_ALREADY_RUNNING')
                work_args=(account,duration,attempts)
                if 'expected_pool' in args:
                    expected_pool=pool_offer.expected_hash(args['expected_pool']);review=pool_offer.inspect(self,args['account_profile'])
                    if review['offer_hash']!=expected_pool:raise ValueError('GG_POOL_OFFER_CHANGED')
                    work_args=(*work_args,expected_pool)
                self._mine_cancel.clear();self._mine_error='';self._mine_thread=threading.Thread(target=self._pool_work,args=work_args,name='GG-light-pool-work',daemon=True);self._mine_thread.start();return self.snapshot()
            if command=='protocol.pool_work_stop':self._mine_cancel.set();return self.snapshot()
            if command=='protocol.node_start':
                if self.node is not None:raise ValueError('GG_PROTOCOL_NODE_ALREADY_STARTED')
                role=args['role']
                if role not in ('VALIDATOR','REPLICA'):raise ValueError('GG_PROTOCOL_NODE_ROLE')
                profile=(self.validators if role=='VALIDATOR' else self.replicas).get(name)
                if profile is None:raise ValueError('GG_PROTOCOL_PROFILE_OPEN_REQUIRED')
                return self._start_native_node(profile,read_public(args['settings_path'],16384))
            if command=='protocol.node_stop':self.stop_node();return self.snapshot()
            if command=='protocol.poll':return self._poll()
            if command=='protocol.account_create':
                if self._local_validator_wallet and name==self._local_validator_wallet[0]:raise ValueError('GG_PROTOCOL_PROFILE_ALREADY_OPEN')
                if name in self.accounts:raise ValueError('GG_PROTOCOL_PROFILE_ALREADY_OPEN')
                if len(self.accounts)>=16:raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
                self.accounts[name]=AccountProfile.create(name,label=args['label']);return self.accounts[name].snapshot()
            if command=='protocol.account_open':
                return self._open_protocol_account(name).snapshot()
            if command=='protocol.account_bind':return self.accounts[name].bind(local_acceptance(read_public(args['pin_path'])))
            if command=='protocol.account_observe':
                account=self.accounts[name];account.remember_account(self._node().selected_proof('account',account.public_address()));return account.snapshot()
            if command=='protocol.recipient_check':
                from backend.gg_protocol_recipients import check
                return check(self,args['address'],proof_path=args.get('proof_path'))
            if command=='protocol.account_review':
                account=self.accounts[name];review=account.review(read_public(args['payments_path'],32*1024*1024),self._node().selected_proof('account',account.public_address()))
                self._cancellation_reviews.pop(name,None)
                self.reviews[name]=review;return review.summary()
            if command=='protocol.account_sign':
                review=self.reviews.pop(name,None)
                if review is None:raise ValueError('GG_ACCOUNT_REVIEW_REQUIRED')
                raw=self.accounts[name].sign(review,check=self._check_journal);return {'state':'DURABLE_SIGNED_ORIGINALS','bytes':len(raw),'payments_executed_asserted':False}
            if command=='protocol.holder_status':
                account=self.accounts[name];node=self._node()
                if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
                address=account.public_address()
                packet=operations.holder_packet(node,address,{'namespace':'holder_fees','key':address})
                return operations.holder_balance(packet,node.anchor,address,binary=node.binary,stamp=node._stamp)
            if command in ('protocol.registration_review','protocol.operation_review','protocol.cancel_review','protocol.holder_review'):
                account=self.accounts[name];node=self._node()
                if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
                with account._lock:
                    address=account.public_address()
                    if command=='protocol.cancel_review':
                        packet=node.selected_proof('account',address)
                        review=account.review_cancellation(packet,max_fee=args.get('max_fee_atomic'))
                    else:
                        if command=='protocol.registration_review':
                            invite=operations.make_producer_invite(self._owned(),node.profile,node.anchor,args.get('producer_slot',0),account.public_address(),label=args['label'],platform=args['platform'])
                            selector={'namespace':'producers','key':invite['body']['producer_key']}
                            found=node.selected_proof('registry',selector)
                            if protocol.verify_selected(found,node.anchor,registry=selector,binary=node.binary,stamp=node._stamp)['financial_registry_exists']:raise ValueError('GG_PRODUCER_ALREADY_REGISTERED')
                            intent={'producer':invite}
                        elif command=='protocol.holder_review':
                            amount=args.get('amount_atomic')
                            wire.counter(amount,positive=True,maximum=operations.MAX_COUNTER)
                            intent={'holder_claim':{'schema':operations.HOLDER_CLAIM,'amount_atomic':amount}}
                        else:intent=read_public(args['intent_path'],128*1024)
                        core=node.certified_state() if 'committee' in intent or 'upgrade' in intent else None
                        packet=(operations.holder_packet(node,address,{'namespace':'holder_fees','key':address})
                                if 'holder_claim' in intent else node.selected_proof('account',address))
                        review=account.review_operation(intent,packet,max_fee=args.get('max_fee_atomic'),committee_packet=core)
                self.reviews[name]=review;summary=review.summary()
                if summary['kind']=='cancel':
                    identifier=secrets.token_hex(16)
                    self._cancellation_reviews[name]=(identifier,review,node,node._node,self.owner,account,
                        getattr(self,'_connection_generation',0))
                    return dict(summary,review_id=identifier,replaces=unpack(review._intent)['cancel']['replaces'])
                self._cancellation_reviews.pop(name,None)
                return summary
            if command=='protocol.operation_sign':
                review=self.reviews.get(name)
                if review is None:raise ValueError('GG_ACCOUNT_REVIEW_REQUIRED')
                account=self.accounts[name]
                if 'expected_review_id' in args or review.summary().get('kind')=='cancel':
                    return self._sign_reviewed_cancellation(name,account,review,args.get('expected_review_id'))
                self.reviews.pop(name)
                raw=account.sign_operation(review,check=self._check_journal)
                return {'state':'DURABLE_SIGNED_PROTOCOL_AUTHORIZATION','bytes':len(raw),'operation_executed_asserted':False}
            if command=='protocol.committee_sign':
                profile=self.validators[name];node=self._node();consent=args.get('consent',False)
                if type(consent) is not bool:raise ValueError('GG_PROTOCOL_COMMITTEE_SIGN_MODE')
                governance=self._governance_account(profile)
                if governance is not None:governance.bind(node.anchor)
                return operations.sign_committee(profile,self._owned(),read_public(args['intent_path'],128*1024),node.certified_state(),node.anchor,
                    consent=consent,account_profile=governance,binary=node.binary,stamp=node._stamp)
            if command=='protocol.operation_submit':
                account=self.accounts[name];node=self._node()
                expected_authorization=protocol._hash(args['expected_authorization']) if 'expected_authorization' in args else None
                attempts=args.get('attempts',65536)
                if type(attempts) is not int or not 1<=attempts<=2**20:raise ValueError('GG_PROTOCOL_WORK_ATTEMPTS')
                if type(node) is OwnedProtocolNode:
                    try:node.check_broadcast_ready()
                    except ValueError as error:
                        if str(error)!='GG_PROTOCOL_NODE_CATCHING_UP':raise
                        return {'state':'WAIT_FOR_NODE_SYNC','broadcast_attempts':0,'operation_executed_asserted':False}
                with account._lock:
                    raw=account.pending_authorization(node.selected_proof('account',account.public_address()))
                    if raw is None:return {'state':'NO_PENDING_PROTOCOL_AUTHORIZATION','operation_executed_asserted':False}
                    status=account.operation_submission_status(raw)
                    if status['state']!='UNSENT':
                        raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED' if status['state']=='ATTEMPTED'
                                         else 'GG_ACCOUNT_OPERATION_SUBMISSION_REVIEW_REQUIRED')
                    original=operations.decode_authorization(raw,node.anchor)
                    if expected_authorization is not None and operations.authorization_id(original['fee'])!=expected_authorization:
                        raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ORIGINAL_MISMATCH')
                    registration='producer' in original['intent'];wallet='wallet' in original['intent']
                    epoch=node._node;operation_until=time.monotonic()+60
                    def check_operation():
                        if self._cancel.is_set() or self.node is not node or node._node is not epoch:
                            raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                        if time.monotonic()>=operation_until:raise ValueError('GG_PROTOCOL_OPERATION_WORK_DEADLINE')
                        node._check_start()
                    core=node.certified_state();state=core['state']['protocol']
                    if registration or wallet:
                        window=assess_work_window(core,node.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=not wallet)
                        if not window['ready']:
                            return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':window['reason'],'broadcast_attempts':0,'operation_executed_asserted':False}
                    anchor=original['intent']['wallet'] if wallet else None
                    cursor_key=(operations.authorization_id(original['fee']),state['economics']['next_epoch'],
                        anchor['anchor_height'] if wallet else state['work_anchor_height'],
                        anchor['anchor_root'] if wallet else state['work_anchor_root'])
                    cursor=self._operation_cursors.get(cursor_key,(0,False))
                    if cursor[1]:raise ValueError('GG_PROTOCOL_WORK_NONCE_SPACE_EXHAUSTED')
                    worker=account._key if wallet else self._owned().signers()[0] if registration else None
                    remaining=min(attempts,2**64-cursor[0])
                    operation,next_nonce,exhausted=operations.assemble(raw,core,node.anchor,worker=worker,start=cursor[0],attempts=remaining,
                        check=check_operation,binary=node.binary,stamp=node._stamp)
                    self._operation_cursors[cursor_key]=(next_nonce,exhausted)
                    while len(self._operation_cursors)>128:self._operation_cursors.pop(next(iter(self._operation_cursors)))
                    if operation is None:return {'state':'WORK_ATTEMPTS_FINISHED','nonce_space_exhausted':exhausted,'operation_executed_asserted':False}
                    if registration:
                        solution=operation['producer']['work']
                        expected=operations.registration_work_job(original,core,node.anchor,worker.pubkey().hex())
                        if solution.get('job')!=expected or not economy.verify_work(expected,solution,int(core['state']['height'])).network_work:
                            raise ValueError('GG_MINING_WORK_INVALID')
                    if wallet:
                        solution=operation['wallet']['work']
                        expected=operations.wallet_registration_work_job(original,core,node.anchor,worker.pubkey().hex())
                        if solution.get('job')!=expected or not economy.verify_work(expected,solution,int(core['state']['height'])).network_work:
                            raise ValueError('GG_MINING_WORK_INVALID')
                    # Re-read both account and SDK state after local work. A
                    # consumed authorization cannot be refreshed or claimed;
                    # a changed work window remains provably UNSENT.
                    raw_now=account.pending_authorization(node.selected_proof('account',account.public_address()))
                    if raw_now!=raw:raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ORIGINAL_MISMATCH')
                    status=account.operation_submission_status(raw)
                    if status['state']!='UNSENT':
                        raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED' if status['state']=='ATTEMPTED'
                                         else 'GG_ACCOUNT_OPERATION_SUBMISSION_REVIEW_REQUIRED')
                    holder=original['intent'].get('holder_claim')
                    if holder is not None:
                        address=account.public_address()
                        fresh=operations.holder_packet(node,address,{'namespace':'holder_fees','key':address})
                        operations.verify_holder_claim(holder,fresh,node.anchor,address,binary=node.binary,stamp=node._stamp)
                    else:fresh=node.certified_state()
                    if registration or wallet:
                        window=assess_work_window(fresh,node.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=not wallet)
                        if not window['ready']:
                            return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':window['reason'],'broadcast_attempts':0,'operation_executed_asserted':False}
                    if registration:
                        current=operations.registration_work_job(original,fresh,node.anchor,worker.pubkey().hex())
                        if current!=expected or not int(current['state_height'])<=fresh['state']['height']<=int(current['expires_height']):
                            return {'state':'STALE_WORK_NOT_BROADCAST','broadcast_attempts':0,'operation_executed_asserted':False}
                    if wallet:
                        current=operations.wallet_registration_work_job(original,fresh,node.anchor,worker.pubkey().hex())
                        if current!=expected or not int(current['state_height'])<=fresh['state']['height']+1<=int(current['expires_height']):
                            return {'state':'STALE_WORK_NOT_BROADCAST','broadcast_attempts':0,'operation_executed_asserted':False}
                    commitment=fresh['state']['financial_dag'];batch={'blocks':[],'operations':[operation],'genesis_hash':node.anchor['genesis_hash'],
                        'previous':operations._digest(protocol.financial.DOMAIN+b'DAG-COMMITMENT\0',commitment),'schema':'gg.financial-dag.batch.v2',
                        'sequence':str(int(commitment['checkpoint'])+1),'source_hash':protocol.financial.source_hash(node.anchor['genesis']['financial_dag'])}
                    request=pack(batch)
                    check_operation()
                    if type(node) is LightProtocolNode:
                        try:response=node.submit_operation(request,account)
                        except OperationSubmissionDeferred as deferred:
                            if account.operation_submission_status(raw)['state']!='UNSENT':raise
                            return deferred.result()
                        except ValueError as error:
                            if (str(error)!='GG_PROTOCOL_NODE_CATCHING_UP'
                                    or account.operation_submission_status(raw)['state']!='UNSENT'):raise
                            return {'state':'WAIT_FOR_NODE_SYNC','broadcast_attempts':0,'operation_executed_asserted':False}
                    else:
                        owned_node=type(node) is OwnedProtocolNode
                        if owned_node:
                            try:node.check_broadcast_ready()
                            except ValueError as error:
                                if str(error)!='GG_PROTOCOL_NODE_CATCHING_UP':raise
                                return {'state':'WAIT_FOR_NODE_SYNC','broadcast_attempts':0,'operation_executed_asserted':False}
                        if registration or wallet:
                            # Verify current work before preparing the socket.
                            # The POST callback uses the captured certificate.
                            fresh=node.certified_state()
                            window=assess_work_window(fresh,node.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=not wallet)
                            if not window['ready']:return OperationSubmissionDeferred(window['reason']).result()
                            current=(operations.wallet_registration_work_job if wallet else operations.registration_work_job)(
                                original,fresh,node.anchor,worker.pubkey().hex())
                            execution_height=fresh['state']['height']+(1 if wallet else 0)
                            if current!=expected or not int(current['state_height'])<=execution_height<=int(current['expires_height']):
                                return OperationSubmissionDeferred().result()
                            # The DAG envelope must still point at the
                            # certified checkpoint used to assemble it.
                            commitment=fresh['state']['financial_dag']
                            if (batch['previous']!=operations._digest(protocol.financial.DOMAIN+b'DAG-COMMITMENT\0',commitment)
                                    or batch['sequence']!=str(int(commitment['checkpoint'])+1)):
                                return OperationSubmissionDeferred().result()
                        if owned_node:
                            try:
                                response=self._post_owned_operation(node,account,raw,request,check_operation,
                                    work_packet=fresh if registration or wallet else None,producer_anchor=not wallet)
                            except OperationSubmissionDeferred as deferred:
                                if account.operation_submission_status(raw)['state']!='UNSENT':raise
                                return deferred.result()
                        else:
                            account.claim_operation_submission(raw)
                            response=node._rpc('broadcast_tx_sync',request)
                    return operations.operation_submission_result(response)
            if command=='protocol.operation_outcome':
                account=self.accounts[name];node=self._node();raw=account.original(args.get('batch_number'));original=operations.decode_authorization(raw,node.anchor)
                address=account.public_address();selector=operations.receipt_selector(address,original['fee']['body']['nonce'])
                packet=(operations.holder_packet(node,address,selector) if 'holder_claim' in original['intent']
                        else node.selected_proof('registry',selector))
                result=operations.outcome(raw,packet,node.anchor,binary=node.binary,stamp=node._stamp)
                if credit:=result.get('holder_credit'):
                    with self._view_lock:
                        if self.node is node and self.accounts.get(name) is account:
                            key=credit['genesis_hash'],credit['receipt_key']
                            previous=self._holder_credit_views.get(key)
                            if previous is None or previous['certificate_height']<=credit['certificate_height']:
                                observed_at=previous['observed_at'] if previous else time.time()
                                self._holder_credit_views[key]={**credit,'observed_at':observed_at}
                            while len(self._holder_credit_views)>32:
                                self._holder_credit_views.pop(next(iter(self._holder_credit_views)))
                            self._revision+=1
                return result
            if command=='protocol.producer_open':
                if self.producer is None:self.producer=ProtocolProducer(self._owned(),self._node())
                return {'state':'PROTECTED_PRODUCER_OPEN','public_keys':self.owner.descriptor()['public_keys'][1:]}
            if command=='protocol.submit_account' and self._node().role=='LIGHT':
                account=self.accounts[name];thread=self._transfers.get(name)
                if thread is not None and thread.is_alive():return deepcopy(self._relay_views.get(name,{'state':'TRANSFER_RUNNING','payments_executed_asserted':False}))
                if sum(thread.is_alive() for thread in self._transfers.values())>=2:raise ValueError('GG_PROTOCOL_TRANSFER_LIMIT')
                self._relay_views[name]={'state':'TRANSFER_STARTED','payments_executed_asserted':False}
                transfer_args=(account,) if 'batch_number' not in args else (account,args['batch_number'])
                thread=threading.Thread(target=self._transfer_account,args=transfer_args,name='GG-protected-account-transfer',daemon=True);self._transfers[name]=thread;thread.start()
                return deepcopy(self._relay_views[name])
            if command in ('protocol.produce_empty','protocol.submit_account','protocol.mine_start'):
                if self.producer is None:raise ValueError('GG_PROTOCOL_PRODUCER_OPEN_REQUIRED')
                slot=args.get('producer_slot',0)
                if type(slot) is not int or slot not in (0,1):raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
                key=self.owner.descriptor()['public_keys'][slot+1]
                if command!='protocol.mine_start' and getattr(self,'_mine_shared_key',None)==key:
                    raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                if command=='protocol.produce_empty':return self.producer.produce(key,[])
                if command=='protocol.submit_account':
                    size=args.get('transactions_per_block',5000)
                    if type(size) is not int or not 1<=size<=wire.MAX_PAYMENTS:raise ValueError('GG_PROTOCOL_PAYMENT_BLOCK_SIZE')
                    exact_input=None
                    self._retire_completed_drain(key,name,args.get('batch_number'))
                    with self._drain_lock:
                        drain=self._drains.get(key)
                        if drain is not None and 'scoped_account' in drain:
                            raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                        if drain is not None and (drain['profile']!=name or
                                ('batch_number' in args)!=('batch_number' in drain) or
                                str(drain.get('batch_number'))!=str(args.get('batch_number'))):
                            raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                        if drain is None:
                            drain={'profile':name,'size':size,'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS','issued':{},'remaining_originals':None}
                        if 'batch_number' in args:
                            account=self.accounts[name];node=self._node()
                            if type(node) is OwnedProtocolNode:node.check_broadcast_ready()
                            with account._lock:
                                original=account.original(args['batch_number'])
                                values=wire.decode_payment_document(original,node.anchor,authenticated=True)
                                if any(p['body']['sender']!=account.public_address() for p in values.rows()):
                                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_OWNER')
                                if len(values)>size:raise ValueError('GG_PROTOCOL_EXACT_BATCH_SINGLE_BLOCK_REQUIRED')
                                if self._mine_thread is not None and self._mine_thread.is_alive():
                                    raise ValueError('GG_PROTOCOL_STOP_MINING_BEFORE_EXACT_SUBMISSION')
                                proof=payments._sender_witness(node,account)
                                account.remember_account(proof,verifier=(node.binary,node._stamp))
                                status=account.payment_submission_status(original)
                                if status['state']!='UNSENT':raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED')
                            original_hash=hashlib.sha256(original).hexdigest()
                            exact_input=(original_hash,values)
                            if 'batch_sha256' in drain and drain['batch_sha256']!=original_hash:
                                raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                            drain.update(batch_number=args['batch_number'],batch_sha256=original_hash)
                        else:
                            # Refilling can change the next block's size, while
                            # already issued blocks still bind their nonce ranges.
                            drain['size']=size
                        self._drains[key]=drain
                    # An explicit one-off payment does not borrow a stopped
                    # continuous miner's cancellation flag or old deadline.
                    node=self._node();epoch=node._node;deadline=time.monotonic()+90
                    exact='batch_number' in args;owner=self.owner;producer=self.producer
                    native=getattr(node,'profile',None);node_lease=getattr(node,'_lease',None)
                    anchor=deepcopy(node.anchor) if exact else None
                    process=epoch.get('process') if isinstance(epoch,dict) else None
                    lifetimes=[(source,getattr(source,'_db',None),getattr(source,'_lease',None))
                        for source in (owner,native,account) if source is not None] if exact else []
                    def check_submission():
                        if (self._cancel.is_set() or self.node is not node or node._node is not epoch
                                or time.monotonic()>=deadline):raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                        if exact and (self.owner is not owner or self.producer is not producer
                                or self.accounts.get(name) is not account or producer.node is not node or producer.profile is not owner
                                or node.owner is not owner or getattr(node,'profile',None) is not native
                                or node.anchor!=anchor or producer.anchor!=anchor
                                or getattr(node,'_lease',None) is not node_lease
                                or isinstance(epoch,dict) and epoch.get('process') is not process
                                or any(getattr(source,'_db',None) is not db or getattr(source,'_lease',None) is not lease
                                    or getattr(source,'_closed',False) or getattr(source,'_failed',False)
                                    for source,db,lease in lifetimes)):
                            raise ValueError('GG_PROTOCOL_TARGET_STOPPED')
                        node._check_start()
                    if exact:
                        self._producer_events=()
                        self._mine_last_submission=None
                        self._record_producer_progress('PREPARING_ORIGINALS')
                    if exact and not drain['issued']:
                        with self._producer_work_scope(node,check_submission,cancel=self._cancel):
                            # The in-memory drain is gone after a restart.
                            # Retire only cores covered by certified selection
                            # before comparing retained cores with this batch.
                            if producer.pending_broadcasts(key):
                                producer.reconcile(key,check=check_submission)
                    result=self._fill_drain(key,check=check_submission,exact_input=exact_input)
                    if 'batch_number' not in args:return result
                    self._record_producer_progress('DRAIN_RESULT', result)
                    # This explicit exact-original action does its own finite
                    # proof work. It does not start a continuous mining thread.
                    with self._drain_lock:
                        selected=self._drains.get(key)
                        issued=deepcopy(selected['issued']) if selected is not None else {}
                        identifiers=list(issued)
                    if len(identifiers)!=1:return result
                    pending=self.producer.pending_broadcasts(key)
                    if [identifier for identifier,_ in pending]!=identifiers:
                        return {'state':'WAITING_FOR_EXISTING_CREATOR_CORES','payments_executed_asserted':False}
                    if pending[0][1]!='UNSENT':
                        return {'state':'WAITING_FOR_CREATOR_SELECTION','payments_executed_asserted':False}
                    expected=tuple((identifier,'UNSENT') for identifier in identifiers);claimed=False
                    def check_exact_unsent():
                        check_submission()
                        with account._lock:
                            current=account.original(args['batch_number'])
                            if hashlib.sha256(current).hexdigest()!=original_hash:
                                raise ValueError('GG_PROTOCOL_DRAIN_ORIGINAL_CHANGED')
                            if account.payment_submission_status(current)['state']!='UNSENT':
                                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED')
                        with self._drain_lock:
                            if (self._drains.get(key) is not drain or drain['issued']!=issued
                                    or drain.get('batch_sha256')!=original_hash):
                                raise ValueError('GG_PROTOCOL_DRAIN_PENDING_CHANGED')
                        if producer.pending_broadcasts(key)!=expected:
                            raise ValueError('GG_PROTOCOL_DRAIN_PENDING_CHANGED')
                        check_submission()
                        return current
                    def claim_exact_original():
                        nonlocal claimed
                        claimed=True
                        check_submission()
                        prepared_claim()
                    while True:
                        with (
                            self._producer_work_scope(node, check_submission, cancel=self._cancel),
                            producer.verified_work_scope(reuse_live_head=False),
                        ):
                            check_exact_unsent()
                            self._record_producer_progress('PREPARING_WORK')
                            # mine refreshes its certified context and reuses valid
                            # retained work/cursors for this same immutable core.
                            work=producer.mine(identifiers[0],attempts=65536,check=check_submission)
                            self._record_producer_progress('WORK_RESULT', work)
                            if work.get('state')=='DURABLE_NETWORK_WORK':
                                check_submission()
                                # Validate the current nonce and exact original
                                # before the window gate and either durable claim.
                                proof=payments._sender_witness(node,account)
                                account.remember_account(proof,verifier=(node.binary,node._stamp))
                                prepared_claim=account._prepare_exact_creator_payment_claim(check_exact_unsent(),key)
                                self._record_producer_progress('CHECKING_SUBMISSION')
                                result=producer.submit_pending(key,before_broadcast=claim_exact_original,check=check_submission)
                                self._record_producer_progress('SUBMISSION_RESULT', result)
                            else:result={**work,'payments_executed_asserted':False}
                            if claimed or result.get('state') not in ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WAITING_FOR_RESOURCE_BUDGET'):
                                return result
                            # Only these pre-claim dispositions may wait. Neither
                            # protected attempt can have changed, even if a future
                            # producer path reports an unexpected retryable state.
                            check_exact_unsent()
                            self._record_producer_progress('WAITING_TO_SUBMIT', result)
                        check_submission()
                        payments._await_work_retry(node,result,self._cancel,deadline,check_submission,poll_seconds=.2)
                duration=args.get('duration_seconds',60)
                if type(duration) is not int or not 1<=duration<=3600:raise ValueError('GG_PROTOCOL_WORK_DURATION')
                compute=args.get('compute','CPU')
                if compute not in ('CPU','GPU','CPU_GPU'):raise ValueError('GG_PROTOCOL_MINING_COMPUTE')
                produce_empty=args.get('produce_empty',True)
                if type(produce_empty) is not bool:raise ValueError('GG_PROTOCOL_WORK_MODE')
                minimum=args.get('minimum_account_payments')
                if 'minimum_account_payments' in args and (type(minimum) is not int or not 1<=minimum<=financial.MAX_COUNTER
                        or type(args.get('account_profile')) is not str):
                    raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_QUEUE_MINIMUM')
                minimum_relay=args.get('minimum_relay_payments')
                if 'minimum_relay_payments' in args and (type(minimum_relay) is not int or not 1<=minimum_relay<=wire.MAX_PAYMENTS
                        or 'start_at_unix_ms' not in args):
                    raise ValueError('GG_PROTOCOL_MINING_RELAY_QUEUE_MINIMUM')
                max_blocks=args.get('max_blocks_per_submission',wire.MAX_OWN_PIPELINE)
                if type(max_blocks) is not int or not 1<=max_blocks<=wire.MAX_OWN_PIPELINE:
                    raise ValueError('GG_PROTOCOL_WORK_BLOCK_LIMIT')
                activating_armed=(self._mine_thread is threading.current_thread()
                    and self._mine_wait=='WAITING_FOR_SCHEDULED_START')
                if self._mine_thread is not None and self._mine_thread.is_alive() and not activating_armed:
                    raise ValueError('GG_PROTOCOL_WORK_ALREADY_RUNNING')
                include_relay=args.get('include_relay',False)
                if type(include_relay) is not bool:raise ValueError('GG_PROTOCOL_WORK_MODE')
                relay_document=None
                if 'relay_document_hash' in args:
                    if (produce_empty or 'producer_slot' not in args or self.node.role not in ('REPLICA','VALIDATOR')
                            or {'account_profile','account_nonce_limit','producer_slots','include_relay'} & args.keys()):
                        raise ValueError('GG_PROTOCOL_MINING_RELAY_MODE')
                    relay_document=protocol._hash(args['relay_document_hash'])
                if include_relay and ('account_profile' not in args or 'account_nonce_limit' not in args):
                    raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_MODE')
                local_key=key
                slots=args.get('producer_slots')
                if 'producer_slots' in args:
                    if ('producer_slot' in args or type(slots) is not list or len(slots)!=2
                            or any(type(item) is not int or item not in (0,1) for item in slots)
                            or slots[0]==slots[1]):
                        raise ValueError('GG_PROTOCOL_PRODUCER_SLOT')
                    keys=self.owner.descriptor()['public_keys']
                    key=tuple((item,keys[item+1]) for item in slots)
                scoped_drain=None
                relay_scope=None
                shared=False
                account=None
                if relay_document is not None:
                    relay_scope=self._mining_relay_source(None,document_hash=relay_document)
                    if relay_scope[:2]!=(slot,key):raise ValueError('GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH')
                    slots=(slot,)
                    key=((slot,key),)
                elif 'account_profile' in args or 'account_nonce_limit' in args:
                    if slots is not None or produce_empty or self.node.role not in ('REPLICA','VALIDATOR'):
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_MODE')
                    policy=self._relay_policy or {}
                    if policy.get('accept_accounts') and policy.get('producer_slot')==slot and not include_relay:
                        raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                    account,limit=self._mining_account_source(args.get('account_profile'),slot)
                    if args.get('account_nonce_limit',limit)!=limit:
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED')
                    renewal=account._creator_renewal_head(key) if isinstance(account,AccountProfile) else None
                    if renewal is not None and self.producer.pending_broadcasts(key)[:1]!=((renewal[0],'ATTEMPTED'),):
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REVIEW_REQUIRED')
                    if minimum is not None and 'start_at_unix_ms' not in args:
                        self._require_mining_queues((account,limit),slot,None,minimum_account=minimum)
                    scoped_drain={'profile':account.name,'size':5000,'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS',
                        'issued':{},'remaining_originals':None,'scoped_account':account,'nonce_limit':int(limit)}
                    if include_relay:
                        relay_scope=self._mining_relay_source(slot)
                        relay_slot,relay_key,_,_=relay_scope
                        shared=relay_key==local_key
                        if shared:
                            if any(entry.public_address()==account.public_address() for entry in relay_scope[3]):
                                raise ValueError('GG_PROTOCOL_SHARED_CREATOR_WALLET_CONFLICT')
                            slots=(slot,)
                        else:
                            slots=[slot,relay_slot]
                            key=((slot,local_key),(relay_slot,relay_key))
                if 'start_at_unix_ms' in args:
                    if (produce_empty or 'producer_slot' not in args or account is None and relay_scope is None
                            or account is not None and 'account_nonce_limit' not in args):
                        raise ValueError('GG_PROTOCOL_MINING_SCHEDULE_SCOPE')
                    policy=self._relay_policy or {}
                    if relay_scope is not None and (policy.get('auto_forward') is not False or policy.get('pool') is not None):
                        raise ValueError('GG_PROTOCOL_MINING_SCHEDULE_SCOPE')
                    if (account is not None and renewal is None
                            and any(state!='UNSENT' for _,state in self.producer.pending_broadcasts(local_key))
                            and not self.producer.payment_admission_status(local_key)['ready']):
                        raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REVIEW_REQUIRED')
                    if account is not None and minimum is None:
                        # A scheduled paid run needs a live original at both
                        # arming and release, even without a larger minimum.
                        minimum=1
                        args={**args,'minimum_account_payments':minimum}
                    self._require_mining_queues((account,limit) if account is not None else None,slot,relay_scope,
                        minimum_account=minimum,minimum_relay=minimum_relay)
                    return self._arm_mining(args,slot,account,relay_scope)
                if activating_armed:
                    if _armed_start_ns is None:raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
                    self._check_work()
                if _armed_gpu is not None and (not activating_armed or compute=='CPU' or self._gpu_search is not _armed_gpu[1]):
                    raise ValueError('GG_PROTOCOL_MINING_SOURCE_CHANGED')
                self._check_terminal_mining_window(duration,start_ns=_armed_start_ns if activating_armed else None)
                if _armed_gpu is None:self._retire_gpu_search()
                options={}
                previous_drain=None
                if scoped_drain is not None or relay_scope is not None:
                    with self._drain_lock:
                        if shared:self._mine_shared_key=local_key
                        elif scoped_drain is not None:
                            previous_drain=self._drains.get(local_key)
                            if previous_drain is not None:
                                if (previous_drain['profile']!=account.name or 'batch_number' in previous_drain
                                        or 'scoped_account' in previous_drain or account.name in self._relayed_sources):
                                    raise ValueError('GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED')
                                # The payment dialog may already have staged this wallet's
                                # originals. Keep their exact issued ranges and apply the
                                # reviewed wallet identity and upper nonce bound.
                                scoped_drain={**deepcopy(previous_drain),'scoped_account':account,'nonce_limit':int(limit)}
                            self._drains[local_key]=scoped_drain
                        self._mine_relay_scope=relay_scope
                    worker_options={}
                    if scoped_drain is not None:worker_options.update(scoped_drain=scoped_drain,drain_key=local_key)
                    if relay_scope is not None:worker_options['relay_scope']=relay_scope
                    options['kwargs']=worker_options
                if activating_armed:options.setdefault('kwargs',{})['scheduled_start_ns']=_armed_start_ns
                # A stop may have arrived during the armed command's final
                # preflight. Carry its cancellation into the actual worker.
                if not activating_armed:self._mine_cancel.clear()
                self._mine_wait=None;self._mine_error='';self._mine_compute=compute
                self._mine_slots_selected=(slot,) if slots is None else tuple(slots)
                self._mine_slot_states={}
                self._mine_producer_slot=slot if slots is None or len(slots)==1 else None
                transferred=None
                if _armed_gpu is not None:
                    stack,search=_armed_gpu
                    transferred=stack.pop_all()
                    options.setdefault('kwargs',{})['prepared_gpu']=(transferred,search)
                try:
                    self._mine_thread=threading.Thread(target=self._mine,args=(key,duration,produce_empty,max_blocks,compute),
                        name='GG-protocol-owned-mining',daemon=True,**options)
                    self._mine_thread.start()
                except RuntimeError:
                    if transferred is not None:transferred.close()
                    self._mine_thread=None
                    if scoped_drain is not None or relay_scope is not None:
                        with self._drain_lock:
                            if scoped_drain is not None and self._drains.get(local_key) is scoped_drain:
                                if previous_drain is None:del self._drains[local_key]
                                else:self._drains[local_key]=previous_drain
                            if self._mine_relay_scope is relay_scope:self._mine_relay_scope=None
                            if shared and self._mine_shared_key==local_key:self._mine_shared_key=None
                    raise
                if relay_scope is not None:
                    self._inbox_forwarded.update(entry._body['document_hash'] for entry in relay_scope[3])
                return self.snapshot()
            if command=='protocol.mine_stop':
                self._mine_cancel.set()
                pending=self._operator_pending
                if pending is not None and pending.get('linked_mining_account') is not None:
                    self._cancel_linked_mining_start(pending)
                if self._mine_thread is None or not self._mine_thread.is_alive():self._retire_gpu_search()
                return self.snapshot()
            if command=='protocol.proof':
                kind=args['kind']
                if kind=='certificate' and 'selector' in args:raise ValueError('GG_PROTOCOL_CERTIFICATE_SELECTOR')
                node=self._node()
                if kind=='certificate':
                    epoch=getattr(node,'_node',None)
                    generation=getattr(self,'_connection_generation',0)
                    deadline=time.monotonic()+explorer.READ_SECONDS
                    packet=node.certified_state()
                else:
                    selector=parse_address(args['selector']) if kind=='account' else args['selector']
                    packet=node.selected_proof(kind,selector)
                if kind=='block':
                    creator=packet['financial_block']['creator']
                    core={name:packet[name] for name in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())}
                    self._node().selected_proof('registry',{'namespace':'producers','key':creator['key']},packet=core)
                    self._remember_block(packet)
                if 'path' in args:
                    if kind=='certificate':
                        from backend import gg_consensus as native
                        from backend.gg_committee_history import with_detached_transitions

                        def check_export():
                            explorer._check_source(self,node,generation)
                            if getattr(node,'_node',None) is not epoch or not node.process_ready():
                                raise ValueError('GG_SCAN_SOURCE_CHANGED')
                            if time.monotonic()>=deadline:raise TimeoutError('GG_SCAN_READ_TIMEOUT')

                        check_export()
                        packet=with_detached_transitions(packet,check=check_export)
                        native._verify_public(packet,node.binary,node._stamp,detached=True)
                        check_export()
                    setup.write_public(args['path'],packet)
                return packet
            raise ValueError('GG_PROTOCOL_COMMAND')

    def request_stop(self):
        reconnect_internal=reconnect.stop_requested(self)
        payment_relay=getattr(self,'_payment_relay_runtime',None)
        if payment_relay is not None and payment_relay is not self:
            from backend.gg_protocol_payment_relay import request_stop
            request_stop(self)
        with self._view_lock:
            connection_cancel = getattr(self, '_connection_cancel', None)
            if reconnect_internal or getattr(self, '_connection_thread', None) != threading.get_ident():
                self._connection_generation = getattr(self, '_connection_generation', 0)+1
                if connection_cancel is not None and not reconnect_internal:
                    connection_cancel.set()
        with self._codec_lock:
            self._cancel.set();self._mine_cancel.set()
            self._codec_start_attempt=None;self._relay_session=None
            if self._codec_relay_attempt is not None:self._codec_relay_attempt.cancelled=True
            self._invalidate_codec(server=True,client=True)
        with self._view_lock:
            self._operator_pending=None
            if self._operator_start_state not in ('NONE','FAILED'):
                self._operator_start_state='STOPPED';self._operator_start_error=''
        if self._relay is not None:self._relay.request_stop()
        if self.node is not None:self.node.request_stop()
        if self._codec_pending_light is not None and self._codec_pending_light is not self.node:self._codec_pending_light.request_stop()

    def stop_node(self):
        self.request_stop()
        with self._control:return self._stop_node_owned()

    def _stop_node_owned(self):
        payment_relay=getattr(self,'_payment_relay_runtime',None)
        if payment_relay is not None and payment_relay is not self:
            from backend.gg_protocol_payment_relay import close
            close(self)
        # An operator observer may still be opening a requested service. Join
        # it before snapshotting/closing every resulting ingress and journal.
        watcher=self._thread
        if watcher is not None and watcher is not threading.current_thread():
            watcher.join(8)
            if watcher.is_alive():raise ValueError('GG_PROTOCOL_WORK_STOP_PENDING')
        relay=self._relay;self._relay_policy=None;self._relay_session=None
        if relay is not None:
            # A pending close retains ownership for a later explicit retry.
            # Do not release journals or lose the server reference while a
            # callback or its native child remains alive.
            relay.close()
            if (self._codec_server is not None or self._codec_pending_relay is relay) and not self._codec_transport_retired(relay):
                raise ValueError('GG_PROTOCOL_RELAY_STOP_PENDING')
            self._release_codec_relay_attempt(relay)
            if self._relay is relay:self._relay=None
            if self._codec_pending_relay is relay:self._codec_pending_relay=None
        for thread in (self._thread,self._mine_thread,self._local_validator_wallet_thread,*tuple(self._transfers.values())):
            if thread is not None and thread is not threading.current_thread():thread.join(8)
            if thread is not None and thread.is_alive():raise ValueError('GG_PROTOCOL_WORK_STOP_PENDING')
        self._retire_gpu_search()
        if self.producer is not None:self.producer.close();self.producer=None
        for name in self._cancellation_reviews:self.reviews.pop(name,None)
        self._cancellation_reviews.clear()
        with self._drain_lock:self._drains.clear()
        self._relayed_sources.clear();self._inbox=None;self._inbox_forwarded.clear();self._uploads={};self._transfers.clear()
        # Ingress is invalidated and work has joined before releasing these
        # exclusive journals. A later run reopens their exact durable history.
        pool_operator.clear_reviews(self)
        participation.clear_reviews(self)
        for book in self.pools.values():book.close()
        self.pools.clear();self._pool_reviews.clear()
        closing_node=self.node
        if closing_node is not None:closing_node.close();self.node=None
        self._relay_config=None;self._host_reviews.clear();self._host_relay_unavailable=''
        if self._codec_pending_light is not None and self._codec_pending_light is not closing_node:self._codec_pending_light.close()
        self._retire_codec(server=True,client=True);self._codec_pending_light=None
        self._thread=None;self._mine_thread=None;self._inbox_forwarding_thread=None;self._revision+=1
        with self._view_lock:
            self._local_validator_wallet=None;self._local_validator_wallet_thread=None
            self._local_validator_queue_cache=None
        connection_files = getattr(self, '_connection_files', None)
        if connection_files is not None:
            connection_files.cleanup()
            self._connection_files = None
        reconnect.stopped(self)
        if self._local_validator_index is not None:
            self._close_open_profiles()
            self._local_validator_index=None

    def _close_open_profiles(self):
        if self.owner is not None:
            # A retired/sibling native child may still belong to this owner.
            # Prove the whole group terminal before releasing profile journals;
            # pending close retains all fields for an explicit retry.
            from backend.gg_native_process_policy import close_owner
            close_owner(self.owner)
        for collection in (self.accounts,self.validators,self.replicas):
            for profile in collection.values():profile.close()
            collection.clear()
        if self.owner is not None:self.owner.close();self.owner=None

    def close(self):
        self.stop_node()
        self._work_renew_reviews.clear()
        getattr(self,'_join_reviews',{}).clear()
        self._close_open_profiles()
        if self._legacy_verification_used:
            from backend.gg_committee_history import close_all
            close_all()
