"""Real registry persistence with explicitly mocked, frozen preflight receipts."""
from contextlib import ExitStack
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

PROJECT = next(path for path in Path(__file__).resolve().parents
               if (path / "backend/workbench_registry.py").is_file())
SOURCE = Path(os.environ.get("GG_PACKAGE_BASELINE_SOURCE", PROJECT / "backend/workbench_registry.py"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def registry():
    spec = importlib.util.spec_from_file_location("owned_baseline_registry", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PackageBaselineTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        outer = self.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-package-baseline-case-"))
        self.budget = self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.path = self.budget.path / "state/workbench-registry-v1.json"
        self.module = registry()
        self.context = {"engine": "GPT_TUI", "task": "owned test"}
        manifest = b"owned package manifest\r\n"
        attachment = "Owned attachment \U0001f34d".encode()
        self.receipt = {
            "schema": "gg.workbench.package-preflight.v1", "package_id": "owned-package",
            "source_revision": digest(manifest),
            "reference": {"id": "owned-package", "source_revision": digest(manifest)},
            "name": "Shared name", "format": "SKILL", "task": "owned test", "provider": "GG",
            "supported_engines": ["GPT_TUI", "GROK_TUI"], "management": "LOCAL_EDITABLE",
            "manifest": {"path": "SKILL.md", "source_sha256": digest(manifest), "bytes": len(manifest), "format": "FRONTMATTER"},
            "version": {"declared": "1.2.0", "status": "DECLARED", "loaded": None},
            "origins": [{"kind": "UPSTREAM", "value": "https://example.org/owned", "provenance": "DECLARED"}],
            "requirements": ["local instructions"], "resources": [],
            "content_refs": [
                {"path": "SKILL.md", "status": "PRESENT", "source_sha256": digest(manifest), "bytes": len(manifest)},
                {"path": "knowledge/owned.txt", "status": "PRESENT", "source_sha256": digest(attachment), "bytes": len(attachment)},
            ],
            "omissions": [], "status": "STATIC_REVIEW", "integration": "UNKNOWN",
            "behavior_verified": False, "executed": False, "authority": "NONE",
        }
        from backend import research_workbench
        self.preflight = self.resources.enter_context(patch.object(
            research_workbench, "package_preflight", create=True, side_effect=self.review))

    def tearDown(self):
        self.budget.check_budget()

    def review(self, reference, context=None):
        if reference != self.receipt["reference"]:
            raise ValueError("PACKAGE_SOURCE_CHANGED")
        self.assertEqual(context, self.context)
        return copy.deepcopy(self.receipt)

    def snapshot(self):
        return self.module.package_baseline_snapshot(self.receipt["reference"], self.context, self.path)

    def compare(self, identity):
        return self.module.package_baseline_compare(identity, self.receipt["reference"], self.context, self.path)

    def test_legacy_baseline_identity_is_preserved_and_new_owner_change_is_compared(self):
        saved = self.snapshot()
        before = self.path.read_bytes()
        self.assertNotIn('publisher', saved['baseline']['declaration'])
        self.assertEqual(self.module.package_baselines(self.path)['baselines'][0]['id'], saved['baseline_id'])
        self.assertEqual(self.path.read_bytes(), before)
        self.receipt.update(publisher='Declared publisher', maintainer='Team',
                            version_requirements=['Python >=3.11'])
        result = self.compare(saved['baseline_id'])
        self.assertIn('publisher', result['metadata_changes'])
        self.assertIn('version_requirements', result['metadata_changes'])
        self.assertEqual(self.path.read_bytes(), before)
        new = self.snapshot()
        self.assertEqual(new['baseline']['declaration']['publisher'], 'Declared publisher')
        self.receipt.pop('publisher')
        self.assertIn('publisher', self.compare(new['baseline_id'])['metadata_changes'])

    def test_snapshot_persist_reopen_and_listing_never_writes(self):
        self.assertEqual(self.module.package_baselines(self.path)["baselines"], [])
        self.assertFalse(self.path.parent.exists(), "Listing created private state")
        saved = self.snapshot()
        self.assertEqual(saved["baseline"]["coverage"], "COMPLETE_STATIC")
        self.preflight.assert_called_once_with(self.receipt["reference"], context=self.context)
        raw = self.path.read_bytes()
        reopened = registry()
        with patch.object(reopened, "save_state", side_effect=AssertionError("LISTING_WRITE")), \
             patch.object(reopened, "_registry_lock", side_effect=AssertionError("LISTING_LOCK")):
            records = reopened.package_baselines(self.path)["baselines"]
        self.assertEqual(records[0]["id"], saved["baseline_id"])
        self.assertEqual(records[0]["content_refs"], saved["baseline"]["content_refs"])
        self.assertEqual(self.path.read_bytes(), raw)
        saved["baseline"]["content_refs"][0]["bytes"] = 999
        self.assertNotEqual(reopened.package_baselines(self.path)["baselines"][0]["content_refs"][0]["bytes"], 999)

    def test_reset_and_contribution_toggles_preserve_baselines_without_activation(self):
        saved = self.snapshot()
        before = saved["baseline"]
        self.module.set_enabled("gg.surface.web", False, self.path)
        reset = self.module.reset_state(self.path)
        self.assertTrue(reset["enabled"]["gg.surface.web"])
        self.assertEqual(reset["packages"]["baselines"][saved["baseline_id"]], before)
        raw = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unknown workbench contribution"):
            self.module.set_enabled(saved["baseline_id"], True, self.path)
        self.assertEqual(self.path.read_bytes(), raw)
        state = self.module.load_state(self.path)
        state["enabled"][saved["baseline_id"]] = True
        state["packages"]["enabled"] = {saved["baseline_id"]: True}
        bad = copy.deepcopy(before); bad["loaded"] = True
        state["packages"]["baselines"]["e" * 64] = bad
        normalized = self.module.normalize_state(state)
        self.assertEqual(normalized["packages"]["baselines"], {saved["baseline_id"]: before})
        self.assertNotIn(saved["baseline_id"], normalized["enabled"])
        self.assertEqual(len(self.module.rows(normalized)), len(self.module.BUILTIN_EXTENSIONS))
        self.assertNotIn("loaded", json.dumps(normalized["packages"]))

    def test_actual_attachment_hash_changes_with_same_catalog_revision_are_compared(self):
        saved = self.snapshot(); raw = self.path.read_bytes()
        self.receipt["content_refs"][1].update(source_sha256=digest(b"changed attachment"), bytes=18)
        with patch.object(self.module, "save_state", side_effect=AssertionError("COMPARE_WRITE")):
            result = self.compare(saved["baseline_id"])
        self.assertEqual(result["status"], "CHANGED")
        self.assertEqual(result["metadata_changes"], [])
        self.assertEqual(result["file_differences"][0]["comparison"], "BYTE_CHANGED")
        self.assertFalse(result["reference_changed"])
        self.assertEqual(self.path.read_bytes(), raw)

    def test_moved_incoming_package_requires_explicit_baseline_not_name_matching(self):
        first = self.snapshot(); first_receipt = copy.deepcopy(self.receipt)
        self.receipt["task"] = "different task"; second = self.snapshot()
        self.receipt = first_receipt
        self.receipt["reference"] = {"id": "owned-moved-package", "source_revision": digest(b"relocated source")}
        self.receipt.update(package_id="owned-moved-package", source_revision=self.receipt["reference"]["source_revision"])
        raw = self.path.read_bytes()
        comparison = self.compare(first["baseline_id"])
        self.assertEqual(comparison["status"], "UNCHANGED")
        self.assertTrue(comparison["reference_changed"])
        self.assertIn("task", self.compare(second["baseline_id"])["metadata_changes"])
        calls = self.preflight.call_count
        with self.assertRaisesRegex(ValueError, "PACKAGE_BASELINE_NOT_FOUND"):
            self.compare("0" * 64)
        self.assertEqual(self.preflight.call_count, calls)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_declared_origin_version_engine_format_changes_are_reported(self):
        saved = self.snapshot(); raw = self.path.read_bytes()
        self.receipt.update(format="CODEX_PLUGIN", task="incoming task", provider="Different provider",
                            supported_engines=["FLOW"], integration="POLICY_BLOCKED")
        self.receipt["version"]["declared"] = "2.0.0"
        self.receipt["origins"] = [{"kind": "UPSTREAM", "value": "https://example.org/incoming", "provenance": "DECLARED"}]
        result = self.compare(saved["baseline_id"])
        self.assertEqual(result["status"], "CHANGED")
        self.assertTrue({"format", "task", "provider", "supported_engines", "version", "origins"}
                        <= set(result["metadata_changes"]))
        self.assertFalse(result["runtime_verified"])
        self.assertEqual(self.path.read_bytes(), raw)

    def test_missing_unread_and_omitted_resources_stay_partial(self):
        for status, code in [("MISSING", "RESOURCE_MISSING"), ("UNKNOWN", "DIRECTORY_CONTENT_UNINSPECTED"),
                             ("BLOCKED", "RESOURCE_BLOCKED")]:
            with self.subTest(status=status):
                self.receipt["content_refs"][1].update(status=status, source_sha256=None, bytes=None)
                self.receipt["omissions"] = [{"path": "knowledge/owned.txt", "code": code}]
                self.receipt["status"] = "INCOMPLETE"
                saved = self.snapshot()
                self.assertEqual(saved["baseline"]["coverage"], "PARTIAL")
                comparison = self.compare(saved["baseline_id"])
                self.assertEqual(comparison["status"], "INCOMPLETE")
                self.assertFalse(comparison["observed_changes"])
                self.assertEqual(comparison["omissions"]["incoming"], self.receipt["omissions"])

    def test_policy_block_and_unsafe_declared_paths_stay_inert_partial_evidence(self):
        self.receipt["integration"] = "POLICY_BLOCKED"
        self.receipt["content_refs"].append({"path": "../outside.txt", "status": "BLOCKED",
                                             "source_sha256": None, "bytes": None})
        self.receipt["resources"] = [{"path": "../outside.txt", "status": "BLOCKED"}]
        self.receipt["omissions"] = [{"path": "../outside.txt", "code": "RESOURCE_BLOCKED"}]
        self.receipt["status"] = "INCOMPLETE"
        saved = self.snapshot()
        self.assertEqual(saved["baseline"]["coverage"], "PARTIAL")
        self.assertIn("../outside.txt", {item["path"] for item in saved["baseline"]["content_refs"]})
        self.assertEqual(self.compare(saved["baseline_id"])["status"], "INCOMPLETE")
        self.assertFalse(saved["runtime_verified"])

    def test_resource_coverage_cannot_silently_drop_a_declared_attachment(self):
        self.snapshot(); raw = self.path.read_bytes()
        self.receipt["resources"] = [{"path": "undeclared-read.txt", "status": "PRESENT"}]
        with self.assertRaisesRegex(ValueError, "PACKAGE_BASELINE_REVIEW_INCOMPLETE"):
            self.snapshot()
        self.assertEqual(self.path.read_bytes(), raw)

    def test_review_status_change_does_not_claim_different_bytes(self):
        self.receipt["content_refs"][1]["status"] = "CHANGED"
        self.receipt["status"] = "INCOMPLETE"
        saved = self.snapshot()
        self.receipt["content_refs"][1]["status"] = "PRESENT"
        self.receipt["status"] = "STATIC_REVIEW"
        result = self.compare(saved["baseline_id"])
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["file_differences"][0]["comparison"], "REVIEW_STATUS_CHANGED")

    def test_manifest_read_and_fresh_reference_are_required_before_writes(self):
        self.snapshot(); raw = self.path.read_bytes(); original = copy.deepcopy(self.receipt)
        for edit in [lambda r: r["content_refs"].pop(0),
                     lambda r: r["content_refs"][0].update(source_sha256="1" * 64),
                     lambda r: r.update(manifest=None),
                     lambda r: r["reference"].update(source_revision="2" * 64)]:
            self.receipt = copy.deepcopy(original); edit(self.receipt)
            with self.assertRaises(ValueError):
                self.module.package_baseline_snapshot(original["reference"], self.context, self.path)
            self.assertEqual(self.path.read_bytes(), raw)
        self.receipt = original
        self.preflight.side_effect = ValueError("PACKAGE_SOURCE_CHANGED")
        with self.assertRaisesRegex(ValueError, "PACKAGE_SOURCE_CHANGED"):
            self.snapshot()
        self.assertEqual(self.path.read_bytes(), raw)

    def test_authority_fields_and_malformed_or_overbudget_receipts_cannot_publish(self):
        self.snapshot(); raw = self.path.read_bytes(); original = copy.deepcopy(self.receipt)
        bad_values = [lambda r: r.update(executed=True), lambda r: r.update(integration="READY"),
            lambda r: r.update(authority="GRANTED"),
            lambda r: r["content_refs"][1].update(path="../escape"),
            lambda r: r["content_refs"][1].update(bytes=True),
            lambda r: r.update(content_refs=r["content_refs"] * 65),
            lambda r: r.update(omissions=[{"path": "", "code": "SKIPPED"}] * 33),
            lambda r: r.update(origins=[{"kind": "SOURCE", "value": "x" * 2048, "provenance": "DECLARED"}] * 16)]
        for edit in bad_values:
            self.receipt = copy.deepcopy(original); edit(self.receipt)
            with self.subTest(receipt_case=bad_values.index(edit)), self.assertRaises(ValueError):
                self.snapshot()
            self.assertEqual(self.path.read_bytes(), raw)

    def test_record_and_total_capacity_reject_before_publication(self):
        self.snapshot(); records = {}
        for i in range(32):
            self.receipt["task"] = "owned task " + str(i)
            record = self.module._baseline_review_record(self.receipt["reference"], self.context)
            records[self.module._baseline_id(record)] = record
        state = self.module.default_state(); state["packages"] = {"baselines": records}
        self.module.save_state(state, self.path); raw = self.path.read_bytes()
        self.receipt["task"] = "owned task 33"
        with self.assertRaisesRegex(ValueError, "PACKAGE_BASELINE_BUDGET"):
            self.snapshot()
        self.assertEqual(self.path.read_bytes(), raw)
        # Individually valid records can still exceed the whole metadata budget.
        for record in records.values():
            record["declaration"]["origins"] = [
                {"kind": "SOURCE", "value": str(i) + "x" * 1500, "provenance": "DECLARED"} for i in range(6)]
        oversized = {self.module._baseline_id(record): record for record in records.values()}
        state["packages"]["baselines"] = oversized
        with self.assertRaisesRegex(ValueError, "PACKAGE_BASELINE_BUDGET"):
            self.module.save_state(state, self.path)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_replace_failure_preserves_previous_file_and_retry_persists(self):
        self.snapshot(); raw = self.path.read_bytes()
        self.receipt["task"] = "owned retry"
        with patch.object(self.module.os, "replace", side_effect=OSError("owned replacement failure")):
            with self.assertRaisesRegex(OSError, "owned replacement failure"):
                self.snapshot()
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(list(self.path.parent.glob(".workbench-registry-*.tmp")), [])
        saved = self.snapshot()
        self.assertIn(saved["baseline_id"], registry().load_state(self.path)["packages"]["baselines"])


    def test_read_failure_blocks_all_mutation_and_retry_keeps_previous_baselines(self):
        saved=self.snapshot();original=self.path.read_bytes();original_open=Path.open
        def unreadable(path,*args,**kwargs):
            mode=args[0] if args else kwargs.get('mode','r')
            if path==self.path and mode in {'r','rb'}:
                raise PermissionError('owned transient registry read failure')
            return original_open(path,*args,**kwargs)
        mutations=[self.snapshot,lambda:self.module.reset_state(self.path),
            lambda:self.module.set_enabled('gg.surface.web',False,self.path),
            lambda:self.module.reset_profile('theme','profile',self.path),
            lambda:self.module.copy_profile('theme','source','target',self.path),
            lambda:self.module.copy_theme('source','target',self.path)]
        for mutation in mutations:
            with self.subTest(mutation=mutations.index(mutation)),patch.object(Path,'open',unreadable):
                with self.assertRaisesRegex(ValueError,'REGISTRY_STATE_UNREADABLE'):
                    mutation()
            self.assertEqual(self.path.read_bytes(),original)
        self.receipt['task']='owned retry after read failure';retry=self.snapshot()
        self.assertIn(saved['baseline_id'],self.module.load_state(self.path)['packages']['baselines'])
        self.assertIn(retry['baseline_id'],self.module.load_state(self.path)['packages']['baselines'])
    def test_malformed_json_unicode_and_disappearing_read_never_initialize_existing_file(self):
        self.snapshot();valid=self.path.read_bytes()
        for invalid in (b'{invalid JSON',b'\xff\xfe',b'[]'):
            self.path.write_bytes(invalid)
            for mutation in (self.snapshot,lambda:self.module.reset_state(self.path)):
                with self.assertRaisesRegex(ValueError,'REGISTRY_STATE_UNREADABLE'):
                    mutation()
                self.assertEqual(self.path.read_bytes(),invalid)
            state=self.module.load_state(self.path)
            self.assertEqual(len(self.module.rows(state)),len(self.module.BUILTIN_EXTENSIONS))
            self.assertTrue(state['packages'].get('omissions'))
        self.path.write_bytes(valid);original_open=Path.open
        def transient_missing(path,*args,**kwargs):
            mode=args[0] if args else kwargs.get('mode','r')
            if path==self.path and mode in {'r','rb'}:raise FileNotFoundError('owned read race')
            return original_open(path,*args,**kwargs)
        with patch.object(Path,'open',transient_missing),self.assertRaisesRegex(ValueError,'REGISTRY_STATE_UNREADABLE'):
            self.snapshot()
        self.assertEqual(self.path.read_bytes(),valid)
    def test_oversized_package_metadata_keeps_builtin_reading_and_blocks_mutation(self):
        saved=self.snapshot();raw=json.loads(self.path.read_bytes())
        raw['enabled']['gg.surface.web']=False
        record=saved['baseline'];raw['packages']['baselines']={str(i).zfill(64):record for i in range(33)}
        self.path.write_text(json.dumps(raw),encoding='utf-8');before=self.path.read_bytes()
        total={}
        for i in range(32):
            item=copy.deepcopy(record);item['declaration']['task']='large record '+str(i)
            item['declaration']['origins']=[{'kind':'SOURCE','value':str(j)+'x'*1500,'provenance':'DECLARED'} for j in range(6)]
            total[self.module._baseline_id(item)]=item
        excessive_total=copy.deepcopy(raw);excessive_total['packages']['baselines']=total
        for payload in (raw,excessive_total):
            self.path.write_text(json.dumps(payload),encoding='utf-8');before=self.path.read_bytes()
            state=self.module.load_state(self.path)
            self.assertFalse(state['enabled']['gg.surface.web'])
            self.assertEqual(len(self.module.rows(state)),len(self.module.BUILTIN_EXTENSIONS))
            self.assertTrue(state['packages'].get('omissions'))
            listed=self.module.package_baselines(self.path)
            self.assertTrue(listed.get('omissions'))
            for mutation in (self.snapshot,lambda:self.module.reset_state(self.path)):
                with self.assertRaisesRegex(ValueError,'REGISTRY_STATE_UNREADABLE'):mutation()
                self.assertEqual(self.path.read_bytes(),before)
    def test_normalize_handles_malformed_nested_metadata_and_large_file_without_writes(self):
        malformed=[{'baselines':[]},{'baselines':{'a'*64:{'schema':[]}}},
                   {'baselines':{'a'*64:{'schema':self.module._PACKAGE_BASELINE_SCHEMA,'reference':[]}}}]
        invalid_record=self.module._baseline_review_record(self.receipt['reference'],self.context)
        invalid_record['declaration']['format']=[]
        malformed.append({'baselines':{'a'*64:invalid_record}})
        for packages in malformed:
            with self.subTest(packages=packages):
                state=self.module.normalize_state({'enabled':{'gg.surface.web':False},'packages':packages})
                self.assertFalse(state['enabled']['gg.surface.web'])
                self.assertTrue(state['packages'].get('omissions'))
                self.assertEqual(len(self.module.rows(state)),len(self.module.BUILTIN_EXTENSIONS))
        self.path.parent.mkdir(parents=True,exist_ok=True)
        invalid=b'x'*(1024*1024+1);self.path.write_bytes(invalid)
        state=self.module.load_state(self.path)
        self.assertTrue(state['packages'].get('omissions'))
        with self.assertRaisesRegex(ValueError,'REGISTRY_STATE_UNREADABLE'):self.snapshot()
        self.assertEqual(self.path.read_bytes(),invalid)


if __name__ == "__main__":
    unittest.main()
