"""Build the offline global inland water layers, using their published WGS84 geometry.

python -m tools.world.build_lakes lakes [original.zip]
Builds in owned scratch. Only the indexed atlas is distributed. Titles, sources,
attribution, dates, selection rules and known gaps are in SURVEY-CREDITS.md.
"""
from __future__ import annotations

import collections
import contextlib
import gzip
import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

from backend.test_artifact_budget import ArtifactBudget
from tools.world.build_history import ENGINE

LAKES = "https://data.hydrosheds.org/file/hydrolakes/HydroLAKES_polys_v10_shp.zip"
RIVERS = "https://ndownloader.figshare.com/files/20087486"
OBSERVED = "https://zenodo.org/records/7016548/files/GLAKES.rar?download=1"
JARVI, UOMA, JOKI = ["https://wwwd3.ymparisto.fi/d3/gis_data/spesific/ranta10jarvet.zip","https://wwwd3.ymparisto.fi/d3/gis_data/spesific/uomaverkosto.zip","https://wwwd3.ymparisto.fi/d3/gis_data/spesific/ranta10joet.zip"]
MASK = 'https://zenodo.org/records/1297434/files/GRWL_mask_V01.01.zip?download=1'
WIDTH = 'https://zenodo.org/records/1297434/files/GRWL_summaryStats_V01.01.zip?download=1'
GLAST = 'https://zenodo.org/records/8322038/files/daily_LSWT_data.mat'
SIZE = {GLAST:2297982741, MASK:393801516, WIDTH:43194162, JARVI:343936372, UOMA:74687258, JOKI:219872496,
        LAKES: 820295132, RIVERS: 2418581202, OBSERVED: 1832752837}
DEGREE = 100000  # precision of the stored line, not survey accuracy
TILE = 2


def raw_archive(budget, url, original=None):
    """Bound downloads even for servers which silently ignore a byte range."""
    n = SIZE[url]
    if original:
        path = Path(original)
        if path.stat().st_size != n:
            raise ValueError("Check release and archive length")
        return path
    path = budget.path / ("source.rar" if url == OBSERVED else "source.zip")
    block = 32 * 2**20
    with path.open("xb") as stream:
        for i in range(0, n, block):
            stop = min(i+block, n)
            size = stop-i
            for _ in range(3):
                result = subprocess.run([
                    "curl.exe" if os.name == "nt" else "curl", "--disable",
                    "--max-time", "180", "--proto", "=https", "--proto-redir", "=https",
                    "--location", "--fail", "--silent", "--max-filesize", str(size),
                    "--range", f"{i}-{stop-1}", "--output", "-", "--write-out", "%{http_code}", url
                ], capture_output=True, timeout=190)
                if (not result.returncode and len(result.stdout) == size+3
                        and result.stdout[-3:] == b"206"):
                    stream.write(memoryview(result.stdout)[:-3])
                    del result
                    break
            else:
                raise RuntimeError(f"Unable to read complete data block at {i}")
            if stop == n or (i//block) % 8 == 0:
                stream.flush()
                budget.check_budget()
                print("source MiB", stop//2**20, flush=True)
    return path


def dbf(stream):
    header = stream.read(32)
    count, start, size = struct.unpack_from("<IHH", header, 4)
    header += stream.read(start-32)
    cols, cursor = {}, 1
    for pos in range(32, start-1, 32):
        key = header[pos:pos+11].split(b"\0")[0].decode("ascii")
        n = header[pos+16]
        cols[key] = slice(cursor, cursor+n)
        cursor += n
    if cursor != size or size > 4096 or count > 9000000:
        raise ValueError("Bad DBF header")
    return count, size, cols


def records(db, shp, shape, fields, budget):
    """Process paired shape and DBF records incrementally, checking alignment."""
    count, size, keys = dbf(db)
    columns = [keys[k] for k in fields.split()]
    header = shp.read(100)
    if struct.unpack_from("<i", header, 32)[0] != shape:
        raise ValueError("Bad shape header")
    for j in range(count):
        raw = db.read(size)
        head = shp.read(52)
        seq, length = struct.unpack_from(">II", head)
        code, west, south, east, north, n, m = struct.unpack_from("<i4dii", head, 8)
        if (len(raw) != size or raw[0] != 32 or seq != j+1 or code != shape or n <= 0
                or m > 5000000 or 8+2*length != 52+4*n+16*m or n > m):
            raise ValueError(f"Misaligned feature {j+1}")
        cuts = struct.unpack(f"<{n}i", shp.read(n*4))
        xy = shp.read(m*16)
        if len(xy) != m*16 or cuts[0] != 0:
            raise ValueError("Truncated geometry")
        yield [raw[c] for c in columns], (west, south, east, north), (*cuts[1:], m), xy
        if j%250000 == 249999:
            budget.check_budget()
            print("processed", j+1, "of", count, flush=True)
    if db.read() not in (b"", b"\x1a") or shp.read(1):
        raise ValueError("Unexpected trailing data")


def integer(out, value):
    while value >= 128:
        out.append(128 | (value & 127))
        value >>= 7
    out.append(value)


def delta(out, n):
    integer(out, 2*n if n >= 0 else -2*n-1)


def pack_ring(xy, ends, *, reject_slivers=False):
    """Quantize once, then use the stored geometry even for the landing test."""
    parts, xs, ys, p = [], [], [], 0
    for x, y in struct.iter_unpack("<dd", xy):
        point = round(x*DEGREE), round(y*DEGREE)
        if not xs or point != (xs[-1], ys[-1]):
            xs.append(point[0])
            ys.append(point[1])
        p += 1
        if p == ends[len(parts)]:
            if len(xs) > 1 and (xs[0], ys[0]) == (xs[-1], ys[-1]):
                xs.pop()
                ys.pop()
            parts.append((xs, ys))
            xs, ys = [], []
    rings = [(x,y) for x,y in parts if len(x) >= 3]
    if not rings:
        if reject_slivers:
            return [], None
        raise ValueError("Degenerate lake")
    out = bytearray()
    integer(out, len(rings))
    for xs, ys in rings:
        integer(out, len(xs))
        x = y = 0
        for a,b in zip(xs,ys):
            delta(out, a-x)
            delta(out, b-y)
            x, y = a,b
    return rings, out


def landing(rings, box):
    # The midpoint of the widest wet interval on a scanline. A polygon
    # centroid or bounding box centre can be on an island or a dry bank.
    west, south, east, north = box
    for y in (round(.5*(south+north)*DEGREE),
              *(round(.5*(min(ys)+max(ys))) for _,ys in rings[:4])):
        cross = []
        for xs,ys in rings:
            b = ys[-1]
            for i,a in enumerate(ys):
                if (a>y) != (b>y):
                    cross.append(xs[i] + (y-a)*(xs[i-1]-xs[i])/(b-a))
                b = a
        cross.sort()
        best = max(zip(cross[::2],cross[1::2]), key=lambda r:r[1]-r[0], default=None)
        if best and best[0] < round(.5*sum(best)) < best[1]:
            return round(.5*sum(best)), y
    # Search all quantized lines only for slivers and multipart features.
    for xs,ys in rings:
        if max(ys)-min(ys)<2:
            continue
        row = round(.5*(min(ys)+max(ys)))
        cuts = sorted(xs[i]+(row-a)*(xs[i-1]-xs[i])/(ys[i-1]-a)
                      for i,a in enumerate(ys) if (a>row)!=(ys[i-1]>row))
        for left,right in zip(cuts[::2],cuts[1::2]):
            if left < round(.5*(left+right)) < right:
                return round(.5*(left+right)),row
    raise ValueError("Cannot place wet sample")


def tile(lon,lat,step=TILE):
    return min(int(180//step)-1, int((lat+90)//step))*int(360//step)+int((lon+180)//step)%int(360//step)


class Blocks:
    """Small independently compressed blocks with a spatial index and exact file bounds."""
    def __init__(self, step=TILE):
        self.step = step
        self.payload = collections.defaultdict(bytearray)
        self.coverage = collections.defaultdict(set)
        self.count = 0

    def add(self, box, header, geometry):
        west, south, east, north = box
        step = self.step
        block = tile(.5*(west+east),.5*(south+north),step)
        for x in range(math.floor((west+180)/step),math.floor((east+180)/step)+1):
            for y in range(math.floor((south+90)/step),math.floor((north+90)/step)+1):
                self.coverage[y*int(360//step)+x%int(360//step)].add(block)
        out = self.payload[block]
        out.extend(header)
        integer(out, len(geometry))
        out.extend(geometry)
        self.count += 1
        return block

    def save(self, budget, name, metadata):
        directory, chunks, cursor, longest = {}, [], 0, 0
        for key in sorted(self.payload):
            body = self.payload.pop(key)
            if isinstance(body,tuple):
                packed,raw_size = body
            else:
                packed,raw_size = gzip.compress(body, compresslevel=5, mtime=0),len(body)
            directory[key] = [cursor,len(packed),raw_size]
            longest = max(longest,raw_size)
            cursor += len(packed)
            chunks.append(packed)
        index = dict(metadata, format=name, count=self.count, tile=self.step,
                     coverage={k:sorted(v) for k,v in self.coverage.items()}, blocks=directory)
        catalogue = gzip.compress(json.dumps(index, ensure_ascii=False, separators=(",",":")).encode(),
                                  compresslevel=5, mtime=0)
        final = ENGINE / f"RelationCloud{name}.bin"
        path = budget.path / final.name
        with path.open("xb") as file:
            file.write(struct.pack("<4sII",b"GGH1",len(catalogue),cursor))
            file.write(catalogue)
            file.writelines(chunks)
        print(name, self.count, "compressed", path.stat().st_size, "index", len(catalogue),
              "max raw block", longest, "scratch", budget.check_budget()["artifact_bytes"])
        path.replace(final)


def lake_layers(budget, path):
    layer = Blocks()
    names, countries, surfaces, stats = [], {}, {}, collections.defaultdict(collections.Counter)
    known = estimated = vertices = 0
    fields = ("Hylak_id Lake_name Country Lake_type Lake_area Shore_len Vol_total Vol_src "
              "Depth_avg Dis_avg Elevation Wshd_area Pour_long Pour_lat")
    with zipfile.ZipFile(path) as book, contextlib.ExitStack() as stack:
        def read(extension):
            item, = [f for f in book.infolist() if f.filename.endswith(extension)]
            if item.file_size > 1200000000:
                raise ValueError("Unexpected product size")
            return io.BufferedReader(stack.enter_context(book.open(item)), 256*1024)
        src = records(read(".dbf"),read(".shp"),5,fields,budget)
        for row, box, ends, xy in src:
            (code,name,country,kind,area,shore,volume,source,depth,flow,level,catch,px,py) = row
            key,ha,kind = int(code),round(float(area)*100),int(kind)
            if key < 1 or key > 1427688 or kind not in (1,2,3) or ha < 1:
                raise ValueError("Unexpected lake attributes")
            country = country.strip().decode("latin1")
            name = name.strip().decode("cp1252")
            n = countries.setdefault(country,len(countries))
            stats[n][ha] += 1
            if int(source)==3:
                estimated += 1
            else:
                known += 1
            surfaces[n] = surfaces.get(n,0)+ha
            rings, geometry = pack_ring(xy, ends)
            x,y = landing(rings,box)
            vertices += ends[-1]
            header = struct.pack("<IiiIHBBhHffffff", key, x,y,ha,n,kind,int(source),int(level),
                                 round(float(depth)*10),float(shore),float(volume),float(flow),
                                 float(catch),float(px),float(py))
            block = layer.add(box,header,geometry)
            if name:
                names.append((name,key,n,ha,x,y,block))
    if layer.count != 1427688:
        raise ValueError("Incomplete HydroLAKES")
    print("vertices",vertices,"named",len(names),"jurisdictions",len(countries),
          "reported",known,"estimated",estimated)
    meta = dict(names=names,countries=list(countries),areas=surfaces,
                inventory=[sorted(stats[i].items()) for i in range(len(countries))])
    layer.save(budget,"Lakes",meta)


def finnish_records(book, prefix, fields, kind, budget):
    import numpy as np
    from tools.world.build_sweden import geographic
    if (b"3067" not in book.read(prefix+".prj")
            or book.read(prefix+".cpg").strip().upper()!=b"UTF-8"):
        raise ValueError("Check Finnish coordinate system and encoding")
    with book.open(prefix+".shp") as lines, book.open(prefix+".dbf") as attributes:
        pending, total = [], 0
        def convert():
            # Same ellipsoid, grid scale and false easting as TM 15, with
            # Finland's central meridian at 27 degrees east.
            points = np.frombuffer(b"".join(p[2] for p in pending),"<f8").reshape(-1,2)
            degrees = geographic(points,meridian=27)
            pos = 0
            for r,c,_ in pending:
                p = degrees[pos:pos+c[-1]]
                pos += c[-1]
                box = (*p.min(axis=0),*p.max(axis=0))
                yield r, box, c, p.tobytes()
        for row, _, ends, xy in records(attributes,lines,kind,fields,budget):
            pending.append((row,ends,xy))
            total += ends[-1]
            if total >= 180000:
                yield from convert()
                pending.clear()
                total = 0
        if pending:
            yield from convert()


def number(field, missing=0):
    try:
        v = float(field)
    except ValueError:
        return missing
    return v if math.isfinite(v) else missing


def finnish_layers(budget, path):
    layer = Blocks(.5)
    stats, names = collections.Counter(), []
    slivers = vertices = named = heights = 0
    fields = "nimi pala_ha pala_ha_fi kokrantavi korkeus_m valuyla_pa area_m2 perimeter_ saari_lkm"
    with zipfile.ZipFile(path) as book:
        for i,(row, box, ends, xy) in enumerate(finnish_records(book,"Jarvi10",fields,5,budget),1):
            name,raw,local,length,level,catch,a,p,islands = row
            area = number(raw)*1e4 or number(a)
            if area <= 0:
                raise ValueError("Unusable area")
            stats[math.floor(area/100)] += 1
            name = name.strip().decode("utf-8")
            rings, geometry = pack_ring(xy,ends,reject_slivers=True)
            try:
                x,y = landing(rings,box)
            except ValueError:
                slivers += 1
                continue
            z = number(level,-9999)
            if -100 < z < 1400:
                heights += 1
            else:
                z = -9999
            vertices += ends[-1]
            header = struct.pack("<IiifHBBhHffffff", i,x,y,area/1e4,0,1,0,round(z) if z!=-9999 else -9999,
                                 0,(number(length) or number(p))*.001,number(local,-1),-9999,
                                 number(catch,-9999),z,number(islands,-1))
            block = layer.add(box,header,geometry)
            if name:
                names.append((name,i,0,round(area/10000,5),x,y,block))
                named += 1
    if layer.count+slivers != 214968:
        raise ValueError("Incomplete Ranta10")
    print("vertices",vertices,"named",named,"heights",heights,"unresolvable outlines",slivers)
    layer.save(budget,"Finland",dict(names=names,countries=["Finland"],inventory=[sorted(stats.items())],
                                     slivers=slivers))

@contextlib.contextmanager
def archive_member(path, member):
    # bsdtar/libarchive reads RAR5 without extracting any archive paths.
    with subprocess.Popen(["tar","-xqOf",str(path),member],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          bufsize=512*1024) as task:
        try:
            yield task.stdout
            if task.wait(timeout=60)!=0:
                raise RuntimeError("Unable to read GLAKES file")
        finally:
            task.stdout.close()
            if task.poll() is None:
                task.terminate()


def observed_layers(budget,path):
    import re
    result = subprocess.run(["tar","-tf",str(path)],capture_output=True,timeout=420)
    members = result.stdout.decode("utf-8","replace").splitlines()
    layers = sorted(f[:-4] for f in members if re.fullmatch(r"GLAKES/GLAKES/GLAKES_[A-Za-z0-9_]+\.shp",f))
    print("layers",[x.split("/")[-1] for x in layers],"formats",collections.Counter(f.split(".")[-1] for f in members))
    if result.returncode or not 1<=len(layers)<=40:
        raise ValueError("Check GLAKES archive layout and bsdtar")
    layer = Blocks(1)
    total = slivers = vertices = 0
    regions,stats = {},collections.defaultdict(collections.Counter)
    fields = "Lake_id Area_bound Area_PW Continent GFed_flag PFed_flag Endo_flag Rser_flag"
    for prefix in layers:
        with archive_member(path,prefix+".dbf") as attributes,archive_member(path,prefix+".shp") as lines:
            for row,box,ends,xy in records(attributes,lines,5,fields,budget):
                total += 1
                code,area,weighted,continent,*flags = row
                c = regions.setdefault(continent.strip().decode("utf8"),len(regions))
                area,q = float(area),float(weighted)
                stats[c][int(area*100)] += 1
                rings,geometry = pack_ring(xy,ends,reject_slivers=True)
                try:
                    x,y = landing(rings,box)
                except ValueError:
                    slivers += 1
                    continue
                vertices += ends[-1]
                head = struct.pack("<IiifHBBfI", total,x,y,area,c,
                                   sum((int(flag)==1)<<i for i,flag in enumerate(flags)),0,q,int(code))
                layer.add(box,head,geometry)
        print(prefix.split("/")[-1],total,"features so far",flush=True)
    if not (3300000<=total<=3600000):
        raise ValueError("Incomplete GLAKES inventory")
    print("vertices",vertices,"sub-resolution features",slivers,"continents",list(regions))
    layer.save(budget,"Observed",dict(continents=list(regions),slivers=slivers,
                                     inventory=[sorted(stats[i].items()) for i in range(len(regions))]))

def river_layers(budget,path):
    """Retain directed reaches and their original WGS84 paths, including sinks.

    The published slope is in dm/km. A monotone model stage is shared by
    every edge at a confluence. It is not a surveyed stage profile.
    """
    import numpy as np
    sides = [1527551,938544,677765,1428959,836472,1620963,986463,324078,137088]
    starts = [0]
    for m in sides:
        starts.append(starts[-1]+m)
    n = starts[-1]
    assert n == 8477883
    def compact(key):
        region, local = divmod(int(key),10000000)
        if not region or not 1<=local<=sides[region-1]:
            raise ValueError(f"Bad region/record in RiverATLAS {region}, {local}")
        return starts[region-1]+local
    loc = np.full(n+1,65535,np.uint16)
    links = np.zeros(n+1,np.int32)
    elevation = np.zeros(n+1,np.int32)
    low = np.zeros(n+1,np.int32)
    head = np.zeros((n+1,2),np.int32)
    tail = np.zeros_like(head)
    positions = np.zeros(n+1,np.int32)
    fields = ("HYRIV_ID NEXT_DOWN LENGTH_KM UPLAND_SKM ENDORHEIC DIS_AV_CMS ORD_STRA "
              "dis_m3_pmn dis_m3_pmx ele_mt_cmn sgr_dk_rav")
    layer = Blocks()
    total = vertices = nodata = 0
    descriptor = struct.Struct("<IIiiffifffBB")
    with zipfile.ZipFile(path) as book:
        for filename in sorted(f for f in book.namelist() if f.endswith(".dbf")):
            prefix = filename[:-4]
            with book.open(filename) as attr,book.open(prefix+".shp") as lines:
                for row,box,ends,xy in records(io.BufferedReader(attr,512*1024),
                                               io.BufferedReader(lines,512*1024),3,fields,budget):
                    code,down,length,catch,endo,q,order,qmin,qmax,z,gradient = row
                    key = compact(code)
                    if loc[key]!=65535:
                        raise ValueError("Duplicate RiverATLAS key")
                    target = compact(down) if int(down) else 0
                    km,area,slope,base,closed = float(length),float(catch),int(gradient),int(z),int(endo)
                    links[key] = target
                    # Reach gradient and minimum of the local catchment.
                    # Keep negative elevations in endorheic basins.
                    if base<=-999:
                        nodata += 1
                        base = 0
                    low[key] = max(-500 if closed else 0,base)*10 if closed or target else 0
                    elevation[key] = max(low[key],max(0 if not closed else -500,base)*10+round(max(0,slope)*km))
                    vertices += ends[-1]
                    geometry,x,y = open_line(xy,ends)
                    lon,lat = struct.unpack_from("<dd",xy)
                    head[key] = round(lon*DEGREE),round(lat*DEGREE)
                    tail[key] = x,y
                    h = descriptor.pack(key,target,0,0,km,area,slope,float(q),
                                        float(qmin),float(qmax),int(order),closed)
                    block = layer.add(box,h,geometry)
                    loc[key] = block
                    positions[key] = len(layer.payload[block])-len(geometry)-(
                        max(1,(len(geometry).bit_length()+6)//7))-len(h)+8
                    total += km
            budget.check_budget()
            print(prefix.split("_shp/")[-1],layer.count,"accumulated",flush=True)
    if np.any(loc[1:]==65535) or layer.count!=n:
        raise ValueError("Incomplete reach index")
    gaps = int(np.sum((links!=0)&np.any(head[links]!=tail,axis=1)))
    print("downstream links",int(np.sum(links!=0)),"noncoincident endpoints",gaps,flush=True)
    del head,tail
    # Propagate lower bounds upstream by simultaneous doubling. Detect
    # cycles, then store one common height per confluence (decimetres).
    jump = links.copy()
    for _ in range(n.bit_length()+1):
        elevation = np.maximum(elevation,elevation[jump])
        jump = jump[jump]
        if not jump.any():
            break
    if jump.any():
        raise ValueError("Cyclic RiverATLAS links")
    end = np.where(links!=0,elevation[links],low)
    assert np.all(elevation>=end)
    for i in range(1,n+1):
        struct.pack_into("<ii",layer.payload[int(loc[i])],int(positions[i]),int(elevation[i]),int(end[i]))
    for i,(l,r) in enumerate(zip(starts,starts[1:])):
        layer.payload[-1-i] = loc[l+1:r+1].astype("<u2").tobytes()
    print("vertices",vertices,"km",round(total,1),"missing elevations",nodata,flush=True)
    layer.save(budget,"Rivers",dict(boundaries=starts,distance=round(total,2),gaps=gaps))


def raster_rows(image):
    """Horizontal runs retain all four water classes on the original UTM grid."""
    import numpy as np
    w, h = image.size
    rows, columns, lengths, categories = [], [], [], []
    counts = collections.Counter()
    for top in range(0,h,384):
        stripe = np.zeros((min(h-top,384),w+2), np.uint8)
        stripe[:,1:-1] = np.asarray(image.crop((0,top,w,top+stripe.shape[0])))
        flips = np.flatnonzero(stripe[:,1:] != stripe[:,:-1])
        y, x = np.divmod(flips, w+1)
        values = stripe[y,x+1]
        keep = np.flatnonzero(values)
        span = flips[keep+1] - flips[keep]
        value = values[keep]
        bins = np.bincount(value, weights=span, minlength=256)
        if int(bins.sum()) != np.count_nonzero(stripe) or np.any(x[keep]+span > w):
            raise ValueError("Invalid river raster runs")
        for code in np.flatnonzero(bins):
            counts[int(code)] += int(bins[code])
        rows.append(np.bincount(y[keep], minlength=stripe.shape[0]))
        columns.append(x[keep].astype("<u2"))
        lengths.append(span.astype("<u2"))
        categories.append(value)
    offsets = np.cumsum(np.concatenate(([0],*rows)),dtype="<u4")
    packed = b"".join([offsets.tobytes(), *(v.tobytes() for seq in (columns,lengths,categories) for v in seq)])
    assert len(offsets) == h+1 and len(packed) == (h+1)*4 + 5*int(offsets[-1])
    return packed, counts


def river_mask(budget,path):
    """GRWL v1.01, Landsat masks. The native GeoTIFFs have metre-based UTM
    axes, unlike the geographic coordinates of the summary shapefile."""
    from PIL import Image
    from tools.world.build_sweden import geographic
    import re
    import numpy as np

    layer = Blocks(1)
    definitions = {}
    counts = collections.Counter()
    limit = Image.MAX_IMAGE_PIXELS
    try:
        # Validated tiles can contain 22,500 by 15,000 pixels. Only one
        # image is decoded at a time, and only compressed runs survive it.
        Image.MAX_IMAGE_PIXELS = 400_000_000
        with zipfile.ZipFile(path) as book:
            files = sorted(n for n in book.namelist() if n.endswith(".tif"))
            if len(files)!=830:
                raise ValueError("Expected 830 GRWL rasters")
            for seq,filename in enumerate(files):
                if book.getinfo(filename).file_size > 96*2**20:
                    raise ValueError("Unexpected GeoTIFF size")
                with Image.open(io.BytesIO(book.read(filename))) as image:
                    tags = image.tag_v2
                    w,h = image.size
                    pcs = tags.get(34737,'')
                    zone = re.search(r'UTM[_ ]+Zone[_ ]+(\d{1,2})([NS])',pcs,re.I)
                    if (not zone or image.mode!='L' or not 1<=int(zone[1])<=60 or
                            max(w,h)>=65536 or w*h>400_000_000 or tags[33550][:2]!=(30.,30.)):
                        raise ValueError((filename,w,h,pcs,tags[33550]))
                    x,y = tags[33922][3:5]
                    meridian = 6*int(zone[1])-183
                    if zone[2].upper()=='S':
                        y -= 10_000_000
                    # Limit spatial IO to the true tile footprint, including
                    # its curved edge extrema. No change of pixel lattice.
                    xy = np.array([(x+w*30*t, y-h*30*u) for t in (0,.25,.5,.75,1)
                                   for u in (0,.25,.5,.75,1)]+[(500000,y),(500000,y-h*30)])
                    pos = geographic(xy,meridian)
                    west,south = np.min(pos,axis=0)-.02
                    east,north = np.max(pos,axis=0)+.02
                    for a in range(math.floor(west),math.floor(east)+1):
                        for b in range(math.floor(south),math.floor(north)+1):
                            layer.coverage[tile(a+.5,b+.5,1)].add(seq)
                    definitions[seq] = [meridian,x,y,w,h,Path(filename).stem]
                    raw,classes = raster_rows(image)
                    if set(classes)-{255,180,126,86}:
                        raise ValueError((filename,classes))
                    counts.update(classes)
                    layer.payload[seq] = gzip.compress(raw,compresslevel=5,mtime=0),len(raw)
                    layer.count += 1
                    del raw
                if seq%40==0:
                    budget.check_budget()
                    print(filename,seq+1,"tiles",counts,flush=True)
    finally:
        Image.MAX_IMAGE_PIXELS = limit
    print("raster pixels",counts,flush=True)
    layer.save(budget,"Landsat",dict(frames=definitions,classes=dict(counts)))


def width_summary(budget,path):
    layer = Blocks(1)
    with zipfile.ZipFile(path) as book:
        fields = "ID width_min_ width_med_ width_mean width_max_ width_sd_m lakeFlag nSegPx"
        points = 0
        with book.open("GRWL_summaryStats.shp") as shp,book.open("GRWL_summaryStats.dbf") as db:
            for attrs,box,ends,xy in records(db,shp,3,fields,budget):
                code,low,median,mean,high,sd,lake,n = attrs
                raw = struct.pack("<Ifffffff",int(code),float(low),float(median),float(mean),
                                  float(high),float(sd),float(lake),float(n))
                geometry = open_line(xy,ends)[0]
                layer.add(box,raw,geometry)
                points += ends[-1]
    if layer.count!=42077:
        raise ValueError("GRWL segment count")
    print("width geometry points",points)
    layer.save(budget,"Widths",dict(vertices=points))


def open_line(xy,ends):
    geometry = bytearray()
    integer(geometry,len(ends))
    prev = 0
    x = y = 0
    for end in ends:
        integer(geometry,end-prev)
        x = y = 0
        for lon,lat in struct.iter_unpack("<dd",memoryview(xy)[16*prev:16*end]):
            a,b = round(lon*DEGREE),round(lat*DEGREE)
            delta(geometry,a-x)
            delta(geometry,b-y)
            x,y = a,b
        prev = end
    return geometry,x,y


def lake_temperatures(budget, path):
    """Tong et al. GLAST historical run on HydroLAKES, 1981–2020.

    Store each daily series independently. One random-access HDF5 download
    and a compact atlas in progress fit in 4 GiB. Never expand the ~10 GiB
    temperature matrix on disk. Requires h5py and numpy.
    """
    import datetime as dt
    import h5py
    import numpy as np
    def table(key):
        url=GLAST.replace('_data.mat','_'+key+'.mat')
        # Public, version-pinned data files. No API key, account or cookies.
        p=subprocess.run(["curl.exe" if os.name=="nt" else "curl","--disable",
            "--max-time","120","--location","--proto","=https","--proto-redir","=https",
            "--fail","--silent","--max-filesize","1600000",url],
            capture_output=True,check=True,timeout=125)
        with h5py.File(io.BytesIO(p.stdout),'r') as index:
            return index['daily_LSWT_'+key][:].T
    start=dt.date(1981,1,1)
    ids=table('lakeinfo')
    dates=table('dateinfo')
    n,days=len(ids),len(dates)
    if n!=92245 or days!=14610 or ids.shape!=(n,3) or np.any(~np.isfinite(ids)):
        raise ValueError('GLAST table size')
    for j,(y,m,d) in enumerate(dates):
        if dt.date(int(y),int(m),int(d))!=start+dt.timedelta(days=j):
            raise ValueError('GLAST dates')
    if len(set(ids[:,0]))!=n or np.any(ids[:,0]<1) or np.any(ids[:,0]>1427688):
        raise ValueError('GLAST HydroLAKES keys')
    row=struct.Struct('<IiiII')
    dst=budget.path/'thermal.bin'
    minimum=1000
    maximum=-1
    error=0.
    pinned=0
    with h5py.File(path,'r') as f,dst.open('wb') as out:
        grid=f['daily_LSWT_data']
        if grid.shape!=(days,n):raise ValueError('GLAST axes')
        out.write(struct.pack('<8sII',b'GGLST001',n,days))
        out.seek(16+n*row.size)
        index=[]
        for i in range(0,n,128):
            a=grid[:,i:i+128].T.copy()
            if np.any(~np.isfinite(a)) or a.min()<220 or a.max()>370:
                raise ValueError(f'GLAST range {i} {a.min()} {a.max()}')
            minimum=min(minimum,a.min())
            maximum=max(maximum,a.max())
            pinned+=np.count_nonzero(a==273.15)
            quantized=np.rint((a-273.15)*20).astype('<i2')
            error=max(error,np.max(np.abs(a-273.15-.05*quantized)))
            quantized[:,1:]-=quantized[:,:-1]
            planes=quantized.view('u1').reshape(len(a),days,2).transpose(0,2,1).copy()
            for j,data in enumerate(planes):
                key,y,x=ids[i+j]
                encoded=gzip.compress(data.tobytes(),compresslevel=2,mtime=0)
                recovered=np.frombuffer(gzip.decompress(encoded),'u1').reshape(2,days).T.copy().view('<i2')
                if not np.array_equal(recovered.ravel(),quantized[j]):
                    raise ValueError('GLAST codec')
                index.append(row.pack(int(key),round(x*DEGREE),round(y*DEGREE),out.tell(),len(encoded)))
                out.write(encoded)
            if i%4096==0:
                out.flush()
                budget.check_budget()
                print(i,'lake records',out.tell(),'bytes',flush=True)
        if error>.025001 or len(index)!=n:raise ValueError('temperature atlas precision')
        out.seek(16)
        out.write(b''.join(index))
    dest=ENGINE/'RelationCloudLakeTemperature.bin'
    print('GLAST',n,days,'points',n*days,minimum,maximum,'pinned',pinned,'error',error,
          'bytes',dst.stat().st_size,'scratch',budget.check_budget()['artifact_bytes'],flush=True)
    dst.replace(dest)


def build(action, original=None):
    url, run, cap = {"lakes":(LAKES,lake_layers,1600),
                     "temperatures":(GLAST,lake_temperatures,4096),
                     "finland":(JARVI,finnish_layers,800),
                     "observed":(OBSERVED,observed_layers,3800),
                     "rivers":(RIVERS,river_layers,3850),
                     "mask":(MASK,river_mask,1050),
                     "widths":(WIDTH,width_summary,256)}[action]
    # One compressed scientific archive plus one output. No expanded raw files.
    with tempfile.TemporaryDirectory() as root, ArtifactBudget(
            Path(root).resolve(), byte_cap=cap*2**20) as budget:
        run(budget, raw_archive(budget,url,original))
        budget.check_budget()


if __name__ == "__main__":
    build(*sys.argv[1:])
