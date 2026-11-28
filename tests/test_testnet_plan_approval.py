"""Finite proposal validation and genuine chat approval in owned offline fixtures."""
from __future__ import annotations

import copy
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import psutil

from backend import desktop_operator, gg_testnet_plan_approval as proposal
from backend.test_artifact_budget import ArtifactBudget


def pack(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


class PreparedFixture:
    """Public, synthetic file tree: no keys, database, SDK or live app state."""
    def __init__(self, root, *, report_name='fixture'):
        self.project, self.state, self.tools = root/'project', root/'state', root/'tools'
        self.report = self.state/'implementation-output'/report_name
        self.network = self.state/'dagoblin-local-testnet'
        self.path = self.report/'GUI-CLI-PAYMENT-PLAN-2026-11-16.json'
        self.task_path = self.report/'GUI-CLI-PAYMENT-TASK-2026-11-16.json'
        self.template = self.report/'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-2026-11-16.json'
        self.genesis = '1'*64
        sources = {}
        for name in proposal.SOURCE_NAMES:
            relative = 'backend/'+name+'.py'
            target = self.project/relative
            self.write(target, b'# public synthetic source\n')
            sources[relative] = self.digest(target)
        paths = [self.project/name for name in ('main.py', 'startup.py', 'FILE-CATALOG.json', 'gg-desk',
            'qml/components/GGParallelDagDashboard.qml', 'qml/components/LocalTestnetPaymentPopup.qml')]
        paths += [self.network/name for name in proposal.ROOT_INPUTS]
        paths += [self.network/'client-session'/name for name in proposal.CLIENT_INPUTS]
        paths += [self.report/name for name in proposal.REPORT_INPUTS]
        for prefix in proposal.REPORT_JSON_PREFIXES:
            paths.append(self.report/(prefix + ('2026-11-16' if prefix.endswith('-') else '') + '.json'))
        self.public = self.network/'public/genesis-spec.json'
        paths.append(self.public)
        for target in paths:
            self.write(target, b'{}\n')
        self.write(self.template, pack(dict(genesis_hash=self.genesis,
            cli_address='synthetic-cli-public-address', account_profile='LiveCliAccount01')))
        self.write(self.network/'topology.json', pack(dict(environment='TESTNET', genesis_hash=self.genesis,
            nodes=[dict(account='LocalGov'+letter) for letter in 'ABCD'],
            files={'public/genesis-spec.json': self.digest(self.public)})))
        task = dict(schema='gg.gui-cli-payment-task.v1', cli_template_path=str(self.template),
            cli_template_sha256=self.digest(self.template), expected_index=0,
            expected_sender='synthetic-a-public-address', expected_recipient='synthetic-cli-public-address',
            genesis_hash=self.genesis, amount_atomic='1', max_fee_atomic='516', source_binding=sources,
            baseline_result_path=str(self.report/'GUI-CLI-PAYMENT-BASELINE-2026-11-16.json'))
        binary = self.tools/'gg-consensus/gg-consensus-node-fixture.exe'
        self.write(binary, b'not executable; never invoked\n')
        receipt = binary.parent/'build-manifest.json'
        self.write(receipt, pack(dict(schema='gg.consensus.build.v1', binary=binary.name,
            binary_sha256=self.digest(binary))))
        self.plan = dict(schema=proposal.SCHEMA, state='PREPARED_NOT_APPROVED', limits=copy.deepcopy(proposal.LIMITS),
            scope=copy.deepcopy(proposal.SCOPE), task=task, task_sha256='', sources=sources,
            bindings={str(target): self.digest(target) for target in paths},
            native=dict(binary=str(binary), binary_sha256=self.digest(binary), receipt_sha256=self.digest(receipt)),
            originals=dict(LocalGovA=dict(address=task['expected_sender']),
                LiveCliAccount01=dict(address=task['expected_recipient'])), cores={},
            gui=dict(created=psutil.Process().create_time(), handle=1, pid=os.getpid(), workspace=str(self.project)),
            preparation_authority_fingerprint='PRIVATE_FIXTURE_SENTINEL',
            preparation_existing_captures=['PRIVATE_FIXTURE_CAPTURE'], relay_before_sha256='2'*64,
            historical_basis='synthetic public fixture only', phases={})
        self.save()

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def save(self):
        self.plan['task_sha256'] = hashlib.sha256(pack(self.plan['task'])).hexdigest()
        self.plan['phases'] = {phase: hashlib.sha256(pack(dict(phase=phase,
            task=self.plan['task'], bindings=self.plan['bindings']))).hexdigest()
            for phase in ('baseline', 'gui-review', 'warm', 'cold')}
        self.write(self.task_path, pack(self.plan['task']))
        self.write(self.path, pack(self.plan))


class FullPreparedFixture(PreparedFixture):
    """Synthetic public FULL CLI plan; no database, signer or actor exists."""
    def __init__(self, root):
        super().__init__(root, report_name=proposal.FULL_REPORT_DIRECTORY)
        self.data_home = root/'data-home'
        self.path = self.report/proposal.FULL_PLAN_NAME
        self.task_path = self.report/self.path.name.replace('-PLAN-', '-TASK-', 1)
        self.activation = self.report/proposal.FULL_ACTIVATION
        self.catalog = self.data_home/'goldgoblins/protocol-connections/catalog.json'
        sources = self.plan['sources']
        for name in proposal.FULL_SOURCE_NAMES - proposal.SOURCE_NAMES:
            relative = 'backend/' + name + '.py'
            self.write(self.project/relative, b'# public synthetic FULL CLI source\n')
            sources[relative] = self.digest(self.project/relative)
        bindings = self.plan['bindings']
        del bindings[str(self.report/'DESKTOP-FEE-RESTART-PASSIVE-2026-11-16.json')]
        for target in [self.project/'gg-cli.py', self.report/'run_gui_full_cli_payment_acceptance.py',
                self.report/'gui_full_cli_acceptance.py']:
            self.write(target, b'# synthetic, never imported\n')
            bindings[str(target)] = self.digest(target)
        identity = dict(owner_profile='LiveCliOwner01', base_profile='LiveCliLight01',
            replica_profile='', account_profile='LiveCliAccount01', owner_key='3'*64,
            node_key='4'*64, base_node_key='5'*64)
        connection_id = hashlib.sha256(json.dumps([self.genesis, identity['owner_profile'], identity['base_profile']],
            ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()[:24]
        identity['replica_profile'] = 'Mode_' + connection_id + '_R'
        self.write(self.catalog, pack(dict(schema='gg.protocol.connections.v2', connections=[dict(id=connection_id,
            label='Synthetic public TESTNET', owner_profile=identity['owner_profile'], native_profile=identity['base_profile'],
            base_role='LIGHT', account_profiles=[identity['account_profile']],
            bootstrap=dict(pin=dict(genesis_hash=self.genesis)), endpoints=[], limits={})])))
        sender, recipient = '0x' + '6'*64, '0x' + '7'*64
        self.write(self.template, pack(dict(genesis_hash=self.genesis, cli_address=recipient,
            account_profile=identity['account_profile'])))
        self.write(self.network/'client-session/cli-identity.json', pack(dict(owner=identity['owner_profile'],
            profile=identity['base_profile'], account=identity['account_profile'], address=recipient,
            genesis_hash=self.genesis, peer_key=identity['base_node_key'], role='LIGHT', voting_authority=False)))
        self.write(self.network/'client-session/cli-run/run.json', pack(dict(owner_profile=identity['owner_profile'],
            native_profile=identity['base_profile'], account_profiles=[identity['account_profile']], role='LIGHT',
            producer=False, mining=None, pools=[], relay=None, account_submissions=[], pool_work=None)))
        native = dict(self.plan['native'], receipt_path=str(self.tools/'gg-consensus/build-manifest.json'))
        originals = {'LocalGov' + letter: dict(address=sender if letter == 'A' else '0x' + str(index)*64,
            count=0, nonce='0', hashes={}) for index, letter in enumerate('ABCD', 1)}
        originals[identity['account_profile']] = dict(address=recipient, count=2, nonce='1', hashes={'1': '8'*64, '2': '9'*64})
        preservation = dict(original_count=2, next_nonce='1', originals_sha256=originals[identity['account_profile']]['hashes'])
        task = dict(schema='gg.gui-full-cli-payment-task.v1', expected_index=0, expected_sender=sender,
            expected_recipient=recipient, genesis_hash=self.genesis, amount_atomic='1', max_fee_atomic='516',
            source_binding=sources, tools_root=str(self.tools/'gg-consensus'), identity=identity,
            catalog_path=str(self.catalog), catalog_sha256=self.digest(self.catalog),
            paths={key: str(self.report/self.path.name.replace('-PLAN-', '-' + marker + '-', 1))
                for key, marker in proposal.FULL_PATH_MARKERS.items()}, preservation=preservation,
            limits=copy.deepcopy(proposal.FULL_LIMITS), native=native)
        cores = {'LocalOwner' + letter: dict(schema_version=7, producer_tables=True, public_keys=['a'*64], cores={})
            for letter in 'ABC'}
        cores['LocalOwnerA']['cores']['1'*64] = dict(producer='a'*64, sequence=1, wire_hash='2'*64,
            wire_bytes=10, active_sha256='2'*64)
        cores['LocalOwnerA']['cores']['5'*64] = dict(producer='a'*64, sequence=2, wire_hash='6'*64,
            wire_bytes=10, active_sha256=None)
        task['native_a_active_cores'] = {identifier: copy.deepcopy(core)
            for identifier, core in cores['LocalOwnerA']['cores'].items() if core['active_sha256'] is not None}
        cores['LocalOwnerD'] = dict(schema_version=3, producer_tables=False, public_keys=['b'*64])
        cores['LocalOwnerC']['cores']['c'*64] = dict(producer='a'*64, sequence=72, wire_hash='d'*64,
            wire_bytes=10, active_sha256=None)
        cores['LocalOwnerC']['old_C72'] = dict(identifier='c'*64, marker='ATTEMPTED', work_sha256=None)
        self.plan.update(schema=proposal.FULL_SCHEMA, task=task, limits=copy.deepcopy(proposal.FULL_LIMITS),
            scope=copy.deepcopy(proposal.FULL_SCOPE), native=native, originals=originals, cores=cores,
            preparation_authority_fingerprint='e'*64, preparation_existing_captures=['f'*64])
        self.write(self.activation, pack(dict(identity=identity, preservation=preservation, gui=self.plan['gui'],
            replica=dict(expected_role='REPLICA', zero_voting_power_required=True))))
        for name in list(bindings) + [str(self.activation), str(self.catalog)]:
            bindings[name] = self.digest(Path(name))
        self.save()


class FiveWalletAccountHeadTests(unittest.TestCase):
    def test_live_recovery_validates_the_sealed_owner_store_without_reopening_it(self):
        from backend import gg_node_store as store
        from backend.gg_ed25519 import Keypair
        from backend.gg_protocol_producer import _core_digest

        with tempfile.TemporaryDirectory(prefix='gg-five-wallet-live-core-') as temporary, ArtifactBudget(Path(temporary)) as budget:
            data = budget.path
            owner = store.NodeProfile('LiveNode', directory=data/'dag-nodes')
            owner.root.mkdir(parents=True)
            signer = Keypair()
            owner_key = signer.pubkey().hex()
            producer, alternate, sender = '1'*64, '2'*64, '3'*64
            anchor = {'genesis_hash':'4'*64}
            raw = store.pack({'body':{'producer_key':producer, 'payments':[{'body':{'sender':sender, 'nonce':'3'}}]}})
            identifier = _core_digest(raw)
            digest = hashlib.sha256(raw).hexdigest()
            original_work = b'original-work-envelope'
            work_digest = hashlib.sha256(original_work).hexdigest()
            metadata = {
                'descriptor':store.pack({'public_keys':[owner_key, producer, alternate]}),
                'protocol_producer':store.pack(dict(anchor=anchor, owner_key=owner_key, producer_keys=[producer, alternate],
                    broadcast={identifier:'ATTEMPTED'}, work={identifier:work_digest})),
            }
            head = dict(binding=store._raw_metadata_binding(metadata))
            metadata['head'] = store.pack({'body':head, 'signature':signer.sign_message(store.HEAD_DOMAIN+store.pack(head)).hex()})
            row = {'owner':owner.name}
            invite = {'owner_peer_key':owner_key}
            wallet = dict(anchor=anchor, public_key=sender, payment_submissions={'queue':dict(
                first_nonce='3', end_nonce='4', state='ATTEMPTED', creator_attempt={'key':producer, 'until':'4'})})
            with closing(sqlite3.connect(owner.root/'node.sqlite3', isolation_level=None)) as db:
                db.execute('PRAGMA locking_mode=EXCLUSIVE')
                db.execute(f'PRAGMA application_id={store.APPLICATION_ID}')
                db.execute('CREATE TABLE metadata(name TEXT PRIMARY KEY,value BLOB)')
                db.execute('CREATE TABLE protocol_cores(producer TEXT,sequence INT,identifier TEXT,core BLOB,wire_hash TEXT,wire_bytes INT)')
                db.execute('CREATE TABLE protocol_work(identifier TEXT,wire BLOB)')
                db.executemany('INSERT INTO metadata VALUES(?,?)', metadata.items())
                db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?,?,?)', (producer,1,identifier,raw,digest,len(raw)))
                db.execute('INSERT INTO protocol_work VALUES(?,?)', (identifier,original_work))
                owner._db, owner._lease = db, object()
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'FIVE_WALLET_WALLET_BUSY'):
                    proposal._five_wallet_recovery_input(data, row, invite, wallet, (0,identifier))
                self.assertEqual(proposal._five_wallet_recovery_input(data, row, invite, wallet, (0,identifier), owner=owner),
                    (hashlib.sha256(metadata['head']).hexdigest(),digest,work_digest))
                db.execute('UPDATE protocol_work SET wire=?', (b'altered-work-envelope',))
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'FIVE_WALLET_RECOVERY_SOURCE'):
                    proposal._five_wallet_recovery_input(data, row, invite, wallet, (0,identifier), owner=owner)
                owner._db, owner._lease = None, None

    def test_live_reply_binds_the_exact_request_signer_and_validator(self):
        from backend.gg_ed25519 import Keypair

        owner, unrelated = Keypair(), Keypair()
        body = dict(request='1'*64, index=1, pid=os.getpid(),
            started=proposal._live_head_started(os.getpid()), digests=['a'*64])
        signed = dict(body=body, signature=owner.sign_message(proposal._LIVE_HEAD_DOMAIN + pack(body)).hex())
        key = owner.pubkey().hex()
        self.assertEqual(proposal._check_live_head_reply(signed, '1'*64, 1, key, 1), ['a'*64])
        for request, index, expected_key, length in (
            ('2'*64, 1, key, 1), ('1'*64, 2, key, 1),
            ('1'*64, 1, unrelated.pubkey().hex(), 1), ('1'*64, 1, key, 4),
        ):
            with self.subTest(index=index, length=length), self.assertRaises(ValueError):
                proposal._check_live_head_reply(signed, request, index, expected_key, length)
        body['digests'] = ['b'*64]
        with self.assertRaises(ValueError):
            proposal._check_live_head_reply(signed, '1'*64, 1, key, 1)
        body['started'] = 10**400
        with self.assertRaises(ValueError):
            proposal._check_live_head_reply(signed, '1'*64, 1, key, 1)

    def test_locked_cli_wallet_supplies_current_sealed_head_twice(self):
        from backend import gg_financial_account
        from backend.gg_ed25519 import Keypair

        with tempfile.TemporaryDirectory(prefix='gg-five-wallet-live-head-') as temporary, ArtifactBudget(Path(temporary)) as budget:
            root = budget.path / 'testnet'
            data = root / 'data' / 'goldgoblins'
            with patch.object(gg_financial_account, 'ROOT', data / 'financial-accounts'):
                wallet = gg_financial_account.AccountProfile.create('LiveWallet', label='Live validator wallet')
                self.addCleanup(wallet.close)
                signer = Keypair()
                owner = SimpleNamespace(name='LiveNode', root=data/'dag-nodes'/'LiveNode',
                    _lock=threading.RLock(), signers=lambda:(signer, []))
                pin = {'genesis_hash':'a'*64}
                with wallet._lock:
                    wallet._write({'anchor':pin})
                row = dict(owner=owner.name, validator='LiveValidator', account=wallet.name)
                invite = dict(owner_peer_key=signer.pubkey().hex(), account_key=wallet.public_address())
                fake_topology = SimpleNamespace(root=root, _bootstrap={'pin':pin}, _invites=[None, invite],
                    _load=lambda:{'nodes':[None,row]})
                node = SimpleNamespace(role='VALIDATOR', _node=object(), anchor=pin,
                    profile=SimpleNamespace(name=row['validator'], account_reference=lambda:{
                        'profile': wallet.name, 'public_key': invite['account_key']}))
                runtime = SimpleNamespace(node=node, owner=owner, _local_validator_index=1, _cancel=threading.Event(),
                    accounts={wallet.name:wallet})
                observation = {'node_ready':True, 'connection_state':'CONNECTED', 'genesis_hash':pin['genesis_hash']}
                stop = threading.Event()
                mailbox = budget.path/'mailbox'
                plan_root = root.parent/'implementation-output'/proposal.FULL_REPORT_DIRECTORY
                plan_root.mkdir(parents=True)
                plan_path = plan_root/'DAGOBLIN-FIVE-WALLET-RUN-Test.json'

                def listen():
                    while not stop.wait(.015):
                        proposal.publish_live_five_wallet_head(runtime, observation)

                def request(target=None):
                    plan = dict(schema=proposal.FIVE_WALLET_PLAN_SCHEMA, desktop_pid=os.getpid(),
                        genesis_hash=pin['genesis_hash'], duration_seconds=120, cpu_percent=20, gpu_percent=20)
                    if target is not None:
                        plan.update(schema=proposal.FIVE_WALLET_RECOVERY_SCHEMA,
                            recoveries=[dict(validator_index=1, producer_slot=target[0], core_id=target[1])])
                    raw = pack(plan)
                    plan_path.write_bytes(raw)
                    return proposal._request_live_five_wallet_heads(plan_path.name, hashlib.sha256(raw).hexdigest(),
                        os.getpid(), pin['genesis_hash'], [1], {1:target} if target is not None else {}, fake_topology._invites)[1]

                with patch.object(proposal, '_live_head_root', return_value=mailbox), patch(
                        'backend.gg_local_testnet_worker.LocalTestnetTopology', return_value=fake_topology):
                    worker = threading.Thread(target=listen)
                    worker.start()
                    try:
                        with self.assertRaisesRegex(proposal.TestnetPlanError, 'FIVE_WALLET_WALLET_BUSY'):
                            proposal._five_wallet_account_head(wallet.root/'account.sqlite3', None)
                        first = request()
                        self.assertEqual(first, [wallet._record_hash.hex()])
                        self.assertEqual(request(), first)
                        with wallet._lock:
                            wallet._write({'label':'Updated live wallet'})
                        self.assertNotEqual(request(), first)
                        # The very same handshake binds the v2 recovery target and its verified tuple.
                        target = (0, 'c'*64)
                        recovery_digests = ('d'*64, 'e'*64, 'f'*64)
                        with patch.object(proposal, '_five_wallet_recovery_input', return_value=recovery_digests) as read:
                            self.assertEqual(request(target), [wallet._record_hash.hex(), *recovery_digests])
                            self.assertEqual(read.call_args.args[-1], target)
                            self.assertIs(read.call_args.kwargs['owner'], owner)
                        self.assertEqual([path.name for path in mailbox.iterdir()], ['active.json'])
                    finally:
                        stop.set()
                        worker.join(4)
                        wallet.close()
                    self.assertFalse(worker.is_alive())

    def test_recovery_targets_require_one_exact_core_per_validator(self):
        first={'validator_index':1,'producer_slot':0,'core_id':'a'*64}
        second={'validator_index':2,'producer_slot':1,'core_id':'b'*64}
        self.assertEqual(proposal._five_wallet_recovery_targets([first,second],4),
            {1:(0,'a'*64),2:(1,'b'*64)})
        for rows in ([],[first,dict(first,core_id='b'*64)],[dict(first,producer_slot=True)],
                     [dict(first,validator_index=4)],[dict(first,core_id='*')]):
            with self.subTest(rows=rows),self.assertRaises(proposal.TestnetPlanError):
                proposal._five_wallet_recovery_targets(rows,4)

    def test_open_desktop_wallet_uses_its_exact_sealed_record(self):
        from backend import gg_financial_account

        with tempfile.TemporaryDirectory(prefix='gg-five-wallet-head-') as temporary, ArtifactBudget(Path(temporary)) as budget:
            with patch.object(gg_financial_account, 'ROOT', budget.path/'wallets'):
                account = gg_financial_account.AccountProfile.create('DesktopWallet', label='Desktop test wallet')
                wallet = account.root/'account.sqlite3'
                try:
                    with self.assertRaisesRegex(proposal.TestnetPlanError, 'FIVE_WALLET_WALLET_BUSY'):
                        proposal._five_wallet_account_head(wallet, None)
                    live_head = proposal._five_wallet_account_head(wallet, account)
                    # The same database bytes must bind the plan at capture and confirmation.
                    self.assertEqual(hashlib.sha256(live_head).digest(), account._record_hash)
                finally:
                    account.close()
                self.assertEqual(proposal._five_wallet_account_head(wallet, None), live_head)


class FullCliPlanApprovalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-full-cli-plan-')
        self.addCleanup(temporary.cleanup)
        self.budget = self.enterContext(ArtifactBudget(Path(temporary.name)))
        self.fixture = FullPreparedFixture(self.budget.path)
        self.enterContext(patch.multiple(proposal, PROJECT_ROOT=self.fixture.project,
            STATE_ROOT=self.fixture.state, TOOLS_ROOT=self.fixture.tools, DATA_HOME=self.fixture.data_home))

    def request(self):
        return proposal.approval_request(str(self.fixture.path), current_gui_pid=os.getpid())

    @contextmanager
    def foreign_owned(self, targets):
        """Model installer ownership without touching fixture ACLs or owners."""
        descriptors = {}
        original_open, original_owner = proposal.secure_open, proposal.owned_by_current_user
        def tracked_open(path, *args, **kwargs):
            descriptor = original_open(path, *args, **kwargs)
            descriptors[descriptor] = Path(path)
            return descriptor
        def ownership(value):
            if isinstance(value, int) and descriptors.get(value) in targets:
                return False
            return original_owner(value)
        with patch.object(proposal, 'secure_open', side_effect=tracked_open), \
                patch.object(proposal, 'owned_by_current_user', side_effect=ownership):
            yield

    def test_exact_full_proposal_is_readonly_sanitized_and_distinct_from_v1(self):
        before = {p: p.read_bytes() for p in self.budget.path.rglob('*') if p.is_file()}
        with patch.object(desktop_operator.task_scoped_action_grant, 'runtime_authorize_effect',
                side_effect=AssertionError('a public proposal cannot borrow authority')):
            value = self.request()
        self.assertEqual(value['context']['object_id'], 'local.dagoblin.gui_full_cli_payment_plan')
        self.assertNotIn(str(self.fixture.report), value['summary'])
        self.assertNotIn(self.fixture.plan['preparation_authority_fingerprint'], value['summary'])
        self.assertIn('högst fyra',value['summary'])
        self.assertIn('bevisat uteblivet klick',value['summary'])
        self.assertIn('Bekräftelse och transaktionssändning upprepas aldrig',value['summary'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.budget.path.rglob('*') if p.is_file()})
        self.budget.check_budget()

    def test_scope_phase_time_fee_and_action_budget_are_exact(self):
        for field, value in (('cli_phase_seconds', 361), ('total_seconds', 901), ('gui_payments', 2),
                ('max_fee_atomic', 517), ('cohort_starts', 3), ('confirm_clicks', True)):
            with self.subTest(field=field):
                self.fixture.plan['limits'][field] = value
                self.fixture.save()
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'SCOPE_INVALID'):
                    self.request()
                self.fixture.plan['limits'] = copy.deepcopy(proposal.FULL_LIMITS)
        exact_scope=copy.deepcopy(proposal.FULL_SCOPE)
        for scope in ([*exact_scope[:3],proposal.SCOPE[3],*exact_scope[4:]],
                      [value.replace('at most4 fresh admissions','at most5 fresh admissions') for value in exact_scope]):
            self.fixture.plan['scope']=scope
            self.fixture.save()
            with self.assertRaisesRegex(proposal.TestnetPlanError,'SCOPE_INVALID'):
                self.request()
        self.fixture.plan['scope']=exact_scope
        self.fixture.plan['scope'].append('Retry the payment')
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'SCOPE_INVALID'):
            self.request()

    def test_new_helper_source_and_catalog_are_frozen(self):
        for target in (self.fixture.report/'gui_full_cli_acceptance.py',
                self.fixture.project/'backend/windows_pty.py',
                self.fixture.project/'backend/local_node_observation.py', self.fixture.catalog):
            with self.subTest(target=target.name):
                original = target.read_bytes()
                target.write_bytes(original + b'changed')
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'FROZEN_INPUT_CHANGED'):
                    self.request()
                target.write_bytes(original)

    def test_full_reader_binding_is_required_without_expanding_v1_source_contract(self):
        self.assertIn('local_node_observation',proposal.FULL_SOURCE_NAMES)
        self.assertNotIn('local_node_observation',proposal.SOURCE_NAMES)
        self.request()
        self.fixture.plan['sources'].pop('backend/local_node_observation.py')
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError,'TASK_INVALID'):
            self.request()

    def test_only_exact_public_project_and_installed_native_files_allow_distributor_owner(self):
        targets = {self.fixture.project/name for name in self.fixture.plan['sources']}
        targets.update(Path(name) for name in self.fixture.plan['bindings'] if Path(name).is_relative_to(self.fixture.project))
        native = self.fixture.plan['native']
        targets.update({Path(native['receipt_path']), Path(native['binary'])})
        with self.foreign_owned(targets):
            self.assertEqual(self.request()['context']['object_id'], 'local.dagoblin.gui_full_cli_payment_plan')
            # The shared reader remains strict by default, even for source.
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'FILE_INVALID'):
                proposal._raw(self.fixture.project/'backend/action_task_continuity.py')

    def test_foreign_owned_plan_task_passive_catalog_and_network_public_inputs_stay_rejected(self):
        targets = [self.fixture.path, self.fixture.task_path, self.fixture.activation,
            self.fixture.catalog, self.fixture.network/'topology.json', self.fixture.public,
            self.fixture.report/'gui_full_cli_acceptance.py']
        for target in targets:
            with self.subTest(target=target.name), self.foreign_owned({target}):
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'FILE_INVALID'):
                    self.request()

    def test_missing_binding_is_rejected_even_with_recomputed_phase_hashes(self):
        del self.fixture.plan['bindings'][str(self.fixture.report/'gui_full_cli_acceptance.py')]
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'FROZEN_INPUT_MISSING'):
            self.request()

    def test_private_or_arbitrary_report_input_is_rejected_before_open(self):
        for target in (self.fixture.state/'private-authority.json', self.fixture.report/'unapproved.json',
                self.fixture.data_home/'goldgoblins/dag-nodes/owner/node.sqlite3'):
            with self.subTest(target=target.name):
                self.fixture.plan['bindings'][str(target)] = 'a'*64
                self.fixture.save()
                opened = []
                original_raw = proposal._raw
                def only_public(path, *args, **kwargs):
                    opened.append(path)
                    self.assertNotEqual(path, target, 'private target must never be opened')
                    return original_raw(path, *args, **kwargs)
                with patch.object(proposal, '_raw', side_effect=only_public):
                    with self.assertRaises(proposal.TestnetPlanError):
                        self.request()
                self.assertNotIn(target, opened)
                self.assertFalse(target.exists())
                del self.fixture.plan['bindings'][str(target)]

    def test_sender_recipient_replica_and_preservation_target_cannot_drift(self):
        mutations = [('expected_sender', '0x' + '0'*64), ('expected_recipient', '0x' + '0'*64)]
        for field, value in mutations:
            original = self.fixture.plan['task'][field]
            self.fixture.plan['task'][field] = value
            self.fixture.save()
            with self.assertRaises(proposal.TestnetPlanError):
                self.request()
            self.fixture.plan['task'][field] = original
        self.fixture.plan['task']['identity']['replica_profile'] = 'NewReplica'
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'GENESIS_OR_TARGET_CHANGED'):
            self.request()

    def test_pinned_preservation_and_passive_identity_are_required(self):
        self.fixture.plan['task']['preservation']['next_nonce'] = '2'
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'TASK_TARGET_INVALID'):
            self.request()
        self.fixture.plan['task']['preservation']['next_nonce'] = '1'
        self.fixture.plan['task']['identity']['node_key'] = '0'*64
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'PASSIVE_TARGET_CHANGED'):
            self.request()

    def test_old_a_active_core_binding_rejects_injection_omission_or_changed_bytes(self):
        original = copy.deepcopy(self.fixture.plan['task']['native_a_active_cores'])
        mutations = [
            {},
            {**original, '3'*64: copy.deepcopy(original['1'*64])},
            {**original, '5'*64: copy.deepcopy(self.fixture.plan['cores']['LocalOwnerA']['cores']['5'*64])},
            {'1'*64: dict(original['1'*64], wire_hash='4'*64, active_sha256='4'*64)},
            {'1'*64: dict(original['1'*64], sequence=True)},
        ]
        for binding in mutations:
            with self.subTest(binding=binding):
                self.fixture.plan['task']['native_a_active_cores'] = binding
                self.fixture.save()
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'NATIVE_ACTIVE_CORES_INVALID'):
                    self.request()
        self.fixture.plan['task']['native_a_active_cores'] = original
        self.fixture.save()
        self.assertEqual(self.request()['context']['object_id'], 'local.dagoblin.gui_full_cli_payment_plan')

    def test_every_output_path_is_an_exact_sibling(self):
        for name in proposal.FULL_PATH_MARKERS:
            original = self.fixture.plan['task']['paths'][name]
            self.fixture.plan['task']['paths'][name] = str(self.fixture.report/'arbitrary.json')
            self.fixture.save()
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'TASK_TARGET_INVALID'):
                self.request()
            self.fixture.plan['task']['paths'][name] = original

    def test_claim_confirmation_result_or_partial_phase_prevents_replay(self):
        for marker in ('CLAIM', 'CONFIRM-CONSUMED', 'RESULT', 'BASELINE', 'WARM', 'COLD', 'WARM-FINAL', 'REQUEST'):
            target = self.fixture.report/self.fixture.path.name.replace('-PLAN-', '-' + marker + '-', 1)
            target.write_bytes(b'{}\n')
            try:
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'ALREADY_CONSUMED'):
                    self.request()
            finally:
                target.unlink()

    def test_v1_schema_cannot_be_relabelled_as_full_plan_and_desktop_pin_remains_required(self):
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'DESKTOP_CHANGED'):
            proposal.approval_request(str(self.fixture.path), current_gui_pid=os.getpid() + 1)
        self.fixture.plan['schema'] = proposal.SCHEMA
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'SCOPE_INVALID'):
            self.request()

    def test_fresh_suffix_derives_a_distinct_plan_task_capture_and_all_outputs(self):
        self.fixture.path = self.fixture.report/'GUI-FULL-CLI-PAYMENT-PLAN-fresh-after-restart.json'
        self.fixture.task_path = self.fixture.report/self.fixture.path.name.replace('-PLAN-', '-TASK-', 1)
        activation = self.fixture.report/'DESKTOP-FULL-CLI-PASSIVE-fresh-after-restart.json'
        self.fixture.write(activation, self.fixture.activation.read_bytes())
        del self.fixture.plan['bindings'][str(self.fixture.activation)]
        self.fixture.plan['bindings'][str(activation)] = self.fixture.digest(activation)
        self.fixture.plan['task']['paths'] = {key: str(self.fixture.report/self.fixture.path.name.replace(
            '-PLAN-', '-' + marker + '-', 1)) for key, marker in proposal.FULL_PATH_MARKERS.items()}
        self.fixture.save()
        self.assertEqual(self.request()['plan_path'], str(self.fixture.path))

    def test_full_plan_alias_and_parent_traversal_are_rejected(self):
        alias = self.fixture.report/'plan-hardlink.json'
        try:
            os.link(self.fixture.path, alias)
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'FILE_INVALID'):
                self.request()
        finally:
            alias.unlink(missing_ok=True)
        self.fixture.plan['task']['paths']['warm'] = str(self.fixture.report/'..'/
            self.fixture.report.name/'GUI-FULL-CLI-PAYMENT-WARM-2026-11-17.json')
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'PATH_INVALID'):
            self.request()


class TestnetPlanApprovalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-testnet-plan-')
        self.addCleanup(temporary.cleanup)
        self.budget = self.enterContext(ArtifactBudget(Path(temporary.name)))
        self.fixture = PreparedFixture(self.budget.path)
        self.enterContext(patch.multiple(proposal, PROJECT_ROOT=self.fixture.project,
            STATE_ROOT=self.fixture.state, TOOLS_ROOT=self.fixture.tools))

    def request(self):
        return proposal.approval_request(str(self.fixture.path), current_gui_pid=os.getpid())

    def test_readonly_exact_proposal_is_sanitized_and_source_bound(self):
        before = {path: path.read_bytes() for path in self.budget.path.rglob('*') if path.is_file()}
        value = self.request()
        self.assertEqual(value['context']['object_id'], 'local.dagoblin.gui_cli_payment_plan')
        self.assertEqual(len(value['context']['sha256']), 64)
        self.assertNotIn('PRIVATE_FIXTURE', value['summary'])
        self.assertNotIn(str(os.getpid()), value['summary'])
        self.assertEqual(before, {path: path.read_bytes() for path in before})
        self.assertEqual(set(before), {path for path in self.budget.path.rglob('*') if path.is_file()})
        self.budget.check_budget()

    def test_fee_budget_or_scope_drift_is_rejected(self):
        for field, value in (('max_fee_atomic', 517), ('total_seconds', 901), ('cohort_starts', 3), ('gui_payments', 2)):
            with self.subTest(field=field):
                self.fixture.plan['limits'][field] = value
                self.fixture.save()
                with self.assertRaisesRegex(proposal.TestnetPlanError, 'SCOPE_INVALID'):
                    self.request()
                self.fixture.plan['limits'] = copy.deepcopy(proposal.LIMITS)

    def test_frozen_source_and_public_input_changes_are_rejected(self):
        for target in (self.fixture.project/'backend/desktop_operator.py', self.fixture.public):
            original = target.read_bytes()
            target.write_bytes(original+b'changed')
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'FROZEN_INPUT_CHANGED'):
                self.request()
            target.write_bytes(original)

    def test_missing_frozen_public_input_is_rejected_even_after_rehashing_plan(self):
        del self.fixture.plan['bindings'][str(self.fixture.public)]
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'FROZEN_INPUT_MISSING'):
            self.request()

    def test_arbitrary_private_input_path_is_rejected_before_reading(self):
        private = self.fixture.state/'private-authority.json'
        self.fixture.plan['bindings'][str(private)] = '3'*64
        self.fixture.save()
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'PATH_OUTSIDE_SCOPE'):
            self.request()
        self.assertFalse(private.exists())

    def test_plan_hardlink_or_outside_output_is_rejected(self):
        outside = self.budget.path/'outside.json'
        outside.write_bytes(self.fixture.path.read_bytes())
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'PATH_OUTSIDE_SCOPE'):
            proposal.approval_request(str(outside))
        linked = self.fixture.report/'GUI-CLI-PAYMENT-PLAN-linked.json'
        try:
            os.link(self.fixture.path, linked)
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'FILE_INVALID'):
                self.request()
        finally:
            # The negative fixture temporarily owns an invalid hardlink.
            # Remove its alias before ArtifactBudget's strict final check.
            linked.unlink(missing_ok=True)

    def test_duplicate_json_and_oversize_plan_are_rejected(self):
        self.fixture.path.write_bytes(b'{"schema":"one","schema":"two"}')
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'DUPLICATE_JSON'):
            self.request()
        self.fixture.path.write_bytes(b' '*(proposal.MAX_PLAN_BYTES+1))
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'FILE_INVALID'):
            self.request()

    def test_consumed_plan_or_changed_desktop_is_rejected(self):
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'DESKTOP_CHANGED'):
            proposal.approval_request(str(self.fixture.path), current_gui_pid=os.getpid()+1)
        marker = self.fixture.report/'GUI-CLI-PAYMENT-CLAIM-2026-11-16.json'
        marker.write_bytes(b'{}')
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'ALREADY_CONSUMED'):
            self.request()

    def test_started_five_wallet_plan_is_never_presented_again(self):
        report = self.fixture.state/'implementation-output'/proposal.FULL_REPORT_DIRECTORY
        report.mkdir(parents=True, exist_ok=True)
        path = report/'DAGOBLIN-FIVE-WALLET-RUN-fixture.json'
        path.write_bytes(b'{}')
        path.with_suffix('.STARTED').write_bytes(b'fixture')
        with self.assertRaisesRegex(proposal.TestnetPlanError, 'GG_TESTNET_PLAN_ALREADY_CONSUMED'):
            proposal.approval_request(str(path), current_gui_pid=os.getpid())

    def test_sender_or_output_target_cannot_drift(self):
        for field, value in (('expected_sender', 'wrong-sender'),
                ('baseline_result_path', str(self.budget.path/'elsewhere.json'))):
            original = self.fixture.plan['task'][field]
            self.fixture.plan['task'][field] = value
            self.fixture.save()
            with self.assertRaisesRegex(proposal.TestnetPlanError, 'TASK_TARGET_INVALID'):
                self.request()
            self.fixture.plan['task'][field] = original

    def test_proposal_transport_is_green_and_never_borrows_active_grant(self):
        with patch.object(desktop_operator.task_scoped_action_grant, 'runtime_authorize_effect',
                side_effect=AssertionError('proposal must not borrow authority')):
            command = desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path))
        self.assertEqual(command['risk_class'], 'GREEN')
        self.assertEqual(command['action_authority'], 'NONE')
        self.assertIsNone(command['task_scoped_authorization'])
        with self.assertRaises(desktop_operator.DesktopOperatorError):
            desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path), text='ja')


class TestnetPlanHumanInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='gg-plan-chat-input-')
        cls.environment = patch.dict(os.environ, dict(QT_QPA_PLATFORM='offscreen',
            GG_DATA_HOME=cls.temporary.name, GG_USER_HOME=cls.temporary.name,
            GG_DESKTOP_STATE_ROOT=str(Path(cls.temporary.name)/'state'),
            GG_DESKTOP_DATA_ROOT=str(Path(cls.temporary.name)/'data')))
        cls.environment.start()
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.temporary.cleanup()

    def setUp(self):
        import main
        from backend import live_mandate_store
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.terminal_grid import TerminalGrid
        from PySide6.QtCore import QObject
        self.main = main
        self.budget = self.enterContext(ArtifactBudget(Path(self.temporary.name)))
        self.fixture = PreparedFixture(self.budget.path)
        self.enterContext(patch.multiple(proposal, PROJECT_ROOT=self.fixture.project,
            STATE_ROOT=self.fixture.state, TOOLS_ROOT=self.fixture.tools))
        self.root = QObject()
        self.root.setProperty('engineTarget', 'GPT_TUI')
        self.bridge = main.ChatBridge(self.root, defer_startup=True)
        self.messages = []
        self.bridge._append = lambda *args: self.messages.append(args)
        self.bridge._task_ledger = main.control_contract.TaskLedger(self.budget.path/'ledger')
        self.store = self.bridge._live_mandate_store = live_mandate_store.MandateStore(self.budget.path/'mandates')
        self.store.initialize()
        self.host = ChatSurfaceHost.__new__(ChatSurfaceHost)
        QObject.__init__(self.host)
        self.host._sessions = {'ws.tui.gpt': dict(master=123, write_queue=bytearray(), write_notifier=None)}
        self.host._tui_input_lines = {}
        self.host._gpt_input_line = ''
        self.host._gpt_pending_local_commands = []
        self.host._gpt_capture_root = None
        self.host._gpt_capture_roots = ()
        self.host.set_tui_chat_line_handler(self.bridge._handle_tui_chat_line)
        self.host.set_testnet_plan_approval_handler(self.bridge._capture_testnet_plan_operation)
        self.host.walletCaptureToken = lambda: 0
        self.results = []
        self.host._desk_finish = lambda command, **fields: self.results.append(fields)
        self.host._gpt_tui_busy = lambda: (_ for _ in ()).throw(AssertionError('proposal must precede busy UI effect routing'))
        self.bridge._resident_chat = SimpleNamespace(_surface_host=self.host)
        self.writes = []
        self.enterContext(patch('backend.chat_surface_host._write_pty',
            side_effect=lambda _fd, data: self.writes.append(bytes(data)) or len(data)))
        self.grid = TerminalGrid()
        self.grid.dataProduced.connect(self.host.gptTuiWrite)
        self.addCleanup(self.close_host)

    def close_host(self):
        self.grid._stop_worker()
        self.grid.deleteLater()
        self.host._sessions.clear()
        self.host.deleteLater()
        self.app.processEvents()

    def pump(self, predicate=lambda: True):
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(.002)
        self.fail('offline Qt proposal fixture did not settle')

    def type_keys(self, text):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        for char in text:
            self.grid.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, ord(char.upper()), Qt.NoModifier, char))
        self.grid.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key_Return, Qt.NoModifier, '\r'))

    def propose(self):
        command = desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path))
        self.host._desk_start(command)
        self.assertTrue(self.results[-1]['ok'], self.messages)
        self.assertEqual(self.results[-1]['reason_code'], 'APPROVAL_REQUIRED')
        pending = next(reversed(self.bridge._pending_mandates.values()))
        self.assertEqual(pending['status'], 'WAITING_APPROVAL')
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'PENDING')
        self.assertIsNone(pending['task_scoped_authorization'])
        self.assertEqual(pending['local_testnet_plan'], str(self.fixture.path))
        return pending

    def test_proposal_is_pending_idempotent_and_never_injects_human_answer(self):
        pending = self.propose()
        self.propose()
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [pending])
        self.assertEqual(self.writes, [])
        self.assertNotIn('PRIVATE_FIXTURE', str(self.results))

    @unittest.skipUnless(os.name == 'nt', 'Windows path case aliases')
    def test_windows_case_alias_reuses_exact_pending_and_approved_plan(self):
        pending = self.propose()
        alias = str(self.fixture.path.parent).swapcase() + os.sep + self.fixture.path.name
        self.assertNotEqual(alias, str(self.fixture.path))
        self.assertEqual(Path(alias), self.fixture.path)
        capture = pending['request_capture_sha256']
        self.assertEqual(self.bridge._capture_testnet_plan_operation(alias)['status'], 'APPROVAL_REQUIRED')
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertIs(next(iter(self.bridge._pending_mandates.values())), pending)
        self.type_keys('ja')
        self.pump(lambda: pending['status'] != 'WAITING_APPROVAL')
        self.assertEqual(pending['status'], 'APPROVED_VALID', self.messages)
        self.assertEqual(self.bridge._capture_testnet_plan_operation(alias)['status'], 'APPROVED_VALID')
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertEqual(pending['request_capture_sha256'], capture)
        self.assertEqual(self.store.get(capture)['status'], 'APPROVED')

    def test_physical_ja_approves_exact_plan_without_web_flow_actor_or_motor_dispatch(self):
        pending = self.propose()
        self.bridge._tui_chat_context = lambda: ('@current', 'ws.file.different.2')
        with patch.object(self.bridge, '_dispatch_approved_chat_task', side_effect=AssertionError('no motor dispatch')):
            self.type_keys('ja')
            self.pump(lambda: pending['status'] != 'WAITING_APPROVAL')
        self.assertEqual(pending['status'], 'APPROVED_VALID', self.messages)
        self.assertEqual(pending['execution_state'], 'UNUSED')
        self.assertTrue(pending['operator_ready'])
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'APPROVED')
        self.assertTrue(Path(pending['task_scoped_runtime_scope_path']).is_relative_to(self.budget.path))
        self.assertNotIn('FLOW_BUDGET', str(pending['mandate_result']))
        self.assertEqual(self.bridge._capture_testnet_plan_operation(str(self.fixture.path))['status'], 'APPROVED_VALID')
        self.assertEqual(len(self.bridge._pending_mandates), 1)

    def test_five_wallet_capture_saves_the_scope_shown_in_chat(self):
        request = dict(summary=proposal.FIVE_WALLET_SUMMARY, plan_path=str(self.fixture.path),
            context=dict(object_id=proposal.FIVE_WALLET_OBJECT_ID, sha256='f'*64,
                source_path='(prepared-local-testnet-plan)', provenance='EXACT_LOCAL_TESTNET_PLAN'))
        with patch.object(self.bridge, '_testnet_plan_request', return_value=request):
            pending = self.propose()
            self.assertEqual(self.results[-1]['text'], proposal.FIVE_WALLET_SUMMARY)
            scope = pending['mandate_result']['approval_request']['approval_scope']['ready_core']['scope']
            self.assertEqual(scope[1:-1], list(proposal.FIVE_WALLET_SCOPE))
            self.assertNotIn('one new visible GUI payment', ' '.join(scope))
            self.type_keys('ja')
            self.pump(lambda: pending['status'] == 'APPROVED_VALID')
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'APPROVED')
        self.assertEqual(pending['execution_state'], 'UNUSED')

    def test_five_wallet_recovery_capture_needs_a_distinct_grant(self):
        request = dict(summary=proposal.FIVE_WALLET_RECOVERY_SUMMARY, plan_path=str(self.fixture.path),
            context=dict(object_id=proposal.FIVE_WALLET_RECOVERY_OBJECT_ID, sha256='e'*64,
                source_path='(prepared-local-testnet-plan)', provenance='EXACT_LOCAL_TESTNET_PLAN'))
        with patch.object(self.bridge, '_testnet_plan_request', return_value=request):
            pending = self.propose()
            self.assertEqual(self.results[-1]['text'], proposal.FIVE_WALLET_RECOVERY_SUMMARY)
            self.assertEqual(pending['status'], 'WAITING_APPROVAL')
            core = pending['mandate_result']['approval_request']['approval_scope']['ready_core']
            self.assertEqual(core['scope'][1:-1], list(proposal.FIVE_WALLET_RECOVERY_SCOPE))
            self.assertIn('payment cancellation and any resends or renewals outside the approved exact creator cores',
                core['forbidden_scope'])
            self.type_keys('ja')
            self.pump(lambda: pending['status'] == 'APPROVED_VALID')
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'APPROVED')

    def test_status_questions_do_not_create_a_new_gate_over_an_approved_task(self):
        import main

        pending = self.propose()
        self.type_keys('ja')
        self.pump(lambda: pending['status'] != 'WAITING_APPROVAL')
        self.assertEqual(pending['status'], 'APPROVED_VALID', self.messages)
        active = Path(pending['task_scoped_runtime_scope_path'])
        previous = active.read_bytes()
        questions = (
            'Har du ändrat koderna i dig då så att du kan fortsätta arbeta då!??!?!',
            'Bekräftar statusen att vi kan uppdatera filen?!',
            'Har ni hunnit uppdatera appen',
            'Did you update the source code',
        )
        for question in questions:
            with self.subTest(question=question):
                self.assertIsNone(main.parse_chat_action_request(question))
                self.assertFalse(self.bridge._handle_tui_chat_line('ws.tui.gpt', question))
                self.pump()
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [])
        self.assertEqual(active.read_bytes(), previous)
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'APPROVED')
        self.assertIsNone(main.parse_chat_action_request('Uppdatera filen lokalt!'))
        self.assertEqual(main.parse_chat_action_request('Publicera webbplatsen!')['risk_class'], 'RED')

    def test_plan_status_requires_its_own_still_active_approval(self):
        self.root.setProperty('engineTarget', 'GROK_TUI')
        plan = self.propose()
        self.type_keys('ja')
        self.pump(lambda: plan['status'] == 'APPROVED_VALID')
        with patch.object(self.bridge, '_dispatch_approved_chat_task'):
            self.bridge._handle_tui_chat_line('ws.tui.gpt', 'Uppdatera sidan på one.com')
            self.pump(lambda: bool(self.bridge._waiting_chat_native_mandates()))
            other = self.bridge._waiting_chat_native_mandates()[-1]
            self.type_keys('ja')
            self.pump(lambda: other['status'] == 'APPROVED_VALID')

        command = desktop_operator.make_command('REQUEST_TESTNET_APPROVAL', plan_path=str(self.fixture.path))
        self.host._desk_start(command)
        self.assertFalse(self.results[-1]['ok'])
        self.assertEqual(self.results[-1]['reason_code'], 'TESTNET_PLAN_ACTIVE_SCOPE_CHANGED')
        self.assertEqual(plan['status'], 'APPROVED_VALID')
        self.assertEqual(len(self.bridge._pending_mandates), 2)
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [])

    def test_programmatic_input_cannot_approve_plan(self):
        pending = self.propose()
        self.host.writeChatTerminal('ws.tui.gpt', 'ja\n')
        self.host.gptTuiTerminalReply('ja\r')
        self.pump()
        self.assertEqual(pending['status'], 'WAITING_APPROVAL')
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'PENDING')

    def test_changed_frozen_target_blocks_physical_ja_but_rejection_remains_possible(self):
        pending = self.propose()
        self.fixture.public.write_bytes(b'changed')
        self.type_keys('ja')
        self.pump(lambda: any(args[0] == 'GG SYSTEM' and args[1] == 'MANDATE'
            and args[4] == 'BLOCKED' and 'GG_TESTNET_PLAN_FROZEN_INPUT_CHANGED' in args[2]
            for args in self.messages))
        # Failed revalidation keeps this exact pending request rejectable;
        # a BLOCKED notice, rather than a status change, records the refusal.
        self.assertEqual(pending['status'], 'WAITING_APPROVAL')
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'PENDING')
        self.assertIsNone(pending['task_scoped_authorization'])
        self.assertIsNone(pending['task_scoped_runtime_scope_path'])
        self.assertIsNone(pending['approval_receipt'])
        self.type_keys('nej')
        self.pump(lambda: pending['status'] != 'WAITING_APPROVAL')
        self.assertEqual(pending['status'], 'REJECTED', self.messages)
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'REJECTED')

    def test_physical_no_rejects_even_after_input_drift(self):
        pending = self.propose()
        self.fixture.public.write_bytes(b'changed')
        self.type_keys('nej')
        self.pump(lambda: pending['status'] != 'WAITING_APPROVAL')
        self.assertEqual(pending['status'], 'REJECTED', self.messages)
        self.assertEqual(self.store.get(pending['request_capture_sha256'])['status'], 'REJECTED')

    def test_local_work_creates_no_chat_approval(self):
        for instruction in ('Vad menar du med lokal fil?', 'Ändra filen i projektet lokalt',
                            'Fixa nätverket och kör om femnodsprovet'):
            self.assertFalse(self.bridge._handle_tui_chat_line('ws.tui.gpt', instruction))
        self.pump()
        self.assertEqual(self.bridge._pending_mandates, {})

    def test_same_chat_action_keeps_one_approval_through_repeated_messages(self):
        self.root.setProperty('engineTarget', 'GROK_TUI')
        action = 'Uppdatera sidan på one.com'
        with patch.object(self.bridge, '_show_tui_notice') as notice, patch.object(
            self.bridge._resident_chat, 'submit', create=True, return_value=True
        ) as dispatch:
            self.assertFalse(self.bridge._handle_tui_chat_line('ws.tui.gpt', action))
            self.pump(lambda: notice.call_count == 1)
            pending = next(iter(self.bridge._pending_mandates.values()))
            self.assertFalse(self.bridge._handle_tui_chat_line('ws.tui.gpt', action))
            self.pump(lambda: notice.call_count == 2)
            self.assertIn('väntar', notice.call_args.args[1])

            self.type_keys('ja')
            self.pump(lambda: pending['status'] == 'APPROVED_VALID')
            self.assertEqual(pending['execution_state'], 'DISPATCHED')
            pointer = Path(pending['task_scoped_runtime_scope_path'])
            original_pointer = pointer.read_bytes()
            count = notice.call_count
            self.assertFalse(self.bridge._handle_tui_chat_line('ws.tui.gpt', action))
            self.pump(lambda: notice.call_count > count)
            self.assertIn('redan godkänd', notice.call_args.args[1])

        dispatch.assert_called_once()
        self.assertEqual(pointer.read_bytes(), original_pointer)
        self.assertEqual(len(self.bridge._pending_mandates), 1)
        self.assertEqual(sum(message[1] == 'APPROVAL_REQUIRED' for message in self.messages), 1)

        with patch.object(self.bridge, '_active', return_value=False), patch.object(
            self.bridge._resident_chat, 'submit', create=True, return_value=True
        ) as followup:
            self.assertTrue(self.bridge._resume_chat_native_task(
                'prova igen', pending['context_reference'], pending['workspace_object_id']))
        followup.assert_called_once()
        prompt = followup.call_args.args[0]['prompt']
        self.assertIn('prova igen', prompt)
        self.assertNotIn(action, prompt)
        self.assertEqual(pointer.read_bytes(), original_pointer)
        self.assertEqual(self.bridge._waiting_chat_native_mandates(), [])

    def test_repeat_does_not_reactivate_another_tasks_approval(self):
        self.root.setProperty('engineTarget', 'GROK_TUI')
        action = 'Uppdatera sidan på one.com'
        with patch.object(self.bridge, '_show_tui_notice') as notice, patch.object(
            self.bridge, '_dispatch_approved_chat_task'
        ) as dispatch:
            for instruction in (action, 'Publicera webbplatsen'):
                self.bridge._handle_tui_chat_line('ws.tui.gpt', instruction)
                self.pump(lambda: bool(self.bridge._waiting_chat_native_mandates()))
                pending = self.bridge._waiting_chat_native_mandates()[-1]
                self.type_keys('ja')
                self.pump(lambda: pending['status'] == 'APPROVED_VALID')

            pointer = Path(pending['task_scoped_runtime_scope_path'])
            current_pointer = pointer.read_bytes()
            count = notice.call_count
            self.bridge._handle_tui_chat_line('ws.tui.gpt', action)
            self.pump(lambda: notice.call_count > count)
            self.assertNotIn('redan godkänd', notice.call_args.args[1])

        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(pointer.read_bytes(), current_pointer)
        self.assertEqual(len(self.bridge._pending_mandates), 2)


if __name__ == '__main__':
    unittest.main()
