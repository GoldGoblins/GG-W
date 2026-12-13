"""WEB session metadata survives incomplete writes without restoring login state."""
from __future__ import annotations

import ast
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import web_session as web
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
CHILD = """
import json
import os
from pathlib import Path
import sys
from backend import web_session as web

store = web.WebSessionStore(Path(sys.argv[1]))
mode = sys.argv[2]
if mode == 'read':
    print(json.dumps(store.read()))
else:
    if mode == 'interrupt':
        original_write = store._write
        def stopped(path, session):
            if path == store.path:
                original_os_write = web.os.write
                def interrupted_write(descriptor, body):
                    original_os_write(descriptor, body[:13])
                    web.os.fsync(descriptor)
                    os._exit(73)
                web.os.write = interrupted_write
            return original_write(path, session)
        store._write = stopped
    print('ATTEMPT', flush=True)
    print(json.dumps(store.save(sys.argv[3])), flush=True)
"""


def session(label="A"):
    return {
        "schema": web.SCHEMA,
        "tabs": [
            {"id": "ws.web.stub.1", "url": "https://example.test/first?page=" + label, "title": "Första " + label},
            {"id": "ws.web.stub.2", "url": "https://example.test/second", "title": "Andra " + label},
            {"id": "ws.web.stub.3", "url": "about:blank", "title": "Tom flik"},
        ],
        "active_id": "ws.web.stub.2",
    }


class WebSessionTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-web-session-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.store = web.WebSessionStore(self.budget.path / "state" / "web-session-v1.json")

    def save(self, label):
        result = self.store.save(json.dumps(session(label)))
        self.assertEqual(result, {"status": "SAVED"})
        return session(label)

    def files(self):
        return {path.relative_to(self.budget.path).as_posix(): path.read_bytes()
                for path in self.budget.path.rglob("*") if path.is_file()}

    def assert_clean(self):
        self.assertEqual(list(self.budget.path.rglob("*.tmp-*")), [])
        self.budget.check_budget()

    def arguments(self, mode, payload=None):
        return [sys.executable, "-X", "utf8", "-B", "-c", CHILD, str(self.store.path), mode,
                json.dumps(payload or session("C"))]

    def environment(self):
        environment = dict(os.environ)
        environment.update(GG_DESKTOP_STATE_ROOT=str(self.budget.path / "isolated-state"),
                           TEMP=str(self.budget.path), TMP=str(self.budget.path),
                           PYTHONDONTWRITEBYTECODE="1")
        return environment

    def child(self, mode, payload=None):
        return subprocess.run(self.arguments(mode, payload), cwd=PROJECT, env=self.environment(),
                              capture_output=True, text=True, encoding="utf-8", timeout=15,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_absent_state_is_empty_without_creating_directories(self):
        self.assertEqual(self.store.read(), {"status": "EMPTY", "session": web.empty_session()})
        self.assertFalse(self.store.path.parent.exists())

    def test_order_active_reference_and_unicode_round_trip_with_previous_copy(self):
        a = self.save("A")
        self.assertEqual(web.decode(self.store.backup.read_bytes()), a)
        b = self.save("B")
        self.assertEqual(web.WebSessionStore(self.store.path).read(), {"status": "READY", "session": b})
        self.assertEqual(web.decode(self.store.backup.read_bytes()), a)
        self.save("C")
        self.assertEqual(web.decode(self.store.backup.read_bytes()), b)
        self.assert_clean()

    def test_empty_tabs_can_be_persisted(self):
        self.save("A")
        self.assertEqual(self.store.save(web.empty_session()), {"status": "SAVED"})
        self.assertEqual(self.store.read(), {"status": "READY", "session": web.empty_session()})

    def test_invalid_payload_does_not_modify_either_copy(self):
        self.save("A")
        baseline = self.files()
        invalid = []
        for field, value in (("schema", "gg.web-session.v99"), ("tabs", None),
                             ("active_id", "missing"), ("active_id", True)):
            row = session()
            row[field] = value
            invalid.append(row)
        duplicate = session()
        duplicate["tabs"][1]["id"] = duplicate["tabs"][0]["id"]
        invalid.append(duplicate)
        for fields in ({"popup": True}, {"pendingLogin": True}, {"transient": True}):
            row = session()
            row["tabs"][0].update(fields)
            invalid.append(row)
        for row in invalid:
            with self.subTest(case=len(invalid)):
                self.assertEqual(self.store.save(row)["status"], "ERROR")
                self.assertEqual(self.files(), baseline)
        self.assert_clean()

    def test_limits_json_duplicates_and_malformed_values_are_rejected_before_io(self):
        invalid = ["{", "[]", '{"schema":"x","schema":"y"}', b"\xff",
                   "x" * (web.MAX_BYTES + 1)]
        for field, value in (("id", "x" * 97), ("url", "https://example.test/" + "x" * web.MAX_URL_CHARS),
                             ("title", "x" * (web.MAX_TITLE_CHARS + 1))):
            row = session()
            row["tabs"][0][field] = value
            invalid.append(row)
        too_many = session()
        too_many["tabs"] = [{"id": str(i), "url": "about:blank", "title": ""} for i in range(web.MAX_TABS + 1)]
        invalid.append(too_many)
        for payload in invalid:
            with self.subTest(payload_type=type(payload).__name__):
                self.assertEqual(self.store.save(payload)["status"], "ERROR")
                self.assertFalse(self.store.path.parent.exists())

    def test_login_popup_and_secret_urls_are_rejected_without_persisting_sentinels(self):
        self.save("A")
        self.save("B")
        baseline = self.files()
        rejected = [
            "https://accounts.google.com/gsi/transform", "https://accounts.google.com/ServiceLogin",
            "https://accounts.google.com./gsi/transform", "https://example.test/ServiceLogin",
            "https://example.test/login", "https://example.test/account/sign_in",
            "https://example.test/%6fauth/authorize", "https://example.test/authorize",
            "https://example.test/challenge", "https://example.test/callback",
            "https://example.test/page?code=AUTH_SENTINEL", "https://example.test/page?st%61te=AUTH_SENTINEL",
            "https://example.test/page?access_token=", "https://example.test/#id_token=AUTH_SENTINEL",
            "https://example.test/#/login?code=AUTH_SENTINEL", "https://user:AUTH_SENTINEL@example.test/",
            "javascript:AUTH_SENTINEL", "data:text/plain,AUTH_SENTINEL", "file:///AUTH_SENTINEL",
            "chrome-extension://AUTH_SENTINEL/page", "https://example.test:99999/",
            "https://example.test/\nAUTH_SENTINEL", "https://example.test/\\AUTH_SENTINEL",
        ]
        for url in rejected:
            self.assertFalse(web.url_allowed(url))
            payload = session()
            payload["tabs"][0].update(url=url, title="AUTH_SENTINEL")
            result = self.store.save(payload)
            self.assertEqual(result, {"status": "ERROR", "reason": "NONRESTORABLE_URL"})
            self.assertNotIn("AUTH_SENTINEL", json.dumps(result))
            self.assertEqual(self.files(), baseline)
        for url in ("https://example.test/article?q=memory#section", "http://localhost:8080/", "about:blank"):
            self.assertTrue(web.url_allowed(url))
        self.assertNotIn(b"AUTH_SENTINEL", self.store.path.read_bytes() + self.store.backup.read_bytes())
        self.assert_clean()

    def test_corrupt_truncated_unknown_version_or_missing_primary_recovers_backup(self):
        a = self.save("A")
        self.save("B")
        bad_active = session()
        bad_active["active_id"] = "missing"
        future = session()
        future["schema"] = "gg.web-session.v99"
        for broken in (b'{"schema":', json.dumps(future).encode(), json.dumps(bad_active).encode(), b"x" * (web.MAX_BYTES + 1)):
            self.store.path.write_bytes(broken)
            result = web.WebSessionStore(self.store.path).read()
            self.assertEqual(result["status"], "RECOVERED")
            self.assertEqual(result["session"], a)
            self.assertTrue(result["reason"].startswith("PRIMARY_"))
        self.store.path.unlink()
        self.assertEqual(self.store.read(), {"status": "RECOVERED", "session": a, "reason": "PRIMARY_MISSING"})
        self.assert_clean()

    def test_credential_key_variants_are_rejected_before_io_without_leaking_to_copies(self):
        self.save("A")
        self.save("B")
        baseline = self.files()
        keys = ("api_key", "api-key", "apikey", "api.key", "cookie", "session_cookie",
                "api%5Fkey", "c%6Fokie", "API_KEY", "private-key")
        for key in keys:
            for prefix in ("?", "#", "#/article?"):
                with self.subTest(key=key, prefix=prefix):
                    payload = session()
                    payload["tabs"][0].update(
                        url="https://example.test/article" + prefix + key + "=AUTH_SENTINEL",
                        title="AUTH_SENTINEL",
                    )
                    with patch.object(self.store, "_locked", side_effect=AssertionError("Untrusted URL reached IO")):
                        result = self.store.save(payload)
                    self.assertEqual(result, {"status": "ERROR", "reason": "NONRESTORABLE_URL"})
                    self.assertNotIn("AUTH_SENTINEL", json.dumps(result))
                    self.assertEqual(self.files(), baseline)
        self.assertNotIn(b"AUTH_SENTINEL", self.store.path.read_bytes() + self.store.backup.read_bytes())
        self.assert_clean()

    def test_json_integer_limit_recovers_backup_and_rejects_save_without_changing_copies(self):
        a = self.save("A")
        self.save("B")
        previous_limit = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(4300)
            digits = "9" * 5000
            for broken in ('{"schema":' + digits + '}',
                           '{"schema":"gg.web-session.v1","tabs":[],"active_id":' + digits + '}'):
                self.store.path.write_text(broken, encoding="utf-8")
                result = web.WebSessionStore(self.store.path).read()
                self.assertEqual(result, {"status": "RECOVERED", "session": a, "reason": "PRIMARY_INVALID_JSON"})
                baseline = self.files()
                self.assertEqual(self.store.save(broken), {"status": "ERROR", "reason": "INVALID_JSON"})
                self.assertEqual(self.files(), baseline)
        finally:
            sys.set_int_max_str_digits(previous_limit)
        self.assert_clean()

    def test_new_save_after_recovery_does_not_copy_corruption_over_valid_backup(self):
        a = self.save("A")
        self.save("B")
        self.store.path.write_bytes(b"half latest file")
        c = self.save("C")
        self.assertEqual(self.store.read(), {"status": "READY", "session": c})
        self.assertEqual(web.decode(self.store.backup.read_bytes()), a)
        self.assert_clean()

    def test_two_bad_copies_report_error_without_returning_corrupt_data(self):
        self.save("A")
        self.store.path.write_bytes(b"broken AUTH_SENTINEL")
        self.store.backup.write_bytes(b"broken AUTH_SENTINEL")
        result = self.store.read()
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["session"], web.empty_session())
        self.assertNotIn("AUTH_SENTINEL", json.dumps(result))

    def test_unchanged_save_preserves_previous_distinct_snapshot(self):
        self.save("A")
        b = self.save("B")
        before = self.files()
        with patch.object(self.store, "_write", side_effect=AssertionError("unchanged session rewritten")):
            self.assertEqual(self.store.save(b), {"status": "SAVED"})
        self.assertEqual(self.files(), before)

    def test_short_writes_sync_and_close_each_sibling_before_atomic_publish(self):
        self.save("A")
        b = self.save("B")
        old_primary = self.store.path.read_bytes()
        original_write, original_sync, original_replace = os.write, os.fsync, web.atomic_replace
        descriptors = []
        published = []
        synced = []

        def short_write(descriptor, body):
            descriptors.append(descriptor)
            self.assertEqual(self.store.path.read_bytes(), old_primary)
            return original_write(descriptor, body[:7])

        def sync(descriptor):
            original_sync(descriptor)
            if stat.S_ISREG(os.fstat(descriptor).st_mode):
                synced.append(descriptor)

        def publish(source, destination):
            self.assertEqual(source.parent, self.store.path.parent)
            self.assertEqual(len(synced), len(published) + 1)
            for descriptor in descriptors:
                with self.assertRaises(OSError):
                    os.fstat(descriptor)
            expected = b if destination == self.store.backup else session("C")
            self.assertEqual(web.decode(source.read_bytes()), expected)
            original_replace(source, destination)
            published.append(destination)

        with patch.object(web.os, "write", side_effect=short_write), patch.object(
            web.os, "fsync", side_effect=sync
        ), patch.object(web, "atomic_replace", side_effect=publish):
            result = self.store.save(session("C"))
        self.assertEqual(result, {"status": "SAVED"})
        self.assertEqual(published, [self.store.backup, self.store.path])
        self.assertEqual(web.decode(self.store.backup.read_bytes()), b)
        self.assert_clean()

    def test_write_sync_and_replace_failures_keep_complete_prior_session(self):
        self.save("A")
        b = self.save("B")
        old_primary = self.store.path.read_bytes()
        for name in ("write", "fsync"):
            with self.subTest(phase=name), patch.object(web.os, name, side_effect=OSError("fixture")):
                self.assertEqual(self.store.save(session("C")), {"status": "ERROR", "reason": "SAVE_FAILED"})
            self.assertEqual(self.store.path.read_bytes(), old_primary)
            self.assertEqual(self.store.read(), {"status": "READY", "session": b})
            self.assert_clean()
        for count in (0, -1):
            with self.subTest(short_write=count), patch.object(web.os, "write", return_value=count):
                self.assertEqual(self.store.save(session("C"))["status"], "ERROR")
            self.assertEqual(self.store.path.read_bytes(), old_primary)
            self.assert_clean()
        original_replace = web.atomic_replace
        for target in (self.store.backup, self.store.path):
            def fail(source, destination):
                if destination == target:
                    raise OSError("fixture")
                original_replace(source, destination)
            with self.subTest(phase=target.name), patch.object(web, "atomic_replace", side_effect=fail):
                self.assertEqual(self.store.save(session("C"))["status"], "ERROR")
            self.assertEqual(self.store.path.read_bytes(), old_primary)
            self.assert_clean()
        self.save("C")

    def test_error_after_primary_replace_reports_actual_published_session(self):
        self.save("A")
        b = self.save("B")
        original_replace = web.atomic_replace

        def fail_after(source, destination):
            original_replace(source, destination)
            if destination == self.store.path:
                raise OSError("fixture after replace")

        with patch.object(web, "atomic_replace", side_effect=fail_after):
            result = self.store.save(session("C"))
        self.assertEqual(result, {"status": "SAVED", "reason": "PUBLISHED_WITH_SYNC_WARNING"})
        self.assertEqual(self.store.read(), {"status": "READY", "session": session("C")})
        self.assertEqual(web.decode(self.store.backup.read_bytes()), b)
        self.assert_clean()

    def test_python_interruption_cleans_own_sibling_and_preserves_prior(self):
        a = self.save("A")
        original_write = os.write

        def interrupt(descriptor, body):
            original_write(descriptor, body[:13])
            raise KeyboardInterrupt("fixture")

        with patch.object(web.os, "write", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.store.save(session("B"))
        self.assertEqual(self.store.read(), {"status": "READY", "session": a})
        self.assert_clean()

    def test_abrupt_child_exit_keeps_primary_and_backup_then_fresh_process_recovers(self):
        self.save("A")
        b = self.save("B")
        interrupted = self.child("interrupt")
        self.assertEqual(interrupted.returncode, 73, interrupted.stderr)
        self.assertEqual(self.store.read(), {"status": "READY", "session": b})
        self.assertEqual(web.decode(self.store.backup.read_bytes()), b)
        abandoned = list(self.store.path.parent.glob("*.tmp-*"))
        self.assertEqual(len(abandoned), 1)
        self.assertEqual(abandoned[0].stat().st_size, 13)
        self.store.path.write_bytes(b'{"schema":')
        resumed = self.child("read")
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        recovered = json.loads(resumed.stdout)
        self.assertEqual((recovered["status"], recovered["session"]), ("RECOVERED", b))
        self.save("C")
        self.assertTrue(abandoned[0].is_file(), "A retry only owns its new sibling")
        abandoned[0].unlink()
        self.assert_clean()

    def test_second_process_waits_for_existing_platform_lock(self):
        self.save("A")
        process = None
        try:
            with self.store._locked():
                process = subprocess.Popen(self.arguments("save", session("B")), cwd=PROJECT,
                                           env=self.environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           text=True, encoding="utf-8",
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                with self.assertRaises(subprocess.TimeoutExpired):
                    process.communicate(timeout=0.25)
            output, errors = process.communicate(timeout=15)
            self.assertEqual(process.returncode, 0, errors)
            self.assertEqual(json.loads(output.splitlines()[-1]), {"status": "SAVED"})
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.communicate(timeout=15)
        self.assertEqual(self.store.read(), {"status": "READY", "session": session("B")})
        self.assertEqual(web.decode(self.store.backup.read_bytes()), session("A"))
        self.assert_clean()

    def test_actual_host_bridge_uses_validated_store_without_constructing_ui_or_profile(self):
        source = PROJECT / "backend" / "chat_surface_host.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        names = {"webSessionRead", "webSessionSave", "webSessionUrlAllowed"}
        methods = [copy.deepcopy(node) for node in ast.walk(tree)
                   if isinstance(node, ast.FunctionDef) and node.name in names]
        self.assertEqual({method.name for method in methods}, names)
        for method in methods:
            method.decorator_list = []
        compiled = ast.fix_missing_locations(ast.Module(body=methods, type_ignores=[]))
        namespace = {"json": json}
        exec(compile(compiled, str(source), "exec"), namespace)
        with patch.object(web, "DEFAULT_PATH", self.store.path):
            self.assertEqual(json.loads(namespace["webSessionRead"](None))["status"], "EMPTY")
            self.assertEqual(json.loads(namespace["webSessionSave"](None, json.dumps(session()))), {"status": "SAVED"})
            self.assertEqual(json.loads(namespace["webSessionRead"](None)), {"status": "READY", "session": session()})
            self.assertFalse(namespace["webSessionUrlAllowed"](None, "https://example.test/login"))
            self.assertTrue(namespace["webSessionUrlAllowed"](None, "https://example.test/article"))
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
