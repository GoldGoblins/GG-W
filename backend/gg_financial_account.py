"""Independent protected native account and durable exact payment originals.

No import-time key, database, process, listener or network operation. An account
has no node/producer/voter authority. Signing is an explicit finite operation.
Nonce consumption is not attribution of a particular payment's receipt.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from contextlib import closing
from dataclasses import dataclass
from functools import partial
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import stat
import threading
from types import MappingProxyType

from backend.application_paths import DATA_HOME
from backend import gg_protected_journal as journals
from backend import gg_financial_dag as financial,gg_financial_wire as wire,gg_node_vault as vault
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_dag_segmented import validate_native_pin
from backend.gg_ed25519 import Keypair,verify_signature
from backend.gg_account_address import parse_address,format_address
from backend.gg_node_store import pack,unpack,_private_path
from backend.gg_consensus_membership import label_wire
from backend.gg_lossless_wire import CHUNK_BYTES
from backend.platform_files import is_link,secure_open,set_private_mode,sync_directory
from backend.platform_support import file_locks

ROOT=Path(DATA_HOME).expanduser().resolve()/'goldgoblins/financial-accounts'
NAME=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,31}')
DOMAIN=b'GG-FINANCIAL-ACCOUNT-PROFILE-v1\0'
SCHEMA='gg.financial.account-profile.v1'
PROTOCOL_SCHEMA='gg.financial.account-profile.v2'
ARCHIVE_SCHEMA='gg.financial.account-profile.v3'
ARCHIVE_PROTOCOL_SCHEMA='gg.financial.account-profile.v4'
OPERATION_GUARD_SCHEMA='gg.financial.account-profile.v5'
ARCHIVE_OPERATION_GUARD_SCHEMA='gg.financial.account-profile.v6'
PAYMENT_GUARD_SCHEMA='gg.financial.account-profile.v7'
ARCHIVE_PAYMENT_GUARD_SCHEMA='gg.financial.account-profile.v8'
CANCELLATION_CHAIN_SCHEMA='gg.financial.account-profile.v9'
ARCHIVE_CANCELLATION_CHAIN_SCHEMA='gg.financial.account-profile.v10'
CANCELLATION_CHAIN_SCHEMAS=(CANCELLATION_CHAIN_SCHEMA,ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
PAYMENT_GUARD_SCHEMAS=(PAYMENT_GUARD_SCHEMA,ARCHIVE_PAYMENT_GUARD_SCHEMA,*CANCELLATION_CHAIN_SCHEMAS)
PROTOCOL_SCHEMAS=(PROTOCOL_SCHEMA,ARCHIVE_PROTOCOL_SCHEMA,OPERATION_GUARD_SCHEMA,ARCHIVE_OPERATION_GUARD_SCHEMA,*PAYMENT_GUARD_SCHEMAS)
ARCHIVED_SCHEMAS=(ARCHIVE_SCHEMA,ARCHIVE_PROTOCOL_SCHEMA,ARCHIVE_OPERATION_GUARD_SCHEMA,ARCHIVE_PAYMENT_GUARD_SCHEMA,ARCHIVE_CANCELLATION_CHAIN_SCHEMA)
OPERATION_GUARD_SCHEMAS=(OPERATION_GUARD_SCHEMA,ARCHIVE_OPERATION_GUARD_SCHEMA,*PAYMENT_GUARD_SCHEMAS)
MAX_OPERATION_SUBMISSIONS=4096
MAX_RECORD=1024*1024
MAX_FILE=2*1024**3
MAX_BATCHES=65535
MAX_NONCE=2**64-1
PENDING_AUTH_CACHE_BYTES=8*1024*1024
APP_ID=0x47474131
BASE={'schema','genesis','genesis_hash','state','signed_header'}
SQL={
 'state':"CREATE TABLE state(id INTEGER PRIMARY KEY CHECK(id=1),record BLOB NOT NULL CHECK(typeof(record)='blob'))",
 'batches':"CREATE TABLE batches(id INTEGER PRIMARY KEY CHECK(id>0),start_nonce TEXT NOT NULL,end_nonce TEXT NOT NULL,previous TEXT NOT NULL,hash TEXT NOT NULL UNIQUE,document BLOB NOT NULL CHECK(typeof(document)='blob'))"
}
FIELDS={'schema','public_key','label','key_storage','protected_key','anchor','next_nonce','batch_count','batch_head','certificate','fault'}
ARCHIVE_FIELDS=FIELDS|{'journal'}
SQL_ARCHIVE={**SQL,**journals.CATALOG_SQL}
FAULTS=('', 'GG_ACCOUNT_CONFLICTING_CERTIFICATE','GG_ACCOUNT_UNEXPECTED_NONCE')
_REVIEW_TOKEN=object()


@dataclass(frozen=True,slots=True)
class _RelayPaymentUpload:
    account: AccountProfile
    database: sqlite3.Connection
    lease: object
    genesis_hash: str
    sender: str
    document_hash: str
    batch: int
    first_nonce: str
    end_nonce: str
    document_bytes: int
    previous_head: str
    chunk_digests: tuple[bytes,...]


def _new_key():return Keypair()


def profile_path(name, *, directory=None):
    if type(name) is not str or not NAME.fullmatch(name):raise ValueError('GG_ACCOUNT_PROFILE_NAME')
    if directory is not None and not Path(directory).is_absolute():raise ValueError('GG_ACCOUNT_PROFILE_PATH')
    root=Path(ROOT if directory is None else directory).absolute()
    if '..' in root.parts or str(root).startswith(('\\\\','//')) or any(is_link(path) for path in (root,*root.parents)):raise ValueError('GG_ACCOUNT_PROFILE_PATH')
    return root/name


def saved_profile_choices(anchor, *, exclude=()):
    """List closed same-chain accounts from their signed public metadata."""
    root=Path(ROOT)
    if not root.is_dir():return []
    if any(is_link(part) for part in (root,*root.parents)):raise ValueError('GG_ACCOUNT_PROFILE_PATH')
    _private_path(root,0o700)
    rows=[]
    for entry in sorted(root.iterdir()):
        if entry.name in exclude or NAME.fullmatch(entry.name) is None:continue
        try:
            folder=profile_path(entry.name)
            path=folder/'account.sqlite3'
            if not path.is_file() or path.stat().st_nlink!=1:continue
            _private_path(folder,0o700);_private_path(path,0o600)
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=0)) as db:
                db.execute('PRAGMA trusted_schema=OFF')
                if db.execute('PRAGMA application_id').fetchone()!=(APP_ID,):continue
                row=db.execute("SELECT record FROM state WHERE id=1 AND typeof(record)='blob' AND length(record)<=?",(MAX_RECORD,)).fetchone()
            if row is None:continue
            raw=bytes(row[0]);envelope=unpack(raw);body=envelope['body']
            if (pack(envelope)!=raw or set(envelope)!={'body','signature'} or body['schema'] not in PROTOCOL_SCHEMAS
                    or body['anchor']!=anchor or body['fault']):continue
            address=financial.account_address(body['public_key']);label=body['label'];label_wire(label)
            verify_signature(bytes.fromhex(address),DOMAIN+b'HEAD\0'+pack(body),bytes.fromhex(envelope['signature']))
            rows.append({'profile':entry.name,'label':label,'address':format_address(address)})
        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,RecursionError):
            # Busy, damaged and unrelated profiles stay out of this picker.
            continue
    return rows


def _empty(address):return hashlib.sha256(DOMAIN+b'EMPTY\0'+address.encode('ascii')).hexdigest()


class _AccountReview:
    """Immutable in-process intent; never constructible from peer JSON."""
    __slots__=('_owner','_anchor','_head','_context','_start','_outputs','_fees')
    def __init__(self,owner,anchor,head,context,start,outputs,*,fees=None,token=None):
        if token is not _REVIEW_TOKEN:raise ValueError('GG_ACCOUNT_REVIEW_REQUIRED')
        for name,value in zip(self.__slots__,(owner,anchor,head,context,start,tuple(outputs),tuple(fees or ('0',)*len(outputs)))):object.__setattr__(self,name,value)
    def __setattr__(self,name,value):raise AttributeError('immutable payment review')
    def __repr__(self):return '<GG reviewed public payment intent>'
    def summary(self):
        return {'sender':self._owner[1],'display_sender':format_address(self._owner[1]),'payments':len(self._outputs),'total_atomic':str(sum(int(amount) for _,amount in self._outputs)),
                'max_total_fee_atomic':str(sum(int(fee) for fee in self._fees)),
                'first_nonce':str(self._start),'signatures_created':False,'payments_executed_asserted':False}


class _OperationReview:
    __slots__=('_owner','_head','_context','_intent','_fee','_replacement')
    def __init__(self,owner,head,context,intent,fee,replacement,*,token=None):
        if token is not _REVIEW_TOKEN:raise ValueError('GG_ACCOUNT_REVIEW_REQUIRED')
        for name,value in zip(self.__slots__,(owner,head,context,pack(intent),pack(fee),replacement)):object.__setattr__(self,name,value)
    def __setattr__(self,name,value):raise AttributeError('immutable operation review')
    def summary(self):
        fee=unpack(self._fee);intent=unpack(self._intent)
        result={'kind':next(iter(intent)),'sender':fee['sender'],'display_sender':format_address(fee['sender']),'nonce':fee['nonce'],'operation_root':fee['operation_root'],
                'max_fee_atomic':fee['max_fee_atomic'],'replaces_pending_nonce':self._replacement,
                'signatures_created':False,'payment_execution_asserted':False}
        if 'holder_claim' in intent:result['holder_claim_atomic']=intent['holder_claim']['amount_atomic']
        return result


class AccountProfile:
    def __init__(self,name,*,binary=None,stamp=None,directory=None):
        self.name=name;self.root=profile_path(name,directory=directory);self._lock=threading.RLock()
        self._db=None;self._lease=None;self._key=None;self._body=None;self._record_hash=None
        self._closed=False;self._failed=False;self._account=None;self._tip=None
        self._db_changes=0;self._db_version=None;self._review_owner=object()
        # Owned verifier configuration only; no serialized peer value sets it.
        self._binary=binary;self._stamp=stamp;self._segments=None;self._journal_view=None;self._store_version=1
        self._latest_nonce_batch=None;self._latest_cancel_batch=None
        self._verified_pending_original=None
        self._read_only=False

    def __repr__(self):return '<GG independent protected account profile>'

    @classmethod
    def create(cls,name,*,label,binary=None,stamp=None):
        label_wire(label);profile=cls(name,binary=binary,stamp=stamp)
        try:
            if vault.provider()=='SCRYPT_AES256_GCM':
                from backend.portable_wallet_vault import require_unlocked
                require_unlocked()
            profile.root.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            set_private_mode(profile.root.parent,0o700);_private_path(profile.root.parent,0o700)
            try:profile.root.mkdir(mode=0o700)
            except FileExistsError:raise ValueError('GG_ACCOUNT_PROFILE_EXISTS_USE_OPEN') from None
            set_private_mode(profile.root,0o700);profile._acquire(create=True)
            profile._key=_new_key();address=profile._key.pubkey().hex()
            cipher=vault.crypt(bytes(profile._key),address,'financial_account',profile.root)
            profile._body={'schema':SCHEMA,'public_key':address,'label':label,'key_storage':vault.provider(),
                'protected_key':base64.b64encode(cipher).decode('ascii'),'anchor':None,'next_nonce':'0',
                'batch_count':0,'batch_head':_empty(address),'certificate':None,'fault':''}
            profile._connect(create=True);profile._db.execute('BEGIN IMMEDIATE')
            for sql in SQL.values():profile._db.execute(sql)
            profile._put();profile._commit();sync_directory(profile.root)
            return profile
        except BaseException:profile.close();raise

    @classmethod
    def open(cls,name,*,binary=None,stamp=None,check=lambda:None,directory=None,
             expected_anchor=None,expected_address=None,replay_progress=None,payment_replay_progress=None,
             read_only=False):
        profile=cls(name,binary=binary,stamp=stamp,directory=directory)
        profile._read_only=read_only
        try:
            profile._acquire(create=False);profile._connect(create=False)
            source_version=profile._db.execute('PRAGMA data_version').fetchone()[0]
            expected_sql=SQL if profile._store_version==1 else SQL_ARCHIVE
            actual_sql=dict(profile._db.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"))
            if (actual_sql!=expected_sql
                    or profile._db.execute("SELECT count(*) FROM sqlite_master WHERE type IN ('trigger','view')").fetchone()!=(0,)
                    or profile._db.execute('PRAGMA quick_check(1)').fetchone()!=('ok',)):raise ValueError('GG_ACCOUNT_STORE_SCHEMA')
            rows=list(profile._db.execute('SELECT id,length(record),typeof(record) FROM state'))
            if len(rows)!=1 or rows[0][0]!=1 or rows[0][2]!='blob' or not 0<rows[0][1]<=MAX_RECORD:raise ValueError('GG_ACCOUNT_STORE_RECORD')
            raw=bytes(profile._db.execute('SELECT record FROM state WHERE id=1').fetchone()[0]);envelope=unpack(raw)
            if not isinstance(envelope,dict) or set(envelope)!={'body','signature'}:raise ValueError('GG_ACCOUNT_STORE_RECORD')
            body=envelope['body']
            schema=body.get('schema') if isinstance(body,dict) else None
            archived=schema in ARCHIVED_SCHEMAS
            expected_fields=((ARCHIVE_FIELDS if archived else FIELDS)
                |({'operation_submissions'} if schema in OPERATION_GUARD_SCHEMAS else set())
                |({'payment_submissions'} if schema in PAYMENT_GUARD_SCHEMAS else set()))
            if (not isinstance(body,dict) or set(body)!=expected_fields
                    or schema not in (SCHEMA,ARCHIVE_SCHEMA,*PROTOCOL_SCHEMAS)
                    or archived!=(profile._store_version==2)
                    or body['key_storage'] not in ('WINDOWS_DPAPI','SCRYPT_AES256_GCM') or body['fault'] not in FAULTS
                    or (type(body['batch_count']) is not str if archived else type(body['batch_count']) is not int or not 0<=body['batch_count']<=MAX_BATCHES)
                    or type(body['protected_key']) is not str or len(body['protected_key'])>8192):raise ValueError('GG_ACCOUNT_STORE_RECORD')
            address=financial.account_address(body['public_key']);label_wire(body['label'])
            wire.counter(body['next_nonce'],maximum=MAX_NONCE)
            if type(body['batch_head']) is not str or not wire.HASH.fullmatch(body['batch_head']):raise ValueError('GG_ACCOUNT_STORE_RECORD')
            signature=envelope['signature']
            if type(signature) is not str or not wire.SIGNATURE.fullmatch(signature):raise ValueError('GG_ACCOUNT_STORE_RECORD')
            verify_signature(bytes.fromhex(address),DOMAIN+b'HEAD\0'+pack(body),bytes.fromhex(signature))
            if (expected_anchor is not None and body['anchor']!=expected_anchor
                    or expected_address is not None and address!=expected_address):
                raise ValueError('GG_ACCOUNT_SAVED_SOURCE_CHANGED')
            if not read_only:
                cipher=base64.b64decode(body['protected_key'],validate=True)
                secret=vault.crypt(cipher,address,'financial_account',profile.root,decrypt=True,storage=body['key_storage'])
                if len(secret)!=64 or secret[32:].hex()!=address:raise ValueError('GG_ACCOUNT_VAULT_INVALID')
                profile._key=Keypair.from_seed(secret[:32]);del secret
                if profile._key.pubkey().hex()!=address:raise ValueError('GG_ACCOUNT_VAULT_INVALID')
            if archived:body['batch_count']=journals.number(body['batch_count'],allow_int=False)
            profile._body=body;profile._record_hash=hashlib.sha256(raw).digest()
            if body['anchor'] is not None:profile._validate_anchor(body['anchor'])
            elif body['certificate'] is not None or body['batch_count'] or body['next_nonce']!='0':raise ValueError('GG_ACCOUNT_ANCHOR_REQUIRED')
            if archived:
                journals.validate_head(body['journal'],'ACCOUNT_ORIGINALS',body['batch_count'])
                if read_only and body['journal']['pending'] is not None:
                    raise ValueError('GG_ACCOUNT_JOURNAL_RECOVERY_REQUIRED')
                profile._segments=profile._new_segments()
            if body['certificate'] is not None:
                check()
                result,tip=profile._verify_account(body['certificate']);profile._account=result;profile._tip=tip
                if profile._nonce(result)>int(body['next_nonce']) and body['fault']!='GG_ACCOUNT_UNEXPECTED_NONCE':raise ValueError('GG_ACCOUNT_STORE_NONCE')
            operation_entries,payment_entries=profile._replay_batches(check,collect_submissions=True,progress=replay_progress,
                payment_progress=payment_replay_progress)
            profile._seal_store()
            if schema in OPERATION_GUARD_SCHEMAS:
                profile._validate_operation_submissions(expected=operation_entries)
            if schema in PAYMENT_GUARD_SCHEMAS:
                profile._validate_payment_submissions(expected=payment_entries)
            if profile._db_version!=source_version or profile._db.execute('PRAGMA data_version').fetchone()[0]!=source_version:
                raise ValueError('GG_ACCOUNT_STORE_CHANGED')
            if archived and body['journal']['pending'] is not None:profile._archive_prefix(check=check)
            if not read_only and schema in (PROTOCOL_SCHEMA,ARCHIVE_PROTOCOL_SCHEMA) and not body['fault']:
                profile._ensure_operation_guard(check=check)
            return profile
        except sqlite3.Error as error:
            profile.close();code=getattr(error,'sqlite_errorcode',0)&255
            raise ValueError('GG_ACCOUNT_PROFILE_IN_USE' if code in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED) else 'GG_ACCOUNT_STORE_CORRUPT') from None
        except (ValueError,KeyError,TypeError,UnicodeError,OverflowError,RecursionError) as error:
            profile.close()
            if isinstance(error,ValueError) and str(error) in ('GG_ACCOUNT_PROFILE_IN_USE','GG_ACCOUNT_SAVED_SOURCE_CHANGED',
                    'GG_ACCOUNT_JOURNAL_RECOVERY_REQUIRED'):raise
            raise ValueError('GG_ACCOUNT_PROFILE_INVALID_OR_UNAVAILABLE') from None
        except BaseException:profile.close();raise

    def _acquire(self,*,create):
        if not self.root.is_dir() or any(is_link(path) for path in (self.root,*self.root.parents)):raise ValueError('GG_ACCOUNT_PROFILE_MISSING_OR_LINK')
        _private_path(self.root.parent,0o700);_private_path(self.root,0o700)
        path=self.root/'owner.lock'
        self._lease=secure_open(path,os.O_RDWR|(os.O_CREAT|os.O_EXCL if create else 0),0o600)
        if create:os.write(self._lease,b'0');os.fsync(self._lease)
        info=os.fstat(self._lease)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size!=1:raise ValueError('GG_ACCOUNT_PROFILE_LOCK_INVALID')
        _private_path(path,0o600)
        try:file_locks.flock(self._lease,file_locks.LOCK_EX|file_locks.LOCK_NB)
        except BlockingIOError:
            os.close(self._lease);self._lease=None;raise ValueError('GG_ACCOUNT_PROFILE_IN_USE') from None

    def _connect(self,*,create):
        path=self.root/'account.sqlite3'
        flags=os.O_RDONLY if self._read_only else os.O_RDWR|(os.O_CREAT|os.O_EXCL if create else 0)
        fd=secure_open(path,flags,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>MAX_FILE:raise ValueError('GG_ACCOUNT_STORE_FILE')
        finally:os.close(fd)
        _private_path(path,0o600)
        mode='ro' if self._read_only else 'rw'
        self._db=sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True,timeout=0,isolation_level=None,check_same_thread=False)
        if self._db.execute('PRAGMA page_size').fetchone()!=(4096,):raise ValueError('GG_ACCOUNT_STORE_PAGE_SIZE')
        for sql in ('PRAGMA trusted_schema=OFF','PRAGMA temp_store=MEMORY','PRAGMA cache_size=-2048'):self._db.execute(sql)
        if self._read_only:
            self._db.execute('PRAGMA query_only=ON')
            self._store_version=self._db.execute('PRAGMA user_version').fetchone()[0]
            if (self._db.execute('PRAGMA application_id').fetchone()!=(APP_ID,) or self._store_version not in (1,2)
                    or self._db.execute('PRAGMA journal_mode').fetchone()!=('delete',)):
                raise ValueError('GG_ACCOUNT_STORE_VERSION')
            return
        if self._db.execute('PRAGMA journal_mode=DELETE').fetchone()!=('delete',):raise ValueError('GG_ACCOUNT_STORE_DURABILITY')
        self._db.execute('PRAGMA synchronous=EXTRA')
        if self._db.execute('PRAGMA synchronous').fetchone()!=(3,):raise ValueError('GG_ACCOUNT_STORE_DURABILITY')
        if self._db.execute('PRAGMA locking_mode=EXCLUSIVE').fetchone()!=('exclusive',):raise ValueError('GG_ACCOUNT_STORE_LOCKING')
        self._db.execute('BEGIN EXCLUSIVE');self._db.execute('COMMIT');self._db.execute('PRAGMA max_page_count='+str(MAX_FILE//4096))
        if create:self._db.execute('PRAGMA application_id='+str(APP_ID));self._db.execute('PRAGMA user_version=1')
        else:
            self._store_version=self._db.execute('PRAGMA user_version').fetchone()[0]
            if self._db.execute('PRAGMA application_id').fetchone()!=(APP_ID,) or self._store_version not in (1,2):raise ValueError('GG_ACCOUNT_STORE_VERSION')

    def _put(self):
        body=deepcopy(self._body)
        if body['schema'] in ARCHIVED_SCHEMAS:body['batch_count']=str(body['batch_count'])
        raw=pack({'body':body,'signature':self._key.sign_message(DOMAIN+b'HEAD\0'+pack(body)).hex()})
        if len(raw)>MAX_RECORD:raise ValueError('GG_ACCOUNT_STORE_SIZE')
        self._db.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(raw,));self._record_hash=hashlib.sha256(raw).digest()

    def _seal_store(self):
        self._db_changes=self._db.total_changes;self._db_version=self._db.execute('PRAGMA data_version').fetchone()[0];self._refresh_journal_view()

    def _commit(self):self._db.execute('COMMIT');self._seal_store()

    def _check(self):
        if self._closed or self._failed or self._db is None or self._key is None and not self._read_only:
            raise ValueError('GG_ACCOUNT_PROFILE_UNAVAILABLE')
        if self._body['fault']:raise ValueError(self._body['fault'])
        if self._db.total_changes!=self._db_changes or self._db.execute('PRAGMA data_version').fetchone()[0]!=self._db_version:
            self._failed=True;raise ValueError('GG_ACCOUNT_STORE_CHANGED')
        rows=self._db.execute('SELECT length(record),typeof(record) FROM state WHERE id=1').fetchone()
        if rows is None or rows[1]!='blob' or not 0<rows[0]<=MAX_RECORD:
            self._failed=True;raise ValueError('GG_ACCOUNT_STORE_CHANGED')
        raw=self._db.execute('SELECT record FROM state WHERE id=1').fetchone()[0]
        if hashlib.sha256(raw).digest()!=self._record_hash:
            self._failed=True;raise ValueError('GG_ACCOUNT_STORE_CHANGED')
        if self._segments is not None:
            try:self._segments.check_inventory(self._body['journal'],pending=self._body['journal']['pending'] is not None)
            except (ValueError,OSError,sqlite3.Error):
                self._failed=True;raise ValueError('GG_OWN_JOURNAL_UNAVAILABLE') from None
        return raw

    def _read_signed_head(self):
        """Read the exact sealed record through the current owner connection."""
        if not self._lock.acquire(blocking=False):
            raise BlockingIOError('GG_ACCOUNT_PROFILE_IN_USE')
        try:
            return self._check()
        finally:
            self._lock.release()

    def _write(self,changes,*,batch=None):
        if self._read_only:raise ValueError('GG_ACCOUNT_PROFILE_READ_ONLY')
        self._check();old=deepcopy(self._body);old_hash=self._record_hash
        try:
            self._db.execute('BEGIN IMMEDIATE')
            if batch is not None:self._db.execute('INSERT INTO batches VALUES(?,?,?,?,?,?)',batch)
            self._body.update(deepcopy(changes));self._put();self._commit()
        except BaseException as error:
            self._body=old;self._record_hash=old_hash;self._failed=True
            try:
                if self._db.in_transaction:self._db.execute('ROLLBACK')
            except sqlite3.Error:pass
            if not isinstance(error,Exception):raise
            raise ValueError('GG_ACCOUNT_STORE_WRITE_FAILED') from None

    def _validate_anchor(self,anchor):
        value=validate_native_pin(anchor)
        if (value['genesis']['schema'] not in ('gg.native.genesis.v6','gg.native.genesis.v7') or self._body['public_key'] in financial.reserved_account_keys(value['genesis'])
                or self._body['schema'] in PROTOCOL_SCHEMAS and value['genesis']['schema']!='gg.native.genesis.v7'):raise ValueError('GG_ACCOUNT_GENERAL_ANCHOR_REQUIRED')
        return value

    def bind(self,anchor):
        with self._lock:
            self._check();value=self._validate_anchor(anchor)
            if self._body['anchor'] is not None and self._body['anchor']!=value:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
            if self._body['anchor'] is None:
                changes={'anchor':value,'schema':PAYMENT_GUARD_SCHEMA if value['genesis']['schema']=='gg.native.genesis.v7' else SCHEMA}
                if value['genesis']['schema']=='gg.native.genesis.v7':
                    changes.update(operation_submissions={},payment_submissions={})
                self._write(changes)
            return self.snapshot()

    @staticmethod
    def _nonce(result):return int(result['financial_account']['nonce']) if result['financial_account_exists'] else 0

    def _verify_account(self,packet,*,verifier=None):
        if self._body['anchor'] is None:raise ValueError('GG_ACCOUNT_ANCHOR_REQUIRED')
        # An owned runtime can reuse the exact binary receipt checked at
        # node startup. The verifier still checks its stamp and the proof.
        binary,stamp=(self._binary,self._stamp) if verifier is None else verifier
        result=financial.verify_account(packet,self._body['anchor'],self._body['public_key'],binary=binary,stamp=stamp)
        tip=certificate_tip({key:packet[key] for key in BASE},self._body['anchor'])
        return result,tip

    def remember_account(self,packet,*,verifier=None):
        """Store a verified floor; a certificate is not current network contact."""
        with self._lock:
            self._check();result,tip=self._verify_account(packet,verifier=verifier)
            if self._tip is not None:
                if tip[0]<self._tip[0]:raise ValueError('GG_ACCOUNT_CERTIFICATE_REWIND')
                if tip[0]==self._tip[0] and tip!=self._tip:
                    self._write({'fault':'GG_ACCOUNT_CONFLICTING_CERTIFICATE'});raise ValueError('GG_ACCOUNT_CONFLICTING_CERTIFICATE')
            if self._nonce(result)>int(self._body['next_nonce']):
                self._write({'certificate':deepcopy(packet),'fault':'GG_ACCOUNT_UNEXPECTED_NONCE'})
                self._account=result;self._tip=tip;raise ValueError('GG_ACCOUNT_UNEXPECTED_NONCE')
            changes={}
            if self._body['certificate']!=packet:changes['certificate']=deepcopy(packet)
            if self._body['schema'] in OPERATION_GUARD_SCHEMAS:
                retained={key:row for key,row in self._body['operation_submissions'].items()
                          if int(row['nonce'])>=self._nonce(result)}
                if not result['financial_account_exists']:
                    from backend import gg_protocol_operations as operations
                    for identifier,row in list(retained.items()):
                        original=operations.decode_authorization(self.original(row['batch']),self._body['anchor'])
                        if ('wallet' in original['intent'] and int(packet['state']['height'])>int(original['intent']['wallet']['expires_height'])):
                            del retained[identifier]
                if retained!=self._body['operation_submissions']:changes['operation_submissions']=retained
            if self._body['schema'] in PAYMENT_GUARD_SCHEMAS:
                retained={key:row for key,row in self._body['payment_submissions'].items()
                    if int(row['end_nonce'])>self._nonce(result)}
                if retained!=self._body['payment_submissions']:changes['payment_submissions']=retained
            if changes:self._write(changes)
            self._account=result;self._tip=tip;return self.snapshot()

    def _matches_certified_account_tree(self,certified_core):
        """Check membership reuse against a separately verified certificate."""
        with self._lock:
            if self._tip is None or self._account is None or not self._account['financial_account_exists']:
                return False
            state=certified_core['state']
            certificate=self._body['certificate']
            protected=certificate['state']
            link=state.get('account_tree')
            height=state['height']+1
            if (height<self._tip[0] or type(link) is not dict
                    or height==self._tip[0] and certified_core['signed_header']!=certificate['signed_header']
                    or certified_core['genesis_hash']!=self._body['anchor']['genesis_hash']
                    or link!=protected.get('account_tree') or state.get('account_root')!=protected.get('account_root')):
                return False
            self._check()
            return True

    def _unchanged_observation(self,certified_core):
        """Display the last persisted proof while the certified tree matches."""
        with self._lock:
            if self._matches_certified_account_tree(certified_core):return self.snapshot()
            return None

    def review(self,outputs,packet,*,check=lambda:None,verifier=None,submission_staging_bytes=None):
        """Review finite recipient/amount intent against the caller's own proof."""
        with self._lock:
            self.remember_account(packet,verifier=verifier);self._check();result=self._account
            if not result['financial_account_exists']:raise ValueError('GG_ACCOUNT_UNFUNDED')
            start=self._nonce(result)
            if start!=int(self._body['next_nonce']):raise ValueError('GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED')
            if not isinstance(outputs,list) or not 1<=len(outputs)<=wire.MAX_PAYMENTS or start+len(outputs)>MAX_NONCE:raise ValueError('GG_ACCOUNT_PAYMENT_COUNT')
            genesis=self._body['anchor']['genesis'];public=genesis['schema']=='gg.native.genesis.v7'
            maximum=int(genesis['protocol']['economics']['max_supply_atomic']) if public else 10**12
            address=self._body['public_key'];reserved=financial.reserved_account_keys(genesis);values=[];fees=[];total=0
            payment_list_bytes=2
            for row in outputs:
                check()
                if not isinstance(row,dict) or set(row)!={'recipient','amount_atomic'}:raise ValueError('GG_ACCOUNT_PAYMENT_INTENT')
                recipient=parse_address(row['recipient']);amount=wire.counter(row['amount_atomic'],positive=True,maximum=maximum)
                if recipient==address or recipient in reserved:raise ValueError('GG_ACCOUNT_PAYMENT_INTENT')
                nonce=start+len(values);fee='0'
                if public:
                    from backend.gg_financial_protocol import quote_payment
                    body=quote_payment(genesis,self._body['anchor']['genesis_hash'],address,recipient,row['amount_atomic'],nonce)
                    fee=body['max_fee_atomic']
                elif submission_staging_bytes is not None:
                    body={'version':1,'chain_id':genesis['chain_id'],'genesis_hash':self._body['anchor']['genesis_hash'],
                        'sender':address,'recipient':recipient,'amount_atomic':row['amount_atomic'],'nonce':nonce}
                total+=amount+int(fee)
                if total>int(result['financial_account']['balance_atomic']):raise ValueError('GG_ACCOUNT_REVIEW_FUNDS')
                if submission_staging_bytes is not None:
                    # Hex signatures have fixed width. A real block and work
                    # envelope always require at least this much space.
                    payment_list_bytes+=len(pack({'body':body,'signature':'0'*128}))+(1 if values else 0)
                    if wire.work_submission_staging_bytes(payment_list_bytes)>submission_staging_bytes:
                        raise ValueError('GG_PAYMENT_BATCH_EXCEEDS_RESOURCE_BUDGET')
                values.append((recipient,row['amount_atomic']));fees.append(fee)
            context=(start,result['financial_account']['balance_atomic'])
            return _AccountReview((self._review_owner,address),self._body['anchor']['genesis_hash'],self._body['batch_head'],context,start,values,fees=fees,token=_REVIEW_TOKEN)

    def sign(self,review,*,check=lambda:None):
        """Commit exact account-signed originals before exposing their bytes."""
        with self._lock:
            self._check();address=self._body['public_key'];anchor=self._body['anchor']
            context=(self._nonce(self._account),self._account['financial_account']['balance_atomic']) if self._account and self._account['financial_account_exists'] else None
            if (type(review) is not _AccountReview or anchor is None or review._owner!=(self._review_owner,address)
                    or review._anchor!=anchor['genesis_hash'] or review._head!=self._body['batch_head'] or review._context!=context
                    or review._start!=int(self._body['next_nonce'])):raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
            if self._body['batch_count']>=journals.MAX_POSITION:raise ValueError('GG_ACCOUNT_STORAGE_LIMIT')
            self._prepare_journal(check=check)
            genesis=anchor['genesis'];public=genesis['schema']=='gg.native.genesis.v7'
            if public:
                from backend.gg_financial_protocol import quote_payment
                self._ensure_payment_guard(check=check)

            def bodies():
                for offset,(recipient,amount) in enumerate(review._outputs):
                    check();nonce=review._start+offset
                    if public:
                        body=quote_payment(genesis,anchor['genesis_hash'],address,recipient,amount,nonce)
                        if body['max_fee_atomic']!=review._fees[offset]:raise ValueError('GG_ACCOUNT_FEE_REVIEW_CHANGED')
                    else:
                        body={'version':1,'chain_id':genesis['chain_id'],'genesis_hash':anchor['genesis_hash'],
                              'sender':address,'recipient':recipient,'amount_atomic':amount,'nonce':nonce}
                    yield body

            raw,verified=wire._sign_payment_document(self._key,bodies(),anchor)
            digest=hashlib.sha256(raw).digest()
            number=self._body['batch_count']+1;end=review._start+len(review._outputs);previous=self._body['batch_head']
            link=self._batch_link(number,review._start,end,previous,digest.hex());check()
            changes={'next_nonce':str(end),'batch_count':number,'batch_head':link}
            if self._body['schema'] in PAYMENT_GUARD_SCHEMAS:
                entries=deepcopy(self._body['payment_submissions'])
                if len(entries)>=MAX_OPERATION_SUBMISSIONS:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_LIMIT')
                entries[digest.hex()]={'batch':str(number),'first_nonce':str(review._start),
                    'end_nonce':str(end),'state':'UNSENT'}
                changes['payment_submissions']=entries
            self._write(changes,
                        batch=(number,str(review._start),str(end),previous,link,raw))
            self._latest_nonce_batch=(number,review._start,end)
            self._verified_pending_original=((anchor['genesis_hash'],digest),verified,review._start)
            return raw

    def _original_for_nonce(self,nonce):
        """Find exact retained intent across segments, preferring cancellation."""
        original=self._original_batch_for_nonce(nonce)
        return original[1] if original is not None else None

    def _original_batch_for_nonce(self,nonce):
        if nonce>=int(self._body['next_nonce']):return None
        # These bounded local facts were derived by full cold replay or by the
        # exact successful protected commit, never by peer-supplied metadata.
        if self._latest_cancel_batch is not None and self._latest_cancel_batch[1]==nonce:
            number=self._latest_cancel_batch[0]
            return number,self.original(str(number))
        payment=self._indexed_payment_original(nonce)
        if payment is not None:
            raw,_,_,_,batch=payment
            return batch,raw
        if self._latest_nonce_batch is not None:
            batch,first,last=self._latest_nonce_batch
            if (first<=nonce<last and (self._latest_cancel_batch is None
                    or self._latest_cancel_batch[0]<batch)):return batch,self.original(str(batch))
        with closing(self._all_batches(reverse=True)) as rows:
            for index,meta,raw in rows:
                first,last=int(meta['start_nonce']),int(meta['end_nonce'])
                if first==last:
                    from backend import gg_protocol_operations as operations
                    value=operations.decode_authorization(raw,self._body['anchor'])
                    if int(value['fee']['body']['nonce'])==nonce:return index,self.original(str(index))
                if first<=nonce<last:return index,self.original(str(index))
        return None

    def _cancellation_follows(self,previous_raw,cancel):
        """Match one exact preceding cancellation, never its transport state."""
        from backend import gg_protocol_operations as operations
        if previous_raw is None or unpack(previous_raw).get('schema')!=operations.DOCUMENT:return False
        previous=operations.decode_authorization(previous_raw,self._body['anchor']);fee=previous['fee']['body']
        return ('cancel' in previous['intent'] and fee['sender']==self.public_address()==cancel['sender']
            and fee['nonce']==cancel['nonce'] and cancel['genesis_hash']==self._body['anchor']['genesis_hash']
            and cancel['replaces']==operations.authorization_id(previous['fee']))

    def _indexed_payment_original(self,nonce,*,include_replaced=False):
        """Read a payment original by its signed digest and nonce range."""
        with self._lock:
            if (self._body['schema'] not in PAYMENT_GUARD_SCHEMAS
                    or not include_replaced and self._latest_cancel_batch is not None and self._latest_cancel_batch[1]>=nonce):
                return None
            self._check()
            selected=self._payment_submission_at_nonce(nonce)
            if selected is None:return None
            digest,row=selected
            first,end=int(row['first_nonce']),int(row['end_nonce'])
            batch=journals.number(row['batch'],positive=True)
            raw=self._read_original(batch,
                expected_digest=digest,expected_range=(first,end))
            return raw,digest,first,end,batch

    def _payment_submission_at_nonce(self,nonce):
        matches=[(digest,row) for digest,row in self._body['payment_submissions'].items()
                 if int(row['first_nonce'])<=nonce<int(row['end_nonce'])]
        if len(matches)>1:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        return matches[0] if matches else None

    def _creator_renewal_head(self,creator):
        """Read the exact core authorized for renewal at the certified nonce."""
        with self._lock:
            self._check()
            if self._account is None or not self._account['financial_account_exists']:return None
            nonce=self._nonce(self._account)
            selected=self._payment_submission_at_nonce(nonce)
            if selected is None:return None
            attempt=selected[1].get('creator_attempt') or {}
            if attempt.get('key')!=creator:return None
            cancellation=self._latest_cancel_batch
            for identifier,first,end in attempt.get('renewal_ranges',()):
                if int(first)==nonce:
                    if cancellation is not None and nonce<=cancellation[1]<int(end):return None
                    return identifier,nonce,int(end)
            return None

    def _legacy_creator_renewal(self,creator,identifier,payments,packet,*,verifier,check,expected=None):
        """Bind a previous creator claim to its exact certified wallet head."""
        with self._lock:
            self._check()
            anchor=self._body['anchor']
            if (self._read_only or self._body['schema'] not in PAYMENT_GUARD_SCHEMAS
                    or anchor['genesis']['protocol'].get('environment')!='TESTNET' or not payments):
                return None
            verified,tip=self._verify_account(packet,verifier=verifier)
            check()
            if (not verified['financial_account_exists']
                    or self._tip is not None and (tip[0]<self._tip[0] or tip[0]==self._tip[0] and tip!=self._tip)):
                return None
            nonce=self._nonce(verified)
            end=nonce+len(payments)
            cancellation=self._latest_cancel_batch
            if int(payments[0]['body']['nonce'])!=nonce or cancellation is not None and nonce<=cancellation[1]<end:
                return None
            selected=self._payment_submission_at_nonce(nonce)
            if selected is None:return None
            digest,row=selected
            attempt=row.get('creator_attempt') or {}
            if (row['state']!='ATTEMPTED' or attempt.get('key')!=creator or attempt.get('until')!=str(end)
                    or 'renewal_ranges' in attempt):
                return None
            first,stop=int(row['first_nonce']),int(row['end_nonce'])
            raw=self._read_original(journals.number(row['batch'],positive=True),
                expected_digest=digest,expected_range=(first,stop))
            if not wire._matches_verified_payment_slice(raw,anchor['genesis_hash'],nonce-first,stop-first,payments):
                return None
            ranges=[[identifier,str(nonce),str(end)]]
            self._validate_renewal_ranges(ranges,first,end)
            match=identifier,nonce,end
            if expected is not None:
                if match!=expected:return None
                self.remember_account(packet,verifier=verifier)
                check()
                entries=deepcopy(self._body['payment_submissions'])
                entries[digest]['creator_attempt']['renewal_ranges']=ranges
                self._write({'payment_submissions':entries})
            return match

    def _creator_queue_limit(self,creator,*,allow_renewal=False):
        """Check the protected queue head before starting a timed wallet drain."""
        with self._lock:
            self._check();self._check_payment_creator(creator)
            if self._account is None or not self._account['financial_account_exists']:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_REQUIRED')
            nonce=self._nonce(self._account)
            limit=self._body['next_nonce']
            if nonce>=int(limit):raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_EMPTY')
            if self._body['schema'] not in PAYMENT_GUARD_SCHEMAS:
                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
            selected=self._payment_submission_at_nonce(nonce)
            if selected is None or self._latest_cancel_batch is not None and self._latest_cancel_batch[1]==nonce:
                raise ValueError('GG_PROTOCOL_MINING_ACCOUNT_HEAD_NOT_PAYMENT')
            if not allow_renewal or self._creator_renewal_head(creator) is None:
                self._creator_payment_row(selected[0],creator,nonce)
            return limit

    def _creator_queue_bounds(self, creator, *, packet=None, verifier=None,allow_renewal=False):
        """Count the contiguous eligible suffix from an exact certified nonce.

        The caller supplies a current sender proof when it needs live bounds.
        Only sealed payment-submission metadata is counted. Transport still
        requires the existing authentication and claim of each exact prefix.
        """
        with self._lock:
            if packet is not None:
                self.remember_account(packet, verifier=verifier)
            signed_end = self._creator_queue_limit(creator,allow_renewal=allow_renewal)
            first = self._nonce(self._account)
            limit = int(signed_end)
            if self._latest_cancel_batch is not None and self._latest_cancel_batch[1] >= first:
                limit = min(limit, self._latest_cancel_batch[1])
            cursor = first
            if allow_renewal and self._creator_renewal_head(creator) is not None:
                _,row=self._payment_submission_at_nonce(first)
                cursor=min(limit,int(row['creator_attempt']['until']))
            end = cursor
            entries = sorted(self._body['payment_submissions'].items(), key=lambda item: int(item[1]['first_nonce']))
            for identifier, row in entries:
                start, stop = int(row['first_nonce']), int(row['end_nonce'])
                if stop <= cursor:
                    continue
                if start > end or end == limit:
                    break
                if start < end and end != cursor:
                    raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                try:
                    self._creator_payment_row(identifier, creator, end)
                except ValueError as error:
                    if str(error) not in ('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED',
                                          'GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
                        raise
                    break
                end = min(stop, limit)
            return {'first_nonce': str(first), 'eligible_end_nonce': str(end),
                    'signed_end_nonce': signed_end, 'payments': end - first}

    def _protected_payment_at_nonce(self,nonce):
        """Read a specific payment through the exact digest in the signed head."""
        original=self._indexed_payment_original(nonce)
        if original is None:return None
        raw,digest,first,end,_=original
        anchor=self._body['anchor']
        identity=(anchor['genesis_hash'],bytes.fromhex(digest))
        cached=self._verified_pending_original
        if cached is not None and cached[0]==identity and cached[2]==first:
            verified=cached[1]
            payments=verified if type(verified) is wire._AuthenticatedPayments else verified.restore(raw,anchor)
        else:
            payments=wire.decode_payment_document(raw,anchor,authenticated=True)
            if len(raw)<=PENDING_AUTH_CACHE_BYTES:self._verified_pending_original=(identity,payments,first)
        if len(payments)!=end-first:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        payment=payments.rows(nonce-first,nonce-first+1)[0]
        if payment['body']['nonce']!=str(nonce) or payment['body']['sender']!=self.public_address():
            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        return payment

    def review_operation(self,intent,packet,*,max_fee=None,committee_packet=None):
        return self._review_operation(intent,packet,max_fee=max_fee,committee_packet=committee_packet)

    def _review_operation(self,intent,packet,*,max_fee=None,committee_packet=None,build_cancellation=False):
        with self._lock:
            from backend import gg_protocol_operations as operations
            self.remember_account(packet);self._check();anchor=self._body['anchor']
            if anchor['genesis']['schema']!='gg.native.genesis.v7':raise ValueError('GG_FINANCIAL_PROTOCOL_REQUIRED')
            if not self._account['financial_account_exists']:raise ValueError('GG_ACCOUNT_UNFUNDED')
            intent=deepcopy(intent);nonce=self._nonce(self._account);replacement=build_cancellation or 'cancel' in intent
            if replacement:
                if not nonce<int(self._body['next_nonce']):raise ValueError('GG_ACCOUNT_NO_PENDING_NONCE')
                prior_cancel=None
                payment=self._protected_payment_at_nonce(nonce)
                if payment is not None:
                    identifier=wire.intent_id(pack(payment))
                else:
                    original=self._original_for_nonce(nonce)
                    if original is None:
                        raise ValueError('GG_ACCOUNT_NO_PENDING_NONCE' if build_cancellation else 'GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED')
                    if unpack(original).get('schema')==operations.DOCUMENT:
                        previous=operations.decode_authorization(original,anchor)
                        if 'cancel' in previous['intent']:prior_cancel=original
                        identifier=operations.authorization_id(previous['fee'])
                    else:
                        payments=wire.decode_payment_document(original,anchor)
                        matches=[row for row in payments if int(row['body']['nonce'])==nonce]
                        if len(matches)!=1:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                        identifier=wire.intent_id(pack(matches[0]))
                expected={'genesis_hash':anchor['genesis_hash'],'nonce':str(nonce),'replaces':identifier,
                          'schema':'gg.financial.nonce-cancel.v1','sender':self.public_address()}
                if build_cancellation:intent={'cancel':expected}
                if (prior_cancel is not None and (prior_cancel!=self.original()
                        or not self._cancellation_follows(prior_cancel,intent['cancel']))):
                    raise ValueError('GG_ACCOUNT_CANCELLATION_ORIGINAL_REQUIRED')
                if intent['cancel']!=expected:raise ValueError('GG_ACCOUNT_CANCEL_ORIGINAL_MISMATCH')
            elif nonce!=int(self._body['next_nonce']):raise ValueError('GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED')
            if 'committee' in intent:
                if committee_packet is None:raise ValueError('GG_PROTOCOL_COMMITTEE_CONTEXT_REQUIRED')
                operations.verify_committee_intent(intent,committee_packet,anchor,binary=self._binary,stamp=self._stamp)
            if 'upgrade' in intent:
                from backend.gg_protocol_upgrade import verify_upgrade_intent
                if committee_packet is None:raise ValueError('GG_PROTOCOL_UPGRADE_CONTEXT')
                verify_upgrade_intent(intent,committee_packet,anchor,binary=self._binary,stamp=self._stamp)
            fee=operations.fee_body(intent,anchor,self.public_address(),nonce,max_fee)
            if int(fee['max_fee_atomic'])>int(self._account['financial_account']['balance_atomic']):raise ValueError('GG_ACCOUNT_REVIEW_FUNDS')
            if 'holder_claim' in intent:
                operations.verify_holder_claim(intent['holder_claim'],packet,anchor,self.public_address(),
                    binary=self._binary,stamp=self._stamp)
            context=(nonce,self._account['financial_account']['balance_atomic'],anchor['genesis_hash'])
            return _OperationReview((self._review_owner,self.public_address()),self._body['batch_head'],context,intent,fee,replacement,token=_REVIEW_TOKEN)

    def review_wallet_registration(self,intent,packet,policy_packet,*,renew=False):
        """Review an online, zero-fee first registration of this exact key."""
        with self._lock:
            from backend import gg_protocol_operations as operations
            self.remember_account(packet);self._check();anchor=self._body['anchor']
            if type(renew) is not bool:raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
            if self._account['financial_account_exists']:raise ValueError('GG_WALLET_REGISTRATION_EXISTING_OR_PENDING')
            if not renew and (int(self._body['next_nonce'])!=0 or self._body['batch_count']!=0):
                raise ValueError('GG_WALLET_REGISTRATION_EXISTING_OR_PENDING')
            policy=operations.wallet_registration_policy(policy_packet,anchor,binary=self._binary,stamp=self._stamp)
            if policy.get('active') is not True:raise ValueError('GG_WALLET_REGISTRATION_INACTIVE')
            if (type(intent) is not dict or set(intent)!={'wallet'} or intent['wallet'].get('address')!=self.public_address()
                    or packet['state']['height']!=policy_packet['state']['height']
                    or packet['state']['state_root']!=policy_packet['state']['state_root']):
                raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
            if (intent['wallet'].get('anchor_height')!=policy['anchor_height']
                    or intent['wallet'].get('anchor_root')!=policy['anchor_root']):
                raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
            fee=operations.fee_body(intent,anchor,self.public_address(),0,'0')
            if renew:
                if int(self._body['next_nonce'])!=1:raise ValueError('GG_WALLET_REGISTRATION_EXISTING_OR_PENDING')
                old=self._original_for_nonce(0)
                if old is None:raise ValueError('GG_WALLET_REGISTRATION_ORIGINAL_REQUIRED')
                original=operations.decode_authorization(old,anchor)
                if set(original['intent'])!={'wallet'}:raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
                expires=int(original['intent']['wallet']['expires_height'])
                if int(packet['state']['height'])<=expires or int(intent['wallet']['anchor_height'])<=expires:
                    raise ValueError('GG_WALLET_REGISTRATION_RENEW_WAIT_ANCHOR')
            context=(0,'0',anchor['genesis_hash'])
            return _OperationReview((self._review_owner,self.public_address()),self._body['batch_head'],context,
                intent,fee,renew,token=_REVIEW_TOKEN)

    def review_cancellation(self,packet,*,max_fee=None):
        return self._review_operation(None,packet,max_fee=max_fee,build_cancellation=True)

    def sign_operation(self,review,*,check=lambda:None):
        with self._lock:
            from backend import gg_protocol_operations as operations
            self._ensure_operation_guard(check=check)
            self._check();anchor=self._body['anchor'];result=self._account
            wallet=(type(review) is _OperationReview and set(unpack(review._intent))=={'wallet'})
            context=((0,'0',anchor['genesis_hash']) if wallet and result and not result['financial_account_exists'] and anchor
                else (self._nonce(result),result['financial_account']['balance_atomic'],anchor['genesis_hash'])
                if result and result['financial_account_exists'] and anchor else None)
            if (type(review) is not _OperationReview or review._owner!=(self._review_owner,self.public_address())
                    or review._head!=self._body['batch_head'] or review._context!=context):raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
            body=unpack(review._fee);intent=unpack(review._intent);start=int(self._body['next_nonce']);end=start if review._replacement else start+1
            if wallet and (result['financial_account_exists'] or start!=(1 if review._replacement else 0) or body['max_fee_atomic']!='0'
                    or body['nonce']!='0' or intent['wallet'].get('address')!=self.public_address()):
                raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
            if wallet and review._replacement:
                old=operations.decode_authorization(self._original_for_nonce(0),anchor)
                if (set(old['intent'])!={'wallet'} or int(intent['wallet']['anchor_height'])<=int(old['intent']['wallet']['expires_height'])
                        or int(self._body['certificate']['state']['height'])<=int(old['intent']['wallet']['expires_height'])):
                    raise ValueError('GG_WALLET_REGISTRATION_RENEW_WAIT_ANCHOR')
            if (not review._replacement and int(body['nonce'])!=start or review._replacement and not int(body['nonce'])<start
                    or end>MAX_NONCE or self._body['batch_count']>=journals.MAX_POSITION):raise ValueError('GG_ACCOUNT_STORAGE_OR_NONCE_LIMIT')
            cancellation_chain=('cancel' in intent and self._cancellation_follows(self.original(),intent['cancel']))
            self._prepare_journal(check=check)
            submissions=deepcopy(self._body['operation_submissions'])
            if len(submissions)>=MAX_OPERATION_SUBMISSIONS:raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_LIMIT')
            check()
            value={'schema':operations.DOCUMENT,'genesis_hash':anchor['genesis_hash'],'intent':intent,
                   'fee':{'body':body,'signature':self._key.sign_message(b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+pack(body)).hex()}}
            raw=pack(value);operations.decode_authorization(raw,anchor)
            number=self._body['batch_count']+1;previous=self._body['batch_head'];link=self._batch_link(number,start,end,previous,hashlib.sha256(raw).hexdigest())
            identifier=operations.authorization_id(value['fee'])
            if identifier in submissions:
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_LIMIT')
            submissions[identifier]={'batch':str(number),'nonce':body['nonce'],
                'document_hash':hashlib.sha256(raw).hexdigest(),'state':'UNSENT'}
            changes={'schema':self._submission_schema(),'operation_submissions':submissions,
                     'next_nonce':str(end),'batch_count':number,'batch_head':link}
            if cancellation_chain:
                # The stronger replay semantics and new exact authorization
                # become durable together. Older binaries reject this schema.
                changes['schema']=ARCHIVE_CANCELLATION_CHAIN_SCHEMA if self._segments is not None else CANCELLATION_CHAIN_SCHEMA
                if self._body['schema'] not in PAYMENT_GUARD_SCHEMAS:
                    changes['payment_submissions']=self._payment_submission_entries(check=check)
            check();self._write(changes,batch=(number,str(start),str(end),previous,link,raw))
            if review._replacement:self._latest_cancel_batch=(number,int(body['nonce']))
            else:self._latest_nonce_batch=(number,start,end)
            return raw

    def _operation_submission_entries(self,*,check=lambda:None):
        """Reconstruct pending identities from exact own authenticated originals."""
        from backend import gg_protocol_operations as operations
        floor=self._nonce(self._account) if self._account is not None else 0
        pending={}
        with closing(self._all_batches(full=True,check=check)) as rows:
            for number,meta,raw in rows:
                check();value=unpack(raw)
                if value.get('schema')!=operations.DOCUMENT:continue
                original=operations.decode_authorization(raw,self._body['anchor'])
                self._index_operation_submission(pending,number,original,hashlib.sha256(raw).hexdigest(),floor)
        return pending

    def _index_operation_submission(self,pending,number,original,digest,floor):
        from backend import gg_protocol_operations as operations
        fee=original['fee']['body']
        if fee['sender']!=self.public_address():raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')
        if int(fee['nonce'])<floor:return
        if ('wallet' in original['intent'] and self._body['certificate'] is not None
                and int(self._body['certificate']['state']['height'])>int(original['intent']['wallet']['expires_height'])):return
        identifier=operations.authorization_id(original['fee'])
        if identifier in pending or len(pending)>=MAX_OPERATION_SUBMISSIONS:
            raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_LIMIT')
        pending[identifier]={'batch':str(number),'nonce':fee['nonce'],'document_hash':digest,'state':'LEGACY_UNKNOWN'}

    def _validate_operation_submissions(self,*,check=lambda:None,expected=None):
        rows=self._body.get('operation_submissions')
        if (self._body['schema'] not in OPERATION_GUARD_SCHEMAS or not isinstance(rows,dict)
                or len(rows)>MAX_OPERATION_SUBMISSIONS):raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')
        if expected is None:expected=self._operation_submission_entries(check=check)
        if set(rows)!=set(expected):raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')
        for identifier,row in rows.items():
            if (not isinstance(row,dict) or set(row)!={'batch','nonce','document_hash','state'}
                    or type(row['state']) is not str or row['state'] not in ('UNSENT','ATTEMPTED','LEGACY_UNKNOWN')
                    or any(row[key]!=expected[identifier][key] for key in ('batch','nonce','document_hash'))):
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')

    def _ensure_operation_guard(self,*,check=lambda:None):
        self._check()
        if self._body['schema'] in OPERATION_GUARD_SCHEMAS:return
        if self._body['schema'] not in (PROTOCOL_SCHEMA,ARCHIVE_PROTOCOL_SCHEMA):
            raise ValueError('GG_FINANCIAL_PROTOCOL_REQUIRED')
        # Full original validation precedes migration. Old records provide no
        # evidence that a network attempt did not happen before a crash.
        self._replay_batches(check)
        entries=self._operation_submission_entries(check=check)
        self._write({'schema':ARCHIVE_OPERATION_GUARD_SCHEMA if self._segments is not None else OPERATION_GUARD_SCHEMA,
                     'operation_submissions':entries})

    def _submission_schema(self):
        if self._body['schema'] in CANCELLATION_CHAIN_SCHEMAS:
            return ARCHIVE_CANCELLATION_CHAIN_SCHEMA if self._segments is not None else CANCELLATION_CHAIN_SCHEMA
        if self._body['schema'] in PAYMENT_GUARD_SCHEMAS:
            return ARCHIVE_PAYMENT_GUARD_SCHEMA if self._segments is not None else PAYMENT_GUARD_SCHEMA
        return ARCHIVE_OPERATION_GUARD_SCHEMA if self._segments is not None else OPERATION_GUARD_SCHEMA

    def _payment_submission_entries(self,*,check=lambda:None):
        """Rebuild only from authenticated exact originals, never from UI state."""
        floor=self._nonce(self._account) if self._account is not None else 0
        pending={}
        with closing(self._all_batches(full=True,check=check)) as rows:
            for number,meta,raw in rows:
                check()
                value=unpack(raw)
                if value.get('schema')!=wire.PAYMENT_DOCUMENT:continue
                payments=wire.decode_payment_document(raw,self._body['anchor'])
                if not payments or any(row['body']['sender']!=self.public_address() for row in payments):
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
                start=int(payments[0]['body']['nonce']);end=int(payments[-1]['body']['nonce'])+1
                self._index_payment_submission(pending,number,hashlib.sha256(raw).hexdigest(),start,end,floor)
        return pending

    @staticmethod
    def _index_payment_submission(pending,number,digest,start,end,floor):
        if end<=floor:return
        if digest in pending or len(pending)>=MAX_OPERATION_SUBMISSIONS:
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_LIMIT')
        pending[digest]={'batch':str(number),'first_nonce':str(start),'end_nonce':str(end),'state':'LEGACY_UNKNOWN'}

    def _validate_payment_submissions(self,*,check=lambda:None,expected=None):
        entries=self._body.get('payment_submissions')
        if type(entries) is not dict or len(entries)>MAX_OPERATION_SUBMISSIONS:
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
        if expected is None:expected=self._payment_submission_entries(check=check)
        if set(entries)!=set(expected):raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
        fields={'batch','first_nonce','end_nonce','state'}
        for identifier,row in entries.items():
            if (type(row) is not dict or set(row) not in (fields,fields|{'creator_attempt'})
                    or row['state'] not in ('UNSENT','ATTEMPTED','LEGACY_UNKNOWN')
                    or any(row[k]!=expected[identifier][k] for k in ('batch','first_nonce','end_nonce'))):
                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
            if 'creator_attempt' in row:
                attempt=row['creator_attempt']
                if (row['state']!='ATTEMPTED' or type(attempt) is not dict
                        or set(attempt) not in ({'key','until'},{'key','until','renewal_ranges'})
                        or type(attempt['key']) is not str or not wire.HASH.fullmatch(attempt['key'])):
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
                try:until=wire.counter(attempt['until'],positive=True,maximum=MAX_NONCE)
                except ValueError:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE') from None
                if not int(row['first_nonce'])<until<=int(row['end_nonce']):
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_STORE')
                if 'renewal_ranges' in attempt:
                    self._validate_renewal_ranges(attempt['renewal_ranges'],int(row['first_nonce']),until)

    @staticmethod
    def _validate_renewal_ranges(ranges,batch_first,until):
        if type(ranges) is not list or not 1<=len(ranges)<=wire.MAX_OWN_PIPELINE:
            raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
        previous=None;seen=set()
        for entry in ranges:
            if type(entry) is not list or len(entry)!=3:
                raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
            identifier,first,end=entry
            if type(identifier) is not str or not wire.HASH.fullmatch(identifier) or identifier in seen:
                raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
            first=wire.counter(first,maximum=MAX_NONCE)
            end=wire.counter(end,positive=True,maximum=MAX_NONCE)
            if not batch_first<=first<end<=until or previous is not None and first!=previous:
                raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
            seen.add(identifier);previous=end
        if previous!=until:raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')

    def _ensure_payment_guard(self,*,check=lambda:None):
        self._ensure_operation_guard(check=check)
        if self._body['schema'] in PAYMENT_GUARD_SCHEMAS:return
        self._replay_batches(check)
        entries=self._payment_submission_entries(check=check)
        self._write({'schema':ARCHIVE_PAYMENT_GUARD_SCHEMA if self._segments is not None else PAYMENT_GUARD_SCHEMA,
            'payment_submissions':entries})

    def payment_submission_status(self,raw,*,include_creator_queue=False):
        """Observe protected submission state and optionally its unclaimed creator range."""
        with self._lock:
            self._check()
            if not isinstance(raw,bytes) or not 0<len(raw)<=wire.MAX_RAW:raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_SIZE')
            identifier=hashlib.sha256(raw).hexdigest()
            if self._read_only and identifier not in self._body.get('payment_submissions',{}):
                return {'state':'LEGACY_UNKNOWN','payments_executed_asserted':False}
            entries=(self._body['payment_submissions'] if self._body['schema'] in PAYMENT_GUARD_SCHEMAS
                else self._payment_submission_entries())
            row=entries.get(identifier)
            if row is None:
                payments=wire.decode_payment_document(raw,self._body['anchor'])
                if not payments or any(p['body']['sender']!=self.public_address() for p in payments):
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_OWNER')
                if self._account and self._nonce(self._account)>int(payments[-1]['body']['nonce']):
                    return {'state':'NONCES_CONSUMED_OUTCOME_UNRESOLVED','payments_executed_asserted':False}
                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
            # Each sealed row was created by the signer or verified on replay.
            # Match the full authenticated original before trusting its state.
            if self.original(row['batch'])!=raw:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
            result={'state':row['state'],'payments_executed_asserted':False}
            attempt=row.get('creator_attempt')
            if (include_creator_queue and attempt is not None and self._account is not None
                    and self._account['financial_account_exists']):
                next_nonce=self._nonce(self._account)
                start=max(next_nonce,int(attempt['until']))
                end=int(row['end_nonce'])
                if self._latest_cancel_batch is not None and self._latest_cancel_batch[1]>=next_nonce:
                    end=min(end,self._latest_cancel_batch[1])
                if start<end:result['creator_queue']=(start,end)
            return result

    def _payment_claim_row(self,raw):
        self._check()
        if not isinstance(raw,bytes) or not 0<len(raw)<=wire.MAX_RAW:raise ValueError('GG_FINANCIAL_PAYMENT_DOCUMENT_SIZE')
        identifier=hashlib.sha256(raw).hexdigest();row=self._body.get('payment_submissions',{}).get(identifier)
        if row is None:
            wire.decode_payment_document(raw,self._body['anchor'])
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
        if row['state']!='UNSENT':
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED' if row['state']=='ATTEMPTED'
                else 'GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
        nonce=int(row['first_nonce'])
        if (self._account is None or not self._account['financial_account_exists']
                or self._nonce(self._account)!=nonce or self._original_for_nonce(nonce)!=raw):
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        return identifier,row

    def check_payment_submission(self,raw):
        """Check eligibility before preparing a transport, without claiming it."""
        with self._lock:self._payment_claim_row(raw)

    def claim_payment_submission(self,raw,*,creator=None,check=lambda:None):
        """Consume an exact original before transport, binding its local creator when known."""
        with self._lock:
            check()
            if creator is not None:self._check_payment_creator(creator)
            self._ensure_payment_guard(check=check)
            identifier,row=self._payment_claim_row(raw)
            return self._mark_payment_attempt(identifier,row,creator,check)

    def _mark_payment_attempt(self,identifier,row,creator,check):
        entries=deepcopy(self._body['payment_submissions']);entry=entries[identifier]
        entry['state']='ATTEMPTED'
        if creator is not None:entry['creator_attempt']={'key':creator,'until':row['end_nonce']}
        check();self._write({'payment_submissions':entries})
        return {'state':'PAYMENT_SUBMISSION_CLAIMED','payments_executed_asserted':False}

    def _relay_batch_metadata(self,number,identifier,entry):
        record=self._db.execute('SELECT start_nonce,end_nonce,previous,hash,length(document),typeof(document) '
            'FROM batches WHERE id=?',(number,)).fetchone()
        if record is None:raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED')
        start,end,previous,link,size,kind=record
        if ((start,end)!=(entry['first_nonce'],entry['end_nonce']) or kind!='blob' or not 0<size<=wire.MAX_RAW
                or self._batch_link(number,int(start),int(end),previous,identifier)!=link
                or number==self._body['batch_count'] and link!=self._body['batch_head']):
            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        return previous,size

    def _prepare_relay_payment(self,batch_number,*,check):
        """Use sealed metadata and read an active exact BLOB a chunk at a time."""
        with self._lock:
            check();self._check()
            if (self._body['schema'] not in PAYMENT_GUARD_SCHEMAS or self._account is None
                    or not self._account['financial_account_exists'] or not callable(getattr(self._db,'blobopen',None))):
                return None
            nonce=self._nonce(self._account)
            if self._latest_cancel_batch is not None and self._latest_cancel_batch[1]>=nonce:return None
            matches=[(identifier,row) for identifier,row in self._body['payment_submissions'].items()
                if int(row['first_nonce'])<=nonce<int(row['end_nonce'])]
            if len(matches)>1:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            if not matches:return None
            identifier,entry=matches[0]
            number=journals.number(entry['batch'],positive=True)
            if int(entry['first_nonce'])!=nonce or self._segments is not None and number<=int(self._body['journal']['through']):
                return None
            expected_previous=None
            if batch_number is not None:
                selected,expected_previous=self._original_batch_selector(batch_number)
                if selected!=number:return None
            if entry['state']!='UNSENT':
                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED' if entry['state']=='ATTEMPTED'
                    else 'GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
            previous,size=self._relay_batch_metadata(number,identifier,entry)
            if expected_previous is not None and expected_previous!=previous:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            digest=hashlib.sha256();hashes=[]
            try:
                with self._db.blobopen('batches','document',number,readonly=True) as blob:
                    if len(blob)!=size:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                    for offset in range(0,size,CHUNK_BYTES):
                        check();expected=min(CHUNK_BYTES,size-offset);chunk=blob.read(expected)
                        if len(chunk)!=expected:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                        digest.update(chunk);hashes.append(hashlib.sha256(chunk).digest())
            except sqlite3.Error:raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED') from None
            check();self._check()
            if digest.hexdigest()!=identifier:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            return _RelayPaymentUpload(self,self._db,self._lease,self._body['anchor']['genesis_hash'],self.public_address(),
                identifier,number,entry['first_nonce'],entry['end_nonce'],size,previous,tuple(hashes))

    def _check_relay_payment(self,upload,state):
        self._check()
        if (type(upload) is not _RelayPaymentUpload or upload.account is not self or self._db is not upload.database
                or self._lease is not upload.lease or self._body['anchor']['genesis_hash']!=upload.genesis_hash
                or self.public_address()!=upload.sender):raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED')
        entry=self._body.get('payment_submissions',{}).get(upload.document_hash)
        if state=='UNSENT' and entry is not None and entry['state']=='ATTEMPTED':
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED')
        expected={'batch':str(upload.batch),'first_nonce':upload.first_nonce,'end_nonce':upload.end_nonce,'state':state}
        if (entry!=expected or self._account is None or not self._account['financial_account_exists']
                or self._nonce(self._account)!=int(upload.first_nonce) or self._latest_cancel_batch is not None
                and self._latest_cancel_batch[1]>=int(upload.first_nonce)):
            raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED')
        previous,size=self._relay_batch_metadata(upload.batch,upload.document_hash,entry)
        if (previous,size)!=(upload.previous_head,upload.document_bytes):raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED')
        return entry

    def _read_relay_payment_chunk(self,upload,offset,*,check):
        with self._lock:
            check();self._check_relay_payment(upload,'UNSENT' if offset==0 else 'ATTEMPTED')
            if type(offset) is not int or not 0<=offset<upload.document_bytes or offset%CHUNK_BYTES:
                raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED')
            expected=min(CHUNK_BYTES,upload.document_bytes-offset)
            try:
                with self._db.blobopen('batches','document',upload.batch,readonly=True) as blob:
                    blob.seek(offset);chunk=blob.read(expected)
            except sqlite3.Error:raise ValueError('GG_ACCOUNT_RELAY_ORIGINAL_CHANGED') from None
            check();self._check()
            if len(chunk)!=expected or hashlib.sha256(chunk).digest()!=upload.chunk_digests[offset//CHUNK_BYTES]:
                raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            return chunk

    def _claim_relay_payment(self,upload,*,check):
        with self._lock:
            check();entry=self._check_relay_payment(upload,'UNSENT')
            return self._mark_payment_attempt(upload.document_hash,entry,None,check)

    @staticmethod
    def _check_payment_creator(creator):
        if type(creator) is not str or not wire.HASH.fullmatch(creator):
            raise ValueError('GG_ACCOUNT_PAYMENT_CREATOR')

    def _creator_payment_row(self,identifier,creator,nonce,*,recovery_digest=None):
        if self._body['schema'] not in PAYMENT_GUARD_SCHEMAS:
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
        row=self._body['payment_submissions'].get(identifier)
        if row is None or row['state'] not in ('UNSENT','ATTEMPTED'):
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_REVIEW_REQUIRED')
        if (self._account is None or not self._account['financial_account_exists']
                or not int(row['first_nonce'])<=nonce<int(row['end_nonce'])):
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        if recovery_digest is not None:
            # Only the explicit retained-core review can supply this digest.
            # It starts at the document's certified first nonce and can bind
            # an unlinked attempt once. The old attempt remains consumed.
            if (identifier!=recovery_digest or row['state']!='ATTEMPTED' or 'creator_attempt' in row
                    or nonce!=int(row['first_nonce'])
                    or self._body['anchor']['genesis'].get('protocol',{}).get('environment')!='TESTNET'):
                raise ValueError('GG_ACCOUNT_PAYMENT_RECOVERY_SOURCE_CHANGED')
            return row
        if row['state']=='ATTEMPTED':
            attempt=row.get('creator_attempt')
            if attempt is None or attempt['key']!=creator or nonce<int(attempt['until']):
                raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED')
        return row

    def _creator_payment_prefix(self,creator,payments,*,recovery_digest=None):
        self._check();self._check_payment_creator(creator)
        if (self._account is None or not self._account['financial_account_exists']
                or type(payments) not in (list,tuple,wire._AuthenticatedPayments)
                or not 1<=len(payments)<=wire.MAX_PAYMENTS):
            raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        nonce=self._nonce(self._account)
        raw=self._original_for_nonce(nonce)
        if raw is None:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        digest = hashlib.sha256(raw).digest()
        identifier = digest.hex()
        row=self._creator_payment_row(identifier,creator,nonce,recovery_digest=recovery_digest)
        until=nonce+len(payments)
        if until>int(row['end_nonce']):raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        # The signed account head binds the exact document hash and range.
        # Its canonical payment shapes were verified on cold open or signing.
        first=int(row['first_nonce'])
        anchor = self._body['anchor']['genesis_hash']
        cached = self._verified_pending_original
        index = None
        if (cached is not None and cached[0] == (anchor, digest) and cached[2] == first
                and type(cached[1]) is wire._VerifiedPaymentDocument):
            index = cached[1]
        try:
            exact=wire._matches_verified_payment_slice(raw,anchor,nonce-first,int(row['end_nonce'])-first,
                payments,index=index,digest=digest)
        except (TypeError,ValueError,RecursionError):exact=False
        if not exact:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
        return identifier,until

    def check_creator_payment_prefix(self,creator,payments,*,recovery_digest=None):
        """Check the exact, currently eligible nonce prefix without claiming transport."""
        with self._lock:self._creator_payment_prefix(creator,payments,recovery_digest=recovery_digest)

    def claim_creator_payment_prefix(self,creator,payments,*,recovery_digest=None):
        """Consume the current exact nonce prefix before the creator can submit it."""
        with self._lock:
            identifier,until=self._creator_payment_prefix(creator,payments,recovery_digest=recovery_digest)
            return self._commit_creator_payment_claim(identifier,creator,until)

    def _prepare_creator_payment_prefix(self,creator,payments,*,recovery_digest=None):
        """Authorize a leading slice of these exact originals for this iteration."""
        with self._lock:
            identifier,until=self._creator_payment_prefix(creator,payments,recovery_digest=recovery_digest)
            return self._prepared_creator_claim(identifier,creator,self._nonce(self._account),until,
                recovery_digest=recovery_digest)

    def _prepare_exact_creator_payment_claim(self,raw,creator):
        """Prepare a once-only claim for this full, currently unsent document."""
        with self._lock:
            self._check_payment_creator(creator)
            identifier,row=self._payment_claim_row(raw)
            nonce,until=int(row['first_nonce']),int(row['end_nonce'])
            return partial(self._prepared_creator_claim(identifier,creator,nonce,until),until-nonce)

    def _prepared_creator_claim(self,identifier,creator,nonce,until,*,recovery_digest=None):
        record_hash=self._record_hash
        def claim(count,*,renewable_cores=()):
            with self._lock:
                self._check()
                if (type(count) is not int or not 1<=count<=until-nonce or self._record_hash!=record_hash
                        or self._account is None or not self._account['financial_account_exists']
                        or self._nonce(self._account)!=nonce):
                    raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
                self._creator_payment_row(identifier,creator,nonce,recovery_digest=recovery_digest)
                if not renewable_cores:return self._commit_creator_payment_claim(identifier,creator,nonce+count)
                if recovery_digest is not None or len(renewable_cores)>wire.MAX_OWN_PIPELINE:
                    raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
                ranges=[];first=nonce
                for core,size in renewable_cores:
                    if type(size) is not int or not 1<=size<=wire.MAX_PAYMENTS:
                        raise ValueError('GG_ACCOUNT_PAYMENT_RENEWAL_RANGE')
                    ranges.append([core,str(first),str(first+size)])
                    first+=size
                self._validate_renewal_ranges(ranges,nonce,nonce+count)
                return self._commit_creator_payment_claim(identifier,creator,nonce+count,renewal_ranges=ranges)
        return claim

    def _commit_creator_payment_claim(self,identifier,creator,until,*,renewal_ranges=None):
        entries=deepcopy(self._body['payment_submissions'])
        attempt={'key':creator,'until':str(until)}
        if renewal_ranges is not None:attempt['renewal_ranges']=renewal_ranges
        entries[identifier].update(state='ATTEMPTED',creator_attempt=attempt)
        self._write({'payment_submissions':entries})
        return {'state':'PAYMENT_SUBMISSION_CLAIMED','payments_executed_asserted':False}

    def operation_submission_status(self,raw):
        """Read one protected exact-original status without migration or claim.

        Legacy records cannot prove that transport never happened, so their
        reconstructed status remains LEGACY_UNKNOWN. Callers still need the
        atomic claim while holding this account lock before any transport.
        """
        with self._lock:
            from backend import gg_protocol_operations as operations
            self._check()
            value=operations.decode_authorization(raw,self._body['anchor']);fee=value['fee']['body']
            if fee['sender']!=self.public_address():raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_OWNER')
            identifier=operations.authorization_id(value['fee'])
            if self._body['schema'] in OPERATION_GUARD_SCHEMAS:
                rows=self._body.get('operation_submissions')
                if not isinstance(rows,dict):raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')
            elif self._body['schema'] in (PROTOCOL_SCHEMA,ARCHIVE_PROTOCOL_SCHEMA):
                rows=self._operation_submission_entries()
            else:raise ValueError('GG_FINANCIAL_PROTOCOL_REQUIRED')
            row=rows.get(identifier)
            if row is None:raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_REVIEW_REQUIRED')
            if (not isinstance(row,dict) or set(row)!={'batch','nonce','document_hash','state'}
                    or row['state'] not in ('UNSENT','ATTEMPTED','LEGACY_UNKNOWN')):
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_STORE')
            wallet=set(value['intent'])=={'wallet'} and fee['nonce']=='0' and fee['max_fee_atomic']=='0'
            if (self._account is None or not self._account['financial_account_exists'] and not wallet
                    or self._nonce(self._account)!=int(fee['nonce']) or row['nonce']!=fee['nonce']
                    or row['document_hash']!=hashlib.sha256(raw).hexdigest() or self.original(row['batch'])!=raw):
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ORIGINAL_MISMATCH')
            return {'state':row['state'],'authorization_id':identifier,'batch_number':row['batch'],
                    'nonce':row['nonce'],'document_hash':row['document_hash'],'operation_executed_asserted':False}

    def claim_operation_submission(self,raw):
        """Consume one exact own authorization before a transport can see it."""
        with self._lock:
            from backend import gg_protocol_operations as operations
            self._ensure_operation_guard();self._check()
            value=operations.decode_authorization(raw,self._body['anchor']);fee=value['fee']['body']
            if fee['sender']!=self.public_address():raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_OWNER')
            identifier=operations.authorization_id(value['fee'])
            row=self._body['operation_submissions'].get(identifier)
            if (not isinstance(row,dict) or row.get('state')!='UNSENT'):
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED' if isinstance(row,dict) and row.get('state')=='ATTEMPTED'
                                 else 'GG_ACCOUNT_OPERATION_SUBMISSION_REVIEW_REQUIRED')
            wallet=set(value['intent'])=={'wallet'} and fee['nonce']=='0' and fee['max_fee_atomic']=='0'
            if (self._account is None or not self._account['financial_account_exists'] and not wallet
                    or self._nonce(self._account)!=int(fee['nonce'])
                    or row['nonce']!=fee['nonce'] or row['document_hash']!=hashlib.sha256(raw).hexdigest()
                    or self.original(row['batch'])!=raw):
                raise ValueError('GG_ACCOUNT_OPERATION_SUBMISSION_ORIGINAL_MISMATCH')
            changed=deepcopy(self._body['operation_submissions']);changed[identifier]['state']='ATTEMPTED'
            self._write({'operation_submissions':changed})
            return {'state':'AUTHORIZATION_SUBMISSION_CLAIMED','operation_executed_asserted':False}

    def pending_authorization(self,packet):
        with self._lock:
            from backend import gg_protocol_operations as operations
            self.remember_account(packet);raw=self._original_for_nonce(self._nonce(self._account))
            if raw is None or unpack(raw).get('schema')!=operations.DOCUMENT:return None
            operations.decode_authorization(raw,self._body['anchor']);return raw

    def _batch_link(self,number,start,end,previous,document_hash):
        value={'schema':'gg.financial.account-originals.v1','account':self._body['public_key'],
               'genesis_hash':self._body['anchor']['genesis_hash'],'position':number,'start_nonce':str(start),
               'end_nonce':str(end),'previous':previous,'document_hash':document_hash}
        return hashlib.sha256(DOMAIN+b'BATCH\0'+pack(value)).hexdigest()

    def _new_segments(self):
        if self._body['anchor'] is None:raise ValueError('GG_ACCOUNT_ANCHOR_REQUIRED')
        return journals.Segments(self,'ACCOUNT_ORIGINALS',{'owner_key':self.public_address(),
            'genesis_hash':self._body['anchor']['genesis_hash'],'account_key':self.public_address()},_empty(self.public_address()))

    def _active_batches(self,*,reverse=False,first=None,last=None):
        clauses=[];args=[]
        if first is not None:clauses.append('id>=?');args.append(first)
        if last is not None:clauses.append('id<=?');args.append(last)
        query='SELECT id,start_nonce,end_nonce,previous,hash,length(document),typeof(document) FROM batches'
        if clauses:query+=' WHERE '+' AND '.join(clauses)
        query+=' ORDER BY id '+('DESC' if reverse else 'ASC')
        with closing(self._db.execute(query,args)) as cursor:
            for index,start,end,previous,link,size,kind in cursor:
                if kind!='blob' or not 0<size<=wire.MAX_RAW:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                raw=bytes(self._db.execute('SELECT document FROM batches WHERE id=?',(index,)).fetchone()[0])
                yield index,{'start_nonce':start,'end_nonce':end,'previous':previous,'hash':link},raw

    def _all_batches(self,*,reverse=False,full=False,check=lambda:None):
        if reverse:
            with closing(self._active_batches(reverse=True)) as rows:yield from rows
        if self._segments is not None:
            with closing(self._segments.rows(self._body['journal'],reverse=reverse,full=full,check=check)) as rows:
                for index,key,epoch,meta,raw in rows:
                    if key!=str(index) or epoch!='0' or set(meta)!={'start_nonce','end_nonce','previous','hash'}:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                    yield index,meta,raw
        if not reverse:
            with closing(self._active_batches()) as rows:yield from rows

    def _replay_batches(self,check,*,_snapshot=None,collect_submissions=False,progress=None,payment_progress=None):
        """Authenticate each original and optionally index the cold-open guards."""
        from backend import gg_protocol_operations as operations
        schema=self._body['schema']
        # Both original formats have canonical JSON with schema as the last
        # key. Use it only to choose a decoder, which verifies the full bytes.
        operation_suffix=b',"schema":'+pack(operations.DOCUMENT)+b'}'
        payment_suffix=b',"schema":'+pack(wire.PAYMENT_DOCUMENT)+b'}'
        operation_entries={} if collect_submissions and schema in OPERATION_GUARD_SCHEMAS else None
        payment_entries={} if collect_submissions and schema in PAYMENT_GUARD_SCHEMAS else None
        floor=self._nonce(self._account) if collect_submissions and self._account is not None else 0
        previous=_empty(self._body['public_key']);previous_raw=None;end=0;number=0;last_cancel=-1;latest_cancel=None;latest_nonce=None;last_wallet=None
        pending_verification=None
        total=self._body['batch_count']
        if progress is not None:progress(0,total)
        with closing(self._all_batches(full=True,check=check)) as rows:
            for index,meta,raw in rows:
                check();number+=1
                start=wire.counter(meta['start_nonce'],maximum=MAX_NONCE);next_end=wire.counter(meta['end_nonce'],maximum=MAX_NONCE)
                if (number>journals.MAX_POSITION or index!=number or start!=end or not start<=next_end<=start+wire.MAX_PAYMENTS
                        or meta['previous']!=previous or not 0<len(raw)<=wire.MAX_RAW):
                    raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                raw_digest=hashlib.sha256(raw).digest()
                if self._batch_link(number,start,next_end,previous,raw_digest.hex())!=meta['hash']:
                    raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                if schema in PROTOCOL_SCHEMAS and raw.endswith(operation_suffix):
                    authorization=operations.decode_authorization(raw,self._body['anchor']);fee=authorization['fee']['body'];cancel='cancel' in authorization['intent']
                    if 'wallet' in authorization['intent']:
                        wallet=authorization['intent']['wallet']
                        first=start==0 and next_end==1 and last_wallet is None
                        renewal=(start==next_end==1 and last_wallet is not None
                            and int(wallet['anchor_height'])>int(last_wallet['expires_height']))
                        if (fee['sender']!=self.public_address() or wallet['address']!=self.public_address()
                                or fee['nonce']!='0' or fee['max_fee_atomic']!='0' or not (first or renewal)):
                            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                        last_wallet=wallet
                        if renewal:latest_cancel=(number,0)
                    else:
                        repeated=(cancel and int(fee['nonce'])==last_cancel
                            and self._body['schema'] in CANCELLATION_CHAIN_SCHEMAS
                            and self._cancellation_follows(previous_raw,authorization['intent']['cancel']))
                        if (fee['sender']!=self.public_address() or (not cancel and (next_end!=start+1 or int(fee['nonce'])!=start))
                                or cancel and (next_end!=start or not int(fee['nonce'])<start
                                    or not (last_cancel<int(fee['nonce']) or repeated))):
                            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                        if cancel:last_cancel=int(fee['nonce']);latest_cancel=(number,last_cancel)
                    if operation_entries is not None:
                        self._index_operation_submission(operation_entries,number,authorization,raw_digest.hex(),floor)
                else:
                    if self._read_only:
                        # The signed journal head authenticates the bytes and
                        # nonce range. A reader verifies the payment envelope
                        # it displays; a signer still validates every envelope.
                        if next_end==start or not raw.endswith(payment_suffix):
                            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                    else:
                        payment_step=None
                        if payment_progress is not None:
                            def payment_step(done,count):payment_progress(number,total,done,count)
                        retain=collect_submissions and self._account is not None and start<=floor<next_end
                        verified=self._check_payment_original(raw,start,next_end,check=check,progress=payment_step,retain=retain)
                        if verified is not None:
                            pending_verification=((self._body['anchor']['genesis_hash'],raw_digest),verified,start)
                    if payment_entries is not None:
                        self._index_payment_submission(payment_entries,number,raw_digest.hex(),start,next_end,floor)
                previous=meta['hash'];previous_raw=raw;end=next_end
                if next_end>start:latest_nonce=(number,start,next_end)
                if self._segments is not None and number==int(self._body['journal']['through']):
                    if (self._body['journal']['cursor']!={'next_nonce':str(end),'last_cancel_nonce':str(last_cancel)}
                            or previous!=self._body['journal']['record_head']):raise ValueError('GG_OWN_JOURNAL_CURSOR')
                if _snapshot is not None and number<=_snapshot[0]:_snapshot[1].update(raw_digest)
                if progress is not None and number<total:progress(number,total)
        if number!=total or previous!=self._body['batch_head'] or end!=int(self._body['next_nonce']):
            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        if progress is not None and total:progress(total,total)
        self._latest_nonce_batch=latest_nonce;self._latest_cancel_batch=latest_cancel
        # Publish only after exact replay reaches the signed head. Keep one
        # offset index for the current nonce, with no retained document bytes.
        if collect_submissions and (latest_cancel is None or latest_cancel[1]!=floor):
            self._verified_pending_original=pending_verification
        return operation_entries,payment_entries

    def _check_payment_original(self,raw,start,end,*,check,progress=None,retain=False):
        anchor=self._body['anchor']
        address=self.public_address()

        def check_rows(payments):
            if (len(payments)!=end-start or any(row['body']['sender']!=address or int(row['body']['nonce'])!=start+offset
                    for offset,row in enumerate(payments))):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')

        if retain:
            _,verified=wire._verify_payment_document_for_reuse(raw,anchor,check=check,progress=progress,check_rows=check_rows)
            return verified
        check_rows(wire.decode_payment_document(raw,anchor,check=check,progress=progress))
        return None

    def _active_cursor_at(self,cut,check):
        """Verify bounded active bytes from the own sealed archived boundary.

        Full historical crypto/semantic verification remains the cold path.
        This warm copy authenticates exact bytes by the whole active hash chain
        ending at the current owner-signed head, without replaying old files.
        """
        journal=self._body['journal'];position=int(journal['through']);previous=journal['record_head']
        nonce=int(journal['cursor']['next_nonce']);last_cancel=int(journal['cursor']['last_cancel_nonce']);selected=None;previous_raw=None
        with closing(self._active_batches()) as rows:
            for index,meta,raw in rows:
                check();position+=1;start=wire.counter(meta['start_nonce'],maximum=MAX_NONCE);end=wire.counter(meta['end_nonce'],maximum=MAX_NONCE)
                if (index!=position or start!=nonce or not start<=end<=start+wire.MAX_PAYMENTS or meta['previous']!=previous
                        or self._batch_link(index,start,end,previous,hashlib.sha256(raw).hexdigest())!=meta['hash']):
                    raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                if start==end:
                    from backend import gg_protocol_operations as operations
                    value=operations.decode_authorization(raw,self._body['anchor']);fee=value['fee']['body']
                    if 'wallet' in value['intent']:
                        if (start!=1 or fee['sender']!=self.public_address() or fee['nonce']!='0' or fee['max_fee_atomic']!='0'
                                or value['intent']['wallet']['address']!=self.public_address()):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                    else:
                        repeated=False
                        if (int(fee['nonce'])==last_cancel and self._body['schema'] in CANCELLATION_CHAIN_SCHEMAS
                                and 'cancel' in value['intent']):
                            if previous_raw is None and int(journal['through']):
                                # Authenticate just the immediately preceding
                                # archived original against the sealed boundary.
                                # The cursor intentionally keeps its old shape.
                                with closing(self._segments.rows(journal,position=int(journal['through']),check=check)) as boundary:
                                    row=next(boundary,None)
                                    if row is None or next(boundary,None) is not None:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                                index_before,key,epoch,meta_before,raw_before=row
                                if (index_before!=int(journal['through']) or key!=str(index_before) or epoch!='0'
                                        or set(meta_before)!={'start_nonce','end_nonce','previous','hash'}
                                        or meta_before['hash']!=journal['record_head']
                                        or self._batch_link(index_before,int(meta_before['start_nonce']),int(meta_before['end_nonce']),
                                            meta_before['previous'],hashlib.sha256(raw_before).hexdigest())!=journal['record_head']):
                                    raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                                previous_raw=raw_before
                            repeated=self._cancellation_follows(previous_raw,value['intent']['cancel'])
                        if ('cancel' not in value['intent'] or fee['sender']!=self.public_address()
                                or not int(fee['nonce'])<start or not (last_cancel<int(fee['nonce']) or repeated)):
                            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                        last_cancel=int(fee['nonce'])
                nonce=end;previous=meta['hash'];previous_raw=raw
                if index==cut:selected=({'next_nonce':str(nonce),'last_cancel_nonce':str(last_cancel)},previous)
        if (position!=self._body['batch_count'] or previous!=self._body['batch_head'] or nonce!=int(self._body['next_nonce']) or selected is None):
            raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        return selected

    def _ensure_journal(self,check):
        if self._segments is not None:return
        self._check();self._replay_batches(check)
        old=deepcopy(self._body);old_hash=self._record_hash;old_view=deepcopy(self._journal_view)
        old_version=self._store_version;segments=self._new_segments()
        try:
            segments.directory(create=True)
            self._db.execute('BEGIN IMMEDIATE')
            for sql in journals.CATALOG_SQL.values():self._db.execute(sql)
            self._body.update(schema=ARCHIVE_CANCELLATION_CHAIN_SCHEMA if self._body['schema']==CANCELLATION_CHAIN_SCHEMA else
                ARCHIVE_PAYMENT_GUARD_SCHEMA if self._body['schema']==PAYMENT_GUARD_SCHEMA else
                ARCHIVE_OPERATION_GUARD_SCHEMA if self._body['schema']==OPERATION_GUARD_SCHEMA else
                ARCHIVE_PROTOCOL_SCHEMA if self._body['schema']==PROTOCOL_SCHEMA else ARCHIVE_SCHEMA,
                journal=journals.empty('ACCOUNT_ORIGINALS',_empty(self.public_address())))
            self._db.execute('PRAGMA user_version=2');self._put();self._commit()
            self._store_version=2;self._segments=segments
            self._segments.check_inventory(self._body['journal'],full=True)
        except BaseException as error:
            # A migration COMMIT can be durable even when its reply is lost.
            # Keep the visible accepted prefix, latch this owner, and let a
            # fresh cold open discover the actual schema/batch boundary. Never
            # continue to payment signing or retry this transaction in place.
            self._body=old;self._record_hash=old_hash;self._journal_view=old_view
            self._store_version=old_version;self._failed=True
            try:
                if self._db.in_transaction:self._db.execute('ROLLBACK')
            except (OSError,sqlite3.Error) as rollback_error:
                if not isinstance(error,Exception):raise error from rollback_error
                raise ValueError('GG_ACCOUNT_STORE_WRITE_FAILED') from rollback_error
            if not isinstance(error,Exception):raise
            raise ValueError('GG_ACCOUNT_STORE_WRITE_FAILED') from error

    def _prepare_journal(self,*,check=lambda:None):
        self._ensure_journal(check);self._check()
        if self._body['journal']['pending'] is not None:self._archive_prefix(check=check)
        while True:
            count,size=self._db.execute('SELECT count(*),coalesce(sum(length(document)),0) FROM batches').fetchone()
            if count<journals.MAX_ACTIVE_RECORDS and size+wire.MAX_RAW<=journals.MAX_ACTIVE_BYTES:return
            self._archive_prefix(check=check,leave_last=True)

    def _archive_prefix(self,*,check=lambda:None,leave_last=False):
        self._check();journal=self._body['journal'];pending=journal['pending']
        if pending is None:
            limit=self._body['batch_count']-int(leave_last);size=0;last=None
            for index,length,link in self._db.execute('SELECT id,length(document),hash FROM batches WHERE id<=? ORDER BY id',(limit,)):
                if length<=0 or length>wire.MAX_RAW:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                if size+length>journals.MAX_ACTIVE_BYTES or index-int(journal['through'])>journals.MAX_SEGMENT_RECORDS:break
                size+=length;last=(index,link)
            if last is None:raise ValueError('GG_OWN_JOURNAL_NO_RETIRABLE_PREFIX')
            pending={'token':journals.secrets.token_hex(32),'first':str(int(journal['through'])+1),'last':str(last[0]),
                     'previous_head':journal['record_head'],'head':last[1]}
            changed=deepcopy(journal);changed['pending']=pending;self._write({'journal':changed});journal=self._body['journal']
        # Authenticate only the bounded active chain; the sealed cursor was
        # independently rederived by full cold replay or prior owned rotation.
        cursor,cut_head=self._active_cursor_at(int(pending['last']),check)
        if cut_head!=pending['head']:raise ValueError('GG_OWN_JOURNAL_PENDING')
        def selected():
            position=int(pending['first'])-1;previous=pending['previous_head'];nonce=int(journal['cursor']['next_nonce'])
            with closing(self._active_batches(first=int(pending['first']),last=int(pending['last']))) as rows:
                for index,meta,raw in rows:
                    check();position+=1;start=wire.counter(meta['start_nonce'],maximum=MAX_NONCE);end=wire.counter(meta['end_nonce'],maximum=MAX_NONCE)
                    if (index!=position or start!=nonce or not start<=end<=start+wire.MAX_PAYMENTS or meta['previous']!=previous
                            or self._batch_link(index,start,end,previous,hashlib.sha256(raw).hexdigest())!=meta['hash']):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
                    previous=meta['hash'];nonce=end;yield index,str(index),'0',meta,raw
            if position!=int(pending['last']) or previous!=pending['head'] or str(nonce)!=cursor['next_nonce']:
                raise ValueError('GG_OWN_JOURNAL_PENDING')
        with closing(selected()) as rows:digest,header,body=self._segments.publish(journal,pending,rows,check=check)
        old=deepcopy(self._body);old_hash=self._record_hash
        try:
            changed=deepcopy(journal);changed.update(archive_count=body['number'],archive_head=digest,through=body['last'],
                record_head=body['head'],archived_bytes=str(int(journal['archived_bytes'])+int(body['bytes'])),pending=None,cursor=cursor)
            self._db.execute('BEGIN IMMEDIATE')
            self._db.execute('INSERT INTO journal_archives VALUES(?,?,?,?,?)',(int(body['number']),int(body['first']),int(body['last']),digest,header))
            self._db.execute('DELETE FROM batches WHERE id<=?',(int(body['last']),))
            self._body['journal']=changed;self._put();self._commit();self._segments.committed(changed,check=check)
        except BaseException:
            self._body=old;self._record_hash=old_hash;self._failed=True
            if self._db.in_transaction:self._db.execute('ROLLBACK')
            raise

    def archive(self,*,check=lambda:None):
        """Owned maintenance only; never re-sign originals or allocate a nonce."""
        with self._lock:
            self._ensure_journal(check)
            while self._db.execute('SELECT 1 FROM batches LIMIT 1').fetchone() is not None:self._archive_prefix(check=check)
            return self.snapshot()

    def next_batch_reference(self):
        with self._lock:
            self._check()
            if self._body['anchor'] is None or self._body['batch_count']>=journals.MAX_POSITION:raise ValueError('GG_ACCOUNT_BATCH_SELECTOR')
            return {'schema':'gg.financial.account-batch-ref.v1','account_key':self.public_address(),
                    'genesis_hash':self._body['anchor']['genesis_hash'],'number':str(self._body['batch_count']+1),'previous_head':self._body['batch_head']}

    def batch_count(self):
        with self._lock:self._check();return self._body['batch_count']

    def verified_originals_snapshot(self,*,prefix_count=None,check=lambda:None):
        """Hash a prefix during one full authenticated replay, without caching.

        Even a zero/short prefix validates the entire current history. No result
        escapes until its terminal head, nonce and archive cursor checks pass.
        The digest identifies exact originals; it does not retain their bytes.
        """
        with self._lock:
            self._check();body=self._body;count=body['batch_count'];head=body['batch_head'];nonce=body['next_nonce']
            try:prefix=count if prefix_count is None else journals.number(prefix_count)
            except ValueError:raise ValueError('GG_ACCOUNT_SNAPSHOT_PREFIX') from None
            if prefix>count:raise ValueError('GG_ACCOUNT_SNAPSHOT_PREFIX')
            db,key,lease,segments=self._db,self._key,self._lease,self._segments
            record_hash,changes,version=self._record_hash,self._db_changes,self._db_version
            body_hash=hashlib.sha256(pack(body)).digest()
            digest=hashlib.sha256(b'GG-ACCOUNT-ORIGINALS-SNAPSHOT-v1\0'+str(prefix).encode('ascii')+b'\0')
            def unchanged():
                if (self._closed or self._failed or self._body is not body or self._db is not db
                        or self._key is not key or self._lease!=lease or self._segments is not segments
                        or self._record_hash!=record_hash or self._db_changes!=changes or self._db_version!=version
                        or db.total_changes!=changes or body.get('batch_count')!=count
                        or body.get('batch_head')!=head or body.get('next_nonce')!=nonce):
                    raise ValueError('GG_ACCOUNT_ORIGINALS_SNAPSHOT_CHANGED')
            def guarded_check():check();unchanged()
            guarded_check();self._replay_batches(guarded_check,_snapshot=(prefix,digest));guarded_check();self._check();unchanged()
            if hashlib.sha256(pack(body)).digest()!=body_hash:raise ValueError('GG_ACCOUNT_ORIGINALS_SNAPSHOT_CHANGED')
            return MappingProxyType({'batch_count':str(count),'next_signing_nonce':nonce,'batch_head':head,
                'prefix_count':str(prefix),'prefix_sha256':digest.hexdigest()})

    def original(self,number=None):
        """Return exact old bytes; references and positions never pass through JS Number."""
        with self._lock:
            self._check();number,previous=self._original_batch_selector(number)
            if number!=self._body['batch_count'] and not self._read_only:self._replay_batches(lambda:None)
            return self._read_original(number,previous_head=previous)

    def _original_batch_selector(self,number):
        previous=None
        if isinstance(number,dict):
            reference=number
            if (set(reference)!={'schema','account_key','genesis_hash','number','previous_head'}
                    or reference['schema']!='gg.financial.account-batch-ref.v1' or reference['account_key']!=self.public_address()
                    or self._body['anchor'] is None or reference['genesis_hash']!=self._body['anchor']['genesis_hash']
                    or type(reference['previous_head']) is not str or not wire.HASH.fullmatch(reference['previous_head'])):raise ValueError('GG_ACCOUNT_BATCH_SELECTOR')
            journals.number(reference['number'],positive=True,allow_int=False)
            number,previous=reference['number'],reference['previous_head']
        if type(number) is int and number>journals.MAX_SAFE_NUMBER:raise ValueError('GG_ACCOUNT_USE_DECIMAL_BATCH_REFERENCE')
        number=self._body['batch_count'] if number is None else journals.number(number,positive=True)
        if not 1<=number<=self._body['batch_count']:raise ValueError('GG_ACCOUNT_BATCH_SELECTOR')
        return number,previous

    def _read_original(self,number,*,previous_head=None,expected_digest=None,expected_range=None):
        found=None
        if self._segments is not None and number<=int(self._body['journal']['through']):
            with closing(self._segments.rows(self._body['journal'],position=number)) as rows:
                row=next(rows,None)
                if row is not None:found=(row[3],row[4])
                if next(rows,None) is not None:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        else:
            with closing(self._active_batches(first=number,last=number)) as rows:
                row=next(rows,None)
                if row is not None:found=(row[1],row[2])
        if found is None:raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        meta,raw=found;start,end=int(meta['start_nonce']),int(meta['end_nonce']);digest=hashlib.sha256(raw).hexdigest()
        if (self._batch_link(number,start,end,meta['previous'],digest)!=meta['hash']
                or number==self._body['batch_count'] and meta['hash']!=self._body['batch_head']
                or previous_head is not None and previous_head!=meta['previous']
                or expected_digest is not None and expected_digest!=digest
                or expected_range is not None and expected_range!=(start,end)):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        return raw

    def _refresh_journal_view(self):
        if self._body is None or self._db is None:return
        count,size=self._db.execute('SELECT count(*),coalesce(sum(length(document)),0) FROM batches').fetchone()
        journal=self._body.get('journal',journals.empty('ACCOUNT_ORIGINALS',_empty(self.public_address())))
        view=journals.journal_status('ACCOUNT_ORIGINALS',journal,self._body['batch_count'],count,size)
        view.update(active_database_limit_bytes=str(MAX_FILE),layout='SEGMENTED' if self._body['schema'] in ARCHIVED_SCHEMAS else 'LEGACY')
        if view['layout']=='LEGACY':view.update(state='LEGACY_VERIFIED_FULL_REPLAY',active_payload_limit_bytes=str(MAX_FILE),active_record_limit=str(MAX_BATCHES),rotation_state='MIGRATION_ON_NEXT_WRITE')
        self._journal_view=view

    def journal_observation(self):
        """Immutable cached local projection; no signer lock or archive scan."""
        view=deepcopy(self._journal_view)
        if view is not None:
            if self._failed:view.update(state='FAULT',last_error='GG_OWN_JOURNAL_UNAVAILABLE')
            elif self._closed:view['state']='CLOSED'
        return {'profile':self.name,'address':self._body['public_key'] if self._body else None,
                'signed_batches_exact':view['total_records'] if view is not None else '0','journal':view}

    def pending(self,packet,*,verifier=None,authenticated=False,creator=None,nonce_limit=None):
        """Exact unconsumed envelopes before the optional exclusive nonce limit."""
        with self._lock:
            if creator is not None:self._check_payment_creator(creator)
            self.remember_account(packet,verifier=verifier)
            return self._pending_payments(authenticated=authenticated,creator=creator,nonce_limit=nonce_limit)

    def _pending_payments(self,*,authenticated=False,creator=None,nonce_limit=None):
        # The caller owns the wallet lock and has just verified its account.
        nonce=self._nonce(self._account)
        if nonce_limit is not None and nonce>=nonce_limit:return None
        raw=self._original_for_nonce(nonce)
        if raw is None:
            self._verified_pending_original=None
            return None
        anchor=self._body['anchor']
        digest=(anchor['genesis_hash'],hashlib.sha256(raw).digest())
        cached=self._verified_pending_original
        same_original=cached is not None and cached[0]==digest
        if not same_original:
            document=unpack(raw)
            if document.get('schema')!=wire.PAYMENT_DOCUMENT:
                from backend import gg_protocol_operations as operations
                if document.get('schema')==operations.DOCUMENT:
                    self._verified_pending_original=None
                    return None
        if creator is not None:self._creator_payment_row(digest[1].hex(),creator,nonce)
        if same_original:
            _,verified,first=cached
            if type(verified) is wire._AuthenticatedPayments:
                payments=verified
            elif not authenticated and nonce_limit is None:
                return verified.signed_suffix(raw,anchor,nonce-first)
            else:
                payments=verified.restore(raw,anchor)
        else:
            if len(raw)>PENDING_AUTH_CACHE_BYTES:
                payments,verified=wire._verify_payment_document_for_reuse(raw,anchor)
            else:
                payments=verified=wire.decode_payment_document(raw,anchor,authenticated=True)
            rows=document['payments'];first=int(rows[0]['body']['nonce'])
            if any(row['body']['sender']!=self.public_address() or int(row['body']['nonce'])!=first+offset
                    for offset,row in enumerate(rows)):
                raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
            self._verified_pending_original=(digest,verified,first)
        offset=nonce-first
        if not 0<=offset<len(payments):raise ValueError('GG_ACCOUNT_ORIGINALS_CORRUPT')
        end=len(payments) if nonce_limit is None else min(len(payments),nonce_limit-first)
        if authenticated:
            return payments if offset==0 and end==len(payments) else payments.segment(offset,end)
        return pack({'schema':wire.PAYMENT_DOCUMENT,'genesis_hash':anchor['genesis_hash'],'payments':payments.rows(offset,end)})

    def public_address(self):return self._body['public_key']

    def anchor(self):return deepcopy(self._body['anchor'])

    def snapshot(self):
        with self._lock:
            body=self._body;proof=self._account;fault=body['fault'] if body else ''
            account=deepcopy(proof['financial_account']) if proof is not None and proof['financial_account_exists'] else None
            consumed=proof is not None and self._nonce(proof)==int(body['next_nonce'])
            scope=body['anchor']['genesis']['protocol']['environment'] if body and body['anchor'] and body['anchor']['genesis']['schema']=='gg.native.genesis.v7' else 'PRIVATE_LAN_EXPERIMENT'
            return {'profile':self.name,'role':'account','scope':scope,'public_key':body['public_key'] if body else None,
                'display_address':format_address(body['public_key']) if body else None,
                'label':body['label'] if body else None,'state':'CLOSED' if self._closed else 'FAULT' if self._failed or fault else 'BOUND' if body and body['anchor'] else 'UNBOUND',
                'keys_encrypted_at_rest':True,'whole_disk_rollback_protection':False,'hardware_signer':False,
                'signed_batches':journals.public_number(body['batch_count']) if body else 0,'signed_batches_exact':str(body['batch_count']) if body else '0',
                'own_journal':self.journal_observation()['journal'],'next_signing_nonce':body['next_nonce'] if body else '0',
                'account':account if not fault and not self._failed else None,'account_exists':proof['financial_account_exists'] if proof is not None and not fault and not self._failed else None,
                'account_basis':'LAST_PERSISTED_SIGNER_ACCOUNT_PROOF',
                'certificate_height':self._tip[0] if self._tip else None,'certificate_is_network_liveness':False,
                'payment_state':'NO_SIGNED_PAYMENTS' if not body or not body['batch_count'] else 'NONCE_CONSUMED_OUTCOME_UNRESOLVED' if consumed else 'PENDING_ORIGINALS',
                'payments_executed_asserted':False,'last_error':fault or ('GG_ACCOUNT_STORE_UNAVAILABLE' if self._failed else '')}

    def close(self):
        with self._lock:
            if self._segments is not None:self._segments.close_readers()
            if self._db is not None:self._db.close();self._db=None
            self._key=None;self._review_owner=None;self._closed=True
            self._verified_pending_original=None
            if self._lease is not None:
                try:file_locks.flock(self._lease,file_locks.LOCK_UN)
                finally:os.close(self._lease);self._lease=None
