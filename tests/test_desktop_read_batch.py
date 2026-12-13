"""Independent read outcomes and retry provenance, without live user state."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import desktop_operator as operator
from backend import desktop_read_batch as batch


def request():
    return {"schema": batch.SCHEMA, "requests": [
        {"key": "settings", "action": "FIND", "query": "settingsPopup"},
        {"key": "workspace", "action": "SNAPSHOT"},
    ]}


def response(*, names=None, seq=12, ok=True, reason="FOUND"):
    return {"ok": ok, "reason_code": reason, "names": ["public fixture"] if names is None else names,
            "observation_seq": seq, "image": "old-image-path", "command_id": "private-transport-id",
            "task_scoped_authorization": {"fixture": "not public"}}


class DesktopReadBatchTests(unittest.TestCase):
    def setUp(self):
        self.transport = patch.object(operator, "submit")
        self.submit = self.transport.start()
        self.addCleanup(self.transport.stop)
        self.command_patch = patch.object(operator, "make_command",
            side_effect=lambda action, **fields: {"action": action, **fields})
        self.make = self.command_patch.start()
        self.addCleanup(self.command_patch.stop)

    def test_success_is_typed_semantic_only_and_omits_private_transport(self):
        self.submit.side_effect = [response(), response(reason="OBSERVED")]
        result = batch.run_batch(request())
        self.assertTrue(result["ok"])
        self.assertEqual([r["state"] for r in result["results"]], ["OK", "OK"])
        self.assertEqual([c.kwargs["visual"] for c in self.make.call_args_list], [False, False])
        self.assertNotIn("private-transport", json.dumps(result))
        self.assertNotIn("task_scoped", json.dumps(result))
        self.assertNotIn("old-image-path", json.dumps(result))
        self.assertEqual(result["results"][0]["observation"]["observation_seq"], 12)

    def test_missing_or_failed_item_keeps_siblings_and_retry_reuses_only_success(self):
        self.submit.side_effect = [response(names=[]), response(reason="OBSERVED")]
        first = batch.run_batch(request())
        self.assertFalse(first["ok"])
        self.assertEqual(first["results"][0]["state"], "MISSING")
        saved = deepcopy(first["results"][1])
        self.submit.reset_mock(side_effect=True)
        self.submit.return_value = response(seq=20)
        retried = batch.run_batch(request(), previous=first)
        self.assertTrue(retried["ok"])
        self.submit.assert_called_once()
        self.assertEqual(self.submit.call_args.args[0]["action"], "FIND")
        self.assertEqual(retried["results"][1]["observation"], saved["observation"])
        self.assertEqual(retried["results"][1]["observed_at"], saved["observed_at"])
        self.assertTrue(retried["results"][1]["reused"])
        self.assertEqual(retried["results"][1]["source"], "CALLER_PREVIOUS_OBSERVATION")

    def test_bad_transport_payload_is_local_failure_and_later_read_still_runs(self):
        self.submit.side_effect = [None, response()]
        result = batch.run_batch(request())
        self.assertFalse(result["ok"])
        self.assertEqual([r["state"] for r in result["results"]], ["FAILED", "OK"])
        self.assertEqual(self.submit.call_count, 2)

    def test_timeout_is_reported_without_raw_error_or_replay(self):
        self.submit.side_effect = [operator.DesktopOperatorError("OPERATOR_TIMEOUT"), response()]
        result = batch.run_batch(request())
        self.assertEqual(result["results"][0]["reason_code"], "OPERATOR_TIMEOUT")
        self.assertTrue(result["results"][1]["ok"])
        self.assertEqual(self.submit.call_count, 2)

    def test_invalid_write_or_late_recipe_item_rejected_before_any_effect(self):
        for edit in (lambda p: p["requests"][1].update(action="CLICK"),
                     lambda p: p["requests"][1].update(visual=True),
                     lambda p: p["requests"][1].update(key="settings"),
                     lambda p: p.update(schema="wrong")):
            with self.subTest(edit=edit):
                value = request(); edit(value)
                with self.assertRaises(ValueError): batch.run_batch(value)
                self.make.assert_not_called(); self.submit.assert_not_called()

    def test_changed_request_or_invalid_previous_observation_is_never_reused(self):
        self.submit.side_effect = [response(), response()]
        previous = batch.run_batch(request())
        self.submit.reset_mock()
        for edit in (lambda p: p["requests"][0].update(query="other"),
                     lambda p: p["results"][0].update(observed_at=""),
                     lambda p: p["results"][0].update(ok="true"),
                     lambda p: p["results"][0]["observation"].update(names="bad")):
            candidate = deepcopy(previous); edit(candidate)
            with self.assertRaises(ValueError): batch.run_batch(request(), previous=candidate)
            self.submit.assert_not_called()

    def test_total_deadline_leaves_unstarted_rows_explicit(self):
        with patch.object(batch.time, "monotonic", side_effect=[0, 0.2, 2.1]):
            self.submit.return_value = response()
            result = batch.run_batch(request(), timeout=2)
        self.assertTrue(result["results"][0]["ok"])
        self.assertEqual(result["results"][1]["state"], "NOT_RUN")
        self.submit.assert_called_once()
        self.assertAlmostEqual(self.submit.call_args.kwargs["timeout"], 1.8)

    def test_late_invalid_previous_data_is_rejected_before_retrying_earlier_failure(self):
        self.submit.side_effect = [response(names=[]), response()]
        previous = batch.run_batch(request())
        previous["results"][1]["observation"]["names"] = "invalid"
        self.submit.reset_mock()
        with self.assertRaises(ValueError): batch.run_batch(request(), previous=previous)
        self.submit.assert_not_called()

    def test_remaining_budget_below_transport_minimum_never_submits(self):
        with patch.object(batch.time, "monotonic", side_effect=[0, .4, .8]):
            result = batch.run_batch(request(), timeout=1.2)
        self.assertFalse(result["ok"])
        self.assertTrue(all(r["state"] == "NOT_RUN" for r in result["results"]))
        self.submit.assert_not_called()

    def test_largest_unicode_response_can_be_retried_without_output_or_input_loss(self):
        value = {"schema": batch.SCHEMA, "requests": [
            {"key": "\U00010400" * 80 + str(i), "action": "FIND", "query": "\U0001f680" * 256}
            for i in range(8)]}
        # Keep keys inside their public length bound, including the suffix.
        for row in value["requests"]: row["key"] = row["key"][1:]
        self.submit.return_value = response(names=["\U0001f680" * 512 for _ in range(80)])
        result = batch.run_batch(value)
        wire = json.dumps(result, ensure_ascii=False, indent=2)
        self.assertLessEqual(len(wire.encode("utf-8")), batch.MAX_WIRE_BYTES)
        self.assertTrue(all(r["observation"]["omitted_names"] > 0 for r in result["results"]))
        self.submit.reset_mock()
        with patch.object(operator.sys, "stdin", io.StringIO(wire)), redirect_stdout(io.StringIO()):
            self.assertEqual(operator.main(["batch", "--retry-failed"]), 0)
        self.submit.assert_not_called()

    def test_limits_reject_unbounded_inputs_without_transport(self):
        for timeout in (0, -1, float("nan"), float("inf"), 61, True):
            with self.assertRaises(ValueError): batch.run_batch(request(), timeout=timeout)
        value = request(); value["requests"] *= 5
        with self.assertRaisesRegex(ValueError, "BATCH_SIZE_INVALID"): batch.run_batch(value)
        self.submit.assert_not_called()

    def test_cli_json_and_retry_input_do_not_need_a_state_file(self):
        self.submit.side_effect = [response(names=[]), response()]
        out, err = io.StringIO(), io.StringIO()
        with patch.object(operator.sys, "stdin", io.StringIO(json.dumps(request()))), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(operator.main(["batch"]), 2)
        first = json.loads(out.getvalue())
        self.submit.reset_mock(side_effect=True); self.submit.return_value = response()
        out = io.StringIO()
        with patch.object(operator.sys, "stdin", io.StringIO(json.dumps(first))), redirect_stdout(out):
            self.assertEqual(operator.main(["batch", "--retry-failed"]), 0)
        self.submit.assert_called_once()
        self.assertTrue(json.loads(out.getvalue())["ok"])

    def test_cli_file_input_preserves_unicode_and_rejects_oversized_input(self):
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory(prefix="gg-read-batch-") as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                path = budget.path / "request.json"
                payload = request(); payload["requests"][0]["query"] = "\u00d6ppna inst\u00e4llningar"
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                self.submit.side_effect = [response(), response()]
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(operator.main(["batch", "--request", str(path)]), 0)
                self.assertEqual(self.submit.call_args_list[0].args[0]["text"], payload["requests"][0]["query"])
                self.submit.reset_mock()
                path.write_bytes(b" " * 65537)
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(operator.main(["batch", "--request", str(path)]), 1)
                self.submit.assert_not_called()
                budget.check_budget()


if __name__ == "__main__": unittest.main()
