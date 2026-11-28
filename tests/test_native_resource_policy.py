"""Actual kernel readback for finite SERVER profiles, within old test budgets."""
import ctypes
import os
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_native_resources as resources
from backend import gg_native_process_policy as policy,gg_testnet_process as finite
from tests.test_native_process_policy import NativeProcessPolicyTests as ExistingFixture


class NativeServerKernelPolicyTests(unittest.TestCase):
    setUp=ExistingFixture.setUp
    close_owners=ExistingFixture.close_owners
    owner=ExistingFixture.owner
    child=ExistingFixture.child

    def server(self,**changes):
        value=dict(mode="SERVER",go_max_procs=32,verify_workers=32,go_heap_bytes=256*resources.MiB,
            process_memory_bytes=512*resources.MiB,virtual_bytes=8*resources.GiB,open_files=1024,
            owner_memory_bytes=1024*resources.MiB,owner_cpu_basis_points=5000,maximum_native_children=2)
        value.update(changes)
        return resources.NativeResources(**value)

    def attach(self,child,owner,profile):
        lease=policy.contain_owned_native(child,owner,resources=profile)
        self.addCleanup(lease.close)
        return lease

    def test_server_kernel_readback_preserves_exact_leaf_and_honest_platform_scope(self):
        selected=self.server();owner=self.owner();child=self.child()
        lease=self.attach(child,owner,selected);facts=lease.facts;group=facts["group"]
        self.assertTrue(facts["verified"]);self.assertTrue(group["verified"])
        self.assertEqual(facts["resource_profile"],selected.wire())
        self.assertEqual(group["resource_profile"],selected.wire())
        self.assertIsNone(facts["cpu_seconds"])
        if os.name=="nt":
            self.assertGreaterEqual(group["lifetime_cpu_seconds"],0)
            self.assertEqual(facts["memory_bytes"],512*resources.MiB)
            self.assertEqual(facts["active_process_limit"],1)
            self.assertEqual(group["owner_aggregate_memory_bytes"],1024*resources.MiB)
            self.assertTrue(group["owner_aggregate_memory_enforced"])
            self.assertEqual(group["cpu_rate_percent"],50)
            actual=finite._ExtendedLimits();handle=lease._group
            self.assertTrue(handle._kernel.QueryInformationJobObject(handle._job,9,
                ctypes.byref(actual),ctypes.sizeof(actual),None))
            self.assertEqual(actual.job_memory,selected.owner_memory_bytes)
            self.assertEqual(actual.basic.active_processes,2)
            self.assertTrue(actual.basic.flags & 0x200)
            self.assertFalse(actual.basic.flags & (finite._PROCESS_TIME|0x4))
        else:
            self.assertEqual(facts["data_bytes"],512*resources.MiB)
            self.assertEqual(facts["virtual_address_bytes"],8*resources.GiB)
            self.assertEqual(facts["open_files"],1024)
            self.assertFalse(group["owner_aggregate_memory_enforced"])
            self.assertIsNone(group["owner_aggregate_memory_bytes"])
            self.assertIsNone(group["cpu_rate_percent"])
            self.assertIsNone(group["lifetime_cpu_seconds"])
            self.assertEqual(group["child_count_enforcement"],"APPLICATION_REGISTRY")
        self.assertIsNone(child.poll())

    def test_live_owner_cannot_switch_or_quietly_widen_profile_and_sibling_survives(self):
        owner=self.owner();selected=self.server();first=self.child()
        original=self.attach(first,owner,selected)
        excess=self.child();changed=self.server(owner_memory_bytes=2048*resources.MiB)
        with self.assertRaisesRegex(ValueError,"OWNER_RESOURCE_PROFILE_CHANGED"):
            policy.contain_owned_native(excess,owner,resources=changed)
        excess.wait(timeout=5);self.assertIsNone(first.poll())
        self.assertEqual(original.facts["group"]["resource_profile"],selected.wire())
        second=self.child();self.attach(second,owner,selected)
        third=self.child()
        with self.assertRaises((ValueError,RuntimeError)):policy.contain_owned_native(third,owner,resources=selected)
        third.wait(timeout=5)
        self.assertIsNone(first.poll());self.assertIsNone(second.poll())
        owner.close();first.wait(timeout=5);second.wait(timeout=5)

    @unittest.skipUnless(os.name=="nt","Actual queried Windows aggregate CPU cap")
    def test_prestart_budget_is_read_back_before_native_child_assignment(self):
        owner=self.owner();profile=self.server(owner_cpu_basis_points=2500)
        rates=[];attach=policy._Group.attach

        def observe(group,child):
            actual=policy._CpuRate()
            self.assertTrue(group._kernel.QueryInformationJobObject(group._job,policy._CPU_RATE_INFORMATION,
                ctypes.byref(actual),ctypes.sizeof(actual),None))
            self.assertEqual(actual.flags,policy._CPU_ENABLE|policy._CPU_HARD_CAP)
            rates.append(actual.rate)
            return attach(group,child)

        with patch.object(policy._Group,'attach',observe):
            for overall,cpu in ((20,100),(100,20),(20,50),(100,100)):
                defaults={'budget':{**resources.ResourceBudget().public(),'overall':overall,'cpu':cpu},
                    'automatic':False,'ram_mib':None}
                with patch.object(resources,'read_work_defaults',return_value=defaults):
                    node=SimpleNamespace(work_budget=resources.starting_work_budget(profile))
                child=self.child()
                lease=policy.contain_owned_native(child,owner,resources=profile,
                    initial_cpu_percent=resources.startup_work_cpu(node))
                try:self.assertIsNone(child.poll())
                finally:lease.close()
        self.assertEqual(rates,[500,500,250,2500])

    @unittest.skipUnless(os.name=='nt','Actual queried Windows aggregate CPU cap')
    def test_explicit_start_budget_paces_gpu_and_sets_only_its_native_group(self):
        defaults={'budget':{**resources.ResourceBudget().public(),'overall':20},
            'automatic':False,'ram_mib':8}
        saved=deepcopy(defaults)
        with patch.object(resources,'read_work_defaults',return_value=defaults):
            work=resources.starting_work_budget(resources.LOW,
                override={'overall':100,'cpu':5,'gpu':5,'network':100})
            other=resources.starting_work_budget(resources.LOW)
            relative_ram=resources.starting_work_budget(resources.LOW,override={'ram':25})
        self.assertEqual(defaults,saved)
        self.assertEqual(work.ram_mib,8)
        self.assertIsNone(relative_ram.ram_mib)
        self.assertEqual(relative_ram.budget.ram,25)
        self.assertEqual(work.gpu_queue_cap_percent(),5)
        self.assertEqual(work.submission_transport_rate(),resources.LOW.sdk_rates()['sdk_send_bytes_per_second'])
        for budget,expected in ((work,5),(other,20)):
            owner=self.owner('Owner'+str(expected))
            child=self.child()
            lease=policy.contain_owned_native(child,owner,resources=resources.LOW,
                initial_cpu_percent=resources.startup_work_cpu(SimpleNamespace(work_budget=budget)))
            self.addCleanup(lease.close)
            self.assertEqual(lease.facts['group']['cpu_rate_percent'],expected)
            self.assertIsNone(child.poll())

    @unittest.skipUnless(os.name=="nt","Actual queried Windows aggregate CPU cap")
    def test_server_cpu_update_cannot_exceed_selected_cap(self):
        owner=self.owner();child=self.child();lease=self.attach(child,owner,self.server())
        with self.assertRaisesRegex(ValueError,"CPU_RATE_PROFILE_LIMIT"):policy.set_owner_cpu_percent(owner,50.01)
        self.assertIsNone(child.poll());self.assertEqual(lease.facts["group"]["cpu_rate_percent"],50)
        self.assertEqual(policy.set_owner_cpu_percent(owner,25)["cpu_rate_percent"],25)

    @unittest.skipUnless(os.name=="nt","Actual queried Windows aggregate CPU cap")
    def test_live_work_budget_respects_bottleneck_and_keeps_native_child(self):
        owner=self.owner();child=self.child();profile=self.server()
        lease=self.attach(child,owner,profile)
        work=resources.LiveWorkBudget(profile)
        original=work.snapshot()
        current=work.configure({'cpu':20,'network':10},expected_epoch=original['epoch'],
            expected_revision=original['revision'],apply_cpu=lambda value:policy.set_owner_cpu_percent(owner,value))
        self.assertEqual(current['budget']['cpu'],20)
        self.assertIsNone(current['effective']['cpu'])
        self.assertEqual(current['effective']['network'],10)
        self.assertIsNone(current['effective']['gpu'])
        self.assertEqual(lease.facts['group']['cpu_rate_percent'],10)
        self.assertIsNone(child.poll())
        with self.assertRaisesRegex(ValueError,'RESOURCES_SOURCE_CHANGED'):
            work.configure({'network':50},expected_epoch=original['epoch'],expected_revision=original['revision'])
        self.assertEqual(work.snapshot(),current)

        # Equal selected percentages can imply different effective CPU caps.
        work.observe_submission(5_000_000,1_000_000,10_000_000)
        self.assertEqual(work.snapshot()['bottlenecks'],['network'])
        self.assertLess(work.snapshot()['effective']['cpu'],5)
        self.assertEqual(work.scale(1000),42)

        apply_cpu=lambda value:policy.set_owner_cpu_percent(owner,value)
        combined=work.configure({'overall':20},apply_cpu=apply_cpu)
        self.assertEqual(combined['budget']['cpu'],20)
        self.assertEqual(lease.facts['group']['cpu_rate_percent'],2)
        adjusted=work.configure({'cpu':50},apply_cpu=apply_cpu)
        self.assertEqual(adjusted['budget']['overall'],20)
        self.assertEqual(lease.facts['group']['cpu_rate_percent'],5)
        self.assertIsNone(child.poll())

        def reject_cpu(value):
            self.assertEqual(value,10)
            raise RuntimeError('PUBLIC kernel refusal')

        with self.assertRaisesRegex(RuntimeError,'PUBLIC kernel refusal'):
            work.configure({'overall':40},apply_cpu=reject_cpu)
        self.assertEqual(work.snapshot(),adjusted)
        self.assertEqual(lease.facts['group']['cpu_rate_percent'],5)

    def test_automatic_budget_wakes_on_work_and_returns_to_zero_without_changing_ceilings(self):
        work=resources.LiveWorkBudget(None)
        work.observe_submission(64_000,250_000_000,300_000_000)
        idle=work.configure({'network':10,'cpu':20},automatic=True)
        self.assertEqual(idle['activity'],'IDLE')
        self.assertEqual(idle['submission_bytes_per_second'],0)
        self.assertEqual(idle['effective']['cpu'],0)
        with work.working():
            running=work.snapshot()
            self.assertEqual(running['activity'],'ACTIVE')
            self.assertEqual(running['bottlenecks'],['cpu'])
            self.assertEqual(running['effective']['cpu'],20)
            self.assertEqual(running['effective']['network'],1)
        self.assertEqual(work.snapshot(),idle)

    def test_transport_timing_uses_configured_network_allowance_with_cpu_limited_credits(self):
        work=resources.LiveWorkBudget(None)
        baseline=work.submission_transport_rate()
        work.configure({'cpu':20})
        work.observe_submission(64_000,250_000_000,300_000_000)
        self.assertEqual(work.snapshot()['bottlenecks'],['cpu'])
        self.assertLess(work.submission_rate(),baseline)
        self.assertEqual(work.submission_transport_rate(),baseline)

        work.configure({'overall':20,'network':50})
        self.assertEqual(work.submission_transport_rate(),baseline//10)
        self.assertLess(work.submission_rate(),work.submission_transport_rate())


if __name__=="__main__":unittest.main()
