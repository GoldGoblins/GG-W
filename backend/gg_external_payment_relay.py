"""Finite exact-LIGHT transport for retained external originals.

No implicit node/context construction, global history, provider fallback, raw
CLI command, account key, new SDK child or process quota is introduced. A
caller owns the already-started LIGHT and explicitly activated verifier.
"""
import base64
from copy import deepcopy
import math
from pathlib import Path
import struct
import threading
import time

from backend import gg_owned_public_verification as owned
from backend import gg_financial_protocol as protocol,gg_financial_dag as financial
from backend import gg_financial_economy as economy,gg_financial_wire as wire
from backend import gg_native_pipe_lifecycle as pipes
from backend.gg_external_payment_sender import ExternalPaymentRelay
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_protocol_transport import ProofTransportClient,SCHEMA,MAX_FRAME,_transport_budget,_code,_traffic_response
from backend.gg_node_store import pack,unpack
from backend.gg_dag_checkpoint import certificate_tip,make_conflict_evidence


class OwnedLightExternalPaymentRelay(ExternalPaymentRelay):
    """One bounded owner-fenced IPC caller; ordinary close leaves LIGHT alive.

    Deadline/cancellation can stop ONLY the captured transport process while
    this adapter has an in-flight call. Its normal owner retains process/pipe
    teardown duties. No worker or stream is replaced on an uncertain result.
    OS operations and synchronous caller checks are not hard-realtime tasks.
    """
    def __init__(self,node,verification,*,retain=None):
        if (type(node) is not LightProtocolNode or type(verification) is not owned.OwnedPublicVerification
                or verification.node is not node or owned.current(required=True) is not verification
                or type(node._transport) is not ProofTransportClient):
            raise ValueError('GG_EXTERNAL_OWNED_LIGHT_REQUIRED')
        self._node=node;self.verification=verification;self.owner=node.owner
        self.pin=verification.pin;self.binary=verification.binary;self.stamp=verification.stamp
        self._profile=node.profile;self._transport=node._transport;self._epoch=node._node
        self._process=self._transport.process;self._endpoint=deepcopy(node.endpoint)
        self.worker_key=node.node_key;self.receiver_key=self._endpoint['server_key']
        self._deadline=verification.deadline;self._cancel=verification._caller_cancel
        self._owners=self._protected_owners=(node.owner,node.profile)
        self._own_budget=_transport_budget(self._transport._transport_budget)
        self._peer_budget=_transport_budget(self._transport._peer_budget)
        self._stop=threading.Event();self._finished=threading.Event()
        self._operation=threading.Lock();self._state=threading.Lock()
        self._inflight=False;self._active_thread=None;self._resource_retired=False
        self._watcher=None;self._constructing=True;self._constructor=threading.get_ident()
        if retain is not None and not callable(retain):raise ValueError('GG_EXTERNAL_OWNED_LIGHT_REQUIRED')
        try:
            if retain is not None:retain(self)  # Publish exact initialized cleanup duty.
            with pipes.TRANSPORT_PIPE_INIT.construction(self._owners) as reservation:
                reservation.attach(self);pipes.bind_owned_pipe(self,self._owners);self.check()
                self._watcher=threading.Thread(target=self._watch,name='GG-external-relay-deadline',daemon=True)
                self._watcher.start();self.check()
        finally:self._constructing=False

    def check(self):
        if self._stop.is_set() or self._cancel.is_set() or time.monotonic()>=self._deadline:
            raise ValueError('GG_EXTERNAL_RELAY_STOPPED')
        context=self.verification;context.check()
        if self._stop.is_set() or self._cancel.is_set() or time.monotonic()>=self._deadline:
            raise ValueError('GG_EXTERNAL_RELAY_STOPPED')
        if getattr(owned.native._verify_public,'_owned_public_verification_v1',False) is not True:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_HOOK_REQUIRED')
        if (owned.current(required=True) is not context or context.node is not self._node
                or context.owner is not self.owner or context.profile is not self._profile
                or context.deadline!=self._deadline or context._caller_cancel is not self._cancel
                or context.pin!=self.pin or context.binary!=self.binary or context.stamp!=self.stamp
                or self._node._transport is not self._transport or self._node._node is not self._epoch
                or self._transport.process is not self._process or self._node.endpoint!=self._endpoint
                or self._node.node_key!=self.worker_key or not self._node.process_ready()
                or self._transport._transport_budget!=self._own_budget or self._transport._peer_budget!=self._peer_budget):
            raise ValueError('GG_EXTERNAL_RELAY_EPOCH_CHANGED')

    def _remaining(self,deadline):
        if type(deadline) not in (int,float) or not math.isfinite(deadline) or deadline!=self._deadline:
            raise ValueError('GG_EXTERNAL_RELAY_DEADLINE_CHANGED')
        self.check();return max(0,self._deadline-time.monotonic())

    def _retire_transport(self, cause=''):
        # Called under _state, while this exchange still owns the exact pipe.
        if self._transport.process is self._process:
            if cause and not getattr(self._transport,'_terminal_error',''):
                self._transport._terminal_error=cause
            self._transport._closed=True

    def _interrupt(self, *, expired=False):
        if not self._state.acquire(blocking=False):return False
        try:
            if self._inflight:
                # Keep request/control ownership until the actual kill call
                # returns. A paused OS call may retain this watcher and its
                # owner fence; it cannot fire after another user takes IPC.
                self._retire_transport('GG_PROTOCOL_RELAY_DEADLINE' if expired else '')
                try:self._process.kill()
                except OSError:pass
            return True
        finally:self._state.release()

    def _watch(self):
        expired=False
        try:
            while True:
                self._stop.wait(min(.025,max(0,self._deadline-time.monotonic())))
                stopped=self._stop.is_set() or self._cancel.is_set()
                expired=expired or (not stopped and time.monotonic()>=self._deadline)
                if stopped or expired:
                    self._stop.set()
                    if self._interrupt(expired=expired):return
                    self._finished.wait(.001)
        finally:self._finished.set()

    def request_stop(self):
        # Only the owned watcher performs a potentially delayed OS kill.
        # Owner close stays nonblocking and retains that exact thread.
        self._stop.set()

    def close(self):
        if self._resource_retired:return
        self.request_stop()
        if (self._constructing and self._constructor!=threading.get_ident()
                or not self._operation.acquire(blocking=False)):
            raise pipes.NativePipeStopPending()
        try:
            watcher=self._watcher
            if watcher is not None and watcher is not threading.current_thread():
                try:watcher.join(min(.025,max(0,self._deadline-time.monotonic())))
                except RuntimeError:
                    if watcher.ident is not None or watcher.is_alive():raise pipes.NativePipeStopPending() from None
                if watcher.is_alive():raise pipes.NativePipeStopPending()
            self._resource_retired=True;pipes.release_owned_pipe(self)
        finally:self._operation.release()

    def _lock(self,lock,deadline):
        while not lock.acquire(blocking=False):
            self._cancel.wait(min(.025,self._remaining(deadline)))

    def _read_exact(self,length,deadline):
        result=[]
        while length:
            self._remaining(deadline);raw=self._process.stdout.read(length)
            if not raw:raise ValueError('GG_PROTOCOL_RELAY_DISCONNECTED')
            result.append(raw);length-=len(raw)
        return b''.join(result)

    def _validate_request(self,value):
        shapes={'state':{'method'},'transition':{'method','epoch'},
            'query':{'method','path','height','selector'},
            'account_challenge':{'method','header'},'account_open':{'method','header','solution'},
            'account_chunk':{'method','document_hash','offset','data'},'account_finish':{'method','document_hash','retry'}}
        if type(value) is not dict or set(value)!=shapes.get(value.get('method'),set()):raise ValueError('GG_EXTERNAL_RELAY_METHOD')
        if value['method']=='query' and value['path'] not in ('/gg/financial-dag/account-proof','/gg/financial-dag/receipt'):
            raise ValueError('GG_EXTERNAL_RELAY_METHOD')
        if value['method']=='account_finish' and value['retry'] is not False:raise ValueError('GG_EXTERNAL_RELAY_RETRY_FORBIDDEN')
    def _request(self,value,deadline):
        self._validate_request(value)
        raw=pack(value)
        if len(raw)>65536:raise ValueError('GG_PROTOCOL_RELAY_REQUEST_LIMIT')
        return self._exchange(raw,deadline)

    def traffic_observation(self,*,deadline):
        """Sample this exact native client's cumulative encrypted TCP bytes."""
        self._remaining(deadline);self._transport._require_traffic()
        return self._exchange(None,deadline,traffic=True)

    def _exchange(self,raw,deadline,*,traffic=False):
        self._remaining(deadline)
        if self._active_thread==threading.get_ident():raise ValueError('GG_EXTERNAL_RELAY_REENTRANT')
        locks=[];handed_off=False;accepted_response=False
        try:
            for lock in (self._operation,self._transport._control,self._transport._write_lock):
                self._lock(lock,deadline);locks.append(lock)
                if lock is self._operation:self._active_thread=threading.get_ident()
            self._remaining(deadline)
            if traffic:
                self._transport._require_traffic();counter=0
                frame=pack({'schema':SCHEMA,'event':'LOCAL_TRAFFIC','genesis_hash':self.pin['genesis_hash'],'id':0})
            else:
                interval=max(self._own_budget['client_interval_micros'],self._peer_budget['client_interval_micros'])/1000000
                delay=max(interval,self._transport._backoff)-(time.monotonic()-self._transport._last_request)
                until=time.monotonic()+max(0,delay)
                while time.monotonic()<until:
                    self._cancel.wait(min(.025,max(0,until-time.monotonic()),self._remaining(deadline)))
                counter=self._transport._counter
                if type(counter) is not int or not 0<=counter<2**63-1:raise ValueError('GG_PROTOCOL_RELAY_RESPONSE')
                counter+=1
                frame=pack({'schema':SCHEMA,'event':'REQUEST','genesis_hash':self.pin['genesis_hash'],'id':counter,'payload':unpack(raw)})
            encoded=struct.pack('>I',len(frame))+frame
            self._lock(self._state,deadline)
            try:
                self._remaining(deadline)
                # Counter reservation and in-flight ownership are one commit.
                # Every possible failing preflight precedes this boundary.
                if not traffic:
                    self._transport._counter=counter;self._transport._last_request=time.monotonic()
                handed_off=True;self._inflight=True
            finally:self._state.release()
            if self._process.stdin.write(encoded)!=len(encoded):raise ValueError('GG_PROTOCOL_RELAY_DISCONNECTED')
            self._process.stdin.flush()
            length=struct.unpack('>I',self._read_exact(4,deadline))[0]
            if not 0<length<=MAX_FRAME:raise ValueError('GG_PROTOCOL_RELAY_FRAME_LIMIT')
            result=unpack(self._read_exact(length,deadline));self._remaining(deadline)
            if traffic:
                observation=_traffic_response(result,self.pin['genesis_hash']);accepted_response=True
                return observation
            if (type(result) is not dict or set(result)-{'schema','event','genesis_hash','id','payload','error'}
                    or result.get('schema')!=SCHEMA or result.get('event')!='RESPONSE'
                    or result.get('genesis_hash')!=self.pin['genesis_hash'] or result.get('id')!=counter):
                raise ValueError('GG_PROTOCOL_RELAY_RESPONSE')
            if 'payload' not in result and not result.get('error'):raise ValueError('GG_PROTOCOL_RELAY_RESPONSE')
            accepted_response=True;self._transport.last_contact=time.time()
            if result.get('error'):
                if result['error'] in ('GG_PROTOCOL_RELAY_LIMIT','GG_PROTOCOL_RELAY_QUEUE_FULL','GG_PROTOCOL_RELAY_TIMEOUT'):
                    self._transport._backoff=min(2,max(.135,self._transport._backoff*2))
                raise ValueError(_code(ValueError(result['error'])))
            self._transport._backoff=0
            if 'payload' not in result:raise ValueError('GG_PROTOCOL_RELAY_RESPONSE')
            return deepcopy(result['payload'])
        except BaseException as error:
            if handed_off and not accepted_response:
                # A partial/unknown response can never be handed to another
                # normal caller. Mark the exact captured pipe unusable before
                # shared control is released. Its existing owner retains all
                # normal terminal/pipe cleanup duties; there is no replacement.
                with self._state:
                    cause=''
                    if not self._cancel.is_set() and not self._stop.is_set():
                        cause=('GG_PROTOCOL_RELAY_DEADLINE' if time.monotonic()>=deadline else
                               'GG_PROTOCOL_RELAY_DISCONNECTED' if isinstance(error,OSError) else _code(error))
                    self._retire_transport(cause)
                    self._stop.set()
            if isinstance(error,OSError):raise ValueError('GG_PROTOCOL_RELAY_DISCONNECTED') from None
            raise
        finally:
            # The pre-handoff ownership check can call synchronous caller code
            # under state; no control release precedes a delayed watcher kill.
            if locks and locks[0] is self._operation:
                with self._state:self._inflight=False
                self._active_thread=None
            for lock in reversed(locks):lock.release()

    def _catch_up(self,packet,deadline):
        if (type(packet) is not dict or not protocol.BASE<=set(packet)
                or set(packet)-protocol.BASE-{'committee_transitions'}
                or packet['genesis']!=self.pin['genesis'] or packet['genesis_hash']!=self.pin['genesis_hash']):
            raise ValueError('GG_PROTOCOL_LIGHT_STATE')
        state=packet['state']['protocol'];epoch=int(state['committee']['epoch'])
        if state.get('pending_committee') is not None:epoch=int(state['pending_committee']['next']['epoch'])
        if not 0<=epoch<=1000000:raise ValueError('GG_COMMITTEE_HISTORY_LIMIT')
        self.verification.refresh()
        for selected in range(self.verification.epoch+1,min(epoch,self.verification.epoch+6)+1):
            self._remaining(deadline);self.verification.append(self._request({'method':'transition','epoch':selected},deadline))
        if epoch>self.verification.epoch:raise ValueError('GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED')

    def certified_packet(self,*,deadline):
        packet=self._request({'method':'state'},deadline);self._catch_up(packet,deadline)
        protocol.verify_selected(packet,self.pin,binary=self.binary,stamp=self.stamp);self._remaining(deadline)
        self._remember_certificate(packet,deadline)
        self._remaining(deadline)
        return deepcopy(packet)

    def _remember_certificate(self,packet,deadline):
        """Retain the existing LIGHT's durable floor after owned SDK verification.

        A new adapter does not start a new trust timeline. A previous durable
        profile commit may also be ahead of the in-memory cache after an
        interrupted update, so both floors participate in the comparison.
        """
        locks=[]
        try:
            for lock in (self._node._lock,self._profile._lock):
                self._lock(lock,deadline);locks.append(lock)
            self._remaining(deadline)
            node=self._node;tip=certificate_tip(packet,self.pin)
            cached=deepcopy(node._packet);saved=deepcopy(self._profile.public_certificate())
            cached_tip=None if cached is None else certificate_tip(cached,self.pin)
            if cached_tip!=node._tip:raise ValueError('GG_EXTERNAL_LIGHT_CERTIFICATE_CONTEXT')
            previous=[value for value in (saved,cached) if value is not None]
            if any(tip[0]<certificate_tip(value,self.pin)[0] for value in previous):
                raise ValueError('GG_PROTOCOL_CERTIFICATE_REWIND')
            conflict=next((value for value in previous
                if certificate_tip(value,self.pin)[0]==tip[0] and certificate_tip(value,self.pin)!=tip),None)
            if conflict is not None:
                # Incoming was verified by certified_packet. Reverify the
                # exact prior proof too before recording a quorum conflict.
                protocol.verify_selected(conflict,self.pin,binary=self.binary,stamp=self.stamp)
                self._remaining(deadline)
                node._fault='GG_CONSENSUS_CONFLICTING_CERTIFICATE'
                evidence=make_conflict_evidence(conflict,packet,self.pin)
                if saved not in evidence['certificates']:
                    # A valid higher cached floor can predate a durable write
                    # in older clients. Persist that verified prior first.
                    self._profile.remember_certificate(conflict)
                self._profile.remember_conflict(evidence)
                raise ValueError(node._fault)
            # A failed durable write must never advance the in-memory floor.
            self._profile.remember_certificate(packet)
            if node._tip!=tip:node._verified_at=time.time()
            node._packet,node._tip=deepcopy(packet),tip
            node._last_contact=time.time()
        finally:
            for lock in reversed(locks):lock.release()

    def account_proof(self,address,*,deadline):
        address=financial.account_address(address);core=self.certified_packet(deadline=deadline)
        value=self._request({'method':'query','path':'/gg/financial-dag/account-proof','height':core['state']['height'],'selector':address},deadline)
        return {**core,'financial_account':value,'expected_financial_account':address}

    def receipt_proof(self,block,index,transaction_id,*,deadline):
        protocol._hash(block);protocol._hash(transaction_id)
        if type(index) is not int or not 0<=index<wire.MAX_PAYMENTS:raise ValueError('GG_PROTOCOL_RECEIPT_SELECTOR')
        core=self.certified_packet(deadline=deadline)
        value=self._request({'method':'query','path':'/gg/financial-dag/receipt','height':core['state']['height'],'selector':{'block':block,'index':index}},deadline)
        packet={**core,'financial_receipt':value,'expected_financial_receipt':{'block':block,'index':index,'transaction_id':transaction_id}}
        financial.verify_receipt(packet,self.pin,expected_transaction_id=transaction_id,binary=self.binary,stamp=self.stamp)
        self._remaining(deadline);return deepcopy(packet)

    def challenge(self,header,*,deadline):
        value=self._request({'method':'account_challenge','header':deepcopy(header)},deadline)
        if type(value) is not dict or 'certificate' not in value:raise ValueError('GG_EXTERNAL_ADMISSION_CHALLENGE')
        self._catch_up(value['certificate'],deadline);return deepcopy(value)

    def solve(self,job,*,deadline,check):
        def guard():self._remaining(deadline);check();self._remaining(deadline)
        guard();key=self._profile.native_node_signer()
        if key.pubkey().hex()!=self.worker_key:raise ValueError('GG_EXTERNAL_RELAY_EPOCH_CHANGED')
        solution,_,_=economy.mine_work(deepcopy(job),key,0,2**20,check=guard);guard()
        if solution is None:raise ValueError('GG_PROTOCOL_RELAY_ADMISSION_ATTEMPTS_FINISHED')
        return deepcopy(solution)

    def open(self,header,solution,*,deadline):
        return self._request({'method':'account_open','header':deepcopy(header),'solution':deepcopy(solution)},deadline)

    def chunk(self,document_hash,raw,*,deadline):
        import hashlib
        if type(raw) is not bytes or not 0<len(raw)<=4096 or hashlib.sha256(raw).hexdigest()!=document_hash:raise ValueError('GG_EXTERNAL_DOCUMENT_BOUND')
        return self._request({'method':'account_chunk','document_hash':document_hash,'offset':0,'data':base64.b64encode(raw).decode('ascii')},deadline)

    def finish(self,document_hash,*,retry,deadline):
        if retry is not False:raise ValueError('GG_EXTERNAL_RELAY_RETRY_FORBIDDEN')
        return self._request({'method':'account_finish','document_hash':protocol._hash(document_hash),'retry':False},deadline)


class OwnedLightProofRelay(OwnedLightExternalPaymentRelay):
    """The same exact bounded IPC owner, exposing only existing proof reads.

    Separate allowlist: an ordinary proof scope can never use account upload,
    an operation, pool work, or any mutating transport method.
    """
    def _validate_request(self, value):
        shapes = {'state': {'method'}, 'state_compact': {'method'}, 'transition': {'method', 'epoch'},
                  'account_capabilities': {'method'}, 'pool_info': {'method'},
                  'account_status': {'method', 'document_hash'},
                  'account_receipt': {'method', 'document_hash', 'nonce'},
                  'query': {'method', 'path', 'height', 'selector'}}
        paths = {'/gg/financial-dag/account-proof', '/gg/financial-dag/receipt',
                 '/gg/financial-dag/registry-proof', '/gg/financial-dag/block-proof',
                 '/gg/financial-dag/reward-proof', '/gg/protocol/original-core-chunk',
                 '/gg/financial-dag/recent-blocks', '/gg/financial-dag/find-receipt'}
        if (type(value) is not dict or set(value) != shapes.get(value.get('method'), set())
                or value['method'] == 'query' and value['path'] not in paths):
            raise ValueError('GG_PROTOCOL_LIGHT_PROOF_READ_REQUIRED')
        if value['method'] in ('account_status','account_receipt'):
            protocol._hash(value['document_hash'])
        if value['method']=='account_receipt':wire.counter(value['nonce'],maximum=2**64-2)

    def request(self, value):
        return self._request(value, self.verification.deadline)
