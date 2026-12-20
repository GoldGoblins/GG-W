"""Prepare the globe's ETOPO 2022 surface heights without retaining raw tiles.

Run from the GG root with python -m tools.world.build_relief. Read the
one-arcminute global NOAA product in bounded, contiguous HTTP ranges.
Only the reduced grid and the Nordic inset are part of the application.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

import numpy as np
from PIL import TiffImagePlugin
from backend.test_artifact_budget import ArtifactBudget

URL = ("https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/"
       "60s_surface_elev_gtif/ETOPO_2022_v1_60s_N90W180_surface.tif")
OUT = Path(__file__).resolve().parents[2] / "qml/components/engine/RelationCloudReliefData.js"
W, H, SIDE = 21600, 10800, 256
STEP = 4
WEST, SOUTH, EAST, NORTH = 4, 52, 32, 72


def fetch(begin, end):
    size = end - begin
    result = subprocess.run(
        ["curl.exe", "--disable", "--proto", "=https", "--silent", "--fail",
         "--connect-timeout", "15", "--max-time", "40", "--max-filesize", str(size),
         "--range", f"{begin}-{end-1}", "--write-out", "%{http_code}", URL],
        timeout=45, capture_output=True)
    if result.returncode or len(result.stdout) != size+3 or result.stdout[-3:] != b"206":
        raise RuntimeError(f"Bad partial response at {begin} ({result.returncode})")
    return result.stdout[:-3]


def directory():
    header = fetch(0, 524288)
    tags = TiffImagePlugin.ImageFileDirectory_v2(header[:8])
    stream = io.BytesIO(header)
    stream.seek(struct.unpack_from("<I", header, 4)[0])
    tags.load(stream)
    for k, expected in {256: W, 257: H, 258: (32,), 259: 8, 277: 1, 317: 3,
                        322: SIDE, 323: SIDE, 339: (3,), 33550: (1/60,1/60,1),
                        33922: (0,0,0,-180,90,0)}.items():
        if not np.allclose(tags[k], expected, atol=1e-14, rtol=0):
            raise ValueError(f"Unsupported ETOPO tag {k}")
    entries = sorted((o, o+n, i) for i,(o,n) in enumerate(zip(tags[324], tags[325], strict=True)))
    if len(entries) != ((H+SIDE-1)//SIDE)*((W+SIDE-1)//SIDE):
        raise ValueError("Unexpected tile count")
    return entries


def blocks(entries):
    group = []
    for entry in entries:
        if group and entry[1]-group[0][0] > 1024**2:
            yield group
            group = []
        group.append(entry)
    if group:
        yield group


def tile(data):
    # TIFF floating-point predictor. Rebuild the byte planes before
    # de-interleaving, then interpret samples in most-significant-byte order.
    raw = np.frombuffer(zlib.decompress(data), "u1").reshape(SIDE, SIDE*4)
    flat = raw.cumsum(axis=1, dtype="u1")
    return flat.reshape(SIDE, 4, SIDE).transpose(0,2,1).copy().view(">f4").reshape(SIDE,SIDE)


def part(origin, end):
    """Retry a stalled transfer in smaller pieces, without repeating other ranges."""
    try:
        return fetch(origin, end)
    except (RuntimeError, subprocess.TimeoutExpired):
        if end-origin <= 192*1024:
            raise
        mid = (origin+end)//2
        return part(origin,mid) + part(mid,end)


def ranges(budget):
    # At most three independent read-only requests, and a bounded
    # number of out-of-order results even when a request stalls.
    it = iter(blocks(directory()))
    with ThreadPoolExecutor(max_workers=3) as pool:
        while True:
            batch = []
            for _ in range(12):
                group = next(it, None)
                if group is None:
                    break
                batch.append((group, pool.submit(part, group[0][0],group[-1][1])))
            if not batch:
                return
            for group, future in batch:
                budget.check_budget()
                yield group, future.result()


def load(budget):
    heights = np.full((H//STEP, W//STEP), np.nan, np.float32)
    inset = np.full(((NORTH-SOUTH)*60, (EAST-WEST)*60), np.nan, np.float32)
    y0, x0 = (90-NORTH)*60, (180+WEST)*60
    weights = np.sin(np.deg2rad((np.arange(H)+.5)/60)).reshape(H//STEP, STEP)
    weights /= weights.sum(axis=1, keepdims=True)
    total = 0
    for j, (group, payload) in enumerate(ranges(budget)):
        origin = group[0][0]
        for start, stop, index in group:
            y, x = divmod(index, (W+SIDE-1)//SIDE)
            y *= SIDE
            x *= SIDE
            z = tile(payload[start-origin:stop-origin])[:H-y, :W-x]
            h, w = z.shape
            if z.min() < -11500 or z.max() > 9000 or not np.isfinite(z).all():
                raise ValueError(f"Bad NOAA samples at {x},{y}")
            # Area weighting by latitude, including polar cells.
            band = z.reshape(h//STEP,STEP,w//STEP,STEP).mean(axis=-1)
            heights[y//STEP:(y+h)//STEP,x//STEP:(x+w)//STEP] = (
                band*weights[y//STEP:(y+h)//STEP,:,None]).sum(axis=1)
            ya,yb = max(y,y0),min(y+h,y0+inset.shape[0])
            xa,xb = max(x,x0),min(x+w,x0+inset.shape[1])
            if xa < xb and ya < yb:
                inset[ya-y0:yb-y0,xa-x0:xb-x0] = z[ya-y:yb-y,xa-x:xb-x]
        total += len(payload)
        budget.check_budget()
        if j%40 == 0:
            print(total//1048576, "MiB processed", flush=True)
    if not np.isfinite(heights).all() or not np.isfinite(inset).all():
        raise ValueError("Incomplete coverage")
    return heights, inset

# A 30 x 30 tile uses a two-dimensional signed delta and a bit width per
# row. Align tile boundaries for fast windowed decoding in workers.
N = 30


def encode(blocks):
    out = bytearray()
    offsets = []
    for grid in blocks:
        values = np.rint(grid).astype(np.int32)
        h, w = values.shape
        cells = values.reshape(h//N,N,w//N,N).transpose(0,2,1,3).reshape(-1,N,N)
        cells[:,:,1:] -= cells[:,:,:-1]
        cells[:,1:,:] -= cells[:,:-1,:]
        for cell in cells:
            offsets.append(len(out)//3)
            bits = np.array([int(m).bit_length() for m in ((cell<<1) ^ (cell>>31)).max(axis=1)],"u1")
            out.extend(bits.tobytes())
            number = (cell<<1) ^ (cell>>31)
            shift = np.arange(17)
            planes = (number[:,:,None]>>shift)&1
            keep = np.broadcast_to(shift < bits[:,None,None], planes.shape)
            out.extend(np.packbits(planes[keep], bitorder="little").tobytes())
            out.extend(bytes(-len(out)%3))
    offsets.append(len(out)//3)
    return offsets, bytes(out)


def decode(offsets, raw, shape, start):
    h,w = shape
    result = np.empty((h,w),np.int16)
    shift = np.arange(17)
    for i in range(h//N*w//N):
        y,x = divmod(i,w//N)
        chunk = raw[offsets[start+i]*3:offsets[start+i+1]*3]
        width = np.frombuffer(chunk[:N],"u1")
        keep = np.broadcast_to(shift < width[:,None,None], (N,N,17))
        planes = np.zeros(keep.shape,"u1")
        planes[keep] = np.unpackbits(np.frombuffer(chunk[N:],"u1"),bitorder="little")[:keep.sum()]
        number = (planes<<shift).sum(axis=2)
        d = (number>>1) ^ -(number&1)
        result[y*N:y*N+N,x*N:x*N+N] = d.cumsum(axis=1).cumsum(axis=0)
    return result


def read_product():
    data = OUT.read_text(encoding="utf-8").splitlines()
    offsets = json.loads(data[1].split("=")[1].rstrip(";"))
    raw = base64.b64decode(data[2].split("'")[1], validate=True)
    return (decode(offsets,raw,(H//STEP,W//STEP),0),
            decode(offsets,raw,((NORTH-SOUTH)*60,(EAST-WEST)*60),H*W//(STEP*N)**2))


def build():
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
        heights, inset = load(budget)
        offsets, raw = encode((heights, inset))
        start = 0
        for grid in (heights,inset):
            restored = decode(offsets,raw,grid.shape,start)
            if np.max(np.abs(grid-restored)) > .501:
                raise ValueError("Height encoding drift")
            start += grid.size//(N*N)
            print(grid.shape, float(grid.min()), float(grid.max()))
        text = ("// NOAA ETOPO 2022. Generated by tools/world/build_relief.py. See SURVEY-CREDITS.md.\n"
                "export const offset=" + json.dumps(offsets,separators=(",",":")) +
                ";\nexport const data='" + base64.b64encode(raw).decode("ascii") + "';\n")
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(len(text), "bytes", start, "tiles", budget.check_budget()["artifact_bytes"], "scratch")


if __name__ == "__main__":
    build()
