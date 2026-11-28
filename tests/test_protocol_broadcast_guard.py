"""Protected outbound-core guards with actual disposable keys and SQLite state.

SDK registry/certificate lookup uses explicit test seams. Outbound RPC uses
mock seams or an isolated loopback socket. Core signatures, work signatures,
profile sealing, cold validation and migration are real.
"""
import base64
from contextlib import ExitStack,closing
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import http.client
from pathlib import Path
import socket
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_node_store as nodes, portable_wallet_vault as vault
from backend import gg_protocol_producer as producer, gg_financial_protocol as protocol
from backend import gg_financial_dag as financial
from backend.gg_protocol_node import OwnedProtocolNode
from backend.gg_native_resources import LiveWorkBudget
from backend.test_artifact_budget import ArtifactBudget
from tests.test_durable_node_store import configuration
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests.test_financial_general_clients import public_key


class ProtectedBroadcastGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='gg-broadcast-guard-')
        self.addCleanup(self.temporary.cleanup)
        self.budget=ArtifactBudget(Path(self.temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(nodes,'ROOT',self.budget.path/'nodes'))
        self.stack.enter_context(vault.session('PUBLIC disposable outbound guard test password'))
        self.profiles=[];self.addCleanup(lambda:[profile.close() for profile in reversed(self.profiles)])
        self.profile=nodes.NodeProfile.create('GuardOwner',configuration());self.profiles.append(self.profile)
        identity,creators=self.profile.signers();key=creators[0].pubkey().hex()
        genesis=deepcopy(public_protocol_pin()['genesis']);invite=genesis['protocol']['initial_producers'][0]
        invite['body'].update(owner_peer_key=identity.pubkey().hex(),producer_key=key)
        message=b'GG-FINANCIAL-PRODUCER-REGISTRATION-v1\0'+producer.pack(invite['body'])
        invite.update(owner_signature=identity.sign_message(message).hex(),
            producer_signature=creators[0].sign_message(message).hex(),
            node_signature=public_key(301).sign_message(message).hex())
        genesis['financial_dag']['producers']=[key]
        self.pin=protocol.validate_pin({'genesis':genesis,'genesis_hash':hashlib.sha256(producer.pack(genesis)).hexdigest()})
        source=genesis['financial_dag']
        origin=hashlib.sha256(financial.DOMAIN+b'DAG-GENESIS\0'+producer.pack({
            'anchor':self.pin['genesis_hash'],'source':financial.source_hash(source)})).hexdigest()
        self.key=key
        self.record={'sequence':'0','rank':'0','head':origin,'invite':deepcopy(invite)}
        self.initial_record=deepcopy(self.record)
        period=int(genesis['protocol']['economics']['epoch_seconds'])
        epoch=(time.time_ns()//10**9-genesis['genesis_time_unix'])//period
        now=(genesis['genesis_time_unix']+epoch*period+period//2)*10**9
        self.stack.enter_context(patch.object(producer.time,'time_ns',return_value=now))
        seconds,nanos=divmod(now,10**9)
        signed_time=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{nanos:09d}Z'
        # Structurally complete certificate-shaped fixture. SDK verification
        # remains the explicit seam below; these bytes prove no quorum.
        self.packet={**deepcopy(self.pin),'schema':'gg.consensus.proof.v1',
            'signed_header':{'header':{'height':'11','time':signed_time},'commit':{'block_id':{'hash':'f'*64}}},
            'state':{'height':10,'state_root':'b'*64,'financial_dag':{'epoch':'1','checkpoint':'0'},
                     'protocol':{'economics':{'next_epoch':str(epoch)},'work_anchor_height':'8',
                                 'work_anchor_root':'a'*64,'work_target':'f'*64,'time_ns':str(now)}}}
        self.stack.enter_context(patch.object(protocol,'verify_selected',side_effect=lambda packet,*args,**kwargs:{
            'financial_registry_exists':True,'financial_registry_value':base64.b64encode(producer.pack(
                self.record if packet['state']['height']>=20 else self.initial_record)).decode()}))
        self.stack.enter_context(patch.object(producer,'certificate_tip',side_effect=lambda packet,anchor:
            (packet['state']['height']+1,'f'*64)))
        self.calls=[]
        self.engine=self.bind(self.profile)
        self.identifier=self.engine.produce(self.key,[])['block']
        self.original=self.engine.original(self.identifier)
        result=self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(result['state'],'DURABLE_NETWORK_WORK')

    def bind(self,profile):
        node=OwnedProtocolNode.__new__(OwnedProtocolNode)
        node.owner=profile;node.anchor=self.pin;node.node_key=self.record['invite']['body']['node_key']
        node._lock=threading.RLock()
        node._node=None
        node._certified_parent_proofs={}
        node._work_head_observation=lambda _timeout:None
        node.binary=Path('PUBLIC-SDK-LOOKUP-SEAM');node._stamp=None;node._check_start=lambda:None
        node.check_broadcast_ready=lambda **kwargs:True
        node.selected_proof=lambda *args,**kwargs:deepcopy(self.packet)
        def selected_verification(kind,selector,*,packet=None):
            proof=node.selected_proof(kind,selector,packet=packet)
            return proof,protocol.verify_selected(proof,node.anchor,registry=selector,binary=node.binary,stamp=node._stamp)
        node.selected_verification=selected_verification
        def rpc(method,request,*,before_post):
            before_post();self.calls.append((method,request));return {'code':0}
        node._rpc=rpc
        return producer.ProtocolProducer(profile,node)

    def cold(self):
        self.profile.close()
        self.profile=nodes.NodeProfile.open('GuardOwner');self.profiles.append(self.profile)
        self.engine=self.bind(self.profile)

    def test_retained_work_crosses_only_the_certified_dual_target_window(self):
        from backend.gg_protocol_runtime import ProtocolRuntime

        raw, job = self.engine._retained_mining_work(self.identifier)
        solution = producer.unpack(raw)['work']
        digest = producer.economy.verify_work(job, solution, 10).identifier
        self.assertGreater(int(digest, 16), 1)
        policy = self.pin['genesis']['protocol']
        period = int(policy['economics']['epoch_seconds'])
        next_epoch = int(job['epoch']) + 1
        boundary = (self.pin['genesis']['genesis_time_unix'] + next_epoch * period) * 10**9
        state = self.packet['state']
        state['height'] = 33
        header = self.packet['signed_header']['header']
        header['height'] = '34'
        live = state['protocol']
        live.update(economics={'next_epoch':str(next_epoch)}, work_anchor_height='33',
            work_anchor_root='c'*64, previous_producer_work={'epoch':job['epoch'],
            'anchor_height':job['state_height'], 'anchor_root':job['state_root'], 'target':job['network_target']})

        def set_time(now_ns):
            header['time'] = datetime.fromtimestamp(now_ns//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            live['time_ns'] = str(now_ns)

        set_time(boundary)
        live['rule_upgrades'] = {'version':'9'}
        with patch.object(producer.time,'time_ns',return_value=boundary):
            self.assertEqual(self.engine.submit_pending(self.key)['state'],'STALE_WORK_NOT_BROADCAST')
        live['rule_upgrades'] = {'version':'10','producer_work_receipt':'d'*64}
        live['work_target'] = '0'*63+'1'
        with patch.object(producer.time,'time_ns',return_value=boundary):
            self.assertEqual(self.engine.submit_pending(self.key)['state'],'STALE_WORK_NOT_BROADCAST')
        live['work_target'] = job['network_target']
        cutoff = boundary + 5*10**9
        set_time(cutoff)
        with patch.object(producer.time,'time_ns',return_value=cutoff):
            self.assertEqual(self.engine.submit_pending(self.key)['state'],'STALE_WORK_NOT_BROADCAST')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

        # Ordinary producer work pauses for the current rotation. The old
        # wrapper's independently certified anchor still covers this height.
        live['work_anchor_height'] = '0'
        set_time(boundary)
        with patch.object(producer.time,'time_ns',return_value=boundary), \
                patch.object(self.engine,'_solve_local_work',side_effect=AssertionError('work was replaced')):
            controller = ProtocolRuntime()
            controller.producer = self.engine
            self.assertIsNone(controller._pending_creator_window_wait(self.engine.node,self.packet,self.record,
                ((self.identifier,'UNSENT'),),lambda:None))
            self.assertEqual(self.engine.mine(self.identifier,attempts=1)['state'],'DURABLE_NETWORK_WORK')
            self.assertEqual(self.engine.submit_pending(self.key)['state'],'MEMPOOL_ACCEPTED')
            with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
                self.engine.submit_pending(self.key)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(base64.b64decode(producer.unpack(self.calls[0][1])['blocks'][0]),raw)
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_limited_account_drain_stages_contiguous_cores_within_one_window(self):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node;node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        controller=runtime.ProtocolRuntime();controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public bounded drain fixture')
            self.profiles.append(account);account.bind(self.pin)
            packet=policy_packet(self.pin,account.public_address(),height=20,balance=10**9)
            node.account_witness=lambda *args,**kwargs:deepcopy(packet)
            recipient=public_key(901).pubkey().hex()
            raw=account.sign(account.review([{'recipient':recipient,'amount_atomic':'1'}]*9,packet))
            rows=runtime.wire.decode_payment_document(raw,self.pin)
            # Room for two cores of three rows, with no reservation for a third.
            ceiling=8192+sum(4*((len(producer.pack(row))+3)//3) for row in rows[:6])
            node.work_budget=SimpleNamespace(staging_limit=lambda:ceiling,scale=lambda size:max(1,size//5),
                working=lambda:ExitStack(),submission_transport_rate=LiveWorkBudget(None).submission_transport_rate)
            controller.accounts[account.name]=account
            result=controller.dispatch('protocol.submit_account',{'profile':account.name,
                'producer_slot':0,'transactions_per_block':3})
            self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
            self.assertEqual(result['remaining_originals'],9)
            self.assertEqual(len(result['cores']),2)
            cores=[producer.unpack(self.engine.original(row['block']))['body'] for row in result['cores']]
            self.assertEqual([core['payments'] for core in cores],[rows[:3],rows[3:6]])
            self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(self.calls,[])

    def test_reviewed_wallet_miner_refills_and_stops_at_original_signed_nonce_limit(self):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node
        node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        node.certified_state=lambda:deepcopy(self.packet)
        controller=runtime.ProtocolRuntime()
        controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy), \
                patch.object(controller,'snapshot',return_value={}), \
                patch.object(runtime.threading,'Thread') as worker:
            account=accounts.AccountProfile.create('TrialSender',label='Public reviewed queue fixture')
            self.profiles.append(account);account.bind(self.pin)
            controller.accounts[account.name]=account
            witness=policy_packet(self.pin,account.public_address(),height=20,balance=10**9)
            node.account_witness=lambda *args,**kwargs:deepcopy(witness)
            outputs=[{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}]*6
            raw=account.sign(account.review(outputs,witness))
            payments=runtime.wire.decode_payment_document(raw,self.pin)
            budget=node.work_budget=LiveWorkBudget(None)
            staging=4096+sum(4*((len(producer.pack(row))+3)//3) for row in payments[:3])
            args={'producer_slot':0,'duration_seconds':5,'produce_empty':False,
                'account_profile':account.name,'account_nonce_limit':'6'}
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED'):
                controller.dispatch('protocol.mine_start',{**args,'account_nonce_limit':'5'})
            with patch.object(runtime.payments,'_fresh',return_value=self.packet):
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT'):
                    controller.dispatch('protocol.mine_start',{**args,'minimum_account_payments':7})
                self.assertEqual(controller._mining_queue_review((account,'6'),0,None),
                    {'account_eligible_payments':6})
            self.assertEqual(account.original(1),raw)
            worker.assert_not_called()
            with patch.object(runtime.payments,'_fresh',return_value=self.packet):
                controller.dispatch('protocol.mine_start',{**args,'minimum_account_payments':6})
            worker.return_value.start.assert_called_once_with()
            self.assertEqual(self.engine.pending_broadcasts(self.key),())
            self.assertEqual(self.calls,[])
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED'):
                controller.dispatch('protocol.submit_account',{'profile':account.name,'producer_slot':0})

            sent=[]
            later=[]
            records={20:deepcopy(self.record)}
            def verify_registry(packet,*args,**kwargs):
                record=records.get(packet['state']['height'],self.initial_record)
                return {'financial_registry_exists':True,
                    'financial_registry_value':base64.b64encode(producer.pack(record)).decode()}

            def select(_node,result,delay,check,*,previous):
                nonlocal witness
                self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
                identifier,status=self.engine.pending_broadcasts(self.key)[0]
                self.assertEqual(status,'ATTEMPTED')
                body=producer.unpack(self.engine.original(identifier))['body']
                sent.extend(body['payments'])
                height=self.packet['state']['height']+1
                self.record.update(sequence=body['sequence'],rank=body['rank'],head=identifier)
                records[height]=deepcopy(self.record)
                self.packet['state']['height']=height
                self.packet['signed_header']['header']['height']=str(height+1)
                self.packet['state']['financial_dag']['checkpoint']=str(len(self.calls))
                witness=policy_packet(self.pin,account.public_address(),height=height,nonce=len(sent),balance=10**9)
                if len(sent)==6:later.append(account.sign(account.review(outputs[:1],witness)))
                return False

            actor=worker.call_args.kwargs
            with patch.object(budget,'staging_limit',return_value=staging), \
                    patch.object(protocol,'verify_selected',side_effect=verify_registry), \
                    patch.object(controller,'_wait_mining_retry',side_effect=select):
                actor['target'](*actor['args'],**actor['kwargs'])
            self.assertEqual(len(self.calls),2,(controller._mine_error,controller._mine_wait,controller._producer_events))
            self.assertEqual(sent,payments)
            self.assertEqual(account.original(1),raw)
            self.assertEqual(account.payment_submission_status(later[0])['state'],'UNSENT')
            self.assertEqual(controller._mine_wait,'APPROVED_ACCOUNT_QUEUE_COMPLETE')
            self.assertNotIn(self.key,controller._drains)
            self.assertEqual(self.engine.pending_broadcasts(self.key),())
            account.claim_payment_submission(later[0])
            worker.return_value.is_alive.return_value=False
            with self.assertRaisesRegex(ValueError,'GG_ACCOUNT_PAYMENT_SUBMISSION_ALREADY_ATTEMPTED'):
                controller.dispatch('protocol.mine_start',{**args,'account_nonce_limit':'7'})
            worker.assert_called_once()
            self.assertNotIn(self.key,controller._drains)
            self.assertEqual(account.payment_submission_status(later[0])['state'],'ATTEMPTED')
            self.assertEqual(len(self.calls),2)

    def test_reviewed_wallet_queue_excludes_existing_empty_core(self):
        from backend import gg_protocol_runtime as runtime

        controller=runtime.ProtocolRuntime()
        controller.node=self.engine.node;controller.owner=self.profile;controller.producer=self.engine
        controller.node.process_ready=lambda:True
        controller._drains[self.key]={'scoped_account':object(),'nonce_limit':3}
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE'):
            controller._creator_payment_claim(self.key,(self.identifier,),lambda:None)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_reviewed_wallet_queue_mines_its_prefix_and_leaves_unrelated_suffix(self):
        from backend import gg_protocol_runtime as runtime

        controller=runtime.ProtocolRuntime()
        controller.node=self.engine.node;controller.owner=self.profile;controller.producer=self.engine
        leading,foreign=self.identifier,'f'*64
        pending=((leading,'UNSENT'),(foreign,'UNSENT'))
        controller._drains[self.key]={'scoped_account':object(),'issued':{leading:{'first':0,'last':2}}}
        result={'state':'MEMPOOL_ACCEPTED','blocks':1}
        with (patch.object(controller,'_creator_payment_claim') as claim,
              patch.object(self.engine,'mine',return_value={'state':'DURABLE_NETWORK_WORK'}) as mine,
              patch.object(self.engine,'pending_broadcasts',return_value=pending),
              patch.object(self.engine,'submit_pending',return_value=result) as submit):
            actual=controller._submit_mined_prefix(self.key,pending,lambda:None)
        self.assertEqual(actual,result)
        self.assertEqual(mine.call_count,1)
        self.assertEqual(mine.call_args.args,(leading,))
        self.assertEqual(claim.call_args.args[1],(leading,))
        self.assertEqual(submit.call_args.kwargs['max_blocks'],1)

    def test_low_network_budget_stages_multiple_sized_cores_and_reuses_the_exact_prefix(self):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node;node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'overall':20,'network':1})
        controller=runtime.ProtocolRuntime();controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public low bandwidth queue fixture')
            self.profiles.append(account);account.bind(self.pin)
            packet=policy_packet(self.pin,account.public_address(),height=20,balance=10**14)
            node.account_witness=lambda *args,**kwargs:deepcopy(packet)
            recipient=public_key(901).pubkey().hex()
            inputs=[{'recipient':recipient,'amount_atomic':'1' if index<60 else '100000000000'} for index in range(140)]
            raw=account.sign(account.review(inputs,packet))
            payments=runtime.wire.decode_payment_document(raw,self.pin)
            args={'profile':account.name,'producer_slot':0,'transactions_per_block':140}
            controller.accounts[account.name]=account
            result=controller.dispatch('protocol.submit_account',args)
            self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
            identifiers=[row['block'] for row in result['cores']]
            self.assertGreater(len(identifiers),1)
            originals=[self.engine.original(identifier) for identifier in identifiers]
            sections=[producer.unpack(original)['body']['payments'] for original in originals]
            combined=[payment for section in sections for payment in section]
            self.assertEqual(combined,payments[:len(combined)])
            self.assertLess(len(combined),len(payments))
            costs=[4096+sum(4*((len(producer.pack(row))+3)//3) for row in section) for section in sections]
            limit=producer.submission_wire_limit(10,budget.submission_transport_rate(),
                claim_reserve_ns=producer.submission_claim_reserve_ns(10))
            self.assertTrue(all(cost<=limit for cost in costs))
            offset=0
            for section,cost in zip(sections[:-1],costs):
                offset+=len(section)
                next_charge=4*((len(producer.pack(payments[offset]))+3)//3)
                self.assertGreater(cost+next_charge,limit)
            self.assertLessEqual(sum(costs),budget.staging_limit())
            issued=controller._drains.pop(self.key)['issued']
            stale=controller.dispatch('protocol.submit_account',args)
            self.assertEqual(stale['state'],'WAITING_FOR_CREATOR_SELECTION')
            self.assertEqual(controller._drains[self.key]['issued'],issued)
            self.assertEqual([self.engine.original(identifier) for identifier in identifiers],originals)
            self.assertEqual(self.engine.pending_broadcasts(self.key),tuple((identifier,'UNSENT') for identifier in identifiers))
            self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(self.calls,[])

    def test_cpu_limited_wallet_queue_stages_above_one_transport_frame(self):
        self._exercise_cpu_limited_wallet_queue(live_worker=False)

    def test_measured_wallet_worker_submits_only_the_core_that_has_credit(self):
        self._exercise_cpu_limited_wallet_queue(live_worker=True)

    def _exercise_cpu_limited_wallet_queue(self,*,live_worker):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node;node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        budget=node.work_budget=LiveWorkBudget(None)
        budget.configure({'cpu':5})
        budget.observe_submission(64000,25_600_000,250_000_000)
        controller=runtime.ProtocolRuntime();controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public CPU-limited queue fixture')
            self.profiles.append(account);account.bind(self.pin)
            packet=policy_packet(self.pin,account.public_address(),height=20,balance=10**14)
            node.account_witness=lambda *args,**kwargs:deepcopy(packet)
            recipient=public_key(901).pubkey().hex()
            raw=account.sign(account.review([{'recipient':recipient,'amount_atomic':'1'}]*300,packet))
            original_payments=runtime.wire.decode_payment_document(raw,self.pin)
            controller.accounts[account.name]=account
            if live_worker:
                controller._drains[self.key]={'profile':account.name,'size':300,'issued':{},'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS',
                    'scoped_account':account,'nonce_limit':300}
                check=lambda:None
                with controller._producer_work_scope(node,check):
                    result=controller._fill_drain(self.key,check=check,registry_proof=self.packet)
            else:
                result=controller.dispatch('protocol.submit_account',{'profile':account.name,'producer_slot':0,'transactions_per_block':300})

            self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
            identifiers=tuple(row['block'] for row in result['cores'])
            self.assertEqual(len(identifiers),2 if live_worker else 1)
            originals=tuple(self.engine.original(identifier) for identifier in identifiers)
            self.assertGreater(len(originals[0]),65536)
            rows=[row for original in originals for row in producer.unpack(original)['body']['payments']]
            self.assertEqual(rows,original_payments)
            self.assertEqual(self.engine.pending_broadcasts(self.key),tuple((identifier,'UNSENT') for identifier in identifiers))
            self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(budget.submission_rate(),125000)
            self.assertEqual(self.calls,[])

            if live_worker:
                budget._credit=125000
                with patch.object(time,'monotonic',return_value=budget._updated_at), \
                        patch.object(budget,'affordable_submission_prefix',wraps=budget.affordable_submission_prefix) as affordable, \
                        controller._producer_work_scope(node,check):
                    submission=controller._submit_mined_prefix(self.key,self.engine.pending_broadcasts(self.key),check)
                self.assertEqual((submission['state'],submission['blocks']),('MEMPOOL_ACCEPTED',1))
                affordable.assert_called_once()
                first,whole=affordable.call_args.args[0]
                self.assertLessEqual(first,125000)
                self.assertGreater(whole,125000)
                self.assertEqual(len(self.calls),1)
                self.assertEqual(len(self.calls[0][1]),first)
                self.assertEqual(self.engine.pending_broadcasts(self.key),((identifiers[0],'ATTEMPTED'),(identifiers[1],'UNSENT')))
                self.assertEqual(tuple(self.engine.original(identifier) for identifier in identifiers),originals)
                self.assertEqual(account.original('1'),raw)

    def test_live_wallet_queue_sizes_new_cores_to_remaining_verified_window(self):
        self._exercise_live_wallet_window(prepare_next=False)

    def test_live_wallet_queue_sizes_after_the_next_epoch_is_verified(self):
        self._exercise_live_wallet_window(prepare_next=True)

    def test_live_wallet_queue_waits_during_anchor_headroom(self):
        self._exercise_live_wallet_window(prepare_next=False,anchor_reason='WORK_ANCHOR_HEADROOM')

    def test_live_wallet_queue_waits_during_certified_anchor_advance(self):
        self._exercise_live_wallet_window(prepare_next=False,anchor_reason='CERTIFIED_ANCHOR_ADVANCE_PENDING')

    def _exercise_live_wallet_window(self,*,prepare_next,anchor_reason=None):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node
        node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        controller=runtime.ProtocolRuntime()
        controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        budget=node.work_budget=LiveWorkBudget(None)
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public live sizing fixture')
            self.profiles.append(account);account.bind(self.pin)
            witness=policy_packet(self.pin,account.public_address(),height=20,balance=10**9)
            node.account_witness=lambda *args,**kwargs:deepcopy(witness)
            raw=account.sign(account.review([{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}]*9,witness))
            rows=runtime.wire.decode_payment_document(raw,self.pin)
            controller.accounts[account.name]=account
            controller._drains[self.key]={'profile':account.name,'size':5000,'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS',
                'issued':{},'remaining_originals':None,'scoped_account':account,'nonce_limit':9}

            if anchor_reason is not None:
                rotation=int(self.packet['state']['protocol']['work_anchor_height'])+int(self.pin['genesis']['protocol']['max_work_heights'])//2
                height=rotation if anchor_reason=='WORK_ANCHOR_HEADROOM' else rotation+1
                header=self.packet['signed_header']['header']
                state=self.packet['state']
                state['height']=height-1
                header['height']=str(height)
                witness=policy_packet(self.pin,account.public_address(),height=height-1,balance=10**9)
                epoch=state['protocol']['economics']['next_epoch']
                with patch.object(self.engine,'produce_batch',wraps=self.engine.produce_batch) as produce, \
                        patch.object(self.engine,'mine',wraps=self.engine.mine) as mine, \
                        patch.object(controller,'_creator_payment_claim',wraps=controller._creator_payment_claim) as claim:
                    waiting,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual((waiting['state'],waiting['reason']),('WAIT_FOR_CERTIFIED_WORK_WINDOW',anchor_reason))
                    self.assertEqual(waiting['wait_until_certificate_height'],rotation+2)
                    produce.assert_not_called()
                    self.assertEqual(self.engine.pending_broadcasts(self.key),())

                    # The next header still certifies the state before rotation.
                    state['height']=rotation
                    header['height']=str(rotation+1)
                    paused,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual((paused['state'],paused['reason']),
                        ('WAIT_FOR_CERTIFIED_WORK_WINDOW','CERTIFIED_ANCHOR_ADVANCE_PENDING'))
                    self.assertEqual(paused['wait_until_certificate_height'],rotation+2)
                    produce.assert_not_called()
                    claim.assert_not_called();mine.assert_not_called()
                    self.assertEqual(self.engine.pending_broadcasts(self.key),())
                    self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
                    self.assertEqual(self.calls,[])

                    state['height']=rotation+1
                    state['protocol'].update(work_anchor_height=str(rotation),work_anchor_root=state['state_root'])
                    state['state_root']='c'*64
                    header['height']=str(rotation+2)
                    witness=policy_packet(self.pin,account.public_address(),height=rotation+1,balance=10**9)
                    submitted,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual(submitted['state'],'MEMPOOL_ACCEPTED')
                    produce.assert_called_once();claim.assert_called_once();mine.assert_called_once()
                    (identifier,status),=self.engine.pending_broadcasts(self.key)
                    self.assertEqual(status,'ATTEMPTED')
                    original=self.engine.original(identifier)
                    self.assertEqual(producer.unpack(original)['body']['payments'],rows)
                    self.assertEqual(account.original(1),raw)
                    self.assertEqual(self.engine.pending_broadcasts(self.key),((identifier,'ATTEMPTED'),))
                    self.assertEqual(account.payment_submission_status(raw)['state'],'ATTEMPTED')
                    self.assertEqual(len(self.calls),1)
                    batch=producer.unpack(self.calls[0][1])
                    wrapper=producer.unpack(base64.b64decode(batch['blocks'][0]))
                    self.assertEqual(producer.pack({key:value for key,value in wrapper.items() if key!='work'}),original)
                    job=wrapper['work']['job']
                    self.assertEqual((job['epoch'],job['state_height']),(epoch,str(rotation)))

                    controller._mine_iteration(node,self.key,False,8,None)
                    self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
                    self.assertEqual(len(self.calls),1)
                return

            period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
            claim_reserve=producer.submission_claim_reserve_ns(period)
            reserve=min(3*10**9,period*10**9//3)+claim_reserve+int(runtime._PRODUCER_POLL_SECONDS*1e9)
            boundary=producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)['epoch_end_ns']
            charges=[4*((len(producer.pack(row))+3)//3) for row in rows]
            minimum=runtime._CORE_ENVELOPE_RESERVE+charges[0]
            sized=runtime._CORE_ENVELOPE_RESERVE+sum(charges[:3])
            rate=budget.submission_transport_rate()
            next_height=21
            if prepare_next:
                time.time_ns.return_value=boundary-reserve-producer.submission_wire_time_ns(minimum,rate)+1
                with patch.object(self.engine,'produce_batch',wraps=self.engine.produce_batch) as produce, \
                        patch.object(self.engine,'mine',wraps=self.engine.mine) as mine, \
                        patch.object(controller,'_creator_payment_claim',wraps=controller._creator_payment_claim) as claim:
                    result,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual((result['state'],result['reason']),('WAIT_FOR_CERTIFIED_WORK_WINDOW','EPOCH_HEADROOM'))
                    self.assertEqual(result['next_epoch_start_ns'],boundary)
                    self.assertEqual(controller._mine_wait,result['state'])

                    # A clock/timer crossing with the same SDK epoch does
                    # not let either creator work or a send through.
                    now=boundary+1_000_000_000
                    time.time_ns.return_value=now
                    waiting,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual(waiting['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')

                    # The first header in the new epoch still attests the old state.
                    self.packet['state']['height']=21
                    header_time=datetime.fromtimestamp(now//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                    self.packet['signed_header']['header'].update(height='22',time=header_time)
                    waiting,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual(waiting['reason'],'CERTIFIED_EPOCH_ADVANCE_PENDING')
                    self.assertEqual(waiting['wait_after_certificate_height'],22)
                    self.assertEqual(controller._producer_events[-1]['reason'],waiting['reason'])
                    produce.assert_not_called()
                    claim.assert_not_called()
                    mine.assert_not_called()
                    self.assertEqual(self.calls,[])
                    self.assertEqual(self.engine.pending_broadcasts(self.key),())
                    self.assertEqual(account.original(1),raw)
                    self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
                boundary+=period*10**9
                next_height+=1
            now=boundary-reserve-producer.submission_wire_time_ns(sized,rate)
            self.packet['state']['height']=next_height
            self.packet['state']['protocol']['time_ns']=str(now)
            if prepare_next:
                self.packet['state']['protocol']['economics']['next_epoch']=str(int(self.packet['state']['protocol']['economics']['next_epoch'])+1)
                self.packet['state']['financial_dag']['epoch']='2'
            seconds,nanos=divmod(now,10**9)
            clock=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
            self.packet['signed_header']['header'].update(height=str(next_height+1),time=clock+f'.{nanos:09d}Z')
            time.time_ns.return_value=now
            witness=policy_packet(self.pin,account.public_address(),height=next_height,balance=10**9)
            if prepare_next:
                with patch.object(self.engine,'produce_batch',wraps=self.engine.produce_batch) as produce:
                    submitted,_,_,finished=controller._mine_iteration(node,self.key,False,8,None)
                    self.assertFalse(finished)
                    self.assertEqual(submitted['state'],'MEMPOOL_ACCEPTED')
                    produce.assert_called_once()
                (identifier,status),=self.engine.pending_broadcasts(self.key)
                self.assertEqual(status,'ATTEMPTED')
                core=self.engine.original(identifier)
                self.assertEqual(producer.unpack(core)['body']['payments'],rows[:3])
                self.assertEqual(account.original(1),raw)
                self.assertEqual(len(self.calls),1)
                batch=producer.unpack(self.calls[0][1])
                wrapper=producer.unpack(base64.b64decode(batch['blocks'][0]))
                self.assertEqual(producer.pack({key:value for key,value in wrapper.items() if key!='work'}),core)
                self.assertEqual(wrapper['body']['epoch'],self.packet['state']['financial_dag']['epoch'])
                self.assertEqual(wrapper['work']['job']['epoch'],self.packet['state']['protocol']['economics']['next_epoch'])
                with patch.object(self.engine,'mine',wraps=self.engine.mine) as mine:
                    controller._mine_iteration(node,self.key,False,8,None)
                    mine.assert_not_called()
                self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
                self.assertEqual(len(self.calls),1)
                return
            registry,_=self.engine.reconcile(self.key)
            staged=controller._prepare_mining_drain(self.key,check=lambda:None,registry_proof=registry)
            self.assertEqual(staged['state'],'DURABLE_SIGNED_CORE_WINDOW')
            self.assertEqual(len(staged['cores']),1)
            identifier=staged['cores'][0]['block']
            core=self.engine.original(identifier)
            self.assertEqual(producer.unpack(core)['body']['payments'],rows[:3])

            # An ensuing closed window can defer this signed core, but
            # cannot resize or replace it.
            time.time_ns.return_value=boundary-reserve
            self.assertEqual(controller._prepare_mining_drain(self.key,check=lambda:None,
                registry_proof=registry)['state'],'WAITING_FOR_CREATOR_SELECTION')
            self.assertEqual(self.engine.pending_broadcasts(self.key),((identifier,'UNSENT'),))
            self.assertEqual(self.engine.original(identifier),core)
            self.assertEqual(account.original(1),raw)
            self.assertEqual(self.calls,[])

    def test_mining_drain_uses_the_reconciled_certificate_only_while_current(self):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node;node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        controller=runtime.ProtocolRuntime();controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public account basis fixture')
            self.profiles.append(account);account.bind(self.pin)
            witness=policy_packet(self.pin,account.public_address(),height=20,balance=10**9)
            core={name:witness[name] for name in producer.protocol.BASE}
            node._fault=''
            node._packet=deepcopy(core);node._tip=(21,'a'*64);node._verified_native_epoch=node._node
            node.certified_state=Mock(return_value=core)
            node._query=Mock(return_value=witness['financial_account'])
            raw=account.sign(account.review([{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}],witness))
            controller.accounts[account.name]=account
            staged=controller.dispatch('protocol.submit_account',{'profile':account.name,
                'producer_slot':0,'transactions_per_block':1})
            identifier=staged['cores'][0]['block'];original=self.engine.original(identifier)
            node.certified_state.reset_mock();node._query.reset_mock()
            registry={**core,'financial_registry':{'PUBLIC_SELECTION_SEAM':True}}

            result=controller._prepare_mining_drain(self.key,check=lambda:None,registry_proof=registry)
            self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
            node.certified_state.assert_not_called()
            node._query.assert_called_once_with('/gg/financial-dag/account-proof',20,producer.pack(account.public_address()))

            node._query.return_value={**witness['financial_account'],'test_policy_requested_address':'0'*64}
            with self.assertRaisesRegex(ValueError,'PUBLIC_POLICY_REQUEST_MISMATCH'):
                controller._prepare_mining_drain(self.key,check=lambda:None,registry_proof=registry)
            node._query.return_value=witness['financial_account']

            newer=policy_packet(self.pin,account.public_address(),height=21,balance=10**9)
            node._packet={name:newer[name] for name in producer.protocol.BASE};node._tip=(22,'a'*64)
            node.certified_state.return_value=node._packet
            node._query.reset_mock()
            result=controller._prepare_mining_drain(self.key,check=lambda:None,registry_proof=registry)
            self.assertEqual(result['state'],'WAITING_FOR_CREATOR_SELECTION')
            node.certified_state.assert_called_once_with()
            node._query.assert_called_once_with('/gg/financial-dag/account-proof',21,producer.pack(account.public_address()))
            self.assertEqual(self.engine.original(identifier),original)
            self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(self.calls,[])

    def test_scoped_mining_refill_reuses_verified_account_when_tree_is_unchanged(self):
        self._exercise_scoped_mining_account_tree(tree_changed=False)

    def test_scoped_mining_refill_fetches_witness_when_tree_changes(self):
        self._exercise_scoped_mining_account_tree(tree_changed=True)

    def _exercise_scoped_mining_account_tree(self,*,tree_changed):
        from backend import gg_financial_account as accounts,gg_protocol_runtime as runtime
        from tests.test_financial_account import account_policy,policy_packet

        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.engine.reconcile(self.key)
        node=self.engine.node;node.role='VALIDATOR';node._node={'process':object()};node.process_ready=lambda:True
        node._fault='';node._verified_native_epoch=node._node
        controller=runtime.ProtocolRuntime();controller.owner=self.profile;controller.node=node;controller.producer=self.engine
        with patch.object(accounts,'ROOT',self.budget.path/'accounts'), \
                patch.object(financial,'verify_account',side_effect=account_policy):
            account=accounts.AccountProfile.create('TrialSender',label='Public account tree fixture')
            self.profiles.append(account);account.bind(self.pin)
            witness=policy_packet(self.pin,account.public_address(),height=20,balance=10**9)
            witness['state'].update(account_tree={'root':'a'*64},account_root='b'*64)
            raw=account.sign(account.review([{'recipient':public_key(901).pubkey().hex(),'amount_atomic':'1'}],witness))
            controller.accounts[account.name]=account
            controller._drains[self.key]={'profile':account.name,'size':1,'issued':{},
                'state':'QUEUED_DURABLE_ACCOUNT_ORIGINALS','scoped_account':account,'nonce_limit':1}
            root='c'*64 if tree_changed else 'a'*64
            self.packet['state'].update(height=21,account_tree={'root':root},account_root='b'*64)
            self.packet['signed_header']['header']['height']='22'
            node._packet=deepcopy(self.packet);node._tip=(22,'f'*64)
            updated={**deepcopy(witness),**deepcopy(self.packet)}
            node.account_witness=Mock(return_value=updated)
            registry={**self.packet,'financial_registry':{'PUBLIC_SELECTION_SEAM':True}}

            check=lambda:None
            with controller._producer_work_scope(node,check):
                result=controller._fill_drain(self.key,check=check,registry_proof=registry)

            if tree_changed:
                node.account_witness.assert_called_once_with(account.public_address(),packet=self.packet)
                self.assertEqual(account._tip[0],22)
            else:
                node.account_witness.assert_not_called()
                self.assertEqual(account._tip[0],21)
            self.assertEqual(result['state'],'DURABLE_SIGNED_CORE_WINDOW')
            (identifier,status),=self.engine.pending_broadcasts(self.key)
            self.assertEqual(status,'UNSENT')
            self.assertEqual(producer.unpack(self.engine.original(identifier))['body']['payments'],
                             runtime.wire.decode_payment_document(raw,self.pin))
            self.assertEqual(account.original(1),raw)
            self.assertEqual(account.payment_submission_status(raw)['state'],'UNSENT')
            self.assertEqual(self.calls,[])

    def test_resource_wait_does_not_consume_signed_original_or_broadcast(self):
        with patch('backend.gg_native_resources.time.monotonic',return_value=100) as clock:
            budget=LiveWorkBudget(None)
            budget.configure({'network':10})
            self.engine.node.work_budget=budget
            result=self.engine.submit_pending(self.key)
            self.assertEqual(result['state'],'WAITING_FOR_RESOURCE_BUDGET')
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            self.assertEqual(self.engine.original(self.identifier),self.original)
            self.assertEqual(self.calls,[])
            clock.return_value=101
            self.assertEqual(self.engine.submit_pending(self.key)['state'],'MEMPOOL_ACCEPTED')
            self.assertEqual(len(self.calls),1)

    def test_exact_mining_reuses_the_new_wrapper_and_certifies_submission_context_again(self):
        state=deepcopy(self.profile._meta['protocol_producer'])
        state['work'].pop(self.identifier)
        self.engine._save(state,lambda:self.profile._db.execute(
            'DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        rpc=self.engine.node._rpc
        def send(method,request,*,before_post):
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            def claimed():
                before_post()
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
            return rpc(method,request,before_post=claimed)
        with patch.object(self.engine,'_verified_retained_work',side_effect=AssertionError('new work already verified')), \
                patch.object(self.engine,'_proof',wraps=self.engine._proof) as proof, \
                patch.object(self.engine.node,'_rpc',side_effect=send):
            work,submission=self.engine.mine_and_submit_exact(self.key,self.identifier,attempts=1)
        self.assertEqual(proof.call_count,2)
        self.assertEqual(work['state'],'DURABLE_NETWORK_WORK')
        self.assertEqual(submission['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(len(self.calls),1)

    def test_exact_mining_reuses_certificate_only_after_native_head_matches(self):
        state=deepcopy(self.profile._meta['protocol_producer'])
        state['work'].pop(self.identifier)
        self.engine._save(state,lambda:self.profile._db.execute(
            'DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        node=self.engine.node;node._node={'process':None}
        node._tip=(11,'f'*64);node._fault=''
        node._status=lambda:{'sync_info':{'catching_up':False,
            'latest_block_height':'11','latest_block_hash':'F'*64,'latest_block_time':self.packet['signed_header']['header']['time']}}
        node.check_broadcast_ready=OwnedProtocolNode.check_broadcast_ready.__get__(node)
        with patch.object(self.engine,'_proof',wraps=self.engine._proof) as proof:
            work,submission=self.engine.mine_and_submit_exact(self.key,self.identifier,attempts=1)
        self.assertEqual(proof.call_count,1)
        self.assertEqual(work['state'],'DURABLE_NETWORK_WORK')
        self.assertEqual(submission['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)

    def test_exact_submission_renews_work_using_newly_certified_anchor(self):
        current=deepcopy(self.packet)
        current['state']['height']=12
        current['signed_header']['header']['height']='13'
        current['state']['protocol'].update(work_anchor_height='9',work_anchor_root='d'*64)
        self.packet=current
        rpc=self.engine.node._rpc
        def send(method,request,*,before_post):
            identifier=self.identifier
            self.assertEqual(self.engine.pending_broadcasts(self.key),((identifier,'UNSENT'),))
            def claimed():
                before_post()
                self.assertEqual(self.engine.pending_broadcasts(self.key),((identifier,'ATTEMPTED'),))
                (stored,)=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(identifier,)).fetchone()
                self.assertEqual(producer.unpack(request)['blocks'],[base64.b64encode(stored).decode()])
                block=producer.unpack(stored)
                self.assertEqual(block['work']['job']['state_root'],'d'*64)
                self.assertEqual(producer.pack({'body':block['body'],'signature':block['signature']}),self.original)
            return rpc(method,request,before_post=claimed)
        with patch.object(self.engine,'_proof',wraps=self.engine._proof) as proof, \
                patch.object(self.engine.node,'_rpc',side_effect=send):
            _,submission=self.engine.mine_and_submit_exact(self.key,self.identifier,attempts=1,use_retained=True)
        self.assertEqual(proof.call_count,1)
        self.assertEqual(submission['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)

    def test_first_attempt_survives_cold_open_and_blocks_changed_package_or_callback(self):
        result=self.engine.submit_pending(self.key)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(len(self.calls),1)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'ATTEMPTED')
        self.cold()
        self.assertEqual(self.engine.original(self.identifier),self.original)
        markers=[]
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key,before_broadcast=lambda:markers.append(True))
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(markers,[]);self.assertEqual(len(self.calls),1)

    def test_callback_failure_consumes_attempt_before_any_rpc_and_cold_retry(self):
        def marker():raise OSError('PUBLIC simulated worker-journal failure')
        observer=Mock()
        with self.engine.verified_work_scope(observe_submission=observer), self.assertRaises(OSError):
            self.engine.submit_pending(self.key,before_broadcast=marker)
        self.assertEqual([(name,result['state']) for (name,result),_ in observer.call_args_list],
            [('JOURNAL_CLAIM','INTERRUPTED'),('SUBMISSION_RPC','NOT_RELEASED')])
        self.assertEqual(self.calls,[])
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])

    def test_lifecycle_change_during_retained_work_read_stops_before_protected_claim(self):
        active=[True];original=self.engine._verified_retained_work
        def read(*args,**kwargs):
            value=original(*args,**kwargs);active[0]=False;return value
        def check():
            if not active[0]:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        with patch.object(self.engine,'_verified_retained_work',side_effect=read):
            with self.assertRaisesRegex(ValueError,'CODEC_EPOCH_CHANGED'):self.engine.submit_pending(self.key,check=check)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'UNSENT')
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_stale_window_after_retained_work_refreshes_before_single_broadcast(self):
        events=[]
        verify_work=self.engine._verified_retained_work
        reconcile=self.engine.reconcile
        assess=producer.assess_work_window
        def checked_work(*args,**kwargs):
            events.append('retained');return verify_work(*args,**kwargs)
        def certified(*args,**kwargs):
            events.append('certified');return reconcile(*args,**kwargs)
        def window(*args,**kwargs):
            if events==['retained','certified']:
                return {'ready':False,'reason':'CERTIFICATE_TOO_OLD'}
            return assess(*args,**kwargs)
        with patch.object(self.engine,'_verified_retained_work',side_effect=checked_work), \
                patch.object(self.engine,'reconcile',side_effect=certified), \
                patch.object(producer,'assess_work_window',side_effect=window):
            result=self.engine.submit_pending(self.key)
        self.assertEqual(events,['retained','certified','certified'])
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'ATTEMPTED')

    def test_window_expiring_during_budget_reservation_leaves_the_original_unsent(self):
        now=producer.time.time_ns()
        budget=LiveWorkBudget(None)
        budget.configure({'network':20})
        budget._credit=budget.staging_limit()
        credit=budget._credit
        self.engine.node.work_budget=budget
        reserve=budget.reserve_submission_prefix

        def after_delay(sizes,**options):
            time.time_ns.return_value=now+6_000_000_000
            return reserve(sizes,**options)

        with patch.object(budget,'reserve_submission_prefix',side_effect=after_delay):
            result=self.engine.submit_pending(self.key)
        self.assertEqual((result['state'],result['reason']),('WAIT_FOR_CERTIFIED_WORK_WINDOW','CERTIFICATE_TOO_OLD'))
        self.assertEqual(self.calls,[])
        self.assertEqual(budget._credit,credit)
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        time.time_ns.return_value=now
        self.assertEqual(self.engine.submit_pending(self.key)['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)

    def test_resource_credit_claims_only_the_fitting_ready_prefix(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        with patch('backend.gg_native_resources.time.monotonic',return_value=100):
            budget=LiveWorkBudget(None)
            budget.configure({'network':10})
            self.engine.node.work_budget=budget
            preview=budget.affordable_submission_prefix

            def estimate_fitting(sizes):
                self.assertEqual(len(sizes),2)
                budget._credit=sizes[0]
                return preview(sizes)

            claims=[]
            with patch.object(budget,'affordable_submission_prefix',side_effect=estimate_fitting) as estimated:
                result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
            self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
            self.assertEqual(result['blocks'],1)
            self.assertEqual(len(self.calls),1)
            self.assertEqual(len(self.calls[0][1]),estimated.call_args.args[0][0])
            self.assertEqual(budget._credit,0)
            self.assertEqual(claims,[(self.identifier,)])
            self.assertEqual(self.engine.pending_broadcasts(self.key),
                ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))

    def test_credit_consumed_during_connection_cannot_partially_claim_the_framed_prefix(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        node=self.engine.node
        rpc=node._rpc
        with patch.object(time,'monotonic',return_value=100):
            node.work_budget=budget=LiveWorkBudget(None)
            budget.configure({'network':20})
            preview=budget.affordable_submission_prefix
            claims=[]
            framed_sizes=[]
            def fill_credit(sizes,**options):
                budget._credit=sizes[-1]
                framed_sizes.extend(sizes)
                return preview(sizes,**options)
            def connect(method,request,*,before_post):
                head,total=framed_sizes
                self.assertEqual(len(request),total)
                self.assertIsNone(budget.reserve_submission(total-head))
                return rpc(method,request,before_post=before_post)
            with patch.object(budget,'affordable_submission_prefix',side_effect=fill_credit), \
                    patch.object(node,'_rpc',side_effect=connect):
                result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
            self.assertEqual((result['state'],result['blocks']),('WAITING_FOR_RESOURCE_BUDGET',0))
            self.assertEqual(self.calls,[])
            self.assertEqual(claims,[])
            self.assertEqual(budget._credit,framed_sizes[0])
            self.assertEqual(self.engine.pending_broadcasts(self.key),
                ((self.identifier,'UNSENT'),(following,'UNSENT')))

            result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
            self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
            self.assertEqual(len(self.calls),1)
            self.assertEqual(claims,[(self.identifier,)])
            self.assertEqual(budget._credit,0)

    def test_cpu_limited_credits_and_wire_headroom_gate_the_same_core_independently(self):
        with patch.object(time,'monotonic',return_value=100):
            budget=LiveWorkBudget(None)
            budget.configure({'cpu':20})
            budget.observe_submission(5_000,1_000_000_000,1_000_000_000)
            self.engine.node.work_budget=budget
            self.assertEqual(budget.snapshot()['bottlenecks'],['cpu'])
            credit_rate=budget.submission_rate()
            self.assertEqual(credit_rate,1_000)
            transport_rate=budget.submission_transport_rate()
            self.assertGreater(transport_rate,credit_rate)
            work=producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)
            time.time_ns.return_value=work['epoch_end_ns']-4_700_000_000
            claims=[]
            deferred=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
            self.assertEqual(deferred['state'],'WAITING_FOR_RESOURCE_BUDGET')
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            self.assertEqual(self.calls,[])
            self.assertEqual(claims,[])

            budget._credit=budget.staging_limit()
            claimed=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
            self.assertEqual(claimed['state'],'MEMPOOL_ACCEPTED')
            self.assertEqual(claims,[(self.identifier,)])
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.engine.original(self.identifier),self.original)
            request_bytes=len(self.calls[0][1])
            self.assertLessEqual(producer.submission_wire_time_ns(request_bytes,transport_rate),200_000_000)
            self.assertGreater(producer.submission_wire_time_ns(request_bytes,credit_rate),200_000_000)

    def test_exact_credit_wait_persists_solved_work_before_claim_and_reuses_it(self):
        state=deepcopy(self.profile._meta['protocol_producer'])
        state['work'].pop(self.identifier)
        self.engine._save(state,lambda:self.profile._db.execute(
            'DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        with patch.object(time,'monotonic',return_value=100):
            self.engine.node.work_budget=budget=LiveWorkBudget(None)
            budget.configure({'cpu':20})
            claims=[]
            work,deferred=self.engine.mine_and_submit_exact(self.key,self.identifier,attempts=1,
                claim_creator_payments=claims.append)
            self.assertEqual(work['state'],'DURABLE_NETWORK_WORK')
            self.assertEqual(deferred['state'],'WAITING_FOR_RESOURCE_BUDGET')
            persisted,_=self.engine._retained_mining_work(self.identifier)
            self.assertIsInstance(persisted,bytes)
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            self.assertEqual(self.calls,[])
            self.assertEqual(claims,[])

            budget._credit=budget.staging_limit()
            with patch.object(self.engine,'_solve_local_work') as solve:
                _,accepted=self.engine.mine_and_submit_exact(self.key,self.identifier,attempts=1,use_retained=True,
                    claim_creator_payments=claims.append)
            solve.assert_not_called()
            self.assertEqual(accepted['state'],'MEMPOOL_ACCEPTED')
            self.assertEqual(len(self.calls),1)
            self.assertEqual(claims,[(self.identifier,)])
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
            self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_epoch_headroom_reserves_and_claims_only_the_fitting_ready_prefix(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        raw_size,=self.profile._db.execute('SELECT length(wire) FROM protocol_work WHERE identifier=?',
            (self.identifier,)).fetchone()
        budget=LiveWorkBudget(None)
        self.engine.node.work_budget=budget
        rate=budget.submission_transport_rate()
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        window=producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)
        first_with_envelope=producer.wire.work_submission_staging_bytes(raw_size)
        headroom=(min(3*10**9,period*10**9//3)+producer.submission_claim_reserve_ns(period)
            +producer.submission_wire_time_ns(first_with_envelope,rate))
        time.time_ns.return_value=window['epoch_end_ns']-headroom
        claims=[]
        with patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
            result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(reserve.call_args.args[0],(len(self.calls[0][1]),))
        self.assertEqual(claims,[(self.identifier,)])
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))

    def test_no_room_for_exact_submission_waits_before_credit_or_protected_claim(self):
        budget=LiveWorkBudget(None)
        self.engine.node.work_budget=budget
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        window=producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)
        time.time_ns.return_value=window['epoch_end_ns']-min(3*10**9,period*10**9//3)
        before_broadcast=Mock()
        with patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
            result=self.engine.submit_pending(self.key,exact_block=self.identifier,before_broadcast=before_broadcast)
        self.assertEqual((result['state'],result['reason']),('WAIT_FOR_CERTIFIED_WORK_WINDOW','EPOCH_HEADROOM'))
        self.assertEqual(result['next_epoch_start_ns'],window['epoch_end_ns'])
        reserve.assert_not_called()
        before_broadcast.assert_not_called()
        self.assertEqual(self.calls,[])
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_immutable_core_above_full_epoch_budget_stays_unsent(self):
        budget=LiveWorkBudget(None)
        self.engine.node.work_budget=budget
        with patch.object(budget,'submission_transport_rate',return_value=1), \
                patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
            result=self.engine.submit_pending(self.key,exact_block=self.identifier)
        self.assertEqual(result['state'],'WORK_EXCEEDS_RESOURCE_BUDGET')
        reserve.assert_not_called()
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_retained_head_survives_adaptive_staging_reduction_and_waits_for_credit(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        budget=LiveWorkBudget(None)
        budget._frame_bytes=128
        budget.configure({'overall':20})
        budget.observe_submission(320,1_000_000_000,1_000_000_000)
        self.assertEqual(budget.staging_limit(),128)
        self.assertEqual(budget.staging_limit(protected_bytes=10000),10000)
        self.engine.node.work_budget=budget
        claims=[]
        budget._credit=0
        with patch.object(time,'monotonic',return_value=budget._updated_at):
            wait=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
        self.assertEqual(wait['state'],'WAITING_FOR_RESOURCE_BUDGET')
        self.assertEqual(self.calls,[])
        self.assertEqual(claims,[])
        budget._updated_at-=10000/budget.submission_rate()
        result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(claims,[(self.identifier,)])
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        budget.configure({'ram':1})
        self.assertEqual(budget.reserve_submission_prefix((1024*1024,),protected_head=True),
            (0,'WORK_EXCEEDS_RESOURCE_BUDGET'))

    def test_exact_local_payment_checks_work_before_reading_the_live_window(self):
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_SINGLE_BROADCAST_CORE_REQUIRED'):
            self.engine.submit_pending(self.key,exact_block='a'*64)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'UNSENT')
        events=[]
        verify_work=self.engine._verified_retained_work
        reconcile=self.engine.reconcile
        def checked_work(*args,**kwargs):
            events.append('retained');return verify_work(*args,**kwargs)
        def certified(*args,**kwargs):
            events.append('certified');return reconcile(*args,**kwargs)
        with patch.object(self.engine,'_verified_retained_work',side_effect=checked_work), \
                patch.object(self.engine,'reconcile',side_effect=certified):
            result=self.engine.submit_pending(self.key,exact_block=self.identifier)
        self.assertEqual(events,['retained','certified'])
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(result['blocks'],1);self.assertEqual(len(self.calls),1)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'ATTEMPTED')

    def test_lifecycle_change_after_protected_claim_remains_consumed_without_rpc(self):
        active=[True];original=self.engine._save
        def save(*args,**kwargs):
            value=original(*args,**kwargs)
            if args[0]['broadcast'].get(self.identifier)=='ATTEMPTED':active[0]=False
            return value
        def check():
            if not active[0]:raise ValueError('GG_PROTOCOL_CODEC_EPOCH_CHANGED')
        with patch.object(self.engine,'_save',side_effect=save):
            with self.assertRaisesRegex(ValueError,'CODEC_EPOCH_CHANGED'):self.engine.submit_pending(self.key,check=check)
        self.assertEqual(self.calls,[]);self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])

    def test_expiring_during_protected_claim_leaves_no_transport_or_retry(self):
        clock=[producer.time.time_ns()]
        budget=LiveWorkBudget(None)
        self.engine.node.work_budget=budget
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        window=producer.assess_work_window(self.packet,self.pin,now_ns=clock[0],submission=True)
        last_unbudgeted_instant=window['epoch_end_ns']-min(3*10**9,period*10**9//3)
        original=self.engine._save

        def save(*args,**kwargs):
            result=original(*args,**kwargs)
            if args[0]['broadcast'].get(self.identifier)=='ATTEMPTED':
                clock[0]=last_unbudgeted_instant
                self.assertTrue(producer.assess_work_window(self.packet,self.pin,now_ns=clock[0],submission=True)['ready'])
            return result

        with patch.object(self.engine,'_save',side_effect=save), \
                patch.object(producer.time,'time_ns',side_effect=lambda:clock[0]):
            with self.assertRaisesRegex(ValueError,'BROADCAST_WINDOW_EXPIRED_AFTER_CLAIM'):
                self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])

    def test_claim_reserve_defers_without_writing_either_attempt_marker(self):
        now=producer.time.time_ns()
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        window=producer.assess_work_window(self.packet,self.pin,now_ns=now,submission=True)
        headroom=window['required_epoch_headroom_ns']+producer.submission_claim_reserve_ns(period)
        time.time_ns.return_value=window['epoch_end_ns']-headroom+1
        self.assertTrue(producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)['ready'])
        callback=Mock()
        with patch.object(self.engine,'_save',wraps=self.engine._save) as save:
            result=self.engine.submit_pending(self.key,exact_block=self.identifier,before_broadcast=callback)
        self.assertEqual((result['state'],result['reason']),('WAIT_FOR_CERTIFIED_WORK_WINDOW','EPOCH_HEADROOM'))
        save.assert_not_called()
        callback.assert_not_called()
        self.assertEqual(self.calls,[])
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        time.time_ns.return_value=now
        result=self.engine.submit_pending(self.key,exact_block=self.identifier,before_broadcast=callback)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        callback.assert_called_once_with()
        self.assertEqual(len(self.calls),1)

    def test_local_transport_setup_exhausting_window_leaves_exact_original_unsent(self):
        now=producer.time.time_ns()
        node=self.engine.node
        window=producer.assess_work_window(self.packet,self.pin,now_ns=now,submission=True)
        callback=Mock();wallet_claim=Mock()
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'network':20})
        budget._credit=budget.staging_limit()
        credit=budget._credit
        node._node={'process':Mock(poll=Mock(return_value=None))}
        node._connection=None
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(3)
            node.rpc_port=listener.getsockname()[1]
            with closing(http.client.HTTPConnection('127.0.0.1',node.rpc_port,timeout=3)) as connection:
                connect=connection.connect
                def delay_after_connect():
                    connect()
                    self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                    self.assertEqual(budget._credit,credit)
                    producer.time.time_ns.return_value=window['epoch_end_ns']-1
                with patch.object(node,'_rpc',OwnedProtocolNode._rpc.__get__(node)), \
                        patch.object(node,'_start_cancelled',return_value=False), \
                        patch.object(node,'_owned',return_value=True), \
                        patch.object(node,'_unchanged'), \
                        patch.object(connection,'connect',side_effect=delay_after_connect), \
                        patch.object(http.client,'HTTPConnection',return_value=connection):
                    result=self.engine.submit_pending(self.key,before_broadcast=callback,claim_creator_payments=wallet_claim)
                peer,_=listener.accept()
                with peer:
                    peer.settimeout(3)
                    self.assertEqual(peer.recv(1),b'')
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(budget._credit,credit)
        callback.assert_not_called();wallet_claim.assert_not_called();self.assertEqual(self.calls,[])
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        producer.time.time_ns.return_value=now
        self.assertEqual(self.engine.submit_pending(self.key,before_broadcast=callback,
            claim_creator_payments=wallet_claim)['state'],'MEMPOOL_ACCEPTED')
        callback.assert_called_once_with();wallet_claim.assert_called_once_with((self.identifier,))
        self.assertEqual(len(self.calls),1)

    def test_setup_timeout_preserves_the_unstarted_attempt(self):
        callback=Mock()
        observer=Mock()
        node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        budget.configure({'network':20})
        budget._credit=budget.staging_limit()
        credit=budget._credit
        with patch.object(node,'_rpc',side_effect=TimeoutError('PUBLIC connection timeout')), \
                self.engine.verified_work_scope(observe_submission=observer):
            with self.assertRaises(TimeoutError) as error:
                self.engine.submit_pending(self.key,before_broadcast=callback)
        self.assertIs(type(error.exception),TimeoutError)
        observer.assert_called_once()
        phase,event=observer.call_args.args
        self.assertEqual(phase,'SUBMISSION_RPC')
        self.assertEqual(event['state'],'NOT_RELEASED')
        self.assertEqual(event['prepared_blocks'],1)
        self.assertGreaterEqual(event['elapsed_ns'],0)
        callback.assert_not_called();self.assertEqual(self.calls,[])
        self.assertEqual(budget._credit,credit)
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_submission_phase_samples_separate_durable_claim_from_rpc_response(self):
        outer=Mock();observer=Mock(side_effect=RuntimeError('PUBLIC unavailable observer'))
        clock=[100]
        def claim_wallet(identifiers):
            self.assertEqual(identifiers,(self.identifier,))
            clock[0]+=17
        def send(method,request,*,before_post):
            clock[0]+=43
            before_post()
            observer.assert_not_called()
            self.calls.append((method,request))
            clock[0]+=29
            return {'code':0}
        with patch.object(producer.time,'monotonic_ns',side_effect=lambda:clock[0]), \
                patch.object(self.engine.node,'_rpc',side_effect=send), \
                self.engine.verified_work_scope(observe_submission=outer):
            with self.engine.verified_work_scope(reuse_existing=True,observe_submission=observer):
                result=self.engine.submit_pending(self.key,claim_creator_payments=claim_wallet)
            self.assertIs(self.engine._work_verification['observe_submission'],outer)
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)
        outer.assert_not_called()
        self.assertIsNone(self.engine._work_verification)
        self.assertEqual([call.args for call in observer.call_args_list],[
            ('JOURNAL_CLAIM',{'state':'COMPLETED','elapsed_ns':17,'prepared_blocks':1}),
            ('SUBMISSION_RPC',{'state':'COMPLETED','elapsed_ns':29,'prepared_blocks':1})])

    def test_response_timeout_phase_reports_after_journal_claim_and_post_release(self):
        observer=Mock()
        send=self.engine.node._rpc
        def timeout(*args,**kwargs):
            send(*args,**kwargs)
            raise TimeoutError('PUBLIC response timeout')
        with patch.object(self.engine.node,'_rpc',side_effect=timeout), \
                self.engine.verified_work_scope(observe_submission=observer), \
                self.assertRaises(producer.BroadcastResponseTimeout):
            self.engine.submit_pending(self.key)
        self.assertEqual([(name,result['state']) for (name,result),_ in observer.call_args_list],
            [('JOURNAL_CLAIM','COMPLETED'),('SUBMISSION_RPC','RESPONSE_TIMEOUT')])
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_lifecycle_check_keeps_existing_multi_core_batch_capacity(self):
        second=self.engine.produce(self.key,[])['block'];self.engine.mine(second,attempts=1)
        checks=[];result=self.engine.submit_pending(self.key,check=lambda:checks.append(True))
        self.assertEqual(result['state'],'MEMPOOL_ACCEPTED');self.assertEqual(result['blocks'],2)
        self.assertEqual(len(self.calls),1);self.assertEqual(len(producer.unpack(self.calls[0][1])['blocks']),2)
        self.assertGreaterEqual(len(checks),2)
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][self.identifier],'ATTEMPTED')
        self.assertEqual(self.profile._meta['protocol_producer']['broadcast'][second],'ATTEMPTED')

    def test_current_work_stops_the_sendable_prefix_at_the_first_stale_successor(self):
        second=self.engine.produce(self.key,[])['block']
        third=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(second,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        current=deepcopy(self.packet)
        current['state']['height']=12
        current['signed_header']['header']['height']='13'
        current['state']['protocol'].update(work_anchor_height='9',work_anchor_root='d'*64)
        self.packet=current
        claims=[]
        self.assertEqual(self.engine.mine(third,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
        self.assertEqual((result['state'],result['blocks']),('STALE_WORK_NOT_BROADCAST',0))
        self.assertEqual(self.calls,[])
        self.assertEqual(claims,[])

        self.assertEqual(self.engine.mine(self.identifier,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        result=self.engine.submit_pending(self.key,claim_creator_payments=claims.append)
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(claims,[(self.identifier,)])
        self.assertEqual(len(self.calls),1)
        sent=producer.unpack(self.calls[0][1])['blocks']
        self.assertEqual(len(sent),1)
        block=producer.unpack(base64.b64decode(sent[0]))
        self.assertEqual(producer.pack({'body':block['body'],'signature':block['signature']}),self.original)
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(second,'UNSENT'),(third,'UNSENT')))

    def test_all_new_batch_cores_share_one_reconciliation_and_retain_parent_order(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        node=self.engine.node
        node._node={'process':None};node._tip=(21,'f'*64);node._fault=''
        node._status=lambda:{'sync_info':{'catching_up':False,'latest_block_height':'21','latest_block_hash':'f'*64}}
        node.check_broadcast_ready=OwnedProtocolNode.check_broadcast_ready.__get__(node)
        sender=public_key(900);recipient=public_key(901).pubkey().hex()
        payments=[]
        for nonce in range(8):
            body=protocol.quote_payment(self.pin['genesis'],self.pin['genesis_hash'],
                sender.pubkey().hex(),recipient,'1',nonce)
            payments.append({'body':body,'signature':sender.sign_message(producer.pack(body)).hex()})
        with self.engine.verified_work_scope(),patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as checked:
            self.engine.reconcile(self.key)
            batch=self.engine.produce_batch(self.key,payments,4,core_sizes=(3,1,4))
        self.assertEqual(checked.call_count,1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),tuple((item['block'],'UNSENT') for item in batch))
        parent=self.identifier
        for item,expected in zip(batch,(payments[:3],payments[3:4],payments[4:]),strict=True):
            original=self.engine.original(item['block'])
            decoded=producer.unpack(original)
            self.assertEqual(producer.pack(decoded),original)
            body=decoded['body']
            self.assertEqual(body['parents'],[parent]);self.assertEqual(body['payments'],expected)
            self.assertEqual(body['payment_root'],producer.wire.payment_root(expected))
            parent=item['block']
        self.assertEqual(self.calls,[])

    def test_batch_staging_reconciles_the_moved_head_before_signing(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        node=self.engine.node
        node._node={'process':None};node._tip=(21,'f'*64);node._fault=''
        node._status=lambda:{'sync_info':{'catching_up':False,
            'latest_block_height':str(node._tip[0]),'latest_block_hash':node._tip[1]}}
        node.check_broadcast_ready=OwnedProtocolNode.check_broadcast_ready.__get__(node)
        sender=public_key(900);recipient=public_key(901).pubkey().hex()
        body=protocol.quote_payment(self.pin['genesis'],self.pin['genesis_hash'],sender.pubkey().hex(),recipient,'1',0)
        payment={'body':body,'signature':sender.sign_message(producer.pack(body)).hex()}
        with self.engine.verified_work_scope(),patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as checked:
            self.engine.reconcile(self.key)
            self.packet['state']['height']=21
            self.packet['signed_header']['header']['height']='22'
            node._tip=(22,'f'*64)
            batch=self.engine.produce_batch(self.key,[payment],1)
        self.assertEqual(checked.call_count,2)
        identifier=batch[0]['block']
        self.assertEqual(self.engine.pending_broadcasts(self.key),((identifier,'UNSENT'),))
        saved=self.profile._db.execute('SELECT c.packet FROM protocol_cores p JOIN protocol_contexts c ON c.identifier=p.context_hash WHERE p.identifier=?',
            (identifier,)).fetchone()[0]
        self.assertEqual(producer.unpack(saved)['packet']['state']['height'],21)
        self.assertEqual(producer.unpack(self.engine.original(identifier))['body']['payments'],[payment])
        self.assertEqual(self.calls,[])

    def test_protected_scope_reuses_core_authentication_without_sharing_mutable_data(self):
        with patch.object(producer,'decode_core',wraps=producer.decode_core) as decode:
            with self.engine.verified_work_scope():
                raw,first=self.engine._verified_original(self.identifier)
                position=self.engine._verified_position(self.identifier)
                first['body']['rank']='999'
                second_raw,second=self.engine._verified_original(self.identifier)
                self.assertEqual((raw,second_raw),(self.original,self.original))
                self.assertEqual(second,producer.unpack(self.original))
                self.assertEqual(position.rank,int(second['body']['rank']))
                decode.assert_called_once()
                with patch.object(producer,'unpack',side_effect=AssertionError('cached original bytes decoded again')):
                    self.assertEqual(self.engine.original(self.identifier),self.original)

                other_anchor=deepcopy(self.engine.anchor)
                other_anchor['genesis_hash']='f'*64
                with patch.object(self.engine,'anchor',other_anchor):
                    with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CORE'):
                        self.engine._verified_original(self.identifier)
                self.assertEqual(decode.call_count,2)

            self.assertEqual(self.engine.original(self.identifier),self.original)
            self.assertEqual(decode.call_count,3)

    def test_protected_scope_checks_stored_bytes_again_on_every_read(self):
        with self.engine.verified_work_scope():
            self.engine._verified_original(self.identifier)
            self.profile._db.execute('UPDATE protocol_cores SET core=? WHERE identifier=?',
                (self.original[:-1]+b' ',self.identifier))
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ORIGINAL_CHANGED'):
                self.engine._verified_original(self.identifier)
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_ORIGINAL_CHANGED'):
                self.engine.original(self.identifier)

    def test_mining_prefix_reuses_proof_only_at_the_same_native_head(self):
        second = self.engine.produce(self.key, [])['block']
        third = self.engine.produce(self.key, [])['block']
        node = self.engine.node
        node._node = {'process': None}
        node._tip = (11, 'f' * 64)
        node._fault = ''
        node._status = lambda: {'sync_info': {'catching_up': False,
            'latest_block_height': str(node._tip[0]), 'latest_block_hash': node._tip[1],
            'latest_block_time': self.packet['signed_header']['header']['time']}}
        node.check_broadcast_ready = OwnedProtocolNode.check_broadcast_ready.__get__(node)

        with self.engine.verified_work_scope(), patch.object(self.engine, 'reconcile', wraps=self.engine.reconcile) as reconcile:
            for identifier in (self.identifier, second):
                self.assertEqual(self.engine.mine(identifier, attempts=1)['state'], 'DURABLE_NETWORK_WORK')
            self.assertEqual(reconcile.call_count, 1)
            self.packet['state']['height'] = 11
            self.packet['signed_header']['header']['height'] = '12'
            node._tip = (12, 'f' * 64)
            self.assertEqual(self.engine.mine(third, attempts=1)['state'], 'DURABLE_NETWORK_WORK')
            self.assertEqual(reconcile.call_count, 2)
            result = self.engine.submit_pending(self.key)
            self.assertEqual(reconcile.call_count, 2)

        self.assertEqual(result['state'], 'MEMPOOL_ACCEPTED')
        self.assertEqual(result['blocks'], 3)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            tuple((identifier, 'ATTEMPTED') for identifier in (self.identifier, second, third)))

    def test_same_certified_prefix_keeps_already_reserved_work_time(self):
        from tests.test_protocol_integrated_profiles import originals
        payments=producer.wire.decode_payment_document(originals(self.pin,count=2),self.pin)
        second=self.engine.produce(self.key,payments)['block']
        self.engine.node._node={'process':None}
        self.engine.node.work_budget=LiveWorkBudget(None)
        started=time.time_ns()
        window=producer.assess_work_window(self.packet,self.pin,now_ns=started,submission=True)
        with self.engine.verified_work_scope(), patch.object(producer.time,'monotonic_ns',return_value=1_000_000_000) as clock:
            first=self.engine.mine(self.identifier,attempts=1)
            self.assertEqual(first['state'],'DURABLE_NETWORK_WORK')
            time.time_ns.return_value=window['epoch_end_ns']-4_000_000_000
            clock.return_value=2_000_000_000
            self.assertEqual(self.engine.mine(second,attempts=1,prefix_wire_bytes=first['encoded_wire_bytes'])['state'],
                             'DURABLE_NETWORK_WORK')
            clock.return_value=2_100_000_000
            claimed=[]
            result=self.engine.submit_pending(self.key,claim_creator_payments=claimed.append)
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',2))
        self.assertEqual(claimed,[(self.identifier,second)])
        self.assertEqual(len(self.calls),1)

    def test_refreshed_certificate_does_not_inherit_an_old_work_reservation(self):
        self.engine.node._node={'process':None}
        started=time.time_ns()
        window=producer.assess_work_window(self.packet,self.pin,now_ns=started,submission=True)
        with self.engine.verified_work_scope(), patch.object(producer.time,'monotonic_ns',return_value=1_000_000_000) as clock:
            self.assertEqual(self.engine.mine(self.identifier,attempts=1)['state'],'DURABLE_NETWORK_WORK')
            self.packet['state']['height']=11
            self.packet['signed_header']['header']['height']='12'
            time.time_ns.return_value=window['epoch_end_ns']-4_000_000_000
            clock.return_value=2_100_000_000
            with patch.object(self.engine.node,'check_broadcast_ready',side_effect=lambda **options:options['expected_head'][1][0]==12):
                result=self.engine.submit_pending(self.key)
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(result['reason'],'EPOCH_HEADROOM')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(self.calls,[])

    def test_elapsed_epoch_margin_before_claim_keeps_original_unsent(self):
        now=int(self.packet['state']['protocol']['time_ns'])
        period=int(self.pin['genesis']['protocol']['economics']['epoch_seconds'])
        def delayed_ready(**kwargs):
            time.time_ns.return_value=now+(period//2)*10**9-500_000_000
            return True
        with patch.object(self.engine.node,'check_broadcast_ready',side_effect=delayed_ready):
            result=self.engine.submit_pending(self.key)
        self.assertEqual(result['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(result['reason'],'EPOCH_HEADROOM')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.cold()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        time.time_ns.return_value=now
        self.assertEqual(self.engine.submit_pending(self.key)['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)

    def test_native_head_closes_work_window_before_claim_without_blocking_normal_advance(self):
        node=self.engine.node;node._tip=(11,'f'*64);node._fault=''
        node._node={'process':None}
        node.check_broadcast_ready=OwnedProtocolNode.check_broadcast_ready.__get__(node)
        window=producer.assess_work_window(self.packet,self.pin,now_ns=time.time_ns(),submission=True)
        header_time=self.packet['signed_header']['header']['time']
        end=datetime.fromtimestamp(window['epoch_end_ns']//10**9,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        sync={'catching_up':False,'latest_block_hash':'e'*64}
        node._status=Mock(return_value={'sync_info':sync})
        budget=LiveWorkBudget(None);node.work_budget=budget
        callback=Mock()

        with patch.object(budget,'reserve_submission_prefix',wraps=budget.reserve_submission_prefix) as reserve:
            for height,observed in ((11,header_time),(10,header_time),(12,end),
                    (window['rotation_height'],header_time),(12,'invalid')):
                with self.subTest(height=height,observed=observed):
                    sync.update(latest_block_height=str(height),latest_block_time=observed)
                    result=self.engine.submit_pending(self.key,before_broadcast=callback)
                    self.assertEqual(result['state'],'STALE_WORK_NOT_BROADCAST')
                    self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                    self.assertEqual(self.engine.original(self.identifier),self.original)
            reserve.assert_not_called();callback.assert_not_called();self.assertEqual(self.calls,[])
            sync.update(latest_block_height='12',latest_block_time=header_time)
            self.assertEqual(self.engine.submit_pending(self.key,before_broadcast=callback)['state'],'MEMPOOL_ACCEPTED')
            reserve.assert_called_once();callback.assert_called_once()
        self.assertEqual(node._tip,(11,'f'*64))
        self.assertEqual(len(self.calls),1)
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(len(self.calls),1)

    def test_uncertain_transport_outcome_stays_consumed_after_cold_open(self):
        def failed_transport(method,request,*,before_post):
            before_post();self.calls.append((method,request));raise OSError('PUBLIC lost response')
        self.engine.node._rpc=failed_transport
        with self.assertRaises(OSError):self.engine.submit_pending(self.key)
        self.assertEqual(len(self.calls),1)
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(len(self.calls),1)

    def test_concurrent_producer_instances_share_one_protected_attempt(self):
        second=self.bind(self.profile);barrier=threading.Barrier(2);outcomes=[]
        def submit(engine):
            barrier.wait()
            try:outcomes.append(engine.submit_pending(self.key)['state'])
            except ValueError as error:outcomes.append(str(error))
        threads=[threading.Thread(target=submit,args=(engine,)) for engine in (self.engine,second)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(3)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertCountEqual(outcomes,['MEMPOOL_ACCEPTED','GG_PROTOCOL_BROADCAST_ALREADY_ATTEMPTED'])
        self.assertEqual(len(self.calls),1)

    def test_failed_protected_commit_cannot_send_and_reopen_is_still_first_attempt(self):
        with patch.object(self.profile,'_commit',side_effect=OSError('PUBLIC commit failure')):
            with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])
        self.cold()
        self.assertEqual(self.engine.submit_pending(self.key)['state'],'MEMPOOL_ACCEPTED')
        self.assertEqual(len(self.calls),1)
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(len(self.calls),1)

    def test_lost_protected_commit_ack_preserves_consumed_marker_without_any_post(self):
        commit=self.profile._commit
        def lost_commit_reply():commit();raise OSError('PUBLIC lost commit acknowledgement')
        with patch.object(self.profile,'_commit',side_effect=lost_commit_reply):
            with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])
        self.cold()
        with self.assertRaisesRegex(ValueError,'BROADCAST_ALREADY_ATTEMPTED'):
            self.engine.submit_pending(self.key)
        self.assertEqual(self.calls,[])

    def test_legacy_pending_migrates_only_to_unknown_without_resetting_core_or_genesis(self):
        legacy=deepcopy(self.profile._meta['protocol_producer'])
        legacy['schema']=producer.LEGACY_SCHEMA;legacy.pop('broadcast')
        self.engine._save(legacy);self.cold()
        state=self.profile._meta['protocol_producer']
        self.assertEqual(state['schema'],producer.SCHEMA)
        self.assertEqual(state['broadcast'],{self.identifier:'LEGACY_UNKNOWN'})
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(state['anchor'],self.pin)
        with self.assertRaisesRegex(ValueError,'BROADCAST_REVIEW_REQUIRED'):
            self.engine.submit_pending(self.key)
        with self.assertRaisesRegex(ValueError,'BROADCAST_REVIEW_REQUIRED'):
            self.engine.mine(self.identifier,attempts=1)
        self.assertEqual(self.calls,[])

    def test_authenticated_v2_record_missing_pending_marker_is_rejected_on_cold_open(self):
        changed=deepcopy(self.profile._meta['protocol_producer']);changed['broadcast']={}
        self.engine._save(changed);self.profile.close()
        with self.assertRaisesRegex(ValueError,'BROADCAST_STORE'):nodes.NodeProfile.open('GuardOwner')
        self.assertEqual(self.calls,[])

    def test_corrupt_legacy_history_is_rejected_before_migration(self):
        changed=deepcopy(self.profile._meta['protocol_producer'])
        changed['schema']=producer.LEGACY_SCHEMA;changed.pop('broadcast');changed['head']['digest']='0'*64
        self.engine._save(changed);self.profile.close()
        with self.assertRaisesRegex(ValueError,'SIGNING_HEAD'):nodes.NodeProfile.open('GuardOwner')
        self.assertEqual(self.calls,[])

    def test_guard_retirement_requires_sdk_selected_head_and_never_resends_retired_core(self):
        self.engine.submit_pending(self.key)
        core=producer.unpack(self.original)
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.engine.reconcile(self.key)
        state=self.profile._meta['protocol_producer']
        self.assertEqual(state['broadcast'],{});self.assertEqual(state['work'],{})
        row=self.profile._db.execute('SELECT wire_hash,wire_bytes,core FROM protocol_cores WHERE identifier=?',(self.identifier,)).fetchone()
        self.assertEqual(row,(hashlib.sha256(self.original).hexdigest(),len(self.original),None))
        self.assertEqual(self.engine.submit_pending(self.key)['state'],'NO_READY_WORK')
        self.assertEqual(len(self.calls),1)
        self.cold();self.assertEqual(self.profile._meta['protocol_producer']['broadcast'],{})

    def test_recent_foreign_certified_parent_survives_cold_open_and_work(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        self.packet['state']['protocol']['work_anchor_height']='19'
        self.packet['state']['financial_dag']['blocks']='11'
        parent='a'*64
        foreign={**deepcopy(self.packet),'financial_block':{
            'context':{'block_hash':parent,'order_index':'6'},
            'creator':{'key':public_key(811).pubkey().hex(),'rank':'4'}}}
        self.engine.node._remember_certified_parent(foreign)
        stale=deepcopy(foreign)
        stale['financial_block']['context'].update(block_hash='d'*64,order_index='4')
        self.engine.node._remember_certified_parent(stale)
        self_proof=deepcopy(foreign)
        self_proof['financial_block']['context'].update(block_hash=self.identifier,order_index='11')
        self_proof['financial_block']['creator']['key']=self.key
        self.engine.node._remember_certified_parent(self_proof)
        later=deepcopy(self.packet)
        later['state']['financial_dag']['blocks']='13'
        self.assertIsNone(self.engine.node.preferred_parent(later,self.key,self.identifier))

        first=self.engine.produce(self.key,[])['block']
        original=self.engine.original(first)
        body=producer.unpack(original)['body']
        self.assertEqual(body['parents'],sorted([parent,self.identifier]))
        self.assertEqual(body['rank'],'5')
        second=self.engine.produce(self.key,[])['block']
        self.assertEqual(producer.unpack(self.engine.original(second))['body']['parents'],[first])
        self.assertEqual(producer.unpack(self.engine.original(second))['body']['rank'],'6')
        self.cold()
        self.assertEqual(self.engine.original(first),original)
        self.assertEqual(self.engine.mine(first,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        self.assertEqual(self.engine.mine(second,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        self.cold()
        self.assertEqual(self.engine.original(first),original)
        self.assertEqual(self.calls,[])


if __name__=='__main__':unittest.main()
