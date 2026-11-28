"""Actual per-user public CLI/Desktop observation boundaries, without a GUI."""
from copy import deepcopy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import time
from unittest.mock import patch
import os
from pathlib import Path
import tempfile
import subprocess
import sys
from threading import Event, Thread
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import local_node_observation as observation


def body(label='Linux'):
    return {'state':'RUNNING','chain_id':'fixture-chain','producer_count':6,
            'blocks_admitted':3,'transactions_validated':48,
            'lan':{'scope':'PRIVATE_LAN_SESSION_EXPERIMENT','label':label,
                   'connection_state':'CONNECTED','authenticated_peers':[{'label':'Windows'}]},
            'lan_setup':{'active':True,'coordinator':False,'invites':[],
                         'allow_dag_transactions':True,'bootstrap':{'unneeded':'public'}},
            'block_graph':{'source':'LAN_SIGNED_PROPOSAL_DAG','blocks':[],
                           'producer_identities':[{'index':0,'display_name':label+' · 1'}],
                           'metrics':{'bps':2,'tps':32},'stale':False},
            'test_accounts':[{'address':'public-test-account','balance_atomic':'999999999999999999','nonce':7}]}


def owned_testnet_body(index=2):
    value = body('Node ' + chr(65 + index))
    value.update(mode='FINANCIAL_SDK_CERTIFIED_VIEW', environment='TESTNET',
        chain_id='fixture-testnet', network_id='fixture-network', genesis_hash='a'*64,
        node_key=format(index+1, '064x'), node_ready=True, connection_state='CONNECTED',
        certificate_height=7, state_root='public-fixture-root')
    value['lan']['scope'] = 'LOCAL_TESTNET_PROTOCOL_ACCEPTANCE'
    value['protocol_network'] = {'mode':'LOCAL_ACCEPTANCE', 'node_role':'VALIDATOR',
        'local_testnet':{'schema':observation.TESTNET_VISUAL_SCHEMA, 'topology_hash':'b'*64,
            'genesis_hash':'a'*64, 'node_index':index, 'validator_count':4, 'physical_hosts':1}}
    return value


class LocalObservationTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)/'observations'

    def publisher(self, root=None):
        value=observation.Publisher(self.root if root is None else root);self.addCleanup(value.close);return value

    def held_testnet_source(self, reader):
        selected = reader.view()['parallel_dag']
        source = {name:selected['observation'][name] for name in ('source_handle','reader_handle',
            'selection_revision','publisher_pid','publisher_started_at','publisher_name')}
        source.update(node_index=selected['protocol_network']['local_testnet']['node_index'],
            node_key=selected['node_key'])
        return source

    def matches_held_testnet_source(self, reader, source):
        return reader.matches_owned_testnet_source(source, genesis_hash='a'*64, topology_hash='b'*64)

    def test_idle_reader_creates_no_directory_or_node(self):
        reader=observation.Reader(self.root)
        self.assertIsNone(reader.snapshot());self.assertEqual(reader.telemetry_revision(),())
        self.assertFalse(self.root.exists())

    def test_linked_queue_receipt_is_preserved_only_with_its_fresh_certificate_sample(self):
        now=time.monotonic()
        with patch.object(observation.time,'monotonic',return_value=now) as clock:
            value=owned_testnet_body()
            value['state_root']='b'*64
            value['block_graph']['topology']='SDK_CERTIFIED_DAG_SUMMARY_WINDOW'
            network=value['protocol_network']
            queue={'schema':'gg.protocol.local-validator-queue.v1','basis':'OWNED_PROTECTED_WALLET_CERTIFIED_NONCE',
                   'profile':'Wallet','validator_index':2,'certificate_height':7,
                   'slots':[{'producer_slot':0,'registry_state':'VERIFIED','state':'EMPTY','payments':0}]}
            network.update(local_validator_queue=queue)
            network[observation.CERTIFIED_SAMPLE_TIME]=str(int((now-.01)*1_000_000_000))
            publisher=self.publisher();publisher.publish(value)
            reader=observation.Reader(self.root)
            received=reader._read(publisher.path,now)['body']['protocol_network']
            self.assertEqual(received['local_validator_queue'],queue)
            history=Path(self.temporary.name)/'history';history.mkdir()
            observation.retain_testnet_visualization(history,value)
            retained=json.loads((history/observation.TESTNET_HISTORY_NAME).read_text(encoding='utf-8'))
            self.assertNotIn('local_validator_queue',retained['body']['protocol_network'])
            clock.return_value=now+6
            publisher.publish(value)
            stale=reader._read(publisher.path,now+6)['body']['protocol_network']
            self.assertNotIn('local_validator_queue',stale)

    def test_expired_terminal_cannot_reuse_a_recent_live_observation_during_cleanup(self):
        now=time.monotonic()
        with patch.object(observation.time,'monotonic',return_value=now) as clock:
            value=owned_testnet_body();value['state_root']='b'*64
            value['block_graph']['topology']='SDK_CERTIFIED_DAG_SUMMARY_WINDOW'
            network=value['protocol_network']
            network[observation.CERTIFIED_SAMPLE_TIME]=str(int((now-.01)*10**9))
            deadline=str(int((now+.125)*10**9))
            network[observation.TERMINAL_SESSION_DEADLINE]=deadline
            publisher=self.publisher();publisher.publish(value)
            reader=observation.Reader(self.root)
            source=reader.view()['local_node_sources']['sources'][0]
            self.assertTrue(source['live'])
            self.assertEqual(reader._read(publisher.path,now)['body']['protocol_network'][
                observation.TERMINAL_SESSION_DEADLINE],deadline)
            history=Path(self.temporary.name)/'history';history.mkdir()
            observation.retain_testnet_visualization(history,value)
            retained=json.loads((history/observation.TESTNET_HISTORY_NAME).read_text(encoding='utf-8'))
            self.assertNotIn(observation.TERMINAL_SESSION_DEADLINE,retained['body']['protocol_network'])
            clock.return_value=int(deadline)/10**9
            after=reader.view()['local_node_sources']['sources']
            self.assertFalse(any(row['live'] and row['handle']==source['handle'] for row in after))
            self.assertTrue(publisher.path.is_file())
            self.assertIsNone(reader._read(publisher.path,clock.return_value))

    def test_explicit_new_service_selection_matches_exact_owned_publisher_not_shared_label(self):
        first=self.publisher()
        second=self.publisher()
        first.publish(body('Same name'))
        second.publish(body('Same name'))
        reader=observation.Reader(self.root)
        self.assertTrue(reader.select_owned_publisher(second))
        view=reader.view()
        self.assertEqual(view['parallel_dag']['observation']['publisher_name'],second.name)
        second.close()
        self.assertFalse(reader.select_owned_publisher(second))
        self.assertTrue(reader.select_owned_publisher(first))

    def test_concurrent_publishers_share_one_exact_temporary_writer(self):
        publisher = self.publisher()
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(publisher.publish, body()) for unused in range(16)]
            for future in futures:
                future.result(timeout=3)
        self.assertIsNotNone(observation.Reader(self.root).snapshot())
        self.assertFalse(list(self.root.glob('*.tmp')))

    def test_linked_validator_wallet_verification_preserves_selected_source(self):
        publisher=self.publisher()
        reader=observation.Reader(self.root)
        initial=owned_testnet_body(1)
        network=initial['protocol_network']
        wallet={'profile':'LocalGovB','address':'f'*64}
        network.update(local_testnet_validator_index=1,account_sources=[],
            local_validator_wallet={**wallet,'state':'VERIFYING'})
        publisher.publish(initial)
        self.assertTrue(reader.select_owned_publisher(publisher))
        selected=self.held_testnet_source(reader)
        self.assertEqual(reader.snapshot()['protocol_network']['account_sources'],[])
        verified=deepcopy(initial)
        verified['protocol_network'].update(account_sources=[wallet],local_validator_wallet={**wallet,'state':'VERIFIED'})
        publisher._last_publish-=1;reader._last_check=0
        publisher.publish(verified)
        self.assertEqual(self.held_testnet_source(reader),selected)
        self.assertEqual(reader.snapshot()['protocol_network']['account_sources'],[wallet])
        verified['protocol_network']['account_sources'].append({'profile':'Another','address':'a'*64})
        self.assertNotEqual(reader._identity(initial),reader._identity(verified))

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing-lock retry')
    def test_brief_desktop_reader_sharing_lock_does_not_abort_publish(self):
        publisher = self.publisher()
        original = os.replace
        attempts = []
        def briefly_locked(source, destination):
            attempts.append(True)
            if len(attempts) == 1:
                raise PermissionError('synthetic sharing lock')
            return original(source, destination)
        with patch('backend.platform_files.os.replace', side_effect=briefly_locked):
            publisher.publish(body())
        self.assertEqual(len(attempts), 2)
        self.assertIsNotNone(observation.Reader(self.root).snapshot())

    def test_real_public_status_roundtrip_keeps_account_and_graph_from_one_node(self):
        publisher=self.publisher();source=body()
        source.update(certified_time_ns='1700000000000000000',certificate_time_ns='1700000010000000000')
        source['lan_setup'].update(ephemeral_keys=False,new_pairing_after_restart=False,
            invites=[{'label':'Termux','local':True,'node_role':'replica','allow_dag_transactions':True}])
        source['lan']['storage']={'enabled':True,'profile':'TermuxReplica','restored':True}
        publisher.publish(source)
        reader=observation.Reader(self.root);result=reader.snapshot()
        self.assertEqual(result['chain_id'],source['chain_id'])
        self.assertEqual(result['certified_time_ns'],source['certified_time_ns'])
        self.assertEqual(result['certificate_time_ns'],source['certificate_time_ns'])
        self.assertEqual(result['test_accounts'],source['test_accounts'])
        self.assertEqual(result['block_graph'],source['block_graph'])
        self.assertEqual(result['transactions_validated'],48)
        self.assertTrue(result['observation']['read_only'])
        self.assertFalse(result['observation']['stale'])
        self.assertEqual(result['observation']['source'],'LOCAL_CLI')
        self.assertNotIn('bootstrap',result['lan_setup'])
        self.assertFalse(result['lan_setup']['ephemeral_keys']);self.assertFalse(result['lan_setup']['new_pairing_after_restart'])
        self.assertEqual(result['lan_setup']['invites'][0]['node_role'],'replica')
        self.assertEqual(result['lan']['storage'],source['lan']['storage'])
        self.assertFalse(any(self.root.glob('*.tmp')))
        if os.name!='nt':self.assertEqual(publisher.path.stat().st_mode&0o777,0o600)

    def test_selected_protected_account_metadata_and_absence_reach_read_only_desktop(self):
        publisher=self.publisher();source=body()
        source['financial_account_profiles']={'selected_profile':'Alice','profiles':[{'profile':'Alice','label':'Public account',
            'public_key':'a'*64,'role':'account','keys_encrypted_at_rest':True}]}
        source['own_financial_accounts']=[{'address':'a'*64,'exists':False,'balance_atomic':'0','nonce':'0','certificate_height':42}]
        publisher.publish(source);result=observation.Reader(self.root).snapshot()
        self.assertEqual(result['financial_account_profiles'],source['financial_account_profiles'])
        self.assertEqual(result['own_financial_accounts'],source['own_financial_accounts'])
        self.assertTrue(result['observation']['read_only'])

    def test_segmented_CLI_counters_reach_read_only_Desktop_exactly_without_starting_a_node(self):
        publisher=self.publisher();source=body()
        source.update(mode='SEGMENTED_SDK_CERTIFIED_VIEW',certified_blocks='9007199254740993',
            certified_transactions='9223372036854775807',local_full_history_replayed=False,
            blocks_admitted=None,transactions_validated=None)
        source['lan']['scope']='PRIVATE_LAN_SEGMENTED_SDK_EXPERIMENT'
        publisher.publish(source);result=observation.Reader(self.root).snapshot()
        self.assertEqual(result['certified_blocks'],'9007199254740993')
        self.assertEqual(result['certified_transactions'],'9223372036854775807')
        self.assertIsNone(result['transactions_validated']);self.assertFalse(result['local_full_history_replayed'])
        self.assertTrue(result['observation']['read_only']);self.assertFalse(result['observation']['stale'])

    def test_no_wallet_or_secret_material_can_enter_published_node_status(self):
        publisher=self.publisher();value=body()
        value['wallet']={'mnemonic':'excluded fixture words'}
        publisher.publish(value)
        self.assertNotIn('wallet',json.loads(publisher.path.read_bytes())['body'])
        publisher.close();value=body();value['test_accounts'][0]['private_key']='fixture-only'
        with self.assertRaisesRegex(ValueError,'PRIVATE_FIELD'):publisher.publish(value)
        self.assertFalse(publisher.path.exists())

    def test_financial_CLI_account_and_receipt_view_reaches_Desktop_without_precision_loss(self):
        publisher=self.publisher();source=body()
        source.update(mode='FINANCIAL_SDK_CERTIFIED_VIEW',certified_blocks='9007199254740993',
            certified_transactions='9223372036854775807',rejected_transactions='7',
            financial_accounts=[{'address':'a'*64,'balance_atomic':'250000000000','nonce':'18446744073709551615'}])
        source['own_financial_accounts']=deepcopy(source['financial_accounts'])
        source['lan']['scope']='PRIVATE_LAN_FINANCIAL_SDK_EXPERIMENT'
        publisher.publish(source);result=observation.Reader(self.root).snapshot()
        for field in ('certified_blocks','certified_transactions','rejected_transactions','financial_accounts','own_financial_accounts'):
            self.assertEqual(result[field],source[field])
        self.assertTrue(result['observation']['read_only'])
        self.assertFalse(result['observation']['stale'])

    def test_stale_data_is_explicit_and_never_still_reports_connected(self):
        publisher=self.publisher();source=body()
        source['dag_consensus']={'own_running':1,'profiles':[{'owned_native_process':True,'native_rpc_contact_fresh':True,'canonical_finality':True}]}
        publisher.publish(source);packet=json.loads(publisher.path.read_bytes())
        reader=observation.Reader(self.root)
        self.assertIsNotNone(reader.snapshot())
        with patch.object(observation.time,'monotonic',return_value=packet['published_monotonic']+6):
            # A reader that was already attached retains its exact source only.
            result=reader.snapshot()
        self.assertTrue(result['observation']['stale'])
        self.assertTrue(result['block_graph']['stale'])
        self.assertEqual(result['lan']['connection_state'],'STALE')
        self.assertEqual(result['lan']['authenticated_peers'],[])
        self.assertIsNone(result['dag_consensus']['own_running'])
        self.assertIsNone(result['dag_consensus']['profiles'][0]['owned_native_process'])
        self.assertFalse(result['dag_consensus']['profiles'][0]['native_rpc_contact_fresh'])
        self.assertTrue(result['dag_consensus']['profiles'][0]['canonical_finality'])

    def test_dead_or_reused_pid_is_not_a_live_node(self):
        publisher=self.publisher();publisher.publish(body())
        packet=json.loads(publisher.path.read_bytes());packet['process_started']-=100
        publisher.path.write_text(json.dumps(packet),encoding='utf-8')
        self.assertIsNone(observation.Reader(self.root).snapshot())

    def test_two_active_nodes_never_select_the_wrong_account_implicitly(self):
        first=self.publisher();second=self.publisher()
        first.publish(body('First'));second.publish(body('Second'))
        self.assertIsNone(observation.Reader(self.root).snapshot())
        first.close()
        self.assertEqual(observation.Reader(self.root).snapshot()['lan']['label'],'Second')

    def test_cleanup_does_not_remove_another_owners_status(self):
        first=self.publisher();second=self.publisher()
        first.publish(body('First'));second.publish(body('Second'));first.close()
        self.assertFalse(first.path.exists());self.assertTrue(second.path.exists())

    def test_oversized_and_invalid_status_is_not_read(self):
        publisher=self.publisher();publisher.publish(body());publisher.path.write_bytes(b'x'*(observation.MAX_BYTES+1))
        self.assertIsNone(observation.Reader(self.root).snapshot())
        publisher.path.write_text('{broken',encoding='utf-8')
        self.assertIsNone(observation.Reader(self.root).snapshot())

    def test_observation_stops_when_cli_explicitly_stops_its_peer(self):
        publisher=self.publisher();publisher.publish(body());value=body();value['lan_setup']['active']=False
        publisher.publish(value)
        self.assertFalse(publisher.path.exists());self.assertIsNone(observation.Reader(self.root).snapshot())

    def test_status_publishing_is_bounded_and_does_not_mutate_original(self):
        publisher=self.publisher();value=body();original=deepcopy(value)
        publisher.publish(value);first=publisher.path.read_bytes();publisher.publish(value)
        self.assertEqual(publisher.path.read_bytes(),first);self.assertEqual(value,original)
        value['events']=['x'*observation.MAX_BYTES]
        with patch.object(observation.time,'monotonic',return_value=publisher._last_publish+1):
            with self.assertRaisesRegex(ValueError,'SIZE'):publisher.publish(value)
        self.assertEqual(publisher.path.read_bytes(),first)

    def test_desktop_telemetry_uses_the_existing_cli_source_without_starting_node(self):
        from backend import network_telemetry,lan_dag_runtime,local_node_observation
        publisher=self.publisher();publisher.publish(body());reader=observation.Reader(self.root)
        with patch.object(lan_dag_runtime,'active_manager',return_value=None), \
             patch.object(local_node_observation,'source_reader',return_value=reader):
            source=network_telemetry.dag_source();packet=network_telemetry.observe('DAG')
        self.assertIs(source,reader)
        self.assertEqual(packet['parallel_dag']['transactions_validated'],48)
        self.assertTrue(packet['parallel_dag']['observation']['read_only'])
        self.assertEqual(packet['revision'],reader.telemetry_revision())

    def test_held_owned_testnet_identity_survives_staleness_without_asserting_readiness(self):
        now = time.monotonic()
        with patch.object(observation.time, 'monotonic', return_value=now) as clock:
            publisher = self.publisher();publisher.publish(owned_testnet_body())
            reader = observation.Reader(self.root)
            source = self.held_testnet_source(reader);original = deepcopy(source)
            self.assertTrue(self.matches_held_testnet_source(reader, source))
            clock.return_value += 6
            stale = reader.view()
            self.assertTrue(stale['parallel_dag']['observation']['stale'])
            self.assertFalse(stale['parallel_dag']['node_ready'])
            self.assertIs(self.matches_held_testnet_source(reader, source), True)
            self.assertEqual(reader.view(), stale)
            self.assertEqual(source, original)

    def test_owned_automatic_view_follows_a_fresh_peer_during_a_delayed_publication(self):
        now = time.monotonic()
        with patch.object(observation.time, 'monotonic', return_value=now) as clock:
            first = self.publisher();held = self.publisher()
            first.publish(owned_testnet_body(0));held.publish(owned_testnet_body(2))
            reader = observation.Reader(self.root)
            source = self.held_testnet_source(reader)
            self.assertEqual(source['publisher_name'], held.name)
            clock.return_value += 6
            first.publish(owned_testnet_body(0))
            delayed = reader.view()
            displayed = delayed['parallel_dag']['observation']
            self.assertEqual(displayed['publisher_name'], first.name)
            self.assertFalse(displayed['stale'])
            self.assertTrue(delayed['parallel_dag']['node_ready'])
            self.assertFalse(self.matches_held_testnet_source(reader, source))
            self.assertEqual(reader.view(), delayed)
            clock.return_value += .3
            first.close()
            held.publish(dict(owned_testnet_body(2), certified_transactions='5000', certificate_height=8))
            updated = reader.view()['parallel_dag']
            self.assertEqual(updated['observation']['source_handle'], source['source_handle'])
            self.assertFalse(updated['observation']['stale'])
            self.assertEqual(updated['certified_transactions'], '5000')
            self.assertEqual(updated['certificate_height'], 8)

    def test_latest_native_graph_survives_publisher_exit_and_reader_restart(self):
        def certified(index, height, payments):
            value = owned_testnet_body(index)
            del value['protocol_network']['local_testnet']
            value.update(certificate_height=height, state_root='d'*64, certified_blocks=1,
                         certified_transactions=payments, rejected_transactions=0)
            value['block_graph'].update(topology='SDK_CERTIFIED_DAG_SUMMARY_WINDOW', blocks=[{
                'hash':'e'*64, 'canonical_index':'1', 'certificate_height':'7',
                'state':'SDK_CERTIFIED', 'canonical_membership_verified':True, 'applied':payments}])
            return value

        first = self.publisher(); second = self.publisher()
        desktop = certified(0, 7, 9)
        desktop['protocol_network']['local_testnet'] = owned_testnet_body(0)['protocol_network']['local_testnet']
        first.publish(desktop)
        # Abandoned publishers may accumulate across separate app launches.
        stale = json.loads(first.path.read_bytes())
        next_dead_pid = max(observation.psutil.pids()) + 1
        for offset in range(observation.MAX_SOURCES * 2 + 1):
            pid = next_dead_pid + offset
            path = self.root / f'cli-{pid}-0000000000000000.json'
            path.write_text(json.dumps({**stale, 'pid': pid}), encoding='utf-8')
            path.chmod(0o600)
        reader = observation.Reader(self.root)
        self.assertTrue(reader.view()['local_node_sources']['selected_source']['live'])
        second.publish(certified(1, 8, 12))
        reader._last_check = 0
        self.assertEqual(reader.snapshot()['certified_transactions'], 9)
        active_cli = next(row['handle'] for row in reader.view()['local_node_sources']['sources']
                          if row['label']=='Node B' and row['live'])
        reader.select_source(active_cli, return_to_live=True)
        self.assertEqual(reader.snapshot()['certified_transactions'], 12)
        first.close()
        reader._last_check = 0
        self.assertEqual(reader.snapshot()['certified_transactions'], 12)
        second.close()
        reader._last_check = 0
        self.assertEqual(reader.view()['local_node_sources']['selection'], 'AUTOMATIC')
        self.assertTrue(reader.snapshot()['observation']['historical'])

        reopened = observation.Reader(self.root).view()
        latest = reopened['parallel_dag']
        self.assertEqual(latest['certified_transactions'], 12)
        self.assertEqual(latest['block_graph']['blocks'][0]['applied'], 12)
        self.assertIsNone(latest['block_graph']['metrics']['tps'])
        self.assertTrue(latest['observation']['historical'])
        self.assertFalse(reopened['local_node_sources']['selected_source']['live'])
        self.assertFalse(latest['node_ready'])
        self.assertEqual(len(reopened['local_node_sources']['sources']), 1)

        with patch.object(observation, 'MAX_SCAN_ENTRIES', observation.MAX_SOURCES * 2):
            bounded = observation.Reader(self.root).view()
        self.assertEqual(bounded['parallel_dag']['certified_transactions'], 12)
        self.assertTrue(bounded['parallel_dag']['observation']['historical'])
        self.assertFalse(bounded['local_node_sources']['selected_source']['live'])

    def test_terminal_protocol_observer_publishes_without_status_and_retires_its_live_source(self):
        from backend import terminal_service

        with patch.object(terminal_service.assets, 'bootstrap'):
            service = terminal_service.TerminalService(publish_observation=True)
        self.addCleanup(service.close)
        runtime = service._protocol()
        self.assertIsNone(service._observation_publisher)

        advance = Event()
        late_poll_entered = Event()
        stop_requested = Event()

        def request_stop():
            stop_requested.set()
            advance.set()

        runtime.node = SimpleNamespace(_node=object(), request_stop=request_stop, close=lambda: None)
        polls = iter(((7, 9), (8, 12), (9, 15), (10, 21)))

        def poll(*, wait_for_accounts):
            height, payments = next(polls)
            if height == 8:
                advance.wait(6)
            elif height == 10:
                late_poll_entered.set()
                stop_requested.wait(6)
            value = owned_testnet_body(0)
            del value['protocol_network']['local_testnet']
            value.update(certificate_height=height, state_root=format(height, '064x'),
                         certified_blocks=1, certified_transactions=payments, rejected_transactions=0)
            if height == 9:
                value['connection_state'] = 'UNOBSERVED'
                value['lan'].update(connection_state='UNOBSERVED', authenticated_peers=[])
            value['block_graph'].update(topology='SDK_CERTIFIED_DAG_SUMMARY_WINDOW', blocks=[{
                'hash':'e'*64, 'canonical_index':'1', 'certificate_height':str(height),
                'state':'SDK_CERTIFIED', 'canonical_membership_verified':True, 'applied':payments}])
            return value

        reader = observation.Reader(self.root)

        def await_certificate(height, *, historical=False):
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                view = reader.snapshot()
                if view and view['certificate_height'] == height and view['observation']['historical'] == historical:
                    return view
                time.sleep(.03)
            self.fail(f'Terminal observer did not publish certificate {height} (historical={historical})')

        with patch.object(observation, 'observation_root', return_value=self.root), patch.object(runtime, '_poll', side_effect=poll):
            runtime._thread = Thread(target=runtime._watch, daemon=True)
            runtime._thread.start()
            try:
                first = await_certificate(7)
                advance.set()
                latest = await_certificate(8)
                self.assertEqual(latest['certified_transactions'], 12)
                self.assertEqual(latest['block_graph']['blocks'][0]['applied'], 12)
                self.assertEqual(latest['observation']['publisher_name'], first['observation']['publisher_name'])
                self.assertGreater(latest['observation']['publication_sequence'], first['observation']['publication_sequence'])
                disconnected = await_certificate(9, historical=True)
                self.assertEqual(disconnected['certified_transactions'], 15)
                self.assertTrue(late_poll_entered.wait(4))
            finally:
                service.close()

        self.assertFalse(list(self.root.glob('cli-*.json')))
        retained = observation.Reader(self.root).snapshot()
        self.assertTrue(retained['observation']['historical'])
        self.assertFalse(retained['node_ready'])
        self.assertEqual(retained['certificate_height'], 9)
        self.assertEqual(retained['certified_transactions'], 15)

    def test_held_owned_testnet_identity_rejects_explicit_selection_and_new_reader(self):
        first = self.publisher();held = self.publisher()
        first.publish(owned_testnet_body(0));held.publish(owned_testnet_body(2))
        reader = observation.Reader(self.root)
        source = self.held_testnet_source(reader)
        self.assertFalse(self.matches_held_testnet_source(observation.Reader(self.root), source))
        handle = next(row['handle'] for row in reader.view()['local_node_sources']['sources']
                      if row['label'] == 'Node A')
        reader.select_source(handle)
        self.assertFalse(self.matches_held_testnet_source(reader, source))
        explicit = self.held_testnet_source(reader)
        self.assertTrue(self.matches_held_testnet_source(reader, explicit))
        reader.select_source(handle)  # A new explicit selection invalidates even the same handle.
        self.assertFalse(self.matches_held_testnet_source(reader, explicit))

    def test_held_owned_testnet_identity_rejects_changed_or_malformed_frozen_fields(self):
        publisher = self.publisher();publisher.publish(owned_testnet_body())
        reader = observation.Reader(self.root);source = self.held_testnet_source(reader)
        changed = {'source_handle':'observation-'+'0'*32, 'reader_handle':'sources-'+'0'*32,
            'selection_revision':source['selection_revision']+1, 'publisher_pid':source['publisher_pid']+1,
            'publisher_started_at':source['publisher_started_at']+1,
            'publisher_name':f"cli-{source['publisher_pid']}-"+'0'*16+'.json',
            'node_index':0, 'node_key':'f'*64}
        for name, value in changed.items():
            with self.subTest(field=name):
                self.assertIs(self.matches_held_testnet_source(reader, dict(source, **{name:value})), False)
        malformed = [('selection_revision',True), ('publisher_pid',True), ('node_index',True),
            ('publisher_started_at',False), ('publisher_started_at',float('nan')),
            ('publisher_started_at',float('inf')), ('publisher_started_at',-1),
            ('publisher_started_at',10**400)]
        for name, value in malformed:
            with self.subTest(malformed=name, value=repr(value)):
                self.assertFalse(self.matches_held_testnet_source(reader, dict(source, **{name:value})))
        for value in (None, [], dict(source, extra=True), {k:v for k,v in source.items() if k!='node_key'}):
            with self.subTest(shape=type(value).__name__):
                self.assertFalse(self.matches_held_testnet_source(reader, value))
        for genesis, topology in (('c'*64,'b'*64), ('a'*64,'c'*64), ('A'*64,'b'*64)):
            with self.subTest(genesis=genesis, topology=topology):
                self.assertFalse(reader.matches_owned_testnet_source(source,
                    genesis_hash=genesis, topology_hash=topology))

    def test_held_owned_testnet_identity_rejects_replaced_or_missing_live_entries(self):
        now = time.monotonic()
        with patch.object(observation.time, 'monotonic', return_value=now) as clock:
            for change in ('publisher','node_key','node_index','genesis','topology','missing','stopped'):
                with self.subTest(change=change):
                    directory = Path(self.temporary.name)/change
                    publisher = self.publisher(directory);value = owned_testnet_body()
                    publisher.publish(value);reader = observation.Reader(directory)
                    source = self.held_testnet_source(reader)
                    clock.return_value += 1
                    if change == 'publisher':
                        publisher.close();self.publisher(directory).publish(value)
                    elif change == 'missing':
                        publisher.close()
                    else:
                        if change == 'node_key':value['node_key'] = 'c'*64
                        elif change == 'node_index':value['protocol_network']['local_testnet']['node_index'] = 0
                        elif change == 'genesis':
                            value['genesis_hash'] = 'c'*64
                            value['protocol_network']['local_testnet']['genesis_hash'] = 'c'*64
                        elif change == 'topology':value['protocol_network']['local_testnet']['topology_hash'] = 'c'*64
                        elif change == 'stopped':
                            value['state'] = 'STOPPED';value['lan']['state'] = 'STOPPED'
                        publisher.publish(value)
                    self.assertFalse(self.matches_held_testnet_source(reader, source))

    def test_held_owned_testnet_identity_rejects_historical_entry(self):
        now = time.monotonic()
        with patch.object(observation.time, 'monotonic', return_value=now) as clock:
            history = Path(self.temporary.name)/'testnet-history';history.mkdir()
            topology = {'schema':'gg.local-testnet.topology.v1', 'environment':'TESTNET',
                'genesis_hash':'a'*64, 'chain_id':'fixture-testnet'}
            encoded = json.dumps(topology, sort_keys=True, separators=(',', ':'),
                ensure_ascii=True, allow_nan=False).encode('ascii')
            topology_hash = hashlib.sha256(encoded).hexdigest()
            (history/'workspace.json').write_text(json.dumps({'schema':'gg.local-testnet.workspace.v1',
                'environment':'TESTNET', 'host':'127.0.0.1'}), encoding='utf-8')
            (history/'topology.json').write_text(json.dumps(topology), encoding='utf-8')
            value = owned_testnet_body()
            value['protocol_network']['local_testnet']['topology_hash'] = topology_hash
            value['protocol_network']['producer_progress']={'clock':'LOCAL_MONOTONIC_NS',
                'events':[{'stage':'PREPARING_WORK','monotonic_ns':'100'}]}
            publisher = self.publisher();publisher.publish(value)
            observation.retain_testnet_visualization(history, value)
            reader = observation.Reader(self.root, testnet_root=history)
            source = self.held_testnet_source(reader)
            self.assertTrue(reader.matches_owned_testnet_source(source,
                genesis_hash='a'*64, topology_hash=topology_hash))
            publisher.close();clock.return_value += 1
            retained=reader.view()['parallel_dag']
            self.assertNotIn('producer_progress',retained['protocol_network'])
            historical = retained['observation']
            self.assertTrue(historical['historical'])
            self.assertFalse(reader.matches_owned_testnet_source(source,
                genesis_hash='a'*64, topology_hash=topology_hash))
            historical_handle = dict(source, source_handle=historical['source_handle'])
            self.assertFalse(reader.matches_owned_testnet_source(historical_handle,
                genesis_hash='a'*64, topology_hash=topology_hash))

    def test_saved_capacity_result_survives_its_publisher_and_preserves_original_source(self):
        parent=Path(self.temporary.name)
        original=parent/'original';original.mkdir()
        trial=parent/'trial';trial.mkdir()
        self.root.mkdir()
        def retain(root,genesis,chain,counts):
            topology={'schema':'gg.local-testnet.topology.v1','environment':'TESTNET',
                'genesis_hash':genesis,'chain_id':chain}
            (root/'workspace.json').write_text(json.dumps({'schema':'gg.local-testnet.workspace.v1',
                'environment':'TESTNET','host':'127.0.0.1'}),encoding='utf-8')
            (root/'topology.json').write_text(json.dumps(topology),encoding='utf-8')
            value=owned_testnet_body()
            value.update(genesis_hash=genesis,chain_id=chain,certified_transactions=sum(counts),
                certified_blocks=len(counts),rejected_transactions=0)
            value['protocol_network']['local_testnet'].update(genesis_hash=genesis,
                topology_hash=hashlib.sha256(json.dumps(topology,sort_keys=True,separators=(',',':')).encode()).hexdigest())
            value['block_graph'].update(topology='SDK_CERTIFIED_DAG_SUMMARY_WINDOW',
                blocks=[{'hash':format(index,'064x'),'canonical_index':str(index),'certificate_height':'7',
                    'state':'SDK_CERTIFIED','canonical_membership_verified':True,
                    'transaction_count':count,'applied':count,'rejected':0} for index,count in enumerate(counts,1)])
            observation.retain_testnet_visualization(root,value)
            return value
        retain(original,'a'*64,'original-fixture',[98])
        live=retain(trial,'b'*64,'capacity-fixture',[5000,5000])
        observation.retain_capacity_visualization(self.root,trial)
        publisher=self.publisher();publisher.publish(live)
        reader=observation.Reader(self.root,testnet_root=original)
        active=reader.snapshot()['observation']
        self.assertFalse(active['historical'])
        with patch.object(observation.time,'monotonic',return_value=time.monotonic()+6):
            stale=reader.snapshot()['observation']
            self.assertNotEqual(stale['source_handle'],active['source_handle'])
            self.assertTrue(stale['stale'])
            self.assertTrue(stale['historical'])
        publisher.close()
        reader._last_check=0
        view=reader.view()
        self.assertEqual(view['parallel_dag']['certified_transactions'],10000)
        self.assertEqual(len(view['parallel_dag']['block_graph']['blocks']),2)
        self.assertTrue(view['parallel_dag']['observation']['historical'])
        self.assertFalse(view['parallel_dag']['node_ready'])
        choices=view['local_node_sources']['sources']
        old=next(row for row in choices if not row['capacity_report'])
        reader.select_source(old['handle'])
        self.assertEqual(reader.snapshot()['certified_transactions'],98)
        resumed=reader.select_source('automatic')
        self.assertEqual(resumed['local_node_sources']['selection'],'AUTOMATIC')
        self.assertEqual(resumed['parallel_dag']['certified_transactions'],10000)

        archive=self.root/observation.CAPACITY_HISTORY_NAME
        saved=archive.read_bytes()
        live['block_graph']['blocks'][1]['canonical_membership_verified']=False
        observation.retain_testnet_visualization(trial,live)
        with self.assertRaisesRegex(ValueError,'GG_NODE_OBSERVATION_CAPACITY_BLOCK'):
            observation.retain_capacity_visualization(self.root,trial)
        self.assertEqual(archive.read_bytes(),saved)

    def test_actual_foreground_cli_publishes_its_owned_node_for_desktop(self):
        base=Path(self.temporary.name)
        env=dict(os.environ,GG_TERMINAL_STATE_ROOT=str(base/'state'),
                 GG_TERMINAL_DATA_ROOT=str(base/'data'),XDG_DATA_HOME=str(base/'shared'),
                 GG_DATA_HOME=str(base/'windows'),PYTHONDONTWRITEBYTECODE='1')
        options={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        process=subprocess.Popen([sys.executable,'-X','utf8','-B','gg-cli.py','--foreground','--command',
            'lan.start label=CLI-bridge-fixture bind_host=127.0.0.1 port=0 allow_dag_transactions=true auto_produce=false'],
            cwd=Path(__file__).resolve().parents[1],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,**options)
        result=None
        try:
            reader=observation.Reader(base/'shared/goldgoblins/node-observations')
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                result=reader.snapshot()
                if result is not None:break
                if process.poll() is not None:
                    self.fail('Owned CLI exited: '+process.stderr.read(2048).decode('utf-8',errors='replace'))
                time.sleep(.1)
            self.assertIsNotNone(result,'CLI did not publish its own public node status')
            self.assertEqual(result['lan']['label'],'CLI-bridge-fixture')
            self.assertEqual(result['observation']['source'],'LOCAL_CLI')
            self.assertTrue(result['observation']['read_only'])
            self.assertEqual(result['lan']['state'],'PAIRING')
            self.assertEqual(result['transactions_validated'] if 'transactions_validated' in result else 0,0)
        finally:
            import psutil
            try:children=psutil.Process(process.pid).children(recursive=True)
            except psutil.NoSuchProcess:children=[]
            for child in reversed(children):
                try:child.terminate()
                except psutil.NoSuchProcess:pass
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=4)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=2)
            _,alive=psutil.wait_procs(children,timeout=2)
            for child in alive:
                try:child.kill()
                except psutil.NoSuchProcess:pass
            process.stderr.close()
        self.assertIsNone(observation.Reader(base/'shared/goldgoblins/node-observations').snapshot())


if __name__=='__main__':unittest.main()
