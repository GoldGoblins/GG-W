"""Driver counters are bounded, explicitly aged and never infer model memory."""
from __future__ import annotations

from contextlib import ExitStack, nullcontext
import copy
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import windows_gpu_telemetry as gpu
from backend import windows_telemetry as metrics

A = "luid_0x00000000_0x00001234_phys_0"
B = "luid_0x00000000_0x00005678_phys_0"


def fixture():
    return {
        "adapters": {"available": True, "truncated": False, "rows": [
            {"Name": A, "DedicatedUsage": 4096, "SharedUsage": 2048}]},
        "processes": {"available": True, "truncated": False, "rows": [
            {"Name": "pid_11_" + A, "DedicatedUsage": 1024, "SharedUsage": 512},
            {"Name": "pid_22_" + A, "DedicatedUsage": 2048, "SharedUsage": 128}]},
        "engines": {"available": True, "truncated": False, "rows": [
            {"Name": "pid_11_" + A + "_eng_0_engtype_3D", "UtilizationPercentage": 20},
            {"Name": "pid_22_" + A + "_eng_0_engtype_3D", "UtilizationPercentage": 30},
            {"Name": "pid_11_" + A + "_eng_1_engtype_Copy", "UtilizationPercentage": 40}]}}


class CounterParsingTests(unittest.TestCase):
    def test_busiest_engine_and_allocation_bytes_have_distinct_scope(self):
        value = gpu.parse_counters(fixture())
        self.assertEqual(value["gpu_busy"], 50)
        self.assertEqual(value["gpus"][0]["dedicated_used_bytes"], 4096)
        self.assertEqual(value["gpus"][0]["shared_used_bytes"], 2048)
        self.assertIsNone(value["gpus"][0]["memory_total_bytes"])
        self.assertIsNone(value["gpus"][0]["temp_c"])
        self.assertEqual(value["gpu_processes"][1]["pid"], 22)
        self.assertEqual(value["gpu_processes"][1]["dedicated_used_bytes"], 2048)
        self.assertNotIn("model", json.dumps(value))

    def test_real_zero_counters_are_known(self):
        raw = fixture()
        for row in raw["engines"]["rows"]:
            row["UtilizationPercentage"] = 0
        raw["adapters"]["rows"][0]["DedicatedUsage"] = 0
        value = gpu.parse_counters(raw)
        self.assertEqual(value["gpu_busy"], 0)
        self.assertEqual(value["gpus"][0]["dedicated_used_bytes"], 0)
        self.assertIsNone(value["error"])

    def test_second_adapter_and_hardware_engine_are_not_summed_together(self):
        raw = fixture()
        raw["adapters"]["rows"].append({"Name": B, "DedicatedUsage": 8192, "SharedUsage": 0})
        raw["engines"]["rows"].append({"Name": "pid_33_" + B + "_eng_0_engtype_Video Decode 1",
                                        "UtilizationPercentage": 70})
        value = gpu.parse_counters(raw)
        self.assertEqual(value["gpu_busy"], 70)
        self.assertEqual([row["busy"] for row in value["gpus"]], [50, 70])

    def test_engine_context_sum_is_capped_at_capacity(self):
        raw = fixture()
        raw["engines"]["rows"][0]["UtilizationPercentage"] = 80
        self.assertEqual(gpu.parse_counters(raw)["gpu_busy"], 100)

    def test_unavailable_engine_keeps_memory_without_inventing_idle_gpu(self):
        raw = fixture()
        raw["engines"] = {"available": False, "truncated": False, "rows": []}
        value = gpu.parse_counters(raw)
        self.assertIsNone(value["gpu_busy"])
        self.assertTrue(value["partial"])
        self.assertEqual(value["gpus"][0]["dedicated_used_bytes"], 4096)

    def test_truncated_duplicate_or_invalid_engine_cannot_establish_total(self):
        for mode in ("truncated", "duplicate", "renamed_duplicate", "invalid"):
            raw = fixture()
            if mode == "truncated":
                raw["engines"]["truncated"] = True
            elif mode == "duplicate":
                raw["engines"]["rows"].append(raw["engines"]["rows"][0])
            elif mode == "renamed_duplicate":
                original = raw["engines"]["rows"][0]
                raw["engines"]["rows"].append(dict(original,
                    Name=original["Name"].replace("engtype_3D", "engtype_Copy")))
            else:
                raw["engines"]["rows"][0]["UtilizationPercentage"] = 101
            with self.subTest(mode=mode):
                value = gpu.parse_counters(raw)
                self.assertIsNone(value["gpu_busy"])
                self.assertTrue(value["partial"])

    def test_invalid_memory_does_not_turn_into_zero(self):
        for number in (True, -1, float("nan"), float("inf"), "1024", 2**4096):
            raw = fixture()
            raw["adapters"]["rows"][0]["DedicatedUsage"] = number
            with self.subTest(number=type(number).__name__):
                value = gpu.parse_counters(raw)
                self.assertIsNone(value["gpus"][0]["dedicated_used_bytes"])
                self.assertTrue(value["partial"])

    def test_unrecognized_instance_and_out_of_range_pid_are_ignored(self):
        raw = fixture()
        raw["processes"]["rows"] = [
            {"Name": "private user supplied arbitrary name", "DedicatedUsage": 5, "SharedUsage": 5},
            {"Name": "pid_4294967296_" + A, "DedicatedUsage": 5, "SharedUsage": 5}]
        result = gpu.parse_counters(raw)
        self.assertEqual(result["gpu_processes"], [])
        self.assertTrue(result["partial"])
        self.assertNotIn("private user", json.dumps(result))

    def test_process_budget_is_enforced_and_marked_partial(self):
        raw = fixture()
        raw["processes"]["rows"] = [{"Name": "pid_" + str(i + 1) + "_" + A,
            "DedicatedUsage": i, "SharedUsage": 0} for i in range(gpu.MAX_PROCESSES + 1)]
        result = gpu.parse_counters(raw)
        self.assertEqual(len(result["gpu_processes"]), gpu.MAX_PROCESSES)
        self.assertTrue(result["partial"])

    def test_entirely_missing_or_wrong_payload_is_unknown(self):
        for raw in (None, [], {}, {"adapters": {"rows": []}}):
            with self.subTest(raw=raw):
                result = gpu.parse_counters(raw)
                self.assertIsNone(result["gpu_busy"])
                self.assertEqual(result["gpus"], [])
                self.assertTrue(result["error"])


class EngineWindowTests(unittest.TestCase):
    def test_delta_sums_contexts_of_same_engine_and_never_sums_devices(self):
        before = {(11, A, 0): (100, 1000), (22, A, 0): (100, 1000),
                  (11, A, 1): (100, 1000), (33, B, 0): (100, 1000)}
        after = {(11, A, 0): (300, 2000), (22, A, 0): (400, 2000),
                 (11, A, 1): (500, 2000), (33, B, 0): (200, 2000)}
        self.assertEqual(gpu._interval_busy(before, after), 50.0)
        self.assertIsNone(gpu._interval_busy(before, {key: value for key, value in after.items() if key[0] != 33}))
        self.assertIsNone(gpu._interval_busy(before, before))
        self.assertIsNone(gpu._interval_busy(after, {key: (0, 3000) for key in after}))
        self.assertEqual(gpu._interval_busy(after, {key: (value[0], 3000) for key, value in after.items()}), 0.0)

    def test_window_keeps_gaps_unknown_and_never_attributes_reused_pid(self):
        nominal = 10**18
        first = {(11, A, 0): (0, 1000), (22, A, 0): (0, 1000)}
        second = {(11, A, 0): (2, 1020), (22, A, 0): (4, 1020)}
        third = {(11, A, 0): (4, 1040), (22, A, 0): (8, 1040)}
        frames = iter([(nominal, 1000, first), (nominal+10**9, 1000, second),
                       ValueError('failed collection'), (nominal+3*10**9, 1000, third)])

        def read():
            value = next(frames)
            if isinstance(value, ValueError):
                raise value
            return value

        births = {11: iter([10, 10, 10, 10]), 22: iter([20, 20, 21, 21]), 33: iter([30, 30, 30, 30])}
        def process(pid):
            return SimpleNamespace(create_time=lambda: next(births[pid]))

        with patch.object(gpu.os, 'name', 'nt'), patch.object(gpu, '_engine_query', return_value=nullcontext(read)), \
                patch.object(gpu.time, 'time_ns', return_value=nominal), \
                patch.object(gpu.time, 'monotonic_ns', return_value=1), patch.object(gpu.time, 'sleep'), \
                patch('psutil.Process', side_effect=process):
            result = gpu.engine_window(3, {'A': [11], 'B': [22], 'E': [33]})
        rows = result['intervals']
        self.assertEqual([row['aligned_to_schedule'] for row in rows], [True, False, False])
        self.assertEqual([row['physical_busy_percent'] for row in rows], [30.0, None, None])
        self.assertEqual([row['cohort_busy_percent'] for row in rows], [None, None, None])
        self.assertEqual(rows[0]['process_group_busy_percent'], {'A': 10.0, 'B': None, 'E': None})
        self.assertIsNone(rows[1]['through_unix_ns'])
        self.assertIsNone(rows[2]['from_unix_ns'])
        self.assertNotIn(A, json.dumps(result))

    def test_cohort_uses_one_engine_max_after_joining_owned_contexts(self):
        nominal = 10**18
        before = {(11, A, 0):(100,1000),(22, A, 0):(100,1000),
                  (11, A, 1):(100,1000),(99, B, 0):(100,1000)}
        after = {(11, A, 0):(300,2000),(22, A, 0):(400,2000),
                 (11, A, 1):(500,2000),(99, B, 0):(850,2000)}
        read = iter([(nominal,1000,before),(nominal+10**9,1000,after)]).__next__
        with patch.object(gpu.os,'name','nt'), patch.object(gpu,'_engine_query',return_value=nullcontext(read)), \
                patch.object(gpu.time,'time_ns',return_value=nominal), patch.object(gpu.time,'monotonic_ns',return_value=1), \
                patch.object(gpu.time,'sleep'), patch('psutil.Process',side_effect=lambda pid:SimpleNamespace(create_time=lambda:pid)):
            row = gpu.engine_window(1,{'A':[11],'B':[22],'E':[33]})['intervals'][0]
        self.assertEqual(row['physical_busy_percent'],75)
        self.assertEqual(row['process_group_busy_percent'],{'A':40,'B':30,'E':None})
        self.assertEqual(row['cohort_busy_percent'],50)

    def test_same_pid_cannot_enter_two_five_node_resource_groups(self):
        with patch.object(gpu.os, 'name', 'nt'):
            with self.assertRaisesRegex(ValueError, 'GPU_WINDOW_PROCESS_GROUPS'):
                gpu.engine_window(120, {'A': [11], 'B': [11]})

    def test_scheduled_worker_role_never_counts_parent_or_spans_pid_reuse(self):
        nominal = 10**18
        frames = []
        for index in range(5):
            counters = {(11, A, 1): (3*index, 1000+20*index), (22, A, 0): (4*index, 1000+20*index)}
            if index:
                counters[(33, A, 1)] = (5*index, 1000+20*index)
            frames.append((nominal+index*10**9, 1000, counters))
        identities = iter([None, (33, 30), (33, 30), (33, 40), (33, 40)])
        with patch.object(gpu.os, 'name', 'nt'), patch.object(gpu, '_engine_query', return_value=nullcontext(iter(frames).__next__)), \
                patch.object(gpu.time, 'time_ns', return_value=nominal), \
                patch.object(gpu.time, 'monotonic_ns', return_value=1), patch.object(gpu.time, 'sleep'), \
                patch('psutil.Process', side_effect=lambda pid: SimpleNamespace(create_time=lambda: pid)), \
                patch.object(gpu, '_opencl_worker_identity', side_effect=lambda *_: next(identities)):
            result = gpu.engine_window(4, {'E':[22]}, opencl_workers={'A':11})
        self.assertEqual(result['process_group_basis'], {'E':'FIXED_PIDS','A':'DIRECT_OPENCL_WORKER'})
        self.assertEqual([row['process_group_busy_percent']['A'] for row in result['intervals']], [None,25,None,25])
        self.assertEqual([row['cohort_busy_percent'] for row in result['intervals']], [None,25,None,25])
        self.assertTrue(all(row['process_group_busy_percent']['E']==20 for row in result['intervals']))

    def test_worker_discovery_requires_exact_parent_path_and_a_live_endpoint(self):
        from backend import gg_opencl_sha256

        path = str(Path(gg_opencl_sha256.__file__).resolve())
        args = ['python', '-I', '-B', path, gg_opencl_sha256._SEARCH_ARG]
        child = SimpleNamespace(pid=33, ppid=lambda:11, create_time=lambda:20, cmdline=lambda:args)
        unrelated = SimpleNamespace(pid=44, ppid=lambda:11, create_time=lambda:20,
                                    cmdline=lambda:args[:-1]+['--help'])
        parent = SimpleNamespace(create_time=lambda:10, children=lambda:[unrelated, child])
        with patch('psutil.Process', return_value=parent):
            self.assertEqual(gpu._opencl_worker_identity(11, 10, 21*10**9), (33,20))
            self.assertIsNone(gpu._opencl_worker_identity(11, 10, 19*10**9))
            self.assertIsNone(gpu._opencl_worker_identity(11, 9, 21*10**9))
            child.ppid=lambda:12
            self.assertIsNone(gpu._opencl_worker_identity(11, 10, 21*10**9))


class BoundedCollectionTests(unittest.TestCase):
    def test_valid_utf8_bom_and_fixed_runner_limits(self):
        output = b"\xef\xbb\xbf" + json.dumps(fixture()).encode()
        with patch.object(gpu, "run_bounded", return_value=(0, output, b"", "NONE")) as run:
            value = gpu.collect_once()
        self.assertEqual(value["gpu_busy"], 50)
        self.assertEqual(run.call_args.kwargs["timeout"], 4)
        self.assertEqual(run.call_args.kwargs["max_output_bytes"], 2 * 1024 * 1024)
        self.assertIn("-NonInteractive", run.call_args.args[0])
        self.assertNotIn("ComputerName", run.call_args.args[0][-1])

    def test_failed_process_output_or_deadline_never_publish_partial_stdout(self):
        for code, trigger, error in [(1, "NONE", "PROBE_FAILED"), (-1, "TIMEOUT", "TIMEOUT"),
                                    (-1, "OUTPUT_LIMIT", "OUTPUT_LIMIT"), (-1, "CANCELLED", "CANCELLED")]:
            with self.subTest(trigger=trigger), patch.object(gpu, "run_bounded",
                    return_value=(code, json.dumps(fixture()).encode(), b"secret driver detail", trigger)):
                result = gpu.collect_once()
                self.assertIsNone(result["gpu_busy"])
                self.assertEqual(result["error"], error)
                self.assertNotIn("secret", json.dumps(result))

    def test_missing_runner_or_invalid_json_is_sanitized(self):
        with patch.object(gpu, "run_bounded", side_effect=FileNotFoundError("private path")):
            self.assertEqual(gpu.collect_once()["error"], "PROBE_UNAVAILABLE")
        with patch.object(gpu, "run_bounded", return_value=(0, b"{", b"", "NONE")):
            self.assertEqual(gpu.collect_once()["error"], "INVALID_PAYLOAD")

    def test_real_owned_child_is_killed_at_deadline(self):
        with patch.object(gpu, "_argv", return_value=[sys.executable, "-c", "import time; time.sleep(10)"]):
            start = time.monotonic()
            value = gpu.collect_once(timeout=.15)
            elapsed = time.monotonic() - start
        self.assertEqual(value["error"], "TIMEOUT")
        self.assertIsNone(value["gpu_busy"])
        self.assertLess(elapsed, 3)


class SamplerTests(unittest.TestCase):
    def sampler(self, reader, clock=None, enabled=True):
        sampler = gpu.GpuSampler(reader=reader, clock=clock, enabled=enabled)
        self.addCleanup(sampler.close)
        return sampler

    def wait(self, sampler, condition):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            value = sampler.snapshot(include_processes=True)
            if condition(value):
                return value
            threading.Event().wait(.005)
        self.fail("Sampler did not reach expected state")

    def test_read_is_nonblocking_and_single_flight(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []
        def read(cancelled):
            calls.append(1)
            entered.set()
            while not release.wait(.01):
                if cancelled():
                    return gpu._empty("CANCELLED")
            return gpu.parse_counters(fixture())
        sampler = self.sampler(read)
        before = time.monotonic()
        first = sampler.snapshot()
        self.assertLess(time.monotonic() - before, .3)
        self.assertEqual(first["gpu_sample"]["status"], "PENDING")
        self.assertTrue(entered.wait(1))
        for _ in range(20):
            sampler.snapshot()
        self.assertEqual(calls, [1])
        release.set()
        value = self.wait(sampler, lambda x: x["gpu_sample"]["status"] == "READY")
        self.assertEqual(value["gpu_busy"], 50)

    def test_failed_refresh_holds_timestamp_then_stale_becomes_unknown(self):
        clock = [0.0]
        calls = []
        def read(cancelled):
            calls.append(1)
            return gpu.parse_counters(fixture()) if len(calls) == 1 else gpu._empty("TIMEOUT")
        sampler = self.sampler(read, lambda: clock[0])
        self.wait(sampler, lambda x: x["gpu_sample"]["status"] == "READY")
        clock[0] = 6
        failed = self.wait(sampler, lambda x: x["gpu_sample"]["error"] == "TIMEOUT")
        self.assertEqual(failed["gpu_sample"]["sampled_at"], 0)
        self.assertEqual(failed["gpu_sample"]["age_ms"], 6000)
        self.assertEqual(failed["gpu_busy"], 50)
        self.assertEqual(failed["gpu_sample"]["status"], "PARTIAL")
        clock[0] = 16
        stale = sampler.snapshot(include_processes=True)
        self.assertEqual(stale["gpu_sample"]["status"], "STALE")
        self.assertIsNone(stale["gpu_busy"])
        self.assertEqual(stale["gpus"], [])
        self.assertEqual(stale["gpu_processes"], [])

    def test_clock_rollback_cannot_reuse_future_observation(self):
        clock = [10.0]
        sampler = self.sampler(lambda cancelled: gpu.parse_counters(fixture()), lambda: clock[0])
        self.wait(sampler, lambda x: x["gpu_sample"]["status"] == "READY")
        clock[0] = 2
        reset = sampler.snapshot()
        self.assertIsNone(reset["gpu_busy"])
        self.assertIsNone(reset["gpu_sample"]["sampled_at"])
        recovered = self.wait(sampler, lambda x: x["gpu_sample"]["status"] == "READY")
        self.assertEqual(recovered["gpu_sample"]["sampled_at"], 2)

    def test_close_cancels_and_rejects_late_success(self):
        entered = threading.Event()
        def read(cancelled):
            entered.set()
            while not cancelled():
                threading.Event().wait(.01)
            return gpu.parse_counters(fixture())
        sampler = self.sampler(read)
        sampler.snapshot()
        self.assertTrue(entered.wait(1))
        sampler.close()
        stopped = sampler.snapshot()
        self.assertEqual(stopped["gpu_sample"]["status"], "CLOSED")
        self.assertIsNone(stopped["gpu_busy"])
        self.assertIsNone(stopped["gpu_sample"]["sampled_at"])

    def test_values_are_copied_and_process_rows_are_optional(self):
        sampler = self.sampler(lambda cancelled: gpu.parse_counters(fixture()))
        value = self.wait(sampler, lambda x: x["gpu_sample"]["status"] == "READY")
        value["gpus"][0]["busy"] = 99
        value["gpu_processes"].clear()
        second = sampler.snapshot(include_processes=True)
        self.assertEqual(second["gpus"][0]["busy"], 50)
        self.assertEqual(len(second["gpu_processes"]), 2)
        self.assertNotIn("gpu_processes", sampler.snapshot())

    def test_unsupported_host_and_thread_start_failure_remain_unknown(self):
        called = []
        sampler = self.sampler(lambda cancelled: called.append(1), enabled=False)
        self.assertEqual(sampler.snapshot()["gpu_sample"]["status"], "UNSUPPORTED")
        self.assertEqual(called, [])
        failed = self.sampler(lambda cancelled: gpu.parse_counters(fixture()))
        with patch.object(gpu.threading.Thread, "start", side_effect=RuntimeError("private error")):
            result = failed.snapshot()
        self.assertIsNone(result["gpu_busy"])
        self.assertEqual(result["gpu_sample"]["error"], "PROBE_UNAVAILABLE")
        self.assertNotIn("private", json.dumps(result))


class WindowsGpuIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.clock = 10.0
        self.stack.enter_context(patch.multiple(metrics, _probe_cache={}, _previous_io=None,
            _last_pulse_at=None, _io_rates=(0., 0., 0., 0.), _interface=(None, ""),
            _cached_snapshot=None, _samples={}, _history_stamps={}, _history_clock=None))
        self.stack.enter_context(patch.object(metrics.time, "monotonic", side_effect=lambda: self.clock))
        values = {"virtual_memory": SimpleNamespace(used=1024, available=3072, total=4096, percent=25),
            "cpu_percent": [20.0, 40.0], "cpu_freq": None, "sensors_battery": None,
            "net_io_counters": SimpleNamespace(bytes_recv=1000, bytes_sent=2000),
            "disk_io_counters": SimpleNamespace(read_bytes=0, write_bytes=0), "net_if_stats": {},
            "swap_memory": SimpleNamespace(used=0, total=0), "pids": [1], "boot_time": 0, "cpu_count": 2}
        for name, value in values.items():
            self.stack.enter_context(patch.object(metrics.psutil, name, return_value=value))
        self.stack.enter_context(patch.object(metrics, "_identity", return_value={}))
        self.reading = {"gpu_busy": 50, "gpus": gpu.parse_counters(fixture())["gpus"],
            "gpu_processes": gpu.parse_counters(fixture())["gpu_processes"],
            "gpu_sample": {"status": "READY", "sampled_at": 10.0, "error": None, "age_ms": 0}}
        self.provider = self.stack.enter_context(patch.object(gpu, "snapshot", side_effect=lambda **kw: copy.deepcopy(self.reading)))

    def test_pulse_uses_real_observation_fields_and_missing_is_not_zero(self):
        first = metrics.pulse()
        self.assertEqual(first["gpu_busy"], 50)
        self.assertEqual(first["sampled_at"]["gpu"], 10)
        self.assertNotIn("gpu_busy", first["unavailable"])
        self.reading.update(gpu_busy=None, gpus=[], gpu_processes=[],
            gpu_sample={"status": "UNAVAILABLE", "sampled_at": None, "error": "TIMEOUT", "age_ms": None})
        unknown = metrics.pulse()
        self.assertIsNone(unknown["gpu_busy"])
        self.assertIn("gpu_busy", unknown["unavailable"])
        self.assertEqual(unknown["sample_errors"]["gpu"], "TIMEOUT")

    def test_inventory_reuses_gpu_rows_and_only_new_observations_extend_history(self):
        live = metrics.pulse()
        with patch.object(metrics, "pulse", side_effect=AssertionError("duplicate hardware sample")):
            first = metrics.snapshot("PERFORMANCE", live=live)
            self.assertEqual(first["gpus"][0]["busy"], 50)
            self.assertEqual(first["gpu_processes"][0]["pid"], 11)
            self.assertEqual(first["gpu_hist"], [50])
            self.clock += .3
            second = metrics.snapshot("PERFORMANCE", live=live)
            self.assertEqual(second["gpu_hist"], [50])
        self.assertEqual(self.provider.call_count, 1)

    def test_worst_case_pulse_keeps_margin_under_inventory_worker_input_limit(self):
        ids = ["luid_0xffffffff_0xffffffff_phys_" + str(i + 100) for i in range(32)]
        raw = {"adapters": {"available": True, "truncated": False, "rows": [
            {"Name": key, "DedicatedUsage": 2**64 - 1, "SharedUsage": 2**64 - 1} for key in ids]},
            "processes": {"available": True, "truncated": False, "rows": [
                {"Name": "pid_" + str(4294967295 - i) + "_" + ids[i % 32],
                 "DedicatedUsage": 2**64 - 1, "SharedUsage": 2**64 - 1}
                for i in range(gpu.MAX_PROCESSES)]},
            "engines": {"available": True, "truncated": False, "rows": []}}
        value = gpu.parse_counters(raw)
        metadata = gpu.GpuSampler(enabled=False).snapshot()["gpu_sample"]
        metadata.update(status="PARTIAL", sampled_at=10.0, age_ms=0)
        self.reading = {"gpu_busy": None, "gpus": value["gpus"],
                        "gpu_processes": value["gpu_processes"], "gpu_sample": metadata}
        with patch.object(metrics.psutil, "cpu_percent", return_value=[100.0] * 32), \
             patch.object(metrics.psutil, "virtual_memory", return_value=SimpleNamespace(
                 used=2**64 - 1, available=0, total=2**64 - 1, percent=100.0)), \
             patch.object(metrics.psutil, "cpu_freq", return_value=SimpleNamespace(current=999999, max=999999)), \
             patch.object(metrics.psutil, "net_if_stats", return_value={"\u4e2d" * 255: SimpleNamespace(isup=True)}):
            metrics.pulse()
            self.clock += .1
            live = metrics.pulse()
        packet = json.dumps({"op": "snapshot", "page": "PROCESSES", "live": live},
                            separators=(",", ":")).encode() + b"\n"
        self.assertEqual(len(live["cores"]), 32)
        self.assertEqual(len(live["gpu_processes"]), 192)
        self.assertLessEqual(len(packet), 65536 - 8192)


if __name__ == "__main__":
    unittest.main()
