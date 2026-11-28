"""An owned light account/work client with no local consensus node.

The remote peer is authenticated by the native encrypted transport. State,
roles, balances and receipts remain independently native-verified SDK proofs.
Committee catch-up is bounded per call and never gates remote consensus.
"""
from collections import OrderedDict
from contextlib import contextmanager
import math
from copy import deepcopy
import base64
import hashlib
import threading
import time

from backend import gg_consensus as native,gg_financial_protocol as protocol
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.gg_observer_profile import ObserverProfile,PUBLIC_SCHEMAS
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_protocol_transport import ProofTransportClient,endpoint,SCHEMA as TRANSPORT_SCHEMA
from backend import gg_native_resources as native_resources
from backend import gg_protocol_operation_submission as operation_submission
from backend.gg_dag_checkpoint import certificate_tip,make_conflict_evidence
from backend.gg_protocol_work_window import assess_work_window


class OperationSubmissionDeferred(ValueError):
    """Local work deferral before a protected submission is claimed."""
    def __init__(self,reason=None):
        super().__init__('GG_PROTOCOL_OPERATION_WORK_DEFERRED')
        self.reason=reason

    def result(self):
        value={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW' if self.reason is not None else 'STALE_WORK_NOT_BROADCAST',
               'broadcast_attempts':0,'operation_executed_asserted':False}
        if self.reason is not None:value['reason']=self.reason
        return value


class LightProtocolNode(OwnedProtocolNode):
    def __init__(self,profile,owner,settings,*,binary=None,stamp=None,persist_headers=True):
        if type(persist_headers) is not bool:raise ValueError('GG_PROTOCOL_LIGHT_HEADER_POLICY')
        self._persist_headers=persist_headers
        if (type(owner) is not NodeProfile or owner._closed or owner._failed or owner._lease is None
                or type(profile) is not ObserverProfile or profile._body['schema'] not in PUBLIC_SCHEMAS):raise ValueError('GG_PROTOCOL_OWNED_LIGHT_PROFILE_REQUIRED')
        recovery=profile._recovery_intent()
        if recovery is not None and not recovery['complete']:raise ValueError('GG_OBSERVER_RECOVERY_INCOMPLETE')
        with owner._lock,profile._lock:
            identity,_=owner.signers()
            if profile._body['owner_key']!=identity.pubkey().hex():raise ValueError('GG_PROTOCOL_OWNER_MISMATCH')
            self.node_key=profile.native_node_signer().pubkey().hex()
        self.owner=owner;self.profile=profile;self.anchor=protocol.validate_pin(profile.anchor());self.role='LIGHT'
        self._transport_lifetimes=tuple((item,item._db,item._lease) for item in (owner,profile))
        if type(settings) is not dict:raise ValueError('GG_PROTOCOL_RELAY_ENDPOINT')
        selected=native_resources.resolve(settings.get('resources'))
        self.endpoint=endpoint({key:value for key,value in settings.items() if key!='resources'})
        self.settings={'peers':[deepcopy(self.endpoint)]}
        if selected.mode=='SERVER':self.settings['resources']=selected.wire()
        self._transport=None;self._transport_ready_epoch=None
        self.binary=native._installed_binary(native.TOOLS) if binary is None else binary
        self._stamp=native._validate_binary_at(native.TOOLS,self.binary) if binary is None else stamp
        self.node_id=hashlib.sha256(bytes.fromhex(self.node_key)).digest()[:20].hex();self.member={'validator_key':self.node_key}
        self._lock=threading.RLock();self._closed=False;self._stop_signal=threading.Event();self._fault=profile.snapshot()['last_error']
        self._pending_certificate=profile.public_certificate();self._packet=None;self._tip=None;self._verified_at=None;self._last_contact=None;self._peers=[]
        self._records=OrderedDict();self._record_cursor=0;self._last_error='';self._node={'process':None};self.catchup_remaining=0
        self._registry_observation=None;self._registry_observed_count=0
        self._compact_state=True
        self._proof_context=None;self._proof_relay=None;self._proof_thread=None;self._proof_own=False;self._proof_blocked=''

    @contextmanager
    def verification(self, *, deadline=None):
        """One finite proof operation; nested consumers borrow its exact bound.

        This is local work under the existing node lifetime, not a new node or
        network approval. An expired/pending operation cannot renew itself on
        the observer's next tick. Stop/reopen is an explicit separate action.
        """
        from backend import gg_owned_public_verification as owned
        from backend import gg_native_pipe_lifecycle as pipes
        from backend.gg_external_payment_relay import OwnedLightProofRelay
        active = owned.current()
        if active is not None and (type(active) is not owned.OwnedPublicVerification or active.node is not self):
            raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
        if active is not None and self._proof_context is active and self._proof_thread == threading.get_ident():
            active.check()
            yield active
            active.check()
            return
        now = time.monotonic()
        until = active.deadline if active is not None else now + 60 if deadline is None else deadline
        if (type(until) not in (int, float) or not math.isfinite(until)
                or not 0 < until-now <= 60 or active is not None and deadline is not None and deadline != until):
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_BOUND')
        while not self._lock.acquire(blocking=False):
            if self._stop_signal.wait(min(.025, max(0, until-time.monotonic()))) or time.monotonic() >= until:
                self._proof_blocked = 'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED'
                raise ValueError('GG_PROTOCOL_LIGHT_PROOF_WAIT_STOPPED')
        context = None
        constructing = False
        own = active is None
        try:
            self._check_start()
            if self._proof_blocked:
                raise ValueError(self._proof_blocked)
            if self._proof_context is not None:
                raise pipes.NativePipeStopPending()
            if active is None:
                constructing = True
                context = owned.OwnedPublicVerification(self, deadline=until,
                    cancel=self._stop_signal, check=self._check_start, retain=self._retain_proof_context)
            else:
                context = active
                self._retain_proof_context(context)
                self._proof_own = False
            with context.activated():
                OwnedLightProofRelay(self, context, retain=self._retain_proof_relay)
                if self._pending_certificate is not None:
                    packet = deepcopy(self._pending_certificate)
                    protocol.verify_selected(packet, self.anchor, binary=self.binary, stamp=self._stamp)
                    tip = certificate_tip(packet, self.anchor)
                    context.check()
                    # SDK verification precedes publication of the saved floor.
                    self._packet, self._tip = packet, tip
                    self._pending_certificate = None
                yield context
                context.check()
        except BaseException as error:
            if (self._stop_signal.is_set() or time.monotonic() >= until
                    or active is not None and active._caller_cancel.is_set()
                    or isinstance(error, pipes.NativePipeStopPending)) or str(error) in (
                    'GG_OWNED_PUBLIC_VERIFIER_DEADLINE', 'GG_OWNED_PUBLIC_VERIFIER_CANCELLED',
                    'GG_EXTERNAL_RELAY_STOPPED', 'GG_PROTOCOL_LIGHT_PROOF_WAIT_STOPPED'):
                self._proof_blocked = 'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED'
            raise
        finally:
            try:
                if context is not None or constructing and self._proof_context is not None:
                    self._retire_proof()
            except BaseException:
                self._proof_blocked = 'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED'
                raise
            finally:
                self._lock.release()

    def _retain_proof_context(self, context):
        if context.node is not self or self._proof_context is not None:
            raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
        self._proof_context, self._proof_own = context, True
        self._proof_thread = threading.get_ident()

    def _retain_proof_relay(self, relay):
        if relay.verification is not self._proof_context or self._proof_relay is not None:
            raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
        self._proof_relay = relay

    def _retire_proof(self):
        relay, context = self._proof_relay, self._proof_context
        if relay is not None:
            relay.close()
            self._proof_relay = None
        if context is not None and self._proof_own:
            context.close()
        self._proof_context = None
        self._proof_thread = None

    def selected_verification(self, kind, selector, *, packet=None):
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        with self.verification():
            return super().selected_verification(kind, selector, packet=packet)

    def original_core(self, identifier, *, check=lambda:None):
        if not self.process_ready():raise ValueError('GG_PROTOCOL_NODE_RECOVERING')
        with self.verification():
            return super().original_core(identifier, check=check)

    def _alive(self):return self._transport is not None and self._transport.alive()

    def process_ready(self):
        """Readiness of this authenticated transport, never a local SDK node."""
        if self._proof_blocked:return False
        transport=self._transport;epoch=self._node
        saved=self._transport_ready_epoch
        if transport is None or saved is None or saved[0] is not transport:return False
        try:
            if self._fault or self._start_cancelled() or not transport.alive():return False
            selected=native_resources.current(self)
        except ValueError:return False
        if any(item._db is not database or item._lease!=lease
                for item,database,lease in self._transport_lifetimes):return False
        process=epoch.get('process');ready=getattr(transport,'ready',None)
        protected=getattr(transport,'_protected_owners',())
        if (process is None or process is not transport.process or process.poll() is not None
                or saved is None or saved[0] is not transport or saved[1] is not process
                or len(protected)!=2 or protected[0] is not self.owner or protected[1] is not self.profile
                or getattr(transport,'_resources',None)!=selected
                or type(ready) is not dict or ready.get('event')!='READY' or ready.get('schema')!=TRANSPORT_SCHEMA
                or ready.get('genesis_hash')!=self.anchor['genesis_hash']
                or ready.get('peer_key')!=self.endpoint['server_key']
                or not native_resources.valid_readiness(ready.get('resources'))
                or ready['resources']!=selected.ready()):return False
        return self._transport is transport and self._node is epoch and native_resources.matches(self) and transport.alive()

    def _check_start(self):
        if self._proof_blocked:raise ValueError(self._proof_blocked)
        if self._start_cancelled() or self._fault or not self._alive():raise ValueError(self._fault or 'GG_PROTOCOL_LIGHT_STOPPED')

    def start(self):
        with self._lock:
            if self._proof_blocked:raise ValueError(self._proof_blocked)
            if self._start_cancelled() or self._fault:raise ValueError(self._fault or 'GG_PROTOCOL_LIGHT_STOPPED')
            if self._alive():return self.snapshot()
            if self._transport is not None:self._transport.close();self._transport=None
            profile=native_resources.capture(self)
            self.work_budget=native_resources.starting_work_budget(profile,transport_only=True)
            self._transport=ProofTransportClient(self.profile.native_node_signer(),self.anchor,self.endpoint,
                binary=self.binary,stamp=self._stamp,owner=self.owner,profile=self.profile,resources=native_resources.current(self),
                initial_cpu_percent=native_resources.startup_work_cpu(self))
            self._transport_ready_epoch=(self._transport,self._transport.process)
            self._node={'process':self._transport.process}
            self._compact_state=True
            try:
                with self.verification():pass
                return self.snapshot()
            except BaseException:
                self.stop()
                raise

    def _call(self,value,*,deadline=None,cancel=None,check=None):
        self._check_start()
        if type(value) is dict and value.get('method')=='operation':
            raise ValueError('GG_PROTOCOL_LIGHT_OPERATION_GUARD_REQUIRED')
        if self._proof_relay is not None and self._proof_thread==threading.get_ident():
            if deadline is not None or cancel is not None or check is not None:
                raise ValueError('GG_PROTOCOL_LIGHT_PROOF_READ_REQUIRED')
            return self._proof_relay.request(value)
        if deadline is not None or cancel is not None or check is not None:
            return self._transport.call(value,deadline=deadline,cancel=cancel,check=check)
        return self._transport.call(value)

    def _query(self,path,height=None,data=None):
        return self._call({'method':'query','path':path,'height':height,'selector':unpack(data) if data is not None else None})

    def _rpc(self,method,params=None,*,timeout=3):
        if method!='broadcast_tx_sync' or type(params) is not bytes or len(params)>48*1024:raise ValueError('GG_PROTOCOL_LIGHT_RPC_METHOD_OR_LIMIT')
        raise ValueError('GG_PROTOCOL_LIGHT_OPERATION_GUARD_REQUIRED')

    def submit_operation(self,raw,account):
        """Claim the exact authorization before the first possible pipe write."""
        from backend.gg_financial_account import AccountProfile
        from backend.gg_owned_public_verification import current
        self._check_start()
        if type(raw) is not bytes or not 0<len(raw)<=48*1024:
            raise ValueError('GG_PROTOCOL_LIGHT_RPC_METHOD_OR_LIMIT')
        if type(account) is not AccountProfile or account.anchor()!=self.anchor:
            raise ValueError('GG_PROTOCOL_LIGHT_OPERATION_ACCOUNT_REQUIRED')
        transport=self._transport;epoch=self._node;scope=current()
        deadline=time.monotonic()+60
        if scope is not None:
            if scope.node is not self:raise ValueError('GG_PROTOCOL_LIGHT_PROOF_OWNER_CHANGED')
            deadline=min(deadline,scope.deadline)
        original,operation=operation_submission.authorization_from_batch(raw,self.anchor)
        with account._lock:
            account.remember_account(self.selected_proof('account',account.public_address()))
            capabilities=self._call({'method':'account_capabilities'})
            if (type(capabilities) is not dict or capabilities.get('schema')!='gg.protocol.payment-capabilities.v1'
                    or capabilities.get('node_admission_ready') is not True):
                raise ValueError('GG_PROTOCOL_NODE_CATCHING_UP')
            if 'holder_claim' in operation:
                from backend import gg_protocol_operations as operations
                if capabilities.get('accepts_holder_claims') is not True:
                    raise ValueError('GG_PROTOCOL_HOLDER_RELAY_UNAVAILABLE')
                address=account.public_address()
                packet=operations.holder_packet(self,address,{'namespace':'holder_fees','key':address})
                if not operation_submission.at_certified_head(raw,packet):raise OperationSubmissionDeferred()
                operations.verify_holder_claim(operation['holder_claim'],packet,self.anchor,address,
                    binary=self.binary,stamp=self._stamp)
            # Account verification/capabilities may have crossed an epoch or
            # changed the job after the runtime's previous work check. These
            # SDK reads precede the durable claim and the sole outbound call.
            kind='wallet' if 'wallet' in operation else 'producer' if 'producer' in operation else None
            fresh=None
            if kind is not None:
                from backend import gg_protocol_operations as operations,gg_financial_economy as economy
                authorization=operations.decode_authorization(original,self.anchor)
                fresh=self.certified_state()
                window=assess_work_window(fresh,self.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=kind!='wallet')
                if not window['ready']:raise OperationSubmissionDeferred(window['reason'])
                solution=operation[kind]['work']
                worker=authorization['intent']['wallet']['address'] if kind=='wallet' else solution['job']['worker_key']
                expected=(operations.wallet_registration_work_job if kind=='wallet' else operations.registration_work_job)(
                    authorization,fresh,self.anchor,worker)
                height=fresh['state']['height']+(1 if kind=='wallet' else 0)
                if solution.get('job')!=expected or not int(expected['state_height'])<=height<=int(expected['expires_height']):
                    raise OperationSubmissionDeferred()
                if not economy.verify_work(expected,solution,int(fresh['state']['height'])).network_work:
                    raise ValueError('GG_MINING_WORK_INVALID')
                batch=unpack(raw);commitment=fresh['state']['financial_dag']
                if (batch['previous']!=operations._digest(protocol.financial.DOMAIN+b'DAG-COMMITMENT\0',commitment)
                        or batch['sequence']!=str(int(commitment['checkpoint'])+1)):
                    raise OperationSubmissionDeferred()
            claimed=False

            def check_send():
                self._check_start()
                if self._transport is not transport or self._node is not epoch:
                    raise ValueError('GG_PROTOCOL_LIGHT_STOPPED')
                if scope is not None:scope.check()

            def work_window_reason():
                if fresh is None:return None
                window=assess_work_window(fresh,self.anchor,now_ns=time.time_ns(),submission=True,producer_anchor=kind!='wallet')
                return None if window['ready'] else window['reason']

            def claim_write():
                nonlocal claimed
                if reason:=work_window_reason():raise OperationSubmissionDeferred(reason)
                account.claim_operation_submission(original)
                claimed=True
                if work_window_reason():raise ValueError('GG_PROTOCOL_OPERATION_WINDOW_EXPIRED_AFTER_CLAIM')

            result=transport._call_operation({'method':'operation','batch':base64.b64encode(raw).decode('ascii')},
                deadline=deadline,cancel=self._stop_signal,check=check_send,before_write=claim_write)
            if not claimed:raise ValueError('GG_PROTOCOL_OPERATION_BROADCAST_GUARD_NOT_RUN')
            return result

    def _read_state_packet(self):
        if self._compact_state:
            try:
                packet=self._call({'method':'state_compact'})
            except ValueError as error:
                if str(error)!='GG_PROTOCOL_RELAY_METHOD':raise
                # Older relays explicitly reject this read. Remember that
                # response only for the current transport lifetime.
                self._compact_state=False
            else:
                if (not isinstance(packet,dict) or 'genesis' in packet
                        or packet.get('genesis_hash')!=self.anchor['genesis_hash']):
                    raise ValueError('GG_PROTOCOL_LIGHT_STATE')
                return {**packet,'genesis':deepcopy(self.anchor['genesis'])}
        return self._call({'method':'state'})

    def certified_state(self):
        with self.verification() as current:
            packet=self._read_state_packet()
            if (not isinstance(packet,dict) or set(packet)-protocol.BASE-{'committee_transitions'} or not protocol.BASE<=set(packet)
                    or packet['genesis']!=self.anchor['genesis'] or packet['genesis_hash']!=self.anchor['genesis_hash']):raise ValueError('GG_PROTOCOL_LIGHT_STATE')
            current.refresh();state=packet['state']['protocol']
            epoch=int(state['committee']['epoch'])
            if state.get('pending_committee') is not None:epoch=int(state['pending_committee']['next']['epoch'])
            if not 0<=epoch<=1000000:raise ValueError('GG_COMMITTEE_HISTORY_LIMIT')
            for selected in range(current.epoch+1,min(epoch,current.epoch+6)+1):
                transition=self._call({'method':'transition','epoch':selected});current.append(transition)
            self.catchup_remaining=max(0,epoch-current.epoch)
            if self.catchup_remaining:raise ValueError('GG_PROTOCOL_COMMITTEE_CATCHUP_REQUIRED')
            protocol.verify_selected(packet,self.anchor,binary=self.binary,stamp=self._stamp);tip=certificate_tip(packet,self.anchor)
            if self._tip is not None:
                if tip[0]<self._tip[0]:raise ValueError('GG_PROTOCOL_CERTIFICATE_REWIND')
                if tip[0]==self._tip[0] and tip!=self._tip:
                    if self._persist_headers:self.profile.remember_conflict(make_conflict_evidence(self._packet,packet,self.anchor))
                    self._fault='GG_CONSENSUS_CONFLICTING_CERTIFICATE';raise ValueError(self._fault)
            if self._persist_headers:self.profile.remember_certificate(packet)
            if self._tip!=tip:self._verified_at=time.time()
            self._packet,self._tip=deepcopy(packet),tip;self._last_contact=time.time()
            return packet

    def poll(self,*,producer_keys=(),maximum_records=2):
        with self.verification():
            if type(maximum_records) is not int or not 0<=maximum_records<=16:raise ValueError('GG_PROTOCOL_VIEW_BUDGET')
            packet=self.certified_state()
            observed_at_ns=time.monotonic_ns()
            self._poll_producer_records(packet,producer_keys,min(maximum_records,2))
            self._peers=[{'node_id':hashlib.sha256(bytes.fromhex(self.endpoint['server_key'])).digest()[:20].hex(),
                'remote_ip':self.endpoint['host'],'outbound':True,'basis':'AUTHENTICATED_ENCRYPTED_PROOF_PROVIDER_NOT_VOTER'}]
            return {**self.snapshot(),'_certified_observed_monotonic_ns':observed_at_ns}

    def resource_observation(self):
        if self._transport is not None:return native_resources.pipe_observation(self._transport,node=self)
        return native_resources.observation(self,scope='AUTHENTICATED_TRANSPORT_ONLY')

    def snapshot(self):
        with self._lock:
            # The inherited certificate_time_ns comes only from our exact
            # SDK-verified packet; its absence also keeps LIGHT unready.
            value=super().snapshot();value['native_pid']=None;value['native_sdk_process']=False
            value['committee_catchup_remaining']=self.catchup_remaining;value['consensus_signing']=False;value['voting_power']='0'
            value['producer_work_running']=False;value['role']='LIGHT';value['local_full_history_replayed']=False
            for row in value['producers']:row['local_signer_ready']=False
            return value

    def request_stop(self):
        self._stop_signal.set()
        if self._proof_relay is not None:self._proof_relay.request_stop()
        if self._proof_context is not None:self._proof_context.request_stop()
        if self._transport is not None:self._transport.request_stop()

    def stop(self):
        self.request_stop()
        self._retire_proof()
        if self._transport is not None:self._transport.close();self._transport=None
        self._transport_ready_epoch=None
        self._node={'process':None}

    def close(self):
        with self._lock:self.stop();self._closed=True
