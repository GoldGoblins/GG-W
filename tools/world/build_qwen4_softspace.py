"""Build GG's compact router projections. Run python -m tools.world.build_qwen4_softspace.

Qwen/Qwen4-35B-A3B (Apache-2.0). Each of Omni's 16 coordinates is
lifted onto one disjoint unit vector over 128 hidden channels. Only
the 40 language MoE gates are read. No Python from the hub is loaded.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

import numpy as np

MODEL = "Qwen/Qwen4-35B-A3B"
REV = "c93e56b88723044caa5fb44d752795e41f7a0cc8"
BASE = "https://huggingface.co/" + MODEL + "/resolve/" + REV + "/"
GATE_DIGEST = "acc5832ad5c3883b58955b7fb3ad6dff948c288e2098191e652fdf3276d90ee1"
SOFTSPACE = "merlin-numa/qwen4-35b-a3b-softspace-1t"
RUNTIME_REV = "7dfd41a4751e29298027e4ed95617894cbff82ad"


def part(name, start, size):
    if not re.fullmatch(r"model-\d{5}-of-00033\.safetensors", name) or not 0 < size <= 16 << 20 or start < 0:
        raise ValueError("Invalid range")
    span = f"{start}-{start + size - 1}"
    for attempt in range(3):
        try:
            request = Request(BASE + name, headers={"Range": "bytes=" + span, "Accept-Encoding": "identity"})
            with urlopen(request, timeout=30) as reply:
                if reply.status != 206 or not reply.headers.get("Content-Range", "").startswith("bytes " + span + "/"):
                    raise ValueError("Unexpected byte range for " + name)
                chunk = reply.read(size + 1)
                if len(chunk) != size:
                    raise ValueError("Incomplete tensor")
                return chunk
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def header(name):
    size = int.from_bytes(part(name, 0, 8), "little")
    return 8 + size, json.loads(part(name, 8, size))


def inventory():
    with urlopen(BASE + "model.safetensors.index.json", timeout=30) as reply:
        files = json.loads(reply.read(8 << 20))["weight_map"]
    keys = [f"model.language_model.layers.{i}.mlp.gate.weight" for i in range(40)]
    names = sorted({files[key] for key in keys})
    with ThreadPoolExecutor(3) as pool:
        headers = dict(zip(names, pool.map(header, names)))
    for key in keys:
        name = files[key]
        offset, tensors = headers[name]
        entry = tensors[key]
        start, end = entry["data_offsets"]
        if entry["dtype"] != "BF16" or entry["shape"] != [256, 2048] or end - start != 1048576:
            raise ValueError("Unexpected router " + key)
        yield name, offset + start, end - start


OUT = Path(__file__).resolve().parents[2] / "qml/components/engine/RelationCloudQwen4Data.js"


def project(item):
    raw = part(*item)
    matrix = (np.frombuffer(raw, "<u2").astype("<u4") << 16).view("<f4").reshape(256, 16, 128)
    if not np.isfinite(matrix).all():
        raise ValueError("Non-finite BF16")
    dense = matrix.sum(axis=2, dtype=np.float64) / np.sqrt(128)
    # Choose the k largest magnitudes for the best Frobenius cosine at
    # one scale per layer. Stable indices make ties reproducible.
    flat = dense.ravel()
    order = np.argsort(-np.abs(flat), kind="stable")
    k = 1 + np.argmax(np.cumsum(np.abs(flat[order])) / np.sqrt(np.arange(1, flat.size + 1)))
    ternary = np.zeros_like(flat, dtype=np.int8)
    ternary[order[:k]] = np.sign(flat[order[:k]])
    if not np.any(ternary):
        raise ValueError("Empty gate")
    return hashlib.sha256(raw).digest(), dense, ternary.reshape(256, 16)


def pack(gate, layer):
    from tools.world.build_lab_teachers import xyz

    output = bytearray(1024)
    for logical, value in enumerate(gate.flat):
        half, i = divmod(logical, 2048)
        cell = xyz(i, layer * 2 + half)
        output[512 * half + cell // 4] |= (1 + int(value)) << (2 * (cell % 4))
    return output


def notice():
    url = f"https://huggingface.co/{SOFTSPACE}/raw/{RUNTIME_REV}/"
    parts = ["GG · Modified 16-channel Qwen/Qwen4-35B-A3B gates. Adaptation of the "
             "reuse threshold from qwen4_hwm1_state_table.h. Upstream notice follows."]
    for name in ("NOTICE", "LICENSE"):
        with urlopen(url + name, timeout=30) as reply:
            parts.append(reply.read(32768).decode("utf-8").replace("\r\n", "\n"))
    return "export const qwen4Notice=" + json.dumps("\n\n".join(parts)).replace("<", "\\u003c") + ";\n"


def build():
    probes = np.random.default_rng(221).integers(-3, 4, (128, 16))
    pages, scores = [], []
    checksum = hashlib.sha256()
    with ThreadPoolExecutor(4) as pool:
        for i, (digest, dense, gate) in enumerate(pool.map(project, inventory())):
            checksum.update(digest)
            packed = pack(gate, i)
            pages.append(base64.b64encode(packed).decode("ascii"))
            a, b = probes @ dense.T, probes @ gate.T
            scores.extend((a*b).sum(1) / (np.linalg.norm(a, axis=1)*np.linalg.norm(b, axis=1)))
    if len(pages) != 40 or not np.isfinite(scores).all():
        raise ValueError("Incomplete projections")
    if checksum.hexdigest() != GATE_DIGEST:
        raise ValueError("Unexpected router weights")
    print(len(scores), "probes, mean cosine", round(float(np.mean(scores)), 6))
    return ("// Generated by tools/world/build_qwen4_softspace.py\n"
            "// Modified Qwen/Qwen4-35B-A3B router weights (Apache-2.0), 16-channel XYZ trits.\n"
            "export const qwen4Layers=" + json.dumps(pages, indent=2) + ";\n" + notice())


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8", newline="\n")
