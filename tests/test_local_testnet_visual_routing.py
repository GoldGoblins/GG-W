"""Read-only service/fast-telemetry routing with public presentation fixtures.

Real same-user Publisher files exercise source identity and selection. Counts
and graph records here are synthetic presentation data, not payment evidence.
No runtime, signer, RPC or wallet is opened by these tests.
"""
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import local_node_observation as observation
from backend import network_telemetry, omni_service
from backend.test_artifact_budget import ArtifactBudget


def digest(label):
    return hashlib.sha256(label.encode()).hexdigest()


def native_body(label, payments):
    return {
        'state': 'RUNNING', 'mode': 'FINANCIAL_SDK_CERTIFIED_VIEW',
        'environment': 'TESTNET', 'chain_id': 'presentation-native-test',
        'network_id': digest('network'), 'genesis_hash': digest('genesis'),
        'node_key': digest(label), 'role': 'VALIDATOR',
        'certificate_height': 71, 'state_root': digest('state'),
        'certified_blocks': '92', 'certified_transactions': str(payments),
        'lan_setup': {'active': True},
        'lan': {'scope': 'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE', 'label': label,
                'connection_state': 'CONNECTED', 'authenticated_peers': []},
        'protocol_network': {'mode': 'LOCAL_ACCEPTANCE', 'node_role': 'VALIDATOR',
                             'source_profile': label, 'native_profile': label + 'Vote',
                             'account_sources': [{'profile': label + 'Account',
                                                  'address': digest(label + '-account')}]},
        'own_financial_accounts': [{'profile': label + 'Account',
                                    'address': digest(label + '-account'),
                                    'balance_atomic': '9999999999999999999', 'nonce': '60'}],
        'events': [{'kind': 'PAYMENT_APPLIED', 'message': 'presentation receipt'}],
        'block_graph': {'blocks': [{'hash': digest('real-block'), 'transactions': 1}],
                        'edges': [], 'stale': False},
    }


def owned_testnet_body(index, payments, *, topology='owned-topology'):
    value = native_body('Node' + chr(65 + index), payments)
    value['protocol_network']['local_testnet'] = {
        'schema': 'gg.local-testnet.visual-source.v1',
        'topology_hash': digest(topology), 'genesis_hash': value['genesis_hash'],
        'node_index': index, 'validator_count': 4, 'physical_hosts': 1,
    }
    return value


def passive_replica_body(label='SeparateFull', payments=999):
    value = native_body(label, payments)
    value.update(role='REPLICA', consensus_signing=False)
    value['protocol_network'].update(node_role='REPLICA', worker_active=False)
    return value


class LocalTestnetVisualRouting(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        scratch = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-testnet-routing-'))
        self.budget = self.stack.enter_context(ArtifactBudget(Path(scratch)))
        self.root = self.budget.path / 'observations'
        self.reader = observation.Reader(self.root)
        self.publishers = []
        self.stack.callback(lambda: [publisher.close() for publisher in self.publishers])
        self.now = time.monotonic()
        self.stack.enter_context(patch.object(observation.time, 'monotonic', side_effect=lambda: self.now))
        self.stack.enter_context(patch.object(observation, 'source_reader', return_value=self.reader))
        from backend import (omni_assets, omni_lab, network_profiles, omni_bots,
                             marketplace_protocols, omni_web, gg_testnet,
                             gg_consensus, gg_consensus_web, gg_parallel_dag,
                             lan_dag_runtime, omni_wallet, solana_transfers)
        self.demo = {'state': 'RUNNING', 'mode': 'LOCAL_PROPOSAL_DAG',
                     'transactions_validated': 0,
                     'block_graph': {'blocks': [{'hash': digest('demo-block')}], 'edges': []}}
        self.lan = {'state': 'RUNNING', 'mode': 'OWNED_LAN_FIXTURE',
                    'block_graph': {'blocks': [], 'edges': []}}
        for module in (omni_lab, network_profiles, omni_bots, marketplace_protocols,
                       omni_web, gg_testnet, gg_consensus_web, omni_wallet):
            self.stack.enter_context(patch.object(module, 'snapshot', return_value={}))
        self.stack.enter_context(patch.object(omni_assets, 'snapshot',
                                             return_value={'selected_asset': 'fixture'}))
        self.stack.enter_context(patch.object(omni_assets, 'preference', return_value=''))
        self.stack.enter_context(patch.object(gg_consensus, 'snapshot',
                                             return_value={'chain_id': 'fixture'}))
        self.stack.enter_context(patch.object(solana_transfers, 'snapshot', return_value={}))
        self.stack.enter_context(patch.object(solana_transfers, 'list_snapshot', return_value=[]))
        self.stack.enter_context(patch.object(omni_service, '_consensus_sample', None))
        self.stack.enter_context(patch.object(gg_parallel_dag, 'snapshot', return_value=self.demo))
        self.stack.enter_context(patch.object(lan_dag_runtime, 'snapshot', return_value=self.lan))
        self.manager = self.stack.enter_context(patch.object(lan_dag_runtime, 'active_manager', return_value=None))
        self.demo_revision = self.stack.enter_context(patch.object(gg_parallel_dag, 'telemetry_revision', return_value=('demo',)))
        self.start = self.stack.enter_context(patch.object(gg_parallel_dag, 'start'))
        self.live_start = self.stack.enter_context(patch.object(gg_parallel_dag, 'start_live'))

    def tearDown(self):
        self.start.assert_not_called()
        self.live_start.assert_not_called()
        self.budget.check_budget()

    def publish(self, value):
        publisher = observation.Publisher(self.root)
        publisher.publish(value)
        self.publishers.append(publisher)
        self.now += .3
        return publisher

    def both(self):
        slow = omni_service.snapshot()
        fast = network_telemetry.observe('DAG')
        self.assertEqual(slow['parallel_dag'], fast['parallel_dag'])
        self.assertEqual(slow['local_node_sources'], fast['local_node_sources'])
        return slow, fast

    def test_native_source_replaces_running_demo_in_both_read_lanes_without_control(self):
        self.publish(native_body('NodeC', 61))
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag']['certified_transactions'], '61')
        self.assertEqual(slow['parallel_dag']['block_graph']['blocks'][0]['hash'], digest('real-block'))
        self.assertEqual(slow['parallel_dag']['events'][0]['kind'], 'PAYMENT_APPLIED')
        self.assertEqual(slow['parallel_dag']['own_financial_accounts'][0]['nonce'], '60')
        self.assertIs(slow['parallel_dag'], slow['lan_dag'])
        self.assertTrue(fast['parallel_dag']['observation']['read_only'])
        self.assertNotIn('transactions_validated', fast['parallel_dag'])

    def test_unrelated_four_sources_require_choice_instead_of_summing_replicas(self):
        for index in range(4):
            self.publish(native_body('External' + str(index), 61))
        slow, fast = self.both()
        self.assertIsNone(slow['parallel_dag'])
        self.assertEqual(fast['local_node_sources']['state'], 'CHOICE_REQUIRED')
        self.assertEqual(len(fast['local_node_sources']['sources']), 4)

    def test_owned_four_validator_group_routes_one_actual_source_without_replica_sum(self):
        for index in range(4):
            self.publish(owned_testnet_body(index, 61 + index))
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag']['certified_transactions'], '63')
        self.assertEqual(fast['local_node_sources']['selected_source']['source_profile'], 'NodeC')
        self.assertTrue(fast['local_node_sources']['automatic_testnet'])
        self.assertEqual(fast['local_node_sources']['selection'], 'AUTOMATIC')
        self.assertTrue(fast['parallel_dag']['observation']['owned_testnet'])
        self.assertEqual(len(fast['local_node_sources']['sources']), 4)

    def test_owned_cohort_and_passive_full_replica_route_only_one_real_owned_view(self):
        for indices in ((0,1,2,3),(0,2),(1,)):
            with self.subTest(indices=indices):
                reader = observation.Reader(self.root / ('partial-' + ''.join(map(str,indices))))
                with patch.object(observation, 'source_reader', return_value=reader):
                    # The independent replica may appear before or after the
                    # helper. It never supplies the selected account/counters.
                    peer = observation.Publisher(reader.root)
                    self.publishers.append(peer)
                    if len(indices)!=4:
                        peer.publish(passive_replica_body());self.now += .3
                    for index in indices:
                        publisher = observation.Publisher(reader.root)
                        publisher.publish(owned_testnet_body(index,61+index))
                        self.publishers.append(publisher);self.now += .3
                    if len(indices)==4:
                        before,_ = self.both()
                        self.assertEqual(before['local_node_sources']['selected_source']['source_profile'],'NodeC')
                        peer.publish(passive_replica_body());self.now += .3
                    slow, fast = self.both()
                    selected_index = 2 if 2 in indices else min(indices)
                    expected = owned_testnet_body(selected_index,61+selected_index)
                    self.assertEqual(slow['parallel_dag']['certified_transactions'],str(61+selected_index))
                    self.assertEqual(slow['parallel_dag']['own_financial_accounts'],expected['own_financial_accounts'])
                    self.assertEqual(slow['parallel_dag']['block_graph'],expected['block_graph'])
                    self.assertEqual(fast['local_node_sources']['selected_source']['source_profile'],
                                     'Node'+chr(65+selected_index))
                    self.assertEqual(len(fast['local_node_sources']['sources']),len(indices)+1)
                    self.assertTrue(fast['local_node_sources']['automatic_testnet'])
                    self.assertTrue(fast['parallel_dag']['observation']['owned_testnet'])
                    self.assertNotIn('node_ready',fast['parallel_dag'],'grouping must not infer readiness')
                    # Ordinary explicit selection still exposes the real CLI
                    # account, and its loss never falls back to the helper.
                    peer_handle = next(row['handle'] for row in fast['local_node_sources']['sources']
                        if row['source_profile']=='SeparateFull')
                    self.reader = reader
                    reader.select_source(peer_handle)
                    explicit,_ = self.both()
                    self.assertEqual(explicit['parallel_dag']['certified_transactions'],'999')
                    self.assertFalse(explicit['local_node_sources']['automatic_testnet'])
                    peer.close();self.now += .3
                    lost,_ = self.both()
                    self.assertIsNone(lost['parallel_dag'])
                    self.assertEqual(lost['local_node_sources']['state'],'UNAVAILABLE')
                    peer.publish(passive_replica_body());self.now += .3
                    reappeared,_ = self.both()
                    self.assertIsNone(reappeared['parallel_dag'])
                    self.assertEqual(reappeared['local_node_sources']['selected_handle'],peer_handle)

    def test_mixed_auto_choice_rejects_nonpassive_foreign_and_malformed_replica_metadata(self):
        cases = ('chain_id','network_id','genesis_hash','environment','mode','protocol_mode',
            'role','role_missing','top_role','signing','signing_missing','signing_zero',
            'worker','worker_missing','worker_zero','marker_null','marker_malformed',
            'peer_key_missing','peer_key_owned','peer_key_duplicate','owned_role','owned_top_role','no_owned')
        for number,case in enumerate(cases):
            with self.subTest(case=case):
                values=[owned_testnet_body(index,61+index) for index in range(4)]
                peer=passive_replica_body()
                if case in ('chain_id','network_id','genesis_hash'):peer[case]=digest('different-'+case)
                elif case=='environment':
                    peer['environment']='MAINNET';peer['lan']['scope']='PRIVATE_LAN_FINANCIAL_SDK_EXPERIMENT'
                elif case=='mode':
                    peer['mode']='SEGMENTED_SDK_CERTIFIED_VIEW';peer['lan']['scope']='PRIVATE_LAN_SEGMENTED_SDK_EXPERIMENT'
                elif case=='protocol_mode':
                    peer['protocol_network']['mode']='OTHER';peer['lan']['scope']='PRIVATE_LAN_FINANCIAL_SDK_EXPERIMENT'
                elif case=='role':peer['protocol_network']['node_role']='VALIDATOR';peer['role']='VALIDATOR'
                elif case=='role_missing':peer['protocol_network'].pop('node_role')
                elif case=='top_role':peer['role']='LIGHT'
                elif case=='signing':peer['consensus_signing']=True
                elif case=='signing_missing':peer.pop('consensus_signing')
                elif case=='signing_zero':peer['consensus_signing']=0
                elif case=='worker':peer['protocol_network']['worker_active']=True
                elif case=='worker_missing':peer['protocol_network'].pop('worker_active')
                elif case=='worker_zero':peer['protocol_network']['worker_active']=0
                elif case=='marker_null':peer['protocol_network']['local_testnet']=None
                elif case=='marker_malformed':peer['protocol_network']['local_testnet']={'schema':'not-owned'}
                elif case=='peer_key_missing':peer.pop('node_key')
                elif case=='peer_key_owned':peer['node_key']=values[2]['node_key']
                elif case=='peer_key_duplicate':
                    duplicate=passive_replica_body('OtherFull');duplicate['node_key']=peer['node_key'];values.append(duplicate)
                elif case=='owned_role':values[0]['protocol_network']['node_role']='REPLICA';values[0]['role']='REPLICA'
                elif case=='owned_top_role':values[0]['role']='LIGHT'
                elif case=='no_owned':values=[passive_replica_body('OtherFull')]
                values.append(peer)
                reader=observation.Reader(self.root/('negative-'+str(number)))
                for value in values:
                    publisher=observation.Publisher(reader.root);publisher.publish(value)
                    self.publishers.append(publisher);self.now += .3
                with patch.object(observation,'source_reader',return_value=reader):slow,fast=self.both()
                self.assertIsNone(slow['parallel_dag'])
                self.assertEqual(fast['local_node_sources']['state'],'CHOICE_REQUIRED')
                self.assertFalse(fast['local_node_sources']['automatic_testnet'])

    def test_mixed_auto_choice_rejects_multiple_cohorts_or_duplicate_owned_indices_and_keys(self):
        for number,case in enumerate(('topology','index','key','publisher_birth','publisher_pid')):
            with self.subTest(case=case):
                values=[owned_testnet_body(index,61+index) for index in range(4)]
                if case=='topology':values[0]=owned_testnet_body(0,61,topology='another-cohort')
                elif case=='index':values[0]['protocol_network']['local_testnet']['node_index']=2
                elif case=='key':values[0]['node_key']=values[2]['node_key']
                values.append(passive_replica_body())
                reader=observation.Reader(self.root/('cohort-'+str(number)))
                for value in values:
                    publisher=observation.Publisher(reader.root);publisher.publish(value)
                    self.publishers.append(publisher);self.now += .3
                # PID/birth metadata variation is a pure choice-helper seam;
                # no foreign process is created or bypasses Reader._read.
                if case in ('publisher_birth','publisher_pid'):
                    reader.view();entries=deepcopy(list(reader._entries.items()))
                    owned=next(entry for _,entry in entries if observation._owned_testnet(entry['packet']['body']) is not None)
                    field='process_started' if case=='publisher_birth' else 'pid'
                    owned['packet'][field]+=1
                    self.assertIsNone(reader._automatic_testnet_choice(entries))
                else:
                    with patch.object(observation,'source_reader',return_value=reader):slow,fast=self.both()
                    self.assertIsNone(slow['parallel_dag'])
                    self.assertEqual(fast['local_node_sources']['state'],'CHOICE_REQUIRED')

    def test_explicit_external_source_wins_over_an_owned_four_validator_group(self):
        external = dict(native_body('External', 7), node_ready=True, connection_state='CONNECTED')
        self.publish(external)
        chosen = self.reader.view()['local_node_sources']['selected_handle']
        omni_service.select_observation_source(chosen)
        for index in range(4):
            self.publish(owned_testnet_body(index, 61))
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag']['certified_transactions'], '7')
        self.assertEqual(fast['local_node_sources']['selected_handle'], chosen)
        self.assertEqual(fast['local_node_sources']['selection'], 'EXPLICIT')
        self.assertFalse(fast['local_node_sources'].get('automatic_testnet', False))

    def test_two_owned_topologies_require_choice_and_never_mix_graphs(self):
        self.publish(owned_testnet_body(2, 61, topology='first'))
        self.publish(owned_testnet_body(2, 4, topology='second'))
        slow, fast = self.both()
        self.assertIsNone(slow['parallel_dag'])
        self.assertEqual(fast['local_node_sources']['state'], 'CHOICE_REQUIRED')
        self.assertFalse(fast['local_node_sources'].get('automatic_testnet', False))

    def test_malformed_group_markers_cannot_opt_independent_nodes_into_automatic_choice(self):
        changes = (
            ('schema', 'another-schema'), ('topology_hash', 'invalid'),
            ('genesis_hash', digest('foreign-genesis')), ('validator_count', 3),
            ('physical_hosts', 2), ('node_index', True), ('node_index', 4),
        )
        for case, (field, invalid) in enumerate(changes):
            with self.subTest(field=field, value=invalid):
                reader = observation.Reader(self.root / str(case))
                with patch.object(observation, 'source_reader', return_value=reader):
                    for index in range(4):
                        value = owned_testnet_body(index, 61)
                        value['protocol_network']['local_testnet'][field] = invalid
                        publisher = observation.Publisher(reader.root)
                        publisher.publish(value)
                        self.publishers.append(publisher)
                        self.now += .3
                    slow, fast = self.both()
                self.assertIsNone(slow['parallel_dag'])
                self.assertEqual(fast['local_node_sources']['state'], 'CHOICE_REQUIRED')
                self.assertFalse(fast['local_node_sources'].get('automatic_testnet', False))

    def test_source_selected_in_the_ui_follows_live_peer_on_loss(self):
        first = self.publish(dict(native_body('ExternalA', 11), node_ready=True, connection_state='CONNECTED'))
        self.publish(dict(native_body('ExternalB', 29), node_ready=True, connection_state='CONNECTED'))
        catalog = self.reader.view()['local_node_sources']
        chosen = next(row['handle'] for row in catalog['sources'] if row['source_profile'] == 'ExternalA')
        omni_service.select_observation_source(chosen)
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag']['certified_transactions'], '11')
        self.assertEqual(fast['local_node_sources']['selection'], 'EXPLICIT')
        first.close()
        self.now += .3
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag']['certified_transactions'], '29')
        self.assertEqual(fast['local_node_sources']['state'], 'SELECTED')
        self.assertEqual(fast['local_node_sources']['selection'], 'AUTOMATIC')
        self.assertNotEqual(fast['local_node_sources']['selected_handle'], chosen)

    def test_absent_sources_keep_existing_running_demo_and_read_lanes_agree(self):
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag'], self.demo)
        self.assertEqual(fast['revision'], ('demo',))
        self.assertEqual(fast['local_node_sources']['state'], 'NONE')

    def test_owned_lan_has_priority_and_native_observer_cannot_replace_it(self):
        self.publish(native_body('NodeC', 61))
        class LanManager:
            def telemetry_revision(inner): return ('owned-lan',)
            def snapshot(inner): return deepcopy(self.lan)
        self.manager.return_value = LanManager()
        slow, fast = self.both()
        self.assertEqual(slow['parallel_dag'], self.lan)
        self.assertFalse(fast['local_node_sources']['view_available'])
        self.assertEqual(fast['revision'], ('owned-lan',))

    def test_desktop_protocol_replaces_cli_projection_until_ownership_ends(self):
        self.publish(dict(native_body('CliValidator',61),node_ready=True,connection_state='CONNECTED'))
        cli, _ = self.both()
        handle=cli['local_node_sources']['selected_handle']
        omni_service.select_observation_source(handle)
        desktop=native_body('DesktopValidator',62)
        desktop['protocol_network']['active']=True
        runtime=SimpleNamespace(active=True,snapshot=lambda:deepcopy(desktop),
                                telemetry_revision=lambda:('DESKTOP_PROTOCOL',4,1))
        slow=omni_service.snapshot(local_wallet_node=desktop,desktop_source_observed_at=12)
        fast=network_telemetry.observe('DAG',owned_protocol=runtime,desktop_source_observed_at=12)
        self.assertEqual(slow['parallel_dag'],desktop)
        self.assertEqual(fast['parallel_dag'],desktop)
        self.assertEqual(slow['local_node_sources'],fast['local_node_sources'])
        self.assertTrue(fast['local_node_sources']['desktop_protocol'])
        self.assertFalse(fast['local_node_sources']['view_available'])
        self.assertNotIn('observation',fast['parallel_dag'])

        runtime.active=False
        desktop['protocol_network']['active']=False
        slow=omni_service.snapshot(local_wallet_node=desktop,desktop_source_observed_at=13)
        fast=network_telemetry.observe('DAG',owned_protocol=runtime,desktop_source_observed_at=13)
        self.assertEqual(slow['parallel_dag'],fast['parallel_dag'])
        self.assertTrue(fast['parallel_dag']['observation']['read_only'])
        self.assertEqual(fast['parallel_dag']['certified_transactions'],'61')
        self.assertEqual(fast['local_node_sources']['selected_handle'],handle)
        runtime.active=True  # Ownership changed during the in-flight read.
        exited=network_telemetry.observe('DAG',owned_protocol=runtime,desktop_source_observed_at=14)
        self.assertEqual(exited['parallel_dag'],fast['parallel_dag'])

    def test_stopped_owned_test_keeps_same_graph_and_counts_as_readonly_history_in_both_lanes(self):
        from backend import gg_local_testnet as testnet
        root = self.budget.path / 'owned-testnet'
        root.mkdir()
        topology = {'schema': 'gg.local-testnet.topology.v1', 'environment': 'TESTNET',
                    'chain_id': 'presentation-native-test', 'genesis_hash': digest('genesis')}
        testnet.atomic_json(root / 'workspace.json',
                            {'schema': 'gg.local-testnet.workspace.v1',
                             'environment': 'TESTNET', 'host': '127.0.0.1'})
        testnet.atomic_json(root / 'topology.json', topology)
        value = owned_testnet_body(2, 61)
        value['protocol_network']['local_testnet']['topology_hash'] = hashlib.sha256(
            json.dumps(topology, sort_keys=True, separators=(',', ':'),
                       ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()
        value['node_ready'] = True
        value['consensus_signing'] = True
        value['block_graph']['metrics'] = {'bps': 12, 'tps': 8}
        reader = observation.Reader(self.root, testnet_root=root)

        def retain_during_first_lab_read():
            observation.retain_testnet_visualization(root, value)
            self.now += .3
            return ('demo',)

        with patch.object(observation, 'source_reader', return_value=reader):
            with patch.object(self.demo_revision, 'side_effect', retain_during_first_lab_read):
                first = network_telemetry.observe('DAG')
            self.assertEqual(first['local_node_sources']['state'], 'NONE')
            self.assertEqual(first['parallel_dag'], self.demo)
            slow, fast = self.both()
        history = slow['parallel_dag']
        self.assertEqual(history['state'], 'STOPPED')
        self.assertEqual(history['certified_transactions'], '61')
        self.assertEqual(history['block_graph']['blocks'], value['block_graph']['blocks'])
        self.assertEqual(history['events'], value['events'])
        self.assertTrue(history['block_graph']['stale'])
        self.assertFalse(history['node_ready'])
        self.assertFalse(history['consensus_signing'])
        self.assertTrue(history['observation']['historical'])
        self.assertTrue(history['observation']['stale'])
        self.assertTrue(history['observation']['read_only'])
        self.assertTrue(fast['local_node_sources']['automatic_testnet'])
        self.assertEqual(fast['local_node_sources']['state'], 'SELECTED')


if __name__ == '__main__':
    unittest.main()
