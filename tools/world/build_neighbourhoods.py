"""Offline Overture extracts for the same simulation in the chart and flight view.

python -m tools.world.build_neighbourhoods
No HTTP in the renderer. The builder reads byte ranges of the published PMTiles
v3 archives. Keep the independent ODbL database and corresponding extraction
code together. Sources and descriptions in SURVEY-CREDITS.md.
"""
from __future__ import annotations

from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import gzip
from itertools import accumulate, islice
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
import zlib

from backend.test_artifact_budget import ArtifactBudget
from tools.world.build_history import ENGINE

DATA = "https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/2026-12-16.0/"
Z = 14
N = 2**Z
D = 4096


def get(theme, pos, size):
    if not 0 < size < 96*2**20:
        raise ValueError("range length")
    end = pos+size-1
    for _ in range(3):
        data = subprocess.run([
            "curl.exe" if os.name == "nt" else "curl", "--disable",
            "--max-time", "180", "--proto", "=https", "--proto-redir", "=https",
            "--fail", "--silent", "--max-filesize", str(size),
            "--range", f"{pos}-{end}", "--output", "-", "--write-out", "%{http_code}",
            DATA + theme + ".pmtiles"
        ], capture_output=True, timeout=190)
        if not data.returncode and len(data.stdout) == size+3 and data.stdout[-3:] == b"206":
            return data.stdout[:-3]
    raise ValueError((theme, pos, size, "range failed"))


def hilbert(x, y, z=Z):
    index = (4**z-1)//3
    for k in range(z-1, -1, -1):
        a, b = (x >> k) & 1, (y >> k) & 1
        index += ((3*a) ^ b) << (2*k)
        if not b:
            x, y = (~y, ~x) if a else (y, x)
    return index


def varints(data):
    n = sh = 0
    for c in data:
        if c < 128:
            yield n | (c << sh)
            n = sh = 0
        else:
            n |= (c & 127) << sh
            sh += 7
    if sh:
        raise ValueError("short varint")


def directory(data):
    ints = varints(gzip.decompress(data))
    n = next(ints)
    ids = list(accumulate(islice(ints, n)))
    run = list(islice(ints, n))
    size = list(islice(ints, n))
    pos = list(ints)
    if len(pos) != n or not n or not pos[0]:
        raise ValueError("invalid PMTiles directory")
    for k, off in enumerate(pos):
        pos[k] = off-1 if off else pos[k-1]+size[k-1]
    return ids, run, pos, size


class PMTiles:
    def __init__(self, theme, pages=True):
        self.theme = theme
        header = get(theme, 0, 16384)
        if header[:8] != b"PMTiles\x03" or header[97:100] != bytes([2, 2, 1]):
            raise ValueError("expected PMTiles 3 with gzipped vector tiles")
        a, b, _, _, self.leaf0, size, self.first = struct.unpack_from("<7Q", header, 8)
        self.root = directory(header[a:a+b])
        self.pages = get(theme, self.leaf0, size) if pages else None
        self.last = self.leaf = None

    def find(self, key):
        d = self.root
        for _ in range(4):
            i = bisect_right(d[0], key)-1
            if i < 0:
                return None
            n, p, k = d[1][i], d[2][i], d[3][i]
            if n:
                return (self.first+p, k) if key < d[0][i]+n else None
            if p != self.last:
                self.leaf = directory(self.pages[p:p+k] if self.pages else get(self.theme, self.leaf0+p, k))
                self.last = p
            d = self.leaf
        raise ValueError("PMTiles directory depth")


def mercator(lon, lat, n=N):
    y = math.asinh(math.tan(math.radians(lat)))/math.pi
    return (lon+180)*n/360, (1-y)*n/2


# MVT layer/feature tags and geometry are packed fields in proto2. Only
# decode the properties used by the engine, ignoring names and identifiers.
def fields(blob):
    i = 0
    while i < len(blob):
        tag = blob[i]
        i += 1
        if tag >= 128:
            tag = (tag & 127)+(blob[i] << 7)
            i += 1
        kind = tag & 7
        if kind in (0, 2):
            v, shift = blob[i], 0
            i += 1
            if v >= 128:
                v &= 127
                while True:
                    c = blob[i]
                    i += 1
                    shift += 7
                    v |= (c & 127) << shift
                    if c < 128:
                        break
            if kind:
                v, i = blob[i:i+v], i+v
        elif kind == 1:
            v, i = struct.unpack_from("<d", blob, i)[0], i+8
        elif kind == 5:
            v, i = struct.unpack_from("<f", blob, i)[0], i+4
        else:
            raise ValueError("unexpected wire type")
        yield tag >> 3, v
    if i != len(blob):
        raise ValueError("truncated message")


def value(blob):
    tag, v = next(fields(blob))
    if tag == 6:
        return (v >> 1) ^ -(v & 1)
    if tag == 1:
        return v.decode("utf8")
    return v


def features(tile, layers):
    for tag, layer in fields(gzip.decompress(tile)):
        if tag != 3:
            continue
        chunks = list(fields(layer))
        name = next(v for k,v in chunks if k == 1).decode()
        if name not in layers:
            continue
        keys = [v.decode() for k,v in chunks if k == 3]
        values = [value(v) for k,v in chunks if k == 4]
        extent = next((v for k,v in chunks if k == 5), D)
        if extent != D:
            raise ValueError(("extent", extent))
        for t, f in chunks:
            if t != 2:
                continue
            tags = dict(fields(f))
            ids = varints(tags.get(2,b""))
            attrs = {keys[k]:values[v] for k,v in zip(ids,ids) if keys[k] in layers[name]}
            yield name, attrs, tags.get(3), tags[4]


def regions():
    raw = (ENGINE / "RelationCloudPlaces.js").read_text(encoding="utf-8")
    grid = json.loads(raw.split("const cells=",1)[-1].rsplit(",",1)[0] + "}")
    # Deliberately stratify. A population-only threshold skips whole countries.
    ranked = []
    for group in grid.values():
        for row in group.splitlines():
            name, _, country, y, x, pop = row.split("|")
            ranked.append((int(pop), country, name, int(x)/1e5, int(y)/1e5))
    seen = Counter()
    for pop, country, name, lon, lat in sorted(ranked, reverse=True):
        if abs(lat)>84:
            continue
        if seen[country] < (40 if country in ("SE","FI") else 4) or pop>=800000:
            yield country, name, lon, lat
        seen[country] += 1


def coverage():
    keys = set()
    for country, name, lon, lat in regions():
        x,y = mercator(lon,lat)
        reach = min(1.6, (3250 if name in ("Stockholm", "Göteborg", "Helsinki", "Copenhagen", "Oslo") else 680) /
                    (math.cos(math.radians(lat))*40075016.7/N))
        for i in range(math.floor(x-reach), math.floor(x+reach)+1):
            for j in range(math.floor(y-reach), math.floor(y+reach)+1):
                keys.add((i%N,j))
    return keys

BUILDING = {'height', 'num_floors', 'min_height', 'min_floor', 'is_underground',
            'id', 'building_id', 'class'}
THEMES = {
    'buildings': ('Towns', 14, {'building': BUILDING, 'building_part': BUILDING}),
    'transportation': ('Streets', 14, {'segment': {'class', 'subtype', 'is_bridge', 'is_tunnel'}}),
    'base': ('CityWater', 13, {'water': {'class', 'subtype', 'is_salt'}}),
    'parks': ('CityParks', 12, {k: {'class','subtype'} for k in ('land_use','land','land_cover','water')}),
}
# Polygon walls are clipped by the engine to the logical tile, never to the
# buffer. Flags 1: supplied height 2: floors 3: estimate. Bit 2: building part.
RECORD = struct.Struct('<BHHI')
MAGIC = b"GGURB001"


def height(a):
    p = max(0, a.get('min_height') or 3.1*(a.get('min_floor') or 0))
    h, k = a.get('height'), 1
    if not h or h<=0:
        n = a.get('num_floors')
        if n and n>0:
            h, k = n*3.1, 2
        else:
            c = a.get('class')
            h = 3.3 if c in ('garage', 'shed', 'garages', 'barn', 'carport') else 10 if c in (
                'commercial', 'industrial', 'warehouse', 'apartments', 'office', 'school') else 6.6
            k = 3
    if h>=2000 or p>=h:
        return None
    return k, round(10*p), max(round(10*p)+1,round(10*h))


def compact(theme, raw):
    def item(layer, a, kind, g):
        cat, sub = a.get('class'), a.get('subtype')
        if theme == 'buildings':
            if kind!=3 or a.get('is_underground'):
                return
            h = height(a)
            if h:
                k, z0, z1 = h
                part = layer=='building_part'
                return k+4*part, z0, z1, a.get('building_id' if part else 'id'), g
        elif theme == 'transportation':
            if kind!=2 or a.get('is_tunnel') or sub not in ('road','rail'):
                return
            k = 12 if sub=='rail' else 8 if cat in ('motorway','trunk') else 9 if cat in (
                'primary','secondary','tertiary') else 10 if cat in (
                'residential','service','living_street','unclassified','unknown') else 11
            return k+16*bool(a.get('is_bridge')),0,0,None,g
        elif theme == 'parks':
            if kind!=3:
                return
            if layer=='water':
                k = 33 if cat=='ocean' else 34 if cat in ('river','canal') or sub in ('river','canal') else 35
            elif layer=='land_use' and (sub in ('park','garden') or cat in (
                'garden','park','nature_reserve','village_green','golf_course','recreation_ground','allotments')):
                k = 32
            elif layer in ('land','land_cover') and sub in ('forest','shrub','grassland'):
                k = 48 if sub=='forest' else 64
            else:
                return
            return k,0,0,None,g
        elif kind in (2,3):
            return 13 if kind==3 else 14 if cat in ('river','canal') else 15,0,0,None,g

    rows = [r for f in features(raw, THEMES[theme][2]) if (r:=item(*f))]
    parents = {key for k, _, _, key, _ in rows if key and 4<k<8}
    buf = bytearray()
    counts = Counter()
    for k, z0, z1, key, g in rows:
        # Keep as a footprint if some parts may be missing. Extrude only
        # the individual parts when they exist for a given parent.
        if k<4 and key in parents:
            z0, z1 = 0, 1
        counts[k]+=1
        buf.extend(RECORD.pack(k,z0,z1,len(g)))
        buf.extend(g)
    payload = gzip.compress(buf, compresslevel=5, mtime=0)
    if gzip.decompress(payload) != buf:
        raise ValueError("tile round trip")
    return payload,counts


def group_ranges(entries):
    start = end = 0
    group = []
    for pos, size, key in sorted(entries):
        if group and (pos>end+16384 or pos+size-start>2**21):
            yield start,end-start,group
            group = []
        if not group:
            start,end = pos,pos
        end = max(end,pos+size)
        group.append((pos-start,size,key))
    if group:
        yield start,end-start,group


def verify(file, entries):
    with file.open('rb') as f:
        marker,n = struct.unpack('<8sI',f.read(12))
        if marker!=MAGIC or n!=len(entries):
            raise ValueError("tile header")
        rows = list(struct.iter_unpack('<3I',f.read(12*n)))
        if sorted(key for _,_,key in entries)!=[key for key,_,_ in rows]:
            raise ValueError("tile index")
        counts = Counter()
        for key, off, size in rows:
            if f.tell()!=off:
                raise ValueError("tile offset")
            raw = gzip.decompress(f.read(size))
            j = 0
            while j<len(raw):
                k,z0,z1,m = RECORD.unpack_from(raw,j)
                counts[k]+=1
                j+=RECORD.size+m
            if j!=len(raw):
                raise ValueError("tile length")
        if f.read(1):
            raise ValueError("trailing bytes")
    return counts


def build(theme, selected, batch, replace, budget):
    name,z,_ = THEMES[theme]
    n = 1<<z
    start = 1<<(14-z)
    tiles = {(x//start, y//start) for x,y in selected}
    archive = 'base' if theme == 'parks' else theme
    db = PMTiles(archive)
    bins = [[] for _ in range(8)]
    for code,x,y in sorted((hilbert(x,y,z),x,y) for x,y in tiles):
        r=db.find(code)
        if r:
            bins[x*8//n].append((*r,y*n+x))
    del db

    def load(span):
        off, size, group = span
        raw = get(archive,off,size)
        return [(key,*compact(theme,raw[j:j+m])) for j,m,key in group]

    totals = Counter()
    for lane in (4,3,2,6,5,7,1,0):
        entries = bins[lane]
        out = ENGINE / f"RelationCloud{name}{lane}.bin"
        if out.exists() and not replace:
            totals.update(verify(out,entries))
            continue
        chunks = {}
        counts = Counter()
        spans = list(group_ranges(entries))
        print(name,lane,'tiles',len(entries),'ranges',len(spans),flush=True)
        for i in range(0,len(spans),32):
            for result in batch.map(load,spans[i:i+32]):
                for key, payload, c in result:
                    chunks[key]=payload
                    counts.update(c)
            if i%320==0:
                budget.check_budget()
                print(i,len(chunks),'tiles',counts.total(),'features',flush=True)
        offset = 12+12*len(chunks)
        tmp = budget.path / out.name
        with tmp.open("wb") as f:
            f.write(struct.pack('<8sI',MAGIC,len(chunks)))
            for key, payload in sorted(chunks.items()):
                f.write(struct.pack('<3I',key,offset,len(payload)))
                offset += len(payload)
            for key, payload in sorted(chunks.items()):
                f.write(payload)
        del chunks
        budget.check_budget()
        if verify(tmp,entries)!=counts:
            raise ValueError("changed feature count")
        os.replace(tmp,out)
        print(name,lane,len(entries),counts.total(),offset,dict(counts),flush=True)
        totals.update(counts)
    print(name,len(tiles),sum(map(len,bins)),totals.total(),dict(totals),flush=True)


if __name__ == '__main__':
    args = [k for k in sys.argv[1:] if k!='--replace'] or list(THEMES)
    selected = coverage()
    with ArtifactBudget(ENGINE.resolve()) as budget, ThreadPoolExecutor(3 if args==['parks'] else 6) as pool:
        for main in args:
            build(main,selected,pool,'--replace' in sys.argv,budget)
