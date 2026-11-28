"""Finite producer waiting with real disposable signed originals and guards.

The certificate/registry and transport boundaries are explicit test seams from
the protected-broadcast fixture. No native node or live network is started.
These cases establish no-rebroadcast and worker lifecycle, not chain execution.
"""
from copy import deepcopy
from contextlib import contextmanager,nullcontext
import ctypes
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import subprocess
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protocol_runtime as runtime,gg_protocol_producer as producer
from backend import gg_opencl_sha256 as opencl
from backend.gg_consensus_process import BroadcastPreviouslySeen
from backend.gg_native_resources import LiveWorkBudget
from backend.gg_opencl_sha256 import GpuNonceSearch
from backend.gg_process_termination import process_terminal
from backend.platform_process import background_options
from tests import test_protocol_broadcast_guard as guard
from tests.test_protocol_integrated_profiles import originals


class GpuWorkerCancellationTests(unittest.TestCase):
    def test_cancel_retires_child_while_a_batch_is_pending(self):
        child_code = ('import sys,time\n'
                      'sys.stdout.buffer.write(b"\\x03\\x00\\x08Test GPU");sys.stdout.buffer.flush()\n'
                      'sys.stdin.buffer.read(1)\n'
                      'time.sleep(30)\n')
        lease=Mock()
        contain=Mock(return_value=lease)
        search=GpuNonceSearch(hybrid=True,contain=contain)
        sent=threading.Event()
        with subprocess.Popen([sys.executable,'-I','-B','-c',child_code],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                bufsize=0,**background_options()) as child:
            self.addCleanup(search.close)
            original=child.stdin
            class ObservedInput:
                def write(self,raw):
                    count=original.write(raw)
                    sent.set()
                    return count

                def close(self):original.close()

            child.stdin=ObservedInput()

            def check():
                if sent.is_set():raise ValueError('GG_PROTOCOL_WORK_STOPPED')

            def close_lease():
                self.assertTrue(process_terminal(child))

            lease.close.side_effect=close_lease
            with patch.object(search,'_spawn',return_value=child):
                with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STOPPED'), search:
                    search(b'public batch fixture',0,8,0,check)
            contain.assert_called_once_with(child)
            lease.close.assert_called_once_with()
            self.assertTrue(sent.is_set())
            self.assertTrue(process_terminal(child))


class GpuKernelProfilingTests(unittest.TestCase):
    def test_available_batch_uses_either_compute_budget_without_waiting(self):
        search=GpuNonceSearch(hybrid=True,percent=lambda:20,cpu_percent=lambda:20)
        search._last_batch_finished=100
        search._last_budget_seconds=.125
        search._last_cpu_finished=100
        search._last_cpu_seconds=.0625
        with patch('time.monotonic',return_value=100.125):
            self.assertEqual(search.available_batch(65536),(0,.125))
        with patch('time.monotonic',return_value=100.25):
            self.assertEqual(search.available_batch(65536),(opencl.MAX_BATCH,0))
            search.hybrid=False
            self.assertEqual(search.available_batch(65536),(0,.25))
        with patch('time.monotonic',return_value=100.5):
            self.assertEqual(search.available_batch(65536),(opencl.MAX_BATCH,0))
            search.hybrid=True
            self.assertEqual(search.available_batch(65536),(2*opencl.MAX_BATCH,0))
            search.percent=lambda:100
            self.assertEqual(search.available_batch(65536),(65536,0))

    def test_paced_batches_use_kernel_time_and_grow_without_skipping_nonces(self):
        from concurrent.futures import Future

        class InlineExecutor:
            def submit(self, work, *args):
                future=Future()
                future.set_result(work(*args))
                return future

        clock=[100.0]
        sends=[]
        search=GpuNonceSearch(percent=lambda:20)
        search.executor=InlineExecutor()

        def delay(seconds):clock[0]+=seconds

        def dispatch(header,start,count,target):
            sends.append((start,count,clock[0]))
            delay(.01)
            kernel_ns=1_000_000 if len(sends)==1 else None
            return None,kernel_ns

        with patch.object(search,'_candidate',side_effect=dispatch), \
                patch('time.monotonic',side_effect=lambda:clock[0]),patch('time.sleep',side_effect=delay):
            self.assertIsNone(search(b'public header',200,192,0,lambda:None))
            self.assertIsNone(search(b'next work',1000,1,0,lambda:None))
        self.assertEqual([(start,count) for start,count,_ in sends],[(200,64),(264,128),(1000,1)])
        self.assertAlmostEqual(sends[1][2]-sends[0][2],.014)
        self.assertAlmostEqual(sends[2][2]-sends[1][2],.05)
        self.assertEqual(search.measurement()['attempts'],193)
        self.assertEqual(search.measurement()['profiled_batches'],1)

    def test_hybrid_uses_gpu_cooldown_without_repeating_or_skipping_nonces(self):
        from concurrent.futures import Future

        class InlineExecutor:
            def submit(self,work,*args):
                future=Future()
                future.set_result(work(*args))
                return future

        clock=[100.0];thread_ns=[0];cpu=[];gpu=[]
        search=GpuNonceSearch(hybrid=True,percent=lambda:20,cpu_percent=lambda:20)
        search.executor=InlineExecutor()
        scan=search._search_cpu

        def delay(seconds):clock[0]+=seconds

        def thread_time_ns():
            thread_ns[0]+=100_000
            delay(.0001)
            return thread_ns[0]

        def cpu_batch(prefix,start,count,target):
            cpu.append((start,count,clock[0]))
            return scan(prefix,start,count,target)

        def gpu_batch(header,start,count,target):
            gpu.append((start,count,clock[0]))
            delay(.001)
            return None,1_000_000

        with patch.object(search,'_candidate',side_effect=gpu_batch), \
                patch.object(search,'_search_cpu',side_effect=cpu_batch), \
                patch('time.monotonic',side_effect=lambda:clock[0]),patch('time.sleep',side_effect=delay), \
                patch('time.thread_time_ns',side_effect=thread_time_ns):
            self.assertIsNone(search(b'public hybrid header',250,4096,0,lambda:None))

        self.assertGreaterEqual(len(gpu),2)
        first,second=gpu[:2]
        self.assertGreaterEqual(second[2]-first[2],.005-1e-9)
        self.assertTrue(any(first[2]+.0012<when<second[2] for _,_,when in cpu))
        self.assertEqual(sorted(nonce for start,count,_ in cpu+gpu for nonce in range(start,start+count)),
            list(range(250,4346)))
        totals=search.measurement()
        self.assertEqual(totals['cpu']['attempts'],sum(count for _,count,_ in cpu))
        self.assertEqual(totals['cpu']['thread_ns'],100_000*len(cpu))
        self.assertEqual(totals['attempts'],sum(count for _,count,_ in gpu))

    def test_cpu_match_finishes_inside_gpu_cooldown_without_a_new_dispatch(self):
        search=GpuNonceSearch(hybrid=True,percent=lambda:20,cpu_percent=lambda:20)
        search.executor=Mock()
        search._last_batch_finished=100
        search._last_budget_seconds=.001
        with patch('time.monotonic',return_value=100.001),patch('time.thread_time_ns',return_value=0):
            self.assertEqual(search(b'public tail',250,8,(1<<256)-1,lambda:None),250)
        search.executor.submit.assert_not_called()
        self.assertEqual(search.measurement()['cpu'],{'attempts':1,'thread_ns':None})

    def test_dispatch_releases_event_on_read_failure_and_missing_profile(self):
        for read_code,timing_code,expected in ((0,0,200),(0,-7,None),(-5,0,None)):
            with self.subTest(read_code=read_code,timing_code=timing_code):
                gpu=opencl.GpuSha256(profile_kernels=True)
                gpu._context,gpu._queue,gpu._kernel=1,2,3
                memories=iter((4,5));released=[]

                def enqueue(*args):
                    ctypes.cast(args[-1],ctypes.POINTER(ctypes.c_void_p))[0]=6
                    return 0

                def timing(event,field,size,target,returned_size):
                    self.assertEqual((event.value,size),(6,8))
                    ctypes.cast(target,ctypes.POINTER(ctypes.c_uint64))[0]={0x1282:1000,0x1283:1200}[field]
                    return timing_code

                gpu._api=SimpleNamespace(clCreateBuffer=lambda *_:next(memories),clSetKernelArg=lambda *_:0,
                    clEnqueueNDRangeKernel=enqueue,clEnqueueReadBuffer=lambda *_:read_code,
                    clGetEventProfilingInfo=timing,clReleaseEvent=lambda event:released.append(event.value),
                    clReleaseMemObject=lambda memory:released.append(memory))
                if read_code:
                    with self.assertRaisesRegex(RuntimeError,'GG_OPENCL_READ'):gpu.profiled_digests(b'header',0,1)
                else:
                    self.assertEqual(gpu.profiled_digests(b'header',0,1),(bytes(32),expected))
                self.assertEqual(released,[6,5,4])

    def test_child_options_keep_legacy_bytes_and_frame_profile_data(self):
        gpu=Mock(device_name='Test GPU')
        gpu.digests.return_value=bytes(32)
        gpu.profiled_digests.return_value=(bytes(32),123)
        scope=Mock();scope.__enter__=Mock(return_value=gpu);scope.__exit__=Mock()
        frame=opencl._BATCH.pack(1,7,1)+b'a'
        for profiled,expected in ((False,b'\x01'+bytes(32)),
                                  (True,b'\x02\x00\x08Test GPU'+(123).to_bytes(8,'big')+bytes(32))):
            with self.subTest(profiled=profiled):
                destination=BytesIO()
                with patch.object(opencl,'GpuSha256',return_value=scope) as instance, \
                     patch.object(opencl.sys,'stdin',SimpleNamespace(buffer=BytesIO(frame))), \
                     patch.object(opencl.sys,'stdout',SimpleNamespace(buffer=destination)):
                    opencl._serve_gpu(profile_kernels=profiled)
                instance.assert_called_once_with(profile_kernels=profiled)
                self.assertEqual(destination.getvalue(),expected)
        gpu.digests.assert_called_once_with(b'a',7,1)
        gpu.profiled_digests.assert_called_once_with(b'a',7,1)

    def test_compact_child_returns_only_a_bounded_match_and_profile_sample(self):
        gpu=Mock(device_name='Test GPU')
        gpu.search.side_effect=[(3,141),(-1,None)]
        scope=Mock();scope.__enter__=Mock(return_value=gpu);scope.__exit__=Mock()
        target=b'\x55'*32
        frame=opencl._SEARCH_BATCH.pack(1,7,10,target)+b'a'
        destination=BytesIO()
        with patch.object(opencl,'GpuSha256',return_value=scope) as instance, \
                patch.object(opencl.sys,'stdin',SimpleNamespace(buffer=BytesIO(frame*2))), \
                patch.object(opencl.sys,'stdout',SimpleNamespace(buffer=destination)):
            opencl._serve_gpu(compact_search=True)
        instance.assert_called_once_with(profile_kernels=True,compact_search=True)
        self.assertEqual(destination.getvalue(),b'\x03\x00\x08Test GPU'+opencl._SEARCH_RESULT.pack(141,3)
            +opencl._SEARCH_RESULT.pack(opencl._NO_KERNEL_SAMPLE,opencl._NO_MATCH))
        gpu.search.assert_called_with(b'a',7,10,target)

    def test_measurement_counts_completed_hashes_with_and_without_device_timing(self):
        from concurrent.futures import ThreadPoolExecutor

        search=GpuNonceSearch()
        self.assertEqual(search.measurement(),{'device':None,'kernel_ns':0,'attempts':0,
            'profiled_batches':0,'batches':0,'dispatch_ns':0})
        ready=b'\x03\x00\x08Test GPU'
        raw=ready+opencl._SEARCH_RESULT.pack(123,0)+opencl._SEARCH_RESULT.pack(opencl._NO_KERNEL_SAMPLE,0)
        search.process=SimpleNamespace(stdin=BytesIO(),stdout=BytesIO(raw))
        search.device_name=search._read_profile_ready()
        with ThreadPoolExecutor(max_workers=1) as executor:
            search.executor=executor
            for nonce in range(2):
                self.assertEqual(search(b'header',nonce,1,(1<<256)-1,lambda:None),nonce)
        result=search.measurement()
        self.assertGreater(result.pop('dispatch_ns'),0)
        self.assertEqual(result,{'device':'Test GPU','kernel_ns':123,'attempts':2,'profiled_batches':1,'batches':2})
        self.assertEqual(search.batch_count,2)
        self.assertGreater(search.active_seconds,0)

    def test_search_refuses_out_of_batch_and_incorrect_gpu_matches(self):
        from concurrent.futures import ThreadPoolExecutor

        search=GpuNonceSearch()
        with ThreadPoolExecutor(max_workers=1) as executor:
            search.executor=executor
            for invalid,code in ((2,'BATCH_INVALID'),(0,'DIGEST_MISMATCH')):
                reply=opencl._SEARCH_RESULT.pack(123,invalid)
                search.process=SimpleNamespace(stdin=BytesIO(),stdout=BytesIO(reply))
                with self.assertRaisesRegex(ValueError,code):search(b'header',0,1,0,lambda:None)


class ProducerProgressTests(unittest.TestCase):
    def test_mining_window_captures_worker_start_in_both_clock_domains(self):
        for before,after in ((1000,1005),(1005,1000)):
            with self.subTest(before=before,after=after):
                controller=runtime.ProtocolRuntime()
                controller.node=SimpleNamespace(_node=object())
                with patch.object(runtime.time,'time_ns',side_effect=[before,after]), \
                     patch.object(runtime,'monotonic_ns',return_value=300), \
                     patch.object(controller,'_mine_loop') as mine:
                    controller._mine('producer',120)
                mine.assert_called_once()
                result=controller._certified_mining_window.snapshot(300)
                self.assertEqual(result['started_monotonic_ns'],'300')
                self.assertEqual(result['start_utc_ns'],['1000','1005'] if before<after else None)

    def test_mining_interval_separates_unchanged_certified_counters_from_sampling_gaps(self):
        window=runtime.CertifiedMiningWindow(None,None,1_000_000_000,120)
        window.observe(900_000_000,99,500)
        window.observe(2_000_000_000,100,500)
        self.assertIsNone(window.snapshot(2_000_000_000)['applied_payments'])
        window.observe(2_000_000_000,105,600)
        window.observe(3_000_000_000,101,500)
        window.observe(5_000_000_000,101,500)
        window.observe(9_000_000_000,104,900)
        window.finished_ns=12_000_000_000
        window.observe(13_000_000_000,105,950)
        observed=window.snapshot(14_000_000_000)
        self.assertEqual((observed['state'],observed['requested_ms'],observed['elapsed_ms']),('FINISHED',120000,11000))
        self.assertEqual((observed['samples'],observed['payment_updates']), (4,1))
        self.assertEqual((observed['applied_payments'],observed['certified_blocks']),('400','4'))
        self.assertEqual(observed['sampled_ms'],7000)
        self.assertEqual(observed['largest_sample_gap_ms'],4000)
        self.assertEqual(observed['longest_unchanged_payments_ms'],3000)

    def test_scheduled_workers_share_the_end_even_with_release_and_gpu_startup_delays(self):
        start_ns=100*10**9
        for compute,release_delay in (('CPU',.625),('CPU_GPU',.125)):
            with self.subTest(compute=compute):
                controller=runtime.ProtocolRuntime()
                controller.node=SimpleNamespace(_node=object())
                clock=[100.+release_delay]
                steps=[]

                def wait(seconds):
                    clock[0]+=seconds
                    return False

                def iteration(*_):
                    steps.append(clock[0])
                    self.assertEqual(controller._mine_until,102.)
                    return None,.25,None,False

                def prime(compute, deadline, check):
                    self.assertEqual(deadline,102.)
                    clock[0]+=.75
                    return nullcontext(object())

                with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                        patch.object(runtime,'monotonic_ns',side_effect=lambda:round(clock[0]*10**9)), \
                        patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                        patch.object(controller,'_mine_iteration',side_effect=iteration), \
                        patch.object(controller,'_gpu_nonce_search',side_effect=prime) as gpu:
                    controller._mine('producer',2,False,compute=compute,scheduled_start_ns=start_ns)

                self.assertEqual(clock[0],102.)
                self.assertEqual(steps[0],100.+release_delay+(.75 if compute=='CPU_GPU' else 0.))
                self.assertTrue(all(stamp<102. for stamp in steps))
                self.assertEqual(gpu.call_count,int(compute=='CPU_GPU'))
                observed=controller._certified_mining_window.snapshot(104*10**9)
                self.assertEqual(observed['deadline_monotonic_ns'],str(102*10**9))
                self.assertEqual(observed['requested_ms'],2000)
                self.assertEqual(observed['elapsed_ms'],2000-round(release_delay*1000))

    def test_scheduled_worker_dispatched_after_its_start_tolerance_does_no_work(self):
        controller=runtime.ProtocolRuntime()
        controller.node=SimpleNamespace(_node=object())
        start_ns=100*10**9
        with patch.object(runtime,'monotonic_ns',return_value=start_ns+runtime._MINING_ARM_LATE_NS+1), \
                patch.object(controller,'_mine_loop') as mine,patch.object(controller,'_gpu_nonce_search') as gpu:
            controller._mine('producer',120,False,compute='CPU_GPU',scheduled_start_ns=start_ns)
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_MINING_START_MISSED')
        mine.assert_not_called()
        gpu.assert_not_called()

    def test_mining_queue_uses_both_gpu_limits_and_updates_during_work(self):
        for compute in ('GPU','CPU_GPU'):
            with self.subTest(compute=compute):
                controller=runtime.ProtocolRuntime()
                budget=LiveWorkBudget(None)
                controller.node=SimpleNamespace(_node={},work_budget=budget)
                budget.configure({'overall':20})

                def open_search(search):
                    self.assertNotIn('compute_ready',controller._certified_mining_window.startup)
                    return search

                def mine(*args,search):
                    self.assertIn('compute_ready',controller._certified_mining_window.startup)
                    self.assertEqual(search.hybrid,compute=='CPU_GPU')
                    self.assertEqual(search.percent(),20)
                    budget.configure({'gpu':50})
                    self.assertEqual(search.percent(),10)
                    budget.configure({'overall':1,'gpu':1})
                    self.assertEqual(search.percent(),.01)
                    self.assertAlmostEqual(search._budget_wait(search.percent(),10,.001,10),9.999)
                    budget.configure({'overall':100,'gpu':100})
                    self.assertEqual(search.percent(),100)

                with patch.object(GpuNonceSearch,'__enter__',autospec=True,side_effect=open_search), \
                        patch.object(GpuNonceSearch,'__exit__'), \
                        patch.object(runtime.native_resources,'_gpu_available',False), \
                        patch.object(controller,'_mine_loop',side_effect=mine) as mining:
                    controller._mine(None,5,compute=compute)
                mining.assert_called_once()
                self.assertFalse(budget.gpu_active)

    def test_gpu_observation_reports_own_queue_and_excludes_a_previous_node_epoch(self):
        controller=runtime.ProtocolRuntime()
        node=SimpleNamespace(_node={})
        measurement={'device':'Test GPU','kernel_ns':170_000_000,'attempts':2000,'batches':2,
                     'profiled_batches':2,'dispatch_ns':270_000_000,'cpu':{'attempts':150,'thread_ns':500_000}}
        search=Mock();search.measurement.return_value=measurement
        controller._gpu_work_window=(node,node._node,search,1000,1_000_001_000)
        work=controller._gpu_work_observation(node)
        self.assertEqual((work['queue_kernel_percent'],work['hashes_per_second'],work['state']),(17.0,2000,'FINISHED'))
        self.assertEqual(work['cpu'],{'attempts':150,'thread_ns':500_000,'hashes_per_second':150})
        measurement['kernel_ns']=40_000
        self.assertEqual(controller._gpu_work_observation(node)['queue_kernel_percent'],.004)
        measurement['profiled_batches']=1
        self.assertIsNone(controller._gpu_work_observation(node)['queue_kernel_percent'])
        node._node={}
        self.assertIsNone(controller._gpu_work_observation(node))

    def test_only_ready_opencl_keeps_gpu_controls_available_between_trials(self):
        for ready in (False, True):
            with self.subTest(ready=ready), patch.object(runtime.native_resources,'_gpu_available',False):
                controller=runtime.ProtocolRuntime()
                work=LiveWorkBudget(None)
                controller.node=SimpleNamespace(_node={},work_budget=work)
                ready_error=None if ready else ValueError('GG_OPENCL_DEVICE_REQUIRED')
                with patch.object(GpuNonceSearch,'__enter__',side_effect=ready_error), \
                        patch.object(GpuNonceSearch,'__exit__'), patch.object(controller,'_mine_loop') as mine:
                    controller._mine(None,5,compute='CPU_GPU')
                self.assertEqual(mine.call_count,int(ready))
                self.assertFalse(work.gpu_active)
                self.assertIs(work.snapshot()['supported']['gpu'],ready)

    def test_status_uses_a_bounded_projection_of_producer_decisions(self):
        controller=runtime.ProtocolRuntime()
        for count in range(72):
            controller._record_producer_progress('SUBMISSION_RESULT', {
                'state':'MEMPOOL_ACCEPTED','blocks':count,
                'reason':'Some remote message','document':'Not part of producer progress'})
        progress=controller.dispatch('protocol.status',{})['protocol_network']['producer_progress']
        self.assertEqual(progress['clock'],'LOCAL_MONOTONIC_NS')
        self.assertFalse(progress['payments_executed_asserted'])
        self.assertEqual(len(progress['events']),64)
        self.assertEqual([event['blocks'] for event in progress['events']],list(range(8,72)))
        self.assertTrue(all(set(event)=={'stage','state','blocks','monotonic_ns'} for event in progress['events']))
        progress['events'][0]['blocks']=0
        self.assertEqual(controller.snapshot()['protocol_network']['producer_progress']['events'][0]['blocks'],8)
        controller._reset_observation()
        self.assertEqual(controller.snapshot()['protocol_network']['producer_progress']['events'],[])


class MiningWaitTests(unittest.TestCase):
    setUp=guard.ProtectedBroadcastGuardTests.setUp
    bind=guard.ProtectedBroadcastGuardTests.bind
    cold=guard.ProtectedBroadcastGuardTests.cold

    def controller(self):
        controller=runtime.ProtocolRuntime();controller.owner=self.profile
        controller.node=self.engine.node;controller.producer=self.engine
        self.engine.node.process_ready=lambda:True
        controller._schedule_inbox=Mock();controller._fill_drain=Mock()
        return controller

    def run_ticks(self,controller,ticks,*,duration=5,on_wait=None,produce_empty=True,max_blocks=8):
        clock=[100.];waits=[];deadlines=[]
        def wait(seconds):
            waits.append(seconds);deadlines.append(controller._mine_until)
            if on_wait is not None:on_wait(len(waits))
            clock[0]+=seconds
            if len(waits)>=ticks:controller._mine_cancel.set();return True
            return False
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait):
            controller._mine(self.key,duration,produce_empty,max_blocks)
        self.assertIsNone(controller._mine_until)
        for index,seconds in enumerate(waits):
            self.assertAlmostEqual(seconds,min(.25,duration-index*.25))
        self.assertTrue(all(value==100.+duration for value in deadlines))
        return waits

    def test_queued_only_worker_does_no_empty_work_when_the_queue_is_empty(self):
        controller=self.controller()
        with patch.object(self.engine,'pending_broadcasts',return_value=()), \
                patch.object(self.engine,'mine') as mine, \
                patch.object(self.engine,'submit_pending') as submit, \
                patch.object(self.engine,'produce') as create, \
                patch.object(controller._mine_cancel,'wait',side_effect=(False,True)):
            controller._mine(self.key,5,False)
        mine.assert_not_called();submit.assert_not_called();create.assert_not_called()
        self.assertEqual(self.calls,[]);self.assertIsNone(controller._mine_until)

    def test_queued_only_worker_submits_the_existing_original_once(self):
        controller=self.controller()
        with patch.object(self.engine,'produce') as create:
            self.run_ticks(controller,3,produce_empty=False)
        create.assert_not_called();self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        events=controller._producer_events
        stages=[row['stage'] for row in events]
        expected=['STARTING','RETAINED_CORE_CHECK','RETAINED_WORK_CHECK','CREATOR_SELECTION_CHECK',
            'ACCOUNT_CLAIM_CHECK','PREPARING_WORK','WORK_RESULT','CHECKING_SUBMISSION',
            'JOURNAL_CLAIM','SUBMISSION_RPC','SUBMISSION_RESULT','WAITING_FOR_SELECTION','STOPPED']
        first_seen=list(dict.fromkeys(stages))
        self.assertEqual(first_seen,expected)
        self.assertEqual(events[stages.index('SUBMISSION_RESULT')]['state'],'MEMPOOL_ACCEPTED')
        for stage in ('RETAINED_CORE_CHECK','RETAINED_WORK_CHECK','CREATOR_SELECTION_CHECK',
                      'ACCOUNT_CLAIM_CHECK','WORK_RESULT','JOURNAL_CLAIM','SUBMISSION_RPC'):
            self.assertGreaterEqual(events[stages.index(stage)]['elapsed_ns'],0)
        stamps=[int(row['monotonic_ns']) for row in events]
        self.assertEqual(stamps,sorted(stamps))

    def test_dual_worker_submits_ready_core_while_other_slot_waits_for_next_epoch(self):
        self._exercise_dual_worker_waits(uses_anchor=False)

    def test_dual_worker_submits_ready_core_while_other_slot_waits_for_anchor(self):
        self._exercise_dual_worker_waits(uses_anchor=True)

    def test_dual_worker_waits_for_epoch_successor_without_rechecking_the_proof(self):
        controller=self.controller()
        node=controller.node
        node._node=object()
        clock=[100.]
        waiting_key='waiting-slot'
        steps=[];probes=[]
        hint={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'EPOCH_HEADROOM',
              'next_epoch_start_ns':runtime.time.time_ns(),'wait_after_certificate_height':11}
        stamp=self.packet['signed_header']['header']['time']
        iteration=controller._mine_iteration

        def observe(timeout):
            self.assertLessEqual(timeout,.05)
            self.assertFalse(controller._drain_lock._is_owned())
            self.assertFalse(node._lock._is_owned())
            self.assertEqual(len(self.calls),1)
            probes.append(clock[0])
            return {'catching_up':False,'latest_block_height':str(11+len(probes)),'latest_block_time':stamp}

        def step(node,key,produce_empty,max_blocks,search):
            steps.append((key,clock[0]))
            if key!=waiting_key:return iteration(node,key,produce_empty,max_blocks,search)
            return hint,.25,None,len(steps)>1

        def wait(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(node,'_work_head_observation',side_effect=observe), \
                patch.object(controller,'_mine_iteration',side_effect=step):
            controller._mine(((0,waiting_key),(1,self.key)),1,False)

        self.assertEqual(steps[:2],[(waiting_key,100.),(self.key,100.)])
        self.assertEqual(probes,[100.25,100.5])
        self.assertEqual([at for key,at in steps if key==waiting_key],[100.,100.5])
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def _exercise_dual_worker_waits(self,*,uses_anchor):
        controller=self.controller()
        clock=[100.]
        steps=[]
        check_step=controller._mine_iteration
        # Only the waiting slot is a scheduling seam. The other uses the
        # normal signed original, work verification and protected POST.
        waiting_key='waiting-slot'
        boundary=runtime.time.time_ns()+5*10**9
        status={'catching_up':False,'latest_block_height':'26','latest_block_time':self.packet['signed_header']['header']['time']}

        def step(node,key,produce_empty,max_blocks,search):
            steps.append((key,clock[0]))
            if key==waiting_key:
                controller._mine_wait='WAIT_FOR_CERTIFIED_WORK_WINDOW'
                outcome={'state':controller._mine_wait,'reason':'EPOCH_HEADROOM','next_epoch_start_ns':boundary}
                if uses_anchor:
                    outcome.update(reason='WORK_ANCHOR_HEADROOM',wait_until_certificate_height=42,wait_after_certificate_height=25)
                return outcome,.25,None,False
            return check_step(node,key,produce_empty,max_blocks,search)

        def wait(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller.node,'_work_head_observation',return_value=status) as probe, \
                patch.object(controller,'_mine_iteration',side_effect=step), \
                patch.object(self.engine,'produce') as produce:
            controller._mine(((0,waiting_key),(1,self.key)),1,False)
        produce.assert_not_called()
        self.assertEqual(steps[:2],[(waiting_key,100.),(self.key,100.)])
        self.assertEqual(sum(key==waiting_key for key,_ in steps),1)
        if uses_anchor:self.assertGreater(probe.call_count,1)
        else:probe.assert_not_called()
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        emitted=[event for event in controller._producer_events if event['stage']=='SUBMISSION_RESULT']
        self.assertEqual([(event['producer_slot'],event['state']) for event in emitted],[(1,'MEMPOOL_ACCEPTED')])
        self.assertEqual(controller._mine_slot_states['0']['state'],'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertIsNone(controller._mine_until)

    def test_dual_mine_command_binds_the_two_owned_keys_to_one_worker(self):
        controller=self.controller()
        slots=[0,1]
        keys=controller.owner.descriptor()['public_keys']
        with patch.object(runtime.threading,'Thread') as worker,patch.object(controller,'snapshot',return_value={}):
            for change in ({'producer_slots':[0,0]},{'producer_slots':[False,1]},
                    {'producer_slots':[0,2]},{'producer_slots':None},{'producer_slot':0}):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError,'GG_PROTOCOL_PRODUCER_SLOT'):
                    controller.dispatch('protocol.mine_start',{'producer_slots':slots,**change})
            worker.assert_not_called()
            controller.dispatch('protocol.mine_start',{'producer_slots':slots,'produce_empty':False,
                'compute':'CPU_GPU','duration_seconds':120})
        worker.assert_called_once()
        call=worker.call_args.kwargs
        self.assertEqual(call['target'],controller._mine)
        self.assertEqual(call['args'],(((0,keys[1]),(1,keys[2])),120,False,8,'CPU_GPU'))
        worker.return_value.start.assert_called_once()

    def test_shared_creator_preserves_reserved_relay_window_and_turns_at_verified_boundaries(self):
        self._exercise_shared_creator_boundary()

    def test_shared_wallet_turn_ignores_paused_inbox_on_the_other_slot(self):
        controller=self.controller()
        book=runtime.inbox.ProtocolInbox(self.profile,self.pin)
        other_key=self.profile.descriptor()['public_keys'][2]
        old_entry=book.accept(originals(self.pin,start=7,count=1),other_key)
        old_entry.pause(7)
        relay=book.accept(originals(self.pin,start=8,count=1),self.key)
        controller._inbox=book
        controller._mine_shared_key=self.key
        controller._mine_relay_scope=(0,self.key,(),(relay,))
        wallet=SimpleNamespace(name='Wallet',_lock=threading.RLock())
        controller.accounts[wallet.name]=wallet
        drain={'profile':wallet.name,'scoped_account':wallet,'issued':{}}
        controller._drains[self.key]=drain
        wait={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'ACCOUNT_PROOF_READ_TIMEOUT'}

        with patch.object(controller,'_schedule_inbox',runtime.ProtocolRuntime._schedule_inbox.__get__(controller)), \
                patch.object(controller.node,'selected_proof',side_effect=TimeoutError('unrelated inbox account')) as selected, \
                patch.object(controller,'_reconcile_creator_queue',return_value=(self.packet,self.record,())), \
                patch.object(controller,'_prepare_mining_drain',return_value=wait) as prepare:
            result,_,_,finished=controller._mine_iteration(controller.node,self.key,False,8,None)

        self.assertEqual(result,wait)
        self.assertFalse(finished)
        selected.assert_not_called()
        prepare.assert_called_once_with(self.key,check=controller._check_work,registry_proof=self.packet,pending=())
        self.assertEqual(old_entry._body['paused_nonce'],'7')
        self.assertEqual(controller._drains,{self.key:drain})
        self.assertEqual(controller._relayed_sources,{})
        self.assertEqual(self.calls,[])

    def test_shared_creator_checks_the_retained_wallet_core_before_switching_queues(self):
        core_id=self.identifier
        payment_document=producer.unpack(originals(self.pin,start=8,count=2))
        payments=payment_document['payments']
        sender=payments[0]['body']['sender']

        for rejected in (True,False):
            with self.subTest(rejected=rejected):
                controller=self.controller()
                controller._mine_shared_key=self.key
                wallet=SimpleNamespace(name='Wallet',_nonce=int,_account=10,
                    public_address=lambda:sender,remember_account=Mock())
                entry=SimpleNamespace(name='Relay',public_address=lambda:'relay',
                    _body={'document_hash':'relay','paused_nonce':None,'window':None})
                book=SimpleNamespace(entries={'relay':entry})
                scope=(0,self.key,(controller.node,object(),self.engine,book,object(),object(),object()),(entry,))
                drain={'profile':wallet.name,'scoped_account':wallet,'issued':{},'nonce_limit':12}
                previous=((core_id,'ATTEMPTED'),)
                summary={'transactions':2,'applied':1 if rejected else 2,'rejected':int(rejected)}

                def arrive_at_relay(*,reviewed):
                    self.assertEqual(reviewed,(self.key,(entry,)))
                    controller._drains[self.key]={'profile':entry.name,'issued':{}}
                    controller._mine_cancel.set()

                def unexpected_wallet_fill(*args,**kwargs):
                    controller._mine_cancel.set()
                    return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW'}

                with patch.object(controller,'_producer_work_scope',side_effect=lambda *a,**k:nullcontext()), \
                        patch.object(controller,'_check_inbox_mining'), \
                        patch.object(self.engine,'pending_broadcasts',return_value=previous), \
                        patch.object(self.engine,'_verified_original',return_value=(b'',{'body':{'payments':payments}})), \
                        patch.object(controller,'_reconcile_creator_queue',return_value=(self.packet,self.record,())), \
                        patch.object(controller,'_prepare_mining_drain',side_effect=unexpected_wallet_fill) as next_wallet, \
                        patch.object(runtime.payments,'_sender_witness',return_value=object()), \
                        patch.object(controller.node,'selected_verification',
                            return_value=({}, {'financial_block':{'summary':summary}})) as verify, \
                        patch.object(controller,'_schedule_inbox',side_effect=arrive_at_relay) as schedule:
                    controller._mine_shared_creator(self.key,5,False,8,relay_scope=scope,scoped_drain=drain)

                verify.assert_called_once_with('block',core_id,packet={name:self.packet[name] for name in runtime.protocol.BASE})
                next_wallet.assert_not_called()
                self.assertEqual(controller._mine_error,'GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW' if rejected else '')
                if rejected:
                    schedule.assert_not_called()
                    self.assertEqual(drain['issued'],{core_id:{'first':8,'last':9}})
                else:
                    schedule.assert_called_once_with(reviewed=(self.key,(entry,)))
                    self.assertEqual(drain['issued'],{})
                self.assertEqual(self.engine.original(self.identifier),self.original)
                self.assertEqual(self.calls,[])

    def test_common_start_dispatches_the_paid_worker_once_and_fails_closed(self):
        for outcome in ('released','cancelled','cancelled_at_release','another_native_process','missed',
                        'queue_depleted','empty_at_arm','empty_at_release','terminal_too_short','terminal_at_release'):
            with self.subTest(outcome=outcome):
                controller=self.controller()
                controller.node.role='VALIDATOR'
                controller.node._node={'process':object()}
                wallet=SimpleNamespace(name='Wallet')
                controller.accounts[wallet.name]=wallet
                wall=[runtime.time.time_ns()]
                mono=[100*10**9]
                start=wall[0]//10**6+1250
                delay=start*10**6-wall[0]
                if outcome in ('released','terminal_too_short'):
                    cutoff=mono[0]+delay+120*10**9
                    controller.terminal_session_deadline_ns=cutoff+(outcome=='released')
                waiting=threading.Event()
                release=threading.Event()

                def wait(seconds):
                    self.assertEqual(seconds,delay/10**9)
                    waiting.set()
                    release.wait(3)
                    return controller._mine_cancel.is_set()

                def account_source(*_):
                    if outcome=='cancelled_at_release' and mono[0]>100*10**9:
                        controller._mine_cancel.set()
                    return wallet,'12'

                args={'producer_slot':0,'account_profile':wallet.name,'account_nonce_limit':'12',
                    'produce_empty':False,'compute':'CPU','duration_seconds':120,'start_at_unix_ms':start}
                def queue_at_current_certificate(*_,**_options):
                    released=mono[0]>100*10**9
                    if outcome=='empty_at_arm' or outcome=='empty_at_release' and released:
                        return {'account_eligible_payments':0}
                    return {'account_eligible_payments':9 if outcome=='queue_depleted' and released else 12}
                if outcome in ('released','queue_depleted'):args['minimum_account_payments']=10
                with patch.object(runtime.time,'time_ns',side_effect=lambda:wall[0]), \
                        patch.object(runtime,'monotonic_ns',side_effect=lambda:mono[0]), \
                        patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                        patch.object(controller,'_mining_account_source',side_effect=account_source), \
                        patch.object(controller,'_mining_queue_review',side_effect=queue_at_current_certificate) as queue, \
                        patch.object(controller,'snapshot',return_value={}), patch.object(controller,'_mine') as mine:
                    if outcome in ('empty_at_arm','terminal_too_short'):
                        reason=('GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT' if outcome=='empty_at_arm'
                            else 'GG_PROTOCOL_MINING_TERMINAL_DEADLINE')
                        with self.assertRaisesRegex(ValueError,reason):
                            controller.dispatch('protocol.mine_start',args)
                        self.assertIsNone(controller._mine_thread)
                        queue.assert_called_once()
                        mine.assert_not_called()
                        self.assertEqual(self.calls,[])
                        continue
                    controller.dispatch('protocol.mine_start',args)
                    armed=controller._mine_thread
                    try:
                        self.assertTrue(waiting.wait(2))
                        self.assertEqual(controller._mine_wait,'WAITING_FOR_SCHEDULED_START')
                        mine.assert_not_called()
                        self.assertFalse(controller._drains)
                        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                        if outcome=='cancelled':controller.dispatch('protocol.mine_stop',{})
                        if outcome=='another_native_process':controller.node._node={'process':object()}
                        lateness=2*10**9 if outcome=='missed' else 0
                        mono[0]+=delay+lateness
                        wall[0]=start*10**6+lateness
                        if outcome=='terminal_at_release':
                            controller.terminal_session_deadline_ns=mono[0]+120*10**9
                    finally:
                        release.set()
                        armed.join(3)
                    self.assertFalse(armed.is_alive())
                    self.assertIsNone(controller._mine_wait)
                    if outcome=='released':
                        controller._mine_thread.join(3)
                        mine.assert_called_once()
                        self.assertEqual(mine.call_args.args,(self.key,120,False,8,'CPU'))
                        self.assertEqual(mine.call_args.kwargs['scheduled_start_ns'],mono[0])
                        self.assertEqual(mine.call_args.kwargs['scoped_drain']['nonce_limit'],12)
                    else:
                        mine.assert_not_called()
                        self.assertEqual(controller._mine_error,{
                            'cancelled':'','cancelled_at_release':'','missed':'GG_PROTOCOL_MINING_START_MISSED',
                            'another_native_process':'GG_PROTOCOL_MINING_SOURCE_CHANGED',
                            'queue_depleted':'GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT',
                            'empty_at_release':'GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT',
                            'terminal_at_release':'GG_PROTOCOL_MINING_TERMINAL_DEADLINE',
                        }[outcome])
                    self.assertEqual(queue.call_count,1 if outcome in ('cancelled','another_native_process') else 2)
                self.assertEqual(self.engine.original(self.identifier),self.original)
                self.assertEqual(self.calls,[])

    def test_scheduled_start_reuses_prepared_gpu_or_closes_it_on_cancellation(self):
        for lead,cancel in ((20,False),(8,False),(8,True)):
            with self.subTest(lead=lead,cancel=cancel):
                controller=self.controller()
                controller.node.role='VALIDATOR'
                controller.node._node={'process':object()}
                wallet=SimpleNamespace(name='Wallet')
                controller.accounts[wallet.name]=wallet
                clock=[100*10**9]
                wall=runtime.time.time_ns()//10**6*10**6
                start=wall//10**6+lead*1_000
                start_ns=(100+lead)*10**9
                events=[]
                gpu=object()

                def wait(seconds):
                    clock[0]+=round(seconds*10**9)
                    if cancel and clock[0]==start_ns:controller._mine_cancel.set()
                    return controller._mine_cancel.is_set()

                @contextmanager
                def prepare(compute,deadline,check,*,scheduled_start_ns):
                    self.assertEqual((compute,deadline,scheduled_start_ns),('CPU_GPU',220+lead,start_ns))
                    self.assertEqual(clock[0],(100+max(0,lead-15))*10**9)
                    controller._gpu_search=gpu
                    events.append('prepared')
                    clock[0]+=3*10**9
                    try:yield gpu
                    finally:
                        controller._gpu_search=None
                        events.append('closed')

                def mine(*args,prepared_gpu,scheduled_start_ns,**kwargs):
                    stack,search=prepared_gpu
                    with stack:
                        self.assertIs(search,gpu)
                        self.assertEqual(clock[0],scheduled_start_ns)
                        events.append('released')

                args={'producer_slot':0,'account_profile':wallet.name,'account_nonce_limit':'12',
                    'produce_empty':False,'compute':'CPU_GPU','duration_seconds':120,'start_at_unix_ms':start}
                with patch.object(runtime.time,'time_ns',side_effect=lambda:wall+clock[0]-100*10**9), \
                        patch.object(runtime,'monotonic_ns',side_effect=lambda:clock[0]), \
                        patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                        patch.object(controller,'_mining_account_source',return_value=(wallet,'12')), \
                        patch.object(controller,'_mining_queue_review',return_value={'account_eligible_payments':12}), \
                        patch.object(controller,'snapshot',return_value={}), \
                        patch.object(controller,'_gpu_nonce_search',side_effect=prepare), \
                        patch.object(controller,'_mine',side_effect=mine) as after_release:
                    controller.dispatch('protocol.mine_start',args)
                    controller._mine_thread.join(3)
                    self.assertFalse(controller._mine_thread.is_alive())
                    self.assertEqual(after_release.call_count,0 if cancel else 1)
                self.assertEqual(events,['prepared','closed'] if cancel else ['prepared','released','closed'])
                self.assertEqual(self.calls,[])

    def test_scheduled_local_wallet_checks_a_retained_attempt_before_arming(self):
        self.engine.submit_pending(self.key)
        controller=self.controller()
        controller.node.role='VALIDATOR'
        wallet=SimpleNamespace(name='Wallet')
        controller.accounts[wallet.name]=wallet
        payload={'producer_slot':0,'account_profile':wallet.name,'account_nonce_limit':'12',
                 'produce_empty':False,'duration_seconds':120,
                 'start_at_unix_ms':runtime.time.time_ns()//10**6+10000}
        original=self.engine.original(self.identifier)
        with patch.object(controller,'_mining_account_source',return_value=(wallet,'12')), \
                patch.object(controller,'_require_mining_queues') as queues, \
                patch.object(controller,'_arm_mining',return_value={'state':'ARMED'}) as arm:
            self.assertEqual(controller.dispatch('protocol.mine_start',payload),{'state':'ARMED'})
            arm.assert_called_once()
            queues.assert_called_once()
            arm.reset_mock()
            queues.reset_mock()

            economics=self.packet['state']['protocol']['economics']
            economics['next_epoch']=str(int(economics['next_epoch'])+1)
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_MINING_ACCOUNT_REVIEW_REQUIRED'):
                controller.dispatch('protocol.mine_start',payload)
            arm.assert_not_called()
            queues.assert_not_called()
        self.assertEqual(self.engine.original(self.identifier),original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(len(self.calls),1)

    def test_scheduled_exact_relay_requires_a_certified_nonce_inside_its_original(self):
        book=runtime.inbox.ProtocolInbox(self.profile,self.pin)
        original=originals(self.pin,start=7,count=4)
        entry=book.accept(original,self.key)
        metadata=deepcopy(entry._body)
        identifier=metadata['document_hash']
        for before,at_start,minimum,error in (
                (6,None,None,'GG_PROTOCOL_INBOX_EARLIER_NONCE_REQUIRED'),
                (8,None,4,'GG_PROTOCOL_MINING_RELAY_QUEUE_TOO_SHORT'),
                (7,11,None,'GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY'),
                (8,9,None,''),
                (8,9,3,'GG_PROTOCOL_MINING_RELAY_QUEUE_TOO_SHORT'),
                (8,8,3,'')):
            with self.subTest(before=before,at_start=at_start,minimum=minimum):
                controller=self.controller()
                controller.node.role='VALIDATOR'
                controller.node._node={'process':object()}
                controller._inbox=book
                controller._relay_policy={'accept_accounts':True,'auto_forward':False,'producer_slot':0}
                wall=[runtime.time.time_ns()]
                mono=[100*10**9]
                nonce=[before]
                waiting=threading.Event()
                release=threading.Event()
                start=wall[0]//10**6+1250
                args={'producer_slot':0,'relay_document_hash':identifier,'produce_empty':False,
                    'duration_seconds':120,'start_at_unix_ms':start}
                if minimum is not None:args['minimum_relay_payments']=minimum

                def wait(seconds):
                    self.assertEqual(seconds,(start*10**6-wall[0])/10**9)
                    waiting.set()
                    release.wait(3)
                    return controller._mine_cancel.is_set()

                def verify(*args,**kwargs):
                    return {'financial_account_exists':True,'financial_account':{'nonce':str(nonce[0])}}

                with patch.object(runtime.time,'time_ns',side_effect=lambda:wall[0]), \
                        patch.object(runtime,'monotonic_ns',side_effect=lambda:mono[0]), \
                        patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                        patch.object(controller,'_check_inbox_mining'), \
                        patch.object(runtime.payments,'_fresh',return_value=self.packet), \
                        patch.object(runtime.payments,'_sender_witness',return_value=object()), \
                        patch.object(runtime.financial,'verify_account',side_effect=verify) as account_proof, \
                        patch.object(controller,'snapshot',return_value={}), patch.object(controller,'_mine') as mine:
                    if at_start is None:
                        scope=controller._mining_relay_source(None,document_hash=identifier)
                        self.assertEqual(controller._mining_queue_review(None,0,scope),
                            {'relay_remaining_payment_count':11-max(7,before)})
                        with self.assertRaisesRegex(ValueError,'^'+error+'$'):
                            controller.dispatch('protocol.mine_start',args)
                        self.assertIsNone(controller._mine_thread)
                        self.assertFalse(waiting.is_set())
                    else:
                        controller.dispatch('protocol.mine_start',args)
                        armed=controller._mine_thread
                        try:
                            self.assertTrue(waiting.wait(2))
                            self.assertEqual(controller._mine_wait,'WAITING_FOR_SCHEDULED_START')
                            mine.assert_not_called()
                            nonce[0]=at_start
                            mono[0]+=start*10**6-wall[0]
                            wall[0]=start*10**6
                        finally:
                            release.set()
                            armed.join(3)
                        self.assertFalse(armed.is_alive())
                        self.assertIsNone(controller._mine_wait)
                        self.assertEqual(controller._mine_error,error)
                    if error:
                        mine.assert_not_called()
                        self.assertIsNone(controller._mine_relay_scope)
                    else:
                        controller._mine_thread.join(3)
                        mine.assert_called_once()
                        self.assertEqual(mine.call_args.kwargs['relay_scope'][3],(entry,))
                    self.assertEqual(account_proof.call_count,2)
                self.assertIs(book.entries[identifier],entry)
                self.assertEqual(entry._body,metadata)
                self.assertEqual(entry.raw,original)
                self.assertIsNone(entry._account)
                self.assertFalse(controller._drains)
                self.assertEqual(self.engine.original(self.identifier),self.original)
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                self.assertEqual(self.calls,[])

    def test_shared_creator_keeps_last_relay_receipt_window(self):
        self._exercise_shared_creator_boundary(terminal=True)

    def test_shared_creator_does_not_switch_after_a_certified_rejection(self):
        self._exercise_shared_creator_boundary(rejected=True)

    def test_shared_creator_waits_for_the_account_proof_before_switching_queues(self):
        self._exercise_shared_creator_boundary(deferred='account')

    def test_shared_creator_waits_for_the_block_proof_before_switching_queues(self):
        self._exercise_shared_creator_boundary(deferred='block')

    def _exercise_shared_creator_boundary(self,*,terminal=False,rejected=False,deferred=None):
        controller=self.controller()
        key=self.key
        packet={name:object() for name in runtime.protocol.BASE}
        wallet=SimpleNamespace(name='Wallet',_nonce=int,_account=8,remember_account=Mock())
        entry=SimpleNamespace(name='Relay',_nonce=int,_account=4,remember_account=Mock(),
            _body={'document_hash':'relay','paused_nonce':None,'end_nonce':'6' if terminal else '10',
                'window':{'first_nonce':'4','count':1,'size':2}})
        entry.remember_window=Mock(side_effect=lambda window:entry._body.update(window=window))
        book=SimpleNamespace(entries={'relay':entry})
        def retire(proof,*,check):
            check()
            self.assertIsNotNone(entry._body['window'])
            self.assertIs(book.entries.pop('relay'),entry)
            return True
        entry.retire_if_consumed=Mock(side_effect=retire)
        relay_scope=(1,key,(controller.node,object(),self.engine,book,object(),object(),object()),(entry,))
        local_drain={'profile':wallet.name,'scoped_account':wallet,'issued':{}}
        relay_drain={'profile':entry.name,'issued':{'relay-core':{'first':4,'last':5}}}
        controller._drains[key]=relay_drain
        relay_steps=[]
        defer_step={'account':1,'block':2}.get(deferred)

        def schedule(*,reviewed):
            self.assertEqual(reviewed,(key,(entry,)))
            controller._drains.setdefault(key,relay_drain)

        def relay_iteration(*args,before_fill,**kwargs):
            self.assertIs(controller._drains[key],relay_drain)
            relay_steps.append('relay')
            if len(relay_steps)==defer_step:
                self.assertTrue(before_fill(packet,()))
                self.assertEqual(controller._mine_wait,'WAITING_FOR_ACCOUNT_PROOF')
                entry.remember_window.assert_not_called()
                self.assertEqual(relay_drain['issued'],{'relay-core':{'first':4,'last':5}})
                return None,0,None,False
            step=len(relay_steps)-int(defer_step is not None and len(relay_steps)>defer_step)
            if step==1:
                # An unmaterialized reservation remains binding after restart.
                self.assertFalse(before_fill(packet,()))
                entry.remember_window.assert_not_called()
                entry._account=6
                self.assertFalse(before_fill(packet,(('core','ATTEMPTED'),)))
                entry.remember_window.assert_not_called()
            elif step==2:
                self.assertTrue(before_fill(packet,()))
                if terminal:entry.remember_window.assert_not_called()
                else:entry.remember_window.assert_called_once_with(None)
            else:
                controller._mine_cancel.set()
            return None,0,None,False

        def wallet_iteration(*args,before_fill):
            self.assertIs(controller._drains[key],local_drain)
            local_drain['issued']['local']={'first':8,'last':8}
            self.assertFalse(before_fill(packet,()))
            wallet._account=9
            self.assertEqual(before_fill(packet,()),not terminal)
            self.assertFalse(local_drain['issued'])
            if terminal:
                controller._mine_wait='APPROVED_ACCOUNT_QUEUE_COMPLETE'
                return None,0,None,True
            return None,0,None,False

        def verify(kind,identifier,*,packet):
            self.assertEqual(kind,'block')
            if deferred=='block' and identifier=='relay-core' and len(relay_steps)==defer_step:
                raise runtime.OwnedCertificateReadDeferred('BLOCK_PROOF_BUSY')
            count=2 if identifier=='relay-core' else 1
            rejected_count=int(rejected and identifier=='relay-core')
            return {},{'financial_block':{'summary':{'transactions':count,'applied':count-rejected_count,'rejected':rejected_count}}}

        with patch.object(controller,'_producer_work_scope',side_effect=lambda *a,**k:nullcontext()), \
                patch.object(controller,'_check_inbox_mining'), \
                patch.object(self.engine,'pending_broadcasts',return_value=()), \
                patch.object(controller,'_schedule_inbox',side_effect=schedule), \
                patch.object(controller,'_mine_inbox_iteration',side_effect=relay_iteration), \
                patch.object(controller,'_mine_iteration',side_effect=wallet_iteration) as local, \
                patch.object(controller,'_wait_mining_retry',return_value=False), \
                patch.object(controller.node,'selected_verification',side_effect=verify), \
                patch.object(runtime.payments,'_sender_witness',return_value=object()) as witness:
            if deferred=='account':
                witness.side_effect=[runtime.OwnedCertificateReadDeferred('ACCOUNT_PROOF_BUSY'),
                                     *([witness.return_value]*4)]
            controller._mine_shared_creator(key,5,False,8,relay_scope=relay_scope,scoped_drain=local_drain)
        self.assertEqual(relay_steps,['relay']*((2 if terminal or rejected else 3)+int(deferred is not None)))
        if rejected:
            local.assert_not_called()
            entry.remember_window.assert_not_called()
            self.assertEqual(controller._mine_error,'GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW')
        else:local.assert_called_once()
        self.assertEqual(entry.retire_if_consumed.call_count,int(terminal))
        expected_sources=[entry]*(2+int(deferred is not None))+([] if rejected else [wallet,wallet])
        self.assertEqual([call.args[1] for call in witness.call_args_list],expected_sources)
        self.assertTrue(all(call.kwargs['packet']==packet for call in witness.call_args_list))
        self.assertFalse(self.calls)
        self.assertIsNone(controller._mine_until)

    def test_shared_creator_start_keeps_the_relay_drain_and_reserves_the_creator(self):
        controller=self.controller()
        controller.node.role='VALIDATOR'
        slot=1
        key=controller.owner.descriptor()['public_keys'][slot+1]
        controller._relay_policy={'accept_accounts':True,'auto_forward':False,'producer_slot':slot}
        wallet=SimpleNamespace(name='Wallet',public_address=lambda:'wallet')
        entry=SimpleNamespace(name='Relay',_body={'document_hash':'relay'},public_address=lambda:'relay')
        relay_scope=(slot,key,(controller.node,object(),self.engine,object(),object(),object(),object()),(entry,))
        relay_drain={'profile':entry.name}
        controller._drains[key]=relay_drain
        args={'producer_slot':slot,'account_profile':wallet.name,'account_nonce_limit':'12',
            'include_relay':True,'produce_empty':False,'duration_seconds':120,'compute':'CPU_GPU'}
        with patch.object(controller,'_mining_account_source',return_value=(wallet,'12')), \
                patch.object(controller,'_mining_relay_source',return_value=relay_scope), \
                patch.object(controller,'snapshot',return_value={}), patch.object(runtime.threading,'Thread') as worker:
            worker.return_value.start.side_effect=RuntimeError('disposable test start failure')
            with self.assertRaises(RuntimeError):controller.dispatch('protocol.mine_start',args)
            self.assertIsNone(controller._mine_shared_key)
            self.assertIsNone(controller._mine_relay_scope)
            self.assertIs(controller._drains[key],relay_drain)
            worker.return_value.start.side_effect=None
            controller.dispatch('protocol.mine_start',args)
            self.assertIs(controller._drains[key],relay_drain)
            self.assertEqual(controller._mine_shared_key,key)
            call=worker.call_args.kwargs
            self.assertEqual(call['args'],(key,120,False,8,'CPU_GPU'))
            self.assertIs(call['kwargs']['relay_scope'],relay_scope)
            self.assertIs(call['kwargs']['scoped_drain']['scoped_account'],wallet)
            for command in ('protocol.produce_empty','protocol.submit_account'):
                with self.subTest(command=command), self.assertRaisesRegex(ValueError,'GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED'):
                    controller.dispatch(command,{'producer_slot':slot,**({'profile':wallet.name} if command.endswith('account') else {})})
        self.assertFalse(self.calls)

    def test_live_gpu_search_uses_its_paced_budget_instead_of_the_cpu_attempt_count(self):
        controller=self.controller()
        pending=((self.identifier,'UNSENT'),)
        search=Mock()
        budget=SimpleNamespace(scale=lambda count:max(1,count//5))
        wait={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW'}
        with patch.object(controller.node,'work_budget',budget,create=True), \
                patch.object(self.engine,'mine',return_value=wait) as mine:
            controller._submit_mined_prefix(self.key,pending,lambda:None,search=search)
            self.assertEqual(mine.call_args.kwargs['attempts'],65536)
            self.assertIs(mine.call_args.kwargs['search'],search)
            controller._submit_mined_prefix(self.key,pending,lambda:None)
            self.assertEqual(mine.call_args.kwargs['attempts'],13107)
            self.assertNotIn('search',mine.call_args.kwargs)
        self.assertFalse(self.calls)

    def test_managed_search_continues_unsent_nonce_range_before_waiting(self):
        controller=self.controller()
        state=deepcopy(self.profile._meta['protocol_producer'])
        del state['work'][self.identifier]
        self.engine._save(state,lambda:self.profile._db.execute(
            'DELETE FROM protocol_work WHERE identifier=?',(self.identifier,)))
        starts=[]
        observed=[]
        retry=controller._wait_mining_retry

        def search(header,start,attempts,target,check):
            self.assertEqual(self.calls,[])
            self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
            starts.append((start,attempts))
            return None if len(starts)==1 else start

        def wait(seconds):
            self.assertEqual(len(starts),2)
            self.assertEqual(len(self.calls),1)
            return True

        def before_next_iteration(node,result,*args,**kwargs):
            self.assertFalse(self.profile._lock._is_owned())
            self.assertFalse(node._lock._is_owned())
            observed.append(result['state'])
            return retry(node,result,*args,**kwargs)

        with patch.object(controller._mine_cancel,'wait',side_effect=wait) as idle, \
                patch.object(controller,'_wait_mining_retry',side_effect=before_next_iteration):
            controller._mine_loop(self.key,5,False,8,search=search)
        idle.assert_called_once_with(.25)
        self.assertEqual(starts[1],(starts[0][0]+65536,65536))
        self.assertEqual(observed,['WORK_EXHAUSTED','MEMPOOL_ACCEPTED'])
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_account_drain_records_preparation_before_work_without_copying_cores(self):
        controller=self.controller()
        controller.node._node={'process':object()}
        controller._drains[self.key]={}
        controller._fill_drain.return_value={
            'state':'DURABLE_SIGNED_CORE_WINDOW','cores':[{'block':self.identifier}],
        }
        self.run_ticks(controller,1,produce_empty=False)
        phases=controller._producer_events
        phases=[row for row in phases if row['stage'] in ('STARTING','PREPARING_ORIGINALS','DRAIN_RESULT','PREPARING_WORK')]
        self.assertEqual([row['stage'] for row in phases[:4]],
            ['STARTING','PREPARING_ORIGINALS','DRAIN_RESULT','PREPARING_WORK'])
        self.assertEqual(phases[2]['state'],'DURABLE_SIGNED_CORE_WINDOW')
        self.assertEqual(phases[2]['blocks'],1)
        self.assertNotIn('cores',phases[2])
        window=controller._certified_mining_window
        observed=window.snapshot(window.finished_ns)
        startup=observed['startup_monotonic_ns']
        self.assertEqual(list(startup),[
            'compute_ready','waiting_for_producer_locks','producer_locks_acquired','retained_core_verified',
            'reconciling_creator_selection','creator_selection_verified','preparing_originals',
        ])
        timestamps=[int(stamp) for stamp in startup.values()]
        self.assertEqual(timestamps,sorted(timestamps))
        self.assertGreaterEqual(timestamps[0],window.started_ns)
        self.assertLessEqual(timestamps[-1],int(phases[1]['monotonic_ns']))
        self.assertLessEqual(timestamps[-1],window.finished_ns)
        startup.clear()
        self.assertIn('preparing_originals',window.snapshot(window.finished_ns)['startup_monotonic_ns'])
        self.assertEqual(len(self.calls),1)

    def test_same_owned_head_reuses_iteration_registry_proof(self):
        controller=self.controller()
        node=self.engine.node;node._node={'process':object()}
        with patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                patch.object(node,'check_broadcast_ready',wraps=node.check_broadcast_ready) as ready:
            self.run_ticks(controller,1,produce_empty=False)
        reconcile.assert_called_once_with(self.key)
        first_check=ready.call_args_list[0].kwargs
        self.assertEqual(first_check['expected_head'],(node._node,(11,'f'*64)))
        proof,limit=first_check['work_view']
        self.assertEqual(proof,self.packet)
        self.assertEqual(limit,producer.assess_work_window(self.packet,self.pin,now_ns=producer.time.time_ns(),
            submission=True)['last_work_height'])
        self.assertEqual(len(self.calls),1)
        self.assertIsNone(self.engine._work_verification)

    def test_advanced_owned_head_reconciles_again_before_mining(self):
        controller=self.controller()
        node=self.engine.node;node._node={'process':object()}
        checks=[]

        def ready(**options):
            checks.append(options['expected_head'][1][0])
            if len(checks)==1:
                self.packet['state']['height']=11
                self.packet['signed_header']['header']['height']='12'
                return False
            return True

        with patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                patch.object(node,'check_broadcast_ready',side_effect=ready):
            self.run_ticks(controller,1,produce_empty=False)
        self.assertEqual(reconcile.call_count,2)
        self.assertEqual(checks[0],11)
        self.assertTrue(all(height==12 for height in checks[1:]))
        self.assertEqual(len(self.calls),1)
        self.assertIsNone(self.engine._work_verification)

    def test_cached_head_that_ages_during_readiness_refreshes_before_work(self):
        controller=self.controller()
        node=self.engine.node;node._node={'process':object()}
        now=producer.time.time_ns.return_value

        def signed_time(stamp):
            seconds,nanos=divmod(stamp,10**9)
            return datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{nanos:09d}Z'

        older=now-3_450_000_000
        self.packet['state']['protocol']['time_ns']=str(older)
        self.packet['signed_header']['header']['time']=signed_time(older)

        def readiness(**options):
            if options['expected_head'][1][0]==11:
                producer.time.time_ns.return_value=now+100_000_000
                self.packet['state']['height']=11
                self.packet['signed_header']['header'].update(height='12',time=signed_time(now))
            return True

        with patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                patch.object(node,'check_broadcast_ready',side_effect=readiness):
            self.run_ticks(controller,1,produce_empty=False)
        self.assertEqual(reconcile.call_count,2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_unconfirmed_owned_head_falls_back_to_verification(self):
        controller=self.controller()
        node=self.engine.node;node._node={'process':object()}
        with patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile, \
                patch.object(node,'check_broadcast_ready',side_effect=(TimeoutError(),True,True)):
            self.run_ticks(controller,1,produce_empty=False)
        self.assertEqual(reconcile.call_count,2)
        self.assertEqual(len(self.calls),1)

    def test_new_owned_head_wakes_miner_before_fixed_wait_without_repeating_attempt(self):
        controller=self.controller()
        node=self.engine.node
        worker=object()
        node._node={'process':worker,'_ready':{'process':worker,'resources':{'commit_wait_ms':10}}}
        node._tip=(11,'f'*64)
        node.check_broadcast_ready=lambda **kwargs:True
        def status(height):
            return {'catching_up':False,'latest_block_height':str(height),'latest_block_time':'2023-11-14T22:13:21Z'}
        clock=[100.];observations=[];waits=[]
        def head(timeout):
            self.assertLessEqual(timeout,.01)
            observations.append(clock[0])
            if len(observations)==1:
                return None  # The first bounded read misses a busy native head.
            return status(12)
        def wait(seconds):
            waits.append(seconds)
            clock[0]+=seconds
            if len(waits)>=3:controller._mine_cancel.set();return True
            return False
        node._work_head_observation=head
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait):
            controller._mine(self.key,5,False)
        self.assertEqual(waits,[.01,.01,.01])
        self.assertEqual(len(observations),2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_expired_certificate_wait_wakes_on_new_head_before_independent_submission(self):
        controller=self.controller()
        node=self.engine.node
        worker=object()
        node._node={'process':worker,'_ready':{'process':worker,'resources':{'commit_wait_ms':10}}}
        node._tip=(11,'f'*64)
        node.check_broadcast_ready=lambda **kwargs:True
        original=controller._submit_mined_prefix
        wakeups=[]
        def submit(*args,**kwargs):
            if not wakeups:
                return {'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'CERTIFICATE_TOO_OLD'}
            return original(*args,**kwargs)
        def head(timeout):
            self.assertLessEqual(timeout,.01)
            if not wakeups:
                self.assertEqual(self.calls,[])
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                self.packet['state']['height']=11
                self.packet['signed_header']['header']['height']='12'
                wakeups.append(12)
            return {'catching_up':False,'latest_block_height':'12','latest_block_time':'2023-11-14T22:13:21Z'}
        node._work_head_observation=head
        clock=[100.]
        waits=[]
        def wait(seconds):
            waits.append(seconds);clock[0]+=seconds
            if len(waits)>=3:controller._mine_cancel.set();return True
            return False
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait), \
                patch.object(controller,'_submit_mined_prefix',side_effect=submit), \
                patch.object(self.engine,'reconcile',wraps=self.engine.reconcile) as reconcile:
            controller._mine(self.key,5,False)
        self.assertEqual(waits,[.01,.01,.01])
        self.assertGreaterEqual(reconcile.call_count,2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_configured_submission_sends_one_core_and_leaves_its_successor_unsent(self):
        following=self.engine.produce(self.key,[])['block']
        controller=self.controller()
        self.run_ticks(controller,3,produce_empty=False,max_blocks=1)
        self.assertEqual(len(self.calls),1)
        method,request=self.calls[0]
        self.assertEqual(method,'broadcast_tx_sync')
        self.assertEqual(len(json.loads(request)['blocks']),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))

    def test_cpu_work_limit_does_not_force_one_core_per_submission(self):
        following=self.engine.produce(self.key,[])['block']
        controller=self.controller()
        with patch('backend.gg_native_resources.time.monotonic',return_value=99):
            budget=LiveWorkBudget(None)
            budget.configure({'cpu':20,'gpu':20})
        controller.node.work_budget=budget

        with patch.object(self.engine,'mine',wraps=self.engine.mine) as mine:
            self.run_ticks(controller,3,produce_empty=False)

        self.assertEqual(len(self.calls),1)
        method,request=self.calls[0]
        self.assertEqual(method,'broadcast_tx_sync')
        self.assertEqual(len(json.loads(request)['blocks']),2)
        self.assertEqual([call.kwargs['attempts'] for call in mine.call_args_list],[13107,13107])
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'ATTEMPTED')))

    def test_ready_prefix_is_submitted_while_successor_compute_budgets_recharge(self):
        following=self.engine.produce(self.key,[])['block']
        original=self.engine.original(following)
        controller=self.controller()
        pending=self.engine.pending_broadcasts(self.key)
        search=GpuNonceSearch(hybrid=True,percent=lambda:20,cpu_percent=lambda:20)
        search._last_batch_finished=search._last_cpu_finished=100
        search._last_budget_seconds=search._last_cpu_seconds=.125

        with patch('time.monotonic',return_value=100.125), \
                patch.object(self.engine,'_solve_local_work',wraps=self.engine._solve_local_work) as solve:
            result=controller._submit_mined_prefix(self.key,pending,lambda:None,search=search)

        solve.assert_not_called()
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(len(json.loads(self.calls[0][1])['blocks']),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        self.assertEqual(self.engine.original(following),original)
        self.assertTrue(any(event.get('reason')=='COMPUTE_BUDGET_WAIT'
                            for event in controller._producer_events))

    def test_unsolved_head_waits_for_compute_budget_outside_owned_locks(self):
        self.record.update(sequence='1',rank='1',head=self.identifier)
        self.packet['state']['height']=20
        self.packet['signed_header']['header']['height']='21'
        following=self.engine.produce(self.key,[])['block']
        original=self.engine.original(following)
        controller=self.controller()
        search=GpuNonceSearch(percent=lambda:20)
        search._last_batch_finished=100
        search._last_budget_seconds=.0625

        def wait(seconds):
            self.assertEqual(seconds,.125)
            self.assertFalse(controller._drain_lock._is_owned())
            self.assertFalse(controller.node._lock._is_owned())
            self.assertFalse(self.profile._lock._is_owned())
            return True

        with patch('time.monotonic',return_value=100.125), \
                patch.object(controller._mine_cancel,'wait',side_effect=wait) as sleep, \
                patch.object(self.engine,'_solve_local_work',wraps=self.engine._solve_local_work) as solve:
            controller._mine_loop(self.key,5,False,8,search=search)

        sleep.assert_called_once()
        solve.assert_not_called()
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'UNSENT'),))
        self.assertEqual(self.engine.original(following),original)

    def test_solved_successor_joins_ready_prefix_during_compute_cooldown(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        controller=self.controller()
        pending=self.engine.pending_broadcasts(self.key)
        search=GpuNonceSearch(percent=lambda:20)
        search._last_batch_finished=100
        search._last_budget_seconds=.125

        with patch('time.monotonic',return_value=100.125), \
                patch.object(self.engine,'_solve_local_work',wraps=self.engine._solve_local_work) as solve:
            result=controller._submit_mined_prefix(self.key,pending,lambda:None,search=search)

        solve.assert_not_called()
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',2))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(len(json.loads(self.calls[0][1])['blocks']),2)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'ATTEMPTED')))

    def test_ready_prefix_is_offered_before_mining_a_successor_that_cannot_fit_with_it(self):
        from tests.test_protocol_integrated_profiles import originals

        payments=runtime.wire.decode_payment_document(originals(self.pin,count=2),self.pin)
        following=self.engine.produce(self.key,payments)['block']
        controller=self.controller();node=self.engine.node
        node.work_budget=budget=LiveWorkBudget(None)
        retained_size,=self.profile._db.execute('SELECT length(wire) FROM protocol_work WHERE identifier=?',
            (self.identifier,)).fetchone()
        original=self.engine.original(following)
        prefix_size=4*((retained_size+2)//3);next_size=4*((len(original)+2)//3)
        now=producer.time.time_ns()-10**9
        producer.time.time_ns.return_value=now
        self.packet['state']['protocol']['time_ns']=str(now)
        self.packet['signed_header']['header']['time']=datetime.fromtimestamp(now//10**9,timezone.utc).isoformat()
        claim_reserve=producer.submission_claim_reserve_ns(10)
        rate=(4*max(prefix_size+384,next_size)+2)//3+32
        single=producer.submission_wire_time_ns(next_size,rate)
        combined=producer.submission_wire_time_ns(prefix_size+next_size,rate)
        self.assertTrue(producer.assess_work_window(self.packet,self.pin,now_ns=now,submission=True,
            submission_transport_ns=single,claim_reserve_ns=claim_reserve)['ready'])
        self.assertFalse(producer.assess_work_window(self.packet,self.pin,now_ns=now,submission=True,
            reserved_work_elapsed_ns=10**10,submission_transport_ns=combined,claim_reserve_ns=claim_reserve)['ready'])
        pending=self.engine.pending_broadcasts(self.key);claim=Mock()
        with patch.object(budget,'submission_transport_rate',return_value=rate), \
                patch.object(self.engine,'_solve_local_work') as solve, \
                patch.object(controller,'_creator_payment_claim',return_value=claim):
            result=controller._submit_mined_prefix(self.key,pending,lambda:None)
        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(len(self.calls),1);claim.assert_called_once_with((self.identifier,))
        solve.assert_not_called()
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        self.assertEqual(self.engine.original(following),original)
        self.assertIsNone(self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(following,)).fetchone())
        wait,=[event for event in controller._producer_events if event.get('reason')=='EPOCH_HEADROOM']
        self.assertEqual((wait['stage'],wait['ready_prefix_blocks']),('WORK_RESULT',1))

    def test_later_epoch_wake_hint_never_extends_the_current_mining_deadline(self):
        controller=self.controller();clock=[100.]
        hint={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'EPOCH_HEADROOM',
              'next_epoch_start_ns':13_000_000_000}

        def sleep(seconds):
            clock[0]+=seconds
            return False

        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(runtime.time,'time_ns',return_value=10_000_000_000), \
                patch.object(self.engine,'mine',return_value=hint) as mine, \
                patch.object(controller._mine_cancel,'wait',side_effect=sleep) as wait:
            controller._mine(self.key,2,False)
        wait.assert_called_once_with(2)
        mine.assert_called_once()
        self.assertEqual(controller._mine_wait,'WAIT_FOR_CERTIFIED_WORK_WINDOW')
        self.assertEqual(self.calls,[])
        events=controller._producer_events
        self.assertEqual(events[-2]['stage'],'WORK_RESULT')
        self.assertEqual(events[-2]['reason'],'EPOCH_HEADROOM')
        self.assertEqual(events[-2]['ready_prefix_blocks'],0)
        self.assertNotIn('SUBMISSION_RESULT', [event['stage'] for event in events])

    def test_epoch_status_read_stops_cleanly_on_deadline_cancellation_or_retarget(self):
        node=self.engine.node
        hint={'state':'WAIT_FOR_CERTIFIED_WORK_WINDOW','reason':'CERTIFIED_EPOCH_ADVANCE_PENDING',
              'next_epoch_start_ns':10_000_000_000,'wait_after_certificate_height':11}
        for reason in ('deadline','cancel','retarget'):
            with self.subTest(reason=reason):
                node._node=object();controller=self.controller();clock=[100.]

                def status(timeout):
                    self.assertEqual(timeout,.5)
                    if reason=='deadline':clock[0]+=timeout
                    elif reason=='cancel':controller._mine_cancel.set()
                    else:node._node=object()
                    return {'catching_up':False,'latest_block_height':'12','latest_block_time':'1970-01-01T00:00:11Z'}

                with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                        patch.object(node,'_work_head_observation',side_effect=status) as head, \
                        patch.object(self.engine,'mine',return_value=hint) as mine:
                    controller._mine(self.key,.5,False)
                head.assert_called_once();mine.assert_called_once()
                self.assertIsNone(controller._mine_until)
                self.assertEqual(controller._mine_error,'')
                self.assertEqual(self.calls,[])
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_changed_work_context_stops_for_review_without_rebroadcast(self):
        self.engine.submit_pending(self.key);controller=self.controller()
        before=self.engine.original(self.identifier)
        self.packet['state']['protocol']['economics']['next_epoch']=str(int(self.packet['state']['protocol']['economics']['next_epoch'])+1)
        with patch.object(self.engine,'mine') as mine, \
                patch.object(self.engine,'submit_pending') as submit, \
                patch.object(self.engine,'produce') as create, \
                patch.object(controller._mine_cancel,'wait') as wait:
            controller._mine(self.key,5,False)
        mine.assert_not_called();submit.assert_not_called();create.assert_not_called();wait.assert_not_called()
        self.assertEqual(controller._mine_wait,'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED')
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),before);self.assertEqual(len(self.calls),1)
        self.assertFalse(self.engine.payment_admission_status(self.key)['ready'])

    def test_first_attempt_waits_across_ticks_without_mining_or_posting_it_again(self):
        controller=self.controller()
        self.engine.mine=Mock(wraps=self.engine.mine)
        self.engine.submit_pending=Mock(wraps=self.engine.submit_pending)
        self.engine.produce=Mock(wraps=self.engine.produce)
        self.run_ticks(controller,4)
        self.assertEqual(len(self.calls),1);self.assertEqual(self.engine.mine.call_count,1)
        self.assertEqual(self.engine.submit_pending.call_count,1);self.engine.produce.assert_not_called()
        self.assertEqual(controller._schedule_inbox.call_count,1)
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(controller._mine_error,'')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_cold_attempted_core_only_polls_and_cannot_create_a_successor(self):
        self.engine.submit_pending(self.key);self.cold();controller=self.controller()
        self.engine.node._node={'process':object()}
        with patch.object(self.engine,'mine') as mine, \
                patch.object(self.engine,'submit_pending') as submit, \
                patch.object(self.engine,'produce') as create, \
                patch.object(self.engine,'_verified_retained_work',wraps=self.engine._verified_retained_work) as verify:
            self.run_ticks(controller,3)
            verify.assert_called_once()
        mine.assert_not_called();submit.assert_not_called();create.assert_not_called()
        controller._schedule_inbox.assert_not_called();controller._fill_drain.assert_not_called()
        self.assertEqual(len(self.calls),1);self.assertEqual(controller._mine_error,'')
        self.assertEqual(self.engine.original(self.identifier),self.original)

    def test_attempted_work_diagnostic_rechecks_live_context_and_invalidates_stored_evidence(self):
        self.engine.submit_pending(self.key)
        self.engine.node._node={'process':object()}
        changed=deepcopy(self.packet)
        economics=changed['state']['protocol']['economics']
        economics['next_epoch']=str(int(economics['next_epoch'])+1)
        with patch.object(self.engine,'_verified_retained_work',wraps=self.engine._verified_retained_work) as verify:
            self.assertFalse(self.engine._attempt_context_changed(self.key,self.packet,self.record))
            self.assertTrue(self.engine._attempt_context_changed(self.key,changed,self.record))
            verify.assert_called_once()
            self.assertTrue(self.engine.payment_admission_status(self.key)['ready'])
            self.assertEqual(verify.call_count,2)

            self.engine.node._node['process']=object()
            self.assertFalse(self.engine._attempt_context_changed(self.key,self.packet,self.record))
            self.assertEqual(verify.call_count,3)
            self.profile._db.execute('UPDATE protocol_work SET packet=? WHERE identifier=?',(b'{}',self.identifier))
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_WORK_STORE'):
                self.engine._attempt_context_changed(self.key,self.packet,self.record)
            self.assertEqual(verify.call_count,4)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))

    def test_expired_attempted_tail_is_read_only_when_its_predecessor_is_selected(self):
        following=self.engine.produce(self.key,[])['block']
        self.assertEqual(self.engine.mine(following,attempts=1)['state'],'DURABLE_NETWORK_WORK')
        original=self.engine.original(following)
        submitted=self.engine.submit_pending(self.key)
        self.assertEqual((submitted['state'],submitted['blocks']),('MEMPOOL_ACCEPTED',2))
        controller=self.controller()

        def selected(_tick):
            self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
            self.assertEqual([call.args[4] for call in eligible.call_args_list],[1])
            archived.assert_not_called()
            self.record.update(sequence='1',rank='1',head=self.identifier)
            self.packet['state']['height']=20
            self.packet['signed_header']['header']['height']='21'

        # The supplied eligibility outcomes model a current predecessor and
        # expired successor. The original and work checks remain on their
        # regular path, as does retirement after the registry proof advances.
        def eligible_sequence(_job,_solution,_packet,_record,sequence,_anchor):
            return sequence==1

        with (patch.object(producer,'_attempt_work_eligible',side_effect=eligible_sequence) as eligible,
              patch.object(self.engine.node,'original_core',return_value=self.original) as archived):
            self.assertFalse(self.engine.payment_admission_status(self.key)['ready'])
            self.assertEqual([call.args[4] for call in eligible.call_args_list],[1,2])
            eligible.reset_mock()
            self.run_ticks(controller,3,on_wait=selected,produce_empty=False)
            self.assertEqual([call.args[4] for call in eligible.call_args_list],[1,2])
            self.assertEqual([call.args for call in archived.call_args_list],[(self.identifier,)])

        self.assertEqual(controller._mine_wait,'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED')
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((following,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(following),original)
        self.assertEqual(len(self.calls),1)

    def test_attempted_work_polls_until_certified_overlap_ends_without_another_send(self):
        self.engine.submit_pending(self.key)
        wrapper=self.profile._db.execute('SELECT wire FROM protocol_work WHERE identifier=?',(self.identifier,)).fetchone()[0]
        job=producer.unpack(wrapper)['work']['job']
        policy=self.pin['genesis']['protocol']
        period=int(policy['economics']['epoch_seconds'])
        epoch=int(job['epoch'])+1
        boundary=self.pin['genesis']['genesis_time_unix']+epoch*period
        end_ns=boundary*10**9+min(5*10**9,period*10**9//2)
        state=self.packet['state']
        state['height']=33
        live=state['protocol']
        live.update(economics={'next_epoch':str(epoch)},work_anchor_height='33',work_anchor_root='c'*64,
            previous_producer_work={'epoch':job['epoch'],'anchor_height':job['state_height'],
                'anchor_root':job['state_root'],'target':job['network_target']},
            rule_upgrades={'version':'10','producer_work_receipt':'d'*64})

        def time_at(ns):
            seconds,remainder=divmod(ns,10**9)
            stamp=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
            self.packet['signed_header']['header'].update(height='34',time=f'{stamp}.{remainder:09d}Z')
            live['time_ns']=str(ns)

        time_at(end_ns-1)
        controller=self.controller()
        with (
            patch.object(self.engine,'mine') as mine,
            patch.object(self.engine,'submit_pending') as submit,
            patch.object(self.engine,'produce') as create,
        ):
            self.run_ticks(controller,3)
        mine.assert_not_called();submit.assert_not_called();create.assert_not_called()
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(controller._mine_error,'')
        self.assertTrue(self.engine.payment_admission_status(self.key)['ready'])

        live['work_target']='0'*63+'1'
        self.assertTrue(self.engine._attempt_context_changed(self.key,self.packet,self.record))
        live['work_target']=job['network_target']
        time_at(end_ns)
        self.assertTrue(self.engine._attempt_context_changed(self.key,self.packet,self.record))
        self.assertFalse(self.engine.payment_admission_status(self.key)['ready'])
        time_at(end_ns-1)
        live['rule_upgrades']={'version':'9'}
        self.assertTrue(self.engine._attempt_context_changed(self.key,self.packet,self.record))
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(len(self.calls),1)

    def test_an_unsent_successor_waits_behind_the_consumed_predecessor(self):
        self.engine.submit_pending(self.key)
        following=self.engine.produce(self.key,[])['block'];controller=self.controller()
        self.assertEqual(self.engine.pending_broadcasts(self.key),
            ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        with patch.object(self.engine,'mine') as mine, \
                patch.object(self.engine,'submit_pending') as submit, \
                patch.object(self.engine,'produce') as create:
            self.run_ticks(controller,3)
        mine.assert_not_called();submit.assert_not_called();create.assert_not_called()
        self.assertEqual(len(self.calls),1);self.assertEqual(controller._mine_error,'')
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')

    def test_response_timeout_waits_for_verified_selection_before_a_new_core_is_sent(self):
        self._check_response_loss_waits_for_verified_selection(TimeoutError('response expired'))

    def test_disconnected_broadcast_waits_for_verified_selection_before_a_new_core_is_sent(self):
        self._check_response_loss_waits_for_verified_selection(ConnectionAbortedError('response connection lost'))

    def _check_response_loss_waits_for_verified_selection(self,error):
        controller=self.controller();self.engine.mine=Mock(wraps=self.engine.mine)
        send=self.engine.node._rpc
        reconcile=self.engine.reconcile
        verification_interrupted=[]

        def lose_first_response(method,request,*,before_post):
            first=not self.calls
            result=send(method,request,before_post=before_post)
            if first:raise error
            return result
        self.engine.node._rpc=lose_first_response

        def read_selection(key,*args,**kwargs):
            if len(self.calls)==1 and not verification_interrupted:
                verification_interrupted.append(True)
                raise TimeoutError('certificate read expired')
            return reconcile(key,*args,**kwargs)
        self.engine.reconcile=read_selection

        def selected(tick):
            if tick==1:
                self.assertEqual(controller._mine_last_submission['state'],'BROADCAST_OUTCOME_UNKNOWN')
                self.assertFalse(controller._mine_last_submission['payments_executed_asserted'])
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
            if tick==2:
                self.assertEqual(len(self.calls),1)
                self.assertEqual(verification_interrupted,[True])
                self.record.update(sequence='1',rank='1',head=self.identifier)
                self.packet['state']['height']=20
                self.packet['signed_header']['header']['height']='21'
                self.packet['state']['financial_dag']['checkpoint']='1'
        self.run_ticks(controller,3,on_wait=selected)
        self.assertEqual(len(self.calls),2);self.assertEqual(self.engine.mine.call_count,2)
        second=self.engine.pending_broadcasts(self.key)
        self.assertEqual(len(second),1);self.assertNotEqual(second[0][0],self.identifier)
        self.assertEqual(second[0][1],'ATTEMPTED')
        record=self.profile._db.execute('SELECT wire_hash,wire_bytes,core FROM protocol_cores WHERE identifier=?',(self.identifier,)).fetchone()
        self.assertEqual(record,(hashlib.sha256(self.original).hexdigest(),len(self.original),None))
        self.assertEqual(self.profile._meta['protocol_producer']['anchor'],self.pin)
        self.assertEqual(controller._mine_error,'')

    def test_selection_timeout_without_a_consumed_attempt_stops_before_transmission(self):
        controller=self.controller()
        with patch.object(self.engine,'reconcile',side_effect=TimeoutError('certificate read expired')):
            waits=self.run_ticks(controller,3,produce_empty=False)
        self.assertEqual(waits,[])
        self.assertEqual(self.calls,[])
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_OPERATION_UNAVAILABLE')

    def test_owned_registry_read_timeout_only_retries_the_read_before_first_attempt(self):
        controller=self.controller()
        node=self.engine.node
        read=node.selected_verification
        def read_registry(kind,selector,**options):
            if registry.call_count==1:
                raise runtime.OwnedCertificateReadTimeout()
            return read(kind,selector,**options)

        def after_wait(tick):
            if tick==1:
                self.assertEqual(controller._mine_wait,'WAIT_FOR_CERTIFIED_WORK_WINDOW')
                self.assertEqual(controller._producer_events[-1]['reason'],'CREATOR_REGISTRY_READ_TIMEOUT')
                controller._schedule_inbox.assert_not_called()
                controller._fill_drain.assert_not_called()
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                self.assertEqual(self.calls,[])

        with patch.object(node,'selected_verification',side_effect=read_registry) as registry:
            self.run_ticks(controller,2,produce_empty=False,on_wait=after_wait)
        self.assertGreaterEqual(registry.call_count,2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(controller._mine_error,'')

    def test_deferred_registry_read_during_work_keeps_the_original_unsent(self):
        self._check_deferred_registry_read_keeps_the_original_unsent('mine')

    def test_deferred_registry_read_for_successor_still_offers_only_the_ready_prefix(self):
        following=self.engine.produce(self.key,[])['block']
        controller=self.controller()
        original_successor=self.engine.original(following)
        pending=self.engine.pending_broadcasts(self.key)
        mine=self.engine.mine
        claim=Mock()

        def mining(identifier,**options):
            if identifier==following:
                raise runtime.OwnedCertificateReadDeferred('CREATOR_REGISTRY_BUSY')
            return mine(identifier,**options)

        with patch.object(self.engine,'mine',side_effect=mining), \
                patch.object(controller,'_creator_payment_claim',return_value=claim):
            result=controller._submit_mined_prefix(self.key,pending,lambda:None)

        self.assertEqual((result['state'],result['blocks']),('MEMPOOL_ACCEPTED',1))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(len(json.loads(self.calls[0][1])['blocks']),1)
        claim.assert_called_once_with((self.identifier,))
        self.assertEqual(self.engine.pending_broadcasts(self.key),
                         ((self.identifier,'ATTEMPTED'),(following,'UNSENT')))
        self.assertEqual(self.engine.original(following),original_successor)
        self.assertTrue(any(event.get('stage')=='WORK_RESULT' and event.get('reason')=='CREATOR_REGISTRY_BUSY'
                            and event.get('ready_prefix_blocks')==1 for event in controller._producer_events))

    def test_deferred_registry_read_before_claim_keeps_the_original_unsent(self):
        self._check_deferred_registry_read_keeps_the_original_unsent('submit_pending')

    def test_sender_proof_timeout_keeps_paid_prefix_unsent_until_read_recovers(self):
        self._check_sender_proof_deferral(TimeoutError(), 'ACCOUNT_PROOF_READ_TIMEOUT')

    def test_sender_proof_pending_height_keeps_paid_prefix_unsent_until_read_recovers(self):
        reason = 'NATIVE_APP_HEIGHT_PENDING'
        self._check_sender_proof_deferral(runtime.OwnedCertificateReadDeferred(reason), reason)

    def _check_sender_proof_deferral(self, error, reason):
        signed = runtime.wire.decode_payment_document(originals(self.pin, count=2), self.pin)
        following = self.engine.produce(self.key, signed)['block']
        paid_original = self.engine.original(following)
        pending = self.engine.pending_broadcasts(self.key)
        controller = self.controller()
        wallet = Mock()
        wallet.name = 'GuardWallet'
        wallet._tip = None
        wallet._lock = threading.RLock()
        wallet.public_address.return_value = signed[0]['body']['sender']
        controller.accounts[wallet.name] = wallet
        witness = object()

        def after_wait(tick):
            if tick == 1:
                self.assertEqual(controller._producer_events[-1]['reason'], reason)
                self.assertEqual(self.engine.pending_broadcasts(self.key), pending)
                self.assertEqual(self.engine.original(following), paid_original)
                self.assertEqual(self.calls, [])
                wallet._prepare_creator_payment_prefix.assert_not_called()

        with patch.object(runtime.payments, '_sender_witness', side_effect=(error, witness)) as read, \
                patch.object(self.engine, 'produce', wraps=self.engine.produce) as sign:
            self.run_ticks(controller, 3, produce_empty=False, on_wait=after_wait)

        self.assertEqual(read.call_count, 2)
        wallet.remember_account.assert_called_once_with(witness, verifier=(self.engine.node.binary, self.engine.node._stamp))
        wallet._prepare_creator_payment_prefix.return_value.assert_called_once_with(2)
        sign.assert_not_called()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),
                         ((self.identifier, 'ATTEMPTED'), (following, 'ATTEMPTED')))
        self.assertEqual(controller._mine_error, '')

    def test_owned_registry_transport_timeout_during_work_keeps_the_original_unsent(self):
        self._check_deferred_registry_read_keeps_the_original_unsent('mine',runtime.OwnedCertificateReadTimeout())

    def test_owned_registry_transport_timeout_before_claim_keeps_the_original_unsent(self):
        self._check_deferred_registry_read_keeps_the_original_unsent('submit_pending',runtime.OwnedCertificateReadTimeout())

    def _check_deferred_registry_read_keeps_the_original_unsent(self,method,error=None):
        controller=self.controller()
        run=getattr(self.engine,method)
        error=error or runtime.OwnedCertificateReadDeferred('CREATOR_REGISTRY_BUSY')

        def prepare(*args,**kwargs):
            if operation.call_count==1:
                raise error
            return run(*args,**kwargs)

        def after_wait(tick):
            if tick==1:
                self.assertEqual(controller._mine_wait,'WAIT_FOR_CERTIFIED_WORK_WINDOW')
                self.assertEqual(controller._producer_events[-1]['reason'],error.reason)
                self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))
                self.assertEqual(self.engine.original(self.identifier),self.original)
                self.assertEqual(self.calls,[])

        with patch.object(self.engine,method,side_effect=prepare) as operation:
            self.run_ticks(controller,3,produce_empty=False,on_wait=after_wait)
        self.assertEqual(operation.call_count,2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(controller._mine_error,'')

    def test_deferred_read_error_after_claim_cannot_enter_the_unsent_retry(self):
        controller=self.controller()

        def interrupt(method,request,*,before_post):
            before_post()
            self.calls.append((method,request))
            raise runtime.OwnedCertificateReadDeferred('CREATOR_REGISTRY_BUSY')

        with patch.object(self.engine.node,'_rpc',side_effect=interrupt):
            self.run_ticks(controller,3,produce_empty=False)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'ATTEMPTED'),))
        self.assertEqual(controller._mine_error,'GG_VALIDATOR_QUERY_REJECTED')

    def test_legacy_unknown_waits_for_review_without_extending_its_finite_duration(self):
        legacy=deepcopy(self.profile._meta['protocol_producer'])
        legacy['schema']=producer.LEGACY_SCHEMA;legacy.pop('broadcast')
        self.engine._save(legacy);self.cold();controller=self.controller()
        with patch.object(self.engine,'mine') as mine, \
                patch.object(self.engine,'submit_pending') as submit, \
                patch.object(self.engine,'produce') as create:
            waits=self.run_ticks(controller,100,duration=.6)
        self.assertEqual(len(waits),3);mine.assert_not_called();submit.assert_not_called();create.assert_not_called()
        self.assertAlmostEqual(sum(waits),.6)
        self.assertEqual(controller._mine_wait,'REVIEW_REQUIRED');self.assertEqual(controller._mine_error,'')
        self.assertEqual(self.calls,[]);self.assertEqual(self.engine.original(self.identifier),self.original)
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'LEGACY_UNKNOWN'),))

    def test_cached_transport_outcome_only_enters_selection_wait(self):
        controller=self.controller()
        def seen(method,request,*,before_post):
            before_post();self.calls.append((method,request));raise BroadcastPreviouslySeen()
        self.engine.node._rpc=seen
        self.run_ticks(controller,3)
        self.assertEqual(len(self.calls),1);self.assertEqual(controller._mine_error,'')
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')

    def test_cancellation_after_mining_prevents_the_first_broadcast(self):
        controller=self.controller()
        def stop(*args,**kwargs):controller._mine_cancel.set()
        with patch.object(self.engine,'mine',side_effect=stop):
            self.run_ticks(controller,1)
        self.assertEqual(self.calls,[]);self.assertEqual(controller._mine_error,'')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_public_stop_signals_worker_while_its_command_lane_is_held(self):
        controller=self.controller()
        with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_COMMAND'):
            controller.dispatch('protocol.mine_stop',{'unexpected':True})
        self.assertFalse(controller._mine_cancel.is_set())
        with patch.object(controller,'snapshot',return_value={'state':'STOPPED'}):
            with controller._control:
                thread=threading.Thread(target=controller.dispatch,args=('protocol.mine_stop',{}),daemon=True)
                thread.start()
                try:self.assertTrue(controller._mine_cancel.wait(1))
                finally:controller._mine_cancel.set()
            thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_another_local_worker_winning_between_read_and_mine_only_causes_wait(self):
        controller=self.controller();mine=self.engine.mine
        def race(identifier,**options):
            self.engine.submit_pending(self.key)
            return mine(identifier,**options)
        with patch.object(self.engine,'mine',side_effect=race) as mining:
            self.run_ticks(controller,3)
        mining.assert_called_once();self.assertEqual(len(self.calls),1)
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(controller._mine_error,'')

    def test_another_local_worker_winning_before_submit_cannot_trigger_a_second_post(self):
        controller=self.controller();submit=self.engine.submit_pending
        def race(key,**options):
            submit(key)
            return submit(key,**options)
        with patch.object(self.engine,'submit_pending',side_effect=race) as submission:
            self.run_ticks(controller,3)
        submission.assert_called_once();self.assertEqual(len(self.calls),1)
        self.assertEqual(controller._mine_wait,'WAITING_FOR_CREATOR_SELECTION')
        self.assertEqual(controller._mine_error,'')

    def test_invalid_work_stays_terminal_and_is_not_reclassified_as_wait(self):
        controller=self.controller()
        with patch.object(self.engine,'mine',side_effect=ValueError('GG_MINING_WORK_INVALID')) as mine:
            self.run_ticks(controller,1)
        mine.assert_called_once();self.assertEqual(controller._mine_error,'GG_MINING_WORK_INVALID')
        self.assertIsNone(controller._mine_wait);self.assertEqual(self.calls,[])

    def test_duration_expiring_during_mining_does_not_authorize_the_first_post(self):
        controller=self.controller();clock=[100.]
        def finish_at_deadline(*args,**options):clock[0]=101.
        with patch.object(runtime.time,'monotonic',side_effect=lambda:clock[0]), \
                patch.object(self.engine,'mine',side_effect=finish_at_deadline), \
                patch.object(controller._mine_cancel,'wait') as wait:
            controller._mine(self.key,1)
        wait.assert_not_called();self.assertEqual(self.calls,[])
        self.assertIsNone(controller._mine_until)
        self.assertEqual(controller._mine_error,'GG_PROTOCOL_WORK_STOPPED')
        self.assertEqual(self.engine.pending_broadcasts(self.key),((self.identifier,'UNSENT'),))

    def test_missing_or_invalid_protected_marker_stops_before_any_work(self):
        for value in (None,'ATTEMPTED_BUT_RESETTABLE'):
            state=deepcopy(self.profile._meta['protocol_producer'])
            state['broadcast']={} if value is None else {self.identifier:value}
            self.engine._save(state);controller=self.controller()
            with patch.object(self.engine,'mine') as mine,patch.object(self.engine,'submit_pending') as submit:
                self.run_ticks(controller,1)
            mine.assert_not_called();submit.assert_not_called()
            self.assertEqual(controller._mine_error,'GG_PROTOCOL_BROADCAST_STORE')
        self.assertEqual(self.calls,[])

    def test_public_snapshot_retains_the_explicit_review_reason(self):
        controller=runtime.ProtocolRuntime();controller._mine_wait='REVIEW_REQUIRED'
        snapshot=controller.snapshot()['protocol_network']
        self.assertFalse(snapshot['worker_active']);self.assertEqual(snapshot['worker_wait'],'REVIEW_REQUIRED')

    def test_another_node_cannot_inherit_the_previous_source_wait_reason(self):
        controller=runtime.ProtocolRuntime();controller._mine_wait='REVIEW_REQUIRED'
        controller._reset_observation()
        self.assertIsNone(controller.snapshot()['protocol_network']['worker_wait'])

    def test_stopped_worker_keeps_slot_outcome_until_node_observation_resets(self):
        controller=self.controller()
        controller.node=SimpleNamespace(role='VALIDATOR',anchor=self.pin,node_key=self.engine.node.node_key,
            profile=SimpleNamespace(name='DisposableNative'),settings={'peers':[]},_alive=lambda:True)
        expected={'1':{'state':'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED',
                       'reason':'GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED'}}
        controller._mine_slot_states=deepcopy(expected)
        network=controller.snapshot()['protocol_network']
        self.assertFalse(network['worker_active'])
        self.assertEqual(network['worker_producer_states'],expected)
        controller._reset_observation()
        self.assertEqual(controller.snapshot()['protocol_network']['worker_producer_states'],{})


if __name__=='__main__':unittest.main()
