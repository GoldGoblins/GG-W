"""Historical native presentation, never live-network/payment evidence.

Real bounded files and Publisher/Reader exercise the data lifecycle. Synthetic
certified rows below do not replace SDK/native acceptance of actual payments.
"""
from copy import deepcopy
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from backend import gg_local_testnet as testnet
from backend import local_node_observation as observation
from backend.test_artifact_budget import ArtifactBudget
from tests.test_protocol_observation_sources import body, digest


class LocalTestnetVisualHistory(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-native-visual-history-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / 'owned'
        self.root.mkdir()
        self.observations = self.budget.path / 'observations'
        self.topology = {'schema':'gg.local-testnet.topology.v1','environment':'TESTNET',
                         'genesis_hash':digest('same-genesis'),'chain_id':'presentation-shared-chain'}
        testnet.atomic_json(self.root/'workspace.json',
            {'schema':'gg.local-testnet.workspace.v1','environment':'TESTNET','host':'127.0.0.1'})
        testnet.atomic_json(self.root/'topology.json', self.topology)
        encoded = json.dumps(self.topology,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
        self.value = body('NodeC',61)
        self.value.update(certificate_height=400,state_root=digest('certified-state'),
            node_ready=True,consensus_signing=True,connection_state='CONNECTED',network_contact_at=time.time(),
            certified_transactions='61',live={'enabled':True,'state':'RUNNING'},
            dag_production={'worker_active':True},dag_consensus={'own_running':1,'profiles':[{'owned_native_process':True}]},
            native_observers={'own_connected':1,'own_running':1,'profiles':[
                {'owned_native_process':True,'local_state_read_from_owned_sdk':True,
                 'native_connection':{'state':'CONNECTED','connected':True,'stale':False}}]})
        self.value['protocol_network'].update(local_testnet={
            'schema':observation.TESTNET_VISUAL_SCHEMA,'topology_hash':hashlib.sha256(encoded).hexdigest(),
            'genesis_hash':self.value['genesis_hash'],'node_index':2,'validator_count':4,'physical_hosts':1},
            active=True,worker_active=True,proof_relay={'active':True,'accounts_enabled':True,'peers':[{'label':'peer'}]},
            own_journals={'irrelevant':'live-journal'},account_transfers={'irrelevant':'live-transfer'})
        self.value['lan'].update(state='RUNNING',connection_state='CONNECTED',authenticated_peers=[{'label':'peer'}],
            participation={'consensus_validator':True,'producer':True})
        self.value['block_graph'] = {'schema':'gg.block-graph.v1','topology':'SDK_CERTIFIED_DAG_SUMMARY_WINDOW',
            'stale':False,'blocks':[{'hash':digest('payment-core'),'canonical_index':'61','transaction_count':'1',
                'applied':'1','sdk_admission_verified':True,'canonical_membership_verified':True,
                'payload_authenticated':False,'signature_verified':False}], 'edges':[],
            'metrics':{'bps':1.0,'tps':1.0,'proposal_bps':2.0,'tx_validation_rate':3.0}}
        self.value['dag_proofs'] = {'state':'CERTIFIED','canonical_finality':True,'proven_blocks':[{'duplicate':'summary'}]}
        self.value['events'] = [{'kind':'PAYMENT_APPLIED','message':'verified historical presentation'}]
        self.reader = observation.Reader(self.observations,testnet_root=self.root)
        self.now = time.monotonic()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(observation.time,'monotonic',side_effect=lambda:self.now))
        self.publishers = []
        self.addCleanup(lambda:[publisher.close() for publisher in self.publishers])

    def retain(self, value=None):
        observation.retain_testnet_visualization(self.root,self.value if value is None else value)
        self.now += .3

    def publish(self, value=None):
        publisher = observation.Publisher(self.observations)
        publisher.publish(self.value if value is None else value)
        self.publishers.append(publisher)
        self.now += .3
        return publisher

    def refresh(self):
        self.now += .3
        return self.reader.view()

    def test_retained_graph_survives_without_process_and_never_queries_or_starts(self):
        self.retain()
        with patch.object(observation,'_process_started',side_effect=AssertionError('no owner to revive')), \
                patch.object(testnet,'command') as commands,patch.object(testnet,'status') as status:
            view = self.reader.view()
        commands.assert_not_called();status.assert_not_called()
        native = view['parallel_dag']
        self.assertEqual(view['local_node_sources']['state'],'SELECTED')
        self.assertTrue(view['local_node_sources']['automatic_testnet'])
        self.assertEqual(native['certified_transactions'],'61')
        self.assertEqual(native['block_graph']['blocks'],self.value['block_graph']['blocks'])
        self.assertEqual(native['block_graph']['edges'],[])
        self.assertEqual(native['events'],self.value['events'])
        self.assertTrue(native['observation']['read_only'])
        self.assertTrue(native['observation']['historical'])
        self.assertTrue(native['observation']['stale'])
        self.assertEqual(native['state'],'STOPPED')
        self.assertFalse(native['node_ready']);self.assertFalse(native['consensus_signing'])

    def test_historical_age_zero_cannot_claim_rates_workers_contact_or_voting(self):
        self.retain()
        value = self.reader.snapshot()
        self.assertEqual(value['connection_state'],'STALE')
        self.assertIsNone(value['network_contact_at'])
        self.assertFalse(value['lan']['participation']['consensus_validator'])
        self.assertFalse(value['lan']['participation']['producer'])
        self.assertEqual(value['lan']['authenticated_peers'],[])
        self.assertFalse(value['protocol_network']['active'])
        self.assertFalse(value['protocol_network']['worker_active'])
        self.assertFalse(value['protocol_network']['proof_relay']['active'])
        self.assertFalse(value['protocol_network']['proof_relay']['accounts_enabled'])
        self.assertFalse(value['dag_production']['worker_active'])
        self.assertFalse(value['live']['enabled']);self.assertEqual(value['live']['state'],'STOPPED')
        self.assertTrue(all(rate is None for rate in value['block_graph']['metrics'].values()))
        self.assertIsNone(value['dag_consensus']['own_running'])
        self.assertIsNone(value['dag_consensus']['profiles'][0]['owned_native_process'])
        self.assertEqual(value['native_observers']['own_connected'],0)
        self.assertFalse(value['native_observers']['profiles'][0]['native_connection']['connected'])
        self.assertEqual(value['certificate_height'],400)
        self.assertEqual(value['state_root'],self.value['state_root'])

    def test_fresh_node_supersedes_its_history_then_returns_to_stopped_history(self):
        self.retain()
        historical_handle = self.reader.view()['local_node_sources']['selected_handle']
        publisher = self.publish()
        live = self.refresh()
        self.assertFalse(live['parallel_dag']['observation']['historical'])
        self.assertFalse(live['parallel_dag']['observation']['stale'])
        self.assertNotEqual(live['local_node_sources']['selected_handle'],historical_handle)
        self.assertEqual(live['parallel_dag']['certified_transactions'],'61')
        publisher.close()
        stopped = self.refresh()
        self.assertEqual(stopped['local_node_sources']['selected_handle'],historical_handle)
        self.assertTrue(stopped['parallel_dag']['observation']['historical'])

    def test_explicit_source_loss_cannot_fall_back_to_same_genesis_history(self):
        self.retain();publisher = self.publish()
        view = self.reader.view()
        selected = view['local_node_sources']['selected_handle']
        self.reader.select_source(selected)
        publisher.close()
        lost = self.refresh()
        self.assertIsNone(lost['parallel_dag'])
        self.assertEqual(lost['local_node_sources']['state'],'UNAVAILABLE')
        self.assertEqual(lost['local_node_sources']['selected_handle'],selected)

    def test_custom_reader_never_reads_user_history_unless_explicitly_bound(self):
        self.retain()
        isolated = observation.Reader(self.observations)
        self.assertIsNone(isolated.snapshot())

    def test_retained_history_cannot_bypass_live_source_budget_or_unreadable_root(self):
        self.retain()
        for index in range(observation.MAX_SOURCES+1):
            value = body('Unrelated'+str(index),index)
            self.publish(value)
        overflow = self.refresh()
        self.assertIsNone(overflow['parallel_dag'])
        self.assertEqual(overflow['local_node_sources']['sources'],[])
        for publisher in self.publishers:
            publisher.close()
        with patch.object(observation.os,'scandir',side_effect=PermissionError('fixture')):
            self.assertIsNone(self.refresh()['parallel_dag'])

    def test_history_without_matching_workspace_topology_or_genesis_is_excluded(self):
        self.retain()
        original = testnet.read_json(self.root/observation.TESTNET_HISTORY_NAME,observation.MAX_BYTES)
        mutations = [lambda packet:packet['body']['protocol_network']['local_testnet'].update(topology_hash='f'*64),
                     lambda packet:packet['body'].update(genesis_hash='a'*64),
                     lambda packet:packet.update(saved_at=time.time()+30),
                     lambda packet:packet['body'].update(password='never-display')]
        for mutate in mutations:
            changed = deepcopy(original);mutate(changed)
            # Deliberately malformed on-disk input bypasses the production
            # writer's own private-field rejection to exercise the reader.
            (self.root/observation.TESTNET_HISTORY_NAME).write_text(json.dumps(changed),encoding='utf-8')
            view = self.refresh()
            self.assertIsNone(view['parallel_dag'])
            self.assertNotIn('never-display',json.dumps(view))
        testnet.atomic_json(self.root/observation.TESTNET_HISTORY_NAME,original)
        topology = dict(self.topology,genesis_hash='b'*64)
        testnet.atomic_json(self.root/'topology.json',topology)
        self.assertIsNone(self.refresh()['parallel_dag'])

    def test_retained_local_history_is_normalized_and_never_claims_current_audit(self):
        from backend import gg_local_history_status as history
        from tests.test_local_history_status import report
        valid = report();valid['genesis_hash'] = self.value['genesis_hash']
        local = history.observation(valid,self.value['genesis_hash'],'VALIDATOR',running=True,
                                    observed_at=time.time())
        for retained in (local,dict(local,extra='invalid'),
                         dict(local,report=dict(valid,genesis_hash='f'*64))):
            value = deepcopy(self.value);value['local_history'] = retained
            self.retain(value)
            normalized = self.refresh()['parallel_dag']['local_history']
            self.assertEqual(normalized['state'],'UNAVAILABLE')
            self.assertIsNone(normalized['report'])
            self.assertFalse(normalized['is_sdk_certificate'])
            self.assertFalse(normalized['is_peer_contact'])

    def test_cache_is_single_bounded_public_projection_with_table_but_no_live_journals(self):
        self.retain()
        packet = testnet.read_json(self.root/observation.TESTNET_HISTORY_NAME,observation.MAX_BYTES)
        self.assertEqual(packet['body']['dag_proofs']['proven_blocks'],self.value['dag_proofs']['proven_blocks'])
        self.assertNotIn('own_journals',packet['body']['protocol_network'])
        self.assertNotIn('account_transfers',packet['body']['protocol_network'])
        self.assertEqual(packet['body']['block_graph'],self.value['block_graph'])
        oversized = deepcopy(self.value)
        oversized['events'] = [{'message':'x'*(observation.MAX_BYTES+1)}]
        with self.assertRaisesRegex(ValueError,'SIZE'):
            self.retain(oversized)
        private = deepcopy(self.value);private['protocol_network']['password']='never-retain'
        with self.assertRaisesRegex(ValueError,'PRIVATE_FIELD'):
            self.retain(private)
        self.assertEqual({path.name for path in self.root.iterdir()},
                         {'workspace.json','topology.json',observation.TESTNET_HISTORY_NAME})


if __name__ == '__main__':
    unittest.main()
