import unittest
from unittest.mock import patch
from types import SimpleNamespace
import ast
import json
import tempfile
from pathlib import Path

from backend.gg_native_resources import MiB, resolve
from backend.gg_node_device_plan import plan


class NodeDevicePlanTests(unittest.TestCase):
    def test_owned_kernel_budget_is_adjustable_while_light_proof_recovers(self):
        import threading
        from backend import gg_native_process_policy,gg_native_resources as resources
        from backend.gg_protocol_runtime import ProtocolRuntime

        controller=ProtocolRuntime()
        self.addCleanup(controller.close)
        owner=SimpleNamespace(_closed=False,_failed=False)
        planned=plan('LIGHT',{'cpu_percent':1},device=self.device())
        work=resources.LiveWorkBudget(resolve(planned['resources']),transport_only=True)
        work.configure({'overall':20})
        stopped=threading.Event()
        local=SimpleNamespace(owner=owner,_stop_signal=stopped,_alive=lambda:True,
            process_ready=lambda:False,work_budget=work,
            resource_observation=lambda:{'kernel':{'verified':True,'group':{
                'verified':True,'provider':'WINDOWS_JOB_OBJECT'}}})
        controller.owner=owner
        controller.node=local
        def detach():
            controller.node=None
            controller.owner=None
        self.addCleanup(detach)
        with patch.object(gg_native_process_policy,'set_owner_cpu_percent',return_value={'cpu_rate_percent':1}) as apply:
            result=controller.dispatch('protocol.node_resources',{'budget':{'overall':100}})
            self.assertEqual(result['state'],'RESOURCES_APPLIED')
            apply.assert_called_once_with(owner,1.0)
            self.assertEqual(controller.dispatch('protocol.node_cpu',{'percent':1})['cpu_rate_percent'],1)
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_NODE_RECOVERING'):
                controller._node()
            stopped.set()
            with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_TARGET_STOPPED'):
                controller.dispatch('protocol.node_resources',{'budget':{'overall':80}})
            self.assertEqual(apply.call_count,2)

    def test_start_budget_saves_before_any_node_and_is_loaded_by_new_work_controller(self):
        from backend import gg_protocol_connections as connections,gg_native_resources as resources
        from backend.gg_protocol_runtime import ProtocolRuntime
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory(prefix='gg-start-budget-') as owned, ArtifactBudget(Path(owned)), \
                patch.object(connections,'root',return_value=Path(owned)/'settings'):
            controller=ProtocolRuntime()
            try:
                baseline=controller.snapshot()['device_work_budget']
                args={'budget':{'cpu':37,'network':15},'automatic':True,'ram_mib':8,
                    'expected_epoch':baseline['epoch'],'expected_revision':baseline['revision']}
                saved=controller.dispatch('protocol.node_resources',args)['work_budget']
                self.assertEqual(saved,controller.snapshot()['device_work_budget'])
                self.assertEqual(saved['activity'],'PRESTART')
                self.assertIsNone(controller.node)
                self.assertIsNone(controller.owner)
                self.assertEqual(controller.accounts,{})
                with self.assertRaisesRegex(ValueError,'RESOURCES_SOURCE_CHANGED'):
                    controller.dispatch('protocol.node_resources',args)
                started=resources.starting_work_budget(resources.LOW).snapshot()
                self.assertEqual(started['budget']['cpu'],37)
                self.assertEqual(started['budget']['network'],15)
                self.assertEqual(started['ram_mib'],8)
                self.assertTrue(started['automatic'])
            finally:controller.close()

    def device(self, cpu=4, mb=4096):
        return dict(logical_cpus=cpu, available_bytes=mb*MiB)

    def test_two_user_roles_use_same_valid_native_policy_without_mining(self):
        for role in ('LIGHT', 'REPLICA'):
            with self.subTest(role=role):
                value = plan(role, device=self.device())
                resolve(value['resources'])
                self.assertEqual(value['role'], role)
                self.assertFalse(value['mining_requested'])
                self.assertFalse(value['production_requested'])
                self.assertFalse(value['consensus_membership_granted'])
                self.assertFalse(value['limits_applied'])

    def test_smaller_and_larger_devices_receive_different_thread_and_memory_requests(self):
        small = plan('REPLICA', device=self.device(1, 1024))
        large = plan('REPLICA', device=self.device(64, 65536))
        self.assertEqual(small['resources']['go_max_procs'], 1)
        self.assertEqual(small['resources']['process_memory_bytes'], 512*MiB)
        self.assertEqual(large['resources']['go_max_procs'], 16)
        self.assertEqual(large['resources']['process_memory_bytes'], 4096*MiB)

    def test_explicit_user_limits_survive_device_detection(self):
        value = plan('LIGHT', {'cpu_percent': 12.5, 'memory_mb': 768, 'threads': 3}, device=self.device(8))
        resource = resolve(value['resources'])
        self.assertEqual(resource.owner_cpu_basis_points, 1250)
        self.assertEqual(resource.go_max_procs, 3)
        self.assertEqual(resource.process_memory_bytes, 768*MiB)
        self.assertEqual(value['automatic'], dict(threads=False, memory=False))

    def test_low_available_memory_is_reported_without_claiming_a_reservation_or_applied_limits(self):
        value = plan('LIGHT', device=self.device(1, 160))
        self.assertTrue(value['memory_pressure'])
        self.assertFalse(value['native_process_memory_is_reservation'])
        self.assertFalse(value['limits_applied'])
        self.assertEqual(resolve(value['resources']).go_max_procs, 1)

    def test_invalid_limits_and_impossible_user_request_do_not_silently_change_role(self):
        invalid = [{'cpu_percent': True}, {'cpu_percent': float('nan')}, {'cpu_percent': 0},
                   {'memory_mb': 128}, {'memory_mb': 8192}, {'threads': 0}, {'threads': 8},
                   {'mining': True}, {'threads': True}]
        for limits in invalid:
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                plan('LIGHT', limits, device=self.device())
        with self.assertRaises(ValueError):
            plan('FULL', device=self.device())

    def test_bounded_worker_count_on_large_hardware(self):
        value = plan('REPLICA', {'cpu_percent': 100}, device=self.device(4096, 65536))
        self.assertEqual(resolve(value['resources']).go_max_procs, 256)

    def test_device_is_sampled_only_when_no_explicit_measurement_is_supplied(self):
        with patch('backend.gg_node_device_plan.device_snapshot', return_value=self.device(8)) as sample:
            self.assertEqual(plan('LIGHT')['device']['logical_cpus'], 8)
            sample.assert_called_once()

    def test_cli_service_and_desktop_adapter_return_the_same_plan_without_opening_profiles(self):
        from backend import gg_protocol_setup
        from backend.terminal_service import TerminalService
        root = Path(__file__).resolve().parents[1]
        tree = ast.parse((root/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'networkDevicePlan')
        node.decorator_list = []
        scope = {'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), '<desktop adapter>', 'exec'), scope)
        limits = {'cpu_percent':20, 'threads':1}
        with patch('backend.gg_node_device_plan.device_snapshot', return_value=self.device(8)), \
                patch('backend.terminal_service.assets.bootstrap'), \
                patch.object(gg_protocol_setup, '_module', side_effect=AssertionError('No provisioning for device sizing')):
            service = TerminalService()
            try:
                cli = service.dispatch('protocol.device_plan', {'role':'LIGHT', 'limits':limits})
                desktop = json.loads(scope['networkDevicePlan'](SimpleNamespace(), 'LIGHT', json.dumps(limits)))
                self.assertEqual(cli, desktop)
                runtime = service._protocol_runtime
                self.assertIsNone(runtime.owner)
                self.assertIsNone(runtime.node)
                self.assertEqual(runtime.accounts, {})
            finally:
                service.close()

    def test_desktop_queued_connect_is_superseded_by_priority_stop(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='networkConnectionRequest')
        node.decorator_list=[]
        scope={'json':json}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])), '<network adapter>','exec'),scope)
        calls,queued=[],[]
        service=SimpleNamespace(dispatch=lambda command,values:calls.append((command,values)) or {},
                                request_stop=lambda:calls.append(('request_stop',{})))
        ui=SimpleNamespace(submit=lambda name,callback:queued.append(callback) or '{}',
                           interrupt=lambda name,callback:queued.append(callback) or '{}')
        host=SimpleNamespace(_network_connection_service=lambda:service,_network_connection_ui_runtime=lambda:ui)
        request=scope['networkConnectionRequest']
        request(host,'connect',json.dumps({'role':'LIGHT','expected_generation':0}))
        request(host,'disconnect','{}')
        queued[1]()
        queued[0]()
        self.assertEqual(calls,[('request_stop',{}),('protocol.node_stop',{}),('protocol.status',{})])
