"""Android listener visibility never authorizes a foreign or changed child."""
import base64
from types import SimpleNamespace
import http.client
import threading
import time
import unittest
from unittest.mock import Mock,patch
import psutil
from backend import gg_consensus as node
from backend import gg_consensus_process as transport
from backend.gg_consensus_process import OwnedNativeRPC


class OwnedListenerTests(unittest.TestCase):
    def check(self,failure,*,platform='posix',same=True,alive=True,stamp=True,ready=True):
        process=Mock(pid=12345);process.poll.return_value=None if alive else 1
        owned={'process':process,'rpc_port':51001,'p2p_port':51002,'_ready':
               {'process':process if same else object()} if ready else None}
        probe=Mock();probe.net_connections.side_effect=failure
        binary=Mock();binary.stat.return_value=SimpleNamespace(st_size=100,st_mtime_ns=200)
        with patch.object(node,'_nodes',[owned]),patch.object(node.psutil,'Process',return_value=probe),\
             patch.object(node,'BINARY',binary),patch.object(node,'_binary_stamp',(100,200) if stamp else (100,201)),\
             patch.object(node,'os',SimpleNamespace(name=platform)):
            return node._owned(0),owned

    def test_denied_visibility_accepts_only_same_live_attested_unchanged_owned_child(self):
        for failure in (psutil.AccessDenied(12345),PermissionError()):
            result,row=self.check(failure)
            self.assertTrue(result);self.assertEqual(row['ownership_provider'],'OWNED_CHILD_READY_PIPE')
            for changes in ({'platform':'nt'},{'same':False},{'alive':False},{'stamp':False},{'ready':False}):
                with self.subTest(changes=changes):self.assertFalse(self.check(failure,**changes)[0])

    def test_process_disappearance_or_unrelated_io_never_uses_attestation(self):
        for failure in (psutil.NoSuchProcess(12345),OSError('unrelated failure'),psutil.ZombieProcess(12345)):
            self.assertFalse(self.check(failure)[0])

    def test_normal_kernel_listener_mismatch_never_uses_attestation(self):
        process=Mock(pid=12345);process.poll.return_value=None
        row={'process':process,'rpc_port':51001,'p2p_port':51002,'_ready':{'process':process}}
        for listeners in ([],[SimpleNamespace(status=psutil.CONN_LISTEN,laddr=SimpleNamespace(ip='0.0.0.0',port=51001))]):
            with patch.object(node,'_nodes',[row]),patch.object(node.psutil,'Process') as probe:
                probe.return_value.net_connections.return_value=listeners
                self.assertFalse(node._owned(0))


class OwnedRPCStopRaceTests(unittest.TestCase):
    """Controlled thread interleavings; no listener, node or process is started."""
    def controller(self):
        class Controller(OwnedNativeRPC):
            def __init__(self):
                self._closed=False;self.profile=SimpleNamespace(_closed=False,_failed=False)
                self._node={'process':object()}
                self._stop=threading.Event();self._connection=None;self.rpc_port=45123
                self._unchanged=Mock();self._owned=Mock(return_value=True)
            def _owner_stopped(self):return self._stop.is_set()
            def _process_owner(self):return self.profile
            def request_stop(self):self._stop.set();self._drop_connection()
        return Controller()

    def interleave(self,phase,*,replacement=False):
        entered=threading.Event();release=threading.Event();controller=self.controller();outcomes=[]
        class Connection:
            sock=None
            def __init__(self):self.closed=False;self.requests=0;self.responses=0
            @property
            def timeout(self):return 3
            @timeout.setter
            def timeout(self,value):
                if phase=='prepare':
                    entered.set()
                    if not release.wait(2):raise TimeoutError('PUBLIC test preparation barrier')
            def request(self,*args,**kwargs):
                self.requests+=1
                if phase=='request':
                    entered.set()
                    if not release.wait(2):raise TimeoutError('PUBLIC test request barrier')
                    if self.closed:raise AttributeError('PUBLIC simulated HTTP socket closed during request')
            def getresponse(self):self.responses+=1;raise AssertionError('cancelled request obtained response')
            def close(self):self.closed=True
        connection=Connection();controller._connection=connection
        controller._connection_completed=(connection,controller.profile,controller._node,controller.rpc_port,time.monotonic())
        def observer():
            try:controller._rpc('status');outcomes.append('unexpected success')
            except (ValueError,OSError,http.client.HTTPException) as error:outcomes.append((type(error),str(error)))
            except BaseException as error:outcomes.append(('unexpected exception',type(error).__name__))
        thread=threading.Thread(target=observer,name='PUBLIC controlled RPC observer');thread.start()
        newer=None
        try:
            self.assertTrue(entered.wait(1))
            before=time.monotonic();controller.request_stop();self.assertLess(time.monotonic()-before,.5)
            self.assertTrue(connection.closed)
            if replacement:
                newer=Connection();controller._connection=newer;controller._stop.clear()
                controller._connection_completed=(newer,controller.profile,controller._node,controller.rpc_port,time.monotonic())
                newer_completed=controller._connection_completed
        finally:release.set();thread.join(2)
        self.assertFalse(thread.is_alive());self.assertEqual(outcomes,[(ValueError,'GG_NATIVE_OWNER_STOPPED')])
        self.assertEqual(connection.requests,0 if phase=='prepare' else 1);self.assertEqual(connection.responses,0)
        controller._unchanged.assert_called_once();controller._owned.assert_called_once()
        if replacement:
            self.assertIs(controller._connection,newer);self.assertFalse(newer.closed)
            self.assertIs(controller._connection_completed,newer_completed);controller._drop_connection()
        else:self.assertIsNone(controller._connection)

    def test_stop_drops_work_connection_during_request_preparation_without_dead_observer(self):self.interleave('prepare')

    def test_stop_interrupts_http_internal_close_race_with_sanitized_owner_boundary(self):self.interleave('request')

    def test_interrupted_old_request_never_closes_a_replacement_connection(self):self.interleave('request',replacement=True)

    def test_listener_ownership_is_still_required_before_work_connection(self):
        controller=self.controller();controller._owned.return_value=False
        with patch('backend.gg_consensus_process.http.client.HTTPConnection',side_effect=AssertionError('foreign listener used')):
            with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_LISTENER_NOT_OWNED'):controller._rpc('status')

    def connection(self,*,will_close=False):
        connection=Mock(sock=None)
        connection.getresponse.return_value=SimpleNamespace(status=200,will_close=will_close,
            read=Mock(return_value=b'{"result":{"ok":true}}'))
        return connection

    def test_only_a_recent_complete_response_reuses_the_same_owned_connection(self):
        controller=self.controller();connection=self.connection();controller._connection=connection
        controller._connection_completed=(connection,controller.profile,controller._node,controller.rpc_port,8.0)
        with patch.object(transport.time,'monotonic',return_value=10.0),\
                patch.object(transport.http.client,'HTTPConnection') as factory:
            self.assertEqual(controller._rpc('status'),{'ok':True})
        factory.assert_not_called();connection.close.assert_not_called();connection.request.assert_called_once()
        self.assertEqual(controller._connection_completed,(connection,controller.profile,controller._node,controller.rpc_port,10.0))

    def test_read_reuses_exact_open_socket_but_broadcast_checks_current_owner(self):
        controller=self.controller();process=Mock();process.poll.return_value=None
        controller._node['process']=process
        connection=self.connection();connection.sock=Mock()
        with patch.object(transport.http.client,'HTTPConnection',return_value=connection) as factory:
            self.assertEqual(controller._rpc('status'),{'ok':True})
            self.assertEqual(controller._rpc('commit',{'height':'1'}),{'ok':True})
            controller._owned.assert_called_once()
            factory.assert_called_once()
            self.assertEqual(connection.auto_open,0)
            controller._owned.return_value=False
            with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_LISTENER_NOT_OWNED'):
                controller._rpc('broadcast_tx_sync',b'PUBLIC exact package')
        self.assertEqual(connection.request.call_count,2)
        self.assertEqual(controller._owned.call_count,2)

    def test_broadcast_posts_the_exact_canonical_envelope_once(self):
        for raw in (b'\x00',b'\xff\xff',b'\x00\x80\xff',bytes(range(256))):
            with self.subTest(size=len(raw)):
                controller=self.controller();connection=self.connection()
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
                    self.assertEqual(controller._rpc('broadcast_tx_sync',raw),{'ok':True})
                expected=node._pack({'jsonrpc':'2.0','id':1,'method':'broadcast_tx_sync',
                    'params':{'tx':base64.b64encode(raw).decode('ascii')}})
                controller._owned.assert_called_once()
                connection.request.assert_called_once_with('POST','/',body=expected,
                    headers={'Content-Type':'application/json'})
                connection.getresponse.assert_called_once()

    def test_owner_stop_during_broadcast_encoding_prevents_post(self):
        controller=self.controller();connection=self.connection()
        encode=base64.b64encode

        def encode_and_stop(raw):
            controller.request_stop()
            return encode(raw)

        with patch.object(transport.http.client,'HTTPConnection',return_value=connection), \
                patch.object(transport.base64,'b64encode',side_effect=encode_and_stop):
            with self.assertRaisesRegex(ValueError,'GG_NATIVE_OWNER_STOPPED'):
                controller._rpc('broadcast_tx_sync',b'PUBLIC exact batch')
        controller._owned.assert_called_once()
        connection.request.assert_not_called()
        connection.getresponse.assert_not_called()
        self.assertIsNone(controller._connection)

    def test_broadcast_checks_the_work_window_after_encoding_and_connect(self):
        for expired in (False,True):
            with self.subTest(expired=expired):
                controller=self.controller();process=Mock();process.poll.return_value=None
                controller._node['process']=process
                connection=self.connection();stages=[];encode=base64.b64encode
                def encode_batch(raw):
                    stages.append('encode');return encode(raw)
                def connect():
                    stages.append('connect');connection.sock=Mock()
                def check():
                    stages.append('check');self.assertEqual(connection.auto_open,0)
                    if expired:raise ValueError('GG_PROTOCOL_BROADCAST_WINDOW_EXPIRED_AFTER_CLAIM')
                connection.connect.side_effect=connect
                connection.request.side_effect=lambda *args,**kwargs:stages.append('post')
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection), \
                        patch.object(transport.base64,'b64encode',side_effect=encode_batch):
                    if expired:
                        with self.assertRaisesRegex(ValueError,'WINDOW_EXPIRED_AFTER_CLAIM'):
                            controller._rpc('broadcast_tx_sync',b'PUBLIC exact package',before_post=check)
                    else:
                        self.assertEqual(controller._rpc('broadcast_tx_sync',b'PUBLIC exact package',before_post=check),{'ok':True})
                self.assertEqual(stages,['encode','connect','check']+([] if expired else ['post']))
                self.assertEqual(connection.request.call_count,0 if expired else 1)
                if expired:connection.close.assert_called_once()

    def test_closed_or_replaced_socket_cannot_reuse_the_previous_owner_check(self):
        for replacement in (None,Mock()):
            with self.subTest(replacement=replacement is not None):
                controller=self.controller();process=Mock();process.poll.return_value=None
                controller._node['process']=process
                connection=self.connection();connection.sock=Mock()
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
                    controller._rpc('status')
                connection.sock=replacement;controller._owned.return_value=False
                with patch.object(transport.http.client,'HTTPConnection') as factory:
                    with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_LISTENER_NOT_OWNED'):
                        controller._rpc('abci_query')
                self.assertIsNone(controller._connection)
                connection.request.assert_called_once();factory.assert_not_called()

    def test_exact_socket_from_an_exited_owned_child_cannot_send_a_read(self):
        controller=self.controller();process=Mock();process.poll.return_value=None
        controller._node['process']=process
        connection=self.connection();connection.sock=Mock()
        with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
            controller._rpc('status')
            process.poll.return_value=0
            with self.assertRaisesRegex(ValueError,'GG_NATIVE_OWNER_STOPPED'):
                controller._rpc('commit')
        connection.request.assert_called_once()
        self.assertIsNone(controller._connection)

    def test_stale_untracked_or_changed_connection_is_retired_before_the_original_request(self):
        for kind in ('expired','untracked','future','wrong_connection','wrong_owner','wrong_epoch','wrong_port','nonfinite'):
            with self.subTest(kind=kind):
                controller=self.controller();old=self.connection();fresh=self.connection();controller._connection=old
                completed=[old,controller.profile,controller._node,controller.rpc_port,8.0]
                if kind=='expired':completed[4]=7.0
                if kind=='future':completed[4]=11.0
                if kind=='wrong_connection':completed[0]=object()
                if kind=='wrong_owner':completed[1]=object()
                if kind=='wrong_epoch':completed[2]=object()
                if kind=='wrong_port':completed[3]+=1
                if kind=='nonfinite':completed[4]=float('nan')
                controller._connection_completed=None if kind=='untracked' else tuple(completed)
                with patch.object(transport.time,'monotonic',return_value=10.0),\
                        patch.object(transport.http.client,'HTTPConnection',return_value=fresh) as factory:
                    self.assertEqual(controller._rpc('status'),{'ok':True})
                old.close.assert_called_once();old.request.assert_not_called()
                factory.assert_called_once_with('127.0.0.1',controller.rpc_port,timeout=3)
                fresh.request.assert_called_once_with('GET','/status')
                self.assertIs(controller._connection,fresh)
                self.assertEqual(controller._connection_completed,(fresh,controller.profile,controller._node,controller.rpc_port,10.0))

    def test_transport_failure_after_get_or_post_never_replays_the_request(self):
        for method in ('status','broadcast_tx_sync'):
            with self.subTest(method=method):
                controller=self.controller();connection=self.connection()
                connection.getresponse.side_effect=ConnectionAbortedError(10053,'PUBLIC synthetic response loss')
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection) as factory:
                    with self.assertRaises(ConnectionAbortedError):
                        controller._rpc(method,b'PUBLIC exact batch' if method=='broadcast_tx_sync' else None)
                factory.assert_called_once();connection.request.assert_called_once()
                connection.getresponse.assert_called_once();connection.close.assert_called_once()
                self.assertIsNone(controller._connection);self.assertIsNone(controller._connection_completed)

    def test_certificate_get_timeout_is_distinct_from_broadcast_timeout(self):
        for method in ('status','abci_query','commit','broadcast_tx_sync'):
            with self.subTest(method=method):
                controller=self.controller();connection=self.connection()
                controller._node['process']=SimpleNamespace(poll=lambda:None)
                connection.getresponse.side_effect=TimeoutError('PUBLIC read timeout')
                sending=method=='broadcast_tx_sync'
                expected=TimeoutError if sending else transport.OwnedCertificateReadTimeout
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
                    with self.assertRaises(expected) as failure:
                        controller._rpc(method,b'PUBLIC exact batch' if sending else None)
                self.assertIs(type(failure.exception),expected)
                connection.request.assert_called_once()
                connection.close.assert_called_once()
                self.assertIsNone(controller._connection)

    def test_timed_out_certificate_read_cannot_wait_on_a_replaced_native_run(self):
        controller=self.controller();connection=self.connection()
        def replace_and_timeout():
            controller._node={'process':None}
            raise TimeoutError('PUBLIC old read expired')
        connection.getresponse.side_effect=replace_and_timeout
        with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
            with self.assertRaisesRegex(ValueError,'GG_NATIVE_OWNER_STOPPED'):
                controller._rpc('status')
        connection.request.assert_called_once()
        connection.close.assert_called_once()

    def test_invalid_or_closing_response_never_leaves_a_reusable_completion(self):
        for invalid in (False,True):
            with self.subTest(invalid=invalid):
                controller=self.controller();connection=self.connection(will_close=not invalid)
                if invalid:connection.getresponse.return_value.read.return_value=b'{"error":{}}'
                with patch.object(transport.http.client,'HTTPConnection',return_value=connection):
                    if invalid:
                        with self.assertRaisesRegex(ValueError,'GG_VALIDATOR_RPC_UNAVAILABLE'):controller._rpc('status')
                    else:self.assertEqual(controller._rpc('status'),{'ok':True})
                self.assertIsNone(controller._connection);self.assertIsNone(controller._connection_completed)

    def test_dropping_an_old_connection_preserves_replacement_completion(self):
        controller=self.controller();old=self.connection();newer=self.connection();controller._connection=newer
        completed=(newer,controller.profile,controller._node,controller.rpc_port,8.0)
        controller._connection_completed=completed;controller._drop_connection(old)
        old.close.assert_called_once();newer.close.assert_not_called()
        self.assertIs(controller._connection,newer);self.assertIs(controller._connection_completed,completed)


if __name__=='__main__':unittest.main()
