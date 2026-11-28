import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import research_evaluation as evaluation


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.suite = {"title": "Known answers", "version": "1", "cases": [
            {"case_id": "arithmetic", "surface": "CODE", "expected": {"answer": 7}},
            {"case_id": "source", "surface": "RESEARCH", "expected": "UNSUPPORTED"}]}
        self.binding = evaluation.freeze(self.suite)["suite_revision"]

    def packet(self, *attempts):
        return {"suite_revision": self.binding, "attempts": list(attempts)}

    def test_same_suite_binding_is_order_independent(self):
        reordered = {"cases": self.suite["cases"], "version": "1", "title": "Known answers"}
        self.assertEqual(evaluation.freeze(reordered)["suite_revision"], self.binding)

    def test_prepared_requests_omit_expected_without_claiming_secrecy(self):
        prepared = evaluation.prepare(self.suite)
        self.assertEqual(prepared["suite_revision"], self.binding)
        self.assertTrue(all("expected" not in case for case in prepared["cases"]))
        self.assertEqual(prepared["reference_isolation"], "NONE")

    def test_empty_results_are_incomplete(self):
        self.assertEqual(evaluation.evaluate(self.suite, self.packet())["status"], "INCOMPLETE")

    def test_real_file_comparison_and_remote_path_rejection(self):
        with tempfile.TemporaryDirectory() as raw:
            suite = Path(raw) / "suite.json"
            results = Path(raw) / "results.json"
            suite.write_text(json.dumps(self.suite), encoding="utf-8")
            results.write_text(json.dumps(self.packet()), encoding="utf-8")
            self.assertEqual(evaluation.evaluate_files(str(suite), str(results))["status"], "INCOMPLETE")
        with self.assertRaises(ValueError):
            evaluation.read_json("file://example.invalid/results.json")

    def test_parent_link_rejected_before_path_resolution(self):
        with tempfile.TemporaryDirectory() as raw:
            parent = Path(raw) / "alias"
            target = parent / "results.json"
            with patch.object(evaluation, "is_link", side_effect=lambda path: path == parent), \
                    patch.object(Path, "resolve", side_effect=AssertionError("must not resolve through a link")):
                with self.assertRaisesRegex(ValueError, "LOCAL_FILE_REQUIRED"):
                    evaluation.read_json(str(target))

    def test_deep_compact_json_is_a_domain_error(self):
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "deep.json"
            target.write_text('{"nested":' + '[' * 10000 + '0' + ']' * 10000 + '}', encoding="utf-8")
            self.assertEqual(evaluation.evaluate_files(str(target), str(target))["status"], "ERROR")
        value = 0
        for _ in range(70):
            value = [value]
        self.suite["cases"][0]["expected"] = value
        with self.assertRaisesRegex(ValueError, "STRUCTURE_LIMIT"):
            evaluation.freeze(self.suite)

    def test_unsupported_acceptance_cannot_silently_change_meaning(self):
        self.suite["cases"][0]["criterion"] = "APPROXIMATE"
        with self.assertRaises(ValueError):
            evaluation.freeze(self.suite)

    def test_wrong_constant_is_false_completion(self):
        row = evaluation.evaluate(self.suite, self.packet({"variant": "candidate", "case_id": "arithmetic",
            "result": {"answer": 8}, "completed": True}))["variants"][0]
        self.assertEqual(row["accepted"], 0)
        self.assertEqual(row["false_complete"], 1)
        self.assertEqual(row["missing"], ["source"])
        self.assertIsNone(row["reported_cost_per_accepted"])

    def test_missing_case_stays_in_denominator(self):
        row = evaluation.evaluate(self.suite, self.packet({"variant": "baseline", "case_id": "arithmetic",
            "result": {"answer": 7}, "completed": True}))["variants"][0]
        self.assertEqual(row["acceptance_rate"], .5)

    def test_suite_change_invalidates_prior_result(self):
        changed = copy.deepcopy(self.suite)
        changed["cases"][0]["expected"] = {"answer": 8}
        self.assertEqual(evaluation.evaluate(changed, self.packet())["status"], "STALE")

    def test_changed_task_context_or_source_invalidates_result(self):
        for field, value in [("context", {"source_revision": "changed"}), ("source_urls", ["https://example.org/changed"])]:
            changed = copy.deepcopy(self.suite)
            changed["cases"][0][field] = value
            self.assertEqual(evaluation.evaluate(changed, self.packet())["status"], "STALE")

    def test_boolean_cannot_pass_as_number(self):
        suite = {"title": "Types", "cases": [{"case_id": "type", "expected": 1}]}
        binding = evaluation.freeze(suite)["suite_revision"]
        report = evaluation.evaluate(suite, {"suite_revision": binding, "attempts": [
            {"variant": "bad", "case_id": "type", "result": True, "completed": True}]})
        self.assertEqual(report["variants"][0]["accepted"], 0)

    def test_failure_costs_count_toward_accepted_task(self):
        report = evaluation.evaluate(self.suite, self.packet(
            {"variant": "one", "case_id": "arithmetic", "result": {"answer": 7}, "completed": True,
             "duration_ms": 10, "cost": .1, "currency": "USD", "cost_basis": "PROVIDER_REPORTED"},
            {"variant": "one", "case_id": "source", "result": "wrong", "completed": True,
             "duration_ms": 20, "cost": .2, "currency": "USD", "cost_basis": "PROVIDER_REPORTED"}))
        row = report["variants"][0]
        self.assertAlmostEqual(row["reported_cost_per_accepted"], .3)
        self.assertEqual(row["reported_duration_ms"], 30)

    def test_mixed_currencies_and_unknowns_never_imply_free(self):
        for costs in [(None, None), (.1, .2)]:
            attempts = [{"variant": "one", "case_id": c["case_id"], "result": c["expected"], "completed": True,
                "cost": cost, "currency": currency, "cost_basis": "ESTIMATED" if cost is not None else "UNKNOWN"}
                for c, cost, currency in zip(self.suite["cases"], costs, ["USD", "SEK"])]
            row = evaluation.evaluate(self.suite, self.packet(*attempts))["variants"][0]
            self.assertFalse(row["complete_cost"])
            self.assertIsNone(row["reported_cost_per_accepted"])

    def test_duplicates_and_unknown_cases_rejected(self):
        good = {"variant": "one", "case_id": "source", "result": "UNSUPPORTED", "completed": True}
        with self.assertRaises(ValueError):
            evaluation.evaluate(self.suite, self.packet(good, good))
        good["case_id"] = "absent"
        with self.assertRaises(ValueError):
            evaluation.evaluate(self.suite, self.packet(good))

    def test_nan_negative_and_truthy_completed_rejected(self):
        for field, bad in [("duration_ms", -1), ("duration_ms", 10**400), ("duration_ms", 1e308),
                           ("cost", float("nan")), ("cost", 1e308), ("completed", "yes"), ("retries", True), ("retries", None)]:
            attempt = {"variant": "one", "case_id": "source", "result": "UNSUPPORTED", "completed": True, field: bad}
            with self.assertRaises(ValueError):
                evaluation.evaluate(self.suite, self.packet(attempt))

    def test_estimated_and_provider_costs_remain_separate(self):
        attempts = [{"variant": "one", "case_id": case["case_id"], "result": case["expected"], "completed": True,
            "cost": .1, "currency": "USD", "cost_basis": basis}
            for case, basis in zip(self.suite["cases"], ["ESTIMATED", "PROVIDER_REPORTED"])]
        row = evaluation.evaluate(self.suite, self.packet(*attempts))["variants"][0]
        self.assertFalse(row["complete_cost"])
        self.assertIsNone(row["reported_cost_per_accepted"])
        self.assertEqual(set(row["cost_buckets"]), {"ESTIMATED", "PROVIDER_REPORTED"})

    def test_aborted_result_never_accepted_and_values_not_echoed(self):
        report = evaluation.evaluate(self.suite, self.packet({"variant": "one", "case_id": "source",
            "result": "do-not-echo-sensitive-content", "completed": True, "aborted": True}))
        self.assertEqual(report["variants"][0]["accepted"], 0)
        self.assertNotIn("do-not-echo-sensitive-content", str(report))


class DuplicateJsonKeyTests(unittest.TestCase):
    def evaluate_raw(self, attempt, *, packet_prefix="", suite_text=None):
        suite = {"title": "Strict JSON", "cases": [{"case_id": "one", "expected": {"answer": 42}}]}
        binding = evaluation.freeze(suite)["suite_revision"]
        packet = ('{' + packet_prefix + '"suite_revision":' + json.dumps(binding) +
                  ',"attempts":[' + attempt + ']}')
        with tempfile.TemporaryDirectory(prefix="gg-eval-duplicate-") as raw:
            root = Path(raw)
            source, results = root / "suite.json", root / "results.json"
            source.write_text(suite_text if suite_text is not None else json.dumps(suite), encoding="utf-8")
            results.write_text(packet, encoding="utf-8")
            return evaluation.evaluate_files(str(source), str(results))

    def assert_duplicate_error(self, report):
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual(report["reason"], "EVALUATION_DUPLICATE_KEY")
        self.assertEqual(report["action_authority"], "NONE")
        self.assertNotIn("variants", report)

    def test_nested_duplicate_answer_cannot_become_an_accepted_case(self):
        attempt = ('{"variant":"candidate","case_id":"one","completed":true,'
                   '"result":{"answer":0,"answer":42}}')
        self.assert_duplicate_error(self.evaluate_raw(attempt))

    def test_duplicate_packet_result_and_completion_members_are_rejected(self):
        good = '{"variant":"candidate","case_id":"one","completed":true,"result":{"answer":42}}'
        cases = [
            ("suite_revision", good, '"suite_revision":"older",'),
            ("attempts", good, '"attempts":[],'),
            ("result", '{"variant":"candidate","case_id":"one","completed":true,"result":0,"result":{"answer":42}}', ''),
            ("completed", '{"variant":"candidate","case_id":"one","completed":false,"completed":true,"result":{"answer":42}}', ''),
        ]
        for member, attempt, prefix in cases:
            with self.subTest(member=member):
                self.assert_duplicate_error(self.evaluate_raw(attempt, packet_prefix=prefix))

    def test_escaped_key_aliases_are_duplicates_after_decoding(self):
        attempt = (r'{"variant":"candidate","case_id":"one","completed":true,'
                   r'"result":{"answer":0,"\u0061nswer":42}}')
        self.assert_duplicate_error(self.evaluate_raw(attempt))

    def test_duplicate_suite_reference_is_rejected_before_scoring(self):
        suite = '{"title":"Strict JSON","cases":[{"case_id":"one","expected":0,"expected":{"answer":42}}]}'
        good = '{"variant":"candidate","case_id":"one","completed":true,"result":{"answer":42}}'
        self.assert_duplicate_error(self.evaluate_raw(good, suite_text=suite))

    def test_duplicate_error_does_not_echo_the_member_or_values(self):
        attempt = ('{"variant":"candidate","case_id":"one","completed":true,'
                   '"result":{"private-member":"private-first","private-member":"private-last"}}')
        report = self.evaluate_raw(attempt)
        self.assert_duplicate_error(report)
        shown = json.dumps(report)
        for hidden in ("private-member", "private-first", "private-last"):
            self.assertNotIn(hidden, shown)

    def test_distinct_members_and_reused_names_in_other_objects_remain_valid(self):
        value = {"left": {"value": 1}, "right": {"value": 2}, "value": 3, "Value": 4}
        with tempfile.TemporaryDirectory(prefix="gg-eval-unique-") as raw:
            path = Path(raw) / "distinct.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            self.assertEqual(evaluation.read_json(str(path)), value)
        good = '{"variant":"candidate","case_id":"one","completed":true,"result":{"answer":42}}'
        report = self.evaluate_raw(good)
        self.assertEqual(report["status"], "EVALUATED")
        self.assertEqual(report["variants"][0]["accepted"], 1)
        self.assertEqual(report["variants"][0]["false_complete"], 0)


if __name__ == "__main__":
    unittest.main()
