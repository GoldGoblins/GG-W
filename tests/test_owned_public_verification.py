"""Owned public verifier policy tests, NOT SDK/certificate acceptance.

Profiles/SQLite/leases are real disposable fixtures. Native Popen, native
containment, framed SDK results and LIGHT readiness are declared lifecycle /
cryptographic seams. No installed executable, network or user profile opens.
"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import inspect
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend import gg_owned_public_verification as owned
from backend import gg_node_store as nodes, gg_observer_profile as observers
from backend import portable_wallet_vault as vault
from backend import gg_native_pipe_lifecycle as pipes
from backend.gg_protocol_light import LightProtocolNode
from backend.gg_native_resources import LOW
from backend.gg_node_store import pack, unpack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_durable_node_store import configuration
from tests.test_protocol_integrated_profiles import public_protocol_pin
from tests.test_financial_general_clients import public_key


def transition(epoch):
    return {'state': {'protocol': {'pending_committee': {'next': {'epoch': str(epoch)}}}}}


class _Input:
    def __init__(self, process):
        self.process, self.closed, self.fail_close = process, False, False
    def write(self, raw):
        p = self.process
        if not p.contained:
            raise AssertionError('stdin handed off before containment')
        length = struct.unpack('>I', raw[:4])[0]
        if length != len(raw)-4:
            raise AssertionError('framing')
        value = unpack(raw[4:]);p.actions.append(value['action'])
        if p.block_verify and value['action'] == 'verify':
            p.entered.set()
            return len(raw)
        result = {'ok': True}
        if value['action'] == 'transition':
            result['epoch'] = value['transition']['state']['protocol']['pending_committee']['next']['epoch']
        if value['action'] == 'verify':
            proof = value['proof']
            result['result'] = dict(verified=True, schema='gg.consensus.proof-result.v1',
                chain_id=proof['genesis']['chain_id'], state_height=proof['state']['height'],
                certificate_height=proof['state']['height']+1, state_root=proof['state']['state_root'],
                validator_count=4, voting_power_total='4', quorum_voting_power_required='3',
                quorum_required=None,
                committee_trust_scope='PINNED_GENESIS_AND_PRECEDING_COMMITTEE_QUORUM_CERTIFICATES')
            if p.bad_root:
                result['result']['state_root'] = '0'*64
        encoded = pack(result)
        with p.condition:
            p.output.extend(struct.pack('>I',len(encoded))+encoded)
            p.condition.notify_all()
        return len(raw)
    def flush(self):
        pass
    def close(self):
        if self.fail_close:
            raise OSError('PUBLIC simulated pipe close failure')
        self.closed = True


class _Output:
    def __init__(self, process):
        self.process, self.closed, self.fail_close = process, False, False
    def read(self, length):
        p = self.process
        with p.condition:
            while not p.output and p.returncode is None:
                p.condition.wait(.1)
            raw = bytes(p.output[:length]);del p.output[:length]
            return raw
    def close(self):
        if self.fail_close:
            raise OSError('PUBLIC simulated pipe close failure')
        self.closed = True


class _Process:
    def __init__(self):
        self.returncode = None
        self.condition = threading.Condition()
        self.output = bytearray()
        self.actions = []
        self.contained = self.block_verify = self.bad_root = False
        self.entered = threading.Event()
        self.stdin, self.stdout = _Input(self), _Output(self)
    def poll(self):
        return self.returncode
    def kill(self):
        with self.condition:
            self.returncode = 1
            self.condition.notify_all()


class _Lease:
    def __init__(self):
        self.closed = self.fail = False
    def close(self):
        if self.fail:
            raise RuntimeError('PUBLIC simulated leaf close failure')
        self.closed = True


def _hook_function():
    """Execute the proposed single hook in RAM, preserving real result checks."""
    if getattr(owned.native._verify_public,'_owned_public_verification_v1',False) is True:
        return owned.native._verify_public
    source = inspect.getsource(owned.native._verify_public)
    old = "    if public:\n        from backend.gg_committee_history import history\n"
    new = ("    from backend.gg_owned_public_verification import current\n"
           "    context = current()\n"
           "    if context is not None:\n"
           "        payload = json.loads(raw)\n"
           "        verified = context._verify_owned(payload, binary, stamp)\n"
           "    elif public:\n        from backend.gg_committee_history import history\n")
    if old not in source:
        raise AssertionError('Unapplied hook source changed; review the fixture seam')
    namespace = owned.native.__dict__.copy()
    exec(compile(source.replace(old,new,1), '<proposed-owned-public-hook>', 'exec'),namespace)
    function = namespace['_verify_public']
    function._owned_public_verification_v1 = True
    return function


class OwnedPublicVerificationTests(unittest.TestCase):
    @contextmanager
    def fixture(self):
        with tempfile.TemporaryDirectory(prefix='gg-owned-public-fixture-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget, ExitStack() as stack:
                root = budget.path
                stack.enter_context(patch.object(nodes,'ROOT',root/'nodes'))
                stack.enter_context(patch.object(observers,'ROOT',root/'observers'))
                stack.enter_context(patch.object(owned.history,'ROOT',root/'history'))
                stack.enter_context(vault.session('PUBLIC owned verifier fixture password'))
                owner = nodes.NodeProfile.create('Owner',configuration())
                stack.callback(owner.close)
                profile = observers.ObserverProfile.create_for_protocol('Light',owner,public_protocol_pin(),label='Public verification fixture')
                stack.callback(profile.close)
                binary = root/'PUBLIC-verifier';binary.write_bytes(b'PUBLIC fake executable: never launched')
                info = binary.stat();stamp = (info.st_size,info.st_mtime_ns)
                node = LightProtocolNode(profile,owner,{'host':'127.0.0.1','port':50123,'server_key':public_key(900).pubkey().hex()},binary=binary,stamp=stamp)
                light_process = _Process()
                transport = SimpleNamespace(process=light_process)
                node._transport = transport
                node._node = {'process':light_process}
                # Explicit ready seam: no encrypted transport/node is started.
                stack.enter_context(patch.object(node,'process_ready',return_value=True))
                processes, leases, contexts = [], [], []
                def spawn(*args,**kwargs):
                    self.assertEqual(args[0],[str(binary),'verify-stream'])
                    process = _Process();processes.append(process);return process
                def contain(process, selected_owner, *, resources):
                    self.assertIs(selected_owner,owner);self.assertEqual(resources,LOW)
                    self.assertEqual(process.actions,[])
                    process.contained = True
                    lease = _Lease();leases.append(lease);return lease
                def terminal(process):
                    return process.returncode is not None
                def wait(process,timeout):
                    if not terminal(process):
                        raise subprocess.TimeoutExpired('PUBLIC lifecycle seam',timeout)
                    return process.returncode
                stack.enter_context(patch.object(owned.subprocess,'Popen',side_effect=spawn))
                stack.enter_context(patch.object(owned,'contain_owned_native',side_effect=contain))
                stack.enter_context(patch.object(owned.termination,'process_terminal',side_effect=terminal))
                stack.enter_context(patch.object(owned.termination,'wait_process_terminal',side_effect=wait))
                stack.enter_context(patch.object(owned.history,'_NativeStream',side_effect=AssertionError('UNOWNED stream forbidden')))
                stack.enter_context(patch.object(owned.history,'history',side_effect=AssertionError('GLOBAL cache forbidden')))
                def create(seconds=2,cancel=None,check=lambda:None):
                    context = owned.OwnedPublicVerification(node,deadline=time.monotonic()+seconds,
                        cancel=threading.Event() if cancel is None else cancel,check=check)
                    contexts.append(context);return context
                case = SimpleNamespace(root=root,owner=owner,profile=profile,node=node,binary=binary,
                    stamp=stamp,processes=processes,leases=leases,contexts=contexts,create=create,
                    pin=deepcopy(node.anchor))
                try:
                    yield case
                finally:
                    for context in contexts:
                        context.request_stop()
                    for process in processes:
                        process.kill();process.stdin.fail_close=process.stdout.fail_close=False
                    for lease in leases:
                        lease.fail=False
                    until=time.monotonic()+1
                    while True:
                        try:
                            for context in contexts:context.close()
                            pipes.COMMITTEE_STREAM_INIT.retire();pipes.COMMITTEE_CONTEXT_INIT.retire()
                            break
                        except pipes.NativePipeStopPending:
                            if time.monotonic()>=until:raise
                            time.sleep(.005)
                    profile.close();owner.close()
                    self.assertTrue(all(process.returncode is not None for process in processes))
                    self.assertTrue(all(lease.closed for lease in leases))
                    budget.check_budget()

    def proof(self,case,epoch=0):
        return dict(schema='gg.consensus.proof.v1',**deepcopy(case.pin),signed_header={},
            state={'height':7,'state_root':'b'*64,'protocol':{'committee':{'epoch':str(epoch)},'pending_committee':None}})

    def test_fresh_contained_init_and_owned_profiles_no_global_cache(self):
        with self.fixture() as case:
            context=case.create()
            self.assertEqual(case.processes[0].actions,['init'])
            self.assertEqual(context.epoch,0)
            self.assertIn(context,case.owner._native_pipe_resources)
            self.assertIn(context,case.profile._native_pipe_resources)
            self.assertIs(context._owners[0],case.owner)
            self.assertIs(context._owners[1],case.profile)

    def test_absent_hook_never_silently_uses_legacy_verifier(self):
        with self.fixture() as case:
            context=case.create()
            with patch.object(owned.native._verify_public,'_owned_public_verification_v1',False,create=True):
                with self.assertRaisesRegex(ValueError,'HOOK_REQUIRED'):
                    with context.activated():self.fail('absent hook was accepted')
            with self.assertRaisesRegex(ValueError,'VERIFIER_REQUIRED'):owned.current(required=True)

    def test_proposed_hook_keeps_real_outer_result_checks_and_restores_scope(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create();proof=self.proof(case)
            result=context.verify(proof)
            self.assertEqual(result['state_height'],7)
            self.assertIsNone(owned.current())
            case.processes[0].bad_root=True
            with self.assertRaisesRegex(ValueError,'CERTIFICATE_INVALID'):context.verify(proof)

    def test_historical_stream_is_also_contained_and_replays_from_genesis(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create();context.append(transition(1));context.append(transition(2))
            context.verify(self.proof(case,1))
            self.assertEqual(case.processes[1].actions,['init','transition','verify'])
            context.verify(self.proof(case,0))
            self.assertEqual(case.processes[2].actions,['init','verify'])
            self.assertEqual(sum(p.poll() is None for p in case.processes),2)
            self.assertTrue(case.leases[1].closed)
            self.assertEqual(context.epoch,2)

    def test_new_context_reauthenticates_all_original_disk_transitions(self):
        with self.fixture() as case:
            context=case.create();context.append(transition(1));context.append(transition(2))
            until=time.monotonic()+.5
            while True:
                try:context.close();break
                except pipes.NativePipeStopPending:
                    if time.monotonic()>=until:raise
                    time.sleep(.005)
            reopened=case.create()
            self.assertEqual(reopened.epoch,2)
            self.assertEqual(case.processes[-1].actions,['init','transition','transition'])

    def test_pin_binary_profile_and_transport_epoch_changes_fail_closed(self):
        with self.fixture() as case:
            context=case.create();node=case.node
            for field,new in [('_node',{'process':node._node['process']}),('_transport',object()),
                              ('anchor',deepcopy(node.anchor)),('_stamp',(1,2))]:
                previous=getattr(node,field);setattr(node,field,new)
                try:
                    with self.subTest(field=field),self.assertRaises(ValueError):context.check()
                finally:setattr(node,field,previous)
            previous=case.profile._db;case.profile._db=object()
            try:
                with self.assertRaisesRegex(ValueError,'PROFILE_CHANGED'):context.check()
            finally:case.profile._db=previous
            case.binary.write_bytes(b'PUBLIC changed bytes')
            with self.assertRaisesRegex(ValueError,'BINARY_CHANGED'):context.check()

    def test_foreign_proof_or_executable_never_enters_sdk(self):
        with self.fixture() as case:
            context=case.create();proof=self.proof(case);proof['genesis_hash']='0'*64
            with self.assertRaisesRegex(ValueError,'PROOF_BINDING'):context._verify_owned(proof,case.binary,case.stamp)
            self.assertEqual(case.processes[0].actions,['init'])

    def test_caller_cancel_interrupts_blocked_native_read_with_same_deadline(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            cancel=threading.Event();context=case.create(cancel=cancel);p=case.processes[0];p.block_verify=True
            failures=[]
            def run():
                try:context.verify(self.proof(case))
                except Exception as error:failures.append(error)
            thread=threading.Thread(target=run);thread.start();self.assertTrue(p.entered.wait(.5))
            started=time.monotonic();cancel.set();thread.join(.5)
            self.assertFalse(thread.is_alive());self.assertLess(time.monotonic()-started,.4)
            self.assertTrue(failures);self.assertIsNotNone(p.poll())

    def test_absolute_deadline_interrupts_blocked_native_read_without_six_second_reset(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=.12);case.processes[0].block_verify=True
            started=time.monotonic()
            with self.assertRaises(ValueError):context.verify(self.proof(case))
            self.assertLess(time.monotonic()-started,.5)
            with self.assertRaises(AttributeError):context.deadline=time.monotonic()+60

    def test_busy_close_is_nonblocking_and_owner_cannot_close_database_early(self):
        with self.fixture() as case:
            context=case.create();held=threading.Event();release=threading.Event()
            def hold():
                with context._lock:held.set();release.wait(1)
            thread=threading.Thread(target=hold);thread.start();self.assertTrue(held.wait(.5))
            try:
                started=time.monotonic()
                with self.assertRaises(pipes.NativePipeStopPending):context.close()
                self.assertLess(time.monotonic()-started,.1)
                database,lease=case.owner._db,case.owner._lease
                with self.assertRaises(pipes.NativePipeStopPending):case.owner.close()
                self.assertIs(case.owner._db,database);self.assertEqual(case.owner._lease,lease)
                self.assertFalse(context._resource_retired)
            finally:release.set();thread.join(.5)

    def test_leaf_and_pipe_failure_retain_exact_resource_until_successful_close(self):
        with self.fixture() as case:
            context=case.create();lease=case.leases[0];lease.fail=True
            with self.assertRaises(pipes.NativePipeStopPending):context.close()
            self.assertFalse(context._resource_retired);self.assertFalse(case.processes[0].stdin.closed)
            lease.fail=False;case.processes[0].stdout.fail_close=True
            with self.assertRaises(pipes.NativePipeStopPending):context.close()
            self.assertTrue(case.processes[0].stdin.closed);self.assertFalse(context._resource_retired)

    def test_disk_lock_wait_has_one_absolute_deadline_and_retains_failed_construction(self):
        with self.fixture() as case:
            root=case.root/'history'/case.pin['genesis_hash'];root.mkdir(parents=True)
            path=root/'history.lock';path.write_bytes(b'0')
            with path.open('r+b') as held:
                owned.file_locks.flock(held,owned.file_locks.LOCK_EX|owned.file_locks.LOCK_NB)
                started=time.monotonic()
                with self.assertRaises((ValueError,pipes.NativePipeStopPending)):
                    case.create(seconds=.1)
                self.assertLess(time.monotonic()-started,.5)
            self.assertTrue(all(p.poll() is not None for p in case.processes))

    def test_no_more_than_original_sixty_seconds_or_nonowned_light(self):
        with self.fixture() as case:
            for deadline in (float('nan'),float('inf'),time.monotonic()+61,time.monotonic()-1):
                with self.subTest(deadline=deadline),self.assertRaises(ValueError):
                    owned.OwnedPublicVerification(case.node,deadline=deadline,cancel=threading.Event(),check=lambda:None)
            with self.assertRaisesRegex(ValueError,'OWNED_PUBLIC_LIGHT_REQUIRED'):
                owned.OwnedPublicVerification(SimpleNamespace(),deadline=time.monotonic()+1,cancel=threading.Event(),check=lambda:None)
            self.assertEqual(case.processes,[])

    def test_callback_cannot_replace_verified_proof_transition_or_pin_aliases(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            flag=[False];proof=self.proof(case);record=transition(1)
            def check():
                if flag[0]:
                    proof['state']['height']=999
                    record['state']['protocol']['pending_committee']['next']['epoch']='99'
            context=case.create(check=check)
            pin=context.pin;pin['genesis']['chain_id']='PUBLIC altered copy'
            self.assertNotEqual(pin,context.pin)
            with context.activated():
                flag[0]=True
                result=owned.native._verify_public(proof,case.binary,case.stamp)
            self.assertEqual(result['state_height'],7)
            self.assertEqual(proof['state']['height'],999)
            record=transition(1)
            context.append(record)
            self.assertEqual(context.transition(1)['state']['protocol']['pending_committee']['next']['epoch'],'1')
            self.assertEqual(record['state']['protocol']['pending_committee']['next']['epoch'],'99')

    def test_reentrant_callback_rejected_before_any_interleaved_stream_request(self):
        with self.fixture() as case:
            reference=[None]
            def check():
                if reference[0] is not None:reference[0].refresh()
            context=case.create(check=check);reference[0]=context
            before=list(case.processes[0].actions)
            with self.assertRaisesRegex(ValueError,'REENTRANT'):context.refresh()
            self.assertEqual(case.processes[0].actions,before)

    def test_containment_failure_never_hands_off_init_or_releases_live_owner_early(self):
        with self.fixture() as case,patch.object(owned,'contain_owned_native',side_effect=ValueError('PUBLIC containment refused')):
            with self.assertRaises((ValueError,pipes.NativePipeStopPending)):
                case.create()
            self.assertEqual(len(case.processes),1)
            self.assertEqual(case.processes[0].actions,[])
            self.assertIsNotNone(case.processes[0].poll())

    def test_concurrent_calls_do_not_interleave_and_share_the_original_deadline(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=.16);process=case.processes[0];process.block_verify=True
            failures=[]
            def verify():
                try:context.verify(self.proof(case))
                except Exception as error:failures.append(error)
            first=threading.Thread(target=verify);second=threading.Thread(target=verify)
            first.start();self.assertTrue(process.entered.wait(.3));second.start()
            first.join(.5);second.join(.5)
            self.assertFalse(first.is_alive());self.assertFalse(second.is_alive())
            self.assertEqual(process.actions,['init','verify'])
            self.assertEqual(len(failures),2)

    def test_disk_replay_checks_the_absolute_deadline_between_every_record(self):
        with self.fixture() as case:
            root=case.root/'history'/case.pin['genesis_hash'];root.mkdir(parents=True)
            for epoch in range(1,6):(root/(str(epoch).zfill(10)+'.json')).write_bytes(pack(transition(epoch)))
            original=owned._OwnedStream.call
            def delayed(stream,action,**values):
                if action=='transition':time.sleep(.035)
                return original(stream,action,**values)
            started=time.monotonic()
            with patch.object(owned._OwnedStream,'call',delayed),self.assertRaises((ValueError,pipes.NativePipeStopPending)):
                case.create(seconds=.08)
            self.assertLess(time.monotonic()-started,.4)
            self.assertLess(case.processes[0].actions.count('transition'),5)

    def test_delayed_containment_timeout_keeps_exact_thread_owners_and_no_init(self):
        with self.fixture() as case:
            entered,release=threading.Event(),threading.Event();late=_Lease()
            def contain(process,owner,*,resources):
                entered.set();release.wait(1);process.contained=True;return late
            try:
                with patch.object(owned,'contain_owned_native',side_effect=contain):
                    started=time.monotonic()
                    with self.assertRaises(pipes.NativePipeStopPending):case.create(seconds=.08)
                self.assertLess(time.monotonic()-started,.4)
                self.assertTrue(entered.is_set())
                stream=pipes.COMMITTEE_STREAM_INIT.owner
                self.assertIs(stream.process,case.processes[0]);self.assertTrue(stream._contain_thread.is_alive())
                self.assertEqual(stream.process.actions,[])
                with self.assertRaises(pipes.NativePipeStopPending):case.create()
                self.assertEqual(len(case.processes),1)
                database=case.owner._db
                with self.assertRaises(pipes.NativePipeStopPending):case.owner.close()
                self.assertIs(case.owner._db,database)
            finally:release.set()
            stream._contain_thread.join(.5)
            self.assertFalse(stream._contain_thread.is_alive());self.assertTrue(late.closed)
            self.assertEqual(stream.process.actions,[])

    def test_delayed_containment_cancellation_never_uses_late_success(self):
        with self.fixture() as case:
            cancel,release=threading.Event(),threading.Event();late=_Lease()
            def contain(process,owner,*,resources):
                release.wait(1);process.contained=True;return late
            timer=threading.Timer(.08,cancel.set);timer.start()
            try:
                with patch.object(owned,'contain_owned_native',side_effect=contain):
                    started=time.monotonic()
                    with self.assertRaises(pipes.NativePipeStopPending):case.create(cancel=cancel)
                self.assertLess(time.monotonic()-started,.4)
                stream=pipes.COMMITTEE_STREAM_INIT.owner
                self.assertEqual(stream.process.actions,[])
                self.assertIs(stream.owner.owner,case.owner)
                self.assertIs(stream.owner.profile,case.profile)
            finally:release.set();timer.cancel();timer.join(.5)
            stream._contain_thread.join(.5)
            self.assertTrue(late.closed);self.assertEqual(stream.process.actions,[])

    def test_late_containment_leaf_cleanup_failure_retains_retry_duty(self):
        with self.fixture() as case:
            release=threading.Event();late=_Lease();late.fail=True
            def contain(process,owner,*,resources):
                release.wait(1);process.contained=True;return late
            try:
                with patch.object(owned,'contain_owned_native',side_effect=contain):
                    with self.assertRaises(pipes.NativePipeStopPending):case.create(seconds=.06)
                stream=pipes.COMMITTEE_STREAM_INIT.owner
            finally:release.set()
            stream._contain_thread.join(.5)
            self.assertIs(stream.lease,late);self.assertFalse(late.closed)
            with self.assertRaises(pipes.NativePipeStopPending):stream.owner.close()
            self.assertFalse(stream.owner._resource_retired)
            self.assertEqual(stream.process.actions,[])
            late.fail=False
            stream.owner.close()
            self.assertTrue(late.closed);self.assertTrue(stream.owner._resource_retired)

    def test_containment_thread_start_failure_does_not_leak_an_unclosable_descriptor(self):
        with self.fixture() as case:
            original=threading.Thread.start
            def start(thread):
                if thread.name=='GG-owned-public-verifier-containment':
                    raise RuntimeError('PUBLIC thread creation failure')
                return original(thread)
            with patch.object(threading.Thread,'start',start),self.assertRaises((RuntimeError,pipes.NativePipeStopPending)):
                case.create()
            self.assertEqual(case.processes[0].actions,[])
            self.assertIsNotNone(case.processes[0].poll())

    def test_proposed_hook_without_explicit_context_retains_legacy_public_dispatch(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create();proof=self.proof(case)
            expected=context.verify(proof)
            cached=SimpleNamespace(verify=Mock(return_value=expected))
            with patch.object(owned.history,'history',return_value=cached) as old:
                self.assertEqual(owned.native._verify_public(proof,case.binary,case.stamp),expected)
                old.assert_called_once_with(case.pin,case.binary,case.stamp)
                cached.verify.assert_called_once_with(proof)
            self.assertEqual(len(case.processes),1)

    def test_explicit_context_never_falls_back_to_unowned_legacy_process(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create();proof=self.proof(case);proof['genesis']['schema']='gg.native.genesis.v6'
            with patch.object(pipes.LEGACY_VERIFY,'run',side_effect=AssertionError('legacy fallback forbidden')):
                with context.activated(),self.assertRaisesRegex(ValueError,'PROOF_BINDING'):
                    owned.native._verify_public(proof,case.binary,case.stamp)
            self.assertEqual(case.processes[0].actions,['init'])

    def test_repeated_historical_slot_rejection_publishes_no_descriptor(self):
        @contextmanager
        def busy(*args,**kwargs):
            raise ValueError('GG_NATIVE_PIPE_CONSTRUCTION_BUSY')
            yield
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);context.append(transition(1))
            with patch.object(pipes.COMMITTEE_STREAM_INIT,'construction',busy):
                for _ in range(8):
                    with self.assertRaisesRegex(ValueError,'CONSTRUCTION_BUSY'):context.verify(self.proof(case,0))
                    self.assertEqual(len(context._streams),1)
            self.assertEqual(len(case.processes),1)

    def test_repeated_historical_popen_failure_prunes_only_completed_empty_duties(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);context.append(transition(1));failed=[]
            def unavailable(*args,**kwargs):
                failed.append(context._streams[-1])
                raise OSError('PUBLIC spawn unavailable')
            with patch.object(owned.subprocess,'Popen',side_effect=unavailable):
                for _ in range(8):
                    with self.assertRaises(OSError):context.verify(self.proof(case,0))
                    self.assertEqual(len(context._streams),1)
            self.assertEqual(len(failed),8)
            for stream in failed:
                self.assertTrue(stream._retired);self.assertTrue(stream._terminal);self.assertTrue(stream._leaf_closed)
                self.assertIsNone(stream.process);self.assertIsNone(stream._contain_thread)
            self.assertIsNone(pipes.COMMITTEE_STREAM_INIT.owner)

    def test_repeated_historical_containment_failure_prunes_terminal_descriptors(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);context.append(transition(1));failed=[]
            def unavailable(*args,**kwargs):
                failed.append(context._streams[-1])
                raise ValueError('PUBLIC containment unavailable')
            with patch.object(owned,'contain_owned_native',side_effect=unavailable):
                for _ in range(8):
                    with self.assertRaises(ValueError):context.verify(self.proof(case,0))
                    self.assertEqual(len(context._streams),1)
            for stream in failed:
                self.assertTrue(stream._retired);self.assertTrue(stream._terminal);self.assertTrue(stream._leaf_closed)
                self.assertFalse(stream._contain_thread.is_alive())
                self.assertEqual(stream._pipe_index,2)
                self.assertTrue(stream.process.stdin.closed);self.assertTrue(stream.process.stdout.closed)
            self.assertEqual(sum(p.poll() is None for p in case.processes),1)

    def test_repeated_historical_replacement_has_only_two_retained_live_streams(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);context.append(transition(1));context.append(transition(2));retired=[]
            for _ in range(8):
                context.verify(self.proof(case,1));retired.append(context._historical)
                context.verify(self.proof(case,0))
                self.assertEqual(len(context._streams),2)
                self.assertEqual(sum(p.poll() is None for p in case.processes),2)
            for stream in retired:
                self.assertTrue(stream._retired);self.assertTrue(stream._terminal);self.assertTrue(stream._leaf_closed)
                self.assertFalse(stream._contain_thread.is_alive());self.assertEqual(stream._pipe_index,2)
                self.assertNotIn(stream,context._streams)

    def test_uncertain_kernel_terminal_retains_one_exact_attempt_and_blocks_replacement(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);context.append(transition(1));primary=case.processes[0]
            known_terminal=owned.termination.process_terminal;known_wait=owned.termination.wait_process_terminal
            def uncertain(process):
                return known_terminal(process) if process is primary else False
            def wait(process,timeout):
                if process is primary:return known_wait(process,timeout)
                raise subprocess.TimeoutExpired('PUBLIC terminal proof pending',timeout)
            with patch.object(owned,'contain_owned_native',side_effect=ValueError('PUBLIC refused')), \
                    patch.object(owned.termination,'process_terminal',side_effect=uncertain), \
                    patch.object(owned.termination,'wait_process_terminal',side_effect=wait):
                for _ in range(8):
                    with self.assertRaises(pipes.NativePipeStopPending):context.verify(self.proof(case,0))
                    self.assertEqual(len(context._streams),2);self.assertEqual(len(case.processes),2)
                pending=pipes.COMMITTEE_STREAM_INIT.owner
                self.assertIn(pending,context._streams);self.assertFalse(pending._retired)
                self.assertFalse(pending._terminal);self.assertEqual(pending._pipe_index,0)
                self.assertFalse(pending.process.stdin.closed)
            pending.close();pipes.COMMITTEE_STREAM_INIT.retire()
            self.assertTrue(pending._retired);self.assertEqual(len(context._streams),1)
            context.verify(self.proof(case,0))
            self.assertEqual(len(context._streams),2)

    def test_repeated_requests_use_single_owned_watcher_and_no_timer_threads(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=4);watcher=context._watcher
            with patch.object(threading,'Timer',side_effect=AssertionError('per-call timer forbidden')):
                for _ in range(16):context.verify(self.proof(case))
            self.assertIs(context._watcher,watcher);self.assertTrue(watcher.is_alive())
            self.assertEqual(len(context._streams),1)
            self.assertTrue(all(not stream._contain_thread.is_alive() for stream in context._streams))

    def test_existing_watcher_expires_native_call_before_context_deadline(self):
        with self.fixture() as case,patch.object(owned.native,'_verify_public',_hook_function()):
            context=case.create(seconds=2);stream=context._stream;process=case.processes[0];process.block_verify=True
            failures=[]
            def verify():
                try:context.verify(self.proof(case))
                except Exception as error:failures.append(error)
            thread=threading.Thread(target=verify);thread.start();self.assertTrue(process.entered.wait(.5))
            with stream._request_lock:stream._request=(object(),time.monotonic()-.1)
            thread.join(.5)
            self.assertFalse(thread.is_alive());self.assertTrue(failures)
            self.assertFalse(context._cancel.is_set());self.assertTrue(stream.closed)

    def test_cross_thread_close_cannot_prune_a_construction_before_popen_returns(self):
        with self.fixture() as case:
            original=owned.subprocess.Popen;entered,release=threading.Event(),threading.Event();failures=[]
            def late(*args,**kwargs):
                process=original(*args,**kwargs);entered.set();release.wait(1);return process
            def construct():
                try:case.create()
                except Exception as error:failures.append(error)
            with patch.object(owned.subprocess,'Popen',side_effect=late):
                thread=threading.Thread(target=construct);thread.start();self.assertTrue(entered.wait(.5))
                context=case.owner._native_pipe_resources[-1];stream=context._streams[-1]
                try:
                    with self.assertRaises(pipes.NativePipeStopPending):context.close()
                    self.assertFalse(context._resource_retired);self.assertFalse(stream._retired)
                    self.assertEqual(context._streams,(stream,));self.assertIsNone(stream.process)
                finally:release.set()
                thread.join(.5)
            self.assertFalse(thread.is_alive());self.assertTrue(failures)
            self.assertEqual(case.processes[0].actions,[])

    def test_context_and_slot_closers_cannot_skip_pending_stdout_close(self):
        with self.fixture() as case:
            context=case.create();stream=context._stream;process=stream.process
            entered,release=threading.Event(),threading.Event();failures=[]
            original=process.stdin.close
            def held_close():
                entered.set();release.wait(1);original()
            def close_context():
                try:context.close()
                except Exception as error:failures.append(error)
            # Explicit failed-construction slot seam: a retained exact stream
            # can be retired independently of its context operation lock.
            slot=pipes._ConstructionSlot();slot.owner=stream;slot._blocked=True;slot.owners=context._owners
            with patch.object(process.stdin,'close',side_effect=held_close) as closed:
                thread=threading.Thread(target=close_context);thread.start();self.assertTrue(entered.wait(.5))
                try:
                    started=time.monotonic()
                    with self.assertRaises(pipes.NativePipeStopPending):slot.retire()
                    self.assertLess(time.monotonic()-started,.1)
                    self.assertIs(slot.owner,stream);self.assertEqual(stream._pipe_index,0)
                    self.assertFalse(stream._retired);self.assertFalse(context._resource_retired)
                    self.assertIn(stream,context._streams);self.assertFalse(process.stdout.closed)
                    self.assertEqual(closed.call_count,1)
                finally:release.set();thread.join(.5)
            self.assertFalse(thread.is_alive());self.assertEqual(failures,[])
            self.assertEqual(stream._pipe_index,2);self.assertTrue(stream._retired)
            self.assertTrue(process.stdin.closed);self.assertTrue(process.stdout.closed)
            slot.retire();self.assertIsNone(slot.owner)


if __name__=='__main__':
    unittest.main()
