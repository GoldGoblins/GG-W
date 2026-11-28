"""Finite private-control traffic fixtures; no SDK child, listener or network.

Counters here are declared native replies, never measurements of fixture IPC.
Existing PUBLIC transport and owned-relay fixtures provide lifecycle seams.
The Go suite separately verifies the encrypted stream counter boundary.
"""
from copy import deepcopy
from pathlib import Path
import os
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_transport as transport
from backend import gg_external_payment_relay as adapter
from backend.gg_node_store import pack,unpack
from tests import test_protocol_transport_history as framing
from tests import test_external_payment_relay as owned_fixtures


def payload(**changes):
    return {'schema':transport.TRAFFIC_SCHEMA,'scope':'ENCRYPTED_TCP_STREAM',
            'sent_bytes':'123','received_bytes':'456','requests':'7',**changes}


def response(anchor='a'*64,**changes):
    return {'schema':transport.SCHEMA,'event':'TRAFFIC','genesis_hash':anchor,
            'id':0,'payload':payload(),**changes}


class TrafficClientTests(unittest.TestCase):
    def test_shared_timer_cancel_waits_for_started_kill_and_fences_late_callback(self):
        client=self.client();callbacks=[];entered=threading.Event();release=threading.Event();cancelled=threading.Event();kills=[]
        def kill():entered.set();release.wait(2);kills.append(True)
        client.process.kill=kill
        def fake_timer(seconds,callback):
            callbacks.append(callback);return SimpleNamespace(start=lambda:None,cancel=lambda:None)
        with patch.object(transport.threading,'Timer',side_effect=fake_timer):
            timer=transport._Pipe._timer(client,1)
        callback=threading.Thread(target=callbacks[0]);canceller=threading.Thread(target=lambda:(timer.cancel(),cancelled.set()))
        try:
            callback.start();self.assertTrue(entered.wait(1));self.assertTrue(client._closed)
            canceller.start();self.assertFalse(cancelled.wait(.03));release.set()
            callback.join(1);canceller.join(1)
            self.assertFalse(callback.is_alive());self.assertFalse(canceller.is_alive());self.assertTrue(cancelled.is_set())
            callbacks[0]();self.assertEqual(kills,[True])
        finally:
            release.set()
            for thread in (callback,canceller):
                if thread.ident is not None:thread.join(1)

    def test_shared_timer_does_not_kill_replacement_or_act_after_cancellation(self):
        client=self.client();callbacks=[];original=client.process;original.kill=Mock()
        def fake_timer(seconds,callback):
            callbacks.append(callback);return SimpleNamespace(start=lambda:None,cancel=lambda:None)
        with patch.object(transport.threading,'Timer',side_effect=fake_timer):
            timer=transport._Pipe._timer(client,1)
            client.process=SimpleNamespace(kill=Mock())
            callbacks[0]();original.kill.assert_not_called();client.process.kill.assert_not_called()
            self.assertFalse(client._closed);timer.cancel()
            client.process=original
            callbacks[0]();original.kill.assert_not_called();self.assertFalse(client._closed)

    def setUp(self):
        lifecycle=framing.TransportBoundaryTests()
        self.addCleanup(lifecycle.doCleanups);lifecycle.setUp()
        timer=patch.object(transport.threading,'Timer',side_effect=lambda *args:
            SimpleNamespace(start=lambda:None,cancel=lambda:None))
        timer.start();self.addCleanup(timer.stop)

    def client(self,raw=None,*,capability=transport.TRAFFIC_SCHEMA):
        value=object.__new__(transport.ProofTransportClient)
        value.process=framing.FakeProcess(framing.framed(response()) if raw is None else raw)
        value._control=threading.RLock();value._write_lock=threading.RLock()
        value._counter=40;value._last_request=123.5;value.last_contact=98.5;value._backoff=2
        value._traffic_schema=capability;value._closed=False;value.stamp=None
        value.anchor={'genesis_hash':'a'*64};value._protected_owners=()
        value._timer=lambda seconds:SimpleNamespace(cancel=lambda:None)
        return value

    def test_exact_payload_keeps_canonical_uint64_strings(self):
        original=payload(sent_bytes='0',received_bytes=str(2**64-1),requests=str(2**64-1))
        result=transport._traffic_payload(original)
        self.assertEqual(result,original);self.assertIsNot(result,original)
        result['sent_bytes']='1';self.assertEqual(original['sent_bytes'],'0')

    def test_payload_rejects_noncanonical_overflow_and_nonstring_counters(self):
        for bad in ('','00','01','+1','-1','1.0',' 1','1 ','1\n','١',str(2**64),
                    '9'*100,0,True,None,1.0):
            for name in ('sent_bytes','received_bytes','requests'):
                with self.subTest(counter=name,bad=bad),self.assertRaisesRegex(ValueError,'RELAY_RESPONSE'):
                    transport._traffic_payload(payload(**{name:bad}))

    def test_payload_requires_exact_schema_scope_and_five_fields(self):
        missing=payload();missing.pop('requests')
        for bad in (None,[],missing,payload(schema='foreign'),payload(scope='IPC'),payload(extra='0')):
            with self.subTest(value=bad),self.assertRaisesRegex(ValueError,'RELAY_RESPONSE'):
                transport._traffic_payload(bad)

    def test_local_stats_uses_control_without_pacing_rpc_or_contact_changes(self):
        client=self.client();before=(client._counter,client._last_request,client._backoff,client.last_contact)
        with patch.object(transport.time,'sleep',side_effect=AssertionError('stats must not pace')):
            self.assertEqual(client.traffic_observation(),payload())
        self.assertEqual(before,(client._counter,client._last_request,client._backoff,client.last_contact))
        raw=client.process.stdin.getvalue()
        self.assertEqual(struct.unpack('>I',raw[:4])[0],len(raw)-4)
        self.assertEqual(unpack(raw[4:]),{'schema':transport.SCHEMA,'event':'LOCAL_TRAFFIC',
            'genesis_hash':'a'*64,'id':0})
        self.assertFalse(client._closed)

    def test_absent_or_unknown_capability_never_writes_or_reads(self):
        for capability in (None,'','gg.protocol.transport-traffic.future'):
            client=self.client(capability=capability)
            with self.subTest(capability=capability),self.assertRaisesRegex(ValueError,'^GG_PROTOCOL_TRAFFIC_UNAVAILABLE$'):
                client.traffic_observation()
            self.assertEqual(client.process.stdin.getvalue(),b'');self.assertEqual(client.process.stdout.tell(),0)
            self.assertFalse(client._closed)

    def test_supported_capability_still_requires_live_process(self):
        client=self.client();client.process.kill()
        with self.assertRaisesRegex(ValueError,'RELAY_STOPPED'):client.traffic_observation()
        self.assertEqual(client.process.stdin.getvalue(),b'')

    def test_local_reply_must_match_exact_event_chain_zero_id_and_shape(self):
        missing=response();missing.pop('id')
        wrong=[response(event='RESPONSE'),response(event='READY'),response(schema='foreign'),
               response(genesis_hash='b'*64),response(id=1),response(id=False),response(id=True),
               response(error='GG_PROTOCOL_RELAY_LIMIT'),response(peer_key='PUBLIC'),missing,
               response(payload=payload(requests='01'))]
        for reply in wrong:
            client=self.client(framing.framed(reply))
            with self.subTest(reply=reply),self.assertRaisesRegex(ValueError,'RELAY_RESPONSE'):
                client.traffic_observation()
            self.assertTrue(client._closed)

    def test_uncertain_local_framing_poisons_before_another_caller_can_send(self):
        for raw in (b'',b'\0\0',struct.pack('>I',transport.MAX_FRAME+1),
                    struct.pack('>I',8)+b'{}',framing.framed({'schema':'foreign'})):
            client=self.client(raw)
            with self.subTest(raw=raw),self.assertRaises(ValueError):client.traffic_observation()
            self.assertTrue(client._closed);before=client.process.stdin.getvalue()
            with patch.object(transport.time,'sleep',return_value=None),self.assertRaisesRegex(ValueError,'RELAY_STOPPED'):
                client.call({'method':'state'})
            self.assertEqual(client.process.stdin.getvalue(),before)

    def test_partial_local_write_is_uncertain_and_poisons(self):
        client=self.client();client.process.stdin=SimpleNamespace(write=lambda raw:len(raw)-1,flush=lambda:None)
        with self.assertRaisesRegex(ValueError,'RELAY_DISCONNECTED'):client.traffic_observation()
        self.assertTrue(client._closed);self.assertEqual(client.process.stdout.tell(),0)

    def test_delayed_timer_kill_cannot_outlive_control_or_hit_a_later_caller(self):
        client=self.client();callbacks=[];errors=[];normal=[];kills=[]
        reading=threading.Event();read_resume=threading.Event();kill_entered=threading.Event()
        kill_resume=threading.Event();kill_done=threading.Event();normal_entered=threading.Event()
        real_read=client.process.stdout.read;real_kill=client.process.kill
        def read(size):reading.set();read_resume.wait(1);return real_read(size)
        def kill():
            kill_entered.set();kill_resume.wait(1);real_kill();kills.append(True);kill_done.set()
        def timer(seconds,callback):
            callbacks.append(callback);return SimpleNamespace(start=lambda:None,cancel=lambda:None)
        def observe():
            try:client.traffic_observation()
            except BaseException as error:errors.append(error)
        def next_user():
            with client._control:
                normal.append((kill_done.is_set(),client._closed));normal_entered.set()
        client.process.stdout=SimpleNamespace(read=read);client.process.kill=kill
        worker=threading.Thread(target=observe);expiry=None;later=None
        with patch.object(transport.threading,'Timer',side_effect=timer):
            worker.start()
            try:
                self.assertTrue(reading.wait(1));self.assertEqual(len(callbacks),1)
                expiry=threading.Thread(target=callbacks[0]);expiry.start();self.assertTrue(kill_entered.wait(1))
                read_resume.set();later=threading.Thread(target=next_user);later.start()
                self.assertFalse(normal_entered.wait(.05));self.assertTrue(worker.is_alive())
            finally:
                read_resume.set();kill_resume.set();worker.join(1)
                if expiry is not None:expiry.join(1)
                if later is not None:later.join(1)
        self.assertFalse(worker.is_alive());self.assertTrue(errors)
        self.assertEqual(normal,[(True,True)]);self.assertEqual(kills,[True])
        callbacks[0]();self.assertEqual(kills,[True])

    def test_stats_between_remote_calls_does_not_consume_remote_id(self):
        remote=lambda counter:{'schema':transport.SCHEMA,'event':'RESPONSE','genesis_hash':'a'*64,
                               'id':counter,'payload':{'PUBLIC':'remote'}}
        client=self.client(b''.join(framing.framed(value) for value in (remote(41),response(),remote(42))))
        with patch.object(transport.time,'sleep',return_value=None):
            self.assertEqual(client.call({'method':'state'}),{'PUBLIC':'remote'})
            contact=client.last_contact;last=client._last_request
            self.assertEqual(client.traffic_observation(),payload())
            self.assertEqual((client._counter,client.last_contact,client._last_request),(41,contact,last))
            self.assertEqual(client.call({'method':'state'}),{'PUBLIC':'remote'})
        self.assertEqual(client._counter,42)
        raw=client.process.stdin.getvalue();frames=[]
        while raw:
            length=struct.unpack('>I',raw[:4])[0];frames.append(unpack(raw[4:4+length]));raw=raw[4+length:]
        self.assertEqual([(frame['event'],frame['id']) for frame in frames],[('REQUEST',41),('LOCAL_TRAFFIC',0),('REQUEST',42)])

    def bootstrap(self,capability,*,mode='CLIENT'):
        key=framing.public_key('traffic-client');expected=framing.public_key('traffic-server').pubkey().hex()
        pin={'genesis_hash':'c'*64,'genesis':{'protocol':{'environment':'TESTNET'}}}
        ready={'schema':transport.SCHEMA,'event':'READY','genesis_hash':pin['genesis_hash'],
               'peer_key':expected if mode=='CLIENT' else key.pubkey().hex()}
        if capability is not None:ready['traffic_schema']=capability
        process=framing.FakeProcess(framing.framed(ready))
        with patch.object(transport.protocol,'validate_pin',side_effect=deepcopy), \
                patch.object(transport._Pipe,'_spawn_pipe',return_value=process), \
                patch.object(transport._Pipe,'_timer',return_value=SimpleNamespace(cancel=lambda:None)):
            if mode=='CLIENT':
                pipe=transport.ProofTransportClient(key,pin,{'host':'127.0.0.1','port':12345,'server_key':expected},
                    binary=Path('PUBLIC-test-binary'),stamp=None)
            else:
                pipe=transport._Pipe(key,pin,{'mode':'SERVER'},binary=Path('PUBLIC-test-binary'),stamp=None)
        self.addCleanup(pipe.close);return pipe

    def test_client_ready_capability_is_optional_and_unknown_is_unavailable(self):
        for capability in (None,'','gg.protocol.transport-traffic.future',transport.TRAFFIC_SCHEMA):
            pipe=self.bootstrap(capability);self.assertEqual(pipe._traffic_schema,capability)
            before=pipe.process.stdin.getvalue()
            if capability!=transport.TRAFFIC_SCHEMA:
                with self.assertRaisesRegex(ValueError,'TRAFFIC_UNAVAILABLE'):pipe.traffic_observation()
                self.assertEqual(pipe.process.stdin.getvalue(),before)

    def test_malformed_ready_capability_and_server_capability_are_rejected(self):
        for capability in (True,123,{},[], 'x'*129):
            with self.subTest(capability=capability),self.assertRaisesRegex(ValueError,'RELAY_IDENTITY'):
                self.bootstrap(capability)
        with self.assertRaisesRegex(ValueError,'RELAY_IDENTITY'):
            self.bootstrap(transport.TRAFFIC_SCHEMA,mode='SERVER')


class TrafficPipeProcess(owned_fixtures.PublicPipeProcess):
    def __init__(self,case):
        super().__init__(case)
        self.local_frames=[];self.local_payload=payload();self.local_changes={}
        self.local_raw=None;self.block_stats=False;self.partial_stats=False

    def write(self,raw):
        frame=unpack(raw[4:])
        if frame.get('event')!='LOCAL_TRAFFIC':return super().write(raw)
        assert struct.unpack('>I',raw[:4])[0]==len(raw)-4
        self.local_frames.append(frame);self.entered.set()
        if self.partial_stats:return len(raw)-1
        if self.block_stats:return len(raw)
        reply=response(frame['genesis_hash'],payload=deepcopy(self.local_payload),**self.local_changes)
        with self.condition:
            self.output.extend(framing.framed(reply) if self.local_raw is None else self.local_raw)
            self.condition.notify_all()
        return len(raw)


@unittest.skipUnless(os.name=='nt','existing PUBLIC owned sender fixture is Windows only')
class OwnedTrafficTests(unittest.TestCase):
    def setUp(self):
        self.fixture=owned_fixtures.ExternalPaymentRelayTests('test_normal_adapter_close_does_not_stop_owned_light')
        self.addCleanup(self.fixture.doCleanups);self.fixture.setUp()
        fixture=self.fixture;self.process=TrafficPipeProcess(fixture.case);fixture.process=self.process
        fixture.transport.process=self.process;fixture.node._node={'process':self.process}
        fixture.transport._traffic_schema=transport.TRAFFIC_SCHEMA

    def start(self):return self.fixture.start_relay()
    def observe(self,relay):return relay.traffic_observation(deadline=self.fixture.context.deadline)

    def test_owned_sample_uses_same_fences_without_remote_rpc_or_pacing_changes(self):
        fixture=self.fixture;relay=self.start();pipe=fixture.transport
        pipe._counter=41;pipe._last_request=time.monotonic()+100;pipe._backoff=2;pipe.last_contact=123
        before=(pipe._counter,pipe._last_request,pipe._backoff,pipe.last_contact)
        started=time.monotonic();self.assertEqual(self.observe(relay),payload())
        self.assertLess(time.monotonic()-started,.5)
        self.assertEqual(before,(pipe._counter,pipe._last_request,pipe._backoff,pipe.last_contact))
        self.assertEqual(self.process.requests,[]);self.assertEqual(self.process.kills,0)
        self.assertEqual(self.process.local_frames,[{'schema':transport.SCHEMA,'event':'LOCAL_TRAFFIC',
            'genesis_hash':fixture.case.pin['genesis_hash'],'id':0}])

    def test_private_stats_are_not_added_to_allowed_remote_methods(self):
        relay=self.start()
        for method in ('LOCAL_TRAFFIC','TRAFFIC','traffic_observation'):
            with self.assertRaisesRegex(ValueError,'RELAY_METHOD'):
                relay._request({'method':method},self.fixture.context.deadline)
        self.assertEqual(self.process.requests,[]);self.assertEqual(self.process.local_frames,[])

    def test_unsupported_capability_fails_before_handoff_and_leaves_pipe_usable(self):
        fixture=self.fixture;relay=self.start()
        for capability in (None,'gg.protocol.transport-traffic.future'):
            fixture.transport._traffic_schema=capability
            with self.assertRaisesRegex(ValueError,'TRAFFIC_UNAVAILABLE'):self.observe(relay)
        self.assertEqual(self.process.local_frames,[]);self.assertFalse(fixture.transport._closed)
        relay._request({'method':'state'},fixture.context.deadline)
        self.assertEqual(self.process.ids,[1])

    def test_remote_calls_before_and_after_stats_keep_ids_and_backoff_semantics(self):
        fixture=self.fixture;relay=self.start()
        self.process.response_error='GG_PROTOCOL_RELAY_LIMIT'
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_RELAY_LIMIT'):
            relay._request({'method':'state'},fixture.context.deadline)
        saved=(fixture.transport._counter,fixture.transport._last_request,fixture.transport.last_contact,fixture.transport._backoff)
        self.observe(relay)
        self.assertEqual(saved,(fixture.transport._counter,fixture.transport._last_request,fixture.transport.last_contact,fixture.transport._backoff))
        self.process.response_error=None;relay._request({'method':'state'},fixture.context.deadline)
        self.assertEqual(self.process.ids,[1,2]);self.assertEqual(fixture.transport._backoff,0)
        self.assertFalse(fixture.transport._closed)

    def test_changed_deadline_cancel_or_expiry_never_writes_stats(self):
        fixture=self.fixture;relay=self.start()
        with self.assertRaisesRegex(ValueError,'DEADLINE_CHANGED'):
            relay.traffic_observation(deadline=fixture.context.deadline-.01)
        fixture.case.book.cancellation.set()
        with self.assertRaisesRegex(ValueError,'STOPPED|CANCELLED'):self.observe(relay)
        self.assertEqual(self.process.local_frames,[]);self.assertEqual(fixture.transport._counter,0)

    def test_expired_scope_never_writes_stats(self):
        fixture=self.fixture;relay=self.start();fixture.context._deadline=relay._deadline=time.monotonic()-1
        with self.assertRaisesRegex(ValueError,'STOPPED|DEADLINE'):self.observe(relay)
        self.assertEqual(self.process.local_frames,[]);self.assertEqual(self.process.kills,0)

    def test_changed_node_transport_process_owner_or_profile_never_writes_stats(self):
        fixture=self.fixture;relay=self.start()
        for target,name,value in ((fixture.node,'_node',{}),(fixture.node,'_transport',object()),
                (fixture.transport,'process',framing.FakeProcess()),(fixture.context,'_owner_ref',object()),
                (fixture.context,'_profile_ref',object())):
            old=getattr(target,name);setattr(target,name,value)
            try:
                with self.subTest(name=name),self.assertRaisesRegex(ValueError,'EPOCH_CHANGED'):
                    self.observe(relay)
            finally:setattr(target,name,old)
        self.assertEqual(self.process.local_frames,[]);self.assertEqual(self.process.kills,0)

    def test_pre_handoff_cancellation_reserves_no_counter_and_does_not_poison(self):
        fixture=self.fixture;relay=self.start();original=relay._lock
        def cancel_at_commit(lock,deadline):
            if lock is relay._state:fixture.case.book.cancellation.set()
            return original(lock,deadline)
        relay._lock=cancel_at_commit
        with self.assertRaisesRegex(ValueError,'STOPPED|CANCELLED'):self.observe(relay)
        self.assertEqual(self.process.local_frames,[]);self.assertEqual(fixture.transport._counter,0)
        self.assertFalse(fixture.transport._closed);self.assertEqual(self.process.kills,0)

    def test_invalid_local_payload_poisons_captured_transport_before_release(self):
        fixture=self.fixture;relay=self.start();self.process.local_payload=payload(sent_bytes='01')
        with self.assertRaisesRegex(ValueError,'RELAY_RESPONSE'):self.observe(relay)
        self.assertTrue(fixture.transport._closed);self.assertTrue(relay._stop.is_set())
        before=len(self.process.local_frames)
        with self.assertRaisesRegex(ValueError,'STOPPED'):self.observe(relay)
        self.assertEqual(len(self.process.local_frames),before)

    def test_mismatched_local_reply_is_never_accepted_as_remote_response(self):
        fixture=self.fixture;relay=self.start();self.process.local_changes={'event':'RESPONSE','id':1}
        with self.assertRaisesRegex(ValueError,'RELAY_RESPONSE'):self.observe(relay)
        self.assertTrue(fixture.transport._closed);self.assertEqual(fixture.transport._counter,0)

    def test_partial_local_write_poisons(self):
        fixture=self.fixture;relay=self.start();self.process.partial_stats=True
        with self.assertRaisesRegex(ValueError,'DISCONNECTED'):self.observe(relay)
        self.assertTrue(fixture.transport._closed);self.assertEqual(self.process.requests,[])

    def test_uncertain_local_frame_uses_existing_poison_fence(self):
        fixture=self.fixture;relay=self.start();self.process.local_raw=struct.pack('>I',transport.MAX_FRAME+1)+b'PUBLIC'
        with self.assertRaisesRegex(ValueError,'FRAME_LIMIT'):self.observe(relay)
        self.assertTrue(fixture.transport._closed);self.assertEqual(fixture.transport._counter,0)

    def test_cancelled_local_read_kills_only_captured_inflight_process(self):
        fixture=self.fixture;relay=self.start();self.process.block_stats=True;errors=[]
        worker=fixture.thread_call(lambda:self.observe(relay),errors)
        try:
            self.assertTrue(self.process.entered.wait(1));self.assertTrue(self.process.reading.wait(1))
            fixture.case.book.cancellation.set();worker.join(1)
            self.assertFalse(worker.is_alive());self.assertTrue(errors)
            self.assertTrue(fixture.transport._closed);self.assertEqual(self.process.kills,1)
            self.assertEqual(fixture.transport._counter,0);self.assertEqual(self.process.requests,[])
        finally:relay.request_stop();worker.join(1)

    def test_local_read_obeys_existing_absolute_deadline(self):
        fixture=self.fixture;fixture.context._deadline=time.monotonic()+.15
        relay=self.start();self.process.block_stats=True;started=time.monotonic()
        with self.assertRaises(ValueError):self.observe(relay)
        self.assertLess(time.monotonic()-started,1);self.assertEqual(self.process.kills,1)
        self.assertTrue(fixture.transport._closed);self.assertEqual(fixture.transport._counter,0)


class RuntimeTrafficTests(unittest.TestCase):
    def runtime(self,observe):
        from backend.gg_protocol_runtime import ProtocolRuntime,LightProtocolNode
        node=object.__new__(LightProtocolNode);node._node=object();checks=[]
        node._transport=SimpleNamespace(process=object(),traffic_observation=observe)
        node.process_ready=lambda:True;node._check_start=lambda:checks.append(True)
        node.verification=lambda:(_ for _ in ()).throw(AssertionError('stats must not open an SDK proof scope'))
        legacy=[];runtime=SimpleNamespace(node=node,_control=threading.RLock(),accounts={},
            _mark_legacy_verification=lambda:legacy.append(True))
        runtime._node=lambda:ProtocolRuntime._node(runtime)
        runtime._dispatch=lambda command,args:ProtocolRuntime._dispatch(runtime,command,args)
        return ProtocolRuntime,runtime,node,checks,legacy

    def test_runtime_dispatch_samples_only_existing_light_without_proof_or_auxiliary_client(self):
        calls=[];kind,runtime,node,checks,legacy=self.runtime(lambda:calls.append(True) or payload())
        self.assertEqual(kind.dispatch(runtime,'protocol.traffic_status',{}),payload())
        self.assertEqual(calls,[True]);self.assertEqual(checks,[True,True]);self.assertEqual(legacy,[])
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_COMMAND'):
            kind.dispatch(runtime,'protocol.traffic_status',{'remote':True})
        runtime.node=SimpleNamespace(process_ready=lambda:True)
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_LIGHT_REQUIRED'):
            kind.dispatch(runtime,'protocol.traffic_status',{})
        runtime.node=None
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_NODE_REQUIRED'):
            kind.dispatch(runtime,'protocol.traffic_status',{})
        self.assertEqual(calls,[True])

    def test_runtime_rejects_sample_when_exact_node_epoch_transport_or_process_changed(self):
        for source in ('node','epoch','transport','process'):
            kind,runtime,node,checks,legacy=self.runtime(None);captured=node._transport
            def observe():
                if source=='node':runtime.node=object()
                elif source=='epoch':node._node=object()
                elif source=='transport':node._transport=SimpleNamespace(process=object())
                else:captured.process=object()
                return payload()
            captured.traffic_observation=observe
            with self.subTest(source=source),self.assertRaisesRegex(ValueError,'GG_PROTOCOL_TRAFFIC_SOURCE_CHANGED'):
                kind.dispatch(runtime,'protocol.traffic_status',{})
            self.assertEqual(checks,[True,True]);self.assertEqual(legacy,[])


if __name__=='__main__':unittest.main()
