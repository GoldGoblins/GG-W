"""Bounded Desktop/independent-CLI acceptance on already-owned TESTNET runtimes.

This module opens no profiles, creates no genesis and starts no background
worker. The caller owns runtime lifetime, task approval and the outer resource
budget. A request name consumes one fresh payment attempt; interrupted requests
are read-only on repetition. SDK receipts, rather than transport acceptance,
determine payment success. Public summaries are not evidence of network liveness.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import math
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

from backend import gg_financial_dag as financial
from backend import gg_financial_protocol as protocol
from backend import gg_financial_wire as wire
from backend import gg_protocol_setup as setup
from backend.gg_account_address import format_address, parse_address
from backend.gg_node_store import pack
from backend.gg_protocol_producer import decode_core
from backend.platform_files import atomic_replace, is_link, secure_open, sync_directory
from backend.platform_support import file_locks

SCHEMA = 'gg.local-testnet.client-request.v1'
RELAY_SCHEMA = 'gg.local-testnet.client-relay.v1'
MAX_JOURNAL_BYTES = 128 * 1024
MAX_REQUESTS = 32  # This acceptance task's budget, never a protocol TX cap.
MAX_AMOUNT_ATOMIC = 1_000_000
MAX_TIMEOUT_SECONDS = 45
MINING_ATTEMPTS_PER_CHUNK = 65536
MAX_MINING_CHUNKS = 128
STATES = frozenset(('RESERVED', 'SIGNING', 'SIGNED', 'CORE_READY', 'ATTEMPTED', 'APPLIED'))


def _code(error):
    value = str(error)
    return value if re.fullmatch(r'GG_[A-Z0-9_]{1,120}', value) else 'GG_TESTNET_CLIENT_OPERATION_FAILED'


def _name(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}', value):
        raise ValueError('GG_TESTNET_CLIENT_REQUEST_NAME')
    return value


class ClientSession:
    def __init__(self, root, check):
        if not callable(check):
            raise ValueError('GG_TESTNET_CLIENT_CHECK_REQUIRED')
        self.root = Path(root).absolute()
        self.directory = self.root / 'client-session'
        self.check = check
        self._gate = threading.Lock()
        self._view_lock = threading.Lock()
        self._requests = {}
        self._relay_view = None
        self._relay_runtime = None
        self._relay_instance = None

    def snapshot(self):
        """A small public-only cached view; does not query or block the node."""
        with self._view_lock:
            return deepcopy({'schema': 'gg.local-testnet.client-session.v1',
                'relay': self._relay_view, 'requests': list(self._requests.values()),
                'request_budget': MAX_REQUESTS, 'journal_byte_cap': MAX_JOURNAL_BYTES,
                'submission_policy': 'ONCE', 'current_network_contact_asserted': False})

    def _bounded(self, timeout_seconds, *, operation_deadline=None):
        if (type(timeout_seconds) not in (int, float)
                or not 0 < timeout_seconds <= MAX_TIMEOUT_SECONDS):
            raise ValueError('GG_TESTNET_CLIENT_TIMEOUT_LIMIT')
        deadline = time.monotonic() + timeout_seconds
        if operation_deadline is not None:
            if (type(operation_deadline) not in (int, float)
                    or not math.isfinite(operation_deadline)):
                raise ValueError('GG_TESTNET_CLIENT_TIMEOUT_LIMIT')
            deadline = min(deadline, operation_deadline)
        def check():
            self.check()
            if time.monotonic() >= deadline:
                raise ValueError('GG_TESTNET_CLIENT_TIMEOUT')
        return check

    def _directories(self):
        if (str(self.root).startswith(('\\\\', '//')) or '..' in self.root.parts
                or any(is_link(p) for p in (self.directory, *self.directory.parents))
                or not self.root.is_dir()):
            raise ValueError('GG_TESTNET_CLIENT_DIRECTORY')
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if not self.directory.is_dir():
            raise ValueError('GG_TESTNET_CLIENT_DIRECTORY')

    @contextmanager
    def _locked(self, check):
        while not self._gate.acquire(timeout=.025):
            check()
        descriptor = None
        held = False
        try:
            check(); self._directories()
            descriptor = secure_open(self.directory / 'session.lock', os.O_RDWR | os.O_CREAT, 0o600)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('GG_TESTNET_CLIENT_LOCK_FILE')
            opened = getattr(file_locks, 'fd_opened', None)
            if opened is not None:
                opened(descriptor)
            while True:
                check()
                try:
                    file_locks.flock(descriptor, file_locks.LOCK_EX | file_locks.LOCK_NB)
                    held = True
                    break
                except BlockingIOError:
                    time.sleep(.025)
            self._load_views()
            yield
        finally:
            if descriptor is not None:
                try:
                    if held:
                        file_locks.flock(descriptor, file_locks.LOCK_UN)
                finally:
                    os.close(descriptor)
            self._gate.release()

    @staticmethod
    @contextmanager
    def _controlled(runtime, check):
        """Share the operation deadline while waiting for runtime ownership."""
        held = False
        try:
            while not held:
                check()
                held = runtime._control.acquire(timeout=.025)
            check()
            yield
        finally:
            if held:
                runtime._control.release()

    def _read(self, path):
        return setup.read_public(str(path), MAX_JOURNAL_BYTES)

    def _write(self, path, document, *, create=False):
        if len(pack(document)) > MAX_JOURNAL_BYTES:
            raise ValueError('GG_TESTNET_CLIENT_JOURNAL_LIMIT')
        if create:
            setup.write_public(str(path), document)
            return
        # Validate the old file before replacement; never follow a reparse point
        # or replace an unrelated malformed record. Leftover temp files carry no
        # authority and are never resumed as a payment.
        self._read(path)
        temporary = self.directory / ('.writing-' + secrets.token_hex(12))
        try:
            setup.write_public(str(temporary), document)
            atomic_replace(temporary, path)
            sync_directory(self.directory)
        finally:
            if temporary.exists() and not is_link(temporary):
                temporary.unlink()

    def _validate_record(self, value, name):
        if (not isinstance(value, dict) or value.get('schema') != SCHEMA
                or value.get('state') not in STATES or value.get('request_name') != name
                or not isinstance(value.get('payload'), dict)
                or value.get('payload_hash') != hashlib.sha256(pack(value['payload'])).hexdigest()
                or type(value.get('broadcast_attempts')) is not int
                or value['broadcast_attempts'] not in (0, 1)):
            raise ValueError('GG_TESTNET_CLIENT_JOURNAL_INVALID')
        return value

    @staticmethod
    def _summary(record):
        fields = ('request_name', 'state', 'payload', 'transaction_id', 'block',
                  'certificate_height', 'broadcast_attempts', 'receipt_outcome',
                  'before_sender', 'before_recipient', 'after_sender', 'after_recipient',
                  'last_error', 'observation_error', 'verified_at', 'submission_state')
        return {name: deepcopy(record[name]) for name in fields if name in record}

    def _load_views(self):
        paths = list(self.directory.glob('request-*.json'))
        if len(paths) > MAX_REQUESTS:
            raise ValueError('GG_TESTNET_CLIENT_REQUEST_BUDGET')
        values = {}
        for path in paths:
            name = _name(path.name[len('request-'):-len('.json')])
            values[name] = self._summary(self._validate_record(self._read(path), name))
        relay_path = self.directory / 'relay.json'
        relay = self._read(relay_path) if relay_path.exists() else None
        if relay is not None and (not isinstance(relay, dict) or relay.get('schema') != RELAY_SCHEMA):
            raise ValueError('GG_TESTNET_CLIENT_RELAY_RECORD')
        with self._view_lock:
            self._requests = values
            self._relay_view = relay

    def _save(self, path, record, *, create=False):
        self._validate_record(record, record['request_name'])
        self._write(path, record, create=create)
        with self._view_lock:
            self._requests[record['request_name']] = self._summary(record)

    @staticmethod
    def _runtime(runtime, node_index):
        if type(node_index) is not int or not 0 <= node_index < 4:
            raise ValueError('GG_TESTNET_CLIENT_NODE_INDEX')
        node = runtime.node
        if (node is None or node.role != 'VALIDATOR' or not node.process_ready()
                or node.anchor['genesis'].get('schema') != 'gg.native.genesis.v7'
                or node.anchor['genesis']['protocol'].get('environment') != 'TESTNET'):
            raise ValueError('GG_TESTNET_CLIENT_OWNED_TESTNET_REQUIRED')
        return node

    def start_relay(self, runtime, node_index, peer_key, port, *, accept_operations=False,accept_accounts=True,producer_slot=0):
        """One authenticated loopback relay on existing node A.

        Protocol-operation and account ingress are separate caller choices;
        account ingress defaults to True. The peer and port remain fixed.
        Operations-only ingress opens no financial producer and starts no mining.
        Changing a live relay's policy requires its owner to stop it first.
        """
        check = self._bounded(MAX_TIMEOUT_SECONDS)
        peer_key = parse_address(peer_key)
        if (type(port) is not int or not 1 <= port <= 65535 or node_index != 0
                or type(accept_operations) is not bool or type(accept_accounts) is not bool
                or type(producer_slot) is not int or producer_slot not in (0,1)):
            raise ValueError('GG_TESTNET_CLIENT_RELAY_BINDING')
        with self._locked(check), self._controlled(runtime, check):
            node = self._runtime(runtime, node_index)
            desired = {'host': '127.0.0.1', 'port': port, 'allowed_peer_keys': [peer_key],
                       'accept_accounts': accept_accounts, 'accept_operations': accept_operations, 'producer_slot': producer_slot}
            existing = getattr(runtime, '_relay', None)
            if existing is not None:
                if (self._relay_runtime is runtime and self._relay_instance is existing
                        and self._relay_view is not None and self._relay_view['request'] == desired):
                    return deepcopy(self._relay_view)
                if self._relay_runtime is runtime and self._relay_instance is existing:
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_POLICY_RESTART_REQUIRED')
                raise ValueError('GG_TESTNET_CLIENT_UNRELATED_RELAY')
            old = self._relay_view
            if old is not None:
                previous = old.get('request')
                # A stopped, owned relay can accept the explicitly requested
                # capability change, never listener/peer/source drift.
                if (old.get('genesis_hash') != node.anchor['genesis_hash']
                        or type(previous) is not dict or set(previous) != set(desired)
                        or type(previous.get('accept_operations')) is not bool or type(previous.get('accept_accounts')) is not bool
                        or any(previous[key] != desired[key] for key in desired if key not in ('accept_operations','accept_accounts','producer_slot'))):
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_CHANGED')
            check()
            if accept_accounts:
                runtime.dispatch('protocol.producer_open', {})
                producer_key = runtime.owner.descriptor()['public_keys'][producer_slot+1]
                _,registration=runtime.producer.reconcile(producer_key)
                registered=registration['invite']['body']
                if registered['node_key']!=node.node_key or registered['owner_peer_key']!=runtime.owner.descriptor()['public_keys'][0]:
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_PRODUCER_BINDING')
            signer = node.profile.native_signers()[1]
            if signer.pubkey().hex() != node.node_key:
                raise ValueError('GG_TESTNET_CLIENT_RELAY_SIGNER')
            endpoint = {'host': '127.0.0.1', 'port': port, 'server_key': node.node_key}
            body = {'schema': 'gg.protocol.relay-endpoint.v1',
                    'genesis_hash': node.anchor['genesis_hash'], 'endpoint': endpoint}
            signed = {'body': body, 'signature': signer.sign_message(setup.ENDPOINT_DOMAIN + pack(body)).hex()}
            endpoint_path = self.directory / 'relay-endpoint.json'
            if endpoint_path.exists():
                if self._read(endpoint_path) != signed:
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_CHANGED')
            else:
                self._write(endpoint_path, signed, create=True)
            record = {'schema': RELAY_SCHEMA, 'node_index': node_index,
                      'genesis_hash': node.anchor['genesis_hash'], 'request': desired,
                      'endpoint': endpoint, 'endpoint_path': str(endpoint_path),
                      'state': 'STARTING', 'current_network_contact_asserted': False}
            relay_path = self.directory / 'relay.json'
            self._write(relay_path, record, create=not relay_path.exists())
            try:
                check()
                while True:
                    try:
                        result = runtime.dispatch('protocol.relay_start', desired)
                        break
                    except ValueError as error:
                        # Profile observation may briefly own the construction
                        # lock. Retry only a fully retired, never-published
                        # transport, within this exact call's finite deadline.
                        if (str(error)!='GG_NATIVE_PIPE_OWNER_BUSY'
                                or any(getattr(runtime,name,None) is not None for name in
                                    ('_relay','_codec_server','_codec_pending_relay','_codec_relay_attempt'))):
                            raise
                        check();time.sleep(.025)
                if result.get('state') != 'AUTHENTICATED_PROOF_RELAY_STARTED' or result.get('endpoint') != endpoint:
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_START_UNVERIFIED')
                if result.get('policy') != {'accept_accounts': accept_accounts, 'accept_operations': accept_operations,
                        'pool': None, 'producer_slot': producer_slot, 'share_target': None}:
                    raise ValueError('GG_TESTNET_CLIENT_RELAY_START_UNVERIFIED')
                record['state'] = result['state']
                self._relay_runtime, self._relay_instance = runtime, runtime._relay
            except Exception as error:
                record.update(state='FAILED', last_error=_code(error))
                self._write(relay_path, record)
                with self._view_lock:
                    self._relay_view = deepcopy(record)
                raise
            self._write(relay_path, record)
            with self._view_lock:
                self._relay_view = deepcopy(record)
            return deepcopy(record)

    @staticmethod
    def _account_pair(runtime, sender, recipient, check):
        node = runtime.node
        check(); core = node.certified_state()
        values = []
        for address in (sender, recipient):
            check(); packet = node.selected_proof('account', address, packet=core)
            verified = financial.verify_account(packet, node.anchor, address, binary=node.binary, stamp=node._stamp)
            if verified.get('financial_account_verified') is not True:
                raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_PROOF')
            exists = verified['financial_account_exists']
            account = verified['financial_account'] if exists else {'nonce': '0', 'balance_atomic': '0'}
            height = int(verified['certificate_height'])
            if height != int(core['signed_header']['commit']['height']):
                raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_PROOF_HEIGHT')
            values.append({'address': format_address(address), 'exists': exists,
                'nonce': int(account['nonce']), 'balance_atomic': str(int(account['balance_atomic'])),
                'certificate_height': height, 'state_height': str(core['state']['height']),
                'state_root': core['state']['state_root']})
        return tuple(values)

    @staticmethod
    def _original(runtime, profile, record):
        raw = runtime.accounts[profile].original(record['account_batch_number'])
        payments = wire.decode_payment_document(raw, runtime.node.anchor)
        payload = record['payload']
        if len(payments) != 1:
            raise ValueError('GG_TESTNET_CLIENT_ORIGINAL_MISMATCH')
        body = payments[0]['body']
        if (body['sender'] != parse_address(payload['sender'])
                or body['recipient'] != parse_address(payload['recipient'])
                or body['amount_atomic'] != payload['amount_atomic']
                or int(body['nonce']) != record['before_sender']['nonce']):
            raise ValueError('GG_TESTNET_CLIENT_ORIGINAL_MISMATCH')
        digest, transaction = hashlib.sha256(raw).hexdigest(), wire.intent_id(pack(payments[0]))
        if record.get('signed_document_hash', digest) != digest or record.get('transaction_id', transaction) != transaction:
            raise ValueError('GG_TESTNET_CLIENT_ORIGINAL_MISMATCH')
        return payments, digest, transaction

    def _completion(self, runtime, record, check, *, strict):
        node = runtime.node
        check(); receipt = node.selected_proof('receipt', {'block': record['block'], 'index': 0})
        result = financial.verify_receipt(receipt, node.anchor, expected_transaction_id=record['transaction_id'],
                                          binary=node.binary, stamp=node._stamp)
        leaf = result['financial_receipt']
        if (result.get('financial_receipt_verified') is not True or leaf['outcome'] != 'APPLIED'
                or leaf['transaction_id'] != record['transaction_id']
                or receipt['expected_financial_receipt']['transaction_id'] != record['transaction_id']):
            raise ValueError('GG_TESTNET_CLIENT_RECEIPT_NOT_APPLIED')
        height = int(result['certificate_height'])
        sender, recipient = parse_address(record['payload']['sender']), parse_address(record['payload']['recipient'])
        after_sender, after_recipient = self._account_pair(runtime, sender, recipient, check)
        if (not after_sender['exists'] or not after_recipient['exists']
                or after_sender['certificate_height'] < height
                or after_recipient['certificate_height'] < height
                or after_sender['nonce'] < record['before_sender']['nonce'] + 1):
            raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_PROOF_NOT_READY')
        if strict and (after_sender['nonce'] != record['before_sender']['nonce'] + 1
                or after_recipient['nonce'] != record['before_recipient']['nonce']
                or int(after_recipient['balance_atomic']) < int(record['before_recipient']['balance_atomic']) + int(record['payload']['amount_atomic'])):
            raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_PROOF_NOT_READY')
        return {'state': 'APPLIED', 'receipt_outcome': 'APPLIED', 'certificate_height': height,
                'after_sender': after_sender, 'after_recipient': after_recipient, 'verified_at': time.time()}

    @staticmethod
    def _observe(runtime, block, check):
        check(); node = runtime.node
        packet = node.selected_proof('block', block)
        protocol.verify_selected(packet, node.anchor, block=block, binary=node.binary, stamp=node._stamp)
        if packet['financial_block']['context']['block_hash'] != block:
            raise ValueError('GG_TESTNET_CLIENT_BLOCK_OBSERVATION')
        runtime._remember_block(packet)

    def transfer(self, runtime, node_index, profile, recipient, amount_atomic, request_name,
                 wait_ready, timeout_seconds=MAX_TIMEOUT_SECONDS, *, producer_slot=0, existing_only=False,
                 expected_nonce=None, max_fee_atomic=None, operation_deadline=None, pre_sign_check=None):
        """Create one fresh payment, or read only an existing request's outcome.

        wait_ready(runtime, bounded_check) may wait for a stable certified work
        window. It must not sign, mine or submit. Within this invocation only,
        local hashing or a provably UNSENT stale work wrapper may be refreshed
        before the single POST. Repeated requests are always read-only, including
        after a receipt timeout or uncertain transport outcome.
        An outer operation deadline includes any unsigned caller preflight.
        pre_sign_check authenticates the caller's frozen source before one new
        account signature; it is never called for existing read-only requests.
        """
        name = _name(request_name)
        if type(existing_only) is not bool:
            raise ValueError('GG_TESTNET_CLIENT_PAYMENT_ARGUMENTS')
        if pre_sign_check is not None and not callable(pre_sign_check):
            raise ValueError('GG_TESTNET_CLIENT_PAYMENT_ARGUMENTS')
        check = self._bounded(timeout_seconds, operation_deadline=operation_deadline)
        if type(producer_slot) is not int or producer_slot not in (0, 1):
            raise ValueError('GG_TESTNET_CLIENT_PRODUCER_SLOT')
        if (type(amount_atomic) is not int or not 1 <= amount_atomic <= MAX_AMOUNT_ATOMIC
                or not callable(wait_ready)):
            raise ValueError('GG_TESTNET_CLIENT_PAYMENT_ARGUMENTS')
        target = parse_address(recipient)
        if recipient != format_address(target):
            raise ValueError('GG_TESTNET_CLIENT_CANONICAL_0X_REQUIRED')
        with self._locked(check), self._controlled(runtime, check):
            node = self._runtime(runtime, node_index)
            account = runtime.accounts.get(profile)
            if account is None or account.anchor() != node.anchor:
                raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_PROFILE')
            keys = runtime.owner.descriptor().get('public_keys')
            if (not isinstance(keys, (list, tuple)) or not 2 <= len(keys) <= 3
                    or producer_slot + 1 >= len(keys)):
                raise ValueError('GG_TESTNET_CLIENT_OWNED_PRODUCER_SLOT')
            owner_key = financial.account_address(keys[0])
            key = financial.account_address(keys[producer_slot + 1])
            sender = account.public_address()
            if sender == target:
                raise ValueError('GG_TESTNET_CLIENT_SELF_PAYMENT')
            payload = {'node_index': node_index, 'profile': profile, 'genesis_hash': node.anchor['genesis_hash'],
                       'sender': format_address(sender), 'recipient': recipient, 'amount_atomic': str(amount_atomic),
                       'producer_slot': producer_slot}
            path = self.directory / ('request-' + name + '.json')
            if path.exists():
                record = self._validate_record(self._read(path), name)
                # Records predating explicit slots always used slot zero.
                # Normalize only this comparison; never rewrite old payloads
                # or make an interrupted request eligible for another send.
                previous = dict(record['payload'])
                previous.setdefault('producer_slot', 0)
                if previous != payload:
                    raise ValueError('GG_TESTNET_CLIENT_REQUEST_PAYLOAD_CHANGED')
                if 'block' not in record or 'transaction_id' not in record:
                    raise ValueError('GG_TESTNET_CLIENT_EXISTING_REQUEST_READ_ONLY')
                # A crash after selection can be resolved by proofs alone.
                # Preserve partial state if that audit is unavailable.
                self._original(runtime, profile, record)
                completed = self._completion(runtime, record, check, strict=False)
                record.update(completed, last_error='')
                self._save(path, record)
                self._observe_safely(runtime, path, record, check)
                return self._summary(record)
            if existing_only:
                raise ValueError('GG_TESTNET_CLIENT_EXISTING_REQUEST_REQUIRED')
            reviewed = expected_nonce is not None or max_fee_atomic is not None
            if reviewed:
                if type(expected_nonce) is not str or type(max_fee_atomic) is not str:
                    raise ValueError('GG_TESTNET_CLIENT_REVIEW_CHANGED')
                wire.counter(expected_nonce,maximum=2**64-1)
                wire.counter(max_fee_atomic,maximum=2**64-1)
            if len(self._requests) >= MAX_REQUESTS:
                raise ValueError('GG_TESTNET_CLIENT_REQUEST_BUDGET')
            record = {'schema': SCHEMA, 'request_name': name, 'payload': payload,
                      'payload_hash': hashlib.sha256(pack(payload)).hexdigest(), 'state': 'RESERVED',
                      'broadcast_attempts': 0, 'submission_policy': 'ONCE'}
            self._save(path, record, create=True)
            try:
                check()
                mining = getattr(runtime, '_mine_thread', None)
                if mining is not None and mining.is_alive():
                    raise ValueError('GG_TESTNET_CLIENT_UNRELATED_MINING_ACTIVE')
                runtime.dispatch('protocol.producer_open', {})
                _, registered = runtime.producer.reconcile(key)
                invite = registered.get('invite', {}).get('body', {})
                if (invite.get('producer_key') != key or invite.get('owner_peer_key') != owner_key
                        or invite.get('node_key') != node.node_key or invite.get('reward_account') != sender):
                    raise ValueError('GG_TESTNET_CLIENT_PRODUCER_BINDING')
                if runtime.producer.pending_broadcasts(key):
                    raise ValueError('GG_TESTNET_CLIENT_UNRELATED_CORE')
                wait_ready(runtime, check); check()
                with account._lock:
                    before_sender, before_recipient = self._account_pair(runtime, sender, target, check)
                    if not before_recipient['exists']:
                        raise ValueError('GG_PROTOCOL_RECIPIENT_ABSENT')
                    if (not before_sender['exists'] or int(before_sender['balance_atomic']) < amount_atomic
                            or int(account.snapshot()['next_signing_nonce']) != before_sender['nonce']):
                        raise ValueError('GG_TESTNET_CLIENT_ACCOUNT_NOT_FRESH')
                    if reviewed and before_sender['nonce'] != int(expected_nonce):
                        raise ValueError('GG_TESTNET_CLIENT_REVIEW_CHANGED')
                    record.update(before_sender=before_sender, before_recipient=before_recipient,
                                  account_batch_number=account.next_batch_reference()['number'])
                    intent = self.directory / ('intent-' + name + '.json')
                    self._write(intent, [{'recipient': recipient, 'amount_atomic': str(amount_atomic)}], create=True)
                    summary = runtime.dispatch('protocol.account_review', {'profile': profile, 'payments_path': str(intent)})
                    if reviewed and (type(summary) is not dict or summary.get('sender') != sender
                            or summary.get('payments') != 1 or summary.get('total_atomic') != str(amount_atomic)
                            or summary.get('first_nonce') != expected_nonce
                            or summary.get('max_total_fee_atomic') != max_fee_atomic):
                        runtime.reviews.pop(profile, None)
                        raise ValueError('GG_TESTNET_CLIENT_REVIEW_CHANGED')
                    record['state'] = 'SIGNING'; self._save(path, record)
                    check()
                    if pre_sign_check is not None:
                        pre_sign_check()
                    check(); runtime.dispatch('protocol.account_sign', {'profile': profile})
                    payments, digest, transaction = self._original(runtime, profile, record)
                record.update(state='SIGNED', signed_document_hash=digest, transaction_id=transaction)
                self._save(path, record); check()
                queued = runtime.dispatch('protocol.submit_account', {'profile': profile, 'producer_slot': producer_slot, 'transactions_per_block': 1})
                cores = queued.get('cores')
                if not isinstance(cores, list) or len(cores) != 1:
                    raise ValueError('GG_TESTNET_CLIENT_CORE_UNAVAILABLE')
                block = protocol._hash(cores[0]['block'])
                core = decode_core(runtime.producer.original(block), node.anchor)
                if core['body']['producer_key'] != key or core['body']['payments'] != payments:
                    raise ValueError('GG_TESTNET_CLIENT_CORE_MISMATCH')
                if tuple(runtime.producer.pending_broadcasts(key)) != ((block, 'UNSENT'),):
                    raise ValueError('GG_TESTNET_CLIENT_UNRELATED_CORE')
                record.update(state='CORE_READY', block=block); self._save(path, record)
                self._mine_and_submit(runtime, key, block, path, record, wait_ready, check)
                while True:
                    check()
                    try:
                        completed = self._completion(runtime, record, check, strict=True)
                        break
                    except (ValueError, OSError) as error:
                        if _code(error) in ('GG_TESTNET_CLIENT_RECEIPT_NOT_APPLIED', 'GG_TESTNET_CLIENT_TIMEOUT'):
                            raise
                        record['last_error'] = _code(error)
                        time.sleep(.05)
                record.update(completed, last_error='')
                self._save(path, record)
                self._observe_safely(runtime, path, record, check)
                return self._summary(record)
            except Exception as error:
                record['last_error'] = _code(error)
                self._save(path, record)
                raise

    def _mine_and_submit(self, runtime, key, block, path, record, wait_ready, check):
        """Bound local work separately from the single protected transport."""
        def unsent():
            check()
            if (record['broadcast_attempts'] != 0
                    or tuple(runtime.producer.pending_broadcasts(key)) != ((block, 'UNSENT'),)):
                raise ValueError('GG_TESTNET_CLIENT_EXISTING_ATTEMPT_READ_ONLY')

        def before_broadcast():
            check()
            if record['broadcast_attempts'] != 0:
                raise ValueError('GG_TESTNET_CLIENT_DUPLICATE_SUBMISSION_FORBIDDEN')
            record.update(state='ATTEMPTED', broadcast_attempts=1)
            self._save(path, record)

        last_error = 'GG_TESTNET_CLIENT_WORK_EXHAUSTED'
        for _ in range(MAX_MINING_CHUNKS):
            unsent(); wait_ready(runtime, check); unsent()
            work = runtime.producer.mine(block, attempts=MINING_ATTEMPTS_PER_CHUNK, check=check)
            state = work.get('state')
            if state == 'SDK_SELECTED':
                return
            if state in ('WAIT_FOR_CERTIFIED_WORK_WINDOW', 'WORK_EXHAUSTED'):
                unsent()
                if work.get('nonce_space_exhausted'):
                    raise ValueError('GG_TESTNET_CLIENT_WORK_EXHAUSTED')
                if state == 'WAIT_FOR_CERTIFIED_WORK_WINDOW':
                    check(); time.sleep(.025)
                continue
            if state != 'DURABLE_NETWORK_WORK':
                raise ValueError('GG_TESTNET_CLIENT_WORK_EXHAUSTED')
            unsent(); wait_ready(runtime, check); unsent()
            submitted = runtime.producer.submit_pending(key, before_broadcast=before_broadcast)
            record['submission_state'] = submitted.get('state', 'UNOBSERVED')
            self._save(path, record)
            if record['submission_state'] in ('WAIT_FOR_CERTIFIED_WORK_WINDOW', 'STALE_WORK_NOT_BROADCAST'):
                # These outcomes promise that no transport was attempted.
                # Independently require the protected UNSENT marker as well;
                # a callback/peer result can never reset a consumed attempt.
                unsent(); last_error = 'GG_TESTNET_CLIENT_SUBMISSION_NOT_ACCEPTED'
                check(); time.sleep(.025)
                continue
            if record['submission_state'] not in ('MEMPOOL_ACCEPTED', 'BROADCAST_PREVIOUSLY_SEEN'):
                raise ValueError('GG_TESTNET_CLIENT_SUBMISSION_NOT_ACCEPTED')
            return
        raise ValueError(last_error)

    def _observe_safely(self, runtime, path, record, check):
        try:
            self._observe(runtime, record['block'], check)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
            # Auxiliary graph failure cannot turn an applied payment into a new
            # payment request. Keep the verified financial outcome intact.
            record['observation_error'] = _code(error)
        else:
            record['observation_error'] = ''
        self._save(path, record)
