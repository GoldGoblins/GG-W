"""Case-level quality recommendations never replace frozen-suite validation."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import research_evaluation as evaluation
from backend.test_artifact_budget import ArtifactBudget


class EvaluationGateTests(unittest.TestCase):
    def setUp(self):
        self.suite = {"title": "Frozen comparison", "cases": [
            {"case_id": "kept", "expected": 1, "context": {"evaluation_split": "TRAIN"}},
            {"case_id": "gain-a", "expected": 1, "context": {"evaluation_split": "TRAIN"}},
            {"case_id": "gain-b", "expected": 1, "context": {"evaluation_split": "TRAIN"}},
            {"case_id": "held", "expected": 1, "context": {"evaluation_split": "HOLDOUT"}}]}

    def packet(self, baseline=(1, 0, 0, 1), candidate=(1, 1, 0, 1)):
        return {"suite_revision": evaluation.freeze(self.suite)["suite_revision"], "attempts": [
            {"variant": variant, "case_id": case["case_id"], "completed": True,
             "aborted": False, "result": answer}
            for variant, answers in (("before", baseline), ("after", candidate))
            for case, answer in zip(self.suite["cases"], answers)]}

    def gate(self, packet=None, suite=None, **names):
        return evaluation.evaluate_gate(self.suite if suite is None else suite,
            self.packet() if packet is None else packet,
            baseline=names.get("baseline", "before"), candidate=names.get("candidate", "after"))

    def files(self, scratch, packet=None, suite=None):
        source, result = scratch.path / "suite.json", scratch.path / "results.json"
        source.write_text(json.dumps(self.suite if suite is None else suite), encoding="utf-8")
        result.write_text(json.dumps(self.packet() if packet is None else packet), encoding="utf-8")
        scratch.check_budget()
        return source, result

    def test_true_gain_is_explicit_recommendation_with_no_authority(self):
        result = self.gate()
        self.assertEqual(result["status"], "RECOMMENDED")
        self.assertIs(result["quality_recommendation"], True)
        self.assertEqual(result["improvements"], ["gain-a"])
        self.assertEqual(result["regressions"], [])
        self.assertEqual(result["splits"]["HOLDOUT"],
            {"case_count": 1, "baseline_accepted": 1, "candidate_accepted": 1})
        self.assertEqual(result["action_authority"], "NONE")
        self.assertEqual(result["model_calls"], 0)
        self.assertIs(result["automatic_adoption"], False)

    def test_higher_total_cannot_hide_a_training_case_regression(self):
        packet = self.packet(candidate=(0, 1, 1, 1))
        scores = evaluation.evaluate(self.suite, packet)
        counts = {row["variant"]: row["accepted"] for row in scores["variants"]}
        self.assertGreater(counts["after"], counts["before"])
        result = self.gate(packet)
        self.assertEqual(result["status"], "NOT_RECOMMENDED")
        self.assertEqual(result["regressions"], ["kept"])
        self.assertIs(result["quality_recommendation"], False)

    def test_holdout_regression_blocks_training_gains(self):
        result = self.gate(self.packet(candidate=(1, 1, 1, 0)))
        self.assertEqual(result["regressions"], ["held"])
        self.assertIn("EVALUATION_GATE_CASE_REGRESSION", result["reasons"])

    def test_equal_answers_never_claim_a_gain(self):
        for answers in ((1, 0, 0, 1), (1, 1, 1, 1)):
            with self.subTest(answers=answers):
                result = self.gate(self.packet(answers, answers))
                self.assertEqual(result["status"], "NOT_RECOMMENDED")
                self.assertEqual(result["reasons"], ["EVALUATION_GATE_NO_PROVEN_GAIN"])

    def test_missing_variant_or_case_remains_incomplete(self):
        for keep in (0, 4, 7):
            with self.subTest(attempts=keep):
                packet = self.packet()
                packet["attempts"] = packet["attempts"][:keep]
                result = self.gate(packet)
                self.assertEqual(result["status"], "INCOMPLETE")
                self.assertTrue(result["coverage_gaps"])
                self.assertIs(result["quality_recommendation"], False)

    def test_aborted_incomplete_or_resultless_case_blocks_gain(self):
        for changes, reason in (({"aborted": True}, "ABORTED"),
                                ({"completed": False}, "NOT_COMPLETED"),
                                ({"completed": None}, None),
                                ({"remove_result": True}, "RESULT_MISSING")):
            with self.subTest(changes=changes):
                packet = self.packet()
                if "remove_result" in changes:
                    del packet["attempts"][4]["result"]
                else:
                    packet["attempts"][4].update(changes)
                if reason is None:
                    with self.assertRaisesRegex(ValueError, "FLAG_INVALID"):
                        self.gate(packet)
                else:
                    result = self.gate(packet)
                    self.assertEqual(result["status"], "INCOMPLETE")
                    self.assertEqual(result["coverage_gaps"][0]["reason"], reason)

    def test_ambiguous_flags_and_costs_retain_existing_validation(self):
        for field, value in (("completed", 1), ("aborted", "false"),
                             ("duration_ms", True), ("retries", False)):
            with self.subTest(field=field):
                packet = self.packet()
                packet["attempts"][4][field] = value
                with self.assertRaises(ValueError):
                    self.gate(packet)

    def test_boolean_result_is_not_numeric_success(self):
        packet = self.packet(candidate=(1, True, 0, 1))
        result = self.gate(packet)
        self.assertEqual(result["status"], "NOT_RECOMMENDED")
        self.assertEqual(result["improvements"], [])

    def test_distinct_explicit_named_variants_are_required(self):
        for baseline, candidate in (("before", "before"), (" before ", "before"),
                                    ("", "after"), (True, "after")):
            with self.subTest(baseline=baseline, candidate=candidate):
                with self.assertRaises(ValueError):
                    self.gate(baseline=baseline, candidate=candidate)
        self.assertEqual(self.gate(candidate="absent")["status"], "INCOMPLETE")

    def test_every_case_needs_a_frozen_declared_split(self):
        for context in ({}, {"evaluation_split": True}, {"evaluation_split": "holdout"},
                        {"evaluation_split": "TEST"}, [], None):
            with self.subTest(context=context):
                suite = copy.deepcopy(self.suite)
                suite["cases"][0]["context"] = context
                packet = self.packet()
                packet["suite_revision"] = evaluation.freeze(suite)["suite_revision"]
                with self.assertRaisesRegex(ValueError, "FROZEN_SPLIT_REQUIRED"):
                    self.gate(packet, suite)

    def test_no_holdout_or_no_train_cannot_be_invented(self):
        for split in ("TRAIN", "HOLDOUT"):
            with self.subTest(split=split):
                suite = copy.deepcopy(self.suite)
                for case in suite["cases"]:
                    case["context"]["evaluation_split"] = split
                packet = self.packet()
                packet["suite_revision"] = evaluation.freeze(suite)["suite_revision"]
                packet["evaluation_split"] = "HOLDOUT"  # Result metadata has no authority.
                with self.assertRaisesRegex(ValueError, "TRAIN_AND_HOLDOUT_REQUIRED"):
                    self.gate(packet, suite)

    def test_changed_expected_sources_or_split_is_stale(self):
        packet = self.packet()
        for field, value in (("expected", 2), ("source_urls", ["https://example.org/new"]),
                             ("context", {"evaluation_split": "HOLDOUT"})):
            with self.subTest(field=field):
                suite = copy.deepcopy(self.suite)
                suite["cases"][0][field] = value
                result = self.gate(packet, suite)
                self.assertEqual(result["status"], "STALE")
                self.assertIs(result["quality_recommendation"], False)

    def test_duplicate_attempt_unknown_case_and_unsafe_source_are_rejected(self):
        duplicate = self.packet()
        duplicate["attempts"].append(copy.deepcopy(duplicate["attempts"][0]))
        unknown = self.packet()
        unknown["attempts"][0]["case_id"] = "not-frozen"
        for packet in (duplicate, unknown):
            with self.assertRaisesRegex(ValueError, "ATTEMPT_INVALID"):
                self.gate(packet)
        suite = copy.deepcopy(self.suite)
        suite["cases"][0]["source_urls"] = ["https://name:password@example.org/source"]
        with self.assertRaisesRegex(ValueError, "SOURCES_INVALID"):
            self.gate(suite=suite)

    def test_duplicate_json_keys_cannot_bypass_file_gate(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            source, results = self.files(scratch)
            body = json.dumps(self.packet()).replace('"result": 0', '"result": 0, "result": 1', 1)
            results.write_text(body, encoding="utf-8")
            result = evaluation.evaluate_gate_files(source, results, baseline="before", candidate="after")
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual(result["reason"], "EVALUATION_DUPLICATE_KEY")
            self.assertIs(result["quality_recommendation"], False)

    def test_data_only_workbench_uses_same_reader(self):
        from backend import research_workbench
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            source, results = self.files(scratch)
            result = research_workbench.command("evaluation_gate", {
                "suite_path": str(source), "results_path": str(results),
                "baseline": "before", "candidate": "after"})
            self.assertEqual(result["status"], "RECOMMENDED")

    def test_cli_reports_recommendation_and_negative_exit(self):
        project = Path(__file__).resolve().parents[1]
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            for answers, exit_code, status in (((1, 1, 0, 1), 0, "RECOMMENDED"),
                                              ((0, 1, 1, 1), 1, "NOT_RECOMMENDED")):
                source, results = self.files(scratch, self.packet(candidate=answers))
                run = subprocess.run([sys.executable, "-X", "utf8", "-B", str(project / "gg-research"),
                    "evaluation-gate", str(source), str(results), "--baseline", "before", "--candidate", "after"],
                    cwd=project, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                    capture_output=True, text=True, encoding="utf-8", timeout=30)
                self.assertEqual(run.returncode, exit_code, run.stderr)
                self.assertEqual(json.loads(run.stdout)["status"], status)
                scratch.check_budget()

    def test_gate_does_not_mutate_inputs_or_execute_effects(self):
        packet = self.packet()
        original = copy.deepcopy((self.suite, packet))
        with patch("subprocess.Popen", side_effect=AssertionError("execution forbidden")), \
                patch("socket.create_connection", side_effect=AssertionError("network forbidden")), \
                patch.object(Path, "write_text", side_effect=AssertionError("write forbidden")):
            self.assertEqual(self.gate(packet)["status"], "RECOMMENDED")
        self.assertEqual((self.suite, packet), original)

    def test_regular_evaluator_output_is_unchanged_by_gate(self):
        packet = self.packet()
        before = evaluation.evaluate(self.suite, packet)
        self.gate(packet)
        self.assertEqual(evaluation.evaluate(self.suite, packet), before)
        self.assertNotIn("quality_recommendation", before)


if __name__ == "__main__":
    unittest.main()
