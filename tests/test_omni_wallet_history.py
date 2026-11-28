from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from solders.pubkey import Pubkey
from solders.signature import Signature

from backend import omni_assets as store, omni_rpc, omni_wallet_history as history
from backend.crypto_pump_accounts import TOKEN_PROGRAM, derive_ata


def public_key(number):
    return str(Pubkey.from_bytes(bytes([number]) * 32))


def signature(number):
    return str(Signature.from_bytes(bytes([number]) * 64))


class WalletHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = patch.object(store, 'ROOT', Path(self.temp.name))
        root.start()
        self.addCleanup(root.stop)
        store.bootstrap()
        self.chain = store.NATIVE_SOL.split('/')[0]
        self.wallet, self.peer, self.mint, self.foreign_mint = (public_key(n) for n in range(1, 5))
        store.account(self.chain, self.wallet)

    @staticmethod
    def mock_rpc(handler):
        def reply(_endpoint, request, **_kwargs):
            def respond(packet):
                return {'id': packet['id'], 'result': handler(packet['method'], packet['params'])}
            if isinstance(request, list):
                return [respond(packet) for packet in reversed(request)]
            return respond(request)
        return patch.object(omni_rpc, '_json', side_effect=reply)

    def test_sol_history_keeps_actual_instruction_parties_exact_amount_and_keyset_page(self):
        def resolve(method, params):
            if method == 'getGenesisHash':
                return self.chain.split(':')[1] + 'other-data'
            if method == 'getSignaturesForAddress':
                self.assertEqual(params[0], self.wallet)
                self.assertEqual(params[1]['commitment'], 'finalized')
                before = params[1].get('before')
                numbers = range(9, 1, -1) if not before else (1,)
                return [{'signature': signature(n), 'slot': n, 'confirmationStatus': 'finalized'} for n in numbers]
            self.assertEqual(method, 'getTransaction')
            txid, options = params
            self.assertEqual(options['encoding'], 'jsonParsed')
            slot = bytes(Signature.from_string(txid))[0]
            source, target = (self.wallet, self.peer) if slot == 1 else (self.peer, self.wallet)
            return {
                'slot': slot, 'blockTime': 123,
                'transaction': {'signatures': [txid], 'message': {'accountKeys': [source], 'instructions': [
                    {'programId': history._SOL_SYSTEM, 'parsed': {'type': 'transfer', 'info': {
                        'source': source, 'destination': target, 'lamports': 9007199254740993,
                    }}},
                ]}},
                'meta': {'err': {'InstructionError': [0, 'error']} if slot == 1 else None, 'fee': 5000},
            }

        with self.mock_rpc(resolve):
            page = history.list_asset_history(self.chain, store.NATIVE_SOL, self.wallet)
            older = history.list_asset_history(self.chain, store.NATIVE_SOL, self.wallet, cursor=page['next_cursor'])
        self.assertEqual(page['state'], 'READY')
        self.assertEqual([row['block_number'] for row in page['rows']], list(range(9, 1, -1)))
        self.assertEqual(page['rows'][0]['amount_atomic'], '9007199254740993')
        self.assertEqual(page['rows'][0]['sender'], self.peer)
        self.assertIsNone(page['rows'][0]['block_hash'])
        self.assertEqual(older['rows'][0]['recipient'], self.peer)
        self.assertEqual(older['rows'][0]['status'], 'REJECTED')
        self.assertIsNone(older['next_cursor'])

    def test_spl_finds_incoming_account_transfer_and_excludes_other_mint(self):
        target = derive_ata(self.wallet, self.mint)
        source, unrelated = public_key(8), public_key(9)
        asset = store.register_asset(self.chain, 'token', self.mint, 'EXACT', 'Exact', 6)
        txid = signature(100)

        def record(index, mint, owner):
            return {'accountIndex': index, 'mint': mint, 'owner': owner, 'programId': TOKEN_PROGRAM,
                    'uiTokenAmount': {'decimals': 6, 'amount': '200'}}

        def transfer(sender, recipient, amount):
            return {'programId': TOKEN_PROGRAM, 'parsed': {'type': 'transfer', 'info': {
                'source': sender, 'destination': recipient, 'authority': public_key(12), 'amount': amount,
            }}}

        def resolve(method, params):
            if method == 'getGenesisHash':
                return self.chain.split(':')[1]
            if method == 'getTokenAccountsByOwner':
                self.assertEqual(params[1], {'mint': self.mint})
                return {'value': []}
            if method == 'getSignaturesForAddress':
                return [{'signature': txid, 'slot': 79}] if params[0] == target else []
            self.assertEqual(method, 'getTransaction')
            return {
                'slot': 79, 'blockTime': 555,
                'transaction': {'signatures': [txid], 'message': {'accountKeys': [self.peer, source, target, unrelated],
                    'instructions': [{'programId': 'wrapper'}]}},
                'meta': {'err': None, 'fee': 40,
                         'preTokenBalances': [record(1, self.mint, self.peer), record(3, self.foreign_mint, self.wallet)],
                         'postTokenBalances': [record(2, self.mint, self.wallet)],
                         'innerInstructions': [{'index': 0, 'instructions': [
                             transfer(source, target, '200'), transfer(unrelated, target, '100'),
                             {'programId': TOKEN_PROGRAM, 'parsed': {'type': 'mintTo', 'info': {
                                 'mint': self.mint, 'account': target, 'amount': '600',
                             }}},
                         ]}]},
            }

        with self.mock_rpc(resolve):
            page = history.list_asset_history(self.chain, asset['id'], self.wallet)
        self.assertEqual(page['state'], 'READY')
        self.assertEqual(len(page['rows']), 2)
        row = page['rows'][0]
        self.assertEqual((row['sender'], row['recipient']), (self.peer, self.wallet))
        self.assertEqual((row['amount'], row['symbol'], row['fee_asset_symbol']), ('0.0002', 'EXACT', 'SOL'))
        mint = page['rows'][1]
        self.assertEqual((mint['transaction_id'], mint['activity_kind'], mint['amount']), (txid, 'MINT', '0.0006'))

    def test_reject_unregistered_address_and_wrong_chain_before_private_request(self):
        with patch.object(omni_rpc, '_json') as rpc:
            result = history.list_asset_history(self.chain, store.NATIVE_SOL, self.peer)
            self.assertEqual(result['state'], 'UNAVAILABLE')
            result = history.list_asset_history('eip155:1', store.NATIVE_SOL, self.wallet)
            self.assertEqual(result['state'], 'UNAVAILABLE')
            rpc.assert_not_called()
        with self.mock_rpc(lambda method, params: 'Wrong genesis') as rpc:
            result = history.list_asset_history(self.chain, store.NATIVE_SOL, self.wallet)
        self.assertEqual(result['state'], 'READ_FAILED')
        rpc.assert_called_once()

    def test_evm_uses_exact_contract_and_deduplicates_self_transfer(self):
        chain = 'eip155:56'
        wallet, contract, other = ('0x' + digit * 40 for digit in ('1', '2', '3'))
        store.account(chain, wallet)
        asset = store.register_asset(chain, 'erc20', contract, 'EXACT', 'Exact', 6)
        topic = '0x' + wallet[2:].zfill(64)
        amount = 2**128 + 1
        event = {'address': contract, 'topics': [history._EVM_TRANSFER, topic, topic],
                 'blockNumber': '0x101', 'transactionHash': '0x' + 'd' * 64, 'blockHash': '0x' + 'a' * 64,
                 'logIndex': '0x23', 'data': '0x' + hex(amount)[2:].zfill(64)}

        def resolve(method, params):
            if method == 'eth_chainId':
                return '0x38'
            if method == 'eth_getBlockByNumber':
                self.assertEqual(params, ['finalized', False])
                return {'number': '0x101'}
            self.assertEqual(method, 'eth_getLogs')
            self.assertEqual(params[0]['address'], contract)
            self.assertIn(topic, params[0]['topics'])
            return [event, dict(event, address=other)]

        with self.mock_rpc(resolve):
            page = history.list_asset_history(chain, asset['id'], wallet)
        self.assertEqual(page['state'], 'READY')
        self.assertEqual(len(page['rows']), 1)
        self.assertEqual(page['rows'][0]['amount_atomic'], str(amount))
        self.assertEqual(page['rows'][0]['index'], 35)

    def test_bitcoin_preserves_exact_recipient_utxo_without_inventing_sender(self):
        chain = 'bip122:000000000019d6689c085ae165831e93'
        wallet = '1BoatSLRHtKNngkdXEeobR76b53LETtpyT'
        peer = '1BitcoinEaterAddressDontSendf59kuE'
        store.account(chain, wallet)
        tx = {'txid': 'a' * 64, 'fee': 100,
              'status': {'confirmed': True, 'block_hash': 'b' * 64, 'block_height': 1, 'block_time': 2},
              'vin': [{'prevout': {'scriptpubkey_address': peer}}, {'prevout': {}}],
              'vout': [{'scriptpubkey_address': wallet, 'value': 15}]}
        with patch.object(omni_rpc, '_text', return_value=history._BTC_GENESIS), \
                patch.object(omni_rpc, '_json', return_value=[tx]):
            result = history.list_asset_history(chain, chain + '/native:BTC', wallet)
        self.assertEqual(result['state'], 'READY')
        self.assertEqual(result['rows'][0]['amount_atomic'], '15')
        self.assertIsNone(result['rows'][0]['sender'])

    def test_kaspa_before_cursor_and_fee_are_based_on_resolved_outpoints(self):
        from backend.kaspa_address import encode

        chain = 'kaspa:mainnet'
        wallet, peer = [encode('kaspa', bytes([n]) * 32) for n in (1, 2)]
        store.account(chain, wallet)
        tx = {'transaction_id': 'a' * 64, 'is_accepted': True, 'block_time': 90000,
              'accepting_block_hash': 'b' * 64, 'accepting_block_blue_score': 80,
              'inputs': [{'previous_outpoint_address': wallet, 'previous_outpoint_amount': 80}],
              'outputs': [{'index': 0, 'script_public_key_address': peer, 'amount': 61}]}

        def get(url, **_kwargs):
            if url.endswith('/info/blockdag'):
                return {'networkName': 'kaspa-mainnet'}
            self.assertIn('/full-transactions-page?', url)
            self.assertIn('acceptance=accepted', url)
            return [] if 'before=90000' in url else [tx]

        with patch.object(omni_rpc, '_json', side_effect=get):
            result = history.list_asset_history(chain, chain + '/native:KAS', wallet)
            older = history.list_asset_history(chain, chain + '/native:KAS', wallet, cursor=result['next_cursor'])
        self.assertEqual(result['state'], 'READY')
        row = result['rows'][0]
        self.assertEqual((row['recipient'], row['amount_atomic'], row['fee_atomic']), (peer, '61', '19'))
        self.assertEqual((row['verification'], row['accepting_blue_score']), ('RPC_ACCEPTED', 80))
        self.assertEqual(older['rows'], [])
        self.assertIsNone(older['next_cursor'])

    def test_tron_checks_mainnet_and_decodes_native_transfer_parties(self):
        chain = 'tron:mainnet'
        network = store.network(chain)
        sender_raw, recipient_raw = '41' + '1' * 40, '41' + '2' * 40
        sender = history._tron_address(network, sender_raw)
        recipient = history._tron_address(network, recipient_raw)
        store.account(chain, sender)
        data = {'success': True, 'data': [{
            'txID': 'a' * 64, 'blockNumber': 55, 'block_timestamp': 789000,
            'ret': [{'contractRet': 'SUCCESS', 'fee': 10}], 'raw_data': {'contract': [
                {'type': 'TransferContract', 'parameter': {'value': {
                    'owner_address': sender_raw, 'to_address': recipient_raw, 'amount': 1_000_000,
                }}},
            ]},
        }]}
        with patch.object(omni_rpc, 'rpc', return_value=hex(728126428)) as identity, \
                patch.object(omni_rpc, '_json', return_value=data):
            result = history.list_asset_history(chain, chain + '/native:TRX', sender)
        self.assertTrue(identity.call_args.args[0]['endpoint'].endswith('/jsonrpc'))
        self.assertEqual(result['state'], 'READY')
        row = result['rows'][0]
        self.assertEqual((row['recipient'], row['amount'], row['time']), (recipient, '1', 789))

    def test_cardano_joins_address_history_to_exact_tx_and_utxo_owner(self):
        from bech32 import bech32_encode, convertbits

        chain = 'cardano:mainnet'
        wallet, peer = [bech32_encode('addr', convertbits(bytes([0x61]) + bytes([n]) * 28, 8, 5)) for n in (1, 2)]
        store.account(chain, wallet)
        txid = 'a' * 64
        tx = {'tx_hash': txid, 'block_height': 24, 'block_hash': 'b' * 64, 'fee': '15', 'tx_timestamp': 73,
              'inputs': [{'payment_addr': {'bech32': peer}}],
              'outputs': [{'payment_addr': {'bech32': wallet}, 'value': '9000', 'tx_index': 1}]}

        def get(url, args=None, **_kwargs):
            if url.endswith('/genesis'):
                return [{'networkmagic': '764824073'}]
            if '/address_txs?' in url:
                self.assertEqual(args, {'_addresses': [wallet]})
                return [{'tx_hash': txid, 'block_height': 24}]
            self.assertTrue(url.endswith('/tx_info'))
            self.assertEqual(args['_tx_hashes'], [txid])
            return [tx]

        with patch.object(omni_rpc, '_json', side_effect=get):
            result = history.list_asset_history(chain, chain + '/native:ADA', wallet)
        self.assertEqual(result['state'], 'READY')
        self.assertEqual(result['rows'][0]['sender'], peer)
        self.assertEqual(result['rows'][0]['amount'], '0.009')

    def test_lab_reads_signed_payment_from_the_selected_current_or_retained_session(self):
        from backend import omni_lab as lab

        lab.create()
        tx = lab.prepare()
        lab.submit(tx)
        self.assertEqual(lab.commit()['state'], 'FINALIZED')
        chain, wallet = tx['body']['chain_id'], tx['body']['sender']
        with patch.object(omni_rpc, '_json') as rpc:
            current = history.list_asset_history(chain, chain + '/native:GG-LAB', wallet)
            lab.create()
            retained = history.list_asset_history(chain, chain + '/native:GG-LAB', wallet)
            rpc.assert_not_called()
        self.assertEqual(current['state'], 'READY')
        self.assertEqual(current['rows'], retained['rows'])
        self.assertEqual(current['rows'][0]['transaction_id'], lab.digest(tx))
        self.assertEqual(current['rows'][0]['verification'], 'LOCAL_LEDGER_REPLAY')
