"""Owned ONCE delivery of one externally signed payment; no account signer.

Import starts nothing. A caller supplies a bounded, already owned relay adapter;
there is deliberately no CLI/raw network command or runtime integration here.
Sender state is owner-authenticated local evidence, not whole-disk rollback
protection. Receiver admission never means a payment executed.
"""
from abc import ABC, abstractmethod
import base64
from copy import deepcopy
import hashlib
import math
import os
from pathlib import Path
import sqlite3
import stat
import threading
import time
import zlib

from backend import gg_consensus as native
from backend import gg_financial_dag as financial, gg_financial_wire as wire
from backend import gg_financial_protocol as protocol, gg_financial_economy as economy
from backend import gg_native_pipe_lifecycle as pipes
from backend import gg_owned_public_verification as owned
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_ed25519 import verify_signature
from backend.gg_node_store import NodeProfile, pack, unpack, _private_path
from backend import gg_protocol_inbox as inbox
from backend.gg_protocol_work_window import assess_work_window
from backend.platform_files import secure_open, is_link, set_private_mode, sync_directory

DOMAIN=b'GG-EXTERNAL-PAYMENT-SENDER-HEAD-v1\0'
MAX_DOCUMENT=4096
MAX_RECORDS=128
MAX_DATABASE=2*1024**2
MAX_WAL=MAX_DATABASE+(MAX_DATABASE//4096)*24+32
MAX_SECONDS=60
MAX_CERTIFICATE_AGE_NS=4*10**9
APPLICATION_ID=0x47474553
_TOKEN=object()
_SQL={
    'head':"CREATE TABLE head(id INTEGER PRIMARY KEY CHECK(id=1),record BLOB NOT NULL CHECK(typeof(record)='blob'))",
    'originals':"CREATE TABLE originals(id INTEGER PRIMARY KEY CHECK(id>0),sender TEXT NOT NULL,nonce TEXT NOT NULL,txid TEXT NOT NULL,document_hash TEXT NOT NULL,document BLOB NOT NULL CHECK(typeof(document)='blob'),state TEXT NOT NULL,attempted INTEGER NOT NULL,receipt BLOB)",
    'sender_nonce':"CREATE UNIQUE INDEX sender_nonce ON originals(sender,nonce)",
    'transaction_id':"CREATE UNIQUE INDEX transaction_id ON originals(txid)"}
STATES=frozenset(('SIGNED','ATTEMPTED','DELIVERED','NONCE_UNRESOLVED','APPLIED','REJECTED'))
# Real SQLite 3.50.4 produced this PUBLIC empty schema in owned scratch. It has
# no owner, key, original or head record. Already-WAL headers avoid an initial
# DELETE-to-WAL conversion, which otherwise opens an unanchored rollback file.
_EMPTY_DATABASE_HASH='97c8a60de9ee1396702575d01b02b6f575c651774e70b1fc34b168a55b2d23ec'
_EMPTY_COMPRESSED_HASH='432e177b67fa14fbf4622b1875174dfe1b83cfdf1f96d88ae96cb5cb93a74649'
_EMPTY_DATABASE_B64=(
    'eNrt11Fr01AUwPGbtLMgVH2w9LEXRLbAEMXniW13qWU1dV0LHSolbe5soE1KesUJvmz45NfwcwombZeupeqz4/+DE8I9J+fc3Ld7dtoKjJYXUTz1jHwpHgnbFq+lFELYSeyJtfwqblirEI2GOhO72eLZj8fF9MPiT/Hw+sGH4q/kBQAAAACwSz9/r+xUrC9B6OtLE3vh3BuZIAoHgR/Fwacg9CbzvXpHVbtK9tzmaU/Jpnus+nKzVrZdmdUfmMvAdz7mCuWnFesqt2g918kzHoRRONJZYX5X49uVm22XmcNFxrl+YhfKlYr1vWS84WTdM3vJrZp3q7WWutUl2WzT7aqG6sh3nebbaudcnqhzWX+j6idJ8tVz53A5SHZVvyvddhK9Vms5dmst/dGtJT8afZ7q0AzG3nz8h5ystdq1bHk12nyd6eji4KbGOdofTqLhfrIb45ntwZ4xejozev0vWSrWIx3MljOcb1ahXCpZV+8XhzTWnp+GvXE06cq/TuXohZM2jmL/b3tfVmQ7d9K7eXLpBwAAAAAAdxj3fwAAAAAA7r773P8BAAAAAOD+DwAAAAAA/nu/AbWLy9w=')


def _empty_database():
    compressed=base64.b64decode(_EMPTY_DATABASE_B64,validate=True)
    if hashlib.sha256(compressed).hexdigest()!=_EMPTY_COMPRESSED_HASH:raise ValueError('GG_EXTERNAL_EMPTY_TEMPLATE')
    decoder=zlib.decompressobj();raw=decoder.decompress(compressed,20481)
    if (len(raw)!=20480 or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail
            or hashlib.sha256(raw).hexdigest()!=_EMPTY_DATABASE_HASH
            or raw[:16]!=b'SQLite format 3\0' or raw[16:20]!=b'\x10\x00\x02\x02'
            or int.from_bytes(raw[28:32],'big')!=5 or int.from_bytes(raw[44:48],'big')!=4
            or int.from_bytes(raw[56:60],'big')!=1 or int.from_bytes(raw[60:64],'big')!=1
            or int.from_bytes(raw[68:72],'big')!=APPLICATION_ID or raw[72:92]!=bytes(20)):
        raise ValueError('GG_EXTERNAL_EMPTY_TEMPLATE')
    return raw


class _OriginalStateChanged(Exception):
    """Retire an outer delivery after a callback changed its durable state."""


class ExternalSignedOriginal:
    """Immutable local retention capability, never constructible from JSON."""
    __slots__=('_book','_number','_hash')
    def __init__(self,book,number,digest,*,token=None):
        if token is not _TOKEN:raise ValueError('GG_EXTERNAL_RETAINED_ORIGINAL_REQUIRED')
        object.__setattr__(self,'_book',book);object.__setattr__(self,'_number',number);object.__setattr__(self,'_hash',digest)
    def __setattr__(self,name,value):raise AttributeError('immutable externally signed original')
    def __repr__(self):return '<GG retained external payment original>'


class ExternalPaymentRelay(ABC):
    """Internal adapter contract; each call must honor its absolute deadline.

    The adapter owns transport identity/work only. It receives public originals
    and never receives an account key. Implementations bind an exact existing
    LIGHT lifetime and authenticated endpoint; they grant no new network scope.
    No production adapter is installed by importing this module.
    """
    @abstractmethod
    def check(self):raise NotImplementedError
    @abstractmethod
    def account_proof(self,address,*,deadline):raise NotImplementedError
    @abstractmethod
    def challenge(self,header,*,deadline):raise NotImplementedError
    @abstractmethod
    def solve(self,job,*,deadline,check):raise NotImplementedError
    @abstractmethod
    def open(self,header,solution,*,deadline):raise NotImplementedError
    @abstractmethod
    def chunk(self,document_hash,raw,*,deadline):raise NotImplementedError
    @abstractmethod
    def finish(self,document_hash,*,retry,deadline):raise NotImplementedError


class ExternalDocumentJournal:
    """A separate finite signed store beneath an exact live node owner.

    No account-profile table/schema/key is opened. The existing owner's first
    metadata identity authenticates the complete bounded row set and head.
    It never signs a payment. All retained originals and consumed attempts
    survive close/reopen; there is no reset/delete/re-sign/retry API.
    SQLite pathname ownership currently requires Windows delete-denying handles;
    unsupported platforms fail closed rather than claiming equivalent fencing.
    """
    @classmethod
    def create(cls,owner,pin,*,check):return cls(owner,pin,create=True,check=check)
    @classmethod
    def open(cls,owner,pin,*,check):return cls(owner,pin,create=False,check=check)

    def __init__(self,owner,pin,*,create,check):
        if type(owner) is not NodeProfile or not callable(check):raise ValueError('GG_EXTERNAL_OWNED_PROFILE_REQUIRED')
        self.owner=owner;self.pin=protocol.validate_pin(pin);self._lock=threading.RLock()
        self._cancel=threading.Event();self._db=None;self._file=None;self._wal_file=None;self._failed=False;self._closed=False
        self._resource_retired=False;self._protected_owners=(owner,)
        self._owner_db=owner._db;self._owner_lease=owner._lease
        if (not owner.root.is_absolute() or '..' in owner.root.parts
                or str(owner.root).startswith(('\\\\','//'))):raise ValueError('GG_EXTERNAL_STORE_PATH')
        self.root=owner.root/'external-payment-sender';self.path=self.root/'originals.sqlite3';self.wal_path=self.path.with_name(self.path.name+'-wal')
        self._rows=[];self._tip=None;self._fault=''
        with owner._lock:
            self._owner_check();check()
            identity,_=owner.signers();self.owner_key=identity.pubkey().hex()
            if self.owner_key!=owner.descriptor()['public_keys'][0]:raise ValueError('GG_EXTERNAL_OWNER_IDENTITY')
            self._owner_identity=os.stat(owner.root,follow_symlinks=False)
            try:
                if create:
                    self.root.mkdir(mode=0o700);set_private_mode(self.root,0o700);sync_directory(owner.root)
                elif not self.root.is_dir():raise ValueError('GG_EXTERNAL_STORE_MISSING')
                _private_path(self.root,0o700);self._root_identity=os.stat(self.root,follow_symlinks=False)
                self._inventory()
                self._file=secure_open(self.path,os.O_RDWR|(os.O_CREAT|os.O_EXCL if create else 0),0o600,deny_delete=True)
                self._file_identity=os.fstat(self._file)
                self._wal_file=secure_open(self.wal_path,os.O_RDWR|(os.O_CREAT|os.O_EXCL if create else 0),0o600,deny_delete=True)
                self._wal_identity=os.fstat(self._wal_file);self._inventory()
                if create:
                    remaining=memoryview(_empty_database())
                    while remaining:
                        written=os.write(self._file,remaining)
                        if written<=0:raise OSError('GG_EXTERNAL_EMPTY_TEMPLATE_WRITE')
                        remaining=remaining[written:]
                    os.fsync(self._file);sync_directory(self.root)
                self._db=sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=0,isolation_level=None,check_same_thread=False)
                self._inventory()
                try:
                    option=sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE
                    self._db.setconfig(option,True)
                    retained_wal=self._db.getconfig(option)
                except (AttributeError,sqlite3.Error):raise ValueError('GG_EXTERNAL_STORE_DURABILITY') from None
                if retained_wal is not True:raise ValueError('GG_EXTERNAL_STORE_DURABILITY')
                # EXCLUSIVE precedes any database access: WAL then uses its
                # heap index and never opens an independently named SHM file.
                if self._db.execute('PRAGMA locking_mode=EXCLUSIVE').fetchone()!=('exclusive',):raise ValueError('GG_EXTERNAL_STORE_LOCKING')
                self._db.execute('PRAGMA trusted_schema=OFF');self._db.execute('PRAGMA temp_store=MEMORY')
                if self._db.execute('PRAGMA journal_mode').fetchone()!=('wal',):raise ValueError('GG_EXTERNAL_STORE_DURABILITY')
                self._db.execute('PRAGMA synchronous=EXTRA')
                if self._db.execute('PRAGMA synchronous').fetchone()!=(3,):raise ValueError('GG_EXTERNAL_STORE_DURABILITY')
                self._db.execute('PRAGMA max_page_count='+str(MAX_DATABASE//4096))
                self._db.execute('PRAGMA cache_size=-4096')
                if self._db.execute('PRAGMA wal_autocheckpoint=1').fetchone()!=(1,):raise ValueError('GG_EXTERNAL_STORE_DURABILITY')
                if self._db.execute('PRAGMA journal_size_limit='+str(MAX_WAL)).fetchone()!=(MAX_WAL,):raise ValueError('GG_EXTERNAL_STORE_DURABILITY')
                self._db.execute('BEGIN EXCLUSIVE');self._db.execute('COMMIT')
                if create:
                    self._schema()
                    if self._db.execute('SELECT count(*) FROM head').fetchone()!=(0,) or self._db.execute('SELECT count(*) FROM originals').fetchone()!=(0,):raise ValueError('GG_EXTERNAL_EMPTY_TEMPLATE')
                    self._commit_rows([],None)
                self._load();self._inventory();check();pipes.bind_owned_pipe(self,(owner,))
            except BaseException:
                self.close();raise

    def _owner_check(self):
        owner=self.owner
        if (owner._closed or owner._failed or getattr(owner,'_native_pipe_closing',False)
                or owner._db is None or owner._lease is None or owner._db is not self._owner_db
                or owner._lease!=self._owner_lease):raise ValueError('GG_EXTERNAL_OWNER_UNAVAILABLE')

    def _inventory(self):
        if any(is_link(p) for p in (self.root,*self.root.parents)):raise ValueError('GG_EXTERNAL_STORE_PATH')
        _private_path(self.owner.root,0o700);_private_path(self.root,0o700)
        if not os.path.samestat(self._owner_identity,os.stat(self.owner.root,follow_symlinks=False)) or not os.path.samestat(self._root_identity,os.stat(self.root,follow_symlinks=False)):
            raise ValueError('GG_EXTERNAL_STORE_IDENTITY')
        for path in self.root.iterdir():
            if path.name not in ('originals.sqlite3','originals.sqlite3-wal'):raise ValueError('GG_EXTERNAL_STORE_LAYOUT')
            _private_path(path,0o600);info=os.stat(path,follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>(MAX_WAL if path==self.wal_path else MAX_DATABASE):raise ValueError('GG_EXTERNAL_STORE_BOUNDARY')
        if self._file is not None:
            actual=os.stat(self.path,follow_symlinks=False)
            if not os.path.samestat(self._file_identity,actual) or not os.path.samestat(os.fstat(self._file),actual):raise ValueError('GG_EXTERNAL_STORE_IDENTITY')
        if self._wal_file is not None:
            actual=os.stat(self.wal_path,follow_symlinks=False)
            if not os.path.samestat(self._wal_identity,actual) or not os.path.samestat(os.fstat(self._wal_file),actual):raise ValueError('GG_EXTERNAL_STORE_IDENTITY')

    def _guard(self):
        self._owner_check()
        if self._closed or self._failed or self._cancel.is_set() or self._db is None:raise ValueError('GG_EXTERNAL_STORE_UNAVAILABLE')
        if self._fault:raise ValueError(self._fault)
        self._inventory()

    def _payment(self,raw):
        if type(raw) is not bytes or not 0<len(raw)<=MAX_DOCUMENT:raise ValueError('GG_EXTERNAL_DOCUMENT_BOUND')
        values=wire.decode_payment_document(raw,self.pin)
        if len(values)!=1:raise ValueError('GG_EXTERNAL_SINGLE_PAYMENT_REQUIRED')
        payment=values[0];body=payment['body']
        if body['version']!=2 or int(body['nonce'])>=2**64-1:raise ValueError('GG_EXTERNAL_EXECUTABLE_NONCE_REQUIRED')
        return payment,wire.intent_id(pack(payment)),hashlib.sha256(raw).hexdigest()

    def _head_body(self,rows,tip,*,fault=None):
        return dict(schema='gg.external-payment-sender-head.v1',owner_key=self.owner_key,
            genesis_hash=self.pin['genesis_hash'],count=len(rows),rows_sha256=hashlib.sha256(pack(rows)).hexdigest(),tip=tip,
            fault=self._fault if fault is None else fault)

    def _commit_rows(self,rows,tip):
        self._owner_check();self._inventory();identity,_=self.owner.signers()
        if identity.pubkey().hex()!=self.owner_key:raise ValueError('GG_EXTERNAL_OWNER_IDENTITY')
        if self._tip is not None and (tip is None or tip[0]<self._tip[0]
                or tip[0]==self._tip[0] and tip!=self._tip):
            raise ValueError('GG_EXTERNAL_CERTIFICATE_REWIND_OR_CONFLICT')
        body=self._head_body(rows,tip);record=pack(dict(body=body,signature=identity.sign_message(DOMAIN+pack(body)).hex()))
        try:
            self._db.execute('BEGIN IMMEDIATE');self._db.execute('DELETE FROM originals')
            for row in rows:
                self._db.execute('INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?)',
                    (row['id'],row['sender'],row['nonce'],row['txid'],row['document_hash'],base64.b64decode(row['document']),row['state'],int(row['attempted']),pack(row['receipt']) if row['receipt'] is not None else None))
            self._db.execute('INSERT OR REPLACE INTO head VALUES(1,?)',(record,));self._db.execute('COMMIT')
            if self._db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()!=(0,0,0):raise ValueError('GG_EXTERNAL_STORE_CHECKPOINT')
            self._rows=deepcopy(rows);self._tip=deepcopy(tip);self._inventory();self._load()
        except BaseException:
            self._failed=True
            if self._db.in_transaction:self._db.execute('ROLLBACK')
            raise

    def _schema(self):
        schema={name:sql for name,sql in self._db.execute("SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if schema!=_SQL or self._db.execute('PRAGMA application_id').fetchone()!=(APPLICATION_ID,) or self._db.execute('PRAGMA user_version').fetchone()!=(1,):raise ValueError('GG_EXTERNAL_STORE_SCHEMA')

    def _load(self):
        try:
            self._inventory()
            self._schema()
            found=self._db.execute('SELECT record FROM head WHERE id=1').fetchone()
            if found is None or type(found[0]) is not bytes or len(found[0])>8192:raise ValueError()
            record=unpack(found[0]);rows=[];nonces=set();ids=set()
            for number,sender,nonce,txid,digest,raw,state,attempted,receipt in self._db.execute('SELECT * FROM originals ORDER BY id LIMIT '+str(MAX_RECORDS+1)):
                if len(rows)>=MAX_RECORDS or number!=len(rows)+1 or state not in STATES or type(attempted) is not int or attempted not in (0,1):raise ValueError()
                payment,actual_txid,actual_hash=self._payment(raw)
                if (sender!=payment['body']['sender'] or nonce!=payment['body']['nonce'] or txid!=actual_txid or digest!=actual_hash
                        or (sender,nonce) in nonces or txid in ids or state=='SIGNED' and attempted or state in ('ATTEMPTED','DELIVERED') and not attempted):raise ValueError()
                nonces.add((sender,nonce));ids.add(txid);outcome=unpack(receipt) if receipt is not None else None
                if (state in ('APPLIED','REJECTED'))!=(outcome is not None):raise ValueError()
                if outcome is not None:
                    if (type(outcome) is not dict or set(outcome)!={'block','index','transaction_id','outcome','certificate_height'}
                            or type(outcome['block']) is not str or wire.HASH.fullmatch(outcome['block']) is None
                            or type(outcome['index']) is not int or not 0<=outcome['index']<wire.MAX_PAYMENTS
                            or outcome['transaction_id']!=txid or type(outcome['outcome']) is not str
                            or not 0<len(outcome['outcome'])<=64 or not outcome['outcome'].isascii() or not outcome['outcome'].isupper()
                            or type(outcome['certificate_height']) is not int or not 1<=outcome['certificate_height']<2**63
                            or (state=='APPLIED')!=(outcome['outcome']=='APPLIED')):raise ValueError()
                rows.append(dict(id=number,sender=sender,nonce=nonce,txid=txid,document_hash=digest,
                    document=base64.b64encode(raw).decode('ascii'),state=state,attempted=bool(attempted),receipt=outcome))
            if (type(record) is not dict or set(record)!={'body','signature'} or type(record['body']) is not dict
                    or record['body'].get('fault') not in ('','GG_EXTERNAL_CONFLICTING_CERTIFICATE','GG_EXTERNAL_CONFLICTING_RECEIPT')
                    or record['body']!=self._head_body(rows,record['body'].get('tip'),fault=record['body']['fault'])):raise ValueError()
            signature=record['signature']
            if type(signature) is not str or wire.SIGNATURE.fullmatch(signature) is None:raise ValueError()
            verify_signature(bytes.fromhex(self.owner_key),DOMAIN+pack(record['body']),bytes.fromhex(signature))
            tip=record['body']['tip']
            if tip is not None and (type(tip) is not list or len(tip)!=2 or type(tip[0]) is not int or tip[0]<1 or type(tip[1]) is not str or wire.HASH.fullmatch(tip[1]) is None):raise ValueError()
            self._rows=rows;self._tip=tip;self._fault=record['body']['fault']
        except (ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            self._failed=True;raise ValueError('GG_EXTERNAL_STORE_AUTHENTICATION_FAILED') from None

    def _row(self,original):
        self._guard();self._load()
        if type(original) is not ExternalSignedOriginal or original._book is not self:raise ValueError('GG_EXTERNAL_RETAINED_ORIGINAL_REQUIRED')
        if not 1<=original._number<=len(self._rows):raise ValueError('GG_EXTERNAL_ORIGINAL_CHANGED')
        row=self._rows[original._number-1]
        if row['document_hash']!=original._hash:raise ValueError('GG_EXTERNAL_ORIGINAL_CHANGED')
        return deepcopy(row)

    def retain(self,raw,*,check):
        if not callable(check):raise ValueError('GG_EXTERNAL_CHECK_REQUIRED')
        with self._lock,self.owner._lock:
            self._guard();check();self._guard();self._load();payment,txid,digest=self._payment(raw);body=payment['body']
            for row in self._rows:
                if row['txid']==txid or (row['sender'],row['nonce'])==(body['sender'],body['nonce']):
                    if row['document_hash']!=digest:raise ValueError('GG_EXTERNAL_NONCE_OR_TRANSACTION_CONFLICT')
                    return ExternalSignedOriginal(self,row['id'],digest,token=_TOKEN)
            if len(self._rows)>=MAX_RECORDS:raise ValueError('GG_EXTERNAL_STORE_FULL')
            row=dict(id=len(self._rows)+1,sender=body['sender'],nonce=body['nonce'],txid=txid,document_hash=digest,
                document=base64.b64encode(raw).decode('ascii'),state='SIGNED',attempted=False,receipt=None)
            self._commit_rows([*self._rows,row],self._tip)
            return ExternalSignedOriginal(self,row['id'],digest,token=_TOKEN)

    def status(self,original):
        with self._lock,self.owner._lock:
            row=self._row(original)
            return {key:deepcopy(row[key]) for key in ('sender','nonce','txid','document_hash','state','attempted','receipt')}

    def _replace(self,row,*,tip=None):
        rows=deepcopy(self._rows);rows[row['id']-1]=row
        self._commit_rows(rows,self._tip if tip is None else tip)

    def _accept_tip(self,packet,*,minimum=None):
        tip=list(certificate_tip({key:packet[key] for key in protocol.BASE|({'committee_transitions'} if 'committee_transitions' in packet else set())},self.pin))
        for floor in (self._tip,minimum):
            if floor is not None and tip[0]==floor[0] and tip!=floor:
                self._fault='GG_EXTERNAL_CONFLICTING_CERTIFICATE';self._commit_rows(self._rows,self._tip)
                raise ValueError(self._fault)
            if floor is not None and tip[0]<floor[0]:raise ValueError('GG_EXTERNAL_CERTIFICATE_REWIND_OR_CONFLICT')
        return tip

    @property
    def cancellation(self):
        """Use this exact Event when constructing the caller's verifier."""
        return self._cancel

    def _verification(self,*,deadline=None,relay=None,expected=None):
        context=owned.current(required=True)
        if (type(context) is not owned.OwnedPublicVerification
                or expected is not None and context is not expected
                or context.owner is not self.owner or context.pin!=self.pin
                or context._caller_cancel is not self.cancellation
                or deadline is not None and context.deadline!=deadline):
            raise ValueError('GG_EXTERNAL_OWNED_VERIFICATION_BINDING')
        if getattr(native._verify_public,'_owned_public_verification_v1',False) is not True:
            raise ValueError('GG_OWNED_PUBLIC_VERIFIER_HOOK_REQUIRED')
        context.check()
        if owned.current(required=True) is not context:raise ValueError('GG_EXTERNAL_OWNED_VERIFICATION_BINDING')
        if relay is not None and (getattr(relay,'verification',None) is not context
                or Path(relay.binary)!=context.binary or relay.stamp!=context.stamp):
            raise ValueError('GG_EXTERNAL_OWNED_VERIFICATION_BINDING')
        return context

    def send_once(self,original,relay,*,check,deadline):
        if (not callable(check) or type(deadline) not in (int,float) or not math.isfinite(deadline)
                or not 0<deadline-time.monotonic()<=MAX_SECONDS):raise ValueError('GG_EXTERNAL_FINITE_BUDGET_REQUIRED')
        if not isinstance(relay,ExternalPaymentRelay):raise ValueError('GG_EXTERNAL_BOUNDED_RELAY_REQUIRED')
        with self._lock:
            with self.owner._lock:
                row=self._row(original)
                if row['state']!='SIGNED':return self.status(original)
            context=self._verification(deadline=deadline,relay=relay)
            expected_state='SIGNED'
            def guard():
                self._verification(deadline=deadline,relay=relay,expected=context)
                check();self._guard();relay.check();self._guard()
                self._verification(deadline=deadline,relay=relay,expected=context)
                if time.monotonic()>=deadline:raise ValueError('GG_EXTERNAL_SEND_DEADLINE')
                if relay.owner is not self.owner or relay.pin!=self.pin:raise ValueError('GG_EXTERNAL_RELAY_BINDING')
                with self.owner._lock:
                    current=self._row(original)
                    if current['state']!=expected_state:raise _OriginalStateChanged()
                return current
            try:
                row=guard();actual_stamp=native._validate_binary_at(native.TOOLS,relay.binary)
                if actual_stamp!=relay.stamp:raise ValueError('GG_EXTERNAL_NATIVE_CHANGED')
                packet=deepcopy(relay.account_proof(row['sender'],deadline=deadline));row=guard()
                verified=financial.verify_account(packet,self.pin,row['sender'],binary=relay.binary,stamp=relay.stamp);row=guard()
                tip=self._accept_tip(packet);nonce=int(verified['financial_account']['nonce']) if verified['financial_account_exists'] else 0
                with self.owner._lock:
                    row=self._row(original)
                    if nonce>int(row['nonce']):
                        row['state']='NONCE_UNRESOLVED';self._replace(row,tip=tip);return self.status(original)
                    if nonce<int(row['nonce']):return dict(self.status(original),delivery_wait='EARLIER_NONCE_REQUIRED')
                raw=base64.b64decode(row['document']);payment=unpack(raw)['payments'][0];body=payment['body']
                if not verified['financial_account_exists'] or int(verified['financial_account']['balance_atomic'])<int(body['amount_atomic'])+int(body['max_fee_atomic']):raise ValueError('GG_EXTERNAL_REVIEW_FUNDS')
                if int(body['max_fee_atomic'])<int(economy.minimum_fee(self.pin['genesis']['protocol']['economics'],len(pack(payment)))):raise ValueError('GG_EXTERNAL_REVIEW_FEE')
                header=inbox.document_header(raw,self.pin);challenge=deepcopy(relay.challenge(deepcopy(header),deadline=deadline));guard()
                if type(challenge) is not dict or set(challenge)!={'schema','job','certificate','monetary_reward_asserted'} or challenge['schema']!='gg.protocol.relay-admission-challenge.v1' or challenge['monetary_reward_asserted'] is not False:raise ValueError('GG_EXTERNAL_ADMISSION_CHALLENGE')
                job=inbox.admission_job(header,challenge['certificate'],self.pin,relay.worker_key,relay.receiver_key,binary=relay.binary,stamp=relay.stamp)
                if challenge['job']!=job:raise ValueError('GG_EXTERNAL_ADMISSION_CHALLENGE')
                tip=self._accept_tip(challenge['certificate'],minimum=tip)
                def fresh_window():
                    # admission_job just SDK-verified this exact same-genesis
                    # certificate. Freshness is an additional local wait policy;
                    # it grants no execution and cannot eliminate a later race.
                    now=time.time_ns()
                    window=assess_work_window(challenge['certificate'],self.pin,
                        now_ns=now,max_certificate_age_ns=MAX_CERTIFICATE_AGE_NS)
                    if window['header_time_ns']-now>MAX_CERTIFICATE_AGE_NS:
                        window=dict(window,ready=False,reason='CERTIFICATE_FROM_FUTURE')
                    return window
                window=fresh_window()
                if not window['ready']:return dict(self.status(original),delivery_wait='WAIT_FOR_CERTIFIED_WORK_WINDOW',work_window=window)
                solution=deepcopy(relay.solve(deepcopy(job),deadline=deadline,check=guard));guard()
                economy.verify_work(job,solution,challenge['certificate']['state']['height']);guard()
                with self.owner._lock:
                    row=self._row(original)
                    tip=self._accept_tip(challenge['certificate'],minimum=tip)
                    window=fresh_window()
                    if not window['ready']:return dict(self.status(original),delivery_wait='WAIT_FOR_CERTIFIED_WORK_WINDOW',work_window=window)
                    row.update(state='ATTEMPTED',attempted=True);self._replace(row,tip=tip)
                    expected_state='ATTEMPTED'
                # No public original byte crosses the mutation boundary before
                # the exact consumed attempt/head are durably committed. Each
                # callback can reenter observe(), so retire as soon as a fresh
                # authenticated row has any other durable disposition.
                try:
                    guard();opened=deepcopy(relay.open(deepcopy(header),deepcopy(solution),deadline=deadline));guard()
                    if type(opened) is not dict or opened.get('state')!='UPLOAD_OPEN' or type(opened.get('offset')) is not int or opened['offset']!=0:raise ValueError('GG_EXTERNAL_UPLOAD_OUTCOME')
                    chunk=deepcopy(relay.chunk(row['document_hash'],raw,deadline=deadline));guard()
                    if type(chunk) is not dict or type(chunk.get('offset')) is not int or chunk['offset']!=len(raw):raise ValueError('GG_EXTERNAL_UPLOAD_OUTCOME')
                    finished=deepcopy(relay.finish(row['document_hash'],retry=False,deadline=deadline));guard()
                    if type(finished) is not dict or finished.get('state')!='DURABLE_RECEIVER_ORIGINALS' or finished.get('document_hash')!=row['document_hash']:raise ValueError('GG_EXTERNAL_UPLOAD_OUTCOME')
                    with self.owner._lock:
                        row=self._row(original);row['state']='DELIVERED';self._replace(row)
                except _OriginalStateChanged:raise
                except Exception:raise ValueError('GG_EXTERNAL_DELIVERY_UNRESOLVED') from None
                return self.status(original)
            except _OriginalStateChanged:return self.status(original)

    def observe(self,original,packet,*,check,binary=None,stamp=None):
        """Only a verified exact transaction receipt can dispose an original."""
        if not callable(check):raise ValueError('GG_EXTERNAL_CHECK_REQUIRED')
        packet=deepcopy(packet)
        with self._lock,self.owner._lock:
            context=self._verification()
            row=self._row(original);check();row=self._row(original)
            self._verification(expected=context)
            binary=context.binary if binary is None else Path(binary)
            if binary!=context.binary or stamp is not None and stamp!=context.stamp:raise ValueError('GG_EXTERNAL_OWNED_VERIFICATION_BINDING')
            actual=native._validate_binary_at(native.TOOLS,binary)
            if stamp is not None and actual!=stamp:raise ValueError('GG_EXTERNAL_NATIVE_CHANGED')
            result=financial.verify_receipt(packet,self.pin,expected_transaction_id=row['txid'],binary=binary,stamp=actual);check();row=self._row(original)
            self._verification(expected=context)
            receipt=result.get('financial_receipt',{});original_payment=unpack(base64.b64decode(row['document']))['payments'][0]
            expected=packet.get('expected_financial_receipt',{})
            if (result.get('financial_receipt_verified') is not True or packet.get('financial_receipt',{}).get('payment')!=original_payment
                    or expected.get('transaction_id')!=row['txid'] or receipt.get('transaction_id')!=row['txid']):raise ValueError('GG_EXTERNAL_EXACT_RECEIPT_REQUIRED')
            tip=self._accept_tip(packet);outcome=receipt['outcome']
            disposition=dict(block=expected['block'],index=expected['index'],transaction_id=row['txid'],outcome=outcome,certificate_height=int(result['certificate_height']))
            previous=row['receipt']
            if previous is not None:
                same_event=(previous['block'],previous['index'])==(disposition['block'],disposition['index'])
                if (same_event and previous['outcome']!=outcome
                        or row['state']=='APPLIED' and outcome=='APPLIED' and not same_event):
                    self._fault='GG_EXTERNAL_CONFLICTING_RECEIPT';self._commit_rows(self._rows,self._tip)
                    raise ValueError(self._fault)
                if row['state']=='APPLIED' and outcome!='APPLIED':
                    # Another producer can carry a later rejected duplicate.
                    # Its valid receipt never erases this exact known payment.
                    self._replace(row,tip=tip);return self.status(original)
            row.update(state='APPLIED' if outcome=='APPLIED' else 'REJECTED',receipt=disposition)
            self._replace(row,tip=tip);return self.status(original)

    def request_stop(self):self._cancel.set()

    def close(self):
        if self._resource_retired:return
        self.request_stop()
        if not self._lock.acquire(blocking=False):raise pipes.NativePipeStopPending()
        try:
            if self._db is not None:self._db.close();self._db=None
            if self._wal_file is not None:os.close(self._wal_file);self._wal_file=None
            if self._file is not None:os.close(self._file);self._file=None
            self._closed=True;self._resource_retired=True;pipes.release_owned_pipe(self)
        finally:self._lock.release()
