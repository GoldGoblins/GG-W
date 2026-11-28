"""Stateless public-file carrier tools; no service, signing or device actions.

Text is one canonical GG2 packet per line. Binary uses a two-byte unsigned
big-endian packet length followed by that packet. These are local encodings,
not hardware connections, financial admission or SDK execution receipts.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys

from backend.platform_files import is_link, secure_open, sync_directory

MAX_PUBLIC_BYTES = 256 * 1024
MAX_WIRE_BYTES = 4 * 1024 * 1024
MAX_FRAMES = 32768
MIN_PACKET_BYTES = 52  # Existing GG2 header (51 bytes), then nonempty payload.
MAX_PACKET_BYTES = 512
KINDS = {"payment": "PAYMENT_ORIGINAL", "operation": "OPERATION_AUTHORIZATION", "proof": "SDK_PROOF"}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default error includes supplied arguments and paths.
        raise ValueError("GG_CARRIER_ARGUMENTS")


def _parser():
    parser = _Parser(prog="gg-cli.py --carrier", allow_abbrev=False,
                     description="Offline public carrier files; no transmission or submission.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    commands.add_parser("discover", allow_abbrev=False,
                        help="Passively list presence and unverified connection plans.")
    for command in ("pack", "unpack"):
        child = commands.add_parser(command, allow_abbrev=False)
        child.add_argument("--pin", required=True, metavar="LOCAL_PIN",
                           help="Independently trusted, canonical public pin file.")
        child.add_argument("--input", required=True, metavar="PUBLIC_FILE|-")
        child.add_argument("--output", required=True, metavar="NEW_FILE|-")
        child.add_argument("--format", choices=("text", "binary"), default="text")
        if command == "pack":
            child.add_argument("--kind", choices=tuple(KINDS), required=True)
            child.add_argument("--mtu", type=int, default=96)
    return parser


def _protected_roots():
    # Derive the same roots without importing a profile, controller or app.
    from backend.application_paths import DATA_HOME, DATA_ROOT, STATE_ROOT
    return (Path(DATA_HOME).expanduser().resolve() / "goldgoblins",
            Path(DATA_ROOT).expanduser().resolve(), Path(STATE_ROOT).expanduser().resolve())


def _path(value, *, output=False):
    if (type(value) is not str or not 0 < len(value) <= 4096 or "\x00" in value
            or value.startswith(("\\\\", "//"))):
        raise ValueError("GG_CARRIER_PUBLIC_PATH")
    target = Path(value).absolute()
    if (str(target).startswith(("\\\\", "//"))
            or any(is_link(item) for item in (target, *target.parents))):
        raise ValueError("GG_CARRIER_PROTECTED_PATH")
    from backend.application_paths import DATA_ROOT
    resolved = target.resolve()
    public_exports = Path(DATA_ROOT).expanduser().resolve() / "dagoblin-local-testnet/public"
    if (any(resolved.is_relative_to(root) for root in _protected_roots())
            and (output or not resolved.is_relative_to(public_exports))):
        raise ValueError("GG_CARRIER_PROTECTED_PATH")
    # Windows alternate streams are not independent regular public files.
    if any(":" in part for part in target.parts[1:]):
        raise ValueError("GG_CARRIER_PUBLIC_PATH")
    return target


def _read(value, maximum, stdin):
    if value == "-":
        stream = getattr(stdin, "buffer", stdin)
        if getattr(stdin, "isatty", lambda: False)():
            raise ValueError("GG_CARRIER_PIPE_REQUIRED")
        raw = stream.read(maximum + 1)
    else:
        target = _path(value)
        with os.fdopen(secure_open(target, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("GG_CARRIER_PUBLIC_FILE_TYPE")
            if not 0 <= info.st_size <= maximum:
                raise ValueError("GG_CARRIER_INPUT_LIMIT")
            raw = stream.read(maximum + 1)
    if type(raw) is not bytes:
        raise ValueError("GG_CARRIER_BINARY_STREAM_REQUIRED")
    if len(raw) > maximum:
        raise ValueError("GG_CARRIER_INPUT_LIMIT")
    return raw


def _write(value, raw, stdout):
    if value == "-":
        stream = getattr(stdout, "buffer", stdout)
        try:
            stream.write(raw)
            stream.flush()
        except TypeError:
            raise ValueError("GG_CARRIER_BINARY_STREAM_REQUIRED") from None
        return
    target = _path(value, output=True)
    try:
        descriptor = secure_open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise ValueError("GG_CARRIER_OUTPUT_EXISTS") from None
    with os.fdopen(descriptor, "wb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("GG_CARRIER_PUBLIC_FILE_TYPE")
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(target.parent)


def _encode_packets(frames, text):
    if not 0 < len(frames) <= MAX_FRAMES:
        raise ValueError("GG_CARRIER_INPUT_FRAME_LIMIT")
    if text:
        raw = ("\n".join(frames) + "\n").encode("ascii")
    else:
        if any(type(packet) is not bytes or not MIN_PACKET_BYTES <= len(packet) <= MAX_PACKET_BYTES
               for packet in frames):
            raise ValueError("GG_CARRIER_BINARY_FRAME")
        raw = b"".join(struct.pack("!H", len(packet)) + packet for packet in frames)
    if len(raw) > MAX_WIRE_BYTES:
        raise ValueError("GG_CARRIER_INPUT_LIMIT")
    return raw


def _decode_packets(raw, text, codec):
    if len(raw) > MAX_WIRE_BYTES:
        raise ValueError("GG_CARRIER_INPUT_LIMIT")
    frames = []
    if text:
        try:
            lines = raw.decode("ascii").split("\n") if raw else []
        except UnicodeError:
            raise ValueError("GG_CARRIER_TEXT_FRAME") from None
        if lines and lines[-1] == "":
            lines.pop()
        if len(lines) > MAX_FRAMES:
            raise ValueError("GG_CARRIER_INPUT_FRAME_LIMIT")
        for line in lines:
            # The codec enforces canonical prefix, base64, length and GG2 magic.
            frames.append(codec.frame_from_text(line[:-1] if line.endswith("\r") else line))
    else:
        offset = 0
        while offset < len(raw):
            if len(frames) >= MAX_FRAMES:
                raise ValueError("GG_CARRIER_INPUT_FRAME_LIMIT")
            if len(raw) - offset < 2:
                raise ValueError("GG_CARRIER_BINARY_TRUNCATED")
            size = struct.unpack_from("!H", raw, offset)[0]
            offset += 2
            if not MIN_PACKET_BYTES <= size <= MAX_PACKET_BYTES:
                raise ValueError("GG_CARRIER_BINARY_FRAME")
            if len(raw) - offset < size:
                raise ValueError("GG_CARRIER_BINARY_TRUNCATED")
            frames.append(raw[offset:offset + size])
            offset += size
    return frames


def _status(value, stderr):
    print(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False), file=stderr)


def main(argv=None, *, stdin=None, stdout=None, stderr=None):
    """Return 0 on local success, 3 on incomplete frames, 1 on rejected input."""
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        args = _parser().parse_args(argv)
        if args.command == "discover":
            from backend.gg_carrier_discovery import discover
            print(json.dumps(discover(), sort_keys=True, allow_nan=False), file=stdout)
            return 0
        if args.pin == "-":
            raise ValueError("GG_CARRIER_LOCAL_PIN_REQUIRED")
        if args.command == "pack" and not 64 <= args.mtu <= 512:
            raise ValueError("GG_CARRIER_MTU")
        from backend import gg_transaction_carrier as codec
        from backend.gg_node_store import unpack
        pin = unpack(_read(args.pin, MAX_PUBLIC_BYTES, stdin))
        raw = _read(args.input, MAX_PUBLIC_BYTES if args.command == "pack" else MAX_WIRE_BYTES, stdin)
        if args.command == "pack":
            frames = codec.encode_frames(KINDS[args.kind], raw, pin, mtu=args.mtu, text=args.format == "text")
            wire = _encode_packets(frames, args.format == "text")
            _write(args.output, wire, stdout)
            _status({"state": "PACKED", "kind": KINDS[args.kind], "frames": len(frames),
                     "bytes": len(wire), "public_only": True, "execution_asserted": False}, stderr)
            return 0
        frames = _decode_packets(raw, args.format == "text", codec)
        result = codec.reassemble_frames(frames, pin)
        report = {key: result[key] for key in ("state", "kind", "authentication", "proof_verified", "reason")
                  if key in result}
        report.update(public_only=True, execution_asserted=False)
        if result.get("state") != "REASSEMBLED":
            _status(report, stderr)
            return 3 if result.get("state") == "INCOMPLETE" else 1
        _write(args.output, result["raw"], stdout)
        _status(report, stderr)
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
        code = str(error)
        if not re.fullmatch(r"GG_[A-Z0-9_]{1,90}", code):
            code = "GG_CARRIER_OPERATION_FAILED"
        _status({"state": "ERROR", "error": code, "execution_asserted": False}, stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
