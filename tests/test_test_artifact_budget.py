import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget, ArtifactBudgetError, DEFAULT_CAP, DEFAULT_MIN_FREE


def check(status="PASS", name="fixture"):
    return {"name": name, "status": status, "detail": "Controlled temporary fixture result"}


class ArtifactBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gg-budget-fixture-")
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def report(self, budget, name="result.json", checks=None, **values):
        return budget.write_report(
            self.root / name, purpose="Verify bounded test artifacts",
            run_command="python -B -m unittest tests.test_test_artifact_budget",
            source_version="GG AI Desktop artifact budget v1",
            checks=[check()] if checks is None else checks,
            recreate="Run the same fixture command in an empty temporary directory", **values)

    def link(self, source, target):
        try:
            source.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            env = dict(os.environ, GG_TEST_LINK=str(source), GG_TEST_TARGET=str(target))
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference='Stop';New-Item -ItemType Junction -Path $env:GG_TEST_LINK -Target $env:GG_TEST_TARGET | Out-Null"],
                env=env, capture_output=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                self.skipTest("Host cannot create an unprivileged symlink or junction")

    def test_defaults_and_success_cleanup_preserve_other_artifacts(self):
        self.assertEqual(DEFAULT_CAP, 512 * 1024**2)
        self.assertEqual(DEFAULT_MIN_FREE, 10 * 1024**3)
        sentinel = self.root / "previous-task.bin"
        sentinel.write_bytes(b"keep")
        with ArtifactBudget(self.root) as budget:
            owned = budget.path
            (owned / "new.bin").write_bytes(b"1234567")
            self.assertEqual(budget.check_budget()["artifact_bytes"], 7)
        self.assertFalse(owned.exists())
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertEqual(self.report(budget)["status"], "PASS")
        self.assertTrue((self.root / "result.json").is_file())

    def test_body_exception_cleans_and_is_reported(self):
        budget = ArtifactBudget(self.root)
        with self.assertRaisesRegex(ValueError, "fixture failure"):
            with budget:
                owned = budget.path
                (owned / "payload").write_bytes(b"owned")
                raise ValueError("fixture failure")
        self.assertFalse(owned.exists())
        report = self.report(budget)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("BODY_EXCEPTION", report["failures"])

    def test_caught_cap_failure_cannot_be_promoted_to_pass(self):
        with self.assertRaisesRegex(ArtifactBudgetError, "ARTIFACT_BYTE_CAP"):
            with ArtifactBudget(self.root, byte_cap=4) as budget:
                owned = budget.path
                (owned / "large").write_bytes(b"12345")
                with self.assertRaisesRegex(ArtifactBudgetError, "ARTIFACT_BYTE_CAP"):
                    budget.check_budget()
        self.assertFalse(owned.exists())
        report = self.report(budget, checks=[check("PASS")])
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("ARTIFACT_BYTE_CAP", report["failures"])

    def test_low_disk_refuses_and_cleans_own_new_scratch(self):
        budget = ArtifactBudget(self.root)
        with patch("backend.test_artifact_budget.shutil.disk_usage", return_value=SimpleNamespace(free=9)):
            with self.assertRaisesRegex(ArtifactBudgetError, "MIN_FREE_SPACE"):
                with budget:
                    self.fail("must not enter on low disk")
        self.assertFalse(budget.path.exists())
        self.assertEqual(self.report(budget)["status"], "FAIL")

    def test_reparse_escape_is_refused_without_touching_target(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep").write_bytes(b"untouched")
        budget = ArtifactBudget(self.root)
        with self.assertRaisesRegex(ArtifactBudgetError, "ARTIFACT_REPARSE"):
            with budget:
                owned = budget.path
                self.link(owned / "escape", outside)
                budget.check_budget()
        self.assertFalse(owned.exists())
        self.assertEqual((outside / "keep").read_bytes(), b"untouched")
        self.assertEqual(self.report(budget)["status"], "FAIL")

    def test_linked_root_and_relative_root_are_refused(self):
        with self.assertRaisesRegex(ArtifactBudgetError, "ABSOLUTE_ROOT"):
            with ArtifactBudget(Path(".")):
                pass
        actual = self.root / "actual"
        actual.mkdir()
        linked = self.root / "linked"
        self.link(linked, actual)
        with self.assertRaisesRegex(ArtifactBudgetError, "REPARSE"):
            with ArtifactBudget(linked):
                pass
        self.assertEqual(list(actual.iterdir()), [])

    def test_hardlink_escape_is_refused_without_touching_target(self):
        outside = self.root / "original"
        outside.write_bytes(b"keep")
        with self.assertRaisesRegex(ArtifactBudgetError, "ARTIFACT_HARDLINK"):
            with ArtifactBudget(self.root) as budget:
                os.link(outside, budget.path / "linked-file")
                budget.check_budget()
        self.assertEqual(outside.read_bytes(), b"keep")
        self.assertFalse(budget.path.exists())

    def test_report_requires_finished_context_and_outside_path(self):
        with ArtifactBudget(self.root) as budget:
            with self.assertRaisesRegex(ArtifactBudgetError, "FINISHED"):
                self.report(budget)
        with self.assertRaisesRegex(ArtifactBudgetError, "OUTSIDE"):
            budget.write_report(
                budget.path / "report.json", purpose="fixture", run_command="python -B",
                source_version="TEMP", checks=[check()], recreate="repeat fixture")

    def test_report_refuses_overwrite_and_raw_payload(self):
        with ArtifactBudget(self.root) as budget:
            pass
        self.report(budget)
        original = (self.root / "result.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.report(budget)
        self.assertEqual((self.root / "result.json").read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "RAW_PAYLOAD"):
            self.report(budget, name="raw.json", failures=['{"node":"raw payload"}'])
        self.assertFalse((self.root / "raw.json").exists())

    def test_final_failure_and_empty_checks_are_not_lost(self):
        with ArtifactBudget(self.root) as budget:
            pass
        checks = [check(name="case-" + str(i)) for i in range(256)]
        checks[-1]["status"] = "FAIL"
        report = self.report(budget, checks=checks)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["checks"][-1]["status"], "FAIL")
        self.assertEqual(self.report(budget, name="empty.json", checks=[])["status"], "INCOMPLETE")

    def test_oversize_report_is_rejected_whole(self):
        with ArtifactBudget(self.root) as budget:
            pass
        rows = [{"name": "x" * 2000, "status": "FAIL", "detail": "y" * 2000} for _ in range(256)]
        with self.assertRaisesRegex(ValueError, "REPORT_BYTE_LIMIT"):
            self.report(budget, checks=rows, failures=["z" * 2000] * 256)
        self.assertFalse((self.root / "result.json").exists())

    def test_curated_text_redacts_common_credentials(self):
        with ArtifactBudget(self.root) as budget:
            pass
        report = self.report(budget, failures=["api_key=fixture-credential Bearer fixture-auth"])
        serialized = json.dumps(report)
        self.assertNotIn("fixture-credential", serialized)
        self.assertNotIn("fixture-auth", serialized)
        self.assertIn("[REDACTED]", serialized)
        self.assertEqual(report["status"], "FAIL")

    def test_caught_scan_error_is_failure(self):
        with ArtifactBudget(self.root) as budget:
            with patch("backend.test_artifact_budget.os.scandir", side_effect=PermissionError("fixture denied")):
                with self.assertRaises(PermissionError):
                    budget.check_budget()
        self.assertEqual(self.report(budget)["status"], "FAIL")

    def test_enumerated_file_retired_before_stat_counts_zero_and_keeps_live_files(self):
        with ArtifactBudget(self.root) as budget:
            retired=budget.path/'retired-vet.cfg';retired.write_bytes(b'compiler temporary')
            (budget.path/'retained').write_bytes(b'keep')
            original=os.stat;removed=[]
            def race(path,*args,**kwargs):
                if Path(path)==retired and not removed:
                    removed.append(True);retired.unlink()
                return original(path,*args,**kwargs)
            with patch('backend.test_artifact_budget.os.stat',side_effect=race):
                result=budget.check_budget()
            self.assertEqual(removed,[True])
            self.assertEqual(result['artifact_bytes'],4);self.assertEqual(result['file_count'],1)
        self.assertEqual(self.report(budget)['status'],'PASS')

    def test_enumerated_directory_retired_before_open_counts_zero(self):
        with ArtifactBudget(self.root) as budget:
            retired=budget.path/'retired-go-build';retired.mkdir()
            (budget.path/'retained').write_bytes(b'keep')
            original=os.scandir;removed=[]
            def race(path):
                if Path(path)==retired and not removed:
                    removed.append(True);retired.rmdir()
                return original(path)
            with patch('backend.test_artifact_budget.os.scandir',side_effect=race):
                result=budget.check_budget()
            self.assertEqual(removed,[True])
            self.assertEqual(result['artifact_bytes'],4);self.assertEqual(result['file_count'],1)
        self.assertEqual(self.report(budget)['status'],'PASS')

    def test_enumerated_stat_permission_error_is_not_treated_as_disappearance(self):
        with ArtifactBudget(self.root) as budget:
            denied=budget.path/'denied';denied.write_bytes(b'keep')
            original=os.stat
            def denied_stat(path,*args,**kwargs):
                if Path(path)==denied:raise PermissionError('controlled fixture denial')
                return original(path,*args,**kwargs)
            with patch('backend.test_artifact_budget.os.stat',side_effect=denied_stat):
                with self.assertRaises(PermissionError):budget.check_budget()
        self.assertEqual(self.report(budget)['status'],'FAIL')

    def test_retired_file_does_not_mask_another_live_hardlink(self):
        outside=self.root/'other-task-fixture';outside.write_bytes(b'keep')
        with ArtifactBudget(self.root) as budget:
            retired=budget.path/'retired';retired.write_bytes(b'temporary')
            linked=budget.path/'forbidden';os.link(outside,linked)
            original=os.stat;removed=[]
            def race(path,*args,**kwargs):
                if Path(path)==retired and not removed:
                    removed.append(True);retired.unlink()
                return original(path,*args,**kwargs)
            with patch('backend.test_artifact_budget.os.stat',side_effect=race):
                with self.assertRaisesRegex(ArtifactBudgetError,'ARTIFACT_HARDLINK'):
                    budget.check_budget()
            linked.unlink()
        self.assertEqual(outside.read_bytes(),b'keep')
        self.assertEqual(self.report(budget)['status'],'FAIL')

    def test_owned_directory_disappearance_is_not_accepted_as_empty(self):
        with ArtifactBudget(self.root) as budget:
            original=os.scandir;removed=[]
            def race(path):
                if Path(path)==budget.path and not removed:
                    removed.append(True);budget.path.rmdir()
                return original(path)
            with patch('backend.test_artifact_budget.os.scandir',side_effect=race):
                with self.assertRaises(FileNotFoundError):budget.check_budget()
            # Restore only this test's removed empty root and its captured
            # identity so the fixture itself can be cleaned normally.
            budget.path.mkdir();info=budget.path.stat()
            budget._owned_identity=(info.st_dev,info.st_ino)
        self.assertEqual(self.report(budget)['status'],'FAIL')

    def test_queued_directory_reparse_replacement_is_not_accepted_as_vanished(self):
        outside=self.root/'outside-reparse-fixture';outside.mkdir()
        with ArtifactBudget(self.root) as budget:
            queued=budget.path/'queued';queued.mkdir()
            original=os.scandir;replaced=[]
            def race(path):
                if Path(path)==queued and not replaced:
                    replaced.append(True);queued.rmdir();self.link(queued,outside)
                    raise FileNotFoundError('controlled stale directory enumeration')
                return original(path)
            with patch('backend.test_artifact_budget.os.scandir',side_effect=race):
                with self.assertRaisesRegex(ArtifactBudgetError,'ARTIFACT_REPARSE'):
                    budget.check_budget()
            if queued.is_symlink():queued.unlink()
            else:queued.rmdir()  # Remove only the fixture junction itself.
        self.assertEqual(list(outside.iterdir()),[])
        self.assertEqual(self.report(budget)['status'],'FAIL')

    def test_changed_owner_identity_refuses_cleanup(self):
        budget = ArtifactBudget(self.root)
        with self.assertRaisesRegex(ArtifactBudgetError, "IDENTITY_CHANGED"):
            with budget:
                (budget.path / "owned").write_bytes(b"keep for inspection")
                budget._owned_identity = (-1, -1)
        self.assertTrue(budget.path.exists())
        self.assertIn("CLEANUP_FAILED_OR_UNSAFE", self.report(budget)["failures"])

    def test_quoted_credentials_and_authorization_are_redacted(self):
        with ArtifactBudget(self.root) as budget:
            pass
        report = self.report(budget, failures=[
            "Authorization: Bearer fixture-auth-value",
            "metadata api_key='fixture key with spaces'",
            'metadata "access_token": "fixture quoted token"'])
        serialized = json.dumps(report)
        for secret in ("fixture-auth-value", "fixture key with spaces", "fixture quoted token"):
            self.assertNotIn(secret, serialized)
        with self.assertRaisesRegex(ValueError, "RAW_PAYLOAD"):
            self.report(budget, name="private-key.json",
                        failures=["-----BEGIN PRIVATE KEY----- fixture -----END PRIVATE KEY-----"])
        self.assertFalse((self.root / "private-key.json").exists())

    def test_unknown_check_fields_are_rejected(self):
        with ArtifactBudget(self.root) as budget:
            pass
        unexpected = dict(check(), node_payload="not persisted")
        with self.assertRaisesRegex(ValueError, "CHECK_SCHEMA"):
            self.report(budget, checks=[unexpected])
        self.assertFalse((self.root / "result.json").exists())


    def test_final_exit_detects_cap_without_intermediate_check_and_cleans(self):
        budget = ArtifactBudget(self.root, byte_cap=4)
        with self.assertRaisesRegex(ArtifactBudgetError, "ARTIFACT_BYTE_CAP"):
            with budget:
                (budget.path / "large").write_bytes(b"12345")
        self.assertFalse(budget.path.exists())
        report = self.report(budget)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("ARTIFACT_BYTE_CAP", report["failures"])
        self.assertIn("FINAL_BUDGET_CHECK_FAILED", report["failures"])

    def test_final_exit_records_valid_final_bytes_without_intermediate_check(self):
        with ArtifactBudget(self.root, byte_cap=16) as budget:
            (budget.path / "final").write_bytes(b"12345678")
        report = self.report(budget)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["last_budget_check"]["artifact_bytes"], 8)
        self.assertEqual(report["last_budget_check"]["file_count"], 1)
        self.assertFalse(budget.path.exists())

    def test_original_body_exception_survives_final_cap_error(self):
        budget = ArtifactBudget(self.root, byte_cap=4)
        with self.assertRaisesRegex(ValueError, "original body failure"):
            with budget:
                (budget.path / "large").write_bytes(b"12345")
                raise ValueError("original body failure")
        self.assertFalse(budget.path.exists())
        report = self.report(budget)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("ARTIFACT_BYTE_CAP", report["failures"])
        self.assertIn("BODY_EXCEPTION", report["failures"])

    def test_cli_credential_values_are_redacted_from_recorded_command(self):
        with ArtifactBudget(self.root) as budget:
            pass
        report = budget.write_report(
            self.root / "cli.json", purpose="CLI metadata fixture", source_version="TEMP",
            run_command='python fixture.py --password "fixture cli value" --token fixture-cli-token',
            checks=[check()], recreate="Repeat CLI metadata fixture")
        serialized = json.dumps(report)
        self.assertNotIn("fixture cli value", serialized)
        self.assertNotIn("fixture-cli-token", serialized)
        self.assertIn("[REDACTED]", serialized)


if __name__ == "__main__":
    unittest.main()
