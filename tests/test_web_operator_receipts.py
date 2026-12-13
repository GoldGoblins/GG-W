"""Follow one durable WEB receipt without repeating its effect."""
from __future__ import annotations

import ast
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import web_operator as op
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


class WebOperatorReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gg-web-receipts-")
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(lambda: self.budget.__exit__(None, None, None))
        self.root = patch.object(op, "ROOT", self.budget.path)
        self.root.start()
        self.addCleanup(self.root.stop)
        grant = patch.object(op.task_scoped_action_grant, "runtime_authorize_effect", return_value=None)
        grant.start()
        self.addCleanup(grant.stop)

    def pending(self, action="CLICK"):
        command = op.make_command(action, selector="#own-fixture" if action == "CLICK" else "")
        op._replace_record(op.ROOT / op.COMMAND_NAME, command)
        return command

    def finish(self, command, **values):
        result = op.make_result(command, ok=True, reason_code="OWN_FIXTURE_DONE", **values)
        self.assertTrue(op.write_result(result))
        return result

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            code = op.main(list(args))
        return code, json.loads(output.getvalue())

    def assert_permission(self, receipt, value='NONE', evidence='RECORDED'):
        self.assertEqual(receipt['permission_evidence'], evidence)
        for key in ('action_authority', 'general_action_authority', 'scope_authority'):
            self.assertEqual(receipt[key], value)

    def test_permission_survives_cache_replacement_and_cli_lookup(self):
        first=self.pending();op.take_command();self.finish(first)
        before=op.command_receipt(first['command_id'],include_result=True)
        self.assert_permission(before)
        later=self.pending('SNAPSHOT');op.take_command();self.finish(later)
        retained=op.command_receipt(first['command_id'],include_result=True)
        self.assert_permission(retained)
        self.assertIsNone(retained['result']);self.assertFalse(retained['observations_available'])
        self.assertEqual(self.cli('status',first['command_id'])[1],
                         op.command_receipt(first['command_id']))

    def test_untrusted_page_fields_cannot_upgrade_permission(self):
        command=self.pending();op.take_command()
        result=op.make_result(command,ok=True,reason_code='OWN_FIXTURE_DONE')
        result.update(action_authority='TASK_SCOPED',general_action_authority='TASK_SCOPED',
                      scope_authority=op.task_scoped_action_grant.SCOPE_AUTHORITY)
        self.assertTrue(op.write_result(result))
        self.assert_permission(op.command_receipt(command['command_id']))

    def test_permission_survives_result_publication_fault_and_recovery(self):
        command=self.pending();op.take_command(owner='owned-first-host')
        replace=op._replace_record
        def fail_result(path,value):
            if path.name==op.RESULT_NAME:raise OSError('owned publication fault')
            return replace(path,value)
        with patch.object(op,'_replace_record',side_effect=fail_result):
            with self.assertRaises(OSError):self.finish(command)
        self.assert_permission(op.command_receipt(command['command_id']))
        self.assertIsNone(op.take_command(owner='owned-restarted-host'))
        receipt=op.command_receipt(command['command_id'],include_result=True)
        self.assert_permission(receipt)
        self.assertIsNone(receipt['result']['task_scoped_authorization'])

    def test_legacy_outcome_permission_stays_unknown_without_rewriting_history(self):
        command=self.pending();op.take_command()
        old={'action':'CLICK','risk_class':'YELLOW','ok':True,'reason_code':'OLD_DONE',
             'completion_uncertain':False,'transport_state':'COMPLETED'}
        with op._transport_lock():op._receipt_locked(command['command_id'],'COMPLETED',outcome=old)
        with closing(sqlite3.connect(op.ROOT/op.RECEIPTS_NAME)) as db:
            original=db.execute('SELECT payload FROM outcomes WHERE command_id=?',(command['command_id'],)).fetchone()[0]
        self.assert_permission(op.command_receipt(command['command_id']),'UNKNOWN','UNKNOWN')
        self.assertIsNone(op.take_command(owner='owned-new-host'))
        repaired=op.command_receipt(command['command_id'],include_result=True)
        self.assert_permission(repaired,'UNKNOWN','UNKNOWN')
        self.assert_permission(repaired['result'],'UNKNOWN','UNKNOWN')
        with closing(sqlite3.connect(op.ROOT/op.RECEIPTS_NAME)) as db:
            after=db.execute('SELECT payload FROM outcomes WHERE command_id=?',(command['command_id'],)).fetchone()[0]
        self.assertEqual(original,after)

    def test_tampered_cache_permission_does_not_override_durable_outcome(self):
        command=self.pending();op.take_command();self.finish(command)
        cache=op._read_record(op.ROOT/op.RESULT_NAME)
        cache.update(action_authority='TASK_SCOPED',general_action_authority='TASK_SCOPED',
                     scope_authority=op.task_scoped_action_grant.SCOPE_AUTHORITY)
        op._replace_record(op.ROOT/op.RESULT_NAME,cache)
        receipt=op.command_receipt(command['command_id'],include_result=True)
        self.assert_permission(receipt);self.assertIsNone(receipt['result'])
        self.assertFalse(receipt['observations_available'])

    def test_only_known_public_tuples_are_retained_without_grant_payload(self):
        # These are inert public metadata dictionaries, not authorization grants.
        scoped=dict(action_authority='TASK_SCOPED',general_action_authority='TASK_SCOPED',
                    scope_authority=op.task_scoped_action_grant.SCOPE_AUTHORITY)
        known=op._permission_facts(scoped)
        self.assertEqual(known,{**scoped,'permission_evidence':'RECORDED'})
        for invalid in ({},{**scoped,'scope_authority':'ARBITRARY'},
                        {**scoped,'action_authority':[]},{**scoped,'permission_evidence':'UNKNOWN'}):
            self.assert_permission(op._permission_facts(invalid),'UNKNOWN','UNKNOWN')
        self.assertEqual(set(known),{'action_authority','general_action_authority','scope_authority','permission_evidence'})

    def test_pending_and_missing_receipts_have_explicit_permission_evidence(self):
        command=self.pending()
        self.assert_permission(op.command_receipt(command['command_id']))
        op.take_command();self.assert_permission(op.command_receipt(command['command_id']))
        self.assert_permission(op.command_receipt('webop-owned-missing'),'UNKNOWN','UNKNOWN')

    def test_pending_and_active_public_fields_cannot_forge_permission_evidence(self):
        command=self.pending()
        claimed=dict(action_authority='TASK_SCOPED',general_action_authority='TASK_SCOPED',
                     scope_authority=op.task_scoped_action_grant.SCOPE_AUTHORITY)
        raw=op._read_record(op.ROOT/op.COMMAND_NAME)
        op._replace_record(op.ROOT/op.COMMAND_NAME,{**raw,**claimed})
        queued=op.command_receipt(command['command_id'])
        self.assertEqual(queued['state'],'QUEUED');self.assert_permission(queued)
        op.take_command()
        raw=op._read_record(op.ROOT/op.ACTIVE_NAME)
        op._replace_record(op.ROOT/op.ACTIVE_NAME,{**raw,**claimed})
        active=op.command_receipt(command['command_id'])
        self.assertEqual(active['state'],'RECEIVED');self.assert_permission(active)

    def test_archive_contains_no_selector_text_or_authorization_payload(self):
        command=self.pending();op.take_command();self.finish(command,text='owned page observation')
        with closing(sqlite3.connect(op.ROOT/op.RECEIPTS_NAME)) as db:
            raw=db.execute('SELECT payload FROM outcomes WHERE command_id=?',(command['command_id'],)).fetchone()[0]
        facts=json.loads(raw);self.assert_permission(facts)
        self.assertNotIn('authorization',raw)
        self.assertNotIn('owned page observation',raw);self.assertNotIn('#own-fixture',raw)

    def test_same_receipt_moves_from_queued_to_received_to_completed(self):
        command = self.pending()
        queued = op.command_receipt(command["command_id"])
        self.assertEqual(queued["state"], "QUEUED")
        self.assertFalse(queued["terminal"])
        self.assertFalse(queued["completion_uncertain"])
        op.take_command()
        self.assertEqual(op.command_receipt(command["command_id"])["state"], "RECEIVED")
        self.finish(command)
        done = op.command_receipt(command["command_id"], include_result=True)
        self.assertEqual(done["command_id"], queued["command_id"])
        self.assertEqual(done["state"], "COMPLETED")
        self.assertTrue(done["ok"] and done["terminal"])
        self.assertFalse(done["automatic_replay"])
        self.assertIsNone(done["result"]["task_scoped_authorization"])

    def test_cli_timeout_returns_the_same_receipt_and_read_commands_never_submit(self):
        code, timeout = self.cli("--timeout", ".03", "snapshot")
        self.assertEqual(code, 2)
        self.assertEqual(timeout["reason_code"], "OPERATOR_TIMEOUT")
        self.assertEqual(timeout["transport_state"], "EXPIRED")
        self.assertFalse(timeout["completion_uncertain"])
        with patch.object(op, "make_command", side_effect=AssertionError("lookup submitted an effect")):
            code, status = self.cli("status", timeout["command_id"])
            self.assertEqual(code, 0)
            self.assertEqual(status["command_id"], timeout["command_id"])
            code, result = self.cli("result")
            self.assertEqual(code, 2)
            self.assertEqual(result["command_id"], timeout["command_id"])

    def test_lost_claimed_reply_stays_uncertain_after_later_jobs_without_replay(self):
        first = self.pending()
        op.take_command()
        active = op._read_record(op.ROOT / op.ACTIVE_NAME)
        op._replace_record(op.ROOT / op.ACTIVE_NAME, {**active, "expires_at": time.time() - 1})
        expired = op.command_receipt(first["command_id"])
        self.assertEqual(expired["state"], "UNCERTAIN")
        self.assertTrue(expired["completion_uncertain"] and expired["page_observation_required"])
        next_command = self.pending("SNAPSHOT")
        op.take_command()
        self.assertFalse(op.write_result(op.make_result(first, ok=True, reason_code="LATE_REPLY")))
        self.assertEqual(op._read_record(op.ROOT / op.ACTIVE_NAME)["command_id"], next_command["command_id"])
        self.finish(next_command)
        retained = op.command_receipt(first["command_id"], include_result=True)
        self.assertEqual(retained["state"], "UNCERTAIN")
        self.assertIsNone(retained["result"])
        self.assertFalse(retained["observations_available"])
        with self.assertRaisesRegex(op.WebOperatorError, "COMMAND_ALREADY_FINISHED"):
            op.submit(first, timeout=.03)

    def test_timeout_keeps_identity_when_receipt_storage_temporarily_fails(self):
        read = op._receipt_locked
        def unavailable_after_queue(*args, **kwargs):
            if (op.ROOT / op.COMMAND_NAME).exists():
                raise op.WebOperatorError("RECEIPT_STORAGE_UNAVAILABLE")
            return read(*args, **kwargs)
        with patch.object(op, "_receipt_locked", side_effect=unavailable_after_queue):
            code, receipt = self.cli("--timeout", ".03", "snapshot")
        self.assertEqual(code, 2)
        self.assertEqual(receipt["state"], "UNKNOWN")
        self.assertTrue(receipt["completion_uncertain"])
        self.assertTrue(receipt["command_id"].startswith("webop-"))
        self.assertEqual(op.command_receipt(receipt["command_id"])["reason_code"], "OPERATOR_TIMEOUT")

    def test_document_rejection_before_effect_keeps_known_no_completion_separate(self):
        command = self.pending()
        op.take_command()
        self.assertTrue(op.write_result(op.make_result(command, ok=False, reason_code="DOCUMENT_CHANGED")))
        later = self.pending("SNAPSHOT")
        op.take_command()
        self.finish(later)
        receipt = op.command_receipt(command["command_id"])
        self.assertEqual(receipt["state"], "COMPLETED")
        self.assertEqual(receipt["reason_code"], "DOCUMENT_CHANGED")
        self.assertFalse(receipt["ok"] or receipt["completion_uncertain"])
        self.assertTrue(receipt["page_observation_required"])

    def test_reported_uncertainty_cannot_become_success(self):
        command = self.pending()
        op.take_command()
        self.assertTrue(op.write_result(op.make_result(command, ok=True, reason_code="LOST_REPLY", completion_uncertain=True)))
        receipt = op.command_receipt(command["command_id"])
        self.assertEqual(receipt["state"], "UNCERTAIN")
        self.assertFalse(receipt["ok"])
        self.assertEqual(self.cli("result", command["command_id"])[0], 2)

    def test_terminal_database_outcome_overrides_stale_same_id_success_and_cleanup(self):
        command = self.pending()
        op.take_command(owner="own-first-host")
        active = op._read_record(op.ROOT / op.ACTIVE_NAME)
        self.assertTrue(op.write_result(op.make_result(command, ok=False,
            reason_code="SCRIPT_TIMEOUT", completion_uncertain=True)))
        stale = {**op.make_result(command, ok=True, reason_code="STALE_SUCCESS", text="stale observation"),
                 "transport_state": "COMPLETED"}
        op._replace_record(op.ROOT / op.RESULT_NAME, stale)
        receipt = op.command_receipt(command["command_id"], include_result=True)
        self.assertEqual(receipt["state"], "UNCERTAIN")
        self.assertEqual(receipt["reason_code"], "SCRIPT_TIMEOUT")
        self.assertFalse(receipt["ok"] or receipt["observations_available"])
        self.assertIsNone(receipt["result"])
        self.assertEqual(self.cli("result", command["command_id"])[0], 2)
        # Simulate a crash before clearing the claim. Same-ID data is repaired
        # from the committed database outcome, without dispatching it again.
        op._replace_record(op.ROOT / op.ACTIVE_NAME, active)
        self.assertIsNone(op.take_command(owner="own-restarted-host"))
        repaired = op._read_record(op.ROOT / op.RESULT_NAME)
        self.assertFalse(repaired["ok"])
        self.assertTrue(repaired["completion_uncertain"])
        self.assertEqual(repaired["reason_code"], "SCRIPT_TIMEOUT")
        self.assertEqual(repaired["text"], "")

    def test_submit_returns_authoritative_receipt_instead_of_same_id_result_file(self):
        command = op.make_command("CLICK", selector="#own-fixture")
        deliveries = []
        def finish_while_client_waits(_seconds):
            self.assertFalse(deliveries)
            claimed = op.take_command()
            self.assertIsNotNone(claimed)
            deliveries.append(claimed["command_id"])
            self.assertTrue(op.write_result(op.make_result(claimed, ok=False,
                reason_code="SCRIPT_TIMEOUT", completion_uncertain=True)))
            op._replace_record(op.ROOT / op.RESULT_NAME, {
                **op.make_result(claimed, ok=True, reason_code="STALE_SUCCESS"),
                "transport_state": "COMPLETED"})
        with patch.object(op.time, "sleep", side_effect=finish_while_client_waits):
            result = op.submit(command, timeout=1)
        self.assertEqual(deliveries, [command["command_id"]])
        self.assertEqual(result["command_id"], command["command_id"])
        self.assertFalse(result["ok"])
        self.assertTrue(result["completion_uncertain"])
        self.assertEqual(result["reason_code"], "SCRIPT_TIMEOUT")

    def test_only_explicit_boolean_false_can_report_a_definite_completion(self):
        missing = object()
        for flag in (missing, "false", "true", None, 0, 1, [], {}, True, False):
            with self.subTest(flag="missing" if flag is missing else repr(flag)):
                command = self.pending()
                op.take_command()
                report = op.make_result(command, ok=True, reason_code="OWN_FIXTURE_DONE")
                if flag is missing:
                    del report["completion_uncertain"]
                else:
                    report["completion_uncertain"] = flag
                self.assertTrue(op.write_result(report))
                receipt = op.command_receipt(command["command_id"], include_result=True)
                uncertain = flag is not False
                self.assertEqual(receipt["completion_uncertain"], uncertain)
                self.assertEqual(receipt["ok"], not uncertain)
                self.assertEqual(receipt["state"], "UNCERTAIN" if uncertain else "COMPLETED")
                self.assertIs(type(receipt["result"]["completion_uncertain"]), bool)
                if flag is not missing:
                    built = op.make_result(command, ok=True, reason_code="OWN_FIXTURE_DONE", completion_uncertain=flag)
                    self.assertEqual(built["completion_uncertain"], uncertain)
                    self.assertEqual(built["ok"], not uncertain)

    def test_committed_outcome_survives_result_publication_crash_and_host_restart(self):
        command = self.pending()
        op.take_command(owner="own-first-host")
        replace = op._replace_record
        def fail_result(path, value):
            if path.name == op.RESULT_NAME:
                raise OSError("own publication interruption")
            return replace(path, value)
        with patch.object(op, "_replace_record", side_effect=fail_result):
            with self.assertRaises(OSError):
                op.write_result(op.make_result(command, ok=True, reason_code="OWN_FIXTURE_DONE"))
        committed = op.command_receipt(command["command_id"])
        self.assertTrue(committed["ok"])
        self.assertEqual(committed["state"], "COMPLETED")
        self.assertIsNone(op.take_command(owner="own-restarted-host"))
        receipt = op.command_receipt(command["command_id"])
        self.assertEqual(receipt["state"], "COMPLETED")
        self.assertTrue(receipt["ok"])
        self.assertFalse(receipt["observations_available"])

    def test_original_two_column_tombstones_stay_compatible_and_unknown_is_conservative(self):
        with closing(sqlite3.connect(op.ROOT / op.RECEIPTS_NAME)) as db:
            db.execute("CREATE TABLE consumed(command_id TEXT PRIMARY KEY,state TEXT NOT NULL)")
            db.execute("INSERT INTO consumed VALUES(?,?)", ("webop-own-legacy", "COMPLETED"))
            db.commit()
        legacy = op.command_receipt("webop-own-legacy")
        self.assertEqual(legacy["state"], "UNCERTAIN")
        with closing(sqlite3.connect(op.ROOT / op.RECEIPTS_NAME)) as db:
            db.execute("INSERT INTO consumed VALUES(?,?)", ("webop-own-old-client", "CLAIMED"))
            db.commit()
        self.assertTrue(op.command_receipt("webop-own-old-client")["completion_uncertain"])
        self.assertEqual(op.command_receipt("webop-own-unknown")["state"], "UNKNOWN")

    def test_fact_archive_excludes_page_text_and_command_payload(self):
        command = self.pending()
        op.take_command()
        self.finish(command, text="public synthetic page observation")
        with closing(sqlite3.connect(op.ROOT / op.RECEIPTS_NAME)) as db:
            payload = db.execute("SELECT payload FROM outcomes").fetchone()[0]
        self.assertNotIn("public synthetic page observation", payload)
        self.assertNotIn("#own-fixture", payload)
        self.assertNotIn("authorization", payload)

    def test_gui_report_and_lookup_return_the_cli_receipt_for_the_same_command(self):
        tree = ast.parse((PROJECT / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
        host_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ChatSurfaceHost")
        methods = [node for node in host_class.body if isinstance(node, ast.FunctionDef)
                   and node.name in {"webOperatorReport", "webOperatorReceipt"}]
        for node in methods:
            node.decorator_list = []
        namespace = {"json": json}
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(PROJECT / "backend/chat_surface_host.py"), "exec"), namespace)
        host = SimpleNamespace(_reload_web_operator=lambda: op)
        command = self.pending()
        op.take_command()
        report = json.loads(namespace["webOperatorReport"](host, json.dumps(op.make_result(command,
            ok=False, reason_code="SCRIPT_TIMEOUT", completion_uncertain=True))))
        lookup = json.loads(namespace["webOperatorReceipt"](host, command["command_id"]))
        self.assertEqual(report, lookup)
        self.assertEqual(report, self.cli("status", command["command_id"])[1])
        self.assertEqual(report["state"], "UNCERTAIN")

    def reload_dispatch_engine(self):
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtQml import QJSEngine
        from tests.test_command_palette import main_function
        type(self)._reload_test_app = QCoreApplication.instance() or QCoreApplication([])
        engine = QJSEngine()
        production = main_function((PROJECT / "qml/Main.qml").read_text(encoding="utf-8"),
                                   "dispatchWebOperator")
        result = engine.evaluate('''var calls = [], reports = [];
var root = {shellLoading:false, workspace:null,
    surfaceHost:{webOperatorReport:function(payload) {reports.push(JSON.parse(payload));}}};
''' + production)
        self.assertFalse(result.isError(), result.toString())
        return engine

    def test_reload_gap_returns_definitive_same_receipt_without_dispatch(self):
        for loading, workspace in ((False, "null"), (True, "{applyWebOperator:function(p){calls.push(p);}}")):
            with self.subTest(loading=loading):
                engine = self.reload_dispatch_engine()
                command = self.pending()
                op.take_command()
                engine.evaluate("root.shellLoading=" + str(loading).lower() + ";root.workspace=" + workspace)
                result = engine.evaluate("dispatchWebOperator(" + json.dumps(json.dumps(command)) + ")")
                self.assertFalse(result.isError(), result.toString())
                self.assertFalse(result.toBool())
                self.assertEqual(engine.evaluate("calls").toVariant(), [])
                reports = engine.evaluate("reports").toVariant()
                self.assertEqual(len(reports), 1)
                self.assertTrue(op.write_result(reports[0]))
                receipt = op.command_receipt(command["command_id"])
                self.assertEqual(receipt["reason_code"], "WORKSPACE_NOT_READY")
                self.assertTrue(receipt["terminal"])
                self.assertFalse(receipt["ok"] or receipt["completion_uncertain"])

    def test_ready_workspace_gets_original_payload_once_and_invalid_gap_input_is_ignored(self):
        engine = self.reload_dispatch_engine()
        payload = json.dumps({"command_id": "webop-own-fixture", "action": "SNAPSHOT"})
        engine.evaluate("root.workspace={applyWebOperator:function(p){calls.push(p);}}")
        result = engine.evaluate("dispatchWebOperator(" + json.dumps(payload) + ")")
        self.assertTrue(result.toBool())
        self.assertEqual(engine.evaluate("calls").toVariant(), [payload])
        self.assertEqual(engine.evaluate("reports").toVariant(), [])
        engine.evaluate("root.workspace=null")
        for invalid in ("not JSON", "null", "[]", "{}"):
            result = engine.evaluate("dispatchWebOperator(" + json.dumps(invalid) + ")")
            self.assertFalse(result.isError(), result.toString())
            self.assertFalse(result.toBool())
        self.assertEqual(engine.evaluate("reports").toVariant(), [])


if __name__ == "__main__":
    unittest.main()
