"""Resumable local import of the pinned, public Qwen4 checkpoint into GG XYZ pages.

Run python -m tools.world.import_qwen4_xyz from the GG root. One staging
shard, no pickle, no HF token and no model-provided code. A stop request
is a file named STOP in the dedicated runtime directory.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import time
from urllib.request import Request, urlopen

import numpy as np

from tools.world.build_qwen4_softspace import BASE, MODEL, REV
from tools.world.build_lab_teachers import xyz

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "qwen4-xyz"
PIN = "b1a775bbb16af804ba89aee4717006cbdf30a3fdf1dbdbf80c93aff0cee1b0bd"
META = ("LICENSE", "config.json", "generation_config.json", "model.safetensors.index.json",
        "tiktoken.model", "tokenizer_config.json")
BLOCK = 16 << 20
PAGE = 2048
FORMAT = "gg.xyz.qwen4.t10.v1"


def tables():
    # 5 trits per byte, 10 trits per finite in-range BF16 scalar. Fold
    # sign onto the low bit. Refuse out-of-range data instead of clipping.
    u = np.arange(65536, dtype=np.uint32)
    folded = (u & 32767) * 2 + (u >> 15)
    codes = np.where(folded < 243**2, folded % 243 + (folded // 243) * 256, 65535)
    dec = (u & 255) + (u >> 8) * 243
    words = (dec >> 1) | ((dec & 1) << 15)
    perm = np.array([[xyz(i, page) for i in range(PAGE)] for page in range(16)])
    return codes.astype("<u2"), words.astype("<u2"), perm


ENCODE, DECODE, PERM = tables()
# Order for a whole period of the spatial permutation.
GATHER = (PERM + np.arange(16)[:, None] * PAGE).ravel()
SCATTER = GATHER.argsort()


def encode(raw):
    source = np.frombuffer(raw, dtype="<u2")
    n = len(source)
    if n % len(GATHER):
        source = np.pad(source, (0, -n % len(GATHER)))
    codes = np.take(ENCODE, source, mode="clip")
    if np.any(codes == 65535):
        raise ValueError("BF16 outside the exact ten-trit domain")
    return codes.reshape(-1, len(GATHER)).take(SCATTER, axis=1, mode="clip").reshape(-1)[:((n+2047)//2048)*2048]


def decode(page, first=0):
    """Decode complete spatial pages from any 2048-element boundary."""
    words = np.frombuffer(page, dtype="<u2").reshape(-1, PAGE)
    if not first % 16 and len(words) % 16 == 0:
        physical = words.reshape(-1, len(GATHER)).take(GATHER, axis=1, mode="clip")
        return np.take(DECODE, physical.ravel(), mode="clip")
    order = PERM[(first+np.arange(len(words))) % 16]
    return DECODE[np.take_along_axis(words, order, axis=1).ravel()]


def write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".new")
    tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def sources():
    with urlopen(f"https://huggingface.co/api/models/{MODEL}/revision/{REV}?blobs=true", timeout=40) as fd:
        info = json.loads(fd.read(2 << 20))
    items = {r["rfilename"]:r for r in info["siblings"]}
    shards = {k:[v["size"], v["lfs"]["sha256"]] for k,v in items.items() if "model-" in k}
    if info["sha"] != REV or hashlib.sha256(json.dumps(shards, sort_keys=True).encode()).hexdigest() != PIN:
        raise ValueError("Unexpected source list")
    return items


def metadata(items):
    for name in META:
        entry = items[name]
        output = ROOT / name
        if output.exists():
            data = output.read_bytes()
        else:
            with urlopen(BASE + name, timeout=60) as fd:
                data = fd.read(entry["size"] + 1)
        if "lfs" in entry:
            ok = hashlib.sha256(data).hexdigest() == entry["lfs"]["sha256"]
        else:
            ok = hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest() == entry["blobId"]
        if not ok or len(data) != entry["size"]:
            raise ValueError("Invalid metadata " + name)
        if not output.exists():
            tmp = ROOT / (name + ".new")
            tmp.write_bytes(data)
            os.replace(tmp, output)


def space(need=0):
    if (ROOT / "STOP").exists():
        raise InterruptedError("STOP")
    if shutil.disk_usage(ROOT).free < need + (16 << 30):
        raise OSError("Insufficient free disk space")


def fetch(name, size, number):
    space()
    start = number*BLOCK
    length = min(BLOCK, size-start)
    path = ROOT / f"{name}.{number}.chunk"
    if path.exists() and path.stat().st_size == length:
        return length
    span = f"{start}-{start+length-1}"
    for i in range(5):
        try:
            space(length)
            req = Request(BASE + name, headers={"Range":"bytes="+span, "Accept-Encoding":"identity"})
            with urlopen(req, timeout=95) as fd:
                if fd.status != 206 or fd.headers.get("Content-Range") != f"bytes {span}/{size}":
                    raise ValueError("Range mismatch")
                tmp = path.with_suffix(".partial")
                with tmp.open("wb") as target:
                    remaining = length
                    while remaining:
                        chunk = fd.read(min(1 << 20, remaining))
                        if not chunk:
                            raise OSError("Short read")
                        target.write(chunk)
                        remaining -= len(chunk)
                    if fd.read(1):
                        raise ValueError("Range overflow")
                os.replace(tmp, path)
                return length
        except InterruptedError:
            raise
        except (OSError, EOFError, http.client.HTTPException) as error:
            if i == 4 or getattr(error, "code", 0) in (401, 403, 404):
                raise
            time.sleep(min(35, 3 * (2**i)))


def convert(name, size, expected, shard):
    files = [ROOT / f"{name}.{i}.chunk" for i in range((size+BLOCK-1)//BLOCK)]
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.read_bytes())
    if digest.hexdigest() != expected:
        raise ValueError("Source verification failed for " + name)
    head = files[0].read_bytes()
    offset = 8+int.from_bytes(head[:8], "little")
    if offset > len(head):
        raise ValueError("Invalid header")
    entries = json.loads(head[8:offset])
    entries.pop("__metadata__", None)
    selected = {k:e for k,e in entries.items() if k.startswith("model.language_model.") or k=="lm_head.weight"}
    tmp = ROOT / f"{shard}.xyz.new"
    rows = {}
    out_hash = hashlib.sha256()
    with tmp.open("wb") as out:
        for key, entry in sorted(selected.items(), key=lambda x:x[1]["data_offsets"][0]):
            a,b = entry["data_offsets"]
            dtype = entry["dtype"]
            if dtype not in ("BF16","I64","I32","F32") or not 0 <= a < b <= size-offset:
                raise ValueError("Unsupported tensor " + key)
            a+=offset
            b+=offset
            record = {"offset":out.tell(), "shape":entry["shape"], "dtype":dtype, "bytes":b-a}
            while a < b:
                space()
                n = min(BLOCK, b-a)
                raw = bytearray()
                while len(raw)<n:
                    number, at = divmod(a, BLOCK)
                    with files[number].open("rb") as f:
                        f.seek(at)
                        buf = f.read(min(n-len(raw), BLOCK-at))
                        if not buf:
                            raise ValueError("Truncated block")
                        raw.extend(buf)
                        a+=len(buf)
                if dtype=="BF16":
                    packed = encode(raw)
                    if decode(packed)[:n//2].tobytes() != raw:
                        raise ValueError("XYZ roundtrip failed")
                    buf = packed.tobytes()
                else:
                    buf = bytes(raw)
                out_hash.update(buf)
                out.write(buf)
            rows[key] = record
    target = ROOT / f"{shard}.xyz"
    os.replace(tmp, target)
    write_json(ROOT/f"{shard}.json", {"format":FORMAT, "revision":REV, "file":target.name,
                "size":target.stat().st_size,"digest":out_hash.hexdigest(), "weights":rows})
    for f in files:
        f.unlink()


def run():
    ROOT.mkdir(parents=True, exist_ok=True)
    status = ROOT / "progress.json"
    state = {"revision":REV, "phase":"metadata", "done":[], "bytes":0, "total":0}
    write_json(status,state)
    try:
        items = sources()
        metadata(items)
        order = [33,32,31,11,*range(12,31),*range(1,11)]
        state["total"] = sum(items[f"model-{i:05d}-of-00033.safetensors"]["size"] for i in order)
        with ThreadPoolExecutor(8) as pool:
            def submit(number):
                name = f"model-{number:05d}-of-00033.safetensors"
                if (ROOT / f"{number}.json").exists():
                    return []
                n = items[name]["size"]
                space(n*3)
                return [pool.submit(fetch,name,n,i) for i in range((n+BLOCK-1)//BLOCK)]

            pending = []
            for pos,shard in enumerate(order):
                name = f"model-{shard:05d}-of-00033.safetensors"
                size = items[name]["size"]
                index = ROOT / f"{shard}.json"
                state.update(phase="download",shard=shard,partial=0,shard_size=size)
                if not index.exists():
                    space(size*2)
                    jobs = pending or submit(shard)
                    try:
                        for task in as_completed(jobs):
                            state["partial"]+=task.result()
                            write_json(status,state)
                    finally:
                        for task in jobs:
                            task.cancel()
                    state["phase"]="encode"
                    write_json(status,state)
                    pending = submit(order[pos+1]) if pos+1<len(order) else []
                    convert(name,size,items[name]["lfs"]["sha256"],shard)
                row = json.loads(index.read_text("utf-8"))
                if row["format"]!=FORMAT or row["revision"]!=REV or (ROOT / f"{shard}.xyz").stat().st_size!=row["size"]:
                    raise ValueError("Incomplete XYZ")
                state["done"].append(shard)
                state["bytes"]+=size
                state["partial"]=0
                write_json(status,state)
        state.update(phase="complete")
        write_json(status,state)
    except Exception as exc:
        state.update(phase="stopped",error=type(exc).__name__,http=getattr(exc,"code",None))
        write_json(status,state)
        raise


if __name__ == "__main__":
    run()
