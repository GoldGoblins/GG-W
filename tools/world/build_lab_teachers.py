"""Build the numeric teacher deck from public TRAIN answers. No model or remote code runs."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from backend.test_artifact_budget import ArtifactBudget

# Sebastian Raschka, rasbt/math_distill, Apache-2.0. Only independently
# checked numeric identities are retained. No prompts, traces or test rows.
BASE = "https://huggingface.co/datasets/rasbt/math_distill/resolve/f48286d924d7568010c9e2ea7f2f94dac703b99e/"
SOURCES = [
    [
        "data/deepseek-r1-math-train.json",
        102982832,
        "0493f2ac5b553c73fb722741414502bf047e79cc2f5b7e4f5b373e592f4a9e87"
    ],
    [
        "data/qwen3-235b-a22b-math-train.json",
        132152039,
        "714f70c5d771eebf46459d62d95771446d3e14bc1eaf299f2b5e05286146384e"
    ]
]
OUT = Path(__file__).resolve().parents[2] / "qml/components/engine/RelationCloudTutorData.js"
EQUATION = re.compile(
    r"(?<![\w.,+\-*/^])([0-9]{1,5})\s*([+\-*/])\s*([0-9]{1,5})\s*=\s*"
    r"(-?[0-9]{1,6})(?![\w+\-*/^]|[.,][0-9])"
)


def facts(text):
    compact = re.sub(r"\\(?:cdot|times)\b|×", "*", text.replace("−", "-"))
    compact = re.sub(r"\\div\b|÷", "/", compact)
    compact = re.sub(r"\\(?:d|t)?frac\{(\d+)\}\{(\d+)\}", r"\1/\2", compact)
    compact = re.sub(r"\\(?:boxed|text)\{(-?\d+)\}", r"\1", compact)
    for left, op, right, result in EQUATION.findall(compact):
        a, b, y = map(int, (left, right, result))
        if min(a, b) < 1 or max(a, b) > 65535:
            continue
        if op in "*/" and (b == 1 or (op == "*" and a == 1)):
            continue
        if {"+": a+b, "-": a-b, "*": a*b, "/": a//b}[op] != y or (op == "/" and a % b):
            continue
        if op in "+*" and a > b:
            a, b = b, a
        yield ("+-*/".index(op), a, b, y)


def collect(budget):
    pairs = {}
    for i, (name, size, digest) in enumerate(SOURCES):
        path = budget.path / "train.json"
        budget.check_budget()
        subprocess.run(["curl.exe" if os.name == "nt" else "curl", "-q",
                        "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "1", "--max-time", "180", "--max-filesize", str(size),
                        "-o", str(path), BASE + name], check=True, stderr=subprocess.PIPE)
        budget.check_budget()
        with path.open("rb") as stream:
            if path.stat().st_size != size or hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Unexpected source")
        rows = json.loads(path.read_bytes())
        if len(rows) != 12000:
            raise ValueError("Unexpected count")
        for row in rows:
            for fact in facts(row["message_content"] or ""):
                pairs[fact] = pairs.get(fact, 0) | 1 << i
        print(name, "verified unique facts", sum(bool(mask & 1 << i) for mask in pairs.values()))
        del rows
        path.unlink()
    return pairs


def xyz(index, page):
    """Three invertible shears on a 16 × 16 × 8 lattice."""
    x, y, z = index % 16, index // 16 % 16, index // 256
    x = (x + 3*y + page) % 16
    y = (y + 5*z + x) % 16
    z = (z + x + 3*y + page) % 8
    return (z*16 + y)*16 + x


def page_bytes(values, page):
    if len(values) > 2032:
        raise ValueError("Record overflow")
    digits = [0]*2048
    for i, d in enumerate(values):
        if not 0 <= d < 3:
            raise ValueError("Invalid trit")
        digits[i] = d
        digits[2032+i%16] = (digits[2032+i%16]-d) % 3
    buf = bytearray(512)
    for i, d in enumerate(digits):
        at = xyz(i, page)
        buf[at//4] |= d << (2*(at%4))
    return base64.b64encode(buf).decode("ascii")


def ternary(n, width):
    digits = []
    for _ in range(width):
        n, d = divmod(n, 3)
        digits.append(d)
    if n:
        raise ValueError("Number outside teacher range")
    return digits


def compile_pages(pairs):
    """Train signed output weights only on observed, verified digit transitions."""
    train, quiz, cells = [], bytearray(), {}
    for (op, a, b, y), mask in sorted(pairs.items()):
        if (min(a,b)*43 + max(a,b)*19 + op*7) % 23 == 0:
            quiz.extend(struct.pack("<BHHi", op | mask << 2, a, b, y))
            continue
        train.append(ternary(3*op+mask-1, 3)+ternary(a, 11)+ternary(b, 11)+ternary(y+65535, 14))
        if op > 1:
            continue
        if op == 1 and a < b:
            a, b, y = b, a, -y
        carry = 0
        while a or b:
            a, x = divmod(a, 10)
            b, z = divmod(b, 10)
            y, label = divmod(y, 10)
            cell = ((op*2+carry)*10+x)*10+z
            carry = int(y != (a-b if op else a+b))
            target = label+10*carry
            if cells.setdefault(cell,target) != target:
                raise ValueError("Contradictory teacher transition")
        if y != carry:
            raise ValueError("Invalid terminal digit")
    weights = [1]*1600
    for cell, target in cells.items():
        weights[4*cell:4*cell+4] = [2]+ternary(target,3)
    records = [page_bytes(weights,0)]
    for i in range(0,len(train),52):
        records.append(page_bytes([d for row in train[i:i+52] for d in row],len(records)))
    return ("// Generated by tools/world/build_lab_teachers.py, see SURVEY-CREDITS.md\n"
            "// Page 0 holds the associative layer. Only the lesson runner reads the sealed quiz.\n"
            f"export const trainCount={len(train)};\nexport const tritPages=[\n"
            + "".join(f"    '{s}',\n" for s in records)
            + "];\nexport const tutorQuiz='"+base64.b64encode(quiz).decode("ascii")+"';\n")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root, ArtifactBudget(root) as budget:
        pairs = collect(budget)
        if not {1, 2, 3}.issubset(pairs.values()):
            raise ValueError("Missing teacher or no overlap")
        print("unique", len(pairs), "shared", list(pairs.values()).count(3))
        OUT.write_text(compile_pages(pairs),encoding="utf-8",newline="\n")
