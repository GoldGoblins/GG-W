"""Real import-free Node/Wasm byte flow; all fixtures and scratch are owned."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))
from backend import qip_lab
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget


def leb(value, *, signed=False):
    result = bytearray()
    while True:
        byte = value & 127
        value >>= 7
        done = ((value == 0 and not byte & 64) or (value == -1 and byte & 64)) if signed else value == 0
        result.append(byte if done else byte | 128)
        if done:
            return bytes(result)


def section(kind, data):
    return bytes([kind]) + leb(len(data)) + data


def wasm(*, xor=0, output_length=None, input_cap=None, imports=False, loop=False, tag=b"fixture"):
    """Build the same language-neutral render(i32)->i64 ABI, without a compiler."""
    types = section(1, b"\x01\x60\x01\x7f\x01\x7e")
    imported = section(2, b"\x01\x03env\x05clock\x00\x00") if imports else b""
    functions = section(3, b"\x01\x00")
    pages = max(1, ((output_length or 0) + 65535) // 65536)
    memory = section(5, b"\x01\x00" + leb(pages))
    globals_ = (section(6, b"\x01\x7f\x00\x41" + leb(input_cap, signed=True) + b"\x0b")
                if input_cap is not None else b"")
    exports = b"\x06memory\x02\x00\x06render\x00" + leb(1 if imports else 0)
    if input_cap is not None:
        exports += b"\x0einput_utf8_cap\x03\x00"
    exports = section(7, leb(3 if input_cap is not None else 2) + exports)
    instructions = b""
    if loop:
        instructions += b"\x03\x40\x0c\x00\x0b"
    if xor:
        instructions += b"\x41\x00\x41\x00\x2d\x00\x00\x41" + leb(xor, signed=True) + b"\x73\x3a\x00\x00"
    instructions += (b"\x42" + leb(output_length, signed=True)
                     if output_length is not None else b"\x20\x00\xad")
    body = b"\x00" + instructions + b"\x0b"
    code = section(10, b"\x01" + leb(len(body)) + body)
    return b"\x00asm\x01\x00\x00\x00" + types + imported + functions + memory + globals_ + exports + code + section(0, b"\x03tag" + tag)


@unittest.skipUnless(shutil.which("node"), "Installed Node runtime required for actual Wasm fixtures")
class QipPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gg-qip-pipeline-")
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path
        temporary_root = patch.object(tempfile, "tempdir", str(self.root))
        temporary_root.start()
        self.addCleanup(temporary_root.stop)
        self.one = self.root / "one.wasm"
        self.two = self.root / "two.wasm"
        self.one.write_bytes(wasm(xor=1, tag=b"one"))
        self.two.write_bytes(wasm(xor=2, tag=b"two"))

    def spec(self, data=b"\xff\x00\x80hello"):
        return {
            "schema": qip_lab.PIPELINE_SCHEMA,
            "input": {"bytes_base64": base64.b64encode(data).decode(), "mime": "application/octet-stream"},
            "steps": [{"path": str(path), "input_mime": "application/octet-stream",
                       "output_mime": "application/octet-stream"} for path in (self.one, self.two)],
        }

    @staticmethod
    def output(result):
        return base64.b64decode(result["output_base64"], validate=True)

    def test_non_utf8_bytes_echo_without_a_text_roundtrip(self):
        self.one.write_bytes(wasm())
        data = b"\xff\x00\x80\xc0\xaf\xfe"
        result = qip_lab.run_bytes(str(self.one), data, input_mime="application/octet-stream",
                                   output_mime="application/octet-stream")
        self.assertEqual(result["state"], "DONE", result)
        self.assertEqual(self.output(result), data)
        self.assertNotIn("output_text", result)
        self.assertEqual(result["budget"]["max_input_bytes"], 65536)
        self.assertEqual(result["budget"]["max_output_bytes"], 1048576)
        self.assertLessEqual(result["budget"]["timeout_seconds"], 4)
        self.assertTrue(result["deterministic"])
        text = qip_lab.run_file(str(self.one), "\u00e5\u00e4\u00f6")
        self.assertEqual(text["output_text"], "\u00e5\u00e4\u00f6")

    def test_two_stages_use_the_previous_bytes_and_keep_distinct_revisions(self):
        data = b"\xff\x00\x80hello"
        result = qip_lab.run_pipeline(self.spec(data))
        self.assertEqual(result["state"], "DONE", result)
        self.assertEqual(self.output(result["steps"][0]), b"\xfe" + data[1:])
        self.assertEqual(self.output(result), b"\xfc" + data[1:])
        self.assertEqual(result["steps"][1]["input_bytes"], len(data))
        self.assertNotEqual(result["steps"][0]["component_revision"], result["steps"][1]["component_revision"])
        self.assertEqual(result["output_mime"], "application/octet-stream")

    def test_all_inspected_module_snapshots_are_the_actual_executed_revisions(self):
        first_bytes, second_bytes = self.one.read_bytes(), self.two.read_bytes()
        execute = qip_lab._run_prepared
        replaced = False

        def replace_then_run(module_bytes, data, inspection, **kwargs):
            nonlocal replaced
            self.assertEqual(hashlib.sha256(module_bytes).hexdigest(), inspection["component_revision"])
            if not replaced:
                replaced = True
                self.one.write_bytes(b"replaced after validation")
                self.two.write_bytes(b"replaced after validation")
            return execute(module_bytes, data, inspection, **kwargs)

        with patch.object(qip_lab, "_run_prepared", side_effect=replace_then_run):
            result = qip_lab.run_pipeline(self.spec())
        self.assertEqual(result["state"], "DONE", result)
        self.assertEqual(self.output(result)[0], 252)
        for record, snapshot in zip(result["steps"], (first_bytes, second_bytes)):
            self.assertEqual(record["component_revision"], hashlib.sha256(snapshot).hexdigest())

    def test_revision_pin_rejects_replaced_components_before_any_execution(self):
        spec = self.spec()
        revision = qip_lab.inspect_file(str(self.two))["component_revision"]
        spec["steps"][1]["revision"] = revision
        self.two.write_bytes(wasm(xor=2, tag=b"new-revision"))
        self.assertNotEqual(qip_lab.inspect_file(str(self.two))["component_revision"], revision)
        with patch.object(qip_lab, "run_bounded", side_effect=AssertionError("Unvalidated pipeline executed")):
            result = qip_lab.run_pipeline(spec)
        self.assertEqual(result["reason"], "QIP_REVISION_MISMATCH")
        self.assertEqual(result["steps"], [])

    def test_whole_spec_is_validated_before_selected_reads_or_execution(self):
        variants = []
        value = self.spec(); value["steps"][1]["input_mime"] = "text/plain"; variants.append(value)
        value = self.spec(); value["steps"][1]["parameters"] = {"env": {"X": "value"}}; variants.append(value)
        value = self.spec(); value["steps"] *= 5; variants.append(value)
        value = self.spec(); value["steps"] = value["steps"][:1]; variants.append(value)
        value = self.spec(); value["parameters"] = {"timeout_seconds": float("nan")}; variants.append(value)
        value = self.spec(); value["parameters"] = {"timeout_seconds": 10 ** 400}; variants.append(value)
        value = self.spec(); value["input"]["bytes_base64"] = "not base64"; variants.append(value)
        for spec in variants:
            with self.subTest(spec=spec), patch.object(qip_lab, "_read_module", side_effect=AssertionError("Premature file read")):
                result = qip_lab.run_pipeline(spec)
                self.assertEqual(result["state"], "BLOCKED")
                self.assertEqual(result["steps"], [])

    def test_imported_host_function_in_last_stage_blocks_the_entire_chain(self):
        self.two.write_bytes(wasm(imports=True))
        with patch.object(qip_lab, "run_bounded", side_effect=AssertionError("Host-importing pipeline executed")):
            result = qip_lab.run_pipeline(self.spec())
        self.assertEqual(result["reason"], "QIP_HOST_IMPORTS")
        self.assertEqual(result["failed_step"], 2)
        self.assertEqual(result["steps"], [])

    def test_input_module_and_intermediate_output_caps_are_enforced(self):
        with patch.object(qip_lab, "run_bounded", side_effect=AssertionError("Oversized input executed")):
            result = qip_lab.run_bytes(str(self.one), b"x" * (qip_lab.MAX_INPUT_BYTES + 1))
        self.assertEqual(result["reason"], "QIP_INPUT_TOO_LARGE")
        self.one.write_bytes(wasm(input_cap=2))
        self.assertEqual(qip_lab.run_bytes(str(self.one), b"abc")["reason"], "QIP_INPUT_TOO_LARGE")
        self.one.write_bytes(wasm(output_length=qip_lab.MAX_OUTPUT_BYTES + 1))
        self.assertEqual(qip_lab.run_bytes(str(self.one), b"")["reason"], "QIP_OUTPUT_LIMIT")
        self.one.write_bytes(wasm(output_length=qip_lab.MAX_INPUT_BYTES + 1))
        with patch.object(qip_lab, "run_bounded", wraps=qip_lab.run_bounded) as runtime:
            result = qip_lab.run_pipeline(self.spec())
        self.assertEqual(result["reason"], "QIP_OUTPUT_LIMIT")
        self.assertEqual(runtime.call_count, 1, "Output that cannot be an input reached another module")

    def test_actual_node_cancellation_and_shared_pipeline_deadline(self):
        self.one.write_bytes(wasm(loop=True))
        stopped = threading.Event()
        timer = None
        execute = qip_lab.run_bounded

        def arm_cancel(*args, **kwargs):
            nonlocal timer
            timer = threading.Timer(.15, stopped.set)
            timer.start()
            return execute(*args, **kwargs)

        try:
            with patch.object(qip_lab, "run_bounded", side_effect=arm_cancel) as runtime:
                result = qip_lab.run_bytes(str(self.one), b"", cancelled=stopped.is_set)
            self.assertEqual(runtime.call_count, 1)
            self.assertEqual(result["state"], "CANCELLED", result)
        finally:
            if timer:
                timer.cancel(); timer.join(1)
        self.one.write_bytes(wasm())
        self.two.write_bytes(wasm(loop=True))
        spec = self.spec(); spec["parameters"] = {"timeout_seconds": .35}
        began = time.monotonic()
        result = qip_lab.run_pipeline(spec)
        self.assertEqual(result["state"], "TIMEOUT", result)
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual(result["steps"][0]["state"], "DONE")
        self.assertLess(result["steps"][1]["budget"]["timeout_seconds"], .35)

    def test_product_cli_inspect_run_and_pipeline_use_json_specs(self):
        self.one.write_bytes(wasm())
        payload = b"\xff\x00\x80"
        single = {"schema": qip_lab.RUN_SPEC_SCHEMA, "path": str(self.one),
                  "input": {"bytes_base64": base64.b64encode(payload).decode()}}
        spec_path = self.root / "owned-spec.json"
        for command, spec in (("inspect", None), ("run", single), ("pipeline", self.spec(payload))):
            if spec:
                spec_path.write_text(json.dumps(spec), encoding="utf-8")
            argv = [sys.executable, "-X", "utf8", "-B", "-m", "backend.qip_lab", command]
            argv += [str(self.one)] if command == "inspect" else ["--spec", str(spec_path)]
            code, stdout, stderr, trigger = run_bounded(argv, cwd=PROJECT, timeout=8, max_output_bytes=32768,
                                                       env={"TEMP": str(self.root), "TMP": str(self.root)})
            self.assertEqual((code, trigger), (0, "NONE"), stderr.decode("utf-8", "replace"))
            result = json.loads(stdout)
            self.assertEqual(result["state"], "READY" if command == "inspect" else "DONE", result)
            if command == "run":
                self.assertEqual(self.output(result), payload)
        self.budget.check_budget()


if __name__ == "__main__":
    unittest.main()
