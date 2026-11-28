"""Explicit, bounded recovery of the existing local C TESTNET payment.

No constructor starts a service, opens a profile, signs or contacts a node.
Callers own task approval, lifetime and artifact budget. Two new fee originals
are permitted: one exact cancellation and one separately certified slot-1
registration. Interrupted/repeated requests are proof-only. The old journal,
payment, creator core, work wrapper and protected broadcast marker are read-only.
Scheduling quarantine is local bookkeeping, never native retirement or finality.
"""
from copy import deepcopy
import base64
import hashlib
import os
from pathlib import Path
import re
import stat
import time

from backend import gg_financial_dag as financial,gg_financial_protocol as protocol
from backend import gg_financial_wire as wire,gg_protocol_operations as operations
from backend import gg_protocol_setup as setup
from backend.gg_account_address import format_address
from backend.gg_dag_checkpoint import certificate_tip
from backend.gg_node_store import NodeProfile,pack,unpack
from backend.gg_protocol_producer import decode_core,core_id,validate_stored_profile,LEGACY_SCHEMA,SCHEMA as PRODUCER_SCHEMA
from backend.gg_protocol_work_window import assess_work_window
from backend.gg_testnet_client_session import ClientSession,_name,_code
from backend.platform_files import is_link
from backend.gg_native_process_policy import owner_ended

SCHEMA='gg.local-testnet.recovery-request.v1'
QUARANTINE_SCHEMA='gg.local-testnet.recovery-quarantine.v1'
MAX_RECORDS=8
MAX_FEE_AUTHORIZATIONS=2
MAX_BYTES=128*1024
MAX_SUBMIT_CALLS=128
MAX_FEE_ATOMIC=1_000_000
OLD_NONCE=71
OLD_BATCH='72'
OLD_SEQUENCE=72
_HASH=re.compile(r'[0-9a-f]{64}')
_STATES={'RESERVED','SIGNING','SIGNED','SUBMISSION_CHECK','ATTEMPTED',
         'NONCE_CANCELLED','PRODUCER_REGISTERED','ORIGINAL_APPLIED','UNRESOLVED'}


def _digest(value):return hashlib.sha256(pack(value)).hexdigest()


class RecoverySession(ClientSession):
    """Task-specific C recovery using the existing process/file lock protocol."""
    def __init__(self,root,check):
        super().__init__(root,check)
        self.directory=self.root/'recovery-session'
        self._quarantine=None
        self._legacy_facts=set()

    def _owner_ready(self,owner,node,check):
        """Use NodeProfile's real lifetime/lease and full producer validation.

        NodeProfile authenticates its sealed head on create/cold open; it has
        no AccountProfile-style _check method. Revalidate producer rows after
        any DB/metadata change while retaining the existing exclusive lease.
        """
        check()
        def lifetime():
            if (not isinstance(owner,NodeProfile) or owner._closed or owner._failed
                    or owner._lease is None or owner._db is None or owner._schema_version!=7
                    or len(owner._keys)!=3 or getattr(owner,'_native_pipe_closing',False)
                    or owner_ended(owner) or 'network_transition_pending' in owner._meta):
                raise ValueError('GG_TESTNET_RECOVERY_OWNER_UNAVAILABLE')
            try:info=os.fstat(owner._lease)
            except OSError:raise ValueError('GG_TESTNET_RECOVERY_OWNER_UNAVAILABLE') from None
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                raise ValueError('GG_TESTNET_RECOVERY_OWNER_UNAVAILABLE')
        lifetime()
        fact=(id(owner),owner._db.total_changes,owner._db.execute('PRAGMA data_version').fetchone()[0],
              _digest(owner._meta['protocol_producer']))
        if fact not in self._legacy_facts:
            if validate_stored_profile(owner,binary=node.binary,stamp=node._stamp,check=check) is not True:
                raise ValueError('GG_TESTNET_RECOVERY_OLD_ATTEMPT')
            if len(self._legacy_facts)>=4:self._legacy_facts.clear()
            self._legacy_facts.add(fact)
        lifetime()

    def snapshot(self):
        with self._view_lock:
            return deepcopy({'schema':'gg.local-testnet.recovery-session.v1',
                'requests':list(self._requests.values()),'quarantine':self._quarantine,
                'fee_authorization_budget':MAX_FEE_AUTHORIZATIONS,'audit_record_budget':MAX_RECORDS,
                'journal_byte_cap':MAX_BYTES,'submission_policy':'ONCE',
                'current_network_contact_asserted':False})

    def _validate_record(self,value,name):
        if (not isinstance(value,dict) or value.get('schema')!=SCHEMA
                or value.get('request_name')!=name or value.get('kind') not in ('cancel','register')
                or value.get('state') not in _STATES or not isinstance(value.get('payload'),dict)
                or value.get('payload_hash')!=_digest(value['payload'])
                or type(value.get('fee_authorization_reserved')) is not bool
                or type(value.get('broadcast_attempts')) is not int or value['broadcast_attempts'] not in (0,1)
                or type(value.get('may_have_broadcast')) is not bool):
            raise ValueError('GG_TESTNET_RECOVERY_RECORD')
        return value

    @staticmethod
    def _summary(record):
        return {key:deepcopy(record[key]) for key in ('request_name','kind','state','payload',
            'new_batch_number','authorization_id','broadcast_attempts','may_have_broadcast',
            'attempt_status','attempt_count_is_lower_bound',
            'receipt','certificate_height','after_account','last_error','submission_state') if key in record}

    def _load_views(self):
        values={};reserved=[]
        for path in self.directory.glob('request-*.json'):
            if len(values)>=MAX_RECORDS:raise ValueError('GG_TESTNET_RECOVERY_RECORD_BUDGET')
            name=_name(path.name[len('request-'):-len('.json')])
            record=self._validate_record(self._read(path),name)
            values[name]=record
            if record['fee_authorization_reserved']:reserved.append(record['kind'])
        if len(reserved)>MAX_FEE_AUTHORIZATIONS or len(set(reserved))!=len(reserved):
            raise ValueError('GG_TESTNET_RECOVERY_AUTHORIZATION_BUDGET')
        path=self.directory/'quarantine.json'
        quarantine=self._read(path) if path.exists() else None
        if quarantine is not None and (not isinstance(quarantine,dict)
                or quarantine.get('schema')!=QUARANTINE_SCHEMA or quarantine.get('scheduling_only') is not True
                or quarantine.get('retired') is not False or quarantine.get('producer_slot')!=0):
            raise ValueError('GG_TESTNET_RECOVERY_QUARANTINE')
        self._records=values
        with self._view_lock:
            self._requests={name:self._summary(record) for name,record in values.items()}
            self._quarantine=quarantine

    def _save(self,path,record,*,create=False):
        super()._save(path,record,create=create)
        self._records[record['request_name']]=deepcopy(record)

    @staticmethod
    def _fee(value):
        if type(value) is not str or not re.fullmatch(r'[1-9][0-9]{0,6}',value) or int(value)>MAX_FEE_ATOMIC:
            raise ValueError('GG_TESTNET_RECOVERY_FEE_LIMIT')
        return value

    def _old(self,runtime,index,profile,journal_sha256,check):
        """Pin the manifest, original and retained old producer rows read-only."""
        check()
        if index!=2 or type(index) is not int or profile!='LocalGovC' or type(journal_sha256) is not str or not _HASH.fullmatch(journal_sha256):
            raise ValueError('GG_TESTNET_RECOVERY_TARGET')
        node=self._runtime(runtime,index)
        account=runtime.accounts.get(profile);owner=runtime.owner
        if (account is None or account.anchor()!=node.anchor or owner is None
                or owner.name!='LocalOwnerC' or node.profile.name!='LocalVoteC'):
            raise ValueError('GG_TESTNET_RECOVERY_OWNER')
        for obj in (account,owner,node.profile):
            path=Path(obj.root).absolute()
            if ('..' in path.parts or not path.is_relative_to(self.root)
                    or any(is_link(item) for item in (path,*path.parents))):
                raise ValueError('GG_TESTNET_RECOVERY_PROFILE_ROOT')
        manifest=setup.read_public(str(self.root/'topology.json'),MAX_BYTES)
        pin=setup.read_public(str(self.root/'public/pin.json'),MAX_BYTES)
        protocol.validate_pin(pin)
        if (not isinstance(manifest,dict) or manifest.get('schema')!='gg.local-testnet.topology.v1'
                or manifest.get('environment')!='TESTNET' or manifest.get('genesis_hash')!=node.anchor['genesis_hash']
                or manifest.get('chain_id')!=node.anchor['genesis']['chain_id'] or pin!=node.anchor
                or not isinstance(manifest.get('nodes'),list) or len(manifest['nodes'])!=4
                or manifest['nodes'][2].get('owner')!=owner.name or manifest['nodes'][2].get('validator')!=node.profile.name
                or manifest['nodes'][2].get('account')!=profile or not isinstance(manifest.get('files'),dict)
                or manifest['files'].get('public/pin.json')!=_digest(pin)):
            raise ValueError('GG_TESTNET_RECOVERY_MANIFEST')
        invite=setup.read_public(str(self.root/'public/producer-2.json'),4096)
        body=protocol.validate_invite(invite,pin['genesis'])['body'];keys=owner.descriptor()['public_keys']
        if (invite not in pin['genesis']['protocol']['initial_producers']
                or manifest['files'].get('public/producer-2.json')!=_digest(invite)
                or body['producer_key']!=keys[1] or body['owner_peer_key']!=keys[0]
                or body['node_key']!=node.node_key or body['reward_account']!=account.public_address()):
            raise ValueError('GG_TESTNET_RECOVERY_OWNER')
        journal=setup.read_public(str(self.root/'live-workload.json'),256*1024)
        item=journal.get('inflight')
        if (_digest(journal)!=journal_sha256 or journal.get('schema')!='gg.local-testnet.live-workload.v1'
                or journal.get('genesis_hash')!=pin['genesis_hash'] or journal.get('state')!='INCOMPLETE'
                or journal.get('requested')!=20 or journal.get('completed')!=11
                or not isinstance(journal.get('receipts'),list) or len(journal['receipts'])!=11
                or not isinstance(item,dict) or item.get('index')!=11
                or item.get('account_batch_number')!=OLD_BATCH or item.get('before_nonce')!=OLD_NONCE
                or item.get('sender_address')!=account.public_address() or item.get('amount_atomic')!='1000000'):
            raise ValueError('GG_TESTNET_RECOVERY_OLD_JOURNAL')
        raw=account.original(OLD_BATCH);payments=wire.decode_payment_document(raw,node.anchor)
        if len(payments)!=1:raise ValueError('GG_TESTNET_RECOVERY_OLD_ORIGINAL')
        payment=payments[0];tx=wire.intent_id(pack(payment));block=protocol._hash(item['block'])
        if (payment['body']['sender']!=account.public_address() or int(payment['body']['nonce'])!=OLD_NONCE
                or payment['body']['recipient']!=item.get('recipient_address') or payment['body']['amount_atomic']!='1000000'
                or tx!=item.get('transaction_id') or hashlib.sha256(raw).hexdigest()!=item.get('signed_document_hash')):
            raise ValueError('GG_TESTNET_RECOVERY_OLD_ORIGINAL')
        with owner._lock:
            self._owner_ready(owner,node,check)
            row=owner._db.execute('SELECT producer,sequence,wire_hash,wire_bytes,length(core),core FROM protocol_cores WHERE identifier=?',(block,)).fetchone()
            if (row is None or row[0]!=keys[1] or row[1]!=OLD_SEQUENCE or type(row[4]) is not int
                    or not 0<row[4]<=64*1024 or not isinstance(row[5],bytes) or row[3]!=row[4]
                    or hashlib.sha256(row[5]).hexdigest()!=row[2]):
                raise ValueError('GG_TESTNET_RECOVERY_OLD_CORE')
            core=decode_core(row[5],node.anchor)
            if (core_id(core)!=block or core['body']['producer_key']!=keys[1]
                    or core['body']['sequence']!=str(OLD_SEQUENCE) or core['body']['payments']!=payments):
                raise ValueError('GG_TESTNET_RECOVERY_OLD_CORE')
            meta=owner._meta['protocol_producer']
            if meta.get('schema')==LEGACY_SCHEMA and 'broadcast' not in meta:
                # Exact authenticated legacy state proves no transport status.
                # Full existing validation precedes this conservative semantic
                # mapping; absence in another schema never grants a fallback.
                marker='LEGACY_UNKNOWN'
            elif meta.get('schema')==PRODUCER_SCHEMA and isinstance(meta.get('broadcast'),dict):
                marker=meta['broadcast'].get(block)
            else:raise ValueError('GG_TESTNET_RECOVERY_OLD_ATTEMPT')
            if marker not in ('ATTEMPTED','LEGACY_UNKNOWN') or meta['anchor']!=node.anchor:
                raise ValueError('GG_TESTNET_RECOVERY_OLD_ATTEMPT')
            work=owner._db.execute('SELECT length(packet),length(wire),packet,wire FROM protocol_work WHERE identifier=?',(block,)).fetchone()
            work_digest=None
            if work is not None:
                if (type(work[0]) is not int or not 0<work[0]<=256*1024
                        or type(work[1]) is not int or not 0<work[1]<=64*1024
                        or not isinstance(work[2],bytes) or not isinstance(work[3],bytes)
                        or hashlib.sha256(work[3]).hexdigest()!=meta['work'].get(block)):
                    raise ValueError('GG_TESTNET_RECOVERY_OLD_WORK')
                work_digest=_digest([hashlib.sha256(work[2]).hexdigest(),hashlib.sha256(work[3]).hexdigest()])
            elif meta['work'].get(block) is not None:raise ValueError('GG_TESTNET_RECOVERY_OLD_WORK')
        target={'node_index':index,'profile':profile,'genesis_hash':node.anchor['genesis_hash'],
            'journal_sha256':journal_sha256,'sender':account.public_address(),'recipient':item['recipient_address'],
            'old_batch_number':OLD_BATCH,'old_nonce':OLD_NONCE,'old_transaction_id':tx,
            'old_document_hash':hashlib.sha256(raw).hexdigest(),'old_block':block,'old_producer_key':keys[1],
            'old_sequence':OLD_SEQUENCE,'old_marker':marker,'old_work_digest':work_digest}
        return account,target

    def _quarantine_old(self,target,check):
        record={'schema':QUARANTINE_SCHEMA,'target':deepcopy(target),'producer_slot':0,
            'scheduling_only':True,'retired':False,'SDK_selected_asserted':False,
            'reason':'EXISTING_AMBIGUOUS_CORE_NO_REBROADCAST'}
        path=self.directory/'quarantine.json'
        if path.exists():
            if self._read(path)!=record:raise ValueError('GG_TESTNET_RECOVERY_QUARANTINE_CHANGED')
        else:
            check();self._write(path,record,create=True)
        with self._view_lock:self._quarantine=deepcopy(record)

    def _account(self,runtime,check):
        check();node=runtime.node;core=node.certified_state();protocol.verify_selected(core,node.anchor,binary=node.binary,stamp=node._stamp)
        height,_=certificate_tip(core,node.anchor);address=runtime.accounts['LocalGovC'].public_address()
        packet=node.selected_proof('account',address,packet=core)
        result=financial.verify_account(packet,node.anchor,address,binary=node.binary,stamp=node._stamp)
        if (result.get('financial_account_verified') is not True or result.get('financial_account_exists') is not True
                or int(result['certificate_height'])!=height):raise ValueError('GG_TESTNET_RECOVERY_ACCOUNT_PROOF')
        value=result['financial_account']
        return packet,{'address':format_address(address),'nonce':wire.counter(value['nonce'],maximum=2**64-1),
            'balance_atomic':str(wire.counter(value['balance_atomic'],maximum=2**64-1)),
            'certificate_height':height,'state_root':core['state']['state_root']}

    def _reserve(self,name,kind,payload,check):
        if len(self._records)>=MAX_RECORDS:raise ValueError('GG_TESTNET_RECOVERY_RECORD_BUDGET')
        reserved=[v for v in self._records.values() if v['fee_authorization_reserved']]
        if len(reserved)>=MAX_FEE_AUTHORIZATIONS or any(v['kind']==kind for v in reserved):
            raise ValueError('GG_TESTNET_RECOVERY_AUTHORIZATION_BUDGET')
        record={'schema':SCHEMA,'request_name':name,'kind':kind,'payload':payload,'payload_hash':_digest(payload),
            'state':'RESERVED','fee_authorization_reserved':True,'broadcast_attempts':0,
            'may_have_broadcast':False,'attempt_status':'UNSENT','attempt_count_is_lower_bound':False,
            'submission_policy':'ONCE'}
        check();self._save(self.directory/('request-'+name+'.json'),record,create=True)
        return record

    def _new_original(self,runtime,record):
        account=runtime.accounts['LocalGovC'];raw=account.original(record['new_batch_number'])
        value=operations.decode_authorization(raw,runtime.node.anchor);fee=value['fee']['body'];payload=record['payload']
        expected_nonce=OLD_NONCE if record['kind']=='cancel' else OLD_NONCE+1
        if (fee['sender']!=payload['target']['sender'] or fee['nonce']!=str(expected_nonce)
                or fee['max_fee_atomic']!=payload['max_fee_atomic'] or fee['operation_root']!=record['review_operation_root']):
            raise ValueError('GG_TESTNET_RECOVERY_NEW_ORIGINAL')
        if record['kind']=='cancel':
            expected={'cancel':{'genesis_hash':runtime.node.anchor['genesis_hash'],'nonce':str(OLD_NONCE),
                'replaces':payload['target']['old_transaction_id'],'schema':'gg.financial.nonce-cancel.v1','sender':fee['sender']}}
            if value['intent']!=expected:raise ValueError('GG_TESTNET_RECOVERY_NEW_ORIGINAL')
        else:
            body=value['intent']['producer']['body'];keys=runtime.owner.descriptor()['public_keys']
            if (body['producer_key']!=keys[2] or body['owner_peer_key']!=keys[0]
                    or body['node_key']!=runtime.node.node_key or body['reward_account']!=fee['sender']
                    or body['platform']!=payload['platform']
                    or body['label_utf8']!=base64.b64encode(payload['label'].encode('utf-8')).decode()):
                raise ValueError('GG_TESTNET_RECOVERY_REGISTRATION_BINDING')
        identifier=operations.authorization_id(value['fee']);digest=hashlib.sha256(raw).hexdigest()
        if record.get('authorization_id',identifier)!=identifier or record.get('new_document_hash',digest)!=digest:
            raise ValueError('GG_TESTNET_RECOVERY_NEW_ORIGINAL')
        return raw,value,identifier,digest

    def _outcome(self,runtime,record,check):
        raw,value,identifier,digest=self._new_original(runtime,record)
        check();result=runtime.dispatch('protocol.operation_outcome',{'profile':'LocalGovC','batch_number':record['new_batch_number']})
        expected='NONCE_CANCELLED' if record['kind']=='cancel' else 'PRODUCER_REGISTERED';receipt=result.get('receipt')
        fee=value['fee']['body']
        if (result.get('state')!=expected or result.get('matches_original') is not True or not isinstance(receipt,dict)
                or receipt.get('schema')!='gg.financial.operation-receipt.v1' or receipt.get('kind')!=expected
                or receipt.get('authorization_id')!=identifier or receipt.get('sender')!=fee['sender']
                or receipt.get('nonce')!=fee['nonce'] or receipt.get('operation_root')!=fee['operation_root']):
            raise ValueError('GG_TESTNET_RECOVERY_OUTCOME_UNRESOLVED')
        _,after=self._account(runtime,check)
        if after['nonce']<int(fee['nonce'])+1 or after['certificate_height']<int(result['certificate_height']):
            raise ValueError('GG_TESTNET_RECOVERY_ACCOUNT_NOT_ADVANCED')
        if record['kind']=='register':
            key=value['intent']['producer']['body']['producer_key'];selector={'namespace':'producers','key':key}
            check();packet=runtime.node.selected_proof('registry',selector)
            verified=protocol.verify_selected(packet,runtime.node.anchor,registry=selector,binary=runtime.node.binary,stamp=runtime.node._stamp)
            if verified.get('financial_registry_exists') is not True:raise ValueError('GG_TESTNET_RECOVERY_REGISTRY_UNRESOLVED')
            selected=unpack(base64.b64decode(verified['financial_registry_value'],validate=True))
            if selected.get('invite')!=value['intent']['producer'] or int(packet['state']['height'])+1<int(result['certificate_height']):
                raise ValueError('GG_TESTNET_RECOVERY_REGISTRY_UNRESOLVED')
        return {'state':expected,'authorization_id':identifier,'new_document_hash':digest,
            'receipt':receipt,'certificate_height':int(result['certificate_height']),'after_account':after,
            'may_have_broadcast':False,'last_error':''}

    def _wait_window(self,runtime,check):
        while True:
            check();packet=runtime.node.certified_state()
            protocol.verify_selected(packet,runtime.node.anchor,binary=runtime.node.binary,stamp=runtime.node._stamp)
            window=assess_work_window(packet,runtime.node.anchor,now_ns=time.time_ns(),headroom_blocks=4,
                min_epoch_headroom_ns=10**9,max_certificate_age_ns=4*10**9)
            if window['ready']:return
            time.sleep(.025)

    def _submit(self,runtime,index,profile,record,check):
        path=self.directory/('request-'+record['request_name']+'.json');account=runtime.accounts[profile]
        raw,_,identifier,digest=self._new_original(runtime,record)
        for _ in range(MAX_SUBMIT_CALLS):
            check();_,target=self._old(runtime,index,profile,record['payload']['target']['journal_sha256'],check)
            if target!=record['payload']['target']:raise ValueError('GG_TESTNET_RECOVERY_TARGET_CHANGED')
            if record['kind']=='register':self._wait_window(runtime,check)
            with account._lock:
                packet,_=self._account(runtime,check)
                if account.pending_authorization(packet)!=raw:raise ValueError('GG_TESTNET_RECOVERY_PENDING_AUTHORIZATION_CHANGED')
                status=account.operation_submission_status(raw)
                if status['state']!='UNSENT':raise ValueError('GG_TESTNET_RECOVERY_EXISTING_ATTEMPT_READ_ONLY')
                record.update(state='SUBMISSION_CHECK',may_have_broadcast=True,authorization_id=identifier,new_document_hash=digest,
                    attempt_status='UNKNOWN',attempt_count_is_lower_bound=True)
                check();self._save(path,record)
                try:
                    result=runtime.dispatch('protocol.operation_submit',{'profile':profile,'attempts':65536,
                        'expected_authorization':identifier})
                except Exception:
                    # Claim may have committed before transport raised. Record
                    # an observed reservation if its exact protected status is
                    # still readable; otherwise zero is only a lower bound.
                    try:observed=account.operation_submission_status(raw)
                    except Exception:pass
                    else:
                        if observed.get('state')=='ATTEMPTED':
                            record.update(state='ATTEMPTED',broadcast_attempts=1,
                                attempt_status='ATTEMPTED',attempt_count_is_lower_bound=False)
                    self._save(path,record)
                    raise
                status=account.operation_submission_status(raw)
                record.update(submission_state=result.get('state','UNOBSERVED'))
                if status['state']=='ATTEMPTED':
                    record.update(state='ATTEMPTED',broadcast_attempts=1,
                        attempt_status='ATTEMPTED',attempt_count_is_lower_bound=False)
                    self._save(path,record)
                    if result.get('state')!='MEMPOOL_ACCEPTED':raise ValueError('GG_TESTNET_RECOVERY_SUBMISSION_UNRESOLVED')
                    break
                if (status['state']!='UNSENT' or result.get('state') not in
                        ('WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WORK_ATTEMPTS_FINISHED')):
                    raise ValueError('GG_TESTNET_RECOVERY_SUBMISSION_UNRESOLVED')
                record.update(state='SIGNED',may_have_broadcast=False,
                    attempt_status='UNSENT',attempt_count_is_lower_bound=False);self._save(path,record)
                if result.get('nonce_space_exhausted'):raise ValueError('GG_TESTNET_RECOVERY_WORK_EXHAUSTED')
            check();time.sleep(.025)
        else:raise ValueError('GG_TESTNET_RECOVERY_WORK_BUDGET')
        while True:
            check()
            try:completed=self._outcome(runtime,record,check)
            except (ValueError,OSError) as error:
                record['last_error']=_code(error)
                check();time.sleep(.05)
            else:
                record.update(completed);self._save(path,record);return self._summary(record)

    def _existing(self,runtime,record,payload,check):
        if record['payload']!=payload:raise ValueError('GG_TESTNET_RECOVERY_PAYLOAD_CHANGED')
        if 'new_batch_number' not in record or 'review_operation_root' not in record:
            raise ValueError('GG_TESTNET_RECOVERY_EXISTING_REQUEST_READ_ONLY')
        completed=self._outcome(runtime,record,check)
        record.update(completed);self._save(self.directory/('request-'+record['request_name']+'.json'),record)
        return self._summary(record)

    def cancel_pending(self,runtime,index,profile,*,journal_sha256,request_name,max_fee_atomic='1000000',timeout_seconds=45):
        name=_name(request_name);fee=self._fee(max_fee_atomic);check=self._bounded(timeout_seconds)
        with self._locked(check),self._controlled(runtime,check):
            account,target=self._old(runtime,index,profile,journal_sha256,check)
            payload={'target':target,'max_fee_atomic':fee};path=self.directory/('request-'+name+'.json')
            self._quarantine_old(target,check)
            if name in self._records:return self._existing(runtime,self._records[name],payload,check)
            with account._lock:
                packet,before=self._account(runtime,check)
                if before['nonce']!=OLD_NONCE or int(account.snapshot()['next_signing_nonce'])!=OLD_NONCE+1:
                    raise ValueError('GG_TESTNET_RECOVERY_NONCE_NOT_PENDING')
                if account.pending_authorization(packet) is not None:raise ValueError('GG_TESTNET_RECOVERY_UNRELATED_AUTHORIZATION')
                record=self._reserve(name,'cancel',payload,check)
                try:
                    check();review=runtime.dispatch('protocol.cancel_review',{'profile':profile,'max_fee_atomic':fee})
                    if review.get('kind')!='cancel' or review.get('nonce')!=str(OLD_NONCE) or review.get('max_fee_atomic')!=fee:
                        raise ValueError('GG_TESTNET_RECOVERY_REVIEW_CHANGED')
                    record.update(state='SIGNING',new_batch_number=account.next_batch_reference()['number'],
                        review_operation_root=review['operation_root'],before_account=before)
                    self._save(path,record);check();runtime.dispatch('protocol.operation_sign',{'profile':profile,
                        'expected_review_id':review['review_id']})
                    _,_,identifier,digest=self._new_original(runtime,record)
                    record.update(state='SIGNED',authorization_id=identifier,new_document_hash=digest);self._save(path,record)
                except Exception as error:
                    record['last_error']=_code(error);self._save(path,record);raise
            try:return self._submit(runtime,index,profile,record,check)
            except Exception as error:
                record['last_error']=_code(error);self._save(path,record);raise

    def register_slot(self,runtime,index,profile,*,cancel_request_name,producer_slot=1,request_name,
                      max_fee_atomic='1000000',timeout_seconds=45,label='Local C recovery producer',platform='windows'):
        name=_name(request_name);cancel_name=_name(cancel_request_name);fee=self._fee(max_fee_atomic);check=self._bounded(timeout_seconds)
        if type(producer_slot) is not int or producer_slot!=1:raise ValueError('GG_TESTNET_RECOVERY_SLOT')
        if (type(label) is not str or not 1<=len(label.encode('utf-8'))<=96
                or any(ord(char)<32 or ord(char)==127 for char in label)
                or platform not in ('windows','linux','termux','other')):
            raise ValueError('GG_TESTNET_RECOVERY_REGISTRATION_LABEL')
        with self._locked(check),self._controlled(runtime,check):
            cancellation=self._records.get(cancel_name)
            if cancellation is None or cancellation['kind']!='cancel':raise ValueError('GG_TESTNET_RECOVERY_CANCELLATION_REQUIRED')
            account,target=self._old(runtime,index,profile,cancellation['payload']['target']['journal_sha256'],check)
            if target!=cancellation['payload']['target']:raise ValueError('GG_TESTNET_RECOVERY_TARGET_CHANGED')
            self._quarantine_old(target,check)
            # Re-audit the exact cancellation; a cached label grants no right
            # to move on to a new account signature or producer registration.
            self._outcome(runtime,cancellation,check)
            payload={'target':target,'max_fee_atomic':fee,'cancel_request_name':cancel_name,
                'producer_slot':1,'label':label,'platform':platform}
            path=self.directory/('request-'+name+'.json')
            if name in self._records:return self._existing(runtime,self._records[name],payload,check)
            self._wait_window(runtime,check)
            with account._lock:
                packet,before=self._account(runtime,check)
                if before['nonce']!=OLD_NONCE+1 or int(account.snapshot()['next_signing_nonce'])!=OLD_NONCE+1:
                    raise ValueError('GG_TESTNET_RECOVERY_NONCE_NOT_FRESH')
                key=runtime.owner.descriptor()['public_keys'][2];selector={'namespace':'producers','key':key}
                found=runtime.node.selected_proof('registry',selector)
                verified=protocol.verify_selected(found,runtime.node.anchor,registry=selector,binary=runtime.node.binary,stamp=runtime.node._stamp)
                if verified.get('financial_registry_exists') is not False:raise ValueError('GG_TESTNET_RECOVERY_SLOT_ALREADY_REGISTERED')
                record=self._reserve(name,'register',payload,check)
                try:
                    check();review=runtime.dispatch('protocol.registration_review',{'profile':profile,'producer_slot':1,
                        'label':label,'platform':platform,'max_fee_atomic':fee})
                    if review.get('kind')!='producer' or review.get('nonce')!=str(OLD_NONCE+1) or review.get('max_fee_atomic')!=fee:
                        raise ValueError('GG_TESTNET_RECOVERY_REVIEW_CHANGED')
                    record.update(state='SIGNING',new_batch_number=account.next_batch_reference()['number'],
                        review_operation_root=review['operation_root'],before_account=before)
                    self._save(path,record);check();runtime.dispatch('protocol.operation_sign',{'profile':profile})
                    _,_,identifier,digest=self._new_original(runtime,record)
                    record.update(state='SIGNED',authorization_id=identifier,new_document_hash=digest);self._save(path,record)
                except Exception as error:
                    record['last_error']=_code(error);self._save(path,record);raise
            try:return self._submit(runtime,index,profile,record,check)
            except Exception as error:
                record['last_error']=_code(error);self._save(path,record);raise
