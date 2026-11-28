"""Finite RETURN proposal boundaries in public synthetic file trees only."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import desktop_operator, gg_testnet_plan_approval as proposal
from backend.test_artifact_budget import ArtifactBudget
from tests.test_testnet_plan_approval import FullPreparedFixture, pack


class ReturnPreparedFixture(FullPreparedFixture):
    """No real key, profile database, SDK, process or network input exists."""

    def __init__(self, root):
        super().__init__(root)
        old_activation = self.activation
        self.path = self.report/'PUBLIC-LIGHT-RETURN-PLAN-synthetic-fresh.json'
        self.task_path = self.report/self.path.name.replace('-PLAN-', '-TASK-', 1)
        self.activation = self.report/'PUBLIC-LIGHT-RETURN-PASSIVE-synthetic-fresh.json'
        self.plan['bindings'].pop(str(old_activation))
        sources = self.plan['sources']
        for name in proposal.RETURN_SOURCE_NAMES - proposal.FULL_SOURCE_NAMES:
            target = self.project/('backend/' + name + '.py')
            self.write(target, b'# synthetic public RETURN source; never imported\n')
            sources[target.relative_to(self.project).as_posix()] = self.digest(target)

        for name in proposal.RETURN_REPORT_INPUTS | proposal.RETURN_REPORT_JSON:
            target = self.report/name
            if not target.exists():
                self.write(target, b'{}\n')
            self.plan['bindings'][str(target)] = self.digest(target)

        task = self.plan['task']
        self.plan['originals']['LocalGovA'].update(count=1, nonce='1', hashes={'1': 'c'*64})
        task.update(schema=proposal.RETURN_TASK_SCHEMA,
            expected_sender=self.plan['originals']['LiveCliAccount01']['address'],
            expected_recipient=self.plan['originals']['LocalGovA']['address'],
            limits=copy.deepcopy(proposal.RETURN_LIMITS),
            paths={key: str(self.report/self.path.name.replace('-PLAN-', '-' + marker + '-', 1))
                for key, marker in proposal.RETURN_PATH_MARKERS.items()},
            transition=dict(sender_nonce_before='1', sender_nonce_after='2',
                sender_batches_before='2', sender_batches_after='3',
                recipient_nonce_before='1', recipient_nonce_after='1',
                recipient_batches_before='1', recipient_batches_after='1'))
        self.plan.update(schema=proposal.RETURN_SCHEMA, limits=copy.deepcopy(proposal.RETURN_LIMITS),
            scope=copy.deepcopy(proposal.RETURN_SCOPE), gui={'workspace': str(self.project)})

        tools = self.tools/'gg-consensus'
        wasm, runtime = tools/'verifier.wasm', tools/'wasm_exec.js'
        self.write(wasm, b'synthetic WASM bytes; not executable\n')
        self.write(runtime, b'// synthetic runtime; never loaded\n')
        light = tools/'light-manifest.json'
        self.write(light, pack(dict(schema='gg.consensus.light-build.v1',
            wasm_bytes=wasm.stat().st_size, wasm_sha256=self.digest(wasm),
            runtime_bytes=runtime.stat().st_size, runtime_sha256=self.digest(runtime))))
        self.plan['native'].update(light_receipt_path=str(light), light_receipt_sha256=self.digest(light))

        members = [dict(account_key=self.plan['originals']['LocalGov' + letter]['address'][2:],
            node_key=str(index + 4)*64, owner_peer_key=format(index + 8, 'x')*64,
            validator_key=chr(ord('a') + index)*64, power='1')
            for index, letter in enumerate('ABCD')]
        # All values are public structural fixtures, not signing keys/invites.
        member = members[0]
        producer = dict(body=dict(reward_account=member['account_key'],
            node_key=member['node_key'], owner_peer_key=member['owner_peer_key']))
        genesis = dict(protocol=dict(environment='TESTNET', committee={'members': members},
            initial_producers=[producer]), financial_accounts=dict(allocations=[
                {'address': row['account_key']} for row in members]))
        self.retarget_genesis(genesis)

        relay = self.network/'client-session/relay.json'
        self.write(relay, pack({'public_synthetic_relay': True}))
        relay_baseline = Path(task['paths']['relay_baseline'])
        self.write(relay_baseline, relay.read_bytes())
        self.plan['bindings'][str(relay_baseline)] = self.digest(relay_baseline)
        self.plan['relay_before_sha256'] = self.digest(relay)
        self.save()

    def retarget_genesis(self, genesis):
        """Keep all public pins coherent; no expected user identity is patched."""
        self.genesis = hashlib.sha256(pack(genesis)[:-1]).hexdigest()
        task, bindings = self.plan['task'], self.plan['bindings']
        task['genesis_hash'] = self.genesis
        identity = task['identity']
        pin = dict(genesis=genesis, genesis_hash=self.genesis)
        entry = json.loads(self.catalog.read_bytes())['connections'][0]
        entry['id'] = hashlib.sha256(json.dumps([self.genesis, identity['owner_profile'], identity['base_profile']],
            ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()[:24]
        entry['bootstrap'] = {'pin': pin}
        identity['replica_profile'] = 'Mode_' + entry['id'] + '_R'
        self.write(self.catalog, pack(dict(schema='gg.protocol.connections.v2', connections=[entry])))
        task['catalog_sha256'] = self.digest(self.catalog)
        self.write(self.template, pack(dict(genesis_hash=self.genesis,
            cli_address=task['expected_sender'], account_profile=identity['account_profile'])))
        public_cli_path = self.network/'client-session/cli-identity.json'
        public_cli = json.loads(public_cli_path.read_bytes())
        public_cli.update(genesis_hash=self.genesis, address=task['expected_sender'])
        self.write(public_cli_path, pack(public_cli))
        self.write(self.network/'client-session/cli-card.json', pack(dict(body=dict(
            schema='gg.protocol.client-card.v1', genesis_hash=self.genesis,
            owner_peer_key=identity['owner_key'], node_key=identity['base_node_key'], role='LIGHT'))))
        public_run_path = self.network/'client-session/cli-run/run.json'
        public_run = json.loads(public_run_path.read_bytes())
        public_run.update(bootstrap_path='bootstrap.json', settings_path='settings.json')
        self.write(public_run_path, pack(public_run))
        self.write(self.network/'client-session/cli-run/settings.json', pack(dict(
            host='127.0.0.1', port=21001, server_key='e'*64)))
        self.write(self.activation, pack(dict(identity=identity, preservation=task['preservation'],
            gui={'workspace': str(self.project)},
            replica=dict(expected_role='REPLICA', zero_voting_power_required=True))))
        producer = genesis['protocol']['initial_producers'][0]
        validators = [dict(body={**{key: value for key, value in member.items() if key != 'power'},
            'host': '127.0.0.1'}) for member in genesis['protocol']['committee']['members']]
        validator = validators[0]
        public_values = {
            'public/genesis-spec.json': genesis,
            'public/pin.json': pin,
            'public/producer-0.json': producer,
            'public/validator-0.json': validator,
            'public/node-0/bootstrap.json': dict(pin=pin, validator_invites=validators),
            'public/node-0/run.json': dict(owner_profile='LocalOwnerA', native_profile='LocalVoteA',
                account_profiles=['LocalGovA'], role='VALIDATOR',
                bootstrap_path='bootstrap.json', settings_path='settings.json'),
        }
        for name, value in public_values.items():
            self.write(self.network/name, pack(value))
        topology_path = self.network/'topology.json'
        topology = json.loads(topology_path.read_bytes())
        topology['nodes'][0].update(owner='LocalOwnerA', validator='LocalVoteA', plan='public/node-0/run.json')
        topology.update(genesis_hash=self.genesis,
            files={name: self.digest(self.network/name) for name in public_values})
        self.write(topology_path, pack(topology))
        self.write_forward_basis()
        targets = set(bindings) | {str(self.network/name) for name in public_values} | {str(self.activation)}
        for name in targets:
            bindings[name] = self.digest(Path(name))

    def write_forward_basis(self):
        """A coherent synthetic historical F lineage, never an executed run."""
        task = self.plan['task']
        native = {key: self.plan['native'][key] for key in proposal.FULL_NATIVE_KEYS}
        before = dict(schema='gg.gui-full-cli-payment-task.v1', genesis_hash=self.genesis,
            expected_sender=task['expected_recipient'], expected_recipient=task['expected_sender'],
            expected_index=0, amount_atomic='1', max_fee_atomic='516', native=native,
            source_binding=copy.deepcopy(self.plan['sources']))
        task_hash = hashlib.sha256(pack(before)).hexdigest()
        prior = lambda marker: self.report/('GUI-FULL-CLI-PAYMENT-' + marker + '-2026-11-18F.json')
        self.write(prior('PLAN'), pack(dict(schema=proposal.FULL_SCHEMA, task=before,
            task_sha256=task_hash, native=native, sources=before['source_binding'])))
        self.write(prior('RESULT'), pack(dict(schema='gg.private.gui-full-cli-execution.v1',
            state='PASS_GUI_FULLCLI_WARM_COLD', scratch_cleaned=True,
            job=dict(terminal=True, active_processes=0),
            controller=dict(state='PASS_GUI_FULLCLI_WARM_COLD', exact_gui_original_full_warm_cold=True))))
        request = dict(schema='gg.gui-payment-request.v1', phase='warm', genesis_hash=self.genesis,
            sender=task['expected_recipient'], recipient=task['expected_sender'], amount_atomic='1',
            index=0, nonce='0', max_fee_atomic='511', block='e'*64, transaction_id='d'*64)
        selector = {key: request[key] for key in ('block', 'index', 'transaction_id')}
        original = dict(nonce='0', selector=selector, signed_core_sha256='f'*64,
            signed_document_sha256='c'*64, signed_payment_sha256='b'*64,
            signed_max_fee_atomic='511', transaction_id='d'*64)
        receipt = dict(outcome='APPLIED', selector=selector, fee_atomic='511')
        for phase in ('warm', 'cold'):
            self.write(prior(phase.upper()), pack(dict(schema='gg.gui-full-cli-payment-proof.v1',
                phase=phase, state='SDK_VERIFIED_' + phase.upper() + '_FULL_APPLIED',
                task_sha256=task_hash, source_binding=before['source_binding'],
                request_binding=request, original_binding=original, receipt=receipt)))
        passive = json.loads(self.activation.read_bytes())
        passive['prior_forward'] = dict(schema='gg.public-light-return.prior-forward.v1',
            warm_path=str(prior('WARM')), warm_sha256=self.digest(prior('WARM')),
            cold_path=str(prior('COLD')), cold_sha256=self.digest(prior('COLD')),
            request=request, original_binding=original, receipt=receipt)
        self.write(self.activation, pack(passive))

    def save(self):
        if self.plan['schema'] != proposal.RETURN_SCHEMA:
            return super().save()
        self.plan['task_sha256'] = hashlib.sha256(pack(self.plan['task'])).hexdigest()
        self.plan['phases'] = {phase: hashlib.sha256(pack(dict(phase=phase,
            task=self.plan['task'], bindings=self.plan['bindings']))).hexdigest()
            for phase in ('baseline', 'warm', 'cold')}
        self.write(self.task_path, pack(self.plan['task']))
        self.write(self.path, pack(self.plan))


class ReturnPlanApprovalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-return-plan-')
        self.addCleanup(temporary.cleanup)
        self.budget = self.enterContext(ArtifactBudget(Path(temporary.name)))
        self.fixture = ReturnPreparedFixture(self.budget.path)
        self.enterContext(patch.multiple(proposal, PROJECT_ROOT=self.fixture.project,
            STATE_ROOT=self.fixture.state, TOOLS_ROOT=self.fixture.tools, DATA_HOME=self.fixture.data_home))
        self.original_plan = copy.deepcopy(self.fixture.plan)
        self.original_files = self.files()

    def files(self):
        return {path: path.read_bytes() for path in self.budget.path.rglob('*') if path.is_file()}

    def reset(self):
        for path, data in self.original_files.items():
            path.write_bytes(data)
        self.fixture.plan = copy.deepcopy(self.original_plan)

    def request(self):
        return proposal.approval_request(str(self.fixture.path))

    def test_prepared_return_proposes_ordinary_native_review_without_authority(self):
        before = self.files()
        with patch.object(desktop_operator.task_scoped_action_grant, 'runtime_authorize_effect',
                side_effect=AssertionError('a proposal cannot borrow an active grant')), \
                patch('subprocess.Popen', side_effect=AssertionError('no actor may start')), \
                patch('socket.create_connection', side_effect=AssertionError('no network may open')):
            value = self.request()
            command = desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path))
            self.assertEqual(proposal.return_plan_revision(str(self.fixture.path)), value['context'])
        self.assertEqual(value['context']['object_id'], 'local.dagoblin.public_light_return_plan')
        self.assertEqual(value['context']['provenance'], 'EXACT_LOCAL_TESTNET_PLAN')
        self.assertEqual(len(value['context']['sha256']), 64)
        for text in ('CLI', '1', '516', '900', '60', '512', '10'):
            self.assertIn(text, value['summary'])
        self.assertNotIn(str(self.fixture.report), value['summary'])
        self.assertNotIn(self.fixture.plan['preparation_authority_fingerprint'], value['summary'])
        self.assertEqual(command['risk_class'], 'GREEN')
        self.assertEqual(command['action_authority'], 'NONE')
        self.assertIsNone(command['task_scoped_authorization'])
        with self.assertRaises(desktop_operator.DesktopOperatorError):
            desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path), text='ja')
        self.assertEqual(before, self.files())
        self.budget.check_budget()

    def test_return_rejects_identity_counter_boolean_and_budget_mutations(self):
        self.request()
        mutations = [
            ('task_genesis', lambda p: p['task'].__setitem__('genesis_hash', '0'*64)),
            ('foreign_sender', lambda p: p['task'].__setitem__('expected_sender', '0x' + '0'*64)),
            ('foreign_recipient', lambda p: p['task'].__setitem__('expected_recipient', '0x' + '0'*64)),
            ('foreign_profile', lambda p: p['task']['identity'].__setitem__('account_profile', 'ForeignAccount')),
            ('boolean_index', lambda p: p['task'].__setitem__('expected_index', False)),
            ('boolean_counter', lambda p: p['task']['transition'].__setitem__('sender_nonce_after', True)),
            ('counter_leading_zero', lambda p: p['task']['transition'].__setitem__('sender_nonce_before', '01')),
            ('sender_nonce_delta', lambda p: p['task']['transition'].__setitem__('sender_nonce_after', '3')),
            ('sender_original_delta', lambda p: p['task']['transition'].__setitem__('sender_batches_after', '2')),
            ('recipient_nonce_delta', lambda p: p['task']['transition'].__setitem__('recipient_nonce_after', '2')),
            ('recipient_original_delta', lambda p: p['task']['transition'].__setitem__('recipient_batches_after', '2')),
            ('counter_overflow', lambda p: p['task']['transition'].__setitem__('sender_nonce_after', str(2**64))),
            ('foreign_output_path', lambda p: p['task']['paths'].__setitem__('warm', str(self.budget.path/'foreign.json'))),
            ('task_fee_cap', lambda p: p['task'].__setitem__('max_fee_atomic', '517')),
            ('source_hash', lambda p: p['sources'].__setitem__('backend/gg_protocol_payments.py', '0'*64)),
            ('native_hash', lambda p: p['native'].__setitem__('binary_sha256', '0'*64)),
        ]
        for field, value in (('total_seconds', 901), ('cleanup_reserved_seconds', 59),
                ('cohort_starts', 3), ('quorum', 2), ('new_payments', 2), ('max_fee_atomic', 517),
                ('confirm_calls', True), ('signature_calls', 2), ('submit_calls', 2),
                ('new_profiles', 1), ('new_keys', 1), ('new_genesis', 1), ('work_renewals', 1),
                ('recovery', 1), ('cancellations', 1), ('old_resends', 1),
                ('root_bytes', 1024**3 + 1), ('cli_native_bytes', 512*1024**2 + 1),
                ('scratch_bytes', 512*1024**2 + 1), ('minimum_free_bytes', 10*1024**3 - 1)):
            def change_limits(plan, field=field, value=value):
                plan['limits'][field] = value
                plan['task']['limits'][field] = value
            mutations.append(('budget_' + field, change_limits))
        for name, mutate in mutations:
            with self.subTest(boundary=name):
                self.reset()
                mutate(self.fixture.plan)
                # Recompute task and phase hashes: reject the changed meaning,
                # not merely a stale serialization digest.
                self.fixture.save()
                with self.assertRaises(proposal.TestnetPlanError):
                    self.request()
        self.reset()
        self.request()
        self.budget.check_budget()

    def test_return_rejects_replayed_outputs_and_current_source_drift(self):
        for marker in ('CLAIM', 'CONFIRM-CONSUMED', 'EXECUTION', 'RESULT', 'WARM', 'COLD', 'STARTUP'):
            target = self.fixture.report/self.fixture.path.name.replace('-PLAN-', '-' + marker + '-', 1)
            self.fixture.write(target, b'{}\n')
            try:
                with self.subTest(consumed_marker=marker):
                    with self.assertRaisesRegex(proposal.TestnetPlanError, 'ALREADY_CONSUMED'):
                        self.request()
            finally:
                target.unlink()
        source = self.fixture.project/'backend/gg_protocol_payments.py'
        source.write_bytes(source.read_bytes() + b'# unapproved source drift\n')
        for check in (self.request, lambda: proposal.return_plan_revision(str(self.fixture.path))):
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'FROZEN_INPUT_CHANGED'):
                check()
        self.reset()
        self.assertTrue(Path(self.fixture.plan['task']['paths']['relay_baseline']).is_file())
        self.request()
        self.budget.check_budget()

    def test_return_rejects_mainnet_changed_public_roles_native_bytes_and_private_paths(self):
        for boundary in ('mainnet', 'quorum_power'):
            self.reset()
            pin = json.loads((self.fixture.network/'public/pin.json').read_bytes())
            if boundary == 'mainnet':
                pin['genesis']['protocol']['environment'] = 'MAINNET'
            else:
                pin['genesis']['protocol']['committee']['members'][0]['power'] = '2'
            self.fixture.retarget_genesis(pin['genesis'])
            self.fixture.save()
            with self.subTest(coherent_public_boundary=boundary):
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'GENESIS_OR_TARGET_CHANGED'):
                    self.request()
        self.reset()
        public_run = self.fixture.network/'client-session/cli-run/run.json'
        run = json.loads(public_run.read_bytes())
        run['producer'] = True
        self.fixture.write(public_run, pack(run))
        self.fixture.plan['bindings'][str(public_run)] = self.fixture.digest(public_run)
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'GENESIS_OR_TARGET_CHANGED'):
            self.request()
        for name in ('verifier.wasm', 'wasm_exec.js'):
            self.reset()
            target = self.fixture.tools/'gg-consensus'/name
            target.write_bytes(target.read_bytes() + b'changed')
            with self.subTest(native_artifact=name):
                with self.assertRaises(proposal.TestnetPlanError):
                    self.request()
        self.reset()
        private = self.fixture.state/'private-authority.json'
        self.fixture.plan['bindings'][str(private)] = '0'*64
        self.fixture.save()
        original_raw = proposal._raw
        def public_only(path, *args, **kwargs):
            self.assertNotEqual(Path(path), private, 'private input must be rejected before open')
            return original_raw(path, *args, **kwargs)
        with patch.object(proposal, '_raw', side_effect=public_only):
            with self.assertRaises(proposal.TestnetPlanError):
                self.request()
        self.assertFalse(private.exists())
        self.reset()
        self.request()
        self.budget.check_budget()
