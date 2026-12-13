"""Local-only QIP/WASM inspection and execution boundary.

QIP's useful property for GG AI Desktop is the narrow component boundary:
explicit bytes in, explicit bytes out, and no host imports.  This module
implements the first native desktop slice without adding a WASM dependency:
it parses the module header/sections itself and, when Node is available, runs
only import-free modules exposing the QIP-style ``render`` ABI.  It never
downloads a module, grants host imports, or writes the selected file.
"""

from __future__ import annotations

import base64
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
import threading
import uuid
import sys
from collections import OrderedDict
from typing import Any
from urllib.parse import unquote, urlparse
from backend.platform_support import local_file_path
from backend.platform_process import run_bounded
from backend.platform_files import NONBLOCK, secure_open, set_private_mode


SCHEMA = "gg.qip.wasm-lab.v1"
PIPELINE_SCHEMA = "gg.qip.pipeline.v1"
RUN_SPEC_SCHEMA = "gg.qip.run.v1"
MAX_MODULE_BYTES = 1_048_576
MAX_MEMORY_PAGES = 2048  # 128 MiB, matching the QIP debugger boundary.
MAX_TABLE_ENTRIES = 4096
MAX_INPUT_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 1 * 1024 * 1024
RUN_TIMEOUT_SECONDS = 4.0
MAX_PIPELINE_STEPS = 8
MAX_PIPELINE_SECONDS = RUN_TIMEOUT_SECONDS * MAX_PIPELINE_STEPS
MAX_SPEC_BYTES = 256 * 1024
_MIME = re.compile(r"^[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+$", re.ASCII)
_REVISION = re.compile(r"^[0-9a-f]{64}$", re.ASCII)
_JOBS = OrderedDict()
_JOBS_LOCK = threading.Lock()


class WasmFormatError(ValueError):
    pass


def _path_from_url(raw: str | os.PathLike[str]) -> Path:
    value = str(raw or "").strip()
    if value.startswith("file:"):
        parsed = urlparse(value)
        if parsed.scheme != "file" or parsed.netloc not in ('', 'localhost') or parsed.query or parsed.fragment:
            raise WasmFormatError("QIP_FILE_SCHEME")
        value = str(local_file_path(value))
    if os.name == 'nt' and value.startswith(('\\\\', '//')):
        raise WasmFormatError('QIP_LOCAL_FILE_REQUIRED')
    path = Path(value).expanduser()
    try:
        path = path.resolve(strict=True)
    except OSError as exc:
        raise WasmFormatError("QIP_FILE_NOT_FOUND") from exc
    if not path.is_file():
        raise WasmFormatError("QIP_FILE_NOT_FOUND")
    return path


def _read_module(raw_path: str) -> tuple[Path, bytes]:
    path = _path_from_url(raw_path)
    if path.suffix.lower() != ".wasm":
        raise WasmFormatError("QIP_EXPECTED_WASM")
    with os.fdopen(secure_open(path, os.O_RDONLY | NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise WasmFormatError("QIP_FILE_NOT_FOUND")
        if before.st_size > MAX_MODULE_BYTES:
            raise WasmFormatError("QIP_MODULE_TOO_LARGE")
        data = stream.read(MAX_MODULE_BYTES + 1)
        after = os.fstat(stream.fileno())
        if len(data) > MAX_MODULE_BYTES:
            raise WasmFormatError("QIP_MODULE_TOO_LARGE")
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise WasmFormatError("QIP_FILE_CHANGED_DURING_INSPECTION")
    return path, data


def _u32(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while offset < len(data) and shift <= 35:
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
    raise WasmFormatError("QIP_BAD_LEB")


def _string(data: bytes, offset: int) -> tuple[str, int]:
    size, offset = _u32(data, offset)
    end = offset + size
    if end > len(data):
        raise WasmFormatError("QIP_TRUNCATED_STRING")
    return data[offset:end].decode("utf-8", errors="replace"), end


def _limits(data: bytes, offset: int) -> tuple[dict[str, Any], int]:
    flags, offset = _u32(data, offset)
    minimum, offset = _u32(data, offset)
    maximum: int | None = None
    if flags & 0x01:
        maximum, offset = _u32(data, offset)
    return {
        "min": minimum,
        "max": maximum,
        "shared": bool(flags & 0x02),
        "memory64": bool(flags & 0x04),
    }, offset


def _kind_name(kind: int) -> str:
    return {
        0: "FUNCTION",
        1: "TABLE",
        2: "MEMORY",
        3: "GLOBAL",
        4: "TAG",
    }.get(kind, "UNKNOWN")


def _parse_imports(data: bytes) -> list[dict[str, Any]]:
    count, offset = _u32(data, 0)
    rows: list[dict[str, Any]] = []
    for _ in range(count):
        module, offset = _string(data, offset)
        name, offset = _string(data, offset)
        kind = data[offset]
        offset += 1
        row: dict[str, Any] = {
            "module": module,
            "name": name,
            "kind": _kind_name(kind),
        }
        if kind == 0:
            _type_index, offset = _u32(data, offset)
        elif kind == 1:
            element_type = data[offset]
            offset += 1
            limits, offset = _limits(data, offset)
            row["table"] = {"element_type": element_type, **limits}
        elif kind == 2:
            limits, offset = _limits(data, offset)
            row["memory"] = limits
        elif kind == 3:
            if offset + 2 > len(data):
                raise WasmFormatError("QIP_TRUNCATED_GLOBAL")
            offset += 2  # value type + mutability
        elif kind == 4:
            _attribute, offset = _u32(data, offset)
            _type_index, offset = _u32(data, offset)
        else:
            raise WasmFormatError("QIP_UNKNOWN_IMPORT_KIND")
        rows.append(row)
    return rows


def _parse_exports(data: bytes) -> list[dict[str, Any]]:
    count, offset = _u32(data, 0)
    rows: list[dict[str, Any]] = []
    for _ in range(count):
        name, offset = _string(data, offset)
        if offset + 1 > len(data):
            raise WasmFormatError("QIP_TRUNCATED_EXPORT")
        kind = data[offset]
        offset += 1
        index, offset = _u32(data, offset)
        rows.append({"name": name, "kind": _kind_name(kind), "index": index})
    return rows


def _parse_limits_section(data: bytes, *, table: bool) -> list[dict[str, Any]]:
    count, offset = _u32(data, 0)
    rows: list[dict[str, Any]] = []
    for _ in range(count):
        row: dict[str, Any] = {}
        if table:
            if offset >= len(data):
                raise WasmFormatError("QIP_TRUNCATED_TABLE")
            row["element_type"] = data[offset]
            offset += 1
        limits, offset = _limits(data, offset)
        rows.append({**row, **limits})
    return rows


def _section_rows(data: bytes) -> list[tuple[int, bytes]]:
    if len(data) < 8 or data[:4] != b"\x00asm" or data[4:8] != b"\x01\x00\x00\x00":
        raise WasmFormatError("QIP_BAD_WASM_HEADER")
    offset = 8
    rows: list[tuple[int, bytes]] = []
    while offset < len(data):
        section_id = data[offset]
        offset += 1
        size, offset = _u32(data, offset)
        end = offset + size
        if end > len(data):
            raise WasmFormatError("QIP_TRUNCATED_SECTION")
        rows.append((section_id, data[offset:end]))
        offset = end
    return rows


def _limits_view(rows: list[dict[str, Any]], *, table: bool) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in rows:
        minimum = int(row.get("min") or 0)
        maximum = row.get("max")
        entry: dict[str, Any] = {
            "min": minimum,
            "max": int(maximum) if maximum is not None else None,
        }
        if table:
            entry["element_type"] = int(row.get("element_type") or 0)
            entry["limit_ok"] = minimum <= MAX_TABLE_ENTRIES and (
                maximum is None or int(maximum) <= MAX_TABLE_ENTRIES
            )
        else:
            entry["min_bytes"] = minimum * 65536
            entry["max_bytes"] = (
                int(maximum) * 65536 if maximum is not None else None
            )
            entry["limit_ok"] = minimum <= MAX_MEMORY_PAGES and (
                maximum is None or int(maximum) <= MAX_MEMORY_PAGES
            )
        output.append(entry)
    return output


def inspect_bytes(data: bytes, *, name: str = "module.wasm") -> dict[str, Any]:
    if len(data) > MAX_MODULE_BYTES:
        return {
            "schema": SCHEMA,
            "state": "BLOCKED",
            "reason": "QIP_MODULE_TOO_LARGE",
            "name": name,
            "bytes": len(data),
        }
    try:
        sections = _section_rows(data)
        imports: list[dict[str, Any]] = []
        exports: list[dict[str, Any]] = []
        memories: list[dict[str, Any]] = []
        tables: list[dict[str, Any]] = []
        function_count = 0
        custom_sections = 0
        for section_id, payload in sections:
            if section_id == 0:
                custom_sections += 1
            elif section_id == 2:
                imports.extend(_parse_imports(payload))
            elif section_id == 3:
                function_count, _ = _u32(payload, 0)
            elif section_id == 4:
                tables.extend(_parse_limits_section(payload, table=True))
            elif section_id == 5:
                memories.extend(_parse_limits_section(payload, table=False))
            elif section_id == 7:
                exports.extend(_parse_exports(payload))
        imported_memories = [row.get("memory") for row in imports if row.get("kind") == "MEMORY"]
        imported_tables = [row.get("table") for row in imports if row.get("kind") == "TABLE"]
        memory_view = _limits_view(
            memories + [row for row in imported_memories if isinstance(row, dict)],
            table=False,
        )
        table_view = _limits_view(
            tables + [row for row in imported_tables if isinstance(row, dict)],
            table=True,
        )
        has_imports = bool(imports)
        memory_ok = all(bool(row.get("limit_ok")) for row in memory_view)
        table_ok = all(bool(row.get("limit_ok")) for row in table_view)
        memory_count_ok = len(memory_view) <= 1
        table_count_ok = len(table_view) <= 1
        state = (
            "READY"
            if not has_imports
            and memory_ok
            and table_ok
            and memory_count_ok
            and table_count_ok
            else "BLOCKED"
        )
        reason = "" if state == "READY" else (
            "QIP_HOST_IMPORTS" if has_imports else (
                "QIP_MEMORY_COUNT" if not memory_count_ok else (
                    "QIP_MEMORY_LIMIT" if not memory_ok else (
                        "QIP_TABLE_COUNT" if not table_count_ok else "QIP_TABLE_LIMIT"
                    )
                )
            )
        )
        return {
            "schema": SCHEMA,
            "state": state,
            "reason": reason,
            "name": name,
            "bytes": len(data),
            "component_revision": hashlib.sha256(data).hexdigest(),
            "revision_algorithm": "sha256",
            "version": 1,
            "sections": len(sections),
            "custom_sections": custom_sections,
            "function_count": function_count,
            "imports": imports,
            "exports": exports,
            "memories": memory_view,
            "tables": table_view,
            "limits": {
                "max_module_bytes": MAX_MODULE_BYTES,
                "max_memory_bytes": MAX_MEMORY_PAGES * 65536,
                "max_table_entries": MAX_TABLE_ENTRIES,
            },
            "qip_abi": {
                "render_export": any(
                    row.get("name") == "render" and row.get("kind") == "FUNCTION"
                    for row in exports
                ),
                "memory_export": any(
                    row.get("name") == "memory" and row.get("kind") == "MEMORY"
                    for row in exports
                ),
                "input_pointer_export": any(
                    row.get("name") == "input_ptr" and row.get("kind") == "GLOBAL"
                    for row in exports
                ),
            },
            "execution": {
                "local_only": True,
                "imports_allowed": False,
                "runtime": "node" if shutil.which("node") else "missing",
            },
        }
    except (IndexError, ValueError, WasmFormatError) as exc:
        return {
            "schema": SCHEMA,
            "state": "BLOCKED",
            "reason": str(exc) or "QIP_BAD_WASM",
            "name": name,
            "bytes": len(data),
        }


def inspect_file(raw_path: str) -> dict[str, Any]:
    try:
        path, data = _read_module(raw_path)
        result = inspect_bytes(data, name=path.name)
        result["path"] = str(path)
        return result
    except (OSError, WasmFormatError) as exc:
        return {
            "schema": SCHEMA,
            "state": "BLOCKED",
            "reason": str(exc) or "QIP_FILE_READ",
            "name": Path(str(raw_path or "module.wasm")).name,
        }


_NODE_RUNNER = r'''
const fs = require("fs");

function globalValue(exports, name, fallback = null) {
  const value = exports[name];
  if (value && typeof value === "object" && "value" in value) {
    return Number(value.value);
  }
  return fallback;
}

function runOnce(module, input, maxOutput) {
  return WebAssembly.instantiate(module, Object.create(null)).then((instance) => {
    const exp = instance.exports;
    if (typeof exp.render !== "function") throw new Error("QIP_RENDER_EXPORT_MISSING");
    if (!exp.memory || !(exp.memory instanceof WebAssembly.Memory)) {
      throw new Error("QIP_MEMORY_EXPORT_MISSING");
    }
    const ptr = globalValue(exp, "input_ptr", 0);
    const cap = globalValue(exp, "input_utf8_cap", exp.memory.buffer.byteLength - ptr);
    if (!Number.isSafeInteger(ptr) || ptr < 0 || ptr > exp.memory.buffer.byteLength) {
      throw new Error("QIP_INPUT_POINTER_INVALID");
    }
    if (!Number.isSafeInteger(cap) || cap < 0) throw new Error("QIP_INPUT_CAP_INVALID");
    if (input.length > cap) throw new Error("QIP_INPUT_TOO_LARGE");
    if (ptr + input.length > exp.memory.buffer.byteLength) throw new Error("QIP_INPUT_TOO_LARGE");
    new Uint8Array(exp.memory.buffer, ptr, input.length).set(input);
    const result = exp.render(input.length);
    let outputPtr = globalValue(exp, "output_ptr", null);
    let outputLen = globalValue(exp, "output_len", null);
    if (typeof result === "bigint") {
      outputPtr = Number((result >> 32n) & 0xffffffffn);
      outputLen = Number(result & 0xffffffffn);
    } else if (outputLen === null && Number.isSafeInteger(result) && result >= 0) {
      outputLen = Number(result);
    }
    if (!Number.isSafeInteger(outputPtr) || !Number.isSafeInteger(outputLen) || outputPtr < 0 || outputLen < 0) {
      throw new Error("QIP_OUTPUT_ABI_MISSING");
    }
    if (outputLen > maxOutput || outputPtr + outputLen > exp.memory.buffer.byteLength) {
      throw new Error("QIP_OUTPUT_LIMIT");
    }
    return Buffer.from(new Uint8Array(exp.memory.buffer, outputPtr, outputLen));
  });
}

async function main() {
  const file = process.argv[2];
  const input = fs.readFileSync(process.argv[3]);
  const bytes = fs.readFileSync(file);
  const maxOutput = Number(process.argv[1]);
  if (!Number.isSafeInteger(maxOutput) || maxOutput < 0 || maxOutput > 1048576) {
    throw new Error("QIP_OUTPUT_LIMIT_INVALID");
  }
  const module = await WebAssembly.compile(bytes);
  if (WebAssembly.Module.imports(module).length) throw new Error("QIP_HOST_IMPORTS");
  const first = await runOnce(module, input, maxOutput);
  const second = await runOnce(module, input, maxOutput);
  process.stdout.write(JSON.stringify({
    output_base64: first.toString("base64"),
    output_bytes: first.length,
    deterministic: first.equals(second),
  }));
}

main().catch((error) => {
  process.stdout.write(JSON.stringify({ error: String(error.message || error) }));
  process.exitCode = 2;
});
'''


def _mime(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 127 or not _MIME.fullmatch(value.lower()):
        raise WasmFormatError("QIP_MIME_INVALID")
    return value.lower()


def _parameters(value: Any, *, pipeline: bool = False, output_default: int = MAX_OUTPUT_BYTES) -> dict[str, Any]:
    if value is None:
        value = {}
    if type(value) is not dict or set(value) - {"timeout_seconds", "max_output_bytes"}:
        raise WasmFormatError("QIP_PARAMETERS_INVALID")
    seconds = value.get("timeout_seconds", RUN_TIMEOUT_SECONDS)
    maximum = MAX_PIPELINE_SECONDS if pipeline else RUN_TIMEOUT_SECONDS
    if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
            or not 0 < seconds <= maximum or not math.isfinite(seconds)):
        raise WasmFormatError("QIP_TIMEOUT_INVALID")
    output_cap = value.get("max_output_bytes", output_default)
    if type(output_cap) is not int or not 0 <= output_cap <= MAX_OUTPUT_BYTES:
        raise WasmFormatError("QIP_OUTPUT_LIMIT_INVALID")
    return {"timeout_seconds": float(seconds), "max_output_bytes": output_cap}


def _revision(value: Any) -> str | None:
    if value is not None and (not isinstance(value, str) or not _REVISION.fullmatch(value)):
        raise WasmFormatError("QIP_REVISION_INVALID")
    return value


def _input_bytes(value: Any) -> bytes:
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise WasmFormatError("QIP_INPUT_BYTES_REQUIRED")
    size = value.nbytes if isinstance(value, memoryview) else len(value)
    if size > MAX_INPUT_BYTES:
        raise WasmFormatError("QIP_INPUT_TOO_LARGE")
    return bytes(value)


def _stop(cancelled, deadline: float) -> tuple[str, str] | None:
    if cancelled and cancelled():
        return "CANCELLED", "QIP_RUNTIME_CANCELLED"
    if time.monotonic() >= deadline:
        return "TIMEOUT", "QIP_RUNTIME_TIMEOUT"
    return None


def _prepare_module(raw_path: str, revision: str | None = None) -> tuple[bytes, dict[str, Any]]:
    try:
        path, data = _read_module(raw_path)
    except (OSError, WasmFormatError) as exc:
        return b"", {"schema": SCHEMA, "state": "BLOCKED", "reason": str(exc) or "QIP_FILE_READ"}
    inspection = inspect_bytes(data, name=path.name)
    inspection["path"] = str(path)
    if inspection.get("state") == "READY" and revision is not None:
        if inspection["component_revision"] != revision:
            inspection.update(state="BLOCKED", reason="QIP_REVISION_MISMATCH")
    if inspection.get("state") == "READY":
        abi = inspection.get("qip_abi", {})
        if not abi.get("render_export") or not abi.get("memory_export"):
            inspection.update(state="BLOCKED", reason="QIP_RENDER_OR_MEMORY_EXPORT_MISSING")
    return data, inspection


def _run_prepared(module_bytes: bytes, input_bytes: bytes, inspection: dict[str, Any], *,
                  parameters: dict[str, Any], input_mime: str | None, output_mime: str | None,
                  deadline: float, cancelled=None) -> dict[str, Any]:
    """Execute only this already-inspected immutable snapshot, never reopen its source."""
    started = time.monotonic()
    deadline = min(deadline, started + parameters["timeout_seconds"])
    context = {
        "inspection": inspection, "component_revision": inspection["component_revision"],
        "input_bytes": len(input_bytes), "input_mime": input_mime, "output_mime": output_mime,
        "mime_declaration_only": True,
        "budget": {
            "max_module_bytes": MAX_MODULE_BYTES, "max_input_bytes": MAX_INPUT_BYTES,
            "max_output_bytes": parameters["max_output_bytes"],
            "timeout_seconds": max(0.0, deadline - started),
            "max_memory_bytes": MAX_MEMORY_PAGES * 65536, "max_table_entries": MAX_TABLE_ENTRIES,
        },
    }

    def result(state, reason="", **values):
        return {"schema": SCHEMA, "state": state, "reason": reason, **context,
                "duration_ms": round((time.monotonic() - started) * 1000, 2), **values}

    stopped = _stop(cancelled, deadline)
    if stopped:
        return result(*stopped)
    if len(input_bytes) > MAX_INPUT_BYTES:
        return result("BLOCKED", "QIP_INPUT_TOO_LARGE")
    node = shutil.which("node")
    if not node:
        return result("RUNTIME_MISSING", "NODE_RUNTIME_NOT_FOUND")
    try:
        with tempfile.TemporaryDirectory(prefix="gg-qip-") as raw_scratch:
            scratch = Path(raw_scratch)
            set_private_mode(scratch, 0o700)
            snapshot, input_path = scratch / "module.wasm", scratch / "input.bin"
            for destination, data in ((snapshot, module_bytes), (input_path, input_bytes)):
                with os.fdopen(secure_open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
                    stream.write(data)
            stopped = _stop(cancelled, deadline)
            if stopped:
                return result(*stopped)
            code, stdout, stderr, trigger = run_bounded(
                [node, "--max-old-space-size=192", f"--wasm-max-mem-pages={MAX_MEMORY_PAGES}",
                 f"--wasm-max-table-size={MAX_TABLE_ENTRIES}", "-e", _NODE_RUNNER,
                 str(parameters["max_output_bytes"]), str(snapshot), str(input_path)],
                timeout=max(0.000001, deadline - time.monotonic()),
                max_output_bytes=2 * MAX_OUTPUT_BYTES, cancelled=cancelled,
                env={"PATH": os.environ.get("PATH", ""), "NODE_NO_WARNINGS": "1"})
        if trigger != "NONE":
            return result("CANCELLED" if trigger == "CANCELLED" else trigger, "QIP_RUNTIME_" + trigger)
        stopped = _stop(cancelled, deadline)
        if stopped:
            return result(*stopped)
        try:
            payload = json.loads(stdout.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = None
        if not isinstance(payload, dict):
            return result("ERROR", "QIP_RUNTIME_OUTPUT_INVALID")
        if code != 0 or payload.get("error"):
            return result("ERROR", str(payload.get("error") or "QIP_RUNTIME_ERROR"))
        output_b64 = payload.get("output_base64")
        if not isinstance(output_b64, str):
            return result("ERROR", "QIP_OUTPUT_INVALID")
        try:
            output = base64.b64decode(output_b64, validate=True)
        except (ValueError, base64.binascii.Error):
            return result("ERROR", "QIP_OUTPUT_INVALID")
        if len(output) > parameters["max_output_bytes"]:
            return result("ERROR", "QIP_OUTPUT_LIMIT")
        if (type(payload.get("output_bytes")) is not int or payload["output_bytes"] != len(output)
                or type(payload.get("deterministic")) is not bool):
            return result("ERROR", "QIP_OUTPUT_INVALID")
        return result("DONE", output_bytes=len(output), output_base64=output_b64,
                      deterministic=payload["deterministic"])
    except subprocess.TimeoutExpired:
        return result("TIMEOUT", "QIP_RUNTIME_TIMEOUT")
    except (OSError, ValueError) as exc:
        return result("ERROR", str(exc) or "QIP_RUNTIME_ERROR")


def run_bytes(raw_path: str, input_bytes: bytes, *, input_mime: str | None = None,
              output_mime: str | None = None, revision: str | None = None,
              max_output_bytes: int = MAX_OUTPUT_BYTES, timeout_seconds: float = RUN_TIMEOUT_SECONDS,
              cancelled=None) -> dict[str, Any]:
    """Opaque bytes in/out; output_base64 is the lossless JSON transport, not text."""
    try:
        data = _input_bytes(input_bytes)
        incoming, outgoing = _mime(input_mime), _mime(output_mime)
        revision = _revision(revision)
        parameters = _parameters({"max_output_bytes": max_output_bytes, "timeout_seconds": timeout_seconds})
        deadline = time.monotonic() + parameters["timeout_seconds"]
        stopped = _stop(cancelled, deadline)
        if stopped:
            return {"schema": SCHEMA, "state": stopped[0], "reason": stopped[1]}
        module_bytes, inspection = _prepare_module(raw_path, revision)
        if inspection.get("state") != "READY":
            return {"schema": SCHEMA, "state": "BLOCKED", "reason": inspection.get("reason", ""),
                    "inspection": inspection}
        return _run_prepared(module_bytes, data, inspection, parameters=parameters,
                             input_mime=incoming, output_mime=outgoing, deadline=deadline, cancelled=cancelled)
    except (OSError, ValueError) as exc:
        return {"schema": SCHEMA, "state": "BLOCKED", "reason": str(exc) or "QIP_INPUT_INVALID"}


def run_file(raw_path: str, input_text: str, *, cancelled=None) -> dict[str, Any]:
    """Backward-compatible UI text adapter over the same byte execution boundary."""
    try:
        result = run_bytes(raw_path, str(input_text or "").encode("utf-8"), cancelled=cancelled)
    except (UnicodeError, ValueError) as exc:
        return {"schema": SCHEMA, "state": "ERROR", "reason": str(exc) or "QIP_INPUT_INVALID"}
    if result.get("state") == "DONE":
        result["output_text"] = base64.b64decode(result["output_base64"]).decode("utf-8", errors="replace")
    return result


def _spec_input(value: Any) -> tuple[bytes, str | None]:
    if type(value) is not dict or set(value) - {"bytes_base64", "mime"}:
        raise WasmFormatError("QIP_INPUT_SPEC_INVALID")
    encoded = value.get("bytes_base64")
    if not isinstance(encoded, str):
        raise WasmFormatError("QIP_INPUT_BASE64_INVALID")
    if len(encoded) > 4 * ((MAX_INPUT_BYTES + 2) // 3):
        raise WasmFormatError("QIP_INPUT_TOO_LARGE")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise WasmFormatError("QIP_INPUT_BASE64_INVALID") from exc
    return _input_bytes(data), _mime(value.get("mime"))


def _validate_spec(spec: Any, *, single: bool = False):
    if type(spec) is not dict:
        raise WasmFormatError("QIP_SPEC_INVALID")
    schema = RUN_SPEC_SCHEMA if single else PIPELINE_SCHEMA
    allowed = ({"schema", "input", "path", "revision", "input_mime", "output_mime", "parameters"}
               if single else {"schema", "input", "steps", "parameters"})
    if spec.get("schema") != schema or set(spec) - allowed:
        raise WasmFormatError("QIP_SPEC_INVALID")
    data, current_mime = _spec_input(spec.get("input"))
    budget = _parameters(spec.get("parameters"), pipeline=not single)
    if single:
        raw_steps = ({key: spec[key] for key in ("path", "revision", "input_mime", "output_mime", "parameters")
                      if key in spec},)
    else:
        if type(spec.get("steps")) is not list:
            raise WasmFormatError("QIP_STEPS_INVALID")
        raw_steps = tuple(spec["steps"])
        if not 2 <= len(raw_steps) <= MAX_PIPELINE_STEPS:
            raise WasmFormatError("QIP_STEP_COUNT")
    plan = []
    for index, step in enumerate(raw_steps):
        if type(step) is not dict or set(step) - {"path", "revision", "input_mime", "output_mime", "parameters"}:
            raise WasmFormatError("QIP_STEP_INVALID")
        path = step.get("path")
        if not isinstance(path, str) or not path.strip() or len(path) > 4096 or "\0" in path:
            raise WasmFormatError("QIP_PATH_INVALID")
        incoming, outgoing = _mime(step.get("input_mime")), _mime(step.get("output_mime"))
        if incoming is not None and incoming != current_mime:
            raise WasmFormatError("QIP_MIME_MISMATCH")
        final = index == len(raw_steps) - 1
        parameters = _parameters(step.get("parameters"), output_default=MAX_OUTPUT_BYTES if final else MAX_INPUT_BYTES)
        if not final and parameters["max_output_bytes"] > MAX_INPUT_BYTES:
            raise WasmFormatError("QIP_INTERMEDIATE_LIMIT")
        if final:
            parameters["max_output_bytes"] = min(parameters["max_output_bytes"], budget["max_output_bytes"])
        plan.append({"path": path, "revision": _revision(step.get("revision")),
                     "input_mime": incoming if incoming is not None else current_mime,
                     "output_mime": outgoing, "parameters": parameters})
        current_mime = outgoing
    return data, plan, budget


def _execute_spec(spec: Any, *, single: bool = False, cancelled=None) -> dict[str, Any]:
    started = time.monotonic()
    records = []
    budget = None

    def result(state, reason="", **values):
        return {"schema": SCHEMA if single else PIPELINE_SCHEMA, "state": state, "reason": reason,
                "steps": records, "budget": budget,
                "duration_ms": round((time.monotonic() - started) * 1000, 2), **values}

    try:
        data, plan, budget = _validate_spec(spec, single=single)
        input_count = len(data)
        deadline = started + budget["timeout_seconds"]
        prepared = []
        # Validate every component before the first instantiation; keep these
        # immutable bytes even if a selected source is subsequently replaced.
        for index, step in enumerate(plan, 1):
            stopped = _stop(cancelled, deadline)
            if stopped:
                return result(*stopped)
            module_bytes, inspection = _prepare_module(step["path"], step["revision"])
            if inspection.get("state") != "READY":
                return result("BLOCKED", inspection.get("reason", "QIP_COMPONENT_INVALID"),
                              failed_step=index, inspection=inspection)
            prepared.append((step, module_bytes, inspection))
        for index, (step, module_bytes, inspection) in enumerate(prepared, 1):
            record = _run_prepared(module_bytes, data, inspection, parameters=step["parameters"],
                                   input_mime=step["input_mime"], output_mime=step["output_mime"],
                                   deadline=deadline, cancelled=cancelled)
            records.append({"step": index, **record})
            if record["state"] != "DONE":
                return result(record["state"], record.get("reason", ""), failed_step=index)
            data = base64.b64decode(record["output_base64"], validate=True)
            stopped = _stop(cancelled, deadline)
            if stopped:
                return result(*stopped)
        return result("DONE", input_bytes=input_count,
                      output_bytes=len(data), output_base64=base64.b64encode(data).decode("ascii"),
                      output_mime=prepared[-1][0]["output_mime"],
                      deterministic=all(record["deterministic"] for record in records))
    except (OSError, ValueError) as exc:
        return result("BLOCKED", str(exc) or "QIP_SPEC_INVALID")


def run_pipeline(spec: dict[str, Any], *, cancelled=None) -> dict[str, Any]:
    """Run 2–8 byte components, with declared MIME compatibility and a shared deadline.

    schema: gg.qip.pipeline.v1
    input: {bytes_base64: str, mime?: type/subtype}
    steps: [{path, revision?: sha256, input_mime?, output_mime?,
             parameters?: {timeout_seconds, max_output_bytes}}]
    parameters?: {timeout_seconds (<=32), max_output_bytes (<=1 MiB)}

    Component-specific parameters belong in the explicit input bytes. These
    execution parameters never expose files, network, clock or environment.
    MIME labels are caller declarations, not content verification.
    """
    return _execute_spec(spec, cancelled=cancelled)


def _start_worker(worker, *, schema=SCHEMA) -> dict[str, Any]:
    """Reuse the one existing bounded native job registry and cancellation event."""
    with _JOBS_LOCK:
        if any(entry['result']['state'] in {'RUNNING', 'CANCELLING'} for entry in _JOBS.values()):
            return {'schema': schema, 'state': 'ERROR', 'reason': 'QIP_ALREADY_RUNNING'}
        while len(_JOBS) >= 8:
            _JOBS.popitem(last=False)
        job_id = uuid.uuid4().hex
        stop = threading.Event()
        entry = {'cancel': stop, 'result': {'schema': schema, 'job_id': job_id, 'state': 'RUNNING'}}
        _JOBS[job_id] = entry

    def execute():
        try:
            result = worker(cancelled=stop.is_set)
        except Exception as exc:
            result = {'schema': schema, 'state': 'ERROR', 'reason': type(exc).__name__}
        with _JOBS_LOCK:
            if stop.is_set():
                # Preserve actual finished intermediates when cancellation wins publication.
                result = {**result, 'state': 'CANCELLED', 'reason': 'QIP_RUNTIME_CANCELLED'}
            entry['result'] = {**result, 'job_id': job_id}

    threading.Thread(target=execute, name='gg-qip-wasm', daemon=True).start()
    return {'schema': schema, 'job_id': job_id, 'state': 'RUNNING'}


def start(raw_path: str, input_text: str) -> dict[str, Any]:
    """Run the bounded WASM worker without blocking Qt's GUI thread."""
    return _start_worker(lambda **kwargs: run_file(raw_path, input_text, **kwargs))


def start_recipe(raw_path: str) -> dict[str, Any]:
    """Run a selected bounded JSON pipeline through the same engine/job/cancel path.

    Load and validate the <=256 KiB spec before registering work. The core
    validates and snapshots every component before its first instantiation.
    No path, module or callable is inferred, and no new executor is introduced.
    """
    try:
        if raw_path == "-":
            raise WasmFormatError('QIP_LOCAL_SPEC_REQUIRED')
        spec = _read_spec(raw_path)
        _validate_spec(spec)
    except (OSError, ValueError) as exc:
        return {'schema': PIPELINE_SCHEMA, 'state': 'BLOCKED', 'reason': str(exc) or 'QIP_SPEC_INVALID'}
    return _start_worker(lambda **kwargs: run_pipeline(spec, **kwargs), schema=PIPELINE_SCHEMA)



def prepare_browser(raw_path: str, input_text: str = "", *, recipe: bool = False) -> dict[str, Any]:
    """Freeze the existing validated QIP contract for a browser-owned Worker.

    No execution or network occurs here. The exact selected component bytes
    and their revisions travel together; later source changes cannot alter a
    prepared run. Browsers cannot cap growable Wasm memory with V8 flags, so
    browser components must declare finite maxima within the native limits.
    """
    schema = PIPELINE_SCHEMA if recipe else SCHEMA
    try:
        if recipe:
            if raw_path == "-":
                raise WasmFormatError("QIP_LOCAL_SPEC_REQUIRED")
            spec = _read_spec(raw_path)
        else:
            data = _input_bytes(str(input_text or "").encode("utf-8"))
            spec = {"schema": RUN_SPEC_SCHEMA, "path": raw_path,
                    "input": {"bytes_base64": base64.b64encode(data).decode("ascii")}}
        data, plan, budget = _validate_spec(spec, single=not recipe)
        prepared = []
        for index, step in enumerate(plan, 1):
            module, inspection = _prepare_module(step["path"], step["revision"])
            if inspection.get("state") != "READY":
                return {"schema": schema, "state": "BLOCKED",
                        "reason": inspection.get("reason", "QIP_COMPONENT_INVALID"),
                        "failed_step": index, "inspection": inspection}
            for kind in ("memories", "tables"):
                if any(row["max"] is None for row in inspection[kind]):
                    raise WasmFormatError("QIP_BROWSER_DECLARED_MAX_REQUIRED")
            prepared.append({**step, "inspection": inspection,
                             "module_base64": base64.b64encode(module).decode("ascii"),
                             "component_revision": inspection["component_revision"]})
        return {"schema": "gg.qip.browser-plan.v1", "state": "READY",
                "result_schema": schema, "text_output": not recipe,
                "input_base64": base64.b64encode(data).decode("ascii"),
                "budget": budget, "steps": prepared}
    except (OSError, ValueError, UnicodeError) as exc:
        return {"schema": schema, "state": "BLOCKED", "reason": str(exc) or "QIP_SPEC_INVALID"}


def browser_document() -> str:
    """Embed the standalone local browser asset; this never opens a URL."""
    from backend.application_paths import PROJECT_ROOT
    source = (PROJECT_ROOT / "knowledge/qip-web/qip-worker.js").read_text(encoding="utf-8")
    if len(source.encode("utf-8")) > 128 * 1024:
        raise WasmFormatError("QIP_BROWSER_ASSET_LIMIT")
    return ('<!doctype html><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; '
            'script-src &apos;unsafe-inline&apos; &apos;wasm-unsafe-eval&apos;; '
            'worker-src blob:; connect-src &apos;none&apos;; object-src &apos;none&apos;; '
            'base-uri &apos;none&apos;; form-action &apos;none&apos;">'
            '<title>Local QIP Worker</title><script>'
            + source.replace('</script', '<\\/script') + '</script>')


def job_status(job_id: str) -> dict[str, Any]:
    with _JOBS_LOCK:
        entry = _JOBS.get(str(job_id))
        return dict(entry['result']) if entry else {'schema': SCHEMA, 'state': 'ERROR', 'reason': 'QIP_JOB_NOT_FOUND'}


def cancel(job_id: str) -> dict[str, Any]:
    with _JOBS_LOCK:
        entry = _JOBS.get(str(job_id))
        if entry and entry['result']['state'] == 'RUNNING':
            entry['cancel'].set()
            entry['result'] = {**entry['result'], 'state': 'CANCELLING'}
        return dict(entry['result']) if entry else {'schema': SCHEMA, 'state': 'ERROR', 'reason': 'QIP_JOB_NOT_FOUND'}


def _read_spec(raw_path: str) -> Any:
    def unique_fields(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise WasmFormatError("QIP_SPEC_DUPLICATE_FIELD")
            value[key] = item
        return value

    def invalid_number(value):
        raise WasmFormatError("QIP_SPEC_NUMBER_INVALID")

    if raw_path == "-":
        data = sys.stdin.buffer.read(MAX_SPEC_BYTES + 1)
    else:
        path = _path_from_url(raw_path)
        with os.fdopen(secure_open(path, os.O_RDONLY | NONBLOCK), "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_SPEC_BYTES:
                raise WasmFormatError("QIP_SPEC_TOO_LARGE_OR_NOT_REGULAR")
            data = stream.read(MAX_SPEC_BYTES + 1)
    if len(data) > MAX_SPEC_BYTES:
        raise WasmFormatError("QIP_SPEC_TOO_LARGE")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields, parse_constant=invalid_number)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise WasmFormatError("QIP_SPEC_JSON_INVALID") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect or run local, import-free QIP-style Wasm byte components.")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("inspect", help="Read only the selected local .wasm file").add_argument("path")
    for action in ("run", "pipeline"):
        command = commands.add_parser(action, help="Run an explicit JSON spec; no shell, Python or host imports")
        command.add_argument("--spec", default="-", help="Local JSON file, or - for bounded UTF-8 stdin")
    args = parser.parse_args(argv)
    try:
        if args.action == "inspect":
            result = inspect_file(args.path)
        else:
            result = _execute_spec(_read_spec(args.spec), single=args.action == "run")
    except (OSError, ValueError) as exc:
        result = {"schema": SCHEMA, "state": "BLOCKED", "reason": str(exc) or "QIP_SPEC_INVALID"}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
    state = result.get("state")
    return 0 if state in {"DONE", "READY"} else 124 if state == "TIMEOUT" else 130 if state == "CANCELLED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
