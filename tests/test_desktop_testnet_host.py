"""Desktop host routing: explicit transport seams, no profiles or actors."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.gg_desktop_testnet_host import RoutedHostService
from backend import gg_local_testnet as control
from backend.gg_local_testnet_worker import LocalTestnetEngine
from backend.test_artifact_budget import ArtifactBudget


class Ordinary:
    def __init__(self,active=False):self.active=active;self.calls=[]
    def dispatch(self,command,args):
        self.calls.append((command,deepcopy(args)))
        if command=='protocol.status':return {'protocol_network':{'active':self.active}}
        return {'state':'ORDINARY'}


def managed(epoch='held-epoch'):
    return {'helper_alive':True,'genesis_hash':'a'*64,'managed_host':{
        'managed_local_testnet':True,'index':2,'source':{'epoch':epoch},
        'snapshot':{'genesis_hash':'a'*64,'node_ready':True,'connection_state':'CONNECTED',
            'protocol_network':{'active':True,'node_role':'VALIDATOR',
                'managed_local_testnet':True,'connection_generation':42}}}}


class DesktopTestnetHostTests(unittest.TestCase):
    def test_owned_ordinary_node_wins_and_never_uses_helper(self):
        ordinary=Ordinary(True);service=RoutedHostService(ordinary)
        with patch('backend.gg_desktop_testnet_host.testnet.status',side_effect=AssertionError('helper must not be consulted')):
            self.assertEqual(service.dispatch('protocol.host_clients',{}),{'state':'ORDINARY'})
        self.assertEqual(ordinary.calls[-1],('protocol.host_clients',{}))

    def test_helper_pairs_via_exact_once_only_queue_result(self):
        ordinary=Ordinary();service=RoutedHostService(ordinary);state=managed()
        with patch('backend.gg_desktop_testnet_host.testnet.status',return_value=state), \
                patch('backend.gg_desktop_testnet_host.testnet.client_host',return_value={'command_id':'one-command'}) as submit, \
                patch('backend.gg_desktop_testnet_host.testnet.host_result',side_effect=[{'state':'PENDING'},{'state':'DONE','result':{'state':'PAIRED'}}]) as result, \
                patch('backend.gg_desktop_testnet_host.time.sleep'):
            self.assertTrue(service.dispatch('protocol.status',{})['protocol_network']['managed_local_testnet'])
            self.assertEqual(service.dispatch('protocol.host_pair_confirm',{'review_id':'one-review'}),{'state':'PAIRED'})
        submit.assert_called_once_with(2,'protocol.host_pair_confirm',{'review_id':'one-review'},state['managed_host']['source'])
        self.assertEqual(result.call_count,2)
        self.assertFalse(any(name.startswith('protocol.host_') for name,_ in ordinary.calls))

    def test_source_epoch_change_does_not_deliver_old_result_or_requeue(self):
        service=RoutedHostService(Ordinary())
        with patch('backend.gg_desktop_testnet_host.testnet.status',side_effect=[managed(),managed('replacement')]), \
                patch('backend.gg_desktop_testnet_host.testnet.client_host',return_value={'command_id':'one-command'}) as submit, \
                patch('backend.gg_desktop_testnet_host.testnet.host_result') as result:
            with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED'):
                service.dispatch('protocol.host_pair_confirm',{'review_id':'one-review'})
        self.assertEqual(submit.call_count,1);result.assert_not_called()

    def test_managed_host_cannot_route_payments_mining_or_node_start(self):
        ordinary=Ordinary();service=RoutedHostService(ordinary)
        with patch('backend.gg_desktop_testnet_host.testnet.status',return_value=managed()), \
                patch('backend.gg_desktop_testnet_host.testnet.client_host') as submit:
            for name in ('protocol.submit_account','protocol.mine_start','protocol.run','protocol.node_stop'):
                with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_HOST_ONLY'):service.dispatch(name,{})
        submit.assert_not_called()
        self.assertTrue(all(name=='protocol.status' for name,_ in ordinary.calls))

    def test_result_reader_selects_exact_sqlite_command_and_rejects_other_epoch(self):
        with tempfile.TemporaryDirectory(prefix='gg-host-result-') as outer:
            with ArtifactBudget(Path(outer)) as budget:
                root=budget.path
                source=dict(root=str(root),generation=0,owner_instance='1'*32,genesis_hash='a'*64,
                    topology_hash='b'*64,index=2,owner_profile='Owner',owner_key='c'*64,
                    native_profile='Validator',node_key='d'*64,source_epoch='2'*32)
                payload=control._host_parameters(2,'protocol.host_pair_confirm',{'review_id':'one-review'},source)
                db=control.connect(root)
                try:
                    for identifier,state in (('a'*32,'PAIRED'),('b'*32,'REMOVED')):
                        db.execute('INSERT INTO commands(id,action,payload,state,created,result) VALUES(?,?,?,?,?,?)',
                            (identifier,'CLIENT_HOST',json.dumps(payload),'DONE',1,json.dumps({'state':state})))
                finally:db.close()
                with patch('backend.gg_local_testnet._current_host_source',return_value={}):
                    result=control.host_result('a'*32,source,root=root)
                    self.assertEqual(result['result']['state'],'PAIRED')
                    other={**source,'source_epoch':'3'*32}
                    with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED'):
                        control.host_result('a'*32,other,root=root)
                budget.check_budget()

    def test_worker_rejects_stale_target_before_delegating_any_host_effect(self):
        source=dict(root=str(Path.cwd()),generation=0,owner_instance='1'*32,genesis_hash='a'*64,
            topology_hash='b'*64,index=2,owner_profile='Owner',owner_key='c'*64,
            native_profile='Validator',node_key='d'*64,source_epoch='2'*32)
        runtime=SimpleNamespace(_control=threading.RLock(),dispatch=unittest.mock.Mock())
        engine=LocalTestnetEngine.__new__(LocalTestnetEngine)
        engine._probe_gate=threading.Lock();engine._client_running=False
        engine._client_runtime=lambda *args,**kwargs:runtime
        engine._host_source=lambda *args:{**source,'source_epoch':'3'*32}
        with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED'):
            engine.client_host(2,'protocol.host_pair_confirm',{'review_id':'one-review'},source)
        runtime.dispatch.assert_not_called()
        self.assertFalse(engine._client_running);self.assertFalse(engine._probe_gate.locked())
