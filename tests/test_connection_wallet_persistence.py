"""Real disposable protected wallets/catalogues; node transport is a seam.

The signed bootstrap/card fixture retains its existing native-genesis-review
seam. Wallet policy/account proofs and unsigned registration review are explicit
seams here: no certificate, registration, node, listener or send is produced.
"""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_consensus_profile as validators, gg_observer_profile as observers
from backend import gg_financial_account as accounts, gg_node_store as nodes
from backend import gg_protocol_connections as connections, gg_protocol_provisioning as provisioning
from backend import gg_protocol_runtime as runtime, gg_protocol_setup as setup
from backend import gg_protocol_wallets as wallets, portable_wallet_vault as vault
from backend.test_artifact_budget import ArtifactBudget
from tests import test_protocol_operator_setup as operators
from tests.test_protocol_integrated_profiles import public_protocol_pin


class ConnectionWalletPersistenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-connection-wallet-')
        self.addCleanup(temporary.cleanup)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.budget = self.stack.enter_context(ArtifactBudget(Path(temporary.name)))
        root = self.budget.path
        for module, directory in ((nodes, 'owners'), (validators, 'validators'),
                                  (accounts, 'accounts'), (observers, 'observers')):
            self.stack.enter_context(patch.object(module, 'ROOT', root/directory))
        self.stack.enter_context(vault.session('PUBLIC disposable connection wallet fixture password'))
        fixture = operators.ProtectedOperatorWorkflowTests()
        fixture.root = root
        fixture.files = root/'public'
        fixture.files.mkdir()
        fixture.native_reviews = []
        fixture.private_seeds = []
        self.fixture = fixture
        self.stack.enter_context(patch.object(provisioning, 'validate_pin_native', side_effect=fixture.native_review))
        self.stack.enter_context(patch.object(runtime.OwnedProtocolNode, 'start',
            side_effect=AssertionError('wallet discovery started a native actor')))
        self.stack.enter_context(patch.object(runtime.LightProtocolNode, 'start',
            side_effect=AssertionError('wallet discovery started a Light connection')))
        self.stack.enter_context(patch.object(runtime, 'ProofTransportServer',
            side_effect=AssertionError('wallet discovery started a relay')))
        self.bundle = fixture.ceremony()
        fixture.phone()
        options = fixture.put('wallet-options.json', {'account_profiles':['PhoneAccount']})
        fixture.step('protocol.start_plan', owner_profile='PhoneOwner', profile='PhoneClient', role='LIGHT',
            bootstrap_path=fixture.path('bootstrap.json'), endpoint_path=fixture.path('relay-endpoint.json'),
            options_path=options, output_dir=fixture.path('saved-start'))
        self.config = fixture.read('saved-start/run.json')
        self.endpoint = fixture.read('relay-endpoint.json')
        self.controller = self.new_controller()
        self.connect(self.controller)

    def new_controller(self):
        controller = runtime.ProtocolRuntime()
        def close():
            # The test node contains no native resources; the actual protected
            # profiles and connection TemporaryDirectory use normal cleanup.
            controller.node = None
            controller.close()
        self.addCleanup(close)
        return controller

    def connect(self, controller):
        original = controller.dispatch
        runs = []
        def dispatch(command, args):
            if command != 'protocol.run':
                return original(command, args)
            config = setup.read_public(args['path'])
            runs.append(config)
            for name in config['account_profiles']:
                original('protocol.account_open', {'profile':name})
                controller.accounts[name].bind(self.bundle['pin'])
            return {'state':'TEST_TRANSPORT_SEAM_ONLY'}
        with patch.object(controller, 'dispatch', side_effect=dispatch):
            connections.connect(controller, {'role':'LIGHT'})
        controller.node = SimpleNamespace(owner=controller.owner,
            profile=controller.replicas[runs[0]['native_profile']], anchor=deepcopy(self.bundle['pin']),
            role='LIGHT', binary=None, _stamp=None, _node=object(), selected_proof=Mock())
        controller._account_views = []  # Normally initialized by the real node-start observer.
        return runs[0]

    def wallet(self, name, *, pin=None):
        account = accounts.AccountProfile.create(name, label='Disposable discovery wallet')
        self.controller.accounts[name] = account
        account.bind(self.bundle['pin'] if pin is None else pin)
        return account

    def prepare(self, name):
        node = self.controller.node
        with ExitStack() as stack:
            stack.enter_context(patch.object(wallets, '_policy', return_value=(node, {}, {'active':True})))
            stack.enter_context(patch.object(wallets, '_capabilities'))
            stack.enter_context(patch.object(wallets.financial, 'verify_account',
                return_value={'financial_account_exists':False}))
            stack.enter_context(patch.object(accounts.AccountProfile, 'remember_account'))
            stack.enter_context(patch.object(wallets.operations, 'make_wallet_registration_intent', return_value={}))
            stack.enter_context(patch.object(accounts.AccountProfile, 'review_wallet_registration', return_value=object()))
            return wallets.prepare(self.controller, {'profile':name})

    def test_closed_existing_wallet_is_discovered_then_opened_by_exact_pin_and_address(self):
        original_choices=self.controller.dispatch('protocol.wallet_saved',{})['profiles']
        account=self.wallet('SavedWallet')
        address=account.public_address()
        account.close();self.controller.accounts.pop(account.name)
        foreign=self.wallet('ForeignWallet',pin=public_protocol_pin())
        self.assertNotEqual(foreign.anchor(),self.bundle['pin'])
        foreign_address=foreign.public_address()
        foreign.close();self.controller.accounts.pop(foreign.name)
        unbound=accounts.AccountProfile.create('UnboundWallet',label='Unbound')
        unbound.close()

        with patch.object(accounts.vault,'crypt',side_effect=AssertionError('listing decrypted a wallet')):
            choice=self.controller.dispatch('protocol.wallet_saved',{})
        self.assertEqual(choice['profiles'],original_choices+[{'profile':'SavedWallet',
            'label':'Disposable discovery wallet','address':'0x'+address}])
        self.assertNotIn(account.name,self.controller.accounts)
        args={'profile':account.name,'address':'0x'+address,'genesis_hash':self.bundle['pin']['genesis_hash']}
        with patch.object(wallets,'_fresh',return_value={}), \
                patch.object(accounts.vault,'crypt',side_effect=AssertionError('wrong wallet was decrypted')):
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_SAVED_SOURCE_CHANGED'):
                self.controller.dispatch('protocol.wallet_open_saved',{**args,'genesis_hash':'b'*64})
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_SAVED_SOURCE_CHANGED'):
                self.controller.dispatch('protocol.wallet_open_saved',{**args,'address':'0x'+foreign_address})
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_SAVED_SOURCE_CHANGED'):
                self.controller.dispatch('protocol.wallet_open_saved',{**args,'profile':foreign.name,'address':'0x'+foreign_address})
        self.assertNotIn(account.name,self.controller.accounts)
        def retarget(*args,**kwargs):
            self.controller.node._node=object()
            return {}
        with patch.object(wallets,'_fresh',return_value={}), \
                patch.object(self.controller.node,'selected_proof',side_effect=retarget):
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_SAVED_SOURCE_CHANGED'):
                self.controller.dispatch('protocol.wallet_open_saved',args)
        self.assertNotIn(account.name,self.controller.accounts)
        with patch.object(wallets,'_fresh',return_value={}), \
                patch.object(accounts.AccountProfile,'remember_account',
                    return_value={'account_exists':True,'certificate_height':12}), \
                patch.object(accounts.AccountProfile,'sign_operation',side_effect=AssertionError('wallet opening signed')):
            result=self.controller.dispatch('protocol.wallet_open_saved',args)
        self.assertEqual(result['state'],'REGISTERED_EXISTING')
        self.assertEqual(self.controller.accounts[account.name].public_address(),address)
        self.assertEqual(self.controller.accounts[account.name].batch_count(),0)
        self.assertEqual(self.controller.dispatch('protocol.wallet_saved',{})['profiles'],original_choices)
        self.budget.check_budget()

    def test_cancelled_review_wallet_is_reopened_by_the_normal_connection_without_registration(self):
        def proof(*args, **kwargs):
            account = self.controller.accounts['CancelledWallet']
            self.assertEqual(account.anchor(), self.bundle['pin'])
            self.assertIn(account.name, connections.read_catalog()['connections'][0]['account_profiles'])
            return {}
        self.controller.node.selected_proof.side_effect = proof
        result = self.prepare('CancelledWallet')
        account = self.controller.accounts['CancelledWallet']
        address = account.public_address()
        self.assertEqual(account.batch_count(), 0)
        cancelled = wallets.dispatch(self.controller, 'protocol.wallet_cancel', {'review_id':result['review_id']})
        self.assertFalse(cancelled['registration_submitted'])
        self.assertNotIn(account.name, self.controller.accounts)
        self.assertTrue(accounts.profile_path(account.name).is_dir())
        self.controller.node = None
        self.controller.close()
        cold = self.new_controller()
        config = self.connect(cold)
        self.assertIn(account.name, config['account_profiles'])
        reopened = cold.accounts[account.name]
        self.assertEqual(reopened.public_address(), address)
        self.assertEqual(reopened.batch_count(), 0)
        self.assertEqual(reopened._body['operation_submissions'], {})
        self.assertFalse(config['producer'])
        self.assertFalse(config['account_submissions'])
        self.assertIsNone(config['mining'])
        self.assertFalse(getattr(cold, '_wallet_prepared', {}))
        self.budget.check_budget()

    def test_manual_runs_and_foreign_or_detached_bindings_never_attach_a_wallet(self):
        account = self.wallet('BoundWallet')
        before = (connections.root()/'catalog.json').read_bytes()
        selection = self.controller._connection_selection
        files = self.controller._connection_files
        self.controller._connection_selection = None
        self.assertIsNone(connections.remember_wallet(self.controller, account))
        self.controller._connection_selection = selection
        self.controller._connection_files = None
        self.assertIsNone(connections.remember_wallet(self.controller, account))
        self.controller._connection_files = files
        self.assertEqual((connections.root()/'catalog.json').read_bytes(), before)
        foreign = deepcopy(self.config)
        foreign.update(owner_profile='Owner0', native_profile='Validator0')
        foreign_id = connections.remember(foreign, self.bundle, self.endpoint)
        baseline = (connections.root()/'catalog.json').read_bytes()
        self.controller._connection_selection = dict(selection, connection_id=foreign_id)
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CONNECTION_WALLET_BINDING'):
            connections.remember_wallet(self.controller, account)
        self.controller._connection_selection = selection
        self.controller.accounts.pop(account.name)
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CONNECTION_WALLET_BINDING'):
            connections.remember_wallet(self.controller, account)
        self.controller.accounts[account.name] = account
        other_pin = public_protocol_pin()
        other = self.wallet('OtherNetworkWallet', pin=other_pin)
        self.controller.node.anchor = other_pin
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CONNECTION_WALLET_BINDING'):
            connections.remember_wallet(self.controller, other)
        self.controller.node.anchor = deepcopy(self.bundle['pin'])
        account.close()
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_CONNECTION_WALLET_BINDING'):
            connections.remember_wallet(self.controller, account)
        self.assertEqual((connections.root()/'catalog.json').read_bytes(), baseline)
        self.assertNotIn(account.name, setup.read_public(str(connections.root()/'catalog.json'))['connections'][1]['account_profiles'])
        self.assertNotEqual(before, baseline)  # Only the explicit foreign plan was added.

    def test_catalog_failure_keeps_the_same_created_key_and_retry_is_idempotent(self):
        node = self.controller.node
        with patch.object(connections, 'write_catalog', side_effect=OSError('disposable persistence failure')):
            with self.assertRaises(OSError):
                self.prepare('RetainedWallet')
        account = self.controller.accounts['RetainedWallet']
        address = account.public_address()
        node.selected_proof.assert_not_called()
        self.assertTrue(accounts.profile_path(account.name).is_dir())
        with patch.object(accounts.AccountProfile, 'create', side_effect=AssertionError('must reuse retained key')):
            result = self.prepare(account.name)
        self.assertEqual(result['state'], 'REVIEW')
        self.assertIs(self.controller.accounts[account.name], account)
        self.assertEqual(account.public_address(), address)
        self.assertEqual(account.batch_count(), 0)
        before = (connections.root()/'catalog.json').read_bytes()
        with patch.object(connections, 'write_catalog', side_effect=AssertionError('idempotent attachment wrote again')):
            connections.remember_wallet(self.controller, account)
        self.assertEqual((connections.root()/'catalog.json').read_bytes(), before)

    def test_account_caps_refuse_attachment_and_plan_merge_without_dropping_names_or_keys(self):
        account = self.wallet('OverCapWallet')
        with connections.locked() as directory:
            catalog = connections.read_catalog()
            catalog['connections'][0]['account_profiles'] = ['PhoneAccount']+['Saved'+str(i) for i in range(15)]
            connections.write_catalog(directory, catalog)
        before = (connections.root()/'catalog.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT'):
            connections.remember_wallet(self.controller, account)
        incoming = deepcopy(self.config)
        incoming['account_profiles'] = [account.name]
        with self.assertRaisesRegex(ValueError, 'GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT'):
            connections.remember(incoming, self.bundle, self.endpoint)
        self.assertEqual((connections.root()/'catalog.json').read_bytes(), before)
        self.assertIs(self.controller.accounts[account.name], account)
        account._check()
        self.assertEqual(account.batch_count(), 0)

    def test_reimporting_the_original_operator_plan_preserves_attached_wallets(self):
        account = self.wallet('AttachedWallet')
        identity = connections.remember_wallet(self.controller, account)
        original = deepcopy(self.config)
        self.assertNotIn(account.name, original['account_profiles'])
        self.assertEqual(connections.remember(original, self.bundle, self.endpoint), identity)
        self.assertEqual(connections.remember(original, self.bundle, self.endpoint), identity)
        catalog = connections.read_catalog()
        self.assertEqual(len(catalog['connections']), 1)
        self.assertEqual(catalog['connections'][0]['account_profiles'], ['PhoneAccount', account.name])
        self.assertEqual(self.config, original)


if __name__ == '__main__':
    unittest.main()
