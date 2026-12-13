"""Build a small, inspectable QIP text recipe using only the Python standard library.

From the GG source root:
  python tools/qip_text_recipe.py --directory <new-directory>
  python -m backend.qip_lab pipeline --spec <new-directory>/recipe.json
Native: RESEARCH > WASM LAB > RUN RECIPE, then select that recipe.json.

Example input: 'Name\tValue\r\nRäka\t42\r\n'
Step 1: remove CR bytes from CRLF text -> 'Name\tValue\nRäka\t42\n'.
Step 2: replace each TAB with one ASCII space -> 'Name Value\nRäka 42\n'.
Every CLI/native result retains each step's exact output_base64, MIME,
component revision and status. Decode output_base64 as UTF-8 for this example.

Conditions: input is explicitly supplied UTF-8 text, <=65536 bytes, with no
lone CR; tabs mean a single separator, not aligned columns or tab stops.
Only those two ASCII operations are implemented. No image/document codec,
Markdown parser or Unicode normalization is claimed. MIME labels are caller
declarations. Both modules have fixed 64 KiB memory and no imports. The
render(i32 length)->i64 ABI packs output pointer in high32 and length in low32;
input/output pointer is 0. No file/network/clock/environment enters the module.
The recipe pins the generated components' exact revisions. Select one new exact
directory whose parent already exists. An owned TemporaryDirectory stages all
three files; GG's existing atomic no-replace primitive publishes that directory
as one unit. Failure leaves no partial destination or owned staging. Existing
directories/files are never replaced. Paths select local files: regenerate the
JSON when moving its directory. No module is downloaded.
CLI and native share the existing bounded Node/QIP core. Browser: in WASM LAB,
select BROWSER and RUN RECIPE, then select the same JSON. The standalone
knowledge/qip-web/qip-worker.js asset uses that exact render ABI and immutable
component bytes in bounded browser Workers. All three expose exact per-step
output_base64 and revisions. Browser modules must declare finite memory/table
maxima within the native limits; these two components declare fixed64KiB.

"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

# Direct source-root CLI usage shares GG's existing publication primitive.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

EXAMPLE = "Name\tValue\r\nRäka\t42\r\n"


def _uleb(value):
    out = bytearray()
    while True:
        byte = value & 127
        value >>= 7
        out.append(byte | (128 if value else 0))
        if not value:
            return bytes(out)


def _section(kind, data):
    return bytes([kind]) + _uleb(len(data)) + data


def component_bytes(operation):
    """Original, compiler-free Wasm assembly for two fixed byte operations.

    Locals: 0=input length, 1=read offset, 2=write offset, 3=current byte.
    Read/write offsets never exceed the explicit input length. In-place output
    never grows. Every byte >=128 is retained unchanged, preserving UTF-8.
    """
    if operation not in {"drop-cr", "tab-space"}:
        raise ValueError("UNKNOWN_TEXT_OPERATION")
    # block { loop { if read>=length: break; byte=memory[read]; ... } }
    code = bytes.fromhex("02 40 03 40 20 01 20 00 4f 0d 01 20 01 2d 00 00 21 03")
    if operation == "drop-cr":
        # if byte!=13: copy to write offset and increment write offset.
        code += bytes.fromhex("20 03 41 0d 47 04 40")
    else:
        # if byte==9: byte=32; copy to write offset.
        code += bytes.fromhex("20 03 41 09 46 04 40 41 20 21 03 0b")
    code += bytes.fromhex("20 02 20 03 3a 00 00 20 02 41 01 6a 21 02")
    if operation == "drop-cr":
        code += b"\x0b"
    # Increment read; branch to loop. Return write offset as unsigned i64.
    code += bytes.fromhex("20 01 41 01 6a 21 01 0c 00 0b 0b 20 02 ad 0b")
    body = bytes.fromhex("01 03 7f") + code  # one local declaration: 3 x i32
    return (b"\0asm\x01\0\0\0"
            + _section(1, bytes.fromhex("01 60 01 7f 01 7e"))
            + _section(3, b"\x01\x00")
            + _section(5, bytes.fromhex("01 01 01 01"))  # memory min=max=1 page
            + _section(7, b"\x02\x06memory\x02\x00\x06render\x00\x00")
            + _section(10, b"\x01" + _uleb(len(body)) + body)
            + _section(0, b"\x04name" + b"gg-text-v1:" + operation.encode("ascii")))


def write_example(directory, text=EXAMPLE):
    """Stage and publish one new exact directory; never replace any target."""
    if not isinstance(text, str):
        raise ValueError("UTF8_TEXT_REQUIRED")
    raw = text.encode("utf-8")
    if len(raw) > 65536:
        raise ValueError("TEXT_INPUT_TOO_LARGE")
    if "\r" in text.replace("\r\n", ""):
        raise ValueError("LONE_CR_NOT_SUPPORTED")
    destination = Path(directory).expanduser().resolve()
    if os.path.lexists(destination):
        raise FileExistsError("EXAMPLE_TARGET_EXISTS")
    if not destination.parent.is_dir():
        raise FileNotFoundError("EXAMPLE_PARENT_REQUIRED")
    from backend.package_transfer import _publish_new
    modules = [(name, component_bytes(name)) for name in ("drop-cr", "tab-space")]
    paths = [destination / (name + ".wasm") for name, _ in modules]
    recipe_path = destination / "recipe.json"
    spec = {"schema": "gg.qip.pipeline.v1",
            "input": {"bytes_base64": base64.b64encode(raw).decode("ascii"), "mime": "text/plain"},
            "parameters": {"timeout_seconds": 4, "max_output_bytes": 65536},
            "steps": [{"path": str(path), "revision": hashlib.sha256(module).hexdigest(),
                       "input_mime": "text/plain", "output_mime": "text/plain",
                       "parameters": {"timeout_seconds": 2, "max_output_bytes": 65536}}
                      for path, (_, module) in zip(paths, modules)]}
    with tempfile.TemporaryDirectory(prefix=".gg-qip-example-", dir=destination.parent) as temporary:
        stage = Path(temporary) / "recipe"
        stage.mkdir()
        for path, (_, module) in zip(paths, modules):
            with (stage / path.name).open("xb") as stream:
                stream.write(module)
        with (stage / recipe_path.name).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(spec, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        _publish_new(stage, destination)
    return recipe_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--directory", required=True, help="New exact directory; existing parent required; publish two .wasm files and recipe.json atomically")
    parser.add_argument("--text", default=EXAMPLE, help="Explicit UTF-8 text; default is the documented small example")
    args = parser.parse_args(argv)
    try:
        path = write_example(args.directory, args.text)
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
