"""Real signed bootstrap/cards and protected fixture profiles; transport is a seam."""
from copy import deepcopy
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from backend import gg_protocol_connections as connections
from backend import gg_protocol_runtime as runtime
from backend import gg_protocol_setup as setup
from backend.gg_node_store import pack
from tests import test_protocol_operator_setup as operators


class ProtocolConnectionTests(unittest.TestCase):
    def setUp(self):
        fixture = operators.ProtectedOperatorWorkflowTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        fixture.ceremony()
        fixture.phone()
        fixture.step('protocol.start_plan', owner_profile='PhoneOwner', profile='PhoneClient', role='LIGHT',
            bootstrap_path=fixture.path('bootstrap.json'), endpoint_path=fixture.path('relay-endpoint.json'),
            output_dir=fixture.path('saved-start'))
        self.controller = runtime.ProtocolRuntime()
        self.addCleanup(self.controller.close)

    def connect_with(self, outcomes, **args):
        original = self.controller.dispatch
        runs = []
        def dispatch(command, values):
            if command != 'protocol.run':
                return original(command, values)
            config = setup.read_public(values['path'])
            runs.append((config, setup.read_public(setup._relative(values['path'], config['settings_path']))))
            value = outcomes[len(runs)-1]
            if isinstance(value, BaseException):
                raise value
            return deepcopy(value)
        with patch.object(self.controller, 'dispatch', side_effect=dispatch):
            result = connections.connect(self.controller, args)
        return result, runs

    def second_route(self):
        self.fixture.step('protocol.relay_endpoint_export', owner_profile='Owner0', profile='Validator0',
            bootstrap_path=self.fixture.path('bootstrap.json'), host='127.0.0.1', port=49023,
            path=self.fixture.path('second-endpoint.json'))
        setup.dispatch(self.controller, 'protocol.start_plan', dict(owner_profile='PhoneOwner', profile='PhoneClient',
            role='LIGHT', bootstrap_path=self.fixture.path('bootstrap.json'),
            endpoint_path=self.fixture.path('second-endpoint.json'), output_dir=self.fixture.path('second-start')))

    def test_signed_plan_is_remembered_with_no_contact_assertion_or_private_material(self):
        view = connections.choices()
        self.assertEqual(len(view['connections']), 1)
        self.assertFalse(view['contact_verified'])
        self.assertEqual(view['connections'][0]['roles'], ['LIGHT','REPLICA'])
        self.assertNotIn('bootstrap', view['connections'][0])
        self.assertNotIn('endpoints', view['connections'][0])
        self.fixture.assert_no_private_output()

    def test_light_connect_generates_idle_plan_and_retains_files_until_explicit_stop(self):
        value, runs = self.connect_with([{'state':'STARTING'}], role='LIGHT')
        self.assertEqual(value['state'], 'STARTING')
        self.assertEqual(value['protocol_network']['connection']['routes_tried'], 1)
        config, settings = runs[0]
        self.assertEqual(config['role'], 'LIGHT')
        self.assertFalse(config['producer'])
        self.assertFalse(config['account_submissions'])
        self.assertIsNone(config['mining'])
        self.assertIsNone(config['pool_work'])
        self.assertIn('resources', settings)
        directory = Path(self.controller._connection_files.name)
        self.assertTrue(directory.exists())
        self.controller.stop_node()
        self.assertFalse(directory.exists())

    def test_regular_node_uses_separate_persistent_identity_same_wallet_and_no_voting(self):
        self.controller.dispatch('protocol.replica_open', {'profile':'PhoneClient'})
        original=self.controller.replicas['PhoneClient']
        public=original.snapshot()
        _, runs = self.connect_with([{'state':'RECOVERING'}], role='REPLICA')
        config, settings = runs[0]
        self.assertEqual(config['role'], 'REPLICA')
        self.assertEqual(config['owner_profile'], 'PhoneOwner')
        self.assertNotEqual(config['native_profile'], 'PhoneClient')
        self.assertLessEqual(len(config['native_profile']), 32)
        self.assertEqual(original.snapshot(),public)
        self.assertEqual(config['account_profiles'], self.fixture.read('saved-start/run.json')['account_profiles'])
        self.assertTrue(settings['peers'])
        self.assertFalse(config['producer'])
        self.assertIsNone(config['mining'])
        name=config['native_profile'];key=self.controller.replicas[name].native_node_signer().pubkey().hex()
        self.controller.stop_node()
        _, repeated=self.connect_with([{'state':'RECOVERING'}],role='REPLICA')
        self.assertEqual(repeated[0][0]['native_profile'], name)
        self.assertEqual(self.controller.replicas[name].native_node_signer().pubkey().hex(), key)
        self.assertEqual(len(connections.choices()['connections']),1)
        self.controller.stop_node()
        _, light=self.connect_with([{'state':'STARTING'}],role='LIGHT')
        self.assertEqual(light[0][0]['native_profile'],'PhoneClient')

    def test_failed_authenticated_route_falls_back_to_another_signed_same_network_route(self):
        self.second_route()
        _, runs = self.connect_with([ValueError('GG_PROTOCOL_RELAY_DISCONNECTED'), {'state':'STARTING'}], role='LIGHT')
        self.assertEqual(len(runs), 2)
        self.assertNotEqual(runs[0][1]['port'], runs[1][1]['port'])
        self.assertEqual(runs[0][0]['native_profile'], runs[1][0]['native_profile'])
        self.assertEqual(len(connections.choices()['connections']),1)

    def test_legacy_role_is_not_guessed_and_original_plan_upgrades_it(self):
        catalog=connections.read_catalog();catalog['schema']=connections.LEGACY_SCHEMA
        del catalog['connections'][0]['base_role']
        (connections.root()/'catalog.json').write_bytes(pack(catalog))
        self.assertTrue(connections.choices()['connections'][0]['mode_setup_required'])
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CONNECTION_MODE_SETUP_REQUIRED'):
            self.connect_with([{'state':'STARTING'}],role='REPLICA')
        self.assertIsNone(self.controller.owner)
        connections.save_plan({'path':self.fixture.path('saved-start/run.json'),
                              'endpoint_path':self.fixture.path('relay-endpoint.json')})
        self.assertEqual(connections.read_catalog()['connections'][0]['base_role'],'LIGHT')
        self.assertEqual(len(connections.choices()['connections']),1)

    def test_alternate_profile_with_other_owner_is_rejected_and_preserved(self):
        entry=connections.read_catalog()['connections'][0]
        name='Mode_'+entry['id']+'_R'
        self.fixture.step('protocol.client_create',owner_profile='Owner0',profile=name,
            role='REPLICA',bootstrap_path=self.fixture.path('bootstrap.json'),label='Other owner',
            path=self.fixture.path('other-card.json'))
        from backend.gg_observer_profile import profile_path
        before={p.name:p.read_bytes() for p in profile_path(name).iterdir() if p.is_file()}
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_OWNER_MISMATCH'):
            self.connect_with([{'state':'STARTING'}],role='REPLICA')
        self.controller.replicas.pop(name).close()
        self.assertEqual({p.name:p.read_bytes() for p in profile_path(name).iterdir() if p.is_file()},before)

    def test_local_profile_errors_are_not_retried_as_network_errors(self):
        self.second_route()
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_OWNER_MISMATCH'):
            self.connect_with([ValueError('GG_PROTOCOL_OWNER_MISMATCH')], role='LIGHT')
        self.assertIsNone(getattr(self.controller, '_connection_files', None))

    def test_tampered_signed_endpoint_is_rejected_before_any_profile_open_or_connection(self):
        path = connections.root()/'catalog.json'
        value = connections.read_catalog()
        value['connections'][0]['endpoints'][0]['body']['endpoint']['host'] = '127.0.0.2'
        path.write_bytes(pack(value))
        with patch.object(self.controller, 'dispatch', side_effect=AssertionError('No connect for invalid signature')):
            with self.assertRaises(ValueError):
                connections.connect(self.controller, {'role':'LIGHT'})

    def test_cancel_between_attempts_prevents_another_route(self):
        self.second_route()
        original = self.controller.dispatch
        calls = []
        def dispatch(command, args):
            if command != 'protocol.run':
                return original(command, args)
            calls.append(command)
            thread = threading.Thread(target=self.controller.request_stop)
            thread.start()
            thread.join(2)
            raise ValueError('GG_PROTOCOL_RELAY_DISCONNECTED')
        with patch.object(self.controller, 'dispatch', side_effect=dispatch):
            with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CONNECTION_CANCELLED'):
                connections.connect(self.controller, {'role':'LIGHT'})
        self.assertEqual(calls, ['protocol.run'])

    def test_advanced_work_options_never_become_automatic_reconnection_effects(self):
        config = self.fixture.read('saved-start/run.json')
        config.update(role='REPLICA', producer=True)
        before = connections.read_catalog()
        self.assertIsNone(connections.remember(config, self.fixture.read('bootstrap.json')))
        self.assertEqual(connections.read_catalog(), before)

    def test_missing_or_ambiguous_network_never_picks_a_different_chain_silently(self):
        with self.assertRaisesRegex(ValueError, 'NO_SAVED_NETWORK'):
            connections.connect(self.controller, {'connection':'missing', 'role':'LIGHT'})
        with self.assertRaises(ValueError):
            connections.connect(self.controller, {'role':'VALIDATOR'})

    def test_preparation_can_opt_out_without_changing_saved_connection(self):
        before = connections.read_catalog()
        self.fixture.step('protocol.start_plan', owner_profile='PhoneOwner', profile='PhoneClient', role='LIGHT',
            bootstrap_path=self.fixture.path('bootstrap.json'), endpoint_path=self.fixture.path('relay-endpoint.json'),
            output_dir=self.fixture.path('temporary-not-remembered'), remember=False)
        self.assertEqual(connections.read_catalog(), before)

    def test_stale_queued_connect_is_rejected_after_explicit_stop(self):
        generation=getattr(self.controller,'_connection_generation',0)
        self.controller.request_stop()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CONNECTION_CANCELLED'):
            connections.connect(self.controller,{'role':'LIGHT','expected_generation':generation})
        self.assertIsNone(self.controller.owner)
        self.assertIsNone(self.controller.node)

    def test_resource_preferences_persist_and_apply_through_shared_plan_builder(self):
        connection=connections.choices()['connections'][0]['id']
        value=connections.configure({'connection':connection,'limits':{'cpu_percent':15,'threads':1}})
        self.assertTrue(value['applies_on_next_connection'])
        options=self.fixture.put('new-start-options.json', {'device_limits':{'cpu_percent':20}})
        self.fixture.step('protocol.start_plan', owner_profile='PhoneOwner', profile='PhoneClient', role='LIGHT',
            bootstrap_path=self.fixture.path('bootstrap.json'), endpoint_path=self.fixture.path('relay-endpoint.json'),
            output_dir=self.fixture.path('reprepared-start'), options_path=options)
        self.assertEqual(connections.choices()['connections'][0]['limits'], {'cpu_percent':15,'threads':1})
        _,runs=self.connect_with([{'state':'STARTING'}],role='LIGHT')
        self.assertEqual(runs[0][1]['resources']['owner_cpu_basis_points'],1500)
        self.assertEqual(runs[0][1]['resources']['go_max_procs'],1)
