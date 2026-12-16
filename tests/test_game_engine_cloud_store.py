"""Bounded durable cloud contents; fixtures stay in owned, cleaned scratch."""
from __future__ import annotations

import ast
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend import game_engine_cloud_store as module
from backend.game_engine_cloud_store import CloudStore
from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]


def digest(record):
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(b"GG-RELATION-CLOUD-v1\0" + raw).hexdigest()


def encoded(kind, values):
    return struct.pack("<" + kind * len(values), *values).hex()


def fixture(seed=17):
    # Literal eight-point record, built without the production validator.
    import math
    symbols = list(range(8))
    rates = [0, 1, 2, 3, 0, 1, 2, 3]
    content = {"schema": "gg.relation-cloud.content.v1", "points": 8, "phaseBits": 6,
        "phases": encoded("f", [s * 2 * math.pi / 64 for s in symbols]),
        "rates": encoded("f", [(-1.5, -.5, .5, 1.5)[r] for r in rates]),
        "radii": encoded("f", [.75] * 8), "heights": encoded("f", [.1] * 8),
        "phaseSymbols": encoded("H", symbols), "rateSymbols": encoded("B", rates)}
    address = digest(content)
    instance = {"content": address, "center": encoded("f", [0, 0, 0]),
        "frame": encoded("f", [1, 0, 0, 0, 1, 0, 0, 0, 1]),
        "carrierPhase": encoded("f", [0]), "carrierRate": encoded("f", [.12])}
    manifest = {"schema": "gg.relation-cloud.manifest.v1", "clouds": 1,
        "pointsPerCloud": 8, "phaseBits": 6, "seed": seed, "instances": [instance]}
    root = digest(manifest)
    return {"schema": "gg.relation-cloud.bundle.v1", "root": root,
            "nodes": {address: content, root: manifest}}


def text(bundle):
    return json.dumps(bundle, ensure_ascii=False, indent=2)


class RelationCloudStoreTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / "state" / "relation-clouds"
        self.store = CloudStore(self.root)

    def tearDown(self):
        self.budget.check_budget()

    def test_aquarius_only_reads_pinned_numeric_entries_and_never_touches_user_storage(self):
        project = self.budget.path / "app"
        registry = project / ".runtime/aquarius-v5/sources.json"
        config = project / "config/dependencies.json"
        data = project / ".runtime/aquarius-computer/engine/example.ts"
        for path in (registry, config, data):
            path.parent.mkdir(parents=True)
        data.write_bytes(b'export const answer = 42;')
        registry.write_text(json.dumps([['engine/example.ts', hashlib.sha256(data.read_bytes()).hexdigest()]]),
                            encoding='utf-8')
        pin = hashlib.sha256(registry.read_bytes()).hexdigest()
        config.write_text(json.dumps({'aquarius_computer': {'sourceIndexSha256': pin}}), encoding='utf-8')
        with patch.object(module, 'PROJECT_ROOT', project):
            for value in ('../file', 'engine/example.ts', '-1', '1', '00', '0\n', 0, None):
                self.assertEqual(self.store.request('aquarius-source', value)['status'], 'ERROR')
            self.assertEqual(self.store.request('aquarius-source', '0')['text'], data.read_text(encoding='utf-8'))
            data.write_bytes(b'different')
            self.assertEqual(self.store.request('aquarius-source', '0')['error'], 'AQUARIUS_SOURCE_INVALID')
            registry.write_bytes(b'[]')
            self.assertEqual(self.store.request('aquarius-source', '0')['error'], 'AQUARIUS_INDEX_INVALID')
        self.assertFalse(self.root.exists())

    def test_missing_read_requests_and_invalid_save_do_not_create_store(self):
        self.assertFalse(self.root.exists())
        result = self.store.request("list")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["storageBytes"], 0)
        self.assertEqual(self.store.request("load", "a" * 64)["status"], "ERROR")
        self.assertEqual(self.store.request("save", "a" * 64)["status"], "ERROR")
        self.assertEqual(self.store.request("save", json.dumps({"root": "a" * 64}))["status"], "ERROR")
        self.assertFalse(self.root.exists())

    def test_explicit_save_survives_new_instance_and_preserves_wire_bytes(self):
        bundle = fixture()
        raw = text(bundle)
        saved = self.store.request("save", raw)
        self.assertEqual(saved, {"status": "PASS", "root": bundle["root"],
                                "bytes": len(raw.encode()), "deduplicated": False})
        path = self.root / (bundle["root"] + ".json")
        self.assertEqual(path.read_bytes(), raw.encode())
        loaded = CloudStore(self.root).request("load", bundle["root"])
        self.assertEqual(loaded["status"], "PASS")
        self.assertEqual(loaded["bundle"], bundle)
        self.assertEqual(loaded["bytes"], len(raw.encode()))
        # Diagnostic stats and whitespace do not change authenticated contents.
        altered = copy.deepcopy(bundle)
        altered["stats"] = {"bundleBytes": 1, "untrusted": "diagnostic only"}
        repeated = self.store.request("save", json.dumps(altered))
        self.assertTrue(repeated["deduplicated"])
        self.assertEqual(repeated["bytes"], len(raw.encode()))
        self.assertEqual(path.read_bytes(), raw.encode())
        listed = self.store.request("list")
        self.assertEqual(listed["entries"], [{"root": bundle["root"], "bytes": len(raw.encode())}])
        self.assertEqual(listed["storageBytes"], len(raw.encode()))

    def test_motion_manifest_wire_is_authenticated_and_retained_exactly(self):
        full = fixture()
        manifest = full['nodes'].pop(full['root'])
        manifest.update(schema='gg.relation-cloud.manifest.v2', motion={
            'schema': 'gg.relation-cloud.motion.v1', 'centerCloud': 0,
            'spin': encoded('f', [-.17, .23, -0.0]), 'orbit': encoded('f', [0, 0, 0])})
        full['root'] = digest(manifest)
        full['nodes'][full['root']] = manifest
        raw = text(full)
        self.assertEqual(self.store.request('save', raw)['status'], 'PASS')
        loaded = CloudStore(self.root).request('load', full['root'])
        self.assertEqual(loaded['bundle'], full)
        self.assertEqual((self.root / (full['root']+'.json')).read_bytes(), raw.encode())
        changed = copy.deepcopy(full)
        changed['nodes'][changed['root']]['motion']['spin'] = encoded('f', [.3, .23, -0.0])
        self.assertEqual(self.store.request('save', text(changed))['error'], 'NODE_HASH_MISMATCH')

    def test_rehashed_missing_invalid_or_extra_motion_state_is_rejected_without_writes(self):
        def candidate(change):
            full = fixture()
            manifest = full['nodes'].pop(full['root'])
            manifest.update(schema='gg.relation-cloud.manifest.v2', motion={
                'schema': 'gg.relation-cloud.motion.v1', 'centerCloud': 0,
                'spin': encoded('f', [.1, -.2, .3]), 'orbit': encoded('f', [0, 0, 0])})
            change(manifest)
            full['root'] = digest(manifest)
            full['nodes'][full['root']] = manifest
            return full
        for change in (
            lambda x: x.pop('motion'), lambda x: x['motion'].update(extra=1),
            lambda x: x['motion'].update(centerCloud=1),
            lambda x: x['motion'].update(centerCloud=True),
            lambda x: x['motion'].update(spin=encoded('f', [float('nan'), 0, 0])),
            lambda x: x['motion'].update(spin=encoded('f', [2.01, 0, 0])),
            lambda x: x['motion'].update(orbit=encoded('f', [.1, 0, 0])),
            lambda x: x['motion'].update(spin='00'),
            lambda x: x['motion'].update(schema='unknown'),
            lambda x: x.update(schema='gg.relation-cloud.manifest.v1'),
        ):
            with self.subTest(change=change):
                result = self.store.request('save', text(candidate(change)))
                self.assertEqual(result['status'], 'ERROR', result)
                self.assertFalse(self.root.exists())

    @unittest.skipUnless(shutil.which("node"), "Installed Node required for actual JS wire compatibility")
    def test_actual_js_merkle_bundle_is_accepted_without_format_translation(self):
        # Run the existing browser module in RAM. No package install or fixture
        # source copies are needed for this cross-language canonicalization test.
        script = """
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const directory=process.argv[1];
const math=readFileSync(directory+'/RelationCloudMath.js','utf8');
const mathURL='data:text/javascript;base64,'+Buffer.from(math).toString('base64');
const C=await import(mathURL);
const source=readFileSync(directory+'/RelationCloudMerkle.js','utf8')
 .replace("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const M=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
console.log(JSON.stringify(await M.packModel(C.createModel({clouds:8,pointsPerCloud:256,phaseBits:12,seed:919}))));
"""
        result = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script,
                                 str(PROJECT / "qml/components/engine")],
                                cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        bundle = json.loads(result.stdout)
        saved = self.store.request("save", result.stdout)
        self.assertEqual(saved["status"], "PASS", saved)
        self.assertEqual(CloudStore(self.root).request("load", bundle["root"])["bundle"], bundle)

    def test_tampering_missing_extra_nodes_and_inconsistent_codebook_are_rejected(self):
        original = fixture()
        damaged = []
        wrong_root = copy.deepcopy(original)
        wrong_root["root"] = "f" * 64
        damaged.append(wrong_root)
        content_key = next(k for k in original["nodes"] if k != original["root"])
        changed = copy.deepcopy(original)
        changed["nodes"][content_key]["phaseSymbols"] = encoded("H", [1] * 8)
        damaged.append(changed)
        missing = copy.deepcopy(original)
        del missing["nodes"][content_key]
        damaged.append(missing)
        extra = copy.deepcopy(original)
        extra["nodes"]["a" * 64] = copy.deepcopy(extra["nodes"][content_key])
        damaged.append(extra)
        # Recompute hashes around semantically invalid frame data: digest
        # validation alone is insufficient to make a restorable cloud.
        bad_frame = copy.deepcopy(original)
        manifest = bad_frame["nodes"].pop(bad_frame["root"])
        manifest["instances"][0]["frame"] = encoded("f", [2, 0, 0, 0, 1, 0, 0, 0, 1])
        bad_frame["root"] = digest(manifest)
        bad_frame["nodes"][bad_frame["root"]] = manifest
        damaged.append(bad_frame)
        for bundle in damaged:
            with self.subTest(case=bundle["root"][:6]):
                result = self.store.request("save", text(bundle))
                self.assertEqual(result["status"], "ERROR", result)
                self.assertFalse(self.root.exists())
        duplicate = '{"schema":"a","schema":"b"}'
        self.assertEqual(self.store.request("save", duplicate)["error"], "DUPLICATE_JSON_KEY")
        self.assertFalse(self.root.exists())

    def test_budgets_refuse_additions_without_overwriting_existing_data(self):
        first, second = fixture(1), fixture(2)
        raw = text(first)
        self.assertEqual(self.store.request("save", raw)["status"], "PASS")
        with patch.object(module, "MAX_ENTRIES", 1):
            full = self.store.request("save", text(second))
            self.assertEqual(full["status"], "FULL", full)
            self.assertTrue(self.store.request("save", raw)["deduplicated"])
        with patch.object(module, "STORE_LIMIT", len(raw.encode())):
            self.assertEqual(self.store.request("save", text(second))["status"], "FULL")
        self.assertEqual(len(self.store.request("list")["entries"]), 1)
        self.assertEqual(self.store.request("load", first["root"])["bundle"], first)
        oversized = copy.deepcopy(second)
        oversized["stats"] = "x" * (module.BUNDLE_LIMIT + 1)
        self.assertEqual(self.store.request("save", text(oversized))["error"], "BUNDLE_SIZE_INVALID")
        self.assertFalse((self.root / (second["root"] + ".json")).exists())

    def test_atomic_failure_removes_only_its_temporary_file(self):
        first, second = fixture(1), fixture(2)
        self.assertEqual(self.store.request("save", text(first))["status"], "PASS")
        before = (self.root / (first["root"] + ".json")).read_bytes()
        with patch.object(module, "atomic_replace", side_effect=OSError("test failure")):
            result = self.store.request("save", text(second))
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual((self.root / (first["root"] + ".json")).read_bytes(), before)
        self.assertEqual(list(self.root.glob(".cloud-save-*.tmp")), [])
        self.assertEqual(len(self.store.request("list")["entries"]), 1)

    def test_path_traversal_hardlinks_and_corrupt_retained_contents_are_rejected(self):
        for value in ("../saved", "A" * 64, "a" * 64 + ".json", "", None):
            self.assertEqual(self.store.request("load", value)["status"], "ERROR")
        first, second = fixture(1), fixture(2)
        self.store.request("save", text(first))
        path = self.root / (first["root"] + ".json")
        second_path = self.root / (second["root"] + ".json")
        os.link(path, second_path)
        self.assertEqual(self.store.request("load", first["root"])["status"], "ERROR")
        self.assertEqual(self.store.request("list")["status"], "ERROR")
        second_path.unlink()
        path.write_text("damaged", encoding="utf-8")
        loaded = self.store.request("load", first["root"])
        self.assertEqual(loaded["status"], "ERROR")
        self.assertNotIn(str(self.root), json.dumps(loaded))
        self.assertNotIn("damaged", json.dumps(loaded))

    def test_directory_symlink_is_rejected(self):
        target = self.budget.path / "real-store"
        target.mkdir()
        self.root.parent.mkdir(parents=True)
        junction = False
        try:
            self.root.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != "nt" or not shutil.which("powershell.exe"):
                self.skipTest("OS does not grant directory-symlink creation")
            # Ordinary Windows users can create junctions without the symlink
            # privilege. This exercises an actual reparse point, not a mock.
            env = dict(os.environ, GG_CLOUD_TEST_LINK=str(self.root), GG_CLOUD_TEST_TARGET=str(target))
            created = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:GG_CLOUD_TEST_LINK -Target $env:GG_CLOUD_TEST_TARGET | Out-Null"],
                env=env, capture_output=True, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(created.returncode, 0, "Could not create owned test junction")
            junction = True
        try:
            self.assertEqual(self.store.request("list")["status"], "ERROR")
            self.assertEqual(self.store.request("save", text(fixture()))["status"], "ERROR")
            self.assertEqual(list(target.iterdir()), [])
        finally:
            if junction:
                # rmdir removes this verified owned junction itself; it does
                # not recursively remove its target or any other directory.
                self.assertEqual(self.root.parent.parent, self.budget.path)
                self.assertTrue(self.root.is_junction())
                os.rmdir(self.root)
            else:
                self.root.unlink()

    def test_existing_store_read_waits_for_another_writer_to_finish(self):
        self.assertEqual(self.store.request("save", text(fixture()))["status"], "PASS")
        entered, finished = threading.Event(), threading.Event()
        results = []
        def read():
            entered.set()
            results.append(CloudStore(self.root).request("list"))
            finished.set()
        with self.store._write_lock():
            temporary = self.root / ".cloud-save-owned-test.tmp"
            temporary.write_bytes(b"not a finished bundle")
            thread = threading.Thread(target=read)
            thread.start()
            self.assertTrue(entered.wait(2))
            try:
                self.assertFalse(finished.wait(.1), "Read observed an in-progress writer")
            finally:
                temporary.unlink()
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]["status"], "PASS", results)

    def test_host_slot_is_lazy_and_qml_forwards_only_to_explicit_storage_api(self):
        host = ast.parse((PROJECT / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
        slot = next(node for node in ast.walk(host)
                    if isinstance(node, ast.FunctionDef) and node.name == "gameEngineCloudStorage")
        self.assertEqual([arg.arg for arg in slot.args.args], ["self", "action", "payload"])
        source = ast.unparse(slot)
        self.assertIn("from backend.game_engine_cloud_store import CloudStore", source)
        self.assertIn("self._game_cloud_store.request(action, payload)", source)
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == "Slot" and len(node.args) == 2
                            for node in slot.decorator_list))
        qml = (PROJECT / "qml/components/GameEngineCloudLab.qml").read_text(encoding="utf-8")
        self.assertIn("function storage(action: string, payload: string): string", qml)
        self.assertIn("root.surfaceHost.gameEngineCloudStorage(action, payload)", qml)


class GeometricCheckpointJobTests(unittest.TestCase):
    setUp = RelationCloudStoreTests.setUp
    tearDown = RelationCloudStoreTests.tearDown

    def wait_result(self, started, timeout=3):
        self.assertEqual(started['status'], 'PENDING', started)
        self.assertEqual(started['schema'], 'gg.geometric-checkpoint-job.v1')
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            reply = self.store.request('model-geometric-checkpoint-poll', started['job'])
            self.assertIn(reply['status'], ('PENDING', 'COMPLETE'), reply)
            if reply['status'] == 'COMPLETE':
                self.assertEqual(reply['job'], started['job'])
                return reply['result']
            time.sleep(.001)
        self.fail('Owned checkpoint job did not finish within test bound')

    def test_blocked_write_does_not_block_poll_or_heartbeat_and_runs_once(self):
        entered, release, heartbeat = threading.Event(), threading.Event(), threading.Event()
        calls = []
        def request(action, payload):
            calls.append((action, payload)); entered.set()
            if not release.wait(3):
                raise RuntimeError('Owned fixture gate expired')
            return {'status': 'PASS', 'bytes': 17}
        fake = type('OwnedModelBackend', (), {})()
        fake.request = request; self.store._model_store = fake
        started = self.store.request('model-geometric-checkpoint-start', '{"file":"owned"}')
        results = []
        def poll():
            results.append(self.store.request('model-geometric-checkpoint-poll', started['job']))
            heartbeat.set()
        thread = None
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.store.request('model-geometric-checkpoint-start', '{}')['error'],
                             'MODEL_CHECKPOINT_JOB_BUSY')
            # Even another legacy request holding the old generic lock cannot
            # prevent the GUI's short status call or an unrelated heartbeat.
            with self.store._lock:
                thread = threading.Thread(target=poll)
                thread.start()
                self.assertTrue(heartbeat.wait(.5), 'Polling waited behind the legacy store lock')
            self.assertEqual(results[0]['status'], 'PENDING')
            self.assertEqual(calls, [('model-geometric-checkpoint', '{"file":"owned"}')])
        finally:
            release.set()
            if thread is not None:
                thread.join(3)
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))
        self.assertEqual(self.wait_result(started), {'status': 'PASS', 'bytes': 17})
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.store.request('model-geometric-checkpoint-poll', started['job'])['error'],
                         'MODEL_CHECKPOINT_JOB_UNKNOWN')

    def test_receipts_are_scoped_consumed_once_and_completed_receipt_can_be_abandoned(self):
        calls = []
        fake = type('OwnedModelBackend', (), {})()
        fake.request = lambda action, payload: calls.append((action, payload)) or {'status': 'PASS'}
        self.store._model_store = fake
        first = self.store.request('model-geometric-checkpoint-start', '{}')
        first_thread = self.store._checkpoint_job['thread']
        first_thread.join(3)
        try:
            self.assertFalse(first_thread.is_alive())
            self.assertIsNone(self.store._checkpoint_job['payload'])
            other = CloudStore(self.budget.path / 'other')
            self.assertEqual(other.request('model-geometric-checkpoint-poll', first['job'])['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
            second = self.store.request('model-geometric-checkpoint-start', '{"file":"next"}')
            self.assertNotEqual(first['job'], second['job'])
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', first['job'])['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
            self.assertEqual(self.wait_result(second), {'status': 'PASS'})
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', second['job'])['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
            self.assertEqual(len(calls), 2)
        finally:
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))

    def test_preflight_bounds_wrong_ids_and_closed_admission_create_no_writer_or_files(self):
        with patch.object(module, '_CHECKPOINT_PAYLOAD_LIMIT', 8):
            for value in (None, {}, b'{}', 'x'*9):
                self.assertEqual(self.store.request('model-geometric-checkpoint-start', value)['error'],
                                 'MODEL_SAVE_SIZE_INVALID')
        for value in (None, {}, '', '../wrong', 'x'*4096):
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', value)['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
        self.assertIsNone(self.store._checkpoint_job)
        self.assertFalse(hasattr(self.store, '_model_store'))
        self.assertTrue(self.store.close_checkpoint_jobs())
        self.assertEqual(self.store.request('model-geometric-checkpoint-start', '{}')['error'],
                         'MODEL_CHECKPOINT_JOB_CLOSED')
        self.assertFalse(self.root.parent.exists())

    def test_uncertain_writer_remains_busy_after_nonblocking_close_without_retry(self):
        entered, release = threading.Event(), threading.Event()
        calls = []
        fake = type('OwnedModelBackend', (), {})()
        def request(action, payload):
            calls.append((action, payload)); entered.set()
            if not release.wait(3):
                raise RuntimeError('Owned fixture gate expired')
            return {'status': 'ERROR', 'error': 'OWNED_BACKEND_FAILURE'}
        fake.request = request; self.store._model_store = fake
        started = self.store.request('model-geometric-checkpoint-start', '{}')
        try:
            self.assertTrue(entered.wait(2))
            self.assertFalse(self.store.close_checkpoint_jobs())
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', started['job'])['status'], 'PENDING')
            self.assertEqual(self.store.request('model-geometric-checkpoint-start', '{}')['error'],
                             'MODEL_CHECKPOINT_JOB_CLOSED')
        finally:
            release.set()
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))
        self.assertEqual(self.wait_result(started), {'status': 'ERROR', 'error': 'OWNED_BACKEND_FAILURE'})
        self.assertEqual(len(calls), 1)

    def test_worker_failure_is_sanitized_and_start_failure_has_no_accepted_effect(self):
        fake = type('OwnedModelBackend', (), {})()
        fake.request = lambda *_: (_ for _ in ()).throw(RuntimeError('private owned fixture text'))
        self.store._model_store = fake
        try:
            started = self.store.request('model-geometric-checkpoint-start', '{}')
            self.assertEqual(self.wait_result(started), {'status': 'ERROR', 'error': 'MODEL_CHECKPOINT_JOB_FAILED'})
            with patch.object(module.threading.Thread, 'start', side_effect=RuntimeError('test startup failure')):
                self.assertEqual(self.store.request('model-geometric-checkpoint-start', '{}')['error'],
                                 'MODEL_CHECKPOINT_JOB_START_FAILED')
            self.assertIsNone(self.store._checkpoint_job)
        finally:
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))
        self.assertFalse(self.root.parent.exists())

    def test_ready_callback_observes_stored_result_and_reenters_poll_outside_the_lock(self):
        entered, release, notified = threading.Event(), threading.Event(), threading.Event()
        calls, observed = [], []
        expected = {'status': 'PASS', 'bytes': 17, 'details': {'exact': True}}

        def backend(action, payload):
            calls.append((action, payload))
            entered.set()
            if not release.wait(3):
                raise RuntimeError('Owned checkpoint gate expired')
            return expected

        def ready(identifier):
            # Do not let an assertion hidden by callback fault isolation pass
            # the test. Capture every observation and assert in this thread.
            unlocked = self.store._checkpoint_lock.acquire(blocking=False)
            if unlocked:
                self.store._checkpoint_lock.release()
            job = self.store._checkpoint_job
            observed.append({'identifier': identifier, 'unlocked': unlocked,
                             'result': copy.deepcopy(job['result']), 'payload': job['payload'],
                             'poll': self.store.request('model-geometric-checkpoint-poll', identifier) if unlocked else None})
            notified.set()

        self.store = CloudStore(self.root, checkpoint_ready=ready)
        self.store._model_store = type('OwnedBackend', (), {'request': staticmethod(backend)})()
        started = self.store.request('model-geometric-checkpoint-start', '{"owned":true}')
        thread = self.store._checkpoint_job['thread']
        try:
            self.assertTrue(entered.wait(2))
            self.assertFalse(notified.is_set(), 'A ready signal cannot precede the actual result')
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', started['job'])['status'], 'PENDING')
            release.set()
            self.assertTrue(notified.wait(2), 'The completed owned job must notify its exact ID')
            thread.join(2)
            self.assertFalse(thread.is_alive(), 'Callback reentry must not deadlock behind the checkpoint lock')
            self.assertEqual(observed, [{'identifier': started['job'], 'unlocked': True,
                                        'result': expected, 'payload': None,
                                        'poll': {'status': 'PENDING', 'schema': started['schema'], 'job': started['job']}}])
            self.assertEqual(self.wait_result(started), expected, 'Only the existing final poll consumes the receipt')
            self.assertEqual(calls, [('model-geometric-checkpoint', '{"owned":true}')])
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', started['job'])['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
        finally:
            release.set()
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))

    def test_ready_callback_failure_preserves_the_original_poll_receipt_without_replaying_work(self):
        callbacks, calls = [], []

        def ready(identifier):
            callbacks.append(identifier)
            raise RuntimeError('Owned destroyed signal receiver')

        self.store = CloudStore(self.root, checkpoint_ready=ready)
        expected = {'status': 'ERROR', 'error': 'OWNED_ATOMIC_WRITE_FAILURE'}
        self.store._model_store = type('OwnedBackend', (), {
            'request': staticmethod(lambda action, payload: calls.append((action, payload)) or expected)})()
        started = self.store.request('model-geometric-checkpoint-start', '{}')
        try:
            self.assertEqual(self.wait_result(started), expected)
            self.assertEqual(callbacks, [started['job']])
            self.assertEqual(calls, [('model-geometric-checkpoint', '{}')])
            self.assertEqual(self.store.request('model-geometric-checkpoint-poll', started['job'])['error'],
                             'MODEL_CHECKPOINT_JOB_UNKNOWN')
            self.assertEqual(calls, [('model-geometric-checkpoint', '{}')])
        finally:
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))

    def test_closing_while_write_is_in_flight_suppresses_late_ready_without_undo_or_retry(self):
        entered, release = threading.Event(), threading.Event()
        callbacks, calls = [], []

        def backend(action, payload):
            calls.append((action, payload))
            entered.set()
            if not release.wait(3):
                raise RuntimeError('Owned checkpoint gate expired')
            return {'status': 'PASS', 'bytes': 23}

        self.store = CloudStore(self.root, checkpoint_ready=callbacks.append)
        self.store._model_store = type('OwnedBackend', (), {'request': staticmethod(backend)})()
        started = self.store.request('model-geometric-checkpoint-start', '{}')
        try:
            self.assertTrue(entered.wait(2))
            self.assertFalse(self.store.close_checkpoint_jobs())
            self.assertEqual(callbacks, [])
            release.set()
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))
            self.assertEqual(callbacks, [], 'Closed panes must not be awakened by an old write')
            self.assertEqual(self.wait_result(started), {'status': 'PASS', 'bytes': 23})
            self.assertEqual(self.store.request('model-geometric-checkpoint-start', '{}')['error'],
                             'MODEL_CHECKPOINT_JOB_CLOSED')
            self.assertEqual(calls, [('model-geometric-checkpoint', '{}')], 'An indeterminate accepted write is never replayed')
        finally:
            release.set()
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))

    def test_actual_checkpoint_atomic_success_failure_and_legacy_load_are_unchanged(self):
        from backend import game_engine_model_store as models
        from tests.test_game_engine_model_store import volume_fixture
        before, after = volume_fixture(cells={79: 1}), volume_fixture(cells={79: 2})
        def payload(raw):
            return json.dumps({'file': base64.b64encode(raw).decode('ascii')})
        try:
            first = self.wait_result(self.store.request('model-geometric-checkpoint-start', payload(before)))
            self.assertEqual(first['status'], 'PASS', first)
            path = self.store._model_store.root / (models.GEOMETRIC_CHECKPOINT_ID + '.ggmodel')
            self.assertEqual(path.read_bytes(), before)
            with patch.object(models, 'atomic_replace', side_effect=OSError('owned fixture atomic failure')):
                failed = self.wait_result(self.store.request('model-geometric-checkpoint-start', payload(after)))
            self.assertEqual(failed, {'status': 'ERROR', 'error': 'MODEL_STORE_IO_OR_FORMAT_ERROR'})
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(any(models._TEMPORARY.fullmatch(item.name) for item in path.parent.iterdir()))
            second = self.wait_result(self.store.request('model-geometric-checkpoint-start', payload(after)))
            self.assertEqual(second['status'], 'PASS', second)
            loaded = self.store.request('model-load', models.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']), after)
            invalid = self.wait_result(self.store.request('model-geometric-checkpoint-start', 'not json'))
            self.assertEqual(invalid['error'], 'MODEL_SAVE_JSON_INVALID')
            self.assertEqual(path.read_bytes(), after)
        finally:
            self.assertTrue(self.store.close_checkpoint_jobs(wait=True, timeout=3))


if __name__ == "__main__":
    unittest.main()
