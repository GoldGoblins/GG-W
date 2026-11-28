"""Real public-certificate WASM verification and bounded loopback viewer tests."""
from __future__ import annotations

import base64
import copy
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib.parse import urlsplit

from backend import gg_consensus_web as web
from backend.gg_financial_wire import MAX_PAYMENTS
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'support/gg-consensus'
FLAGS=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
_FIXTURE=None
_FOREIGN_FIXTURE=None
_WALLET_V8_FIXTURE=None


def pack(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def fixture():
    """Generate only public data in a scratch module, using the native Go tests."""
    global _FIXTURE,_FOREIGN_FIXTURE,_WALLET_V8_FIXTURE
    if _FIXTURE is not None:return copy.deepcopy(_FIXTURE[0]),_FIXTURE[1]
    spec=importlib.util.spec_from_file_location('gg_light_installer',SOURCE/'install_toolchain.py')
    installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
    executable=installer.TARGET/'go/bin/go.exe'
    if os.name!='nt':executable=Path(shutil.which('go') or '/missing-go')
    if not executable.is_file() or not (installer.TARGET/'verifier.wasm').is_file():
        raise unittest.SkipTest('Explicitly install the pinned GG consensus tools and light verifier first')
    with tempfile.TemporaryDirectory(prefix='gg-public-wasm-fixture-') as directory,ArtifactBudget(Path(directory)) as budget:
        scratch=budget.path
        temporary=scratch/'test-tmp'
        temporary.mkdir()
        environment={**installer.build_environment(),**{name:str(temporary) for name in ('TEMP','TMP','TMPDIR','GOTMPDIR')},
                     'GOPROXY':'off','GOSUMDB':'off'}
        for path in [SOURCE/'go.mod',SOURCE/'go.sum',*SOURCE.glob('*.go'),SOURCE/'light/fixture_export_test.go']:
            shutil.copyfile(path,scratch/path.name)
        modfile=Path(installer.sdk_overlay_flags(installer.TARGET,environment,executable)[1])
        for suffix in ('.mod','.sum'):shutil.copyfile(modfile.with_suffix(suffix),scratch/('build'+suffix))
        result=subprocess.run([str(executable),'test','-modfile',str(scratch/'build.mod'),'-p','2','-mod=readonly','-tags=gg_public_fixture','-run','^TestExportWasmFixture$','-v','.'],
            cwd=scratch,env=environment,capture_output=True,timeout=90,creationflags=FLAGS)
        budget.check_budget()
    if result.returncode:raise AssertionError('GG_PUBLIC_FIXTURE_BUILD_FAILED')
    rows=[line.split(b' ',1)[1] for line in result.stdout.splitlines() if line.startswith(b'GG_PUBLIC_FIXTURE ')]
    if len(rows)!=1:raise AssertionError('GG_PUBLIC_FIXTURE_OUTPUT_FAILED')
    public_packet=json.loads(base64.b64decode(rows[0],validate=True))
    foreign=[line.split(b' ',1)[1] for line in result.stdout.splitlines() if line.startswith(b'GG_FOREIGN_FIXTURE ')]
    if len(foreign)!=1:raise AssertionError('GG_FOREIGN_FIXTURE_OUTPUT_FAILED')
    _FOREIGN_FIXTURE=json.loads(base64.b64decode(foreign[0],validate=True))
    wallet=[line.split(b' ',1)[1] for line in result.stdout.splitlines() if line.startswith(b'GG_WALLET_V8_FIXTURE ')]
    if len(wallet)!=1:raise AssertionError('GG_WALLET_V8_FIXTURE_OUTPUT_FAILED')
    _WALLET_V8_FIXTURE=json.loads(base64.b64decode(wallet[0],validate=True))
    _FIXTURE=(public_packet,installer)
    return copy.deepcopy(_FIXTURE[0]),installer


class GeneralAccountPolicyTests(unittest.TestCase):
    """Request pin/projection policy only; cryptographic tests run real WASM."""
    def policy(self,packet,trust,result=None,address=''):
        node=shutil.which('node')
        if not node:self.skipTest('Node is required for public proof policy tests')
        script="const fs=require('node:fs'),p=require(process.argv[1]),v=JSON.parse(fs.readFileSync(0,'utf8'));try{const raw=p.pinPacket(v.packet,p.pinWallet(v.trust,v.address));process.stdout.write(JSON.stringify({ok:true,pinned:JSON.parse(raw),account:v.result?p.verifiedAccount(raw,v.result):null}));}catch(e){process.stdout.write(JSON.stringify({ok:false,error:p.publicError(e)}));}"
        run=subprocess.run([node,'-e',script,str(web.ASSETS/'proof-policy.js')],input=pack({'packet':pack(packet).decode(),'trust':trust,'result':result,'address':address}),capture_output=True,timeout=5,creationflags=FLAGS)
        self.assertEqual(run.returncode,0)
        return json.loads(run.stdout)

    def sample(self):
        address='a'*64;genesis={'chain_id':'ggnet:'+'b'*24}
        packet={'genesis':genesis,'genesis_hash':'c'*64,'expected_financial_account':address,
                'financial_account':{'proof':{'address':address}},'state':{'symbol':'GG-NET-TEST','decimals':6}}
        trust={'genesis':genesis,'genesis_hash':'c'*64,'expected_financial_account':address}
        return packet,trust

    def test_account_proof_requires_the_independently_pinned_requested_address(self):
        packet,trust=self.sample()
        self.assertTrue(self.policy(packet,trust)['ok'])
        for mode in ('missing_pin','different_pin','provider_changes_both_fields'):
            with self.subTest(mode=mode):
                value=copy.deepcopy(packet);pin=copy.deepcopy(trust)
                if mode=='missing_pin':pin.pop('expected_financial_account')
                elif mode=='different_pin':pin['expected_financial_account']='d'*64
                else:value['expected_financial_account']='d'*64;value['financial_account']['proof']['address']='d'*64
                outcome=self.policy(value,pin)
                self.assertFalse(outcome['ok']);self.assertEqual(outcome['error'],'GG_PROOF_PIN_MISMATCH')

    def test_verified_general_account_projection_preserves_decimal_nonce(self):
        packet,trust=self.sample();address=trust['expected_financial_account']
        result={'verified':True,'financial_account_verified':True,'financial_account_address':address,'financial_account_exists':True,
                'financial_account':{'address':address,'balance_atomic':'123','nonce':'18446744073709551615'}}
        outcome=self.policy(packet,trust,result)
        self.assertTrue(outcome['ok']);self.assertEqual(outcome['account'],{'address':address,'balance_atomic':'123','nonce':'18446744073709551615','exists':True,'symbol':'GG-NET-TEST','decimals':6})
        result['financial_account_address']='d'*64
        self.assertFalse(self.policy(packet,trust,result)['ok'])

    def test_typed_wallet_pins_the_request_without_replacing_the_session_selector(self):
        packet,trust=self.sample();address=trust['expected_financial_account']
        base={name:value for name,value in trust.items() if name!='expected_financial_account'}
        self.assertTrue(self.policy(packet,base,address='0x'+address)['ok'])
        self.assertEqual(self.policy(packet,trust,address='0x'+'d'*64),{'ok':False,'error':'GG_PROOF_PIN_MISMATCH'})
        self.assertEqual(self.policy(packet,base,address=address),{'ok':False,'error':'GG_PROOF_WALLET_ADDRESS'})

    def test_verified_absence_is_explicit_and_cannot_carry_a_fabricated_account(self):
        packet,trust=self.sample();address=trust['expected_financial_account']
        result={'verified':True,'financial_account_verified':True,'financial_account_address':address,'financial_account_exists':False,'financial_account':None}
        outcome=self.policy(packet,trust,result)
        self.assertTrue(outcome['ok']);self.assertFalse(outcome['account']['exists'])
        self.assertNotIn('balance_atomic',outcome['account']);self.assertNotIn('nonce',outcome['account'])
        result['financial_account']={'address':address,'balance_atomic':'999','nonce':'0'}
        self.assertFalse(self.policy(packet,trust,result)['ok'])


class SelectedPublicProofPolicyTests(unittest.TestCase):
    """Request selection boundaries only; real WASM checks certificates below."""
    policy=GeneralAccountPolicyTests.policy

    def samples(self):
        base={'genesis':{'chain_id':'ggnet:'+'a'*24},'genesis_hash':'b'*64}
        selectors={'receipt':{'block':'c'*64,'index':0,'transaction_id':'d'*64},
                   'registry':{'namespace':'producers','key':'e'*64},'block':'c'*64,
                   'reward':{'index':'1','address':'f'*64}}
        for name,selector in selectors.items():
            packet={**copy.deepcopy(base),'financial_'+name:{},'expected_financial_'+name:copy.deepcopy(selector)}
            trust={**copy.deepcopy(base),'expected_financial_'+name:copy.deepcopy(selector)}
            yield name,packet,trust

    def test_every_selected_proof_requires_an_independent_request(self):
        for name,packet,trust in self.samples():
            selector='expected_financial_'+name
            with self.subTest(proof=name):
                self.assertTrue(self.policy(packet,trust)['ok'])
                missing=copy.deepcopy(trust);missing.pop(selector)
                self.assertEqual(self.policy(packet,missing),{'ok':False,'error':'GG_PROOF_PIN_MISMATCH'})
                changed=copy.deepcopy(packet)
                if isinstance(changed[selector],dict):changed[selector]['provider_override']='x'
                else:changed[selector]='9'*64
                self.assertEqual(self.policy(changed,trust),{'ok':False,'error':'GG_PROOF_PIN_MISMATCH'})

    def test_requested_proof_cannot_be_omitted_from_an_otherwise_valid_packet(self):
        for name,packet,trust in self.samples():
            packet.pop('financial_'+name);packet.pop('expected_financial_'+name)
            with self.subTest(proof=name):
                self.assertEqual(self.policy(packet,trust),{'ok':False,'error':'GG_PROOF_PIN_MISMATCH'})
        packet,trust=GeneralAccountPolicyTests.sample(self)
        packet.pop('financial_account');packet.pop('expected_financial_account')
        self.assertEqual(self.policy(packet,trust),{'ok':False,'error':'GG_PROOF_PIN_MISMATCH'})

    def trust(self):
        from tests.test_financial_general_clients import public_general_pin,public_key
        value=public_general_pin()
        value.update(expected_financial_account=public_key(0).pubkey().hex(),
            expected_financial_receipt={'block':'c'*64,'index':4999,'transaction_id':'d'*64},
            expected_financial_registry={'namespace':'operations','key':'e'*64},expected_financial_block='c'*64,
            expected_financial_reward={'index':'1','address':public_key(1).pubkey().hex()})
        return value

    def test_loopback_trust_keeps_an_owned_copy_of_every_exact_selector(self):
        trust=self.trust();pinned=web._pin(trust)
        self.assertEqual(pinned,trust)
        trust['expected_financial_receipt']['index']=0
        self.assertEqual(pinned['expected_financial_receipt']['index'],4999)

    def test_holder_accrual_requires_the_same_independent_wallet_and_registry_pin(self):
        trust=self.trust()
        address=trust['expected_financial_account']
        trust['expected_financial_registry']={'namespace':'holder_fees','key':address}
        self.assertEqual(web._pin(trust)['expected_financial_registry']['key'],address)
        packet={'genesis':trust['genesis'],'genesis_hash':trust['genesis_hash'],
                'expected_financial_account':address,'financial_account':{'proof':{'address':address}},
                'expected_financial_registry':trust['expected_financial_registry'],'financial_registry':{}}
        pin={k:packet[k] for k in ('genesis','genesis_hash','expected_financial_account','expected_financial_registry')}
        self.assertTrue(self.policy(packet,pin)['ok'])
        pin.pop('expected_financial_account')
        with self.assertRaisesRegex(ValueError,'PROOF_PIN_MISMATCH'):web._pin(pin)
        packet.pop('expected_financial_account');packet.pop('financial_account')
        self.assertFalse(self.policy(packet,pin)['ok'])

    def test_loopback_pins_receipts_beyond_the_old_batch_size(self):
        for index in (5000, MAX_PAYMENTS-1):
            with self.subTest(index=index):
                trust=self.trust()
                trust['expected_financial_receipt']['index']=index
                self.assertEqual(web._pin(trust)['expected_financial_receipt'],
                                 trust['expected_financial_receipt'])

    def test_loopback_pin_rejects_ambiguous_or_out_of_bound_selectors(self):
        for name,value in (
            ('expected_financial_account','0'*64),('expected_financial_block','G'*64),
            ('expected_financial_receipt',{'block':'c'*64,'index':True,'transaction_id':'d'*64}),
            ('expected_financial_receipt',{'block':'c'*64,'index':MAX_PAYMENTS,'transaction_id':'d'*64}),
            ('expected_financial_receipt',{'block':'c'*64,'index':0,'transaction_id':'d'*64,'trusted':True}),
            ('expected_financial_registry',{'namespace':'unknown','key':'e'*64}),
            ('expected_financial_reward',{'index':'0','address':'f'*64}),
            ('expected_financial_reward',{'index':'18446744073709551616','address':'f'*64}),
            ('expected_financial_reward',{'index':1,'address':'f'*64})):
            trust=self.trust();trust[name]=value
            with self.subTest(selector=name,value_type=type(value).__name__),self.assertRaises(ValueError):web._pin(trust)
        trust=self.trust();trust['trusted']=True
        with self.assertRaises(ValueError):web._pin(trust)


class PublicFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet,cls.installer=fixture()
        cls.trust={'genesis':cls.packet['genesis'],'genesis_hash':cls.packet['genesis_hash']}


class WasmVerificationTests(PublicFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.node=shutil.which('node')
        if not cls.node:raise unittest.SkipTest('Node is required for the real WASM integration tests')

    def verify(self,packet=None,trust=None,raw=None):
        value={'packet':raw if raw is not None else pack(self.packet if packet is None else packet).decode(),
               'trust':self.trust if trust is None else trust}
        result=subprocess.run([self.node,str(SOURCE/'light/node_verify.cjs'),str(self.installer.TARGET),str(web.ASSETS)],
            input=pack(value),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=7,creationflags=FLAGS)
        try:output=json.loads(result.stdout)
        except (ValueError,UnicodeError):raise AssertionError('GG_WASM_TEST_OUTPUT_INVALID') from None
        self.assertEqual(result.returncode,0 if output.get('verified') is True else 1)
        return output

    def test_valid_sdk_certificates_account_witness_and_execution_replay(self):
        output=self.verify()
        self.assertTrue(output['verified'])
        self.assertTrue(output['account_proof_verified'])
        self.assertTrue(output['transaction_inclusion_verified'])
        self.assertTrue(output['execution_status_verified'])
        self.assertEqual((output['state_height'],output['certificate_height']),(1,2))
        self.assertGreater(output['wasm_linear_memory_bytes'],0)
        self.assertEqual(output['verified_account']['balance_atomic'],self.packet['account_proof']['leaf']['balance_atomic'])

    def test_v8_wallet_registration_and_absence_survive_native_export_and_wasm(self):
        from backend import gg_consensus as native, gg_financial_dag as financial, gg_protocol_recipients as recipients
        from backend.gg_protocol_node import OwnedProtocolNode
        bundle=_WALLET_V8_FIXTURE
        anchor=bundle['trust']
        binary=native._installed_binary(self.installer.TARGET)
        stamp=native._validate_binary_at(self.installer.TARGET,binary)
        with tempfile.TemporaryDirectory(prefix='gg-wallet-v8-proof-') as directory,ArtifactBudget(Path(directory)) as budget:
            for label,exists in (('registered',True),('absent',False)):
                with self.subTest(label=label):
                    address=bundle['addresses'][label]
                    packet=bundle['packets'][label]
                    core={key:value for key,value in packet.items() if key not in ('financial_account','expected_financial_account')}
                    node=SimpleNamespace(anchor=anchor,node_key='fixture',binary=binary,_stamp=stamp,
                        _node=object(),_lock=threading.RLock(),process_ready=lambda:True,
                        certified_state=lambda:core,_account_witness=mock.Mock(return_value=packet))
                    node.selected_verification=lambda kind,address:OwnedProtocolNode.selected_verification(node,kind,address)
                    controller=SimpleNamespace(node=node,_node=lambda:node,_cancel=threading.Event(),
                        snapshot=lambda:{'node_ready':True,'connection_state':'CONNECTED'})
                    output=budget.path/(label+'.json')
                    with mock.patch.object(recipients.time,'time_ns',return_value=recipients.certificate_time_ns(core)), \
                            mock.patch.object(financial,'verify_account',wraps=financial.verify_account) as verifier:
                        result=recipients.check(controller,'0x'+address,proof_path=str(output))
                    self.assertEqual(result['exists'],exists)
                    self.assertTrue(result['registration_protocol_active'])
                    self.assertFalse(result['payment_authorized'])
                    node._account_witness.assert_called_once_with(core,address)
                    verifier.assert_called_once_with(packet,anchor,address,binary=binary,stamp=stamp)
                    exported=output.read_text(encoding='utf-8')
                    trust={**anchor,'expected_financial_account':address}
                    wasm=self.verify(raw=exported,trust=trust)
                    self.assertTrue(wasm['verified'])
                    account=wasm['verified_account']
                    self.assertEqual((account['address'],account['exists']),(address,exists))
                    if exists:
                        self.assertEqual((account['balance_atomic'],account['nonce']),('0','1'))
                    else:
                        self.assertNotIn('balance_atomic',account)
                        self.assertNotIn('nonce',account)
                    wrong={**anchor,'expected_financial_account':bundle['addresses']['absent' if exists else 'registered']}
                    self.assertEqual(self.verify(raw=exported,trust=wrong)['error'],'GG_PROOF_PIN_MISMATCH')
            budget.check_budget()

    def test_rejects_changed_balance_header_and_merkle_path(self):
        for change in ('balance','header','path'):
            with self.subTest(change=change):
                packet=copy.deepcopy(self.packet)
                if change=='balance':packet['state']['accounts'][0]['balance_atomic']='0'
                if change=='header':packet['signed_header']['header']['height']='9'
                if change=='path':packet['account_proof']['path'][0]['hash']='0'*64
                self.assertFalse(self.verify(packet)['verified'])

    def test_rejects_packet_choosing_its_own_genesis_and_validators(self):
        packet=copy.deepcopy(_FOREIGN_FIXTURE)
        # This really is a valid independently signed four-validator chain.
        # The SDK accepts it when that different genesis is explicitly trusted.
        own={'genesis':packet['genesis'],'genesis_hash':packet['genesis_hash']}
        self.assertTrue(self.verify(packet,trust=own)['verified'])
        result=self.verify(packet)
        self.assertFalse(result['verified'])
        self.assertEqual(result['error'],'GG_PROOF_PIN_MISMATCH')

    def test_old_page_pin_rejects_a_new_session_anchor(self):
        trust=copy.deepcopy(self.trust)
        trust['genesis']['chain_id']='ggnet:'+'c'*24
        trust['genesis_hash']=hashlib.sha256(pack(trust['genesis'])).hexdigest()
        result=self.verify(trust=trust)
        self.assertFalse(result['verified'])
        self.assertEqual(result['error'],'GG_PROOF_PIN_MISMATCH')

    def test_rejects_oversize_duplicate_keys_and_excess_depth_before_wasm(self):
        for raw in (' '*262145, '{"genesis":{},"genesis":{}}', '['*14+'0'+']'*14):
            with self.subTest(case='oversize' if len(raw)>262144 else 'encoding'):
                self.assertFalse(self.verify(raw=raw)['verified'])

    def test_worker_deadline_is_three_seconds_and_always_terminates(self):
        browser=(web.ASSETS/'viewer.js').read_text()
        harness=(SOURCE/'light/node_verify.cjs').read_text()
        self.assertIn('3000)',browser)
        self.assertIn('worker.terminate()',browser)
        self.assertIn('3000)',harness)
        # Execute the real deadline/termination path with a deliberately stalled
        # test worker. No production asset or verifier binary is changed.
        with tempfile.TemporaryDirectory(prefix='gg-wasm-deadline-') as directory:
            scratch=Path(directory)
            shutil.copyfile(SOURCE/'light/node_verify.cjs',scratch/'node_verify.cjs')
            (scratch/'node_worker.cjs').write_text('setInterval(() => {}, 1000);',encoding='utf-8')
            started=time.monotonic()
            result=subprocess.run([self.node,str(scratch/'node_verify.cjs'),'unused','unused'],input=pack({'packet':'{}','trust':{}}),
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,creationflags=FLAGS)
            elapsed=time.monotonic()-started
        self.assertEqual(json.loads(result.stdout)['error'],'GG_PROOF_TIMEOUT')
        self.assertGreaterEqual(elapsed,2.8)
        self.assertLess(elapsed,4.5)


class LoopbackViewerTests(PublicFixture):
    def tearDown(self):
        web.stop()

    def request(self,url,path,method='GET',headers=None):
        parts=urlsplit(url);connection=http.client.HTTPConnection(parts.hostname,parts.port,timeout=3)
        try:
            connection.request(method,path,headers=headers or {})
            response=connection.getresponse();body=response.read(40*1024*1024)
            return response.status,dict(response.getheaders()),body
        finally:connection.close()

    def test_server_pins_public_trust_and_serves_only_allowlisted_resources(self):
        opened=web.start(self.trust)
        self.assertEqual(opened['state'],'RUNNING')
        self.assertTrue(opened['url'].startswith('http://127.0.0.1:'))
        status,headers,body=self.request(opened['url'],'/trust.json')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['genesis_hash'],self.trust['genesis_hash'])
        self.assertIn("'wasm-unsafe-eval'",headers['Content-Security-Policy'])
        self.assertNotIn("'unsafe-inline'",headers['Content-Security-Policy'])
        for path in ('/../AGENTS.md','/%2e%2e/AGENTS.md','/light-manifest.json','/build-manifest.json','/config','/index.html?file=AGENTS.md'):
            with self.subTest(path=path):self.assertEqual(self.request(opened['url'],path)[0],404)
        self.assertEqual(self.request(opened['url'],'/trust.json','POST')[0],405)
        self.assertEqual(self.request(opened['url'],'/trust.json',headers={'Host':'evil.invalid'})[0],403)
        self.assertEqual(self.request(opened['url'],'/trust.json',headers={'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.request(opened['url'],'/verifier.wasm','HEAD')[0],200)

    def test_prefilled_packet_is_bound_to_one_listener_and_the_exact_session_pin(self):
        self.assertEqual(self.request(web.start(self.trust)['url'],'/proof.json')[0],404)
        with self.assertRaisesRegex(ValueError,'PROOF_PIN_MISMATCH'):
            web.start(self.trust,packet={**self.packet,'genesis_hash':'d'*64})
        opened=web.start(self.trust,packet=self.packet)
        pin=json.loads(self.request(opened['url'],'/trust.json')[2])
        self.assertIs(pin['proof_available'],True)
        status,headers,body=self.request(opened['url'],'/proof.json')
        self.assertEqual(status,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(json.loads(body),self.packet)

    def test_new_open_uses_new_listener_and_old_trust_copy_stays_unchanged(self):
        first=web.start(self.trust);old=json.loads(self.request(first['url'],'/trust.json')[2])
        changed=copy.deepcopy(self.trust)
        changed['genesis']['chain_id']='ggnet:'+'d'*24
        if 'membership' in changed['genesis']:
            changed['genesis']['membership']['chain_id']=changed['genesis']['chain_id']
        changed['genesis_hash']=hashlib.sha256(pack(changed['genesis'])).hexdigest()
        second=web.start(changed)
        self.assertNotEqual(first['url'],second['url'])
        self.assertEqual(old['genesis_hash'],self.trust['genesis_hash'])
        self.assertEqual(json.loads(self.request(second['url'],'/trust.json')[2])['genesis_hash'],changed['genesis_hash'])
        stopped=web.stop();self.assertEqual(stopped['state'],'STOPPED')

    def test_rejects_weak_or_modified_session_trust(self):
        for changed in ({}, {'genesis':self.trust['genesis'],'genesis_hash':'0'*64}, {'genesis':{},'genesis_hash':''}):
            with self.subTest(case='invalid'):
                with self.assertRaises(ValueError):web.start(changed)
        self.assertEqual(web.snapshot()['state'],'STOPPED')

    def test_four_connection_cap_rejects_fifth_without_creating_a_worker(self):
        opened=web.start(self.trust);parts=urlsplit(opened['url']);sockets=[]
        try:
            for _ in range(4):
                current=socket.create_connection((parts.hostname,parts.port),timeout=2)
                current.sendall(b'GET / HTTP/1.0\r\n');sockets.append(current)
            deadline=time.monotonic()+1
            while web._server.slots._value and time.monotonic()<deadline:time.sleep(.01)
            extra=socket.create_connection((parts.hostname,parts.port),timeout=2)
            try:self.assertIn(b'503',extra.recv(128))
            finally:extra.close()
        finally:
            for current in sockets:current.close()


if __name__=='__main__':unittest.main()
