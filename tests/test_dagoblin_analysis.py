"""Exact dimensional and adversarial-input tests for the offline planner."""

from fractions import Fraction as F
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support.dagoblin import analyze as a


class WireAndUnitsTests(unittest.TestCase):
    def wire(self, **changes):
        args = dict(blocks_per_second=300, transactions_per_block=1000,
                    payload_bytes=186, signature_bytes=64)
        args.update(changes)
        return a.wire_budget(**args)

    def test_required_examples_are_exact(self):
        examples = a.examples()
        medium = examples["300_blocks_1000_tx_250_bytes"]["per_full_receiver"]
        fast = examples["3000_blocks_1000_tx_250_bytes"]["per_full_receiver"]
        self.assertEqual(medium["bytes_per_second"], 75_000_000)
        self.assertEqual(fast["bytes_per_second"], 750_000_000)
        self.assertEqual(fast["decimal_Gbit_per_second"], 6)
        self.assertEqual(examples["100k_classical_transactions"]["per_full_receiver"]["decimal_MB_per_second"], 32)
        self.assertEqual(examples["100k_hybrid_ml_dsa_65_transactions"]["per_full_receiver"]["decimal_MB_per_second"], F(3629, 10))

    def test_bit_byte_and_decimal_binary_units_do_not_alias(self):
        self.assertEqual(a.link_bytes_per_second(1, "Gbit/s"), 125_000_000)
        self.assertEqual(a.link_bytes_per_second(1, "Gib/s") / 1024**2, 128)
        self.assertEqual(a.link_bytes_per_second(1, "Gibit/s"), a.link_bytes_per_second(1, "Gib/s"))
        self.assertEqual(a.link_bytes_per_second(1, "GiB/s") / 1024**2, 1024)
        self.assertEqual(a.link_bytes_per_second(1, "GiB/s"), a.link_bytes_per_second(1, "Gib/s") * 8)
        self.assertNotEqual(a.link_bytes_per_second(1, "MB/s"), a.link_bytes_per_second(1, "MiB/s"))
        for ambiguous in ("gb/s", "1gb", "gigabit", "GBps", ""):
            with self.subTest(unit=ambiguous), self.assertRaises(ValueError):
                a.link_bytes_per_second(1, ambiguous)

    def test_explicit_wire_components_parents_and_replication(self):
        result = self.wire(witness_bytes=10, public_key_bytes=32, public_keys_cached=False,
                           header_bytes=80, parent_count=7, replication=3)
        self.assertEqual(result["transaction_bytes"]["total"], 292)
        self.assertEqual(result["serialized_block_bytes"], 292_304)
        self.assertEqual(result["per_full_receiver"]["bytes_per_second"], 87_691_200)
        self.assertEqual(result["all_copies"]["bytes_per_second"], 3 * 87_691_200)
        self.assertEqual(result["unique_transactions_per_second"], 300_000)

    def test_public_key_cache_is_separate_from_steady_state(self):
        cached = self.wire(public_key_bytes=1952, cached_key_count=42)
        uncached = self.wire(public_key_bytes=1952, public_keys_cached=False)
        self.assertEqual(cached["one_time_public_key_cache_fill_bytes"], 1952 * 42)
        self.assertEqual(cached["transaction_bytes"]["public_key_on_wire"], 0)
        self.assertEqual(uncached["transaction_bytes"]["public_key_on_wire"], 1952)
        self.assertEqual(uncached["per_full_receiver"]["bytes_per_second"] - cached["per_full_receiver"]["bytes_per_second"], 1952 * 300_000)

    def test_ml_dsa_parameters_are_nist_table_sizes_not_implementations(self):
        self.assertEqual([(v["signature_bytes"], v["public_key_bytes"]) for v in a.ML_DSA_PARAMETERS.values()],
                         [(2420, 1312), (3309, 1952), (4627, 2592)])
        with self.assertRaises(TypeError):
            a.ML_DSA_PARAMETERS["ML-DSA-65"]["signature_bytes"] = 64

    def test_wire_monotonicity_and_zero_offered_rate(self):
        baseline = self.wire()["all_copies"]["bytes_per_second"]
        for change in ({"blocks_per_second": 301}, {"transactions_per_block": 1001},
                       {"witness_bytes": 1}, {"signature_bytes": 65},
                       {"parent_count": 1}, {"header_bytes": 1}, {"replication": 2}):
            with self.subTest(change=change):
                self.assertGreater(self.wire(**change)["all_copies"]["bytes_per_second"], baseline)
        self.assertEqual(self.wire(blocks_per_second=0)["per_full_receiver"]["bytes_per_second"], 0)

    def test_exact_rationals_and_no_planned_throughput_ceiling(self):
        result = self.wire(blocks_per_second="1/3")
        self.assertEqual(result["unique_transactions_per_second"], F(1000, 3))
        large = self.wire(blocks_per_second=10**50)
        self.assertEqual(large["unique_transactions_per_second"], 10**53)
        self.assertEqual(large["status"], "SERIALIZED_WIRE_LOWER_BOUND")
        self.assertFalse(large["achieved_benchmark"])

    def test_rejects_nonexact_nonphysical_and_fractional_counts(self):
        for value in (True, False, 0.1, float("nan"), float("inf"), "1.5", "1e9", "1/0", "-1", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.wire(blocks_per_second=value)
        for changes in ({"transactions_per_block": "3/2"}, {"transactions_per_block": 0},
                        {"signature_bytes": -1}, {"parent_count": "1/2"},
                        {"public_keys_cached": 1}, {"replication": 0},
                        {"payload_bytes": 0, "signature_bytes": 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.wire(**changes)


class BufferBatchAndPollingTests(unittest.TestCase):
    def test_buffer_exactness_ceiling_error_is_less_than_a_byte(self):
        result = a.retained_buffer(bytes_per_second="10/3", window_seconds="7/5", copies=3, overhead_factor="3/2")
        exact, whole = result["retained_bytes_exact"], result["required_whole_bytes"]
        self.assertEqual(exact, 21)
        self.assertEqual(whole, 21)
        for divisor in range(2, 12):
            result = a.retained_buffer(bytes_per_second=F(1, divisor), window_seconds=1)
            error = result["required_whole_bytes"] - result["retained_bytes_exact"]
            self.assertGreaterEqual(error, 0)
            self.assertLess(error, 1)

    def test_buffer_time_and_copies_increase_cost(self):
        base = a.retained_buffer(bytes_per_second=75_000_000, window_seconds=2)
        twice = a.retained_buffer(bytes_per_second=75_000_000, window_seconds=4)
        self.assertEqual(base["required_whole_bytes"], 150_000_000)
        self.assertEqual(twice["required_whole_bytes"], 2 * base["required_whole_bytes"])
        with self.assertRaises(ValueError):
            a.retained_buffer(bytes_per_second=1, window_seconds=0)
        with self.assertRaises(ValueError):
            a.retained_buffer(bytes_per_second=1, window_seconds=1, overhead_factor="1/2")

    def test_checkpoint_cost_amortizes_exactly_not_free_security(self):
        one = a.checkpoint_batch_cost(batch_transactions=1, checkpoint_bytes=3309, verification_seconds="1/100")
        many = a.checkpoint_batch_cost(batch_transactions=1000, checkpoint_bytes=3309, verification_seconds="1/100")
        self.assertEqual(many["bytes_per_transaction"] * 1000, one["bytes_per_transaction"])
        self.assertEqual(many["verification_seconds_per_transaction"], F(1, 100_000))
        with self.assertRaises(ValueError):
            a.checkpoint_batch_cost(batch_transactions=0, checkpoint_bytes=1, verification_seconds=1)

    def test_eleven_peers_cost_and_shared_hub_risk(self):
        result = a.peer_polling_cost(request_bytes=64, response_bytes=1024, peers=11,
                                    interval_seconds="1/2", shared_latest_hub=True,
                                    independent_fault_domains=1)
        self.assertEqual(result["exchanges_per_second"], 22)
        self.assertEqual(result["total_bytes_per_second"], 23_936)
        self.assertEqual(result["risk"], "SHARED_HUB_AVAILABILITY_AND_VIEW_CONCENTRATION")
        self.assertEqual(result["independent_fault_domains"], 1)
        self.assertEqual(a.peer_polling_cost(request_bytes=1, response_bytes=1)["risk"], "FAULT_INDEPENDENCE_NOT_PROVEN")
        with self.assertRaises(ValueError):
            a.peer_polling_cost(request_bytes=1, response_bytes=1, peers=11, independent_fault_domains=12)


class CapacityTests(unittest.TestCase):
    def plan(self, **changes):
        args = dict(transactions_per_block=1000, payload_bytes=186, signature_bytes=64,
                    link={"value": 6, "unit": "Gbit/s"})
        args.update(changes)
        return a.capacity_bounds(**args)

    def test_full_receiver_link_bound_and_status(self):
        result = self.plan()
        self.assertEqual(result["scenario_blocks_per_second"], 3000)
        self.assertEqual(result["scenario_unique_transactions_per_second"], 3_000_000)
        self.assertEqual(result["byte_model_upper_bound_unique_transactions_per_second"], 3_000_000)
        self.assertEqual(result["resource_limits"]["network"]["status"], "UNDER_STATED_BYTE_MODEL")
        self.assertEqual(result["bottlenecks"], ["network"])
        self.assertEqual(result["status"], "CONDITIONAL_CAPACITY_SCENARIO")
        self.assertFalse(result["achieved_benchmark"])
        self.assertIn("cpu_verify", result["unspecified_resource_stages"])
        self.assertTrue(any("BFT quorum" in text for text in result["unmodelled_constraints"]))

    def test_link_parent_header_fanout_safety_and_utilization(self):
        result = self.plan(header_bytes=100, parent_count=7, utilization="4/5",
                           safety_factor=2, fanout=3, copies=2)
        self.assertEqual(result["serialized_block_bytes_including_amortized_checkpoint"], 250_324)
        self.assertEqual(result["scenario_blocks_per_second"], F(50_000_000, 250_324))
        baseline = self.plan()["scenario_unique_transactions_per_second"]
        self.assertLess(result["scenario_unique_transactions_per_second"], baseline)

    def test_measured_signature_time_worker_and_batch_scaling(self):
        slow = self.plan(link=None, cpu_sign={"p95_seconds": 10, "workers": 1})
        self.assertEqual(slow["scenario_unique_transactions_per_second"], F(1, 10))
        self.assertIsNone(slow["byte_model_upper_bound_unique_transactions_per_second"])
        self.assertEqual(slow["resource_limits"]["cpu_sign"]["status"], "SERVICE_TIME_SCENARIO_ESTIMATE")
        self.assertNotIn("upper_bound_unique_transactions_per_second", slow)
        doubled = self.plan(link=None, cpu_sign={"p95_seconds": 10, "workers": 2})
        batched = self.plan(link=None, cpu_sign={"p95_seconds": 10, "workers": 2, "transactions_per_batch": 100})
        self.assertEqual(doubled["scenario_unique_transactions_per_second"], F(1, 5))
        self.assertEqual(batched["scenario_unique_transactions_per_second"], 20)
        nanos = self.plan(link=None, cpu_verify={"p95_nanoseconds": 1000, "workers": 2,
                                               "operations_per_batch": 4})
        self.assertEqual(nanos["scenario_unique_transactions_per_second"], 500_000)

    def test_minimum_identifies_actual_declared_resource_bottleneck(self):
        args = dict(cpu_verify={"p95_seconds": "1/10000", "workers": 8},
                    storage={"bytes_per_second": 10**7, "write_amplification": 2},
                    memory={"budget_bytes": 10**8, "window_seconds": 2})
        result = self.plan(**args)
        self.assertEqual(result["bottlenecks"], ["storage"])
        self.assertEqual(result["scenario_unique_transactions_per_second"], 20_000)
        self.assertEqual(result["resource_limits"]["memory"]["unique_transactions_per_second"], 200_000)

    def test_memory_reservation_window_copies_and_whole_block_budget(self):
        result = self.plan(link=None, memory={"budget_bytes": 1_000_001,
                           "reserved_bytes": 1, "window_seconds": 2, "copies": 2,
                           "overhead_factor": 2})
        self.assertEqual(result["resource_limits"]["memory"]["whole_block_slots"], 1)
        self.assertEqual(result["scenario_unique_transactions_per_second"], 500)
        too_small = self.plan(link=None, memory={"budget_bytes": 249_999, "window_seconds": 1})
        self.assertEqual(too_small["scenario_blocks_per_second"], 0)

    def test_checkpoint_wire_and_verification_are_amortized_constraints(self):
        result = self.plan(checkpoint={"batch_transactions": 1000, "checkpoint_bytes": 3309,
                           "verification_seconds": 10, "verification_workers": 1})
        self.assertEqual(result["serialized_block_bytes_including_amortized_checkpoint"], 253_309)
        self.assertEqual(result["bottlenecks"], ["checkpoint_verify"])
        self.assertEqual(result["scenario_unique_transactions_per_second"], 100)
        larger = self.plan(checkpoint={"batch_transactions": 10_000, "checkpoint_bytes": 3309,
                           "verification_seconds": 10, "verification_workers": 1})
        self.assertEqual(larger["scenario_unique_transactions_per_second"], 1000)
        self.assertLess(larger["serialized_block_bytes_including_amortized_checkpoint"], 253_309)

    def test_gpu_requires_measured_relevant_work_and_does_not_erase_cpu(self):
        gpu = dict(p95_seconds="1/1000", workers=100, scope="signature_verification")
        result = self.plan(cpu_verify={"p95_seconds": 1, "workers": 1}, gpu=gpu)
        self.assertEqual(result["bottlenecks"], ["cpu_verify"])
        self.assertEqual(result["resource_limits"]["gpu"]["unique_transactions_per_second"], 100_000)
        self.assertEqual(result["resource_limits"]["gpu"]["status"], "SERVICE_TIME_SCENARIO_ESTIMATE")
        for scope in (None, "rendering", "magic_consensus"):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                self.plan(gpu=dict(gpu, scope=scope))

    def test_p95_scenario_does_not_claim_a_safe_rate_or_mathematical_bound(self):
        result = self.plan(cpu_verify={"p95_seconds": 1, "workers": 1})
        self.assertEqual(result["scenario_unique_transactions_per_second"], 1)
        self.assertEqual(result["byte_model_upper_bound_unique_transactions_per_second"], 3_000_000)
        self.assertIn("unmodelled tail", result["resource_limits"]["cpu_verify"]["condition"])
        self.assertTrue(any("sustained end-to-end load" in note for note in result["assumptions"]))
        # 95/100 calls taking 1 second permits 5 unbounded-tail calls. Both
        # distributions share a 1-second p95 but have very different throughput.
        fast_mean = F(95 * 1 + 5 * 2, 100)
        slow_mean = F(95 * 1 + 5 * 10**9, 100)
        self.assertNotEqual(1 / fast_mean, 1 / slow_mean)

    def test_monotonic_resource_improvements_and_cost_increases(self):
        basic = self.plan()["scenario_unique_transactions_per_second"]
        self.assertEqual(self.plan(link={"value": 12, "unit": "Gbit/s"})["scenario_unique_transactions_per_second"], basic * 2)
        for change in ({"signature_bytes": 128}, {"witness_bytes": 1}, {"fanout": 2},
                       {"utilization": "1/2"}, {"safety_factor": 2}):
            with self.subTest(change=change):
                self.assertLess(self.plan(**change)["scenario_unique_transactions_per_second"], basic)

    def test_invalid_resource_input_fails_closed(self):
        invalid = (
            {"link": None}, {"utilization": 0}, {"utilization": 2},
            {"safety_factor": "1/2"}, {"fanout": 0}, {"copies": False},
            {"cpu_verify": {"p95_seconds": 0}},
            {"cpu_sign": {"p95_seconds": 1, "p95_nanoseconds": 1}},
            {"cpu_sign": {"p95_seconds": 1, "workers": "3/2"}},
            {"cpu_sign": {"p95_seconds": 1, "imagined_speedup": 100}},
            {"storage": {"bytes_per_second": 1, "write_amplification": "1/2"}},
            {"memory": {"budget_bytes": 1, "reserved_bytes": 1, "window_seconds": 1}},
        )
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.plan(**change)


class CertifiedObservationTests(unittest.TestCase):
    def sample(self, milliseconds, blocks, payments):
        return {"offset_ns": milliseconds * 1_000_000, "blocks": blocks, "applied_payments": payments}

    def test_gap_places_no_observed_increments_into_the_later_second(self):
        result = a.certified_observation_window(window_seconds=4, observations=[
            self.sample(0, 400, 9000), self.sample(800, 401, 9003),
            self.sample(2200, 409, 9803), self.sample(3000, 409, 9803),
        ])
        rows = result["per_second_bounds"]
        self.assertEqual(rows[0]["applied_min"], 3)
        self.assertEqual(rows[0]["applied_max"], 803)
        self.assertEqual(rows[1]["activity"], "UNKNOWN")
        self.assertEqual(rows[2]["activity"], "UNKNOWN")
        self.assertIsNone(rows[3]["applied_max"])
        self.assertEqual(result["certain_activity_seconds"], [0])
        self.assertEqual(result["unknown_seconds"], [1, 2, 3])
        self.assertEqual(result["certified_deltas_between_samples"]["applied_payments"], 803)
        self.assertFalse(result["continuous_activity_proven"])

    def test_unchanged_counters_establish_a_stall_and_exact_end_belongs_to_its_second(self):
        baseline = self.sample(0, 30, 200)
        middle = self.sample(1000, 31, 204)
        end = self.sample(2000, 32, 208)
        result = a.certified_observation_window(window_seconds=2, observations=[baseline, middle, end])
        self.assertTrue(result["continuous_activity_proven"])
        self.assertEqual([row["applied_min"] for row in result["per_second_bounds"]], [4, 4])
        quiet = a.certified_observation_window(window_seconds=3, observations=[baseline, self.sample(3000, 30, 200)])
        self.assertEqual(quiet["certain_stall_seconds"], [0, 1, 2])
        self.assertEqual(quiet["unknown_seconds"], [])

    def test_total_caps_possible_active_seconds_and_empty_blocks_keep_their_counts(self):
        result = a.certified_observation_window(window_seconds=5, observations=[
            self.sample(0, 400, 800), self.sample(1000, 403, 800), self.sample(5000, 404, 900),
        ])
        self.assertEqual(result["certain_stall_seconds"], [0])
        self.assertEqual(result["per_second_bounds"][0]["blocks_min"], 3)
        self.assertEqual(result["per_second_bounds"][0]["applied_max"], 0)
        self.assertEqual(result["unknown_seconds"], [1, 2, 3, 4])
        self.assertEqual(result["fully_covered_seconds"], 5)
        self.assertTrue(result["continuous_activity_disproven"])

    def test_early_burst_cannot_supply_activity_to_seconds_it_does_not_overlap(self):
        result = a.certified_observation_window(window_seconds=4, observations=[
            self.sample(0, 400, 800), self.sample(500, 500, 900), self.sample(4000, 501, 901),
        ])
        self.assertEqual(result["minimum_seconds_without_both_advances"], 2)
        self.assertTrue(result["continuous_activity_disproven"])
        self.assertEqual(result["certain_stall_seconds"], [])
        self.assertEqual(result["unknown_seconds"], [1, 2, 3])

    def test_cross_second_intervals_can_leave_all_seconds_possible(self):
        result = a.certified_observation_window(window_seconds=3, observations=[
            self.sample(0, 8, 100), self.sample(1300, 9, 101),
            self.sample(2300, 10, 102), self.sample(3000, 11, 103),
        ])
        self.assertEqual(result["minimum_seconds_without_both_advances"], 0)
        self.assertFalse(result["continuous_activity_disproven"])
        self.assertFalse(result["continuous_activity_proven"])

    def test_boundary_brackets_cover_the_window_without_assigning_edge_deltas_to_it(self):
        result = a.certified_observation_window(window_seconds=3, allow_boundary_brackets=True, observations=[
            self.sample(-100, 8, 100), self.sample(800, 9, 103),
            self.sample(2200, 10, 107), self.sample(3100, 11, 112),
        ])
        self.assertEqual(result["fully_covered_seconds"], 3)
        self.assertEqual(result["certified_deltas_between_samples"], {"blocks": 3, "applied_payments": 12})
        self.assertEqual(result["certified_deltas_within_window"], {
            "blocks": {"min": 1, "max": 3}, "applied_payments": {"min": 4, "max": 12},
        })
        self.assertEqual([row["applied_min"] for row in result["per_second_bounds"]], [0, 0, 0])
        self.assertEqual(result["unknown_seconds"], [0, 1, 2])
        self.assertFalse(result["continuous_activity_proven"])

    def test_brackets_with_unchanged_counters_can_prove_stalls_at_both_edges(self):
        result = a.certified_observation_window(window_seconds=120, allow_boundary_brackets=True, observations=[
            self.sample(-50, 8, 100), self.sample(120070, 8, 100),
        ])
        self.assertEqual(result["fully_covered_seconds"], 120)
        self.assertEqual(result["minimum_seconds_without_both_advances"], 120)
        self.assertEqual(result["certain_stall_seconds"], list(range(120)))
        self.assertEqual(result["certified_deltas_within_window"]["applied_payments"], {"min": 0, "max": 0})

    def test_edge_brackets_are_explicit_and_cannot_submit_extra_outside_samples(self):
        first, second, last = self.sample(-200, 8, 100), self.sample(-100, 8, 100), self.sample(1200, 9, 105)
        with self.assertRaises(ValueError):
            a.certified_observation_window(window_seconds=1, observations=[first, last])
        with self.assertRaises(ValueError):
            a.certified_observation_window(window_seconds=1, observations=[first, second, last],
                                           allow_boundary_brackets=True)
        result = a.certified_observation_window(window_seconds=1, observations=[
            first, self.sample(0, 9, 105), self.sample(1000, 9, 105), self.sample(1100, 10, 110),
        ], allow_boundary_brackets=True)
        self.assertEqual(result["certified_deltas_within_window"]["applied_payments"], {"min": 0, "max": 0})
        self.assertEqual(result["certain_stall_seconds"], [0])

    def test_rejects_rewound_counters_duplicate_times_and_after_window_samples(self):
        baseline = self.sample(0, 8, 100)
        for bad in (self.sample(0, 9, 101), self.sample(500, 7, 101),
                    self.sample(500, 9, 99), self.sample(500, 8, 101),
                    self.sample(1001, 9, 101), {**baseline, "blocks": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.certified_observation_window(window_seconds=1, observations=[baseline, bad])


class SignedInclusionWindowTests(unittest.TestCase):
    origin = 1_780_000_000_000_000_000
    second = 1_000_000_000

    def checkpoint(self, height, blocks, applied, rejected=0, offset=None):
        result = {"certificate_height": height, "certified_blocks": blocks,
                  "certified_transactions": applied, "rejected_transactions": rejected}
        if offset is not None:
            result["certified_time_ns"] = str(self.origin + offset)
        return result

    def batch(self, position, height, offset, blocks=1, applied=10, rejected=0):
        return {"first_position": position, "sdk_height": height, "time_ns": str(self.origin + offset),
                "blocks": blocks, "applied": applied, "rejected": rejected}

    def window(self, duration, start, end, batches, uncertainty=0):
        return a.signed_inclusion_window(window_seconds=duration,
            start_utc_ns=[self.origin, self.origin + uncertainty], start=start, end=end, batches=batches)

    def test_certified_window_assigns_each_inclusive_second_boundary_once(self):
        result = self.window(3, self.checkpoint(50, 8, 80, offset=0),
            self.checkpoint(53, 11, 110, offset=3*self.second),
            [self.batch(9+i, 50+i, (i+1)*self.second) for i in range(3)])
        self.assertEqual(result["certain_activity_seconds"], [0,1,2])
        self.assertEqual(result["fully_covered_seconds"], 3)
        self.assertTrue(result["continuous_activity_proven"])
        self.assertEqual(result["longest_payment_gap_ns"], {"min": self.second, "max": self.second})

    def test_applied_rate_uses_only_seconds_with_certified_payments(self):
        start = self.checkpoint(50, 8, 80, offset=0)
        end = self.checkpoint(54, 12, 111, rejected=1, offset=5*self.second)
        batches = [self.batch(9, 50, self.second//2, applied=10),
                   self.batch(10, 51, self.second, applied=0, rejected=1),
                   self.batch(11, 52, 2*self.second, applied=0),
                   self.batch(12, 53, 4*self.second, applied=21)]
        result = self.window(5, start, end, batches)
        self.assertEqual(result["certain_activity_seconds"], [0, 3])
        self.assertEqual(result["certain_stall_seconds"], [1, 2, 4])
        self.assertEqual(result["applied_tx_per_active_second"], F(31, 2))
        partial = self.window(5, start, self.checkpoint(54, 12, 111, rejected=1), batches)
        self.assertIsNone(partial["applied_tx_per_active_second"])

    def test_populated_seconds_still_allow_a_gap_longer_than_one_second(self):
        result = self.window(2, self.checkpoint(50, 8, 80, offset=0),
            self.checkpoint(53, 11, 100, offset=2*self.second),
            [self.batch(9, 50, self.second//10), self.batch(10, 51, self.second, applied=0),
             self.batch(11, 52, 19*self.second//10)])
        self.assertEqual(result["certain_activity_seconds"], [0, 1])
        self.assertEqual(result["certain_stall_seconds"], [])
        gap = 18*self.second//10
        self.assertEqual(result["longest_payment_gap_ns"], {"min": gap, "max": gap})
        self.assertFalse(result["continuous_activity_proven"])
        self.assertTrue(result["continuous_activity_disproven"])

    def test_gap_bounds_respect_start_uncertainty_and_partial_history(self):
        start = self.checkpoint(50, 8, 80, offset=0)
        end = self.checkpoint(52, 10, 100, offset=22*self.second//10)
        batches = [self.batch(9, 50, self.second//10), self.batch(10, 51, 16*self.second//10)]
        result = self.window(2, start, end, batches, uncertainty=self.second//5)
        self.assertEqual(result["longest_payment_gap_ns"],
                         {"min": 14*self.second//10, "max": 15*self.second//10})
        self.assertTrue(result["continuous_activity_disproven"])
        partial = self.window(2, start, self.checkpoint(52, 10, 100), batches, uncertainty=self.second//5)
        self.assertEqual(partial["longest_payment_gap_ns"],
                         {"min": 14*self.second//10 - 1, "max": None})
        self.assertFalse(partial["continuous_activity_proven"])

    def test_retained_cli_pages_reconcile_a_signed_height_across_page_boundaries(self):
        start = dict(self.checkpoint(51, 8, 80, offset=0), genesis_hash='a'*64)
        end = dict(self.checkpoint(53, 11, 115, rejected=1, offset=2*self.second),
                   genesis_hash='a'*64, certificate_hash='b'*64)
        first = dict(index='9', block='1'*64, height=51, time_ns=str(self.origin+self.second),
                     applied=10, rejected=0, producer_key='a'*64)
        second = dict(index='10', block='2'*64, height=52, time_ns=str(self.origin+2*self.second),
                      applied=20, rejected=0, producer_key='b'*64)
        third = dict(second, index='11', block='3'*64, applied=5, rejected=1)
        page = dict(state='READY', source='RETAINED', kind='inclusion', certificate_height=53,
                    genesis_hash=end['genesis_hash'], certificate_hash=end['certificate_hash'])
        arguments = dict(window_seconds=2, start_utc_ns=[str(self.origin)]*2, start=start, end=end)
        head = dict(page, blocks=[first, second])
        result = a.signed_inclusion_window(**arguments, pages=[head, dict(page, blocks=[third])])
        self.assertTrue(result['continuous_activity_proven'])
        self.assertEqual(result['per_second_bounds'][1]['applied_min'], 25)
        self.assertEqual(result['certified_deltas_between_checkpoints'], {'blocks':3,'applied':35,'rejected':1})
        self.assertEqual(result['producer_attribution'], {
            'paid_blocks_by_key': {'a'*64: {'min':1,'max':1}, 'b'*64: {'min':2,'max':2}},
            'complete': True, 'rows_missing_producer_key': 0,
        })
        legacy = dict(third)
        del legacy['producer_key']
        partial = a.signed_inclusion_window(**arguments, pages=[head, dict(page, blocks=[legacy])])
        self.assertEqual(partial['producer_attribution'], {
            'paid_blocks_by_key': {'a'*64: {'min':1,'max':None}, 'b'*64: {'min':1,'max':None}},
            'complete': False, 'rows_missing_producer_key': 1,
        })
        live = [dict(head, source='LIVE'), dict(page, source='LIVE', blocks=[third])]
        self.assertEqual(a.signed_inclusion_window(**arguments, pages=live), result)

        wrong_pages = [
            dict(page, blocks=[third], source='LIVE'),
            dict(page, blocks=[third], genesis_hash='c'*64),
            dict(page, blocks=[third], certificate_hash='c'*64),
            dict(page, blocks=[dict(third, time_ns=str(self.origin+2*self.second+1))]),
            dict(page, blocks=[dict(third, block=second['block'])]),
            dict(page, blocks=[dict(third, index='12')]),
            dict(page, blocks=[dict(third, applied=4)]),
            dict(page, blocks=[dict(third, producer_key='invalid')]),
        ]
        for bad in wrong_pages:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.signed_inclusion_window(**arguments, pages=[head,bad])
        with self.assertRaises(ValueError):
            a.signed_inclusion_window(**arguments, pages=[head])

    def sdk_window_fixture(self):
        start = dict(self.checkpoint(50, 8, 80, offset=0), genesis_hash='a'*64)
        end = dict(self.checkpoint(55, 11, 111, offset=6*self.second),
                   genesis_hash='a'*64, certificate_hash='b'*64)
        common = dict(state='READY', source='LIVE', kind='inclusion', certificate_height=55,
                      genesis_hash=end['genesis_hash'], certificate_hash=end['certificate_hash'])
        first = dict(index='9', block='1'*64, height=50, time_ns=str(self.origin+self.second),
                     applied=10, rejected=0)
        second = dict(index='10', block='2'*64, height=54, time_ns=str(self.origin+5*self.second),
                      applied=20, rejected=0)
        third = dict(second, index='11', block='3'*64, applied=1)
        headers = [dict(height=height, time_ns=str(self.origin+offset*self.second//2),
                        kind=kind, dag_blocks=blocks, operations=operations)
                   for height, offset, kind, blocks, operations in (
                       (50, 2, 'FINANCIAL_DAG', 1, 0), (51, 3, 'EMPTY', 0, 0),
                       (52, 5, 'OPERATIONS_ONLY', 0, 1), (53, 6, 'CUT', 0, 0),
                       (54, 10, 'FINANCIAL_DAG', 2, 0))]
        args = dict(window_seconds=5, start_utc_ns=[self.origin]*2, start=start, end=end)
        pages = [dict(common, blocks=[first, second], sdk_window=headers),
                 dict(common, blocks=[third], sdk_window=[dict(headers[-1])])]
        return args, pages

    def test_sdk_windows_diagnose_paid_gap_without_changing_payment_evidence(self):
        args, pages = self.sdk_window_fixture()
        legacy_pages = [{key: value for key, value in page.items() if key != 'sdk_window'} for page in pages]
        legacy = a.signed_inclusion_window(**args, pages=legacy_pages)
        result = a.signed_inclusion_window(**args, pages=pages)
        cadence = result.pop('sdk_header_observation')
        self.assertEqual(result, legacy)
        self.assertEqual(cadence['distinct_headers'], 5)
        self.assertFalse(cadence['covers_all_possible_window_cuts'])
        self.assertEqual(cadence['longest_verified_consecutive_header_interval_ns'], 2*self.second)
        self.assertEqual(cadence['longest_observed_internal_payment_gap'], {
            'from_paid_sdk_height': 50, 'through_paid_sdk_height': 54, 'duration_ns': 4*self.second,
            'verified_empty_headers': 1, 'verified_intervening_headers': 3, 'unknown_intervening_heights': 0,
        })

        bracketed_args = dict(args, start_utc_ns=[self.origin+1, self.origin+self.second])
        bracketed = a.signed_inclusion_window(**bracketed_args, pages=pages)['sdk_header_observation']
        self.assertEqual(bracketed['headers_with_uncertain_window_membership'], 1)
        self.assertEqual(bracketed['headers_certainly_in_window'], 4)
        self.assertIsNone(bracketed['longest_observed_internal_payment_gap'])

        covered_args = dict(args, window_seconds=4, start_utc_ns=[self.origin+self.second]*2)
        covered = a.signed_inclusion_window(**covered_args, pages=pages)['sdk_header_observation']
        self.assertTrue(covered['covers_all_possible_window_cuts'])

    def test_sdk_window_page_boundary_keeps_unobserved_heights_unknown(self):
        args, (first, second) = self.sdk_window_fixture()
        pages = [dict(first, blocks=first['blocks'][:1], sdk_window=first['sdk_window'][:1]),
                 dict(second, blocks=[first['blocks'][1], *second['blocks']])]
        cadence = a.signed_inclusion_window(**args, pages=pages)['sdk_header_observation']
        self.assertEqual(cadence['distinct_headers'], 2)
        self.assertEqual(cadence['unknown_heights_between_observed_headers'], 3)
        self.assertIsNone(cadence['longest_verified_consecutive_header_interval_ns'])
        self.assertEqual(cadence['longest_observed_internal_payment_gap']['verified_empty_headers'], 0)
        self.assertEqual(cadence['longest_observed_internal_payment_gap']['unknown_intervening_heights'], 3)

    def sdk_window_overlap_fixture(self):
        args, (first, second) = self.sdk_window_fixture()
        wallets = [character*64 for character in 'cd']
        rows = [dict(row, producer_key=wallets[0], applied_routes=[[0, row['applied']], [0, 0]])
                for row in first['blocks'] + second['blocks']]
        head = dict(first, blocks=rows[:1], sdk_window=first['sdk_window'][:1], route_wallets=wallets)
        tail = dict(second, blocks=rows, sdk_window=first['sdk_window'], route_wallets=wallets)
        return args, head, tail

    def test_sdk_window_boundary_overlap_adds_headers_without_counting_payments_twice(self):
        args, head, tail = self.sdk_window_overlap_fixture()
        separated = dict(tail, blocks=tail['blocks'][1:], sdk_window=tail['sdk_window'][-1:])
        ordinary = a.signed_inclusion_window(**args, pages=[head, separated])
        overlapped = a.signed_inclusion_window(**args, pages=[head, tail])
        self.assertEqual(ordinary.pop('sdk_header_observation')['unknown_heights_between_observed_headers'], 3)
        cadence = overlapped.pop('sdk_header_observation')
        self.assertEqual(overlapped, ordinary)
        self.assertEqual(overlapped['certified_deltas_between_checkpoints'], {'blocks': 3, 'applied': 31, 'rejected': 0})
        self.assertEqual(cadence['longest_observed_internal_payment_gap']['unknown_intervening_heights'], 0)
        self.assertEqual(cadence['longest_observed_internal_payment_gap']['verified_empty_headers'], 1)

    def test_sdk_window_boundary_overlap_requires_an_exact_row_and_new_positions(self):
        args, head, tail = self.sdk_window_overlap_fixture()
        repeated, later, last = tail['blocks']
        no_window = {key: value for key, value in tail.items() if key != 'sdk_window'}
        invalid = [no_window, dict(tail, blocks=[repeated], sdk_window=tail['sdk_window'][:1]),
                   dict(tail, blocks=[later, later, last])]
        for changed in (dict(repeated, block='4'*64), dict(repeated, applied=11),
                        dict(repeated, time_ns=str(self.origin+1)), dict(repeated, producer_key='d'*64),
                        dict(repeated, applied_routes=[[0, 9], [1, 0]]), dict(repeated, index=9)):
            invalid.append(dict(tail, blocks=[changed, later, last]))
        for page in invalid:
            with self.subTest(page=page), self.assertRaisesRegex(ValueError, 'SDK window boundary'):
                a.signed_inclusion_window(**args, pages=[head, page])
        with self.assertRaisesRegex(ValueError, 'consecutive unique DAG positions'):
            a.signed_inclusion_window(**args, pages=[head, dict(tail, blocks=[later, repeated, last])])

    def test_sdk_windows_reject_unbound_counts_kinds_times_and_overlaps(self):
        args, (first, second) = self.sdk_window_fixture()
        headers = first['sdk_window']
        invalid = (
            [dict(first, sdk_window=headers[:1]+headers[2:]), second],
            [dict(first, sdk_window=[headers[0], dict(headers[1], height=52), *headers[2:]]), second],
            [dict(first, sdk_window=[headers[0], dict(headers[1], operations=1), *headers[2:]]), second],
            [dict(first, sdk_window=[dict(headers[0], time_ns=str(self.origin+1)), *headers[1:]]), second],
            [first, dict(second, sdk_window=[dict(headers[-1], operations=1)])],
            [dict(first, sdk_window=[*headers[:-1], dict(headers[-1], dag_blocks=1)]),
             dict(second, sdk_window=[dict(headers[-1], dag_blocks=1)])],
        )
        for pages in invalid:
            with self.subTest(pages=pages), self.assertRaisesRegex(ValueError, 'SDK window'):
                a.signed_inclusion_window(**args, pages=pages)

    def test_five_wallet_routes_count_only_payments_certainly_inside_the_window(self):
        wallets=[character*64 for character in '12345']
        start=dict(self.checkpoint(50,8,80,offset=0),genesis_hash='a'*64)
        end=dict(self.checkpoint(52,10,100,offset=2*self.second+1),genesis_hash='a'*64,certificate_hash='b'*64)
        page=dict(state='READY',source='RETAINED',kind='inclusion',certificate_height=52,
                  genesis_hash=end['genesis_hash'],certificate_hash=end['certificate_hash'],route_wallets=wallets)
        boundary=[[0]*5 for _ in wallets];boundary[0][1]=1
        inside=[[int(i!=j and (i,j)!=(0,1)) for j in range(5)] for i in range(5)]
        rows=[dict(index='9',block='c'*64,height=50,time_ns=str(self.origin+1),applied=1,rejected=0,
                   applied_routes=boundary),
              dict(index='10',block='d'*64,height=51,time_ns=str(self.origin+self.second),applied=19,rejected=0,
                   applied_routes=inside)]
        def analyze(latest, pages):
            return a.signed_inclusion_window(window_seconds=2,start_utc_ns=[self.origin,latest],
                                             start=start,end=end,pages=pages)['payment_routes']
        pages=[dict(page,blocks=[row]) for row in rows]
        certain=analyze(self.origin,pages)
        self.assertEqual(len(certain['directions']),20)
        self.assertTrue(certain['all_directions_proven'])
        uncertain=analyze(self.origin+1,pages)
        self.assertFalse(uncertain['all_directions_proven'])
        route=uncertain['directions'][0]
        self.assertEqual((route['sender'],route['recipient'],route['applied_min'],route['applied_max']),
                         (wallets[0],wallets[1],0,1))
        with self.assertRaises(ValueError):
            analyze(self.origin,[pages[0],dict(pages[1],route_wallets=wallets[::-1])])

    def test_reconciled_older_slice_only_proves_stalls_strictly_inside_its_times(self):
        result = self.window(5, self.checkpoint(50, 8, 80), self.checkpoint(60, 11, 104, 1),
            [self.batch(9, 50, 15*self.second//10, blocks=2, applied=14, rejected=1),
             self.batch(11, 58, 35*self.second//10)])
        self.assertEqual(result["certified_deltas_between_checkpoints"], {"blocks":3,"applied":24,"rejected":1})
        self.assertEqual(result["certain_activity_seconds"], [1,3])
        self.assertEqual(result["certain_stall_seconds"], [2])
        self.assertEqual(result["unknown_seconds"], [0,4])
        self.assertFalse(result["continuous_activity_proven"])

    def test_inclusion_at_last_unbounded_timestamp_can_have_more_blocks_at_same_height(self):
        start, end = self.checkpoint(50, 8, 80), self.checkpoint(52, 10, 100)
        first = self.batch(9, 50, 0)
        for last, covered, lower in ((self.second, 0, 10), (self.second+1, 1, 0)):
            with self.subTest(last=last):
                result = self.window(1, start, end, [first,self.batch(10,51,last)])
                self.assertEqual(result["fully_covered_seconds"], covered)
                self.assertEqual(result["per_second_bounds"][0]["applied_min"], lower)
                self.assertEqual(result["per_second_bounds"][0]["applied_max"], 0 if covered else None)

    def test_uncertain_utc_origin_keeps_an_inclusion_possible_in_both_seconds(self):
        result = self.window(2,self.checkpoint(50,8,80,offset=0),
            self.checkpoint(53,9,90,offset=2*self.second+2),
            [self.batch(9,51,self.second+1)],uncertainty=2)
        self.assertEqual(result["unknown_seconds"], [0,1])
        self.assertEqual([row["applied_max"] for row in result["per_second_bounds"]], [10,10])
        self.assertEqual([row["applied_min"] for row in result["per_second_bounds"]], [0,0])

    def test_checkpoint_deltas_and_position_sequence_are_required(self):
        start, end = self.checkpoint(50,8,80), self.checkpoint(54,10,100)
        first = self.batch(9,50,self.second)
        alternatives = (
            self.batch(11,51,2*self.second),
            self.batch(10,50,2*self.second),
            self.batch(10,51,self.second),
            self.batch(10,54,2*self.second),
            self.batch(10,51,2*self.second,applied=9),
            self.batch(10,51,2*self.second,rejected=1),
        )
        for invalid in alternatives:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.window(2,start,end,[first,invalid])

    def test_zero_deltas_prove_a_quiet_window_when_state_times_cover_it(self):
        start = self.checkpoint(50,8,80,offset=0)
        end = self.checkpoint(52,8,80,offset=2*self.second)
        result = self.window(2,start,end,[])
        self.assertEqual(result["certain_stall_seconds"], [0,1])
        with self.assertRaises(ValueError):
            self.window(2,start,{**end,"certificate_height":50},[])


class RecordedFiveNodeReportTests(unittest.TestCase):
    def report(self):
        roles = "ABCDE"
        samples = []
        for second in (0, 1, 2, 3, 120):
            row = {role: {
                "fresh_certificate": True, "worker_active": role != "E", "payments": str(min(second, 1)),
                "outer_cpu_s": 100 + index + int(second == 120) * 2,
                "native_cpu_s": 50 + index + int(second == 120) * 3,
            } for index, role in enumerate(roles)}
            samples.append({"second": second, "sample_monotonic_ns": str((second + 5) * 10**9), "roles": row})
        return {
            "schema": "gg.dagoblin.five-node-observed-120s.v1",
            "duration_s": 120, "cpu_logical_processors": 10, "resource_sample_elapsed_s": 120,
            "profiles": {role: "local-publisher-" + role for role in roles},
            "cpu_sources_by_role": {role: {"outer": "outer-" + role, "native_job": "job-" + role} for role in roles},
            "resource_deltas": {role: {"outer_cpu_s": 2, "native_cpu_s": 3} for role in roles},
            "samples": samples,
            "proof": {"blocks": 4, "applied": 40, "rejected": 0,
                      "creator_blocks": {role: 1 for role in "ABCD"},
                      "confirmed_directions": {"A->E": 20, "E->D": 20},
                      "exact_receipt": {"state": "APPLIED", "tx": "private-test-marker"}},
        }

    def test_disjoint_exact_cpu_and_certified_summary_without_publishing_identifiers(self):
        summary = a.recorded_five_node_report(self.report())
        self.assertEqual(summary["cpu"]["endpoint_span_seconds"], F(120))
        self.assertEqual(summary["cpu"]["outer_cpu_seconds"], F(10))
        self.assertEqual(summary["cpu"]["native_job_cpu_seconds"], F(15))
        self.assertEqual(summary["cpu"]["combined_percent_of_logical_machine"], F(25, 12))
        self.assertEqual(summary["recorded_proof_summary"]["directions_with_applied_payments"], 2)
        self.assertEqual(summary["recorded_proof_summary"]["creator_blocks"], dict.fromkeys("ABCD", 1))
        self.assertNotIn("private-test-marker", repr(summary))
        self.assertNotIn("local-publisher", repr(summary))

    def report_with_gpu_window(self):
        report = self.report()
        start = 1_795_796_000_000_000_000
        report.update(utc_start_ns=str(start), clock_calibration_uncertainty_ns=10_000)
        intervals = []
        for second in range(120):
            first = start + second * 10**9
            intervals.append({"second":second, "from_unix_ns":first, "through_unix_ns":first+10**9,
                "from_uncertainty_ns":1_000, "through_uncertainty_ns":1_000, "aligned_to_schedule":True,
                "physical_busy_percent":20 if second < 60 else 10,
                "process_group_busy_percent":{"A":5, "B":None, "C":0, "D":0, "E":None}})
        report["gpu_window"] = {"schema":"gg.local.windows-gpu-window.v1",
            "provider":"Windows WDDM GPU Engine PDH raw utilization counter",
            "metric":"BUSIEST_HARDWARE_ENGINE_PER_SCOPE", "planned_start_unix_ns":start,
            "duration_seconds":120, "alignment_tolerance_ns":100_000_000, "intervals":intervals}
        return report

    def report_with_same_window(self):
        report = self.report_with_gpu_window()
        roles = "ABCDE"
        wallets = dict(zip(roles, (character * 64 for character in "12345")))
        report.update(monotonic_start_ns=5 * 10**9, cpu_sources_by_role={
            role: {"outer": "outer-" + role, "native_job": "job-" + role} for role in roles})
        report["gpu_window"]["process_group_basis"] = {
            role: "DIRECT_OPENCL_WORKER" if role == "A" else "FIXED_PIDS" for role in roles}
        origin = int(report["utc_start_ns"])
        offsets = [-10**8] + [second * 10**9 + 5 * 10**8 for second in range(120)] + [120 * 10**9 + 10**8]
        matrix = [[int(source != target) for target in range(5)] for source in range(5)]
        blocks = [
            dict(index=str(101 + index), block=f"{index:064x}", height=1000 + index,
                 time_ns=str(origin + offset), applied=20, rejected=0, applied_routes=matrix)
            for index, offset in enumerate(offsets)
        ]
        end_height = blocks[-1]["height"] + 1
        page = dict(state="READY", source="RETAINED", kind="inclusion", certificate_height=end_height,
                    genesis_hash="a" * 64, certificate_hash="c" * 64, route_wallets=list(wallets.values()))
        report["signed_inclusion"] = dict(
            wallets_by_role=wallets, pages=[dict(page, blocks=blocks[i:i+16]) for i in range(0, len(blocks), 16)],
            start=dict(certificate_height=1000, genesis_hash="a" * 64, certificate_hash="b" * 64,
                       certified_time_ns=str(origin - 10**9), certified_blocks=100,
                       certified_transactions=200, rejected_transactions=5),
            end=dict(certificate_height=end_height, genesis_hash="a" * 64, certificate_hash="c" * 64,
                     certified_time_ns=str(origin + 121 * 10**9), certified_blocks=100 + len(blocks),
                     certified_transactions=200 + len(blocks) * 20, rejected_transactions=5))
        return report

    def test_same_window_derives_routes_continuity_and_resources_from_reconciled_evidence(self):
        report = self.report_with_same_window()
        result = a.recorded_five_node_report(report)
        evidence = result["same_window_evidence"]
        included = evidence["signed_inclusion"]
        self.assertTrue(evidence["complete_archive_and_resource_coverage"])
        self.assertEqual(evidence["cpu"]["combined_percent_of_logical_machine"], F(25, 12))
        self.assertEqual(evidence["physical_gpu_measured_seconds"], 120)
        self.assertEqual(evidence["direct_opencl_worker_roles_with_measured_activity"], ["A"])
        self.assertEqual(evidence["aligned_fresh_certificate_samples_by_role"], dict.fromkeys("ABCDE", 5))
        self.assertFalse(evidence["five_node_observation_coverage"]["complete"])
        self.assertEqual(evidence["five_node_observation_coverage"]["sample_points_with_all_five"], 5)
        self.assertEqual(included["basis"], "CALLER_VERIFIED_CANONICAL_SDK_INCLUSIONS")
        self.assertEqual(included["certified_deltas_between_checkpoints"]["applied"], 2440)
        self.assertEqual(included["window_counter_bounds"]["applied"], {"min": 2400, "max": 2400})
        self.assertTrue(included["continuous_activity_proven"])
        routes = included["payment_routes"]
        self.assertTrue(routes["all_20_directions_proven"])
        self.assertEqual(routes["proven_direction_count"], 20)
        self.assertEqual(routes["directions"][0],
                         {"sender_role": "A", "recipient_role": "B", "applied_min": 120, "applied_max": 120})
        self.assertEqual(result["recorded_proof_summary"]["directions_with_applied_payments"], 2)
        self.assertNotIn("outer-A", repr(result))
        self.assertNotIn(report["signed_inclusion"]["wallets_by_role"]["A"], repr(result))

    def test_same_window_distinguishes_missing_and_stale_final_validator_observations(self):
        for final in ("fresh", "missing", "stale"):
            with self.subTest(final=final):
                report = self.report_with_same_window()
                samples = report["samples"]
                samples[-1:-1] = [
                    {"second": second, "sample_monotonic_ns": str((5 + second) * 10**9),
                     "roles": {role: dict(row) for role, row in samples[3]["roles"].items()}}
                    for second in range(4, 120)
                ]
                if final == "missing":
                    del samples[-1]["roles"]["D"]
                elif final == "stale":
                    samples[-1]["roles"]["D"]["fresh_certificate"] = False
                evidence = a.recorded_five_node_report(report)["same_window_evidence"]
                coverage = evidence["five_node_observation_coverage"]
                self.assertTrue(evidence["signed_inclusion"]["continuous_activity_proven"])
                self.assertEqual(evidence["complete_archive_and_resource_coverage"], final != "missing")
                self.assertEqual(coverage, {
                    "complete": final == "fresh",
                    "required_sample_points": 121,
                    "sample_points_with_all_five": 121 if final == "fresh" else 120,
                    "missing_or_unaligned_by_second": [] if final == "fresh" else [{"second": 120, "roles": ["D"]}],
                })

    def test_same_window_marks_missing_or_misaligned_cpu_and_physical_gpu(self):
        for change in (
            lambda report: report.pop("cpu_sources_by_role"),
            lambda report: report["cpu_sources_by_role"]["B"].update(native_job="OUTER-a"),
            lambda report: report["samples"][-1].update(sample_monotonic_ns=125_101_000_000),
        ):
            report = self.report_with_same_window()
            report.pop("resource_sample_elapsed_s")
            change(report)
            evidence = a.recorded_five_node_report(report)["same_window_evidence"]
            self.assertTrue(evidence["signed_inclusion"]["continuous_activity_proven"])
            self.assertIsNone(evidence["cpu"]["combined_percent_of_logical_machine"])
            self.assertFalse(evidence["complete_archive_and_resource_coverage"])
        report = self.report_with_same_window()
        report["gpu_window"]["intervals"][0]["physical_busy_percent"] = None
        evidence = a.recorded_five_node_report(report)["same_window_evidence"]
        self.assertEqual(evidence["physical_gpu_measured_seconds"], 119)
        self.assertFalse(evidence["complete_archive_and_resource_coverage"])

    def test_same_window_rejects_mismatched_wallets_checkpoints_pages_and_gpu_scope(self):
        for change in (
            lambda report, archive: archive["wallets_by_role"].update(E=archive["wallets_by_role"]["A"]),
            lambda report, archive: archive["pages"][0]["route_wallets"].reverse(),
            lambda report, archive: archive["pages"].pop(),
            lambda report, archive: archive["start"].pop("certificate_hash"),
            lambda report, archive: archive["end"].update(genesis_hash="d" * 64),
            lambda report, archive: report["gpu_window"]["process_group_basis"].pop("E"),
        ):
            report = self.report_with_same_window()
            change(report, report["signed_inclusion"])
            with self.assertRaises(ValueError):
                a.recorded_five_node_report(report)

    def test_same_window_ignores_reported_routes_when_no_certain_direction_was_included(self):
        report = self.report_with_same_window()
        archive = report["signed_inclusion"]
        routes = {source + "->" + target: 1 for source in "ABCDE" for target in "ABCDE" if source != target}
        report["proof"]["confirmed_directions"] = routes
        archive["pages"] = []
        for field in ("certified_blocks", "certified_transactions"):
            archive["end"][field] = archive["start"][field]
        evidence = a.recorded_five_node_report(report)["same_window_evidence"]["signed_inclusion"]
        self.assertEqual(evidence["payment_routes"]["proven_direction_count"], 0)
        self.assertEqual(len(evidence["payment_routes"]["directions"]), 20)
        self.assertFalse(evidence["payment_routes"]["all_20_directions_proven"])
        self.assertEqual(evidence["certain_stall_seconds"], list(range(120)))

    def test_same_window_uses_the_uncertain_cut_and_does_not_require_light_gpu(self):
        report = self.report_with_same_window()
        report["gpu_window"]["process_group_basis"].pop("E")
        for row in report["gpu_window"]["intervals"]:
            row["process_group_busy_percent"].pop("E")
        archive = report["signed_inclusion"]
        archive["pages"][-1]["blocks"].pop()
        archive["end"]["certified_blocks"] -= 1
        archive["end"]["certified_transactions"] -= 20
        archive["end"]["certified_time_ns"] = str(int(report["utc_start_ns"]) + 120 * 10**9)
        result = a.recorded_five_node_report(report)
        evidence = result["same_window_evidence"]
        self.assertNotIn("E", result["recorded_gpu_window"]["recorded_scope_roles"])
        self.assertEqual(evidence["physical_gpu_measured_seconds"], 120)
        self.assertEqual(evidence["signed_inclusion"]["fully_covered_seconds"], 119)
        self.assertEqual(evidence["signed_inclusion"]["window_counter_bounds"]["applied"], {"min": 2400, "max": None})
        self.assertFalse(evidence["complete_archive_and_resource_coverage"])

    def test_physical_gpu_windows_keep_role_gaps_and_distinguish_measured_zero(self):
        report = self.report_with_gpu_window()
        rows = report["gpu_window"]["intervals"]
        rows[60].update(through_unix_ns=None, through_uncertainty_ns=None, aligned_to_schedule=False)
        rows[61].update(from_unix_ns=None, from_uncertainty_ns=None, aligned_to_schedule=False)
        for row in rows[60:62]:
            row.update(physical_busy_percent=None, process_group_busy_percent=dict.fromkeys("ABCDE"))
        result = a.recorded_five_node_report(report)["recorded_gpu_window"]
        self.assertEqual(result["aligned_seconds"], 118)
        self.assertEqual(result["physical"], {"measured_seconds":118, "mean_percent":F(890, 59)})
        self.assertEqual(result["by_role"]["A"], {"measured_seconds":118, "mean_percent":F(5)})
        self.assertEqual(result["by_role"]["C"], {"measured_seconds":118, "mean_percent":F(0)})
        self.assertEqual(result["by_role"]["E"], {"measured_seconds":0, "mean_percent":None})

    def test_gpu_report_keeps_the_owned_cohort_separate_from_whole_device_utilization(self):
        report = self.report_with_same_window()
        rows = report['gpu_window']['intervals']
        for row in rows:
            row['cohort_busy_percent'] = 7 if row['second'] < 60 else 5
        result = a.recorded_five_node_report(report)
        window = result['recorded_gpu_window']
        self.assertEqual(window['physical']['mean_percent'],15)
        self.assertEqual(window['cohort'],{'measured_seconds':120,'mean_percent':F(6)})
        self.assertEqual(result['same_window_evidence']['cohort_gpu_measured_seconds'],120)
        for conflicting in (4,21):
            rows[0]['cohort_busy_percent'] = conflicting
            with self.assertRaises(ValueError):
                a.recorded_five_node_report(report)

    def test_overlapping_or_unbound_cpu_sources_have_no_aggregate(self):
        for missing in (True,False):
            report = self.report()
            if missing:
                report.pop('cpu_sources_by_role')
            else:
                report['cpu_sources_by_role']['B']['native_job'] = 'OUTER-A'
            summary = a.recorded_five_node_report(report)
            self.assertFalse(summary['cpu']['distinct_recorded_sources'])
            self.assertIsNone(summary['cpu']['combined_percent_of_logical_machine'])
            self.assertIsNone(summary['cpu']['native_job_cpu_seconds'])
            self.assertEqual(summary['roles']['A']['native_job_cpu_seconds'],F(3))

    def test_gpu_report_rejects_another_window_forged_alignment_and_role_busy_above_physical(self):
        for change in (
            lambda report, gpu: gpu.update(planned_start_unix_ns=gpu['planned_start_unix_ns']+10**9),
            lambda report, gpu: gpu['intervals'][0].update(aligned_to_schedule=False),
            lambda report, gpu: gpu['intervals'][0]['process_group_busy_percent'].update(A=50),
            lambda report, gpu: gpu['intervals'][1].update(second=0),
        ):
            report = self.report_with_gpu_window()
            change(report, report['gpu_window'])
            with self.assertRaises(ValueError):
                a.recorded_five_node_report(report)

    def test_stale_and_missing_intervals_and_queue_finish_are_distinct_from_inclusion(self):
        report = self.report()
        report["samples"][2]["roles"]["A"]["fresh_certificate"] = False
        report["samples"][3]["roles"].pop("A")
        report["samples"][2]["roles"]["C"]["wait"] = "APPROVED_ACCOUNT_QUEUE_COMPLETE"
        report["results_context"] = {"actual_queue_end_seconds": {"C": "9/5"}}
        result = a.recorded_five_node_report(report)
        desktop, cli = result["roles"]["A"], result["roles"]["C"]
        self.assertEqual(desktop["payment_counter_advanced_intervals"], 1)
        self.assertEqual(desktop["payment_counter_unchanged_intervals"], 0)
        self.assertEqual(desktop["payment_counter_unobserved_intervals"], 119)
        self.assertEqual(desktop["present_without_fresh_certificate_samples"], 1)
        self.assertEqual(desktop["missing_samples"], 117)
        self.assertEqual(cli["longest_unchanged_sample_span_seconds"], F(2))
        self.assertEqual(cli["first_queue_complete_sample_second"], 2)
        self.assertEqual(cli["recorded_queue_finish_seconds"], F(9, 5))

    def test_missing_and_reset_native_counters_and_duplicate_sources_never_become_totals(self):
        report = self.report()
        report["samples"][-1]["roles"]["A"]["native_cpu_s"] = None
        report["samples"][-1]["roles"]["B"]["native_cpu_s"] = 1
        summary = a.recorded_five_node_report(report)
        self.assertEqual(summary["cpu"]["native_job_roles_measured"], 3)
        self.assertEqual(summary["cpu"]["outer_cpu_seconds"], F(10))
        self.assertIsNone(summary["cpu"]["native_job_cpu_seconds"])
        self.assertIsNone(summary["cpu"]["combined_percent_of_logical_machine"])
        report["profiles"]["B"] = report["profiles"]["A"].upper()
        summary = a.recorded_five_node_report(report)
        self.assertFalse(summary["cpu"]["distinct_recorded_roles"])
        self.assertIsNone(summary["cpu"]["outer_cpu_seconds"])

    def test_inconsistent_deltas_wrong_window_and_repeated_samples_fail(self):
        for mutation in (
            lambda report: report["resource_deltas"]["A"].update(outer_cpu_s=3),
            lambda report: report.update(resource_sample_elapsed_s=121),
            lambda report: report["samples"].insert(1, report["samples"][0]),
            lambda report: report["proof"]["confirmed_directions"].update({"C->C": 5}),
        ):
            report = self.report()
            mutation(report)
            with self.assertRaises(ValueError):
                a.recorded_five_node_report(report)

    def test_cli_report_decimals_are_exact_and_existing_calculation_parser_is_unchanged(self):
        report = self.report()
        report["physical_gpu_samples"], report["physical_gpu_mean_percent"] = 120, 0.125
        command = [sys.executable, "-B", str(Path(a.__file__)), "--five-node-report", "-"]
        result = subprocess.run(command, input=json.dumps(report), text=True, capture_output=True, timeout=5, check=False)
        self.assertEqual(result.returncode, 0, result.stdout)
        saved = json.loads(result.stdout)
        self.assertEqual(saved["recorded_physical_gpu"], {"mean_percent": "1/8", "samples": 120})
        self.assertEqual(saved["cpu"]["combined_percent_of_logical_machine"], "25/12")
        bad_json = json.dumps(report).replace("0.125", "1e99999999")
        result = subprocess.run(command, input=bad_json, text=True, capture_output=True, timeout=5, check=False)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertEqual(json.loads(result.stdout)["status"], "INVALID_INPUT")


class ComparisonAndCliTests(unittest.TestCase):
    def contract(self):
        return {field: {"evidence": field + "-same"} for field in a.COMPARISON_FIELDS}

    def test_each_unequal_or_unknown_contract_blocks_comparison(self):
        baseline = self.contract()
        for field in a.COMPARISON_FIELDS:
            for value in (None, "UNKNOWN", {}, {"evidence": "different"}):
                candidate = dict(baseline, **{field: value})
                with self.subTest(field=field, value=value):
                    result = a.comparison_eligibility(baseline=baseline, candidate=candidate)
                    self.assertEqual(result["status"], "INCOMPARABLE")
                    self.assertIsNone(result["speedup"])
            missing = dict(baseline)
            missing.pop(field)
            self.assertEqual(a.comparison_eligibility(baseline=baseline, candidate=missing)["status"], "INCOMPARABLE")

    def test_equal_metadata_only_permits_measurement_and_types_are_not_aliased(self):
        baseline = self.contract()
        self.assertEqual(a.comparison_eligibility(baseline=baseline, candidate=dict(baseline))["status"],
                         "ELIGIBLE_FOR_CONTROLLED_COMPARISON")
        self.assertEqual(a.comparison_eligibility(baseline=dict(baseline, workload=True),
                                                candidate=dict(baseline, workload=1))["status"], "INCOMPARABLE")
        self.assertEqual(a.comparison_eligibility(baseline=dict(baseline, workload={"x": "UNKNOWN"}),
                                                candidate=baseline)["unknown_fields"], ["workload"])

    def cli(self, *args, input_text=None):
        return subprocess.run([sys.executable, str(Path(a.__file__)), *args], input=input_text,
                              text=True, capture_output=True, timeout=5, check=False)

    def test_cli_defaults_to_exact_json_examples_without_state_writes(self):
        result = self.cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["status"], "ANALYTICAL_EXAMPLES_NOT_BENCHMARKS")
        self.assertEqual(output["100k_hybrid_ml_dsa_65_transactions"]["per_full_receiver"]["decimal_MB_per_second"], "3629/10")
        self.assertEqual(result.stderr, "")

    def test_cli_custom_file_and_stdin_are_equivalent(self):
        request = {"operation": "capacity_bounds", "parameters": {
            "transactions_per_block": 1000, "payload_bytes": 186, "signature_bytes": 64,
            "link": {"value": 1, "unit": "Gib/s"}, "utilization": "3/4",
        }}
        encoded = json.dumps(request)
        stdin = self.cli("--input", "-", input_text=encoded)
        with tempfile.TemporaryDirectory(prefix="gg-dagoblin-plan-") as temp:
            path = Path(temp) / "plan.json"
            path.write_text(encoded, encoding="utf-8")
            file = self.cli("--input", str(path))
            self.assertEqual(set(Path(temp).iterdir()), {path})
        self.assertEqual(stdin.returncode, 0, stdin.stderr)
        self.assertEqual(file.returncode, 0, file.stderr)
        self.assertEqual(stdin.stdout, file.stdout)
        output = json.loads(stdin.stdout)
        self.assertEqual(output["scenario_unique_transactions_per_second"], "50331648/125")

    def test_cli_malformed_duplicate_unknown_or_oversize_input(self):
        for text in ("{", "[]", '{"operation":"__import__","parameters":{}}',
                     '{"operation":"link_bytes_per_second","parameters":{"value":1.5,"unit":"B/s"}}',
                     '{"operation":"link_bytes_per_second","parameters":{"value":NaN,"unit":"B/s"}}',
                     '{"operation":"link_bytes_per_second","parameters":{"value":1,"value":2,"unit":"B/s"}}',
                     '{"operation":"wire_budget","parameters":{"private_input_marker":1}}',
                     " " * (a.MAX_INPUT_BYTES + 1)):
            with self.subTest(size=len(text)):
                result = self.cli("--input", "-", input_text=text)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["status"], "INVALID_INPUT")
                self.assertNotIn("private_input_marker", result.stdout)
                self.assertEqual(result.stderr, "")

    def test_request_dispatch_only_permits_explicit_pure_operations(self):
        self.assertEqual(a.run_request({"operation": "link_bytes_per_second",
                                       "parameters": {"value": 1, "unit": "B/s"}}), 1)
        with self.assertRaises(ValueError):
            a.run_request({"operation": "capacity_bounds", "parameters": {}, "extra": True})
        with self.assertRaises(ValueError):
            a.run_request({"operation": "capacity_bounds", "parameters": {}})


if __name__ == "__main__":
    unittest.main()
