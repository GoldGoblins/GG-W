"""Lossless transport tests; SDK/work lookups are explicit policy seams.

The LAN cases use real signed TCP and normal original admission. Account inbox
cases retain real public original signatures and private durable inbox writes;
the mocked SDK/work results make no execution or consensus-acceptance claim.
"""
import base64
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import errno
import hashlib
import io
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import ANY,Mock,patch
import zlib

from backend import gg_lossless_wire as codec,gg_lan_dag as lan
from backend.gg_dag_wire import RecordAssembler,record_frames
from backend.gg_node_store import pack,unpack
from backend import gg_protocol_runtime as runtime
from tests import test_lan_get_resume as lan_fixture
from tests import test_protocol_integrated_profiles as account_fixture


class LosslessChunkTests(unittest.TestCase):
    def context(self,raw):
        digest=hashlib.sha256(raw).hexdigest()
        return digest,len(raw),digest,0

    def test_compressible_and_identity_chunks_roundtrip_exact_original_bytes(self):
        random=b''.join(hashlib.sha256(str(index).encode()).digest() for index in range(1024))
        for raw,expected in ((b'original canonical JSON bytes '*1170+b'x'*8,'gzip'),(random,'identity')):
            raw=raw[:codec.CHUNK_BYTES];context=self.context(raw);charged=[]
            value=codec.encode(raw,*context,charge=charged.append)
            self.assertEqual(value['codec'],expected)
            self.assertEqual(codec.decode(value,*context,charge=charged.append),raw)
            self.assertEqual(charged,[len(raw),len(raw)])
            self.assertLessEqual(len(base64.b64decode(value['data'])),codec.CHUNK_BYTES)

    def test_unknown_codec_and_every_context_binding_fail_before_returning_bytes(self):
        raw=b'x'*codec.CHUNK_BYTES;context=self.context(raw);value=codec.encode(raw,*context)
        changes=({'schema':'foreign'},{'codec':'zstd'},{'hash':'b'*64},{'total':len(raw)-1},
                 {'wire_sha256':'b'*64},{'index':True},{'offset':1},{'raw_size':len(raw)-1},
                 {'raw_sha256':'b'*64},{'data':value['data']+'\n'},{'extra':True})
        for change in changes:
            with self.subTest(change=tuple(change)),self.assertRaises(ValueError):
                codec.decode({**value,**change},*context)
        for selection in ({'schema':codec.SCHEMA,'codec':'unknown','chunk_bytes':codec.CHUNK_BYTES},
                          {**codec.select(codec.offer()),'chunk_bytes':True}):
            with self.assertRaisesRegex(ValueError,'SELECTION'):codec.selection(selection)

    def test_offer_rejects_equal_but_noninteger_chunk_size_and_nonexact_shape(self):
        offered=codec.offer()
        for changed in ({**offered,'chunk_bytes':32768.0},{**offered,'chunk_bytes':True},
                        {**offered,'codecs':('identity','gzip')},{**offered,'codecs':['identity','gzip',1]},
                        {**offered,'schema':'unknown'},{**offered,'extra':True},
                        {key:value for key,value in offered.items() if key!='chunk_bytes'}):
            with self.subTest(offer=changed),self.assertRaisesRegex(ValueError,'CODEC_OFFER'):codec.select(changed)
        self.assertEqual(codec.selection(codec.select(offered)),'gzip')

    def test_crc_truncation_members_trailing_and_expansion_bombs_fail_closed(self):
        raw=b'x'*codec.CHUNK_BYTES;context=self.context(raw);value=codec.encode(raw,*context)
        good=base64.b64decode(value['data']);bad_crc=bytearray(good);bad_crc[-8]^=1
        bomb=zlib.compressobj(1,zlib.DEFLATED,16+zlib.MAX_WBITS)
        oversized=bomb.compress(b'x'*(codec.CHUNK_BYTES+1))+bomb.flush()
        for malformed in (good[:-1],bytes(bad_crc),good+good,good+b'junk',oversized,b'x'*(codec.CHUNK_BYTES+1)):
            with self.subTest(size=len(malformed)),self.assertRaises(ValueError):
                codec.decode({**value,'data':base64.b64encode(malformed).decode()},*context)

    def test_checks_between_four_kib_steps_and_denies_credit_before_inflation(self):
        prefix=b''.join(hashlib.sha256(str(index).encode()).digest() for index in range(940))
        raw=prefix+b'x'*(codec.CHUNK_BYTES-len(prefix));context=self.context(raw);value=codec.encode(raw,*context)
        self.assertEqual(value['codec'],'gzip');checks=[]
        def stopped():
            checks.append(None)
            if len(checks)==4:raise ValueError('PUBLIC_CANCELLED')
        with self.assertRaisesRegex(ValueError,'PUBLIC_CANCELLED'):codec.decode(value,*context,check=stopped)
        self.assertEqual(len(checks),4)
        with patch.object(codec.zlib,'decompressobj',side_effect=AssertionError('inflater allocated before credit')):
            with self.assertRaisesRegex(ValueError,'PUBLIC_CREDIT'):
                codec.decode(value,*context,charge=lambda size:(_ for _ in ()).throw(ValueError('PUBLIC_CREDIT')))
        with self.assertRaisesRegex(ValueError,'DEADLINE'):codec.decode(value,*context,deadline=time.monotonic()-1)

    def test_legacy_forms_remain_exact_and_negotiated_assembler_requires_codec_parts(self):
        raw=b'x'*(codec.CHUNK_BYTES*2+7);record={'wire':raw,'hash':'a'*64,'admission_index':1}
        legacy=list(record_frames(record));encoded=list(record_frames(record,codec='gzip'))
        self.assertEqual(legacy[0],encoded[0]);self.assertEqual(legacy[-1],encoded[-1])
        self.assertEqual(set(legacy[1][1]),{'hash','offset','data'})
        assembler=RecordAssembler(codec='gzip');complete=None
        for kind,value in encoded:
            result=assembler.feed(kind,value)
            if result is not None:complete=result
        self.assertEqual(complete,record)
        for stream,selected in ((encoded,None),(legacy,'gzip')):
            assembler=RecordAssembler(codec=selected)
            with self.assertRaises(ValueError):
                for kind,value in stream:assembler.feed(kind,value)
            self.assertFalse(assembler.pending);self.assertEqual(assembler.buffered_bytes,0)

    def test_workspace_refusal_cannot_append_a_chunk_or_leak_partial_assembly(self):
        record={'wire':b'x'*100000,'hash':'a'*64,'admission_index':1};frames=list(record_frames(record,codec='gzip'))
        @contextmanager
        def refused():
            raise ValueError('PUBLIC_RAM_LIMIT')
            yield
        assembler=RecordAssembler(codec='gzip',workspace=refused);assembler.feed(*frames[0])
        with self.assertRaisesRegex(ValueError,'PUBLIC_RAM_LIMIT'):assembler.feed(*frames[1])
        self.assertFalse(assembler.pending);self.assertEqual(assembler.buffered_bytes,0)

    def test_negotiation_never_retries_an_error_after_original_transfer_begins(self):
        attempts=[];deadline=time.monotonic()+2
        @contextmanager
        def connection(*args,**kwargs):
            attempts.append(kwargs['deadline']);yield object()
        peer=SimpleNamespace(_connection=connection,_client_auth=lambda *args,**kwargs:'PUBLIC session',
            _frame=lambda *args:{},_credit=lambda *args:None,_read=lambda *args,**kwargs:({},1),
            _check_frame=lambda *args:{'kind':codec.ACK,'payload':codec.select(codec.offer())})
        with patch.object(lan,'_send',return_value=1):
            with self.assertRaisesRegex(ValueError,'PUBLIC_CORRUPT_DATA'):
                with codec.lan_connection(peer,'a'*64,deadline):raise ValueError('PUBLIC_CORRUPT_DATA')
        self.assertEqual(attempts,[deadline])

    def test_partial_ack_header_body_eof_and_reset_never_trigger_legacy_authentication(self):
        class PartialSocket:
            def __init__(self,prefix,reset):self.data=io.BytesIO(prefix);self.reset=reset
            def settimeout(self,seconds):pass
            def recv(self,size):
                part=self.data.read(size)
                if part:return part
                if self.reset:raise OSError(errno.ECONNRESET,'PUBLIC partial ACK reset')
                return b''
        body=b'{"PUBLIC":"partial acknowledgement"}';header=struct.pack('!I',len(body))
        for prefix in (header[:1],header[:3],header,header+body[:5]):
            for reset in (False,True):
                with self.subTest(prefix=len(prefix),reset=reset):
                    attempts=[];received=[];sock=PartialSocket(prefix,reset);deadline=time.monotonic()+2
                    @contextmanager
                    def connection(*args,**kwargs):attempts.append(kwargs['deadline']);yield sock
                    def read(socket,limit,**kwargs):
                        def account(size):received.append(size);kwargs['on_bytes'](size)
                        return lan._receive(socket,limit,account=account,deadline=kwargs['deadline'])
                    peer=SimpleNamespace(_connection=connection,_client_auth=Mock(return_value='PUBLIC session'),
                        _frame=lambda *args:{},_credit=lambda *args:None,_read=read,_pace_connection=Mock(),
                        _check_frame=Mock(side_effect=AssertionError('partial ACK decoded')))
                    with patch.object(lan,'_send',return_value=1),self.assertRaises((ValueError,OSError)):
                        with codec.lan_connection(peer,'a'*64,deadline):self.fail('partial ACK yielded data connection')
                    self.assertEqual(sum(received),len(prefix));self.assertEqual(attempts,[deadline])
                    peer._client_auth.assert_called_once();peer._pace_connection.assert_not_called()

    def test_zero_byte_old_peer_eof_or_reset_alone_can_select_legacy_with_same_deadline(self):
        for reset in (False,True):
            with self.subTest(reset=reset):
                attempts=[];deadline=time.monotonic()+2
                @contextmanager
                def connection(*args,**kwargs):attempts.append(kwargs['deadline']);yield object()
                def old_peer(*args,**kwargs):
                    self.assertIn('on_bytes',kwargs)
                    if reset:raise OSError(errno.ECONNRESET,'PUBLIC empty old-peer reset')
                    raise ValueError('GG_LAN_EOF')
                peer=SimpleNamespace(_connection=connection,_client_auth=Mock(return_value='PUBLIC session'),
                    _frame=lambda *args:{},_credit=lambda *args:None,_read=old_peer,_pace_connection=Mock())
                with patch.object(lan,'_send',return_value=1):
                    with codec.lan_connection(peer,'a'*64,deadline) as (_,_,selected,base):
                        self.assertIsNone(selected);self.assertEqual(base,0)
                self.assertEqual(attempts,[deadline,deadline]);self.assertEqual(peer._client_auth.call_count,2)
                peer._pace_connection.assert_called_once()


class LosslessLanTests(unittest.TestCase):
    setUp=lan_fixture.LanGetResumeTests.setUp
    cleanup=lan_fixture.LanGetResumeTests.cleanup
    peer=lan_fixture.LanGetResumeTests.peer
    network=lan_fixture.LanGetResumeTests.network
    block=lan_fixture.LanGetResumeTests.block
    large=lan_fixture.LanGetResumeTests.large

    def test_default_auto_negotiates_signed_codec_and_admits_exact_original(self):
        owner,receiver,_,block=self.large();frames=[];original=owner._frame;charges=[]
        charge=receiver._account_codec_raw
        def sent(session,sequence,kind,payload):
            frames.append((kind,deepcopy(payload)));return original(session,sequence,kind,payload)
        def charged(peer,size):charges.append(size);return charge(peer,size)
        with patch.object(owner,'_frame',side_effect=sent),patch.object(receiver,'_account_codec_raw',side_effect=charged):
            self.assertEqual(receiver._pull(owner.public_key,'GET',{'hashes':[block['hash']]}),1)
        self.assertEqual(frames[0][0],codec.ACK)
        parts=[value for kind,value in frames if kind=='DATA_PART']
        self.assertTrue(parts);self.assertTrue(all(value['schema']==codec.SCHEMA for value in parts))
        self.assertEqual(sum(charges),len(block['wire']))
        self.assertEqual(receiver._profile.read_dag(block['hash']),block['wire'])
        self.assertEqual(receiver.snapshot()['canonical_finalized'],0)

    def test_authenticated_old_peer_falls_back_before_any_original_and_keeps_v1_parts(self):
        owner,receiver,_,block=self.large();owner._lossless_wire=False;parts=[];original=owner._frame
        def sent(session,sequence,kind,payload):
            if kind=='DATA_PART':parts.append(deepcopy(payload))
            return original(session,sequence,kind,payload)
        with patch.object(owner,'_frame',side_effect=sent):
            self.assertEqual(receiver._pull(owner.public_key,'GET',{'hashes':[block['hash']]}),1)
        self.assertTrue(parts);self.assertTrue(all(set(value)=={'hash','offset','data'} for value in parts))
        self.assertEqual(receiver._profile.read_dag(block['hash']),block['wire'])

    def test_bad_signed_selection_never_downgrades_or_ingests(self):
        owner,receiver,_,block=self.large();original=owner._frame
        def changed(session,sequence,kind,payload):
            if kind==codec.ACK:payload={**payload,'codec':'unknown'}
            return original(session,sequence,kind,payload)
        with patch.object(owner,'_frame',side_effect=changed),patch.object(receiver,'_ingest') as ingest:
            with self.assertRaisesRegex(ValueError,'SELECTION'):receiver._pull(owner.public_key,'GET',{'hashes':[block['hash']]})
        ingest.assert_not_called();self.assertEqual(receiver._profile.snapshot()['counts']['dag'],0)

    def test_bad_codec_payload_does_not_reauthenticate_or_fall_back(self):
        owner,receiver,_,block=self.large();original=owner._frame;auth=receiver._client_auth;attempts=[]
        def changed(session,sequence,kind,payload):
            if kind=='DATA_PART':payload={**payload,'codec':'unknown'}
            return original(session,sequence,kind,payload)
        def authenticate(*args,**kwargs):attempts.append(None);return auth(*args,**kwargs)
        with patch.object(owner,'_frame',side_effect=changed),patch.object(receiver,'_client_auth',side_effect=authenticate),patch.object(receiver,'_ingest') as ingest:
            with self.assertRaisesRegex(ValueError,'CODEC_CHUNK'):receiver._pull(owner.public_key,'GET',{'hashes':[block['hash']]})
        self.assertEqual(len(attempts),1);ingest.assert_not_called()


class LosslessAccountRelayTests(unittest.TestCase):
    setUp=account_fixture.ProtocolProfileInboxTests.setUp
    close_profiles=account_fixture.ProtocolProfileInboxTests.close_profiles
    book=account_fixture.ProtocolProfileInboxTests.book
    packet=account_fixture.ProtocolProfileInboxTests.packet

    def endpoints(self,raw,*,legacy=False,mutate=None,sender=None):
        from tests.test_protocol_codec_resources import attest_codec_fixture
        server=runtime.ProtocolRuntime();client=runtime.ProtocolRuntime();session=object();peer='a'*64
        packet=self.packet();server._inbox=self.book();server.owner=self.owner;server.producer=Mock()
        server._relay_policy={'accept_accounts':True,'producer_slot':0};server._relay_session=session
        server._schedule_inbox=Mock()
        server._start_inbox_forwarding=Mock()
        server_node=SimpleNamespace(anchor=self.pin,node_key=account_fixture.public_key(301).pubkey().hex(),binary=None,_stamp=None,
                                    certified_state=lambda:deepcopy(packet),selected_proof=lambda *args:deepcopy(packet),
                                    check_broadcast_ready=lambda:True)
        server.node=server_node
        # Explicit unit-only native ACK/kernel seam; real native acceptance
        # remains the separate protected SERVER restore/relay fixture.
        attest_codec_fixture(server,server_node,owner=self.owner,session=session)
        requests=[];claimed=set()
        def call(value,**bounds):
            bounds['check']()
            sending=value['method'] in ('account_chunk','account_chunk_codec','account_finish')
            if sender is not None:
                state=sender._body['payment_submissions'][hashlib.sha256(raw).hexdigest()]['state']
                self.assertEqual(state,'ATTEMPTED' if sending else 'UNSENT')
            elif sending:
                self.assertEqual(claimed,{hashlib.sha256(raw).hexdigest()})
            else:
                self.assertFalse(claimed)
            requests.append(deepcopy(value))
            if legacy and value['method']=='account_codec':raise ValueError('GG_PROTOCOL_RELAY_METHOD')
            if mutate is not None:value=mutate(deepcopy(value))
            return server._relay_account_request(server_node,peer,value,session)
        node=SimpleNamespace(role='LIGHT',anchor=self.pin,endpoint={'server_key':server_node.node_key},binary=None,_stamp=None,
            _check_start=lambda:None,_call=call,selected_proof=Mock(side_effect=lambda *args,**kwargs:deepcopy(packet)),
            verification=lambda **kwargs:nullcontext(),  # Explicit SDK seam; no real verifier/actor in this fixture.
            profile=SimpleNamespace(native_node_signer=lambda:account_fixture.public_key(400)))
        client.node=node;attest_codec_fixture(client,node,client=True,owner=self.owner)
        account=SimpleNamespace(name='PUBLIC lossless account',_lock=threading.RLock(),pending=lambda proof:raw,
                                public_address=lambda:account_fixture.public_key(0).pubkey().hex())
        def check_payment_submission(value,**_):
            self.assertTrue(account._lock._is_owned())
            if type(value) is not bytes or value!=raw:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ORIGINAL_MISMATCH')
            identifier=hashlib.sha256(value).hexdigest()
            if identifier in claimed:raise ValueError('GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED')
        def remember_account(proof,**_):
            self.assertTrue(account._lock._is_owned())
            self.assertEqual(proof,packet)
            self.assertIn(requests[-1]['method'],('account_open','account_open_codec'))
        def claim_payment_submission(value,*,check):
            check_payment_submission(value)
            self.assertIn(requests[-1]['method'],('account_open','account_open_codec'))
            account.remember_account.assert_called()
            check()
            claimed.add(hashlib.sha256(value).hexdigest())
            return {'state':'PAYMENT_SUBMISSION_CLAIMED','payments_executed_asserted':False}
        account.check_payment_submission=Mock(side_effect=check_payment_submission)
        account.remember_account=Mock(side_effect=remember_account)
        account.claim_payment_submission=Mock(side_effect=claim_payment_submission)
        return server,client,account,requests

    def transfer(self,client,account):
        with patch.object(runtime.inbox,'admission_job',return_value={'PUBLIC':'work policy seam'}),\
             patch.object(runtime.economy,'mine_work',return_value=({'PUBLIC':'work policy seam'},0,0)),\
             patch.object(runtime.economy,'verify_work'),\
             patch.object(runtime.financial,'verify_account',side_effect=account_fixture.account_policy):
            return client._submit_light_account(account)

    def test_auto_codec_and_legacy_both_retain_real_signed_originals_before_ack(self):
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                raw=account_fixture.originals(self.pin,start=0,count=101 if legacy else 100)
                server,client,account,requests=self.endpoints(raw,legacy=legacy)
                result=self.transfer(client,account)
                self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS')
                self.assertFalse(result['payments_executed_asserted'])
                self.assertEqual(server._inbox.entries[hashlib.sha256(raw).hexdigest()].raw,raw)
                method='account_chunk' if legacy else 'account_chunk_codec'
                parts=[value for value in requests if value['method']==method]
                self.assertTrue(parts)
                self.assertTrue(all(len(pack(value))<=65536 for value in requests))
                self.assertEqual(client.node.selected_proof.call_count,2)
                account.claim_payment_submission.assert_called_once_with(raw,check=ANY)
                if not legacy:self.assertTrue(all(value['chunk']['schema']==codec.SCHEMA for value in parts))
                sent=len(requests)
                with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
                    self.transfer(client,account)
                self.assertEqual(len(requests),sent)
                account.claim_payment_submission.assert_called_once_with(raw,check=ANY)

    def test_failed_preflight_can_recover_same_original_before_any_chunk_is_claimed(self):
        raw=account_fixture.originals(self.pin,count=100)
        server,client,account,requests=self.endpoints(raw)
        relay=server._relay_account_request
        def deny_open(node,peer,value,session):
            if value['method']=='account_open_codec':raise ValueError('GG_PROTOCOL_RELAY_UPLOAD_LIMIT')
            return relay(node,peer,value,session)
        with patch.object(server,'_relay_account_request',side_effect=deny_open):
            with self.assertRaisesRegex(ValueError,'UPLOAD_LIMIT'):self.transfer(client,account)
        account.claim_payment_submission.assert_not_called()
        with patch.object(codec,'encode',side_effect=ValueError('PUBLIC_ENCODE_FAILURE')):
            with self.assertRaisesRegex(ValueError,'PUBLIC_ENCODE_FAILURE'):self.transfer(client,account)
        account.claim_payment_submission.assert_not_called()
        self.assertFalse(any(value['method'] in ('account_chunk_codec','account_finish') for value in requests))
        self.assertTrue(all(len(upload['data'])==0 for upload in server._uploads.values()))
        self.assertEqual(self.transfer(client,account)['state'],'DURABLE_RECEIVER_ORIGINALS')
        account.claim_payment_submission.assert_called_once_with(raw,check=ANY)

    def test_large_original_uses_actual_frame_credit_in_both_codec_modes(self):
        from backend.gg_native_resources import LiveWorkBudget
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                raw=account_fixture.originals(self.pin,count=800)
                funded=account_fixture.policy_packet(self.pin,account_fixture.public_key(0).pubkey().hex(),balance=10**8)
                with patch.object(self,'packet',return_value=funded):
                    server,client,account,requests=self.endpoints(raw,legacy=legacy)
                budget=client.node.work_budget=LiveWorkBudget(None,transport_only=True)
                budget.configure({'network':5})
                whole_wire=4*((len(raw)+2)//3)+4096
                burst=budget.staging_limit()
                self.assertGreater(whole_wire,burst)
                start=time.monotonic();clock=[start];waited=[];debited=[]
                rate=budget.submission_transport_rate()
                client._codec_client.budget.clock=server._codec_server.budget.clock=lambda:clock[0]
                # Carry the captured LOW native interval into this time seam.
                call=client.node._call
                interval=budget.profile.transport()['client_interval_micros']/1e6
                def exchange(value,**bounds):
                    clock[0]+=interval
                    return call(value,**bounds)
                client.node._call=exchange
                reserve=budget.reserve_submission
                def charge(size):
                    result=reserve(size)
                    if result is None:debited.append(size)
                    return result
                def wait(seconds):
                    self.assertFalse(account._lock._is_owned())
                    waited.append(seconds);clock[0]+=seconds
                    return False
                with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                     patch.object(client._cancel,'wait',side_effect=wait),patch.object(budget,'reserve_submission',side_effect=charge):
                    result=self.transfer(client,account)
                self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS')
                self.assertTrue(waited)
                frames=[row for row in requests if row['method'] in ('account_chunk','account_chunk_codec')]
                self.assertEqual(debited,[len(pack(row)) for row in frames])
                self.assertLessEqual(sum(debited),burst+(rate+1)*(clock[0]-start))
                self.assertEqual(server._inbox.entries[hashlib.sha256(raw).hexdigest()].raw,raw)
                account.claim_payment_submission.assert_called_once_with(raw,check=ANY)

    def test_hard_staging_limit_stops_before_relay_admission(self):
        from backend.gg_native_resources import LiveWorkBudget
        raw=account_fixture.originals(self.pin,count=3000)
        server,client,account,requests=self.endpoints(raw)
        client.node.work_budget=LiveWorkBudget(None,transport_only=True)
        client.node.work_budget.configure(ram_mib=1)
        result=self.transfer(client,account)
        self.assertEqual(result['state'],'WORK_EXCEEDS_RESOURCE_BUDGET')
        self.assertEqual((result['uploaded_bytes'],result['total_bytes']),(0,len(raw)))
        self.assertEqual(requests,[])
        self.assertEqual(server._inbox.snapshot()['retained_documents'],0)
        account.claim_payment_submission.assert_not_called()

    def test_legacy_wire_that_cannot_fit_deadline_leaves_original_unsent(self):
        from backend.gg_native_resources import LiveWorkBudget
        raw=account_fixture.originals(self.pin,count=3000)
        server,client,account,requests=self.endpoints(raw,legacy=True)
        client.node.work_budget=LiveWorkBudget(None,transport_only=True)
        client.node.work_budget.configure({'network':1})
        result=self.transfer(client,account)
        self.assertEqual(result['state'],'WORK_EXCEEDS_RESOURCE_BUDGET')
        self.assertEqual(result['reason'],'RELAY_UPLOAD_WIRE_DEADLINE')
        self.assertEqual([row['method'] for row in requests],['account_codec'])
        self.assertEqual(server._uploads,{})
        account.claim_payment_submission.assert_not_called()

    def test_active_wallet_upload_exceeds_inline_memory_but_reads_only_verified_chunks(self):
        from backend.gg_native_resources import LiveWorkBudget
        wallet=account_fixture.ProtocolProfileInboxTests.account(self,name='StreamSender')
        wallet.bind(self.pin)
        funded=account_fixture.policy_packet(self.pin,wallet.public_address(),balance=10**9)
        reference=wallet.next_batch_reference()
        intent={'recipient':account_fixture.public_key(50).pubkey().hex(),'amount_atomic':'1'}
        with patch.object(runtime.financial,'verify_account',side_effect=account_fixture.account_policy):
            raw=wallet.sign(wallet.review([intent]*2400,funded))
        self.assertGreater(len(raw),1024*1024)
        with patch.object(self,'packet',return_value=funded):
            server,client,_,requests=self.endpoints(raw,legacy=True,sender=wallet)
        budget=client.node.work_budget=LiveWorkBudget(None,transport_only=True)
        budget.configure(ram_mib=1)
        clock=[time.monotonic()];call=client.node._call
        def exchange(value,**bounds):
            clock[0]+=.135
            return call(value,**bounds)
        client.node._call=exchange
        with patch.object(wallet,'_read_original',side_effect=AssertionError('whole original loaded')), \
             patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(runtime.inbox,'admission_job',return_value={'PUBLIC':'work policy seam'}), \
             patch.object(runtime.economy,'mine_work',return_value=({'PUBLIC':'work policy seam'},0,0)), \
             patch.object(runtime.economy,'verify_work'), \
             patch.object(runtime.financial,'verify_account',side_effect=account_fixture.account_policy):
            result=client._submit_light_account(wallet,reference)
            sent=len(requests)
            with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
                client._submit_light_account(wallet)
            self.assertEqual(len(requests),sent)
        self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS')
        self.assertEqual(server._inbox.entries[hashlib.sha256(raw).hexdigest()].raw,raw)
        self.assertEqual(wallet.payment_submission_status(raw)['state'],'ATTEMPTED')

    def test_resource_wait_can_cancel_before_or_after_the_single_durable_claim(self):
        from backend.gg_native_resources import LiveWorkBudget
        raw=account_fixture.originals(self.pin,count=100)
        for first_frame in (False,True):
            with self.subTest(first_frame=first_frame):
                server,client,account,requests=self.endpoints(raw)
                budget=client.node.work_budget=LiveWorkBudget(None,transport_only=True)
                charges=([None] if first_frame else [])+['WAITING_FOR_RESOURCE_BUDGET']
                def stop(_seconds):
                    self.assertFalse(account._lock._is_owned())
                    client._cancel.set()
                    return True
                with patch.object(budget,'reserve_submission',side_effect=charges),patch.object(client._cancel,'wait',side_effect=stop):
                    with self.assertRaisesRegex(ValueError,'RELAY_TRANSFER_STOPPED'):self.transfer(client,account)
                frames=[row for row in requests if row['method']=='account_chunk_codec']
                self.assertEqual(len(frames),int(first_frame))
                self.assertEqual(account.claim_payment_submission.call_count,int(first_frame))
                self.assertFalse(any(row['method']=='account_finish' for row in requests))
                self.assertEqual(server._inbox.snapshot()['retained_documents'],0)
                if first_frame:
                    client._cancel.clear()
                    before=len(requests)
                    with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):self.transfer(client,account)
                    self.assertEqual(len(requests),before)

    def test_resource_wait_expires_without_claiming_the_first_chunk(self):
        from backend.gg_native_resources import LiveWorkBudget
        raw=account_fixture.originals(self.pin,count=100)
        server,client,account,requests=self.endpoints(raw)
        budget=client.node.work_budget=LiveWorkBudget(None,transport_only=True)
        clock=[time.monotonic()]
        def expire(_seconds):
            clock[0]+=runtime._RELAY_UPLOAD_IDLE_SECONDS
            return False
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(client._cancel,'wait',side_effect=expire), \
             patch.object(budget,'reserve_submission',return_value='WAITING_FOR_RESOURCE_BUDGET'):
            with self.assertRaisesRegex(ValueError,'RELAY_UPLOAD_EXPIRED'):self.transfer(client,account)
        self.assertTrue(all(len(upload['data'])==0 for upload in server._uploads.values()))
        self.assertFalse(any(row['method'] in ('account_chunk_codec','account_finish') for row in requests))
        account.claim_payment_submission.assert_not_called()

    def test_lost_chunk_ack_leaves_attempt_consumed_and_never_reposts(self):
        from backend.gg_native_resources import LiveWorkBudget
        raw=account_fixture.originals(self.pin,count=100)
        server,client,account,requests=self.endpoints(raw)
        budget=client.node.work_budget=LiveWorkBudget(None,transport_only=True)
        call=client.node._call
        def lose_ack(value,**bounds):
            response=call(value,**bounds)
            if value['method']=='account_chunk_codec':raise TimeoutError('PUBLIC lost chunk acknowledgement')
            return response
        with patch.object(client.node,'_call',side_effect=lose_ack),patch.object(budget,'reserve_submission',wraps=budget.reserve_submission) as reserve:
            with self.assertRaisesRegex(TimeoutError,'lost chunk acknowledgement'):self.transfer(client,account)
            before=len(requests)
            with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):self.transfer(client,account)
        self.assertEqual(len(requests),before)
        self.assertEqual([len(upload['data']) for upload in server._uploads.values()],[codec.CHUNK_BYTES])
        self.assertFalse(any(row['method']=='account_finish' for row in requests))
        account.claim_payment_submission.assert_called_once_with(raw,check=ANY)
        reserve.assert_called_once()

    def test_prior_nonzero_relay_offset_cannot_claim_or_finalize_original(self):
        raw=account_fixture.originals(self.pin,count=100)
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                server,client,account,requests=self.endpoints(raw,legacy=legacy)
                call=client.node._call
                def prior_offset(value,**bounds):
                    response=call(value,**bounds)
                    if value['method'] in ('account_open','account_open_codec'):
                        return {**response,'offset':len(raw)}
                    return response
                with patch.object(client.node,'_call',side_effect=prior_offset):
                    with self.assertRaisesRegex(ValueError,'UPLOAD_RANGE'):self.transfer(client,account)
                account.claim_payment_submission.assert_not_called()
                self.assertFalse(any(value['method'] in ('account_chunk','account_chunk_codec','account_finish') for value in requests))
                self.assertEqual(server._inbox.snapshot()['retained_documents'],0)

    def test_original_account_signature_is_still_checked_after_lossless_transport(self):
        value=unpack(account_fixture.originals(self.pin,count=100));value['payments'][0]['body']['amount_atomic']='2';raw=pack(value)
        server,client,account,_=self.endpoints(raw)
        with self.assertRaisesRegex(ValueError,'PAYMENT_DOCUMENT_INVALID'):self.transfer(client,account)
        self.assertEqual(server._inbox.snapshot()['retained_documents'],0)

    def test_finish_uses_one_authenticated_decode_for_suffix_funds_and_durable_admission(self):
        raw=account_fixture.originals(self.pin,count=100)
        receiver,_,_,_=self.endpoints(raw)
        header=runtime.inbox.document_header(raw,self.pin)
        identifier=header['document_hash'];peer='a'*64
        receiver._uploads[(peer,identifier)]={'header':header,'data':bytearray(raw),'updated':time.monotonic(),'codec':'gzip'}
        request={'method':'account_finish','document_hash':identifier,'retry':False}
        nonce=65
        required=sum(int(row['body']['amount_atomic'])+int(row['body']['max_fee_atomic'])
            for row in unpack(raw)['payments'][nonce:])
        proof=account_fixture.policy_packet(self.pin,header['sender'],nonce=nonce,balance=required-1)
        receiver.node.selected_proof=Mock(return_value=proof)
        def finish():return receiver._relay_account_request(receiver.node,peer,request,receiver._relay_session)
        with patch.object(runtime.financial,'verify_account',side_effect=account_fixture.account_policy), \
             patch.object(runtime.wire,'_decode_payment_document',wraps=runtime.wire._decode_payment_document) as decode, \
             patch.object(runtime.inbox,'document_header',side_effect=AssertionError('header decoded again')):
            with self.assertRaisesRegex(ValueError,'INBOX_REVIEW_FUNDS'):finish()
            self.assertEqual(decode.call_count,1)
            self.assertEqual(receiver._inbox.snapshot()['retained_documents'],0)
            receiver._start_inbox_forwarding.assert_not_called()
            self.assertIs(type(receiver._uploads[(peer,identifier)]['data']),bytes)
            receiver.node.selected_proof.return_value=account_fixture.policy_packet(self.pin,header['sender'],nonce=nonce,balance=required)
            result=finish()
            self.assertEqual(decode.call_count,2)
        self.assertEqual(result['state'],'DURABLE_RECEIVER_ORIGINALS')
        entry=receiver._inbox.entries[identifier]
        self.assertEqual(entry.raw,raw)
        self.assertIs(entry._payments._raws.document,entry.raw)
        self.assertFalse(result['payments_executed_asserted'])

    def test_finish_rejects_changed_header_and_session_before_writing(self):
        raw=account_fixture.originals(self.pin,count=100)
        receiver,_,_,_=self.endpoints(raw)
        header=runtime.inbox.document_header(raw,self.pin)
        identifier=header['document_hash'];peer='a'*64
        upload={'header':{**header,'end_nonce':'101'},'data':bytearray(raw),'updated':time.monotonic(),'codec':'gzip'}
        receiver._uploads[(peer,identifier)]=upload
        receiver.node.selected_proof=Mock(side_effect=AssertionError('unbound account lookup'))
        request={'method':'account_finish','document_hash':identifier,'retry':False}
        def finish():return receiver._relay_account_request(receiver.node,peer,request,receiver._relay_session)
        with self.assertRaisesRegex(ValueError,'RELAY_UPLOAD_INCOMPLETE'):finish()
        receiver.node.selected_proof.assert_not_called()
        upload['header']=header
        verify=runtime.wire._verify_payment
        def stop(*args,**kwargs):
            value=verify(*args,**kwargs);receiver._cancel.set();return value
        with patch.object(runtime.wire,'_verify_payment',side_effect=stop):
            with self.assertRaisesRegex(ValueError,'RELAY_TARGET_STOPPED'):finish()
        receiver.node.selected_proof.assert_not_called()
        receiver._start_inbox_forwarding.assert_not_called()
        self.assertEqual(receiver._inbox.snapshot()['retained_documents'],0)

    def test_corrupt_codec_never_acknowledges_or_silently_retries_legacy(self):
        raw=account_fixture.originals(self.pin,count=100)
        def corrupt(value):
            if value['method']=='account_chunk_codec':value['chunk']['codec']='unknown'
            return value
        server,client,account,requests=self.endpoints(raw,mutate=corrupt)
        with self.assertRaisesRegex(ValueError,'CODEC_CHUNK'):self.transfer(client,account)
        self.assertFalse(any(value['method'] in ('account_chunk','account_finish') for value in requests))
        self.assertEqual(server._inbox.snapshot()['retained_documents'],0)
        self.assertTrue(all(len(upload['data'])==0 for upload in server._uploads.values()))
        account.claim_payment_submission.assert_called_once_with(raw,check=ANY)
        sent=len(requests)
        with self.assertRaisesRegex(ValueError,'PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
            self.transfer(client,account)
        self.assertEqual(len(requests),sent)

    def test_raw_and_encoded_credit_denial_precedes_codec_append_and_ack(self):
        raw=account_fixture.originals(self.pin,count=100)
        server,client,account,requests=self.endpoints(raw);calls=[]
        def denied(actor,size,work):calls.append((size,work));return False
        server._codec_server.budget.take=denied
        with self.assertRaisesRegex(ValueError,'UPLOAD_LIMIT'):self.transfer(client,account)
        self.assertTrue(calls);self.assertGreater(calls[0][0],codec.CHUNK_BYTES)
        self.assertFalse(any(value['method']=='account_finish' for value in requests))
        self.assertTrue(all(len(upload['data'])==0 for upload in server._uploads.values()))

    def test_account_workspace_wait_obeys_cancellation_and_releases_own_slot(self):
        from tests.test_protocol_codec_resources import attest_codec_fixture
        controller=runtime.ProtocolRuntime();node=SimpleNamespace(role='LIGHT')
        binding=attest_codec_fixture(controller,node,client=True)
        binding.workspaces.acquire();binding.workspaces.acquire()
        try:
            with self.assertRaisesRegex(ValueError,'PUBLIC_CANCELLED'):
                with controller._codec_workspace(lambda:(_ for _ in ()).throw(ValueError('PUBLIC_CANCELLED')),time.monotonic()+1,binding=binding):pass
        finally:binding.workspaces.release();binding.workspaces.release()
        with self.assertRaisesRegex(ValueError,'PUBLIC_FAILURE'):
            with controller._codec_workspace(lambda:None,time.monotonic()+1,binding=binding):raise ValueError('PUBLIC_FAILURE')
        self.assertTrue(binding.workspaces.acquire(blocking=False));self.assertTrue(binding.workspaces.acquire(blocking=False))
        binding.workspaces.release();binding.workspaces.release()
