"""Disposable public carrier files; no real devices, SDK, keys or networking.

The reproducible PUBLIC fixture signer is for verification data only. Scratch
has an explicit ArtifactBudget, automatic cleanup and no retained payloads.
"""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from backend import application_paths
from backend import gg_carrier_cli as cli
from backend import gg_transaction_carrier as codec
from backend import terminal_cli
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget
from tests.test_protocol_integrated_profiles import originals, public_protocol_pin


class CarrierCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pin = public_protocol_pin()
        cls.original = originals(cls.pin, count=1)

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        outer = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix="gg-carrier-cli-")))
        budget = self.stack.enter_context(ArtifactBudget(outer))
        self.root = budget.path
        self.pin_path = self.root / "pin.json"
        self.pin_path.write_bytes(pack(self.pin))
        self.source = self.root / "public-original.json"
        self.source.write_bytes(self.original)
        # Any unintended SDK process or connection fails the offline fixture.
        self.stack.enter_context(patch.object(socket, "socket", side_effect=AssertionError("No carrier socket")))
        self.stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("No carrier connection")))
        self.stack.enter_context(patch.object(subprocess, "Popen", side_effect=AssertionError("No carrier process")))

    def invoke(self, arguments, incoming=b""):
        stdout, stderr = io.BytesIO(), io.StringIO()
        result = cli.main(arguments, stdin=io.BytesIO(incoming), stdout=stdout, stderr=stderr)
        status = json.loads(stderr.getvalue()) if stderr.getvalue() else None
        return result, stdout.getvalue(), status

    def arguments(self, action, source, target, *extra):
        return [action, "--pin", str(self.pin_path), "--input", str(source), "--output", str(target), *extra]

    def test_text_files_roundtrip_preserves_original_and_outputs_status_only_on_stderr(self):
        target, recovered = self.root / "packets.txt", self.root / "recovered.json"
        result, stdout, report = self.invoke(self.arguments("pack", self.source, target, "--kind", "payment"))
        self.assertEqual((result, stdout, report["state"]), (0, b"", "PACKED"))
        self.assertFalse(report["execution_asserted"])
        self.assertEqual(len(target.read_bytes().splitlines()[0]), 132)
        result, stdout, report = self.invoke(self.arguments("unpack", target, recovered))
        self.assertEqual((result, stdout, report["state"]), (0, b"", "REASSEMBLED"))
        self.assertEqual(report["authentication"], "ACCOUNT_SIGNATURE")
        self.assertFalse(report["execution_asserted"])
        self.assertEqual(recovered.read_bytes(), self.original)
        self.assertNotIn("raw", report)
        if os.name != "nt":
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_explicit_binary_stdio_roundtrip_does_not_mix_json_into_payload(self):
        result, wire, report = self.invoke(self.arguments("pack", "-", "-", "--kind", "payment",
                                             "--format", "binary", "--mtu", "64"), self.original)
        self.assertEqual(result, 0)
        self.assertEqual(struct.unpack_from("!H", wire)[0], 64)
        self.assertEqual(wire[2:5], b"GG2")
        self.assertEqual(report["state"], "PACKED")
        result, recovered, report = self.invoke(self.arguments("unpack", "-", "-", "--format", "binary"), wire)
        self.assertEqual((result, recovered, report["state"]), (0, self.original, "REASSEMBLED"))

    def test_loss_returns_incomplete_without_creating_output(self):
        packets = codec.encode_frames("PAYMENT_ORIGINAL", self.original, self.pin, text=True)
        target = self.root / "must-not-exist.json"
        raw = ("\n".join(packets[:-1]) + "\n").encode("ascii")
        result, stdout, report = self.invoke(self.arguments("unpack", "-", target), raw)
        self.assertEqual((result, stdout, report["state"]), (3, b"", "INCOMPLETE"))
        self.assertFalse(target.exists())
        self.assertFalse(report["execution_asserted"])

    def test_binary_truncation_invalid_lengths_and_extra_bytes_are_rejected(self):
        frames = codec.encode_frames("PAYMENT_ORIGINAL", self.original, self.pin)
        valid = cli._encode_packets(frames, False)
        cases = (valid[:-1], valid + b"x", b"\x00\x00", b"\x02\x01" + b"x" * 513,
                 struct.pack("!H", 51) + b"x" * 51)
        for index, raw in enumerate(cases):
            with self.subTest(index=index):
                target = self.root / ("invalid-" + str(index))
                result, stdout, report = self.invoke(self.arguments("unpack", "-", target, "--format", "binary"), raw)
                self.assertEqual((result, stdout, report["state"]), (1, b"", "ERROR"))
                self.assertFalse(target.exists())

    def test_packet_count_and_input_byte_limits_reject_before_reassembly_or_output(self):
        packet = codec.encode_frames("PAYMENT_ORIGINAL", self.original, self.pin)[0]
        too_many = (struct.pack("!H", len(packet)) + packet) * (cli.MAX_FRAMES + 1)
        for index, raw in enumerate((too_many, b"x" * (cli.MAX_WIRE_BYTES + 1))):
            target = self.root / ("over-limit-" + str(index))
            with patch.object(codec, "reassemble_frames", side_effect=AssertionError("Reject before reassembly")):
                result, stdout, report = self.invoke(self.arguments("unpack", "-", target, "--format", "binary"), raw)
            self.assertEqual((result, stdout, report["state"]), (1, b"", "ERROR"))
            self.assertFalse(target.exists())

    def test_arbitrary_private_or_oversized_public_inputs_never_create_output(self):
        inputs = (b'{"private_key":"PUBLIC-disposable-not-a-real-key"}',
                  b"x" * (cli.MAX_PUBLIC_BYTES + 1), b"")
        for index, raw in enumerate(inputs):
            target = self.root / ("unaccepted-" + str(index))
            result, stdout, report = self.invoke(self.arguments("pack", "-", target, "--kind", "payment"), raw)
            self.assertEqual((result, stdout, report["state"]), (1, b"", "ERROR"))
            self.assertFalse(target.exists())
            self.assertNotIn("PUBLIC-disposable", json.dumps(report))

    def test_structural_sdk_proof_stays_unverified_after_roundtrip(self):
        proof = {"schema": "gg.consensus.proof.v1", **deepcopy(self.pin),
                 "state": {"height": 1, "state_root": "a" * 64},
                 "signed_header": {"header": {"height": "2"}, "commit": {"height": "2"}}}
        raw = pack(proof)
        result, wire, _ = self.invoke(self.arguments("pack", "-", "-", "--kind", "proof"), raw)
        self.assertEqual(result, 0)
        result, recovered, report = self.invoke(self.arguments("unpack", "-", "-"), wire)
        self.assertEqual((result, recovered, report["authentication"]), (0, raw, "UNVERIFIED"))
        self.assertFalse(report["proof_verified"])
        self.assertFalse(report["execution_asserted"])

    def test_exclusive_output_and_protected_input_output_guards(self):
        existing = self.root / "existing.txt"
        existing.write_bytes(b"PUBLIC-existing")
        result, _, report = self.invoke(self.arguments("pack", self.source, existing, "--kind", "payment"))
        self.assertEqual((result, report["error"]), (1, "GG_CARRIER_OUTPUT_EXISTS"))
        self.assertEqual(existing.read_bytes(), b"PUBLIC-existing")
        private = self.root / "protected"
        exports = private / "dagoblin-local-testnet/public"
        exports.mkdir(parents=True)
        public_pin = exports / "pin.json"
        public_pin.write_bytes(pack(self.pin))
        secret_pin = private / "profile.json"
        secret_pin.write_bytes(pack(self.pin))
        with patch.object(application_paths, "DATA_ROOT", private):
            self.assertEqual(cli._read(str(public_pin), cli.MAX_PUBLIC_BYTES, io.BytesIO()), pack(self.pin))
            for value, output in ((secret_pin, False), (exports / "new.json", True)):
                with self.subTest(output=output), self.assertRaisesRegex(ValueError, "PROTECTED_PATH"):
                    cli._path(str(value), output=output)
        for path in (r"\\server\share\public.json", "//server/share/public.json"):
            with self.assertRaisesRegex(ValueError, "PUBLIC_PATH"):
                cli._path(path)
        with patch.object(cli, "is_link", return_value=True):
            with self.assertRaisesRegex(ValueError, "PROTECTED_PATH"):
                cli._path(str(self.source))

    def test_hardlinks_and_nonregular_input_are_rejected(self):
        linked = self.root / "hardlink.json"
        try:
            os.link(self.source, linked)
            with self.assertRaisesRegex(ValueError, "PUBLIC_FILE_TYPE"):
                cli._read(str(linked), cli.MAX_PUBLIC_BYTES, io.BytesIO())
        finally:
            if linked.exists():
                linked.unlink()
        result, stdout, report = self.invoke(self.arguments("pack", self.root, "-", "--kind", "payment"))
        self.assertEqual((result, stdout, report["state"]), (1, b"", "ERROR"))

    def test_argument_errors_do_not_echo_payload_and_pin_cannot_arrive_on_carrier_stdin(self):
        secret_marker = "PUBLIC-argument-must-not-be-echoed"
        result, stdout, report = self.invoke(["pack", "--kind", secret_marker])
        self.assertEqual((result, stdout, report["error"]), (1, b"", "GG_CARRIER_ARGUMENTS"))
        self.assertNotIn(secret_marker, json.dumps(report))
        arguments = self.arguments("pack", "-", "-", "--kind", "payment")
        arguments[arguments.index("--pin") + 1] = "-"
        self.assertEqual(self.invoke(arguments, self.original)[2]["error"], "GG_CARRIER_LOCAL_PIN_REQUIRED")

    def test_terminal_carrier_branch_precedes_service_creation_and_rejects_other_modes(self):
        report = {"state": "DISCOVERY_ONLY", "carriers": [], "connected": False}
        factory = Mock(side_effect=AssertionError("No terminal service"))
        with patch("backend.gg_carrier_discovery.discover", return_value=report), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(terminal_cli.main(["--carrier", "discover"], service_factory=factory), 0)
        self.assertEqual(json.loads(output.getvalue()), report)
        for prefix in (["--json"], ["--check"], ["--command", "protocol.run path=PUBLIC"],
                       ["--width", "81"], ["--validator-create", "PUBLIC"]):
            with self.subTest(prefix=prefix), redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(terminal_cli.main([*prefix, "--carrier", "discover"], service_factory=factory), 1)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(json.loads(errors.getvalue())["error"], "GG_CARRIER_ARGUMENT_CONFLICT")
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
