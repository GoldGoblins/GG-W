"""Public fixtures for the proposed payment gate; no native actor or signing."""
from __future__ import annotations
import ast
from contextlib import ExitStack, contextmanager
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
import sqlite3
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
PROJECT = Path(os.environ.get('GG_PAYMENT_TEST_SOURCE_ROOT', Path(__file__).resolve().parents[1]))
CANDIDATE = Path(os.environ.get('GG_PAYMENT_TEST_CANDIDATE', PROJECT))

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
control = load(CANDIDATE / 'backend/gg_local_testnet.py', 'gg_proposed_payment_control')
from backend import local_node_observation as observation
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_protocol_integrated_profiles import public_protocol_pin

def extracted(path, name):
    node = next((item for item in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))) if isinstance(item, ast.FunctionDef) and item.name == name))
    node.decorator_list = []
    namespace = {'json': json, 'copy': __import__('copy'), 'os': os, 'time': time, 'hashlib': hashlib, 'deepcopy': deepcopy}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), 'exec'), namespace)
    return namespace[name]

class PaymentProposalTests(unittest.TestCase):

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-payment-public-', dir=os.environ.get('GG_PAYMENT_PROPOSAL_SCRATCH')))
        self.fixture_budget = self.stack.enter_context(ArtifactBudget(Path(self.temp)))
        self.root = self.fixture_budget.path / 'owned'
        self.stack.enter_context(patch.object(control, 'ROOT', self.root))
        control._root(create=True)
        self.pin = public_protocol_pin()
        self.genesis = self.pin['genesis_hash']
        (self.root/'public').mkdir()
        control.atomic_json(self.root/'public/pin.json', self.pin)
        self.node_key = 'b' * 64
        self.sender = '0x' + 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        self.recipient = '0x' + '3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c'
        self.manifest = dict(schema='gg.local-testnet.topology.v1', environment='TESTNET', genesis_hash=self.genesis, chain_id='fixture-only', nodes=[{'account': 'LocalGov' + chr(65 + i)} for i in range(4)])
        control.atomic_json(self.root / 'topology.json', self.manifest)
        control.atomic_json(self.root / 'control-generation.json', {'schema': 'gg.local-testnet.generation.v1', 'generation': 7})
        self.topology = hashlib.sha256(pack(self.manifest)).hexdigest()
        self.owner = {'pid': os.getpid(), 'created': time.time()-1, 'instance': 'fixture-owned-instance'}
        control.atomic_json(self.root / 'owner.json', self.owner)
        self.account = dict(index=1, label='Node B', profile='LocalGovB', sender=self.sender, node_key=self.node_key, publisher_name=f'cli-{os.getpid()}-0123456789abcdef.json', nonce='4', balance_atomic='12345678901234567890', certificate_height=86, producer_slots=[0], available=True, fresh=True)
        self.state = dict(schema=control.SCHEMA, state='RUNNING', helper_alive=True, live=True, stale=False, environment='TESTNET', host='127.0.0.1', genesis_hash=self.genesis, observed_at=time.time(), client_payments=dict(schema=control.PAYMENT_CAP_SCHEMA, genesis_hash=self.genesis, topology_hash=self.topology, cached_sdk_accounts=True, accounts=[self.account]), client_session={'requests': []})
        self.selected = dict(node_ready=True, node_key=self.node_key, genesis_hash=self.genesis, observation=dict(stale=False, historical=False, owned_testnet=True, source_handle='source-fixture', publisher_pid=self.owner['pid'], publisher_started_at=self.owner['created'], publisher_name=self.account['publisher_name'], reader_handle='reader-fixture', selection_revision=3), protocol_network={'local_testnet': {'topology_hash': self.topology, 'genesis_hash': self.genesis, 'node_index': 1}})
        self.stack.enter_context(patch.object(control, 'status', side_effect=lambda *_, **__: deepcopy(self.state)))
        def current_owner(root):
            self.assertEqual(Path(root), self.root)
            return deepcopy(self.owner)
        self.live = self.stack.enter_context(patch.object(control, 'live_owner', autospec=True, side_effect=current_owner))
        def matches_source(source, *, genesis_hash, topology_hash):
            selected=self.selected;stamp=selected['observation'];marker=selected['protocol_network']['local_testnet']
            expected={name:stamp[name] for name in ('source_handle','reader_handle','selection_revision',
                'publisher_pid','publisher_started_at','publisher_name')}
            expected.update(node_index=marker['node_index'],node_key=selected['node_key'])
            return (source==expected and stamp.get('owned_testnet') is True and stamp.get('historical') is not True
                and selected['genesis_hash']==genesis_hash==marker['genesis_hash'] and marker['topology_hash']==topology_hash)
        self.stack.enter_context(patch.object(observation, 'source_reader', return_value=SimpleNamespace(
            view=lambda: {'parallel_dag': deepcopy(self.selected)},matches_owned_testnet_source=matches_source)))
        import backend, sys
        self.stack.enter_context(patch.dict(sys.modules, {'backend.gg_local_testnet': control}))
        self.stack.enter_context(patch.object(backend, 'gg_local_testnet', control, create=True))

    def values(self):
        return dict(index=1, producer_slot=0, recipient=self.recipient, amount_atomic='1')

    def draft(self):
        return control.new_payment(self.values())

    def test_none_producer_uses_owned_readonly_sql_and_distinguishes_selected_B4_A26_legacy_C0(self):
        producer_key = 'fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025'
        anchor = {'genesis_hash': self.genesis}
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript('CREATE TABLE protocol_cores(identifier TEXT,producer TEXT,sequence INTEGER,core BLOB);CREATE INDEX protocol_active ON protocol_cores(producer,sequence) WHERE core IS NOT NULL;')
        identifier = 'e' * 64
        db.execute('INSERT INTO protocol_cores VALUES(?,?,?,?)', (identifier, producer_key, 4, b'public retained fixture'))
        owner = SimpleNamespace(_lock=threading.RLock(), _db=db, _failed=False, _closed=False, _schema_version=7, _meta={'protocol_producer': {'schema': 'gg.protocol.own-producer.v2', 'anchor': anchor, 'fault': '', 'broadcast': {identifier: 'ATTEMPTED'}}}, descriptor=lambda: {'public_keys': [self.sender[2:], producer_key]})
        account = SimpleNamespace(_body={'next_nonce': '4'}, public_address=lambda: self.sender[2:], anchor=lambda: anchor)
        record = dict(producer_key=producer_key, local_signer_ready=True, certified_sequence='4', last_block=identifier, identity_basis='SIGNED_REGISTRATION_AND_SDK_CERTIFIED_RECORD')
        view = dict(node_ready=True, connection_state='CONNECTED', certified_time_ns=str(time.time_ns()), certificate_time_ns=str(time.time_ns()), own_financial_accounts=[dict(profile='LocalGovB', address=self.sender[2:], exists=True, state='BOUND', nonce='4', balance_atomic='12345678901234567890', certificate_height=86, verification_scope='SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY')], producers=[record])
        runtime = SimpleNamespace(owner=owner, producer=None, accounts={'LocalGovB': account}, node=SimpleNamespace(anchor=anchor, node_key=self.node_key), dispatch=Mock(side_effect=AssertionError('No producer-open or SDK for UI read')))
        engine = SimpleNamespace(_manifest=self.manifest, _state='RUNNING', _cancel=threading.Event(), runtimes=[None, runtime, None, None], _views=[{}, view, {}, {}], _sampled=[0, time.monotonic(), 0, 0], _publishers=[None, SimpleNamespace(name=self.account['publisher_name']), None, None], _probe_gate=threading.Lock())
        before = db.iterdump()
        before = '\n'.join(before)
        self.assertTrue(control.payment_capability_slice(engine)['accounts'][0]['available'])
        view['certificate_time_ns']=str(time.time_ns()-60*10**9)
        self.assertFalse(control.payment_capability_slice(engine)['accounts'][0]['available'])
        del view['certificate_time_ns']
        self.assertFalse(control.payment_capability_slice(engine)['accounts'][0]['available'])
        view.update(certificate_time_ns=str(time.time_ns()),certified_time_ns=str(time.time_ns()-60*10**9))
        self.assertTrue(control.payment_capability_slice(engine)['accounts'][0]['available'])
        runtime.dispatch.assert_not_called()
        self.assertIsNone(runtime.producer)
        self.assertEqual(before, '\n'.join(db.iterdump()), 'UI read changed protected rows')
        db.execute('UPDATE protocol_cores SET sequence=26')
        record.update(certified_sequence='25', last_block='f' * 64)
        self.assertFalse(control.payment_capability_slice(engine)['accounts'][0]['available'])
        owner._meta['protocol_producer']['broadcast'][identifier] = 'LEGACY_UNKNOWN'
        db.execute('UPDATE protocol_cores SET sequence=0')
        record.update(certified_sequence='0', last_block=None)
        self.assertFalse(control.payment_capability_slice(engine)['accounts'][0]['available'])
        owner._schema_version = 3
        owner._meta = {}
        self.assertTrue(control.payment_capability_slice(engine)['accounts'][0]['available'])
        self.assertIsNone(runtime.producer)
        runtime.dispatch.assert_not_called()

    def host(self):
        callbacks = []
        runtime = SimpleNamespace(snapshot=lambda: json.dumps(dict(self.state, payment_ui=control.payment_view())), refresh=lambda: None, submit=lambda name, callback: callbacks.append(callback) or '{}')
        runtime.try_submit=lambda name,callback:(True,runtime.submit(name,callback))
        host = SimpleNamespace(_local_testnet_ui=runtime, localTestnetUpdated=SimpleNamespace(emit=lambda *_: None))
        names = ('_local_testnet_ui_runtime', 'localTestnetStatus', 'localTestnetRequest', 'clear_local_testnet_approval_pending', '_local_testnet_bound_manual_review', '_local_testnet_review_context', '_local_testnet_review_failure', 'localTestnetPaymentStatus', 'localTestnetRecipientCheck', 'localTestnetPaymentRequest', 'localTestnetPaymentReset', 'localTestnetPaymentResolve', 'resume_local_testnet_operation', '_resume_local_testnet_payment', '_resume_local_testnet_payment_resolution', '_dispatch_local_testnet_payment', '_dispatch_local_testnet_payment_resolution', 'localTestnetPaymentReview', 'localTestnetPaymentConfirm', 'localTestnetPaymentCancelReview', 'localTestnetPaymentCheckReceipt')
        for name in names:
            setattr(host, name, extracted(CANDIDATE / 'backend/chat_surface_host.py', name).__get__(host))
        return (host, callbacks)

    def test_recipient_lookup_admits_only_current_exact_rows_and_canonical_arguments(self):
        self.account['available'] = False
        self.state['client_payments']['accounts'] = [deepcopy(self.account)]
        view = control.payment_view()
        self.assertTrue(view['source_current'])
        self.assertFalse(view['available'])
        with patch.object(control, 'client_recipient_check', return_value={}) as query:
            host, callbacks = self.host()
            result = json.loads(host.localTestnetRecipientCheck(json.dumps(dict(index=1, recipient=self.recipient))))
            self.assertTrue(result['recipient_check_admitted'])
            self.assertIsNone(result['recipient_check'])
            self.assertEqual(len(callbacks), 1)
            query.assert_not_called()
            callbacks[0]()
            query.assert_called_once_with(1, self.recipient, expected_generation=7)
            for index, recipient in [(True,self.recipient),(1.0,self.recipient),('1',self.recipient),
                    (-1,self.recipient),(4,self.recipient),(1,self.recipient.upper()),
                    (1,self.recipient[2:]),(1,self.recipient+' '),(1,7)]:
                with self.subTest(index=index, recipient=recipient):
                    host, callbacks = self.host()
                    result = json.loads(host.localTestnetRecipientCheck(json.dumps(dict(index=index,recipient=recipient))))
                    self.assertFalse(result['recipient_check_admitted'])
                    self.assertEqual(callbacks, [])
            invalid_views = [dict(view, source_current=False), dict(view, accounts=[]),
                dict(view, accounts=[self.account,self.account]),
                dict(view, accounts=[dict(self.account,index=True)]),
                dict(view, accounts=[dict(self.account,sender='not-an-address')])]
            for changed in invalid_views:
                with self.subTest(view=changed), patch.object(control, 'payment_view', return_value=changed):
                    host, callbacks = self.host()
                    result = json.loads(host.localTestnetRecipientCheck(json.dumps(dict(index=1,recipient=self.recipient))))
                    self.assertFalse(result['recipient_check_admitted'])
                    self.assertEqual(callbacks, [])
            self.assertEqual(query.call_count, 1)

    def test_recipient_lookup_pending_and_rejected_admission_never_assert_membership(self):
        host, callbacks = self.host()
        for operation, expected in [(dict(name='recipient_check',state='running'),True),
                (dict(name='recipient_check',state='done'),False),
                (dict(name='other',state='running'),False), ({},False)]:
            self.state['ui_operation'] = operation
            result = json.loads(host.localTestnetPaymentStatus())
            self.assertEqual(result['recipient_query_pending'], expected)
            self.assertNotIn('recipient_check_admitted', result)
            self.assertIsNone(result['recipient_check'])
        raw = json.dumps(dict(index=1,recipient=self.recipient))
        host._local_testnet_ui.try_submit = lambda *_: (False, '{}')
        self.assertFalse(json.loads(host.localTestnetRecipientCheck(raw))['recipient_check_admitted'])
        self.assertEqual(callbacks, [])
        with patch.object(host._local_testnet_ui, 'try_submit', side_effect=RuntimeError('fixture admission failure')):
            self.assertFalse(json.loads(host.localTestnetRecipientCheck(raw))['recipient_check_admitted'])
        def admit(name, callback):
            if self.state.get('ui_operation',{}).get('state') == 'running':
                return False, '{}'
            callbacks.append(callback)
            self.state['ui_operation'] = dict(name=name,state='running')
            return True, '{}'
        host._local_testnet_ui.try_submit = admit
        first = json.loads(host.localTestnetRecipientCheck(raw))
        second = json.loads(host.localTestnetRecipientCheck(raw))
        self.assertTrue(first['recipient_check_admitted'])
        self.assertTrue(first['recipient_query_pending'])
        self.assertFalse(second['recipient_check_admitted'])
        self.assertTrue(second['recipient_query_pending'])
        self.assertIsNone(first['recipient_check'])
        self.assertIsNone(second['recipient_check'])
        self.assertEqual(len(callbacks), 1)

    def test_manual_review_requires_separate_exact_confirmation_and_double_click_sends_once(self):
        host, callbacks = self.host()
        host._local_testnet_approval_handler = Mock(side_effect=AssertionError('No chat gate for manual form'))
        review = json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        self.assertEqual(review['phase'], 'REVIEW')
        self.assertTrue(review['can_confirm'])
        self.assertEqual(review['draft']['max_fee_atomic'], control.payment_fee_quote(host._local_testnet_payment))
        self.assertNotIn('max_fee_atomic', host._local_testnet_payment)
        self.assertEqual(callbacks, [])
        host.localTestnetPaymentConfirm('wrong-review')
        self.assertEqual(callbacks, [])
        host.localTestnetPaymentReview(json.dumps(dict(self.values(), amount_atomic='2')))
        self.assertEqual(host._local_testnet_payment['amount_atomic'], '1')
        with patch.object(control, 'client_payment', return_value={'payment_admission':'ADMITTED'}) as send:
            host.localTestnetPaymentConfirm(review['review_key'])
            host.localTestnetPaymentConfirm(review['review_key'])
            self.assertEqual(len(callbacks), 1)
            send.assert_not_called()
            self.assertFalse(control._payment_ui_record()['dispatched'])
            callbacks[0]()
            send.assert_called_once_with(host._local_testnet_payment)
        host._local_testnet_approval_handler.assert_not_called()

    def test_manual_confirmation_stays_stable_through_readiness_gaps_and_is_consumed_once(self):
        host,callbacks=self.host()
        review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        self.assertEqual(review['phase'],'REVIEW');self.assertTrue(review['can_confirm'])
        fee=review['draft']['max_fee_atomic'];key=review['review_key']
        self.account.update(available=False,fresh=False)
        self.state.update(live=False,state='WAITING_FOR_QUORUM')
        self.selected['node_ready']=False;self.selected['observation']['stale']=True
        with patch.object(control,'validate_payment',side_effect=AssertionError('No financial-readiness polling for confirmation')), \
                patch.object(control,'payment_fee_quote',wraps=control.payment_fee_quote) as quote, \
                patch.object(control,'client_payment',return_value={'payment_admission':'ADMITTED'}) as send:
            for _ in range(2):
                status=json.loads(host.localTestnetPaymentStatus())
                self.assertEqual(status['phase'],'REVIEW');self.assertTrue(status['can_confirm'])
                self.assertEqual(status['draft']['max_fee_atomic'],fee)
            quote.assert_not_called()
            first=json.loads(host.localTestnetPaymentConfirm(key))
            self.assertEqual(first['phase'],'DISPATCH_PENDING');self.assertFalse(first['can_confirm'])
            self.assertTrue(host._local_testnet_manual_review_binding['consumed'])
            host.localTestnetPaymentConfirm(key)
            self.assertEqual(len(callbacks),1);send.assert_not_called()
            callbacks[0]()
            send.assert_called_once_with(host._local_testnet_payment)
            self.assertEqual(quote.call_count,1)
            host.localTestnetPaymentConfirm(key)
            self.assertEqual(len(callbacks),1);self.assertEqual(send.call_count,1)

    def test_manual_review_binding_and_source_drift_never_dispatch(self):
        for kind in ('review key','nonce','amount','slot','source selection','helper generation','fee'):
            with self.subTest(kind=kind):
                self.account.update(available=True,fresh=True);self.state.update(live=True,state='RUNNING')
                host,callbacks=self.host()
                review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
                self.assertEqual(review['phase'],'REVIEW')
                key=review['review_key'];draft=host._local_testnet_payment
                original=deepcopy(draft);selection=self.selected['observation']['selection_revision']
                generation=control.generation()
                if kind=='review key':host._local_testnet_payment_review_key='0'*32
                elif kind=='nonce':draft['nonce']='5'
                elif kind=='amount':draft['amount_atomic']='2'
                elif kind=='slot':draft['producer_slot']=1
                elif kind=='source selection':self.selected['observation']['selection_revision']+=1
                elif kind=='helper generation':control.atomic_json(self.root/'control-generation.json',{'schema':'gg.local-testnet.generation.v1','generation':8})
                with patch.object(control,'client_payment') as send:
                    if kind=='fee':
                        with patch.object(control,'payment_fee_quote',return_value=str(int(review['draft']['max_fee_atomic'])+1)):
                            host.localTestnetPaymentConfirm(key)
                            self.assertEqual(len(callbacks),1)
                            with self.assertRaises(ValueError):callbacks[0]()
                    else:
                        self.assertFalse(json.loads(host.localTestnetPaymentStatus())['can_confirm'])
                        host.localTestnetPaymentConfirm(key)
                        for callback in callbacks:
                            with self.assertRaises(ValueError):callback()
                    send.assert_not_called()
                self.selected['observation']['selection_revision']=selection
                control.atomic_json(self.root/'control-generation.json',{'schema':'gg.local-testnet.generation.v1','generation':generation})
                # The fixture owns this one unsigned review; keep its exact
                # original record for normal cancellation, never replay it.
                host._local_testnet_payment=original
                record=control._payment_ui_record()
                self.assertFalse(record['dispatched'])
                control.close_payment_ui(original,require_unsent=True)

    def test_terminal_pre_sign_failure_closes_only_ui_and_never_reopens_admission(self):
        draft=self.draft();control.reserve_payment_ui(draft);control.mark_payment_ui_dispatched(draft)
        payload={'payment':draft};payload_hash=hashlib.sha256(pack(payload)).hexdigest()
        db=control.connect(self.root)
        try:
            db.execute('INSERT INTO commands(id,action,payload,state,created,result) VALUES(?,?,?,?,?,?)',
                ('fixture-command','CLIENT_PAYMENT',json.dumps(payload),'DONE',time.time(),json.dumps({'error':'GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED'})))
            db.execute('INSERT INTO payment_admissions VALUES(?,?,?)',(draft['request_name'],'fixture-command',payload_hash))
            before=tuple(db.execute('SELECT * FROM payment_admissions'))
            self.assertTrue(control.payment_terminal_pre_sign_failure(draft))
            directory=self.root/'client-session';directory.mkdir(exist_ok=True)
            for prefix in ('request-','intent-'):
                journal=directory/(prefix+draft['request_name']+'.json')
                journal.write_text('{}',encoding='utf-8')
                self.assertFalse(control.payment_terminal_pre_sign_failure(draft))
                with self.assertRaises(ValueError):control.close_failed_payment_ui(draft)
                journal.unlink()
            db.execute("UPDATE commands SET state='RUNNING'")
            self.assertFalse(control.payment_terminal_pre_sign_failure(draft))
            db.execute("UPDATE commands SET state='DONE'")
            host,callbacks=self.host()
            status=json.loads(host.localTestnetPaymentStatus())
            self.assertEqual(status['phase'],'PRE_SIGN_FAILED');self.assertTrue(status['can_new'])
            self.assertIsNone(status['receipt']);self.assertFalse(status['can_confirm'])
            reset=json.loads(host.localTestnetPaymentReset())
            self.assertIsNone(control._payment_ui_record()['active'])
            self.assertIn(draft['request_name'],control._payment_ui_record()['closed'])
            self.assertEqual(tuple(db.execute('SELECT * FROM payment_admissions')),before)
            self.assertEqual(control.client_payment(draft)['payment_admission'],'ALREADY_ADMITTED')
            self.assertEqual(db.execute('SELECT count(*) FROM commands').fetchone()[0],1)
            self.assertEqual(callbacks,[]);self.assertIsNone(reset['draft'])
        finally:db.close()

    def test_failed_payment_command_preserves_cluster_liveness_and_retains_terminal_error(self):
        tree=ast.parse((CANDIDATE/'backend/gg_local_testnet_process.py').read_text(encoding='utf-8'))
        handlers=[node for node in ast.walk(tree) if isinstance(node,ast.ExceptHandler)
            and any(isinstance(item,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='command_error'
                for target in item.targets) for item in node.body)]
        self.assertEqual(len(handlers),1)
        for action in ('CLIENT_PAYMENT','CLIENT_PAYMENT_RESOLVE','PREPARE','PROBE'):
            updates=[];stop=threading.Event()
            namespace=dict(active={'action':action,'id':'public-command'},failure=None,phase='RUNNING',
                safe_error=lambda error:str(error),exception_location=lambda error:{'stage':'public-fixture'},
                db=SimpleNamespace(execute=lambda sql,parameters:updates.append((sql,parameters))),
                stop=stop,json=json,fixture_error=ValueError('GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED'))
            statement=ast.Try(body=[ast.Raise(exc=ast.Name(id='fixture_error',ctx=ast.Load()),cause=None)],
                handlers=[deepcopy(handlers[0])],orelse=[],finalbody=[])
            with self.subTest(action=action):
                exec(compile(ast.fix_missing_locations(ast.Module(body=[statement],type_ignores=[])),
                    '<actual command failure handler>','exec'),namespace)
                self.assertEqual(len(updates),1)
                result=json.loads(updates[0][1][0])
                self.assertEqual(result['error'],'GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED')
                self.assertIn("state='DONE'",updates[0][0])
                if action.startswith('CLIENT_PAYMENT'):
                    self.assertIsNone(namespace['failure']);self.assertEqual(namespace['phase'],'')
                    self.assertFalse(stop.is_set())
                else:
                    self.assertEqual(namespace['failure'],result['error']);self.assertEqual(namespace['phase'],'ERROR')
                    self.assertEqual(stop.is_set(),action=='PREPARE')

    def test_worker_readiness_is_typed_only_after_owned_identity_and_nonce_checks(self):
        draft=self.draft();nonce=['4']
        account=SimpleNamespace(public_address=lambda:self.sender[2:],anchor=lambda:deepcopy(self.pin),
            snapshot=lambda:{'next_signing_nonce':nonce[0]})
        runtime=SimpleNamespace(node=SimpleNamespace(anchor=deepcopy(self.pin),node_key=self.node_key),
            accounts={'LocalGovB':account},owner=SimpleNamespace(descriptor=lambda:{'public_keys':[self.sender[2:],self.node_key]}))
        engine=SimpleNamespace(root=self.root,_manifest=self.manifest,_client_runtime=lambda index,require_ready=True:runtime,
            _sample=lambda index,current:None,_publishers=[None,SimpleNamespace(name=self.account['publisher_name']),None,None])
        caps=deepcopy(self.state['client_payments']);caps['accounts'][0].update(available=False,fresh=False)
        with patch.object(control,'payment_capability_slice',return_value=caps):
            self.assertEqual(control.validate_worker_payment(engine,draft,identity_only=True)['producer_slot'],0)
            with self.assertRaises(control.PaymentNotReadyError):control.validate_worker_payment(engine,draft)
            for kind in ('local nonce','cached nonce','source key','duplicate','malformed readiness',
                    'duplicate slots','bool slot','invalid slot'):
                original=deepcopy(caps);oldkey=runtime.node.node_key
                if kind=='local nonce':nonce[0]='5'
                elif kind=='cached nonce':caps['accounts'][0]['nonce']='5'
                elif kind=='source key':runtime.node.node_key='e'*64
                elif kind=='duplicate':caps['accounts']*=2
                elif kind=='malformed readiness':caps['accounts'][0]['available']=None
                elif kind=='duplicate slots':caps['accounts'][0]['producer_slots']=[0,0]
                elif kind=='bool slot':caps['accounts'][0]['producer_slots']=[False]
                else:caps['accounts'][0]['producer_slots']=[2]
                with self.subTest(kind=kind),self.assertRaises(ValueError) as caught:
                    control.validate_worker_payment(engine,draft)
                self.assertNotIsInstance(caught.exception,control.PaymentNotReadyError)
                nonce[0]='4';runtime.node.node_key=oldkey;caps.clear();caps.update(original)
            caps['accounts'][0].update(available=True,fresh=True)
            values=control.validate_worker_payment(engine,draft)
            self.assertEqual(values['index'],draft['index']);self.assertEqual(values['producer_slot'],0)
            self.assertEqual(values['recipient'],self.recipient);self.assertEqual(values['timeout_seconds'],45)
            self.assertEqual(nonce[0],draft['nonce'])

    def test_worker_missing_selected_slot_waits_unsigned_then_transfers_once_only_when_all_evidence_recovers(self):
        worker=extracted(CANDIDATE/'backend/gg_local_testnet_worker.py','client_payment')
        for change in ('recover','timeout','revoked owner keys','cached nonce','malformed slot'):
            with self.subTest(change=change):
                draft=self.draft();original=deepcopy(draft);clock=[100.0];waits=[]
                keys=[self.sender[2:],self.node_key]
                account=SimpleNamespace(public_address=lambda:self.sender[2:],anchor=lambda:deepcopy(self.pin),
                    snapshot=lambda:{'next_signing_nonce':'4'})
                runtime=SimpleNamespace(node=SimpleNamespace(anchor=deepcopy(self.pin),node_key=self.node_key,_node=object()),
                    accounts={'LocalGovB':account},owner=SimpleNamespace(descriptor=lambda:{'public_keys':list(keys)}))
                caps=deepcopy(self.state['client_payments']);payer=caps['accounts'][0]
                payer.update(available=True,fresh=True,producer_slots=[])
                result={'state':'offline-ready-fixture'}
                def transfer(**values):
                    self.assertTrue(payer['available']);self.assertTrue(payer['fresh'])
                    self.assertIn(values['producer_slot'],payer['producer_slots'])
                    self.assertEqual(values['expected_nonce'],draft['nonce'])
                    self.assertEqual(payer['nonce'],draft['nonce'])
                    self.assertEqual(values['operation_deadline'],145.0)
                    values['pre_sign_check']()
                    return result
                send=Mock(side_effect=transfer)
                def wait(seconds):
                    send.assert_not_called();self.assertTrue(0<seconds<=.1)
                    waits.append(seconds);clock[0]+=seconds
                    if change=='recover':
                        payer.update(producer_slots=[0],fresh=len(waits)!=1,available=len(waits)!=2)
                    elif change=='revoked owner keys':keys[:]=keys[:1]
                    elif change=='cached nonce':payer['nonce']='5'
                    elif change=='malformed slot':payer['producer_slots']=[False]
                engine=SimpleNamespace(root=self.root,_manifest=self.manifest,
                    _client_runtime=lambda index,require_ready=True:runtime,_sample=lambda *_:None,
                    _publishers=[None,SimpleNamespace(name=self.account['publisher_name']),None,None],
                    _check=lambda:None,_cancel=SimpleNamespace(wait=wait),client_transfer=send,
                    _remember_payment_resolution=Mock())
                with patch.object(control,'payment_capability_slice',return_value=caps), \
                        patch.object(time,'monotonic',side_effect=lambda:clock[0]):
                    if change=='recover':
                        self.assertIs(worker(engine,draft),result)
                        send.assert_called_once();self.assertEqual(len(waits),3)
                        engine._remember_payment_resolution.assert_called_once_with(draft,result)
                    else:
                        with self.assertRaises(ValueError) as failed:worker(engine,draft)
                        self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
                        send.assert_not_called();engine._remember_payment_resolution.assert_not_called()
                        if change=='timeout':
                            self.assertEqual(str(failed.exception),'GG_LOCAL_TESTNET_PAYMENT_READINESS_TIMEOUT')
                            self.assertLessEqual(clock[0],108.0)
                        else:self.assertEqual(len(waits),1)
                self.assertEqual(draft,original)

    def test_payment_error_location_reports_only_same_source_immediate_caller_without_values(self):
        process_path=CANDIDATE/'backend/gg_local_testnet_process.py'
        location=extracted(process_path,'exception_location')
        location.__globals__.update(Path=Path,traceback=__import__('traceback'),__file__=str(process_path))
        draft=self.draft();draft['timeout_seconds']=44
        try:control.validate_worker_payment(None,draft)
        except ValueError as error:actual=location(error)
        self.assertEqual(set(actual),{'type','function','file','line'})
        self.assertEqual(actual['function'],'validate_worker_payment')
        self.assertEqual(actual['file'],'gg_local_testnet.py')
        source=(CANDIDATE/'backend/gg_local_testnet.py').read_text(encoding='utf-8').splitlines()
        self.assertEqual(source[actual['line']-1].strip(),'_payment_error()')
        sentinel='OFFLINE_PRIVATE_VALUE_DO_NOT_INCLUDE'
        cases=[(CANDIDATE/'backend/gg_local_testnet.py','codec_failure'),
            (self.root/'foreign'/'gg_local_testnet.py','_payment_error')]
        for filename,name in cases:
            namespace={'sentinel':sentinel}
            exec(compile(f'def {name}():\n hidden=sentinel\n raise ValueError(sentinel)\n'
                f'def caller():\n {name}()\n',str(filename),'exec'),namespace)
            with self.subTest(final_function=name):
                try:namespace['caller']()
                except ValueError as error:diagnostic=location(error)
                self.assertEqual(diagnostic['function'],name)
                encoded=json.dumps(diagnostic)
                self.assertNotIn(sentinel,encoded);self.assertNotIn(str(self.root),encoded)
                self.assertNotIn('hidden',encoded);self.assertNotIn('ValueError(sentinel)',encoded)
        try:control._payment_error()
        except ValueError as error:direct=location(error)
        self.assertEqual(direct['function'],'_payment_error','A caller outside the source file must not be substituted')

    def test_qml_known_unavailable_payer_enters_unsigned_preparing_without_weakening_source_or_recipient(self):
        from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl, Signal, Slot
        from PySide6.QtWidgets import QApplication
        from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression
        from PySide6.QtQuick import QQuickWindow
        self.stack.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM':'offscreen', 'QT_QUICK_BACKEND':'software', 'QML_DISABLE_DISK_CACHE':'1',
            'GG_DESKTOP_STATE_ROOT':str(Path(self.temp)/'qml-state'),
            'GG_DESKTOP_DATA_ROOT':str(Path(self.temp)/'qml-data')}))
        global _payment_qml_app
        _payment_qml_app = QApplication.instance() or QApplication([])
        _payment_qml_app.setQuitOnLastWindowClosed(False)
        self.account['available']=False
        self.account['producer_slots']=[0,1]
        now=time.time()
        self.state['recipient_check']=dict(index=1,address=self.recipient,state='EXISTS',exists=True,
            verified_at=now,expires_at=now+15,genesis_hash=self.genesis,generation=7,
            owner_instance=self.owner['instance'])
        host,callbacks=self.host()
        review_calls=[]
        class Adapter(QObject):
            localTestnetUpdated=Signal(str)
            @Slot(result=str)
            def localTestnetPaymentStatus(self):return host.localTestnetPaymentStatus()
            @Slot(str,result=str)
            def localTestnetPaymentReview(self,raw):
                review_calls.append(raw)
                return host.localTestnetPaymentReview(raw)
        adapter=Adapter();engine=QQmlEngine()
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(CANDIDATE/'qml/components/LocalTestnetPaymentPopup.qml')))
        popup=component.createWithInitialProperties({'surfaceHost':adapter})
        self.assertIsNotNone(popup,[error.toString() for error in component.errors()])
        window=QQuickWindow()
        window.resize(900,700)
        popup.setParentItem(window.contentItem())
        window.show()
        def evaluate(source):
            expression=QQmlExpression(engine.rootContext(),popup,source)
            value,_=expression.evaluate()
            self.assertFalse(expression.hasError(),expression.error().toString())
            return value
        try:
            recipient=popup.findChild(QObject,'testPaymentRecipient')
            submit=popup.findChild(QObject,'testPaymentSubmit')
            popup.setProperty('visible',True)
            recipient.setProperty('text',self.recipient)
            current=json.loads(host.localTestnetPaymentStatus())
            self.assertTrue(current['available'])  # This means current source, not payer readiness.
            self.assertFalse(current['accounts'][0]['available'])
            for change in ('source missing','historical','unknown payer','different payer','duplicate payer','absent recipient','expired recipient','different recipient'):
                value=deepcopy(current)
                if change=='source missing':value['available']=False
                elif change=='historical':value['historical']=True
                elif change=='unknown payer':value['accounts'][0].pop('available')
                elif change=='different payer':value['accounts'][0]['sender']='0x'+'e'*64
                elif change=='duplicate payer':value['accounts']*=2
                elif change=='absent recipient':value['recipient_check'].update(state='ABSENT',exists=False)
                elif change=='expired recipient':value['recipient_check']['expires_at']=now-1
                else:value['recipient_check']['address']='0x'+'f'*64
                with self.subTest(change=change):
                    evaluate('applyStatus('+json.dumps(value)+')')
                    self.assertFalse(popup.property('formValid'))
                    self.assertFalse(submit.property('enabled'))
            evaluate('applyStatus('+json.dumps(current)+')')
            self.assertTrue(popup.property('formValid'));self.assertTrue(submit.property('enabled'))
            producer=popup.findChild(QObject,'testPaymentProducer')
            evaluate('selectProducerIntent(1)')
            self.assertEqual(producer.property('currentValue'),1)
            enabled_changes=[]
            submit.enabledChanged.connect(lambda:enabled_changes.append(submit.property('enabled')))
            for frame in range(4):
                value=deepcopy(current)
                value['accounts'][0].update(nonce=str(5+frame),certificate_height=87+frame,available=frame%2==0)
                evaluate('applyStatus('+json.dumps(value)+')')
                self.assertEqual(producer.property('currentValue'),1)
                self.assertEqual(popup.property('intendedProducerSlot'),1)
                self.assertTrue(popup.property('formValid'));self.assertTrue(submit.property('enabled'))
            self.assertNotIn(False,enabled_changes,'Healthy source refresh disabled the chosen unsigned form')
            missing=deepcopy(current);missing['accounts'][0]['producer_slots']=[0]
            evaluate('applyStatus('+json.dumps(missing)+')')
            self.assertFalse(popup.property('formValid'));self.assertEqual(producer.property('currentIndex'),-1)
            self.assertEqual(popup.property('intendedProducerSlot'),1)
            evaluate('applyStatus('+json.dumps(dict(current,available=False,historical=True,accounts=[]))+')')
            self.assertFalse(popup.property('formValid'))
            self.assertEqual(popup.property('intendedAccountSender'),self.sender)
            evaluate('applyStatus('+json.dumps(current)+')')
            self.assertTrue(popup.property('formValid'));self.assertEqual(producer.property('currentValue'),1)
            popup.setProperty('nowSeconds',now+16)
            evaluate('applyStatus('+json.dumps(current)+')')
            self.assertFalse(popup.property('formValid'),'Identical presentation status renewed an expired recipient proof')
            popup.setProperty('nowSeconds',now)
            self.assertTrue(popup.property('formValid'))
            with patch.object(control,'reserve_payment_ui',wraps=control.reserve_payment_ui) as reserve, \
                    patch.object(control,'client_payment') as send:
                evaluate('requestPayment()')
                self.assertEqual(len(review_calls),1,dict(visible=popup.property('visible'),form_valid=popup.property('formValid')))
                self.assertEqual(popup.property('phase'),'REVIEW_PREPARING',
                    getattr(host,'_local_testnet_payment_diagnostic',None))
                self.assertIsNone(getattr(host,'_local_testnet_payment',None))
                reserve.assert_not_called();send.assert_not_called();self.assertEqual(callbacks,[])
                self.account['available']=True
                evaluate('continueReview()')
                self.assertEqual(popup.property('phase'),'REVIEW')
                self.assertEqual(reserve.call_count,1);send.assert_not_called();self.assertEqual(callbacks,[])
                self.assertEqual(host._local_testnet_payment['recipient'],self.recipient)
                self.assertEqual(host._local_testnet_payment['amount_atomic'],'1')
                self.assertEqual(host._local_testnet_payment['producer_slot'],1)
                self.assertIsNone(host._local_testnet_payment_preparing)
        finally:
            popup.setProperty('visible',False)
            popup.setProperty('surfaceHost',None)
            popup.deleteLater()
            window.close()
            window.deleteLater()
            component.deleteLater()
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)

    def test_unsigned_manual_preparing_preserves_exact_intent_and_reserves_once_after_recovery(self):
        self.account['available']=False
        values=self.values();raw=json.dumps(values)
        with patch.object(control.uuid,'uuid4',side_effect=AssertionError('No payment UUID while unavailable')) as identifier:
            with self.assertRaises(control.PaymentNotReadyError) as captured:control.new_payment(values)
            context=captured.exception.context
            self.assertEqual(str(captured.exception),'GG_LOCAL_TESTNET_PAYMENT_NOT_READY')
            self.assertEqual(set(context),{'root','genesis_hash','topology_hash','generation','owner_instance','index','profile','sender'})
            for changed in (dict(values,index=True),dict(values,index=4),dict(values,producer_slot=2),
                    dict(values,recipient=self.sender)):
                with self.assertRaises(ValueError) as hard:control.new_payment(changed)
                self.assertNotIsInstance(hard.exception,control.PaymentNotReadyError)
            with self.assertRaises(control.PaymentNotReadyError) as missing_slot:
                control.new_payment(dict(values,producer_slot=1))
            self.assertEqual(missing_slot.exception.context,context)
            identifier.assert_not_called()
        clock=[100.0]
        host,callbacks=self.host();host._local_testnet_approval_handler=Mock()
        with patch.object(time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(control,'new_payment',wraps=control.new_payment) as preview, \
                patch.object(control,'reserve_payment_ui') as reserve, \
                patch.object(control,'close_payment_ui') as close, patch.object(control,'client_payment') as send:
            first=json.loads(host.localTestnetPaymentReview(raw));preparation=host._local_testnet_payment_preparing
            self.assertEqual(first['phase'],'REVIEW_PREPARING');self.assertIsNone(first['draft'])
            self.assertFalse(first['can_confirm']);self.assertIsNone(first['diagnostic'])
            self.assertEqual(preparation['context'],context);self.assertEqual(preparation['values'],values)
            deadline=preparation['deadline'];key=first['review_key'];self.assertTrue(key)
            host.localTestnetPaymentReview(json.dumps(dict(values,amount_atomic='2')))
            host.localTestnetPaymentReview(json.dumps(dict(values,index=True)))
            host.localTestnetPaymentRequest(raw);host.localTestnetPaymentReset()
            host.localTestnetPaymentConfirm('wrong');host.localTestnetPaymentConfirm(key)
            self.assertIs(host._local_testnet_payment_preparing,preparation)
            self.assertEqual(preview.call_count,1);reserve.assert_not_called();close.assert_not_called()
            host._local_testnet_approval_handler.assert_not_called();self.assertEqual(callbacks,[])
            with patch.object(control,'payment_view',return_value={'available':False,'source_current':False,'accounts':[]}):
                clock[0]=101
                held=json.loads(host.localTestnetPaymentReview(raw))
                self.assertEqual(held['phase'],'REVIEW_PREPARING')
                self.assertEqual(preview.call_count,1);reserve.assert_not_called()
                self.assertEqual(preparation['deadline'],deadline)
            self.account['available']=True;clock[0]=101.5
            def reserve_once(draft):
                self.assertIsNone(host._local_testnet_payment_preparing)
                self.assertEqual(host._local_testnet_review_context(draft),context)
            reserve.side_effect=reserve_once
            recovered=json.loads(host.localTestnetPaymentReview(raw))
            self.assertEqual(recovered['phase'],'REVIEW');self.assertEqual(recovered['review_key'],key)
            self.assertIsNone(host._local_testnet_payment_preparing)
            self.assertEqual(preview.call_count,2);reserve.assert_called_once()
            self.assertEqual(callbacks,[]);send.assert_not_called()
            self.assertFalse((self.root/'payment-capture-error.json').exists())

    def test_empty_selected_source_prepares_unsigned_then_reserves_once_after_full_recovery(self):
        from backend.gg_financial_account import AccountProfile
        original_view=control.payment_view
        now=time.time();self.owner['created']=now-90
        self.selected['observation']['publisher_started_at']=self.owner['created']
        self.state.update(state='DEGRADED',live=False,stale=True,observed_at=now-30)
        self.account['producer_slots']=[]
        self.assertFalse(original_view()['available'])
        recovered=[False]
        def selected_view(snapshot=None):
            return original_view(snapshot) if recovered[0] else dict(available=False,source_current=False,accounts=[])
        values=self.values();raw=json.dumps(values);host,callbacks=self.host();clock=[100.0]
        host._local_testnet_approval_handler=Mock()
        forbidden_uuid=Mock(side_effect=AssertionError('No payment UUID during identity-only wait'))
        with patch.object(time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(control,'payment_view',side_effect=selected_view), \
                patch.object(control,'new_payment',wraps=control.new_payment) as preview, \
                patch.object(control,'reserve_payment_ui',wraps=control.reserve_payment_ui) as reserve, \
                patch.object(AccountProfile,'sign',side_effect=AssertionError('No financial signature')) as sign, \
                patch.object(control,'client_payment',return_value={'payment_admission':'ADMITTED'}) as send:
            # Replace only the core module reference: the host's independent
            # ephemeral review-key UUID remains allowed during unsigned HOLD.
            with patch.object(control,'uuid',SimpleNamespace(uuid4=forbidden_uuid)):
                first=json.loads(host.localTestnetPaymentReview(raw))
                preparation=host._local_testnet_payment_preparing
                self.assertEqual(first['phase'],'REVIEW_PREPARING')
                self.assertIsNone(first['draft']);self.assertFalse(first['can_confirm'])
                self.assertIsNone(first['diagnostic']);self.assertEqual(preparation['values'],values)
                self.assertEqual(preparation['deadline'],108.0)
                self.assertEqual(preparation['attempts'],1)
                self.assertEqual(set(preparation['context']),{'root','genesis_hash','topology_hash','generation',
                    'owner_instance','index','profile','sender'})
                self.assertEqual(preparation['context']['profile'],'LocalGovB')
                held=json.loads(host.localTestnetPaymentReview(raw))
                self.assertEqual(held['phase'],'REVIEW_PREPARING')
                self.assertIs(host._local_testnet_payment_preparing,preparation)
                host.localTestnetPaymentConfirm(first['review_key'])
                self.assertEqual(preview.call_count,1)
                forbidden_uuid.assert_not_called();reserve.assert_not_called();send.assert_not_called();sign.assert_not_called()
                self.assertEqual(callbacks,[]);self.assertFalse((self.root/'payment-ui.json').exists())
            self.state.update(state='RUNNING',live=True,stale=False,observed_at=time.time())
            self.account['producer_slots']=[0]
            recovered[0]=True;clock[0]=101.0
            review=json.loads(host.localTestnetPaymentReview(raw))
            self.assertEqual(review['phase'],'REVIEW');self.assertTrue(review['can_confirm'])
            self.assertEqual(review['review_key'],first['review_key'])
            self.assertIsNone(host._local_testnet_payment_preparing)
            self.assertEqual(preview.call_count,2);reserve.assert_called_once()
            self.assertEqual(set(host._local_testnet_payment),control.PAYMENT_FIELDS)
            self.assertFalse(control._payment_ui_record()['dispatched'])
            host.localTestnetPaymentReview(raw);reserve.assert_called_once()
            self.assertEqual(callbacks,[]);send.assert_not_called()
            host.localTestnetPaymentConfirm('wrong-key');self.assertEqual(callbacks,[])
            host.localTestnetPaymentConfirm(review['review_key'])
            host.localTestnetPaymentConfirm(review['review_key'])
            self.assertEqual(len(callbacks),1);send.assert_not_called()
            callbacks[0]();send.assert_called_once_with(host._local_testnet_payment)
            sign.assert_not_called()
            host._local_testnet_approval_handler.assert_not_called()

    def test_empty_selected_source_hint_has_identity_only_and_no_financial_authority(self):
        with self.assertRaises(TypeError):control.live_owner()
        fresh_draft=self.draft()
        now=time.time();self.owner['created']=now-90
        self.state.update(state='DEGRADED',live=False,stale=True,observed_at=now-30)
        self.account.update(available=False,fresh=False,nonce='NOT_FINANCIAL_STATE',balance_atomic='NOT_A_BALANCE')
        with patch.object(control,'payment_view',return_value=dict(available=False,source_current=False,accounts=[])), \
                patch.object(control,'uuid',SimpleNamespace(uuid4=Mock(side_effect=AssertionError('No payment UUID')))), \
                patch.object(control,'connect',side_effect=AssertionError('No database')) as database, \
                patch.object(control,'command',side_effect=AssertionError('No command')) as command, \
                patch.object(control,'atomic_json',side_effect=AssertionError('No write')) as write:
            for slots,selected in (([],0),([1],0),([0,1],1)):
                with self.subTest(slots=slots,selected=selected):
                    self.account['producer_slots']=slots;before=deepcopy((self.state,self.owner))
                    with self.assertRaises(control.PaymentNotReadyError) as waiting:
                        control.new_payment(dict(self.values(),producer_slot=selected))
                    context=waiting.exception.context
                    self.assertEqual(context,dict(root=str(self.root),genesis_hash=self.genesis,topology_hash=self.topology,
                        generation=7,owner_instance=self.owner['instance'],index=1,profile='LocalGovB',sender=self.sender))
                    self.assertTrue({'nonce','balance_atomic','source','max_fee_atomic'}.isdisjoint(context))
                    for operation in (control._payment_shape,control.validate_payment,control.reserve_payment_ui,control.client_payment):
                        with self.assertRaises(ValueError):operation(context)
                    with self.assertRaises(ValueError):control.validate_payment(fresh_draft)
                    self.assertEqual((self.state,self.owner),before)
            database.assert_not_called();command.assert_not_called();write.assert_not_called()
        self.assertFalse(control.payment_view()['available'])
        self.assertTrue(self.live.call_args_list)
        self.assertTrue(all(call.args == (self.root,) for call in self.live.call_args_list))

    def test_empty_selected_source_hint_rejects_unproven_current_identity(self):
        from backend import platform_files
        original_read=control.read_json
        baseline=deepcopy((self.state,self.owner))
        cases=('duplicate','future','status before owner','nonfinite owner','nonfinite observed','no owner','owner changes','generation changes','root changes',
            'topology','caps genesis','state genesis','manifest profile','profile','raw sender','uppercase sender','invalid sender',
            'missing slots','null slots','tuple slots','too many slots','duplicate slots','bool slot','invalid slot','self',
            'bool index','uncached caps','wrong schema','dead','STOPPING','ERROR','bad live','bad stale','workspace','unowned root')
        with patch.object(control,'payment_view',return_value=dict(available=False,source_current=False,accounts=[])):
            for case in cases:
                with self.subTest(case=case), ExitStack() as changed:
                    self.state,self.owner=deepcopy(baseline)
                    now=time.time();self.owner['created']=now-1;self.state['observed_at']=now
                    caps=self.state['client_payments'];payer=caps['accounts'][0];values=self.values()
                    if case=='duplicate':caps['accounts'].append(deepcopy(payer))
                    elif case=='future':self.state['observed_at']=now+1
                    elif case=='status before owner':self.owner['created']=now+1
                    elif case=='nonfinite owner':self.owner['created']=float('nan')
                    elif case=='nonfinite observed':self.state['observed_at']=float('inf')
                    elif case=='no owner':changed.enter_context(patch.object(control,'live_owner',side_effect=lambda root:None))
                    elif case=='owner changes':changed.enter_context(patch.object(control,'live_owner',side_effect=[deepcopy(self.owner),dict(self.owner,instance='changed')]))
                    elif case=='generation changes':changed.enter_context(patch.object(control,'generation',side_effect=[7,8]))
                    elif case=='root changes':
                        defaults=iter((self.root,self.root/'foreign'))
                        def changing_root(value=None,**kwargs):
                            return Path(value) if value is not None else next(defaults)
                        changed.enter_context(patch.object(control,'_root',side_effect=changing_root))
                    elif case=='topology':caps['topology_hash']='0'*64
                    elif case=='caps genesis':caps['genesis_hash']='0'*64
                    elif case=='state genesis':self.state['genesis_hash']='0'*64
                    elif case=='manifest profile':
                        manifest=deepcopy(self.manifest);manifest['nodes'][1]['account']='Other'
                        caps['topology_hash']=hashlib.sha256(pack(manifest)).hexdigest()
                        def read_manifest(path,*args):
                            return deepcopy(manifest) if Path(path).name=='topology.json' else original_read(path,*args)
                        changed.enter_context(patch.object(control,'read_json',side_effect=read_manifest))
                    elif case=='profile':payer['profile']='Other'
                    elif case=='raw sender':payer['sender']=self.sender[2:]
                    elif case=='uppercase sender':payer['sender']=self.sender.upper()
                    elif case=='invalid sender':payer['sender']='0x'+'g'*64
                    elif case=='missing slots':del payer['producer_slots']
                    elif case=='null slots':payer['producer_slots']=None
                    elif case=='tuple slots':payer['producer_slots']=(0,)
                    elif case=='too many slots':payer['producer_slots']=[0,1,0]
                    elif case=='duplicate slots':payer['producer_slots']=[0,0]
                    elif case=='bool slot':payer['producer_slots']=[False]
                    elif case=='invalid slot':payer['producer_slots']=[2]
                    elif case=='self':values['recipient']=self.sender
                    elif case=='bool index':payer['index']=True
                    elif case=='uncached caps':caps['cached_sdk_accounts']=False
                    elif case=='wrong schema':self.state['schema']='wrong'
                    elif case=='dead':self.state['helper_alive']=False
                    elif case in ('STOPPING','ERROR'):self.state['state']=case
                    elif case=='bad live':self.state['live']=0
                    elif case=='bad stale':self.state['stale']=1
                    elif case=='workspace':
                        def read_workspace(path,*args):
                            return {'schema':'wrong'} if Path(path).name=='workspace.json' else original_read(path,*args)
                        changed.enter_context(patch.object(control,'read_json',side_effect=read_workspace))
                    else:changed.enter_context(patch.object(platform_files,'owned_by_current_user',return_value=False))
                    with patch.object(control,'uuid',SimpleNamespace(uuid4=Mock(side_effect=AssertionError('No payment UUID')))), \
                            patch.object(control,'atomic_json',side_effect=AssertionError('No write')) as write:
                        with self.assertRaises(ValueError) as failed:control.new_payment(values)
                        self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
                        write.assert_not_called()

    def test_missing_selected_slot_waits_only_for_exact_hint_context_and_never_supplies_freshness(self):
        from backend.gg_financial_account import AccountProfile
        fresh_draft=self.draft()
        self.account.update(producer_slots=[],available=False)
        view=control.payment_view();self.assertTrue(view['source_current'])
        context={**{name:view[name] for name in ('root','genesis_hash','topology_hash','generation','owner_instance')},
            **{name:self.account[name] for name in ('index','profile','sender')}}
        forbidden_uuid=Mock(side_effect=AssertionError('No payment UUID for missing selected slot'))
        with patch.object(control,'uuid',SimpleNamespace(uuid4=forbidden_uuid)), \
                patch.object(control,'reserve_payment_ui') as reserve, \
                patch.object(AccountProfile,'sign',side_effect=AssertionError('No signature')) as sign, \
                patch.object(control,'client_payment') as send:
            for slots in ([],[1]):
                for available in (False,True):
                    with self.subTest(slots=slots,available=available):
                        self.account.update(producer_slots=slots,available=available)
                        with self.assertRaises(control.PaymentNotReadyError) as waiting:
                            control.new_payment(self.values())
                        self.assertEqual(waiting.exception.context,context)
                        self.assertTrue({'nonce','balance_atomic','source','max_fee_atomic'}.isdisjoint(waiting.exception.context))
                        with self.assertRaises(ValueError):control.validate_payment(fresh_draft)
            self.account.update(producer_slots=[],available=False)
            valid_hint=control._payment_identity_hint(1,0,self.recipient)
            self.assertEqual(valid_hint,context)
            for label,slots in (('missing',None),('null',None),('duplicate',[0,0]),('bool',[False]),('range',[2])):
                changed=deepcopy(view)
                if label=='missing':del changed['accounts'][0]['producer_slots']
                else:changed['accounts'][0]['producer_slots']=slots
                with self.subTest(original_slots=label), patch.object(control,'payment_view',return_value=changed), \
                        patch.object(control,'_payment_identity_hint',return_value=deepcopy(valid_hint)) as later_hint:
                    with self.assertRaises(ValueError) as failed:control.new_payment(self.values())
                    self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
                    later_hint.assert_not_called()
                    forbidden_uuid.assert_not_called();reserve.assert_not_called();sign.assert_not_called();send.assert_not_called()
            for field,value in (('root',str(self.root/'foreign')),('genesis_hash','0'*64),
                    ('topology_hash','0'*64),('generation',8),('owner_instance','foreign'),
                    ('profile','Other'),('sender',self.recipient),('source_current',False)):
                changed=deepcopy(view)
                if field in ('profile','sender'):changed['accounts'][0][field]=value
                else:changed[field]=value
                with self.subTest(drift=field), patch.object(control,'payment_view',return_value=changed):
                    with self.assertRaises(ValueError) as failed:control.new_payment(self.values())
                    self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
            with patch.object(control,'_payment_identity_hint',side_effect=AssertionError('Self recipient must fail before hint')) as hint:
                with self.assertRaises(ValueError) as failed:
                    control.new_payment(dict(self.values(),recipient=self.sender))
                self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError);hint.assert_not_called()
            self.account.update(producer_slots=[0],available=True,fresh=False)
            self.assertFalse(control.payment_view()['source_current'])
            with self.assertRaises(ValueError):control.validate_payment(fresh_draft)
            forbidden_uuid.assert_not_called();reserve.assert_not_called();sign.assert_not_called();send.assert_not_called()
        self.assertFalse((self.root/'payment-ui.json').exists())

    def test_identity_hint_fallback_never_reclassifies_duplicates_or_invalid_arguments(self):
        duplicate=dict(available=False,source_current=False,accounts=[deepcopy(self.account),deepcopy(self.account)])
        empty=dict(available=False,source_current=False,accounts=[])
        invalid=[dict(self.values(),index=True),dict(self.values(),index=4),dict(self.values(),producer_slot=True),
            dict(self.values(),producer_slot=2),dict(self.values(),amount_atomic='0'),dict(self.values(),extra=True)]
        with patch.object(control,'_payment_identity_hint',side_effect=AssertionError('No fallback')) as hint, \
                patch.object(control,'uuid',SimpleNamespace(uuid4=Mock(side_effect=AssertionError('No payment UUID')))):
            with patch.object(control,'payment_view',return_value=duplicate):
                with self.assertRaises(ValueError) as failed:control.new_payment(self.values())
                self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
            with patch.object(control,'payment_view',return_value=empty):
                for values in invalid:
                    with self.subTest(values=values), self.assertRaises(ValueError) as failed:control.new_payment(values)
                    self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
            hint.assert_not_called()

    def test_unsigned_manual_preparing_cancels_expires_and_rejects_context_drift_without_effects(self):
        valid_draft=self.draft();values=self.values();raw=json.dumps(values);clock=[100.0]
        def begin():
            self.account['available']=False
            host,callbacks=self.host()
            result=json.loads(host.localTestnetPaymentReview(raw))
            self.assertEqual(result['phase'],'REVIEW_PREPARING')
            return host,callbacks,result['review_key']
        with patch.object(time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(control,'reserve_payment_ui') as reserve, \
                patch.object(control,'close_payment_ui') as close, patch.object(control,'client_payment') as send:
            host,callbacks,key=begin()
            host.localTestnetPaymentCancelReview('wrong');self.assertIsNotNone(host._local_testnet_payment_preparing)
            cancelled=json.loads(host.localTestnetPaymentCancelReview(key))
            self.assertEqual(cancelled['phase'],'');self.assertIsNone(host._local_testnet_payment_preparing)
            self.assertEqual(host._local_testnet_payment_review_key,'');close.assert_not_called()
            host,callbacks,key=begin();clock[0]=109
            with patch.object(control,'new_payment',side_effect=AssertionError('Expired retry restarted')):
                expired=json.loads(host.localTestnetPaymentReview(raw))
            self.assertEqual(expired['phase'],'');self.assertIsNone(host._local_testnet_payment_preparing)
            self.assertEqual(expired['diagnostic']['stage'],'payment.preview')
            clock[0]=100
            host,callbacks,key=begin()
            for _ in range(15):host.localTestnetPaymentReview(raw)
            self.assertIsNone(host._local_testnet_payment_preparing,'Attempt budget did not terminate')
            for drift in ('generation','owner','account','typed','draft','late_preview',
                    'generation_after_preview','owner_after_preview','cancel_after_preview'):
                with self.subTest(drift=drift), ExitStack() as changed:
                    host,callbacks,key=begin();context=deepcopy(host._local_testnet_payment_preparing['context'])
                    if drift=='generation':changed.enter_context(patch.object(control,'generation',return_value=8))
                    elif drift=='owner':changed.enter_context(patch.object(control,'live_owner',return_value=dict(self.owner,instance='other')))
                    elif drift=='account':
                        view=control.payment_view();view['accounts']=[dict(self.account,sender='0x'+'e'*64)]
                        changed.enter_context(patch.object(control,'payment_view',return_value=view))
                    elif drift=='typed':changed.enter_context(patch.object(control,'new_payment',side_effect=control.PaymentNotReadyError(dict(context,profile='Other'))))
                    elif drift=='draft':changed.enter_context(patch.object(control,'new_payment',return_value=dict(valid_draft,profile='Other')))
                    else:
                        def completed_preview(_):
                            if drift=='late_preview':clock[0]+=9
                            elif drift=='generation_after_preview':changed.enter_context(patch.object(control,'generation',return_value=8))
                            elif drift=='owner_after_preview':changed.enter_context(patch.object(control,'live_owner',return_value=dict(self.owner,instance='later')))
                            else:host.localTestnetPaymentCancelReview(key)
                            return deepcopy(valid_draft)
                        changed.enter_context(patch.object(control,'new_payment',side_effect=completed_preview))
                    result=json.loads(host.localTestnetPaymentReview(raw))
                    self.assertEqual(result['phase'],'');self.assertIsNone(host._local_testnet_payment_preparing)
                    reserve.assert_not_called();self.assertEqual(callbacks,[])
            host,callbacks,key=begin();self.account['available']=True
            reserve.side_effect=RuntimeError('fixture reservation failure')
            failed=json.loads(host.localTestnetPaymentReview(raw))
            self.assertEqual(failed['diagnostic']['stage'],'payment.reserve')
            self.assertIsNone(host._local_testnet_payment_preparing)
            for _ in range(3):host.localTestnetPaymentStatus();host.localTestnetPaymentConfirm(key)
            self.assertEqual(reserve.call_count,1);self.assertEqual(callbacks,[]);send.assert_not_called()

    def test_manual_review_capture_diagnostic_is_safe_correlated_and_preserves_active_guard(self):
        secret='password=fixture-private-password token=fixture-private-token https://private.invalid/secret'
        values=self.values()
        expected=hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()
        draft=self.draft()
        path=self.root/'payment-capture-error.json'
        def check(diagnostic,stage,digest,before,after):
            self.assertEqual(set(diagnostic),{'stage','error_type','locations','origin','created_at','form_sha256'})
            self.assertEqual(diagnostic['stage'],stage)
            self.assertEqual(diagnostic['origin'],'MANUAL_REVIEW')
            self.assertEqual(diagnostic['form_sha256'],digest)
            self.assertLessEqual(before,diagnostic['created_at'])
            self.assertLessEqual(diagnostic['created_at'],after)
            self.assertLessEqual(len(diagnostic['locations']),6)
            for location in diagnostic['locations']:
                self.assertEqual(set(location),{'file','function','line'})
                self.assertNotIn('/',location['file']);self.assertNotIn('\\',location['file'])
            encoded=json.dumps(diagnostic)
            for private in (secret,'fixture-private-password','fixture-private-token','private.invalid',values['recipient']):
                self.assertNotIn(private,encoded)
        for failure in ('preview','reserve','storage'):
            with self.subTest(failure=failure), ExitStack() as faults:
                host,callbacks=self.host();host._local_testnet_payment_diagnostic={'prior':'stale'}
                def preview(_):
                    self.assertIsNone(host._local_testnet_payment_diagnostic)
                    if failure!='reserve':raise ValueError(secret)
                    return draft
                new=faults.enter_context(patch.object(control,'new_payment',side_effect=preview))
                reserve=faults.enter_context(patch.object(control,'reserve_payment_ui',side_effect=RuntimeError(secret)))
                effect=faults.enter_context(patch.object(control,'client_payment'))
                previous=path.read_bytes() if path.exists() else None
                if failure=='storage':faults.enter_context(patch.object(control,'atomic_json',side_effect=OSError(secret)))
                before=time.time();result=json.loads(host.localTestnetPaymentReview(json.dumps(values)));after=time.time()
                check(result['diagnostic'],'payment.reserve' if failure=='reserve' else 'payment.preview',expected,before,after)
                self.assertEqual(result['diagnostic']['error_type'],'RuntimeError' if failure=='reserve' else 'ValueError')
                self.assertEqual(callbacks,[]);effect.assert_not_called()
                new.assert_called_once_with(values)
                self.assertEqual(reserve.call_count,1 if failure=='reserve' else 0)
                self.assertEqual(result['phase'],'')
                self.assertIsNone(getattr(host,'_local_testnet_payment',None))
                if failure=='storage':self.assertEqual(path.read_bytes(),previous)
                else:
                    record=json.loads(path.read_text(encoding='utf-8'))
                    self.assertEqual(set(record),{'schema','diagnostic'})
                    self.assertEqual(record['schema'],'gg.local-testnet.capture-error.v1')
                    self.assertEqual(record['diagnostic'],result['diagnostic'])
        for raw,stage in [('{','payment.parse'),
                (json.dumps(dict(values,token=secret)),'payment.preview'),
                (json.dumps(dict(values,amount_atomic=secret)),'payment.preview'),
                (json.dumps(dict(values,index=True)),'payment.preview')]:
            host,callbacks=self.host()
            with patch.object(control,'new_payment',side_effect=ValueError(secret)), patch.object(control,'reserve_payment_ui') as reserve:
                before=time.time();result=json.loads(host.localTestnetPaymentReview(raw));after=time.time()
                check(result['diagnostic'],stage,None,before,after)
                reserve.assert_not_called();self.assertEqual(callbacks,[])
        host,callbacks=self.host();prior={'stage':'payment.reserve','retained':True}
        host._local_testnet_payment={'active':'public-fixture'}
        host._local_testnet_payment_diagnostic=prior
        host.localTestnetPaymentStatus=lambda:json.dumps({'diagnostic':host._local_testnet_payment_diagnostic})
        with patch.object(control,'new_payment') as new, patch.object(control,'reserve_payment_ui') as reserve:
            host.localTestnetPaymentReview(json.dumps(values))
            self.assertIs(host._local_testnet_payment_diagnostic,prior)
            new.assert_not_called();reserve.assert_not_called();self.assertEqual(callbacks,[])
        host,callbacks=self.host();host._local_testnet_payment_diagnostic=prior
        host.localTestnetPaymentStatus=lambda:json.dumps({'diagnostic':getattr(host,'_local_testnet_payment_diagnostic',None)})
        with patch.object(control,'new_payment',return_value=draft), patch.object(control,'reserve_payment_ui'):
            self.assertIsNone(json.loads(host.localTestnetPaymentReview(json.dumps(values)))['diagnostic'])
            self.assertEqual(callbacks,[])

    def test_fee_quote_uses_exact_public_pin_tuple_and_cannot_confirm_missing_or_changed_pin(self):
        from backend import gg_financial_protocol as protocol
        host, callbacks = self.host()
        reviewed = json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        draft = deepcopy(host._local_testnet_payment)
        expected = protocol.quote_payment(self.pin['genesis'], self.genesis,
            self.sender[2:], self.recipient[2:], '1', int(draft['nonce']))['max_fee_atomic']
        self.assertEqual(reviewed['draft']['max_fee_atomic'], expected)
        self.assertEqual(set(draft), control.PAYMENT_FIELDS)
        original = (self.root/'public/pin.json').read_bytes()
        altered=deepcopy(self.pin)
        altered['genesis']['genesis_time_unix']+=1
        for name,invalid in (('missing',None),('different hash',dict(self.pin,genesis_hash='f'*64)),
                ('changed genesis under same hash',altered)):
            with self.subTest(pin=name):
                if invalid is None:
                    (self.root/'public/pin.json').unlink()
                else:
                    control.atomic_json(self.root/'public/pin.json', invalid)
                unavailable = json.loads(host.localTestnetPaymentStatus())
                self.assertFalse(unavailable['can_confirm'])
                self.assertNotIn('max_fee_atomic', unavailable['draft'])
                host.localTestnetPaymentConfirm(reviewed['review_key'])
                self.assertEqual(callbacks, [])
                self.assertFalse(control._payment_ui_record()['dispatched'])
                (self.root/'public/pin.json').write_bytes(original)
                host._local_testnet_payment_phase = 'REVIEW'
                self.assertTrue(json.loads(host.localTestnetPaymentStatus())['can_confirm'])
        self.assertEqual(host._local_testnet_payment, draft)

    def test_manual_cancel_allows_new_review_but_old_confirmation_cannot_send_it(self):
        host, callbacks = self.host()
        old = json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        host.localTestnetPaymentCancelReview(old['review_key'])
        self.assertIsNone(control.restore_payment_ui())
        new = json.loads(host.localTestnetPaymentReview(json.dumps(dict(self.values(), amount_atomic='2'))))
        self.assertNotEqual(new['review_key'], old['review_key'])
        host.localTestnetPaymentConfirm(old['review_key'])
        self.assertEqual(callbacks, [])
        self.assertEqual(json.loads(host.localTestnetPaymentStatus())['phase'], 'REVIEW')

    def test_rejected_ui_callback_cannot_consume_durable_payment_marker(self):
        host,callbacks=self.host()
        review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        host._local_testnet_ui.try_submit=lambda *_:(False,'{}')
        host.localTestnetPaymentConfirm(review['review_key'])
        self.assertEqual(callbacks,[])
        self.assertFalse(control._payment_ui_record()['dispatched'])
        self.assertEqual(json.loads(host.localTestnetPaymentStatus())['phase'],'REJECTED')
        host.localTestnetPaymentReset()
        self.assertIsNone(control.restore_payment_ui())

    def test_helper_busy_rejects_unsigned_payment_without_automatic_retry(self):
        host,callbacks=self.host()
        review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        db=control.connect(self.root)
        try:db.execute("INSERT INTO commands VALUES('busy','CLIENT_RECIPIENT_CHECK','{}','RUNNING',1,'{}')")
        finally:db.close()
        host.localTestnetPaymentConfirm(review['review_key']);self.assertEqual(len(callbacks),1)
        callbacks[0]()
        self.assertFalse(control._payment_ui_record()['dispatched'])
        self.assertEqual(json.loads(host.localTestnetPaymentStatus())['phase'],'REJECTED')
        for _ in range(3):host.localTestnetPaymentStatus();host.localTestnetPaymentConfirm(review['review_key'])
        self.assertEqual(len(callbacks),1)
        db=control.connect(self.root)
        try:self.assertEqual(db.execute("SELECT count(*) FROM commands WHERE action='CLIENT_PAYMENT'").fetchone()[0],0)
        finally:db.close()

    def test_sqlite_admission_error_does_not_leave_an_endless_pending_phase(self):
        host,callbacks=self.host()
        review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        host.localTestnetPaymentConfirm(review['review_key'])
        with patch.object(control,'client_payment',side_effect=sqlite3.OperationalError('fixture')):
            with self.assertRaises(sqlite3.OperationalError):callbacks[0]()
        value=json.loads(host.localTestnetPaymentStatus())
        self.assertEqual(value['phase'],'REJECTED')
        self.assertTrue(value['can_new'])
        self.assertFalse(host._local_testnet_payment_attempt['pending'])

    def test_late_admission_result_cannot_overwrite_stop_or_allow_reset_of_consumed_marker(self):
        host,callbacks=self.host()
        review=json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        host.localTestnetPaymentConfirm(review['review_key'])
        entered,release=threading.Event(),threading.Event();errors=[]
        def admit(payment):
            control.mark_payment_ui_dispatched(payment)
            entered.set();release.wait(3)
            return {'payment_admission':'ADMITTED'}
        def call():
            try:callbacks[0]()
            except BaseException as error:errors.append(type(error).__name__)
        with patch.object(control,'client_payment',side_effect=admit),patch.object(control,'stop',return_value={'state':'STOPPED'}):
            thread=threading.Thread(target=call);thread.start()
            try:
                self.assertTrue(entered.wait(1))
                host.localTestnetRequest('stop')
                self.assertFalse(json.loads(host.localTestnetPaymentStatus())['can_new'])
            finally:release.set();thread.join(4)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.assertEqual(host._local_testnet_payment_phase,'CANCELLED')
        self.assertFalse(json.loads(host.localTestnetPaymentStatus())['can_new'])
        host.localTestnetPaymentReset()
        self.assertTrue(control._payment_ui_record()['dispatched'])

    def test_manual_confirmation_rechecks_nonce_source_and_helper_before_any_dispatch(self):
        for field in ('nonce', 'selection', 'owner', 'stopped'):
            with self.subTest(field=field):
                host, callbacks = self.host()
                value = json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
                before = deepcopy((self.account, self.selected, self.owner, self.state))
                if field == 'nonce': self.account['nonce'] = '5'
                elif field == 'selection': self.selected['observation']['selection_revision'] += 1
                elif field == 'owner': self.owner['instance'] = 'different-helper'
                else: self.state['helper_alive'] = False
                with patch.object(control,'client_payment') as send:
                    host.localTestnetPaymentConfirm(value['review_key'])
                    self.assertEqual(len(callbacks),1)  # Only the one confirmation was captured.
                    with self.assertRaises(ValueError):callbacks[0]()
                    send.assert_not_called()
                self.assertFalse(control._payment_ui_record()['dispatched'])
                self.account, self.selected, self.owner, self.state = before
                host.localTestnetPaymentReset()

    def test_manual_confirmation_is_not_restored_or_reused_by_chat_continuation(self):
        host, callbacks = self.host()
        review = json.loads(host.localTestnetPaymentReview(json.dumps(self.values())))
        draft = deepcopy(host._local_testnet_payment)
        with self.assertRaises(ValueError):
            host.resume_local_testnet_operation('client_payment', payment=draft)
        cold, cold_callbacks = self.host()
        cold.localTestnetPaymentConfirm(review['review_key'])
        self.assertEqual(callbacks + cold_callbacks, [])
        self.assertEqual(json.loads(cold.localTestnetPaymentStatus())['phase'], 'RESTORED_READ_ONLY')

    def test_manual_receipt_check_observes_existing_request_without_chat_or_new_send(self):
        first, _ = self.host()
        first.localTestnetPaymentReview(json.dumps(self.values()))
        cold, callbacks = self.host()
        cold._local_testnet_approval_handler = Mock(side_effect=AssertionError('No chat for manual receipt check'))
        cold.localTestnetPaymentCheckReceipt()
        cold.localTestnetPaymentCheckReceipt()
        self.assertEqual(len(callbacks), 1)
        with patch.object(control, 'client_payment_resolve', return_value={}) as observe, patch.object(control, 'client_payment') as send:
            callbacks[0]()
            observe.assert_called_once()
            send.assert_not_called()
        cold._local_testnet_approval_handler.assert_not_called()

    def test_legacy_v1_readonly_resolution_does_not_require_a_fee_quote_or_change_draft(self):
        first, _ = self.host()
        first.localTestnetPaymentReview(json.dumps(self.values()))
        original = deepcopy(first._local_testnet_payment)
        (self.root/'public/pin.json').unlink()
        cold, callbacks = self.host()
        status = json.loads(cold.localTestnetPaymentStatus())
        self.assertEqual(status['phase'], 'RESTORED_READ_ONLY')
        self.assertFalse(status['can_confirm'])
        self.assertNotIn('max_fee_atomic', status['draft'])
        cold.localTestnetPaymentCheckReceipt()
        self.assertEqual(len(callbacks), 1)
        with patch.object(control, 'client_payment_resolve', return_value={}) as observe, \
                patch.object(control, 'client_payment') as send:
            callbacks[0]()
        observe.assert_called_once()
        send.assert_not_called()
        self.assertEqual(cold._local_testnet_payment, original)

    def test_cancel_review_refuses_durable_dispatched_or_existing_request(self):
        draft = self.draft()
        control.reserve_payment_ui(draft)
        control.mark_payment_ui_dispatched(draft)
        with self.assertRaises(ValueError):
            control.close_payment_ui(draft, require_unsent=True)
        self.assertEqual(control.restore_payment_ui(), draft)

    def test_capability_requires_real_owned_live_service_and_fresh_selected_source(self):
        self.assertTrue(control.payment_view()['available'])
        for name, value in (('stale', True), ('helper_alive', False), ('live', False), ('environment', 'MAINNET')):
            before = deepcopy(self.state)
            self.state[name] = value
            with self.subTest(name=name):
                self.assertFalse(control.payment_view()['available'])
            self.state = before
        for name, value in (('stale', True), ('historical', True), ('owned_testnet', False)):
            before = deepcopy(self.selected)
            self.selected['observation'][name] = value
            with self.subTest(name=name):
                self.assertFalse(control.payment_view()['available'])
            self.selected = before
        self.selected['node_key'] = 'e' * 64
        self.assertFalse(control.payment_view()['available'])
        self.selected['node_key'] = self.node_key
        self.selected['observation']['publisher_name'] = 'cli-foreign-clone.json'
        self.assertFalse(control.payment_view()['available'])
        self.selected['observation']['publisher_name'] = self.account['publisher_name']
        self.live.side_effect = lambda *_: None
        self.assertFalse(control.payment_view()['available'])

    def test_draft_is_backend_fresh_bounded_exact_and_never_accepts_user_root(self):
        first, second = (self.draft(), self.draft())
        self.assertNotEqual(first['request_name'], second['request_name'])
        self.assertEqual(first['sender'], self.sender)
        self.assertEqual(first['root'], str(self.root))
        self.assertEqual(first['index'], 1)
        self.assertEqual(first['producer_slot'], 0)
        for changes in ({'root': str(self.root)}, {'request_name': 'user-request'}, {'index': True}, {'producer_slot': 1}, {'amount_atomic': '1000001'}, {'amount_atomic': 1}, {'recipient': self.recipient[2:]}, {'recipient': self.sender}):
            with self.subTest(changes=changes), self.assertRaises((ValueError, TypeError)):
                control.new_payment(dict(self.values(), **changes))

    def test_approval_revision_binds_every_semantic_target_and_selection_generation(self):
        draft = self.draft()
        request = control.approval_request('client_payment', payment=draft)
        self.assertIn(self.sender, request['summary'])
        self.assertIn(self.recipient, request['summary'])
        for name, value in (('sender', self.recipient), ('recipient', '0x' + 'f' * 64), ('amount_atomic', '2'), ('request_name', 'pay-' + 'f' * 24), ('producer_slot', 1), ('generation', 8), ('genesis_hash', 'f' * 64), ('topology_hash', 'f' * 64), ('owner_instance', 'foreign')):
            changed = dict(draft, **{name: value})
            with self.subTest(field=name):
                try:
                    other = control.approval_request('client_payment', payment=changed)
                except ValueError:
                    continue
                self.assertNotEqual(request['context']['sha256'], other['context']['sha256'])
        self.selected['observation']['selection_revision'] += 1
        with self.assertRaises(ValueError):
            control.approval_request('client_payment', payment=draft)

    def test_double_click_never_dispatches_without_chat_and_approved_continuation_runs_once(self):
        host, callbacks = self.host()
        approvals = []
        host._local_testnet_approval_handler = lambda action, payment: approvals.append((action, payment))
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        host.localTestnetPaymentRequest(json.dumps(dict(self.values(), amount_atomic='2')))
        self.assertEqual(len(approvals), 1)
        self.assertEqual(callbacks, [])
        action, payment = approvals[0]
        with patch.object(control, 'client_payment', return_value={'pending': True,'payment_admission':'ADMITTED'}) as send:
            host.resume_local_testnet_operation(action, payment=payment)
            with self.assertRaises(ValueError):
                host.resume_local_testnet_operation(action, payment=payment)
            self.assertEqual(len(callbacks), 1)
            send.assert_not_called()
            callbacks[0]()
            send.assert_called_once_with(payment)

    def test_stop_cancels_pending_and_fences_delayed_approved_callback(self):
        host, callbacks = self.host()
        approvals = []
        host._local_testnet_approval_handler = lambda action, payment: approvals.append((action, payment))
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        host.resume_local_testnet_operation(*approvals[0])
        with patch.object(control, 'stop', return_value={'state': 'STOPPED'}), patch.object(control, 'client_payment') as send:
            host.localTestnetRequest('stop')
            callbacks[0]()
            send.assert_not_called()
        self.assertEqual(json.loads(host.localTestnetPaymentStatus())['phase'], 'CANCELLED')

    def test_timeout_stays_readonly_same_request_and_transport_is_not_applied(self):
        host, callbacks = self.host()
        approvals = []
        host._local_testnet_approval_handler = lambda action, payment: approvals.append((action, payment))
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        draft = host._local_testnet_payment
        host.resume_local_testnet_operation(*approvals[0])
        self.state['client_session']['requests'] = [dict(request_name=draft['request_name'], state='ATTEMPTED', receipt_outcome='MEMPOOL_ACCEPTED', certificate_height=86, payload={k: draft[k] for k in ('sender', 'recipient', 'amount_atomic')})]
        def uncertain(payment):
            control.mark_payment_ui_dispatched(payment)
            raise ValueError('GG_TESTNET_CLIENT_TIMEOUT')
        with patch.object(control, 'client_payment', side_effect=uncertain) as send:
            with self.assertRaises(ValueError):
                callbacks[0]()
            for _ in range(3):
                host.localTestnetPaymentStatus()
                host.localTestnetPaymentRequest(json.dumps(self.values()))
                host.localTestnetPaymentReset()
            self.assertEqual(send.call_count, 1)
        self.assertIs(host._local_testnet_payment, draft)
        value = json.loads(host.localTestnetPaymentStatus())
        self.assertEqual(value['phase'], 'RESTORED_READ_ONLY')
        self.assertIsNone(value['receipt'])

    def _accepted_receipt_host(self):
        host,callbacks=self.host()
        host._local_testnet_approval_handler=Mock()
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        draft=deepcopy(host._local_testnet_payment)
        host._local_testnet_payment_dispatched=True
        host._local_testnet_payment_phase='DISPATCHED'
        row=dict(request_name=draft['request_name'],state='APPLIED',receipt_outcome='APPLIED',
            certificate_height=86,payload={name:draft[name] for name in
                ('sender','recipient','amount_atomic','genesis_hash')},
            owner_instance=self.owner['instance'],resolution_sha256=None)
        self.state['payment_resolution']=row
        current=json.loads(host.localTestnetPaymentStatus())
        self.assertEqual(current['phase'],'APPLIED')
        self.assertEqual(current['receipt'],{'receipt_outcome':'APPLIED','certificate_height':86})
        self.assertFalse(current['historical'])
        self.assertIsNotNone(host._local_testnet_verified_payment_receipt)
        self.assertEqual(callbacks,[])
        return host,callbacks,draft,row

    def test_verified_receipt_survives_stop_bookkeeping_as_historical_without_new_authority(self):
        with patch.object(control,'client_payment') as send, \
                patch.object(control,'client_payment_resolve') as resolve:
            host,callbacks,draft,row=self._accepted_receipt_host()
            saved=deepcopy(host._local_testnet_verified_payment_receipt)
            host.clear_local_testnet_approval_pending()
            self.assertEqual(host._local_testnet_payment_phase,'APPLIED')
            self.state.update(state='STOPPED',helper_alive=False,live=False,stale=True)
            row['certificate_height']=999
            row['payload']['amount_atomic']='2'
            self.assertFalse(control.payment_view()['source_current'])
            for _ in range(2):
                value=json.loads(host.localTestnetPaymentStatus())
                self.assertEqual(value['phase'],'APPLIED')
                self.assertEqual(value['receipt'],{'receipt_outcome':'APPLIED','certificate_height':86})
                self.assertTrue(value['historical']);self.assertFalse(value['available'])
                self.assertTrue(value['can_new']);self.assertFalse(value['requires_resolution'])
                self.assertFalse(value['can_confirm']);self.assertFalse(value['can_resolve'])
            host.localTestnetPaymentConfirm('old-review-is-not-reusable')
            host.localTestnetPaymentRequest(json.dumps(self.values()))
            self.assertEqual(host._local_testnet_payment,draft)
            self.assertEqual(host._local_testnet_verified_payment_receipt,saved)
            self.assertEqual(host._local_testnet_approval_handler.call_count,1)
            self.assertEqual(callbacks,[])
            send.assert_not_called();resolve.assert_not_called()

    def test_verified_receipt_cannot_cross_restore_draft_drift_or_fresh_contradiction(self):
        host,callbacks,draft,row=self._accepted_receipt_host()
        saved=deepcopy(host._local_testnet_verified_payment_receipt)
        self.state.update(state='STOPPED',helper_alive=False,live=False,stale=True)
        self.state.pop('payment_resolution')
        cold,cold_callbacks=self.host()
        restored=json.loads(cold.localTestnetPaymentStatus())
        self.assertEqual(restored['phase'],'RESTORED_READ_ONLY')
        self.assertTrue(restored['requires_resolution']);self.assertFalse(restored['can_new'])
        self.assertIsNone(restored['receipt']);self.assertIsNone(cold._local_testnet_verified_payment_receipt)
        for change in ('draft nonce','restore error','malformed JSON','malformed receipt','fresh contradiction'):
            with self.subTest(change=change):
                host._local_testnet_payment=deepcopy(draft)
                host._local_testnet_payment_phase='APPLIED'
                host._local_testnet_payment_requires_resolution=False
                host._local_testnet_payment_restore_error=False
                host._local_testnet_verified_payment_receipt=saved
                self.state.update(state='STOPPED',helper_alive=False,live=False,stale=True)
                self.state.pop('payment_resolution',None)
                if change=='draft nonce':host._local_testnet_payment['nonce']='5'
                elif change=='restore error':host._local_testnet_payment_restore_error=True
                elif change=='malformed JSON':host._local_testnet_verified_payment_receipt=(saved[0],'{')
                elif change=='malformed receipt':
                    host._local_testnet_verified_payment_receipt=(saved[0],json.dumps(
                        {'receipt_outcome':'APPLIED','certificate_height':True}))
                else:
                    self.state.update(state='RUNNING',helper_alive=True,live=True,stale=False)
                    contradictory=deepcopy(row);contradictory['certificate_height']=True
                    self.state['payment_resolution']=contradictory
                    self.assertTrue(control.payment_view()['source_current'])
                value=json.loads(host.localTestnetPaymentStatus())
                self.assertNotEqual(value['phase'],'APPLIED');self.assertIsNone(value['receipt'])
                self.assertFalse(value['can_new']);self.assertFalse(value['can_confirm'])
                self.assertIsNone(host._local_testnet_verified_payment_receipt)
                if change=='fresh contradiction':
                    self.state.update(state='STOPPED',helper_alive=False,live=False,stale=True)
                    value=json.loads(host.localTestnetPaymentStatus())
                    self.assertNotEqual(value['phase'],'APPLIED');self.assertIsNone(value['receipt'])
        self.assertEqual(callbacks,[]);self.assertEqual(cold_callbacks,[])

    def test_verified_receipt_reset_and_new_intent_clear_only_the_completed_ui_cache(self):
        with patch.object(control,'client_payment') as send, \
                patch.object(control,'client_payment_resolve') as resolve:
            host,callbacks,draft,_=self._accepted_receipt_host()
            closed=json.loads(host.localTestnetPaymentReset())
            self.assertIsNone(host._local_testnet_payment)
            self.assertIsNone(host._local_testnet_verified_payment_receipt)
            self.assertIsNone(closed['receipt']);self.assertFalse(closed['can_confirm'])
            record=control.read_json(self.root/'payment-ui.json')
            self.assertIsNone(record['active'])
            self.assertEqual(record['closed'],[draft['request_name']])
            self.account['nonce']='5'
            next_view=json.loads(host.localTestnetPaymentRequest(json.dumps(self.values())))
            self.assertNotEqual(host._local_testnet_payment['request_name'],draft['request_name'])
            self.assertEqual(host._local_testnet_payment['nonce'],'5')
            self.assertEqual(next_view['phase'],'WAITING_APPROVAL')
            self.assertIsNone(next_view['receipt']);self.assertFalse(next_view['can_confirm'])
            self.assertIsNone(host._local_testnet_verified_payment_receipt)
            self.assertEqual(host._local_testnet_approval_handler.call_count,2)
            self.assertEqual(callbacks,[])
            send.assert_not_called();resolve.assert_not_called()

    def test_only_exact_applied_receipt_enables_explicit_new_payment(self):
        host, _ = self.host()
        host._local_testnet_approval_handler = lambda *_: None
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        draft = host._local_testnet_payment
        row = dict(request_name=draft['request_name'], state='APPLIED', receipt_outcome='APPLIED', certificate_height=86, payload={k: draft[k] for k in ('sender', 'recipient', 'amount_atomic')})
        row['payload']['genesis_hash'] = self.genesis
        row.update(owner_instance=self.owner['instance'], resolution_sha256=None)
        self.state['payment_resolution'] = row
        self.assertEqual(json.loads(host.localTestnetPaymentStatus())['phase'], 'APPLIED')
        row['payload']['amount_atomic'] = '2'
        self.assertNotEqual(json.loads(host.localTestnetPaymentStatus())['phase'], 'APPLIED')
        row['payload']['amount_atomic'] = '1'
        host.localTestnetPaymentReset()
        self.assertIsNone(host._local_testnet_payment)

    def test_cold_restore_is_same_identity_and_reject_clear_cannot_create_or_reapprove(self):
        first, _ = self.host()
        approvals = []
        first._local_testnet_approval_handler = lambda action, payment: approvals.append((action, payment))
        first.localTestnetPaymentRequest(json.dumps(self.values()))
        original = deepcopy(first._local_testnet_payment)
        cold, callbacks = self.host()
        cold._local_testnet_approval_handler = lambda *_: self.fail('No automatic approval after restore')
        value = json.loads(cold.localTestnetPaymentStatus())
        self.assertEqual(value['phase'], 'RESTORED_READ_ONLY')
        self.assertTrue(value['requires_resolution'])
        self.assertEqual(cold._local_testnet_payment, original)
        cold.clear_local_testnet_approval_pending('client_payment')
        cold.localTestnetPaymentReset()
        cold.localTestnetPaymentRequest(json.dumps(self.values()))
        self.assertEqual(cold._local_testnet_payment, original)
        self.assertEqual(callbacks, [])
        with self.assertRaises(ValueError):
            cold.resume_local_testnet_operation('client_payment', payment=original)
        self.assertFalse(json.loads(cold.localTestnetPaymentStatus())['can_new'])

    def test_same_session_known_unsent_rejection_requires_explicit_reset_before_new_intent(self):
        host, callbacks = self.host()
        host._local_testnet_approval_handler = lambda *_: (_ for _ in ()).throw(RuntimeError('Public capture fixture failure'))
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        first = host._local_testnet_payment['request_name']
        value = json.loads(host.localTestnetPaymentStatus())
        self.assertEqual(value['phase'], 'REJECTED')
        self.assertTrue(value['can_new'])
        self.assertEqual(callbacks, [])
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        self.assertEqual(host._local_testnet_payment['request_name'], first)
        host.localTestnetPaymentReset()
        self.assertIsNone(host._local_testnet_payment)
        host.localTestnetPaymentRequest(json.dumps(self.values()))
        self.assertNotEqual(host._local_testnet_payment['request_name'], first)
        self.assertEqual(callbacks, [])

    def test_resolution_has_new_current_yellow_fence_and_old_applied_metadata_cannot_complete_it(self):
        first, _ = self.host()
        first._local_testnet_approval_handler = lambda *_: None
        first.localTestnetPaymentRequest(json.dumps(self.values()))
        original = deepcopy(first._local_testnet_payment)
        cold, callbacks = self.host()
        approvals = []
        cold._local_testnet_approval_handler = lambda action, payment: approvals.append((action, payment))
        cold.localTestnetPaymentStatus()
        self.account['available'] = False
        value = json.loads(cold.localTestnetPaymentStatus())
        self.assertTrue(value['available'])
        self.assertFalse(value['historical'])
        self.assertTrue(value['can_resolve'])
        cold.localTestnetPaymentResolve()
        self.assertEqual(len(approvals), 1)
        self.assertEqual(callbacks, [])
        action, resolution = approvals[0]
        self.assertEqual(action, 'client_payment_resolve')
        self.assertEqual(resolution['payment'], original)
        request = control.approval_request(action, payment=resolution)
        self.assertIn('45', request['summary'])
        self.assertIn('ingen ny signatur', request['summary'])
        cold.resume_local_testnet_operation(action, payment=resolution)
        old = dict(state='APPLIED', receipt_outcome='APPLIED', certificate_height=86, request_name=original['request_name'], payload={k: original[k] for k in ('sender', 'recipient', 'amount_atomic', 'genesis_hash')}, owner_instance=self.owner['instance'], resolution_sha256='old-cached-context')
        self.state['payment_resolution'] = old
        value = json.loads(cold.localTestnetPaymentStatus())
        self.assertTrue(value['requires_resolution'])
        self.assertFalse(value['can_new'])
        self.assertIsNone(value['receipt'])
        with patch.object(control, 'client_payment_resolve', return_value={'pending': True}) as observe:
            callbacks[0]()
            observe.assert_called_once_with(resolution)
        old['resolution_sha256'] = control.resolution_digest(resolution)
        value = json.loads(cold.localTestnetPaymentStatus())
        self.assertEqual(value['phase'], 'APPLIED')
        self.assertTrue(value['can_new'])
        self.assertEqual(cold._local_testnet_payment['request_name'], original['request_name'])

    def test_readonly_resolution_context_never_rebinds_generation_or_owner_late(self):
        draft = self.draft()
        control.reserve_payment_ui(draft)
        resolution = control.new_payment_resolution(draft)
        control.atomic_json(self.root / 'control-generation.json', {'schema': 'gg.local-testnet.generation.v1', 'generation': 8})
        with self.assertRaises(ValueError):
            control.client_payment_resolve(resolution)
        new = control.new_payment_resolution(draft)
        self.assertEqual(new['payment']['generation'], 7)
        self.assertEqual(new['fence']['generation'], 8)
        self.assertNotEqual(new['resolution_id'], resolution['resolution_id'])
        self.owner['instance'] = 'new-current-helper'
        with self.assertRaises(ValueError):
            control.client_payment_resolve(new)

    def test_main_capture_uses_existing_yellow_exact_task_gate_with_copied_payload(self):
        calls = []
        payment = self.draft()
        fake = SimpleNamespace(_tui_chat_context=lambda: ('existing-chat', 'existing-workspace'), _capture_chat_native_mandate=lambda **kwargs: calls.append(kwargs))
        capture = extracted(CANDIDATE / 'main.py', '_capture_local_testnet_operation')
        capture(fake, 'client_payment', payment)
        self.assertEqual(len(calls), 1)
        scope = calls[0]['chat_scope']
        self.assertEqual(scope['risk_class'], 'YELLOW')
        self.assertEqual(scope['local_testnet_payment'], payment)
        self.assertIsNot(scope['local_testnet_payment'], payment)
        self.assertEqual(scope['network'], 'TASK_SCOPED_LOOPBACK')

    def _worker_fee_fixture(self, pin=None, manifest=None):
        anchor=deepcopy(self.pin if pin is None else pin)
        account=SimpleNamespace(public_address=lambda:self.sender[2:],anchor=lambda:deepcopy(anchor),
            snapshot=lambda:{'next_signing_nonce':'4'})
        runtime=SimpleNamespace(node=SimpleNamespace(anchor=anchor,node_key=self.node_key,_node=object()),
            owner=SimpleNamespace(descriptor=lambda:{'public_keys':[self.sender[2:],self.node_key]}),
            accounts={'LocalGovB':account})
        result={'state':'offline-fee-fixture'}
        def transfer(**values):
            values['pre_sign_check']()
            return result
        send=Mock(side_effect=transfer)
        engine=SimpleNamespace(root=self.root,_manifest=deepcopy(self.manifest if manifest is None else manifest),
            _client_runtime=lambda index,require_ready=True:runtime,_sample=lambda *_:None,
            _publishers=[None,SimpleNamespace(name=self.account['publisher_name']),None,None],
            _check=lambda:None,_cancel=threading.Event(),client_transfer=send,
            _remember_payment_resolution=Mock())
        return engine,send,result

    def test_worker_fee_quote_uses_owned_anchor_across_helper_default_namespace(self):
        from backend import gg_financial_protocol as protocol
        draft=self.draft();original=deepcopy(draft)
        expected=control.payment_fee_quote(draft)
        engine,send,result=self._worker_fee_fixture()
        helper_default=self.root/'helper-data'/'dagoblin-local-testnet'
        with patch.object(control,'ROOT',helper_default), \
                patch.object(control,'payment_capability_slice',return_value=deepcopy(self.state['client_payments'])), \
                patch.object(protocol,'quote_payment',wraps=protocol.quote_payment) as quote:
            self.assertEqual(control._root(),helper_default)
            self.assertNotEqual(str(control._root()),draft['root'])
            with self.assertRaises(ValueError):control.payment_fee_quote(draft,pin=self.pin)
            actual=extracted(CANDIDATE/'backend/gg_local_testnet_worker.py','client_payment')(engine,draft)
            self.assertIs(actual,result)
            quote.assert_called_once_with(self.pin['genesis'],self.genesis,self.sender[2:],self.recipient[2:],'1',4)
        send.assert_called_once()
        self.assertEqual(send.call_args.kwargs['max_fee_atomic'],expected)
        self.assertEqual(send.call_args.kwargs['expected_nonce'],'4')
        engine._remember_payment_resolution.assert_called_once_with(draft,result)
        self.assertEqual(draft,original)
        self.assertFalse(helper_default.exists(),'Quote must not create an implicit helper workspace')

    def test_worker_fee_quote_rejects_foreign_root_anchor_and_mainnet_before_transfer(self):
        worker=extracted(CANDIDATE/'backend/gg_local_testnet_worker.py','client_payment')
        for change in ('foreign root','foreign anchor','invalid pin','MAINNET','nonce overflow'):
            with self.subTest(change=change):
                draft=self.draft();pin=deepcopy(self.pin);manifest=deepcopy(self.manifest)
                if change=='foreign root':draft['root']=str(self.root/'foreign')
                elif change=='foreign anchor':
                    draft['genesis_hash']=manifest['genesis_hash']='e'*64
                    draft['topology_hash']=hashlib.sha256(pack(manifest)).hexdigest()
                elif change=='invalid pin':pin['genesis']['protocol']['economics']['min_fee_atomic']='11'
                elif change=='MAINNET':
                    pin['genesis']['protocol']['environment']='MAINNET';pin['genesis']['symbol']='GG'
                    pin['genesis_hash']=hashlib.sha256(pack(pin['genesis'])).hexdigest()
                    draft['genesis_hash']=manifest['genesis_hash']=pin['genesis_hash']
                    draft['topology_hash']=hashlib.sha256(pack(manifest)).hexdigest()
                else:draft['nonce']=str(2**64)
                engine,send,_=self._worker_fee_fixture(pin,manifest)
                if change=='nonce overflow':
                    engine._client_runtime(1).accounts['LocalGovB'].snapshot=lambda:{'next_signing_nonce':str(2**64)}
                caps=deepcopy(self.state['client_payments'])
                caps['accounts'][0]['nonce']=draft['nonce']
                original=deepcopy(draft)
                with patch.object(control,'ROOT',self.root/'helper-data'/'dagoblin-local-testnet'), \
                        patch.object(control,'payment_capability_slice',return_value=caps):
                    with self.assertRaises(ValueError) as failed:worker(engine,draft)
                    self.assertNotIsInstance(failed.exception,control.PaymentNotReadyError)
                send.assert_not_called();engine._remember_payment_resolution.assert_not_called()
                self.assertEqual(draft,original)

    def test_worker_delegates_once_to_existing_common_transfer(self):
        draft = self.draft()
        calls = []
        result = dict(state='APPLIED', receipt_outcome='APPLIED', certificate_height=86, payload={k: draft[k] for k in ('sender', 'recipient', 'amount_atomic', 'genesis_hash')})
        runtime = SimpleNamespace(node=SimpleNamespace(anchor=deepcopy(self.pin),node_key=self.node_key,_node=object()),
            owner=SimpleNamespace(descriptor=lambda:{'public_keys':[self.sender[2:],self.node_key]}),
            accounts={'LocalGovB':object()})
        engine = SimpleNamespace(root=self.root, client_transfer=lambda **values: calls.append(values) or result,
            _client_runtime=lambda index,require_ready=True:runtime,_check=lambda:None,_cancel=threading.Event())
        engine._remember_payment_resolution = extracted(CANDIDATE / 'backend/gg_local_testnet_worker.py', '_remember_payment_resolution').__get__(engine)
        validate = patch.object(control, 'validate_worker_payment', return_value={'index': 1, 'recipient': self.recipient, 'amount_atomic': '1', 'request_name': draft['request_name'], 'timeout_seconds': 45, 'producer_slot': 0})
        with validate:
            extracted(CANDIDATE / 'backend/gg_local_testnet_worker.py', 'client_payment')(engine, draft)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['index'], 1)
        self.assertEqual(calls[0]['producer_slot'], 0)
        self.assertEqual(calls[0]['expected_nonce'], draft['nonce'])
        self.assertEqual(calls[0]['max_fee_atomic'], control.payment_fee_quote(draft))
        self.assertTrue(callable(calls[0]['pre_sign_check']))
        self.assertGreater(calls[0]['operation_deadline'],time.monotonic())
        self.assertEqual(set(draft), control.PAYMENT_FIELDS)
if __name__ == '__main__':
    unittest.main()
