"""Offline pure carrier fixtures, not physical GSM/RF/phone or SDK proof tests.

Existing reproducible PUBLIC fixture signers provide real account signatures.
No profile, wallet, network, driver, serial port or SDK process is opened. The
proof documents below are only structural UNVERIFIED fixtures. All data stays
in bounded process memory; this suite creates no test artifacts on disk.
"""
from copy import deepcopy
import hashlib
import json
import struct
import unittest
from unittest.mock import patch
import zlib

from backend import gg_transaction_carrier as carrier
from backend import omni_transport as framing
from backend import gg_protocol_operations as operations
from backend.gg_node_store import pack,unpack
from tests.test_financial_general_clients import public_key
from tests.test_protocol_integrated_profiles import public_protocol_pin,originals


class TransactionCarrierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pin=public_protocol_pin();cls.raw=originals(cls.pin,count=1)
        signer=public_key(0);address=signer.pubkey().hex()
        intent={'cancel':{'schema':'gg.financial.nonce-cancel.v1','genesis_hash':cls.pin['genesis_hash'],
            'sender':address,'nonce':'3','replaces':'a'*64}}
        body=operations.fee_body(intent,cls.pin,address,3)
        cls.operation=pack({'schema':operations.DOCUMENT,'genesis_hash':cls.pin['genesis_hash'],
            'intent':intent,'fee':{'body':body,'signature':signer.sign_message(
                b'GG-FINANCIAL-PROTOCOL-FEE-v1\0'+pack(body)).hex()}})

    def proof(self):
        return {'schema':'gg.consensus.proof.v1',**deepcopy(self.pin),
            'state':{'height':1,'state_root':'a'*64},
            'signed_header':{'header':{'height':'2'},'commit':{'height':'2'}}}

    def rebuild_packet(self,packet,*,payload=None,**changes):
        names=('magic','digest','index','count','total','expires','crc')
        fields=dict(zip(names,framing.HEADER.unpack_from(packet)))
        payload=packet[framing.HEADER.size:] if payload is None else payload
        fields.update(changes);fields['crc']=zlib.crc32(payload)
        return framing.HEADER.pack(*(fields[name] for name in names))+payload

    def test_legacy_gg1_wire_defaults_and_caps_are_unchanged(self):
        raw=b'PUBLIC GG1 exact wire';digest=hashlib.sha256(raw).digest()
        expected=struct.pack('!3s32sHHIII',b'GG1',digest,0,1,len(raw),1300,zlib.crc32(raw))+raw
        self.assertEqual(framing.fragment(raw,128,now=1000),[expected])
        receiver=framing.Receiver(clock=lambda:1000)
        self.assertEqual((receiver.rate,receiver.storage,receiver.max_messages),(8192,65536,16))
        self.assertEqual(receiver.receive('PUBLIC',expected)['state'],'DELIVERED')
        for kwargs in ({'data':b'x'*8193},{'data':b'x','expires':4601},{'data':b'x'*8192,'mtu':64}):
            with self.subTest(kwargs=list(kwargs)),self.assertRaises(ValueError):framing.fragment(now=1000,**kwargs)
        packet=framing.fragment(b'PUBLIC GG2',now=1000,profile='GG2')[0]
        self.assertEqual(framing.Receiver(clock=lambda:1000).receive('PUBLIC',packet)['state'],'INVALID_HEADER')
        with self.assertRaises(ValueError):framing.Receiver(bytes_per_minute=1048577)

    def test_only_exact_gg2_profile_supports_new_limits(self):
        self.assertEqual((framing.GG2.max_message,framing.GG2.max_parts,framing.GG2.max_ttl),(263168,32768,604800))
        self.assertEqual(framing.HEADER.unpack(framing.fragment(b'x',now=1000,profile='GG2')[0][:framing.HEADER.size])[5],605800)
        receiver=framing.Receiver(profile='GG2',clock=lambda:1000)
        self.assertEqual((receiver.rate,receiver.storage,receiver.max_messages),(4194304,1048576,4))
        for kwargs in ({'profile':'GG3'},{'profile':'gg2'},{'profile':framing.GG2}):
            with self.subTest(kwargs=str(kwargs)),self.assertRaises(ValueError):framing.fragment(b'x',now=1000,**kwargs)
        for kwargs in ({'max_messages':5},{'storage_bytes':1048577},{'bytes_per_minute':4194305},{'max_messages':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):framing.Receiver(profile='GG2',**kwargs)
        for kwargs in ({'data':b'x'*263169},{'data':b'x','expires':605801},{'data':b'x','mtu':63},
                {'data':b'x','now':float('nan')},{'data':b'x','expires':2**32}):
            options={'profile':'GG2','now':1000,**kwargs}
            with self.subTest(kwargs=list(kwargs)),self.assertRaises(ValueError):framing.fragment(**options)

    def test_real_payment_original_exact_bytes_reorder_duplicates_and_text(self):
        packets=carrier.encode_frames('PAYMENT_ORIGINAL',self.raw,self.pin,now=1000)
        self.assertTrue(all(len(packet)<=96 for packet in packets))
        self.assertEqual(len(carrier.frame_to_text(packets[0])),132)
        result=carrier.reassemble_frames([packets[-1],packets[-1],*reversed(packets[:-1])],self.pin,clock=lambda:1000)
        self.assertEqual(result['raw'],self.raw);self.assertEqual(result['authentication'],'ACCOUNT_SIGNATURE')
        self.assertEqual(result['state'],'REASSEMBLED');self.assertFalse(result['execution_asserted'])
        self.assertFalse(result['proof_verified'])
        lines=carrier.encode_frames(carrier.PAYMENT_ORIGINAL,self.raw,self.pin,now=1000,text=True)
        self.assertTrue(all(type(line) is str and line.isascii() for line in lines))
        self.assertEqual(carrier.decode_frames(lines,self.pin,clock=lambda:1000)['raw'],self.raw)

    def test_real_operation_authorization_uses_existing_decoder(self):
        envelope=carrier.encode_document(carrier.OPERATION_AUTHORIZATION,self.operation,self.pin)
        self.assertEqual(envelope[:4],b'GGTC');self.assertEqual(len(envelope),73+len(self.operation))
        result=carrier.decode_document(envelope,self.pin)
        self.assertEqual(result['raw'],self.operation);self.assertEqual(result['authentication'],'ACCOUNT_AUTHORIZATION')
        self.assertFalse(result['execution_asserted'])
        tampered=unpack(self.operation);tampered['fee']['body']['nonce']='4'
        with self.assertRaises(ValueError):carrier.encode_document(2,pack(tampered),self.pin)

    def test_wrong_pin_and_signed_payload_tamper_are_rejected(self):
        envelope=carrier.encode_document(1,self.raw,self.pin)
        wrong=public_protocol_pin(reward_account=public_key(999).pubkey().hex())
        with self.assertRaisesRegex(ValueError,'CARRIER_GENESIS'):carrier.decode_document(envelope,wrong)
        tampered=unpack(self.raw);tampered['payments'][0]['body']['amount_atomic']='2'
        raw=pack(tampered)
        forged=carrier.ENVELOPE.pack(b'GGTC',1,bytes.fromhex(self.pin['genesis_hash']),len(raw),hashlib.sha256(raw).digest())+raw
        with self.assertRaises(ValueError):carrier.decode_document(forged,self.pin)
        self.assertEqual(carrier.reassemble_frames(framing.fragment(forged,96,now=1000,profile='GG2'),
            self.pin,clock=lambda:1000)['state'],'INVALID_DOCUMENT')

    def test_envelope_checks_exact_length_hash_magic_kind_and_raw_caps(self):
        envelope=carrier.encode_document(1,self.raw,self.pin)
        invalid=(envelope+b'x',envelope[:-1],b'FAIL'+envelope[4:],envelope[:4]+b'\x04'+envelope[5:],
            envelope[:-1]+bytes([envelope[-1]^1]),b'x'*263169,bytearray(envelope))
        for value in invalid:
            with self.subTest(size=len(value)),self.assertRaises(ValueError):carrier.decode_document(value,self.pin)
        for kind in (True,0,4,'payment_original',None):
            with self.subTest(kind=kind),self.assertRaises(ValueError):carrier.encode_document(kind,self.raw,self.pin)
        for kind,cap in carrier.RAW_CAPS.items():
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,'RAW_SIZE'):
                carrier.encode_document(kind,b'x'*(cap+1),self.pin)

    def test_proof_is_exact_pinned_public_schema_and_unverified_without_sdk(self):
        from backend import gg_consensus as native
        proof=self.proof();raw=pack(proof)
        with patch.object(native,'_verify_public',side_effect=AssertionError('No SDK in pure carrier')):
            result=carrier.decode_document(carrier.encode_document(3,raw,self.pin),self.pin)
        self.assertEqual(result['authentication'],'UNVERIFIED');self.assertFalse(result['proof_verified'])
        self.assertFalse(result['execution_asserted']);self.assertEqual(result['raw'],raw)
        pretty=json.dumps(proof,indent=2).encode('utf-8')
        self.assertEqual(carrier.decode_document(carrier.encode_document(3,pretty,self.pin),self.pin)['raw'],pretty)
        changed=deepcopy(proof);changed['genesis']['protocol']['economics']['treasury_bps']=False
        with self.assertRaises(ValueError):carrier.encode_document(3,pack(changed),self.pin)
        for key,value in (('schema','arbitrary.public.v1'),('genesis_hash','f'*64),('genesis',{}),
                ('committee_trust_path',[]),('expected_financial_account','f'*64),('expected_new_selector',{}),
                ('unrelated',{}),('financial_receipt',[])):
            changed={**proof,key:value}
            with self.subTest(key=key),self.assertRaises(ValueError):carrier.encode_document(3,pack(changed),self.pin)
        for key in ('state','signed_header','genesis'):
            changed=deepcopy(proof);del changed[key]
            with self.subTest(missing=key),self.assertRaises(ValueError):carrier.encode_document(3,pack(changed),self.pin)
        with self.assertRaises(ValueError):carrier.encode_document(3,b'{"schema":"gg.consensus.proof.v1"}',self.pin)
        for bad in (b'{"schema":"one","schema":"two"}',b'{"x":NaN}',b'{"x":1e999}',b'{'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):carrier.encode_document(3,bad,self.pin)

    def test_maximum_structural_proof_and_envelope_fit_minimum_mtu(self):
        proof=self.proof();proof['financial_receipt']={'PUBLIC_structural_padding':''}
        padding=262144-len(pack(proof));proof['financial_receipt']['PUBLIC_structural_padding']='x'*padding
        raw=pack(proof);self.assertEqual(len(raw),262144)
        packets=carrier.encode_frames(3,raw,self.pin,mtu=64,now=1000)
        self.assertGreater(len(packets),8192);self.assertLessEqual(len(packets),32768)
        result=carrier.reassemble_frames(reversed(packets),self.pin,clock=lambda:1000)
        self.assertEqual(result['raw'],raw);self.assertEqual(result['authentication'],'UNVERIFIED')
        self.assertFalse(result['execution_asserted'])
        # The framing cap itself is larger than the largest legal envelope.
        # Check its full minimum-MTU capacity without inventing a valid proof.
        payload=b'PUBLIC'+b'x'*(263168-6)
        packets=framing.fragment(payload,64,now=1000,profile='GG2')
        receiver=framing.Receiver(profile='GG2',clock=lambda:1000)
        for packet in packets:result=receiver.receive('PUBLIC',packet)
        self.assertEqual(result['state'],'DELIVERED');self.assertEqual(result['data'],payload)
        self.assertEqual(receiver.used,0)

    def test_nested_private_proof_fields_rejected_on_encode_and_decode(self):
        # All marker values are explicitly public fixture text, never secrets.
        for location,key in (('state','private_key'),('state','Mnemonic'),('state','SEED-PHRASE'),
                ('state',' Signing-Key '),('state','secret_key'),('state','protected_key'),
                ('state','protected_keys'),('state','ciphertext'),
                ('financial_receipt','secret'),('financial_receipt','PRIVATEKEY')):
            proof=self.proof();proof.setdefault(location,{})['nested']=[{'public_key':'PUBLIC fixture key',
                'deeper':[{key:'PUBLIC disposable sensitive-field marker'}]}]
            raw=pack(proof)
            envelope=carrier.ENVELOPE.pack(b'GGTC',3,bytes.fromhex(self.pin['genesis_hash']),len(raw),hashlib.sha256(raw).digest())+raw
            for action in (lambda:carrier.encode_document(3,raw,self.pin),lambda:carrier.decode_document(envelope,self.pin)):
                with self.subTest(location=location,key=key),self.assertRaises(ValueError) as caught:action()
                self.assertEqual(str(caught.exception),'GG_CARRIER_PROOF_PRIVATE_FIELDS')
        packets=framing.fragment(envelope,96,now=1000,profile='GG2')
        self.assertEqual(carrier.reassemble_frames(packets,self.pin,clock=lambda:1000)['state'],'INVALID_DOCUMENT')
        proof=self.proof();proof['state']['public_key']='PUBLIC fixture key'
        proof['state']['validator_key']='PUBLIC fixture validator key';proof['state']['key']='PUBLIC generic field'
        self.assertEqual(carrier.decode_document(carrier.encode_document(3,pack(proof),self.pin),self.pin)['authentication'],'UNVERIFIED')

    def test_proof_audit_depth_and_item_work_are_bounded(self):
        proof=self.proof();nested=[];proof['state']['nested']=nested
        for _ in range(carrier.MAX_PROOF_DEPTH+1):
            child=[];nested.append(child);nested=child
        with self.assertRaisesRegex(ValueError,'^GG_CARRIER_PROOF_LIMIT$'):
            carrier.encode_document(3,pack(proof),self.pin)
        proof=self.proof();proof['state']['many']=[0]*carrier.MAX_PROOF_ITEMS
        raw=pack(proof);self.assertLess(len(raw),carrier.RAW_CAPS[carrier.SDK_PROOF])
        with self.assertRaisesRegex(ValueError,'^GG_CARRIER_PROOF_LIMIT$'):
            carrier.encode_document(3,raw,self.pin)

    def test_loss_expiry_empty_and_restart_replay_never_assert_execution(self):
        packets=carrier.encode_frames(1,self.raw,self.pin,now=1000,expires=1002)
        for frames in ([],packets[:-1]):
            result=carrier.reassemble_frames(frames,self.pin,clock=lambda:1000)
            self.assertEqual(result['state'],'INCOMPLETE');self.assertFalse(result['execution_asserted'])
        clock=[1000];receiver=carrier.CarrierReceiver(self.pin,clock=lambda:clock[0])
        self.assertEqual(receiver.receive('PUBLIC',packets[0])['state'],'INCOMPLETE')
        clock[0]=1003;self.assertEqual(receiver.snapshot()['expired'],1)
        self.assertEqual(receiver.snapshot()['storage_used'],0)
        self.assertNotEqual(receiver.receive('PUBLIC',packets[-1])['state'],'REASSEMBLED')
        complete=carrier.reassemble_frames(packets,self.pin,clock=lambda:1000)
        replay=carrier.reassemble_frames(packets,self.pin,clock=lambda:1000)
        self.assertEqual(complete['document_hash'],replay['document_hash'])
        self.assertFalse(replay['execution_asserted'])
        receiver=carrier.CarrierReceiver(self.pin,clock=lambda:1000)
        for packet in packets:receiver.receive('PUBLIC',packet)
        self.assertEqual(receiver.receive('PUBLIC',packets[0])['state'],'DUPLICATE')

    def test_corruption_conflict_impossible_headers_and_bad_hash(self):
        packets=carrier.encode_frames(1,self.raw,self.pin,now=1000)
        receiver=carrier.CarrierReceiver(self.pin,clock=lambda:1000)
        bad=packets[0][:-1]+bytes([packets[0][-1]^1])
        self.assertEqual(receiver.receive('PUBLIC',bad)['state'],'BAD_CHECKSUM')
        self.assertEqual(receiver.receive('PUBLIC',packets[0])['state'],'INCOMPLETE')
        self.assertEqual(receiver.receive('PUBLIC',self.rebuild_packet(packets[0],total=1000))['state'],'CONFLICT')
        receiver=framing.Receiver(profile='GG2',clock=lambda:1000)
        for changes in ({'count':32769},{'index':len(packets)},{'total':263169},{'expires':605801},
                {'count':1,'index':0,'total':1000}):
            with self.subTest(changes=changes):
                self.assertEqual(receiver.receive('PUBLIC',self.rebuild_packet(packets[0],**changes))['state'],'INVALID_HEADER')
        changed=[self.rebuild_packet(packet,digest=b'\x01'*32) for packet in packets]
        result=carrier.reassemble_frames(changed,self.pin,clock=lambda:1000)
        self.assertEqual(result['state'],'BAD_HASH');self.assertFalse(result['execution_asserted'])

    def test_gg2_queues_storage_and_rate_are_bounded_under_flood(self):
        receiver=framing.Receiver(profile='GG2',clock=lambda:1000,max_messages=1,storage_bytes=8192)
        first=framing.fragment(b'a'*12000,512,now=1000,profile='GG2')
        other=framing.fragment(b'b'*12000,512,now=1000,profile='GG2')
        self.assertEqual(receiver.receive('PUBLIC',first[0])['state'],'PARTIAL')
        self.assertEqual(receiver.receive('PUBLIC',other[0])['state'],'QUEUE_FULL')
        for packet in first[1:]:receiver.receive('PUBLIC',packet)
        snapshot=receiver.snapshot();self.assertLessEqual(snapshot['storage_used'],8192)
        self.assertEqual(snapshot['queued'],1);self.assertGreater(snapshot['rejected'],1)
        receiver=framing.Receiver(profile='GG2',clock=lambda:1000,bytes_per_minute=512)
        for index in range(32):receiver.receive('PUBLIC',first[0])
        self.assertGreater(receiver.snapshot()['rejected'],0)
        self.assertLessEqual(receiver.snapshot()['accepted_bytes'],256)

    def test_text_input_is_strict_canonical_and_bounded(self):
        packet=carrier.encode_frames(1,self.raw,self.pin,now=1000)[0];line=carrier.frame_to_text(packet)
        self.assertEqual(carrier.frame_from_text(line),packet)
        for bad in (line+'\n',line+'=',line.replace('GG2:','GG1:'),'GG2:'+'x'*1000,'GG2:!!!!',line.encode()):
            with self.subTest(kind=type(bad).__name__),self.assertRaises(ValueError):carrier.frame_from_text(bad)
        with self.assertRaises(ValueError):carrier.reassemble_frames(line,self.pin,clock=lambda:1000)
        def excessive():
            for _ in range(carrier.MAX_INPUT_FRAMES+1):yield packet
        # Explicit rate-admission seam: otherwise peer backpressure correctly
        # stops this repeated-frame stream before its independent batch cap.
        with patch.object(carrier.CarrierReceiver,'receive',return_value={'state':'INCOMPLETE'}),self.assertRaisesRegex(ValueError,'INPUT_FRAME_LIMIT'):
            carrier.reassemble_frames(excessive(),self.pin,clock=lambda:1000)

    def test_multiple_documents_are_not_silently_selected(self):
        first=carrier.encode_frames(1,self.raw,self.pin,now=1000)
        second=carrier.encode_frames(2,self.operation,self.pin,now=1000)
        with self.assertRaisesRegex(ValueError,'MULTIPLE_DOCUMENTS'):
            carrier.reassemble_frames([*first,*second],self.pin,clock=lambda:1000)

    def test_kiss_escape_and_pinned_data_port_only_no_ax25_claim(self):
        packet=framing.fragment(b'PUBLIC\xc0\xdb',96,now=1000,profile='GG2')[0]
        encoded=carrier.kiss_encode(packet,port=12)
        self.assertIn(b'\xdb\xdc',encoded);self.assertIn(b'\xdb\xdd',encoded)
        self.assertEqual(carrier.kiss_decode(encoded,expected_port=12),packet)
        for bad in (encoded[:-1],b'\xc0\x00\xdb\x00\xc0',b'\xc0\x01'+packet+b'\xc0',b'\xc0\x00\xc0'+packet+b'\xc0'):
            with self.subTest(size=len(bad)),self.assertRaises(ValueError):carrier.kiss_decode(bad)
        with self.assertRaises(ValueError):carrier.kiss_decode(encoded,expected_port=0)
        with self.assertRaises(ValueError):carrier.kiss_encode(packet,port=16)


if __name__=='__main__':unittest.main()
