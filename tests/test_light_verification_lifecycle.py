"""Owned LIGHT read-lifecycle policy fixtures, not SDK/certificate acceptance.

No GG profile is opened, key generated, SDK launched or socket used. Context/relay/native
verification are explicit seams; real inherited node/runtime control flow is
exercised, including the entire recent-block/account/operation polling path.
"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import importlib
from pathlib import Path
import sys
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


PUBLIC = 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'


@contextmanager
def modules():
    from backend import gg_protocol_light as light, gg_external_payment_relay as relay
    from backend import gg_protocol_runtime as runtime, gg_owned_public_verification as owned
    from backend import gg_committee_history as history
    yield SimpleNamespace(light=light, relay=relay, runtime=runtime, owned=owned, history=history)


class Context:
    instances=[]
    def __init__(self,node,*,deadline,cancel,check,retain=None):
        self.node=node;self.deadline=deadline;self._caller_cancel=cancel;self.callback=check
        self.epoch=0;self.closed=False;self.pending=False;self.stopped=False
        self.events=node.events;self._resource_retired=False
        self.instances.append(self)
        if retain is not None:retain(self)
        if getattr(node,'context_constructor_pending',False):
            self.pending=True
            raise ValueError('GG_PUBLIC_CONSTRUCTION_FAILURE')
        self.check()
    def check(self):
        if self._caller_cancel.is_set() or self.stopped:raise ValueError('GG_OWNED_PUBLIC_VERIFIER_CANCELLED')
        if time.monotonic()>=self.deadline:raise ValueError('GG_OWNED_PUBLIC_VERIFIER_DEADLINE')
        self.callback()
    @contextmanager
    def activated(self):
        from backend import gg_owned_public_verification as owned
        self.check();token=owned._ACTIVE.set(self)
        try:yield self
        finally:owned._ACTIVE.reset(token)
    def refresh(self):self.check();return self.epoch
    def append(self,value):self.check();self.epoch+=1
    def request_stop(self):self.events.append('context-stop');self.stopped=True
    def close(self):
        from backend import gg_native_pipe_lifecycle as pipes
        self.events.append('context-close')
        if self.pending:raise pipes.NativePipeStopPending()
        self.closed=True;self._resource_retired=True


class Relay:
    instances=[]
    candidate=None
    def __init__(self,node,context,*,retain=None):
        self.node=node;self.verification=context;self.events=node.events;self.pending=False
        self.validator=self.candidate.__new__(self.candidate)
        self.instances.append(self)
        if retain is not None:retain(self)
        if getattr(node,'relay_constructor_pending',False):
            self.pending=True
            raise ValueError('GG_PUBLIC_RELAY_CONSTRUCTION_FAILURE')
    def request(self,value):
        self.validator._validate_request(value);self.verification.check()
        self.node.calls.append(deepcopy(value))
        response=deepcopy(self.node.responses(value))
        if value['method']=='state_compact':
            response.pop('genesis',None)
        return response
    def request_stop(self):self.events.append('relay-stop')
    def close(self):
        from backend import gg_native_pipe_lifecycle as pipes
        self.events.append('relay-close')
        if self.pending:raise pipes.NativePipeStopPending()


def pin():
    return {'genesis_hash':'a'*64,'genesis':{'schema':'gg.native.genesis.v7','chain_id':'PUBLIC-fixture',
        'financial_dag':{'producers':[]},'protocol':{'environment':'TESTNET'}}}


def packet():
    return {'schema':'gg.consensus.proof.v1',**pin(),'signed_header':{},'state':{
        'height':3,'state_root':'b'*64,'protocol':{'committee':{'epoch':'0'},'pending_committee':None,
            'producer_root':{'count':'0','hash':'0'*64}},
        'financial_dag':{'blocks':'1','applied':'2'}}}


def bare_node(selected):
    node=selected.light.LightProtocolNode.__new__(selected.light.LightProtocolNode)
    node._persist_headers=True
    node.owner=SimpleNamespace(_closed=False,_failed=False,descriptor=lambda:{'public_keys':[PUBLIC]})
    node.profile=SimpleNamespace(remember_certificate=Mock())
    node.anchor=pin();node.role='LIGHT';node.binary=Path('PUBLIC-never-executed');node._stamp=(1,2)
    node._lock=threading.RLock();node._stop_signal=threading.Event();node._closed=False
    node._fault='';node._pending_certificate=None;node._packet=None;node._tip=None
    node._verified_at=None;node._last_contact=None;node._records={};node._record_cursor=0;node._peers=[]
    node._registry_observation=None;node._registry_observed_count=0
    node._compact_state=True
    node._proof_context=None;node._proof_relay=None;node._proof_thread=None;node._proof_own=False;node._proof_blocked=''
    node._node={'process':object()};node._transport_ready_epoch=None;node.catchup_remaining=0
    node.endpoint={'host':'127.0.0.1','port':12345,'server_key':PUBLIC};node.node_key=PUBLIC
    node.settings={'peers':[deepcopy(node.endpoint)]}
    node.events=[];node.calls=[]
    node.process_ready=lambda:True
    def check():
        if node._stop_signal.is_set():raise ValueError('GG_PROTOCOL_LIGHT_STOPPED')
    node._check_start=check
    node._transport=SimpleNamespace(request_stop=lambda:node.events.append('transport-stop'),
                                   close=lambda:node.events.append('transport-close'),call=Mock())
    node.snapshot=lambda:{'producers':[]}
    node.responses=lambda value:packet()
    return node


class LightVerificationLifecycleTests(unittest.TestCase):
    @contextmanager
    def fixture(self):
        with modules() as selected, ExitStack() as stack:
            owned=selected.owned
            Context.instances=[];Relay.instances=[];Relay.candidate=selected.relay.OwnedLightProofRelay
            stack.enter_context(patch.object(owned,'OwnedPublicVerification',Context))
            stack.enter_context(patch.object(selected.relay,'OwnedLightProofRelay',Relay))
            def verified(value,*args,**kwargs):
                self.assertIsNotNone(owned.current(required=True))
                return {'verified':True}
            stack.enter_context(patch.object(selected.light.protocol,'verify_selected',side_effect=verified))
            stack.enter_context(patch.object(selected.light,'certificate_tip',return_value=(4,'b'*64,'c'*64)))
            stack.enter_context(patch('backend.gg_committee_history.history',side_effect=AssertionError('GLOBAL history forbidden')))
            stack.enter_context(patch('backend.gg_committee_history._NativeStream',side_effect=AssertionError('GLOBAL stream forbidden')))
            yield selected,bare_node(selected),owned

    def test_operation_submission_reuses_one_bounded_verifier_for_nested_reads(self):
        with self.fixture() as (m,node,owned):
            controller=m.runtime.ProtocolRuntime();controller.node=node
            def submit(command,args):
                self.assertEqual(command,'protocol.operation_submit')
                first=owned.current(required=True)
                node.certified_state()
                with node.verification() as nested:
                    self.assertIs(nested,first)
                    node.certified_state()
                node._call({'method':'account_capabilities'})
                self.assertIs(owned.current(required=True),first)
                return {'state':'WORK_ATTEMPTS_FINISHED'}
            with patch.object(controller,'_dispatch',side_effect=submit):
                self.assertEqual(controller.dispatch('protocol.operation_submit',{'profile':'Public','attempts':1}),
                    {'state':'WORK_ATTEMPTS_FINISHED'})
            self.assertEqual(len(Context.instances),1);self.assertEqual(len(Relay.instances),1)
            self.assertTrue(Context.instances[0].closed)
            self.assertIsNone(node._proof_context);self.assertIsNone(node._proof_relay)
            node._transport.call.assert_not_called()

    def test_constructor_defers_saved_floor_without_unverified_publication_or_sdk(self):
        from backend import gg_node_store as nodes,gg_observer_profile as observers
        with self.fixture() as (m,unused,owned):
            owner=nodes.NodeProfile.__new__(nodes.NodeProfile)
            owner._closed=owner._failed=False;owner._lease=1;owner._db=object();owner._lock=threading.RLock()
            owner.signers=lambda:(SimpleNamespace(pubkey=lambda:bytes.fromhex(PUBLIC)),None)
            profile=observers.ObserverProfile.__new__(observers.ObserverProfile)
            profile._body={'schema':next(iter(observers.PUBLIC_SCHEMAS)),'owner_key':PUBLIC}
            profile._lock=threading.RLock();profile._db=object();profile._lease=2
            profile._recovery_intent=lambda:None;profile.native_node_signer=lambda:SimpleNamespace(pubkey=lambda:bytes.fromhex(PUBLIC))
            profile.anchor=pin;profile.snapshot=lambda:{'last_error':''};profile.public_certificate=packet
            with patch.object(m.light.protocol,'validate_pin',side_effect=deepcopy):
                node=m.light.LightProtocolNode(profile,owner,unused.endpoint,binary=unused.binary,stamp=unused._stamp)
            self.assertIsNone(node._packet);self.assertIsNone(node._tip)
            self.assertEqual(node._pending_certificate,packet());self.assertEqual(Context.instances,[])
            m.light.protocol.verify_selected.assert_not_called()

    def test_saved_floor_verified_before_first_fresh_state_request(self):
        with self.fixture() as (m,node,owned):
            node._pending_certificate=packet()
            def response(value):
                self.assertIsNotNone(node._tip);self.assertIsNone(node._pending_certificate)
                return packet()
            node.responses=response
            self.assertEqual(node.certified_state(),packet())
            self.assertEqual(len(Context.instances),1);self.assertTrue(Context.instances[0].closed)
            self.assertEqual(node.calls,[{'method':'state_compact'}])

    def test_older_peer_falls_back_only_once_for_its_transport_lifetime(self):
        with self.fixture() as (_,node,_):
            with patch.object(node,'_call',side_effect=[ValueError('GG_PROTOCOL_RELAY_METHOD'),packet(),packet()]) as call:
                self.assertEqual(node.certified_state(),packet())
                self.assertEqual(node.certified_state(),packet())
            self.assertEqual([entry.args[0]['method'] for entry in call.call_args_list],
                             ['state_compact','state','state'])

    def test_invalid_compact_response_is_never_retried_through_legacy_path(self):
        foreign=packet();foreign.pop('genesis');foreign['genesis_hash']='e'*64
        for response in (foreign,packet(),{},ValueError('GG_PROTOCOL_RELAY_TIMEOUT')):
            with self.subTest(response_type=type(response).__name__),self.fixture() as (_,node,_):
                error=response if isinstance(response,ValueError) else ValueError('GG_PROTOCOL_LIGHT_STATE')
                with patch.object(node,'_call',side_effect=[response]) as call:
                    with self.assertRaisesRegex(ValueError,str(error)):
                        node.certified_state()
                    call.assert_called_once_with({'method':'state_compact'})
                self.assertTrue(node._compact_state)

    def test_failed_saved_floor_never_publishes_or_fetches_fresh_state(self):
        with self.fixture() as (m,node,owned):
            node._pending_certificate=packet()
            with patch.object(m.light.protocol,'verify_selected',side_effect=ValueError('GG_PUBLIC_BAD_PROOF')):
                with self.assertRaisesRegex(ValueError,'GG_PUBLIC_BAD_PROOF'):node.certified_state()
            self.assertIsNone(node._packet);self.assertIsNone(node._tip);self.assertEqual(node.calls,[])
            self.assertIsNotNone(node._pending_certificate)

    def test_nested_helpers_borrow_same_context_and_absolute_deadline(self):
        with self.fixture() as (m,node,owned):
            until=time.monotonic()+2
            with node.verification(deadline=until) as first:
                with node.verification() as second:
                    self.assertIs(first,second);self.assertEqual(second.deadline,until)
                    node.certified_state()
            self.assertEqual(len(Context.instances),1);self.assertEqual(len(Relay.instances),1)

    def test_foreign_active_context_never_creates_or_borrows_owner(self):
        with self.fixture() as (m,node,owned):
            foreign=Context(bare_node(m),deadline=time.monotonic()+2,cancel=threading.Event(),check=lambda:None)
            with foreign.activated(),self.assertRaisesRegex(ValueError,'OWNER_CHANGED'):
                with node.verification():pass
            self.assertEqual(len(Context.instances),1);self.assertEqual(Relay.instances,[])

    def test_expired_operation_latches_against_automatic_observer_renewal(self):
        with self.fixture() as (m,node,owned):
            with self.assertRaisesRegex(ValueError,'DEADLINE'):
                with node.verification() as context:
                    context.deadline=time.monotonic()-1
            self.assertTrue(context.closed)
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,'RESTART_REQUIRED'):node.certified_state()
            self.assertEqual(len(Context.instances),1)

    def test_separate_successful_observations_get_separate_finite_scopes(self):
        with self.fixture() as (m,node,owned):
            node.certified_state();node.certified_state()
            self.assertEqual(len(Context.instances),2)
            self.assertTrue(all(c.closed for c in Context.instances))
            self.assertTrue(all(0<c.deadline-time.monotonic()<=60 for c in Context.instances))

    def test_stop_signals_verifier_and_relay_before_transport(self):
        with self.fixture() as (m,node,owned):
            with self.assertRaisesRegex(ValueError,'CANCELLED'):
                with node.verification():node.request_stop()
            self.assertLess(node.events.index('context-stop'),node.events.index('transport-stop'))
            self.assertLess(node.events.index('relay-stop'),node.events.index('transport-stop'))
            self.assertLess(node.events.index('relay-close'),node.events.index('context-close'))

    def test_pending_context_retains_exact_refs_and_blocks_replacement(self):
        from backend import gg_native_pipe_lifecycle as pipes
        with self.fixture() as (m,node,owned):
            with self.assertRaises(pipes.NativePipeStopPending):
                with node.verification() as context:context.pending=True
            self.assertIs(node._proof_context,context)
            with self.assertRaisesRegex(ValueError,'RESTART_REQUIRED'):node.certified_state()
            self.assertEqual(len(Context.instances),1)
            context.pending=False;node.stop()
            self.assertIsNone(node._proof_context)

    def test_borrowed_external_context_is_not_closed_by_node_helper(self):
        with self.fixture() as (m,node,owned):
            external=Context(node,deadline=time.monotonic()+2,cancel=threading.Event(),check=lambda:None)
            with external.activated():node.certified_state()
            self.assertFalse(external.closed);self.assertIsNone(node._proof_context)

    def test_readonly_allowlist_matches_existing_server_query_paths(self):
        with modules() as m:
            relay=m.relay.OwnedLightProofRelay.__new__(m.relay.OwnedLightProofRelay)
            for path in ('account-proof','receipt','registry-proof','block-proof','reward-proof','recent-blocks'):
                relay._validate_request({'method':'query','path':'/gg/financial-dag/'+path,'height':3,'selector':None})
            relay._validate_request({'method':'query','path':'/gg/protocol/original-core-chunk','height':None,'selector':{}})
            relay._validate_request({'method':'account_status','document_hash':'a'*64})
            relay._validate_request({'method':'account_capabilities'})
            relay._validate_request({'method':'account_receipt','document_hash':'a'*64,'nonce':'1'})
            for value in ({'method':'account_receipt','document_hash':'invalid','nonce':'1'},
                          {'method':'account_receipt','document_hash':'a'*64,'nonce':'-1'},
                          {'method':'account_capabilities','accept_accounts':True}):
                with self.assertRaises(ValueError):relay._validate_request(value)
            for value in ({'method':'operation','batch':'PUBLIC'},{'method':'account_finish','document_hash':'a'*64,'retry':False},
                          {'method':'pool_job','payout_account':PUBLIC},{'method':'query','path':'/arbitrary','height':3,'selector':None}):
                with self.assertRaisesRegex(ValueError,'PROOF_READ_REQUIRED'):relay._validate_request(value)

    def test_external_default_request_allowlist_is_not_expanded(self):
        with modules() as m:
            relay=m.relay.OwnedLightExternalPaymentRelay.__new__(m.relay.OwnedLightExternalPaymentRelay)
            with self.assertRaisesRegex(ValueError,'EXTERNAL_RELAY_METHOD'):
                relay._validate_request({'method':'query','path':'/gg/financial-dag/recent-blocks','height':3,'selector':None})
            with self.assertRaisesRegex(ValueError,'RETRY_FORBIDDEN'):
                relay._validate_request({'method':'account_finish','document_hash':'a'*64,'retry':True})

    def test_entire_poll_keeps_recent_blocks_operations_and_account_consumer_owned(self):
        from backend import gg_financial_dag as financial
        with self.fixture() as (m,node,owned),ExitStack() as stack:
            runtime=m.runtime.ProtocolRuntime();runtime.owner=node.owner;runtime.node=node
            identifier='c'*64;runtime._proven_blocks[identifier]={'PUBLIC':'known proof fixture'}
            node.responses=lambda value:({'schema':'gg.financial.recent-blocks.v1','height':3,'state_root':'b'*64,
                'blocks':[{'index':'1','block':identifier}]} if value.get('path')=='/gg/financial-dag/recent-blocks' else
                {'PUBLIC':'selected-account-proof'} if value.get('path')=='/gg/financial-dag/account-proof' else packet())
            calls=[]
            def bound(name):
                self.assertIs(owned.current(required=True),Context.instances[-1]);calls.append(name)
            account=SimpleNamespace(name='Account',_lock=threading.RLock(),_tip=None,anchor=lambda:node.anchor,public_address=lambda:PUBLIC,
                remember_account=lambda value,*,verifier:bound('account-remember'),snapshot=lambda:{'account':{'balance_atomic':'100','nonce':'0'},
                    'account_exists':True,'state':'CERTIFIED','certificate_height':4})
            runtime.accounts={'Account':account};runtime.snapshot=lambda:deepcopy(runtime._view)
            stack.enter_context(patch.object(m.runtime.operation_submission,'retire_relay_operations',side_effect=lambda *a:bound('operation-retirement')))
            stack.enter_context(patch.object(m.runtime.protocol.financial,'source_hash',return_value='d'*64))
            stack.enter_context(patch.object(financial,'verify_account',side_effect=lambda *a,**k:bound('account-native-check')))
            runtime._poll_once()
            self.assertEqual(len(Context.instances),1)
            self.assertEqual(calls,['account-native-check','account-remember','operation-retirement'])
            self.assertIn('/gg/financial-dag/recent-blocks',[c.get('path') for c in node.calls])
            self.assertEqual(runtime._account_views[0]['nonce'],'0')

            # A covered canonical position removes only the discovery read.
            # Polling and selected-account verification still use the SDK.
            node.calls.clear()
            runtime._proven_blocks[identifier] = {'genesis_hash':node.anchor['genesis_hash'],
                'global_index':'1','state_height':3}
            runtime._poll_once()
            self.assertNotIn('/gg/financial-dag/recent-blocks',[c.get('path') for c in node.calls])
            self.assertIn('/gg/financial-dag/account-proof',[c.get('path') for c in node.calls])

            node.calls.clear()
            runtime._proven_blocks[identifier]['state_height'] = 4
            runtime._poll_once()
            self.assertIn('/gg/financial-dag/recent-blocks',[c.get('path') for c in node.calls])

    def test_light_requests_only_newest_missing_certified_position(self):
        with self.fixture() as (m,node,_), ExitStack() as stack:
            runtime = m.runtime.ProtocolRuntime()
            core = packet()
            core['state']['financial_dag']['blocks'] = '3'
            runtime._proven_blocks['a'*64] = {'global_index':'3','state_height':3,
                'genesis_hash':node.anchor['genesis_hash']}
            missing = 'c'*64
            node.responses = lambda value: {'schema':'gg.financial.recent-blocks.v1','height':3,
                'state_root':'b'*64,'blocks':[{'index':'2','block':missing}]}
            verified = {'financial_block':{'context':{'order_index':'2'}}}
            stack.enter_context(patch.object(m.runtime.protocol.financial,'source_hash',return_value='d'*64))
            stack.enter_context(patch.object(runtime,'_remember_block',return_value={'producer_key':PUBLIC,'parents':[]}))
            node._records[PUBLIC] = {}
            proof = stack.enter_context(patch.object(node,'selected_proof',return_value=verified))
            with node.verification():
                runtime._observe_recent(node,core)
            request = next(call for call in node.calls if call.get('path')=='/gg/financial-dag/recent-blocks')
            self.assertEqual(request['selector'],{'start':'2','limit':1})
            proof.assert_called_once_with('block',missing,packet=core)

    def test_full_poll_publishes_common_account_checkpoint_before_backfill_and_preserves_errors(self):
        from backend import gg_financial_dag as financial
        from backend.gg_protocol_node import OwnedProtocolNode
        for backfill_error in (False,True):
            with self.subTest(backfill_error=backfill_error),modules() as m,ExitStack() as stack:
                runtime=m.runtime.ProtocolRuntime();core=packet();events=[];proofs=[]
                node=SimpleNamespace(role='REPLICA',anchor=pin(),_lock=threading.RLock(),
                    _node={'process':object()},_packet=None,_fault='',process_ready=lambda:True,
                    binary=Path('PUBLIC-never-executed'),_stamp=(1,2),snapshot=lambda:{'producers':[]},
                    certified_state=Mock(return_value=deepcopy(core)),
                    _query=Mock(return_value={'PUBLIC':'account-proof-seam'}))
                epoch=node._node
                node.selected_proof=OwnedProtocolNode.selected_proof.__get__(node)
                node.selected_verification=OwnedProtocolNode.selected_verification.__get__(node)
                node._checked_query_certificate=OwnedProtocolNode._checked_query_certificate.__get__(node)
                node._account_witness=OwnedProtocolNode._account_witness.__get__(node)
                view={'state':'RUNNING','node_ready':True,'connection_state':'CONNECTED',
                    'certificate_height':4,'state_root':core['state']['state_root'],'producers':[]}
                def poll(**kwargs):
                    node._packet=node.certified_state();return deepcopy(view)
                node.poll=poll;runtime.node=node
                runtime.owner=SimpleNamespace(_closed=False,_failed=False,descriptor=lambda:{'public_keys':[PUBLIC]})
                runtime._view={'PUBLIC':'older checkpoint'}
                runtime.snapshot=lambda:deepcopy(runtime._view)
                def remember(value,*,verifier):proofs.append(deepcopy(value));events.append('account')
                for name in ('AccountA','AccountB'):
                    runtime.accounts[name]=SimpleNamespace(name=name,_lock=threading.RLock(),_tip=None,anchor=lambda:node.anchor,
                        public_address=lambda:PUBLIC,remember_account=remember,snapshot=lambda:{
                            'account':{'balance_atomic':'100','nonce':'0'},'account_exists':True,
                            'state':'BOUND','certificate_height':4})
                def verify_core(value,*args,**kwargs):self.assertEqual(value,core)
                verified_core=stack.enter_context(patch.object(m.runtime.protocol,'verify_selected',side_effect=verify_core))
                verified_account=stack.enter_context(patch.object(financial,'verify_account'))
                entered=threading.Event();release=threading.Event();errors=[];results=[]
                def backfill(selected_node,selected_core):
                    self.assertIs(selected_node,node);self.assertEqual(selected_core,core)
                    events.append('backfill');entered.set()
                    if not release.wait(2):raise AssertionError('Backfill fixture was not released')
                    if backfill_error:raise ValueError('GG_PUBLIC_BAD_BACKFILL')
                stack.enter_context(patch.object(runtime,'_observe_recent',side_effect=backfill))
                retired=stack.enter_context(patch.object(m.runtime.operation_submission,'retire_relay_operations',
                    side_effect=lambda *args:events.append('retire')))
                reconnected=stack.enter_context(patch.object(m.runtime.reconnect,'verified',
                    side_effect=lambda *args:events.append('reconnect')))
                def observe():
                    try:results.append(runtime._poll_once())
                    except BaseException as error:errors.append(error)
                thread=threading.Thread(target=observe,name='PUBLIC-common-checkpoint-poll')
                try:
                    thread.start();self.assertTrue(entered.wait(2));self.assertTrue(thread.is_alive())
                    # The optional historical read is still blocked, while
                    # status can read the completed common certified checkpoint.
                    with runtime._view_lock:
                        self.assertEqual(runtime.snapshot(),view)
                        self.assertEqual([row['profile'] for row in runtime._account_views],['AccountA','AccountB'])
                        self.assertTrue(all(row['certificate_height']==4 for row in runtime._account_views))
                        self.assertIs(runtime._verified_node,node);self.assertIs(runtime._verified_epoch,epoch)
                    node.certified_state.assert_called_once_with()
                    verified_core.assert_not_called();self.assertEqual(verified_account.call_count,2)
                    self.assertEqual(len(proofs),2)
                    self.assertTrue(all(proof['state']==core['state'] and proof['signed_header']==core['signed_header'] for proof in proofs))
                    self.assertTrue(all(call.args[1]==core['state']['height'] for call in node._query.call_args_list))
                    retired.assert_not_called();reconnected.assert_not_called()
                    release.set();thread.join(2);self.assertFalse(thread.is_alive())
                    if backfill_error:
                        self.assertEqual(results,[]);self.assertEqual(len(errors),1)
                        self.assertIsInstance(errors[0],ValueError);self.assertEqual(str(errors[0]),'GG_PUBLIC_BAD_BACKFILL')
                        retired.assert_not_called();reconnected.assert_not_called()
                        self.assertEqual(events,['account','account','backfill'])
                    else:
                        self.assertEqual(errors,[]);self.assertEqual(results,[view])
                        retired.assert_called_once_with(runtime.owner,node)
                        reconnected.assert_called_once_with(runtime,node)
                        self.assertEqual(events,['account','account','backfill','retire','reconnect'])
                finally:
                    release.set()
                    if thread.ident is not None:thread.join(2)
                self.assertFalse(thread.is_alive())

    def test_poll_rejects_changed_source_epoch_cancel_readiness_and_counter_rewind_before_publication(self):
        for failure in ('source','epoch','cancel','readiness','blocks','applied'):
            with self.subTest(failure=failure),self.fixture() as (m,node,owned),ExitStack() as stack:
                runtime=m.runtime.ProtocolRuntime();runtime.owner=node.owner;runtime.node=node
                node._packet=packet();node.poll=Mock(return_value={'producers':[]})
                node.selected_proof=Mock(return_value=packet())
                old_view={'PUBLIC':'previous authenticated view'};old_accounts=[{'profile':'Previous','nonce':'0'}]
                old_verified=object();old_epoch=object()
                runtime._view=old_view;runtime._account_views=old_accounts
                runtime._verified_node=old_verified;runtime._verified_epoch=old_epoch
                runtime._error='GG_PUBLIC_PREVIOUS_DIAGNOSTIC';runtime._revision=7
                previous=(0,2,2) if failure=='blocks' else (0,1,3) if failure=='applied' else (0,1,2)
                runtime._observations.append(previous)
                def account_snapshot():
                    if failure=='source':runtime.node=bare_node(m)
                    elif failure=='epoch':node._node={'process':object()}
                    elif failure=='cancel':runtime._cancel.set()
                    elif failure=='readiness':node.process_ready=lambda:False
                    return {'account':{'balance_atomic':'100','nonce':'1'},'account_exists':True,
                        'state':'BOUND','certificate_height':4}
                runtime.accounts['Account']=SimpleNamespace(name='Account',_lock=threading.RLock(),_tip=None,
                    anchor=lambda:node.anchor,public_address=lambda:PUBLIC,remember_account=Mock(),snapshot=account_snapshot)
                backfill=stack.enter_context(patch.object(runtime,'_observe_recent'))
                retired=stack.enter_context(patch.object(m.runtime.operation_submission,'retire_relay_operations'))
                reconnected=stack.enter_context(patch.object(m.runtime.reconnect,'verified'))
                error=('GG_PROTOCOL_CERTIFIED_COUNTER_REWIND' if failure in ('blocks','applied') else
                    'GG_PROTOCOL_NODE_RECOVERING' if failure=='readiness' else 'GG_PROTOCOL_TARGET_STOPPED')
                with self.assertRaisesRegex(ValueError,error):runtime._poll_once()
                self.assertIs(runtime._view,old_view);self.assertIs(runtime._account_views,old_accounts)
                self.assertIs(runtime._verified_node,old_verified);self.assertIs(runtime._verified_epoch,old_epoch)
                self.assertEqual(list(runtime._observations),[previous]);self.assertEqual(runtime._revision,7)
                self.assertEqual(runtime._error,'GG_PUBLIC_PREVIOUS_DIAGNOSTIC')
                backfill.assert_not_called();retired.assert_not_called();reconnected.assert_not_called()

    def test_online_account_open_scope_and_offline_legacy_boundary_are_explicit(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime.node=node
            with patch.object(runtime,'_dispatch',side_effect=lambda *a:owned.current(required=True)):
                found=runtime.dispatch('protocol.account_open',{'profile':'PUBLIC'})
            self.assertIs(found,Context.instances[0]);self.assertFalse(runtime._legacy_verification_used)
            runtime.node=None
            def legacy(*args):
                m.history._LEGACY_USAGE.get()()
                return 'OFFLINE'
            with patch.object(runtime,'_dispatch',side_effect=legacy):
                self.assertEqual(runtime.dispatch('protocol.account_open',{'profile':'PUBLIC'}),'OFFLINE')
            self.assertTrue(runtime._legacy_verification_used)

    def test_constructor_failure_cleanup_pending_retains_exact_context_and_never_replaces(self):
        from backend import gg_native_pipe_lifecycle as pipes
        with self.fixture() as (m,node,owned):
            node.context_constructor_pending=True
            with self.assertRaises(pipes.NativePipeStopPending):node.certified_state()
            context=Context.instances[0]
            self.assertIs(node._proof_context,context)
            self.assertEqual(node._proof_blocked,'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED')
            with self.assertRaisesRegex(ValueError,'RESTART_REQUIRED'):node.certified_state()
            self.assertEqual(len(Context.instances),1)
            context.pending=False;node.stop();self.assertIsNone(node._proof_context)

    def test_relay_constructor_failure_pending_retains_both_exact_resources(self):
        from backend import gg_native_pipe_lifecycle as pipes
        with self.fixture() as (m,node,owned):
            node.relay_constructor_pending=True
            with self.assertRaises(pipes.NativePipeStopPending):node.certified_state()
            self.assertIs(node._proof_relay,Relay.instances[0])
            self.assertIs(node._proof_context,Context.instances[0])
            self.assertFalse(Context.instances[0].closed)
            Relay.instances[0].pending=False;node.stop()
            self.assertIsNone(node._proof_context);self.assertTrue(Context.instances[0].closed)

    def test_invalid_argument_shape_rejects_before_any_owned_work(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime.node=node
            for name,args in [('protocol.proof',{'foreign':True}),('protocol.account_open',[])]:
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_COMMAND'):runtime.dispatch(name,args)
            self.assertEqual(Context.instances,[]);self.assertEqual(node.calls,[])

    def test_never_started_legacy_validator_open_tracks_actual_cached_history_use(self):
        from collections import OrderedDict
        with modules() as m:
            runtime=m.runtime.ProtocolRuntime();binary=Path('PUBLIC-no-file-needed')
            child=SimpleNamespace(poll=lambda:None)
            value=SimpleNamespace(closed=False,_stream=SimpleNamespace(closed=False,process=child))
            key=(str(binary.resolve()),None,'a'*64)
            def open_legacy(*args):return m.history.history({'genesis_hash':'a'*64},binary,None)
            with patch.object(m.history,'_CACHE',OrderedDict([(key,value)])),patch.object(runtime,'_dispatch',side_effect=open_legacy):
                self.assertIs(runtime.dispatch('protocol.validator_open',{'profile':'PUBLIC'}),value)
            self.assertTrue(runtime._legacy_verification_used)
            with patch.object(m.history,'close_all') as close_all:
                runtime.close();close_all.assert_called_once_with()

    def test_legacy_usage_notification_is_scoped_and_does_not_grant_cached_trust(self):
        with modules() as m:
            seen=[]
            self.assertIsNone(m.history._LEGACY_USAGE.get())
            with m.history.legacy_usage(lambda:seen.append('outer')):
                m.history._LEGACY_USAGE.get()()
                with m.history.legacy_usage(lambda:seen.append('inner')):m.history._LEGACY_USAGE.get()()
                m.history._LEGACY_USAGE.get()()
            self.assertEqual(seen,['outer','inner','outer']);self.assertIsNone(m.history._LEGACY_USAGE.get())

    def test_new_node_uses_fresh_cancel_event_not_stopped_runtime_event(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime._cancel.set();runtime.node=node
            node.certified_state()
            self.assertIs(Context.instances[0]._caller_cancel,node._stop_signal)
            self.assertFalse(node._stop_signal.is_set());self.assertTrue(runtime._cancel.is_set())

    def test_failed_saved_floor_after_ready_retires_exact_transport_and_context(self):
        with self.fixture() as (m,node,owned):
            node._pending_certificate=packet();node._transport=None
            node._start_cancelled=lambda:False
            node.profile.native_node_signer=lambda:'PUBLIC-NO-SECRET-SIGNER-SEAM'
            transport=SimpleNamespace(process=object(),alive=lambda:True,
                request_stop=lambda:node.events.append('transport-stop'),
                close=lambda:node.events.append('transport-close'))
            with patch.object(m.light,'ProofTransportClient',return_value=transport),\
                    patch.object(m.light.protocol,'verify_selected',side_effect=ValueError('GG_PUBLIC_BAD_SAVED_PROOF')):
                with self.assertRaisesRegex(ValueError,'GG_PUBLIC_BAD_SAVED_PROOF'):node.start()
            self.assertIsNone(node._transport);self.assertIsNone(node._node['process'])
            self.assertTrue(Context.instances[0].closed)
            self.assertIn('transport-close',node.events);self.assertIsNone(node._packet)

    def test_queued_proof_lock_expiry_latches_before_creating_any_context(self):
        with self.fixture() as (m,node,owned):
            node._lock=SimpleNamespace(acquire=lambda **kwargs:False,release=Mock())
            deadline=time.monotonic()+.002
            with self.assertRaisesRegex(ValueError,'PROOF_WAIT_STOPPED'):
                with node.verification(deadline=deadline):pass
            self.assertEqual(node._proof_blocked,'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED')
            self.assertEqual(Context.instances,[]);node._lock.release.assert_not_called()

    def test_real_constructor_retention_callback_runs_before_first_owner_fence_or_effect(self):
        from backend import gg_node_store as nodes,gg_observer_profile as observers
        with modules() as m:
            node=bare_node(m)
            owner=nodes.NodeProfile.__new__(nodes.NodeProfile)
            profile=observers.ObserverProfile.__new__(observers.ObserverProfile)
            for item in (owner,profile):item._db=object();item._lease=1;item._lock=threading.RLock()
            node.owner=owner;node.profile=profile
            node.binary=Path(m.owned.__file__)
            info=node.binary.stat();node._stamp=(info.st_size,info.st_mtime_ns)
            retained=[]
            def retain(value):
                retained.append(value)
                self.assertIs(value.node,node);self.assertEqual(value._streams,())
                self.assertIsNone(value._watcher)
                raise ValueError('GG_PUBLIC_STOP_BEFORE_ANY_EFFECT')
            with patch.object(m.light.protocol,'validate_pin',side_effect=deepcopy),\
                    patch.object(m.owned.pipes.COMMITTEE_CONTEXT_INIT,'construction',side_effect=AssertionError('Effect before handoff')):
                with self.assertRaisesRegex(ValueError,'STOP_BEFORE_ANY_EFFECT'):
                    m.owned.OwnedPublicVerification(node,deadline=time.monotonic()+2,
                        cancel=threading.Event(),check=lambda:None,retain=retain)
            self.assertEqual(len(retained),1);self.assertTrue(retained[0]._resource_retired)

    def test_owned_only_runtime_close_never_closes_unrelated_global_history(self):
        with self.fixture() as (m,node,owned),patch('backend.gg_committee_history.close_all') as close_all:
            runtime=m.runtime.ProtocolRuntime()
            runtime.close();close_all.assert_not_called()
            runtime._legacy_verification_used=True
            runtime.close();close_all.assert_called_once_with()

    def test_online_account_open_passes_exact_active_deadline_check(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime.node=node
            observed=[]
            def open_account(name,*,check):
                context=owned.current(required=True)
                self.assertIs(check.__self__,context);self.assertIs(check.__func__,Context.check)
                check();observed.append(name)
                return SimpleNamespace(snapshot=lambda:{'state':'PUBLIC-opened'})
            with patch.object(m.runtime.AccountProfile,'open',side_effect=open_account):
                self.assertEqual(runtime.dispatch('protocol.account_open',{'profile':'Public'}),{'state':'PUBLIC-opened'})
            self.assertEqual(observed,['Public']);self.assertIn('Public',runtime.accounts)

    def test_mid_account_replay_wrapped_deadline_leaves_unpublished_and_latched(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime.node=node
            replayed=[]
            clock=[time.monotonic()]
            def replay(name,*,check):
                check();replayed.append('first-original')
                clock[0]+=61
                try:check()
                except ValueError:
                    # AccountProfile.open deliberately wraps invalid/unavailable
                    # replay errors. Its real profile cleanup is covered there;
                    # this seam tests the caller's bound and no publication.
                    raise ValueError('GG_ACCOUNT_PROFILE_INVALID_OR_UNAVAILABLE') from None
                replayed.append('forbidden-second-original')
            with patch.object(m.runtime.AccountProfile,'open',side_effect=replay),patch.object(time,'monotonic',side_effect=lambda:clock[0]):
                with self.assertRaisesRegex(ValueError,'INVALID_OR_UNAVAILABLE'):
                    runtime.dispatch('protocol.account_open',{'profile':'Public'})
            self.assertEqual(replayed,['first-original']);self.assertEqual(runtime.accounts,{})
            self.assertEqual(node._proof_blocked,'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED')
            with self.assertRaisesRegex(ValueError,'RESTART_REQUIRED'):node.certified_state()
            self.assertEqual(len(Context.instances),1)

    def test_inherited_query_readiness_rejects_before_ownership_work(self):
        with self.fixture() as (m,node,owned):
            node.process_ready=lambda:False
            for call in (lambda:node.selected_proof('account',PUBLIC),lambda:node.original_core('a'*64)):
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_NODE_RECOVERING'):call()
            self.assertEqual(Context.instances,[]);self.assertEqual(node.calls,[])


    def test_expired_scope_blocks_real_ready_start_and_ordinary_transport_but_keeps_cleanup(self):
        from types import MethodType
        with self.fixture() as (m,node,owned):
            process=Mock();process.poll.return_value=None
            node.owner=Mock(_closed=False,_failed=False,_db=object(),_lease=object())
            node.profile._closed=node.profile._failed=False
            node.profile._db=object();node.profile._lease=object()
            node._transport_lifetimes=tuple((value,value._db,value._lease) for value in (node.owner,node.profile))
            selected=m.light.native_resources.current(node)
            transport=SimpleNamespace(process=process,alive=lambda:True,
                call=Mock(return_value={'PUBLIC':'fake transport reached'}),
                request_stop=lambda:node.events.append('transport-stop'),
                close=lambda:node.events.append('transport-close'),
                _protected_owners=(node.owner,node.profile),_resources=selected,
                ready={'event':'READY','schema':m.light.TRANSPORT_SCHEMA,
                    'genesis_hash':node.anchor['genesis_hash'],'peer_key':node.endpoint['server_key'],
                    'resources':selected.ready()})
            node._transport=transport;node._transport_ready_epoch=(transport,process)
            node._node={'process':process}
            # Exercise the genuine bound admission/readiness methods, including
            # inherited cancellation and exact epoch/resource/profile checks.
            node._check_start=MethodType(m.light.LightProtocolNode._check_start,node)
            node.process_ready=MethodType(m.light.LightProtocolNode.process_ready,node)
            self.assertTrue(node.process_ready());node._check_start()
            clock=[time.monotonic()]
            with patch.object(time,'monotonic',side_effect=lambda:clock[0]):
                with self.assertRaisesRegex(ValueError,'DEADLINE'):
                    with node.verification():clock[0]+=61
            self.assertEqual(node._proof_blocked,'GG_PROTOCOL_LIGHT_PROOF_RESTART_REQUIRED')
            self.assertFalse(node.process_ready())
            node.snapshot=Mock(side_effect=AssertionError('Blocked node published ready snapshot'))
            for call in (node._check_start,
                    lambda:node._call({'method':'state'}),
                    lambda:node._call({'method':'account_dummy','PUBLIC':'not a payment'}),
                    lambda:node.submit_operation(b'PUBLIC-invalid-no-payment',object()),node.start):
                with self.assertRaisesRegex(ValueError,'PROOF_RESTART_REQUIRED'):call()
            transport.call.assert_not_called();node.snapshot.assert_not_called()
            self.assertEqual(len(Context.instances),1)
            # This is transport admission/liveness evidence, not a valid-money
            # bypass claim. The blocked guard must never obstruct exact cleanup.
            node.stop();self.assertIsNone(node._transport);self.assertIsNone(node._proof_context)
            node.close();self.assertTrue(node._closed)
            self.assertEqual(node.events.count('transport-close'),1)


    def test_account_submission_keeps_owned_verifier_through_account_validation(self):
        from backend import gg_financial_dag as financial
        for exact_batch in (None, {'number':'2','PUBLIC':'exact-new-reference'}):
            with self.subTest(exact_batch=exact_batch is not None), self.fixture() as (m,node,owned), ExitStack() as stack:
                runtime=m.runtime.ProtocolRuntime();runtime.owner=node.owner;runtime.node=node
                events=[]
                def account_validation(packet):
                    context=owned.current(required=True)
                    self.assertIs(context.node,node)
                    self.assertIs(node._proof_context,context)
                    context.check();events.append('account-validated-in-owned-context')
                    return None
                def original(reference):
                    self.assertIs(reference,exact_batch)
                    self.assertIsNotNone(owned.current(required=True))
                    return b'PUBLIC original: stop before claim or network handoff'
                def before_admission(raw):
                    self.assertIsNone(owned.current())
                    events.append('owned-scope-retired-before-admission')
                    raise ValueError('GG_FIXTURE_STOP_BEFORE_PUBLICATION')
                account=SimpleNamespace(name='PUBLIC account',_lock=threading.RLock(),public_address=lambda:PUBLIC,
                    pending=account_validation,remember_account=account_validation,original=original,
                    check_payment_submission=before_admission,claim_payment_submission=Mock())
                node.responses=lambda value: {'PUBLIC':'account-proof-seam'} if value.get('path')=='/gg/financial-dag/account-proof' else packet()
                stack.enter_context(patch.object(runtime,'_codec_cell',return_value=object()))
                stack.enter_context(patch.object(runtime,'_codec_validate'))
                def selected_account_verification(*args,**kwargs):
                    self.assertIs(owned.current(required=True).node,node)
                    return {}  # Explicit certificate seam, as in the lock-order fixture.
                stack.enter_context(patch.object(financial,'verify_account',side_effect=selected_account_verification))
                if exact_batch is None:
                    self.assertEqual(runtime._submit_light_account(account)['state'],'NO_UNCONSUMED_PAYMENT_ORIGINALS')
                    self.assertEqual(events,['account-validated-in-owned-context'])
                else:
                    with self.assertRaisesRegex(ValueError,'GG_FIXTURE_STOP_BEFORE_PUBLICATION'):
                        runtime._submit_light_account(account,exact_batch)
                    self.assertEqual(events,['account-validated-in-owned-context','owned-scope-retired-before-admission'])
                account.claim_payment_submission.assert_not_called()
                self.assertIsNone(node._proof_context)

    def test_admission_certificate_uses_owned_scope_without_lending_it_to_publication(self):
        for mismatch in (False,True):
            with self.subTest(mismatch=mismatch), self.fixture() as (m,node,owned), ExitStack() as stack:
                runtime=m.runtime.ProtocolRuntime();runtime.owner=node.owner;runtime.node=node
                raw=b'PUBLIC synthetic document; never signed or published'
                header={'document_hash':'c'*64};job={'PUBLIC':'verified admission job'};events=[]
                node.profile.native_node_signer=lambda:SimpleNamespace(pubkey=lambda:bytes.fromhex(PUBLIC))
                node.selected_proof=Mock(return_value=packet())
                def pending(proof):
                    self.assertIs(owned.current(required=True).node,node)
                    return raw
                def claim(value,*,check):
                    check()
                    self.assertEqual(value,raw);self.assertIsNone(owned.current())
                    events.append('claim')
                account=SimpleNamespace(name='PUBLIC account',_lock=threading.RLock(),
                    public_address=lambda:PUBLIC,pending=pending,claim_payment_submission=claim,
                    check_payment_submission=lambda value:events.append('check'))
                def call(value,**bounds):
                    # Neither negotiating/challenging nor publication borrows
                    # the owned proof relay's read-only transport authority.
                    self.assertIsNone(owned.current());self.assertIsNone(node._proof_context)
                    self.assertIs(bounds['cancel'],runtime._cancel)
                    events.append(value['method'])
                    if value['method']=='account_codec':raise ValueError('GG_PROTOCOL_RELAY_METHOD')
                    if value['method']=='account_challenge':
                        return {'schema':'gg.protocol.relay-admission-challenge.v1','certificate':packet(),
                                'job':{'PUBLIC':'different job'} if mismatch else job,'monetary_reward_asserted':False}
                    self.assertEqual(value['method'],'account_open')
                    raise ValueError('GG_FIXTURE_STOP_AT_PUBLICATION')
                node._transport.call.side_effect=call
                def verify_admission(*args,**kwargs):
                    current=owned.current(required=True)
                    self.assertIs(current.node,node);self.assertIs(node._proof_context,current)
                    m.runtime.protocol.verify_selected(args[1],args[2])
                    events.append('verify-admission');return job
                def mine(*args,**kwargs):
                    self.assertIsNone(owned.current());self.assertIsNone(node._proof_context)
                    events.append('mine');return {'PUBLIC':'solution'},0,0
                stack.enter_context(patch.object(runtime,'_codec_cell',return_value=object()))
                stack.enter_context(patch.object(runtime,'_codec_validate'))
                stack.enter_context(patch.object(m.runtime.inbox,'document_header',return_value=header))
                admission=stack.enter_context(patch.object(m.runtime.inbox,'admission_job',side_effect=verify_admission))
                mining=stack.enter_context(patch.object(m.runtime.economy,'mine_work',side_effect=mine))
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_RELAY_CHALLENGE' if mismatch else 'GG_FIXTURE_STOP_AT_PUBLICATION'):
                    runtime._submit_light_account(account)
                expected=['check','account_codec','account_challenge','verify-admission']
                self.assertEqual(events,expected if mismatch else expected+['mine','account_open'])
                admission.assert_called_once()
                self.assertEqual(mining.call_count,0 if mismatch else 1)
                self.assertEqual(len(Context.instances),2)
                self.assertTrue(all(context.closed for context in Context.instances))
                self.assertIsNone(owned.current());self.assertIsNone(node._proof_context)

    def test_busy_account_poll_and_existing_sender_complete_without_lock_inversion(self):
        from backend import gg_financial_dag as financial
        with self.fixture() as (m,node,owned),ExitStack() as stack:
            runtime=m.runtime.ProtocolRuntime();runtime.owner=node.owner;runtime.node=node
            runtime.snapshot=lambda:deepcopy(runtime._account_views)
            runtime._account_views=[{'profile':'Account','nonce':'0','certificate_height':3}]
            account_held=threading.Event();node_held=threading.Event();sender_requests_node=threading.Event()
            errors=[];completed=[];queries=[];attempts=[]
            class ObservedLock:
                def __init__(inner):inner.lock=threading.RLock()
                def acquire(inner,blocking=True):
                    attempts.append((threading.current_thread().name,blocking))
                    return inner.lock.acquire(blocking=blocking)
                def release(inner):inner.lock.release()
                def __enter__(inner):inner.acquire();return inner
                def __exit__(inner,*args):inner.release()
            account=SimpleNamespace(name='Account',_lock=ObservedLock(),_tip=None,anchor=lambda:node.anchor,public_address=lambda:PUBLIC,
                pending=Mock(return_value=None),remember_account=Mock(),snapshot=lambda:{
                    'account':{'balance_atomic':'100','nonce':'1'},'account_exists':True,
                    'state':'CERTIFIED','certificate_height':4})
            runtime.accounts={'Account':account}
            def response(value):
                if value.get('path')=='/gg/financial-dag/account-proof':
                    queries.append(threading.current_thread().name)
                    return {'PUBLIC':'account-proof-seam'}
                value=packet();value['state']['financial_dag']['blocks']='0';return value
            node.responses=response
            original_poll=node.poll
            def poll(**kwargs):
                value=original_poll(**kwargs)
                if threading.current_thread().name=='PUBLIC-account-poll':
                    node_held.set()
                    if not sender_requests_node.wait(1):raise AssertionError('Sender never requested node')
                return value
            node.poll=poll
            stack.enter_context(patch.object(runtime,'_codec_cell',return_value=object()))
            stack.enter_context(patch.object(runtime,'_codec_validate'))
            stack.enter_context(patch.object(m.runtime.operation_submission,'retire_relay_operations',return_value=0))
            def verify(*args,**kwargs):self.assertIsNotNone(owned.current(required=True));return {}
            stack.enter_context(patch.object(financial,'verify_account',side_effect=verify))
            def sender():
                context=Context(node,deadline=time.monotonic()+1,cancel=node._stop_signal,check=node._check_start)
                try:
                    with context.activated(),account._lock:
                        account_held.set()
                        if not node_held.wait(1):raise AssertionError('Poll never held node')
                        sender_requests_node.set()
                        completed.append(runtime._submit_light_account(account)['state'])
                except BaseException as error:errors.append(error)
                finally:context.close()
            def observer():
                try:runtime._poll_once();completed.append('POLL')
                except BaseException as error:errors.append(error)
            sending=threading.Thread(target=sender,name='PUBLIC-account-sender')
            polling=threading.Thread(target=observer,name='PUBLIC-account-poll')
            try:
                sending.start();self.assertTrue(account_held.wait(1));polling.start()
                sending.join(2);polling.join(2)
                self.assertFalse(sending.is_alive());self.assertFalse(polling.is_alive())
                self.assertEqual(errors,[])
                self.assertCountEqual(completed,['NO_UNCONSUMED_PAYMENT_ORIGINALS','POLL'])
                self.assertIn(('PUBLIC-account-poll',False),attempts)
                self.assertNotIn('PUBLIC-account-poll',queries)
                self.assertEqual(runtime._account_views,[{'profile':'Account','nonce':'0','certificate_height':3}])
                self.assertEqual(node._proof_blocked,'');self.assertEqual(len(Context.instances),2)
                self.assertTrue(all(c.deadline>time.monotonic() for c in Context.instances))
                # Once the exact account is free, the next normal poll catches
                # up its certified row instead of fabricating a fresh value.
                runtime._poll_once()
                self.assertEqual(runtime._account_views[0]['nonce'],'1')
                self.assertEqual(runtime._account_views[0]['certificate_height'],4)
                self.assertEqual(account.remember_account.call_count,1)
                self.assertEqual(account.pending.call_count,1)
                self.assertTrue(all(value['method'] in ('state_compact','query') for value in node.calls))
            finally:
                sender_requests_node.set();node_held.set();node.request_stop()
                for thread in (sending,polling):
                    if thread.ident is not None:thread.join(2)
                self.assertFalse(sending.is_alive());self.assertFalse(polling.is_alive())

    def test_busy_scoped_existing_account_commands_allocate_no_node_context_or_ipc(self):
        with self.fixture() as (m,node,owned):
            runtime=m.runtime.ProtocolRuntime();runtime.node=node
            lock=threading.RLock();held=threading.Event();release=threading.Event()
            runtime.accounts['Account']=SimpleNamespace(_lock=lock)
            def holder():
                with lock:held.set();release.wait(2)
            thread=threading.Thread(target=holder,name='PUBLIC-account-holder')
            try:
                thread.start();self.assertTrue(held.wait(1))
                for command in ('protocol.account_open','protocol.account_observe','protocol.account_review',
                        'protocol.registration_review','protocol.cancel_review','protocol.operation_review',
                        'protocol.operation_outcome','protocol.account_relay_status'):
                    with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ACCOUNT_BUSY'):
                        runtime.dispatch(command,{'profile':'Account'})
                self.assertEqual(Context.instances,[]);self.assertEqual(node.calls,[])
                self.assertTrue(node._lock.acquire(blocking=False));node._lock.release()
                self.assertEqual(node._proof_blocked,'')
            finally:release.set();thread.join(2)
            self.assertFalse(thread.is_alive())

    def test_full_node_poll_preserves_blocking_account_semantics(self):
        with self.fixture() as (m,light_node,owned),ExitStack() as stack:
            runtime=m.runtime.ProtocolRuntime();runtime.owner=light_node.owner
            core=packet();core['state']['financial_dag']['blocks']='0'
            node=SimpleNamespace(role='REPLICA',anchor=light_node.anchor,_lock=threading.RLock(),_node={},
                process_ready=lambda:True,poll=lambda **kwargs:{'producers':[]},_packet=core,
                binary=light_node.binary,_stamp=light_node._stamp,
                snapshot=lambda:{'producers':[]},selected_proof=Mock(return_value={'PUBLIC':'full-node proof seam'}))
            runtime.node=node;runtime.snapshot=lambda:None
            held=threading.Event();release=threading.Event();attempted=threading.Event();modes=[];errors=[]
            class ObservedLock:
                def __init__(inner):inner.lock=threading.RLock()
                def acquire(inner,blocking=True):
                    if threading.current_thread().name=='PUBLIC-full-poll':modes.append(blocking);attempted.set()
                    return inner.lock.acquire(blocking=blocking)
                def release(inner):inner.lock.release()
                def __enter__(inner):inner.acquire();return inner
                def __exit__(inner,*args):inner.release()
            lock=ObservedLock()
            runtime.accounts={'Account':SimpleNamespace(name='Account',_lock=lock,_tip=None,anchor=lambda:node.anchor,
                public_address=lambda:PUBLIC,remember_account=Mock(),snapshot=lambda:{
                    'account':{'balance_atomic':'100','nonce':'1'},'account_exists':True,
                    'state':'CERTIFIED','certificate_height':4})}
            stack.enter_context(patch.object(m.runtime.operation_submission,'retire_relay_operations',return_value=0))
            def holder():
                with lock:held.set();release.wait(2)
            def poll():
                try:runtime._poll_once()
                except BaseException as error:errors.append(error)
            holding=threading.Thread(target=holder,name='PUBLIC-full-account-owner')
            polling=threading.Thread(target=poll,name='PUBLIC-full-poll')
            try:
                holding.start();self.assertTrue(held.wait(1))
                runtime._poll_once(wait_for_accounts=False)
                node.selected_proof.assert_not_called()
                polling.start();self.assertTrue(attempted.wait(1))
                self.assertTrue(polling.is_alive());node.selected_proof.assert_not_called()
                self.assertEqual(modes,[True]);release.set();holding.join(2);polling.join(2)
                self.assertEqual(errors,[]);node.selected_proof.assert_called_once()
                self.assertEqual(runtime._account_views[0]['nonce'],'1')
                self.assertEqual(Context.instances,[])
            finally:
                release.set()
                for thread in (holding,polling):
                    if thread.ident is not None:thread.join(2)
            self.assertFalse(holding.is_alive());self.assertFalse(polling.is_alive())


if __name__=='__main__':unittest.main()
