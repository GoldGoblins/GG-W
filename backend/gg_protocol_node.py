"""Owned native protocol node, certified selected queries and truthful views.

Construction starts no process/listener. Explicit start uses the existing
protected startup reservation, process containment and child lifetime guards.
RPC remains owned loopback; configured peer connectivity, certified history
and locally running producer work are reported as separate observations.
"""
import atexit
import base64
from collections import OrderedDict
from copy import deepcopy
import hashlib
import http.client
import ipaddress
from pathlib import Path
import re
import threading
import time

from backend import gg_consensus as native,gg_financial_protocol as protocol
from backend.gg_consensus_process import (
    ACCOUNT_PROOF_PATH, BLOCK_PROOF_PATH, ORIGINAL_CORE_PATH, RECEIPT_PROOF_PATH,
    NativeQueryPathUnsupported, OwnedCertificateReadDeferred, OwnedCertificateReadTimeout, OwnedNativeRPC,
)
from backend.gg_consensus_profile import ValidatorProfile
from backend.gg_observer_profile import ObserverProfile,PUBLIC_SCHEMAS
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.gg_dag_checkpoint import certificate_tip,make_conflict_evidence
from backend.gg_native_process_policy import owner_ended
from backend import gg_local_history_status as local_history
from backend import gg_native_stop_control as stop_control
from backend.gg_native_resources import resolve,starting_work_budget
from backend.gg_protocol_upgrade import certified_rule_version
from backend.gg_protocol_work_window import certificate_time_ns,work_retry_head

_OWNED=set()
LIVE_JOURNAL_READ_SECONDS=2


def validate_settings(value):
    fields={'listen_host','max_inbound','max_outbound','p2p_port','peers'}
    if type(value) is not dict or set(value) not in (fields,fields|{'resources'}):raise ValueError('GG_PROTOCOL_NODE_SETTINGS')
    selected_resources=resolve(value.get('resources'))
    host=ipaddress.ip_address(value['listen_host'])
    if str(host)!=value['listen_host'] or host.is_multicast or host.is_link_local:raise ValueError('GG_PROTOCOL_NODE_HOST')
    for name,minimum,maximum in (('max_inbound',0,64),('max_outbound',1,16),('p2p_port',1024,65535)):
        if type(value[name]) is not int or not minimum<=value[name]<=maximum:raise ValueError('GG_PROTOCOL_NODE_SETTINGS')
    if not isinstance(value['peers'],list) or not 1<=len(value['peers'])<=value['max_outbound']:raise ValueError('GG_PROTOCOL_NODE_PEERS')
    ids=set();endpoints=set()
    for peer in value['peers']:
        if not isinstance(peer,dict) or set(peer)!={'host','id','port'}:raise ValueError('GG_PROTOCOL_NODE_PEERS')
        address=ipaddress.ip_address(peer['host'])
        if (str(address)!=peer['host'] or address.is_multicast or address.is_link_local or address.is_unspecified
                or type(peer['port']) is not int or not 1024<=peer['port']<=65535 or type(peer['id']) is not str
                or len(peer['id'])!=40 or any(char not in '0123456789abcdef' for char in peer['id'])
                or peer['id'] in ids or (peer['host'],peer['port']) in endpoints):raise ValueError('GG_PROTOCOL_NODE_PEERS')
        ids.add(peer['id']);endpoints.add((peer['host'],peer['port']))
    result=deepcopy(value)
    if selected_resources.mode=='LOW':result.pop('resources',None)
    else:result['resources']=selected_resources.wire()
    return result


class OwnedProtocolNode(OwnedNativeRPC):
    def __init__(self,profile,owner,settings,*,tools=None,work_budget=None):
        if type(owner) is not NodeProfile or owner._closed or owner._failed or owner._lease is None:raise ValueError('GG_PROTOCOL_NODE_OWNER_REQUIRED')
        if type(profile) not in (ValidatorProfile,ObserverProfile) or profile._closed or profile._failed or profile._lease is None:raise ValueError('GG_PROTOCOL_NODE_PROFILE_REQUIRED')
        self.role='VALIDATOR' if type(profile) is ValidatorProfile else 'REPLICA'
        if self.role=='REPLICA' and profile._body['schema'] not in PUBLIC_SCHEMAS:raise ValueError('GG_PROTOCOL_REPLICA_PROFILE_REQUIRED')
        self._verification_pin=protocol.VerifiedProtocolPin(profile.anchor())
        self.anchor=self._verification_pin.document();self.settings=validate_settings(settings)
        self._work_budget_override=None if work_budget is None else dict(work_budget)
        own=owner.descriptor()['public_keys'][0]
        declared=profile.public_invite()['body']['owner_peer_key'] if self.role=='VALIDATOR' else profile._body['owner_key']
        if own!=declared:raise ValueError('GG_PROTOCOL_NODE_OWNER_MISMATCH')
        self.profile=profile;self.owner=owner;self._lock=threading.RLock();self._closed=False;self._fault=profile.snapshot()['last_error'];self._stop_signal=threading.Event()
        self._start_gate=threading.Lock();self._recovering=False;self._protocol_owned_recovery=True
        self._node={'process':None,'_ready':None};self._lease=None;self._connection=None;self.rpc_port=None;self._epoch_stopping=True;self._monitor_cancel=None
        node=profile.native_signers()[1] if self.role=='VALIDATOR' else profile.native_node_signer()
        self.node_key=node.pubkey().hex();self.node_id=hashlib.sha256(bytes.fromhex(self.node_key)).digest()[:20].hex()
        self.member={'host':self.settings['listen_host'],'p2p_port':self.settings['p2p_port'],'node_key':self.node_key,
                     'validator_key':profile.public_invite()['body']['validator_key'] if self.role=='VALIDATOR' else self.node_key}
        if any(peer['id']==self.node_id for peer in self.settings['peers']):raise ValueError('GG_PROTOCOL_NODE_SELF_PEER')
        self.tools=Path(native.TOOLS if tools is None else tools);self.binary=native._installed_binary(self.tools);self._stamp=native._validate_binary_at(self.tools,self.binary)
        self._packet=profile.public_certificate();self._tip=None;self._verified_at=None;self._last_contact=None;self._peers=[];self._records=OrderedDict();self._record_cursor=0;self._last_error='';self._sync_observation=None
        self._registry_observation=None;self._registry_observed_count=0
        self._certified_parent_proofs={}
        if self._packet is not None:
            protocol.verify_selected(self._packet,self._verification_pin,binary=self.binary,stamp=self._stamp);self._tip=certificate_tip(self._packet,self.anchor)
        _OWNED.add(self)

    def _owner_stopped(self):
        cancel=getattr(self,'_foreground_cancel',None)
        return self._stop_signal.is_set() or cancel is not None and cancel.is_set() or self.owner._closed or self.owner._failed or owner_ended(self.owner)
    def _rpc(self,method,params=None,*,timeout=3,block_response_limit=None,before_post=None):
        # Observer, producer and explicit CLI operations share one owned HTTP
        # connection. Requests must never interleave on that connection.
        with self._lock:
            deadline=getattr(self,'_live_journal_read_deadline',None)
            if deadline is not None:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError('GG_PROTOCOL_LIVE_JOURNAL_READ_DEADLINE')
                timeout=min(timeout,remaining)
            options={}
            if block_response_limit is not None:options['block_response_limit']=block_response_limit
            if before_post is not None:options['before_post']=before_post
            return super()._rpc(method,params,timeout=timeout,**options)
    def _process_owner(self):return self.owner
    def _native_forbidden_ports(self):
        return {self.member['p2p_port'],*(peer['port'] for peer in self.settings['peers'])}
    def _native_bootstrap_limit(self):return 512*1024

    def _native_bootstrap(self,fresh):
        if self.profile.anchor()!=self.anchor:raise ValueError('GG_PROTOCOL_NODE_ANCHOR_CHANGED')
        node=self.profile.native_signers()[1] if self.role=='VALIDATOR' else self.profile.native_node_signer()
        value={'schema':'gg.native.protocol-bootstrap.v1',**deepcopy(self.anchor),**deepcopy(self.settings),
               'expected_fresh':fresh,'node_seed':bytes(node)[:32].hex(),'role':self.role,'root':str(self.profile.root/'native'),'rpc_port':self.rpc_port}
        if self.role=='VALIDATOR':
            value['validator_seed']=bytes(self.profile.native_signers()[0])[:32].hex()
            context=self.profile._body['anchor'].get('membership_context')
            if context is not None:value['membership_context']=deepcopy(context)
        return value

    def _native_ready(self,process):
        return {'schema':'gg.consensus.protocol-ready.v1','chain_id':self.anchor['genesis']['chain_id'],'genesis_hash':self.anchor['genesis_hash'],
                'node_id':self.node_id,'pid':process.pid,'rpc_port':self.rpc_port,'p2p_host':self.member['host'],'p2p_port':self.member['p2p_port'],
                'role':self.role,'consensus_signing':self.role=='VALIDATOR','state_sync':False}

    def _status(self,*,timeout=None):
        epoch=self._node;process=epoch.get('process')
        result=super()._status() if timeout is None else super()._status(timeout=timeout)
        validator=result.get('validator_info')
        power=validator.get('voting_power') if type(validator) is dict else None
        if self.role=='REPLICA' and power!='0':raise ValueError('GG_PROTOCOL_REPLICA_VOTING_POWER')
        info=result.get('sync_info');syncing=info.get('catching_up') if type(info) is dict else None
        height=info.get('latest_block_height') if type(info) is dict else None
        if (type(height) is not str or not re.fullmatch(r'0|[1-9][0-9]{0,18}',height)
                or int(height)>2**63-1):
            height=None
        if self._node is epoch and epoch.get('process') is process:
            self._sync_observation=(epoch,process,syncing if type(syncing) is bool else None,power,height)
        return result

    def _current_native_status(self):
        observed=getattr(self,'_sync_observation',None);epoch=self._node
        if epoch is not None and observed is not None and observed[0] is epoch and observed[1] is epoch.get('process'):
            return observed
        return None

    def sync_ready(self):
        """Only an actual status result from this exact native epoch is current."""
        if self.role=='LIGHT':return True
        observed=self._current_native_status()
        return observed is not None and observed[2] is False

    def syncing_height(self):
        # This is the current local SDK height, separate from a verified
        # certificate and with no implied knowledge of the remote target.
        observed=self._current_native_status()
        if observed is not None and observed[2] is True and self.process_ready():
            return observed[4]
        return None

    def consensus_signing_ready(self,power):
        """Require both certified membership and this process's reported power."""
        observed=self._current_native_status()
        return (self.role=='VALIDATOR' and type(power) is str and power!='0' and observed is not None
                and observed[2] is False and observed[3]==power)

    def check_broadcast_ready(self,*,expected_head=None,work_view=None,submission_window=None):
        """Require Comet admission readiness and optionally match a certified head."""
        if submission_window is not None and (expected_head is None or work_view is not None):
            raise ValueError('GG_PROTOCOL_WORK_WINDOW_OPTIONS')
        with self._lock:
            self._check_start();result=self._status()
            if type(result) is not dict or type(result.get('sync_info')) is not dict:
                raise ValueError('GG_PROTOCOL_NODE_SYNC_STATUS')
            syncing=result['sync_info'].get('catching_up')
            if syncing is True:raise ValueError('GG_PROTOCOL_NODE_CATCHING_UP')
            if syncing is not False:raise ValueError('GG_PROTOCOL_NODE_SYNC_STATUS')
            if expected_head is not None:
                epoch,tip=expected_head
                height,block_hash=tip
                info=result['sync_info'];latest_hash=info.get('latest_block_hash')
                if self._node is not epoch or self._fault or type(latest_hash) is not str:return False
                if submission_window is not None:
                    observed=work_retry_head(info);known=self._tip
                    # Owned status can veto an authenticated window after the
                    # head moves. It cannot establish a new certified context.
                    if observed is None or known is None or not re.fullmatch('[0-9a-fA-F]{64}',latest_hash):return False
                    latest,committed_time=observed
                    if (known[0]<height or latest<known[0] or latest>=submission_window['rotation_height']
                            or committed_time>=submission_window['epoch_end_ns']):return False
                    if latest==known[0] and latest_hash.lower()!=known[1]:return False
                    return known[0]!=height or known[1]==block_hash
                if info.get('latest_block_height')==str(height):
                    return self._tip==tip and latest_hash.lower()==block_hash
                if work_view is not None:
                    return self._check_advanced_work_view(info,tip,work_view)
                return False
            return True

    def _check_advanced_work_view(self,status,tip,work_view):
        # The earlier SDK certificate remains the sole authority. The
        # owned query may only veto reuse when the local committed context
        # differs, and its result never advances our certified tip.
        packet,maximum_height=work_view
        selector=packet.get('expected_financial_registry')
        previous_witness=packet.get('financial_registry')
        if (not selector or selector.get('namespace')!='producers' or not previous_witness
                or self._tip is None or getattr(self,'_registry_state_unsupported',False)):return False
        try:height=int(status['latest_block_height'])
        except (KeyError,TypeError,ValueError):return False
        if (not tip[0]<height<=maximum_height or height<self._tip[0]
                or height==self._tip[0] and status['latest_block_hash'].lower()!=self._tip[1]):return False
        try:state,witness=self._registry_state(height,selector)
        except OwnedCertificateReadDeferred:return False
        if witness is None or state.get('height')!=height or witness.get('proof')!=previous_witness['proof']:
            return False
        def stable(value):
            return ({key:item for key,item in value.items() if key not in ('height','state_root','protocol')},
                    {key:item for key,item in value['protocol'].items() if key!='time_ns'})
        return stable(state)==stable(packet['state'])

    def _work_head_observation(self,timeout):
        """Return status timing for scheduling a new proof read."""
        deadline=time.monotonic()+timeout
        if not self._lock.acquire(timeout=timeout):return None
        try:
            self._check_start()
            remaining=deadline-time.monotonic()
            if remaining<=0:return None
            try:return self._status(timeout=remaining).get('sync_info')
            except TimeoutError:return None
        finally:self._lock.release()

    def _work_epoch_predecessor_observed(self,height,epoch_start_ns,timeout):
        """Return the predecessor's epoch match, or None if it is unavailable."""
        deadline=time.monotonic()+timeout
        if not self._lock.acquire(timeout=timeout):return None
        try:
            self._check_start()
            remaining=deadline-time.monotonic()
            if remaining<=0:return None
            expected=str(height-1)
            try:
                commit=self._rpc('commit',{'height':expected},timeout=remaining)
                if commit.get('canonical') is not True or commit['signed_header']['header']['height']!=expected:
                    return None
                return certificate_time_ns(commit)>=epoch_start_ns
            except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError,AttributeError):
                return None
        finally:self._lock.release()

    def _verified_work_epoch_advanced(self,previous_height,epoch_start_ns):
        """Use the latest verified state only to wake a waiting producer."""
        lock=getattr(self,'_lock',None)
        if lock is None or not lock.acquire(blocking=False):return False
        try:
            epoch=getattr(self,'_node',None)
            if epoch is None or getattr(self,'_verified_native_epoch',None) is not epoch or self._fault:return False
            tip=self._tip
            if tip is None or tip[0]<=previous_height:return False
            state=self._packet['state']
            return state['height']==tip[0]-1 and int(state['protocol']['time_ns'])>=epoch_start_ns
        except (KeyError,TypeError,ValueError):
            return False
        finally:
            lock.release()

    def start(self):
        if not self._start_gate.acquire(blocking=False):raise ValueError('GG_PROTOCOL_START_ALREADY_RUNNING')
        try:
            if (self._closed or self._fault or self.owner._closed or self.owner._failed or owner_ended(self.owner)
                    or self.profile._closed or self.profile._failed or getattr(self.profile,'_native_pipe_closing',False)):
                raise ValueError(self._fault or 'GG_PROTOCOL_NODE_STOPPED')
            if not self._stop_signal.is_set() and self._alive():
                self._check_start();return self.snapshot()
            self.stop();self._stop_signal.clear();self._recovering=True
            self.work_budget=starting_work_budget(self.settings.get('resources'),override=getattr(self,'_work_budget_override',None))
            self._last_contact=None;self._peers=[];self._verified_at=None;self._records.clear();self._published_records=()
            self._certified_parent_proofs.clear()
            self._registry_observation=None;self._registry_observed_count=0
            return self._launch_native()
        finally:
            self._recovering=False;self._start_gate.release()

    def restore_start(self,path):
        from backend.gg_protected_restore import restore_start
        if self.role!='REPLICA':raise ValueError('GG_OWNED_RESTORE_NONVOTING_REQUIRED')
        if not self._start_gate.acquire(blocking=False):raise ValueError('GG_PROTOCOL_START_ALREADY_RUNNING')
        self._recovering=True
        try:
            self.work_budget=starting_work_budget(self.settings.get('resources'),override=getattr(self,'_work_budget_override',None))
            return restore_start(self,path)
        finally:self._recovering=False;self._start_gate.release()

    def restore_progress(self):
        # Immutable public record replacement; no signing/work lock or IO.
        from backend.gg_protected_restore import public_progress
        return public_progress(self)

    def recovery_progress(self):
        from backend.gg_protected_restore import recovery_progress
        return recovery_progress(self)

    def process_ready(self):
        ready=self._node.get('_ready');process=self._node.get('process')
        return bool(not self._recovering and not self._epoch_stopping and not self._start_cancelled()
            and process is not None and process.poll() is None and ready is not None and ready.get('process') is process)

    def request_stop(self):
        self._stop_signal.set();self._epoch_stopping=True;self._drop_connection()
        epoch=self._node;process=epoch['process']
        if process is not None:
            try:
                if not stop_control.request_stop(process,epoch=epoch.get('_stop_epoch')) and process.poll() is None:
                    process.terminate()
            except stop_control.NativeStopControlError as error:
                if str(error)!='GG_NATIVE_STOP_EVENT_SIGNAL_FAILED':raise
                # Cancellation still reaches stop(), whose exact-handle forced
                # fallback handles this recorded failure within the first budget.
                self._native_stop_signal_error='GG_NATIVE_STOP_EVENT_SIGNAL_FAILED'
            except OSError:pass

    def certified_state(self):
        with self._lock:
            core,already_verified=self._read_live_certificate()
            if not already_verified:self._verify_and_store_certificate(core,core)
            return core

    def certified_live_state(self):
        """Prepare committed committee trust before choosing a live header."""
        core,_=self._live_certificate()
        return core

    def selected_live_registry(self,selector,*,predecessor=None):
        return self._live_certificate(registry=selector,predecessor=predecessor)

    def _live_certificate(self,*,registry=None,predecessor=None):
        from backend.gg_owned_public_verification import current
        previous_checked=False
        def remember_previous(result):
            nonlocal previous_checked
            protocol._check_registry_result(result,registry)
            predecessor[1](result)
            previous_checked=True
        def standard():
            if predecessor is not None and not previous_checked:
                remember_previous(protocol.verify_selected(predecessor[0],self._verification_pin,
                    registry=registry,binary=self.binary,stamp=self._stamp))
            if registry is not None:return self.selected_verification('registry',registry)
            return self.certified_state(),None
        if current() is not None:return standard()
        with self._lock:
            core=None;proof=None;already_verified=False
            def acquire(known_epoch):
                nonlocal core,proof,already_verified
                witness=None
                def read_state(height):
                    nonlocal witness
                    state,witness=self._registry_state(height,registry)
                    return state
                self._live_journal_read_deadline=time.monotonic()+LIVE_JOURNAL_READ_SECONDS
                try:
                    core,already_verified=(self._read_live_certificate() if registry is None
                        else self._read_live_certificate(read_state=read_state))
                    if self._certificate_committee_epoch(core)>known_epoch:return None
                    if registry is None:
                        return None if already_verified else core
                    if not already_verified and self._tip is not None and core['state']['height']+1==self._tip[0]:
                        return None
                    proof=self._registry_witness(core,registry,witness=witness)
                    return proof
                finally:self._live_journal_read_deadline=None
            try:
                options={}
                if predecessor is not None:
                    prior=predecessor[0]
                    if 'committee_trust_path' in prior:raise ValueError('GG_FINANCIAL_PROTOCOL_PROOF')
                    request={**prior,'expected_financial_registry':deepcopy(registry)}
                    options['predecessor']=(request,remember_previous)
                verified=native._verify_live_public(acquire,self._verification_pin.document(),self.binary,self._stamp,**options)
            except TimeoutError as error:
                if registry is not None and isinstance(error, OwnedCertificateReadTimeout):
                    # Let the producer wait outside its locks after an owned
                    # transport timeout. Another GET here can consume the
                    # remaining submission window.
                    raise
                # A slow local read must not keep the shared journal for the
                # normal fallback. There has been no certificate publication.
                return standard()
            if verified is None:
                if not already_verified:self._verify_and_store_certificate(core,core)
                if registry is not None:return self.selected_verification('registry',registry,packet=core)
                return core,None
            if registry is not None:protocol._check_registry_result(verified,registry)
            if not already_verified:self._store_verified_certificate(core)
            if registry is not None:
                self._remember_selected_producer(core,registry,verified)
                return proof,verified
            return core,verified

    def _read_live_certificate(self,*,read_state=None):
        """Read the owned source under the node lock without publishing a tip."""
        if self._fault:raise ValueError(self._fault)
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        status=self._status()['sync_info'];height=int(status['latest_block_height'])
        if height<1 or self._tip is not None and height<self._tip[0]:raise ValueError('GG_PROTOCOL_NO_FRESH_CERTIFICATE')
        same_height=self._tip is not None and height==self._tip[0]
        if same_height:
            block_hash=status.get('latest_block_hash')
            # The owned RPC identifies the exact block already verified and
            # retained. A different block still needs its signed commit.
            if type(block_hash) is str and block_hash.lower()==self._tip[1]:
                return deepcopy(self._packet),True
            header=self._rpc('commit',{'height':str(height)})['signed_header']
            # This exact live signed header already binds the verified state.
            if pack(header)==pack(self._packet['signed_header']):return deepcopy(self._packet),True
        # ABCI height zero selects current state, not genesis.
        if height==1:state=self._query('/gg/genesis')
        elif read_state is None or same_height:state=self._query('/gg/state',height-1)
        else:state=read_state(height-1)
        if type(state.get('height')) is not int or state['height']!=height-1:raise ValueError('GG_DAG_CERTIFICATE_CONTEXT')
        if not same_height:header=self._rpc('commit',{'height':str(height)})['signed_header']
        return {'schema':'gg.consensus.proof.v1',**deepcopy(self.anchor),'state':state,'signed_header':header},False

    @staticmethod
    def _certificate_committee_epoch(core):
        state=core['state']
        epoch=int(state['protocol']['committee']['epoch']);pending=state['protocol'].get('pending_committee')
        if pending is not None:epoch=int(pending['next']['epoch'])
        return epoch

    def _verify_and_store_certificate(self,core,proof,**selection):
        epoch=self._certificate_committee_epoch(core)
        # The SDK verifier refreshes its journal on every proof. Before that,
        # refresh explicitly only to discover a needed committee.
        if epoch>0:
            from backend.gg_committee_history import history
            known=history(self.anchor,self.binary,self._stamp)
            if epoch>known.epoch:
                known.refresh()
                for selected in range(known.epoch+1,epoch+1):
                    decision=self._query('/gg/protocol/committee-transition-state',None,pack(str(selected)))
                    signed=self._rpc('commit',{'height':str(decision['height']+1)})['signed_header']
                    known.append({'schema':'gg.financial.committee-transition-proof.v1','signed_header':signed,'state':decision})
        verified=protocol.verify_selected(proof,self._verification_pin,binary=self.binary,stamp=self._stamp,**selection)
        self._store_verified_certificate(core)
        return verified

    def _store_verified_certificate(self,core):
        tip=certificate_tip(core,self.anchor)
        if self._tip is not None and tip[0]==self._tip[0] and tip!=self._tip:
            evidence=make_conflict_evidence(self._packet,core,self.anchor);self.profile.remember_conflict(evidence);self._fault='GG_CONSENSUS_CONFLICTING_CERTIFICATE';raise ValueError(self._fault)
        if type(self.profile) is ValidatorProfile:
            self.profile.remember_certificate(core,verified_pin=self._verification_pin)
        else:
            self.profile.remember_certificate(core)
        if tip!=self._tip:self._verified_at=time.time()
        self._packet,self._tip=deepcopy(core),tip
        self._verified_native_epoch=getattr(self,'_node',None)

    def selected_proof(self,kind,selector,*,packet=None):
        proof,_=self.selected_verification(kind,selector,packet=packet)
        return proof

    def _checked_query_certificate(self,packet):
        core=deepcopy(packet)
        if self._fault or core!=self._packet:
            protocol.verify_selected(core,self.anchor,binary=self.binary,stamp=self._stamp)
        return core

    def inclusion_page(self,start,limit,*,packet,include_sdk_window=False,route_wallets=None):
        from backend.gg_dagoblin_history import check_inclusion_page,inclusion_selector
        if type(self) is not OwnedProtocolNode or not self.process_ready():
            raise ValueError('GG_VALIDATOR_PROOF_UNAVAILABLE')
        epoch=self._check_proof_epoch()
        with self._lock:
            core=self._checked_query_certificate(packet)
        _,identifier=certificate_tip(core,self.anchor)
        state=core['state']
        selector=inclusion_selector(start,limit,include_sdk_window=include_sdk_window,route_wallets=route_wallets)
        request={'certificate_hash':identifier,'state_root':state['state_root'],'selector':selector}
        self._check_proof_epoch(epoch)
        try:
            reply=self._query('/gg/financial-dag/inclusion',state['height'],pack(request))
        finally:
            self._check_proof_epoch(epoch)
        return check_inclusion_page(reply,state,selector,error='GG_SCAN_INCLUSION_INVALID')

    def _account_witness(self,core,address):
        from backend.gg_financial_dag import account_address
        address=account_address(address)
        value=self._query(ACCOUNT_PROOF_PATH,core['state']['height'],pack(address))
        return {**core,'financial_account':value,'expected_financial_account':address}

    def _registry_state(self,height,selector):
        if not getattr(self,'_registry_state_unsupported',False):
            try:
                result=self._query('/gg/financial-dag/registry-state-proof',height,pack(selector),maximum=256*1024)
            except NativeQueryPathUnsupported:
                self._registry_state_unsupported=True
            else:
                if (type(result) is not dict or set(result)!={'schema','state','registry'}
                        or result['schema']!='gg.financial.registry-state-proof.v1'
                        or type(result['state']) is not dict or type(result['registry']) is not dict):
                    raise ValueError('GG_FINANCIAL_REGISTRY_PROOF')
                return result['state'],result['registry']
        return self._query('/gg/state',height),None

    def _registry_witness(self,core,selector,*,witness=None):
        value=self._query('/gg/financial-dag/registry-proof',core['state']['height'],pack(selector)) if witness is None else witness
        return {**core,'financial_registry':value,'expected_financial_registry':deepcopy(selector)}

    def _remember_selected_producer(self,core,selector,verified):
        if selector['namespace']!='producers' or not verified['financial_registry_exists']:return
        record=unpack(base64.b64decode(verified['financial_registry_value'],validate=True));key=selector['key']
        previous=self._records.get(key)
        if previous is None or core['state']['height']>=previous[1]:self._records[key]=(record,core['state']['height'])
        self._records.move_to_end(key)
        while len(self._records)>256:self._records.popitem(last=False)
        self._published_records=tuple(self._records.items())

    def _remember_certified_parent(self,proof):
        index=int(proof['financial_block']['context']['order_index'])
        previous=self._certified_parent_proofs.get(index)
        if previous is None or proof['state']['height']>=previous['state']['height']:
            self._certified_parent_proofs[index]=deepcopy(proof)
        if len(self._certified_parent_proofs)>protocol.RECENT_PARENT_WINDOW:
            del self._certified_parent_proofs[min(self._certified_parent_proofs)]

    def preferred_parent(self,packet,producer,own_parent):
        """Use existing verified observations without fetching on the signing path."""
        with self._lock:
            proofs=getattr(self,'_certified_parent_proofs',{})
            for index in sorted(proofs,reverse=True):
                proof=proofs[index]
                candidate=protocol.recent_foreign_parent(proof,packet,producer,own_parent)
                if candidate is not None:return candidate,deepcopy(proof)
        return None

    def account_witness(self,address,*,packet=None):
        """Fetch input for wallet verification, without asserting a leaf result."""
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        with self._lock:
            core=self.certified_state() if packet is None else self._checked_query_certificate(packet)
            return self._account_witness(core,address)

    def selected_verification(self,kind,selector,*,packet=None):
        """Return the exact selected packet with its SDK-verified result."""
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        with self._lock:
            combine_certificate=False
            if packet is None and kind=='registry' and type(self) is OwnedProtocolNode:
                core,already_verified=self._read_live_certificate()
                if not already_verified:
                    # A same-height disagreement must reach the independent
                    # certificate/conflict path before any selector can fail.
                    if self._tip is not None and core['state']['height']+1==self._tip[0]:
                        self._verify_and_store_certificate(core,core)
                    else:
                        combine_certificate=True
            else:
                core=self.certified_state() if packet is None else self._checked_query_certificate(packet)
            # The live certificate is already SDK-verified. Any other caller
            # packet is checked before its height can select a native query.
            # The selected proof still verifies the entire certificate below.
            if kind=='account':
                from backend.gg_financial_dag import verify_account
                proof=self._account_witness(core,selector)
                return proof,verify_account(proof,self.anchor,selector,binary=self.binary,stamp=self._stamp)
            if kind=='registry':
                proof=self._registry_witness(core,selector)
                if combine_certificate:
                    verified=self._verify_and_store_certificate(core,proof,registry=selector)
                else:
                    verified=protocol.verify_selected(proof,self.anchor,binary=self.binary,stamp=self._stamp,registry=selector)
                self._remember_selected_producer(core,selector,verified)
                return proof,verified
            elif kind=='block':path=BLOCK_PROOF_PATH;field='financial_block';expected='expected_financial_block';kwargs={'block':selector}
            elif kind=='reward':path='/gg/financial-dag/reward-proof';field='financial_reward';expected='expected_financial_reward';kwargs={'reward':selector}
            elif kind=='receipt':
                from backend import gg_financial_wire as wire
                if (not isinstance(selector,dict) or set(selector) not in ({'block','index'},{'block','index','transaction_id'})
                        or type(selector['index']) is not int or not 0<=selector['index']<wire.MAX_PAYMENTS):
                    raise ValueError('GG_PROTOCOL_RECEIPT_SELECTOR')
                block=protocol._hash(selector['block']);index=selector['index']
                if 'transaction_id' in selector:
                    transaction_id=protocol._hash(selector['transaction_id'])
                else:
                    from backend.gg_protocol_producer import decode_core
                    payments=decode_core(self.original_core(block),self.anchor)['body']['payments']
                    if index>=len(payments):raise ValueError('GG_PROTOCOL_RECEIPT_SELECTOR')
                    transaction_id=wire.intent_id(pack(payments[index]))
                # ABCI takes the position. The SDK still binds that position
                # and the exact transaction, even when supplied by the wallet.
                selector={'block':block,'index':index}
                path=RECEIPT_PROOF_PATH;field='financial_receipt';expected='expected_financial_receipt';kwargs='receipt'
            else:raise ValueError('GG_PROTOCOL_QUERY_KIND')
            value=self._query(path,core['state']['height'],pack(selector));result={**core,field:value,expected:deepcopy(selector)}
            if kwargs=='receipt':
                from backend.gg_financial_dag import verify_receipt
                result[expected]={'block':selector['block'],'index':selector['index'],'transaction_id':transaction_id}
                verified=verify_receipt(result,self.anchor,expected_transaction_id=transaction_id,binary=self.binary,stamp=self._stamp)
            else:
                verified=protocol.verify_selected(result,self.anchor,binary=self.binary,stamp=self._stamp,**kwargs)
                if self.role=='VALIDATOR' and kind=='block' and verified.get('financial_block_verified') is True:
                    self._remember_certified_parent(result)
            return result,verified

    def original_core(self,identifier,*,check=lambda:None):
        """Read bounded public chunks from this exact owned native journal."""
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        from backend.gg_protocol_producer import decode_core,core_id
        protocol._hash(identifier)
        with self._lock:
            chunks=[];offset=0;total=None;expected=None
            while total is None or offset<total:
                check()
                value=self._query(ORIGINAL_CORE_PATH,None,pack({'block':identifier,'max_bytes':32768,'offset':offset}))
                if (not isinstance(value,dict) or set(value)!={'block','data','offset','schema','total_bytes','wire_hash'}
                        or value['schema']!='gg.financial.original-core-chunk.v1' or value['block']!=identifier or value['offset']!=offset
                        or type(value['total_bytes']) is not int or not 0<value['total_bytes']<=32*1024*1024):raise ValueError('GG_PROTOCOL_ORIGINAL_CHUNK')
                if total is None:total=value['total_bytes'];expected=protocol._hash(value['wire_hash'])
                if value['total_bytes']!=total or value['wire_hash']!=expected:raise ValueError('GG_PROTOCOL_ORIGINAL_CHANGED')
                data=base64.b64decode(value['data'],validate=True)
                if len(data)!=min(32768,total-offset):raise ValueError('GG_PROTOCOL_ORIGINAL_CHUNK')
                chunks.append(data);offset+=len(data)
            raw=b''.join(chunks)
            if hashlib.sha256(raw).hexdigest()!=expected or core_id(decode_core(raw,self.anchor))!=identifier:raise ValueError('GG_PROTOCOL_ORIGINAL_CHANGED')
            check()
            return raw

    def _refresh_local_history(self):
        # Publish one immutable observation tied to the exact native epoch.
        process=self._node['process']
        try:
            if self.role not in ('VALIDATOR','REPLICA') or not self._alive():
                raise ValueError('GG_PROTOCOL_LOCAL_HISTORY_UNAVAILABLE')
            value=self._query('/gg/protocol/local-history-status')
            checked=local_history.validate_report(value,self.anchor['genesis_hash'])
            if self._node['process'] is not process or not self._alive():
                raise ValueError('GG_PROTOCOL_LOCAL_HISTORY_UNAVAILABLE')
            self._local_history_record=(process,checked,time.time(),False)
        except (OSError,ValueError,KeyError,TypeError,http.client.HTTPException):
            self._local_history_record=(process,None,None,True)

    def proposal_work_observation(self):
        epoch=self._check_proof_epoch()
        for version in (b'v3',b''):
            try:
                native_sample=self._public_query(epoch,'/gg/protocol/local-proposal-work',0,version)
                break
            except ValueError as error:
                if str(error)!='GG_VALIDATOR_QUERY_REJECTED':raise
        else:
            raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_UNAVAILABLE') from None
        schema=native_sample.get('schema') if type(native_sample) is dict else None
        timed=schema=='gg.financial.local-proposal-work.v3'
        phases=('prepare','process','empty_prepare','empty_process') if timed else ('prepare','process')
        if (schema not in ('gg.financial.local-proposal-work.v1','gg.financial.local-proposal-work.v2','gg.financial.local-proposal-work.v3')
                or set(native_sample)!={'schema',*phases}):
            raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID')
        fields={'height','input_count','proposal_bytes','execution_ns','durable_stage_ns','total_ns'}
        if timed:fields.add('lock_wait_ns')
        for phase in phases:
            row=native_sample[phase]
            if row is None:continue
            preparing=phase.endswith('prepare')
            outcomes=('EMPTY','PREPARED','STAGING_LIMIT','ERROR') if preparing else ('ACCEPT','REJECT','ERROR')
            has_admission=preparing and schema!='gg.financial.local-proposal-work.v1'
            required=fields|{'outcome'}
            if has_admission:required.add('admission')
            if timed:required.add('started_unix_ns')
            if (type(row) is not dict or set(row)!=required or row['outcome'] not in outcomes
                    or any(type(row[key]) is not int or not 0<=row[key]<=2**63-1 for key in fields)
                    or row['height']==0 or row['proposal_bytes']>64*1024*1024
                    or row['execution_ns']+row['durable_stage_ns']+row.get('lock_wait_ns',0)>row['total_ns']):
                raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID')
            if timed and (type(row['started_unix_ns']) is not str
                    or re.fullmatch(r'[1-9][0-9]{0,18}',row['started_unix_ns']) is None
                    or int(row['started_unix_ns'])>2**63-1
                    or (row['input_count']==0)!=phase.startswith('empty_')
                    or row['input_count']==0 and row['proposal_bytes']!=0):
                raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID')
            if has_admission:
                counts=row['admission']
                rejected={'epoch_mismatch','anchor_mismatch','other_mining_work','other_rejected'}
                if (type(counts) is not dict or set(counts)!=rejected|{'checked'}
                        or any(type(value) is not int or not 0<=value<=row['input_count'] for value in counts.values())
                        or sum(counts[key] for key in rejected)>counts['checked']):
                    raise ValueError('GG_PROTOCOL_LOCAL_PROPOSAL_WORK_INVALID')
        packet=self._packet
        certificate=None
        if packet is not None and getattr(self,'_verified_native_epoch',None) is epoch[0]:
            commit=packet['signed_header']['commit']
            round_=commit.get('round')
            if type(round_) is int and 0<=round_<2**31:
                height,_=certificate_tip(packet,self.anchor)
                certificate={'height':height,'round':round_}
        self._check_proof_epoch(epoch)
        return {'schema':'gg.protocol.proposal-work-observation.v1','local_abci_work':native_sample,
                'certified_commit':certificate,'observed_monotonic_ns':str(time.monotonic_ns())}

    def local_history_observation(self):
        # Runtime snapshots must not acquire the signing/recovery work lock or
        # do IO. Recheck freshness even if the last complete poll is cached.
        if self.role=='LIGHT':
            return local_history.observation(None,self.anchor['genesis_hash'],self.role,running=False)
        current=self._node;process=current.get('process')
        saved,report,observed_at,error=getattr(self,'_local_history_record',(None,None,None,False))
        running=self._alive()
        try:
            epoch=self._check_proof_epoch()
            running=running and epoch[0] is current
        except ValueError:
            running=False
        if current is not self._node or process is not saved:
            report=None;observed_at=None;error=False
        return local_history.observation(report,self.anchor['genesis_hash'],self.role,
            running=running,observed_at=observed_at,error=error)

    def _poll_producer_records(self,core,producer_keys,maximum_records):
        keys=sorted(set(self.anchor['genesis']['financial_dag']['producers'])|set(producer_keys))
        if len(keys)>256:raise ValueError('GG_PROTOCOL_SELECTED_PRODUCER_LIMIT')
        # Reuse the records only while the SDK-certified root and set of
        # requested keys match. Each row retains its original proof height.
        observation=(pack(core['state']['protocol']['producer_root']),tuple(keys))
        if self._registry_observation!=observation:
            self._registry_observation=observation;self._registry_observed_count=0
        for _ in range(min(maximum_records,len(keys)-self._registry_observed_count)):
            key=keys[self._record_cursor%len(keys)]
            self.selected_proof('registry',{'namespace':'producers','key':key},packet=core)
            self._record_cursor+=1;self._registry_observed_count+=1

    def poll(self,*,producer_keys=(),maximum_records=4):
        with self._lock:
            if type(maximum_records) is not int or not 0<=maximum_records<=16:raise ValueError('GG_PROTOCOL_VIEW_BUDGET')
            core=self.certified_state()
            observed_at_ns=time.monotonic_ns()
            network=self._rpc('net_info');peers=network.get('peers',[])
            if not isinstance(peers,list) or len(peers)>80:raise ValueError('GG_PROTOCOL_PEER_VIEW')
            self._peers=[{'node_id':row['node_info']['id'],'remote_ip':row['remote_ip'],'outbound':row['is_outbound'],
                          'basis':'NATIVE_AUTHENTICATED_TRANSPORT_NOT_MONETARY_OR_VOTING_AUTHORITY'} for row in peers]
            self._last_contact=time.time()
            if self.role!='REPLICA' or self.sync_ready():
                self._poll_producer_records(core,producer_keys,maximum_records)
            self._refresh_local_history()
            self._last_error=''
            return {**self.snapshot(),'_certified_observed_monotonic_ns':observed_at_ns}

    def snapshot(self):
        packet=self._packet
        process_ready=self.process_ready();synced=self.sync_ready();certificate_clock=None
        if packet is not None and not self._fault and process_ready:
            try:certificate_clock=str(certificate_time_ns(packet))
            except ValueError:pass
        ready=process_ready and synced and certificate_clock is not None
        # A syncing node may still serve valid historical SDK proofs. Sync
        # status controls current readiness, never the meaning of that history.
        state=packet['state'] if packet is not None and not self._fault and process_ready else None;commitment=state['financial_dag'] if state else None
        rows=[];owner=self.owner.descriptor()['public_keys'][0]
        for key,(record,height) in sorted(getattr(self,'_published_records',())):
            body=record['invite']['body'];local=body['owner_peer_key']==owner
            rows.append({'index':len(rows),'producer_key':key,'owner_peer_key':body['owner_peer_key'],'node_key':body['node_key'],
                         'display_name':base64.b64decode(body['label_utf8'],validate=True).decode('utf-8')+' · '+body['platform']+' · '+key[:8],
                         'label':base64.b64decode(body['label_utf8'],validate=True).decode('utf-8'),'platform':body['platform'],'local':local,
                         'reward_account':body['reward_account'],
                         'producer_enabled':True,'local_signer_ready':local and body['node_key']==self.node_key and key in self.owner.descriptor()['public_keys'][1:],
                         'proposals':record['sequence'],'transactions':record['attempts'],'certified_sequence':record['sequence'],'last_block':record['head'] if record['sequence']!='0' else None,
                         'record_height':height,'identity_basis':'SIGNED_REGISTRATION_AND_SDK_CERTIFIED_RECORD','platform_is_hardware_attestation':False})
        committee=deepcopy(state['protocol']['committee']['members']) if state else []
        if state and state['protocol'].get('pending_committee') and state['height']+1>=int(state['protocol']['pending_committee']['effective_height']):committee=deepcopy(state['protocol']['pending_committee']['next']['members'])
        power=next((row['power'] for row in committee if row['validator_key']==self.member['validator_key']),'0') if self.role=='VALIDATOR' else '0'
        connected=bool(self._alive() and self._last_contact is not None and time.time()-self._last_contact<=5 and self._peers)
        peers=deepcopy(self._peers) if connected else []
        for peer in peers:
            identity=next((row for row in rows if hashlib.sha256(bytes.fromhex(row['node_key'])).digest()[:20].hex()==peer['node_id']),None)
            peer['label']=identity['display_name'] if identity else 'Peer '+peer['node_id'][:12]
        return {'schema':'gg.protocol.node-observation.v1','state':'FAULT' if self._fault else 'RECOVERING' if getattr(self,'_recovering',False) else 'WAITING_FOR_CERTIFICATE' if process_ready and certificate_clock is None else 'SYNCING' if process_ready and not synced else 'RUNNING' if ready else 'STOP_PENDING' if self._alive() else 'STOPPED','mode':'FINANCIAL_SDK_CERTIFIED_VIEW',
                'chain_id':self.anchor['genesis']['chain_id'],'network_id':self.anchor['genesis']['financial_dag']['network_id'],'environment':self.anchor['genesis']['protocol']['environment'],
                'role':self.role,'consensus_signing':ready and self.consensus_signing_ready(power),'node_ready':ready,'node_key':self.node_key,'native_pid':self._node['process'].pid if self._alive() else None,
                'committee':committee,'voting_power':power,'resources':self.resource_observation(),
                'certificate_height':self._tip[0] if self._tip else None,'certificate_received_at':self._verified_at,'certificate_is_network_liveness':False,
                'certificate_time_ns':certificate_clock,'certified_time_ns':state['protocol']['time_ns'] if state else None,'last_state_advance_at':self._verified_at,
                'state_root':state['state_root'] if state else None,'certified_blocks':commitment['blocks'] if commitment else None,
                'certified_rule_version':certified_rule_version(packet) if state else None,
                'certified_transactions':commitment['applied'] if commitment else None,'rejected_transactions':commitment['rejected'] if commitment else None,
                'producer_count':int(state['protocol']['producer_root']['count']) if state else None,'producers':rows,'producer_rows_scope':'SELECTED_CERTIFIED_RECORDS_WITH_INDIVIDUAL_HEIGHTS',
                'network_contact_at':self._last_contact,'connection_state':'SYNCING' if connected and not synced else 'CONNECTED' if connected else 'UNOBSERVED','peers':peers,
                'economic_state':deepcopy(state['protocol']['economics']) if state else None,'fee_pot_atomic':state['protocol']['fee_pot_atomic'] if state else None,
                'account_tree':deepcopy(state.get('account_tree')) if state else None,
                'local_history':self.local_history_observation(),
                'local_full_history_replayed':False,'last_error':self._fault or self._last_error,'producer_work_running':False}

    def close(self):
        with self._lock:
            self.stop();self._closed=True;_OWNED.discard(self)


def shutdown():
    for node in tuple(_OWNED):node.close()


atexit.register(shutdown)
